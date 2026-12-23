"""Bot wiring. Handlers hold only conversation logic; all business rules live in the service layer."""

from __future__ import annotations

import logging

from aiogram import Bot, Dispatcher, F
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.client.telegram import TelegramAPIServer
from aiogram.exceptions import TelegramAPIError
from aiogram.fsm.storage.base import BaseStorage
from aiogram.fsm.storage.redis import RedisStorage
from aiogram.types import BotCommand, ErrorEvent, MenuButtonWebApp, WebAppInfo
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

from common.errors import DomainError

from .handlers import expense, income, menu, start
from .middleware import UserMiddleware

logger = logging.getLogger(__name__)


def build_dispatcher(storage: BaseStorage) -> Dispatcher:
    dispatcher = Dispatcher(storage=storage)
    dispatcher.message.filter(F.chat.type == "private")
    for observer in (dispatcher.message, dispatcher.callback_query):
        observer.outer_middleware(UserMiddleware())
    # Routers are module-level objects, so detach them first: tests build more than one dispatcher.
    for module in (start, menu, income, expense):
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
    dispatcher = build_dispatcher(RedisStorage.from_url(f"{settings.REDIS_URL}/2", state_ttl=3600, data_ttl=3600))
    await bot.set_my_commands([
        BotCommand(command="start", description="Asosiy menyu"),
        BotCommand(command="cancel", description="Amalni bekor qilish"),
    ])
    if settings.WEBAPP_URL.startswith("https://"):
        await bot.set_chat_menu_button(
            menu_button=MenuButtonWebApp(text="PayDesk", web_app=WebAppInfo(url=settings.WEBAPP_URL))
        )
    await dispatcher.start_polling(bot, allowed_updates=["message", "callback_query"])
