import asyncio
import json
import os
import random
import time
from typing import Dict, List, Optional

from aiohttp import web
from aiogram import Bot, Dispatcher, F
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command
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
    AUCTION_OUTBID_WINDOW_SEC,
    BUSINESSES,
    CARS,
    CRAFT_NOTHING_CHANCE_PCT,
    CRAFT_PASS_NOTHING_CHANCE_PCT,
    CRAFTABLE_JOBS,
    FOOD_ITEMS,
    HOUSES,
    JOB_CRAFT_COST,
    JOB_CRAFT_NAMES,
    JOB_EMOJI,
    JOBS,
    LEVEL_BONUSES,
    LEVEL_XP_THRESHOLDS,
    MAX_LEVEL,
    MONTH_PASS_DURATION_SEC,
    MONTH_PASS_PRICE_USD,
    MYTHIC_DROP_CHANCE_PCT,
    MYTHIC_SHOP_PRICE_USD,
    RARITIES_ORDER,
    RARITY_EFFECTS,
    RARITY_NON_MYTHIC_BASE_WEIGHTS,
    RARITY_NON_MYTHIC_PASS_WEIGHTS,
    RESOURCES,
    RUB_PER_USD,
    SHOP_CRAFT_ITEMS,
    STOREFRONT_BIZ_IDS,
    Database,
    get_all_items_catalog,
    make_job_craft_id,
)

BOT_TOKEN = (os.getenv("BOT_TOKEN") or "").strip()
_raw_admin_id = (os.getenv("ADMIN_USER_ID") or "").strip()
ADMIN_USER_ID: Optional[int] = int(_raw_admin_id) if _raw_admin_id.isdigit() else None

MAX_BIZ_UPGRADE_LEVEL = 5
MAX_HOUSES_TOTAL = 15

ROOKIE_REGEN_STEP = 1
ROOKIE_REGEN_INTERVAL_SEC = 120
MAIN_REGEN_STEP = 1
MAIN_REGEN_INTERVAL_SEC = 180

HACKER_JOB_ID = "job_hacker"
HACKER_DROP_CHANCE_PCT = 5.0
HACKER_DROP_USD = 5.0

STARS_USD_PACKAGES: List[tuple[int, int]] = [
    (10, 10),
    (50, 45),
    (100, 80),
    (250, 190),
    (500, 360),
    (750, 510),
    (1000, 650),
]

LIMITED_BIZ_IDS: List[str] = [
    bid for bid, cfg in BUSINESSES.items() if cfg.get("limited")
]

BIZ_UPGRADE_RULES: Dict[int, tuple[float, float]] = {
    1: (80.0, 0.5),
    2: (60.0, 1.0),
    3: (40.0, 1.8),
    4: (20.0, 3.0),
}

CASES_CONFIG: Dict[str, dict] = {
    "case_car_common": {
        "id": "case_car_common",
        "kind": "car",
        "name": "Обычный автокейс",
        "emoji": "🚘",
        "currency": "RUB",
        "price": 150_000.0,
        "chances": [("low", 60.0), ("mid", 35.0), ("prem", 5.0)],
    },
    "case_car_lux": {
        "id": "case_car_lux",
        "kind": "car",
        "name": "Люксовый автокейс",
        "emoji": "🏎",
        "currency": "USD",
        "price": 240.0,
        "chances": [("mid", 90.0), ("prem", 10.0)],
    },
    "case_house_common": {
        "id": "case_house_common",
        "kind": "house",
        "name": "Обычный домокейс",
        "emoji": "🏘",
        "currency": "RUB",
        "price": 200_000.0,
        "chances": [("low", 60.0), ("mid", 35.0), ("prem", 5.0)],
    },
    "case_house_lux": {
        "id": "case_house_lux",
        "kind": "house",
        "name": "Люксовый домокейс",
        "emoji": "🏰",
        "currency": "USD",
        "price": 240.0,
        "chances": [("mid", 90.0), ("prem", 10.0)],
    },
}

db = Database()
dp = Dispatcher()


class GameStates(StatesGroup):
    bank_deposit = State()
    bank_withdraw = State()
    bj_custom_bet = State()
    dice_create_input = State()
    market_custom_qty = State()
    market_custom_price = State()
    rental_custom_price = State()
    auction_custom_min = State()
    auction_custom_bid = State()
    admin_give_self = State()
    admin_give_other = State()


ACTIVE_BJ: Dict[int, Dict[str, object]] = {}
BJ_LOCKS: Dict[int, asyncio.Lock] = {}
JOB_LOCKS: Dict[int, asyncio.Lock] = {}
STARS_LOCKS: Dict[int, asyncio.Lock] = {}
PROCESSED_STARS_CHARGES: set[str] = set()

PROFILE_LIVE_MSG: Dict[int, tuple[int, int]] = {}
PROFILE_LIVE_TASKS: Dict[int, asyncio.Task] = {}


def stop_profile_live_update(user_id: int) -> None:
    PROFILE_LIVE_MSG.pop(user_id, None)
    task = PROFILE_LIVE_TASKS.pop(user_id, None)
    if task is not None and not task.done():
        task.cancel()


async def _profile_live_worker(bot: Bot, user_id: int, chat_id: int, message_id: int) -> None:
    try:
        while True:
            await asyncio.sleep(5)
            if PROFILE_LIVE_MSG.get(user_id) != (chat_id, message_id):
                break
            user = await db.get_user(user_id)
            if not user:
                break
            user = await sync_user_energy(user)
            text, kb = build_profile_text_and_kb(user)
            try:
                await bot.edit_message_text(
                    chat_id=chat_id,
                    message_id=message_id,
                    text=text,
                    reply_markup=kb,
                    parse_mode="HTML",
                )
            except TelegramBadRequest as e:
                if "message is not modified" in str(e).lower():
                    continue
                break
            except Exception:
                break
    except asyncio.CancelledError:
        pass
    finally:
        if PROFILE_LIVE_MSG.get(user_id) == (chat_id, message_id):
            PROFILE_LIVE_MSG.pop(user_id, None)
        PROFILE_LIVE_TASKS.pop(user_id, None)


def start_profile_live_update(bot: Bot, user_id: int, chat_id: int, message_id: int) -> None:
    stop_profile_live_update(user_id)
    PROFILE_LIVE_MSG[user_id] = (chat_id, message_id)
    PROFILE_LIVE_TASKS[user_id] = asyncio.create_task(
        _profile_live_worker(bot, user_id, chat_id, message_id)
    )


def _get_bj_lock(user_id: int) -> asyncio.Lock:
    lock = BJ_LOCKS.get(user_id)
    if lock is None:
        lock = asyncio.Lock()
        BJ_LOCKS[user_id] = lock
    return lock


def _get_job_lock(user_id: int) -> asyncio.Lock:
    lock = JOB_LOCKS.get(user_id)
    if lock is None:
        lock = asyncio.Lock()
        JOB_LOCKS[user_id] = lock
    return lock


def _get_stars_lock(user_id: int) -> asyncio.Lock:
    lock = STARS_LOCKS.get(user_id)
    if lock is None:
        lock = asyncio.Lock()
        STARS_LOCKS[user_id] = lock
    return lock


def is_admin(user_id: Optional[int]) -> bool:
    return ADMIN_USER_ID is not None and user_id == ADMIN_USER_ID


def main_reply_kb(user_id: Optional[int] = None) -> ReplyKeyboardMarkup:
    rows: List[List[KeyboardButton]] = [
        [
            KeyboardButton(text="👤 Профиль"),
            KeyboardButton(text="💼 Работы"),
            KeyboardButton(text="🔨 Крафт"),
        ],
        [
            KeyboardButton(text="🛒 Магазин"),
            KeyboardButton(text="🎰 Казино"),
        ],
        [
            KeyboardButton(text="🛍 Маркет"),
            KeyboardButton(text="🏢 Бизнесы"),
            KeyboardButton(text="🏛 Аукцион"),
        ],
        [
            KeyboardButton(text="🏆 Рейтинги"),
            KeyboardButton(text="ℹ️ Информация"),
        ],
    ]
    if is_admin(user_id):
        rows.append([KeyboardButton(text="🛠 Админка")])

    return ReplyKeyboardMarkup(
        keyboard=rows,
        resize_keyboard=True,
        input_field_placeholder="Выберите раздел...",
    )


async def _ack_cb_instant(cb: CallbackQuery, alert: bool = False, notice: Optional[str] = None) -> None:
    try:
        if notice:
            await cb.answer(notice, show_alert=alert, cache_time=0)
        else:
            await cb.answer(show_alert=alert, cache_time=0)
    except Exception:
        pass


async def send_fast(
    target: Message | CallbackQuery,
    text: str,
    reply_markup: Optional[InlineKeyboardMarkup] = None,
    alert: bool = False,
    delete_prev_inline: bool = True,
    keep_profile_live: bool = False,
    already_acked: bool = False,
) -> Optional[Message]:
    uid = target.from_user.id if target.from_user else None
    if uid is not None and not keep_profile_live:
        stop_profile_live_update(uid)

    if isinstance(target, CallbackQuery):
        if not already_acked:
            await _ack_cb_instant(target, alert=alert)

        msg = target.message
        if msg is None:
            return None

        if delete_prev_inline:
            try:
                edited = await msg.edit_text(text=text, reply_markup=reply_markup, parse_mode="HTML")
                return edited if isinstance(edited, Message) else msg
            except TelegramBadRequest as e:
                if "message is not modified" in str(e).lower():
                    if reply_markup is not None:
                        try:
                            await msg.edit_reply_markup(reply_markup=reply_markup)
                        except TelegramBadRequest:
                            pass
                    return msg
            except Exception:
                pass

        return await msg.answer(text=text, reply_markup=reply_markup, parse_mode="HTML")
    else:
        return await target.answer(text=text, reply_markup=reply_markup, parse_mode="HTML")


def format_duration(seconds: float) -> str:
    sec = max(0, int(seconds))
    h = sec // 3600
    m = (sec % 3600) // 60
    s = sec % 60
    if h > 0:
        return f"{h}ч {m}м {s}с"
    if m > 0:
        return f"{m}м {s}с"
    return f"{s}с"


def calc_energy_regen_info(
    cur_val: int,
    max_val: int,
    step: int,
    interval_sec: int,
    last_ts: float,
    now_ts: Optional[float] = None,
) -> Dict[str, object]:
    now = time.time() if now_ts is None else now_ts
    cur = max(0, int(cur_val))
    mx = max(1, int(max_val))
    last = float(last_ts or now)

    if cur >= mx:
        return {
            "cur": mx,
            "max": mx,
            "gain_now": 0,
            "unit_val": step,
            "next_in_sec": 0,
            "full_in_sec": 0,
            "is_full": True,
        }

    elapsed = max(0.0, now - last)
    ticks_passed = int(elapsed // interval_sec)
    gain_now = min(mx - cur, ticks_passed * step)
    projected_cur = min(mx, cur + gain_now)

    if projected_cur >= mx:
        return {
            "cur": mx,
            "max": mx,
            "gain_now": gain_now,
            "unit_val": step,
            "next_in_sec": 0,
            "full_in_sec": 0,
            "is_full": True,
        }

    rem_to_next = interval_sec - (elapsed % interval_sec)
    if rem_to_next <= 0:
        rem_to_next = float(interval_sec)

    missing_after_now = max(0, mx - projected_cur)
    steps_needed = (missing_after_now + step - 1) // step
    full_in_sec = rem_to_next + max(0, steps_needed - 1) * interval_sec

    return {
        "cur": projected_cur,
        "max": mx,
        "gain_now": gain_now,
        "unit_val": step,
        "next_in_sec": rem_to_next,
        "full_in_sec": full_in_sec,
        "is_full": False,
    }


async def sync_user_energy(user: dict) -> dict:
    if not user:
        return user
    uid = int(user["user_id"])
    now = time.time()

    r_info = calc_energy_regen_info(
        cur_val=int(user.get("rookie_energy", 0)),
        max_val=int(user.get("rookie_max_energy", 100)),
        step=ROOKIE_REGEN_STEP,
        interval_sec=ROOKIE_REGEN_INTERVAL_SEC,
        last_ts=float(user.get("rookie_energy_ts") or now),
        now_ts=now,
    )
    m_info = calc_energy_regen_info(
        cur_val=int(user.get("main_energy", 0)),
        max_val=int(user.get("main_max_energy", 100)),
        step=MAIN_REGEN_STEP,
        interval_sec=MAIN_REGEN_INTERVAL_SEC,
        last_ts=float(user.get("main_energy_ts") or now),
        now_ts=now,
    )

    updates: Dict[str, object] = {}
    if int(r_info["gain_now"]) > 0 or int(r_info["cur"]) != int(user.get("rookie_energy", 0)):
        updates["rookie_energy"] = int(r_info["cur"])
        elapsed_r = max(0.0, now - float(user.get("rookie_energy_ts") or now))
        ticks_r = int(elapsed_r // ROOKIE_REGEN_INTERVAL_SEC)
        updates["rookie_energy_ts"] = float(user.get("rookie_energy_ts") or now) + ticks_r * ROOKIE_REGEN_INTERVAL_SEC

    if int(m_info["gain_now"]) > 0 or int(m_info["cur"]) != int(user.get("main_energy", 0)):
        updates["main_energy"] = int(m_info["cur"])
        elapsed_m = max(0.0, now - float(user.get("main_energy_ts") or now))
        ticks_m = int(elapsed_m // MAIN_REGEN_INTERVAL_SEC)
        updates["main_energy_ts"] = float(user.get("main_energy_ts") or now) + ticks_m * MAIN_REGEN_INTERVAL_SEC

    if updates:
        await db.save_user_fields(uid, updates)
        refreshed = await db.get_user(uid)
        if refreshed:
            return refreshed
    return user


def _format_energy_status_line(label: str, info: Dict[str, object]) -> str:
    cur = int(info["cur"])
    mx = int(info["max"])
    unit = int(info["unit_val"])
    if bool(info["is_full"]):
        return f"{label}: <b>{cur}/{mx}</b> (полная · 1 ед. = +{unit}, фулл готов)"
    next_str = format_duration(float(info["next_in_sec"]))
    full_str = format_duration(float(info["full_in_sec"]))
    gain_now = int(info["gain_now"])
    gain_note = f", уже накопилось +{gain_now}" if gain_now > 0 else ""
    return (
        f"{label}: <b>{cur}/{mx}</b>{gain_note}\n"
        f"   ↳ 1 ед. = <b>+{unit}</b> · след. через <b>{next_str}</b> · фулл через <b>{full_str}</b>"
    )


def is_craft_item_id(item_id: str) -> bool:
    if item_id.startswith("jcraft_") or item_id in SHOP_CRAFT_ITEMS:
        return True
    for jid in JOB_CRAFT_NAMES:
        for r in RARITIES_ORDER:
            if make_job_craft_id(jid, r) == item_id:
                return True
    return False


def get_house_tier_class(hid: str) -> str:
    h = HOUSES.get(hid, {})
    if "class" in h:
        return str(h["class"])
    price = float(h.get("price_rub", 0))
    if price >= 1_500_000:
        return "prem"
    if price >= 400_000:
        return "mid"
    return "low"


def roll_case_tier(case_cfg: dict) -> str:
    tiers = [t for t, _ in case_cfg["chances"]]
    weights = [w for _, w in case_cfg["chances"]]
    return random.choices(tiers, weights=weights, k=1)[0]


def pick_case_reward(kind: str, tier_code: str) -> Optional[str]:
    if kind == "car":
        pool = [cid for cid, c in CARS.items() if str(c.get("class")) == tier_code] or list(CARS.keys())
        return random.choice(pool) if pool else None
    if kind == "house":
        pool = [hid for hid in HOUSES if get_house_tier_class(hid) == tier_code] or list(HOUSES.keys())
        return random.choice(pool) if pool else None
    return None


def tier_label_ru(tier_code: str) -> str:
    return {
        "low": "Низкий класс",
        "mid": "Средний класс",
        "prem": "Люкс / Премиум-класс",
    }.get(tier_code, tier_code)


def get_biz_levels_map(user: dict) -> Dict[str, int]:
    raw = user.get("biz_levels")
    if isinstance(raw, dict):
        return {str(k): max(1, min(MAX_BIZ_UPGRADE_LEVEL, int(v))) for k, v in raw.items()}
    if isinstance(raw, str) and raw.strip():
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, dict):
                return {str(k): max(1, min(MAX_BIZ_UPGRADE_LEVEL, int(v))) for k, v in parsed.items()}
        except Exception:
            pass
    return {}


def get_biz_level(user: dict, bid: str) -> int:
    return int(get_biz_levels_map(user).get(bid, 1))


def get_biz_upgrade_params(bid: str, current_level: int) -> Optional[tuple[float, float]]:
    rule = BIZ_UPGRADE_RULES.get(current_level)
    if not rule:
        return None
    chance_pct, price_mult = rule
    base_price = float(BUSINESSES.get(bid, {}).get("price_rub", 100_000))
    return chance_pct, round(base_price * price_mult, 2)


def calc_biz_income_bonus_pct(level: int) -> int:
    return max(0, (level - 1) * 15)


def calc_extra_biz_rating(user: dict) -> int:
    biz_map = user.get("businesses") or {}
    total_bonus = 0
    for bid, cnt in biz_map.items():
        if int(cnt) > 0:
            lvl = get_biz_level(user, bid)
            total_bonus += max(0, lvl - 1) * 10 * int(cnt)
    return total_bonus


def calc_rarity_chances(has_pass: bool) -> Dict[str, float]:
    nothing_pct = CRAFT_PASS_NOTHING_CHANCE_PCT if has_pass else CRAFT_NOTHING_CHANCE_PCT
    mythic_pct = MYTHIC_DROP_CHANCE_PCT
    non_mythic_pool_pct = max(0.0, 100.0 - nothing_pct - mythic_pct)

    raw_weights = RARITY_NON_MYTHIC_PASS_WEIGHTS if has_pass else RARITY_NON_MYTHIC_BASE_WEIGHTS
    total_w = sum(raw_weights.values())

    chances: Dict[str, float] = {}
    for r in ("Обычный", "Редкий", "Эпический", "Легендарный"):
        pct = (raw_weights[r] / total_w) * non_mythic_pool_pct
        chances[r] = round(pct, 2)
    chances["Мифический"] = mythic_pct
    return chances


def roll_craft_outcome(has_pass: bool) -> Optional[str]:
    nothing_pct = CRAFT_PASS_NOTHING_CHANCE_PCT if has_pass else CRAFT_NOTHING_CHANCE_PCT
    roll = random.uniform(0.0, 100.0)
    if roll < nothing_pct:
        return None
    if roll < nothing_pct + MYTHIC_DROP_CHANCE_PCT:
        return "Мифический"

    non_mythic_rarities = ["Обычный", "Редкий", "Эпический", "Легендарный"]
    raw_weights = RARITY_NON_MYTHIC_PASS_WEIGHTS if has_pass else RARITY_NON_MYTHIC_BASE_WEIGHTS
    weights = [raw_weights[r] for r in non_mythic_rarities]
    return random.choices(non_mythic_rarities, weights=weights, k=1)[0]


def build_profile_text_and_kb(user: dict) -> tuple[str, InlineKeyboardMarkup]:
    now = time.time()
    rating = db.calculate_rating(user) + calc_extra_biz_rating(user)
    lvl = int(user["level"])
    xp = int(user["xp"])
    next_xp = LEVEL_XP_THRESHOLDS.get(min(MAX_LEVEL, lvl + 1), LEVEL_XP_THRESHOLDS[MAX_LEVEL])
    xp_line = f"{xp} / {next_xp} XP" if lvl < MAX_LEVEL else f"{xp} XP (МАКС)"

    pass_status = (
        f"активен ({format_duration(float(user['pass_until']) - now)})"
        if user["has_pass"]
        else "не активен"
    )

    r_info = calc_energy_regen_info(
        cur_val=int(user.get("rookie_energy", 0)),
        max_val=int(user.get("rookie_max_energy", 100)),
        step=ROOKIE_REGEN_STEP,
        interval_sec=ROOKIE_REGEN_INTERVAL_SEC,
        last_ts=float(user.get("rookie_energy_ts") or now),
        now_ts=now,
    )
    m_info = calc_energy_regen_info(
        cur_val=int(user.get("main_energy", 0)),
        max_val=int(user.get("main_max_energy", 100)),
        step=MAIN_REGEN_STEP,
        interval_sec=MAIN_REGEN_INTERVAL_SEC,
        last_ts=float(user.get("main_energy_ts") or now),
        now_ts=now,
    )

    catalog = get_all_items_catalog()
    inv_lines = [
        f"• {catalog[k]['name']} [<code>{k}</code>]: x{v}"
        for k, v in (user.get("inventory") or {}).items()
        if int(v) > 0 and k in catalog
    ]
    inv_block = "\n".join(inv_lines[:15]) if inv_lines else "Пусто"

    text = (
        f"👤 <b>Профиль: {user['full_name']}</b> (<code>{user['user_id']}</code>)\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"🎖 Уровень: <b>{lvl}</b> ({xp_line})\n"
        f"💵 Рубли: <b>{float(user['rub']):,.2f} ₽</b>\n"
        f"💲 Доллары: <b>{float(user['usd']):,.2f} $</b>\n"
        f"⭐ Звёзды: <b>{user['stars']}</b>\n"
        f"🏦 Вклад в банке: <b>{float(user['bank_rub']):,.2f} ₽</b>\n"
        f"{_format_energy_status_line('🌱 Выносливость новичков', r_info)}\n"
        f"{_format_energy_status_line('🔥 Выносливость основы', m_info)}\n"
        f"⚡ Потрачено энергии всего: <b>{user['spent_energy']}</b>\n"
        f"⏱ Онлайн в боте: <b>{format_duration(user['online_seconds'])}</b>\n"
        f"🏅 Очки рейтинга: <b>{rating}</b>\n"
        f"🎟 Месячный пропуск: <b>{pass_status}</b>\n\n"
        f"🎒 <b>Инвентарь:</b>\n{inv_block}"
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🏦 Банк", callback_data="nav:bank")],
        [InlineKeyboardButton(text="🚗 Гараж", callback_data="nav:garage")],
        [InlineKeyboardButton(text="🏠 Мои дома", callback_data="nav:houses_owned")],
        [InlineKeyboardButton(text="🏢 Мои бизнесы", callback_data="nav:biz_owned")],
    ])
    return text, kb


async def _open_live_profile(target: Message | CallbackQuery, user_id: int, username: str, full_name: str) -> None:
    if isinstance(target, CallbackQuery):
        await _ack_cb_instant(target)
    await db.ensure_user(user_id, username, full_name)
    await db.accrue_bank_interest(user_id)
    user = await db.get_user(user_id)
    user = await sync_user_energy(user)
    text, kb = build_profile_text_and_kb(user)
    sent = await send_fast(target, text, kb, keep_profile_live=True, already_acked=True)
    if sent is not None and sent.chat is not None and target.bot is not None:
        start_profile_live_update(target.bot, user_id, sent.chat.id, sent.message_id)


@dp.message(Command("start"))
async def cmd_start(message: Message, state: FSMContext) -> None:
    await state.clear()
    u = message.from_user
    await message.answer(
        f"Добро пожаловать в экономическую игру!\n"
        f"Курс обмена: <b>1 $ = {RUB_PER_USD:,.0f} ₽</b>.",
        reply_markup=main_reply_kb(u.id),
        parse_mode="HTML",
    )
    await _open_live_profile(message, u.id, u.username or "", u.full_name or "Игрок")


@dp.message(F.text == "👤 Профиль")
async def menu_profile(message: Message, state: FSMContext) -> None:
    await state.clear()
    u = message.from_user
    await _open_live_profile(message, u.id, u.username or "", u.full_name or "Игрок")


# ================= КЕЙСЫ =================

def build_cases_screen(user: dict) -> tuple[str, InlineKeyboardMarkup]:
    lines = [
        "📦 <b>Кейсы (Машины и Дома)</b>",
        "━━━━━━━━━━━━━━━━━━━━",
        f"Баланс: <b>{float(user['rub']):,.2f} ₽</b> | <b>{float(user['usd']):,.2f} $</b>\n",
        "<b>Обычные кейсы (за ₽):</b>",
        "• Низкий класс — <b>60%</b> · Средний — <b>35%</b> · Премиум — <b>5%</b>\n",
        "<b>Люксовые кейсы (за $):</b>",
        "• Средний класс — <b>90%</b> · Премиум — <b>10%</b>",
    ]
    rows: List[List[InlineKeyboardButton]] = []
    for cid, cfg in CASES_CONFIG.items():
        curr_sym = "₽" if cfg["currency"] == "RUB" else "$"
        rows.append([
            InlineKeyboardButton(
                text=f"{cfg['emoji']} {cfg['name']} — {cfg['price']:,.0f} {curr_sym}",
                callback_data=f"case:open:{cid}",
            )
        ])
    rows.append([InlineKeyboardButton(text="🚗 Гараж", callback_data="nav:garage")])
    rows.append([InlineKeyboardButton(text="🏠 Мои дома", callback_data="nav:houses_owned")])
    rows.append([InlineKeyboardButton(text="🏠 В главное меню", callback_data="jobs:close")])
    return "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows)


@dp.callback_query(F.data == "nav:cases")
async def cb_nav_cases(cb: CallbackQuery) -> None:
    await _ack_cb_instant(cb)
    user = await db.get_user(cb.from_user.id)
    text, kb = build_cases_screen(user)
    await send_fast(cb, text, kb, already_acked=True)


@dp.callback_query(F.data.startswith("case:open:"))
async def cb_case_open(cb: CallbackQuery) -> None:
    await _ack_cb_instant(cb)
    cid = cb.data.split(":", 2)[2]
    cfg = CASES_CONFIG.get(cid)
    if not cfg:
        return

    user = await db.get_user(cb.from_user.id)
    curr = cfg["currency"]
    price = float(cfg["price"])

    if curr == "RUB" and float(user["rub"]) < price:
        await send_fast(
            cb,
            f"❌ Недостаточно рублей для открытия «<b>{cfg['name']}</b>» (нужно <b>{price:,.0f} ₽</b>).",
            InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад к кейсам", callback_data="nav:cases")]]),
            already_acked=True,
        )
        return
    if curr == "USD" and float(user["usd"]) < price:
        await send_fast(
            cb,
            f"❌ Недостаточно долларов для открытия «<b>{cfg['name']}</b>» (нужно <b>{price:,.0f} $</b>).",
            InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад к кейсам", callback_data="nav:cases")]]),
            already_acked=True,
        )
        return

    if cfg["kind"] == "house":
        houses_owned = dict(user["houses"] or {})
        total_houses = sum(int(v) for v in houses_owned.values())
        if total_houses >= MAX_HOUSES_TOTAL:
            await send_fast(
                cb,
                f"❌ Достигнут лимит домов ({MAX_HOUSES_TOTAL}/{MAX_HOUSES_TOTAL}).",
                InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад к кейсам", callback_data="nav:cases")]]),
                already_acked=True,
            )
            return

    tier_code = roll_case_tier(cfg)
    reward_id = pick_case_reward(cfg["kind"], tier_code)
    if not reward_id:
        await send_fast(
            cb,
            "❌ Не удалось подобрать награду.",
            InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад к кейсам", callback_data="nav:cases")]]),
            already_acked=True,
        )
        return

    updates: Dict[str, object] = {}
    if curr == "RUB":
        updates["rub"] = round(float(user["rub"]) - price, 2)
    else:
        updates["usd"] = round(float(user["usd"]) - price, 2)

    if cfg["kind"] == "car":
        car = CARS[reward_id]
        cars_list = list(user["cars"] or [])
        if reward_id in cars_list:
            comp_rub = round(float(car.get("price_rub", 50_000)) * 0.5, 2)
            updates["rub"] = round(float(updates.get("rub", user["rub"])) + comp_rub, 2)
            drop_line = (
                f"🚗 Выпала машина: <b>{car['name']}</b> ({tier_label_ru(tier_code)})\n"
                f"♻️ Уже есть в гараже — компенсация <b>+{comp_rub:,.0f} ₽</b>!"
            )
        else:
            cars_list.append(reward_id)
            updates["cars"] = cars_list
            drop_line = f"🚗 Выпала машина: <b>{car['name']}</b> ({tier_label_ru(tier_code)}) — добавлена в гараж!"
    else:
        house = HOUSES[reward_id]
        houses_owned = dict(user["houses"] or {})
        houses_owned[reward_id] = int(houses_owned.get(reward_id, 0)) + 1
        updates["houses"] = houses_owned
        drop_line = f"🏠 Выпал дом: <b>{house['class_name']}</b> ({tier_label_ru(tier_code)}) — добавлен в недвижимость!"

    await db.save_user_fields(cb.from_user.id, updates)

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"🔄 Открыть ещё ({cfg['name']})", callback_data=f"case:open:{cid}")],
        [InlineKeyboardButton(text="📦 Все кейсы", callback_data="nav:cases")],
        [InlineKeyboardButton(text="🏠 В главное меню", callback_data="jobs:close")],
    ])
    await send_fast(
        cb,
        f"🎉 <b>Открыт: {cfg['name']}!</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"🎲 Выпавший класс: <b>{tier_label_ru(tier_code)}</b>\n"
        f"{drop_line}",
        kb,
        already_acked=True,
    )


# ================= БАНК =================

async def show_bank_screen(target: Message | CallbackQuery, user_id: int, already_acked: bool = False) -> None:
    periods, added = await db.accrue_bank_interest(user_id)
    user = await db.get_user(user_id)
    rate_pct = 15 if user["has_pass"] else 10
    dep_fee_pct = 1 if user["has_pass"] else 2
    wd_fee_pct = 1.5 if user["has_pass"] else 3
    pass_note = " (активен Месячный пропуск: <b>15%</b>)" if user["has_pass"] else " (с Месячным пропуском: <b>15%</b>)"
    accrued_line = f"\n✨ Начислено процентов за {periods} период(ов): <b>+{added:,.2f} ₽</b>" if periods > 0 else ""

    text = (
        f"🏦 <b>Банк</b>{accrued_line}\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"💵 Наличных: <b>{float(user['rub']):,.2f} ₽</b>\n"
        f"🏛 На вкладе: <b>{float(user['bank_rub']):,.2f} ₽</b>\n"
        f"📈 Ставка вклада: <b>+{rate_pct}% каждые 12 часов</b>{pass_note}\n"
        f"📥 Комиссия пополнения: <b>{dep_fee_pct}%</b> (в казну банка)\n"
        f"📤 Комиссия снятия: <b>{wd_fee_pct:g}%</b> (в казну банка)"
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"📥 Пополнить вклад (-{dep_fee_pct}%)", callback_data="bank:dep")],
        [InlineKeyboardButton(text=f"📤 Снять со вклада (-{wd_fee_pct:g}%)", callback_data="bank:wd")],
        [InlineKeyboardButton(text="🔄 Обновить", callback_data="nav:bank")],
        [InlineKeyboardButton(text="👤 В профиль", callback_data="nav:profile")],
    ])
    await send_fast(target, text, kb, already_acked=already_acked)


@dp.callback_query(F.data == "nav:bank")
async def cb_nav_bank(cb: CallbackQuery, state: FSMContext) -> None:
    await _ack_cb_instant(cb)
    await state.clear()
    await db.ensure_user(cb.from_user.id, cb.from_user.username or "", cb.from_user.full_name or "Игрок")
    await show_bank_screen(cb, cb.from_user.id, already_acked=True)


@dp.callback_query(F.data == "nav:profile")
async def cb_nav_profile(cb: CallbackQuery, state: FSMContext) -> None:
    await _ack_cb_instant(cb)
    await state.clear()
    await _open_live_profile(cb, cb.from_user.id, cb.from_user.username or "", cb.from_user.full_name or "Игрок")


@dp.callback_query(F.data == "bank:dep")
async def cb_bank_dep(cb: CallbackQuery, state: FSMContext) -> None:
    await _ack_cb_instant(cb)
    user = await db.get_user(cb.from_user.id)
    dep_fee_pct = 1 if user.get("has_pass") else 2
    await state.set_state(GameStates.bank_deposit)
    await send_fast(
        cb,
        f"📥 Введите сумму в рублях (<b>₽</b>) для пополнения вклада (<b>{dep_fee_pct}%</b> в казну банка):",
        InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад в банк", callback_data="nav:bank")]]),
        already_acked=True,
    )


@dp.message(GameStates.bank_deposit)
async def msg_bank_deposit(message: Message, state: FSMContext) -> None:
    try:
        amount = float((message.text or "").replace(",", ".").strip())
    except Exception:
        await message.answer("Введите корректное число.")
        return
    if amount <= 0:
        await message.answer("Сумма должна быть больше 0.")
        return

    await db.accrue_bank_interest(message.from_user.id)
    user = await db.get_user(message.from_user.id)
    if float(user["rub"]) < amount:
        await message.answer("Недостаточно наличных рублей.")
        return

    fee_rate = 0.01 if user.get("has_pass") else 0.02
    fee_pct_str = "1%" if user.get("has_pass") else "2%"
    fee = round(amount * fee_rate, 2)
    credited = round(amount - fee, 2)
    await db.save_user_fields(message.from_user.id, {
        "rub": round(float(user["rub"]) - amount, 2),
        "bank_rub": round(float(user["bank_rub"]) + credited, 2),
        "last_deposit_ts": float(user["last_deposit_ts"]) if float(user["bank_rub"]) > 0 else time.time(),
    })
    await db.add_biz_treasury("biz_bank", fee)
    await state.clear()
    await message.answer(
        f"✅ Вклад пополнен на <b>{credited:,.2f} ₽</b> ({fee_pct_str} в казну банка: <b>{fee:,.2f} ₽</b>).",
        parse_mode="HTML",
    )
    await show_bank_screen(message, message.from_user.id)


@dp.callback_query(F.data == "bank:wd")
async def cb_bank_wd(cb: CallbackQuery, state: FSMContext) -> None:
    await _ack_cb_instant(cb)
    user = await db.get_user(cb.from_user.id)
    wd_fee_pct = "1.5%" if user.get("has_pass") else "3%"
    await state.set_state(GameStates.bank_withdraw)
    await send_fast(
        cb,
        f"📤 Введите сумму в рублях (<b>₽</b>) для снятия со вклада (<b>{wd_fee_pct}</b> в казну банка):",
        InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад в банк", callback_data="nav:bank")]]),
        already_acked=True,
    )


@dp.message(GameStates.bank_withdraw)
async def msg_bank_withdraw(message: Message, state: FSMContext) -> None:
    try:
        amount = float((message.text or "").replace(",", ".").strip())
    except Exception:
        await message.answer("Введите корректное число.")
        return
    if amount <= 0:
        await message.answer("Сумма должна быть больше 0.")
        return

    await db.accrue_bank_interest(message.from_user.id)
    user = await db.get_user(message.from_user.id)
    if float(user["bank_rub"]) < amount:
        await message.answer("Недостаточно средств на вкладе.")
        return

    fee_rate = 0.015 if user.get("has_pass") else 0.03
    fee_pct_str = "1.5%" if user.get("has_pass") else "3%"
    fee = round(amount * fee_rate, 2)
    received = round(amount - fee, 2)
    await db.save_user_fields(message.from_user.id, {
        "bank_rub": round(float(user["bank_rub"]) - amount, 2),
        "rub": round(float(user["rub"]) + received, 2),
    })
    await db.add_biz_treasury("biz_bank", fee)
    await state.clear()
    await message.answer(
        f"✅ Снято со вклада: <b>{received:,.2f} ₽</b> ({fee_pct_str} в казну банка: <b>{fee:,.2f} ₽</b>).",
        parse_mode="HTML",
    )
    await show_bank_screen(message, message.from_user.id)


# ================= РАБОТЫ =================

def _jobs_tier_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🌱 Работы для новичков", callback_data="jobs:tier:rookie")],
        [InlineKeyboardButton(text="🔥 Основные работы", callback_data="jobs:tier:main")],
        [InlineKeyboardButton(text="🏠 В главное меню", callback_data="jobs:close")],
    ])


def _jobs_list_kb(tier: str, user_level: int) -> InlineKeyboardMarkup:
    rows: List[List[InlineKeyboardButton]] = []
    for jid, j in JOBS.items():
        if j.get("tier") == tier:
            req = int(j["req_level"])
            lock = "🔒 " if user_level < req else ""
            rows.append([
                InlineKeyboardButton(
                    text=f"{lock}{j['emoji']} {j['name']} (ур. {req})",
                    callback_data=f"jobs:view:{jid}",
                )
            ])
    rows.append([InlineKeyboardButton(text="⬅️ Назад к категориям", callback_data="jobs:root")])
    rows.append([InlineKeyboardButton(text="🏠 В главное меню", callback_data="jobs:close")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _job_detail_kb(job: dict, user_level: int) -> InlineKeyboardMarkup:
    jid = job["id"]
    req = int(job["req_level"])
    rows: List[List[InlineKeyboardButton]] = []
    if user_level >= req:
        rows.append([
            InlineKeyboardButton(
                text=f"{job['emoji']} {job['action_label']}",
                callback_data=f"jobs:act:{jid}",
            )
        ])
    rows.append([InlineKeyboardButton(text="⬅️ Назад к списку работ", callback_data=f"jobs:tier:{job['tier']}")])
    rows.append([InlineKeyboardButton(text="🏠 В главное меню", callback_data="jobs:close")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _job_finished_kb(job_id: str) -> InlineKeyboardMarkup:
    job = JOBS.get(job_id)
    repeat_text = f"{job['emoji']} Ещё ({job['action_label'].lower()})" if job else "🔄 Ещё"
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=repeat_text, callback_data=f"jobs:repeat:{job_id}")],
        [InlineKeyboardButton(text="⬅️ Назад к работам", callback_data="jobs:root")],
        [InlineKeyboardButton(text="🏠 В главное меню", callback_data="jobs:close")],
    ])


async def _apply_hacker_fixed_drop_if_any(user_id: int, job_id: str) -> str:
    if job_id != HACKER_JOB_ID:
        return ""
    if random.uniform(0.0, 100.0) < HACKER_DROP_CHANCE_PCT:
        fresh = await db.get_user(user_id)
        if fresh:
            new_usd = round(float(fresh.get("usd", 0.0)) + HACKER_DROP_USD, 2)
            await db.save_user_fields(user_id, {"usd": new_usd})
        return f"\n💻 <b>Удачный взлом!</b> Выпал бонусный дроп: <b>+{HACKER_DROP_USD:g} $</b> (шанс {HACKER_DROP_CHANCE_PCT:g}%)."
    return ""


async def _settle_job_once(bot: Bot, user_id: int, expected_job_id: Optional[str] = None) -> None:
    async with _get_job_lock(user_id):
        user = await db.get_user(user_id)
        if not user:
            return
        active_job_id = str(user.get("active_job_id") or "")
        active_ends = float(user.get("active_job_ends_at") or 0.0)
        now = time.time()
        if not active_job_id or active_ends <= 0 or active_ends > now:
            return
        if expected_job_id and active_job_id != expected_job_id:
            return

        _, result_text = await db.complete_job_process(user_id, active_job_id)
        hacker_note = ""
        if not result_text.startswith("💥"):
            hacker_note = await _apply_hacker_fixed_drop_if_any(user_id, active_job_id)
        final_text = f"{result_text}{hacker_note}"

        try:
            await bot.send_message(
                user_id,
                final_text,
                reply_markup=_job_finished_kb(active_job_id),
                parse_mode="HTML",
            )
        except Exception:
            pass


async def _settle_expired_jobs_for_user(bot: Bot, user: dict) -> dict:
    active_job_id = str(user.get("active_job_id") or "")
    active_ends = float(user.get("active_job_ends_at") or 0.0)
    if active_job_id and 0 < active_ends <= time.time():
        await _settle_job_once(bot, int(user["user_id"]), active_job_id)
        refreshed = await db.get_user(int(user["user_id"]))
        return refreshed or user
    return user


@dp.message(F.text == "💼 Работы")
async def menu_jobs(message: Message, state: FSMContext) -> None:
    await state.clear()
    await db.ensure_user(message.from_user.id, message.from_user.username or "", message.from_user.full_name or "Игрок")
    user = await db.get_user(message.from_user.id)
    user = await sync_user_energy(user)
    user = await _settle_expired_jobs_for_user(message.bot, user)
    now = time.time()

    active_ends = float(user.get("active_job_ends_at") or 0.0)
    if user.get("active_job_id") and active_ends > now:
        stop_profile_live_update(message.from_user.id)
        rem = max(1, int(active_ends - now))
        cur_job = JOBS.get(str(user["active_job_id"]))
        jname = f"{cur_job['emoji']} {cur_job['name']}" if cur_job else "работа"
        await message.answer(
            f"⏳ Идёт работа «<b>{jname}</b>»! Время ожидания: <b>{rem} сек.</b>\n"
            f"Вы не сможете работать, пока не закончится время.",
            parse_mode="HTML",
        )
        return

    lvl = int(user["level"])
    xp = int(user["xp"])
    text = (
        f"💼 <b>Работы</b> | Уровень: <b>{lvl}</b> (<b>{xp} XP</b>)\n"
        f"🌱 Выносливость новичков: <b>{user['rookie_energy']}/{user['rookie_max_energy']}</b>\n"
        f"🔥 Выносливость основы: <b>{user['main_energy']}/{user['main_max_energy']}</b>\n\n"
        f"Выберите категорию:"
    )
    await send_fast(message, text, _jobs_tier_kb())


@dp.callback_query(F.data == "jobs:close")
async def cb_jobs_close(cb: CallbackQuery) -> None:
    await _ack_cb_instant(cb)
    stop_profile_live_update(cb.from_user.id)
    try:
        if cb.message:
            await cb.message.delete()
    except Exception:
        pass
    if cb.message:
        await cb.message.answer("🏠 Главное меню", reply_markup=main_reply_kb(cb.from_user.id))


@dp.callback_query(F.data == "jobs:root")
async def cb_jobs_root(cb: CallbackQuery) -> None:
    await _ack_cb_instant(cb)
    user = await db.get_user(cb.from_user.id)
    user = await sync_user_energy(user)
    lvl = int(user["level"])
    xp = int(user["xp"])
    text = (
        f"💼 <b>Работы</b> | Уровень: <b>{lvl}</b> (<b>{xp} XP</b>)\n"
        f"🌱 Выносливость новичков: <b>{user['rookie_energy']}/{user['rookie_max_energy']}</b>\n"
        f"🔥 Выносливость основы: <b>{user['main_energy']}/{user['main_max_energy']}</b>\n\n"
        f"Выберите категорию:"
    )
    await send_fast(cb, text, _jobs_tier_kb(), already_acked=True)


@dp.callback_query(F.data.startswith("jobs:tier:"))
async def cb_jobs_tier(cb: CallbackQuery) -> None:
    await _ack_cb_instant(cb)
    tier = cb.data.split(":", 2)[2]
    user = await db.get_user(cb.from_user.id)
    lvl = int(user["level"])
    title = (
        "🌱 <b>Работы для новичков</b> (100% успех, 10% шанс ресурса)"
        if tier == "rookie"
        else "🔥 <b>Основные работы</b> (повышенный доход с риском)"
    )
    await send_fast(cb, f"{title}\nВаш уровень: <b>{lvl}</b>", _jobs_list_kb(tier, lvl), already_acked=True)


@dp.callback_query(F.data.startswith("jobs:view:"))
async def cb_job_view(cb: CallbackQuery) -> None:
    await _ack_cb_instant(cb)
    jid = cb.data.split(":", 2)[2]
    job = JOBS.get(jid)
    if not job:
        return
    user = await db.get_user(cb.from_user.id)
    lvl = int(user["level"])
    req = int(job["req_level"])
    st_icon = "🌱" if job.get("tier") == "rookie" else "🔥"

    status_line = "🔓 Доступно" if lvl >= req else f"🔒 Откроется на <b>{req} уровне</b> (у вас {lvl})"
    chance_line = (
        "🎯 Шанс успеха: <b>100%</b> (без риска)"
        if job.get("tier") == "rookie"
        else f"🎯 Шанс успеха: <b>{job['success_chance']}%</b>"
    )

    extra_line = ""
    drop_res = job.get("drop_res")
    drop_chance = float(job.get("drop_chance", 0.0))
    if drop_res and drop_res in RESOURCES and drop_chance > 0:
        extra_line = f"\n📦 Шанс дропа: <b>{drop_chance:g}%</b> на <b>{RESOURCES[drop_res]['name']}</b>"
    elif jid == HACKER_JOB_ID:
        extra_line = f"\n💻 Шанс дропа: <b>{HACKER_DROP_CHANCE_PCT:g}%</b> на <b>+{HACKER_DROP_USD:g} $</b>"

    text = (
        f"{job['emoji']} <b>{job['name']}</b> ({status_line})\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"💵 Базовая зарплата: <b>{job['pay_min']:,} – {job['pay_max']:,} ₽</b>\n"
        f"⏱ Время процесса: <b>{job['duration_sec']} сек.</b>\n"
        f"✨ Опыт за смену: <b>+{job['xp_gain']} XP</b>\n"
        f"{st_icon} Затраты энергии: <b>-{job['energy']}</b>\n"
        f"{chance_line}{extra_line}"
    )
    await send_fast(cb, text, _job_detail_kb(job, lvl), already_acked=True)


async def _run_job_background(bot: Bot, user_id: int, job_id: str, duration_sec: float) -> None:
    await asyncio.sleep(duration_sec)
    await _settle_job_once(bot, user_id, job_id)


async def _start_job_flow(cb: CallbackQuery, jid: str) -> None:
    job = JOBS.get(jid)
    if not job:
        await _ack_cb_instant(cb)
        return
    uid = cb.from_user.id
    await _ack_cb_instant(cb)

    async with _get_job_lock(uid):
        cur_user = await db.get_user(uid)
        cur_user = await sync_user_energy(cur_user)
        if cur_user.get("active_job_id") and float(cur_user.get("active_job_ends_at") or 0.0) > time.time():
            rem = max(1, int(float(cur_user["active_job_ends_at"]) - time.time()))
            await send_fast(
                cb,
                f"⏳ У вас уже идёт работа! Осталось: <b>{rem} сек.</b>",
                alert=True,
                delete_prev_inline=False,
                already_acked=True,
            )
            return

        ok, err_msg = await db.start_job_process(uid, jid)
        if not ok:
            await send_fast(cb, err_msg, alert=True, delete_prev_inline=False, already_acked=True)
            return

    dur = float(job["duration_sec"])
    await send_fast(
        cb,
        f"{job['emoji']} Вы начали: «<b>{job['action_label']}</b>» ({job['name']}).\n"
        f"Ожидание: <b>{int(dur)} сек.</b>",
        reply_markup=None,
        already_acked=True,
    )
    asyncio.create_task(_run_job_background(cb.bot, uid, jid, dur))


@dp.callback_query(F.data.startswith("jobs:act:"))
async def cb_job_act(cb: CallbackQuery) -> None:
    await _start_job_flow(cb, cb.data.split(":", 2)[2])


@dp.callback_query(F.data.startswith("jobs:repeat:"))
async def cb_job_repeat(cb: CallbackQuery) -> None:
    await _start_job_flow(cb, cb.data.split(":", 2)[2])


# ================= КРАФТ =================

def build_craft_menu_text_and_kb(user: dict) -> tuple[str, InlineKeyboardMarkup]:
    has_pass = bool(user["has_pass"])
    chances = calc_rarity_chances(has_pass)
    nothing_pct = CRAFT_PASS_NOTHING_CHANCE_PCT if has_pass else CRAFT_NOTHING_CHANCE_PCT
    cost_str = ", ".join(f"{RESOURCES[r]['name']} x{q}" for r, q in JOB_CRAFT_COST.items())
    chances_str = " · ".join(f"{r}: <b>{chances[r]}%</b>" for r in RARITIES_ORDER)

    lines = [
        "🔨 <b>Крафт на работу (5 редкостей)</b>",
        "━━━━━━━━━━━━━━━━━━━━",
        "Выберите работу — редкость выпадает <b>рандомно</b>.\n",
        f"📦 Цена: <b>{cost_str}</b>",
        f"🎲 Шансы: {chances_str} · <b>Ничего не выпало: {nothing_pct:g}%</b>",
    ]
    rows: List[List[InlineKeyboardButton]] = []
    for jid, jtitle in CRAFTABLE_JOBS.items():
        em = JOB_EMOJI.get(jid, "🔨")
        rows.append([InlineKeyboardButton(text=f"{em} Крафт: {jtitle}", callback_data=f"craft:job:{jid}")])
    rows.append([InlineKeyboardButton(text="🏠 В главное меню", callback_data="jobs:close")])
    return "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows)


@dp.message(F.text == "🔨 Крафт")
async def menu_craft(message: Message, state: FSMContext) -> None:
    await state.clear()
    await db.ensure_user(message.from_user.id, message.from_user.username or "", message.from_user.full_name or "Игрок")
    user = await db.get_user(message.from_user.id)
    text, kb = build_craft_menu_text_and_kb(user)
    await send_fast(message, text, kb)


@dp.callback_query(F.data == "nav:craft")
async def cb_nav_craft(cb: CallbackQuery) -> None:
    await _ack_cb_instant(cb)
    user = await db.get_user(cb.from_user.id)
    text, kb = build_craft_menu_text_and_kb(user)
    await send_fast(cb, text, kb, already_acked=True)


@dp.callback_query(F.data.startswith("craft:job:"))
async def cb_craft_job_detail(cb: CallbackQuery) -> None:
    await _ack_cb_instant(cb)
    jid = cb.data.split(":", 2)[2]
    jtitle = CRAFTABLE_JOBS.get(jid)
    if not jtitle:
        return
    em = JOB_EMOJI.get(jid, "🔨")
    user = await db.get_user(cb.from_user.id)
    has_pass = bool(user["has_pass"])
    chances = calc_rarity_chances(has_pass)
    nothing_pct = CRAFT_PASS_NOTHING_CHANCE_PCT if has_pass else CRAFT_NOTHING_CHANCE_PCT
    cost_str = ", ".join(f"{RESOURCES[r]['name']} x{q}" for r, q in JOB_CRAFT_COST.items())

    lines = [
        f"{em} <b>Крафт: {jtitle}</b>",
        "━━━━━━━━━━━━━━━━━━━━",
        f"📦 Ресурсы: <b>{cost_str}</b>",
        f"💨 Шанс «Ничего не выпало»: <b>{nothing_pct:g}%</b>\n",
        "<b>Возможные редкости:</b>",
    ]
    for r in RARITIES_ORDER:
        eff = RARITY_EFFECTS[r]
        item_name = JOB_CRAFT_NAMES[jid][r]
        lines.append(f"• <b>{r}</b> (<b>{chances[r]}%</b>) — «{item_name}» (ЗП <b>x{eff['work_mult']}</b>)")

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"🎲 Скрафтить ({jtitle})", callback_data=f"craft:roll:{jid}")],
        [InlineKeyboardButton(text="⬅️ К работам крафта", callback_data="nav:craft")],
        [InlineKeyboardButton(text="🏠 В главное меню", callback_data="jobs:close")],
    ])
    await send_fast(cb, "\n".join(lines), kb, already_acked=True)


@dp.callback_query(F.data.startswith("craft:roll:"))
async def cb_craft_roll(cb: CallbackQuery) -> None:
    await _ack_cb_instant(cb)
    jid = cb.data.split(":", 2)[2]
    jtitle = CRAFTABLE_JOBS.get(jid)
    if not jtitle:
        return
    em = JOB_EMOJI.get(jid, "🔨")
    user = await db.get_user(cb.from_user.id)
    inv = dict(user["inventory"] or {})

    for res_id, req_qty in JOB_CRAFT_COST.items():
        if int(inv.get(res_id, 0)) < int(req_qty):
            await send_fast(
                cb,
                f"❌ Не хватает: <b>{RESOURCES[res_id]['name']}</b> (нужно {req_qty}).",
                InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data=f"craft:job:{jid}")]]),
                already_acked=True,
            )
            return

    for res_id, req_qty in JOB_CRAFT_COST.items():
        inv[res_id] = int(inv.get(res_id, 0)) - int(req_qty)
        if inv[res_id] <= 0:
            inv.pop(res_id, None)

    rarity = roll_craft_outcome(bool(user["has_pass"]))
    if rarity is None:
        await db.save_user_fields(cb.from_user.id, {"inventory": inv})
        text = (
            f"💨 <b>Ничего не выпало!</b> {em} <b>{jtitle}</b>\n"
            f"Ресурсы затрачены, но предмет скрафтить не удалось."
        )
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🎲 Попробовать ещё", callback_data=f"craft:roll:{jid}")],
            [InlineKeyboardButton(text="⬅️ К списку работ крафта", callback_data="nav:craft")],
            [InlineKeyboardButton(text="🏠 В главное меню", callback_data="jobs:close")],
        ])
        await send_fast(cb, text, kb, already_acked=True)
        return

    item_id = make_job_craft_id(jid, rarity)
    item_name = JOB_CRAFT_NAMES[jid][rarity]
    eff = RARITY_EFFECTS[rarity]
    inv[item_id] = int(inv.get(item_id, 0)) + 1

    await db.save_user_fields(cb.from_user.id, {"inventory": inv})
    text = (
        f"🎉 <b>Скрафчено!</b> {em} <b>{jtitle}</b>\n"
        f"✨ Редкость: <b>{rarity}</b>\n"
        f"🛠 Предмет: <b>{item_name}</b> [<code>{item_id}</code>]\n"
        f"📈 Бонус: ЗП <b>x{eff['work_mult']}</b>"
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🎲 Ещё крафт", callback_data=f"craft:roll:{jid}")],
        [InlineKeyboardButton(text="⬅️ К списку работ крафта", callback_data="nav:craft")],
        [InlineKeyboardButton(text="🏠 В главное меню", callback_data="jobs:close")],
    ])
    await send_fast(cb, text, kb, already_acked=True)


# ================= КАЗИНО =================

def card_value(rank: str) -> int:
    if rank in ("J", "Q", "K"):
        return 10
    if rank == "A":
        return 11
    return int(rank)


def hand_points(cards: List[str]) -> int:
    total = sum(card_value(c.split("_")[0]) for c in cards)
    aces = sum(1 for c in cards if c.startswith("A_"))
    while total > 21 and aces > 0:
        total -= 10
        aces -= 1
    return total


def draw_card() -> str:
    ranks = ["2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K", "A"]
    suits = ["♠️", "♥️", "♦️", "♣️"]
    return f"{random.choice(ranks)}_{random.choice(suits)}"


def format_cards(cards: List[str]) -> str:
    return " ".join(c.replace("_", "") for c in cards)


def casino_root_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🃏 Блэкджек", callback_data="cas:bj_menu")],
        [InlineKeyboardButton(text="🎲 Кости онлайн", callback_data="cas:dice_menu")],
        [InlineKeyboardButton(text="🏠 В главное меню", callback_data="jobs:close")],
    ])


@dp.message(F.text == "🎰 Казино")
async def menu_casino(message: Message, state: FSMContext) -> None:
    await state.clear()
    await db.ensure_user(message.from_user.id, message.from_user.username or "", message.from_user.full_name or "Игрок")
    user = await db.get_user(message.from_user.id)
    text = (
        f"🎰 <b>Казино</b> | Баланс: <b>{float(user['rub']):,.2f} ₽</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"🃏 <b>Блэкджек</b> — ставки 10%, 30%, 50% или своя сумма. При победе 5% от ставки в казну казино, при ничьей — 0%, при проигрыше — 100% ставки в казну.\n"
        f"🎲 <b>Кости онлайн</b> — комнаты до 5 игроков, 10% от всех ставок идёт в казну казино."
    )
    await send_fast(message, text, casino_root_kb())


@dp.callback_query(F.data == "cas:root")
async def cb_cas_root(cb: CallbackQuery, state: FSMContext) -> None:
    await _ack_cb_instant(cb)
    await state.clear()
    user = await db.get_user(cb.from_user.id)
    await send_fast(cb, f"🎰 <b>Казино</b> | Баланс: <b>{float(user['rub']):,.2f} ₽</b>", casino_root_kb(), already_acked=True)


@dp.callback_query(F.data == "cas:bj_menu")
async def cb_bj_menu(cb: CallbackQuery, state: FSMContext) -> None:
    await _ack_cb_instant(cb)
    await state.clear()
    user = await db.get_user(cb.from_user.id)
    bal = float(user["rub"])
    text = (
        f"🃏 <b>Блэкджек</b> | Баланс: <b>{bal:,.2f} ₽</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"• 10%: <b>{round(bal * 0.10, 2):,.0f} ₽</b> · "
        f"30%: <b>{round(bal * 0.30, 2):,.0f} ₽</b> · "
        f"50%: <b>{round(bal * 0.50, 2):,.0f} ₽</b>\n"
        f"Выберите процент или введите свою ставку:"
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="💵 10%", callback_data="bj:bet:10"),
            InlineKeyboardButton(text="💵 30%", callback_data="bj:bet:30"),
            InlineKeyboardButton(text="💵 50%", callback_data="bj:bet:50"),
        ],
        [InlineKeyboardButton(text="✍️ Своя ставка", callback_data="bj:custom_bet")],
        [InlineKeyboardButton(text="⬅️ Назад в казино", callback_data="cas:root")],
    ])
    await send_fast(cb, text, kb, already_acked=True)


def bj_turn_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="➕ Взять карту", callback_data="bj:hit")],
        [InlineKeyboardButton(text="🛑 Пасовать", callback_data="bj:stand")],
    ])


async def _start_bj_with_amount(target: Message | CallbackQuery, uid: int, bet: float, already_acked: bool = False) -> None:
    async with _get_bj_lock(uid):
        if uid in ACTIVE_BJ:
            await send_fast(target, "У вас уже идёт активный раунд Блэкджека.", bj_turn_kb(), already_acked=already_acked)
            return

        user = await db.get_user(uid)
        bal = float(user["rub"])
        bet = round(float(bet), 2)
        if bet <= 0 or bal < bet:
            await send_fast(
                target,
                "❌ Недостаточно средств для этой ставки.",
                InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="cas:bj_menu")]]),
                already_acked=already_acked,
            )
            return

        new_bal = round(bal - bet, 2)
        await db.save_user_fields(uid, {"rub": new_bal})

        player_cards = [draw_card(), draw_card()]
        dealer_cards = [draw_card(), draw_card()]
        p_pts = hand_points(player_cards)

        if p_pts == 21:
            win_rub = round(bet * 2.0, 2)
            final_bal = round(new_bal + win_rub, 2)
            await db.save_user_fields(uid, {"rub": final_bal})
            await db.add_biz_treasury("biz_casino", round(bet * 0.05, 2))
            await send_fast(
                target,
                f"🃏 <b>Блэкджек! Мгновенная победа — 21 очко!</b>\n"
                f"Ваши карты: <b>{format_cards(player_cards)}</b> (<b>21</b>)\n"
                f"Карты дилера: <b>{format_cards(dealer_cards)}</b> ({hand_points(dealer_cards)})\n"
                f"💵 Выигрыш: <b>+{win_rub:,.2f} ₽</b> | Баланс: <b>{final_bal:,.2f} ₽</b>",
                InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="🔄 Сыграть ещё", callback_data="cas:bj_menu")],
                    [InlineKeyboardButton(text="⬅️ В казино", callback_data="cas:root")],
                ]),
                already_acked=already_acked,
            )
            return

        ACTIVE_BJ[uid] = {
            "bet": bet,
            "player": player_cards,
            "dealer": dealer_cards,
        }
        dealer_first_pts = card_value(dealer_cards[0].split("_")[0])
        await send_fast(
            target,
            f"🃏 <b>Раунд начался!</b> Ставка: <b>{bet:,.2f} ₽</b>\n"
            f"Дилер (открыта 1 карта): <b>{dealer_cards[0].replace('_', '')}</b> [🂠] (~<b>{dealer_first_pts}</b>)\n"
            f"Ваши карты: <b>{format_cards(player_cards)}</b> — очков: <b>{p_pts}</b>",
            bj_turn_kb(),
            already_acked=already_acked,
        )


@dp.callback_query(F.data.startswith("bj:bet:"))
async def cb_bj_bet(cb: CallbackQuery) -> None:
    await _ack_cb_instant(cb)
    pct = int(cb.data.split(":", 2)[2])
    uid = cb.from_user.id
    user = await db.get_user(uid)
    bal = float(user["rub"])
    bet = round(bal * (pct / 100.0), 2)
    await _start_bj_with_amount(cb, uid, bet, already_acked=True)


@dp.callback_query(F.data == "bj:custom_bet")
async def cb_bj_custom_bet(cb: CallbackQuery, state: FSMContext) -> None:
    await _ack_cb_instant(cb)
    user = await db.get_user(cb.from_user.id)
    await state.set_state(GameStates.bj_custom_bet)
    await send_fast(
        cb,
        f"✍️ Введите сумму своей ставки в рублях (<b>₽</b>)\n"
        f"Доступно: <b>{float(user['rub']):,.2f} ₽</b>",
        InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="cas:bj_menu")]]),
        already_acked=True,
    )


@dp.message(GameStates.bj_custom_bet)
async def msg_bj_custom_bet(message: Message, state: FSMContext) -> None:
    try:
        bet = float((message.text or "").replace(",", ".").strip())
    except Exception:
        await message.answer("Введите корректное число.")
        return
    if bet <= 0:
        await message.answer("Ставка должна быть больше 0.")
        return
    await state.clear()
    await _start_bj_with_amount(message, message.from_user.id, bet)


async def _resolve_bj_stand(cb: CallbackQuery, uid: int, sess: Dict[str, object]) -> None:
    bet = float(sess["bet"])
    player_cards: List[str] = list(sess["player"])
    dealer_cards: List[str] = list(sess["dealer"])

    while hand_points(dealer_cards) < 17:
        dealer_cards.append(draw_card())

    p_pts = hand_points(player_cards)
    d_pts = hand_points(dealer_cards)
    user = await db.get_user(uid)
    bal = float(user["rub"])

    if p_pts > 21:
        await db.add_biz_treasury("biz_casino", bet)
        outcome = f"💥 Перебор (<b>{p_pts}</b>). Вы проиграли <b>{bet:,.2f} ₽</b> (ушло в казну казино)."
        new_bal = bal
    elif d_pts > 21 or p_pts > d_pts:
        win_rub = round(bet * 2.0, 2)
        new_bal = round(bal + win_rub, 2)
        await db.add_biz_treasury("biz_casino", round(bet * 0.05, 2))
        outcome = f"🏆 Победа! (<b>{p_pts}</b> против <b>{d_pts}</b> у дилера). Выигрыш: <b>+{win_rub:,.2f} ₽</b>."
    elif p_pts == d_pts:
        new_bal = round(bal + bet, 2)
        outcome = f"🤝 Ничья (<b>{p_pts}</b> : <b>{d_pts}</b>). Ставка <b>{bet:,.2f} ₽</b> возвращена."
    else:
        await db.add_biz_treasury("biz_casino", bet)
        new_bal = bal
        outcome = f"😔 Дилер сильнее (<b>{d_pts}</b> против ваших <b>{p_pts}</b>). Проигрыш <b>{bet:,.2f} ₽</b> (ушло в казну казино)."

    await db.save_user_fields(uid, {"rub": new_bal})
    await send_fast(
        cb,
        f"🃏 <b>Итог раунда:</b>\n"
        f"Ваши карты: <b>{format_cards(player_cards)}</b> (<b>{p_pts}</b>)\n"
        f"Карты дилера: <b>{format_cards(dealer_cards)}</b> (<b>{d_pts}</b>)\n\n"
        f"{outcome}\nБаланс: <b>{new_bal:,.2f} ₽</b>",
        InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🔄 Сыграть ещё", callback_data="cas:bj_menu")],
            [InlineKeyboardButton(text="⬅️ В казино", callback_data="cas:root")],
        ]),
        already_acked=True,
    )


@dp.callback_query(F.data == "bj:hit")
async def cb_bj_hit(cb: CallbackQuery) -> None:
    await _ack_cb_instant(cb)
    uid = cb.from_user.id
    async with _get_bj_lock(uid):
        sess = ACTIVE_BJ.get(uid)
        if not sess:
            await send_fast(
                cb,
                "Активный раунд не найден.",
                InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🃏 В Блэкджек", callback_data="cas:bj_menu")]]),
                already_acked=True,
            )
            return

        player_cards: List[str] = list(sess["player"])
        player_cards.append(draw_card())
        sess["player"] = player_cards
        p_pts = hand_points(player_cards)

        if p_pts >= 21:
            ACTIVE_BJ.pop(uid, None)
            await _resolve_bj_stand(cb, uid, sess)
            return

        dealer_cards: List[str] = list(sess["dealer"])
        dealer_first_pts = card_value(dealer_cards[0].split("_")[0])
        await send_fast(
            cb,
            f"🃏 Ставка: <b>{float(sess['bet']):,.2f} ₽</b>\n"
            f"Дилер (открыта 1 карта): <b>{dealer_cards[0].replace('_', '')}</b> [🂠] (~<b>{dealer_first_pts}</b>)\n"
            f"Ваши карты: <b>{format_cards(player_cards)}</b> — очков: <b>{p_pts}</b>",
            bj_turn_kb(),
            already_acked=True,
        )


@dp.callback_query(F.data == "bj:stand")
async def cb_bj_stand(cb: CallbackQuery) -> None:
    await _ack_cb_instant(cb)
    uid = cb.from_user.id
    async with _get_bj_lock(uid):
        sess = ACTIVE_BJ.pop(uid, None)
        if not sess:
            await send_fast(
                cb,
                "Активный раунд не найден.",
                InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🃏 В Блэкджек", callback_data="cas:bj_menu")]]),
                already_acked=True,
            )
            return
        await _resolve_bj_stand(cb, uid, sess)


@dp.callback_query(F.data == "cas:dice_menu")
async def cb_dice_menu(cb: CallbackQuery) -> None:
    await _ack_cb_instant(cb)
    pool = await db.get_pool()
    async with pool.acquire() as conn:
        rooms = await conn.fetch("SELECT * FROM dice_rooms WHERE status = 'open' ORDER BY room_id DESC LIMIT 10")

    lines = [
        "🎲 <b>Кости онлайн (только живые игроки)</b>",
        "━━━━━━━━━━━━━━━━━━━━",
        "Максимум <b>5 мест</b> в комнате. <b>10%</b> от всех ставок идёт в казну казино.\n",
    ]
    rows: List[List[InlineKeyboardButton]] = []
    if not rooms:
        lines.append("Открытых комнат пока нет — создайте свою!")
    for r in rooms:
        players = json.loads(r["players_json"] or "[]")
        lines.append(f"• Комната #{r['room_id']} | Ставка: <b>{r['bet_rub']:,.0f} ₽</b> | Игроков: <b>{len(players)}/{r['max_seats']}</b>")
        if cb.from_user.id not in players and len(players) < int(r["max_seats"]):
            rows.append([InlineKeyboardButton(text=f"➕ Войти в комнату #{r['room_id']} ({r['bet_rub']:,.0f}₽)", callback_data=f"dice:join:{r['room_id']}")])
        if int(r["creator_id"]) == cb.from_user.id and len(players) >= 2:
            rows.append([InlineKeyboardButton(text=f"🚀 Запустить досрочно #{r['room_id']}", callback_data=f"dice:start:{r['room_id']}")])

    rows.append([InlineKeyboardButton(text="🎲 Создать комнату (до 5 мест)", callback_data="dice:create_prompt")])
    rows.append([InlineKeyboardButton(text="🔄 Обновить список", callback_data="cas:dice_menu")])
    rows.append([InlineKeyboardButton(text="⬅️ Назад в казино", callback_data="cas:root")])
    await send_fast(cb, "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows), already_acked=True)


@dp.callback_query(F.data == "dice:create_prompt")
async def cb_dice_create_prompt(cb: CallbackQuery, state: FSMContext) -> None:
    await _ack_cb_instant(cb)
    await state.set_state(GameStates.dice_create_input)
    await send_fast(
        cb,
        "Введите через пробел: <code>ставка_в_рублях кол_во_мест_от_2_до_5</code>\n"
        "Пример: <code>5000 4</code>",
        InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ К комнатам", callback_data="cas:dice_menu")]]),
        already_acked=True,
    )


@dp.message(GameStates.dice_create_input)
async def msg_dice_create(message: Message, state: FSMContext) -> None:
    parts = (message.text or "").strip().split()
    if len(parts) != 2:
        await message.answer("Формат: <code>ставка_в_рублях кол_во_мест_от_2_до_5</code>", parse_mode="HTML")
        return
    try:
        bet = float(parts[0].replace(",", "."))
        seats = int(parts[1])
    except Exception:
        await message.answer("Введите корректные числа.")
        return

    ok, msg, room_id = await db.create_dice_room(message.from_user.id, bet, seats)
    await state.clear()
    kb = None
    if ok and room_id:
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🚀 Запустить досрочно (когда ≥2 игроков)", callback_data=f"dice:start:{room_id}")],
            [InlineKeyboardButton(text="🎲 Список комнат", callback_data="cas:dice_menu")],
        ])
    await message.answer(msg, reply_markup=kb, parse_mode="HTML")


@dp.callback_query(F.data.startswith("dice:join:"))
async def cb_dice_join(cb: CallbackQuery) -> None:
    await _ack_cb_instant(cb)
    room_id = int(cb.data.split(":", 2)[2])
    _, msg = await db.join_dice_room(cb.from_user.id, room_id)
    await send_fast(cb, msg, InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🎲 К комнатам", callback_data="cas:dice_menu")]]), already_acked=True)


@dp.callback_query(F.data.startswith("dice:start:"))
async def cb_dice_start(cb: CallbackQuery) -> None:
    await _ack_cb_instant(cb)
    room_id = int(cb.data.split(":", 2)[2])
    ok, msg, players = await db.finish_dice_room(room_id, requester_id=cb.from_user.id)
    await send_fast(
        cb,
        msg,
        InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🎲 Новая комната", callback_data="dice:create_prompt")],
            [InlineKeyboardButton(text="⬅️ В казино", callback_data="cas:root")],
        ]),
        alert=not ok,
        already_acked=True,
    )
    if ok and players:
        for pid in players:
            if int(pid) != cb.from_user.id:
                try:
                    await cb.bot.send_message(int(pid), msg, parse_mode="HTML")
                except Exception:
                    pass


# ================= МАГАЗИН + TELEGRAM STARS (XTR) =================

def shop_root_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⭐ Магазин за Stars (XTR)", callback_data="shop:stars")],
        [InlineKeyboardButton(text="💲 Магазин за доллары ($)", callback_data="shop:usd")],
        [InlineKeyboardButton(text="₽ Магазин за рубли", callback_data="shop:rub")],
        [InlineKeyboardButton(text="📦 Кейсы", callback_data="nav:cases")],
        [InlineKeyboardButton(text="🏠 В главное меню", callback_data="jobs:close")],
    ])


@dp.message(F.text == "🛒 Магазин")
async def menu_shop(message: Message, state: FSMContext) -> None:
    await state.clear()
    await db.ensure_user(message.from_user.id, message.from_user.username or "", message.from_user.full_name or "Игрок")
    await send_fast(message, "🛒 <b>Магазин</b>\n━━━━━━━━━━━━━━━━━━━━\nВыберите раздел покупок:", shop_root_kb())


@dp.callback_query(F.data == "shop:root")
async def cb_shop_root(cb: CallbackQuery) -> None:
    await _ack_cb_instant(cb)
    await send_fast(cb, "🛒 <b>Магазин</b>\n━━━━━━━━━━━━━━━━━━━━\nВыберите раздел покупок:", shop_root_kb(), already_acked=True)


@dp.callback_query(F.data == "shop:stars")
async def cb_shop_stars(cb: CallbackQuery) -> None:
    await _ack_cb_instant(cb)
    user = await db.get_user(cb.from_user.id)
    lines = [
        "⭐ <b>Магазин долларов за Telegram Stars (XTR)</b>",
        "━━━━━━━━━━━━━━━━━━━━",
        f"Ваш баланс: <b>{float(user['usd']):,.2f} $</b> (внутренние ⭐ в профиле: <b>{user['stars']}</b>)",
        "Быстрый донатный путь покупки <b>$</b> за реальные звёзды Telegram. Обычный игровой фарм <b>$</b> полностью сохранён.\n",
        "<b>Пакеты долларов:</b>",
    ]
    rows: List[List[InlineKeyboardButton]] = []
    for usd_amt, stars_price in STARS_USD_PACKAGES:
        lines.append(f"• <b>{usd_amt} $</b> — <b>{stars_price} ⭐</b>")
        rows.append([
            InlineKeyboardButton(
                text=f"⭐ Купить {usd_amt} $ за {stars_price} ★",
                callback_data=f"stars:inv:{usd_amt}:{stars_price}",
            )
        ])

    rows.append([InlineKeyboardButton(text="⬅️ Назад в магазин", callback_data="shop:root")])
    await send_fast(cb, "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows), already_acked=True)


@dp.callback_query(F.data.startswith("stars:inv:"))
async def cb_stars_send_invoice(cb: CallbackQuery) -> None:
    await _ack_cb_instant(cb, notice="Выставляю счёт...")
    _, _, usd_str, stars_str = cb.data.split(":")
    usd_amt = int(usd_str)
    stars_price = int(stars_str)

    if (usd_amt, stars_price) not in STARS_USD_PACKAGES or cb.message is None:
        await send_fast(cb, "❌ Неверный пакет.", alert=True, delete_prev_inline=False, already_acked=True)
        return

    payload = f"xtr_usd:{cb.from_user.id}:{usd_amt}:{stars_price}"
    await cb.bot.send_invoice(
        chat_id=cb.from_user.id,
        title=f"Пакет {usd_amt} $",
        description=f"Пополнение баланса на {usd_amt} $ (быстрая покупка за Telegram Stars).",
        payload=payload,
        provider_token="",
        currency="XTR",
        prices=[LabeledPrice(label=f"{usd_amt} $", amount=stars_price)],
    )


@dp.pre_checkout_query()
async def on_pre_checkout_query(pre_checkout_query: PreCheckoutQuery) -> None:
    payload = pre_checkout_query.invoice_payload or ""
    parts = payload.split(":")
    if len(parts) != 4 or parts[0] != "xtr_usd" or pre_checkout_query.currency != "XTR":
        await pre_checkout_query.answer(ok=False, error_message="Некорректный счёт.")
        return

    try:
        payer_id = int(parts[1])
        usd_amt = int(parts[2])
        stars_price = int(parts[3])
    except Exception:
        await pre_checkout_query.answer(ok=False, error_message="Ошибка параметров счёта.")
        return

    if payer_id != pre_checkout_query.from_user.id or (usd_amt, stars_price) not in STARS_USD_PACKAGES:
        await pre_checkout_query.answer(ok=False, error_message="Пакет недоступен.")
        return

    await pre_checkout_query.answer(ok=True)


@dp.message(F.successful_payment)
async def on_successful_payment(message: Message) -> None:
    sp = message.successful_payment
    if not sp or sp.currency != "XTR":
        return

    payload = sp.invoice_payload or ""
    parts = payload.split(":")
    if len(parts) != 4 or parts[0] != "xtr_usd":
        return

    try:
        usd_amt = int(parts[2])
        stars_price = int(parts[3])
    except Exception:
        return

    if (usd_amt, stars_price) not in STARS_USD_PACKAGES:
        return

    charge_id = sp.telegram_payment_charge_id or ""
    uid = message.from_user.id

    async with _get_stars_lock(uid):
        if charge_id:
            if charge_id in PROCESSED_STARS_CHARGES:
                return
            if await db.is_stars_charge_processed(charge_id):
                PROCESSED_STARS_CHARGES.add(charge_id)
                return

        await db.ensure_user(uid, message.from_user.username or "", message.from_user.full_name or "Игрок")
        user = await db.get_user(uid)
        new_usd = round(float(user.get("usd", 0.0)) + float(usd_amt), 2)
        await db.save_user_fields(uid, {"usd": new_usd})

        if charge_id:
            PROCESSED_STARS_CHARGES.add(charge_id)
            await db.record_stars_charge(
                charge_id=charge_id,
                user_id=uid,
                usd_amount=float(usd_amt),
                stars_amount=stars_price,
            )

    await message.answer(
        f"✅ <b>Оплата прошла успешно!</b>\n"
        f"Списано: <b>{stars_price} ⭐ (XTR)</b>\n"
        f"Начислено: <b>+{usd_amt} $</b>\n"
        f"Текущий баланс долларов: <b>{new_usd:,.2f} $</b>",
        parse_mode="HTML",
    )


@dp.callback_query(F.data == "shop:usd")
async def cb_shop_usd(cb: CallbackQuery) -> None:
    await _ack_cb_instant(cb)
    user = await db.get_user(cb.from_user.id)
    lines = [
        f"💲 <b>Магазин за доллары ($)</b> | Баланс: <b>{float(user['usd']):,.2f} $</b>",
        "━━━━━━━━━━━━━━━━━━━━\n",
        "<b>🍔 Еда и энергия:</b>",
    ]
    rows: List[List[InlineKeyboardButton]] = []
    for fid, f in FOOD_ITEMS.items():
        em = f.get("emoji", "🍽️")
        eff_desc = "МАКС 🌱 и 🔥" if f.get("full_restore") else f"+{f['energy']} 🌱/🔥"
        lines.append(f"• {em} {f['name']} ({eff_desc}) — <b>{f['price_usd']:g} $</b>")
        rows.append([InlineKeyboardButton(text=f"{em} {f['name']} ({f['price_usd']:g}$)", callback_data=f"buy_usd:food:{fid}")])

    lines.append(f"\n<b>✨ Мифические крафт-инструменты (по {MYTHIC_SHOP_PRICE_USD:g} $):</b>")
    for item_id, item in SHOP_CRAFT_ITEMS.items():
        em = item.get("emoji", "✨")
        lines.append(f"• {em} <b>{item['name']}</b> ({item['job_title']}, ЗП x1.65) — <b>{item['shop_usd']:g} $</b>")
        rows.append([InlineKeyboardButton(text=f"{em} {item['name']} ({item['shop_usd']:g}$)", callback_data=f"buy_usd:craft:{item_id}")])

    lines.append("\n<b>💎 Люксовые кейсы за доллары:</b>")
    for cid in ("case_car_lux", "case_house_lux"):
        cfg = CASES_CONFIG[cid]
        lines.append(f"• {cfg['emoji']} {cfg['name']} (90% средний / 10% премиум) — <b>{cfg['price']:,.0f} $</b>")
        rows.append([InlineKeyboardButton(text=f"{cfg['emoji']} Купить {cfg['name']} ({cfg['price']:,.0f}$)", callback_data=f"case:open:{cid}")])

    lines.append(
        f"\n<b>🎟 Месячный пропуск (30 дней) — {MONTH_PASS_PRICE_USD:,.0f} $:</b>\n"
        f"• +30% к зарплатам на работах и +25% к XP\n"
        f"• +30 к лимиту выносливости новичков и основы\n"
        f"• Банк +15% каждые 12ч, комиссии банка в 2 раза ниже (1% / 1.5%)\n"
        f"• Комиссия маркета 1% вместо 5% и повышенные шансы крафта"
    )
    rows.append([InlineKeyboardButton(text=f"🎟 Месячный пропуск ({MONTH_PASS_PRICE_USD:,.0f}$)", callback_data="buy_usd:pass")])
    rows.append([InlineKeyboardButton(text="⬅️ Назад в магазин", callback_data="shop:root")])
    await send_fast(cb, "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows), already_acked=True)


@dp.callback_query(F.data.startswith("buy_usd:"))
async def cb_buy_usd(cb: CallbackQuery) -> None:
    await _ack_cb_instant(cb)
    parts = cb.data.split(":")
    kind = parts[1]
    user = await db.get_user(cb.from_user.id)
    usd_bal = float(user["usd"])

    if kind == "pass":
        if usd_bal < MONTH_PASS_PRICE_USD:
            await send_fast(cb, "❌ Недостаточно долларов.", InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="shop:usd")]]), already_acked=True)
            return
        new_until = max(float(user["pass_until"]), time.time()) + MONTH_PASS_DURATION_SEC
        await db.save_user_fields(cb.from_user.id, {"usd": round(usd_bal - MONTH_PASS_PRICE_USD, 2), "pass_until": new_until})
        await send_fast(cb, "🎉 <b>Месячный пропуск активирован на 30 дней!</b>", InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="shop:usd")]]), already_acked=True)
        return

    if kind == "craft":
        item_id = parts[2]
        item = SHOP_CRAFT_ITEMS.get(item_id)
        if not item:
            return
        price = float(item["shop_usd"])
        if usd_bal < price:
            await send_fast(cb, "❌ Недостаточно долларов.", InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="shop:usd")]]), already_acked=True)
            return
        inv = dict(user["inventory"] or {})
        inv[item_id] = int(inv.get(item_id, 0)) + 1
        await db.save_user_fields(cb.from_user.id, {"usd": round(usd_bal - price, 2), "inventory": inv})
        await send_fast(cb, f"✅ Куплено: <b>{item['name']}</b>.", InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="shop:usd")]]), already_acked=True)
        return

    if kind == "food":
        fid = parts[2]
        food = FOOD_ITEMS.get(fid)
        if not food:
            return
        price = float(food["price_usd"])
        if usd_bal < price:
            await send_fast(cb, "❌ Недостаточно долларов.", InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="shop:usd")]]), already_acked=True)
            return

        r_max = int(user["rookie_max_energy"])
        m_max = int(user["main_max_energy"])
        if food.get("full_restore"):
            new_r = r_max
            new_m = m_max
            restore_note = f"полностью восстановлены 🌱 ({new_r}/{r_max}) и 🔥 ({new_m}/{m_max})"
        else:
            add_e = int(food["energy"])
            new_r = min(r_max, int(user["rookie_energy"]) + add_e)
            new_m = min(m_max, int(user["main_energy"]) + add_e)
            restore_note = f"+{add_e} 🌱 и 🔥"

        await db.save_user_fields(cb.from_user.id, {
            "usd": round(usd_bal - price, 2),
            "rookie_energy": new_r,
            "main_energy": new_m,
        })
        em = food.get("emoji", "🍽️")
        await send_fast(cb, f"{em} Съедено: <b>{food['name']}</b> ({restore_note}).", InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="shop:usd")]]), already_acked=True)


@dp.callback_query(F.data == "shop:rub")
async def cb_shop_rub(cb: CallbackQuery) -> None:
    await _ack_cb_instant(cb)
    user = await db.get_user(cb.from_user.id)
    await send_fast(
        cb,
        f"₽ <b>Магазин за рубли</b> | Баланс: <b>{float(user['rub']):,.2f} ₽</b>\n━━━━━━━━━━━━━━━━━━━━",
        InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🚗 Автосалон", callback_data="car_cls:low")],
            [InlineKeyboardButton(text="🏠 Дома", callback_data="shop:houses")],
            [InlineKeyboardButton(text="📦 Обычные кейсы (₽)", callback_data="nav:cases")],
            [InlineKeyboardButton(text="⬅️ Назад в магазин", callback_data="shop:root")],
        ]),
        already_acked=True,
    )


@dp.callback_query(F.data.startswith("car_cls:"))
async def cb_car_class(cb: CallbackQuery) -> None:
    await _ack_cb_instant(cb)
    cls_code = cb.data.split(":", 1)[1]
    user = await db.get_user(cb.from_user.id)
    owned_cars = set(user["cars"] or [])
    filtered = [c for c in CARS.values() if c["class"] == cls_code]
    lines = [f"🚗 <b>Автосалон</b> | Баланс: <b>{float(user['rub']):,.2f} ₽</b>\n━━━━━━━━━━━━━━━━━━━━\n"]
    rows: List[List[InlineKeyboardButton]] = []
    for c in filtered[:10]:
        mark = " [В гараже]" if c["id"] in owned_cars else ""
        lines.append(f"• <b>{c['name']}</b> — <b>{c['price_rub']:,} ₽</b> (+{c['rating']}⭐){mark}")
        if c["id"] not in owned_cars:
            rows.append([InlineKeyboardButton(text=f"🚗 {c['name']} ({c['price_rub']:,}₽)", callback_data=f"buy_car:{c['id']}")])
    rows.append([InlineKeyboardButton(text="🚙 Низкий класс", callback_data="car_cls:low")])
    rows.append([InlineKeyboardButton(text="🚘 Средний класс", callback_data="car_cls:mid")])
    rows.append([InlineKeyboardButton(text="🏎 Премиум-класс", callback_data="car_cls:prem")])
    rows.append([InlineKeyboardButton(text="⬅️ Назад в магазин за рубли", callback_data="shop:rub")])
    await send_fast(cb, "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows), already_acked=True)


@dp.callback_query(F.data.startswith("buy_car:"))
async def cb_buy_car(cb: CallbackQuery) -> None:
    await _ack_cb_instant(cb)
    car_id = cb.data.split(":", 1)[1]
    car = CARS.get(car_id)
    user = await db.get_user(cb.from_user.id)
    cars = list(user["cars"] or [])
    if not car or car_id in cars:
        return
    if float(user["rub"]) < float(car["price_rub"]):
        await send_fast(cb, "❌ Недостаточно рублей.", InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data=f"car_cls:{car['class']}")]]), already_acked=True)
        return
    await db.save_user_fields(cb.from_user.id, {
        "rub": round(float(user["rub"]) - float(car["price_rub"]), 2),
        "cars": cars + [car_id],
    })
    await send_fast(cb, f"🚗 Куплено: <b>{car['name']}</b>!", InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🚗 Гараж", callback_data="nav:garage")]]), already_acked=True)


@dp.callback_query(F.data == "nav:garage")
async def cb_nav_garage(cb: CallbackQuery) -> None:
    await _ack_cb_instant(cb)
    user = await db.get_user(cb.from_user.id)
    cars = user["cars"] or []
    text = "🚗 <b>Гараж пуст</b>." if not cars else "🚗 <b>Гараж:</b>\n" + "\n".join(f"• <b>{CARS[c]['name']}</b> (+{CARS[c]['rating']}⭐)" for c in cars if c in CARS)
    await send_fast(cb, text, InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="👤 Профиль", callback_data="nav:profile")]]), already_acked=True)


@dp.callback_query(F.data == "shop:houses")
async def cb_shop_houses(cb: CallbackQuery) -> None:
    await _ack_cb_instant(cb)
    user = await db.get_user(cb.from_user.id)
    houses_owned = user["houses"] or {}
    total_houses = sum(int(v) for v in houses_owned.values())
    lines = [f"🏠 <b>Дома</b> (<b>{total_houses}/{MAX_HOUSES_TOTAL}</b>) | Баланс: <b>{float(user['rub']):,.2f} ₽</b>\n━━━━━━━━━━━━━━━━━━━━\n"]
    rows: List[List[InlineKeyboardButton]] = []
    for hid, h in HOUSES.items():
        cnt = int(houses_owned.get(hid, 0))
        lines.append(f"• <b>{h['class_name']}</b> — <b>{h['price_rub']:,} ₽</b> ({cnt}/{h['max_buy']}, +{h['work_bonus_pct']}% ЗП, +{h['rating']}⭐)")
        if cnt < int(h["max_buy"]) and total_houses < MAX_HOUSES_TOTAL:
            rows.append([InlineKeyboardButton(text=f"🏠 {h['class_name']} ({h['price_rub']:,}₽)", callback_data=f"buy_house:{hid}")])
    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="shop:rub")])
    await send_fast(cb, "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows), already_acked=True)


@dp.callback_query(F.data.startswith("buy_house:"))
async def cb_buy_house(cb: CallbackQuery) -> None:
    await _ack_cb_instant(cb)
    hid = cb.data.split(":", 1)[1]
    h = HOUSES.get(hid)
    if not h:
        return
    user = await db.get_user(cb.from_user.id)
    houses_owned = dict(user["houses"] or {})
    total_houses = sum(int(v) for v in houses_owned.values())
    cnt = int(houses_owned.get(hid, 0))
    if total_houses >= MAX_HOUSES_TOTAL or cnt >= int(h["max_buy"]) or float(user["rub"]) < float(h["price_rub"]):
        await send_fast(cb, "❌ Невозможно купить дом (проверьте баланс и лимиты).", InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="shop:houses")]]), already_acked=True)
        return
    houses_owned[hid] = cnt + 1
    await db.save_user_fields(cb.from_user.id, {
        "rub": round(float(user["rub"]) - float(h["price_rub"]), 2),
        "houses": houses_owned,
    })
    await send_fast(cb, f"🏠 Куплен: <b>{h['class_name']}</b>!", InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🏠 Мои дома", callback_data="nav:houses_owned")]]), already_acked=True)


@dp.callback_query(F.data == "nav:houses_owned")
async def cb_houses_owned(cb: CallbackQuery) -> None:
    await _ack_cb_instant(cb)
    user = await db.get_user(cb.from_user.id)
    houses_owned = user["houses"] or {}
    text = "🏠 Домов пока нет." if not houses_owned else "🏠 <b>Ваши дома:</b>\n" + "\n".join(
        f"• <b>{HOUSES[hid]['class_name']}</b> x{cnt}" for hid, cnt in houses_owned.items() if hid in HOUSES and int(cnt) > 0
    )
    await send_fast(cb, text, InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="👤 Профиль", callback_data="nav:profile")]]), already_acked=True)


# ================= МАРКЕТ И АРЕНДА =================

def market_hub_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🛍 Лоты маркета (купить / выставить)", callback_data="hub:market_list")],
        [InlineKeyboardButton(text="💰 Скупщик ресурсов за рубли", callback_data="hub:buyer")],
        [InlineKeyboardButton(text="⏳ Аренда (только крафт-предметы)", callback_data="hub:rentals")],
        [InlineKeyboardButton(text="🏠 В главное меню", callback_data="jobs:close")],
    ])


def _market_hub_text() -> str:
    return (
        "🛍 <b>Маркет и аренда</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "🛍 <b>Маркет:</b> покупка и выставление домов, машин, ресурсов и крафт-предметов (комиссия 5% или 1% с пропуском идёт в казну Маркета).\n"
        "💰 <b>Скупщик:</b> мгновенная продажа добытых ресурсов по фиксированной цене.\n"
        "⏳ <b>Аренда:</b> сдавать и брать можно <b>только крафт-предметы</b>."
    )


@dp.message(F.text == "🛍 Маркет")
async def menu_market_hub(message: Message, state: FSMContext) -> None:
    await state.clear()
    await send_fast(message, _market_hub_text(), market_hub_kb())


@dp.callback_query(F.data == "hub:root")
async def cb_hub_root(cb: CallbackQuery, state: FSMContext) -> None:
    await _ack_cb_instant(cb)
    await state.clear()
    await send_fast(cb, _market_hub_text(), market_hub_kb(), already_acked=True)


@dp.callback_query(F.data == "hub:market_list")
async def cb_hub_market_list(cb: CallbackQuery, state: FSMContext) -> None:
    await _ack_cb_instant(cb)
    await state.clear()
    pool = await db.get_pool()
    async with pool.acquire() as conn:
        lots = await conn.fetch("SELECT * FROM market_listings ORDER BY listing_id DESC LIMIT 10")
    lines = ["🛍 <b>Маркет игроков</b>", "━━━━━━━━━━━━━━━━━━━━\n"]
    rows: List[List[InlineKeyboardButton]] = []
    if not lots:
        lines.append("Сейчас выставленных лотов нет.")
    for lot in lots:
        lines.append(f"• <b>Лот #{lot['listing_id']}</b> — {lot['item_name']} (x{lot['qty']}) · <b>{float(lot['price_rub']):,.0f} ₽</b>")
        rows.append([InlineKeyboardButton(text=f"🛒 Купить #{lot['listing_id']} ({float(lot['price_rub']):,.0f} ₽)", callback_data=f"mkt:buy:{lot['listing_id']}")])
    rows.append([InlineKeyboardButton(text="➕ Выставить свой лот (кнопками)", callback_data="mkt:cat")])
    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="hub:root")])
    await send_fast(cb, "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows), already_acked=True)


@dp.callback_query(F.data.startswith("mkt:buy:"))
async def cb_mkt_buy(cb: CallbackQuery) -> None:
    await _ack_cb_instant(cb)
    lid = int(cb.data.split(":", 2)[2])
    _, msg = await db.buy_market_listing(cb.from_user.id, lid)
    await send_fast(cb, msg, InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ К маркету", callback_data="hub:market_list")]]), already_acked=True)


@dp.callback_query(F.data == "mkt:cat")
async def cb_mkt_cat(cb: CallbackQuery, state: FSMContext) -> None:
    await _ack_cb_instant(cb)
    await state.clear()
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🏠 Мои дома", callback_data="mkt:pick_cat:house")],
        [InlineKeyboardButton(text="🚗 Мои машины", callback_data="mkt:pick_cat:car")],
        [InlineKeyboardButton(text="📦 Ресурсы", callback_data="mkt:pick_cat:res")],
        [InlineKeyboardButton(text="🔨 Крафт-предметы", callback_data="mkt:pick_cat:craft")],
        [InlineKeyboardButton(text="⬅️ Назад", callback_data="hub:market_list")],
    ])
    await send_fast(cb, "➕ <b>Выставить на маркет</b>\nВыберите категорию объекта:", kb, already_acked=True)


@dp.callback_query(F.data.startswith("mkt:pick_cat:"))
async def cb_mkt_pick_cat(cb: CallbackQuery) -> None:
    await _ack_cb_instant(cb)
    cat_kind = cb.data.split(":", 2)[2]
    user = await db.get_user(cb.from_user.id)
    rows: List[List[InlineKeyboardButton]] = []
    lines = ["Выберите объект для выставления:\n"]

    if cat_kind == "house":
        houses = user.get("houses") or {}
        for hid, cnt in houses.items():
            if hid in HOUSES and int(cnt) > 0:
                h = HOUSES[hid]
                lines.append(f"• {h['class_name']} (в наличии: {cnt})")
                rows.append([InlineKeyboardButton(text=f"🏠 {h['class_name']} (x{cnt})", callback_data=f"mkt:sel:house:{hid}:{cnt}")])
        if not rows:
            lines.append("У вас нет домов.")

    elif cat_kind == "car":
        for cid in (user.get("cars") or []):
            if cid in CARS:
                c = CARS[cid]
                lines.append(f"• {c['name']}")
                rows.append([InlineKeyboardButton(text=f"🚗 {c['name']}", callback_data=f"mkt:sel:car:{cid}:1")])
        if not rows:
            lines.append("У вас нет машин в гараже.")

    elif cat_kind == "res":
        inv = user.get("inventory") or {}
        for rid, r in RESOURCES.items():
            cnt = int(inv.get(rid, 0))
            if cnt > 0:
                lines.append(f"• {r['name']} (x{cnt})")
                rows.append([InlineKeyboardButton(text=f"📦 {r['name']} (x{cnt})", callback_data=f"mkt:sel:res:{rid}:{cnt}")])
        if not rows:
            lines.append("У вас нет ресурсов.")

    elif cat_kind == "craft":
        inv = user.get("inventory") or {}
        cat = get_all_items_catalog()
        for iid, cnt in inv.items():
            if int(cnt) > 0 and is_craft_item_id(iid):
                iname = cat.get(iid, {}).get("name", iid)
                lines.append(f"• {iname} (x{cnt})")
                rows.append([InlineKeyboardButton(text=f"🔨 {iname} (x{cnt})", callback_data=f"mkt:sel:craft:{iid}:{cnt}")])
        if not rows:
            lines.append("У вас нет крафт-предметов.")

    rows.append([InlineKeyboardButton(text="⬅️ К категориям", callback_data="mkt:cat")])
    await send_fast(cb, "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows), already_acked=True)


@dp.callback_query(F.data.startswith("mkt:sel:"))
async def cb_mkt_sel_item(cb: CallbackQuery, state: FSMContext) -> None:
    await _ack_cb_instant(cb)
    _, _, kind, obj_id, max_cnt_str = cb.data.split(":", 4)
    max_cnt = int(max_cnt_str)
    await state.update_data(mkt_kind=kind, mkt_obj_id=obj_id, mkt_max_cnt=max_cnt)

    if max_cnt <= 1:
        await state.update_data(mkt_qty=1)
        await state.set_state(GameStates.market_custom_price)
        await send_fast(
            cb,
            "Введите цену продажи в рублях (<b>₽</b>):",
            InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="mkt:cat")]]),
            already_acked=True,
        )
        return

    qty_buttons: List[List[InlineKeyboardButton]] = []
    preset_row = [InlineKeyboardButton(text=f"{q} шт.", callback_data=f"mkt:qty:{q}") for q in (1, 5, 10) if q <= max_cnt]
    if preset_row:
        qty_buttons.append(preset_row)
    qty_buttons.append([InlineKeyboardButton(text=f"Все ({max_cnt} шт.)", callback_data=f"mkt:qty:{max_cnt}")])
    qty_buttons.append([InlineKeyboardButton(text="✍️ Своё количество", callback_data="mkt:qty_custom")])
    qty_buttons.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="mkt:cat")])
    await send_fast(cb, f"Выберите количество (доступно: <b>{max_cnt}</b>):", InlineKeyboardMarkup(inline_keyboard=qty_buttons), already_acked=True)


@dp.callback_query(F.data.startswith("mkt:qty:"))
async def cb_mkt_qty(cb: CallbackQuery, state: FSMContext) -> None:
    await _ack_cb_instant(cb)
    qty = int(cb.data.split(":", 2)[2])
    await state.update_data(mkt_qty=qty)
    await state.set_state(GameStates.market_custom_price)
    await send_fast(
        cb,
        f"Выбрано кол-во: <b>{qty}</b>. Введите цену за лот в рублях (<b>₽</b>):",
        InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="mkt:cat")]]),
        already_acked=True,
    )


@dp.callback_query(F.data == "mkt:qty_custom")
async def cb_mkt_qty_custom(cb: CallbackQuery, state: FSMContext) -> None:
    await _ack_cb_instant(cb)
    data = await state.get_data()
    max_cnt = int(data.get("mkt_max_cnt", 1))
    await state.set_state(GameStates.market_custom_qty)
    await send_fast(
        cb,
        f"Введите количество (от 1 до <b>{max_cnt}</b>):",
        InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="mkt:cat")]]),
        already_acked=True,
    )


@dp.message(GameStates.market_custom_qty)
async def msg_mkt_custom_qty(message: Message, state: FSMContext) -> None:
    data = await state.get_data()
    max_cnt = int(data.get("mkt_max_cnt", 1))
    try:
        qty = int((message.text or "").strip())
    except Exception:
        await message.answer("Введите целое число.")
        return
    if not (1 <= qty <= max_cnt):
        await message.answer(f"Введите число от 1 до {max_cnt}.")
        return
    await state.update_data(mkt_qty=qty)
    await state.set_state(GameStates.market_custom_price)
    await message.answer("Введите цену за лот в рублях (<b>₽</b>):", parse_mode="HTML")


@dp.message(GameStates.market_custom_price)
async def msg_mkt_custom_price(message: Message, state: FSMContext) -> None:
    try:
        price = float((message.text or "").replace(",", ".").strip())
    except Exception:
        await message.answer("Введите корректную цену.")
        return
    if price <= 0:
        await message.answer("Цена должна быть больше 0.")
        return

    data = await state.get_data()
    kind = str(data.get("mkt_kind", ""))
    obj_id = str(data.get("mkt_obj_id", ""))
    qty = int(data.get("mkt_qty", 1))
    user = await db.get_user(message.from_user.id)

    if kind == "car":
        cars = list(user.get("cars") or [])
        if obj_id not in cars:
            await state.clear()
            await message.answer("❌ Машина не найдена в гараже.")
            return
        cars.remove(obj_id)
        await db.save_user_fields(message.from_user.id, {"cars": cars})
        ok, msg = await db.add_market_listing(message.from_user.id, obj_id, 1, price)
        if not ok:
            cars.append(obj_id)
            await db.save_user_fields(message.from_user.id, {"cars": cars})
    elif kind == "house":
        houses = dict(user.get("houses") or {})
        have = int(houses.get(obj_id, 0))
        if have < qty:
            await state.clear()
            await message.answer("❌ Недостаточно домов.")
            return
        houses[obj_id] = have - qty
        if houses[obj_id] <= 0:
            houses.pop(obj_id, None)
        await db.save_user_fields(message.from_user.id, {"houses": houses})
        ok, msg = await db.add_market_listing(message.from_user.id, obj_id, qty, price)
        if not ok:
            houses[obj_id] = int(houses.get(obj_id, 0)) + qty
            await db.save_user_fields(message.from_user.id, {"houses": houses})
    else:
        _, msg = await db.add_market_listing(message.from_user.id, obj_id, qty, price)

    await state.clear()
    await message.answer(msg, parse_mode="HTML")


@dp.callback_query(F.data == "hub:buyer")
async def cb_hub_buyer(cb: CallbackQuery) -> None:
    await _ack_cb_instant(cb)
    user = await db.get_user(cb.from_user.id)
    inv = user["inventory"] or {}
    lines = ["💰 <b>Скупщик ресурсов</b>", "━━━━━━━━━━━━━━━━━━━━\n"]
    rows: List[List[InlineKeyboardButton]] = []
    for rid, r in RESOURCES.items():
        cnt = int(inv.get(rid, 0))
        if cnt > 0:
            lines.append(f"• <b>{r['name']}</b> — в наличии x{cnt} · сумма: <b>{cnt * float(r['sell_rub']):,.0f} ₽</b>")
            rows.append([InlineKeyboardButton(text=f"💵 Продать {r['name']} x{cnt}", callback_data=f"buyer:sell_res:{rid}")])
    if not rows:
        lines.append("У вас пока нет ресурсов для продажи.")
    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="hub:root")])
    await send_fast(cb, "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows), already_acked=True)


@dp.callback_query(F.data.startswith("buyer:sell_res:"))
async def cb_buyer_sell_res(cb: CallbackQuery) -> None:
    await _ack_cb_instant(cb)
    rid = cb.data.split(":", 2)[2]
    res = RESOURCES.get(rid)
    user = await db.get_user(cb.from_user.id)
    inv = dict(user["inventory"] or {})
    cnt = int(inv.get(rid, 0))
    if cnt <= 0 or not res:
        return
    total = round(cnt * float(res["sell_rub"]), 2)
    inv.pop(rid, None)
    await db.save_user_fields(cb.from_user.id, {"inventory": inv, "rub": round(float(user["rub"]) + total, 2)})
    await send_fast(cb, f"✅ Продано <b>{res['name']} x{cnt}</b> за <b>{total:,.2f} ₽</b>.", InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ К скупщику", callback_data="hub:buyer")]]), already_acked=True)


@dp.callback_query(F.data == "hub:rentals")
async def cb_hub_rentals(cb: CallbackQuery, state: FSMContext) -> None:
    await _ack_cb_instant(cb)
    await state.clear()
    pool = await db.get_pool()
    async with pool.acquire() as conn:
        open_list = await conn.fetch("SELECT * FROM rentals WHERE status = 'open' ORDER BY rental_id DESC LIMIT 10")
    lines = [
        "⏳ <b>Аренда крафт-предметов</b>",
        "━━━━━━━━━━━━━━━━━━━━",
        "В аренду сдаются и берутся <b>только крафт-предметы</b>.\n",
    ]
    rows: List[List[InlineKeyboardButton]] = []
    if not open_list:
        lines.append("Свободных предложений аренды пока нет.")
    for r in open_list:
        total = float(r["price_per_hour_rub"]) * int(r["duration_hours"])
        lines.append(f"• <b>#{r['rental_id']}</b> — {r['item_name']} · <b>{float(r['price_per_hour_rub']):,.0f} ₽/ч</b> × {r['duration_hours']} ч. (итого <b>{total:,.0f} ₽</b>)")
        rows.append([InlineKeyboardButton(text=f"⏳ Арендовать #{r['rental_id']} ({total:,.0f} ₽)", callback_data=f"rent:take:{r['rental_id']}")])
    rows.append([InlineKeyboardButton(text="📤 Сдать крафт-предмет (кнопками)", callback_data="rent:pick_item")])
    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="hub:root")])
    await send_fast(cb, "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows), already_acked=True)


@dp.callback_query(F.data == "rent:pick_item")
async def cb_rent_pick_item(cb: CallbackQuery) -> None:
    await _ack_cb_instant(cb)
    user = await db.get_user(cb.from_user.id)
    inv = user.get("inventory") or {}
    cat = get_all_items_catalog()
    rows: List[List[InlineKeyboardButton]] = []
    for iid, cnt in inv.items():
        if int(cnt) > 0 and is_craft_item_id(iid):
            iname = cat.get(iid, {}).get("name", iid)
            rows.append([InlineKeyboardButton(text=f"🔨 {iname} (x{cnt})", callback_data=f"rent:item:{iid}")])
    if not rows:
        await send_fast(
            cb,
            "❌ У вас нет крафт-предметов для сдачи в аренду.",
            InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="hub:rentals")]]),
            already_acked=True,
        )
        return
    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="hub:rentals")])
    await send_fast(cb, "📤 <b>Сдать крафт-предмет в аренду</b>\nВыберите предмет:", InlineKeyboardMarkup(inline_keyboard=rows), already_acked=True)


@dp.callback_query(F.data.startswith("rent:item:"))
async def cb_rent_item(cb: CallbackQuery, state: FSMContext) -> None:
    await _ack_cb_instant(cb)
    item_id = cb.data.split(":", 2)[2]
    await state.update_data(rent_item_id=item_id)
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="1 ч.", callback_data="rent:hrs:1"),
            InlineKeyboardButton(text="3 ч.", callback_data="rent:hrs:3"),
            InlineKeyboardButton(text="6 ч.", callback_data="rent:hrs:6"),
        ],
        [
            InlineKeyboardButton(text="12 ч.", callback_data="rent:hrs:12"),
            InlineKeyboardButton(text="24 ч.", callback_data="rent:hrs:24"),
        ],
        [InlineKeyboardButton(text="⬅️ Назад", callback_data="rent:pick_item")],
    ])
    await send_fast(cb, "Выберите длительность аренды:", kb, already_acked=True)


@dp.callback_query(F.data.startswith("rent:hrs:"))
async def cb_rent_hrs(cb: CallbackQuery, state: FSMContext) -> None:
    await _ack_cb_instant(cb)
    hrs = int(cb.data.split(":", 2)[2])
    await state.update_data(rent_hrs=hrs)
    await state.set_state(GameStates.rental_custom_price)
    await send_fast(
        cb,
        f"Срок: <b>{hrs} ч.</b> Введите цену аренды за 1 час в рублях (<b>₽</b>):",
        InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="hub:rentals")]]),
        already_acked=True,
    )


@dp.message(GameStates.rental_custom_price)
async def msg_rent_custom_price(message: Message, state: FSMContext) -> None:
    try:
        pph = float((message.text or "").replace(",", ".").strip())
    except Exception:
        await message.answer("Введите корректное число.")
        return
    if pph <= 0:
        await message.answer("Цена должна быть больше 0.")
        return
    data = await state.get_data()
    item_id = str(data.get("rent_item_id", ""))
    hrs = int(data.get("rent_hrs", 1))
    _, msg = await db.create_rental(message.from_user.id, item_id, pph, hrs)
    await state.clear()
    await message.answer(msg, parse_mode="HTML")


@dp.callback_query(F.data.startswith("rent:take:"))
async def cb_rent_take(cb: CallbackQuery) -> None:
    await _ack_cb_instant(cb)
    rid = int(cb.data.split(":", 2)[2])
    _, msg = await db.take_rental(cb.from_user.id, rid)
    await send_fast(cb, msg, InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ К аренде", callback_data="hub:rentals")]]), already_acked=True)


# ================= БИЗНЕСЫ =================

async def _build_limited_biz_overview() -> tuple[str, InlineKeyboardMarkup]:
    lines = [
        "💎 <b>Лимитированные бизнесы (по 1 шт. на весь сервер)</b>",
        "━━━━━━━━━━━━━━━━━━━━\n",
    ]
    for bid in LIMITED_BIZ_IDS:
        b = BUSINESSES[bid]
        tr = await db.get_biz_treasury(bid)
        lines.append(
            f"{b['emoji']} <b>{b['name']}</b> — {b['income_desc']}\n"
            f"   Казна: <b>{tr:,.2f} ₽</b>"
        )

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="💰 Забрать казну лимит-бизнесов", callback_data="biz:claim_menu")],
        [InlineKeyboardButton(text="🏛 Перейти на аукцион", callback_data="auc:open_menu")],
        [InlineKeyboardButton(text="⬅️ В раздел бизнесов", callback_data="biz:menu_back")],
    ])
    return "\n".join(lines), kb


async def _build_biz_upgrade_screen(user_id: int) -> tuple[str, InlineKeyboardMarkup]:
    user = await db.get_user(user_id)
    biz_map = user.get("businesses") or {}
    lines = [
        f"⬆️ <b>Улучшение бизнесов</b> | Баланс: <b>{float(user['rub']):,.2f} ₽</b>",
        "━━━━━━━━━━━━━━━━━━━━",
        "Старт с <b>1 ур.</b>, макс. <b>5 ур.</b> Каждый уровень выше 1-го даёт <b>+15%</b> к выхлопу/казне и <b>+10</b> рейтинга.",
        "Шансы прокачки: 1→2: <b>80%</b> · 2→3: <b>60%</b> · 3→4: <b>40%</b> · 4→5: <b>20%</b>.\n",
    ]
    rows: List[List[InlineKeyboardButton]] = []
    has_owned = False

    for bid, cnt in biz_map.items():
        if int(cnt) <= 0:
            continue
        b = BUSINESSES.get(bid)
        if not b:
            continue
        has_owned = True
        cur_lvl = get_biz_level(user, bid)
        bonus_pct = calc_biz_income_bonus_pct(cur_lvl)
        if cur_lvl >= MAX_BIZ_UPGRADE_LEVEL:
            lines.append(f"{b['emoji']} <b>{b['name']}</b> — <b>МАКС ({MAX_BIZ_UPGRADE_LEVEL} ур.)</b> · бонус <b>+{bonus_pct}%</b>")
        else:
            params = get_biz_upgrade_params(bid, cur_lvl)
            if params:
                chance_pct, cost = params
                lines.append(
                    f"{b['emoji']} <b>{b['name']}</b> — <b>{cur_lvl} ур.</b> (+{bonus_pct}%) → "
                    f"<b>{cur_lvl + 1} ур.</b>: <b>{cost:,.0f} ₽</b> · шанс <b>{chance_pct:g}%</b>"
                )
                rows.append([
                    InlineKeyboardButton(
                        text=f"⬆️ {b['name']} ({cur_lvl}→{cur_lvl + 1} ур. | {cost:,.0f}₽ | {chance_pct:g}%)",
                        callback_data=f"biz:upg:{bid}",
                    )
                ])

    if not has_owned:
        lines.append("У вас пока нет бизнесов для улучшения.")

    rows.append([InlineKeyboardButton(text="🏢 Мои бизнесы", callback_data="nav:biz_owned")])
    rows.append([InlineKeyboardButton(text="⬅️ В раздел бизнесов", callback_data="biz:menu_back")])
    return "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows)


async def _build_biz_store_screen(user_id: int) -> tuple[str, InlineKeyboardMarkup]:
    user = await db.get_user(user_id)
    lines = [
        f"🏢 <b>Бизнесы</b> | Баланс: <b>{float(user['rub']):,.2f} ₽</b>",
        "━━━━━━━━━━━━━━━━━━━━",
        "<i>9 лимитированных бизнесов (по 1 шт. на сервер) находятся на аукционе.</i>\n",
    ]
    rows: List[List[InlineKeyboardButton]] = []
    for bid in STOREFRONT_BIZ_IDS:
        b = BUSINESSES[bid]
        lines.append(f"{b['emoji']} <b>{b['name']}</b> — <b>{b['price_rub']:,} ₽</b>")
        rows.append([InlineKeyboardButton(text=f"{b['emoji']} Купить {b['name']} ({b['price_rub']:,}₽)", callback_data=f"biz:buy:{bid}")])

    rows.append([InlineKeyboardButton(text="💎 Все 9 лимит-бизнесов (1 шт./сервер)", callback_data="biz:lim_list")])
    rows.append([InlineKeyboardButton(text="⬆️ Улучшить бизнесы", callback_data="biz:upgrade_menu")])
    rows.append([InlineKeyboardButton(text="💰 Казна лимит-бизнесов", callback_data="biz:claim_menu")])
    rows.append([InlineKeyboardButton(text="🏛 Перейти на аукцион", callback_data="auc:open_menu")])
    rows.append([InlineKeyboardButton(text="🏠 В главное меню", callback_data="jobs:close")])
    return "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows)


@dp.message(F.text == "🏢 Бизнесы")
async def menu_biz(message: Message, state: FSMContext) -> None:
    await state.clear()
    await db.ensure_user(message.from_user.id, message.from_user.username or "", message.from_user.full_name or "Игрок")
    text, kb = await _build_biz_store_screen(message.from_user.id)
    await send_fast(message, text, kb)


@dp.callback_query(F.data == "biz:menu_back")
async def cb_biz_menu_back(cb: CallbackQuery) -> None:
    await _ack_cb_instant(cb)
    text, kb = await _build_biz_store_screen(cb.from_user.id)
    await send_fast(cb, text, kb, already_acked=True)


@dp.callback_query(F.data == "biz:lim_list")
async def cb_biz_lim_list(cb: CallbackQuery) -> None:
    await _ack_cb_instant(cb)
    text, kb = await _build_limited_biz_overview()
    await send_fast(cb, text, kb, already_acked=True)


@dp.callback_query(F.data == "biz:upgrade_menu")
async def cb_biz_upgrade_menu(cb: CallbackQuery) -> None:
    await _ack_cb_instant(cb)
    text, kb = await _build_biz_upgrade_screen(cb.from_user.id)
    await send_fast(cb, text, kb, already_acked=True)


@dp.callback_query(F.data.startswith("biz:upg:"))
async def cb_biz_upgrade(cb: CallbackQuery) -> None:
    await _ack_cb_instant(cb)
    bid = cb.data.split(":", 2)[2]
    b = BUSINESSES.get(bid)
    user = await db.get_user(cb.from_user.id)
    biz_map = dict(user.get("businesses") or {})
    if not b or int(biz_map.get(bid, 0)) <= 0:
        await send_fast(cb, "❌ У вас нет этого бизнеса.", InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="biz:upgrade_menu")]]), already_acked=True)
        return

    cur_lvl = get_biz_level(user, bid)
    if cur_lvl >= MAX_BIZ_UPGRADE_LEVEL:
        await send_fast(cb, f"✅ Бизнес <b>{b['name']}</b> уже на максимальном {MAX_BIZ_UPGRADE_LEVEL} уровне!", InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="biz:upgrade_menu")]]), already_acked=True)
        return

    params = get_biz_upgrade_params(bid, cur_lvl)
    if not params:
        return
    chance_pct, cost = params
    bal = float(user["rub"])
    if bal < cost:
        await send_fast(
            cb,
            f"❌ Недостаточно рублей (нужно <b>{cost:,.0f} ₽</b>, у вас <b>{bal:,.0f} ₽</b>).",
            InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="biz:upgrade_menu")]]),
            already_acked=True,
        )
        return

    new_bal = round(bal - cost, 2)
    success = random.uniform(0.0, 100.0) < chance_pct

    if success:
        new_lvl = cur_lvl + 1
        levels_map = get_biz_levels_map(user)
        levels_map[bid] = new_lvl
        await db.save_user_fields(cb.from_user.id, {"rub": new_bal, "biz_levels": levels_map})
        outcome_header = (
            f"🎉 <b>Успех!</b> {b['emoji']} <b>{b['name']}</b> прокачан на <b>{new_lvl} уровень</b> "
            f"(шанс был {chance_pct:g}%, бонус к выхлопу: <b>+{calc_biz_income_bonus_pct(new_lvl)}%</b>, +10 рейтинга)."
        )
    else:
        await db.save_user_fields(cb.from_user.id, {"rub": new_bal})
        outcome_header = (
            f"💥 <b>Неудача!</b> Прокачка {b['emoji']} <b>{b['name']}</b> на {cur_lvl + 1} ур. сорвалась "
            f"(шанс был {chance_pct:g}%). Потрачено <b>{cost:,.0f} ₽</b>, уровень остался <b>{cur_lvl}</b>."
        )

    screen_text, kb = await _build_biz_upgrade_screen(cb.from_user.id)
    await send_fast(cb, f"{outcome_header}\n\n{screen_text}", kb, already_acked=True)


@dp.callback_query(F.data.startswith("biz:buy:"))
async def cb_biz_buy(cb: CallbackQuery) -> None:
    await _ack_cb_instant(cb)
    bid = cb.data.split(":", 2)[2]
    await db.ensure_user(cb.from_user.id, cb.from_user.username or "", cb.from_user.full_name or "Игрок")
    ok, msg = await db.buy_storefront_business(cb.from_user.id, bid)
    if ok:
        user = await db.get_user(cb.from_user.id)
        levels_map = get_biz_levels_map(user)
        levels_map.setdefault(bid, 1)
        await db.save_user_fields(cb.from_user.id, {"biz_levels": levels_map})

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⬆️ Улучшить бизнесы", callback_data="biz:upgrade_menu")],
        [InlineKeyboardButton(text="🏢 Мои бизнесы", callback_data="nav:biz_owned")],
        [InlineKeyboardButton(text="👤 В профиль", callback_data="nav:profile")],
    ])
    await send_fast(cb, msg, kb, already_acked=True)


@dp.callback_query(F.data == "biz:claim_menu")
async def cb_biz_claim_menu(cb: CallbackQuery) -> None:
    await _ack_cb_instant(cb)
    user = await db.get_user(cb.from_user.id)
    biz_map = user["businesses"] or {}
    lines = ["💰 <b>Казна ваших лимитированных бизнесов</b>\n━━━━━━━━━━━━━━━━━━━━\n"]
    rows: List[List[InlineKeyboardButton]] = []
    has_any = False
    for bid, cnt in biz_map.items():
        if int(cnt) <= 0:
            continue
        b = BUSINESSES.get(bid)
        if b and b.get("limited"):
            has_any = True
            tr = await db.get_biz_treasury(bid)
            lvl = get_biz_level(user, bid)
            boost = calc_biz_income_bonus_pct(lvl)
            lines.append(f"{b['emoji']} <b>{b['name']}</b> ({lvl} ур., +{boost}%): в казне <b>{tr:,.2f} ₽</b>")
            rows.append([InlineKeyboardButton(text=f"💰 Забрать казну: {b['name']}", callback_data=f"biz:claim:{bid}")])
    if not has_any:
        lines.append("У вас пока нет лимитированных бизнесов.")
    rows.append([InlineKeyboardButton(text="⬆️ Улучшить бизнесы", callback_data="biz:upgrade_menu")])
    rows.append([InlineKeyboardButton(text="🏢 Мои бизнесы", callback_data="nav:biz_owned")])
    await send_fast(cb, "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows), already_acked=True)


@dp.callback_query(F.data.startswith("biz:claim:"))
async def cb_biz_claim(cb: CallbackQuery) -> None:
    await _ack_cb_instant(cb)
    bid = cb.data.split(":", 2)[2]
    user = await db.get_user(cb.from_user.id)
    lvl = get_biz_level(user, bid)
    boost = calc_biz_income_bonus_pct(lvl)
    base_tr = await db.get_biz_treasury(bid)

    ok, msg = await db.claim_biz_treasury(cb.from_user.id, bid)
    if ok and boost > 0 and base_tr > 0:
        extra_bonus = round(base_tr * (boost / 100.0), 2)
        fresh_user = await db.get_user(cb.from_user.id)
        await db.save_user_fields(cb.from_user.id, {"rub": round(float(fresh_user["rub"]) + extra_bonus, 2)})
        msg += f"\n⬆️ Надбавка за {lvl} ур. бизнеса (+{boost}%): <b>+{extra_bonus:,.2f} ₽</b>!"

    await send_fast(cb, msg, InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ К казне", callback_data="biz:claim_menu")]]), already_acked=True)


@dp.callback_query(F.data == "nav:biz_owned")
async def cb_biz_owned(cb: CallbackQuery) -> None:
    await _ack_cb_instant(cb)
    user = await db.get_user(cb.from_user.id)
    biz_map = user["businesses"] or {}
    if not biz_map:
        text = "🏢 У вас пока нет бизнесов."
    else:
        lines = ["🏢 <b>Ваши бизнесы:</b>\n━━━━━━━━━━━━━━━━━━━━\n"]
        for bid, cnt in biz_map.items():
            b = BUSINESSES.get(bid)
            if b and int(cnt) > 0:
                lvl = get_biz_level(user, bid)
                boost = calc_biz_income_bonus_pct(lvl)
                if b.get("limited"):
                    tr = await db.get_biz_treasury(bid)
                    lines.append(
                        f"{b['emoji']} <b>{b['name']}</b> [<code>{bid}</code>] x{cnt} · <b>{lvl} ур.</b> (+{boost}%) · Казна: <b>{tr:,.0f} ₽</b>"
                    )
                else:
                    lines.append(f"{b['emoji']} <b>{b['name']}</b> [<code>{bid}</code>] x{cnt} · <b>{lvl} ур.</b> (+{boost}%)")
        text = "\n".join(lines)
    await send_fast(
        cb,
        text,
        InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="⬆️ Улучшить бизнесы", callback_data="biz:upgrade_menu")],
            [InlineKeyboardButton(text="💰 Казна лимит-бизнесов", callback_data="biz:claim_menu")],
            [InlineKeyboardButton(text="🏛 Аукцион", callback_data="auc:open_menu")],
        ]),
        already_acked=True,
    )


# ================= АУКЦИОН =================

async def _push_auction_notifications(bot: Bot, notes: List[Dict[str, object]]) -> None:
    for n in notes:
        try:
            await bot.send_message(int(n["user_id"]), str(n["text"]), parse_mode="HTML")
        except Exception:
            pass


async def build_auction_text_and_kb() -> tuple[str, InlineKeyboardMarkup]:
    now = time.time()
    pool = await db.get_pool()
    async with pool.acquire() as conn:
        lots = await conn.fetch(
            "SELECT * FROM auctions WHERE status IN ('waiting_24h', 'bidding_30m', 'outbid_2m') ORDER BY auction_id ASC LIMIT 15"
        )

    lines = [
        "🏛 <b>Аукцион (лимит-бизнесы и крафт-предметы)</b>",
        "━━━━━━━━━━━━━━━━━━━━",
        "• Старт через <b>24 часа</b>, окно приёма ставок — <b>30 минут</b>",
        "• Если за 30 минут никто не поставил минимальную ставку — лот возвращается владельцу и его можно сразу выставить снова",
        "• При ставке включается таймер <b>2 минуты</b> на перебив",
        f"• Валюты: <b>₽</b> и <b>$</b> (курс <b>1 $ = {RUB_PER_USD:,.0f} ₽</b>)\n",
    ]
    if not lots:
        lines.append("Сейчас нет активных лотов.")
    for a in lots:
        curr_sym = "₽" if a["currency"] == "RUB" else "$"
        min_p = float(a["min_price"] or a["start_price"] or 0.0)
        cur_p = float(a["current_bid"] or 0.0)
        st = a["status"]
        if st == "waiting_24h":
            rem = format_duration(float(a["bidding_starts_at"]) - now)
            status_str = f"⏳ Старт через <b>{rem}</b>"
        elif st == "bidding_30m":
            rem = format_duration(float(a["bidding_ends_at"]) - now)
            status_str = f"🟢 Идут торги (<b>{rem}</b>)"
        else:
            rem = format_duration(AUCTION_OUTBID_WINDOW_SEC - (now - float(a["last_bid_at"] or now)))
            status_str = f"🔥 Перебив: <b>{rem}</b>"

        lines.append(
            f"#{a['auction_id']} | <b>{a['biz_name']}</b> · мин. <b>{min_p:,.0f} {curr_sym}</b> · текущая <b>{cur_p:,.0f} {curr_sym}</b> | {status_str}"
        )

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="💸 Сделать ставку (кнопками)", callback_data="auc:bid_lots")],
        [InlineKeyboardButton(text="📤 Выставить лимит-бизнес или крафт (кнопками)", callback_data="auc:create_type")],
        [InlineKeyboardButton(text="🔄 Обновить список лотов", callback_data="auc:open_menu")],
        [InlineKeyboardButton(text="🏠 В главное меню", callback_data="jobs:close")],
    ])
    return "\n".join(lines), kb


@dp.message(F.text == "🏛 Аукцион")
async def menu_auction(message: Message, state: FSMContext) -> None:
    await state.clear()
    text, kb = await build_auction_text_and_kb()
    await send_fast(message, text, kb)


@dp.callback_query(F.data == "auc:open_menu")
async def cb_auc_open_menu(cb: CallbackQuery, state: FSMContext) -> None:
    await _ack_cb_instant(cb)
    await state.clear()
    text, kb = await build_auction_text_and_kb()
    await send_fast(cb, text, kb, already_acked=True)


@dp.callback_query(F.data == "auc:bid_lots")
async def cb_auc_bid_lots(cb: CallbackQuery, state: FSMContext) -> None:
    await _ack_cb_instant(cb)
    await state.clear()
    pool = await db.get_pool()
    async with pool.acquire() as conn:
        active = await conn.fetch("SELECT * FROM auctions WHERE status IN ('bidding_30m', 'outbid_2m') ORDER BY auction_id ASC LIMIT 10")

    if not active:
        await send_fast(
            cb,
            "Сейчас нет лотов, по которым идут активные торги.",
            InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ К аукциону", callback_data="auc:open_menu")]]),
            already_acked=True,
        )
        return

    rows: List[List[InlineKeyboardButton]] = []
    for a in active:
        sym = "₽" if a["currency"] == "RUB" else "$"
        min_p = float(a["min_price"] or a["start_price"] or 0.0)
        cur_p = float(a["current_bid"] or 0.0)
        req_min = min_p if cur_p <= 0 else round(cur_p * 1.01, 2)
        rows.append([InlineKeyboardButton(text=f"#{a['auction_id']} {a['biz_name']} (от {req_min:,.0f} {sym})", callback_data=f"auc:pick_lot:{a['auction_id']}")])
    rows.append([InlineKeyboardButton(text="⬅️ К аукциону", callback_data="auc:open_menu")])
    await send_fast(cb, "💸 <b>Выберите лот для ставки:</b>", InlineKeyboardMarkup(inline_keyboard=rows), already_acked=True)


@dp.callback_query(F.data.startswith("auc:pick_lot:"))
async def cb_auc_pick_lot(cb: CallbackQuery, state: FSMContext) -> None:
    await _ack_cb_instant(cb)
    aid = int(cb.data.split(":", 2)[2])
    pool = await db.get_pool()
    async with pool.acquire() as conn:
        auc = await conn.fetchrow("SELECT * FROM auctions WHERE auction_id = $1", aid)
    if not auc:
        return
    sym = "₽" if auc["currency"] == "RUB" else "$"
    min_p = float(auc["min_price"] or auc["start_price"] or 0.0)
    cur_p = float(auc["current_bid"] or 0.0)
    base = min_p if cur_p <= 0 else round(cur_p * 1.01, 2)
    b_plus5 = round(base * 1.05, 2)
    b_plus15 = round(base * 1.15, 2)

    await state.update_data(auc_bid_id=aid)
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"Мин. ставка ({base:,.0f} {sym})", callback_data=f"auc:do_bid:{aid}:{base}")],
        [InlineKeyboardButton(text=f"+5% ({b_plus5:,.0f} {sym})", callback_data=f"auc:do_bid:{aid}:{b_plus5}")],
        [InlineKeyboardButton(text=f"+15% ({b_plus15:,.0f} {sym})", callback_data=f"auc:do_bid:{aid}:{b_plus15}")],
        [InlineKeyboardButton(text="✍️ Своя ставка", callback_data=f"auc:custom_bid:{aid}")],
        [InlineKeyboardButton(text="⬅️ К лотам", callback_data="auc:bid_lots")],
    ])
    await send_fast(cb, f"Лот <b>#{aid}</b> — <b>{auc['biz_name']}</b>\nВыберите сумму ставки:", kb, already_acked=True)


@dp.callback_query(F.data.startswith("auc:do_bid:"))
async def cb_auc_do_bid(cb: CallbackQuery, state: FSMContext) -> None:
    await _ack_cb_instant(cb)
    _, _, aid_str, amt_str = cb.data.split(":", 3)
    aid = int(aid_str)
    amt = float(amt_str)
    ok, msg, seller_id = await db.place_auction_bid(cb.from_user.id, aid, amt)
    await state.clear()
    await send_fast(cb, msg, InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ К аукциону", callback_data="auc:open_menu")]]), already_acked=True)
    if ok and seller_id and seller_id > 0:
        try:
            await cb.bot.send_message(seller_id, f"🔥 По лоту #{aid} сделана новая ставка <b>{amt:,.2f}</b>! Таймер: <b>2 минуты</b>.", parse_mode="HTML")
        except Exception:
            pass


@dp.callback_query(F.data.startswith("auc:custom_bid:"))
async def cb_auc_custom_bid(cb: CallbackQuery, state: FSMContext) -> None:
    await _ack_cb_instant(cb)
    aid = int(cb.data.split(":", 2)[2])
    await state.update_data(auc_bid_id=aid)
    await state.set_state(GameStates.auction_custom_bid)
    await send_fast(cb, f"Введите сумму вашей ставки для лота <b>#{aid}</b>:", InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data=f"auc:pick_lot:{aid}")]]), already_acked=True)


@dp.message(GameStates.auction_custom_bid)
async def msg_auc_custom_bid(message: Message, state: FSMContext) -> None:
    try:
        amt = float((message.text or "").replace(",", ".").strip())
    except Exception:
        await message.answer("Введите корректное число.")
        return
    data = await state.get_data()
    aid = int(data.get("auc_bid_id", 0))
    ok, msg, seller_id = await db.place_auction_bid(message.from_user.id, aid, amt)
    await state.clear()
    await message.answer(msg, parse_mode="HTML")
    if ok and seller_id and seller_id > 0:
        try:
            await message.bot.send_message(seller_id, f"🔥 По лоту #{aid} сделана новая ставка <b>{amt:,.2f}</b>! Таймер: <b>2 минуты</b>.", parse_mode="HTML")
        except Exception:
            pass


@dp.callback_query(F.data == "auc:create_type")
async def cb_auc_create_type(cb: CallbackQuery, state: FSMContext) -> None:
    await _ack_cb_instant(cb)
    await state.clear()
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="💎 Мой лимит-бизнес", callback_data="auc:pick_obj:biz")],
        [InlineKeyboardButton(text="🔨 Мой крафт-предмет", callback_data="auc:pick_obj:craft")],
        [InlineKeyboardButton(text="⬅️ К аукциону", callback_data="auc:open_menu")],
    ])
    await send_fast(cb, "📤 <b>Выставить на аукцион</b>\nЧто хотите выставить?", kb, already_acked=True)


@dp.callback_query(F.data.startswith("auc:pick_obj:"))
async def cb_auc_pick_obj(cb: CallbackQuery) -> None:
    await _ack_cb_instant(cb)
    kind = cb.data.split(":", 2)[2]
    user = await db.get_user(cb.from_user.id)
    rows: List[List[InlineKeyboardButton]] = []
    lines = ["Выберите предмет/бизнес для аукциона:\n"]

    if kind == "biz":
        biz_map = user.get("businesses") or {}
        for bid, cnt in biz_map.items():
            b = BUSINESSES.get(bid)
            if b and b.get("limited") and int(cnt) > 0:
                lines.append(f"• {b['emoji']} {b['name']}")
                rows.append([InlineKeyboardButton(text=f"{b['emoji']} {b['name']}", callback_data=f"auc:curr:biz:{bid}")])
        if not rows:
            lines.append("У вас нет лимитированных бизнесов.")
    else:
        inv = user.get("inventory") or {}
        cat = get_all_items_catalog()
        for iid, cnt in inv.items():
            if int(cnt) > 0 and is_craft_item_id(iid):
                iname = cat.get(iid, {}).get("name", iid)
                lines.append(f"• {iname} (x{cnt})")
                rows.append([InlineKeyboardButton(text=f"🔨 {iname}", callback_data=f"auc:curr:craft:{iid}")])
        if not rows:
            lines.append("У вас нет крафт-предметов.")

    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="auc:create_type")])
    await send_fast(cb, "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows), already_acked=True)


@dp.callback_query(F.data.startswith("auc:curr:"))
async def cb_auc_curr(cb: CallbackQuery) -> None:
    await _ack_cb_instant(cb)
    _, _, kind, obj_id = cb.data.split(":", 3)
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="₽ Рубли", callback_data=f"auc:set_curr:{kind}:{obj_id}:RUB"),
            InlineKeyboardButton(text="$ Доллары", callback_data=f"auc:set_curr:{kind}:{obj_id}:USD"),
        ],
        [InlineKeyboardButton(text="⬅️ Назад", callback_data="auc:create_type")],
    ])
    await send_fast(cb, "Выберите валюту торгов:", kb, already_acked=True)


@dp.callback_query(F.data.startswith("auc:set_curr:"))
async def cb_auc_set_curr(cb: CallbackQuery, state: FSMContext) -> None:
    await _ack_cb_instant(cb)
    _, _, kind, obj_id, curr = cb.data.split(":", 4)
    await state.update_data(auc_kind=kind, auc_obj_id=obj_id, auc_curr=curr)
    await state.set_state(GameStates.auction_custom_min)
    sym = "₽" if curr == "RUB" else "$"
    await send_fast(
        cb,
        f"Валюта: <b>{curr}</b>. Введите минимальную цену лота в <b>{sym}</b>:",
        InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="auc:create_type")]]),
        already_acked=True,
    )


@dp.message(GameStates.auction_custom_min)
async def msg_auc_custom_min(message: Message, state: FSMContext) -> None:
    try:
        min_p = float((message.text or "").replace(",", ".").strip())
    except Exception:
        await message.answer("Введите корректное число.")
        return
    if min_p <= 0:
        await message.answer("Цена должна быть больше 0.")
        return
    data = await state.get_data()
    kind = str(data.get("auc_kind", ""))
    obj_id = str(data.get("auc_obj_id", ""))
    curr = str(data.get("auc_curr", "RUB"))

    if kind == "biz":
        ok, msg = await db.create_limited_business_auction(message.from_user.id, obj_id, curr, min_p)
    else:
        ok, msg = await db.create_craft_item_auction(message.from_user.id, obj_id, curr, min_p)

    await state.clear()
    await message.answer(msg, parse_mode="HTML")


# ================= РЕЙТИНГИ =================

@dp.message(F.text == "🏆 Рейтинги")
async def menu_ratings(message: Message, state: FSMContext) -> None:
    await state.clear()
    users = await db.get_all_users()
    top = sorted(
        users,
        key=lambda u: db.calculate_rating(u) + calc_extra_biz_rating(u),
        reverse=True,
    )[:10]
    lines = ["🏆 <b>Топ-10 игроков по рейтингу</b>", "━━━━━━━━━━━━━━━━━━━━\n"]
    medals = ["🥇", "🥈", "🥉"]
    for idx, u in enumerate(top):
        prefix = medals[idx] if idx < 3 else f"<b>{idx + 1}.</b>"
        pts = db.calculate_rating(u) + calc_extra_biz_rating(u)
        lines.append(f"{prefix} <b>{u['full_name']}</b> — <b>{pts}</b> очков (ур. {u['level']})")
    if len(top) == 0:
        lines.append("Пока нет игроков.")
    await send_fast(message, "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🏠 В главное меню", callback_data="jobs:close")]]))


# ================= ИНФОРМАЦИЯ =================

def _info_sections_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="💼 Работы и уровни (1–20)", callback_data="info:jobs_levels")],
        [InlineKeyboardButton(text="🔨 Крафт и редкости", callback_data="info:craft")],
        [InlineKeyboardButton(text="🏢 Бизнесы, прокачка и казна", callback_data="info:biz")],
        [InlineKeyboardButton(text="🏦 Банк, казино, маркет и аукцион", callback_data="info:econ")],
        [InlineKeyboardButton(text="🏠 В главное меню", callback_data="jobs:close")],
    ])


def _info_section_text(sec: str) -> str:
    if sec == "jobs_levels":
        lvl_lines = "\n".join(f"• Ур. <b>{l}</b> ({thresh:,} XP): {LEVEL_BONUSES.get(l, {}).get('desc', '+1.5% оплаты')}" for l, thresh in sorted(LEVEL_XP_THRESHOLDS.items()))
        job_lines = "\n".join(
            f"• {j['emoji']} <b>{j['name']}</b> (ур. {j['req_level']}, {j['duration_sec']}с, -{j['energy']}⚡): {j['pay_min']:,}–{j['pay_max']:,} ₽, +{j['xp_gain']} XP"
            for j in JOBS.values()
        )
        return (
            "💼 <b>Работы и система уровней (1–20)</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            "• За каждый уровень выше 1-го: <b>+1.5%</b> к базовой оплате и рост лимита выносливости каждые 2 уровня (+5).\n"
            "• Восстановление энергии: новичковая <b>+1 раз в 2 мин</b>, основная <b>+1 раз в 3 мин</b>.\n"
            "• Новички (Шахта, Завод, Ферма): <b>100% успех</b> и <b>10% шанс ресурса</b>.\n"
            "• Хакер (20 ур.): <b>5% шанс дропа +5 $</b>.\n\n"
            f"<b>Работы:</b>\n{job_lines}\n\n"
            f"<b>Пороги уровней:</b>\n{lvl_lines}"
        )
    if sec == "craft":
        cost_str = ", ".join(f"{RESOURCES[r]['name']} x{q}" for r, q in JOB_CRAFT_COST.items())
        eff_lines = "\n".join(f"• <b>{r}</b>: ЗП <b>x{RARITY_EFFECTS[r]['work_mult']}</b>" for r in RARITIES_ORDER)
        return (
            "🔨 <b>Крафт и редкости</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            f"• Рецепт: <b>{cost_str}</b>.\n"
            f"• Шанс «Ничего не выпало»: <b>{CRAFT_NOTHING_CHANCE_PCT:g}%</b> (<b>{CRAFT_PASS_NOTHING_CHANCE_PCT:g}%</b> с пропуском).\n"
            f"• Шанс мифического дропа: <b>{MYTHIC_DROP_CHANCE_PCT:g}%</b>.\n\n"
            f"<b>Множители по редкостям:</b>\n{eff_lines}"
        )
    if sec == "biz":
        return (
            "🏢 <b>Бизнесы, прокачка и казна</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            "• Обычные бизнесы в магазине: Ларек у дома, Кофейня, Автосервис.\n"
            "• Лимитированные бизнесы (по 1 шт. на сервер) продаются на аукционе и накапливают казну.\n"
            "• Улучшение до <b>5 уровня</b>: шансы 80% / 60% / 40% / 20%, каждый уровень выше 1-го даёт <b>+15%</b> к выхлопу/казне и <b>+10</b> рейтинга."
        )
    return (
        "🏦 <b>Банк, казино, маркет и аукцион</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"• Курс: <b>1 $ = {RUB_PER_USD:,.0f} ₽</b>.\n"
        "• Банк: <b>+10%</b> каждые 12ч (<b>+15%</b> с пропуском); комиссии 2% / 3% (1% / 1.5% с пропуском).\n"
        "• Казино: Блэкджек (5% с победы, 0% ничья, 100% проигрыш в казну) и Кости до 5 игроков (10% в казну).\n"
        "• Маркет: комиссия 5% (1% с пропуском) в казну Маркета; аренда — только крафт-предметы.\n"
        "• Аукцион: старт через 24ч, торги 30 мин, перебив 2 мин."
    )


@dp.message(F.text == "ℹ️ Информация")
async def menu_info(message: Message, state: FSMContext) -> None:
    await state.clear()
    await send_fast(
        message,
        "ℹ️ <b>Справочник по игре</b>\n━━━━━━━━━━━━━━━━━━━━\nВыберите раздел:",
        _info_sections_kb(),
    )


@dp.callback_query(F.data.startswith("info:"))
async def cb_info_section(cb: CallbackQuery) -> None:
    await _ack_cb_instant(cb)
    sec = cb.data.split(":", 1)[1]
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⬅️ К разделам информации", callback_data="info:root")],
        [InlineKeyboardButton(text="🏠 В главное меню", callback_data="jobs:close")],
    ])
    if sec == "root":
        await send_fast(cb, "ℹ️ <b>Справочник по игре</b>\n━━━━━━━━━━━━━━━━━━━━\nВыберите раздел:", _info_sections_kb(), already_acked=True)
        return
    await send_fast(cb, _info_section_text(sec), kb, already_acked=True)


# ================= АДМИНКА =================

def _admin_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="➕ Выдать себе", callback_data="adm:give_self")],
        [InlineKeyboardButton(text="👤 Выдать игроку по ID", callback_data="adm:give_other")],
        [InlineKeyboardButton(text="🏠 В главное меню", callback_data="jobs:close")],
    ])


@dp.message(F.text == "🛠 Админка")
async def menu_admin(message: Message, state: FSMContext) -> None:
    await state.clear()
    if not is_admin(message.from_user.id):
        await message.answer("⛔ Доступ запрещён.")
        return
    await send_fast(
        message,
        "🛠 <b>Админ-панель</b>\n"
        "Формат выдачи: <code>тип значение</code>\n"
        "Типы: <code>rub</code>, <code>usd</code>, <code>xp</code>, <code>res_iron</code>, <code>res_copper</code>, <code>res_grain</code>, <code>pass_days</code>\n"
        "Для выдачи игроку по ID: <code>user_id тип значение</code>",
        _admin_kb(),
    )


@dp.callback_query(F.data == "adm:give_self")
async def cb_adm_give_self(cb: CallbackQuery, state: FSMContext) -> None:
    await _ack_cb_instant(cb)
    if not is_admin(cb.from_user.id):
        return
    await state.set_state(GameStates.admin_give_self)
    await send_fast(cb, "Введите <code>тип значение</code> (например: <code>rub 500000</code> или <code>res_iron 20</code>):", InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="jobs:close")]]), already_acked=True)


@dp.message(GameStates.admin_give_self)
async def msg_adm_give_self(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id):
        return
    parts = (message.text or "").strip().split()
    if len(parts) != 2:
        await message.answer("Формат: <code>тип значение</code>", parse_mode="HTML")
        return
    kind, val_s = parts[0].lower(), parts[1].replace(",", ".")
    try:
        val = float(val_s)
    except Exception:
        await message.answer("Некорректное значение.")
        return
    uid = message.from_user.id
    user = await db.get_user(uid)
    if kind == "rub":
        await db.save_user_fields(uid, {"rub": round(float(user["rub"]) + val, 2)})
    elif kind == "usd":
        await db.save_user_fields(uid, {"usd": round(float(user["usd"]) + val, 2)})
    elif kind == "xp":
        await db.save_user_fields(uid, {"xp": max(0, int(user["xp"]) + int(val))})
    elif kind == "pass_days":
        new_u = max(float(user["pass_until"]), time.time()) + val * 86400
        await db.save_user_fields(uid, {"pass_until": new_u})
    elif kind in RESOURCES:
        inv = dict(user["inventory"] or {})
        inv[kind] = int(inv.get(kind, 0)) + int(val)
        await db.save_user_fields(uid, {"inventory": inv})
    else:
        await message.answer("Неизвестный тип.")
        return
    await state.clear()
    await message.answer("✅ Выдано!", parse_mode="HTML")


@dp.callback_query(F.data == "adm:give_other")
async def cb_adm_give_other(cb: CallbackQuery, state: FSMContext) -> None:
    await _ack_cb_instant(cb)
    if not is_admin(cb.from_user.id):
        return
    await state.set_state(GameStates.admin_give_other)
    await send_fast(cb, "Введите <code>user_id тип значение</code>:", InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="jobs:close")]]), already_acked=True)


@dp.message(GameStates.admin_give_other)
async def msg_adm_give_other(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id):
        return
    parts = (message.text or "").strip().split()
    if len(parts) != 3:
        await message.answer("Формат: <code>user_id тип значение</code>", parse_mode="HTML")
        return
    try:
        uid = int(parts[0])
        kind = parts[1].lower()
        val = float(parts[2].replace(",", "."))
    except Exception:
        await message.answer("Некорректные данные.")
        return
    user = await db.get_user(uid)
    if not user:
        await message.answer("Игрок не найден.")
        return
    if kind == "rub":
        await db.save_user_fields(uid, {"rub": round(float(user["rub"]) + val, 2)})
    elif kind == "usd":
        await db.save_user_fields(uid, {"usd": round(float(user["usd"]) + val, 2)})
    elif kind == "xp":
        await db.save_user_fields(uid, {"xp": max(0, int(user["xp"]) + int(val))})
    elif kind in RESOURCES:
        inv = dict(user["inventory"] or {})
        inv[kind] = int(inv.get(kind, 0)) + int(val)
        await db.save_user_fields(uid, {"inventory": inv})
    else:
        await message.answer("Неизвестный тип.")
        return
    await state.clear()
    await message.answer(f"✅ Выдано игроку <code>{uid}</code>!", parse_mode="HTML")


# ================= ФОНОВЫЕ ЗАДАЧИ И ЗАПУСК =================

async def background_worker(bot: Bot) -> None:
    while True:
        try:
            await db.process_expired_rentals()
            await db.process_daily_bank_treasury()
            notes = await db.tick_auctions()
            if notes:
                await _push_auction_notifications(bot, notes)

            all_users = await db.get_all_users()
            now = time.time()
            for u in all_users:
                uid = int(u["user_id"])
                active_jid = str(u.get("active_job_id") or "")
                active_ends = float(u.get("active_job_ends_at") or 0.0)
                if active_jid and 0 < active_ends <= now:
                    await _settle_job_once(bot, uid, active_jid)
        except Exception:
            pass
        await asyncio.sleep(3)


async def _health_handler(request: web.Request) -> web.Response:
    return web.Response(text="OK")


async def _start_web_server() -> web.AppRunner:
    port = int(os.getenv("PORT", "10000"))
    app = web.Application()
    app.router.add_get("/", _health_handler)
    app.router.add_get("/health", _health_handler)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()
    return runner


async def main() -> None:
    if not BOT_TOKEN:
        raise RuntimeError("Не задана переменная окружения BOT_TOKEN!")
    await db.init()
    bot = Bot(token=BOT_TOKEN)
    runner = await _start_web_server()
    worker_task = asyncio.create_task(background_worker(bot))
    try:
        await dp.start_polling(bot)
    finally:
        worker_task.cancel()
        await runner.cleanup()
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
