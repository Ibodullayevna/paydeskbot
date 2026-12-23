from aiogram import Router
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import Message
from asgiref.sync import sync_to_async

from accounts.models import User
from accounts.services import InviteService
from bot.keyboards import main_menu
from bot.middleware import NOT_REGISTERED

router = Router(name="start")
INVITE_PREFIX = "inv_"


@router.message(CommandStart())
async def start(message: Message, command: CommandObject, state: FSMContext, user: User | None) -> None:
    await state.clear()
    argument = command.args or ""
    if argument.startswith(INVITE_PREFIX):
        user = await sync_to_async(InviteService.redeem)(argument.removeprefix(INVITE_PREFIX), message.from_user.id)
        await message.answer("Telegram akkauntingiz PayDeskBot tizimiga ulandi.")
    if user is None:
        await message.answer(NOT_REGISTERED)
        return
    await message.answer(f"Assalomu alaykum, {user.full_name}!\nRolingiz: {user.get_role_display()}.",
                         reply_markup=main_menu(user))


@router.message(Command("cancel"))
async def cancel(message: Message, state: FSMContext, user: User) -> None:
    await state.clear()
    await message.answer("Amal bekor qilindi.", reply_markup=main_menu(user))
