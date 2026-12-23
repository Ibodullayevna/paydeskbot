"""Drives the real dispatcher with Telegram updates; only the network session is replaced."""

from __future__ import annotations

import itertools
from datetime import UTC, datetime
from decimal import Decimal as D

import pytest
from aiogram import Bot
from aiogram.client.session.base import BaseSession
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.methods import AnswerCallbackQuery, EditMessageText, SendMessage
from aiogram.types import CallbackQuery, Chat, Message, Update
from aiogram.types import User as TelegramUser
from asgiref.sync import async_to_sync

from accounts.models import User
from accounts.services import InviteService
from bot.app import build_dispatcher
from bot.common import parse_amount
from expenses.models import Expense
from expenses.services import ExpenseService
from transactions.models import Transaction

from .conftest import BOT_TOKEN


class RecordingSession(BaseSession):
    def __init__(self):
        super().__init__()
        self.requests = []

    async def make_request(self, bot, method, timeout=None):
        self.requests.append(method)
        return True

    async def close(self):
        pass

    async def stream_content(self, *args, **kwargs):
        yield b""


class Chatter:
    """One person writing to the bot."""

    ids = itertools.count(1)

    def __init__(self, dispatcher, telegram_id: int):
        self.dispatcher = dispatcher
        self.session = RecordingSession()
        self.bot = Bot(BOT_TOKEN, session=self.session)
        self.person = TelegramUser(id=telegram_id, is_bot=False, first_name="T")
        self.chat = Chat(id=telegram_id, type="private")

    def _message(self, text: str, message_id: int | None = None) -> Message:
        return Message(message_id=message_id or next(self.ids), date=datetime.now(UTC), chat=self.chat,
                       from_user=self.person, text=text)

    def _feed(self, **content) -> str:
        """Returns everything the bot said in answer to this update."""
        self.session.requests.clear()
        async_to_sync(self.dispatcher.feed_update)(self.bot, Update(update_id=next(self.ids), **content))
        kinds = (SendMessage, EditMessageText, AnswerCallbackQuery)
        return "\n".join(r.text or "" for r in self.session.requests if isinstance(r, kinds))

    def say(self, text: str) -> str:
        return self._feed(message=self._message(text))

    def tap(self, data: str, message_id: int = 500) -> str:
        return self._feed(callback_query=CallbackQuery(
            id=str(next(self.ids)), from_user=self.person, chat_instance="1", data=data,
            message=self._message("x", message_id)))

    @property
    def buttons(self) -> list:
        markups = [getattr(r, "reply_markup", None) for r in self.session.requests]
        return [b for m in markups if m for row in m.inline_keyboard for b in row]


@pytest.fixture
def chat(db):
    dispatcher = build_dispatcher(MemoryStorage())
    return lambda telegram_id: Chatter(dispatcher, telegram_id)


def test_start_for_each_role(chat, admin, producer, artist):
    expected = {1001: ("Administrator", "Daromad kiritish"), 2001: ("Produser", "Mening ulushim"),
                3001: ("San'atkor", "Mening balansim")}
    for telegram_id, (role, item) in expected.items():
        person = chat(telegram_id)
        assert role in person.say("/start")
        labels = [b.text for b in person.buttons]
        assert any(item in label for label in labels)
        assert person.buttons[0].web_app.url == "https://pay.example.uz/"


def test_strangers_get_nothing(chat, artist):
    person = chat(999)
    assert "ro'yxatdan o'tmagansiz" in person.say("/start")
    assert "ro'yxatdan o'tmagansiz" in person.tap("menu:dashboard")
    User.objects.filter(telegram_id=3001).update(is_active=False)
    assert "ro'yxatdan o'tmagansiz" in chat(3001).tap("menu:balance")


def test_invite_link(chat, actor, artist):
    User.objects.filter(pk=artist.user_id).update(telegram_id=None)
    link, _ = InviteService.create(actor, artist.user)
    person = chat(7777)
    assert "ulandi" in person.say(f"/start {link.split('start=')[1]}")
    assert User.objects.get(pk=artist.user_id).telegram_id == 7777
    assert "eskirgan" in chat(8888).say(f"/start {link.split('start=')[1]}")


def test_every_section_opens_for_its_roles_only(chat, settled, admin):
    from bot.sections import SECTIONS

    people = {"ADMIN": chat(1001), "PRODUCER": chat(2001), "ARTIST": chat(3001)}
    for name, (_, roles) in SECTIONS.items():
        for role, person in people.items():
            answer = person.tap(f"menu:{name}")
            assert ("mavjud emas" in answer) == (role not in roles), (name, role)


def test_balance_shows_own_share(chat, settled):
    assert "Olishim kerak: 4 320 000 UZS" in chat(3001).tap("menu:balance")
    assert "Olishim kerak: 2 880 000 UZS" in chat(2001).tap("menu:balance")


def test_income_flow_records_once(chat, admin, artist, make_service):
    service = make_service(artist, income=None, complete=False)
    person = chat(1001)
    person.tap("income:start")
    person.tap(f"income:service:{service.pk}")
    assert "butun so'mda" in person.say("o'n million")
    assert "10 000 000 UZS" in person.say("10 000 000")
    assert "Tekshiring" in person.tap("income:method:CASH")
    assert "qayd etildi" in person.tap("income:confirm", 77)
    person.tap("income:confirm", 77)
    entry = Transaction.objects.get(type="INCOME")
    assert (entry.amount, entry.method, entry.created_by) == (D("10000000"), "CASH", admin)


def test_income_flow_is_for_admins(chat, artist):
    assert "administrator" in chat(3001).tap("income:start")


def test_expense_flow_and_approval_from_notification(chat, artist, make_service):
    service = make_service(artist, complete=False)
    person = chat(2001)
    person.tap("expense:start")
    person.tap(f"expense:service:{service.pk}")
    person.tap("expense:category:TRANSPORT")
    person.say("500.000")
    assert "Taksi" in person.say("Taksi")
    assert "tasdig'ini" in person.tap("expense:confirm")
    expense = Expense.objects.get()
    assert (expense.status, expense.amount, expense.title) == ("PENDING", D("500000"), "Taksi")
    assert "administrator" in person.tap(f"exp:ok:{expense.pk}")
    admin_chat = chat(1001)
    assert "Tasdiqlandi" in admin_chat.tap(f"exp:ok:{expense.pk}")
    assert "bajarib bo'lmaydi" in admin_chat.tap(f"exp:no:{expense.pk}")
    expense.refresh_from_db()
    assert expense.status == "APPROVED"


def test_foreign_service_cannot_be_chosen(chat, artist, other_artist, make_service):
    foreign = make_service(other_artist, complete=False)
    person = chat(2001)
    person.tap("expense:start")
    assert "topilmadi" in person.tap(f"expense:service:{foreign.pk}")


def test_report_is_sent_as_document(chat, settled, sent):
    chat(3001).tap("report:pdf:2026-12-01")
    assert sent[-1][0] == "sendDocument"
    assert sent[-1][1]["chat_id"] == 3001


def test_unexpected_errors_are_reported_without_details(chat, admin, monkeypatch, artist, make_service, actor):
    expense = ExpenseService.submit(actor, make_service(artist, complete=False).pk, title="T", category="OTHER",
                                    amount=D(5), spent_on=datetime(2026, 12, 1).date())
    monkeypatch.setattr(ExpenseService, "approve", lambda *a: 1 / 0)
    answer = chat(1001).tap(f"exp:ok:{expense.pk}")
    assert "Xatolik yuz berdi" in answer
    assert "division" not in answer


@pytest.mark.parametrize("text,amount", [
    ("500000", 500000), ("500 000", 500000), ("10.000.000", 10000000), ("1,500,000 so'm", 1500000),
    ("10.5", None), ("1 0", None), ("-5", None), ("0", None), ("", None), (None, None), ("9" * 20, None),
])
def test_amount_parsing(text, amount):
    assert parse_amount(text) == amount
