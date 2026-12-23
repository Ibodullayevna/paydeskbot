from django.http import Http404
from rest_framework import serializers, status
from rest_framework.permissions import SAFE_METHODS, IsAuthenticated
from rest_framework.response import Response
from rest_framework.viewsets import GenericViewSet

from accounts.serializers import PhoneField, TelegramIdField
from accounts.views import validated
from common.api import IsAdmin, MoneyOut, PercentInput, actor_from
from common.files import private_file_response
from common.scope import artists_for
from finance.selectors import money_summary
from producers.models import Producer

from .services import ArtistService


class MoneySummarySerializer(serializers.Serializer):
    income = MoneyOut()
    expenses = MoneyOut()
    net_profit = MoneyOut()
    commission = MoneyOut(required=False)
    due = MoneyOut()
    paid = MoneyOut()
    remaining = MoneyOut()
    overpaid = MoneyOut()


class ProfileSerializer(serializers.Serializer):
    """Fields shared by artist and producer profiles."""

    id = serializers.IntegerField()
    user_id = serializers.IntegerField()
    full_name = serializers.CharField(source="user.full_name")
    phone = serializers.CharField(source="user.phone")
    telegram_id = serializers.IntegerField(source="user.telegram_id")
    is_active = serializers.BooleanField(source="user.is_active")
    has_photo = serializers.SerializerMethodField()

    def get_has_photo(self, obj) -> bool:
        return bool(obj.photo)


class ArtistSerializer(ProfileSerializer):
    producer = serializers.IntegerField(source="producer_id")
    producer_name = serializers.CharField(source="producer.user.full_name", default=None)
    artist_percentage = serializers.CharField(source="default_artist_percentage")
    producer_percentage = serializers.CharField(source="default_producer_percentage")
    note = serializers.CharField()

    def to_representation(self, instance):
        data = super().to_representation(instance)
        user = self.context["request"].user
        if not user.is_admin:
            data.pop("note")
            data.pop("producer_percentage" if user.is_artist else "artist_percentage")
        return data


class ArtistInput(serializers.Serializer):
    full_name = serializers.CharField(max_length=150)
    phone = PhoneField()
    telegram_id = TelegramIdField()
    is_active = serializers.BooleanField(required=False)
    producer = serializers.PrimaryKeyRelatedField(
        queryset=Producer.objects.all(), allow_null=True, required=False
    )
    artist_percentage = PercentInput(source="default_artist_percentage", required=False)
    note = serializers.CharField(max_length=2000, allow_blank=True, required=False)


class PhotoInput(serializers.Serializer):
    file = serializers.FileField()


class ProfileViewSet(GenericViewSet):
    """List, detail with money totals, create, update and photo. Subclassed for producers."""

    scope = staticmethod(artists_for)
    serializer_class = ArtistSerializer
    input_class = ArtistInput
    service = ArtistService
    money_field = "artist_id"

    def get_permissions(self):
        return [IsAuthenticated() if self.request.method in SAFE_METHODS else IsAdmin()]

    def get_queryset(self):
        queryset = self.scope(self.request.user)
        params = self.request.query_params
        if search := params.get("search"):
            queryset = queryset.filter(user__full_name__icontains=search)
        if params.get("active") in {"true", "false"}:
            queryset = queryset.filter(user__is_active=params["active"] == "true")
        if self.money_field == "artist_id" and params.get("producer", "").isdigit():
            queryset = queryset.filter(producer_id=params["producer"])
        return queryset

    def _data(self, profile) -> dict:
        summary = money_summary(self.request.user, **{self.money_field: profile.pk})
        return self.get_serializer(profile).data | {"money": MoneySummarySerializer(summary).data}

    def list(self, request):
        page = self.paginate_queryset(self.get_queryset())
        return self.get_paginated_response([self._data(profile) for profile in page])

    def retrieve(self, request, pk=None):
        return Response(self._data(self.get_object()))

    def create(self, request):
        data = validated(self.input_class, request)
        data.pop("is_active", None)
        profile = self.service.create(actor_from(request), **data)
        return Response(self._data(profile), status=status.HTTP_201_CREATED)

    def partial_update(self, request, pk=None):
        data = validated(self.input_class, request, partial=True)
        return Response(self._data(self.service.update(actor_from(request), self.get_object(), data)))

    def photo(self, request, pk=None):
        profile = self.get_object()
        if request.method == "GET":
            if not profile.photo:
                raise Http404
            return private_file_response(profile.photo)
        ArtistService.set_photo(actor_from(request), profile, validated(PhotoInput, request)["file"])
        return Response(self._data(profile))
