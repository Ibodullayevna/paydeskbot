from django.db.models import Q
from django.shortcuts import get_object_or_404
from rest_framework import serializers, status
from rest_framework.permissions import SAFE_METHODS, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.viewsets import GenericViewSet

from accounts.serializers import PhoneField
from accounts.views import validated
from artists.models import Artist
from common.api import AmountField, IsAdmin, MoneyOut, PercentInput, actor_from
from common.files import private_file_response
from common.scope import services_for
from finance.selectors import with_money
from settlements.views import hide_other_shares
from transactions.idempotency import idempotent
from transactions.services import TransactionService
from transactions.views import MoneyMoveInput, TransactionSerializer, filter_common

from .models import ServiceStatus, ServiceType
from .services import TRANSITIONS, ServiceWorkflow


class ServiceSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    title = serializers.CharField()
    service_type = serializers.CharField()
    artist = serializers.IntegerField(source="artist_id")
    artist_name = serializers.CharField(source="artist.user.full_name")
    producer = serializers.IntegerField(source="producer_id")
    producer_name = serializers.CharField(source="producer.user.full_name", default=None)
    client_name = serializers.CharField()
    client_phone = serializers.CharField()
    address = serializers.CharField()
    event_date = serializers.DateField()
    event_time = serializers.TimeField(format="%H:%M")
    agreed_amount = MoneyOut()
    received = MoneyOut()
    expense_total = MoneyOut()
    pending_expenses = MoneyOut()
    client_payment_status = serializers.CharField()
    admin_percentage = serializers.CharField()
    artist_percentage = serializers.CharField()
    producer_percentage = serializers.CharField()
    status = serializers.CharField()
    created_at = serializers.DateTimeField()

    def to_representation(self, instance):
        return hide_other_shares(super().to_representation(instance), self.context["request"].user)


class ServiceDetailSerializer(ServiceSerializer):
    cancel_reason = serializers.CharField()
    notes = serializers.CharField()
    attachments = serializers.SerializerMethodField()
    transitions = serializers.SerializerMethodField()

    def get_attachments(self, service) -> list[dict]:
        return [{"id": a.pk, "name": a.name, "size": a.size} for a in service.attachments.all()]

    def get_transitions(self, service) -> list[str]:
        """Moves the signed-in user can make now, so the interface never guesses them."""
        return list(TRANSITIONS.get(service.status, ())) if self.context["request"].user.is_admin else []

    def to_representation(self, instance):
        data = super().to_representation(instance)
        if not self.context["request"].user.is_admin:
            data.pop("notes")
        return data


class ServiceInput(serializers.Serializer):
    title = serializers.CharField(max_length=200)
    service_type = serializers.ChoiceField(choices=ServiceType.choices)
    artist = serializers.PrimaryKeyRelatedField(
        queryset=Artist.objects.select_related("user", "producer__user")
    )
    client_name = serializers.CharField(max_length=150, allow_blank=True, required=False)
    client_phone = PhoneField()
    address = serializers.CharField(max_length=300, allow_blank=True, required=False)
    event_date = serializers.DateField()
    event_time = serializers.TimeField(allow_null=True, required=False)
    agreed_amount = AmountField()
    admin_percentage = PercentInput(required=False)
    artist_percentage = PercentInput(required=False)
    producer_percentage = PercentInput(required=False)
    notes = serializers.CharField(max_length=5000, allow_blank=True, required=False)

    def validate(self, attrs):
        producer = attrs.pop("producer_percentage", None)
        if producer is not None and attrs.get("artist_percentage", 100 - producer) + producer != 100:
            raise serializers.ValidationError(
                {"producer_percentage": "San'atkor va produser ulushlari yig'indisi 100% bo'lishi kerak."}
            )
        if producer is not None:
            attrs.setdefault("artist_percentage", 100 - producer)
        return attrs


class ServiceCreateInput(ServiceInput):
    confirm = serializers.BooleanField(default=True)


class StatusInput(serializers.Serializer):
    status = serializers.ChoiceField(choices=ServiceStatus.choices)
    reason = serializers.CharField(max_length=300, allow_blank=True, required=False)


class ServiceViewSet(GenericViewSet):
    serializer_class = ServiceSerializer

    def get_permissions(self):
        return [IsAuthenticated() if self.request.method in SAFE_METHODS else IsAdmin()]

    def get_queryset(self):
        queryset = with_money(services_for(self.request.user))
        params = self.request.query_params
        if params.get("status"):
            queryset = queryset.filter(status__in=params["status"].split(","))
        if params.get("service_type"):
            queryset = queryset.filter(service_type=params["service_type"])
        if search := params.get("search"):
            queryset = queryset.filter(
                Q(title__icontains=search)
                | Q(client_name__icontains=search)
                | Q(artist__user__full_name__icontains=search)
                | Q(address__icontains=search)
            )
        shared = {key: value for key, value in params.items() if key != "service"}
        return filter_common(queryset, shared, date_field="event_date")

    def _detail(self, pk: int) -> dict:
        service = get_object_or_404(with_money(services_for(self.request.user)), pk=pk)
        return ServiceDetailSerializer(service, context=self.get_serializer_context()).data

    def list(self, request):
        page = self.paginate_queryset(self.get_queryset())
        return self.get_paginated_response(self.get_serializer(page, many=True).data)

    def retrieve(self, request, pk=None):
        return Response(self._detail(pk))

    @idempotent
    def create(self, request):
        service = ServiceWorkflow.create(actor_from(request), **validated(ServiceCreateInput, request))
        return Response(self._detail(service.pk), status=status.HTTP_201_CREATED)

    def partial_update(self, request, pk=None):
        ServiceWorkflow.update(actor_from(request), pk, validated(ServiceInput, request, partial=True))
        return Response(self._detail(pk))

    def change_status(self, request, pk=None):
        data = validated(StatusInput, request)
        ServiceWorkflow.change_status(actor_from(request), pk, data["status"], data.get("reason", ""))
        return Response(self._detail(pk))

    @idempotent
    def income(self, request, pk=None):
        entry = TransactionService.record_income(
            actor_from(request), pk, **validated(MoneyMoveInput, request)
        )
        return Response(TransactionSerializer(entry).data, status=status.HTTP_201_CREATED)

    @idempotent
    def refund(self, request, pk=None):
        entry = TransactionService.record_refund(
            actor_from(request), pk, **validated(MoneyMoveInput, request)
        )
        return Response(TransactionSerializer(entry).data, status=status.HTTP_201_CREATED)


class FileInput(serializers.Serializer):
    file = serializers.FileField()


class AttachmentView(APIView):
    def get_permissions(self):
        return [IsAuthenticated() if self.request.method in SAFE_METHODS else IsAdmin()]

    def _find(self, pk: int, attachment_id: int):
        service = get_object_or_404(services_for(self.request.user), pk=pk)
        return get_object_or_404(service.attachments, pk=attachment_id)

    def get(self, request, pk: int, attachment_id: int):
        return private_file_response(self._find(pk, attachment_id).file)

    def post(self, request, pk: int):
        item = ServiceWorkflow.attach(actor_from(request), pk, validated(FileInput, request)["file"])
        return Response({"id": item.pk, "name": item.name, "size": item.size}, status=status.HTTP_201_CREATED)

    def delete(self, request, pk: int, attachment_id: int):
        ServiceWorkflow.detach(actor_from(request), self._find(pk, attachment_id))
        return Response(status=status.HTTP_204_NO_CONTENT)
