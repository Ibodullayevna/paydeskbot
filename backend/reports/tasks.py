from celery import shared_task
from django.utils import timezone

from books.models import ReportDelivery, SendStatus

from .delivery import deliver


@shared_task(rate_limit="20/s")
def send_report(delivery_id: int) -> None:
    delay = deliver(delivery_id)
    if delay is not None and delay < 60:
        send_report.apply_async((delivery_id,), countdown=delay)


@shared_task
def send_pending() -> None:
    """The delivery table is an outbox: pick up what an immediate task missed."""
    due = ReportDelivery.objects.filter(status=SendStatus.PENDING, next_attempt_at__lte=timezone.now())
    for pk in due.order_by("next_attempt_at").values_list("pk", flat=True)[:200]:
        send_report.delay(pk)
