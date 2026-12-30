from __future__ import annotations

from datetime import date
from typing import Any

from django.db import models

from common.actor import Actor

from .models import AuditLog


class AuditService:
    @staticmethod
    def record(
        actor: Actor,
        action: str,
        obj: models.Model,
        *,
        old: dict[str, Any] | None = None,
        new: dict[str, Any] | None = None,
    ) -> AuditLog:
        return AuditLog.objects.create(
            user=actor.user,
            source=actor.source,
            ip=actor.ip,
            action=action,
            object_type=obj._meta.model_name,
            object_id=int(f"{obj.pk:%Y%m%d}") if isinstance(obj.pk, date) else obj.pk,
            object_label=str(obj)[:200],
            old_values=_plain(old),
            new_values=_plain(new),
        )

    @staticmethod
    def record_change(
        actor: Actor, action: str, obj: models.Model, old: dict[str, Any], new: dict[str, Any]
    ) -> AuditLog | None:
        """Record only the fields that really changed; record nothing if none did."""
        changed = [key for key in new if old.get(key) != new[key]]
        if not changed:
            return None
        return AuditService.record(
            actor,
            action,
            obj,
            old={key: old.get(key) for key in changed},
            new={key: new[key] for key in changed},
        )


def _plain(values: dict[str, Any] | None) -> dict[str, Any]:
    return {
        key: str(value) if isinstance(value, models.Model) else value for key, value in (values or {}).items()
    }
