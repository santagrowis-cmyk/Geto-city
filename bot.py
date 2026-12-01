import asyncio
import logging
import os
import random
import time

from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart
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
from admin_donate import router as admin_donate_router
from businesses import credit_limited_biz, router as businesses_router
from jobs import router as jobs_router

logging.basicConfig(level=logging.INFO)
dp = Dispatcher()
dp.include_router(businesses_router)
dp.include_router(jobs_router)
dp.include_router(admin_donate_router)

CRAFT_COST_RUB = 1000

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
}


class MarketStates(StatesGroup):
    waiting_price = State()
    waiting_qty = State()


def compact_reply_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="👤 Профиль"), KeyboardButton(text="🛠 Работы")],
            [KeyboardButton(text="🔨 Крафт"), KeyboardButton(text="🏢 Бизнесы")],
            [KeyboardButton(text="🛒 Рынок"), KeyboardButton(text="📖 Гайд")],
        ],
        resize_keyboard=True,
    )


def home_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="👤 Профиль", callback_data="go:profile"),
                InlineKeyboardButton(text="🛠 Работы", callback_data="jb:list"),
            ],
            [
                InlineKeyboardButton(text=f"🔨 Крафт ({CRAFT_COST_RUB}р)", callback_data="go:craft"),
                InlineKeyboardButton(text="🏢 Бизнесы", callback_data="bz:list"),
            ],
            [
                InlineKeyboardButton(text="🏦 Банк", callback_data="bnk:open"),
                InlineKeyboardButton(text="🛒 Рынок", callback_data="go:mkt"),
            ],
            [
                InlineKeyboardButton(text="🎲 Кости (100р)", callback_data="go:dice"),
                InlineKeyboardButton(text="💵 Донат ($)", callback_data="dn:open"),
            ],
            [InlineKeyboardButton(text="📖 Полный гайд", callback_data="go:guide")],
        ]
    )


def back_kb(target: str = "go:home") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data=target)]]
    )


def home_text() -> str:
    return (
        "┏━━━━━━━━━━━━━━━━━━━━┓\n"
        "   🏙 <b>GETO CITY</b>\n"
        "┗━━━━━━━━━━━━━━━━━━━━┛\n"
        "Компактное меню — выбери раздел:"
    )


def profile_text(uid: int, uname: str | None) -> str:
    u = db.ensure_user(uid, uname)
    with db.get_connection() as conn:
        inv = conn.execute(
            "SELECT item_key, qty FROM inventory WHERE user_id = ? AND qty > 0", (uid,)
        ).fetchall()
    inv_txt = ", ".join(f"{ITEM_TITLES.get(r['item_key'], r['item_key'])} x{r['qty']}" for r in inv) or "пусто"
    return (
        f"👤 <b>Профиль</b>\n"
        f"Ур.: <b>{u['level']}</b> | Опыт: <b>{u['xp']}</b>\n"
        f"Рубли: <b>{u['balance']} руб.</b> | Доллары: <b>{u['dollars']} $</b>\n"
        f"Банк: <b>{u['bank']} руб.</b>\n"
        f"Инвентарь: <b>{inv_txt}</b>"
    )


def do_craft(uid: int) -> str:
    u = db.ensure_user(uid)
    if int(u["balance"]) < CRAFT_COST_RUB:
        return f"❌ Нужно <b>{CRAFT_COST_RUB} руб.</b> для крафта."

    with db.get_connection() as conn:
        conn.execute(
            "UPDATE users SET balance = balance - ? WHERE user_id = ?",
            (CRAFT_COST_RUB, uid),
        )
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
    return (
        "📖 <b>ПОЛНЫЙ ГАЙД</b>\n"
        "──────────────────────\n"
        f"<b>Крафт ({CRAFT_COST_RUB} руб.):</b>\n{chances}\n\n"
        "<b>Банк:</b>\n"
        "• 1% с депозита + сверху 1% от суммы депозитов владельцу банка.\n"
        "• У других игроков лишнее не списывается.\n\n"
        "<b>Лимитированные бизнесы:</b>\n"
        "• Казино, Банк, Таксопарк, Грузовой парк, Стройкомпания, Автосалон, Маркет — строго 1 на сервер.\n"
        "• Если занят — купить нельзя, пока владелец сам не продаст.\n\n"
        "<b>Рынок и Донат:</b>\n"
        "• На рынке можно выставлять предметы (комиссия маркета 5% идёт его владельцу).\n"
        "• Донат-валюта — доллары ($); оплату через Telegram Stars докрутим следующим шагом."
    )


async def show_market(msg: Message, uid: int, edit: bool = False) -> None:
    with db.get_connection() as conn:
        lots = conn.execute("SELECT * FROM craft_market_lots ORDER BY lot_id DESC LIMIT 8").fetchall()
        inv = conn.execute("SELECT item_key, qty FROM inventory WHERE user_id = ? AND qty > 0", (uid,)).fetchall()

    lines = ["🛒 <b>РЫНОК ПРЕДМЕТОВ</b> (5% маркету)"]
    rows = []
    for lot in lots:
        nm = ITEM_TITLES.get(lot["item_key"], lot["item_key"])
        lines.append(f"#{lot['lot_id']} {nm}: {lot['qty']} шт. по {lot['price_per_unit']}р")
        if int(lot["seller_id"]) != uid:
            rows.append([InlineKeyboardButton(text=f"Купить 1 шт. #{lot['lot_id']} ({lot['price_per_unit']}р)", callback_data=f"mkb:{lot['lot_id']}")])

    for r in inv:
        nm = ITEM_TITLES.get(r["item_key"], r["item_key"])
        rows.append([InlineKeyboardButton(text=f"Выставить {nm} (есть {r['qty']})", callback_data=f"mks:{r['item_key']}")])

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
    await msg.answer(home_text(), reply_markup=compact_reply_kb(), parse_mode="HTML")
    await msg.answer("Меню:", reply_markup=home_kb())


@dp.callback_query(F.data == "go:home")
async def cb_home(call: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await call.message.edit_text(home_text(), reply_markup=home_kb(), parse_mode="HTML")
    await call.answer()


@dp.callback_query(F.data == "go:profile")
async def cb_profile(call: CallbackQuery) -> None:
    await call.message.edit_text(
        profile_text(call.from_user.id, call.from_user.username),
        reply_markup=back_kb(),
        parse_mode="HTML",
    )
    await call.answer()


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


@dp.callback_query(F.data == "go:mkt")
async def cb_mkt(call: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await show_market(call.message, call.from_user.id, edit=True)
    await call.answer()


@dp.callback_query(F.data.startswith("mks:"))
async def cb_mks(call: CallbackQuery, state: FSMContext) -> None:
    await state.update_data(m_item=call.data.split(":")[1])
    await state.set_state(MarketStates.waiting_price)
    await call.message.edit_text("Шаг 1/2: введи цену за 1 шт. числом:")
    await call.answer()


@dp.message(MarketStates.waiting_price)
async def msg_mkt_price(msg: Message, state: FSMContext) -> None:
    if not msg.text or not msg.text.strip().isdigit() or int(msg.text.strip()) <= 0:
        await msg.answer("Введи положительное число.")
        return
    await state.update_data(m_price=int(msg.text.strip()))
    await state.set_state(MarketStates.waiting_qty)
    await msg.answer("Шаг 2/2: введи количество штук:")


@dp.message(MarketStates.waiting_qty)
async def msg_mkt_qty(msg: Message, state: FSMContext) -> None:
    if not msg.text or not msg.text.strip().isdigit() or int(msg.text.strip()) <= 0:
        await msg.answer("Введи положительное число.")
        return
    qty = int(msg.text.strip())
    uid = msg.from_user.id
    d = await state.get_data()
    with db.get_connection() as conn:
        r = conn.execute("SELECT qty FROM inventory WHERE user_id=? AND item_key=?", (uid, d["m_item"])).fetchone()
    if not r or int(r["qty"]) < qty:
        await msg.answer("Не хватает штук.")
        return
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
    lot_id = int(call.data.split(":")[1])
    uid = call.from_user.id
    with db.get_connection() as conn:
        lot = conn.execute("SELECT * FROM craft_market_lots WHERE lot_id=?", (lot_id,)).fetchone()
        if not lot or int(lot["seller_id"]) == uid:
            return
        pr = int(lot["price_per_unit"])
        if int(db.ensure_user(uid)["balance"]) < pr:
            await call.answer("Не хватает рублей!", show_alert=True)
            return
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
    uid = call.from_user.id
    bet = 100
    if int(db.ensure_user(uid)["balance"]) < bet:
        await call.answer("Нужно минимум 100 руб.!", show_alert=True)
        return
    with db.get_connection() as conn:
        conn.execute("UPDATE users SET balance = balance - ? WHERE user_id = ?", (bet, uid))
        conn.commit()
    p, d = random.randint(2, 12), random.randint(2, 12)
    if p > d:
        win = bet * 2
        with db.get_connection() as conn:
            conn.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (win, uid))
            conn.commit()
        res = f"🎲 Победа {p} vs {d}! +{bet} руб."
    elif p == d:
        with db.get_connection() as conn:
            conn.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (bet, uid))
            conn.commit()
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
        await msg.answer(profile_text(uid, uname), reply_markup=back_kb(), parse_mode="HTML")
    elif "крафт" in low:
        await msg.answer(do_craft(uid), reply_markup=back_kb(), parse_mode="HTML")
    elif "гайд" in low:
        await msg.answer(guide_text(), reply_markup=back_kb(), parse_mode="HTML")
    elif "бизнес" in low:
        from businesses import biz_list_kb
        await msg.answer("🏢 <b>Бизнесы</b>", reply_markup=biz_list_kb(), parse_mode="HTML")
    elif "рынок" in low:
        await show_market(msg, uid, edit=False)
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
