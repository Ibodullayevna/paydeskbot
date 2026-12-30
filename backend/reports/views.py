from django.conf import settings
from django.http import HttpResponse
from django.urls import reverse
from rest_framework import serializers
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.views import validated
from books.models import Target
from common.api import AuthThrottle, IsAdmin, actor_from
from common.errors import NotFoundError
from common.scope import artists_for
from transactions.idempotency import idempotent

from .delivery import retry, send_period_report
from .services import BUCKETS, ReportFilter, ReportService


class ReportInput(serializers.Serializer):
    """Leaving the dates out means "all time"."""

    date_from = serializers.DateField(required=False)
    date_to = serializers.DateField(required=False)
    period = serializers.ChoiceField(choices=list(BUCKETS), default="day")
    artist = serializers.IntegerField(required=False, allow_null=True, min_value=1)


class ExportInput(ReportInput):
    format = serializers.ChoiceField(choices=["pdf", "xlsx"])


class SendInput(ReportInput):
    artist = serializers.IntegerField(min_value=1)
    targets = serializers.MultipleChoiceField(choices=Target.choices, allow_empty=False)


class ReportView(APIView):
    def get(self, request):
        serializer = ReportInput(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        return Response(ReportService.build(request.user, ReportFilter(**serializer.validated_data)))


class ReportSendView(APIView):
    permission_classes = [IsAdmin]

    @idempotent
    def post(self, request):
        data = validated(SendInput, request)
        targets = sorted(data.pop("targets"))
        filters = ReportFilter(**data).resolve()
        artist = artists_for(request.user).filter(pk=filters.artist).first()
        if artist is None:
            raise NotFoundError("Xonanda topilmadi.")
        count = send_period_report(actor_from(request), artist, filters.date_from, filters.date_to, targets)
        return Response({"queued": count})


class DeliveryRetryView(APIView):
    permission_classes = [IsAdmin]

    def post(self, request, pk: int):
        delivery = retry(actor_from(request), pk)
        return Response({"id": delivery.pk, "status": delivery.status})


class ReportExportView(APIView):
    throttle_classes = [AuthThrottle]
    throttle_scope = "export"

    def post(self, request):
        data = validated(ExportInput, request)
        file_format = data.pop("format")
        token, name = ReportService.make_link(actor_from(request), ReportFilter(**data), file_format)
        return Response({"path": reverse("report-download", args=[token]), "name": name})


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
