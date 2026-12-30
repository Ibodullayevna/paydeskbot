import logging

from celery import shared_task
from django.db.models import DecimalField, F, Sum, Value
from django.db.models.functions import Coalesce

from .models import Account

logger = logging.getLogger(__name__)


def ledger_mismatches() -> list[int]:
    """Accounts whose balance differs from the sum of their ledger rows. Always empty unless data is damaged."""
    zero = Value(0, output_field=DecimalField(max_digits=18, decimal_places=2))
    return list(
        Account.objects.annotate(total=Coalesce(Sum("entries__amount"), zero))
        .exclude(balance=F("total"))
        .values_list("pk", flat=True)
    )


@shared_task
def verify_ledger() -> int:
    broken = ledger_mismatches()
    if broken:
        logger.error("Ledger mismatch in accounts %s", broken)
    return len(broken)
