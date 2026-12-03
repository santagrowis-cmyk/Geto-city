import asyncio
import json
import logging
import os
import random
import time
from typing import Any, Dict, List, Optional, Tuple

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
    ADV_STAMINA_INTERVAL_SEC,
    ADV_STAMINA_STEP,
    AUCTION_MIN_OUTBID_MULT,
    BANK_DEPOSIT_FEE,
    BANK_INTEREST_RATE,
    BANK_PERIOD_SEC,
    BANK_WITHDRAW_FEE,
    BASIC_ENERGY_INTERVAL_SEC,
    BASIC_ENERGY_STEP,
    BJ_LOSS_TREASURY_RATE,
    BJ_WIN_TREASURY_RATE,
    BUSINESSES,
    CARS,
    CRAFT_GRID_PATTERN,
    CRAFT_NOTHING_CHANCE_PCT,
    CRAFT_PASS_NOTHING_CHANCE_PCT,
    CRAFTABLE_JOBS,
    DICE_TREASURY_RATE,
    FOOD_ITEMS,
    HOUSES,
    JOB_CRAFT_NAMES,
    JOB_CRAFT_RECIPES,
    JOB_CRAFT_SELL_RUB,
    JOB_EMOJI,
    JOBS,
    LEVEL_XP_THRESHOLDS,
    MAIN_MENU_LAYOUT,
    MARKET_FEE_RATE,
    MARKET_MAX_LOTS,
    MAX_BIZ_UPGRADE_LEVEL,
    MAX_HOUSES_TOTAL,
    MAX_LEVEL,
    MONTH_PASS_DURATION_SEC,
    MYTHIC_DROP_CHANCE_PCT,
    RARITIES_ORDER,
    RARITY_EFFECTS,
    RARITY_NON_MYTHIC_BASE_WEIGHTS,
    RARITY_NON_MYTHIC_PASS_WEIGHTS,
    RENTAL_MAX_HOURS,
    RENTAL_MIN_HOURS,
    RESOURCES,
    SHOP_CRAFT_ITEMS,
    STOREFRONT_BIZ_IDS,
    Database,
    get_all_items_catalog,
    make_job_craft_id,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("blackrp_bot")

BOT_TOKEN = (os.getenv("BOT_TOKEN") or "").strip()
PASS_PRICE_USD_FIXED = 1000.0
DAY_SEC = 86400.0
DAILY_BONUS_COOLDOWN_SEC = 24 * 3600.0
DAILY_BONUS_STREAK_WINDOW_SEC = 48 * 3600.0
TRANSFER_FEE_RATE = 0.03
SMELT_REQUIRED_QTY = 3
SMELT_SUCCESS_CHANCES: Dict[str, float] = {
    "Обычный": 70.0,
    "Редкий": 50.0,
    "Эпический": 30.0,
    "Легендарный": 12.0,
}

LIMITED_BIZ_HOLD_SEC = 7 * DAY_SEC
LIMITED_BIZ_AUCTION_SEC = 2 * DAY_SEC
LIMITED_BIZ_REFUND_RATE = 0.50
USER_CACHE_TTL_SEC = 4.0

LIMITED_BIZ_MIN_PRICES: Dict[str, float] = {
    "biz_lim_builder": 6_000_000.0,
    "biz_lim_mechanic": 7_000_000.0,
    "biz_lim_trucker": 8_500_000.0,
    "biz_lim_collector": 10_500_000.0,
    "biz_lim_dealer": 13_000_000.0,
    "biz_lim_hacker": 15_500_000.0,
    "biz_market": 17_000_000.0,
    "biz_bank": 18_500_000.0,
    "biz_casino": 20_000_000.0,
}

LIMITED_BIZ_IDS: List[str] = list(LIMITED_BIZ_MIN_PRICES.keys())

CASES_CONFIG: Dict[str, Dict[str, Any]] = {
    "case_car_common": {
        "id": "case_car_common",
        "kind": "car",
        "name": "Обычный автокейс",
        "emoji": "🚘",
        "currency": "RUB",
        "price": 120_000.0,
        "chances": [("low", 60.0), ("mid", 35.0), ("prem", 5.0)],
    },
    "case_car_lux": {
        "id": "case_car_lux",
        "kind": "car",
        "name": "Люксовый автокейс",
        "emoji": "🏎",
        "currency": "USD",
        "price": 220.0,
        "chances": [("mid", 85.0), ("prem", 15.0)],
    },
    "case_house_common": {
        "id": "case_house_common",
        "kind": "house",
        "name": "Обычный домокейс",
        "emoji": "🏘",
        "currency": "RUB",
        "price": 140_000.0,
        "chances": [("low", 60.0), ("mid", 35.0), ("prem", 5.0)],
    },
    "case_house_lux": {
        "id": "case_house_lux",
        "kind": "house",
        "name": "Люксовый домокейс",
        "emoji": "🏰",
        "currency": "USD",
        "price": 240.0,
        "chances": [("mid", 85.0), ("prem", 15.0)],
    },
}

STARS_USD_PACKAGES: List[Tuple[int, int]] = [
    (15, 15),
    (50, 45),
    (120, 100),
    (250, 195),
    (500, 360),
    (1000, 680),
]

BIZ_UPGRADE_RULES: Dict[int, Tuple[float, float]] = {
    1: (80.0, 0.5),
    2: (60.0, 1.0),
    3: (40.0, 1.8),
    4: (20.0, 3.0),
}

BIZ_INCOME_STATE: Dict[int, Dict[str, Dict[str, Any]]] = {}
LIMITED_BIZ_OWNERS: Dict[str, Dict[str, Any]] = {}
DICE_ROOMS_MEM: Dict[int, Dict[str, Any]] = {}
DICE_NEXT_ID = 100
AUCTION_MEM: Dict[int, Dict[str, Any]] = {}
DAILY_BONUS_STATE: Dict[int, Dict[str, Any]] = {}
USER_CACHE: Dict[int, Tuple[float, Dict[str, Any]]] = {}
ALL_USERS_CACHE: Tuple[float, List[Dict[str, Any]]] = (0.0, [])

db = Database()
dp = Dispatcher()


class GameStates(StatesGroup):
    edit_name = State()
    bank_deposit = State()
    bank_withdraw = State()
    transfer_target = State()
    transfer_amount = State()
    bj_custom_bet = State()
    dice_create_input = State()
    market_custom_qty = State()
    market_custom_price = State()
    rental_custom_price = State()
    rental_custom_hours = State()
    auction_custom_min = State()
    auction_custom_bid = State()


ACTIVE_BJ: Dict[int, Dict[str, Any]] = {}
BJ_LOCKS: Dict[int, asyncio.Lock] = {}
JOB_LOCKS: Dict[int, asyncio.Lock] = {}
STARS_LOCKS: Dict[int, asyncio.Lock] = {}
ACTION_LOCKS: Dict[int, asyncio.Lock] = {}
PROCESSED_STARS_CHARGES: set[str] = set()

NAV_STACK: Dict[Tuple[int, int], List[Tuple[str, Optional[InlineKeyboardMarkup]]]] = {}
PENDING_CONFIRMS: Dict[str, Tuple[int, str, Dict[str, Any]]] = {}
LAST_CRAFT_DROP: Dict[Tuple[int, int], Tuple[str, float, str]] = {}


def _cleanup_ephemeral_stores() -> None:
    if len(PENDING_CONFIRMS) > 1000:
        for k in list(PENDING_CONFIRMS.keys())[:-400]:
            PENDING_CONFIRMS.pop(k, None)
    if len(LAST_CRAFT_DROP) > 1000:
        for k in list(LAST_CRAFT_DROP.keys())[:-400]:
            LAST_CRAFT_DROP.pop(k, None)
    if len(NAV_STACK) > 1500:
        for k in list(NAV_STACK.keys())[:-600]:
            NAV_STACK.pop(k, None)


def _cache_user(user: Dict[str, Any]) -> None:
    uid = int(user["user_id"])
    USER_CACHE[uid] = (time.monotonic(), dict(user))


def _invalidate_user_cache(user_id: int) -> None:
    USER_CACHE.pop(int(user_id), None)


async def _get_cached_all_users(force: bool = False) -> List[Dict[str, Any]]:
    global ALL_USERS_CACHE
    now_m = time.monotonic()
    ts, cached = ALL_USERS_CACHE
    if not force and cached and (now_m - ts) < 6.0:
        return cached
    users = await db.get_all_users()
    ALL_USERS_CACHE = (now_m, users)
    return users


async def ack_now(cb: CallbackQuery, text: Optional[str] = None, alert: bool = False) -> None:
    try:
        if text:
            await cb.answer(text, show_alert=alert, cache_time=0)
        else:
            await cb.answer(cache_time=0)
    except Exception:
        pass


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


def _get_action_lock(user_id: int) -> asyncio.Lock:
    lock = ACTION_LOCKS.get(user_id)
    if lock is None:
        lock = asyncio.Lock()
        ACTION_LOCKS[user_id] = lock
    return lock


def main_reply_kb() -> ReplyKeyboardMarkup:
    keyboard: List[List[KeyboardButton]] = [
        [KeyboardButton(text=label) for label in row] for row in MAIN_MENU_LAYOUT
    ]
    return ReplyKeyboardMarkup(
        keyboard=keyboard,
        resize_keyboard=True,
        input_field_placeholder="Выберите раздел...",
    )


def _apply_grid_pattern(buttons: List[InlineKeyboardButton], pattern: List[int]) -> List[List[InlineKeyboardButton]]:
    rows: List[List[InlineKeyboardButton]] = []
    idx = 0
    for width in pattern:
        if idx >= len(buttons):
            break
        rows.append(buttons[idx : idx + width])
        idx += width
    while idx < len(buttons):
        rows.append(buttons[idx : idx + 2])
        idx += 2
    return rows


async def render_view(
    target: Message | CallbackQuery,
    text: str,
    reply_markup: Optional[InlineKeyboardMarkup] = None,
    push_history: bool = False,
    reset_history: bool = False,
) -> Optional[Message]:
    _cleanup_ephemeral_stores()
    if isinstance(target, CallbackQuery):
        msg = target.message
        uid = target.from_user.id if target.from_user else 0
        if msg is None:
            return None
        key = (uid, msg.message_id)
        prev_html = msg.html_text or msg.text
        prev_markup = msg.reply_markup
        if reset_history:
            NAV_STACK[key] = []
        elif push_history and prev_html:
            stack = NAV_STACK.setdefault(key, [])
            stack.append((prev_html, prev_markup))
            if len(stack) > 15:
                stack.pop(0)
        try:
            edited = await msg.edit_text(
                text=text,
                reply_markup=reply_markup,
                parse_mode="HTML",
            )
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

    sent = await target.answer(text=text, reply_markup=reply_markup, parse_mode="HTML")
    if target.from_user and sent:
        NAV_STACK[(target.from_user.id, sent.message_id)] = []
    return sent


@dp.callback_query(F.data == "nav:back")
async def cb_nav_back(cb: CallbackQuery, state: FSMContext) -> None:
    await ack_now(cb)
    await state.clear()
    if cb.message is None or cb.from_user is None:
        return
    key = (cb.from_user.id, cb.message.message_id)
    stack = NAV_STACK.get(key) or []
    if not stack:
        return
    prev_text, prev_kb = stack.pop()
    try:
        await cb.message.edit_text(text=prev_text, reply_markup=prev_kb, parse_mode="HTML")
    except TelegramBadRequest as e:
        if "message is not modified" not in str(e).lower():
            try:
                await cb.message.answer(text=prev_text, reply_markup=prev_kb, parse_mode="HTML")
            except Exception:
                pass
    except Exception:
        pass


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


def format_hours_only(seconds: float) -> str:
    hours = max(0, int(max(0.0, seconds) // 3600))
    return f"{hours} ч."


def _calc_full_recovery_sec(
    cur: int,
    max_val: int,
    ts: float,
    interval_sec: int,
    step: int,
    now: float,
) -> float:
    if cur >= max_val or step <= 0 or interval_sec <= 0:
        return 0.0
    missing = max_val - cur
    ticks_needed = (missing + step - 1) // step
    elapsed_in_tick = max(0.0, (now - ts) % interval_sec)
    rem_in_current_tick = (interval_sec - elapsed_in_tick) if elapsed_in_tick > 0 else float(interval_sec)
    return rem_in_current_tick + max(0, ticks_needed - 1) * interval_sec


def compute_synced_bars(user: Dict[str, Any], now: Optional[float] = None) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    ts_now = now if now is not None else time.time()
    patched = dict(user)
    db_updates: Dict[str, Any] = {}

    cur_e = int(patched.get("energy", 100))
    max_e = int(patched.get("max_energy", 100))
    ts_e = float(patched.get("energy_ts") or ts_now)
    if cur_e < max_e:
        ticks_e = int(max(0.0, ts_now - ts_e) // BASIC_ENERGY_INTERVAL_SEC)
        if ticks_e > 0:
            cur_e = min(max_e, cur_e + ticks_e * BASIC_ENERGY_STEP)
            ts_e = ts_e + ticks_e * BASIC_ENERGY_INTERVAL_SEC
            patched["energy"] = cur_e
            patched["energy_ts"] = ts_e
            db_updates["energy"] = cur_e
            db_updates["energy_ts"] = ts_e
    else:
        patched["energy_ts"] = ts_now

    cur_s = int(patched.get("stamina", 100))
    max_s = int(patched.get("max_stamina", 100))
    ts_s = float(patched.get("stamina_ts") or ts_now)
    if cur_s < max_s:
        ticks_s = int(max(0.0, ts_now - ts_s) // ADV_STAMINA_INTERVAL_SEC)
        if ticks_s > 0:
            cur_s = min(max_s, cur_s + ticks_s * ADV_STAMINA_STEP)
            ts_s = ts_s + ticks_s * ADV_STAMINA_INTERVAL_SEC
            patched["stamina"] = cur_s
            patched["stamina_ts"] = ts_s
            db_updates["stamina"] = cur_s
            db_updates["stamina_ts"] = ts_s
    else:
        patched["stamina_ts"] = ts_now

    return patched, db_updates


async def sync_user_bars(user: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    if not user:
        return user
    patched, db_updates = compute_synced_bars(user)
    if db_updates:
        asyncio.create_task(db.save_user_fields(int(user["user_id"]), db_updates))
    return patched


def _calc_biz_daily_income(bid: str, level: int, count: int) -> float:
    b = BUSINESSES.get(bid)
    if not b or count <= 0:
        return 0.0
    base_daily = float(b["price_rub"]) / 3.0
    lvl_mult = 1.0 + max(0, level - 1) * 0.45
    return round(base_daily * lvl_mult * count, 2)


def _sync_biz_accrual(user_id: int, bid: str, level: int, count: int, now: Optional[float] = None) -> Dict[str, Any]:
    ts = now if now is not None else time.time()
    user_map = BIZ_INCOME_STATE.setdefault(user_id, {})
    entry = user_map.get(bid)
    daily = _calc_biz_daily_income(bid, level, count)
    if entry is None:
        entry = {"accrued": 0.0, "last_ts": ts}
        user_map[bid] = entry
        return entry
    elapsed = max(0.0, ts - float(entry.get("last_ts") or ts))
    if elapsed > 0 and daily > 0:
        entry["accrued"] = round(float(entry.get("accrued") or 0.0) + (daily * elapsed / DAY_SEC), 2)
    entry["last_ts"] = ts
    return entry


def _current_capital_rub(u: Dict[str, Any]) -> float:
    return round(float(u.get("rub") or 0.0) + float(u.get("bank_rub") or 0.0), 2)


def _default_user_dict(user_id: int, full_name: str = "Игрок") -> Dict[str, Any]:
    return {
        "user_id": user_id,
        "full_name": full_name or "Игрок",
        "level": 1,
        "xp": 0,
        "hp": 100,
        "max_hp": 100,
        "energy": 100,
        "max_energy": 100,
        "stamina": 100,
        "max_stamina": 100,
        "rub": 15000.0,
        "usd": 50.0,
        "bank_rub": 0.0,
        "earned_rub": 0.0,
        "cups": 0,
        "inventory": {},
        "cars": [],
        "houses": {},
        "businesses": {},
        "biz_levels": {},
        "status": "Новичок",
    }


async def _fast_get_user(user_id: int, username: str = "", full_name: str = "Игрок", force_db: bool = False) -> Dict[str, Any]:
    now_m = time.monotonic()
    if not force_db:
        cached = USER_CACHE.get(user_id)
        if cached and (now_m - cached[0]) < USER_CACHE_TTL_SEC:
            synced_c, _ = compute_synced_bars(cached[1])
            return synced_c

    user = await db.get_user(user_id)
    if not user:
        asyncio.create_task(db.ensure_user(user_id, username, full_name))
        fallback = _default_user_dict(user_id, full_name)
        _cache_user(fallback)
        return fallback

    synced = await sync_user_bars(user)
    res = synced or user
    _cache_user(res)
    return res


async def _save_user(user_id: int, fields: Dict[str, Any]) -> None:
    _invalidate_user_cache(user_id)
    cached = USER_CACHE.get(user_id)
    if cached:
        merged = dict(cached[1])
        merged.update(fields)
        _cache_user(merged)
    await db.save_user_fields(user_id, fields)


# ================= ПРОФИЛЬ И ЕЖЕДНЕВНЫЙ БОНУС =================

async def _get_capital_rank(user_id: int, user: Dict[str, Any]) -> Tuple[int, float]:
    cap = _current_capital_rub(user)
    try:
        users = await _get_cached_all_users()
        sorted_u = sorted(users, key=_current_capital_rub, reverse=True)
        for idx, u in enumerate(sorted_u, start=1):
            if int(u["user_id"]) == user_id:
                return idx, _current_capital_rub(u)
    except Exception:
        pass
    return 1, cap


def _bonus_state(user_id: int) -> Dict[str, Any]:
    st = DAILY_BONUS_STATE.get(user_id)
    if not st:
        st = {"last_claim_ts": 0.0, "streak": 0}
        DAILY_BONUS_STATE[user_id] = st
    return st


def _calc_bonus_reward(streak: int, has_pass: bool) -> Tuple[float, float]:
    mult = 1.0 + min(streak, 14) * 0.15
    if has_pass:
        mult *= 1.25
    rub_amt = round(3_500.0 * mult, 2)
    usd_amt = round(10.0 * (1.0 + min(streak, 10) * 0.10), 2)
    return rub_amt, usd_amt


def build_profile_view(user: Dict[str, Any], cap_pos: int, cap_val: float) -> Tuple[str, InlineKeyboardMarkup]:
    now = time.time()
    lvl = int(user["level"])
    xp = int(user["xp"])
    next_xp = LEVEL_XP_THRESHOLDS.get(min(MAX_LEVEL, lvl + 1), LEVEL_XP_THRESHOLDS[MAX_LEVEL])
    xp_str = f"{xp:,} / {next_xp:,} XP" if lvl < MAX_LEVEL else f"{xp:,} XP (МАКС)"

    e_cur = int(user["energy"])
    e_max = int(user["max_energy"])
    e_ts = float(user.get("energy_ts") or now)
    e_rem = _calc_full_recovery_sec(e_cur, e_max, e_ts, BASIC_ENERGY_INTERVAL_SEC, BASIC_ENERGY_STEP, now)
    e_full_txt = "фулл" if e_rem <= 0 else f"фулл через {format_duration(e_rem)}"

    s_cur = int(user["stamina"])
    s_max = int(user["max_stamina"])
    s_ts = float(user.get("stamina_ts") or now)
    s_rem = _calc_full_recovery_sec(s_cur, s_max, s_ts, ADV_STAMINA_INTERVAL_SEC, ADV_STAMINA_STEP, now)
    s_full_txt = "фулл" if s_rem <= 0 else f"фулл через {format_duration(s_rem)}"

    catalog = get_all_items_catalog()
    inv_items = [
        f"• {catalog[iid]['name']} — <b>x{cnt}</b>"
        for iid, cnt in (user.get("inventory") or {}).items()
        if int(cnt) > 0 and iid in catalog
    ]
    inv_block = "\n".join(inv_items[:12]) if inv_items else "Пусто"

    bst = _bonus_state(int(user["user_id"]))
    last_c = float(bst.get("last_claim_ts") or 0.0)
    if last_c <= 0 or (now - last_c) >= DAILY_BONUS_COOLDOWN_SEC:
        bonus_txt = "доступен сейчас"
    else:
        bonus_txt = f"через {format_duration(DAILY_BONUS_COOLDOWN_SEC - (now - last_c))}"

    text = (
        f"👤 <b>{user['full_name']}</b> · ID: <code>{user['user_id']}</code>\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"🎖 Уровень: <b>{lvl}</b> ({xp_str}) · ❤️ HP: <b>{user['hp']}/{user['max_hp']}</b>\n"
        f"Энергия: <b>{e_cur}/{e_max}</b> ({e_full_txt})\n"
        f"(для основных работ)\n"
        f"Выносливость: <b>{s_cur}/{s_max}</b> ({s_full_txt})\n"
        f"(для продвинутых работ)\n"
        f"💵 Рубли: <b>{float(user['rub']):,.2f} ₽</b> · 💲 Доллары: <b>{float(user['usd']):,.2f} $</b> · 🏦 В банке: <b>{float(user['bank_rub']):,.2f} ₽</b>\n"
        f"🎁 Ежедневный бонус: <b>{bonus_txt}</b> (стрик: <b>{int(bst.get('streak') or 0)} дн.</b>)\n\n"
        f"🎒 <b>Инвентарь:</b>\n{inv_block}\n\n"
        f"💵 Рейтинг по деньгам: <b>#{cap_pos}</b> (<b>{cap_val:,.0f} ₽</b>)\n"
        f"🔖 Статус игрока: <b>{user['status']}</b>\n\n"
        f"Действия: «Бонус», «Имя», «Гайды», «Рейтинги» или «Обновить»."
    )
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="🎁 Бонус", callback_data="prof:bonus"),
                InlineKeyboardButton(text="✏️ Имя", callback_data="prof:edit_name"),
            ],
            [
                InlineKeyboardButton(text="📖 Гайды", callback_data="prof:guides"),
                InlineKeyboardButton(text="🏅 Рейтинги", callback_data="prof:other_ratings"),
            ],
            [InlineKeyboardButton(text="🔄 Обновить", callback_data="prof:refresh")],
        ]
    )
    return text, kb


async def _load_profile_payload(user_id: int, username: str, full_name: str, force_db: bool = False) -> Tuple[str, InlineKeyboardMarkup]:
    user = await _fast_get_user(user_id, username, full_name, force_db=force_db)
    pos, val = await _get_capital_rank(user_id, user)
    return build_profile_view(user, pos, val)


@dp.callback_query(F.data == "prof:bonus")
async def cb_prof_bonus(cb: CallbackQuery) -> None:
    await ack_now(cb)
    if not cb.from_user:
        return
    uid = cb.from_user.id
    async with _get_action_lock(uid):
        user = await _fast_get_user(uid, cb.from_user.username or "", cb.from_user.full_name or "Игрок", force_db=True)
        now = time.time()
        bst = _bonus_state(uid)
        last_c = float(bst.get("last_claim_ts") or 0.0)
        rem = DAILY_BONUS_COOLDOWN_SEC - (now - last_c)
        back_kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="nav:back")]])
        if last_c > 0 and rem > 0:
            await render_view(
                cb,
                f"⏳ Ежедневный бонус ещё не готов.\nСледующая награда через: <b>{format_duration(rem)}</b>.",
                back_kb,
                push_history=True,
            )
            return

        if last_c > 0 and (now - last_c) <= DAILY_BONUS_STREAK_WINDOW_SEC:
            new_streak = int(bst.get("streak") or 0) + 1
        else:
            new_streak = 1

        rub_amt, usd_amt = _calc_bonus_reward(new_streak, bool(user.get("has_pass")))
        bst["last_claim_ts"] = now
        bst["streak"] = new_streak

        await _save_user(
            uid,
            {
                "rub": round(float(user["rub"]) + rub_amt, 2),
                "usd": round(float(user["usd"]) + usd_amt, 2),
                "earned_rub": round(float(user["earned_rub"]) + rub_amt, 2),
            },
        )
        await render_view(
            cb,
            f"🎁 <b>Ежедневный бонус получен!</b> (стрик: <b>{new_streak} дн.</b>)\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"💵 Рубли: <b>+{rub_amt:,.2f} ₽</b>\n"
            f"💲 Доллары: <b>+{usd_amt:,.2f} $</b>",
            back_kb,
            push_history=True,
        )


@dp.message(Command("start"))
async def cmd_start(message: Message, state: FSMContext) -> None:
    await state.clear()
    u = message.from_user
    if not u:
        return
    text, _ = await _load_profile_payload(u.id, u.username or "", u.full_name or "Игрок")
    await message.answer(text, reply_markup=main_reply_kb(), parse_mode="HTML")


@dp.message(F.text == "👤 Профиль")
async def menu_profile(message: Message, state: FSMContext) -> None:
    await state.clear()
    u = message.from_user
    if not u:
        return
    text, kb = await _load_profile_payload(u.id, u.username or "", u.full_name or "Игрок")
    await render_view(message, text, kb, reset_history=True)


@dp.callback_query(F.data == "prof:refresh")
async def cb_prof_refresh(cb: CallbackQuery) -> None:
    await ack_now(cb)
    u = cb.from_user
    if not u:
        return
    text, kb = await _load_profile_payload(u.id, u.username or "", u.full_name or "Игрок", force_db=True)
    await render_view(cb, text, kb, push_history=False)


@dp.callback_query(F.data == "prof:edit_name")
async def cb_prof_edit_name(cb: CallbackQuery, state: FSMContext) -> None:
    await ack_now(cb)
    await state.set_state(GameStates.edit_name)
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="nav:back")]])
    await render_view(cb, "✏️ Введите новое имя (до 40 символов):", kb, push_history=True)


@dp.message(GameStates.edit_name)
async def msg_prof_edit_name(message: Message, state: FSMContext) -> None:
    if not message.from_user:
        return
    new_name = (message.text or "").strip()[:40]
    if not new_name:
        await message.answer("Введите непустое имя.")
        return
    await _fast_get_user(message.from_user.id, message.from_user.username or "", new_name)
    await _save_user(message.from_user.id, {"full_name": new_name})
    await state.clear()
    text, kb = await _load_profile_payload(message.from_user.id, message.from_user.username or "", new_name, force_db=True)
    await message.answer(f"✅ Имя изменено на <b>{new_name}</b>.", parse_mode="HTML")
    await render_view(message, text, kb, reset_history=True)


@dp.callback_query(F.data == "prof:other_ratings")
async def cb_prof_other_ratings(cb: CallbackQuery) -> None:
    await ack_now(cb)
    if not cb.from_user:
        return
    text, kb = await _build_ratings_view(cb.from_user.id, mode="cups", is_root=False)
    await render_view(cb, text, kb, push_history=True)


@dp.callback_query(F.data == "prof:guides")
async def cb_prof_guides(cb: CallbackQuery) -> None:
    await ack_now(cb)
    await render_view(cb, _build_guides_root_text(), _guides_root_kb(is_root=False), push_history=True)


# ================= РАБОТЫ =================

def _jobs_root_view(user: Dict[str, Any]) -> Tuple[str, InlineKeyboardMarkup]:
    lvl = int(user["level"])
    e_cur, e_max = int(user["energy"]), int(user["max_energy"])
    s_cur, s_max = int(user["stamina"]), int(user["max_stamina"])

    basic_lines = []
    for j in JOBS.values():
        if j.get("tier") != "basic":
            continue
        req = int(j["req_level"])
        need_e = int(j["energy"])
        if lvl < req:
            mark = "❌"
            warn = f" (нужен {req} ур.)"
        elif e_cur < need_e:
            mark = "⚠️"
            warn = " [не хватает энергии]"
        else:
            mark = "✅"
            warn = ""
        basic_lines.append(f"  {mark} {j['emoji']} <b>{j['name']}</b> (ур. {req}){warn}")

    adv_lines = []
    for j in JOBS.values():
        if j.get("tier") != "advanced":
            continue
        req = int(j["req_level"])
        need_s = int(j["energy"])
        if lvl < req:
            mark = "❌"
            warn = f" (нужен {req} ур.)"
        elif s_cur < need_s:
            mark = "⚠️"
            warn = " [не хватает выносливости]"
        else:
            mark = "✅"
            warn = ""
        adv_lines.append(f"  {mark} {j['emoji']} <b>{j['name']}</b> (ур. {req}){warn}")

    e_alert = "\n⚠️ <b>Энергия закончилась!</b> Восстановление по +1 каждые 2 мин." if e_cur <= 0 else ""
    s_alert = "\n⚠️ <b>Выносливость закончилась!</b> Восстановление по +1 каждые 3 мин." if s_cur <= 0 else ""

    text = (
        f"💼 <b>Работы</b> · Уровень: <b>{lvl}</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"🔹 <b>Основные работы</b> · Энергия: <b>{e_cur}/{e_max}</b>{e_alert}\n"
        + "\n".join(basic_lines)
        + f"\n\n🔸 <b>Продвинутые работы</b> · Выносливость: <b>{s_cur}/{s_max}</b>{s_alert}\n"
        + "\n".join(adv_lines)
        + "\n\nВыберите раздел работ ниже:"
    )
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="🔹 Основные", callback_data="jobs:tier:basic"),
                InlineKeyboardButton(text="🔸 Продвинутые", callback_data="jobs:tier:advanced"),
            ],
        ]
    )
    return text, kb


def _jobs_tier_view(tier: str, user: Dict[str, Any]) -> Tuple[str, InlineKeyboardMarkup]:
    lvl = int(user["level"])
    e_cur = int(user["energy"])
    s_cur = int(user["stamina"])
    title = "🔹 <b>Основные работы</b>" if tier == "basic" else "🔸 <b>Продвинутые работы</b>"
    rows: List[List[InlineKeyboardButton]] = []
    for jid, j in JOBS.items():
        if j.get("tier") == tier:
            req = int(j["req_level"])
            need_res = int(j["energy"])
            if lvl < req:
                mark = "❌"
            elif tier == "basic" and e_cur < need_res:
                mark = "⚠️"
            elif tier == "advanced" and s_cur < need_res:
                mark = "⚠️"
            else:
                mark = "✅"
            rows.append([
                InlineKeyboardButton(
                    text=f"{mark} {j['emoji']} {j['name']} · {req} ур.",
                    callback_data=f"jobs:open:{jid}",
                )
            ])
    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="nav:back")])
    res_status = f"Энергия: <b>{e_cur}/{user['max_energy']}</b>" if tier == "basic" else f"Выносливость: <b>{s_cur}/{user['max_stamina']}</b>"
    return (
        f"{title}\nВаш уровень: <b>{lvl}</b> · {res_status}\n"
        f"Выберите вакансию ниже:",
        InlineKeyboardMarkup(inline_keyboard=rows),
    )


def _job_detail_view(job: Dict[str, Any], user: Dict[str, Any]) -> Tuple[str, InlineKeyboardMarkup]:
    lvl = int(user["level"])
    req = int(job["req_level"])
    is_basic = job.get("tier") == "basic"
    res_cur = int(user["energy"]) if is_basic else int(user["stamina"])
    res_need = int(job["energy"])
    res_label = "Энергия" if is_basic else "Выносливость"

    lvl_ok = lvl >= req
    res_ok = res_cur >= res_need

    if not lvl_ok:
        mark = "❌"
        status_note = f"\n❌ <b>Недоступно:</b> требуется <b>{req}</b> уровень (у вас {lvl})."
    elif not res_ok:
        mark = "⚠️"
        status_note = f"\n⚠️ <b>Не хватает {res_label.lower()}!</b> Нужно <b>{res_need}</b>, у вас <b>{res_cur}</b>."
    else:
        mark = "✅"
        status_note = f"\nНажмите «▶️ {job['action_label']}», чтобы начать смену."

    drop_txt = ""
    if job.get("drop_res") in RESOURCES and float(job.get("drop_chance", 0)) > 0:
        drop_txt = f"\n🎁 Шанс дропа: <b>{float(job['drop_chance']):g}%</b> — {RESOURCES[job['drop_res']]['name']}"

    text = (
        f"{mark} {job['emoji']} <b>{job['name']}</b> (треб. ур. <b>{req}</b>)\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"{job['desc']}\n\n"
        f"💵 Оплата: <b>{int(job['pay_min']):,} – {int(job['pay_max']):,} ₽</b>\n"
        f"⏱ Длительность: <b>{int(job['duration_sec'])} сек.</b> · ✨ <b>+{int(job['xp_gain'])} XP</b>\n"
        f"Затраты {res_label}: <b>-{res_need}</b> (есть: <b>{res_cur}</b>) · ❤️ <b>-{int(job.get('hp_loss', 1))} HP</b>\n"
        f"🎯 Шанс успеха: <b>{float(job['success_chance']):g}%</b>{drop_txt}{status_note}"
    )
    rows: List[List[InlineKeyboardButton]] = [
        [InlineKeyboardButton(text=f"▶️ {job['action_label']}", callback_data=f"jobs:run:{job['id']}")]
    ]
    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="nav:back")])
    return text, InlineKeyboardMarkup(inline_keyboard=rows)


async def _finish_job_new_message(bot: Bot, user_id: int, chat_id: int, progress_message_id: int, job_id: str) -> None:
    async with _get_job_lock(user_id):
        user = await db.get_user(user_id)
        if not user:
            return
        cur_jid = str(user.get("active_job_id") or "")
        ends_at = float(user.get("active_job_ends_at") or 0.0)
        if not cur_jid or cur_jid != job_id or ends_at > time.time():
            return
        _, result_text = await db.complete_job_process(user_id, job_id)
        _invalidate_user_cache(user_id)

    try:
        await bot.delete_message(chat_id=chat_id, message_id=progress_message_id)
    except Exception:
        pass

    job = JOBS.get(job_id) or {}
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=f"🔄 {job.get('action_label', 'Ещё раз')}", callback_data=f"jobs:run:{job_id}")],
        ]
    )
    try:
        await bot.send_message(
            chat_id=chat_id,
            text=result_text,
            reply_markup=kb,
            parse_mode="HTML",
        )
    except Exception:
        pass


async def _job_sleep_worker(bot: Bot, user_id: int, chat_id: int, message_id: int, job_id: str, delay_sec: float) -> None:
    await asyncio.sleep(delay_sec)
    await _finish_job_new_message(bot, user_id, chat_id, message_id, job_id)


@dp.message(F.text == "💼 Работы")
async def menu_jobs(message: Message, state: FSMContext) -> None:
    await state.clear()
    if not message.from_user:
        return
    user = await _fast_get_user(message.from_user.id, message.from_user.username or "", message.from_user.full_name or "Игрок")
    text, kb = _jobs_root_view(user)
    await render_view(message, text, kb, reset_history=True)


@dp.callback_query(F.data.startswith("jobs:tier:"))
async def cb_jobs_tier(cb: CallbackQuery) -> None:
    await ack_now(cb)
    if not cb.from_user or not cb.data:
        return
    tier = cb.data.split(":", 2)[2]
    user = await _fast_get_user(cb.from_user.id, cb.from_user.username or "", cb.from_user.full_name or "Игрок")
    text, kb = _jobs_tier_view(tier, user)
    await render_view(cb, text, kb, push_history=True)


@dp.callback_query(F.data.startswith("jobs:open:"))
async def cb_jobs_open(cb: CallbackQuery) -> None:
    await ack_now(cb)
    if not cb.from_user or not cb.data:
        return
    jid = cb.data.split(":", 2)[2]
    job = JOBS.get(jid)
    if not job:
        return
    user = await _fast_get_user(cb.from_user.id, cb.from_user.username or "", cb.from_user.full_name or "Игрок")
    text, kb = _job_detail_view(job, user)
    await render_view(cb, text, kb, push_history=True)


@dp.callback_query(F.data.startswith("jobs:run:"))
async def cb_jobs_run(cb: CallbackQuery) -> None:
    await ack_now(cb)
    if not cb.from_user or not cb.data or cb.message is None or cb.bot is None:
        return
    jid = cb.data.split(":", 2)[2]
    job = JOBS.get(jid)
    if not job:
        return
    uid = cb.from_user.id

    async with _get_job_lock(uid):
        cur_user = await _fast_get_user(uid, cb.from_user.username or "", cb.from_user.full_name or "Игрок")
        if cur_user.get("active_job_id") and float(cur_user.get("active_job_ends_at") or 0.0) > time.time():
            rem = max(1, int(float(cur_user["active_job_ends_at"]) - time.time()))
            await render_view(
                cb,
                f"⏳ Смена уже идёт! Осталось <b>{rem} сек.</b>",
                InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="nav:back")]]),
                push_history=False,
            )
            return

        req = int(job["req_level"])
        is_basic = job.get("tier") == "basic"
        res_cur = int(cur_user["energy"]) if is_basic else int(cur_user["stamina"])
        res_need = int(job["energy"])
        res_label = "энергии" if is_basic else "выносливости"

        if int(cur_user["level"]) < req:
            await render_view(
                cb,
                f"❌ Для работы <b>{job['name']}</b> нужен <b>{req}</b> уровень (у вас {cur_user['level']}).",
                InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="nav:back")]]),
                push_history=False,
            )
            return

        if res_cur < res_need:
            await render_view(
                cb,
                f"⚠️ <b>Не хватает {res_label}!</b> Для «{job['name']}» нужно <b>{res_need}</b>, у вас сейчас <b>{res_cur}</b>.",
                InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="nav:back")]]),
                push_history=False,
            )
            return

        ok, info, dur, instant_text = await db.start_job_process(uid, jid)
        _invalidate_user_cache(uid)
        if not ok:
            await render_view(
                cb,
                f"⚠️ {info or f'Не хватает {res_label} для работы.'}",
                InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="nav:back")]]),
                push_history=False,
            )
            return

    if instant_text is not None:
        try:
            await cb.message.delete()
        except Exception:
            pass
        kb = InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text=f"🔄 {job['action_label']}", callback_data=f"jobs:run:{jid}")],
            ]
        )
        await cb.bot.send_message(chat_id=cb.message.chat.id, text=instant_text, reply_markup=kb, parse_mode="HTML")
        return

    prog_msg = await render_view(
        cb,
        f"{job['emoji']} <b>{job['name']}</b> — {job['action_label']}...\n⏳ Осталось: <b>{int(dur)} сек.</b>",
        reply_markup=None,
        push_history=False,
    )
    target_mid = prog_msg.message_id if prog_msg else cb.message.message_id
    asyncio.create_task(
        _job_sleep_worker(cb.bot, uid, cb.message.chat.id, target_mid, jid, float(dur))
    )


# ================= КРАФТ И ПЕРЕПЛАВКА =================

def _calc_craft_chances(has_pass: bool) -> Dict[str, float]:
    nothing_pct = CRAFT_PASS_NOTHING_CHANCE_PCT if has_pass else CRAFT_NOTHING_CHANCE_PCT
    mythic_pct = MYTHIC_DROP_CHANCE_PCT
    leg_pct = 1.0
    rem_pool = max(0.0, 100.0 - nothing_pct - mythic_pct - leg_pct)

    weights = RARITY_NON_MYTHIC_PASS_WEIGHTS if has_pass else RARITY_NON_MYTHIC_BASE_WEIGHTS
    w_common = weights["Обычный"]
    w_rare = weights["Редкий"]
    w_epic = weights["Эпический"]
    w_sum = w_common + w_rare + w_epic

    return {
        "Обычный": round(rem_pool * (w_common / w_sum), 2),
        "Редкий": round(rem_pool * (w_rare / w_sum), 2),
        "Эпический": round(rem_pool * (w_epic / w_sum), 2),
        "Легендарный": leg_pct,
        "Мифический": mythic_pct,
        "Ничего": nothing_pct,
    }


def _roll_craft_rarity(has_pass: bool) -> Optional[str]:
    nothing_pct = CRAFT_PASS_NOTHING_CHANCE_PCT if has_pass else CRAFT_NOTHING_CHANCE_PCT
    roll = random.uniform(0.0, 100.0)
    if roll < MYTHIC_DROP_CHANCE_PCT:
        return "Мифический"
    if roll < MYTHIC_DROP_CHANCE_PCT + 1.0:
        return "Легендарный"
    if roll >= 100.0 - nothing_pct:
        return None

    weights = RARITY_NON_MYTHIC_PASS_WEIGHTS if has_pass else RARITY_NON_MYTHIC_BASE_WEIGHTS
    pool_rarities = ["Обычный", "Редкий", "Эпический"]
    pool_weights = [weights[r] for r in pool_rarities]
    return random.choices(pool_rarities, weights=pool_weights, k=1)[0]


def _craft_root_view(user: Dict[str, Any]) -> Tuple[str, InlineKeyboardMarkup]:
    ch = _calc_craft_chances(bool(user.get("has_pass")))
    text = (
        f"🔨 <b>Крафт снаряжения для работ</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"🎲 <b>Шансы выпадения:</b>\n"
        f"• ✨ Мифический: <b>{ch['Мифический']:g}%</b> (0 сек. КД и x2 ЗП)\n"
        f"• 🟡 Легендарный: <b>{ch['Легендарный']:g}%</b>\n"
        f"• 🟣 Эпический: <b>{ch['Эпический']}%</b> · 🔵 Редкий: <b>{ch['Редкий']}%</b> · ⚪ Обычный: <b>{ch['Обычный']}%</b>\n"
        f"• 💨 Ничего: <b>{ch['Ничего']:g}%</b>\n\n"
        f"Выберите работу на кнопках ниже или откройте переплавку:"
    )
    job_btns: List[InlineKeyboardButton] = []
    for jid, jname in CRAFTABLE_JOBS.items():
        em = JOB_EMOJI.get(jid, "🔨")
        job_btns.append(InlineKeyboardButton(text=f"{em} {jname}", callback_data=f"craft:pick:{jid}"))

    rows = _apply_grid_pattern(job_btns, CRAFT_GRID_PATTERN)
    rows.append([InlineKeyboardButton(text="🔥 Переплавка (3→1)", callback_data="smelt:root")])
    return text, InlineKeyboardMarkup(inline_keyboard=rows)


def _craft_job_view(jid: str, user: Dict[str, Any]) -> Tuple[str, InlineKeyboardMarkup]:
    jname = CRAFTABLE_JOBS[jid]
    em = JOB_EMOJI.get(jid, "🔨")
    recipe = JOB_CRAFT_RECIPES.get(jid, {})
    inv = user.get("inventory") or {}

    req_lines = []
    missing_lines = []
    for rid, qty in recipe.items():
        have = int(inv.get(rid, 0))
        rname = RESOURCES.get(rid, {}).get("name", rid)
        mark = "✅" if have >= int(qty) else "❌"
        req_lines.append(f"  {mark} {rname}: <b>{have}/{qty}</b>")
        if have < int(qty):
            missing_lines.append(f"{rname} (нужно {qty}, есть {have})")

    miss_note = ""
    if missing_lines:
        miss_note = "\n⚠️ <b>Не хватает ресурсов:</b> " + ", ".join(missing_lines) + "."

    rarity_lines = []
    names_map = JOB_CRAFT_NAMES.get(jid) or {}
    for r in RARITIES_ORDER:
        iname = names_map.get(r, f"{jname} ({r})")
        eff = RARITY_EFFECTS[r]
        rarity_lines.append(f"• <b>{r}</b> — «{iname}»: <i>{eff['desc']}</i>")

    text = (
        f"{em} <b>Крафт: {jname}</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"📦 <b>Требуется для крафта:</b>\n"
        + ("\n".join(req_lines) if req_lines else "  • Ресурсы не требуются")
        + f"{miss_note}\n\n"
        f"🛠 <b>5 редкостей и бонусы:</b>\n"
        + "\n".join(rarity_lines)
        + "\n\nНажмите «🔨 Скрафтить» для попытки крафта."
    )
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🔨 Скрафтить", callback_data=f"craft:do:{jid}")],
            [InlineKeyboardButton(text="⬅️ Назад", callback_data="nav:back")],
        ]
    )
    return text, kb


@dp.message(F.text == "🔨 Крафт")
async def menu_craft(message: Message, state: FSMContext) -> None:
    await state.clear()
    if not message.from_user:
        return
    user = await _fast_get_user(message.from_user.id, message.from_user.username or "", message.from_user.full_name or "Игрок")
    text, kb = _craft_root_view(user)
    await render_view(message, text, kb, reset_history=True)


@dp.callback_query(F.data.startswith("craft:pick:"))
async def cb_craft_pick(cb: CallbackQuery) -> None:
    await ack_now(cb)
    if not cb.from_user or not cb.data:
        return
    jid = cb.data.split(":", 2)[2]
    if jid not in CRAFTABLE_JOBS:
        return
    user = await _fast_get_user(cb.from_user.id, cb.from_user.username or "", cb.from_user.full_name or "Игрок")
    text, kb = _craft_job_view(jid, user)
    await render_view(cb, text, kb, push_history=True)


@dp.callback_query(F.data.startswith("craft:do:"))
async def cb_craft_do(cb: CallbackQuery) -> None:
    await ack_now(cb)
    if not cb.from_user or not cb.data or cb.message is None:
        return
    jid = cb.data.split(":", 2)[2]
    if jid not in CRAFTABLE_JOBS:
        return

    uid = cb.from_user.id
    async with _get_action_lock(uid):
        user = await _fast_get_user(uid, cb.from_user.username or "", cb.from_user.full_name or "Игрок", force_db=True)
        inv = dict(user.get("inventory") or {})
        recipe = JOB_CRAFT_RECIPES.get(jid, {})

        lacking: List[str] = []
        for rid, req_qty in recipe.items():
            have_qty = int(inv.get(rid, 0))
            if have_qty < int(req_qty):
                rname = RESOURCES.get(rid, {}).get("name", rid)
                lacking.append(f"• {rname}: есть <b>{have_qty}</b>, нужно <b>{req_qty}</b>")

        if lacking:
            kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="nav:back")]])
            await render_view(
                cb,
                "❌ <b>Не хватает ресурсов для крафта!</b>\n━━━━━━━━━━━━━━━━━━━━\n" + "\n".join(lacking),
                kb,
                push_history=False,
            )
            return

        for rid, req_qty in recipe.items():
            inv[rid] = int(inv.get(rid, 0)) - int(req_qty)
            if inv[rid] <= 0:
                inv.pop(rid, None)

        rarity = _roll_craft_rarity(bool(user.get("has_pass")))
        if rarity is None:
            await _save_user(uid, {"inventory": inv})
            cheers = [
                "💨 Неуспешно — в этот раз крафт не задался, но обязательно повезёт в следующий раз!",
                "💨 Неуспешно — материалы ушли на тесты, зато удача уже на подходе. В следующий раз точно повезёт!",
            ]
            kb = InlineKeyboardMarkup(
                inline_keyboard=[
                    [InlineKeyboardButton(text="🔨 Ещё раз", callback_data=f"craft:do:{jid}")],
                    [InlineKeyboardButton(text="⬅️ Назад", callback_data="nav:back")],
                ]
            )
            await render_view(cb, random.choice(cheers), kb, push_history=False)
            return

        item_id = make_job_craft_id(jid, rarity)
        item_name = (JOB_CRAFT_NAMES.get(jid) or {}).get(rarity, f"{CRAFTABLE_JOBS[jid]} ({rarity})")
        eff = RARITY_EFFECTS[rarity]
        sell_price = float(JOB_CRAFT_SELL_RUB[rarity])
        inv[item_id] = int(inv.get(item_id, 0)) + 1
        await _save_user(uid, {"inventory": inv})

        LAST_CRAFT_DROP[(uid, cb.message.message_id)] = (item_id, sell_price, item_name)
        text = (
            f"🎉 <b>Поздравляем! Крафт успешен!</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"🎁 Вы получили: <b>{item_name}</b> (<b>{rarity}</b>)\n"
            f"⚡️ Эффект: <b>{eff['desc']}</b>\n\n"
            f"Можно оставить предмет в инвентаре или продать скупщику за {sell_price:,.0f} ₽."
        )
        kb = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(text=f"💰 Сдать ({sell_price:,.0f}₽)", callback_data="craft:sell_last"),
                    InlineKeyboardButton(text="🎒 Инвентарь", callback_data="craft:open_inv"),
                ],
                [InlineKeyboardButton(text="⬅️ Назад", callback_data="nav:back")],
            ]
        )
        await render_view(cb, text, kb, push_history=False)


@dp.callback_query(F.data == "smelt:root")
async def cb_smelt_root(cb: CallbackQuery) -> None:
    await ack_now(cb)
    if not cb.from_user:
        return
    user = await _fast_get_user(cb.from_user.id, cb.from_user.username or "", cb.from_user.full_name or "Игрок")
    inv = user.get("inventory") or {}
    cat = get_all_items_catalog()
    lines = [
        f"🔥 <b>Переплавка крафт-предметов ({SMELT_REQUIRED_QTY} → 1)</b>",
        "━━━━━━━━━━━━━━━━━━━━",
        "Сдайте <b>3 одинаковых</b> предмета, чтобы попытаться получить предмет следующей редкости:\n"
        + "\n".join(f"• {r} → {RARITIES_ORDER[idx+1]}: <b>{SMELT_SUCCESS_CHANCES[r]:g}%</b>" for idx, r in enumerate(RARITIES_ORDER[:-1])),
    ]
    rows: List[List[InlineKeyboardButton]] = []
    for iid, cnt in inv.items():
        meta = cat.get(iid)
        if not meta or meta.get("kind") != "craft" or int(cnt) < SMELT_REQUIRED_QTY:
            continue
        rarity = str(meta.get("rarity") or "")
        if rarity not in SMELT_SUCCESS_CHANCES:
            continue
        next_r = RARITIES_ORDER[RARITIES_ORDER.index(rarity) + 1]
        chance = SMELT_SUCCESS_CHANCES[rarity]
        rows.append([
            InlineKeyboardButton(
                text=f"🔥 {meta['name']} (x{cnt}) → {next_r} ({chance:g}%)",
                callback_data=f"smelt:do:{iid}",
            )
        ])
    if not rows:
        lines.append(f"\n⚠️ Нужно минимум <b>{SMELT_REQUIRED_QTY} шт.</b> одного крафт-предмета ниже «Мифического».")
    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="nav:back")])
    await render_view(cb, "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows), push_history=True)


@dp.callback_query(F.data.startswith("smelt:do:"))
async def cb_smelt_do(cb: CallbackQuery) -> None:
    await ack_now(cb)
    if not cb.from_user or not cb.data:
        return
    item_id = cb.data.split(":", 2)[2]
    uid = cb.from_user.id
    back_kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="nav:back")]])

    async with _get_action_lock(uid):
        user = await _fast_get_user(uid, cb.from_user.username or "", cb.from_user.full_name or "Игрок", force_db=True)
        inv = dict(user.get("inventory") or {})
        cat = get_all_items_catalog()
        meta = cat.get(item_id)
        if not meta or meta.get("kind") != "craft" or int(inv.get(item_id, 0)) < SMELT_REQUIRED_QTY:
            await render_view(cb, "❌ Недостаточно предметов для переплавки.", back_kb, push_history=False)
            return

        rarity = str(meta.get("rarity") or "")
        jid = str(meta.get("job_id") or "")
        if rarity not in SMELT_SUCCESS_CHANCES or jid not in JOBS:
            await render_view(cb, "❌ Этот предмет нельзя переплавить.", back_kb, push_history=False)
            return

        inv[item_id] = int(inv[item_id]) - SMELT_REQUIRED_QTY
        if inv[item_id] <= 0:
            inv.pop(item_id, None)

        chance = SMELT_SUCCESS_CHANCES[rarity]
        if user.get("has_pass"):
            chance = min(95.0, chance + 5.0)

        if random.uniform(0.0, 100.0) <= chance:
            next_r = RARITIES_ORDER[RARITIES_ORDER.index(rarity) + 1]
            next_id = make_job_craft_id(jid, next_r)
            next_name = (JOB_CRAFT_NAMES.get(jid) or {}).get(next_r, f"{JOBS[jid]['name']} ({next_r})")
            inv[next_id] = int(inv.get(next_id, 0)) + 1
            await _save_user(uid, {"inventory": inv})
            await render_view(
                cb,
                f"🔥 <b>Переплавка удалась!</b>\n"
                f"Вы получили: <b>{next_name}</b> (<b>{next_r}</b>)\n"
                f"⚡️ Эффект: <b>{RARITY_EFFECTS[next_r]['desc']}</b>",
                back_kb,
                push_history=False,
            )
        else:
            await _save_user(uid, {"inventory": inv})
            await render_view(
                cb,
                f"💨 <b>Переплавка не удалась.</b>\n"
                f"Сплав <b>{meta['name']} x{SMELT_REQUIRED_QTY}</b> не выдержал температуру (шанс был {chance:g}%).",
                back_kb,
                push_history=False,
            )


@dp.callback_query(F.data == "craft:sell_last")
async def cb_craft_sell_last(cb: CallbackQuery) -> None:
    await ack_now(cb)
    if not cb.from_user or cb.message is None:
        return
    uid = cb.from_user.id
    drop = LAST_CRAFT_DROP.get((uid, cb.message.message_id))
    if not drop:
        await ack_now(cb, "Предмет уже продан.", alert=True)
        return
    item_id, sell_price, item_name = drop
    user = await _fast_get_user(uid, cb.from_user.username or "", cb.from_user.full_name or "Игрок")
    inv = dict(user.get("inventory") or {})
    if int(inv.get(item_id, 0)) <= 0:
        await ack_now(cb, "❌ Предмета нет в инвентаре.", alert=True)
        return
    inv[item_id] = int(inv[item_id]) - 1
    if inv[item_id] <= 0:
        inv.pop(item_id, None)
    await _save_user(
        uid,
        {
            "inventory": inv,
            "rub": round(float(user["rub"]) + sell_price, 2),
            "earned_rub": round(float(user["earned_rub"]) + sell_price, 2),
        },
    )
    LAST_CRAFT_DROP.pop((uid, cb.message.message_id), None)
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="nav:back")]])
    await render_view(cb, f"✅ Вы продали <b>{item_name}</b> скупщику за <b>{sell_price:,.2f} ₽</b>!", kb, push_history=False)


@dp.callback_query(F.data == "craft:open_inv")
async def cb_craft_open_inv(cb: CallbackQuery) -> None:
    await ack_now(cb)
    if not cb.from_user:
        return
    user = await _fast_get_user(cb.from_user.id, cb.from_user.username or "", cb.from_user.full_name or "Игрок")
    cat = get_all_items_catalog()
    lines = []
    for k, v in (user.get("inventory") or {}).items():
        if int(v) <= 0:
            continue
        if k in cat:
            lines.append(f"• {cat[k]['name']} — <b>x{v}</b>")
        elif k in SHOP_CRAFT_ITEMS:
            lines.append(f"• {SHOP_CRAFT_ITEMS[k]['name']} — <b>x{v}</b>")
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="nav:back")]])
    await render_view(cb, "🎒 <b>Ваш инвентарь:</b>\n\n" + ("\n".join(lines) if lines else "Пусто"), kb, push_history=True)


# ================= ПОДТВЕРЖДЕНИЯ =================

def _make_confirm_token(user_id: int, action: str, payload: Dict[str, Any]) -> str:
    tok = f"{user_id}_{int(time.time() * 1000)}_{random.randint(1000, 9999)}"
    PENDING_CONFIRMS[tok] = (user_id, action, payload)
    return tok


def _confirm_kb(token: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="✅ Да", callback_data=f"cfm:ok:{token}"),
                InlineKeyboardButton(text="❌ Нет", callback_data=f"cfm:no:{token}"),
            ],
            [InlineKeyboardButton(text="⬅️ Назад", callback_data="nav:back")],
        ]
    )


@dp.callback_query(F.data.startswith("cfm:no:"))
async def cb_confirm_no(cb: CallbackQuery) -> None:
    await ack_now(cb)
    if not cb.data:
        return
    tok = cb.data.split(":", 2)[2]
    PENDING_CONFIRMS.pop(tok, None)
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="nav:back")]])
    await render_view(cb, "❌ Действие отменено.", kb, push_history=False)


@dp.callback_query(F.data.startswith("cfm:ok:"))
async def cb_confirm_ok(cb: CallbackQuery, state: FSMContext) -> None:
    await ack_now(cb)
    if not cb.from_user or not cb.data:
        return
    tok = cb.data.split(":", 2)[2]
    entry = PENDING_CONFIRMS.pop(tok, None)
    if not entry:
        await ack_now(cb, "Время подтверждения истекло.", alert=True)
        return
    uid, action, data = entry
    if uid != cb.from_user.id:
        return

    back_kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="nav:back")]])
    async with _get_action_lock(uid):
        user = await _fast_get_user(uid, cb.from_user.username or "", cb.from_user.full_name or "Игрок", force_db=True)

        if action == "buy_pass":
            if float(user["usd"]) < PASS_PRICE_USD_FIXED:
                await render_view(cb, f"❌ Недостаточно долларов (нужно {PASS_PRICE_USD_FIXED:,.0f} $).", back_kb)
                return
            new_until = max(float(user.get("pass_until") or 0.0), time.time()) + MONTH_PASS_DURATION_SEC
            await _save_user(uid, {"usd": round(float(user["usd"]) - PASS_PRICE_USD_FIXED, 2), "pass_until": new_until})
            await render_view(cb, f"🎉 <b>Месячный пропуск активирован на 30 дней!</b> (списано {PASS_PRICE_USD_FIXED:,.0f} $)", back_kb)
            return

        if action == "buy_mythic":
            item = SHOP_CRAFT_ITEMS[data["item_id"]]
            price = float(item["shop_usd"])
            if float(user["usd"]) < price:
                await render_view(cb, "❌ Недостаточно долларов.", back_kb)
                return
            inv = dict(user.get("inventory") or {})
            inv[item["id"]] = int(inv.get(item["id"], 0)) + 1
            await _save_user(uid, {"usd": round(float(user["usd"]) - price, 2), "inventory": inv})
            await render_view(cb, f"✨ Куплен мифический предмет: <b>{item['name']}</b>!", back_kb)
            return

        if action == "buy_food":
            food = FOOD_ITEMS[data["fid"]]
            qty = int(data["qty"])
            total_usd = round(float(food["price_usd"]) * qty, 2)
            if float(user["usd"]) < total_usd:
                await render_view(cb, "❌ Недостаточно долларов.", back_kb)
                return
            if food.get("full_restore"):
                new_e = int(user["max_energy"])
                new_s = int(user["max_stamina"])
                new_hp = int(user["max_hp"])
            else:
                add_v = int(food["energy"]) * qty
                add_hp = int(food["hp"]) * qty
                new_e = min(int(user["max_energy"]), int(user["energy"]) + add_v)
                new_s = min(int(user["max_stamina"]), int(user["stamina"]) + add_v)
                new_hp = min(int(user["max_hp"]), int(user["hp"]) + add_hp)
            await _save_user(
                uid,
                {
                    "usd": round(float(user["usd"]) - total_usd, 2),
                    "energy": new_e,
                    "stamina": new_s,
                    "hp": new_hp,
                },
            )
            await render_view(cb, f"✅ Использовано: <b>{food['name']} x{qty}</b> за <b>{total_usd:,.2f} $</b>.", back_kb)
            return

        if action == "open_case":
            cfg = CASES_CONFIG[data["cid"]]
            qty = int(data["qty"])
            curr = cfg["currency"]
            total_price = round(float(cfg["price"]) * qty, 2)
            bal_field = "rub" if curr == "RUB" else "usd"
            sym = "₽" if curr == "RUB" else "$"
            if float(user[bal_field]) < total_price:
                await render_view(cb, f"❌ Недостаточно средств ({total_price:,.0f} {sym}).", back_kb)
                return

            cars = list(user.get("cars") or [])
            houses = dict(user.get("houses") or {})
            total_houses = sum(int(v) for v in houses.values())
            if cfg["kind"] == "house" and total_houses + qty > MAX_HOUSES_TOTAL:
                await render_view(cb, f"❌ Лимит домов ({MAX_HOUSES_TOTAL}).", back_kb)
                return

            cur_bal = round(float(user[bal_field]) - total_price, 2)
            earned_add = 0.0
            drops: List[str] = []

            for _ in range(qty):
                tiers = [t for t, _ in cfg["chances"]]
                weights = [w for _, w in cfg["chances"]]
                tier_code = random.choices(tiers, weights=weights, k=1)[0]
                if cfg["kind"] == "car":
                    pool_cars = [cid for cid, c in CARS.items() if c["class"] == tier_code] or list(CARS.keys())
                    chosen_id = random.choice(pool_cars)
                    car = CARS[chosen_id]
                    if chosen_id in cars:
                        comp = round(float(car["price_rub"]) * 0.5, 2)
                        if curr == "RUB":
                            cur_bal = round(cur_bal + comp, 2)
                        else:
                            earned_add = round(earned_add + comp, 2)
                        drops.append(f"• 🚗 <b>{car['name']}</b> (дубликат -> +{comp:,.0f} ₽)")
                    else:
                        cars.append(chosen_id)
                        drops.append(f"• 🚗 <b>{car['name']}</b>")
                else:
                    pool_h = [hid for hid, h in HOUSES.items() if h["class"] == tier_code] or list(HOUSES.keys())
                    chosen_hid = random.choice(pool_h)
                    h = HOUSES[chosen_hid]
                    houses[chosen_hid] = int(houses.get(chosen_hid, 0)) + 1
                    drops.append(f"• 🏠 <b>{h['class_name']}</b>")

            save_dict: Dict[str, Any] = {bal_field: cur_bal, "cars": cars, "houses": houses}
            if earned_add > 0:
                save_dict["earned_rub"] = round(float(user["earned_rub"]) + earned_add, 2)
            await _save_user(uid, save_dict)
            await render_view(
                cb,
                f"📦 <b>Открыто: {cfg['name']} x{qty}</b>\n━━━━━━━━━━━━━━━━━━━━\n" + "\n".join(drops),
                back_kb,
            )
            return

        if action == "buy_car":
            car = CARS[data["car_id"]]
            cars = list(user.get("cars") or [])
            if data["car_id"] in cars:
                await render_view(cb, "❌ Машина уже в гараже.", back_kb)
                return
            if float(user["rub"]) < float(car["price_rub"]):
                await render_view(cb, "❌ Недостаточно рублей.", back_kb)
                return
            cars.append(data["car_id"])
            await _save_user(uid, {"rub": round(float(user["rub"]) - float(car["price_rub"]), 2), "cars": cars})
            await render_view(cb, f"🚗 Куплен автомобиль: <b>{car['name']}</b>!", back_kb)
            return

        if action == "buy_house":
            h = HOUSES[data["hid"]]
            houses = dict(user.get("houses") or {})
            total_h = sum(int(v) for v in houses.values())
            cnt = int(houses.get(data["hid"], 0))
            if total_h >= MAX_HOUSES_TOTAL or cnt >= int(h["max_buy"]) or float(user["rub"]) < float(h["price_rub"]):
                await render_view(cb, "❌ Невозможно купить дом (проверьте баланс и лимиты).", back_kb)
                return
            houses[data["hid"]] = cnt + 1
            await _save_user(uid, {"rub": round(float(user["rub"]) - float(h["price_rub"]), 2), "houses": houses})
            await render_view(cb, f"🏠 Куплен: <b>{h['class_name']}</b>!", back_kb)
            return

        if action == "buy_biz":
            bid = data["bid"]
            b = BUSINESSES.get(bid)
            if not b:
                return
            now = time.time()
            if b.get("limited"):
                owner_rec = LIMITED_BIZ_OWNERS.get(bid)
                if owner_rec and float(owner_rec.get("expires_at") or 0.0) > now:
                    await render_view(cb, "❌ Этот лимитированный бизнес сейчас занят (срок владения 7 дней).", back_kb)
                    return
            if float(user["rub"]) < float(b["price_rub"]):
                await render_view(cb, "❌ Недостаточно рублей.", back_kb)
                return
            biz_map = dict(user.get("businesses") or {})
            new_cnt = int(biz_map.get(bid, 0)) + 1
            biz_map[bid] = new_cnt
            levels = dict(user.get("biz_levels") or {})
            lvl = max(1, int(levels.get(bid, 1)))
            levels.setdefault(bid, lvl)
            _sync_biz_accrual(uid, bid, lvl, new_cnt - 1)
            await _save_user(
                uid,
                {
                    "rub": round(float(user["rub"]) - float(b["price_rub"]), 2),
                    "businesses": biz_map,
                    "biz_levels": levels,
                },
            )
            if b.get("limited"):
                LIMITED_BIZ_OWNERS[bid] = {
                    "user_id": uid,
                    "bid_paid": float(b["price_rub"]),
                    "expires_at": now + LIMITED_BIZ_HOLD_SEC,
                }
            daily = _calc_biz_daily_income(bid, lvl, new_cnt)
            hold_note = "\n⏳ Срок владения лимит-бизнесом: <b>7 дней</b>, затем уйдёт на аукцион на 2 дня и вернётся 50% ставки." if b.get("limited") else ""
            await render_view(
                cb,
                f"{b['emoji']} Приобретён бизнес: <b>{b['name']}</b>!\n💵 Доход в день: <b>{daily:,.0f} ₽/день</b>.{hold_note}",
                back_kb,
            )
            return

        if action == "buyer_sell":
            rid = data["rid"]
            res = RESOURCES[rid]
            inv = dict(user.get("inventory") or {})
            cnt = int(inv.get(rid, 0))
            if cnt <= 0:
                await render_view(cb, "❌ Ресурсов нет в наличии.", back_kb)
                return
            total = round(cnt * float(res["sell_rub"]), 2)
            inv.pop(rid, None)
            await _save_user(
                uid,
                {
                    "inventory": inv,
                    "rub": round(float(user["rub"]) + total, 2),
                    "earned_rub": round(float(user["earned_rub"]) + total, 2),
                },
            )
            await render_view(cb, f"💰 Скупщик выкупил {res['name']} x{cnt} за <b>{total:,.2f} ₽</b>!", back_kb)
            return

        if action == "mkt_create":
            _, msg = await db.add_market_listing(uid, data["cat"], data["item_id"], int(data["qty"]), float(data["price"]))
            _invalidate_user_cache(uid)
            await state.clear()
            await render_view(cb, msg, back_kb)
            return

        if action == "rent_create":
            _, msg = await db.create_rental(uid, data["item_id"], float(data["pph"]), int(data["hrs"]))
            _invalidate_user_cache(uid)
            await state.clear()
            await render_view(cb, msg, back_kb)
            return


# ================= МАГАЗИН =================

def _shop_root_view() -> Tuple[str, InlineKeyboardMarkup]:
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="⭐ Звёзды", callback_data="shop:stars")],
            [
                InlineKeyboardButton(text="💲 За доллары", callback_data="shop:usd"),
                InlineKeyboardButton(text="₽ За рубли", callback_data="shop:rub"),
            ],
        ]
    )
    return (
        "🛒 <b>Магазин</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "Выберите отдел ниже:\n"
        "• «⭐ Звёзды» — доллары за Telegram Stars\n"
        "• «💲 За доллары» — еда, мифические вещи, кейсы и пропуск\n"
        "• «₽ За рубли» — авто, дома и обычные кейсы",
        kb,
    )


@dp.message(F.text == "🛒 Магазин")
async def menu_shop(message: Message, state: FSMContext) -> None:
    await state.clear()
    if not message.from_user:
        return
    await _fast_get_user(message.from_user.id, message.from_user.username or "", message.from_user.full_name or "Игрок")
    text, kb = _shop_root_view()
    await render_view(message, text, kb, reset_history=True)


@dp.callback_query(F.data == "shop:stars")
async def cb_shop_stars(cb: CallbackQuery) -> None:
    await ack_now(cb)
    lines = [
        "⭐ <b>Звёздный магазин (Telegram Stars)</b>",
        "━━━━━━━━━━━━━━━━━━━━",
        "Выберите пакет для оплаты в Telegram Stars:\n",
    ]
    rows: List[List[InlineKeyboardButton]] = []
    for usd_amt, stars_price in STARS_USD_PACKAGES:
        lines.append(f"• <b>{usd_amt} $</b> — <b>{stars_price} ⭐</b>")
        rows.append([InlineKeyboardButton(text=f"⭐ {usd_amt}$ · {stars_price}★", callback_data=f"stars:buy:{usd_amt}:{stars_price}")])
    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="nav:back")])
    await render_view(cb, "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows), push_history=True)


@dp.callback_query(F.data.startswith("stars:buy:"))
async def cb_stars_buy(cb: CallbackQuery) -> None:
    await ack_now(cb)
    if not cb.from_user or not cb.data or cb.bot is None:
        return
    _, _, u_s, s_s = cb.data.split(":")
    usd_amt, stars_price = int(u_s), int(s_s)
    if (usd_amt, stars_price) not in STARS_USD_PACKAGES:
        return
    await cb.bot.send_invoice(
        chat_id=cb.from_user.id,
        title=f"Пакет {usd_amt} $",
        description=f"Пополнение на {usd_amt} $ за Telegram Stars.",
        payload=f"xtr:{cb.from_user.id}:{usd_amt}:{stars_price}",
        provider_token="",
        currency="XTR",
        prices=[LabeledPrice(label=f"{usd_amt} $", amount=stars_price)],
    )


@dp.pre_checkout_query()
async def on_pre_checkout(pre_checkout_query: PreCheckoutQuery) -> None:
    parts = (pre_checkout_query.invoice_payload or "").split(":")
    if len(parts) != 4 or parts[0] != "xtr" or pre_checkout_query.currency != "XTR":
        await pre_checkout_query.answer(ok=False, error_message="Некорректный счёт.")
        return
    try:
        payer_id, usd_amt, stars_price = int(parts[1]), int(parts[2]), int(parts[3])
    except Exception:
        await pre_checkout_query.answer(ok=False, error_message="Ошибка данных.")
        return
    if payer_id != pre_checkout_query.from_user.id or (usd_amt, stars_price) not in STARS_USD_PACKAGES:
        await pre_checkout_query.answer(ok=False, error_message="Пакет недоступен.")
        return
    await pre_checkout_query.answer(ok=True)


@dp.message(F.successful_payment)
async def on_successful_payment(message: Message) -> None:
    if not message.from_user:
        return
    sp = message.successful_payment
    if not sp or sp.currency != "XTR":
        return
    parts = (sp.invoice_payload or "").split(":")
    if len(parts) != 4 or parts[0] != "xtr":
        return
    try:
        usd_amt, stars_price = int(parts[2]), int(parts[3])
    except Exception:
        return
    if (usd_amt, stars_price) not in STARS_USD_PACKAGES:
        return

    charge_id = sp.telegram_payment_charge_id or ""
    uid = message.from_user.id
    async with _get_stars_lock(uid):
        if charge_id and (charge_id in PROCESSED_STARS_CHARGES or await db.is_stars_charge_processed(charge_id)):
            PROCESSED_STARS_CHARGES.add(charge_id)
            return
        user = await _fast_get_user(uid, message.from_user.username or "", message.from_user.full_name or "Игрок")
        new_usd = round(float(user["usd"]) + float(usd_amt), 2)
        await _save_user(uid, {"usd": new_usd})
        if charge_id:
            PROCESSED_STARS_CHARGES.add(charge_id)
            await db.record_stars_charge(charge_id, uid, float(usd_amt), stars_price)

    await message.answer(
        f"✅ Оплата прошла! Начислено <b>+{usd_amt} $</b>. Баланс: <b>{new_usd:,.2f} $</b>.",
        parse_mode="HTML",
    )


@dp.callback_query(F.data == "shop:usd")
async def cb_shop_usd(cb: CallbackQuery) -> None:
    await ack_now(cb)
    if not cb.from_user:
        return
    user = await _fast_get_user(cb.from_user.id, cb.from_user.username or "", cb.from_user.full_name or "Игрок")
    lines = [
        f"💲 <b>Магазин за доллары</b> · Баланс: <b>{float(user['usd']):,.2f} $</b>",
        "━━━━━━━━━━━━━━━━━━━━\n",
        "<b>🍔 Еда и восстановление:</b>",
    ]
    rows: List[List[InlineKeyboardButton]] = []
    for fid, f in FOOD_ITEMS.items():
        lines.append(f"• {f['emoji']} <b>{f['name']}</b> ({f['price_usd']:g} $) — {f['desc']}")
        rows.append([InlineKeyboardButton(text=f"{f['emoji']} {f['name']} · {f['price_usd']:g}$", callback_data=f"s_usd:food:{fid}")])

    lines.append("\n<b>✨ Мифические крафт-предметы (в 1 клик):</b>")
    for item_id, item in SHOP_CRAFT_ITEMS.items():
        lines.append(f"• {item['emoji']} <b>{item['name']}</b> — {item['shop_usd']:g} $ (0с КД, x2 ЗП)")
        rows.append([InlineKeyboardButton(text=f"✨ {item['name']} · {item['shop_usd']:g}$", callback_data=f"s_usd:myth:{item_id}")])

    lines.append("\n<b>💎 Люксовые кейсы:</b>")
    for cid in ("case_car_lux", "case_house_lux"):
        cfg = CASES_CONFIG[cid]
        lines.append(f"• {cfg['emoji']} <b>{cfg['name']}</b> — {cfg['price']:,.0f} $")
        rows.append([InlineKeyboardButton(text=f"{cfg['emoji']} {cfg['name']} · {cfg['price']:,.0f}$", callback_data=f"s_case:{cid}")])

    lines.append(f"\n<b>🎟 Месячный пропуск (30 дн.)</b> — <b>{PASS_PRICE_USD_FIXED:,.0f} $</b>")
    rows.append([InlineKeyboardButton(text=f"🎟 Пропуск · {PASS_PRICE_USD_FIXED:,.0f}$", callback_data="s_usd:pass")])
    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="nav:back")])
    await render_view(cb, "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows), push_history=True)


@dp.callback_query(F.data == "s_usd:pass")
async def cb_s_usd_pass(cb: CallbackQuery) -> None:
    await ack_now(cb)
    if not cb.from_user:
        return
    tok = _make_confirm_token(cb.from_user.id, "buy_pass", {})
    await render_view(
        cb,
        f"🎟 Подтвердите покупку <b>Месячного пропуска (30 дней)</b> за <b>{PASS_PRICE_USD_FIXED:,.0f} $</b>?",
        _confirm_kb(tok),
        push_history=True,
    )


@dp.callback_query(F.data.startswith("s_usd:myth:"))
async def cb_s_usd_myth(cb: CallbackQuery) -> None:
    await ack_now(cb)
    if not cb.from_user or not cb.data:
        return
    item_id = cb.data.split(":", 2)[2]
    item = SHOP_CRAFT_ITEMS.get(item_id)
    if not item:
        return
    tok = _make_confirm_token(cb.from_user.id, "buy_mythic", {"item_id": item_id})
    await render_view(
        cb,
        f"✨ Подтвердить покупку в 1 клик: <b>{item['name']}</b> за <b>{item['shop_usd']:g} $</b>?\n{item['desc']}",
        _confirm_kb(tok),
        push_history=True,
    )


@dp.callback_query(F.data.startswith("s_usd:food:"))
async def cb_s_usd_food(cb: CallbackQuery) -> None:
    await ack_now(cb)
    if not cb.data:
        return
    fid = cb.data.split(":", 2)[2]
    food = FOOD_ITEMS.get(fid)
    if not food:
        return
    rows = [
        [
            InlineKeyboardButton(text="x1", callback_data=f"cfm_food:{fid}:1"),
            InlineKeyboardButton(text="x3", callback_data=f"cfm_food:{fid}:3"),
            InlineKeyboardButton(text="x5", callback_data=f"cfm_food:{fid}:5"),
        ],
        [InlineKeyboardButton(text="⬅️ Назад", callback_data="nav:back")],
    ]
    await render_view(
        cb,
        f"{food['emoji']} <b>{food['name']}</b> ({food['price_usd']:g} $ за шт.)\nВыберите количество:",
        InlineKeyboardMarkup(inline_keyboard=rows),
        push_history=True,
    )


@dp.callback_query(F.data.startswith("cfm_food:"))
async def cb_cfm_food(cb: CallbackQuery) -> None:
    await ack_now(cb)
    if not cb.from_user or not cb.data:
        return
    _, fid, qty_s = cb.data.split(":")
    qty = int(qty_s)
    food = FOOD_ITEMS.get(fid)
    if not food:
        return
    total = round(float(food["price_usd"]) * qty, 2)
    tok = _make_confirm_token(cb.from_user.id, "buy_food", {"fid": fid, "qty": qty})
    await render_view(cb, f"Подтвердить покупку <b>{food['name']} x{qty}</b> за <b>{total:,.2f} $</b>?", _confirm_kb(tok), push_history=True)


@dp.callback_query(F.data.startswith("s_case:"))
async def cb_s_case(cb: CallbackQuery) -> None:
    await ack_now(cb)
    if not cb.data:
        return
    cid = cb.data.split(":", 1)[1]
    cfg = CASES_CONFIG.get(cid)
    if not cfg:
        return
    sym = "₽" if cfg["currency"] == "RUB" else "$"
    rows = [
        [
            InlineKeyboardButton(text="x1", callback_data=f"cfm_case:{cid}:1"),
            InlineKeyboardButton(text="x3", callback_data=f"cfm_case:{cid}:3"),
            InlineKeyboardButton(text="x5", callback_data=f"cfm_case:{cid}:5"),
        ],
        [InlineKeyboardButton(text="⬅️ Назад", callback_data="nav:back")],
    ]
    await render_view(
        cb,
        f"{cfg['emoji']} <b>{cfg['name']}</b> ({cfg['price']:,.0f} {sym} за шт.)\nВыберите количество:",
        InlineKeyboardMarkup(inline_keyboard=rows),
        push_history=True,
    )


@dp.callback_query(F.data.startswith("cfm_case:"))
async def cb_cfm_case(cb: CallbackQuery) -> None:
    await ack_now(cb)
    if not cb.from_user or not cb.data:
        return
    _, cid, qty_s = cb.data.split(":")
    qty = int(qty_s)
    cfg = CASES_CONFIG.get(cid)
    if not cfg:
        return
    sym = "₽" if cfg["currency"] == "RUB" else "$"
    total = round(float(cfg["price"]) * qty, 2)
    tok = _make_confirm_token(cb.from_user.id, "open_case", {"cid": cid, "qty": qty})
    await render_view(cb, f"Открыть <b>{cfg['name']} x{qty}</b> за <b>{total:,.0f} {sym}</b>?", _confirm_kb(tok), push_history=True)


@dp.callback_query(F.data == "shop:rub")
async def cb_shop_rub(cb: CallbackQuery) -> None:
    await ack_now(cb)
    if not cb.from_user:
        return
    user = await _fast_get_user(cb.from_user.id, cb.from_user.username or "", cb.from_user.full_name or "Игрок")
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🚗 Автосалон", callback_data="s_rub:cars:low")],
            [
                InlineKeyboardButton(text="🏠 Дома", callback_data="s_rub:houses"),
                InlineKeyboardButton(text="📦 Кейсы", callback_data="s_rub:cases"),
            ],
            [InlineKeyboardButton(text="⬅️ Назад", callback_data="nav:back")],
        ]
    )
    await render_view(
        cb,
        f"₽ <b>Магазин за рубли</b> · Баланс: <b>{float(user['rub']):,.2f} ₽</b>\n"
        f"Выберите отдел ниже:",
        kb,
        push_history=True,
    )


@dp.callback_query(F.data.startswith("s_rub:cars:"))
async def cb_s_rub_cars(cb: CallbackQuery) -> None:
    await ack_now(cb)
    if not cb.from_user or not cb.data:
        return
    cls_code = cb.data.split(":", 2)[2]
    user = await _fast_get_user(cb.from_user.id, cb.from_user.username or "", cb.from_user.full_name or "Игрок")
    owned = set(user.get("cars") or [])
    items = [c for c in CARS.values() if c["class"] == cls_code]
    lines = [
        f"🚗 <b>Автосалон</b> · Баланс: <b>{float(user['rub']):,.2f} ₽</b>",
        "Выберите класс внизу:\n",
    ]
    rows: List[List[InlineKeyboardButton]] = []
    for c in items:
        mark = " [Куплено]" if c["id"] in owned else ""
        lines.append(f"• <b>{c['name']}</b> — <b>{int(c['price_rub']):,} ₽</b> (+{c['cups']} 🏆){mark}")
        if c["id"] not in owned:
            rows.append([InlineKeyboardButton(text=f"🚗 {c['name']} · {int(c['price_rub']):,}₽", callback_data=f"cfm_car:{c['id']}")])
    rows.append([
        InlineKeyboardButton(text="Низкий", callback_data="s_rub:cars:low"),
        InlineKeyboardButton(text="Средний", callback_data="s_rub:cars:mid"),
        InlineKeyboardButton(text="Премиум", callback_data="s_rub:cars:prem"),
    ])
    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="nav:back")])
    await render_view(cb, "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows), push_history=True)


@dp.callback_query(F.data.startswith("cfm_car:"))
async def cb_cfm_car(cb: CallbackQuery) -> None:
    await ack_now(cb)
    if not cb.from_user or not cb.data:
        return
    car_id = cb.data.split(":", 1)[1]
    c = CARS.get(car_id)
    if not c:
        return
    tok = _make_confirm_token(cb.from_user.id, "buy_car", {"car_id": car_id})
    await render_view(cb, f"Купить <b>{c['name']}</b> за <b>{int(c['price_rub']):,} ₽</b>?\n{c['desc']}", _confirm_kb(tok), push_history=True)


@dp.callback_query(F.data == "s_rub:houses")
async def cb_s_rub_houses(cb: CallbackQuery) -> None:
    await ack_now(cb)
    if not cb.from_user:
        return
    user = await _fast_get_user(cb.from_user.id, cb.from_user.username or "", cb.from_user.full_name or "Игрок")
    owned = user.get("houses") or {}
    total_h = sum(int(v) for v in owned.values())
    lines = [f"🏠 <b>Дома</b> ({total_h}/{MAX_HOUSES_TOTAL}) · Баланс: <b>{float(user['rub']):,.2f} ₽</b>\n"]
    rows: List[List[InlineKeyboardButton]] = []
    for hid, h in HOUSES.items():
        cnt = int(owned.get(hid, 0))
        lines.append(f"• <b>{h['class_name']}</b> — <b>{int(h['price_rub']):,} ₽</b> ({cnt}/{h['max_buy']}, +{h['cups']} 🏆)")
        if cnt < int(h["max_buy"]) and total_h < MAX_HOUSES_TOTAL:
            rows.append([InlineKeyboardButton(text=f"🏠 {h['class_name']} · {int(h['price_rub']):,}₽", callback_data=f"cfm_house:{hid}")])
    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="nav:back")])
    await render_view(cb, "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows), push_history=True)


@dp.callback_query(F.data.startswith("cfm_house:"))
async def cb_cfm_house(cb: CallbackQuery) -> None:
    await ack_now(cb)
    if not cb.from_user or not cb.data:
        return
    hid = cb.data.split(":", 1)[1]
    h = HOUSES.get(hid)
    if not h:
        return
    tok = _make_confirm_token(cb.from_user.id, "buy_house", {"hid": hid})
    await render_view(cb, f"Купить <b>{h['class_name']}</b> за <b>{int(h['price_rub']):,} ₽</b>?\n{h['desc']}", _confirm_kb(tok), push_history=True)


@dp.callback_query(F.data == "s_rub:cases")
async def cb_s_rub_cases(cb: CallbackQuery) -> None:
    await ack_now(cb)
    rows = [
        [InlineKeyboardButton(text=f"{CASES_CONFIG[cid]['emoji']} {CASES_CONFIG[cid]['name']} · {CASES_CONFIG[cid]['price']:,.0f}₽", callback_data=f"s_case:{cid}")]
        for cid in ("case_car_common", "case_house_common")
    ]
    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="nav:back")])
    await render_view(cb, "📦 <b>Обычные кейсы за рубли</b>\nВыберите кейс:", InlineKeyboardMarkup(inline_keyboard=rows), push_history=True)


# ================= МАРКЕТ, АРЕНДА И СКУПЩИК =================

def _market_hub_view() -> Tuple[str, InlineKeyboardMarkup]:
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🛍 Рынок", callback_data="mkt:root")],
            [
                InlineKeyboardButton(text="⏳ Аренда", callback_data="rent:root"),
                InlineKeyboardButton(text="💰 Скупщик", callback_data="buyer:root"),
            ],
        ]
    )
    return (
        "🛍 <b>Маркет</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "Выберите подраздел:\n"
        "• «🛍 Рынок» — лоты игроков\n"
        "• «⏳ Аренда» — аренда крафт-вещей\n"
        "• «💰 Скупщик» — сдача ресурсов",
        kb,
    )


@dp.message(F.text == "🛍 Маркет")
async def menu_market(message: Message, state: FSMContext) -> None:
    await state.clear()
    if not message.from_user:
        return
    await _fast_get_user(message.from_user.id, message.from_user.username or "", message.from_user.full_name or "Игрок")
    text, kb = _market_hub_view()
    await render_view(message, text, kb, reset_history=True)


async def _build_market_lots_view(user_id: int, filt: str = "all", only_mine: bool = False) -> Tuple[str, InlineKeyboardMarkup]:
    pool = await db.get_pool()
    async with pool.acquire() as conn:
        if only_mine:
            lots = await conn.fetch("SELECT * FROM market_listings WHERE seller_id = $1 ORDER BY listing_id DESC LIMIT 12", user_id)
        elif filt == "all":
            lots = await conn.fetch("SELECT * FROM market_listings ORDER BY listing_id DESC LIMIT 12")
        else:
            lots = await conn.fetch("SELECT * FROM market_listings WHERE category = $1 ORDER BY listing_id DESC LIMIT 12", filt)

    title = "📦 <b>Мои лоты</b>" if only_mine else f"🛍 <b>Рынок</b> (фильтр: <b>{filt}</b> · комиссия <b>{int(MARKET_FEE_RATE*100)}%</b>)"
    lines = [title, "━━━━━━━━━━━━━━━━━━━━\n"]
    rows: List[List[InlineKeyboardButton]] = []
    if not lots:
        lines.append("Лотов пока нет.")
    for lot in lots:
        lines.append(f"• <b>#{lot['listing_id']}</b> {lot['item_name']} (x{lot['qty']}) — <b>{float(lot['price_rub']):,.0f} ₽</b>")
        if only_mine:
            rows.append([InlineKeyboardButton(text=f"❌ Снять #{lot['listing_id']}", callback_data=f"mkt:cancel:{lot['listing_id']}")])
        elif int(lot["seller_id"]) != user_id:
            rows.append([InlineKeyboardButton(text=f"🛒 Купить #{lot['listing_id']} · {float(lot['price_rub']):,.0f}₽", callback_data=f"mkt:buy:{lot['listing_id']}")])

    rows.append([
        InlineKeyboardButton(text="Все", callback_data="mkt:f:all"),
        InlineKeyboardButton(text="🏠 Дома", callback_data="mkt:f:house"),
        InlineKeyboardButton(text="🚗 Авто", callback_data="mkt:f:car"),
    ])
    rows.append([
        InlineKeyboardButton(text="🔨 Крафт", callback_data="mkt:f:craft"),
        InlineKeyboardButton(text="📦 Ресурсы", callback_data="mkt:f:res"),
    ])
    rows.append([
        InlineKeyboardButton(text="📋 Мои лоты", callback_data="mkt:mine"),
        InlineKeyboardButton(text="➕ Продать", callback_data="mkt:sell_cat"),
    ])
    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="nav:back")])
    return "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows)


@dp.callback_query(F.data == "mkt:root")
async def cb_mkt_root(cb: CallbackQuery) -> None:
    await ack_now(cb)
    if not cb.from_user:
        return
    text, kb = await _build_market_lots_view(cb.from_user.id, filt="all", only_mine=False)
    await render_view(cb, text, kb, push_history=True)


@dp.callback_query(F.data.startswith("mkt:f:"))
async def cb_mkt_filter(cb: CallbackQuery) -> None:
    await ack_now(cb)
    if not cb.from_user or not cb.data:
        return
    filt = cb.data.split(":", 2)[2]
    text, kb = await _build_market_lots_view(cb.from_user.id, filt=filt, only_mine=False)
    await render_view(cb, text, kb, push_history=False)


@dp.callback_query(F.data == "mkt:mine")
async def cb_mkt_mine(cb: CallbackQuery) -> None:
    await ack_now(cb)
    if not cb.from_user:
        return
    text, kb = await _build_market_lots_view(cb.from_user.id, only_mine=True)
    await render_view(cb, text, kb, push_history=True)


@dp.callback_query(F.data.startswith("mkt:cancel:"))
async def cb_mkt_cancel(cb: CallbackQuery) -> None:
    await ack_now(cb)
    if not cb.from_user or not cb.data:
        return
    lid = int(cb.data.split(":", 2)[2])
    _, msg = await db.cancel_market_listing(cb.from_user.id, lid)
    _invalidate_user_cache(cb.from_user.id)
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="nav:back")]])
    await render_view(cb, msg, kb, push_history=False)


@dp.callback_query(F.data.startswith("mkt:buy:"))
async def cb_mkt_buy(cb: CallbackQuery) -> None:
    await ack_now(cb)
    if not cb.from_user or not cb.data:
        return
    lid = int(cb.data.split(":", 2)[2])
    _, msg = await db.buy_market_listing(cb.from_user.id, lid)
    _invalidate_user_cache(cb.from_user.id)
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="nav:back")]])
    await render_view(cb, msg, kb, push_history=False)


@dp.callback_query(F.data == "mkt:sell_cat")
async def cb_mkt_sell_cat(cb: CallbackQuery, state: FSMContext) -> None:
    await ack_now(cb)
    if not cb.from_user:
        return
    await state.clear()
    cnt = await db.count_user_market_lots(cb.from_user.id)
    if cnt >= MARKET_MAX_LOTS:
        await ack_now(cb, f"❌ Лимит лотов: {MARKET_MAX_LOTS}/{MARKET_MAX_LOTS}.", alert=True)
        return
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🏠 Дом", callback_data="mkt:list_cat:house")],
            [
                InlineKeyboardButton(text="🚗 Авто", callback_data="mkt:list_cat:car"),
                InlineKeyboardButton(text="🔨 Крафт", callback_data="mkt:list_cat:craft"),
                InlineKeyboardButton(text="📦 Ресурсы", callback_data="mkt:list_cat:res"),
            ],
            [InlineKeyboardButton(text="⬅️ Назад", callback_data="nav:back")],
        ]
    )
    await render_view(cb, f"➕ <b>Выставить на рынок</b> ({cnt}/{MARKET_MAX_LOTS} лотов)\nВыберите категорию:", kb, push_history=True)


@dp.callback_query(F.data.startswith("mkt:list_cat:"))
async def cb_mkt_list_cat(cb: CallbackQuery) -> None:
    await ack_now(cb)
    if not cb.from_user or not cb.data:
        return
    cat_kind = cb.data.split(":", 2)[2]
    user = await _fast_get_user(cb.from_user.id, cb.from_user.username or "", cb.from_user.full_name or "Игрок")
    rows: List[List[InlineKeyboardButton]] = []

    if cat_kind == "house":
        for hid, cnt in (user.get("houses") or {}).items():
            if hid in HOUSES and int(cnt) > 0:
                rows.append([InlineKeyboardButton(text=f"🏠 {HOUSES[hid]['class_name']} (x{cnt})", callback_data=f"mkt:pick:house:{hid}:{cnt}")])
    elif cat_kind == "car":
        for cid in (user.get("cars") or []):
            if cid in CARS:
                rows.append([InlineKeyboardButton(text=f"🚗 {CARS[cid]['name']}", callback_data=f"mkt:pick:car:{cid}:1")])
    elif cat_kind == "res":
        inv = user.get("inventory") or {}
        for rid, r in RESOURCES.items():
            if int(inv.get(rid, 0)) > 0:
                rows.append([InlineKeyboardButton(text=f"{r['name']} (x{inv[rid]})", callback_data=f"mkt:pick:res:{rid}:{inv[rid]}")])
    elif cat_kind == "craft":
        inv = user.get("inventory") or {}
        cat = get_all_items_catalog()
        for iid, cnt in inv.items():
            if int(cnt) > 0 and cat.get(iid, {}).get("kind") == "craft":
                rows.append([InlineKeyboardButton(text=f"🔨 {cat[iid]['name']} (x{cnt})", callback_data=f"mkt:pick:craft:{iid}:{cnt}")])

    if not rows:
        rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="nav:back")])
        await render_view(cb, "❌ В этой категории у вас пока нет предметов.", InlineKeyboardMarkup(inline_keyboard=rows), push_history=True)
        return
    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="nav:back")])
    await render_view(cb, "Выберите предмет:", InlineKeyboardMarkup(inline_keyboard=rows), push_history=True)


@dp.callback_query(F.data.startswith("mkt:pick:"))
async def cb_mkt_pick(cb: CallbackQuery, state: FSMContext) -> None:
    await ack_now(cb)
    if not cb.data:
        return
    _, _, cat_kind, item_id, max_s = cb.data.split(":", 4)
    max_cnt = int(max_s)
    await state.update_data(mkt_cat=cat_kind, mkt_item_id=item_id, mkt_max=max_cnt)
    if max_cnt <= 1:
        await state.update_data(mkt_qty=1)
        await state.set_state(GameStates.market_custom_price)
        kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="nav:back")]])
        await render_view(cb, "Введите цену в рублях (<b>₽</b>):", kb, push_history=True)
        return
    rows = [
        [
            InlineKeyboardButton(text="x1", callback_data="mkt:q:1"),
            InlineKeyboardButton(text=f"Все ({max_cnt})", callback_data=f"mkt:q:{max_cnt}"),
            InlineKeyboardButton(text="Своё", callback_data="mkt:q_custom"),
        ],
        [InlineKeyboardButton(text="⬅️ Назад", callback_data="nav:back")],
    ]
    await render_view(cb, f"Выберите количество (макс. <b>{max_cnt}</b>):", InlineKeyboardMarkup(inline_keyboard=rows), push_history=True)


@dp.callback_query(F.data.startswith("mkt:q:"))
async def cb_mkt_q(cb: CallbackQuery, state: FSMContext) -> None:
    await ack_now(cb)
    if not cb.data:
        return
    qty = int(cb.data.split(":", 2)[2])
    await state.update_data(mkt_qty=qty)
    await state.set_state(GameStates.market_custom_price)
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="nav:back")]])
    await render_view(cb, f"Количество: <b>{qty}</b>. Введите цену за лот в <b>₽</b>:", kb, push_history=True)


@dp.callback_query(F.data == "mkt:q_custom")
async def cb_mkt_q_custom(cb: CallbackQuery, state: FSMContext) -> None:
    await ack_now(cb)
    await state.set_state(GameStates.market_custom_qty)
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="nav:back")]])
    await render_view(cb, "Введите количество числом:", kb, push_history=True)


@dp.message(GameStates.market_custom_qty)
async def msg_mkt_custom_qty(message: Message, state: FSMContext) -> None:
    data = await state.get_data()
    max_cnt = int(data.get("mkt_max", 1))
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
    if not message.from_user:
        return
    try:
        price = float((message.text or "").replace(",", ".").strip())
    except Exception:
        await message.answer("Введите корректную цену.")
        return
    if price <= 0:
        await message.answer("Цена должна быть больше 0.")
        return
    data = await state.get_data()
    cat_kind = str(data.get("mkt_cat", ""))
    item_id = str(data.get("mkt_item_id", ""))
    qty = int(data.get("mkt_qty", 1))
    tok = _make_confirm_token(message.from_user.id, "mkt_create", {"cat": cat_kind, "item_id": item_id, "qty": qty, "price": price})
    await message.answer(
        f"Подтвердить выставление на рынок: кол-во <b>{qty}</b> за <b>{price:,.2f} ₽</b> (комиссия 5%)?",
        reply_markup=_confirm_kb(tok),
        parse_mode="HTML",
    )


@dp.callback_query(F.data == "buyer:root")
async def cb_buyer_root(cb: CallbackQuery) -> None:
    await ack_now(cb)
    if not cb.from_user:
        return
    user = await _fast_get_user(cb.from_user.id, cb.from_user.username or "", cb.from_user.full_name or "Игрок")
    inv = user.get("inventory") or {}
    lines = ["💰 <b>Скупщик ресурсов</b>", "━━━━━━━━━━━━━━━━━━━━\n"]
    rows: List[List[InlineKeyboardButton]] = []
    for rid, r in RESOURCES.items():
        cnt = int(inv.get(rid, 0))
        if cnt > 0:
            total = cnt * float(r["sell_rub"])
            lines.append(f"• {r['name']} x{cnt} — <b>{total:,.0f} ₽</b> ({float(r['sell_rub']):,.0f} ₽/шт.)")
            rows.append([InlineKeyboardButton(text=f"Сдать {r['name']} · {total:,.0f}₽", callback_data=f"buyer:ask:{rid}")])
    if not rows:
        lines.append("У вас нет ресурсов для сдачи.")
    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="nav:back")])
    await render_view(cb, "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows), push_history=True)


@dp.callback_query(F.data.startswith("buyer:ask:"))
async def cb_buyer_ask(cb: CallbackQuery) -> None:
    await ack_now(cb)
    if not cb.from_user or not cb.data:
        return
    rid = cb.data.split(":", 2)[2]
    r = RESOURCES.get(rid)
    user = await _fast_get_user(cb.from_user.id, cb.from_user.username or "", cb.from_user.full_name or "Игрок")
    cnt = int((user.get("inventory") or {}).get(rid, 0))
    if not r or cnt <= 0:
        return
    total = round(cnt * float(r["sell_rub"]), 2)
    tok = _make_confirm_token(cb.from_user.id, "buyer_sell", {"rid": rid})
    await render_view(cb, f"Продать {r['name']} x{cnt} скупщику за <b>{total:,.2f} ₽</b>?", _confirm_kb(tok), push_history=True)


@dp.callback_query(F.data == "rent:root")
async def cb_rent_root(cb: CallbackQuery, state: FSMContext) -> None:
    await ack_now(cb)
    await state.clear()
    pool = await db.get_pool()
    async with pool.acquire() as conn:
        open_rents = await conn.fetch("SELECT * FROM rentals WHERE status = 'open' ORDER BY rental_id DESC LIMIT 10")
    lines = [
        f"⏳ <b>Аренда крафт-предметов</b> (срок от <b>{RENTAL_MIN_HOURS}</b> до <b>{RENTAL_MAX_HOURS} ч.</b>)",
        "━━━━━━━━━━━━━━━━━━━━\n",
    ]
    rows: List[List[InlineKeyboardButton]] = []
    if not open_rents:
        lines.append("Свободных предложений нет.")
    for r in open_rents:
        total = float(r["price_per_hour_rub"]) * int(r["duration_hours"])
        lines.append(f"• <b>#{r['rental_id']}</b> {r['item_name']} — <b>{float(r['price_per_hour_rub']):,.0f} ₽/ч</b> × {r['duration_hours']} ч. (<b>{total:,.0f} ₽</b>)")
        rows.append([InlineKeyboardButton(text=f"Аренда #{r['rental_id']} · {total:,.0f}₽", callback_data=f"rent:take:{r['rental_id']}")])
    rows.append([InlineKeyboardButton(text="📤 Сдать", callback_data="rent:pick")])
    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="nav:back")])
    await render_view(cb, "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows), push_history=True)


@dp.callback_query(F.data.startswith("rent:take:"))
async def cb_rent_take(cb: CallbackQuery) -> None:
    await ack_now(cb)
    if not cb.from_user or not cb.data:
        return
    rid = int(cb.data.split(":", 2)[2])
    _, msg = await db.take_rental(cb.from_user.id, rid)
    _invalidate_user_cache(cb.from_user.id)
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="nav:back")]])
    await render_view(cb, msg, kb, push_history=False)


@dp.callback_query(F.data == "rent:pick")
async def cb_rent_pick(cb: CallbackQuery) -> None:
    await ack_now(cb)
    if not cb.from_user:
        return
    user = await _fast_get_user(cb.from_user.id, cb.from_user.username or "", cb.from_user.full_name or "Игрок")
    inv = user.get("inventory") or {}
    cat = get_all_items_catalog()
    rows: List[List[InlineKeyboardButton]] = []
    for iid, cnt in inv.items():
        if int(cnt) > 0 and cat.get(iid, {}).get("kind") == "craft":
            rows.append([InlineKeyboardButton(text=f"🔨 {cat[iid]['name']} (x{cnt})", callback_data=f"rent:item:{iid}")])
    if not rows:
        await ack_now(cb, "❌ У вас нет крафт-предметов.", alert=True)
        return
    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="nav:back")])
    await render_view(cb, "Выберите крафт-предмет для сдачи:", InlineKeyboardMarkup(inline_keyboard=rows), push_history=True)


@dp.callback_query(F.data.startswith("rent:item:"))
async def cb_rent_item(cb: CallbackQuery, state: FSMContext) -> None:
    await ack_now(cb)
    if not cb.data:
        return
    item_id = cb.data.split(":", 2)[2]
    await state.update_data(rent_item_id=item_id)
    await state.set_state(GameStates.rental_custom_price)
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="nav:back")]])
    await render_view(cb, "Введите цену аренды за <b>1 час</b> в рублях (<b>₽</b>):", kb, push_history=True)


@dp.message(GameStates.rental_custom_price)
async def msg_rent_price(message: Message, state: FSMContext) -> None:
    try:
        pph = float((message.text or "").replace(",", ".").strip())
    except Exception:
        await message.answer("Введите корректное число.")
        return
    if pph <= 0:
        await message.answer("Цена за час должна быть больше 0.")
        return
    await state.update_data(rent_pph=pph)
    await state.set_state(GameStates.rental_custom_hours)
    await message.answer(
        f"На сколько часов хотите выставить (от <b>{RENTAL_MIN_HOURS}</b> до <b>{RENTAL_MAX_HOURS}</b>)?",
        parse_mode="HTML",
    )


@dp.message(GameStates.rental_custom_hours)
async def msg_rent_hours(message: Message, state: FSMContext) -> None:
    if not message.from_user:
        return
    try:
        hrs = int((message.text or "").strip())
    except Exception:
        await message.answer("Введите целое число часов.")
        return
    if not (RENTAL_MIN_HOURS <= hrs <= RENTAL_MAX_HOURS):
        await message.answer(f"Срок должен быть от {RENTAL_MIN_HOURS} до {RENTAL_MAX_HOURS} часов.")
        return
    data = await state.get_data()
    item_id = str(data.get("rent_item_id", ""))
    pph = float(data.get("rent_pph", 0.0))
    total = round(pph * hrs, 2)
    tok = _make_confirm_token(message.from_user.id, "rent_create", {"item_id": item_id, "pph": pph, "hrs": hrs})
    await message.answer(
        f"Подтвердить сдачу в аренду на <b>{hrs} ч.</b> по <b>{pph:,.2f} ₽/ч</b> (итого <b>{total:,.2f} ₽</b>)?",
        reply_markup=_confirm_kb(tok),
        parse_mode="HTML",
    )


# ================= БИЗНЕСЫ =================

def _biz_store_view(user: Dict[str, Any]) -> Tuple[str, InlineKeyboardMarkup]:
    uid = int(user["user_id"])
    biz_map = user.get("businesses") or {}
    levels = user.get("biz_levels") or {}
    now = time.time()

    lines = [
        f"🏢 <b>Бизнесы</b> · Баланс: <b>{float(user['rub']):,.2f} ₽</b>",
        "━━━━━━━━━━━━━━━━━━━━",
        "Обычные бизнесы приносят фиксированную прибыль в день (окупаемость ~3 дня на 1 ур.).\n",
        "<b>Обычные бизнесы:</b>",
    ]
    rows: List[List[InlineKeyboardButton]] = []
    total_accrued = 0.0

    for bid in STOREFRONT_BIZ_IDS:
        b = BUSINESSES[bid]
        cnt = int(biz_map.get(bid, 0))
        lvl = max(1, int(levels.get(bid, 1)))
        daily = _calc_biz_daily_income(bid, lvl if cnt > 0 else 1, 1)
        lines.append(f"• {b['emoji']} <b>{b['name']}</b> — <b>{int(b['price_rub']):,} ₽</b> · доход <b>{daily:,.0f} ₽/день</b>")
        rows.append([InlineKeyboardButton(text=f"{b['emoji']} {b['name']} · {int(b['price_rub']):,}₽", callback_data=f"biz:ask_buy:{bid}")])

        if cnt > 0:
            st = _sync_biz_accrual(uid, bid, lvl, cnt, now)
            total_accrued = round(total_accrued + float(st.get("accrued") or 0.0), 2)

    if total_accrued > 0:
        rows.append([InlineKeyboardButton(text=f"💵 Забрать +{total_accrued:,.0f} ₽", callback_data="biz:collect_all")])

    rows.append([
        InlineKeyboardButton(text="⬆️ Улучшить", callback_data="biz:upg_menu"),
        InlineKeyboardButton(text="💎 Лимит-биз.", callback_data="biz:lim_menu"),
    ])
    return "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows)


@dp.message(F.text == "🏢 Бизнесы")
async def menu_biz(message: Message, state: FSMContext) -> None:
    await state.clear()
    if not message.from_user:
        return
    user = await _fast_get_user(message.from_user.id, message.from_user.username or "", message.from_user.full_name or "Игрок")
    text, kb = _biz_store_view(user)
    await render_view(message, text, kb, reset_history=True)


@dp.callback_query(F.data == "biz:collect_all")
async def cb_biz_collect_all(cb: CallbackQuery) -> None:
    await ack_now(cb)
    if not cb.from_user:
        return
    uid = cb.from_user.id
    async with _get_action_lock(uid):
        user = await _fast_get_user(uid, cb.from_user.username or "", cb.from_user.full_name or "Игрок", force_db=True)
        biz_map = user.get("businesses") or {}
        levels = user.get("biz_levels") or {}
        now = time.time()
        collected = 0.0
        for bid in STOREFRONT_BIZ_IDS:
            cnt = int(biz_map.get(bid, 0))
            if cnt <= 0:
                continue
            lvl = max(1, int(levels.get(bid, 1)))
            st = _sync_biz_accrual(uid, bid, lvl, cnt, now)
            collected = round(collected + float(st.get("accrued") or 0.0), 2)
            st["accrued"] = 0.0
            st["last_ts"] = now

        if collected <= 0:
            await ack_now(cb, "Пока нечего забирать.", alert=True)
            return

        await _save_user(
            uid,
            {
                "rub": round(float(user["rub"]) + collected, 2),
                "earned_rub": round(float(user["earned_rub"]) + collected, 2),
            },
        )
        fresh = await _fast_get_user(uid, cb.from_user.username or "", cb.from_user.full_name or "Игрок", force_db=True)
        text, kb = _biz_store_view(fresh)
        await render_view(cb, f"✅ Получена прибыль с бизнесов: <b>+{collected:,.2f} ₽</b>!\n\n" + text, kb, push_history=False)


@dp.callback_query(F.data.startswith("biz:ask_buy:"))
async def cb_biz_ask_buy(cb: CallbackQuery) -> None:
    await ack_now(cb)
    if not cb.from_user or not cb.data:
        return
    bid = cb.data.split(":", 2)[2]
    b = BUSINESSES.get(bid)
    if not b:
        return
    daily = _calc_biz_daily_income(bid, 1, 1)
    tok = _make_confirm_token(cb.from_user.id, "buy_biz", {"bid": bid})
    await render_view(
        cb,
        f"Купить {b['emoji']} <b>{b['name']}</b> за <b>{int(b['price_rub']):,} ₽</b>?\n"
        f"💵 Доход: <b>{daily:,.0f} ₽/день</b> (окупаемость ~3 дня на 1 ур.).",
        _confirm_kb(tok),
        push_history=True,
    )


@dp.callback_query(F.data == "biz:upg_menu")
async def cb_biz_upg_menu(cb: CallbackQuery) -> None:
    await ack_now(cb)
    if not cb.from_user:
        return
    user = await _fast_get_user(cb.from_user.id, cb.from_user.username or "", cb.from_user.full_name or "Игрок")
    biz_map = user.get("businesses") or {}
    levels = user.get("biz_levels") or {}
    lines = [f"⬆️ <b>Улучшение бизнесов</b> (макс. {MAX_BIZ_UPGRADE_LEVEL} ур.)", "━━━━━━━━━━━━━━━━━━━━\n"]
    rows: List[List[InlineKeyboardButton]] = []
    for bid, cnt in biz_map.items():
        if int(cnt) <= 0 or bid not in BUSINESSES:
            continue
        b = BUSINESSES[bid]
        lvl = max(1, min(MAX_BIZ_UPGRADE_LEVEL, int(levels.get(bid, 1))))
        cur_daily = _calc_biz_daily_income(bid, lvl, int(cnt))
        if lvl >= MAX_BIZ_UPGRADE_LEVEL:
            lines.append(f"• {b['emoji']} <b>{b['name']}</b> — <b>МАКС ({lvl} ур.)</b> · <b>{cur_daily:,.0f} ₽/день</b>")
        else:
            next_daily = _calc_biz_daily_income(bid, lvl + 1, int(cnt))
            chance, mult = BIZ_UPGRADE_RULES[lvl]
            cost = round(float(b["price_rub"]) * mult, 2)
            lines.append(
                f"• {b['emoji']} <b>{b['name']}</b> ({lvl}→{lvl+1} ур.) — <b>{cost:,.0f} ₽</b> · шанс <b>{chance:g}%</b> · доход {cur_daily:,.0f}→<b>{next_daily:,.0f} ₽/день</b>"
            )
            rows.append([InlineKeyboardButton(text=f"⬆️ {b['name']} · {cost:,.0f}₽", callback_data=f"biz:do_upg:{bid}")])
    if not rows:
        lines.append("Нет доступных бизнесов для улучшения.")
    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="nav:back")])
    await render_view(cb, "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows), push_history=True)


@dp.callback_query(F.data.startswith("biz:do_upg:"))
async def cb_biz_do_upg(cb: CallbackQuery) -> None:
    await ack_now(cb)
    if not cb.from_user or not cb.data:
        return
    bid = cb.data.split(":", 2)[2]
    b = BUSINESSES.get(bid)
    if not b:
        return
    uid = cb.from_user.id
    async with _get_action_lock(uid):
        user = await _fast_get_user(uid, cb.from_user.username or "", cb.from_user.full_name or "Игрок", force_db=True)
        cnt = int((user.get("businesses") or {}).get(bid, 0))
        if cnt <= 0:
            return
        levels = dict(user.get("biz_levels") or {})
        lvl = max(1, min(MAX_BIZ_UPGRADE_LEVEL, int(levels.get(bid, 1))))
        rule = BIZ_UPGRADE_RULES.get(lvl)
        if not rule:
            return
        chance, mult = rule
        cost = round(float(b["price_rub"]) * mult, 2)
        if float(user["rub"]) < cost:
            await ack_now(cb, f"❌ Нужно {cost:,.0f} ₽.", alert=True)
            return

        _sync_biz_accrual(uid, bid, lvl, cnt)
        new_rub = round(float(user["rub"]) - cost, 2)
        ok = random.uniform(0.0, 100.0) < chance
        if ok:
            levels[bid] = lvl + 1
            new_daily = _calc_biz_daily_income(bid, lvl + 1, cnt)
            await _save_user(uid, {"rub": new_rub, "biz_levels": levels})
            res_txt = f"🎉 Успех! <b>{b['name']}</b> прокачан до <b>{lvl + 1} ур.</b> · доход теперь <b>{new_daily:,.0f} ₽/день</b>."
        else:
            await _save_user(uid, {"rub": new_rub})
            res_txt = f"💥 Неудача! Уровень <b>{b['name']}</b> остался <b>{lvl}</b>."

    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="nav:back")]])
    await render_view(cb, res_txt, kb, push_history=False)


@dp.callback_query(F.data == "biz:lim_menu")
async def cb_biz_lim_menu(cb: CallbackQuery) -> None:
    await ack_now(cb)
    if not cb.from_user:
        return
    now = time.time()
    user = await _fast_get_user(cb.from_user.id, cb.from_user.username or "", cb.from_user.full_name or "Игрок")
    owned = user.get("businesses") or {}
    lines = [
        "💎 <b>Лимитированные бизнесы (1 шт./сервер)</b>",
        "Держатся у владельца <b>7 дней</b>, затем уходят на <b>аукцион на 2 дня</b> с возвратом <b>50%</b> ставки.\n",
    ]
    rows: List[List[InlineKeyboardButton]] = []
    for bid in LIMITED_BIZ_IDS:
        b = BUSINESSES.get(bid)
        if not b:
            continue
        start_p = LIMITED_BIZ_MIN_PRICES.get(bid, 6_000_000.0)
        owner_rec = LIMITED_BIZ_OWNERS.get(bid)
        if owner_rec and float(owner_rec.get("expires_at") or 0.0) > now:
            rem_d = max(1, int((float(owner_rec["expires_at"]) - now) // DAY_SEC) + 1)
            lines.append(f"• {b['emoji']} <b>{b['name']}</b> — занят (осталось ~<b>{rem_d} дн.</b>)")
        else:
            lines.append(f"• {b['emoji']} <b>{b['name']}</b> — старт <b>{start_p:,.0f} ₽</b> (на аукционе)")
        if int(owned.get(bid, 0)) > 0:
            rows.append([InlineKeyboardButton(text=f"💰 Казна: {b['name']}", callback_data=f"biz:claim:{bid}")])
    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="nav:back")])
    await render_view(cb, "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows), push_history=True)


@dp.callback_query(F.data.startswith("biz:claim:"))
async def cb_biz_claim(cb: CallbackQuery) -> None:
    await ack_now(cb)
    if not cb.from_user or not cb.data:
        return
    bid = cb.data.split(":", 2)[2]
    _, msg = await db.claim_biz_treasury(cb.from_user.id, bid)
    _invalidate_user_cache(cb.from_user.id)
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="nav:back")]])
    await render_view(cb, msg, kb, push_history=False)


# ================= БАНК И ПЕРЕВОДЫ ИГРОКАМ =================

async def _bank_view(user_id: int) -> Optional[Tuple[str, InlineKeyboardMarkup]]:
    periods, added = await db.accrue_bank_interest(user_id)
    user = await _fast_get_user(user_id, force_db=True)
    if not user:
        return None
    now = time.time()
    rem = max(0.0, BANK_PERIOD_SEC - ((now - float(user.get("last_bank_ts") or now)) % BANK_PERIOD_SEC))
    add_line = f"\n✨ Начислено процентов: <b>+{added:,.2f} ₽</b> (периодов: {periods})" if added > 0 else ""

    text = (
        f"🏦 <b>Банк</b>{add_line}\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"💵 Наличных: <b>{float(user['rub']):,.2f} ₽</b> · 💲 Долларов: <b>{float(user['usd']):,.2f} $</b>\n"
        f"🏛 На вкладе: <b>{float(user['bank_rub']):,.2f} ₽</b>\n"
        f"📈 Начисление: <b>+{int(BANK_INTEREST_RATE*100)}%</b> каждые 12ч (след. через <b>{format_duration(rem)}</b>)\n"
        f"📥 Комиссия пополнения: <b>{int(BANK_DEPOSIT_FEE*100)}%</b> · 📤 Снятия: <b>{int(BANK_WITHDRAW_FEE*100)}%</b> · 💸 Перевода: <b>{int(TRANSFER_FEE_RATE*100)}%</b>\n\n"
        f"Выберите действие ниже:"
    )
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="📥 Пополнить", callback_data="bank:dep"),
                InlineKeyboardButton(text="📤 Снять", callback_data="bank:wd"),
            ],
            [InlineKeyboardButton(text="💸 Перевод игроку", callback_data="xfer:curr")],
        ]
    )
    return text, kb


@dp.message(F.text == "🏦 Банк")
async def menu_bank(message: Message, state: FSMContext) -> None:
    await state.clear()
    if not message.from_user:
        return
    await _fast_get_user(message.from_user.id, message.from_user.username or "", message.from_user.full_name or "Игрок")
    payload = await _bank_view(message.from_user.id)
    if not payload:
        return
    text, kb = payload
    await render_view(message, text, kb, reset_history=True)


@dp.callback_query(F.data == "bank:dep")
async def cb_bank_dep(cb: CallbackQuery, state: FSMContext) -> None:
    await ack_now(cb)
    await state.set_state(GameStates.bank_deposit)
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="nav:back")]])
    await render_view(cb, f"📥 Введите сумму пополнения в <b>₽</b> (комиссия {int(BANK_DEPOSIT_FEE*100)}%):", kb, push_history=True)


@dp.message(GameStates.bank_deposit)
async def msg_bank_dep(message: Message, state: FSMContext) -> None:
    if not message.from_user:
        return
    try:
        amt = float((message.text or "").replace(",", ".").strip())
    except Exception:
        await message.answer("Введите корректное число.")
        return
    if amt <= 0:
        await message.answer("Сумма должна быть больше 0.")
        return
    async with _get_action_lock(message.from_user.id):
        await db.accrue_bank_interest(message.from_user.id)
        user = await _fast_get_user(message.from_user.id, message.from_user.username or "", message.from_user.full_name or "Игрок", force_db=True)
        if float(user["rub"]) < amt:
            await message.answer("Недостаточно наличных.")
            return
        fee = round(amt * BANK_DEPOSIT_FEE, 2)
        cred = round(amt - fee, 2)
        await _save_user(
            message.from_user.id,
            {
                "rub": round(float(user["rub"]) - amt, 2),
                "bank_rub": round(float(user["bank_rub"]) + cred, 2),
            },
        )
        asyncio.create_task(db.add_biz_treasury("biz_bank", fee))
    await state.clear()
    payload = await _bank_view(message.from_user.id)
    if not payload:
        return
    text, kb = payload
    await message.answer(f"✅ Зачислено на вклад: <b>+{cred:,.2f} ₽</b> (комиссия: {fee:,.2f} ₽).", parse_mode="HTML")
    await render_view(message, text, kb, reset_history=True)


@dp.callback_query(F.data == "bank:wd")
async def cb_bank_wd(cb: CallbackQuery, state: FSMContext) -> None:
    await ack_now(cb)
    await state.set_state(GameStates.bank_withdraw)
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="nav:back")]])
    await render_view(cb, f"📤 Введите сумму снятия в <b>₽</b> (комиссия {int(BANK_WITHDRAW_FEE*100)}%):", kb, push_history=True)


@dp.message(GameStates.bank_withdraw)
async def msg_bank_wd(message: Message, state: FSMContext) -> None:
    if not message.from_user:
        return
    try:
        amt = float((message.text or "").replace(",", ".").strip())
    except Exception:
        await message.answer("Введите корректное число.")
        return
    if amt <= 0:
        await message.answer("Сумма должна быть больше 0.")
        return
    async with _get_action_lock(message.from_user.id):
        await db.accrue_bank_interest(message.from_user.id)
        user = await _fast_get_user(message.from_user.id, message.from_user.username or "", message.from_user.full_name or "Игрок", force_db=True)
        if float(user["bank_rub"]) < amt:
            await message.answer("Недостаточно средств на вкладе.")
            return
        fee = round(amt * BANK_WITHDRAW_FEE, 2)
        rec = round(amt - fee, 2)
        await _save_user(
            message.from_user.id,
            {
                "bank_rub": round(float(user["bank_rub"]) - amt, 2),
                "rub": round(float(user["rub"]) + rec, 2),
            },
        )
        asyncio.create_task(db.add_biz_treasury("biz_bank", fee))
    await state.clear()
    payload = await _bank_view(message.from_user.id)
    if not payload:
        return
    text, kb = payload
    await message.answer(f"✅ Выдано наличными: <b>+{rec:,.2f} ₽</b> (комиссия: {fee:,.2f} ₽).", parse_mode="HTML")
    await render_view(message, text, kb, reset_history=True)


@dp.callback_query(F.data == "xfer:curr")
async def cb_xfer_curr(cb: CallbackQuery, state: FSMContext) -> None:
    await ack_now(cb)
    await state.clear()
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="₽ Рубли", callback_data="xfer:pick:RUB"),
                InlineKeyboardButton(text="$ Доллары", callback_data="xfer:pick:USD"),
            ],
            [InlineKeyboardButton(text="⬅️ Назад", callback_data="nav:back")],
        ]
    )
    await render_view(cb, f"💸 <b>Перевод игроку</b> (комиссия <b>{int(TRANSFER_FEE_RATE*100)}%</b>)\nВыберите валюту:", kb, push_history=True)


@dp.callback_query(F.data.startswith("xfer:pick:"))
async def cb_xfer_pick(cb: CallbackQuery, state: FSMContext) -> None:
    await ack_now(cb)
    if not cb.data:
        return
    curr = cb.data.split(":", 2)[2]
    if curr not in ("RUB", "USD"):
        return
    await state.update_data(xfer_curr=curr)
    await state.set_state(GameStates.transfer_target)
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="nav:back")]])
    await render_view(cb, "Введите числовой <b>Telegram ID</b> получателя:", kb, push_history=True)


@dp.message(GameStates.transfer_target)
async def msg_xfer_target(message: Message, state: FSMContext) -> None:
    if not message.from_user:
        return
    raw = (message.text or "").strip()
    if not raw.isdigit():
        await message.answer("Введите корректный числовой ID игрока.")
        return
    target_id = int(raw)
    if target_id == message.from_user.id:
        await message.answer("Нельзя перевести средства самому себе.")
        return
    target_user = await db.get_user(target_id)
    if not target_user:
        await message.answer("❌ Игрок с таким ID не найден в базе.")
        return
    await state.update_data(xfer_target_id=target_id, xfer_target_name=target_user.get("full_name") or str(target_id))
    await state.set_state(GameStates.transfer_amount)
    data = await state.get_data()
    sym = "₽" if data.get("xfer_curr") == "RUB" else "$"
    await message.answer(
        f"Получатель: <b>{target_user.get('full_name') or target_id}</b> (<code>{target_id}</code>).\n"
        f"Введите сумму перевода в <b>{sym}</b>:",
        parse_mode="HTML",
    )


@dp.message(GameStates.transfer_amount)
async def msg_xfer_amount(message: Message, state: FSMContext) -> None:
    if not message.from_user:
        return
    try:
        amt = round(float((message.text or "").replace(",", ".").strip()), 2)
    except Exception:
        await message.answer("Введите корректную сумму.")
        return
    if amt <= 0:
        await message.answer("Сумма должна быть больше 0.")
        return

    data = await state.get_data()
    curr = str(data.get("xfer_curr") or "RUB")
    target_id = int(data.get("xfer_target_id") or 0)
    target_name = str(data.get("xfer_target_name") or target_id)
    sym = "₽" if curr == "RUB" else "$"
    bal_field = "rub" if curr == "RUB" else "usd"
    sender_id = message.from_user.id

    async with _get_action_lock(sender_id):
        sender = await _fast_get_user(sender_id, message.from_user.username or "", message.from_user.full_name or "Игрок", force_db=True)
        if float(sender[bal_field]) < amt:
            await message.answer(f"❌ Недостаточно средств (баланс: <b>{float(sender[bal_field]):,.2f} {sym}</b>).", parse_mode="HTML")
            return
        receiver = await db.get_user(target_id)
        if not receiver:
            await message.answer("❌ Получатель не найден.")
            return

        fee = round(amt * TRANSFER_FEE_RATE, 2)
        credit = round(amt - fee, 2)
        if credit <= 0:
            await message.answer("❌ Сумма слишком мала после вычета комиссии.")
            return

        await _save_user(sender_id, {bal_field: round(float(sender[bal_field]) - amt, 2)})
        _invalidate_user_cache(target_id)
        await db.save_user_fields(target_id, {bal_field: round(float(receiver[bal_field]) + credit, 2)})

        if curr == "RUB":
            asyncio.create_task(db.add_biz_treasury("biz_bank", fee))

    await state.clear()
    await message.answer(
        f"✅ Перевод выполнен!\n"
        f"Получатель: <b>{target_name}</b> (<code>{target_id}</code>)\n"
        f"Зачислено: <b>+{credit:,.2f} {sym}</b> (комиссия 3%: <b>{fee:,.2f} {sym}</b>).",
        parse_mode="HTML",
    )
    if message.bot:
        try:
            await message.bot.send_message(
                target_id,
                f"💸 Вам поступил перевод <b>+{credit:,.2f} {sym}</b> от <b>{sender['full_name']}</b> (<code>{sender_id}</code>).",
                parse_mode="HTML",
            )
        except Exception:
            pass


# ================= КАЗИНО =================

def _card_pts(rank: str) -> int:
    if rank in ("J", "Q", "K"):
        return 10
    if rank == "A":
        return 11
    return int(rank)


def _hand_pts(cards: List[str]) -> int:
    pts = sum(_card_pts(c.split("_")[0]) for c in cards)
    aces = sum(1 for c in cards if c.startswith("A_"))
    while pts > 21 and aces > 0:
        pts -= 10
        aces -= 1
    return pts


def _draw_card() -> str:
    ranks = ["2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K", "A"]
    suits = ["♠️", "♥️", "♦️", "♣️"]
    return f"{random.choice(ranks)}_{random.choice(suits)}"


def _casino_root_view(user: Dict[str, Any]) -> Tuple[str, InlineKeyboardMarkup]:
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🃏 Блэкджек", callback_data="cas:bj")],
            [InlineKeyboardButton(text="🎲 Кости", callback_data="cas:dice")],
        ]
    )
    return (
        f"🎰 <b>Казино</b> · Баланс: <b>{float(user['rub']):,.2f} ₽</b>\n"
        f"Выберите режим: «🃏 Блэкджек» или «🎲 Кости».",
        kb,
    )


@dp.message(F.text == "🎰 Казино")
async def menu_casino(message: Message, state: FSMContext) -> None:
    await state.clear()
    if not message.from_user:
        return
    user = await _fast_get_user(message.from_user.id, message.from_user.username or "", message.from_user.full_name or "Игрок")
    text, kb = _casino_root_view(user)
    await render_view(message, text, kb, reset_history=True)


@dp.callback_query(F.data == "cas:bj")
async def cb_cas_bj(cb: CallbackQuery, state: FSMContext) -> None:
    await ack_now(cb)
    if not cb.from_user:
        return
    await state.clear()
    user = await _fast_get_user(cb.from_user.id, cb.from_user.username or "", cb.from_user.full_name or "Игрок")
    bal = float(user["rub"])
    a10 = round(bal * 0.10, 2)
    a25 = round(bal * 0.25, 2)
    a50 = round(bal * 0.50, 2)
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=f"10% · {a10:,.0f}₽", callback_data="bj:pct:10")],
            [InlineKeyboardButton(text=f"25% · {a25:,.0f}₽", callback_data="bj:pct:25")],
            [InlineKeyboardButton(text=f"50% · {a50:,.0f}₽", callback_data="bj:pct:50")],
            [InlineKeyboardButton(text="✍️ Своя", callback_data="bj:custom")],
            [InlineKeyboardButton(text="⬅️ Назад", callback_data="nav:back")],
        ]
    )
    await render_view(
        cb,
        f"🃏 <b>Блэкджек</b> · Баланс: <b>{bal:,.2f} ₽</b>\n"
        f"Выберите ставку:",
        kb,
        push_history=True,
    )


async def _start_bj(target: Message | CallbackQuery, uid: int, bet: float) -> None:
    async with _get_bj_lock(uid):
        user = await _fast_get_user(uid)
        if not user:
            return
        bal = float(user["rub"])
        bet = round(bet, 2)
        if bet <= 0 or bal < bet:
            await render_view(
                target,
                "❌ Недостаточно средств для ставки.",
                InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="nav:back")]]),
            )
            return
        await _save_user(uid, {"rub": round(bal - bet, 2)})
        p_cards = [_draw_card(), _draw_card()]
        d_cards = [_draw_card(), _draw_card()]
        ACTIVE_BJ[uid] = {"bet": bet, "p": p_cards, "d": d_cards}
        kb = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(text="➕ Взять", callback_data="bj:hit"),
                    InlineKeyboardButton(text="🛑 Пас", callback_data="bj:stand"),
                ]
            ]
        )
        p_disp = " ".join(c.split("_")[0] + c.split("_")[1] for c in p_cards)
        d0_disp = d_cards[0].split("_")[0] + d_cards[0].split("_")[1]
        await render_view(
            target,
            f"🃏 Ставка: <b>{bet:,.2f} ₽</b>\n"
            f"Дилер: <b>{d0_disp}</b> [🂠]\n"
            f"Ваши карты: <b>{p_disp}</b> (<b>{_hand_pts(p_cards)}</b>)",
            kb,
            push_history=False,
        )


@dp.callback_query(F.data.startswith("bj:pct:"))
async def cb_bj_pct(cb: CallbackQuery) -> None:
    await ack_now(cb)
    if not cb.from_user or not cb.data:
        return
    pct = int(cb.data.split(":", 2)[2])
    user = await _fast_get_user(cb.from_user.id, cb.from_user.username or "", cb.from_user.full_name or "Игрок")
    await _start_bj(cb, cb.from_user.id, round(float(user["rub"]) * pct / 100.0, 2))


@dp.callback_query(F.data == "bj:custom")
async def cb_bj_custom(cb: CallbackQuery, state: FSMContext) -> None:
    await ack_now(cb)
    await state.set_state(GameStates.bj_custom_bet)
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="nav:back")]])
    await render_view(cb, "✍️ Введите сумму ставки в <b>₽</b>:", kb, push_history=True)


@dp.message(GameStates.bj_custom_bet)
async def msg_bj_custom(message: Message, state: FSMContext) -> None:
    if not message.from_user:
        return
    try:
        bet = float((message.text or "").replace(",", ".").strip())
    except Exception:
        await message.answer("Введите корректное число.")
        return
    await state.clear()
    await _start_bj(message, message.from_user.id, bet)


async def _finish_bj(target: CallbackQuery, uid: int, sess: Dict[str, Any]) -> None:
    bet = float(sess["bet"])
    p_cards: List[str] = list(sess["p"])
    d_cards: List[str] = list(sess["d"])
    while _hand_pts(d_cards) < 17:
        d_cards.append(_draw_card())
    p_pts, d_pts = _hand_pts(p_cards), _hand_pts(d_cards)
    user = await _fast_get_user(uid)
    if not user:
        return
    bal = float(user["rub"])

    if p_pts > 21:
        cut = round(bet * BJ_LOSS_TREASURY_RATE, 2)
        asyncio.create_task(db.add_biz_treasury("biz_casino", cut))
        out = f"💥 Перебор (<b>{p_pts}</b>). Проигрыш <b>{bet:,.2f} ₽</b> (в казну 10%: {cut:,.2f} ₽)."
        new_bal = bal
    elif d_pts > 21 or p_pts > d_pts:
        gross_win = bet
        cut = round(gross_win * BJ_WIN_TREASURY_RATE, 2)
        net_win = round(gross_win - cut, 2)
        new_bal = round(bal + bet + net_win, 2)
        asyncio.create_task(db.add_biz_treasury("biz_casino", cut))
        asyncio.create_task(db.add_earned_rub(uid, net_win))
        out = f"🏆 Победа! (<b>{p_pts}</b> против <b>{d_pts}</b>). Выигрыш: <b>+{net_win:,.2f} ₽</b> (в казну 5%: {cut:,.2f} ₽)."
    elif p_pts == d_pts:
        new_bal = round(bal + bet, 2)
        out = f"🤝 Ничья (<b>{p_pts} : {d_pts}</b>). Ставка <b>{bet:,.2f} ₽</b> возвращена полностью."
    else:
        cut = round(bet * BJ_LOSS_TREASURY_RATE, 2)
        asyncio.create_task(db.add_biz_treasury("biz_casino", cut))
        out = f"😔 Дилер сильнее (<b>{d_pts}</b> против <b>{p_pts}</b>). Проигрыш <b>{bet:,.2f} ₽</b> (в казну 10%: {cut:,.2f} ₽)."
        new_bal = bal

    await _save_user(uid, {"rub": new_bal})
    p_disp = " ".join(c.split("_")[0] + c.split("_")[1] for c in p_cards)
    d_disp = " ".join(c.split("_")[0] + c.split("_")[1] for c in d_cards)
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="nav:back")]])
    await render_view(
        target,
        f"🃏 <b>Итог:</b>\nВаши: <b>{p_disp}</b> (<b>{p_pts}</b>) · Дилер: <b>{d_disp}</b> (<b>{d_pts}</b>)\n\n{out}",
        kb,
        push_history=False,
    )


@dp.callback_query(F.data == "bj:hit")
async def cb_bj_hit(cb: CallbackQuery) -> None:
    await ack_now(cb)
    if not cb.from_user:
        return
    uid = cb.from_user.id
    async with _get_bj_lock(uid):
        sess = ACTIVE_BJ.get(uid)
        if not sess:
            return
        sess["p"].append(_draw_card())
        if _hand_pts(sess["p"]) >= 21:
            ACTIVE_BJ.pop(uid, None)
            await _finish_bj(cb, uid, sess)
            return
        kb = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(text="➕ Взять", callback_data="bj:hit"),
                    InlineKeyboardButton(text="🛑 Пас", callback_data="bj:stand"),
                ]
            ]
        )
        p_disp = " ".join(c.split("_")[0] + c.split("_")[1] for c in sess["p"])
        d0_disp = sess["d"][0].split("_")[0] + sess["d"][0].split("_")[1]
        await render_view(
            cb,
            f"🃏 Ставка: <b>{float(sess['bet']):,.2f} ₽</b>\nДилер: <b>{d0_disp}</b> [🂠]\nВаши карты: <b>{p_disp}</b> (<b>{_hand_pts(sess['p'])}</b>)",
            kb,
            push_history=False,
        )


@dp.callback_query(F.data == "bj:stand")
async def cb_bj_stand(cb: CallbackQuery) -> None:
    await ack_now(cb)
    if not cb.from_user:
        return
    uid = cb.from_user.id
    async with _get_bj_lock(uid):
        sess = ACTIVE_BJ.pop(uid, None)
        if not sess:
            return
        await _finish_bj(cb, uid, sess)


def _get_open_dice_rooms_mem() -> List[Dict[str, Any]]:
    return [r for r in DICE_ROOMS_MEM.values() if r.get("status") == "open"]


async def _collect_open_dice_rooms() -> List[Dict[str, Any]]:
    rooms_list: List[Dict[str, Any]] = []
    try:
        pool = await db.get_pool()
        async with pool.acquire() as conn:
            db_rooms = await conn.fetch("SELECT * FROM dice_rooms WHERE status = 'open' ORDER BY room_id DESC LIMIT 10")
        for r in db_rooms:
            raw_p = r["players_json"] or "[]"
            players = json.loads(raw_p) if isinstance(raw_p, str) else list(raw_p)
            rooms_list.append({
                "room_id": int(r["room_id"]),
                "creator_id": int(r["creator_id"]),
                "bet_rub": float(r["bet_rub"]),
                "max_seats": int(r["max_seats"]),
                "players": [int(x) for x in players],
            })
    except Exception as e:
        logger.warning("Failed to fetch dice rooms: %s", e)

    existing_ids = {x["room_id"] for x in rooms_list}
    for r in _get_open_dice_rooms_mem():
        if int(r["room_id"]) not in existing_ids:
            rooms_list.append(r)
    return rooms_list


def _user_already_has_open_dice_room(user_id: int, rooms_list: List[Dict[str, Any]]) -> bool:
    return any(int(r.get("creator_id") or 0) == int(user_id) for r in rooms_list)


async def _build_dice_rooms_view(user_id: int, highlight_room_id: Optional[int] = None) -> Tuple[str, InlineKeyboardMarkup]:
    rooms_list = await _collect_open_dice_rooms()
    has_own_room = _user_already_has_open_dice_room(user_id, rooms_list)

    header = f"🎲 <b>Кости</b> (казну: <b>{int(DICE_TREASURY_RATE*100)}%</b>)"
    if highlight_room_id:
        header += f"\n🔄 Комната <b>#{highlight_room_id}</b> обновлена:"
    lines = [header, "━━━━━━━━━━━━━━━━━━━━\n"]
    rows: List[List[InlineKeyboardButton]] = []

    if not rooms_list:
        lines.append("Открытых комнат пока нет.")
    for r in rooms_list[:10]:
        rid = int(r["room_id"])
        bet_v = float(r["bet_rub"])
        max_s = int(r["max_seats"])
        players = list(r.get("players") or [])
        is_creator = int(r["creator_id"]) == user_id
        tag = " (ваша)" if is_creator else ""
        lines.append(f"• Комната <b>#{rid}</b>{tag} — <b>{bet_v:,.0f} ₽</b> · игроков: <b>{len(players)}/{max_s}</b>")

        if user_id not in players and len(players) < max_s:
            rows.append([InlineKeyboardButton(text=f"Войти #{rid} · {bet_v:,.0f}₽", callback_data=f"dice:join:{rid}")])
        if is_creator:
            action_row = [InlineKeyboardButton(text="🔄 Обновить", callback_data=f"dice:refresh:{rid}")]
            if len(players) >= 2:
                action_row.append(InlineKeyboardButton(text=f"▶️ Старт #{rid}", callback_data=f"dice:start:{rid}"))
            rows.append(action_row)

    if not has_own_room:
        rows.append([InlineKeyboardButton(text="➕ Создать комнату", callback_data="dice:create")])
    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="nav:back")])
    return "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows)


@dp.callback_query(F.data == "cas:dice")
async def cb_cas_dice(cb: CallbackQuery) -> None:
    await ack_now(cb)
    if not cb.from_user:
        return
    text, kb = await _build_dice_rooms_view(cb.from_user.id)
    await render_view(cb, text, kb, push_history=True)


@dp.callback_query(F.data.startswith("dice:refresh:"))
async def cb_dice_refresh(cb: CallbackQuery) -> None:
    await ack_now(cb, "Обновлено")
    if not cb.from_user or not cb.data:
        return
    rid = int(cb.data.split(":", 2)[2])
    text, kb = await _build_dice_rooms_view(cb.from_user.id, highlight_room_id=rid)
    await render_view(cb, text, kb, push_history=False)


@dp.callback_query(F.data == "dice:create")
async def cb_dice_create(cb: CallbackQuery, state: FSMContext) -> None:
    await ack_now(cb)
    if not cb.from_user:
        return
    rooms_list = await _collect_open_dice_rooms()
    if _user_already_has_open_dice_room(cb.from_user.id, rooms_list):
        text, kb = await _build_dice_rooms_view(cb.from_user.id)
        await render_view(cb, "⚠️ У вас уже есть созданная открытая комната. Вторую создать нельзя.\n\n" + text, kb, push_history=False)
        return
    await state.set_state(GameStates.dice_create_input)
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="nav:back")]])
    await render_view(cb, "Введите через пробел: <code>ставка_руб кол_во_игроков_2_5</code>\nПример: <code>5000 3</code>", kb, push_history=True)


@dp.message(GameStates.dice_create_input)
async def msg_dice_create(message: Message, state: FSMContext) -> None:
    global DICE_NEXT_ID
    if not message.from_user:
        return
    uid = message.from_user.id
    rooms_list = await _collect_open_dice_rooms()
    if _user_already_has_open_dice_room(uid, rooms_list):
        await state.clear()
        list_text, list_kb = await _build_dice_rooms_view(uid)
        await message.answer("⚠️ У вас уже есть созданная открытая комната. Вторую создать нельзя.", parse_mode="HTML")
        await render_view(message, list_text, list_kb, reset_history=True)
        return

    raw_txt = (message.text or "").replace(",", ".").strip()
    parts = raw_txt.split()
    if len(parts) != 2:
        await message.answer(
            "⚠️ Неверный формат. Введите через пробел: <code>ставка_руб кол_во_игроков_2_5</code>\nПример: <code>5000 3</code>",
            parse_mode="HTML",
        )
        return
    try:
        bet = float(parts[0])
        seats = int(float(parts[1]))
    except Exception:
        await message.answer("⚠️ Введите два числа через пробел, например: <code>5000 3</code>", parse_mode="HTML")
        return
    if bet <= 0 or not (2 <= seats <= 5):
        await message.answer("⚠️ Ставка должна быть больше 0, а игроков от 2 до 5 (например: <code>5000 3</code>).", parse_mode="HTML")
        return

    user = await _fast_get_user(uid, message.from_user.username or "", message.from_user.full_name or "Игрок")
    if float(user["rub"]) < bet:
        await message.answer(
            f"❌ Недостаточно рублей для создания комнаты: нужно <b>{bet:,.0f} ₽</b>, на балансе <b>{float(user['rub']):,.2f} ₽</b>.",
            parse_mode="HTML",
        )
        return

    created_ok = False
    out_text = ""
    try:
        res = await db.create_dice_room(uid, bet, seats)
        if isinstance(res, tuple):
            created_ok = bool(res[0])
            if len(res) >= 2 and res[1]:
                out_text = str(res[1])
    except Exception:
        created_ok = False

    if not created_ok:
        DICE_NEXT_ID += 1
        rid = DICE_NEXT_ID
        DICE_ROOMS_MEM[rid] = {
            "room_id": rid,
            "creator_id": uid,
            "bet_rub": bet,
            "max_seats": seats,
            "players": [uid],
            "status": "open",
        }
        await _save_user(uid, {"rub": round(float(user["rub"]) - bet, 2)})
        out_text = f"🎲 Комната <b>#{rid}</b> создана! Ставка: <b>{bet:,.0f} ₽</b>, мест: <b>1/{seats}</b>."
    else:
        _invalidate_user_cache(uid)

    await state.clear()
    await message.answer(out_text, parse_mode="HTML")
    list_text, list_kb = await _build_dice_rooms_view(uid)
    await render_view(message, list_text, list_kb, reset_history=True)


@dp.callback_query(F.data.startswith("dice:join:"))
async def cb_dice_join(cb: CallbackQuery) -> None:
    await ack_now(cb)
    if not cb.from_user or not cb.data or cb.bot is None:
        return
    rid = int(cb.data.split(":", 2)[2])
    uid = cb.from_user.id

    mem_room = DICE_ROOMS_MEM.get(rid)
    if mem_room and mem_room.get("status") == "open":
        players = list(mem_room.get("players") or [])
        bet_v = float(mem_room.get("bet_rub") or 0.0)
        max_s = int(mem_room.get("max_seats") or 2)
        if uid in players:
            await ack_now(cb, "Вы уже в комнате.", alert=True)
            return
        if len(players) >= max_s:
            await ack_now(cb, "Комната уже заполнена.", alert=True)
            return
        user = await _fast_get_user(uid, cb.from_user.username or "", cb.from_user.full_name or "Игрок")
        if float(user["rub"]) < bet_v:
            await ack_now(cb, f"❌ Нужно {bet_v:,.0f} ₽ для входа.", alert=True)
            return
        await _save_user(uid, {"rub": round(float(user["rub"]) - bet_v, 2)})
        players.append(uid)
        mem_room["players"] = players
        kb = InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="🔄 Обновить", callback_data=f"dice:refresh:{rid}")],
                [InlineKeyboardButton(text="⬅️ Назад", callback_data="nav:back")],
            ]
        )
        await render_view(cb, f"✅ Вы вошли в комнату <b>#{rid}</b> ({len(players)}/{max_s}).", kb, push_history=False)
        return

    _, msg, done = await db.join_dice_room(uid, rid)
    _invalidate_user_cache(uid)
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🔄 Обновить", callback_data=f"dice:refresh:{rid}")],
            [InlineKeyboardButton(text="⬅️ Назад", callback_data="nav:back")],
        ]
    )
    await render_view(cb, msg or "Вы вошли в комнату.", kb, push_history=False)
    if done:
        summary, pids = done
        for pid in pids:
            if pid != uid:
                try:
                    await cb.bot.send_message(pid, summary, parse_mode="HTML")
                except Exception:
                    pass


@dp.callback_query(F.data.startswith("dice:start:"))
async def cb_dice_start(cb: CallbackQuery) -> None:
    await ack_now(cb)
    if not cb.from_user or not cb.data or cb.bot is None:
        return
    rid = int(cb.data.split(":", 2)[2])
    uid = cb.from_user.id

    mem_room = DICE_ROOMS_MEM.get(rid)
    if mem_room and mem_room.get("status") == "open":
        players = list(mem_room.get("players") or [])
        if int(mem_room.get("creator_id") or 0) != uid or len(players) < 2:
            await ack_now(cb, "Нужно минимум 2 игрока для запуска.", alert=True)
            return
        mem_room["status"] = "finished"
        bet_v = float(mem_room.get("bet_rub") or 0.0)
        pot = bet_v * len(players)
        cut = round(pot * DICE_TREASURY_RATE, 2)
        prize = round(pot - cut, 2)
        rolls = {pid: random.randint(1, 6) + random.randint(1, 6) for pid in players}
        winner_id = max(players, key=lambda pid: rolls[pid])
        asyncio.create_task(db.add_biz_treasury("biz_casino", cut))
        w_user = await _fast_get_user(winner_id)
        await _save_user(winner_id, {"rub": round(float(w_user["rub"]) + prize, 2)})
        lines = [f"🎲 <b>Итоги комнаты #{rid}</b>", "━━━━━━━━━━━━━━━━━━━━"]
        for pid in players:
            u_info = await _fast_get_user(pid)
            mark = " 👑" if pid == winner_id else ""
            lines.append(f"• <b>{u_info['full_name']}</b>{mark} — выбросил <b>{rolls[pid]}</b>")
        lines.append(f"\n🏆 Победитель забирает <b>{prize:,.0f} ₽</b> (комиссия в казну: {cut:,.0f} ₽).")
        summary = "\n".join(lines)
        kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="nav:back")]])
        await render_view(cb, summary, kb, push_history=False)
        for pid in players:
            if pid != uid:
                try:
                    await cb.bot.send_message(pid, summary, parse_mode="HTML")
                except Exception:
                    pass
        return

    ok, msg, pids = await db.finish_dice_room(rid, uid)
    for pid in pids:
        _invalidate_user_cache(pid)
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="nav:back")]])
    await render_view(cb, msg or "Игра в кости завершена.", kb, push_history=False)
    if ok:
        for pid in pids:
            if pid != uid:
                try:
                    await cb.bot.send_message(pid, msg, parse_mode="HTML")
                except Exception:
                    pass


# ================= АУКЦИОН И ЦИКЛ ЛИМИТ-БИЗНЕСОВ (7 ДНЕЙ -> 2 ДНЯ АУКЦИОН -> 50% ВОЗВРАТ) =================

async def _process_limited_biz_lifecycle(bot: Optional[Bot] = None) -> None:
    now = time.time()
    for bid, rec in list(LIMITED_BIZ_OWNERS.items()):
        exp_ts = float(rec.get("expires_at") or 0.0)
        if exp_ts <= 0 or exp_ts > now:
            continue
        owner_id = int(rec.get("user_id") or 0)
        paid_amt = float(rec.get("bid_paid") or 0.0)
        refund_amt = round(paid_amt * LIMITED_BIZ_REFUND_RATE, 2)
        LIMITED_BIZ_OWNERS.pop(bid, None)

        if owner_id > 0:
            u = await _fast_get_user(owner_id, force_db=True)
            biz_map = dict(u.get("businesses") or {})
            cur_cnt = int(biz_map.get(bid, 0))
            if cur_cnt > 1:
                biz_map[bid] = cur_cnt - 1
            else:
                biz_map.pop(bid, None)
            await _save_user(
                owner_id,
                {
                    "businesses": biz_map,
                    "rub": round(float(u.get("rub") or 0.0) + refund_amt, 2),
                },
            )
            b_name = BUSINESSES.get(bid, {}).get("name", bid)
            if bot:
                try:
                    await bot.send_message(
                        owner_id,
                        f"⏳ Прошло 7 дней владения лимитированным бизнесом <b>{b_name}</b>.\n"
                        f"Бизнес отправлен на аукцион на <b>2 дня</b>, вам возвращено <b>50%</b> от ставки: <b>+{refund_amt:,.0f} ₽</b>.",
                        parse_mode="HTML",
                    )
                except Exception:
                    pass


async def _sync_limited_biz_auction_lots() -> List[Dict[str, Any]]:
    now = time.time()
    ends_at = now + LIMITED_BIZ_AUCTION_SEC
    busy_ids: set[str] = {
        bid for bid, rec in LIMITED_BIZ_OWNERS.items() if float(rec.get("expires_at") or 0.0) > now
    }

    db_active_biz: set[str] = set()
    try:
        pool = await db.get_pool()
        async with pool.acquire() as conn:
            rows = await conn.fetch("SELECT item_id FROM auctions WHERE status = 'active' AND item_type = 'biz'")
            for r in rows:
                db_active_biz.add(str(r["item_id"]))
    except Exception:
        pass

    for idx, bid in enumerate(LIMITED_BIZ_IDS, start=1):
        b = BUSINESSES.get(bid)
        if not b or bid in busy_ids or bid in db_active_biz:
            continue
        min_p = float(LIMITED_BIZ_MIN_PRICES.get(bid, 6_000_000.0))
        mem_id = 5000 + idx
        if mem_id not in AUCTION_MEM:
            AUCTION_MEM[mem_id] = {
                "auction_id": mem_id,
                "seller_id": 0,
                "category": "biz",
                "item_id": bid,
                "item_name": f"{b['emoji']} {b['name']}",
                "currency": "RUB",
                "min_price": min_p,
                "current_bid": 0.0,
                "highest_bidder_id": None,
                "ends_at": ends_at,
                "status": "active",
            }
        else:
            AUCTION_MEM[mem_id]["min_price"] = min_p

    return [
        AUCTION_MEM[5000 + idx]
        for idx, bid in enumerate(LIMITED_BIZ_IDS, start=1)
        if (5000 + idx) in AUCTION_MEM and AUCTION_MEM[5000 + idx].get("status") == "active" and bid not in busy_ids
    ]


async def _get_all_active_auctions() -> List[Dict[str, Any]]:
    lim_lots = await _sync_limited_biz_auction_lots()
    other_lots: List[Dict[str, Any]] = []
    try:
        pool = await db.get_pool()
        async with pool.acquire() as conn:
            db_lots = await conn.fetch("SELECT * FROM auctions WHERE status = 'active' ORDER BY auction_id ASC LIMIT 15")
        for a in db_lots:
            item_id = str(a["item_id"])
            item_type = str(a["item_type"] or "craft")
            min_p = float(a["min_price"] or 0.0)
            if item_type == "biz" and item_id in LIMITED_BIZ_MIN_PRICES:
                min_p = max(min_p, float(LIMITED_BIZ_MIN_PRICES[item_id]))
            other_lots.append({
                "auction_id": int(a["auction_id"]),
                "seller_id": int(a["seller_id"]),
                "category": item_type,
                "item_id": item_id,
                "item_name": str(a["item_name"]),
                "currency": str(a["currency"] or "RUB"),
                "min_price": min_p,
                "current_bid": float(a["current_bid"] or 0.0),
                "highest_bidder_id": a["highest_bidder_id"],
                "ends_at": float(a["ends_at"] or (time.time() + LIMITED_BIZ_AUCTION_SEC)),
                "status": str(a["status"]),
            })
    except Exception as e:
        logger.warning("Failed to fetch auctions: %s", e)

    merged = lim_lots + [x for x in other_lots if x["item_id"] not in LIMITED_BIZ_MIN_PRICES]
    return merged


async def _auction_root_view() -> Tuple[str, InlineKeyboardMarkup]:
    now = time.time()
    lots = await _get_all_active_auctions()

    lines = [
        "🏛 <b>Аукцион (2 дня · мин. перебив +10%)</b>",
        "━━━━━━━━━━━━━━━━━━━━",
        "• Лимит-бизнесы: держатся <b>7 дней</b>, затем на <b>2 дня</b> в аукцион + возврат <b>50%</b> ставки.\n",
    ]
    if not lots:
        lines.append("Активных лотов пока нет.")
    for a in lots[:12]:
        sym = "₽" if a["currency"] == "RUB" else "$"
        cur_b = float(a["current_bid"] or 0.0)
        base_p = float(a["min_price"] or 0.0)
        rem_h = format_hours_only(float(a["ends_at"]) - now)
        lines.append(
            f"• <b>#{a['auction_id']}</b> {a['item_name']} — ставка <b>{cur_b:,.0f} {sym}</b> (мин. <b>{base_p:,.0f} {sym}</b>) · осталось <b>{rem_h}</b>"
        )

    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="💸 Ставка", callback_data="auc:bid_pick"),
                InlineKeyboardButton(text="📤 Выставить", callback_data="auc:create_type"),
            ],
        ]
    )
    return "\n".join(lines), kb


@dp.message(F.text == "🏛 Аукцион")
async def menu_auction(message: Message, state: FSMContext) -> None:
    await state.clear()
    if not message.from_user:
        return
    await _fast_get_user(message.from_user.id, message.from_user.username or "", message.from_user.full_name or "Игрок")
    text, kb = await _auction_root_view()
    await render_view(message, text, kb, reset_history=True)


@dp.callback_query(F.data == "auc:bid_pick")
async def cb_auc_bid_pick(cb: CallbackQuery, state: FSMContext) -> None:
    await ack_now(cb)
    await state.clear()
    lots = await _get_all_active_auctions()
    rows: List[List[InlineKeyboardButton]] = []
    for a in lots[:10]:
        sym = "₽" if a["currency"] == "RUB" else "$"
        cur_b = float(a["current_bid"] or 0.0)
        req_b = float(a["min_price"]) if cur_b <= 0 else round(cur_b * AUCTION_MIN_OUTBID_MULT, 2)
        rows.append([InlineKeyboardButton(text=f"#{a['auction_id']} · от {req_b:,.0f}{sym}", callback_data=f"auc:lot:{a['auction_id']}")])
    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="nav:back")])
    await render_view(cb, "Выберите лот:", InlineKeyboardMarkup(inline_keyboard=rows), push_history=True)


@dp.callback_query(F.data.startswith("auc:lot:"))
async def cb_auc_lot(cb: CallbackQuery, state: FSMContext) -> None:
    await ack_now(cb)
    if not cb.data:
        return
    aid = int(cb.data.split(":", 2)[2])
    lots = await _get_all_active_auctions()
    auc = next((x for x in lots if int(x["auction_id"]) == aid), None)
    if not auc:
        return
    sym = "₽" if auc["currency"] == "RUB" else "$"
    cur_b = float(auc["current_bid"] or 0.0)
    req_b = float(auc["min_price"]) if cur_b <= 0 else round(cur_b * AUCTION_MIN_OUTBID_MULT, 2)
    b20 = round(req_b * 1.20, 2)
    await state.update_data(auc_id=aid)
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text=f"Мин. {req_b:,.0f}{sym}", callback_data=f"auc:set:{aid}:{req_b}"),
                InlineKeyboardButton(text=f"{b20:,.0f}{sym}", callback_data=f"auc:set:{aid}:{b20}"),
            ],
            [InlineKeyboardButton(text="✍️ Своя", callback_data=f"auc:custom:{aid}")],
            [InlineKeyboardButton(text="⬅️ Назад", callback_data="nav:back")],
        ]
    )
    await render_view(cb, f"Лот <b>#{aid}</b> — <b>{auc['item_name']}</b>\nМин. ставка сейчас: <b>{req_b:,.2f} {sym}</b>", kb, push_history=True)


async def _apply_bid_logic(
    bot: Optional[Bot],
    uid: int,
    username: str,
    full_name: str,
    aid: int,
    amt: float,
) -> Tuple[bool, str]:
    mem_auc = AUCTION_MEM.get(aid)
    if mem_auc and mem_auc.get("status") == "active":
        cur_b = float(mem_auc.get("current_bid") or 0.0)
        req_b = float(mem_auc.get("min_price") or 0.0) if cur_b <= 0 else round(cur_b * AUCTION_MIN_OUTBID_MULT, 2)
        if amt < req_b:
            return False, f"❌ Ставка должна быть не меньше {req_b:,.0f} ₽."
        user = await _fast_get_user(uid, username, full_name, force_db=True)
        if float(user["rub"]) < amt:
            return False, "❌ Недостаточно рублей для ставки."
        prev_id = mem_auc.get("highest_bidder_id")
        if prev_id and int(prev_id) != uid:
            prev_u = await _fast_get_user(int(prev_id), force_db=True)
            await _save_user(int(prev_id), {"rub": round(float(prev_u["rub"]) + cur_b, 2)})
        await _save_user(uid, {"rub": round(float(user["rub"]) - amt, 2)})
        mem_auc["current_bid"] = amt
        mem_auc["highest_bidder_id"] = uid

        bid_item_id = str(mem_auc.get("item_id") or "")
        if bid_item_id in LIMITED_BIZ_IDS:
            fresh_u = await _fast_get_user(uid, force_db=True)
            biz_map = dict(fresh_u.get("businesses") or {})
            biz_map[bid_item_id] = int(biz_map.get(bid_item_id, 0)) + 1
            levels = dict(fresh_u.get("biz_levels") or {})
            levels.setdefault(bid_item_id, 1)
            await _save_user(uid, {"businesses": biz_map, "biz_levels": levels})
            LIMITED_BIZ_OWNERS[bid_item_id] = {
                "user_id": uid,
                "bid_paid": amt,
                "expires_at": time.time() + LIMITED_BIZ_HOLD_SEC,
            }
            mem_auc["status"] = "sold"

        if prev_id and int(prev_id) != uid and bot:
            try:
                await bot.send_message(int(prev_id), f"🔥 Вашу ставку по лоту <b>#{aid}</b> перебили на <b>{amt:,.0f} ₽</b>!", parse_mode="HTML")
            except Exception:
                pass
        return True, f"✅ Ставка <b>{amt:,.0f} ₽</b> принята по лоту <b>#{aid}</b> ({mem_auc['item_name']})!"

    ok, msg, seller_id, prev_id = await db.place_auction_bid(uid, aid, amt)
    _invalidate_user_cache(uid)
    if prev_id:
        _invalidate_user_cache(int(prev_id))
    if ok and bot:
        for pid in (seller_id, prev_id):
            if pid and pid != uid:
                try:
                    await bot.send_message(pid, f"🔥 По лоту <b>#{aid}</b> сделана новая ставка <b>{amt:,.2f}</b>!", parse_mode="HTML")
                except Exception:
                    pass
    return ok, msg


@dp.callback_query(F.data.startswith("auc:set:"))
async def cb_auc_set(cb: CallbackQuery, state: FSMContext) -> None:
    await ack_now(cb)
    if not cb.from_user or not cb.data:
        return
    _, _, aid_s, amt_s = cb.data.split(":")
    aid, amt = int(aid_s), float(amt_s)
    uid = cb.from_user.id

    async with _get_action_lock(uid):
        _, msg = await _apply_bid_logic(cb.bot, uid, cb.from_user.username or "", cb.from_user.full_name or "Игрок", aid, amt)

    await state.clear()
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="nav:back")]])
    await render_view(cb, msg, kb, push_history=False)


@dp.callback_query(F.data.startswith("auc:custom:"))
async def cb_auc_custom(cb: CallbackQuery, state: FSMContext) -> None:
    await ack_now(cb)
    if not cb.data:
        return
    aid = int(cb.data.split(":", 2)[2])
    await state.update_data(auc_id=aid)
    await state.set_state(GameStates.auction_custom_bid)
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="nav:back")]])
    await render_view(cb, f"Введите сумму ставки для лота <b>#{aid}</b>:", kb, push_history=True)


@dp.message(GameStates.auction_custom_bid)
async def msg_auc_custom_bid(message: Message, state: FSMContext) -> None:
    if not message.from_user:
        return
    try:
        amt = float((message.text or "").replace(",", ".").strip())
    except Exception:
        await message.answer("Введите корректное число.")
        return
    data = await state.get_data()
    aid = int(data.get("auc_id", 0))
    uid = message.from_user.id

    async with _get_action_lock(uid):
        _, msg = await _apply_bid_logic(message.bot, uid, message.from_user.username or "", message.from_user.full_name or "Игрок", aid, amt)

    await state.clear()
    await message.answer(msg, parse_mode="HTML")


@dp.callback_query(F.data == "auc:create_type")
async def cb_auc_create_type(cb: CallbackQuery, state: FSMContext) -> None:
    await ack_now(cb)
    await state.clear()
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="💎 Лимит-биз.", callback_data="auc:items:biz"),
                InlineKeyboardButton(text="🔨 Крафт", callback_data="auc:items:craft"),
            ],
            [InlineKeyboardButton(text="⬅️ Назад", callback_data="nav:back")],
        ]
    )
    await render_view(cb, "Что выставляем на аукцион?", kb, push_history=True)


@dp.callback_query(F.data.startswith("auc:items:"))
async def cb_auc_items(cb: CallbackQuery) -> None:
    await ack_now(cb)
    if not cb.from_user or not cb.data:
        return
    kind = cb.data.split(":", 2)[2]
    user = await _fast_get_user(cb.from_user.id, cb.from_user.username or "", cb.from_user.full_name or "Игрок")
    rows: List[List[InlineKeyboardButton]] = []
    if kind == "biz":
        for bid, cnt in (user.get("businesses") or {}).items():
            b = BUSINESSES.get(bid)
            if int(cnt) > 0 and b and b.get("limited"):
                rows.append([InlineKeyboardButton(text=f"{b['emoji']} {b['name']}", callback_data=f"auc:curr:biz:{bid}")])
    else:
        inv = user.get("inventory") or {}
        cat = get_all_items_catalog()
        for iid, cnt in inv.items():
            if int(cnt) > 0 and (cat.get(iid, {}).get("kind") == "craft" or iid in SHOP_CRAFT_ITEMS):
                iname = cat.get(iid, SHOP_CRAFT_ITEMS.get(iid, {})).get("name", iid)
                rows.append([InlineKeyboardButton(text=f"🔨 {iname} (x{cnt})", callback_data=f"auc:curr:craft:{iid}")])
    if not rows:
        await ack_now(cb, "❌ Нет подходящих предметов.", alert=True)
        return
    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="nav:back")])
    await render_view(cb, "Выберите лот:", InlineKeyboardMarkup(inline_keyboard=rows), push_history=True)


@dp.callback_query(F.data.startswith("auc:curr:"))
async def cb_auc_curr(cb: CallbackQuery) -> None:
    await ack_now(cb)
    if not cb.data:
        return
    _, _, kind, item_id = cb.data.split(":", 3)
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="₽ Рубли", callback_data=f"auc:min:{kind}:{item_id}:RUB"),
                InlineKeyboardButton(text="$ Доллары", callback_data=f"auc:min:{kind}:{item_id}:USD"),
            ],
            [InlineKeyboardButton(text="⬅️ Назад", callback_data="nav:back")],
        ]
    )
    await render_view(cb, "Выберите валюту лота:", kb, push_history=True)


@dp.callback_query(F.data.startswith("auc:min:"))
async def cb_auc_min(cb: CallbackQuery, state: FSMContext) -> None:
    await ack_now(cb)
    if not cb.data:
        return
    _, _, kind, item_id, curr = cb.data.split(":", 4)
    await state.update_data(auc_kind=kind, auc_item_id=item_id, auc_curr=curr)
    await state.set_state(GameStates.auction_custom_min)
    sym = "₽" if curr == "RUB" else "$"
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="nav:back")]])
    await render_view(cb, f"Введите минимальную цену в <b>{sym}</b>:", kb, push_history=True)


@dp.message(GameStates.auction_custom_min)
async def msg_auc_min(message: Message, state: FSMContext) -> None:
    if not message.from_user:
        return
    try:
        min_p = float((message.text or "").replace(",", ".").strip())
    except Exception:
        await message.answer("Введите корректное число.")
        return
    if min_p <= 0:
        await message.answer("Цена должна быть больше 0.")
        return
    data = await state.get_data()
    _, msg = await db.create_auction_lot(
        message.from_user.id,
        str(data.get("auc_kind", "craft")),
        str(data.get("auc_item_id", "")),
        str(data.get("auc_curr", "RUB")),
        min_p,
    )
    _invalidate_user_cache(message.from_user.id)
    await state.clear()
    await message.answer(msg, parse_mode="HTML")


# ================= РЕЙТИНГИ =================

async def _build_ratings_view(user_id: int, mode: str = "money", is_root: bool = True) -> Tuple[str, InlineKeyboardMarkup]:
    users = await _get_cached_all_users()
    medals = ["🥇", "🥈", "🥉"]

    if mode == "cups":
        scored = [(u, int(u.get("cups") or 0)) for u in users]
        scored.sort(key=lambda pair: pair[1], reverse=True)
        lines = ["🏆 <b>Рейтинг по кубкам</b>", "━━━━━━━━━━━━━━━━━━━━\n"]
        my_pos = 0
        my_val = 0
        for idx, (u, val) in enumerate(scored, start=1):
            if int(u["user_id"]) == user_id:
                my_pos, my_val = idx, val
            if idx <= 10:
                pref = medals[idx - 1] if idx <= 3 else f"<b>{idx}.</b>"
                lines.append(f"{pref} <b>{u['full_name']}</b> — <b>{val} 🏆</b>")
        lines.append(f"\n📍 Ваше место: <b>#{my_pos or '—'}</b> ({my_val} 🏆)")
        rows: List[List[InlineKeyboardButton]] = [
            [InlineKeyboardButton(text="💵 По деньгам", callback_data="rat:mode:money")]
        ]
        if not is_root:
            rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="nav:back")])
        return "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows)

    scored_m = sorted(users, key=_current_capital_rub, reverse=True)
    lines = ["💵 <b>Рейтинг по деньгам (баланс + банк)</b>", "━━━━━━━━━━━━━━━━━━━━\n"]
    my_pos = 0
    my_val = 0.0
    for idx, u in enumerate(scored_m, start=1):
        val = _current_capital_rub(u)
        if int(u["user_id"]) == user_id:
            my_pos, my_val = idx, val
        if idx <= 10:
            pref = medals[idx - 1] if idx <= 3 else f"<b>{idx}.</b>"
            lines.append(f"{pref} <b>{u['full_name']}</b> — <b>{val:,.0f} ₽</b>")
    lines.append(f"\n📍 Ваше место: <b>#{my_pos or '—'}</b> ({my_val:,.0f} ₽)")
    rows = [
        [InlineKeyboardButton(text="🏆 По кубкам", callback_data="rat:mode:cups")]
    ]
    if not is_root:
        rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="nav:back")])
    return "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows)


@dp.message(F.text == "🏆 Рейтинги")
async def menu_ratings(message: Message, state: FSMContext) -> None:
    await state.clear()
    if not message.from_user:
        return
    await _fast_get_user(message.from_user.id, message.from_user.username or "", message.from_user.full_name or "Игрок")
    text, kb = await _build_ratings_view(message.from_user.id, mode="money", is_root=True)
    await render_view(message, text, kb, reset_history=True)


@dp.callback_query(F.data.startswith("rat:mode:"))
async def cb_rat_mode(cb: CallbackQuery) -> None:
    await ack_now(cb)
    if not cb.from_user or not cb.data:
        return
    mode = cb.data.split(":", 2)[2]
    text, kb = await _build_ratings_view(cb.from_user.id, mode=mode, is_root=True)
    await render_view(cb, text, kb, push_history=False)


# ================= ГАЙДЫ =================

def _guides_root_kb(is_root: bool = True) -> InlineKeyboardMarkup:
    rows: List[List[InlineKeyboardButton]] = [
        [InlineKeyboardButton(text="💼 Работы", callback_data="guide:jobs")],
        [
            InlineKeyboardButton(text="🔨 Крафт", callback_data="guide:craft"),
            InlineKeyboardButton(text="🏠 Имущество", callback_data="guide:assets"),
        ],
        [InlineKeyboardButton(text="🏦 Экономика", callback_data="guide:economy")],
    ]
    if not is_root:
        rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="nav:back")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _build_guides_root_text() -> str:
    return (
        "📖 <b>Гайды по игре</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "• Стартовый баланс: <b>15,000 ₽</b> и <b>50 $</b>, здоровье (HP): <b>100</b>, курс: <b>1 $ = 100 ₽</b>.\n"
        "• Лимитированные бизнесы держатся у владельца <b>7 дней</b>, затем идут на <b>аукцион на 2 дня</b> и возвращают <b>50%</b> ставки.\n\n"
        "Выберите раздел гайда:"
    )


def _build_guide_section_text(sec: str) -> str:
    if sec == "jobs":
        lines = [
            "💼 <b>Гайд по работам</b>",
            "━━━━━━━━━━━━━━━━━━━━",
            "Основные работы тратят <b>Энергию</b> (+1 каждые 2 мин.), продвинутые — <b>Выносливость</b> (+1 каждые 3 мин.).\n",
        ]
        for j in JOBS.values():
            tier_lbl = "Основная" if j["tier"] == "basic" else "Продвинутая"
            lines.append(
                f"• {j['emoji']} <b>{j['name']}</b> [{tier_lbl}, {j['req_level']} ур.]: "
                f"<b>{int(j['pay_min']):,}–{int(j['pay_max']):,} ₽</b>, <b>{int(j['duration_sec'])} сек.</b>, "
                f"<b>-{int(j['energy'])}</b> рес., <b>+{int(j['xp_gain'])} XP</b>."
            )
        return "\n".join(lines)

    if sec == "craft":
        lines = [
            "🔨 <b>Гайд по крафту и редкостям</b>",
            "━━━━━━━━━━━━━━━━━━━━",
            f"• Мифический: <b>{MYTHIC_DROP_CHANCE_PCT:g}%</b> (0с КД и x2 ЗП), Легендарный: <b>1%</b>, Ничего: <b>{CRAFT_NOTHING_CHANCE_PCT:g}%</b> (с пропуском: <b>{CRAFT_PASS_NOTHING_CHANCE_PCT:g}%</b>).\n"
            f"• Переплавка: <b>{SMELT_REQUIRED_QTY} одинаковых предмета → 1 выше рангом</b>.\n",
        ]
        for jid, j in JOBS.items():
            m_name = (JOB_CRAFT_NAMES.get(jid) or {}).get("Мифический", j["name"])
            lines.append(f"• {j['emoji']} <b>{j['name']}</b>: «{m_name}» — x2 ЗП, 0 сек. КД.")
        return "\n".join(lines)

    if sec == "assets":
        lines = [
            "🏠 <b>Гайд по домам, авто и бизнесам</b>",
            "━━━━━━━━━━━━━━━━━━━━",
            "• Обычные бизнесы качаются до <b>5 ур.</b> (шансы: 80% / 60% / 40% / 20%).\n"
            "• Лимитированные бизнесы: <b>7 дней</b> владения -> <b>2 дня</b> аукциона -> возврат <b>50%</b> ставки.\n",
        ]
        for bid in STOREFRONT_BIZ_IDS:
            b = BUSINESSES[bid]
            daily = _calc_biz_daily_income(bid, 1, 1)
            lines.append(f"• {b['emoji']} <b>{b['name']}</b> — {int(b['price_rub']):,} ₽, доход <b>{daily:,.0f} ₽/день</b>.")
        return "\n".join(lines)

    return (
        "🏦 <b>Банк, переводы, казино, рынок и аукцион</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"• <b>Банк:</b> <b>+{int(BANK_INTEREST_RATE*100)}%</b> каждые 12ч; комиссии <b>{int(BANK_DEPOSIT_FEE*100)}%</b> / <b>{int(BANK_WITHDRAW_FEE*100)}%</b>.\n"
        f"• <b>Переводы:</b> комиссия <b>{int(TRANSFER_FEE_RATE*100)}%</b> по ID игрока.\n"
        f"• <b>Казино:</b> Блэкджек и Кости (<b>{int(DICE_TREASURY_RATE*100)}%</b> в казну).\n"
        f"• <b>Рынок:</b> комиссия <b>{int(MARKET_FEE_RATE*100)}%</b>, лимит лотов <b>{MARKET_MAX_LOTS}</b>.\n"
        f"• <b>Аукцион:</b> 48ч (2 дня), шаг перебива от <b>+{int((AUCTION_MIN_OUTBID_MULT - 1)*100)}%</b>."
    )


@dp.message(F.text == "📖 Гайды")
async def menu_guides(message: Message, state: FSMContext) -> None:
    await state.clear()
    if not message.from_user:
        return
    await _fast_get_user(message.from_user.id, message.from_user.username or "", message.from_user.full_name or "Игрок")
    await render_view(message, _build_guides_root_text(), _guides_root_kb(is_root=True), reset_history=True)


@dp.callback_query(F.data.startswith("guide:"))
async def cb_guide_sec(cb: CallbackQuery) -> None:
    await ack_now(cb)
    if not cb.data:
        return
    sec = cb.data.split(":", 1)[1]
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="nav:back")]])
    await render_view(cb, _build_guide_section_text(sec), kb, push_history=True)


# ================= ФОНОВЫЕ ЗАДАЧИ И ЗАПУСК =================

async def background_worker(bot: Bot) -> None:
    while True:
        try:
            await _process_limited_biz_lifecycle(bot)
            await _sync_limited_biz_auction_lots()
            await db.process_expired_rentals()
            await db.process_daily_bank_treasury()
            notes = await db.settle_expired_auctions()
            for n in notes:
                try:
                    await bot.send_message(int(n["user_id"]), str(n["text"]), parse_mode="HTML")
                except Exception:
                    pass
        except Exception as e:
            logger.exception("Background worker error: %s", e)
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
        raise RuntimeError("Не задан BOT_TOKEN!")
    await db.init()
    await _sync_limited_biz_auction_lots()
    bot = Bot(token=BOT_TOKEN)
    runner = await _start_web_server()
    bg_task = asyncio.create_task(background_worker(bot))
    try:
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
    finally:
        bg_task.cancel()
        await runner.cleanup()
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
