from __future__ import annotations

from typing import Any

from django.db import transaction

from accounts.models import Role
from accounts.services import UserService
from audit.services import AuditService
from common.actor import Actor
from common.percentages import validate_percentage

from .models import Producer

USER_FIELDS = ("full_name", "phone", "telegram_id", "is_active")


class ProducerService:
    @staticmethod
    @transaction.atomic
    def create(
        actor: Actor, *, full_name: str, phone: str = "", telegram_id: int | None = None, **profile: Any
    ) -> Producer:
        user = UserService.create(
            actor, role=Role.PRODUCER, full_name=full_name, phone=phone, telegram_id=telegram_id
        )
        producer = Producer(user=user, **profile)
        validate_percentage(producer.default_percentage, "Produser ulushi")
        producer.save()
        AuditService.record(actor, "producer.created", producer, new=profile)
        return producer

    @staticmethod
    @transaction.atomic
    def update(actor: Actor, producer: Producer, changes: dict[str, Any]) -> Producer:
        actor.require_admin()
        producer = Producer.objects.select_for_update(of=("self",)).select_related("user").get(pk=producer.pk)
        account = {key: changes.pop(key) for key in USER_FIELDS if key in changes}
        if account:
            producer.user = UserService.update(actor, producer.user, account)
        old = {key: getattr(producer, key) for key in changes}
        for key, value in changes.items():
            setattr(producer, key, value)
        validate_percentage(producer.default_percentage, "Produser ulushi")
        producer.save()
        AuditService.record_change(actor, "producer.updated", producer, old, changes)
        return producer
