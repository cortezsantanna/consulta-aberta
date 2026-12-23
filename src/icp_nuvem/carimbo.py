"""Bloco visual com QR para o papel. Requer `icp-nuvem[carimbo]`."""

from __future__ import annotations

import io

from pypdf import PdfReader, PdfWriter
from reportlab.graphics.barcode import qr
from reportlab.graphics.shapes import Drawing
from reportlab.lib import colors
from reportlab.lib.units import mm
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas

VALIDADOR_ITI = "https://validar.iti.gov.br"
LADO_QR = 22 * mm


def carimbar(pdf: bytes, assinante: str, documento: str, quando: str, *,
             registro: str = "", url: str = VALIDADOR_ITI, codigo: str = "",
             x_mm: float = 20, y_mm: float = 18, todas_as_paginas: bool = False) -> bytes:
    """
    Desenha o bloco na última página ou em todas. Chame ANTES de assinar.

    registro: conselho profissional, por exemplo "CRM-UF 000000"
    codigo:   código secreto impresso, quando `url` aponta para o documento
              (ver o módulo `validacao`)

    O bloco é informativo. O que vale é a assinatura digital.
    """
    leitor = PdfReader(io.BytesIO(pdf))
    if (leitor.get_fields() or {}) and any(
            c.get("/FT") == "/Sig" and c.get("/V") for c in leitor.get_fields().values()):
        raise ValueError("O PDF já está assinado. O carimbo invalidaria a assinatura.")

    linhas = [("Helvetica-Bold", 8.5, "Documento assinado digitalmente"),
              ("Helvetica", 7.5, "  ·  ".join(p for p in (assinante, registro) if p)),
              ("Helvetica", 7.5, f"{documento}  ·  {quando}")]
    if codigo:
        linhas += [("Helvetica", 7.5, "Leia o QR em validar.iti.gov.br e digite o código:"),
                   ("Helvetica-Bold", 9, codigo)]
    else:
        linhas.append(("Helvetica", 7.5, "Certificado ICP-Brasil. Valide em validar.iti.gov.br"))

    escritor = PdfWriter(clone_from=leitor)
    paginas = escritor.pages if todas_as_paginas else [escritor.pages[-1]]
    for pagina in paginas:
        pagina.merge_page(_bloco(pagina, linhas, url, x_mm * mm, y_mm * mm))
    saida = io.BytesIO()
    escritor.write(saida)
    return saida.getvalue()


def _bloco(pagina, linhas, url, x, y):
    caixa = pagina.mediabox
    x, y = x + float(caixa.left), y + float(caixa.bottom)
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(float(caixa.right), float(caixa.top)))
    texto = max(stringWidth(t, fonte, tam) for fonte, tam, t in linhas)

    # Fundo branco, para o bloco continuar legível sobre papel timbrado.
    c.setFillColor(colors.white)
    c.rect(x - 2 * mm, y - 2 * mm, LADO_QR + texto + 9 * mm, LADO_QR + 4 * mm,
           stroke=0, fill=1)

    widget = qr.QrCodeWidget(url, barLevel="M")
    x0, y0, x1, y1 = widget.getBounds()
    escala = LADO_QR / max(x1 - x0, y1 - y0)
    desenho = Drawing(LADO_QR, LADO_QR, transform=[escala, 0, 0, escala, 0, 0])
    desenho.add(widget)
    desenho.drawOn(c, x, y)

    c.setFillColor(colors.HexColor("#333333"))
    topo = y + LADO_QR - 4.5 * mm
    for i, (fonte, tam, t) in enumerate(linhas):
        c.setFont(fonte, tam)
        c.drawString(x + LADO_QR + 5 * mm, topo - i * 3.8 * mm, t)
    c.save()
    buf.seek(0)
    return PdfReader(buf).pages[0]
