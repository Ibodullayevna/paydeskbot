"""The API: who sees what, final reports, and files."""

from io import BytesIO

import pytest
from openpyxl import load_workbook
from pypdf import PdfReader

from books.models import CashReceipt, DayReport, ReportDelivery, Withdrawal
from notifications import telegram
from reports.tasks import send_pending

from .conftest import DAY, balance

ORDER = {
    "day": str(DAY),
    "lines": [
        {"kind": "INCOME", "amount": "5000000", "currency": "UZS"},
        {"kind": "MUSICIANS", "amount": "1000000", "currency": "UZS"},
        {"kind": "CAR", "amount": "300000", "currency": "UZS"},
    ],
}


def cash(artist, actual="3700000", **extra) -> dict:
    return {
        "artist": artist.pk,
        "day": str(DAY),
        "currency": "UZS",
        "expected": "3700000",
        "actual": actual,
    } | extra


@pytest.fixture
def books(artist, other_artist, wedding):
    """One wedding for each of two artists."""
    wedding(artist)
    wedding(other_artist)


# --- Access ---------------------------------------------------------------------------------------


def names(response) -> set[str]:
    assert response.status_code == 200, response.content
    body = response.json()
    return {
        row.get("artist_name") or row.get("name") or row["full_name"]
        for row in body.get("results", body.get("artists"))
    }


@pytest.mark.parametrize("path", ["artists", "orders", f"days/{DAY}", "reports"])
def test_everyone_sees_only_their_artists(path, books, admin_api, producer_api, artist_api, manager_api):
    both = {"Xonanda Bir", "Xonanda Ikki"}
    assert names(admin_api.read(path)) == both
    assert names(producer_api.read(path)) == both
    assert names(artist_api.read(path)) == {"Xonanda Bir"}
    assert names(manager_api.read(path)) == {"Xonanda Bir"}


def test_admin_cannot_reach_another_artist(books, manager_api, other_artist):
    assert manager_api.read(f"artists/{other_artist.pk}").status_code == 404
    assert manager_api.read("reports", artist=other_artist.pk).status_code == 404
    assert manager_api.read("orders", artist=other_artist.pk).json()["results"] == []
    assert manager_api.send("orders", ORDER | {"artist": other_artist.pk}).status_code == 400


def test_admin_sees_weddings_but_not_shares(books, artist, manager_api):
    figures = manager_api.read("reports").json()["totals"]["UZS"]
    assert (
        figures["net"] == "3700000.00" and "artist_share" not in figures and "producer_balance" not in figures
    )
    assert "balances" not in manager_api.read(f"artists/{artist.pk}").json()
    assert manager_api.read("withdrawals").json()["results"] == []
    assert manager_api.read("ledger").json()["results"] == []
    assert "balances" not in manager_api.read("dashboard").json()


def test_attached_admin_can_record_a_wedding(artist, manager_api):
    response = manager_api.send("orders", ORDER | {"artist": artist.pk})
    assert response.status_code == 201
    assert response.json()["totals"]["UZS"]["net"] == "3700000.00"
    assert balance(artist) == 1_998_000
    percentage = ORDER | {"artist": artist.pk, "artist_percentage": "90"}
    assert manager_api.send("orders", percentage).status_code == 403


def test_only_superadmin_changes_books(books, artist, manager_api, artist_api, producer_api):
    money = {"artist": artist.pk, "day": str(DAY), "currency": "UZS", "amount": "1000", "party": "ARTIST"}
    requests = [
        ("costs", money | {"category": "CLIP"}),
        ("withdrawals", money),
        ("corrections", money | {"note": "abc"}),
        ("cash", cash(artist)),
        (f"days/{DAY}/close", {}),
        (f"days/{DAY}/reopen", {"reason": "abc"}),
        ("reports/send", {"artist": artist.pk, "targets": ["GROUP"]}),
        (f"artists/{artist.pk}/admins", {"user": 1}),
    ]
    for api in (manager_api, artist_api, producer_api):
        for path, data in requests:
            assert api.send(path, data).status_code == 403, path
        for path in ("groups", "audit", "users", "deliveries", "settings/finance"):
            assert api.read(path).status_code == 403, path
    assert artist_api.send("orders", ORDER | {"artist": artist.pk}).status_code == 403


def test_anonymous_requests_are_refused(db, client):
    for path in ("dashboard", "orders", "reports", "groups"):
        assert client.get(f"/api/v1/{path}").status_code in (401, 403)


# --- Operations -----------------------------------------------------------------------------------


def test_repeated_requests_move_money_once(books, artist, admin_api):
    data = {"artist": artist.pk, "party": "ARTIST", "day": str(DAY), "amount": "500000", "currency": "UZS"}
    first = admin_api.send("withdrawals", data, key="withdraw-1")
    second = admin_api.send("withdrawals", data, key="withdraw-1")
    assert first.status_code == 201 and first.json() == second.json()
    assert Withdrawal.objects.count() == 1 and balance(artist) == 1_498_000
    for _ in range(2):
        assert admin_api.send("cash", cash(artist), key="cash-0001").status_code == 201
    assert admin_api.send("cash", cash(artist)).status_code == 409
    assert CashReceipt.objects.count() == 1


def test_corrections_need_a_reason(books, artist, admin_api):
    order = admin_api.read("orders", artist=artist.pk).json()["results"][0]
    assert (
        admin_api.patch(f"/api/v1/orders/{order['id']}", {"title": "Yangi"}, format="json").status_code == 400
    )
    changed = admin_api.patch(
        f"/api/v1/orders/{order['id']}", {"artist_percentage": "50", "reason": "Kelishuv"}, format="json"
    )
    assert changed.json()["artist_percentage"] == "50.00"
    assert admin_api.send(f"orders/{order['id']}/void", {"reason": "Xato"}).json()["void_reason"] == "Xato"
    assert admin_api.delete(f"/api/v1/orders/{order['id']}").status_code == 405


def test_dashboard(books, admin_api):
    data = admin_api.read("dashboard").json()
    assert data["artists"] == 2
    assert data["month"]["orders"] == 2
    assert data["month"]["totals"]["UZS"]["income"] == "10000000.00"
    assert data["outstanding"]["UZS"] == {"amount": "7400000.00", "days": [str(DAY)]}
    assert data["balances"]["UZS"]["ARTIST"] == "3663000.00"


# --- Final reports --------------------------------------------------------------------------------


@pytest.fixture
def closed(
    books, group, other_group, artist, other_artist, admin_api, sent, django_capture_on_commit_callbacks
):
    admin_api.send("cash", cash(artist))
    admin_api.send("cash", cash(other_artist, "3600000", note="Yetmadi"))
    sent.clear()
    with django_capture_on_commit_callbacks(execute=True):
        response = admin_api.send(f"days/{DAY}/close")
    assert response.status_code == 200, response.content
    return response.json()


def test_each_artist_gets_only_their_own_report(closed, group, other_group, sent):
    texts = {}
    for _, data in sent:
        texts.setdefault(data["chat_id"], []).append(data["text"])
    for chats, own, other in (
        ((group.chat_id, 3001), "Xonanda Bir", "Xonanda Ikki"),
        ((other_group.chat_id, 3002), "Xonanda Ikki", "Xonanda Bir"),
    ):
        for chat in chats:
            [text] = texts[chat]
            assert own in text and other not in text
    producer = texts[2001]
    assert len(producer) == 3, "one report per artist and the combined one"
    assert "Jami kirim: 10 000 000 so'm" in producer[-1] and "Kamomad: 100 000 so'm" in producer[-1]
    assert set(texts) == {group.chat_id, 3001, other_group.chat_id, 3002, 2001}


def test_report_contents(closed, group, sent):
    text = next(data["text"] for _, data in sent if data["chat_id"] == group.chat_id)
    for line in (
        "01.12.2026",
        "To'ylar soni: 1",
        "Jami kirim: 5 000 000 so'm",
        "Muzikantlar: 1 000 000 so'm",
        "Mashina: 300 000 so'm",
        "Admin haqi: 370 000 so'm",
        "Xonanda va produser uchun: 3 330 000 so'm",
        "Xonanda ulushi: 1 998 000 so'm",
        "Produser ulushi: 1 332 000 so'm",
        "Xonanda balansi: 1 998 000 so'm",
        "Produser balansi: 1 332 000 so'm",
        "Qabul qilingan pul: 3 700 000 so'm",
    ):
        assert line in text


def test_failed_report_is_kept_and_sent_again(
    books, group, artist, other_artist, admin_api, monkeypatch, sent, django_capture_on_commit_callbacks
):
    def fail(method, data, files=None):
        raise telegram.TelegramError("Forbidden: bot was kicked", blocked=True)

    admin_api.send("cash", cash(artist))
    admin_api.send("cash", cash(other_artist))
    with monkeypatch.context() as patch:
        patch.setattr(telegram, "call", fail)
        with django_capture_on_commit_callbacks(execute=True):
            assert admin_api.send(f"days/{DAY}/close").status_code == 200
    deliveries = admin_api.read(f"days/{DAY}").json()["deliveries"]
    assert {row["status"] for row in deliveries} == {"FAILED"}
    assert any(row["error"] == "Telegram ulanmagan" for row in deliveries), "the second artist has no group"
    failed = ReportDelivery.objects.get(chat_id=group.chat_id)
    sent.clear()
    with django_capture_on_commit_callbacks(execute=True):
        assert admin_api.send(f"deliveries/{failed.pk}/retry").status_code == 200
    assert [data["chat_id"] for _, data in sent] == [group.chat_id]
    failed.refresh_from_db()
    assert failed.status == "SENT"
    assert admin_api.send(f"deliveries/{failed.pk}/retry").status_code == 409


def test_temporary_failure_is_repeated_automatically(books, group, artist, admin_api, sent, monkeypatch):
    admin_api.send(
        "reports/send", {"artist": artist.pk, "targets": ["GROUP"]}
    )  # commit hooks do not run here
    sent.clear()
    send_pending()
    assert [data["chat_id"] for _, data in sent] == [group.chat_id]
    send_pending()
    assert len(sent) == 1


def test_final_report_visibility(closed, artist_api, manager_api, producer_api):
    path = f"days/{DAY}/reports"
    assert [row["artist_name"] for row in artist_api.read(path).json()] == ["Xonanda Bir"]
    assert len(producer_api.read(path).json()) == 2
    assert manager_api.read(path).status_code == 404
    assert "deliveries" not in producer_api.read(f"days/{DAY}").json()
    assert DayReport.objects.count() == 2


# --- Files ----------------------------------------------------------------------------------------


@pytest.mark.parametrize("file_format", ["pdf", "xlsx"])
def test_export(file_format, books, admin_api, client):
    link = admin_api.send(
        "reports/export", {"format": file_format, "date_from": str(DAY), "date_to": str(DAY)}
    ).json()
    response = client.get(link["path"])
    assert response.status_code == 200 and link["name"] in response["Content-Disposition"]
    if file_format == "pdf":
        text = "\n".join(page.extract_text() for page in PdfReader(BytesIO(response.content)).pages)
        assert "Xonanda Ikki" in text and "10 000 000 so'm" in text
    else:
        book = load_workbook(BytesIO(response.content))
        rows = list(book["Xonandalar"].values)
        assert [row[0] for row in rows[1:]] == ["Xonanda Bir", "Xonanda Ikki"]
        assert rows[1][3] == 5_000_000
    assert client.get(link["path"] + "x").status_code == 404


def test_export_needs_permission_and_stays_in_scope(books, artist, other_artist, artist_api, client):
    artist.user.can_export_reports = False
    artist.user.save()
    assert artist_api.send("reports/export", {"format": "pdf"}).status_code == 403
    artist.user.can_export_reports = True
    artist.user.save()
    assert artist_api.send("reports/export", {"format": "pdf", "artist": other_artist.pk}).status_code == 404
    link = artist_api.send("reports/export", {"format": "xlsx"}).json()
    book = load_workbook(BytesIO(client.get(link["path"]).content))
    assert [row[0] for row in book["Xonandalar"].values][1:] == ["Xonanda Bir"]


def test_report_periods(books, artist, wedding, admin_api):
    for period, buckets in (("day", 31), ("week", 5), ("month", 1)):
        data = admin_api.read("reports", date_from="2026-12-01", date_to="2026-12-31", period=period).json()
        assert len(data["series"]["UZS"]) == buckets
        assert sum(float(row["income"]) for row in data["series"]["UZS"]) == 10_000_000
    assert admin_api.read("reports").json()["totals"]["UZS"]["income"] == "10000000.00", "all time"
    assert admin_api.read("reports", date_from="2026-12-31", date_to="2026-12-01").status_code == 400


# --- Groups and messages --------------------------------------------------------------------------


def test_groups_and_admins(group, artist, other_artist, manager, admin_api):
    [row] = admin_api.read("groups").json()["groups"]
    assert row["artist_name"] == "Xonanda Bir"
    linked = admin_api.patch(f"/api/v1/groups/{group.pk}", {"artist": other_artist.pk}, format="json")
    assert linked.json()["artist"] == other_artist.pk
    assert admin_api.delete(f"/api/v1/artists/{artist.pk}/admins/{manager.pk}").status_code == 204
    assert admin_api.send(f"artists/{artist.pk}/admins", {"user": manager.pk}).status_code == 201
    assert admin_api.send(f"artists/{artist.pk}/admins", {"user": artist.user_id}).status_code == 400


def test_messages_are_resolved_in_the_platform(
    group, other_group, say, manager_api, admin_api, artist_api, artist
):
    say(group, "To'y puli: 5 000 000\nOvqat: 200 000\nQoldi: 4 800 000")
    say(other_group, "To'y puli: 5 000 000\nOvqat: 200 000\nQoldi: 4 800 000")
    [message] = manager_api.read("messages", status="OPEN").json()["results"]
    assert len(admin_api.read("messages", status="OPEN").json()["results"]) == 2
    assert artist_api.read("messages").status_code == 403
    assert manager_api.send(f"messages/{message['id']}/confirm").json()["message"]["status"] == "SAVED"
    assert balance(artist, "ADMIN") == 480_000
    other = admin_api.read("messages", status="OPEN").json()["results"][0]
    assert manager_api.send(f"messages/{other['id']}/confirm").status_code in (403, 404)


def test_outdated_report_is_not_sent_again(closed, admin_api, group):
    old = ReportDelivery.objects.filter(chat_id=group.chat_id).first()
    ReportDelivery.objects.filter(pk=old.pk).update(status="FAILED")
    assert admin_api.send(f"days/{DAY}/reopen", {"reason": "Tuzatish"}).status_code == 200
    assert admin_api.send(f"days/{DAY}/close").json()["version"] == 2
    assert admin_api.send(f"deliveries/{old.pk}/retry").status_code == 409
    assert old.pk not in [row["id"] for row in admin_api.read("deliveries").json()]
