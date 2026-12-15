# Anonymous Message Bot (Telegram)

People send the bot a message → both admins get it **without the sender's name**.
An admin **replies** to that message → the person gets the answer **without the admin's name**.
Works with text, photos, voice, video, files and stickers. No database needed.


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
