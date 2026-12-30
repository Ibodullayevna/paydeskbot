"""Archive. This table belongs to the first version of the platform and is kept with its data.

Nothing writes to it any more: the books live in the `books` app.
"""

from django.conf import settings
from django.db import models
from django.db.models import F, Q

from common.models import TimeStampedModel
from common.money import MoneyField, PercentField


class ServiceType(models.TextChoices):
    WEDDING = "WEDDING", "To'y"
    BIRROV = "BIRROV", "Birrov"
    CONCERT = "CONCERT", "Konsert"
    PRIVATE = "PRIVATE", "Xususiy tadbir"
    OTHER = "OTHER", "Boshqa"


class ServiceStatus(models.TextChoices):
    DRAFT = "DRAFT", "Qoralama"
    CONFIRMED = "CONFIRMED", "Tasdiqlangan"
    IN_PROGRESS = "IN_PROGRESS", "Jarayonda"
    COMPLETED = "COMPLETED", "Yakunlangan"
    CANCELLED = "CANCELLED", "Bekor qilingan"
    SETTLEMENT_PENDING = "SETTLEMENT_PENDING", "Hisob-kitob tasdig'ida"
    SETTLED = "SETTLED", "Hisob-kitob qilingan"


class Service(TimeStampedModel):
    """One engagement (wedding, concert, ...) and the financial agreement that applies to it."""

    title = models.CharField(max_length=200)
    service_type = models.CharField(max_length=10, choices=ServiceType.choices)
    artist = models.ForeignKey("artists.Artist", on_delete=models.PROTECT, related_name="services")
    producer = models.ForeignKey(
        "producers.Producer", on_delete=models.PROTECT, null=True, blank=True, related_name="services"
    )
    client_name = models.CharField(max_length=150, blank=True)
    client_phone = models.CharField(max_length=20, blank=True)
    address = models.CharField(max_length=300, blank=True)
    event_date = models.DateField(db_index=True)
    event_time = models.TimeField(null=True, blank=True)
    agreed_amount = MoneyField()
    admin_percentage = PercentField()
    artist_percentage = PercentField()
    producer_percentage = PercentField()
    notes = models.TextField(blank=True)
    status = models.CharField(
        max_length=20, choices=ServiceStatus.choices, default=ServiceStatus.DRAFT, db_index=True
    )
    cancel_reason = models.CharField(max_length=300, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")

    class Meta:
        ordering = ["-event_date", "-id"]
        constraints = [
            models.CheckConstraint(condition=Q(agreed_amount__gt=0), name="service_amount_positive"),
            models.CheckConstraint(
                condition=Q(admin_percentage__range=(0, 100)), name="service_admin_pct_range"
            ),
            models.CheckConstraint(
                condition=Q(artist_percentage__range=(0, 100))
                & Q(producer_percentage=100 - F("artist_percentage")),
                name="service_split_is_100",
            ),
            models.CheckConstraint(
                condition=Q(producer__isnull=False) | Q(producer_percentage=0),
                name="service_no_producer_no_share",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.title} ({self.event_date:%d.%m.%Y})"


class ServiceAttachment(models.Model):
    service = models.ForeignKey(Service, on_delete=models.CASCADE, related_name="attachments")
    file = models.FileField(upload_to="attachments")
    name = models.CharField(max_length=200)
    size = models.PositiveIntegerField()
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]

    def __str__(self) -> str:
        return self.name
