"""Quick income entry for administrators: service, amount, method, confirmation."""

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message
from asgiref.sync import sync_to_async
from django.utils import timezone

from accounts.models import User
from bot.common import bot_actor, parse_amount, service_buttons, service_title, show
from bot.keyboards import confirm, methods, section
from common.money import format_uzs
from transactions.idempotency import run_once
from transactions.models import PaymentMethod
from transactions.services import TransactionService

router = Router(name="income")


class IncomeForm(StatesGroup):
    service = State()
    amount = State()
    method = State()
    confirm = State()


@router.callback_query(F.data == "income:start")
async def begin(query: CallbackQuery, state: FSMContext, user: User) -> None:
    bot_actor(user).require_admin()
    rows = await sync_to_async(service_buttons)(user, "income")
    await state.set_state(IncomeForm.service)
    text = "Qaysi xizmat bo'yicha pul tushdi?" if rows else "Tushum kiritish mumkin bo'lgan xizmat yo'q."
    await show(query, text, section(rows, "/services"))


@router.callback_query(IncomeForm.service, F.data.regexp(r"^income:service:\d+$"))
async def pick_service(query: CallbackQuery, state: FSMContext, user: User) -> None:
    service_id = int(query.data.rsplit(":", 1)[1])
    title = await sync_to_async(service_title)(user, service_id)
    await state.update_data(service=service_id, title=title)
    await state.set_state(IncomeForm.amount)
    await show(query, f"{title}\n\nTushgan summani so'mda yozing. Masalan: 10 000 000", section([]))


@router.message(IncomeForm.amount)
async def enter_amount(message: Message, state: FSMContext) -> None:
    amount = parse_amount(message.text)
    if amount is None:
        await message.answer("Summani butun so'mda yozing. Masalan: 10 000 000")
        return
    await state.update_data(amount=str(amount))
    await state.set_state(IncomeForm.method)
    await message.answer(f"Summa: {format_uzs(amount)}\n\nTo'lov usulini tanlang.", reply_markup=methods("income"))


@router.callback_query(IncomeForm.method, F.data.startswith("income:method:"))
async def pick_method(query: CallbackQuery, state: FSMContext) -> None:
    method = PaymentMethod(query.data.rsplit(":", 1)[1])
    data = await state.update_data(method=method.value)
    await state.set_state(IncomeForm.confirm)
    text = (f"Tekshiring:\n\nXizmat: {data['title']}\nSumma: {format_uzs(parse_amount(data['amount']))}\n"
            f"Usul: {method.label}\nSana: bugun")
    await show(query, text, confirm("income"))


@router.callback_query(IncomeForm.confirm, F.data == "income:confirm")
async def save(query: CallbackQuery, state: FSMContext, user: User) -> None:
    data = await state.get_data()
    amount = parse_amount(data["amount"])

    def record() -> None:
        TransactionService.record_income(bot_actor(user), data["service"], amount=amount, method=data["method"],
                                         occurred_on=timezone.localdate(), note="Bot orqali kiritildi")

    # The confirmation message is the key, so a double tap cannot record the income twice.
    await sync_to_async(run_once)(user, f"bot-income-{query.message.message_id}", record)
    await state.clear()
    await show(query, f"✅ Tushum qayd etildi: {format_uzs(amount)}\n{data['title']}",
               section([], f"/services/{data['service']}"))
