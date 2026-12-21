# Astro Userbot
# © جميع الحقوق محفوظة
import html
import re
import time

from telethon import errors, functions, types, utils

from core.api import PREFIX, client, command, fail, group, reason, ui

CMD = "تحويل"
STATUS = "حالة التحويل"

T_USAGE = (
    "الصيغة الصحيحة:\n<code>{cmd} رابط الرسالة</code>\n"
    "او رد على رسالة فيها الرابط بـ <code>{cmd}</code>"
)
T_WORKING = "⏳ عم بحول الرسالة..."
T_DONE = "✅ تم التحويل بدون اسم المصدر (عدد الرسائل: {count})"
T_NOT_FOUND = (
    "❌ ما لقيت الرسالة\n"
    "السبب: ممكن تكون محذوفة او الرابط غلط\n"
    "الحل: انسخ رابط الرسالة من جديد"
)
T_FAILED = "❌ فشل تحويل الرسالة"
T_HINT = "تأكد من الرابط، وانك مشترك اذا القناة خاصة، وانك بتقدر ترسل بهاي المحادثة"
T_PROTECTED_HINT = "صاحب القناة او الجروب مانع التحويل منها، فما بتتحول"

S_TITLE = "حالة التحويل"
S_SENT = "الرسائل المحولة منذ آخر تشغيل"
S_LAST = "آخر تحويل"
S_FAILS = "مرات الفشل منذ آخر تشغيل"
S_LAST_FAIL = "سبب آخر فشل"
S_RULE = "طريقة العمل"
S_RULE_TEXT = "بتتحول الرسالة لنفس المحادثة اللي كتبت فيها الامر بدون اسم المصدر"

LINK_RE = re.compile(
    r"(?:https?://)?(?:www\.)?(?:t|telegram)\.me/(?:s/)?"
    r"(?P<chat>c/\d+|[A-Za-z][A-Za-z0-9_]{2,31})"
    r"(?:/\d+)?/(?P<msg>\d+)"
    r"(?P<query>\?[^\s<>]*)?"
)

group("التحويل")
stats = {"sent": 0, "last": 0.0, "fails": 0, "reason": None}


def _parse(text):
    match = LINK_RE.search(text or "")
    if not match:
        return None
    chat = match["chat"]
    ref = types.PeerChannel(int(chat[2:])) if chat.startswith("c/") else chat
    query = match["query"] or ""
    comment = re.search(r"[?&]comment=(\d+)", query)
    single = re.search(r"[?&]single\b", query) is not None
    return ref, int(match["msg"]), int(comment[1]) if comment else None, single


async def _resolve(ref):
    try:
        return await client.get_input_entity(ref)
    except ValueError:
        await client.get_dialogs()
        return await client.get_input_entity(ref)


async def _discussion(channel, post_id):
    result = await client(functions.messages.GetDiscussionMessageRequest(channel, post_id))
    chat_id = result.messages[0].peer_id.channel_id
    chat = next(c for c in result.chats if c.id == chat_id)
    return utils.get_input_peer(chat)


async def _collect(source, msg_id, single):
    message = await client.get_messages(source, ids=msg_id)
    if message is None or isinstance(message, types.MessageService):
        return []
    if single or not message.grouped_id:
        return [message.id]
    # album: up to 10 messages with consecutive ids
    nearby = await client.get_messages(source, ids=list(range(max(1, msg_id - 9), msg_id + 10)))
    return [m.id for m in nearby if m and m.grouped_id == message.grouped_id]


def _topic_id(event):
    header = getattr(event.message, "reply_to", None)
    if not header or not getattr(header, "forum_topic", False):
        return None
    return header.reply_to_top_id or header.reply_to_msg_id


@command(CMD, order=10)
async def forward_link(event, args):
    parsed = _parse(args)
    if not parsed and not args:
        replied = await event.get_reply_message()
        if replied:
            urls = " ".join(
                e.url for e in (replied.entities or []) if isinstance(e, types.MessageEntityTextUrl)
            )
            parsed = _parse(f"{replied.raw_text} {urls}")
    if not parsed:
        await event.edit(T_USAGE.format(cmd=f"{PREFIX}{CMD}"))
        return

    ref, msg_id, comment_id, single = parsed
    await event.edit(T_WORKING)
    try:
        source = await _resolve(ref)
        if comment_id:
            source = await _discussion(source, msg_id)
            msg_id = comment_id
        ids = await _collect(source, msg_id, single)
        if not ids:
            await event.edit(T_NOT_FOUND)
            return
        await client(functions.messages.ForwardMessagesRequest(
            from_peer=source,
            id=ids,
            to_peer=await _resolve(event.chat_id),
            drop_author=True,
            top_msg_id=_topic_id(event),
        ))
    except Exception as exc:
        stats["fails"] += 1
        stats["reason"] = reason(exc)
        protected = isinstance(exc, errors.ChatForwardsRestrictedError)
        await fail(T_FAILED, exc, event.job.entry, T_PROTECTED_HINT if protected else T_HINT)
    else:
        stats["sent"] += len(ids)
        stats["last"] = time.time()
        await event.edit(T_DONE.format(count=len(ids)))


@command(STATUS, order=90)
async def forward_status(event, args):
    rows = [
        (S_SENT, stats["sent"]),
        (S_LAST, ui.ago(stats["last"])),
        (S_FAILS, stats["fails"]),
    ]
    if stats["reason"]:
        rows.append((S_LAST_FAIL, html.escape(stats["reason"])))
    rows.append((S_RULE, S_RULE_TEXT))
    await event.edit(ui.card(S_TITLE, rows))
