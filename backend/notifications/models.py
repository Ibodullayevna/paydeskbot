from django.conf import settings
from django.db import models


class NotificationKind(models.TextChoices):
    WITHDRAWAL = "WITHDRAWAL", "Pul olish"
    GROUP_ADDED = "GROUP_ADDED", "Yangi guruh"
    MESSAGE_FAILED = "MESSAGE_FAILED", "Hisob-kitob saqlanmadi"
    REPORT_FAILED = "REPORT_FAILED", "Hisobot yuborilmadi"
    # Kinds of the first version, kept for the notifications already stored.
    SERVICE_CREATED = "SERVICE_CREATED", "Yangi xizmat"
    SERVICE_CANCELLED = "SERVICE_CANCELLED", "Xizmat bekor qilindi"
    INCOME_RECORDED = "INCOME_RECORDED", "Tushum"
    EXPENSE_SUBMITTED = "EXPENSE_SUBMITTED", "Yangi xarajat"
    EXPENSE_DECIDED = "EXPENSE_DECIDED", "Xarajat ko'rib chiqildi"
    SETTLEMENT_APPROVED = "SETTLEMENT_APPROVED", "Hisob-kitob yakunlandi"
    SETTLEMENT_REVERSED = "SETTLEMENT_REVERSED", "Hisob-kitob storno qilindi"
    SHARE_ADJUSTED = "SHARE_ADJUSTED", "Ulush tuzatildi"
    PAYMENT_RECORDED = "PAYMENT_RECORDED", "To'lov"
    PAYMENT_CANCELLED = "PAYMENT_CANCELLED", "To'lov bekor qilindi"


class Delivery(models.TextChoices):
    PENDING = "PENDING", "Navbatda"
    SENT = "SENT", "Yuborildi"
    FAILED = "FAILED", "Yuborilmadi"
    SKIPPED = "SKIPPED", "Telegram ulanmagan"


class Notification(models.Model):
    """In-app notification and, at the same time, the outbox for Telegram delivery."""

    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications"
    )
    kind = models.CharField(max_length=24, choices=NotificationKind.choices)
    text = models.TextField()
    service = models.ForeignKey("services.Service", on_delete=models.CASCADE, null=True, related_name="+")
    expense = models.ForeignKey("expenses.Expense", on_delete=models.CASCADE, null=True, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    read_at = models.DateTimeField(null=True)
    delivery = models.CharField(max_length=8, choices=Delivery.choices, default=Delivery.PENDING)
    attempts = models.PositiveSmallIntegerField(default=0)
    next_attempt_at = models.DateTimeField(null=True)
    error = models.CharField(max_length=300, blank=True)

    class Meta:
        ordering = ["-id"]
        indexes = [
            models.Index(fields=["recipient", "read_at"]),
            models.Index(
                fields=["next_attempt_at"], condition=models.Q(delivery="PENDING"), name="notification_outbox"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.kind} > {self.recipient_id}"
