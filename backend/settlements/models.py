"""Archive. This table belongs to the first version of the platform and is kept with its data.

Nothing writes to it any more: the books live in the `books` app.
"""

from django.conf import settings
from django.core.serializers.json import DjangoJSONEncoder
from django.db import models
from django.db.models import F, Q

from common.models import TimeStampedModel
from common.money import MoneyField, PercentField


class SettlementStatus(models.TextChoices):
    PENDING = "PENDING", "Tasdiq kutilmoqda"
    APPROVED = "APPROVED", "Tasdiqlangan"
    DISCARDED = "DISCARDED", "Qaytarilgan"
    REVERSED = "REVERSED", "Storno qilingan"


class Party(models.TextChoices):
    ADMIN = "ADMIN", "Administrator"
    ARTIST = "ARTIST", "San'atkor"
    PRODUCER = "PRODUCER", "Produser"


class Settlement(TimeStampedModel):
    """Snapshot of one calculation.

    After approval a database trigger (migration 0002) allows only the move to REVERSED.
    """

    service = models.ForeignKey("services.Service", on_delete=models.PROTECT, related_name="settlements")
    status = models.CharField(
        max_length=10, choices=SettlementStatus.choices, default=SettlementStatus.PENDING
    )
    artist = models.ForeignKey("artists.Artist", on_delete=models.PROTECT, related_name="+")
    producer = models.ForeignKey("producers.Producer", on_delete=models.PROTECT, null=True, related_name="+")
    agreed_amount = MoneyField()
    gross_income = MoneyField()
    approved_expenses = MoneyField()
    net_profit = MoneyField()
    admin_percentage = PercentField()
    admin_commission = MoneyField()
    distributable_profit = MoneyField()
    artist_percentage = PercentField()
    artist_share = MoneyField()
    producer_percentage = PercentField()
    producer_share = MoneyField()
    distributed = models.BooleanField(help_text="False when net profit was zero or negative.")
    snapshot = models.JSONField(
        encoder=DjangoJSONEncoder, help_text="Income and expense lines at that moment."
    )
    submitted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, related_name="+"
    )
    approved_at = models.DateTimeField(null=True, db_index=True)
    reversed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, related_name="+"
    )
    reversed_at = models.DateTimeField(null=True)
    reversal_reason = models.CharField(max_length=300, blank=True)

    class Meta:
        ordering = ["-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["service"],
                condition=Q(status__in=["PENDING", "APPROVED"]),
                name="settlement_one_active_per_service",
            ),
            models.CheckConstraint(
                condition=Q(net_profit=F("gross_income") - F("approved_expenses")),
                name="settlement_net_matches",
            ),
            models.CheckConstraint(
                condition=Q(distributed=False, admin_commission=0, artist_share=0, producer_share=0)
                | Q(
                    distributed=True,
                    net_profit__gt=0,
                    net_profit=F("admin_commission") + F("artist_share") + F("producer_share"),
                ),
                name="settlement_shares_add_up",
            ),
        ]

    def __str__(self) -> str:
        return f"Hisob-kitob #{self.pk}: {self.service}"


class Adjustment(models.Model):
    """Moves part of a settled share from one party to another. The total never changes."""

    settlement = models.ForeignKey(Settlement, on_delete=models.PROTECT, related_name="adjustments")
    from_party = models.CharField(max_length=10, choices=Party.choices)
    to_party = models.CharField(max_length=10, choices=Party.choices)
    amount = MoneyField()
    reason = models.CharField(max_length=300)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]
        constraints = [
            models.CheckConstraint(condition=Q(amount__gt=0), name="adjustment_amount_positive"),
            models.CheckConstraint(condition=~Q(from_party=F("to_party")), name="adjustment_parties_differ"),
        ]

    def __str__(self) -> str:
        return f"{self.from_party} > {self.to_party}: {self.amount}"
