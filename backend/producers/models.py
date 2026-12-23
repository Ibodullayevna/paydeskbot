from decimal import Decimal

from django.conf import settings
from django.db import models
from django.db.models import Q

from common.models import TimeStampedModel
from common.money import PercentField


class Producer(TimeStampedModel):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="producer")
    default_percentage = PercentField(default=Decimal("40"))
    photo = models.FileField(upload_to="photos", blank=True)
    note = models.TextField(blank=True)

    class Meta:
        ordering = ["user__full_name", "id"]
        constraints = [
            models.CheckConstraint(
                condition=Q(default_percentage__range=(0, 100)), name="producer_pct_range"
            ),
        ]

    def __str__(self) -> str:
        return self.user.full_name
