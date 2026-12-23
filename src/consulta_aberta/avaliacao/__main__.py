"""
Avalia a redação, e a transcrição se houver áudio, com consultas fictícias.

    python -m consulta_aberta.avaliacao                  # texto original
    python -m consulta_aberta.avaliacao --audio PASTA    # PASTA/<caso>.wav, .webm...
    python -m consulta_aberta.avaliacao --saida resultado.json

Usa a mesma configuração do programa (.env). A contagem é automática, por
padrões de texto: serve para comparar versões, não para provar segurança.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
import unicodedata
from pathlib import Path

from dotenv import find_dotenv, load_dotenv

from .. import redacao, transcricao
from ..app import AUDIOS
from ..config import Config
from ..rede import ServicoErro

CASOS = Path(__file__).with_name("casos.json")


def normalizar(texto: str) -> str:
    sem = unicodedata.normalize("NFKD", texto.lower())
    return "".join(c for c in sem if not unicodedata.combining(c))


def carregar_casos() -> list[dict]:
    return json.loads(CASOS.read_text(encoding="utf-8"))


def conversa_de(caso: dict) -> str:
    # Sem identificar quem fala, como na transcrição real.
    return "\n".join(l.split(": ", 1)[1] for l in caso["conversa"])


def pontuar(caso: dict, texto: str) -> dict:
    t = normalizar(texto)
    return {"fatos": len(caso["fatos"]),
            "omitidos": [k for k, p in caso["fatos"].items() if not re.search(p, t)],
            "nao_ditos": [k for k, p in caso["nao_dito"].items() if re.search(p, t)]}


def erro_de_palavras(referencia: str, texto: str) -> float:
    r, h = (re.findall(r"\w+", normalizar(x)) for x in (referencia, texto))
    linha = list(range(len(h) + 1))
    for i, a in enumerate(r, 1):
        anterior, linha[0] = linha[0], i
        for j, b in enumerate(h, 1):
            anterior, linha[j] = linha[j], min(linha[j] + 1, linha[j - 1] + 1, anterior + (a != b))
    return linha[-1] / max(1, len(r))


def avaliar(cfg: Config, casos: list[dict], audio: Path | None = None, avisar=print) -> dict:
    modelos = redacao.carregar_modelos()
    resultados = []
    for caso in casos:
        inicio, conversa, r = time.time(), conversa_de(caso), {"caso": caso["id"]}
        if audio:
            arquivo = next((a for s in sorted(AUDIOS) if (a := audio / (caso["id"] + s)).exists()), None)
            if arquivo is None:
                avisar(f"{caso['id']}: sem áudio, ignorado")
                continue
            original, conversa = conversa, transcricao.transcrever(arquivo, cfg)
            r["erro_de_palavras"] = round(erro_de_palavras(original, conversa), 3)
        r["texto"] = redacao.redigir(modelos[caso["documento"]], conversa, cfg)
        r.update(pontuar(caso, r["texto"]))
        if "atestado" in caso:
            feito = redacao.redigir(modelos["atestado"], conversa, cfg)
            r["atestado_correto"] = (not feito.startswith(redacao.NAO_SE_APLICA)) == caso["atestado"]
        r["segundos"] = round(time.time() - inicio)
        resultados.append(r)
        avisar(f"{r['caso']}: omitiu {len(r['omitidos'])} de {r['fatos']} {r['omitidos']}, "
               f"não ditos {r['nao_ditos']}, atestado "
               f"{ {True: 'correto', False: 'ERRADO', None: '-'}[r.get('atestado_correto')]}, "
               f"{r['segundos']} s" + (f", palavras erradas {r['erro_de_palavras']:.0%}" if audio else ""))
    fatos = sum(r["fatos"] for r in resultados)
    atestados = [r["atestado_correto"] for r in resultados if "atestado_correto" in r]
    resumo = {"casos": len(resultados), "fatos": fatos,
              "fatos_omitidos": sum(len(r["omitidos"]) for r in resultados),
              "itens_nao_ditos": sum(len(r["nao_ditos"]) for r in resultados),
              "atestados_corretos": f"{sum(atestados)}/{len(atestados)}"}
    if audio and resultados:
        resumo["erro_de_palavras_medio"] = round(
            sum(r["erro_de_palavras"] for r in resultados) / len(resultados), 3)
    return {"redacao": cfg.ollama_modelo if cfg.redacao == "ollama" else cfg.openai_modelo,
            "transcricao": (cfg.whisper_modelo if cfg.transcricao == "local"
                            else cfg.openai_modelo_audio) if audio else None,
            "resumo": resumo, "resultados": resultados}


def main() -> None:
    p = argparse.ArgumentParser(prog="python -m consulta_aberta.avaliacao")
    p.add_argument("--audio", type=Path)
    p.add_argument("--casos", help="identificadores separados por vírgula")
    p.add_argument("--saida", type=Path)
    args = p.parse_args()
    load_dotenv(find_dotenv(usecwd=True))
    casos = carregar_casos()
    if args.casos:
        casos = [c for c in casos if c["id"] in args.casos.split(",")]
    try:
        final = avaliar(Config.do_ambiente(), casos, args.audio,
                        lambda t: print(t, flush=True))
    except (ServicoErro, ValueError) as exc:
        sys.exit(f"Avaliação interrompida: {exc}")
    print(json.dumps(final["resumo"], ensure_ascii=False))
    if args.saida:
        args.saida.write_text(json.dumps(final, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
