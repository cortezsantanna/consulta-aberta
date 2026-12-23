"""
Cliente do padrão DOC-ICP-17.01: assinatura com certificado em nuvem.

O fluxo tem quatro passos:

    1. /authorize               o titular aprova no app do certificado (OAuth2 + PKCE)
    2. /token                   o code vira access_token
    3. /certificate-discovery   descobre o certificado do titular
    4. /signature               envia o HASH e recebe a assinatura

O PSC recebe apenas o hash. O PDF não sai da aplicação.

Endereços e caminhos são configuráveis porque cada PSC pode divergir em
detalhes. Confirme os valores no manual do seu provedor.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import json
import secrets
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field

OIDS = {
    "sha256": "2.16.840.1.101.3.4.2.1",
    "sha384": "2.16.840.1.101.3.4.2.2",
    "sha512": "2.16.840.1.101.3.4.2.3",
}

CAMINHOS = {
    "authorize": "/authorize",
    "token": "/token",
    "certificados": "/certificate-discovery",
    "assinatura": "/signature",
}


class PscErro(RuntimeError):
    """Falha na conversa com o PSC. `codigo` traz o status HTTP, quando houver."""

    def __init__(self, mensagem: str, codigo: int | None = None, detalhe: str = ""):
        super().__init__(mensagem)
        self.codigo = codigo
        self.detalhe = detalhe


def gerar_pkce() -> tuple[str, str]:
    """
    Devolve (verifier, challenge) para o PKCE S256.

    Guarde o verifier na sessão do servidor. Ele só é enviado na troca do code.
    """
    verifier = secrets.token_urlsafe(64)
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return verifier, base64.urlsafe_b64encode(digest).decode().rstrip("=")


def der_do_certificado(item: dict) -> bytes:
    """Bytes DER do certificado devolvido por `ClientePSC.certificados`."""
    for chave in ("certificate", "certificate_data", "content", "value"):
        texto = item.get(chave)
        if not texto:
            continue
        # Vem em base64, às vezes embrulhado em PEM.
        if "BEGIN CERTIFICATE" in texto:
            texto = "".join(l for l in texto.splitlines() if "CERTIFICATE" not in l)
        return _b64(texto)
    raise PscErro("O PSC devolveu o certificado em um campo desconhecido.")


class _SemRedirecionar(urllib.request.HTTPRedirectHandler):
    """Seguir redirecionamento levaria o token para outro endereço."""

    def redirect_request(self, *args, **kwargs):
        return None


@dataclass
class ClientePSC:
    """
    Conexão com um PSC.

    base:             endereço do PSC, por exemplo "https://certificado.vidaas.com.br"
    client_id:        identificação da aplicação cadastrada no PSC
    client_secret:    segredo da aplicação. Leia de variável de ambiente.
    redirect_uri:     endereço cadastrado para onde o titular volta
    codificacao_hash: "base64" (padrão da norma) ou "hex", se o PSC exigir
    """

    base: str
    client_id: str
    client_secret: str = field(repr=False)
    redirect_uri: str
    prefixo: str = "/v0/oauth"
    timeout: float = 60
    codificacao_hash: str = "base64"
    caminhos: dict = field(default_factory=dict)

    def __post_init__(self):
        partes = urllib.parse.urlsplit(self.base)
        local = partes.hostname in ("127.0.0.1", "localhost", "::1")
        if partes.scheme != "https" and not (partes.scheme == "http" and local):
            raise ValueError("O endereço do PSC precisa usar https.")
        if self.codificacao_hash not in ("base64", "hex"):
            raise ValueError('codificacao_hash deve ser "base64" ou "hex".')
        desconhecidos = set(self.caminhos) - set(CAMINHOS)
        if desconhecidos:
            raise ValueError(f"Caminho desconhecido: {', '.join(sorted(desconhecidos))}")
        self.caminhos = {**CAMINHOS, **self.caminhos}

    def _url(self, nome: str) -> str:
        return self.base.rstrip("/") + self.prefixo + self.caminhos[nome]

    def _pedir(self, url, dados=None, token="", formulario=False) -> dict:
        cab = {"Accept": "application/json"}
        if token:
            cab["Authorization"] = f"Bearer {token}"
        corpo = None
        if dados is not None:
            if formulario:
                corpo = urllib.parse.urlencode(dados).encode()
                cab["Content-Type"] = "application/x-www-form-urlencoded"
            else:
                corpo = json.dumps(dados).encode()
                cab["Content-Type"] = "application/json"

        req = urllib.request.Request(url, data=corpo, headers=cab)
        try:
            abridor = urllib.request.build_opener(_SemRedirecionar)
            with abridor.open(req, timeout=self.timeout) as resp:
                bruto = resp.read()
        except urllib.error.HTTPError as exc:
            detalhe = exc.read().decode("utf-8", "replace")[:400]
            raise PscErro(_mensagem(exc.code), exc.code, detalhe) from exc
        except OSError as exc:  # inclui URLError e tempo esgotado
            raise PscErro(f"Não foi possível falar com o PSC: {exc}") from exc

        try:
            resposta = json.loads(bruto)
        except ValueError as exc:
            raise PscErro("O PSC respondeu em um formato inesperado.") from exc
        if not isinstance(resposta, dict):
            raise PscErro("O PSC respondeu em um formato inesperado.")
        return resposta

    # 1 ---------------------------------------------------------------------

    def url_autorizacao(self, challenge: str, estado: str, cpf: str = "",
                        escopo: str = "single_signature", duracao: int = 300) -> str:
        """
        URL em que o titular aprova o acesso.

        `estado` deve ser aleatório, guardado na sessão e conferido na volta.

        escopo:
            single_signature   uma assinatura por aprovação
            multi_signature    vários hashes em uma única requisição
            signature_session  várias requisições até o token vencer. Tudo o que
                               for enviado nesse período é assinado sem novo aval.
        """
        if not estado:
            raise ValueError("Informe um estado aleatório.")
        params = {
            "response_type": "code",
            "client_id": self.client_id,
            "redirect_uri": self.redirect_uri,
            "scope": escopo,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
            "state": estado,
            "lifetime": str(duracao),
        }
        if cpf:
            params["login_hint"] = _digitos(cpf)
        return self._url("authorize") + "?" + urllib.parse.urlencode(params)

    # 2 ---------------------------------------------------------------------

    def trocar_code(self, code: str, verifier: str, cpf_esperado: str = "") -> dict:
        """
        Troca o code pelo token e devolve a resposta inteira do PSC.

        Com `cpf_esperado`, recusa a autorização dada por outra pessoa.
        """
        resp = self._pedir(self._url("token"), {
            "grant_type": "authorization_code",
            "client_id": self.client_id,
            "client_secret": self.client_secret,
            "code": code,
            "code_verifier": verifier,
            "redirect_uri": self.redirect_uri,
        }, formulario=True)
        if not resp.get("access_token"):
            raise PscErro("O PSC não devolveu o token de acesso.")
        if cpf_esperado:
            autorizou = _digitos(resp.get("authorized_identification"))
            if autorizou != _digitos(cpf_esperado):
                raise PscErro("Quem autorizou não é o titular esperado.")
        return resp

    # 3 ---------------------------------------------------------------------

    def certificados(self, token: str) -> list[dict]:
        """Certificados do titular. Cada item tem `alias` e `certificate`."""
        lista = self._pedir(self._url("certificados"), token=token).get("certificates")
        if not lista:
            raise PscErro("Nenhum certificado ativo encontrado nesta conta.")
        return lista

    # 4 ---------------------------------------------------------------------

    def assinar_hashes(self, token: str, alias: str, hashes: list[bytes],
                       algoritmo: str = "sha256") -> list[bytes]:
        """Envia hashes em bytes e devolve as assinaturas RAW, na mesma ordem."""
        if not hashes:
            return []
        if algoritmo not in OIDS:
            raise PscErro(f"Algoritmo de hash não suportado: {algoritmo}")
        tamanho = hashlib.new(algoritmo).digest_size
        if any(len(h) != tamanho for h in hashes):
            raise ValueError(f"Cada hash {algoritmo} deve ter {tamanho} bytes.")

        resp = self._pedir(self._url("assinatura"), {"hashes": [{
            "id": str(i),
            "alias": alias,
            "hash": h.hex() if self.codificacao_hash == "hex" else base64.b64encode(h).decode(),
            "hash_algorithm": OIDS[algoritmo],
            "signature_format": "RAW",
        } for i, h in enumerate(hashes)]}, token=token)

        # O padrão não garante a ordem da resposta, por isso o casamento é pelo id.
        por_id = {str(s.get("id")): s.get("raw_signature")
                  for s in resp.get("signatures") or []}
        esperados = [str(i) for i in range(len(hashes))]
        if sorted(por_id) != sorted(esperados) or not all(por_id.values()):
            raise PscErro("O PSC não devolveu uma assinatura para cada hash.")
        return [_b64(por_id[i]) for i in esperados]


def _digitos(texto) -> str:
    return "".join(ch for ch in str(texto or "") if ch.isdigit())


def _b64(texto: str) -> bytes:
    try:
        return base64.b64decode("".join(texto.split()), validate=True)
    except (binascii.Error, ValueError) as exc:
        raise PscErro("O PSC devolveu um valor em base64 inválido.") from exc


def _mensagem(codigo: int) -> str:
    if codigo in (400, 422):
        return "O PSC recusou o pedido."
    if codigo == 401:
        return "A autorização expirou ou é inválida. Autorize de novo."
    if codigo == 403:
        return "O PSC negou o acesso. Verifique o certificado e o cadastro da aplicação."
    if codigo == 404:
        return "Endereço não encontrado no PSC. Verifique base, prefixo e caminhos."
    if codigo == 429:
        return "O PSC pediu para aguardar antes de tentar de novo."
    if codigo >= 500:
        return "O PSC está indisponível no momento."
    return f"O PSC respondeu com o código {codigo}."
