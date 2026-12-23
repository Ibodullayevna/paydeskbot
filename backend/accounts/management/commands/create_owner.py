from django.core.management.base import BaseCommand, CommandError
from django.db import IntegrityError, transaction

from accounts.models import Role, User
from audit.services import AuditService
from common.actor import SYSTEM


class Command(BaseCommand):
    help = "Create the system owner: the first administrator, who may add other administrators."

    def add_arguments(self, parser):
        parser.add_argument("--telegram-id", type=int, required=True)
        parser.add_argument("--name", required=True)
        parser.add_argument("--phone", default="")

    @transaction.atomic
    def handle(self, *args, telegram_id: int, name: str, phone: str, **options):
        user = User(telegram_id=telegram_id, full_name=name, phone=phone, role=Role.ADMIN, is_owner=True)
        user.set_unusable_password()
        try:
            with transaction.atomic():
                user.save()
        except IntegrityError as exc:
            raise CommandError("A user with this Telegram ID already exists.") from exc
        AuditService.record(SYSTEM, "user.created", user, new={"role": "ADMIN", "is_owner": True})
        self.stdout.write(self.style.SUCCESS(f"Owner created: {user.full_name} (id={user.pk})"))
