"""Verification of Telegram Web App initData.

https://core.telegram.org/bots/webapps#validating-data-received-via-the-mini-app
"""

import hashlib
import hmac
import json
import time
from urllib.parse import parse_qsl

from django.conf import settings

from common.errors import DomainError

CLOCK_SKEW_SECONDS = 60


class InitDataError(DomainError):
    status = 401
    code = "init_data_invalid"


def verify_init_data(init_data: str, *, bot_token: str | None = None, now: float | None = None) -> int:
    """Return the Telegram user ID, or raise InitDataError if the data is forged or too old."""
    token = settings.TELEGRAM_BOT_TOKEN if bot_token is None else bot_token
    if not token:
        raise InitDataError("Telegram orqali kirish sozlanmagan.")
    try:
        pairs = parse_qsl(init_data, keep_blank_values=True, strict_parsing=True, max_num_fields=30)
    except ValueError as exc:
        raise InitDataError("Telegram ma'lumotlari noto'g'ri.") from exc
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise InitDataError("Telegram ma'lumotlari noto'g'ri.")

    received = fields.pop("hash", "")
    check_string = "\n".join(f"{key}={fields[key]}" for key in sorted(fields))
    secret = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
    expected = hmac.new(secret, check_string.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected.encode(), received.encode()):
        raise InitDataError("Telegram imzosi tasdiqlanmadi.")

    try:
        auth_date = int(fields["auth_date"])
        telegram_id = int(json.loads(fields["user"])["id"])
    except (KeyError, TypeError, ValueError) as exc:
        raise InitDataError("Telegram ma'lumotlari to'liq emas.") from exc
    age = (time.time() if now is None else now) - auth_date
    if age > settings.TELEGRAM_INIT_DATA_MAX_AGE or age < -CLOCK_SKEW_SECONDS:
        raise InitDataError("Sessiya eskirgan. Ilovani Telegramdan qayta oching.", "init_data_expired")
    return telegram_id
