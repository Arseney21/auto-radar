import asyncio
import logging
import os
import sqlite3
from pathlib import Path

from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command, CommandStart
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from dotenv import load_dotenv

load_dotenv()
TOKEN = os.getenv("BOT_TOKEN")
DB_PATH = Path("auto_radar.db")

logging.basicConfig(level=logging.INFO)
dp = Dispatcher()

SOURCES = ("Avito", "Drom", "Auto.ru")


def db():
    conn = sqlite3.connect(DB_PATH)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS settings (
            user_id INTEGER PRIMARY KEY,
            min_price INTEGER NOT NULL DEFAULT 0,
            max_price INTEGER NOT NULL DEFAULT 3000000,
            region TEXT NOT NULL DEFAULT 'Новосибирск и Новосибирская область',
            sources TEXT NOT NULL DEFAULT 'Avito,Drom,Auto.ru'
        )
    """)
    conn.commit()
    return conn


def get_settings(user_id: int):
    with db() as conn:
        conn.execute("INSERT OR IGNORE INTO settings(user_id) VALUES (?)", (user_id,))
        row = conn.execute(
            "SELECT min_price, max_price, region, sources FROM settings WHERE user_id=?",
            (user_id,)
        ).fetchone()
    return row


def update_settings(user_id: int, **values):
    allowed = {"min_price", "max_price", "region", "sources"}
    values = {k: v for k, v in values.items() if k in allowed}
    if not values:
        return
    with db() as conn:
        conn.execute("INSERT OR IGNORE INTO settings(user_id) VALUES (?)", (user_id,))
        fields = ", ".join(f"{key}=?" for key in values)
        conn.execute(
            f"UPDATE settings SET {fields} WHERE user_id=?",
            (*values.values(), user_id)
        )
        conn.commit()


def settings_keyboard(user_id: int):
    min_price, max_price, region, sources_csv = get_settings(user_id)
    active = set(filter(None, sources_csv.split(",")))
    rows = []
    for source in SOURCES:
        mark = "✅" if source in active else "▫️"
        rows.append([InlineKeyboardButton(
            text=f"{mark} {source}",
            callback_data=f"source:{source}"
        )])
    rows.append([InlineKeyboardButton(text="🔄 Обновить настройки", callback_data="refresh")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def settings_text(user_id: int):
    min_price, max_price, region, sources_csv = get_settings(user_id)
    sources = ", ".join(filter(None, sources_csv.split(","))) or "не выбраны"
    return (
        "⚙️ <b>Настройки AUTO RADAR</b>\n\n"
        f"💰 Цена: <b>{min_price:,} – {max_price:,} ₽</b>\n"
        f"📍 Регион: <b>{region}</b>\n"
        f"🔎 Площадки: <b>{sources}</b>\n\n"
        "Изменить цену: <code>/price 100000 800000</code>\n"
        "Изменить регион: <code>/region Новосибирск</code>"
    )


@dp.message(CommandStart())
async def start(message: Message):
    get_settings(message.from_user.id)
    await message.answer(
        "🚗 <b>AUTO RADAR</b>\n\n"
        "Бот для отслеживания новых объявлений о продаже автомобилей.\n"
        "Сейчас настраиваем фильтры, затем подключим поиск и уведомления.\n\n"
        "Команды:\n"
        "/settings — настройки поиска\n"
        "/price МИН МАКС — диапазон цены\n"
        "/region ГОРОД — регион поиска",
        parse_mode="HTML"
    )


@dp.message(Command("settings"))
async def settings(message: Message):
    user_id = message.from_user.id
    await message.answer(
        settings_text(user_id),
        reply_markup=settings_keyboard(user_id),
        parse_mode="HTML"
    )


@dp.callback_query(F.data.startswith("source:"))
async def toggle_source(callback: CallbackQuery):
    user_id = callback.from_user.id
    source = callback.data.split(":", 1)[1]
    min_price, max_price, region, sources_csv = get_settings(user_id)
    active = set(filter(None, sources_csv.split(",")))
    if source in active:
        active.remove(source)
    else:
        active.add(source)
    ordered = [s for s in SOURCES if s in active]
    update_settings(user_id, sources=",".join(ordered))
    await callback.message.edit_text(
        settings_text(user_id),
        reply_markup=settings_keyboard(user_id),
        parse_mode="HTML"
    )
    await callback.answer("Настройки обновлены")


@dp.callback_query(F.data == "refresh")
async def refresh(callback: CallbackQuery):
    await callback.message.edit_text(
        settings_text(callback.from_user.id),
        reply_markup=settings_keyboard(callback.from_user.id),
        parse_mode="HTML"
    )
    await callback.answer()


@dp.message(Command("price"))
async def price(message: Message):
    parts = (message.text or "").split()
    if len(parts) != 3 or not all(p.isdigit() for p in parts[1:]):
        await message.answer("Формат: <code>/price 100000 800000</code>", parse_mode="HTML")
        return
    low, high = map(int, parts[1:])
    if low < 0 or high <= low:
        await message.answer("Максимальная цена должна быть больше минимальной.")
        return
    update_settings(message.from_user.id, min_price=low, max_price=high)
    await message.answer(f"Диапазон цены сохранён: {low:,} – {high:,} ₽".replace(",", " "))


@dp.message(Command("region"))
async def region(message: Message):
    value = (message.text or "").partition(" ")[2].strip()
    if not value:
        await message.answer("Напиши регион после команды. Например: <code>/region Новосибирск</code>", parse_mode="HTML")
        return
    update_settings(message.from_user.id, region=value[:100])
    await message.answer(f"Регион сохранён: {value[:100]}")


@dp.message()
async def fallback(message: Message):
    await message.answer("Используй /settings, чтобы посмотреть настройки AUTO RADAR.")


async def main():
    if not TOKEN:
        raise RuntimeError("Не найден BOT_TOKEN. Добавь токен в переменные окружения.")
    bot = Bot(TOKEN)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
