"""
ፖሊ ግቢ ጉባኤ – የምክክር እና አቅም ማጎልበቻ ቦት
Telegram counseling bot — webhook mode for Render (python-telegram-bot v21+).

Env vars:
  BOT_TOKEN            token from @BotFather                      (required)
  ADMIN_IDS            comma-separated Telegram IDs of counselors (required)
  DATABASE_URL         Postgres URL (set automatically by render.yaml).
                       If missing, falls back to local SQLite (for testing only).
  RENDER_EXTERNAL_URL  set automatically by Render (public https URL)
  WEBHOOK_URL          optional override of the public base URL
  PORT                 set automatically by Render
"""
import hashlib
import logging
import os
import re
import sqlite3
from datetime import datetime

from telegram import InlineKeyboardButton as Btn, InlineKeyboardMarkup as Markup, Update
from telegram.error import BadRequest
from telegram.ext import (
    ApplicationBuilder, CallbackQueryHandler, CommandHandler,
    ContextTypes, MessageHandler, filters,
)

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("polybot")

DATABASE_URL = os.getenv("DATABASE_URL")
PG = bool(DATABASE_URL)
DB_PATH = os.getenv("DB_PATH", "cases.db")
ADMIN_IDS = {int(x) for x in os.getenv("ADMIN_IDS", "").split(",") if x.strip()}

if PG:
    import psycopg2
    import psycopg2.extras

# ---------------------------------------------------------------- texts
T_WELCOME = (
    "ሰላም! እንኳን ወደ ቤተ በርናባስ ቦት (ፖሊ ግቢ ጉባኤ የምክክር እና አቅም ማጎልበቻ ክፍል ) በደህና መጡ!\n\n"
    "እኛ ለመስማት፣ ለመረዳት እና አብረን መፍትሔ ለመፈለግ እዚህ ነን።\n"
    "በተማሪነት ሕይወታችን ውስጥ የሚያጋጥሙንን የተለያዩ ፈተናዎች፣ ጥያቄዎችና ጭንቀቶች ብቻችንን መሸከም አያስፈልገንም።\n"
    "እርስዎም ማንኛውንም የሚከተሉትን ጉዳዮች ከእኛ ጋር ማጋራት ይችላሉ፦\n"
    "🧠 የስነ-ልቦና ጉዳዮች – ጭንቀት፣ ውጥረት፣ ተስፋ መቁረጥ፣ የግል ችግሮችና ሌሎችም።\n"
    "📚 የትምህርት ጉዳዮች – የትምህርት ተግዳሮቶች፣ የጊዜ አጠቃቀም፣ የሙያ ምርጫና የወደፊት እቅዶች።\n"
    "✝️ መንፈሳዊ ጉዳዮች – የእምነት ጥያቄዎች፣ የመንፈሳዊ ሕይወት ተግዳሮቶችና ሌሎች ጉዳዮች።\n"
    "💬 ሌሎች ጉዳዮች – ማውራት፣ መመካከር ወይም ሀሳብ ማጋራት የሚፈልጉበት ማንኛውም ጉዳይ።\n"
    "እንዴት እንረዳዎታለን?\n"
    "የሚፈልጉትን ጉዳይ በዚህ ቦት በኩል ያጋሩን። ለጥያቄዎ ተገቢውን ምላሽ ከመምህራን፣ ከስነ-ልቦና ባለሙያዎችና ከመንፈሳዊ አማካሪዎች በማማከር እንዲደርስዎ እናደርጋለን።\n"
    "🔒 ምሥጢራዊነትዎ የተጠበቀ ነው!\n"
    "ጉዳይዎ ያለ ፈቃድዎ ለሌሎች እንዳይጋራ ጥንቃቄ ይደረጋል። ማንነትዎን ለምክክር ሰጪዎች ሳይገልጹ ጥያቄዎን ማቅረብ ይችላሉ።\n"
    "🤝 በቀጥታ ማውራት ከፈለጉ፦\n"
     "ቤተልሔም – @Bethys0525\n"
    "ዘላለም – @zelalem37"
   
)
T_ASK = "እባክዎ ሊያጋሩን የሚፈልጉትን ጥያቄ፣ ችግር ወይም ሀሳብ በዝርዝር ይጻፉ።"
T_CONFIRM = "መልዕክብዎን መላክ ይፈልጋሉ?"
T_DONE = (
    "መልዕክትዎ በተሳካ ሁኔታ ደርሶናል!\n\n"
    "ጉዳይዎ በሚመለከተው አካል ታይቶ ተገቢው ምላሽ እስኪዘጋጅ ድረስ እባክዎ ትንሽ ይጠብቁ። "
    "ምላሹ ለመዘጋጀት የተወሰነ ጊዜ ሊወስድ ይችላል።\n\n"
    "የጥያቄዎ መለያ ቁጥር: #{cid}\n\n"
    "በዚህ መካከል ሌላ ጥያቄ ማቅረብ ወይም የተዘጋጀልዎትን ምላሽ መመልከት ይችላሉ።"
)
T_PENDING = "ጥያቄዎ አሁንም በሂደት ላይ ነው። አማካሪዎቻችን ተገቢውን ምላሽ እያዘጋጁ ነው። እባክዎ ትንሽ ይጠብቁ።"
T_RESPONSE = "📩 ለጥያቄዎ የተዘጋጀው ምላሽ:\n\n(#{cid})\n\n{resp}"
T_NONE = "እስካሁን ያቀረቡት ጥያቄ የለም። ምክክር ለመጀመር ከታች ያለውን ቁልፍ ይጫኑ።"
T_FB_ASK = "ለተሰጠዎት ምላሽ እንዴት አገኙት?"
T_FB_THANKS = "ስለ አስተያየትዎ እናመሰግናለን! የሚሰጠውን አገልግሎት ለማሻሻል አስተያየትዎ ይጠቅመናል።"
T_CONTACT = "ከአማካሪዎች ጋር በቀጥታ ለመነጋገር:\n\n• ቤተልሔም: @Bethys0525\n• ዘላለም: @zelalem37"
# TODO: replace with the real "about" text of the department
T_ABOUT = (
    "ℹ️ ስለ ክፍሉ\n\n"
    "የፖሊ ግቢ ጉባኤ የምክክር እና አቅም ማጎልበቻ ክፍል ተማሪዎች የስነ-ልቦና፣ የትምህርት እና የመንፈሳዊ ሕይወት "
    "ጥያቄዎቻቸውን በምሥጢር እንዲያቀርቡና ከባለሙያ አማካሪዎች ምላሽ እንዲያገኙ ያግዛል።"
)

CATEGORIES = {
    "psy": ("🧠 የስነ-ልቦና ምክክር", "የስነ-ልቦና ምክክር"),
    "edu": ("📚 የትምህርት ምክክር", "የትምህርት ምክክር"),
    "spi": ("✝️ መንፈሳዊ ምክክር", "መንፈሳዊ ምክክር"),
    "oth": ("💬 ሌላ ጥያቄ / ሀሳብ", "ሌላ ጥያቄ / ሀሳብ"),
}

HOME = Btn("🏠 ወደ ዋናው ገፅ ይግቡ", callback_data="home")
CHECK = Btn("📩 የተሰጠኝን ምላሽ ይመልከቱ", callback_data="check")


# ---------------------------------------------------------------- db
def run(sql, params=(), fetch=None):
    """Run one statement on Postgres (Render) or SQLite (local). Rows come back as dicts.
    fetch: 'one' -> row|None, 'all' -> list, None -> affected row count."""
    if PG:
        con = psycopg2.connect(DATABASE_URL)
        try:
            with con, con.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                cur.execute(sql.replace("?", "%s"), params)
                if fetch == "one":
                    return cur.fetchone()
                if fetch == "all":
                    return cur.fetchall()
                return cur.rowcount
        finally:
            con.close()
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    try:
        with con:
            cur = con.execute(sql, params)
            if fetch == "one":
                r = cur.fetchone()
                return dict(r) if r else None
            if fetch == "all":
                return [dict(r) for r in cur.fetchall()]
            return cur.rowcount
    finally:
        con.close()


def init_db():
    pk = "SERIAL PRIMARY KEY" if PG else "INTEGER PRIMARY KEY AUTOINCREMENT"
    run(
        f"""CREATE TABLE IF NOT EXISTS cases(
            id {pk},
            user_id BIGINT NOT NULL,
            category TEXT NOT NULL,
            message TEXT NOT NULL,
            created_at TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending',
            assigned_to TEXT,
            response TEXT,
            responded_at TEXT,
            feedback TEXT
        )"""
    )


def cid_fmt(n: int) -> str:
    return f"{n:04d}"


# ---------------------------------------------------------------- keyboards
def main_menu():
    rows = [[Btn(label, callback_data=f"cat:{k}")] for k, (label, _) in CATEGORIES.items()]
    rows.append([CHECK])
    rows.append([Btn("👥 አማካሪዎችን ያግኙ", callback_data="contact")])
    rows.append([Btn("ℹ️ ስለ ክፍሉ", callback_data="about")])
    return Markup(rows)


def kb(*rows):
    return Markup([list(r) for r in rows])


# ---------------------------------------------------------------- helpers
async def show(update: Update, text: str, markup=None):
    q = update.callback_query
    if q:
        try:
            await q.edit_message_text(text, reply_markup=markup)
        except BadRequest as e:  # e.g. "message is not modified" on refresh
            if "not modified" not in str(e).lower():
                await q.message.reply_text(text, reply_markup=markup)
    else:
        await update.effective_message.reply_text(text, reply_markup=markup)


def reset_state(context):
    context.user_data.clear()


async def go_home(update, context):
    reset_state(context)
    await show(update, T_WELCOME + "\n\nእባክዎ ከታች ካሉት ምርጫዎች ይምረጡ፦", main_menu())


# ---------------------------------------------------------------- user flow
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    reset_state(context)
    await update.effective_message.reply_text(T_WELCOME)
    await update.effective_message.reply_text("Main Menu", reply_markup=main_menu())


async def save_admin_response(update: Update, context: ContextTypes.DEFAULT_TYPE, cid: int, text: str):
    """Save an admin's typed answer to a case so the user can see it."""
    context.user_data.pop("admin_reply_to", None)
    r = run("SELECT * FROM cases WHERE id=?", (cid,), fetch="one")
    if not r:
        return await update.message.reply_text("Case not found.")
    if r["status"] == "answered":
        return await update.message.reply_text(
            f"⚠️ #{cid_fmt(cid)} was already answered by another counselor. "
            f"To overwrite it use: /reply {cid} <text>"
        )
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    run("UPDATE cases SET response=?, status='answered', responded_at=? WHERE id=?", (text, now, cid))
    await update.message.reply_text(f"✅ ምላሽዎ ለ #{cid_fmt(cid)} ተልኳል።")
    me = update.effective_user
    for admin in ADMIN_IDS - {me.id}:  # tell the other admin(s) so nobody answers twice
        try:
            await context.bot.send_message(admin, f"✅ #{cid_fmt(cid)} was answered by {me.first_name}.")
        except Exception as e:
            log.warning("could not notify admin %s: %s", admin, e)


async def on_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    # Admins: a typed message is a RESPONSE (not a new concern) when they pressed
    # "✍️ ምላሽ ስጥ" or used Telegram's Reply on a case notification.
    if update.effective_user.id in ADMIN_IDS:
        cid = context.user_data.get("admin_reply_to")
        rm = update.message.reply_to_message
        if not cid and rm and rm.text:
            m = re.search(r"Case ID: #(\d+)", rm.text)
            if m:
                cid = int(m.group(1))
        if cid:
            return await save_admin_response(update, context, int(cid), update.message.text.strip())

    if context.user_data.get("state") != "awaiting_text":
        await update.message.reply_text("ዋና ምናሌ፦", reply_markup=main_menu())
        return
    context.user_data["draft"] = update.message.text.strip()
    context.user_data["state"] = "confirming"
    preview = f"📝 {CATEGORIES[context.user_data['cat']][1]}\n\n{context.user_data['draft']}\n\n— — —\n{T_CONFIRM}"
    await update.message.reply_text(
        preview,
        reply_markup=kb(
            [Btn("✅ አዎ፣ ላክ", callback_data="send")],
            [Btn("✏️ አስተካክል", callback_data="edit"), Btn("❌ ሰርዝ", callback_data="cancel")],
            [HOME],
        ),
    )


async def notify_admins(context, row):
    text = (
        f"🆕 አዲስ ጥያቄ\n\nCase ID: #{cid_fmt(row['id'])}\n"
        f"Category: {CATEGORIES[row['category']][1]}\n"
        f"Date: {row['created_at']}\n\n{row['message']}\n\n"
        f"👇 Press the button, or use Telegram's Reply on this message, then type your response."
    )
    markup = kb([Btn("✍️ ምላሽ ስጥ", callback_data=f"ar:{row['id']}")])
    for admin in ADMIN_IDS:
        try:
            await context.bot.send_message(admin, text, reply_markup=markup)
        except Exception as e:  # admin hasn't started the bot, etc.
            log.warning("could not notify admin %s: %s", admin, e)


async def on_button(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    data = q.data
    ud = context.user_data

    # --- admin: start / cancel answering a case
    if data.startswith("ar:"):
        if q.from_user.id not in ADMIN_IDS:
            return
        cid = int(data[3:])
        r = run("SELECT status FROM cases WHERE id=?", (cid,), fetch="one")
        if r and r["status"] == "answered":
            return await q.message.reply_text(f"⚠️ #{cid_fmt(cid)} was already answered.")
        ud.clear()
        ud["admin_reply_to"] = cid
        return await q.message.reply_text(
            f"✍️ ለ #{cid_fmt(cid)} ምላሽዎን አሁን ይጻፉ። (የሚልኩት ቀጣዩ መልዕክት ለተጠቃሚው ምላሽ ይሆናል።)",
            reply_markup=kb([Btn("❌ ሰርዝ", callback_data="arc")]),
        )

    if data == "arc":
        ud.pop("admin_reply_to", None)
        return await q.message.reply_text("ተሰርዟል።")

    if data == "home":
        return await go_home(update, context)

    if data.startswith("cat:"):
        ud.clear()
        ud["cat"] = data[4:]
        ud["state"] = "awaiting_text"
        return await show(update, T_ASK, kb([Btn("❌ ሰርዝ", callback_data="cancel")], [HOME]))

    if data == "cancel":
        return await go_home(update, context)

    if data == "edit":
        ud["state"] = "awaiting_text"
        return await show(update, T_ASK, kb([Btn("❌ ሰርዝ", callback_data="cancel")], [HOME]))

    if data == "send":
        if not ud.get("draft") or not ud.get("cat"):
            return await go_home(update, context)
        now = datetime.now().strftime("%Y-%m-%d %H:%M")
        msg = ud["draft"]
        if ud.get("follow_up"):
            msg = f"(ተከታይ ምክክር ከ #{cid_fmt(ud['follow_up'])})\n\n{msg}"
        new = run(
            "INSERT INTO cases(user_id, category, message, created_at) VALUES (?,?,?,?) RETURNING id",
            (q.from_user.id, ud["cat"], msg, now), fetch="one",
        )
        row = run("SELECT * FROM cases WHERE id=?", (new["id"],), fetch="one")
        reset_state(context)
        await notify_admins(context, row)
        return await show(
            update,
            T_DONE.format(cid=cid_fmt(row["id"])),
            kb([CHECK], [Btn("📝 ሌላ ጥያቄ አቅርብ", callback_data="home")], [Btn("🏠 ወደ ዋናው ምናሌ", callback_data="home")]),
        )

    if data == "check":
        rows = run("SELECT * FROM cases WHERE user_id=? ORDER BY id DESC", (q.from_user.id,), fetch="all")
        if not rows:
            return await show(
                update, T_NONE,
                kb([Btn("📝 አዲስ ጥያቄ አቅርብ", callback_data="home")], [Btn("🏠 ዋና ምናሌ", callback_data="home")]),
            )
        answered = [r for r in rows if r["status"] == "answered"]
        if not answered:
            return await show(update, T_PENDING, kb([Btn("🔄 እንደገና ፈትሽ", callback_data="check")], [HOME]))
        r = answered[0]  # latest answered response
        extra = "\n\n⏳ ሌሎች ጥያቄዎችዎ አሁንም በሂደት ላይ ናቸው።" if any(x["status"] == "pending" for x in rows) else ""
        return await show(
            update,
            T_RESPONSE.format(cid=cid_fmt(r["id"]), resp=r["response"]) + extra,
            kb(
                [Btn("👍 ጠቃሚ ነበር", callback_data=f"fb:good:{r['id']}")],
                [Btn("👎 በቂ አልነበረም", callback_data=f"fb:bad:{r['id']}")],
                [Btn("💬 ተጨማሪ ምክክር እፈልጋለሁ", callback_data=f"fb:more:{r['id']}")],
                [HOME],
            ),
        )

    if data.startswith("fb:"):
        _, kind, cid = data.split(":")
        cid = int(cid)
        r = run("SELECT * FROM cases WHERE id=? AND user_id=?", (cid, q.from_user.id), fetch="one")
        if not r:
            return await go_home(update, context)
        run("UPDATE cases SET feedback=? WHERE id=?", (kind, cid))
        fb_labels = {"good": "👍 ጠቃሚ ነበር", "bad": "👎 በቂ አልነበረም", "more": "💬 ተጨማሪ ምክክር እፈልጋለሁ"}
        for admin in ADMIN_IDS:  # show the rating on the admin side
            try:
                await context.bot.send_message(
                    admin,
                    f"📊 Feedback for #{cid_fmt(cid)} ({CATEGORIES[r['category']][1]}):\n{fb_labels[kind]}",
                )
            except Exception as e:
                log.warning("could not notify admin %s: %s", admin, e)
        if kind == "more":
            ud.clear()
            ud.update(cat=r["category"], state="awaiting_text", follow_up=cid)
            return await show(update, T_ASK, kb([Btn("❌ ሰርዝ", callback_data="cancel")], [HOME]))
        return await show(update, T_FB_THANKS, kb([Btn("📝 ሌላ ጥያቄ አቅርብ", callback_data="home")], [HOME]))

    if data == "contact":
        return await show(update, T_CONTACT, kb([HOME]))

    if data == "about":
        return await show(update, T_ABOUT, kb([HOME]))


# ---------------------------------------------------------------- admin
def admin_only(fn):
    async def wrapper(update: Update, context: ContextTypes.DEFAULT_TYPE):
        if update.effective_user.id not in ADMIN_IDS:
            return  # silently ignore non-admins
        return await fn(update, context)
    return wrapper


@admin_only
async def cmd_pending(update, context):
    rows = run("SELECT * FROM cases WHERE status='pending' ORDER BY id", fetch="all")
    if not rows:
        return await update.message.reply_text("ምንም በመጠባበቅ ላይ ያለ ጥያቄ የለም።")
    lines = [
        f"#{cid_fmt(r['id'])} | {CATEGORIES[r['category']][1]} | {r['created_at']}"
        f"{' | → ' + r['assigned_to'] if r['assigned_to'] else ''}\n   {r['message'][:80]}"
        for r in rows
    ]
    await update.message.reply_text("⏳ Pending concerns:\n\n" + "\n\n".join(lines) + "\n\nOpen one: /case <id>")


@admin_only
async def cmd_case(update, context):
    if not context.args or not context.args[0].isdigit():
        return await update.message.reply_text("Usage: /case <id>")
    r = run("SELECT * FROM cases WHERE id=?", (int(context.args[0]),), fetch="one")
    if not r:
        return await update.message.reply_text("Case not found.")
    await update.message.reply_text(
        f"Case #{cid_fmt(r['id'])}\nCategory: {CATEGORIES[r['category']][1]}\nDate: {r['created_at']}\n"
        f"Status: {r['status']}\nAssigned: {r['assigned_to'] or '-'}\nFeedback: {r['feedback'] or '-'}\n\n"
        f"{r['message']}\n\nResponse: {r['response'] or '-'}"
    )


@admin_only
async def cmd_assign(update, context):
    if len(context.args) < 2 or not context.args[0].isdigit():
        return await update.message.reply_text("Usage: /assign <id> <counselor name>")
    cid, name = int(context.args[0]), " ".join(context.args[1:])
    n = run("UPDATE cases SET assigned_to=? WHERE id=?", (name, cid))
    await update.message.reply_text(f"#{cid_fmt(cid)} → {name}" if n else "Case not found.")


@admin_only
async def cmd_reply(update, context):
    if len(context.args) < 2 or not context.args[0].isdigit():
        return await update.message.reply_text("Usage: /reply <id> <response text>")
    cid = int(context.args[0])
    text = update.message.text.split(None, 2)[2]
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    n = run("UPDATE cases SET response=?, status='answered', responded_at=? WHERE id=?", (text, now, cid))
    await update.message.reply_text(
        f"✅ Response saved for #{cid_fmt(cid)}. The user will see it under 📩 የተሰጠኝን ምላሽ ይመልከቱ."
        if n else "Case not found."
    )


# ---------------------------------------------------------------- main (webhook)
def main():
    token = os.environ["BOT_TOKEN"]
    base_url = (os.getenv("WEBHOOK_URL") or os.getenv("RENDER_EXTERNAL_URL") or "").rstrip("/")
    if not base_url:
        raise SystemExit("Set WEBHOOK_URL (or deploy on Render, which sets RENDER_EXTERNAL_URL).")
    if not PG:
        log.warning("DATABASE_URL not set — using local SQLite; data will NOT survive a Render redeploy.")

    init_db()

    # Secret URL path + Telegram secret header, both derived from the token (no extra env var needed)
    digest = hashlib.sha256(token.encode()).hexdigest()
    url_path = f"hook-{digest[:32]}"
    secret_token = digest[32:]

    app = ApplicationBuilder().token(token).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("pending", cmd_pending))
    app.add_handler(CommandHandler("case", cmd_case))
    app.add_handler(CommandHandler("assign", cmd_assign))
    app.add_handler(CommandHandler("reply", cmd_reply))
    app.add_handler(CallbackQueryHandler(on_button))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND & filters.ChatType.PRIVATE, on_text))

    app.run_webhook(
        listen="0.0.0.0",
        port=int(os.getenv("PORT", "10000")),
        url_path=url_path,
        webhook_url=f"{base_url}/{url_path}",
        secret_token=secret_token,
        allowed_updates=Update.ALL_TYPES,
        drop_pending_updates=False,
    )


if __name__ == "__main__":
    main()
