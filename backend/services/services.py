from __future__ import annotations

from decimal import Decimal
from typing import Any

from django.core.files.uploadedfile import UploadedFile
from django.db import transaction

from artists.models import Artist
from audit.services import AuditService
from common.actor import Actor
from common.errors import ConflictError, DomainError
from common.files import store_name, validate_upload
from common.money import HUNDRED, ZERO
from common.percentages import validate_percentage, validate_split
from expenses.models import ExpenseStatus
from finance.models import FinanceConfig
from notifications.services import NotificationService
from transactions.services import TransactionService, lock_service, require_positive

from .models import Service, ServiceAttachment, ServiceStatus

S = ServiceStatus
# Moves a person can make directly. Settlement states are entered and left only through SettlementService.
TRANSITIONS: dict[str, tuple[str, ...]] = {
    S.DRAFT: (S.CONFIRMED, S.CANCELLED),
    S.CONFIRMED: (S.IN_PROGRESS, S.COMPLETED, S.CANCELLED),
    S.IN_PROGRESS: (S.COMPLETED, S.CANCELLED),
    S.COMPLETED: (S.CANCELLED,),
}
EDITABLE_STATUSES = (S.DRAFT, S.CONFIRMED, S.IN_PROGRESS, S.COMPLETED)
MAX_ATTACHMENTS = 20


class ServiceWorkflow:
    @staticmethod
    @transaction.atomic
    def create(
        actor: Actor,
        *,
        artist: Artist,
        confirm: bool = True,
        admin_percentage: Decimal | None = None,
        artist_percentage: Decimal | None = None,
        **fields: Any,
    ) -> Service:
        """Percentages not given explicitly come from the finance settings and the artist's agreement."""
        actor.require_admin()
        if not artist.user.is_active:
            raise ConflictError("San'atkor faol emas.")
        require_positive(fields["agreed_amount"])
        service = Service(artist=artist, producer=artist.producer, created_by=actor.user, **fields)
        service.admin_percentage = (
            FinanceConfig.current().admin_percentage if admin_percentage is None else admin_percentage
        )
        service.artist_percentage = (
            artist.default_artist_percentage if artist_percentage is None else artist_percentage
        )
        ServiceWorkflow._complete_split(service)
        service.save()
        AuditService.record(actor, "service.created", service, new=ServiceWorkflow._audited(service))
        if confirm:
            ServiceWorkflow._transition(actor, service, S.CONFIRMED)
        return service

    @staticmethod
    @transaction.atomic
    def update(actor: Actor, service_id: int, changes: dict[str, Any]) -> Service:
        actor.require_admin()
        service = lock_service(service_id)
        if service.status not in EDITABLE_STATUSES:
            raise ConflictError(f'"{service.get_status_display()}" holatidagi xizmatni tahrirlab bo\'lmaydi.')
        before = ServiceWorkflow._audited(service)
        artist = changes.pop("artist", service.artist)
        if artist.pk != service.artist_id:
            if service.transactions.exists() or service.expenses.exists():
                raise ConflictError("Pul harakati bor xizmatda san'atkorni almashtirib bo'lmaydi.")
            service.artist, service.producer = artist, artist.producer
            changes.setdefault("artist_percentage", artist.default_artist_percentage)
        if "agreed_amount" in changes:
            require_positive(changes["agreed_amount"])
        for key, value in changes.items():
            setattr(service, key, value)
        ServiceWorkflow._complete_split(service)
        service.save()
        AuditService.record_change(
            actor, "service.updated", service, before, ServiceWorkflow._audited(service)
        )
        return service

    @staticmethod
    @transaction.atomic
    def change_status(actor: Actor, service_id: int, target: str, reason: str = "") -> Service:
        actor.require_admin()
        service = lock_service(service_id)
        ServiceWorkflow._transition(actor, service, target, reason)
        return service

    @staticmethod
    def _transition(actor: Actor, service: Service, target: str, reason: str = "") -> None:
        if target not in TRANSITIONS.get(service.status, ()):
            raise ConflictError(
                f'"{service.get_status_display()}" holatidan "{S(target).label}" holatiga o\'tib bo\'lmaydi.',
                "invalid_transition",
            )
        if target == S.CANCELLED:
            ServiceWorkflow._check_cancellable(service)
            if not reason and service.status != S.DRAFT:
                raise DomainError("Bekor qilish sababini kiriting.")
        old = service.status
        service.status, service.cancel_reason = target, reason
        service.save(update_fields=["status", "cancel_reason", "updated_at"])
        AuditService.record(
            actor,
            f"service.{target.lower()}",
            service,
            old={"status": old},
            new={"status": target} | ({"reason": reason} if reason else {}),
        )
        if target == S.CONFIRMED:
            NotificationService.service_created(service)
        elif target == S.CANCELLED and old != S.DRAFT:
            NotificationService.service_cancelled(service)

    @staticmethod
    def _check_cancellable(service: Service) -> None:
        if TransactionService.net_income(service) != ZERO:
            raise ConflictError("Avval mijozga tushumni qaytaring, keyin xizmatni bekor qiling.")
        if service.expenses.filter(status=ExpenseStatus.PENDING).exists():
            raise ConflictError("Avval barcha xarajatlarni tasdiqlang yoki rad eting.", "pending_expenses")
        if any(payable.paid_amount for payable in service.payables.all()):
            raise ConflictError("Avval bu xizmat bo'yicha qilingan to'lovlarni bekor qiling.")

    @staticmethod
    @transaction.atomic
    def attach(actor: Actor, service_id: int, upload: UploadedFile) -> ServiceAttachment:
        actor.require_admin()
        service = lock_service(service_id)
        if service.attachments.count() >= MAX_ATTACHMENTS:
            raise ConflictError(f"Bitta xizmatga ko'pi bilan {MAX_ATTACHMENTS} ta fayl biriktiriladi.")
        original = upload.name[-200:]
        upload.name = store_name("", validate_upload(upload)).lstrip("/")
        attachment = ServiceAttachment.objects.create(
            service=service, file=upload, name=original, size=upload.size, uploaded_by=actor.user
        )
        AuditService.record(actor, "service.file_added", service, new={"file": original})
        return attachment

    @staticmethod
    @transaction.atomic
    def detach(actor: Actor, attachment: ServiceAttachment) -> None:
        actor.require_admin()
        AuditService.record(actor, "service.file_removed", attachment.service, old={"file": attachment.name})
        stored = attachment.file
        attachment.delete()
        transaction.on_commit(lambda: stored.delete(save=False))

    @staticmethod
    def _complete_split(service: Service) -> None:
        """The producer always receives the rest of 100%; without a producer the artist receives all of it."""
        validate_percentage(service.admin_percentage, "Administrator komissiyasi")
        if service.producer_id is None:
            service.artist_percentage = HUNDRED
        validate_percentage(service.artist_percentage, "San'atkor ulushi")
        service.producer_percentage = HUNDRED - service.artist_percentage
        validate_split(service.artist_percentage, service.producer_percentage)

    @staticmethod
    def _audited(service: Service) -> dict[str, Any]:
        names = (
            "title",
            "service_type",
            "artist_id",
            "producer_id",
            "client_name",
            "client_phone",
            "address",
            "event_date",
            "event_time",
            "agreed_amount",
            "admin_percentage",
            "artist_percentage",
            "producer_percentage",
            "notes",
        )
        return {name: getattr(service, name) for name in names}
