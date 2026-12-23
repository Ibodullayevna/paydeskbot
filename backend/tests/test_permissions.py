"""Object-level access through the real API."""

from datetime import date

import pytest

from expenses.models import Expense
from settlements.services import SettlementService
from transactions.models import Payable

from .conftest import Client

DAY = "2026-12-01"
LISTS = ["services", "transactions", "payables", "payments", "expenses", "artists"]


@pytest.fixture
def foreign(actor, make_service, other_artist):
    service = make_service(other_artist, title="Begona", expenses=[("FOOD", "1000000")])
    SettlementService.submit(actor, service.pk)
    SettlementService.approve(actor, service.pk)
    return service


def test_anonymous_requests_are_refused(db):
    for path in [*LISTS, "dashboard", "producers", "users", "audit", "settings/finance", "notifications"]:
        assert Client().read(path).status_code == 401, path


@pytest.mark.parametrize("role", ["artist_api", "producer_api"])
def test_foreign_objects_are_invisible(request, role, settled, foreign, other_artist):
    api = request.getfixturevalue(role)
    expense = Expense.objects.filter(service=foreign).first()
    for path in [
        f"services/{foreign.pk}",
        f"services/{foreign.pk}/settlement",
        f"expenses/{expense.pk}",
        f"expenses/{expense.pk}/receipt",
        f"artists/{other_artist.pk}",
        f"artists/{other_artist.pk}/photo",
        f"producers/{other_artist.producer_id}",
    ]:
        assert api.read(path).status_code == 404, path
    for path in LISTS:
        assert "Begona" not in api.read(path).content.decode(), path
        assert "Ikki" not in api.read(path).content.decode(), path
    assert api.read("services", artist=other_artist.pk).json()["count"] == 0
    report = api.read("reports", date_from="2026-01-01", date_to="2026-12-31", artist=other_artist.pk).json()
    assert float(report["totals"]["income"]) == 0


@pytest.mark.parametrize("role", ["artist_api", "producer_api"])
def test_admin_operations_are_refused(request, role, settled, artist):
    api = request.getfixturevalue(role)
    expense = Expense.objects.first()
    payable = Payable.objects.first()
    reason = {"reason": "sabab"}
    attempts = [
        ("services", {}),
        (f"services/{settled.pk}/income", {}),
        (f"services/{settled.pk}/refund", {}),
        (f"services/{settled.pk}/status", {"status": "CANCELLED"}),
        (f"services/{settled.pk}/settlement/reverse", reason),
        (f"services/{settled.pk}/settlement/adjust", {}),
        (f"expenses/{expense.pk}/approve", {}),
        (f"expenses/{expense.pk}/void", reason),
        ("transactions/1/void", reason),
        ("payments", {"payable": payable.pk, "amount": 1, "method": "CASH", "paid_on": DAY}),
        ("payments/1/cancel", reason),
        ("users", {}),
        ("users/1/invite", {}),
        ("artists", {}),
        ("producers", {}),
        ("auth/password", {}),
        ("auth/totp/setup", {}),
    ]
    for path, body in attempts:
        assert api.send(path, body).status_code == 403, path
    for path in ["users", "audit", "settings/finance"]:
        assert api.read(path).status_code == 403, path
    for path in [f"services/{settled.pk}", f"artists/{artist.pk}", "settings/finance"]:
        assert api.patch(f"/api/v1/{path}", {}, format="json").status_code == 403, path


def test_artist_sees_own_share_only(artist_api, settled):
    data = artist_api.read(f"services/{settled.pk}/settlement").json()
    for item in [data["preview"], *data["history"]]:
        assert item["artist_share"] == "4320000.00"
        assert item["net_profit"] == "8000000.00"
        assert not {"producer_share", "producer_percentage", "admin_commission", "admin_percentage"} & set(
            item
        )
    service = artist_api.read(f"services/{settled.pk}").json()
    assert not {"producer_percentage", "admin_percentage", "notes"} & set(service)
    assert {row["party"] for row in artist_api.read("payables").json()["results"]} == {"ARTIST"}
    kinds = {row["type"] for row in artist_api.read("transactions").json()["results"]}
    assert kinds == {"INCOME", "EXPENSE"}
    dashboard = artist_api.read("dashboard").json()
    assert "commission" not in dashboard["totals"]
    assert "producers_due" not in dashboard


def test_producer_sees_own_share_only(producer_api, settled):
    preview = producer_api.read(f"services/{settled.pk}/settlement").json()["preview"]
    assert preview["producer_share"] == "2880000.00"
    assert not {"artist_share", "admin_commission", "distributable_profit"} & set(preview)
    assert {row["party"] for row in producer_api.read("payables").json()["results"]} == {"PRODUCER"}


def test_drafts_are_only_for_admins(actor, admin_api, artist_api, artist, make_service):
    draft = make_service(artist, income=None, complete=False, confirm=False)
    assert artist_api.read(f"services/{draft.pk}").status_code == 404
    assert admin_api.read(f"services/{draft.pk}").status_code == 200


def test_producer_proposes_expense_but_cannot_approve_it(
    producer_api, artist, make_service, foreign, producer
):
    service = make_service(artist, complete=False)
    body = {
        "service": service.pk,
        "title": "Transport",
        "category": "TRANSPORT",
        "amount": "500000",
        "spent_on": DAY,
    }
    created = producer_api.send("expenses", body)
    assert (created.status_code, created.json()["status"]) == (201, "PENDING")
    assert producer_api.send("expenses", body | {"approve": True}).status_code == 403
    assert producer_api.send("expenses", body | {"service": foreign.pk}).status_code == 404
    producer.user.can_submit_expenses = False
    producer.user.save()
    assert producer_api.send("expenses", body).status_code == 403


def test_artist_cannot_submit_expenses(artist_api, artist, make_service):
    service = make_service(artist, complete=False)
    body = {"service": service.pk, "title": "T", "category": "OTHER", "amount": "5", "spent_on": DAY}
    assert artist_api.send("expenses", body).status_code == 403


def test_reassigned_artist_keeps_history_with_former_producer(
    actor, producer_api, settled, artist, other_artist
):
    from artists.services import ArtistService

    ArtistService.update(actor, artist, {"producer": other_artist.producer})
    assert producer_api.read(f"services/{settled.pk}").status_code == 200
    assert producer_api.read(f"artists/{artist.pk}").status_code == 404
    assert date(2026, 12, 1) == settled.event_date
