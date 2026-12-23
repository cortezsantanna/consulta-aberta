import asyncio
import io
import threading
import urllib.error
import urllib.parse
import urllib.request

import pytest
from pypdf import PdfReader
from reportlab.pdfgen import canvas
from werkzeug.serving import make_server

import icp_nuvem as icp
from icp_nuvem import simulador, validacao
from icp_nuvem.carimbo import carimbar

CPF = "000.000.001-91"


class SemRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def subir(**opcoes):
    servidor = make_server("127.0.0.1", 0, simulador.criar_app(**opcoes), threaded=True)
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    return servidor


def cliente_de(servidor, **opcoes):
    return icp.ClientePSC(base=f"http://127.0.0.1:{servidor.server_port}",
                          client_id="teste", client_secret="segredo-de-teste",
                          redirect_uri="http://127.0.0.1/volta", **opcoes)


@pytest.fixture(scope="module")
def cliente():
    servidor = subir()
    yield cliente_de(servidor)
    servidor.shutdown()


def autorizar(cliente, escopo="single_signature"):
    verifier, challenge = icp.gerar_pkce()
    url = cliente.url_autorizacao(challenge, "estado-1", cpf=CPF, escopo=escopo)
    with pytest.raises(urllib.error.HTTPError) as volta:
        urllib.request.build_opener(SemRedirect).open(url)
    q = urllib.parse.parse_qs(urllib.parse.urlsplit(volta.value.headers["Location"]).query)
    assert q["state"] == ["estado-1"]
    return q["code"][0], verifier


def conectar(cliente, escopo="single_signature"):
    code, verifier = autorizar(cliente, escopo)
    token = cliente.trocar_code(code, verifier, cpf_esperado=CPF)["access_token"]
    item = cliente.certificados(token)[0]
    return token, item["alias"], icp.der_do_certificado(item)


@pytest.fixture(scope="module")
def pdf():
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pageCompression=0)
    for texto in ("Solicitacao de exame ficticia", "Segunda pagina"):
        c.drawString(60, 780, texto)
        c.showPage()
    c.save()
    return buf.getvalue()


def test_assina_e_confere(cliente, pdf):
    token, alias, der = conectar(cliente)
    assinado, enviado = icp.assinar_pdf(pdf, cliente, token, alias, der, motivo="Teste")
    info = icp.conferir(assinado)
    assert len(enviado) == 32
    assert info["intacto"] and info["valida"] and info["cobre_tudo"]
    assert not info["cadeia_confiavel"]
    assert "TITULAR DE TESTE" in info["assinante"]


def test_so_o_hash_vai_ao_psc(cliente, pdf, monkeypatch):
    token, alias, der = conectar(cliente)
    enviados = []
    original = cliente._pedir
    monkeypatch.setattr(cliente, "_pedir",
                        lambda url, dados=None, **k: enviados.append(dados) or original(url, dados, **k))
    icp.assinar_pdf(pdf, cliente, token, alias, der)
    assert len(enviados) == 1
    assert set(enviados[0]) == {"hashes"}
    assert set(enviados[0]["hashes"][0]) == {"id", "alias", "hash", "hash_algorithm", "signature_format"}


def test_detecta_adulteracao(cliente, pdf):
    assinado, _ = icp.assinar_pdf(pdf, cliente, *conectar(cliente))
    assert b"Solicitacao" in assinado
    info = icp.conferir(assinado.replace(b"Solicitacao", b"Autorizacao", 1))
    assert not info["intacto"]


def test_recusa_assinatura_de_outra_chave(cliente, pdf, monkeypatch):
    token, alias, der = conectar(cliente)
    monkeypatch.setattr(cliente, "assinar_hashes", lambda *a: [b"\x01" * 256])
    with pytest.raises(icp.AssinaturaErro):
        icp.assinar_pdf(pdf, cliente, token, alias, der)


def test_segunda_assinatura_preserva_a_primeira(cliente, pdf):
    um, _ = icp.assinar_pdf(pdf, cliente, *conectar(cliente), campo="A")
    dois, _ = icp.assinar_pdf(um, cliente, *conectar(cliente), campo="B")
    primeira, segunda = icp.conferir(dois, indice=0), icp.conferir(dois)
    assert (primeira["campo"], segunda["campo"]) == ("A", "B")
    assert primeira["intacto"] and segunda["intacto"]


def test_rsa_4096_e_hash_em_hex(pdf):
    servidor = subir(bits=4096, codificacao_hash="hex")
    cliente = cliente_de(servidor, codificacao_hash="hex")
    assinado, _ = icp.assinar_pdf(pdf, cliente, *conectar(cliente))
    servidor.shutdown()
    assert icp.conferir(assinado)["valida"]


def test_carimbo_do_tempo(cliente, pdf):
    from asn1crypto import keys, x509
    from cryptography.hazmat.primitives import serialization
    from pyhanko.sign.timestamps import DummyTimeStamper
    chave, cert = simulador.criar_certificado()
    tsa = DummyTimeStamper(
        tsa_cert=x509.Certificate.load(cert.public_bytes(serialization.Encoding.DER)),
        tsa_key=keys.PrivateKeyInfo.load(chave.private_bytes(
            serialization.Encoding.DER, serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption())))
    assinado, _ = icp.assinar_pdf(pdf, cliente, *conectar(cliente), carimbador=tsa)
    info = icp.conferir(assinado)
    assert info["valida"] and info["carimbo_do_tempo"]


def test_funciona_dentro_de_um_laco_asyncio(cliente, pdf):
    async def rodar():
        return await icp.assinar_pdf_async(pdf, cliente, *conectar(cliente))
    assert icp.conferir(asyncio.run(rodar())[0])["valida"]


def test_varios_hashes_voltam_na_ordem(cliente):
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import padding, utils
    token, alias, der = conectar(cliente, "multi_signature")
    lote = [bytes([i]) * 32 for i in range(3)]
    publica = x509.load_der_x509_certificate(der).public_key()
    for h, s in zip(lote, cliente.assinar_hashes(token, alias, lote), strict=True):
        publica.verify(s, h, padding.PKCS1v15(), utils.Prehashed(hashes.SHA256()))


def test_token_de_uso_unico(cliente):
    token, alias, _ = conectar(cliente)
    cliente.assinar_hashes(token, alias, [b"\0" * 32])
    with pytest.raises(icp.PscErro) as erro:
        cliente.assinar_hashes(token, alias, [b"\0" * 32])
    assert erro.value.codigo == 401


def test_pkce_errado_e_cpf_de_outra_pessoa(cliente):
    code, _ = autorizar(cliente)
    with pytest.raises(icp.PscErro):
        cliente.trocar_code(code, "verifier-errado")
    code, verifier = autorizar(cliente)
    with pytest.raises(icp.PscErro, match="titular"):
        cliente.trocar_code(code, verifier, cpf_esperado="111.444.777-35")


def test_configuracao_insegura():
    base = dict(client_id="a", client_secret="nao-mostrar", redirect_uri="https://x")
    with pytest.raises(ValueError):
        icp.ClientePSC(base="http://psc.exemplo.com.br", **base)
    assert "nao-mostrar" not in repr(icp.ClientePSC(base="https://psc.exemplo.com.br", **base))


def test_sem_conexao():
    cliente = icp.ClientePSC(base="http://127.0.0.1:1", client_id="a", client_secret="b",
                             redirect_uri="http://127.0.0.1", timeout=2)
    with pytest.raises(icp.PscErro):
        cliente.certificados("t")


def test_carimbo_visual(cliente, pdf):
    token, codigo = validacao.novo_acesso()
    novo = carimbar(pdf, "Dra. Exemplo", "Atestado", "23/12/2026", registro="CRM-UF 000000",
                    url=f"https://exemplo.com.br/v/{token}", codigo=codigo)
    paginas = PdfReader(io.BytesIO(novo)).pages
    assert codigo not in paginas[0].extract_text()
    assert codigo in paginas[1].extract_text()
    todas = carimbar(pdf, "Dra. Exemplo", "Atestado", "23/12/2026", todas_as_paginas=True)
    assert all("Dra. Exemplo" in p.extract_text() for p in PdfReader(io.BytesIO(todas)).pages)
    assinado, _ = icp.assinar_pdf(novo, cliente, *conectar(cliente))
    assert icp.conferir(assinado)["valida"]
    with pytest.raises(ValueError, match="assinado"):
        carimbar(assinado, "Dra. Exemplo", "Atestado", "23/12/2026")


def test_codigo_de_validacao():
    token, codigo = validacao.novo_acesso()
    resumo = validacao.resumo_do_codigo(codigo, token)
    assert codigo not in resumo
    assert validacao.codigo_confere(f" {codigo[:4].lower()}-{codigo[4:]} ", token, resumo)
    assert not validacao.codigo_confere("AAAAAAAAAA", token, resumo)
    assert validacao.resposta_iti("https://x/a.pdf") == {
        "version": "1.0.0", "prescription": {"signatureFiles": [{"url": "https://x/a.pdf"}]}}


def test_pdf_sem_assinatura_e_ilegivel(pdf):
    assert icp.conferir(pdf) == {"assinado": False}
    assert icp.conferir(b"nada")["intacto"] is False
