import asyncio
import logging
import os
import random

from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart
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

logging.basicConfig(level=logging.INFO)
dp = Dispatcher()

CRAFT_COST_RUB = 1000

# Шансы крафта в процентах (сумма = 100.00%):
# Мифик: 0.01%, Легенда: 1.00%, Эпик: 5.00%, Редкий: 30.00%, Обычный: 50.00%, Ничего: 13.99%
CRAFT_TABLE = [
    ("mythic", "⚡ Мифический предмет", 0.01),
    ("legendary", "🔥 Легендарный предмет", 1.00),
    ("epic", "💜 Эпический предмет", 5.00),
    ("rare", "💙 Редкий предмет", 30.00),
    ("common", "🤍 Обычный предмет", 50.00),
    ("none", "💨 Ничего не выпало", 13.99),
]

LIMITED_BIZ_INFO = {
    "casino": (
        "🎰 <b>Казино</b> (1 на сервер)\n"
        "Прибыль идёт с проигрышей игроков и комиссий казино. "
        "Если занято — купить нельзя, пока владелец сам не продаст."
    ),
    "bank": (
        "🏦 <b>Банк</b> (1 на сервер)\n"
        "Забирает 1% с депозита и дополнительно получает сверху 1% от суммы депозитов. "
        "Лишний процент у других игроков не отнимается."
    ),
    "taxi": (
        "🚕 <b>Таксопарк</b> (1 на сервер)\n"
        "Получает часть денег сверху с заказов — у новичков выплаты не режутся."
    ),
    "freight": (
        "🚛 <b>Грузовой парк (КАМАЗы)</b> (1 на сервер)\n"
        "Получает бонус сверху с заказов дальнобойщиков и аренды КАМАЗов."
    ),
    "construction": (
        "🏗 <b>Строительная компания</b> (1 на сервер)\n"
        "Для строителей и старших смен — получает бонус сверху со строек."
    ),
    "dealership": (
        "🚘 <b>Автосалон</b> (1 на сервер)\n"
        "Для высших работ — получает бонус сверху со старших смен."
    ),
    "market": (
        "🛒 <b>Маркет</b> (1 на сервер)\n"
        "Получает 5% комиссии со сделок на рынке."
    ),
}


def menu_reply_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="👤 Профиль"), KeyboardButton(text="🔨 Крафт")],
            [KeyboardButton(text="📖 Гайд"), KeyboardButton(text="🏢 Бизнесы")],
        ],
        resize_keyboard=True,
    )


def home_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="👤 Профиль", callback_data="go:profile"),
                InlineKeyboardButton(text=f"🔨 Крафт ({CRAFT_COST_RUB}р)", callback_data="go:craft"),
            ],
            [
                InlineKeyboardButton(text="📖 Гайд", callback_data="go:guide"),
                InlineKeyboardButton(text="🏢 Бизнесы", callback_data="go:biz"),
            ],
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
        "Выбери раздел:"
    )


def profile_text(uid: int, uname: str | None) -> str:
    u = db.ensure_user(uid, uname)
    with db.get_connection() as conn:
        inv = conn.execute(
            "SELECT item_key, qty FROM inventory WHERE user_id = ? AND qty > 0",
            (uid,),
        ).fetchall()
    inv_txt = ", ".join(f"{r['item_key']} x{r['qty']}" for r in inv) if inv else "пусто"
    return (
        f"👤 <b>Профиль</b>\n"
        f"Ур.: <b>{u['level']}</b> | Опыт: <b>{u['xp']}</b>\n"
        f"Рубли: <b>{u['balance']} руб.</b> | Доллары: <b>{u['dollars']} $</b>\n"
        f"Банк: <b>{u['bank']} руб.</b>\n"
        f"Предметы: <b>{inv_txt}</b>"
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


def guide_main_text() -> str:
    chances = "\n".join(f"• {title} — <b>{chance}%</b>" for _, title, chance in CRAFT_TABLE)
    return (
        "📖 <b>ПОЛНЫЙ ГАЙД</b>\n"
        "──────────────────────\n"
        f"<b>Крафт ({CRAFT_COST_RUB} руб.):</b>\n{chances}\n\n"
        "<b>Банк:</b>\n"
        "• 1% с депозита + сверху 1% от суммы депозитов владельцу банка.\n"
        "• У других игроков лишнее не списывается.\n\n"
        "<b>Лимитированные бизнесы:</b>\n"
        "• Строго 1 на сервер. Если занят — купить нельзя, пока владелец сам не продаст.\n\n"
        "<b>Доллары ($):</b>\n"
        "• Покупку за Telegram Stars подключим следующим этапом."
    )


def biz_list_kb() -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(text="🎰 Казино", callback_data="gbiz:casino"), InlineKeyboardButton(text="🏦 Банк", callback_data="gbiz:bank")],
        [InlineKeyboardButton(text="🚕 Таксопарк", callback_data="gbiz:taxi"), InlineKeyboardButton(text="🚛 КАМАЗы", callback_data="gbiz:freight")],
        [InlineKeyboardButton(text="🏗 Стройка", callback_data="gbiz:construction"), InlineKeyboardButton(text="🚘 Автосалон", callback_data="gbiz:dealership")],
        [InlineKeyboardButton(text="🛒 Маркет", callback_data="gbiz:market")],
        [InlineKeyboardButton(text="⬅️ Назад", callback_data="go:home")],
    ]
    return InlineKeyboardMarkup(inline_keyboard=rows)


@dp.message(CommandStart())
async def cmd_start(msg: Message) -> None:
    db.init_db()
    db.ensure_user(msg.from_user.id, msg.from_user.username)
    await msg.answer(home_text(), reply_markup=menu_reply_kb(), parse_mode="HTML")
    await msg.answer("Быстрое меню:", reply_markup=home_kb())


@dp.callback_query(F.data == "go:home")
async def cb_home(call: CallbackQuery) -> None:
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
    await call.message.edit_text(guide_main_text(), reply_markup=back_kb(), parse_mode="HTML")
    await call.answer()


@dp.callback_query(F.data == "go:biz")
async def cb_biz(call: CallbackQuery) -> None:
    await call.message.edit_text(
        "🏢 <b>Бизнесы сервера</b>\nНажми на бизнес, чтобы прочитать подробности:",
        reply_markup=biz_list_kb(),
        parse_mode="HTML",
    )
    await call.answer()


@dp.callback_query(F.data.startswith("gbiz:"))
async def cb_gbiz(call: CallbackQuery) -> None:
    key = call.data.split(":", 1)[1]
    with db.get_connection() as conn:
        row = conn.execute("SELECT owner_id, sell_price FROM unique_businesses WHERE biz_key = ?", (key,)).fetchone()
    if not row or row["owner_id"] is None:
        status = "🆓 Свободен"
    elif row["sell_price"] is not None:
        status = f"🏷 Владелец продаёт за {row['sell_price']} руб."
    else:
        status = "🔒 Занят на сервере"

    text = f"{LIMITED_BIZ_INFO.get(key, '')}\n\nСтатус: <b>{status}</b>"
    await call.message.edit_text(text, reply_markup=back_kb("go:biz"), parse_mode="HTML")
    await call.answer()


@dp.message(F.text)
async def on_text(msg: Message) -> None:
    low = (msg.text or "").strip().lower()
    uid, uname = msg.from_user.id, msg.from_user.username
    if "профиль" in low:
        await msg.answer(profile_text(uid, uname), reply_markup=back_kb(), parse_mode="HTML")
    elif "крафт" in low:
        await msg.answer(do_craft(uid), reply_markup=back_kb(), parse_mode="HTML")
    elif "гайд" in low:
        await msg.answer(guide_main_text(), reply_markup=back_kb(), parse_mode="HTML")
    elif "бизнес" in low:
        await msg.answer("🏢 <b>Бизнесы сервера</b>", reply_markup=biz_list_kb(), parse_mode="HTML")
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
