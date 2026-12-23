from __future__ import annotations

import hashlib
import hmac
import itertools
import json
import time
from datetime import date
from decimal import Decimal
from urllib.parse import urlencode

import pytest
from django.core.cache import cache
from rest_framework.test import APIClient

from accounts.models import Role, User
from accounts.services import AuthService
from artists.services import ArtistService
from common.actor import Actor
from expenses.services import ExpenseService
from notifications import telegram
from producers.services import ProducerService
from services.services import ServiceWorkflow
from settlements.services import SettlementService
from transactions.services import TransactionService

BOT_TOKEN = "123456:TEST-TOKEN"
D = Decimal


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
    return ArtistService.create(actor, full_name="San'atkor Bir", telegram_id=3001, producer=producer)


@pytest.fixture
def other_artist(actor):
    other = ProducerService.create(actor, full_name="Produser Ikki", telegram_id=2002)
    return ArtistService.create(actor, full_name="San'atkor Ikki", telegram_id=3002, producer=other)


@pytest.fixture
def make_service(actor):
    def make(artist, *, amount="10000000", income="10000000", expenses=(), complete=True, **fields):
        fields = {"title": "To'y", "service_type": "WEDDING", "event_date": date(2026, 12, 1)} | fields
        service = ServiceWorkflow.create(actor, artist=artist, agreed_amount=D(amount), **fields)
        if income:
            TransactionService.record_income(
                actor, service.pk, amount=D(income), method="CASH", occurred_on=date(2026, 12, 1)
            )
        for category, value in expenses:
            ExpenseService.submit(
                actor,
                service.pk,
                title=category.title(),
                category=category,
                amount=D(value),
                spent_on=date(2026, 12, 1),
                approve=True,
            )
        if complete:
            ServiceWorkflow.change_status(actor, service.pk, "COMPLETED")
        service.refresh_from_db()
        return service

    return make


SPEC_EXPENSES = (("TRANSPORT", "500000"), ("FOOD", "200000"), ("MUSICIANS", "800000"), ("OTHER", "500000"))


@pytest.fixture
def spec_service(make_service, artist):
    """The worked example from the specification, ready to be settled."""
    return make_service(artist, expenses=SPEC_EXPENSES)


@pytest.fixture
def settled(actor, spec_service):
    SettlementService.submit(actor, spec_service.pk)
    SettlementService.approve(actor, spec_service.pk)
    spec_service.refresh_from_db()
    return spec_service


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
