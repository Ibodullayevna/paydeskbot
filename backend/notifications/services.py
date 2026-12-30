from __future__ import annotations

from collections.abc import Iterable
from datetime import timedelta
from functools import partial
from typing import TYPE_CHECKING

from django.db import transaction
from django.utils import timezone

from accounts.models import Role, User
from books.models import Party
from common.money import format_money

from . import telegram
from .models import Delivery, Notification, NotificationKind

if TYPE_CHECKING:
    from books.models import Withdrawal

MAX_ATTEMPTS = 8
Kind = NotificationKind


class NotificationService:
    """Writes notifications in the caller's transaction and hands them to Celery after commit."""

    @staticmethod
    def send(
        recipients: Iterable[User | None],
        kind: str,
        text: str,
    ) -> None:
        for user in {u.pk: u for u in recipients if u is not None and u.is_active}.values():
            reachable = user.telegram_id and user.telegram_notifications and not user.bot_blocked
            notification = Notification.objects.create(
                recipient=user,
                kind=kind,
                text=text,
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
    def withdrawal(withdrawal: Withdrawal, *, cancelled: bool) -> None:
        """Tell the owner of a balance about every movement on it. Admin fees have no single owner."""
        account = withdrawal.account
        owner = {
            Party.ARTIST: account.artist.user,
            Party.PRODUCER: account.artist.producer.user if account.artist.producer else None,
        }.get(account.party)
        amount = format_money(withdrawal.amount, account.currency)
        text = f"{amount} pul olish {'bekor qilindi' if cancelled else 'qayd etildi'}. Xonanda: {account.artist}."
        if withdrawal.note:
            text += f" Izoh: {withdrawal.note}"
        NotificationService.send([owner], Kind.WITHDRAWAL, text)

    @staticmethod
    def group_added(title: str) -> None:
        NotificationService.send(
            _superadmins(),
            Kind.GROUP_ADDED,
            f"Bot “{title}” guruhiga qo'shildi. Platformada guruhni xonandaga biriktiring.",
        )

    @staticmethod
    def message_failed(artist: str, problem: str) -> None:
        NotificationService.send(
            _superadmins(), Kind.MESSAGE_FAILED, f"{artist} guruhidagi hisob-kitob saqlanmadi: {problem}"
        )

    @staticmethod
    def report_failed(name: str, error: str) -> None:
        NotificationService.send(
            _superadmins(),
            Kind.REPORT_FAILED,
            f"Hisobot yuborilmadi: {name}. Sabab: {error}. Platformada qayta yuborish mumkin.",
        )

    # --- Delivery ---------------------------------------------------------------------------------

    @staticmethod
    @transaction.atomic
    def deliver(notification_id: int) -> int | None:
        """Send one notification. Returns the number of seconds to wait if it has to be tried again."""
        notification = (
            Notification.objects.select_for_update(skip_locked=True, of=("self",))
            .select_related("recipient")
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


def _superadmins() -> Iterable[User]:
    return User.objects.filter(role=Role.ADMIN, is_active=True)
