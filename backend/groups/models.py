from django.conf import settings
from django.db import models

from common.models import TimeStampedModel


class TelegramGroup(TimeStampedModel):
    """A group the bot was added to. It works for an artist only after a superadmin links the two."""

    chat_id = models.BigIntegerField(unique=True)
    title = models.CharField(max_length=255)
    artist = models.OneToOneField(
        "artists.Artist", on_delete=models.PROTECT, null=True, blank=True, related_name="group"
    )
    is_member = models.BooleanField(default=True)
    is_admin = models.BooleanField(default=False, help_text="The bot is an administrator of the group.")

    class Meta:
        ordering = ["title", "id"]

    def __str__(self) -> str:
        return self.title


class ArtistAdmin(models.Model):
    """Allows a person to write calculations for an artist and to see that artist's books."""

    artist = models.ForeignKey("artists.Artist", on_delete=models.CASCADE, related_name="admin_links")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="artist_links")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]
        constraints = [models.UniqueConstraint(fields=["artist", "user"], name="artist_admin_unique")]

    def __str__(self) -> str:
        return f"{self.user} > {self.artist}"


class MessageStatus(models.TextChoices):
    SAVED = "SAVED", "Saqlandi"
    WAITING = "WAITING", "Tasdiq kutilmoqda"
    UNCLEAR = "UNCLEAR", "Tushunarsiz"
    FAILED = "FAILED", "Saqlanmadi"
    DISMISSED = "DISMISSED", "Hisobga olinmadi"


UNRESOLVED = (MessageStatus.WAITING, MessageStatus.UNCLEAR, MessageStatus.FAILED)


class GroupMessage(TimeStampedModel):
    """A calculation read from a group. The unique key makes every Telegram message count once."""

    group = models.ForeignKey(TelegramGroup, on_delete=models.PROTECT, related_name="messages")
    chat_id = models.BigIntegerField()
    message_id = models.BigIntegerField()
    artist = models.ForeignKey("artists.Artist", on_delete=models.PROTECT, null=True, related_name="+")
    sender = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, related_name="+"
    )
    text = models.TextField()
    sent_at = models.DateTimeField()
    edited_at = models.DateTimeField(null=True)
    day = models.DateField(db_index=True)
    status = models.CharField(max_length=10, choices=MessageStatus.choices)
    problem = models.TextField(blank=True, help_text="Why the message is not saved.")
    has_error = models.BooleanField(default=False, help_text="The total written by the admin was wrong.")
    reply = models.TextField(blank=True)
    replied = models.BooleanField(default=False)

    class Meta:
        ordering = ["-sent_at", "-id"]
        constraints = [models.UniqueConstraint(fields=["chat_id", "message_id"], name="group_message_once")]
        indexes = [models.Index(fields=["status", "day"])]

    def __str__(self) -> str:
        return f"{self.group}: {self.text[:60]}"
