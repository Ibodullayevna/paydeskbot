"""Reading free text. No database is involved."""

from datetime import date
from decimal import Decimal

import pytest

from groups.parser import Reading, parse

TODAY = date(2026, 12, 30)


def figures(text: str):
    parsed = parse(text, TODAY)
    return parsed, [
        [(str(line.kind), int(line.amount), line.currency) for line in o.lines] for o in parsed.orders
    ]


STANDARD = [("INCOME", 5_000_000, "UZS"), ("MUSICIANS", 1_000_000, "UZS"), ("CAR", 300_000, "UZS")]


@pytest.mark.parametrize(
    "text",
    [
        "To‘y puli: 5 000 000\nMuzikantlar: 1 000 000\nMashina: 300 000\nQoldi: 3 700 000",
        "To'y puli 5 mln, muzikant 1 mln, mashina 300 ming, qoldi 3.7 mln",
        "TOY PULI - 5.000.000 so'm\nMUZIKANT - 1.000.000 so'm\nMOSHINA - 300.000 so'm\nQOLDI - 3.700.000 so'm",
        "тўй пули 5 млн\nмузыкантлар 1 млн\nмошина 300 минг\nқолди 3 700 000",
        "5 000 000 to'y puli\n1 000 000 muzikantlar\n300 000 mashina\n3 700 000 qoldi",
    ],
)
def test_spellings(text):
    parsed, orders = figures(text)
    assert parsed.reading == Reading.CLEAR
    assert orders == [STANDARD]
    assert not parsed.errors


def test_wrong_total_is_found():
    parsed, _ = figures("To'y puli: 5 000 000\nMuzikantlar: 1 000 000\nMashina: 300 000\nQoldi: 3 500 000")
    [claim] = parsed.errors
    assert (claim.claimed, claim.actual) == (Decimal(3_500_000), Decimal(3_700_000))


def test_several_weddings_in_one_message():
    parsed, orders = figures(
        "1-to'y: 5 000 000 so'm\nMuzikantlar: 1 000 000\n2-to'y: 4 000 000\nmashina 200 000\nJami qoldi: 7 800 000"
    )
    assert parsed.reading == Reading.CLEAR and not parsed.errors
    assert orders == [STANDARD[:2], [("INCOME", 4_000_000, "UZS"), ("CAR", 200_000, "UZS")]]


def test_dollars_are_separate():
    parsed, orders = figures("To'y: 1000$\nMuzikantlar: 200$\nMashina: 50$\nQoldi: 750$")
    assert orders == [[("INCOME", 1000, "USD"), ("MUSICIANS", 200, "USD"), ("CAR", 50, "USD")]]
    assert not parsed.errors


def test_date_line():
    parsed, _ = figures("25.12.2026\nTo'y puli: 5.500.000\nMuzikantlar 4 ta: 1.200.000\nQoldi: 4 300 000")
    assert parsed.day == date(2026, 12, 25) and not parsed.errors


@pytest.mark.parametrize(
    "text",
    [
        "Salom hammaga, ertaga soat 18:00 da to'y bor",
        "ertaga to'yga mashina 300 ming ekan",
        "Rahmat!",
        "",
        "👍",
    ],
)
def test_chatter_is_ignored(text):
    assert parse(text, TODAY).reading == Reading.IGNORED


@pytest.mark.parametrize(
    "text",
    [
        "Muzikantlar: 1 000 000\nMashina: 300 000",  # no income
        "To'y puli: 5000\nMashina: 300",  # so'm or thousands?
        "To'y puli: 1 000 000\nMuzikantlar: 2 000 000",  # costs exceed the income
        "To'y: 1000$\nMashina: 300 000",  # currencies cannot be subtracted from each other
    ],
)
def test_doubtful_text_is_never_accepted(text):
    parsed = parse(text, TODAY)
    assert parsed.reading in {Reading.UNCLEAR, Reading.CONFIRM}
    assert parsed.problems or parsed.doubts


def test_unknown_expense_needs_confirmation():
    parsed, orders = figures("To'y puli: 5 000 000\nOvqat: 200 000\nQoldi: 4 800 000")
    assert parsed.reading == Reading.CONFIRM
    assert orders == [[STANDARD[0], ("OTHER", 200_000, "UZS")]]
