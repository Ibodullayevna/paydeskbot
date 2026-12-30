import time
from datetime import timedelta

import pyotp
import pytest
from django.contrib.auth.hashers import make_password
from django.utils import timezone

from accounts.models import AuthSession, Invite, Role, User
from accounts.services import InviteService
from accounts.telegram import InitDataError, verify_init_data
from audit.models import AuditLog
from common.actor import Actor
from common.errors import DomainError, ForbiddenError

from .conftest import Client, sign_init_data


def test_valid_init_data():
    assert verify_init_data(sign_init_data(777)) == 777


def test_forged_expired_and_malformed_init_data():
    good = sign_init_data(777)
    bad = [
        good.replace("777", "778"),
        sign_init_data(777, token="999:OTHER"),
        sign_init_data(777, auth_date=int(time.time()) - 3700),
        sign_init_data(777, auth_date=int(time.time()) + 600),
        good + "&auth_date=1",
        good.split("&hash=")[0],
        "",
        "hash=",
        "%%%",
    ]
    for data in bad:
        with pytest.raises(InitDataError):
            verify_init_data(data)


def test_missing_bot_token_never_validates(settings):
    settings.TELEGRAM_BOT_TOKEN = ""
    with pytest.raises(InitDataError):
        verify_init_data(sign_init_data(777, token=""))


def test_telegram_login_and_logout(artist):
    client = Client()
    response = client.send("auth/telegram", {"init_data": sign_init_data(3001)})
    assert response.status_code == 200
    assert response.json()["user"]["role"] == "ARTIST"
    token = response.json()["token"]
    assert not AuthSession.objects.filter(token_hash=token).exists()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
    assert client.read("auth/me").json()["artist_id"] == artist.pk
    assert client.send("auth/logout").status_code == 204
    assert client.read("auth/me").status_code == 401


def test_unknown_or_inactive_user_is_refused(artist):
    client = Client()
    assert (
        client.send("auth/telegram", {"init_data": sign_init_data(9999)}).json()["code"] == "not_registered"
    )
    User.objects.filter(pk=artist.user_id).update(is_active=False)
    assert client.send("auth/telegram", {"init_data": sign_init_data(3001)}).status_code == 401


def test_expired_session(artist_api):
    AuthSession.objects.update(expires_at=timezone.now() - timedelta(seconds=1))
    assert artist_api.read("dashboard").status_code == 401


def test_deactivation_ends_sessions(admin_api, artist_api, artist):
    assert artist_api.read("dashboard").status_code == 200
    admin_api.patch(f"/api/v1/artists/{artist.pk}", {"is_active": False}, format="json")
    assert artist_api.read("dashboard").status_code == 401


@pytest.fixture
def secured(admin) -> User:
    admin.username, admin.password = "boss", make_password("correct horse battery")
    admin.totp_secret, admin.totp_enabled = pyotp.random_base32(), True
    admin.save()
    return admin


def test_password_login_needs_password_and_code(secured):
    client = Client()
    code = pyotp.TOTP(secured.totp_secret).now()
    good = {"username": "BOSS", "password": "correct horse battery", "totp_code": code}
    assert client.send("auth/login", good | {"password": "wrong"}).status_code == 401
    wrong_code = f"{(int(code) + 1) % 1000000:06d}"
    assert client.send("auth/login", good | {"totp_code": wrong_code}).status_code == 401
    assert client.send("auth/login", good).status_code == 200
    assert client.send("auth/login", good).status_code == 401, "a used code must not work again"


def test_password_login_is_refused_without_two_factor(secured):
    User.objects.filter(pk=secured.pk).update(totp_enabled=False)
    body = {"username": "boss", "password": "correct horse battery", "totp_code": "000000"}
    assert Client().send("auth/login", body).status_code == 401


def test_telegram_login_asks_admin_for_code(secured):
    client = Client()
    body = {"init_data": sign_init_data(1001)}
    assert client.send("auth/telegram", body).json()["code"] == "totp_required"
    body["totp_code"] = pyotp.TOTP(secured.totp_secret).now()
    assert client.send("auth/telegram", body).status_code == 200


def test_totp_enrolment(admin_api, admin):
    setup = admin_api.send("auth/totp/setup").json()
    assert setup["qr"].startswith("data:image/svg+xml")
    assert admin_api.send("auth/totp/enable", {"code": "abc"}).status_code == 400
    code = pyotp.TOTP(setup["secret"]).now()
    assert admin_api.send("auth/totp/enable", {"code": code}).json()["totp_enabled"] is True


def test_login_attempts_are_limited(db):
    client = Client()
    codes = [client.send("auth/telegram", {"init_data": "x=1"}).status_code for _ in range(16)]
    assert codes[0] == 401
    assert codes[-1] == 429


def test_weak_password_is_refused(admin_api):
    response = admin_api.send("auth/password", {"username": "boss", "password": "123456789012"})
    assert response.status_code == 400


def test_invite_links_telegram_once(actor, artist):
    User.objects.filter(pk=artist.user_id).update(telegram_id=None)
    link, _ = InviteService.create(actor, artist.user)
    token = link.split("start=inv_")[1]
    assert len(link.split("start=")[1]) <= 64, "Telegram limits the start parameter to 64 characters"
    assert not Invite.objects.filter(token_hash=token).exists()
    assert InviteService.redeem(token, 5555).pk == artist.user_id
    with pytest.raises(DomainError):
        InviteService.redeem(token, 6666)
    assert User.objects.get(pk=artist.user_id).telegram_id == 5555


def test_expired_invite(actor, artist):
    link, invite = InviteService.create(actor, artist.user)
    Invite.objects.update(expires_at=timezone.now())
    with pytest.raises(DomainError):
        InviteService.redeem(link.split("inv_")[1], 5555)


def test_only_owner_manages_admins(admin_api, as_user, actor, admin):
    created = admin_api.send("users", {"full_name": "Ikkinchi admin", "telegram_id": 1002, "role": "ADMIN"})
    assert created.status_code == 201
    second = User.objects.get(telegram_id=1002)
    assert second.role == Role.ADMIN and not second.is_owner
    api = as_user(second)
    assert api.send("users", {"full_name": "Uchinchi", "role": "ADMIN"}).status_code == 403
    assert api.send("users", {"full_name": "Guruh admini"}).json()["role"] == "MANAGER"
    assert api.patch(f"/api/v1/users/{admin.pk}", {"is_active": False}, format="json").status_code == 403
    with pytest.raises(ForbiddenError):
        InviteService.create(Actor(second), admin)


def test_login_is_audited_with_ip(artist, settings):
    settings.TRUSTED_PROXY_COUNT = 1
    client = Client()
    client.post(
        "/api/v1/auth/telegram",
        {"init_data": sign_init_data(3001)},
        format="json",
        headers={"X-Forwarded-For": "6.6.6.6, 203.0.113.9"},
    )
    entry = AuditLog.objects.filter(action="auth.login").first()
    assert entry.ip == "203.0.113.9", "the client-supplied address must be ignored"
