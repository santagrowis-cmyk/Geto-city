import asyncio
import time
from aiogram import F, Router
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup

import database as db
from businesses import credit_limited_biz

router = Router()

JOBS = {
    1: {"title": "⛏ Шахта", "sec": 3, "cd": 5, "pay": 150, "xp": 40, "biz": None},
    8: {"title": "🧱 Строитель", "sec": 4, "cd": 6, "pay": 1200, "xp": 220, "biz": "construction"},
    10: {"title": "🚛 Дальнобойщик", "sec": 5, "cd": 7, "pay": 2000, "xp": 320, "biz": "freight"},
    20: {"title": "🚘 Менеджер автосалона", "sec": 6, "cd": 8, "pay": 9500, "xp": 1200, "biz": "dealership"},
}

cd_until: dict[int, float] = {}
busy: set[int] = set()


def _add_xp_rub(uid: int, rub: int, xp_gain: int) -> str:
    u = db.ensure_user(uid)
    bal = int(u["balance"]) + rub
    lvl = int(u["level"])
    xp = int(u["xp"]) + xp_gain
    leveled = []
    while lvl < 20 and xp >= 120 + (lvl - 1) * 140:
        xp -= 120 + (lvl - 1) * 140
        lvl += 1
        leveled.append(lvl)
    with db.get_connection() as conn:
        conn.execute(
            "UPDATE users SET balance = ?, level = ?, xp = ? WHERE user_id = ?",
            (bal, lvl, xp, uid),
        )
        conn.commit()
    return "".join(f"\n🎉 <b>Новый уровень: {l}!</b>" for l in leveled)


@router.callback_query(F.data == "jb:list")
async def cb_jb_list(call: CallbackQuery) -> None:
    lvl = int(db.ensure_user(call.from_user.id, call.from_user.username)["level"])
    lines = [f"🛠 <b>Работы</b> (твой уровень: <b>{lvl}</b>)"]
    rows = []
    for req_l, j in JOBS.items():
        mark = "✅" if lvl >= req_l else "🔒"
        lines.append(f"{mark} [{req_l} ур.] {j['title']} — {j['pay']}р ({j['sec']}с)")
        rows.append([InlineKeyboardButton(text=f"{mark} {j['title']}", callback_data=f"jb:do:{req_l}")])
    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="go:home")])
    await call.message.edit_text("\n".join(lines), reply_markup=InlineKeyboardMarkup(inline_keyboard=rows), parse_mode="HTML")
    await call.answer()


@router.callback_query(F.data.startswith("jb:do:"))
async def cb_jb_do(call: CallbackQuery) -> None:
    req_l = int(call.data.split(":")[2])
    uid = call.from_user.id
    u = db.ensure_user(uid, call.from_user.username)
    if int(u["level"]) < req_l:
        await call.answer(f"Нужен {req_l} уровень!", show_alert=True)
        return
    if uid in busy:
        await call.answer("Ты уже на смене!", show_alert=True)
        return
    now = time.time()
    if now < cd_until.get(uid, 0.0):
        await call.answer(f"КД ещё {cd_until[uid] - now:.1f}с", show_alert=True)
        return

    j = JOBS[req_l]
    busy.add(uid)
    await call.answer()
    await call.message.edit_text(f"⏳ <b>{j['title']}</b> — смена {j['sec']} сек...", parse_mode="HTML")
    try:
        await asyncio.sleep(float(j["sec"]))
    finally:
        busy.discard(uid)

    cd_until[uid] = time.time() + float(j["cd"])
    if j["biz"]:
        # Бонус владельцу лимитированного бизнеса идёт сверху, не урезая выплату работнику
        credit_limited_biz(j["biz"], int(round(j["pay"] * 0.05)))
    if req_l > 1:
        credit_limited_biz("taxi", int(round(j["pay"] * 0.03)))

    lvl_txt = _add_xp_rub(uid, int(j["pay"]), int(j["xp"]))
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="⬅️ Назад к работам", callback_data="jb:list")],
            [InlineKeyboardButton(text="🏠 В меню", callback_data="go:home")],
        ]
    )
    await call.message.edit_text(
        f"✅ <b>{j['title']}</b>\n💵 +{j['pay']} руб. | ✨ +{j['xp']} XP | ⏱ КД {j['cd']}с{lvl_txt}",
        reply_markup=kb,
        parse_mode="HTML",
    )
