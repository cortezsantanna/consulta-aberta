"""Chamadas HTTP em JSON. As mensagens de erro nunca incluem o conteúdo enviado."""

from __future__ import annotations

import json
import urllib.error
import urllib.request


class ServicoErro(RuntimeError):
    """Falha de um serviço de transcrição ou redação, com mensagem para a tela."""


class _SemRedirecionar(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def enviar(url: str, corpo: bytes, cabecalhos: dict, servico: str, timeout: float) -> dict:
    req = urllib.request.Request(url, data=corpo, headers=cabecalhos)
    try:
        with urllib.request.build_opener(_SemRedirecionar).open(req, timeout=timeout) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as exc:
        motivos = {401: "a chave de acesso foi recusada",
                   404: "o modelo ou o endereço não foi encontrado",
                   413: "o arquivo é grande demais",
                   429: "o limite de uso ou os créditos acabaram"}
        motivo = motivos.get(exc.code, f"código {exc.code}")
        raise ServicoErro(f"{servico} não atendeu: {motivo}.") from None
    except (OSError, ValueError):
        raise ServicoErro(f"Não foi possível falar com {servico}. "
                          "Verifique se o serviço está ligado e a conexão.") from None


def enviar_json(url: str, dados: dict, servico: str, chave: str = "",
                timeout: float = 900) -> dict:
    cab = {"Content-Type": "application/json"}
    if chave:
        cab["Authorization"] = f"Bearer {chave}"
    return enviar(url, json.dumps(dados).encode(), cab, servico, timeout)
