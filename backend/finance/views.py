from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.views import validated
from artists.views import MoneySummarySerializer
from common.api import IsAdmin, MoneyOut, PercentInput, actor_from
from services.views import ServiceSerializer
from transactions.views import TransactionSerializer

from . import selectors
from .models import FinanceConfig
from .services import FinanceConfigService


class FlowSerializer(serializers.Serializer):
    income = MoneyOut()
    expenses = MoneyOut()
    net_profit = MoneyOut()


class PeriodSerializer(FlowSerializer):
    period = serializers.DateField()


class PersonFlowSerializer(FlowSerializer):
    id = serializers.SerializerMethodField()
    name = serializers.CharField()

    def get_id(self, row) -> int:
        return row.get("artist_id") or row.get("producer_id")


class TypeFlowSerializer(FlowSerializer):
    service_type = serializers.CharField()


class DebtSerializer(serializers.Serializer):
    due = MoneyOut()
    paid = MoneyOut()
    remaining = MoneyOut()
    overpaid = MoneyOut()


class DashboardSerializer(serializers.Serializer):
    totals = MoneySummarySerializer()
    today_income = MoneyOut()
    month_income = MoneyOut()
    monthly = PeriodSerializer(many=True)
    by_type = TypeFlowSerializer(many=True)
    by_artist = PersonFlowSerializer(many=True, required=False)
    recent_services = ServiceSerializer(many=True)
    recent_transactions = TransactionSerializer(many=True)
    artists_due = DebtSerializer(required=False)
    producers_due = DebtSerializer(required=False)
    pending_expenses = serializers.IntegerField(required=False)
    pending_settlements = serializers.IntegerField(required=False)


class DashboardView(APIView):
    def get(self, request):
        data = selectors.dashboard(request.user)
        return Response(DashboardSerializer(data, context={"request": request}).data)


class FinanceConfigInput(serializers.Serializer):
    admin_percentage = PercentInput()


class FinanceConfigView(APIView):
    permission_classes = [IsAdmin]

    def get(self, request):
        return Response({"admin_percentage": str(FinanceConfig.current().admin_percentage)})

    def patch(self, request):
        config = FinanceConfigService.update(actor_from(request), **validated(FinanceConfigInput, request))
        return Response({"admin_percentage": str(config.admin_percentage)})
