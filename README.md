<div align="center">

# ✦ Astro Userbot ✦

**A small, plugin-first Telegram userbot built on Telethon.**

[![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)](https://render.com/deploy?repo=https://github.com/iroxr/Astro-Userbot)

</div>

---

## Connect it to your Telegram account

You need three things from Telegram: `API_ID`, `API_HASH`, and a `SESSION` string.

### 1. Get your API_ID and API_HASH

1. Open [my.telegram.org](https://my.telegram.org) and enter your phone number in international format (for example `+9705xxxxxxxx`).
2. Telegram sends a confirmation code to your Telegram app — type it in.
3. Open **API development tools**.
4. If asked, create an app: any **App title** and **Short name** you like, platform **Other**. The rest can stay empty.
5. Copy the **api_id** and **api_hash** shown on that page. These are your `API_ID` and `API_HASH`.

### 2. Generate your SESSION

On your computer or in Termux:

```bash
pip install telethon
python gen_session.py
```

1. Enter your `API_ID` and `API_HASH` when asked.
2. Enter your phone number in international format.
3. Type the login code Telegram sends to your app. If you use two-step verification, enter that password too.
4. Copy the long `SESSION` string it prints.

This string is what links Astro to your account. It gives full access to your Telegram account, so treat it like a password: never share it, never commit it, only paste it into Render's environment variables.

### 3. Optional: a private control bot

1. Open [@BotFather](https://t.me/BotFather) in Telegram and send `/newbot`.
2. Choose a name and a username ending in `bot`.
3. Copy the token BotFather gives you — that is your `BOT_TOKEN`.

### 4. Deploy

Create a free [Upstash](https://upstash.com) Redis database (copy its REST URL and token) and a private GitHub repository for plugin storage (with a fine-grained token that has **Contents: Read and write** on it). Then press **Deploy to Render** above and fill in:

| Variable | Value |
|---|---|
| `API_ID` / `API_HASH` | From my.telegram.org |
| `SESSION` | From `gen_session.py` |
| `GITHUB_TOKEN` / `GITHUB_REPO` | Token + private storage repo (`owner/repo`) |
| `UPSTASH_REDIS_REST_URL` / `UPSTASH_REDIS_REST_TOKEN` | From your Upstash database |
| `BOT_TOKEN` | Optional — from @BotFather |

When the deploy finishes, open Telegram and send `.الاوامر` from any chat. If the menu appears, Astro is connected to your account.
