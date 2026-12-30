"""Object-level access. Every read of financial data starts from one of these querysets."""

from __future__ import annotations

from django.db.models import QuerySet

from accounts.models import User
from artists.models import Artist
from books.models import Cost, Entry, Order, Withdrawal
from producers.models import Producer


def artists_for(user: User) -> QuerySet[Artist]:
    """Everything else follows from the artists a person may see. Unknown roles match nothing."""
    queryset = Artist.objects.select_related("user", "producer__user", "group")
    if user.is_admin:
        return queryset
    if user.is_producer:
        return queryset.filter(producer__user=user)
    if user.is_manager:
        return queryset.filter(admin_links__user=user)
    if user.is_artist:
        return queryset.filter(user=user)
    return queryset.none()


def producers_for(user: User) -> QuerySet[Producer]:
    queryset = Producer.objects.select_related("user")
    return queryset if user.is_admin else queryset.filter(user=user)


def orders_for(user: User) -> QuerySet[Order]:
    return (
        Order.objects.filter(artist__in=artists_for(user))
        .select_related("artist__user", "created_by", "voided_by", "message")
        .prefetch_related("lines")
    )


def costs_for(user: User) -> QuerySet[Cost]:
    return Cost.objects.filter(artist__in=artists_for(user)).select_related(
        "artist__user", "created_by", "voided_by"
    )


def withdrawals_for(user: User) -> QuerySet[Withdrawal]:
    """An artist sees only their own withdrawals; admins of an artist see none."""
    queryset = Withdrawal.objects.filter(account__artist__in=artists_for(user)).select_related(
        "account__artist__user", "account__artist__producer__user", "created_by", "voided_by"
    )
    if user.is_admin or user.is_producer:
        return queryset
    return queryset.filter(account__party="ARTIST") if user.is_artist else queryset.none()


def entries_for(user: User) -> QuerySet[Entry]:
    queryset = Entry.objects.filter(artist__in=artists_for(user)).select_related(
        "artist__user", "account", "created_by"
    )
    if user.is_admin or user.is_producer:
        return queryset
    return queryset.filter(account__party="ARTIST") if user.is_artist else queryset.none()
