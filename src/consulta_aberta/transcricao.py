"""Voz para texto: Whisper no próprio computador (grátis) ou API da OpenAI."""

from __future__ import annotations

import os
import secrets
import threading
from pathlib import Path

from .config import Config
from .rede import ServicoErro, enviar

LIMITE_OPENAI = 25 * 1024 * 1024
_modelos: dict[str, object] = {}
_trava = threading.Lock()


def transcrever(caminho: Path, cfg: Config, avisar=lambda texto: None) -> str:
    texto = (_local if cfg.transcricao == "local" else _openai)(caminho, cfg, avisar)
    if not texto.strip():
        raise ServicoErro("Não encontrei fala no áudio. Verifique o microfone.")
    return texto.strip()


def _local(caminho, cfg, avisar):
    with _trava:
        if cfg.whisper_modelo not in _modelos:
            avisar("Preparando a transcrição. Na primeira vez, o modelo é baixado.")
            from faster_whisper import WhisperModel
            try:
                _modelos[cfg.whisper_modelo] = WhisperModel(
                    cfg.whisper_modelo, device="auto", compute_type="int8",
                    cpu_threads=os.cpu_count() or 4)
            except Exception:
                raise ServicoErro("Não foi possível carregar o modelo de transcrição. "
                                  "Na primeira vez é preciso ter internet.") from None
        try:
            trechos, info = _modelos[cfg.whisper_modelo].transcribe(
                str(caminho), language="pt", vad_filter=True,
                condition_on_previous_text=False, hotwords=cfg.vocabulario or None)
            linhas = []
            for t in trechos:
                linhas.append(t.text.strip())
                if info.duration:
                    avisar(f"Transcrevendo: {min(99, int(100 * t.end / info.duration))}%")
        except Exception:
            raise ServicoErro("Não foi possível ler este áudio.") from None
    return "\n".join(linhas)


def _openai(caminho, cfg, avisar):
    if caminho.stat().st_size > LIMITE_OPENAI:
        raise ServicoErro("O áudio passa de 25 MB, o limite da OpenAI. "
                          "Use a transcrição local.")
    avisar("Transcrevendo")
    # Os modelos antigos usam "language"; o gpt-transcribe usa "languages[]".
    campo = "languages[]" if cfg.openai_modelo_audio == "gpt-transcribe" else "language"
    limite = "consulta" + secrets.token_hex(16)
    partes = [f'--{limite}\r\nContent-Disposition: form-data; name="{n}"\r\n\r\n{v}\r\n'.encode()
              for n, v in (("model", cfg.openai_modelo_audio), (campo, "pt"))]
    partes += [f'--{limite}\r\nContent-Disposition: form-data; name="file"; '
               f'filename="audio{caminho.suffix}"\r\n'
               'Content-Type: application/octet-stream\r\n\r\n'.encode(),
               caminho.read_bytes(), f"\r\n--{limite}--\r\n".encode()]
    resp = enviar(cfg.openai_url + "/audio/transcriptions", b"".join(partes),
                  {"Content-Type": f"multipart/form-data; boundary={limite}",
                   "Authorization": f"Bearer {cfg.openai_chave}"}, "a OpenAI", 900)
    return str(resp.get("text") or "")
