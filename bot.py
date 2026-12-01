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
BOT_TOKEN = os.getenv("9178367096:AAGj8gg1FK6V8ImDEg-I8rNv_im89PyteQo"   ВСТАВЬ_СЮДА_СВОЙ_ТОКЕН")
ADMIN_ID = int(os.getenv("8850597544"))  # <-- Впиши свой Telegram ID

# ================== ИГРОВЫЕ ДАННЫЕ ==================
JOBS = {
    "Начальные": {
        "⛏ Шахта": {
            "min": 180,
            "max": 350,
            "stamina": 6,
            "chance": 95,
            "ore_chance": 80,
            "ore_min": 1,
            "ore_max": 3,
            "desc": "Начальная работа: добываешь руду для крафта и получаешь оплату.",
        },
        "🧹 Уборщик": {
            "min": 150,
            "max": 300,
            "stamina": 5,
            "chance": 95,
            "ore_chance": 45,
            "ore_min": 1,
            "ore_max": 2,
            "desc": "Начальная подработка: можно найти немного руды и заработать.",
        },
        "📦 Курьер": {
            "min": 350,
            "max": 600,
            "stamina": 10,
            "chance": 90,
            "ore_chance": 50,
            "ore_min": 1,
            "ore_max": 2,
            "desc": "Начальная работа: доставка по городу с шансом подобрать руду.",
        },
    },
    "Средние": {
        "🔧 Автомеханик": {
            "min": 800,
            "max": 1400,
            "stamina": 15,
            "chance": 85,
            "ore_chance": 0,
            "ore_min": 0,
            "ore_max": 0,
            "desc": "Ремонт тачек в гараже, стабильный кэш.",
        },
        "💻 Фрилансер": {
            "min": 1300,
            "max": 2200,
            "stamina": 20,
            "chance": 80,
            "ore_chance": 0,
            "ore_min": 0,
            "ore_max": 0,
            "desc": "Делаешь заказы на удалёнке.",
        },
    },
    "Профи": {
        "📈 Трейдер": {
            "min": 2500,
            "max": 5000,
            "stamina": 30,
            "chance": 70,
            "ore_chance": 0,
            "ore_min": 0,
            "ore_max": 0,
            "desc": "Высокий доход, но можно прогореть.",
        },
        "🕵️ Хакер": {
            "min": 4500,
            "max": 8500,
            "stamina": 40,
            "chance": 60,
            "ore_chance": 0,
            "ore_min": 0,
            "ore_max": 0,
            "desc": "Максимальный куш для рисковых.",
        },
    },
}

BUSINESSES = {
    "☕ Кофейня": {"key": "coffee", "price": 15000, "hourly": 900, "currency": "rub", "limit": None},
    "🚗 Автомойка": {"key": "carwash", "price": 50000, "hourly": 3200, "currency": "rub", "limit": None},
    "🏨 Отель": {"key": "hotel", "price": 180000, "hourly": 12000, "currency": "rub", "limit": None},
    "🎰 Лимитированное казино": {"key": "lim_casino", "price": 100, "hourly": 25000, "currency": "usd", "limit": 1},
    "🏦 Лимитированный банк": {"key": "lim_bank", "price": 120, "hourly": 20000, "currency": "usd", "limit": 1},
    "🛒 Лимитированный маркет": {"key": "lim_market", "price": 90, "hourly": 18000, "currency": "usd", "limit": 1},
}

CRAFT_ORE_COST = 3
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
    waiting_dice_create_bet = State()
    waiting_dice_join_id = State()
    waiting_bj_bet = State()
    waiting_npc_sell_id = State()
    waiting_market_sell = State()
    waiting_market_buy_id = State()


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
        ["🃏 Блэкджек", "💵 Магазин $", "👤 Профиль"],
        ["📖 Гайды"],
    ]
    if user_id == ADMIN_ID:
        rows.append(["🛠 Админка"])
    return kb(rows)


def draw_card() -> tuple[str, int]:
    ranks = [
        ("2", 2), ("3", 3), ("4", 4), ("5", 5), ("6", 6),
        ("7", 7), ("8", 8), ("9", 9), ("10", 10),
        ("J", 10), ("Q", 10), ("K", 10), ("A", 11),
    ]
    suits = ["♠", "♥", "♦", "♣"]
    r, v = random.choice(ranks)
    s = random.choice(suits)
    return f"{r}{s}", v


def calc_bj_score(cards: list[tuple[str, int]]) -> int:
    total = sum(v for _, v in cards)
    aces = sum(1 for c, _ in cards if c.startswith("A"))
    while total > 21 and aces > 0:
        total -= 10
        aces -= 1
    return total


def fmt_cards(cards: list[tuple[str, int]]) -> str:
    return " ".join(f"[{c}]" for c, _ in cards)


# ================== СТАРТ И ГЛАВНОЕ МЕНЮ ==================
@router.message(CommandStart())
@router.message(F.text == "🏠 Главное меню")
async def cmd_start(message: Message, state: FSMContext):
    await state.clear()
    u = db.get_user(message.from_user.id, message.from_user.first_name or "Игрок")
    ore = db.get_resource(message.from_user.id, "ore")
    text = (
        f"👋 Привет, <b>{u['nickname']}</b>!\n\n"
        f"💰 Баланс: <b>{u['rub']:,} ₽</b> | <b>{u['usd']:,} $</b>\n"
        f"⚡ Стамина: <b>{u['stamina']}/{u['max_stamina']}</b> | 🪨 Руда: <b>{ore}</b>"
    )
    await message.answer(text, reply_markup=main_menu_kb(message.from_user.id))


# ================== РАБОТЫ (БЕЗ КД, КАРТОЧКИ) ==================
@router.message(F.text == "💼 Работы")
@router.message(F.text == "⬅️ К категориям работ")
async def works_categories(message: Message, state: FSMContext):
    await state.clear()
    u = db.get_user(message.from_user.id)
    ore = db.get_resource(message.from_user.id, "ore")
    text = (
        f"💼 <b>Биржа труда</b> (без КД!)\n"
        f"⚡ Стамина: <b>{u['stamina']}/{u['max_stamina']}</b> | 🪨 Руда: <b>{ore}</b>\n\n"
        f"Выбери уровень работ:"
    )
    await message.answer(text, reply_markup=kb([["🟢 Начальные", "🟡 Средние", "🔴 Профи"], ["🏠 Главное меню"]]))


@router.message(F.text.in_({"🟢 Начальные", "🟡 Средние", "🔴 Профи"}))
async def works_list(message: Message, state: FSMContext):
    cat = message.text.split(" ", 1)[1]
    await state.update_data(job_cat=cat)
    job_names = list(JOBS[cat].keys())
    rows = [[name] for name in job_names] + [["⬅️ К категориям работ", "🏠 Главное меню"]]
    await message.answer(f"💼 <b>Работы — {cat}</b>\nВыбери работу, чтобы открыть карточку:", reply_markup=kb(rows))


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
    ore_line = (
        f"🪨 Руда: шанс <b>{info['ore_chance']}%</b> (+{info['ore_min']}–{info['ore_max']} шт.)\n"
        if info["ore_chance"] > 0
        else ""
    )
    text = (
        f"📋 <b>Карточка работы: {message.text}</b>\n"
        f"<i>{info['desc']}</i>\n\n"
        f"💵 Выплата: <b>{info['min']:,} – {info['max']:,} ₽</b>\n"
        f"{ore_line}"
        f"⚡ Расход стамины: <b>{info['stamina']}</b> (у тебя {u['stamina']})\n"
        f"🎯 Шанс успеха: <b>{info['chance']}%</b>\n"
        f"⏱ Кулдаун: <b>Нет</b>"
    )
    await message.answer(text, reply_markup=kb([["✅ Работать"], ["⬅️ К категориям работ", "🏠 Главное меню"]]))


@router.message(F.text == "✅ Работать")
async def do_work(message: Message, state: FSMContext):
    data = await state.get_data()
    job_name = data.get("selected_job")
    _, info = find_job(job_name or "")
    if not info:
        await message.answer("Сначала выбери работу.", reply_markup=main_menu_kb(message.from_user.id))
        return

    if not db.spend_stamina(message.from_user.id, info["stamina"]):
        u = db.get_user(message.from_user.id)
        await message.answer(
            f"⚡ Не хватает стамины! Нужно <b>{info['stamina']}</b>, у тебя <b>{u['stamina']}</b>.\n"
            f"Восстанавливается +1 каждые 2 мин или купи энергетик в 💵 Магазине $.",
            reply_markup=kb([["✅ Работать"], ["⬅️ К категориям работ", "🏠 Главное меню"]]),
        )
        return

    lines = []
    if random.randint(1, 100) <= info["chance"]:
        pay = random.randint(info["min"], info["max"])
        db.add_balance(message.from_user.id, rub=pay)
        lines.append(f"✅ Оплата: <b>+{pay:,} ₽</b>")
    else:
        lines.append("❌ Основную оплату получить не удалось.")

    if info["ore_chance"] > 0 and random.randint(1, 100) <= info["ore_chance"]:
        ore_got = random.randint(info["ore_min"], info["ore_max"])
        db.add_resource(message.from_user.id, "ore", ore_got)
        lines.append(f"🪨 Добыто руды: <b>+{ore_got} шт.</b>")

    u = db.get_user(message.from_user.id)
    ore_total = db.get_resource(message.from_user.id, "ore")
    text = (
        f"🛠 <b>{job_name}</b>\n"
        + "\n".join(lines)
        + f"\n\n💰 Баланс: <b>{u['rub']:,} ₽</b> | 🪨 Руда: <b>{ore_total}</b> | ⚡ Стамина: <b>{u['stamina']}/{u['max_stamina']}</b>"
    )
    await message.answer(text, reply_markup=kb([["✅ Работать"], ["⬅️ К категориям работ", "🏠 Главное меню"]]))


# ================== КРАФТ ЗА РУДУ ==================
@router.message(F.text == "⚒ Крафт")
async def craft_menu(message: Message):
    ore = db.get_resource(message.from_user.id, "ore")
    chances = "\n".join(f"• {rarity}: <b>{ch}%</b>" for rarity, ch, _ in CRAFT_POOL)
    text = (
        f"⚒ <b>Крафт за руду</b>\n"
        f"Стоимость попытки: <b>{CRAFT_ORE_COST} 🪨 руды</b> (у тебя <b>{ore}</b>)\n"
        f"Руда добывается на начальных работах.\n\n"
        f"<b>Шансы выпадения:</b>\n{chances}"
    )
    await message.answer(text, reply_markup=kb([["🔨 Скрафтить за 3 руды"], ["🏠 Главное меню"]]))


@router.message(F.text == "🔨 Скрафтить за 3 руды")
async def do_craft(message: Message):
    ore = db.get_resource(message.from_user.id, "ore")
    if ore < CRAFT_ORE_COST:
        await message.answer(
            f"❌ Не хватает руды! Нужно <b>{CRAFT_ORE_COST}</b>, у тебя <b>{ore}</b>.",
            reply_markup=kb([["💼 Работы", "🏠 Главное меню"]]),
        )
        return

    db.add_resource(message.from_user.id, "ore", -CRAFT_ORE_COST)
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
    ore_left = db.get_resource(message.from_user.id, "ore")
    text = (
        f"🎉 Скрафчено: <b>{item_name}</b> ({chosen_rarity})\n"
        f"💵 Цена у скупщика: <b>{sell_price:,} ₽</b>\n"
        f"🪨 Осталось руды: <b>{ore_left}</b>"
    )
    await message.answer(text, reply_markup=kb([["🔨 Скрафтить за 3 руды"], ["🛒 Рынок", "🏠 Главное меню"]]))


# ================== БИЗНЕСЫ ==================
@router.message(F.text == "🏢 Бизнесы")
async def biz_menu(message: Message):
    bizes = db.get_user_businesses(message.from_user.id)
    total_accrued = sum(b["accrued"] for b in bizes)
    lines = []
    for title, b in BUSINESSES.items():
        cur = "₽" if b["currency"] == "rub" else "$"
        lim = f" [лимит {db.count_business_owners(b['key'])}/{b['limit']}]" if b["limit"] else ""
        lines.append(f"• <b>{title}</b>{lim} — {b['price']:,} {cur} | +{b['hourly']:,} ₽/ч")

    text = (
        f"🏢 <b>Бизнесы</b>\n"
        f"Твоих бизнесов: <b>{len(bizes)}</b> | В кассе: <b>{total_accrued:,} ₽</b>\n\n"
        + "\n".join(lines)
    )
    rows = [["💰 Снять кассу"]] + [[t] for t in BUSINESSES.keys()] + [["🏠 Главное меню"]]
    await message.answer(text, reply_markup=kb(rows))


@router.message(F.text == "💰 Снять кассу")
async def biz_collect(message: Message):
    collected = db.collect_businesses(message.from_user.id)
    msg = f"✅ Снято с кассы бизнесов: <b>+{collected:,} ₽</b>!" if collected > 0 else "Касса пока пуста."
    await message.answer(msg, reply_markup=kb([["🏢 Бизнесы", "🏠 Главное меню"]]))


@router.message(F.text.in_(BUSINESSES.keys()))
async def biz_buy(message: Message):
    b = BUSINESSES[message.text]
    ok, msg = db.buy_business(
        message.from_user.id, b["key"], message.text, b["price"], b["hourly"], b["currency"], b["limit"]
    )
    await message.answer(("✅ " if ok else "❌ ") + msg, reply_markup=kb([["🏢 Бизнесы", "🏠 Главное меню"]]))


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
    await message.answer(text, reply_markup=kb([["📥 Положить в банк", "📤 Снять с банка"], ["🏠 Главное меню"]]))


@router.message(F.text == "📥 Положить в банк")
async def bank_dep_start(message: Message, state: FSMContext):
    await state.set_state(BotStates.waiting_bank_dep)
    await message.answer("Введи сумму в рублях для пополнения (комиссия 5%):", reply_markup=kb([["🏠 Главное меню"]]))


@router.message(BotStates.waiting_bank_dep)
async def bank_dep_finish(message: Message, state: FSMContext):
    if not message.text.isdigit():
        await message.answer("Введи число.")
        return
    amount = int(message.text)
    u = db.get_user(message.from_user.id)
    if amount < 100 or amount > u["rub"]:
        await state.clear()
        await message.answer("Неверная сумма или не хватает рублей.", reply_markup=kb([["🏦 Банк", "🏠 Главное меню"]]))
        return
    fee = int(amount * 0.05)
    net = amount - fee
    db.calc_bank_interest(message.from_user.id)
    u = db.get_user(message.from_user.id)
    db.update_user(message.from_user.id, rub=u["rub"] - amount, bank=u["bank"] + net)
    db.credit_limited_business("lim_bank", fee)
    await state.clear()
    await message.answer(f"✅ Зачислено на вклад: <b>{net:,} ₽</b> (комиссия {fee:,} ₽).", reply_markup=kb([["🏦 Банк", "🏠 Главное меню"]]))


@router.message(F.text == "📤 Снять с банка")
async def bank_wd_start(message: Message, state: FSMContext):
    await state.set_state(BotStates.waiting_bank_wd)
    await message.answer("Введи сумму для снятия (комиссия 2%):", reply_markup=kb([["🏠 Главное меню"]]))


@router.message(BotStates.waiting_bank_wd)
async def bank_wd_finish(message: Message, state: FSMContext):
    if not message.text.isdigit():
        await message.answer("Введи число.")
        return
    amount = int(message.text)
    bank_bal = db.calc_bank_interest(message.from_user.id)
    if amount < 100 or amount > bank_bal:
        await state.clear()
        await message.answer("Неверная сумма или недостаточно средств в банке.", reply_markup=kb([["🏦 Банк", "🏠 Главное меню"]]))
        return
    fee = int(amount * 0.02)
    net = amount - fee
    u = db.get_user(message.from_user.id)
    db.update_user(message.from_user.id, rub=u["rub"] + net, bank=bank_bal - amount)
    db.credit_limited_business("lim_bank", fee)
    await state.clear()
    await message.answer(f"✅ Выдано на руки: <b>{net:,} ₽</b> (комиссия {fee:,} ₽).", reply_markup=kb([["🏦 Банк", "🏠 Главное меню"]]))


# ================== РЫНОК ==================
@router.message(F.text == "🛒 Рынок")
async def market_menu(message: Message, state: FSMContext):
    await state.clear()
    lots = db.get_market_listings(10)
    lots_txt = (
        "\n".join(f"• Лот <code>#{l['id']}</code>: <b>{l['item_name']}</b> ({l['rarity']}) — <b>{l['price']:,} ₽</b>" for l in lots)
        if lots
        else "Пока активных лотов нет."
    )
    await message.answer(
        f"🛒 <b>Рынок предметов</b> (комиссия продажи 5%)\n\n{lots_txt}",
        reply_markup=kb([["💰 Продать скупщику", "📤 Выставить на рынок"], ["🛍 Купить лот"], ["🏠 Главное меню"]]),
    )


@router.message(F.text == "💰 Продать скупщику")
async def npc_sell_start(message: Message, state: FSMContext):
    inv = db.get_inventory(message.from_user.id)
    if not inv:
        await message.answer("Инвентарь пуст.", reply_markup=kb([["🛒 Рынок", "🏠 Главное меню"]]))
        return
    items_txt = "\n".join(f"• ID <code>{i['id']}</code>: <b>{i['name']}</b> ({i['rarity']}) — {i['sell_price']:,} ₽" for i in inv[:15])
    await state.set_state(BotStates.waiting_npc_sell_id)
    await message.answer(f"Введи <b>ID предмета</b> для продажи:\n\n{items_txt}", reply_markup=kb([["🏠 Главное меню"]]))


@router.message(BotStates.waiting_npc_sell_id)
async def npc_sell_finish(message: Message, state: FSMContext):
    if not message.text.isdigit():
        await message.answer("Нужен числовой ID.")
        return
    ok, price, name = db.sell_item_npc(message.from_user.id, int(message.text))
    await state.clear()
    msg = f"✅ Продано <b>{name}</b> за <b>+{price:,} ₽</b>!" if ok else "❌ Предмет не найден."
    await message.answer(msg, reply_markup=kb([["🛒 Рынок", "🏠 Главное меню"]]))


@router.message(F.text == "📤 Выставить на рынок")
async def market_sell_start(message: Message, state: FSMContext):
    inv = db.get_inventory(message.from_user.id)
    if not inv:
        await message.answer("Инвентарь пуст.", reply_markup=kb([["🛒 Рынок", "🏠 Главное меню"]]))
        return
    items_txt = "\n".join(f"• ID <code>{i['id']}</code>: <b>{i['name']}</b> ({i['rarity']})" for i in inv[:15])
    await state.set_state(BotStates.waiting_market_sell)
    await message.answer(f"Отправь <code>ID ЦЕНА</code> (например <code>3 5000</code>):\n\n{items_txt}", reply_markup=kb([["🏠 Главное меню"]]))


@router.message(BotStates.waiting_market_sell)
async def market_sell_finish(message: Message, state: FSMContext):
    parts = message.text.split()
    if len(parts) != 2 or not parts[0].isdigit() or not parts[1].isdigit():
        await message.answer("Формат: <code>ID ЦЕНА</code>.")
        return
    ok, msg = db.list_item_market(message.from_user.id, int(parts[0]), int(parts[1]))
    await state.clear()
    await message.answer(("✅ " if ok else "❌ ") + msg, reply_markup=kb([["🛒 Рынок", "🏠 Главное меню"]]))


@router.message(F.text == "🛍 Купить лот")
async def market_buy_start(message: Message, state: FSMContext):
    await state.set_state(BotStates.waiting_market_buy_id)
    await message.answer("Введи номер лота:", reply_markup=kb([["🏠 Главное меню"]]))


@router.message(BotStates.waiting_market_buy_id)
async def market_buy_finish(message: Message, state: FSMContext):
    if not message.text.isdigit():
        await message.answer("Введи номер лота числом.")
        return
    ok, msg = db.buy_market_listing(message.from_user.id, int(message.text))
    await state.clear()
    await message.answer(("✅ " if ok else "❌ ") + msg, reply_markup=kb([["🛒 Рынок", "🏠 Главное меню"]]))


# ================== КОСТИ (ИГРОК ПРОТИВ ИГРОКА) ==================
@router.message(F.text == "🎲 Кости")
async def dice_rooms_menu(message: Message, state: FSMContext):
    await state.clear()
    rooms = db.get_dice_rooms(10)
    rooms_txt = (
        "\n".join(f"• Комната <code>#{r['id']}</code> — <b>{r['creator_name']}</b> | ставка <b>{r['bet']:,} ₽</b>" for r in rooms)
        if rooms
        else "Открытых комнат пока нет."
    )
    await message.answer(
        f"🎲 <b>Кости (PvP с реальными игроками)</b>\n"
        f"Создай комнату или зайди в чужую — победитель забирает весь банк.\n\n{rooms_txt}",
        reply_markup=kb([["➕ Создать комнату", "🎯 Войти в комнату"], ["🏠 Главное меню"]]),
    )


@router.message(F.text == "➕ Создать комнату")
async def dice_create_start(message: Message, state: FSMContext):
    u = db.get_user(message.from_user.id)
    await state.set_state(BotStates.waiting_dice_create_bet)
    await message.answer(f"Введи ставку для комнаты (баланс: <b>{u['rub']:,} ₽</b>):", reply_markup=kb([["🏠 Главное меню"]]))


@router.message(BotStates.waiting_dice_create_bet)
async def dice_create_finish(message: Message, state: FSMContext):
    if not message.text.isdigit():
        await message.answer("Введи ставку числом.")
        return
    bet = int(message.text)
    u = db.get_user(message.from_user.id, message.from_user.first_name or "Игрок")
    if bet < 100 or bet > u["rub"]:
        await state.clear()
        await message.answer("Ставка от 100 ₽ и не больше баланса.", reply_markup=kb([["🎲 Кости", "🏠 Главное меню"]]))
        return
    db.add_balance(message.from_user.id, rub=-bet)
    room_id = db.create_dice_room(message.from_user.id, u["nickname"], bet)
    await state.clear()
    await message.answer(
        f"✅ Комната <code>#{room_id}</code> создана! Ставка: <b>{bet:,} ₽</b>. Ждём второго игрока.",
        reply_markup=kb([["🎲 Кости", "🏠 Главное меню"]]),
    )


@router.message(F.text == "🎯 Войти в комнату")
async def dice_join_start(message: Message, state: FSMContext):
    await state.set_state(BotStates.waiting_dice_join_id)
    await message.answer("Введи ID комнаты:", reply_markup=kb([["🏠 Главное меню"]]))


@router.message(BotStates.waiting_dice_join_id)
async def dice_join_finish(message: Message, state: FSMContext):
    if not message.text.isdigit():
        await message.answer("Введи числовой ID комнаты.")
        return
    room_id = int(message.text)
    joiner = db.get_user(message.from_user.id, message.from_user.first_name or "Игрок")

    with db.get_conn() as conn:
        room = conn.execute("SELECT * FROM dice_rooms WHERE id = ?", (room_id,)).fetchone()
    if not room:
        await state.clear()
        await message.answer("Комната не найдена или уже сыграна.", reply_markup=kb([["🎲 Кости", "🏠 Главное меню"]]))
        return
    if room["creator_id"] == message.from_user.id:
        await state.clear()
        await message.answer("Нельзя сыграть против самого себя.", reply_markup=kb([["🎲 Кости", "🏠 Главное меню"]]))
        return
    if joiner["rub"] < room["bet"]:
        await state.clear()
        await message.answer(f"Нужно <b>{room['bet']:,} ₽</b> для входа.", reply_markup=kb([["🎲 Кости", "🏠 Главное меню"]]))
        return

    db.pop_dice_room(room_id)
    db.add_balance(message.from_user.id, rub=-room["bet"])
    await state.clear()

    d1_msg = await message.answer_dice(emoji="🎲")
    d2_msg = await message.answer_dice(emoji="🎲")
    r1 = d1_msg.dice.value
    r2 = d2_msg.dice.value
    await asyncio.sleep(2.5)

    pot = room["bet"] * 2
    if r1 > r2:
        db.add_balance(message.from_user.id, rub=pot)
        res = f"🏆 Ты победил (<b>{r1}</b> против <b>{r2}</b>) и забрал <b>{pot:,} ₽</b>!"
        try:
            await message.bot.send_message(room["creator_id"], f"🎲 В комнате #{room_id} ты выбросил {r2}, соперник — {r1}. Банк {pot:,} ₽ ушёл сопернику.")
        except Exception:
            pass
    elif r2 > r1:
        db.add_balance(room["creator_id"], rub=pot)
        res = f"💀 Победил <b>{room['creator_name']}</b> (<b>{r2}</b> против <b>{r1}</b>). Банк {pot:,} ₽ его."
        try:
            await message.bot.send_message(room["creator_id"], f"🏆 В комнате #{room_id} ты победил ({r2} vs {r1}) и забрал <b>{pot:,} ₽</b>!")
        except Exception:
            pass
    else:
        db.add_balance(message.from_user.id, rub=room["bet"])
        db.add_balance(room["creator_id"], rub=room["bet"])
        res = f"🤝 Ничья (<b>{r1}:{r1}</b>)! Ставки возвращены обоим."

    await message.answer(res, reply_markup=kb([["🎲 Кости", "🏠 Главное меню"]]))


# ================== БЛЭКДЖЕК (ИГРА С БОТОМ) ==================
@router.message(F.text == "🃏 Блэкджек")
async def bj_start(message: Message, state: FSMContext):
    await state.clear()
    u = db.get_user(message.from_user.id)
    await state.set_state(BotStates.waiting_bj_bet)
    await message.answer(
        f"🃏 <b>Блэкджек против дилера</b>\n"
        f"Набери ближе к 21, не перебрав. Баланс: <b>{u['rub']:,} ₽</b>.\n\nВведи ставку:",
        reply_markup=kb([["🏠 Главное меню"]]),
    )


@router.message(BotStates.waiting_bj_bet)
async def bj_deal(message: Message, state: FSMContext):
    if not message.text.isdigit():
        await message.answer("Введи ставку числом.")
        return
    bet = int(message.text)
    u = db.get_user(message.from_user.id)
    if bet < 100 or bet > u["rub"]:
        await state.clear()
        await message.answer("Ставка от 100 ₽ и не больше баланса.", reply_markup=kb([["🃏 Блэкджек", "🏠 Главное меню"]]))
        return

    db.add_balance(message.from_user.id, rub=-bet)
    player = [draw_card(), draw_card()]
    dealer = [draw_card(), draw_card()]
    p_score = calc_bj_score(player)

    if p_score == 21:
        win = int(bet * 2.5)
        db.add_balance(message.from_user.id, rub=win)
        await state.clear()
        await message.answer(
            f"🃏 <b>БЛЭКДЖЕК!</b>\nТвои карты: {fmt_cards(player)} = <b>21</b>\nВыигрыш: <b>+{win:,} ₽</b>!",
            reply_markup=kb([["🃏 Блэкджек", "🏠 Главное меню"]]),
        )
        return

    await state.update_data(bj_bet=bet, bj_player=player, bj_dealer=dealer)
    await message.answer(
        f"🃏 <b>Раунд начат</b> | Ставка: <b>{bet:,} ₽</b>\n"
        f"Дилер: {fmt_cards([dealer[0]])} [?]\n"
        f"Твои карты: {fmt_cards(player)} = <b>{p_score}</b>",
        reply_markup=kb([["➕ Взять карту", "✋ Хватит"], ["🏠 Главное меню"]]),
    )


@router.message(F.text == "➕ Взять карту")
async def bj_hit(message: Message, state: FSMContext):
    data = await state.get_data()
    if "bj_player" not in data:
        await message.answer("Нет активной партии.", reply_markup=main_menu_kb(message.from_user.id))
        return

    player = data["bj_player"]
    dealer = data["bj_dealer"]
    bet = data["bj_bet"]
    player.append(draw_card())
    p_score = calc_bj_score(player)

    if p_score > 21:
        db.credit_limited_business("lim_casino", bet)
        await state.clear()
        await message.answer(
            f"💥 Перебор! Карты: {fmt_cards(player)} = <b>{p_score}</b>.\nПроиграно <b>{bet:,} ₽</b>.",
            reply_markup=kb([["🃏 Блэкджек", "🏠 Главное меню"]]),
        )
        return

    await state.update_data(bj_player=player)
    await message.answer(
        f"🃏 Твои карты: {fmt_cards(player)} = <b>{p_score}</b>\nДилер: {fmt_cards([dealer[0]])} [?]",
        reply_markup=kb([["➕ Взять карту", "✋ Хватит"], ["🏠 Главное меню"]]),
    )


@router.message(F.text == "✋ Хватит")
async def bj_stand(message: Message, state: FSMContext):
    data = await state.get_data()
    if "bj_player" not in data:
        await message.answer("Нет активной партии.", reply_markup=main_menu_kb(message.from_user.id))
        return

    player = data["bj_player"]
    dealer = data["bj_dealer"]
    bet = data["bj_bet"]
    await state.clear()

    while calc_bj_score(dealer) < 17:
        dealer.append(draw_card())

    p_score = calc_bj_score(player)
    d_score = calc_bj_score(dealer)

    if d_score > 21 or p_score > d_score:
        win = bet * 2
        db.add_balance(message.from_user.id, rub=win)
        res = f"🏆 Победа! Ты: <b>{p_score}</b>, дилер: <b>{d_score}</b>. Выигрыш: <b>+{win:,} ₽</b>!"
    elif p_score == d_score:
        db.add_balance(message.from_user.id, rub=bet)
        res = f"🤝 Ничья ({p_score}:{d_score}). Ставка <b>{bet:,} ₽</b> возвращена."
    else:
        db.credit_limited_business("lim_casino", bet)
        res = f"💀 Дилер выиграл ({d_score} против {p_score}). Проиграно <b>{bet:,} ₽</b>."

    await message.answer(
        f"Дилер: {fmt_cards(dealer)} = <b>{d_score}</b>\nТвои карты: {fmt_cards(player)} = <b>{p_score}</b>\n\n{res}",
        reply_markup=kb([["🃏 Блэкджек", "🏠 Главное меню"]]),
    )


# ================== МАГАЗИН ЗА $ + TELEGRAM STARS ==================
@router.message(F.text == "💵 Магазин $")
async def usd_shop_menu(message: Message):
    u = db.get_user(message.from_user.id)
    rows = [[k] for k in USD_SHOP.keys()] + [["⭐ Купить $ за Stars"], ["🏠 Главное меню"]]
    await message.answer(
        f"💵 <b>Магазин за доллары</b>\nУ тебя: <b>{u['usd']:,} $</b>",
        reply_markup=kb(rows),
    )


@router.message(F.text.in_(USD_SHOP.keys()))
async def usd_shop_buy(message: Message):
    item_key, cost = USD_SHOP[message.text]
    u = db.get_user(message.from_user.id)
    if u["usd"] < cost:
        await message.answer(f"❌ Нужно {cost} $, у тебя {u['usd']} $.", reply_markup=kb([["⭐ Купить $ за Stars"], ["🏠 Главное меню"]]))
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

    await message.answer(f"✅ {msg}", reply_markup=kb([["💵 Магазин $", "🏠 Главное меню"]]))


@router.message(F.text == "⭐ Купить $ за Stars")
async def stars_menu(message: Message):
    rows = [[k] for k in STARS_PACKS.keys()] + [["💵 Магазин $", "🏠 Главное меню"]]
    await message.answer("⭐ Выбери пакет долларов за Telegram Stars:", reply_markup=kb(rows))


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
        await message.answer(f"🎉 Оплата прошла! Начислено <b>+{dollars} $</b>.", reply_markup=main_menu_kb(message.from_user.id))


# ================== ПРОФИЛЬ, НИК, БОНУС ==================
@router.message(F.text == "👤 Профиль")
async def profile_menu(message: Message):
    u = db.get_user(message.from_user.id)
    bank_bal = db.calc_bank_interest(message.from_user.id)
    ore = db.get_resource(message.from_user.id, "ore")
    inv = db.get_inventory(message.from_user.id)
    bizes = db.get_user_businesses(message.from_user.id)
    biz_cash = sum(b["accrued"] for b in bizes)

    text = (
        f"👤 <b>Профиль: {u['nickname']}</b>\n"
        f"🆔 ID: <code>{u['user_id']}</code>\n\n"
        f"💰 Рубли: <b>{u['rub']:,} ₽</b>\n"
        f"💵 Доллары: <b>{u['usd']:,} $</b>\n"
        f"🏦 Банк: <b>{bank_bal:,} ₽</b>\n"
        f"🪨 Руда: <b>{ore}</b>\n"
        f"⚡ Стамина: <b>{u['stamina']}/{u['max_stamina']}</b>\n"
        f"🔥 Серия бонусов: <b>{u['daily_streak']} дн.</b>\n\n"
        f"🎒 Предметов: <b>{len(inv)}</b>\n"
        f"🏢 Бизнесов: <b>{len(bizes)}</b> (в кассе: <b>{biz_cash:,} ₽</b>)"
    )
    await message.answer(text, reply_markup=kb([["🎁 Бонус дня", "✏️ Сменить ник"], ["🎒 Инвентарь", "🏠 Главное меню"]]))


@router.message(F.text == "🎒 Инвентарь")
async def show_inventory(message: Message):
    inv = db.get_inventory(message.from_user.id)
    if not inv:
        txt = "🎒 Инвентарь пуст."
    else:
        txt = "🎒 <b>Твой инвентарь:</b>\n\n" + "\n".join(
            f"• ID <code>{i['id']}</code> | <b>{i['name']}</b> ({i['rarity']}) — {i['sell_price']:,} ₽" for i in inv[:20]
        )
    await message.answer(txt, reply_markup=kb([["🛒 Рынок", "👤 Профиль"], ["🏠 Главное меню"]]))


@router.message(F.text == "🎁 Бонус дня")
async def daily_bonus(message: Message):
    u = db.get_user(message.from_user.id)
    now = time.time()
    diff = now - u["last_daily_ts"]
    if diff < 86400:
        left_h = int((86400 - diff) // 3600)
        left_m = int(((86400 - diff) % 3600) // 60)
        await message.answer(f"⏳ Бонус уже забран. Следующий через <b>{left_h} ч {left_m} мин</b>.", reply_markup=kb([["👤 Профиль", "🏠 Главное меню"]]))
        return

    streak = u["daily_streak"] + 1 if diff <= 172800 else 1
    reward = 1000 + streak * 500
    db.update_user(message.from_user.id, rub=u["rub"] + reward, daily_streak=streak, last_daily_ts=now)
    await message.answer(
        f"🎁 <b>Ежедневный бонус!</b>\nСерия: <b>{streak} дн.</b>\nНачислено: <b>+{reward:,} ₽</b>!",
        reply_markup=kb([["👤 Профиль", "🏠 Главное меню"]]),
    )


@router.message(F.text == "✏️ Сменить ник")
async def nick_start(message: Message, state: FSMContext):
    u = db.get_user(message.from_user.id)
    diff = time.time() - u["last_nick_ts"]
    if u["last_nick_ts"] > 0 and diff < 15 * 86400:
        days_left = int((15 * 86400 - diff) // 86400) + 1
        await message.answer(f"⏳ Ник можно менять раз в 15 дней. Осталось: <b>{days_left} дн.</b>", reply_markup=kb([["👤 Профиль", "🏠 Главное меню"]]))
        return
    await state.set_state(BotStates.waiting_nick)
    await message.answer("Введи новый ник (до 20 символов):", reply_markup=kb([["🏠 Главное меню"]]))


@router.message(BotStates.waiting_nick)
async def nick_finish(message: Message, state: FSMContext):
    nick = message.text.strip()[:20]
    if len(nick) < 2:
        await message.answer("Ник слишком короткий.")
        return
    db.update_user(message.from_user.id, nickname=nick, last_nick_ts=time.time())
    await state.clear()
    await message.answer(f"✅ Ник изменён на <b>{nick}</b>!", reply_markup=kb([["👤 Профиль", "🏠 Главное меню"]]))


# ================== ГАЙДЫ ==================
@router.message(F.text == "📖 Гайды")
async def guides_menu(message: Message):
    text = (
        "📖 <b>Гайд по механикам бота</b>\n\n"
        "💼 <b>Работы:</b> без КД, тратят стамину. Начальные работы дают руду.\n"
        "⚒ <b>Крафт:</b> стоит <b>3 руды</b>. Выпадают предметы от Обычных (55%) до Мифических (2%).\n"
        "🏢 <b>Бизнесы:</b> приносят доход каждый час; лимитированные казино, банк и маркет также получают долю с комиссий и проигрышей.\n"
        "🎲 <b>Кости:</b> PvP-игра между игроками на ставку.\n"
        "🃏 <b>Блэкджек:</b> игра против бота-дилера до 21."
    )
    await message.answer(text, reply_markup=kb([["🏠 Главное меню"]]))


# ================== АДМИН-ПАНЕЛЬ ==================
@router.message(Command("admin"))
@router.message(F.text == "🛠 Админка")
async def admin_menu(message: Message):
    if message.from_user.id != ADMIN_ID:
        return
    users, total_rub, total_usd = db.get_stats()
    await message.answer(
        f"🛠 <b>Админ-панель</b>\n\n👥 Игроков: <b>{users}</b>\n💰 Рублей: <b>{total_rub:,} ₽</b>\n💵 Долларов: <b>{total_usd:,} $</b>",
        reply_markup=kb([["➕ 100 000 ₽", "➕ 100 $"], ["➕ 50 руды", "⚡ Фулл стамина"], ["🔄 Сброс таймеров", "🏠 Главное меню"]]),
    )


@router.message(F.text.in_({"➕ 100 000 ₽", "➕ 100 $", "➕ 50 руды", "⚡ Фулл стамина", "🔄 Сброс таймеров"}))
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
    elif message.text == "➕ 50 руды":
        db.add_resource(message.from_user.id, "ore", 50)
        msg = "Выдано +50 руды"
    elif message.text == "⚡ Фулл стамина":
        db.update_user(message.from_user.id, stamina=u["max_stamina"])
        msg = "Стамина восстановлена"
    else:
        db.update_user(message.from_user.id, last_daily_ts=0, last_nick_ts=0)
        msg = "Таймеры бонуса и смены ника сброшены"
    await message.answer(f"✅ {msg}", reply_markup=kb([["🛠 Админка", "🏠 Главное меню"]]))


# ================== ВЕБ-СЕРВЕР + ЗАПУСК ==================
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
