from decimal import Decimal as D

import pytest
from django.db import DatabaseError, connection, transaction

from common.errors import ConflictError, DomainError
from expenses.services import ExpenseService
from services.models import ServiceStatus
from services.services import ServiceWorkflow
from settlements.models import Settlement
from settlements.services import SettlementService, calculate
from transactions.models import Payable, Transaction
from transactions.services import PaymentService, TransactionService
from transactions.tasks import ledger_mismatches


def split(gross="10000000", expenses="2000000", admin="10", artist="60", producer="40"):
    return calculate(
        gross_income=D(gross),
        approved_expenses=D(expenses),
        admin_percentage=D(admin),
        artist_percentage=D(artist),
        producer_percentage=D(producer),
    )


def test_specification_example():
    result = split()
    assert result.net_profit == D("8000000")
    assert result.admin_commission == D("800000")
    assert result.distributable_profit == D("7200000")
    assert result.artist_share == D("4320000")
    assert result.producer_share == D("2880000")


@pytest.mark.parametrize("gross,expenses", [("1000000", "1000000"), ("1000000", "1500000"), ("0", "0")])
def test_no_distribution_without_profit(gross, expenses):
    result = split(gross, expenses)
    assert result.net_profit == D(gross) - D(expenses)
    assert not result.distributed
    assert result.admin_commission == result.artist_share == result.producer_share == 0


@pytest.mark.parametrize("gross", ["1", "2", "3", "7", "99", "1000001", "33333333", "999999999999"])
@pytest.mark.parametrize(
    "percentages", [("10", "60"), ("12.5", "33.33"), ("0", "100"), ("100", "50"), ("7.77", "0")]
)
def test_parts_always_equal_net_profit(gross, percentages):
    admin, artist = percentages
    result = split(gross, "0", admin, artist, str(100 - D(artist)))
    parts = (result.admin_commission, result.artist_share, result.producer_share)
    assert sum(parts) == result.net_profit
    assert all(part >= 0 and part == part.to_integral_value() for part in parts)
    if D(artist) == 0:
        assert result.artist_share == 0
    if D(artist) == 100:
        assert result.producer_share == 0


@pytest.mark.parametrize(
    "admin,artist,producer",
    [
        ("10", "60", "30"),
        ("10", "70", "40"),
        ("-1", "60", "40"),
        ("101", "60", "40"),
        ("10", "-10", "110"),
    ],
)
def test_invalid_percentages_are_rejected(admin, artist, producer):
    with pytest.raises(DomainError):
        split(admin=admin, artist=artist, producer=producer)


def test_float_is_refused():
    with pytest.raises(TypeError):
        calculate(
            gross_income=1000.0,
            approved_expenses=D(0),
            admin_percentage=D(10),
            artist_percentage=D(60),
            producer_percentage=D(40),
        )


def test_full_process(actor, spec_service):
    settlement = SettlementService.submit(actor, spec_service.pk)
    spec_service.refresh_from_db()
    assert spec_service.status == ServiceStatus.SETTLEMENT_PENDING
    assert len(settlement.snapshot["expenses"]) == 4
    assert not Payable.objects.exists()

    SettlementService.approve(actor, spec_service.pk)
    spec_service.refresh_from_db()
    assert spec_service.status == ServiceStatus.SETTLED
    amounts = dict(Payable.objects.values_list("party", "amount"))
    assert amounts == {"ARTIST": D("4320000"), "PRODUCER": D("2880000")}
    assert Transaction.objects.get(type="ADMIN_COMMISSION").amount == D("800000")


def test_only_approved_expenses_count(actor, artist, make_service):
    service = make_service(artist, expenses=[("FOOD", "1000000")])
    pending = ExpenseService.submit(
        actor,
        service.pk,
        title="Taksi",
        category="TRANSPORT",
        amount=D("300000"),
        spent_on=service.event_date,
    )
    assert SettlementService.preview(service).approved_expenses == D("1000000")
    with pytest.raises(ConflictError) as error:
        SettlementService.submit(actor, service.pk)
    assert error.value.code == "pending_expenses"
    ExpenseService.reject(actor, pending.pk, "Chek yo'q")
    assert SettlementService.submit(actor, service.pk).approved_expenses == D("1000000")


def test_money_is_frozen_while_waiting_for_approval(actor, spec_service):
    SettlementService.submit(actor, spec_service.pk)
    with pytest.raises(ConflictError):
        TransactionService.record_income(
            actor, spec_service.pk, amount=D(1000), method="CASH", occurred_on=spec_service.event_date
        )
    with pytest.raises(ConflictError):
        ServiceWorkflow.update(actor, spec_service.pk, {"admin_percentage": D(5)})
    SettlementService.send_back(actor, spec_service.pk)
    ServiceWorkflow.update(actor, spec_service.pk, {"admin_percentage": D(5)})
    assert SettlementService.submit(actor, spec_service.pk).admin_commission == D("400000")


def test_unpaid_client_must_be_accepted_explicitly(actor, artist, make_service):
    service = make_service(artist, income="6000000")
    with pytest.raises(ConflictError) as error:
        SettlementService.submit(actor, service.pk)
    assert error.value.code == "client_unpaid"
    assert SettlementService.submit(actor, service.pk, accept_unpaid=True).gross_income == D("6000000")


def test_loss_is_settled_without_shares(actor, artist, make_service):
    service = make_service(artist, amount="1000000", income="1000000", expenses=[("HOTEL", "1500000")])
    SettlementService.submit(actor, service.pk)
    settlement = SettlementService.approve(actor, service.pk)
    assert settlement.net_profit == D("-500000")
    assert not settlement.distributed
    assert not Payable.objects.exists()
    assert not Transaction.objects.filter(type="ADMIN_COMMISSION").exists()


def test_approved_settlement_cannot_be_edited(settled):
    settlement = settled.settlements.get()
    settlement.artist_share, settlement.producer_share = settlement.producer_share, settlement.artist_share
    with pytest.raises(DatabaseError), transaction.atomic():
        settlement.save()
    with pytest.raises(DatabaseError), transaction.atomic():
        Settlement.objects.filter(pk=settlement.pk).update(status="PENDING")
    with pytest.raises(DatabaseError), transaction.atomic(), connection.cursor() as cursor:
        cursor.execute("DELETE FROM settlements_settlement")


def test_ledger_is_append_only(settled):
    with pytest.raises(DatabaseError), transaction.atomic():
        Transaction.objects.update(note="x")
    with pytest.raises(DatabaseError), transaction.atomic(), connection.cursor() as cursor:
        cursor.execute("DELETE FROM transactions_transaction")


def test_adjustment_keeps_the_total(actor, settled):
    SettlementService.adjust(
        actor, settled.pk, from_party="ADMIN", to_party="ARTIST", amount=D("100000"), reason="Bonus"
    )
    settlement = settled.settlements.get()
    shares = SettlementService.effective_shares(settlement)
    assert shares == {"ADMIN": D("700000"), "ARTIST": D("4420000"), "PRODUCER": D("2880000")}
    assert sum(shares.values()) == settlement.net_profit
    assert Payable.objects.get(party="ARTIST").amount == D("4420000")
    assert settlement.artist_share == D("4320000")
    with pytest.raises(DomainError):
        SettlementService.adjust(
            actor, settled.pk, from_party="ADMIN", to_party="ARTIST", amount=D("700001"), reason="Juda ko'p"
        )


def test_reversal_and_new_settlement_keep_earlier_payouts(actor, settled):
    payable = Payable.objects.get(party="ARTIST")
    PaymentService.create(actor, payable.pk, amount=D("2000000"), method="CASH", paid_on=settled.event_date)
    SettlementService.adjust(
        actor, settled.pk, from_party="ADMIN", to_party="ARTIST", amount=D("1000"), reason="Tuzatish"
    )
    SettlementService.reverse(actor, settled.pk, "Xarajat unutilgan")
    payable.refresh_from_db()
    assert (payable.amount, payable.paid_amount, payable.remaining) == (0, D("2000000"), D("-2000000"))
    commission = sum(Transaction.objects.filter(party="ADMIN").values_list("amount", flat=True))
    assert commission == 0

    ExpenseService.submit(
        actor,
        settled.pk,
        title="Mehmonxona",
        category="HOTEL",
        amount=D("1000000"),
        spent_on=settled.event_date,
        approve=True,
    )
    SettlementService.submit(actor, settled.pk)
    SettlementService.approve(actor, settled.pk)
    payable.refresh_from_db()
    assert payable.amount == D("3780000")
    assert payable.remaining == D("1780000")
    assert ledger_mismatches() == []


def test_artist_without_producer_receives_everything(actor, make_service):
    from artists.services import ArtistService

    solo = ArtistService.create(actor, full_name="Yakka")
    service = make_service(solo)
    SettlementService.submit(actor, service.pk)
    settlement = SettlementService.approve(actor, service.pk)
    assert (settlement.artist_share, settlement.producer_share) == (D("9000000"), 0)
    assert Payable.objects.count() == 1


def test_changing_default_commission_keeps_existing_agreements(actor, artist, make_service):
    from finance.services import FinanceConfigService

    before = make_service(artist)
    FinanceConfigService.update(actor, admin_percentage=D("15"))
    after = make_service(artist)
    assert (before.admin_percentage, after.admin_percentage) == (D("10"), D("15"))
