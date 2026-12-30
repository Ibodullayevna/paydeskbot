"""Group chats: hand messages to groups.processing and send back what it says."""

from __future__ import annotations

import logging
from datetime import UTC, datetime

from aiogram import Bot, F, Router
from aiogram.enums import ChatMemberStatus
from aiogram.exceptions import TelegramAPIError
from aiogram.types import CallbackQuery, ChatMemberUpdated, InaccessibleMessage, Message, ReplyParameters
from asgiref.sync import sync_to_async

from bot.keyboards import reply_buttons
from bot.users import NOT_REGISTERED, load_user
from common.actor import Actor
from common.errors import DomainError
from groups import processing
from groups.services import GroupService

logger = logging.getLogger(__name__)
router = Router(name="group")
GROUPS = {"group", "supergroup"}
in_group = F.chat.type.in_(GROUPS)
PRESENT = {
    ChatMemberStatus.MEMBER,
    ChatMemberStatus.ADMINISTRATOR,
    ChatMemberStatus.CREATOR,
    ChatMemberStatus.RESTRICTED,
}


@router.my_chat_member(in_group)
async def membership(event: ChatMemberUpdated) -> None:
    status = event.new_chat_member.status
    await sync_to_async(GroupService.membership_changed)(
        event.chat.id,
        event.chat.title or "Guruh",
        is_member=status in PRESENT,
        is_admin=status == ChatMemberStatus.ADMINISTRATOR,
    )


@router.message(in_group, F.migrate_to_chat_id)
async def migrated(message: Message) -> None:
    await sync_to_async(GroupService.migrated)(message.chat.id, message.migrate_to_chat_id)


@router.message(in_group, F.text | F.caption)
@router.edited_message(in_group, F.text | F.caption)
async def calculation(message: Message, bot: Bot) -> None:
    await handle(message, bot)


async def handle(message: Message, bot: Bot) -> None:
    text = message.text or message.caption or ""
    if message.from_user and message.from_user.is_bot and message.sender_chat is None:
        return
    edited = datetime.fromtimestamp(message.edit_date, UTC) if message.edit_date else None
    try:
        reply = await sync_to_async(processing.process)(
            chat_id=message.chat.id,
            chat_title=message.chat.title or "Guruh",
            message_id=message.message_id,
            # An anonymous administrator writes as the group itself, so the person is unknown.
            sender_id=None if message.sender_chat else message.from_user and message.from_user.id,
            text=text,
            sent_at=message.date,
            edited_at=edited,
        )
    except Exception:
        # Nothing was committed. Never claim otherwise: say so and let the admin repeat it.
        logger.exception("Saving message %s of chat %s failed", message.message_id, message.chat.id)
        reply = processing.failure_reply(text, message.date)
    if reply is None:
        return
    await bot.send_message(
        message.chat.id,
        reply.text,
        reply_markup=reply_buttons(reply),
        reply_parameters=ReplyParameters(message_id=message.message_id, allow_sending_without_reply=True),
    )
    if reply.message:
        await sync_to_async(processing.mark_replied)(reply.message)


@router.callback_query(F.data == "msg:retry")
async def retry(query: CallbackQuery, bot: Bot) -> None:
    source = query.message
    original = None if source is None or isinstance(source, InaccessibleMessage) else source.reply_to_message
    if original is None:
        await query.answer("Asl xabar topilmadi. Hisob-kitobni qayta yozing.", show_alert=True)
        return
    await query.answer()
    await _drop_buttons(query)
    await handle(original, bot)


@router.callback_query(F.data.regexp(r"^msg:(ok|no):(\d+)$"))
async def decide(query: CallbackQuery) -> None:
    _, step, message_id = query.data.split(":")
    user = await sync_to_async(load_user)(query.from_user.id)
    if user is None:
        await query.answer(NOT_REGISTERED, show_alert=True)
        return
    operation = processing.confirm if step == "ok" else processing.dismiss
    try:
        reply = await sync_to_async(operation)(int(message_id), Actor(user, source="BOT"))
    except DomainError as exc:
        await query.answer(exc.message[:200], show_alert=True)
        return
    await query.answer()
    if query.message and not isinstance(query.message, InaccessibleMessage):
        await query.message.edit_text(reply.text, reply_markup=reply_buttons(reply))
    await sync_to_async(processing.mark_replied)(int(message_id))


async def _drop_buttons(query: CallbackQuery) -> None:
    try:
        await query.message.edit_reply_markup(reply_markup=None)
    except TelegramAPIError:
        logger.info("Could not remove the buttons of an old message")
