"""Bot wiring. Handlers hold only conversation logic; all business rules live in the service layer."""

from __future__ import annotations

import logging

from aiogram import Bot, Dispatcher
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.client.telegram import TelegramAPIServer
from aiogram.exceptions import TelegramAPIError
from aiogram.types import BotCommand, BotCommandScopeAllPrivateChats, ErrorEvent, MenuButtonWebApp, WebAppInfo
from django.conf import settings
from django.core.cache import cache
from django.core.exceptions import ImproperlyConfigured

from common.errors import DomainError
from groups.views import BOT_STATE

from .handlers import group, start

logger = logging.getLogger(__name__)
UPDATES = ["message", "edited_message", "callback_query", "my_chat_member"]


def build_dispatcher() -> Dispatcher:
    dispatcher = Dispatcher()
    # Routers are module-level objects, so detach them first: tests build more than one dispatcher.
    for module in (start, group):
        module.router._parent_router = None
        dispatcher.include_router(module.router)
    dispatcher.errors.register(on_error)
    return dispatcher


async def on_error(event: ErrorEvent) -> bool:
    """Tell the user what happened; log everything that is not an expected business error."""
    if isinstance(event.exception, DomainError):
        text = event.exception.message
    else:
        logger.error("Bot update failed", exc_info=event.exception)
        text = "Xatolik yuz berdi. Birozdan keyin qayta urinib ko'ring."
    try:
        if event.update.callback_query:
            await event.update.callback_query.answer(text[:200], show_alert=True)
        elif event.update.message:
            await event.update.message.answer(text)
    except TelegramAPIError:
        logger.warning("Could not report an error to the user")
    return True


async def run() -> None:
    if not settings.TELEGRAM_BOT_TOKEN:
        raise ImproperlyConfigured("TELEGRAM_BOT_TOKEN is required to run the bot")
    session = AiohttpSession(api=TelegramAPIServer.from_base(settings.TELEGRAM_API_BASE))
    bot = Bot(settings.TELEGRAM_BOT_TOKEN, session=session)
    dispatcher = build_dispatcher()
    me = await bot.get_me()
    await cache.aset(BOT_STATE, bool(me.can_read_all_group_messages), None)
    if not me.can_read_all_group_messages:
        logger.warning(
            "Group privacy is on: the bot sees messages only in groups where it is an administrator. "
            "Turn it off with /setprivacy in @BotFather, then add the bot to the groups again."
        )
    await bot.set_my_commands(
        [BotCommand(command="start", description="Boshlash")], scope=BotCommandScopeAllPrivateChats()
    )
    if settings.WEBAPP_URL.startswith("https://"):
        await bot.set_chat_menu_button(
            menu_button=MenuButtonWebApp(text="Platforma", web_app=WebAppInfo(url=settings.WEBAPP_URL))
        )
    # Updates that arrived while the bot was down stay with Telegram for 24 hours and are read now.
    await dispatcher.start_polling(bot, allowed_updates=UPDATES)
