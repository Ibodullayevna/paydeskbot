from datetime import date
from io import BytesIO

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import DatabaseError, transaction
from openpyxl import load_workbook
from PIL import Image
from pypdf import PdfReader

from audit.models import AuditLog
from services.models import Service

DAY = "2026-12-01"
RANGE = {"date_from": "2026-12-01", "date_to": "2026-12-31"}


def png(name="chek.png") -> SimpleUploadedFile:
    buffer = BytesIO()
    Image.new("RGB", (4, 4), "red").save(buffer, "PNG")
    return SimpleUploadedFile(name, buffer.getvalue(), content_type="image/png")


def service_body(artist, **changes):
    return {
        "title": "Navro'z to'yi",
        "service_type": "WEDDING",
        "artist": artist.pk,
        "event_date": "2026-12-25",
        "agreed_amount": "10000000",
    } | changes


def test_whole_process_over_http(admin_api, artist, artist_api, sent):
    """Create, receive money, spend, settle and pay, using only the public API."""
    created = admin_api.send("services", service_body(artist))
    assert created.status_code == 201, created.json()
    pk = created.json()["id"]
    assert created.json()["status"] == "CONFIRMED"
    assert (created.json()["artist_percentage"], created.json()["admin_percentage"]) == ("60.00", "10.00")
    money = {"method": "CASH", "occurred_on": DAY}
    assert admin_api.send(f"services/{pk}/income", money | {"amount": "10000000"}).status_code == 201
    for category, amount in [
        ("TRANSPORT", 500000),
        ("FOOD", 200000),
        ("MUSICIANS", 800000),
        ("OTHER", 500000),
    ]:
        body = {"service": pk, "title": category, "category": category, "amount": amount, "spent_on": DAY}
        expense = admin_api.send("expenses", body).json()
        assert admin_api.send(f"expenses/{expense['id']}/approve").status_code == 200
    detail = admin_api.send(f"services/{pk}/status", {"status": "COMPLETED"}).json()
    assert (detail["received"], detail["expense_total"], detail["client_payment_status"]) == (
        "10000000.00",
        "2000000.00",
        "PAID",
    )
    assert admin_api.send(f"services/{pk}/settlement/submit").status_code == 200
    assert admin_api.send(f"services/{pk}/settlement/approve").json()["artist_share"] == "4320000.00"
    payable = admin_api.read("payables", party="ARTIST").json()["results"][0]
    body = {"payable": payable["id"], "amount": "2000000", "method": "CARD", "paid_on": DAY}
    assert admin_api.send("payments", body).status_code == 201
    totals = artist_api.read("dashboard").json()["totals"]
    assert (totals["due"], totals["paid"], totals["remaining"]) == ("4320000.00", "2000000.00", "2320000.00")


@pytest.mark.parametrize(
    "changes,field",
    [
        ({"agreed_amount": "0"}, "agreed_amount"),
        ({"agreed_amount": "abc"}, "agreed_amount"),
        ({"agreed_amount": "10.55"}, "agreed_amount"),
        ({"service_type": "PARTY"}, "service_type"),
        ({"title": ""}, "title"),
        ({"event_date": "25.12.2026"}, "event_date"),
        ({"client_phone": "12ab"}, "client_phone"),
        ({"artist_percentage": "120"}, "artist_percentage"),
        ({"artist": 9999}, "artist"),
        ({"artist_percentage": "60", "producer_percentage": "30"}, "producer_percentage"),
    ],
)
def test_service_validation(admin_api, artist, changes, field):
    response = admin_api.send("services", service_body(artist) | changes)
    assert response.status_code == 400
    assert field in response.json()["fields"]
    assert not Service.objects.exists()


def test_custom_split_for_one_service(admin_api, artist):
    body = service_body(artist, artist_percentage="70", producer_percentage="30", admin_percentage="5")
    data = admin_api.send("services", body).json()
    assert (data["artist_percentage"], data["producer_percentage"], data["admin_percentage"]) == (
        "70.00",
        "30.00",
        "5.00",
    )


def test_dashboard_numbers(admin_api, settled):
    data = admin_api.read("dashboard").json()
    totals = data["totals"]
    assert (totals["income"], totals["expenses"], totals["net_profit"], totals["commission"]) == (
        "10000000.00",
        "2000000.00",
        "8000000.00",
        "800000.00",
    )
    assert (data["artists_due"]["remaining"], data["producers_due"]["remaining"]) == (
        "4320000.00",
        "2880000.00",
    )
    assert len(data["monthly"]) == 12
    assert data["by_type"][0]["service_type"] == "WEDDING"
    assert data["by_artist"][0]["income"] == "10000000.00"


def test_report_filters_and_periods(admin_api, settled, make_service, other_artist, artist):
    make_service(other_artist, income="3000000", amount="3000000", complete=False)
    report = admin_api.read("reports", **RANGE, period="week").json()
    assert report["totals"]["income"] == "13000000.00"
    assert sum(float(row["income"]) for row in report["series"]) == 13000000
    assert report["by_category"][0] == {"category": "MUSICIANS", "expenses": "800000.00"}
    only = admin_api.read("reports", **RANGE, artist=artist.pk).json()
    assert only["totals"]["income"] == "10000000.00"
    assert [row["name"] for row in only["by_artist"]] == ["San'atkor Bir"]
    bad = admin_api.read("reports", date_from="2026-12-31", date_to="2026-12-01")
    assert bad.json()["code"] == "invalid_range"
    assert (
        admin_api.read("reports", date_from="2000-01-01", date_to="2026-01-01", period="day").status_code
        == 400
    )


def test_excel_export_neutralises_formulas(admin_api, artist, make_service, actor, settled):
    make_service(artist, title='=HYPERLINK("http://evil","x")', amount="500", income="100", complete=False)
    link = admin_api.send("reports/export", RANGE | {"format": "xlsx"}).json()["path"]
    response = admin_api.get(link)
    assert response.status_code == 200
    book = load_workbook(BytesIO(response.content))
    assert book["Umumiy"]["B4"].value == 10000100
    cells = [cell for sheet in book for row in sheet.iter_rows() for cell in row]
    assert any("HYPERLINK" in str(cell.value) for cell in cells)
    assert all(cell.data_type != "f" for cell in cells)


def test_pdf_export(artist_api, settled):
    link = artist_api.send("reports/export", RANGE | {"format": "pdf"}).json()["path"]
    text = "".join(page.extract_text() for page in PdfReader(BytesIO(artist_api.get(link).content)).pages)
    assert "10 000 000 UZS" in text
    assert "komissiyasi" not in text


def test_export_link_and_permission(artist_api, artist, settled, settings, sent):
    link = artist_api.send("reports/export", RANGE | {"format": "pdf"}).json()["path"]
    assert artist_api.get(link[:-3] + "abc").status_code == 404
    settings.EXPORT_LINK_SECONDS = -1
    assert artist_api.get(link).status_code == 404
    assert (
        artist_api.send("reports/export", RANGE | {"format": "pdf", "deliver": "telegram"}).status_code == 200
    )
    assert sent[-1][0] == "sendDocument"
    artist.user.can_export_reports = False
    artist.user.save()
    assert artist_api.send("reports/export", RANGE | {"format": "pdf"}).status_code == 403


def test_receipts_are_private_and_checked(admin_api, artist_api, as_user, artist, other_artist, make_service):
    service = make_service(artist, complete=False)
    body = {
        "service": service.pk,
        "title": "Taksi",
        "category": "TRANSPORT",
        "amount": "50000",
        "spent_on": DAY,
    }
    fake = SimpleUploadedFile("x.png", b"<script>alert(1)</script>", content_type="image/png")
    assert (
        admin_api.send("expenses", body | {"receipt": fake}, format="multipart").json()["code"] == "file_type"
    )
    created = admin_api.send("expenses", body | {"receipt": png()}, format="multipart")
    assert created.status_code == 201, created.json()
    path = f"expenses/{created.json()['id']}/receipt"
    assert artist_api.read(path).headers["Content-Type"] == "image/png"
    stranger = as_user(other_artist.user)
    assert stranger.read(path).status_code == 404
    link = {"kind": "receipt", "id": created.json()["id"]}
    assert stranger.send("files/link", link).status_code == 404
    signed = artist_api.send("files/link", link).json()["path"]
    assert admin_api.get(signed).headers["Content-Type"] == "image/png"
    assert admin_api.get(signed[:-2] + "xx").status_code == 404


def test_attachments_and_photo(admin_api, artist_api, artist, make_service):
    service = make_service(artist, complete=False)
    item = admin_api.send(
        f"services/{service.pk}/attachments", {"file": png("shartnoma.png")}, format="multipart"
    )
    assert item.json()["name"] == "shartnoma.png"
    path = f"services/{service.pk}/attachments/{item.json()['id']}"
    assert artist_api.read(path).status_code == 200
    assert artist_api.delete(f"/api/v1/{path}").status_code == 403
    assert admin_api.delete(f"/api/v1/{path}").status_code == 204
    assert admin_api.send(f"artists/{artist.pk}/photo", {"file": png()}, format="multipart").json()[
        "has_photo"
    ]
    assert artist_api.read(f"artists/{artist.pk}/photo").status_code == 200


def test_too_large_file(admin_api, artist, make_service, settings):
    settings.MAX_UPLOAD_BYTES = 10
    service = make_service(artist, complete=False)
    response = admin_api.send(f"services/{service.pk}/attachments", {"file": png()}, format="multipart")
    assert response.json()["code"] == "file_too_large"


def test_audit_trail(admin_api, admin, settled):
    actions = set(AuditLog.objects.values_list("action", flat=True))
    assert {
        "service.created",
        "income.recorded",
        "expense.created",
        "expense.approved",
        "settlement.submitted",
        "settlement.approved",
        "artist.created",
    } <= actions
    admin_api.patch("/api/v1/settings/finance", {"admin_percentage": "12"}, format="json")
    entry = admin_api.read("audit", action="finance.").json()["results"][0]
    assert entry["old_values"] == {"admin_percentage": "10.00"}
    assert entry["new_values"] == {"admin_percentage": "12.00"}
    assert (entry["user_name"], entry["ip"]) == ("Admin", "127.0.0.1")
    with pytest.raises(DatabaseError), transaction.atomic():
        AuditLog.objects.all().delete()
    with pytest.raises(DatabaseError), transaction.atomic():
        AuditLog.objects.update(action="x")


def test_artist_pages_show_money(admin_api, producer_api, artist, producer, settled):
    money = admin_api.read(f"artists/{artist.pk}").json()["money"]
    assert (money["income"], money["due"]) == ("10000000.00", "7200000.00")
    own = producer_api.read(f"producers/{producer.pk}").json()
    assert own["money"]["due"] == "2880000.00"
    assert "commission" not in own["money"]
    assert date.fromisoformat(DAY) == settled.event_date


def test_health(admin_api):
    assert admin_api.get("/healthz").json() == {"status": "ok"}
    assert admin_api.get("/readyz").status_code == 200


def test_built_in_errors_are_in_uzbek(admin_api, client, artist):
    fields = admin_api.send("services", {"artist": None, "agreed_amount": "", "event_date": "x"}).json()["fields"]
    assert fields["artist"] == ["Bu maydonni to'ldiring."]
    assert fields["agreed_amount"] == ["Son kiriting."]
    assert fields["event_date"] == ["Sana noto'g'ri."]
    assert admin_api.send("services", {}).json()["fields"]["artist"] == ["Bu maydonni to'ldiring."]
    assert client.get("/api/v1/services").json()["message"] == "Avval tizimga kiring."
