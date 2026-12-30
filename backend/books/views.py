from __future__ import annotations

from datetime import date

from django.db.models import F, QuerySet
from django.shortcuts import get_object_or_404
from rest_framework import mixins, serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.viewsets import GenericViewSet

from accounts.models import User
from accounts.views import validated
from artists.models import Artist
from common.api import AdminWrites, AmountField, IsAdmin, PercentInput, actor_from
from common.errors import NotFoundError
from common.money import Currency
from common.scope import artists_for, costs_for, entries_for, orders_for, withdrawals_for
from groups.models import UNRESOLVED, GroupMessage
from transactions.idempotency import idempotent

from .calc import Line, LineKind, order_totals
from .models import (
    CashReceipt,
    Cost,
    CostCategory,
    Day,
    DayStatus,
    Entry,
    Order,
    Party,
    ReportDelivery,
    SendStatus,
    Withdrawal,
)
from .services import BalanceService, CashService, CostService, DayService, OrderService, cash_due

# --- Input ----------------------------------------------------------------------------------------


class ArtistField(serializers.PrimaryKeyRelatedField):
    """Only an artist the person may see; anything else looks like it does not exist."""

    def get_queryset(self) -> QuerySet[Artist]:
        return artists_for(self.context["request"].user)


class ReasonInput(serializers.Serializer):
    reason = serializers.CharField(max_length=300, min_length=3)


class LineInput(serializers.Serializer):
    kind = serializers.ChoiceField(choices=LineKind.choices)
    label = serializers.CharField(max_length=100, allow_blank=True, default="")
    amount = AmountField()
    currency = serializers.ChoiceField(choices=Currency.choices)


class LinesField(serializers.ListField):
    child = LineInput()

    def to_internal_value(self, data) -> list[Line]:
        return [Line(**item) for item in super().to_internal_value(data)]


class OrderInput(serializers.Serializer):
    artist = ArtistField()
    day = serializers.DateField()
    title = serializers.CharField(max_length=200, allow_blank=True, default="")
    lines = LinesField(min_length=1, max_length=30)
    artist_percentage = PercentInput(required=False, allow_null=True)


class OrderUpdateInput(ReasonInput):
    title = serializers.CharField(max_length=200, allow_blank=True, required=False)
    lines = LinesField(min_length=1, max_length=30, required=False)
    artist_percentage = PercentInput(required=False)


class CostUpdateInput(ReasonInput):
    category = serializers.ChoiceField(choices=CostCategory.choices, required=False)
    amount = AmountField(required=False)
    currency = serializers.ChoiceField(choices=Currency.choices, required=False)
    note = serializers.CharField(max_length=300, allow_blank=True, required=False)


class CostInput(serializers.Serializer):
    artist = ArtistField()
    day = serializers.DateField()
    category = serializers.ChoiceField(choices=CostCategory.choices)
    amount = AmountField()
    currency = serializers.ChoiceField(choices=Currency.choices)
    note = serializers.CharField(max_length=300, allow_blank=True, default="")


class WithdrawalInput(serializers.Serializer):
    artist = ArtistField()
    party = serializers.ChoiceField(choices=Party.choices)
    day = serializers.DateField()
    amount = AmountField()
    currency = serializers.ChoiceField(choices=Currency.choices)
    note = serializers.CharField(max_length=300, allow_blank=True, default="")
    allow_debt = serializers.BooleanField(default=False)


class CorrectionInput(serializers.Serializer):
    artist = ArtistField()
    party = serializers.ChoiceField(choices=Party.choices)
    day = serializers.DateField()
    amount = AmountField(min_value=None)
    currency = serializers.ChoiceField(choices=Currency.choices)
    note = serializers.CharField(max_length=300, min_length=3)


class ReceiptInput(serializers.Serializer):
    artist = ArtistField()
    day = serializers.DateField()
    currency = serializers.ChoiceField(choices=Currency.choices)
    expected = AmountField()
    actual = AmountField(min_value=0)
    handed_by = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.all(), required=False, allow_null=True
    )
    note = serializers.CharField(max_length=300, allow_blank=True, default="")


class CloseInput(serializers.Serializer):
    accept_unresolved = serializers.BooleanField(default=False)


# --- Output ---------------------------------------------------------------------------------------


class RecordSerializer(serializers.ModelSerializer):
    """Who recorded it, when, and whether it was cancelled."""

    artist_name = serializers.CharField(source="artist.user.full_name")
    created_by = serializers.CharField(source="created_by.full_name", default=None)
    voided_by = serializers.CharField(source="voided_by.full_name", default=None)

    common_fields = [
        "id",
        "day",
        "artist",
        "artist_name",
        "created_by",
        "created_at",
        "voided_at",
        "voided_by",
        "void_reason",
    ]


class OrderSerializer(RecordSerializer):
    lines = serializers.SerializerMethodField()
    totals = serializers.SerializerMethodField()
    message_text = serializers.CharField(source="message.text", default=None)

    class Meta:
        model = Order
        fields = [
            *RecordSerializer.common_fields,
            "title",
            "lines",
            "totals",
            "admin_percentage",
            "artist_percentage",
            "message_text",
        ]

    def get_lines(self, order: Order) -> list[dict]:
        return [
            {"kind": line.kind, "label": line.label, "amount": line.amount, "currency": line.currency}
            for line in order.lines.all()
        ]

    def get_totals(self, order: Order) -> dict:
        lines = [Line(line.kind, line.amount, line.currency) for line in order.lines.all()]
        return {
            currency: {"income": totals.income, "spent": totals.deductions, "net": totals.net}
            for currency, totals in order_totals(lines).items()
        }

    def to_representation(self, instance):
        data = super().to_representation(instance)
        if self.context["request"].user.is_manager:
            data.pop("artist_percentage")
        return data


class CostSerializer(RecordSerializer):
    class Meta:
        model = Cost
        fields = [*RecordSerializer.common_fields, "category", "amount", "currency", "note"]


class WithdrawalSerializer(RecordSerializer):
    artist = serializers.IntegerField(source="account.artist_id")
    artist_name = serializers.CharField(source="account.artist.user.full_name")
    party = serializers.CharField(source="account.party")
    currency = serializers.CharField(source="account.currency")

    class Meta:
        model = Withdrawal
        fields = [*RecordSerializer.common_fields, "party", "currency", "amount", "note", "is_debt"]


class ReceiptSerializer(RecordSerializer):
    handed_by = serializers.CharField(source="handed_by.full_name", default=None)

    class Meta:
        model = CashReceipt
        fields = [
            *RecordSerializer.common_fields,
            "currency",
            "expected",
            "actual",
            "difference",
            "note",
            "handed_by",
        ]


class EntrySerializer(serializers.ModelSerializer):
    artist_name = serializers.CharField(source="artist.user.full_name")
    party = serializers.CharField(source="account.party", default=None)
    created_by = serializers.CharField(source="created_by.full_name", default=None)

    class Meta:
        model = Entry
        fields = [
            "id",
            "day",
            "kind",
            "artist",
            "artist_name",
            "party",
            "currency",
            "amount",
            "note",
            "created_by",
            "created_at",
        ]


class DeliverySerializer(serializers.ModelSerializer):
    can_retry = serializers.SerializerMethodField()
    artist_name = serializers.CharField(source="artist.user.full_name", default=None)

    def get_can_retry(self, item: ReportDelivery) -> bool:
        return item.status == SendStatus.FAILED and not item.is_outdated

    class Meta:
        model = ReportDelivery
        fields = [
            "id",
            "version",
            "artist_name",
            "target",
            "name",
            "status",
            "attempts",
            "error",
            "can_retry",
            "sent_at",
            "created_at",
        ]


# --- Views ----------------------------------------------------------------------------------------


class FilterInput(serializers.Serializer):
    artist = serializers.IntegerField(required=False)
    date_from = serializers.DateField(required=False)
    date_to = serializers.DateField(required=False)
    party = serializers.ChoiceField(choices=Party.choices, required=False)
    category = serializers.ChoiceField(choices=CostCategory.choices, required=False)
    currency = serializers.ChoiceField(choices=Currency.choices, required=False)


class BookViewSet(mixins.ListModelMixin, GenericViewSet):
    """List with filters, and cancelling. Records are never deleted."""

    permission_classes = [AdminWrites]
    names = {"artist": "artist_id", "date_from": "day_id__gte", "date_to": "day_id__lte"}
    void_operation = None

    def filtered(self, queryset: QuerySet) -> QuerySet:
        serializer = FilterInput(data=self.request.query_params)
        serializer.is_valid(raise_exception=True)
        filters = serializer.validated_data
        return queryset.filter(
            **{self.names[key]: value for key, value in filters.items() if key in self.names}
        )

    def void(self, request, pk: int):
        record = type(self).void_operation(actor_from(request), pk, **validated(ReasonInput, request))
        return Response(self.get_serializer(self.get_queryset().get(pk=record.pk)).data)

    def _input(self, serializer_class) -> dict:
        return validated(serializer_class, self.request, context={"request": self.request})

    def _saved(self, pk: int, code: int = status.HTTP_200_OK) -> Response:
        return Response(self.get_serializer(self.get_queryset().get(pk=pk)).data, status=code)


class OrderViewSet(BookViewSet):
    serializer_class = OrderSerializer
    void_operation = OrderService.void

    def get_permissions(self):
        # Attached admins may record a wedding too; the service checks the attachment.
        return [IsAuthenticated()] if self.action == "create" else super().get_permissions()

    def get_queryset(self):
        return self.filtered(orders_for(self.request.user))

    @idempotent
    def create(self, request):
        data = self._input(OrderInput)
        order = OrderService.create(
            actor_from(request),
            data["artist"],
            data["day"],
            [(data["title"], data["lines"])],
            artist_percentage=data.get("artist_percentage"),
        )[0]
        return self._saved(order.pk, status.HTTP_201_CREATED)

    def partial_update(self, request, pk: int):
        OrderService.update(actor_from(request), pk, **self._input(OrderUpdateInput))
        return self._saved(pk)


class CostViewSet(BookViewSet):
    serializer_class = CostSerializer
    void_operation = CostService.void
    names = BookViewSet.names | {"category": "category", "currency": "currency"}

    def get_queryset(self):
        queryset = self.filtered(costs_for(self.request.user))
        return queryset.none() if self.request.user.is_manager else queryset

    @idempotent
    def create(self, request):
        return self._saved(CostService.create(actor_from(request), **self._input(CostInput)).pk, 201)

    def partial_update(self, request, pk: int):
        CostService.update(actor_from(request), pk, **self._input(CostUpdateInput))
        return self._saved(pk)


class WithdrawalViewSet(BookViewSet):
    serializer_class = WithdrawalSerializer
    void_operation = BalanceService.void_withdrawal
    names = BookViewSet.names | {
        "artist": "account__artist_id",
        "party": "account__party",
        "currency": "account__currency",
    }

    def get_queryset(self):
        return self.filtered(withdrawals_for(self.request.user))

    @idempotent
    def create(self, request):
        return self._saved(
            BalanceService.withdraw(actor_from(request), **self._input(WithdrawalInput)).pk, 201
        )


class EntryViewSet(BookViewSet):
    """The ledger: every movement on every balance, newest first."""

    serializer_class = EntrySerializer
    names = BookViewSet.names | {"party": "account__party", "currency": "currency"}

    def get_queryset(self):
        return self.filtered(entries_for(self.request.user))


class CorrectionView(APIView):
    permission_classes = [IsAdmin]

    @idempotent
    def post(self, request):
        data = validated(CorrectionInput, request, context={"request": request})
        account = BalanceService.correct(actor_from(request), **data)
        return Response({"balance": account.balance}, status=status.HTTP_201_CREATED)


class ReceiveCashView(APIView):
    """The “Sanab oldim” button."""

    permission_classes = [IsAdmin]

    @idempotent
    def post(self, request):
        data = validated(ReceiptInput, request, context={"request": request})
        receipt = CashService.receive(actor_from(request), **data)
        return Response(ReceiptSerializer(receipt).data, status=status.HTTP_201_CREATED)


class VoidReceiptView(APIView):
    permission_classes = [IsAdmin]

    def post(self, request, pk: int):
        receipt = CashService.void(actor_from(request), pk, **validated(ReasonInput, request))
        return Response(ReceiptSerializer(receipt).data)


def day_data(user: User, day: date) -> dict:
    """A day with the money still to be handed over, for the artists this person may see."""
    record = Day.objects.select_related("closed_by").filter(date=day).first()
    artists = {artist.pk: artist for artist in artists_for(user).prefetch_related("admin_links__user")}
    due = cash_due(day_id=day, artist_id__in=artists)
    receipts = CashReceipt.objects.filter(day_id=day, artist_id__in=artists).select_related(
        "artist__user", "created_by", "voided_by", "handed_by"
    )
    counts: dict[int, int] = {}
    orders = Order.objects.filter(day_id=day, voided_at=None, artist_id__in=artists).order_by()
    for artist_id in orders.values_list("artist_id", flat=True):
        counts[artist_id] = counts.get(artist_id, 0) + 1
    shown = sorted(
        {artist_id for _, artist_id, _ in due} | set(counts) | {receipt.artist_id for receipt in receipts},
        key=lambda pk: str(artists[pk]),
    )
    unresolved = GroupMessage.objects.filter(artist_id__in=artists, day=day, status__in=UNRESOLVED).count()
    data = {
        "date": day,
        "status": record.status if record else DayStatus.OPEN,
        "version": record.version if record else 0,
        "closed_at": record.closed_at if record else None,
        "closed_by": record.closed_by.full_name if record and record.closed_by else None,
        "unresolved": unresolved,
        "artists": [
            {
                "id": pk,
                "name": str(artists[pk]),
                "orders": counts.get(pk, 0),
                "admins": [
                    {"id": link.user_id, "full_name": link.user.full_name}
                    for link in artists[pk].admin_links.all()
                ],
                "due": [
                    {"currency": currency, "amount": amount}
                    for (_, artist_id, currency), amount in due.items()
                    if artist_id == pk
                ],
            }
            for pk in shown
        ],
        "receipts": ReceiptSerializer(receipts, many=True).data,
    }
    if user.is_admin:
        deliveries = ReportDelivery.objects.filter(day_id=day).select_related("artist__user", "day")
        data["deliveries"] = DeliverySerializer(deliveries, many=True).data
    return data


class DayView(APIView):
    def get(self, request, day: date):
        return Response(day_data(request.user, day))


class DayActionView(APIView):
    permission_classes = [IsAdmin]

    @idempotent
    def post(self, request, day: date, step: str):
        if step == "close":
            DayService.close(actor_from(request), day, **validated(CloseInput, request))
        else:
            DayService.reopen(actor_from(request), day, **validated(ReasonInput, request))
        return Response(day_data(request.user, day))


class DeliveryListView(APIView):
    """Reports that did not arrive, for any day or period."""

    permission_classes = [IsAdmin]

    def get(self, request):
        recent = (
            ReportDelivery.objects.select_related("artist__user", "day")
            .exclude(status=SendStatus.SENT)
            .exclude(day__isnull=False, version__lt=F("day__version"))[:100]
        )
        return Response(DeliverySerializer(recent, many=True).data)


class DayReportView(APIView):
    """A stored final report of a closed day, exactly as it was sent."""

    def get(self, request, day: date):
        user = request.user
        if user.is_manager:
            raise NotFoundError("Hisobot topilmadi.")
        reports = get_object_or_404(Day, date=day).reports.filter(artist__in=artists_for(user))
        return Response(
            [
                {
                    "version": item.version,
                    "artist": item.artist_id,
                    "artist_name": str(item.artist),
                    "data": item.data,
                    "created_at": item.created_at,
                }
                for item in reports.select_related("artist__user")
            ]
        )
