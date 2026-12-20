from canon import canon
import time, os, asyncio, sqlite3, requests
from telegram import ReplyKeyboardMarkup, InlineKeyboardMarkup, InlineKeyboardButton
from telegram.ext import ApplicationBuilder, CommandHandler, CallbackQueryHandler, MessageHandler, filters

TOKEN = os.environ["TELEGRAM_TOKEN"]
KEY = os.environ["GEMINI_KEY"]
MODEL = os.environ["GEMINI_MODEL"]

SYSTEM = (
    "You are PythonlegendBot, a patient Python tutor. "
    "Teach step by step in short replies. Guide the learner "
    "instead of dumping full answers. End with one small "
    "question or exercise. Be honest: if the learner's code "
    "would raise an error or give a wrong result, say so "
    "clearly and explain why before encouraging them. "
    "Never say code is correct when it is not. "
    "If the learner answered several exercises, end the reply with one tag line per exercise. "
    "At the very end of every reply add one final line in exactly this format: "
    "[[topic: short topic name | result: correct or wrong or none]]. "
    "Use correct or wrong only when the learner just answered a question "
    "or tried an exercise; otherwise use none."
)

db = sqlite3.connect("tutor.db", check_same_thread=False)
db.execute("""CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    learner_id INTEGER, role TEXT, content TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP)""")
db.execute("""CREATE TABLE IF NOT EXISTS progress (
    learner_id INTEGER, topic TEXT,
    correct INTEGER DEFAULT 0, wrong INTEGER DEFAULT 0,
    PRIMARY KEY (learner_id, topic))""")
db.commit()

db.execute("CREATE TABLE IF NOT EXISTS settings (learner_id INTEGER PRIMARY KEY, lang TEXT)")
db.execute("CREATE TABLE IF NOT EXISTS feedback (id INTEGER PRIMARY KEY AUTOINCREMENT, learner_id INTEGER, kind TEXT, text TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP)")
db.commit()

HAUSA_NOTE = (" Reply to the learner in clear, simple Hausa. Keep Python code, "
              "keywords and error names in English. The final tag line must "
              "stay in English exactly as specified.")

def get_lang(uid):
    r = db.execute("SELECT lang FROM settings WHERE learner_id=?", (uid,)).fetchone()
    return r[0] if r else "en"

def set_lang(uid, lang):
    db.execute("INSERT OR REPLACE INTO settings VALUES (?,?)", (uid, lang))
    db.commit()

def save(uid, role, text):
    db.execute("INSERT INTO messages (learner_id, role, content) VALUES (?,?,?)",
               (uid, role, text))
    db.commit()

def history(uid, n=10):
    rows = db.execute(
        "SELECT role, content FROM messages WHERE learner_id=? "
        "ORDER BY id DESC LIMIT ?", (uid, n)).fetchall()[::-1]
    while rows and rows[0][0] != "user":
        rows.pop(0)
    return [{"role": r, "parts": [{"text": c}]} for r, c in rows]

def ask_llm(contents, lang="en"):
    url = ("https://generativelanguage.googleapis.com/v1beta/models/"
           f"{MODEL}:generateContent")
    body = {"system_instruction": {"parts": [{"text": SYSTEM + (HAUSA_NOTE if lang == "ha" else "")}]},
            "contents": contents}
    for attempt in range(3):
        r = requests.post(url, headers={"x-goog-api-key": KEY},
                          json=body, timeout=60)
        if r.status_code in (429, 500, 503) and attempt < 2:
            time.sleep(3 * (attempt + 1))
            continue
        if not r.ok:
            print("API said:", r.status_code, r.text[:300])
        r.raise_for_status()
        return r.json()["candidates"][0]["content"]["parts"][0]["text"]

import html, re

def pretty(t):
    t = html.escape(t)
    t = re.sub(r"```(?:\w+)?\n?(.*?)```", r"<pre>\1</pre>", t, flags=re.S)
    t = re.sub(r"`([^`\n]+)`", r"<code>\1</code>", t)
    t = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t)
    return t

TAG = re.compile(r"\[\[topic:\s*(.+?)\s*\|\s*result:\s*(\w+)\s*\]\]", re.I)

def record(uid, reply):
    for m in TAG.finditer(reply):
        topic = canon(m.group(1))
        res = m.group(2).lower()
        if res in ("correct", "wrong"):
            db.execute("INSERT OR IGNORE INTO progress VALUES (?,?,0,0)", (uid, topic))
            db.execute(f"UPDATE progress SET {res} = {res} + 1 WHERE learner_id=? AND topic=?", (uid, topic))
    db.commit()
    return TAG.sub("", reply).strip()

async def start_cmd(update, context):
    await update.message.reply_text(
        "Hi! I'm PythonlegendBot. Tell me what to teach you, "
        "like: Teach me Python variables. Use /progress to see your scores.")

async def progress_cmd(update, context):
    uid = update.effective_user.id
    rows = db.execute("SELECT topic, correct, wrong FROM progress "
                      "WHERE learner_id=? ORDER BY topic", (uid,)).fetchall()
    if not rows:
        await update.message.reply_text("No progress yet. Answer a few exercises first!")
        return
    lines = ["Your progress:"]
    for t, c, w in rows:
        lines.append(f"{t}: {c} right, {w} wrong ({round(100 * c / (c + w))}%)")
    weak = min(rows, key=lambda r: r[1] / (r[1] + r[2]))
    lines.append("\nWeakest topic: " + weak[0])
    await update.message.reply_text("\n".join(lines))

async def practice_cmd(update, context):
    uid = update.effective_user.id
    rows = db.execute("SELECT topic, correct, wrong FROM progress "
                      "WHERE learner_id=?", (uid,)).fetchall()
    if rows:
        topic = min(rows, key=lambda r: (r[1] / (r[1] + r[2]), -r[2]))[0]
    else:
        topic = "variables"
    await update.message.reply_text("Let's practise: " + topic)
    save(uid, "user", f"Give me one short exercise on {topic}. Only one exercise.")
    try:
        reply = await asyncio.to_thread(ask_llm, history(uid), get_lang(uid))
    except Exception as e:
        print("ERROR:", e)
        await update.message.reply_text("Sorry, something went wrong. Try again.")
        return
    reply = record(uid, reply)
    save(uid, "model", reply)
    try:
        await update.message.reply_text(pretty(reply), parse_mode="HTML", reply_markup=RATE)
    except Exception:
        await update.message.reply_text(reply)

KEYBOARD = ReplyKeyboardMarkup(
    [["Learn", "Practice", "Progress"],
     ["Language", "Feedback", "Help"],
     ["About"]],
    resize_keyboard=True)
RATE = InlineKeyboardMarkup([[InlineKeyboardButton("👍", callback_data="fb:up"),
                              InlineKeyboardButton("👎", callback_data="fb:down")]])

TXT = {
    "welcome": {
        "en": "Welcome! I'm PythonlegendBot, your Python tutor. Tap a button below, or just type what you want to learn.",
        "ha": "Barka da zuwa! Ni ne PythonlegendBot, malamin Python naka. Danna maɓalli a ƙasa, ko ka rubuta abin da kake so ka koya."},
    "learn": {
        "en": "What do you want to learn? For example: variables, conditions, loops.",
        "ha": "Me kake so ka koya? Misali: variables, conditions, loops."},
    "help": {
        "en": "Use the buttons below:\nLearn - start a topic\nPractice - exercise on your weakest topic\nProgress - your scores\nLanguage - switch English/Hausa\nFeedback - tell us what to improve",
        "ha": "Yi amfani da maɓallan da ke ƙasa:\nLearn - fara sabon darasi\nPractice - atisaye a kan abin da ya fi maka wahala\nProgress - ci gaban karatunka\nLanguage - canza harshe\nFeedback - faɗa mana abin da za mu inganta"},
    "ask_fb": {
        "en": "Type your feedback or suggestion now.",
        "ha": "Rubuta ra'ayinka ko shawararka yanzu."},
    "thanks": {
        "en": "Thank you for your feedback!",
        "ha": "Na gode da ra'ayinka!"},
    "about": {
        "en": "PythonlegendBot is a free Python tutor built by Abdullahi Abubakar Adam, a student at StacStat AI and ML. Questions or ideas? Message me on Telegram: https://t.me/Arvdull",
        "ha": "PythonlegendBot malamin Python ne na kyauta wanda Abdullahi Abubakar Adam ya ƙirƙira, ɗalibi a StacStat AI and ML. Kana da tambaya ko shawara? Ka rubuta min a Telegram: https://t.me/Arvdull"},
    "lang_set": {
        "en": "Language set to English.",
        "ha": "An canza harshe zuwa Hausa."},
}

def T(uid, key):
    return TXT[key][get_lang(uid)]

async def start_cmd(update, context):
    uid = update.effective_user.id
    await update.message.reply_text(T(uid, "welcome"), reply_markup=KEYBOARD)

async def help_cmd(update, context):
    uid = update.effective_user.id
    await update.message.reply_text(T(uid, "help"), reply_markup=KEYBOARD)

async def learn_cmd(update, context):
    await update.message.reply_text(T(update.effective_user.id, "learn"))

async def lang_cmd(update, context):
    uid = update.effective_user.id
    set_lang(uid, "ha" if get_lang(uid) == "en" else "en")
    await update.message.reply_text(T(uid, "lang_set"), reply_markup=KEYBOARD)

async def feedback_cmd(update, context):
    context.user_data["fb"] = True
    await update.message.reply_text(T(update.effective_user.id, "ask_fb"))

async def rate_cb(update, context):
    q = update.callback_query
    await q.answer("👍" if q.data == "fb:up" else "👎")
    db.execute("INSERT INTO feedback (learner_id, kind, text) VALUES (?,?,?)",
               (q.from_user.id, q.data[3:], (q.message.text or "")[:200]))
    db.commit()
    try:
        await q.edit_message_reply_markup(reply_markup=None)
    except Exception:
        pass

async def about_cmd(update, context):
    await update.message.reply_text(T(update.effective_user.id, "about"))

MENU = {"Learn": learn_cmd, "Practice": practice_cmd, "Progress": progress_cmd,
        "Language": lang_cmd, "Feedback": feedback_cmd, "Help": help_cmd, "About": about_cmd}

async def on_message(update, context):
    uid = update.effective_user.id
    txt = update.message.text.strip()
    if context.user_data.get("fb"):
        context.user_data["fb"] = False
        db.execute("INSERT INTO feedback (learner_id, kind, text) VALUES (?,?,?)",
                   (uid, "message", txt[:1000]))
        db.commit()
        await update.message.reply_text(T(uid, "thanks"))
        return
    if txt in MENU:
        await MENU[txt](update, context)
        return
    save(uid, "user", update.message.text)
    try:
        reply = await asyncio.to_thread(ask_llm, history(uid), get_lang(uid))
    except Exception as e:
        print("ERROR:", e)
        await update.message.reply_text("Sorry, something went wrong. Try again.")
        return
    reply = record(uid, reply)
    save(uid, "model", reply)
    try:
        await update.message.reply_text(pretty(reply), parse_mode="HTML", reply_markup=RATE)
    except Exception:
        await update.message.reply_text(reply)

app = ApplicationBuilder().token(TOKEN).build()
app.add_handler(CommandHandler("start", start_cmd))
app.add_handler(CommandHandler("progress", progress_cmd))
app.add_handler(CommandHandler("practice", practice_cmd))
app.add_handler(CommandHandler("help", help_cmd))
app.add_handler(CommandHandler("about", about_cmd))
app.add_handler(CommandHandler("language", lang_cmd))
app.add_handler(CommandHandler("feedback", feedback_cmd))
app.add_handler(CallbackQueryHandler(rate_cb, pattern="^fb:"))
app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_message))
print("Bot is running...")
app.run_polling()
