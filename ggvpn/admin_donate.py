from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

import database as db

router = Router()

DONATE_SHOP = {
    "rub_15k": {"title": "💵 15 000 руб.", "usd": 5, "rub": 15000, "food": 0},
    "food_10": {"title": "🍔🍖 Хавчик (10+10)", "usd": 4, "rub": 0, "food": 10},
}


@router.message(Command("admin"))
async def cmd_admin(msg: Message) -> None:
    db.ensure_user(msg.from_user.id, msg.from_user.username)
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="+50 000 руб.", callback_data="ad:r:50000"),
                InlineKeyboardButton(text="+100 $", callback_data="ad:d:100"),
            ],
            [
                InlineKeyboardButton(text="Уровень 20", callback_data="ad:l:20"),
                InlineKeyboardButton(text="⬅️ В меню", callback_data="go:home"),
            ],
        ]
    )
    await msg.answer("⚙️ <b>Админ-панель</b>", reply_markup=kb, parse_mode="HTML")


@router.callback_query(F.data.startswith("ad:"))
async def cb_admin(call: CallbackQuery) -> None:
    _, kind, val = call.data.split(":")
    uid = call.from_user.id
    iv = int(val)
    db.ensure_user(uid)
    with db.get_connection() as conn:
        if kind == "r":
            conn.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (iv, uid))
        elif kind == "d":
            conn.execute("UPDATE users SET dollars = dollars + ? WHERE user_id = ?", (iv, uid))
        elif kind == "l":
            conn.execute("UPDATE users SET level = ?, xp = 0 WHERE user_id = ?", (iv, uid))
        conn.commit()
    await call.answer("Выдано!", show_alert=True)


@router.callback_query(F.data == "dn:open")
async def cb_donate_open(call: CallbackQuery) -> None:
    usd = int(db.ensure_user(call.from_user.id, call.from_user.username)["dollars"])
    lines = [f"💵 <b>Магазин за доллары</b> | Баланс: <b>{usd} $</b>"]
    rows = []
    for k, it in DONATE_SHOP.items():
        lines.append(f"• {it['title']} — <b>{it['usd']} $</b>")
        rows.append([InlineKeyboardButton(text=f"{it['title']} ({it['usd']}$)", callback_data=f"dn:b:{k}")])
    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="go:home")])
    await call.message.edit_text("\n".join(lines), reply_markup=InlineKeyboardMarkup(inline_keyboard=rows), parse_mode="HTML")
    await call.answer()


@router.callback_query(F.data.startswith("dn:b:"))
async def cb_donate_buy(call: CallbackQuery) -> None:
    k = call.data.split(":")[2]
    uid = call.from_user.id
    it = DONATE_SHOP[k]
    if int(db.ensure_user(uid)["dollars"]) < int(it["usd"]):
        await call.answer("Не хватает долларов ($)! Выдай в /admin.", show_alert=True)
        return
    with db.get_connection() as conn:
        conn.execute("UPDATE users SET dollars = dollars - ? WHERE user_id = ?", (int(it["usd"]), uid))
        if it["rub"]:
            conn.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (int(it["rub"]), uid))
        if it["food"]:
            f = int(it["food"])
            conn.execute(
                "UPDATE users SET small_food = small_food + ?, big_food = big_food + ? WHERE user_id = ?",
                (f, f, uid),
            )
        conn.commit()
    await call.answer("Куплено!", show_alert=True)
    await cb_donate_open(call)
