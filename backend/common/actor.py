from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from .errors import ForbiddenError

if TYPE_CHECKING:
    from accounts.models import User


@dataclass(frozen=True, slots=True)
class Actor:
    """Who performs an operation and from where. Every state-changing service call receives one."""

    user: User | None
    ip: str | None = None
    source: str = "SYSTEM"

    def require_admin(self) -> None:
        if self.user is None or not self.user.is_active or not self.user.is_admin:
            raise ForbiddenError("Bu amal faqat administrator uchun.")


SYSTEM = Actor(user=None)
