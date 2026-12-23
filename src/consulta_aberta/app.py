"""
Servidor local da Consulta Aberta.

Atende só este computador e guarda tudo em memória. Fechar o programa ou
encerrar o atendimento apaga a conversa e os documentos.
"""

from __future__ import annotations

import datetime
import hashlib
import io
import secrets
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

from flask import Flask, abort, jsonify, redirect, request, send_file

import icp_nuvem as icp
from icp_nuvem.carimbo import carimbar

from . import redacao, transcricao
from .config import Config
from .documentos import gerar_pdf
from .rede import ServicoErro

PROFISSOES = {"medico": ("Médico(a)", "CRM"),
              "fisioterapeuta": ("Fisioterapeuta", "CREFITO"),
              "outro": ("Outro profissional", "Registro")}
AUDIOS = {".webm", ".ogg", ".mp3", ".m4a", ".mp4", ".wav", ".flac"}
VALIDADE = 6 * 3600  # atendimento parado por esse tempo é apagado


@dataclass
class Documento:
    texto: str = ""
    nao_se_aplica: str = ""
    apontamentos: list[str] | None = None
    aprovado_em: datetime.datetime | None = None
    pdf: bytes = field(default=b"", repr=False)
    assinado: bool = False
    assinante: str = ""


@dataclass
class Atendimento:
    profissional: dict
    paciente: str
    consentimento_em: datetime.datetime
    conversa: str = field(default="", repr=False)
    documentos: dict[str, Documento] = field(default_factory=dict)
    tarefa: dict | None = None
    visto: float = field(default_factory=time.time)


class Recusa(Exception):
    def __init__(self, mensagem: str, status: int = 400):
        super().__init__(mensagem)
        self.status = status


def _so_digitos(texto) -> str:
    return "".join(c for c in str(texto or "") if c.isdigit())


def _cpf_valido(cpf: str) -> bool:
    if len(cpf) != 11 or len(set(cpf)) == 1:
        return False
    for n in (9, 10):
        soma = sum(int(cpf[i]) * (n + 1 - i) for i in range(n))
        if soma * 10 % 11 % 10 != int(cpf[n]):
            return False
    return True


def criar_app(cfg: Config) -> Flask:
    app = Flask(__name__, static_folder="static", static_url_path="/static")
    app.config["MAX_CONTENT_LENGTH"] = 300 * 1024 * 1024
    modelos = redacao.carregar_modelos(cfg.modelos_extra)
    atendimentos: dict[str, Atendimento] = {}
    autorizacoes: dict[str, dict] = {}
    trava = threading.RLock()
    fila = ThreadPoolExecutor(max_workers=1)
    psc = icp.ClientePSC(
        base=cfg.psc_base, client_id=cfg.psc_client_id,
        client_secret=cfg.psc_client_secret, redirect_uri=cfg.psc_redirect,
        prefixo=cfg.psc_prefixo, codificacao_hash=cfg.psc_codificacao_hash,
    ) if cfg.assinatura else None

    # -------------------------------------------------------------- proteção

    @app.before_request
    def proteger():
        # Sem isto, um site aberto no mesmo navegador poderia falar com o programa.
        if request.host not in (f"127.0.0.1:{cfg.porta}", f"localhost:{cfg.porta}"):
            abort(403)
        if request.method not in ("GET", "HEAD") and request.headers.get("X-Consulta") != "1":
            abort(403)

    @app.after_request
    def cabecalhos(resp):
        resp.headers.update({
            "Cache-Control": "no-store",
            "Content-Security-Policy": "default-src 'self'; media-src blob:; object-src 'none'; "
                                       "base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
            "Referrer-Policy": "no-referrer",
            "X-Content-Type-Options": "nosniff"})
        return resp

    @app.errorhandler(Recusa)
    def recusa(exc):
        return jsonify(erro=str(exc)), exc.status

    @app.errorhandler(413)
    def grande(_):
        return jsonify(erro="O arquivo passa de 300 MB."), 413

    # -------------------------------------------------------------- apoio

    def corpo() -> dict:
        dados = request.get_json(silent=True)
        if not isinstance(dados, dict):
            raise Recusa("Pedido inválido.")
        return dados

    def buscar(aid: str) -> Atendimento:
        agora = time.time()
        with trava:
            for k in [k for k, a in atendimentos.items() if agora - a.visto > VALIDADE]:
                del atendimentos[k]
            a = atendimentos.get(aid)
            if a is None:
                raise Recusa("Este atendimento foi encerrado.", 404)
            a.visto = agora
            return a

    def modelo_de(a: Atendimento, mid: str) -> redacao.Modelo:
        m = modelos.get(mid)
        if m is None or not {"todos", a.profissional["profissao"]} & set(m.profissoes):
            raise Recusa("Este documento não está disponível para a sua profissão.", 404)
        return m

    def documento(a: Atendimento, mid: str) -> Documento:
        modelo_de(a, mid)
        if mid not in a.documentos:
            raise Recusa("Este documento ainda não foi criado.", 404)
        return a.documentos[mid]

    def livre(a: Atendimento):
        if a.tarefa and a.tarefa["estado"] == "andando":
            raise Recusa("Aguarde a etapa atual terminar.", 409)

    def executar(a: Atendimento, nome: str, funcao):
        with trava:
            livre(a)
            tarefa = a.tarefa = {"nome": nome, "estado": "andando", "aviso": "", "erro": ""}

        def rodar():
            try:
                funcao(lambda t: tarefa.update(aviso=t))
                tarefa["estado"] = "pronta"
            except ServicoErro as exc:
                tarefa.update(estado="erro", erro=str(exc))
            except Exception as exc:  # sem detalhes, que poderiam conter dados da conversa
                app.logger.error("Falha em %s: %s", nome, type(exc).__name__)
                tarefa.update(estado="erro", erro="Algo deu errado nesta etapa. Tente de novo.")
        fila.submit(rodar)
        return jsonify(ver(a)), 202

    def ver(a: Atendimento) -> dict:
        prof = a.profissional["profissao"]
        lista = []
        for m in modelos.values():
            if not {"todos", prof} & set(m.profissoes):
                continue
            d = a.documentos.get(m.id)
            lista.append({"id": m.id, "titulo": m.titulo, "criado": d is not None, **({
                "texto": d.texto, "nao_se_aplica": d.nao_se_aplica,
                "apontamentos": d.apontamentos,
                "pendencias": len(redacao.PENDENTE.findall(d.texto)),
                "aprovado": d.aprovado_em is not None,
                "assinado": d.assinado, "assinante": d.assinante} if d else {})})
        return {"paciente": a.paciente, "conversa": a.conversa,
                "documentos": lista, "tarefa": a.tarefa}

    # -------------------------------------------------------------- páginas

    @app.get("/")
    def inicio():
        return app.send_static_file("index.html")

    @app.get("/api/config")
    def config():
        return jsonify(
            profissoes=[{"id": k, "nome": v[0], "conselho": v[1]} for k, v in PROFISSOES.items()],
            destino_audio=cfg.destino_audio, destino_texto=cfg.destino_texto,
            assinatura=psc is not None, demo=cfg.demo)

    # -------------------------------------------------------------- atendimento

    @app.post("/api/atendimentos")
    def criar():
        d = corpo()
        nome, registro = (str(d.get(k) or "").strip()[:120] for k in ("nome", "registro"))
        paciente = str(d.get("paciente") or "").strip()[:120]
        if d.get("profissao") not in PROFISSOES:
            raise Recusa("Escolha a sua profissão.")
        if not nome or not paciente:
            raise Recusa("Preencha o seu nome e o do paciente.")
        if d["profissao"] != "outro" and not registro:
            raise Recusa(f"Preencha o seu registro no {PROFISSOES[d['profissao']][1]}.")
        if d.get("consentimento") is not True:
            raise Recusa("Só comece depois de o paciente concordar.")
        cpf = _so_digitos(d.get("cpf"))
        if cpf and not _cpf_valido(cpf):
            raise Recusa("O CPF informado não é válido.")
        aid = secrets.token_urlsafe(24)
        with trava:
            atendimentos[aid] = Atendimento(
                {"nome": nome, "registro": registro, "profissao": d["profissao"], "cpf": cpf},
                paciente, datetime.datetime.now())
        return jsonify(id=aid, **ver(atendimentos[aid])), 201

    @app.get("/api/atendimentos/<aid>")
    def mostrar(aid):
        return jsonify(ver(buscar(aid)))

    @app.delete("/api/atendimentos/<aid>")
    def encerrar(aid):
        with trava:
            atendimentos.pop(aid, None)
            for k in [k for k, v in autorizacoes.items() if v["aid"] == aid]:
                del autorizacoes[k]
        return "", 204

    @app.post("/api/atendimentos/<aid>/audio")
    def audio(aid):
        a = buscar(aid)
        livre(a)
        arquivo = request.files.get("audio")
        sufixo = Path(arquivo.filename or "").suffix.lower() if arquivo else ""
        if sufixo not in AUDIOS:
            raise Recusa("Envie um áudio em webm, ogg, mp3, m4a, mp4, wav ou flac.")
        with tempfile.NamedTemporaryFile(prefix="consulta-", suffix=sufixo, delete=False) as tmp:
            caminho = Path(tmp.name)
            arquivo.save(tmp)

        def transcrever(avisar):
            try:
                texto = transcricao.transcrever(caminho, cfg, avisar)
            finally:
                caminho.unlink(missing_ok=True)  # o áudio nunca fica guardado
            with trava:
                a.conversa = "\n".join(p for p in (a.conversa, texto) if p)
                a.documentos.clear()
        try:
            return executar(a, "transcricao", transcrever)
        except Recusa:
            caminho.unlink(missing_ok=True)
            raise

    @app.put("/api/atendimentos/<aid>/conversa")
    def conversa(aid):
        a = buscar(aid)
        texto = str(corpo().get("texto") or "").strip()
        with trava:
            livre(a)
            if texto != a.conversa:
                a.conversa = texto
                a.documentos.clear()  # rascunhos da conversa anterior não valem mais
        return jsonify(ver(a))

    # -------------------------------------------------------------- documentos

    @app.post("/api/atendimentos/<aid>/documentos/<mid>")
    def redigir(aid, mid):
        a = buscar(aid)
        m = modelo_de(a, mid)
        if not a.conversa:
            raise Recusa("Grave ou escreva a conversa primeiro.")

        def tarefa(avisar):
            avisar(f"Redigindo: {m.titulo}")
            texto = redacao.redigir(m, a.conversa, cfg)
            with trava:
                if texto.upper().startswith(redacao.NAO_SE_APLICA):
                    motivo = texto[len(redacao.NAO_SE_APLICA):].strip(" :.-")
                    a.documentos[mid] = Documento(nao_se_aplica=motivo or "não foi mencionado")
                else:
                    a.documentos[mid] = Documento(texto=texto)
        return executar(a, "redacao", tarefa)

    def trocar_texto(d: Documento, texto: str):
        if d.assinado:
            raise Recusa("Este documento já foi assinado. Gere um novo para mudar o texto.", 409)
        if texto != d.texto:
            d.texto, d.apontamentos, d.aprovado_em, d.pdf = texto, None, None, b""
            d.nao_se_aplica = ""

    @app.put("/api/atendimentos/<aid>/documentos/<mid>")
    def editar(aid, mid):
        a = buscar(aid)
        d = documento(a, mid)
        with trava:
            livre(a)
            trocar_texto(d, str(corpo().get("texto") or "").strip())
        return jsonify(ver(a))

    @app.post("/api/atendimentos/<aid>/documentos/<mid>/conferencia")
    def conferir(aid, mid):
        a = buscar(aid)
        d, m = documento(a, mid), modelo_de(a, mid)
        if not d.texto:
            raise Recusa("Não há texto para conferir.")

        def tarefa(avisar):
            avisar("Comparando o documento com a conversa")
            d.apontamentos = redacao.conferir(d.texto, a.conversa, m, cfg)
        return executar(a, "conferencia", tarefa)

    @app.post("/api/atendimentos/<aid>/documentos/<mid>/aprovacao")
    def aprovar(aid, mid):
        a = buscar(aid)
        d, m = documento(a, mid), modelo_de(a, mid)
        dados = corpo()
        with trava:
            livre(a)
            trocar_texto(d, str(dados.get("texto") or "").strip())
            if not d.texto:
                raise Recusa("O documento está vazio.")
            if redacao.PENDENTE.search(d.texto):
                raise Recusa("Resolva os trechos marcados com [confirmar] antes de aprovar.")
            if dados.get("revisei") is not True:
                raise Recusa("Confirme que você leu e revisou o documento.")
            if not d.assinado:
                agora = datetime.datetime.now()
                d.pdf = gerar_pdf(m.titulo, d.texto, a.profissional, a.paciente, agora,
                                  linha_assinatura=True, demo=cfg.demo)
                d.aprovado_em = agora
        return jsonify(ver(a))

    @app.get("/api/atendimentos/<aid>/documentos/<mid>/pdf")
    def baixar(aid, mid):
        d = documento(buscar(aid), mid)
        if not d.pdf:
            raise Recusa("Aprove o documento para gerar o PDF.", 409)
        # Sem o nome do paciente, para ele não aparecer na pasta de downloads.
        nome = f"{mid}{'-assinado' if d.assinado else ''}.pdf"
        return send_file(io.BytesIO(d.pdf), "application/pdf", as_attachment=True,
                         download_name=nome)

    # -------------------------------------------------------------- assinatura

    @app.post("/api/atendimentos/<aid>/documentos/<mid>/assinatura")
    def pedir_assinatura(aid, mid):
        a = buscar(aid)
        d = documento(a, mid)
        if psc is None:
            raise Recusa("A assinatura digital não está configurada.", 409)
        if not d.aprovado_em or d.assinado:
            raise Recusa("Só um documento aprovado e ainda não assinado pode ser assinado.", 409)
        if not a.profissional["cpf"]:
            cpf = _so_digitos((request.get_json(silent=True) or {}).get("cpf"))
            if not _cpf_valido(cpf):
                raise Recusa("Informe o CPF do titular do certificado.", 422)
            a.profissional["cpf"] = cpf
        verifier, challenge = icp.gerar_pkce()
        estado = secrets.token_urlsafe(32)
        with trava:
            agora = time.time()
            for k in [k for k, v in autorizacoes.items() if agora - v["quando"] > 600]:
                del autorizacoes[k]
            autorizacoes[estado] = {
                "aid": aid, "mid": mid, "verifier": verifier, "quando": agora,
                "texto": hashlib.sha256(d.texto.encode()).digest()}
        return jsonify(url=psc.url_autorizacao(challenge, estado, cpf=a.profissional["cpf"]))

    @app.get("/psc/retorno")
    def retorno():
        with trava:
            pedido = autorizacoes.pop(request.args.get("state", ""), None)
        if pedido is None or time.time() - pedido["quando"] > 600:
            return redirect("/#assinatura=expirou")
        try:
            a = buscar(pedido["aid"])
            d, m = documento(a, pedido["mid"]), modelo_de(a, pedido["mid"])
            code = request.args.get("code", "")
            if not code:
                return redirect("/#assinatura=recusada")
            token = psc.trocar_code(code, pedido["verifier"],
                                    cpf_esperado=a.profissional["cpf"])["access_token"]
            certificados = psc.certificados(token)
            if len(certificados) > 1:
                return redirect("/#assinatura=varios")
            der = icp.der_do_certificado(certificados[0])
            with trava:
                if (d.assinado or not d.aprovado_em
                        or hashlib.sha256(d.texto.encode()).digest() != pedido["texto"]):
                    return redirect("/#assinatura=mudou")
                agora = datetime.datetime.now()
                base = gerar_pdf(m.titulo, d.texto, a.profissional, a.paciente, agora,
                                 linha_assinatura=False, demo=cfg.demo)
                base = carimbar(base, a.profissional["nome"], m.titulo, f"{agora:%d/%m/%Y %H:%M}",
                                registro=a.profissional["registro"])
                d.pdf, _ = icp.assinar_pdf(base, psc, token, certificados[0]["alias"], der,
                                           motivo=m.titulo)
                d.assinado = True
                d.assinante = icp.conferir(d.pdf)["assinante"].split(",")[0].removeprefix("Common Name: ")
        except (icp.PscErro, icp.AssinaturaErro, Recusa) as exc:
            app.logger.warning("Assinatura não concluída: %s", exc)
            return redirect("/#assinatura=erro")
        return redirect("/#assinatura=ok")

    return app
