from __future__ import annotations

import hashlib
import hmac
import itertools
import json
import time
from datetime import date, datetime
from datetime import time as clock
from decimal import Decimal
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

import pytest
from django.core.cache import cache
from rest_framework.test import APIClient

from accounts.models import Role, User
from accounts.services import AuthService, UserService
from artists.services import ArtistService
from books.calc import Line, LineKind
from books.models import Account, Order
from books.services import OrderService
from common.actor import Actor
from groups import processing
from groups.models import TelegramGroup
from groups.services import ArtistAdminService
from notifications import telegram
from producers.services import ProducerService

BOT_TOKEN = "123456:TEST-TOKEN"
D = Decimal
DAY = date(2026, 12, 1)
TASHKENT = ZoneInfo("Asia/Tashkent")


@pytest.fixture(autouse=True)
def _environment(settings, tmp_path):
    settings.TELEGRAM_BOT_TOKEN = BOT_TOKEN
    settings.TELEGRAM_BOT_USERNAME = "PayDeskBot"
    settings.WEBAPP_URL = "https://pay.example.uz"
    settings.MEDIA_ROOT = tmp_path
    cache.clear()


@pytest.fixture(autouse=True)
def sent(monkeypatch) -> list[tuple[str, dict]]:
    """Every Telegram API call made during a test. Nothing leaves the machine."""
    calls: list[tuple[str, dict]] = []
    monkeypatch.setattr(telegram, "call", lambda method, data, files=None: calls.append((method, data)) or {})
    return calls


def sign_init_data(telegram_id: int, *, token: str = BOT_TOKEN, auth_date: int | None = None) -> str:
    fields = {
        "auth_date": str(int(time.time()) if auth_date is None else auth_date),
        "query_id": "AAE",
        "signature": "third-party",
        "user": json.dumps({"id": telegram_id, "first_name": "Test"}),
    }
    check = "\n".join(f"{key}={fields[key]}" for key in sorted(fields))
    secret = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
    return urlencode(fields | {"hash": hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()})


@pytest.fixture
def admin(db) -> User:
    return User.objects.create(full_name="Admin", role=Role.ADMIN, is_owner=True, telegram_id=1001)


@pytest.fixture
def actor(admin) -> Actor:
    return Actor(admin, ip="10.0.0.1", source="WEB")


@pytest.fixture
def producer(actor):
    return ProducerService.create(
        actor, full_name="Produser Bir", telegram_id=2001, default_percentage=D("40")
    )


@pytest.fixture
def artist(actor, producer):
    """Shares 60/40 with the producer."""
    return ArtistService.create(actor, full_name="Xonanda Bir", telegram_id=3001, producer=producer)


@pytest.fixture
def other_artist(actor, producer):
    """Shares 50/50 with the same producer."""
    return ArtistService.create(
        actor,
        full_name="Xonanda Ikki",
        telegram_id=3002,
        producer=producer,
        default_artist_percentage=D("50"),
    )


def _manager(actor, artist, name, telegram_id) -> User:
    user = UserService.create(actor, role=Role.MANAGER, full_name=name, telegram_id=telegram_id)
    ArtistAdminService.add(actor, artist, user)
    return user


@pytest.fixture
def manager(actor, artist) -> User:
    return _manager(actor, artist, "Admin Bir", 4001)


@pytest.fixture
def other_manager(actor, other_artist) -> User:
    return _manager(actor, other_artist, "Admin Ikki", 4002)


@pytest.fixture
def group(artist, manager) -> TelegramGroup:
    return TelegramGroup.objects.create(chat_id=-1001, title="Bir guruhi", artist=artist)


@pytest.fixture
def other_group(other_artist, other_manager) -> TelegramGroup:
    return TelegramGroup.objects.create(chat_id=-1002, title="Ikki guruhi", artist=other_artist)


def lines(income="5000000", musicians="1000000", car="300000", currency="UZS") -> list[Line]:
    amounts = [(LineKind.INCOME, income), (LineKind.MUSICIANS, musicians), (LineKind.CAR, car)]
    return [Line(kind, D(amount), currency) for kind, amount in amounts if D(amount)]


@pytest.fixture
def wedding(actor):
    def make(artist, day=DAY, **amounts) -> Order:
        return OrderService.create(actor, artist, day, [("", lines(**amounts))])[0]

    return make


@pytest.fixture
def say():
    """Write a message in a group, as Telegram would deliver it."""
    ids = itertools.count(1)

    def write(group, text, *, sender=None, message_id=None, edited_at=None, day=DAY):
        sender = sender or group.artist.admin_links.first().user
        return processing.process(
            chat_id=group.chat_id,
            chat_title=group.title,
            message_id=message_id or next(ids),
            sender_id=sender.telegram_id,
            text=text,
            sent_at=datetime.combine(day, clock(20), TASHKENT),
            edited_at=edited_at,
        )

    return write


def balance(artist, party="ARTIST", currency="UZS") -> Decimal:
    account = Account.objects.filter(artist=artist, party=party, currency=currency).first()
    return account.balance if account else D(0)


class Client(APIClient):
    """API client signed in as one user, sending a fresh idempotency key unless one is given."""

    keys = itertools.count(1)

    def send(self, path: str, data=None, *, key: str | None = None, **kwargs):
        headers = {"Idempotency-Key": key or f"test-key-{next(self.keys)}"}
        return self.post(f"/api/v1/{path}", data or {}, format=kwargs.pop("format", "json"), headers=headers)

    def read(self, path: str, **params):
        return self.get(f"/api/v1/{path}", params)


@pytest.fixture
def as_user():
    def login(user: User) -> Client:
        client = Client()
        client.credentials(
            HTTP_AUTHORIZATION=f"Bearer {AuthService._open_session(user, 'TEST', Actor(user))}"
        )
        return client

    return login


@pytest.fixture
def admin_api(as_user, admin) -> Client:
    return as_user(admin)


@pytest.fixture
def artist_api(as_user, artist) -> Client:
    return as_user(artist.user)


@pytest.fixture
def producer_api(as_user, producer) -> Client:
    return as_user(producer.user)


@pytest.fixture
def manager_api(as_user, manager) -> Client:
    return as_user(manager)
