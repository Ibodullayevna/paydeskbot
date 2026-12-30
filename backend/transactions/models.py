"""Archive. This table belongs to the first version of the platform and is kept with its data.

Nothing writes to it any more, except for IdempotencyRecord, which is still in use: the books live in the `books` app.
"""

from django.conf import settings
from django.core.serializers.json import DjangoJSONEncoder
from django.db import models
from django.db.models import Q

from common.models import TimeStampedModel
from common.money import MoneyField
from settlements.models import Party


class TransactionType(models.TextChoices):
    INCOME = "INCOME", "Tushum"
    EXPENSE = "EXPENSE", "Xarajat"
    ADMIN_COMMISSION = "ADMIN_COMMISSION", "Administrator komissiyasi"
    ARTIST_PAYOUT = "ARTIST_PAYOUT", "San'atkorga to'lov"
    PRODUCER_PAYOUT = "PRODUCER_PAYOUT", "Produserga to'lov"
    ADJUSTMENT = "ADJUSTMENT", "Tuzatish"
    REFUND = "REFUND", "Mijozga qaytarish"


# How each type moves the company's cash. Commission and adjustments only divide money already received.
CASH_SIGN = {
    TransactionType.INCOME: 1,
    TransactionType.EXPENSE: -1,
    TransactionType.ARTIST_PAYOUT: -1,
    TransactionType.PRODUCER_PAYOUT: -1,
    TransactionType.REFUND: -1,
    TransactionType.ADMIN_COMMISSION: 0,
    TransactionType.ADJUSTMENT: 0,
}


class PaymentMethod(models.TextChoices):
    CASH = "CASH", "Naqd"
    CARD = "CARD", "Karta"
    TRANSFER = "TRANSFER", "Bank o'tkazmasi"


class Transaction(models.Model):
    """Append-only ledger; a database trigger rejects UPDATE and DELETE (migration 0002).

    `amount` is in the type's own direction, so SUM(amount) per type is that type's total. A mistake
    is corrected by a second row with the opposite amount that points at the first through `reverses`.
    """

    type = models.CharField(max_length=20, choices=TransactionType.choices)
    amount = MoneyField()
    cash_delta = MoneyField()
    party = models.CharField(max_length=10, choices=Party.choices, blank=True)
    service = models.ForeignKey("services.Service", on_delete=models.PROTECT, related_name="transactions")
    artist = models.ForeignKey("artists.Artist", on_delete=models.PROTECT, related_name="+")
    producer = models.ForeignKey("producers.Producer", on_delete=models.PROTECT, null=True, related_name="+")
    expense = models.ForeignKey(
        "expenses.Expense", on_delete=models.PROTECT, null=True, related_name="transactions"
    )
    settlement = models.ForeignKey(
        "settlements.Settlement", on_delete=models.PROTECT, null=True, related_name="transactions"
    )
    payment = models.ForeignKey(
        "transactions.Payment", on_delete=models.PROTECT, null=True, related_name="transactions"
    )
    reverses = models.OneToOneField("self", on_delete=models.PROTECT, null=True, related_name="reversed_by")
    method = models.CharField(max_length=10, choices=PaymentMethod.choices, blank=True)
    note = models.CharField(max_length=300, blank=True)
    occurred_on = models.DateField()
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-id"]
        indexes = [models.Index(fields=["type", "occurred_on"]), models.Index(fields=["service", "type"])]
        constraints = [
            models.CheckConstraint(
                condition=Q(reverses__isnull=False, amount__lt=0) | Q(amount__gt=0) | Q(type="ADJUSTMENT"),
                name="transaction_sign",
            ),
            models.CheckConstraint(condition=~Q(amount=0), name="transaction_not_zero"),
        ]

    def __str__(self) -> str:
        return f"{self.type} {self.amount}"


class PayableStatus(models.TextChoices):
    PENDING = "PENDING", "Kutilmoqda"
    PARTIAL = "PARTIAL", "Qisman to'langan"
    PAID = "PAID", "To'langan"
    CANCELLED = "CANCELLED", "Bekor qilingan"


class Payable(TimeStampedModel):
    """What the company owes one beneficiary for one service.

    The row outlives a settlement reversal, so money already paid still counts toward the next settlement.
    """

    service = models.ForeignKey("services.Service", on_delete=models.PROTECT, related_name="payables")
    party = models.CharField(
        max_length=10, choices=[(Party.ARTIST, "San'atkor"), (Party.PRODUCER, "Produser")]
    )
    artist = models.ForeignKey("artists.Artist", on_delete=models.PROTECT, related_name="payables")
    producer = models.ForeignKey(
        "producers.Producer", on_delete=models.PROTECT, null=True, related_name="payables"
    )
    amount = MoneyField(default=0)
    paid_amount = MoneyField(default=0)
    status = models.CharField(max_length=10, choices=PayableStatus.choices, default=PayableStatus.PENDING)

    class Meta:
        ordering = ["-id"]
        constraints = [
            models.UniqueConstraint(fields=["service", "party"], name="payable_unique_per_party"),
            models.CheckConstraint(
                condition=Q(amount__gte=0) & Q(paid_amount__gte=0), name="payable_not_negative"
            ),
            models.CheckConstraint(
                condition=Q(party="ARTIST") | Q(producer__isnull=False), name="payable_producer_present"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.get_party_display()}: {self.service}"

    @property
    def remaining(self):
        """Negative when more was paid than is owed, for example after a reversal."""
        return self.amount - self.paid_amount

    def compute_status(self) -> str:
        if self.amount == 0:
            return PayableStatus.PAID if self.paid_amount else PayableStatus.CANCELLED
        if self.paid_amount == 0:
            return PayableStatus.PENDING
        return PayableStatus.PAID if self.paid_amount >= self.amount else PayableStatus.PARTIAL


class PaymentStatus(models.TextChoices):
    PENDING = "PENDING", "Kutilmoqda"
    PAID = "PAID", "To'langan"
    FAILED = "FAILED", "Amalga oshmadi"
    CANCELLED = "CANCELLED", "Bekor qilingan"


class Payment(TimeStampedModel):
    payable = models.ForeignKey(Payable, on_delete=models.PROTECT, related_name="payments")
    amount = MoneyField()
    method = models.CharField(max_length=10, choices=PaymentMethod.choices)
    status = models.CharField(max_length=10, choices=PaymentStatus.choices)
    paid_on = models.DateField()
    note = models.CharField(max_length=300, blank=True)
    status_reason = models.CharField(max_length=300, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")

    class Meta:
        ordering = ["-id"]
        constraints = [models.CheckConstraint(condition=Q(amount__gt=0), name="payment_amount_positive")]

    def __str__(self) -> str:
        return f"To'lov #{self.pk}"


class IdempotencyRecord(models.Model):
    """The stored answer to a request, returned again if the client repeats the same key."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    key = models.CharField(max_length=100)
    request_hash = models.CharField(max_length=64)
    response_status = models.PositiveSmallIntegerField(null=True)
    response_body = models.JSONField(null=True, encoder=DjangoJSONEncoder)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "key"], name="idempotency_unique_key")]

    def __str__(self) -> str:
        return self.key
