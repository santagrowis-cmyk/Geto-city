import asyncio
from datetime import datetime, timezone
import html
import json
import logging
import os
import time
from typing import Any, Dict, List, Optional

from aiohttp import web
from aiogram import Bot, Dispatcher, F
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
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

from database import (
    AUCTION_MIN_OUTBID_MULT,
    BANK_DEPOSIT_FEE,
    BANK_INTEREST_RATE,
    BANK_PERIOD_SEC,
    BANK_WITHDRAW_FEE,
    BUSINESSES,
    CARS,
    CASES,
    CRAFT_GRID_PATTERN,
    CRAFT_NOTHING_CHANCE_PCT,
    CRAFT_PASS_NOTHING_CHANCE_PCT,
    CRAFT_SALVAGE_SHARDS,
    CRAFTABLE_JOBS,
    Database,
    ELITE_CASE_PRICE_USD,
    HOUSES,
    JOBS,
    JOB_CRAFT_NAMES,
    JOB_CRAFT_RECIPES,
    JOB_EMOJI,
    LEVEL_XP_THRESHOLDS,
    LIMITED_BIZ_IDS,
    MAIN_MENU_LAYOUT,
    MARKET_FEE_RATE,
    MARKET_MAX_LOTS,
    MAX_ASSET_UPGRADE_LEVEL,
    MAX_BIZ_UPGRADE_LEVEL,
    MAX_LEVEL,
    MAX_REGULAR_BIZ_PER_USER,
    MONTH_PASS_PRICE_USD,
    MYTHIC_DROP_CHANCE_PCT,
    MYTHIC_SHOP_PRICE_USD,
    PITY_GUARANTEE_EVERY,
    RARITIES_ORDER,
    RARITY_EFFECTS,
    RENTAL_MAX_HOURS,
    RENTAL_MIN_HOURS,
    RESOURCES,
    RUB_PER_USD,
    SHOP_CRAFT_ITEMS,
    SHOP_ITEMS,
    STOREFRONT_BIZ_IDS,
    get_all_items_catalog,
    make_job_craft_id,
    roll_craft_rarity,
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

BOT_TOKEN = (os.getenv("BOT_TOKEN") or "").strip()
if not BOT_TOKEN:
    raise RuntimeError("Не задан токен бота в переменной окружения BOT_TOKEN!")

STARS_PACKS: Dict[str, Dict[str, Any]] = {
    "stars_50": {"stars": 50, "usd": 25.0, "label": "50 ⭐️ -> 25.00 $"},
    "stars_150": {"stars": 150, "usd": 80.0, "label": "150 ⭐️ -> 80.00 $"},
    "stars_350": {"stars": 350, "usd": 200.0, "label": "350 ⭐️ -> 200.00 $"},
    "stars_800": {"stars": 800, "usd": 500.0, "label": "800 ⭐️ -> 500.00 $"},
}

CASE_SHARD_COSTS: Dict[str, int] = {
    "case_auto": 100,
    "case_house": 120,
    "case_elite": 250,
}

db = Database()
dp = Dispatcher()


class UserFlows(StatesGroup):
    transfer_target = State()
    transfer_amount = State()
    bank_deposit = State()
    bank_withdraw = State()
    bank_ex_rub_to_usd = State()
    bank_ex_usd_to_rub = State()
    rent_create_params = State()
    market_list_params = State()
    auction_create_params = State()
    auction_bid_amount = State()
    dice_create_params = State()
    bj_bet_amount = State()


def main_reply_keyboard() -> ReplyKeyboardMarkup:
    rows = [[KeyboardButton(text=label) for label in row] for row in MAIN_MENU_LAYOUT]
    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True)


def _xp_bar(user: Dict[str, Any], width: int = 10) -> str:
    lvl = max(1, min(MAX_LEVEL, int(user.get("level") or 1)))
    xp = int(user.get("xp") or 0)
    if lvl >= MAX_LEVEL:
        return "█" * width + f" (MAX · {xp} XP)"
    cur_floor = int(LEVEL_XP_THRESHOLDS.get(lvl, 0))
    next_ceil = int(LEVEL_XP_THRESHOLDS.get(lvl + 1, cur_floor + 100))
    span = max(1, next_ceil - cur_floor)
    rel = max(0, min(span, xp - cur_floor))
    filled = int(round((rel / span) * width))
    pct = int(round((rel / span) * 100))
    return ("█" * filled) + ("░" * (width - filled)) + f" {pct}% ({rel}/{span} XP)"


def _format_duration_short(sec: float) -> str:
    s = max(0, int(sec))
    h = s // 3600
    m = (s % 3600) // 60
    rem_s = s % 60
    if h > 0:
        return f"{h}ч {m}м"
    if m > 0:
        return f"{m}м {rem_s}с"
    return f"{rem_s}с"


def _format_ts(ts: float) -> str:
    if ts <= 0:
        return "—"
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%d.%m %H:%M UTC")


# ==================== 1. ПРОФИЛЬ, БОНУС И ПЕРЕВОДЫ ====================


async def render_profile_text(user: Dict[str, Any]) -> str:
    now = time.time()
    cups = await db.calculate_cups(user)
    bonus_state = await db.get_bonus_state(int(user["user_id"]))
    pass_status = (
        f"Активен до <b>{_format_ts(float(user.get('pass_until') or 0.0))}</b>"
        if user.get("has_pass")
        else "Не активен"
    )

    boosters: List[str] = []
    cd_charges = int(user.get("cd_boost_charges") or 0)
    if cd_charges > 0:
        boosters.append(f"⏩ Ускоритель КД: <b>{cd_charges} смен</b> (множитель x{float(user.get('cd_boost_mult') or 1.0):g})")
    if user.get("has_pass"):
        boosters.append("🎟 Пропуск: +25% ЗП/XP, +15% ставка вклада, ниже шанс неудачи крафта")
    boosters_text = "\n".join(f"• {b}" for b in boosters) if boosters else "• Нет активных бустеров"

    active_job = ""
    if user.get("active_job_id") and float(user.get("active_job_ends_at") or 0.0) > now:
        j = JOBS.get(str(user["active_job_id"]))
        rem = float(user["active_job_ends_at"]) - now
        j_name = f"{j['emoji']} {j['name']}" if j else str(user["active_job_id"])
        active_job = f"\n⏳ Текущая смена: <b>{j_name}</b> (~{_format_duration_short(rem)})"

    bonus_line = (
        f"🎁 Ежедневный бонус: <b>ГОТОВ</b> (стрик: <b>{bonus_state.get('streak', 0)} дн.</b>)"
        if bonus_state.get("ready")
        else f"🎁 Ежедневный бонус: через <b>{_format_duration_short(float(bonus_state.get('remaining_sec') or 0))}</b> (стрик: <b>{user.get('bonus_streak', 0)} дн.</b>)"
    )

    uname_str = f"@{html.escape(user['username'])}" if user.get("username") else "не указан"
    return (
        f"👤 <b>Профиль — {html.escape(str(user['full_name']))}</b>\n"
        f"🆔 ID: <code>{user['user_id']}</code> · Юзернейм: {uname_str}\n"
        f"🏅 Статус: <b>{html.escape(str(user['status']))}</b> · 🏆 Кубки: <b>{cups}</b>\n"
        f"📈 Уровень: <b>{user['level']}</b> · {_xp_bar(user)}\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"💵 Наличные: <b>{float(user['rub']):,.2f} ₽</b> · <b>{float(user['usd']):,.2f} $</b>\n"
        f"🏦 Вклад в банке: <b>{float(user['bank_rub']):,.2f} ₽</b>\n"
        f"💎 Всего заработано: <b>{float(user['earned_rub']):,.2f} ₽</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"❤️ HP: <b>{user['hp']}/{user['max_hp']}</b> · ⚡️ Энергия: <b>{user['energy']}/{user['max_energy']}</b> · 💧 Выносливость: <b>{user['stamina']}/{user['max_stamina']}</b>\n"
        f"🎰 Гарант кейсов: Авто <b>{user['auto_pity']}/{PITY_GUARANTEE_EVERY}</b> · Дом <b>{user['house_pity']}/{PITY_GUARANTEE_EVERY}</b>\n"
        f"🧩 Осколки кейсов: <b>{user['case_shards']}</b>\n"
        f"🎟 Месячный пропуск: {pass_status}\n"
        f"{bonus_line}{active_job}\n\n"
        f"<b>Активные бустеры и эффекты:</b>\n{boosters_text}"
    )


def profile_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="🎁 Бонус", callback_data="prof:bonus"),
                InlineKeyboardButton(text="💸 Перевод", callback_data="prof:transfer"),
            ],
            [
                InlineKeyboardButton(text="🚗 Гараж", callback_data="prof:garage"),
                InlineKeyboardButton(text="🏠 Жильё", callback_data="prof:houses"),
            ],
            [
                InlineKeyboardButton(text="📦 Кейсы", callback_data="prof:cases"),
                InlineKeyboardButton(text="🎒 Инвентарь", callback_data="prof:inv"),
            ],
            [
                InlineKeyboardButton(text="🎯 Квесты", callback_data="prof:quests"),
                InlineKeyboardButton(text="🔄 Обновить", callback_data="prof:refresh"),
            ],
        ]
    )


@dp.message(CommandStart())
@dp.message(F.text == "👤 Профиль")
async def cmd_profile(message: Message, state: FSMContext) -> None:
    await state.clear()
    if not message.from_user:
        return
    user = await db.ensure_user(
        user_id=message.from_user.id,
        username=message.from_user.username or "",
        full_name=message.from_user.full_name or "Игрок",
    )
    await db.accrue_bank_interest(message.from_user.id)
    fresh = await db.get_user(message.from_user.id) or user
    text = await render_profile_text(fresh)
    await message.answer(text, reply_markup=profile_kb())


@dp.callback_query(F.data == "prof:refresh")
async def cb_profile_refresh(call: CallbackQuery) -> None:
    await call.answer()
    if not call.from_user or not call.message:
        return
    await db.accrue_bank_interest(call.from_user.id)
    user = await db.ensure_user(call.from_user.id, call.from_user.username or "", call.from_user.full_name or "Игрок")
    await call.message.edit_text(await render_profile_text(user), reply_markup=profile_kb())


@dp.callback_query(F.data == "prof:bonus")
async def cb_profile_bonus(call: CallbackQuery) -> None:
    if not call.from_user or not call.message:
        await call.answer()
        return
    await db.ensure_user(call.from_user.id, call.from_user.username or "", call.from_user.full_name or "Игрок")
    ok, msg, _ = await db.claim_daily_bonus(call.from_user.id)
    await call.answer("Бонус получен!" if ok else "Пока недоступно", show_alert=not ok)
    user = await db.get_user(call.from_user.id)
    if user:
        await call.message.edit_text(f"{msg}\n\n" + await render_profile_text(user), reply_markup=profile_kb())
    else:
        await call.message.answer(msg)


@dp.callback_query(F.data == "prof:transfer")
async def cb_transfer_start(call: CallbackQuery, state: FSMContext) -> None:
    await call.answer()
    if not call.from_user or not call.message:
        return
    await state.set_state(UserFlows.transfer_target)
    await call.message.answer(
        "💸 <b>Перевод между игроками</b>\n"
        f"Комиссия банка на переводы: <b>{BANK_DEPOSIT_FEE * 100:g}%</b> (идёт в казну Центрального Банка).\n\n"
        "Введите <b>@username</b> или <b>ID</b> получателя (или отправьте <code>0</code> для отмены):"
    )


@dp.message(UserFlows.transfer_target)
async def flow_transfer_target(message: Message, state: FSMContext) -> None:
    raw = (message.text or "").strip()
    if raw == "0":
        await state.clear()
        await message.answer("Перевод отменён.", reply_markup=main_reply_keyboard())
        return
    target = await db.resolve_user(raw)
    if not target:
        await message.answer("❌ Игрок с таким @username или ID не найден. Попробуйте снова или введите <code>0</code>:")
        return
    await state.update_data(transfer_recipient_id=int(target["user_id"]), transfer_recipient_label=target["full_name"])
    await state.set_state(UserFlows.transfer_amount)
    await message.answer(
        f"👤 Получатель: <b>{html.escape(str(target['full_name']))}</b> (<code>{target['user_id']}</code>)\n"
        "Введите сумму и валюту, например:\n"
        "• <code>5000 руб</code> или <code>5000</code> (рубли ₽)\n"
        "• <code>25 usd</code> или <code>25 $</code> (доллары $)"
    )


@dp.message(UserFlows.transfer_amount)
async def flow_transfer_amount(message: Message, state: FSMContext, bot: Bot) -> None:
    if not message.from_user:
        return
    raw = (message.text or "").strip().lower().replace(",", ".")
    if raw == "0":
        await state.clear()
        await message.answer("Перевод отменён.", reply_markup=main_reply_keyboard())
        return

    currency = "USD" if ("$" in raw or "usd" in raw or "дол" in raw) else "RUB"
    cleaned = "".join(ch for ch in raw if ch.isdigit() or ch == ".")
    try:
        amount = float(cleaned)
    except Exception:
        amount = 0.0

    if amount <= 0:
        await message.answer("❌ Введите корректную положительную сумму (например, <code>1500</code> или <code>20 $</code>):")
        return

    data = await state.get_data()
    recipient_id = int(data["transfer_recipient_id"])
    await state.clear()

    ok, msg, info = await db.transfer_funds(
        sender_id=message.from_user.id,
        recipient_target=recipient_id,
        amount=amount,
        currency=currency,
        fee_rate=BANK_DEPOSIT_FEE,
        treasury_biz_id="biz_bank",
    )
    await message.answer(msg, reply_markup=main_reply_keyboard())

    if ok and info:
        try:
            await bot.send_message(
                chat_id=recipient_id,
                text=(
                    f"📥 <b>Вам поступил перевод!</b>\n"
                    f"От: <b>{html.escape(str(info['sender_name']))}</b> (<code>{message.from_user.id}</code>)\n"
                    f"Зачислено: <b>+{float(info['payout']):,.2f} {info['symbol']}</b>"
                ),
            )
        except Exception:
            pass


# ==================== 2. КЕЙСЫ, ГАРАНТ (20-Й КЕЙС), X5 И ОСКОЛКИ ====================


def _cases_menu_kb(user: Dict[str, Any]) -> InlineKeyboardMarkup:
    cases_map = user.get("cases") or {}
    shards = int(user.get("case_shards") or 0)
    rows: List[List[InlineKeyboardButton]] = []

    for cid, c_cfg in CASES.items():
        cnt = int(cases_map.get(cid, 0))
        sym = "₽" if c_cfg["currency"] == "RUB" else "$"
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"{c_cfg['emoji']} {c_cfg['name']} ({cnt} шт.)",
                    callback_data=f"case:open:{cid}:1",
                ),
                InlineKeyboardButton(
                    text=f"🔥 x5 {c_cfg['name']}",
                    callback_data=f"case:open:{cid}:5",
                ),
            ]
        )
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"🛒 Купить {c_cfg['name']} · {float(c_cfg['price']):,.0f} {sym}",
                    callback_data=f"case:buy:{cid}",
                )
            ]
        )

    for cid, cost in CASE_SHARD_COSTS.items():
        c_cfg = CASES[cid]
        mark = "✅" if shards >= cost else "🔒"
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"{mark} Крафт {c_cfg['name']} ({cost} оск.)",
                    callback_data=f"case:craft:{cid}",
                )
            ]
        )

    rows.append([InlineKeyboardButton(text="🧩 Разобрать крафт в осколки", callback_data="case:salvage_menu")])
    rows.append([InlineKeyboardButton(text="⬅️ В профиль", callback_data="prof:refresh")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


async def render_cases_text(user: Dict[str, Any]) -> str:
    cases_map = user.get("cases") or {}
    lines = [
        "📦 <b>Кейсы, гарант (x20) и осколки</b>",
        f"🎰 Гарант: Авто <b>{user.get('auto_pity', 0)}/{PITY_GUARANTEE_EVERY}</b> · Дом <b>{user.get('house_pity', 0)}/{PITY_GUARANTEE_EVERY}</b>",
        f"🧩 Осколков кейсов: <b>{user.get('case_shards', 0)}</b>",
        "━━━━━━━━━━━━━━━━━━━━",
    ]
    for cid, c_cfg in CASES.items():
        cnt = int(cases_map.get(cid, 0))
        sym = "₽" if c_cfg["currency"] == "RUB" else "$"
        if c_cfg["kind"] in ("auto", "house"):
            chances = f"70% обычный / 29% средний / 1% элита (гарант на {PITY_GUARANTEE_EVERY}-й: 95% средний / 5% элита)"
        else:
            chances = "90% средний / 10% элита (без обычного класса)"
        lines.append(
            f"{c_cfg['emoji']} <b>{c_cfg['name']}</b> — в наличии: <b>{cnt} шт.</b> · цена: <b>{float(c_cfg['price']):,.0f} {sym}</b>\n"
            f"   <i>{chances}</i>"
        )
    lines.append(
        f"\nКрафт из осколков: Авто — {CASE_SHARD_COSTS['case_auto']}, "
        f"Дом — {CASE_SHARD_COSTS['case_house']}, Элитный — {CASE_SHARD_COSTS['case_elite']} осколков."
    )
    return "\n".join(lines)


@dp.callback_query(F.data == "prof:cases")
async def cb_cases_menu(call: CallbackQuery) -> None:
    await call.answer()
    if not call.from_user or not call.message:
        return
    user = await db.ensure_user(call.from_user.id, call.from_user.username or "", call.from_user.full_name or "Игрок")
    await call.message.edit_text(await render_cases_text(user), reply_markup=_cases_menu_kb(user))


@dp.callback_query(F.data.startswith("case:buy:"))
async def cb_case_buy(call: CallbackQuery) -> None:
    if not call.from_user or not call.message:
        await call.answer()
        return
    case_id = call.data.split(":", 2)[2]
    ok, msg = await db.buy_shop_item(call.from_user.id, case_id, qty=1)
    await call.answer("Куплено!" if ok else "Ошибка", show_alert=not ok)
    user = await db.get_user(call.from_user.id)
    if user:
        await call.message.edit_text(f"{msg}\n\n" + await render_cases_text(user), reply_markup=_cases_menu_kb(user))
    else:
        await call.message.answer(msg)


@dp.callback_query(F.data.startswith("case:open:"))
async def cb_case_open(call: CallbackQuery) -> None:
    if not call.from_user or not call.message:
        await call.answer()
        return
    parts = call.data.split(":")
    case_id = parts[2]
    qty = int(parts[3]) if len(parts) > 3 else 1

    ok, msg, _ = await db.open_cases_batch(call.from_user.id, case_id=case_id, qty=qty, buy_if_missing=True)
    if ok:
        await db.record_quest_progress(call.from_user.id, "cases_opened", amount=qty)
    await call.answer("Открыто!" if ok else "Ошибка", show_alert=not ok)
    user = await db.get_user(call.from_user.id)
    if user:
        await call.message.edit_text(f"{msg}\n\n" + await render_cases_text(user), reply_markup=_cases_menu_kb(user))
    else:
        await call.message.answer(msg)


@dp.callback_query(F.data.startswith("case:craft:"))
async def cb_case_craft(call: CallbackQuery) -> None:
    if not call.from_user or not call.message:
        await call.answer()
        return
    case_id = call.data.split(":", 2)[2]
    cost = CASE_SHARD_COSTS.get(case_id, 100)
    ok, msg = await db.craft_case_from_shards(call.from_user.id, case_id=case_id, shards_cost=cost)
    await call.answer("Собрано!" if ok else "Недостаточно осколков", show_alert=not ok)
    user = await db.get_user(call.from_user.id)
    if user:
        await call.message.edit_text(f"{msg}\n\n" + await render_cases_text(user), reply_markup=_cases_menu_kb(user))
    else:
        await call.message.answer(msg)


@dp.callback_query(F.data == "case:salvage_menu")
async def cb_case_salvage_menu(call: CallbackQuery) -> None:
    await call.answer()
    if not call.from_user or not call.message:
        return
    user = await db.ensure_user(call.from_user.id, call.from_user.username or "", call.from_user.full_name or "Игрок")
    cat = get_all_items_catalog()
    inv = user.get("inventory") or {}
    craft_entries = [(iid, int(q)) for iid, q in inv.items() if int(q) > 0 and cat.get(iid, {}).get("kind") == "craft"]

    if not craft_entries:
        await call.message.edit_text(
            "🧩 У вас нет крафт-предметов для разбора в осколки.",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад к кейсам", callback_data="prof:cases")]]),
        )
        return

    rows: List[List[InlineKeyboardButton]] = []
    lines = ["🧩 <b>Разбор крафт-предметов в осколки</b>", "Выберите предмет (разбирается по 1 шт.):"]
    for iid, q in craft_entries:
        meta = cat[iid]
        rar = str(meta.get("rarity") or "Обычный")
        shards_give = CRAFT_SALVAGE_SHARDS.get(rar, 5)
        lines.append(f"• <b>{meta['name']}</b> [{rar}] — x{q} -> <b>+{shards_give} осколков</b>")
        rows.append([InlineKeyboardButton(text=f"🧩 {meta['name']} (+{shards_give} оск.)", callback_data=f"case:salvage_do:{iid}")])

    rows.append([InlineKeyboardButton(text="⬅️ Назад к кейсам", callback_data="prof:cases")])
    await call.message.edit_text("\n".join(lines), reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


@dp.callback_query(F.data.startswith("case:salvage_do:"))
async def cb_case_salvage_do(call: CallbackQuery) -> None:
    if not call.from_user or not call.message:
        await call.answer()
        return
    item_id = call.data.split(":", 2)[2]
    ok, msg = await db.salvage_craft_to_shards(call.from_user.id, item_id=item_id, qty=1)
    await call.answer("Разобрано!" if ok else "Ошибка", show_alert=not ok)
    user = await db.get_user(call.from_user.id)
    if user:
        await call.message.edit_text(f"{msg}\n\n" + await render_cases_text(user), reply_markup=_cases_menu_kb(user))
    else:
        await call.message.answer(msg)


# ==================== 3. ГАРАЖ, НЕДВИЖИМОСТЬ, ТЮНИНГ И РАЗБОР ДУБЛЕЙ ====================


@dp.callback_query(F.data == "prof:garage")
async def cb_garage_list(call: CallbackQuery) -> None:
    await call.answer()
    if not call.from_user or not call.message:
        return
    user = await db.ensure_user(call.from_user.id, call.from_user.username or "", call.from_user.full_name or "Игрок")
    cars = list(user.get("cars") or [])
    upgrades = user.get("asset_upgrades") or {}

    if not cars:
        await call.message.edit_text(
            "🚗 <b>Гараж пуст.</b> Откройте Автокейс или Элитный кейс либо купите авто на Маркете.",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ В профиль", callback_data="prof:refresh")]]),
        )
        return

    unique_ids: List[str] = []
    for cid in cars:
        if cid not in unique_ids:
            unique_ids.append(cid)

    lines = ["🚗 <b>Ваш гараж</b> (нажмите на авто для тюнинга, разбора дублей или выставления на маркет):"]
    rows: List[List[InlineKeyboardButton]] = []
    for cid in unique_ids:
        cfg = CARS.get(cid)
        if not cfg:
            continue
        cnt = cars.count(cid)
        u_lvl = int(upgrades.get(cid, 1))
        bonus_pct = float(cfg.get("work_bonus_pct", 0)) + (u_lvl - 1) * 3.0
        cups_val = int(cfg.get("cups", 0)) + (u_lvl - 1) * 10
        lines.append(f"• <b>{cfg['name']}</b> (x{cnt}, {u_lvl}/{MAX_ASSET_UPGRADE_LEVEL} ур.) — +{bonus_pct:g}% ЗП, +{cups_val} кубков")
        rows.append([InlineKeyboardButton(text=f"🚗 {cfg['name']} (x{cnt} · {u_lvl} ур.)", callback_data=f"gar:view:{cid}")])

    rows.append([InlineKeyboardButton(text="⬅️ В профиль", callback_data="prof:refresh")])
    await call.message.edit_text("\n".join(lines), reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


@dp.callback_query(F.data.startswith("gar:view:"))
async def cb_garage_view(call: CallbackQuery) -> None:
    if not call.from_user or not call.message:
        await call.answer()
        return
    car_id = call.data.split(":", 2)[2]
    cfg = CARS.get(car_id)
    user = await db.get_user(call.from_user.id)
    if not cfg or not user:
        await call.answer("Не найдено", show_alert=True)
        return

    cars = list(user.get("cars") or [])
    cnt = cars.count(car_id)
    if cnt <= 0:
        await call.answer("Машины нет в гараже", show_alert=True)
        return

    await call.answer()
    u_lvl = int((user.get("asset_upgrades") or {}).get(car_id, 1))
    bonus_pct = float(cfg.get("work_bonus_pct", 0)) + (u_lvl - 1) * 3.0
    cups_val = int(cfg.get("cups", 0)) + (u_lvl - 1) * 10
    up_cost = round(float(cfg["price_rub"]) * 0.35 * u_lvl, 2)

    text = (
        f"🚗 <b>{cfg['name']}</b>\n"
        f"{cfg['desc']}\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"📦 В наличии: <b>{cnt} шт.</b>\n"
        f"🔧 Уровень тюнинга: <b>{u_lvl}/{MAX_ASSET_UPGRADE_LEVEL}</b>\n"
        f"💼 Бонус к ЗП: <b>+{bonus_pct:g}%</b> · 🏆 Кубки: <b>+{cups_val}</b>\n"
        f"💰 Цена тюнинга до {min(MAX_ASSET_UPGRADE_LEVEL, u_lvl + 1)} ур.: <b>{up_cost:,.0f} ₽</b>"
    )
    rows: List[List[InlineKeyboardButton]] = []
    if u_lvl < MAX_ASSET_UPGRADE_LEVEL:
        rows.append([InlineKeyboardButton(text=f"🔧 Тюнинг ({up_cost:,.0f} ₽)", callback_data=f"gar:up:{car_id}")])
    if cnt >= 2:
        rows.append(
            [
                InlineKeyboardButton(text=f"♻️ Дубль (+{cfg['salvage_rub']:,.0f} ₽)", callback_data=f"gar:salv:rub:{car_id}"),
                InlineKeyboardButton(text=f"🧩 Осколки (+{cfg['shards']})", callback_data=f"gar:salv:shards:{car_id}"),
            ]
        )
    rows.append([InlineKeyboardButton(text="🛍 Выставить на маркет", callback_data=f"mkt:quick:car:{car_id}")])
    rows.append([InlineKeyboardButton(text="⬅️ В гараж", callback_data="prof:garage")])
    await call.message.edit_text(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


@dp.callback_query(F.data.startswith("gar:up:"))
async def cb_garage_upgrade(call: CallbackQuery) -> None:
    if not call.from_user or not call.message:
        await call.answer()
        return
    car_id = call.data.split(":", 2)[2]
    ok, msg = await db.upgrade_car(call.from_user.id, car_id)
    await call.answer(msg[:190], show_alert=not ok)
    await cb_garage_view(call)


@dp.callback_query(F.data.startswith("gar:salv:"))
async def cb_garage_salvage(call: CallbackQuery) -> None:
    if not call.from_user or not call.message:
        await call.answer()
        return
    _, _, mode, car_id = call.data.split(":", 3)
    ok, msg = await db.salvage_duplicate_car(call.from_user.id, car_id=car_id, mode=mode)
    await call.answer(msg[:190], show_alert=not ok)
    user = await db.get_user(call.from_user.id)
    if user and car_id in (user.get("cars") or []):
        await cb_garage_view(call)
    else:
        await cb_garage_list(call)


@dp.callback_query(F.data == "prof:houses")
async def cb_houses_list(call: CallbackQuery) -> None:
    await call.answer()
    if not call.from_user or not call.message:
        return
    user = await db.ensure_user(call.from_user.id, call.from_user.username or "", call.from_user.full_name or "Игрок")
    houses = user.get("houses") or {}
    upgrades = user.get("asset_upgrades") or {}

    owned = [(hid, int(q)) for hid, q in houses.items() if int(q) > 0 and hid in HOUSES]
    if not owned:
        await call.message.edit_text(
            "🏠 <b>Недвижимости пока нет.</b> Откройте Жилищный или Элитный кейс либо купите жильё на Маркете.",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ В профиль", callback_data="prof:refresh")]]),
        )
        return

    lines = ["🏠 <b>Ваша недвижимость</b>:"]
    rows: List[List[InlineKeyboardButton]] = []
    for hid, cnt in owned:
        cfg = HOUSES[hid]
        u_lvl = int(upgrades.get(hid, 1))
        bonus_pct = float(cfg.get("work_bonus_pct", 0)) + (u_lvl - 1) * 3.0
        cups_val = int(cfg.get("cups", 0)) + (u_lvl - 1) * 10
        lines.append(f"• <b>{cfg['class_name']}</b> (x{cnt}, {u_lvl}/{MAX_ASSET_UPGRADE_LEVEL} ур.) — +{bonus_pct:g}% ЗП, +{cups_val} кубков за шт.")
        rows.append([InlineKeyboardButton(text=f"🏠 {cfg['class_name']} (x{cnt} · {u_lvl} ур.)", callback_data=f"house:view:{hid}")])

    rows.append([InlineKeyboardButton(text="⬅️ В профиль", callback_data="prof:refresh")])
    await call.message.edit_text("\n".join(lines), reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


@dp.callback_query(F.data.startswith("house:view:"))
async def cb_house_view(call: CallbackQuery) -> None:
    if not call.from_user or not call.message:
        await call.answer()
        return
    house_id = call.data.split(":", 2)[2]
    cfg = HOUSES.get(house_id)
    user = await db.get_user(call.from_user.id)
    if not cfg or not user:
        await call.answer("Не найдено", show_alert=True)
        return

    cnt = int((user.get("houses") or {}).get(house_id, 0))
    if cnt <= 0:
        await call.answer("Жилья нет в собственности", show_alert=True)
        return

    await call.answer()
    u_lvl = int((user.get("asset_upgrades") or {}).get(house_id, 1))
    bonus_pct = float(cfg.get("work_bonus_pct", 0)) + (u_lvl - 1) * 3.0
    cups_val = int(cfg.get("cups", 0)) + (u_lvl - 1) * 10
    up_cost = round(float(cfg["price_rub"]) * 0.35 * u_lvl, 2)

    text = (
        f"🏠 <b>{cfg['class_name']}</b>\n"
        f"{cfg['desc']}\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"📦 В наличии: <b>{cnt} шт.</b>\n"
        f"🔧 Уровень улучшения: <b>{u_lvl}/{MAX_ASSET_UPGRADE_LEVEL}</b>\n"
        f"💼 Бонус к ЗП: <b>+{bonus_pct:g}%</b> · 🏆 Кубки: <b>+{cups_val}</b> за шт.\n"
        f"💰 Цена улучшения до {min(MAX_ASSET_UPGRADE_LEVEL, u_lvl + 1)} ур.: <b>{up_cost:,.0f} ₽</b>"
    )
    rows: List[List[InlineKeyboardButton]] = []
    if u_lvl < MAX_ASSET_UPGRADE_LEVEL:
        rows.append([InlineKeyboardButton(text=f"🔧 Улучшить ({up_cost:,.0f} ₽)", callback_data=f"house:up:{house_id}")])
    if cnt >= 2:
        rows.append(
            [
                InlineKeyboardButton(text=f"♻️ Дубль (+{cfg['salvage_rub']:,.0f} ₽)", callback_data=f"house:salv:rub:{house_id}"),
                InlineKeyboardButton(text=f"🧩 Осколки (+{cfg['shards']})", callback_data=f"house:salv:shards:{house_id}"),
            ]
        )
    rows.append([InlineKeyboardButton(text="🛍 Выставить на маркет", callback_data=f"mkt:quick:house:{house_id}")])
    rows.append([InlineKeyboardButton(text="⬅️ К недвижимости", callback_data="prof:houses")])
    await call.message.edit_text(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


@dp.callback_query(F.data.startswith("house:up:"))
async def cb_house_upgrade(call: CallbackQuery) -> None:
    if not call.from_user or not call.message:
        await call.answer()
        return
    house_id = call.data.split(":", 2)[2]
    ok, msg = await db.upgrade_house(call.from_user.id, house_id)
    await call.answer(msg[:190], show_alert=not ok)
    await cb_house_view(call)


@dp.callback_query(F.data.startswith("house:salv:"))
async def cb_house_salvage(call: CallbackQuery) -> None:
    if not call.from_user or not call.message:
        await call.answer()
        return
    _, _, mode, house_id = call.data.split(":", 3)
    ok, msg = await db.salvage_duplicate_house(call.from_user.id, house_id=house_id, mode=mode)
    await call.answer(msg[:190], show_alert=not ok)
    user = await db.get_user(call.from_user.id)
    if user and int((user.get("houses") or {}).get(house_id, 0)) > 0:
        await cb_house_view(call)
    else:
        await cb_houses_list(call)


@dp.callback_query(F.data == "prof:inv")
async def cb_profile_inv(call: CallbackQuery) -> None:
    await call.answer()
    if not call.from_user or not call.message:
        return
    user = await db.ensure_user(call.from_user.id, call.from_user.username or "", call.from_user.full_name or "Игрок")
    items = db.get_inventory_summary(user)
    if not items:
        await call.message.edit_text(
            "🎒 <b>Инвентарь пуст.</b>",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ В профиль", callback_data="prof:refresh")]]),
        )
        return

    res_lines = [f"• {it['name']} — <b>x{it['qty']}</b> (скупка: {it['sell_rub']:,.0f} ₽/шт.)" for it in items if it["kind"] == "res"]
    craft_lines = [
        f"• 🔨 <b>{it['name']}</b> [{it.get('rarity') or ''}] — <b>x{it['qty']}</b> (скупка: {it['sell_rub']:,.0f} ₽/шт.)"
        for it in items
        if it["kind"] == "craft"
    ]
    text = (
        "🎒 <b>Инвентарь</b>\n\n"
        "<b>Ресурсы:</b>\n" + ("\n".join(res_lines) if res_lines else "— нет")
        + "\n\n<b>Крафт-предметы:</b>\n" + ("\n".join(craft_lines) if craft_lines else "— нет")
    )
    await call.message.edit_text(
        text,
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="🔨 Крафт и скупка", callback_data="craft:open")],
                [InlineKeyboardButton(text="⬅️ В профиль", callback_data="prof:refresh")],
            ]
        ),
    )


# ==================== 4. МАГАЗИН ====================


def _shop_tabs_kb() -> InlineKeyboardMarkup:
    tabs = [
        ("📦 Кейсы", "shop:tab:case"),
        ("🩹 Бустеры и HP", "shop:tab:vit"),
        ("🧰 Крафт-паки", "shop:tab:pack"),
        ("🎟 Пропуск/Мифики", "shop:tab:mythic"),
        ("⭐️ Stars", "shop:tab:stars"),
    ]
    row1 = [InlineKeyboardButton(text=t, callback_data=cd) for t, cd in tabs[:2]]
    row2 = [InlineKeyboardButton(text=t, callback_data=cd) for t, cd in tabs[2:4]]
    row3 = [InlineKeyboardButton(text=t, callback_data=cd) for t, cd in tabs[4:]]
    return InlineKeyboardMarkup(inline_keyboard=[row1, row2, row3])


async def render_shop_tab(user: Dict[str, Any], tab: str) -> tuple[str, InlineKeyboardMarkup]:
    rows: List[List[InlineKeyboardButton]] = []
    header = (
        f"🛒 <b>Магазин</b> · Баланс: <b>{float(user['rub']):,.2f} ₽</b> · <b>{float(user['usd']):,.2f} $</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
    )

    if tab == "case":
        lines = [header + "<b>📦 Кейсы:</b>"]
        for iid, cfg in SHOP_ITEMS.items():
            if cfg.get("category") != "case":
                continue
            sym = "₽" if cfg["currency"] == "RUB" else "$"
            lines.append(f"{cfg['emoji']} <b>{cfg['name']}</b> — <b>{float(cfg['price']):,.0f} {sym}</b>\n<i>{cfg['desc']}</i>")
            rows.append([InlineKeyboardButton(text=f"Купить {cfg['name']} · {float(cfg['price']):,.0f} {sym}", callback_data=f"shop:buy:{iid}")])

    elif tab == "vit":
        lines = [header + "<b>🩹 Аптечки HP, бустеры энергии/выносливости и ускорители КД:</b>"]
        for iid, cfg in SHOP_ITEMS.items():
            if cfg.get("category") not in ("med", "boost", "cd"):
                continue
            sym = "₽" if cfg["currency"] == "RUB" else "$"
            lines.append(f"{cfg['emoji']} <b>{cfg['name']}</b> — <b>{float(cfg['price']):,.0f} {sym}</b>\n<i>{cfg['desc']}</i>")
            rows.append([InlineKeyboardButton(text=f"Купить {cfg['name']} · {float(cfg['price']):,.0f} {sym}", callback_data=f"shop:buy:{iid}")])

    elif tab == "pack":
        lines = [header + "<b>🧰 Крафт-наборы и паки ресурсов:</b>"]
        for iid, cfg in SHOP_ITEMS.items():
            if cfg.get("category") != "pack":
                continue
            sym = "₽" if cfg["currency"] == "RUB" else "$"
            lines.append(f"{cfg['emoji']} <b>{cfg['name']}</b> — <b>{float(cfg['price']):,.0f} {sym}</b>\n<i>{cfg['desc']}</i>")
            rows.append([InlineKeyboardButton(text=f"Купить {cfg['name']} · {float(cfg['price']):,.0f} {sym}", callback_data=f"shop:buy:{iid}")])

    elif tab == "mythic":
        pass_state = f"Активен до {_format_ts(float(user.get('pass_until') or 0.0))}" if user.get("has_pass") else "Не активен"
        lines = [
            header + "<b>🎟 Пропуск и Мифики (покупка только за $):</b>\n"
            f"Текущий статус пропуска: <b>{pass_state}</b>\n\n"
            f"🎟 <b>Месячный пропуск (30 дн.)</b> — <b>{MONTH_PASS_PRICE_USD:,.0f} $</b>\n"
            "<i>+25% к ЗП и XP, +15% ставка вклада, ниже шанс неудачи при крафте.</i>\n\n"
            f"✨ <b>Мифические предметы (x2 ЗП и 0 сек. КД)</b> — <b>{MYTHIC_SHOP_PRICE_USD:,.0f} $</b> каждый:"
        ]
        rows.append([InlineKeyboardButton(text=f"🎟 Пропуск 30 дн. ({MONTH_PASS_PRICE_USD:,.0f} $)", callback_data="shop:buy_pass_usd")])
        for mid, m_cfg in SHOP_CRAFT_ITEMS.items():
            rows.append(
                [
                    InlineKeyboardButton(
                        text=f"✨ {m_cfg['emoji']} {m_cfg['name']} ({MYTHIC_SHOP_PRICE_USD:,.0f} $)",
                        callback_data=f"shop:buy_mythic:{mid}",
                    )
                ]
            )

    else:
        lines = [
            header + "<b>⭐️ Пополнение долларов ($) за Telegram Stars:</b>\n"
            "Выберите пакет Stars для мгновенного пополнения баланса в $:"
        ]
        for pid, p_cfg in STARS_PACKS.items():
            rows.append([InlineKeyboardButton(text=f"⭐️ {p_cfg['label']}", callback_data=f"shop:stars:{pid}")])

    nav_rows = _shop_tabs_kb().inline_keyboard
    return "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows + nav_rows)


@dp.message(F.text == "🛒 Магазин")
async def cmd_shop(message: Message, state: FSMContext) -> None:
    await state.clear()
    if not message.from_user:
        return
    user = await db.ensure_user(message.from_user.id, message.from_user.username or "", message.from_user.full_name or "Игрок")
    text, kb = await render_shop_tab(user, "case")
    await message.answer(text, reply_markup=kb)


@dp.callback_query(F.data.startswith("shop:tab:"))
async def cb_shop_tab(call: CallbackQuery) -> None:
    await call.answer()
    if not call.from_user or not call.message:
        return
    tab = call.data.split(":", 2)[2]
    user = await db.ensure_user(call.from_user.id, call.from_user.username or "", call.from_user.full_name or "Игрок")
    text, kb = await render_shop_tab(user, tab)
    await call.message.edit_text(text, reply_markup=kb)


@dp.callback_query(F.data.startswith("shop:buy:"))
async def cb_shop_buy(call: CallbackQuery) -> None:
    if not call.from_user or not call.message:
        await call.answer()
        return
    item_id = call.data.split(":", 2)[2]
    cfg = SHOP_ITEMS.get(item_id)
    tab = "case"
    if cfg:
        cat = cfg.get("category")
        if cat in ("med", "boost", "cd"):
            tab = "vit"
        elif cat == "pack":
            tab = "pack"
    ok, msg = await db.buy_shop_item(call.from_user.id, item_id, qty=1)
    await call.answer("Куплено!" if ok else "Ошибка", show_alert=not ok)
    user = await db.get_user(call.from_user.id)
    if user:
        text, kb = await render_shop_tab(user, tab)
        await call.message.edit_text(f"{msg}\n\n" + text, reply_markup=kb)
    else:
        await call.message.answer(msg)


@dp.callback_query(F.data == "shop:buy_pass_usd")
async def cb_shop_buy_pass(call: CallbackQuery) -> None:
    if not call.from_user or not call.message:
        await call.answer()
        return
    ok, msg = await db.buy_month_pass_usd(call.from_user.id)
    await call.answer("Активировано!" if ok else "Недостаточно $", show_alert=not ok)
    user = await db.get_user(call.from_user.id)
    if user:
        text, kb = await render_shop_tab(user, "mythic")
        await call.message.edit_text(f"{msg}\n\n" + text, reply_markup=kb)
    else:
        await call.message.answer(msg)


@dp.callback_query(F.data.startswith("shop:buy_mythic:"))
async def cb_shop_buy_mythic(call: CallbackQuery) -> None:
    if not call.from_user or not call.message:
        await call.answer()
        return
    item_id = call.data.split(":", 2)[2]
    ok, msg = await db.buy_mythic_item_usd(call.from_user.id, item_id)
    await call.answer("Куплено!" if ok else "Недостаточно $", show_alert=not ok)
    user = await db.get_user(call.from_user.id)
    if user:
        text, kb = await render_shop_tab(user, "mythic")
        await call.message.edit_text(f"{msg}\n\n" + text, reply_markup=kb)
    else:
        await call.message.answer(msg)


@dp.callback_query(F.data.startswith("shop:stars:"))
async def cb_shop_stars_invoice(call: CallbackQuery, bot: Bot) -> None:
    if not call.from_user or not call.message:
        await call.answer()
        return
    pack_id = call.data.split(":", 2)[2]
    pack = STARS_PACKS.get(pack_id)
    if not pack:
        await call.answer("Пакет не найден", show_alert=True)
        return

    await call.answer("Счёт на оплату Stars отправлен!")
    stars_amt = int(pack["stars"])
    usd_amt = float(pack["usd"])
    await bot.send_invoice(
        chat_id=call.from_user.id,
        title=f"Пополнение баланса: {usd_amt:,.2f} $",
        description=f"Зачисление {usd_amt:,.2f} $ на игровой счёт за {stars_amt} Telegram Stars.",
        payload=f"stars_usd:{pack_id}:{call.from_user.id}",
        provider_token="",
        currency="XTR",
        prices=[LabeledPrice(label=f"{usd_amt:,.2f} $", amount=stars_amt)],
    )


@dp.pre_checkout_query()
async def on_pre_checkout(pre_checkout_query: PreCheckoutQuery) -> None:
    await pre_checkout_query.answer(ok=True)


@dp.message(F.successful_payment)
async def on_successful_payment(message: Message) -> None:
    if not message.from_user or not message.successful_payment:
        return
    sp = message.successful_payment
    charge_id = str(sp.telegram_payment_charge_id or "").strip()
    if not charge_id:
        return

    if await db.is_stars_charge_processed(charge_id):
        return

    parts = str(sp.invoice_payload or "").split(":")
    pack_id = parts[1] if len(parts) > 1 else ""
    pack = STARS_PACKS.get(pack_id)
    if pack:
        usd_amt = float(pack["usd"])
        stars_amt = int(pack["stars"])
    else:
        stars_amt = int(sp.total_amount or 0)
        usd_amt = round(stars_amt * 0.5, 2)

    await db.ensure_user(message.from_user.id, message.from_user.username or "", message.from_user.full_name or "Игрок")
    await db.record_stars_charge(charge_id=charge_id, user_id=message.from_user.id, usd_amount=usd_amt, stars_amount=stars_amt)
    await db.adjust_balance(message.from_user.id, usd_delta=usd_amt)
    await message.answer(f"⭐️ Оплата прошла! На ваш баланс зачислено <b>+{usd_amt:,.2f} $</b>.")


# ==================== 5. РАБОТЫ + ЖИВОЙ ПРОГРЕСС СМЕНЫ ====================


def _jobs_list_kb(user: Dict[str, Any]) -> InlineKeyboardMarkup:
    lvl = int(user.get("level") or 1)
    rows: List[List[InlineKeyboardButton]] = []
    for jid, j in JOBS.items():
        unlocked = lvl >= int(j["req_level"])
        tier_mark = "⚡️" if j.get("tier") == "basic" else "💧"
        lock_mark = "" if unlocked else f" 🔒{j['req_level']}ур."
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"{tier_mark} {j['emoji']} {j['name']} ({j['pay_min']}–{j['pay_max']} ₽){lock_mark}",
                    callback_data=f"job:card:{jid}",
                )
            ]
        )
    return InlineKeyboardMarkup(inline_keyboard=rows)


async def render_jobs_menu(user: Dict[str, Any]) -> str:
    return (
        "💼 <b>Работы</b>\n"
        f"Уровень: <b>{user['level']}</b> · ❤️ HP: <b>{user['hp']}/{user['max_hp']}</b>\n"
        f"⚡️ Энергия (базовые): <b>{user['energy']}/{user['max_energy']}</b> · "
        f"💧 Выносливость (продвинутые): <b>{user['stamina']}/{user['max_stamina']}</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "Выберите профессию для просмотра бонусов и начала смены:"
    )


def _job_card_kb(job_id: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="▶️ Начать смену", callback_data=f"job:start:{job_id}")],
            [InlineKeyboardButton(text="⬅️ К списку работ", callback_data="job:menu")],
        ]
    )


async def render_job_card(user: Dict[str, Any], job_id: str) -> str:
    j = JOBS[job_id]
    b = db.get_work_bonuses_breakdown(user, job_id)
    res_cost_label = f"⚡️ Энергия: <b>{j['energy']}</b>" if j.get("tier") == "basic" else f"💧 Выносливость: <b>{j['energy']}</b>"
    drop_label = "—"
    if j.get("drop_res") in RESOURCES:
        drop_label = f"{RESOURCES[j['drop_res']]['name']} ({j.get('drop_chance', 0):g}%)"

    est_duration = max(0.0, round(float(j["duration_sec"]) * float(b["effective_cd_mult"]), 2))
    return (
        f"{j['emoji']} <b>{j['name']}</b> ({'Базовая' if j.get('tier') == 'basic' else 'Продвинутая'})\n"
        f"<i>{j['desc']}</i>\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"📊 Требуемый уровень: <b>{j['req_level']}</b> · Шанс успеха: <b>{j['success_chance']:g}%</b>\n"
        f"💵 Базовая оплата: <b>{j['pay_min']:,} – {j['pay_max']:,} ₽</b>\n"
        f"📈 Ваш бонус к ЗП: <b>+{b['pay_bonus_pct']:g}%</b> (x{b['pay_mult']:g})\n"
        f"⏱ КД смены: <b>{est_duration:g} сек.</b> (сокращение: <b>-{b['cd_reduction_pct']:g}%</b>)\n"
        f"{res_cost_label} · ❤️ Потеря HP: <b>-{j['hp_loss']}</b> · ✨ Опыт: <b>+{j['xp_gain']} XP</b>\n"
        f"🎁 Дроп ресурса: <b>{drop_label}</b>"
    )


def _progress_bar_str(elapsed: float, total: float, width: int = 12) -> str:
    if total <= 0:
        return "█" * width + " 100%"
    ratio = max(0.0, min(1.0, elapsed / total))
    filled = int(round(ratio * width))
    pct = int(round(ratio * 100))
    return ("█" * filled) + ("░" * (width - filled)) + f" {pct}%"


async def _run_live_shift(bot: Bot, chat_id: int, user_id: int, job_id: str, duration_sec: float) -> None:
    job = JOBS[job_id]
    started_at = time.time()
    ends_at = started_at + duration_sec
    live_msg = await bot.send_message(
        chat_id=chat_id,
        text=(
            f"⏳ <b>Смена идёт — {job['emoji']} {job['name']}</b>\n"
            f"{_progress_bar_str(0.0, duration_sec)}\n"
            f"Осталось: <b>{duration_sec:.1f} сек.</b>"
        ),
    )

    step_sleep = max(1.0, min(3.0, duration_sec / 4.0))
    while True:
        now = time.time()
        rem = ends_at - now
        if rem <= 0:
            break
        await asyncio.sleep(min(step_sleep, rem))
        now2 = time.time()
        rem2 = max(0.0, ends_at - now2)
        elapsed2 = max(0.0, duration_sec - rem2)
        try:
            await live_msg.edit_text(
                f"⏳ <b>Смена идёт — {job['emoji']} {job['name']}</b>\n"
                f"{_progress_bar_str(elapsed2, duration_sec)}\n"
                f"Осталось: <b>{rem2:.1f} сек.</b>"
            )
        except Exception:
            pass

    ok_done, result_text = await db.complete_job_process(user_id, job_id)
    if not ok_done:
        return
    try:
        await live_msg.edit_text(result_text)
    except Exception:
        await bot.send_message(chat_id=chat_id, text=result_text)


@dp.message(F.text == "💼 Работы")
async def cmd_jobs(message: Message, state: FSMContext) -> None:
    await state.clear()
    if not message.from_user:
        return
    user = await db.ensure_user(message.from_user.id, message.from_user.username or "", message.from_user.full_name or "Игрок")
    await message.answer(await render_jobs_menu(user), reply_markup=_jobs_list_kb(user))


@dp.callback_query(F.data == "job:menu")
async def cb_job_menu(call: CallbackQuery) -> None:
    await call.answer()
    if not call.from_user or not call.message:
        return
    user = await db.ensure_user(call.from_user.id, call.from_user.username or "", call.from_user.full_name or "Игрок")
    await call.message.edit_text(await render_jobs_menu(user), reply_markup=_jobs_list_kb(user))


@dp.callback_query(F.data.startswith("job:card:"))
async def cb_job_card(call: CallbackQuery) -> None:
    if not call.from_user or not call.message:
        await call.answer()
        return
    job_id = call.data.split(":", 2)[2]
    if job_id not in JOBS:
        await call.answer("Работа не найдена", show_alert=True)
        return
    await call.answer()
    user = await db.ensure_user(call.from_user.id, call.from_user.username or "", call.from_user.full_name or "Игрок")
    await call.message.edit_text(await render_job_card(user, job_id), reply_markup=_job_card_kb(job_id))


@dp.callback_query(F.data.startswith("job:start:"))
async def cb_job_start(call: CallbackQuery, bot: Bot) -> None:
    if not call.from_user or not call.message:
        await call.answer()
        return
    job_id = call.data.split(":", 2)[2]
    ok, status_or_text, duration, instant_res = await db.start_job_process(call.from_user.id, job_id)
    if not ok:
        await call.answer(status_or_text[:190], show_alert=True)
        return

    await call.answer("Смена запущена!")
    if duration <= 0.0 and instant_res:
        await call.message.answer(instant_res)
        return

    asyncio.create_task(_run_live_shift(bot, call.message.chat.id, call.from_user.id, job_id, duration))


# ==================== 6. КРАФТ ====================


def _craft_grid_kb() -> InlineKeyboardMarkup:
    job_ids = list(CRAFTABLE_JOBS.keys())
    rows: List[List[InlineKeyboardButton]] = []
    idx = 0
    for row_len in CRAFT_GRID_PATTERN:
        row_btns: List[InlineKeyboardButton] = []
        for _ in range(row_len):
            if idx < len(job_ids):
                jid = job_ids[idx]
                row_btns.append(InlineKeyboardButton(text=f"{JOB_EMOJI.get(jid, '🔨')} {CRAFTABLE_JOBS[jid]}", callback_data=f"craft:job:{jid}"))
                idx += 1
        if row_btns:
            rows.append(row_btns)
    rows.append([InlineKeyboardButton(text="💰 Продать скупщику", callback_data="craft:sell_menu")])
    rows.append([InlineKeyboardButton(text="🔑 Сдать в аренду", callback_data="craft:rent_menu")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


async def render_craft_home(user: Dict[str, Any]) -> str:
    nothing_pct = CRAFT_PASS_NOTHING_CHANCE_PCT if user.get("has_pass") else CRAFT_NOTHING_CHANCE_PCT
    inv = user.get("inventory") or {}
    res_summary = ", ".join(
        f"{RESOURCES[rid]['name']}: <b>{int(inv.get(rid, 0))}</b>"
        for rid in RESOURCES
        if int(inv.get(rid, 0)) > 0
    ) or "нет ресурсов"

    return (
        "🔨 <b>Крафтовый цех (9 профессий)</b>\n"
        f"🎟 Пропуск: {'<b>активен</b> (неудача ' + str(CRAFT_PASS_NOTHING_CHANCE_PCT) + '%)' if user.get('has_pass') else '<b>нет</b> (неудача ' + str(CRAFT_NOTHING_CHANCE_PCT) + '%)'}\n"
        f"✨ Шанс Мифика: <b>{MYTHIC_DROP_CHANCE_PCT}%</b> · Легендарного: <b>1.0%</b> · Ничего: <b>{nothing_pct:g}%</b>\n"
        f"📦 Ваши ресурсы: {res_summary}\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "Выберите профессию для просмотра рецепта и крафта:"
    )


@dp.message(F.text == "🔨 Крафт")
async def cmd_craft(message: Message, state: FSMContext) -> None:
    await state.clear()
    if not message.from_user:
        return
    user = await db.ensure_user(message.from_user.id, message.from_user.username or "", message.from_user.full_name or "Игрок")
    await message.answer(await render_craft_home(user), reply_markup=_craft_grid_kb())


@dp.callback_query(F.data == "craft:open")
async def cb_craft_open(call: CallbackQuery) -> None:
    await call.answer()
    if not call.from_user or not call.message:
        return
    user = await db.ensure_user(call.from_user.id, call.from_user.username or "", call.from_user.full_name or "Игрок")
    await call.message.edit_text(await render_craft_home(user), reply_markup=_craft_grid_kb())


@dp.callback_query(F.data.startswith("craft:job:"))
async def cb_craft_job_view(call: CallbackQuery) -> None:
    if not call.from_user or not call.message:
        await call.answer()
        return
    job_id = call.data.split(":", 2)[2]
    recipe = JOB_CRAFT_RECIPES.get(job_id)
    j_name = CRAFTABLE_JOBS.get(job_id)
    if not recipe or not j_name:
        await call.answer("Рецепт не найден", show_alert=True)
        return

    await call.answer()
    user = await db.ensure_user(call.from_user.id, call.from_user.username or "", call.from_user.full_name or "Игрок")
    inv = user.get("inventory") or {}
    req_lines = []
    can_craft = True
    for rid, need_q in recipe.items():
        have_q = int(inv.get(rid, 0))
        if have_q < need_q:
            can_craft = False
        mark = "✅" if have_q >= need_q else "❌"
        r_name = RESOURCES.get(rid, {}).get("name", rid)
        req_lines.append(f"{mark} {r_name}: <b>{have_q}/{need_q}</b>")

    nothing_pct = CRAFT_PASS_NOTHING_CHANCE_PCT if user.get("has_pass") else CRAFT_NOTHING_CHANCE_PCT
    rar_lines = [
        f"• <b>{r}</b> ({JOB_CRAFT_NAMES[job_id][r]}): {RARITY_EFFECTS[r]['desc']}"
        for r in RARITIES_ORDER
    ]
    text = (
        f"🔨 <b>Крафт — {JOB_EMOJI.get(job_id, '')} {j_name}</b>\n"
        f"Шанс ничего: <b>{nothing_pct:g}%</b> · Мифик: <b>{MYTHIC_DROP_CHANCE_PCT}%</b> · Легендарный: <b>1%</b>\n\n"
        "<b>Требуемые ресурсы:</b>\n" + "\n".join(req_lines)
        + "\n\n<b>Возможные результаты:</b>\n" + "\n".join(rar_lines)
    )
    rows: List[List[InlineKeyboardButton]] = []
    if can_craft:
        rows.append([InlineKeyboardButton(text="🔨 Создать предмет", callback_data=f"craft:do:{job_id}")])
    rows.append([InlineKeyboardButton(text="⬅️ К списку профессий", callback_data="craft:open")])
    await call.message.edit_text(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


@dp.callback_query(F.data.startswith("craft:do:"))
async def cb_craft_do(call: CallbackQuery) -> None:
    if not call.from_user or not call.message:
        await call.answer()
        return
    job_id = call.data.split(":", 2)[2]
    recipe = JOB_CRAFT_RECIPES.get(job_id)
    if not recipe:
        await call.answer("Рецепт не найден", show_alert=True)
        return

    user = await db.ensure_user(call.from_user.id, call.from_user.username or "", call.from_user.full_name or "Игрок")
    inv = dict(user.get("inventory") or {})
    for rid, need_q in recipe.items():
        if int(inv.get(rid, 0)) < int(need_q):
            await call.answer("Недостаточно ресурсов!", show_alert=True)
            return

    for rid, need_q in recipe.items():
        ok_t, err_t = await db.take_item(call.from_user.id, rid, int(need_q))
        if not ok_t:
            await call.answer(err_t, show_alert=True)
            return

    await call.answer("Готово!")
    fresh_user = await db.get_user(call.from_user.id) or user
    rarity = roll_craft_rarity(has_pass=bool(fresh_user.get("has_pass")))
    await db.record_quest_progress(call.from_user.id, "crafts", amount=1)

    if rarity is None:
        res_msg = f"💨 <b>Неудачный крафт ({CRAFTABLE_JOBS[job_id]})</b> — ресурсы сгорели, предмет не получен."
    else:
        item_id = make_job_craft_id(job_id, rarity)
        item_title = JOB_CRAFT_NAMES[job_id][rarity]
        await db.give_item(call.from_user.id, item_id, 1)
        eff = RARITY_EFFECTS[rarity]
        res_msg = (
            f"🎉 <b>Успешный крафт!</b>\n"
            f"🔨 Предмет: <b>{item_title}</b> [<b>{rarity}</b>]\n"
            f"✨ Эффект: {eff['desc']}"
        )

    updated_user = await db.get_user(call.from_user.id) or fresh_user
    await call.message.edit_text(f"{res_msg}\n\n" + await render_craft_home(updated_user), reply_markup=_craft_grid_kb())


@dp.callback_query(F.data == "craft:sell_menu")
async def cb_craft_sell_menu(call: CallbackQuery) -> None:
    if not call.from_user or not call.message:
        await call.answer()
        return
    user = await db.ensure_user(call.from_user.id, call.from_user.username or "", call.from_user.full_name or "Игрок")
    items = db.get_inventory_summary(user)
    if not items:
        await call.answer("Инвентарь пуст", show_alert=True)
        return

    await call.answer()
    rows: List[List[InlineKeyboardButton]] = []
    for it in items:
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"💰 {it['name']} x{it['qty']} ({it['sell_rub']:,.0f} ₽)",
                    callback_data=f"craft:sell_one:{it['id']}",
                )
            ]
        )
    rows.append([InlineKeyboardButton(text="⬅️ Назад в крафт", callback_data="craft:open")])
    await call.message.edit_text("💰 <b>Скупщик предметов</b>\nВыберите предмет для продажи (по 1 шт.):", reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


@dp.callback_query(F.data.startswith("craft:sell_one:"))
async def cb_craft_sell_one(call: CallbackQuery) -> None:
    if not call.from_user or not call.message:
        await call.answer()
        return
    item_id = call.data.split(":", 2)[2]
    cat = get_all_items_catalog().get(item_id)
    if not cat:
        await call.answer("Предмет не найден", show_alert=True)
        return
    ok_t, err_t = await db.take_item(call.from_user.id, item_id, 1)
    if not ok_t:
        await call.answer(err_t, show_alert=True)
        return
    price = round(float(cat.get("sell_rub") or 0.0), 2)
    await db.adjust_balance(call.from_user.id, rub_delta=price, track_earned_rub=True)
    await call.answer(f"Продано за +{price:,.0f} ₽!", show_alert=False)
    await cb_craft_sell_menu(call)


@dp.callback_query(F.data == "craft:rent_menu")
async def cb_craft_rent_menu(call: CallbackQuery, state: FSMContext) -> None:
    if not call.from_user or not call.message:
        await call.answer()
        return
    user = await db.ensure_user(call.from_user.id, call.from_user.username or "", call.from_user.full_name or "Игрок")
    cat = get_all_items_catalog()
    crafts = [(iid, int(q)) for iid, q in (user.get("inventory") or {}).items() if int(q) > 0 and cat.get(iid, {}).get("kind") == "craft"]
    if not crafts:
        await call.answer("У вас нет крафт-предметов для сдачи в аренду", show_alert=True)
        return

    await call.answer()
    rows: List[List[InlineKeyboardButton]] = []
    for iid, q in crafts:
        rows.append([InlineKeyboardButton(text=f"🔑 Сдать {cat[iid]['name']} (x{q})", callback_data=f"craft:rent_pick:{iid}")])
    rows.append([InlineKeyboardButton(text="⬅️ Назад в крафт", callback_data="craft:open")])
    await call.message.edit_text("🔑 <b>Сдача крафт-предмета в аренду</b>\nВыберите предмет:", reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


@dp.callback_query(F.data.startswith("craft:rent_pick:"))
async def cb_craft_rent_pick(call: CallbackQuery, state: FSMContext) -> None:
    await call.answer()
    if not call.from_user or not call.message:
        return
    item_id = call.data.split(":", 2)[2]
    await state.update_data(rent_item_id=item_id)
    await state.set_state(UserFlows.rent_create_params)
    await call.message.answer(
        f"🔑 Укажите <b>цену за час (₽)</b> и <b>срок ({RENTAL_MIN_HOURS}–{RENTAL_MAX_HOURS} ч.)</b> через пробел.\n"
        "Пример: <code>2500 12</code> (или <code>0</code> для отмены):"
    )


@dp.message(UserFlows.rent_create_params)
async def flow_rent_create(message: Message, state: FSMContext) -> None:
    if not message.from_user:
        return
    raw = (message.text or "").strip().replace(",", ".")
    if raw == "0":
        await state.clear()
        await message.answer("Отменено.", reply_markup=main_reply_keyboard())
        return
    parts = raw.split()
    if len(parts) < 2:
        await message.answer("❌ Введите два числа через пробел: <code>цена_за_час часы</code> (например, <code>2000 6</code>):")
        return
    try:
        pph = float(parts[0])
        hours = int(float(parts[1]))
    except Exception:
        await message.answer("❌ Некорректный формат чисел. Попробуйте снова:")
        return

    data = await state.get_data()
    item_id = str(data.get("rent_item_id") or "")
    await state.clear()
    ok, msg = await db.create_rental(message.from_user.id, item_id=item_id, price_per_hour_rub=pph, duration_hours=hours)
    await message.answer(msg, reply_markup=main_reply_keyboard())


# ==================== 7. МАРКЕТ И АРЕНДА ====================


def _market_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="🛒 Купить лот", callback_data="mkt:buy_menu"),
                InlineKeyboardButton(text="➕ Выставить", callback_data="mkt:list_menu"),
            ],
            [
                InlineKeyboardButton(text="🗑 Мои лоты", callback_data="mkt:my_lots"),
                InlineKeyboardButton(text="🔑 Аренда", callback_data="mkt:rentals"),
            ],
        ]
    )


async def render_market_overview(user: Dict[str, Any]) -> str:
    lots, my_cnt = await db.get_market_overview_data(int(user["user_id"]))
    lines = [
        "🛍 <b>Торговый Маркет</b>",
        f"Комиссия: <b>{MARKET_FEE_RATE * 100:g}%</b> в казну Маркета · Ваши лоты: <b>{my_cnt}/{MARKET_MAX_LOTS}</b>",
        "━━━━━━━━━━━━━━━━━━━━",
    ]
    if not lots:
        lines.append("Активных лотов пока нет.")
    else:
        for l in lots:
            lines.append(
                f"• <b>#{l['listing_id']}</b> {html.escape(str(l['item_name']))} (x{l['qty']}) — <b>{float(l['price_rub']):,.0f} ₽</b>"
            )
    return "\n".join(lines)


@dp.message(F.text == "🛍 Маркет")
async def cmd_market(message: Message, state: FSMContext) -> None:
    await state.clear()
    if not message.from_user:
        return
    user = await db.ensure_user(message.from_user.id, message.from_user.username or "", message.from_user.full_name or "Игрок")
    await message.answer(await render_market_overview(user), reply_markup=_market_kb())


@dp.callback_query(F.data == "mkt:home")
async def cb_mkt_home(call: CallbackQuery) -> None:
    await call.answer()
    if not call.from_user or not call.message:
        return
    user = await db.ensure_user(call.from_user.id, call.from_user.username or "", call.from_user.full_name or "Игрок")
    await call.message.edit_text(await render_market_overview(user), reply_markup=_market_kb())


@dp.callback_query(F.data == "mkt:buy_menu")
async def cb_mkt_buy_menu(call: CallbackQuery) -> None:
    if not call.from_user or not call.message:
        await call.answer()
        return
    lots = await db.get_market_lots(limit=12)
    if not lots:
        await call.answer("Нет доступных лотов", show_alert=True)
        return
    await call.answer()
    rows = [
        [InlineKeyboardButton(text=f"Купить #{l['listing_id']} · {l['item_name']} ({float(l['price_rub']):,.0f} ₽)", callback_data=f"mkt:buy:{l['listing_id']}")]
        for l in lots
    ]
    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="mkt:home")])
    await call.message.edit_text("🛒 <b>Выберите лот для покупки:</b>", reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


@dp.callback_query(F.data.startswith("mkt:buy:"))
async def cb_mkt_buy_do(call: CallbackQuery) -> None:
    if not call.from_user or not call.message:
        await call.answer()
        return
    lot_id = int(call.data.split(":", 2)[2])
    ok, msg = await db.buy_market_listing(call.from_user.id, lot_id)
    await call.answer("Куплено!" if ok else "Ошибка", show_alert=not ok)
    user = await db.get_user(call.from_user.id)
    if user:
        await call.message.edit_text(f"{msg}\n\n" + await render_market_overview(user), reply_markup=_market_kb())
    else:
        await call.message.answer(msg)


@dp.callback_query(F.data == "mkt:my_lots")
async def cb_mkt_my_lots(call: CallbackQuery) -> None:
    if not call.from_user or not call.message:
        await call.answer()
        return
    lots = await db.get_user_market_lots(call.from_user.id)
    if not lots:
        await call.answer("У вас нет активных лотов", show_alert=True)
        return
    await call.answer()
    rows = [
        [InlineKeyboardButton(text=f"🗑 Снять #{l['listing_id']} · {l['item_name']}", callback_data=f"mkt:cancel:{l['listing_id']}")]
        for l in lots
    ]
    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="mkt:home")])
    await call.message.edit_text("🗑 <b>Ваши лоты на маркете:</b>", reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


@dp.callback_query(F.data.startswith("mkt:cancel:"))
async def cb_mkt_cancel_do(call: CallbackQuery) -> None:
    if not call.from_user or not call.message:
        await call.answer()
        return
    lot_id = int(call.data.split(":", 2)[2])
    ok, msg = await db.cancel_market_listing(call.from_user.id, lot_id)
    await call.answer("Снято!" if ok else "Ошибка", show_alert=not ok)
    user = await db.get_user(call.from_user.id)
    if user:
        await call.message.edit_text(f"{msg}\n\n" + await render_market_overview(user), reply_markup=_market_kb())
    else:
        await call.message.answer(msg)


@dp.callback_query(F.data == "mkt:list_menu")
async def cb_mkt_list_menu(call: CallbackQuery) -> None:
    if not call.from_user or not call.message:
        await call.answer()
        return
    user = await db.ensure_user(call.from_user.id, call.from_user.username or "", call.from_user.full_name or "Игрок")
    rows: List[List[InlineKeyboardButton]] = []

    for it in db.get_inventory_summary(user):
        rows.append([InlineKeyboardButton(text=f"📦 {it['name']} (x{it['qty']})", callback_data=f"mkt:pick:inv:{it['id']}")])

    seen_cars: List[str] = []
    for cid in (user.get("cars") or []):
        if cid not in seen_cars and cid in CARS:
            seen_cars.append(cid)
            rows.append([InlineKeyboardButton(text=f"🚗 {CARS[cid]['name']}", callback_data=f"mkt:pick:car:{cid}")])

    for hid, q in (user.get("houses") or {}).items():
        if int(q) > 0 and hid in HOUSES:
            rows.append([InlineKeyboardButton(text=f"🏠 {HOUSES[hid]['class_name']} (x{q})", callback_data=f"mkt:pick:house:{hid}")])

    if not rows:
        await call.answer("Нет предметов, машин или домов для выставления", show_alert=True)
        return

    await call.answer()
    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="mkt:home")])
    await call.message.edit_text("➕ <b>Выберите что выставить на маркет:</b>", reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


@dp.callback_query(F.data.startswith("mkt:quick:"))
async def cb_mkt_quick(call: CallbackQuery, state: FSMContext) -> None:
    _, _, cat_kind, item_id = call.data.split(":", 3)
    await _prompt_market_params(call, state, cat_kind, item_id)


@dp.callback_query(F.data.startswith("mkt:pick:"))
async def cb_mkt_pick(call: CallbackQuery, state: FSMContext) -> None:
    _, _, cat_kind, item_id = call.data.split(":", 3)
    await _prompt_market_params(call, state, cat_kind, item_id)


async def _prompt_market_params(call: CallbackQuery, state: FSMContext, cat_kind: str, item_id: str) -> None:
    await call.answer()
    if not call.message:
        return
    await state.update_data(mkt_category=cat_kind, mkt_item_id=item_id)
    await state.set_state(UserFlows.market_list_params)
    if cat_kind == "car":
        hint = "Введите <b>цену (₽)</b> (например, <code>95000</code>):"
    else:
        hint = "Введите <b>количество</b> и <b>общую цену (₽)</b> через пробел (например, <code>2 4500</code>):"
    await call.message.answer(f"🛍 Выставление на маркет\n{hint}\nИли <code>0</code> для отмены.")


@dp.message(UserFlows.market_list_params)
async def flow_market_list(message: Message, state: FSMContext) -> None:
    if not message.from_user:
        return
    raw = (message.text or "").strip().replace(",", ".")
    if raw == "0":
        await state.clear()
        await message.answer("Отменено.", reply_markup=main_reply_keyboard())
        return

    data = await state.get_data()
    cat_kind = str(data.get("mkt_category") or "inv")
    item_id = str(data.get("mkt_item_id") or "")

    try:
        if cat_kind == "car":
            qty = 1
            price = float(raw)
        else:
            parts = raw.split()
            qty = int(float(parts[0]))
            price = float(parts[1])
    except Exception:
        await message.answer("❌ Неверный формат. Попробуйте снова или введите <code>0</code>:")
        return

    await state.clear()
    ok, msg = await db.add_market_listing(message.from_user.id, category=cat_kind, item_id=item_id, qty=qty, price_rub=price)
    await message.answer(msg, reply_markup=main_reply_keyboard())


@dp.callback_query(F.data == "mkt:rentals")
async def cb_mkt_rentals(call: CallbackQuery) -> None:
    await call.answer()
    if not call.from_user or not call.message:
        return
    await db.process_expired_rentals()
    pool = await db.get_pool()
    async with pool.acquire() as conn:
        open_rents = await conn.fetch("SELECT * FROM rentals WHERE status = 'open' ORDER BY rental_id DESC LIMIT 10")
        active_rents = await conn.fetch(
            "SELECT * FROM rentals WHERE status = 'active' AND (owner_id = $1 OR renter_id = $1) ORDER BY rental_id DESC LIMIT 5",
            call.from_user.id,
        )

    lines = ["🔑 <b>Аренда крафт-предметов</b>", "━━━━━━━━━━━━━━━━━━━━"]
    rows: List[List[InlineKeyboardButton]] = []
    if not open_rents:
        lines.append("Открытых предложений аренды пока нет.")
    else:
        for r in open_rents:
            total = float(r["price_per_hour_rub"]) * int(r["duration_hours"])
            lines.append(
                f"• <b>#{r['rental_id']}</b> {html.escape(str(r['item_name']))} — "
                f"<b>{float(r['price_per_hour_rub']):,.0f} ₽/ч</b> на <b>{r['duration_hours']} ч.</b> (итого <b>{total:,.0f} ₽</b>)"
            )
            rows.append([InlineKeyboardButton(text=f"🔑 Взять #{r['rental_id']} ({total:,.0f} ₽)", callback_data=f"mkt:rent_take:{r['rental_id']}")])

    if active_rents:
        lines.append("\n<b>Ваши активные аренды:</b>")
        for ar in active_rents:
            lines.append(f"• #{ar['rental_id']} {html.escape(str(ar['item_name']))} — до {_format_ts(float(ar['ends_at'] or 0.0))}")

    rows.append([InlineKeyboardButton(text="⬅️ В маркет", callback_data="mkt:home")])
    await call.message.edit_text("\n".join(lines), reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


@dp.callback_query(F.data.startswith("mkt:rent_take:"))
async def cb_mkt_rent_take(call: CallbackQuery) -> None:
    if not call.from_user or not call.message:
        await call.answer()
        return
    rental_id = int(call.data.split(":", 2)[2])
    ok, msg = await db.take_rental(call.from_user.id, rental_id)
    await call.answer(msg[:190], show_alert=not ok)
    await cb_mkt_rentals(call)


# ==================== 8. АУКЦИОН (48 ЧАСОВ, ЛИМИТНЫЕ БИЗНЕСЫ И КРАФТ-ПРЕДМЕТЫ) ====================


async def render_auctions_text() -> tuple[str, InlineKeyboardMarkup]:
    await db.settle_expired_auctions()
    pool = await db.get_pool()
    async with pool.acquire() as conn:
        lots = await conn.fetch("SELECT * FROM auctions WHERE status = 'active' ORDER BY ends_at ASC LIMIT 12")

    lines = [
        "🏛 <b>Аукцион (48 часов)</b>",
        f"Шаг перебития ставки: <b>x{AUCTION_MIN_OUTBID_MULT:g}</b> от текущей · Лот: лимитированные бизнесы и крафт-предметы",
        "━━━━━━━━━━━━━━━━━━━━",
    ]
    rows: List[List[InlineKeyboardButton]] = []
    if not lots:
        lines.append("Сейчас нет активных торгов.")
    else:
        for l in lots:
            curr = str(l["currency"] or "RUB")
            sym = "$" if curr == "USD" else "₽"
            cur_bid = float(l["current_bid"] or 0.0)
            min_p = float(l["min_price"] or 0.0)
            next_min = min_p if cur_bid <= 0 else round(cur_bid * AUCTION_MIN_OUTBID_MULT, 2)
            rem = max(0.0, float(l["ends_at"]) - time.time())
            lines.append(
                f"• <b>#{l['auction_id']}</b> {html.escape(str(l['item_name']))}\n"
                f"  Старт: <b>{min_p:,.2f} {sym}</b> · Лидер: <b>{cur_bid:,.2f} {sym}</b> · Мин. ставка: <b>{next_min:,.2f} {sym}</b>\n"
                f"  ⏳ Осталось: <b>{_format_duration_short(rem)}</b>"
            )
            rows.append([InlineKeyboardButton(text=f"🔨 Ставка #{l['auction_id']} (от {next_min:,.0f} {sym})", callback_data=f"auc:bid:{l['auction_id']}")])

    rows.append([InlineKeyboardButton(text="➕ Выставить лот", callback_data="auc:create_menu")])
    return "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows)


@dp.message(F.text == "🏛 Аукцион")
async def cmd_auctions(message: Message, state: FSMContext) -> None:
    await state.clear()
    if not message.from_user:
        return
    await db.ensure_user(message.from_user.id, message.from_user.username or "", message.from_user.full_name or "Игрок")
    text, kb = await render_auctions_text()
    await message.answer(text, reply_markup=kb)


@dp.callback_query(F.data.startswith("auc:bid:"))
async def cb_auc_bid_start(call: CallbackQuery, state: FSMContext) -> None:
    await call.answer()
    if not call.from_user or not call.message:
        return
    auc_id = int(call.data.split(":", 2)[2])
    await state.update_data(auc_bid_id=auc_id)
    await state.set_state(UserFlows.auction_bid_amount)
    await call.message.answer(f"🔨 Введите вашу ставку для лота <b>#{auc_id}</b> (или <code>0</code> для отмены):")


@dp.message(UserFlows.auction_bid_amount)
async def flow_auc_bid(message: Message, state: FSMContext, bot: Bot) -> None:
    if not message.from_user:
        return
    raw = (message.text or "").strip().replace(",", ".")
    if raw == "0":
        await state.clear()
        await message.answer("Отменено.", reply_markup=main_reply_keyboard())
        return
    try:
        amt = float(raw)
    except Exception:
        await message.answer("❌ Введите число (например, <code>25000</code>):")
        return

    data = await state.get_data()
    auc_id = int(data["auc_bid_id"])
    await state.clear()

    ok, msg, _, prev_bidder_id = await db.place_auction_bid(message.from_user.id, auc_id=auc_id, amount=amt)
    await message.answer(msg, reply_markup=main_reply_keyboard())

    if ok and prev_bidder_id and prev_bidder_id != message.from_user.id:
        try:
            await bot.send_message(
                chat_id=prev_bidder_id,
                text=f"⚠️ Вашу ставку по лоту аукциона <b>#{auc_id}</b> перебили!",
            )
        except Exception:
            pass


@dp.callback_query(F.data == "auc:create_menu")
async def cb_auc_create_menu(call: CallbackQuery) -> None:
    if not call.from_user or not call.message:
        await call.answer()
        return
    user = await db.ensure_user(call.from_user.id, call.from_user.username or "", call.from_user.full_name or "Игрок")
    rows: List[List[InlineKeyboardButton]] = []

    owned_biz = user.get("businesses") or {}
    for bid in LIMITED_BIZ_IDS:
        if int(owned_biz.get(bid, 0)) > 0:
            cfg = BUSINESSES[bid]
            rows.append([InlineKeyboardButton(text=f"🏢 {cfg['emoji']} {cfg['name']}", callback_data=f"auc:pick:biz:{bid}")])

    cat = get_all_items_catalog()
    for iid, q in (user.get("inventory") or {}).items():
        if int(q) > 0 and cat.get(iid, {}).get("kind") == "craft":
            rows.append([InlineKeyboardButton(text=f"🔨 {cat[iid]['name']} (x{q})", callback_data=f"auc:pick:craft:{iid}")])

    if not rows:
        await call.answer("У вас нет лимитированных бизнесов или крафт-предметов для аукциона", show_alert=True)
        return

    await call.answer()
    await call.message.edit_text("➕ <b>Выберите лот для аукциона (48 ч.):</b>", reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


@dp.callback_query(F.data.startswith("auc:pick:"))
async def cb_auc_pick(call: CallbackQuery, state: FSMContext) -> None:
    await call.answer()
    if not call.from_user or not call.message:
        return
    _, _, item_type, item_id = call.data.split(":", 3)
    await state.update_data(auc_item_type=item_type, auc_item_id=item_id)
    await state.set_state(UserFlows.auction_create_params)
    await call.message.answer(
        "🏛 Укажите <b>стартовую цену</b> и <b>валюту</b> (<code>RUB</code> или <code>USD</code>) через пробел.\n"
        "Примеры:\n"
        "• <code>50000 RUB</code>\n"
        "• <code>120 USD</code>\n"
        "Или <code>0</code> для отмены."
    )


@dp.message(UserFlows.auction_create_params)
async def flow_auc_create(message: Message, state: FSMContext) -> None:
    if not message.from_user:
        return
    raw = (message.text or "").strip().replace(",", ".")
    if raw == "0":
        await state.clear()
        await message.answer("Отменено.", reply_markup=main_reply_keyboard())
        return
    parts = raw.split()
    if len(parts) < 2:
        await message.answer("❌ Формат: <code>цена RUB</code> или <code>цена USD</code> (например, <code>30000 RUB</code>):")
        return
    try:
        min_p = float(parts[0])
    except Exception:
        await message.answer("❌ Некорректная цена. Попробуйте снова:")
        return
    curr = "USD" if parts[1].lower() in ("usd", "$", "дол", "доллар") else "RUB"

    data = await state.get_data()
    item_type = str(data.get("auc_item_type") or "craft")
    item_id = str(data.get("auc_item_id") or "")
    await state.clear()

    ok, msg = await db.create_auction_lot(
        seller_id=message.from_user.id,
        item_type=item_type,
        item_id=item_id,
        currency=curr,
        min_price=min_p,
    )
    await message.answer(msg, reply_markup=main_reply_keyboard())


# ==================== 9. БИЗНЕСЫ ====================


def _biz_menu_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🏪 Витрина (3 обычных)", callback_data="biz:tab:store")],
            [InlineKeyboardButton(text="👑 Лимитированные (9 шт.)", callback_data="biz:tab:limited")],
            [InlineKeyboardButton(text="📈 Мои бизнесы и казна", callback_data="biz:tab:mine")],
        ]
    )


async def render_biz_tab(user: Dict[str, Any], tab: str) -> tuple[str, InlineKeyboardMarkup]:
    owned = user.get("businesses") or {}
    lvls = user.get("biz_levels") or {}
    rows: List[List[InlineKeyboardButton]] = []

    if tab == "store":
        lines = [
            f"🏪 <b>Витрина бизнесов</b> · До <b>{MAX_REGULAR_BIZ_PER_USER} шт.</b> каждого на аккаунт",
            "━━━━━━━━━━━━━━━━━━━━",
        ]
        for bid in STOREFRONT_BIZ_IDS:
            cfg = BUSINESSES[bid]
            cnt = int(owned.get(bid, 0))
            lines.append(
                f"{cfg['emoji']} <b>{cfg['name']}</b> — <b>{float(cfg['price_rub']):,.0f} ₽</b> · "
                f"доход: <b>{float(cfg['income_per_hr']):,.0f} ₽/ч</b> (у вас: <b>{cnt}/{MAX_REGULAR_BIZ_PER_USER}</b>)\n"
                f"<i>{cfg['desc']}</i>"
            )
            if cnt < MAX_REGULAR_BIZ_PER_USER:
                rows.append([InlineKeyboardButton(text=f"Купить {cfg['name']} · {float(cfg['price_rub']):,.0f} ₽", callback_data=f"biz:buy:{bid}")])

    elif tab == "limited":
        lim_items = await db.get_limited_businesses_overview()
        lines = [
            "👑 <b>Лимитированные бизнесы (строго 1 шт. на весь сервер)</b>",
            "━━━━━━━━━━━━━━━━━━━━",
        ]
        for item in lim_items:
            bid = item["biz_id"]
            owner_txt = f"владелец: <b>{html.escape(str(item['owner_name']))}</b> ({item['level']} ур.)" if item.get("owner_id") else "<b>СВОБОДЕН</b>"
            lines.append(
                f"{item['emoji']} <b>{item['name']}</b> — <b>{float(item['price_rub']):,.0f} ₽</b> · {owner_txt}\n"
                f"   🏦 В казне: <b>{float(item['treasury_rub']):,.2f} ₽</b>"
            )
            if not item.get("owner_id"):
                rows.append([InlineKeyboardButton(text=f"Купить {item['name']} · {float(item['price_rub']):,.0f} ₽", callback_data=f"biz:buy:{bid}")])
            elif int(item.get("owner_id")) == int(user["user_id"]) and float(item.get("treasury_rub") or 0.0) > 0:
                rows.append([InlineKeyboardButton(text=f"💰 Казна {item['name']} ({float(item['treasury_rub']):,.0f} ₽)", callback_data=f"biz:claim:{bid}")])

    else:
        lines = ["📈 <b>Ваши бизнесы и казна</b>", "━━━━━━━━━━━━━━━━━━━━"]
        any_biz = False
        for bid, cnt in owned.items():
            q = int(cnt or 0)
            cfg = BUSINESSES.get(bid)
            if q <= 0 or not cfg:
                continue
            any_biz = True
            b_lvl = int(lvls.get(bid, 1))
            extra_tr = ""
            if cfg.get("limited"):
                tr_val = await db.get_biz_treasury(bid)
                extra_tr = f" · 🏦 казна: <b>{tr_val:,.2f} ₽</b>"
            lines.append(f"{cfg['emoji']} <b>{cfg['name']}</b> — <b>x{q}</b> · уровень: <b>{b_lvl}/{MAX_BIZ_UPGRADE_LEVEL}</b>{extra_tr}")
            if b_lvl < MAX_BIZ_UPGRADE_LEVEL:
                up_cost = round(float(cfg["price_rub"]) * 0.45 * b_lvl, 2)
                rows.append([InlineKeyboardButton(text=f"📈 {cfg['name']} -> {b_lvl + 1} ур. ({up_cost:,.0f} ₽)", callback_data=f"biz:up:{bid}")])
            if cfg.get("limited"):
                rows.append([InlineKeyboardButton(text=f"💰 Забрать казну {cfg['name']}", callback_data=f"biz:claim:{bid}")])
        if not any_biz:
            lines.append("У вас пока нет бизнесов. Откройте вкладку «Витрина» или «Лимитированные».")

    return "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows + _biz_menu_kb().inline_keyboard)


@dp.message(F.text == "🏢 Бизнесы")
async def cmd_businesses(message: Message, state: FSMContext) -> None:
    await state.clear()
    if not message.from_user:
        return
    user = await db.ensure_user(message.from_user.id, message.from_user.username or "", message.from_user.full_name or "Игрок")
    text, kb = await render_biz_tab(user, "store")
    await message.answer(text, reply_markup=kb)


@dp.callback_query(F.data.startswith("biz:tab:"))
async def cb_biz_tab(call: CallbackQuery) -> None:
    await call.answer()
    if not call.from_user or not call.message:
        return
    tab = call.data.split(":", 2)[2]
    user = await db.ensure_user(call.from_user.id, call.from_user.username or "", call.from_user.full_name or "Игрок")
    text, kb = await render_biz_tab(user, tab)
    await call.message.edit_text(text, reply_markup=kb)


@dp.callback_query(F.data.startswith("biz:buy:"))
async def cb_biz_buy(call: CallbackQuery) -> None:
    if not call.from_user or not call.message:
        await call.answer()
        return
    biz_id = call.data.split(":", 2)[2]
    ok, msg = await db.buy_business(call.from_user.id, biz_id)
    await call.answer("Куплено!" if ok else "Ошибка", show_alert=not ok)
    tab = "limited" if BUSINESSES.get(biz_id, {}).get("limited") else "store"
    user = await db.get_user(call.from_user.id)
    if user:
        text, kb = await render_biz_tab(user, tab)
        await call.message.edit_text(f"{msg}\n\n" + text, reply_markup=kb)
    else:
        await call.message.answer(msg)


@dp.callback_query(F.data.startswith("biz:up:"))
async def cb_biz_up(call: CallbackQuery) -> None:
    if not call.from_user or not call.message:
        await call.answer()
        return
    biz_id = call.data.split(":", 2)[2]
    ok, msg = await db.upgrade_business(call.from_user.id, biz_id)
    await call.answer("Прокачано!" if ok else "Ошибка", show_alert=not ok)
    user = await db.get_user(call.from_user.id)
    if user:
        text, kb = await render_biz_tab(user, "mine")
        await call.message.edit_text(f"{msg}\n\n" + text, reply_markup=kb)
    else:
        await call.message.answer(msg)


@dp.callback_query(F.data.startswith("biz:claim:"))
async def cb_biz_claim(call: CallbackQuery) -> None:
    if not call.from_user or not call.message:
        await call.answer()
        return
    biz_id = call.data.split(":", 2)[2]
    ok, msg = await db.claim_biz_treasury(call.from_user.id, biz_id)
    await call.answer("Казна получена!" if ok else "Ошибка", show_alert=not ok)
    user = await db.get_user(call.from_user.id)
    if user:
        text, kb = await render_biz_tab(user, "limited")
        await call.message.edit_text(f"{msg}\n\n" + text, reply_markup=kb)
    else:
        await call.message.answer(msg)


# ==================== 10. КАЗИНО (БЛЭКДЖЕК И КОСТИ) ====================


def _casino_menu_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="🃏 Блэкджек", callback_data="cas:bj_start_menu"),
                InlineKeyboardButton(text="🎲 Комнаты костей", callback_data="cas:dice_menu"),
            ],
            [InlineKeyboardButton(text="➕ Создать комнату костей", callback_data="cas:dice_create")],
        ]
    )


async def render_casino_home(user: Dict[str, Any]) -> str:
    rooms = await db.get_open_dice_rooms(limit=8)
    lines = [
        "🎰 <b>Казино: Блэкджек и Кости</b>",
        f"Ваш баланс: <b>{float(user['rub']):,.2f} ₽</b>",
        "━━━━━━━━━━━━━━━━━━━━",
        "<b>Открытые комнаты костей:</b>",
    ]
    if not rooms:
        lines.append("• Открытых комнат пока нет — создайте свою!")
    else:
        for r in rooms:
            plist = json.loads(r.get("players_json") or "[]")
            lines.append(f"• Комната <b>#{r['room_id']}</b> — ставка <b>{float(r['bet_rub']):,.0f} ₽</b> ({len(plist)}/{r['max_seats']})")
    return "\n".join(lines)


@dp.message(F.text == "🎰 Казино")
async def cmd_casino(message: Message, state: FSMContext) -> None:
    await state.clear()
    if not message.from_user:
        return
    user = await db.ensure_user(message.from_user.id, message.from_user.username or "", message.from_user.full_name or "Игрок")
    await message.answer(await render_casino_home(user), reply_markup=_casino_menu_kb())


@dp.callback_query(F.data == "cas:bj_start_menu")
async def cb_bj_start_menu(call: CallbackQuery, state: FSMContext) -> None:
    await call.answer()
    if not call.from_user or not call.message:
        return
    await state.set_state(UserFlows.bj_bet_amount)
    await call.message.answer("🃏 Введите сумму ставки для игры в <b>Блэкджек</b> (минимум <code>100</code> ₽, или <code>0</code> для отмены):")


@dp.message(UserFlows.bj_bet_amount)
async def flow_bj_bet(message: Message, state: FSMContext) -> None:
    if not message.from_user:
        return
    raw = (message.text or "").strip().replace(",", ".")
    if raw == "0":
        await state.clear()
        await message.answer("Отменено.", reply_markup=main_reply_keyboard())
        return
    try:
        bet = float(raw)
    except Exception:
        await message.answer("❌ Введите корректную сумму (например, <code>1000</code>):")
        return

    await state.clear()
    ok, text, meta = await db.start_blackjack_game(message.from_user.id, bet)
    if not ok:
        await message.answer(text, reply_markup=main_reply_keyboard())
        return

    if meta and meta.get("finished"):
        await message.answer(text, reply_markup=main_reply_keyboard())
        return

    kb = _bj_actions_kb(can_double=bool((meta or {}).get("can_double", True)))
    await message.answer(text, reply_markup=kb)


def _bj_actions_kb(can_double: bool = True) -> InlineKeyboardMarkup:
    row1 = [
        InlineKeyboardButton(text="🃏 Ещё (Hit)", callback_data="bj:hit"),
        InlineKeyboardButton(text="✋ Стоп (Stand)", callback_data="bj:stand"),
    ]
    rows = [row1]
    if can_double:
        rows.append([InlineKeyboardButton(text="⚡️ Удвоить (Double)", callback_data="bj:double")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


@dp.callback_query(F.data.startswith("bj:"))
async def cb_bj_action(call: CallbackQuery) -> None:
    if not call.from_user or not call.message:
        await call.answer()
        return
    action = call.data.split(":", 1)[1]
    if action == "hit":
        ok, text, meta = await db.hit_blackjack_game(call.from_user.id)
    elif action == "stand":
        ok, text, meta = await db.stand_blackjack_game(call.from_user.id)
    elif action == "double":
        ok, text, meta = await db.double_blackjack_game(call.from_user.id)
    else:
        await call.answer()
        return

    if not ok:
        await call.answer(text[:190], show_alert=True)
        return

    await call.answer()
    if meta and meta.get("finished"):
        await call.message.edit_text(text)
    else:
        await call.message.edit_text(text, reply_markup=_bj_actions_kb(can_double=bool((meta or {}).get("can_double", False))))


@dp.callback_query(F.data == "cas:dice_menu")
async def cb_dice_menu(call: CallbackQuery) -> None:
    if not call.from_user or not call.message:
        await call.answer()
        return
    rooms = await db.get_open_dice_rooms(limit=10)
    if not rooms:
        await call.answer("Открытых комнат пока нет", show_alert=True)
        return
    await call.answer()
    rows: List[List[InlineKeyboardButton]] = []
    for r in rooms:
        plist = json.loads(r.get("players_json") or "[]")
        rid = int(r["room_id"])
        rows.append(
            [
                InlineKeyboardButton(text=f"🎲 Войти #{rid} ({float(r['bet_rub']):,.0f} ₽)", callback_data=f"dice:join:{rid}"),
                InlineKeyboardButton(text=f"▶️ Старт #{rid} ({len(plist)}/{r['max_seats']})", callback_data=f"dice:start:{rid}"),
            ]
        )
    await call.message.edit_text("🎲 <b>Открытые комнаты костей:</b>", reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


@dp.callback_query(F.data == "cas:dice_create")
async def cb_dice_create(call: CallbackQuery, state: FSMContext) -> None:
    await call.answer()
    if not call.from_user or not call.message:
        return
    await state.set_state(UserFlows.dice_create_params)
    await call.message.answer(
        "🎲 Введите <b>ставку (₽)</b> и <b>число мест (2–5)</b> через пробел.\n"
        "Пример: <code>2000 3</code> (или <code>0</code> для отмены):"
    )


@dp.message(UserFlows.dice_create_params)
async def flow_dice_create(message: Message, state: FSMContext) -> None:
    if not message.from_user:
        return
    raw = (message.text or "").strip().replace(",", ".")
    if raw == "0":
        await state.clear()
        await message.answer("Отменено.", reply_markup=main_reply_keyboard())
        return
    parts = raw.split()
    if len(parts) < 2:
        await message.answer("❌ Формат: <code>ставка мест</code> (например, <code>1500 2</code>):")
        return
    try:
        bet = float(parts[0])
        seats = int(float(parts[1]))
    except Exception:
        await message.answer("❌ Некорректные значения. Попробуйте снова:")
        return

    await state.clear()
    ok, msg, room_id = await db.create_dice_room(message.from_user.id, bet_rub=bet, max_seats=seats)
    if not ok or not room_id:
        await message.answer(msg, reply_markup=main_reply_keyboard())
        return

    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="🎲 Войти в комнату", callback_data=f"dice:join:{room_id}"),
                InlineKeyboardButton(text="▶️ Начать сейчас", callback_data=f"dice:start:{room_id}"),
            ]
        ]
    )
    await message.answer(msg, reply_markup=kb)


async def _notify_dice_players(bot: Bot, player_ids: List[int], summary_text: str) -> None:
    for pid in player_ids:
        try:
            await bot.send_message(chat_id=pid, text=summary_text)
        except Exception:
            pass


@dp.callback_query(F.data.startswith("dice:join:"))
async def cb_dice_join(call: CallbackQuery, bot: Bot) -> None:
    if not call.from_user or not call.message:
        await call.answer()
        return
    room_id = int(call.data.split(":", 2)[2])
    ok, msg, settled = await db.join_dice_room(call.from_user.id, room_id)
    if not ok:
        await call.answer(msg[:190], show_alert=True)
        return
    await call.answer("Успешно!")
    if settled:
        summary, pids = settled
        asyncio.create_task(_notify_dice_players(bot, pids, summary))
    else:
        await call.message.answer(msg)


@dp.callback_query(F.data.startswith("dice:start:"))
async def cb_dice_start(call: CallbackQuery, bot: Bot) -> None:
    if not call.from_user or not call.message:
        await call.answer()
        return
    room_id = int(call.data.split(":", 2)[2])
    ok, summary, pids = await db.finish_dice_room(room_id, requester_id=call.from_user.id)
    if not ok:
        await call.answer(summary[:190], show_alert=True)
        return
    await call.answer("Раунд завершён!")
    asyncio.create_task(_notify_dice_players(bot, pids, summary))


# ==================== 11. БАНК И КАЗНА ====================


def _bank_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="📥 Вклад (-2%)", callback_data="bank:dep"),
                InlineKeyboardButton(text="📤 Снять (-3%)", callback_data="bank:wd"),
            ],
            [
                InlineKeyboardButton(text="💱 RUB -> USD", callback_data="bank:ex_r2u"),
                InlineKeyboardButton(text="💱 USD -> RUB", callback_data="bank:ex_u2r"),
            ],
            [InlineKeyboardButton(text="🏛 Казна бизнесов", callback_data="bank:treasury")],
        ]
    )


async def render_bank_text(user: Dict[str, Any]) -> str:
    rate_pct = BANK_INTEREST_RATE * (1.15 if user.get("has_pass") else 1.0) * 100.0
    period_h = BANK_PERIOD_SEC // 3600
    return (
        "🏦 <b>Центральный Банк</b>\n"
        f"Наличные: <b>{float(user['rub']):,.2f} ₽</b> · <b>{float(user['usd']):,.2f} $</b>\n"
        f"Вклад: <b>{float(user['bank_rub']):,.2f} ₽</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"📈 Ставка по вкладу: <b>+{rate_pct:g}%</b> каждые <b>{period_h} ч.</b>\n"
        f"💸 Комиссии: пополнение <b>{BANK_DEPOSIT_FEE * 100:g}%</b> · снятие <b>{BANK_WITHDRAW_FEE * 100:g}%</b>\n"
        f"💱 Курс обмена: <b>1 $ = {RUB_PER_USD:g} ₽</b>"
    )


@dp.message(F.text == "🏦 Банк")
async def cmd_bank(message: Message, state: FSMContext) -> None:
    await state.clear()
    if not message.from_user:
        return
    await db.ensure_user(message.from_user.id, message.from_user.username or "", message.from_user.full_name or "Игрок")
    await db.accrue_bank_interest(message.from_user.id)
    user = await db.get_user(message.from_user.id)
    if user:
        await message.answer(await render_bank_text(user), reply_markup=_bank_kb())


@dp.callback_query(F.data == "bank:dep")
async def cb_bank_dep(call: CallbackQuery, state: FSMContext) -> None:
    await call.answer()
    if not call.from_user or not call.message:
        return
    await state.set_state(UserFlows.bank_deposit)
    await call.message.answer(f"📥 Введите сумму для пополнения вклада в ₽ (комиссия {BANK_DEPOSIT_FEE * 100:g}%, или <code>0</code> для отмены):")


@dp.message(UserFlows.bank_deposit)
async def flow_bank_dep(message: Message, state: FSMContext) -> None:
    if not message.from_user:
        return
    raw = (message.text or "").strip().replace(",", ".")
    if raw == "0":
        await state.clear()
        await message.answer("Отменено.", reply_markup=main_reply_keyboard())
        return
    try:
        amt = float(raw)
    except Exception:
        await message.answer("❌ Введите число:")
        return
    await state.clear()
    _, msg = await db.bank_deposit(message.from_user.id, amt)
    await message.answer(msg, reply_markup=main_reply_keyboard())


@dp.callback_query(F.data == "bank:wd")
async def cb_bank_wd(call: CallbackQuery, state: FSMContext) -> None:
    await call.answer()
    if not call.from_user or not call.message:
        return
    await state.set_state(UserFlows.bank_withdraw)
    await call.message.answer(f"📤 Введите сумму для снятия со вклада в ₽ (комиссия {BANK_WITHDRAW_FEE * 100:g}%, или <code>0</code> для отмены):")


@dp.message(UserFlows.bank_withdraw)
async def flow_bank_wd(message: Message, state: FSMContext) -> None:
    if not message.from_user:
        return
    raw = (message.text or "").strip().replace(",", ".")
    if raw == "0":
        await state.clear()
        await message.answer("Отменено.", reply_markup=main_reply_keyboard())
        return
    try:
        amt = float(raw)
    except Exception:
        await message.answer("❌ Введите число:")
        return
    await state.clear()
    _, msg = await db.bank_withdraw(message.from_user.id, amt)
    await message.answer(msg, reply_markup=main_reply_keyboard())


@dp.callback_query(F.data == "bank:ex_r2u")
async def cb_bank_ex_r2u(call: CallbackQuery, state: FSMContext) -> None:
    await call.answer()
    if not call.from_user or not call.message:
        return
    await state.set_state(UserFlows.bank_ex_rub_to_usd)
    await call.message.answer(f"💱 Курс: <b>1 $ = {RUB_PER_USD:g} ₽</b>. Введите сумму в <b>₽</b> для обмена на $ (или <code>0</code> для отмены):")


@dp.message(UserFlows.bank_ex_rub_to_usd)
async def flow_bank_ex_r2u(message: Message, state: FSMContext) -> None:
    if not message.from_user:
        return
    raw = (message.text or "").strip().replace(",", ".")
    if raw == "0":
        await state.clear()
        await message.answer("Отменено.", reply_markup=main_reply_keyboard())
        return
    try:
        rub_amt = float(raw)
    except Exception:
        await message.answer("❌ Введите число:")
        return
    await state.clear()
    if rub_amt < RUB_PER_USD:
        await message.answer(f"❌ Минимальная сумма обмена: <b>{RUB_PER_USD:g} ₽</b>.", reply_markup=main_reply_keyboard())
        return
    usd_out = round(rub_amt / RUB_PER_USD, 2)
    rub_spent = round(usd_out * RUB_PER_USD, 2)
    ok_b, err_b = await db.adjust_balance(message.from_user.id, rub_delta=-rub_spent, usd_delta=usd_out)
    if not ok_b:
        await message.answer(err_b, reply_markup=main_reply_keyboard())
        return
    await message.answer(f"💱 Обменяно <b>{rub_spent:,.2f} ₽</b> -> <b>+{usd_out:,.2f} $</b>", reply_markup=main_reply_keyboard())


@dp.callback_query(F.data == "bank:ex_u2r")
async def cb_bank_ex_u2r(call: CallbackQuery, state: FSMContext) -> None:
    await call.answer()
    if not call.from_user or not call.message:
        return
    await state.set_state(UserFlows.bank_ex_usd_to_rub)
    await call.message.answer(f"💱 Курс: <b>1 $ = {RUB_PER_USD:g} ₽</b>. Введите сумму в <b>$</b> для обмена на ₽ (или <code>0</code> для отмены):")


@dp.message(UserFlows.bank_ex_usd_to_rub)
async def flow_bank_ex_u2r(message: Message, state: FSMContext) -> None:
    if not message.from_user:
        return
    raw = (message.text or "").strip().replace(",", ".")
    if raw == "0":
        await state.clear()
        await message.answer("Отменено.", reply_markup=main_reply_keyboard())
        return
    try:
        usd_amt = round(float(raw), 2)
    except Exception:
        await message.answer("❌ Введите число:")
        return
    await state.clear()
    if usd_amt <= 0:
        await message.answer("❌ Сумма должна быть больше 0.", reply_markup=main_reply_keyboard())
        return
    rub_out = round(usd_amt * RUB_PER_USD, 2)
    ok_b, err_b = await db.adjust_balance(message.from_user.id, rub_delta=rub_out, usd_delta=-usd_amt, track_earned_rub=True)
    if not ok_b:
        await message.answer(err_b, reply_markup=main_reply_keyboard())
        return
    await message.answer(f"💱 Обменяно <b>{usd_amt:,.2f} $</b> -> <b>+{rub_out:,.2f} ₽</b>", reply_markup=main_reply_keyboard())


@dp.callback_query(F.data == "bank:treasury")
async def cb_bank_treasury(call: CallbackQuery) -> None:
    await call.answer()
    if not call.from_user or not call.message:
        return
    items = await db.get_limited_businesses_overview()
    lines = ["🏛 <b>Казна лимитированных бизнесов</b>", "━━━━━━━━━━━━━━━━━━━━"]
    for it in items:
        lines.append(f"• {it['emoji']} <b>{it['name']}</b>: <b>{float(it['treasury_rub']):,.2f} ₽</b>")
    await call.message.edit_text("\n".join(lines), reply_markup=_bank_kb())


# ==================== 12. РЕЙТИНГИ, ГАЙДЫ И КВЕСТЫ ====================


def _ratings_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="🏆 Кубки", callback_data="top:cups"),
                InlineKeyboardButton(text="💎 Заработано ₽", callback_data="top:earned"),
            ],
            [
                InlineKeyboardButton(text="📈 Уровень", callback_data="top:level"),
            ],
        ]
    )


async def render_top_text(mode: str, actor_id: int) -> str:
    users = await db.get_all_users()
    if mode == "earned":
        title = "💎 <b>Топ по заработанным рублям</b>"
        ranked = sorted(users, key=lambda u: float(u.get("earned_rub") or 0.0), reverse=True)
    elif mode == "level":
        title = "📈 <b>Топ по уровню и опыту</b>"
        ranked = sorted(users, key=lambda u: (int(u.get("level") or 1), int(u.get("xp") or 0)), reverse=True)
    else:
        title = "🏆 <b>Топ по кубкам</b>"
        cups_map: Dict[int, int] = {}
        for u in users:
            cups_map[int(u["user_id"])] = await db.calculate_cups(u)
        ranked = sorted(users, key=lambda u: cups_map.get(int(u["user_id"]), 0), reverse=True)

    lines = [title, "━━━━━━━━━━━━━━━━━━━━"]
    medals = ["🥇", "🥈", "🥉"]
    actor_pos = None
    for idx, u in enumerate(ranked, start=1):
        uid = int(u["user_id"])
        if uid == int(actor_id):
            actor_pos = idx
        if idx <= 10:
            prefix = medals[idx - 1] if idx <= 3 else f"<b>{idx}.</b>"
            if mode == "earned":
                val_str = f"<b>{float(u.get('earned_rub') or 0.0):,.0f} ₽</b>"
            elif mode == "level":
                val_str = f"<b>{u.get('level', 1)} ур.</b> ({u.get('xp', 0)} XP)"
            else:
                c_val = await db.calculate_cups(u)
                val_str = f"<b>{c_val} 🏆</b>"
            lines.append(f"{prefix} {html.escape(str(u.get('full_name') or 'Игрок'))} — {val_str}")

    if actor_pos is not None:
        lines.append(f"\n📍 Ваша позиция в рейтинге: <b>#{actor_pos}</b> из {len(ranked)}")
    return "\n".join(lines)


@dp.message(F.text == "🏆 Рейтинги")
async def cmd_ratings(message: Message, state: FSMContext) -> None:
    await state.clear()
    if not message.from_user:
        return
    await db.ensure_user(message.from_user.id, message.from_user.username or "", message.from_user.full_name or "Игрок")
    await message.answer(await render_top_text("cups", message.from_user.id), reply_markup=_ratings_kb())


@dp.callback_query(F.data.startswith("top:"))
async def cb_top_switch(call: CallbackQuery) -> None:
    await call.answer()
    if not call.from_user or not call.message:
        return
    mode = call.data.split(":", 1)[1]
    await call.message.edit_text(await render_top_text(mode, call.from_user.id), reply_markup=_ratings_kb())


@dp.message(F.text == "📖 Гайды")
async def cmd_guides(message: Message, state: FSMContext) -> None:
    await state.clear()
    text = (
        "📖 <b>Гайд по экономике сервера</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "1. <b>Работы</b>: базовые тратят ⚡️ энергию, продвинутые — 💧 выносливость. Авто, дома и крафт-инструменты усиливают ЗП и сокращают КД.\n"
        f"2. <b>Кейсы и гарант</b>: каждый <b>{PITY_GUARANTEE_EVERY}-й</b> кейс авто или дома гарантирует средний/элитный класс. Дубликаты можно разобрать на ₽ или осколки.\n"
        "3. <b>Крафт</b>: собирайте ресурсы и создавайте инструменты 6 редкостей (вплоть до <b>Мифического</b>: x2 ЗП и 0 сек. КД).\n"
        "4. <b>Бизнесы и Аукцион</b>: 3 обычных бизнеса (до 3 шт. на аккаунт) и 9 лимитированных (по 1 шт. на сервер) с казной.\n"
        f"5. <b>Банк и переводы</b>: вклад начисляет <b>+{BANK_INTEREST_RATE * 100:g}%</b> каждые {BANK_PERIOD_SEC // 3600} ч., переводы игрокам идут с комиссией <b>{BANK_DEPOSIT_FEE * 100:g}%</b>."
    )
    await message.answer(text, reply_markup=main_reply_keyboard())


async def render_quests_view(user_id: int) -> tuple[str, InlineKeyboardMarkup]:
    quests = await db.get_or_refresh_quests(user_id)
    lines = ["🎯 <b>Ежедневные квесты</b>", "━━━━━━━━━━━━━━━━━━━━"]
    rows: List[List[InlineKeyboardButton]] = []
    for q in quests:
        prog = int(q["progress"])
        targ = int(q["target"])
        claimed = bool(q["claimed"])
        status = "✅ Получено" if claimed else ("🎁 Готово к получению!" if prog >= targ else f"⏳ {prog}/{targ}")
        rewards: List[str] = []
        if float(q["reward_rub"]) > 0:
            rewards.append(f"{float(q['reward_rub']):,.0f} ₽")
        if float(q["reward_usd"]) > 0:
            rewards.append(f"{float(q['reward_usd']):,.0f} $")
        if int(q["reward_shards"]) > 0:
            rewards.append(f"{q['reward_shards']} осколков")
        if int(q["reward_xp"]) > 0:
            rewards.append(f"{q['reward_xp']} XP")
        lines.append(f"• <b>{html.escape(str(q['title']))}</b> — {status}\n  <i>{html.escape(str(q['desc']))}</i> · Награда: <b>{', '.join(rewards)}</b>")
        if not claimed and prog >= targ:
            rows.append([InlineKeyboardButton(text=f"🎁 Забрать: {q['title']}", callback_data=f"quest:claim:{q['code']}")])
    rows.append([InlineKeyboardButton(text="⬅️ В профиль", callback_data="prof:refresh")])
    return "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows)


@dp.message(Command("quests"))
async def cmd_quests(message: Message, state: FSMContext) -> None:
    await state.clear()
    if not message.from_user:
        return
    await db.ensure_user(message.from_user.id, message.from_user.username or "", message.from_user.full_name or "Игрок")
    text, kb = await render_quests_view(message.from_user.id)
    await message.answer(text, reply_markup=kb)


@dp.callback_query(F.data == "prof:quests")
async def cb_prof_quests(call: CallbackQuery) -> None:
    await call.answer()
    if not call.from_user or not call.message:
        return
    await db.ensure_user(call.from_user.id, call.from_user.username or "", call.from_user.full_name or "Игрок")
    text, kb = await render_quests_view(call.from_user.id)
    await call.message.edit_text(text, reply_markup=kb)


@dp.callback_query(F.data.startswith("quest:claim:"))
async def cb_quest_claim(call: CallbackQuery) -> None:
    if not call.from_user or not call.message:
        await call.answer()
        return
    code = call.data.split(":", 2)[2]
    ok, msg = await db.claim_quest_reward(call.from_user.id, code)
    await call.answer("Награда получена!" if ok else "Ошибка", show_alert=not ok)
    text, kb = await render_quests_view(call.from_user.id)
    await call.message.edit_text(f"{msg}\n\n" + text, reply_markup=kb)


# ==================== 13. HTTP-СЕРВЕР ДЛЯ RENDER И ФОНОВЫЕ ЗАДАЧИ ====================


async def health_handler(request: web.Request) -> web.Response:
    return web.Response(text="OK", status=200)


async def start_web_server() -> web.AppRunner:
    app = web.Application()
    app.router.add_get("/", health_handler)
    app.router.add_get("/health", health_handler)

    runner = web.AppRunner(app)
    await runner.setup()

    port = int(os.environ.get("PORT", 8080))
    site = web.TCPSite(runner, host="0.0.0.0", port=port)
    await site.start()
    logger.info("HTTP-сервер запущен на порту %s", port)
    return runner


async def _settle_stuck_jobs() -> None:
    now = time.time()
    users = await db.get_all_users()
    for u in users:
        jid = str(u.get("active_job_id") or "")
        ends_at = float(u.get("active_job_ends_at") or 0.0)
        if jid and jid in JOBS and ends_at > 0 and ends_at <= now:
            await db.complete_job_process(int(u["user_id"]), jid)


async def background_worker(bot: Bot) -> None:
    last_bank_treasury_tick = 0.0
    while True:
        try:
            now = time.time()
            await _settle_stuck_jobs()
            await db.process_expired_rentals()
            await db.cleanup_stale_dice_rooms(max_age_sec=3600.0)

            notes = await db.settle_expired_auctions()
            for n in notes:
                try:
                    await bot.send_message(chat_id=int(n["user_id"]), text=str(n["text"]))
                except Exception:
                    pass

            if (now - last_bank_treasury_tick) >= 21600.0:
                last_bank_treasury_tick = now
                await db.process_daily_bank_treasury()
        except Exception as exc:
            logger.exception("Ошибка в фоновом воркере: %s", exc)
        await asyncio.sleep(30)


async def main() -> None:
    await db.init()
    runner = await start_web_server()
    bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    worker_task = asyncio.create_task(background_worker(bot))
    try:
        await dp.start_polling(bot)
    finally:
        worker_task.cancel()
        await runner.cleanup()
        await db.close()
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
