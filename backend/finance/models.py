from decimal import Decimal

from django.db import models
from django.db.models import Q

from common.models import TimeStampedModel
from common.money import PercentField


class FinanceConfig(TimeStampedModel):
    """Singleton with the defaults copied into each new order."""

    id = models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)
    admin_percentage = PercentField(default=Decimal("10"))
    day_start_hour = models.PositiveSmallIntegerField(
        default=5, help_text="Messages written before this hour belong to the previous day's weddings."
    )

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(day_start_hour__lte=12), name="finance_day_start"),
            models.CheckConstraint(condition=Q(id=1), name="finance_config_singleton"),
            models.CheckConstraint(
                condition=Q(admin_percentage__range=(0, 100)), name="finance_admin_pct_range"
            ),
        ]

    def __str__(self) -> str:
        return "Moliyaviy sozlamalar"

    @classmethod
    def current(cls) -> "FinanceConfig":
        return cls.objects.get_or_create(pk=1)[0]
