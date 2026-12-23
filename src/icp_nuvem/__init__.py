"""Assinatura PAdES com certificado ICP-Brasil em nuvem (DOC-ICP-17.01)."""

from .assinatura import AssinaturaErro, assinar_pdf, assinar_pdf_async, conferir
from .psc import ClientePSC, PscErro, der_do_certificado, gerar_pkce

__all__ = ["AssinaturaErro", "ClientePSC", "PscErro", "assinar_pdf",
           "assinar_pdf_async", "conferir", "der_do_certificado", "gerar_pkce"]
__version__ = "0.1.0"
