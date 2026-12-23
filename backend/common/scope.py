"""Object-level access. Every read of financial data starts from one of these querysets."""

from __future__ import annotations

from django.db.models import Q, QuerySet

from accounts.models import User
from artists.models import Artist
from expenses.models import Expense
from producers.models import Producer
from services.models import Service, ServiceStatus
from transactions.models import Payable, Payment, Transaction, TransactionType

SHARED_TYPES = (TransactionType.INCOME, TransactionType.REFUND, TransactionType.EXPENSE)


def _owner(user: User, prefix: str = "") -> Q:
    """Rows of the signed-in artist or producer. Unknown roles match nothing."""
    if user.is_artist:
        return Q(**{f"{prefix}artist__user": user})
    if user.is_producer:
        return Q(**{f"{prefix}producer__user": user})
    return Q(pk__in=[])


def services_for(user: User) -> QuerySet[Service]:
    queryset = Service.objects.select_related("artist__user", "producer__user")
    if user.is_admin:
        return queryset
    return queryset.filter(_owner(user)).exclude(status=ServiceStatus.DRAFT)


def expenses_for(user: User) -> QuerySet[Expense]:
    queryset = Expense.objects.select_related("service__artist__user", "submitted_by", "decided_by")
    return queryset if user.is_admin else queryset.filter(_owner(user, "service__"))


def transactions_for(user: User) -> QuerySet[Transaction]:
    """Shared money plus the user's own payouts and adjustments; never the other parties' shares."""
    queryset = Transaction.objects.select_related("service", "artist__user", "producer__user", "created_by")
    if user.is_admin:
        return queryset
    return queryset.filter(_owner(user)).filter(Q(type__in=SHARED_TYPES) | Q(party=user.role))


def payables_for(user: User) -> QuerySet[Payable]:
    queryset = Payable.objects.select_related("service", "artist__user", "producer__user")
    return queryset if user.is_admin else queryset.filter(_owner(user), party=user.role)


def payments_for(user: User) -> QuerySet[Payment]:
    queryset = Payment.objects.select_related(
        "payable__service", "payable__artist__user", "payable__producer__user", "created_by"
    )
    return queryset if user.is_admin else queryset.filter(_owner(user, "payable__"), payable__party=user.role)


def artists_for(user: User) -> QuerySet[Artist]:
    queryset = Artist.objects.select_related("user", "producer__user")
    if user.is_admin:
        return queryset
    if user.is_producer:
        return queryset.filter(producer__user=user)
    return queryset.filter(user=user)


def producers_for(user: User) -> QuerySet[Producer]:
    queryset = Producer.objects.select_related("user")
    return queryset if user.is_admin else queryset.filter(user=user)
