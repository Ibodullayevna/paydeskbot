from django.core.validators import RegexValidator
from rest_framework import serializers

from .models import Role, User

phone_validator = RegexValidator(r"^\+?\d{7,15}$", "Telefon raqamini +998901234567 ko'rinishida kiriting.")


class PhoneField(serializers.CharField):
    def __init__(self, **kwargs):
        kwargs.setdefault("allow_blank", True)
        kwargs.setdefault("required", False)
        super().__init__(max_length=20, **kwargs)

    def to_internal_value(self, data):
        value = super().to_internal_value(data)
        value = "".join(ch for ch in value if ch not in " -()")
        if value:
            phone_validator(value)
        return value


class TelegramIdField(serializers.IntegerField):
    def __init__(self, **kwargs):
        super().__init__(min_value=1, max_value=2**52, allow_null=True, required=False, **kwargs)


class TelegramLoginInput(serializers.Serializer):
    init_data = serializers.CharField(max_length=8192)
    totp_code = serializers.CharField(max_length=6, required=False, allow_blank=True)


class PasswordLoginInput(serializers.Serializer):
    username = serializers.CharField(max_length=50)
    password = serializers.CharField(max_length=128, trim_whitespace=False)
    totp_code = serializers.CharField(max_length=6)


class PasswordInput(serializers.Serializer):
    username = serializers.RegexField(r"^[A-Za-z0-9_.-]{3,50}$")
    password = serializers.CharField(max_length=128, trim_whitespace=False)


class CodeInput(serializers.Serializer):
    code = serializers.RegexField(r"^\d{6}$")


class MeUpdateInput(serializers.Serializer):
    telegram_notifications = serializers.BooleanField()


class UserSerializer(serializers.ModelSerializer):
    artists = serializers.SerializerMethodField()

    def get_artists(self, user: User) -> list[str]:
        """Artists an admin is attached to."""
        return [str(link.artist) for link in user.artist_links.all()]

    class Meta:
        model = User
        fields = [
            "artists",
            "id",
            "full_name",
            "phone",
            "role",
            "telegram_id",
            "is_active",
            "is_owner",
            "can_export_reports",
            "bot_blocked",
            "created_at",
        ]


class MeSerializer(serializers.ModelSerializer):
    artist_id = serializers.SerializerMethodField()
    producer_id = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            "id",
            "full_name",
            "phone",
            "role",
            "telegram_id",
            "username",
            "is_owner",
            "can_export_reports",
            "telegram_notifications",
            "totp_enabled",
            "artist_id",
            "producer_id",
        ]

    def get_artist_id(self, user: User) -> int | None:
        return user.artist.pk if user.is_artist and hasattr(user, "artist") else None

    def get_producer_id(self, user: User) -> int | None:
        return user.producer.pk if user.is_producer and hasattr(user, "producer") else None


class UserCreateInput(serializers.Serializer):
    """Artists and producers are created with their profiles, so only admins and superadmins are created here."""

    full_name = serializers.CharField(max_length=150)
    phone = PhoneField()
    telegram_id = TelegramIdField()
    role = serializers.ChoiceField(choices=[Role.MANAGER, Role.ADMIN], default=Role.MANAGER)


class UserUpdateInput(serializers.Serializer):
    full_name = serializers.CharField(max_length=150, required=False)
    phone = PhoneField()
    telegram_id = TelegramIdField()
    is_active = serializers.BooleanField(required=False)
    can_export_reports = serializers.BooleanField(required=False)
