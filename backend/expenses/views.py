from rest_framework import mixins, serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.viewsets import GenericViewSet

from accounts.views import validated
from common.api import AmountField, IsAdmin, IsAdminOrProducer, MoneyOut, actor_from
from common.files import private_file_response
from common.scope import expenses_for
from transactions.idempotency import idempotent
from transactions.views import ReasonInput, filter_common

from .models import ExpenseCategory
from .services import ExpenseService


class ExpenseSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    service = serializers.IntegerField(source="service_id")
    service_title = serializers.CharField(source="service.title")
    artist_name = serializers.CharField(source="service.artist.user.full_name")
    title = serializers.CharField()
    category = serializers.CharField()
    amount = MoneyOut()
    spent_on = serializers.DateField()
    note = serializers.CharField()
    status = serializers.CharField()
    has_receipt = serializers.SerializerMethodField()
    submitted_by = serializers.IntegerField(source="submitted_by_id")
    submitted_by_name = serializers.CharField(source="submitted_by.full_name")
    decided_by_name = serializers.CharField(source="decided_by.full_name", default=None)
    decided_at = serializers.DateTimeField()
    decision_reason = serializers.CharField()

    def get_has_receipt(self, expense) -> bool:
        return bool(expense.receipt)


class ExpenseUpdateInput(serializers.Serializer):
    title = serializers.CharField(max_length=200)
    category = serializers.ChoiceField(choices=ExpenseCategory.choices)
    amount = AmountField()
    spent_on = serializers.DateField()
    note = serializers.CharField(max_length=2000, allow_blank=True, required=False)


class ExpenseInput(ExpenseUpdateInput):
    service = serializers.IntegerField(min_value=1)
    receipt = serializers.FileField(required=False)
    approve = serializers.BooleanField(default=False)


class ExpenseViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, GenericViewSet):
    serializer_class = ExpenseSerializer

    def get_permissions(self):
        return [
            IsAuthenticated() if self.request.method in ("GET", "HEAD", "OPTIONS") else IsAdminOrProducer()
        ]

    def get_queryset(self):
        params = self.request.query_params
        queryset = expenses_for(self.request.user)
        for name in ("status", "category"):
            if params.get(name):
                queryset = queryset.filter(**{f"{name}__in": params[name].split(",")})
        if params.get("search"):
            queryset = queryset.filter(title__icontains=params["search"])
        if params.get("service", "").isdigit():
            queryset = queryset.filter(service_id=params["service"])
        shared = {key: value for key, value in params.items() if key != "service"}
        return filter_common(queryset, shared, date_field="spent_on", prefix="service__")

    @idempotent
    def create(self, request):
        data = validated(ExpenseInput, request)
        expense = ExpenseService.submit(actor_from(request), data.pop("service"), **data)
        return Response(ExpenseSerializer(expense).data, status=status.HTTP_201_CREATED)

    def partial_update(self, request, pk=None):
        data = validated(ExpenseUpdateInput, request, partial=True)
        return Response(
            ExpenseSerializer(ExpenseService.update(actor_from(request), self.get_object().pk, data)).data
        )

    def receipt(self, request, pk=None):
        return private_file_response(self.get_object().receipt)


class ExpenseDecisionView(APIView):
    permission_classes = [IsAdmin]

    def post(self, request, pk: int, step: str):
        actor = actor_from(request)
        if step == "approve":
            expense = ExpenseService.approve(actor, pk)
        else:
            handler = ExpenseService.reject if step == "reject" else ExpenseService.void
            expense = handler(actor, pk, **validated(ReasonInput, request))
        return Response(ExpenseSerializer(expense).data)
