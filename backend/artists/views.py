from django.http import Http404
from django.shortcuts import get_object_or_404
from rest_framework import serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.viewsets import GenericViewSet

from accounts.models import Role, User
from accounts.serializers import PhoneField, TelegramIdField
from accounts.views import validated
from common.api import AdminWrites, IsAdmin, PercentInput, actor_from
from common.files import private_file_response
from common.scope import artists_for
from groups.services import ArtistAdminService
from producers.models import Producer

from .models import Artist
from .services import ArtistService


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

    group = serializers.SerializerMethodField()
    admins = serializers.SerializerMethodField()
    balances = serializers.SerializerMethodField()

    def get_group(self, artist) -> str | None:
        return artist.group.title if hasattr(artist, "group") else None

    def get_admins(self, artist) -> list[dict]:
        return [{"id": link.user_id, "full_name": link.user.full_name} for link in artist.admin_links.all()]

    def get_balances(self, artist) -> list[dict]:
        return [
            {"party": account.party, "currency": account.currency, "balance": account.balance}
            for account in artist.accounts.all()
        ]

    def to_representation(self, instance):
        data = super().to_representation(instance)
        user = self.context["request"].user
        if not user.is_admin:
            data.pop("note")
        if user.is_manager:  # Admins see the artist's weddings, not how the money is shared.
            for name in ("artist_percentage", "producer_percentage", "balances"):
                data.pop(name)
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
    """List, detail, create, update and photo. Subclassed for producers."""

    scope = staticmethod(artists_for)
    serializer_class = ArtistSerializer
    input_class = ArtistInput
    service = ArtistService
    permission_classes = [AdminWrites]

    def get_queryset(self):
        queryset = self.scope(self.request.user)
        params = self.request.query_params
        if search := params.get("search"):
            queryset = queryset.filter(user__full_name__icontains=search)
        if params.get("active") in {"true", "false"}:
            queryset = queryset.filter(user__is_active=params["active"] == "true")
        if self.service is ArtistService and params.get("producer", "").isdigit():
            queryset = queryset.filter(producer_id=params["producer"])
        if self.service is ArtistService:
            queryset = queryset.prefetch_related("accounts", "admin_links__user")
        return queryset

    def _data(self, profile) -> dict:
        return self.get_serializer(profile).data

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


class ArtistAdminInput(serializers.Serializer):
    user = serializers.PrimaryKeyRelatedField(queryset=User.objects.filter(role=Role.MANAGER))


class ArtistAdminView(APIView):
    """Attach an admin to an artist, or detach them."""

    permission_classes = [IsAdmin]

    def post(self, request, pk: int):
        user = validated(ArtistAdminInput, request)["user"]
        ArtistAdminService.add(actor_from(request), get_object_or_404(Artist, pk=pk), user)
        return Response({"id": user.pk, "full_name": user.full_name}, status=status.HTTP_201_CREATED)

    def delete(self, request, pk: int, user_id: int):
        ArtistAdminService.remove(actor_from(request), get_object_or_404(Artist, pk=pk), user_id)
        return Response(status=status.HTTP_204_NO_CONTENT)
