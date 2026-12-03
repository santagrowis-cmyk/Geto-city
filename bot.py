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
from aiogram.exceptions import TelegramBadRequest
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
    "stars_50": {"stars": 50, "usd": 25.0, "label": "50 ⭐️ -> 25.00 $ (база)"},
    "stars_100": {"stars": 100, "usd": 52.0, "label": "100 ⭐️ -> 52.00 $ (+4%)"},
    "stars_250": {"stars": 250, "usd": 135.0, "label": "250 ⭐️ -> 135.00 $ (+8%)"},
    "stars_500": {"stars": 500, "usd": 280.0, "label": "500 ⭐️ -> 280.00 $ (+12%)"},
    "stars_750": {"stars": 750, "usd": 435.0, "label": "750 ⭐️ -> 435.00 $ (+16%)"},
    "stars_800": {"stars": 800, "usd": 480.0, "label": "800 ⭐️ -> 480.00 $ (+20%)"},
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
    rent_create_params = State()
    market_list_params = State()
    auction_create_params = State()
    auction_bid_amount = State()
    dice_create_params = State()
    bj_custom_bet = State()


def main_reply_keyboard() -> ReplyKeyboardMarkup:
    rows = [[KeyboardButton(text=label) for label in row] for row in MAIN_MENU_LAYOUT]
    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True)


async def _safe_edit(
    call: CallbackQuery,
    text: str,
    reply_markup: Optional[InlineKeyboardMarkup] = None,
) -> None:
    if not call.message:
        return
    try:
        await call.message.edit_text(text, reply_markup=reply_markup)
    except TelegramBadRequest as exc:
        if "message is not modified" in str(exc).lower():
            if reply_markup is not None:
                try:
                    await call.message.edit_reply_markup(reply_markup=reply_markup)
                except TelegramBadRequest:
                    pass
        else:
            await call.message.answer(text, reply_markup=reply_markup)


def _xp_bar(user: Dict[str, Any], width: int = 10) -> str:
    lvl = int(user.get("level") or 1)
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
        boosters.append(
            f"⏩ Ускоритель КД: <b>{cd_charges} смен</b> (множитель x{float(user.get('cd_boost_mult') or 1.0):g})"
        )
    if user.get("has_pass"):
        boosters.append(
            "🎟 Пропуск: бонус 20 000 ₽ + 6 рес., +25% ЗП/XP, +15% ставка вклада, ниже шанс неудачи крафта"
        )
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
        f"⚡️ Энергия: <b>{user['energy']}/{user['max_energy']}</b> · 💧 Выносливость: <b>{user['stamina']}/{user['max_stamina']}</b>\n"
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
                InlineKeyboardButton(text="🎯 Квесты", callback_data="prof:quests"),
            ],
            [
                InlineKeyboardButton(text="🚗 Гараж", callback_data="prof:garage"),
                InlineKeyboardButton(text="🏠 Жильё", callback_data="prof:houses"),
                InlineKeyboardButton(text="🎒 Инвентарь", callback_data="prof:inv"),
            ],
            [
                InlineKeyboardButton(text="📦 Кейсы и осколки", callback_data="prof:cases"),
                InlineKeyboardButton(text="🔄 Обновить", callback_data="prof:refresh"),
            ],
        ]
    )


@dp.message(Command("menu"))
async def cmd_menu(message: Message, state: FSMContext) -> None:
    await state.clear()
    if not message.from_user:
        return
    await db.ensure_user(
        user_id=message.from_user.id,
        username=message.from_user.username or "",
        full_name=message.from_user.full_name or "Игрок",
    )
    await message.answer(
        "📋 <b>Главное меню</b>\nВыберите раздел на клавиатуре ниже:",
        reply_markup=main_reply_keyboard(),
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
    if message.text == "/start":
        await message.answer("📋 Меню открыто.", reply_markup=main_reply_keyboard())


@dp.callback_query(F.data == "prof:refresh")
async def cb_profile_refresh(call: CallbackQuery) -> None:
    if not call.from_user or not call.message:
        return
    await db.accrue_bank_interest(call.from_user.id)
    user = await db.ensure_user(
        call.from_user.id, call.from_user.username or "", call.from_user.full_name or "Игрок"
    )
    await _safe_edit(call, await render_profile_text(user), profile_kb())
    await call.answer("🔄 Обновлено")


@dp.callback_query(F.data == "prof:bonus")
async def cb_profile_bonus(call: CallbackQuery) -> None:
    if not call.from_user or not call.message:
        return
    await db.ensure_user(
        call.from_user.id, call.from_user.username or "", call.from_user.full_name or "Игрок"
    )
    ok, msg, _ = await db.claim_daily_bonus(call.from_user.id)
    user = await db.get_user(call.from_user.id)
    if user:
        await _safe_edit(call, f"{msg}\n\n" + await render_profile_text(user), profile_kb())
    else:
        await call.message.answer(msg)
    await call.answer("🎁 Бонус получен!" if ok else "⏳ Пока недоступно", show_alert=not ok)


@dp.callback_query(F.data == "prof:transfer")
async def cb_transfer_start(call: CallbackQuery, state: FSMContext) -> None:
    if not call.from_user or not call.message:
        return
    await call.answer()
    await state.set_state(UserFlows.transfer_target)
    await call.message.answer(
        "💸 <b>Перевод между игроками</b>\n"
        f"Комиссия банка на переводы: <b>{BANK_DEPOSIT_FEE * 100:g}%</b>.\n\n"
        "Введите <b>@username</b> или <b>ID</b> получателя (или <code>0</code> для отмены):"
    )


@dp.message(UserFlows.transfer_target)
async def flow_transfer_target(message: Message, state: FSMContext) -> None:
    raw = (message.text or "").strip()
    if raw == "0":
        await state.clear()
        await message.answer("↩️ Перевод отменён.", reply_markup=main_reply_keyboard())
        return
    target = await db.resolve_user(raw)
    if not target:
        await message.answer(
            "❌ Игрок с таким @username или ID не найден. Попробуйте снова или введите <code>0</code>:"
        )
        return
    await state.update_data(
        transfer_recipient_id=int(target["user_id"]), transfer_recipient_label=target["full_name"]
    )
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
        await message.answer("↩️ Перевод отменён.", reply_markup=main_reply_keyboard())
        return

    currency = "USD" if ("$" in raw or "usd" in raw or "дол" in raw) else "RUB"
    cleaned = "".join(ch for ch in raw if ch.isdigit() or ch == ".")
    try:
        amount = float(cleaned)
    except Exception:
        amount = 0.0

    if amount <= 0:
        await message.answer(
            "❌ Введите корректную положительную сумму (например, <code>1500</code> или <code>20 $</code>):"
        )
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
                    text=f"{c_cfg['emoji']} x1 ({cnt})",
                    callback_data=f"case:open:{cid}:1",
                ),
                InlineKeyboardButton(
                    text=f"🔥 x5 {c_cfg['name']}",
                    callback_data=f"case:open:{cid}:5",
                ),
                InlineKeyboardButton(
                    text=f"🛒 {float(c_cfg['price']):,.0f} {sym}",
                    callback_data=f"case:buy:{cid}",
                ),
            ]
        )

    shard_row: List[InlineKeyboardButton] = []
    for cid, cost in CASE_SHARD_COSTS.items():
        c_cfg = CASES[cid]
        mark = "✅" if shards >= cost else "🔒"
        shard_row.append(
            InlineKeyboardButton(
                text=f"{mark} {c_cfg['emoji']} ({cost})",
                callback_data=f"case:craft:{cid}",
            )
        )
    rows.append(shard_row)

    rows.append(
        [
            InlineKeyboardButton(text="🧩 Разобрать крафт", callback_data="case:salvage_menu"),
            InlineKeyboardButton(text="⬅️ В профиль", callback_data="prof:refresh"),
        ]
    )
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
            chances = "70% обычный / 29% средний / 1% элита (гарант на 20-й: 95% средний / 5% элита)"
        else:
            chances = "90% средний / 10% элита (без обычного класса)"
        lines.append(
            f"{c_cfg['emoji']} <b>{c_cfg['name']}</b> — в наличии: <b>{cnt} шт.</b> · цена: <b>{float(c_cfg['price']):,.0f} {sym}</b>\n"
            f"   <i>{chances}</i>"
        )
    lines.append("\n🧩 Крафт из осколков: Авто — 100, Дом — 120, Элитный — 250 осколков.")
    return "\n".join(lines)


@dp.callback_query(F.data == "prof:cases")
async def cb_cases_menu(call: CallbackQuery) -> None:
    if not call.from_user or not call.message:
        return
    await call.answer()
    user = await db.ensure_user(
        call.from_user.id, call.from_user.username or "", call.from_user.full_name or "Игрок"
    )
    await _safe_edit(call, await render_cases_text(user), _cases_menu_kb(user))


@dp.callback_query(F.data.startswith("case:buy:"))
async def cb_case_buy(call: CallbackQuery) -> None:
    if not call.from_user or not call.message:
        return
    case_id = call.data.split(":", 2)[2]
    ok, msg = await db.buy_shop_item(call.from_user.id, case_id, qty=1)
    user = await db.get_user(call.from_user.id)
    if user:
        await _safe_edit(call, f"{msg}\n\n" + await render_cases_text(user), _cases_menu_kb(user))
    else:
        await call.message.answer(msg)
    await call.answer("✅ Куплено!" if ok else "❌ Ошибка", show_alert=not ok)


@dp.callback_query(F.data.startswith("case:open:"))
async def cb_case_open(call: CallbackQuery) -> None:
    if not call.from_user or not call.message:
        return
    parts = call.data.split(":")
    case_id = parts[2]
    qty = int(parts[3]) if len(parts) > 3 else 1

    ok, msg, _ = await db.open_cases_batch(call.from_user.id, case_id=case_id, qty=qty, buy_if_missing=True)
    if ok:
        await db.record_quest_progress(call.from_user.id, "cases_opened", amount=qty)
    user = await db.get_user(call.from_user.id)
    if user:
        await _safe_edit(call, f"{msg}\n\n" + await render_cases_text(user), _cases_menu_kb(user))
    else:
        await call.message.answer(msg)
    await call.answer("📦 Открыто!" if ok else "❌ Ошибка", show_alert=not ok)


@dp.callback_query(F.data.startswith("case:craft:"))
async def cb_case_craft(call: CallbackQuery) -> None:
    if not call.from_user or not call.message:
        return
    case_id = call.data.split(":", 2)[2]
    cost = CASE_SHARD_COSTS.get(case_id, 100)
    ok, msg = await db.craft_case_from_shards(call.from_user.id, case_id=case_id, shards_cost=cost)
    user = await db.get_user(call.from_user.id)
    if user:
        await _safe_edit(call, f"{msg}\n\n" + await render_cases_text(user), _cases_menu_kb(user))
    else:
        await call.message.answer(msg)
    await call.answer("🧩 Собрано!" if ok else "❌ Недостаточно осколков", show_alert=not ok)


@dp.callback_query(F.data == "case:salvage_menu")
async def cb_case_salvage_menu(call: CallbackQuery) -> None:
    if not call.from_user or not call.message:
        return
    user = await db.ensure_user(
        call.from_user.id, call.from_user.username or "", call.from_user.full_name or "Игрок"
    )
    cat = get_all_items_catalog()
    inv = user.get("inventory") or {}
    craft_entries = [
        (iid, int(q)) for iid, q in inv.items() if int(q) > 0 and cat.get(iid, {}).get("kind") == "craft"
    ]

    if not craft_entries:
        await call.answer("🧩 Нет крафт-предметов для разбора", show_alert=True)
        return

    rows: List[List[InlineKeyboardButton]] = []
    lines = ["🧩 <b>Разбор крафт-предметов в осколки</b>", "Выберите предмет (разбирается по 1 шт.):"]
    for iid, q in craft_entries:
        meta = cat[iid]
        rar = str(meta.get("rarity") or "Обычный")
        shards_give = CRAFT_SALVAGE_SHARDS.get(rar, 5)
        lines.append(f"• <b>{meta['name']}</b> [{rar}] — x{q} -> <b>+{shards_give} осколков</b>")
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"🧩 {meta['name']} (+{shards_give})", callback_data=f"case:salvage_do:{iid}"
                )
            ]
        )

    rows.append([InlineKeyboardButton(text="⬅️ Назад к кейсам", callback_data="prof:cases")])
    await _safe_edit(call, "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows))
    await call.answer()


@dp.callback_query(F.data.startswith("case:salvage_do:"))
async def cb_case_salvage_do(call: CallbackQuery) -> None:
    if not call.from_user or not call.message:
        return
    item_id = call.data.split(":", 2)[2]
    ok, msg = await db.salvage_craft_to_shards(call.from_user.id, item_id=item_id, qty=1)
    user = await db.get_user(call.from_user.id)
    if user:
        await _safe_edit(call, f"{msg}\n\n" + await render_cases_text(user), _cases_menu_kb(user))
    else:
        await call.message.answer(msg)
    await call.answer("🧩 Разобрано!" if ok else "❌ Ошибка", show_alert=not ok)


# ==================== 3. ГАРАЖ, НЕДВИЖИМОСТЬ, ТЮНИНГ И РАЗБОР ДУБЛЕЙ ====================


@dp.callback_query(F.data == "prof:garage")
async def cb_garage_list(call: CallbackQuery) -> None:
    if not call.from_user or not call.message:
        return
    user = await db.ensure_user(
        call.from_user.id, call.from_user.username or "", call.from_user.full_name or "Игрок"
    )
    cars = list(user.get("cars") or [])
    upgrades = user.get("asset_upgrades") or {}

    if not cars:
        await call.answer("🚗 Гараж пуст", show_alert=True)
        return

    unique_ids: List[str] = []
    for cid in cars:
        if cid not in unique_ids:
            unique_ids.append(cid)

    lines = ["🚗 <b>Ваш гараж</b> (выберите авто для тюнинга или разбора):"]
    rows: List[List[InlineKeyboardButton]] = []
    for cid in unique_ids:
        cfg = CARS.get(cid)
        if not cfg:
            continue
        cnt = cars.count(cid)
        u_lvl = int(upgrades.get(cid, 1))
        bonus_pct = float(cfg.get("work_bonus_pct", 0)) + (u_lvl - 1) * 3.0
        cups_val = int(cfg.get("cups", 0)) + (u_lvl - 1) * 10
        lines.append(
            f"• <b>{cfg['name']}</b> (x{cnt}, {u_lvl}/{MAX_ASSET_UPGRADE_LEVEL} ур.) — +{bonus_pct:g}% ЗП, +{cups_val} кубков"
        )
        rows.append(
            [InlineKeyboardButton(text=f"🚗 {cfg['name']} (x{cnt} · {u_lvl} ур.)", callback_data=f"gar:view:{cid}")]
        )

    rows.append([InlineKeyboardButton(text="⬅️ В профиль", callback_data="prof:refresh")])
    await _safe_edit(call, "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows))
    await call.answer()


@dp.callback_query(F.data.startswith("gar:view:"))
async def cb_garage_view(call: CallbackQuery) -> None:
    if not call.from_user or not call.message:
        return
    car_id = call.data.split(":", 2)[2]
    cfg = CARS.get(car_id)
    user = await db.get_user(call.from_user.id)
    if not cfg or not user:
        await call.answer("❌ Не найдено", show_alert=True)
        return

    cars = list(user.get("cars") or [])
    cnt = cars.count(car_id)
    if cnt <= 0:
        await call.answer("❌ Машины нет в гараже", show_alert=True)
        return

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
        rows.append(
            [InlineKeyboardButton(text=f"🔧 Тюнинг ({up_cost:,.0f} ₽)", callback_data=f"gar:up:{car_id}")]
        )
    if cnt >= 2:
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"♻️ Дубль (+{cfg['salvage_rub']:,.0f} ₽)", callback_data=f"gar:salv:rub:{car_id}"
                ),
                InlineKeyboardButton(
                    text=f"🧩 Осколки (+{cfg['shards']})", callback_data=f"gar:salv:shards:{car_id}"
                ),
            ]
        )
    rows.append([InlineKeyboardButton(text="🛍 На маркет", callback_data=f"mkt:quick:car:{car_id}")])
    rows.append([InlineKeyboardButton(text="⬅️ В гараж", callback_data="prof:garage")])
    await _safe_edit(call, text, InlineKeyboardMarkup(inline_keyboard=rows))
    await call.answer()


@dp.callback_query(F.data.startswith("gar:up:"))
async def cb_garage_upgrade(call: CallbackQuery) -> None:
    if not call.from_user or not call.message:
        return
    car_id = call.data.split(":", 2)[2]
    ok, msg = await db.upgrade_car(call.from_user.id, car_id)
    await call.answer(msg[:190], show_alert=not ok)
    await cb_garage_view(call)


@dp.callback_query(F.data.startswith("gar:salv:"))
async def cb_garage_salvage(call: CallbackQuery) -> None:
    if not call.from_user or not call.message:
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
    if not call.from_user or not call.message:
        return
    user = await db.ensure_user(
        call.from_user.id, call.from_user.username or "", call.from_user.full_name or "Игрок"
    )
    houses = user.get("houses") or {}
    upgrades = user.get("asset_upgrades") or {}

    owned = [(hid, int(q)) for hid, q in houses.items() if int(q) > 0 and hid in HOUSES]
    if not owned:
        await call.answer("🏠 Недвижимости пока нет", show_alert=True)
        return

    lines = ["🏠 <b>Ваша недвижимость</b>:"]
    rows: List[List[InlineKeyboardButton]] = []
    for hid, cnt in owned:
        cfg = HOUSES[hid]
        u_lvl = int(upgrades.get(hid, 1))
        bonus_pct = float(cfg.get("work_bonus_pct", 0)) + (u_lvl - 1) * 3.0
        cups_val = int(cfg.get("cups", 0)) + (u_lvl - 1) * 10
        lines.append(
            f"• <b>{cfg['class_name']}</b> (x{cnt}, {u_lvl}/{MAX_ASSET_UPGRADE_LEVEL} ур.) — +{bonus_pct:g}% ЗП, +{cups_val} кубков за шт."
        )
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"🏠 {cfg['class_name']} (x{cnt} · {u_lvl} ур.)", callback_data=f"house:view:{hid}"
                )
            ]
        )

    rows.append([InlineKeyboardButton(text="⬅️ В профиль", callback_data="prof:refresh")])
    await _safe_edit(call, "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows))
    await call.answer()


@dp.callback_query(F.data.startswith("house:view:"))
async def cb_house_view(call: CallbackQuery) -> None:
    if not call.from_user or not call.message:
        return
    house_id = call.data.split(":", 2)[2]
    cfg = HOUSES.get(house_id)
    user = await db.get_user(call.from_user.id)
    if not cfg or not user:
        await call.answer("❌ Не найдено", show_alert=True)
        return

    cnt = int((user.get("houses") or {}).get(house_id, 0))
    if cnt <= 0:
        await call.answer("❌ Жилья нет в собственности", show_alert=True)
        return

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
        rows.append(
            [InlineKeyboardButton(text=f"🔧 Улучшить ({up_cost:,.0f} ₽)", callback_data=f"house:up:{house_id}")]
        )
    if cnt >= 2:
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"♻️ Дубль (+{cfg['salvage_rub']:,.0f} ₽)", callback_data=f"house:salv:rub:{house_id}"
                ),
                InlineKeyboardButton(
                    text=f"🧩 Осколки (+{cfg['shards']})", callback_data=f"house:salv:shards:{house_id}"
                ),
            ]
        )
    rows.append([InlineKeyboardButton(text="🛍 На маркет", callback_data=f"mkt:quick:house:{house_id}")])
    rows.append([InlineKeyboardButton(text="⬅️ К недвижимости", callback_data="prof:houses")])
    await _safe_edit(call, text, InlineKeyboardMarkup(inline_keyboard=rows))
    await call.answer()


@dp.callback_query(F.data.startswith("house:up:"))
async def cb_house_upgrade(call: CallbackQuery) -> None:
    if not call.from_user or not call.message:
        return
    house_id = call.data.split(":", 2)[2]
    ok, msg = await db.upgrade_house(call.from_user.id, house_id)
    await call.answer(msg[:190], show_alert=not ok)
    await cb_house_view(call)


@dp.callback_query(F.data.startswith("house:salv:"))
async def cb_house_salvage(call: CallbackQuery) -> None:
    if not call.from_user or not call.message:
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
    if not call.from_user or not call.message:
        return
    user = await db.ensure_user(
        call.from_user.id, call.from_user.username or "", call.from_user.full_name or "Игрок"
    )
    items = db.get_inventory_summary(user)
    if not items:
        await call.answer("🎒 Инвентарь пуст", show_alert=True)
        return

    res_lines = [
        f"• {it['name']} — <b>x{it['qty']}</b> (скупка: {it['sell_rub']:,.0f} ₽/шт.)"
        for it in items
        if it["kind"] == "res"
    ]
    craft_lines = [
        f"• 🔨 <b>{it['name']}</b> [{it.get('rarity') or ''}] — <b>x{it['qty']}</b> (скупка: {it['sell_rub']:,.0f} ₽/шт.)"
        for it in items
        if it["kind"] == "craft"
    ]
    text = (
        "🎒 <b>Инвентарь</b>\n\n"
        "<b>Ресурсы:</b>\n"
        + ("\n".join(res_lines) if res_lines else "— нет")
        + "\n\n<b>Крафт-предметы:</b>\n"
        + ("\n".join(craft_lines) if craft_lines else "— нет")
    )
    await _safe_edit(
        call,
        text,
        InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="🔨 К крафту и скупке", callback_data="craft:open")],
                [InlineKeyboardButton(text="⬅️ В профиль", callback_data="prof:refresh")],
            ]
        ),
    )
    await call.answer()


# ==================== 4. МАГАЗИН ====================


def _shop_tabs_kb(active_tab: str = "") -> InlineKeyboardMarkup:
    tabs = [
        ("📦 Кейсы", "shop:tab:case", "case"),
        ("⚡️ Бустеры", "shop:tab:vit", "vit"),
        ("🧰 Паки", "shop:tab:pack", "pack"),
        ("🎟 Пропуск/Мифы", "shop:tab:mythic", "mythic"),
        ("⭐️ Stars", "shop:tab:stars", "stars"),
    ]
    row1 = [
        InlineKeyboardButton(
            text=f"• {t} •" if active_tab == k else t, callback_data=cd
        )
        for t, cd, k in tabs[:3]
    ]
    row2 = [
        InlineKeyboardButton(
            text=f"• {t} •" if active_tab == k else t, callback_data=cd
        )
        for t, cd, k in tabs[3:]
    ]
    return InlineKeyboardMarkup(inline_keyboard=[row1, row2])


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
            sym = "$" if cfg["currency"] in ("USD", "case_usd_only") else "₽"
            lines.append(
                f"{cfg['emoji']} <b>{cfg['name']}</b> — <b>{float(cfg['price']):,.0f} {sym}</b>\n<i>{cfg['desc']}</i>"
            )
            rows.append(
                [
                    InlineKeyboardButton(
                        text=f"🛒 {cfg['name']} ({float(cfg['price']):,.0f} {sym})",
                        callback_data=f"shop:buy:{iid}",
                    )
                ]
            )

    elif tab == "vit":
        lines = [header + "<b>⚡️ Бустеры энергии/выносливости и ускорители КД:</b>"]
        for iid, cfg in SHOP_ITEMS.items():
            if cfg.get("category") not in ("boost", "cd"):
                continue
            sym = "$" if cfg["currency"] == "USD" else "₽"
            lines.append(
                f"{cfg['emoji']} <b>{cfg['name']}</b> — <b>{float(cfg['price']):,.0f} {sym}</b>\n<i>{cfg['desc']}</i>"
            )
            rows.append(
                [
                    InlineKeyboardButton(
                        text=f"🛒 {cfg['name']} ({float(cfg['price']):,.0f} {sym})",
                        callback_data=f"shop:buy:{iid}",
                    )
                ]
            )

    elif tab == "pack":
        lines = [header + "<b>🧰 Крафт-наборы и паки ресурсов:</b>"]
        for iid, cfg in SHOP_ITEMS.items():
            if cfg.get("category") != "pack":
                continue
            sym = "$" if cfg["currency"] == "USD" else "₽"
            lines.append(
                f"{cfg['emoji']} <b>{cfg['name']}</b> — <b>{float(cfg['price']):,.0f} {sym}</b>\n<i>{cfg['desc']}</i>"
            )
            rows.append(
                [
                    InlineKeyboardButton(
                        text=f"🛒 {cfg['name']} ({float(cfg['price']):,.0f} {sym})",
                        callback_data=f"shop:buy:{iid}",
                    )
                ]
            )

    elif tab == "mythic":
        pass_state = (
            f"Активен до {_format_ts(float(user.get('pass_until') or 0.0))}"
            if user.get("has_pass")
            else "Не активен"
        )
        lines = [
            header
            + "<b>🎟 Пропуск и Мифики (покупка только за $):</b>\n"
            f"Текущий статус пропуска: <b>{pass_state}</b>\n\n"
            f"🎟 <b>Месячный пропуск (30 дн.)</b> — <b>{MONTH_PASS_PRICE_USD:,.0f} $</b>\n"
            "<i>Бонус 20 000 ₽ + 6 рес., +25% к ЗП и XP, +15% ставка вклада, ниже шанс неудачи при крафте.</i>\n\n"
            f"✨ <b>Мифические предметы (x2 ЗП и 0 сек. КД)</b> — <b>{MYTHIC_SHOP_PRICE_USD:,.0f} $</b> каждый:"
        ]
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"🎟 Пропуск 30 дн. ({MONTH_PASS_PRICE_USD:,.0f} $)",
                    callback_data="shop:buy_pass_usd",
                )
            ]
        )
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
            header
            + "<b>⭐️ Пополнение долларов ($) за Telegram Stars:</b>\n"
            "Выберите пакет Stars (чем крупнее пакет, тем выше бонус в %):"
        ]
        for pid, p_cfg in STARS_PACKS.items():
            rows.append(
                [InlineKeyboardButton(text=f"⭐️ {p_cfg['label']}", callback_data=f"shop:stars:{pid}")]
            )

    nav_rows = _shop_tabs_kb(tab).inline_keyboard
    return "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows + nav_rows)


@dp.message(F.text == "🛒 Магазин")
async def cmd_shop(message: Message, state: FSMContext) -> None:
    await state.clear()
    if not message.from_user:
        return
    user = await db.ensure_user(
        message.from_user.id, message.from_user.username or "", message.from_user.full_name or "Игрок"
    )
    text, kb = await render_shop_tab(user, "case")
    await message.answer(text, reply_markup=kb)


@dp.callback_query(F.data.startswith("shop:tab:"))
async def cb_shop_tab(call: CallbackQuery) -> None:
    if not call.from_user or not call.message:
        return
    tab = call.data.split(":", 2)[2]
    await call.answer()
    user = await db.ensure_user(
        call.from_user.id, call.from_user.username or "", call.from_user.full_name or "Игрок"
    )
    text, kb = await render_shop_tab(user, tab)
    await _safe_edit(call, text, kb)


@dp.callback_query(F.data.startswith("shop:buy:"))
async def cb_shop_buy(call: CallbackQuery) -> None:
    if not call.from_user or not call.message:
        return
    item_id = call.data.split(":", 2)[2]
    cfg = SHOP_ITEMS.get(item_id)
    tab = "case"
    if cfg:
        cat = cfg.get("category")
        if cat in ("boost", "cd"):
            tab = "vit"
        elif cat == "pack":
            tab = "pack"
    ok, msg = await db.buy_shop_item(call.from_user.id, item_id, qty=1)
    user = await db.get_user(call.from_user.id)
    if user:
        text, kb = await render_shop_tab(user, tab)
        await _safe_edit(call, f"{msg}\n\n" + text, kb)
    await call.answer("✅ Куплено!" if ok else "❌ Ошибка", show_alert=not ok)


@dp.callback_query(F.data == "shop:buy_pass_usd")
async def cb_shop_buy_pass(call: CallbackQuery) -> None:
    if not call.from_user or not call.message:
        return
    ok, msg = await db.buy_month_pass_usd(call.from_user.id)
    user = await db.get_user(call.from_user.id)
    if user:
        text, kb = await render_shop_tab(user, "mythic")
        await _safe_edit(call, f"{msg}\n\n" + text, kb)
    await call.answer("🎟 Активировано!" if ok else "❌ Недостаточно $", show_alert=not ok)


@dp.callback_query(F.data.startswith("shop:buy_mythic:"))
async def cb_shop_buy_mythic(call: CallbackQuery) -> None:
    if not call.from_user or not call.message:
        return
    item_id = call.data.split(":", 2)[2]
    ok, msg = await db.buy_mythic_item_usd(call.from_user.id, item_id)
    user = await db.get_user(call.from_user.id)
    if user:
        text, kb = await render_shop_tab(user, "mythic")
        await _safe_edit(call, f"{msg}\n\n" + text, kb)
    await call.answer("✨ Куплено!" if ok else "❌ Недостаточно $", show_alert=not ok)


@dp.callback_query(F.data.startswith("shop:stars:"))
async def cb_shop_stars_invoice(call: CallbackQuery, bot: Bot) -> None:
    if not call.from_user or not call.message:
        return
    pack_id = call.data.split(":", 2)[2]
    pack = STARS_PACKS.get(pack_id)
    if not pack:
        await call.answer("❌ Пакет не найден", show_alert=True)
        return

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
    await call.answer("⭐️ Счёт на оплату Stars отправлен!")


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

    await db.ensure_user(
        message.from_user.id, message.from_user.username or "", message.from_user.full_name or "Игрок"
    )
    await db.record_stars_charge(
        charge_id=charge_id, user_id=message.from_user.id, usd_amount=usd_amt, stars_amount=stars_amt
    )
    await db.adjust_balance(message.from_user.id, usd_delta=usd_amt)
    await message.answer(f"⭐️ Оплата прошла! На ваш баланс зачислено <b>+{usd_amt:,.2f} $</b>.")


# ==================== 5. РАБОТЫ ====================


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
        f"Уровень: <b>{user['level']}</b>\n"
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
    res_cost_label = (
        f"⚡️ Энергия: <b>{j['energy']}</b>"
        if j.get("tier") == "basic"
        else f"💧 Выносливость: <b>{j['energy']}</b>"
    )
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
        f"{res_cost_label} · ✨ Опыт: <b>+{j['xp_gain']} XP</b>\n"
        f"🎁 Дроп ресурса: <b>{drop_label}</b>"
    )


def _progress_bar_str(elapsed: float, total: float, width: int = 12) -> str:
    if total <= 0:
        return "█" * width + " 100%"
    ratio = max(0.0, min(1.0, elapsed / total))
    filled = int(round(ratio * width))
    pct = int(round(ratio * 100))
    return ("█" * filled) + ("░" * (width - filled)) + f" {pct}%"


async def _run_live_shift(
    bot: Bot, chat_id: int, user_id: int, job_id: str, duration_sec: float
) -> None:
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

    _, result_text = await db.complete_job_process(user_id, job_id)
    await db.record_quest_progress(user_id, "work_shifts", amount=1)
    try:
        await live_msg.edit_text(result_text)
    except Exception:
        await bot.send_message(chat_id=chat_id, text=result_text)


@dp.message(F.text == "💼 Работы")
async def cmd_jobs(message: Message, state: FSMContext) -> None:
    await state.clear()
    if not message.from_user:
        return
    user = await db.ensure_user(
        message.from_user.id, message.from_user.username or "", message.from_user.full_name or "Игрок"
    )
    await message.answer(await render_jobs_menu(user), reply_markup=_jobs_list_kb(user))


@dp.callback_query(F.data == "job:menu")
async def cb_job_menu(call: CallbackQuery) -> None:
    if not call.from_user or not call.message:
        return
    await call.answer()
    user = await db.ensure_user(
        call.from_user.id, call.from_user.username or "", call.from_user.full_name or "Игрок"
    )
    await _safe_edit(call, await render_jobs_menu(user), _jobs_list_kb(user))


@dp.callback_query(F.data.startswith("job:card:"))
async def cb_job_card(call: CallbackQuery) -> None:
    if not call.from_user or not call.message:
        return
    job_id = call.data.split(":", 2)[2]
    if job_id not in JOBS:
        await call.answer("❌ Работа не найдена", show_alert=True)
        return
    await call.answer()
    user = await db.ensure_user(
        call.from_user.id, call.from_user.username or "", call.from_user.full_name or "Игрок"
    )
    await _safe_edit(call, await render_job_card(user, job_id), _job_card_kb(job_id))


@dp.callback_query(F.data.startswith("job:start:"))
async def cb_job_start(call: CallbackQuery, bot: Bot) -> None:
    if not call.from_user or not call.message:
        return
    job_id = call.data.split(":", 2)[2]
    ok, status_or_text, duration, instant_res = await db.start_job_process(call.from_user.id, job_id)
    if not ok:
        await call.answer(status_or_text[:190], show_alert=True)
        return

    await call.answer("▶️ Смена запущена!")
    if duration <= 0.0 and instant_res:
        await db.record_quest_progress(call.from_user.id, "work_shifts", amount=1)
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
                row_btns.append(
                    InlineKeyboardButton(
                        text=f"{JOB_EMOJI.get(jid, '🔨')} {CRAFTABLE_JOBS[jid]}",
                        callback_data=f"craft:job:{jid}",
                    )
                )
                idx += 1
        if row_btns:
            rows.append(row_btns)
    rows.append(
        [
            InlineKeyboardButton(text="💰 Скупщик", callback_data="craft:sell_menu"),
            InlineKeyboardButton(text="🔑 В аренду", callback_data="craft:rent_menu"),
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


async def render_craft_home(user: Dict[str, Any]) -> str:
    nothing_pct = CRAFT_PASS_NOTHING_CHANCE_PCT if user.get("has_pass") else CRAFT_NOTHING_CHANCE_PCT
    inv = user.get("inventory") or {}
    res_summary = (
        ", ".join(
            f"{RESOURCES[rid]['name']}: <b>{int(inv.get(rid, 0))}</b>"
            for rid in RESOURCES
            if int(inv.get(rid, 0)) > 0
        )
        or "нет ресурсов"
    )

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
    user = await db.ensure_user(
        message.from_user.id, message.from_user.username or "", message.from_user.full_name or "Игрок"
    )
    await message.answer(await render_craft_home(user), reply_markup=_craft_grid_kb())


@dp.callback_query(F.data == "craft:open")
async def cb_craft_open(call: CallbackQuery) -> None:
    if not call.from_user or not call.message:
        return
    await call.answer()
    user = await db.ensure_user(
        call.from_user.id, call.from_user.username or "", call.from_user.full_name or "Игрок"
    )
    await _safe_edit(call, await render_craft_home(user), _craft_grid_kb())


@dp.callback_query(F.data.startswith("craft:job:"))
async def cb_craft_job_view(call: CallbackQuery) -> None:
    if not call.from_user or not call.message:
        return
    job_id = call.data.split(":", 2)[2]
    recipe = JOB_CRAFT_RECIPES.get(job_id)
    j_name = CRAFTABLE_JOBS.get(job_id)
    if not recipe or not j_name:
        await call.answer("❌ Рецепт не найден", show_alert=True)
        return

    await call.answer()
    user = await db.ensure_user(
        call.from_user.id, call.from_user.username or "", call.from_user.full_name or "Игрок"
    )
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
        "<b>Требуемые ресурсы:</b>\n"
        + "\n".join(req_lines)
        + "\n\n<b>Возможные результаты:</b>\n"
        + "\n".join(rar_lines)
    )
    rows: List[List[InlineKeyboardButton]] = []
    if can_craft:
        rows.append([InlineKeyboardButton(text="🔨 Создать предмет", callback_data=f"craft:do:{job_id}")])
    rows.append([InlineKeyboardButton(text="⬅️ К списку профессий", callback_data="craft:open")])
    await _safe_edit(call, text, InlineKeyboardMarkup(inline_keyboard=rows))


@dp.callback_query(F.data.startswith("craft:do:"))
async def cb_craft_do(call: CallbackQuery) -> None:
    if not call.from_user or not call.message:
        return
    job_id = call.data.split(":", 2)[2]
    recipe = JOB_CRAFT_RECIPES.get(job_id)
    if not recipe:
        await call.answer("❌ Рецепт не найден", show_alert=True)
        return

    user = await db.ensure_user(
        call.from_user.id, call.from_user.username or "", call.from_user.full_name or "Игрок"
    )
    inv = dict(user.get("inventory") or {})
    for rid, need_q in recipe.items():
        if int(inv.get(rid, 0)) < int(need_q):
            await call.answer("❌ Недостаточно ресурсов!", show_alert=True)
            return

    for rid, need_q in recipe.items():
        ok_t, err_t = await db.take_item(call.from_user.id, rid, int(need_q))
        if not ok_t:
            await call.answer(err_t, show_alert=True)
            return

    fresh_user = await db.get_user(call.from_user.id) or user
    rarity = roll_craft_rarity(has_pass=bool(fresh_user.get("has_pass")))
    await db.record_quest_progress(call.from_user.id, "crafts", amount=1)

    if rarity is None:
        res_msg = (
            f"💨 <b>Неудачный крафт ({CRAFTABLE_JOBS[job_id]})</b> — ресурсы сгорели, предмет не получен."
        )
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
    await _safe_edit(call, f"{res_msg}\n\n" + await render_craft_home(updated_user), _craft_grid_kb())
    await call.answer("🔨 Готово!")


@dp.callback_query(F.data == "craft:sell_menu")
async def cb_craft_sell_menu(call: CallbackQuery) -> None:
    if not call.from_user or not call.message:
        return
    user = await db.ensure_user(
        call.from_user.id, call.from_user.username or "", call.from_user.full_name or "Игрок"
    )
    items = db.get_inventory_summary(user)
    if not items:
        await call.answer("🎒 Инвентарь пуст", show_alert=True)
        return

    rows: List[List[InlineKeyboardButton]] = []
    for it in items:
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"💰 {it['name']} x{it['qty']} (+{it['sell_rub']:,.0f} ₽)",
                    callback_data=f"craft:sell_one:{it['id']}",
                )
            ]
        )
    rows.append([InlineKeyboardButton(text="⬅️ Назад в крафт", callback_data="craft:open")])
    await _safe_edit(
        call,
        "💰 <b>Скупщик предметов</b>\nВыберите предмет для продажи (по 1 шт.):",
        InlineKeyboardMarkup(inline_keyboard=rows),
    )
    await call.answer()


@dp.callback_query(F.data.startswith("craft:sell_one:"))
async def cb_craft_sell_one(call: CallbackQuery) -> None:
    if not call.from_user or not call.message:
        return
    item_id = call.data.split(":", 2)[2]
    cat = get_all_items_catalog().get(item_id)
    if not cat:
        await call.answer("❌ Предмет не найден", show_alert=True)
        return
    ok_t, err_t = await db.take_item(call.from_user.id, item_id, 1)
    if not ok_t:
        await call.answer(err_t, show_alert=True)
        return
    price = round(float(cat.get("sell_rub") or 0.0), 2)
    await db.adjust_balance(call.from_user.id, rub_delta=price, track_earned_rub=True)
    await call.answer(f"💰 Продано за +{price:,.0f} ₽!", show_alert=False)
    await cb_craft_sell_menu(call)


@dp.callback_query(F.data == "craft:rent_menu")
async def cb_craft_rent_menu(call: CallbackQuery) -> None:
    if not call.from_user or not call.message:
        return
    user = await db.ensure_user(
        call.from_user.id, call.from_user.username or "", call.from_user.full_name or "Игрок"
    )
    cat = get_all_items_catalog()
    crafts = [
        (iid, int(q))
        for iid, q in (user.get("inventory") or {}).items()
        if int(q) > 0 and cat.get(iid, {}).get("kind") == "craft"
    ]
    if not crafts:
        await call.answer("❌ Нет крафт-предметов для аренды", show_alert=True)
        return

    rows: List[List[InlineKeyboardButton]] = []
    for iid, q in crafts:
        rows.append(
            [InlineKeyboardButton(text=f"🔑 Сдать {cat[iid]['name']} (x{q})", callback_data=f"craft:rent_pick:{iid}")]
        )
    rows.append([InlineKeyboardButton(text="⬅️ Назад в крафт", callback_data="craft:open")])
    await _safe_edit(
        call,
        "🔑 <b>Сдача крафт-предмета в аренду</b>\nВыберите предмет:",
        InlineKeyboardMarkup(inline_keyboard=rows),
    )
    await call.answer()


@dp.callback_query(F.data.startswith("craft:rent_pick:"))
async def cb_craft_rent_pick(call: CallbackQuery, state: FSMContext) -> None:
    if not call.from_user or not call.message:
        return
    item_id = call.data.split(":", 2)[2]
    await call.answer()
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
        await message.answer("↩️ Отменено.", reply_markup=main_reply_keyboard())
        return
    parts = raw.split()
    if len(parts) < 2:
        await message.answer(
            "❌ Введите два числа через пробел: <code>цена_за_час часы</code> (например, <code>2000 6</code>):"
        )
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
    ok, msg = await db.create_rental(
        message.from_user.id, item_id=item_id, price_per_hour_rub=pph, duration_hours=hours
    )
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
                InlineKeyboardButton(text="🔄 Обновить", callback_data="mkt:home"),
            ],
        ]
    )


async def render_market_overview(user: Dict[str, Any]) -> str:
    pool = await db.get_pool()
    async with pool.acquire() as conn:
        lots = await conn.fetch("SELECT * FROM market_listings ORDER BY listing_id DESC LIMIT 10")
        my_cnt_row = await conn.fetchrow(
            "SELECT COUNT(*) AS c FROM market_listings WHERE seller_id = $1", int(user["user_id"])
        )
        my_cnt = int(my_cnt_row["c"] or 0) if my_cnt_row else 0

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
    user = await db.ensure_user(
        message.from_user.id, message.from_user.username or "", message.from_user.full_name or "Игрок"
    )
    await message.answer(await render_market_overview(user), reply_markup=_market_kb())


@dp.callback_query(F.data == "mkt:home")
async def cb_mkt_home(call: CallbackQuery) -> None:
    if not call.from_user or not call.message:
        return
    user = await db.ensure_user(
        call.from_user.id, call.from_user.username or "", call.from_user.full_name or "Игрок"
    )
    await _safe_edit(call, await render_market_overview(user), _market_kb())
    await call.answer("🔄 Обновлено")


@dp.callback_query(F.data == "mkt:buy_menu")
async def cb_mkt_buy_menu(call: CallbackQuery) -> None:
    if not call.from_user or not call.message:
        return
    pool = await db.get_pool()
    async with pool.acquire() as conn:
        lots = await conn.fetch("SELECT * FROM market_listings ORDER BY listing_id DESC LIMIT 12")
    if not lots:
        await call.answer("🛒 Нет доступных лотов", show_alert=True)
        return
    rows = [
        [
            InlineKeyboardButton(
                text=f"🛒 #{l['listing_id']} · {l['item_name']} ({float(l['price_rub']):,.0f} ₽)",
                callback_data=f"mkt:buy:{l['listing_id']}",
            )
        ]
        for l in lots
    ]
    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="mkt:home")])
    await _safe_edit(call, "🛒 <b>Выберите лот для покупки:</b>", InlineKeyboardMarkup(inline_keyboard=rows))
    await call.answer()


@dp.callback_query(F.data.startswith("mkt:buy:"))
async def cb_mkt_buy_do(call: CallbackQuery) -> None:
    if not call.from_user or not call.message:
        return
    lot_id = int(call.data.split(":", 2)[2])
    ok, msg = await db.buy_market_listing(call.from_user.id, lot_id)
    user = await db.get_user(call.from_user.id)
    if user:
        await _safe_edit(call, f"{msg}\n\n" + await render_market_overview(user), _market_kb())
    await call.answer("✅ Куплено!" if ok else "❌ Ошибка", show_alert=not ok)


@dp.callback_query(F.data == "mkt:my_lots")
async def cb_mkt_my_lots(call: CallbackQuery) -> None:
    if not call.from_user or not call.message:
        return
    pool = await db.get_pool()
    async with pool.acquire() as conn:
        lots = await conn.fetch(
            "SELECT * FROM market_listings WHERE seller_id = $1 ORDER BY listing_id DESC", call.from_user.id
        )
    if not lots:
        await call.answer("🗑 У вас нет активных лотов", show_alert=True)
        return
    rows = [
        [
            InlineKeyboardButton(
                text=f"🗑 Снять #{l['listing_id']} · {l['item_name']}", callback_data=f"mkt:cancel:{l['listing_id']}"
            )
        ]
        for l in lots
    ]
    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="mkt:home")])
    await _safe_edit(call, "🗑 <b>Ваши лоты на маркете:</b>", InlineKeyboardMarkup(inline_keyboard=rows))
    await call.answer()


@dp.callback_query(F.data.startswith("mkt:cancel:"))
async def cb_mkt_cancel_do(call: CallbackQuery) -> None:
    if not call.from_user or not call.message:
        return
    lot_id = int(call.data.split(":", 2)[2])
    ok, msg = await db.cancel_market_listing(call.from_user.id, lot_id)
    user = await db.get_user(call.from_user.id)
    if user:
        await _safe_edit(call, f"{msg}\n\n" + await render_market_overview(user), _market_kb())
    await call.answer("🗑 Снято!" if ok else "❌ Ошибка", show_alert=not ok)


@dp.callback_query(F.data == "mkt:list_menu")
async def cb_mkt_list_menu(call: CallbackQuery) -> None:
    if not call.from_user or not call.message:
        return
    user = await db.ensure_user(
        call.from_user.id, call.from_user.username or "", call.from_user.full_name or "Игрок"
    )
    rows: List[List[InlineKeyboardButton]] = []

    for it in db.get_inventory_summary(user):
        rows.append(
            [InlineKeyboardButton(text=f"📦 {it['name']} (x{it['qty']})", callback_data=f"mkt:pick:inv:{it['id']}")]
        )

    seen_cars: List[str] = []
    for cid in (user.get("cars") or []):
        if cid not in seen_cars and cid in CARS:
            seen_cars.append(cid)
            rows.append([InlineKeyboardButton(text=f"🚗 {CARS[cid]['name']}", callback_data=f"mkt:pick:car:{cid}")])

    for hid, q in (user.get("houses") or {}).items():
        if int(q) > 0 and hid in HOUSES:
            rows.append(
                [
                    InlineKeyboardButton(
                        text=f"🏠 {HOUSES[hid]['class_name']} (x{q})", callback_data=f"mkt:pick:house:{hid}"
                    )
                ]
            )

    if not rows:
        await call.answer("❌ Нет предметов, машин или домов для выставления", show_alert=True)
        return

    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="mkt:home")])
    await _safe_edit(
        call, "➕ <b>Выберите что выставить на маркет:</b>", InlineKeyboardMarkup(inline_keyboard=rows)
    )
    await call.answer()


@dp.callback_query(F.data.startswith("mkt:quick:"))
async def cb_mkt_quick(call: CallbackQuery, state: FSMContext) -> None:
    _, _, cat_kind, item_id = call.data.split(":", 3)
    await _prompt_market_params(call, state, cat_kind, item_id)


@dp.callback_query(F.data.startswith("mkt:pick:"))
async def cb_mkt_pick(call: CallbackQuery, state: FSMContext) -> None:
    _, _, cat_kind, item_id = call.data.split(":", 3)
    await _prompt_market_params(call, state, cat_kind, item_id)


async def _prompt_market_params(
    call: CallbackQuery, state: FSMContext, cat_kind: str, item_id: str
) -> None:
    if not call.message:
        return
    await call.answer()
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
        await message.answer("↩️ Отменено.", reply_markup=main_reply_keyboard())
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
    ok, msg = await db.add_market_listing(
        message.from_user.id, category=cat_kind, item_id=item_id, qty=qty, price_rub=price
    )
    await message.answer(msg, reply_markup=main_reply_keyboard())


@dp.callback_query(F.data == "mkt:rentals")
async def cb_mkt_rentals(call: CallbackQuery) -> None:
    if not call.from_user or not call.message:
        return
    await call.answer()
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
            rows.append(
                [
                    InlineKeyboardButton(
                        text=f"🔑 Взять #{r['rental_id']} ({total:,.0f} ₽)", callback_data=f"mkt:rent_take:{r['rental_id']}"
                    )
                ]
            )

    if active_rents:
        lines.append("\n<b>Ваши активные аренды:</b>")
        for ar in active_rents:
            lines.append(
                f"• #{ar['rental_id']} {html.escape(str(ar['item_name']))} — до {_format_ts(float(ar['ends_at'] or 0.0))}"
            )

    rows.append([InlineKeyboardButton(text="⬅️ В маркет", callback_data="mkt:home")])
    await _safe_edit(call, "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows))


@dp.callback_query(F.data.startswith("mkt:rent_take:"))
async def cb_mkt_rent_take(call: CallbackQuery) -> None:
    if not call.from_user or not call.message:
        return
    rental_id = int(call.data.split(":", 2)[2])
    ok, msg = await db.take_rental(call.from_user.id, rental_id)
    await call.answer(msg[:190], show_alert=not ok)
    await cb_mkt_rentals(call)


# ==================== 8. АУКЦИОН ====================


def _auction_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="🔨 Сделать ставку", callback_data="auc:bid_menu"),
                InlineKeyboardButton(text="➕ Выставить лот", callback_data="auc:create_menu"),
            ],
            [InlineKeyboardButton(text="🔄 Обновить", callback_data="auc:refresh")],
        ]
    )


async def render_auctions_text() -> str:
    pool = await db.get_pool()
    async with pool.acquire() as conn:
        lots = await conn.fetch("SELECT * FROM auctions WHERE status = 'active' ORDER BY auction_id DESC LIMIT 10")

    lines = [
        "🏛 <b>Аукцион (48 часов, минимальный перебив +10%)</b>",
        "Лот: 9 лимитированных бизнесов (в ₽) или крафт-предметы (в ₽ / $).",
        "━━━━━━━━━━━━━━━━━━━━",
    ]
    if not lots:
        lines.append("Сейчас нет активных торгов.")
        return "\n".join(lines)

    for a in lots:
        sym = "$" if a["currency"] == "USD" else "₽"
        cur_bid = float(a["current_bid"] or 0.0)
        min_p = float(a["min_price"] or 0.0)
        next_min = min_p if cur_bid <= 0 else round(cur_bid * AUCTION_MIN_OUTBID_MULT, 2)
        rem = max(0.0, float(a["ends_at"]) - time.time())
        lines.append(
            f"• <b>#{a['auction_id']}</b> {html.escape(str(a['item_name']))}\n"
            f"  Ставка: <b>{cur_bid:,.2f} {sym}</b> · Мин. след.: <b>{next_min:,.2f} {sym}</b> · Конец: <b>{_format_duration_short(rem)}</b>"
        )
    return "\n".join(lines)


@dp.message(F.text == "🏛 Аукцион")
async def cmd_auction(message: Message, state: FSMContext) -> None:
    await state.clear()
    if not message.from_user:
        return
    await db.ensure_user(
        message.from_user.id, message.from_user.username or "", message.from_user.full_name or "Игрок"
    )
    await message.answer(await render_auctions_text(), reply_markup=_auction_kb())


@dp.callback_query(F.data == "auc:refresh")
async def cb_auc_refresh(call: CallbackQuery) -> None:
    if not call.message:
        return
    await _safe_edit(call, await render_auctions_text(), _auction_kb())
    await call.answer("🔄 Обновлено")


@dp.callback_query(F.data == "auc:bid_menu")
async def cb_auc_bid_menu(call: CallbackQuery) -> None:
    if not call.from_user or not call.message:
        return
    pool = await db.get_pool()
    async with pool.acquire() as conn:
        lots = await conn.fetch("SELECT * FROM auctions WHERE status = 'active' ORDER BY auction_id DESC LIMIT 10")
    if not lots:
        await call.answer("❌ Нет активных лотов", show_alert=True)
        return
    rows = []
    for a in lots:
        sym = "$" if a["currency"] == "USD" else "₽"
        cur_bid = float(a["current_bid"] or 0.0)
        min_p = float(a["min_price"] or 0.0)
        next_min = min_p if cur_bid <= 0 else round(cur_bid * AUCTION_MIN_OUTBID_MULT, 2)
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"🔨 #{a['auction_id']} · {a['item_name']} (от {next_min:,.0f} {sym})",
                    callback_data=f"auc:bid_pick:{a['auction_id']}",
                )
            ]
        )
    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="auc:refresh")])
    await _safe_edit(call, "🔨 <b>Выберите лот для ставки:</b>", InlineKeyboardMarkup(inline_keyboard=rows))
    await call.answer()


@dp.callback_query(F.data.startswith("auc:bid_pick:"))
async def cb_auc_bid_pick(call: CallbackQuery, state: FSMContext) -> None:
    if not call.from_user or not call.message:
        return
    auc_id = int(call.data.split(":", 2)[2])
    await call.answer()
    await state.update_data(auc_bid_id=auc_id)
    await state.set_state(UserFlows.auction_bid_amount)
    await call.message.answer(
        f"🔨 Введите сумму вашей ставки для лота <b>#{auc_id}</b> (или <code>0</code> для отмены):"
    )


@dp.message(UserFlows.auction_bid_amount)
async def flow_auc_bid(message: Message, state: FSMContext, bot: Bot) -> None:
    if not message.from_user:
        return
    raw = (message.text or "").strip().replace(",", ".")
    if raw == "0":
        await state.clear()
        await message.answer("↩️ Отменено.", reply_markup=main_reply_keyboard())
        return
    try:
        amt = float(raw)
    except Exception:
        await message.answer("❌ Введите число:")
        return

    data = await state.get_data()
    auc_id = int(data["auc_bid_id"])
    await state.clear()

    ok, msg, auc_info, prev_bidder_id = await db.place_auction_bid(
        message.from_user.id, auc_id=auc_id, amount=amt
    )
    await message.answer(msg, reply_markup=main_reply_keyboard())

    if ok and prev_bidder_id and prev_bidder_id != message.from_user.id and auc_info:
        sym = "$" if auc_info.get("currency") == "USD" else "₽"
        try:
            await bot.send_message(
                chat_id=prev_bidder_id,
                text=(
                    f"⚠️ Вашу ставку по лоту <b>#{auc_id}</b> ({html.escape(str(auc_info.get('item_name') or ''))}) "
                    f"перебили! Новая ставка: <b>{amt:,.2f} {sym}</b>."
                ),
            )
        except Exception:
            pass


@dp.callback_query(F.data == "auc:create_menu")
async def cb_auc_create_menu(call: CallbackQuery) -> None:
    if not call.from_user or not call.message:
        return
    user = await db.ensure_user(
        call.from_user.id, call.from_user.username or "", call.from_user.full_name or "Игрок"
    )
    rows: List[List[InlineKeyboardButton]] = []

    cat = get_all_items_catalog()
    for iid, q in (user.get("inventory") or {}).items():
        if int(q) > 0 and cat.get(iid, {}).get("kind") == "craft":
            rows.append(
                [
                    InlineKeyboardButton(
                        text=f"🔨 Крафт: {cat[iid]['name']} (x{q})", callback_data=f"auc:c_pick:craft:{iid}"
                    )
                ]
            )

    for bid, q in (user.get("businesses") or {}).items():
        if int(q) > 0 and BUSINESSES.get(bid, {}).get("limited"):
            b = BUSINESSES[bid]
            rows.append(
                [
                    InlineKeyboardButton(
                        text=f"{b['emoji']} Лимит-бизнес: {b['name']}", callback_data=f"auc:c_pick:biz:{bid}"
                    )
                ]
            )

    if not rows:
        await call.answer("❌ Нет крафт-предметов или лимит-бизнесов для аукциона", show_alert=True)
        return

    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="auc:refresh")])
    await _safe_edit(
        call, "➕ <b>Выберите лот для выставления на аукцион:</b>", InlineKeyboardMarkup(inline_keyboard=rows)
    )
    await call.answer()


@dp.callback_query(F.data.startswith("auc:c_pick:"))
async def cb_auc_create_pick(call: CallbackQuery, state: FSMContext) -> None:
    if not call.from_user or not call.message:
        return
    _, _, item_type, item_id = call.data.split(":", 3)
    await call.answer()
    await state.update_data(auc_item_type=item_type, auc_item_id=item_id)
    await state.set_state(UserFlows.auction_create_params)
    if item_type == "biz":
        await call.message.answer(
            "🏛 Лимитированные бизнесы на аукционе идут в рублях (₽).\n"
            "Введите стартовую цену в рублях (например, <code>15000000</code>) или <code>0</code> для отмены:"
        )
    else:
        await call.message.answer(
            "🏛 Введите валюту и стартовую цену через пробел (например, <code>руб 25000</code> или <code>$ 80</code>) или <code>0</code> для отмены:"
        )


@dp.message(UserFlows.auction_create_params)
async def flow_auc_create(message: Message, state: FSMContext) -> None:
    if not message.from_user:
        return
    raw = (message.text or "").strip().lower().replace(",", ".")
    if raw == "0":
        await state.clear()
        await message.answer("↩️ Отменено.", reply_markup=main_reply_keyboard())
        return

    data = await state.get_data()
    item_type = str(data.get("auc_item_type") or "craft")
    item_id = str(data.get("auc_item_id") or "")

    curr = "RUB"
    price = 0.0
    if item_type == "biz":
        curr = "RUB"
        cleaned = "".join(ch for ch in raw if ch.isdigit() or ch == ".")
        try:
            price = float(cleaned)
        except Exception:
            price = 0.0
    else:
        if "$" in raw or "usd" in raw or "дол" in raw:
            curr = "USD"
        cleaned = "".join(ch for ch in raw if ch.isdigit() or ch == ".")
        try:
            price = float(cleaned)
        except Exception:
            price = 0.0

    if price <= 0:
        await message.answer("❌ Укажите корректную стартовую цену больше 0:")
        return

    await state.clear()
    ok, msg = await db.create_auction_lot(
        message.from_user.id, item_type=item_type, item_id=item_id, currency=curr, min_price=price
    )
    await message.answer(msg, reply_markup=main_reply_keyboard())


# ==================== 9. БИЗНЕСЫ (14-ДНЕВНЫЙ ЦИКЛ + ВИТРИНА 9 ЛИМИТИРОВАННЫХ) ====================


def _biz_menu_kb(active_tab: str = "") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="• 🏪 Обычные •" if active_tab == "reg" else "🏪 Обычные",
                    callback_data="biz:tab:reg",
                ),
                InlineKeyboardButton(
                    text="• 👑 Лимит (9) •" if active_tab == "lim" else "👑 Лимит (9)",
                    callback_data="biz:tab:lim",
                ),
            ],
            [
                InlineKeyboardButton(text="💰 Собрать казну", callback_data="biz:claim_menu"),
                InlineKeyboardButton(text="📈 Прокачать", callback_data="biz:up_menu"),
            ],
        ]
    )


async def render_businesses_overview(user: Dict[str, Any], tab: str = "reg") -> str:
    owned = user.get("businesses") or {}
    lvls = user.get("biz_levels") or {}
    lines = ["🏢 <b>Бизнесы</b>", "━━━━━━━━━━━━━━━━━━━━"]

    if tab == "reg":
        lines.append(f"<b>🏪 Обычные бизнесы (лимит: до {MAX_REGULAR_BIZ_PER_USER} шт. каждого):</b>")
        for bid in STOREFRONT_BIZ_IDS:
            b = BUSINESSES[bid]
            cnt = int(owned.get(bid, 0))
            lvl = int(lvls.get(bid, 1))
            lines.append(
                f"{b['emoji']} <b>{b['name']}</b> — <b>{float(b['price_rub']):,.0f} ₽</b> · У вас: <b>{cnt}/{MAX_REGULAR_BIZ_PER_USER}</b> (ур. {lvl})\n<i>{b['desc']}</i>"
            )
    else:
        lines.append(
            "<b>👑 9 Лимитированных бизнесов (цикл 14 дней, аукцион в ₽, возврат 50%, бан 21 день):</b>"
        )
        lim_list = await db.get_limited_businesses_overview()
        for item in lim_list:
            owner_str = (
                f"<b>{html.escape(item['owner_name'])}</b> (ур. {item['level']}, осталось {_format_duration_short(item['cycle_left_sec'])})"
                if item.get("owner_id")
                else "<i>Свободен / На аукционе</i>"
            )
            lines.append(
                f"{item['emoji']} <b>{item['name']}</b> · Старт: <b>{item['price_rub']:,.0f} ₽</b>\n"
                f"   Владелец: {owner_str} · Казна: <b>{item['treasury_rub']:,.0f} ₽</b>"
            )

    return "\n".join(lines)


@dp.message(F.text == "🏢 Бизнесы")
async def cmd_businesses(message: Message, state: FSMContext) -> None:
    await state.clear()
    if not message.from_user:
        return
    user = await db.ensure_user(
        message.from_user.id, message.from_user.username or "", message.from_user.full_name or "Игрок"
    )
    rows: List[List[InlineKeyboardButton]] = []
    for bid in STOREFRONT_BIZ_IDS:
        b = BUSINESSES[bid]
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"🛒 {b['emoji']} {b['name']} ({float(b['price_rub']):,.0f} ₽)",
                    callback_data=f"biz:buy:{bid}",
                )
            ]
        )
    rows.extend(_biz_menu_kb("reg").inline_keyboard)
    await message.answer(
        await render_businesses_overview(user, "reg"), reply_markup=InlineKeyboardMarkup(inline_keyboard=rows)
    )


@dp.callback_query(F.data.startswith("biz:tab:"))
async def cb_biz_tab(call: CallbackQuery) -> None:
    if not call.from_user or not call.message:
        return
    tab = call.data.split(":", 2)[2]
    await call.answer()
    user = await db.ensure_user(
        call.from_user.id, call.from_user.username or "", call.from_user.full_name or "Игрок"
    )
    rows: List[List[InlineKeyboardButton]] = []
    if tab == "reg":
        for bid in STOREFRONT_BIZ_IDS:
            b = BUSINESSES[bid]
            rows.append(
                [
                    InlineKeyboardButton(
                        text=f"🛒 {b['emoji']} {b['name']} ({float(b['price_rub']):,.0f} ₽)",
                        callback_data=f"biz:buy:{bid}",
                    )
                ]
            )
    else:
        rows.append([InlineKeyboardButton(text="🏛 Перейти на Аукцион", callback_data="auc:refresh")])
    rows.extend(_biz_menu_kb(tab).inline_keyboard)
    await _safe_edit(
        call, await render_businesses_overview(user, tab), InlineKeyboardMarkup(inline_keyboard=rows)
    )


@dp.callback_query(F.data.startswith("biz:buy:"))
async def cb_biz_buy(call: CallbackQuery) -> None:
    if not call.from_user or not call.message:
        return
    biz_id = call.data.split(":", 2)[2]
    ok, msg = await db.buy_business(call.from_user.id, biz_id)
    user = await db.get_user(call.from_user.id)
    if user:
        rows: List[List[InlineKeyboardButton]] = []
        for bid in STOREFRONT_BIZ_IDS:
            b = BUSINESSES[bid]
            rows.append(
                [
                    InlineKeyboardButton(
                        text=f"🛒 {b['emoji']} {b['name']} ({float(b['price_rub']):,.0f} ₽)",
                        callback_data=f"biz:buy:{bid}",
                    )
                ]
            )
        rows.extend(_biz_menu_kb("reg").inline_keyboard)
        await _safe_edit(
            call,
            f"{msg}\n\n" + await render_businesses_overview(user, "reg"),
            InlineKeyboardMarkup(inline_keyboard=rows),
        )
    await call.answer("🏢 Куплено!" if ok else "❌ Ошибка", show_alert=not ok)


@dp.callback_query(F.data == "biz:claim_menu")
async def cb_biz_claim_menu(call: CallbackQuery) -> None:
    if not call.from_user or not call.message:
        return
    user = await db.ensure_user(
        call.from_user.id, call.from_user.username or "", call.from_user.full_name or "Игрок"
    )
    owned = user.get("businesses") or {}
    lim_owned = [bid for bid in LIMITED_BIZ_IDS if int(owned.get(bid, 0)) > 0]
    if not lim_owned:
        await call.answer("ℹ️ У вас нет лимитированных бизнесов с казной", show_alert=True)
        return
    rows = []
    for bid in lim_owned:
        b = BUSINESSES[bid]
        tr = await db.get_biz_treasury(bid)
        rows.append(
            [InlineKeyboardButton(text=f"💰 Собрать {b['name']} ({tr:,.0f} ₽)", callback_data=f"biz:claim_do:{bid}")]
        )
    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="biz:tab:lim")])
    await _safe_edit(
        call, "💰 <b>Казна лимитированных бизнесов:</b>", InlineKeyboardMarkup(inline_keyboard=rows)
    )
    await call.answer()


@dp.callback_query(F.data.startswith("biz:claim_do:"))
async def cb_biz_claim_do(call: CallbackQuery) -> None:
    if not call.from_user or not call.message:
        return
    biz_id = call.data.split(":", 2)[2]
    ok, msg = await db.claim_biz_treasury(call.from_user.id, biz_id)
    await call.answer(msg[:190], show_alert=not ok)
    await cb_biz_claim_menu(call)


@dp.callback_query(F.data == "biz:up_menu")
async def cb_biz_up_menu(call: CallbackQuery) -> None:
    if not call.from_user or not call.message:
        return
    user = await db.ensure_user(
        call.from_user.id, call.from_user.username or "", call.from_user.full_name or "Игрок"
    )
    owned = user.get("businesses") or {}
    lvls = user.get("biz_levels") or {}
    rows = []
    for bid, q in owned.items():
        if int(q) > 0 and bid in BUSINESSES:
            b = BUSINESSES[bid]
            cur_l = int(lvls.get(bid, 1))
            if cur_l < MAX_BIZ_UPGRADE_LEVEL:
                cost = round(float(b["price_rub"]) * 0.4 * cur_l, 2)
                rows.append(
                    [
                        InlineKeyboardButton(
                            text=f"📈 {b['name']} ({cur_l}->{cur_l+1} ур. · {cost:,.0f} ₽)",
                            callback_data=f"biz:up_do:{bid}",
                        )
                    ]
                )
    if not rows:
        await call.answer("ℹ️ Нет бизнесов для прокачки", show_alert=True)
        return
    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="biz:tab:reg")])
    await _safe_edit(
        call, "📈 <b>Выберите бизнес для прокачки:</b>", InlineKeyboardMarkup(inline_keyboard=rows)
    )
    await call.answer()


@dp.callback_query(F.data.startswith("biz:up_do:"))
async def cb_biz_up_do(call: CallbackQuery) -> None:
    if not call.from_user or not call.message:
        return
    biz_id = call.data.split(":", 2)[2]
    ok, msg = await db.upgrade_business(call.from_user.id, biz_id)
    await call.answer(msg[:190], show_alert=not ok)
    await cb_biz_up_menu(call)


# ==================== 10. КАЗИНО: БЛЭКДЖЕК И КОСТИ ====================


def _casino_home_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="🃏 Блэкджек", callback_data="cas:bj_menu"),
                InlineKeyboardButton(text="🎲 Кости (комната)", callback_data="cas:dice_menu"),
            ]
        ]
    )


def _bj_bet_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="💵 1 000 ₽", callback_data="bj:bet:1000"),
                InlineKeyboardButton(text="💵 5 000 ₽", callback_data="bj:bet:5000"),
                InlineKeyboardButton(text="💵 25 000 ₽", callback_data="bj:bet:25000"),
            ],
            [
                InlineKeyboardButton(text="✍️ Своя ставка", callback_data="bj:bet_custom"),
                InlineKeyboardButton(text="⬅️ В казино", callback_data="cas:home"),
            ],
        ]
    )


def _bj_turn_kb(can_double: bool = False) -> InlineKeyboardMarkup:
    row1 = [
        InlineKeyboardButton(text="🃏 Ещё", callback_data="bj:hit"),
        InlineKeyboardButton(text="✋ Хватит", callback_data="bj:stand"),
    ]
    rows = [row1]
    if can_double:
        rows.append([InlineKeyboardButton(text="⚡️ Удвоить (x2)", callback_data="bj:double")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _bj_again_kb(last_bet: float) -> InlineKeyboardMarkup:
    bet_str = f"{last_bet:g}"
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=f"🔁 Ещё ({last_bet:,.0f} ₽)", callback_data=f"bj:bet:{bet_str}")],
            [InlineKeyboardButton(text="💵 Другая ставка", callback_data="cas:bj_menu")],
        ]
    )


@dp.message(F.text == "🎰 Казино")
async def cmd_casino(message: Message, state: FSMContext) -> None:
    await state.clear()
    if not message.from_user:
        return
    user = await db.ensure_user(
        message.from_user.id, message.from_user.username or "", message.from_user.full_name or "Игрок"
    )
    await message.answer(
        f"🎰 <b>Казино</b> · Баланс: <b>{float(user['rub']):,.2f} ₽</b>\n"
        "Выберите игру:\n"
        "• 🃏 <b>Блэкджек</b> — игра против дилера до 21\n"
        "• 🎲 <b>Кости</b> — многопользовательская комната (2–5 игроков)",
        reply_markup=_casino_home_kb(),
    )


@dp.callback_query(F.data == "cas:home")
async def cb_cas_home(call: CallbackQuery) -> None:
    if not call.from_user or not call.message:
        return
    await call.answer()
    user = await db.ensure_user(
        call.from_user.id, call.from_user.username or "", call.from_user.full_name or "Игрок"
    )
    await _safe_edit(
        call,
        f"🎰 <b>Казино</b> · Баланс: <b>{float(user['rub']):,.2f} ₽</b>\nВыберите режим:",
        _casino_home_kb(),
    )


@dp.callback_query(F.data == "cas:bj_menu")
async def cb_bj_menu(call: CallbackQuery) -> None:
    if not call.from_user or not call.message:
        return
    await call.answer()
    user = await db.ensure_user(
        call.from_user.id, call.from_user.username or "", call.from_user.full_name or "Игрок"
    )
    await _safe_edit(
        call,
        f"🃏 <b>Блэкджек</b> · Баланс: <b>{float(user['rub']):,.2f} ₽</b>\nВыберите ставку:",
        _bj_bet_kb(),
    )


@dp.callback_query(F.data.startswith("bj:bet:"))
async def cb_bj_bet(call: CallbackQuery, state: FSMContext) -> None:
    if not call.from_user or not call.message:
        return
    bet_val = float(call.data.split(":", 2)[2])
    await state.update_data(bj_last_bet=bet_val)
    ok, text, meta = await db.start_blackjack_game(call.from_user.id, bet_val)
    if not ok or not meta:
        await call.answer(text[:190], show_alert=True)
        return
    await call.answer("🃏 Раздача!")
    if meta.get("finished"):
        await _safe_edit(call, text, _bj_again_kb(bet_val))
    else:
        await _safe_edit(call, text, _bj_turn_kb(can_double=bool(meta.get("can_double"))))


@dp.callback_query(F.data == "bj:bet_custom")
async def cb_bj_bet_custom(call: CallbackQuery, state: FSMContext) -> None:
    if not call.from_user or not call.message:
        return
    await call.answer()
    await state.set_state(UserFlows.bj_custom_bet)
    await call.message.answer(
        "✍️ Введите сумму ставки в рублях (например, <code>3500</code>) или <code>0</code> для отмены:"
    )


@dp.message(UserFlows.bj_custom_bet)
async def flow_bj_custom_bet(message: Message, state: FSMContext) -> None:
    if not message.from_user:
        return
    raw = (message.text or "").strip().replace(",", ".")
    if raw == "0":
        await state.clear()
        await message.answer("↩️ Отменено.", reply_markup=main_reply_keyboard())
        return
    try:
        bet_val = float(raw)
    except Exception:
        await message.answer("❌ Введите корректное число:")
        return
    if bet_val <= 0:
        await message.answer("❌ Ставка должна быть больше 0:")
        return

    await state.clear()
    await state.update_data(bj_last_bet=bet_val)
    ok, text, meta = await db.start_blackjack_game(message.from_user.id, bet_val)
    if not ok or not meta:
        await message.answer(text, reply_markup=main_reply_keyboard())
        return
    if meta.get("finished"):
        await message.answer(text, reply_markup=_bj_again_kb(bet_val))
    else:
        await message.answer(text, reply_markup=_bj_turn_kb(can_double=bool(meta.get("can_double"))))


@dp.callback_query(F.data == "bj:hit")
async def cb_bj_hit(call: CallbackQuery, state: FSMContext) -> None:
    if not call.from_user or not call.message:
        return
    ok, text, meta = await db.hit_blackjack_game(call.from_user.id)
    if not ok or not meta:
        await call.answer(text[:190], show_alert=True)
        return
    await call.answer()
    if meta.get("finished"):
        data = await state.get_data()
        last_bet = float(data.get("bj_last_bet") or 1000.0)
        await _safe_edit(call, text, _bj_again_kb(last_bet))
    else:
        await _safe_edit(call, text, _bj_turn_kb(can_double=False))


@dp.callback_query(F.data == "bj:stand")
async def cb_bj_stand(call: CallbackQuery, state: FSMContext) -> None:
    if not call.from_user or not call.message:
        return
    ok, text, meta = await db.stand_blackjack_game(call.from_user.id)
    if not ok or not meta:
        await call.answer(text[:190], show_alert=True)
        return
    await call.answer()
    data = await state.get_data()
    last_bet = float(data.get("bj_last_bet") or 1000.0)
    await _safe_edit(call, text, _bj_again_kb(last_bet))


@dp.callback_query(F.data == "bj:double")
async def cb_bj_double(call: CallbackQuery, state: FSMContext) -> None:
    if not call.from_user or not call.message:
        return
    ok, text, meta = await db.double_blackjack_game(call.from_user.id)
    if not ok or not meta:
        await call.answer(text[:190], show_alert=True)
        return
    await call.answer("⚡️ Ставка удвоена!")
    data = await state.get_data()
    last_bet = float(data.get("bj_last_bet") or 1000.0)
    await _safe_edit(call, text, _bj_again_kb(last_bet))


@dp.callback_query(F.data == "cas:dice_menu")
async def cb_dice_menu(call: CallbackQuery) -> None:
    if not call.from_user or not call.message:
        return
    await call.answer()
    pool = await db.get_pool()
    async with pool.acquire() as conn:
        rooms = await conn.fetch("SELECT * FROM dice_rooms WHERE status = 'open' ORDER BY room_id DESC LIMIT 8")

    lines = ["🎲 <b>Комнаты игры в Кости</b>", "━━━━━━━━━━━━━━━━━━━━"]
    rows: List[List[InlineKeyboardButton]] = [
        [InlineKeyboardButton(text="➕ Создать комнату", callback_data="dice:create_prompt")]
    ]
    if not rooms:
        lines.append("Открытых комнат пока нет — создайте первую!")
    else:
        for r in rooms:
            try:
                p_list = (
                    json.loads(r["players_json"])
                    if isinstance(r["players_json"], str)
                    else (r["players_json"] or [])
                )
            except Exception:
                p_list = []
            rid = int(r["room_id"])
            lines.append(
                f"• <b>#{rid}</b> — ставка <b>{float(r['bet_rub']):,.0f} ₽</b> ({len(p_list)}/{r['max_seats']} игроков)"
            )
            rows.append(
                [
                    InlineKeyboardButton(
                        text=f"🎲 Войти #{rid} ({float(r['bet_rub']):,.0f} ₽)", callback_data=f"dice:join:{rid}"
                    )
                ]
            )
            if len(p_list) >= 2:
                rows.append(
                    [
                        InlineKeyboardButton(
                            text=f"▶️ Завершить досрочно #{rid}", callback_data=f"dice:finish:{rid}"
                        )
                    ]
                )

    rows.append([InlineKeyboardButton(text="⬅️ В казино", callback_data="cas:home")])
    await _safe_edit(call, "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows))


@dp.callback_query(F.data == "dice:create_prompt")
async def cb_dice_create_prompt(call: CallbackQuery, state: FSMContext) -> None:
    if not call.from_user or not call.message:
        return
    await call.answer()
    await state.set_state(UserFlows.dice_create_params)
    await call.message.answer(
        "🎲 Введите <b>ставку (₽)</b> и <b>число мест (2–5)</b> через пробел.\n"
        "Пример: <code>5000 3</code> (или <code>0</code> для отмены):"
    )


@dp.message(UserFlows.dice_create_params)
async def flow_dice_create(message: Message, state: FSMContext) -> None:
    if not message.from_user:
        return
    raw = (message.text or "").strip().replace(",", ".")
    if raw == "0":
        await state.clear()
        await message.answer("↩️ Отменено.", reply_markup=main_reply_keyboard())
        return
    parts = raw.split()
    if len(parts) < 2:
        await message.answer(
            "❌ Введите два числа через пробел: <code>ставка места</code> (например, <code>3000 2</code>):"
        )
        return
    try:
        bet = float(parts[0])
        seats = int(float(parts[1]))
    except Exception:
        await message.answer("❌ Некорректный ввод. Попробуйте снова:")
        return

    await state.clear()
    ok, msg, _ = await db.create_dice_room(message.from_user.id, bet_rub=bet, max_seats=seats)
    await message.answer(msg, reply_markup=main_reply_keyboard())


@dp.callback_query(F.data.startswith("dice:join:"))
async def cb_dice_join(call: CallbackQuery) -> None:
    if not call.from_user or not call.message:
        return
    rid = int(call.data.split(":", 2)[2])
    ok, msg, settled = await db.join_dice_room(call.from_user.id, rid)
    if not ok:
        await call.answer(msg[:190], show_alert=True)
        return
    await call.answer("🎲 Вы в комнате!")
    if settled:
        summary_text, pids = settled
        for pid in pids:
            await db.record_quest_progress(pid, "dice_wins", amount=1)
        await call.message.answer(summary_text)
    else:
        await call.message.answer(msg)
    await cb_dice_menu(call)


@dp.callback_query(F.data.startswith("dice:finish:"))
async def cb_dice_finish(call: CallbackQuery) -> None:
    if not call.from_user or not call.message:
        return
    rid = int(call.data.split(":", 2)[2])
    ok, msg, pids = await db.finish_dice_room(rid, call.from_user.id)
    if not ok:
        await call.answer(msg[:190], show_alert=True)
        return
    await call.answer("🎲 Раунд завершён!")
    for pid in pids:
        await db.record_quest_progress(pid, "dice_wins", amount=1)
    await call.message.answer(msg)
    await cb_dice_menu(call)


# ==================== 11. БАНК ====================


def _bank_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="📥 Вклад", callback_data="bank:dep"),
                InlineKeyboardButton(text="📤 Снять", callback_data="bank:wd"),
                InlineKeyboardButton(text="💸 Перевод", callback_data="prof:transfer"),
            ],
            [InlineKeyboardButton(text="🔄 Обновить", callback_data="bank:refresh")],
        ]
    )


async def render_bank_text(user: Dict[str, Any]) -> str:
    has_pass = bool(user.get("has_pass"))
    rate_pct = BANK_INTEREST_RATE * 100.0 * (1.15 if has_pass else 1.0)
    period_h = int(BANK_PERIOD_SEC // 3600)
    return (
        "🏦 <b>Центральный Банк</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"💵 Наличные: <b>{float(user['rub']):,.2f} ₽</b> · <b>{float(user['usd']):,.2f} $</b>\n"
        f"🏦 Вклад: <b>{float(user['bank_rub']):,.2f} ₽</b>\n"
        f"📈 Ставка: <b>{rate_pct:g}%</b> каждые <b>{period_h} ч.</b>\n"
        f"🧾 Комиссии: вклад <b>{BANK_DEPOSIT_FEE * 100:g}%</b> · снятие/перевод <b>{BANK_WITHDRAW_FEE * 100:g}%</b>"
    )


@dp.message(F.text == "🏦 Банк")
async def cmd_bank(message: Message, state: FSMContext) -> None:
    await state.clear()
    if not message.from_user:
        return
    await db.ensure_user(
        message.from_user.id, message.from_user.username or "", message.from_user.full_name or "Игрок"
    )
    _, accrued = await db.accrue_bank_interest(message.from_user.id)
    fresh = await db.get_user(message.from_user.id)
    prefix = f"📈 Начислены проценты по вкладу: <b>+{accrued:,.2f} ₽</b>\n\n" if accrued > 0 else ""
    if fresh:
        await message.answer(prefix + await render_bank_text(fresh), reply_markup=_bank_kb())


@dp.callback_query(F.data == "bank:refresh")
async def cb_bank_refresh(call: CallbackQuery) -> None:
    if not call.from_user or not call.message:
        return
    _, accrued = await db.accrue_bank_interest(call.from_user.id)
    fresh = await db.get_user(call.from_user.id)
    if fresh:
        prefix = f"📈 Начислены проценты по вкладу: <b>+{accrued:,.2f} ₽</b>\n\n" if accrued > 0 else ""
        await _safe_edit(call, prefix + await render_bank_text(fresh), _bank_kb())
    await call.answer("🔄 Обновлено")


@dp.callback_query(F.data == "bank:dep")
async def cb_bank_dep(call: CallbackQuery, state: FSMContext) -> None:
    if not call.from_user or not call.message:
        return
    await call.answer()
    await state.set_state(UserFlows.bank_deposit)
    await call.message.answer(
        f"📥 Введите сумму вклада в рублях (комиссия <b>{BANK_DEPOSIT_FEE * 100:g}%</b>) или <code>0</code> для отмены:"
    )


@dp.message(UserFlows.bank_deposit)
async def flow_bank_dep(message: Message, state: FSMContext) -> None:
    if not message.from_user:
        return
    raw = (message.text or "").strip().replace(",", ".")
    if raw == "0":
        await state.clear()
        await message.answer("↩️ Отменено.", reply_markup=main_reply_keyboard())
        return
    try:
        amt = float(raw)
    except Exception:
        await message.answer("❌ Введите число:")
        return
    if amt <= 0:
        await message.answer("❌ Сумма должна быть больше 0:")
        return

    await state.clear()
    fee = round(amt * BANK_DEPOSIT_FEE, 2)
    net = round(amt - fee, 2)
    ok, err = await db.adjust_balance(message.from_user.id, rub_delta=-amt)
    if not ok:
        await message.answer(err, reply_markup=main_reply_keyboard())
        return
    if fee > 0:
        await db.add_biz_treasury("biz_bank", fee)

    pool = await db.get_pool()
    now = time.time()
    async with pool.acquire() as conn:
        await conn.execute(
            """
            UPDATE users
            SET bank_rub = bank_rub + $2,
                last_bank_ts = CASE WHEN last_bank_ts <= 0 THEN $3 ELSE last_bank_ts END
            WHERE user_id = $1
            """,
            message.from_user.id,
            net,
            now,
        )
    await message.answer(
        f"✅ Вложено <b>{amt:,.2f} ₽</b> (комиссия {fee:,.2f} ₽, на вклад зачислено <b>{net:,.2f} ₽</b>).",
        reply_markup=main_reply_keyboard(),
    )


@dp.callback_query(F.data == "bank:wd")
async def cb_bank_wd(call: CallbackQuery, state: FSMContext) -> None:
    if not call.from_user or not call.message:
        return
    await call.answer()
    await state.set_state(UserFlows.bank_withdraw)
    await call.message.answer(
        f"📤 Введите сумму снятия со вклада в рублях (комиссия <b>{BANK_WITHDRAW_FEE * 100:g}%</b>) или <code>0</code> для отмены:"
    )


@dp.message(UserFlows.bank_withdraw)
async def flow_bank_wd(message: Message, state: FSMContext) -> None:
    if not message.from_user:
        return
    raw = (message.text or "").strip().replace(",", ".")
    if raw == "0":
        await state.clear()
        await message.answer("↩️ Отменено.", reply_markup=main_reply_keyboard())
        return
    try:
        amt = float(raw)
    except Exception:
        await message.answer("❌ Введите число:")
        return
    if amt <= 0:
        await message.answer("❌ Сумма должна быть больше 0:")
        return

    await state.clear()
    await db.accrue_bank_interest(message.from_user.id)
    pool = await db.get_pool()
    async with pool.acquire() as conn:
        async with conn.transaction():
            row = await conn.fetchrow("SELECT bank_rub FROM users WHERE user_id = $1 FOR UPDATE", message.from_user.id)
            if not row or float(row["bank_rub"] or 0.0) < amt:
                await message.answer("❌ Недостаточно средств на вкладе.", reply_markup=main_reply_keyboard())
                return
            fee = round(amt * BANK_WITHDRAW_FEE, 2)
            payout = round(amt - fee, 2)
            await conn.execute(
                "UPDATE users SET bank_rub = bank_rub - $2 WHERE user_id = $1", message.from_user.id, round(amt, 2)
            )
            if fee > 0:
                await conn.execute(
                    "UPDATE limited_businesses SET treasury_rub = treasury_rub + $2 WHERE biz_id = 'biz_bank'", fee
                )

    await db.adjust_balance(message.from_user.id, rub_delta=payout)
    await message.answer(
        f"✅ Снято <b>{amt:,.2f} ₽</b> (комиссия {fee:,.2f} ₽, получено наличными <b>{payout:,.2f} ₽</b>).",
        reply_markup=main_reply_keyboard(),
    )


# ==================== 12. КВЕСТЫ (/quests) И РЕЙТИНГИ ====================


async def render_quests_text(user_id: int) -> tuple[str, InlineKeyboardMarkup]:
    quests = await db.get_or_refresh_quests(user_id)
    lines = ["🎯 <b>Ежедневные квесты</b>", "━━━━━━━━━━━━━━━━━━━━"]
    rows: List[List[InlineKeyboardButton]] = []
    for q in quests:
        prog = int(q["progress"])
        targ = int(q["target"])
        claimed = bool(q["claimed"])
        status_icon = "✅" if claimed else ("🎁" if prog >= targ else "⏳")
        lines.append(
            f"{status_icon} <b>{html.escape(q['title'])}</b> ({prog}/{targ})\n"
            f"   <i>{html.escape(q['desc'])}</i> · Награда: +{q['reward_rub']:,.0f} ₽, +{q['reward_shards']} осколков, +{q['reward_xp']} XP"
        )
        if not claimed and prog >= targ:
            rows.append(
                [InlineKeyboardButton(text=f"🎁 Забрать: {q['title']}", callback_data=f"quest:claim:{q['code']}")]
            )
    rows.append(
        [
            InlineKeyboardButton(text="🔄 Обновить", callback_data="prof:quests"),
            InlineKeyboardButton(text="⬅️ В профиль", callback_data="prof:refresh"),
        ]
    )
    return "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows)


@dp.message(Command("quests"))
async def cmd_quests(message: Message) -> None:
    if not message.from_user:
        return
    await db.ensure_user(
        message.from_user.id, message.from_user.username or "", message.from_user.full_name or "Игрок"
    )
    text, kb = await render_quests_text(message.from_user.id)
    await message.answer(text, reply_markup=kb)


@dp.callback_query(F.data == "prof:quests")
async def cb_prof_quests(call: CallbackQuery) -> None:
    if not call.from_user or not call.message:
        return
    await call.answer()
    text, kb = await render_quests_text(call.from_user.id)
    await _safe_edit(call, text, kb)


@dp.callback_query(F.data.startswith("quest:claim:"))
async def cb_quest_claim(call: CallbackQuery) -> None:
    if not call.from_user or not call.message:
        return
    code = call.data.split(":", 2)[2]
    ok, msg = await db.claim_quest_reward(call.from_user.id, code)
    await call.answer(msg[:190], show_alert=not ok)
    text, kb = await render_quests_text(call.from_user.id)
    await _safe_edit(call, f"{msg}\n\n" + text, kb)


def _ratings_kb(active_mode: str = "cups") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="• 🏆 Кубки •" if active_mode == "cups" else "🏆 Кубки", callback_data="top:cups"
                ),
                InlineKeyboardButton(
                    text="• 💎 Заработок •" if active_mode == "earned" else "💎 Заработок",
                    callback_data="top:earned",
                ),
                InlineKeyboardButton(
                    text="• 📈 Уровень •" if active_mode == "level" else "📈 Уровень",
                    callback_data="top:level",
                ),
            ]
        ]
    )


async def render_top_text(mode: str = "cups") -> str:
    users = await db.get_all_users()
    enriched: List[Dict[str, Any]] = []
    for u in users:
        cups = await db.calculate_cups(u)
        enriched.append({**u, "_cups": cups})

    if mode == "earned":
        enriched.sort(key=lambda x: float(x.get("earned_rub") or 0.0), reverse=True)
        title = "💎 <b>Топ игроков по заработку (₽)</b>"
        fmt_val = lambda x: f"<b>{float(x.get('earned_rub') or 0.0):,.0f} ₽</b>"
    elif mode == "level":
        enriched.sort(key=lambda x: (int(x.get("level") or 1), int(x.get("xp") or 0)), reverse=True)
        title = "📈 <b>Топ игроков по уровню</b>"
        fmt_val = lambda x: f"<b>{int(x.get('level') or 1)} ур.</b> ({int(x.get('xp') or 0)} XP)"
    else:
        enriched.sort(key=lambda x: int(x.get("_cups") or 0), reverse=True)
        title = "🏆 <b>Топ игроков по кубкам</b>"
        fmt_val = lambda x: f"<b>{int(x.get('_cups') or 0)} 🏆</b>"

    medals = ["🥇", "🥈", "🥉"]
    lines = [title, "━━━━━━━━━━━━━━━━━━━━"]
    for idx, u in enumerate(enriched[:10]):
        prefix = medals[idx] if idx < 3 else f"<b>{idx + 1}.</b>"
        lines.append(f"{prefix} {html.escape(str(u.get('full_name') or 'Игрок'))} — {fmt_val(u)}")
    if len(lines) == 2:
        lines.append("Пока нет игроков в рейтинге.")
    return "\n".join(lines)


@dp.message(F.text == "🏆 Рейтинги")
async def cmd_ratings(message: Message, state: FSMContext) -> None:
    await state.clear()
    if not message.from_user:
        return
    await db.ensure_user(
        message.from_user.id, message.from_user.username or "", message.from_user.full_name or "Игрок"
    )
    await message.answer(await render_top_text("cups"), reply_markup=_ratings_kb("cups"))


@dp.callback_query(F.data.startswith("top:"))
async def cb_top_switch(call: CallbackQuery) -> None:
    if not call.message:
        return
    mode = call.data.split(":", 1)[1]
    await call.answer()
    await _safe_edit(call, await render_top_text(mode), _ratings_kb(mode))


# ==================== 13. ГАЙДЫ ====================


def _guides_kb(active_topic: str = "work") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="• 💼 Работы •" if active_topic == "work" else "💼 Работы",
                    callback_data="guide:work",
                ),
                InlineKeyboardButton(
                    text="• 🔨 Крафт •" if active_topic == "craft" else "🔨 Крафт",
                    callback_data="guide:craft",
                ),
            ],
            [
                InlineKeyboardButton(
                    text="• 🏢 Бизнесы •" if active_topic == "biz" else "🏢 Бизнесы",
                    callback_data="guide:biz",
                ),
                InlineKeyboardButton(
                    text="• 🎰 Экономика •" if active_topic == "eco" else "🎰 Экономика",
                    callback_data="guide:eco",
                ),
            ],
        ]
    )


def render_guide_text(topic: str = "work") -> str:
    if topic == "craft":
        return (
            "📖 <b>Гайд — Крафт и редкости</b>\n"
            "• 9 профессий имеют свои рецепты ресурсов из смен, паков и ежедневного бонуса.\n"
            f"• Шанс «ничего»: <b>{CRAFT_NOTHING_CHANCE_PCT:g}%</b> (с пропуском — <b>{CRAFT_PASS_NOTHING_CHANCE_PCT:g}%</b>).\n"
            f"• Мифический предмет: <b>{MYTHIC_DROP_CHANCE_PCT}%</b> — даёт <b>x2 к оплате профессии</b> и <b>0 сек. КД смены</b>.\n"
            "• Ненужные крафт-предметы можно продать скупщику, сдать в аренду или разобрать в осколки кейсов."
        )
    if topic == "biz":
        return (
            "📖 <b>Гайд — Лимитированные бизнесы и аукцион</b>\n"
            "• В игре 9 лимитированных бизнесов — они разыгрываются на аукционе в рублях (₽).\n"
            "• Цикл владения длится <b>14 дней</b>: прибыль копится в казне (можно забирать в любое время).\n"
            "• Через 14 дней бизнес возвращается на аукцион, бывшему владельцу возвращается <b>50% ставки</b> + остаток казны, а на этот же бизнес для него включается антимонопольный бан на <b>21 день</b>."
        )
    if topic == "eco":
        return (
            "📖 <b>Гайд — Казино, банк и пропуск</b>\n"
            f"• Ежедневный бонус: <b>10 000 ₽ + 3 шт.</b> рандомного ресурса (с пропуском — <b>20 000 ₽ + 6 шт.</b>).\n"
            f"• Доллары ($) зарабатываются на работе хакера (шанс 5%, 5–20 $) или покупаются за Telegram Stars.\n"
            f"• Месячный пропуск за <b>{MONTH_PASS_PRICE_USD:,.0f} $</b> усиливает бонус, повышает ставку вклада (+15%) и даёт +25% к ЗП/XP."
        )
    return (
        "📖 <b>Гайд — Работы и бонусы</b>\n"
        "• Базовые работы расходуют ⚡️ энергию, продвинутые — 💧 выносливость.\n"
        "• Итоговая оплата и скорость смен растут от крафт-предметов (включая арендованные), авто, недвижимости и обычных бизнесов."
    )


@dp.message(F.text == "📖 Гайды")
async def cmd_guides(message: Message, state: FSMContext) -> None:
    await state.clear()
    if not message.from_user:
        return
    await db.ensure_user(
        message.from_user.id, message.from_user.username or "", message.from_user.full_name or "Игрок"
    )
    await message.answer(render_guide_text("work"), reply_markup=_guides_kb("work"))


@dp.callback_query(F.data.startswith("guide:"))
async def cb_guide_topic(call: CallbackQuery) -> None:
    if not call.message:
        return
    topic = call.data.split(":", 1)[1]
    await call.answer()
    await _safe_edit(call, render_guide_text(topic), _guides_kb(topic))


# ==================== 14. ФОНОВЫЕ ЗАДАЧИ И HTTP HEALTH-СЕРВЕР ====================


async def _background_worker(bot: Bot) -> None:
    while True:
        await asyncio.sleep(60)
        try:
            await db.process_expired_rentals()
        except Exception as exc:
            logger.exception("Ошибка при обработке истекших аренд: %s", exc)

        try:
            auc_notes = await db.settle_expired_auctions()
            for n in auc_notes:
                try:
                    await bot.send_message(chat_id=int(n["user_id"]), text=n["text"])
                except Exception:
                    pass
        except Exception as exc:
            logger.exception("Ошибка при завершении аукционов: %s", exc)

        try:
            biz_notes = await db.process_daily_bank_treasury()
            for n in biz_notes:
                try:
                    await bot.send_message(chat_id=int(n["user_id"]), text=n["text"])
                except Exception:
                    pass
        except Exception as exc:
            logger.exception("Ошибка при начислении/цикле бизнесов: %s", exc)


async def _start_web_server() -> web.AppRunner:
    port = int(os.getenv("PORT") or "8080")
    app = web.Application()

    async def health_handler(_request: web.Request) -> web.Response:
        return web.Response(text="OK", status=200)

    app.router.add_get("/", health_handler)
    app.router.add_get("/health", health_handler)

    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, host="0.0.0.0", port=port)
    await site.start()
    logger.info("HTTP health-сервер запущен на порту %s", port)
    return runner


async def main() -> None:
    bot = Bot(
        token=BOT_TOKEN,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    await db.init()
    runner = await _start_web_server()
    worker_task = asyncio.create_task(_background_worker(bot))

    try:
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
    finally:
        worker_task.cancel()
        with asyncio.suppress(asyncio.CancelledError):
            await worker_task
        await runner.cleanup()
        await db.close()
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
