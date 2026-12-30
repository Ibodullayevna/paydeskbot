from __future__ import annotations

from typing import Any

from django.core.files.uploadedfile import UploadedFile
from django.db import transaction

from accounts.models import Role
from accounts.services import UserService
from audit.services import AuditService
from common.actor import Actor
from common.errors import ConflictError
from common.files import store_name, validate_upload
from common.money import HUNDRED, format_money
from common.percentages import validate_split
from producers.models import Producer
from producers.services import USER_FIELDS

from .models import Artist


class ArtistService:
    @staticmethod
    @transaction.atomic
    def create(
        actor: Actor, *, full_name: str, phone: str = "", telegram_id: int | None = None, **profile: Any
    ) -> Artist:
        if "producer" not in profile and Producer.objects.filter(user__is_active=True).count() == 1:
            profile["producer"] = Producer.objects.get(user__is_active=True)
        user = UserService.create(
            actor, role=Role.ARTIST, full_name=full_name, phone=phone, telegram_id=telegram_id
        )
        artist = Artist(user=user, **profile)
        if "default_artist_percentage" not in profile and artist.producer:
            artist.default_artist_percentage = HUNDRED - artist.producer.default_percentage
        ArtistService._complete_split(artist)
        artist.save()
        AuditService.record(actor, "artist.created", artist, new=ArtistService._audited(artist))
        return artist

    @staticmethod
    @transaction.atomic
    def update(actor: Actor, artist: Artist, changes: dict[str, Any]) -> Artist:
        """Changes the standing agreement. Existing weddings keep the percentages they were created with."""
        actor.require_admin()
        artist = (
            Artist.objects.select_for_update(of=("self",))
            .select_related("user", "producer__user")
            .get(pk=artist.pk)
        )
        account = {key: changes.pop(key) for key in USER_FIELDS if key in changes}
        if account:
            artist.user = UserService.update(actor, artist.user, account)
        before = ArtistService._audited(artist)
        if "producer" in changes and changes["producer"] != artist.producer:
            ArtistService._require_settled_producer(artist)
        for key, value in changes.items():
            setattr(artist, key, value)
        ArtistService._complete_split(artist)
        artist.save()
        AuditService.record_change(actor, "artist.updated", artist, before, ArtistService._audited(artist))
        return artist

    @staticmethod
    @transaction.atomic
    def set_photo(actor: Actor, profile: Artist | Producer, upload: UploadedFile) -> None:
        """Shared by artists and producers."""
        actor.require_admin()
        upload.name = store_name("", validate_upload(upload, images_only=True)).lstrip("/")
        previous = profile.photo.name
        storage = profile.photo.storage
        profile.photo = upload
        profile.save(update_fields=["photo", "updated_at"])
        AuditService.record(actor, f"{profile._meta.model_name}.photo_changed", profile)
        if previous:
            transaction.on_commit(lambda: storage.delete(previous))

    @staticmethod
    def _require_settled_producer(artist: Artist) -> None:
        """The producer balance belongs to whoever is the producer, so it must not pass to another person."""
        for account in artist.accounts.filter(party="PRODUCER").exclude(balance=0):
            raise ConflictError(
                f"Produser balansida {format_money(account.balance, account.currency)} bor. "
                "Produserni almashtirishdan oldin balansni nolga keltiring."
            )

    @staticmethod
    def _complete_split(artist: Artist) -> None:
        if artist.producer is None:
            artist.default_artist_percentage = HUNDRED
        elif not artist.producer.user.is_active:
            raise ConflictError("Produser faol emas.")
        artist.default_producer_percentage = HUNDRED - artist.default_artist_percentage
        validate_split(artist.default_artist_percentage, artist.default_producer_percentage)

    @staticmethod
    def _audited(artist: Artist) -> dict[str, Any]:
        return {
            "producer": artist.producer,
            "default_artist_percentage": artist.default_artist_percentage,
            "default_producer_percentage": artist.default_producer_percentage,
            "note": artist.note,
        }
