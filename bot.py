import asyncio
import os
import random
import time
from typing import Dict, List, Optional

import aiosqlite
from aiohttp import web
from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command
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

from database import (
    BUSINESSES,
    CARS,
    CRAFTABLE_JOBS,
    FOOD_ITEMS,
    HOUSES,
    JOB_CRAFT_COST,
    JOB_CRAFT_NAMES,
    JOBS,
    MONTH_PASS_DURATION_SEC,
    MONTH_PASS_PRICE_USD,
    RARITIES_ORDER,
    RARITY_BASE_WEIGHTS,
    RARITY_EFFECTS,
    RARITY_PASS_WEIGHT_DELTA,
    RESOURCES,
    RUB_PER_USD,
    SHOP_CRAFT_ITEMS,
    STARS_PER_USD,
    USD_PER_STAR,
    Database,
    get_all_items_catalog,
    make_job_craft_id,
)

BOT_TOKEN = (os.getenv("BOT_TOKEN") or "").strip()
ADMIN_IDS = {8850597544} | {
    int(x) for x in os.getenv("ADMIN_IDS", "").split(",") if x.strip().isdigit()
}

db = Database()
dp = Dispatcher()


class GameStates(StatesGroup):
    bank_deposit = State()
    bank_withdraw = State()
    casino_bet = State()
    market_sell_input = State()
    rental_create_input = State()
    auction_create_input = State()
    auction_bid_input = State()
    admin_give_self = State()
    admin_give_other = State()


def main_reply_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="👤 Профиль"), KeyboardButton(text="💼 Работы"), KeyboardButton(text="🔨 Крафт")],
            [KeyboardButton(text="🎰 Казино"), KeyboardButton(text="🛒 Магазин"), KeyboardButton(text="🏪 Рынок и аренда")],
            [KeyboardButton(text="🏛 Аукцион"), KeyboardButton(text="🏢 Бизнесы"), KeyboardButton(text="🏆 Рейтинги")],
            [KeyboardButton(text="📖 Гайды"), KeyboardButton(text="🛠 Админка")],
        ],
        resize_keyboard=True,
    )


async def send_inline_screen(
    message_or_cb: Message | CallbackQuery,
    text: str,
    reply_markup: Optional[InlineKeyboardMarkup] = None,
    delete_prev: bool = True,
) -> None:
    if isinstance(message_or_cb, CallbackQuery):
        cb = message_or_cb
        chat_id = cb.message.chat.id
        bot = cb.bot
        if delete_prev and cb.message:
            try:
                await cb.message.delete()
            except Exception:
                pass
        await bot.send_message(chat_id=chat_id, text=text, reply_markup=reply_markup, parse_mode="HTML")
        try:
            await cb.answer()
        except Exception:
            pass
    else:
        await message_or_cb.answer(text, reply_markup=reply_markup, parse_mode="HTML")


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


def calc_rarity_chances(has_pass: bool) -> Dict[str, float]:
    weights: Dict[str, float] = {}
    for r in RARITIES_ORDER:
        w = float(RARITY_BASE_WEIGHTS[r])
        if has_pass:
            w = max(1.0, w + float(RARITY_PASS_WEIGHT_DELTA[r]))
        weights[r] = w
    total = sum(weights.values())
    return {r: round((w / total) * 100.0, 1) for r, w in weights.items()}


def roll_rarity(has_pass: bool) -> str:
    weights = []
    for r in RARITIES_ORDER:
        w = float(RARITY_BASE_WEIGHTS[r])
        if has_pass:
            w = max(1.0, w + float(RARITY_PASS_WEIGHT_DELTA[r]))
        weights.append(w)
    return random.choices(RARITIES_ORDER, weights=weights, k=1)[0]


def build_profile_text_and_kb(user: dict) -> tuple[str, InlineKeyboardMarkup]:
    rating = db.calculate_rating(user)
    pass_status = (
        f"активен ({format_duration(float(user['pass_until']) - time.time())})"
        if user["has_pass"]
        else "не активен"
    )
    catalog = get_all_items_catalog()
    inv_lines = [
        f"• {catalog[k]['name']} [<code>{k}</code>]: x{v}"
        for k, v in user["inventory"].items()
        if v > 0 and k in catalog
    ]
    inv_block = "\n".join(inv_lines[:15]) if inv_lines else "Пусто"

    text = (
        f"👤 <b>Профиль: {user['full_name']}</b> (<code>{user['user_id']}</code>)\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"💵 Рубли: <b>{user['rub']:,.2f} ₽</b>\n"
        f"💲 Доллары: <b>{user['usd']:,.2f} $</b>\n"
        f"⭐ Звёзды: <b>{user['stars']}</b>\n"
        f"🏦 Вклад в банке: <b>{user['bank_rub']:,.2f} ₽</b>\n"
        f"🌱 Выносливость новичков: <b>{user['rookie_energy']}/{user['rookie_max_energy']}</b>\n"
        f"🔥 Выносливость основы: <b>{user['main_energy']}/{user['main_max_energy']}</b>\n"
        f"⚡ Потрачено энергии всего: <b>{user['spent_energy']}</b>\n"
        f"⏱ Онлайн в боте: <b>{format_duration(user['online_seconds'])}</b>\n"
        f"🏅 Очки рейтинга: <b>{rating}</b>\n"
        f"🎟 Месячный пропуск: <b>{pass_status}</b>\n\n"
        f"🎒 <b>Инвентарь:</b>\n{inv_block}"
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="🏦 Банк", callback_data="nav:bank"),
            InlineKeyboardButton(text="🚗 Гараж", callback_data="nav:garage"),
        ],
        [
            InlineKeyboardButton(text="🏠 Мои дома", callback_data="nav:houses_owned"),
            InlineKeyboardButton(text="🏢 Мои бизнесы", callback_data="nav:biz_owned"),
        ],
    ])
    return text, kb


@dp.message(Command("start"))
async def cmd_start(message: Message, state: FSMContext) -> None:
    await state.clear()
    u = message.from_user
    await db.ensure_user(u.id, u.username or "", u.full_name or "Игрок")
    await db.accrue_bank_interest(u.id)
    user = await db.get_user(u.id)
    text, kb = build_profile_text_and_kb(user)
    await message.answer(
        f"Добро пожаловать в экономическую игру!\n"
        f"Курс обмена: <b>1 $ = {RUB_PER_USD:,.0f} ₽</b>.",
        reply_markup=main_reply_kb(),
        parse_mode="HTML",
    )
    await message.answer(text, reply_markup=kb, parse_mode="HTML")


@dp.message(F.text == "👤 Профиль")
async def menu_profile(message: Message, state: FSMContext) -> None:
    await state.clear()
    u = message.from_user
    await db.ensure_user(u.id, u.username or "", u.full_name or "Игрок")
    await db.accrue_bank_interest(u.id)
    user = await db.get_user(u.id)
    text, kb = build_profile_text_and_kb(user)
    await send_inline_screen(message, text, kb, delete_prev=False)


# ================= БАНК =================

async def show_bank_screen(target: Message | CallbackQuery, user_id: int) -> None:
    periods, added = await db.accrue_bank_interest(user_id)
    user = await db.get_user(user_id)
    rate_pct = 15 if user["has_pass"] else 10
    pass_note = " (активен Месячный пропуск: <b>15%</b>)" if user["has_pass"] else " (с Месячным пропуском: <b>15%</b>)"
    accrued_line = f"\n✨ Начислено процентов за {periods} период(ов): <b>+{added:,.2f} ₽</b>" if periods > 0 else ""

    text = (
        f"🏦 <b>Банк</b>{accrued_line}\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"💵 Наличных: <b>{user['rub']:,.2f} ₽</b>\n"
        f"🏛 На вкладе: <b>{user['bank_rub']:,.2f} ₽</b>\n"
        f"📈 Ставка вклада: <b>+{rate_pct}% каждые 12 часов</b>{pass_note}\n"
        f"📥 Комиссия пополнения: <b>2%</b>\n"
        f"📤 Комиссия снятия: <b>3%</b>"
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="📥 Пополнить (-2%)", callback_data="bank:dep"),
            InlineKeyboardButton(text="📤 Снять (-3%)", callback_data="bank:wd"),
        ],
        [
            InlineKeyboardButton(text="🔄 Обновить", callback_data="nav:bank"),
            InlineKeyboardButton(text="👤 В профиль", callback_data="nav:profile"),
        ],
    ])
    await send_inline_screen(target, text, kb)


@dp.callback_query(F.data == "nav:bank")
async def cb_nav_bank(cb: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await db.ensure_user(cb.from_user.id, cb.from_user.username or "", cb.from_user.full_name or "Игрок")
    await show_bank_screen(cb, cb.from_user.id)


@dp.callback_query(F.data == "nav:profile")
async def cb_nav_profile(cb: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await db.accrue_bank_interest(cb.from_user.id)
    user = await db.get_user(cb.from_user.id)
    text, kb = build_profile_text_and_kb(user)
    await send_inline_screen(cb, text, kb)


@dp.callback_query(F.data == "bank:dep")
async def cb_bank_dep(cb: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(GameStates.bank_deposit)
    await send_inline_screen(
        cb,
        "📥 Введите сумму в рублях (<b>₽</b>) для пополнения вклада (комиссия <b>2%</b>):",
        InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад в банк", callback_data="nav:bank")]]),
    )


@dp.message(GameStates.bank_deposit)
async def msg_bank_deposit(message: Message, state: FSMContext) -> None:
    try:
        amount = float(message.text.replace(",", ".").strip())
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

    fee = round(amount * 0.02, 2)
    credited = round(amount - fee, 2)
    new_rub = round(float(user["rub"]) - amount, 2)
    new_bank = round(float(user["bank_rub"]) + credited, 2)
    last_ts = float(user["last_deposit_ts"]) if float(user["bank_rub"]) > 0 else time.time()

    await db.save_user_fields(message.from_user.id, {
        "rub": new_rub,
        "bank_rub": new_bank,
        "last_deposit_ts": last_ts,
    })
    await db.distribute_limited_biz_profit("bank", amount)
    await state.clear()
    await message.answer(
        f"✅ Вклад пополнен на <b>{credited:,.2f} ₽</b> (комиссия 2%: <b>{fee:,.2f} ₽</b>).",
        parse_mode="HTML",
    )
    await show_bank_screen(message, message.from_user.id)


@dp.callback_query(F.data == "bank:wd")
async def cb_bank_wd(cb: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(GameStates.bank_withdraw)
    await send_inline_screen(
        cb,
        "📤 Введите сумму в рублях (<b>₽</b>) для снятия со вклада (комиссия <b>3%</b>):",
        InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад в банк", callback_data="nav:bank")]]),
    )


@dp.message(GameStates.bank_withdraw)
async def msg_bank_withdraw(message: Message, state: FSMContext) -> None:
    try:
        amount = float(message.text.replace(",", ".").strip())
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

    fee = round(amount * 0.03, 2)
    received = round(amount - fee, 2)
    await db.save_user_fields(message.from_user.id, {
        "bank_rub": round(float(user["bank_rub"]) - amount, 2),
        "rub": round(float(user["rub"]) + received, 2),
    })
    await state.clear()
    await message.answer(
        f"✅ Снято со вклада: <b>{received:,.2f} ₽</b> (комиссия 3%: <b>{fee:,.2f} ₽</b>).",
        parse_mode="HTML",
    )
    await show_bank_screen(message, message.from_user.id)


# ================= РАБОТЫ (РАЗДЕЛЕНЫ НА 2 БЛОКА) =================

def build_jobs_text_and_kb(user: dict) -> tuple[str, InlineKeyboardMarkup]:
    rookie_rows = []
    main_rows = []
    lines = [
        "💼 <b>Работы</b>",
        f"🌱 Выносливость новичков: <b>{user['rookie_energy']}/{user['rookie_max_energy']}</b>",
        f"🔥 Выносливость основы: <b>{user['main_energy']}/{user['main_max_energy']}</b>",
        "<i>При провале основной зарплаты КД всё равно активируется.</i>\n",
        "<b>── Работы для новичков (своя выносливость, дроп ресурсов) ──</b>",
    ]
    for jid, j in JOBS.items():
        if j.get("tier") == "rookie":
            lines.append(
                f"• <b>{j['name']}</b>: база <b>{j['pay_rub']:,} ₽</b> | шанс <b>{j['success_chance']}%</b> | 🌱 -{j['energy']} | КД {j['cd']}с"
            )
            rookie_rows.append([InlineKeyboardButton(text=f"🌱 Новичок: {j['name']}", callback_data=f"work:run:{jid}")])

    lines.append("\n<b>── Основные работы (своя выносливость) ──</b>")
    for jid, j in JOBS.items():
        if j.get("tier") == "main":
            lines.append(
                f"• <b>{j['name']}</b>: база <b>{j['pay_rub']:,} ₽</b> | шанс <b>{j['success_chance']}%</b> | 🔥 -{j['energy']} | КД {j['cd']}с"
            )
            main_rows.append([InlineKeyboardButton(text=f"🔥 Основа: {j['name']}", callback_data=f"work:run:{jid}")])

    keyboard = rookie_rows + main_rows
    return "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=keyboard)


@dp.message(F.text == "💼 Работы")
async def menu_jobs(message: Message, state: FSMContext) -> None:
    await state.clear()
    await db.ensure_user(message.from_user.id, message.from_user.username or "", message.from_user.full_name or "Игрок")
    user = await db.get_user(message.from_user.id)
    text, kb = build_jobs_text_and_kb(user)
    await send_inline_screen(message, text, kb, delete_prev=False)


@dp.callback_query(F.data.startswith("work:run:"))
async def cb_work_run(cb: CallbackQuery) -> None:
    jid = cb.data.split(":", 2)[2]
    job = JOBS.get(jid)
    if not job:
        await cb.answer("Работа не найдена.", show_alert=True)
        return

    await db.ensure_user(cb.from_user.id, cb.from_user.username or "", cb.from_user.full_name or "Игрок")
    user = await db.get_user(cb.from_user.id)
    now = time.time()

    if float(user["work_cd_until"]) > now:
        rem = float(user["work_cd_until"]) - now
        await send_inline_screen(
            cb,
            f"⏳ Вы ещё на кулдауне! Осталось: <b>{format_duration(rem)}</b>.",
            InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ К работам", callback_data="work:back")]]),
        )
        return

    is_rookie = job.get("tier") == "rookie"
    stamina_field = "rookie_energy" if is_rookie else "main_energy"
    stamina_label = "выносливости новичков" if is_rookie else "выносливости основы"
    cur_stamina = int(user[stamina_field])
    need_stamina = int(job["energy"])

    if cur_stamina < need_stamina:
        await send_inline_screen(
            cb,
            f"⚡ Недостаточно {stamina_label} (нужно <b>{need_stamina}</b>, у вас <b>{cur_stamina}</b>). Купите хавчики в магазине.",
            InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ К работам", callback_data="work:back")]]),
        )
        return

    item_work_mult, item_cd_mult = db.calculate_craft_item_boosts(user, jid)
    rent_work_mult, rent_cd_mult = await db.get_user_active_rental_boosts(cb.from_user.id, jid)
    house_work_mult = db.calculate_house_work_bonus(user)
    pass_pay_mult = 1.25 if user["has_pass"] else 1.0
    pass_cd_mult = 0.85 if user["has_pass"] else 1.0

    final_cd = max(5.0, float(job["cd"]) * item_cd_mult * rent_cd_mult * pass_cd_mult)
    new_stamina = cur_stamina - need_stamina
    new_spent = int(user["spent_energy"]) + need_stamina

    success = random.randint(1, 100) <= int(job["success_chance"])
    if success:
        pay = round(
            float(job["pay_rub"]) * item_work_mult * rent_work_mult * house_work_mult * pass_pay_mult,
            2,
        )
        inv = dict(user["inventory"])
        drops_pool = job.get("drops") or list(RESOURCES.keys())
        drop_count = 2 if is_rookie else 1
        dropped_items: List[str] = []
        for _ in range(drop_count):
            rid = random.choice(drops_pool)
            inv[rid] = int(inv.get(rid, 0)) + 1
            dropped_items.append(RESOURCES[rid]["name"])

        await db.save_user_fields(cb.from_user.id, {
            "rub": round(float(user["rub"]) + pay, 2),
            stamina_field: new_stamina,
            "spent_energy": new_spent,
            "work_cd_until": now + final_cd,
            "inventory": inv,
        })
        if not is_rookie:
            await db.distribute_limited_biz_profit("job", pay, job_id=jid)

        drops_str = ", ".join(dropped_items)
        msg_text = (
            f"✅ <b>Смена прошла успешно!</b>\n"
            f"Работа: <b>{job['name']}</b> ({'Новичок' if is_rookie else 'Основа'})\n"
            f"Зарплата: <b>+{pay:,.2f} ₽</b>\n"
            f"Ресурсы: <b>{drops_str}</b>\n"
            f"⏳ Кулдаун: <b>{format_duration(final_cd)}</b>"
        )
    else:
        await db.save_user_fields(cb.from_user.id, {
            stamina_field: new_stamina,
            "spent_energy": new_spent,
            "work_cd_until": now + final_cd,
        })
        msg_text = (
            f"❌ <b>Неудачная попытка!</b>\n"
            f"Основную зарплату на работе «<b>{job['name']}</b>» получить не удалось.\n"
            f"Потрачено {stamina_label}: <b>-{need_stamina}</b>\n"
            f"⏳ Кулдаун всё равно активирован на <b>{format_duration(final_cd)}</b>."
        )

    await send_inline_screen(
        cb,
        msg_text,
        InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🔄 Повторить / выбрать работу", callback_data="work:back")],
            [InlineKeyboardButton(text="👤 Профиль", callback_data="nav:profile")],
        ]),
    )


@dp.callback_query(F.data == "work:back")
async def cb_work_back(cb: CallbackQuery) -> None:
    user = await db.get_user(cb.from_user.id)
    text, kb = build_jobs_text_and_kb(user)
    await send_inline_screen(cb, text, kb)


# ================= КРАФТ (5 РЕДКОСТЕЙ НА ВЫБОР РАБОТЫ) =================

def build_craft_menu_text_and_kb(user: dict) -> tuple[str, InlineKeyboardMarkup]:
    chances = calc_rarity_chances(bool(user["has_pass"]))
    cost_str = ", ".join(f"{RESOURCES[r]['name']} x{q}" for r, q in JOB_CRAFT_COST.items())
    chances_str = " · ".join(f"{r}: <b>{chances[r]}%</b>" for r in RARITIES_ORDER)

    lines = [
        "🔨 <b>Крафт на работу (5 редкостей)</b>",
        "Выберите работу, для которой хотите скрафтить предмет. Выпадение редкости — <b>рандомное</b>.\n",
        f"📦 Цена попытки: <b>{cost_str}</b>",
        f"🎲 Шансы редкостей: {chances_str}\n",
        "Доступные работы: <b>Строитель</b>, <b>Дальнобойщик</b>, <b>Инкассатор</b>, <b>Автомеханик</b>, <b>Дилер</b>, <b>Хакер</b>.",
    ]
    rows = []
    for jid, jtitle in CRAFTABLE_JOBS.items():
        rows.append([InlineKeyboardButton(text=f"Крафт на работу: {jtitle}", callback_data=f"craft:job:{jid}")])
    return "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows)


@dp.message(F.text == "🔨 Крафт")
async def menu_craft(message: Message, state: FSMContext) -> None:
    await state.clear()
    await db.ensure_user(message.from_user.id, message.from_user.username or "", message.from_user.full_name or "Игрок")
    user = await db.get_user(message.from_user.id)
    text, kb = build_craft_menu_text_and_kb(user)
    await send_inline_screen(message, text, kb, delete_prev=False)


@dp.callback_query(F.data == "nav:craft")
async def cb_nav_craft(cb: CallbackQuery) -> None:
    user = await db.get_user(cb.from_user.id)
    text, kb = build_craft_menu_text_and_kb(user)
    await send_inline_screen(cb, text, kb)


@dp.callback_query(F.data.startswith("craft:job:"))
async def cb_craft_job_detail(cb: CallbackQuery) -> None:
    jid = cb.data.split(":", 2)[2]
    jtitle = CRAFTABLE_JOBS.get(jid)
    if not jtitle:
        await cb.answer("Работа не найдена.", show_alert=True)
        return

    user = await db.get_user(cb.from_user.id)
    chances = calc_rarity_chances(bool(user["has_pass"]))
    cost_str = ", ".join(f"{RESOURCES[r]['name']} x{q}" for r, q in JOB_CRAFT_COST.items())

    lines = [
        f"🔨 <b>Крафт для работы: {jtitle}</b>",
        f"📦 Ресурсы на крафт: <b>{cost_str}</b>\n",
        "<b>Возможные редкости (выпадают рандомно):</b>",
    ]
    for r in RARITIES_ORDER:
        eff = RARITY_EFFECTS[r]
        item_name = JOB_CRAFT_NAMES[jid][r]
        lines.append(
            f"• <b>{r}</b> (<b>{chances[r]}%</b>) — «{item_name}» (ЗП x{eff['work_mult']}, КД x{eff['cd_mult']})"
        )

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"🎲 Скрафтить на работу «{jtitle}»", callback_data=f"craft:roll:{jid}")],
        [InlineKeyboardButton(text="⬅️ Выбрать другую работу", callback_data="nav:craft")],
    ])
    await send_inline_screen(cb, "\n".join(lines), kb)


@dp.callback_query(F.data.startswith("craft:roll:"))
async def cb_craft_roll(cb: CallbackQuery) -> None:
    jid = cb.data.split(":", 2)[2]
    jtitle = CRAFTABLE_JOBS.get(jid)
    if not jtitle:
        await cb.answer("Работа не найдена.", show_alert=True)
        return

    user = await db.get_user(cb.from_user.id)
    inv = dict(user["inventory"])

    for res_id, req_qty in JOB_CRAFT_COST.items():
        if int(inv.get(res_id, 0)) < int(req_qty):
            await send_inline_screen(
                cb,
                f"❌ Не хватает ресурса: <b>{RESOURCES[res_id]['name']}</b> (нужно {req_qty}).\n"
                f"Добывайте ресурсы на работах для новичков (Шахта, Завод, Ферма).",
                InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data=f"craft:job:{jid}")]]),
            )
            return

    for res_id, req_qty in JOB_CRAFT_COST.items():
        inv[res_id] = int(inv.get(res_id, 0)) - int(req_qty)
        if inv[res_id] <= 0:
            inv.pop(res_id, None)

    rarity = roll_rarity(bool(user["has_pass"]))
    item_id = make_job_craft_id(jid, rarity)
    item_name = JOB_CRAFT_NAMES[jid][rarity]
    eff = RARITY_EFFECTS[rarity]
    inv[item_id] = int(inv.get(item_id, 0)) + 1

    await db.save_user_fields(cb.from_user.id, {"inventory": inv})
    text = (
        f"🎉 <b>Крафт завершён!</b>\n"
        f"Работа: <b>{jtitle}</b>\n"
        f"Выпала редкость: <b>{rarity}</b>\n"
        f"Предмет: <b>{item_name}</b> [<code>{item_id}</code>]\n"
        f"Эффект на работе «{jtitle}»: ЗП <b>x{eff['work_mult']}</b>, КД <b>x{eff['cd_mult']}</b>."
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"🎲 Ещё крафт на «{jtitle}»", callback_data=f"craft:roll:{jid}")],
        [InlineKeyboardButton(text="⬅️ К выбору работы", callback_data="nav:craft")],
    ])
    await send_inline_screen(cb, text, kb)


# ================= КАЗИНО =================

def casino_menu_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🎲 Кости (сделать ставку)", callback_data="cas:bet_prompt:dice")],
        [InlineKeyboardButton(text="🃏 Блэкджек (сделать ставку)", callback_data="cas:bet_prompt:bj")],
    ])


@dp.message(F.text == "🎰 Казино")
async def menu_casino(message: Message, state: FSMContext) -> None:
    await state.clear()
    await db.ensure_user(message.from_user.id, message.from_user.username or "", message.from_user.full_name or "Игрок")
    user = await db.get_user(message.from_user.id)
    text = (
        f"🎰 <b>Казино</b> | Баланс: <b>{user['rub']:,.2f} ₽</b>\n"
        f"Выберите игру и введите сумму ставки:\n"
        f"• <b>Кости</b>: бросок кубика (4–6 — выигрыш x1.8, 1–3 — проигрыш)\n"
        f"• <b>Блэкджек</b>: быстрый раунд против дилера (победа — x2.0, ничья — возврат)"
    )
    await send_inline_screen(message, text, casino_menu_kb(), delete_prev=False)


@dp.callback_query(F.data.startswith("cas:bet_prompt:"))
async def cb_casino_bet_prompt(cb: CallbackQuery, state: FSMContext) -> None:
    game_mode = cb.data.split(":", 2)[2]
    await state.set_state(GameStates.casino_bet)
    await state.update_data(casino_mode=game_mode)
    title = "Кости" if game_mode == "dice" else "Блэкджек"
    await send_inline_screen(
        cb,
        f"🎰 <b>{title}</b> — введите сумму ставки в рублях (<b>₽</b>):",
        InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ В казино", callback_data="cas:back")]]),
    )


@dp.callback_query(F.data == "cas:back")
async def cb_casino_back(cb: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    user = await db.get_user(cb.from_user.id)
    text = f"🎰 <b>Казино</b> | Баланс: <b>{user['rub']:,.2f} ₽</b>\nВыберите игру:"
    await send_inline_screen(cb, text, casino_menu_kb())


@dp.message(GameStates.casino_bet)
async def msg_casino_bet(message: Message, state: FSMContext) -> None:
    try:
        bet = float(message.text.replace(",", ".").strip())
    except Exception:
        await message.answer("Введите корректную сумму ставки.")
        return
    if bet <= 0:
        await message.answer("Ставка должна быть больше 0.")
        return

    user = await db.get_user(message.from_user.id)
    if float(user["rub"]) < bet:
        await message.answer("Недостаточно рублей для ставки.")
        return

    data = await state.get_data()
    mode = data.get("casino_mode", "dice")
    await state.clear()

    new_rub = round(float(user["rub"]) - bet, 2)

    if mode == "dice":
        roll = random.randint(1, 6)
        if roll >= 4:
            win = round(bet * 1.8, 2)
            new_rub = round(new_rub + win, 2)
            res_text = f"🎲 Выпало <b>{roll}</b>! Вы выиграли <b>+{win:,.2f} ₽</b>."
        else:
            res_text = f"🎲 Выпало <b>{roll}</b>. Ставка <b>{bet:,.2f} ₽</b> сгорела."
    else:
        player_pts = random.randint(17, 21)
        dealer_pts = random.randint(16, 21)
        if player_pts > dealer_pts:
            win = round(bet * 2.0, 2)
            new_rub = round(new_rub + win, 2)
            res_text = f"🃏 Ваши очки: <b>{player_pts}</b> vs дилер: <b>{dealer_pts}</b>. Победа! <b>+{win:,.2f} ₽</b>."
        elif player_pts == dealer_pts:
            new_rub = round(new_rub + bet, 2)
            res_text = f"🃏 Ничья (<b>{player_pts}</b> : <b>{dealer_pts}</b>). Ставка возвращена."
        else:
            res_text = f"🃏 Ваши очки: <b>{player_pts}</b> vs дилер: <b>{dealer_pts}</b>. Проигрыш <b>{bet:,.2f} ₽</b>."

    await db.save_user_fields(message.from_user.id, {"rub": new_rub})
    await db.distribute_limited_biz_profit("casino", bet)
    await message.answer(f"{res_text}\nНовый баланс: <b>{new_rub:,.2f} ₽</b>", parse_mode="HTML")


# ================= МАГАЗИН =================

def shop_root_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⭐ Магазин за Stars", callback_data="shop:stars")],
        [InlineKeyboardButton(text="💲 Магазин за доллары ($)", callback_data="shop:usd")],
        [InlineKeyboardButton(text="₽ Магазин за рубли (Автосалон и Дома)", callback_data="shop:rub")],
    ])


@dp.message(F.text == "🛒 Магазин")
async def menu_shop(message: Message, state: FSMContext) -> None:
    await state.clear()
    await db.ensure_user(message.from_user.id, message.from_user.username or "", message.from_user.full_name or "Игрок")
    await send_inline_screen(
        message,
        "🛒 <b>Магазин</b>\nВыберите раздел покупок:",
        shop_root_kb(),
        delete_prev=False,
    )


@dp.callback_query(F.data == "shop:root")
async def cb_shop_root(cb: CallbackQuery) -> None:
    await send_inline_screen(cb, "🛒 <b>Магазин</b>\nВыберите раздел покупок:", shop_root_kb())


@dp.callback_query(F.data == "shop:stars")
async def cb_shop_stars(cb: CallbackQuery) -> None:
    user = await db.get_user(cb.from_user.id)
    text = (
        f"⭐ <b>Магазин за Stars</b>\n"
        f"Ваш баланс: <b>{user['stars']} ⭐</b> | <b>{user['usd']:,.2f} $</b>\n\n"
        f"Курс: <b>1 $ = {STARS_PER_USD:.0f} ⭐</b> | <b>1 ⭐ = {USD_PER_STAR} $</b>\n"
        f"Выберите пакет обмена:"
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="2 ⭐ → 1.00 $", callback_data="stars:ex:2:1.0")],
        [InlineKeyboardButton(text="1 ⭐ → 1.50 $", callback_data="stars:ex:1:1.5")],
        [InlineKeyboardButton(text="10 ⭐ → 15.00 $", callback_data="stars:ex:10:15.0")],
        [InlineKeyboardButton(text="⬅️ В магазин", callback_data="shop:root")],
    ])
    await send_inline_screen(cb, text, kb)


@dp.callback_query(F.data.startswith("stars:ex:"))
async def cb_stars_exchange(cb: CallbackQuery) -> None:
    _, _, stars_str, usd_str = cb.data.split(":")
    stars_cost = int(stars_str)
    usd_gain = float(usd_str)

    user = await db.get_user(cb.from_user.id)
    if int(user["stars"]) < stars_cost:
        await send_inline_screen(
            cb,
            f"❌ Недостаточно звёзд (нужно <b>{stars_cost} ⭐</b>, у вас <b>{user['stars']} ⭐</b>).",
            InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="shop:stars")]]),
        )
        return

    await db.save_user_fields(cb.from_user.id, {
        "stars": int(user["stars"]) - stars_cost,
        "usd": round(float(user["usd"]) + usd_gain, 2),
    })
    await send_inline_screen(
        cb,
        f"✅ Обмен выполнен: <b>-{stars_cost} ⭐</b> → <b>+{usd_gain:.2f} $</b>.",
        InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ В магазин за Stars", callback_data="shop:stars")]]),
    )


@dp.callback_query(F.data == "shop:usd")
async def cb_shop_usd(cb: CallbackQuery) -> None:
    user = await db.get_user(cb.from_user.id)
    lines = [
        f"💲 <b>Магазин за доллары ($)</b> | Баланс: <b>{user['usd']:,.2f} $</b>\n",
        f"🎟 <b>Месячный пропуск</b> — <b>{MONTH_PASS_PRICE_USD} $</b> (30 дней: лучшие шансы редкостей, выше ЗП, 15% вклад, ниже комиссии)",
        "<b>Легендарные крафт-предметы — 150 $:</b>",
    ]
    rows = [
        [InlineKeyboardButton(text=f"Купить Месячный пропуск ({MONTH_PASS_PRICE_USD}$)", callback_data="buy_usd:pass")],
    ]
    for item_id, item in SHOP_CRAFT_ITEMS.items():
        if item["shop_usd"] == 150:
            lines.append(f"• {item['name']} — <b>150 $</b>")
            rows.append([InlineKeyboardButton(text=f"{item['name']} (150$)", callback_data=f"buy_usd:craft:{item_id}")])

    lines.append("\n<b>Мифические крафт-предметы — 500 $:</b>")
    for item_id, item in SHOP_CRAFT_ITEMS.items():
        if item["shop_usd"] == 500:
            lines.append(f"• {item['name']} — <b>500 $</b>")
            rows.append([InlineKeyboardButton(text=f"{item['name']} (500$)", callback_data=f"buy_usd:craft:{item_id}")])

    lines.append("\n<b>Хавчики (восстановление выносливости):</b>")
    for fid, f in FOOD_ITEMS.items():
        lines.append(f"• {f['name']} (+{f['energy']} 🌱/🔥) — <b>{f['price_usd']} $</b>")
        rows.append([InlineKeyboardButton(text=f"{f['name']} +{f['energy']} ({f['price_usd']}$)", callback_data=f"buy_usd:food:{fid}")])

    rows.append([InlineKeyboardButton(text="⬅️ В магазин", callback_data="shop:root")])
    await send_inline_screen(cb, "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows))


@dp.callback_query(F.data.startswith("buy_usd:"))
async def cb_buy_usd(cb: CallbackQuery) -> None:
    parts = cb.data.split(":")
    kind = parts[1]
    user = await db.get_user(cb.from_user.id)
    usd_bal = float(user["usd"])

    if kind == "pass":
        if usd_bal < MONTH_PASS_PRICE_USD:
            await send_inline_screen(cb, "❌ Недостаточно долларов для Месячного пропуска.", InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="shop:usd")]]))
            return
        new_until = max(float(user["pass_until"]), time.time()) + MONTH_PASS_DURATION_SEC
        await db.save_user_fields(cb.from_user.id, {"usd": round(usd_bal - MONTH_PASS_PRICE_USD, 2), "pass_until": new_until})
        await send_inline_screen(cb, "🎉 <b>Месячный пропуск активирован на 30 дней!</b>", InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="shop:usd")]]))
        return

    if kind == "craft":
        item_id = parts[2]
        item = SHOP_CRAFT_ITEMS.get(item_id)
        price = float(item["shop_usd"])
        if usd_bal < price:
            await send_inline_screen(cb, "❌ Недостаточно долларов.", InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="shop:usd")]]))
            return
        inv = dict(user["inventory"])
        inv[item_id] = int(inv.get(item_id, 0)) + 1
        await db.save_user_fields(cb.from_user.id, {"usd": round(usd_bal - price, 2), "inventory": inv})
        await send_inline_screen(cb, f"✅ Куплено: <b>{item['name']}</b> за <b>{price:.0f} $</b>.", InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="shop:usd")]]))
        return

    if kind == "food":
        fid = parts[2]
        food = FOOD_ITEMS.get(fid)
        price = float(food["price_usd"])
        if usd_bal < price:
            await send_inline_screen(cb, "❌ Недостаточно долларов.", InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="shop:usd")]]))
            return
        add_e = int(food["energy"])
        new_rookie = min(int(user["rookie_max_energy"]), int(user["rookie_energy"]) + add_e)
        new_main = min(int(user["main_max_energy"]), int(user["main_energy"]) + add_e)
        await db.save_user_fields(cb.from_user.id, {
            "usd": round(usd_bal - price, 2),
            "rookie_energy": new_rookie,
            "main_energy": new_main,
        })
        await send_inline_screen(
            cb,
            f"🍔 Съедено: <b>{food['name']}</b>.\n"
            f"Выносливость новичков: <b>{new_rookie}/{user['rookie_max_energy']}</b>\n"
            f"Выносливость основы: <b>{new_main}/{user['main_max_energy']}</b>",
            InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="shop:usd")]]),
        )


@dp.callback_query(F.data == "shop:rub")
async def cb_shop_rub(cb: CallbackQuery) -> None:
    user = await db.get_user(cb.from_user.id)
    text = (
        f"₽ <b>Магазин за рубли</b> | Баланс: <b>{user['rub']:,.2f} ₽</b>\n"
        f"Выберите категорию:"
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🚗 Автосалон (Низкий / Средний / Премиум)", callback_data="car_cls:low")],
        [InlineKeyboardButton(text="🏠 Дома (1–5 классы, лимит 15)", callback_data="shop:houses")],
        [InlineKeyboardButton(text="⬅️ В магазин", callback_data="shop:root")],
    ])
    await send_inline_screen(cb, text, kb)


@dp.callback_query(F.data.startswith("car_cls:"))
async def cb_car_class(cb: CallbackQuery) -> None:
    cls_code = cb.data.split(":", 1)[1]
    user = await db.get_user(cb.from_user.id)
    owned_cars = set(user["cars"])
    filtered = [c for c in CARS.values() if c["class"] == cls_code]

    title_map = {
        "low": "Низкий класс (15 машин · +1 рейтинг)",
        "mid": "Средний класс (20 машин · +3 рейтинг)",
        "prem": "Премиум-класс (10 машин · +8 рейтинг)",
    }
    lines = [f"🚗 <b>{title_map.get(cls_code, 'Автосалон')}</b> | Баланс: <b>{user['rub']:,.2f} ₽</b>\n"]
    rows = []
    for c in filtered[:12]:
        mark = " [В гараже]" if c["id"] in owned_cars else ""
        lines.append(f"• <b>{c['name']}</b> — <b>{c['price_rub']:,} ₽</b> (кач. {c['quality']}, +{c['rating']}⭐){mark}")
        if c["id"] not in owned_cars:
            rows.append([InlineKeyboardButton(text=f"Купить {c['name']} ({c['price_rub']:,}₽)", callback_data=f"buy_car:{c['id']}")])

    rows.append([
        InlineKeyboardButton(text="Низкий", callback_data="car_cls:low"),
        InlineKeyboardButton(text="Средний", callback_data="car_cls:mid"),
        InlineKeyboardButton(text="Премиум", callback_data="car_cls:prem"),
    ])
    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="shop:rub")])
    await send_inline_screen(cb, "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows))


@dp.callback_query(F.data.startswith("buy_car:"))
async def cb_buy_car(cb: CallbackQuery) -> None:
    car_id = cb.data.split(":", 1)[1]
    car = CARS.get(car_id)
    user = await db.get_user(cb.from_user.id)
    if not car:
        return
    if car_id in user["cars"]:
        await cb.answer("Эта машина уже в гараже.", show_alert=True)
        return
    if float(user["rub"]) < float(car["price_rub"]):
        await send_inline_screen(cb, "❌ Недостаточно рублей для покупки машины.", InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data=f"car_cls:{car['class']}")]]))
        return

    cars = list(user["cars"]) + [car_id]
    await db.save_user_fields(cb.from_user.id, {
        "rub": round(float(user["rub"]) - float(car["price_rub"]), 2),
        "cars": cars,
    })
    await send_inline_screen(
        cb,
        f"🚗 Вы купили <b>{car['name']}</b>! Машина добавлена в <b>Гараж</b> (+{car['rating']} к рейтингу).",
        InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🚗 Открыть Гараж", callback_data="nav:garage")]]),
    )


@dp.callback_query(F.data == "nav:garage")
async def cb_nav_garage(cb: CallbackQuery) -> None:
    user = await db.get_user(cb.from_user.id)
    cars = user["cars"]
    if not cars:
        text = "🚗 <b>Гараж пуст</b>. Загляните в автосалон в магазине за рубли!"
    else:
        lines = [f"🚗 <b>Ваш Гараж</b> (машин: <b>{len(cars)}</b>)\n"]
        for cid in cars:
            c = CARS.get(cid)
            if c:
                lines.append(f"• <b>{c['name']}</b> [{c['class_label']}] — +{c['rating']} рейтинга")
        text = "\n".join(lines)
    await send_inline_screen(cb, text, InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="👤 Профиль", callback_data="nav:profile")]]))


@dp.callback_query(F.data == "shop:houses")
async def cb_shop_houses(cb: CallbackQuery) -> None:
    user = await db.get_user(cb.from_user.id)
    houses_owned = user["houses"]
    total_houses = sum(int(v) for v in houses_owned.values())
    lines = [
        f"🏠 <b>Дома</b> (всего домов: <b>{total_houses}/15</b>) | Баланс: <b>{user['rub']:,.2f} ₽</b>",
        "<i>Лимиты по классам: 5 + 4 + 3 + 2 + 1 = 15 максимум. Дают буст к работе и рейтинг.</i>\n",
    ]
    rows = []
    for hid, h in HOUSES.items():
        cnt = int(houses_owned.get(hid, 0))
        lines.append(
            f"• <b>{h['class_name']}</b> — <b>{h['price_rub']:,} ₽</b> | куплено <b>{cnt}/{h['max_buy']}</b> | +{h['work_bonus_pct']}% к ЗП | +{h['rating']}⭐"
        )
        if cnt < int(h["max_buy"]) and total_houses < 15:
            rows.append([InlineKeyboardButton(text=f"Купить {h['class_name']} ({h['price_rub']:,}₽)", callback_data=f"buy_house:{hid}")])
    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="shop:rub")])
    await send_inline_screen(cb, "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows))


@dp.callback_query(F.data.startswith("buy_house:"))
async def cb_buy_house(cb: CallbackQuery) -> None:
    hid = cb.data.split(":", 1)[1]
    h = HOUSES.get(hid)
    user = await db.get_user(cb.from_user.id)
    houses_owned = dict(user["houses"])
    total_houses = sum(int(v) for v in houses_owned.values())
    cnt = int(houses_owned.get(hid, 0))

    if total_houses >= 15 or cnt >= int(h["max_buy"]):
        await cb.answer("Достигнут лимит покупки этого класса домов!", show_alert=True)
        return
    if float(user["rub"]) < float(h["price_rub"]):
        await send_inline_screen(cb, "❌ Недостаточно рублей.", InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="shop:houses")]]))
        return

    houses_owned[hid] = cnt + 1
    await db.save_user_fields(cb.from_user.id, {
        "rub": round(float(user["rub"]) - float(h["price_rub"]), 2),
        "houses": houses_owned,
    })
    await send_inline_screen(
        cb,
        f"🏠 Куплен дом: <b>{h['class_name']}</b>! (+{h['work_bonus_pct']}% к ЗП, +{h['rating']} рейтинга).",
        InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🏠 Мои дома", callback_data="nav:houses_owned")]]),
    )


@dp.callback_query(F.data == "nav:houses_owned")
async def cb_houses_owned(cb: CallbackQuery) -> None:
    user = await db.get_user(cb.from_user.id)
    houses_owned = user["houses"]
    if not houses_owned:
        text = "🏠 У вас пока нет домов."
    else:
        lines = ["🏠 <b>Ваши дома:</b>\n"]
        for hid, cnt in houses_owned.items():
            h = HOUSES.get(hid)
            if h and cnt > 0:
                lines.append(f"• <b>{h['class_name']}</b>: x{cnt} (буст ЗП +{h['work_bonus_pct']*cnt}%, рейтинг +{h['rating']*cnt})")
        text = "\n".join(lines)
    await send_inline_screen(cb, text, InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="👤 Профиль", callback_data="nav:profile")]]))


# ================= РЫНОК, СКУПЩИК И АРЕНДА =================

def market_hub_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🛍 Рынок (игроки)", callback_data="hub:market_list")],
        [InlineKeyboardButton(text="💰 Скупщик", callback_data="hub:buyer")],
        [InlineKeyboardButton(text="⏳ Аренда крафт-предметов", callback_data="hub:rentals")],
    ])


@dp.message(F.text == "🏪 Рынок и аренда")
async def menu_market_hub(message: Message, state: FSMContext) -> None:
    await state.clear()
    await db.process_expired_rentals()
    await send_inline_screen(
        message,
        "🏪 <b>Рынок и аренда</b>\nВыберите раздел:",
        market_hub_kb(),
        delete_prev=False,
    )


@dp.callback_query(F.data == "hub:root")
async def cb_hub_root(cb: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await send_inline_screen(cb, "🏪 <b>Рынок и аренда</b>\nВыберите раздел:", market_hub_kb())


@dp.callback_query(F.data == "hub:market_list")
async def cb_hub_market_list(cb: CallbackQuery) -> None:
    async with aiosqlite.connect(db.db_path) as conn:
        conn.row_factory = aiosqlite.Row
        cur = await conn.execute("SELECT * FROM market_listings ORDER BY listing_id DESC LIMIT 10")
        lots = await cur.fetchall()

    lines = ["🛍 <b>Рынок игроков</b>\n"]
    rows = []
    if not lots:
        lines.append("Пока нет активных лотов.")
    for lot in lots:
        lines.append(f"#{lot['listing_id']} | <b>{lot['item_name']}</b> x{lot['qty']} — <b>{lot['price_rub']:,.0f} ₽</b>")
        rows.append([InlineKeyboardButton(text=f"Купить лот #{lot['listing_id']} ({lot['price_rub']:,.0f}₽)", callback_data=f"mkt:buy:{lot['listing_id']}")])

    rows.append([InlineKeyboardButton(text="➕ Выставить свой предмет", callback_data="mkt:sell_prompt")])
    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="hub:root")])
    await send_inline_screen(cb, "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows))


@dp.callback_query(F.data.startswith("mkt:buy:"))
async def cb_mkt_buy(cb: CallbackQuery) -> None:
    lid = int(cb.data.split(":", 2)[2])
    ok, msg = await db.buy_market_listing(cb.from_user.id, lid)
    await send_inline_screen(
        cb,
        msg,
        InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ К рынку", callback_data="hub:market_list")]]),
    )


@dp.callback_query(F.data == "mkt:sell_prompt")
async def cb_mkt_sell_prompt(cb: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(GameStates.market_sell_input)
    await send_inline_screen(
        cb,
        "Введите через пробел: <code>ID_предмета количество цена_в_рублях</code>\nПример: <code>jcraft_job_builder_r1 1 2500</code>",
        InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="hub:market_list")]]),
    )


@dp.message(GameStates.market_sell_input)
async def msg_mkt_sell(message: Message, state: FSMContext) -> None:
    parts = message.text.strip().split()
    if len(parts) != 3:
        await message.answer("Формат: <code>ID_предмета количество цена_в_рублях</code>", parse_mode="HTML")
        return
    item_id, qty_s, price_s = parts
    try:
        qty = int(qty_s)
        price = float(price_s)
    except Exception:
        await message.answer("Количество и цена должны быть числами.")
        return
    ok, msg = await db.add_market_listing(message.from_user.id, item_id, qty, price)
    await state.clear()
    await message.answer(msg)


@dp.callback_query(F.data == "hub:buyer")
async def cb_hub_buyer(cb: CallbackQuery) -> None:
    user = await db.get_user(cb.from_user.id)
    inv = user["inventory"]
    lines = ["💰 <b>Скупщик ресурсов</b>\n"]
    rows = []
    for rid, r in RESOURCES.items():
        cnt = int(inv.get(rid, 0))
        if cnt > 0:
            lines.append(f"• {r['name']} (x{cnt}) — по <b>{r['sell_rub']} ₽</b>/шт.")
            rows.append([InlineKeyboardButton(text=f"Продать все {r['name']} ({cnt*r['sell_rub']:,}₽)", callback_data=f"buyer:sell_res:{rid}")])
    if len(rows) == 0:
        lines.append("У вас нет ресурсов для продажи скупщику.")
    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="hub:root")])
    await send_inline_screen(cb, "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows))


@dp.callback_query(F.data.startswith("buyer:sell_res:"))
async def cb_buyer_sell_res(cb: CallbackQuery) -> None:
    rid = cb.data.split(":", 2)[2]
    res = RESOURCES.get(rid)
    user = await db.get_user(cb.from_user.id)
    inv = dict(user["inventory"])
    cnt = int(inv.get(rid, 0))
    if cnt <= 0 or not res:
        await cb.answer("Нет ресурса.", show_alert=True)
        return
    total = round(cnt * float(res["sell_rub"]), 2)
    inv.pop(rid, None)
    await db.save_user_fields(cb.from_user.id, {
        "inventory": inv,
        "rub": round(float(user["rub"]) + total, 2),
    })
    await send_inline_screen(
        cb,
        f"✅ Скупщик выкупил <b>{res['name']} x{cnt}</b> за <b>{total:,.2f} ₽</b>.",
        InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ К скупщику", callback_data="hub:buyer")]]),
    )


@dp.callback_query(F.data == "hub:rentals")
async def cb_hub_rentals(cb: CallbackQuery) -> None:
    await db.process_expired_rentals()
    async with aiosqlite.connect(db.db_path) as conn:
        conn.row_factory = aiosqlite.Row
        cur = await conn.execute("SELECT * FROM rentals WHERE status = 'open' ORDER BY rental_id DESC LIMIT 10")
        open_list = await cur.fetchall()

    lines = ["⏳ <b>Аренда крафт-предметов</b>\n"]
    rows = []
    if not open_list:
        lines.append("Сейчас нет открытых предложений аренды.")
    for r in open_list:
        total = float(r["price_per_hour_rub"]) * int(r["duration_hours"])
        lines.append(
            f"#{r['rental_id']} | <b>{r['item_name']}</b> — <b>{r['price_per_hour_rub']:,.0f} ₽/ч</b> на <b>{r['duration_hours']} ч.</b> (итого {total:,.0f} ₽)"
        )
        rows.append([InlineKeyboardButton(text=f"Взять аренду #{r['rental_id']}", callback_data=f"rent:take:{r['rental_id']}")])

    rows.append([InlineKeyboardButton(text="📤 Сдать свой крафт в аренду", callback_data="rent:create_prompt")])
    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="hub:root")])
    await send_inline_screen(cb, "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows))


@dp.callback_query(F.data.startswith("rent:take:"))
async def cb_rent_take(cb: CallbackQuery) -> None:
    rid = int(cb.data.split(":", 2)[2])
    ok, msg = await db.take_rental(cb.from_user.id, rid)
    await send_inline_screen(
        cb,
        msg,
        InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ К аренде", callback_data="hub:rentals")]]),
    )


@dp.callback_query(F.data == "rent:create_prompt")
async def cb_rent_create_prompt(cb: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(GameStates.rental_create_input)
    await send_inline_screen(
        cb,
        "Введите через пробел: <code>ID_крафт_предмета цена_за_1_час длительность_в_часах</code>\nПример: <code>jcraft_job_builder_r1 500 4</code>",
        InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="hub:rentals")]]),
    )


@dp.message(GameStates.rental_create_input)
async def msg_rent_create(message: Message, state: FSMContext) -> None:
    parts = message.text.strip().split()
    if len(parts) != 3:
        await message.answer("Формат: <code>ID_крафт_предмета цена_за_1_час длительность_в_часах</code>", parse_mode="HTML")
        return
    item_id, pph_s, hrs_s = parts
    try:
        pph = float(pph_s)
        hrs = int(hrs_s)
    except Exception:
        await message.answer("Цена и часы должны быть числами.")
        return
    ok, msg = await db.create_rental(message.from_user.id, item_id, pph, hrs)
    await state.clear()
    await message.answer(msg)


# ================= БИЗНЕСЫ (ПРОЦЕНТ В КАЗНУ ОТ ИГРОКОВ) =================

@dp.message(F.text == "🏢 Бизнесы")
async def menu_biz(message: Message, state: FSMContext) -> None:
    await state.clear()
    await db.ensure_user(message.from_user.id, message.from_user.username or "", message.from_user.full_name or "Игрок")
    lines = [
        "🏢 <b>Бизнесы</b>",
        "<i>Лимитированные бизнесы не дают бонусов к работам и ничего не отнимают у игроков — прибыль падает в казну как % от действий/заработка других игроков.</i>\n",
    ]
    rows = []
    for bid, b in BUSINESSES.items():
        if b.get("limited"):
            taken = await db.count_limited_business_owners(bid)
            treasury = await db.get_biz_treasury(bid)
            stype = b.get("source_type")
            if stype == "job":
                jname = JOBS.get(b["linked_job"], {}).get("name", "")
                src_desc = f"% от заработка на работе «{jname}» ({b['cut_pct']}%)"
            elif stype == "casino":
                src_desc = f"% от ставок в казино ({b['cut_pct']}%)"
            elif stype == "market":
                src_desc = f"% от покупок на рынке ({b['cut_pct']}%)"
            elif stype == "bank":
                src_desc = f"% от вкладов в банке ({b['cut_pct']}%)"
            else:
                src_desc = "Лимитированный"

            lim_str = f"Лимит: <b>{taken}/{b['limit']}</b> | {src_desc} | Казна: <b>{treasury:,.0f} ₽</b>"
        else:
            lim_str = "Нелимитированный"

        lines.append(f"• <b>{b['name']}</b> [<code>{bid}</code>] — <b>{b['price_rub']:,} ₽</b> | {lim_str}")
        rows.append([InlineKeyboardButton(text=f"Купить {b['name']} ({b['price_rub']:,}₽)", callback_data=f"biz:buy:{bid}")])

    rows.append([InlineKeyboardButton(text="💰 Вывести казну моих бизнесов", callback_data="biz:claim_menu")])
    await send_inline_screen(message, "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows), delete_prev=False)


@dp.callback_query(F.data.startswith("biz:buy:"))
async def cb_biz_buy(cb: CallbackQuery) -> None:
    bid = cb.data.split(":", 2)[2]
    b = BUSINESSES.get(bid)
    if not b:
        return
    user = await db.get_user(cb.from_user.id)
    if float(user["rub"]) < float(b["price_rub"]):
        await send_inline_screen(cb, "❌ Недостаточно рублей.", InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="👤 Профиль", callback_data="nav:profile")]]))
        return

    if b.get("limited"):
        taken = await db.count_limited_business_owners(bid)
        if taken >= int(b["limit"]):
            await send_inline_screen(cb, f"❌ Лимит бизнеса «{b['name']}» ({b['limit']}) исчерпан!", InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="👤 Профиль", callback_data="nav:profile")]]))
            return

    biz_map = dict(user["businesses"])
    biz_map[bid] = int(biz_map.get(bid, 0)) + 1
    await db.save_user_fields(cb.from_user.id, {
        "rub": round(float(user["rub"]) - float(b["price_rub"]), 2),
        "businesses": biz_map,
    })
    await send_inline_screen(
        cb,
        f"🏢 Вы купили бизнес «<b>{b['name']}</b>»!",
        InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🏢 Мои бизнесы", callback_data="nav:biz_owned")]]),
    )


@dp.callback_query(F.data == "biz:claim_menu")
async def cb_biz_claim_menu(cb: CallbackQuery) -> None:
    user = await db.get_user(cb.from_user.id)
    biz_map = user["businesses"]
    lines = ["💰 <b>Казна ваших лимитированных бизнесов</b>\n"]
    rows = []
    has_any = False
    for bid, cnt in biz_map.items():
        if cnt <= 0:
            continue
        b = BUSINESSES.get(bid)
        if b and b.get("limited"):
            has_any = True
            tr = await db.get_biz_treasury(bid)
            lines.append(f"• <b>{b['name']}</b>: в казне <b>{tr:,.2f} ₽</b>")
            rows.append([InlineKeyboardButton(text=f"Забрать казну: {b['name']}", callback_data=f"biz:claim:{bid}")])
    if not has_any:
        lines.append("У вас пока нет лимитированных бизнесов.")
    rows.append([InlineKeyboardButton(text="🏢 Мои бизнесы", callback_data="nav:biz_owned")])
    await send_inline_screen(cb, "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows))


@dp.callback_query(F.data.startswith("biz:claim:"))
async def cb_biz_claim(cb: CallbackQuery) -> None:
    bid = cb.data.split(":", 2)[2]
    ok, msg = await db.claim_biz_treasury(cb.from_user.id, bid)
    await send_inline_screen(
        cb,
        msg,
        InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ К казне бизнесов", callback_data="biz:claim_menu")]]),
    )


@dp.callback_query(F.data == "nav:biz_owned")
async def cb_biz_owned(cb: CallbackQuery) -> None:
    user = await db.get_user(cb.from_user.id)
    biz_map = user["businesses"]
    if not biz_map:
        text = "🏢 У вас пока нет бизнесов."
    else:
        lines = ["🏢 <b>Ваши бизнесы:</b>\n"]
        for bid, cnt in biz_map.items():
            b = BUSINESSES.get(bid)
            if b and cnt > 0:
                if b.get("limited"):
                    tr = await db.get_biz_treasury(bid)
                    lines.append(f"• <b>{b['name']}</b> [<code>{bid}</code>] x{cnt} (Лимит. · Казна: <b>{tr:,.0f} ₽</b>)")
                else:
                    lines.append(f"• <b>{b['name']}</b> [<code>{bid}</code>] x{cnt} (Нелимит.)")
        text = "\n".join(lines)
    await send_inline_screen(
        cb,
        text,
        InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="💰 Казна бизнесов", callback_data="biz:claim_menu")],
            [InlineKeyboardButton(text="👤 Профиль", callback_data="nav:profile")],
        ]),
    )


# ================= АУКЦИОН =================

@dp.message(F.text == "🏛 Аукцион")
async def menu_auction(message: Message, state: FSMContext) -> None:
    await state.clear()
    await db.settle_finished_auctions()
    async with aiosqlite.connect(db.db_path) as conn:
        conn.row_factory = aiosqlite.Row
        cur = await conn.execute("SELECT * FROM auctions WHERE status = 'active' ORDER BY auction_id DESC LIMIT 10")
        rows_db = await cur.fetchall()

    lines = [
        "🏛 <b>Аукцион лимитированных бизнесов</b>",
        f"Ставки принимаются в <b>рублях (₽)</b> и <b>долларах ($)</b> | Курс: <b>1 $ = {RUB_PER_USD:,.0f} ₽</b>\n",
    ]
    kb_rows = []
    if not rows_db:
        lines.append("Сейчас нет активных лотов на аукционе.")
    for a in rows_db:
        rem = format_duration(float(a["ends_at"]) - time.time())
        curr_sym = "₽" if a["currency"] == "RUB" else "$"
        lines.append(
            f"#{a['auction_id']} | <b>{a['biz_name']}</b> — текущая ставка <b>{a['current_bid']:,.2f} {curr_sym}</b> (осталось {rem})"
        )

    kb_rows.append([InlineKeyboardButton(text="💸 Сделать ставку", callback_data="auc:bid_prompt")])
    kb_rows.append([InlineKeyboardButton(text="📤 Выставить свой лимит-бизнес", callback_data="auc:create_prompt")])
    await send_inline_screen(message, "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=kb_rows), delete_prev=False)


@dp.callback_query(F.data == "auc:bid_prompt")
async def cb_auc_bid_prompt(cb: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(GameStates.auction_bid_input)
    await send_inline_screen(
        cb,
        f"Введите через пробел: <code>ID_аукциона ставка [RUB_или_USD]</code>\n"
        f"Курс: <b>1 $ = {RUB_PER_USD:,.0f} ₽</b>.\n"
        f"Пример: <code>1 150000</code> или <code>1 80 USD</code>",
        InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="👤 Профиль", callback_data="nav:profile")]]),
    )


@dp.message(GameStates.auction_bid_input)
async def msg_auc_bid(message: Message, state: FSMContext) -> None:
    parts = message.text.strip().split()
    if len(parts) not in (2, 3):
        await message.answer("Формат: <code>ID_аукциона ставка [RUB|USD]</code>", parse_mode="HTML")
        return
    try:
        aid = int(parts[0])
        raw_bid = float(parts[1].replace(",", "."))
    except Exception:
        await message.answer("Введите корректные числа.")
        return

    async with aiosqlite.connect(db.db_path) as conn:
        conn.row_factory = aiosqlite.Row
        cur = await conn.execute("SELECT currency FROM auctions WHERE auction_id = ? AND status = 'active'", (aid,))
        auc = await cur.fetchone()

    if not auc:
        await state.clear()
        await message.answer("Аукцион не найден или завершён.")
        return

    lot_curr = auc["currency"]
    bid_curr = parts[2].upper() if len(parts) == 3 else lot_curr
    if bid_curr not in ("RUB", "USD"):
        await message.answer("Валюта ставки должна быть RUB или USD.")
        return

    if bid_curr == lot_curr:
        final_bid = raw_bid
    elif bid_curr == "USD" and lot_curr == "RUB":
        final_bid = round(raw_bid * RUB_PER_USD, 2)
    else:
        final_bid = round(raw_bid / RUB_PER_USD, 2)

    ok, msg = await db.place_auction_bid(message.from_user.id, aid, final_bid)
    await state.clear()
    await message.answer(msg)


@dp.callback_query(F.data == "auc:create_prompt")
async def cb_auc_create_prompt(cb: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(GameStates.auction_create_input)
    await send_inline_screen(
        cb,
        "Введите через пробел: <code>ID_лимит_бизнеса RUB_или_USD стартовая_цена [часы]</code>\n"
        "Пример: <code>biz_casino RUB 800000 24</code> или <code>biz_market USD 200 24</code>",
        InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="👤 Профиль", callback_data="nav:profile")]]),
    )


@dp.message(GameStates.auction_create_input)
async def msg_auc_create(message: Message, state: FSMContext) -> None:
    parts = message.text.strip().split()
    if len(parts) not in (3, 4):
        await message.answer("Формат: <code>ID_бизнеса RUB|USD стартовая_цена [часы]</code>", parse_mode="HTML")
        return
    biz_id, curr, price_s = parts[0], parts[1], parts[2]
    hrs = int(parts[3]) if len(parts) == 4 and parts[3].isdigit() else 24
    try:
        price = float(price_s.replace(",", "."))
    except Exception:
        await message.answer("Цена должна быть числом.")
        return
    ok, msg = await db.create_limited_business_auction(message.from_user.id, biz_id, curr, price, hrs)
    await state.clear()
    await message.answer(msg)


# ================= РЕЙТИНГИ (3 ОТДЕЛЬНЫХ РАЗДЕЛА, ТОП-10 + СВОЁ МЕСТО В КОНЦЕ) =================

def ratings_menu_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🏅 Рейтинг по очкам", callback_data="top:rating")],
        [InlineKeyboardButton(text="⚡ Рейтинг по энергии", callback_data="top:energy")],
        [InlineKeyboardButton(text="⏱ Рейтинг по онлайну", callback_data="top:online")],
    ])


async def build_single_rating_text(kind: str, viewer_id: int) -> str:
    users = await db.get_all_users()

    if kind == "rating":
        title = "🏅 <b>Рейтинг по очкам</b> (ТОП-10)"
        ordered = sorted(users, key=lambda x: db.calculate_rating(x), reverse=True)
        get_val = lambda u: f"{db.calculate_rating(u)}"
    elif kind == "energy":
        title = "⚡ <b>Рейтинг по потраченной энергии</b> (ТОП-10)"
        ordered = sorted(users, key=lambda x: int(x.get("spent_energy", 0)), reverse=True)
        get_val = lambda u: f"{int(u.get('spent_energy', 0))}"
    else:
        title = "⏱ <b>Рейтинг по времени онлайн</b> (ТОП-10)"
        ordered = sorted(users, key=lambda x: int(x.get("online_seconds", 0)), reverse=True)
        get_val = lambda u: format_duration(u.get("online_seconds", 0))

    lines = [title, ""]
    top10 = ordered[:10]
    if not top10:
        lines.append("Пока нет игроков.")
    else:
        for idx, x in enumerate(top10, 1):
            mark = " ← вы" if int(x["user_id"]) == int(viewer_id) else ""
            lines.append(f"{idx}. {x['full_name']} — <b>{get_val(x)}</b>{mark}")

    my_pos = next((i + 1 for i, x in enumerate(ordered) if int(x["user_id"]) == int(viewer_id)), None)
    my_user = next((x for x in ordered if int(x["user_id"]) == int(viewer_id)), None)
    if my_pos is not None and my_user is not None:
        lines.append(f"\n📍 <b>Ваше место:</b> #{my_pos} из {len(ordered)} — <b>{get_val(my_user)}</b>")

    return "\n".join(lines)


@dp.message(F.text == "🏆 Рейтинги")
async def menu_ratings(message: Message, state: FSMContext) -> None:
    await state.clear()
    u = message.from_user
    await db.ensure_user(u.id, u.username or "", u.full_name or "Игрок")
    await send_inline_screen(
        message,
        "🏆 <b>Рейтинги игроков</b>\nВыберите категорию рейтинга:",
        ratings_menu_kb(),
        delete_prev=False,
    )


@dp.callback_query(F.data.startswith("top:"))
async def cb_top_category(cb: CallbackQuery) -> None:
    kind = cb.data.split(":", 1)[1]
    await db.ensure_user(cb.from_user.id, cb.from_user.username or "", cb.from_user.full_name or "Игрок")
    text = await build_single_rating_text(kind, cb.from_user.id)
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🏅 Очки", callback_data="top:rating"), InlineKeyboardButton(text="⚡ Энергия", callback_data="top:energy")],
        [InlineKeyboardButton(text="⏱ Онлайн", callback_data="top:online"), InlineKeyboardButton(text="⬅️ К выбору", callback_data="top:menu")],
    ])
    await send_inline_screen(cb, text, kb)


@dp.callback_query(F.data == "top:menu")
async def cb_top_menu(cb: CallbackQuery) -> None:
    await send_inline_screen(cb, "🏆 <b>Рейтинги игроков</b>\nВыберите категорию рейтинга:", ratings_menu_kb())


# ================= ГАЙДЫ =================

@dp.message(F.text == "📖 Гайды")
async def menu_guides(message: Message, state: FSMContext) -> None:
    await state.clear()
    text = (
        "📖 <b>Гайды и механики</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "💼 <b>Работы и выносливость:</b>\n"
        "• Для новичков (<b>Шахта, Завод, Ферма</b>) — своя выносливость и ресурсы\n"
        "• Для основы (<b>Строитель, Дальнобойщик, Инкассатор, Автомеханик, Дилер, Хакер</b>) — своя выносливость\n"
        "• При провале зарплаты КД срабатывает в <b>100%</b> случаев\n\n"
        "🔨 <b>Крафт по работам (5 редкостей):</b>\n"
        "• Выбираешь работу, редкость (<b>Обычный, Редкий, Эпический, Легендарный, Мифический</b>) падает рандомно\n\n"
        "🎰 <b>Казино:</b>\n"
        "• Кости и Блэкджек за рубли\n\n"
        "🏢 <b>Лимитированные бизнесы:</b>\n"
        "• 6 бизнесов под работы + <b>Казино</b>, <b>Маркет</b> и <b>Банк</b> — получают % от действий/заработка игроков в казну\n\n"
        "🏛 <b>Аукцион:</b>\n"
        f"• Ставки в <b>рублях (₽)</b> и <b>долларах ($)</b>, курс: <b>1 $ = {RUB_PER_USD:,.0f} ₽</b>"
    )
    await send_inline_screen(message, text, delete_prev=False)


# ================= АДМИНКА =================

@dp.message(F.text == "🛠 Админка")
async def menu_admin(message: Message, state: FSMContext) -> None:
    await state.clear()
    if message.from_user.id not in ADMIN_IDS:
        await message.answer("⛔ Доступ только для администратора.")
        return
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📋 Справочник всех ID предметов", callback_data="adm:catalog")],
        [InlineKeyboardButton(text="🎁 Выдать себе", callback_data="adm:give_self_prompt")],
        [InlineKeyboardButton(text="👤 Выдать другому", callback_data="adm:give_other_prompt")],
    ])
    await send_inline_screen(message, "🛠 <b>Админ-панель</b>", kb, delete_prev=False)


@dp.callback_query(F.data == "adm:catalog")
async def cb_adm_catalog(cb: CallbackQuery) -> None:
    if cb.from_user.id not in ADMIN_IDS:
        return
    cat = get_all_items_catalog()
    lines = ["📋 <b>Справочник ID предметов:</b>\n"]
    for iid, info in list(cat.items())[:45]:
        lines.append(f"• <code>{iid}</code> — {info['name']} ({info['category']})")
    if len(cat) > 45:
        lines.append(f"<i>...и ещё {len(cat) - 45} позиций.</i>")
    await send_inline_screen(cb, "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ В админку", callback_data="adm:back")]]))


@dp.callback_query(F.data == "adm:back")
async def cb_adm_back(cb: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📋 Справочник всех ID предметов", callback_data="adm:catalog")],
        [InlineKeyboardButton(text="🎁 Выдать себе", callback_data="adm:give_self_prompt")],
        [InlineKeyboardButton(text="👤 Выдать другому", callback_data="adm:give_other_prompt")],
    ])
    await send_inline_screen(cb, "🛠 <b>Админ-панель</b>", kb)


@dp.callback_query(F.data == "adm:give_self_prompt")
async def cb_adm_give_self_prompt(cb: CallbackQuery, state: FSMContext) -> None:
    if cb.from_user.id not in ADMIN_IDS:
        return
    await state.set_state(GameStates.admin_give_self)
    await send_inline_screen(
        cb,
        "🎁 <b>Выдать себе</b>\n"
        "Форматы:\n"
        "• <code>rub 50000</code>\n"
        "• <code>usd 500</code>\n"
        "• <code>stars 100</code>\n"
        "• <code>energy 100</code>\n"
        "• <code>item res_iron 20</code>\n"
        "• <code>car car_prem_01</code>\n"
        "• <code>house house_c5 1</code>\n"
        "• <code>biz biz_casino 1</code>",
        InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ В админку", callback_data="adm:back")]]),
    )


async def apply_admin_grant(target_user_id: int, parts: List[str]) -> str:
    user = await db.get_user(target_user_id)
    if not user:
        return "❌ Игрок с таким ID не найден."
    kind = parts[0].lower()

    if kind == "rub" and len(parts) == 2:
        val = float(parts[1])
        await db.save_user_fields(target_user_id, {"rub": round(float(user["rub"]) + val, 2)})
        return f"✅ Выдано <b>{val:,.2f} ₽</b> игроку <code>{target_user_id}</code>."
    if kind == "usd" and len(parts) == 2:
        val = float(parts[1])
        await db.save_user_fields(target_user_id, {"usd": round(float(user["usd"]) + val, 2)})
        return f"✅ Выдано <b>{val:,.2f} $</b> игроку <code>{target_user_id}</code>."
    if kind == "stars" and len(parts) == 2:
        val = int(parts[1])
        await db.save_user_fields(target_user_id, {"stars": int(user["stars"]) + val})
        return f"✅ Выдано <b>{val} ⭐</b> игроку <code>{target_user_id}</code>."
    if kind == "energy" and len(parts) == 2:
        val = int(parts[1])
        new_r = min(int(user["rookie_max_energy"]), int(user["rookie_energy"]) + val)
        new_m = min(int(user["main_max_energy"]), int(user["main_energy"]) + val)
        await db.save_user_fields(target_user_id, {"rookie_energy": new_r, "main_energy": new_m})
        return f"✅ Выносливость игрока <code>{target_user_id}</code> пополнена (+{val})."
    if kind == "item" and len(parts) == 3:
        item_id, qty = parts[1], int(parts[2])
        if item_id not in get_all_items_catalog():
            return "❌ Неизвестный ID предмета."
        inv = dict(user["inventory"])
        inv[item_id] = int(inv.get(item_id, 0)) + qty
        await db.save_user_fields(target_user_id, {"inventory": inv})
        return f"✅ Выдан предмет <code>{item_id}</code> x{qty} игроку <code>{target_user_id}</code>."
    if kind == "car" and len(parts) == 2:
        car_id = parts[1]
        if car_id not in CARS:
            return "❌ Неизвестный ID машины."
        cars = list(user["cars"])
        if car_id not in cars:
            cars.append(car_id)
        await db.save_user_fields(target_user_id, {"cars": cars})
        return f"✅ Выдана машина <code>{car_id}</code> игроку <code>{target_user_id}</code>."
    if kind == "house" and len(parts) == 3:
        hid, qty = parts[1], int(parts[2])
        if hid not in HOUSES:
            return "❌ Неизвестный ID дома."
        houses = dict(user["houses"])
        houses[hid] = int(houses.get(hid, 0)) + qty
        await db.save_user_fields(target_user_id, {"houses": houses})
        return f"✅ Выдан дом <code>{hid}</code> x{qty} игроку <code>{target_user_id}</code>."
    if kind == "biz" and len(parts) == 3:
        bid, qty = parts[1], int(parts[2])
        if bid not in BUSINESSES:
            return "❌ Неизвестный ID бизнеса."
        biz = dict(user["businesses"])
        biz[bid] = int(biz.get(bid, 0)) + qty
        await db.save_user_fields(target_user_id, {"businesses": biz})
        return f"✅ Выдан бизнес <code>{bid}</code> x{qty} игроку <code>{target_user_id}</code>."

    return "❌ Неверный формат команды выдачи."


@dp.message(GameStates.admin_give_self)
async def msg_adm_give_self(message: Message, state: FSMContext) -> None:
    if message.from_user.id not in ADMIN_IDS:
        return
    parts = message.text.strip().split()
    res = await apply_admin_grant(message.from_user.id, parts)
    await state.clear()
    await message.answer(res, parse_mode="HTML")


@dp.callback_query(F.data == "adm:give_other_prompt")
async def cb_adm_give_other_prompt(cb: CallbackQuery, state: FSMContext) -> None:
    if cb.from_user.id not in ADMIN_IDS:
        return
    await state.set_state(GameStates.admin_give_other)
    await send_inline_screen(
        cb,
        "👤 <b>Выдать другому</b>\n"
        "Формат: <code>ID_игрока тип аргументы...</code>\n"
        "Примеры:\n"
        "• <code>123456789 rub 100000</code>\n"
        "• <code>123456789 item res_iron 10</code>\n"
        "• <code>123456789 car car_mid_01</code>",
        InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ В админку", callback_data="adm:back")]]),
    )


@dp.message(GameStates.admin_give_other)
async def msg_adm_give_other(message: Message, state: FSMContext) -> None:
    if message.from_user.id not in ADMIN_IDS:
        return
    parts = message.text.strip().split()
    if len(parts) < 3 or not parts[0].isdigit():
        await message.answer("Формат: <code>ID_игрока тип аргументы...</code>", parse_mode="HTML")
        return
    target_id = int(parts[0])
    await db.ensure_user(target_id, "", f"Игрок {target_id}")
    res = await apply_admin_grant(target_id, parts[1:])
    await state.clear()
    await message.answer(res, parse_mode="HTML")


# ================= HEALTH SERVER ДЛЯ RENDER =================

async def _health_handler(request: web.Request) -> web.Response:
    return web.Response(text="OK")


async def start_health_server() -> None:
    port = int(os.getenv("PORT", "10000"))
    app = web.Application()
    app.router.add_get("/", _health_handler)
    app.router.add_get("/health", _health_handler)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()


async def main() -> None:
    if not BOT_TOKEN:
        raise RuntimeError("Не задана переменная окружения BOT_TOKEN!")
    await db.init()
    await start_health_server()
    bot = Bot(token=BOT_TOKEN)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
