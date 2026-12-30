"""Money rules. All amounts are Decimal. So'm amounts are whole; dollar amounts have cents."""

from decimal import ROUND_HALF_UP, Decimal

from django.db import models

ZERO = Decimal("0")
HUNDRED = Decimal("100")
MAX_AMOUNT = Decimal("999999999999")


class Currency(models.TextChoices):
    UZS = "UZS", "so'm"
    USD = "USD", "dollar"


SMALLEST_UNIT = {Currency.UZS: Decimal("1"), Currency.USD: Decimal("0.01")}


def round_money(value: Decimal, currency: str = Currency.UZS) -> Decimal:
    if not isinstance(value, Decimal):
        raise TypeError("Money must be Decimal")
    return value.quantize(SMALLEST_UNIT[Currency(currency)], rounding=ROUND_HALF_UP)


def format_money(value: Decimal, currency: str = Currency.UZS) -> str:
    """3 700 000 so'm, $1 250 or $1 250.50, with a minus sign in front."""
    text = f"{abs(round_money(value, currency)):,}".replace(",", " ").removesuffix(".00")
    sign = "-" if value < 0 else ""
    return f"{sign}${text}" if currency == Currency.USD else f"{sign}{text} so'm"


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
