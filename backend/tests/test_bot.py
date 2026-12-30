"""Drives the real dispatcher with Telegram updates; only the network session is replaced."""

from __future__ import annotations

import itertools
from datetime import UTC, datetime

import pytest
from aiogram import Bot
from aiogram.client.session.base import BaseSession
from aiogram.methods import AnswerCallbackQuery, EditMessageText, SendMessage
from aiogram.types import CallbackQuery, Chat, ChatMemberMember, ChatMemberUpdated, Message, Update
from aiogram.types import User as TelegramUser
from asgiref.sync import async_to_sync

from accounts.services import InviteService
from books.models import Order
from books.services import OrderService
from bot.app import build_dispatcher
from groups.models import TelegramGroup
from notifications.models import Notification

from .conftest import BOT_TOKEN, balance
from .test_groups import RIGHT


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
    """One person writing in one chat. A new instance is a freshly started bot."""

    ids = itertools.count(1)

    def __init__(self, telegram_id: int, chat_id: int | None = None, title: str = "Guruh"):
        self.dispatcher = build_dispatcher()
        self.session = RecordingSession()
        self.bot = Bot(BOT_TOKEN, session=self.session)
        self.person = TelegramUser(id=telegram_id, is_bot=False, first_name="T")
        self.chat = Chat(id=chat_id or telegram_id, type="supergroup" if chat_id else "private", title=title)

    def message(self, text: str, message_id: int | None = None, **fields) -> Message:
        return Message(
            message_id=message_id or next(self.ids),
            date=datetime.now(UTC),
            chat=self.chat,
            from_user=self.person,
            text=text,
            **fields,
        )

    def feed(self, **content) -> str:
        """Returns everything the bot said in answer to this update."""
        self.session.requests.clear()
        async_to_sync(self.dispatcher.feed_update)(self.bot, Update(update_id=next(self.ids), **content))
        kinds = (SendMessage, EditMessageText, AnswerCallbackQuery)
        return "\n".join(r.text or "" for r in self.session.requests if isinstance(r, kinds))

    def say(self, text: str, message_id: int | None = None) -> str:
        return self.feed(message=self.message(text, message_id))

    def press(self, label: str, *, reply_to: Message | None = None) -> str:
        sent = [r for r in self.session.requests if isinstance(r, SendMessage)][-1]
        buttons = [button for row in sent.reply_markup.inline_keyboard for button in row]
        data = next(button.callback_data for button in buttons if label in button.text)
        message = self.message(sent.text, reply_to_message=reply_to).as_(self.bot)
        return self.feed(
            callback_query=CallbackQuery(
                id="1", from_user=self.person, chat_instance="1", data=data, message=message
            )
        )


pytestmark = pytest.mark.django_db(transaction=True)


def test_message_is_checked_saved_and_answered(group, manager):
    chat = Chatter(manager.telegram_id, group.chat_id)
    answer = chat.say(RIGHT)
    assert "✅ Hisob-kitob to'g'ri!" in answer and "📥 Hisob-kitob platformaga saqlandi." in answer
    assert chat.session.requests[-1].reply_parameters.message_id


def test_restart_keeps_data_and_does_not_count_again(group, manager):
    Chatter(manager.telegram_id, group.chat_id).say(RIGHT, message_id=1001)
    before = balance(group.artist)
    restarted = Chatter(manager.telegram_id, group.chat_id)
    assert restarted.say(RIGHT, message_id=1001) == "", (
        "Telegram repeats an unconfirmed update after a restart"
    )
    assert balance(group.artist) == before and Order.objects.count() == 1


def test_confirm_button(group, manager):
    chat = Chatter(manager.telegram_id, group.chat_id)
    chat.say("To'y puli: 5 000 000\nOvqat: 200 000\nQoldi: 4 800 000")
    assert not Order.objects.exists()
    assert "saqlandi" in chat.press("Ha")
    assert Order.objects.count() == 1


def test_failure_is_reported_and_retry_saves(group, manager, monkeypatch):
    chat = Chatter(manager.telegram_id, group.chat_id)
    original = chat.message(RIGHT)
    with monkeypatch.context() as patch:
        patch.setattr(OrderService, "create", lambda *args, **kwargs: 1 / 0)
        answer = chat.feed(message=original)
    assert "saqlanmadi" in answer and "platformaga saqlandi" not in answer
    assert "platformaga saqlandi" in chat.press("Qayta", reply_to=original)
    assert Order.objects.count() == 1


def test_anonymous_admin_is_not_guessed(group, manager):
    chat = Chatter(manager.telegram_id, group.chat_id)
    answer = chat.feed(message=chat.message(RIGHT, sender_chat=chat.chat))
    assert "anonim" in answer and not Order.objects.exists()


def test_new_group_is_registered(admin, manager):
    chat = Chatter(manager.telegram_id, -4242, "Yangi guruh")
    me = TelegramUser(id=123456, is_bot=True, first_name="Bot")
    chat.feed(
        my_chat_member=ChatMemberUpdated(
            chat=chat.chat,
            from_user=chat.person,
            date=datetime.now(UTC),
            old_chat_member={"status": "left", "user": me},
            new_chat_member=ChatMemberMember(user=me),
        )
    )
    group = TelegramGroup.objects.get(chat_id=-4242)
    assert group.is_member and not group.is_admin and group.artist is None
    assert Notification.objects.filter(recipient=admin, kind="GROUP_ADDED").exists()


def test_private_chat_has_no_report_menu(admin, actor, artist):
    chat = Chatter(admin.telegram_id)
    assert "Superadmin" in chat.say("/start")
    [[button]] = chat.session.requests[-1].reply_markup.inline_keyboard
    assert button.web_app
    assert "platformada" in chat.say("hisobot")
    assert "ro'yxatdan o'tmagansiz" in Chatter(999).say("/start")


def test_invite_link(actor, artist):
    link, _ = InviteService.create(actor, artist.user)
    assert "ulandi" in Chatter(7777).say(f"/start {link.split('start=')[1]}")
    artist.user.refresh_from_db()
    assert artist.user.telegram_id == 7777
