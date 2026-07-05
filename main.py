import asyncio
import logging
import sqlite3
import os
from datetime import datetime, timedelta

from aiogram import Bot, Dispatcher, F
from aiogram.types import Message, BotCommand

# ==========================
# CONFIG
# ==========================

TOKEN = os.getenv("BOT_TOKEN")  # или вставь строкой "TOKEN"

SPAM_LIMIT = 5
SPAM_TIME = 7  # минут

logging.basicConfig(level=logging.INFO)

bot = Bot(TOKEN)
dp = Dispatcher()

# ==========================
# DATABASE
# ==========================

db = sqlite3.connect("bot.db", check_same_thread=False)
cur = db.cursor()

cur.execute("""
CREATE TABLE IF NOT EXISTS spam (
    chat_id INTEGER,
    user_id INTEGER,
    time TEXT
)
""")

cur.execute("""
CREATE TABLE IF NOT EXISTS history (
    chat_id INTEGER,
    user_id INTEGER,
    time TEXT,
    reason TEXT,
    count INTEGER
)
""")

cur.execute("""
CREATE TABLE IF NOT EXISTS warnings (
    chat_id INTEGER,
    user_id INTEGER,
    date TEXT
)
""")

db.commit()

# ==========================
# HELPERS
# ==========================

def now():
    return datetime.utcnow()

def today():
    return now().date().isoformat()

# ==========================
# DB FUNCTIONS
# ==========================

def add_spam(chat_id, user_id):
    cur.execute(
        "INSERT INTO spam VALUES (?, ?, ?)",
        (chat_id, user_id, now().isoformat())
    )
    db.commit()


def get_spam(chat_id, user_id):
    cur.execute(
        "SELECT time FROM spam WHERE chat_id=? AND user_id=?",
        (chat_id, user_id)
    )
    return cur.fetchall()


def add_history(chat_id, user_id, reason, count):
    cur.execute(
        "INSERT INTO history VALUES (?, ?, ?, ?, ?)",
        (chat_id, user_id, now().isoformat(), reason, count)
    )
    db.commit()


def check_warning(chat_id, user_id, date):
    cur.execute(
        "SELECT * FROM warnings WHERE chat_id=? AND user_id=? AND date=?",
        (chat_id, user_id, date)
    )
    return cur.fetchall()


def add_warning(chat_id, user_id, date):
    cur.execute(
        "INSERT INTO warnings VALUES (?, ?, ?)",
        (chat_id, user_id, date)
    )
    db.commit()

# ==========================
# COMMANDS
# ==========================

async def set_commands():
    await bot.set_my_commands([
        BotCommand(command="stats", description="Статистика"),
        BotCommand(command="topspam", description="Топ спамеров"),
    ])

# ==========================
# ANTI-SPAM
# ==========================

@dp.message(F.sticker | F.photo | F.video | F.animation)
async def anti_spam(message: Message):

    if not message.from_user:
        return

    chat_id = message.chat.id
    user_id = message.from_user.id

    add_spam(chat_id, user_id)

    rows = get_spam(chat_id, user_id)

    times = [
        datetime.fromisoformat(t[0])
        for t in rows
    ]

    border = now() - timedelta(minutes=SPAM_TIME)

    recent = [t for t in times if t > border]

    if len(recent) < SPAM_LIMIT:
        return

    # причина
    reason = []
    if message.sticker:
        reason.append("Sticker")
    if message.photo:
        reason.append("Photo")
    if message.video:
        reason.append("Video")
    if message.animation:
        reason.append("GIF")

    reason = ", ".join(reason) or "Media"

    add_history(chat_id, user_id, reason, len(recent))

    # предупреждение (1 раз в день)
    if not check_warning(chat_id, user_id, today()):

        add_warning(chat_id, user_id, today())

        await message.answer(
            f"⚠ {message.from_user.full_name} превысил лимит спама!\n"
            f"📌 Причина: {reason}\n"
            f"📊 Кол-во: {len(recent)}/{SPAM_TIME} мин"
        )

# ==========================
# STATS
# ==========================

@dp.message(F.text == "/stats")
async def stats(message: Message):

    cur.execute("""
        SELECT COUNT(*) FROM history WHERE chat_id=?
    """, (message.chat.id,))

    total = cur.fetchone()[0]

    cur.execute("""
        SELECT COUNT(DISTINCT user_id) FROM history WHERE chat_id=?
    """, (message.chat.id,))

    users = cur.fetchone()[0]

    await message.answer(
        f"📊 СТАТИСТИКА\n\n"
        f"🔥 Спам: {total}\n"
        f"👥 Нарушителей: {users}"
    )

# ==========================
# TOP SPAM
# ==========================

@dp.message(F.text == "/topspam")
async def topspam(message: Message):

    cur.execute("""
        SELECT user_id, COUNT(*) as c
        FROM history
        WHERE chat_id=?
        GROUP BY user_id
        ORDER BY c DESC
        LIMIT 10
    """, (message.chat.id,))

    rows = cur.fetchall()

    if not rows:
        await message.answer("📊 Нет спама")
        return

    text = "🏆 ТОП СПАМЕРОВ\n\n"

    for i, (user_id, count) in enumerate(rows, 1):
        text += f"{i}. {user_id} — {count}\n"

    await message.answer(text)

# ==========================
# START
# ==========================

async def main():

    if not TOKEN:
        raise ValueError("BOT_TOKEN is not set")

    await set_commands()

    print("✅ Bot started")

    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())