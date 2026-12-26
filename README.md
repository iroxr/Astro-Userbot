<div align="center">

# ✦ Astro Userbot ✦

**A small, plugin-first Telegram userbot built on Telethon.**
One file = one feature. Drop it in, and it just works.

![Python](https://img.shields.io/badge/Python-3.12-blue?logo=python&logoColor=white)
![Telethon](https://img.shields.io/badge/Telethon-%E2%89%A5%201.36-2CA5E0?logo=telegram&logoColor=white)
![Deploy](https://img.shields.io/badge/Deploy-Render-46E3B7?logo=render&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-green)

[![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)](https://render.com/deploy?repo=https://github.com/iroxr/Astro-Userbot)

[Features](#features) · [Quick start](#quick-start) · [Commands](#commands) · [العربية](#-بالعربي)

</div>

---

Astro runs on your own Telegram account and answers to simple dot-commands like `.الاوامر`. The core is intentionally empty — it only handles commands, menus, and settings. Every feature is a plugin: a single Python file you add, remove, or write yourself.

## Features

- **Plugin-first** — adding a file adds its commands and menu automatically; removing it removes them.
- **Install from Telegram** — send a `.py` file with `.اضافة ملف`, then `.تحديث`. No git, no redeploy.
- **Fail-safe** — a broken plugin is disabled and reported; the rest keeps running.
- **Private settings** — settings live in your own Upstash Redis database, never in GitHub.
- **Clean chats** — command results go to a dedicated events channel the bot creates itself, and the command message is deleted.
- **Optional control bot** — set `BOT_TOKEN` and get a private bot with buttons for every command. It answers only you.

Included plugins: **deleted** (archive deleted/edited messages), **selfdestruct** (save self-destructing media), **forward** (forward by link, no source name), **selfping** (keep the free host awake).

## Quick start

1. Get `API_ID` and `API_HASH` from [my.telegram.org](https://my.telegram.org).
2. Run `python gen_session.py` and copy the `SESSION` it prints.
3. Create a free [Upstash](https://upstash.com) Redis database and copy its REST URL and token.
4. Create a private GitHub repository for plugin storage, and a fine-grained token with **Contents: Read and write** on it.
5. Press **Deploy to Render** above and fill in the variables.

| Variable | Required | What it is |
|---|:---:|---|
| `API_ID` / `API_HASH` | yes | From my.telegram.org |
| `SESSION` | yes | From `gen_session.py` |
| `GITHUB_TOKEN` / `GITHUB_REPO` | yes | Token + private storage repo (`owner/repo`) |
| `UPSTASH_REDIS_REST_URL` / `UPSTASH_REDIS_REST_TOKEN` | yes | Settings storage |
| `BOT_TOKEN` | no | Private control bot from @BotFather |

When it starts, send `.الاوامر` from any chat to open the menu.

## Commands

| Command | Action |
|---|---|
| `.الاوامر` | Main menu |
| `.اوامر <name>` | Commands of one group |
| `.الحالة` | Status card |
| `.اضافة ملف` | Install a plugin from an attached `.py` file |
| `.تحديث` | Pull plugins and restart |
| `.اعادة تشغيل` | Restart |

## Writing a plugin

```python
from core.api import command, group, scope

group("example")
store = scope("example")


@command("example on")
async def example_on(event, args):
    store.set("enabled", True)
    await event.edit("✅ on")
```

Start from [`plugins/_template.py`](plugins/_template.py).

## Security

- Your `SESSION` is full access to your Telegram account. Never share it or commit it — environment variables only.
- Keep `GITHUB_TOKEN` limited to the storage repository, and treat `BOT_TOKEN` like a password.
- Only install plugins you wrote or have read. They run with your account's full power.
- Use responsibly and follow Telegram's terms. Abuse can get your account limited or banned.

## License

[MIT](LICENSE)

---

## 🇵🇸 بالعربي

**Astro Userbot** بوت تيليجرام صغير يشتغل على حسابك الشخصي. النواة فاضية عن قصد، وكل ميزة عبارة عن ملف بلغن واحد: بتضيفه بتشتغل، بتحذفه بتروح.

**المميزات**
- تثبيت البلغن من تيليجرام مباشرة: ارسل الملف مع `.اضافة ملف` ثم `.تحديث`.
- اذا بلغن فيه خطأ بيتعطل لحاله والبوت بيكمل شغل عادي.
- الاعدادات بتنحفظ بقاعدة Upstash Redis الخاصة فيك، مش على GitHub.
- نتائج الاوامر بتروح لقناة احداث بينشئها البوت لحاله، ورسالة الامر بتنحذف فبتضل محادثاتك نظيفة.
- بوت تحكم خاص اختياري بازرار لكل الاوامر، بيرد عليك انت بس.

**البدء السريع**
1. خذ `API_ID` و`API_HASH` من my.telegram.org.
2. شغل `python gen_session.py` وانسخ قيمة `SESSION`.
3. اعمل قاعدة Redis مجانية على Upstash وانسخ رابطها وتوكنها.
4. اعمل مستودع GitHub خاص لتخزين البلغنز، وتوكن بصلاحية Contents على هاد المستودع بس.
5. اضغط زر **Deploy to Render** فوق واملأ المتغيرات، ثم ارسل `.الاوامر`.

**تنبيه:** قيمة `SESSION` بتعطي وصول كامل لحسابك، لا تشاركها أبداً. وثبت فقط بلغنز انت كتبتها او قرأتها.

---

<div align="center">

Made with ✦ for people who like their tools small and extendable.

</div>
