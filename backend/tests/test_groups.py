"""Group messages: what is recorded, what is answered, and what is never counted twice."""

from datetime import UTC, datetime, timedelta
from threading import Thread

import pytest
from django.db import DatabaseError, connection

from books.models import Order
from books.services import CashService, DayService, OrderService, cash_due
from common.actor import Actor
from common.errors import ConflictError, ForbiddenError
from groups import processing
from groups.models import GroupMessage, TelegramGroup
from groups.services import GroupService
from notifications.models import Notification

from .conftest import DAY, balance

RIGHT = "To'y puli: 5 000 000\nMuzikantlar: 1 000 000\nMashina: 300 000\nQoldi: 3 700 000"
WRONG = RIGHT.replace("3 700 000", "3 500 000")


def test_correct_calculation(group, say):
    assert say(group, RIGHT).text == (
        "✅ Hisob-kitob to'g'ri!\n\n"
        "• Jami kirim: 5 000 000 so'm\n"
        "• Jami xarajat: 1 300 000 so'm\n"
        "• Qolgan summa: 3 700 000 so'm\n\n"
        "📥 Hisob-kitob platformaga saqlandi."
    )
    assert balance(group.artist) == 1_998_000


def test_wrong_calculation(group, say):
    assert say(group, WRONG).text == (
        "❌ Hisob-kitobda xatolik aniqlandi!\n\n"
        "• Jami kirim: 5 000 000 so'm\n"
        "• Muzikantlar: 1 000 000 so'm\n"
        "• Mashina: 300 000 so'm\n"
        "• Admin hisoblagan: 3 500 000 so'm\n"
        "• To'g'ri summa: 3 700 000 so'm\n"
        "• Farq: 200 000 so'm\n\n"
        "📥 Hisob-kitob platformaga saqlandi."
    )
    assert balance(group.artist) == 1_998_000, "the correct figure is recorded, not the written one"
    assert GroupMessage.objects.get().has_error


def test_several_weddings_a_day(group, say):
    say(group, RIGHT)
    say(
        group,
        "1-to'y: 4 000 000\nmashina 200 000\n2-to'y: 6 000 000\nmuzikantlar 1 500 000\nJami qoldi: 8 300 000",
    )
    assert Order.objects.filter(artist=group.artist, day_id=DAY).count() == 3


def test_groups_of_different_artists_do_not_mix(group, other_group, say):
    say(group, RIGHT)
    say(other_group, "To'y puli 2 mln\nmashina 100 ming\nqoldi 1.9 mln")
    assert balance(group.artist, "ADMIN") == 370_000
    assert balance(other_group.artist, "ADMIN") == 190_000


def test_same_message_counts_once(group, say):
    reply = say(group, RIGHT, message_id=50)
    again = say(group, RIGHT, message_id=50)
    assert again.text == reply.text, "the answer had not been sent yet, so it is sent again"
    processing.mark_replied(reply.message)
    assert say(group, RIGHT, message_id=50) is None
    assert Order.objects.count() == 1


@pytest.mark.django_db(transaction=True)
def test_concurrent_deliveries_count_once(group, say):
    def write():
        try:
            say(group, RIGHT, message_id=7)
        finally:
            connection.close()

    threads = [Thread(target=write) for _ in range(6)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert Order.objects.count() == 1 and balance(group.artist) == 1_998_000


def test_repeated_text_asks_before_counting_again(group, say, manager):
    say(group, RIGHT)
    reply = say(group, RIGHT)
    assert "yangi to'ymi" in reply.text and "saqlandi" not in reply.text
    assert Order.objects.count() == 1
    assert "saqlandi" in processing.confirm(reply.message, Actor(manager)).text
    assert Order.objects.count() == 2
    with pytest.raises(ConflictError):
        processing.confirm(reply.message, Actor(manager))
    assert Order.objects.count() == 2


def test_edit_replaces_the_calculation(group, say):
    first = say(group, RIGHT, message_id=9)
    processing.mark_replied(first.message)
    later = datetime.now(UTC)
    reply = say(group, RIGHT.replace("5 000 000", "6 000 000"), message_id=9, edited_at=later)
    assert "yangilandi" in reply.text and "xatolik" in reply.text
    assert balance(group.artist, "ADMIN") == 470_000
    assert Order.objects.filter(voided_at=None).count() == 1
    assert Order.objects.count() == 2, "the old figures stay in the history"
    assert say(group, RIGHT, message_id=9, edited_at=later - timedelta(hours=1)) is None, (
        "an older edit is ignored"
    )


def test_unclear_message_is_questioned_not_guessed(group, say):
    reply = say(group, "To'y puli: 5 000 000\nMuzikantlar: ???\nMashina 300")
    assert "saqlandi" not in reply.text
    assert not Order.objects.exists()
    assert GroupMessage.objects.get().status in {"UNCLEAR", "WAITING"}


def test_confirmation_can_be_declined(group, say, manager, other_manager):
    reply = say(group, "To'y puli: 5 000 000\nOvqat: 200 000\nQoldi: 4 800 000")
    assert [label for label, _ in reply.buttons] == ["✅ Ha, saqlansin", "❌ Yo'q"]
    with pytest.raises(ForbiddenError):
        processing.confirm(reply.message, Actor(other_manager))
    processing.dismiss(reply.message, Actor(manager))
    assert not Order.objects.exists()
    with pytest.raises(ConflictError):
        processing.confirm(reply.message, Actor(manager))


def test_chatter_is_not_answered_or_stored(group, say):
    assert say(group, "Assalomu alaykum, ertaga nechida chiqamiz?") is None
    assert not GroupMessage.objects.exists()


def test_only_attached_admins_and_superadmin_write(group, say, admin, artist, other_manager):
    for stranger in (artist.user, other_manager):
        reply = say(group, RIGHT, sender=stranger)
        assert "saqlanmadi" in reply.text
    assert not Order.objects.exists()
    assert "saqlandi" in say(group, RIGHT, sender=admin).text


def test_unlinked_group_saves_nothing(db, manager, say):
    group = TelegramGroup.objects.create(chat_id=-5, title="Yangi")
    assert "biriktirilmagan" in say(group, RIGHT, sender=manager).text
    assert not GroupMessage.objects.exists()


def test_closed_day_refuses_and_can_be_retried(group, say, actor, artist, manager):
    say(group, RIGHT)
    due = cash_due(day_id=DAY)[DAY, artist.pk, "UZS"]
    CashService.receive(actor, artist, day=DAY, currency="UZS", expected=due, actual=due)
    DayService.close(actor, DAY)
    reply = say(group, "To'y puli 2 mln\nqoldi 2 mln")
    assert "platformaga saqlanmadi" in reply.text and "yakunlangan" in reply.text
    assert Notification.objects.filter(kind="MESSAGE_FAILED").exists()
    assert Order.objects.count() == 1
    DayService.reopen(actor, DAY, "Yana bir to'y")
    assert processing.SAVED in processing.confirm(reply.message, Actor(manager)).text
    assert Order.objects.count() == 2


def test_database_failure_never_says_saved(group, say, monkeypatch):
    def broken(*args, **kwargs):
        raise DatabaseError("connection lost")

    with monkeypatch.context() as patch:
        patch.setattr(OrderService, "create", broken)
        with pytest.raises(DatabaseError):
            say(group, RIGHT, message_id=3)
    reply = processing.failure_reply(RIGHT, datetime.now(UTC))
    assert "saqlanmadi" in reply.text and processing.SAVED not in reply.text
    assert reply.buttons
    assert not GroupMessage.objects.exists(), "nothing half-saved is left behind"
    assert processing.SAVED in say(group, RIGHT, message_id=3).text


def test_group_becomes_supergroup(group, say):
    say(group, RIGHT)
    GroupService.membership_changed(-100777, group.title, is_member=True, is_admin=True)
    GroupService.migrated(group.chat_id, -100777)
    group.refresh_from_db()
    assert group.chat_id == -100777 and group.is_admin and group.artist
    assert TelegramGroup.objects.count() == 1
    assert "yangi to'ymi" in say(group, RIGHT).text
