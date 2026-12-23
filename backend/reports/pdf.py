from __future__ import annotations

from decimal import Decimal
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
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, TableStyle
from reportlab.platypus import Table as PdfTable

from common.money import format_uzs

from .tables import Table, build_tables, summary_rows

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
        title="PayDeskBot hisoboti",
    )
    story = [
        Paragraph("PayDeskBot hisoboti", TITLE),
        Paragraph(f"{report['date_from']:%d.%m.%Y} - {report['date_to']:%d.%m.%Y}", CELL),
        Spacer(1, 6 * mm),
        _table(Table("", ["Ko'rsatkich", "Summa"], [list(row) for row in summary_rows(report)])),
    ]
    for table in build_tables(report):
        if table.rows:
            story += [Paragraph(escape(table.title), HEADING), _table(table)]
    document.build(story, onFirstPage=_footer, onLaterPages=_footer)
    return buffer.getvalue()


def _table(table: Table) -> PdfTable:
    numeric = [
        any(isinstance(row[i], (Decimal, int)) for row in table.rows) for i in range(len(table.header))
    ]
    body = [
        [Paragraph(escape(text), HEAD_NUMBER if numeric[i] else HEAD) for i, text in enumerate(table.header)]
    ]
    for row in table.rows:
        body.append(
            [
                Paragraph(
                    format_uzs(value) if isinstance(value, Decimal) else escape(str(value)),
                    NUMBER if numeric[i] else CELL,
                )
                for i, value in enumerate(row)
            ]
        )
    weights = [1 if is_number else 1.4 for is_number in numeric]
    widths = [WIDTH * weight / sum(weights) for weight in weights]
    result = PdfTable(body, colWidths=widths, repeatRows=1)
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
