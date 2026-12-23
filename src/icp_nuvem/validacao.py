"""
Validação pelo QR no validar.iti.gov.br, no protocolo de documentos de saúde.

    1. o QR impresso traz o endereço do documento na sua aplicação
    2. quem confere lê o QR no site do ITI e digita o código impresso
    3. o ITI chama  GET <endereço>?_format=application/validador-iti+json&_secretCode=<código>
    4. a aplicação responde com `resposta_iti(url_do_pdf)`:
       401 se o código estiver errado, 404 se o documento não existir

Este módulo só gera e compara códigos. Guardar o PDF, controlar a validade e
limitar tentativas ficam por conta da aplicação.
"""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets

FORMATO_ITI = "application/validador-iti+json"
# Sem 0/O e 1/I/L, porque o código é lido de um papel impresso.
ALFABETO = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"


def novo_acesso() -> tuple[str, str]:
    """(token para a URL, código para imprimir) de um documento novo."""
    return secrets.token_urlsafe(24), "".join(secrets.choice(ALFABETO) for _ in range(10))


def _normalizar(codigo: str) -> bytes:
    return re.sub(r"[^A-Z0-9]", "", str(codigo or "").upper()).encode()


def resumo_do_codigo(codigo: str, token: str) -> str:
    """O que guardar no banco no lugar do código."""
    return hmac.new(token.encode(), _normalizar(codigo), hashlib.sha256).hexdigest()


def codigo_confere(codigo: str, token: str, resumo: str) -> bool:
    return hmac.compare_digest(resumo_do_codigo(codigo, token), resumo)


def resposta_iti(url_do_pdf: str) -> dict:
    """Corpo JSON esperado pelo validador do ITI."""
    return {"version": "1.0.0",
            "prescription": {"signatureFiles": [{"url": url_do_pdf}]}}
