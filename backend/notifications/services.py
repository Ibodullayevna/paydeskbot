from __future__ import annotations

from collections.abc import Iterable
from datetime import date, timedelta
from decimal import Decimal
from functools import partial
from typing import TYPE_CHECKING

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from accounts.models import Role, User
from common.money import ZERO, format_uzs

from . import telegram
from .models import Delivery, Notification, NotificationKind

if TYPE_CHECKING:
    from common.actor import Actor
    from expenses.models import Expense
    from services.models import Service
    from settlements.models import Settlement
    from transactions.models import Payable

MONTHS = (
    "yanvar",
    "fevral",
    "mart",
    "aprel",
    "may",
    "iyun",
    "iyul",
    "avgust",
    "sentabr",
    "oktabr",
    "noyabr",
    "dekabr",
)
MAX_ATTEMPTS = 8
Kind = NotificationKind


def format_day(day: date) -> str:
    text = f"{day.day}-{MONTHS[day.month - 1]}"
    return text if day.year == timezone.localdate().year else f"{text} {day.year}"


class NotificationService:
    """Writes notifications in the caller's transaction and hands them to Celery after commit."""

    @staticmethod
    def send(
        recipients: Iterable[User | None],
        kind: str,
        text: str,
        *,
        service: Service | None = None,
        expense: Expense | None = None,
    ) -> None:
        for user in {u.pk: u for u in recipients if u is not None and u.is_active}.values():
            reachable = user.telegram_id and user.telegram_notifications and not user.bot_blocked
            notification = Notification.objects.create(
                recipient=user,
                kind=kind,
                text=text,
                service=service,
                expense=expense,
                delivery=Delivery.PENDING if reachable else Delivery.SKIPPED,
                next_attempt_at=timezone.now() if reachable else None,
            )
            if reachable:
                transaction.on_commit(partial(NotificationService._enqueue, notification.pk), robust=True)

    @staticmethod
    def _enqueue(notification_id: int) -> None:
        from .tasks import deliver

        deliver.delay(notification_id)

    # --- Events -----------------------------------------------------------------------------------

    @staticmethod
    def service_created(service: Service) -> None:
        text = (
            f"Yangi xizmat qo'shildi: {service.title}. Sana: {format_day(service.event_date)}. "
            f"Summa: {format_uzs(service.agreed_amount)}."
        )
        NotificationService.send(_people(service), Kind.SERVICE_CREATED, text, service=service)

    @staticmethod
    def service_cancelled(service: Service) -> None:
        text = f"Xizmat bekor qilindi: {service.title}, {format_day(service.event_date)}."
        NotificationService.send(_people(service), Kind.SERVICE_CANCELLED, text, service=service)

    @staticmethod
    def income_recorded(service: Service, amount: Decimal, actor: Actor) -> None:
        text = f"Tushum qayd etildi: {format_uzs(amount)}. Xizmat: {service.title}."
        NotificationService.send(
            [*_people(service), *_admins(actor.user)], Kind.INCOME_RECORDED, text, service=service
        )

    @staticmethod
    def expense_submitted(expense: Expense) -> None:
        text = (
            f"Yangi xarajat kiritildi: {expense.title} — {format_uzs(expense.amount)}. "
            f"Xizmat: {expense.service.title}. Tasdiqlanishi kutilmoqda."
        )
        NotificationService.send(
            _admins(expense.submitted_by),
            Kind.EXPENSE_SUBMITTED,
            text,
            service=expense.service,
            expense=expense,
        )

    @staticmethod
    def expense_decided(expense: Expense) -> None:
        if expense.submitted_by_id == expense.decided_by_id:
            return
        reason = f" Sabab: {expense.decision_reason}." if expense.decision_reason else ""
        text = (
            f"Xarajat {expense.get_status_display().lower()}: {expense.title} — "
            f"{format_uzs(expense.amount)}.{reason}"
        )
        NotificationService.send(
            [expense.submitted_by], Kind.EXPENSE_DECIDED, text, service=expense.service, expense=expense
        )

    @staticmethod
    def settlement_approved(service: Service, settlement: Settlement) -> None:
        shares = [(service.artist.user, settlement.artist_share)]
        if service.producer:
            shares.append((service.producer.user, settlement.producer_share))
        for user, share in shares:
            if settlement.distributed:
                text = f"Hisob-kitob yakunlandi: {service.title}. Sizning ulushingiz: {format_uzs(share)}."
            else:
                text = (
                    f"Hisob-kitob yakunlandi: {service.title}. Sof foyda bo'lmagani uchun taqsimot qilinmadi."
                )
            NotificationService.send([user], Kind.SETTLEMENT_APPROVED, text, service=service)

    @staticmethod
    def settlement_reversed(service: Service) -> None:
        text = f"{service.title} bo'yicha hisob-kitob storno qilindi va qayta ko'rib chiqiladi."
        NotificationService.send(_people(service), Kind.SETTLEMENT_REVERSED, text, service=service)

    @staticmethod
    def share_adjusted(payable: Payable, delta: Decimal) -> None:
        direction = "oshirildi" if delta > ZERO else "kamaytirildi"
        text = (
            f"{payable.service.title} bo'yicha ulushingiz {format_uzs(abs(delta))} ga {direction}. "
            f"Yangi ulush: {format_uzs(payable.amount)}."
        )
        NotificationService.send([_beneficiary(payable)], Kind.SHARE_ADJUSTED, text, service=payable.service)

    @staticmethod
    def payment_recorded(payable: Payable, amount: Decimal) -> None:
        text = (
            f"Hisobingizga {format_uzs(amount)} to'lov qayd etildi. Xizmat: {payable.service.title}. "
            f"Qoldiq: {format_uzs(max(payable.remaining, ZERO))}."
        )
        NotificationService.send(
            [_beneficiary(payable)], Kind.PAYMENT_RECORDED, text, service=payable.service
        )

    @staticmethod
    def payment_cancelled(payable: Payable, amount: Decimal) -> None:
        text = (
            f"{format_uzs(amount)} to'lov yozuvi bekor qilindi. Xizmat: {payable.service.title}. "
            f"Qoldiq: {format_uzs(max(payable.remaining, ZERO))}."
        )
        NotificationService.send(
            [_beneficiary(payable)], Kind.PAYMENT_CANCELLED, text, service=payable.service
        )

    # --- Delivery ---------------------------------------------------------------------------------

    @staticmethod
    @transaction.atomic
    def deliver(notification_id: int) -> int | None:
        """Send one notification. Returns the number of seconds to wait if it has to be tried again."""
        notification = (
            Notification.objects.select_for_update(skip_locked=True, of=("self",))
            .select_related("recipient", "expense")
            .filter(pk=notification_id, delivery=Delivery.PENDING)
            .first()
        )
        if notification is None:
            return None
        user = notification.recipient
        if not user.is_active or not user.telegram_id or user.bot_blocked:
            notification.delivery = Delivery.SKIPPED
            notification.save(update_fields=["delivery"])
            return None
        notification.attempts += 1
        delay = None
        try:
            payload = {"chat_id": user.telegram_id, "text": notification.text}
            if markup := _reply_markup(notification):
                payload["reply_markup"] = markup
            telegram.call("sendMessage", payload)
            notification.delivery, notification.error = Delivery.SENT, ""
        except telegram.TelegramError as exc:
            notification.error = str(exc)[:300]
            if exc.blocked:
                User.objects.filter(pk=user.pk).update(bot_blocked=True)
            if exc.retry_after is None or notification.attempts >= MAX_ATTEMPTS:
                notification.delivery = Delivery.FAILED
            else:
                delay = max(exc.retry_after, min(2**notification.attempts, 600))
                notification.next_attempt_at = timezone.now() + timedelta(seconds=delay)
        notification.save()
        return delay


def _people(service: Service) -> list[User]:
    return [service.artist.user] + ([service.producer.user] if service.producer else [])


def _admins(exclude: User | None) -> Iterable[User]:
    return User.objects.filter(role=Role.ADMIN, is_active=True).exclude(pk=exclude.pk if exclude else None)


def _beneficiary(payable: Payable) -> User:
    return payable.artist.user if payable.party == "ARTIST" else payable.producer.user


def _reply_markup(notification: Notification) -> dict | None:
    rows = []
    expense = notification.expense
    if notification.kind == Kind.EXPENSE_SUBMITTED and expense and expense.status == "PENDING":
        rows.append(
            [
                {"text": "✅ Tasdiqlash", "callback_data": f"exp:ok:{expense.pk}"},
                {"text": "❌ Rad etish", "callback_data": f"exp:no:{expense.pk}"},
            ]
        )
    if notification.service_id and settings.WEBAPP_URL.startswith("https://"):
        rows.append(
            [
                {
                    "text": "Batafsil",
                    "web_app": {"url": f"{settings.WEBAPP_URL}/services/{notification.service_id}"},
                }
            ]
        )
    return {"inline_keyboard": rows} if rows else None
