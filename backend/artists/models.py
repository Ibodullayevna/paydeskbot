from decimal import Decimal

from django.conf import settings
from django.db import models
from django.db.models import F, Q

from common.models import TimeStampedModel
from common.money import PercentField


class Artist(TimeStampedModel):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="artist")
    producer = models.ForeignKey(
        "producers.Producer", on_delete=models.PROTECT, null=True, blank=True, related_name="artists"
    )
    default_artist_percentage = PercentField(default=Decimal("60"))
    default_producer_percentage = PercentField(default=Decimal("40"))
    photo = models.FileField(upload_to="photos", blank=True)
    note = models.TextField(blank=True)

    class Meta:
        ordering = ["user__full_name", "id"]
        constraints = [
            models.CheckConstraint(
                condition=Q(default_artist_percentage__range=(0, 100))
                & Q(default_producer_percentage=100 - F("default_artist_percentage")),
                name="artist_split_is_100",
            ),
            models.CheckConstraint(
                condition=Q(producer__isnull=False) | Q(default_producer_percentage=0),
                name="artist_no_producer_no_share",
            ),
        ]

    def __str__(self) -> str:
        return self.user.full_name
