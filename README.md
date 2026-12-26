<div align="center">

# ✦ Astro Userbot ✦

**A small, plugin-first Telegram userbot built on Telethon.**

[![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)](https://render.com/deploy?repo=https://github.com/iroxr/Astro-Userbot)

</div>

---

## Connect it to your Telegram account

1. Go to [my.telegram.org](https://my.telegram.org) → **API development tools** and copy your `API_ID` and `API_HASH`.
2. Run the session generator and log in with your phone number:

   ```bash
   pip install telethon
   python gen_session.py
   ```

   Copy the `SESSION` string it prints. This is what links Astro to your account — treat it like a password and never share it.
3. Create a free [Upstash](https://upstash.com) Redis database and copy its REST URL and token.
4. Create a private GitHub repository for plugin storage, and a fine-grained token with **Contents: Read and write** on it.
5. Press **Deploy to Render** above and fill in the variables:

   | Variable | Value |
   |---|---|
   | `API_ID` / `API_HASH` | From my.telegram.org |
   | `SESSION` | From `gen_session.py` |
   | `GITHUB_TOKEN` / `GITHUB_REPO` | Token + private storage repo (`owner/repo`) |
   | `UPSTASH_REDIS_REST_URL` / `UPSTASH_REDIS_REST_TOKEN` | From your Upstash database |
   | `BOT_TOKEN` | Optional — private control bot from @BotFather |

6. When the deploy finishes, open Telegram and send `.الاوامر` from any chat. If the menu appears, Astro is connected to your account.
