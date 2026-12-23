from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery, Message, TelegramObject
from asgiref.sync import sync_to_async

from accounts.models import User

NOT_REGISTERED = "Siz ro'yxatdan o'tmagansiz. Administratordan taklif havolasini so'rang."


def load_user(telegram_id: int) -> User | None:
    user = User.objects.filter(telegram_id=telegram_id, is_active=True).first()
    if user and user.bot_blocked:  # Writing to the bot proves that it is no longer blocked.
        User.objects.filter(pk=user.pk).update(bot_blocked=False)
        user.bot_blocked = False
    return user


class UserMiddleware(BaseMiddleware):
    """Load the account again for every update, so a revoked role or access takes effect at once."""

    async def __call__(
        self, handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]], event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        sender = event.from_user
        user = await sync_to_async(load_user)(sender.id) if sender else None
        data["user"] = user
        if user is None and not (isinstance(event, Message) and (event.text or "").startswith("/start")):
            if isinstance(event, CallbackQuery):
                await event.answer(NOT_REGISTERED, show_alert=True)
            else:
                await event.answer(NOT_REGISTERED)
            return None
        return await handler(event, data)
