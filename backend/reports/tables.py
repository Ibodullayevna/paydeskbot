"""The report as labelled tables, shared by the Excel and PDF writers."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any

from expenses.models import ExpenseCategory
from services.models import ServiceStatus, ServiceType
from settlements.models import Party


@dataclass(frozen=True, slots=True)
class Table:
    title: str
    header: list[str]
    rows: list[list[Any]]


def bucket_label(day: date, period: str) -> str:
    return {"month": f"{day:%m.%Y}", "year": f"{day:%Y}"}.get(period, f"{day:%d.%m.%Y}")


def summary_rows(report: dict[str, Any]) -> list[tuple[str, Decimal]]:
    totals, debts = report["totals"], report["debts"]
    rows = [
        ("Umumiy tushum", totals["income"]),
        ("Umumiy xarajat", totals["expenses"]),
        ("Sof foyda", totals["net_profit"]),
    ]
    if "commission" in totals:
        rows.append(("Administrator komissiyasi", totals["commission"]))
    return [
        *rows,
        ("To'langan ulushlar (jami)", debts["paid"]),
        ("To'lanmagan ulushlar (hozir)", debts["remaining"]),
    ]


def build_tables(report: dict[str, Any]) -> list[Table]:
    money = ["Tushum", "Xarajat", "Sof foyda"]

    def flows(rows: list[dict], label) -> list[list[Any]]:
        return [[label(row), row["income"], row["expenses"], row["net_profit"]] for row in rows]

    tables = [
        Table(
            "Davrlar",
            ["Davr", *money],
            flows(report["series"], lambda r: bucket_label(r["period"], report["period"])),
        ),
        Table("San'atkorlar", ["San'atkor", *money], flows(report["by_artist"], lambda r: r["name"])),
    ]
    if "by_producer" in report:
        tables.append(
            Table("Produserlar", ["Produser", *money], flows(report["by_producer"], lambda r: r["name"]))
        )
    tables += [
        Table(
            "Xizmat turlari",
            ["Xizmat turi", *money],
            flows(report["by_type"], lambda r: ServiceType(r["service_type"]).label),
        ),
        Table(
            "Xarajatlar",
            ["Kategoriya", "Summa"],
            [[ExpenseCategory(r["category"]).label, r["expenses"]] for r in report["by_category"]],
        ),
        Table(
            "Xizmatlar statistikasi",
            ["Holat", "Soni", "Kelishilgan summa"],
            [
                [ServiceStatus(r["status"]).label, r["count"], r["agreed"]]
                for r in report["services"]["by_status"]
            ],
        ),
        Table(
            "To'lanmagan ulushlar",
            ["Xizmat", "Kimga", "Ulush", "To'langan", "Qoldiq"],
            [
                [
                    r["service"],
                    f"{r['name']} ({Party(r['party']).label})",
                    r["amount"],
                    r["paid"],
                    r["remaining"],
                ]
                for r in report["unpaid"]
            ],
        ),
    ]
    if "client_debts" in report:
        tables.append(
            Table(
                "Mijozlar qarzi",
                ["Xizmat", "Buyurtmachi", "Kelishilgan", "Tushgan", "Qoldiq"],
                [
                    [r["service"], r["client"], r["agreed"], r["received"], r["remaining"]]
                    for r in report["client_debts"]
                ],
            )
        )
    return tables
