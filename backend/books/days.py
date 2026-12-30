from datetime import date, datetime, timedelta

from django.utils import timezone

from common.errors import DomainError
from finance.models import FinanceConfig


def business_day(moment: datetime) -> date:
    """Weddings end after midnight, so the first hours of a date still belong to the evening before."""
    start = FinanceConfig.current().day_start_hour
    return (timezone.localtime(moment) - timedelta(hours=start)).date()


def today() -> date:
    return business_day(timezone.now())


def require_not_future(day: date) -> None:
    if day > today():
        raise DomainError("Kelajakdagi sanani tanlab bo'lmaydi.", "future_date")
