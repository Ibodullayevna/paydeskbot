"""Reports for any period, built from the books. One row is one artist in one currency."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from django.core import signing
from django.db.models import Count, Max, Min, Q, Sum
from django.db.models.functions import TruncDay, TruncMonth, TruncWeek, TruncYear

from accounts.models import User
from artists.models import Artist
from audit.services import AuditService
from books.calc import LineKind
from books.models import CashReceipt, Cost, Day, Entry, EntryKind, Order, OrderLine, Party
from common.actor import Actor
from common.errors import DomainError, ForbiddenError, NotFoundError
from common.money import ZERO, Currency
from common.scope import artists_for

SIGNING_SALT = "paydeskbot.report"
CONTENT_TYPES = {
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "pdf": "application/pdf",
}
MAX_BUCKETS = 400
BUCKETS = {"day": (TruncDay, 1), "week": (TruncWeek, 7), "month": (TruncMonth, 28), "year": (TruncYear, 365)}

FIELDS = (
    "income",
    "musicians",
    "car",
    "other",
    "spent",
    "net",
    "admin_fee",
    "pool",
    "costs",
    "artist_share",
    "producer_share",
    "artist_withdrawn",
    "producer_withdrawn",
    "admin_withdrawn",
    "artist_corrected",
    "producer_corrected",
    "admin_corrected",
    "artist_opening",
    "producer_opening",
    "admin_opening",
    "artist_balance",
    "producer_balance",
    "admin_balance",
    "received",
    "shortage",
    "surplus",
)
Rows = dict[int, dict[str, dict[str, Any]]]  # artist id -> currency -> figures


def build_rows(artists: list[int], start: date, end: date) -> Rows:
    """Figures of the period, with balances before it and at its end.

    Shares and balances come from the ledger, so a report always agrees with the balances people see.
    """
    rows: Rows = defaultdict(lambda: defaultdict(lambda: {"orders": 0, **dict.fromkeys(FIELDS, ZERO)}))
    period = Q(day__date__range=(start, end))
    active = Q(artist_id__in=artists, voided_at=None)

    lines = OrderLine.objects.filter(
        order__artist_id__in=artists, order__voided_at=None, order__day__date__range=(start, end)
    )
    for row in lines.order_by().values("order__artist_id", "currency", "kind").annotate(total=Sum("amount")):
        rows[row["order__artist_id"]][row["currency"]][LineKind(row["kind"]).value.lower()] = row["total"]
    counted = (
        lines.order_by().values("order__artist_id", "currency").annotate(n=Count("order", distinct=True))
    )
    for row in counted:
        rows[row["order__artist_id"]][row["currency"]]["orders"] = row["n"]
    for row in (
        Cost.objects.filter(active, period)
        .order_by()
        .values("artist_id", "currency")
        .annotate(t=Sum("amount"))
    ):
        rows[row["artist_id"]][row["currency"]]["costs"] = row["t"]
    receipts = CashReceipt.objects.filter(active, period).order_by().values("artist_id", "currency")
    for row in receipts.annotate(
        received=Sum("actual"),
        shortage=Sum("difference", filter=Q(difference__lt=0), default=ZERO),
        surplus=Sum("difference", filter=Q(difference__gt=0), default=ZERO),
    ):
        target = rows[row["artist_id"]][row["currency"]]
        target["received"], target["shortage"], target["surplus"] = (
            row["received"],
            -row["shortage"],
            row["surplus"],
        )

    entries = Entry.objects.filter(artist_id__in=artists, account__isnull=False, day_id__lte=end)
    names = {EntryKind.SHARE: "share", EntryKind.WITHDRAWAL: "withdrawn", EntryKind.CORRECTION: "corrected"}
    for row in (
        entries.order_by()
        .values("artist_id", "currency", "account__party", "kind")
        .annotate(
            before=Sum("amount", filter=Q(day_id__lt=start), default=ZERO),
            within=Sum("amount", filter=Q(day_id__gte=start), default=ZERO),
        )
    ):
        target = rows[row["artist_id"]][row["currency"]]
        party = row["account__party"].lower()
        name = (
            "admin_fee"
            if (party, row["kind"]) == ("admin", EntryKind.SHARE)
            else f"{party}_{names[row['kind']]}"
        )
        target[name] += -row["within"] if row["kind"] == EntryKind.WITHDRAWAL else row["within"]
        target[f"{party}_opening"] += row["before"]
        target[f"{party}_balance"] += row["before"] + row["within"]
    for currencies in rows.values():
        for figures in currencies.values():
            figures["spent"] = figures["musicians"] + figures["car"] + figures["other"]
            figures["net"] = figures["income"] - figures["spent"]
            figures["pool"] = figures["net"] - figures["admin_fee"]
    return {artist: _ordered(currencies) for artist, currencies in rows.items()}


def _ordered(currencies: dict[str, Any]) -> dict[str, Any]:
    """So'm first, everywhere."""
    return dict(sorted(currencies.items(), key=lambda item: item[0] != Currency.UZS))


def build_row(artist: Artist, start: date, end: date) -> dict[str, dict[str, Any]]:
    return build_rows([artist.pk], start, end).get(artist.pk, {})


def total(rows: list[dict[str, dict[str, Any]]]) -> dict[str, dict[str, Any]]:
    """Sum of several artists. Currencies stay apart."""
    result: dict[str, dict[str, Any]] = {}
    for currencies in rows:
        for currency, figures in currencies.items():
            target = result.setdefault(currency, {"orders": 0, **dict.fromkeys(FIELDS, ZERO)})
            for name, value in figures.items():
                target[name] += value
    return _ordered(result)


def visible_figures(user: User, currencies: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Admins see weddings, their fee and the cash they hand over, but not the shares and balances."""
    if not user.is_manager:
        return currencies
    hidden = {"pool", "costs"} | {name for name in FIELDS if name.startswith(("artist_", "producer_"))}
    return {
        currency: {name: value for name, value in figures.items() if name not in hidden}
        for currency, figures in currencies.items()
    }


def count_orders(artists: list[int], start: date, end: date) -> int:
    """A wedding paid in two currencies is one wedding."""
    return Order.objects.filter(artist_id__in=artists, voided_at=None, day__date__range=(start, end)).count()


def active_artists(day: date) -> list[Artist]:
    """Artists with any operation on this day."""
    condition = Q(pk__in=Entry.objects.filter(day_id=day).values("artist_id"))
    condition |= Q(pk__in=Order.objects.filter(day_id=day, voided_at=None).values("artist_id"))
    condition |= Q(pk__in=CashReceipt.objects.filter(day_id=day, voided_at=None).values("artist_id"))
    return list(Artist.objects.filter(condition).select_related("user", "producer__user", "group"))


@dataclass(frozen=True, slots=True)
class ReportFilter:
    """Without dates the report covers everything recorded so far."""

    date_from: date | None = None
    date_to: date | None = None
    period: str = "day"
    artist: int | None = None

    def resolve(self) -> ReportFilter:
        start, end = self.date_from, self.date_to
        if start is None or end is None:
            known = Day.objects.aggregate(first=Min("date"), last=Max("date"))
            start = start or known["first"] or end or date.today()
            end = end or max(known["last"] or start, start)
        if start > end:
            raise DomainError("Boshlanish sanasi tugash sanasidan keyin bo'lmasligi kerak.", "invalid_range")
        if (end - start).days / BUCKETS[self.period][1] > MAX_BUCKETS:
            raise DomainError("Bu oraliq uchun kattaroq davr tanlang.", "range_too_long")
        return ReportFilter(start, end, self.period, self.artist)


class ReportService:
    @staticmethod
    def build(user: User, filters: ReportFilter) -> dict[str, Any]:
        filters = filters.resolve()
        visible = artists_for(user)
        if filters.artist is not None:
            visible = visible.filter(pk=filters.artist)
            if not visible.exists():
                raise NotFoundError("Xonanda topilmadi.")
        artists = list(visible)
        ids = [artist.pk for artist in artists]
        rows = build_rows(ids, filters.date_from, filters.date_to)
        shown = [artist for artist in artists if artist.pk in rows]
        return {
            "date_from": filters.date_from,
            "date_to": filters.date_to,
            "period": filters.period,
            "orders": count_orders(ids, filters.date_from, filters.date_to),
            "totals": visible_figures(user, total([rows[artist.pk] for artist in shown])),
            "artists": [
                {
                    "id": artist.pk,
                    "name": artist.user.full_name,
                    "producer": artist.producer.user.full_name if artist.producer else None,
                    "orders": count_orders([artist.pk], filters.date_from, filters.date_to),
                    "currencies": visible_figures(user, rows[artist.pk]),
                }
                for artist in shown
            ],
            "series": ReportService.series(ids, filters),
        }

    @staticmethod
    def series(artists: list[int], filters: ReportFilter) -> dict[str, list[dict[str, Any]]]:
        """Income, wedding costs and net per bucket and currency, with empty buckets filled in."""
        truncate = BUCKETS[filters.period][0]
        found: dict[str, dict[date, dict[str, Decimal]]] = defaultdict(dict)
        lines = OrderLine.objects.filter(
            order__artist_id__in=artists,
            order__voided_at=None,
            order__day__date__range=(filters.date_from, filters.date_to),
        )
        for row in (
            lines.order_by()
            .annotate(bucket=truncate("order__day__date"))
            .values("bucket", "currency")
            .annotate(
                income=Sum("amount", filter=Q(kind=LineKind.INCOME), default=ZERO),
                spent=Sum("amount", filter=~Q(kind=LineKind.INCOME), default=ZERO),
            )
        ):
            found[row["currency"]][row["bucket"]] = {
                "income": row["income"],
                "spent": row["spent"],
                "net": row["income"] - row["spent"],
            }
        buckets = list(_buckets(filters.date_from, filters.date_to, filters.period))
        empty = {"income": ZERO, "spent": ZERO, "net": ZERO}
        return {
            currency: [{"period": bucket, **values.get(bucket, empty)} for bucket in buckets]
            for currency, values in sorted(found.items(), key=lambda item: item[0] != Currency.UZS)
        }

    # --- Files ------------------------------------------------------------------------------------

    @staticmethod
    def require_export(user: User) -> None:
        if not user.is_admin and not user.can_export_reports:
            raise ForbiddenError("Hisobotni yuklab olish ruxsati berilmagan.")

    @staticmethod
    def render(user: User, filters: ReportFilter, file_format: str) -> tuple[str, bytes, str]:
        from . import excel, pdf

        report = ReportService.build(user, filters)
        content = (pdf if file_format == "pdf" else excel).render(report)
        name = f"hisobot-{report['date_from']}-{report['date_to']}.{file_format}"
        return name, content, CONTENT_TYPES[file_format]

    @staticmethod
    def make_link(actor: Actor, filters: ReportFilter, file_format: str) -> tuple[str, str]:
        ReportService.require_export(actor.user)
        filters = filters.resolve()
        if filters.artist and not artists_for(actor.user).filter(pk=filters.artist).exists():
            raise NotFoundError("Xonanda topilmadi.")
        AuditService.record(
            actor,
            "report.exported",
            actor.user,
            new={
                "from": filters.date_from,
                "to": filters.date_to,
                "format": file_format,
            },
        )
        payload = [
            actor.user.pk,
            str(filters.date_from),
            str(filters.date_to),
            filters.period,
            filters.artist,
            file_format,
        ]
        return signing.dumps(
            payload, salt=SIGNING_SALT
        ), f"hisobot-{filters.date_from}-{filters.date_to}.{file_format}"

    @staticmethod
    def open_link(token: str, max_age: int) -> tuple[str, bytes, str]:
        """Access is checked again: rights may have changed after the link was made."""
        try:
            user_id, start, end, period, artist, file_format = signing.loads(
                token, salt=SIGNING_SALT, max_age=max_age
            )
        except signing.BadSignature as exc:
            raise NotFoundError("Havola eskirgan. Hisobotni qayta yuklab oling.") from exc
        user = User.objects.filter(pk=user_id, is_active=True).first()
        if user is None:
            raise NotFoundError("Havola eskirgan.")
        ReportService.require_export(user)
        filters = ReportFilter(date.fromisoformat(start), date.fromisoformat(end), period, artist)
        return ReportService.render(user, filters, file_format)


def _buckets(start: date, end: date, period: str):
    current = {
        "day": start,
        "week": start - timedelta(days=start.weekday()),
        "month": start.replace(day=1),
        "year": start.replace(month=1, day=1),
    }[period]
    while current <= end:
        yield current
        if period == "month":
            current = (current + timedelta(days=32)).replace(day=1)
        elif period == "year":
            current = current.replace(year=current.year + 1)
        else:
            current += timedelta(days=BUCKETS[period][1])


# The lines of a report, in the order people read them. Used by Telegram messages, PDF and Excel.
STATEMENT: list[tuple[str, str]] = [
    ("income", "Jami kirim"),
    ("musicians", "Muzikantlar"),
    ("car", "Mashina"),
    ("other", "Boshqa to'y xarajatlari"),
    ("net", "Sof summa"),
    ("admin_fee", "Admin haqi"),
    ("pool", "Xonanda va produser uchun"),
    ("costs", "Qo'shimcha xarajatlar"),
    ("artist_share", "Xonanda ulushi"),
    ("producer_share", "Produser ulushi"),
    ("artist_withdrawn", "Xonanda olgan pul"),
    ("producer_withdrawn", "Produser olgan pul"),
    ("artist_corrected", "Xonanda balansi tuzatildi"),
    ("producer_corrected", "Produser balansi tuzatildi"),
    ("artist_opening", "Xonanda oldingi qoldig'i"),
    ("artist_balance", "Xonanda balansi"),
    ("producer_opening", "Produser oldingi qoldig'i"),
    ("producer_balance", "Produser balansi"),
    ("received", "Qabul qilingan pul"),
    ("shortage", "Kamomad"),
    ("surplus", "Ortiqcha pul"),
]
ALWAYS_SHOWN = {
    "income",
    "net",
    "admin_fee",
    "pool",
    "artist_share",
    "producer_share",
    "artist_balance",
    "producer_balance",
    "received",
}
PARTIES = [Party.ARTIST, Party.PRODUCER, Party.ADMIN]
