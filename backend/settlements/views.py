from django.http import Http404
from django.shortcuts import get_object_or_404
from rest_framework import serializers, status
from rest_framework.permissions import SAFE_METHODS, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.views import validated
from common.api import AmountField, IsAdmin, MoneyOut, actor_from
from common.scope import services_for
from transactions.idempotency import idempotent
from transactions.views import ReasonInput

from .models import Party
from .services import SettlementService

# Values that belong to one party and are hidden from the others.
PRIVATE = {
    Party.ADMIN: ("admin_percentage", "admin_commission", "distributable_profit"),
    Party.ARTIST: ("artist_percentage", "artist_share"),
    Party.PRODUCER: ("producer_percentage", "producer_share"),
}


def hide_other_shares(data: dict, user) -> dict:
    if not user.is_admin:
        for party, names in PRIVATE.items():
            if party != user.role:
                for name in names:
                    data.pop(name, None)
    return data


class CalculationSerializer(serializers.Serializer):
    gross_income = MoneyOut()
    approved_expenses = MoneyOut()
    net_profit = MoneyOut()
    admin_percentage = serializers.CharField()
    admin_commission = MoneyOut()
    distributable_profit = MoneyOut()
    artist_percentage = serializers.CharField()
    artist_share = MoneyOut()
    producer_percentage = serializers.CharField()
    producer_share = MoneyOut()
    distributed = serializers.BooleanField()

    def to_representation(self, instance):
        return hide_other_shares(super().to_representation(instance), self.context["request"].user)


class SettlementSerializer(CalculationSerializer):
    id = serializers.IntegerField()
    status = serializers.CharField()
    submitted_by_name = serializers.CharField(source="submitted_by.full_name")
    approved_by_name = serializers.CharField(source="approved_by.full_name", default=None)
    approved_at = serializers.DateTimeField()
    reversed_at = serializers.DateTimeField()
    reversal_reason = serializers.CharField()
    created_at = serializers.DateTimeField()

    def to_representation(self, instance):
        data = super().to_representation(instance)
        if self.context["request"].user.is_admin:
            data["effective_shares"] = {
                key: str(value) for key, value in SettlementService.effective_shares(instance).items()
            }
            data["adjustments"] = [
                {
                    "id": a.pk,
                    "from_party": a.from_party,
                    "to_party": a.to_party,
                    "amount": str(a.amount),
                    "reason": a.reason,
                    "created_at": a.created_at,
                }
                for a in instance.adjustments.all()
            ]
        return data


class SubmitInput(serializers.Serializer):
    accept_unpaid = serializers.BooleanField(default=False)


class AdjustmentInput(serializers.Serializer):
    from_party = serializers.ChoiceField(choices=Party.choices)
    to_party = serializers.ChoiceField(choices=Party.choices)
    amount = AmountField()
    reason = serializers.CharField(max_length=300, min_length=3)


class SettlementView(APIView):
    """GET: live preview and history. POST: one step of the settlement process."""

    def get_permissions(self):
        return [IsAuthenticated() if self.request.method in SAFE_METHODS else IsAdmin()]

    def get(self, request, pk: int):
        service = get_object_or_404(services_for(request.user), pk=pk)
        history = service.settlements.select_related("submitted_by", "approved_by").prefetch_related(
            "adjustments"
        )
        if not request.user.is_admin:
            history = history.filter(status__in=["APPROVED", "REVERSED"])
        context = {"request": request}
        return Response(
            {
                "preview": CalculationSerializer(SettlementService.preview(service), context=context).data,
                "history": SettlementSerializer(history, many=True, context=context).data,
            }
        )


class SettlementStepView(APIView):
    permission_classes = [IsAdmin]

    @idempotent
    def post(self, request, pk: int, step: str):
        actor = actor_from(request)
        if step == "submit":
            settlement = SettlementService.submit(actor, pk, **validated(SubmitInput, request))
        elif step == "approve":
            settlement = SettlementService.approve(actor, pk)
        elif step == "send-back":
            settlement = SettlementService.send_back(actor, pk)
        elif step == "reverse":
            settlement = SettlementService.reverse(actor, pk, **validated(ReasonInput, request))
        elif step == "adjust":
            settlement = SettlementService.adjust(actor, pk, **validated(AdjustmentInput, request)).settlement
        else:
            raise Http404
        return Response(
            SettlementSerializer(settlement, context={"request": request}).data, status=status.HTTP_200_OK
        )
