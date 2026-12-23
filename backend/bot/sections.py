"""Read-only bot screens. Each function returns (text, extra buttons, Web App path)."""

from __future__ import annotations

from collections.abc import Callable
from datetime import timedelta

from django.db.models import F
from django.utils import timezone

from accounts.models import User
from common.money import format_uzs
from common.scope import (
    artists_for,
    expenses_for,
    payables_for,
    payments_for,
    producers_for,
    services_for,
    transactions_for,
)
from expenses.models import ExpenseStatus
from finance import selectors
from notifications.services import format_day
from services.models import ServiceStatus
from transactions.models import PayableStatus, TransactionType

from .keyboards import Rows, button

Screen = tuple[str, Rows, str]
LIMIT = 8


def _list(title: str, lines: list[str], empty: str) -> str:
    return "\n\n".join([title, *lines]) if lines else f"{title}\n\n{empty}"


def dashboard(user: User) -> Screen:
    data = selectors.dashboard(user)
    totals = data["totals"]
    lines = [
        "📊 Umumiy holat", "",
        f"Bugungi tushum: {format_uzs(data['today_income'])}",
        f"Oylik tushum: {format_uzs(data['month_income'])}", "",
        f"Umumiy tushum: {format_uzs(totals['income'])}",
        f"Xarajatlar: {format_uzs(totals['expenses'])}",
        f"Sof foyda: {format_uzs(totals['net_profit'])}",
        f"Komissiya: {format_uzs(totals['commission'])}", "",
        f"To'lanmagan ulushlar: {format_uzs(totals['remaining'])}",
        f"Tasdiq kutayotgan xarajatlar: {data['pending_expenses']} ta",
    ]
    return "\n".join(lines), [], "/"


def artists(user: User) -> Screen:
    lines = []
    for artist in artists_for(user).filter(user__is_active=True)[:LIMIT]:
        money = selectors.money_summary(user, artist_id=artist.pk)
        lines.append(f"{artist}\nTushum: {format_uzs(money['income'])}\nSof foyda: {format_uzs(money['net_profit'])}")
    return _list("🎤 San'atkorlar", lines, "Hozircha san'atkor yo'q."), [], "/artists"


def producers(user: User) -> Screen:
    lines = []
    for producer in producers_for(user).filter(user__is_active=True)[:LIMIT]:
        money = selectors.money_summary(user, producer_id=producer.pk)
        lines.append(f"{producer}\nXizmatlar tushumi: {format_uzs(money['income'])}\n"
                     f"San'atkorlari: {producer.artists.count()} ta")
    return _list("🎬 Produserlar", lines, "Hozircha produser yo'q."), [], "/producers"


def services(user: User) -> Screen:
    rows = selectors.with_money(services_for(user))[:LIMIT]
    lines = [f"{s.title}, {format_day(s.event_date)}\nKelishilgan: {format_uzs(s.agreed_amount)}\n"
             f"Tushgan: {format_uzs(s.received)}\nHolat: {s.get_status_display()}" for s in rows]
    return _list("📅 Xizmatlar", lines, "Hozircha xizmat yo'q."), [], "/services"


def income(user: User) -> Screen:
    entries = transactions_for(user).filter(type__in=[TransactionType.INCOME, TransactionType.REFUND])
    lines = [f"{format_day(t.occurred_on)}: {format_uzs(t.cash_delta)}\n{t.service.title}" for t in entries[:LIMIT]]
    today = timezone.localdate()
    month = selectors.totals(entries.filter(occurred_on__range=(today.replace(day=1), today)))["income"]
    return _list(f"💰 Daromadlar\nBu oy: {format_uzs(month)}", lines, "Hozircha tushum yo'q."), [], "/transactions"


def expenses(user: User) -> Screen:
    lines = [f"{e.title}: {format_uzs(e.amount)}\n{e.service.title}, {format_day(e.spent_on)}\n"
             f"{e.get_status_display()}" for e in expenses_for(user)[:LIMIT]]
    return _list("🧾 Xarajatlar", lines, "Hozircha xarajat yo'q."), [], "/expenses"


def pending_expenses(user: User) -> Screen:
    """Admin queue: every waiting expense can be decided from here."""
    lines, rows = [], []
    waiting = expenses_for(user).filter(status=ExpenseStatus.PENDING).order_by("id")
    for index, e in enumerate(waiting[:LIMIT], start=1):
        lines.append(f"{index}. {e.title}: {format_uzs(e.amount)}\n{e.service.title}, {e.submitted_by}")
        rows.append([button(f"✅ {index}", f"exp:ok:{e.pk}"), button(f"❌ {index}", f"exp:no:{e.pk}")])
    rows.append([button("➕ Xarajat kiritish", "expense:start")])
    return _list("🧾 Tasdiq kutayotgan xarajatlar", lines, "Barcha xarajatlar ko'rib chiqilgan."), rows, "/expenses"


def balance(user: User) -> Screen:
    money = selectors.debts(payables_for(user))
    text = "\n".join([
        "📊 Mening balansim", "", f"Jami ulushim: {format_uzs(money['due'])}",
        f"To'langan: {format_uzs(money['paid'])}", f"Olishim kerak: {format_uzs(money['remaining'])}",
    ])
    if money["overpaid"]:
        text += f"\nOrtiqcha to'langan: {format_uzs(money['overpaid'])}"
    return text, [], "/finance"


def payments(user: User) -> Screen:
    lines = [f"{format_day(p.paid_on)}: {format_uzs(p.amount)}\n{p.payable.service.title}\n{p.get_status_display()}"
             for p in payments_for(user)[:LIMIT]]
    return _list("💳 To'lovlar", lines, "Hozircha to'lov yo'q."), [], "/finance"


def debts(user: User) -> Screen:
    rows = payables_for(user).filter(status__in=[PayableStatus.PENDING, PayableStatus.PARTIAL],
                                     amount__gt=F("paid_amount"))
    total = selectors.debts(rows)["remaining"]
    lines = [f"{p.artist if p.party == 'ARTIST' else p.producer}: {format_uzs(p.remaining)}\n{p.service.title}"
             for p in rows[:LIMIT]]
    return _list(f"💳 To'lanishi kerak: {format_uzs(total)}", lines, "Qarzdorlik yo'q."), [], "/finance"


def reports(user: User) -> Screen:
    today = timezone.localdate()
    this_month = today.replace(day=1)
    last_month = (this_month - timedelta(days=1)).replace(day=1)
    rows = [
        [button(f"{label} PDF", f"report:pdf:{start}"), button(f"{label} Excel", f"report:xlsx:{start}")]
        for label, start in (("Bu oy", this_month), ("O'tgan oy", last_month))
    ] if user.is_admin or user.can_export_reports else []
    return "📈 Hisobotlar\n\nTayyor faylni shu yerga yuboraman yoki ilovada batafsil ko'ring.", rows, "/reports"


SECTIONS: dict[str, tuple[Callable[[User], Screen], frozenset[str]]] = {
    "dashboard": (dashboard, frozenset({"ADMIN"})),
    "artists": (artists, frozenset({"ADMIN", "PRODUCER"})),
    "producers": (producers, frozenset({"ADMIN"})),
    "pending_expenses": (pending_expenses, frozenset({"ADMIN"})),
    "debts": (debts, frozenset({"ADMIN"})),
    "services": (services, frozenset({"PRODUCER", "ARTIST"})),
    "income": (income, frozenset({"PRODUCER", "ARTIST"})),
    "expenses": (expenses, frozenset({"PRODUCER", "ARTIST"})),
    "balance": (balance, frozenset({"PRODUCER", "ARTIST"})),
    "payments": (payments, frozenset({"PRODUCER", "ARTIST"})),
    "reports": (reports, frozenset({"ADMIN", "ARTIST", "PRODUCER"})),
}


def open_services(user: User):
    """Services that can still receive income or expenses."""
    return services_for(user).filter(
        status__in=[ServiceStatus.CONFIRMED, ServiceStatus.IN_PROGRESS, ServiceStatus.COMPLETED])
