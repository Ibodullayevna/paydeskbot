"""Money rules. All amounts are Decimal and all user-facing amounts are whole so'm."""

from decimal import ROUND_HALF_UP, Decimal

from django.db import models

ZERO = Decimal("0")
HUNDRED = Decimal("100")
WHOLE_SOM = Decimal("1")
MAX_AMOUNT = Decimal("999999999999")


def round_money(value: Decimal) -> Decimal:
    if not isinstance(value, Decimal):
        raise TypeError("Money must be Decimal")
    return value.quantize(WHOLE_SOM, rounding=ROUND_HALF_UP)


def format_uzs(value: Decimal) -> str:
    return f"{round_money(value):,}".replace(",", " ") + " UZS"


class MoneyField(models.DecimalField):
    def __init__(self, *args, **kwargs):
        kwargs.setdefault("max_digits", 18)
        kwargs.setdefault("decimal_places", 2)
        super().__init__(*args, **kwargs)


class PercentField(models.DecimalField):
    def __init__(self, *args, **kwargs):
        kwargs.setdefault("max_digits", 5)
        kwargs.setdefault("decimal_places", 2)
        super().__init__(*args, **kwargs)
