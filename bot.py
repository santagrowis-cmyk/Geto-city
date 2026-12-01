import asyncio
import logging
import os
import random
import time
from typing import Dict, List, Optional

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

import config
import database as db

logging.basicConfig(level=logging.INFO)

WORK_META: Dict[int, dict] = {
    1: {"key": "mine", "title": "⛏ Шахта", "kind": "resource", "duration": 3, "cd": 5, "stamina": 15, "payout": 120, "xp": 35, "drops": ["ore"]},
    2: {"key": "factory", "title": "🏭 Завод", "kind": "resource", "duration": 4, "cd": 6, "stamina": 18, "payout": 220, "xp": 55, "drops": ["part", "metal"]},
    3: {"key": "bonus_3", "title": "🎁 Бонус 3 ур.", "kind": "bonus", "bonus": 2000, "xp": 80},
    4: {"key": "bonus_4", "title": "🎁 Бонус 4 ур.", "kind": "bonus", "bonus": 3000, "xp": 100},
    5: {"key": "farm", "title": "🌾 Ферма", "kind": "resource", "duration": 5, "cd": 7, "stamina": 20, "payout": 400, "xp": 130, "drops": ["wheat", "corn", "flax"]},
    6: {"key": "bonus_6", "title": "🎁 Бонус 6 ур.", "kind": "bonus", "bonus": 5000, "xp": 160},
    7: {"key": "bonus_7", "title": "🎁 Бонус 7 ур.", "kind": "bonus", "bonus": 7500, "xp": 190},
    8: {"key": "builder", "title": "🧱 Строитель", "kind": "main", "duration": 5, "cd": 8, "stamina": 20, "payout": 1100, "xp": 230},
    9: {"key": "bonus_9", "title": "🎁 Бонус 9 ур.", "kind": "bonus", "bonus": 11000, "xp": 270},
    10: {"key": "trucker", "title": "🚛 Дальнобойщик", "kind": "main", "duration": 6, "cd": 9, "stamina": 22, "payout": 1800, "xp": 320},
    11: {"key": "bonus_11", "title": "🎁 Бонус 11 ур.", "kind": "bonus", "bonus": 16000, "xp": 370},
    12: {"key": "bonus_12", "title": "🎁 Бонус 12 ур.", "kind": "bonus", "bonus": 22000, "xp": 420},
    13: {"key": "bonus_13", "title": "🎁 Бонус 13 ур.", "kind": "bonus", "bonus": 30000, "xp": 480},
    14: {"key": "mechanic", "title": "🔩 Механик", "kind": "main", "duration": 7, "cd": 10, "stamina": 25, "payout": 3200, "xp": 550},
    15: {"key": "bonus_15", "title": "🎁 Бонус 15 ур.", "kind": "bonus", "bonus": 42000, "xp": 620},
    16: {"key": "bonus_16", "title": "🎁 Бонус 16 ур.", "kind": "bonus", "bonus": 55000, "xp": 700},
    17: {"key": "collector", "title": "🚓 Инкассатор", "kind": "main", "duration": 8, "cd": 11, "stamina": 28, "payout": 5500, "xp": 800},
    18: {"key": "bonus_18", "title": "🎁 Бонус 18 ур.", "kind": "bonus", "bonus": 75000, "xp": 900},
    19: {"key": "bonus_19", "title": "🎁 Бонус 19 ур.", "kind": "bonus", "bonus": 100000, "xp": 1050},
    20: {"key": "dealer_mgr", "title": "🚘 Менеджер автосалона", "kind": "main", "duration": 10, "cd": 12, "stamina": 30, "payout": 10000, "xp": 1500},
}

RAW_ITEM_NAMES = {
    "ore": "🪨 Руда",
    "part": "⚙️ Деталь",
    "metal": "🔩 Металлолом",
    "wheat": "🌾 Пшеница",
    "corn": "🌽 Кукуруза",
    "flax": "🌿 Лён",
}

CRAFTED_ITEM_NAMES = {
    "alloy": "🛡 Сплав",
    "bread": "🥖 Крафтовый паёк",
    "tuning_kit": "🧰 Тюнинг-комплект",
}

ALL_ITEM_NAMES = {**RAW_ITEM_NAMES, **CRAFTED_ITEM_NAMES}

CRAFT_RECIPES = {
    "alloy": {"title": "🛡 Сплав", "inputs": {"ore": 2, "metal": 1}, "out_qty": 1},
    "bread": {"title": "🥖 Крафтовый паёк", "inputs": {"wheat": 2, "corn": 1}, "out_qty": 1},
    "tuning_kit": {"title": "🧰 Тюнинг-комплект", "inputs": {"part": 2, "flax": 1}, "out_qty": 1},
}

NPC_BUY_PRICES = {
    "ore": 60,
    "part": 110,
    "metal": 85,
    "wheat": 130,
    "corn": 145,
    "flax": 160,
}

TOOL_PRICES = {
    "common": 500,
    "rare": 1800,
    "epic": 5500,
    "legendary": 18000,
    "mythic": 60000,
}

# Обычные (нелимитированные) бизнесы — доступны каждому игроку
PERSONAL_BIZ = {
    "coffee": {
        "title": "☕ Кофейня",
        "buy_cost": 3000,
        "base_hourly": 350,
        "desc": "Нелимитированный бизнес. Почасовой доход и прокачка 0–5 ур.",
    },
    "restaurant": {
        "title": "🍽 Ресторан",
        "buy_cost": 15000,
        "base_hourly": 1600,
        "desc": "Нелимитированный бизнес. Почасовой доход и прокачка 0–5 ур.",
    },
}

# Лимитированные бизнесы — строго 1 владелец на сервер.
# Прибыль идёт от активности игроков, БЕЗ отъёма денег у новичков/работников.
LIMITED_BIZ = {
    "casino": {
        "title": "🎰 Казино",
        "buy_cost": 120000,
        "req_level": 1,
        "desc": "1 на сервер. Забирает прибыль с проигрышей и комиссий казино.",
    },
    "bank": {
        "title": "🏦 Банк",
        "buy_cost": 180000,
        "req_level": 1,
        "desc": "1 на сервер. Забирает 1% с депозита + сверху 1% от суммы депозитов (у игроков не списывается).",
    },
    "taxi": {
        "title": "🚕 Таксопарк",
        "buy_cost": 65000,
        "req_level": 1,
        "desc": "1 на сервер. Получает бонус сверху с заказов (у новичков деньги не отнимаются).",
    },
    "freight": {
        "title": "🚛 Грузовой парк (КАМАЗы)",
        "buy_cost": 95000,
        "req_level": 10,
        "desc": "1 на сервер. Получает бонус сверху с заказов дальнобойщиков и аренды КАМАЗов.",
    },
    "construction": {
        "title": "🏗 Строительная компания",
        "buy_cost": 80000,
        "req_level": 8,
        "desc": "1 на сервер (для строителей). Получает бонус сверху со строительных смен.",
    },
    "dealership": {
        "title": "🚘 Автосалон",
        "buy_cost": 220000,
        "req_level": 20,
        "desc": "1 на сервер (высшая работа). Получает бонус сверху с элитных/автосалонных смен.",
    },
    "market": {
        "title": "🛒 Маркет",
        "buy_cost": 110000,
        "req_level": 1,
        "desc": "1 на сервер. Получает 5% комиссии со сделок на рынке.",
    },
}

DONATE_ITEMS = {
    "rub_10k": {"title": "💵 10 000 руб.", "price_usd": 5, "kind": "rub", "val": 10000},
    "rub_50k": {"title": "💰 50 000 руб.", "price_usd": 20, "kind": "rub", "val": 50000},
    "food_pack": {"title": "🍔🍖 Набор хавчика (5+5)", "price_usd": 4, "kind": "food", "val": 5},
    "biz_coffee": {"title": "☕ Купить/апнуть Кофейню", "price_usd": 10, "kind": "personal_biz", "biz_key": "coffee"},
    "biz_rest": {"title": "🍽 Купить/апнуть Ресторан", "price_usd": 25, "kind": "personal_biz", "biz_key": "restaurant"},
}

user_work_cd_until: Dict[int, float] = {}
active_work_users: set[int] = set()
claimed_bonuses: set[tuple[int, int]] = set()
active_bj_games: Dict[int, dict] = {}


class GameStates(StatesGroup):
    waiting_casino_bet = State()
    waiting_bank_amount = State()
    waiting_market_price = State()
    waiting_market_qty = State()
    waiting_craft_price = State()
    waiting_craft_qty = State()
    waiting_limited_sell_price = State()
    waiting_admin_input = State()


def xp_needed_for_level(level: int) -> int:
    return 120 + (level - 1) * 140


def personal_biz_hourly(biz_key: str, level: int) -> int:
    base = PERSONAL_BIZ[biz_key]["base_hourly"]
    return int(round(base * (1.0 + level * 0.55)))


def personal_biz_upgrade_cost(biz_key: str, level: int) -> int:
    base = PERSONAL_BIZ[biz_key]["buy_cost"]
    return int(round(base * (0.7 + level * 0.65)))


def limited_biz_upgrade_cost(biz_key: str, level: int) -> int:
    base = LIMITED_BIZ[biz_key]["buy_cost"]
    return int(round(base * (0.5 + level * 0.45)))


def _credit_limited_biz(biz_key: str, amount: int) -> None:
    if amount <= 0:
        return
    with db.get_connection() as conn:
        row = conn.execute("SELECT owner_id FROM unique_businesses WHERE biz_key = ?", (biz_key,)).fetchone()
        if row and row["owner_id"] is not None:
            conn.execute(
                "UPDATE unique_businesses SET accrued = accrued + ? WHERE biz_key = ?",
                (amount, biz_key),
            )
            conn.commit()


def text_menu_kb() -> ReplyKeyboardMarkup:
    rows = [
        [KeyboardButton(text="👤 Профиль"), KeyboardButton(text="🛠 Работы")],
        [KeyboardButton(text="🎒 Инвентарь"), KeyboardButton(text="🔧 Инструменты")],
        [KeyboardButton(text="🏢 Бизнесы"), KeyboardButton(text="🏦 Банк")],
        [KeyboardButton(text="🛒 Рынок"), KeyboardButton(text="💎 Крафт-рынок")],
        [KeyboardButton(text="🎰 Казино"), KeyboardButton(text="💵 Донат")],
        [KeyboardButton(text="📋 Меню"), KeyboardButton(text="⚙️ Админ")],
    ]
    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True)


def _render_text_menu() -> str:
    return (
        "┏━━━━━━━━━━━━━━━━━━━━━━┓\n"
        "   🏙 <b>GETO CITY — ГЛАВНОЕ МЕНЮ</b>\n"
        "┗━━━━━━━━━━━━━━━━━━━━━━┛\n"
        "👤 <b>Профиль</b> — уровень, рубли, доллары, выносливость\n"
        "🛠 <b>Работы</b> — шахта, завод, ферма и старшие работы\n"
        "🎒 <b>Инвентарь</b> — хавчик, крафт и ресурсы\n"
        "🔧 <b>Инструменты</b> — буст дохода и сокращение КД\n"
        "🏢 <b>Бизнесы</b> — обычные и лимитированные (1 на сервер)\n"
        "🏦 <b>Банк</b> — депозиты и снятие\n"
        "🛒 <b>Рынок</b> — торговля ресурсами между игроками\n"
        "💎 <b>Крафт-рынок</b> — продажа скрафченных вещей\n"
        "🎰 <b>Казино</b> — 21 очко и кости\n"
        "💵 <b>Донат</b> — магазин за доллары ($)\n"
        "⚙️ <b>Админ</b> — панель тестов и выдачи"
    )


def _grant_xp_and_balance(user_id: int, rub_delta: int, xp_delta: int) -> str:
    row = db.ensure_user(user_id)
    bal = int(row["balance"]) + rub_delta
    lvl = int(row["level"])
    xp = int(row["xp"]) + xp_delta
    leveled_up = []

    while lvl < config.MAX_LEVEL:
        need = xp_needed_for_level(lvl)
        if xp >= need:
            xp -= need
            lvl += 1
            leveled_up.append(lvl)
        else:
            break

    with db.get_connection() as conn:
        conn.execute(
            "UPDATE users SET balance = ?, level = ?, xp = ? WHERE user_id = ?",
            (bal, lvl, xp, user_id),
        )
        conn.commit()

    msg = ""
    if leveled_up:
        msg += f"\n🎉 <b>Новый уровень: {lvl}!</b>"
        for new_lvl in leveled_up:
            meta = WORK_META.get(new_lvl)
            if meta and meta["kind"] == "bonus" and (user_id, new_lvl) not in claimed_bonuses:
                claimed_bonuses.add((user_id, new_lvl))
                bonus = int(meta["bonus"])
                with db.get_connection() as conn:
                    conn.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (bonus, user_id))
                    conn.commit()
                msg += f"\n🎁 Бонус {new_lvl} ур.: <b>+{bonus} руб.</b>"
    return msg


def _apply_tool_modifiers(work_key: str, base_cd: float, base_payout: int, user_id: int) -> tuple[float, int, str]:
    tier = db.get_tool_tier(user_id, work_key)
    if not tier or tier not in config.TOOL_TIERS:
        return base_cd, base_payout, ""
    t = config.TOOL_TIERS[tier]
    cd = max(1.0, base_cd * (1.0 - float(t["cd_reduction"])))
    payout = int(round(base_payout * (1.0 + float(t["income_bonus"]))))
    note = ""
    if t["always_x2"]:
        payout *= 2
        note = " ⚡(Мифик x2)"
    elif float(t["x2_chance"]) > 0 and random.random() < float(t["x2_chance"]):
        payout *= 2
        note = " 🔥(Лега крит x2!)"
    return cd, payout, note


def _render_profile(user_id: int, username: Optional[str]) -> str:
    u = db.ensure_user(user_id, username)
    lvl = int(u["level"])
    need_xp = xp_needed_for_level(lvl) if lvl < config.MAX_LEVEL else 0
    xp_line = f"{u['xp']}/{need_xp}" if lvl < config.MAX_LEVEL else "MAX"
    st_mine = db.get_resource_stamina(user_id, "mine")
    st_factory = db.get_resource_stamina(user_id, "factory")
    st_farm = db.get_resource_stamina(user_id, "farm")
    return (
        "┏━━━━━━━━━━━━━━━━━━━━━━┓\n"
        "   👤 <b>ПРОФИЛЬ ИГРОКА</b>\n"
        "┗━━━━━━━━━━━━━━━━━━━━━━┛\n"
        f"⭐ Уровень: <b>{lvl}/{config.MAX_LEVEL}</b>  |  ✨ Опыт: <b>{xp_line}</b>\n"
        f"💵 Наличные: <b>{u['balance']} руб.</b>\n"
        f"💲 Доллары: <b>{u['dollars']} $</b>\n"
        f"🏦 В банке: <b>{u['bank']} руб.</b>\n"
        "──────────────────────\n"
        f"🍔 Малый хавчик: <b>{u['small_food']} шт.</b> (+20% осн.)\n"
        f"🍖 Большой хавчик: <b>{u['big_food']} шт.</b> (+50% осн.)\n"
        "──────────────────────\n"
        f"⚡ Осн. выносливость: <b>{u['main_stamina']:.0f}%</b> (реген 3ч)\n"
        f"⛏ Шахта: <b>{st_mine:.0f}%</b>  |  🏭 Завод: <b>{st_factory:.0f}%</b>  |  🌾 Ферма: <b>{st_farm:.0f}%</b>"
    )


# --- Блэкджек ---
CARD_RANKS = [
    ("2", 2), ("3", 3), ("4", 4), ("5", 5), ("6", 6), ("7", 7),
    ("8", 8), ("9", 9), ("10", 10), ("В", 10), ("Д", 10), ("К", 10), ("Т", 11),
]
CARD_SUITS = ["♠", "♥", "♦", "♣"]


def _draw_card() -> tuple[str, int]:
    rank, val = random.choice(CARD_RANKS)
    suit = random.choice(CARD_SUITS)
    return f"{rank}{suit}", val


def _hand_points(cards: List[tuple[str, int]]) -> int:
    total = sum(v for _, v in cards)
    aces = sum(1 for c, _ in cards if c.startswith("Т"))
    while total > 21 and aces > 0:
        total -= 10
        aces -= 1
    return total


def _format_cards(cards: List[tuple[str, int]]) -> str:
    return " ".join(c for c, _ in cards)


dp = Dispatcher()


@dp.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext) -> None:
    await state.clear()
    db.init_db()
    uid = message.from_user.id
    username = message.from_user.username
    db.ensure_user(uid, username)
    intro = (
        "🔥 <b>Добро пожаловать в Geto City!</b>\n"
        "На старт выдано: <b>100 руб.</b>, <b>1 малый хавчик</b> и <b>1 большой хавчик</b>.\n\n"
        + _render_text_menu()
    )
    await message.answer(intro, reply_markup=text_menu_kb(), parse_mode="HTML")


@dp.callback_query(F.data == "nav:menu")
async def cb_nav_menu(call: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await call.message.edit_text(_render_text_menu(), parse_mode="HTML")
    await call.answer()


# ================= РАБОТЫ =================
async def _show_works_group(target_msg: Message, user_id: int, group: str, edit_existing: bool = False) -> None:
    u = db.ensure_user(user_id)
    lvl = int(u["level"])
    now = time.time()
    cd_left = max(0.0, user_work_cd_until.get(user_id, 0.0) - now)
    cd_line = f"\n⏳ Общий КД работ: <b>{cd_left:.1f} сек.</b>" if cd_left > 0 else ""

    rows: List[List[InlineKeyboardButton]] = [
        [
            InlineKeyboardButton(text="⛏ Ресурсы", callback_data="wgrp:res"),
            InlineKeyboardButton(text="🏗 Старшие", callback_data="wgrp:main"),
            InlineKeyboardButton(text="🎁 Бонусы", callback_data="wgrp:bon"),
        ]
    ]

    if group == "bon":
        bon_lines = [
            "┏━━━━━━━━━━━━━━━━━━━━━━┓",
            f"   🎁 <b>БОНУСЫ УРОВНЕЙ (ур. {lvl})</b>",
            "┗━━━━━━━━━━━━━━━━━━━━━━┛",
        ]
        for l_num, meta in sorted(WORK_META.items()):
            if meta["kind"] == "bonus":
                got = "✅" if lvl >= l_num else "🔒"
                bon_lines.append(f"{got} <b>Ур. {l_num}:</b> +{meta['bonus']} руб.")
        rows.append([InlineKeyboardButton(text="⬅️ В главное меню", callback_data="nav:menu")])
        txt = "\n".join(bon_lines)
    else:
        target_kind = "resource" if group == "res" else "main"
        title_grp = "РЕСУРСНЫЕ РАБОТЫ" if group == "res" else "СТАРШИЕ РАБОТЫ"
        lines = [
            "┏━━━━━━━━━━━━━━━━━━━━━━┓",
            f"   🛠 <b>{title_grp} (ур. {lvl})</b>",
            "┗━━━━━━━━━━━━━━━━━━━━━━┛" + cd_line,
        ]
        for w_lvl, meta in sorted(WORK_META.items()):
            if meta["kind"] != target_kind:
                continue
            mark = "✅" if lvl >= w_lvl else "🔒"
            st_kind = "рес." if meta["kind"] == "resource" else "осн."
            lines.append(f"{mark} <b>[{w_lvl} ур.] {meta['title']}</b>\n    💵 {meta['payout']}р | ⚡ {meta['stamina']}% {st_kind} | ⏱ КД {meta['cd']}с")
            rows.append([InlineKeyboardButton(text=f"{mark} [{w_lvl} ур.] {meta['title']}", callback_data=f"work:do:{w_lvl}")])
        rows.append([InlineKeyboardButton(text="⬅️ В главное меню", callback_data="nav:menu")])
        txt = "\n".join(lines)

    kb = InlineKeyboardMarkup(inline_keyboard=rows)
    if edit_existing:
        await target_msg.edit_text(txt, reply_markup=kb, parse_mode="HTML")
    else:
        await target_msg.answer(txt, reply_markup=kb, parse_mode="HTML")


@dp.callback_query(F.data.startswith("wgrp:"))
async def cb_wgrp(call: CallbackQuery) -> None:
    grp = call.data.split(":", 1)[1]
    await _show_works_group(call.message, call.from_user.id, grp, edit_existing=True)
    await call.answer()


@dp.callback_query(F.data.startswith("work:do:"))
async def cb_do_work(call: CallbackQuery) -> None:
    uid = call.from_user.id
    w_lvl = int(call.data.split(":", 2)[2])
    u = db.ensure_user(uid, call.from_user.username)
    if int(u["level"]) < w_lvl:
        await call.answer(f"Нужен {w_lvl} уровень!", show_alert=True)
        return

    if uid in active_work_users:
        await call.answer("Ты уже на смене! Дождись окончания.", show_alert=True)
        return

    now = time.time()
    cd_until = user_work_cd_until.get(uid, 0.0)
    if now < cd_until:
        await call.answer(f"Работы на КД! Осталось {cd_until - now:.1f} сек.", show_alert=True)
        return

    meta = WORK_META[w_lvl]
    back_grp = "res" if meta["kind"] == "resource" else "main"
    st_cost = float(meta["stamina"])
    if meta["kind"] == "resource":
        cur_st = db.get_resource_stamina(uid, meta["key"])
        if cur_st < st_cost:
            await call.answer(f"Мало выносливости ({cur_st:.0f}/{st_cost:.0f})!", show_alert=True)
            return
        db.set_resource_stamina(uid, meta["key"], cur_st - st_cost)
    else:
        cur_st = float(u["main_stamina"])
        if cur_st < st_cost:
            await call.answer(f"Мало основной выносливости ({cur_st:.0f}/{st_cost:.0f})!", show_alert=True)
            return
        db.set_main_stamina(uid, cur_st - st_cost)

    active_work_users.add(uid)
    await call.answer(f"Смена началась ({meta['duration']} сек)...", show_alert=False)
    await call.message.edit_text(
        f"⏳ <b>Идёт смена: {meta['title']}</b>\nОсталось подождать <b>{meta['duration']} сек.</b>...",
        parse_mode="HTML",
    )

    try:
        await asyncio.sleep(float(meta["duration"]))
    finally:
        active_work_users.discard(uid)

    eff_cd, payout, note = _apply_tool_modifiers(meta["key"], float(meta["cd"]), int(meta["payout"]), uid)
    user_work_cd_until[uid] = time.time() + eff_cd

    # Бонусы сверху владельцам лимитированных бизнесов (без снятия с игрока)
    biz_bonus_cut = int(round(payout * 0.05))
    if w_lvl == 8:
        _credit_limited_biz("construction", biz_bonus_cut)
    elif w_lvl == 10:
        _credit_limited_biz("freight", biz_bonus_cut)
    elif w_lvl == 20:
        _credit_limited_biz("dealership", biz_bonus_cut)
    elif meta["kind"] == "main":
        _credit_limited_biz("taxi", int(round(payout * 0.03)))

    dropped_text = ""
    if meta["kind"] == "resource" and meta.get("drops"):
        drop_key = random.choice(meta["drops"])
        qty = random.randint(1, 3)
        db.add_item(uid, drop_key, qty)
        dropped_text = f"\n📦 Добыто: <b>{ALL_ITEM_NAMES.get(drop_key, drop_key)} +{qty} шт.</b>"

    lvl_msg = _grant_xp_and_balance(uid, payout, int(meta["xp"]))
    result_text = (
        f"✅ <b>Смена завершена: {meta['title']}</b>\n"
        "──────────────────────\n"
        f"💵 Оплата: <b>+{payout} руб.</b>{note}\n"
        f"✨ Опыт: <b>+{meta['xp']} XP</b>\n"
        f"⏱ КД на работы: <b>{eff_cd:.0f} сек.</b>"
        f"{dropped_text}{lvl_msg}"
    )
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="⬅️ Назад к работам", callback_data=f"wgrp:{back_grp}")],
            [InlineKeyboardButton(text="🏠 В главное меню", callback_data="nav:menu")],
        ]
    )
    await call.message.edit_text(result_text, reply_markup=kb, parse_mode="HTML")


# ================= ИНВЕНТАРЬ И КРАФТ =================
async def _show_inv(msg: Message, user_id: int, username: Optional[str], edit_existing: bool = False) -> None:
    u = db.ensure_user(user_id, username)
    inv = db.get_inventory(user_id)
    lines = [
        "┏━━━━━━━━━━━━━━━━━━━━━━┓",
        "   🎒 <b>ИНВЕНТАРЬ И ХАВЧИК</b>",
        "┗━━━━━━━━━━━━━━━━━━━━━━┛",
        f"🍔 Малый хавчик: <b>{u['small_food']} шт.</b> (+20% осн.)",
        f"🍖 Большой хавчик: <b>{u['big_food']} шт.</b> (+50% осн.)",
        f"⚡ Осн. выносливость: <b>{u['main_stamina']:.0f}%</b>",
        "──────────────────────",
        "📦 <b>Предметы:</b>",
    ]
    if not inv:
        lines.append("— пока пусто")
    else:
        for k, qty in inv.items():
            lines.append(f"— {ALL_ITEM_NAMES.get(k, k)}: <b>{qty} шт.</b>")

    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="🍔 Малый (+20%)", callback_data="food:small"),
                InlineKeyboardButton(text="🍖 Большой (+50%)", callback_data="food:big"),
            ],
            [InlineKeyboardButton(text="⚒ Крафт вещей", callback_data="nav:craft")],
            [InlineKeyboardButton(text="⬅️ В главное меню", callback_data="nav:menu")],
        ]
    )
    txt = "\n".join(lines)
    if edit_existing:
        await msg.edit_text(txt, reply_markup=kb, parse_mode="HTML")
    else:
        await msg.answer(txt, reply_markup=kb, parse_mode="HTML")


@dp.callback_query(F.data == "nav:inv")
async def cb_nav_inv(call: CallbackQuery) -> None:
    await _show_inv(call.message, call.from_user.id, call.from_user.username, edit_existing=True)
    await call.answer()


@dp.callback_query(F.data == "nav:craft")
async def cb_nav_craft(call: CallbackQuery) -> None:
    uid = call.from_user.id
    inv = db.get_inventory(uid)
    lines = [
        "┏━━━━━━━━━━━━━━━━━━━━━━┓",
        "   ⚒ <b>КРАФТ ВЕЩЕЙ</b>",
        "┗━━━━━━━━━━━━━━━━━━━━━━┛",
    ]
    rows = []
    for out_key, rec in CRAFT_RECIPES.items():
        parts_str = ", ".join(f"{ALL_ITEM_NAMES[ik]} x{iq} (есть {inv.get(ik, 0)})" for ik, iq in rec["inputs"].items())
        lines.append(f"• <b>{rec['title']}</b>: {parts_str}")
        rows.append([InlineKeyboardButton(text=f"Скрафтить {rec['title']}", callback_data=f"craft:do:{out_key}")])
    rows.append([InlineKeyboardButton(text="⬅️ Назад в инвентарь", callback_data="nav:inv")])
    await call.message.edit_text("\n".join(lines), reply_markup=InlineKeyboardMarkup(inline_keyboard=rows), parse_mode="HTML")
    await call.answer()


@dp.callback_query(F.data.startswith("craft:do:"))
async def cb_craft_do(call: CallbackQuery) -> None:
    out_key = call.data.split(":", 2)[2]
    uid = call.from_user.id
    rec = CRAFT_RECIPES[out_key]
    inv = db.get_inventory(uid)
    for ik, iq in rec["inputs"].items():
        if inv.get(ik, 0) < iq:
            await call.answer("Не хватает ресурсов для крафта!", show_alert=True)
            return
    for ik, iq in rec["inputs"].items():
        db.add_item(uid, ik, -iq)
    db.add_item(uid, out_key, int(rec["out_qty"]))
    await call.answer(f"Скрафчено: {rec['title']} +{rec['out_qty']} шт.!", show_alert=True)
    await cb_nav_craft(call)


@dp.callback_query(F.data.startswith("food:"))
async def cb_eat_food(call: CallbackQuery) -> None:
    uid = call.from_user.id
    kind = call.data.split(":", 1)[1]
    u = db.ensure_user(uid, call.from_user.username)
    if kind == "small":
        if int(u["small_food"]) <= 0:
            await call.answer("Нет малого хавчика!", show_alert=True)
            return
        new_st = min(100.0, float(u["main_stamina"]) + config.SMALL_FOOD_MAIN_STAMINA_RESTORE)
        with db.get_connection() as conn:
            conn.execute("UPDATE users SET small_food = small_food - 1 WHERE user_id = ?", (uid,))
            conn.commit()
        db.set_main_stamina(uid, new_st)
        await call.answer("+20% к основной выносливости!", show_alert=True)
    else:
        if int(u["big_food"]) <= 0:
            await call.answer("Нет большого хавчика!", show_alert=True)
            return
        new_st = min(100.0, float(u["main_stamina"]) + config.BIG_FOOD_MAIN_STAMINA_RESTORE)
        with db.get_connection() as conn:
            conn.execute("UPDATE users SET big_food = big_food - 1 WHERE user_id = ?", (uid,))
            conn.commit()
        db.set_main_stamina(uid, new_st)
        await call.answer("+50% к основной выносливости!", show_alert=True)
    await _show_inv(call.message, uid, call.from_user.username, edit_existing=True)


# ================= ИНСТРУМЕНТЫ =================
async def _show_tools(msg: Message, user_id: int, edit_existing: bool = False) -> None:
    work_keys = [
        ("mine", "⛏ Шахта"),
        ("factory", "🏭 Завод"),
        ("farm", "🌾 Ферма"),
        ("builder", "🧱 Строитель"),
        ("trucker", "🚛 Дальнобойщик"),
        ("mechanic", "🔩 Механик"),
        ("collector", "🚓 Инкассатор"),
        ("dealer_mgr", "🚘 Менеджер автосалона"),
    ]
    lines = [
        "┏━━━━━━━━━━━━━━━━━━━━━━┓",
        "   🔧 <b>ИНСТРУМЕНТЫ ПО РАБОТАМ</b>",
        "┗━━━━━━━━━━━━━━━━━━━━━━┛",
    ]
    rows = []
    for wk, title in work_keys:
        cur_tier = db.get_tool_tier(user_id, wk)
        cur_name = config.TOOL_TIERS[cur_tier]["name"] if cur_tier else "Нет"
        lines.append(f"— {title}: <b>{cur_name}</b>")
        rows.append([InlineKeyboardButton(text=f"{title} ({cur_name})", callback_data=f"tool:pick:{wk}")])
    rows.append([InlineKeyboardButton(text="⬅️ В главное меню", callback_data="nav:menu")])
    kb = InlineKeyboardMarkup(inline_keyboard=rows)
    txt = "\n".join(lines)
    if edit_existing:
        await msg.edit_text(txt, reply_markup=kb, parse_mode="HTML")
    else:
        await msg.answer(txt, reply_markup=kb, parse_mode="HTML")


@dp.callback_query(F.data == "nav:tools")
async def cb_nav_tools(call: CallbackQuery) -> None:
    await _show_tools(call.message, call.from_user.id, edit_existing=True)
    await call.answer()


@dp.callback_query(F.data.startswith("tool:pick:"))
async def cb_tool_pick(call: CallbackQuery) -> None:
    wk = call.data.split(":", 2)[2]
    rows = []
    for t_key, t_data in config.TOOL_TIERS.items():
        price = TOOL_PRICES[t_key]
        rows.append(
            [InlineKeyboardButton(text=f"✨ {t_data['name']} — {price} руб.", callback_data=f"tool:buy:{wk}:{t_key}")]
        )
    rows.append([InlineKeyboardButton(text="⬅️ Назад к инструментам", callback_data="nav:tools")])
    await call.message.edit_text(
        "🔧 <b>Выбери редкость инструмента:</b>\n"
        "• Обычный: +10% доход\n"
        "• Редкий: -10% КД, +15% доход\n"
        "• Эпический: -20% КД, +30% доход\n"
        "• Легендарный: -50% КД, +50% доход, 5% крит x2\n"
        "• Мифический: -80% КД, всегда x2 доход",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
        parse_mode="HTML",
    )
    await call.answer()


@dp.callback_query(F.data.startswith("tool:buy:"))
async def cb_tool_buy(call: CallbackQuery) -> None:
    _, _, wk, t_key = call.data.split(":", 3)
    uid = call.from_user.id
    u = db.ensure_user(uid, call.from_user.username)
    price = TOOL_PRICES[t_key]
    if int(u["balance"]) < price:
        await call.answer("Не хватает рублей!", show_alert=True)
        return
    with db.get_connection() as conn:
        conn.execute("UPDATE users SET balance = balance - ? WHERE user_id = ?", (price, uid))
        conn.commit()
    db.set_tool_tier(uid, wk, t_key)
    await call.answer(f"Куплен инструмент: {config.TOOL_TIERS[t_key]['name']}!", show_alert=True)
    await _show_tools(call.message, uid, edit_existing=True)


# ================= БИЗНЕСЫ =================
async def _show_biz_list(msg: Message, user_id: int, username: Optional[str], edit_existing: bool = False) -> None:
    db.ensure_user(user_id, username)
    lines = [
        "┏━━━━━━━━━━━━━━━━━━━━━━┓",
        "   🏢 <b>БИЗНЕСЫ GETO CITY</b>",
        "┗━━━━━━━━━━━━━━━━━━━━━━┛",
        "<b>Обычные (нелимитированные):</b>",
    ]
    rows = []
    with db.get_connection() as conn:
        for bk, meta in PERSONAL_BIZ.items():
            row = conn.execute("SELECT * FROM user_businesses WHERE user_id = ? AND biz_key = ?", (user_id, bk)).fetchone()
            status = f"✅ Ур. {row['level']}/5" if row else f"💰 {meta['buy_cost']}р"
            lines.append(f"• {meta['title']} — <b>{status}</b>")
            rows.append([InlineKeyboardButton(text=f"{meta['title']} ({status})", callback_data=f"pbiz:view:{bk}")])

        lines.append("\n<b>👑 Лимитированные (1 на сервер, доход от игроков):</b>")
        for bk, meta in LIMITED_BIZ.items():
            ub = conn.execute("SELECT * FROM unique_businesses WHERE biz_key = ?", (bk,)).fetchone()
            owner_id = int(ub["owner_id"]) if ub and ub["owner_id"] is not None else None
            sell_p = ub["sell_price"] if ub else None
            if owner_id == user_id:
                status = f"👑 Твой (Ур. {ub['level']}/5)"
            elif owner_id is not None and sell_p is not None:
                status = f"🏷 Продаётся за {sell_p}р"
            elif owner_id is not None:
                status = "🔒 Занят на сервере"
            else:
                status = f"🆓 Свободен ({meta['buy_cost']}р)"
            lines.append(f"• {meta['title']} — <b>{status}</b>")
            rows.append([InlineKeyboardButton(text=f"{meta['title']} — {status}", callback_data=f"lbiz:view:{bk}")])

    rows.append([InlineKeyboardButton(text="⬅️ В главное меню", callback_data="nav:menu")])
    kb = InlineKeyboardMarkup(inline_keyboard=rows)
    txt = "\n".join(lines)
    if edit_existing:
        await msg.edit_text(txt, reply_markup=kb, parse_mode="HTML")
    else:
        await msg.answer(txt, reply_markup=kb, parse_mode="HTML")


@dp.callback_query(F.data == "nav:biz")
async def cb_nav_biz(call: CallbackQuery) -> None:
    await _show_biz_list(call.message, call.from_user.id, call.from_user.username, edit_existing=True)
    await call.answer()


@dp.callback_query(F.data.startswith("pbiz:view:"))
async def cb_pbiz_view(call: CallbackQuery) -> None:
    bk = call.data.split(":", 2)[2]
    uid = call.from_user.id
    meta = PERSONAL_BIZ[bk]
    now = time.time()
    with db.get_connection() as conn:
        row = conn.execute("SELECT * FROM user_businesses WHERE user_id = ? AND biz_key = ?", (uid, bk)).fetchone()

    kb_rows = []
    if not row:
        txt = (
            f"🏢 <b>{meta['title']}</b>\n{meta['desc']}\n"
            "──────────────────────\n"
            f"💵 Стоимость: <b>{meta['buy_cost']} руб.</b>\n"
            f"📈 Доход: <b>{meta['base_hourly']} руб./ч</b>"
        )
        kb_rows.append([InlineKeyboardButton(text=f"💳 Купить за {meta['buy_cost']} руб.", callback_data=f"pbiz:buy:{bk}")])
    else:
        lvl = int(row["level"])
        cap_h = config.BUSINESS_COLLECT_HOURS[lvl]
        elapsed = min(cap_h * 3600.0, max(0.0, now - float(row["last_collect_at"])))
        pending = int(row["accrued"]) + int((elapsed / 3600.0) * personal_biz_hourly(bk, lvl))
        txt = (
            f"🏢 <b>{meta['title']}</b>\n{meta['desc']}\n"
            "──────────────────────\n"
            f"⭐ Уровень: <b>{lvl}/5</b>\n"
            f"📈 Доход в час: <b>{personal_biz_hourly(bk, lvl)} руб./ч</b>\n"
            f"💰 К сбору: <b>{pending} руб.</b>"
        )
        kb_rows.append([InlineKeyboardButton(text="💵 Забрать прибыль", callback_data=f"pbiz:collect:{bk}")])
        if lvl < 5:
            up_cost = personal_biz_upgrade_cost(bk, lvl)
            kb_rows.append([InlineKeyboardButton(text=f"⬆️ Улучшить до {lvl + 1} ур. ({up_cost} руб.)", callback_data=f"pbiz:up:{bk}")])

    kb_rows.append([InlineKeyboardButton(text="⬅️ Назад к бизнесам", callback_data="nav:biz")])
    await call.message.edit_text(txt, reply_markup=InlineKeyboardMarkup(inline_keyboard=kb_rows), parse_mode="HTML")
    await call.answer()


@dp.callback_query(F.data.startswith("pbiz:buy:"))
async def cb_pbiz_buy(call: CallbackQuery) -> None:
    bk = call.data.split(":", 2)[2]
    uid = call.from_user.id
    u = db.ensure_user(uid, call.from_user.username)
    cost = int(PERSONAL_BIZ[bk]["buy_cost"])
    if int(u["balance"]) < cost:
        await call.answer("Не хватает рублей!", show_alert=True)
        return
    with db.get_connection() as conn:
        if conn.execute("SELECT 1 FROM user_businesses WHERE user_id = ? AND biz_key = ?", (uid, bk)).fetchone():
            await call.answer("Уже куплено!", show_alert=True)
            return
        conn.execute("UPDATE users SET balance = balance - ? WHERE user_id = ?", (cost, uid))
        conn.execute(
            "INSERT INTO user_businesses (user_id, biz_key, level, accrued, last_collect_at) VALUES (?, ?, 0, 0, ?)",
            (uid, bk, time.time()),
        )
        conn.commit()
    await call.answer("Бизнес куплен!", show_alert=True)
    await cb_pbiz_view(call)


@dp.callback_query(F.data.startswith("pbiz:collect:"))
async def cb_pbiz_collect(call: CallbackQuery) -> None:
    bk = call.data.split(":", 2)[2]
    uid = call.from_user.id
    now = time.time()
    with db.get_connection() as conn:
        row = conn.execute("SELECT * FROM user_businesses WHERE user_id = ? AND biz_key = ?", (uid, bk)).fetchone()
        if not row:
            return
        lvl = int(row["level"])
        cap_h = config.BUSINESS_COLLECT_HOURS[lvl]
        elapsed = min(cap_h * 3600.0, max(0.0, now - float(row["last_collect_at"])))
        pending = int(row["accrued"]) + int((elapsed / 3600.0) * personal_biz_hourly(bk, lvl))
        conn.execute("UPDATE user_businesses SET accrued = 0, last_collect_at = ? WHERE user_id = ? AND biz_key = ?", (now, uid, bk))
        conn.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (pending, uid))
        conn.commit()
    await call.answer(f"Собрано +{pending} руб.!", show_alert=True)
    await cb_pbiz_view(call)


@dp.callback_query(F.data.startswith("pbiz:up:"))
async def cb_pbiz_up(call: CallbackQuery) -> None:
    bk = call.data.split(":", 2)[2]
    uid = call.from_user.id
    u = db.ensure_user(uid, call.from_user.username)
    with db.get_connection() as conn:
        row = conn.execute("SELECT * FROM user_businesses WHERE user_id = ? AND biz_key = ?", (uid, bk)).fetchone()
        if not row:
            return
        lvl = int(row["level"])
        if lvl >= 5:
            await call.answer("Максимум 5 уровень!", show_alert=True)
            return
        cost = personal_biz_upgrade_cost(bk, lvl)
        if int(u["balance"]) < cost:
            await call.answer("Не хватает рублей!", show_alert=True)
            return
        conn.execute("UPDATE users SET balance = balance - ? WHERE user_id = ?", (cost, uid))
        conn.execute("UPDATE user_businesses SET level = ? WHERE user_id = ? AND biz_key = ?", (lvl + 1, uid, bk))
        conn.commit()
    await call.answer(f"Улучшено до {lvl + 1} ур.!", show_alert=True)
    await cb_pbiz_view(call)


@dp.callback_query(F.data.startswith("lbiz:view:"))
async def cb_lbiz_view(call: CallbackQuery) -> None:
    bk = call.data.split(":", 2)[2]
    uid = call.from_user.id
    u = db.ensure_user(uid, call.from_user.username)
    meta = LIMITED_BIZ[bk]
    with db.get_connection() as conn:
        ub = conn.execute("SELECT * FROM unique_businesses WHERE biz_key = ?", (bk,)).fetchone()
    owner_id = int(ub["owner_id"]) if ub and ub["owner_id"] is not None else None
    lvl = int(ub["level"]) if ub else 0
    accrued = int(ub["accrued"]) if ub else 0
    sell_price = ub["sell_price"] if ub else None

    kb_rows = []
    if owner_id is None:
        txt = (
            f"👑 <b>{meta['title']}</b>\n{meta['desc']}\n"
            "──────────────────────\n"
            f"Требуемый уровень: <b>{meta['req_level']}</b>\n"
            f"Цена выкупа: <b>{meta['buy_cost']} руб.</b>\n"
            "Статус: <b>🆓 Свободен (1 на сервер)</b>"
        )
        kb_rows.append([InlineKeyboardButton(text=f"👑 Выкупить за {meta['buy_cost']} руб.", callback_data=f"lbiz:buy:{bk}")])
    elif owner_id == uid:
        txt = (
            f"👑 <b>{meta['title']}</b>\n{meta['desc']}\n"
            "──────────────────────\n"
            f"⭐ Уровень: <b>{lvl}/5</b>\n"
            f"💰 Накоплено с игроков: <b>{accrued} руб.</b>\n"
            f"🏷 Выставлен на продажу: <b>{f'{sell_price} руб.' if sell_price else 'нет'}</b>"
        )
        kb_rows.append([InlineKeyboardButton(text="💵 Забрать прибыль", callback_data=f"lbiz:collect:{bk}")])
        if lvl < 5:
            up_c = limited_biz_upgrade_cost(bk, lvl)
            kb_rows.append([InlineKeyboardButton(text=f"⬆️ Прокачать до {lvl + 1} ур. ({up_c} руб.)", callback_data=f"lbiz:up:{bk}")])
        if sell_price is None:
            kb_rows.append([InlineKeyboardButton(text="🏷 Выставить на продажу", callback_data=f"lbiz:setsell:{bk}")])
        else:
            kb_rows.append([InlineKeyboardButton(text="❌ Снять с продажи", callback_data=f"lbiz:cancelsell:{bk}")])
    else:
        if sell_price is not None:
            txt = (
                f"👑 <b>{meta['title']}</b>\n{meta['desc']}\n"
                "──────────────────────\n"
                f"🏷 Владелец продаёт бизнес за <b>{sell_price} руб.</b>"
            )
            kb_rows.append([InlineKeyboardButton(text=f"💳 Купить у владельца за {sell_price} руб.", callback_data=f"lbiz:buyseller:{bk}")])
        else:
            txt = (
                f"👑 <b>{meta['title']}</b>\n{meta['desc']}\n"
                "──────────────────────\n"
                "🔒 Бизнес уже принадлежит другому игроку на сервере. Второго такого нет."
            )

    kb_rows.append([InlineKeyboardButton(text="⬅️ Назад к бизнесам", callback_data="nav:biz")])
    await call.message.edit_text(txt, reply_markup=InlineKeyboardMarkup(inline_keyboard=kb_rows), parse_mode="HTML")
    await call.answer()


@dp.callback_query(F.data.startswith("lbiz:buy:"))
async def cb_lbiz_buy(call: CallbackQuery) -> None:
    bk = call.data.split(":", 2)[2]
    uid = call.from_user.id
    u = db.ensure_user(uid, call.from_user.username)
    meta = LIMITED_BIZ[bk]
    if int(u["level"]) < int(meta["req_level"]):
        await call.answer(f"Нужен {meta['req_level']} уровень!", show_alert=True)
        return
    cost = int(meta["buy_cost"])
    if int(u["balance"]) < cost:
        await call.answer("Не хватает рублей!", show_alert=True)
        return
    with db.get_connection() as conn:
        ub = conn.execute("SELECT owner_id FROM unique_businesses WHERE biz_key = ?", (bk,)).fetchone()
        if ub and ub["owner_id"] is not None:
            await call.answer("Этот лимитированный бизнес уже занят!", show_alert=True)
            return
        conn.execute("UPDATE users SET balance = balance - ? WHERE user_id = ?", (cost, uid))
        conn.execute(
            "UPDATE unique_businesses SET owner_id = ?, level = 0, accrued = 0, sell_price = NULL WHERE biz_key = ?",
            (uid, bk),
        )
        conn.commit()
    await call.answer(f"Ты забрал {meta['title']}!", show_alert=True)
    await cb_lbiz_view(call)


@dp.callback_query(F.data.startswith("lbiz:collect:"))
async def cb_lbiz_collect(call: CallbackQuery) -> None:
    bk = call.data.split(":", 2)[2]
    uid = call.from_user.id
    with db.get_connection() as conn:
        ub = conn.execute("SELECT * FROM unique_businesses WHERE biz_key = ?", (bk,)).fetchone()
        if not ub or int(ub["owner_id"] or 0) != uid:
            return
        acc = int(ub["accrued"])
        conn.execute("UPDATE unique_businesses SET accrued = 0 WHERE biz_key = ?", (bk,))
        conn.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (acc, uid))
        conn.commit()
    await call.answer(f"Собрано +{acc} руб.!", show_alert=True)
    await cb_lbiz_view(call)


@dp.callback_query(F.data.startswith("lbiz:up:"))
async def cb_lbiz_up(call: CallbackQuery) -> None:
    bk = call.data.split(":", 2)[2]
    uid = call.from_user.id
    u = db.ensure_user(uid, call.from_user.username)
    with db.get_connection() as conn:
        ub = conn.execute("SELECT * FROM unique_businesses WHERE biz_key = ?", (bk,)).fetchone()
        if not ub or int(ub["owner_id"] or 0) != uid:
            return
        lvl = int(ub["level"])
        if lvl >= 5:
            await call.answer("Максимум 5 уровень!", show_alert=True)
            return
        cost = limited_biz_upgrade_cost(bk, lvl)
        if int(u["balance"]) < cost:
            await call.answer("Не хватает рублей!", show_alert=True)
            return
        conn.execute("UPDATE users SET balance = balance - ? WHERE user_id = ?", (cost, uid))
        conn.execute("UPDATE unique_businesses SET level = ? WHERE biz_key = ?", (lvl + 1, bk))
        conn.commit()
    await call.answer(f"Прокачано до {lvl + 1} ур.!", show_alert=True)
    await cb_lbiz_view(call)


@dp.callback_query(F.data.startswith("lbiz:setsell:"))
async def cb_lbiz_setsell(call: CallbackQuery, state: FSMContext) -> None:
    bk = call.data.split(":", 2)[2]
    await state.update_data(sell_lbiz_key=bk)
    await state.set_state(GameStates.waiting_limited_sell_price)
    await call.message.edit_text(
        f"🏷 Введи цену продажи для <b>{LIMITED_BIZ[bk]['title']}</b> числом:",
        parse_mode="HTML",
    )
    await call.answer()


@dp.message(GameStates.waiting_limited_sell_price)
async def msg_lbiz_sell_price(message: Message, state: FSMContext) -> None:
    if not message.text or not message.text.strip().isdigit() or int(message.text.strip()) <= 0:
        await message.answer("Введи положительное число.")
        return
    price = int(message.text.strip())
    data = await state.get_data()
    bk = data["sell_lbiz_key"]
    uid = message.from_user.id
    with db.get_connection() as conn:
        ub = conn.execute("SELECT owner_id FROM unique_businesses WHERE biz_key = ?", (bk,)).fetchone()
        if ub and int(ub["owner_id"] or 0) == uid:
            conn.execute("UPDATE unique_businesses SET sell_price = ? WHERE biz_key = ?", (price, bk))
            conn.commit()
    await state.clear()
    await message.answer(f"✅ Выставлено на продажу за <b>{price} руб.</b>", parse_mode="HTML")


@dp.callback_query(F.data.startswith("lbiz:cancelsell:"))
async def cb_lbiz_cancelsell(call: CallbackQuery) -> None:
    bk = call.data.split(":", 2)[2]
    uid = call.from_user.id
    with db.get_connection() as conn:
        conn.execute("UPDATE unique_businesses SET sell_price = NULL WHERE biz_key = ? AND owner_id = ?", (bk, uid))
        conn.commit()
    await call.answer("Снято с продажи!", show_alert=True)
    await cb_lbiz_view(call)


@dp.callback_query(F.data.startswith("lbiz:buyseller:"))
async def cb_lbiz_buyseller(call: CallbackQuery) -> None:
    bk = call.data.split(":", 2)[2]
    uid = call.from_user.id
    u = db.ensure_user(uid, call.from_user.username)
    with db.get_connection() as conn:
        ub = conn.execute("SELECT * FROM unique_businesses WHERE biz_key = ?", (bk,)).fetchone()
        if not ub or ub["sell_price"] is None or ub["owner_id"] is None:
            await call.answer("Лот недоступен!", show_alert=True)
            return
        old_owner = int(ub["owner_id"])
        price = int(ub["sell_price"])
        if int(u["balance"]) < price:
            await call.answer("Не хватает рублей!", show_alert=True)
            return
        conn.execute("UPDATE users SET balance = balance - ? WHERE user_id = ?", (price, uid))
        conn.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (price, old_owner))
        conn.execute("UPDATE unique_businesses SET owner_id = ?, sell_price = NULL WHERE biz_key = ?", (uid, bk))
        conn.commit()
    await call.answer("Бизнес перешёл к тебе!", show_alert=True)
    await cb_lbiz_view(call)


# ================= БАНК =================
async def _show_bank(msg: Message, user_id: int, username: Optional[str], state: FSMContext, edit_existing: bool = False) -> None:
    await state.clear()
    u = db.ensure_user(user_id, username)
    bal = int(u["balance"])
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="➕ 100", callback_data="bank:dep:100"),
                InlineKeyboardButton(text="➕ 500", callback_data="bank:dep:500"),
                InlineKeyboardButton(text="➕ 2000", callback_data="bank:dep:2000"),
            ],
            [InlineKeyboardButton(text="✍️ Своя сумма в банк", callback_data="bank:custom")],
            [InlineKeyboardButton(text="💸 Снять всё из банка", callback_data="bank:withdraw_all")],
            [InlineKeyboardButton(text="⬅️ В главное меню", callback_data="nav:menu")],
        ]
    )
    txt = (
        "┏━━━━━━━━━━━━━━━━━━━━━━┓\n"
        "   🏦 <b>ГОРОДСКОЙ БАНК</b>\n"
        "┗━━━━━━━━━━━━━━━━━━━━━━┛\n"
        f"💵 Наличные: <b>{bal} руб.</b>\n"
        f"🔐 В банке: <b>{u['bank']} руб.</b>\n"
        "<i>Владелец банка получает 1% с депозита + 1% сверху от суммы депозита.</i>"
    )
    if edit_existing:
        await msg.edit_text(txt, reply_markup=kb, parse_mode="HTML")
    else:
        await msg.answer(txt, reply_markup=kb, parse_mode="HTML")


def _deposit_to_bank(uid: int, amt: int) -> tuple[int, int]:
    # 1% с депозита владельцу банка, и ещё 1% сверху от суммы депозита владельцу банка
    take_fee = int(round(amt * 0.01)) if amt >= 100 else 0
    bonus_top = int(round(amt * 0.01)) if amt >= 100 else 0
    credited_to_player = amt - take_fee
    with db.get_connection() as conn:
        conn.execute(
            "UPDATE users SET balance = balance - ?, bank = bank + ? WHERE user_id = ?",
            (amt, credited_to_player, uid),
        )
        conn.commit()
    _credit_limited_biz("bank", take_fee + bonus_top)
    return credited_to_player, take_fee


@dp.callback_query(F.data.startswith("bank:dep:"))
async def cb_bank_dep(call: CallbackQuery, state: FSMContext) -> None:
    uid = call.from_user.id
    amt = int(call.data.split(":", 2)[2])
    u = db.ensure_user(uid, call.from_user.username)
    if int(u["balance"]) < amt:
        await call.answer("Недостаточно наличных!", show_alert=True)
        return
    net, fee = _deposit_to_bank(uid, amt)
    await call.answer(f"В банк: +{net} руб. (удержано {fee}р)", show_alert=True)
    await _show_bank(call.message, uid, call.from_user.username, state, edit_existing=True)


@dp.callback_query(F.data == "bank:custom")
async def cb_bank_custom(call: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(GameStates.waiting_bank_amount)
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад в банк", callback_data="nav:bank")]])
    await call.message.edit_text("✍️ Введи сумму для перевода в банк числом:", reply_markup=kb)
    await call.answer()


@dp.callback_query(F.data == "nav:bank")
async def cb_nav_bank(call: CallbackQuery, state: FSMContext) -> None:
    await _show_bank(call.message, call.from_user.id, call.from_user.username, state, edit_existing=True)
    await call.answer()


@dp.message(GameStates.waiting_bank_amount)
async def msg_bank_amount(message: Message, state: FSMContext) -> None:
    if not message.text or not message.text.strip().isdigit():
        await message.answer("Нужно ввести целое положительное число.")
        return
    amt = int(message.text.strip())
    uid = message.from_user.id
    u = db.ensure_user(uid, message.from_user.username)
    if amt <= 0 or int(u["balance"]) < amt:
        await message.answer("Некорректная сумма или не хватает наличных.")
        return
    net, fee = _deposit_to_bank(uid, amt)
    await state.clear()
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🏦 Открыть банк", callback_data="nav:bank")]])
    await message.answer(f"✅ Переведено в банк: <b>+{net} руб.</b> (удержано {fee} руб.)", reply_markup=kb, parse_mode="HTML")


@dp.callback_query(F.data == "bank:withdraw_all")
async def cb_bank_withdraw_all(call: CallbackQuery, state: FSMContext) -> None:
    uid = call.from_user.id
    u = db.ensure_user(uid, call.from_user.username)
    bank_val = int(u["bank"])
    if bank_val <= 0:
        await call.answer("В банке пусто!", show_alert=True)
        return
    with db.get_connection() as conn:
        conn.execute("UPDATE users SET balance = balance + ?, bank = 0 WHERE user_id = ?", (bank_val, uid))
        conn.commit()
    await call.answer(f"Снято {bank_val} руб.!", show_alert=True)
    await _show_bank(call.message, uid, call.from_user.username, state, edit_existing=True)


# ================= РЫНОК (РЕСУРСЫ) =================
async def _show_market(msg: Message, user_id: int, state: FSMContext, edit_existing: bool = False) -> None:
    await state.clear()
    inv = db.get_inventory(user_id)
    with db.get_connection() as conn:
        lots = conn.execute("SELECT * FROM market_lots ORDER BY lot_id DESC LIMIT 10").fetchall()

    lines = [
        "┏━━━━━━━━━━━━━━━━━━━━━━┓",
        "   🛒 <b>РЫНОК РЕСУРСОВ</b>",
        "┗━━━━━━━━━━━━━━━━━━━━━━┛",
        "<i>Комиссия маркета 5% идёт владельцу маркета.</i>\n",
        "📋 <b>Лоты игроков:</b>",
    ]
    kb_rows = []
    if not lots:
        lines.append("— активных лотов пока нет")
    else:
        for lot in lots:
            name = ALL_ITEM_NAMES.get(lot["item_key"], lot["item_key"])
            own_mark = " <i>(твой лот)</i>" if int(lot["seller_id"]) == user_id else ""
            lines.append(f"#{lot['lot_id']} {name}: <b>{lot['qty']} шт.</b> по <b>{lot['price_per_unit']} руб./шт.</b>{own_mark}")
            if int(lot["seller_id"]) != user_id:
                kb_rows.append(
                    [InlineKeyboardButton(text=f"🛍 Купить 1 шт. #{lot['lot_id']} ({lot['price_per_unit']}р)", callback_data=f"mkt:buy:{lot['lot_id']}")]
                )

    lines.append("\n💼 <b>Скупщик и выставление ресурса:</b>")
    for k in RAW_ITEM_NAMES:
        qty = inv.get(k, 0)
        if qty > 0:
            name = RAW_ITEM_NAMES[k]
            npc_p = NPC_BUY_PRICES.get(k, 50)
            kb_rows.append(
                [
                    InlineKeyboardButton(text=f"Скупщику {name} ({npc_p}р/шт)", callback_data=f"mkt:npc:{k}"),
                    InlineKeyboardButton(text=f"Выставить {name}", callback_data=f"mkt:sell:{k}"),
                ]
            )
    kb_rows.append([InlineKeyboardButton(text="💎 Перейти в Крафт-рынок", callback_data="nav:craft_market")])
    kb_rows.append([InlineKeyboardButton(text="⬅️ В главное меню", callback_data="nav:menu")])
    kb = InlineKeyboardMarkup(inline_keyboard=kb_rows)
    txt = "\n".join(lines)
    if edit_existing:
        await msg.edit_text(txt, reply_markup=kb, parse_mode="HTML")
    else:
        await msg.answer(txt, reply_markup=kb, parse_mode="HTML")


@dp.callback_query(F.data == "nav:market")
async def cb_nav_market(call: CallbackQuery, state: FSMContext) -> None:
    await _show_market(call.message, call.from_user.id, state, edit_existing=True)
    await call.answer()


@dp.callback_query(F.data.startswith("mkt:npc:"))
async def cb_mkt_npc(call: CallbackQuery, state: FSMContext) -> None:
    k = call.data.split(":", 2)[2]
    uid = call.from_user.id
    qty = db.get_inventory(uid).get(k, 0)
    if qty <= 0:
        await call.answer("Нет этого предмета!", show_alert=True)
        return
    total = qty * NPC_BUY_PRICES.get(k, 50)
    db.add_item(uid, k, -qty)
    with db.get_connection() as conn:
        conn.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (total, uid))
        conn.commit()
    await call.answer(f"Сдано скупщику {qty} шт. за +{total} руб.!", show_alert=True)
    await _show_market(call.message, uid, state, edit_existing=True)


@dp.callback_query(F.data.startswith("mkt:sell:"))
async def cb_mkt_sell(call: CallbackQuery, state: FSMContext) -> None:
    k = call.data.split(":", 2)[2]
    await state.update_data(sell_item=k)
    await state.set_state(GameStates.waiting_market_price)
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад на рынок", callback_data="nav:market")]])
    await call.message.edit_text(
        f"Шаг 1/2: введи цену за <b>1 шт.</b> предмета «{ALL_ITEM_NAMES.get(k, k)}»:",
        reply_markup=kb,
        parse_mode="HTML",
    )
    await call.answer()


@dp.message(GameStates.waiting_market_price)
async def msg_mkt_price(message: Message, state: FSMContext) -> None:
    if not message.text or not message.text.strip().isdigit() or int(message.text.strip()) <= 0:
        await message.answer("Введи цену за 1 штуку положительным числом.")
        return
    await state.update_data(price_per_unit=int(message.text.strip()))
    await state.set_state(GameStates.waiting_market_qty)
    await message.answer("Шаг 2/2: теперь введи <b>количество штук</b> на продажу:", parse_mode="HTML")


@dp.message(GameStates.waiting_market_qty)
async def msg_mkt_qty(message: Message, state: FSMContext) -> None:
    if not message.text or not message.text.strip().isdigit() or int(message.text.strip()) <= 0:
        await message.answer("Введи количество штук положительным числом.")
        return
    qty = int(message.text.strip())
    data = await state.get_data()
    k = data["sell_item"]
    price = int(data["price_per_unit"])
    uid = message.from_user.id
    if db.get_inventory(uid).get(k, 0) < qty:
        await message.answer("Не хватает штук в инвентаре.")
        return
    db.add_item(uid, k, -qty)
    with db.get_connection() as conn:
        conn.execute(
            "INSERT INTO market_lots (seller_id, item_key, qty, price_per_unit, created_at) VALUES (?, ?, ?, ?, ?)",
            (uid, k, qty, price, time.time()),
        )
        conn.commit()
    await state.clear()
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🛒 Вернуться на рынок", callback_data="nav:market")]])
    await message.answer(
        f"✅ Лот выставлен: <b>{ALL_ITEM_NAMES.get(k, k)}</b> — <b>{qty} шт.</b> по <b>{price} руб./шт.</b>",
        reply_markup=kb,
        parse_mode="HTML",
    )


@dp.callback_query(F.data.startswith("mkt:buy:"))
async def cb_mkt_buy(call: CallbackQuery, state: FSMContext) -> None:
    lot_id = int(call.data.split(":", 2)[2])
    uid = call.from_user.id
    u = db.ensure_user(uid, call.from_user.username)
    with db.get_connection() as conn:
        lot = conn.execute("SELECT * FROM market_lots WHERE lot_id = ?", (lot_id,)).fetchone()
        if not lot or int(lot["qty"]) <= 0:
            await call.answer("Лот уже выкуплен!", show_alert=True)
            return
        if int(lot["seller_id"]) == uid:
            await call.answer("Нельзя покупать свой же лот!", show_alert=True)
            return
        price = int(lot["price_per_unit"])
        if int(u["balance"]) < price:
            await call.answer("Не хватает рублей!", show_alert=True)
            return
        market_fee = int(round(price * 0.05))
        seller_get = price - market_fee
        conn.execute("UPDATE users SET balance = balance - ? WHERE user_id = ?", (price, uid))
        conn.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (seller_get, int(lot["seller_id"])))
        new_qty = int(lot["qty"]) - 1
        if new_qty > 0:
            conn.execute("UPDATE market_lots SET qty = ? WHERE lot_id = ?", (new_qty, lot_id))
        else:
            conn.execute("DELETE FROM market_lots WHERE lot_id = ?", (lot_id,))
        conn.commit()
    _credit_limited_biz("market", market_fee)
    db.add_item(uid, lot["item_key"], 1)
    await call.answer(f"Куплено 1 шт. за {price} руб.!", show_alert=True)
    await _show_market(call.message, uid, state, edit_existing=True)


# ================= ВТОРОЙ РЫНОК — КРАФТ-ВЕЩИ =================
async def _show_craft_market(msg: Message, user_id: int, state: FSMContext, edit_existing: bool = False) -> None:
    await state.clear()
    inv = db.get_inventory(user_id)
    with db.get_connection() as conn:
        lots = conn.execute("SELECT * FROM craft_market_lots ORDER BY lot_id DESC LIMIT 10").fetchall()

    lines = [
        "┏━━━━━━━━━━━━━━━━━━━━━━┓",
        "   💎 <b>КРАФТ-РЫНОК</b>",
        "┗━━━━━━━━━━━━━━━━━━━━━━┛",
        "<i>Продажа скрафченных вещей между игроками.</i>\n",
        "📋 <b>Лоты крафта:</b>",
    ]
    kb_rows = []
    if not lots:
        lines.append("— лотов скрафченных вещей пока нет")
    else:
        for lot in lots:
            name = ALL_ITEM_NAMES.get(lot["item_key"], lot["item_key"])
            own_mark = " <i>(твой лот)</i>" if int(lot["seller_id"]) == user_id else ""
            lines.append(f"#{lot['lot_id']} {name}: <b>{lot['qty']} шт.</b> по <b>{lot['price_per_unit']} руб./шт.</b>{own_mark}")
            if int(lot["seller_id"]) != user_id:
                kb_rows.append(
                    [InlineKeyboardButton(text=f"💎 Купить 1 шт. #{lot['lot_id']} ({lot['price_per_unit']}р)", callback_data=f"cmkt:buy:{lot['lot_id']}")]
                )

    lines.append("\n🔨 <b>Выставить своё скрафченное:</b>")
    for ck in CRAFTED_ITEM_NAMES:
        qty = inv.get(ck, 0)
        if qty > 0:
            kb_rows.append([InlineKeyboardButton(text=f"Выставить {CRAFTED_ITEM_NAMES[ck]} (есть {qty})", callback_data=f"cmkt:sell:{ck}")])

    kb_rows.append([InlineKeyboardButton(text="⬅️ В главное меню", callback_data="nav:menu")])
    kb = InlineKeyboardMarkup(inline_keyboard=kb_rows)
    txt = "\n".join(lines)
    if edit_existing:
        await msg.edit_text(txt, reply_markup=kb, parse_mode="HTML")
    else:
        await msg.answer(txt, reply_markup=kb, parse_mode="HTML")


@dp.callback_query(F.data == "nav:craft_market")
async def cb_nav_craft_market(call: CallbackQuery, state: FSMContext) -> None:
    await _show_craft_market(call.message, call.from_user.id, state, edit_existing=True)
    await call.answer()


@dp.callback_query(F.data.startswith("cmkt:sell:"))
async def cb_cmkt_sell(call: CallbackQuery, state: FSMContext) -> None:
    ck = call.data.split(":", 2)[2]
    await state.update_data(csell_item=ck)
    await state.set_state(GameStates.waiting_craft_price)
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад в Крафт-рынок", callback_data="nav:craft_market")]])
    await call.message.edit_text(
        f"Шаг 1/2: введи цену за <b>1 шт.</b> предмета «{ALL_ITEM_NAMES[ck]}»:",
        reply_markup=kb,
        parse_mode="HTML",
    )
    await call.answer()


@dp.message(GameStates.waiting_craft_price)
async def msg_cmkt_price(message: Message, state: FSMContext) -> None:
    if not message.text or not message.text.strip().isdigit() or int(message.text.strip()) <= 0:
        await message.answer("Введи положительное число.")
        return
    await state.update_data(cprice_per_unit=int(message.text.strip()))
    await state.set_state(GameStates.waiting_craft_qty)
    await message.answer("Шаг 2/2: введи <b>количество штук</b>:", parse_mode="HTML")


@dp.message(GameStates.waiting_craft_qty)
async def msg_cmkt_qty(message: Message, state: FSMContext) -> None:
    if not message.text or not message.text.strip().isdigit() or int(message.text.strip()) <= 0:
        await message.answer("Введи положительное число.")
        return
    qty = int(message.text.strip())
    data = await state.get_data()
    ck = data["csell_item"]
    price = int(data["cprice_per_unit"])
    uid = message.from_user.id
    if db.get_inventory(uid).get(ck, 0) < qty:
        await message.answer("Не хватает штук в инвентаре.")
        return
    db.add_item(uid, ck, -qty)
    with db.get_connection() as conn:
        conn.execute(
            "INSERT INTO craft_market_lots (seller_id, item_key, qty, price_per_unit, created_at) VALUES (?, ?, ?, ?, ?)",
            (uid, ck, qty, price, time.time()),
        )
        conn.commit()
    await state.clear()
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="💎 В Крафт-рынок", callback_data="nav:craft_market")]])
    await message.answer(f"✅ Выставлено: <b>{ALL_ITEM_NAMES[ck]}</b> — <b>{qty} шт.</b> по <b>{price} руб./шт.</b>", reply_markup=kb, parse_mode="HTML")


@dp.callback_query(F.data.startswith("cmkt:buy:"))
async def cb_cmkt_buy(call: CallbackQuery, state: FSMContext) -> None:
    lot_id = int(call.data.split(":", 2)[2])
    uid = call.from_user.id
    u = db.ensure_user(uid, call.from_user.username)
    with db.get_connection() as conn:
        lot = conn.execute("SELECT * FROM craft_market_lots WHERE lot_id = ?", (lot_id,)).fetchone()
        if not lot or int(lot["qty"]) <= 0:
            await call.answer("Лот выкуплен!", show_alert=True)
            return
        if int(lot["seller_id"]) == uid:
            await call.answer("Нельзя покупать свой лот!", show_alert=True)
            return
        price = int(lot["price_per_unit"])
        if int(u["balance"]) < price:
            await call.answer("Не хватает рублей!", show_alert=True)
            return
        conn.execute("UPDATE users SET balance = balance - ? WHERE user_id = ?", (price, uid))
        conn.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (price, int(lot["seller_id"])))
        new_qty = int(lot["qty"]) - 1
        if new_qty > 0:
            conn.execute("UPDATE craft_market_lots SET qty = ? WHERE lot_id = ?", (new_qty, lot_id))
        else:
            conn.execute("DELETE FROM craft_market_lots WHERE lot_id = ?", (lot_id,))
        conn.commit()
    db.add_item(uid, lot["item_key"], 1)
    await call.answer(f"Куплено за {price} руб.!", show_alert=True)
    await _show_craft_market(call.message, uid, state, edit_existing=True)


# ================= КАЗИНО =================
async def _show_casino(msg: Message, state: FSMContext, edit_existing: bool = False) -> None:
    await state.clear()
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🃏 21 очко", callback_data="cgame:bj")],
            [InlineKeyboardButton(text="🎲 Кости", callback_data="cgame:dice")],
            [InlineKeyboardButton(text="⬅️ В главное меню", callback_data="nav:menu")],
        ]
    )
    txt = (
        "┏━━━━━━━━━━━━━━━━━━━━━━┓\n"
        "   🎰 <b>КАЗИНО GETO CITY</b>\n"
        "┗━━━━━━━━━━━━━━━━━━━━━━┛\n"
        "🃏 <b>21 очко:</b> 2 карты на старте, добор или пас; победа x2 (5% в казну), ничья — возврат.\n"
        "🎲 <b>Кости:</b> побеждают большие очки (10% от выигрыша в казну)."
    )
    if edit_existing:
        await msg.edit_text(txt, reply_markup=kb, parse_mode="HTML")
    else:
        await msg.answer(txt, reply_markup=kb, parse_mode="HTML")


@dp.callback_query(F.data == "nav:casino")
async def cb_nav_casino(call: CallbackQuery, state: FSMContext) -> None:
    await _show_casino(call.message, state, edit_existing=True)
    await call.answer()


@dp.callback_query(F.data.startswith("cgame:"))
async def cb_casino_game(call: CallbackQuery) -> None:
    game = call.data.split(":", 1)[1]
    u = db.ensure_user(call.from_user.id, call.from_user.username)
    bal = int(u["balance"])
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="10%", callback_data=f"cbet:{game}:p10"),
                InlineKeyboardButton(text="30%", callback_data=f"cbet:{game}:p30"),
                InlineKeyboardButton(text="50%", callback_data=f"cbet:{game}:p50"),
            ],
            [
                InlineKeyboardButton(text="🔥 Ва-банк", callback_data=f"cbet:{game}:all"),
                InlineKeyboardButton(text="✍️ Своя ставка", callback_data=f"cbet:{game}:custom"),
            ],
            [InlineKeyboardButton(text="⬅️ Назад в казино", callback_data="nav:casino")],
        ]
    )
    title = "🃏 21 ОЧКО" if game == "bj" else "🎲 КОСТИ"
    await call.message.edit_text(f"🎰 <b>{title}</b>  |  Баланс: <b>{bal} руб.</b>\nВыбери размер ставки:", reply_markup=kb, parse_mode="HTML")
    await call.answer()


async def _finish_bj(message: Message, user_id: int, game_state: dict, stand: bool) -> None:
    bet = int(game_state["bet"])
    player_cards: List[tuple[str, int]] = game_state["player_cards"]
    dealer_cards: List[tuple[str, int]] = game_state["dealer_cards"]
    p_pts = _hand_points(player_cards)
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🔄 Сыграть ещё", callback_data="cgame:bj")],
            [InlineKeyboardButton(text="⬅️ Назад в казино", callback_data="nav:casino")],
        ]
    )

    if p_pts > 21:
        db.add_casino_treasury(bet)
        _credit_limited_biz("casino", bet)
        res_text = (
            f"🃏 <b>21 очко — Перебор!</b>\n"
            f"Твои карты: {_format_cards(player_cards)} (<b>{p_pts}</b>)\n"
            f"Карты дилера: {_format_cards(dealer_cards)} (<b>{_hand_points(dealer_cards)}</b>)\n"
            f"Проигрыш <b>-{bet} руб.</b> ушёл в казну и владельцу казино."
        )
        await message.edit_text(res_text, reply_markup=kb, parse_mode="HTML")
        return

    if stand:
        while _hand_points(dealer_cards) < 17:
            dealer_cards.append(_draw_card())
    d_pts = _hand_points(dealer_cards)

    if d_pts > 21 or p_pts > d_pts:
        gross = int(bet * config.BLACKJACK_WIN_MULT)
        fee = int(round(gross * config.BLACKJACK_HOUSE_FEE))
        payout = gross - fee
        db.add_casino_treasury(fee)
        _credit_limited_biz("casino", fee)
        with db.get_connection() as conn:
            conn.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (payout, user_id))
            conn.commit()
        outcome_line = f"🎉 Победа! Выплата: <b>+{payout} руб.</b> (5% в казну: {fee} руб.)"
    elif p_pts == d_pts:
        with db.get_connection() as conn:
            conn.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (bet, user_id))
            conn.commit()
        outcome_line = f"🤝 Ничья! Ставка <b>{bet} руб.</b> возвращена."
    else:
        db.add_casino_treasury(bet)
        _credit_limited_biz("casino", bet)
        outcome_line = f"💸 Проигрыш <b>-{bet} руб.</b> ушёл в казну и владельцу казино."

    res_text = (
        f"🃏 <b>21 очко — Итог</b>\n"
        f"Твои карты: {_format_cards(player_cards)} (<b>{p_pts}</b>)\n"
        f"Карты дилера: {_format_cards(dealer_cards)} (<b>{d_pts}</b>)\n"
        f"{outcome_line}"
    )
    await message.edit_text(res_text, reply_markup=kb, parse_mode="HTML")


async def _start_bj_round(message_or_call, user_id: int, bet: int) -> None:
    u = db.ensure_user(user_id)
    bal = int(u["balance"])
    if bet <= 0 or bal < bet:
        text = "❌ Недостаточно средств для такой ставки."
        if isinstance(message_or_call, CallbackQuery):
            await message_or_call.answer(text, show_alert=True)
        else:
            await message_or_call.answer(text)
        return

    with db.get_connection() as conn:
        conn.execute("UPDATE users SET balance = balance - ? WHERE user_id = ?", (bet, user_id))
        conn.commit()

    player_cards = [_draw_card(), _draw_card()]
    dealer_cards = [_draw_card(), _draw_card()]
    p_pts = _hand_points(player_cards)

    state_data = {
        "bet": bet,
        "player_cards": player_cards,
        "dealer_cards": dealer_cards,
    }
    active_bj_games[user_id] = state_data

    text = (
        f"🃏 <b>21 очко</b> | Ставка: <b>{bet} руб.</b>\n"
        f"Открытая карта дилера: <b>{dealer_cards[0][0]}</b>\n"
        f"Твои карты: <b>{_format_cards(player_cards)}</b> (<b>{p_pts}</b>)"
    )

    if p_pts >= 21:
        active_bj_games.pop(user_id, None)
        if isinstance(message_or_call, CallbackQuery):
            await message_or_call.answer()
            await _finish_bj(message_or_call.message, user_id, state_data, stand=True)
        else:
            sent = await message_or_call.answer(text, parse_mode="HTML")
            await _finish_bj(sent, user_id, state_data, stand=True)
        return

    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="➕ Взять карту", callback_data="bj:hit"),
                InlineKeyboardButton(text="✋ Пас", callback_data="bj:stand"),
            ]
        ]
    )
    if isinstance(message_or_call, CallbackQuery):
        await message_or_call.message.edit_text(text, reply_markup=kb, parse_mode="HTML")
        await message_or_call.answer()
    else:
        await message_or_call.answer(text, reply_markup=kb, parse_mode="HTML")


@dp.callback_query(F.data == "bj:hit")
async def cb_bj_hit(call: CallbackQuery) -> None:
    uid = call.from_user.id
    game_state = active_bj_games.get(uid)
    if not game_state:
        await call.answer("Раунд уже завершён.", show_alert=True)
        return

    game_state["player_cards"].append(_draw_card())
    p_pts = _hand_points(game_state["player_cards"])

    if p_pts >= 21:
        active_bj_games.pop(uid, None)
        await call.answer()
        await _finish_bj(call.message, uid, game_state, stand=(p_pts == 21))
        return

    bet = int(game_state["bet"])
    dealer_open = game_state["dealer_cards"][0][0]
    text = (
        f"🃏 <b>21 очко</b> | Ставка: <b>{bet} руб.</b>\n"
        f"Открытая карта дилера: <b>{dealer_open}</b>\n"
        f"Твои карты: <b>{_format_cards(game_state['player_cards'])}</b> (<b>{p_pts}</b>)"
    )
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="➕ Взять карту", callback_data="bj:hit"),
                InlineKeyboardButton(text="✋ Пас", callback_data="bj:stand"),
            ]
        ]
    )
    await call.message.edit_text(text, reply_markup=kb, parse_mode="HTML")
    await call.answer()


@dp.callback_query(F.data == "bj:stand")
async def cb_bj_stand(call: CallbackQuery) -> None:
    uid = call.from_user.id
    game_state = active_bj_games.pop(uid, None)
    if not game_state:
        await call.answer("Раунд уже завершён.", show_alert=True)
        return
    await call.answer()
    await _finish_bj(call.message, uid, game_state, stand=True)


async def _run_dice_round(message_or_call, user_id: int, bet: int) -> None:
    u = db.ensure_user(user_id)
    bal = int(u["balance"])
    if bet <= 0 or bal < bet:
        text = "❌ Недостаточно средств для такой ставки."
        if isinstance(message_or_call, CallbackQuery):
            await message_or_call.answer(text, show_alert=True)
        else:
            await message_or_call.answer(text)
        return

    with db.get_connection() as conn:
        conn.execute("UPDATE users SET balance = balance - ? WHERE user_id = ?", (bet, user_id))
        conn.commit()

    p_dice = random.randint(1, 6) + random.randint(1, 6)
    d_dice = random.randint(1, 6) + random.randint(1, 6)
    if p_dice > d_dice:
        profit = bet
        fee = int(round(profit * config.DICE_HOUSE_FEE))
        net_profit = profit - fee
        total_return = bet + net_profit
        db.add_casino_treasury(fee)
        _credit_limited_biz("casino", fee)
        with db.get_connection() as conn:
            conn.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (total_return, user_id))
            conn.commit()
        res_text = f"🎲 <b>Кости:</b> Ты <b>{p_dice}</b> vs Казино <b>{d_dice}</b>\n🎉 Победа! Чистый выигрыш: <b>+{net_profit} руб.</b> (10% в казну: {fee} руб.)"
    elif p_dice == d_dice:
        with db.get_connection() as conn:
            conn.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (bet, user_id))
            conn.commit()
        res_text = f"🎲 <b>Кости:</b> Ничья (<b>{p_dice}</b> vs <b>{d_dice}</b>). Ставка <b>{bet} руб.</b> возвращена."
    else:
        db.add_casino_treasury(bet)
        _credit_limited_biz("casino", bet)
        res_text = f"🎲 <b>Кости:</b> Ты <b>{p_dice}</b> vs Казино <b>{d_dice}</b>\n💸 Проигрыш <b>-{bet} руб.</b> ушёл в казну и владельцу казино."

    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🔄 Бросить ещё", callback_data="cgame:dice")],
            [InlineKeyboardButton(text="⬅️ Назад в казино", callback_data="nav:casino")],
        ]
    )
    if isinstance(message_or_call, CallbackQuery):
        await message_or_call.message.edit_text(res_text, reply_markup=kb, parse_mode="HTML")
        await message_or_call.answer()
    else:
        await message_or_call.answer(res_text, reply_markup=kb, parse_mode="HTML")


@dp.callback_query(F.data.startswith("cbet:"))
async def cb_casino_bet(call: CallbackQuery, state: FSMContext) -> None:
    _, game, mode = call.data.split(":", 2)
    uid = call.from_user.id
    u = db.ensure_user(uid, call.from_user.username)
    bal = int(u["balance"])
    if mode == "custom":
        await state.update_data(casino_game=game)
        await state.set_state(GameStates.waiting_casino_bet)
        kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад в казино", callback_data="nav:casino")]])
        await call.message.edit_text("✍️ Введи свою ставку числом:", reply_markup=kb)
        await call.answer()
        return

    bet_map = {
        "p10": max(1, int(bal * 0.10)),
        "p30": max(1, int(bal * 0.30)),
        "p50": max(1, int(bal * 0.50)),
        "all": bal,
    }
    bet = bet_map.get(mode, 0)
    if game == "bj":
        await _start_bj_round(call, uid, bet)
    else:
        await _run_dice_round(call, uid, bet)


@dp.message(GameStates.waiting_casino_bet)
async def msg_casino_bet(message: Message, state: FSMContext) -> None:
    if not message.text or not message.text.strip().isdigit():
        await message.answer("Введи ставку целым положительным числом.")
        return
    bet = int(message.text.strip())
    data = await state.get_data()
    game = data.get("casino_game", "dice")
    await state.clear()
    if game == "bj":
        await _start_bj_round(message, message.from_user.id, bet)
    else:
        await _run_dice_round(message, message.from_user.id, bet)


# ================= ДОНАТ ЗА ДОЛЛАРЫ ($) =================
async def _show_donate(msg: Message, user_id: int, username: Optional[str], edit_existing: bool = False) -> None:
    u = db.ensure_user(user_id, username)
    usd = int(u["dollars"])
    lines = [
        "┏━━━━━━━━━━━━━━━━━━━━━━┓",
        "   💵 <b>ДОНАТ-МАГАЗИН ($)</b>",
        "┗━━━━━━━━━━━━━━━━━━━━━━┛",
        f"💲 Твой баланс долларов: <b>{usd} $</b>",
        "<i>Лимитированные бизнесы в донате не продаются — только нелимитированные и бонусы.</i>\n",
    ]
    rows = []
    for dk, item in DONATE_ITEMS.items():
        lines.append(f"• {item['title']} — <b>{item['price_usd']} $</b>")
        rows.append([InlineKeyboardButton(text=f"{item['title']} ({item['price_usd']}$)", callback_data=f"don:buy:{dk}")])
    rows.append([InlineKeyboardButton(text="⬅️ В главное меню", callback_data="nav:menu")])
    kb = InlineKeyboardMarkup(inline_keyboard=rows)
    txt = "\n".join(lines)
    if edit_existing:
        await msg.edit_text(txt, reply_markup=kb, parse_mode="HTML")
    else:
        await msg.answer(txt, reply_markup=kb, parse_mode="HTML")


@dp.callback_query(F.data.startswith("don:buy:"))
async def cb_don_buy(call: CallbackQuery) -> None:
    dk = call.data.split(":", 2)[2]
    uid = call.from_user.id
    u = db.ensure_user(uid, call.from_user.username)
    item = DONATE_ITEMS[dk]
    price_usd = int(item["price_usd"])
    if int(u["dollars"]) < price_usd:
        await call.answer("Не хватает долларов ($)! Выдай их в админке для теста.", show_alert=True)
        return

    with db.get_connection() as conn:
        conn.execute("UPDATE users SET dollars = dollars - ? WHERE user_id = ?", (price_usd, uid))
        if item["kind"] == "rub":
            conn.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (int(item["val"]), uid))
        elif item["kind"] == "food":
            v = int(item["val"])
            conn.execute("UPDATE users SET small_food = small_food + ?, big_food = big_food + ? WHERE user_id = ?", (v, v, uid))
        elif item["kind"] == "personal_biz":
            bk = item["biz_key"]
            row = conn.execute("SELECT * FROM user_businesses WHERE user_id = ? AND biz_key = ?", (uid, bk)).fetchone()
            if not row:
                conn.execute(
                    "INSERT INTO user_businesses (user_id, biz_key, level, accrued, last_collect_at) VALUES (?, ?, 0, 0, ?)",
                    (uid, bk, time.time()),
                )
            elif int(row["level"]) < 5:
                conn.execute(
                    "UPDATE user_businesses SET level = level + 1 WHERE user_id = ? AND biz_key = ?",
                    (uid, bk),
                )
        conn.commit()

    await call.answer(f"Куплено: {item['title']}!", show_alert=True)
    await _show_donate(call.message, uid, call.from_user.username, edit_existing=True)


# ================= АДМИН-ПАНЕЛЬ =================
async def _show_admin(msg: Message, user_id: int, edit_existing: bool = False) -> None:
    with db.get_connection() as conn:
        t_row = conn.execute("SELECT balance FROM casino_treasury WHERE id = 1").fetchone()
    treasury = int(t_row["balance"]) if t_row else 0
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="💰 +50 000 руб.", callback_data="adm:money:50000"),
                InlineKeyboardButton(text="💲 +100 $", callback_data="adm:usd:100"),
            ],
            [
                InlineKeyboardButton(text="📈 Уровень 20", callback_data="adm:lvl:20"),
                InlineKeyboardButton(text="🍔 +5 мал / +5 бол", callback_data="adm:food"),
            ],
            [
                InlineKeyboardButton(text="📦 +10 всех рес.", callback_data="adm:res"),
                InlineKeyboardButton(text="⚡ Фулл выносл. + КД=0", callback_data="adm:stamina_cd"),
            ],
            [
                InlineKeyboardButton(text="✍️ Своя выдача", callback_data="adm:custom"),
                InlineKeyboardButton(text="⬅️ В главное меню", callback_data="nav:menu"),
            ],
        ]
    )
    txt = (
        "┏━━━━━━━━━━━━━━━━━━━━━━┓\n"
        "   ⚙️ <b>АДМИН-ПАНЕЛЬ ТЕСТОВ</b>\n"
        "┗━━━━━━━━━━━━━━━━━━━━━━┛\n"
        f"🏦 Казна казино: <b>{treasury} руб.</b>"
    )
    if edit_existing:
        await msg.edit_text(txt, reply_markup=kb, parse_mode="HTML")
    else:
        await msg.answer(txt, reply_markup=kb, parse_mode="HTML")


@dp.callback_query(F.data == "nav:admin")
async def cb_nav_admin(call: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await _show_admin(call.message, call.from_user.id, edit_existing=True)
    await call.answer()


@dp.callback_query(F.data.startswith("adm:"))
async def cb_admin_action(call: CallbackQuery, state: FSMContext) -> None:
    uid = call.from_user.id
    parts = call.data.split(":")
    action = parts[1]

    if action == "money":
        amt = int(parts[2])
        db.ensure_user(uid)
        with db.get_connection() as conn:
            conn.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (amt, uid))
            conn.commit()
        await call.answer(f"Выдано +{amt} руб.!", show_alert=True)
    elif action == "usd":
        amt = int(parts[2])
        db.ensure_user(uid)
        with db.get_connection() as conn:
            conn.execute("UPDATE users SET dollars = dollars + ? WHERE user_id = ?", (amt, uid))
            conn.commit()
        await call.answer(f"Выдано +{amt} $!", show_alert=True)
    elif action == "lvl":
        target_lvl = min(config.MAX_LEVEL, max(1, int(parts[2])))
        db.ensure_user(uid)
        with db.get_connection() as conn:
            conn.execute("UPDATE users SET level = ?, xp = 0 WHERE user_id = ?", (target_lvl, uid))
            conn.commit()
        await call.answer(f"Установлен {target_lvl} уровень!", show_alert=True)
    elif action == "food":
        db.ensure_user(uid)
        with db.get_connection() as conn:
            conn.execute("UPDATE users SET small_food = small_food + 5, big_food = big_food + 5 WHERE user_id = ?", (uid,))
            conn.commit()
        await call.answer("+5 малого и +5 большого хавчика!", show_alert=True)
    elif action == "res":
        for k in RAW_ITEM_NAMES:
            db.add_item(uid, k, 10)
        await call.answer("+10 каждого ресурса!", show_alert=True)
    elif action == "stamina_cd":
        db.ensure_user(uid)
        db.set_main_stamina(uid, 100.0)
        for wk in ("mine", "factory", "farm"):
            db.set_resource_stamina(uid, wk, 100.0)
        user_work_cd_until.pop(uid, None)
        active_work_users.discard(uid)
        await call.answer("Выносливость 100%, КД сброшен!", show_alert=True)
    elif action == "custom":
        await state.set_state(GameStates.waiting_admin_input)
        kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад в админку", callback_data="nav:admin")]])
        await call.message.edit_text(
            "✍️ Введи в формате:\n<code>деньги 10000</code>, <code>доллары 50</code>, <code>банк 5000</code> или <code>ур 15</code>",
            reply_markup=kb,
            parse_mode="HTML",
        )
        await call.answer()
        return

    await _show_admin(call.message, uid, edit_existing=True)
    await call.answer()


@dp.message(GameStates.waiting_admin_input)
async def msg_admin_custom(message: Message, state: FSMContext) -> None:
    uid = message.from_user.id
    txt = (message.text or "").strip().lower().split()
    if len(txt) != 2 or not txt[1].isdigit():
        await message.answer("Пиши в формате: <code>деньги 10000</code>, <code>доллары 50</code>, <code>банк 5000</code> или <code>ур 15</code>", parse_mode="HTML")
        return
    cmd, val = txt[0], int(txt[1])
    db.ensure_user(uid)
    with db.get_connection() as conn:
        if cmd in ("деньги", "руб", "баланс"):
            conn.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (val, uid))
            res = f"✅ Выдано <b>+{val} руб.</b>"
        elif cmd in ("доллары", "доллар", "usd", "$"):
            conn.execute("UPDATE users SET dollars = dollars + ? WHERE user_id = ?", (val, uid))
            res = f"✅ Выдано <b>+{val} $</b>"
        elif cmd == "банк":
            conn.execute("UPDATE users SET bank = bank + ? WHERE user_id = ?", (val, uid))
            res = f"✅ В банк добавлено <b>+{val} руб.</b>"
        elif cmd in ("ур", "уровень"):
            lvl = min(config.MAX_LEVEL, max(1, val))
            conn.execute("UPDATE users SET level = ?, xp = 0 WHERE user_id = ?", (lvl, uid))
            res = f"✅ Установлен уровень <b>{lvl}</b>"
        else:
            await message.answer("Неизвестная команда выдачи.")
            return
        conn.commit()
    await state.clear()
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⚙️ Назад в админку", callback_data="nav:admin")]])
    await message.answer(res, reply_markup=kb, parse_mode="HTML")


@dp.message(Command("admin"))
async def cmd_admin(message: Message, state: FSMContext) -> None:
    await state.clear()
    await _show_admin(message, message.from_user.id, edit_existing=False)


# ================= ТЕКСТОВОЕ МЕНЮ =================
@dp.message(F.text)
async def handle_text_menu(message: Message, state: FSMContext) -> None:
    uid = message.from_user.id
    raw = (message.text or "").strip().lower()
    clean = raw.split(" ", 1)[-1] if raw and not raw[0].isalnum() and " " in raw else raw

    if clean in ("меню", "старт", "помощь", "help"):
        await state.clear()
        await message.answer(_render_text_menu(), reply_markup=text_menu_kb(), parse_mode="HTML")
    elif clean in ("профиль", "проф", "я"):
        await state.clear()
        kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ В главное меню", callback_data="nav:menu")]])
        await message.answer(_render_profile(uid, message.from_user.username), reply_markup=kb, parse_mode="HTML")
    elif clean in ("работы", "работа", "ворк"):
        await state.clear()
        await _show_works_group(message, uid, "res", edit_existing=False)
    elif clean in ("инвентарь", "инв", "хавчик", "еда"):
        await state.clear()
        await _show_inv(message, uid, message.from_user.username, edit_existing=False)
    elif clean in ("инструменты", "инструмент", "тулзы"):
        await state.clear()
        await _show_tools(message, uid, edit_existing=False)
    elif clean in ("бизнесы", "бизнес", "биз"):
        await state.clear()
        await _show_biz_list(message, uid, message.from_user.username, edit_existing=False)
    elif clean == "банк":
        await _show_bank(message, uid, message.from_user.username, state, edit_existing=False)
    elif clean == "рынок":
        await _show_market(message, uid, state, edit_existing=False)
    elif clean in ("крафт-рынок", "крафтрынок", "крафты"):
        await _show_craft_market(message, uid, state, edit_existing=False)
    elif clean == "казино":
        await _show_casino(message, state, edit_existing=False)
    elif clean in ("донат", "донаты", "магазин"):
        await state.clear()
        await _show_donate(message, uid, message.from_user.username, edit_existing=False)
    elif clean in ("админ", "админка"):
        await state.clear()
        await _show_admin(message, uid, edit_existing=False)


async def _health_handler(request: web.Request) -> web.Response:
    return web.Response(text="OK")


async def _start_web_server() -> None:
    port = int(os.getenv("PORT", "10000"))
    app = web.Application()
    app.router.add_get("/", _health_handler)
    app.router.add_get("/health", _health_handler)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()
    logging.info("HTTP keep-alive server listening on port %s", port)


async def main() -> None:
    if not config.BOT_TOKEN:
        raise RuntimeError("Не задан BOT_TOKEN в переменных окружения!")
    db.init_db()
    await _start_web_server()
    bot = Bot(token=config.BOT_TOKEN)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
