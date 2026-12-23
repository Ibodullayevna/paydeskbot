from decimal import Decimal

from django.db import transaction

from audit.services import AuditService
from common.actor import Actor
from common.percentages import validate_percentage

from .models import FinanceConfig


class FinanceConfigService:
    @staticmethod
    @transaction.atomic
    def update(actor: Actor, *, admin_percentage: Decimal) -> FinanceConfig:
        """Applies to services created from now on; existing agreements keep their own percentage."""
        actor.require_admin()
        validate_percentage(admin_percentage, "Administrator komissiyasi")
        FinanceConfig.current()
        config = FinanceConfig.objects.select_for_update().get(pk=1)
        old = {"admin_percentage": config.admin_percentage}
        config.admin_percentage = admin_percentage
        config.save()
        AuditService.record_change(
            actor, "finance.config_updated", config, old, {"admin_percentage": admin_percentage}
        )
        return config
