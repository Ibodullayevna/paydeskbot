from rest_framework import mixins, serializers, status
from rest_framework.permissions import SAFE_METHODS, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.viewsets import GenericViewSet

from accounts.views import validated
from common.api import AmountField, IsAdmin, MoneyOut, actor_from
from common.scope import payables_for, payments_for, transactions_for

from .idempotency import idempotent
from .models import PaymentMethod
from .services import PaymentService, TransactionService


class ReasonInput(serializers.Serializer):
    reason = serializers.CharField(max_length=300, min_length=3)


class MoneyMoveInput(serializers.Serializer):
    amount = AmountField()
    method = serializers.ChoiceField(choices=PaymentMethod.choices)
    occurred_on = serializers.DateField()
    note = serializers.CharField(max_length=300, allow_blank=True, required=False)


class PaymentInput(serializers.Serializer):
    payable = serializers.IntegerField(min_value=1)
    amount = AmountField()
    method = serializers.ChoiceField(choices=PaymentMethod.choices)
    paid_on = serializers.DateField()
    note = serializers.CharField(max_length=300, allow_blank=True, required=False)
    completed = serializers.BooleanField(default=True)


class TransactionSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    type = serializers.CharField()
    amount = MoneyOut()
    cash_delta = MoneyOut()
    party = serializers.CharField()
    service = serializers.IntegerField(source="service_id")
    service_title = serializers.CharField(source="service.title")
    artist_name = serializers.CharField(source="artist.user.full_name")
    producer_name = serializers.CharField(source="producer.user.full_name", default=None)
    reverses = serializers.IntegerField(source="reverses_id")
    is_reversed = serializers.SerializerMethodField()
    method = serializers.CharField()
    note = serializers.CharField()
    occurred_on = serializers.DateField()
    created_by_name = serializers.CharField(source="created_by.full_name")
    created_at = serializers.DateTimeField()

    def get_is_reversed(self, entry) -> bool:
        return hasattr(entry, "reversed_by")


class PayableSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    party = serializers.CharField()
    service = serializers.IntegerField(source="service_id")
    service_title = serializers.CharField(source="service.title")
    event_date = serializers.DateField(source="service.event_date")
    beneficiary = serializers.SerializerMethodField()
    amount = MoneyOut()
    paid_amount = MoneyOut()
    remaining = MoneyOut()
    status = serializers.CharField()

    def get_beneficiary(self, payable) -> str:
        return (payable.artist if payable.party == "ARTIST" else payable.producer).user.full_name


class PaymentSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    payable = PayableSerializer()
    amount = MoneyOut()
    method = serializers.CharField()
    status = serializers.CharField()
    status_reason = serializers.CharField()
    paid_on = serializers.DateField()
    note = serializers.CharField()
    created_by_name = serializers.CharField(source="created_by.full_name")
    created_at = serializers.DateTimeField()


def filter_common(queryset, params, *, date_field: str, prefix: str = ""):
    """Exact-match and date-range filters shared by the money lists."""
    for name in ("service", "artist", "producer"):
        if params.get(name, "").isdigit():
            queryset = queryset.filter(**{f"{prefix}{name}_id": params[name]})
    dates = DateRangeInput(data=params)
    dates.is_valid(raise_exception=True)
    if start := dates.validated_data.get("date_from"):
        queryset = queryset.filter(**{f"{date_field}__gte": start})
    if end := dates.validated_data.get("date_to"):
        queryset = queryset.filter(**{f"{date_field}__lte": end})
    return queryset


class DateRangeInput(serializers.Serializer):
    date_from = serializers.DateField(required=False)
    date_to = serializers.DateField(required=False)


class TransactionViewSet(mixins.ListModelMixin, GenericViewSet):
    serializer_class = TransactionSerializer

    def get_permissions(self):
        return [IsAuthenticated() if self.request.method in SAFE_METHODS else IsAdmin()]

    def get_queryset(self):
        params = self.request.query_params
        queryset = transactions_for(self.request.user).select_related("reversed_by")
        if params.get("type"):
            queryset = queryset.filter(type__in=params["type"].split(","))
        if params.get("search"):
            queryset = queryset.filter(service__title__icontains=params["search"])
        return filter_common(queryset, params, date_field="occurred_on")

    def void(self, request, pk=None):
        entry = TransactionService.void_entry(actor_from(request), pk, **validated(ReasonInput, request))
        return Response(TransactionSerializer(entry).data, status=status.HTTP_201_CREATED)


class PayableViewSet(mixins.ListModelMixin, GenericViewSet):
    serializer_class = PayableSerializer

    def get_queryset(self):
        params = self.request.query_params
        queryset = payables_for(self.request.user)
        if params.get("status"):
            queryset = queryset.filter(status__in=params["status"].split(","))
        if params.get("party"):
            queryset = queryset.filter(party=params["party"])
        return filter_common(queryset, params, date_field="service__event_date")


class PaymentViewSet(mixins.ListModelMixin, GenericViewSet):
    serializer_class = PaymentSerializer

    def get_permissions(self):
        return [IsAuthenticated() if self.request.method in SAFE_METHODS else IsAdmin()]

    def get_queryset(self):
        params = self.request.query_params
        queryset = payments_for(self.request.user)
        if params.get("status"):
            queryset = queryset.filter(status__in=params["status"].split(","))
        return filter_common(queryset, params, date_field="paid_on", prefix="payable__")

    @idempotent
    def create(self, request):
        data = validated(PaymentInput, request)
        payment = PaymentService.create(actor_from(request), data.pop("payable"), **data)
        return Response(PaymentSerializer(payment).data, status=status.HTTP_201_CREATED)


class PaymentActionView(APIView):
    permission_classes = [IsAdmin]

    def post(self, request, pk: int, step: str):
        actor = actor_from(request)
        if step == "confirm":
            payment = PaymentService.confirm(actor, pk)
        else:
            handler = PaymentService.fail if step == "fail" else PaymentService.cancel
            payment = handler(actor, pk, **validated(ReasonInput, request))
        return Response(PaymentSerializer(payment).data)
