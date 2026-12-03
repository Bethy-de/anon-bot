# Anonymous Message Bot (Telegram)

People send the bot a message → both admins get it **without the sender's name**.
An admin **replies** to that message → the person gets the answer **without the admin's name**.
Works with text, photos, voice, video, files and stickers. No database needed.

---

## Step 1 — Create the bot (2 min)
1. In Telegram, open **@BotFather** → send `/newbot` → pick a name and username.
2. Copy the **token** it gives you (looks like `123456789:AAH...`). Keep it secret.

## Step 2 — Get the two admins' user IDs
Each admin opens **@userinfobot** in Telegram and presses Start. It shows their numeric ID
(e.g. `512345678`). Write both down.

## Step 3 — Put the code on GitHub
1. Create a free account at https://github.com if you don't have one.
2. Click **New repository** → name it e.g. `anon-bot` → **Private** is fine → Create.
3. Click **"uploading an existing file"** and drag in these 3 files:
   `bot.py`, `requirements.txt`, `render.yaml` → **Commit changes**.

## Step 4 — Deploy on Render (free, runs 24/7 without your computer)
1. Go to https://render.com → sign up with your GitHub account (no card needed).
2. Click **New +** → **Blueprint** → choose your `anon-bot` repo → **Connect**.
3. Render asks for two values:
   - `BOT_TOKEN` → the token from Step 1
   - `ADMIN_IDS` → both IDs separated by a comma, e.g. `512345678,698765432`
4. Click **Apply / Deploy**. Wait ~2–3 minutes until the log says
   `Starting in webhook mode`. Done — the bot is live.

## Step 5 — Admins: press Start
**Both admins must open the bot and press /start once**, otherwise Telegram won't let
the bot message them. They'll see "🛡 You are an admin".

---

## How to use
- **Anyone:** open the bot and send a message. They get "✅ Sent anonymously".
- **Admins:** a message arrives with the header **📩 New anonymous message**.
  To answer, **reply** to it (swipe left on the message, or long-press → Reply) and send.
  The other admin gets a copy of your answer, so you don't both reply.
- `/id` — shows your own Telegram ID (handy for setup).

## Good to know
- **Free plan sleeps after 15 min of no activity.** The first message after a quiet
  period can take ~30–60 seconds to arrive (Telegram retries automatically, nothing is lost).
  To keep it awake, create a free monitor at https://uptimerobot.com that visits your
  Render URL (e.g. `https://anon-telegram-bot.onrender.com`) every 5 minutes — a "404"
  result there is normal and still keeps it awake. Or upgrade the Render service to the
  $7/month plan to stay always on.
- **Privacy:** the sender's ID is hidden inside the message in encrypted form, so even
  admins can't see it. Don't change `SECRET_KEY` in Render after launch, or older messages
  can no longer be replied to.
- **Change the welcome text:** add an environment variable `WELCOME_TEXT` in Render →
  your service → Environment.
- **Add/remove admins:** edit `ADMIN_IDS` in Render → Environment → Save (it redeploys).
- **Test on your own computer (optional):** `pip install -r requirements.txt`, then
  `BOT_TOKEN=... ADMIN_IDS=... python bot.py` — it runs in polling mode locally.
  Stop it before going back to the deployed version.
