from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from audit.services import AuditService
from common.actor import Actor
from common.errors import ConflictError, DomainError, NotFoundError
from common.money import HUNDRED, ZERO, format_uzs, round_money
from common.percentages import validate_percentage, validate_split
from expenses.models import Expense, ExpenseStatus
from notifications.services import NotificationService
from services.models import Service, ServiceStatus
from transactions.models import Payable, PaymentStatus, Transaction, TransactionType
from transactions.services import PaymentService, TransactionService, lock_service, require_positive

from .models import Adjustment, Party, Settlement, SettlementStatus


@dataclass(frozen=True, slots=True)
class Calculation:
    gross_income: Decimal
    approved_expenses: Decimal
    net_profit: Decimal
    admin_percentage: Decimal
    admin_commission: Decimal
    distributable_profit: Decimal
    artist_percentage: Decimal
    artist_share: Decimal
    producer_percentage: Decimal
    producer_share: Decimal
    distributed: bool


def calculate(
    *,
    gross_income: Decimal,
    approved_expenses: Decimal,
    admin_percentage: Decimal,
    artist_percentage: Decimal,
    producer_percentage: Decimal,
) -> Calculation:
    """The settlement formula, free of side effects.

    Commission and the artist's share are rounded half-up to whole so'm. The producer receives the
    remainder, so the parts always add up to the net profit exactly.
    """
    for value in (gross_income, approved_expenses):
        if not isinstance(value, Decimal):
            raise TypeError("Money must be Decimal")
        if value < ZERO:
            raise DomainError("Tushum va xarajat manfiy bo'lishi mumkin emas.", "invalid_amount")
    validate_percentage(admin_percentage, "Administrator komissiyasi")
    validate_split(artist_percentage, producer_percentage)

    net = gross_income - approved_expenses
    distributed = net > ZERO
    commission = distributable = artist = producer = ZERO
    if distributed:
        commission = round_money(net * admin_percentage / HUNDRED)
        distributable = net - commission
        artist = (
            distributable
            if artist_percentage == HUNDRED
            else min(round_money(distributable * artist_percentage / HUNDRED), distributable)
        )
        producer = distributable - artist
    return Calculation(
        gross_income,
        approved_expenses,
        net,
        admin_percentage,
        commission,
        distributable,
        artist_percentage,
        artist,
        producer_percentage,
        producer,
        distributed,
    )


class SettlementService:
    @staticmethod
    def preview(service: Service) -> Calculation:
        """What the settlement would be with the money recorded so far."""
        expenses = Transaction.objects.filter(service=service, type=TransactionType.EXPENSE)
        return calculate(
            gross_income=TransactionService.net_income(service),
            approved_expenses=expenses.aggregate(total=Sum("amount"))["total"] or ZERO,
            admin_percentage=service.admin_percentage,
            artist_percentage=service.artist_percentage,
            producer_percentage=service.producer_percentage,
        )

    @staticmethod
    @transaction.atomic
    def submit(actor: Actor, service_id: int, *, accept_unpaid: bool = False) -> Settlement:
        """Freeze the service's money and store the calculation for approval."""
        actor.require_admin()
        service = lock_service(service_id)
        if service.status != ServiceStatus.COMPLETED:
            raise ConflictError("Hisob-kitob faqat yakunlangan xizmat uchun qilinadi.")
        if service.expenses.filter(status=ExpenseStatus.PENDING).exists():
            raise ConflictError("Avval barcha xarajatlarni tasdiqlang yoki rad eting.", "pending_expenses")
        result = SettlementService.preview(service)
        if result.gross_income < service.agreed_amount and not accept_unpaid:
            missing = format_uzs(service.agreed_amount - result.gross_income)
            raise ConflictError(f"Mijoz hali {missing} to'lamagan.", "client_unpaid")
        settlement = Settlement.objects.create(
            service=service,
            artist_id=service.artist_id,
            producer_id=service.producer_id,
            agreed_amount=service.agreed_amount,
            submitted_by=actor.user,
            snapshot=SettlementService._lines(service),
            **{name: getattr(result, name) for name in Calculation.__dataclass_fields__},
        )
        SettlementService._move(service, ServiceStatus.SETTLEMENT_PENDING)
        AuditService.record(
            actor,
            "settlement.submitted",
            settlement,
            new={"net_profit": result.net_profit, "service": service.pk},
        )
        return settlement

    @staticmethod
    @transaction.atomic
    def send_back(actor: Actor, service_id: int) -> Settlement:
        """Return an unapproved settlement so that income and expenses can be changed again."""
        actor.require_admin()
        service, settlement = SettlementService._active(service_id, SettlementStatus.PENDING)
        settlement.status = SettlementStatus.DISCARDED
        settlement.save(update_fields=["status", "updated_at"])
        SettlementService._move(service, ServiceStatus.COMPLETED)
        AuditService.record(actor, "settlement.sent_back", settlement)
        return settlement

    @staticmethod
    @transaction.atomic
    def approve(actor: Actor, service_id: int) -> Settlement:
        actor.require_admin()
        service, settlement = SettlementService._active(service_id, SettlementStatus.PENDING)
        current = SettlementService.preview(service)
        if any(
            getattr(settlement, name) != getattr(current, name) for name in Calculation.__dataclass_fields__
        ):
            raise ConflictError("Ma'lumotlar o'zgargan. Hisob-kitobni qaytarib, qaytadan yuboring.")
        settlement.status = SettlementStatus.APPROVED
        settlement.approved_by = actor.user
        settlement.approved_at = timezone.now()
        settlement.save()
        if settlement.admin_commission > ZERO:
            TransactionService.post(
                actor,
                service,
                TransactionType.ADMIN_COMMISSION,
                settlement.admin_commission,
                party=Party.ADMIN,
                settlement=settlement,
            )
        PaymentService.set_payable(service, Party.ARTIST, settlement.artist_share)
        PaymentService.set_payable(service, Party.PRODUCER, settlement.producer_share)
        SettlementService._move(service, ServiceStatus.SETTLED)
        AuditService.record(
            actor,
            "settlement.approved",
            settlement,
            new={
                "net_profit": settlement.net_profit,
                "admin_commission": settlement.admin_commission,
                "artist_share": settlement.artist_share,
                "producer_share": settlement.producer_share,
            },
        )
        NotificationService.settlement_approved(service, settlement)
        return settlement

    @staticmethod
    @transaction.atomic
    def reverse(actor: Actor, service_id: int, reason: str) -> Settlement:
        """Undo an approved settlement. Payouts already made stay and count toward the next settlement."""
        actor.require_admin()
        service, settlement = SettlementService._active(service_id, SettlementStatus.APPROVED)
        payables = Payable.objects.select_for_update().filter(service=service)
        if any(p.payments.filter(status=PaymentStatus.PENDING).exists() for p in payables):
            raise ConflictError("Avval kutilayotgan to'lovlarni tasdiqlang yoki bekor qiling.")
        for entry in settlement.transactions.filter(reverses=None):
            TransactionService.reverse(actor, entry, reason)
        for payable in payables:
            PaymentService.set_payable(service, payable.party, ZERO)
        settlement.status = SettlementStatus.REVERSED
        settlement.reversed_by = actor.user
        settlement.reversed_at = timezone.now()
        settlement.reversal_reason = reason
        settlement.save()
        SettlementService._move(service, ServiceStatus.COMPLETED)
        AuditService.record(actor, "settlement.reversed", settlement, new={"reason": reason})
        NotificationService.settlement_reversed(service)
        return settlement

    @staticmethod
    @transaction.atomic
    def adjust(
        actor: Actor, service_id: int, *, from_party: str, to_party: str, amount: Decimal, reason: str
    ) -> Adjustment:
        """Move part of one party's share to another without touching the approved snapshot."""
        actor.require_admin()
        require_positive(amount)
        if from_party == to_party:
            raise DomainError("Tomonlar har xil bo'lishi kerak.")
        service, settlement = SettlementService._active(service_id, SettlementStatus.APPROVED)
        if Party.PRODUCER in (from_party, to_party) and service.producer_id is None:
            raise DomainError("Bu xizmatda produser yo'q.")
        shares = SettlementService.effective_shares(settlement)
        if amount > shares[from_party]:
            raise DomainError(
                f"Summa tomonning ulushidan ({format_uzs(shares[from_party])}) oshmasligi kerak."
            )
        adjustment = Adjustment.objects.create(
            settlement=settlement,
            from_party=from_party,
            to_party=to_party,
            amount=amount,
            reason=reason,
            created_by=actor.user,
        )
        for party, delta in ((from_party, -amount), (to_party, amount)):
            TransactionService.post(
                actor,
                service,
                TransactionType.ADJUSTMENT,
                delta,
                party=party,
                settlement=settlement,
                note=reason,
            )
            if party != Party.ADMIN:
                payable = PaymentService.set_payable(service, party, shares[party] + delta)
                if payable:
                    NotificationService.share_adjusted(payable, delta)
        AuditService.record(
            actor,
            "settlement.adjusted",
            settlement,
            new={"from": from_party, "to": to_party, "amount": amount, "reason": reason},
        )
        return adjustment

    @staticmethod
    def effective_shares(settlement: Settlement) -> dict[str, Decimal]:
        """Approved shares with adjustments applied."""
        shares = {
            Party.ADMIN: settlement.admin_commission,
            Party.ARTIST: settlement.artist_share,
            Party.PRODUCER: settlement.producer_share,
        }
        for item in settlement.adjustments.all():
            shares[item.from_party] -= item.amount
            shares[item.to_party] += item.amount
        return shares

    @staticmethod
    def _active(service_id: int, status: str) -> tuple[Service, Settlement]:
        service = lock_service(service_id)
        settlement = Settlement.objects.select_for_update().filter(service=service, status=status).first()
        if settlement is None:
            raise NotFoundError("Bu holatdagi hisob-kitob topilmadi.")
        return service, settlement

    @staticmethod
    def _move(service: Service, status: str) -> None:
        service.status = status
        service.save(update_fields=["status", "updated_at"])

    @staticmethod
    def _lines(service: Service) -> dict:
        income = Transaction.objects.filter(
            service=service, type__in=[TransactionType.INCOME, TransactionType.REFUND]
        ).order_by("id")
        expenses = Expense.objects.filter(service=service, status=ExpenseStatus.APPROVED).order_by("id")
        return {
            "income": [
                {"id": t.pk, "type": t.type, "amount": t.amount, "date": t.occurred_on} for t in income
            ],
            "expenses": [
                {"id": e.pk, "title": e.title, "category": e.category, "amount": e.amount, "date": e.spent_on}
                for e in expenses
            ],
        }
