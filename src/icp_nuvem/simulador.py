"""
PSC simulado, para desenvolver e testar sem credenciais.

    python -m icp_nuvem.simulador      # http://127.0.0.1:5099

O certificado é autoassinado e gerado em memória. A estrutura do PDF fica
correta, mas a assinatura NÃO tem validade jurídica nem cadeia ICP-Brasil.
Aprova tudo sozinho: nunca exponha este servidor.
"""

from __future__ import annotations

import base64
import datetime
import hashlib
import os
import secrets

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa, utils
from cryptography.x509.oid import NameOID
from flask import Flask, jsonify, redirect, request

ALIAS = "e-CPF-de-teste"
TITULAR = "TITULAR DE TESTE:00000000191"
OID_SHA256 = "2.16.840.1.101.3.4.2.1"


def criar_certificado(bits: int = 2048):
    chave = rsa.generate_private_key(public_exponent=65537, key_size=bits)
    nome = x509.Name([
        x509.NameAttribute(NameOID.COUNTRY_NAME, "BR"),
        x509.NameAttribute(NameOID.ORGANIZATION_NAME, "PSC SIMULADO"),
        x509.NameAttribute(NameOID.ORGANIZATIONAL_UNIT_NAME, "Nao e ICP-Brasil"),
        x509.NameAttribute(NameOID.COMMON_NAME, TITULAR),
    ])
    agora = datetime.datetime.now(datetime.timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(nome).issuer_name(nome)
            .public_key(chave.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(agora - datetime.timedelta(days=1))
            .not_valid_after(agora + datetime.timedelta(days=30))
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), True)
            .add_extension(x509.KeyUsage(
                digital_signature=True, content_commitment=True,
                key_encipherment=False, data_encipherment=False,
                key_agreement=False, key_cert_sign=False, crl_sign=False,
                encipher_only=False, decipher_only=False), True)
            .sign(chave, hashes.SHA256()))
    return chave, cert


def criar_app(bits: int = 2048, codificacao_hash: str = "base64") -> Flask:
    app = Flask(__name__)
    chave, cert = criar_certificado(bits)
    codes: dict[str, dict] = {}
    tokens: dict[str, dict] = {}

    def erro(tipo, descricao, status=400):
        return jsonify(error=tipo, error_description=descricao), status

    def token_atual():
        return request.headers.get("Authorization", "").removeprefix("Bearer ")

    @app.get("/v0/oauth/authorize")
    def authorize():
        a = request.args
        for nome in ("client_id", "redirect_uri", "code_challenge", "state"):
            if not a.get(nome):
                return erro("invalid_request", f"falta {nome}")
        if a.get("code_challenge_method") != "S256":
            return erro("invalid_request", "só S256")
        code = secrets.token_urlsafe(24)
        codes[code] = {"challenge": a["code_challenge"], "cpf": a.get("login_hint", ""),
                       "redirect": a["redirect_uri"],
                       "scope": a.get("scope", "single_signature")}
        junta = "&" if "?" in a["redirect_uri"] else "?"
        return redirect(f"{a['redirect_uri']}{junta}code={code}&state={a['state']}")

    @app.post("/v0/oauth/token")
    def token():
        f = request.form
        dados = codes.pop(f.get("code", ""), None)
        if not dados or f.get("redirect_uri") != dados["redirect"]:
            return erro("invalid_grant", "code inválido")
        calculado = base64.urlsafe_b64encode(hashlib.sha256(
            f.get("code_verifier", "").encode()).digest()).decode().rstrip("=")
        if calculado != dados["challenge"]:
            return erro("invalid_grant", "code_verifier não confere")
        novo = secrets.token_urlsafe(32)
        tokens[novo] = dados
        return jsonify(access_token=novo, token_type="Bearer", expires_in=300,
                       authorized_identification=dados["cpf"] or "00000000191",
                       scope=dados["scope"])

    @app.get("/v0/oauth/certificate-discovery")
    def certificados():
        if token_atual() not in tokens:
            return erro("invalid_token", "token inválido", 401)
        der = cert.public_bytes(serialization.Encoding.DER)
        return jsonify(certificates=[{"alias": ALIAS,
                                      "certificate": base64.b64encode(der).decode()}])

    @app.post("/v0/oauth/signature")
    def assinatura():
        sessao = tokens.get(token_atual())
        if sessao is None:
            return erro("invalid_token", "token inválido", 401)
        pedidos = (request.get_json(silent=True) or {}).get("hashes") or []
        if not pedidos:
            return erro("invalid_request", "sem hashes")
        if sessao["scope"] == "single_signature" and len(pedidos) > 1:
            return erro("invalid_scope", "single_signature assina um hash só")
        saida = []
        for p in pedidos:
            try:
                bruto = (bytes.fromhex(p["hash"]) if codificacao_hash == "hex"
                         else base64.b64decode(p["hash"], validate=True))
            except (KeyError, ValueError):
                return erro("invalid_request", "hash ilegível")
            if p.get("alias") != ALIAS or p.get("hash_algorithm") != OID_SHA256 or len(bruto) != 32:
                return erro("invalid_request", "alias, algoritmo ou hash inválido")
            valor = chave.sign(bruto, padding.PKCS1v15(), utils.Prehashed(hashes.SHA256()))
            saida.append({"id": p.get("id"), "raw_signature": base64.b64encode(valor).decode()})
        if sessao["scope"] != "signature_session":
            tokens.pop(token_atual(), None)  # uso único, como manda o padrão
        # Ordem invertida de propósito: o cliente precisa casar pelo id.
        return jsonify(signatures=saida[::-1])

    return app


if __name__ == "__main__":
    porta = int(os.environ.get("PSC_SIMULADO_PORTA", "5099"))
    print(f"PSC simulado em http://127.0.0.1:{porta} (sem validade jurídica)")
    criar_app().run(host="127.0.0.1", port=porta)
