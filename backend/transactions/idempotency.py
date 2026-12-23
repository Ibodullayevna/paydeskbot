from __future__ import annotations

import functools
import hashlib
import json
from collections.abc import Callable

from django.core.serializers.json import DjangoJSONEncoder
from django.db import IntegrityError, transaction
from rest_framework.request import Request
from rest_framework.response import Response

from common.errors import ConflictError, DomainError

from .models import IdempotencyRecord


def idempotent(handler: Callable[..., Response]) -> Callable[..., Response]:
    """Run a money-moving view at most once per Idempotency-Key.

    The key row is inserted in the same transaction as the operation. A concurrent duplicate waits on the
    unique index until the first request commits, then receives the stored answer. If the operation fails,
    the key is rolled back with it and the client may retry.
    """

    @functools.wraps(handler)
    def wrapper(view, request: Request, *args, **kwargs) -> Response:
        key = request.headers.get("Idempotency-Key", "").strip()
        if not 8 <= len(key) <= 100:
            raise DomainError("Idempotency-Key sarlavhasi talab qilinadi.", "idempotency_key_required")
        body = json.dumps(request.data, sort_keys=True, default=str)
        digest = hashlib.sha256(f"{request.method} {request.path} {body}".encode()).hexdigest()
        with transaction.atomic():
            try:
                with transaction.atomic():
                    record = IdempotencyRecord.objects.create(user=request.user, key=key, request_hash=digest)
            except IntegrityError:
                record = IdempotencyRecord.objects.get(user=request.user, key=key)
                if record.request_hash != digest:
                    raise ConflictError(
                        "Bu kalit boshqa amal uchun ishlatilgan.", "idempotency_mismatch"
                    ) from None
                return Response(
                    record.response_body, status=record.response_status, headers={"Idempotent-Replay": "true"}
                )
            response = handler(view, request, *args, **kwargs)
            record.response_status = response.status_code
            record.response_body = json.loads(json.dumps(response.data, cls=DjangoJSONEncoder))
            record.save(update_fields=["response_status", "response_body"])
            return response

    return wrapper


def run_once(user, key: str, operation: Callable[[], None]) -> bool:
    """The same guarantee for callers without an HTTP request, such as the bot. False means already done."""
    with transaction.atomic():
        try:
            with transaction.atomic():
                IdempotencyRecord.objects.create(user=user, key=key, request_hash="")
        except IntegrityError:
            return False
        operation()
        return True
