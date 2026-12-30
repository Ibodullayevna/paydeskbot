from __future__ import annotations

from django.db import transaction

from accounts.models import User
from artists.models import Artist
from audit.services import AuditService
from common.actor import SYSTEM, Actor
from common.errors import ConflictError, NotFoundError
from notifications.services import NotificationService

from .models import ArtistAdmin, TelegramGroup


class GroupService:
    @staticmethod
    @transaction.atomic
    def membership_changed(chat_id: int, title: str, *, is_member: bool, is_admin: bool) -> TelegramGroup:
        """The bot was added, promoted, demoted or removed."""
        group, created = TelegramGroup.objects.get_or_create(chat_id=chat_id, defaults={"title": title[:255]})
        joined = is_member and (created or not group.is_member)
        group.title, group.is_member, group.is_admin = title[:255], is_member, is_admin
        group.save()
        if joined and group.artist_id is None:
            NotificationService.group_added(group.title)
        return group

    @staticmethod
    @transaction.atomic
    def migrated(old_chat_id: int, new_chat_id: int) -> None:
        """Telegram gives a group a new id when it becomes a supergroup."""
        group = TelegramGroup.objects.select_for_update().filter(chat_id=old_chat_id).first()
        if group is None:
            return
        duplicate = TelegramGroup.objects.filter(chat_id=new_chat_id).first()
        if duplicate:
            duplicate.messages.update(group=group)
            group.is_member, group.is_admin = duplicate.is_member, duplicate.is_admin
            group.artist = group.artist or duplicate.artist
            duplicate.delete()
        group.chat_id = new_chat_id
        group.save()
        AuditService.record(
            SYSTEM, "group.migrated", group, old={"chat_id": old_chat_id}, new={"chat_id": new_chat_id}
        )

    @staticmethod
    @transaction.atomic
    def link(actor: Actor, group_id: int, artist: Artist | None) -> TelegramGroup:
        actor.require_admin()
        group = TelegramGroup.objects.select_for_update().filter(pk=group_id).first()
        if group is None:
            raise NotFoundError("Guruh topilmadi.")
        if artist and TelegramGroup.objects.filter(artist=artist).exclude(pk=group.pk).exists():
            raise ConflictError(f"{artist} boshqa guruhga biriktirilgan. Avval o'sha guruhni ajrating.")
        old = {"artist": group.artist}
        group.artist = artist
        group.save()
        AuditService.record_change(actor, "group.linked", group, old, {"artist": artist})
        return group


class ArtistAdminService:
    @staticmethod
    @transaction.atomic
    def add(actor: Actor, artist: Artist, user: User) -> ArtistAdmin:
        actor.require_admin()
        if not user.is_manager or not user.is_active:
            raise ConflictError("Faqat faol “Admin” rolidagi odamni biriktirish mumkin.")
        link, created = ArtistAdmin.objects.get_or_create(artist=artist, user=user)
        if created:
            AuditService.record(actor, "artist.admin_added", artist, new={"admin": user})
        return link

    @staticmethod
    @transaction.atomic
    def remove(actor: Actor, artist: Artist, user_id: int) -> None:
        actor.require_admin()
        link = ArtistAdmin.objects.select_related("user").filter(artist=artist, user_id=user_id).first()
        if link is None:
            raise NotFoundError("Bu odam xonandaning admini emas.")
        user = link.user
        link.delete()
        AuditService.record(actor, "artist.admin_removed", artist, old={"admin": user})
