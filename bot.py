
import os
import sqlite3
from aiohttp import web

from aiogram import Bot, Dispatcher, types
from aiogram.filters import CommandStart, Command
from aiogram.utils.keyboard import ReplyKeyboardBuilder
from aiogram.webhook.aiohttp_server import SimpleRequestHandler


# ---------- НАСТРОЙКИ ----------

TOKEN = os.getenv("BOT_TOKEN")
WEBHOOK_SECRET = os.getenv("WEBHOOK_SECRET")
RENDER_URL = os.getenv("RENDER_EXTERNAL_URL")
PORT = int(os.getenv("PORT", "10000"))
WEBHOOK_PATH = "/webhook"

if not TOKEN:
    raise RuntimeError("BOT_TOKEN is missing")

if not WEBHOOK_SECRET:
    raise RuntimeError("WEBHOOK_SECRET is missing")

if not RENDER_URL:
    raise RuntimeError("RENDER_EXTERNAL_URL is missing")


# ---------- БАЗА ДАННЫХ ----------

db = sqlite3.connect(os.getenv("DB_PATH", "zveri.db"))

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


# ---------- БОТ ----------

bot = Bot(token=TOKEN)
dp = Dispatcher()

user_states = {}


def main_keyboard():
    kb = ReplyKeyboardBuilder()

    kb.button(text="🐾 Мои зверьки")
    kb.button(text="➕ Добавить зверьков")
    kb.button(text="🔎 Кого ищу")
    kb.button(text="🗑 Удалить зверьков")
    kb.button(text="🤝 Найти обмен")
    kb.button(text="👤 Мой профиль")

    kb.adjust(2, 2, 2)

    return kb.as_markup(resize_keyboard=True)


def parse_names(text):
    return list(dict.fromkeys(
        name.strip().capitalize()
        for name in text.split(",")
        if name.strip()
    ))


def get_animals(user_id, kind):
    rows = db.execute(
        "SELECT animal FROM animals WHERE user_id = ? AND kind = ? ORDER BY animal",
        (user_id, kind)
    ).fetchall()

    return [row[0] for row in rows]


def save_animals(user_id, kind, names):
    db.executemany(
        "INSERT OR IGNORE INTO animals (user_id, animal, kind) VALUES (?, ?, ?)",
        [(user_id, name, kind) for name in names]
    )
    db.commit()


def remove_animals(user_id, kind, names):
    db.executemany(
        "DELETE FROM animals WHERE user_id = ? AND kind = ? AND animal = ?",
        [(user_id, kind, name) for name in names]
    )
    db.commit()


# ---------- КОМАНДЫ ----------

@dp.message(CommandStart())
async def start(message: types.Message):
    user_id = message.from_user.id
    username = message.from_user.username

    db.execute(
        "INSERT OR REPLACE INTO users (user_id, username) VALUES (?, ?)",
        (user_id, username)
    )
    db.commit()

    user_states.pop(user_id, None)

    await message.answer(
        "Привет! Добро пожаловать в Зверообмен 🐾\n\n"
        "Здесь можно указать повторных зверьков, "
        "найти нужных и обменяться с другими участниками.",
        reply_markup=main_keyboard()
    )


@dp.message(Command("cancel"))
async def cancel(message: types.Message):
    user_states.pop(message.from_user.id, None)

    await message.answer(
        "Действие отменено.",
        reply_markup=main_keyboard()
    )


# ---------- МОИ ЗВЕРЬКИ ----------

@dp.message(lambda m: m.text == "🐾 Мои зверьки")
async def mine(message: types.Message):
    user_id = message.from_user.id
    names = get_animals(user_id, "have")

    if not names:
        await message.answer(
            "У тебя пока нет добавленных зверьков.\n"
            "Нажми «➕ Добавить зверьков»."
        )
        return

    await message.answer(
        "Твои зверьки 🐾\n\n" + "\n".join("• " + n for n in names)
    )


@dp.message(lambda m: m.text == "➕ Добавить зверьков")
async def add_have(message: types.Message):
    user_states[message.from_user.id] = "add_have"

    await message.answer(
        "Напиши названия повторных зверьков через запятую.\n\n"
        "Например: Кот, Собака, Медведь\n\n"
        "Для отмены напиши /cancel."
    )


# ---------- КОГО ИЩУ ----------

@dp.message(lambda m: m.text == "🔎 Кого ищу")
async def want(message: types.Message):
    user_id = message.from_user.id
    names = get_animals(user_id, "want")

    user_states[user_id] = "add_want"

    current = ""
    if names:
        current = "\n\nСейчас ты ищешь:\n" + "\n".join(
            "• " + n for n in names
        )

    await message.answer(
        "Напиши, каких зверьков хочешь получить через запятую."
        + current
        + "\n\nДля отмены напиши /cancel."
    )


# ---------- УДАЛЕНИЕ ----------

@dp.message(lambda m: m.text == "🗑 Удалить зверьков")
async def remove_menu(message: types.Message):
    user_states[message.from_user.id] = "remove_choose"

    kb = ReplyKeyboardBuilder()
    kb.button(text="Удалить из моих зверьков")
    kb.button(text="Удалить из желаемых")
    kb.button(text="Отмена")
    kb.adjust(1)

    await message.answer(
        "Из какого списка удалить зверьков?",
        reply_markup=kb.as_markup(resize_keyboard=True)
    )


@dp.message(lambda m: m.text == "Удалить из моих зверьков")
async def remove_have_start(message: types.Message):
    user_states[message.from_user.id] = "remove_have"
    await message.answer("Напиши названия через запятую.")


@dp.message(lambda m: m.text == "Удалить из желаемых")
async def remove_want_start(message: types.Message):
    user_states[message.from_user.id] = "remove_want"
    await message.answer("Напиши названия через запятую.")


@dp.message(lambda m: m.text == "Отмена")
async def remove_cancel(message: types.Message):
    user_states.pop(message.from_user.id, None)
    await message.answer("Отменено.", reply_markup=main_keyboard())


# ---------- ПОИСК ОБМЕНОВ ----------

@dp.message(lambda m: m.text == "🤝 Найти обмен")
async def search(message: types.Message):
    user_id = message.from_user.id

    my_have = set(get_animals(user_id, "have"))
    my_want = set(get_animals(user_id, "want"))

    if not my_have or not my_want:
        await message.answer(
            "Чтобы искать обмены, сначала добавь:\n"
            "1. Повторных зверьков.\n"
            "2. Зверьков, которых хочешь получить."
        )
        return

    users = db.execute(
        "SELECT user_id, username FROM users WHERE user_id != ?",
        (user_id,)
    ).fetchall()

    found = 0

    for other_id, other_username in users:
        other_have = set(get_animals(other_id, "have"))
        other_want = set(get_animals(other_id, "want"))

        i_give = my_have & other_want
        i_get = other_have & my_want

        if not i_give or not i_get:
            continue

        found += 1

        other_contact = (
            "@" + other_username
            if other_username
            else f"Telegram ID: {other_id}"
        )

        my_contact = (
            "@" + (message.from_user.username or "")
            if message.from_user.username
            else f"Telegram ID: {user_id}"
        )

        await message.answer(
            "🎉 Найден взаимный обмен!\n\n"
            f"Ты отдаёшь: {', '.join(sorted(i_give))}\n"
            f"Ты получаешь: {', '.join(sorted(i_get))}\n\n"
            f"Контакт участника: {other_contact}"
        )

        try:
            await bot.send_message(
                other_id,
                "🎉 Найден взаимный обмен!\n\n"
                f"Ты отдаёшь: {', '.join(sorted(i_get))}\n"
                f"Ты получаешь: {', '.join(sorted(i_give))}\n\n"
                f"Контакт участника: {my_contact}"
            )
        except Exception as error:
            print(f"Не удалось отправить уведомление {other_id}: {error}")

    if found == 0:
        await message.answer(
            "Пока взаимных обменов не найдено 🐾\n"
            "Попробуй поискать позже."
        )


# ---------- ПРОФИЛЬ ----------

@dp.message(lambda m: m.text == "👤 Мой профиль")
async def profile(message: types.Message):
    user_id = message.from_user.id

    have = get_animals(user_id, "have")
    want = get_animals(user_id, "want")

    await message.answer(
        f"👤 Твой профиль\n\n"
        f"Telegram ID: {user_id}\n"
        f"Повторных зверьков: {len(have)}\n"
        f"Желаемых зверьков: {len(want)}"
    )


# ---------- ОБРАБОТКА ВВОДА ----------

@dp.message()
async def process_input(message: types.Message):
    user_id = message.from_user.id
    state = user_states.get(user_id)

    if not state:
        return

    if not message.text:
        await message.answer("Отправь названия текстом.")
        return

    names = parse_names(message.text)

    if not names:
        await message.answer("Не удалось распознать названия. Попробуй ещё раз.")
        return

    if state == "add_have":
        save_animals(user_id, "have", names)
        answer = "Добавлено в твои зверьки:\n" + "\n".join(names)

    elif state == "add_want":
        save_animals(user_id, "want", names)
        answer = "Добавлено в список желаемых:\n" + "\n".join(names)

    elif state == "remove_have":
        remove_animals(user_id, "have", names)
        answer = "Удалено из твоих зверьков:\n" + "\n".join(names)

    elif state == "remove_want":
        remove_animals(user_id, "want", names)
        answer = "Удалено из желаемых:\n" + "\n".join(names)

    else:
        return

    user_states.pop(user_id, None)

    await message.answer(answer, reply_markup=main_keyboard())


# ---------- WEBHOOK ДЛЯ RENDER ----------

async def on_startup(app):
    webhook_url = RENDER_URL.rstrip("/") + WEBHOOK_PATH

    await bot.set_webhook(
        url=webhook_url,
        secret_token=WEBHOOK_SECRET
    )

    print("Bot webhook started:", webhook_url)


async def on_shutdown(app):
    await bot.session.close()
    db.close()


app = web.Application()

SimpleRequestHandler(
    dispatcher=dp,
    bot=bot,
    secret_token=WEBHOOK_SECRET
).register(app, path=WEBHOOK_PATH)

app.on_startup.append(on_startup)
app.on_shutdown.append(on_shutdown)


if __name__ == "__main__":
    web.run_app(
        app,
        host="0.0.0.0",
        port=PORT
    )
