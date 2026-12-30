"""What happens to a message written in an artist's group: read, check, record, answer.

Everything here is synchronous and knows nothing about aiogram. The answer is returned as text with
optional buttons, and "saved" is said only after the database transaction has been committed.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from django.db import transaction

from accounts.models import User
from artists.models import Artist
from audit.services import AuditService
from books.calc import LineKind, order_totals
from books.days import business_day
from books.models import Order
from books.services import OrderService
from common.actor import Actor
from common.errors import ConflictError, DomainError, NotFoundError
from common.money import ZERO, format_money
from notifications.services import NotificationService

from .models import GroupMessage, MessageStatus, TelegramGroup
from .parser import Parsed, Reading, parse
from .services import GroupService

SAVED = "📥 Hisob-kitob platformaga saqlandi."
NOT_SAVED = "⚠️ Hisob-kitob platformaga saqlanmadi."


@dataclass(slots=True)
class Reply:
    text: str
    buttons: list[tuple[str, str]] = field(default_factory=list)
    message: int | None = None  # GroupMessage id, to be marked as answered


def process(
    *,
    chat_id: int,
    chat_title: str,
    message_id: int,
    sender_id: int | None,
    text: str,
    sent_at: datetime,
    edited_at: datetime | None = None,
) -> Reply | None:
    """Handle a new or edited group message. None means that there is nothing to say."""
    parsed = parse(text, business_day(sent_at))
    known = GroupMessage.objects.filter(chat_id=chat_id, message_id=message_id).exists()
    if parsed.reading == Reading.IGNORED and not known:
        return None

    group = TelegramGroup.objects.select_related("artist__user").filter(chat_id=chat_id).first()
    if group is None:  # The bot missed the moment when it was added.
        group = GroupService.membership_changed(chat_id, chat_title, is_member=True, is_admin=False)
    sender = User.objects.filter(telegram_id=sender_id, is_active=True).first() if sender_id else None
    if group.artist is None:
        return Reply(
            "Bu guruh hali xonandaga biriktirilmagan, hisob-kitob saqlanmadi. "
            "Superadmin guruhni platformada biriktirsin, keyin xabarni qayta yuboring."
        )
    if not _may_write(sender, group.artist):
        return Reply(
            f"Siz {group.artist} admini sifatida biriktirilmagansiz, hisob-kitob saqlanmadi. "
            "Superadmin sizni platformada admin qilib qo'shishi kerak. Guruhda anonim yozmang."
        )

    with transaction.atomic():
        message, created = GroupMessage.objects.get_or_create(
            chat_id=chat_id,
            message_id=message_id,
            defaults={
                "group": group,
                "artist": group.artist,
                "sender": sender,
                "text": text,
                "sent_at": sent_at,
                "edited_at": edited_at,
                "day": parsed.day or business_day(sent_at),
                "status": MessageStatus.UNCLEAR,
            },
        )
        message = GroupMessage.objects.select_for_update().get(pk=message.pk)
        if not created:
            if edited_at and message.edited_at and edited_at < message.edited_at:
                return None  # An older edit that arrived late.
            if edited_at is None or message.text == text:
                # Telegram delivered it twice, or the bot stopped before it could answer.
                return None if message.replied or not message.reply else _stored_reply(message)
            if message.status == MessageStatus.DISMISSED:
                return None
            message.text, message.edited_at, message.sender = text, edited_at, sender
            message.day = parsed.day or business_day(message.sent_at)
        return _handle(message, parsed, Actor(sender, source="BOT"))


def confirm(message_id: int, actor: Actor) -> Reply:
    """Record a message whose reading a person has approved."""
    with transaction.atomic():
        message = _locked(message_id, actor)
        if message.status == MessageStatus.SAVED:
            raise ConflictError("Bu hisob-kitob allaqachon saqlangan.")
        if message.status == MessageStatus.DISMISSED:
            raise ConflictError("Bu hisob-kitob bekor qilingan.")
        return _handle(message, parse(message.text, business_day(message.sent_at)), actor, approved=True)


def dismiss(message_id: int, actor: Actor) -> Reply:
    with transaction.atomic():
        message = _locked(message_id, actor)
        if message.status == MessageStatus.SAVED:
            raise ConflictError("Saqlangan hisob-kitobni platformada, sabab yozib bekor qilish mumkin.")
        message.status, message.replied = MessageStatus.DISMISSED, True
        message.save()
        AuditService.record(actor, "message.dismissed", message, new={"text": message.text[:500]})
        return Reply("Hisobga olinmadi.")


def mark_replied(message_id: int) -> None:
    GroupMessage.objects.filter(pk=message_id).update(replied=True)


def failure_reply(text: str, sent_at: datetime) -> Reply:
    """The database could not be used: still answer with the arithmetic, and offer to try again."""
    try:
        parsed = parse(text, sent_at.date())
        verdict = _verdict(parsed) if parsed.orders else ""
    except Exception:  # noqa: BLE001 - the original failure is already logged; this is only a courtesy
        verdict = ""
    return Reply(
        f"{verdict}\n\n{NOT_SAVED} Xatolik qayd etildi, qayta urinib ko'ring.".strip(),
        [("🔄 Qayta saqlash", "msg:retry")],
    )


# --- Steps ----------------------------------------------------------------------------------------


def _may_write(user: User | None, artist: Artist) -> bool:
    return user is not None and (user.is_admin or artist.admin_links.filter(user=user).exists())


def _locked(message_id: int, actor: Actor) -> GroupMessage:
    message = GroupMessage.objects.select_for_update().filter(pk=message_id).first()
    if message is None or message.artist is None:
        raise NotFoundError("Xabar topilmadi.")
    OrderService.require_writer(actor, message.artist)
    return message


def _handle(message: GroupMessage, parsed: Parsed, actor: Actor, *, approved: bool = False) -> Reply:
    message.has_error = bool(parsed.errors)
    previously = list(Order.objects.filter(message=message, voided_at=None))
    if parsed.reading in (Reading.IGNORED, Reading.UNCLEAR):
        problems = parsed.problems or ["Xabarda hisob-kitob topilmadi."]
        return _pause(
            message, MessageStatus.UNCLEAR, "\n".join(problems), _unclear(problems, bool(previously))
        )

    doubts = [] if approved else list(parsed.doubts)
    if not approved and _already_recorded(message, parsed):
        doubts.append("Xuddi shunday hisob-kitob shu kunda avval saqlangan. Bu yangi to'ymi?")
    if doubts:
        text = _verdict(parsed) + "\n\n❓ " + "\n❓ ".join(doubts) + "\n\nShunday saqlaymi?"
        return _pause(message, MessageStatus.WAITING, "\n".join(doubts), text)

    orders = [(order.title, order.lines) for order in parsed.orders]
    try:
        with transaction.atomic():
            if previously:
                OrderService.replace_message(actor, message, message.artist, message.day, orders)
            else:
                OrderService.create(actor, message.artist, message.day, orders, message=message)
    except DomainError as exc:
        NotificationService.message_failed(str(message.artist), exc.message)
        text = f"{_verdict(parsed)}\n\n{NOT_SAVED} {exc.message}"
        return _pause(message, MessageStatus.FAILED, exc.message, text)
    message.status, message.problem = MessageStatus.SAVED, ""
    note = f"\n📅 Sana: {message.day:%d.%m.%Y}" if parsed.day else ""
    saved = "📥 Hisob-kitob platformada yangilandi." if previously else SAVED
    message.reply, message.replied = f"{_verdict(parsed)}\n\n{saved}{note}", False
    message.save()
    return _stored_reply(message)


def _pause(message: GroupMessage, status: str, problem: str, text: str) -> Reply:
    """Remember why the message is not recorded. Weddings it recorded earlier stay as they were."""
    message.status, message.problem, message.reply, message.replied = status, problem, text, False
    message.save()
    return _stored_reply(message)


def _stored_reply(message: GroupMessage) -> Reply:
    buttons = {
        MessageStatus.WAITING: [
            ("✅ Ha, saqlansin", f"msg:ok:{message.pk}"),
            ("❌ Yo'q", f"msg:no:{message.pk}"),
        ],
        MessageStatus.FAILED: [
            ("🔄 Qayta saqlash", f"msg:ok:{message.pk}"),
            ("❌ Kerak emas", f"msg:no:{message.pk}"),
        ],
    }.get(message.status, [])
    return Reply(message.reply, buttons, message.pk)


def _already_recorded(message: GroupMessage, parsed: Parsed) -> bool:
    """A corrected copy sent as a new message must not count the same wedding twice."""
    wanted = [
        sorted((line.kind, line.amount, line.currency) for line in order.lines) for order in parsed.orders
    ]
    today = Order.objects.filter(artist=message.artist, day_id=message.day, voided_at=None).exclude(
        message=message
    )
    for order in today.prefetch_related("lines"):
        if sorted((line.kind, line.amount, line.currency) for line in order.lines.all()) in wanted:
            return True
    return False


# --- Wording --------------------------------------------------------------------------------------


def _unclear(problems: list[str], recorded: bool) -> str:
    text = "🤔 Hisob-kitobni tushunmadim, saqlanmadi.\n\n" + "\n".join(f"• {problem}" for problem in problems)
    if recorded:
        text += "\n\nAvval saqlangan hisob-kitob o'zgarmadi."
    return text + (
        "\n\nXabarni tahrirlang yoki shunday yozing:\nTo'y puli: 5 000 000\nMuzikantlar: 1 000 000\n"
        "Mashina: 300 000\nQoldi: 3 700 000"
    )


def _verdict(parsed: Parsed) -> str:
    """The checked calculation, with the correct figures next to the wrong ones."""
    errors = parsed.errors
    lines = [
        "❌ Hisob-kitobda xatolik aniqlandi!"
        if errors
        else "✅ Hisob-kitob to'g'ri!"
        if parsed.claims
        else "✅ Hisob-kitob tekshirildi."
    ]
    many = len(parsed.orders) > 1
    detailed = bool(errors) or not parsed.claims
    for index, order in enumerate(parsed.orders):
        lines.append("")
        if many:
            lines.append(f"{order.title or f'{index + 1}-toʻy'}:")
        for currency, totals in order_totals(order.lines).items():
            money = lambda value, unit=currency: format_money(value, unit)  # noqa: E731
            lines.append(f"• Jami kirim: {money(totals.income)}")
            if detailed or many:
                for line in order.lines:
                    if line.kind != LineKind.INCOME and line.currency == currency:
                        name = (
                            LineKind(line.kind).label
                            if line.kind != LineKind.OTHER
                            else line.label.capitalize()
                        )
                        lines.append(f"• {name}: {money(line.amount)}")
            elif totals.deductions:
                lines.append(f"• Jami xarajat: {money(totals.deductions)}")
            own = [
                claim
                for claim in errors
                if claim.currency == currency
                and claim.order in (index, None)
                and not (many and claim.order is None)
            ]
            if own:
                lines += _corrections(own)
            else:
                lines.append(f"• Qolgan summa: {money(totals.net)}")
    if many:
        lines += ["", "Jami:"]
        for currency, net in _grand_total(parsed).items():
            lines.append(f"• Qolgan summa: {format_money(net, currency)}")
        if whole := [claim for claim in errors if claim.order is None]:
            lines += _corrections(whole)
    return "\n".join(lines)


def _corrections(claims) -> list[str]:
    lines = []
    for claim in claims:
        spent = claim.kind == "expenses"
        lines += [
            f"• Admin {'yozgan jami xarajat' if spent else 'hisoblagan'}: {format_money(claim.claimed, claim.currency)}",
            f"• To'g'ri {'jami xarajat' if spent else 'summa'}: {format_money(claim.actual, claim.currency)}",
            f"• Farq: {format_money(abs(claim.claimed - claim.actual), claim.currency)}",
        ]
    return lines


def _grand_total(parsed: Parsed) -> dict:
    result = {}
    for order in parsed.orders:
        for currency, totals in order_totals(order.lines).items():
            result[currency] = result.get(currency, ZERO) + totals.net
    return result
