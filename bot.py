"""
Anonymous message bot for Telegram.

- Anyone can send the bot a message (text, photo, voice, video, file, sticker...).
- The message is copied to every admin WITHOUT revealing who sent it.
- An admin answers by REPLYING (swipe left / "Reply") to that message.
  The reply is delivered to the original sender, also without revealing which admin wrote it.

No database is needed: the sender's ID is stored *encrypted* inside a hidden link
on the message the admins receive, so the bot keeps working after restarts / sleeps.
"""

import base64
import hashlib
import html
import logging
import os

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from telegram import Message, MessageEntity, Update
from telegram.constants import ParseMode
from telegram.error import BadRequest, Forbidden
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

logging.basicConfig(
    format="%(asctime)s %(levelname)s %(name)s: %(message)s", level=logging.INFO
)
logging.getLogger("httpx").setLevel(logging.WARNING)
log = logging.getLogger("anon-bot")

# ---------------------------------------------------------------- settings
BOT_TOKEN = os.environ["BOT_TOKEN"]
ADMIN_IDS = [
    int(x) for x in os.environ.get("ADMIN_IDS", "").replace(" ", "").split(",") if x
]
SECRET_KEY = os.environ.get("SECRET_KEY") or BOT_TOKEN

WELCOME_TEXT = os.environ.get(
    "WELCOME_TEXT",
    "ሰላም፣ እንኳን ወደ ፖሊ ግቢ ጉባኤ የምክክር እና አቅም ማጎልበቻ ክፍል በሰላም መጡ!/n "
    "እርሶም እንድንመካከርበትና እንድንደጋገፍበት የምትፈልጉትን ማንኛውንም የስነ-ልቦና፣ የትምህርት ወይም የመንፈሳዊ ሕይወት ሀሳብ፣ ጥያቄና ጭንቀት እዚህ ጋ ያጋሩን። ለተነሱት ሀሳቦችና ጥያቄዎች በዚሁ ቦት በኩል ምላሽ ከመምህራኖች፣ ከስነ-ልቦና ባለሙያዎችና ከትላልቆቻችን ጠይቀን የምንሰጥ ይሆናል።\n\n"
    "🔒 የላኪው ማንነት በቦቱ አስተዳዳሪ ጭምር አይታወቅም (Anonymously)! በዚህ መስመር የሚልኩት ሀሳብ ሙሉ በሙሉ ምሥጢራዊነቱ የተጠበቀ ነው።/n/n"
    "💬 ምናልባትም ሀሳቡን በቀጥታ (በአካል ወይም በግል አካውንት) ማውራትና መመካከር ከፈለጉ፦/n"
    "@Bethys0525 (ቤተልሔም)/n"
    "@zelalem37 (ዘላለም) ማናገር ይችላሉ።",
)

# hidden link prefix that carries the encrypted sender id
LINK_PREFIX = "https://example.com/anon#"

# ---------------------------------------------------------------- encryption
_aes = AESGCM(hashlib.sha256(SECRET_KEY.encode()).digest())


def encrypt_user_id(user_id: int) -> str:
    nonce = os.urandom(12)
    data = _aes.encrypt(nonce, user_id.to_bytes(8, "big", signed=True), None)
    return base64.urlsafe_b64encode(nonce + data).decode().rstrip("=")


def decrypt_user_id(token: str) -> int | None:
    try:
        raw = base64.urlsafe_b64decode(token + "=" * (-len(token) % 4))
        plain = _aes.decrypt(raw[:12], raw[12:], None)
        return int.from_bytes(plain, "big", signed=True)
    except Exception:
        return None


def find_sender(message: Message | None) -> int | None:
    """Read the encrypted sender id from the hidden link in a message."""
    if message is None:
        return None
    entities = list(message.entities or []) + list(message.caption_entities or [])
    for ent in entities:
        if ent.type == MessageEntity.TEXT_LINK and ent.url and ent.url.startswith(LINK_PREFIX):
            return decrypt_user_id(ent.url[len(LINK_PREFIX):])
    return None


def is_admin(user_id: int) -> bool:
    return user_id in ADMIN_IDS


# ---------------------------------------------------------------- commands
async def start(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    if is_admin(update.effective_user.id):
        await update.effective_message.reply_text(
            "🛡 You are an admin.\n\n"
            "Anonymous messages will arrive here. To answer one, REPLY to it "
            "(swipe left on it, or long-press → Reply). Text, photos, voice, "
            "files and stickers all work."
        )
    else:
        await update.effective_message.reply_text(WELCOME_TEXT)


async def my_id(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    await update.effective_message.reply_text(
        f"Your Telegram user ID is: <code>{update.effective_user.id}</code>",
        parse_mode=ParseMode.HTML,
    )


# ---------------------------------------------------------------- user → admins
CAPTIONABLE = ("photo", "video", "animation", "audio", "document", "voice")


async def deliver_to_admin(ctx, admin_id: int, msg: Message, header: str) -> None:
    # 1) plain text: one message with header + text
    if msg.text:
        combined = f"{header}\n\n{html.escape(msg.text)}"
        if len(combined) <= 4096:
            await ctx.bot.send_message(admin_id, combined, parse_mode=ParseMode.HTML)
            return
    # 2) media that supports captions: put the header in the caption
    elif any(getattr(msg, k) for k in CAPTIONABLE):
        caption = header + (f"\n\n{html.escape(msg.caption)}" if msg.caption else "")
        if len(caption) <= 1024:
            await msg.copy(admin_id, caption=caption, parse_mode=ParseMode.HTML)
            return
    # 3) anything else (sticker, video note, location, long text...):
    #    header first, content attached as a reply to it
    head = await ctx.bot.send_message(
        admin_id,
        f"{header}\n<i>(reply to THIS message to answer)</i>",
        parse_mode=ParseMode.HTML,
    )
    await msg.copy(admin_id, reply_to_message_id=head.message_id)


async def from_user(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    msg = update.effective_message
    if not ADMIN_IDS:
        await msg.reply_text("⚠️ This bot has no admins configured yet.")
        return

    token = encrypt_user_id(update.effective_user.id)
    header = f'<a href="{LINK_PREFIX}{token}">📩 New anonymous message</a>'

    delivered = 0
    for admin_id in ADMIN_IDS:
        try:
            await deliver_to_admin(ctx, admin_id, msg, header)
            delivered += 1
        except (Forbidden, BadRequest) as e:
            log.warning("Could not deliver to admin %s: %s", admin_id, e)

    if delivered:
        await msg.reply_text("ሀሳብዎ/ጥያቄዎ በሙሉ ምሥጢራዊነት ደርሶናል!/n/n" 
     "ከመምህራኖቻችን፣ ከሥነ-ልቦና ባለሙያዎችና ከትላልቆቻችን ጋር በመመካከር በዚሁ ቦት አማካኝነት ምላሽ እናደርስዎታለን።/n/n" 
     "✍️ ተጨማሪ ማስታወሻ፦ የምታስታውሱት ወይም የሚጨምሩት ተጨማሪ ሐሳብ፣ ዝርዝር ነገር ወይም ጥያቄ ካለ አሁንም ቢሆን በዚሁ ቦት ላይ መላክ ይችላሉ፤ አብረን አያይዘን የምንይዘው ይሆናል።")
    else:
        await msg.reply_text("❌ Sorry, the message couldn't be delivered. Try again later.")


# ---------------------------------------------------------------- admin → user
async def from_admin(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    msg = update.effective_message
    admin = update.effective_user

    if msg.reply_to_message is None:
        await msg.reply_text(
            "ℹ️ To answer someone, REPLY to their 📩 anonymous message."
        )
        return

    user_id = find_sender(msg.reply_to_message)
    if user_id is None:
        await msg.reply_text(
            "⚠️ I can't tell who sent that. Reply to the message that has the "
            "📩 New anonymous message header."
        )
        return

    try:
        await msg.copy(user_id)  # copy = the user doesn't see which admin replied
    except Forbidden:
        await msg.reply_text("❌ The user has blocked the bot, so the reply can't be delivered.")
        return
    except BadRequest as e:
        await msg.reply_text(f"❌ Couldn't send the reply: {e.message}")
        return

    await msg.reply_text("መልእክቱ ተልኳል")

    # let the other admin(s) know it's been answered, so nobody answers twice
    token = encrypt_user_id(user_id)
    note = (
        f'<a href="{LINK_PREFIX}{token}">💬 {html.escape(admin.first_name)} replied '
        f"to an anonymous message:</a>"
    )
    for other in ADMIN_IDS:
        if other == admin.id:
            continue
        try:
            head = await ctx.bot.send_message(other, note, parse_mode=ParseMode.HTML)
            await msg.copy(other, reply_to_message_id=head.message_id)
        except (Forbidden, BadRequest) as e:
            log.warning("Could not notify admin %s: %s", other, e)


# ---------------------------------------------------------------- main
def main() -> None:
    if not ADMIN_IDS:
        log.warning("ADMIN_IDS is empty — set it so messages have somewhere to go.")

    app = Application.builder().token(BOT_TOKEN).build()
    private = filters.ChatType.PRIVATE

    app.add_handler(CommandHandler("start", start, filters=private))
    app.add_handler(CommandHandler("id", my_id, filters=private))
    app.add_handler(
        MessageHandler(private & filters.User(ADMIN_IDS) & ~filters.COMMAND, from_admin)
    )
    app.add_handler(MessageHandler(private & ~filters.COMMAND, from_user))

    # Webhook mode on a server (Render sets RENDER_EXTERNAL_URL automatically),
    # polling mode when you run it on your own computer for testing.
    base_url = os.environ.get("WEBHOOK_URL") or os.environ.get("RENDER_EXTERNAL_URL")
    if base_url:
        path = hashlib.sha256(BOT_TOKEN.encode()).hexdigest()[:32]
        port = int(os.environ.get("PORT", "10000"))
        log.info("Starting in webhook mode on port %s", port)
        app.run_webhook(
            listen="0.0.0.0",
            port=port,
            url_path=path,
            webhook_url=f"{base_url.rstrip('/')}/{path}",
            secret_token=hashlib.sha256((SECRET_KEY + "wh").encode()).hexdigest(),
            allowed_updates=Update.ALL_TYPES,
        )
    else:
        log.info("Starting in polling mode")
        app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
