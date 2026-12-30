"""Telegram wording of reports. Plain text, so nothing written by users can break the message."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

from common.money import format_money

from .services import ALWAYS_SHOWN, STATEMENT

SECTIONS = {
    "income": "",
    "admin_fee": "",
    "artist_share": "",
    "artist_opening": "",
    "received": "",
}


def day_label(start: date, end: date) -> str:
    return f"{start:%d.%m.%Y}" if start == end else f"{start:%d.%m.%Y} - {end:%d.%m.%Y}"


def statement(figures: dict[str, Any], currency: str) -> str:
    lines = []
    for name, label in STATEMENT:
        value = Decimal(figures[name])
        if not value and name not in ALWAYS_SHOWN:
            continue
        if name in SECTIONS and lines:
            lines.append("")
        lines.append(f"{label}: {format_money(value, currency)}")
    return "\n".join(lines)


def report(
    title: str,
    start: date,
    end: date,
    currencies: dict[str, dict[str, Any]],
    *,
    orders: int,
    version: int = 1,
) -> str:
    head = [f"📊 {title}", f"📅 {day_label(start, end)}"]
    if version > 1:
        head.append(f"Yangilangan hisobot, {version}-versiya")
    head.append(f"To'ylar soni: {orders}")
    body = [statement(figures, currency) for currency, figures in currencies.items()]
    return "\n".join(head) + "\n\n" + ("\n\n➖➖➖\n\n".join(body) if body else "Bu davrda operatsiya yo'q.")


def split(text: str, limit: int = 4000) -> list[str]:
    """Telegram accepts 4096 characters per message. Cut at line ends."""
    parts, current = [], ""
    for line in text.split("\n"):
        if len(current) + len(line) + 1 > limit:
            parts.append(current)
            current = ""
        current = f"{current}\n{line}" if current else line
    return [*parts, current]
