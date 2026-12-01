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
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    LabeledPrice,
    Message,
    PreCheckoutQuery,
    ReplyKeyboardMarkup,
)

import database as db

# ================== НАСТРОЙКИ ==================
BOT_TOKEN = "9178367096:AAGj8gg1FK6V8ImDEg-I8rNv_im89PyteQo"
ADMIN_ID = 8850597544

# ================== ИГРОВЫЕ ДАННЫЕ ==================
JOBS = {
    "Начальные": {
        "⛏ Шахта": {
            "pool": "starter",
            "min": 180,
            "max": 350,
            "stamina": 6,
            "chance": 95,
            "ore_chance": 85,
            "ore_min": 2,
            "ore_max": 5,
            "desc": "Начальная работа: тратит начальную стамину и добывает руду для крафта.",
        },
        "🧹 Уборщик": {
            "pool": "starter",
            "min": 150,
            "max": 300,
            "stamina": 5,
            "chance": 95,
            "ore_chance": 60,
            "ore_min": 1,
            "ore_max": 3,
            "desc": "Начальная работа: тратит начальную стамину, даёт руду и оплату.",
        },
        "📦 Курьер": {
            "pool": "starter",
            "min": 350,
            "max": 600,
            "stamina": 10,
            "chance": 90,
            "ore_chance": 65,
            "ore_min": 2,
            "ore_max": 4,
            "desc": "Начальная работа: тратит начальную стамину, шанс найти руду выше.",
        },
    },
    "Средние": {
        "🔧 Автомеханик": {
            "pool": "work",
            "min": 900,
            "max": 1600,
            "stamina": 15,
            "chance": 85,
            "ore_chance": 0,
            "ore_min": 0,
            "ore_max": 0,
            "desc": "Работа за основную стамину остальных работ.",
        },
        "💻 Фрилансер": {
            "pool": "work",
            "min": 1400,
            "max": 2400,
            "stamina": 20,
            "chance": 80,
            "ore_chance": 0,
            "ore_min": 0,
            "ore_max": 0,
            "desc": "Удалёнка за основную стамину остальных работ.",
        },
    },
    "Профи": {
        "📈 Трейдер": {
            "pool": "work",
            "min": 2800,
            "max": 5500,
            "stamina": 30,
            "chance": 70,
            "ore_chance": 0,
            "ore_min": 0,
            "ore_max": 0,
            "desc": "Высокий куш за основную стамину остальных работ.",
        },
        "🕵️ Хакер": {
            "pool": "work",
            "min": 5000,
            "max": 9500,
            "stamina": 40,
            "chance": 60,
            "ore_chance": 0,
            "ore_min": 0,
            "ore_max": 0,
            "desc": "Максимальный доход за основную стамину остальных работ.",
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

CRAFT_ORE_COST = 10
# (название, редкость, цена_скупщику, эффект, значение_эффекта, вес_шанса)
CRAFT_ITEMS_TABLE = [
    ("Батарейка шахтёра (+25 нач. стамины)", "⚪ Обычный", 1500, "starter_stamina", 25, 45),
    ("Энергетик рабочего (+25 стамины работ)", "⚪ Обычный", 1800, "work_stamina", 25, 30),
    ("Кошелёк с монетами (+5 000 ₽)", "🟢 Редкий", 4500, "rub_bonus", 5000, 15),
    ("Сейф с кэшем (+18 000 ₽)", "🔵 Эпический", 14000, "rub_bonus", 18000, 7),
    ("Золотой слиток (+50 000 ₽)", "🟣 Легендарный", 40000, "rub_bonus", 50000, 2),
    ("Ядро удачи (+150 000 ₽)", "🔴 Мифический", 120000, "rub_bonus", 150000, 1),
]

STARS_PACKS = {
    "⭐ 50 Stars → 10 $": (50, 10),
    "⭐ 200 Stars → 50 $": (200, 50),
    "⭐ 500 Stars → 150 $": (500, 150),
}

USD_SHOP = {
    "⚡ +50 начальной стамины — 2 $": ("starter_energy", 2),
    "🔋 +50 стамины работ — 2 $": ("work_energy", 2),
    "💵 Обменять 10 $ → 40 000 ₽": ("exchange", 10),
}


# ================== СОСТОЯНИЯ ==================
class BotStates(StatesGroup):
    waiting_nick = State()
    waiting_bank_dep = State()
    waiting_bank_wd = State()
    waiting_dice_bet = State()
    waiting_dice_players = State()
    waiting_dice_join_id = State()
    waiting_bj_bet = State()
    waiting_bj_turn = State()
    waiting_npc_sell_id = State()
    waiting_item_use_id = State()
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
        ["👤 Профиль", "🛒 Рынок", "💼 Работы"],
        ["🎰 Казино", "💵 Магазин $", "📖 Гайды"],
    ]
    if user_id == ADMIN_ID:
        rows.append(["🛠 Админка"])
    return kb(rows)


def bj_inline_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="➕ Взять карту (1)", callback_data="bj_hit"),
                InlineKeyboardButton(text="✋ Хватит (2)", callback_data="bj_stand"),
            ]
        ]
    )


def dice_room_inline_kb(room_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="🎲 Бросить кости", callback_data=f"dice_roll:{room_id}"),
                InlineKeyboardButton(text="🔄 Обновить", callback_data=f"dice_view:{room_id}"),
            ]
        ]
    )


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
        f"⚡ Начальная стамина: <b>{u['starter_stamina']}/{u['max_starter_stamina']}</b>\n"
        f"🔋 Стамина работ: <b>{u['work_stamina']}/{u['max_work_stamina']}</b>\n"
        f"🪨 Руда: <b>{ore}</b>"
    )
    await message.answer(text, reply_markup=main_menu_kb(message.from_user.id))


# ================== ПРОФИЛЬ -> БАНК / БИЗНЕСЫ / ИНВЕНТАРЬ ==================
@router.message(F.text == "👤 Профиль")
async def profile_menu(message: Message, state: FSMContext):
    await state.clear()
    u = db.get_user(message.from_user.id, message.from_user.first_name or "Игрок")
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
        f"⚡ Начальная стамина: <b>{u['starter_stamina']}/{u['max_starter_stamina']}</b>\n"
        f"🔋 Стамина работ: <b>{u['work_stamina']}/{u['max_work_stamina']}</b>\n"
        f"🔥 Серия бонусов: <b>{u['daily_streak']} дн.</b>\n\n"
        f"🎒 Предметов: <b>{len(inv)}</b>\n"
        f"🏢 Бизнесов: <b>{len(bizes)}</b> (в кассе: <b>{biz_cash:,} ₽</b>)"
    )
    await message.answer(
        text,
        reply_markup=kb(
            [
                ["🏦 Банк", "🏢 Бизнесы", "🎒 Инвентарь"],
                ["🎁 Бонус дня", "✏️ Сменить ник"],
                ["🏠 Главное меню"],
            ]
        ),
    )


@router.message(F.text == "🎒 Инвентарь")
async def show_inventory(message: Message):
    inv = db.get_inventory(message.from_user.id)
    if not inv:
        txt = "🎒 Инвентарь пуст."
    else:
        txt = "🎒 <b>Твой инвентарь:</b>\n\n" + "\n".join(
            f"• ID <code>{i['id']}</code> | <b>{i['name']}</b> ({i['rarity']}) — продажа {i['sell_price']:,} ₽"
            for i in inv[:20]
        )
    await message.answer(
        txt,
        reply_markup=kb([["✨ Использовать предмет", "🛒 Рынок"], ["👤 Профиль", "🏠 Главное меню"]]),
    )


@router.message(F.text == "✨ Использовать предмет")
async def use_item_start(message: Message, state: FSMContext):
    inv = db.get_inventory(message.from_user.id)
    if not inv:
        await message.answer("Инвентарь пуст.", reply_markup=kb([["👤 Профиль", "🏠 Главное меню"]]))
        return
    txt = "\n".join(
        f"• ID <code>{i['id']}</code>: <b>{i['name']}</b>" for i in inv[:20]
    )
    await state.set_state(BotStates.waiting_item_use_id)
    await message.answer(f"Введи <b>ID предмета</b> для использования:\n\n{txt}", reply_markup=kb([["👤 Профиль", "🏠 Главное меню"]]))


@router.message(BotStates.waiting_item_use_id)
async def use_item_finish(message: Message, state: FSMContext):
    if not (message.text or "").strip().isdigit():
        await message.answer("Введи числовой ID предмета.")
        return
    ok, msg = db.use_item(message.from_user.id, int(message.text.strip()))
    await state.clear()
    await message.answer(("✅ " if ok else "❌ ") + msg, reply_markup=kb([["🎒 Инвентарь", "👤 Профиль"], ["🏠 Главное меню"]]))


@router.message(F.text == "🎁 Бонус дня")
async def daily_bonus(message: Message):
    u = db.get_user(message.from_user.id)
    now = time.time()
    diff = now - (u["last_daily_ts"] or 0)
    if u["last_daily_ts"] and diff < 86400:
        left_h = int((86400 - diff) // 3600)
        left_m = int(((86400 - diff) % 3600) // 60)
        await message.answer(
            f"⏳ Бонус уже забран. Следующий через <b>{left_h} ч {left_m} мин</b>.",
            reply_markup=kb([["👤 Профиль", "🏠 Главное меню"]]),
        )
        return

    streak = (u["daily_streak"] + 1) if (u["last_daily_ts"] and diff <= 172800) else 1
    reward = 1000 + streak * 500
    db.update_user(message.from_user.id, rub=u["rub"] + reward, daily_streak=streak, last_daily_ts=now)
    await message.answer(
        f"🎁 <b>Ежедневный бонус!</b>\nСерия: <b>{streak} дн.</b>\nНачислено: <b>+{reward:,} ₽</b>!",
        reply_markup=kb([["👤 Профиль", "🏠 Главное меню"]]),
    )


@router.message(F.text == "✏️ Сменить ник")
async def nick_start(message: Message, state: FSMContext):
    u = db.get_user(message.from_user.id)
    diff = time.time() - (u["last_nick_ts"] or 0)
    if u["last_nick_ts"] > 0 and diff < 15 * 86400:
        days_left = int((15 * 86400 - diff) // 86400) + 1
        await message.answer(
            f"⏳ Ник можно менять раз в 15 дней. Осталось: <b>{days_left} дн.</b>",
            reply_markup=kb([["👤 Профиль", "🏠 Главное меню"]]),
        )
        return
    await state.set_state(BotStates.waiting_nick)
    await message.answer("Введи новый ник (до 20 символов):", reply_markup=kb([["👤 Профиль", "🏠 Главное меню"]]))


@router.message(BotStates.waiting_nick)
async def nick_finish(message: Message, state: FSMContext):
    nick = (message.text or "").strip()[:20]
    if len(nick) < 2:
        await message.answer("Ник слишком короткий.")
        return
    db.update_user(message.from_user.id, nickname=nick, last_nick_ts=time.time())
    await state.clear()
    await message.answer(f"✅ Ник изменён на <b>{nick}</b>!", reply_markup=kb([["👤 Профиль", "🏠 Главное меню"]]))


# ================== БИЗНЕСЫ (ВХОД ЧЕРЕЗ ПРОФИЛЬ) ==================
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
    rows = [["💰 Снять кассу"]] + [[t] for t in BUSINESSES.keys()] + [["👤 Профиль", "🏠 Главное меню"]]
    await message.answer(text, reply_markup=kb(rows))


@router.message(F.text == "💰 Снять кассу")
async def biz_collect(message: Message):
    collected = db.collect_businesses(message.from_user.id)
    msg = f"✅ Снято с кассы бизнесов: <b>+{collected:,} ₽</b>!" if collected > 0 else "Касса пока пуста."
    await message.answer(msg, reply_markup=kb([["🏢 Бизнесы", "👤 Профиль"], ["🏠 Главное меню"]]))


@router.message(F.text.in_(BUSINESSES.keys()))
async def biz_buy(message: Message):
    b = BUSINESSES[message.text]
    ok, msg = db.buy_business(
        message.from_user.id, b["key"], message.text, b["price"], b["hourly"], b["currency"], b["limit"]
    )
    await message.answer(("✅ " if ok else "❌ ") + msg, reply_markup=kb([["🏢 Бизнесы", "👤 Профиль"], ["🏠 Главное меню"]]))


# ================== БАНК (ВХОД ЧЕРЕЗ ПРОФИЛЬ) ==================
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
    await message.answer(text, reply_markup=kb([["📥 Положить в банк", "📤 Снять с банка"], ["👤 Профиль", "🏠 Главное меню"]]))


@router.message(F.text == "📥 Положить в банк")
async def bank_dep_start(message: Message, state: FSMContext):
    await state.set_state(BotStates.waiting_bank_dep)
    await message.answer("Введи сумму в рублях для пополнения (комиссия 5%):", reply_markup=kb([["🏦 Банк", "🏠 Главное меню"]]))


@router.message(BotStates.waiting_bank_dep)
async def bank_dep_finish(message: Message, state: FSMContext):
    if not (message.text or "").strip().isdigit():
        await message.answer("Введи число.")
        return
    amount = int(message.text.strip())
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
    await message.answer(
        f"✅ Зачислено на вклад: <b>{net:,} ₽</b> (комиссия {fee:,} ₽).",
        reply_markup=kb([["🏦 Банк", "👤 Профиль"], ["🏠 Главное меню"]]),
    )


@router.message(F.text == "📤 Снять с банка")
async def bank_wd_start(message: Message, state: FSMContext):
    await state.set_state(BotStates.waiting_bank_wd)
    await message.answer("Введи сумму для снятия (комиссия 2%):", reply_markup=kb([["🏦 Банк", "🏠 Главное меню"]]))


@router.message(BotStates.waiting_bank_wd)
async def bank_wd_finish(message: Message, state: FSMContext):
    if not (message.text or "").strip().isdigit():
        await message.answer("Введи число.")
        return
    amount = int(message.text.strip())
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
    await message.answer(
        f"✅ Выдано на руки: <b>{net:,} ₽</b> (комиссия {fee:,} ₽).",
        reply_markup=kb([["🏦 Банк", "👤 Профиль"], ["🏠 Главное меню"]]),
    )


# ================== РЫНОК ==================
@router.message(F.text == "🛒 Рынок")
async def market_menu(message: Message, state: FSMContext):
    await state.clear()
    u = db.get_user(message.from_user.id)
    ore = db.get_resource(message.from_user.id, "ore")
    lots = db.get_market_listings(10)
    lots_txt = (
        "\n".join(f"• Лот <code>#{l['id']}</code>: <b>{l['item_name']}</b> ({l['rarity']}) — <b>{l['price']:,} ₽</b>" for l in lots)
        if lots
        else "Пока активных лотов нет."
    )
    await message.answer(
        f"🛒 <b>Рынок предметов</b> (комиссия продажи 5%)\n"
        f"💰 Баланс: <b>{u['rub']:,} ₽</b> | <b>{u['usd']:,} $</b> | 🪨 Руда: <b>{ore}</b>\n\n{lots_txt}",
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
    await message.answer(f"Введи <b>ID предмета</b> для продажи:\n\n{items_txt}", reply_markup=kb([["🛒 Рынок", "🏠 Главное меню"]]))


@router.message(BotStates.waiting_npc_sell_id)
async def npc_sell_finish(message: Message, state: FSMContext):
    if not (message.text or "").strip().isdigit():
        await message.answer("Нужен числовой ID.")
        return
    ok, price, name = db.sell_item_npc(message.from_user.id, int(message.text.strip()))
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
    await message.answer(f"Отправь <code>ID ЦЕНА</code> (например <code>3 5000</code>):\n\n{items_txt}", reply_markup=kb([["🛒 Рынок", "🏠 Главное меню"]]))


@router.message(BotStates.waiting_market_sell)
async def market_sell_finish(message: Message, state: FSMContext):
    parts = (message.text or "").split()
    if len(parts) != 2 or not parts[0].isdigit() or not parts[1].isdigit():
        await message.answer("Формат: <code>ID ЦЕНА</code>.")
        return
    ok, msg = db.list_item_market(message.from_user.id, int(parts[0]), int(parts[1]))
    await state.clear()
    await message.answer(("✅ " if ok else "❌ ") + msg, reply_markup=kb([["🛒 Рынок", "🏠 Главное меню"]]))


@router.message(F.text == "🛍 Купить лот")
async def market_buy_start(message: Message, state: FSMContext):
    await state.set_state(BotStates.waiting_market_buy_id)
    await message.answer("Введи номер лота:", reply_markup=kb([["🛒 Рынок", "🏠 Главное меню"]]))


@router.message(BotStates.waiting_market_buy_id)
async def market_buy_finish(message: Message, state: FSMContext):
    if not (message.text or "").strip().isdigit():
        await message.answer("Введи номер лота числом.")
        return
    ok, msg = db.buy_market_listing(message.from_user.id, int(message.text.strip()))
    await state.clear()
    await message.answer(("✅ " if ok else "❌ ") + msg, reply_markup=kb([["🛒 Рынок", "🏠 Главное меню"]]))


# ================== РАБОТЫ + КРАФТ ==================
@router.message(F.text == "💼 Работы")
@router.message(F.text == "⬅️ К работам")
async def works_categories(message: Message, state: FSMContext):
    await state.clear()
    u = db.get_user(message.from_user.id)
    ore = db.get_resource(message.from_user.id, "ore")
    text = (
        f"💼 <b>Работы</b> (без КД)\n"
        f"⚡ Начальная стамина: <b>{u['starter_stamina']}/{u['max_starter_stamina']}</b>\n"
        f"🔋 Стамина остальных работ: <b>{u['work_stamina']}/{u['max_work_stamina']}</b>\n"
        f"🪨 Руда: <b>{ore}</b>\n\n"
        f"Выбери категорию работ или перейди в крафт:"
    )
    await message.answer(
        text,
        reply_markup=kb(
            [
                ["🟢 Начальные", "🟡 Средние", "🔴 Профи"],
                ["🔨 Крафт", "🏠 Главное меню"],
            ]
        ),
    )


@router.message(F.text.in_({"🟢 Начальные", "🟡 Средние", "🔴 Профи"}))
async def works_list(message: Message, state: FSMContext):
    cat = message.text.split(" ", 1)[1]
    await state.update_data(job_cat=cat)
    job_names = list(JOBS[cat].keys())
    rows = [[name] for name in job_names] + [["🔨 Крафт", "⬅️ К работам"], ["🏠 Главное меню"]]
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
    if info["pool"] == "starter":
        stam_label = f"⚡ Начальная стамина: <b>{info['stamina']}</b> (у тебя {u['starter_stamina']}/{u['max_starter_stamina']})"
    else:
        stam_label = f"🔋 Стамина работ: <b>{info['stamina']}</b> (у тебя {u['work_stamina']}/{u['max_work_stamina']})"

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
        f"{stam_label}\n"
        f"🎯 Шанс успеха: <b>{info['chance']}%</b>\n"
        f"⏱ Кулдаун: <b>Нет</b>"
    )
    await message.answer(text, reply_markup=kb([["✅ Работать"], ["⬅️ К работам", "🏠 Главное меню"]]))


@router.message(F.text == "✅ Работать")
async def do_work(message: Message, state: FSMContext):
    data = await state.get_data()
    job_name = data.get("selected_job")
    _, info = find_job(job_name or "")
    if not info:
        await message.answer("Сначала выбери работу.", reply_markup=main_menu_kb(message.from_user.id))
        return

    if not db.spend_stamina(message.from_user.id, info["pool"], info["stamina"]):
        u = db.get_user(message.from_user.id)
        cur_st = u["starter_stamina"] if info["pool"] == "starter" else u["work_stamina"]
        pool_name = "начальной стамины" if info["pool"] == "starter" else "стамины работ"
        await message.answer(
            f"⚡ Не хватает {pool_name}! Нужно <b>{info['stamina']}</b>, у тебя <b>{cur_st}</b>.",
            reply_markup=kb([["✅ Работать"], ["⬅️ К работам", "🏠 Главное меню"]]),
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
        + f"\n\n💰 Баланс: <b>{u['rub']:,} ₽</b> | 🪨 Руда: <b>{ore_total}</b>\n"
        f"⚡ Нач. стамина: <b>{u['starter_stamina']}/{u['max_starter_stamina']}</b> | "
        f"🔋 Стамина работ: <b>{u['work_stamina']}/{u['max_work_stamina']}</b>"
    )
    await message.answer(text, reply_markup=kb([["✅ Работать"], ["⬅️ К работам", "🏠 Главное меню"]]))


@router.message(F.text == "🔨 Крафт")
async def craft_menu(message: Message):
    ore = db.get_resource(message.from_user.id, "ore")
    total_w = sum(x[5] for x in CRAFT_ITEMS_TABLE)
    lines = []
    for name, rarity, sell_price, eff, val, w in CRAFT_ITEMS_TABLE:
        pct = round(w * 100 / total_w, 1)
        lines.append(f"• {rarity} <b>{name}</b> — {pct}% (продажа {sell_price:,} ₽)")

    text = (
        f"🔨 <b>Крафт предметов за руду</b>\n"
        f"Стоимость крафта: <b>{CRAFT_ORE_COST} 🪨 руды</b> (у тебя <b>{ore}</b>)\n\n"
        + "\n".join(lines)
    )
    await message.answer(text, reply_markup=kb([["⚒ Скрафтить предмет"], ["🎒 Инвентарь", "⬅️ К работам"], ["🏠 Главное меню"]]))


@router.message(F.text == "⚒ Скрафтить предмет")
async def do_craft(message: Message):
    ore = db.get_resource(message.from_user.id, "ore")
    if ore < CRAFT_ORE_COST:
        await message.answer(
            f"❌ Нужно <b>{CRAFT_ORE_COST}</b> руды, у тебя <b>{ore}</b>.",
            reply_markup=kb([["💼 Работы", "🏠 Главное меню"]]),
        )
        return

    db.add_resource(message.from_user.id, "ore", -CRAFT_ORE_COST)
    weights = [x[5] for x in CRAFT_ITEMS_TABLE]
    chosen = random.choices(CRAFT_ITEMS_TABLE, weights=weights, k=1)[0]
    name, rarity, sell_price, eff_type, eff_val, _ = chosen
    db.add_item(message.from_user.id, name, rarity, sell_price, eff_type, eff_val)

    ore_left = db.get_resource(message.from_user.id, "ore")
    await message.answer(
        f"🎉 Скрафчено: <b>{name}</b> ({rarity})\n"
        f"💵 Цена продажи: <b>{sell_price:,} ₽</b>\n"
        f"🪨 Осталось руды: <b>{ore_left}</b>",
        reply_markup=kb([["⚒ Скрафтить предмет"], ["🎒 Инвентарь", "⬅️ К работам"], ["🏠 Главное меню"]]),
    )


# ================== КАЗИНО (КОСТИ 2-5 ИГРОКОВ + БЛЭКДЖЕК) ==================
@router.message(F.text == "🎰 Казино")
async def casino_menu(message: Message, state: FSMContext):
    await state.clear()
    u = db.get_user(message.from_user.id)
    await message.answer(
        f"🎰 <b>Казино</b>\n"
        f"💰 Баланс: <b>{u['rub']:,} ₽</b>\n\n"
        f"• <b>🎲 Кости</b> — комнаты на 2–5 игроков.\n"
        f"• <b>🃏 Блэкджек</b> — игра против дилера.",
        reply_markup=kb([["🎲 Кости", "🃏 Блэкджек"], ["🏠 Главное меню"]]),
    )


# ---------- КОСТИ (2–5 ИГРОКОВ) ----------
@router.message(F.text == "🎲 Кости")
async def dice_rooms_menu(message: Message, state: FSMContext):
    await state.clear()
    rooms = db.get_dice_rooms(10)
    if rooms:
        rooms_txt = "\n".join(
            f"• Комната <code>#{r['id']}</code> ({r['players_count']}/{r['max_players']} игроков) — "
            f"<b>{r['creator_name']}</b> | ставка <b>{r['bet']:,} ₽</b>"
            for r in rooms
        )
    else:
        rooms_txt = "Открытых комнат пока нет."

    await message.answer(
        f"🎲 <b>Кости (от 2 до 5 игроков в комнате)</b>\n\n{rooms_txt}",
        reply_markup=kb([["➕ Создать комнату", "🎯 Войти в комнату"], ["🎰 Казино", "🏠 Главное меню"]]),
    )


@router.message(F.text == "➕ Создать комнату")
async def dice_create_start(message: Message, state: FSMContext):
    u = db.get_user(message.from_user.id)
    await state.set_state(BotStates.waiting_dice_bet)
    await message.answer(
        f"Введи ставку для комнаты (баланс: <b>{u['rub']:,} ₽</b>, мин. 100 ₽):",
        reply_markup=kb([["🎲 Кости", "🏠 Главное меню"]]),
    )


@router.message(BotStates.waiting_dice_bet)
async def dice_create_bet(message: Message, state: FSMContext):
    if not (message.text or "").strip().isdigit():
        await message.answer("Введи ставку числом.")
        return
    bet = int(message.text.strip())
    u = db.get_user(message.from_user.id, message.from_user.first_name or "Игрок")
    if bet < 100 or bet > u["rub"]:
        await state.clear()
        await message.answer("Ставка от 100 ₽ и не больше баланса.", reply_markup=kb([["🎲 Кости", "🏠 Главное меню"]]))
        return

    await state.update_data(dice_bet=bet)
    await state.set_state(BotStates.waiting_dice_players)
    await message.answer(
        "Сколько игроков будет в комнате? Введи число от <b>2</b> до <b>5</b>:",
        reply_markup=kb([["🎲 Кости", "🏠 Главное меню"]]),
    )


@router.message(BotStates.waiting_dice_players)
async def dice_create_finish(message: Message, state: FSMContext):
    if not (message.text or "").strip().isdigit():
        await message.answer("Введи число от 2 до 5.")
        return
    max_p = int(message.text.strip())
    if max_p < 2 or max_p > 5:
        await message.answer("Минимум 2 игрока, максимум 5.")
        return

    data = await state.get_data()
    bet = int(data.get("dice_bet", 0))
    u = db.get_user(message.from_user.id, message.from_user.first_name or "Игрок")
    if bet < 100 or bet > u["rub"]:
        await state.clear()
        await message.answer("Не хватает средств для ставки.", reply_markup=kb([["🎲 Кости", "🏠 Главное меню"]]))
        return

    db.add_balance(message.from_user.id, rub=-bet)
    room_id = db.create_dice_room(message.from_user.id, u["nickname"], bet, max_p)
    await state.clear()
    await message.answer(
        f"✅ Комната <code>#{room_id}</code> создана!\n"
        f"Ставка: <b>{bet:,} ₽</b> | Игроков: <b>1/{max_p}</b>.\n"
        f"Нажми кнопку ниже, чтобы бросить свой кубик.",
        reply_markup=dice_room_inline_kb(room_id),
    )


@router.message(F.text == "🎯 Войти в комнату")
async def dice_join_start(message: Message, state: FSMContext):
    await state.set_state(BotStates.waiting_dice_join_id)
    await message.answer("Введи ID комнаты:", reply_markup=kb([["🎲 Кости", "🏠 Главное меню"]]))


@router.message(BotStates.waiting_dice_join_id)
async def dice_join_finish(message: Message, state: FSMContext):
    if not (message.text or "").strip().isdigit():
        await message.answer("Введи числовой ID комнаты.")
        return
    room_id = int(message.text.strip())
    joiner = db.get_user(message.from_user.id, message.from_user.first_name or "Игрок")
    room, players = db.get_dice_room_details(room_id)
    if not room:
        await state.clear()
        await message.answer("Комната не найдена.", reply_markup=kb([["🎲 Кости", "🏠 Главное меню"]]))
        return
    if any(p["user_id"] == message.from_user.id for p in players):
        await state.clear()
        await message.answer(f"Ты уже в комнате <code>#{room_id}</code>.", reply_markup=dice_room_inline_kb(room_id))
        return
    if len(players) >= room["max_players"]:
        await state.clear()
        await message.answer("Комната уже заполнена.", reply_markup=kb([["🎲 Кости", "🏠 Главное меню"]]))
        return
    if joiner["rub"] < room["bet"]:
        await state.clear()
        await message.answer(f"Нужно <b>{room['bet']:,} ₽</b> для входа.", reply_markup=kb([["🎲 Кости", "🏠 Главное меню"]]))
        return

    db.add_balance(message.from_user.id, rub=-room["bet"])
    ok, _, updated = db.join_dice_room(room_id, message.from_user.id, joiner["nickname"])
    await state.clear()
    if not ok:
        db.add_balance(message.from_user.id, rub=room["bet"])
        await message.answer("Не удалось войти в комнату.", reply_markup=kb([["🎲 Кости", "🏠 Главное меню"]]))
        return

    await message.answer(
        f"✅ Ты вошёл в комнату <code>#{room_id}</code> ({len(updated)}/{room['max_players']} игроков, ставка {room['bet']:,} ₽).\n"
        f"Бросай кости!",
        reply_markup=dice_room_inline_kb(room_id),
    )


async def finish_dice_room_if_ready(bot: Bot, chat_id: int, room_id: int):
    room, players = db.get_dice_room_details(room_id)
    if not room:
        return
    if len(players) < room["max_players"] or any(p["roll"] is None for p in players):
        status_lines = "\n".join(
            f"• <b>{p['nickname']}</b>: {'🎲 ' + str(p['roll']) if p['roll'] is not None else 'ждёт броска'}"
            for p in players
        )
        await bot.send_message(
            chat_id,
            f"🎲 Комната <code>#{room_id}</code> ({len(players)}/{room['max_players']} игроков):\n{status_lines}",
            reply_markup=dice_room_inline_kb(room_id),
        )
        return

    pot = room["bet"] * len(players)
    best_roll = max(p["roll"] for p in players)
    winners = [p for p in players if p["roll"] == best_roll]
    db.delete_dice_room(room_id)

    rolls_txt = "\n".join(f"• <b>{p['nickname']}</b>: 🎲 <b>{p['roll']}</b>" for p in players)
    if len(winners) == 1:
        w = winners[0]
        db.add_balance(w["user_id"], rub=pot)
        outcome = f"🏆 Победил <b>{w['nickname']}</b> и забрал банк <b>{pot:,} ₽</b>!"
    else:
        share = pot // len(winners)
        for w in winners:
            db.add_balance(w["user_id"], rub=share)
        names = ", ".join(w["nickname"] for w in winners)
        outcome = f"🤝 Ничья между <b>{names}</b>! Банк разделён по <b>{share:,} ₽</b>."

    final_msg = f"🎲 <b>Итоги комнаты #{room_id}</b>\n{rolls_txt}\n\n{outcome}"
    for p in players:
        try:
            await bot.send_message(p["user_id"], final_msg, reply_markup=kb([["🎲 Кости", "🎰 Казино"], ["🏠 Главное меню"]]))
        except Exception:
            pass


@router.callback_query(F.data.startswith("dice_view:"))
async def dice_view_cb(callback: CallbackQuery):
    room_id = int(callback.data.split(":")[1])
    room, players = db.get_dice_room_details(room_id)
    if not room:
        await callback.answer("Комната завершена", show_alert=True)
        return
    status_lines = "\n".join(
        f"• <b>{p['nickname']}</b>: {'🎲 ' + str(p['roll']) if p['roll'] is not None else 'ждёт броска'}"
        for p in players
    )
    await callback.message.answer(
        f"🎲 Комната <code>#{room_id}</code> ({len(players)}/{room['max_players']} игроков):\n{status_lines}",
        reply_markup=dice_room_inline_kb(room_id),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("dice_roll:"))
async def dice_roll_cb(callback: CallbackQuery):
    room_id = int(callback.data.split(":")[1])
    room, players = db.get_dice_room_details(room_id)
    if not room:
        await callback.answer("Комната уже закрыта", show_alert=True)
        return

    me = next((p for p in players if p["user_id"] == callback.from_user.id), None)
    if not me:
        u = db.get_user(callback.from_user.id, callback.from_user.first_name or "Игрок")
        if len(players) >= room["max_players"]:
            await callback.answer("Комната полная", show_alert=True)
            return
        if u["rub"] < room["bet"]:
            await callback.answer(f"Нужно {room['bet']:,} ₽", show_alert=True)
            return
        db.add_balance(callback.from_user.id, rub=-room["bet"])
        _, _, players = db.join_dice_room(room_id, callback.from_user.id, u["nickname"])
        me = next((p for p in players if p["user_id"] == callback.from_user.id), None)

    if me["roll"] is not None:
        await callback.answer(f"Ты уже бросил: {me['roll']}", show_alert=True)
        return

    await callback.answer()
    dice_msg = await callback.message.answer_dice(emoji="🎲")
    val = dice_msg.dice.value
    await asyncio.sleep(2.2)
    db.set_dice_roll(room_id, callback.from_user.id, val)
    await finish_dice_room_if_ready(callback.bot, callback.message.chat.id, room_id)


# ---------- БЛЭКДЖЕК (ПРОТИВ ДИЛЕРА) ----------
@router.message(F.text == "🃏 Блэкджек")
async def bj_start(message: Message, state: FSMContext):
    await state.clear()
    u = db.get_user(message.from_user.id)
    await state.set_state(BotStates.waiting_bj_bet)
    await message.answer(
        f"🃏 <b>Блэкджек против дилера</b>\n"
        f"Набери ближе к 21, не перебрав. Баланс: <b>{u['rub']:,} ₽</b>.\n\nВведи ставку числом:",
        reply_markup=kb([["🎰 Казино", "🏠 Главное меню"]]),
    )


@router.message(BotStates.waiting_bj_bet)
async def bj_deal(message: Message, state: FSMContext):
    txt = (message.text or "").strip()
    if txt in {"🎰 Казино", "🏠 Главное меню"}:
        await state.clear()
        if txt == "🎰 Казино":
            await casino_menu(message, state)
        else:
            await cmd_start(message, state)
        return

    if not txt.isdigit():
        await message.answer("Введи ставку числом (например, <code>1000</code>).")
        return

    bet = int(txt)
    u = db.get_user(message.from_user.id)
    if bet < 100 or bet > u["rub"]:
        await state.clear()
        await message.answer("Ставка от 100 ₽ и не больше баланса.", reply_markup=kb([["🃏 Блэкджек", "🎰 Казино"], ["🏠 Главное меню"]]))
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
            reply_markup=kb([["🃏 Блэкджек", "🎰 Казино"], ["🏠 Главное меню"]]),
        )
        return

    await state.set_state(BotStates.waiting_bj_turn)
    await state.update_data(bj_bet=bet, bj_player=player, bj_dealer=dealer)
    await message.answer(
        f"🃏 <b>Раунд начат</b> | Ставка: <b>{bet:,} ₽</b>\n"
        f"Дилер: {fmt_cards([dealer[0]])} [?]\n"
        f"Твои карты: {fmt_cards(player)} = <b>{p_score}</b>\n\n"
        f"Введи <code>1</code> (взять карту) или <code>2</code> (хватит) либо нажми кнопку:",
        reply_markup=bj_inline_kb(),
    )
    await message.answer("Выбор хода:", reply_markup=kb([["➕ Взять карту", "✋ Хватит"], ["🎰 Казино", "🏠 Главное меню"]]))


async def perform_bj_hit(user_id: int, chat_id: int, bot: Bot, state: FSMContext):
    data = await state.get_data()
    if "bj_player" not in data:
        await bot.send_message(chat_id, "Нет активной партии.", reply_markup=kb([["🃏 Блэкджек", "🎰 Казино"], ["🏠 Главное меню"]]))
        return

    player = data["bj_player"]
    dealer = data["bj_dealer"]
    bet = data["bj_bet"]
    player.append(draw_card())
    p_score = calc_bj_score(player)

    if p_score > 21:
        db.credit_limited_business("lim_casino", bet)
        await state.clear()
        await bot.send_message(
            chat_id,
            f"💥 Перебор! Карты: {fmt_cards(player)} = <b>{p_score}</b>.\nПроиграно <b>{bet:,} ₽</b>.",
            reply_markup=kb([["🃏 Блэкджек", "🎰 Казино"], ["🏠 Главное меню"]]),
        )
        return

    await state.update_data(bj_player=player)
    await bot.send_message(
        chat_id,
        f"🃏 Твои карты: {fmt_cards(player)} = <b>{p_score}</b>\nДилер: {fmt_cards([dealer[0]])} [?]\n"
        f"Введи <code>1</code> — взять карту или <code>2</code> — хватит:",
        reply_markup=bj_inline_kb(),
    )


async def perform_bj_stand(user_id: int, chat_id: int, bot: Bot, state: FSMContext):
    data = await state.get_data()
    if "bj_player" not in data:
        await bot.send_message(chat_id, "Нет активной партии.", reply_markup=kb([["🃏 Блэкджек", "🎰 Казино"], ["🏠 Главное меню"]]))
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
        db.add_balance(user_id, rub=win)
        res = f"🏆 Победа! Ты: <b>{p_score}</b>, дилер: <b>{d_score}</b>. Выигрыш: <b>+{win:,} ₽</b>!"
    elif p_score == d_score:
        db.add_balance(user_id, rub=bet)
        res = f"🤝 Ничья ({p_score}:{d_score}). Ставка <b>{bet:,} ₽</b> возвращена."
    else:
        db.credit_limited_business("lim_casino", bet)
        res = f"💀 Дилер выиграл ({d_score} против {p_score}). Проиграно <b>{bet:,} ₽</b>."

    await bot.send_message(
        chat_id,
        f"Дилер: {fmt_cards(dealer)} = <b>{d_score}</b>\nТвои карты: {fmt_cards(player)} = <b>{p_score}</b>\n\n{res}",
        reply_markup=kb([["🃏 Блэкджек", "🎰 Казино"], ["🏠 Главное меню"]]),
    )


@router.message(BotStates.waiting_bj_turn)
async def bj_turn_text(message: Message, state: FSMContext):
    txt = (message.text or "").strip()
    if txt in {"➕ Взять карту", "1"}:
        await perform_bj_hit(message.from_user.id, message.chat.id, message.bot, state)
    elif txt in {"✋ Хватит", "2"}:
        await perform_bj_stand(message.from_user.id, message.chat.id, message.bot, state)
    elif txt == "🎰 Казино":
        await casino_menu(message, state)
    elif txt == "🏠 Главное меню":
        await cmd_start(message, state)
    else:
        await message.answer("Введи <code>1</code> (взять карту) или <code>2</code> (хватит).", reply_markup=bj_inline_kb())


@router.callback_query(F.data == "bj_hit")
async def bj_hit_cb(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    await perform_bj_hit(callback.from_user.id, callback.message.chat.id, callback.bot, state)


@router.callback_query(F.data == "bj_stand")
async def bj_stand_cb(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    await perform_bj_stand(callback.from_user.id, callback.message.chat.id, callback.bot, state)


# ================== МАГАЗИН ЗА $ + TELEGRAM STARS ==================
@router.message(F.text == "💵 Магазин $")
async def usd_shop_menu(message: Message):
    u = db.get_user(message.from_user.id)
    rows = [[k] for k in USD_SHOP.keys()] + [["⭐ Купить $ за Stars"], ["🏠 Главное меню"]]
    await message.answer(
        f"💵 <b>Магазин за доллары</b>\n"
        f"У тебя: <b>{u['usd']:,} $</b> | <b>{u['rub']:,} ₽</b>\n"
        f"⚡ Нач. стамина: <b>{u['starter_stamina']}/{u['max_starter_stamina']}</b> | "
        f"🔋 Стамина работ: <b>{u['work_stamina']}/{u['max_work_stamina']}</b>",
        reply_markup=kb(rows),
    )


@router.message(F.text.in_(USD_SHOP.keys()))
async def usd_shop_buy(message: Message):
    item_key, cost = USD_SHOP[message.text]
    u = db.get_user(message.from_user.id)
    if u["usd"] < cost:
        await message.answer(f"❌ Нужно {cost} $, у тебя {u['usd']} $.", reply_markup=kb([["⭐ Купить $ за Stars"], ["🏠 Главное меню"]]))
        return

    if item_key == "starter_energy":
        new_st = min(u["max_starter_stamina"], u["starter_stamina"] + 50)
        db.update_user(message.from_user.id, usd=u["usd"] - cost, starter_stamina=new_st)
        msg = f"⚡ Начальная стамина: <b>{new_st}/{u['max_starter_stamina']}</b>!"
    elif item_key == "work_energy":
        new_wk = min(u["max_work_stamina"], u["work_stamina"] + 50)
        db.update_user(message.from_user.id, usd=u["usd"] - cost, work_stamina=new_wk)
        msg = f"🔋 Стамина работ: <b>{new_wk}/{u['max_work_stamina']}</b>!"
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


# ================== ГАЙДЫ ==================
@router.message(F.text == "📖 Гайды")
async def guides_menu(message: Message):
    text = (
        "📖 <b>Гайд по механикам</b>\n\n"
        "• <b>Профиль:</b> вход в <b>Банк</b> (+3%/сут., ввод 5%, вывод 2%), <b>Бизнесы</b> и <b>Инвентарь</b>.\n"
        "• <b>Работы и Крафт:</b> начальные работы тратят начальную стамину и дают руду; остальные работы тратят стамину работ. Крафт стоит <b>10 руды</b>.\n"
        "• <b>Казино:</b> <b>Кости</b> (комнаты на 2–5 игроков) и <b>Блэкджек</b> (ход кнопкой или числом <code>1</code> / <code>2</code>)."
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
        db.update_user(
            message.from_user.id,
            starter_stamina=u["max_starter_stamina"],
            work_stamina=u["max_work_stamina"],
        )
        msg = "Обе шкалы стамины восстановлены"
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
    if not BOT_TOKEN:
        raise RuntimeError("Не задан BOT_TOKEN!")

    db.init_db()
    await start_health_server()

    bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = Dispatcher(storage=MemoryStorage())
    dp.include_router(router)

    print("Бот запущен!")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
