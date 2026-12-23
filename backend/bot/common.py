from __future__ import annotations

import re
from decimal import Decimal

from aiogram.exceptions import TelegramBadRequest
from aiogram.types import CallbackQuery, InlineKeyboardMarkup

from accounts.models import User
from common.actor import Actor
from common.errors import NotFoundError
from common.money import MAX_AMOUNT
from notifications.services import format_day

from .keyboards import Rows, button
from .sections import LIMIT, open_services

AMOUNT = re.compile(r"\d+|\d{1,3}(?:[ .,'\u00a0]\d{3})+")


def parse_amount(text: str | None) -> Decimal | None:
    """Accept 500000, 500 000 and 500.000. Anything unclear, such as 10.5, is refused."""
    cleaned = re.sub(r"\s*(so'?m|uzs|сум)\s*$", "", (text or "").strip(), flags=re.IGNORECASE)
    if not AMOUNT.fullmatch(cleaned):
        return None
    amount = Decimal(re.sub(r"\D", "", cleaned))
    return amount if 0 < amount <= MAX_AMOUNT else None


def bot_actor(user: User) -> Actor:
    return Actor(user, source="BOT")


def service_buttons(user: User, prefix: str) -> Rows:
    return [[button(f"{s.title}, {format_day(s.event_date)}"[:60], f"{prefix}:service:{s.pk}")]
            for s in open_services(user)[:LIMIT]]


def service_title(user: User, service_id: int) -> str:
    service = open_services(user).filter(pk=service_id).first()
    if service is None:
        raise NotFoundError("Xizmat topilmadi yoki yopilgan.")
    return service.title


async def show(query: CallbackQuery, text: str, markup: InlineKeyboardMarkup | None = None) -> None:
    """Replace the current screen; send a new message if the old one can no longer be edited."""
    text = text[:4000]
    try:
        await query.message.edit_text(text, reply_markup=markup)
    except TelegramBadRequest as exc:
        if "not modified" not in str(exc):
            await query.bot.send_message(query.from_user.id, text, reply_markup=markup)
    await query.answer()


