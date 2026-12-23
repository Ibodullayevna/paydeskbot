"""Minimal synchronous Telegram Bot API client for Celery workers and web requests."""

from __future__ import annotations

from typing import Any

import httpx
from django.conf import settings


class TelegramError(Exception):
    """A failed call. `retry_after` is set when trying again later makes sense."""

    def __init__(self, message: str, *, retry_after: int | None = None, blocked: bool = False) -> None:
        super().__init__(message)
        self.retry_after = retry_after
        self.blocked = blocked


def call(method: str, data: dict[str, Any], files: dict[str, Any] | None = None) -> dict[str, Any]:
    if not settings.TELEGRAM_BOT_TOKEN:
        raise TelegramError("TELEGRAM_BOT_TOKEN is not configured")
    url = f"{settings.TELEGRAM_API_BASE}/bot{settings.TELEGRAM_BOT_TOKEN}/{method}"
    try:
        if files:
            response = httpx.post(url, data=data, files=files, timeout=30)
        else:
            response = httpx.post(url, json=data, timeout=10)
        body = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        # The exception text may contain the URL and therefore the token, so only its type is kept.
        raise TelegramError(f"network: {type(exc).__name__}", retry_after=0) from None
    if body.get("ok"):
        return body["result"]
    description = str(body.get("description", "unknown error"))[:250]
    code = body.get("error_code", response.status_code)
    if code == 429:
        raise TelegramError(description, retry_after=int(body.get("parameters", {}).get("retry_after", 5)))
    if code >= 500:
        raise TelegramError(description, retry_after=0)
    raise TelegramError(description, blocked=code == 403 or "chat not found" in description.lower())
