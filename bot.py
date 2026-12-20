
import os
import asyncio
import sqlite3
from aiogram import Bot, Dispatcher, types
from aiogram.filters import CommandStart
from aiogram.utils.keyboard import ReplyKeyboardBuilder

TOKEN = os.getenv("BOT_TOKEN")
if not TOKEN:
    raise RuntimeError("BOT_TOKEN is missing")

db = sqlite3.connect("zveri.db")
db.execute("""
CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY,
    username TEXT
)
""")
db.execute("""
CREATE TABLE IF NOT EXISTS animals (
    user_id INTEGER,
    animal TEXT,
    kind TEXT,
    PRIMARY KEY (user_id, animal, kind)
)
""")
db.commit()

bot = Bot(TOKEN)
dp = Dispatcher()

@dp.message(CommandStart())
async def start(message: types.Message):
    db.execute(
        "INSERT OR REPLACE INTO users VALUES (?, ?)",
        (message.from_user.id, message.from_user.username)
    )
    db.commit()

    kb = ReplyKeyboardBuilder()
    kb.button(text="🐾 Мои зверьки")
    kb.button(text="🔎 Кого ищу")
    kb.button(text="🤝 Найти обмен")
    kb.button(text="👤 Мой профиль")
    kb.adjust(2)

    await message.answer(
        "Привет! Добро пожаловать в Зверообмен 🐾",
        reply_markup=kb.as_markup(resize_keyboard=True)
    )

@dp.message(lambda m: m.text == "🐾 Мои зверьки")
async def mine(message: types.Message):
    await message.answer(
        "Напиши названия зверьков через запятую.\n"
        "Например: Кот, Собака, Медведь"
    )
    # Следующий этап: добавление списка в базу

@dp.message(lambda m: m.text == "🔎 Кого ищу")
async def want(message: types.Message):
    await message.answer(
        "Напиши, каких зверьков хочешь получить через запятую."
    )

@dp.message(lambda m: m.text == "🤝 Найти обмен")
async def search(message: types.Message):
    await message.answer("Поиск обменов скоро заработает 🐾")

@dp.message(lambda m: m.text == "👤 Мой профиль")
async def profile(message: types.Message):
    await message.answer(f"Твой Telegram ID: {message.from_user.id}")

async def main():
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
