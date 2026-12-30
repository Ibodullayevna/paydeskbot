from __future__ import annotations

from decimal import Decimal
from io import BytesIO
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from common.money import Currency

from .services import STATEMENT

HEADER_FILL = PatternFill("solid", fgColor="E8EEF7")
MONEY_FORMAT = "#,##0.##"


def render(report: dict[str, Any]) -> bytes:
    book = Workbook()
    sheet = book.active
    sheet.title = "Umumiy"
    _write(sheet, 1, ["Hisob-kitob hisoboti"], bold=True)
    _write(sheet, 2, ["Davr", f"{report['date_from']:%d.%m.%Y} - {report['date_to']:%d.%m.%Y}"])
    _write(sheet, 3, ["To'ylar soni", report["orders"]])
    totals = report["totals"]
    _write(sheet, 5, ["Ko'rsatkich", *(Currency(code).label for code in totals)], bold=True, fill=True)
    rows = [(name, label) for name, label in STATEMENT if all(name in figures for figures in totals.values())]
    for index, (name, label) in enumerate(rows, start=6):
        _write(sheet, index, [label, *(figures[name] for figures in totals.values())])
    _fit(sheet)

    sheet = book.create_sheet("Xonandalar")
    _write(sheet, 1, ["Xonanda", "Valyuta", "To'ylar", *(label for _, label in rows)], bold=True, fill=True)
    line = 2
    for artist in report["artists"]:
        for code, figures in artist["currencies"].items():
            values = [figures[name] for name, _ in rows]
            _write(sheet, line, [artist["name"], Currency(code).label, figures["orders"], *values])
            line += 1
    sheet.freeze_panes = "B2"
    _fit(sheet)

    for code, series in report["series"].items():
        sheet = book.create_sheet(f"Davrlar {code}")
        _write(sheet, 1, ["Davr boshi", "Kirim", "To'y xarajatlari", "Sof summa"], bold=True, fill=True)
        for index, row in enumerate(series, start=2):
            _write(sheet, index, [f"{row['period']:%d.%m.%Y}", row["income"], row["spent"], row["net"]])
        sheet.freeze_panes = "A2"
        _fit(sheet)
    buffer = BytesIO()
    book.save(buffer)
    return buffer.getvalue()


def _write(sheet, row: int, values: list[Any], *, bold: bool = False, fill: bool = False) -> None:
    for column, value in enumerate(values, start=1):
        cell = sheet.cell(row=row, column=column)
        cell.value = value
        if isinstance(value, str):
            cell.data_type = "s"  # User text such as "=HYPERLINK(...)" must never become a formula.
        elif isinstance(value, Decimal):
            cell.number_format = MONEY_FORMAT
            cell.alignment = Alignment(horizontal="right")
        if bold:
            cell.font = Font(bold=True)
        if fill:
            cell.fill = HEADER_FILL


def _fit(sheet) -> None:
    for index, column in enumerate(sheet.columns, start=1):
        width = max(
            len(f"{cell.value:,}") if isinstance(cell.value, Decimal) else len(str(cell.value or ""))
            for cell in column
        )
        sheet.column_dimensions[get_column_letter(index)].width = min(max(width + 3, 12), 50)
