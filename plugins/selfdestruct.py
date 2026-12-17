# Astro Userbot
# © جميع الحقوق محفوظة
import asyncio
import html
import tempfile
import time

from telethon import errors, types, utils

from core.api import PREFIX, client, command, events, fail, group, listener, notify, reason, scope, ui, vault_send

ON = "الذاتيات تفعيل"
OFF = "الذاتيات ايقاف"
PULL = "ذاتيات"
STATUS = "حالة الذاتيات"

T_ON = "✅ تم تفعيل حفظ الذاتيات\nاي صورة او فيديو او بصمة صوتية ذاتية التدمير توصلك في الخاص رح تنحفظ في قناة التخزين"
T_OFF = "⛔ تم ايقاف حفظ الذاتيات"
T_SAVED = "✅ تم حفظ {kind} ذاتية التدمير من {name}\nالمكان: قناة التخزين"
T_FAILED = "❌ فشل حفظ {kind} ذاتية التدمير من {name}"
T_FAILED_HINT = "الوسائط الذاتية بتنحذف بعد ما تنفتح، فاذا فشل الحفظ ممكن تكون ضاعت. جرب تتأكد ان الاتصال ثابت"
T_CAPTION = (
    "📥 <b>وسائط ذاتية التدمير</b>\n"
    "المرسل: {name}\n"
    "النوع: {kind}\n"
    "مدة الظهور: {ttl}\n"
    "وقت الارسال: {time}"
)
T_PULL_USAGE = "الصيغة الصحيحة:\n<code>{cmd} ايدي او يوزر الحساب</code>"
T_PULL_BUSY = "⚠️ في عملية سحب شغالة، استنى لتخلص"
T_PULL_NOT_USER = "❌ الذاتيات موجودة بس في المحادثات الخاصة، حط ايدي او يوزر شخص (مش بوت ولا قروب ولا حسابك)"
T_PULL_BAD_TARGET = "❌ ما قدرت الاقي الحساب"
T_PULL_TARGET_HINT = "تأكد من اليوزر او الايدي. الايدي بيشتغل بس اذا في محادثة سابقة معه"
T_PULL_SEARCH = "⏳ جاري البحث في محادثة {name}...\nفحصت {scanned} رسالة، ولقيت {found} ذاتية"
T_PULL_FAILED = "❌ وقف سحب الذاتيات من {name}"
T_PULL_FAILED_HINT = "عيد الامر، اللي انحفظ ما رح ينحفظ مرتين"
T_PULL_NOTE = "ℹ️ اللي انفتحت او خلص وقتها تيليجرام بيحذفها وما بترجع"

K_PHOTO = "صورة"
K_VIDEO = "فيديو"
K_VOICE = "بصمة صوتية"
K_NOTE = "فيديو دائري"
K_FILE = "ملف"
TTL_ONCE = "مرة واحدة"

R_TITLE = "نتيجة سحب الذاتيات"
R_TARGET = "المحادثة"
R_SCANNED = "الرسائل المفحوصة"
R_SAVED = "انحفظ هلأ"
R_ALREADY = "محفوظ من قبل"
R_GONE = "مفتوحة او منتهية (ما بتنسحب)"
R_FAILED = "فشل حفظها"
R_LAST_FAIL = "سبب آخر فشل"

S_TITLE = "حالة الذاتيات"
S_STATE = "الحفظ التلقائي"
S_PLACE = "مكان الحفظ"
S_PLACE_TEXT = "قناة التخزين"
S_SESSION = "المحفوظ منذ آخر تشغيل"
S_TOTAL = "اجمالي المحفوظ"
S_LAST = "آخر حفظ"
S_FAILS = "مرات الفشل منذ آخر تشغيل"
S_LAST_FAIL = "سبب آخر فشل"
S_PULL = "سحب من محادثة"
S_RULE = "ما يتم حفظه"
S_RULE_TEXT = "الصور والفيديوهات والبصمات الصوتية الذاتية التدمير في المحادثات الخاصة فقط"

ONCE = 2147483647  # Telegram uses this ttl for "view once" media
KEEP_KEYS = 1000

group("الذاتيات")
store = scope("selfdestruct")
stats = {"saved": 0, "last": 0.0, "fails": 0, "reason": None}
busy = set()
pull_lock = asyncio.Lock()


def _kind(msg):
    if msg.voice:
        return K_VOICE
    if msg.video_note:
        return K_NOTE
    if msg.video:
        return K_VIDEO
    if msg.photo:
        return K_PHOTO
    return K_FILE


def _ttl(media):
    ttl = getattr(media, "ttl_seconds", None) or 0
    return TTL_ONCE if ttl >= ONCE else ui.span(ttl)


def _name(user):
    full = utils.get_display_name(user) or str(user.id)
    return f'<a href="tg://user?id={user.id}">{html.escape(full)}</a>'


def _available(media):
    return bool(getattr(media, "photo", None) or getattr(media, "document", None))


def _is_saved(key):
    return key in store.get("keys", [])


def _mark_saved(key):
    store.set("keys", (store.get("keys", []) + [key])[-KEEP_KEYS:])
    store.set("total", store.get("total", 0) + 1)
    stats["saved"] += 1
    stats["last"] = time.time()


async def _save(msg, sender, kind):
    caption = T_CAPTION.format(
        name=_name(sender),
        kind=kind,
        ttl=_ttl(msg.media),
        time=ui.stamp(msg.date.timestamp()),
    )
    with tempfile.TemporaryDirectory() as tmp:
        for attempt in (0, 1):
            try:
                path = await msg.download_media(file=tmp + "/")
                if not path:
                    raise ValueError("empty download")
                await vault_send(
                    caption,
                    path,
                    voice_note=bool(msg.voice),
                    video_note=bool(msg.video_note),
                    supports_streaming=bool(msg.video),
                )
                return
            except errors.FloodWaitError as exc:
                if attempt:
                    raise
                await asyncio.sleep(min(exc.seconds, 60) + 1)


async def _find_user(ref):
    ref = ref.strip()
    if ref.lstrip("-").isdigit():
        ref = int(ref)
    try:
        return await client.get_entity(ref)
    except ValueError:
        await client.get_dialogs()
        return await client.get_entity(ref)


@command(ON, order=10)
async def selfdestruct_on(event, args):
    store.set("enabled", True)
    await event.edit(T_ON)


@command(OFF, order=20)
async def selfdestruct_off(event, args):
    store.set("enabled", False)
    await event.edit(T_OFF)


@command(PULL, order=25)
async def selfdestruct_pull(event, args):
    if not args:
        await event.edit(T_PULL_USAGE.format(cmd=f"{PREFIX}{PULL}"))
        return
    if pull_lock.locked():
        await event.edit(T_PULL_BUSY)
        return
    async with pull_lock:
        try:
            user = await _find_user(args)
        except Exception as exc:
            await fail(T_PULL_BAD_TARGET, exc, event.job.entry, T_PULL_TARGET_HINT)
            return
        if not isinstance(user, types.User) or user.bot or user.is_self:
            await event.edit(T_PULL_NOT_USER)
            return
        await _pull(event, user)


async def _pull(event, user):
    name = _name(user)
    count = {"scanned": 0, "found": 0, "saved": 0, "already": 0, "gone": 0, "failed": 0}
    last_reason = None
    shown = time.time()
    await event.edit(T_PULL_SEARCH.format(name=name, scanned=0, found=0))
    try:
        async for msg in client.iter_messages(user):
            count["scanned"] += 1
            if time.time() - shown >= 5:
                shown = time.time()
                await event.edit(T_PULL_SEARCH.format(name=name, scanned=count["scanned"], found=count["found"]))
            if msg.out or not getattr(msg.media, "ttl_seconds", None):
                continue
            count["found"] += 1
            key = f"{user.id}:{msg.id}"
            if _is_saved(key) or key in busy:
                count["already"] += 1
                continue
            if not _available(msg.media):
                count["gone"] += 1
                continue
            busy.add(key)
            try:
                await _save(msg, user, _kind(msg))
            except Exception as exc:
                count["failed"] += 1
                last_reason = reason(exc)
                stats["fails"] += 1
                stats["reason"] = last_reason
            else:
                count["saved"] += 1
                _mark_saved(key)
            finally:
                busy.discard(key)
    except Exception as exc:
        stats["fails"] += 1
        stats["reason"] = reason(exc)
        await fail(T_PULL_FAILED.format(name=name), exc, event.job.entry, T_PULL_FAILED_HINT)
        return
    rows = [
        (R_TARGET, name),
        (R_SCANNED, count["scanned"]),
        (R_SAVED, count["saved"]),
        (R_ALREADY, count["already"]),
        (R_GONE, count["gone"]),
        (R_FAILED, count["failed"]),
    ]
    if last_reason:
        rows.append((R_LAST_FAIL, html.escape(last_reason)))
    rows.append(T_PULL_NOTE)
    await event.edit(ui.card(R_TITLE, rows), link_preview=False)


@command(STATUS, order=30)
async def selfdestruct_status(event, args):
    rows = [
        (S_STATE, ui.flag(store.get("enabled", False))),
        (S_PLACE, S_PLACE_TEXT),
        (S_SESSION, stats["saved"]),
        (S_TOTAL, store.get("total", 0)),
        (S_LAST, ui.ago(stats["last"])),
        (S_FAILS, stats["fails"]),
    ]
    if stats["reason"]:
        rows.append((S_LAST_FAIL, html.escape(stats["reason"])))
    rows.append((S_PULL, f"<code>{PREFIX}{PULL}</code>"))
    rows.append((S_RULE, S_RULE_TEXT))
    await event.edit(ui.card(S_TITLE, rows), link_preview=False)


@listener(events.NewMessage(incoming=True))
async def on_message(event):
    if not event.is_private or not store.get("enabled", False):
        return
    msg = event.message
    if not msg.media or not getattr(msg.media, "ttl_seconds", None):
        return
    sender = await event.get_sender()
    if sender is None or getattr(sender, "bot", False) or getattr(sender, "is_self", False):
        return
    key = f"{sender.id}:{msg.id}"
    if key in busy or _is_saved(key):
        return
    busy.add(key)
    kind = _kind(msg)
    name = _name(sender)
    try:
        await _save(msg, sender, kind)
    except Exception as exc:
        stats["fails"] += 1
        stats["reason"] = reason(exc)
        await fail(T_FAILED.format(kind=kind, name=name), exc, hint=T_FAILED_HINT)
    else:
        _mark_saved(key)
        await notify(T_SAVED.format(kind=kind, name=name))
    finally:
        busy.discard(key)
        