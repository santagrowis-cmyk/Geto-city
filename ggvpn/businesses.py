import time
from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

import database as db

router = Router()

LIMITED_BIZ = {
    "casino": {"title": "🎰 Казино", "cost": 120000, "req_lvl": 1},
    "bank": {"title": "🏦 Банк", "cost": 180000, "req_lvl": 1},
    "taxi": {"title": "🚕 Таксопарк", "cost": 65000, "req_lvl": 1},
    "freight": {"title": "🚛 Грузовой парк", "cost": 95000, "req_lvl": 10},
    "construction": {"title": "🏗 Стройкомпания", "cost": 80000, "req_lvl": 8},
    "dealership": {"title": "🚘 Автосалон", "cost": 220000, "req_lvl": 20},
    "market": {"title": "🛒 Маркет", "cost": 110000, "req_lvl": 1},
}


class BizStates(StatesGroup):
    waiting_sell_price = State()
    waiting_deposit = State()


def credit_limited_biz(biz_key: str, amount: int) -> None:
    if amount <= 0:
        return
    with db.get_connection() as conn:
        row = conn.execute(
            "SELECT owner_id FROM unique_businesses WHERE biz_key = ?", (biz_key,)
        ).fetchone()
        if row and row["owner_id"] is not None:
            conn.execute(
                "UPDATE unique_businesses SET accrued = accrued + ? WHERE biz_key = ?",
                (amount, biz_key),
            )
            conn.commit()


def deposit_bank(uid: int, amount: int) -> tuple[int, int]:
    # 1% удерживается с депозита, ещё 1% идёт сверху владельцу банка
    fee = int(round(amount * 0.01)) if amount >= 100 else 0
    credited = amount - fee
    with db.get_connection() as conn:
        conn.execute(
            "UPDATE users SET balance = balance - ?, bank = bank + ? WHERE user_id = ?",
            (amount, credited, uid),
        )
        conn.commit()
    credit_limited_biz("bank", fee * 2)
    return credited, fee


def biz_menu_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="🎰 Казино", callback_data="bz:v:casino"),
                InlineKeyboardButton(text="🏦 Банк", callback_data="bz:v:bank"),
            ],
            [
                InlineKeyboardButton(text="🚕 Таксопарк", callback_data="bz:v:taxi"),
                InlineKeyboardButton(text="🚛 КАМАЗы", callback_data="bz:v:freight"),
            ],
            [
                InlineKeyboardButton(text="🏗 Стройка", callback_data="bz:v:construction"),
                InlineKeyboardButton(text="🚘 Автосалон", callback_data="bz:v:dealership"),
            ],
            [InlineKeyboardButton(text="🛒 Маркет", callback_data="bz:v:market")],
            [InlineKeyboardButton(text="⬅️ Назад", callback_data="go:home")],
        ]
    )


@router.callback_query(F.data == "bz:list")
async def cb_bz_list(call: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await call.message.edit_text(
        "🏢 <b>Лимитированные бизнесы (1 на сервер)</b>",
        reply_markup=biz_menu_kb(),
        parse_mode="HTML",
    )
    await call.answer()


@router.callback_query(F.data.startswith("bz:v:"))
async def cb_bz_view(call: CallbackQuery) -> None:
    key = call.data.split(":")[2]
    uid = call.from_user.id
    meta = LIMITED_BIZ[key]
    with db.get_connection() as conn:
        ub = conn.execute(
            "SELECT * FROM unique_businesses WHERE biz_key = ?", (key,)
        ).fetchone()

    oid = int(ub["owner_id"]) if ub and ub["owner_id"] is not None else None
    lvl = int(ub["level"]) if ub else 0
    acc = int(ub["accrued"]) if ub else 0
    sp = ub["sell_price"] if ub else None

    rows = []
    if oid is None:
        txt = (
            f"👑 <b>{meta['title']}</b>\n"
            f"Уровень от: <b>{meta['req_lvl']}</b> | Выкуп: <b>{meta['cost']} руб.</b>\n"
            "Статус: <b>🆓 Свободен</b>"
        )
        rows.append([InlineKeyboardButton(text=f"Выкупить ({meta['cost']}р)", callback_data=f"bz:buy:{key}")])
    elif oid == uid:
        txt = (
            f"👑 <b>{meta['title']}</b> (Ур. <b>{lvl}/5</b>)\n"
            f"Накоплено: <b>{acc} руб.</b>\n"
            f"Продажа: <b>{f'{sp} руб.' if sp else 'нет'}</b>"
        )
        rows.append([InlineKeyboardButton(text="💵 Забрать прибыль", callback_data=f"bz:col:{key}")])
        if lvl < 5:
            up_cost = int(round(meta["cost"] * (0.5 + lvl * 0.45)))
            rows.append([InlineKeyboardButton(text=f"⬆️ Ап {lvl + 1} ({up_cost}р)", callback_data=f"bz:up:{key}")])
        if sp is None:
            rows.append([InlineKeyboardButton(text="🏷 Продать бизнес", callback_data=f"bz:s1:{key}")])
        else:
            rows.append([InlineKeyboardButton(text="❌ Снять с продажи", callback_data=f"bz:s0:{key}")])
    elif sp is not None:
        txt = f"👑 <b>{meta['title']}</b>\nВладелец продаёт за <b>{sp} руб.</b>"
        rows.append([InlineKeyboardButton(text=f"Купить за {sp}р", callback_data=f"bz:bs:{key}")])
    else:
        txt = f"👑 <b>{meta['title']}</b>\n🔒 Уже занят на сервере. Второго такого нет."

    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="bz:list")])
    await call.message.edit_text(txt, reply_markup=InlineKeyboardMarkup(inline_keyboard=rows), parse_mode="HTML")
    await call.answer()


@router.callback_query(F.data.startswith("bz:buy:"))
async def cb_bz_buy(call: CallbackQuery) -> None:
    key = call.data.split(":")[2]
    uid = call.from_user.id
    u = db.ensure_user(uid, call.from_user.username)
    meta = LIMITED_BIZ[key]
    if int(u["level"]) < int(meta["req_lvl"]):
        await call.answer(f"Нужен {meta['req_lvl']} уровень!", show_alert=True)
        return
    if int(u["balance"]) < int(meta["cost"]):
        await call.answer("Не хватает рублей!", show_alert=True)
        return
    with db.get_connection() as conn:
        ub = conn.execute("SELECT owner_id FROM unique_businesses WHERE biz_key = ?", (key,)).fetchone()
        if ub and ub["owner_id"] is not None:
            await call.answer("Бизнес уже занят!", show_alert=True)
            return
        conn.execute("UPDATE users SET balance = balance - ? WHERE user_id = ?", (int(meta["cost"]), uid))
        conn.execute(
            "UPDATE unique_businesses SET owner_id = ?, level = 0, accrued = 0, sell_price = NULL WHERE biz_key = ?",
            (uid, key),
        )
        conn.commit()
    await call.answer("Бизнес куплен!", show_alert=True)
    await cb_bz_view(call)


@router.callback_query(F.data.startswith("bz:col:"))
async def cb_bz_collect(call: CallbackQuery) -> None:
    key = call.data.split(":")[2]
    uid = call.from_user.id
    with db.get_connection() as conn:
        ub = conn.execute("SELECT owner_id, accrued FROM unique_businesses WHERE biz_key = ?", (key,)).fetchone()
        if not ub or int(ub["owner_id"] or 0) != uid:
            return
        acc = int(ub["accrued"])
        conn.execute("UPDATE unique_businesses SET accrued = 0 WHERE biz_key = ?", (key,))
        conn.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (acc, uid))
        conn.commit()
    await call.answer(f"Забрано +{acc} руб.!", show_alert=True)
    await cb_bz_view(call)


@router.callback_query(F.data.startswith("bz:up:"))
async def cb_bz_up(call: CallbackQuery) -> None:
    key = call.data.split(":")[2]
    uid = call.from_user.id
    meta = LIMITED_BIZ[key]
    with db.get_connection() as conn:
        ub = conn.execute("SELECT owner_id, level FROM unique_businesses WHERE biz_key = ?", (key,)).fetchone()
        if not ub or int(ub["owner_id"] or 0) != uid or int(ub["level"]) >= 5:
            return
        lvl = int(ub["level"])
        cost = int(round(meta["cost"] * (0.5 + lvl * 0.45)))
        if int(db.ensure_user(uid)["balance"]) < cost:
            await call.answer("Не хватает рублей!", show_alert=True)
            return
        conn.execute("UPDATE users SET balance = balance - ? WHERE user_id = ?", (cost, uid))
        conn.execute("UPDATE unique_businesses SET level = ? WHERE biz_key = ?", (lvl + 1, key))
        conn.commit()
    await call.answer(f"Уровень {lvl + 1}!", show_alert=True)
    await cb_bz_view(call)


@router.callback_query(F.data.startswith("bz:s1:"))
async def cb_bz_sell_start(call: CallbackQuery, state: FSMContext) -> None:
    key = call.data.split(":")[2]
    await state.update_data(sell_key=key)
    await state.set_state(BizStates.waiting_sell_price)
    await call.message.edit_text("🏷 Введи цену продажи бизнеса числом:")
    await call.answer()


@router.message(BizStates.waiting_sell_price)
async def msg_bz_sell_price(msg: Message, state: FSMContext) -> None:
    if not msg.text or not msg.text.strip().isdigit() or int(msg.text.strip()) <= 0:
        await msg.answer("Введи положительное число.")
        return
    price = int(msg.text.strip())
    key = (await state.get_data())["sell_key"]
    with db.get_connection() as conn:
        conn.execute(
            "UPDATE unique_businesses SET sell_price = ? WHERE biz_key = ? AND owner_id = ?",
            (price, key, msg.from_user.id),
        )
        conn.commit()
    await state.clear()
    await msg.answer(f"✅ Выставлено на продажу за <b>{price} руб.</b>", parse_mode="HTML")


@router.callback_query(F.data.startswith("bz:s0:"))
async def cb_bz_sell_cancel(call: CallbackQuery) -> None:
    key = call.data.split(":")[2]
    with db.get_connection() as conn:
        conn.execute(
            "UPDATE unique_businesses SET sell_price = NULL WHERE biz_key = ? AND owner_id = ?",
            (key, call.from_user.id),
        )
        conn.commit()
    await call.answer("Снято с продажи!", show_alert=True)
    await cb_bz_view(call)


@router.callback_query(F.data.startswith("bz:bs:"))
async def cb_bz_buy_seller(call: CallbackQuery) -> None:
    key = call.data.split(":")[2]
    uid = call.from_user.id
    with db.get_connection() as conn:
        ub = conn.execute("SELECT owner_id, sell_price FROM unique_businesses WHERE biz_key = ?", (key,)).fetchone()
        if not ub or ub["sell_price"] is None or ub["owner_id"] is None:
            return
        oid, pr = int(ub["owner_id"]), int(ub["sell_price"])
        if int(db.ensure_user(uid)["balance"]) < pr:
            await call.answer("Не хватает рублей!", show_alert=True)
            return
        conn.execute("UPDATE users SET balance = balance - ? WHERE user_id = ?", (pr, uid))
        conn.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (pr, oid))
        conn.execute("UPDATE unique_businesses SET owner_id = ?, sell_price = NULL WHERE biz_key = ?", (uid, key))
        conn.commit()
    await call.answer("Бизнес перешёл к тебе!", show_alert=True)
    await cb_bz_view(call)


@router.callback_query(F.data == "bnk:open")
async def cb_bank_open(call: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    u = db.ensure_user(call.from_user.id, call.from_user.username)
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="+500", callback_data="bnk:d:500"),
                InlineKeyboardButton(text="+2000", callback_data="bnk:d:2000"),
                InlineKeyboardButton(text="✍️ Своя", callback_data="bnk:d:c"),
            ],
            [InlineKeyboardButton(text="💸 Снять всё", callback_data="bnk:w")],
            [InlineKeyboardButton(text="⬅️ Назад", callback_data="go:home")],
        ]
    )
    await call.message.edit_text(
        f"🏦 <b>Банк</b>\nНал: <b>{u['balance']} руб.</b> | В банке: <b>{u['bank']} руб.</b>",
        reply_markup=kb,
        parse_mode="HTML",
    )
    await call.answer()


@router.callback_query(F.data.startswith("bnk:d:"))
async def cb_bank_dep(call: CallbackQuery, state: FSMContext) -> None:
    val = call.data.split(":")[2]
    if val == "c":
        await state.set_state(BizStates.waiting_deposit)
        await call.message.edit_text("✍️ Введи сумму вклада:")
        await call.answer()
        return
    amt = int(val)
    uid = call.from_user.id
    if int(db.ensure_user(uid)["balance"]) < amt:
        await call.answer("Не хватает наличных!", show_alert=True)
        return
    net, fee = deposit_bank(uid, amt)
    await call.answer(f"Вложено +{net}р (1% ком.: {fee}р)", show_alert=True)
    await cb_bank_open(call, state)


@router.message(BizStates.waiting_deposit)
async def msg_bank_dep(msg: Message, state: FSMContext) -> None:
    if not msg.text or not msg.text.strip().isdigit() or int(msg.text.strip()) <= 0:
        await msg.answer("Введи положительное число.")
        return
    amt = int(msg.text.strip())
    uid = msg.from_user.id
    if int(db.ensure_user(uid)["balance"]) < amt:
        await msg.answer("Не хватает наличных.")
        return
    net, fee = deposit_bank(uid, amt)
    await state.clear()
    await msg.answer(f"✅ Зачислено <b>+{net} руб.</b> (ком. {fee} руб.)", parse_mode="HTML")


@router.callback_query(F.data == "bnk:w")
async def cb_bank_wd(call: CallbackQuery, state: FSMContext) -> None:
    uid = call.from_user.id
    bv = int(db.ensure_user(uid)["bank"])
    if bv <= 0:
        await call.answer("В банке пусто!", show_alert=True)
        return
    with db.get_connection() as conn:
        conn.execute("UPDATE users SET balance = balance + ?, bank = 0 WHERE user_id = ?", (bv, uid))
        conn.commit()
    await call.answer(f"Снято {bv} руб.!", show_alert=True)
    await cb_bank_open(call, state)
