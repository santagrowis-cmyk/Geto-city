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
    1: {"key": "mine", "title": "Шахта", "kind": "resource", "duration": 3, "cd": 5, "stamina": 15, "payout": 120, "xp": 35, "drops": ["ore"]},
    2: {"key": "factory", "title": "Завод", "kind": "resource", "duration": 4, "cd": 6, "stamina": 18, "payout": 220, "xp": 55, "drops": ["part", "metal"]},
    3: {"key": "bonus_3", "title": "Бонус 3 ур.", "kind": "bonus", "bonus": 2000, "xp": 80},
    4: {"key": "bonus_4", "title": "Бонус 4 ур.", "kind": "bonus", "bonus": 3000, "xp": 100},
    5: {"key": "farm", "title": "Ферма", "kind": "resource", "duration": 5, "cd": 7, "stamina": 20, "payout": 400, "xp": 130, "drops": ["wheat", "corn", "flax"]},
    6: {"key": "bonus_6", "title": "Бонус 6 ур.", "kind": "bonus", "bonus": 5000, "xp": 160},
    7: {"key": "bonus_7", "title": "Бонус 7 ур.", "kind": "bonus", "bonus": 7500, "xp": 190},
    8: {"key": "builder", "title": "Строитель", "kind": "main", "duration": 5, "cd": 8, "stamina": 20, "payout": 1100, "xp": 230},
    9: {"key": "bonus_9", "title": "Бонус 9 ур.", "kind": "bonus", "bonus": 11000, "xp": 270},
    10: {"key": "trucker", "title": "Дальнобойщик", "kind": "main", "duration": 6, "cd": 9, "stamina": 22, "payout": 1800, "xp": 320},
    11: {"key": "bonus_11", "title": "Бонус 11 ур.", "kind": "bonus", "bonus": 16000, "xp": 370},
    12: {"key": "bonus_12", "title": "Бонус 12 ур.", "kind": "bonus", "bonus": 22000, "xp": 420},
    13: {"key": "bonus_13", "title": "Бонус 13 ур.", "kind": "bonus", "bonus": 30000, "xp": 480},
    14: {"key": "mechanic", "title": "Механик", "kind": "main", "duration": 7, "cd": 10, "stamina": 25, "payout": 3200, "xp": 550},
    15: {"key": "bonus_15", "title": "Бонус 15 ур.", "kind": "bonus", "bonus": 42000, "xp": 620},
    16: {"key": "bonus_16", "title": "Бонус 16 ур.", "kind": "bonus", "bonus": 55000, "xp": 700},
    17: {"key": "collector", "title": "Инкассатор", "kind": "main", "duration": 8, "cd": 11, "stamina": 28, "payout": 5500, "xp": 800},
    18: {"key": "bonus_18", "title": "Бонус 18 ур.", "kind": "bonus", "bonus": 75000, "xp": 900},
    19: {"key": "bonus_19", "title": "Бонус 19 ур.", "kind": "bonus", "bonus": 100000, "xp": 1050},
    20: {"key": "dealer_mgr", "title": "Менеджер автосалона", "kind": "main", "duration": 10, "cd": 12, "stamina": 30, "payout": 10000, "xp": 1500},
}

ITEM_NAMES = {
    "ore": "Руда",
    "part": "Деталь",
    "metal": "Металлолом",
    "wheat": "Пшеница",
    "corn": "Кукуруза",
    "flax": "Лён",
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

BUSINESS_UPGRADE_COSTS = {
    0: 2500,
    1: 7000,
    2: 18000,
    3: 45000,
    4: 110000,
}

BUSINESS_HOURLY_INCOME = {
    0: 250,
    1: 600,
    2: 1400,
    3: 3200,
    4: 7000,
    5: 15000,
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
    waiting_admin_input = State()


def xp_needed_for_level(level: int) -> int:
    return 120 + (level - 1) * 140


async def _safe_delete(msg: Optional[Message]) -> None:
    if msg is None:
        return
    try:
        await msg.delete()
    except Exception:
        pass


def text_menu_kb() -> ReplyKeyboardMarkup:
    rows = [
        [KeyboardButton(text="профиль"), KeyboardButton(text="работы")],
        [KeyboardButton(text="инвентарь"), KeyboardButton(text="инструменты")],
        [KeyboardButton(text="бизнес"), KeyboardButton(text="банк")],
        [KeyboardButton(text="рынок"), KeyboardButton(text="казино")],
        [KeyboardButton(text="меню"), KeyboardButton(text="админ")],
    ]
    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True)


def _render_text_menu() -> str:
    return (
        "🏙 <b>Geto City — Текстовое меню</b>\n"
        "Напиши любой пункт сообщением (или нажми кнопку снизу):\n"
        "• <code>профиль</code> — уровень, баланс, выносливость\n"
        "• <code>работы</code> — ресурсники и старшие работы\n"
        "• <code>инвентарь</code> — хавчик и ресурсы\n"
        "• <code>инструменты</code> — прокачка по работам\n"
        "• <code>бизнес</code> — доход и уровни 0–5\n"
        "• <code>банк</code> — вклад и снятие\n"
        "• <code>рынок</code> — скупщик и лоты игроков\n"
        "• <code>казино</code> — 21 очко и кости\n"
        "• <code>админ</code> — панель тестов и выдачи"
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
        msg += f"\n🎉 Новый уровень: <b>{lvl}</b>!"
        for new_lvl in leveled_up:
            meta = WORK_META.get(new_lvl)
            if meta and meta["kind"] == "bonus" and (user_id, new_lvl) not in claimed_bonuses:
                claimed_bonuses.add((user_id, new_lvl))
                bonus = int(meta["bonus"])
                with db.get_connection() as conn:
                    conn.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (bonus, user_id))
                    conn.commit()
                msg += f"\n🎁 Выдан бонус {new_lvl} ур.: <b>+{bonus} руб.</b>"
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
        note = " (Мифик x2)"
    elif float(t["x2_chance"]) > 0 and random.random() < float(t["x2_chance"]):
        payout *= 2
        note = " (Лега крит x2!)"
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
        f"🏙 <b>Geto City — Профиль</b>\n"
        f"Уровень: <b>{lvl}/{config.MAX_LEVEL}</b> | Опыт: <b>{xp_line}</b>\n"
        f"Наличные: <b>{u['balance']} руб.</b> | Банк: <b>{u['bank']} руб.</b>\n"
        f"Хавчик: малый <b>{u['small_food']} шт.</b> (+20% осн.), большой <b>{u['big_food']} шт.</b> (+50% осн.)\n"
        f"⚡ Осн. выносливость: <b>{u['main_stamina']:.0f}%</b> (реген 3ч)\n"
        f"⛏ Шахта: <b>{st_mine:.0f}%</b> | 🏭 Завод: <b>{st_factory:.0f}%</b> | 🌾 Ферма: <b>{st_farm:.0f}%</b> (реген 1.5ч)"
    )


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
        "Добро пожаловать в <b>Geto City</b>!\n"
        "На старте: <b>100 руб.</b>, <b>1 малый хавчик</b> и <b>1 большой хавчик</b>.\n\n"
        + _render_profile(uid, username)
        + "\n\n"
        + _render_text_menu()
    )
    await message.answer(intro, reply_markup=text_menu_kb(), parse_mode="HTML")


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
        bon_lines = [f"🎁 <b>Бонусы уровней (твой ур.: {lvl})</b>"]
        for l_num, meta in sorted(WORK_META.items()):
            if meta["kind"] == "bonus":
                got = "✅" if lvl >= l_num else "🔒"
                bon_lines.append(f"{got} Ур. {l_num}: <b>+{meta['bonus']} руб.</b>")
        rows.append([InlineKeyboardButton(text="🗑 Закрыть", callback_data="msg:del")])
        txt = "\n".join(bon_lines)
    else:
        target_kind = "resource" if group == "res" else "main"
        title_grp = "Ресурсные работы (1, 2, 5 ур.)" if group == "res" else "Старшие работы (8–20 ур.)"
        lines = [f"🛠 <b>{title_grp}</b> | Ур.: <b>{lvl}</b>{cd_line}"]
        for w_lvl, meta in sorted(WORK_META.items()):
            if meta["kind"] != target_kind:
                continue
            mark = "✅" if lvl >= w_lvl else "🔒"
            st_kind = "рес." if meta["kind"] == "resource" else "осн."
            lines.append(f"{mark} <b>[{w_lvl} ур.] {meta['title']}</b> — {meta['payout']}р | {meta['stamina']}% {st_kind} | КД {meta['cd']}с")
            rows.append([InlineKeyboardButton(text=f"{mark} [{w_lvl}] {meta['title']}", callback_data=f"work:do:{w_lvl}")])
        rows.append([InlineKeyboardButton(text="🗑 Закрыть", callback_data="msg:del")])
        txt = "\n".join(lines)

    kb = InlineKeyboardMarkup(inline_keyboard=rows)
    if edit_existing:
        await target_msg.edit_text(txt, reply_markup=kb, parse_mode="HTML")
    else:
        await target_msg.answer(txt, reply_markup=kb, parse_mode="HTML")


@dp.callback_query(F.data == "msg:del")
async def cb_msg_del(call: CallbackQuery) -> None:
    await _safe_delete(call.message)
    await call.answer()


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

    await _safe_delete(call.message)
    active_work_users.add(uid)
    await call.answer(f"Смена «{meta['title']}» началась ({meta['duration']} сек)...", show_alert=False)
    progress_msg = await call.message.answer(f"⏳ Смена <b>«{meta['title']}»</b> началась ({meta['duration']} сек.)...", parse_mode="HTML")

    try:
        await asyncio.sleep(float(meta["duration"]))
    finally:
        active_work_users.discard(uid)

    await _safe_delete(progress_msg)

    eff_cd, payout, note = _apply_tool_modifiers(meta["key"], float(meta["cd"]), int(meta["payout"]), uid)
    user_work_cd_until[uid] = time.time() + eff_cd

    dropped_text = ""
    if meta["kind"] == "resource" and meta.get("drops"):
        drop_key = random.choice(meta["drops"])
        qty = random.randint(1, 3)
        db.add_item(uid, drop_key, qty)
        dropped_text = f"\n📦 Дроп: <b>{ITEM_NAMES.get(drop_key, drop_key)} +{qty} шт.</b>"

    lvl_msg = _grant_xp_and_balance(uid, payout, int(meta["xp"]))
    result_text = (
        f"✅ Смена <b>{meta['title']}</b> завершена!\n"
        f"💵 Оплата: <b>+{payout} руб.</b>{note}\n"
        f"✨ Опыт: <b>+{meta['xp']} XP</b>\n"
        f"⏱ КД на работы: <b>{eff_cd:.0f} сек.</b>"
        f"{dropped_text}{lvl_msg}"
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🗑 Скрыть отчёт", callback_data="msg:del")]])
    await call.message.answer(result_text, reply_markup=kb, parse_mode="HTML")


async def _show_inv(msg: Message, user_id: int, username: Optional[str], edit_existing: bool = False) -> None:
    u = db.ensure_user(user_id, username)
    inv = db.get_inventory(user_id)
    lines = [
        "🎒 <b>Инвентарь и хавчик</b>",
        f"Малый хавчик: <b>{u['small_food']} шт.</b> (+20% осн.)",
        f"Большой хавчик: <b>{u['big_food']} шт.</b> (+50% осн.)",
        "",
        "<b>Ресурсы:</b>",
    ]
    if not inv:
        lines.append("— пока пусто")
    else:
        for k, qty in inv.items():
            lines.append(f"— {ITEM_NAMES.get(k, k)}: <b>{qty} шт.</b>")

    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="🍔 Съесть малый (+20%)", callback_data="food:small"),
                InlineKeyboardButton(text="🍖 Съесть большой (+50%)", callback_data="food:big"),
            ],
            [InlineKeyboardButton(text="🗑 Закрыть", callback_data="msg:del")],
        ]
    )
    txt = "\n".join(lines)
    if edit_existing:
        await msg.edit_text(txt, reply_markup=kb, parse_mode="HTML")
    else:
        await msg.answer(txt, reply_markup=kb, parse_mode="HTML")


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


async def _show_tools(msg: Message, user_id: int, edit_existing: bool = False) -> None:
    work_keys = [
        ("mine", "Шахта"),
        ("factory", "Завод"),
        ("farm", "Ферма"),
        ("builder", "Строитель"),
        ("trucker", "Дальнобойщик"),
        ("mechanic", "Механик"),
        ("collector", "Инкассатор"),
        ("dealer_mgr", "Менеджер автосалона"),
    ]
    lines = ["🔧 <b>Инструменты по работам</b>"]
    rows = []
    for wk, title in work_keys:
        cur_tier = db.get_tool_tier(user_id, wk)
        cur_name = config.TOOL_TIERS[cur_tier]["name"] if cur_tier else "Нет"
        lines.append(f"— {title}: <b>{cur_name}</b>")
        rows.append([InlineKeyboardButton(text=f"🔧 {title} ({cur_name})", callback_data=f"tool:pick:{wk}")])
    rows.append([InlineKeyboardButton(text="🗑 Закрыть", callback_data="msg:del")])
    kb = InlineKeyboardMarkup(inline_keyboard=rows)
    txt = "\n".join(lines)
    if edit_existing:
        await msg.edit_text(txt, reply_markup=kb, parse_mode="HTML")
    else:
        await msg.answer(txt, reply_markup=kb, parse_mode="HTML")


@dp.callback_query(F.data.startswith("tool:pick:"))
async def cb_tool_pick(call: CallbackQuery) -> None:
    wk = call.data.split(":", 2)[2]
    rows = []
    for t_key, t_data in config.TOOL_TIERS.items():
        price = TOOL_PRICES[t_key]
        rows.append(
            [InlineKeyboardButton(text=f"{t_data['name']} — {price} руб.", callback_data=f"tool:buy:{wk}:{t_key}")]
        )
    rows.append([InlineKeyboardButton(text="🗑 Закрыть", callback_data="msg:del")])
    await call.message.edit_text("Выбери редкость инструмента:", reply_markup=InlineKeyboardMarkup(inline_keyboard=rows), parse_mode="HTML")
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


async def _show_biz(msg: Message, user_id: int, username: Optional[str], edit_existing: bool = False) -> None:
    db.ensure_user(user_id, username)
    now = time.time()
    with db.get_connection() as conn:
        b = conn.execute("SELECT * FROM business WHERE user_id = ?", (user_id,)).fetchone()
    lvl = int(b["level"])
    cap_hours = config.BUSINESS_COLLECT_HOURS[lvl]
    cap_seconds = cap_hours * 3600.0
    elapsed = min(cap_seconds, max(0.0, now - float(b["last_collect_at"])))
    hourly = BUSINESS_HOURLY_INCOME[lvl]
    pending = int(b["accrued"]) + int((elapsed / 3600.0) * hourly)

    text = (
        f"🏢 <b>Бизнес</b>\n"
        f"Уровень: <b>{lvl}/5</b>\n"
        f"Макс. накопление без сбора: <b>{cap_hours:g} ч.</b>\n"
        f"Доход в час: <b>{hourly} руб./ч</b>\n"
        f"К сбору сейчас: <b>{pending} руб.</b>"
    )
    kb_rows = [[InlineKeyboardButton(text="💵 Забрать доход", callback_data="biz:collect")]]
    if lvl < 5:
        up_cost = BUSINESS_UPGRADE_COSTS[lvl]
        kb_rows.append([InlineKeyboardButton(text=f"⬆️ Прокачать до {lvl + 1} ур. ({up_cost} руб.)", callback_data="biz:upgrade")])
    kb_rows.append([InlineKeyboardButton(text="🗑 Закрыть", callback_data="msg:del")])
    kb = InlineKeyboardMarkup(inline_keyboard=kb_rows)
    if edit_existing:
        await msg.edit_text(text, reply_markup=kb, parse_mode="HTML")
    else:
        await msg.answer(text, reply_markup=kb, parse_mode="HTML")


@dp.callback_query(F.data == "biz:collect")
async def cb_biz_collect(call: CallbackQuery) -> None:
    uid = call.from_user.id
    now = time.time()
    with db.get_connection() as conn:
        b = conn.execute("SELECT * FROM business WHERE user_id = ?", (uid,)).fetchone()
        lvl = int(b["level"])
        cap_seconds = config.BUSINESS_COLLECT_HOURS[lvl] * 3600.0
        elapsed = min(cap_seconds, max(0.0, now - float(b["last_collect_at"])))
        pending = int(b["accrued"]) + int((elapsed / 3600.0) * BUSINESS_HOURLY_INCOME[lvl])
        conn.execute("UPDATE business SET accrued = 0, last_collect_at = ? WHERE user_id = ?", (now, uid))
        conn.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (pending, uid))
        conn.commit()
    await call.answer(f"Забрано +{pending} руб.!", show_alert=True)
    await _show_biz(call.message, uid, call.from_user.username, edit_existing=True)


@dp.callback_query(F.data == "biz:upgrade")
async def cb_biz_upgrade(call: CallbackQuery) -> None:
    uid = call.from_user.id
    u = db.ensure_user(uid, call.from_user.username)
    with db.get_connection() as conn:
        b = conn.execute("SELECT * FROM business WHERE user_id = ?", (uid,)).fetchone()
    lvl = int(b["level"])
    if lvl >= 5:
        await call.answer("Максимальный 5 уровень!", show_alert=True)
        return
    cost = BUSINESS_UPGRADE_COSTS[lvl]
    if int(u["balance"]) < cost:
        await call.answer("Не хватает рублей для прокачки!", show_alert=True)
        return
    with db.get_connection() as conn:
        conn.execute("UPDATE users SET balance = balance - ? WHERE user_id = ?", (cost, uid))
        conn.execute("UPDATE business SET level = ? WHERE user_id = ?", (lvl + 1, uid))
        conn.commit()
    await call.answer(f"Бизнес прокачан до {lvl + 1} уровня!", show_alert=True)
    await _show_biz(call.message, uid, call.from_user.username, edit_existing=True)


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
            [InlineKeyboardButton(text="🗑 Закрыть", callback_data="msg:del")],
        ]
    )
    txt = f"🏦 <b>Банк</b>\nНаличные: <b>{bal} руб.</b> | В банке: <b>{u['bank']} руб.</b>"
    if edit_existing:
        await msg.edit_text(txt, reply_markup=kb, parse_mode="HTML")
    else:
        await msg.answer(txt, reply_markup=kb, parse_mode="HTML")


@dp.callback_query(F.data.startswith("bank:dep:"))
async def cb_bank_dep(call: CallbackQuery, state: FSMContext) -> None:
    uid = call.from_user.id
    amt = int(call.data.split(":", 2)[2])
    u = db.ensure_user(uid, call.from_user.username)
    if int(u["balance"]) < amt:
        await call.answer("Недостаточно наличных!", show_alert=True)
        return
    with db.get_connection() as conn:
        conn.execute("UPDATE users SET balance = balance - ?, bank = bank + ? WHERE user_id = ?", (amt, amt, uid))
        conn.commit()
    await call.answer(f"Положено +{amt} руб. в банк!", show_alert=True)
    await _show_bank(call.message, uid, call.from_user.username, state, edit_existing=True)


@dp.callback_query(F.data == "bank:custom")
async def cb_bank_custom(call: CallbackQuery, state: FSMContext) -> None:
    await _safe_delete(call.message)
    await state.set_state(GameStates.waiting_bank_amount)
    await call.message.answer("Введи сумму для перевода в банк числом:")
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
    with db.get_connection() as conn:
        conn.execute("UPDATE users SET balance = balance - ?, bank = bank + ? WHERE user_id = ?", (amt, amt, uid))
        conn.commit()
    await state.clear()
    await message.answer(f"✅ Переведено в банк: <b>{amt} руб.</b>", parse_mode="HTML")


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


async def _show_market(msg: Message, user_id: int, state: FSMContext, edit_existing: bool = False) -> None:
    await state.clear()
    inv = db.get_inventory(user_id)
    with db.get_connection() as conn:
        lots = conn.execute("SELECT * FROM market_lots ORDER BY lot_id DESC LIMIT 10").fetchall()

    lines = ["🛒 <b>Рынок</b>", "<b>Лоты игроков:</b>"]
    kb_rows = []
    if not lots:
        lines.append("— активных лотов пока нет")
    else:
        for lot in lots:
            name = ITEM_NAMES.get(lot["item_key"], lot["item_key"])
            own_mark = " (твой лот)" if int(lot["seller_id"]) == user_id else ""
            lines.append(f"#{lot['lot_id']} {name}: <b>{lot['qty']} шт.</b> по <b>{lot['price_per_unit']} руб./шт.</b>{own_mark}")
            if int(lot["seller_id"]) != user_id:
                kb_rows.append(
                    [InlineKeyboardButton(text=f"Купить 1 шт. #{lot['lot_id']} ({lot['price_per_unit']}р)", callback_data=f"mkt:buy:{lot['lot_id']}")]
                )

    lines.append("\n<b>Скупщик и выставление лота:</b>")
    for k, qty in inv.items():
        if qty > 0:
            name = ITEM_NAMES.get(k, k)
            npc_p = NPC_BUY_PRICES.get(k, 50)
            kb_rows.append(
                [
                    InlineKeyboardButton(text=f"Скупщику {name} ({npc_p}р/шт)", callback_data=f"mkt:npc:{k}"),
                    InlineKeyboardButton(text=f"Выставить {name}", callback_data=f"mkt:sell:{k}"),
                ]
            )
    kb_rows.append([InlineKeyboardButton(text="🗑 Закрыть", callback_data="msg:del")])
    kb = InlineKeyboardMarkup(inline_keyboard=kb_rows)
    txt = "\n".join(lines)
    if edit_existing:
        await msg.edit_text(txt, reply_markup=kb, parse_mode="HTML")
    else:
        await msg.answer(txt, reply_markup=kb, parse_mode="HTML")


@dp.callback_query(F.data.startswith("mkt:npc:"))
async def cb_mkt_npc(call: CallbackQuery, state: FSMContext) -> None:
    k = call.data.split(":", 2)[2]
    uid = call.from_user.id
    inv = db.get_inventory(uid)
    qty = inv.get(k, 0)
    if qty <= 0:
        await call.answer("Нет этого предмета!", show_alert=True)
        return
    price = NPC_BUY_PRICES.get(k, 50)
    total = qty * price
    db.add_item(uid, k, -qty)
    with db.get_connection() as conn:
        conn.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (total, uid))
        conn.commit()
    await call.answer(f"Сдано скупщику {qty} шт. за +{total} руб.!", show_alert=True)
    await _show_market(call.message, uid, state, edit_existing=True)


@dp.callback_query(F.data.startswith("mkt:sell:"))
async def cb_mkt_sell(call: CallbackQuery, state: FSMContext) -> None:
    k = call.data.split(":", 2)[2]
    await _safe_delete(call.message)
    await state.update_data(sell_item=k)
    await state.set_state(GameStates.waiting_market_price)
    await call.message.answer(f"Шаг 1/2: введи цену за <b>1 шт.</b> предмета «{ITEM_NAMES.get(k, k)}»:", parse_mode="HTML")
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
    inv = db.get_inventory(uid)
    if inv.get(k, 0) < qty:
        await message.answer(f"У тебя только {inv.get(k, 0)} шт. Введи меньшее количество.")
        return
    db.add_item(uid, k, -qty)
    with db.get_connection() as conn:
        conn.execute(
            "INSERT INTO market_lots (seller_id, item_key, qty, price_per_unit, created_at) VALUES (?, ?, ?, ?, ?)",
            (uid, k, qty, price, time.time()),
        )
        conn.commit()
    await state.clear()
    await message.answer(
        f"✅ Лот выставлен: <b>{ITEM_NAMES.get(k, k)}</b> — <b>{qty} шт.</b> по <b>{price} руб./шт.</b>",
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
        conn.execute("UPDATE users SET balance = balance - ? WHERE user_id = ?", (price, uid))
        conn.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (price, int(lot["seller_id"])))
        new_qty = int(lot["qty"]) - 1
        if new_qty > 0:
            conn.execute("UPDATE market_lots SET qty = ? WHERE lot_id = ?", (new_qty, lot_id))
        else:
            conn.execute("DELETE FROM market_lots WHERE lot_id = ?", (lot_id,))
        conn.commit()
    db.add_item(uid, lot["item_key"], 1)
    await call.answer(f"Куплено 1 шт. за {price} руб.!", show_alert=True)
    await _show_market(call.message, uid, state, edit_existing=True)


async def _show_casino(msg: Message, state: FSMContext, edit_existing: bool = False) -> None:
    await state.clear()
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🃏 21 очко", callback_data="cgame:bj")],
            [InlineKeyboardButton(text="🎲 Кости", callback_data="cgame:dice")],
            [InlineKeyboardButton(text="🗑 Закрыть", callback_data="msg:del")],
        ]
    )
    txt = (
        "🎰 <b>Казино Geto City</b>\n"
        "— <b>21 очко:</b> 2 карты на старте, добор или пас; победа x2 (5% в казну), ничья — возврат.\n"
        "— <b>Кости:</b> побеждают большие очки (10% от выигрыша в казну)."
    )
    if edit_existing:
        await msg.edit_text(txt, reply_markup=kb, parse_mode="HTML")
    else:
        await msg.answer(txt, reply_markup=kb, parse_mode="HTML")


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
            [InlineKeyboardButton(text="🗑 Закрыть", callback_data="msg:del")],
        ]
    )
    title = "21 очко" if game == "bj" else "Кости"
    await call.message.edit_text(f"🎰 <b>{title}</b> | Баланс: <b>{bal} руб.</b>\nВыбери ставку:", reply_markup=kb, parse_mode="HTML")
    await call.answer()


async def _finish_bj(message: Message, user_id: int, game_state: dict, stand: bool) -> None:
    bet = int(game_state["bet"])
    player_cards: List[tuple[str, int]] = game_state["player_cards"]
    dealer_cards: List[tuple[str, int]] = game_state["dealer_cards"]
    p_pts = _hand_points(player_cards)

    if p_pts > 21:
        db.add_casino_treasury(bet)
        res_text = (
            f"🃏 <b>21 очко — Перебор!</b>\n"
            f"Твои карты: {_format_cards(player_cards)} (<b>{p_pts}</b>)\n"
            f"Карты дилера: {_format_cards(dealer_cards)} (<b>{_hand_points(dealer_cards)}</b>)\n"
            f"Проигрыш <b>-{bet} руб.</b> ушёл в казну."
        )
        await message.edit_text(res_text, parse_mode="HTML")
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
        with db.get_connection() as conn:
            conn.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (payout, user_id))
            conn.commit()
        outcome_line = f"Победа! Выплата: <b>+{payout} руб.</b> (5% в казну: {fee} руб.)"
    elif p_pts == d_pts:
        with db.get_connection() as conn:
            conn.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (bet, user_id))
            conn.commit()
        outcome_line = f"Ничья! Ставка <b>{bet} руб.</b> возвращена."
    else:
        db.add_casino_treasury(bet)
        outcome_line = f"Проигрыш <b>-{bet} руб.</b> ушёл в казну."

    res_text = (
        f"🃏 <b>21 очко — Итог</b>\n"
        f"Твои карты: {_format_cards(player_cards)} (<b>{p_pts}</b>)\n"
        f"Карты дилера: {_format_cards(dealer_cards)} (<b>{d_pts}</b>)\n"
        f"{outcome_line}"
    )
    await message.edit_text(res_text, parse_mode="HTML")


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
        with db.get_connection() as conn:
            conn.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (total_return, user_id))
            conn.commit()
        res_text = f"🎲 <b>Кости:</b> Ты <b>{p_dice}</b> vs Казино <b>{d_dice}</b>\nПобеда! Чистый выигрыш: <b>+{net_profit} руб.</b> (10% в казну: {fee} руб.)"
    elif p_dice == d_dice:
        with db.get_connection() as conn:
            conn.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (bet, user_id))
            conn.commit()
        res_text = f"🎲 <b>Кости:</b> Ничья (<b>{p_dice}</b> vs <b>{d_dice}</b>). Ставка <b>{bet} руб.</b> возвращена."
    else:
        db.add_casino_treasury(bet)
        res_text = f"🎲 <b>Кости:</b> Ты <b>{p_dice}</b> vs Казино <b>{d_dice}</b>\nПроигрыш <b>-{bet} руб.</b> ушёл в казну."

    if isinstance(message_or_call, CallbackQuery):
        await _safe_delete(message_or_call.message)
        await message_or_call.message.answer(res_text, parse_mode="HTML")
        await message_or_call.answer()
    else:
        await message_or_call.answer(res_text, parse_mode="HTML")


@dp.callback_query(F.data.startswith("cbet:"))
async def cb_casino_bet(call: CallbackQuery, state: FSMContext) -> None:
    _, game, mode = call.data.split(":", 2)
    uid = call.from_user.id
    u = db.ensure_user(uid, call.from_user.username)
    bal = int(u["balance"])
    if mode == "custom":
        await _safe_delete(call.message)
        await state.update_data(casino_game=game)
        await state.set_state(GameStates.waiting_casino_bet)
        await call.message.answer("Введи свою ставку числом:")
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


async def _show_admin(msg: Message, user_id: int) -> None:
    with db.get_connection() as conn:
        t_row = conn.execute("SELECT balance FROM casino_treasury WHERE id = 1").fetchone()
    treasury = int(t_row["balance"]) if t_row else 0
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="💰 +50 000 руб.", callback_data="adm:money:50000"),
                InlineKeyboardButton(text="📈 Уровень 20", callback_data="adm:lvl:20"),
            ],
            [
                InlineKeyboardButton(text="🍔 +5 мал / +5 бол", callback_data="adm:food"),
                InlineKeyboardButton(text="📦 +10 всех рес.", callback_data="adm:res"),
            ],
            [
                InlineKeyboardButton(text="⚡ Фулл выносл. + КД=0", callback_data="adm:stamina_cd"),
                InlineKeyboardButton(text="✍️ Своя выдача", callback_data="adm:custom"),
            ],
            [InlineKeyboardButton(text="🗑 Закрыть", callback_data="msg:del")],
        ]
    )
    await msg.answer(
        f"🛠 <b>Админ-панель Geto City</b>\nКазна казино: <b>{treasury} руб.</b>",
        reply_markup=kb,
        parse_mode="HTML",
    )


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
        for k in ITEM_NAMES:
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
        await _safe_delete(call.message)
        await state.set_state(GameStates.waiting_admin_input)
        await call.message.answer(
            "Формат: <code>деньги 10000</code>, <code>банк 5000</code> или <code>ур 15</code>",
            parse_mode="HTML",
        )
        await call.answer()
        return

    await _safe_delete(call.message)
    await _show_admin(call.message, uid)
    await call.answer()


@dp.message(GameStates.waiting_admin_input)
async def msg_admin_custom(message: Message, state: FSMContext) -> None:
    uid = message.from_user.id
    txt = (message.text or "").strip().lower().split()
    if len(txt) != 2 or not txt[1].isdigit():
        await message.answer("Пиши в формате: <code>деньги 10000</code>, <code>банк 5000</code> или <code>ур 15</code>", parse_mode="HTML")
        return
    cmd, val = txt[0], int(txt[1])
    db.ensure_user(uid)
    with db.get_connection() as conn:
        if cmd in ("деньги", "руб", "баланс"):
            conn.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (val, uid))
            res = f"✅ Выдано <b>+{val} руб.</b>"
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
    await message.answer(res, parse_mode="HTML")


@dp.message(Command("admin"))
async def cmd_admin(message: Message, state: FSMContext) -> None:
    await state.clear()
    await _show_admin(message, message.from_user.id)


@dp.message(F.text)
async def handle_text_menu(message: Message, state: FSMContext) -> None:
    uid = message.from_user.id
    txt = (message.text or "").strip().lower()
    if txt in ("меню", "старт", "помощь", "help"):
        await state.clear()
        await message.answer(_render_text_menu(), reply_markup=text_menu_kb(), parse_mode="HTML")
    elif txt in ("профиль", "проф", "я"):
        await state.clear()
        await message.answer(_render_profile(uid, message.from_user.username), parse_mode="HTML")
    elif txt in ("работы", "работа", "ворк"):
        await state.clear()
        await _show_works_group(message, uid, "res", edit_existing=False)
    elif txt in ("инвентарь", "инв", "хавчик", "еда"):
        await state.clear()
        await _show_inv(message, uid, message.from_user.username, edit_existing=False)
    elif txt in ("инструменты", "инструмент", "тулзы"):
        await state.clear()
        await _show_tools(message, uid, edit_existing=False)
    elif txt in ("бизнес", "биз"):
        await state.clear()
        await _show_biz(message, uid, message.from_user.username, edit_existing=False)
    elif txt == "банк":
        await _show_bank(message, uid, message.from_user.username, state, edit_existing=False)
    elif txt == "рынок":
        await _show_market(message, uid, state, edit_existing=False)
    elif txt == "казино":
        await _show_casino(message, state, edit_existing=False)
    elif txt in ("админ", "админка"):
        await state.clear()
        await _show_admin(message, uid)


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
