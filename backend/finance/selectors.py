"""Aggregates over the ledger. All input querysets are already limited by common.scope."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from django.db.models import Case, DecimalField, F, OuterRef, Q, QuerySet, Subquery, Sum, Value, When
from django.db.models.functions import Coalesce, TruncDay, TruncMonth, TruncWeek, TruncYear
from django.utils import timezone

from accounts.models import User
from common.money import ZERO
from common.scope import payables_for, services_for, transactions_for
from expenses.models import Expense, ExpenseStatus
from services.models import Service
from settlements.models import Party
from transactions.models import Payable, Transaction, TransactionType

T = TransactionType
MONEY = DecimalField(max_digits=20, decimal_places=2)
TRUNCATE = {"day": TruncDay, "week": TruncWeek, "month": TruncMonth, "year": TruncYear}

INCOME = Coalesce(Sum("cash_delta", filter=Q(type__in=[T.INCOME, T.REFUND])), ZERO, output_field=MONEY)
EXPENSES = Coalesce(Sum("amount", filter=Q(type=T.EXPENSE)), ZERO, output_field=MONEY)
COMMISSION = Coalesce(Sum("amount", filter=Q(party=Party.ADMIN)), ZERO, output_field=MONEY)


def with_money(services: QuerySet[Service]) -> QuerySet[Service]:
    """Annotate services with received money and approved and pending expenses."""
    ledger = Transaction.objects.filter(service=OuterRef("pk")).order_by().values("service")
    pending = (
        Expense.objects.filter(service=OuterRef("pk"), status=ExpenseStatus.PENDING)
        .order_by()
        .values("service")
        .annotate(total=Sum("amount"))
        .values("total")
    )
    return services.annotate(
        received=Coalesce(Subquery(ledger.annotate(total=INCOME).values("total")), ZERO, output_field=MONEY),
        expense_total=Coalesce(
            Subquery(ledger.annotate(total=EXPENSES).values("total")), ZERO, output_field=MONEY
        ),
        pending_expenses=Coalesce(Subquery(pending), ZERO, output_field=MONEY),
    ).annotate(
        client_payment_status=Case(
            When(received__lte=0, then=Value("PENDING")),
            When(received__lt=F("agreed_amount"), then=Value("PARTIAL")),
            default=Value("PAID"),
        ),
    )


def totals(entries: QuerySet[Transaction]) -> dict[str, Decimal]:
    row = entries.order_by().aggregate(income=INCOME, expenses=EXPENSES, commission=COMMISSION)
    row["net_profit"] = row["income"] - row["expenses"]
    return row


def debts(payables: QuerySet[Payable]) -> dict[str, Decimal]:
    """Amounts owed, paid and still to pay. Overpayments never reduce the debt to someone else."""
    row = payables.order_by().aggregate(
        due=Coalesce(Sum("amount"), ZERO, output_field=MONEY),
        paid=Coalesce(Sum("paid_amount"), ZERO, output_field=MONEY),
        remaining=Coalesce(
            Sum(F("amount") - F("paid_amount"), filter=Q(amount__gt=F("paid_amount"))),
            ZERO,
            output_field=MONEY,
        ),
        overpaid=Coalesce(
            Sum(F("paid_amount") - F("amount"), filter=Q(paid_amount__gt=F("amount"))),
            ZERO,
            output_field=MONEY,
        ),
    )
    return row


def money_summary(user: User, **filters: Any) -> dict[str, Decimal]:
    """Totals for one artist or producer page, as visible to `user`."""
    summary = totals(transactions_for(user).filter(**filters)) | debts(payables_for(user).filter(**filters))
    if not user.is_admin:
        summary.pop("commission")
    return summary


def series(entries: QuerySet[Transaction], start: date, end: date, period: str) -> list[dict[str, Any]]:
    """Income, expenses and net profit per period, including periods without any money."""
    rows = (
        entries.filter(occurred_on__range=(start, end))
        .order_by()
        .annotate(bucket=TRUNCATE[period]("occurred_on"))
        .values("bucket")
        .annotate(income=INCOME, expenses=EXPENSES)
    )
    found = {row["bucket"]: row for row in rows}
    result = []
    bucket = period_start(start, period)
    while bucket <= end:
        row = found.get(bucket, {"income": ZERO, "expenses": ZERO})
        result.append(
            {
                "period": bucket,
                "income": row["income"],
                "expenses": row["expenses"],
                "net_profit": row["income"] - row["expenses"],
            }
        )
        bucket = next_period(bucket, period)
    return result


def period_start(day: date, period: str) -> date:
    if period == "week":
        return day - timedelta(days=day.weekday())
    if period == "month":
        return day.replace(day=1)
    return day.replace(month=1, day=1) if period == "year" else day


def next_period(day: date, period: str) -> date:
    if period == "day":
        return day + timedelta(days=1)
    if period == "week":
        return day + timedelta(days=7)
    if period == "month":
        return (day + timedelta(days=32)).replace(day=1)
    return day.replace(year=day.year + 1)


def by_artist(entries: QuerySet[Transaction], limit: int | None = None) -> list[dict[str, Any]]:
    rows = (
        entries.order_by()
        .values("artist_id", name=F("artist__user__full_name"))
        .annotate(income=INCOME, expenses=EXPENSES)
        .exclude(income=0, expenses=0)
        .order_by("-income", "name")
    )
    return _with_net(rows[:limit])


def by_producer(entries: QuerySet[Transaction]) -> list[dict[str, Any]]:
    rows = (
        entries.filter(producer__isnull=False)
        .order_by()
        .values("producer_id", name=F("producer__user__full_name"))
        .annotate(income=INCOME, expenses=EXPENSES)
        .exclude(income=0, expenses=0)
        .order_by("-income", "name")
    )
    return _with_net(rows)


def by_service_type(entries: QuerySet[Transaction]) -> list[dict[str, Any]]:
    rows = (
        entries.order_by()
        .values(service_type=F("service__service_type"))
        .annotate(income=INCOME, expenses=EXPENSES)
        .exclude(income=0, expenses=0)
        .order_by("-income")
    )
    return _with_net(rows)


def _with_net(rows) -> list[dict[str, Any]]:
    return [row | {"net_profit": row["income"] - row["expenses"]} for row in rows]


def dashboard(user: User) -> dict[str, Any]:
    """First-screen numbers, shaped by role."""
    today = timezone.localdate()
    month = today.replace(day=1)
    # Twelve months including the current one.
    chart_start = date(month.year, 1, 1) if month.month == 12 else date(month.year - 1, month.month + 1, 1)
    entries = transactions_for(user)
    payables = payables_for(user)
    data: dict[str, Any] = {
        "totals": money_summary(user),
        "today_income": totals(entries.filter(occurred_on=today))["income"],
        "month_income": totals(entries.filter(occurred_on__range=(month, today)))["income"],
        "monthly": series(entries, chart_start, today, "month"),
        "by_type": by_service_type(entries),
        "recent_services": list(with_money(services_for(user)).order_by("-created_at")[:5]),
        "recent_transactions": list(entries.order_by("-id")[:6]),
    }
    if user.is_admin:
        data["artists_due"] = debts(payables.filter(party=Party.ARTIST))
        data["producers_due"] = debts(payables.filter(party=Party.PRODUCER))
        data["pending_expenses"] = Expense.objects.filter(status=ExpenseStatus.PENDING).count()
        data["pending_settlements"] = Service.objects.filter(status="SETTLEMENT_PENDING").count()
    if not user.is_artist:
        data["by_artist"] = by_artist(entries, limit=7)
    return data
