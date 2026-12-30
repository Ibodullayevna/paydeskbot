from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.db import models
from django.db.models import Q
from django.db.models.functions import Lower

from common.models import TimeStampedModel


class Role(models.TextChoices):
    ADMIN = "ADMIN", "Superadmin"
    MANAGER = "MANAGER", "Admin"
    PRODUCER = "PRODUCER", "Produser"
    ARTIST = "ARTIST", "Xonanda"


class UserManager(BaseUserManager["User"]):
    pass


class User(AbstractBaseUser):
    """A person in the system. People are identified by Telegram ID; only admins may use a password."""

    username = models.CharField(max_length=50, unique=True, null=True, blank=True)
    telegram_id = models.BigIntegerField(unique=True, null=True, blank=True)
    full_name = models.CharField(max_length=150)
    phone = models.CharField(max_length=20, blank=True)
    role = models.CharField(max_length=10, choices=Role.choices)
    is_active = models.BooleanField(default=True)
    is_owner = models.BooleanField(default=False, help_text="Owners may manage other administrators.")
    can_submit_expenses = models.BooleanField(default=True)
    can_export_reports = models.BooleanField(default=True)
    telegram_notifications = models.BooleanField(default=True)
    bot_blocked = models.BooleanField(default=False)
    totp_secret = models.CharField(max_length=64, blank=True)
    totp_enabled = models.BooleanField(default=False)
    totp_last_step = models.BigIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    objects = UserManager()

    USERNAME_FIELD = "username"
    REQUIRED_FIELDS = ["full_name"]

    class Meta:
        ordering = ["full_name", "id"]
        constraints = [
            models.UniqueConstraint(Lower("username"), name="user_username_ci_unique"),
            models.CheckConstraint(
                condition=Q(is_owner=False) | Q(role=Role.ADMIN), name="user_owner_is_admin"
            ),
        ]

    def __str__(self) -> str:
        return self.full_name

    @property
    def is_admin(self) -> bool:
        return self.role == Role.ADMIN

    @property
    def is_manager(self) -> bool:
        """An admin of particular artists: writes calculations in their groups."""
        return self.role == Role.MANAGER

    @property
    def is_producer(self) -> bool:
        return self.role == Role.PRODUCER

    @property
    def is_artist(self) -> bool:
        return self.role == Role.ARTIST


class AuthSession(models.Model):
    """A signed-in client. Only the hash of the bearer token is stored."""

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="sessions")
    token_hash = models.CharField(max_length=64, unique=True)
    method = models.CharField(max_length=10)
    ip = models.GenericIPAddressField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField(db_index=True)

    def __str__(self) -> str:
        return f"{self.user_id}:{self.method}"


class Invite(TimeStampedModel):
    """A one-time link that attaches a Telegram account to an existing user."""

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="invites")
    token_hash = models.CharField(max_length=64, unique=True)
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name="+")

    def __str__(self) -> str:
        return f"invite:{self.user_id}"
