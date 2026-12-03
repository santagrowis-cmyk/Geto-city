import asyncio
import html
import logging
import os
import random
import time
from typing import Any, Dict, List, Optional, Tuple

from aiogram import Bot, Dispatcher, F, Router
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
    AUCTION_DURATION_SEC,
    AUCTION_MIN_OUTBID_MULT,
    BANK_DEPOSIT_FEE,
    BANK_INTEREST_RATE,
    BANK_PERIOD_SEC,
    BANK_WITHDRAW_FEE,
    BJ_LOSS_TREASURY_RATE,
    BJ_WIN_TREASURY_RATE,
    BUSINESSES,
    CARS,
    CASES,
    CRAFTABLE_JOBS,
    CRAFT_GRID_PATTERN,
    Database,
    DICE_TREASURY_RATE,
    ELITE_CASE_PRICE_USD,
    HOUSES,
    JOBS,
    JOB_CRAFT_NAMES,
    JOB_CRAFT_RECIPES,
    JOB_CRAFT_SELL_RUB,
    LEVEL_XP_THRESHOLDS,
    LIMITED_BIZ_IDS,
    MAIN_MENU_LAYOUT,
    MARKET_FEE_RATE,
    MARKET_MAX_LOTS,
    MAX_ASSET_UPGRADE_LEVEL,
    MAX_BIZ_UPGRADE_LEVEL,
    MAX_HOUSES_TOTAL,
    MAX_LEVEL,
    MONTH_PASS_DURATION_SEC,
    MONTH_PASS_PRICE_USD,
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

ADMIN_IDS = {
    int(x.strip())
    for x in (os.getenv("ADMIN_IDS") or "").split(",")
    if x.strip().isdigit()
}

# Пакеты пополнения $ через Telegram Stars
STARS_PACKAGES: Dict[str, Dict[str, Any]] = {
    "stars_50": {"id": "stars_50", "usd": 50.0, "stars": 50, "title": "Пакет 50 $"},
    "stars_150": {"id": "stars_150", "usd": 150.0, "stars": 140, "title": "Пакет 150 $"},
    "stars_300": {"id": "stars_300", "usd": 300.0, "stars": 270, "title": "Пакет 300 $"},
    "stars_750": {"id": "stars_750", "usd": 750.0, "stars": 650, "title": "Пакет 750 $"},
}

db = Database()
router = Router()

# Активные партии Блэкджека в оперативной памяти
ACTIVE_BJ_GAMES: Dict[int, Dict[str, Any]] = {}


class InputStates(StatesGroup):
    bank_deposit = State()
    bank_withdraw = State()
    exchange_to_usd = State()
    exchange_to_rub = State()
    transfer_input = State()
    market_sell_qty = State()
    market_sell_price = State()
    rental_rate = State()
    rental_hours = State()
    auction_min_price = State()
    auction_bid = State()
    dice_bet = State()
    dice_seats = State()
    bj_bet = State()


# ==================== ВСПОМОГАТЕЛЬНЫЕ ФУНКЦИИ ====================


def main_reply_keyboard() -> ReplyKeyboardMarkup:
    rows = [[KeyboardButton(text=label) for label in row] for row in MAIN_MENU_LAYOUT]
    rows.append(
        [
            KeyboardButton(text="📦 Кейсы"),
            KeyboardButton(text="🎯 Квесты"),
            KeyboardButton(text="🎁 Бонус"),
        ]
    )
    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True)


def back_row(target_cb: str = "nav:menu", text: str = "⬅️ Назад") -> List[InlineKeyboardButton]:
    return [InlineKeyboardButton(text=text, callback_data=target_cb)]


def _fmt_rub(val: float) -> str:
    return f"{float(val):,.2f} ₽"


def _fmt_usd(val: float) -> str:
    return f"{float(val):,.2f} $"


def _fmt_duration(seconds: float) -> str:
    sec = max(0, int(seconds))
    h = sec // 3600
    m = (sec % 3600) // 60
    s = sec % 60
    if h > 0:
        return f"{h}ч {m}м"
    if m > 0:
        return f"{m}м {s}с"
    return f"{s}с"


def _progress_bar(cur: int, maximum: int, width: int = 10) -> str:
    if maximum <= 0:
        return "▱" * width
    ratio = max(0.0, min(1.0, float(cur) / float(maximum)))
    filled = int(round(ratio * width))
    return "▰" * filled + "▱" * (width - filled)


def _user_mention(user: Dict[str, Any]) -> str:
    name = html.escape(str(user.get("full_name") or "Игрок"))
    uname = str(user.get("username") or "").strip().lstrip("@")
    if uname:
        return f"<b>{name}</b> (@{html.escape(uname)})"
    return f"<b>{name}</b>"


def _draw_card() -> int:
    val = random.randint(2, 11)
    return 10 if val == 11 and random.random() < 0.65 else val


def _bj_score(cards: List[int]) -> int:
    total = sum(cards)
    aces = cards.count(11)
    while total > 21 and aces > 0:
        total -= 10
        aces -= 1
    return total


# ==================== ПРОФИЛЬ И ГЛАВНОЕ МЕНЮ ====================


async def render_profile_text(user: Dict[str, Any]) -> str:
    now = time.time()
    lvl = int(user["level"])
    xp = int(user["xp"])
    cur_lvl_xp = LEVEL_XP_THRESHOLDS.get(lvl, 0)
    next_lvl_xp = LEVEL_XP_THRESHOLDS.get(min(MAX_LEVEL, lvl + 1), LEVEL_XP_THRESHOLDS[MAX_LEVEL])
    xp_bar = _progress_bar(max(0, xp - cur_lvl_xp), max(1, next_lvl_xp - cur_lvl_xp), 10)

    cups = await db.calculate_cups(user)
    if user.get("has_pass"):
        rem_pass = _fmt_duration(float(user["pass_until"]) - now)
        pass_status = f"✅ Активен ({rem_pass})"
    else:
        pass_status = "❌ Нет"

    shards = int(user.get("case_shards") or 0)
    cd_charges = int(user.get("cd_boost_charges") or 0)
    cd_mult = float(user.get("cd_boost_mult") or 1.0)
    auto_pity = int(user.get("auto_pity") or 0)
    house_pity = int(user.get("house_pity") or 0)

    lines = [
        f"👤 <b>Профиль — {_user_mention(user)}</b>",
        f"🆔 ID: <code>{user['user_id']}</code> · Статус: <b>{html.escape(str(user.get('status') or '🌱 Новичок'))}</b>",
        f"📊 Уровень: <b>{lvl}/{MAX_LEVEL}</b> [{xp_bar}] <b>{xp}/{next_lvl_xp} XP</b>",
        f"🏆 Кубки: <b>{cups}</b> · 🎟 Пропуск: <b>{pass_status}</b>",
        "",
        f"💵 Наличные: <b>{_fmt_rub(user['rub'])}</b> · <b>{_fmt_usd(user['usd'])}</b>",
        f"🏦 В банке: <b>{_fmt_rub(user['bank_rub'])}</b> · Всего заработано: <b>{_fmt_rub(user['earned_rub'])}</b>",
        "",
        f"❤️ HP: <b>{user['hp']}/{user['max_hp']}</b> [{_progress_bar(user['hp'], user['max_hp'], 8)}]",
        f"⚡️ Энергия: <b>{user['energy']}/{user['max_energy']}</b> · 💧 Выносливость: <b>{user['stamina']}/{user['max_stamina']}</b>",
        f"🧩 Осколки кейсов: <b>{shards}</b> · 🛡 Гарант: Авто <b>{auto_pity}/{PITY_GUARANTEE_EVERY}</b> | Дома <b>{house_pity}/{PITY_GUARANTEE_EVERY}</b>",
    ]

    if cd_charges > 0:
        cut_pct = int(round((1.0 - cd_mult) * 100))
        lines.append(f"⏩ Ускоритель КД: <b>{cd_charges} смены</b> (-{cut_pct}% к времени)")

    cases = user.get("cases") or {}
    c_parts = [f"{CASES[cid]['emoji']} {CASES[cid]['name']} x{cnt}" for cid, cnt in cases.items() if cid in CASES and cnt > 0]
    if c_parts:
        lines.append("📦 Кейсы в наличии: " + ", ".join(c_parts))

    cars = user.get("cars") or []
    houses = user.get("houses") or {}
    biz_cnt = sum(int(v) for v in (user.get("businesses") or {}).values())
    lines.append(f"🚗 Авто: <b>{len(cars)}</b> · 🏠 Домов: <b>{sum(houses.values())}/{MAX_HOUSES_TOTAL}</b> · 🏢 Бизнесов: <b>{biz_cnt}</b>")
    return "\n".join(lines)


def profile_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="🚘 Гараж и тюнинг", callback_data="garage:main"),
                InlineKeyboardButton(text="🏠 Жильё и тюнинг", callback_data="houses:main"),
            ],
            [
                InlineKeyboardButton(text="🎒 Инвентарь", callback_data="inv:main"),
                InlineKeyboardButton(text="📦 Кейсы", callback_data="cases:main"),
            ],
            [
                InlineKeyboardButton(text="🎯 Квесты", callback_data="quests:main"),
                InlineKeyboardButton(text="🎁 Бонус", callback_data="bonus:claim"),
            ],
            [
                InlineKeyboardButton(text="💸 Перевод игроку", callback_data="transfer:start"),
                InlineKeyboardButton(text="🔄 Обновить", callback_data="nav:menu"),
            ],
        ]
    )


@router.message(CommandStart())
@router.message(Command("menu"))
@router.message(Command("profile"))
@router.message(F.text == "👤 Профиль")
async def cmd_start_profile(message: Message, state: FSMContext) -> None:
    await state.clear()
    u = await db.ensure_user(
        message.from_user.id,
        username=message.from_user.username or "",
        full_name=message.from_user.full_name or "Игрок",
    )
    await message.answer("Меню готово к работе.", reply_markup=main_reply_keyboard())
    await message.answer(await render_profile_text(u), reply_markup=profile_keyboard())


@router.callback_query(F.data == "nav:menu")
async def cb_nav_menu(cb: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    u = await db.ensure_user(cb.from_user.id, cb.from_user.username or "", cb.from_user.full_name or "Игрок")
    await cb.message.edit_text(await render_profile_text(u), reply_markup=profile_keyboard())
    await cb.answer()


# ==================== ЕЖЕДНЕВНЫЙ БОНУС И ПЕРЕВОДЫ ====================


@router.message(Command("bonus"))
@router.message(F.text == "🎁 Бонус")
async def cmd_bonus(message: Message) -> None:
    await db.ensure_user(message.from_user.id, message.from_user.username or "", message.from_user.full_name or "Игрок")
    ok, text, _ = await db.claim_daily_bonus(message.from_user.id)
    await message.answer(text, reply_markup=profile_keyboard() if ok else None)


@router.callback_query(F.data == "bonus:claim")
async def cb_bonus_claim(cb: CallbackQuery) -> None:
    await db.ensure_user(cb.from_user.id, cb.from_user.username or "", cb.from_user.full_name or "Игрок")
    ok, text, _ = await db.claim_daily_bonus(cb.from_user.id)
    await cb.answer(text[:180], show_alert=not ok)
    if ok:
        u = await db.get_user(cb.from_user.id)
        if u:
            await cb.message.edit_text(f"{text}\n\n" + await render_profile_text(u), reply_markup=profile_keyboard())


@router.callback_query(F.data == "transfer:start")
async def cb_transfer_start(cb: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(InputStates.transfer_input)
    await cb.message.edit_text(
        "💸 <b>Перевод средств игроку</b>\n\n"
        "Отправьте одним сообщением: <code>@username_или_ID сумма [RUB|USD]</code>\n"
        "Примеры:\n"
        "• <code>@ivan 25000 RUB</code>\n"
        "• <code>123456789 50 USD</code>\n\n"
        f"<i>Комиссия на переводы в ₽: {BANK_DEPOSIT_FEE*100:.0f}% (идёт в казну Центрального Банка). Переводы в $ — без комиссии.</i>",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[back_row("nav:menu")]),
    )
    await cb.answer()


@router.message(InputStates.transfer_input)
async def state_transfer_input(message: Message, state: FSMContext) -> None:
    parts = (message.text or "").strip().split()
    if len(parts) < 2:
        await message.answer("❌ Укажите получателя и сумму: <code>@username_или_ID сумма [RUB|USD]</code>")
        return
    target = parts[0]
    try:
        amount = float(parts[1].replace(",", "."))
    except ValueError:
        await message.answer("❌ Некорректная сумма.")
        return
    curr = parts[2].upper() if len(parts) >= 3 else "RUB"
    await state.clear()

    sender_u = await db.ensure_user(message.from_user.id, message.from_user.username or "", message.from_user.full_name or "Игрок")
    ok, msg, info = await db.transfer_funds(
        sender_id=message.from_user.id,
        recipient_target=target,
        amount=amount,
        currency=curr,
        fee_rate=BANK_DEPOSIT_FEE if curr == "RUB" else 0.0,
        treasury_biz_id="biz_bank",
    )
    await message.answer(msg, reply_markup=main_reply_keyboard())
    if ok and info:
        try:
            await message.bot.send_message(
                int(info["recipient_id"]),
                f"📩 Вам поступил перевод <b>+{info['payout']:,.2f} {info['symbol']}</b> от {_user_mention(sender_u)}!",
            )
        except Exception:
            pass


@router.message(Command("pay"))
async def cmd_pay(message: Message) -> None:
    parts = (message.text or "").strip().split()
    if len(parts) < 3:
        await message.answer("Использование: <code>/pay @username_или_ID сумма [RUB|USD]</code>")
        return
    target = parts[1]
    try:
        amount = float(parts[2].replace(",", "."))
    except ValueError:
        await message.answer("❌ Некорректная сумма.")
        return
    curr = parts[3].upper() if len(parts) >= 4 else "RUB"
    sender_u = await db.ensure_user(message.from_user.id, message.from_user.username or "", message.from_user.full_name or "Игрок")
    ok, msg, info = await db.transfer_funds(
        sender_id=message.from_user.id,
        recipient_target=target,
        amount=amount,
        currency=curr,
        fee_rate=BANK_DEPOSIT_FEE if curr == "RUB" else 0.0,
        treasury_biz_id="biz_bank",
    )
    await message.answer(msg)
    if ok and info:
        try:
            await message.bot.send_message(
                int(info["recipient_id"]),
                f"📩 Вам поступил перевод <b>+{info['payout']:,.2f} {info['symbol']}</b> от {_user_mention(sender_u)}!",
            )
        except Exception:
            pass


# ==================== КВЕСТЫ ====================


async def _render_quests_panel(user_id: int) -> Tuple[str, InlineKeyboardMarkup]:
    quests = await db.get_or_refresh_quests(user_id)
    u = await db.get_user(user_id) or {}
    q_state = u.get("quests") or {}
    rem_sec = max(0.0, float(q_state.get("reset_at") or 0.0) - time.time())

    lines = [
        "🎯 <b>Ежедневные квесты</b>",
        f"⏳ Обновление списка через: <b>{_fmt_duration(rem_sec)}</b>\n",
    ]
    buttons: List[List[InlineKeyboardButton]] = []
    for q in quests:
        prog = int(q.get("progress") or 0)
        tgt = int(q.get("target") or 1)
        claimed = bool(q.get("claimed"))
        icon = "✅" if claimed else ("🎁" if prog >= tgt else "⏳")
        bar = _progress_bar(prog, tgt, 8)

        rew_parts: List[str] = []
        if float(q.get("reward_rub") or 0) > 0:
            rew_parts.append(f"{float(q['reward_rub']):,.0f} ₽")
        if float(q.get("reward_usd") or 0) > 0:
            rew_parts.append(f"{float(q['reward_usd']):,.0f} $")
        if int(q.get("reward_shards") or 0) > 0:
            rew_parts.append(f"{int(q['reward_shards'])} осколков")
        rew_parts.append(f"{int(q.get('reward_xp') or 0)} XP")

        lines.append(
            f"{icon} <b>{html.escape(str(q['title']))}</b> [{bar}] <b>{prog}/{tgt}</b>\n"
            f"   <i>{html.escape(str(q['desc']))}</i>\n"
            f"   Награда: <b>{' · '.join(rew_parts)}</b>"
        )
        if not claimed and prog >= tgt:
            buttons.append(
                [InlineKeyboardButton(text=f"🎁 Забрать: {q['title']}", callback_data=f"quest:claim:{q['code']}")]
            )

    buttons.append(back_row("nav:menu"))
    return "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=buttons)


@router.message(Command("quests"))
@router.message(F.text == "🎯 Квесты")
async def cmd_quests(message: Message) -> None:
    await db.ensure_user(message.from_user.id, message.from_user.username or "", message.from_user.full_name or "Игрок")
    txt, kb = await _render_quests_panel(message.from_user.id)
    await message.answer(txt, reply_markup=kb)


@router.callback_query(F.data == "quests:main")
async def cb_quests_main(cb: CallbackQuery) -> None:
    await db.ensure_user(cb.from_user.id, cb.from_user.username or "", cb.from_user.full_name or "Игрок")
    txt, kb = await _render_quests_panel(cb.from_user.id)
    await cb.message.edit_text(txt, reply_markup=kb)
    await cb.answer()


@router.callback_query(F.data.startswith("quest:claim:"))
async def cb_quest_claim(cb: CallbackQuery) -> None:
    q_code = cb.data.split(":", 2)[2]
    ok, msg = await db.claim_quest_reward(cb.from_user.id, q_code)
    await cb.answer(msg[:180], show_alert=not ok)
    txt, kb = await _render_quests_panel(cb.from_user.id)
    await cb.message.edit_text(f"{msg}\n\n{txt}" if ok else txt, reply_markup=kb)


# ==================== КЕЙСЫ И ГАРАНТ (20-Й КЕЙС) ====================


async def _render_cases_panel(user_id: int) -> Tuple[str, InlineKeyboardMarkup]:
    u = await db.ensure_user(user_id)
    cases_inv = u.get("cases") or {}
    shards = int(u.get("case_shards") or 0)
    auto_pity = int(u.get("auto_pity") or 0)
    house_pity = int(u.get("house_pity") or 0)

    lines = [
        "📦 <b>Кейсы и система гаранта</b>",
        f"💵 Баланс: <b>{_fmt_rub(u['rub'])}</b> · <b>{_fmt_usd(u['usd'])}</b>",
        f"🧩 Осколки кейсов: <b>{shards}</b> (обмен: 100 осколков → 1 Автокейс или Жилищный кейс)",
        "",
        f"🛡 <b>Гарант Автокейса:</b> <b>{auto_pity}/{PITY_GUARANTEE_EVERY}</b>",
        f"🛡 <b>Гарант Жилищного кейса:</b> <b>{house_pity}/{PITY_GUARANTEE_EVERY}</b>",
        "<i>На каждом 20-м открытии обычный класс исключается: 95% средний класс / 5% элитный класс!</i>",
        "",
    ]

    for cid, c_cfg in CASES.items():
        cnt = int(cases_inv.get(cid, 0))
        price_str = _fmt_rub(c_cfg["price"]) if c_cfg["currency"] == "RUB" else _fmt_usd(c_cfg["price"])
        lines.append(
            f"{c_cfg['emoji']} <b>{c_cfg['name']}</b> (в наличии: <b>{cnt} шт.</b>) — цена: <b>{price_str}</b>\n"
            f"   <i>{c_cfg['desc']}</i>"
        )

    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="🚘 Автокейс x1", callback_data="case:open:case_auto:1"),
                InlineKeyboardButton(text="🚘 Автокейс x5", callback_data="case:open:case_auto:5"),
            ],
            [
                InlineKeyboardButton(text="🏡 Жилищный x1", callback_data="case:open:case_house:1"),
                InlineKeyboardButton(text="🏡 Жилищный x5", callback_data="case:open:case_house:5"),
            ],
            [
                InlineKeyboardButton(text=f"👑 Элитный x1 ({ELITE_CASE_PRICE_USD:.0f} $)", callback_data="case:open:case_elite:1"),
            ],
            [
                InlineKeyboardButton(text="🧩 Крафт Автокейса (100  🧩)", callback_data="case:shards:case_auto"),
                InlineKeyboardButton(text="🧩 Крафт Жилищного (100 🧩)", callback_data="case:shards:case_house"),
            ],
            back_row("nav:menu"),
        ]
    )
    return "\n".join(lines), kb


@router.message(Command("cases"))
@router.message(F.text == "📦 Кейсы")
async def cmd_cases(message: Message) -> None:
    await db.ensure_user(message.from_user.id, message.from_user.username or "", message.from_user.full_name or "Игрок")
    txt, kb = await _render_cases_panel(message.from_user.id)
    await message.answer(txt, reply_markup=kb)


@router.callback_query(F.data == "cases:main")
async def cb_cases_main(cb: CallbackQuery) -> None:
    txt, kb = await _render_cases_panel(cb.from_user.id)
    await cb.message.edit_text(txt, reply_markup=kb)
    await cb.answer()


@router.callback_query(F.data.startswith("case:open:"))
async def cb_case_open(cb: CallbackQuery) -> None:
    parts = cb.data.split(":")
    case_id = parts[2]
    count = max(1, min(10, int(parts[3]))) if len(parts) >= 4 else 1

    results: List[str] = []
    opened_ok = 0
    for _ in range(count):
        ok, msg, _ = await db.open_case(cb.from_user.id, case_id, buy_if_missing=True)
        if not ok:
            if opened_ok == 0:
                await cb.answer(msg[:180], show_alert=True)
                return
            results.append(msg)
            break
        opened_ok += 1
        results.append(msg)

    if opened_ok > 0:
        await db.record_quest_progress(cb.from_user.id, "cases_opened", opened_ok)

    await cb.answer(f"Открыто кейсов: {opened_ok}")
    txt, kb = await _render_cases_panel(cb.from_user.id)
    summary_block = "\n\n".join(results)
    await cb.message.edit_text(f"{summary_block}\n\n{'─'*20}\n{txt}", reply_markup=kb)


@router.callback_query(F.data.startswith("case:shards:"))
async def cb_case_shards(cb: CallbackQuery) -> None:
    case_id = cb.data.split(":", 2)[2]
    ok, msg = await db.craft_case_from_shards(cb.from_user.id, case_id, shards_cost=100)
    await cb.answer(msg[:180], show_alert=not ok)
    txt, kb = await _render_cases_panel(cb.from_user.id)
    await cb.message.edit_text(f"{msg}\n\n{txt}" if ok else txt, reply_markup=kb)


# ==================== ГАРАЖ, НЕДВИЖИМОСТЬ, ТЮНИНГ И ДУБЛИ ====================


@router.callback_query(F.data == "garage:main")
async def cb_garage_main(cb: CallbackQuery) -> None:
    u = await db.ensure_user(cb.from_user.id)
    cars = u.get("cars") or []
    upgrades = u.get("asset_upgrades") or {}

    if not cars:
        await cb.message.edit_text(
            "🚗 <b>Ваш гараж пуст</b>\n\n"
            "Машины больше не продаются в обычном магазине — их можно выбить в <b>Автокейсе</b> или <b>Элитном кейсе</b>, а также купить с рук на <b>Маркете</b>.",
            reply_markup=InlineKeyboardMarkup(
                inline_keyboard=[
                    [InlineKeyboardButton(text="📦 Открыть кейсы", callback_data="cases:main")],
                    back_row("nav:menu"),
                ]
            ),
        )
        await cb.answer()
        return

    counts: Dict[str, int] = {}
    for cid in cars:
        counts[cid] = counts.get(cid, 0) + 1

    tier_labels = {"low": "Обычный", "mid": "Средний", "prem": "Элитный"}
    lines = ["🚗 <b>Ваш гараж и тюнинг</b>\n"]
    buttons: List[List[InlineKeyboardButton]] = []

    for cid, cnt in counts.items():
        cfg = CARS.get(cid)
        if not cfg:
            continue
        u_lvl = int(upgrades.get(cid, 1))
        bonus_pct = int(cfg.get("work_bonus_pct", 0)) + (u_lvl - 1) * 3
        cups = int(cfg.get("cups", 0)) + (u_lvl - 1) * 10
        t_name = tier_labels.get(cfg.get("class", "low"), "Обычный")
        lines.append(
            f"• <b>{cfg['name']}</b> [{t_name}] — <b>{cnt} шт.</b> · Тюнинг: <b>{u_lvl}/{MAX_ASSET_UPGRADE_LEVEL} ур.</b>\n"
            f"   Бонус: <b>+{bonus_pct}% к ЗП</b> · <b>+{cups} кубков</b>"
        )

        row_1: List[InlineKeyboardButton] = []
        if u_lvl < MAX_ASSET_UPGRADE_LEVEL:
            up_cost = round(float(cfg["price_rub"]) * 0.35 * u_lvl)
            row_1.append(InlineKeyboardButton(text=f"🔧 Тюнинг {cfg['name']} ({up_cost:,} ₽)", callback_data=f"car:up:{cid}"))
        row_1.append(InlineKeyboardButton(text="🛍 На маркет", callback_data=f"mkt:sell_pick:car:{cid}"))
        buttons.append(row_1)

        if cnt >= 2:
            salv_rub = int(cfg.get("salvage_rub") or 25_000)
            salv_sh = int(cfg.get("shards") or 15)
            buttons.append(
                [
                    InlineKeyboardButton(text=f"♻️ Разобрать дубль (+{salv_rub:,} ₽)", callback_data=f"car:salv_rub:{cid}"),
                    InlineKeyboardButton(text=f"🧩 В осколки (+{salv_sh} 🧩)", callback_data=f"car:salv_sh:{cid}"),
                ]
            )

    buttons.append(back_row("nav:menu"))
    await cb.message.edit_text("\n".join(lines), reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons))
    await cb.answer()


@router.callback_query(F.data.startswith("car:up:"))
async def cb_car_up(cb: CallbackQuery) -> None:
    cid = cb.data.split(":", 2)[2]
    ok, msg = await db.upgrade_car(cb.from_user.id, cid)
    await cb.answer(msg[:180], show_alert=not ok)
    await cb_garage_main(cb)


@router.callback_query(F.data.startswith("car:salv_rub:"))
async def cb_car_salv_rub(cb: CallbackQuery) -> None:
    cid = cb.data.split(":", 2)[2]
    ok, msg = await db.salvage_duplicate_car(cb.from_user.id, cid, mode="rub")
    await cb.answer(msg[:180], show_alert=not ok)
    await cb_garage_main(cb)


@router.callback_query(F.data.startswith("car:salv_sh:"))
async def cb_car_salv_sh(cb: CallbackQuery) -> None:
    cid = cb.data.split(":", 2)[2]
    ok, msg = await db.salvage_duplicate_car(cb.from_user.id, cid, mode="shards")
    await cb.answer(msg[:180], show_alert=not ok)
    await cb_garage_main(cb)


@router.callback_query(F.data == "houses:main")
async def cb_houses_main(cb: CallbackQuery) -> None:
    u = await db.ensure_user(cb.from_user.id)
    houses = u.get("houses") or {}
    upgrades = u.get("asset_upgrades") or {}

    if not houses:
        await cb.message.edit_text(
            "🏠 <b>Недвижимости пока нет</b>\n\n"
            "Дома выпадают из <b>Жилищного кейса</b> и <b>Элитного кейса</b> в разделе «📦 Кейсы».",
            reply_markup=InlineKeyboardMarkup(
                inline_keyboard=[
                    [InlineKeyboardButton(text="📦 Открыть кейсы", callback_data="cases:main")],
                    back_row("nav:menu"),
                ]
            ),
        )
        await cb.answer()
        return

    tier_labels = {"low": "Обычный", "mid": "Средний", "prem": "Элитный"}
    lines = [f"🏠 <b>Ваша недвижимость ({sum(houses.values())}/{MAX_HOUSES_TOTAL})</b>\n"]
    buttons: List[List[InlineKeyboardButton]] = []

    for hid, cnt in houses.items():
        cfg = HOUSES.get(hid)
        if not cfg or int(cnt) <= 0:
            continue
        u_lvl = int(upgrades.get(hid, 1))
        bonus_pct = int(cfg.get("work_bonus_pct", 0)) + (u_lvl - 1) * 3
        cups = int(cfg.get("cups", 0)) + (u_lvl - 1) * 10
        t_name = tier_labels.get(cfg.get("class", "low"), "Обычный")
        lines.append(
            f"• <b>{cfg['class_name']}</b> [{t_name}] — <b>{cnt} шт.</b> · Ремонт: <b>{u_lvl}/{MAX_ASSET_UPGRADE_LEVEL} ур.</b>\n"
            f"   Бонус: <b>+{bonus_pct}% к ЗП</b> · <b>+{cups} кубков</b> за каждый объект"
        )
        row_btns: List[InlineKeyboardButton] = []
        if u_lvl < MAX_ASSET_UPGRADE_LEVEL:
            up_cost = round(float(cfg["price_rub"]) * 0.35 * u_lvl)
            row_btns.append(InlineKeyboardButton(text=f"🏗 Улучшить ({up_cost:,} ₽)", callback_data=f"house:up:{hid}"))
        row_btns.append(InlineKeyboardButton(text="🛍 На маркет", callback_data=f"mkt:sell_pick:house:{hid}"))
        buttons.append(row_btns)

    buttons.append(back_row("nav:menu"))
    await cb.message.edit_text("\n".join(lines), reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons))
    await cb.answer()


@router.callback_query(F.data.startswith("house:up:"))
async def cb_house_up(cb: CallbackQuery) -> None:
    hid = cb.data.split(":", 2)[2]
    ok, msg = await db.upgrade_house(cb.from_user.id, hid)
    await cb.answer(msg[:180], show_alert=not ok)
    await cb_houses_main(cb)


# ==================== МАГАЗИН (ВКЛАДКИ: КЕЙСЫ, АПТЕЧКИ/БУСТЕРЫ, ПАКИ, VIP/STARS) ====================


def _shop_main_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="📦 Кейсы (₽ и $)", callback_data="shop:tab:case"),
                InlineKeyboardButton(text="🩹 Аптечки и бустеры", callback_data="shop:tab:vit"),
            ],
            [
                InlineKeyboardButton(text="🧰 Стартовые крафт-паки", callback_data="shop:tab:pack"),
                InlineKeyboardButton(text="🎟 Пропуск и Мифики ($)", callback_data="shop:tab:vip"),
            ],
            [
                InlineKeyboardButton(text="⭐️ Пополнить $ за Stars", callback_data="shop:tab:stars"),
            ],
            back_row("nav:menu"),
        ]
    )


@router.message(F.text == "🛒 Магазин")
async def cmd_shop(message: Message) -> None:
    u = await db.ensure_user(message.from_user.id, message.from_user.username or "", message.from_user.full_name or "Игрок")
    await message.answer(
        f"🛒 <b>Городской Магазин</b>\n"
        f"💵 Ваш баланс: <b>{_fmt_rub(u['rub'])}</b> · <b>{_fmt_usd(u['usd'])}</b>\n\n"
        f"<i>Прямая продажа авто и домов перенесена в кейсы. Выберите нужный отдел магазина:</i>",
        reply_markup=_shop_main_keyboard(),
    )


@router.callback_query(F.data == "shop:home")
async def cb_shop_home(cb: CallbackQuery) -> None:
    u = await db.ensure_user(cb.from_user.id)
    await cb.message.edit_text(
        f"🛒 <b>Городской Магазин</b>\n"
        f"💵 Ваш баланс: <b>{_fmt_rub(u['rub'])}</b> · <b>{_fmt_usd(u['usd'])}</b>\n\n"
        f"Выберите нужный отдел:",
        reply_markup=_shop_main_keyboard(),
    )
    await cb.answer()


@router.callback_query(F.data.startswith("shop:tab:"))
async def cb_shop_tab(cb: CallbackQuery) -> None:
    tab = cb.data.split(":", 2)[2]
    u = await db.ensure_user(cb.from_user.id)
    header = f"💵 Баланс: <b>{_fmt_rub(u['rub'])}</b> · <b>{_fmt_usd(u['usd'])}</b>\n\n"
    rows: List[List[InlineKeyboardButton]] = []

    if tab == "case":
        lines = [header + "📦 <b>Отдел кейсов</b>\n"]
        for iid, cfg in SHOP_ITEMS.items():
            if cfg.get("category") != "case":
                continue
            p_str = f"{cfg['price']:,.0f} ₽" if cfg["currency"] == "RUB" else f"{cfg['price']:,.0f} $"
            lines.append(f"• {cfg['emoji']} <b>{cfg['name']}</b> — <b>{p_str}</b>\n   <i>{cfg['desc']}</i>")
            rows.append([InlineKeyboardButton(text=f"Купить {cfg['emoji']} {cfg['name']} ({p_str})", callback_data=f"shop:buy:{iid}")])
        rows.append([InlineKeyboardButton(text="📦 Перейти к открытию кейсов", callback_data="cases:main")])
        rows.append(back_row("shop:home"))
        await cb.message.edit_text("\n".join(lines), reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))

    elif tab == "vit":
        lines = [header + "🩹 <b>Аптечки HP, бустеры и ускорители КД</b>\n"]
        for iid, cfg in SHOP_ITEMS.items():
            if cfg.get("category") not in ("med", "boost", "cd"):
                continue
            p_str = f"{cfg['price']:,.0f} ₽" if cfg["currency"] == "RUB" else f"{cfg['price']:,.0f} $"
            lines.append(f"• {cfg['emoji']} <b>{cfg['name']}</b> — <b>{p_str}</b>\n   <i>{cfg['desc']}</i>")
            rows.append([InlineKeyboardButton(text=f"{cfg['emoji']} {cfg['name']} — {p_str}", callback_data=f"shop:buy:{iid}")])
        rows.append(back_row("shop:home"))
        await cb.message.edit_text("\n".join(lines), reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))

    elif tab == "pack":
        lines = [header + "🧰 <b>Стартовые крафт-наборы и паки ресурсов</b>\n"]
        for iid, cfg in SHOP_ITEMS.items():
            if cfg.get("category") != "pack":
                continue
            p_str = f"{cfg['price']:,.0f} ₽" if cfg["currency"] == "RUB" else f"{cfg['price']:,.0f} $"
            lines.append(f"• {cfg['emoji']} <b>{cfg['name']}</b> — <b>{p_str}</b>\n   <i>{cfg['desc']}</i>")
            rows.append([InlineKeyboardButton(text=f"{cfg['emoji']} {cfg['name']} — {p_str}", callback_data=f"shop:buy:{iid}")])
        rows.append(back_row("shop:home"))
        await cb.message.edit_text("\n".join(lines), reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))

    elif tab == "vip":
        lines = [
            header + "🎟 <b>Месячный Пропуск и Мифические инструменты</b>\n",
            f"• 🎟 <b>Месячный Пропуск (30 дней)</b> — <b>{MONTH_PASS_PRICE_USD:.0f} $</b>\n"
            f"   <i>+25% к зарплате и опыту на работах, +15% к ставке банка, сниженный шанс неудачи при крафте.</i>",
            f"• 🔮 <b>Мифические инструменты</b> — <b>{MYTHIC_SHOP_PRICE_USD:.0f} $</b>\n"
            f"   <i>x2 к зарплате и 0 сек. КД на выбранной работе.</i>",
        ]
        rows.append([InlineKeyboardButton(text=f"🎟 Купить/Продлить Пропуск ({MONTH_PASS_PRICE_USD:.0f} $)", callback_data="shop:buy_pass")])
        for m_id, m_cfg in SHOP_CRAFT_ITEMS.items():
            rows.append(
                [
                    InlineKeyboardButton(
                        text=f"🔮 {m_cfg['name']} ({m_cfg['job_title']}) — {m_cfg['shop_usd']:.0f} $",
                        callback_data=f"shop:buy_mythic:{m_id}",
                    )
                ]
            )
        rows.append(back_row("shop:home"))
        await cb.message.edit_text("\n".join(lines), reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))

    elif tab == "stars":
        lines = [
            header + "⭐️ <b>Пополнение долларов ($) через Telegram Stars</b>\n",
            "Выберите пакет пополнения — валюта зачисляется мгновенно после оплаты:",
        ]
        for pkg_id, pkg in STARS_PACKAGES.items():
            rows.append(
                [
                    InlineKeyboardButton(
                        text=f"⭐️ {pkg['title']} — {pkg['stars']} XTR",
                        callback_data=f"stars:inv:{pkg_id}",
                    )
                ]
            )
        rows.append(back_row("shop:home"))
        await cb.message.edit_text("\n".join(lines), reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))

    await cb.answer()


@router.callback_query(F.data.startswith("shop:buy:"))
async def cb_shop_buy(cb: CallbackQuery) -> None:
    item_id = cb.data.split(":", 2)[2]
    ok, msg = await db.buy_shop_item(cb.from_user.id, item_id, qty=1)
    await cb.answer(msg[:180], show_alert=not ok)
    u = await db.get_user(cb.from_user.id)
    if u:
        await cb.message.edit_text(
            f"{msg}\n\n💵 Баланс: <b>{_fmt_rub(u['rub'])}</b> · <b>{_fmt_usd(u['usd'])}</b>",
            reply_markup=_shop_main_keyboard(),
        )


@router.callback_query(F.data == "shop:buy_pass")
async def cb_shop_buy_pass(cb: CallbackQuery) -> None:
    u = await db.ensure_user(cb.from_user.id)
    if float(u["usd"]) < MONTH_PASS_PRICE_USD:
        await cb.answer(f"Недостаточно долларов (нужно {MONTH_PASS_PRICE_USD:.0f} $).", show_alert=True)
        return
    now = time.time()
    base_until = max(now, float(u.get("pass_until") or 0.0))
    new_until = base_until + MONTH_PASS_DURATION_SEC
    await db.save_user_fields(
        cb.from_user.id,
        {
            "usd": round(float(u["usd"]) - MONTH_PASS_PRICE_USD, 2),
            "pass_until": new_until,
        },
    )
    await cb.answer("🎟 Месячный пропуск активирован!", show_alert=True)
    await cb_shop_home(cb)


@router.callback_query(F.data.startswith("shop:buy_mythic:"))
async def cb_shop_buy_mythic(cb: CallbackQuery) -> None:
    m_id = cb.data.split(":", 2)[2]
    m_cfg = SHOP_CRAFT_ITEMS.get(m_id)
    if not m_cfg:
        await cb.answer("Предмет не найден.", show_alert=True)
        return
    u = await db.ensure_user(cb.from_user.id)
    price_usd = float(m_cfg["shop_usd"])
    if float(u["usd"]) < price_usd:
        await cb.answer(f"Недостаточно долларов (нужно {price_usd:.0f} $).", show_alert=True)
        return
    ok, _ = await db.adjust_balance(cb.from_user.id, usd_delta=-price_usd)
    if not ok:
        await cb.answer("Ошибка списания баланса.", show_alert=True)
        return
    await db.give_item(cb.from_user.id, m_id, 1)
    await cb.answer(f"Куплен мифический предмет: {m_cfg['name']}!", show_alert=True)
    await cb_shop_home(cb)


# ==================== TELEGRAM STARS ОПЛАТА ====================


@router.callback_query(F.data.startswith("stars:inv:"))
async def cb_stars_invoice(cb: CallbackQuery) -> None:
    pkg_id = cb.data.split(":", 2)[2]
    pkg = STARS_PACKAGES.get(pkg_id)
    if not pkg:
        await cb.answer("Пакет не найден.", show_alert=True)
        return
    await cb.message.answer_invoice(
        title=pkg["title"],
        description=f"Зачисление {pkg['usd']:.0f} $ на игровой баланс",
        payload=f"stars_pkg:{pkg_id}:{cb.from_user.id}",
        currency="XTR",
        prices=[LabeledPrice(label=pkg["title"], amount=int(pkg["stars"]))],
    )
    await cb.answer()


@router.pre_checkout_query()
async def on_pre_checkout(query: PreCheckoutQuery) -> None:
    await query.answer(ok=True)


@router.message(F.successful_payment)
async def on_successful_payment(message: Message) -> None:
    sp = message.successful_payment
    if not sp:
        return
    charge_id = sp.telegram_payment_charge_id
    if await db.is_stars_charge_processed(charge_id):
        return
    payload_parts = (sp.invoice_payload or "").split(":")
    pkg_id = payload_parts[1] if len(payload_parts) >= 2 else ""
    pkg = STARS_PACKAGES.get(pkg_id)
    usd_add = float(pkg["usd"]) if pkg else float(sp.total_amount)
    await db.ensure_user(message.from_user.id, message.from_user.username or "", message.from_user.full_name or "Игрок")
    await db.adjust_balance(message.from_user.id, usd_delta=usd_add, track_earned_rub=False)
    await db.record_stars_charge(charge_id, message.from_user.id, usd_add, int(sp.total_amount))
    await message.answer(f"⭐️ Оплата прошла успешно! На ваш баланс зачислено <b>+{_fmt_usd(usd_add)}</b>.")


# ==================== РАБОТЫ ====================


@router.message(F.text == "💼 Работы")
async def cmd_jobs(message: Message) -> None:
    u = await db.ensure_user(message.from_user.id, message.from_user.username or "", message.from_user.full_name or "Игрок")
    lines = [
        f"💼 <b>Биржа труда</b> · Уровень: <b>{u['level']}</b> · ❤️ HP: <b>{u['hp']}/{u['max_hp']}</b>",
        f"⚡️ Энергия: <b>{u['energy']}/{u['max_energy']}</b> · 💧 Выносливость: <b>{u['stamina']}/{u['max_stamina']}</b>\n",
        "<b>Базовые работы (⚡️ энергия):</b>",
    ]
    rows: List[List[InlineKeyboardButton]] = []
    for jid, j in JOBS.items():
        if j["tier"] != "basic":
            continue
        pay_mult, cd_mult = db._calc_work_bonus_multiplier(u, jid)
        eff_cd = round(float(j["duration_sec"]) * cd_mult, 1)
        lines.append(
            f"{j['emoji']} <b>{j['name']}</b> — {int(j['pay_min']*pay_mult):,}–{int(j['pay_max']*pay_mult):,} ₽ · "
            f"⚡️{j['energy']} · -{j['hp_loss']} HP · ⏱{eff_cd}с"
        )
        rows.append([InlineKeyboardButton(text=f"{j['emoji']} {j['name']} ({j['action_label']})", callback_data=f"job:go:{jid}")])

    lines.append("\n<b>Продвинутые работы (💧 выносливость):</b>")
    for jid, j in JOBS.items():
        if j["tier"] != "advanced":
            continue
        lock = "" if int(u["level"]) >= int(j["req_level"]) else f" 🔒(ур.{j['req_level']})"
        pay_mult, cd_mult = db._calc_work_bonus_multiplier(u, jid)
        eff_cd = round(float(j["duration_sec"]) * cd_mult, 1)
        lines.append(
            f"{j['emoji']} <b>{j['name']}</b>{lock} — {int(j['pay_min']*pay_mult):,}–{int(j['pay_max']*pay_mult):,} ₽ · "
            f"💧{j['energy']} · -{j['hp_loss']} HP · ⏱{eff_cd}с"
        )
        rows.append([InlineKeyboardButton(text=f"{j['emoji']} {j['name']}{lock}", callback_data=f"job:go:{jid}")])

    rows.append(back_row("nav:menu"))
    await message.answer("\n".join(lines), reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


@router.callback_query(F.data.startswith("job:go:"))
async def cb_job_go(cb: CallbackQuery) -> None:
    jid = cb.data.split(":", 2)[2]
    ok, status_msg, dur, instant_text = await db.start_job_process(cb.from_user.id, jid)
    if not ok:
        await cb.answer(status_msg[:180], show_alert=True)
        return
    if instant_text:
        await db.record_quest_progress(cb.from_user.id, "work_shifts", 1)
        await cb.message.edit_text(
            instant_text,
            reply_markup=InlineKeyboardMarkup(
                inline_keyboard=[
                    [InlineKeyboardButton(text="🔄 Ещё смена", callback_data=f"job:go:{jid}")],
                    back_row("nav:menu"),
                ]
            ),
        )
        await cb.answer("Смена выполнена мгновенно!")
        return

    await cb.answer(f"Смена начата ({dur:.0f} сек.)")
    await cb.message.edit_text(f"⏳ Вы работаете на объекте <b>{JOBS[jid]['emoji']} {JOBS[jid]['name']}</b> (~{dur:.0f} сек.)...")
    await asyncio.sleep(max(0.5, dur))
    _, done_text = await db.complete_job_process(cb.from_user.id, jid)
    await db.record_quest_progress(cb.from_user.id, "work_shifts", 1)
    await cb.message.edit_text(
        done_text,
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="🔄 Ещё смена", callback_data=f"job:go:{jid}")],
                back_row("nav:menu"),
            ]
        ),
    )


# ==================== КРАФТ И ИНВЕНТАРЬ ====================


@router.message(F.text == "🔨 Крафт")
async def cmd_craft(message: Message) -> None:
    u = await db.ensure_user(message.from_user.id, message.from_user.username or "", message.from_user.full_name or "Игрок")
    inv = u.get("inventory") or {}

    res_line = " · ".join(f"{r['name'].split()[0]} <b>{int(inv.get(rid, 0))}</b>" for rid, r in RESOURCES.items())
    lines = [
        "🔨 <b>Мастерская крафта</b>",
        f"Ваши ресурсы: {res_line}\n",
        "<i>Каждый крафт создаёт инструмент случайной редкости (Обычный → Мифический), усиливающий ЗП и режущий КД:</i>\n",
    ]
    for jid, jname in CRAFTABLE_JOBS.items():
        rec = JOB_CRAFT_RECIPES[jid]
        req_str = ", ".join(f"{RESOURCES[rk]['name']} x{rv}" for rk, rv in rec.items() if rk in RESOURCES)
        lines.append(f"• {JOBS[jid]['emoji']} <b>{jname}</b>: {req_str}")

    # Сетка кнопок по паттерну CRAFT_GRID_PATTERN
    all_jids = list(CRAFTABLE_JOBS.keys())
    rows: List[List[InlineKeyboardButton]] = []
    idx = 0
    for row_len in CRAFT_GRID_PATTERN:
        if idx >= len(all_jids):
            break
        chunk = all_jids[idx : idx + row_len]
        idx += row_len
        rows.append(
            [
                InlineKeyboardButton(text=f"{JOBS[j]['emoji']} {CRAFTABLE_JOBS[j]}", callback_data=f"craft:do:{j}")
                for j in chunk
            ]
        )
    if idx < len(all_jids):
        rows.append(
            [
                InlineKeyboardButton(text=f"{JOBS[j]['emoji']} {CRAFTABLE_JOBS[j]}", callback_data=f"craft:do:{j}")
                for j in all_jids[idx:]
            ]
        )

    rows.append([InlineKeyboardButton(text="🎒 Открыть инвентарь", callback_data="inv:main")])
    rows.append(back_row("nav:menu"))
    await message.answer("\n".join(lines), reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


@router.callback_query(F.data.startswith("craft:do:"))
async def cb_craft_do(cb: CallbackQuery) -> None:
    jid = cb.data.split(":", 2)[2]
    rec = JOB_CRAFT_RECIPES.get(jid)
    if not rec:
        await cb.answer("Рецепт не найден.", show_alert=True)
        return

    u = await db.ensure_user(cb.from_user.id)
    inv = dict(u.get("inventory") or {})
    for rk, rv in rec.items():
        if int(inv.get(rk, 0)) < int(rv):
            await cb.answer(f"Не хватает {RESOURCES.get(rk, {}).get('name', rk)} (нужно {rv} шт.).", show_alert=True)
            return

    for rk, rv in rec.items():
        await db.take_item(cb.from_user.id, rk, int(rv))

    await db.record_quest_progress(cb.from_user.id, "crafts", 1)
    rarity = roll_craft_rarity(has_pass=bool(u.get("has_pass")))
    if not rarity:
        await cb.answer("💥 Брак при сборке — ресурсы сгорели!", show_alert=True)
        return

    item_id = make_job_craft_id(jid, rarity)
    item_name = JOB_CRAFT_NAMES[jid][rarity]
    await db.give_item(cb.from_user.id, item_id, 1)
    eff = RARITY_EFFECTS[rarity]
    await cb.message.edit_text(
        f"🎉 <b>Успешный крафт!</b>\n"
        f"🔨 Предмет: <b>{item_name}</b> (для работы «{JOBS[jid]['name']}»)\n"
        f"✨ Редкость: <b>{rarity}</b> — {eff['desc']}",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="🔄 Скрафтить ещё", callback_data=f"craft:do:{jid}")],
                back_row("nav:menu"),
            ]
        ),
    )
    await cb.answer("Предмет создан!")


@router.callback_query(F.data == "inv:main")
async def cb_inv_main(cb: CallbackQuery) -> None:
    u = await db.ensure_user(cb.from_user.id)
    summary = db.get_inventory_summary(u)
    if not summary:
        await cb.message.edit_text(
            "🎒 <b>Инвентарь пуст</b>",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[back_row("nav:menu")]),
        )
        await cb.answer()
        return

    lines = ["🎒 <b>Ваш инвентарь</b>\n"]
    rows: List[List[InlineKeyboardButton]] = []
    for item in summary:
        rarity_note = f" [{item['rarity']}]" if item.get("rarity") else ""
        lines.append(f"• <b>{item['name']}</b>{rarity_note} — <b>x{item['qty']}</b> (скупка: {item['sell_rub']:,.0f} ₽)")
        act_row = [
            InlineKeyboardButton(text=f"💰 Продать 1 ({item['sell_rub']:,.0f} ₽)", callback_data=f"inv:sell:{item['id']}"),
            InlineKeyboardButton(text="🛍 На маркет", callback_data=f"mkt:sell_pick:item:{item['id']}"),
        ]
        if item.get("kind") == "craft":
            act_row.append(InlineKeyboardButton(text="⏳ В аренду", callback_data=f"rent:create:{item['id']}"))
        rows.append(act_row)

    rows.append(back_row("nav:menu"))
    await cb.message.edit_text("\n".join(lines), reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))
    await cb.answer()


@router.callback_query(F.data.startswith("inv:sell:"))
async def cb_inv_sell(cb: CallbackQuery) -> None:
    item_id = cb.data.split(":", 2)[2]
    meta = get_all_items_catalog().get(item_id)
    if not meta:
        await cb.answer("Предмет не найден.", show_alert=True)
        return
    ok, msg = await db.take_item(cb.from_user.id, item_id, 1)
    if not ok:
        await cb.answer(msg, show_alert=True)
        return
    sell_rub = float(meta.get("sell_rub") or 0.0)
    await db.adjust_balance(cb.from_user.id, rub_delta=sell_rub, track_earned_rub=True)
    await cb.answer(f"Продано скупщику за +{sell_rub:,.0f} ₽!", show_alert=True)
    await cb_inv_main(cb)


# ==================== МАРКЕТ И АРЕНДА ====================


@router.message(F.text == "🛍 Маркет")
async def cmd_market(message: Message) -> None:
    pool = await db.get_pool()
    async with pool.acquire() as conn:
        lots = await conn.fetch("SELECT * FROM market_listings ORDER BY listing_id DESC LIMIT 12")
        open_rents = await conn.fetch("SELECT * FROM rentals WHERE status = 'open' ORDER BY rental_id DESC LIMIT 8")

    lines = [
        f"🛍 <b>Торговый Маркет и Аренда</b> (комиссия маркета: {MARKET_FEE_RATE*100:.0f}%, макс. лотов: {MARKET_MAX_LOTS})\n",
        "<b>Активные лоты на продажу:</b>",
    ]
    rows: List[List[InlineKeyboardButton]] = []
    if not lots:
        lines.append("<i>Лотов на продажу пока нет.</i>")
    else:
        for l in lots:
            lines.append(f"• <b>#{l['listing_id']}</b> {l['item_name']} (x{l['qty']}) — <b>{_fmt_rub(l['price_rub'])}</b>")
            if int(l["seller_id"]) == message.from_user.id:
                rows.append([InlineKeyboardButton(text=f"↩️ Снять свой лот #{l['listing_id']}", callback_data=f"mkt:cancel:{l['listing_id']}")])
            else:
                rows.append([InlineKeyboardButton(text=f"Купить #{l['listing_id']} ({float(l['price_rub']):,.0f} ₽)", callback_data=f"mkt:buy:{l['listing_id']}")])

    lines.append("\n<b>Доступная аренда инструментов:</b>")
    if not open_rents:
        lines.append("<i>Предложений аренды пока нет.</i>")
    else:
        for r in open_rents:
            tot = float(r["price_per_hour_rub"]) * int(r["duration_hours"])
            lines.append(
                f"• <b>#{r['rental_id']}</b> {r['item_name']} — {float(r['price_per_hour_rub']):,.0f} ₽/ч × {r['duration_hours']}ч = <b>{tot:,.0f} ₽</b>"
            )
            if int(r["owner_id"]) != message.from_user.id:
                rows.append([InlineKeyboardButton(text=f"⏳ Арендовать #{r['rental_id']} ({tot:,.0f} ₽)", callback_data=f"rent:take:{r['rental_id']}")])

    rows.append(back_row("nav:menu"))
    await message.answer("\n".join(lines), reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


@router.callback_query(F.data.startswith("mkt:buy:"))
async def cb_mkt_buy(cb: CallbackQuery) -> None:
    lid = int(cb.data.split(":", 2)[2])
    ok, msg = await db.buy_market_listing(cb.from_user.id, lid)
    await cb.answer(msg[:180], show_alert=not ok)


@router.callback_query(F.data.startswith("mkt:cancel:"))
async def cb_mkt_cancel(cb: CallbackQuery) -> None:
    lid = int(cb.data.split(":", 2)[2])
    ok, msg = await db.cancel_market_listing(cb.from_user.id, lid)
    await cb.answer(msg[:180], show_alert=not ok)


@router.callback_query(F.data.startswith("mkt:sell_pick:"))
async def cb_mkt_sell_pick(cb: CallbackQuery, state: FSMContext) -> None:
    _, _, cat, item_id = cb.data.split(":", 3)
    await state.update_data(mkt_cat=cat, mkt_item_id=item_id, mkt_qty=1)
    if cat == "car":
        await state.set_state(InputStates.market_sell_price)
        await cb.message.edit_text("Введите цену продажи автомобиля в ₽:")
    else:
        await state.set_state(InputStates.market_sell_qty)
        await cb.message.edit_text("Введите количество для выставления на маркет:")
    await cb.answer()


@router.message(InputStates.market_sell_qty)
async def state_mkt_qty(message: Message, state: FSMContext) -> None:
    try:
        qty = int((message.text or "").strip())
    except ValueError:
        await message.answer("❌ Введите целое число.")
        return
    if qty <= 0:
        await message.answer("❌ Количество должно быть больше 0.")
        return
    await state.update_data(mkt_qty=qty)
    await state.set_state(InputStates.market_sell_price)
    await message.answer("Введите общую цену лота в ₽:")


@router.message(InputStates.market_sell_price)
async def state_mkt_price(message: Message, state: FSMContext) -> None:
    data = await state.get_data()
    await state.clear()
    try:
        price = float((message.text or "").replace(",", "."))
    except ValueError:
        await message.answer("❌ Некорректная цена.")
        return
    ok, msg = await db.add_market_listing(
        seller_id=message.from_user.id,
        category=str(data.get("mkt_cat") or "item"),
        item_id=str(data.get("mkt_item_id") or ""),
        qty=int(data.get("mkt_qty") or 1),
        price_rub=price,
    )
    await message.answer(msg, reply_markup=main_reply_keyboard())


@router.callback_query(F.data.startswith("rent:create:"))
async def cb_rent_create(cb: CallbackQuery, state: FSMContext) -> None:
    item_id = cb.data.split(":", 2)[2]
    await state.update_data(rent_item_id=item_id)
    await state.set_state(InputStates.rental_rate)
    await cb.message.edit_text("⏳ Введите стоимость аренды за 1 час в ₽:")
    await cb.answer()


@router.message(InputStates.rental_rate)
async def state_rent_rate(message: Message, state: FSMContext) -> None:
    try:
        rate = float((message.text or "").replace(",", "."))
    except ValueError:
        await message.answer("❌ Некорректная ставка.")
        return
    if rate <= 0:
        await message.answer("❌ Ставка должна быть больше 0.")
        return
    await state.update_data(rent_rate=rate)
    await state.set_state(InputStates.rental_hours)
    await message.answer(f"Введите срок аренды в часах (от {RENTAL_MIN_HOURS} до {RENTAL_MAX_HOURS}):")


@router.message(InputStates.rental_hours)
async def state_rent_hours(message: Message, state: FSMContext) -> None:
    data = await state.get_data()
    await state.clear()
    try:
        hours = int((message.text or "").strip())
    except ValueError:
        await message.answer("❌ Введите целое число часов.")
        return
    ok, msg = await db.create_rental(
        owner_id=message.from_user.id,
        item_id=str(data.get("rent_item_id") or ""),
        price_per_hour_rub=float(data.get("rent_rate") or 0.0),
        duration_hours=hours,
    )
    await message.answer(msg, reply_markup=main_reply_keyboard())


@router.callback_query(F.data.startswith("rent:take:"))
async def cb_rent_take(cb: CallbackQuery) -> None:
    rid = int(cb.data.split(":", 2)[2])
    ok, msg = await db.take_rental(cb.from_user.id, rid)
    await cb.answer(msg[:180], show_alert=not ok)


# ==================== БИЗНЕСЫ (ОБЫЧНЫЕ, ЛИМИТНЫЕ, ПРОКАЧКА, КАЗНА) ====================


@router.message(F.text == "🏢 Бизнесы")
async def cmd_biz(message: Message) -> None:
    u = await db.ensure_user(message.from_user.id, message.from_user.username or "", message.from_user.full_name or "Игрок")
    owned = u.get("businesses") or {}
    biz_levels = u.get("biz_levels") or {}

    lines = ["🏢 <b>Бизнес-империя</b>\n", "<b>Обычные бизнесы (бонус к ЗП и кубкам):</b>"]
    rows: List[List[InlineKeyboardButton]] = []
    for bid in STOREFRONT_BIZ_IDS:
        b = BUSINESSES[bid]
        cnt = int(owned.get(bid, 0))
        lvl = int(biz_levels.get(bid, 1))
        lines.append(f"• {b['emoji']} <b>{b['name']}</b> — {_fmt_rub(b['price_rub'])} (+{b.get('work_bonus_pct', 0)}% ЗП) · у вас: <b>{cnt} шт.</b> (ур. {lvl})")
        btn_row = [InlineKeyboardButton(text=f"➕ Купить {b['name']}", callback_data=f"biz:buy:{bid}")]
        if cnt > 0 and lvl < MAX_BIZ_UPGRADE_LEVEL:
            up_cost = round(float(b["price_rub"]) * 0.4 * lvl)
            btn_row.append(InlineKeyboardButton(text=f"⬆️ Ур.{lvl+1} ({up_cost:,} ₽)", callback_data=f"biz:up:{bid}"))
        rows.append(btn_row)

    lines.append("\n<b>Лимитированные бизнесы (1 шт. на сервер, казна):</b>")
    all_users = await db.get_all_users()
    owners_map: Dict[str, str] = {}
    for usr in all_users:
        for b_key, b_val in (usr.get("businesses") or {}).items():
            if int(b_val) > 0 and b_key in LIMITED_BIZ_IDS:
                owners_map[b_key] = str(usr.get("full_name") or usr["user_id"])

    for bid in LIMITED_BIZ_IDS:
        b = BUSINESSES[bid]
        tr = await db.get_biz_treasury(bid)
        owner_name = owners_map.get(bid)
        status_str = f"Владелец: <b>{html.escape(owner_name)}</b>" if owner_name else "<i>Свободен для покупки!</i>"
        lines.append(f"• {b['emoji']} <b>{b['name']}</b> — {_fmt_rub(b['price_rub'])} · Казна: <b>{_fmt_rub(tr)}</b> ({status_str})")
        if not owner_name:
            rows.append([InlineKeyboardButton(text=f"👑 Выкупить {b['name']} ({b['price_rub']:,} ₽)", callback_data=f"biz:buy_lim:{bid}")])
        elif int(owned.get(bid, 0)) > 0:
            rows.append([InlineKeyboardButton(text=f"💰 Забрать казну: {b['name']} ({tr:,.0f} ₽)", callback_data=f"biz:claim:{bid}")])

    rows.append(back_row("nav:menu"))
    await message.answer("\n".join(lines), reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


@router.callback_query(F.data.startswith("biz:buy:"))
async def cb_biz_buy(cb: CallbackQuery) -> None:
    bid = cb.data.split(":", 2)[2]
    b = BUSINESSES.get(bid)
    if not b or b.get("limited"):
        await cb.answer("Бизнес не найден.", show_alert=True)
        return
    u = await db.ensure_user(cb.from_user.id)
    price = float(b["price_rub"])
    if float(u["rub"]) < price:
        await cb.answer(f"Недостаточно средств ({_fmt_rub(price)}).", show_alert=True)
        return
    owned = dict(u.get("businesses") or {})
    owned[bid] = int(owned.get(bid, 0)) + 1
    await db.save_user_fields(cb.from_user.id, {"rub": round(float(u["rub"]) - price, 2), "businesses": owned})
    await cb.answer(f"Куплен бизнес: {b['name']}!", show_alert=True)


@router.callback_query(F.data.startswith("biz:buy_lim:"))
async def cb_biz_buy_lim(cb: CallbackQuery) -> None:
    bid = cb.data.split(":", 2)[2]
    b = BUSINESSES.get(bid)
    if not b or not b.get("limited"):
        await cb.answer("Бизнес не найден.", show_alert=True)
        return
    all_users = await db.get_all_users()
    for usr in all_users:
        if int((usr.get("businesses") or {}).get(bid, 0)) > 0:
            await cb.answer("Этот лимитный бизнес уже выкуплен!", show_alert=True)
            return
    u = await db.ensure_user(cb.from_user.id)
    price = float(b["price_rub"])
    if float(u["rub"]) < price:
        await cb.answer(f"Недостаточно средств ({_fmt_rub(price)}).", show_alert=True)
        return
    owned = dict(u.get("businesses") or {})
    owned[bid] = 1
    await db.save_user_fields(cb.from_user.id, {"rub": round(float(u["rub"]) - price, 2), "businesses": owned})
    await cb.answer(f"👑 Вы стали владельцем «{b['name']}»!", show_alert=True)


@router.callback_query(F.data.startswith("biz:up:"))
async def cb_biz_up(cb: CallbackQuery) -> None:
    bid = cb.data.split(":", 2)[2]
    b = BUSINESSES.get(bid)
    if not b:
        return
    u = await db.ensure_user(cb.from_user.id)
    if int((u.get("businesses") or {}).get(bid, 0)) <= 0:
        await cb.answer("У вас нет этого бизнеса.", show_alert=True)
        return
    levels = dict(u.get("biz_levels") or {})
    cur_lvl = int(levels.get(bid, 1))
    if cur_lvl >= MAX_BIZ_UPGRADE_LEVEL:
        await cb.answer("Максимальный уровень!", show_alert=True)
        return
    cost = round(float(b["price_rub"]) * 0.4 * cur_lvl, 2)
    if float(u["rub"]) < cost:
        await cb.answer(f"Нужно {_fmt_rub(cost)}.", show_alert=True)
        return
    levels[bid] = cur_lvl + 1
    await db.save_user_fields(cb.from_user.id, {"rub": round(float(u["rub"]) - cost, 2), "biz_levels": levels})
    await cb.answer(f"Бизнес улучшен до {cur_lvl + 1} ур.!", show_alert=True)


@router.callback_query(F.data.startswith("biz:claim:"))
async def cb_biz_claim(cb: CallbackQuery) -> None:
    bid = cb.data.split(":", 2)[2]
    ok, msg = await db.claim_biz_treasury(cb.from_user.id, bid)
    await cb.answer(msg[:180], show_alert=not ok)


# ==================== АУКЦИОН ====================


@router.message(F.text == "🏛 Аукцион")
async def cmd_auction(message: Message) -> None:
    pool = await db.get_pool()
    now = time.time()
    async with pool.acquire() as conn:
        rows = await conn.fetch("SELECT * FROM auctions WHERE status = 'active' AND ends_at > $1 ORDER BY auction_id DESC LIMIT 10", now)

    lines = [
        f"🏛 <b>Городской Аукцион</b> (длительность {AUCTION_DURATION_SEC//3600}ч, шаг перебива +10%)\n"
    ]
    btns: List[List[InlineKeyboardButton]] = []
    if not rows:
        lines.append("<i>Активных лотов сейчас нет.</i>")
    else:
        for a in rows:
            sym = "₽" if a["currency"] == "RUB" else "$"
            cur = float(a["current_bid"] or 0.0)
            min_p = float(a["min_price"])
            next_min = min_p if cur <= 0 else round(cur * AUCTION_MIN_OUTBID_MULT, 2)
            rem = _fmt_duration(float(a["ends_at"]) - now)
            lines.append(
                f"• <b>#{a['auction_id']}</b> {a['item_name']} (ост. {rem})\n"
                f"   Текущая: <b>{cur:,.2f} {sym}</b> · Мин. следующая: <b>{next_min:,.2f} {sym}</b>"
            )
            btns.append([InlineKeyboardButton(text=f"💰 Ставка на #{a['auction_id']} (от {next_min:,.0f} {sym})", callback_data=f"auc:bid:{a['auction_id']}")])

    btns.append(back_row("nav:menu"))
    await message.answer("\n".join(lines), reply_markup=InlineKeyboardMarkup(inline_keyboard=btns))


@router.callback_query(F.data.startswith("auc:bid:"))
async def cb_auc_bid(cb: CallbackQuery, state: FSMContext) -> None:
    aid = int(cb.data.split(":", 2)[2])
    await state.set_state(InputStates.auction_bid)
    await state.update_data(auction_id=aid)
    await cb.message.edit_text(f"Введите сумму вашей ставки для лота <b>#{aid}</b>:")
    await cb.answer()


@router.message(InputStates.auction_bid)
async def state_auc_bid(message: Message, state: FSMContext) -> None:
    data = await state.get_data()
    aid = int(data.get("auction_id") or 0)
    await state.clear()
    try:
        amt = float((message.text or "").replace(",", "."))
    except ValueError:
        await message.answer("❌ Некорректная ставка.")
        return
    await db.ensure_user(message.from_user.id, message.from_user.username or "", message.from_user.full_name or "Игрок")
    ok, msg, _, prev_bidder_id = await db.place_auction_bid(message.from_user.id, aid, amt)
    await message.answer(msg, reply_markup=main_reply_keyboard())
    if ok and prev_bidder_id and prev_bidder_id != message.from_user.id:
        try:
            await message.bot.send_message(
                prev_bidder_id,
                f"⚠️ Вашу ставку по лоту <b>#{aid}</b> перебили! Средства возвращены на ваш баланс.",
            )
        except Exception:
            pass


# ==================== БАНК И КАЗИНО ====================


@router.message(F.text == "🏦 Банк")
async def cmd_bank(message: Message) -> None:
    u = await db.ensure_user(message.from_user.id, message.from_user.username or "", message.from_user.full_name or "Игрок")
    periods, added = await db.accrue_bank_interest(message.from_user.id)
    if periods > 0:
        u = await db.get_user(message.from_user.id) or u
    inc_note = f"\n📈 Начислено процентов ({periods} пер.): <b>+{_fmt_rub(added)}</b>" if added > 0 else ""
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="➕ Положить ₽", callback_data="bank:dep"),
                InlineKeyboardButton(text="➖ Снять ₽", callback_data="bank:wd"),
            ],
            [
                InlineKeyboardButton(text=f"💱 Купить $ ({RUB_PER_USD:.0f} ₽)", callback_data="bank:buy_usd"),
                InlineKeyboardButton(text=f"💱 Продать $ ({RUB_PER_USD:.0f} ₽)", callback_data="bank:sell_usd"),
            ],
            back_row("nav:menu"),
        ]
    )
    await message.answer(
        f"🏦 <b>Центральный Банк</b>{inc_note}\n"
        f"💵 Наличные: <b>{_fmt_rub(u['rub'])}</b> · <b>{_fmt_usd(u['usd'])}</b>\n"
        f"🏛 На вкладе: <b>{_fmt_rub(u['bank_rub'])}</b> (+{BANK_INTEREST_RATE*100:.0f}% каждые {BANK_PERIOD_SEC//3600}ч)\n"
        f"Комиссии: пополнение {BANK_DEPOSIT_FEE*100:.0f}%, снятие {BANK_WITHDRAW_FEE*100:.0f}%.",
        reply_markup=kb,
    )


@router.callback_query(F.data == "bank:dep")
async def cb_bank_dep(cb: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(InputStates.bank_deposit)
    await cb.message.edit_text("Введите сумму в ₽ для пополнения вклада:")
    await cb.answer()


@router.message(InputStates.bank_deposit)
async def state_bank_dep(message: Message, state: FSMContext) -> None:
    await state.clear()
    try:
        amt = float((message.text or "").replace(",", "."))
    except ValueError:
        await message.answer("❌ Некорректная сумма.")
        return
    u = await db.ensure_user(message.from_user.id, message.from_user.username or "", message.from_user.full_name or "Игрок")
    if amt <= 0 or float(u["rub"]) < amt:
        await message.answer("❌ Недостаточно средств.")
        return
    fee = round(amt * BANK_DEPOSIT_FEE, 2)
    net = round(amt - fee, 2)
    await db.save_user_fields(
        message.from_user.id,
        {
            "rub": round(float(u["rub"]) - amt, 2),
            "bank_rub": round(float(u["bank_rub"]) + net, 2),
        },
    )
    await db.add_biz_treasury("biz_bank", fee)
    await message.answer(f"✅ На вклад зачислено: <b>{_fmt_rub(net)}</b> (комиссия {_fmt_rub(fee)}).")


@router.callback_query(F.data == "bank:wd")
async def cb_bank_wd(cb: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(InputStates.bank_withdraw)
    await cb.message.edit_text("Введите сумму в ₽ для снятия со вклада:")
    await cb.answer()


@router.message(InputStates.bank_withdraw)
async def state_bank_wd(message: Message, state: FSMContext) -> None:
    await state.clear()
    try:
        amt = float((message.text or "").replace(",", "."))
    except ValueError:
        await message.answer("❌ Некорректная сумма.")
        return
    u = await db.ensure_user(message.from_user.id, message.from_user.username or "", message.from_user.full_name or "Игрок")
    if amt <= 0 or float(u["bank_rub"]) < amt:
        await message.answer("❌ Недостаточно средств на вкладе.")
        return
    fee = round(amt * BANK_WITHDRAW_FEE, 2)
    net = round(amt - fee, 2)
    await db.save_user_fields(
        message.from_user.id,
        {
            "bank_rub": round(float(u["bank_rub"]) - amt, 2),
            "rub": round(float(u["rub"]) + net, 2),
        },
    )
    await db.add_biz_treasury("biz_bank", fee)
    await message.answer(f"✅ Снято со вклада: <b>{_fmt_rub(net)}</b> (комиссия {_fmt_rub(fee)}).")


@router.callback_query(F.data == "bank:buy_usd")
async def cb_bank_buy_usd(cb: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(InputStates.exchange_to_usd)
    await cb.message.edit_text(f"Курс: 1 $ = {RUB_PER_USD:.0f} ₽. Сколько $ хотите купить?")
    await cb.answer()


@router.message(InputStates.exchange_to_usd)
async def state_buy_usd(message: Message, state: FSMContext) -> None:
    await state.clear()
    try:
        usd_amt = float((message.text or "").replace(",", "."))
    except ValueError:
        await message.answer("❌ Некорректное число.")
        return
    rub_cost = round(usd_amt * RUB_PER_USD, 2)
    u = await db.ensure_user(message.from_user.id, message.from_user.username or "", message.from_user.full_name or "Игрок")
    if usd_amt <= 0 or float(u["rub"]) < rub_cost:
        await message.answer(f"❌ Нужно {_fmt_rub(rub_cost)}.")
        return
    await db.save_user_fields(
        message.from_user.id,
        {
            "rub": round(float(u["rub"]) - rub_cost, 2),
            "usd": round(float(u["usd"]) + usd_amt, 2),
        },
    )
    await message.answer(f"✅ Куплено <b>{_fmt_usd(usd_amt)}</b> за <b>{_fmt_rub(rub_cost)}</b>.")


@router.callback_query(F.data == "bank:sell_usd")
async def cb_bank_sell_usd(cb: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(InputStates.exchange_to_rub)
    await cb.message.edit_text(f"Курс: 1 $ = {RUB_PER_USD:.0f} ₽. Сколько $ хотите продать?")
    await cb.answer()


@router.message(InputStates.exchange_to_rub)
async def state_sell_usd(message: Message, state: FSMContext) -> None:
    await state.clear()
    try:
        usd_amt = float((message.text or "").replace(",", "."))
    except ValueError:
        await message.answer("❌ Некорректное число.")
        return
    u = await db.ensure_user(message.from_user.id, message.from_user.username or "", message.from_user.full_name or "Игрок")
    if usd_amt <= 0 or float(u["usd"]) < usd_amt:
        await message.answer("❌ Недостаточно долларов.")
        return
    rub_got = round(usd_amt * RUB_PER_USD, 2)
    await db.save_user_fields(
        message.from_user.id,
        {
            "usd": round(float(u["usd"]) - usd_amt, 2),
            "rub": round(float(u["rub"]) + rub_got, 2),
            "earned_rub": round(float(u["earned_rub"]) + rub_got, 2),
        },
    )
    await message.answer(f"✅ Продано <b>{_fmt_usd(usd_amt)}</b> и получено <b>{_fmt_rub(rub_got)}</b>.")


@router.message(F.text == "🎰 Казино")
async def cmd_casino(message: Message) -> None:
    u = await db.ensure_user(message.from_user.id, message.from_user.username or "", message.from_user.full_name or "Игрок")
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🃏 Блэкджек (ставка ₽)", callback_data="casino:bj_start")],
            [InlineKeyboardButton(text="🎲 Создать комнату костей", callback_data="casino:dice_create")],
            back_row("nav:menu"),
        ]
    )
    await message.answer(
        f"🎰 <b>Королевское Казино</b> · Баланс: <b>{_fmt_rub(u['rub'])}</b>",
        reply_markup=kb,
    )


@router.callback_query(F.data == "casino:bj_start")
async def cb_bj_start(cb: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(InputStates.bj_bet)
    await cb.message.edit_text("🃏 Введите ставку в ₽ для игры в Блэкджек:")
    await cb.answer()


@router.message(InputStates.bj_bet)
async def state_bj_bet(message: Message, state: FSMContext) -> None:
    await state.clear()
    try:
        bet = round(float((message.text or "").replace(",", ".")), 2)
    except ValueError:
        await message.answer("❌ Некорректная ставка.")
        return
    u = await db.ensure_user(message.from_user.id, message.from_user.username or "", message.from_user.full_name or "Игрок")
    if bet <= 0 or float(u["rub"]) < bet:
        await message.answer("❌ Недостаточно рублей для ставки.")
        return
    await db.save_user_fields(message.from_user.id, {"rub": round(float(u["rub"]) - bet, 2)})
    game = {
        "bet": bet,
        "player": [_draw_card(), _draw_card()],
        "dealer": [_draw_card(), _draw_card()],
    }
    ACTIVE_BJ_GAMES[message.from_user.id] = game
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="➕ Ещё (Hit)", callback_data="bj:hit"),
                InlineKeyboardButton(text="✋ Стоп (Stand)", callback_data="bj:stand"),
            ]
        ]
    )
    await message.answer(
        f"🃏 <b>Блэкджек</b> · Ставка: <b>{_fmt_rub(bet)}</b>\n"
        f"Ваши карты: {game['player']} (<b>{_bj_score(game['player'])}</b>)\n"
        f"Карта дилера: [{game['dealer'][0]}, ?]",
        reply_markup=kb,
    )


async def _finish_bj(user_id: int, game: Dict[str, Any], message: Message) -> None:
    bet = float(game["bet"])
    p_cards = game["player"]
    d_cards = game["dealer"]
    while _bj_score(d_cards) < 17:
        d_cards.append(_draw_card())
    p_sc = _bj_score(p_cards)
    d_sc = _bj_score(d_cards)
    u = await db.get_user(user_id) or {"rub": 0.0, "earned_rub": 0.0}

    if p_sc > 21 or (d_sc <= 21 and d_sc > p_sc):
        loss_tr = round(bet * BJ_LOSS_TREASURY_RATE, 2)
        await db.add_biz_treasury("biz_casino", loss_tr)
        res_text = f"❌ Вы проиграли <b>{_fmt_rub(bet)}</b> (Вы: {p_sc}, Дилер: {d_sc})."
    elif d_sc > 21 or p_sc > d_sc:
        gross = round(bet * 2.0, 2)
        win_tr = round(bet * BJ_WIN_TREASURY_RATE, 2)
        payout = round(gross - win_tr, 2)
        await db.add_biz_treasury("biz_casino", win_tr)
        await db.save_user_fields(
            user_id,
            {
                "rub": round(float(u["rub"]) + payout, 2),
                "earned_rub": round(float(u["earned_rub"]) + payout, 2),
            },
        )
        res_text = f"🏆 Победа! Выплата <b>+{_fmt_rub(payout)}</b> (Вы: {p_sc}, Дилер: {d_sc})."
    else:
        await db.save_user_fields(user_id, {"rub": round(float(u["rub"]) + bet, 2)})
        res_text = f"🤝 Ничья! Ставка <b>{_fmt_rub(bet)}</b> возвращена ({p_sc} : {d_sc})."

    ACTIVE_BJ_GAMES.pop(user_id, None)
    await message.edit_text(f"{res_text}\nВаши карты: {p_cards} · Дилер: {d_cards}")


@router.callback_query(F.data == "bj:hit")
async def cb_bj_hit(cb: CallbackQuery) -> None:
    game = ACTIVE_BJ_GAMES.get(cb.from_user.id)
    if not game:
        await cb.answer("Партия не найдена.", show_alert=True)
        return
    game["player"].append(_draw_card())
    if _bj_score(game["player"]) >= 21:
        await _finish_bj(cb.from_user.id, game, cb.message)
    else:
        kb = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(text="➕ Ещё (Hit)", callback_data="bj:hit"),
                    InlineKeyboardButton(text="✋ Стоп (Stand)", callback_data="bj:stand"),
                ]
            ]
        )
        await cb.message.edit_text(
            f"🃏 <b>Блэкджек</b> · Ставка: <b>{_fmt_rub(game['bet'])}</b>\n"
            f"Ваши карты: {game['player']} (<b>{_bj_score(game['player'])}</b>)\n"
            f"Карта дилера: [{game['dealer'][0]}, ?]",
            reply_markup=kb,
        )
    await cb.answer()


@router.callback_query(F.data == "bj:stand")
async def cb_bj_stand(cb: CallbackQuery) -> None:
    game = ACTIVE_BJ_GAMES.get(cb.from_user.id)
    if not game:
        await cb.answer("Партия не найдена.", show_alert=True)
        return
    await _finish_bj(cb.from_user.id, game, cb.message)
    await cb.answer()


@router.callback_query(F.data == "casino:dice_create")
async def cb_dice_create(cb: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(InputStates.dice_bet)
    await cb.message.edit_text("🎲 Введите ставку в ₽ для комнаты костей:")
    await cb.answer()


@router.message(InputStates.dice_bet)
async def state_dice_bet(message: Message, state: FSMContext) -> None:
    try:
        bet = round(float((message.text or "").replace(",", ".")), 2)
    except ValueError:
        await message.answer("❌ Некорректная ставка.")
        return
    if bet <= 0:
        await message.answer("❌ Ставка должна быть больше 0.")
        return
    await state.update_data(dice_bet=bet)
    await state.set_state(InputStates.dice_seats)
    await message.answer("Введите количество игроков в комнате (от 2 до 5):")


@router.message(InputStates.dice_seats)
async def state_dice_seats(message: Message, state: FSMContext) -> None:
    data = await state.get_data()
    await state.clear()
    try:
        seats = int((message.text or "").strip())
    except ValueError:
        await message.answer("❌ Введите число от 2 до 5.")
        return
    bet = float(data.get("dice_bet") or 0.0)
    await db.ensure_user(message.from_user.id, message.from_user.username or "", message.from_user.full_name or "Игрок")
    ok, msg, room_id = await db.create_dice_room(message.from_user.id, bet, max_seats=seats)
    if not ok or not room_id:
        await message.answer(msg)
        return
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=f"🎲 Войти в комнату #{room_id}", callback_data=f"dice:join:{room_id}")],
            [InlineKeyboardButton(text=f"▶️ Запустить досрочно #{room_id}", callback_data=f"dice:start:{room_id}")],
        ]
    )
    await message.answer(msg, reply_markup=kb)


@router.callback_query(F.data.startswith("dice:join:"))
async def cb_dice_join(cb: CallbackQuery) -> None:
    room_id = int(cb.data.split(":", 2)[2])
    await db.ensure_user(cb.from_user.id, cb.from_user.username or "", cb.from_user.full_name or "Игрок")
    ok, msg, finished = await db.join_dice_room(cb.from_user.id, room_id)
    await cb.answer(msg[:180], show_alert=not ok)
    if ok and finished:
        summary, all_pids = finished
        await db.record_quest_progress(cb.from_user.id, "dice_wins", 1)
        await cb.message.edit_text(summary)
        for pid in all_pids:
            if pid != cb.from_user.id:
                try:
                    await cb.message.bot.send_message(pid, summary)
                except Exception:
                    pass


@router.callback_query(F.data.startswith("dice:start:"))
async def cb_dice_start(cb: CallbackQuery) -> None:
    room_id = int(cb.data.split(":", 2)[2])
    ok, summary, all_pids = await db.finish_dice_room(room_id, cb.from_user.id)
    await cb.answer(summary[:180], show_alert=not ok)
    if ok:
        await db.record_quest_progress(cb.from_user.id, "dice_wins", 1)
        await cb.message.edit_text(summary)
        for pid in all_pids:
            if pid != cb.from_user.id:
                try:
                    await cb.message.bot.send_message(pid, summary)
                except Exception:
                    pass


# ==================== РЕЙТИНГИ, ГАЙДЫ И АДМИН-КОМАНДЫ ====================


@router.message(F.text == "🏆 Рейтинги")
async def cmd_top(message: Message) -> None:
    users = await db.get_all_users()
    top_rub = sorted(users, key=lambda x: float(x.get("earned_rub") or 0.0), reverse=True)[:10]
    lines = ["🏆 <b>Топ-10 игроков по заработку</b>\n"]
    for idx, u in enumerate(top_rub, start=1):
        lines.append(f"{idx}. {_user_mention(u)} — <b>{_fmt_rub(u['earned_rub'])}</b> (ур. {u['level']})")
    await message.answer("\n".join(lines), reply_markup=InlineKeyboardMarkup(inline_keyboard=[back_row("nav:menu")]))


@router.message(F.text == "📖 Гайды")
async def cmd_guides(message: Message) -> None:
    text = (
        "📖 <b>Справочник по механике игры</b>\n\n"
        "• <b>Кейсы и гарант:</b> машины и дома выпадают из <b>Автокейса</b> (₽), <b>Жилищного кейса</b> (₽) и <b>Элитного кейса</b> (250 $). "
        "В обычных кейсах: 70% обычный, 29% средний, 1% элитный; каждый 20-й кейс — гарант (95% средний / 5% элитный). В Элитном — только средний (90%) и элитный (10%).\n"
        "• <b>Магазин:</b> здесь продаются кейсы, аптечки HP, бустеры энергии/выносливости, ускорители КД и стартовые крафт-паки.\n"
        "• <b>Тюнинг и дубли:</b> прокачивайте машины и дома в профиле до 5 уровня, а лишние машины разбирайте за ₽ или осколки кейсов.\n"
        "• <b>Квесты и переводы:</b> выполняйте ежедневные задания в «🎯 Квесты» и переводите средства игрокам через <code>/pay @username сумма</code>."
    )
    await message.answer(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=[back_row("nav:menu")]))


@router.message(Command("give"))
async def cmd_admin_give(message: Message) -> None:
    if ADMIN_IDS and message.from_user.id not in ADMIN_IDS:
        return
    parts = (message.text or "").strip().split()
    if len(parts) < 4:
        await message.answer("Формат: <code>/give @user_или_ID rub|usd|case|item значение [кол-во]</code>")
        return
    target_u = await db.resolve_user(parts[1])
    if not target_u:
        await message.answer("❌ Пользователь не найден.")
        return
    uid = int(target_u["user_id"])
    kind = parts[2].lower()
    val = parts[3]
    qty = int(parts[4]) if len(parts) >= 5 and parts[4].isdigit() else 1

    if kind == "rub":
        await db.adjust_balance(uid, rub_delta=float(val), track_earned_rub=True)
    elif kind == "usd":
        await db.adjust_balance(uid, usd_delta=float(val))
    elif kind == "case" and val in CASES:
        cases = dict(target_u.get("cases") or {})
        cases[val] = int(cases.get(val, 0)) + qty
        await db.save_user_fields(uid, {"cases": cases})
    elif kind == "item":
        await db.give_item(uid, val, qty)
    else:
        await message.answer("❌ Неизвестный тип выдачи.")
        return

    await message.answer(f"✅ Выдано пользователю <code>{uid}</code>: {kind} = {val} (x{qty}).")


# ==================== ФОНОВЫЕ ЗАДАЧИ И ЗАПУСК ====================


async def background_loops(bot: Bot) -> None:
    while True:
        try:
            await db.process_expired_rentals()
            await db.process_daily_bank_treasury()
            notifs = await db.settle_expired_auctions()
            for n in notifs:
                try:
                    await bot.send_message(int(n["user_id"]), str(n["text"]))
                except Exception:
                    pass
        except Exception as exc:
            logger.exception("Ошибка в фоновом цикле: %s", exc)
        await asyncio.sleep(30)


async def main() -> None:
    await db.init()
    bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = Dispatcher()
    dp.include_router(router)
    bg_task = asyncio.create_task(background_loops(bot))
    try:
        await dp.start_polling(bot)
    finally:
        bg_task.cancel()
        await db.close()


if __name__ == "__main__":
    asyncio.run(main())
