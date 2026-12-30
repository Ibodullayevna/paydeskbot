from typing import Any

from django.db import transaction

from audit.services import AuditService
from common.actor import Actor
from common.percentages import validate_percentage

from .models import FinanceConfig


class FinanceConfigService:
    @staticmethod
    @transaction.atomic
    def update(actor: Actor, **changes: Any) -> FinanceConfig:
        """Applies to weddings recorded from now on; existing ones keep their own percentage."""
        actor.require_admin()
        if "admin_percentage" in changes:
            validate_percentage(changes["admin_percentage"], "Admin haqi")
        FinanceConfig.current()
        config = FinanceConfig.objects.select_for_update().get(pk=1)
        old = {name: getattr(config, name) for name in changes}
        for name, value in changes.items():
            setattr(config, name, value)
        config.save()
        AuditService.record_change(actor, "finance.config_updated", config, old, changes)
        return config
