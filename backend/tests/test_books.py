"""Shares, expenses, withdrawals, cash and closing: the money rules of the specification."""

import threading
from datetime import date, timedelta

import pytest
from django.db import DatabaseError, connection, transaction

from artists.services import ArtistService
from audit.models import AuditLog
from books.models import CashReceipt, DayReport, Entry, Order, ReportDelivery, Withdrawal
from books.services import BalanceService, CashService, CostService, DayService, OrderService, cash_due
from books.tasks import ledger_mismatches
from common.actor import Actor
from common.errors import ConflictError, DomainError, ForbiddenError
from finance.services import FinanceConfigService
from reports.services import build_row

from .conftest import DAY, D, balance, lines


@pytest.fixture(autouse=True)
def ledger_is_consistent(db):
    """Whatever a test does, every balance must equal the sum of its ledger rows."""
    yield
    assert ledger_mismatches() == []


def cost(actor, artist, amount, day=DAY, currency="UZS"):
    return CostService.create(actor, artist, day=day, category="CLIP", amount=D(amount), currency=currency)


def withdraw(actor, artist, amount, party="ARTIST", day=DAY, **options):
    return BalanceService.withdraw(
        actor,
        artist,
        party=party,
        day=day,
        amount=D(amount),
        currency=options.pop("currency", "UZS"),
        **options,
    )


def receive(actor, artist, actual=None, day=DAY, **options):
    due = cash_due(day_id=day, artist=artist)[day, artist.pk, "UZS"]
    actual = due if actual is None else D(actual)
    return CashService.receive(actor, artist, day=day, currency="UZS", expected=due, actual=actual, **options)


# --- Shares ---------------------------------------------------------------------------------------


def test_admin_fee_and_60_40_split(artist, wedding):
    wedding(artist)  # 5 000 000 - 1 000 000 - 300 000 = 3 700 000
    assert balance(artist, "ADMIN") == 370_000
    assert balance(artist, "ARTIST") == 1_998_000
    assert balance(artist, "PRODUCER") == 1_332_000


def test_50_50_split(other_artist, wedding):
    wedding(other_artist)
    assert balance(other_artist, "ARTIST") == balance(other_artist, "PRODUCER") == 1_665_000


def test_split_of_one_wedding_can_be_changed(actor, artist, wedding):
    order = wedding(artist)
    OrderService.update(actor, order.pk, artist_percentage=D("70"), reason="Kelishuv")
    assert balance(artist) == 2_331_000
    assert balance(artist, "PRODUCER") == 999_000
    wedding(artist)
    assert balance(artist) == 2_331_000 + 1_998_000, "the next wedding uses the standing agreement again"


def test_new_agreement_and_fee_do_not_touch_recorded_weddings(actor, artist, wedding):
    wedding(artist)
    ArtistService.update(actor, artist, {"default_artist_percentage": D("50")})
    FinanceConfigService.update(actor, admin_percentage=D("20"))
    assert balance(artist) == 1_998_000
    artist.refresh_from_db()
    cost(actor, artist, "100000")
    wedding(artist, day=DAY + timedelta(days=1))
    assert balance(artist, "ADMIN") == 370_000 + 740_000


def test_several_weddings_in_a_day(artist, wedding):
    wedding(artist)
    wedding(artist, income="4000000", musicians="0", car="200000")
    row = build_row(artist, DAY, DAY)["UZS"]
    assert row["orders"] == 2
    assert row["income"] == 9_000_000
    assert row["net"] == 7_500_000
    assert row["admin_fee"] == 750_000


def test_currencies_never_mix(actor, artist, wedding):
    wedding(artist)
    wedding(artist, income="1000", musicians="200", car="50", currency="USD")
    assert balance(artist, "ADMIN", "USD") == 75
    assert balance(artist, "ARTIST", "USD") == 405
    assert balance(artist) == 1_998_000
    with pytest.raises(ConflictError, match="yetmaydi"):
        withdraw(actor, artist, "406", currency="USD")


def test_general_expense_comes_out_of_the_shared_part(actor, artist, wedding):
    wedding(artist)
    cost(actor, artist, "1000000")  # 3 330 000 - 1 000 000 = 2 330 000
    assert balance(artist, "ADMIN") == 370_000, "the admin fee does not change"
    assert balance(artist) == 1_398_000
    assert balance(artist, "PRODUCER") == 932_000


def test_expense_example_from_the_specification(actor, other_artist):
    FinanceConfigService.update(actor, admin_percentage=D("0"))
    OrderService.create(actor, other_artist, DAY, [("", lines(income="10000000", musicians="0", car="0"))])
    cost(actor, other_artist, "2000000")
    assert balance(other_artist) == balance(other_artist, "PRODUCER") == 4_000_000


def test_expense_can_be_corrected_and_cancelled(actor, artist, wedding):
    wedding(artist)
    record = cost(actor, artist, "1000000")
    CostService.update(actor, record.pk, amount=D("500000"), reason="Noto'g'ri yozilgan")
    assert balance(artist) == 1_698_000
    CostService.void(actor, record.pk, "Kerak emas")
    assert balance(artist) == 1_998_000
    assert AuditLog.objects.filter(action__in=["cost.updated", "cost.voided"]).count() == 2
    record.refresh_from_db()
    assert record.void_reason == "Kerak emas"


def test_rounding_never_loses_money(actor, artist, wedding):
    wedding(artist, income="1000001", musicians="0", car="0")
    total = balance(artist) + balance(artist, "PRODUCER") + balance(artist, "ADMIN")
    assert total == 1_000_001


def test_voided_wedding_returns_the_shares(actor, artist, wedding):
    order = wedding(artist)
    OrderService.void(actor, order.pk, "Xato")
    assert balance(artist) == balance(artist, "PRODUCER") == balance(artist, "ADMIN") == 0
    assert Order.objects.count() == 1, "cancelled, not deleted"
    with pytest.raises(ConflictError):
        OrderService.void(actor, order.pk, "Yana")


# --- Withdrawals ----------------------------------------------------------------------------------


def test_withdrawals_touch_only_their_own_balance(actor, artist, wedding):
    wedding(artist)
    withdraw(actor, artist, "998000")
    assert balance(artist) == 1_000_000
    assert balance(artist, "PRODUCER") == 1_332_000
    withdraw(actor, artist, "332000", party="PRODUCER")
    assert balance(artist) == 1_000_000
    assert balance(artist, "PRODUCER") == 1_000_000


def test_overdraft_needs_separate_confirmation(actor, artist, wedding):
    wedding(artist)
    with pytest.raises(ConflictError) as error:
        withdraw(actor, artist, "2000000")
    assert error.value.code == "insufficient_balance"
    assert balance(artist) == 1_998_000
    assert withdraw(actor, artist, "2000000", allow_debt=True).is_debt
    assert balance(artist) == -2_000


def test_cancelled_withdrawal_stays_in_history(actor, artist, wedding):
    wedding(artist)
    record = withdraw(actor, artist, "998000")
    BalanceService.void_withdrawal(actor, record.pk, "Berilmadi")
    assert balance(artist) == 1_998_000
    assert Withdrawal.objects.count() == 1
    assert Entry.objects.filter(withdrawal=record).count() == 2


def test_only_superadmin_moves_money(artist, manager, producer, wedding):
    wedding(artist)
    for user in (artist.user, manager, producer.user):
        actor = Actor(user)
        for operation in (
            lambda actor=actor: withdraw(actor, artist, "1000"),
            lambda actor=actor: cost(actor, artist, "1000"),
            lambda actor=actor: receive(actor, artist),
            lambda actor=actor: DayService.close(actor, DAY),
        ):
            with pytest.raises(ForbiddenError):
                operation()


@pytest.mark.parametrize(
    ("amount", "currency"), [("0", "UZS"), ("-5", "UZS"), ("10.50", "UZS"), ("1.005", "USD")]
)
def test_invalid_amounts(actor, artist, amount, currency):
    with pytest.raises(DomainError):
        cost(actor, artist, amount, currency=currency)


def test_balances_carry_over_and_period_reports(actor, artist, wedding):
    """Two weeks and two months: opening balance + movements = closing balance."""
    november = date(2026, 11, 30)
    wedding(artist, day=november)
    withdraw(actor, artist, "998000", day=november)
    wedding(artist, day=DAY)
    wedding(artist, day=date(2026, 12, 9))
    week = build_row(artist, DAY, date(2026, 12, 6))["UZS"]
    assert (week["artist_opening"], week["artist_share"], week["artist_balance"]) == (
        1_000_000,
        1_998_000,
        2_998_000,
    )
    month = build_row(artist, DAY, date(2026, 12, 31))["UZS"]
    assert month["orders"] == 2
    assert (month["artist_opening"], month["artist_share"]) == (1_000_000, 3_996_000)
    assert month["artist_balance"] == balance(artist) == 4_996_000
    assert month["producer_balance"] == balance(artist, "PRODUCER") == 3 * 1_332_000


# --- Cash -----------------------------------------------------------------------------------------


def test_full_cash_hand_over(actor, artist, manager, wedding):
    wedding(artist)
    receipt = receive(actor, artist, handed_by=manager)
    assert receipt.expected == receipt.actual == 3_700_000
    assert receipt.difference == 0
    assert not cash_due(day_id=DAY)
    with pytest.raises(ConflictError):
        CashService.receive(
            actor, artist, day=DAY, currency="UZS", expected=D("3700000"), actual=D("3700000")
        )


@pytest.mark.parametrize(
    ("actual", "difference", "kind"), [("3500000", -200_000, "SHORTAGE"), ("3800000", 100_000, "SURPLUS")]
)
def test_shortage_and_surplus_are_separate(actor, artist, wedding, actual, difference, kind):
    wedding(artist)
    with pytest.raises(DomainError, match="sababini"):
        receive(actor, artist, actual)
    receipt = receive(actor, artist, actual, note="Ertaga aniqlanadi")
    assert receipt.difference == difference
    entry = Entry.objects.get(receipt=receipt)
    assert (entry.kind, entry.amount, entry.note) == (kind, difference, "Ertaga aniqlanadi")
    row = build_row(artist, DAY, DAY)["UZS"]
    assert row["income"] == 5_000_000 and balance(artist) == 1_998_000, "income and shares stay the same"
    assert row["shortage"] - row["surplus"] == -difference


def test_changed_amount_is_not_received_blindly(actor, artist, wedding):
    wedding(artist)
    with pytest.raises(ConflictError) as error:
        CashService.receive(
            actor, artist, day=DAY, currency="UZS", expected=D("3000000"), actual=D("3000000")
        )
    assert error.value.code == "amount_changed"


def test_received_wedding_cannot_change_until_receipt_is_cancelled(actor, artist, wedding):
    order = wedding(artist)
    receipt = receive(actor, artist, "3500000", note="Kam")
    with pytest.raises(ConflictError):
        OrderService.void(actor, order.pk, "Xato")
    CashService.void(actor, receipt.pk, "Qayta sanaladi")
    assert sum(Entry.objects.filter(receipt=receipt).values_list("amount", flat=True)) == 0
    OrderService.void(actor, order.pk, "Xato")
    assert CashReceipt.objects.count() == 1


# --- Closing the day ------------------------------------------------------------------------------


def test_day_closes_only_when_all_cash_is_in(actor, artist, other_artist, wedding):
    wedding(artist)
    wedding(other_artist)
    receive(actor, artist)
    with pytest.raises(ConflictError, match="Xonanda Ikki"):
        DayService.close(actor, DAY)
    receive(actor, other_artist)
    assert DayService.close(actor, DAY).version == 1


def test_closed_day_is_frozen_until_superadmin_reopens_it(actor, artist, manager, wedding):
    order = wedding(artist)
    receipt = receive(actor, artist)
    DayService.close(actor, DAY)
    attempts = [
        lambda: wedding(artist),
        lambda: OrderService.update(actor, order.pk, title="x", reason="xyz"),
        lambda: cost(actor, artist, "1000"),
        lambda: withdraw(actor, artist, "1000"),
        lambda: CashService.void(actor, receipt.pk, "xyz"),
        lambda: DayService.close(actor, DAY),
    ]
    for attempt in attempts:
        with pytest.raises(ConflictError):
            attempt()
    with pytest.raises(ForbiddenError):
        DayService.reopen(Actor(manager), DAY, "Tuzatish")
    DayService.reopen(actor, DAY, "Klip xarajati qolib ketdi")
    cost(actor, artist, "1000000")
    assert DayService.close(actor, DAY).version == 2
    first, second = DayReport.objects.filter(artist=artist).order_by("version")
    assert D(first.data["UZS"]["costs"]) == 0 and D(second.data["UZS"]["costs"]) == 1_000_000
    assert "2-versiya" in ReportDelivery.objects.filter(version=2).first().text


def test_empty_and_future_days(actor, artist, wedding):
    with pytest.raises(ConflictError, match="operatsiya"):
        DayService.close(actor, DAY)
    with pytest.raises(DomainError):
        wedding(artist, day=date(2100, 1, 1))


# --- Safety ---------------------------------------------------------------------------------------


def test_ledger_and_final_reports_are_append_only(actor, artist, wedding):
    wedding(artist)
    receive(actor, artist)
    DayService.close(actor, DAY)
    for model in (Entry, DayReport):
        for change in (
            lambda model=model: model.objects.update(created_by=None),
            lambda model=model: model.objects.all().delete(),
        ):
            with pytest.raises(DatabaseError), transaction.atomic():
                change()


def test_producer_cannot_be_swapped_while_owed(actor, artist, wedding):
    wedding(artist)
    with pytest.raises(ConflictError, match="Produser balansida"):
        ArtistService.update(actor, artist, {"producer": None})


@pytest.mark.django_db(transaction=True)
def test_concurrent_withdrawals_cannot_overdraw(actor, artist, wedding):
    wedding(artist)
    results = []

    def attempt():
        try:
            withdraw(actor, artist, "1500000")
            results.append("ok")
        except ConflictError:
            results.append("refused")
        finally:
            connection.close()

    threads = [threading.Thread(target=attempt) for _ in range(5)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert sorted(results) == ["ok"] + ["refused"] * 4
    assert balance(artist) == 498_000
