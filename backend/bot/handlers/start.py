"""The private chat. Reports and statistics live in the web platform, so there is no menu here."""

from aiogram import F, Router
from aiogram.filters import CommandObject, CommandStart
from aiogram.types import Message
from asgiref.sync import sync_to_async

from accounts.services import InviteService
from bot.keyboards import open_platform
from bot.users import NOT_REGISTERED, load_user

router = Router(name="start")
router.message.filter(F.chat.type == "private")
INVITE_PREFIX = "inv_"
HINT = "Hisob-kitoblarni xonandaning guruhiga yozing. Hisobotlar va balanslar platformada."


@router.message(CommandStart())
async def start(message: Message, command: CommandObject) -> None:
    argument = command.args or ""
    if argument.startswith(INVITE_PREFIX):
        await sync_to_async(InviteService.redeem)(argument.removeprefix(INVITE_PREFIX), message.from_user.id)
        await message.answer("Telegram akkauntingiz tizimga ulandi.")
    user = await sync_to_async(load_user)(message.from_user.id)
    if user is None:
        await message.answer(NOT_REGISTERED)
        return
    text = f"Assalomu alaykum, {user.full_name}!\nRolingiz: {user.get_role_display()}.\n\n{HINT}"
    await message.answer(text, reply_markup=open_platform())


@router.message()
async def anything_else(message: Message) -> None:
    user = await sync_to_async(load_user)(message.from_user.id)
    await message.answer(HINT if user else NOT_REGISTERED, reply_markup=open_platform() if user else None)
