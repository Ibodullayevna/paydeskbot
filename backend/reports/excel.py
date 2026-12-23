from __future__ import annotations

from decimal import Decimal
from io import BytesIO
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from .tables import build_tables, summary_rows

HEADER_FILL = PatternFill("solid", fgColor="E8EEF7")
MONEY_FORMAT = "#,##0"


def render(report: dict[str, Any]) -> bytes:
    book = Workbook()
    sheet = book.active
    sheet.title = "Umumiy"
    _write(sheet, 1, ["PayDeskBot hisoboti", ""], bold=True)
    _write(sheet, 2, ["Davr", f"{report['date_from']:%d.%m.%Y} - {report['date_to']:%d.%m.%Y}"])
    for index, row in enumerate(summary_rows(report), start=4):
        _write(sheet, index, list(row))
    _fit(sheet)
    for table in build_tables(report):
        sheet = book.create_sheet(table.title.replace("'", "ʻ")[:31])
        _write(sheet, 1, table.header, bold=True, fill=True)
        for index, row in enumerate(table.rows, start=2):
            _write(sheet, index, row)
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
