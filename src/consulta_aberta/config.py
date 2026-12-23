"""Configuração lida de variáveis de ambiente ou do arquivo .env."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

OPENAI = "https://api.openai.com/v1"
LOCAIS = ("127.0.0.1", "localhost", "::1")


def destino(url: str) -> str:
    """Para onde os dados vão, em palavras."""
    host = urlsplit(url).hostname or ""
    return "neste computador" if host in LOCAIS else f"enviado para {host}"


def _url_segura(nome: str, url: str) -> str:
    partes = urlsplit(url)
    if partes.scheme != "https" and partes.hostname not in LOCAIS:
        raise ValueError(f"{nome} precisa usar https, porque leva dados de saúde.")
    return url.rstrip("/")


@dataclass
class Config:
    porta: int = 5077
    transcricao: str = "local"            # local | openai
    whisper_modelo: str = "large-v3-turbo"
    vocabulario: str = ""                 # termos que a transcrição local costuma errar
    redacao: str = "ollama"               # ollama | openai
    ollama_url: str = "http://127.0.0.1:11434"
    ollama_modelo: str = "qwen3:8b"
    ollama_contexto: int = 16384
    openai_url: str = OPENAI
    openai_chave: str = field(default="", repr=False)
    openai_modelo: str = "gpt-6-luna"
    openai_modelo_audio: str = "gpt-transcribe"
    modelos_extra: Path | None = None
    psc_base: str = ""
    psc_client_id: str = ""
    psc_client_secret: str = field(default="", repr=False)
    psc_redirect: str = ""
    psc_prefixo: str = "/v0/oauth"
    psc_codificacao_hash: str = "base64"
    demo: bool = False

    def __post_init__(self):
        if self.transcricao not in ("local", "openai"):
            raise ValueError("TRANSCRICAO deve ser local ou openai.")
        if self.redacao not in ("ollama", "openai"):
            raise ValueError("REDACAO deve ser ollama ou openai.")
        self.ollama_url = _url_segura("OLLAMA_URL", self.ollama_url)
        self.openai_url = _url_segura("OPENAI_URL", self.openai_url)
        if "openai" in (self.transcricao, self.redacao) and not self.openai_chave and not self.demo:
            raise ValueError("Falta OPENAI_API_KEY para usar o serviço da OpenAI.")
        if not self.psc_redirect:
            self.psc_redirect = f"http://127.0.0.1:{self.porta}/psc/retorno"

    @classmethod
    def do_ambiente(cls, **forcar) -> "Config":
        e = os.environ.get
        chave = e("OPENAI_API_KEY", "").strip()
        valores = dict(
            porta=int(e("PORTA", "5077")),
            transcricao=e("TRANSCRICAO", "local").strip().lower(),
            whisper_modelo=e("WHISPER_MODELO", cls.whisper_modelo).strip(),
            vocabulario=e("VOCABULARIO", "").strip(),
            redacao=e("REDACAO", "openai" if chave else "ollama").strip().lower(),
            ollama_url=e("OLLAMA_URL", cls.ollama_url).strip(),
            ollama_modelo=e("OLLAMA_MODELO", cls.ollama_modelo).strip(),
            ollama_contexto=int(e("OLLAMA_CONTEXTO", "16384")),
            openai_url=e("OPENAI_URL", OPENAI).strip(),
            openai_chave=chave,
            openai_modelo=e("OPENAI_MODELO", cls.openai_modelo).strip(),
            openai_modelo_audio=e("OPENAI_MODELO_AUDIO", cls.openai_modelo_audio).strip(),
            modelos_extra=Path(e("MODELOS_EXTRA")) if e("MODELOS_EXTRA") else None,
            psc_base=e("PSC_BASE", "").strip(),
            psc_client_id=e("PSC_CLIENT_ID", "").strip(),
            psc_client_secret=e("PSC_CLIENT_SECRET", "").strip(),
            psc_redirect=e("PSC_REDIRECT", "").strip(),
            psc_prefixo=e("PSC_PREFIXO", "/v0/oauth").strip(),
            psc_codificacao_hash=e("PSC_CODIFICACAO_HASH", "base64").strip(),
        )
        return cls(**{**valores, **forcar})

    @property
    def assinatura(self) -> bool:
        return bool(self.psc_base and self.psc_client_id and self.psc_client_secret)

    @property
    def destino_audio(self) -> str:
        return "neste computador" if self.transcricao == "local" else destino(self.openai_url)

    @property
    def destino_texto(self) -> str:
        if self.demo:
            return "texto pronto de demonstração, sem IA"
        return destino(self.ollama_url if self.redacao == "ollama" else self.openai_url)
