# Astro Userbot
# © جميع الحقوق محفوظة
"""Download a video or its audio from a link, with a quality choice first.

Commands (typed in any chat, the file is sent back to that same chat):
    .تنزيل فيديو <link>   -> lists the available qualities, pick with .جودة <number>
    .تنزيل صوت <link>     -> lists the available bitrates, pick with .جودة <number>
    .جودة <number>         -> start the pending download with that quality
    .الغاء التنزيل         -> cancel the pending choice or the running download
    .حالة التنزيل          -> status card

An optional quality can be typed with the link to skip the question, for
example ".تنزيل فيديو 720 <link>" or ".تنزيل صوت 192 <link>".
The link can also come from the message the command replies to.
"""
import asyncio
import html
import ipaddress
import logging
import os
import re
import shutil
import tempfile
import time
from pathlib import Path
from urllib.parse import urlparse

from telethon import Button, types

from core.api import PREFIX, client, command, fail, flow, group, reason, ui

CMD_VIDEO = "تنزيل فيديو"
CMD_AUDIO = "تنزيل صوت"
CMD_QUALITY = "جودة"
CMD_CANCEL = "الغاء التنزيل"
STATUS = "حالة التنزيل"

MAX_BYTES = 1024 * 1024 * 1024  # 1 GB: Telegram allows more, the free host does not
CHOICE_TTL = 300  # seconds the quality question stays open
MAX_OPTIONS = 8
AUDIO_BITRATES = (320, 256, 192, 160, 128, 96, 64)

T_USAGE = (
    "الصيغة الصحيحة:\n"
    "<code>{prefix}{video} رابط الفيديو</code>\n"
    "<code>{prefix}{audio} رابط الفيديو</code>\n"
    "او رد على رسالة فيها الرابط بنفس الامر، وبعدها اختار الجودة بـ "
    "<code>{prefix}{quality} الرقم</code>"
)
T_PROBING = "⏳ جاري فحص الرابط وجلب الجودات المتاحة..."
T_BUSY = (
    "⏳ في تنزيل شغال هلقيت، استنى يخلص او الغيه بـ "
    "<code>{prefix}{cancel}</code>"
)
T_NO_PENDING = (
    "❌ ما في تنزيل بانتظار اختيار الجودة\n"
    "الحل: اكتب <code>{prefix}{video} الرابط</code> او "
    "<code>{prefix}{audio} الرابط</code> اول، وبعد ما تطلع الجودات اختار الرقم"
)
T_EXPIRED = "❌ انتهت مدة اختيار الجودة ({minutes} دقايق)\nالحل: اكتب امر التنزيل مع الرابط من جديد"
T_BAD_NUMBER = "❌ رقم الجودة غير صحيح\nالحل: اختار رقم من 1 الى {count} بـ <code>{prefix}{quality} الرقم</code>"
T_TOO_BIG = (
    "❌ هاي الجودة حجمها التقريبي {size} وهو اكبر من حد التنزيل {limit}\n"
    "الحل: اختار جودة اقل بـ <code>{prefix}{quality} الرقم</code>"
)
T_CANCELLED_PENDING = "✅ تم الغاء التنزيل قبل ما يبدأ"
T_CANCELLED = "✅ تم الغاء التنزيل"
T_CANCELLING = "⏳ جاري الغاء التنزيل..."
T_NOTHING_TO_CANCEL = "ℹ️ ما في تنزيل شغال ولا اختيار جودة مفتوح حتى الغيه"
T_DOWNLOADING = "⏳ جاري تنزيل {kind} بجودة {quality}...\n{title}"
T_PROGRESS = "⏳ جاري تنزيل {kind} بجودة {quality}: {percent}%\n{title}"
T_UPLOADING = "⏳ خلص التنزيل، جاري رفع الملف للمحادثة ({size})...\n{title}"
T_UPLOAD_PROGRESS = "⏳ جاري رفع الملف للمحادثة: {percent}% ({size})\n{title}"
T_DONE = "✅ تم تنزيل {kind} وارساله لنفس المحادثة\nالجودة: {quality}\nالحجم: {size}\n{title}"
T_FAILED = "❌ فشل تنزيل {kind}"
T_HINT = "تأكد ان الرابط صحيح وان المحتوى عام، وجرب جودة اقل اذا الملف كبير"
T_NO_LIBRARY = (
    "❌ مكتبة التنزيل yt-dlp مش مثبتة على الخدمة\n"
    "السبب: الامر وصل بالتحديث بس المكتبة بتنثبت بس مع نشر جديد\n"
    "الحل: من Render اعمل Manual Deploy لخدمة astro-userbot وبعدها جرب من جديد"
)
T_PRIVATE_URL = (
    "❌ هذا الرابط داخلي او محلي وما بينزل منه\n"
    "الحل: ابعت رابط عام من الانترنت"
)
T_AUDIO_ONLY = (
    "❌ الرابط هذا صوت بس، ما فيه فيديو\n"
    "الحل: نزله بـ <code>{prefix}{audio} الرابط</code>"
)
T_NO_MEDIA = "❌ ما لقيت فيديو او صوت قابل للتنزيل في هذا الرابط\nالحل: تأكد من الرابط وجرب رابط ثاني"

S_TITLE = "حالة التنزيل"
S_LIBRARY = "مكتبة yt-dlp"
S_FFMPEG = "دمج الصوت والصورة (ffmpeg)"
S_JS = "محرك جافاسكربت ليوتيوب"
S_COOKIES = "كوكيز يوتيوب"
S_PROXY = "بروكسي يوتيوب"
S_STATE = "الحالة الان"
S_IDLE = "جاهز، ما في تنزيل شغال"
S_WAITING = "بانتظار اختيار جودة ({kind})"
S_WORKING = "بينزل {kind} بجودة {quality}"
S_DONE = "ملفات نزلت منذ آخر تشغيل"
S_LAST = "آخر تنزيل"
S_FAILS = "مرات الفشل منذ آخر تشغيل"
S_LAST_FAIL = "سبب آخر فشل"
S_LIMIT = "حد حجم الملف الواحد"
S_RULE = "طريقة العمل"
S_RULE_TEXT = (
    "اكتب .تنزيل فيديو او .تنزيل صوت مع الرابط في اي محادثة، اختار الجودة بـ .جودة الرقم، "
    "والملف بينبعت لنفس المحادثة. اختيار الجودة صالح 5 دقايق"
)

KIND_VIDEO = "الفيديو"
KIND_AUDIO = "الصوت"

URL_RE = re.compile(r"https?://[^\s<>\"']+|www\.[^\s<>\"']+", re.I)
BARE_RE = re.compile(
    r"(?:youtube\.com|youtu\.be|tiktok\.com|instagram\.com|facebook\.com|fb\.watch|"
    r"twitter\.com|x\.com|vimeo\.com|soundcloud\.com|twitch\.tv|reddit\.com)/[^\s<>\"']+",
    re.I,
)
DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")

group("التنزيل")
log = logging.getLogger("astro.download")
stats = {"done": 0, "last": 0.0, "fails": 0, "reason": None}
pending = None  # quality question waiting for .جودة <number>
active = None  # download running now: {"kind", "quality", "cancel"}
_lock = asyncio.Lock()


class Problem(Exception):
    """A failure with a ready Arabic cause and fix, shown as-is."""

    def __init__(self, cause, hint=None):
        super().__init__(cause)
        self.cause = cause
        self.hint = hint


class _Cancelled(Exception):
    pass


# ---- small helpers -----------------------------------------------------------


def _fmt(**kw):
    base = {"prefix": PREFIX, "video": CMD_VIDEO, "audio": CMD_AUDIO,
            "quality": CMD_QUALITY, "cancel": CMD_CANCEL}
    base.update(kw)
    return base


def _size(num):
    if not num:
        return "غير معروف"
    num = float(num)
    for unit in ("B", "KB", "MB", "GB"):
        if num < 1024 or unit == "GB":
            return f"{num:.0f} {unit}" if unit in ("B", "KB") else f"{num:.1f} {unit}"
        num /= 1024


def _duration(seconds):
    if not seconds:
        return None
    seconds = int(seconds)
    hours, rest = divmod(seconds, 3600)
    minutes, secs = divmod(rest, 60)
    return f"{hours}:{minutes:02d}:{secs:02d}" if hours else f"{minutes}:{secs:02d}"


def _extract_url(text):
    text = text or ""
    found = URL_RE.search(text) or BARE_RE.search(text)
    if not found:
        return None, text
    url = found[0].rstrip(").,،؛!?؟»\"'")
    rest = (text[:found.start()] + " " + text[found.end():]).strip()
    if not url.lower().startswith(("http://", "https://")):
        url = "https://" + url
    return url, rest


def _check_url(url):
    host = (urlparse(url).hostname or "").lower()
    if not host or host == "localhost" or host.endswith((".local", ".internal")):
        raise Problem(T_PRIVATE_URL)
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return
    if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
        raise Problem(T_PRIVATE_URL)


def _wanted_quality(rest, kind):
    """Optional quality typed with the link, e.g. 720 / 720p for video, 192 for audio."""
    found = re.search(r"\b(\d{2,4})\s*p?\b", (rest or "").translate(DIGITS))
    return int(found[1]) if found else None


def _safe_name(title, ext):
    name = re.sub(r'[\\/:*?"<>|\x00-\x1f]', " ", title or "")
    name = " ".join(name.split()).strip(" .")[:80].strip(" .") or "media"
    return f"{name}.{ext.lower().lstrip('.') or 'bin'}"


def _ffmpeg():
    return shutil.which("ffmpeg") is not None


# ---- yt-dlp: probe ------------------------------------------------------------


# YouTube walls off datacenter IPs (Render included) with a bot check. Other
# player clients sometimes get through, so they are tried in this order.
YOUTUBE_CLIENTS = (None, "tv", "web_embedded", "android_vr", "mweb")
_cookie_file = None


def _is_youtube(url):
    host = (urlparse(url).hostname or "").lower()
    return host in ("youtube.com", "www.youtube.com", "m.youtube.com",
                    "music.youtube.com", "youtu.be", "www.youtu.be",
                    "youtube-nocookie.com", "www.youtube-nocookie.com")


def _js_runtimes():
    """yt-dlp needs a JS runtime for YouTube; Render ships node and bun, not deno."""
    found = {}
    for name in ("deno", "node", "bun"):
        path = shutil.which(name)
        if path:
            found[name] = {"path": path}
    return found


def _cookies():
    """Optional YouTube cookies from the host environment, never from chat.

    YOUTUBE_COOKIES holds Netscape-format cookie text, or YOUTUBE_COOKIES_FILE
    points at a file. Written once to a private temp file for yt-dlp.
    """
    global _cookie_file
    if _cookie_file:
        return _cookie_file
    path = os.getenv("YOUTUBE_COOKIES_FILE", "").strip()
    if path and os.path.isfile(path):
        _cookie_file = path
        return path
    text = os.getenv("YOUTUBE_COOKIES", "").strip()
    if not text:
        return None
    fd, path = tempfile.mkstemp(prefix="astro-cookies-", suffix=".txt")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(text if text.endswith("\n") else text + "\n")
    os.chmod(path, 0o600)
    _cookie_file = path
    return path


def _proxy():
    """Optional residential proxy for YouTube only, from the host environment."""
    return os.getenv("YOUTUBE_PROXY", "").strip() or None


def _base_opts(yt_client=None, url=None):
    opts = {
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,
        "noplaylist": True,
        "socket_timeout": 30,
        "retries": 3,
        "fragment_retries": 3,
        "extractor_retries": 2,
    }
    runtimes = _js_runtimes()
    if runtimes:
        opts["js_runtimes"] = runtimes
    try:
        import yt_dlp_ejs  # noqa: F401
    except ImportError:
        # challenge scripts are fetched from yt-dlp's own GitHub when needed
        opts["remote_components"] = ["ejs:github"]
    cookies = _cookies()
    if cookies:
        opts["cookiefile"] = cookies
    if yt_client:
        opts["extractor_args"] = {"youtube": {"player_client": [yt_client]}}
    proxy = _proxy()
    if proxy and url and _is_youtube(url):
        opts["proxy"] = proxy
    return opts


def _bot_wall(exc):
    text = str(exc).lower()
    return any(mark in text for mark in (
        "sign in to confirm", "not a bot", "confirm your age",
        "http error 403", "403: forbidden", "captcha",
    ))


def _probe(url):
    try:
        import yt_dlp
    except ImportError:
        raise Problem(T_NO_LIBRARY)
    clients = YOUTUBE_CLIENTS if _is_youtube(url) else (None,)
    last = None
    for yt_client in clients:
        try:
            with yt_dlp.YoutubeDL(_base_opts(yt_client, url)) as ydl:
                info = ydl.extract_info(url, download=False)
        except Exception as exc:
            last = exc
            if _bot_wall(exc) and yt_client is not clients[-1]:
                log.info("youtube bot wall with client %s, trying next", yt_client)
                continue
            raise
        if info and info.get("entries"):
            entries = [e for e in info["entries"] if e]
            info = entries[0] if entries else None
        if not info:
            raise Problem(T_NO_MEDIA)
        info["_astro_client"] = yt_client
        return info
    raise last


def _format_size(fmt, duration=0):
    size = fmt.get("filesize") or fmt.get("filesize_approx")
    if size:
        return size
    rate = fmt.get("tbr") or fmt.get("abr") or 0  # kbps
    return int(rate * 1000 * duration / 8) if rate and duration else 0


def _video_options(info):
    formats = info.get("formats") or []
    merge = _ffmpeg()
    duration = info.get("duration") or 0
    best_audio = max(
        (_format_size(f, duration) for f in formats
         if f.get("acodec") not in (None, "none") and f.get("vcodec") in (None, "none")),
        default=0,
    )
    by_height = {}
    for fmt in formats:
        height = fmt.get("height")
        if not height or fmt.get("vcodec") in (None, "none"):
            continue
        if not merge and fmt.get("acodec") in (None, "none"):
            continue  # without ffmpeg only ready-made files with sound can be sent
        by_height.setdefault(int(height), []).append(fmt)

    options = []
    for height in sorted(by_height, reverse=True)[:MAX_OPTIONS]:
        group_fmts = by_height[height]
        # representative for the size estimate: mp4/h264 first, then highest bitrate
        rep = max(group_fmts, key=lambda f: (
            f.get("ext") == "mp4",
            str(f.get("vcodec") or "").startswith(("avc", "h264")),
            f.get("fps") or 0,
            f.get("tbr") or 0,
        ))
        size = _format_size(rep, duration)
        if size and rep.get("acodec") in (None, "none"):
            size += best_audio
        if merge:
            selector = (
                f"bestvideo[height={height}][ext=mp4]+bestaudio[ext=m4a]/"
                f"bestvideo[height={height}]+bestaudio/best[height={height}]/"
                f"bestvideo[height<={height}]+bestaudio/best[height<={height}]"
            )
        else:
            selector = (
                f"best[height={height}][vcodec!=none][acodec!=none]/"
                f"best[height<={height}][vcodec!=none][acodec!=none]"
            )
        fps = rep.get("fps") or 0
        label = f"{height}p{int(fps) if fps and fps > 30 else ''}"
        options.append({
            "label": label, "value": height, "format": selector, "size": size or None,
            "width": rep.get("width"), "height": height,
        })

    if not options:
        # audio-only only when every format says so; a direct file reports no codecs
        audio_only = formats and all(f.get("vcodec") == "none" for f in formats)
        if audio_only:
            raise Problem(T_AUDIO_ONLY.format(**_fmt()))
        # single-file sites (direct mp4, TikTok, Instagram...): one best option
        options.append({
            "label": "أفضل جودة متاحة", "value": None,
            "format": "bestvideo+bestaudio/best" if merge else "best",
            "size": _format_size(info) or None,
            "width": info.get("width"), "height": info.get("height"),
        })
    return options


def _audio_options(info):
    formats = info.get("formats") or []
    if not _ffmpeg():
        return [{
            "label": "أفضل صوت متاح", "value": None, "format": "bestaudio/best",
            "size": None, "width": None, "height": None,
        }]
    rates = [
        f.get("abr") or (f.get("tbr") if f.get("vcodec") in (None, "none") else 0) or 0
        for f in formats
        if f.get("acodec") not in (None, "none")
    ]
    top = max(rates, default=0)
    if top:
        chosen = [b for b in AUDIO_BITRATES if b <= top * 1.05][:5] or [AUDIO_BITRATES[-1]]
    else:
        chosen = [320, 192, 128]
    duration = info.get("duration") or 0
    return [{
        "label": f"{bitrate} kbps MP3", "value": bitrate, "format": "bestaudio/best",
        "size": int(duration * bitrate * 1000 / 8) if duration else None,
        "width": None, "height": None,
    } for bitrate in chosen]


# ---- yt-dlp: download ----------------------------------------------------------


def _download(url, kind, option, folder, hook, yt_client=None):
    try:
        import yt_dlp
    except ImportError:
        raise Problem(T_NO_LIBRARY)
    if _is_youtube(url):
        clients = [yt_client] + [c for c in YOUTUBE_CLIENTS if c != yt_client]
    else:
        clients = [None]
    last = None
    for client_name in clients:
        try:
            return _download_once(yt_dlp, url, kind, option, folder, hook, client_name)
        except (_Cancelled, Problem):
            raise
        except Exception as exc:
            if active and active.get("cancel"):
                raise _Cancelled()
            last = exc
            if not _bot_wall(exc) or client_name is clients[-1]:
                raise
            log.info("youtube bot wall on download with client %s, trying next", client_name)
            for stale in Path(folder).glob("media.*"):
                stale.unlink(missing_ok=True)
    raise last


def _download_once(yt_dlp, url, kind, option, folder, hook, yt_client):
    opts = _base_opts(yt_client, url)
    opts.update({
        "format": option["format"],
        "outtmpl": os.path.join(folder, "media.%(ext)s"),
        "max_filesize": MAX_BYTES,
        "concurrent_fragment_downloads": 4,
        "progress_hooks": [hook],
        "overwrites": True,
    })
    if kind == "video" and _ffmpeg():
        opts["merge_output_format"] = "mp4"
    if kind == "audio" and _ffmpeg() and option["value"]:
        opts["postprocessors"] = [{
            "key": "FFmpegExtractAudio",
            "preferredcodec": "mp3",
            "preferredquality": str(option["value"]),
        }]
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=True)
    except Problem:
        raise
    except Exception:
        if active and active.get("cancel"):
            raise _Cancelled()
        raise
    if info and info.get("entries"):
        entries = [e for e in info["entries"] if e]
        info = entries[0] if entries else info

    path = None
    for item in (info or {}).get("requested_downloads") or []:
        candidate = item.get("filepath")
        if candidate and os.path.isfile(candidate):
            path = candidate
            break
    if path is None:
        files = [p for p in Path(folder).iterdir()
                 if p.is_file() and p.suffix not in (".part", ".ytdl")]
        if not files:
            raise Problem(T_NO_MEDIA)
        path = str(max(files, key=lambda p: p.stat().st_size))
    if os.path.getsize(path) > MAX_BYTES:
        raise Problem(T_TOO_BIG.format(size=_size(os.path.getsize(path)),
                                       limit=_size(MAX_BYTES), **_fmt()))
    final = Path(folder) / _safe_name((info or {}).get("title"), Path(path).suffix)
    if str(final) != path:
        os.replace(path, final)
        path = str(final)
    return path, info or {}


def _arabic_error(exc):
    """(cause, hint) for the yt-dlp failures a user actually meets, else None."""
    text = str(exc).lower()
    if "sign in to confirm" in text or "not a bot" in text or "confirm your age" in text:
        return ("يوتيوب حاجب عنوان خادم Render وطالب تأكيد انك مش روبوت، "
                "وجربت طرق يوتيوب البديلة وما نفعت من هذا العنوان",
                "الحل الدائم كوكيز حساب يوتيوب تنحط بمتغير YOUTUBE_COOKIES على Render "
                "(مش بالشات)، او بروكسي سكني. باقي المواقع بتشتغل عادي")
    if "private" in text or "login required" in text or "members-only" in text or "join this channel" in text:
        return ("المحتوى خاص او للمشتركين وبيحتاج تسجيل دخول", "ابعت رابط محتوى عام")
    if "unsupported url" in text:
        return ("الموقع هذا غير مدعوم للتنزيل", "جرب رابط مباشر للفيديو من موقع ثاني")
    if "not available in your country" in text or "geo" in text and "restrict" in text:
        return ("المحتوى محجوب في بلد الخادم", "جرب رابط ثاني لنفس المحتوى")
    if "video unavailable" in text or "has been removed" in text or "404" in text:
        return ("الفيديو غير متاح او انحذف من المصدر", "تأكد من الرابط")
    if "larger than max-filesize" in text or "file is larger" in text:
        return (f"الملف اكبر من حد التنزيل {_size(MAX_BYTES)}", "اختار جودة اقل")
    if "requested format is not available" in text:
        return ("الجودة المختارة ما عادت متاحة لهذا الرابط", "اكتب امر التنزيل من جديد واختار جودة ثانية")
    if "ffmpeg" in text and ("not found" in text or "not installed" in text):
        return ("اداة دمج الصوت والصورة ffmpeg غير موجودة على الخدمة", "جرب جودة اقل جاهزة بصوتها")
    if "403" in text or "unable to download" in text or "unable to extract" in text:
        return ("الموقع رفض التنزيل من الخادم او غير طريقة العرض",
                "جرب بعد شوي، واذا تكرر فالموقع مانع التنزيل من الخوادم")
    return None


async def _report(event, kind, exc):
    stats["fails"] += 1
    stats["reason"] = reason(exc)
    if isinstance(exc, Problem):
        text = exc.cause if exc.cause.startswith("❌") else f"❌ {exc.cause}"
        if exc.hint:
            text += f"\nالحل: {exc.hint}"
        await event.edit(text)
        return
    known = _arabic_error(exc)
    if known:
        cause, hint = known
        stats["reason"] = cause
        await event.edit(f"{T_FAILED.format(kind=kind)}\nالسبب: {cause}\nالحل: {hint}")
        return
    await fail(T_FAILED.format(kind=kind), exc, event.job.entry, T_HINT)


# ---- sending -------------------------------------------------------------------


async def _resolve(ref):
    try:
        return await client.get_input_entity(ref)
    except ValueError:
        await client.get_dialogs()
        return await client.get_input_entity(ref)


def _topic_id(event):
    header = getattr(getattr(event, "message", None), "reply_to", None)
    if not header or not getattr(header, "forum_topic", False):
        return None
    return header.reply_to_top_id or header.reply_to_msg_id


async def _run(event, job, option):
    """Download the chosen quality and send it to the chat the command came from."""
    global active
    kind = job["kind"]
    kind_ar = KIND_VIDEO if kind == "video" else KIND_AUDIO
    title = html.escape(job["title"][:300])
    if _lock.locked():
        await event.edit(T_BUSY.format(**_fmt()))
        return False
    async with _lock:
        active = {"kind": kind, "quality": option["label"], "cancel": False}
        loop = asyncio.get_running_loop()
        shown = {"at": 0.0, "percent": -1, "open": True}

        async def progress_edit(text):
            if shown["open"]:
                await event.edit(text)

        def hook(data):
            if active and active.get("cancel"):
                raise _Cancelled()
            if data.get("status") != "downloading":
                return
            total = data.get("total_bytes") or data.get("total_bytes_estimate") or 0
            if not total:
                return
            percent = int((data.get("downloaded_bytes") or 0) * 100 / total)
            now = time.time()
            if percent == shown["percent"] or now - shown["at"] < 10:
                return
            shown.update(at=now, percent=percent)
            text = T_PROGRESS.format(kind=kind_ar, quality=option["label"],
                                     percent=percent, title=title)
            asyncio.run_coroutine_threadsafe(progress_edit(text), loop)

        try:
            await event.edit(T_DOWNLOADING.format(kind=kind_ar, quality=option["label"], title=title))
            with tempfile.TemporaryDirectory(prefix="astro-download-") as folder:
                path, info = await asyncio.to_thread(
                    _download, job["url"], kind, option, folder, hook,
                    job.get("yt_client"))
                if active and active.get("cancel"):
                    raise _Cancelled()
                size = os.path.getsize(path)
                await event.edit(T_UPLOADING.format(size=_size(size), title=title))

                upload_shown = {"at": 0.0, "percent": -1}

                def upload_progress(current, total):
                    if not total:
                        return
                    percent = int(current * 100 / total)
                    now = time.time()
                    if percent == upload_shown["percent"] or now - upload_shown["at"] < 10:
                        return
                    upload_shown.update(at=now, percent=percent)
                    text = T_UPLOAD_PROGRESS.format(percent=percent, size=_size(total), title=title)
                    asyncio.ensure_future(progress_edit(text))

                duration = int(info.get("duration") or job.get("duration") or 0)
                if kind == "video":
                    attributes = [types.DocumentAttributeVideo(
                        duration=duration,
                        w=int(option.get("width") or info.get("width") or 0),
                        h=int(option.get("height") or info.get("height") or 0),
                        supports_streaming=True,
                    )]
                    caption = f"🎬 {title}\nالجودة: {option['label']}"
                else:
                    attributes = [types.DocumentAttributeAudio(
                        duration=duration,
                        title=(info.get("track") or info.get("title") or job["title"])[:120],
                        performer=(info.get("artist") or info.get("uploader")
                                   or info.get("channel") or "")[:120] or None,
                    )]
                    caption = f"🎵 {title}\nالجودة: {option['label']}"
                await client.send_file(
                    await _resolve(job.get("send_to") or job["chat_id"]),
                    path,
                    caption=caption[:1000],
                    attributes=attributes,
                    supports_streaming=(kind == "video"),
                    reply_to=None if job.get("send_to") else job.get("topic_id"),
                    progress_callback=upload_progress,
                )
        except _Cancelled:
            shown["open"] = False
            await event.edit(T_CANCELLED)
            return True
        except Exception as exc:
            shown["open"] = False
            await _report(event, kind_ar, exc)
            return True
        finally:
            shown["open"] = False
            active = None
        stats["done"] += 1
        stats["last"] = time.time()
        await event.edit(T_DONE.format(kind=kind_ar, quality=option["label"],
                                       size=_size(size), title=title))
        return True


# ---- commands ------------------------------------------------------------------


async def _start(event, args, kind):
    global pending
    kind_ar = KIND_VIDEO if kind == "video" else KIND_AUDIO
    url, rest = _extract_url(args)
    if not url:
        replied = await event.get_reply_message() if getattr(event, "is_reply", False) else None
        if replied:
            urls = " ".join(
                e.url for e in (replied.entities or [])
                if isinstance(e, types.MessageEntityTextUrl)
            )
            url, rest = _extract_url(f"{replied.raw_text or ''} {urls}")
    if not url:
        await event.edit(T_USAGE.format(**_fmt()))
        return
    if active is not None:
        await event.edit(T_BUSY.format(**_fmt()))
        return
    await event.edit(T_PROBING)
    try:
        _check_url(url)
        info = await asyncio.to_thread(_probe, url)
        options = _video_options(info) if kind == "video" else _audio_options(info)
    except Exception as exc:
        await _report(event, kind_ar, exc)
        return

    job = {
        "kind": kind,
        "url": url,
        "title": info.get("title") or "بدون عنوان",
        "duration": info.get("duration"),
        "chat_id": event.chat_id,
        "topic_id": _topic_id(event),
        "options": options,
        "yt_client": info.get("_astro_client"),
        "until": time.time() + CHOICE_TTL,
    }
    wanted = _wanted_quality(rest, kind)
    chosen = next((o for o in options if o["value"] == wanted), None) if wanted else None
    if chosen is not None or len(options) == 1:
        pending = None
        await _run(event, job, chosen or options[0])
        return

    pending = job
    rows = [f"🎬 {html.escape(job['title'][:200])}"]
    meta = []
    if _duration(job["duration"]):
        meta.append(f"المدة: {_duration(job['duration'])}")
    if info.get("extractor_key") or info.get("extractor"):
        meta.append(f"المصدر: {html.escape(str(info.get('extractor_key') or info.get('extractor')))}")
    if meta:
        rows.append(" | ".join(meta))
    rows.append("")
    for i, option in enumerate(options, 1):
        line = f"{i}) {option['label']}"
        if option.get("size"):
            line += f" — تقريبا {_size(option['size'])}"
            if option["size"] > MAX_BYTES:
                line += " ⛔ اكبر من الحد"
        rows.append(line)
    rows.append("")
    rows.append(
        f"اختار الجودة بـ <code>{PREFIX}{CMD_QUALITY} الرقم</code> "
        f"(مثال: <code>{PREFIX}{CMD_QUALITY} 1</code>)"
    )
    rows.append(f"للالغاء: <code>{PREFIX}{CMD_CANCEL}</code>")
    rows.append(
        f"الاختيار صالح {CHOICE_TTL // 60} دقايق، والملف بينبعت لنفس المحادثة اللي كتبت فيها الامر"
    )
    await event.edit(ui.card(f"اختر جودة {kind_ar}", rows))


# ---- button flow in the companion (admin) bot ---------------------------------
# Main-menu button "⬇️ التنزيل": asks for a link, then video or audio, then the
# qualities as buttons. The file is sent into the bot chat itself. The typed
# commands above keep working exactly as before.

F_ASK_LINK = "⬇️ ابعت رابط الفيديو اللي بدك تنزله\nمن يوتيوب او تيك توك او انستغرام او اي موقع"
F_BAD_LINK = "❌ ما لقيت رابط بالرسالة\nابعت الرابط لحاله من جديد"
F_KIND = "🎬 {title}\n\nبدك تنزله فيديو ولا صوت؟"
F_QUALITY = "🎬 {title}\n\nاختار {kind}:"
F_AGAIN = "⬇️ تنزيل ثاني"
F_HOME = "🏠 القائمة الرئيسية"
F_CANCEL = "❌ الغاء"
F_VIDEO = "🎬 فيديو"
F_AUDIO = "🎵 صوت"

_flow_state = {}


class _FlowEvent:
    """Adapter so _run/_report can write progress into the bot panel message."""

    def __init__(self, bot, chat, msg):
        self.bot, self.chat_id, self.msg = bot, chat, msg
        self.job = type("Job", (), {"entry": None})()
        self.last = ""

    async def edit(self, text=None, *args, **kwargs):
        self.last = text or ""
        try:
            await self.bot.edit_message(self.chat_id, self.msg, self.last,
                                        buttons=None, link_preview=False)
        except Exception:
            pass
        return None


async def _flow_show(bot, chat, msg, text, buttons):
    try:
        await bot.edit_message(chat, msg, text, buttons=buttons, link_preview=False)
    except Exception:
        log.exception("download flow could not edit the panel message")


def _flow_buttons(*rows):
    return [list(row) for row in rows]


def _done_buttons():
    return _flow_buttons(
        [Button.inline(F_AGAIN, data=b"f:download:start")],
        [Button.inline(F_HOME, data=b"m:0")],
    )


class _DownloadFlow:
    async def start(self, event):
        _flow_state.clear()
        me = await event.client.get_me()
        _flow_state.update(bot_id=me.id, chat=event.chat_id, msg=event.message_id)
        await _flow_show(event.client, event.chat_id, event.message_id, F_ASK_LINK,
                         _flow_buttons([Button.inline(F_CANCEL, data=b"m:0")]))
        return {"chat": event.chat_id, "msg": event.message_id}

    async def text(self, event, pend):
        bot, chat, msg = event.client, pend["chat"], pend["msg"]
        url, _ = _extract_url(event.raw_text or "")
        if not url:
            await _flow_show(bot, chat, msg, F_BAD_LINK,
                             _flow_buttons([Button.inline(F_CANCEL, data=b"m:0")]))
            return pend
        try:
            _check_url(url)
        except Problem as exc:
            await _flow_show(bot, chat, msg, f"❌ {exc.cause}\nالحل: {exc.hint or ''}",
                             _done_buttons())
            return None
        _flow_state.update(url=url, chat=chat, msg=msg)
        if not _flow_state.get("bot_id"):
            _flow_state["bot_id"] = (await bot.get_me()).id
        await _flow_show(bot, chat, msg, F_KIND.format(title=html.escape(url[:120])),
                         _flow_buttons(
                             [Button.inline(F_VIDEO, data=b"f:download:kind:video"),
                              Button.inline(F_AUDIO, data=b"f:download:kind:audio")],
                             [Button.inline(F_CANCEL, data=b"f:download:cancel")],
                         ))
        return None

    async def callback(self, event, step):
        bot, chat, msg = event.client, event.chat_id, event.message_id
        _flow_state.update(chat=chat, msg=msg)
        if step == "cancel":
            if active is not None:
                active["cancel"] = True
            _flow_state.clear()
            await _flow_show(bot, chat, msg, T_CANCELLED, _done_buttons())
            return None
        if step.startswith("kind:"):
            return await self._kind(bot, chat, msg, step.split(":", 1)[1])
        if step.startswith("q:"):
            return await self._quality(bot, chat, msg, int(step.split(":", 1)[1]))
        return None

    async def _kind(self, bot, chat, msg, kind):
        kind_ar = KIND_VIDEO if kind == "video" else KIND_AUDIO
        if active is not None:
            await _flow_show(bot, chat, msg, T_BUSY.format(**_fmt()), _done_buttons())
            return None
        await _flow_show(bot, chat, msg, T_PROBING, None)
        adapter = _FlowEvent(bot, chat, msg)
        try:
            info = await asyncio.to_thread(_probe, _flow_state["url"])
            options = _video_options(info) if kind == "video" else _audio_options(info)
        except Exception as exc:
            await _report(adapter, kind_ar, exc)
            await _flow_show(bot, chat, msg, adapter.last, _done_buttons())
            return None
        job = {
            "kind": kind,
            "url": _flow_state["url"],
            "title": info.get("title") or "بدون عنوان",
            "duration": info.get("duration"),
            "chat_id": chat,
            "send_to": _flow_state.get("bot_id"),
            "options": options,
            "yt_client": info.get("_astro_client"),
            "until": time.time() + CHOICE_TTL,
        }
        _flow_state["job"] = job
        if len(options) == 1:
            await self._run_job(bot, chat, msg, job, options[0])
            return None
        rows = []
        for i, option in enumerate(options):
            label = option["label"]
            if option.get("size"):
                label += f" — {_size(option['size'])}"
                if option["size"] > MAX_BYTES:
                    label += " ⛔"
            rows.append([Button.inline(label, data=f"f:download:q:{i}".encode())])
        rows.append([Button.inline(F_CANCEL, data=b"f:download:cancel")])
        title = html.escape(job["title"][:200])
        if _duration(job["duration"]):
            title += f"\nالمدة: {_duration(job['duration'])}"
        await _flow_show(bot, chat, msg,
                         F_QUALITY.format(title=title, kind="الدقة" if kind == "video" else "الجودة"),
                         rows)
        return None

    async def _quality(self, bot, chat, msg, index):
        job = _flow_state.get("job")
        if not job or index >= len(job["options"]):
            await _flow_show(bot, chat, msg, T_NO_PENDING.format(**_fmt()), _done_buttons())
            return None
        option = job["options"][index]
        if option.get("size") and option["size"] > MAX_BYTES:
            text = T_TOO_BIG.format(size=_size(option["size"]),
                                    limit=_size(MAX_BYTES), **_fmt())
            await _flow_show(bot, chat, msg, text, _done_buttons())
            return None
        await self._run_job(bot, chat, msg, job, option)
        return None

    async def _run_job(self, bot, chat, msg, job, option):
        adapter = _FlowEvent(bot, chat, msg)
        await _run(adapter, job, option)
        _flow_state.pop("job", None)
        await _flow_show(bot, chat, msg, adapter.last or T_DONE.format(
            kind=KIND_VIDEO if job["kind"] == "video" else KIND_AUDIO,
            quality=option["label"], size="", title=html.escape(job["title"][:200])),
            _done_buttons())


flow("download", "⬇️ التنزيل", _DownloadFlow(), order=10)


@command(CMD_VIDEO, "تنزيل فيديو من رابط مع اختيار الجودة", order=10)
async def download_video(event, args):
    await _start(event, args, "video")


@command(CMD_AUDIO, "تنزيل صوت من رابط مع اختيار الجودة", order=20)
async def download_audio(event, args):
    await _start(event, args, "audio")


@command(CMD_QUALITY, "اختيار رقم الجودة للتنزيل المنتظر", aliases=("جوده",), order=30)
async def choose_quality(event, args):
    global pending
    text = (args or "").translate(DIGITS).strip()
    if text in ("الغاء", "إلغاء", "cancel"):
        await cancel_download(event, "")
        return
    if pending is None:
        await event.edit(T_NO_PENDING.format(**_fmt()))
        return
    if time.time() > pending["until"]:
        pending = None
        await event.edit(T_EXPIRED.format(minutes=CHOICE_TTL // 60))
        return
    found = re.search(r"\d+", text)
    number = int(found[0]) if found else 0
    options = pending["options"]
    if not 1 <= number <= len(options):
        await event.edit(T_BAD_NUMBER.format(count=len(options), **_fmt()))
        return
    option = options[number - 1]
    if option.get("size") and option["size"] > MAX_BYTES:
        await event.edit(T_TOO_BIG.format(size=_size(option["size"]),
                                          limit=_size(MAX_BYTES), **_fmt()))
        return
    job, pending = pending, None
    if not await _run(event, job, option):
        pending = job  # busy: keep the choice open so he can retry


@command(CMD_CANCEL, "الغاء التنزيل المنتظر او الشغال", aliases=("إلغاء التنزيل",), order=40)
async def cancel_download(event, args):
    global pending
    if active is not None:
        active["cancel"] = True
        await event.edit(T_CANCELLING)
    elif pending is not None:
        pending = None
        await event.edit(T_CANCELLED_PENDING)
    else:
        await event.edit(T_NOTHING_TO_CANCEL)


@command(STATUS, "حالة امر التنزيل", order=90)
async def download_status(event, args):
    try:
        import yt_dlp

        library = f"✅ {yt_dlp.version.__version__}"
    except Exception:
        library = "⛔ غير مثبتة، بدها Manual Deploy على Render"
    if active is not None:
        state = S_WORKING.format(
            kind=KIND_VIDEO if active["kind"] == "video" else KIND_AUDIO,
            quality=active["quality"])
    elif pending is not None and time.time() <= pending["until"]:
        state = S_WAITING.format(
            kind=KIND_VIDEO if pending["kind"] == "video" else KIND_AUDIO)
    else:
        state = S_IDLE
    rows = [
        (S_LIBRARY, library),
        (S_FFMPEG, ui.flag(_ffmpeg())),
        (S_JS, ", ".join(_js_runtimes()) or "⛔ غير موجود"),
        (S_COOKIES, ui.flag(bool(_cookies()))),
        (S_PROXY, ui.flag(bool(_proxy()))),
        (S_STATE, state),
        (S_DONE, stats["done"]),
        (S_LAST, ui.ago(stats["last"])),
        (S_FAILS, stats["fails"]),
    ]
    if stats["reason"]:
        rows.append((S_LAST_FAIL, html.escape(str(stats["reason"]))))
    rows.append((S_LIMIT, _size(MAX_BYTES)))
    rows.append((S_RULE, S_RULE_TEXT))
    await event.edit(ui.card(S_TITLE, rows))
