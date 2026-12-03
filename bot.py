import asyncio
from datetime import datetime, timezone
import html
import json
import logging
import os
import time
from typing import Any, Dict, List, Optional, Tuple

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
    ADVANCED_JOB_IDS,
    AUCTION_MIN_OUTBID_MULT,
    BANK_DEPOSIT_FEE,
    BANK_INTEREST_RATE,
    BANK_PERIOD_SEC,
    BANK_WITHDRAW_FEE,
    BASIC_JOB_IDS,
    BUSINESSES,
    CARS,
    CASES,
    CRAFT_GRID_PATTERN,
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
    MAIN_MENU_LAYOUT,
    MARKET_FEE_RATE,
    MARKET_MAX_LOTS,
    MAX_ASSET_UPGRADE_LEVEL,
    MAX_BIZ_UPGRADE_LEVEL,
    MAX_LEVEL,
    MAX_REGULAR_BIZ_PER_USER,
    MONTH_PASS_PRICE_USD,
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
    STOREFRONT_LIMITED_BIZ_IDS,
    get_all_items_catalog,
    get_craft_chances_pct,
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

GUIDE_PAGES: List[str] = [
    (
        "📖 <b>Гайд — Страница 1/6: Старт, профиль и виталы</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "• <b>Наличные (₽ / $)</b>: наличные используются для покупок, ставок и переводов; часть денег можно положить на <b>вклад</b>.\n"
        "• <b>HP</b>: тратится на сменах (при неудаче или по завершении смены). Пополняется аптечками в Магазине.\n"
        "• <b>Энергия (⚡️) и Выносливость (💧)</b>: восстанавливаются автоматически по <b>+1 ед. каждые 60 сек.</b>, также пополняются бустерами в Магазине.\n"
        "• <b>Опыт и уровень</b>: растут за смены, кейсы, бонусы и квесты. Уровень повышает кубки и открывает новые работы."
    ),
    (
        "📖 <b>Гайд — Страница 2/6: Работы (Базовые и Продвинутые)</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "• <b>Базовые работы</b>: <b>Шахта</b>, <b>Завод</b>, <b>Ферма</b> — расходуют ⚡️ энергию.\n"
        "• <b>Продвинутые работы</b>: <b>Строитель</b>, <b>Механик</b>, <b>Тайнопоищик</b>, <b>Инкассатор</b>, <b>Дилер</b>, <b>Хакер</b> — расходуют 💧 выносливость.\n"
        "• Во время смены отображается живой прогресс-бар. Если смена успешна — вы получаете ₽, XP и шанс дропа ресурса.\n"
        "• Автомобили, недвижимость, крафт-инструменты и ускорители КД увеличивают оплату и сокращают время смены."
    ),
    (
        "📖 <b>Гайд — Страница 3/6: Ресурсы и Крафт</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "• <b>Ресурсы</b>: Древесина, Руда, Ткань, Детали, Реактивы, Кристаллы — падают на работах или покупаются в крафт-паках.\n"
        "• Для каждой из <b>9 профессий</b> есть свой рецепт и <b>6 редкостей</b> результата (от Обычного до Мифического).\n"
        "• Предмет той же профессии даёт полный эффект к ЗП и КД, а предметы других профессий — частичный бонус к ЗП.\n"
        "• <b>Мифический</b> инструмент даёт <b>x2 к ЗП и 0 сек. КД</b> (мгновенное завершение смены). Неудачный крафт сжигает ресурсы."
    ),
    (
        "📖 <b>Гайд — Страница 4/6: Кейсы, гарант и осколки</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "• <b>Автокейс</b> и <b>Жилищный кейс</b> имеют гарант каждый <b>20-й кейс</b> (повышенный шанс редкого/элитного класса).\n"
        "• <b>Элитный кейс</b> покупается за $ и выдаёт только редкие или элитные авто/недвижимость.\n"
        "• <b>Осколки кейсов</b> копятся при открытии кейсов и разборе крафт-предметов/дубликатов, а затем тратятся на крафт новых кейсов.\n"
        "• Авто и дома можно прокачивать по уровню и разбирать дубликаты на ₽ или осколки."
    ),
    (
        "📖 <b>Гайд — Страница 5/6: Бизнесы, Аукцион и Маркет</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "• <b>Обычные бизнесы</b>: 3 вида на витрине (до <b>3 шт.</b> каждого на аккаунт), приносят стабильный доход.\n"
        "• <b>Лимитированные бизнесы</b>: <b>Центральный Банк</b>, <b>Главный Маркет</b> и <b>Гранд Казино</b> на витрине + бизнесы под работы на <b>Аукционе</b>.\n"
        "• Лимитированный бизнес живёт ровно <b>14 дней</b>: после слёта деньги и <b>50% от ставки на аукционе</b> возвращаются владельцу, а повторно купить *именно этот* лимит нельзя <b>21 день</b>.\n"
        "• На <b>Маркете</b> можно торговать предметами, авто и домами (комиссия 5%) или сдавать крафт-предметы в <b>Аренду</b>."
    ),
    (
        "📖 <b>Гайд — Страница 6/6: Казино и Банк</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "• <b>Блэкджек</b>: можно выбрать быструю ставку (<b>30%</b>, <b>50%</b>, <b>Ва-банк</b>) или ввести свою (от 100 ₽). Доступны <b>Hit</b>, <b>Stand</b> и <b>Double</b>.\n"
        "• <b>Кости</b>: создавайте комнаты на 2–5 игроков или заходите в открытые. Побеждает наибольшая сумма броска (2–12).\n"
        f"• <b>Банк</b>: вклад начисляет <b>+{BANK_INTEREST_RATE * 100:g}%</b> каждые <b>{BANK_PERIOD_SEC // 3600} ч.</b> (с Месячным пропуском — на 15% выше).\n"
        f"• Комиссии банка: пополнение вклада <b>{BANK_DEPOSIT_FEE * 100:g}%</b>, снятие со вклада <b>{BANK_WITHDRAW_FEE * 100:g}%</b>."
    ),
]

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
    d = s // 86400
    h = (s % 86400) // 3600
    m = (s % 3600) // 60
    rem_s = s % 60
    if d > 0:
        return f"{d}д {h}ч"
    if h > 0:
        return f"{h}ч {m}м"
    if m > 0:
        return f"{m}м {rem_s}с"
    return f"{rem_s}с"


def _format_ts(ts: float) -> str:
    if ts <= 0:
        return "—"
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%d.%m %H:%M UTC")


async def _push_nav(state: FSMContext, view_key: str) -> None:
    data = await state.get_data()
    stack: List[str] = list(data.get("nav_stack") or [])
    if not stack or stack[-1] != view_key:
        stack.append(view_key)
        stack = stack[-15:]
    await state.update_data(nav_stack=stack)


async def _pop_prev_nav(state: FSMContext, current_key: str) -> Optional[str]:
    data = await state.get_data()
    stack: List[str] = list(data.get("nav_stack") or [])
    if stack and stack[-1] == current_key:
        stack.pop()
    prev_key = stack.pop() if stack else None
    await state.update_data(nav_stack=stack)
    return prev_key


# ==================== 1. ПРОФИЛЬ, БОНУС И ПЕРЕВОДЫ ====================


async def render_profile_text(user: Dict[str, Any], vitals_info: Optional[Dict[str, int]] = None) -> str:
    now = time.time()
    cups = await db.calculate_cups(user)
    bonus_state = await db.get_bonus_state(int(user["user_id"]))
    v_info = vitals_info or {"energy_next_sec": 60, "stamina_next_sec": 60}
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

    en_cur = int(user["energy"])
    en_max = int(user["max_energy"])
    st_cur = int(user["stamina"])
    st_max = int(user["max_stamina"])

    en_regen_line = (
        "⚡️ Восстановление энергии: <b>максимум</b>"
        if en_cur >= en_max
        else f"⚡️ Восстановление энергии: <b>+1 через {_format_duration_short(v_info['energy_next_sec'])}</b>"
    )
    st_regen_line = (
        "💧 Восстановление выносливости: <b>максимум</b>"
        if st_cur >= st_max
        else f"💧 Восстановление выносливости: <b>+1 через {_format_duration_short(v_info['stamina_next_sec'])}</b>"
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
        f"❤️ HP: <b>{user['hp']}/{user['max_hp']}</b> · ⚡️ Энергия: <b>{en_cur}/{en_max}</b> · 💧 Выносливость: <b>{st_cur}/{st_max}</b>\n"
        f"{en_regen_line}\n"
        f"{st_regen_line}\n"
        f"🎰 Гарант кейсов: Авто <b>{user['auto_pity']}/{PITY_GUARANTEE_EVERY}</b> · Дом <b>{user['house_pity']}/{PITY_GUARANTEE_EVERY}</b>\n"
        f"🧩 Осколки кейсов: <b>{user['case_shards']}</b>\n"
        f"🎟 Месячный пропуск: {pass_status}\n"
        f"{bonus_line}{active_job}\n\n"
        f"<b>Активные бустеры и эффекты:</b>\n{boosters_text}"
    )


def profile_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🎁 Бонус", callback_data="prof:bonus")],
            [
                InlineKeyboardButton(text="💸 Перевод", callback_data="prof:transfer"),
                InlineKeyboardButton(text="🚗 Гараж", callback_data="prof:garage"),
                InlineKeyboardButton(text="🏠 Жильё", callback_data="prof:houses"),
            ],
            [
                InlineKeyboardButton(text="📦 Кейсы", callback_data="prof:cases"),
                InlineKeyboardButton(text="🎒 Инвентарь", callback_data="prof:inv"),
            ],
            [InlineKeyboardButton(text="🎯 Квесты", callback_data="prof:quests")],
            [InlineKeyboardButton(text="🔄 Обновить", callback_data="prof:refresh")],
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
    v_info = await db.regen_vitals(message.from_user.id)
    fresh = await db.get_user(message.from_user.id) or user
    await _push_nav(state, "profile")
    await message.answer(await render_profile_text(fresh, v_info), reply_markup=profile_kb())


@dp.callback_query(F.data == "prof:refresh")
async def cb_profile_refresh(call: CallbackQuery) -> None:
    await call.answer()
    if not call.from_user or not call.message:
        return
    await db.accrue_bank_interest(call.from_user.id)
    user = await db.ensure_user(call.from_user.id, call.from_user.username or "", call.from_user.full_name or "Игрок")
    v_info = await db.regen_vitals(call.from_user.id)
    fresh = await db.get_user(call.from_user.id) or user
    await call.message.edit_text(await render_profile_text(fresh, v_info), reply_markup=profile_kb())


@dp.callback_query(F.data == "prof:bonus")
async def cb_profile_bonus(call: CallbackQuery) -> None:
    if not call.from_user or not call.message:
        await call.answer()
        return
    await db.ensure_user(call.from_user.id, call.from_user.username or "", call.from_user.full_name or "Игрок")
    ok, msg, _ = await db.claim_daily_bonus(call.from_user.id)
    await call.answer("Бонус получен!" if ok else "Пока недоступно", show_alert=not ok)
    v_info = await db.regen_vitals(call.from_user.id)
    user = await db.get_user(call.from_user.id)
    if user:
        await call.message.edit_text(f"{msg}\n\n" + await render_profile_text(user, v_info), reply_markup=profile_kb())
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
                [InlineKeyboardButton(text="🔨 Крафт", callback_data="craft:open")],
                [InlineKeyboardButton(text="⬅️ В профиль", callback_data="prof:refresh")],
            ]
        ),
    )


# ==================== 4. МАГАЗИН (ВЛОЖЕННЫЕ РАЗДЕЛЫ) ====================


def _shop_categories_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="📦 Кейсы", callback_data="shop:cat:case"),
                InlineKeyboardButton(text="⚡️ Бустеры", callback_data="shop:cat:boost"),
            ],
            [InlineKeyboardButton(text="🧰 Крафт-паки", callback_data="shop:cat:pack")],
            [
                InlineKeyboardButton(text="🎟 Пропуск/Мифики", callback_data="shop:cat:mythic"),
                InlineKeyboardButton(text="⭐️ Stars", callback_data="shop:cat:stars"),
            ],
        ]
    )


async def render_shop_home(user: Dict[str, Any]) -> Tuple[str, InlineKeyboardMarkup]:
    text = (
        f"🛒 <b>Магазин</b> · Баланс: <b>{float(user['rub']):,.2f} ₽</b> · <b>{float(user['usd']):,.2f} $</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "Выберите раздел, чтобы посмотреть товары и совершить покупку:"
    )
    return text, _shop_categories_kb()


async def render_shop_category(user: Dict[str, Any], cat_key: str) -> Tuple[str, InlineKeyboardMarkup]:
    rows: List[List[InlineKeyboardButton]] = []
    header = (
        f"🛒 <b>Магазин</b> · Баланс: <b>{float(user['rub']):,.2f} ₽</b> · <b>{float(user['usd']):,.2f} $</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
    )

    if cat_key == "case":
        lines = [header + "<b>📦 Кейсы:</b>"]
        for iid, cfg in SHOP_ITEMS.items():
            if cfg.get("category") != "case":
                continue
            sym = "₽" if cfg["currency"] == "RUB" else "$"
            lines.append(f"{cfg['emoji']} <b>{cfg['name']}</b> — <b>{float(cfg['price']):,.0f} {sym}</b>\n<i>{cfg['desc']}</i>")
            rows.append([InlineKeyboardButton(text=f"Купить {cfg['name']} · {float(cfg['price']):,.0f} {sym}", callback_data=f"shop:buy:{iid}")])

    elif cat_key == "boost":
        lines = [header + "<b>⚡️ Бустеры, аптечки HP и ускорители КД:</b>"]
        for iid, cfg in SHOP_ITEMS.items():
            if cfg.get("category") not in ("med", "boost", "cd"):
                continue
            sym = "₽" if cfg["currency"] == "RUB" else "$"
            lines.append(f"{cfg['emoji']} <b>{cfg['name']}</b> — <b>{float(cfg['price']):,.0f} {sym}</b>\n<i>{cfg['desc']}</i>")
            rows.append([InlineKeyboardButton(text=f"Купить {cfg['name']} · {float(cfg['price']):,.0f} {sym}", callback_data=f"shop:buy:{iid}")])

    elif cat_key == "pack":
        lines = [header + "<b>🧰 Крафт-наборы и паки ресурсов:</b>"]
        for iid, cfg in SHOP_ITEMS.items():
            if cfg.get("category") != "pack":
                continue
            sym = "₽" if cfg["currency"] == "RUB" else "$"
            lines.append(f"{cfg['emoji']} <b>{cfg['name']}</b> — <b>{float(cfg['price']):,.0f} {sym}</b>\n<i>{cfg['desc']}</i>")
            rows.append([InlineKeyboardButton(text=f"Купить {cfg['name']} · {float(cfg['price']):,.0f} {sym}", callback_data=f"shop:buy:{iid}")])

    elif cat_key == "mythic":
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

    rows.append([InlineKeyboardButton(text="⬅️ Назад в магазин", callback_data="shop:home")])
    return "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows)


@dp.message(F.text == "🛒 Магазин")
async def cmd_shop(message: Message, state: FSMContext) -> None:
    await state.clear()
    if not message.from_user:
        return
    user = await db.ensure_user(message.from_user.id, message.from_user.username or "", message.from_user.full_name or "Игрок")
    text, kb = await render_shop_home(user)
    await _push_nav(state, "shop_home")
    await message.answer(text, reply_markup=kb)


@dp.callback_query(F.data == "shop:home")
async def cb_shop_home(call: CallbackQuery, state: FSMContext) -> None:
    await call.answer()
    if not call.from_user or not call.message:
        return
    user = await db.ensure_user(call.from_user.id, call.from_user.username or "", call.from_user.full_name or "Игрок")
    text, kb = await render_shop_home(user)
    await _push_nav(state, "shop_home")
    await call.message.edit_text(text, reply_markup=kb)


@dp.callback_query(F.data.startswith("shop:cat:"))
async def cb_shop_cat(call: CallbackQuery, state: FSMContext) -> None:
    await call.answer()
    if not call.from_user or not call.message:
        return
    cat_key = call.data.split(":", 2)[2]
    user = await db.ensure_user(call.from_user.id, call.from_user.username or "", call.from_user.full_name or "Игрок")
    text, kb = await render_shop_category(user, cat_key)
    await _push_nav(state, f"shop_cat:{cat_key}")
    await call.message.edit_text(text, reply_markup=kb)


@dp.callback_query(F.data.startswith("shop:buy:"))
async def cb_shop_buy(call: CallbackQuery) -> None:
    if not call.from_user or not call.message:
        await call.answer()
        return
    item_id = call.data.split(":", 2)[2]
    cfg = SHOP_ITEMS.get(item_id)
    cat_key = "case"
    if cfg:
        c = cfg.get("category")
        if c in ("med", "boost", "cd"):
            cat_key = "boost"
        elif c == "pack":
            cat_key = "pack"
    ok, msg = await db.buy_shop_item(call.from_user.id, item_id, qty=1)
    await call.answer("Куплено!" if ok else "Ошибка", show_alert=not ok)
    user = await db.get_user(call.from_user.id)
    if user:
        text, kb = await render_shop_category(user, cat_key)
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
        text, kb = await render_shop_category(user, "mythic")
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
        text, kb = await render_shop_category(user, "mythic")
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


def _jobs_root_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="⚡️ Базовые", callback_data="job:tier:basic"),
                InlineKeyboardButton(text="💧 Продвинутые", callback_data="job:tier:advanced"),
                InlineKeyboardButton(text="🏠 Главное меню", callback_data="nav:main_menu"),
            ]
        ]
    )


def _jobs_tier_kb(user: Dict[str, Any], tier: str) -> InlineKeyboardMarkup:
    lvl = int(user.get("level") or 1)
    jid_list = BASIC_JOB_IDS if tier == "basic" else ADVANCED_JOB_IDS
    rows: List[List[InlineKeyboardButton]] = []
    for jid in jid_list:
        j = JOBS.get(jid)
        if not j:
            continue
        unlocked = lvl >= int(j["req_level"])
        lock_mark = "" if unlocked else f" 🔒{j['req_level']}ур."
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"{j['emoji']} {j['name']} ({j['pay_min']}–{j['pay_max']} ₽){lock_mark}",
                    callback_data=f"job:card:{jid}",
                )
            ]
        )
    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="job:back")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


async def render_jobs_root(user: Dict[str, Any], v_info: Optional[Dict[str, int]] = None) -> str:
    vi = v_info or {"energy_next_sec": 60, "stamina_next_sec": 60}
    return (
        "💼 <b>Работы</b>\n"
        f"Уровень: <b>{user['level']}</b> · ❤️ HP: <b>{user['hp']}/{user['max_hp']}</b>\n"
        f"⚡️ Энергия: <b>{user['energy']}/{user['max_energy']}</b> (+1 через {_format_duration_short(vi['energy_next_sec'])})\n"
        f"💧 Выносливость: <b>{user['stamina']}/{user['max_stamina']}</b> (+1 через {_format_duration_short(vi['stamina_next_sec'])})\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "Выберите категорию работ:"
    )


async def render_jobs_tier(user: Dict[str, Any], tier: str) -> str:
    label = "Базовые (Шахта, Завод, Ферма)" if tier == "basic" else "Продвинутые (6 профессий)"
    res_line = f"⚡️ Энергия: <b>{user['energy']}/{user['max_energy']}</b>" if tier == "basic" else f"💧 Выносливость: <b>{user['stamina']}/{user['max_stamina']}</b>"
    return (
        f"💼 <b>Работы — {label}</b>\n"
        f"Уровень: <b>{user['level']}</b> · ❤️ HP: <b>{user['hp']}/{user['max_hp']}</b> · {res_line}\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "Выберите работу:"
    )


def _job_card_kb(job_id: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="▶️ Начать смену", callback_data=f"job:start:{job_id}")],
            [InlineKeyboardButton(text="⬅️ Назад", callback_data="job:back")],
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
        elapsed = max(0.0, duration_sec - rem2)
        try:
            await live_msg.edit_text(
                f"⏳ <b>Смена идёт — {job['emoji']} {job['name']}</b>\n"
                f"{_progress_bar_str(elapsed, duration_sec)}\n"
                f"Осталось: <b>{rem2:.1f} сек.</b>"
            )
        except Exception:
            break

    rem_tail = ends_at - time.time()
    if rem_tail > 0:
        await asyncio.sleep(rem_tail)

    _, result_text = await db.complete_job_process(user_id=user_id, job_id=job_id)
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
    v_info = await db.regen_vitals(message.from_user.id)
    fresh = await db.get_user(message.from_user.id) or user
    await _push_nav(state, "jobs_root")
    await message.answer(await render_jobs_root(fresh, v_info), reply_markup=_jobs_root_kb())


@dp.callback_query(F.data == "nav:main_menu")
async def cb_main_menu(call: CallbackQuery, state: FSMContext) -> None:
    await call.answer()
    await state.clear()
    if not call.from_user or not call.message:
        return
    await _push_nav(state, "profile")
    await call.message.edit_text("🏠 <b>Главное меню</b>\nВыберите раздел на клавиатуре снизу или перейдите в Профиль:", reply_markup=profile_kb())


@dp.callback_query(F.data.startswith("job:tier:"))
async def cb_job_tier(call: CallbackQuery, state: FSMContext) -> None:
    await call.answer()
    if not call.from_user or not call.message:
        return
    tier = call.data.split(":", 2)[2]
    user = await db.ensure_user(call.from_user.id, call.from_user.username or "", call.from_user.full_name or "Игрок")
    await db.regen_vitals(call.from_user.id)
    fresh = await db.get_user(call.from_user.id) or user
    await _push_nav(state, f"jobs_tier:{tier}")
    await call.message.edit_text(await render_jobs_tier(fresh, tier), reply_markup=_jobs_tier_kb(fresh, tier))


@dp.callback_query(F.data.startswith("job:card:"))
async def cb_job_card(call: CallbackQuery, state: FSMContext) -> None:
    await call.answer()
    if not call.from_user or not call.message:
        return
    job_id = call.data.split(":", 2)[2]
    if job_id not in JOBS:
        return
    user = await db.ensure_user(call.from_user.id, call.from_user.username or "", call.from_user.full_name or "Игрок")
    await _push_nav(state, f"job_card:{job_id}")
    await call.message.edit_text(await render_job_card(user, job_id), reply_markup=_job_card_kb(job_id))


@dp.callback_query(F.data == "job:back")
async def cb_job_back(call: CallbackQuery, state: FSMContext) -> None:
    await call.answer()
    if not call.from_user or not call.message:
        return
    data = await state.get_data()
    stack: List[str] = list(data.get("nav_stack") or [])
    cur = stack[-1] if stack else "jobs_root"
    prev = await _pop_prev_nav(state, cur)
    user = await db.ensure_user(call.from_user.id, call.from_user.username or "", call.from_user.full_name or "Игрок")
    v_info = await db.regen_vitals(call.from_user.id)
    fresh = await db.get_user(call.from_user.id) or user

    if prev and prev.startswith("jobs_tier:"):
        tier = prev.split(":", 1)[1]
        await call.message.edit_text(await render_jobs_tier(fresh, tier), reply_markup=_jobs_tier_kb(fresh, tier))
    else:
        await call.message.edit_text(await render_jobs_root(fresh, v_info), reply_markup=_jobs_root_kb())


@dp.callback_query(F.data.startswith("job:start:"))
async def cb_job_start(call: CallbackQuery, bot: Bot) -> None:
    if not call.from_user or not call.message:
        await call.answer()
        return
    job_id = call.data.split(":", 2)[2]
    ok, msg, duration, instant_text = await db.start_job_process(call.from_user.id, job_id)
    if not ok:
        await call.answer(msg[:190], show_alert=True)
        return

    await call.answer("Смена запущена!")
    if duration <= 0.0:
        await call.message.answer(instant_text or "✅ Смена выполнена мгновенно!")
        return

    asyncio.create_task(
        _run_live_shift(
            bot=bot,
            chat_id=call.message.chat.id,
            user_id=call.from_user.id,
            job_id=job_id,
            duration_sec=duration,
        )
    )


# ==================== 6. КРАФТ: 9 ПРОФЕССИЙ + СЕТКА 3x3 + 6 РЕДКОСТЕЙ ====================


def _craft_grid_visual(job_id: str) -> str:
    recipe = JOB_CRAFT_RECIPES.get(job_id) or {}
    tokens: List[str] = []
    for rid, qty in recipe.items():
        r_name = RESOURCES.get(rid, {}).get("name", rid)
        tokens.append(f"{r_name} x{qty}")
    while len(tokens) < 9:
        tokens.append("·")

    rows_str: List[str] = ["📐 <b>Сетка крафта (3×3):</b>"]
    idx = 0
    for count in CRAFT_GRID_PATTERN:
        chunk = tokens[idx : idx + count]
        idx += count
        rows_str.append("  " + " | ".join(f"<code>{x}</code>" for x in chunk))
    return "\n".join(rows_str)


def _craft_jobs_kb() -> InlineKeyboardMarkup:
    rows: List[List[InlineKeyboardButton]] = []
    jids = list(CRAFTABLE_JOBS.keys())
    for i in range(0, len(jids), 3):
        chunk = jids[i : i + 3]
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"{JOB_EMOJI.get(jid, '🔨')} {CRAFTABLE_JOBS[jid]}",
                    callback_data=f"craft:job:{jid}",
                )
                for jid in chunk
            ]
        )
    rows.append([InlineKeyboardButton(text="📊 Шансы редкостей", callback_data="craft:chances")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


async def render_craft_job_card(user: Dict[str, Any], job_id: str) -> str:
    j_name = CRAFTABLE_JOBS[job_id]
    emo = JOB_EMOJI.get(job_id, "🔨")
    recipe = JOB_CRAFT_RECIPES.get(job_id) or {}
    inv = user.get("inventory") or {}

    lines = [
        f"🔨 <b>Крафт: {emo} {j_name}</b>",
        _craft_grid_visual(job_id),
        "━━━━━━━━━━━━━━━━━━━━",
        "<b>Требуемые ресурсы:</b>",
    ]
    for rid, need_q in recipe.items():
        have_q = int(inv.get(rid, 0))
        r_name = RESOURCES.get(rid, {}).get("name", rid)
        mark = "✅" if have_q >= need_q else "❌"
        lines.append(f"{mark} <b>{r_name}</b>: {have_q}/{need_q}")

    lines.append("\n<b>Возможные результаты (6 редкостей):</b>")
    for rar in RARITIES_ORDER:
        eff = RARITY_EFFECTS[rar]
        item_title = JOB_CRAFT_NAMES[job_id][rar]
        lines.append(f"• <b>{rar}</b> — <i>{item_title}</i> ({eff['desc']})")

    return "\n".join(lines)


def _craft_job_card_kb(job_id: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🔨 Скрафтить инструмент", callback_data=f"craft:do:{job_id}")],
            [InlineKeyboardButton(text="📊 Шансы редкостей", callback_data="craft:chances")],
            [InlineKeyboardButton(text="⬅️ К списку профессий", callback_data="craft:open")],
        ]
    )


@dp.message(F.text == "🔨 Крафт")
@dp.callback_query(F.data == "craft:open")
async def cmd_craft_open(event: Message | CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    from_user = event.from_user
    if not from_user:
        return
    user = await db.ensure_user(from_user.id, from_user.username or "", from_user.full_name or "Игрок")
    text = (
        "🔨 <b>Мастерская крафта (9 профессий)</b>\n"
        "Выберите профессию, чтобы увидеть сетку рецепта, ресурсы и скрафтить предмет одной из <b>6 редкостей</b>:"
    )
    if isinstance(event, CallbackQuery):
        await event.answer()
        if event.message:
            await event.message.edit_text(text, reply_markup=_craft_jobs_kb())
    else:
        await event.answer(text, reply_markup=_craft_jobs_kb())


@dp.callback_query(F.data.startswith("craft:job:"))
async def cb_craft_job_card(call: CallbackQuery) -> None:
    await call.answer()
    if not call.from_user or not call.message:
        return
    job_id = call.data.split(":", 2)[2]
    if job_id not in CRAFTABLE_JOBS:
        return
    user = await db.ensure_user(call.from_user.id, call.from_user.username or "", call.from_user.full_name or "Игрок")
    await call.message.edit_text(await render_craft_job_card(user, job_id), reply_markup=_craft_job_card_kb(job_id))


@dp.callback_query(F.data == "craft:chances")
async def cb_craft_chances(call: CallbackQuery) -> None:
    await call.answer()
    if not call.from_user or not call.message:
        return
    user = await db.ensure_user(call.from_user.id, call.from_user.username or "", call.from_user.full_name or "Игрок")
    has_pass = bool(user.get("has_pass"))
    chances = get_craft_chances_pct(has_pass=has_pass)
    lines = [
        f"📊 <b>Шансы крафта</b> ({'с Месячным пропуском' if has_pass else 'обычный режим'}):",
        "━━━━━━━━━━━━━━━━━━━━",
    ]
    for label, pct in chances.items():
        lines.append(f"• <b>{label}</b>: <b>{pct:g}%</b>")
    lines.append("\n<b>Бонусы редкостей:</b>")
    for rar in RARITIES_ORDER:
        eff = RARITY_EFFECTS[rar]
        lines.append(f"• <b>{rar}</b>: {eff['desc']}")

    await call.message.edit_text(
        "\n".join(lines),
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ К крафту", callback_data="craft:open")]]),
    )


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
            r_name = RESOURCES.get(rid, {}).get("name", rid)
            await call.answer(f"Не хватает ресурса: {r_name}", show_alert=True)
            return

    for rid, need_q in recipe.items():
        ok_t, err_t = await db.take_item(call.from_user.id, rid, int(need_q))
        if not ok_t:
            await call.answer(err_t, show_alert=True)
            return

    await db.record_quest_progress(call.from_user.id, "crafts", amount=1)
    rarity = roll_craft_rarity(has_pass=bool(user.get("has_pass")))
    await db.add_xp(call.from_user.id, 35)

    if not rarity:
        await call.answer("Неудача при крафте")
        fresh = await db.get_user(call.from_user.id) or user
        await call.message.edit_text(
            "💨 <b>Крафт не удался!</b> Ресурсы потрачены, но предмет собрать не удалось.\n\n"
            + await render_craft_job_card(fresh, job_id),
            reply_markup=_craft_job_card_kb(job_id),
        )
        return

    item_id = make_job_craft_id(job_id, rarity)
    await db.give_item(call.from_user.id, item_id, 1)
    item_title = JOB_CRAFT_NAMES[job_id][rarity]
    eff_desc = RARITY_EFFECTS[rarity]["desc"]
    await call.answer(f"Скрафчено: {rarity}!")
    fresh = await db.get_user(call.from_user.id) or user
    await call.message.edit_text(
        f"🎉 <b>Успешный крафт!</b>\n"
        f"Получен предмет: <b>{html.escape(item_title)}</b> [<b>{rarity}</b>]\n"
        f"Эффект: <b>{eff_desc}</b>\n\n"
        + await render_craft_job_card(fresh, job_id),
        reply_markup=_craft_job_card_kb(job_id),
    )


# ==================== 7. МАРКЕТ И АРЕНДА ====================


def _market_kb(lots: List[Dict[str, Any]], my_lots_count: int) -> InlineKeyboardMarkup:
    rows: List[List[InlineKeyboardButton]] = []
    for lot in lots[:8]:
        lid = int(lot["listing_id"])
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"🛒 #{lid} {lot['item_name']} x{lot['qty']} · {float(lot['price_rub']):,.0f} ₽",
                    callback_data=f"mkt:buy:{lid}",
                )
            ]
        )
    rows.append(
        [
            InlineKeyboardButton(text="➕ Выставить лот", callback_data="mkt:list_start"),
            InlineKeyboardButton(text=f"🗂 Мои лоты ({my_lots_count})", callback_data="mkt:my_lots"),
        ]
    )
    rows.append(
        [
            InlineKeyboardButton(text="🔑 Аренда крафта", callback_data="rent:open"),
            InlineKeyboardButton(text="🔄 Обновить", callback_data="mkt:open"),
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


async def render_market_text(user: Dict[str, Any], lots: List[Dict[str, Any]]) -> str:
    lines = [
        f"🛍 <b>Маркет</b> · Комиссия: <b>{MARKET_FEE_RATE * 100:g}%</b> · Баланс: <b>{float(user['rub']):,.2f} ₽</b>",
        "━━━━━━━━━━━━━━━━━━━━",
    ]
    if not lots:
        lines.append("Пока на маркете нет активных лотов.")
    else:
        for lot in lots[:8]:
            lines.append(
                f"• <b>#{lot['listing_id']}</b> — <b>{html.escape(str(lot['item_name']))}</b> x{lot['qty']} "
                f"— <b>{float(lot['price_rub']):,.0f} ₽</b>"
            )
    return "\n".join(lines)


@dp.message(F.text == "🛍 Маркет")
@dp.callback_query(F.data == "mkt:open")
async def cmd_market_open(event: Message | CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    from_user = event.from_user
    if not from_user:
        return
    user = await db.ensure_user(from_user.id, from_user.username or "", from_user.full_name or "Игрок")
    lots, my_cnt = await db.get_market_overview_data(from_user.id)
    text = await render_market_text(user, lots)
    kb = _market_kb(lots, my_cnt)
    if isinstance(event, CallbackQuery):
        await event.answer()
        if event.message:
            await event.message.edit_text(text, reply_markup=kb)
    else:
        await event.answer(text, reply_markup=kb)


@dp.callback_query(F.data.startswith("mkt:buy:"))
async def cb_market_buy(call: CallbackQuery) -> None:
    if not call.from_user or not call.message:
        await call.answer()
        return
    lid = int(call.data.split(":", 2)[2])
    ok, msg = await db.buy_market_listing(call.from_user.id, lid)
    await call.answer("Куплено!" if ok else "Ошибка", show_alert=not ok)
    user = await db.get_user(call.from_user.id)
    lots, my_cnt = await db.get_market_overview_data(call.from_user.id)
    if user:
        await call.message.edit_text(f"{msg}\n\n" + await render_market_text(user, lots), reply_markup=_market_kb(lots, my_cnt))
    else:
        await call.message.answer(msg)


@dp.callback_query(F.data == "mkt:my_lots")
async def cb_market_my_lots(call: CallbackQuery) -> None:
    await call.answer()
    if not call.from_user or not call.message:
        return
    lots = await db.get_user_market_lots(call.from_user.id)
    if not lots:
        await call.message.edit_text(
            "🗂 У вас нет выставленных лотов на маркете.",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ В маркет", callback_data="mkt:open")]]),
        )
        return
    lines = ["🗂 <b>Ваши лоты на маркете</b> (нажмите, чтобы снять с продажи):"]
    rows: List[List[InlineKeyboardButton]] = []
    for lot in lots:
        lid = int(lot["listing_id"])
        lines.append(f"• <b>#{lid}</b> — {lot['item_name']} x{lot['qty']} за <b>{float(lot['price_rub']):,.0f} ₽</b>")
        rows.append([InlineKeyboardButton(text=f"❌ Снять лот #{lid}", callback_data=f"mkt:cancel:{lid}")])
    rows.append([InlineKeyboardButton(text="⬅️ В маркет", callback_data="mkt:open")])
    await call.message.edit_text("\n".join(lines), reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


@dp.callback_query(F.data.startswith("mkt:cancel:"))
async def cb_market_cancel(call: CallbackQuery) -> None:
    if not call.from_user or not call.message:
        await call.answer()
        return
    lid = int(call.data.split(":", 2)[2])
    ok, msg = await db.cancel_market_listing(call.from_user.id, lid)
    await call.answer("Снято!" if ok else "Ошибка", show_alert=not ok)
    await cb_market_my_lots(call)


@dp.callback_query(F.data == "mkt:list_start")
async def cb_market_list_start(call: CallbackQuery) -> None:
    await call.answer()
    if not call.from_user or not call.message:
        return
    user = await db.ensure_user(call.from_user.id, call.from_user.username or "", call.from_user.full_name or "Игрок")
    rows: List[List[InlineKeyboardButton]] = []

    for it in db.get_inventory_summary(user):
        rows.append([InlineKeyboardButton(text=f"📦 {it['name']} (x{it['qty']})", callback_data=f"mkt:pick:inv:{it['id']}")])

    seen_cars: set[str] = set()
    for cid in (user.get("cars") or []):
        if cid not in seen_cars and cid in CARS:
            seen_cars.add(cid)
            rows.append([InlineKeyboardButton(text=f"🚗 {CARS[cid]['name']}", callback_data=f"mkt:pick:car:{cid}")])

    for hid, cnt in (user.get("houses") or {}).items():
        if int(cnt or 0) > 0 and hid in HOUSES:
            rows.append([InlineKeyboardButton(text=f"🏠 {HOUSES[hid]['class_name']} (x{cnt})", callback_data=f"mkt:pick:house:{hid}")])

    if not rows:
        await call.message.edit_text(
            "❌ У вас нет предметов, авто или недвижимости для выставления на маркет.",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ В маркет", callback_data="mkt:open")]]),
        )
        return

    rows.append([InlineKeyboardButton(text="⬅️ В маркет", callback_data="mkt:open")])
    await call.message.edit_text("➕ <b>Выберите актив для выставления на маркет:</b>", reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


@dp.callback_query(F.data.startswith("mkt:pick:"))
async def cb_market_pick(call: CallbackQuery, state: FSMContext) -> None:
    await call.answer()
    if not call.from_user or not call.message:
        return
    _, _, cat_kind, item_id = call.data.split(":", 3)
    await state.update_data(mkt_cat=cat_kind, mkt_item_id=item_id)
    await state.set_state(UserFlows.market_list_params)
    await call.message.answer(
        "Введите <b>количество</b> и <b>цену в ₽</b> через пробел (например: <code>2 5000</code>). Для авто всегда 1 шт.: <code>1 120000</code>\n"
        "Отправка <code>0</code> отменяет действие."
    )


@dp.callback_query(F.data.startswith("mkt:quick:"))
async def cb_market_quick(call: CallbackQuery, state: FSMContext) -> None:
    await call.answer()
    if not call.from_user or not call.message:
        return
    _, _, cat_kind, item_id = call.data.split(":", 3)
    await state.update_data(mkt_cat=cat_kind, mkt_item_id=item_id)
    await state.set_state(UserFlows.market_list_params)
    await call.message.answer(
        "Введите <b>количество</b> и <b>цену в ₽</b> через пробел (например: <code>1 85000</code>) или <code>0</code> для отмены:"
    )


@dp.message(UserFlows.market_list_params)
async def flow_market_list_params(message: Message, state: FSMContext) -> None:
    if not message.from_user:
        return
    raw = (message.text or "").strip().replace(",", ".")
    if raw == "0":
        await state.clear()
        await message.answer("Отменено.", reply_markup=main_reply_keyboard())
        return
    parts = raw.split()
    if len(parts) < 2:
        await message.answer("❌ Введите два числа через пробел: <code>кол-во цена_руб</code> (например: <code>1 15000</code>):")
        return
    try:
        qty = max(1, int(float(parts[0])))
        price = float(parts[1])
    except Exception:
        await message.answer("❌ Некорректный формат чисел. Пример: <code>1 15000</code>")
        return

    data = await state.get_data()
    cat_kind = str(data.get("mkt_cat") or "inv")
    item_id = str(data.get("mkt_item_id") or "")
    await state.clear()

    ok, msg = await db.add_market_listing(message.from_user.id, cat_kind, item_id, qty, price)
    await message.answer(msg, reply_markup=main_reply_keyboard())


@dp.callback_query(F.data == "rent:open")
async def cb_rent_open(call: CallbackQuery) -> None:
    await call.answer()
    if not call.from_user or not call.message:
        return
    await db.process_expired_rentals()
    pool = await db.get_pool()
    async with pool.acquire() as conn:
        rows = await conn.fetch("SELECT * FROM rentals WHERE status = 'open' ORDER BY rental_id DESC LIMIT 10")
    lots = [dict(r) for r in rows]

    lines = [
        "🔑 <b>Аренда крафт-предметов</b>",
        f"Срок аренды: от <b>{RENTAL_MIN_HOURS}</b> до <b>{RENTAL_MAX_HOURS} ч.</b>",
        "━━━━━━━━━━━━━━━━━━━━",
    ]
    kb_rows: List[List[InlineKeyboardButton]] = []
    if not lots:
        lines.append("Сейчас нет открытых предложений аренды.")
    else:
        for r in lots:
            rid = int(r["rental_id"])
            total = float(r["price_per_hour_rub"]) * int(r["duration_hours"])
            lines.append(
                f"• <b>#{rid}</b> — <b>{html.escape(str(r['item_name']))}</b> · "
                f"{float(r['price_per_hour_rub']):,.0f} ₽/ч × {r['duration_hours']}ч = <b>{total:,.0f} ₽</b>"
            )
            kb_rows.append([InlineKeyboardButton(text=f"🔑 Арендовать #{rid} ({total:,.0f} ₽)", callback_data=f"rent:take:{rid}")])

    kb_rows.append([InlineKeyboardButton(text="➕ Сдать свой крафт", callback_data="rent:create_pick")])
    kb_rows.append([InlineKeyboardButton(text="⬅️ В маркет", callback_data="mkt:open")])
    await call.message.edit_text("\n".join(lines), reply_markup=InlineKeyboardMarkup(inline_keyboard=kb_rows))


@dp.callback_query(F.data.startswith("rent:take:"))
async def cb_rent_take(call: CallbackQuery) -> None:
    if not call.from_user or not call.message:
        await call.answer()
        return
    rid = int(call.data.split(":", 2)[2])
    ok, msg = await db.take_rental(call.from_user.id, rid)
    await call.answer("Арендовано!" if ok else "Ошибка", show_alert=not ok)
    await cb_rent_open(call)


@dp.callback_query(F.data == "rent:create_pick")
async def cb_rent_create_pick(call: CallbackQuery) -> None:
    await call.answer()
    if not call.from_user or not call.message:
        return
    user = await db.ensure_user(call.from_user.id, call.from_user.username or "", call.from_user.full_name or "Игрок")
    craft_items = [it for it in db.get_inventory_summary(user) if it["kind"] == "craft"]
    if not craft_items:
        await call.message.edit_text(
            "❌ У вас нет крафт-предметов для сдачи в аренду.",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="rent:open")]]),
        )
        return
    rows = [[InlineKeyboardButton(text=f"🔨 {it['name']} (x{it['qty']})", callback_data=f"rent:pick_id:{it['id']}")] for it in craft_items]
    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="rent:open")])
    await call.message.edit_text("Выберите крафт-предмет для сдачи в аренду:", reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


@dp.callback_query(F.data.startswith("rent:pick_id:"))
async def cb_rent_pick_id(call: CallbackQuery, state: FSMContext) -> None:
    await call.answer()
    if not call.from_user or not call.message:
        return
    item_id = call.data.split(":", 2)[2]
    await state.update_data(rent_item_id=item_id)
    await state.set_state(UserFlows.rent_create_params)
    await call.message.answer(
        f"Введите <b>цену в ₽/час</b> и <b>срок в часах ({RENTAL_MIN_HOURS}..{RENTAL_MAX_HOURS})</b> через пробел.\n"
        "Пример: <code>2500 12</code> (или <code>0</code> для отмены):"
    )


@dp.message(UserFlows.rent_create_params)
async def flow_rent_create_params(message: Message, state: FSMContext) -> None:
    if not message.from_user:
        return
    raw = (message.text or "").strip().replace(",", ".")
    if raw == "0":
        await state.clear()
        await message.answer("Отменено.", reply_markup=main_reply_keyboard())
        return
    parts = raw.split()
    if len(parts) < 2:
        await message.answer("❌ Формат: <code>цена_за_час часы</code> (например: <code>2500 12</code>):")
        return
    try:
        pph = float(parts[0])
        hours = int(float(parts[1]))
    except Exception:
        await message.answer("❌ Некорректные числа. Пример: <code>2500 12</code>")
        return
    data = await state.get_data()
    item_id = str(data.get("rent_item_id") or "")
    await state.clear()

    ok, msg = await db.create_rental(message.from_user.id, item_id, pph, hours)
    await message.answer(msg, reply_markup=main_reply_keyboard())


# ==================== 8. АУКЦИОН (48 ЧАСОВ, СТАВКИ, ЛОТЫ РАБОТ) ====================


async def _get_active_auctions(limit: int = 10) -> List[Dict[str, Any]]:
    pool = await db.get_pool()
    now = time.time()
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            "SELECT * FROM auctions WHERE status = 'active' AND ends_at > $1 ORDER BY auction_id ASC LIMIT $2",
            now,
            int(limit),
        )
    return [dict(r) for r in rows]


def _auction_kb(lots: List[Dict[str, Any]]) -> InlineKeyboardMarkup:
    rows: List[List[InlineKeyboardButton]] = []
    for lot in lots[:8]:
        aid = int(lot["auction_id"])
        curr = str(lot.get("currency") or "RUB")
        sym = "$" if curr == "USD" else "₽"
        cur_bid = float(lot.get("current_bid") or 0.0)
        min_p = float(lot.get("min_price") or 0.0)
        price_disp = cur_bid if cur_bid > 0 else min_p
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"🏛 #{aid} {lot['item_name']} · {price_disp:,.0f} {sym}",
                    callback_data=f"auc:bid_start:{aid}",
                )
            ]
        )
    rows.append(
        [
            InlineKeyboardButton(text="➕ Выставить лот", callback_data="auc:create_type"),
            InlineKeyboardButton(text="🔄 Обновить", callback_data="auc:open"),
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


async def render_auction_text(user: Dict[str, Any], lots: List[Dict[str, Any]]) -> str:
    now = time.time()
    lines = [
        f"🏛 <b>Аукцион (48 часов)</b> · Баланс: <b>{float(user['rub']):,.2f} ₽</b> · <b>{float(user['usd']):,.2f} $</b>",
        f"Шаг перебития: минимум <b>x{AUCTION_MIN_OUTBID_MULT:g}</b> от текущей ставки.",
        "━━━━━━━━━━━━━━━━━━━━",
    ]
    if not lots:
        lines.append("Сейчас нет активных лотов.")
    else:
        for lot in lots[:8]:
            aid = int(lot["auction_id"])
            curr = str(lot.get("currency") or "RUB")
            sym = "$" if curr == "USD" else "₽"
            cur_bid = float(lot.get("current_bid") or 0.0)
            min_p = float(lot.get("min_price") or 0.0)
            rem_s = max(0.0, float(lot["ends_at"]) - now)
            bid_str = f"ставка <b>{cur_bid:,.2f} {sym}</b>" if cur_bid > 0 else f"старт <b>{min_p:,.2f} {sym}</b>"
            lines.append(
                f"• <b>#{aid}</b> — <b>{html.escape(str(lot['item_name']))}</b> · {bid_str} · ⏱ {_format_duration_short(rem_s)}"
            )
    return "\n".join(lines)


@dp.message(F.text == "🏛 Аукцион")
@dp.callback_query(F.data == "auc:open")
async def cmd_auction_open(event: Message | CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    from_user = event.from_user
    if not from_user:
        return
    await db.settle_expired_auctions()
    await db.process_expired_limited_businesses()
    user = await db.ensure_user(from_user.id, from_user.username or "", from_user.full_name or "Игрок")
    lots = await _get_active_auctions(10)
    text = await render_auction_text(user, lots)
    kb = _auction_kb(lots)
    if isinstance(event, CallbackQuery):
        await event.answer()
        if event.message:
            await event.message.edit_text(text, reply_markup=kb)
    else:
        await event.answer(text, reply_markup=kb)


@dp.callback_query(F.data.startswith("auc:bid_start:"))
async def cb_auction_bid_start(call: CallbackQuery, state: FSMContext) -> None:
    await call.answer()
    if not call.from_user or not call.message:
        return
    aid = int(call.data.split(":", 2)[2])
    pool = await db.get_pool()
    async with pool.acquire() as conn:
        lot = await conn.fetchrow("SELECT * FROM auctions WHERE auction_id = $1 AND status = 'active'", aid)
    if not lot:
        await call.message.answer("❌ Лот не найден или уже завершён.")
        return

    curr = str(lot["currency"] or "RUB")
    sym = "$" if curr == "USD" else "₽"
    cur_bid = float(lot["current_bid"] or 0.0)
    min_p = float(lot["min_price"] or 0.0)
    req_min = min_p if cur_bid <= 0 else round(cur_bid * AUCTION_MIN_OUTBID_MULT, 2)

    await state.update_data(auc_id=aid)
    await state.set_state(UserFlows.auction_bid_amount)
    await call.message.answer(
        f"🔨 <b>Ставка на лот #{aid}</b> ({html.escape(str(lot['item_name']))})\n"
        f"Минимальная ставка: <b>{req_min:,.2f} {sym}</b>\n"
        "Введите сумму вашей ставки (или <code>0</code> для отмены):"
    )


@dp.message(UserFlows.auction_bid_amount)
async def flow_auction_bid_amount(message: Message, state: FSMContext, bot: Bot) -> None:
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
        await message.answer("❌ Введите корректное число (например: <code>800000</code>):")
        return

    data = await state.get_data()
    aid = int(data["auc_id"])
    await state.clear()

    ok, msg, bidder_id, prev_bidder_id = await db.place_auction_bid(message.from_user.id, aid, amt)
    await message.answer(msg, reply_markup=main_reply_keyboard())

    if ok and prev_bidder_id and prev_bidder_id != bidder_id:
        try:
            await bot.send_message(
                chat_id=prev_bidder_id,
                text=f"⚠️ Вашу ставку по лоту аукциона <b>#{aid}</b> перебили! Зайдите в <b>🏛 Аукцион</b>, чтобы поднять ставку.",
            )
        except Exception:
            pass


@dp.callback_query(F.data == "auc:create_type")
async def cb_auction_create_type(call: CallbackQuery) -> None:
    await call.answer()
    if not call.from_user or not call.message:
        return
    await call.message.edit_text(
        "➕ <b>Что вы хотите выставить на аукцион?</b>",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(text="🏢 Лимитированный бизнес", callback_data="auc:pick_kind:biz"),
                    InlineKeyboardButton(text="🔨 Крафт-предмет", callback_data="auc:pick_kind:craft"),
                ],
                [InlineKeyboardButton(text="⬅️ В аукцион", callback_data="auc:open")],
            ]
        ),
    )


@dp.callback_query(F.data.startswith("auc:pick_kind:"))
async def cb_auction_pick_kind(call: CallbackQuery) -> None:
    await call.answer()
    if not call.from_user or not call.message:
        return
    kind = call.data.split(":", 2)[2]
    user = await db.ensure_user(call.from_user.id, call.from_user.username or "", call.from_user.full_name or "Игрок")
    rows: List[List[InlineKeyboardButton]] = []

    if kind == "biz":
        owned = user.get("businesses") or {}
        for bid, cnt in owned.items():
            if int(cnt or 0) > 0 and BUSINESSES.get(bid, {}).get("limited"):
                b_cfg = BUSINESSES[bid]
                rows.append([InlineKeyboardButton(text=f"{b_cfg['emoji']} {b_cfg['name']}", callback_data=f"auc:pick_item:biz:{bid}")])
    else:
        for it in db.get_inventory_summary(user):
            if it["kind"] == "craft":
                rows.append([InlineKeyboardButton(text=f"🔨 {it['name']} (x{it['qty']})", callback_data=f"auc:pick_item:craft:{it['id']}")])

    if not rows:
        await call.message.edit_text(
            "❌ У вас нет подходящих предметов/бизнесов для аукциона.",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="auc:create_type")]]),
        )
        return

    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="auc:create_type")])
    await call.message.edit_text("Выберите лот:", reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


@dp.callback_query(F.data.startswith("auc:pick_item:"))
async def cb_auction_pick_item(call: CallbackQuery, state: FSMContext) -> None:
    await call.answer()
    if not call.from_user or not call.message:
        return
    _, _, item_type, item_id = call.data.split(":", 3)
    await state.update_data(auc_item_type=item_type, auc_item_id=item_id)
    await state.set_state(UserFlows.auction_create_params)
    await call.message.answer(
        "Введите <b>стартовую цену</b> и валюту (<code>RUB</code> или <code>USD</code>) через пробел.\n"
        "Пример: <code>500000 RUB</code> или <code>120 USD</code> (или <code>0</code> для отмены):"
    )


@dp.message(UserFlows.auction_create_params)
async def flow_auction_create_params(message: Message, state: FSMContext) -> None:
    if not message.from_user:
        return
    raw = (message.text or "").strip().replace(",", ".")
    if raw == "0":
        await state.clear()
        await message.answer("Отменено.", reply_markup=main_reply_keyboard())
        return
    parts = raw.split()
    try:
        min_price = float(parts[0])
    except Exception:
        await message.answer("❌ Некорректная стартовая цена. Пример: <code>500000 RUB</code>")
        return
    curr = "USD" if (len(parts) > 1 and parts[1].upper() in ("USD", "$")) else "RUB"
    data = await state.get_data()
    item_type = str(data.get("auc_item_type") or "craft")
    item_id = str(data.get("auc_item_id") or "")
    await state.clear()

    ok, msg = await db.create_auction_lot(message.from_user.id, item_type, item_id, curr, min_price)
    await message.answer(msg, reply_markup=main_reply_keyboard())


# ==================== 9. БИЗНЕСЫ: ВИТРИНА, ЛИМИТЫ (14 ДНЕЙ / 21 ДЕНЬ КД), КАЗНА ====================


def _biz_menu_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="🏪 Обычные", callback_data="biz:tab:regular"),
                InlineKeyboardButton(text="💎 Лимитированные", callback_data="biz:tab:limited"),
            ],
            [
                InlineKeyboardButton(text="📂 Мои бизнесы", callback_data="biz:tab:mine"),
                InlineKeyboardButton(text="🏛 Аукцион работ", callback_data="auc:open"),
            ],
        ]
    )


async def render_biz_home(user: Dict[str, Any]) -> Tuple[str, InlineKeyboardMarkup]:
    owned = user.get("businesses") or {}
    owned_cnt = sum(int(v or 0) for v in owned.values())
    text = (
        f"🏢 <b>Бизнесы</b> · Баланс: <b>{float(user['rub']):,.2f} ₽</b> · Ваших бизнесов: <b>{owned_cnt}</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "• <b>Обычные</b>: до <b>3 шт.</b> каждого бизнеса на аккаунт.\n"
        "• <b>Лимитированные</b>: по <b>1 шт.</b> на сервер, живут <b>14 дней</b>, затем возвращают казну и 50% ставки аукциона; повторная покупка того же лимита — через <b>21 день</b>."
    )
    return text, _biz_menu_kb()


@dp.message(F.text == "🏢 Бизнесы")
@dp.callback_query(F.data == "biz:home")
async def cmd_biz_home(event: Message | CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    from_user = event.from_user
    if not from_user:
        return
    await db.process_expired_limited_businesses()
    user = await db.ensure_user(from_user.id, from_user.username or "", from_user.full_name or "Игрок")
    text, kb = await render_biz_home(user)
    if isinstance(event, CallbackQuery):
        await event.answer()
        if event.message:
            await event.message.edit_text(text, reply_markup=kb)
    else:
        await event.answer(text, reply_markup=kb)


@dp.callback_query(F.data.startswith("biz:tab:"))
async def cb_biz_tab(call: CallbackQuery) -> None:
    await call.answer()
    if not call.from_user or not call.message:
        return
    await db.process_expired_limited_businesses()
    tab = call.data.split(":", 2)[2]
    user = await db.ensure_user(call.from_user.id, call.from_user.username or "", call.from_user.full_name or "Игрок")
    owned = user.get("businesses") or {}
    lvls = user.get("biz_levels") or {}
    acq = user.get("biz_acquired") or {}
    cds = user.get("biz_cooldowns") or {}
    now = time.time()

    rows: List[List[InlineKeyboardButton]] = []
    if tab == "regular":
        lines = ["🏪 <b>Обычные бизнесы</b> (макс. <b>3 шт.</b> каждого на аккаунт):"]
        for bid in STOREFRONT_BIZ_IDS:
            cfg = BUSINESSES[bid]
            have = int(owned.get(bid, 0))
            lines.append(
                f"{cfg['emoji']} <b>{cfg['name']}</b> — <b>{float(cfg['price_rub']):,.0f} ₽</b> · "
                f"доход: {float(cfg['income_per_hr']):,.0f} ₽/ч · у вас: <b>{have}/{MAX_REGULAR_BIZ_PER_USER}</b>\n"
                f"<i>{cfg['desc']}</i>"
            )
            if have < MAX_REGULAR_BIZ_PER_USER:
                rows.append([InlineKeyboardButton(text=f"Купить {cfg['name']} ({float(cfg['price_rub']):,.0f} ₽)", callback_data=f"biz:buy:{bid}")])

    elif tab == "limited":
        lines = ["💎 <b>Лимитированные бизнесы на витрине</b> (1 шт. на сервер, срок 14 дней):"]
        overview = await db.get_limited_businesses_overview(STOREFRONT_LIMITED_BIZ_IDS)
        for item in overview:
            bid = item["biz_id"]
            owner_id = item.get("owner_id")
            cd_until = float(cds.get(bid) or 0.0)
            if owner_id:
                rem_str = _format_duration_short(float(item.get("left_sec") or 0.0))
                status_str = f"Занят: <b>{html.escape(str(item.get('owner_name') or owner_id))}</b> (осталось {rem_str})"
            elif cd_until > now:
                rem_d = max(1, int((cd_until - now + 86399) // 86400))
                status_str = f"🔒 Ваш КД: <b>{rem_d} дн.</b>"
            else:
                status_str = "🟢 Свободен для покупки"
            lines.append(
                f"{item['emoji']} <b>{item['name']}</b> — <b>{float(item['price_rub']):,.0f} ₽</b> · казна: <b>{float(item['treasury_rub']):,.0f} ₽</b>\n"
                f"   {status_str}"
            )
            if not owner_id and cd_until <= now:
                rows.append([InlineKeyboardButton(text=f"Купить {item['name']} ({float(item['price_rub']):,.0f} ₽)", callback_data=f"biz:buy:{bid}")])

    else:
        lines = ["📂 <b>Ваши бизнесы</b>:"]
        any_b = False
        for bid, cnt in owned.items():
            q = int(cnt or 0)
            if q <= 0 or bid not in BUSINESSES:
                continue
            any_b = True
            cfg = BUSINESSES[bid]
            b_lvl = int(lvls.get(bid, 1))
            extra_info = ""
            if cfg.get("limited"):
                acq_ts = float(acq.get(bid) or now)
                left_s = max(0.0, (acq_ts + 14 * 86400) - now)
                tr = await db.get_biz_treasury(bid)
                extra_info = f" · казна: <b>{tr:,.0f} ₽</b> · слетит через <b>{_format_duration_short(left_s)}</b>"
            lines.append(f"• {cfg['emoji']} <b>{cfg['name']}</b> (x{q}, {b_lvl}/{MAX_BIZ_UPGRADE_LEVEL} ур.){extra_info}")
            btn_row: List[InlineKeyboardButton] = []
            if b_lvl < MAX_BIZ_UPGRADE_LEVEL:
                up_cost = round(float(cfg["price_rub"]) * 0.45 * b_lvl, 2)
                btn_row.append(InlineKeyboardButton(text=f"📈 Ап {b_lvl+1} ({up_cost:,.0f} ₽)", callback_data=f"biz:up:{bid}"))
            if cfg.get("limited"):
                btn_row.append(InlineKeyboardButton(text="💰 Забрать казну", callback_data=f"biz:claim:{bid}"))
                btn_row.append(InlineKeyboardButton(text="🏛 На аукцион", callback_data=f"auc:pick_item:biz:{bid}"))
            if btn_row:
                rows.append(btn_row)
        if not any_b:
            lines.append("У вас пока нет бизнесов.")

    rows.append([InlineKeyboardButton(text="⬅️ Назад в бизнесы", callback_data="biz:home")])
    await call.message.edit_text("\n".join(lines), reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


@dp.callback_query(F.data.startswith("biz:buy:"))
async def cb_biz_buy(call: CallbackQuery) -> None:
    if not call.from_user or not call.message:
        await call.answer()
        return
    bid = call.data.split(":", 2)[2]
    ok, msg = await db.buy_business(call.from_user.id, bid)
    await call.answer("Куплено!" if ok else "Ошибка", show_alert=not ok)
    user = await db.get_user(call.from_user.id)
    if user:
        text, kb = await render_biz_home(user)
        await call.message.edit_text(f"{msg}\n\n" + text, reply_markup=kb)
    else:
        await call.message.answer(msg)


@dp.callback_query(F.data.startswith("biz:up:"))
async def cb_biz_upgrade(call: CallbackQuery) -> None:
    if not call.from_user or not call.message:
        await call.answer()
        return
    bid = call.data.split(":", 2)[2]
    ok, msg = await db.upgrade_business(call.from_user.id, bid)
    await call.answer(msg[:190], show_alert=not ok)
    call.data = "biz:tab:mine"
    await cb_biz_tab(call)


@dp.callback_query(F.data.startswith("biz:claim:"))
async def cb_biz_claim_treasury(call: CallbackQuery) -> None:
    if not call.from_user or not call.message:
        await call.answer()
        return
    bid = call.data.split(":", 2)[2]
    ok, msg = await db.claim_biz_treasury(call.from_user.id, bid)
    await call.answer(msg[:190], show_alert=not ok)
    call.data = "biz:tab:mine"
    await cb_biz_tab(call)


# ==================== 10. КАЗИНО: БЛЭКДЖЕК И КОСТИ ====================


def _casino_home_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="🃏 Блэкджек", callback_data="cas:bj_menu"),
                InlineKeyboardButton(text="🎲 Кости", callback_data="cas:dice_menu"),
            ]
        ]
    )


@dp.message(F.text == "🎰 Казино")
@dp.callback_query(F.data == "cas:home")
async def cmd_casino_home(event: Message | CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    from_user = event.from_user
    if not from_user:
        return
    user = await db.ensure_user(from_user.id, from_user.username or "", from_user.full_name or "Игрок")
    text = (
        f"🎰 <b>Казино</b> · Ваш баланс: <b>{float(user['rub']):,.2f} ₽</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "Выберите игру:\n"
        "• <b>🃏 Блэкджек</b> — быстрые ставки (30%, 50%, Ва-банк) или своя ставка.\n"
        "• <b>🎲 Кости</b> — комнаты на 2–5 игроков с общим банком."
    )
    if isinstance(event, CallbackQuery):
        await event.answer()
        if event.message:
            await event.message.edit_text(text, reply_markup=_casino_home_kb())
    else:
        await event.answer(text, reply_markup=_casino_home_kb())


def _bj_bet_kb(rub_bal: float) -> InlineKeyboardMarkup:
    b30 = max(100.0, round(rub_bal * 0.30, 2))
    b50 = max(100.0, round(rub_bal * 0.50, 2))
    b_all = max(100.0, round(rub_bal, 2))
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text=f"30% ({b30:,.0f} ₽)", callback_data=f"bj:start:{b30}"),
                InlineKeyboardButton(text=f"50% ({b50:,.0f} ₽)", callback_data=f"bj:start:{b50}"),
            ],
            [
                InlineKeyboardButton(text=f"🔥 Ва-банк ({b_all:,.0f} ₽)", callback_data=f"bj:start:{b_all}"),
                InlineKeyboardButton(text="✏️ Своя ставка", callback_data="bj:custom"),
            ],
            [InlineKeyboardButton(text="⬅️ В казино", callback_data="cas:home")],
        ]
    )


def _bj_turn_kb(can_double: bool) -> InlineKeyboardMarkup:
    row1 = [
        InlineKeyboardButton(text="🃏 Hit (Взять)", callback_data="bj:hit"),
        InlineKeyboardButton(text="✋ Stand (Хватит)", callback_data="bj:stand"),
    ]
    rows = [row1]
    if can_double:
        rows.append([InlineKeyboardButton(text="⚡️ Double (Удвоить)", callback_data="bj:double")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


@dp.callback_query(F.data == "cas:bj_menu")
async def cb_bj_menu(call: CallbackQuery) -> None:
    await call.answer()
    if not call.from_user or not call.message:
        return
    user = await db.ensure_user(call.from_user.id, call.from_user.username or "", call.from_user.full_name or "Игрок")
    rub_bal = float(user.get("rub") or 0.0)
    await call.message.edit_text(
        f"🃏 <b>Блэкджек</b> · Баланс: <b>{rub_bal:,.2f} ₽</b>\nВыберите ставку или введите свою:",
        reply_markup=_bj_bet_kb(rub_bal),
    )


@dp.callback_query(F.data.startswith("bj:start:"))
async def cb_bj_start(call: CallbackQuery) -> None:
    if not call.from_user or not call.message:
        await call.answer()
        return
    bet = float(call.data.split(":", 2)[2])
    ok, text, meta = await db.start_blackjack_game(call.from_user.id, bet)
    if not ok:
        await call.answer(text[:190], show_alert=True)
        return
    await call.answer("Раздача!")
    if meta and meta.get("finished"):
        await call.message.edit_text(
            text,
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🃏 Ещё раз", callback_data="cas:bj_menu")]]),
        )
    else:
        await call.message.edit_text(text, reply_markup=_bj_turn_kb(bool((meta or {}).get("can_double"))))


@dp.callback_query(F.data == "bj:custom")
async def cb_bj_custom(call: CallbackQuery, state: FSMContext) -> None:
    await call.answer()
    if not call.from_user or not call.message:
        return
    await state.set_state(UserFlows.bj_bet_amount)
    await call.message.answer("Введите сумму ставки в ₽ (минимум <code>100</code>, или <code>0</code> для отмены):")


@dp.message(UserFlows.bj_bet_amount)
async def flow_bj_bet_amount(message: Message, state: FSMContext) -> None:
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
        await message.answer("❌ Введите корректную сумму (например: <code>2500</code>):")
        return
    await state.clear()
    ok, text, meta = await db.start_blackjack_game(message.from_user.id, bet)
    if not ok:
        await message.answer(text, reply_markup=main_reply_keyboard())
        return
    if meta and meta.get("finished"):
        await message.answer(text, reply_markup=main_reply_keyboard())
    else:
        await message.answer(text, reply_markup=_bj_turn_kb(bool((meta or {}).get("can_double"))))


@dp.callback_query(F.data.in_({"bj:hit", "bj:stand", "bj:double"}))
async def cb_bj_action(call: CallbackQuery) -> None:
    if not call.from_user or not call.message:
        await call.answer()
        return
    act = call.data.split(":", 1)[1]
    if act == "hit":
        ok, text, meta = await db.hit_blackjack_game(call.from_user.id)
    elif act == "stand":
        ok, text, meta = await db.stand_blackjack_game(call.from_user.id)
    else:
        ok, text, meta = await db.double_blackjack_game(call.from_user.id)

    if not ok:
        await call.answer(text[:190], show_alert=True)
        return
    await call.answer()
    if meta and meta.get("finished"):
        await call.message.edit_text(
            text,
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🃏 Сыграть ещё", callback_data="cas:bj_menu")]]),
        )
    else:
        await call.message.edit_text(text, reply_markup=_bj_turn_kb(bool((meta or {}).get("can_double"))))


async def _render_dice_menu(user: Dict[str, Any]) -> Tuple[str, InlineKeyboardMarkup]:
    rooms = await db.get_open_dice_rooms(8)
    lines = [
        f"🎲 <b>Кости</b> · Ваш баланс: <b>{float(user['rub']):,.2f} ₽</b>",
        "━━━━━━━━━━━━━━━━━━━━",
    ]
    rows: List[List[InlineKeyboardButton]] = []
    if not rooms:
        lines.append("Открытых комнат пока нет — создайте свою!")
    else:
        for r in rooms:
            rid = int(r["room_id"])
            players = json.loads(r["players_json"] or "[]")
            max_s = int(r["max_seats"])
            bet = float(r["bet_rub"])
            lines.append(f"• Комната <b>#{rid}</b> — ставка <b>{bet:,.0f} ₽</b> ({len(players)}/{max_s} игроков)")
            rows.append([InlineKeyboardButton(text=f"🎲 Войти #{rid} ({bet:,.0f} ₽)", callback_data=f"dice:join:{rid}")])
            if len(players) >= 2:
                rows.append([InlineKeyboardButton(text=f"▶️ Завершить #{rid} сейчас", callback_data=f"dice:finish:{rid}")])

    rows.append(
        [
            InlineKeyboardButton(text="➕ Создать комнату", callback_data="dice:create"),
            InlineKeyboardButton(text="🔄 Обновить", callback_data="cas:dice_menu"),
        ]
    )
    rows.append([InlineKeyboardButton(text="⬅️ В казино", callback_data="cas:home")])
    return "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows)


@dp.callback_query(F.data == "cas:dice_menu")
async def cb_dice_menu(call: CallbackQuery) -> None:
    await call.answer()
    if not call.from_user or not call.message:
        return
    user = await db.ensure_user(call.from_user.id, call.from_user.username or "", call.from_user.full_name or "Игрок")
    text, kb = await _render_dice_menu(user)
    await call.message.edit_text(text, reply_markup=kb)


@dp.callback_query(F.data == "dice:create")
async def cb_dice_create(call: CallbackQuery, state: FSMContext) -> None:
    await call.answer()
    if not call.from_user or not call.message:
        return
    await state.set_state(UserFlows.dice_create_params)
    await call.message.answer(
        "Введите <b>ставку в ₽</b> (мин. 100) и <b>число игроков (2–5)</b> через пробел.\n"
        "Пример: <code>2000 3</code> (или <code>0</code> для отмены):"
    )


@dp.message(UserFlows.dice_create_params)
async def flow_dice_create_params(message: Message, state: FSMContext) -> None:
    if not message.from_user:
        return
    raw = (message.text or "").strip().replace(",", ".")
    if raw == "0":
        await state.clear()
        await message.answer("Отменено.", reply_markup=main_reply_keyboard())
        return
    parts = raw.split()
    if len(parts) < 2:
        await message.answer("❌ Формат: <code>ставка_руб кол_игроков</code> (например: <code>2000 3</code>):")
        return
    try:
        bet = float(parts[0])
        seats = int(float(parts[1]))
    except Exception:
        await message.answer("❌ Некорректные числа. Пример: <code>2000 3</code>")
        return
    await state.clear()
    ok, msg, _ = await db.create_dice_room(message.from_user.id, bet, seats)
    await message.answer(msg, reply_markup=main_reply_keyboard())


@dp.callback_query(F.data.startswith("dice:join:"))
async def cb_dice_join(call: CallbackQuery, bot: Bot) -> None:
    if not call.from_user or not call.message:
        await call.answer()
        return
    rid = int(call.data.split(":", 2)[2])
    ok, msg, settled = await db.join_dice_room(call.from_user.id, rid)
    if not ok:
        await call.answer(msg[:190], show_alert=True)
        return
    await call.answer("Готово!")
    if settled:
        summary_text, all_pids = settled
        for pid in all_pids:
            try:
                await bot.send_message(chat_id=pid, text=summary_text)
            except Exception:
                pass
    user = await db.get_user(call.from_user.id)
    if user:
        text, kb = await _render_dice_menu(user)
        await call.message.edit_text(f"{msg}\n\n" + text, reply_markup=kb)


@dp.callback_query(F.data.startswith("dice:finish:"))
async def cb_dice_finish(call: CallbackQuery, bot: Bot) -> None:
    if not call.from_user or not call.message:
        await call.answer()
        return
    rid = int(call.data.split(":", 2)[2])
    ok, summary_or_err, all_pids = await db.finish_dice_room(rid, requester_id=call.from_user.id)
    if not ok:
        await call.answer(summary_or_err[:190], show_alert=True)
        return
    await call.answer("Раунд завершён!")
    for pid in all_pids:
        try:
            await bot.send_message(chat_id=pid, text=summary_or_err)
        except Exception:
            pass
    user = await db.get_user(call.from_user.id)
    if user:
        text, kb = await _render_dice_menu(user)
        await call.message.edit_text(text, reply_markup=kb)


# ==================== 11. БАНК, КВЕСТЫ, РЕЙТИНГИ И ГАЙДЫ ====================


def _bank_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="📥 Пополнить вклад", callback_data="bank:dep"),
                InlineKeyboardButton(text="📤 Снять со вклада", callback_data="bank:wd"),
            ],
            [InlineKeyboardButton(text="🔄 Обновить", callback_data="bank:open")],
        ]
    )


async def render_bank_text(user: Dict[str, Any]) -> str:
    now = time.time()
    last_ts = float(user.get("last_bank_ts") or 0.0)
    rem_sec = max(0.0, BANK_PERIOD_SEC - ((now - last_ts) % BANK_PERIOD_SEC)) if last_ts > 0 else float(BANK_PERIOD_SEC)
    eff_rate = BANK_INTEREST_RATE * (1.15 if user.get("has_pass") else 1.0)
    return (
        f"🏦 <b>Банк</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"💵 Наличные: <b>{float(user['rub']):,.2f} ₽</b> · <b>{float(user['usd']):,.2f} $</b>\n"
        f"🏦 Вклад: <b>{float(user['bank_rub']):,.2f} ₽</b>\n"
        f"📈 Ставка вклада: <b>+{eff_rate * 100:g}%</b> каждые <b>{BANK_PERIOD_SEC // 3600} ч.</b>\n"
        f"⏳ Следующее начисление через: <b>{_format_duration_short(rem_sec)}</b>\n"
        f"💳 Комиссии: пополнение <b>{BANK_DEPOSIT_FEE * 100:g}%</b> · снятие <b>{BANK_WITHDRAW_FEE * 100:g}%</b>"
    )


@dp.message(F.text == "🏦 Банк")
@dp.callback_query(F.data == "bank:open")
async def cmd_bank_open(event: Message | CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    from_user = event.from_user
    if not from_user:
        return
    await db.ensure_user(from_user.id, from_user.username or "", from_user.full_name or "Игрок")
    await db.accrue_bank_interest(from_user.id)
    fresh = await db.get_user(from_user.id)
    if not fresh:
        return
    text = await render_bank_text(fresh)
    if isinstance(event, CallbackQuery):
        await event.answer()
        if event.message:
            await event.message.edit_text(text, reply_markup=_bank_kb())
    else:
        await event.answer(text, reply_markup=_bank_kb())


@dp.callback_query(F.data == "bank:dep")
async def cb_bank_dep(call: CallbackQuery, state: FSMContext) -> None:
    await call.answer()
    if not call.from_user or not call.message:
        return
    await state.set_state(UserFlows.bank_deposit)
    await call.message.answer(
        f"Введите сумму в ₽ для пополнения вклада (комиссия <b>{BANK_DEPOSIT_FEE * 100:g}%</b>, или <code>0</code> для отмены):"
    )


@dp.message(UserFlows.bank_deposit)
async def flow_bank_deposit(message: Message, state: FSMContext) -> None:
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
        await message.answer("❌ Введите корректную сумму (например: <code>5000</code>):")
        return
    await state.clear()
    ok, msg = await db.bank_deposit(message.from_user.id, amt)
    await message.answer(msg, reply_markup=main_reply_keyboard())


@dp.callback_query(F.data == "bank:wd")
async def cb_bank_wd(call: CallbackQuery, state: FSMContext) -> None:
    await call.answer()
    if not call.from_user or not call.message:
        return
    await state.set_state(UserFlows.bank_withdraw)
    await call.message.answer(
        f"Введите сумму в ₽ для снятия со вклада (комиссия <b>{BANK_WITHDRAW_FEE * 100:g}%</b>, или <code>0</code> для отмены):"
    )


@dp.message(UserFlows.bank_withdraw)
async def flow_bank_withdraw(message: Message, state: FSMContext) -> None:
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
        await message.answer("❌ Введите корректную сумму (например: <code>5000</code>):")
        return
    await state.clear()
    ok, msg = await db.bank_withdraw(message.from_user.id, amt)
    await message.answer(msg, reply_markup=main_reply_keyboard())


@dp.callback_query(F.data == "prof:quests")
async def cb_quests_menu(call: CallbackQuery) -> None:
    await call.answer()
    if not call.from_user or not call.message:
        return
    await db.ensure_user(call.from_user.id, call.from_user.username or "", call.from_user.full_name or "Игрок")
    quests = await db.get_or_refresh_quests(call.from_user.id)
    lines = ["🎯 <b>Ежедневные квесты</b>", "━━━━━━━━━━━━━━━━━━━━"]
    rows: List[List[InlineKeyboardButton]] = []
    for q in quests:
        prog = int(q["progress"])
        targ = int(q["target"])
        claimed = bool(q["claimed"])
        status_icon = "✅" if claimed else ("🎁" if prog >= targ else "⏳")
        lines.append(
            f"{status_icon} <b>{q['title']}</b> ({prog}/{targ}) — <i>{q['desc']}</i>\n"
            f"   Награда: <b>{q['reward_rub']:,.0f} ₽</b> · <b>{q['reward_shards']} оск.</b> · <b>+{q['reward_xp']} XP</b>"
        )
        if not claimed and prog >= targ:
            rows.append([InlineKeyboardButton(text=f"🎁 Забрать: {q['title']}", callback_data=f"quest:claim:{q['code']}")])
    rows.append([InlineKeyboardButton(text="⬅️ В профиль", callback_data="prof:refresh")])
    await call.message.edit_text("\n".join(lines), reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


@dp.callback_query(F.data.startswith("quest:claim:"))
async def cb_quest_claim(call: CallbackQuery) -> None:
    if not call.from_user or not call.message:
        await call.answer()
        return
    code = call.data.split(":", 2)[2]
    ok, msg = await db.claim_quest_reward(call.from_user.id, code)
    await call.answer(msg[:190], show_alert=not ok)
    await cb_quests_menu(call)


def _ratings_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="🏆 По кубкам", callback_data="top:cups"),
                InlineKeyboardButton(text="💎 По заработку", callback_data="top:earned"),
                InlineKeyboardButton(text="📈 По уровню", callback_data="top:level"),
            ]
        ]
    )


async def _render_top_text(mode: str) -> str:
    users = await db.get_all_users()
    scored: List[Tuple[float, str, str]] = []
    for u in users:
        name = html.escape(str(u.get("full_name") or "Игрок"))
        if mode == "earned":
            val = float(u.get("earned_rub") or 0.0)
            scored.append((val, name, f"{val:,.0f} ₽"))
        elif mode == "level":
            val = float(u.get("level") or 1) + float(u.get("xp") or 0) / 100_000.0
            scored.append((val, name, f"{int(u.get('level') or 1)} ур. ({int(u.get('xp') or 0)} XP)"))
        else:
            cups = float(await db.calculate_cups(u))
            scored.append((cups, name, f"{int(cups)} 🏆"))

    scored.sort(key=lambda x: x[0], reverse=True)
    title = {"earned": "💎 Топ по заработку", "level": "📈 Топ по уровню"}.get(mode, "🏆 Топ по кубкам")
    lines = [f"{title}", "━━━━━━━━━━━━━━━━━━━━"]
    medals = ["🥇", "🥈", "🥉"]
    for idx, (_, name, disp) in enumerate(scored[:10]):
        prefix = medals[idx] if idx < 3 else f"<b>{idx + 1}.</b>"
        lines.append(f"{prefix} {name} — <b>{disp}</b>")
    if not scored:
        lines.append("Пока нет участников.")
    return "\n".join(lines)


@dp.message(F.text == "🏆 Рейтинги")
async def cmd_ratings(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer(await _render_top_text("cups"), reply_markup=_ratings_kb())


@dp.callback_query(F.data.startswith("top:"))
async def cb_ratings_tab(call: CallbackQuery) -> None:
    await call.answer()
    if not call.message:
        return
    mode = call.data.split(":", 1)[1]
    await call.message.edit_text(await _render_top_text(mode), reply_markup=_ratings_kb())


def _guide_kb(page_idx: int) -> InlineKeyboardMarkup:
    total = len(GUIDE_PAGES)
    prev_i = (page_idx - 1) % total
    next_i = (page_idx + 1) % total
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="⬅️ Назад", callback_data=f"guide:page:{prev_i}"),
                InlineKeyboardButton(text=f"{page_idx + 1}/{total}", callback_data="guide:noop"),
                InlineKeyboardButton(text="Далее ➡️", callback_data=f"guide:page:{next_i}"),
            ]
        ]
    )


@dp.message(F.text == "📖 Гайды")
async def cmd_guides(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer(GUIDE_PAGES[0], reply_markup=_guide_kb(0))


@dp.callback_query(F.data.startswith("guide:page:"))
async def cb_guide_page(call: CallbackQuery) -> None:
    await call.answer()
    if not call.message:
        return
    idx = int(call.data.split(":", 2)[2]) % len(GUIDE_PAGES)
    await call.message.edit_text(GUIDE_PAGES[idx], reply_markup=_guide_kb(idx))


@dp.callback_query(F.data == "guide:noop")
async def cb_guide_noop(call: CallbackQuery) -> None:
    await call.answer()


# ==================== 12. ФОНОВЫЕ ЗАДАЧИ И HTTP-СЕРВЕР ДЛЯ RENDER ====================


async def _background_maintenance_loop(bot: Bot) -> None:
    while True:
        await asyncio.sleep(300)
        try:
            await db.process_expired_rentals()
            await db.process_daily_bank_treasury()
            await db.cleanup_stale_dice_rooms(max_age_sec=3600.0)

            auc_notes = await db.settle_expired_auctions()
            biz_notes = await db.process_expired_limited_businesses()
            for n in auc_notes + biz_notes:
                try:
                    await bot.send_message(chat_id=int(n["user_id"]), text=str(n["text"]))
                except Exception:
                    pass
        except Exception as exc:
            logger.exception("Ошибка в фоновом цикле обслуживания: %s", exc)


async def _start_web_health_server() -> web.AppRunner:
    async def health_handler(_request: web.Request) -> web.Response:
        return web.Response(text="OK", status=200)

    app = web.Application()
    app.router.add_get("/", health_handler)
    app.router.add_get("/health", health_handler)
    runner = web.AppRunner(app)
    await runner.setup()
    port = int(os.getenv("PORT", "10000"))
    site = web.TCPSite(runner, host="0.0.0.0", port=port)
    await site.start()
    return runner


async def main() -> None:
    bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    await db.init()

    web_runner = await _start_web_health_server()
    bg_task = asyncio.create_task(_background_maintenance_loop(bot))

    try:
        await dp.start_polling(bot)
    finally:
        bg_task.cancel()
        try:
            await bg_task
        except asyncio.CancelledError:
            pass
        await web_runner.cleanup()
        await db.close()
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
