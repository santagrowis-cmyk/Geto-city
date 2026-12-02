import asyncio
import os
import random
import time as _t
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
BOT_TOKEN = os.getenv("BOT_TOKEN", "9178367096:AAGj8gg1FK6V8ImDEg-I8rNv_im89PyteQo")
ADMIN_ID = int(os.getenv("ADMIN_ID", "8850597544"))

# ================== ИГРОВЫЕ ДАННЫЕ ==================
JOBS = {
    "Начальные": {
        "🧹 Уборщик": {
            "pool": "starter",
            "req_level": 1,
            "cd": 20,
            "xp": 35,
            "min": 180,
            "max": 320,
            "stamina": 5,
            "chance": 95,
            "ore_chance": 75,
            "ore_min": 2,
            "ore_max": 5,
            "desc": "Старт для новичков (1 ур.). КД 20 сек, успех 95%, руда 75% (2–5 шт.), +35 XP.",
        },
        "⛏ Шахта": {
            "pool": "starter",
            "req_level": 2,
            "cd": 25,
            "xp": 55,
            "min": 260,
            "max": 480,
            "stamina": 7,
            "chance": 92,
            "ore_chance": 95,
            "ore_min": 3,
            "ore_max": 7,
            "desc": "Добыча руды и оплата (2 ур.). КД 25 сек, успех 92%, руда 95% (3–7 шт.), +55 XP.",
        },
        "📦 Курьер": {
            "pool": "starter",
            "req_level": 3,
            "cd": 30,
            "xp": 75,
            "min": 420,
            "max": 750,
            "stamina": 9,
            "chance": 90,
            "ore_chance": 70,
            "ore_min": 2,
            "ore_max": 5,
            "desc": "Развозка по городу (3 ур.). КД 30 сек, успех 90%, руда 70% (2–5 шт.), +75 XP.",
        },
    },
    "Средние": {
        "🔧 Автомеханик": {
            "pool": "work",
            "req_level": 4,
            "cd": 40,
            "xp": 110,
            "min": 950,
            "max": 1700,
            "stamina": 12,
            "chance": 86,
            "ore_chance": 0,
            "ore_min": 0,
            "ore_max": 0,
            "desc": "Ремонт авто (4 ур.). КД 40 сек, успех 86%, +110 XP.",
        },
        "💻 Фрилансер": {
            "pool": "work",
            "req_level": 6,
            "cd": 50,
            "xp": 155,
            "min": 1600,
            "max": 2800,
            "stamina": 16,
            "chance": 80,
            "ore_chance": 0,
            "ore_min": 0,
            "ore_max": 0,
            "desc": "Заказы на удалёнке (6 ур.). КД 50 сек, успех 80%, +155 XP.",
        },
    },
    "Профи": {
        "📈 Трейдер": {
            "pool": "work",
            "req_level": 8,
            "cd": 65,
            "xp": 210,
            "min": 3200,
            "max": 6000,
            "stamina": 22,
            "chance": 72,
            "ore_chance": 0,
            "ore_min": 0,
            "ore_max": 0,
            "desc": "Рынок и сделки (8 ур.). КД 65 сек, успех 72%, +210 XP.",
        },
        "🕵️ Хакер": {
            "pool": "work",
            "req_level": 10,
            "cd": 90,
            "xp": 290,
            "min": 6000,
            "max": 11500,
            "stamina": 30,
            "chance": 62,
            "ore_chance": 0,
            "ore_min": 0,
            "ore_max": 0,
            "desc": "Топовая работа для 10 уровня. КД 90 сек, успех 62%, +290 XP.",
        },
    },
}

# Стартовые бизнесы с лимитами владельцев + сохранение всех бизнесов из прошлого кода
BUSINESSES = {
    "☕ Кофейня": {"key": "coffee", "price": 15000, "hourly": 900, "currency": "rub", "limit": 5},
    "🚗 Автомойка": {"key": "carwash", "price": 50000, "hourly": 3200, "currency": "rub", "limit": 3},
    "🏨 Отель": {"key": "hotel", "price": 180000, "hourly": 12000, "currency": "rub", "limit": 2},
    "🏭 Завод": {"key": "factory", "price": 320000, "hourly": 21000, "currency": "rub", "limit": 2},
    "⛏ Лимитированный карьер": {"key": "lim_work", "price": 85, "hourly": 16000, "currency": "usd", "limit": 1},
    "🎰 Лимитированное казино": {"key": "lim_casino", "price": 100, "hourly": 25000, "currency": "usd", "limit": 1},
    "🏦 Лимитированный банк": {"key": "lim_bank", "price": 120, "hourly": 20000, "currency": "usd", "limit": 1},
    "🛒 Лимитированный маркет": {"key": "lim_market", "price": 90, "hourly": 18000, "currency": "usd", "limit": 1},
}

CRAFT_ORE_COST = 25

# (rarity, chance_pct, cd_reduction, pay_mult, sell_price)
CRAFT_RARITY_CHANCES = [
    ("Мифический", 0.01, 0.60, 2.0, 75000),
    ("Легендарный", 1.0, 0.45, 1.6, 22000),
    ("Эпический", 5.0, 0.30, 1.35, 8500),
    ("Редкий", 15.0, 0.20, 1.15, 3500),
    ("Обычный", 40.0, 0.10, 1.0, 1200),
]

JOB_CRAFT_ITEMS: dict[str, dict[str, str]] = {
    "🧹 Уборщик": {
        "Обычный": "Изношенная швабра",
        "Редкий": "Профи-пылесос",
        "Эпический": "Пароочиститель X1",
        "Легендарный": "Турбо-клинер Pro",
        "Мифический": "Квантовый клинер чистоты",
    },
    "⛏ Шахта": {
        "Обычный": "Старая кирка",
        "Редкий": "Укреплённый бур",
        "Эпический": "Отбойный молоток MK-II",
        "Легендарный": "Титан-экскаватор",
        "Мифический": "Сердце глубин (бур)",
    },
    "📦 Курьер": {
        "Обычный": "Потрёпанный рюкзак",
        "Редкий": "Термобокс курьера",
        "Эпический": "Электросамокат Swift",
        "Легендарный": "Гипер-байк доставки",
        "Мифический": "Телепорт-контейнер",
    },
    "🔧 Автомеханик": {
        "Обычный": "Набор ключей 10/12",
        "Редкий": "Пневмогайковёрт",
        "Эпический": "Диагностический сканер",
        "Легендарный": "Гаражный стенд Apex",
        "Мифический": "Нано-ремонтный модуль",
    },
    "💻 Фрилансер": {
        "Обычный": "Офисная клавиатура",
        "Редкий": "Второй монитор",
        "Эпический": "Рабочая станция Dev",
        "Легендарный": "Серверный кластер",
        "Мифический": "Нейро-ассистент кода",
    },
    "📈 Трейдер": {
        "Обычный": "Калькулятор графиков",
        "Редкий": "Трейд-терминал",
        "Эпический": "Инсайдер-сканер",
        "Легендарный": "Алгоритмический бот",
        "Мифический": "Оракул рынка",
    },
    "🕵️ Хакер": {
        "Обычный": "USB-сниффер",
        "Редкий": "Кастомная прошивка",
        "Эпический": "Zero-Day эксплойт",
        "Легендарный": "Квантовый дешифратор",
        "Мифический": "Призрак сети",
    },
}


def build_item_catalog() -> list[dict]:
    """Строит нумерованный каталог всех 35 предметов (ID 1..35) по работам и редкостям."""
    rarities_asc = ["Обычный", "Редкий", "Эпический", "Легендарный", "Мифический"]
    spec_map = {r: (ch, cd_r, mult, price) for r, ch, cd_r, mult, price in CRAFT_RARITY_CHANCES}
    catalog: list[dict] = []
    item_id = 1
    for job_name, r_map in JOB_CRAFT_ITEMS.items():
        for rar in rarities_asc:
            ch, cd_r, mult, price = spec_map[rar]
            catalog.append(
                {
                    "id": item_id,
                    "name": r_map[rar],
                    "rarity": rar,
                    "job_name": job_name,
                    "chance_pct": ch,
                    "cd_reduction": cd_r,
                    "pay_mult": mult,
                    "sell_price": price,
                }
            )
            item_id += 1
    return catalog


ITEM_CATALOG: list[dict] = build_item_catalog()
ITEM_BY_ID: dict[int, dict] = {it["id"]: it for it in ITEM_CATALOG}

STARS_PACKS = {
    "⭐ 50 Stars → 10 $": (50, 10),
    "⭐ 200 Stars → 50 $": (200, 50),
    "⭐ 500 Stars → 150 $": (500, 150),
}

USD_SHOP = {
    "⚡ +50 нач. стам. — 2 $": ("starter_energy", 2),
    "🔋 +50 стам. работ — 2 $": ("work_energy", 2),
    "💵 10 $ → 40 000 ₽": ("exchange", 10),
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
    waiting_item_equip_id = State()
    waiting_market_sell = State()
    waiting_market_buy_id = State()
    waiting_admin_self_item = State()
    waiting_admin_other_grant = State()


router = Router()


def persistent_menu_kb(user_id: int) -> ReplyKeyboardMarkup:
    rows = [
        ["💼 Работы", "🛒 Рынок"],
        ["💵 Магазин $", "🎰 Казино", "📖 Гайды"],
        ["👤 Профиль"],
    ]
    if user_id == ADMIN_ID:
        rows.append(["🛠 Админка"])
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=t) for t in row] for row in rows],
        resize_keyboard=True,
    )


def ikb(rows: list[list[tuple[str, str]]]) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=label, callback_data=data) for label, data in row]
            for row in rows
        ]
    )


def find_job(name: str):
    for cat, jobs in JOBS.items():
        if name in jobs:
            return cat, jobs[name]
    return None, None


def fmt_item_bonuses(cd_reduction: float, pay_mult: float) -> str:
    cd_pct = int(round(float(cd_reduction or 0.0) * 100))
    pay_bonus_pct = int(round((float(pay_mult or 1.0) - 1.0) * 100))
    parts = [f"-{cd_pct}% КД"]
    if pay_bonus_pct > 0:
        parts.append(f"+{pay_bonus_pct}% к выплате (x{float(pay_mult):g})")
    else:
        parts.append("+0% к выплате (x1)")
    return ", ".join(parts)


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


def roll_craft_reward() -> tuple[str, str, int, str, float, float] | None:
    r = random.uniform(0, 100)
    acc = 0.0
    for rarity, chance, cd_red, mult, sell_price in CRAFT_RARITY_CHANCES:
        acc += chance
        if r <= acc:
            job_name = random.choice(list(JOB_CRAFT_ITEMS.keys()))
            item_name = JOB_CRAFT_ITEMS[job_name][rarity]
            return item_name, rarity, sell_price, job_name, cd_red, mult
    return None


# ================== СТАРТ И ГЛАВНОЕ МЕНЮ ==================
@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext):
    await state.clear()
    u = db.get_user(message.from_user.id, message.from_user.first_name or "Игрок")
    ore = db.get_resource(message.from_user.id, "ore")
    xp_line = (
        f"⭐ Уровень: <b>{u['level']}/{db.MAX_LEVEL}</b> (МАКС)"
        if u["level"] >= db.MAX_LEVEL
        else f"⭐ Уровень: <b>{u['level']}/{db.MAX_LEVEL}</b> ({u['xp_in_level']}/{u['xp_need']} XP)"
    )
    text = (
        f"👋 Привет, <b>{u['nickname']}</b>!\n"
        f"{xp_line}\n\n"
        f"💰 Баланс: <b>{u['rub']:,} ₽</b> | <b>{u['usd']:,} $</b>\n"
        f"⚡ Нач. стамина: <b>{u['starter_stamina']}/{u['max_starter_stamina']}</b>\n"
        f"🔋 Стамина работ: <b>{u['work_stamina']}/{u['max_work_stamina']}</b>\n"
        f"🪨 Руда: <b>{ore}</b>"
    )
    await message.answer(
        text,
        reply_markup=ikb(
            [
                [("💼 Работы", "nav_works"), ("🛒 Рынок", "nav_market")],
                [("💵 Магазин $", "nav_shop"), ("🎰 Казино", "nav_casino")],
                [("📖 Гайды", "nav_guides"), ("👤 Профиль", "nav_profile")],
            ]
        ),
    )
    await message.answer("Меню готово:", reply_markup=persistent_menu_kb(message.from_user.id))


# ================== ПРОФИЛЬ -> БАНК / БИЗНЕСЫ / ИНВЕНТАРЬ ==================
def build_profile_view(user_id: int, first_name: str = "Игрок") -> tuple[str, InlineKeyboardMarkup]:
    u = db.get_user(user_id, first_name)
    bank_bal = db.calc_bank_interest(user_id)
    ore = db.get_resource(user_id, "ore")
    inv = db.get_inventory(user_id)
    bizes = db.get_user_businesses(user_id)
    biz_cash = sum(b["accrued"] for b in bizes)
    eq_items = db.get_all_equipped_items(user_id)
    lvl_line = (
        f"⭐ Уровень: <b>{u['level']}/{db.MAX_LEVEL}</b> (максимум)"
        if u["level"] >= db.MAX_LEVEL
        else f"⭐ Уровень: <b>{u['level']}/{db.MAX_LEVEL}</b> ({u['xp_in_level']}/{u['xp_need']} XP)"
    )
    text = (
        f"👤 <b>Профиль: {u['nickname']}</b>\n"
        f"{lvl_line}\n"
        f"🆔 ID: <code>{u['user_id']}</code>\n\n"
        f"💰 Рубли: <b>{u['rub']:,} ₽</b>\n"
        f"💵 Доллары: <b>{u['usd']:,} $</b>\n"
        f"🏦 Банк: <b>{bank_bal:,} ₽</b>\n"
        f"🪨 Руда: <b>{ore}</b>\n"
        f"⚡ Нач. стамина: <b>{u['starter_stamina']}/{u['max_starter_stamina']}</b>\n"
        f"🔋 Стамина работ: <b>{u['work_stamina']}/{u['max_work_stamina']}</b>\n"
        f"🔥 Серия бонусов: <b>{u['daily_streak']} дн.</b>\n\n"
        f"🎒 Предметов: <b>{len(inv)}</b> | Экипировано: <b>{len(eq_items)}</b>\n"
        f"🏢 Бизнесов: <b>{len(bizes)}</b> (в кассе: <b>{biz_cash:,} ₽</b>)"
    )
    markup = ikb(
        [
            [("🏦 Банк", "nav_bank"), ("🏢 Бизнесы", "nav_biz")],
            [("🎒 Инвентарь", "nav_inv"), ("🎁 Бонус дня", "act_daily")],
            [("✏️ Сменить ник", "act_nick")],
        ]
    )
    return text, markup


@router.message(F.text == "👤 Профиль")
async def profile_msg(message: Message, state: FSMContext):
    await state.clear()
    txt, markup = build_profile_view(message.from_user.id, message.from_user.first_name or "Игрок")
    await message.answer(txt, reply_markup=markup)


@router.callback_query(F.data == "nav_profile")
async def profile_cb(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    txt, markup = build_profile_view(callback.from_user.id, callback.from_user.first_name or "Игрок")
    await callback.message.answer(txt, reply_markup=markup)
    await callback.answer()


@router.callback_query(F.data == "nav_inv")
async def inv_cb(callback: CallbackQuery):
    inv = db.get_inventory(callback.from_user.id)
    eq = db.get_all_equipped_items(callback.from_user.id)
    eq_txt = ""
    if eq:
        eq_lines = [
            f"• <b>{x['job_name']}</b>: {x['item_name']} ({x['rarity']}) [{fmt_item_bonuses(x['cd_reduction'], x['pay_mult'])}]"
            for x in eq
        ]
        eq_txt = "🛡 <b>Экипировано на работах:</b>\n" + "\n".join(eq_lines) + "\n\n"

    if not inv:
        inv_txt = "🎒 Инвентарь пуст."
    else:
        lines = [
            f"• ID <code>{i['id']}</code> | <b>{i['name']}</b> ({i['rarity']}) → <i>{i['job_name']}</i> "
            f"[{fmt_item_bonuses(i['cd_reduction'], i['pay_mult'])}] | прод. {i['sell_price']:,} ₽"
            for i in inv[:20]
        ]
        inv_txt = "🎒 <b>Твой инвентарь:</b>\n\n" + "\n".join(lines)

    await callback.message.answer(
        eq_txt + inv_txt,
        reply_markup=ikb(
            [
                [("🛡 Экипировать", "act_equip_item"), ("🛒 Рынок", "nav_market")],
                [("👤 Профиль", "nav_profile")],
            ]
        ),
    )
    await callback.answer()


@router.callback_query(F.data == "act_equip_item")
async def equip_item_cb(callback: CallbackQuery, state: FSMContext):
    inv = db.get_inventory(callback.from_user.id)
    if not inv:
        await callback.answer("Инвентарь пуст", show_alert=True)
        return
    await state.set_state(BotStates.waiting_item_equip_id)
    await callback.message.answer("Введи <b>ID предмета</b> из инвентаря, чтобы надеть его на работу:")
    await callback.answer()


@router.message(BotStates.waiting_item_equip_id)
async def equip_item_finish(message: Message, state: FSMContext):
    if not (message.text or "").strip().isdigit():
        await message.answer("Введи числовой ID предмета.")
        return
    ok, msg = db.equip_item(message.from_user.id, int(message.text.strip()))
    await state.clear()
    await message.answer(
        ("✅ " if ok else "❌ ") + msg,
        reply_markup=ikb([[("🎒 Инвентарь", "nav_inv"), ("💼 Работы", "nav_works")]]),
    )


@router.callback_query(F.data == "act_daily")
async def daily_cb(callback: CallbackQuery):
    u = db.get_user(callback.from_user.id)
    real_now = _t.time()
    diff = real_now - (u["last_daily_ts"] or 0)
    if u["last_daily_ts"] and diff < 86400:
        left_h = int((86400 - diff) // 3600)
        left_m = int(((86400 - diff) % 3600) // 60)
        await callback.answer(f"Бонус будет через {left_h} ч {left_m} мин", show_alert=True)
        return

    streak = (u["daily_streak"] + 1) if (u["last_daily_ts"] and diff <= 172800) else 1
    reward = 1000 + streak * 500
    db.update_user(callback.from_user.id, rub=u["rub"] + reward, daily_streak=streak, last_daily_ts=real_now)
    await callback.message.answer(
        f"🎁 <b>Ежедневный бонус!</b>\nСерия: <b>{streak} дн.</b>\nНачислено: <b>+{reward:,} ₽</b>!",
        reply_markup=ikb([[("👤 Профиль", "nav_profile")]]),
    )
    await callback.answer()


@router.callback_query(F.data == "act_nick")
async def nick_cb(callback: CallbackQuery, state: FSMContext):
    u = db.get_user(callback.from_user.id)
    diff = _t.time() - (u["last_nick_ts"] or 0)
    if u["last_nick_ts"] > 0 and diff < 15 * 86400:
        days_left = int((15 * 86400 - diff) // 86400) + 1
        await callback.answer(f"Смена ника доступна раз в 15 дней (осталось {days_left} дн.)", show_alert=True)
        return
    await state.set_state(BotStates.waiting_nick)
    await callback.message.answer("Введи новый ник (до 20 символов):")
    await callback.answer()


@router.message(BotStates.waiting_nick)
async def nick_finish(message: Message, state: FSMContext):
    nick = (message.text or "").strip()[:20]
    if len(nick) < 2:
        await message.answer("Ник слишком короткий.")
        return
    db.update_user(message.from_user.id, nickname=nick, last_nick_ts=_t.time())
    await state.clear()
    await message.answer(f"✅ Ник изменён на <b>{nick}</b>!", reply_markup=ikb([[("👤 Профиль", "nav_profile")]]))


# ================== БИЗНЕСЫ ==================
def build_biz_view(user_id: int) -> tuple[str, InlineKeyboardMarkup]:
    bizes = db.get_user_businesses(user_id)
    total_accrued = sum(b["accrued"] for b in bizes)
    lines = []
    buttons: list[list[tuple[str, str]]] = [[("💰 Снять кассу", "biz_collect")]]
    for title, b in BUSINESSES.items():
        cur = "₽" if b["currency"] == "rub" else "$"
        owners = db.count_business_owners(b["key"])
        lim = f" [{owners}/{b['limit']}]" if b["limit"] else ""
        lines.append(f"• <b>{title}</b>{lim} — {b['price']:,} {cur} | +{b['hourly']:,} ₽/ч")
        buttons.append([(f"{title}{lim}", f"biz_buy:{b['key']}")])
    buttons.append([("👤 Профиль", "nav_profile")])

    text = (
        f"🏢 <b>Бизнесы</b>\n"
        f"Твоих бизнесов: <b>{len(bizes)}</b> | В кассе: <b>{total_accrued:,} ₽</b>\n"
        f"<i>Лимитированные бизнесы за $ получают часть оборота (работы, казино, банк, рынок).</i>\n\n"
        + "\n".join(lines)
    )
    return text, ikb(buttons)


@router.callback_query(F.data == "nav_biz")
async def biz_cb(callback: CallbackQuery):
    txt, markup = build_biz_view(callback.from_user.id)
    await callback.message.answer(txt, reply_markup=markup)
    await callback.answer()


@router.callback_query(F.data == "biz_collect")
async def biz_collect_cb(callback: CallbackQuery):
    collected = db.collect_businesses(callback.from_user.id)
    msg = f"✅ Снято с кассы бизнесов: <b>+{collected:,} ₽</b>!" if collected > 0 else "Касса пока пуста."
    await callback.message.answer(msg, reply_markup=ikb([[("🏢 Бизнесы", "nav_biz"), ("👤 Профиль", "nav_profile")]]))
    await callback.answer()


@router.callback_query(F.data.startswith("biz_buy:"))
async def biz_buy_cb(callback: CallbackQuery):
    b_key = callback.data.split(":", 1)[1]
    found = next(((t, cfg) for t, cfg in BUSINESSES.items() if cfg["key"] == b_key), None)
    if not found:
        await callback.answer("Бизнес не найден", show_alert=True)
        return
    title, b = found
    ok, msg = db.buy_business(
        callback.from_user.id, b["key"], title, b["price"], b["hourly"], b["currency"], b["limit"]
    )
    await callback.message.answer(
        ("✅ " if ok else "❌ ") + msg,
        reply_markup=ikb([[("🏢 Бизнесы", "nav_biz"), ("👤 Профиль", "nav_profile")]]),
    )
    await callback.answer()


# ================== БАНК ==================
def build_bank_view(user_id: int) -> tuple[str, InlineKeyboardMarkup]:
    bank_bal = db.calc_bank_interest(user_id)
    u = db.get_user(user_id)
    text = (
        f"🏦 <b>Банк</b>\n\n"
        f"💳 На счёте: <b>{bank_bal:,} ₽</b>\n"
        f"💰 На руках: <b>{u['rub']:,} ₽</b>\n\n"
        f"📌 Ставка: <b>+3% каждые 24 часа</b>\n"
        f"📌 Комиссия: пополнение <b>5%</b>, снятие <b>2%</b>"
    )
    markup = ikb(
        [
            [("📥 Положить", "bank_dep"), ("📤 Снять", "bank_wd")],
            [("👤 Профиль", "nav_profile")],
        ]
    )
    return text, markup


@router.callback_query(F.data == "nav_bank")
async def bank_cb(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    txt, markup = build_bank_view(callback.from_user.id)
    await callback.message.answer(txt, reply_markup=markup)
    await callback.answer()


@router.callback_query(F.data == "bank_dep")
async def bank_dep_cb(callback: CallbackQuery, state: FSMContext):
    await state.set_state(BotStates.waiting_bank_dep)
    await callback.message.answer("Введи сумму в рублях для пополнения (комиссия 5%):")
    await callback.answer()


@router.message(BotStates.waiting_bank_dep)
async def bank_dep_finish(message: Message, state: FSMContext):
    if not (message.text or "").strip().isdigit():
        await message.answer("Введи число.")
        return
    amount = int(message.text.strip())
    u = db.get_user(message.from_user.id)
    if amount < 100 or amount > u["rub"]:
        await state.clear()
        await message.answer("Неверная сумма или не хватает рублей.", reply_markup=ikb([[("🏦 Банк", "nav_bank")]]))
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
        reply_markup=ikb([[("🏦 Банк", "nav_bank"), ("👤 Профиль", "nav_profile")]]),
    )


@router.callback_query(F.data == "bank_wd")
async def bank_wd_cb(callback: CallbackQuery, state: FSMContext):
    await state.set_state(BotStates.waiting_bank_wd)
    await callback.message.answer("Введи сумму для снятия (комиссия 2%):")
    await callback.answer()


@router.message(BotStates.waiting_bank_wd)
async def bank_wd_finish(message: Message, state: FSMContext):
    if not (message.text or "").strip().isdigit():
        await message.answer("Введи число.")
        return
    amount = int(message.text.strip())
    bank_bal = db.calc_bank_interest(message.from_user.id)
    if amount < 100 or amount > bank_bal:
        await state.clear()
        await message.answer("Неверная сумма или недостаточно средств в банке.", reply_markup=ikb([[("🏦 Банк", "nav_bank")]]))
        return
    fee = int(amount * 0.02)
    net = amount - fee
    u = db.get_user(message.from_user.id)
    db.update_user(message.from_user.id, rub=u["rub"] + net, bank=bank_bal - amount)
    db.credit_limited_business("lim_bank", fee)
    await state.clear()
    await message.answer(
        f"✅ Выдано на руки: <b>{net:,} ₽</b> (комиссия {fee:,} ₽).",
        reply_markup=ikb([[("🏦 Банк", "nav_bank"), ("👤 Профиль", "nav_profile")]]),
    )


# ================== РЫНОК ==================
def build_market_view(user_id: int) -> tuple[str, InlineKeyboardMarkup]:
    u = db.get_user(user_id)
    ore = db.get_resource(user_id, "ore")
    lots = db.get_market_listings(10)
    lots_txt = (
        "\n".join(f"• Лот <code>#{l['id']}</code>: <b>{l['item_name']}</b> ({l['rarity']}) — <b>{l['price']:,} ₽</b>" for l in lots)
        if lots
        else "Пока активных лотов нет."
    )
    txt = (
        f"🛒 <b>Рынок предметов</b> (комиссия продажи 5%)\n"
        f"💰 Баланс: <b>{u['rub']:,} ₽</b> | <b>{u['usd']:,} $</b> | 🪨 Руда: <b>{ore}</b>\n\n{lots_txt}"
    )
    markup = ikb(
        [
            [("💰 Скупщику", "mkt_npc_sell"), ("📤 Выставить", "mkt_list")],
            [("🛍 Купить лот", "mkt_buy"), ("🎒 Инвентарь", "nav_inv")],
        ]
    )
    return txt, markup


@router.message(F.text == "🛒 Рынок")
async def market_msg(message: Message, state: FSMContext):
    await state.clear()
    txt, markup = build_market_view(message.from_user.id)
    await message.answer(txt, reply_markup=markup)


@router.callback_query(F.data == "nav_market")
async def market_cb(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    txt, markup = build_market_view(callback.from_user.id)
    await callback.message.answer(txt, reply_markup=markup)
    await callback.answer()


@router.callback_query(F.data == "mkt_npc_sell")
async def npc_sell_cb(callback: CallbackQuery, state: FSMContext):
    inv = db.get_inventory(callback.from_user.id)
    if not inv:
        await callback.answer("Инвентарь пуст", show_alert=True)
        return
    items_txt = "\n".join(f"• ID <code>{i['id']}</code>: <b>{i['name']}</b> — {i['sell_price']:,} ₽" for i in inv[:15])
    await state.set_state(BotStates.waiting_npc_sell_id)
    await callback.message.answer(f"Введи <b>ID предмета</b> для продажи:\n\n{items_txt}")
    await callback.answer()


@router.message(BotStates.waiting_npc_sell_id)
async def npc_sell_finish(message: Message, state: FSMContext):
    if not (message.text or "").strip().isdigit():
        await message.answer("Нужен числовой ID.")
        return
    ok, price, name = db.sell_item_npc(message.from_user.id, int(message.text.strip()))
    await state.clear()
    msg = f"✅ Продано <b>{name}</b> за <b>+{price:,} ₽</b>!" if ok else "❌ Предмет не найден."
    await message.answer(msg, reply_markup=ikb([[("🛒 Рынок", "nav_market")]]))


@router.callback_query(F.data == "mkt_list")
async def market_list_cb(callback: CallbackQuery, state: FSMContext):
    inv = db.get_inventory(callback.from_user.id)
    if not inv:
        await callback.answer("Инвентарь пуст", show_alert=True)
        return
    items_txt = "\n".join(f"• ID <code>{i['id']}</code>: <b>{i['name']}</b> ({i['rarity']})" for i in inv[:15])
    await state.set_state(BotStates.waiting_market_sell)
    await callback.message.answer(f"Отправь <code>ID ЦЕНА</code> (например <code>3 5000</code>):\n\n{items_txt}")
    await callback.answer()


@router.message(BotStates.waiting_market_sell)
async def market_sell_finish(message: Message, state: FSMContext):
    parts = (message.text or "").split()
    if len(parts) != 2 or not parts[0].isdigit() or not parts[1].isdigit():
        await message.answer("Формат: <code>ID ЦЕНА</code>.")
        return
    ok, msg = db.list_item_market(message.from_user.id, int(parts[0]), int(parts[1]))
    await state.clear()
    await message.answer(("✅ " if ok else "❌ ") + msg, reply_markup=ikb([[("🛒 Рынок", "nav_market")]]))


@router.callback_query(F.data == "mkt_buy")
async def market_buy_cb(callback: CallbackQuery, state: FSMContext):
    await state.set_state(BotStates.waiting_market_buy_id)
    await callback.message.answer("Введи номер лота:")
    await callback.answer()


@router.message(BotStates.waiting_market_buy_id)
async def market_buy_finish(message: Message, state: FSMContext):
    if not (message.text or "").strip().isdigit():
        await message.answer("Введи номер лота числом.")
        return
    ok, msg = db.buy_market_listing(message.from_user.id, int(message.text.strip()))
    await state.clear()
    await message.answer(("✅ " if ok else "❌ ") + msg, reply_markup=ikb([[("🛒 Рынок", "nav_market")]]))


# ================== РАБОТЫ + УРОВНИ + КД + КРАФТ ==================
def build_works_menu(user_id: int) -> tuple[str, InlineKeyboardMarkup]:
    u = db.get_user(user_id)
    ore = db.get_resource(user_id, "ore")
    lvl_info = (
        f"⭐ Уровень: <b>{u['level']}/{db.MAX_LEVEL}</b> (максимум)"
        if u["level"] >= db.MAX_LEVEL
        else f"⭐ Уровень: <b>{u['level']}/{db.MAX_LEVEL}</b> ({u['xp_in_level']}/{u['xp_need']} XP)"
    )
    txt = (
        f"💼 <b>Работы и Крафт</b>\n"
        f"{lvl_info}\n"
        f"⚡ Нач. стамина: <b>{u['starter_stamina']}/{u['max_starter_stamina']}</b> | "
        f"🔋 Стамина работ: <b>{u['work_stamina']}/{u['max_work_stamina']}</b>\n"
        f"🪨 Руда: <b>{ore}</b>"
    )
    markup = ikb(
        [
            [("🟢 Начальные", "w_cat:Начальные"), ("🟡 Средние", "w_cat:Средние")],
            [("🔴 Профи", "w_cat:Профи"), (f"🔨 Крафт ({CRAFT_ORE_COST} руды)", "nav_craft")],
        ]
    )
    return txt, markup


@router.message(F.text == "💼 Работы")
async def works_msg(message: Message, state: FSMContext):
    await state.clear()
    txt, markup = build_works_menu(message.from_user.id)
    await message.answer(txt, reply_markup=markup)


@router.callback_query(F.data == "nav_works")
async def works_cb(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    txt, markup = build_works_menu(callback.from_user.id)
    await callback.message.answer(txt, reply_markup=markup)
    await callback.answer()


@router.callback_query(F.data.startswith("w_cat:"))
async def works_cat_cb(callback: CallbackQuery):
    cat = callback.data.split(":", 1)[1]
    u = db.get_user(callback.from_user.id)
    jobs = JOBS.get(cat, {})
    rows: list[list[tuple[str, str]]] = []
    lines = []
    for j_name, info in jobs.items():
        lock = f"🔒 {info['req_level']} ур." if u["level"] < info["req_level"] else f"✅ {info['req_level']} ур."
        eq = db.get_equipped_job_item(callback.from_user.id, j_name)
        eff_cd = max(1, int(round(info["cd"] * (1.0 - (eq["cd_reduction"] if eq else 0.0)))))
        cd_left = db.get_job_cd_left(callback.from_user.id, j_name)
        cd_str = f"КД {cd_left}с" if cd_left > 0 else f"КД {eff_cd}с"
        eq_tag = f" | 🛡 {eq['rarity']}" if eq else ""
        lines.append(f"• <b>{j_name}</b> — {lock} | {cd_str} | +{info['xp']} XP{eq_tag}")
        rows.append([(f"{j_name} ({lock})", f"w_card:{j_name}")])
    rows.append([(f"🔨 Крафт ({CRAFT_ORE_COST} руды)", "nav_craft"), ("⬅️ Назад", "nav_works")])
    await callback.message.answer(
        f"💼 <b>{cat} работы</b> (уровень: <b>{u['level']}</b>)\n\n" + "\n".join(lines),
        reply_markup=ikb(rows),
    )
    await callback.answer()


def build_job_card(user_id: int, job_name: str) -> tuple[str, InlineKeyboardMarkup] | None:
    cat, info = find_job(job_name)
    if not info:
        return None
    u = db.get_user(user_id)
    eq = db.get_equipped_job_item(user_id, job_name)
    cd_red = float(eq["cd_reduction"]) if eq else 0.0
    pay_mult = float(eq["pay_mult"]) if eq else 1.0

    eff_cd = max(1, int(round(info["cd"] * (1.0 - cd_red))))
    eff_min = int(round(info["min"] * pay_mult))
    eff_max = int(round(info["max"] * pay_mult))

    cd_left = db.get_job_cd_left(user_id, job_name)
    st_cur = u["starter_stamina"] if info["pool"] == "starter" else u["work_stamina"]
    st_max = u["max_starter_stamina"] if info["pool"] == "starter" else u["max_work_stamina"]
    st_label = "Начальная стамина" if info["pool"] == "starter" else "Стамина работ"
    ore_line = (
        f"🪨 Руда: шанс <b>{info['ore_chance']}%</b> (+{info['ore_min']}–{info['ore_max']} шт.)\n"
        if info["ore_chance"] > 0
        else "🪨 Руда: <b>0%</b> (не добывается)\n"
    )
    cd_line = f"⏳ Осталось КД: <b>{cd_left} сек.</b>" if cd_left > 0 else f"⏱ Кулдаун: <b>{eff_cd} сек.</b> (база {info['cd']}с)"
    eq_line = (
        f"🛡 Предмет: <b>{eq['item_name']}</b> ({eq['rarity']}) — {fmt_item_bonuses(cd_red, pay_mult)}\n"
        if eq
        else "🛡 Предмет на работу: <i>не экипирован</i>\n"
    )
    txt = (
        f"📋 <b>{job_name}</b> ({cat})\n"
        f"<i>{info['desc']}</i>\n\n"
        f"⭐ Требуемый уровень: <b>{info['req_level']}</b> (у тебя <b>{u['level']}</b>)\n"
        f"💵 Выплата: <b>{eff_min:,} – {eff_max:,} ₽</b>\n"
        f"{eq_line}"
        f"✨ Опыт: <b>+{info['xp']} XP</b>\n"
        f"{ore_line}"
        f"⚡ {st_label}: <b>{info['stamina']}</b> (у тебя {st_cur}/{st_max})\n"
        f"🎯 Шанс успеха: <b>{info['chance']}%</b>\n"
        f"{cd_line}"
    )
    markup = ikb(
        [
            [("✅ Работать", f"w_work:{job_name}"), ("🔄 Обновить", f"w_card:{job_name}")],
            [("⬅️ Назад", f"w_cat:{cat}"), ("💼 К работам", "nav_works")],
        ]
    )
    return txt, markup


@router.callback_query(F.data.startswith("w_card:"))
async def job_card_cb(callback: CallbackQuery):
    j_name = callback.data.split(":", 1)[1]
    res = build_job_card(callback.from_user.id, j_name)
    if not res:
        await callback.answer("Работа не найдена", show_alert=True)
        return
    txt, markup = res
    await callback.message.answer(txt, reply_markup=markup)
    await callback.answer()


@router.callback_query(F.data.startswith("w_work:"))
async def do_work_cb(callback: CallbackQuery):
    j_name = callback.data.split(":", 1)[1]
    cat, info = find_job(j_name)
    if not info:
        await callback.answer("Работа не найдена", show_alert=True)
        return

    u = db.get_user(callback.from_user.id)
    if u["level"] < info["req_level"]:
        await callback.answer(f"Нужен {info['req_level']} уровень (у тебя {u['level']})", show_alert=True)
        return

    cd_left = db.get_job_cd_left(callback.from_user.id, j_name)
    if cd_left > 0:
        await callback.answer(f"Кулдаун! Подожди ещё {cd_left} сек.", show_alert=True)
        return

    if not db.spend_stamina(callback.from_user.id, info["pool"], info["stamina"]):
        await callback.answer("Не хватает стамины!", show_alert=True)
        return

    eq = db.get_equipped_job_item(callback.from_user.id, j_name)
    cd_red = float(eq["cd_reduction"]) if eq else 0.0
    pay_mult = float(eq["pay_mult"]) if eq else 1.0
    eff_cd = max(1, int(round(info["cd"] * (1.0 - cd_red))))
    db.set_job_cd(callback.from_user.id, j_name, eff_cd)

    lines = []
    if random.randint(1, 100) <= info["chance"]:
        base_pay = random.randint(info["min"], info["max"])
        pay = int(round(base_pay * pay_mult))
        db.add_balance(callback.from_user.id, rub=pay)
        db.credit_limited_business("lim_work", max(10, pay // 20))
        pay_bonus_pct = int(round((pay_mult - 1.0) * 100))
        mult_note = f" (+{pay_bonus_pct}%)" if pay_bonus_pct > 0 else ""
        lines.append(f"✅ Оплата: <b>+{pay:,} ₽</b>{mult_note}")
    else:
        lines.append("❌ Основную оплату получить не удалось.")

    if info["ore_chance"] > 0 and random.randint(1, 100) <= info["ore_chance"]:
        ore_got = random.randint(info["ore_min"], info["ore_max"])
        db.add_resource(callback.from_user.id, "ore", ore_got)
        lines.append(f"🪨 Добыто руды: <b>+{ore_got} шт.</b>")

    new_lvl, leveled_up = db.add_xp(callback.from_user.id, info["xp"])
    lines.append(f"✨ Получено опыта: <b>+{info['xp']} XP</b>")
    if leveled_up:
        lines.append(f"🎉 <b>НОВЫЙ УРОВЕНЬ! Теперь у тебя {new_lvl} уровень!</b>")

    u2 = db.get_user(callback.from_user.id)
    ore_total = db.get_resource(callback.from_user.id, "ore")
    txt = (
        f"🛠 <b>{j_name}</b> (КД {eff_cd} сек.)\n"
        + "\n".join(lines)
        + f"\n\n💰 Баланс: <b>{u2['rub']:,} ₽</b> | 🪨 Руда: <b>{ore_total}</b>\n"
        f"⭐ Уровень: <b>{u2['level']}/{db.MAX_LEVEL}</b> | "
        f"⚡ Нач. стам.: <b>{u2['starter_stamina']}/{u2['max_starter_stamina']}</b> | "
        f"🔋 Стам. работ: <b>{u2['work_stamina']}/{u2['max_work_stamina']}</b>"
    )
    await callback.message.answer(
        txt,
        reply_markup=ikb(
            [
                [("🔄 Карточка", f"w_card:{j_name}"), ("⬅️ Список", f"w_cat:{cat}")],
                [("💼 К работам", "nav_works")],
            ]
        ),
    )
    await callback.answer()


# ---------- КРАФТ ЗА РУДУ ----------
def build_craft_view(user_id: int) -> tuple[str, InlineKeyboardMarkup]:
    ore = db.get_resource(user_id, "ore")
    chances_lines = []
    for rarity, chance, cd_red, mult, sell_price in CRAFT_RARITY_CHANCES:
        cd_p = int(round(cd_red * 100))
        pay_p = int(round((mult - 1.0) * 100))
        bonus_str = f"-{cd_p}% КД, +{pay_p}% выплата (x{mult:g})" if pay_p > 0 else f"-{cd_p}% КД, +0% выплата (x1)"
        chances_lines.append(
            f"• <b>{rarity}</b> — шанс <b>{chance:g}%</b> | {bonus_str} | скупщик: {sell_price:,} ₽"
        )
    chances_lines.append("• <b>Пусто / сгорание руды</b> — шанс <b>38.99%</b> (предмет не падает, руда сгорает)")

    txt = (
        f"🔨 <b>Крафт предметов на работы</b>\n"
        f"Стоимость попытки: <b>{CRAFT_ORE_COST} 🪨 руды</b> (у тебя <b>{ore}</b>)\n"
        f"Всего в пуле <b>35 предметов</b> (7 работ × 5 редкостей).\n\n"
        + "\n".join(chances_lines)
    )
    markup = ikb(
        [
            [(f"⚒ Скрафтить ({CRAFT_ORE_COST} руды)", "craft_do")],
            [("🎒 Инвентарь", "nav_inv"), ("💼 К работам", "nav_works")],
        ]
    )
    return txt, markup


@router.callback_query(F.data == "nav_craft")
async def craft_cb(callback: CallbackQuery):
    txt, markup = build_craft_view(callback.from_user.id)
    await callback.message.answer(txt, reply_markup=markup)
    await callback.answer()


@router.callback_query(F.data == "craft_do")
async def do_craft_cb(callback: CallbackQuery):
    ore = db.get_resource(callback.from_user.id, "ore")
    if ore < CRAFT_ORE_COST:
        await callback.answer(f"Нужно {CRAFT_ORE_COST} руды, у тебя {ore}", show_alert=True)
        return

    db.add_resource(callback.from_user.id, "ore", -CRAFT_ORE_COST)
    reward = roll_craft_reward()
    ore_left = db.get_resource(callback.from_user.id, "ore")

    if not reward:
        await callback.message.answer(
            f"💨 <b>Неудача при крафте</b> — предмет не выпал, <b>{CRAFT_ORE_COST} руды</b> сгорело.\n"
            f"🪨 Осталось руды: <b>{ore_left}</b>",
            reply_markup=ikb(
                [
                    [(f"⚒ Ещё ({CRAFT_ORE_COST} руды)", "craft_do"), ("💼 К работам", "nav_works")],
                ]
            ),
        )
        await callback.answer()
        return

    item_name, rarity, sell_price, job_name, cd_red, pay_mult = reward
    db.add_item(callback.from_user.id, item_name, rarity, sell_price, job_name, cd_red, pay_mult)
    db.add_xp(callback.from_user.id, 60)

    await callback.message.answer(
        f"🎉 Выпал предмет: <b>{item_name}</b> (<b>{rarity}</b>)\n"
        f"💼 Для работы: <b>{job_name}</b>\n"
        f"⚡ Бонус: <b>{fmt_item_bonuses(cd_red, pay_mult)}</b>\n"
        f"💵 Продажа скупщику: <b>{sell_price:,} ₽</b> | +60 XP\n"
        f"🪨 Осталось руды: <b>{ore_left}</b>\n\n"
        f"Надень его в <b>Инвентаре</b>, чтобы бонус заработал!",
        reply_markup=ikb(
            [
                [("🎒 В инвентарь", "nav_inv"), (f"⚒ Ещё ({CRAFT_ORE_COST} руды)", "craft_do")],
                [("💼 К работам", "nav_works")],
            ]
        ),
    )
    await callback.answer()


# ================== КАЗИНО ==================
def build_casino_view(user_id: int) -> tuple[str, InlineKeyboardMarkup]:
    u = db.get_user(user_id)
    txt = (
        f"🎰 <b>Казино</b>\n"
        f"💰 Баланс: <b>{u['rub']:,} ₽</b>\n\n"
        f"• <b>🎲 Кости</b> — PvP-комнаты от 2 до 5 игроков.\n"
        f"• <b>🃏 Блэкджек</b> — игра против дилера (блэкджек 21 платит x2.5, победа x2, ничья x1)."
    )
    markup = ikb([[("🎲 Кости (2–5)", "nav_dice"), ("🃏 Блэкджек", "nav_bj")]])
    return txt, markup


@router.message(F.text == "🎰 Казино")
async def casino_msg(message: Message, state: FSMContext):
    await state.clear()
    txt, markup = build_casino_view(message.from_user.id)
    await message.answer(txt, reply_markup=markup)


@router.callback_query(F.data == "nav_casino")
async def casino_cb(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    txt, markup = build_casino_view(callback.from_user.id)
    await callback.message.answer(txt, reply_markup=markup)
    await callback.answer()


# ---------- КОСТИ (2–5 ИГРОКОВ) ----------
def build_dice_rooms_view() -> tuple[str, InlineKeyboardMarkup]:
    rooms = db.get_dice_rooms(10)
    if rooms:
        rooms_txt = "\n".join(
            f"• Комната <code>#{r['id']}</code> ({r['players_count']}/{r['max_players']} игроков) — "
            f"<b>{r['creator_name']}</b> | ставка <b>{r['bet']:,} ₽</b>"
            for r in rooms
        )
    else:
        rooms_txt = "Открытых комнат пока нет."
    txt = f"🎲 <b>Кости (от 2 до 5 игроков в комнате)</b>\n\n{rooms_txt}"
    markup = ikb(
        [
            [("➕ Создать", "dice_create"), ("🎯 Войти по ID", "dice_join")],
            [("🔄 Обновить", "nav_dice"), ("🎰 В казино", "nav_casino")],
        ]
    )
    return txt, markup


@router.callback_query(F.data == "nav_dice")
async def dice_rooms_cb(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    txt, markup = build_dice_rooms_view()
    await callback.message.answer(txt, reply_markup=markup)
    await callback.answer()


@router.callback_query(F.data == "dice_create")
async def dice_create_cb(callback: CallbackQuery, state: FSMContext):
    u = db.get_user(callback.from_user.id)
    await state.set_state(BotStates.waiting_dice_bet)
    await callback.message.answer(f"Введи ставку для комнаты (баланс: <b>{u['rub']:,} ₽</b>, мин. 100 ₽):")
    await callback.answer()


@router.message(BotStates.waiting_dice_bet)
async def dice_create_bet(message: Message, state: FSMContext):
    if not (message.text or "").strip().isdigit():
        await message.answer("Введи ставку числом.")
        return
    bet = int(message.text.strip())
    u = db.get_user(message.from_user.id, message.from_user.first_name or "Игрок")
    if bet < 100 or bet > u["rub"]:
        await state.clear()
        await message.answer("Ставка от 100 ₽ и не больше баланса.", reply_markup=ikb([[("🎲 Кости", "nav_dice")]]))
        return

    await state.update_data(dice_bet=bet)
    await state.set_state(BotStates.waiting_dice_players)
    await message.answer("Сколько игроков будет в комнате? Введи число от <b>2</b> до <b>5</b>:")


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
        await message.answer("Не хватает средств для ставки.", reply_markup=ikb([[("🎲 Кости", "nav_dice")]]))
        return

    db.add_balance(message.from_user.id, rub=-bet)
    room_id = db.create_dice_room(message.from_user.id, u["nickname"], bet, max_p)
    await state.clear()
    await message.answer(
        f"✅ Комната <code>#{room_id}</code> создана!\n"
        f"Ставка: <b>{bet:,} ₽</b> | Игроков: <b>1/{max_p}</b>.",
        reply_markup=ikb(
            [
                [("🎲 Бросить", f"dice_roll:{room_id}"), ("🔄 Обновить", f"dice_view:{room_id}")],
                [("🎲 К комнатам", "nav_dice")],
            ]
        ),
    )


@router.callback_query(F.data == "dice_join")
async def dice_join_cb(callback: CallbackQuery, state: FSMContext):
    await state.set_state(BotStates.waiting_dice_join_id)
    await callback.message.answer("Введи ID комнаты:")
    await callback.answer()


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
        await message.answer("Комната не найдена.", reply_markup=ikb([[("🎲 Кости", "nav_dice")]]))
        return
    if any(p["user_id"] == message.from_user.id for p in players):
        await state.clear()
        await message.answer(
            f"Ты уже в комнате <code>#{room_id}</code>.",
            reply_markup=ikb([[("🎲 Бросить", f"dice_roll:{room_id}")]]),
        )
        return
    if len(players) >= room["max_players"]:
        await state.clear()
        await message.answer("Комната уже заполнена.", reply_markup=ikb([[("🎲 Кости", "nav_dice")]]))
        return
    if joiner["rub"] < room["bet"]:
        await state.clear()
        await message.answer(f"Нужно <b>{room['bet']:,} ₽</b> для входа.", reply_markup=ikb([[("🎲 Кости", "nav_dice")]]))
        return

    db.add_balance(message.from_user.id, rub=-room["bet"])
    ok, _, updated = db.join_dice_room(room_id, message.from_user.id, joiner["nickname"])
    await state.clear()
    if not ok:
        db.add_balance(message.from_user.id, rub=room["bet"])
        await message.answer("Не удалось войти в комнату.", reply_markup=ikb([[("🎲 Кости", "nav_dice")]]))
        return

    await message.answer(
        f"✅ Ты вошёл в комнату <code>#{room_id}</code> ({len(updated)}/{room['max_players']} игроков, ставка {room['bet']:,} ₽).",
        reply_markup=ikb(
            [
                [("🎲 Бросить", f"dice_roll:{room_id}"), ("🔄 Обновить", f"dice_view:{room_id}")],
                [("🎲 К комнатам", "nav_dice")],
            ]
        ),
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
            reply_markup=ikb(
                [
                    [("🎲 Бросить", f"dice_roll:{room_id}"), ("🔄 Обновить", f"dice_view:{room_id}")],
                    [("🎲 К комнатам", "nav_dice")],
                ]
            ),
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
        db.credit_limited_business("lim_casino", max(10, pot // 25))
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
            await bot.send_message(p["user_id"], final_msg, reply_markup=ikb([[("🎲 Кости", "nav_dice"), ("🎰 Казино", "nav_casino")]]))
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
        reply_markup=ikb(
            [
                [("🎲 Бросить", f"dice_roll:{room_id}"), ("🔄 Обновить", f"dice_view:{room_id}")],
                [("🎲 К комнатам", "nav_dice")],
            ]
        ),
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


# ---------- БЛЭКДЖЕК ----------
@router.callback_query(F.data == "nav_bj")
async def bj_start_cb(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    u = db.get_user(callback.from_user.id)
    await state.set_state(BotStates.waiting_bj_bet)
    await callback.message.answer(
        f"🃏 <b>Блэкджек против дилера</b>\n"
        f"Набери ближе к 21, не перебрав. Баланс: <b>{u['rub']:,} ₽</b>.\n\nВведи ставку числом:",
        reply_markup=ikb([[("🎰 В казино", "nav_casino")]]),
    )
    await callback.answer()


@router.message(BotStates.waiting_bj_bet)
async def bj_deal(message: Message, state: FSMContext):
    txt = (message.text or "").strip()
    if not txt.isdigit():
        await message.answer("Введи ставку числом (например, <code>1000</code>).")
        return

    bet = int(txt)
    u = db.get_user(message.from_user.id)
    if bet < 100 or bet > u["rub"]:
        await state.clear()
        await message.answer("Ставка от 100 ₽ и не больше баланса.", reply_markup=ikb([[("🃏 Блэкджек", "nav_bj"), ("🎰 Казино", "nav_casino")]]))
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
            reply_markup=ikb([[("🃏 Сыграть ещё", "nav_bj"), ("🎰 Казино", "nav_casino")]]),
        )
        return

    await state.set_state(BotStates.waiting_bj_turn)
    await state.update_data(bj_bet=bet, bj_player=player, bj_dealer=dealer)
    await message.answer(
        f"🃏 <b>Раунд начат</b> | Ставка: <b>{bet:,} ₽</b>\n"
        f"Дилер: {fmt_cards([dealer[0]])} [?]\n"
        f"Твои карты: {fmt_cards(player)} = <b>{p_score}</b>\n\n"
        f"Введи <code>1</code> (взять карту) или <code>2</code> (хватит) либо нажми кнопку:",
        reply_markup=ikb([[("➕ Карта (1)", "bj_hit"), ("✋ Хватит (2)", "bj_stand")]]),
    )


async def perform_bj_hit(user_id: int, chat_id: int, bot: Bot, state: FSMContext):
    data = await state.get_data()
    if "bj_player" not in data:
        await bot.send_message(chat_id, "Нет активной партии.", reply_markup=ikb([[("🃏 Блэкджек", "nav_bj"), ("🎰 Казино", "nav_casino")]]))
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
            reply_markup=ikb([[("🃏 Сыграть ещё", "nav_bj"), ("🎰 Казино", "nav_casino")]]),
        )
        return

    await state.update_data(bj_player=player)
    await bot.send_message(
        chat_id,
        f"🃏 Твои карты: {fmt_cards(player)} = <b>{p_score}</b>\nДилер: {fmt_cards([dealer[0]])} [?]\n"
        f"Введи <code>1</code> — взять карту или <code>2</code> — хватит:",
        reply_markup=ikb([[("➕ Карта (1)", "bj_hit"), ("✋ Хватит (2)", "bj_stand")]]),
    )


async def perform_bj_stand(user_id: int, chat_id: int, bot: Bot, state: FSMContext):
    data = await state.get_data()
    if "bj_player" not in data:
        await bot.send_message(chat_id, "Нет активной партии.", reply_markup=ikb([[("🃏 Блэкджек", "nav_bj"), ("🎰 Казино", "nav_casino")]]))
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
        reply_markup=ikb([[("🃏 Сыграть ещё", "nav_bj"), ("🎰 Казино", "nav_casino")]]),
    )


@router.message(BotStates.waiting_bj_turn)
async def bj_turn_text(message: Message, state: FSMContext):
    txt = (message.text or "").strip()
    if txt == "1":
        await perform_bj_hit(message.from_user.id, message.chat.id, message.bot, state)
    elif txt == "2":
        await perform_bj_stand(message.from_user.id, message.chat.id, message.bot, state)
    else:
        await message.answer(
            "Введи <code>1</code> (взять карту) или <code>2</code> (хватит) либо нажми кнопку:",
            reply_markup=ikb([[("➕ Карта (1)", "bj_hit"), ("✋ Хватит (2)", "bj_stand")]]),
        )


@router.callback_query(F.data == "bj_hit")
async def bj_hit_cb(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    await perform_bj_hit(callback.from_user.id, callback.message.chat.id, callback.bot, state)


@router.callback_query(F.data == "bj_stand")
async def bj_stand_cb(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    await perform_bj_stand(callback.from_user.id, callback.message.chat.id, callback.bot, state)


# ================== МАГАЗИН ЗА $ + TELEGRAM STARS ==================
def build_shop_view(user_id: int) -> tuple[str, InlineKeyboardMarkup]:
    u = db.get_user(user_id)
    txt = (
        f"💵 <b>Магазин за доллары</b>\n"
        f"У тебя: <b>{u['usd']:,} $</b> | <b>{u['rub']:,} ₽</b>\n"
        f"⚡ Нач. стамина: <b>{u['starter_stamina']}/{u['max_starter_stamina']}</b> | "
        f"🔋 Стамина работ: <b>{u['work_stamina']}/{u['max_work_stamina']}</b>\n\n"
        f"• +50 нач. стамины — <b>2 $</b>\n"
        f"• +50 стамины работ — <b>2 $</b>\n"
        f"• Обмен <b>10 $</b> → <b>40 000 ₽</b>"
    )
    rows: list[list[tuple[str, str]]] = [
        [(label, f"usd_buy:{key}")] for label, (key, _) in USD_SHOP.items()
    ]
    rows.append([("⭐ Купить $ за Stars", "nav_stars")])
    return txt, ikb(rows)


@router.message(F.text == "💵 Магазин $")
async def shop_msg(message: Message, state: FSMContext):
    await state.clear()
    txt, markup = build_shop_view(message.from_user.id)
    await message.answer(txt, reply_markup=markup)


@router.callback_query(F.data == "nav_shop")
async def shop_cb(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    txt, markup = build_shop_view(callback.from_user.id)
    await callback.message.answer(txt, reply_markup=markup)
    await callback.answer()


@router.callback_query(F.data.startswith("usd_buy:"))
async def usd_buy_cb(callback: CallbackQuery):
    key = callback.data.split(":", 1)[1]
    entry = next(((k, v) for k, v in USD_SHOP.items() if v[0] == key), None)
    if not entry:
        await callback.answer("Товар не найден", show_alert=True)
        return
    _, (_, cost) = entry
    u = db.get_user(callback.from_user.id)
    if u["usd"] < cost:
        await callback.answer(f"Нужно {cost} $, у тебя {u['usd']} $", show_alert=True)
        return

    if key == "starter_energy":
        new_st = min(u["max_starter_stamina"], u["starter_stamina"] + 50)
        db.update_user(callback.from_user.id, usd=u["usd"] - cost, starter_stamina=new_st)
        msg = f"⚡ Начальная стамина: <b>{new_st}/{u['max_starter_stamina']}</b>!"
    elif key == "work_energy":
        new_wk = min(u["max_work_stamina"], u["work_stamina"] + 50)
        db.update_user(callback.from_user.id, usd=u["usd"] - cost, work_stamina=new_wk)
        msg = f"🔋 Стамина работ: <b>{new_wk}/{u['max_work_stamina']}</b>!"
    else:
        db.update_user(callback.from_user.id, usd=u["usd"] - cost, rub=u["rub"] + 40000)
        msg = "💵 Обмен выполнен: <b>+40 000 ₽</b>!"

    await callback.message.answer(f"✅ {msg}", reply_markup=ikb([[("💵 Магазин $", "nav_shop")]]))
    await callback.answer()


@router.callback_query(F.data == "nav_stars")
async def stars_cb(callback: CallbackQuery):
    rows = [[(label, f"stars_inv:{dollars}")] for label, (_, dollars) in STARS_PACKS.items()]
    rows.append([("⬅️ В магазин $", "nav_shop")])
    await callback.message.answer("⭐ Выбери пакет долларов за Telegram Stars:", reply_markup=ikb(rows))
    await callback.answer()


@router.callback_query(F.data.startswith("stars_inv:"))
async def stars_invoice_cb(callback: CallbackQuery):
    dollars = int(callback.data.split(":", 1)[1])
    pack = next(((stars, d) for _, (stars, d) in STARS_PACKS.items() if d == dollars), None)
    if not pack:
        await callback.answer("Пакет не найден", show_alert=True)
        return
    stars, _ = pack
    await callback.message.answer_invoice(
        title=f"Пакет {dollars} $",
        description=f"Мгновенное зачисление {dollars} $ на игровой баланс",
        payload=f"usd_{dollars}",
        provider_token="",
        currency="XTR",
        prices=[LabeledPrice(label=f"{dollars} $", amount=stars)],
    )
    await callback.answer()


@router.pre_checkout_query()
async def on_pre_checkout(query: PreCheckoutQuery):
    await query.answer(ok=True)


@router.message(F.successful_payment)
async def on_payment(message: Message):
    payload = message.successful_payment.invoice_payload
    if payload.startswith("usd_"):
        dollars = int(payload.split("_")[1])
        db.add_balance(message.from_user.id, usd=dollars)
        await message.answer(f"🎉 Оплата прошла! Начислено <b>+{dollars} $</b>.")


# ================== ПОЛНЫЙ ГАЙД ПО ВСЕЙ ИГРЕ ==================
GUIDES_TEXT = (
    "📖 <b>Полный гайд по игре (всё до деталей и %)</b>\n\n"
    "1️⃣ <b>Уровни (1–10) и опыт (XP):</b>\n"
    "• Пороги XP: 1 ур. = 0, 2 = 120, 3 = 320, 4 = 620, 5 = 1050, 6 = 1650, 7 = 2450, 8 = 3500, 9 = 4850, 10 = 6500 XP.\n"
    "• XP начисляется за каждую работу и за крафт (+60 XP).\n\n"
    "2️⃣ <b>Стамина и регенерация:</b>\n"
    "• Восстанавливается <b>+1 ед. каждые 120 сек. (2 мин.)</b> по обеим шкалам, пока не достигнут максимум (100/100).\n"
    "• <b>Начальная стамина</b> тратится на начальных работах и добывает руду.\n"
    "• <b>Стамина работ</b> тратится на средних и профи-работах.\n\n"
    "3️⃣ <b>Все работы и точные шансы:</b>\n"
    "• 🧹 <b>Уборщик</b> (1 ур.): КД 20с, стам. 5, оплата 180–320 ₽, успех <b>95%</b>, руда <b>75%</b> (2–5 шт.), +35 XP.\n"
    "• ⛏ <b>Шахта</b> (2 ур.): КД 25с, стам. 7, оплата 260–480 ₽, успех <b>92%</b>, руда <b>95%</b> (3–7 шт.), +55 XP.\n"
    "• 📦 <b>Курьер</b> (3 ур.): КД 30с, стам. 9, оплата 420–750 ₽, успех <b>90%</b>, руда <b>70%</b> (2–5 шт.), +75 XP.\n"
    "• 🔧 <b>Автомеханик</b> (4 ур.): КД 40с, стам. 12, оплата 950–1700 ₽, успех <b>86%</b>, +110 XP.\n"
    "• 💻 <b>Фрилансер</b> (6 ур.): КД 50с, стам. 16, оплата 1600–2800 ₽, успех <b>80%</b>, +155 XP.\n"
    "• 📈 <b>Трейдер</b> (8 ур.): КД 65с, стам. 22, оплата 3200–6000 ₽, успех <b>72%</b>, +210 XP.\n"
    "• 🕵️ <b>Хакер</b> (10 ур.): КД 90с, стам. 30, оплата 6000–11500 ₽, успех <b>62%</b>, +290 XP.\n\n"
    f"4️⃣ <b>Крафт ({CRAFT_ORE_COST} руды) и редкости (35 предметов):</b>\n"
    "• <b>Мифический</b> — шанс <b>0.01%</b> | <b>-60% КД</b>, <b>+100% к выплате (x2)</b> | скупщик: 75 000 ₽.\n"
    "• <b>Легендарный</b> — шанс <b>1%</b> | <b>-45% КД</b>, <b>+60% к выплате (x1.6)</b> | скупщик: 22 000 ₽.\n"
    "• <b>Эпический</b> — шанс <b>5%</b> | <b>-30% КД</b>, <b>+35% к выплате (x1.35)</b> | скупщик: 8 500 ₽.\n"
    "• <b>Редкий</b> — шанс <b>15%</b> | <b>-20% КД</b>, <b>+15% к выплате (x1.15)</b> | скупщик: 3 500 ₽.\n"
    "• <b>Обычный</b> — шанс <b>40%</b> | <b>-10% КД</b>, <b>+0% к выплате (x1)</b> | скупщик: 1 200 ₽.\n"
    "• <b>Неудача (сгорание руды)</b> — шанс <b>38.99%</b> (100% - 61.01%).\n"
    "• Предмет работает после надевания в <b>Профиль → Инвентарь</b>. Более редкий надетый предмет нельзя заменить более слабым.\n\n"
    "5️⃣ <b>Бизнесы, Банк, Рынок и Казино:</b>\n"
    "• <b>Бизнесы:</b> кофейня [лимит 5], автомойка [лимит 3], отель [лимит 2], завод [лимит 2] за ₽ + лимитированные карьер, казино, банк и маркет [лимит 1] за $.\n"
    "• <b>Банк:</b> <b>+3% каждые 24 часа</b>; комиссия ввода <b>5%</b>, вывода <b>2%</b>.\n"
    "• <b>Рынок:</b> комиссия продажи <b>5%</b> (мин. лот 100 ₽); можно продать скупщику или выставить игрокам.\n"
    "• <b>Казино:</b> <b>Кости</b> (2–5 игроков, старший бросок забирает банк) и <b>Блэкджек</b> (21 = x2.5, победа = x2, ничья = x1, ход кнопкой или <code>1</code>/<code>2</code>)."
)


@router.message(F.text == "📖 Гайды")
async def guides_msg(message: Message, state: FSMContext):
    await state.clear()
    await message.answer(GUIDES_TEXT, reply_markup=ikb([[("💼 Работы", "nav_works"), ("👤 Профиль", "nav_profile")]]))


@router.callback_query(F.data == "nav_guides")
async def guides_cb(callback: CallbackQuery):
    await callback.message.answer(GUIDES_TEXT, reply_markup=ikb([[("💼 Работы", "nav_works"), ("👤 Профиль", "nav_profile")]]))
    await callback.answer()


# ================== УЛУЧШЕННАЯ АДМИН-ПАНЕЛЬ ==================
def build_items_reference_text() -> str:
    lines = ["📦 <b>Справочник ID всех предметов (1–35):</b>"]
    for it in ITEM_CATALOG:
        pay_p = int(round((it["pay_mult"] - 1.0) * 100))
        cd_p = int(round(it["cd_reduction"] * 100))
        lines.append(
            f"<code>{it['id']:2d}</code> | <b>{it['name']}</b> ({it['rarity']}) — {it['job_name']} | -{cd_p}% КД, +{pay_p}% выплата"
        )
    return "\n".join(lines)


def build_admin_view() -> tuple[str, InlineKeyboardMarkup]:
    users, total_rub, total_usd = db.get_stats()
    txt = (
        f"🛠 <b>Админ-панель</b>\n\n"
        f"👥 Игроков: <b>{users}</b>\n"
        f"💰 Рублей: <b>{total_rub:,} ₽</b>\n"
        f"💵 Долларов: <b>{total_usd:,} $</b>\n\n"
        f"Выдача себе и другому игроку по ID ресурсов или ID предмета (<code>1–35</code>)."
    )
    markup = ikb(
        [
            [("+100 000 ₽ себе", "adm:rub"), ("+100 $ себе", "adm:usd")],
            [("+100 руды себе", "adm:ore"), ("+1 500 XP себе", "adm:xp")],
            [("⚡ Фулл стам. себе", "adm:stam"), ("🔄 Сброс КД себе", "adm:reset")],
            [("🎒 Выдать предмет себе", "adm_self_item"), ("📋 Список ID (1–35)", "adm_items_list")],
            [("🎁 Выдать другому игроку", "adm_other_grant")],
        ]
    )
    return txt, markup


@router.message(Command("admin"))
@router.message(F.text == "🛠 Админка")
async def admin_msg(message: Message, state: FSMContext):
    if message.from_user.id != ADMIN_ID:
        return
    await state.clear()
    txt, markup = build_admin_view()
    await message.answer(txt, reply_markup=markup)


@router.callback_query(F.data.startswith("adm:"))
async def admin_cb(callback: CallbackQuery, state: FSMContext):
    if callback.from_user.id != ADMIN_ID:
        await callback.answer("Нет доступа", show_alert=True)
        return
    await state.clear()
    act = callback.data.split(":", 1)[1]
    u = db.get_user(callback.from_user.id)
    if act == "rub":
        db.add_balance(callback.from_user.id, rub=100000)
        msg = "Выдано +100 000 ₽ себе"
    elif act == "usd":
        db.add_balance(callback.from_user.id, usd=100)
        msg = "Выдано +100 $ себе"
    elif act == "ore":
        db.add_resource(callback.from_user.id, "ore", 100)
        msg = "Выдано +100 руды себе"
    elif act == "xp":
        lvl, up = db.add_xp(callback.from_user.id, 1500)
        msg = f"Начислено +1 500 XP себе (уровень: {lvl}{' — АП!' if up else ''})"
    elif act == "stam":
        db.update_user(
            callback.from_user.id,
            starter_stamina=u["max_starter_stamina"],
            work_stamina=u["max_work_stamina"],
        )
        msg = "Обе шкалы стамины восстановлены себе"
    else:
        with db.get_conn() as conn:
            conn.execute("DELETE FROM job_cooldowns WHERE user_id = ?", (callback.from_user.id,))
            conn.commit()
        db.update_user(callback.from_user.id, last_daily_ts=0, last_nick_ts=0)
        msg = "КД работ и таймеры сброшены себе"

    await callback.message.answer(f"✅ {msg}", reply_markup=ikb([[("🛠 Админка", "adm_refresh")]]))
    await callback.answer()


@router.callback_query(F.data == "adm_items_list")
async def admin_items_list_cb(callback: CallbackQuery):
    if callback.from_user.id != ADMIN_ID:
        await callback.answer("Нет доступа", show_alert=True)
        return
    ref_txt = build_items_reference_text()
    # Разбиваем на два сообщения, чтобы точно не упереться в лимит длины сообщения Telegram (4096 символов)
    mid = len(ref_txt) // 2
    split_pos = ref_txt.rfind("\n", 0, mid)
    if split_pos == -1:
        split_pos = mid
    await callback.message.answer(ref_txt[:split_pos])
    await callback.message.answer(
        ref_txt[split_pos + 1 :],
        reply_markup=ikb([[("🎒 Выдать себе", "adm_self_item"), ("🎁 Выдать другому", "adm_other_grant")]]),
    )
    await callback.answer()


@router.callback_query(F.data == "adm_self_item")
async def admin_self_item_cb(callback: CallbackQuery, state: FSMContext):
    if callback.from_user.id != ADMIN_ID:
        await callback.answer("Нет доступа", show_alert=True)
        return
    await state.set_state(BotStates.waiting_admin_self_item)
    await callback.message.answer(
        "Введи <b>ID предмета (1–35)</b> или <code>ID КОЛИЧЕСТВО</code> (например, <code>5 2</code>) для выдачи себе:"
    )
    await callback.answer()


@router.message(BotStates.waiting_admin_self_item)
async def admin_self_item_finish(message: Message, state: FSMContext):
    if message.from_user.id != ADMIN_ID:
        return
    parts = (message.text or "").strip().split()
    if not parts or not parts[0].isdigit():
        await message.answer("Введи ID предмета (1–35), например <code>1</code> или <code>25 1</code>.")
        return
    item_id = int(parts[0])
    qty = int(parts[1]) if len(parts) >= 2 and parts[1].isdigit() else 1
    qty = max(1, min(20, qty))
    spec = ITEM_BY_ID.get(item_id)
    if not spec:
        await message.answer(f"Предмета с ID <code>{item_id}</code> нет. Доступны ID с <code>1</code> по <code>{len(ITEM_CATALOG)}</code>.")
        return

    for _ in range(qty):
        db.add_item(
            message.from_user.id,
            spec["name"],
            spec["rarity"],
            spec["sell_price"],
            spec["job_name"],
            spec["cd_reduction"],
            spec["pay_mult"],
        )
    await state.clear()
    await message.answer(
        f"✅ Выдано себе: <b>{spec['name']}</b> ({spec['rarity']}) ×{qty} → <i>{spec['job_name']}</i> "
        f"[{fmt_item_bonuses(spec['cd_reduction'], spec['pay_mult'])}]",
        reply_markup=ikb([[("🎒 Инвентарь", "nav_inv"), ("🛠 Админка", "adm_refresh")]]),
    )


@router.callback_query(F.data == "adm_other_grant")
async def admin_other_grant_cb(callback: CallbackQuery, state: FSMContext):
    if callback.from_user.id != ADMIN_ID:
        await callback.answer("Нет доступа", show_alert=True)
        return
    await state.set_state(BotStates.waiting_admin_other_grant)
    await callback.message.answer(
        "🎁 <b>Выдача другому игроку</b>\n"
        "Формат: <code>ID_ИГРОКА ТИП ЗНАЧЕНИЕ</code>\n\n"
        "Доступные типы:\n"
        "• <code>rub 50000</code> — рубли\n"
        "• <code>usd 25</code> — доллары\n"
        "• <code>ore 50</code> — руда\n"
        "• <code>xp 500</code> — опыт\n"
        "• <code>item 12</code> — предмет по ID (1–35)\n\n"
        "Пример: <code>123456789 item 5</code>"
    )
    await callback.answer()


@router.message(BotStates.waiting_admin_other_grant)
async def admin_other_grant_finish(message: Message, state: FSMContext):
    if message.from_user.id != ADMIN_ID:
        return
    parts = (message.text or "").strip().split()
    if len(parts) != 3 or not parts[0].isdigit() or not parts[2].isdigit():
        await message.answer("Неверный формат. Пример: <code>123456789 rub 10000</code> или <code>123456789 item 1</code>")
        return

    target_id = int(parts[0])
    kind = parts[1].lower()
    val = int(parts[2])
    target_u = db.get_user(target_id)

    if kind == "rub":
        db.add_balance(target_id, rub=val)
        summary = f"<b>+{val:,} ₽</b>"
    elif kind == "usd":
        db.add_balance(target_id, usd=val)
        summary = f"<b>+{val:,} $</b>"
    elif kind == "ore":
        db.add_resource(target_id, "ore", val)
        summary = f"<b>+{val:,} руды</b>"
    elif kind == "xp":
        new_lvl, _ = db.add_xp(target_id, val)
        summary = f"<b>+{val:,} XP</b> (текущий уровень: {new_lvl})"
    elif kind == "item":
        spec = ITEM_BY_ID.get(val)
        if not spec:
            await message.answer(f"Предмета с ID <code>{val}</code> нет (доступно 1–{len(ITEM_CATALOG)}).")
            return
        db.add_item(
            target_id,
            spec["name"],
            spec["rarity"],
            spec["sell_price"],
            spec["job_name"],
            spec["cd_reduction"],
            spec["pay_mult"],
        )
        summary = f"предмет <b>{spec['name']}</b> ({spec['rarity']}, ID {val})"
    else:
        await message.answer("Неизвестный тип. Используй: <code>rub</code>, <code>usd</code>, <code>ore</code>, <code>xp</code> или <code>item</code>.")
        return

    await state.clear()
    await message.answer(
        f"✅ Игроку <b>{target_u['nickname']}</b> (<code>{target_id}</code>) выдано: {summary}.",
        reply_markup=ikb([[("🛠 Админка", "adm_refresh")]]),
    )


@router.callback_query(F.data == "adm_refresh")
async def admin_refresh_cb(callback: CallbackQuery, state: FSMContext):
    if callback.from_user.id != ADMIN_ID:
        return
    await state.clear()
    txt, markup = build_admin_view()
    await callback.message.answer(txt, reply_markup=markup)
    await callback.answer()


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
    print(f"Health-сервер запущен на порту {port}", flush=True)


async def main():
    if not BOT_TOKEN:
        raise RuntimeError("Не задан BOT_TOKEN!")

    print("Инициализация базы данных...", flush=True)
    db.init_db()
    await start_health_server()

    bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = Dispatcher(storage=MemoryStorage())
    dp.include_router(router)

    print("Бот запущен!", flush=True)
    await dp.start_polling(bot, drop_pending_updates=True)


if __name__ == "__main__":
    asyncio.run(main())
