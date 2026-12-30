"""Every change of the books. The bot and the API call the same functions.

Locking: an operation first locks the row of its day, then the account it moves money on. Operations of
one day therefore run one after another, whoever starts them.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from datetime import date
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from django.db import transaction
from django.db.models import F, Q, Sum
from django.utils import timezone

from artists.models import Artist
from audit.services import AuditService
from common.actor import Actor
from common.errors import ConflictError, DomainError, ForbiddenError, NotFoundError
from common.money import HUNDRED, MAX_AMOUNT, ZERO, format_money, round_money
from common.percentages import validate_percentage
from finance.models import FinanceConfig
from groups.models import UNRESOLVED, GroupMessage
from notifications.services import NotificationService

from .calc import DayResult, Line, LineKind, OrderInput, SharedExpense, calculate_day, order_totals
from .days import require_not_future
from .models import (
    Account,
    CashReceipt,
    Cost,
    Day,
    DayReport,
    DayStatus,
    Entry,
    EntryKind,
    Order,
    OrderLine,
    Party,
    Voidable,
    Withdrawal,
)

if TYPE_CHECKING:
    from accounts.models import User


# --- Shared rules ---------------------------------------------------------------------------------


def lock_day(day: date, *, must_be_open: bool = True) -> Day:
    require_not_future(day)
    Day.objects.get_or_create(date=day)
    row = Day.objects.select_for_update().get(date=day)
    if must_be_open and row.status == DayStatus.CLOSED:
        raise ConflictError(
            f"{day:%d.%m.%Y} kuni yakunlangan. O'zgartirish uchun superadmin kunni qayta ochishi kerak.",
            "day_closed",
        )
    return row


def require_amount(value: Decimal, currency: str) -> None:
    if not isinstance(value, Decimal):
        raise TypeError("Money must be Decimal")
    if not ZERO < value <= MAX_AMOUNT:
        raise DomainError("Summa noldan katta bo'lishi kerak.", "invalid_amount")
    if value != round_money(value, currency):
        raise DomainError("So'm butun, dollar ko'pi bilan ikki xonali kasr bo'lishi kerak.", "invalid_amount")


def _void(actor: Actor, record: Voidable, reason: str) -> None:
    if record.is_void:
        raise ConflictError("Bu yozuv allaqachon bekor qilingan.", "already_void")
    record.voided_at, record.voided_by, record.void_reason = timezone.now(), actor.user, reason
    record.save(update_fields=["voided_at", "voided_by", "void_reason", "updated_at"])


def _post(actor: Actor, account: Account, day: Day, kind: str, amount: Decimal, **details: Any) -> None:
    """Add a ledger row and move the balance with it. The only place that touches a balance."""
    if amount == 0:
        return
    Entry.objects.create(
        kind=kind,
        artist_id=account.artist_id,
        account=account,
        day=day,
        currency=account.currency,
        amount=amount,
        created_by=actor.user,
        **details,
    )
    Account.objects.filter(pk=account.pk).update(balance=F("balance") + amount)


def _account(artist: Artist, party: str, currency: str) -> Account:
    return Account.objects.get_or_create(artist=artist, party=party, currency=currency)[0]


def day_result(artist: Artist, day: date) -> dict[str, DayResult]:
    """The calculation for everything recorded on this day."""
    orders = Order.objects.filter(artist=artist, day_id=day, voided_at=None).prefetch_related("lines")
    costs = Cost.objects.filter(artist=artist, day_id=day, voided_at=None)
    return calculate_day(
        [
            OrderInput(
                tuple(Line(line.kind, line.amount, line.currency) for line in order.lines.all()),
                order.admin_percentage,
                order.artist_percentage,
            )
            for order in orders
        ],
        [SharedExpense(cost.amount, cost.currency, cost.artist_percentage) for cost in costs],
    )


def _distribute(actor: Actor, artist: Artist, day: Day, note: str) -> None:
    """Bring posted shares in line with the calculation by adding only the difference."""
    result = day_result(artist, day.date)
    posted = {
        (row["account__party"], row["currency"]): row["total"]
        for row in Entry.objects.filter(artist=artist, day=day, kind=EntryKind.SHARE)
        .order_by()
        .values("account__party", "currency")
        .annotate(total=Sum("amount"))
    }
    shares = {}
    for currency, part in result.items():
        shares[Party.ARTIST, currency] = part.artist_share
        shares[Party.PRODUCER, currency] = part.producer_share
        shares[Party.ADMIN, currency] = part.admin_fee
    for party, currency in sorted({*shares, *posted}):
        change = shares.get((party, currency), ZERO) - posted.get((party, currency), ZERO)
        if change:
            _post(actor, _account(artist, party, currency), day, EntryKind.SHARE, change, note=note[:300])


# --- Weddings -------------------------------------------------------------------------------------


class OrderService:
    @staticmethod
    def require_writer(actor: Actor, artist: Artist) -> None:
        """Superadmins, and the admins attached to this artist."""
        user = actor.user
        if user is None or not user.is_active:
            raise ForbiddenError("Bu amal uchun ruxsatingiz yo'q.")
        if not user.is_admin and not artist.admin_links.filter(user=user).exists():
            raise ForbiddenError(f"Siz {artist} admini sifatida biriktirilmagansiz.")

    @staticmethod
    @transaction.atomic
    def create(
        actor: Actor,
        artist: Artist,
        day: date,
        orders: Sequence[tuple[str, Sequence[Line]]],
        *,
        message: GroupMessage | None = None,
        artist_percentage: Decimal | None = None,
    ) -> list[Order]:
        OrderService.require_writer(actor, artist)
        if not artist.user.is_active:
            raise ConflictError("Xonanda faol emas.")
        locked = lock_day(day)
        config = FinanceConfig.current()
        created = []
        for title, lines in orders:
            OrderService._validate(lines)
            order = Order(
                artist=artist,
                day=locked,
                title=title[:200],
                message=message,
                created_by=actor.user,
                admin_percentage=config.admin_percentage,
                artist_percentage=artist.default_artist_percentage,
            )
            if artist_percentage is not None:
                OrderService._override_split(actor, order, artist_percentage)
            order.save()
            OrderService._write_lines(order, lines)
            AuditService.record(actor, "order.created", order, new=OrderService._audited(order))
            created.append(order)
        _distribute(actor, artist, locked, "Yangi to'y")
        return created

    @staticmethod
    @transaction.atomic
    def update(
        actor: Actor,
        order_id: int,
        *,
        reason: str,
        title: str | None = None,
        lines: Sequence[Line] | None = None,
        artist_percentage: Decimal | None = None,
    ) -> Order:
        """Correct a wedding. The previous figures stay in the audit log and the ledger gets the difference."""
        actor.require_admin()
        order, day = OrderService._lock(order_id)
        before = OrderService._audited(order)
        if title is not None:
            order.title = title
        if lines is not None:
            OrderService._validate(lines)
            order.lines.all().delete()
            OrderService._write_lines(order, lines)
        if artist_percentage is not None:
            OrderService._override_split(actor, order, artist_percentage)
        order.save()
        _distribute(actor, order.artist, day, f"To'y tuzatildi: {reason}")
        AuditService.record_change(
            actor, "order.updated", order, before, OrderService._audited(order) | {"reason": reason}
        )
        return order

    @staticmethod
    @transaction.atomic
    def void(actor: Actor, order_id: int, reason: str) -> Order:
        actor.require_admin()
        order, day = OrderService._lock(order_id)
        OrderService._void(actor, order, day, reason)
        return order

    @staticmethod
    @transaction.atomic
    def replace_message(
        actor: Actor,
        message: GroupMessage,
        artist: Artist,
        day: date,
        orders: Sequence[tuple[str, Sequence[Line]]],
    ) -> list[Order]:
        """The admin edited a saved message: its weddings are cancelled and recorded again."""
        OrderService.require_writer(actor, artist)
        previous = list(Order.objects.filter(message=message, voided_at=None))
        for old_day in sorted({order.day_id for order in previous} | {day}):
            lock_day(old_day)
        for item in previous:
            order, locked = OrderService._lock(item.pk)
            OrderService._void(actor, order, locked, "Guruhdagi xabar o'zgartirildi")
        return OrderService.create(actor, artist, day, orders, message=message)

    @staticmethod
    def _void(actor: Actor, order: Order, day: Day, reason: str) -> None:
        _void(actor, order, reason)
        _distribute(actor, order.artist, day, f"To'y bekor qilindi: {reason}")
        AuditService.record(
            actor, "order.voided", order, old=OrderService._audited(order), new={"reason": reason}
        )

    @staticmethod
    def _lock(order_id: int) -> tuple[Order, Day]:
        order = Order.objects.select_related("artist__user").filter(pk=order_id).first()
        if order is None:
            raise NotFoundError("To'y topilmadi.")
        day = lock_day(order.day_id)
        order.refresh_from_db()
        if order.is_void:
            raise ConflictError("Bu to'y bekor qilingan.", "already_void")
        if CashReceipt.objects.filter(artist_id=order.artist_id, day=day, voided_at=None).exists():
            raise ConflictError(
                "Bu kunning puli qabul qilingan. Avval pul qabul qilishni bekor qiling.", "cash_received"
            )
        return order, day

    @staticmethod
    def _validate(lines: Sequence[Line]) -> None:
        if not any(line.kind == LineKind.INCOME for line in lines):
            raise DomainError("To'y pulini kiriting.", "no_income")
        for line in lines:
            require_amount(line.amount, line.currency)
        for currency, totals in order_totals(lines).items():
            if totals.net < 0:
                raise DomainError(
                    f"Xarajat ({format_money(totals.deductions, currency)}) shu valyutadagi kirimdan "
                    f"({format_money(totals.income, currency)}) katta.",
                    "negative_order",
                )

    @staticmethod
    def _override_split(actor: Actor, order: Order, artist_percentage: Decimal) -> None:
        """A one-off agreement for this wedding only."""
        actor.require_admin()
        validate_percentage(artist_percentage, "Xonanda ulushi")
        if order.artist.producer_id is None and artist_percentage != HUNDRED:
            raise ConflictError("Xonandaga produser biriktirilmagan.")
        order.artist_percentage = artist_percentage

    @staticmethod
    def _write_lines(order: Order, lines: Iterable[Line]) -> None:
        OrderLine.objects.bulk_create(
            OrderLine(
                order=order,
                kind=line.kind,
                label=line.label[:100],
                amount=line.amount,
                currency=line.currency,
            )
            for line in lines
        )

    @staticmethod
    def _audited(order: Order) -> dict[str, Any]:
        lines = [
            f"{line.get_kind_display()}: {format_money(line.amount, line.currency)}"
            for line in OrderLine.objects.filter(order=order)
        ]
        return {"title": order.title, "lines": "; ".join(lines), "artist_percentage": order.artist_percentage}


# --- General expenses -----------------------------------------------------------------------------


class CostService:
    @staticmethod
    @transaction.atomic
    def create(
        actor: Actor,
        artist: Artist,
        *,
        day: date,
        category: str,
        amount: Decimal,
        currency: str,
        note: str = "",
    ) -> Cost:
        actor.require_admin()
        require_amount(amount, currency)
        locked = lock_day(day)
        cost = Cost.objects.create(
            artist=artist,
            day=locked,
            category=category,
            amount=amount,
            currency=currency,
            note=note,
            artist_percentage=artist.default_artist_percentage,
            created_by=actor.user,
        )
        _distribute(actor, artist, locked, f"Xarajat: {cost.get_category_display()}")
        AuditService.record(actor, "cost.created", cost, new=CostService._audited(cost))
        return cost

    @staticmethod
    @transaction.atomic
    def update(actor: Actor, cost_id: int, *, reason: str, **changes: Any) -> Cost:
        actor.require_admin()
        cost, day = CostService._lock(cost_id)
        before = CostService._audited(cost)
        for name in ("category", "amount", "currency", "note"):
            if name in changes:
                setattr(cost, name, changes[name])
        require_amount(cost.amount, cost.currency)
        cost.save()
        _distribute(actor, cost.artist, day, f"Xarajat tuzatildi: {reason}")
        AuditService.record_change(
            actor, "cost.updated", cost, before, CostService._audited(cost) | {"reason": reason}
        )
        return cost

    @staticmethod
    @transaction.atomic
    def void(actor: Actor, cost_id: int, reason: str) -> Cost:
        actor.require_admin()
        cost, day = CostService._lock(cost_id)
        _void(actor, cost, reason)
        _distribute(actor, cost.artist, day, f"Xarajat bekor qilindi: {reason}")
        AuditService.record(
            actor, "cost.voided", cost, old=CostService._audited(cost), new={"reason": reason}
        )
        return cost

    @staticmethod
    def _lock(cost_id: int) -> tuple[Cost, Day]:
        cost = Cost.objects.select_related("artist__user").filter(pk=cost_id).first()
        if cost is None:
            raise NotFoundError("Xarajat topilmadi.")
        day = lock_day(cost.day_id)
        cost.refresh_from_db()
        if cost.is_void:
            raise ConflictError("Bu xarajat bekor qilingan.", "already_void")
        return cost, day

    @staticmethod
    def _audited(cost: Cost) -> dict[str, Any]:
        return {
            "category": cost.get_category_display(),
            "amount": format_money(cost.amount, cost.currency),
            "note": cost.note,
        }


# --- Balances -------------------------------------------------------------------------------------


class BalanceService:
    @staticmethod
    @transaction.atomic
    def withdraw(
        actor: Actor,
        artist: Artist,
        *,
        party: str,
        day: date,
        amount: Decimal,
        currency: str,
        note: str = "",
        allow_debt: bool = False,
    ) -> Withdrawal:
        """Pay a party out of its own balance. The other parties' balances are not involved."""
        actor.require_admin()
        require_amount(amount, currency)
        BalanceService._require_party(artist, party)
        locked = lock_day(day)
        account = Account.objects.select_for_update().get(pk=_account(artist, party, currency).pk)
        missing = amount - account.balance
        if missing > 0 and not allow_debt:
            raise ConflictError(
                f"Balansda {format_money(account.balance, currency)} bor, {format_money(missing, currency)} yetmaydi. "
                "Qarz sifatida berish uchun alohida tasdiqlang.",
                "insufficient_balance",
            )
        withdrawal = Withdrawal.objects.create(
            account=account, day=locked, amount=amount, note=note, is_debt=missing > 0, created_by=actor.user
        )
        _post(actor, account, locked, EntryKind.WITHDRAWAL, -amount, withdrawal=withdrawal, note=note)
        AuditService.record(
            actor,
            "withdrawal.created",
            withdrawal,
            new={
                "party": account.get_party_display(),
                "amount": format_money(amount, currency),
                "is_debt": withdrawal.is_debt,
                "note": note,
            },
        )
        NotificationService.withdrawal(withdrawal, cancelled=False)
        return withdrawal

    @staticmethod
    @transaction.atomic
    def void_withdrawal(actor: Actor, withdrawal_id: int, reason: str) -> Withdrawal:
        actor.require_admin()
        withdrawal = Withdrawal.objects.filter(pk=withdrawal_id).first()
        if withdrawal is None:
            raise NotFoundError("Pul olish yozuvi topilmadi.")
        day = lock_day(withdrawal.day_id)
        withdrawal = Withdrawal.objects.select_related("account__artist__user").get(pk=withdrawal_id)
        _void(actor, withdrawal, reason)
        _post(
            actor,
            withdrawal.account,
            day,
            EntryKind.WITHDRAWAL,
            withdrawal.amount,
            withdrawal=withdrawal,
            note=f"Bekor qilindi: {reason}"[:300],
        )
        AuditService.record(actor, "withdrawal.voided", withdrawal, new={"reason": reason})
        NotificationService.withdrawal(withdrawal, cancelled=True)
        return withdrawal

    @staticmethod
    @transaction.atomic
    def correct(
        actor: Actor, artist: Artist, *, party: str, day: date, amount: Decimal, currency: str, note: str
    ) -> Account:
        """Add or subtract an agreed amount, such as the balance people had before using the platform."""
        actor.require_admin()
        require_amount(abs(amount), currency)
        BalanceService._require_party(artist, party)
        locked = lock_day(day)
        account = _account(artist, party, currency)
        _post(actor, account, locked, EntryKind.CORRECTION, amount, note=note)
        AuditService.record(
            actor,
            "balance.corrected",
            account,
            new={
                "amount": format_money(amount, currency),
                "note": note,
            },
        )
        account.refresh_from_db()
        return account

    @staticmethod
    def _require_party(artist: Artist, party: str) -> None:
        if party == Party.PRODUCER and artist.producer_id is None:
            raise ConflictError("Xonandaga produser biriktirilmagan.")


# --- Cash handed over by admins -------------------------------------------------------------------


def cash_due(**filters: Any) -> dict[tuple[date, int, str], Decimal]:
    """(day, artist, currency) -> money the admin holds and has not handed over yet.

    An admin collects the wedding money and pays the musicians and the car, so what is left is the net.
    """
    result: dict[tuple[date, int, str], Decimal] = {}
    orders = Order.objects.filter(voided_at=None, **filters).order_by()
    lines = orders.values("day_id", "artist_id", "lines__currency").annotate(
        income=Sum("lines__amount", filter=Q(lines__kind=LineKind.INCOME), default=ZERO),
        spent=Sum("lines__amount", filter=~Q(lines__kind=LineKind.INCOME), default=ZERO),
    )
    for row in lines:
        result[row["day_id"], row["artist_id"], row["lines__currency"]] = row["income"] - row["spent"]
    receipts = CashReceipt.objects.filter(voided_at=None, **filters).order_by()
    for row in receipts.values("day_id", "artist_id", "currency").annotate(total=Sum("expected")):
        key = (row["day_id"], row["artist_id"], row["currency"])
        result[key] = result.get(key, ZERO) - row["total"]
    return {key: amount for key, amount in sorted(result.items()) if amount}


class CashService:
    @staticmethod
    @transaction.atomic
    def receive(
        actor: Actor,
        artist: Artist,
        *,
        day: date,
        currency: str,
        expected: Decimal,
        actual: Decimal,
        handed_by: User | None = None,
        note: str = "",
    ) -> CashReceipt:
        """Record counted cash. `expected` is the figure the superadmin saw while counting."""
        actor.require_admin()
        locked = lock_day(day)
        due = cash_due(day_id=day, artist=artist).get((day, artist.pk, currency), ZERO)
        if due <= 0:
            raise ConflictError("Bu kunning puli allaqachon qabul qilingan.", "nothing_to_receive")
        if due != expected:
            raise ConflictError(
                f"Topshiriladigan summa o'zgardi: endi {format_money(due, currency)}. Qayta tekshiring.",
                "amount_changed",
            )
        if actual != 0:
            require_amount(actual, currency)
        difference = actual - due
        if difference and not note.strip():
            raise DomainError("Kamomad yoki ortiqcha pul sababini yozing.", "note_required")
        if handed_by is not None and not artist.admin_links.filter(user=handed_by).exists():
            raise ConflictError("Bu odam xonandaning admini emas.")
        receipt = CashReceipt.objects.create(
            artist=artist,
            day=locked,
            currency=currency,
            expected=due,
            actual=actual,
            difference=difference,
            handed_by=handed_by,
            note=note,
            created_by=actor.user,
        )
        CashService._post_difference(actor, receipt, locked, difference, note)
        AuditService.record(
            actor,
            "cash.received",
            receipt,
            new={
                "expected": format_money(due, currency),
                "actual": format_money(actual, currency),
                "difference": format_money(difference, currency),
                "note": note,
            },
        )
        return receipt

    @staticmethod
    @transaction.atomic
    def void(actor: Actor, receipt_id: int, reason: str) -> CashReceipt:
        actor.require_admin()
        receipt = CashReceipt.objects.filter(pk=receipt_id).first()
        if receipt is None:
            raise NotFoundError("Pul qabul qilish yozuvi topilmadi.")
        day = lock_day(receipt.day_id)
        receipt.refresh_from_db()
        _void(actor, receipt, reason)
        CashService._post_difference(actor, receipt, day, -receipt.difference, f"Bekor qilindi: {reason}")
        AuditService.record(actor, "cash.voided", receipt, new={"reason": reason})
        return receipt

    @staticmethod
    def _post_difference(actor: Actor, receipt: CashReceipt, day: Day, amount: Decimal, note: str) -> None:
        if amount:
            Entry.objects.create(
                kind=EntryKind.SHORTAGE if receipt.difference < 0 else EntryKind.SURPLUS,
                artist_id=receipt.artist_id,
                day=day,
                currency=receipt.currency,
                amount=amount,
                receipt=receipt,
                note=note[:300],
                created_by=actor.user,
            )


# --- Closing the day ------------------------------------------------------------------------------


class DayService:
    @staticmethod
    @transaction.atomic
    def close(actor: Actor, day: date, *, accept_unresolved: bool = False) -> Day:
        """Freeze the day, store its final reports and queue them for Telegram."""
        from reports.delivery import queue_day_reports
        from reports.services import active_artists, build_row

        actor.require_admin()
        locked = lock_day(day)
        due = cash_due(day_id=day)
        if due:
            names = Artist.objects.select_related("user").in_bulk({artist_id for _, artist_id, _ in due})
            missing = "; ".join(
                f"{names[artist_id]}: {format_money(amount, currency)}"
                for (_, artist_id, currency), amount in due.items()
            )
            raise ConflictError(f"Hali topshirilmagan pul bor. {missing}.", "cash_outstanding")
        unresolved = GroupMessage.objects.filter(day=day, status__in=UNRESOLVED).count()
        if unresolved and not accept_unresolved:
            raise ConflictError(
                f"Hisobga olinmagan {unresolved} ta xabar bor. Ularni ko'rib chiqing yoki shunday yakunlashni tasdiqlang.",
                "unresolved_messages",
            )
        artists = active_artists(day)
        if not artists:
            raise ConflictError("Bu kunda hech qanday operatsiya yo'q.", "empty_day")
        locked.version += 1
        locked.status, locked.closed_at, locked.closed_by = DayStatus.CLOSED, timezone.now(), actor.user
        locked.save()
        for artist in artists:
            DayReport.objects.create(
                day=locked,
                version=locked.version,
                artist=artist,
                producer=artist.producer,
                data=build_row(artist, day, day),
                created_by=actor.user,
            )
        queue_day_reports(locked)
        AuditService.record(actor, "day.closed", locked, new={"version": locked.version})
        return locked

    @staticmethod
    @transaction.atomic
    def reopen(actor: Actor, day: date, reason: str) -> Day:
        actor.require_admin()
        locked = lock_day(day, must_be_open=False)
        if locked.status != DayStatus.CLOSED:
            raise ConflictError("Bu kun ochiq.")
        locked.status = DayStatus.OPEN
        locked.save(update_fields=["status"])
        AuditService.record(actor, "day.reopened", locked, new={"reason": reason, "version": locked.version})
        return locked
