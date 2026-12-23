from decimal import Decimal as D

import httpx
import pytest

from accounts.models import Role, User
from expenses.services import ExpenseService
from notifications import telegram
from notifications.models import Delivery, Notification
from notifications.services import MAX_ATTEMPTS, NotificationService
from notifications.tasks import deliver_pending
from services.services import ServiceWorkflow
from settlements.services import SettlementService
from transactions.models import Payable
from transactions.services import PaymentService

REAL_CALL = telegram.call


def texts_to(sent, chat_id):
    return [data["text"] for method, data in sent if data.get("chat_id") == chat_id]


def test_messages_follow_role_and_event(
    django_capture_on_commit_callbacks, actor, artist, sent, make_service
):
    with django_capture_on_commit_callbacks(execute=True):
        service = make_service(artist, title="Bahor", event_date=__import__("datetime").date(2026, 12, 25))
        SettlementService.submit(actor, service.pk)
        SettlementService.approve(actor, service.pk)
        payable = Payable.objects.get(party="ARTIST")
        PaymentService.create(
            actor, payable.pk, amount=D("2000000"), method="CASH", paid_on=service.event_date.replace(day=1)
        )
    to_artist, to_producer = texts_to(sent, 3001), texts_to(sent, 2001)
    assert to_artist[0] == "Yangi xizmat qo'shildi: Bahor. Sana: 25-dekabr. Summa: 10 000 000 UZS."
    assert any("ulushingiz: 5 400 000 UZS" in text for text in to_artist)
    assert any("2 000 000 UZS to'lov qayd etildi" in text for text in to_artist)
    assert any("ulushingiz: 3 600 000 UZS" in text for text in to_producer)
    assert not any("5 400 000" in text or "to'lov qayd" in text for text in to_producer)
    assert texts_to(sent, 1001) == [], "the admin who acted is not notified"


def test_expense_request_has_buttons_for_admin(
    django_capture_on_commit_callbacks, artist, producer, make_service, sent
):
    from common.actor import Actor

    service = make_service(artist, complete=False)
    with django_capture_on_commit_callbacks(execute=True):
        expense = ExpenseService.submit(
            Actor(producer.user),
            service.pk,
            title="Transport",
            category="TRANSPORT",
            amount=D("500000"),
            spent_on=service.event_date,
        )
    data = sent[-1][1]
    assert data["chat_id"] == 1001
    assert data["text"].startswith("Yangi xarajat kiritildi: Transport — 500 000 UZS.")
    assert data["reply_markup"]["inline_keyboard"][0][0]["callback_data"] == f"exp:ok:{expense.pk}"


def test_nothing_is_sent_when_the_operation_rolls_back(actor, artist, make_service, sent):
    from django.db import transaction

    service = make_service(artist, complete=False, income=None)
    before = Notification.objects.count()
    with pytest.raises(RuntimeError), transaction.atomic():
        ServiceWorkflow.change_status(actor, service.pk, "CANCELLED", "sabab")
        raise RuntimeError
    assert Notification.objects.count() == before
    assert sent == []


@pytest.fixture
def notification(db) -> Notification:
    user = User.objects.create(full_name="X", role=Role.ADMIN, telegram_id=42)
    NotificationService.send([user], "PAYMENT_RECORDED", "Salom")
    return Notification.objects.get()


def fail_with(monkeypatch, **kwargs):
    def call(*args, **_):
        raise telegram.TelegramError("xato", **kwargs)

    monkeypatch.setattr(telegram, "call", call)


def test_rate_limit_is_respected_then_delivered(monkeypatch, notification, sent):
    original = telegram.call
    fail_with(monkeypatch, retry_after=30)
    assert NotificationService.deliver(notification.pk) == 30
    notification.refresh_from_db()
    assert (notification.delivery, notification.attempts) == (Delivery.PENDING, 1)
    deliver_pending()
    notification.refresh_from_db()
    assert notification.attempts == 1, "not due yet"
    monkeypatch.setattr(telegram, "call", original)
    Notification.objects.update(next_attempt_at=notification.created_at)
    deliver_pending()
    notification.refresh_from_db()
    assert notification.delivery == Delivery.SENT
    assert NotificationService.deliver(notification.pk) is None
    assert len(sent) == 1, "a delivered message is never sent again"


def test_blocked_bot_stops_deliveries(monkeypatch, notification):
    fail_with(monkeypatch, blocked=True)
    assert NotificationService.deliver(notification.pk) is None
    user = User.objects.get(telegram_id=42)
    assert user.bot_blocked
    NotificationService.send([user], "PAYMENT_RECORDED", "Yana")
    assert Notification.objects.first().delivery == Delivery.SKIPPED


def test_gives_up_after_the_last_attempt(monkeypatch, notification):
    fail_with(monkeypatch, retry_after=0)
    Notification.objects.update(attempts=MAX_ATTEMPTS - 1)
    assert NotificationService.deliver(notification.pk) is None
    notification.refresh_from_db()
    assert notification.delivery == Delivery.FAILED


@pytest.mark.parametrize(
    "status,body,retry_after,blocked",
    [
        (
            429,
            {"ok": False, "error_code": 429, "description": "Too Many", "parameters": {"retry_after": 7}},
            7,
            False,
        ),
        (502, {"ok": False, "error_code": 502, "description": "Bad Gateway"}, 0, False),
        (403, {"ok": False, "error_code": 403, "description": "bot was blocked"}, None, True),
        (400, {"ok": False, "error_code": 400, "description": "chat not found"}, None, True),
        (400, {"ok": False, "error_code": 400, "description": "message is too long"}, None, False),
    ],
)
def test_telegram_errors_are_classified(monkeypatch, status, body, retry_after, blocked):
    monkeypatch.setattr(httpx, "post", lambda url, **kw: httpx.Response(status, json=body))
    with pytest.raises(telegram.TelegramError) as error:
        REAL_CALL("sendMessage", {})
    assert (error.value.retry_after, error.value.blocked) == (retry_after, blocked)


def test_network_error_does_not_leak_the_token(monkeypatch):
    def post(url, **kwargs):
        raise httpx.ConnectError(f"cannot reach {url}")

    monkeypatch.setattr(httpx, "post", post)
    with pytest.raises(telegram.TelegramError) as error:
        REAL_CALL("sendMessage", {})
    assert "TEST-TOKEN" not in str(error.value)
    assert error.value.retry_after == 0


def test_unread_counter(artist_api, artist, make_service):
    make_service(artist)
    assert artist_api.read("notifications/unread").json()["unread"] == 2
    assert artist_api.send("notifications/unread").json()["unread"] == 0
