from decimal import Decimal

from .errors import DomainError
from .money import HUNDRED, ZERO


def validate_percentage(value: Decimal, label: str) -> None:
    if not isinstance(value, Decimal):
        raise TypeError("Percentages must be Decimal")
    if not ZERO <= value <= HUNDRED:
        raise DomainError(f"{label} 0 dan 100 gacha bo'lishi kerak.", "invalid_percentage")


def validate_split(artist: Decimal, producer: Decimal) -> None:
    validate_percentage(artist, "San'atkor ulushi")
    validate_percentage(producer, "Produser ulushi")
    if artist + producer != HUNDRED:
        raise DomainError("San'atkor va produser ulushlari yig'indisi 100% bo'lishi kerak.", "invalid_split")
