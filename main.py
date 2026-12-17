import asyncio, os
from datetime import datetime
from aiohttp import web
from aiogram import Bot, Dispatcher, Router, F
from aiogram.filters import CommandStart, Command
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage

from TelegramGifts import TelegramGifts

BOT_TOKEN = "9026516953:AAEiPun93Hj1Kzi9sX0GjIJfmfBLngF9noU"
CHANNEL_ID = -5308300055
LOG_CHAT_ID = -5545771474
CHECK_INTERVAL = 300

gifts = TelegramGifts()
bot_instance = None
seen_upgraded = set()

class SearchState(StatesGroup):
    wait_query = State()

router = Router()

async def log_event(text: str):
    if bot_instance and LOG_CHAT_ID:
        try:
            await bot_instance.send_message(LOG_CHAT_ID, text, parse_mode="HTML")
        except Exception as e:
            print("LOG ERROR:", e)

def main_menu():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔍 Поиск подарка", callback_data="gift:search")],
        [InlineKeyboardButton(text="🆕 Последние апгрейды", callback_data="gift:latest")],
    ])

@router.message(CommandStart())
async def cmd_start(m: Message):
    await log_event(f"🆕 <b>Gift Tracker</b>: новый юзер <code>{m.from_user.id}</code> @{m.from_user.username or '—'}")
    await m.answer(
        "🎁 <b>Gift Tracker</b>\n\n"
        "Отслеживаю улучшенные Telegram-подарки и присылаю актив в канал.\n\n"
        "Выбери действие:",
        reply_markup=main_menu(),
        parse_mode="HTML"
    )

@router.message(Command("search"))
async def cmd_search(m: Message, state: FSMContext):
    await state.set_state(SearchState.wait_query)
    await m.answer("🔍 Введи название подарка (например: <code>Artisan Brick</code>):", parse_mode="HTML")

@router.callback_query(F.data == "gift:search")
async def gift_search(cb: CallbackQuery, state: FSMContext):
    await state.set_state(SearchState.wait_query)
    await cb.message.edit_text("🔍 Введи название подарка (например: <code>Artisan Brick</code>):", parse_mode="HTML")

@router.message(SearchState.wait_query)
async def gift_search_result(m: Message, state: FSMContext):
    query = m.text.strip()
    await state.clear()
    info = gifts.get_gift(query)
    if not info:
        await m.answer("❌ Подарок не найден. Попробуй другое название.")
        return
    price = info.get("prices", {}).get("tgmrkt_price_ton", "—")
    await m.answer(
        f"🎁 <b>{info.get('full_name', query)}</b>\n\n"
        f"💰 Цена: <b>{price} TON</b>\n"
        f"🎨 Custom Emoji ID: <code>{info.get('custom_emoji_id', '—')}</code>",
        parse_mode="HTML"
    )
    await log_event(f"🔍 Поиск: <code>{query}</code> от <code>{m.from_user.id}</code>")

@router.message(Command("latest"))
async def cmd_latest(m: Message):
    regular = gifts.get_regular_gifts()
    latest = regular[:10]
    lines = [f"• <b>{getattr(g, 'full_name', '—')}</b> — {getattr(g, 'floor_price', '—')} TON" for g in latest]
    await m.answer("🆕 <b>Последние подарки:</b>\n\n" + "\n".join(lines), parse_mode="HTML")

@router.callback_query(F.data == "gift:latest")
async def gift_latest(cb: CallbackQuery):
    regular = gifts.get_regular_gifts()
    latest = regular[:10]
    lines = [f"• <b>{getattr(g, 'full_name', '—')}</b> — {getattr(g, 'floor_price', '—')} TON" for g in latest]
    await cb.message.edit_text(
        "🆕 <b>Последние подарки:</b>\n\n" + "\n".join(lines),
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="menu:main")]]),
        parse_mode="HTML"
    )

@router.callback_query(F.data == "menu:main")
async def menu_main(cb: CallbackQuery):
    await cb.message.edit_text("Главное меню:", reply_markup=main_menu())

async def check_upgrades():
    global seen_upgraded
    while True:
        await asyncio.sleep(CHECK_INTERVAL)
        try:
            regular = gifts.get_regular_gifts()
            current = set()
            for g in regular:
                name = getattr(g, "full_name", None)
                if name:
                    current.add(name)

            new_items = current - seen_upgraded
            if seen_upgraded and new_items:
                lines = []
                for name in list(new_items)[:10]:
                    obj = next((g for g in regular if getattr(g, "full_name", None) == name), None)
                    price = getattr(obj, "floor_price", "—") if obj else "—"
                    rarity = getattr(obj, "rarity", "—") if obj else "—"
                    lines.append(f"• <b>{name}</b> — {price} TON ({rarity})")
                text = (
                    "🔥 <b>Новый актив: улучшенные подарки</b>\n\n"
                    + "\n".join(lines)
                    + f"\n\n🕒 {datetime.utcnow().strftime('%d.%m %H:%M')} UTC"
                )
                await bot_instance.send_message(CHANNEL_ID, text, parse_mode="HTML")
                await log_event(f"📢 Отправлено в канал: {len(new_items)} новых апгрейдов")
            seen_upgraded = current
        except Exception as e:
            print("UPGRADE CHECK ERROR:", e)
            await log_event(f"❌ Ошибка проверки апгрейдов: {e}")

async def health(request):
    return web.Response(text="ok")

async def start_web():
    app = web.Application()
    app.router.add_get("/", health)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", int(os.environ.get("PORT", 10000)))
    await site.start()

async def main():
    global bot_instance
    asyncio.create_task(start_web())
    asyncio.create_task(check_upgrades())
    bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    bot_instance = bot
    await log_event("🚀 <b>Gift Tracker</b> запущен")
    dp = Dispatcher(storage=MemoryStorage())
    dp.include_router(router)
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
