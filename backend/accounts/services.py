from __future__ import annotations

import hashlib
import secrets
import time
from datetime import timedelta
from typing import Any

import pyotp
from django.conf import settings
from django.contrib.auth.hashers import check_password, make_password
from django.contrib.auth.password_validation import validate_password
from django.db import IntegrityError, transaction
from django.utils import timezone

from audit.services import AuditService
from common.actor import Actor
from common.errors import ConflictError, DomainError, ForbiddenError

from .models import AuthSession, Invite, Role, User
from .telegram import verify_init_data

TOTP_STEP = 30


class AuthError(DomainError):
    status = 401
    code = "auth_failed"


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class AuthService:
    @staticmethod
    def login_telegram(init_data: str, totp_code: str | None, actor: Actor) -> tuple[str, User]:
        telegram_id = verify_init_data(init_data)
        user = User.objects.filter(telegram_id=telegram_id, is_active=True).first()
        if user is None:
            raise AuthError(
                "Siz ro'yxatdan o'tmagansiz. Administratordan taklif havolasini so'rang.", "not_registered"
            )
        AuthService._check_second_factor(user, totp_code)
        return AuthService._open_session(user, "TELEGRAM", actor), user

    @staticmethod
    def login_password(username: str, password: str, totp_code: str, actor: Actor) -> tuple[str, User]:
        """Browser sign-in, for administrators with two-factor authentication only."""
        user = User.objects.filter(username__iexact=username, role=Role.ADMIN, is_active=True).first()
        if user is None or not user.has_usable_password() or not user.totp_enabled:
            make_password(password)  # Same cost as a real check, so usernames cannot be probed by timing.
            raise AuthError("Login, parol yoki kod noto'g'ri.")
        if not check_password(password, user.password):
            raise AuthError("Login, parol yoki kod noto'g'ri.")
        if not AuthService._consume_totp(user, totp_code):
            raise AuthError("Login, parol yoki kod noto'g'ri.")
        return AuthService._open_session(user, "PASSWORD", actor), user

    @staticmethod
    def _check_second_factor(user: User, code: str | None) -> None:
        if not user.totp_enabled:
            return
        if not code:
            raise AuthError("Ikki bosqichli tasdiqlash kodini kiriting.", "totp_required")
        if not AuthService._consume_totp(user, code):
            raise AuthError("Tasdiqlash kodi noto'g'ri.", "totp_invalid")

    @staticmethod
    def _consume_totp(user: User, code: str) -> bool:
        """Accept a code once: a step at or below the last used one is a replay."""
        totp = pyotp.TOTP(user.totp_secret)
        current = int(time.time()) // TOTP_STEP
        for step in (current - 1, current, current + 1):
            if secrets.compare_digest(totp.at(step * TOTP_STEP).encode(), code.strip().encode()):
                return bool(
                    User.objects.filter(pk=user.pk, totp_last_step__lt=step).update(totp_last_step=step)
                )
        return False

    @staticmethod
    def _open_session(user: User, method: str, actor: Actor) -> str:
        token = secrets.token_urlsafe(32)
        hours = settings.SESSION_HOURS_ADMIN if user.is_admin else settings.SESSION_HOURS_DEFAULT
        with transaction.atomic():
            AuthSession.objects.create(
                user=user,
                token_hash=_digest(token),
                method=method,
                ip=actor.ip,
                expires_at=timezone.now() + timedelta(hours=hours),
            )
            AuditService.record(
                Actor(user, actor.ip, actor.source), "auth.login", user, new={"method": method}
            )
        return token

    @staticmethod
    def resolve(token: str) -> AuthSession | None:
        return (
            AuthSession.objects.select_related("user")
            .filter(token_hash=_digest(token), expires_at__gt=timezone.now(), user__is_active=True)
            .first()
        )

    @staticmethod
    def set_password(actor: Actor, username: str, password: str) -> None:
        actor.require_admin()
        user = actor.user
        user.username = username
        validate_password(password, user)
        user.set_password(password)
        try:
            with transaction.atomic():
                user.save(update_fields=["username", "password"])
                AuditService.record(actor, "auth.password_set", user, new={"username": username})
        except IntegrityError as exc:
            raise ConflictError("Bu login band.") from exc

    @staticmethod
    def begin_totp(actor: Actor) -> str:
        """Store a fresh secret and return its otpauth URI. It has no effect until confirmed."""
        actor.require_admin()
        user = actor.user
        if user.totp_enabled:
            raise ConflictError("Ikki bosqichli tasdiqlash allaqachon yoqilgan.")
        user.totp_secret = pyotp.random_base32()
        user.save(update_fields=["totp_secret"])
        label = user.username or user.full_name
        return pyotp.TOTP(user.totp_secret).provisioning_uri(name=label, issuer_name="PayDeskBot")

    @staticmethod
    @transaction.atomic
    def enable_totp(actor: Actor, code: str) -> None:
        actor.require_admin()
        user = actor.user
        if user.totp_enabled or not user.totp_secret:
            raise ConflictError("Avval yangi QR kod oling.")
        if not AuthService._consume_totp(user, code):
            raise DomainError("Tasdiqlash kodi noto'g'ri.", "totp_invalid")
        User.objects.filter(pk=user.pk).update(totp_enabled=True)
        AuditService.record(actor, "auth.totp_enabled", user)

    @staticmethod
    @transaction.atomic
    def disable_totp(actor: Actor, code: str) -> None:
        actor.require_admin()
        user = actor.user
        if not user.totp_enabled or not AuthService._consume_totp(user, code):
            raise DomainError("Tasdiqlash kodi noto'g'ri.", "totp_invalid")
        User.objects.filter(pk=user.pk).update(totp_enabled=False, totp_secret="")
        AuditService.record(actor, "auth.totp_disabled", user)


class UserService:
    EDITABLE = ("full_name", "phone", "is_active", "can_submit_expenses", "can_export_reports", "telegram_id")

    @staticmethod
    def require_manageable(actor: Actor, target: User) -> None:
        actor.require_admin()
        if target.is_admin and target.pk != actor.user.pk and not actor.user.is_owner:
            raise ForbiddenError("Administratorlarni faqat tizim egasi boshqaradi.")

    @staticmethod
    @transaction.atomic
    def create(
        actor: Actor, *, role: str, full_name: str, phone: str = "", telegram_id: int | None = None
    ) -> User:
        actor.require_admin()
        if role == Role.ADMIN and not actor.user.is_owner:
            raise ForbiddenError("Yangi administratorni faqat tizim egasi qo'sha oladi.")
        user = User(role=role, full_name=full_name, phone=phone, telegram_id=telegram_id)
        user.set_unusable_password()
        UserService._save(user)
        AuditService.record(
            actor,
            "user.created",
            user,
            new={"full_name": full_name, "phone": phone, "role": role, "telegram_id": telegram_id},
        )
        return user

    @staticmethod
    @transaction.atomic
    def update(actor: Actor, target: User, changes: dict[str, Any]) -> User:
        target = User.objects.select_for_update().get(pk=target.pk)
        UserService.require_manageable(actor, target)
        changes = {key: value for key, value in changes.items() if key in UserService.EDITABLE}
        if changes.get("is_active") is False and (target.pk == actor.user.pk or target.is_owner):
            raise ConflictError("O'zingizni yoki tizim egasini o'chirib bo'lmaydi.")
        old = {key: getattr(target, key) for key in changes}
        for key, value in changes.items():
            setattr(target, key, value)
        if "telegram_id" in changes and changes["telegram_id"] != old["telegram_id"]:
            target.bot_blocked = False
            target.sessions.all().delete()
        UserService._save(target)
        if not target.is_active:
            target.sessions.all().delete()
        AuditService.record_change(actor, "user.updated", target, old, changes)
        return target

    @staticmethod
    def _save(user: User) -> None:
        try:
            with transaction.atomic():
                user.save()
        except IntegrityError as exc:
            raise ConflictError("Bu Telegram ID boshqa foydalanuvchiga biriktirilgan.") from exc


class InviteService:
    @staticmethod
    @transaction.atomic
    def create(actor: Actor, target: User) -> tuple[str, Invite]:
        UserService.require_manageable(actor, target)
        if not settings.TELEGRAM_BOT_USERNAME:
            raise ConflictError("TELEGRAM_BOT_USERNAME sozlanmagan.")
        if not target.is_active:
            raise ConflictError("Foydalanuvchi faol emas.")
        target.invites.filter(used_at=None).delete()
        token = secrets.token_urlsafe(24)
        invite = Invite.objects.create(
            user=target,
            token_hash=_digest(token),
            created_by=actor.user,
            expires_at=timezone.now() + timedelta(hours=settings.INVITE_HOURS),
        )
        AuditService.record(actor, "user.invited", target)
        return f"https://t.me/{settings.TELEGRAM_BOT_USERNAME}?start=inv_{token}", invite

    @staticmethod
    @transaction.atomic
    def redeem(token: str, telegram_id: int) -> User:
        invite = (
            Invite.objects.select_for_update()
            .filter(
                token_hash=_digest(token), used_at=None, expires_at__gt=timezone.now(), user__is_active=True
            )
            .first()
        )
        if invite is None:
            raise DomainError(
                "Taklif havolasi eskirgan yoki ishlatilgan. Administratordan yangisini so'rang.",
                "invite_invalid",
            )
        if User.objects.filter(telegram_id=telegram_id).exclude(pk=invite.user_id).exists():
            raise ConflictError("Bu Telegram akkaunt boshqa foydalanuvchiga biriktirilgan.")
        user = User.objects.select_for_update().get(pk=invite.user_id)
        old = {"telegram_id": user.telegram_id}
        user.telegram_id = telegram_id
        user.bot_blocked = False
        UserService._save(user)
        user.sessions.all().delete()
        invite.used_at = timezone.now()
        invite.save(update_fields=["used_at", "updated_at"])
        AuditService.record_change(
            Actor(user, source="BOT"), "user.telegram_linked", user, old, {"telegram_id": telegram_id}
        )
        return user
