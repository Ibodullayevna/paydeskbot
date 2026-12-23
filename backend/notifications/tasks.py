from celery import shared_task
from django.utils import timezone

from .models import Delivery, Notification
from .services import NotificationService


# Telegram allows about 30 messages a second per bot; the limit is per worker process group.
@shared_task(rate_limit="20/s")
def deliver(notification_id: int) -> None:
    delay = NotificationService.deliver(notification_id)
    if delay is not None and delay < 60:
        deliver.apply_async((notification_id,), countdown=delay)


@shared_task
def deliver_pending() -> None:
    due = Notification.objects.filter(delivery=Delivery.PENDING, next_attempt_at__lte=timezone.now())
    for pk in due.order_by("next_attempt_at").values_list("pk", flat=True)[:500]:
        deliver.delay(pk)
