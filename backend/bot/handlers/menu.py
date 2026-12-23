from datetime import date, timedelta

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery
from asgiref.sync import sync_to_async
from django.utils import timezone

from accounts.models import User
from bot.common import bot_actor, show
from bot.keyboards import main_menu, section
from bot.sections import SECTIONS
from common.errors import DomainError, ForbiddenError
from common.money import format_uzs
from expenses.services import ExpenseService
from reports.services import ReportFilter, ReportService

router = Router(name="menu")


@router.callback_query(F.data == "menu:home")
async def home(query: CallbackQuery, state: FSMContext, user: User) -> None:
    await state.clear()
    await show(query, f"Asosiy menyu\n{user.full_name}, {user.get_role_display()}", main_menu(user))


@router.callback_query(F.data.startswith("menu:"))
async def open_section(query: CallbackQuery, state: FSMContext, user: User) -> None:
    await state.clear()
    render, roles = SECTIONS.get(query.data.removeprefix("menu:"), (None, frozenset()))
    if render is None or user.role not in roles:
        raise ForbiddenError("Bu bo'lim siz uchun mavjud emas.")
    text, rows, path = await sync_to_async(render)(user)
    await show(query, text, section(rows, path))


@router.callback_query(F.data.regexp(r"^exp:(ok|no):\d+$"))
async def decide_expense(query: CallbackQuery, user: User) -> None:
    """Approve or reject buttons, both from the queue and from a notification."""
    _, decision, expense_id = query.data.split(":")
    if decision == "ok":
        expense = await sync_to_async(ExpenseService.approve)(bot_actor(user), int(expense_id))
        result = "✅ Tasdiqlandi"
    else:
        expense = await sync_to_async(ExpenseService.reject)(bot_actor(user), int(expense_id),
                                                             "Administrator rad etdi")
        result = "❌ Rad etildi"
    await show(query, f"{result}: {expense.title}, {format_uzs(expense.amount)}",
               section([], f"/services/{expense.service_id}"))


@router.callback_query(F.data.regexp(r"^report:(pdf|xlsx):\d{4}-\d{2}-\d{2}$"))
async def send_report(query: CallbackQuery, user: User) -> None:
    _, file_format, raw = query.data.split(":")
    try:
        start = date.fromisoformat(raw).replace(day=1)
    except ValueError as exc:
        raise DomainError("Sana noto'g'ri.") from exc
    month_end = (start + timedelta(days=32)).replace(day=1) - timedelta(days=1)
    filters = ReportFilter(start, max(start, min(month_end, timezone.localdate())), "day")
    await query.answer("Hisobot tayyorlanmoqda...")
    await sync_to_async(ReportService.send_to_telegram)(bot_actor(user), filters, file_format)
