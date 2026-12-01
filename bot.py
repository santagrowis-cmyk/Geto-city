import asyncio
import logging
import os
import random
import time

from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    Message,
    ReplyKeyboardMarkup,
)
from aiohttp import web

import database as db

logging.basicConfig(level=logging.INFO)
dp = Dispatcher()

CRAFT_COST_RUB = 1000
NICK_COOLDOWN_SECONDS = 15 * 24 * 3600
DAILY_COOLDOWN_SECONDS = 24 * 3600
DAILY_STREAK_GRACE_SECONDS = 48 * 3600

CRAFT_TABLE = [
    ("mythic", "⚡ Мифический предмет", 0.01),
    ("legendary", "🔥 Легендарный предмет", 1.00),
    ("epic", "💜 Эпический предмет", 5.00),
    ("rare", "💙 Редкий предмет", 30.00),
    ("common", "🤍 Обычный предмет", 50.00),
    ("none", "💨 Ничего не выпало", 13.99),
]

ITEM_TITLES = {
    "mythic": "⚡ Мифический предмет",
    "legendary": "🔥 Легендарный предмет",
    "epic": "💜 Эпический предмет",
    "rare": "💙 Редкий предмет",
    "common": "🤍 Обычный предмет",
    "ore": "🪨 Руда",
    "metal": "⚙️ Металл",
    "crop": "🌾 Урожай",
    "scrap": "🔩 Стройматериал",
    "cargo": "📦 Груз",
    "cashbag": "💼 Инкасс-сумка",
    "part": "🔧 Запчасть",
    "contract": "📄 Контракт",
    "mine_drill": "⛏ Бур для шахты",
    "mine_lamp": "🔦 Шахтёрский фонарь",
}

MINE_CRAFT_KEYS = ("mine_drill", "mine_lamp")

PERSONAL_BIZ = {
    "coffee": {"title": "☕ Кофейня", "cost": 3000, "hourly": 350},
    "restaurant": {"title": "🍽 Ресторан", "cost": 15000, "hourly": 1600},
}

LIMITED_BIZ = {
    "casino": {
        "title": "🎰 Казино",
        "cost": 120000,
        "req_lvl": 1,
        "desc": "1 на сервер. Доход идёт с проигрышей игроков и комиссий.",
    },
    "bank": {
        "title": "🏦 Банк",
        "cost": 180000,
        "req_lvl": 1,
        "desc": "1 на сервер. Удерживает 1% с депозита и сверху даёт 1% от депозитов владельцу (у других игроков лишнее не списывается).",
    },
    "taxi": {
        "title": "🚕 Таксопарк",
        "cost": 65000,
        "req_lvl": 1,
        "desc": "1 на сервер. Получает бонус сверху с заказов — выплаты новичкам не режутся.",
    },
    "freight": {
        "title": "🚛 Грузовой парк",
        "cost": 95000,
        "req_lvl": 10,
        "desc": "1 на сервер. Бонус сверху с заказов дальнобойщиков.",
    },
    "construction": {
        "title": "🏗 Стройкомпания",
        "cost": 80000,
        "req_lvl": 8,
        "desc": "1 на сервер. Бонус сверху со строительных смен.",
    },
    "dealership": {
        "title": "🚘 Автосалон",
        "cost": 220000,
        "req_lvl": 20,
        "desc": "1 на сервер. Бонус сверху с высших смен.",
    },
    "market": {
        "title": "🛒 Маркет",
        "cost": 110000,
        "req_lvl": 1,
        "desc": "1 на сервер. Получает 5% комиссии со сделок на рынке.",
    },
}

JOBS = {
    "mine": {
        "title": "⛏ Шахта",
        "action": "⚒ Копать",
        "req_lvl": 1,
        "sec": 2,
        "cd": 3,
        "min_pay": 100,
        "max_pay": 250,
        "xp": 40,
        "stamina_cost": 5.0,
        "res_key": "ore",
        "res_work": "mine",
        "drop_chance": 65.0,
        "item_desc": "Руда — ресурс из шахты, можно продать на рынке.",
        "biz": None,
    },
    "factory": {
        "title": "🏭 Завод",
        "action": "⚙️ Работать на станке",
        "req_lvl": 3,
        "sec": 2,
        "cd": 4,
        "min_pay": 250,
        "max_pay": 500,
        "xp": 80,
        "stamina_cost": 6.0,
        "res_key": "metal",
        "res_work": "factory",
        "drop_chance": 55.0,
        "item_desc": "Металл — ресурс с завода, можно продать на рынке.",
        "biz": None,
    },
    "farm": {
        "title": "🌾 Ферма",
        "action": "🚜 Собирать урожай",
        "req_lvl": 5,
        "sec": 2,
        "cd": 5,
        "min_pay": 450,
        "max_pay": 850,
        "xp": 130,
        "stamina_cost": 7.0,
        "res_key": "crop",
        "res_work": "farm",
        "drop_chance": 50.0,
        "item_desc": "Урожай — ресурс с фермы, можно продать на рынке.",
        "biz": None,
    },
    "builder": {
        "title": "🧱 Строитель",
        "action": "🛠 Строить",
        "req_lvl": 8,
        "sec": 3,
        "cd": 8,
        "min_pay": 900,
        "max_pay": 1600,
        "xp": 220,
        "stamina_cost": 8.0,
        "res_key": "scrap",
        "res_work": None,
        "drop_chance": 45.0,
        "item_desc": "Стройматериал — попутный ресурс со стройки, можно продать на рынке.",
        "biz": "construction",
    },
    "trucker": {
        "title": "🚛 Дальнобойщик",
        "action": "🚚 В рейс",
        "req_lvl": 10,
        "sec": 3,
        "cd": 10,
        "min_pay": 1600,
        "max_pay": 2600,
        "xp": 320,
        "stamina_cost": 10.0,
        "res_key": "cargo",
        "res_work": None,
        "drop_chance": 40.0,
        "item_desc": "Груз — бонусный груз из рейса, можно продать на рынке.",
        "biz": "freight",
    },
    "collector": {
        "title": "🛡 Инкассатор",
        "action": "💼 Перевезти кассу",
        "req_lvl": 14,
        "sec": 3,
        "cd": 12,
        "min_pay": 3200,
        "max_pay": 5200,
        "xp": 550,
        "stamina_cost": 12.0,
        "res_key": "cashbag",
        "res_work": None,
        "drop_chance": 35.0,
        "item_desc": "Инкасс-сумка — редкий трофей с маршрута, можно продать на рынке.",
        "biz": "bank",
    },
    "mechanic": {
        "title": "🔧 Автомеханик",
        "action": "🔩 Починить авто",
        "req_lvl": 17,
        "sec": 3,
        "cd": 15,
        "min_pay": 5000,
        "max_pay": 8200,
        "xp": 850,
        "stamina_cost": 13.0,
        "res_key": "part",
        "res_work": None,
        "drop_chance": 30.0,
        "item_desc": "Запчасть — деталь со смены автомеханика, можно продать на рынке.",
        "biz": "taxi",
    },
    "dealer": {
        "title": "🚘 Автосалон (Дилер)",
        "action": "🤝 Провести сделку",
        "req_lvl": 20,
        "sec": 4,
        "min_pay": 7500,
        "max_pay": 12000,
        "xp": 1200,
        "stamina_cost": 15.0,
        "res_key": "contract",
        "res_work": None,
        "drop_chance": 25.0,
        "item_desc": "Контракт — редкий бонус со сделки в автосалоне, можно продать на рынке.",
        "biz": "dealership",
    },
}

DONATE_SHOP = {
    "rub_15k": {"title": "💵 15 000 руб.", "usd": 5, "rub": 15000, "food": 0},
    "food_10": {"title": "🍔🍖 Хавчик (10+10)", "usd": 4, "rub": 0, "food": 10},
}

job_cd_until: dict[tuple[int, str], float] = {}
busy: set[int] = set()


class BotStates(StatesGroup):
    waiting_deposit = State()
    waiting_lbiz_price = State()
    waiting_mkt_price = State()
    waiting_mkt_qty = State()
    waiting_new_nick = State()


def menu_reply_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="👤 Профиль"), KeyboardButton(text="🛠 Работы")],
            [KeyboardButton(text="🔨 Крафт"), KeyboardButton(text="🏢 Бизнесы")],
            [KeyboardButton(text="🏦 Банк"), KeyboardButton(text="🛒 Рынок")],
            [KeyboardButton(text="📖 Гайд"), KeyboardButton(text="💵 Донат")],
        ],
        resize_keyboard=True,
    )


def home_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="👤 Профиль", callback_data="go:profile"),
                InlineKeyboardButton(text="🛠 Работы", callback_data="go:jobs"),
            ],
            [
                InlineKeyboardButton(text=f"🔨 Крафт ({CRAFT_COST_RUB}р)", callback_data="go:craft"),
                InlineKeyboardButton(text="🏢 Бизнесы", callback_data="go:biz"),
            ],
            [
                InlineKeyboardButton(text="🏦 Банк", callback_data="go:bank"),
                InlineKeyboardButton(text="🛒 Рынок", callback_data="go:mkt"),
            ],
            [
                InlineKeyboardButton(text="🎲 Кости (100р)", callback_data="go:dice"),
                InlineKeyboardButton(text="💵 Донат ($)", callback_data="go:donate"),
            ],
            [InlineKeyboardButton(text="📖 Полный гайд", callback_data="go:guide")],
        ]
    )


def back_kb(target: str = "go:home") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data=target)]]
    )


def profile_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="🎁 Бонус дня", callback_data="pr:daily"),
                InlineKeyboardButton(text="✏️ Изменить ник", callback_data="pr:nick"),
            ],
            [InlineKeyboardButton(text="⬅️ Назад", callback_data="go:home")],
        ]
    )


def job_action_kb(job_key: str) -> InlineKeyboardMarkup:
    action_label = JOBS[job_key]["action"]
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=action_label, callback_data=f"jb:run:{job_key}")],
            [
                InlineKeyboardButton(text="⬅️ Назад к работам", callback_data="go:jobs"),
                InlineKeyboardButton(text="🏠 В главное меню", callback_data="go:home"),
            ],
        ]
    )


def home_text() -> str:
    return (
        "┏━━━━━━━━━━━━━━━━━━━━┓\n"
        "   🏙 <b>GETO CITY</b>\n"
        "┗━━━━━━━━━━━━━━━━━━━━┛\n"
        "Главное меню — выбери раздел:"
    )


def display_nick(u) -> str:
    if u["custom_nick"]:
        return str(u["custom_nick"])
    if u["username"]:
        return f"@{u['username']}"
    return f"Игрок #{u['user_id']}"


def _days_word(n: int) -> str:
    if 11 <= (n % 100) <= 14:
        return "дней"
    rem = n % 10
    if rem == 1:
        return "день"
    if 2 <= rem <= 4:
        return "дня"
    return "дней"


def credit_limited_biz(biz_key: str, amount: int) -> None:
    if amount <= 0:
        return
    with db.get_connection() as conn:
        row = conn.execute("SELECT owner_id FROM unique_businesses WHERE biz_key = ?", (biz_key,)).fetchone()
        if row and row["owner_id"] is not None:
            conn.execute("UPDATE unique_businesses SET accrued = accrued + ? WHERE biz_key = ?", (amount, biz_key))
            conn.commit()


def deposit_bank(uid: int, amount: int) -> tuple[int, int]:
    fee = int(round(amount * 0.01)) if amount >= 100 else 0
    credited = amount - fee
    with db.get_connection() as conn:
        conn.execute(
            "UPDATE users SET balance = balance - ?, bank = bank + ? WHERE user_id = ?",
            (amount, credited, uid),
        )
        conn.commit()
    credit_limited_biz("bank", fee * 2)
    return credited, fee


def add_xp_rub(uid: int, rub: int, xp_gain: int) -> str:
    u = db.ensure_user(uid)
    bal = int(u["balance"]) + rub
    lvl = int(u["level"])
    xp = int(u["xp"]) + xp_gain
    leveled = []
    while lvl < 20 and xp >= 120 + (lvl - 1) * 140:
        xp -= 120 + (lvl - 1) * 140
        lvl += 1
        leveled.append(lvl)
    with db.get_connection() as conn:
        conn.execute("UPDATE users SET balance=?, level=?, xp=? WHERE user_id=?", (bal, lvl, xp, uid))
        conn.commit()
    return "".join(f"\n🎉 <b>Новый уровень: {l}!</b>" for l in leveled)


def claim_daily_bonus(uid: int) -> tuple[bool, str]:
    now = time.time()
    u = db.ensure_user(uid)
    last_daily = float(u["last_daily_at"] or 0.0)
    elapsed = now - last_daily
    if last_daily > 0 and elapsed < DAILY_COOLDOWN_SECONDS:
        rem = DAILY_COOLDOWN_SECONDS - elapsed
        hrs = int(rem // 3600)
        mins = int((rem % 3600) // 60)
        return False, f"Бонус дня уже получен! До следующего: {hrs}ч {mins}м."

    if last_daily > 0 and elapsed <= DAILY_STREAK_GRACE_SECONDS:
        streak = int(u["daily_streak"] or 0) + 1
    else:
        streak = 1

    reward_rub = 500 + min(streak, 30) * 100
    reward_xp = 50 + min(streak, 20) * 15
    with db.get_connection() as conn:
        conn.execute(
            """
            UPDATE users
            SET balance = balance + ?, xp = xp + ?, daily_streak = ?, last_daily_at = ?
            WHERE user_id = ?
            """,
            (reward_rub, reward_xp, streak, now, uid),
        )
        conn.commit()
    return True, f"🎁 Получено +{reward_rub} руб. и +{reward_xp} XP! Серия: {streak} {_days_word(streak)}."


def profile_text(uid: int, uname: str | None) -> str:
    u = db.ensure_user(uid, uname)
    inv = db.get_inventory(uid)
    now = time.time()
    streak = int(u["daily_streak"] or 0)
    streak_txt = f"{streak} {_days_word(streak)} серии"

    all_items_lines = []
    mine_craft_lines = []
    for k, q in inv.items():
        nm = ITEM_TITLES.get(k, k)
        all_items_lines.append(f"  • {nm}: <b>{q} шт.</b>")
        if k in MINE_CRAFT_KEYS:
            mine_craft_lines.append(f"  • {nm}: <b>{q} шт.</b>")

    mine_tool = db.get_tool_tier(uid, "mine")
    if mine_tool:
        mine_craft_lines.append(f"  • Инструмент шахты: <b>{mine_tool}</b>")

    items_block = "\n".join(all_items_lines) if all_items_lines else "  • пусто"
    mine_block = "\n".join(mine_craft_lines) if mine_craft_lines else "  • нет предметов/крафта для шахты"

    biz_lines = []
    with db.get_connection() as conn:
        pbiz_rows = conn.execute("SELECT * FROM user_businesses WHERE user_id = ?", (uid,)).fetchall()
        ubiz_rows = conn.execute("SELECT * FROM unique_businesses WHERE owner_id = ?", (uid,)).fetchall()

    for r in pbiz_rows:
        bkey = r["biz_key"]
        meta = PERSONAL_BIZ.get(bkey, {"title": bkey, "hourly": 0})
        lvl = int(r["level"])
        hr = int(round(int(meta["hourly"]) * (1.0 + lvl * 0.55)))
        el = min(12 * 3600.0, max(0.0, now - float(r["last_collect_at"])))
        cur_bal = int(r["accrued"]) + int((el / 3600.0) * hr)
        biz_lines.append(f"  • {meta['title']} (Ур. {lvl}/5) — баланс бизнеса: <b>{cur_bal} руб.</b>")

    for r in ubiz_rows:
        bkey = r["biz_key"]
        meta = LIMITED_BIZ.get(bkey, {"title": bkey})
        lvl = int(r["level"])
        cur_bal = int(r["accrued"])
        biz_lines.append(f"  • {meta['title']} [Лимит, Ур. {lvl}/5] — баланс бизнеса: <b>{cur_bal} руб.</b>")

    biz_block = "\n".join(biz_lines) if biz_lines else "  • нет бизнесов"

    return (
        f"👤 <b>Профиль — {display_nick(u)}</b>\n"
        "──────────────────────\n"
        f"Ур.: <b>{u['level']}</b> | Опыт: <b>{u['xp']}</b>\n"
        f"Рубли: <b>{u['balance']} руб.</b> | Доллары: <b>{u['dollars']} $</b>\n"
        f"Банк: <b>{u['bank']} руб.</b>\n"
        f"Стамина: <b>{int(u['main_stamina'])}/100</b> | Хавчик: <b>{u['small_food']}🍔 / {u['big_food']}🍖</b>\n"
        f"Бонус дня: <b>{streak_txt}</b>\n\n"
        f"<b>📦 Инвентарь и ресурсы:</b>\n{items_block}\n\n"
        f"<b>⛏ Для шахты (крафт/инструменты):</b>\n{mine_block}\n\n"
        f"<b>🏢 Бизнесы и их баланс:</b>\n{biz_block}"
    )


def do_craft(uid: int) -> str:
    u = db.ensure_user(uid)
    if int(u["balance"]) < CRAFT_COST_RUB:
        return f"❌ Нужно <b>{CRAFT_COST_RUB} руб.</b> для крафта."
    with db.get_connection() as conn:
        conn.execute("UPDATE users SET balance = balance - ? WHERE user_id = ?", (CRAFT_COST_RUB, uid))
        conn.commit()
    roll = random.uniform(0.0, 100.0)
    acc = 0.0
    picked_key, picked_title = "none", "💨 Ничего не выпало"
    for key, title, chance in CRAFT_TABLE:
        acc += chance
        if roll <= acc:
            picked_key, picked_title = key, title
            break
    if picked_key != "none":
        db.add_item(uid, picked_key, 1)
        return f"🔨 Крафт за <b>{CRAFT_COST_RUB} руб.</b>: выпало <b>{picked_title}</b> (+1 шт.)"
    return f"🔨 Крафт за <b>{CRAFT_COST_RUB} руб.</b>: <b>{picked_title}</b>"


def guide_text() -> str:
    chances = "\n".join(f"• {title} — <b>{chance}%</b>" for _, title, chance in CRAFT_TABLE)
    lim_lines = "\n".join(f"• <b>{m['title']}</b>: {m['desc']}" for m in LIMITED_BIZ.values())
    return (
        "📖 <b>ПОЛНЫЙ ГАЙД GETO CITY</b>\n"
        "──────────────────────\n"
        f"<b>Крафт ({CRAFT_COST_RUB} руб.):</b>\n{chances}\n\n"
        f"<b>Лимитированные бизнесы (1 на сервер):</b>\n{lim_lines}\n\n"
        "<b>Профиль и бонусы:</b>\n"
        "• Смена ника доступна раз в 15 дней.\n"
        "• Бонус дня выдаётся раз в 24 часа и копит серию."
    )


async def show_jobs(msg: Message, uid: int, edit: bool = False) -> None:
    lvl = int(db.ensure_user(uid)["level"])
    now = time.time()
    lines = [f"🛠 <b>Работы</b> (твой уровень: <b>{lvl}</b>)\nНажми на работу, чтобы посмотреть инфо и начать:"]
    rows = []
    for key, j in JOBS.items():
        mark = "✅" if lvl >= int(j["req_lvl"]) else "🔒"
        rem = max(0.0, job_cd_until.get((uid, key), 0.0) - now)
        cd_mark = f" [КД {rem:.0f}с]" if rem > 0 else f" [КД {j['cd']}с]"
        lines.append(f"{mark} [{j['req_lvl']} ур.] {j['title']} — {j['min_pay']}..{j['max_pay']}р{cd_mark}")
        rows.append([InlineKeyboardButton(text=f"{mark} {j['title']}", callback_data=f"jb:open:{key}")])
    rows.append([InlineKeyboardButton(text="🏠 В главное меню", callback_data="go:home")])
    txt = "\n".join(lines)
    kb = InlineKeyboardMarkup(inline_keyboard=rows)
    if edit:
        await msg.edit_text(txt, reply_markup=kb, parse_mode="HTML")
    else:
        await msg.answer(txt, reply_markup=kb, parse_mode="HTML")


async def show_job_card(msg: Message, uid: int, job_key: str, edit: bool = True) -> None:
    u = db.ensure_user(uid)
    j = JOBS[job_key]
    item_name = ITEM_TITLES[j["res_key"]]
    now = time.time()
    rem = max(0.0, job_cd_until.get((uid, job_key), 0.0) - now)
    cd_status = f"осталось <b>{rem:.1f} сек.</b>" if rem > 0 else "<b>готово</b>"
    stamina_line = (
        f"Стамина локации: <b>{int(db.get_resource_stamina(uid, j['res_work']))}/100</b> (тратится {int(j['stamina_cost'])})"
        if j["res_work"]
        else f"Основная стамина: <b>{int(u['main_stamina'])}/100</b> (тратится {int(j['stamina_cost'])})"
    )
    txt = (
        f"🛠 <b>{j['title']}</b>\n"
        "──────────────────────\n"
        f"Нужный уровень: <b>{j['req_lvl']}</b> (у тебя <b>{u['level']}</b>)\n"
        f"Выплата за смену: <b>{j['min_pay']} — {j['max_pay']} руб.</b>\n"
        f"Опыт за смену: <b>+{j['xp']} XP</b> | Время: <b>{j['sec']} сек.</b>\n"
        f"КД работы: <b>{j['cd']} сек.</b> ({cd_status})\n"
        f"{stamina_line}\n\n"
        f"<b>Предмет / ресурс:</b> {item_name}\n"
        f"Шанс выпадения: <b>{j['drop_chance']}%</b>\n"
        f"Что даёт: {j['item_desc']}"
    )
    kb = job_action_kb(job_key)
    if edit:
        await msg.edit_text(txt, reply_markup=kb, parse_mode="HTML")
    else:
        await msg.answer(txt, reply_markup=kb, parse_mode="HTML")


async def show_biz(msg: Message, uid: int, edit: bool = False) -> None:
    rows = [
        [
            InlineKeyboardButton(text="☕ Кофейня", callback_data="bz:pv:coffee"),
            InlineKeyboardButton(text="🍽 Ресторан", callback_data="bz:pv:restaurant"),
        ],
        [
            InlineKeyboardButton(text="🎰 Казино", callback_data="bz:lv:casino"),
            InlineKeyboardButton(text="🏦 Банк", callback_data="bz:lv:bank"),
        ],
        [
            InlineKeyboardButton(text="🚕 Таксопарк", callback_data="bz:lv:taxi"),
            InlineKeyboardButton(text="🚛 КАМАЗы", callback_data="bz:lv:freight"),
        ],
        [
            InlineKeyboardButton(text="🏗 Стройка", callback_data="bz:lv:construction"),
            InlineKeyboardButton(text="🚘 Автосалон", callback_data="bz:lv:dealership"),
        ],
        [InlineKeyboardButton(text="🛒 Маркет", callback_data="bz:lv:market")],
        [InlineKeyboardButton(text="⬅️ Назад", callback_data="go:home")],
    ]
    txt = "🏢 <b>Бизнесы</b>\nОбычные — у каждого свои. Лимитированные — строго 1 на сервер."
    kb = InlineKeyboardMarkup(inline_keyboard=rows)
    if edit:
        await msg.edit_text(txt, reply_markup=kb, parse_mode="HTML")
    else:
        await msg.answer(txt, reply_markup=kb, parse_mode="HTML")


async def show_bank(msg: Message, uid: int, edit: bool = False) -> None:
    u = db.ensure_user(uid)
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="+500", callback_data="bnk:d:500"),
                InlineKeyboardButton(text="+2000", callback_data="bnk:d:2000"),
                InlineKeyboardButton(text="✍️ Своя", callback_data="bnk:d:c"),
            ],
            [InlineKeyboardButton(text="💸 Снять всё", callback_data="bnk:w")],
            [InlineKeyboardButton(text="⬅️ Назад", callback_data="go:home")],
        ]
    )
    txt = f"🏦 <b>Банк</b>\nНал: <b>{u['balance']} руб.</b> | В банке: <b>{u['bank']} руб.</b>"
    if edit:
        await msg.edit_text(txt, reply_markup=kb, parse_mode="HTML")
    else:
        await msg.answer(txt, reply_markup=kb, parse_mode="HTML")


async def show_market(msg: Message, uid: int, edit: bool = False) -> None:
    with db.get_connection() as conn:
        lots = conn.execute("SELECT * FROM craft_market_lots ORDER BY lot_id DESC LIMIT 8").fetchall()
    inv = db.get_inventory(uid)
    lines = ["🛒 <b>РЫНОК ПРЕДМЕТОВ</b> (5% маркету)"]
    rows = []
    for lot in lots:
        nm = ITEM_TITLES.get(lot["item_key"], lot["item_key"])
        lines.append(f"#{lot['lot_id']} {nm}: {lot['qty']} шт. по {lot['price_per_unit']}р")
        if int(lot["seller_id"]) != uid:
            rows.append([InlineKeyboardButton(text=f"Купить 1 шт. #{lot['lot_id']} ({lot['price_per_unit']}р)", callback_data=f"mkb:{lot['lot_id']}")])
    for k, q in inv.items():
        nm = ITEM_TITLES.get(k, k)
        rows.append([InlineKeyboardButton(text=f"Выставить {nm} (есть {q})", callback_data=f"mks:{k}")])
    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="go:home")])
    txt = "\n".join(lines)
    kb = InlineKeyboardMarkup(inline_keyboard=rows)
    if edit:
        await msg.edit_text(txt, reply_markup=kb, parse_mode="HTML")
    else:
        await msg.answer(txt, reply_markup=kb, parse_mode="HTML")


async def show_donate(msg: Message, uid: int, edit: bool = False) -> None:
    usd = int(db.ensure_user(uid)["dollars"])
    lines = [f"💵 <b>Магазин за доллары</b> | Баланс: <b>{usd} $</b>"]
    rows = []
    for k, it in DONATE_SHOP.items():
        lines.append(f"• {it['title']} — <b>{it['usd']} $</b>")
        rows.append([InlineKeyboardButton(text=f"{it['title']} ({it['usd']}$)", callback_data=f"dn:b:{k}")])
    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="go:home")])
    txt = "\n".join(lines)
    kb = InlineKeyboardMarkup(inline_keyboard=rows)
    if edit:
        await msg.edit_text(txt, reply_markup=kb, parse_mode="HTML")
    else:
        await msg.answer(txt, reply_markup=kb, parse_mode="HTML")


@dp.message(CommandStart())
async def cmd_start(msg: Message, state: FSMContext) -> None:
    await state.clear()
    db.init_db()
    db.ensure_user(msg.from_user.id, msg.from_user.username)
    await msg.answer(home_text(), reply_markup=menu_reply_kb(), parse_mode="HTML")
    await msg.answer("Быстрое меню:", reply_markup=home_kb())


@dp.message(Command("admin"))
async def cmd_admin(msg: Message) -> None:
    db.ensure_user(msg.from_user.id, msg.from_user.username)
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="+50 000 руб.", callback_data="ad:r:50000"),
                InlineKeyboardButton(text="+100 $", callback_data="ad:d:100"),
            ],
            [
                InlineKeyboardButton(text="Уровень 20", callback_data="ad:l:20"),
                InlineKeyboardButton(text="⬅️ В меню", callback_data="go:home"),
            ],
        ]
    )
    await msg.answer("⚙️ <b>Админ-панель</b>", reply_markup=kb, parse_mode="HTML")


@dp.callback_query(F.data.startswith("ad:"))
async def cb_admin(call: CallbackQuery) -> None:
    _, kind, val = call.data.split(":")
    uid, iv = call.from_user.id, int(val)
    db.ensure_user(uid)
    with db.get_connection() as conn:
        if kind == "r":
            conn.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (iv, uid))
        elif kind == "d":
            conn.execute("UPDATE users SET dollars = dollars + ? WHERE user_id = ?", (iv, uid))
        elif kind == "l":
            conn.execute("UPDATE users SET level = ?, xp = 0 WHERE user_id = ?", (iv, uid))
        conn.commit()
    await call.answer("Выдано!", show_alert=True)


@dp.callback_query(F.data == "go:home")
async def cb_home(call: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await call.message.edit_text(home_text(), reply_markup=home_kb(), parse_mode="HTML")
    await call.answer()


@dp.callback_query(F.data == "go:profile")
async def cb_profile(call: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await call.message.edit_text(
        profile_text(call.from_user.id, call.from_user.username),
        reply_markup=profile_kb(),
        parse_mode="HTML",
    )
    await call.answer()


@dp.callback_query(F.data == "pr:daily")
async def cb_profile_daily(call: CallbackQuery) -> None:
    uid = call.from_user.id
    ok, text_res = claim_daily_bonus(uid)
    await call.answer(text_res, show_alert=True)
    if ok:
        await call.message.edit_text(
            profile_text(uid, call.from_user.username),
            reply_markup=profile_kb(),
            parse_mode="HTML",
        )


@dp.callback_query(F.data == "pr:nick")
async def cb_profile_nick(call: CallbackQuery, state: FSMContext) -> None:
    uid = call.from_user.id
    u = db.ensure_user(uid, call.from_user.username)
    now = time.time()
    last_change = float(u["last_nick_change_at"] or 0.0)
    elapsed = now - last_change
    if last_change > 0 and elapsed < NICK_COOLDOWN_SECONDS:
        rem = NICK_COOLDOWN_SECONDS - elapsed
        days = int(rem // 86400)
        hrs = int((rem % 86400) // 3600)
        await call.answer(f"Менять ник можно раз в 15 дней. Осталось: {days}д {hrs}ч.", show_alert=True)
        return

    await state.set_state(BotStates.waiting_new_nick)
    await call.message.edit_text(
        "✏️ <b>Изменение ника</b>\nНик можно менять раз в 15 дней.\nВведи новый ник (от 2 до 24 символов):",
        reply_markup=back_kb("go:profile"),
        parse_mode="HTML",
    )
    await call.answer()


@dp.message(BotStates.waiting_new_nick)
async def msg_new_nick(msg: Message, state: FSMContext) -> None:
    uid = msg.from_user.id
    u = db.ensure_user(uid, msg.from_user.username)
    now = time.time()
    last_change = float(u["last_nick_change_at"] or 0.0)
    if last_change > 0 and (now - last_change) < NICK_COOLDOWN_SECONDS:
        await state.clear()
        await msg.answer("⏳ Ник можно менять только раз в 15 дней.", reply_markup=profile_kb())
        return

    raw = (msg.text or "").strip()
    if len(raw) < 2 or len(raw) > 24 or "\n" in raw:
        await msg.answer("Ник должен быть от 2 до 24 символов без переносов строки. Попробуй ещё раз:")
        return

    with db.get_connection() as conn:
        conn.execute(
            "UPDATE users SET custom_nick = ?, last_nick_change_at = ? WHERE user_id = ?",
            (raw, now, uid),
        )
        conn.commit()
    await state.clear()
    await msg.answer(
        f"✅ Ник изменён на <b>{raw}</b> (следующая смена через 15 дней).",
        reply_markup=profile_kb(),
        parse_mode="HTML",
    )


@dp.callback_query(F.data == "go:craft")
async def cb_craft(call: CallbackQuery) -> None:
    txt = do_craft(call.from_user.id)
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=f"🔨 Ещё раз ({CRAFT_COST_RUB}р)", callback_data="go:craft")],
            [InlineKeyboardButton(text="⬅️ Назад", callback_data="go:home")],
        ]
    )
    await call.message.edit_text(txt, reply_markup=kb, parse_mode="HTML")
    await call.answer()


@dp.callback_query(F.data == "go:guide")
async def cb_guide(call: CallbackQuery) -> None:
    await call.message.edit_text(guide_text(), reply_markup=back_kb(), parse_mode="HTML")
    await call.answer()


@dp.callback_query(F.data == "go:biz")
async def cb_biz(call: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await show_biz(call.message, call.from_user.id, edit=True)
    await call.answer()


@dp.callback_query(F.data.in_({"go:jobs", "jb:list"}))
async def cb_jobs(call: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await show_jobs(call.message, call.from_user.id, edit=True)
    await call.answer()


@dp.callback_query(F.data.startswith("jb:open:"))
async def cb_jb_open(call: CallbackQuery) -> None:
    job_key = call.data.split(":")[2]
    await show_job_card(call.message, call.from_user.id, job_key, edit=True)
    await call.answer()


@dp.callback_query(F.data.startswith("jb:run:"))
async def cb_jb_run(call: CallbackQuery) -> None:
    job_key = call.data.split(":")[2]
    uid = call.from_user.id
    u = db.ensure_user(uid, call.from_user.username)
    j = JOBS[job_key]

    if int(u["level"]) < int(j["req_lvl"]):
        await call.answer(f"Нужен {j['req_lvl']} уровень!", show_alert=True)
        return
    if uid in busy:
        await call.answer("Ты уже на смене!", show_alert=True)
        return

    now = time.time()
    cd_rem = job_cd_until.get((uid, job_key), 0.0) - now
    if cd_rem > 0:
        await call.answer(f"КД работы: ещё {cd_rem:.1f} сек.", show_alert=True)
        return

    st_cost = float(j["stamina_cost"])
    if j["res_work"]:
        rst = db.get_resource_stamina(uid, j["res_work"])
        if rst < st_cost:
            await call.answer("Не хватает стамины локации!", show_alert=True)
            return
    else:
        if float(u["main_stamina"]) < st_cost:
            await call.answer("Не хватает основной стамины!", show_alert=True)
            return

    busy.add(uid)
    await call.answer()
    await call.message.edit_text(f"⏳ <b>{j['title']}</b> ({j['action']}) — {j['sec']} сек...", parse_mode="HTML")
    try:
        await asyncio.sleep(float(j["sec"]))
    finally:
        busy.discard(uid)

    job_cd_until[(uid, job_key)] = time.time() + float(j["cd"])

    if j["res_work"]:
        rst = db.get_resource_stamina(uid, j["res_work"])
        db.set_resource_stamina(uid, j["res_work"], rst - st_cost)
    else:
        db.set_main_stamina(uid, float(u["main_stamina"]) - st_cost)

    pay = random.randint(int(j["min_pay"]), int(j["max_pay"]))
    dropped = random.uniform(0.0, 100.0) <= float(j["drop_chance"])
    drop_line = ""
    if dropped and j["res_key"]:
        db.add_item(uid, j["res_key"], 1)
        drop_line = f"\n📦 Выпало: <b>{ITEM_TITLES[j['res_key']]} +1</b>"

    if j["biz"]:
        credit_limited_biz(j["biz"], int(round(pay * 0.05)))
    if int(j["req_lvl"]) > 1:
        credit_limited_biz("taxi", int(round(pay * 0.03)))

    lvl_txt = add_xp_rub(uid, pay, int(j["xp"]))
    await call.message.edit_text(
        f"✅ <b>{j['title']}</b>\n💵 +{pay} руб. | ✨ +{j['xp']} XP | ⏱ КД {j['cd']}с{drop_line}{lvl_txt}",
        reply_markup=job_action_kb(job_key),
        parse_mode="HTML",
    )


@dp.callback_query(F.data == "go:bank")
async def cb_bank(call: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await show_bank(call.message, call.from_user.id, edit=True)
    await call.answer()


@dp.callback_query(F.data == "go:mkt")
async def cb_mkt(call: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await show_market(call.message, call.from_user.id, edit=True)
    await call.answer()


@dp.callback_query(F.data == "go:donate")
async def cb_donate(call: CallbackQuery) -> None:
    await show_donate(call.message, call.from_user.id, edit=True)
    await call.answer()


@dp.callback_query(F.data.startswith("dn:b:"))
async def cb_dn_buy(call: CallbackQuery) -> None:
    k, uid = call.data.split(":")[2], call.from_user.id
    it = DONATE_SHOP[k]
    if int(db.ensure_user(uid)["dollars"]) < int(it["usd"]):
        await call.answer("Не хватает долларов ($)! Выдай в /admin.", show_alert=True)
        return
    with db.get_connection() as conn:
        conn.execute("UPDATE users SET dollars = dollars - ? WHERE user_id = ?", (int(it["usd"]), uid))
        if it["rub"]:
            conn.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (int(it["rub"]), uid))
        if it["food"]:
            f = int(it["food"])
            conn.execute("UPDATE users SET small_food = small_food + ?, big_food = big_food + ? WHERE user_id = ?", (f, f, uid))
        conn.commit()
    await call.answer("Куплено!", show_alert=True)
    await show_donate(call.message, uid, edit=True)


@dp.callback_query(F.data.startswith("bz:pv:"))
async def cb_pbiz_view(call: CallbackQuery) -> None:
    key, uid = call.data.split(":")[2], call.from_user.id
    meta, now = PERSONAL_BIZ[key], time.time()
    with db.get_connection() as conn:
        row = conn.execute("SELECT * FROM user_businesses WHERE user_id=? AND biz_key=?", (uid, key)).fetchone()
    rows = []
    if not row:
        txt = f"🏢 <b>{meta['title']}</b>\nЦена: <b>{meta['cost']} руб.</b> | Доход: <b>{meta['hourly']} руб./ч</b>"
        rows.append([InlineKeyboardButton(text=f"Купить ({meta['cost']}р)", callback_data=f"bz:pb:{key}")])
    else:
        lvl = int(row["level"])
        hr = int(round(meta["hourly"] * (1.0 + lvl * 0.55)))
        el = min(12 * 3600.0, max(0.0, now - float(row["last_collect_at"])))
        pend = int(row["accrued"]) + int((el / 3600.0) * hr)
        txt = f"🏢 <b>{meta['title']}</b> (Ур. <b>{lvl}/5</b>)\nДоход: <b>{hr} руб./ч</b> | К сбору: <b>{pend} руб.</b>"
        rows.append([InlineKeyboardButton(text="💵 Забрать", callback_data=f"bz:pc:{key}")])
        if lvl < 5:
            up_c = int(round(meta["cost"] * (0.7 + lvl * 0.65)))
            rows.append([InlineKeyboardButton(text=f"⬆️ Ап {lvl + 1} ({up_c}р)", callback_data=f"bz:pu:{key}")])
    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="go:biz")])
    await call.message.edit_text(txt, reply_markup=InlineKeyboardMarkup(inline_keyboard=rows), parse_mode="HTML")
    await call.answer()


@dp.callback_query(F.data.startswith("bz:pb:"))
async def cb_pbiz_buy(call: CallbackQuery) -> None:
    key, uid = call.data.split(":")[2], call.from_user.id
    cost = int(PERSONAL_BIZ[key]["cost"])
    if int(db.ensure_user(uid)["balance"]) < cost:
        await call.answer("Не хватает рублей!", show_alert=True); return
    with db.get_connection() as conn:
        if conn.execute("SELECT 1 FROM user_businesses WHERE user_id=? AND biz_key=?", (uid, key)).fetchone(): return
        conn.execute("UPDATE users SET balance = balance - ? WHERE user_id = ?", (cost, uid))
        conn.execute("INSERT INTO user_businesses VALUES (?, ?, 0, 0, ?)", (uid, key, time.time())); conn.commit()
    await call.answer("Куплено!", show_alert=True); await cb_pbiz_view(call)


@dp.callback_query(F.data.startswith("bz:pc:"))
async def cb_pbiz_collect(call: CallbackQuery) -> None:
    key, uid, now = call.data.split(":")[2], call.from_user.id, time.time()
    meta = PERSONAL_BIZ[key]
    with db.get_connection() as conn:
        row = conn.execute("SELECT * FROM user_businesses WHERE user_id=? AND biz_key=?", (uid, key)).fetchone()
        if not row: return
        lvl = int(row["level"])
        hr = int(round(meta["hourly"] * (1.0 + lvl * 0.55)))
        el = min(12 * 3600.0, max(0.0, now - float(row["last_collect_at"])))
        pend = int(row["accrued"]) + int((el / 3600.0) * hr)
        conn.execute("UPDATE user_businesses SET accrued=0, last_collect_at=? WHERE user_id=? AND biz_key=?", (now, uid, key))
        conn.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (pend, uid)); conn.commit()
    await call.answer(f"+{pend} руб.!", show_alert=True); await cb_pbiz_view(call)


@dp.callback_query(F.data.startswith("bz:pu:"))
async def cb_pbiz_up(call: CallbackQuery) -> None:
    key, uid = call.data.split(":")[2], call.from_user.id
    meta = PERSONAL_BIZ[key]
    with db.get_connection() as conn:
        row = conn.execute("SELECT level FROM user_businesses WHERE user_id=? AND biz_key=?", (uid, key)).fetchone()
        if not row or int(row["level"]) >= 5: return
        lvl = int(row["level"])
        up_c = int(round(meta["cost"] * (0.7 + lvl * 0.65)))
        if int(db.ensure_user(uid)["balance"]) < up_c:
            await call.answer("Не хватает рублей!", show_alert=True); return
        conn.execute("UPDATE users SET balance = balance - ? WHERE user_id = ?", (up_c, uid))
        conn.execute("UPDATE user_businesses SET level = ? WHERE user_id=? AND biz_key=?", (lvl + 1, uid, key)); conn.commit()
    await call.answer("Уровень повышен!", show_alert=True); await cb_pbiz_view(call)


@dp.callback_query(F.data.startswith("bz:lv:"))
async def cb_lbiz_view(call: CallbackQuery) -> None:
    key, uid = call.data.split(":")[2], call.from_user.id
    meta = LIMITED_BIZ[key]
    with db.get_connection() as conn:
        ub = conn.execute("SELECT * FROM unique_businesses WHERE biz_key = ?", (key,)).fetchone()
    oid = int(ub["owner_id"]) if ub and ub["owner_id"] is not None else None
    sp = ub["sell_price"] if ub else None
    rows = []
    if oid is None:
        txt = f"👑 <b>{meta['title']}</b>\n{meta['desc']}\nУр. от <b>{meta['req_lvl']}</b> | Цена: <b>{meta['cost']} руб.</b>"
        rows.append([InlineKeyboardButton(text=f"Выкупить ({meta['cost']}р)", callback_data=f"bz:lb:{key}")])
    elif oid == uid:
        lvl, acc = int(ub["level"]), int(ub["accrued"])
        txt = f"👑 <b>{meta['title']}</b> (Ур. <b>{lvl}/5</b>)\nНакоплено: <b>{acc} руб.</b>\nПродажа: <b>{f'{sp} руб.' if sp else 'нет'}</b>"
        rows.append([InlineKeyboardButton(text="💵 Забрать", callback_data=f"bz:lc:{key}")])
        if lvl < 5:
            up_c = int(round(meta["cost"] * (0.5 + lvl * 0.45)))
            rows.append([InlineKeyboardButton(text=f"⬆️ Ап {lvl + 1} ({up_c}р)", callback_data=f"bz:lu:{key}")])
        rows.append([InlineKeyboardButton(text="❌ Снять с продажи" if sp else "🏷 Продать", callback_data=f"bz:ls0:{key}" if sp else f"bz:ls1:{key}")])
    elif sp is not None:
        txt = f"👑 <b>{meta['title']}</b>\nВладелец продаёт за <b>{sp} руб.</b>"
        rows.append([InlineKeyboardButton(text=f"Купить за {sp}р", callback_data=f"bz:lbs:{key}")])
    else:
        txt = f"👑 <b>{meta['title']}</b>\n{meta['desc']}\n🔒 Уже занят на сервере."
    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="go:biz")])
    await call.message.edit_text(txt, reply_markup=InlineKeyboardMarkup(inline_keyboard=rows), parse_mode="HTML")
    await call.answer()


@dp.callback_query(F.data.startswith("bz:lb:"))
async def cb_lbiz_buy(call: CallbackQuery) -> None:
    key, uid = call.data.split(":")[2], call.from_user.id
    u, meta = db.ensure_user(uid), LIMITED_BIZ[key]
    if int(u["level"]) < int(meta["req_lvl"]):
        await call.answer(f"Нужен {meta['req_lvl']} уровень!", show_alert=True); return
    if int(u["balance"]) < int(meta["cost"]):
        await call.answer("Не хватает рублей!", show_alert=True); return
    with db.get_connection() as conn:
        ub = conn.execute("SELECT owner_id FROM unique_businesses WHERE biz_key = ?", (key,)).fetchone()
        if ub and ub["owner_id"] is not None:
            await call.answer("Уже занят!", show_alert=True); return
        conn.execute("UPDATE users SET balance = balance - ? WHERE user_id = ?", (int(meta["cost"]), uid))
        conn.execute("UPDATE unique_businesses SET owner_id=?, level=0, accrued=0, sell_price=NULL WHERE biz_key=?", (uid, key)); conn.commit()
    await call.answer("Бизнес твой!", show_alert=True); await cb_lbiz_view(call)


@dp.callback_query(F.data.startswith("bz:lc:"))
async def cb_lbiz_collect(call: CallbackQuery) -> None:
    key, uid = call.data.split(":")[2], call.from_user.id
    with db.get_connection() as conn:
        ub = conn.execute("SELECT owner_id, accrued FROM unique_businesses WHERE biz_key = ?", (key,)).fetchone()
        if not ub or int(ub["owner_id"] or 0) != uid: return
        acc = int(ub["accrued"])
        conn.execute("UPDATE unique_businesses SET accrued = 0 WHERE biz_key = ?", (key,))
        conn.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (acc, uid)); conn.commit()
    await call.answer(f"+{acc} руб.!", show_alert=True); await cb_lbiz_view(call)


@dp.callback_query(F.data.startswith("bz:lu:"))
async def cb_lbiz_up(call: CallbackQuery) -> None:
    key, uid = call.data.split(":")[2], call.from_user.id
    meta = LIMITED_BIZ[key]
    with db.get_connection() as conn:
        ub = conn.execute("SELECT owner_id, level FROM unique_businesses WHERE biz_key = ?", (key,)).fetchone()
        if not ub or int(ub["owner_id"] or 0) != uid or int(ub["level"]) >= 5: return
        lvl = int(ub["level"])
        up_c = int(round(meta["cost"] * (0.5 + lvl * 0.45)))
        if int(db.ensure_user(uid)["balance"]) < up_c:
            await call.answer("Не хватает рублей!", show_alert=True); return
        conn.execute("UPDATE users SET balance = balance - ? WHERE user_id = ?", (up_c, uid))
        conn.execute("UPDATE unique_businesses SET level = ? WHERE biz_key = ?", (lvl + 1, key)); conn.commit()
    await call.answer("Уровень повышен!", show_alert=True); await cb_lbiz_view(call)


@dp.callback_query(F.data.startswith("bz:ls1:"))
async def cb_lbiz_sell_start(call: CallbackQuery, state: FSMContext) -> None:
    await state.update_data(ls_key=call.data.split(":")[2])
    await state.set_state(BotStates.waiting_lbiz_price)
    await call.message.edit_text("🏷 Введи цену продажи бизнеса числом:")
    await call.answer()


@dp.message(BotStates.waiting_lbiz_price)
async def msg_lbiz_sell_price(msg: Message, state: FSMContext) -> None:
    if not msg.text or not msg.text.strip().isdigit() or int(msg.text.strip()) <= 0:
        await msg.answer("Введи положительное число."); return
    price = int(msg.text.strip())
    key = (await state.get_data())["ls_key"]
    with db.get_connection() as conn:
        conn.execute("UPDATE unique_businesses SET sell_price=? WHERE biz_key=? AND owner_id=?", (price, key, msg.from_user.id)); conn.commit()
    await state.clear()
    await msg.answer(f"✅ Выставлено на продажу за <b>{price} руб.</b>", parse_mode="HTML")


@dp.callback_query(F.data.startswith("bz:ls0:"))
async def cb_lbiz_sell_cancel(call: CallbackQuery) -> None:
    with db.get_connection() as conn:
        conn.execute("UPDATE unique_businesses SET sell_price=NULL WHERE biz_key=? AND owner_id=?", (call.data.split(":")[2], call.from_user.id)); conn.commit()
    await call.answer("Снято с продажи!", show_alert=True); await cb_lbiz_view(call)


@dp.callback_query(F.data.startswith("bz:lbs:"))
async def cb_lbiz_buy_seller(call: CallbackQuery) -> None:
    key, uid = call.data.split(":")[2], call.from_user.id
    with db.get_connection() as conn:
        ub = conn.execute("SELECT owner_id, sell_price FROM unique_businesses WHERE biz_key = ?", (key,)).fetchone()
        if not ub or ub["sell_price"] is None or ub["owner_id"] is None: return
        oid, pr = int(ub["owner_id"]), int(ub["sell_price"])
        if int(db.ensure_user(uid)["balance"]) < pr:
            await call.answer("Не хватает рублей!", show_alert=True); return
        conn.execute("UPDATE users SET balance = balance - ? WHERE user_id = ?", (pr, uid))
        conn.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (pr, oid))
        conn.execute("UPDATE unique_businesses SET owner_id=?, sell_price=NULL WHERE biz_key=?", (uid, key)); conn.commit()
    await call.answer("Бизнес куплен!", show_alert=True); await cb_lbiz_view(call)


@dp.callback_query(F.data.startswith("bnk:d:"))
async def cb_bank_dep(call: CallbackQuery, state: FSMContext) -> None:
    val, uid = call.data.split(":")[2], call.from_user.id
    if val == "c":
        await state.set_state(BotStates.waiting_deposit)
        await call.message.edit_text("✍️ Введи сумму вклада:")
        await call.answer(); return
    amt = int(val)
    if int(db.ensure_user(uid)["balance"]) < amt:
        await call.answer("Не хватает наличных!", show_alert=True); return
    net, fee = deposit_bank(uid, amt)
    await call.answer(f"Вложено +{net}р (1% ком.: {fee}р)", show_alert=True)
    await show_bank(call.message, uid, edit=True)


@dp.message(BotStates.waiting_deposit)
async def msg_bank_dep(msg: Message, state: FSMContext) -> None:
    if not msg.text or not msg.text.strip().isdigit() or int(msg.text.strip()) <= 0:
        await msg.answer("Введи положительное число."); return
    amt, uid = int(msg.text.strip()), msg.from_user.id
    if int(db.ensure_user(uid)["balance"]) < amt:
        await msg.answer("Не хватает наличных."); return
    net, fee = deposit_bank(uid, amt)
    await state.clear()
    await msg.answer(f"✅ Зачислено <b>+{net} руб.</b> (ком. {fee} руб.)", parse_mode="HTML")


@dp.callback_query(F.data == "bnk:w")
async def cb_bank_wd(call: CallbackQuery) -> None:
    uid = call.from_user.id
    bv = int(db.ensure_user(uid)["bank"])
    if bv <= 0:
        await call.answer("В банке пусто!", show_alert=True); return
    with db.get_connection() as conn:
        conn.execute("UPDATE users SET balance = balance + ?, bank = 0 WHERE user_id = ?", (bv, uid)); conn.commit()
    await call.answer(f"Снято {bv} руб.!", show_alert=True)
    await show_bank(call.message, uid, edit=True)


@dp.callback_query(F.data.startswith("mks:"))
async def cb_mks(call: CallbackQuery, state: FSMContext) -> None:
    await state.update_data(m_item=call.data.split(":")[1])
    await state.set_state(BotStates.waiting_mkt_price)
    await call.message.edit_text("Шаг 1/2: введи цену за 1 шт. числом:")
    await call.answer()


@dp.message(BotStates.waiting_mkt_price)
async def msg_mkt_price(msg: Message, state: FSMContext) -> None:
    if not msg.text or not msg.text.strip().isdigit() or int(msg.text.strip()) <= 0:
        await msg.answer("Введи положительное число."); return
    await state.update_data(m_price=int(msg.text.strip()))
    await state.set_state(BotStates.waiting_mkt_qty)
    await msg.answer("Шаг 2/2: введи количество штук:")


@dp.message(BotStates.waiting_mkt_qty)
async def msg_mkt_qty(msg: Message, state: FSMContext) -> None:
    if not msg.text or not msg.text.strip().isdigit() or int(msg.text.strip()) <= 0:
        await msg.answer("Введи положительное число."); return
    qty, uid = int(msg.text.strip()), msg.from_user.id
    d = await state.get_data()
    inv = db.get_inventory(uid)
    if inv.get(d["m_item"], 0) < qty:
        await msg.answer("Не хватает штук."); return
    db.add_item(uid, d["m_item"], -qty)
    with db.get_connection() as conn:
        conn.execute(
            "INSERT INTO craft_market_lots (seller_id, item_key, qty, price_per_unit, created_at) VALUES (?, ?, ?, ?, ?)",
            (uid, d["m_item"], qty, d["m_price"], time.time()),
        )
        conn.commit()
    await state.clear()
    await msg.answer("✅ Лот выставлен!", reply_markup=back_kb())


@dp.callback_query(F.data.startswith("mkb:"))
async def cb_mkb(call: CallbackQuery) -> None:
    lot_id, uid = int(call.data.split(":")[1]), call.from_user.id
    with db.get_connection() as conn:
        lot = conn.execute("SELECT * FROM craft_market_lots WHERE lot_id=?", (lot_id,)).fetchone()
        if not lot or int(lot["seller_id"]) == uid: return
        pr = int(lot["price_per_unit"])
        if int(db.ensure_user(uid)["balance"]) < pr:
            await call.answer("Не хватает рублей!", show_alert=True); return
        fee = int(round(pr * 0.05))
        conn.execute("UPDATE users SET balance = balance - ? WHERE user_id = ?", (pr, uid))
        conn.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (pr - fee, int(lot["seller_id"])))
        if int(lot["qty"]) > 1:
            conn.execute("UPDATE craft_market_lots SET qty = qty - 1 WHERE lot_id = ?", (lot_id,))
        else:
            conn.execute("DELETE FROM craft_market_lots WHERE lot_id = ?", (lot_id,))
        conn.commit()
    credit_limited_biz("market", fee)
    db.add_item(uid, lot["item_key"], 1)
    await call.answer("Куплено!", show_alert=True)
    await show_market(call.message, uid, edit=True)


@dp.callback_query(F.data == "go:dice")
async def cb_dice(call: CallbackQuery) -> None:
    uid, bet = call.from_user.id, 100
    if int(db.ensure_user(uid)["balance"]) < bet:
        await call.answer("Нужно минимум 100 руб.!", show_alert=True); return
    with db.get_connection() as conn:
        conn.execute("UPDATE users SET balance = balance - ? WHERE user_id = ?", (bet, uid)); conn.commit()
    p, d = random.randint(2, 12), random.randint(2, 12)
    if p > d:
        with db.get_connection() as conn:
            conn.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (bet * 2, uid)); conn.commit()
        res = f"🎲 Победа {p} vs {d}! +{bet} руб."
    elif p == d:
        with db.get_connection() as conn:
            conn.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (bet, uid)); conn.commit()
        res = f"🎲 Ничья {p}:{d}. Возврат {bet} руб."
    else:
        db.add_casino_treasury(bet)
        credit_limited_biz("casino", bet)
        res = f"🎲 Проигрыш {p} vs {d}. -{bet} руб."
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🔄 Ещё (100р)", callback_data="go:dice")],
            [InlineKeyboardButton(text="⬅️ Назад", callback_data="go:home")],
        ]
    )
    await call.message.edit_text(res, reply_markup=kb)
    await call.answer()


@dp.message(F.text)
async def on_text(msg: Message, state: FSMContext) -> None:
    await state.clear()
    low = (msg.text or "").strip().lower()
    uid, uname = msg.from_user.id, msg.from_user.username
    if "профиль" in low:
        await msg.answer(profile_text(uid, uname), reply_markup=profile_kb(), parse_mode="HTML")
    elif "крафт" in low:
        await msg.answer(do_craft(uid), reply_markup=back_kb(), parse_mode="HTML")
    elif "гайд" in low:
        await msg.answer(guide_text(), reply_markup=back_kb(), parse_mode="HTML")
    elif "бизнес" in low:
        await show_biz(msg, uid, edit=False)
    elif "работа" in low or "работы" in low:
        await show_jobs(msg, uid, edit=False)
    elif "банк" in low:
        await show_bank(msg, uid, edit=False)
    elif "рынок" in low:
        await show_market(msg, uid, edit=False)
    elif "донат" in low:
        await show_donate(msg, uid, edit=False)
    else:
        await msg.answer(home_text(), reply_markup=home_kb(), parse_mode="HTML")


async def main() -> None:
    token = os.getenv("BOT_TOKEN", "")
    if not token:
        raise RuntimeError("Не задан BOT_TOKEN!")
    db.init_db()
    port = int(os.getenv("PORT", "10000"))
    app = web.Application()
    app.router.add_get("/", lambda r: web.Response(text="OK"))
    app.router.add_get("/health", lambda r: web.Response(text="OK"))
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", port).start()
    await dp.start_polling(Bot(token=token))


if __name__ == "__main__":
    asyncio.run(main())
