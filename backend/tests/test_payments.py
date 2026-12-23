from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from decimal import Decimal as D

import pytest
from django.db import close_old_connections, connections
from django.utils import timezone

from common.errors import ConflictError, DomainError
from services.models import ServiceStatus
from services.services import ServiceWorkflow
from transactions.models import Payable, Payment, Transaction
from transactions.services import PaymentService, TransactionService
from transactions.tasks import ledger_mismatches

DAY = date(2026, 12, 2)


def pay(actor, payable, amount, **kwargs):
    return PaymentService.create(actor, payable.pk, amount=D(amount), method="CASH", paid_on=DAY, **kwargs)


@pytest.fixture
def payable(settled) -> Payable:
    return Payable.objects.get(service=settled, party="ARTIST")


def test_partial_payment_leaves_the_rest_as_debt(actor, payable):
    pay(actor, payable, "2000000")
    payable.refresh_from_db()
    assert (payable.status, payable.remaining) == ("PARTIAL", D("2320000"))
    pay(actor, payable, "2320000")
    payable.refresh_from_db()
    assert (payable.status, payable.remaining) == ("PAID", 0)
    assert Transaction.objects.filter(type="ARTIST_PAYOUT").count() == 2
    assert ledger_mismatches() == []


@pytest.mark.parametrize("amount", ["4320001", "0", "-5", "10.5"])
def test_invalid_amounts(actor, payable, amount):
    with pytest.raises(DomainError):
        pay(actor, payable, amount)
    assert not Payment.objects.exists()


def test_pending_transfer_reserves_debt_and_can_fail(actor, payable):
    transfer = pay(actor, payable, "4000000", completed=False)
    assert not Transaction.objects.filter(type="ARTIST_PAYOUT").exists()
    with pytest.raises(DomainError):
        pay(actor, payable, "1000000")
    PaymentService.fail(actor, transfer.pk, "Karta bloklangan")
    pay(actor, payable, "4320000")
    with pytest.raises(ConflictError):
        PaymentService.confirm(actor, transfer.pk)


def test_confirmed_transfer_is_posted_once(actor, payable):
    transfer = pay(actor, payable, "1000000", completed=False)
    PaymentService.confirm(actor, transfer.pk)
    with pytest.raises(ConflictError):
        PaymentService.confirm(actor, transfer.pk)
    payable.refresh_from_db()
    assert payable.paid_amount == D("1000000")


def test_cancelled_payment_restores_debt(actor, payable):
    payment = pay(actor, payable, "2000000")
    PaymentService.cancel(actor, payment.pk, "Xato kiritilgan")
    payable.refresh_from_db()
    assert (payable.status, payable.remaining) == ("PENDING", D("4320000"))
    entries = Transaction.objects.filter(payment=payment).order_by("id")
    assert [e.amount for e in entries] == [D("2000000"), D("-2000000")]
    assert ledger_mismatches() == []


def test_same_key_pays_once(admin_api, payable):
    body = {"payable": payable.pk, "amount": "2000000", "method": "CASH", "paid_on": str(DAY)}
    first = admin_api.send("payments", body, key="payment-key-1")
    second = admin_api.send("payments", body, key="payment-key-1")
    assert (first.status_code, second.status_code) == (201, 201)
    assert first.json() == second.json()
    assert second.headers["Idempotent-Replay"] == "true"
    assert Payment.objects.count() == 1
    changed = admin_api.send("payments", body | {"amount": "1"}, key="payment-key-1")
    assert (changed.status_code, changed.json()["code"]) == (409, "idempotency_mismatch")


def test_key_is_required_and_failed_request_can_be_retried(admin_api, payable):
    body = {"payable": payable.pk, "amount": "9000000", "method": "CASH", "paid_on": str(DAY)}
    missing = admin_api.post("/api/v1/payments", body, format="json")
    assert missing.json()["code"] == "idempotency_key_required"
    for _ in range(2):
        assert admin_api.send("payments", body, key="payment-key-2").json()["code"] == "payment_too_large"


@pytest.mark.django_db(transaction=True)
def test_concurrent_duplicates_pay_once(as_user, admin, payable):
    """Eight simultaneous submissions of the same payment on real connections."""
    clients = [as_user(admin) for _ in range(8)]
    body = {"payable": payable.pk, "amount": "4320000", "method": "CASH", "paid_on": str(DAY)}

    def send(client):
        close_old_connections()
        try:
            return client.send("payments", body, key="same-key-for-all").status_code
        finally:
            connections.close_all()

    with ThreadPoolExecutor(8) as pool:
        assert set(pool.map(send, clients)) == {201}
    assert Payment.objects.count() == 1


@pytest.mark.django_db(transaction=True)
def test_concurrent_different_payments_never_exceed_debt(as_user, admin, payable):
    clients = [as_user(admin) for _ in range(6)]
    body = {"payable": payable.pk, "amount": "2000000", "method": "CASH", "paid_on": str(DAY)}

    def send(client):
        close_old_connections()
        try:
            return client.send("payments", body).status_code
        finally:
            connections.close_all()

    with ThreadPoolExecutor(6) as pool:
        codes = sorted(pool.map(send, clients))
    assert codes == [201, 201, 400, 400, 400, 400]
    payable.refresh_from_db()
    assert payable.paid_amount == D("4000000")
    assert ledger_mismatches() == []


def test_refund_and_void(actor, artist, make_service):
    service = make_service(artist, income="5000000", complete=False)
    with pytest.raises(DomainError):
        TransactionService.record_refund(
            actor, service.pk, amount=D("5000001"), method="CASH", occurred_on=DAY
        )
    TransactionService.record_refund(actor, service.pk, amount=D("1000000"), method="CASH", occurred_on=DAY)
    assert TransactionService.net_income(service) == D("4000000")
    income = Transaction.objects.get(type="INCOME")
    with pytest.raises(ConflictError):
        TransactionService.void_entry(actor, income.pk, "Xato")
    TransactionService.void_entry(actor, Transaction.objects.get(type="REFUND").pk, "Xato")
    TransactionService.void_entry(actor, income.pk, "Xato")
    assert TransactionService.net_income(service) == 0
    with pytest.raises(ConflictError):
        TransactionService.void_entry(actor, income.pk, "Yana")


def test_future_dates_are_refused(actor, artist, make_service):
    service = make_service(artist, income=None, complete=False)
    with pytest.raises(DomainError):
        TransactionService.record_income(
            actor,
            service.pk,
            amount=D(1),
            method="CASH",
            occurred_on=timezone.localdate() + timedelta(days=1),
        )


def test_service_status_rules(actor, artist, make_service):
    service = make_service(artist, income=None, complete=False, confirm=False)
    with pytest.raises(ConflictError):
        ServiceWorkflow.change_status(actor, service.pk, ServiceStatus.COMPLETED)
    ServiceWorkflow.change_status(actor, service.pk, ServiceStatus.CONFIRMED)
    for forbidden in ("SETTLED", "SETTLEMENT_PENDING", "DRAFT"):
        with pytest.raises(ConflictError):
            ServiceWorkflow.change_status(actor, service.pk, forbidden)
    TransactionService.record_income(actor, service.pk, amount=D("100"), method="CASH", occurred_on=DAY)
    with pytest.raises(ConflictError):
        ServiceWorkflow.change_status(actor, service.pk, ServiceStatus.CANCELLED, "Mijoz rad etdi")
    TransactionService.record_refund(actor, service.pk, amount=D("100"), method="CASH", occurred_on=DAY)
    ServiceWorkflow.change_status(actor, service.pk, ServiceStatus.CANCELLED, "Mijoz rad etdi")
