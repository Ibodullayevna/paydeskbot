"""Shared DRF building blocks: errors, pagination, throttles, permissions, request actor."""

import ipaddress
from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers
from rest_framework.exceptions import APIException, ValidationError
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import SAFE_METHODS, BasePermission
from rest_framework.renderers import JSONRenderer
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle, ScopedRateThrottle, UserRateThrottle
from rest_framework.utils.encoders import JSONEncoder
from rest_framework.views import exception_handler as drf_exception_handler
from rest_framework.views import set_rollback

from . import messages
from .actor import Actor
from .errors import DomainError
from .money import MAX_AMOUNT

messages.install()


class ExactJSONEncoder(JSONEncoder):
    """Money leaves the API as a string: a JSON number would be read as a float."""

    def default(self, obj):
        return str(obj) if isinstance(obj, Decimal) else super().default(obj)


class ExactJSONRenderer(JSONRenderer):
    encoder_class = ExactJSONEncoder


class DefaultPagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 100


class AnonThrottle(AnonRateThrottle):
    scope = "anon"


class UserThrottle(UserRateThrottle):
    scope = "user"


class AuthThrottle(ScopedRateThrottle):
    """Applied to views that declare throttle_scope = "auth" or "export"."""


def client_ip(request: Request) -> str | None:
    """Take the address added by our own proxy; anything further left is client-controlled."""
    candidate = request.META.get("REMOTE_ADDR")
    count = settings.TRUSTED_PROXY_COUNT
    forwarded = [p.strip() for p in request.META.get("HTTP_X_FORWARDED_FOR", "").split(",") if p.strip()]
    if count and forwarded:
        candidate = forwarded[-min(count, len(forwarded))]
    try:
        return str(ipaddress.ip_address(candidate or ""))
    except ValueError:
        return None


def actor_from(request: Request) -> Actor:
    user = request.user if request.user and request.user.is_authenticated else None
    return Actor(user=user, ip=client_ip(request), source="WEB")


class IsAdmin(BasePermission):
    message = "Bu amal faqat superadmin uchun."

    def has_permission(self, request, view) -> bool:
        return bool(request.user.is_authenticated and request.user.is_admin)


class AdminWrites(IsAdmin):
    """Everyone reads what their scope allows; only a superadmin changes anything."""

    def has_permission(self, request, view) -> bool:
        return request.user.is_authenticated and (request.method in SAFE_METHODS or request.user.is_admin)


def exception_handler(exc: Exception, context: dict) -> Response | None:
    """Every error leaves the API as {code, message, fields?}."""
    if isinstance(exc, DomainError):
        set_rollback()
        return Response({"code": exc.code, "message": exc.message}, status=exc.status)
    if isinstance(exc, DjangoValidationError):
        exc = ValidationError(exc.messages)
    response = drf_exception_handler(exc, context)
    if response is None:
        return None
    if isinstance(exc, ValidationError):
        fields = exc.detail if isinstance(exc.detail, dict) else {"non_field_errors": exc.detail}
        response.data = {"code": "validation", "message": _first_message(exc.detail), "fields": fields}
    elif isinstance(exc, APIException):
        response.data = {"code": exc.get_codes(), "message": str(exc.detail)}
    else:
        response.data = {
            "code": "not_found" if response.status_code == 404 else "error",
            "message": "Ma'lumot topilmadi." if response.status_code == 404 else "Ruxsat yo'q.",
        }
    return response


def _first_message(detail) -> str:
    while isinstance(detail, (dict, list)) and detail:
        detail = next(iter(detail.values())) if isinstance(detail, dict) else detail[0]
    return str(detail) if detail else "Ma'lumotlar noto'g'ri."


class AmountField(serializers.DecimalField):
    """An amount sent by a client. The service layer checks it against the currency."""

    def __init__(self, **kwargs):
        kwargs.setdefault("min_value", Decimal("0.01"))
        super().__init__(max_digits=14, decimal_places=2, max_value=MAX_AMOUNT, **kwargs)


class PercentInput(serializers.DecimalField):
    def __init__(self, **kwargs):
        super().__init__(max_digits=5, decimal_places=2, min_value=0, max_value=100, **kwargs)
