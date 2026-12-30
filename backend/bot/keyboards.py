from __future__ import annotations

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo
from django.conf import settings

from groups.processing import Reply


def open_platform() -> InlineKeyboardMarkup | None:
    """Telegram accepts Web App buttons only for HTTPS addresses."""
    if not settings.WEBAPP_URL.startswith("https://"):
        return None
    button = InlineKeyboardButton(
        text="📊 Platformani ochish", web_app=WebAppInfo(url=f"{settings.WEBAPP_URL}/")
    )
    return InlineKeyboardMarkup(inline_keyboard=[[button]])


def reply_buttons(reply: Reply) -> InlineKeyboardMarkup | None:
    if not reply.buttons:
        return None
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=label, callback_data=data) for label, data in reply.buttons]
        ]
    )
