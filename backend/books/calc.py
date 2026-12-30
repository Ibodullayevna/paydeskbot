"""The only place where money is calculated. The bot, the API, the reports and the web app all use it.

    net           = income - musicians - car - other wedding costs
    admin fee     = net x admin %                      (10% unless configured otherwise)
    pool          = net - admin fee                    belongs to the artist and the producer
    distributable = pool - general expenses            (clips, studio, ...; the admin fee is unaffected)
    artist        = distributable x artist %,  producer = the rest

Every currency is calculated on its own; amounts in different currencies are never added together.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, replace
from decimal import Decimal

from django.db import models

from common.money import HUNDRED, ZERO, Currency, round_money

__all__ = [
    "Currency",
    "DayResult",
    "Line",
    "LineKind",
    "OrderInput",
    "OrderTotals",
    "SharedExpense",
    "calculate_day",
    "order_totals",
]


class LineKind(models.TextChoices):
    INCOME = "INCOME", "To'y puli"
    MUSICIANS = "MUSICIANS", "Muzikantlar"
    CAR = "CAR", "Mashina"
    OTHER = "OTHER", "Boshqa xarajat"


@dataclass(frozen=True, slots=True)
class Line:
    kind: str
    amount: Decimal
    currency: str = Currency.UZS
    label: str = ""


@dataclass(frozen=True, slots=True)
class OrderTotals:
    income: Decimal = ZERO
    musicians: Decimal = ZERO
    car: Decimal = ZERO
    other: Decimal = ZERO

    @property
    def deductions(self) -> Decimal:
        return self.musicians + self.car + self.other

    @property
    def net(self) -> Decimal:
        return self.income - self.deductions


def order_totals(lines: Iterable[Line]) -> dict[str, OrderTotals]:
    totals: dict[str, OrderTotals] = {}
    for line in lines:
        if not isinstance(line.amount, Decimal):
            raise TypeError("Money must be Decimal")
        name = LineKind(line.kind).value.lower()
        current = totals.get(line.currency, OrderTotals())
        totals[line.currency] = replace(current, **{name: getattr(current, name) + line.amount})
    return totals


@dataclass(frozen=True, slots=True)
class OrderInput:
    lines: tuple[Line, ...]
    admin_percentage: Decimal
    artist_percentage: Decimal


@dataclass(frozen=True, slots=True)
class SharedExpense:
    """A cost carried by the artist and the producer together, in the proportion agreed for it."""

    amount: Decimal
    currency: str
    artist_percentage: Decimal


@dataclass(frozen=True, slots=True)
class DayResult:
    net: Decimal
    admin_fee: Decimal
    pool: Decimal
    expenses: Decimal
    distributable: Decimal
    artist_share: Decimal
    producer_share: Decimal


def calculate_day(orders: Iterable[OrderInput], expenses: Iterable[SharedExpense]) -> dict[str, DayResult]:
    """One artist's day, per currency.

    Percentages belong to each order, so orders with equal percentages are summed before rounding. The
    producer receives the remainder of rounding, which makes the parts add up to the net exactly.
    """
    nets: dict[str, dict[tuple[Decimal, Decimal], Decimal]] = defaultdict(lambda: defaultdict(Decimal))
    costs: dict[str, dict[Decimal, Decimal]] = defaultdict(lambda: defaultdict(Decimal))
    for order in orders:
        for currency, totals in order_totals(order.lines).items():
            nets[currency][order.admin_percentage, order.artist_percentage] += totals.net
    for expense in expenses:
        costs[expense.currency][expense.artist_percentage] += expense.amount

    results = {}
    for currency in sorted({*nets, *costs}):
        fee = ZERO
        pools: dict[Decimal, Decimal] = defaultdict(Decimal)
        for (admin_percentage, artist_percentage), net in nets[currency].items():
            part = round_money(net * admin_percentage / HUNDRED, currency)
            fee += part
            pools[artist_percentage] += net - part
        pool = sum(pools.values(), ZERO)
        spent = sum(costs[currency].values(), ZERO)
        artist = ZERO
        for percentage in {*pools, *costs[currency]}:
            distributable = pools[percentage] - costs[currency][percentage]
            artist += round_money(distributable * percentage / HUNDRED, currency)
        results[currency] = DayResult(
            net=pool + fee,
            admin_fee=fee,
            pool=pool,
            expenses=spent,
            distributable=pool - spent,
            artist_share=artist,
            producer_share=pool - spent - artist,
        )
    return results
