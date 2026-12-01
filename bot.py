import asyncio
import os
import random
import time
from aiohttp import web

from aiogram import Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import (
    KeyboardButton,
    LabeledPrice,
    Message,
    PreCheckoutQuery,
    ReplyKeyboardMarkup,
)

import database as db

# ================== НАСТРОЙКИ ==================
BOT_TOKEN = os.getenv("BOT_TOKEN", "ВСТАВЬ_СЮДА_СВОЙ_ТОКЕН")
ADMIN_ID = int(os.getenv("ADMIN_ID", "123456789"))  # <-- Впиши свой Telegram ID

# ================== ИГРОВЫЕ ДАННЫЕ ==================
JOBS = {
    "Начальные": {
        "🧹 Уборщик": {"min": 150, "max": 300, "stamina": 5, "chance": 95, "desc": "Простая подработка, почти без риска."},
        "📦 Курьер": {"min": 350, "max": 600, "stamina": 10, "chance": 90, "desc": "Развозка заказов по городу."},
    },
    "Средние": {
        "🔧 Автомеханик": {"min": 800, "max": 1400, "stamina": 15, "chance": 85, "desc": "Ремонт тачек в гараже, стабильный кэш."},
        "💻 Фрилансер": {"min": 1300, "max": 2200, "stamina": 20, "chance": 80, "desc": "Делаешь заказы на удалёнке."},
    },
    "Профи": {
        "📈 Трейдер": {"min": 2500, "max": 5000, "stamina": 30, "chance": 70, "desc": "Высокий доход, но можно прогореть."},
        "🕵️ Хакер": {"min": 4500, "max": 8500, "stamina": 40, "chance": 60, "desc": "Максимальный куш для рисковых."},
    },
}

BUSINESSES = {
    "☕ Кофейня": {"key": "coffee", "price": 15000, "hourly": 900, "currency": "rub", "limit": None},
    "🚗 Автомойка": {"key": "carwash", "price": 50000, "hourly": 3200, "currency": "rub", "limit": None},
    "🏨 Отель": {"key": "hotel", "price": 180000, "hourly": 12000, "currency": "rub", "limit": None},
    "💎 Криптобиржа [ЛИМИТ]": {"key": "crypto", "price": 50, "hourly": 35000, "currency": "usd", "limit": 5},
    "🚀 Космопорт [ЛИМИТ]": {"key": "space", "price": 150, "hourly": 120000, "currency": "usd", "limit": 2},
}

CRAFT_COST = 2000
CRAFT_POOL = [
    ("⚪ Обычный", 55, [("Ржавый ключ", 600), ("Старый чип", 800), ("Медная шестерня", 900)]),
    ("🟢 Редкий", 25, [("Серебряный слиток", 2200), ("Тактический нож", 2600)]),
    ("🔵 Эпический", 13, [("Золотой слиток", 5500), ("Редкий артефакт", 6500)]),
    ("🟣 Легендарный", 5, [("Алмазная корона", 16000), ("Чёрный бриллиант", 20000)]),
    ("🔴 Мифический", 2, [("Сердце реактора", 55000), ("Корона Императора", 75000)]),
]

STARS_PACKS = {
    "⭐ 50 Stars → 10 $": (50, 10),
    "⭐ 200 Stars → 50 $": (200, 50),
    "⭐ 500 Stars → 150 $": (500, 150),
}

USD_SHOP = {
    "⚡ Энергетик (+50 стамины) — 2 $": ("energy", 2),
    "🔋 +20 макс. стамины — 15 $": ("max_stamina", 15),
    "💵 Обменять 10 $ → 40 000 ₽": ("exchange", 10),
}

# ================== СОСТОЯНИЯ И ХЕЛПЕРЫ ==================
class BotStates(StatesGroup):
    waiting_nick = State()
    waiting_bank_dep = State()
    waiting_bank_wd = State()
    waiting_dice_bet = State()
    waiting_npc_sell_id = State()
    waiting_market_sell = State()
    waiting_market_buy_id = State()


LAST_BOT_MSG: dict[int, int] = {}
router = Router()


def kb(rows: list[list[str]]) -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=t) for t in row] for row in rows],
        resize_keyboard=True,
    )


def main_menu_kb(user_id: int) -> ReplyKeyboardMarkup:
    rows = [
        ["💼 Работы", "⚒ Крафт", "🏢 Бизнесы"],
        ["🏦 Банк", "🛒 Рынок", "🎲 Кости"],
        ["💵 Магазин $", "👤 Профиль", "📖 Гайды"],
    ]
    if user_id == ADMIN_ID:
        rows.append(["🛠 Админка"])
    return kb(rows)


async def send_clean(message: Message, text: str, reply_markup=None):
    uid = message.from_user.id
    try:
        await message.delete()
    except Exception:
        pass
    old_id = LAST_BOT_MSG.get(uid)
    if old_id:
        try:
            await message.bot.delete_message(chat_id=message.chat.id, message_id=old_id)
        except Exception:
            pass
    sent = await message.answer(text, reply_markup=reply_markup)
    LAST_BOT_MSG[uid] = sent.message_id


# ================== СТАРТ И ГЛАВНОЕ МЕНЮ ==================
@router.message(CommandStart())
@router.message(F.text == "🏠 Главное меню")
async def cmd_start(message: Message, state: FSMContext):
    await state.clear()
    u = db.get_user(message.from_user.id, message.from_user.first_name or "Игрок")
    text = (
        f"👋 Привет, <b>{u['nickname']}</b>!\n\n"
        f"💰 Баланс: <b>{u['rub']:,} ₽</b> | <b>{u['usd']:,} $</b>\n"
        f"⚡ Стамина: <b>{u['stamina']}/{u['max_stamina']}</b>\n\n"
        f"Выбирай раздел в меню ниже:"
    )
    await send_clean(message, text, main_menu_kb(message.from_user.id))


# ================== РАБОТЫ (БЕЗ КД, КАРТОЧКИ) ==================
@router.message(F.text == "💼 Работы")
@router.message(F.text == "⬅️ К категориям работ")
async def works_categories(message: Message, state: FSMContext):
    await state.clear()
    u = db.get_user(message.from_user.id)
    text = (
        f"💼 <b>Биржа труда</b> (без КД!)\n"
        f"⚡ Твоя стамина: <b>{u['stamina']}/{u['max_stamina']}</b>\n\n"
        f"Выбери уровень работ:"
    )
    await send_clean(message, text, kb([["🟢 Начальные", "🟡 Средние", "🔴 Профи"], ["🏠 Главное меню"]]))


@router.message(F.text.in_({"🟢 Начальные", "🟡 Средние", "🔴 Профи"}))
async def works_list(message: Message, state: FSMContext):
    cat = message.text.split(" ", 1)[1]
    await state.update_data(job_cat=cat)
    job_names = list(JOBS[cat].keys())
    rows = [[name] for name in job_names] + [["⬅️ К категориям работ", "🏠 Главное меню"]]
    await send_clean(message, f"💼 <b>Работы — {cat}</b>\nВыбери работу, чтобы открыть карточку:", kb(rows))


def find_job(name: str):
    for cat, jobs in JOBS.items():
        if name in jobs:
            return cat, jobs[name]
    return None, None


@router.message(F.text.func(lambda t: find_job(t or "")[1] is not None))
async def job_card(message: Message, state: FSMContext):
    cat, info = find_job(message.text)
    await state.update_data(selected_job=message.text, job_cat=cat)
    u = db.get_user(message.from_user.id)
    text = (
        f"📋 <b>Карточка работы: {message.text}</b>\n"
        f"<i>{info['desc']}</i>\n\n"
        f"💵 Выплата: <b>{info['min']:,} – {info['max']:,} ₽</b>\n"
        f"⚡ Расход стамины: <b>{info['stamina']}</b> (у тебя {u['stamina']})\n"
        f"🎯 Шанс успеха: <b>{info['chance']}%</b>\n"
        f"⏱ Кулдаун: <b>Нет</b>"
    )
    await send_clean(message, text, kb([["✅ Работать"], ["⬅️ К категориям работ", "🏠 Главное меню"]]))


@router.message(F.text == "✅ Работать")
async def do_work(message: Message, state: FSMContext):
    data = await state.get_data()
    job_name = data.get("selected_job")
    _, info = find_job(job_name or "")
    if not info:
        await send_clean(message, "Сначала выбери работу.", main_menu_kb(message.from_user.id))
        return

    if not db.spend_stamina(message.from_user.id, info["stamina"]):
        u = db.get_user(message.from_user.id)
        await send_clean(
            message,
            f"⚡ Не хватает стамины! Нужно <b>{info['stamina']}</b>, у тебя <b>{u['stamina']}</b>.\n"
            f"Она восстанавливается (+1 каждые 2 мин) или купи энергетик в 💵 Магазине $.",
            kb([["✅ Работать"], ["⬅️ К категориям работ", "🏠 Главное меню"]]),
        )
        return

    if random.randint(1, 100) <= info["chance"]:
        pay = random.randint(info["min"], info["max"])
        db.add_balance(message.from_user.id, rub=pay)
        res = f"✅ Ты отработал как <b>{job_name}</b> и получил <b>+{pay:,} ₽</b>!"
    else:
        res = f"❌ На работе <b>{job_name}</b> что-то пошло не так. Ты потратил стамину, но ничего не получил."

    u = db.get_user(message.from_user.id)
    text = f"{res}\n\n💰 Баланс: <b>{u['rub']:,} ₽</b> | ⚡ Стамина: <b>{u['stamina']}/{u['max_stamina']}</b>"
    await send_clean(message, text, kb([["✅ Работать"], ["⬅️ К категориям работ", "🏠 Главное меню"]]))


# ================== КРАФТ ==================
@router.message(F.text == "⚒ Крафт")
async def craft_menu(message: Message):
    u = db.get_user(message.from_user.id)
    chances = "\n".join(f"• {rarity}: <b>{ch}%</b>" for rarity, ch, _ in CRAFT_POOL)
    text = (
        f"⚒ <b>Крафт предметов</b>\n"
        f"Стоимость одной попытки: <b>{CRAFT_COST:,} ₽</b>\n"
        f"Твой баланс: <b>{u['rub']:,} ₽</b>\n\n"
        f"<b>Шансы выпадения:</b>\n{chances}"
    )
    await send_clean(message, text, kb([["🎲 Скрафтить (2 000 ₽)"], ["🏠 Главное меню"]]))


@router.message(F.text == "🎲 Скрафтить (2 000 ₽)")
async def do_craft(message: Message):
    u = db.get_user(message.from_user.id)
    if u["rub"] < CRAFT_COST:
        await send_clean(message, f"❌ Нужно {CRAFT_COST:,} ₽, у тебя {u['rub']:,} ₽.", kb([["🏠 Главное меню"]]))
        return

    db.add_balance(message.from_user.id, rub=-CRAFT_COST)
    roll = random.randint(1, 100)
    acc = 0
    chosen_rarity, chosen_items = CRAFT_POOL[0][0], CRAFT_POOL[0][2]
    for rarity, ch, items in CRAFT_POOL:
        acc += ch
        if roll <= acc:
            chosen_rarity, chosen_items = rarity, items
            break

    item_name, sell_price = random.choice(chosen_items)
    db.add_item(message.from_user.id, item_name, chosen_rarity, sell_price)
    u = db.get_user(message.from_user.id)
    text = (
        f"🎉 Тебе выпало:\n"
        f"<b>{item_name}</b> ({chosen_rarity})\n"
        f"💵 Цена у скупщика: <b>{sell_price:,} ₽</b>\n\n"
        f"Предмет добавлен в инвентарь. Остаток: <b>{u['rub']:,} ₽</b>"
    )
    await send_clean(message, text, kb([["🎲 Скрафтить (2 000 ₽)"], ["🛒 Рынок", "🏠 Главное меню"]]))


# ================== БИЗНЕСЫ ==================
@router.message(F.text == "🏢 Бизнесы")
async def biz_menu(message: Message):
    bizes = db.get_user_businesses(message.from_user.id)
    total_accrued = sum(b["accrued"] for b in bizes)
    lines = []
    for title, b in BUSINESSES.items():
        cur = "₽" if b["currency"] == "rub" else "$"
        lim = f" (осталось {b['limit'] - db.count_business_owners(b['key'])}/{b['limit']})" if b["limit"] else ""
        lines.append(f"• <b>{title}</b> — {b['price']:,} {cur} | +{b['hourly']:,} ₽/ч{lim}")

    text = (
        f"🏢 <b>Бизнесы</b>\n"
        f"У тебя бизнесов: <b>{len(bizes)}</b> | В кассе: <b>{total_accrued:,} ₽</b>\n\n"
        + "\n".join(lines)
    )
    rows = [["💰 Снять кассу"]] + [[t] for t in BUSINESSES.keys()] + [["🏠 Главное меню"]]
    await send_clean(message, text, kb(rows))


@router.message(F.text == "💰 Снять кассу")
async def biz_collect(message: Message):
    collected = db.collect_businesses(message.from_user.id)
    msg = f"✅ Снято с кассы бизнесов: <b>+{collected:,} ₽</b>!" if collected > 0 else "Касса пока пуста — подожди немного."
    await send_clean(message, msg, kb([["🏢 Бизнесы", "🏠 Главное меню"]]))


@router.message(F.text.in_(BUSINESSES.keys()))
async def biz_buy(message: Message):
    b = BUSINESSES[message.text]
    ok, msg = db.buy_business(
        message.from_user.id, b["key"], message.text, b["price"], b["hourly"], b["currency"], b["limit"]
    )
    await send_clean(message, ("✅ " if ok else "❌ ") + msg, kb([["🏢 Бизнесы", "🏠 Главное меню"]]))


# ================== БАНК ==================
@router.message(F.text == "🏦 Банк")
async def bank_menu(message: Message, state: FSMContext):
    await state.clear()
    bank_bal = db.calc_bank_interest(message.from_user.id)
    u = db.get_user(message.from_user.id)
    text = (
        f"🏦 <b>Банк</b>\n\n"
        f"💳 На счёте: <b>{bank_bal:,} ₽</b>\n"
        f"💰 На руках: <b>{u['rub']:,} ₽</b>\n\n"
        f"📌 Ставка: <b>+3% каждые 24 часа</b>\n"
        f"📌 Комиссия: пополнение <b>5%</b>, снятие <b>2%</b>"
    )
    await send_clean(message, text, kb([["📥 Положить в банк", "📤 Снять с банка"], ["🏠 Главное меню"]]))


@router.message(F.text == "📥 Положить в банк")
async def bank_dep_start(message: Message, state: FSMContext):
    await state.set_state(BotStates.waiting_bank_dep)
    await send_clean(message, "Введи сумму в рублях для пополнения (комиссия 5%):", kb([["🏠 Главное меню"]]))


@router.message(BotStates.waiting_bank_dep)
async def bank_dep_finish(message: Message, state: FSMContext):
    if not message.text.isdigit():
        await send_clean(message, "Введи просто число.", kb([["🏠 Главное меню"]]))
        return
    amount = int(message.text)
    u = db.get_user(message.from_user.id)
    if amount < 100 or amount > u["rub"]:
        await send_clean(message, "Неверная сумма или не хватает рублей.", kb([["🏦 Банк", "🏠 Главное меню"]]))
        await state.clear()
        return
    net = int(amount * 0.95)
    db.calc_bank_interest(message.from_user.id)
    u = db.get_user(message.from_user.id)
    db.update_user(message.from_user.id, rub=u["rub"] - amount, bank=u["bank"] + net)
    await state.clear()
    await send_clean(message, f"✅ Зачислено на вклад: <b>{net:,} ₽</b> (комиссия {amount - net:,} ₽).", kb([["🏦 Банк", "🏠 Главное меню"]]))


@router.message(F.text == "📤 Снять с банка")
async def bank_wd_start(message: Message, state: FSMContext):
    await state.set_state(BotStates.waiting_bank_wd)
    await send_clean(message, "Введи сумму для снятия (комиссия 2%):", kb([["🏠 Главное меню"]]))


@router.message(BotStates.waiting_bank_wd)
async def bank_wd_finish(message: Message, state: FSMContext):
    if not message.text.isdigit():
        await send_clean(message, "Введи просто число.", kb([["🏠 Главное меню"]]))
        return
    amount = int(message.text)
    bank_bal = db.calc_bank_interest(message.from_user.id)
    if amount < 100 or amount > bank_bal:
        await send_clean(message, "Неверная сумма или недостаточно средств в банке.", kb([["🏦 Банк", "🏠 Главное меню"]]))
        await state.clear()
        return
    net = int(amount * 0.98)
    u = db.get_user(message.from_user.id)
    db.update_user(message.from_user.id, rub=u["rub"] + net, bank=bank_bal - amount)
    await state.clear()
    await send_clean(message, f"✅ Выдано на руки: <b>{net:,} ₽</b> (комиссия {amount - net:,} ₽).", kb([["🏦 Банк", "🏠 Главное меню"]]))


# ================== РЫНОК ==================
@router.message(F.text == "🛒 Рынок")
async def market_menu(message: Message, state: FSMContext):
    await state.clear()
    lots = db.get_market_listings(10)
    if lots:
        lots_txt = "\n".join(f"• Лоты #{l['id']}: <b>{l['item_name']}</b> ({l['rarity']}) — <b>{l['price']:,} ₽</b>" for l in lots)
    else:
        lots_txt = "Пока лотов нет."
    text = f"🛒 <b>Рынок предметов</b> (комиссия продажи 5%)\n\n{lots_txt}"
    await send_clean(
        message,
        text,
        kb([["💰 Продать скупщику", "📤 Выставить на рынок"], ["🛍 Купить лот"], ["🏠 Главное меню"]]),
    )


@router.message(F.text == "💰 Продать скупщику")
async def npc_sell_start(message: Message, state: FSMContext):
    inv = db.get_inventory(message.from_user.id)
    if not inv:
        await send_clean(message, "Инвентарь пуст — скрафти что-нибудь в ⚒ Крафте.", kb([["🛒 Рынок", "🏠 Главное меню"]]))
        return
    items_txt = "\n".join(f"• ID <code>{i['id']}</code>: <b>{i['name']}</b> ({i['rarity']}) — {i['sell_price']:,} ₽" for i in inv[:15])
    await state.set_state(BotStates.waiting_npc_sell_id)
    await send_clean(message, f"Введи <b>ID предмета</b> для мгновенной продажи:\n\n{items_txt}", kb([["🏠 Главное меню"]]))


@router.message(BotStates.waiting_npc_sell_id)
async def npc_sell_finish(message: Message, state: FSMContext):
    if not message.text.isdigit():
        await send_clean(message, "Нужен числовой ID предмета.", kb([["🏠 Главное меню"]]))
        return
    ok, price, name = db.sell_item_npc(message.from_user.id, int(message.text))
    await state.clear()
    msg = f"✅ Продано <b>{name}</b> за <b>+{price:,} ₽</b>!" if ok else "❌ Предмет не найден."
    await send_clean(message, msg, kb([["🛒 Рынок", "🏠 Главное меню"]]))


@router.message(F.text == "📤 Выставить на рынок")
async def market_sell_start(message: Message, state: FSMContext):
    inv = db.get_inventory(message.from_user.id)
    if not inv:
        await send_clean(message, "Инвентарь пуст.", kb([["🛒 Рынок", "🏠 Главное меню"]]))
        return
    items_txt = "\n".join(f"• ID <code>{i['id']}</code>: <b>{i['name']}</b> ({i['rarity']})" for i in inv[:15])
    await state.set_state(BotStates.waiting_market_sell)
    await send_clean(
        message,
        f"Отправь в формате: <code>ID ЦЕНА</code> (например <code>3 5000</code>):\n\n{items_txt}",
        kb([["🏠 Главное меню"]]),
    )


@router.message(BotStates.waiting_market_sell)
async def market_sell_finish(message: Message, state: FSMContext):
    parts = message.text.split()
    if len(parts) != 2 or not parts[0].isdigit() or not parts[1].isdigit():
        await send_clean(message, "Формат: <code>ID ЦЕНА</code> (два числа через пробел).", kb([["🏠 Главное меню"]]))
        return
    ok, msg = db.list_item_market(message.from_user.id, int(parts[0]), int(parts[1]))
    await state.clear()
    await send_clean(message, ("✅ " if ok else "❌ ") + msg, kb([["🛒 Рынок", "🏠 Главное меню"]]))


@router.message(F.text == "🛍 Купить лот")
async def market_buy_start(message: Message, state: FSMContext):
    await state.set_state(BotStates.waiting_market_buy_id)
    await send_clean(message, "Введи номер лота (число), который хочешь купить:", kb([["🏠 Главное меню"]]))


@router.message(BotStates.waiting_market_buy_id)
async def market_buy_finish(message: Message, state: FSMContext):
    if not message.text.isdigit():
        await send_clean(message, "Введи номер лота числом.", kb([["🏠 Главное меню"]]))
        return
    ok, msg = db.buy_market_listing(message.from_user.id, int(message.text))
    await state.clear()
    await send_clean(message, ("✅ " if ok else "❌ ") + msg, kb([["🛒 Рынок", "🏠 Главное меню"]]))


# ================== КОСТИ (КАЗИНО) ==================
@router.message(F.text == "🎲 Кости")
async def dice_start(message: Message, state: FSMContext):
    u = db.get_user(message.from_user.id)
    await state.set_state(BotStates.waiting_dice_bet)
    await send_clean(
        message,
        f"🎲 <b>Кости</b>\nВыпадает 4, 5 или 6 — выигрыш <b>x2</b>. Выпадает 1, 2 или 3 — проигрыш.\n"
        f"Твой баланс: <b>{u['rub']:,} ₽</b>\n\nВведи ставку:",
        kb([["🏠 Главное меню"]]),
    )


@router.message(BotStates.waiting_dice_bet)
async def dice_play(message: Message, state: FSMContext):
    if not message.text.isdigit():
        await send_clean(message, "Введи ставку числом.", kb([["🏠 Главное меню"]]))
        return
    bet = int(message.text)
    u = db.get_user(message.from_user.id)
    if bet < 100 or bet > u["rub"]:
        await send_clean(message, "Минимальная ставка 100 ₽, и она не может превышать твой баланс.", kb([["🎲 Кости", "🏠 Главное меню"]]))
        await state.clear()
        return

    await state.clear()
    db.add_balance(message.from_user.id, rub=-bet)
    dice_msg = await message.answer_dice(emoji="🎲")
    val = dice_msg.dice.value
    await asyncio.sleep(2.5)

    if val >= 4:
        win = bet * 2
        db.add_balance(message.from_user.id, rub=win)
        res = f"🎉 Выпало <b>{val}</b>! Ты выиграл <b>+{win:,} ₽</b>!"
    else:
        res = f"💀 Выпало <b>{val}</b>. Ставка {bet:,} ₽ сгорела."

    u = db.get_user(message.from_user.id)
    await send_clean(message, f"{res}\n💰 Баланс: <b>{u['rub']:,} ₽</b>", kb([["🎲 Кости", "🏠 Главное меню"]]))


# ================== МАГАЗИН ЗА $ + TELEGRAM STARS ==================
@router.message(F.text == "💵 Магазин $")
async def usd_shop_menu(message: Message):
    u = db.get_user(message.from_user.id)
    text = (
        f"💵 <b>Магазин за доллары</b>\n"
        f"У тебя: <b>{u['usd']:,} $</b>\n\n"
        f"Доллары можно купить за <b>Telegram Stars ⭐</b> или потратить на бусты:"
    )
    rows = [[k] for k in USD_SHOP.keys()] + [["⭐ Купить $ за Stars"], ["🏠 Главное меню"]]
    await send_clean(message, text, kb(rows))


@router.message(F.text.in_(USD_SHOP.keys()))
async def usd_shop_buy(message: Message):
    item_key, cost = USD_SHOP[message.text]
    u = db.get_user(message.from_user.id)
    if u["usd"] < cost:
        await send_clean(message, f"❌ Нужно {cost} $, у тебя {u['usd']} $.", kb([["⭐ Купить $ за Stars"], ["🏠 Главное меню"]]))
        return

    if item_key == "energy":
        new_st = min(u["max_stamina"], u["stamina"] + 50)
        db.update_user(message.from_user.id, usd=u["usd"] - cost, stamina=new_st)
        msg = f"⚡ Стамина пополнена до <b>{new_st}/{u['max_stamina']}</b>!"
    elif item_key == "max_stamina":
        db.update_user(message.from_user.id, usd=u["usd"] - cost, max_stamina=u["max_stamina"] + 20, stamina=u["stamina"] + 20)
        msg = f"🔋 Макс. стамина увеличена до <b>{u['max_stamina'] + 20}</b>!"
    else:
        db.update_user(message.from_user.id, usd=u["usd"] - cost, rub=u["rub"] + 40000)
        msg = "💵 Обмен выполнен: <b>+40 000 ₽</b>!"

    await send_clean(message, f"✅ {msg}", kb([["💵 Магазин $", "🏠 Главное меню"]]))


@router.message(F.text == "⭐ Купить $ за Stars")
async def stars_menu(message: Message):
    rows = [[k] for k in STARS_PACKS.keys()] + [["💵 Магазин $", "🏠 Главное меню"]]
    await send_clean(message, "⭐ Выбери пакет долларов за Telegram Stars:", kb(rows))


@router.message(F.text.in_(STARS_PACKS.keys()))
async def stars_send_invoice(message: Message):
    stars, dollars = STARS_PACKS[message.text]
    await message.answer_invoice(
        title=f"Пакет {dollars} $",
        description=f"Мгновенное зачисление {dollars} $ на игровой баланс",
        payload=f"usd_{dollars}",
        provider_token="",
        currency="XTR",
        prices=[LabeledPrice(label=f"{dollars} $", amount=stars)],
    )


@router.pre_checkout_query()
async def on_pre_checkout(query: PreCheckoutQuery):
    await query.answer(ok=True)


@router.message(F.successful_payment)
async def on_payment(message: Message):
    payload = message.successful_payment.invoice_payload
    if payload.startswith("usd_"):
        dollars = int(payload.split("_")[1])
        db.add_balance(message.from_user.id, usd=dollars)
        await send_clean(message, f"🎉 Оплата прошла! Начислено <b>+{dollars} $</b>.", main_menu_kb(message.from_user.id))


# ================== ПРОФИЛЬ, НИК, БОНУС ==================
@router.message(F.text == "👤 Профиль")
async def profile_menu(message: Message):
    u = db.get_user(message.from_user.id)
    bank_bal = db.calc_bank_interest(message.from_user.id)
    inv = db.get_inventory(message.from_user.id)
    bizes = db.get_user_businesses(message.from_user.id)
    biz_cash = sum(b["accrued"] for b in bizes)

    text = (
        f"👤 <b>Профиль: {u['nickname']}</b>\n"
        f"🆔 ID: <code>{u['user_id']}</code>\n\n"
        f"💰 Рубли: <b>{u['rub']:,} ₽</b>\n"
        f"💵 Доллары: <b>{u['usd']:,} $</b>\n"
        f"🏦 Банк: <b>{bank_bal:,} ₽</b>\n"
        f"⚡ Стамина: <b>{u['stamina']}/{u['max_stamina']}</b>\n"
        f"🔥 Серия бонусов: <b>{u['daily_streak']} дн.</b>\n\n"
        f"🎒 Предметов в инвентаре: <b>{len(inv)}</b>\n"
        f"🏢 Бизнесов: <b>{len(bizes)}</b> (в кассе: <b>{biz_cash:,} ₽</b>)"
    )
    await send_clean(message, text, kb([["🎁 Бонус дня", "✏️ Сменить ник"], ["🎒 Инвентарь", "🏠 Главное меню"]]))


@router.message(F.text == "🎒 Инвентарь")
async def show_inventory(message: Message):
    inv = db.get_inventory(message.from_user.id)
    if not inv:
        txt = "🎒 Инвентарь пуст."
    else:
        txt = "🎒 <b>Твой инвентарь:</b>\n\n" + "\n".join(
            f"• ID <code>{i['id']}</code> | <b>{i['name']}</b> ({i['rarity']}) — {i['sell_price']:,} ₽" for i in inv[:20]
        )
    await send_clean(message, txt, kb([["🛒 Рынок", "👤 Профиль"], ["🏠 Главное меню"]]))


@router.message(F.text == "🎁 Бонус дня")
async def daily_bonus(message: Message):
    u = db.get_user(message.from_user.id)
    now = time.time()
    diff = now - u["last_daily_ts"]
    if diff < 86400:
        left_h = int((86400 - diff) // 3600)
        left_m = int(((86400 - diff) % 3600) // 60)
        await send_clean(message, f"⏳ Бонус уже забран. Следующий через <b>{left_h} ч {left_m} мин</b>.", kb([["👤 Профиль", "🏠 Главное меню"]]))
        return

    streak = u["daily_streak"] + 1 if diff <= 172800 else 1
    reward = 1000 + streak * 500
    db.update_user(message.from_user.id, rub=u["rub"] + reward, daily_streak=streak, last_daily_ts=now)
    await send_clean(
        message,
        f"🎁 <b>Ежедневный бонус!</b>\nСерия: <b>{streak} дн.</b>\nНачислено: <b>+{reward:,} ₽</b>!",
        kb([["👤 Профиль", "🏠 Главное меню"]]),
    )


@router.message(F.text == "✏️ Сменить ник")
async def nick_start(message: Message, state: FSMContext):
    u = db.get_user(message.from_user.id)
    diff = time.time() - u["last_nick_ts"]
    if u["last_nick_ts"] > 0 and diff < 15 * 86400:
        days_left = int((15 * 86400 - diff) // 86400) + 1
        await send_clean(message, f"⏳ Ник можно менять раз в 15 дней. Осталось: <b>{days_left} дн.</b>", kb([["👤 Профиль", "🏠 Главное меню"]]))
        return
    await state.set_state(BotStates.waiting_nick)
    await send_clean(message, "Введи новый ник (до 20 символов):", kb([["🏠 Главное меню"]]))


@router.message(BotStates.waiting_nick)
async def nick_finish(message: Message, state: FSMContext):
    nick = message.text.strip()[:20]
    if len(nick) < 2:
        await send_clean(message, "Ник слишком короткий.", kb([["🏠 Главное меню"]]))
        return
    db.update_user(message.from_user.id, nickname=nick, last_nick_ts=time.time())
    await state.clear()
    await send_clean(message, f"✅ Ник изменён на <b>{nick}</b>!", kb([["👤 Профиль", "🏠 Главное меню"]]))


# ================== ГАЙДЫ ==================
@router.message(F.text == "📖 Гайды")
async def guides_menu(message: Message):
    text = (
        "📖 <b>Гайд по механикам бота</b>\n\n"
        "💼 <b>Работы:</b> КД нет. Ограничение — стамина (восстанавливается +1 каждые 2 мин). Чем выше уровень, тем больше выплата, но ниже шанс успеха.\n\n"
        "⚒ <b>Крафт:</b> 2 000 ₽ за попытку. Выпадают предметы от Обычных (55%) до Мифических (2%). Продавай скупщику или выставляй игрокам на рынок.\n\n"
        "🏢 <b>Бизнесы:</b> Приносят доход каждый час автоматически. Лимитированные бизнесы покупаются за $ и ограничены по количеству на весь сервер.\n\n"
        "🏦 <b>Банк:</b> +3% в сутки на остаток. Комиссия на ввод 5%, на вывод 2%.\n\n"
        "🎲 <b>Кости:</b> Выпало 4–6 — получаешь x2, выпало 1–3 — проигрыш.\n\n"
        "⭐ <b>Магазин $:</b> Доллары покупаются за Telegram Stars и тратятся на бусты стамины и лимит-бизнесы."
    )
    await send_clean(message, text, kb([["🏠 Главное меню"]]))


# ================== АДМИН-ПАНЕЛЬ ==================
@router.message(Command("admin"))
@router.message(F.text == "🛠 Админка")
async def admin_menu(message: Message):
    if message.from_user.id != ADMIN_ID:
        return
    users, total_rub, total_usd = db.get_stats()
    text = (
        f"🛠 <b>Админ-панель</b>\n\n"
        f"👥 Игроков: <b>{users}</b>\n"
        f"💰 Всего рублей в экономике: <b>{total_rub:,} ₽</b>\n"
        f"💵 Всего долларов: <b>{total_usd:,} $</b>"
    )
    await send_clean(
        message,
        text,
        kb([["➕ 100 000 ₽", "➕ 100 $"], ["⚡ Фулл стамина", "🔄 Сброс таймеров"], ["🏠 Главное меню"]]),
    )


@router.message(F.text.in_({"➕ 100 000 ₽", "➕ 100 $", "⚡ Фулл стамина", "🔄 Сброс таймеров"}))
async def admin_actions(message: Message):
    if message.from_user.id != ADMIN_ID:
        return
    u = db.get_user(message.from_user.id)
    if message.text == "➕ 100 000 ₽":
        db.add_balance(message.from_user.id, rub=100000)
        msg = "Выдано +100 000 ₽"
    elif message.text == "➕ 100 $":
        db.add_balance(message.from_user.id, usd=100)
        msg = "Выдано +100 $"
    elif message.text == "⚡ Фулл стамина":
        db.update_user(message.from_user.id, stamina=u["max_stamina"])
        msg = "Стамина восстановлена на максимум"
    else:
        db.update_user(message.from_user.id, last_daily_ts=0, last_nick_ts=0)
        msg = "Таймеры бонуса и смены ника сброшены"
    await send_clean(message, f"✅ {msg}", kb([["🛠 Админка", "🏠 Главное меню"]]))


# ================== ВЕБ-СЕРВЕР (ДЛЯ ХОСТИНГА ПОТОМ) + ЗАПУСК ==================
async def start_health_server():
    app = web.Application()
    app.router.add_get("/", lambda r: web.Response(text="OK"))
    app.router.add_get("/health", lambda r: web.Response(text="OK"))
    runner = web.AppRunner(app)
    await runner.setup()
    port = int(os.getenv("PORT", "10000"))
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()


async def main():
    if BOT_TOKEN == "ВСТАВЬ_СЮДА_СВОЙ_ТОКЕН":
        raise RuntimeError("Вставь токен бота в BOT_TOKEN!")

    db.init_db()
    await start_health_server()

    bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = Dispatcher(storage=MemoryStorage())
    dp.include_router(router)

    print("Бот запущен!")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
