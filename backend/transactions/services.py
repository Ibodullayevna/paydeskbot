from __future__ import annotations

from datetime import date
from decimal import Decimal

from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from audit.services import AuditService
from common.actor import Actor
from common.errors import ConflictError, DomainError, NotFoundError
from common.money import ZERO, format_uzs
from notifications.services import NotificationService
from services.models import Service, ServiceStatus
from settlements.models import Party

from .models import (
    CASH_SIGN,
    Payable,
    Payment,
    PaymentStatus,
    Transaction,
    TransactionType,
)

OPEN_FOR_INCOME = (ServiceStatus.CONFIRMED, ServiceStatus.IN_PROGRESS, ServiceStatus.COMPLETED)


def lock_service(service_id: int) -> Service:
    """Serialise all money operations of one service. Always the first lock taken, so deadlocks cannot form."""
    try:
        return Service.objects.select_for_update().get(pk=service_id)
    except Service.DoesNotExist as exc:
        raise NotFoundError("Xizmat topilmadi.") from exc


def require_positive(amount: Decimal) -> None:
    if not isinstance(amount, Decimal):
        raise TypeError("Money must be Decimal")
    if amount <= ZERO:
        raise DomainError("Summa noldan katta bo'lishi kerak.", "invalid_amount")
    if amount != amount.to_integral_value():
        raise DomainError("Summa butun so'mda kiritilishi kerak.", "invalid_amount")


def require_not_future(day: date) -> None:
    if day > timezone.localdate():
        raise DomainError("Sana kelajakda bo'lishi mumkin emas.", "future_date")


class TransactionService:
    """The only writer of the ledger."""

    @staticmethod
    def post(
        actor: Actor,
        service: Service,
        type_: str,
        amount: Decimal,
        *,
        occurred_on: date | None = None,
        party: str = "",
        method: str = "",
        note: str = "",
        expense=None,
        settlement=None,
        payment: Payment | None = None,
        reverses: Transaction | None = None,
    ) -> Transaction:
        return Transaction.objects.create(
            type=type_,
            amount=amount,
            cash_delta=amount * CASH_SIGN[type_],
            party=party,
            service=service,
            artist_id=service.artist_id,
            producer_id=service.producer_id,
            expense=expense,
            settlement=settlement,
            payment=payment,
            reverses=reverses,
            method=method,
            note=note[:300],
            occurred_on=occurred_on or timezone.localdate(),
            created_by=actor.user,
        )

    @staticmethod
    def reverse(actor: Actor, original: Transaction, reason: str) -> Transaction:
        if original.reverses_id:
            raise ConflictError("Storno yozuvini qayta storno qilib bo'lmaydi.")
        if Transaction.objects.filter(reverses=original).exists():
            raise ConflictError("Bu tranzaksiya allaqachon storno qilingan.")
        return TransactionService.post(
            actor,
            original.service,
            original.type,
            -original.amount,
            party=original.party,
            method=original.method,
            note=reason,
            expense=original.expense,
            settlement=original.settlement,
            payment=original.payment,
            reverses=original,
        )

    @staticmethod
    def net_income(service: Service) -> Decimal:
        """Money actually received from the client, less refunds."""
        rows = Transaction.objects.filter(
            service=service, type__in=[TransactionType.INCOME, TransactionType.REFUND]
        )
        return rows.aggregate(total=Sum("cash_delta"))["total"] or ZERO

    @staticmethod
    @transaction.atomic
    def record_income(
        actor: Actor, service_id: int, *, amount: Decimal, method: str, occurred_on: date, note: str = ""
    ) -> Transaction:
        actor.require_admin()
        require_positive(amount)
        require_not_future(occurred_on)
        service = lock_service(service_id)
        TransactionService._require_open(service)
        entry = TransactionService.post(
            actor, service, TransactionType.INCOME, amount, method=method, occurred_on=occurred_on, note=note
        )
        AuditService.record(actor, "income.recorded", service, new={"amount": amount, "method": method})
        NotificationService.income_recorded(service, amount, actor)
        return entry

    @staticmethod
    @transaction.atomic
    def record_refund(
        actor: Actor, service_id: int, *, amount: Decimal, method: str, occurred_on: date, note: str = ""
    ) -> Transaction:
        actor.require_admin()
        require_positive(amount)
        require_not_future(occurred_on)
        service = lock_service(service_id)
        TransactionService._require_open(service)
        received = TransactionService.net_income(service)
        if amount > received:
            raise DomainError(
                f"Qaytariladigan summa tushumdan ({format_uzs(received)}) oshmasligi kerak.",
                "refund_too_large",
            )
        entry = TransactionService.post(
            actor, service, TransactionType.REFUND, amount, method=method, occurred_on=occurred_on, note=note
        )
        AuditService.record(actor, "refund.recorded", service, new={"amount": amount, "method": method})
        return entry

    @staticmethod
    @transaction.atomic
    def void_entry(actor: Actor, transaction_id: int, reason: str) -> Transaction:
        """Correct a mistaken income or refund. Other types are reversed through their own operations."""
        actor.require_admin()
        original = Transaction.objects.filter(pk=transaction_id).first()
        if original is None:
            raise NotFoundError("Tranzaksiya topilmadi.")
        if original.type not in (TransactionType.INCOME, TransactionType.REFUND):
            raise ConflictError("Bu turdagi tranzaksiya bu yerda bekor qilinmaydi.")
        service = lock_service(original.service_id)
        TransactionService._require_open(service)
        entry = TransactionService.reverse(actor, original, reason)
        if TransactionService.net_income(service) < ZERO:
            raise ConflictError("Avval mijozga qaytarilgan summani bekor qiling.")
        AuditService.record(
            actor,
            "transaction.voided",
            service,
            old={"type": original.type, "amount": original.amount},
            new={"reason": reason},
        )
        return entry

    @staticmethod
    def _require_open(service: Service) -> None:
        if service.status not in OPEN_FOR_INCOME:
            raise ConflictError(
                f"\"{service.get_status_display()}\" holatidagi xizmatda tushumni o'zgartirib bo'lmaydi."
            )


class PaymentService:
    PAYOUT_TYPE = {
        Party.ARTIST: TransactionType.ARTIST_PAYOUT,
        Party.PRODUCER: TransactionType.PRODUCER_PAYOUT,
    }

    @staticmethod
    def set_payable(service: Service, party: str, amount: Decimal) -> Payable | None:
        """Set what is owed to a party. Called by SettlementService while it holds the service lock."""
        payable = Payable.objects.select_for_update().filter(service=service, party=party).first()
        if payable is None:
            if amount == ZERO:
                return None
            payable = Payable(service=service, party=party)
        payable.artist_id = service.artist_id
        payable.producer_id = service.producer_id
        payable.amount = amount
        payable.status = payable.compute_status()
        payable.save()
        return payable

    @staticmethod
    @transaction.atomic
    def create(
        actor: Actor,
        payable_id: int,
        *,
        amount: Decimal,
        method: str,
        paid_on: date,
        note: str = "",
        completed: bool = True,
    ) -> Payment:
        """Record a full or partial payout. `completed=False` registers a transfer still on its way."""
        actor.require_admin()
        require_positive(amount)
        require_not_future(paid_on)
        payable = PaymentService._lock_payable(payable_id)
        in_flight = (
            payable.payments.filter(status=PaymentStatus.PENDING).aggregate(total=Sum("amount"))["total"]
            or ZERO
        )
        available = max(payable.remaining - in_flight, ZERO)
        if amount > available:
            raise DomainError(
                f"Summa qolgan qarzdan ({format_uzs(available)}) oshmasligi kerak.", "payment_too_large"
            )
        payment = Payment.objects.create(
            payable=payable,
            amount=amount,
            method=method,
            paid_on=paid_on,
            note=note,
            created_by=actor.user,
            status=PaymentStatus.PAID if completed else PaymentStatus.PENDING,
        )
        AuditService.record(
            actor,
            "payment.created",
            payment,
            new={"payable": payable.pk, "amount": amount, "status": payment.status},
        )
        if completed:
            PaymentService._apply(actor, payment, payable)
        return payment

    @staticmethod
    @transaction.atomic
    def confirm(actor: Actor, payment_id: int) -> Payment:
        actor.require_admin()
        payment, payable = PaymentService._lock_payment(payment_id, PaymentStatus.PENDING)
        PaymentService._set_status(actor, payment, PaymentStatus.PAID, "")
        PaymentService._apply(actor, payment, payable)
        return payment

    @staticmethod
    @transaction.atomic
    def fail(actor: Actor, payment_id: int, reason: str) -> Payment:
        actor.require_admin()
        payment, _ = PaymentService._lock_payment(payment_id, PaymentStatus.PENDING)
        PaymentService._set_status(actor, payment, PaymentStatus.FAILED, reason)
        return payment

    @staticmethod
    @transaction.atomic
    def cancel(actor: Actor, payment_id: int, reason: str) -> Payment:
        """Cancel a payout. A completed one is reversed in the ledger and the debt is restored."""
        actor.require_admin()
        payment, payable = PaymentService._lock_payment(payment_id, PaymentStatus.PENDING, PaymentStatus.PAID)
        was_paid = payment.status == PaymentStatus.PAID
        PaymentService._set_status(actor, payment, PaymentStatus.CANCELLED, reason)
        if was_paid:
            TransactionService.reverse(actor, payment.transactions.get(reverses=None), reason)
            payable.paid_amount -= payment.amount
            payable.status = payable.compute_status()
            payable.save()
            NotificationService.payment_cancelled(payable, payment.amount)
        return payment

    @staticmethod
    def _apply(actor: Actor, payment: Payment, payable: Payable) -> None:
        TransactionService.post(
            actor,
            payable.service,
            PaymentService.PAYOUT_TYPE[payable.party],
            payment.amount,
            party=payable.party,
            method=payment.method,
            occurred_on=payment.paid_on,
            note=payment.note,
            payment=payment,
        )
        payable.paid_amount += payment.amount
        payable.status = payable.compute_status()
        payable.save()
        NotificationService.payment_recorded(payable, payment.amount)

    @staticmethod
    def _set_status(actor: Actor, payment: Payment, status: str, reason: str) -> None:
        old = payment.status
        payment.status, payment.status_reason = status, reason
        payment.save(update_fields=["status", "status_reason", "updated_at"])
        AuditService.record(
            actor,
            f"payment.{status.lower()}",
            payment,
            old={"status": old},
            new={"status": status, "reason": reason},
        )

    @staticmethod
    def _lock_payable(payable_id: int) -> Payable:
        service_id = Payable.objects.filter(pk=payable_id).values_list("service_id", flat=True).first()
        if service_id is None:
            raise NotFoundError("To'lov majburiyati topilmadi.")
        service = lock_service(service_id)
        payable = Payable.objects.select_for_update().get(pk=payable_id)
        payable.service = service
        return payable

    @staticmethod
    def _lock_payment(payment_id: int, *allowed: str) -> tuple[Payment, Payable]:
        payable_id = Payment.objects.filter(pk=payment_id).values_list("payable_id", flat=True).first()
        if payable_id is None:
            raise NotFoundError("To'lov topilmadi.")
        payable = PaymentService._lock_payable(payable_id)
        payment = Payment.objects.select_for_update().get(pk=payment_id)
        if payment.status not in allowed:
            raise ConflictError(
                f"To'lov holati: \"{payment.get_status_display()}\". Amalni bajarib bo'lmaydi."
            )
        return payment, payable
