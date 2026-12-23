from rest_framework import serializers

from accounts.serializers import PhoneField, TelegramIdField
from artists.views import ProfileSerializer, ProfileViewSet
from common.api import PercentInput
from common.scope import producers_for

from .services import ProducerService


class ProducerSerializer(ProfileSerializer):
    default_percentage = serializers.CharField()
    artists = serializers.SerializerMethodField()
    note = serializers.CharField()

    def get_artists(self, producer) -> list[dict]:
        return [
            {"id": artist.pk, "full_name": artist.user.full_name}
            for artist in producer.artists.select_related("user")
        ]

    def to_representation(self, instance):
        data = super().to_representation(instance)
        if not self.context["request"].user.is_admin:
            data.pop("note")
        return data


class ProducerInput(serializers.Serializer):
    full_name = serializers.CharField(max_length=150)
    phone = PhoneField()
    telegram_id = TelegramIdField()
    is_active = serializers.BooleanField(required=False)
    default_percentage = PercentInput(required=False)
    note = serializers.CharField(max_length=2000, allow_blank=True, required=False)


class ProducerViewSet(ProfileViewSet):
    scope = staticmethod(producers_for)
    serializer_class = ProducerSerializer
    input_class = ProducerInput
    service = ProducerService
    money_field = "producer_id"
