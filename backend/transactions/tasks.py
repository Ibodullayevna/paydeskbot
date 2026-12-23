import logging

from celery import shared_task
from django.db.models import DecimalField, F, OuterRef, Q, Subquery, Sum
from django.db.models.functions import Coalesce

from common.money import ZERO

from .models import Payable, Transaction

logger = logging.getLogger(__name__)


def ledger_mismatches() -> list[int]:
    """Payables whose stored paid amount differs from the ledger. Must always be empty."""
    paid = (
        Transaction.objects.filter(payment__payable=OuterRef("pk"))
        .order_by()
        .values("payment__payable")
        .annotate(total=Sum("amount"))
        .values("total")
    )
    ledger = Coalesce(Subquery(paid), ZERO, output_field=DecimalField(max_digits=18, decimal_places=2))
    return list(
        Payable.objects.annotate(ledger=ledger)
        .filter(~Q(ledger=F("paid_amount")))
        .values_list("pk", flat=True)
    )


@shared_task
def verify_ledger() -> int:
    broken = ledger_mismatches()
    if broken:
        logger.error("Ledger mismatch in payables %s", broken)
    return len(broken)
