from datetime import timedelta

from celery import shared_task
from django.utils import timezone

from transactions.models import IdempotencyRecord

from .models import AuthSession, Invite


@shared_task
def purge_expired() -> None:
    now = timezone.now()
    AuthSession.objects.filter(expires_at__lt=now).delete()
    Invite.objects.filter(expires_at__lt=now - timedelta(days=30)).delete()
    IdempotencyRecord.objects.filter(created_at__lt=now - timedelta(days=30)).delete()
