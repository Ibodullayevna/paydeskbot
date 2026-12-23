from __future__ import annotations

from typing import Any

from django.core.files.uploadedfile import UploadedFile
from django.db import transaction
from django.utils import timezone

from audit.services import AuditService
from common.actor import Actor
from common.errors import ConflictError, ForbiddenError, NotFoundError
from common.files import store_name, validate_upload
from notifications.services import NotificationService
from services.models import Service, ServiceStatus
from transactions.models import TransactionType
from transactions.services import TransactionService, lock_service, require_not_future, require_positive

from .models import Expense, ExpenseStatus

OPEN_FOR_EXPENSES = (ServiceStatus.CONFIRMED, ServiceStatus.IN_PROGRESS, ServiceStatus.COMPLETED)


class ExpenseService:
    EDITABLE = ("title", "category", "amount", "spent_on", "note")

    @staticmethod
    @transaction.atomic
    def submit(
        actor: Actor,
        service_id: int,
        *,
        receipt: UploadedFile | None = None,
        approve: bool = False,
        **fields: Any,
    ) -> Expense:
        """Admins and assigned producers propose expenses; only an admin may approve in the same step."""
        service = lock_service(service_id)
        ExpenseService._require_submitter(actor, service)
        ExpenseService._require_open(service)
        require_positive(fields["amount"])
        require_not_future(fields["spent_on"])
        expense = Expense(service=service, submitted_by=actor.user, **fields)
        if receipt is not None:
            receipt.name = store_name("", validate_upload(receipt)).lstrip("/")
            expense.receipt = receipt
        expense.save()
        AuditService.record(
            actor,
            "expense.created",
            expense,
            new={key: fields[key] for key in ("title", "category", "amount", "spent_on")},
        )
        if approve:
            return ExpenseService.approve(actor, expense.pk)
        NotificationService.expense_submitted(expense)
        return expense

    @staticmethod
    @transaction.atomic
    def update(actor: Actor, expense_id: int, changes: dict[str, Any]) -> Expense:
        expense = ExpenseService._lock(expense_id, ExpenseStatus.PENDING)
        if not actor.user.is_admin and expense.submitted_by_id != actor.user.pk:
            raise ForbiddenError("Faqat o'zingiz kiritgan xarajatni tahrirlashingiz mumkin.")
        ExpenseService._require_submitter(actor, expense.service)
        changes = {key: value for key, value in changes.items() if key in ExpenseService.EDITABLE}
        if "amount" in changes:
            require_positive(changes["amount"])
        if "spent_on" in changes:
            require_not_future(changes["spent_on"])
        old = {key: getattr(expense, key) for key in changes}
        for key, value in changes.items():
            setattr(expense, key, value)
        expense.save()
        AuditService.record_change(actor, "expense.updated", expense, old, changes)
        return expense

    @staticmethod
    @transaction.atomic
    def approve(actor: Actor, expense_id: int) -> Expense:
        actor.require_admin()
        expense = ExpenseService._lock(expense_id, ExpenseStatus.PENDING)
        ExpenseService._decide(actor, expense, ExpenseStatus.APPROVED, "")
        TransactionService.post(
            actor,
            expense.service,
            TransactionType.EXPENSE,
            expense.amount,
            expense=expense,
            occurred_on=expense.spent_on,
            note=expense.title,
        )
        NotificationService.expense_decided(expense)
        return expense

    @staticmethod
    @transaction.atomic
    def reject(actor: Actor, expense_id: int, reason: str) -> Expense:
        actor.require_admin()
        expense = ExpenseService._lock(expense_id, ExpenseStatus.PENDING)
        ExpenseService._decide(actor, expense, ExpenseStatus.REJECTED, reason)
        NotificationService.expense_decided(expense)
        return expense

    @staticmethod
    @transaction.atomic
    def void(actor: Actor, expense_id: int, reason: str) -> Expense:
        """Take an approved expense back out of the calculation with a reversing ledger entry."""
        actor.require_admin()
        expense = ExpenseService._lock(expense_id, ExpenseStatus.APPROVED)
        ExpenseService._decide(actor, expense, ExpenseStatus.VOIDED, reason)
        TransactionService.reverse(actor, expense.transactions.get(reverses=None), reason)
        NotificationService.expense_decided(expense)
        return expense

    @staticmethod
    def _decide(actor: Actor, expense: Expense, status: str, reason: str) -> None:
        old = expense.status
        expense.status = status
        expense.decided_by = actor.user
        expense.decided_at = timezone.now()
        expense.decision_reason = reason
        expense.save()
        AuditService.record(
            actor,
            f"expense.{status.lower()}",
            expense,
            old={"status": old},
            new={"status": status, "amount": expense.amount, "reason": reason},
        )

    @staticmethod
    def _lock(expense_id: int, required: str) -> Expense:
        service_id = Expense.objects.filter(pk=expense_id).values_list("service_id", flat=True).first()
        if service_id is None:
            raise NotFoundError("Xarajat topilmadi.")
        service = lock_service(service_id)
        ExpenseService._require_open(service)
        expense = Expense.objects.select_for_update().get(pk=expense_id)
        expense.service = service
        if expense.status != required:
            raise ConflictError(
                f'Xarajat holati: "{expense.get_status_display()}". Amalni bajarib bo\'lmaydi.'
            )
        return expense

    @staticmethod
    def _require_open(service: Service) -> None:
        if service.status not in OPEN_FOR_EXPENSES:
            raise ConflictError(
                f"\"{service.get_status_display()}\" holatidagi xizmat xarajatlarini o'zgartirib bo'lmaydi."
            )

    @staticmethod
    def _require_submitter(actor: Actor, service: Service) -> None:
        user = actor.user
        if user.is_admin:
            return
        if user.is_producer and service.producer_id and service.producer.user_id == user.pk:
            if user.can_submit_expenses:
                return
            raise ForbiddenError("Sizga xarajat kiritish ruxsati berilmagan.")
        raise NotFoundError("Xizmat topilmadi.")
