"""Sends reports to groups, artists and the producer, remembering every failure until it is resolved."""

from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta
from functools import partial

from django.db import transaction
from django.utils import timezone

from artists.models import Artist
from audit.services import AuditService
from books.models import Day, DayReport, ReportDelivery, SendStatus, Target
from common.actor import Actor
from common.errors import ConflictError, DomainError, NotFoundError
from groups.models import TelegramGroup
from notifications import telegram
from notifications.services import NotificationService
from producers.models import Producer

from . import text
from .services import ReportFilter, ReportService, count_orders, total

MAX_ATTEMPTS = 8


def queue_day_reports(day: Day) -> None:
    """Each artist's report goes to their own group and private chat; the producer gets all of them."""
    reports = list(
        DayReport.objects.filter(day=day, version=day.version)
        .select_related("artist__user", "producer__user")
        .order_by("artist__user__full_name")
    )
    by_producer: dict[Producer, list[DayReport]] = defaultdict(list)
    for item in reports:
        body = _day_text(day, item)
        _queue(day, item.artist, Target.GROUP, body)
        if item.artist.user.telegram_id:
            _queue(day, item.artist, Target.ARTIST, body)
        if item.producer:
            by_producer[item.producer].append(item)
    for producer, items in by_producer.items():
        for item in items:
            _queue(day, item.artist, Target.PRODUCER, _day_text(day, item), producer)
        ids = [item.artist_id for item in items]
        combined = text.report(
            "Umumiy kunlik hisobot",
            day.date,
            day.date,
            total([_decimals(item.data) for item in items]),
            orders=count_orders(ids, day.date, day.date),
            version=day.version,
        )
        names = ", ".join(item.artist.user.full_name for item in items)
        _queue(day, None, Target.PRODUCER, f"{combined}\n\nXonandalar: {names}", producer)


def send_period_report(actor: Actor, artist: Artist, start: date, end: date, targets: list[str]) -> int:
    """Send any period on request from the web platform."""
    actor.require_admin()
    report = ReportService.build(actor.user, ReportFilter(start, end, "year", artist.pk))
    currencies = report["artists"][0]["currencies"] if report["artists"] else {}
    body = text.report(artist.user.full_name, start, end, currencies, orders=report["orders"])
    if Target.PRODUCER in targets and artist.producer is None:
        raise ConflictError("Xonandaga produser biriktirilmagan.")
    for target in targets:
        _queue(None, artist, target, body, artist.producer)
    AuditService.record(actor, "report.sent", artist, new={"from": start, "to": end, "targets": targets})
    return len(targets)


def _day_text(day: Day, item: DayReport) -> str:
    orders = count_orders([item.artist_id], day.date, day.date)
    return text.report(
        item.artist.user.full_name, day.date, day.date, item.data, orders=orders, version=day.version
    )


def _decimals(data: dict) -> dict:
    from decimal import Decimal

    return {
        currency: {name: value if name == "orders" else Decimal(value) for name, value in figures.items()}
        for currency, figures in data.items()
    }


def _address(target: str, artist: Artist | None, producer: Producer | None) -> tuple[str, int | None]:
    if target == Target.GROUP:
        group = TelegramGroup.objects.filter(artist=artist, is_member=True).first()
        return (group.title, group.chat_id) if group else (f"{artist} guruhi", None)
    user = artist.user if target == Target.ARTIST else producer.user
    return user.full_name, user.telegram_id


def _queue(
    day: Day | None, artist: Artist | None, target: str, body: str, producer: Producer | None = None
) -> None:
    name, chat_id = _address(target, artist, producer)
    for part in text.split(body):
        delivery = ReportDelivery.objects.create(
            day=day,
            version=day.version if day else None,
            artist=artist,
            producer=producer,
            target=target,
            name=name,
            chat_id=chat_id,
            text=part,
            status=SendStatus.PENDING if chat_id else SendStatus.FAILED,
            next_attempt_at=timezone.now() if chat_id else None,
            error="" if chat_id else "Telegram ulanmagan",
        )
        if chat_id:
            transaction.on_commit(partial(_enqueue, delivery.pk), robust=True)


def _enqueue(delivery_id: int) -> None:
    from .tasks import send_report

    send_report.delay(delivery_id)


@transaction.atomic
def deliver(delivery_id: int) -> int | None:
    """Make one attempt. Returns the number of seconds to wait if it should be repeated."""
    delivery = (
        ReportDelivery.objects.select_for_update(skip_locked=True)
        .filter(pk=delivery_id, status=SendStatus.PENDING)
        .first()
    )
    if delivery is None:
        return None
    delivery.attempts += 1
    delay = None
    try:
        telegram.call("sendMessage", {"chat_id": delivery.chat_id, "text": delivery.text})
        delivery.status, delivery.error, delivery.sent_at = SendStatus.SENT, "", timezone.now()
        delivery.next_attempt_at = None
    except telegram.TelegramError as exc:
        delivery.error = str(exc)[:300]
        if exc.retry_after is None or delivery.attempts >= MAX_ATTEMPTS:
            delivery.status, delivery.next_attempt_at = SendStatus.FAILED, None
            NotificationService.report_failed(delivery.name, delivery.error)
        else:
            delay = max(exc.retry_after, min(2**delivery.attempts, 600))
            delivery.next_attempt_at = timezone.now() + timedelta(seconds=delay)
    delivery.save()
    return delay


@transaction.atomic
def retry(actor: Actor, delivery_id: int) -> ReportDelivery:
    """Send a failed report again, to the address that is valid now."""
    actor.require_admin()
    delivery = ReportDelivery.objects.select_for_update().filter(pk=delivery_id).first()
    if delivery is None:
        raise NotFoundError("Yuborish yozuvi topilmadi.")
    if delivery.status != SendStatus.FAILED:
        raise ConflictError("Bu hisobot allaqachon yuborilgan yoki navbatda.")
    if delivery.is_outdated:
        raise ConflictError("Bu hisobotning yangi versiyasi bor, eskisi yuborilmaydi.")
    delivery.name, delivery.chat_id = _address(delivery.target, delivery.artist, delivery.producer)
    if not delivery.chat_id:
        raise DomainError("Avval guruhni yoki Telegram akkauntini ulang.", "no_chat")
    delivery.status, delivery.attempts, delivery.error = SendStatus.PENDING, 0, ""
    delivery.next_attempt_at = timezone.now()
    delivery.save()
    transaction.on_commit(partial(_enqueue, delivery.pk), robust=True)
    return delivery
