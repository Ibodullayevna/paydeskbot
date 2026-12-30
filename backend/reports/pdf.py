from __future__ import annotations

from io import BytesIO
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from common.money import Currency, format_money

from .services import ALWAYS_SHOWN, STATEMENT

FONTS = Path(__file__).parent / "fonts"
pdfmetrics.registerFont(TTFont("Body", FONTS / "DejaVuSans.ttf"))
pdfmetrics.registerFont(TTFont("BodyBold", FONTS / "DejaVuSans-Bold.ttf"))

INK = colors.HexColor("#14213D")
LINE = colors.HexColor("#D9DEE7")
TITLE = ParagraphStyle("title", fontName="BodyBold", fontSize=16, leading=20, textColor=INK)
HEADING = ParagraphStyle(
    "heading",
    fontName="BodyBold",
    fontSize=11,
    leading=15,
    spaceBefore=12,
    spaceAfter=5,
    textColor=INK,
    keepWithNext=True,
)
CELL = ParagraphStyle("cell", fontName="Body", fontSize=8, leading=10.5)
NUMBER = ParagraphStyle("number", parent=CELL, alignment=2)
HEAD = ParagraphStyle("head", parent=CELL, fontName="BodyBold")
HEAD_NUMBER = ParagraphStyle("head_number", parent=HEAD, alignment=2)
WIDTH = A4[0] - 30 * mm


def render(report: dict[str, Any]) -> bytes:
    buffer = BytesIO()
    document = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=15 * mm,
        rightMargin=15 * mm,
        topMargin=15 * mm,
        bottomMargin=15 * mm,
        title="Hisob-kitob hisoboti",
    )
    period = f"{report['date_from']:%d.%m.%Y} - {report['date_to']:%d.%m.%Y}"
    story = [
        Paragraph("Hisob-kitob hisoboti", TITLE),
        Paragraph(f"{period}. To'ylar soni: {report['orders']}", CELL),
        Spacer(1, 4 * mm),
    ]
    artists = report["artists"]
    if not artists:
        story.append(Paragraph("Bu davrda operatsiya yo'q.", CELL))
    if len(artists) > 1:
        story += [Paragraph("Jami", HEADING), _statement(report["totals"])]
    for artist in artists:
        name = f"{escape(artist['name'])} ({artist['orders']} ta to'y)"
        story += [Paragraph(name, HEADING), _statement(artist["currencies"])]
    document.build(story, onFirstPage=_footer, onLaterPages=_footer)
    return buffer.getvalue()


def _statement(currencies: dict[str, dict[str, Any]]) -> Table:
    """Figures one under another, one column per currency."""
    body = [
        [Paragraph("Ko'rsatkich", HEAD)]
        + [Paragraph(Currency(code).label, HEAD_NUMBER) for code in currencies]
    ]
    for name, label in STATEMENT:
        values = [figures.get(name) for figures in currencies.values()]
        if None in values or (name not in ALWAYS_SHOWN and not any(values)):
            continue
        body.append(
            [Paragraph(label, CELL)]
            + [
                Paragraph(format_money(value, code), NUMBER)
                for code, value in zip(currencies, values, strict=True)
            ]
        )
    result = Table(
        body, colWidths=[WIDTH - 45 * mm * len(currencies)] + [45 * mm] * len(currencies), repeatRows=1
    )
    result.setStyle(
        TableStyle(
            [
                ("LINEBELOW", (0, 0), (-1, -1), 0.5, LINE),
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#F3F6FB")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]
        )
    )
    return result


def _footer(canvas, document) -> None:
    canvas.setFont("Body", 7)
    canvas.setFillColor(colors.grey)
    canvas.drawRightString(A4[0] - 15 * mm, 8 * mm, str(document.page))
