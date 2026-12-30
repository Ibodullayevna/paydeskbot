"""Archive. This table belongs to the first version of the platform and is kept with its data.

Nothing writes to it any more: the books live in the `books` app.
"""

from django.conf import settings
from django.db import models
from django.db.models import Q

from common.models import TimeStampedModel
from common.money import MoneyField


class ExpenseCategory(models.TextChoices):
    TRANSPORT = "TRANSPORT", "Transport"
    FOOD = "FOOD", "Ovqatlanish"
    MUSICIANS = "MUSICIANS", "Musiqachilar"
    EQUIPMENT = "EQUIPMENT", "Texnika"
    HOTEL = "HOTEL", "Mehmonxona"
    ADVERTISING = "ADVERTISING", "Reklama"
    OTHER = "OTHER", "Boshqa"


class ExpenseStatus(models.TextChoices):
    PENDING = "PENDING", "Tasdiq kutilmoqda"
    APPROVED = "APPROVED", "Tasdiqlangan"
    REJECTED = "REJECTED", "Rad etilgan"
    VOIDED = "VOIDED", "Bekor qilingan"


class Expense(TimeStampedModel):
    service = models.ForeignKey("services.Service", on_delete=models.PROTECT, related_name="expenses")
    title = models.CharField(max_length=200)
    category = models.CharField(max_length=12, choices=ExpenseCategory.choices)
    amount = MoneyField()
    spent_on = models.DateField()
    note = models.TextField(blank=True)
    receipt = models.FileField(upload_to="receipts", blank=True)
    status = models.CharField(
        max_length=10, choices=ExpenseStatus.choices, default=ExpenseStatus.PENDING, db_index=True
    )
    submitted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, related_name="+"
    )
    decided_at = models.DateTimeField(null=True)
    decision_reason = models.CharField(max_length=300, blank=True)

    class Meta:
        ordering = ["-spent_on", "-id"]
        constraints = [models.CheckConstraint(condition=Q(amount__gt=0), name="expense_amount_positive")]

    def __str__(self) -> str:
        return self.title
