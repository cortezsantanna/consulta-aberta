"""PDF do documento aprovado."""

from __future__ import annotations

import datetime
import io
import os
from xml.sax.saxutils import escape

import reportlab
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import HRFlowable, KeepTogether, Paragraph, SimpleDocTemplate, Spacer

FONTES = os.path.join(os.path.dirname(reportlab.__file__), "fonts")
pdfmetrics.registerFont(TTFont("CA", os.path.join(FONTES, "Vera.ttf")))
pdfmetrics.registerFont(TTFont("CA-Bold", os.path.join(FONTES, "VeraBd.ttf")))

TEXTO = ParagraphStyle("texto", fontName="CA", fontSize=10, leading=15.5, spaceAfter=5)
ITEM = ParagraphStyle("item", parent=TEXTO, leftIndent=12, bulletIndent=2, spaceAfter=3)
SECAO = ParagraphStyle("secao", fontName="CA-Bold", fontSize=10.5, leading=15,
                       spaceBefore=9, spaceAfter=4, keepWithNext=1)
TITULO = ParagraphStyle("titulo", fontName="CA-Bold", fontSize=15, leading=20, spaceAfter=8)
MIUDO = ParagraphStyle("miudo", parent=TEXTO, fontSize=8.5, leading=12.5, spaceAfter=0,
                       textColor=colors.HexColor("#444444"))
CENTRO = ParagraphStyle("centro", parent=MIUDO, alignment=TA_CENTER)


def _limpo(texto: str) -> str:
    # A fonte não tem setas nem emojis. Trocar é melhor do que imprimir quadrados.
    face = pdfmetrics.getFont("CA").face.charToGlyph
    texto = texto.replace("→", "->")
    return escape("".join(c if ord(c) in face or c in "\n\t" else " " for c in texto))


def gerar_pdf(titulo: str, texto: str, profissional: dict, paciente: str,
              quando: datetime.datetime, *, linha_assinatura: bool, demo: bool = False) -> bytes:
    identificacao = " · ".join(p for p in (profissional["nome"], profissional["registro"]) if p)
    corpo = [
        Paragraph(_limpo(identificacao), MIUDO),
        HRFlowable(width="100%", thickness=0.6, color=colors.HexColor("#999999"),
                   spaceBefore=5, spaceAfter=12),
        Paragraph(_limpo(titulo), TITULO),
        Paragraph(f"Paciente: {_limpo(paciente)}<br/>Data: {quando:%d/%m/%Y}", MIUDO),
        Spacer(1, 10),
    ]
    for linha in texto.splitlines():
        linha = linha.strip()
        if linha.startswith("#"):
            corpo.append(Paragraph(_limpo(linha.lstrip("# ")), SECAO))
        elif linha.startswith(("- ", "* ", "• ")):
            corpo.append(Paragraph(_limpo(linha[2:]), ITEM, bulletText="•"))
        elif linha:
            corpo.append(Paragraph(_limpo(linha), TEXTO))
    if linha_assinatura:
        corpo.append(KeepTogether([
            Spacer(1, 42), HRFlowable(width="55%", thickness=0.6, color=colors.black),
            Spacer(1, 4), Paragraph(_limpo(profissional["nome"]), CENTRO),
            Paragraph(_limpo(profissional["registro"]), CENTRO)]))

    def moldura(c, doc):
        c.saveState()
        if demo:
            c.setFont("CA-Bold", 30)
            c.setFillColor(colors.HexColor("#eeeeee"))
            c.translate(A4[0] / 2, A4[1] / 2)
            c.rotate(45)
            c.drawCentredString(0, 0, "DEMONSTRAÇÃO SEM VALIDADE")
            c.rotate(-45)
            c.translate(-A4[0] / 2, -A4[1] / 2)
        c.setFont("CA", 7.5)
        c.setFillColor(colors.HexColor("#666666"))
        c.drawRightString(A4[0] - 20 * mm, 10 * mm, f"Página {doc.page}")
        c.restoreState()

    saida = io.BytesIO()
    # A margem de baixo reserva o lugar do bloco de assinatura digital.
    SimpleDocTemplate(saida, pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm,
                      topMargin=18 * mm, bottomMargin=(20 if linha_assinatura else 46) * mm,
                      title=titulo, author=profissional["nome"],
                      ).build(corpo, onFirstPage=moldura, onLaterPages=moldura)
    return saida.getvalue()
