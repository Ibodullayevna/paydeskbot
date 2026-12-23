from django.conf import settings
from django.http import HttpResponse
from django.urls import reverse
from rest_framework import serializers
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from common.api import AuthThrottle, MoneyOut, actor_from
from finance.views import DebtSerializer, PeriodSerializer, PersonFlowSerializer, TypeFlowSerializer

from .services import ReportFilter, ReportService


class ReportInput(serializers.Serializer):
    date_from = serializers.DateField()
    date_to = serializers.DateField()
    period = serializers.ChoiceField(choices=["day", "week", "month", "year"], default="month")
    artist = serializers.IntegerField(required=False, allow_null=True, min_value=1)
    producer = serializers.IntegerField(required=False, allow_null=True, min_value=1)


class ExportInput(ReportInput):
    format = serializers.ChoiceField(choices=["pdf", "xlsx"])
    deliver = serializers.ChoiceField(choices=["link", "telegram"], default="link")


class TotalsSerializer(serializers.Serializer):
    income = MoneyOut()
    expenses = MoneyOut()
    net_profit = MoneyOut()
    commission = MoneyOut(required=False)


class CategorySerializer(serializers.Serializer):
    category = serializers.CharField()
    expenses = MoneyOut()


class UnpaidSerializer(serializers.Serializer):
    service_id = serializers.IntegerField()
    service = serializers.CharField()
    party = serializers.CharField()
    name = serializers.CharField()
    amount = MoneyOut()
    paid = MoneyOut()
    remaining = MoneyOut()


class ClientDebtSerializer(serializers.Serializer):
    service_id = serializers.IntegerField()
    service = serializers.CharField()
    client = serializers.CharField()
    agreed = MoneyOut()
    received = MoneyOut()
    remaining = MoneyOut()


class StatusCountSerializer(serializers.Serializer):
    status = serializers.CharField()
    count = serializers.IntegerField()
    agreed = MoneyOut()


class ServiceStatsSerializer(serializers.Serializer):
    count = serializers.IntegerField()
    by_status = StatusCountSerializer(many=True)


class ReportSerializer(serializers.Serializer):
    date_from = serializers.DateField()
    date_to = serializers.DateField()
    period = serializers.CharField()
    totals = TotalsSerializer()
    series = PeriodSerializer(many=True)
    by_category = CategorySerializer(many=True)
    by_type = TypeFlowSerializer(many=True)
    by_artist = PersonFlowSerializer(many=True)
    by_producer = PersonFlowSerializer(many=True, required=False)
    debts = DebtSerializer()
    unpaid = UnpaidSerializer(many=True)
    client_debts = ClientDebtSerializer(many=True, required=False)
    services = ServiceStatsSerializer()


class ReportView(APIView):
    def get(self, request):
        serializer = ReportInput(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        report = ReportService.build(request.user, ReportFilter(**serializer.validated_data))
        return Response(ReportSerializer(report).data)


class ReportExportView(APIView):
    throttle_classes = [AuthThrottle]
    throttle_scope = "export"

    def post(self, request):
        serializer = ExportInput(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        file_format, deliver = data.pop("format"), data.pop("deliver")
        filters = ReportFilter(**data)
        if deliver == "telegram":
            ReportService.send_to_telegram(actor_from(request), filters, file_format)
            return Response({"sent": True})
        token = ReportService.make_link(actor_from(request), filters, file_format)
        return Response(
            {
                "path": reverse("report-download", args=[token]),
                "name": f"paydesk-{filters.date_from}-{filters.date_to}.{file_format}",
            }
        )


class ReportDownloadView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [AuthThrottle]
    throttle_scope = "export"

    def get(self, request, token: str):
        name, content, content_type = ReportService.open_link(token, settings.EXPORT_LINK_SECONDS)
        return HttpResponse(
            content,
            content_type=content_type,
            headers={
                "Content-Disposition": f'attachment; filename="{name}"',
                "Cache-Control": "no-store",
                "Access-Control-Allow-Origin": "https://web.telegram.org",
            },
        )
