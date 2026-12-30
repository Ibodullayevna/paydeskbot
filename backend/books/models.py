"""The books: weddings, costs, withdrawals, handed-over cash and the ledger that holds every balance."""

from django.conf import settings
from django.core.serializers.json import DjangoJSONEncoder
from django.db import models
from django.db.models import F, Q

from common.models import TimeStampedModel
from common.money import Currency, MoneyField, PercentField

from .calc import LineKind


class CurrencyField(models.CharField):
    def __init__(self, *args, **kwargs):
        kwargs.update(max_length=3, choices=Currency.choices)
        super().__init__(*args, **kwargs)

    def deconstruct(self):
        name, path, args, kwargs = super().deconstruct()
        return name, path, args, {k: v for k, v in kwargs.items() if k not in ("max_length", "choices")}


def _user(**options):
    return models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+", **options)


class DayStatus(models.TextChoices):
    OPEN = "OPEN", "Ochiq"
    CLOSED = "CLOSED", "Yakunlangan"


class Day(models.Model):
    """A business day of the whole company. Its row is locked by every operation dated on that day."""

    date = models.DateField(primary_key=True)
    status = models.CharField(max_length=6, choices=DayStatus.choices, default=DayStatus.OPEN)
    version = models.PositiveIntegerField(default=0, help_text="Number of the latest final report.")
    closed_at = models.DateTimeField(null=True)
    closed_by = _user(null=True)

    class Meta:
        ordering = ["-date"]

    def __str__(self) -> str:
        return f"{self.date:%d.%m.%Y}"


class Voidable(TimeStampedModel):
    """Nothing financial is deleted: a mistaken record is cancelled with a reason and stays visible."""

    created_by = _user(null=True)
    voided_at = models.DateTimeField(null=True)
    voided_by = _user(null=True)
    void_reason = models.CharField(max_length=300, blank=True)

    class Meta:
        abstract = True

    @property
    def is_void(self) -> bool:
        return self.voided_at is not None


class Order(Voidable):
    """One wedding. The percentages are copied here, so later changes of the agreement do not touch it."""

    artist = models.ForeignKey("artists.Artist", on_delete=models.PROTECT, related_name="orders")
    day = models.ForeignKey(Day, on_delete=models.PROTECT, related_name="orders")
    title = models.CharField(max_length=200, blank=True)
    message = models.ForeignKey(
        "groups.GroupMessage", on_delete=models.PROTECT, null=True, related_name="orders"
    )
    admin_percentage = PercentField()
    artist_percentage = PercentField()

    class Meta:
        ordering = ["-day_id", "-id"]
        indexes = [models.Index(fields=["artist", "day"])]
        constraints = [
            models.CheckConstraint(
                condition=Q(admin_percentage__range=(0, 100)) & Q(artist_percentage__range=(0, 100)),
                name="order_percentages",
            )
        ]

    def __str__(self) -> str:
        return f"{self.title or 'Toʻy'}, {self.artist} ({self.day})"


class OrderLine(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="lines")
    kind = models.CharField(max_length=10, choices=LineKind.choices)
    label = models.CharField(max_length=100, blank=True)
    amount = MoneyField()
    currency = CurrencyField()

    class Meta:
        ordering = ["id"]
        constraints = [models.CheckConstraint(condition=Q(amount__gt=0), name="order_line_positive")]

    def __str__(self) -> str:
        return f"{self.kind} {self.amount} {self.currency}"


class CostCategory(models.TextChoices):
    CLIP = "CLIP", "Klip"
    SONG = "SONG", "Qo'shiq yozish"
    STUDIO = "STUDIO", "Studiya"
    ADVERTISING = "ADVERTISING", "Reklama"
    CLOTHES = "CLOTHES", "Kiyim"
    TRANSPORT = "TRANSPORT", "Transport"
    INSTRUMENTS = "INSTRUMENTS", "Musiqa asboblari"
    OTHER = "OTHER", "Boshqa"


class Cost(Voidable):
    """A general expense, paid from the money of the artist and the producer after the admin fee."""

    artist = models.ForeignKey("artists.Artist", on_delete=models.PROTECT, related_name="costs")
    day = models.ForeignKey(Day, on_delete=models.PROTECT, related_name="costs")
    category = models.CharField(max_length=12, choices=CostCategory.choices)
    amount = MoneyField()
    currency = CurrencyField()
    artist_percentage = PercentField()
    note = models.CharField(max_length=300, blank=True)

    class Meta:
        ordering = ["-day_id", "-id"]
        constraints = [models.CheckConstraint(condition=Q(amount__gt=0), name="cost_positive")]

    def __str__(self) -> str:
        return f"{self.get_category_display()}, {self.artist} ({self.day})"


class Party(models.TextChoices):
    ARTIST = "ARTIST", "Xonanda"
    PRODUCER = "PRODUCER", "Produser"
    ADMIN = "ADMIN", "Admin"


class Account(models.Model):
    """The running balance of one party for one artist and currency. Always the sum of its entries."""

    artist = models.ForeignKey("artists.Artist", on_delete=models.PROTECT, related_name="accounts")
    party = models.CharField(max_length=8, choices=Party.choices)
    currency = CurrencyField()
    balance = MoneyField(default=0)

    class Meta:
        ordering = ["artist_id", "party", "currency"]
        constraints = [models.UniqueConstraint(fields=["artist", "party", "currency"], name="account_unique")]

    def __str__(self) -> str:
        return f"{self.artist}: {self.get_party_display()}, {self.currency}"


class Withdrawal(Voidable):
    account = models.ForeignKey(Account, on_delete=models.PROTECT, related_name="withdrawals")
    day = models.ForeignKey(Day, on_delete=models.PROTECT, related_name="withdrawals")
    amount = MoneyField()
    is_debt = models.BooleanField(default=False, help_text="Approved although it exceeded the balance.")
    note = models.CharField(max_length=300, blank=True)

    class Meta:
        ordering = ["-day_id", "-id"]
        constraints = [models.CheckConstraint(condition=Q(amount__gt=0), name="withdrawal_positive")]

    def __str__(self) -> str:
        return f"{self.account} ({self.day})"


class CashReceipt(Voidable):
    """Cash counted by a superadmin. The difference is kept apart and never changes the income."""

    artist = models.ForeignKey("artists.Artist", on_delete=models.PROTECT, related_name="receipts")
    day = models.ForeignKey(Day, on_delete=models.PROTECT, related_name="receipts")
    currency = CurrencyField()
    expected = MoneyField()
    actual = MoneyField()
    difference = MoneyField(help_text="Negative for a shortage, positive for a surplus.")
    handed_by = _user(null=True)
    note = models.CharField(max_length=300, blank=True)

    class Meta:
        ordering = ["-day_id", "-id"]
        constraints = [
            models.CheckConstraint(
                condition=Q(expected__gt=0, actual__gte=0, difference=F("actual") - F("expected")),
                name="receipt_difference",
            )
        ]

    def __str__(self) -> str:
        return f"{self.artist}, {self.currency} ({self.day})"


class EntryKind(models.TextChoices):
    SHARE = "SHARE", "Ulush"
    WITHDRAWAL = "WITHDRAWAL", "Pul olish"
    CORRECTION = "CORRECTION", "Balans tuzatish"
    SHORTAGE = "SHORTAGE", "Kamomad"
    SURPLUS = "SURPLUS", "Ortiqcha pul"


class Entry(models.Model):
    """Append-only ledger; a database trigger rejects UPDATE and DELETE (migration 0002).

    When a day changes, the difference between the new and the already posted share is added as one more
    row, so the same money is never distributed twice and every step stays visible.
    """

    kind = models.CharField(max_length=10, choices=EntryKind.choices)
    artist = models.ForeignKey("artists.Artist", on_delete=models.PROTECT, related_name="entries")
    account = models.ForeignKey(
        Account,
        on_delete=models.PROTECT,
        null=True,
        related_name="entries",
        help_text="Empty for cash differences, which belong to nobody's balance.",
    )
    day = models.ForeignKey(Day, on_delete=models.PROTECT, related_name="entries")
    currency = CurrencyField()
    amount = MoneyField(help_text="Signed: what is added to the balance.")
    withdrawal = models.ForeignKey(Withdrawal, on_delete=models.PROTECT, null=True, related_name="entries")
    receipt = models.ForeignKey(CashReceipt, on_delete=models.PROTECT, null=True, related_name="entries")
    note = models.CharField(max_length=300, blank=True)
    created_by = _user(null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-id"]
        indexes = [models.Index(fields=["artist", "day"]), models.Index(fields=["account", "day"])]
        constraints = [
            models.CheckConstraint(condition=~Q(amount=0), name="entry_not_zero"),
            models.CheckConstraint(
                condition=Q(kind__in=["SHORTAGE", "SURPLUS"], account=None, receipt__isnull=False)
                | Q(kind__in=["SHARE", "WITHDRAWAL", "CORRECTION"], account__isnull=False),
                name="entry_account_matches_kind",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.kind} {self.amount} {self.currency}"


class DayReport(models.Model):
    """A final report as it was when the day was closed. Closing again adds a version, never replaces one."""

    day = models.ForeignKey(Day, on_delete=models.PROTECT, related_name="reports")
    version = models.PositiveIntegerField()
    artist = models.ForeignKey("artists.Artist", on_delete=models.PROTECT, related_name="day_reports")
    producer = models.ForeignKey("producers.Producer", on_delete=models.PROTECT, null=True, related_name="+")
    data = models.JSONField(encoder=DjangoJSONEncoder)
    created_by = _user(null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-day_id", "-version", "id"]
        constraints = [
            models.UniqueConstraint(fields=["day", "version", "artist"], name="day_report_version")
        ]

    def __str__(self) -> str:
        return f"{self.artist}, {self.day} v{self.version}"


class Target(models.TextChoices):
    GROUP = "GROUP", "Guruh"
    ARTIST = "ARTIST", "Xonanda"
    PRODUCER = "PRODUCER", "Produser"


class SendStatus(models.TextChoices):
    PENDING = "PENDING", "Navbatda"
    SENT = "SENT", "Yuborildi"
    FAILED = "FAILED", "Yuborilmadi"


class ReportDelivery(models.Model):
    """One report message to one chat: the outbox for Telegram, with its history of failures."""

    day = models.ForeignKey(Day, on_delete=models.PROTECT, null=True, related_name="deliveries")
    version = models.PositiveIntegerField(null=True)
    artist = models.ForeignKey(
        "artists.Artist",
        on_delete=models.PROTECT,
        null=True,
        related_name="+",
        help_text="Empty for the producer's combined report.",
    )
    producer = models.ForeignKey("producers.Producer", on_delete=models.PROTECT, null=True, related_name="+")
    target = models.CharField(max_length=8, choices=Target.choices)
    name = models.CharField(max_length=255)
    chat_id = models.BigIntegerField(null=True)
    text = models.TextField()
    status = models.CharField(max_length=8, choices=SendStatus.choices, default=SendStatus.PENDING)
    attempts = models.PositiveSmallIntegerField(default=0)
    next_attempt_at = models.DateTimeField(null=True)
    error = models.CharField(max_length=300, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    sent_at = models.DateTimeField(null=True)

    class Meta:
        ordering = ["-id"]
        indexes = [
            models.Index(fields=["next_attempt_at"], condition=Q(status="PENDING"), name="report_outbox")
        ]

    def __str__(self) -> str:
        return f"{self.name}: {self.status}"

    @property
    def is_outdated(self) -> bool:
        """The day was closed again, so a newer version of this report exists."""
        return self.day is not None and self.version < self.day.version
