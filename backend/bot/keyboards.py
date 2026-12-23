from __future__ import annotations

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo
from django.conf import settings

from accounts.models import Role, User
from transactions.models import PaymentMethod

Rows = list[list[InlineKeyboardButton]]

# (label, callback data) or (label, "/web-app-path")
MENUS: dict[str, list[tuple[str, str]]] = {
    Role.ADMIN: [
        ("📊 Dashboard", "menu:dashboard"), ("🎤 San'atkorlar", "menu:artists"),
        ("🎬 Produserlar", "menu:producers"), ("➕ Yangi xizmat", "/services/new"),
        ("💰 Daromad kiritish", "income:start"), ("🧾 Xarajatlar", "menu:pending_expenses"),
        ("💳 To'lovlar", "menu:debts"), ("📈 Hisobotlar", "menu:reports"), ("⚙️ Sozlamalar", "/settings"),
    ],
    Role.PRODUCER: [
        ("🎤 Mening san'atkorlarim", "menu:artists"), ("📅 Xizmatlar", "menu:services"),
        ("➕ Xarajat kiritish", "expense:start"), ("💰 Daromadlar", "menu:income"),
        ("📊 Mening ulushim", "menu:balance"), ("💳 To'lovlar", "menu:payments"),
    ],
    Role.ARTIST: [
        ("📅 Mening xizmatlarim", "menu:services"), ("💰 Daromadlarim", "menu:income"),
        ("🧾 Xarajatlar", "menu:expenses"), ("📊 Mening balansim", "menu:balance"),
        ("💳 To'lovlarim", "menu:payments"), ("📈 Hisobotlar", "menu:reports"),
    ],
}


def web_button(label: str, path: str) -> InlineKeyboardButton | None:
    """Telegram accepts Web App buttons only for HTTPS addresses."""
    if not settings.WEBAPP_URL.startswith("https://"):
        return None
    return InlineKeyboardButton(text=label, web_app=WebAppInfo(url=f"{settings.WEBAPP_URL}{path}"))


def button(label: str, data: str) -> InlineKeyboardButton:
    return InlineKeyboardButton(text=label, callback_data=data)


def main_menu(user: User) -> InlineKeyboardMarkup:
    rows: Rows = []
    if app := web_button("🚀 PayDesk ilovasini ochish", "/"):
        rows.append([app])
    items = [web_button(label, target) if target.startswith("/") else button(label, target)
             for label, target in MENUS[user.role]]
    items = [item for item in items if item]
    rows += [items[i:i + 2] for i in range(0, len(items), 2)]
    return InlineKeyboardMarkup(inline_keyboard=rows)


def section(rows: Rows, path: str | None = None) -> InlineKeyboardMarkup:
    footer = [button("⬅️ Menyu", "menu:home")]
    if path and (app := web_button("Ilovada ochish", path)):
        footer.append(app)
    return InlineKeyboardMarkup(inline_keyboard=[*rows, footer])


def methods(prefix: str) -> InlineKeyboardMarkup:
    row = [button(label, f"{prefix}:method:{value}") for value, label in PaymentMethod.choices]
    return InlineKeyboardMarkup(inline_keyboard=[row, [button("Bekor qilish", "menu:home")]])


def confirm(prefix: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [button("✅ Tasdiqlash", f"{prefix}:confirm"), button("Bekor qilish", "menu:home")]])
