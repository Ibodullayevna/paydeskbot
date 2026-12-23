from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any

from django.core import signing
from django.db.models import Count, F, Sum
from django.utils import timezone

from accounts.models import User
from audit.services import AuditService
from common.actor import Actor
from common.errors import DomainError, ForbiddenError, NotFoundError
from common.scope import payables_for, services_for, transactions_for
from finance import selectors
from finance.selectors import EXPENSES, with_money
from notifications import telegram
from services.models import ServiceStatus
from transactions.models import TransactionType

from . import excel, pdf

MAX_BUCKETS = 400
DAYS_PER_BUCKET = {"day": 1, "week": 7, "month": 28, "year": 365}
SIGNING_SALT = "paydeskbot.report"
CONTENT_TYPES = {
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "pdf": "application/pdf",
}


@dataclass(frozen=True, slots=True)
class ReportFilter:
    date_from: date
    date_to: date
    period: str = "month"
    artist: int | None = None
    producer: int | None = None

    def __post_init__(self) -> None:
        if self.date_from > self.date_to:
            raise DomainError("Boshlanish sanasi tugash sanasidan keyin bo'lmasligi kerak.", "invalid_range")
        if (self.date_to - self.date_from).days / DAYS_PER_BUCKET[self.period] > MAX_BUCKETS:
            raise DomainError("Bu oraliq uchun kattaroq davr tanlang.", "range_too_long")

    @property
    def parties(self) -> dict[str, int]:
        pairs = {"artist_id": self.artist, "producer_id": self.producer}
        return {key: value for key, value in pairs.items() if value is not None}


class ReportService:
    @staticmethod
    def build(user: User, filters: ReportFilter) -> dict[str, Any]:
        dates = (filters.date_from, filters.date_to)
        entries = transactions_for(user).filter(occurred_on__range=dates, **filters.parties)
        payables = payables_for(user).filter(**filters.parties)
        services = services_for(user).filter(event_date__range=dates, **filters.parties)
        totals = selectors.totals(entries)
        if not user.is_admin:
            totals.pop("commission")
        report: dict[str, Any] = {
            "date_from": filters.date_from,
            "date_to": filters.date_to,
            "period": filters.period,
            "totals": totals,
            "series": selectors.series(entries, *dates, filters.period),
            "by_category": list(
                entries.filter(type=TransactionType.EXPENSE)
                .order_by()
                .values(category=F("expense__category"))
                .annotate(expenses=EXPENSES)
                .exclude(expenses=0)
                .order_by("-expenses")
            ),
            "by_type": selectors.by_service_type(entries),
            "by_artist": selectors.by_artist(entries),
            "debts": selectors.debts(payables),
            "unpaid": [
                {
                    "service_id": p.service_id,
                    "service": p.service.title,
                    "party": p.party,
                    "name": (p.artist if p.party == "ARTIST" else p.producer).user.full_name,
                    "amount": p.amount,
                    "paid": p.paid_amount,
                    "remaining": p.remaining,
                }
                for p in payables.filter(amount__gt=F("paid_amount")).order_by("service__event_date", "id")
            ],
            "services": {
                "by_status": list(
                    services.order_by()
                    .values("status")
                    .annotate(count=Count("id"), agreed=Sum("agreed_amount"))
                    .order_by("status")
                ),
                "count": services.count(),
            },
        }
        if user.is_admin:
            report["by_producer"] = selectors.by_producer(entries)
            owing = with_money(services.exclude(status__in=[ServiceStatus.DRAFT, ServiceStatus.CANCELLED]))
            report["client_debts"] = [
                {
                    "service_id": s.pk,
                    "service": s.title,
                    "client": s.client_name,
                    "agreed": s.agreed_amount,
                    "received": s.received,
                    "remaining": s.agreed_amount - s.received,
                }
                for s in owing.filter(received__lt=F("agreed_amount")).order_by("event_date")
            ]
        return report

    @staticmethod
    def render(user: User, filters: ReportFilter, file_format: str) -> tuple[str, bytes]:
        if not user.can_export_reports and not user.is_admin:
            raise ForbiddenError("Sizga hisobotni yuklab olish ruxsati berilmagan.")
        report = ReportService.build(user, filters)
        content = excel.render(report) if file_format == "xlsx" else pdf.render(report)
        return f"paydesk-{filters.date_from}-{filters.date_to}.{file_format}", content

    @staticmethod
    def make_link(actor: Actor, filters: ReportFilter, file_format: str) -> str:
        """A short-lived signed token: Telegram and browsers cannot add our auth header to a download."""
        if not actor.user.can_export_reports and not actor.user.is_admin:
            raise ForbiddenError("Sizga hisobotni yuklab olish ruxsati berilmagan.")
        AuditService.record(
            actor,
            "report.exported",
            actor.user,
            new={
                "format": file_format,
                "date_from": filters.date_from,
                "date_to": filters.date_to,
                **filters.parties,
            },
        )
        return signing.dumps(
            [
                actor.user.pk,
                file_format,
                str(filters.date_from),
                str(filters.date_to),
                filters.period,
                filters.artist,
                filters.producer,
            ],
            salt=SIGNING_SALT,
        )

    @staticmethod
    def open_link(token: str, max_age: int) -> tuple[str, bytes, str]:
        try:
            user_id, file_format, start, end, period, artist, producer = signing.loads(
                token, salt=SIGNING_SALT, max_age=max_age
            )
        except signing.BadSignature as exc:
            raise NotFoundError("Havola eskirgan. Hisobotni qaytadan yuklang.") from exc
        user = User.objects.filter(pk=user_id, is_active=True).first()
        if user is None:
            raise NotFoundError("Havola eskirgan.")
        filters = ReportFilter(date.fromisoformat(start), date.fromisoformat(end), period, artist, producer)
        name, content = ReportService.render(user, filters, file_format)
        return name, content, CONTENT_TYPES[file_format]

    @staticmethod
    def send_to_telegram(actor: Actor, filters: ReportFilter, file_format: str) -> None:
        user = actor.user
        if not user.telegram_id:
            raise DomainError("Telegram akkaunt biriktirilmagan.")
        name, content = ReportService.render(user, filters, file_format)
        try:
            telegram.call(
                "sendDocument",
                {"chat_id": user.telegram_id, "caption": f"Hisobot: {period_label(filters)}"},
                files={"document": (name, content, CONTENT_TYPES[file_format])},
            )
        except telegram.TelegramError as exc:
            raise DomainError(
                "Telegramga yuborib bo'lmadi. Botni ochib, /start bosing.", "telegram_failed"
            ) from exc
        AuditService.record(
            actor,
            "report.sent",
            user,
            new={
                "format": file_format,
                "date_from": filters.date_from,
                "date_to": filters.date_to,
                **filters.parties,
            },
        )


def period_label(filters: ReportFilter) -> str:
    return f"{filters.date_from:%d.%m.%Y} - {filters.date_to:%d.%m.%Y}"


def default_filter() -> ReportFilter:
    today = timezone.localdate()
    return ReportFilter(today.replace(day=1), today, "day")
