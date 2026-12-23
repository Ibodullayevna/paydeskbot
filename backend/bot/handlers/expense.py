"""Quick expense entry for producers and administrators. The expense waits for approval."""

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message
from asgiref.sync import sync_to_async
from django.utils import timezone

from accounts.models import User
from bot.common import bot_actor, parse_amount, service_buttons, service_title, show
from bot.keyboards import button, confirm, section
from common.errors import ForbiddenError
from common.money import format_uzs
from expenses.models import ExpenseCategory
from expenses.services import ExpenseService
from transactions.idempotency import run_once

router = Router(name="expense")


class ExpenseForm(StatesGroup):
    service = State()
    category = State()
    amount = State()
    title = State()
    confirm = State()


@router.callback_query(F.data == "expense:start")
async def begin(query: CallbackQuery, state: FSMContext, user: User) -> None:
    if not user.is_admin and not (user.is_producer and user.can_submit_expenses):
        raise ForbiddenError("Sizga xarajat kiritish ruxsati berilmagan.")
    rows = await sync_to_async(service_buttons)(user, "expense")
    await state.set_state(ExpenseForm.service)
    text = "Xarajat qaysi xizmatga tegishli?" if rows else "Xarajat kiritish mumkin bo'lgan xizmat yo'q."
    await show(query, text, section(rows, "/expenses"))


@router.callback_query(ExpenseForm.service, F.data.regexp(r"^expense:service:\d+$"))
async def pick_service(query: CallbackQuery, state: FSMContext, user: User) -> None:
    service_id = int(query.data.rsplit(":", 1)[1])
    title = await sync_to_async(service_title)(user, service_id)
    await state.update_data(service=service_id, service_title=title)
    await state.set_state(ExpenseForm.category)
    items = [button(label, f"expense:category:{value}") for value, label in ExpenseCategory.choices]
    await show(query, f"{title}\n\nKategoriyani tanlang.",
               section([items[i:i + 2] for i in range(0, len(items), 2)]))


@router.callback_query(ExpenseForm.category, F.data.startswith("expense:category:"))
async def pick_category(query: CallbackQuery, state: FSMContext) -> None:
    category = ExpenseCategory(query.data.rsplit(":", 1)[1])
    await state.update_data(category=category.value)
    await state.set_state(ExpenseForm.amount)
    await show(query, f"{category.label}\n\nSummani so'mda yozing. Masalan: 500 000", section([]))


@router.message(ExpenseForm.amount)
async def enter_amount(message: Message, state: FSMContext) -> None:
    amount = parse_amount(message.text)
    if amount is None:
        await message.answer("Summani butun so'mda yozing. Masalan: 500 000")
        return
    data = await state.update_data(amount=str(amount))
    await state.set_state(ExpenseForm.title)
    label = ExpenseCategory(data["category"]).label
    await message.answer("Xarajat nomini yozing yoki tayyor nomni tanlang.",
                         reply_markup=section([[button(f"Nomi: {label}", "expense:title")]]))


@router.callback_query(ExpenseForm.title, F.data == "expense:title")
async def default_title(query: CallbackQuery, state: FSMContext) -> None:
    data = await state.get_data()
    text = await _review(state, ExpenseCategory(data["category"]).label)
    await show(query, text, confirm("expense"))


@router.message(ExpenseForm.title, F.text)
async def enter_title(message: Message, state: FSMContext) -> None:
    await message.answer(await _review(state, message.text.strip()[:200]), reply_markup=confirm("expense"))


async def _review(state: FSMContext, title: str) -> str:
    data = await state.update_data(title=title)
    await state.set_state(ExpenseForm.confirm)
    return (f"Tekshiring:\n\nXizmat: {data['service_title']}\nXarajat: {title}\n"
            f"Kategoriya: {ExpenseCategory(data['category']).label}\n"
            f"Summa: {format_uzs(parse_amount(data['amount']))}\nSana: bugun")


@router.callback_query(ExpenseForm.confirm, F.data == "expense:confirm")
async def save(query: CallbackQuery, state: FSMContext, user: User) -> None:
    data = await state.get_data()

    def submit() -> None:
        ExpenseService.submit(bot_actor(user), data["service"], title=data["title"], category=data["category"],
                              amount=parse_amount(data["amount"]), spent_on=timezone.localdate(),
                              note="Bot orqali kiritildi")

    await sync_to_async(run_once)(user, f"bot-expense-{query.message.message_id}", submit)
    await state.clear()
    await show(query, "✅ Xarajat kiritildi va administrator tasdig'ini kutmoqda.",
               section([], f"/services/{data['service']}"))
