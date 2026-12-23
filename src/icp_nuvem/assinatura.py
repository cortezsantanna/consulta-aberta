"""
Assinatura PAdES de um PDF com a chave guardada no PSC.

O pyHanko monta a estrutura e reserva o espaço no PDF. O PSC recebe só o hash
dos atributos assinados. Qualquer desenho na página, como o carimbo visual,
deve ser feito ANTES: mudar o PDF depois invalida a assinatura.
"""

from __future__ import annotations

import asyncio
import hashlib
import io
import logging

from asn1crypto import x509
from pyhanko.pdf_utils.incremental_writer import IncrementalPdfFileWriter
from pyhanko.pdf_utils.reader import PdfFileReader
from pyhanko.sign.fields import SigSeedSubFilter
from pyhanko.sign.signers.pdf_cms import ExternalSigner
from pyhanko.sign.signers.pdf_signer import (
    PdfSignatureMetadata,
    PdfSigner,
    PdfTBSDocument,
)
from pyhanko.sign.validation import async_validate_pdf_signature
from pyhanko_certvalidator import ValidationContext
from pyhanko_certvalidator.registry import SimpleCertificateStore

from .psc import ClientePSC, PscErro

RESERVA_BYTES = 32768  # certificados, assinatura e carimbo do tempo


class AssinaturaErro(RuntimeError):
    """Falha ao montar a assinatura no PDF."""


async def assinar_pdf_async(pdf: bytes, cliente: ClientePSC, token: str, alias: str,
                            certificado: bytes, *, motivo: str | None = None,
                            local: str | None = None, campo: str = "Assinatura",
                            cadeia: list[bytes] = (), carimbador=None
                            ) -> tuple[bytes, bytes]:
    """
    Assina e devolve (pdf_assinado, hash_enviado).

    certificado: DER do titular, como devolvido por `der_do_certificado`
    cadeia:      DER dos certificados intermediários, para embutir no PDF
    carimbador:  TimeStamper do pyHanko, para incluir carimbo do tempo

    O hash enviado serve para a trilha de auditoria. O PDF só é devolvido
    depois de a assinatura recebida ser conferida contra o certificado.
    """
    try:
        cert = x509.Certificate.load(certificado)
        if cert.public_key.algorithm != "rsa":
            raise AssinaturaErro("Só há suporte a certificados RSA.")
        registro = SimpleCertificateStore()
        registro.register(cert)
        for der in cadeia:
            registro.register(x509.Certificate.load(der))

        reserva = ExternalSigner(signing_cert=cert, cert_registry=registro,
                                 signature_value=cert.public_key.byte_size)
        assinador = PdfSigner(PdfSignatureMetadata(
            field_name=campo, subfilter=SigSeedSubFilter.PADES,
            md_algorithm="sha256", reason=motivo, location=local), signer=reserva)
        prep, tbs, saida = await assinador.async_digest_doc_for_signing(
            IncrementalPdfFileWriter(io.BytesIO(pdf)), bytes_reserved=RESERVA_BYTES)

        algoritmo = tbs.md_algorithm
        atributos = await reserva.signed_attrs(
            prep.document_digest, algoritmo, use_pades=True)
        enviado = hashlib.new(algoritmo, atributos.dump()).digest()

        # Só este hash vai ao PSC.
        assinatura, = await asyncio.to_thread(
            cliente.assinar_hashes, token, alias, [enviado], algoritmo)

        final = ExternalSigner(signing_cert=cert, cert_registry=registro,
                               signature_value=assinatura)
        cms = await final.async_sign_prescribed_attributes(
            algoritmo, signed_attrs=atributos, timestamper=carimbador)
        await PdfTBSDocument.async_finish_signing(
            saida, prepared_digest=prep, signature_cms=cms)
        assinado = saida.getvalue()
        info = await _conferir(assinado, (), -1)
    except (PscErro, AssinaturaErro):
        raise
    except Exception as exc:
        raise AssinaturaErro(f"Não foi possível assinar o PDF: {exc}") from exc

    if not (info["intacto"] and info["valida"]):
        raise AssinaturaErro("A assinatura recebida não confere com o certificado.")
    return assinado, enviado


def assinar_pdf(*args, **kwargs) -> tuple[bytes, bytes]:
    """Versão síncrona de `assinar_pdf_async`, com os mesmos argumentos."""
    return asyncio.run(assinar_pdf_async(*args, **kwargs))


async def _conferir(pdf: bytes, raizes, indice: int) -> dict:
    assinaturas = PdfFileReader(io.BytesIO(pdf)).embedded_signatures
    if not assinaturas:
        return {"assinado": False}
    sig = assinaturas[indice]
    contexto = ValidationContext(trust_roots=list(raizes), allow_fetching=False,
                                 revocation_mode="soft-fail")
    # Cadeia não confiável é resultado esperado aqui, não erro a registrar.
    ruido = logging.getLogger("pyhanko.sign.validation.generic_cms")
    nivel = ruido.level
    ruido.setLevel(logging.CRITICAL)
    try:
        estado = await async_validate_pdf_signature(sig, contexto)
    finally:
        ruido.setLevel(nivel)
    cobertura = sig.evaluate_signature_coverage().name
    return {
        "assinado": True,
        "campo": sig.field_name,
        "intacto": bool(estado.intact),
        "valida": bool(estado.valid),
        "cobre_tudo": cobertura == "ENTIRE_FILE",
        "cadeia_confiavel": bool(estado.trusted),
        "assinante": sig.signer_cert.subject.human_friendly,
        "quando": sig.self_reported_timestamp,
        "carimbo_do_tempo": estado.timestamp_validity is not None,
    }


def conferir(pdf: bytes, raizes: list[x509.Certificate] = (), indice: int = -1) -> dict:
    """
    Confere localmente uma assinatura do PDF (por padrão, a última).

    Verifica integridade e assinatura matemática. Não consulta revogação e não
    substitui o validar.iti.gov.br. Sem `raizes`, `cadeia_confiavel` vem False
    porque nenhuma autoridade foi informada.
    """
    try:
        return asyncio.run(_conferir(pdf, raizes, indice))
    except Exception as exc:  # um PDF adulterado pode nem abrir
        return {"assinado": None, "intacto": False, "valida": False,
                "cobre_tudo": False, "cadeia_confiavel": False, "erro": str(exc)}
