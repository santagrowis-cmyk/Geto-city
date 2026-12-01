import sqlite3
import time

DB_PATH = "game_bot.db"
STAMINA_REGEN_SEC = 120  # +1 стамина каждые 2 минуты
MAX_LEVEL = 10

RARITY_ORDER = {
    "Обычный": 1,
    "Редкий": 2,
    "Эпический": 3,
    "Легендарный": 4,
    "Мифический": 5,
}

LEVEL_XP_THRESHOLDS = {
    1: 0,
    2: 120,
    3: 320,
    4: 620,
    5: 1050,
    6: 1650,
    7: 2450,
    8: 3500,
    9: 4850,
    10: 6500,
}


def calc_level(xp: int) -> tuple[int, int, int]:
    lvl = 1
    for l_num in range(1, MAX_LEVEL + 1):
        if xp >= LEVEL_XP_THRESHOLDS[l_num]:
            lvl = l_num
        else:
            break
    if lvl >= MAX_LEVEL:
        return MAX_LEVEL, max(0, xp - LEVEL_XP_THRESHOLDS[MAX_LEVEL]), 0
    cur_base = LEVEL_XP_THRESHOLDS[lvl]
    next_base = LEVEL_XP_THRESHOLDS[lvl + 1]
    return lvl, max(0, xp - cur_base), max(1, next_base - cur_base)


def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with get_conn() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                nickname TEXT DEFAULT 'Игрок',
                rub INTEGER DEFAULT 1000,
                usd INTEGER DEFAULT 0,
                bank INTEGER DEFAULT 0,
                xp INTEGER DEFAULT 0,
                starter_stamina INTEGER DEFAULT 100,
                max_starter_stamina INTEGER DEFAULT 100,
                work_stamina INTEGER DEFAULT 100,
                max_work_stamina INTEGER DEFAULT 100,
                last_stamina_ts REAL DEFAULT 0,
                last_bank_ts REAL DEFAULT 0,
                last_daily_ts REAL DEFAULT 0,
                daily_streak INTEGER DEFAULT 0,
                last_nick_ts REAL DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS job_cooldowns (
                user_id INTEGER,
                job_name TEXT,
                next_ts REAL DEFAULT 0,
                PRIMARY KEY (user_id, job_name)
            );

            CREATE TABLE IF NOT EXISTS equipped_job_items (
                user_id INTEGER,
                job_name TEXT,
                item_name TEXT,
                rarity TEXT,
                cd_reduction REAL DEFAULT 0.0,
                pay_mult REAL DEFAULT 1.0,
                PRIMARY KEY (user_id, job_name)
            );

            CREATE TABLE IF NOT EXISTS resources (
                user_id INTEGER,
                res_key TEXT,
                qty INTEGER DEFAULT 0,
                PRIMARY KEY (user_id, res_key)
            );

            CREATE TABLE IF NOT EXISTS inventory (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                name TEXT,
                rarity TEXT,
                sell_price INTEGER,
                job_name TEXT DEFAULT '',
                cd_reduction REAL DEFAULT 0.0,
                pay_mult REAL DEFAULT 1.0
            );

            CREATE TABLE IF NOT EXISTS user_businesses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                biz_key TEXT,
                name TEXT,
                hourly_income INTEGER,
                accrued INTEGER DEFAULT 0,
                last_collect_ts REAL
            );

            CREATE TABLE IF NOT EXISTS market (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                seller_id INTEGER,
                item_name TEXT,
                rarity TEXT,
                price INTEGER,
                job_name TEXT DEFAULT '',
                cd_reduction REAL DEFAULT 0.0,
                pay_mult REAL DEFAULT 1.0
            );

            CREATE TABLE IF NOT EXISTS dice_rooms (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                creator_id INTEGER,
                creator_name TEXT,
                bet INTEGER,
                max_players INTEGER DEFAULT 2,
                created_at REAL
            );

            CREATE TABLE IF NOT EXISTS dice_room_players (
                room_id INTEGER,
                user_id INTEGER,
                nickname TEXT,
                roll INTEGER,
                PRIMARY KEY (room_id, user_id)
            );
            """
        )

        u_cols = [r["name"] for r in conn.execute("PRAGMA table_info(users)").fetchall()]
        if "xp" not in u_cols:
            conn.execute("ALTER TABLE users ADD COLUMN xp INTEGER DEFAULT 0")
        if "starter_stamina" not in u_cols:
            conn.execute("ALTER TABLE users ADD COLUMN starter_stamina INTEGER DEFAULT 100")
        if "max_starter_stamina" not in u_cols:
            conn.execute("ALTER TABLE users ADD COLUMN max_starter_stamina INTEGER DEFAULT 100")
        if "work_stamina" not in u_cols:
            conn.execute("ALTER TABLE users ADD COLUMN work_stamina INTEGER DEFAULT 100")
        if "max_work_stamina" not in u_cols:
            conn.execute("ALTER TABLE users ADD COLUMN max_work_stamina INTEGER DEFAULT 100")

        inv_cols = [r["name"] for r in conn.execute("PRAGMA table_info(inventory)").fetchall()]
        if "job_name" not in inv_cols:
            conn.execute("ALTER TABLE inventory ADD COLUMN job_name TEXT DEFAULT ''")
        if "cd_reduction" not in inv_cols:
            conn.execute("ALTER TABLE inventory ADD COLUMN cd_reduction REAL DEFAULT 0.0")
        if "pay_mult" not in inv_cols:
            conn.execute("ALTER TABLE inventory ADD COLUMN pay_mult REAL DEFAULT 1.0")

        m_cols = [r["name"] for r in conn.execute("PRAGMA table_info(market)").fetchall()]
        if "job_name" not in m_cols:
            conn.execute("ALTER TABLE market ADD COLUMN job_name TEXT DEFAULT ''")
        if "cd_reduction" not in m_cols:
            conn.execute("ALTER TABLE market ADD COLUMN cd_reduction REAL DEFAULT 0.0")
        if "pay_mult" not in m_cols:
            conn.execute("ALTER TABLE market ADD COLUMN pay_mult REAL DEFAULT 1.0")

        b_cols = [r["name"] for r in conn.execute("PRAGMA table_info(user_businesses)").fetchall()]
        if "accrued" not in b_cols:
            conn.execute("ALTER TABLE user_businesses ADD COLUMN accrued INTEGER DEFAULT 0")

        conn.commit()


def get_user(user_id: int, default_name: str = "Игрок") -> dict:
    now = time.time()
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)).fetchone()
        if not row:
            conn.execute(
                """
                INSERT INTO users (user_id, nickname, last_stamina_ts, last_bank_ts)
                VALUES (?, ?, ?, ?)
                """,
                (user_id, default_name[:20], now, now),
            )
            conn.commit()
            row = conn.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)).fetchone()

        user = dict(row)

        elapsed = now - (user["last_stamina_ts"] or now)
        regen = int(elapsed // STAMINA_REGEN_SEC) if elapsed > 0 else 0
        new_st = user["starter_stamina"]
        new_wk = user["work_stamina"]
        changed = False

        if regen > 0:
            if new_st < user["max_starter_stamina"]:
                new_st = min(user["max_starter_stamina"], new_st + regen)
                changed = True
            if new_wk < user["max_work_stamina"]:
                new_wk = min(user["max_work_stamina"], new_wk + regen)
                changed = True

            if new_st >= user["max_starter_stamina"] and new_wk >= user["max_work_stamina"]:
                new_ts = now
            else:
                new_ts = (user["last_stamina_ts"] or now) + regen * STAMINA_REGEN_SEC
            changed = True
        else:
            new_ts = user["last_stamina_ts"] or now
            if new_st >= user["max_starter_stamina"] and new_wk >= user["max_work_stamina"]:
                new_ts = now

        if changed or new_ts != user["last_stamina_ts"]:
            conn.execute(
                """
                UPDATE users
                SET starter_stamina = ?, work_stamina = ?, last_stamina_ts = ?
                WHERE user_id = ?
                """,
                (new_st, new_wk, new_ts, user_id),
            )
            conn.commit()
            user["starter_stamina"] = new_st
            user["work_stamina"] = new_wk
            user["last_stamina_ts"] = new_ts

        lvl, xp_in_lvl, xp_need = calc_level(int(user.get("xp") or 0))
        user["level"] = lvl
        user["xp_in_level"] = xp_in_lvl
        user["xp_need"] = xp_need
        return user


def update_user(user_id: int, **kwargs):
    if not kwargs:
        return
    cols = ", ".join(f"{k} = ?" for k in kwargs)
    vals = list(kwargs.values()) + [user_id]
    with get_conn() as conn:
        conn.execute(f"UPDATE users SET {cols} WHERE user_id = ?", vals)
        conn.commit()


def add_balance(user_id: int, rub: int = 0, usd: int = 0):
    with get_conn() as conn:
        conn.execute(
            "UPDATE users SET rub = rub + ?, usd = usd + ? WHERE user_id = ?",
            (rub, usd, user_id),
        )
        conn.commit()


def add_xp(user_id: int, amount: int) -> tuple[int, bool]:
    if amount <= 0:
        u = get_user(user_id)
        return u["level"], False
    old_u = get_user(user_id)
    old_lvl = old_u["level"]
    new_xp = int(old_u.get("xp") or 0) + amount
    update_user(user_id, xp=new_xp)
    new_u = get_user(user_id)
    return new_u["level"], new_u["level"] > old_lvl


def get_job_cd_left(user_id: int, job_name: str) -> int:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT next_ts FROM job_cooldowns WHERE user_id = ? AND job_name = ?",
            (user_id, job_name),
        ).fetchone()
    if not row:
        return 0
    return max(0, int((row["next_ts"] or 0) - time.time()))


def set_job_cd(user_id: int, job_name: str, seconds: int):
    next_ts = time.time() + max(0, seconds)
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO job_cooldowns (user_id, job_name, next_ts) VALUES (?, ?, ?)
            ON CONFLICT(user_id, job_name) DO UPDATE SET next_ts = excluded.next_ts
            """,
            (user_id, job_name, next_ts),
        )
        conn.commit()


def get_equipped_job_item(user_id: int, job_name: str) -> dict | None:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM equipped_job_items WHERE user_id = ? AND job_name = ?",
            (user_id, job_name),
        ).fetchone()
    return dict(row) if row else None


def get_all_equipped_items(user_id: int) -> list[dict]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM equipped_job_items WHERE user_id = ?", (user_id,)
        ).fetchall()
    return [dict(r) for r in rows]


def get_resource(user_id: int, res_key: str) -> int:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT qty FROM resources WHERE user_id = ? AND res_key = ?",
            (user_id, res_key),
        ).fetchone()
        return int(row["qty"]) if row else 0


def add_resource(user_id: int, res_key: str, delta: int) -> int:
    with get_conn() as conn:
        cur = get_resource(user_id, res_key)
        new_qty = max(0, cur + delta)
        conn.execute(
            """
            INSERT INTO resources (user_id, res_key, qty) VALUES (?, ?, ?)
            ON CONFLICT(user_id, res_key) DO UPDATE SET qty = excluded.qty
            """,
            (user_id, res_key, new_qty),
        )
        conn.commit()
        return new_qty


def spend_stamina(user_id: int, pool: str, amount: int) -> bool:
    user = get_user(user_id)
    field = "starter_stamina" if pool == "starter" else "work_stamina"
    if user[field] < amount:
        return False

    now = time.time()
    was_full = (
        user["starter_stamina"] >= user["max_starter_stamina"]
        and user["work_stamina"] >= user["max_work_stamina"]
    )
    new_val = user[field] - amount
    new_ts = now if was_full else (user["last_stamina_ts"] or now)
    update_user(user_id, **{field: new_val, "last_stamina_ts": new_ts})
    return True


def calc_bank_interest(user_id: int) -> int:
    user = get_user(user_id)
    now = time.time()
    if user["bank"] <= 0:
        update_user(user_id, last_bank_ts=now)
        return 0
    days = int((now - (user["last_bank_ts"] or now)) // 86400)
    if days > 0:
        new_bank = int(user["bank"] * (1.03 ** days))
        update_user(
            user_id,
            bank=new_bank,
            last_bank_ts=(user["last_bank_ts"] or now) + days * 86400,
        )
        return new_bank
    return user["bank"]


def add_item(
    user_id: int,
    name: str,
    rarity: str,
    sell_price: int,
    job_name: str = "",
    cd_reduction: float = 0.0,
    pay_mult: float = 1.0,
):
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO inventory (user_id, name, rarity, sell_price, job_name, cd_reduction, pay_mult)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (user_id, name, rarity, sell_price, job_name, cd_reduction, pay_mult),
        )
        conn.commit()


def get_inventory(user_id: int) -> list[dict]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM inventory WHERE user_id = ? ORDER BY id DESC", (user_id,)
        ).fetchall()
        return [dict(r) for r in rows]


def equip_item(user_id: int, item_id: int) -> tuple[bool, str]:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM inventory WHERE id = ? AND user_id = ?", (item_id, user_id)
        ).fetchone()
        if not row:
            return False, "Предмет с таким ID не найден."

        j_name = row["job_name"] or ""
        if not j_name:
            return False, "Этот предмет нельзя экипировать на работу."

        new_rank = RARITY_ORDER.get(row["rarity"], 0)
        cur_eq = conn.execute(
            "SELECT * FROM equipped_job_items WHERE user_id = ? AND job_name = ?",
            (user_id, j_name),
        ).fetchone()

        if cur_eq:
            cur_rank = RARITY_ORDER.get(cur_eq["rarity"], 0)
            if cur_rank > new_rank:
                return (
                    False,
                    f"На работе <b>{j_name}</b> уже стоит более редкий предмет: <b>{cur_eq['item_name']}</b> ({cur_eq['rarity']}).",
                )
            # Возвращаем старый предмет в инвентарь, если заменяем
            conn.execute(
                """
                INSERT INTO inventory (user_id, name, rarity, sell_price, job_name, cd_reduction, pay_mult)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    user_id,
                    cur_eq["item_name"],
                    cur_eq["rarity"],
                    max(500, int(cur_eq["pay_mult"] * 2500)),
                    j_name,
                    cur_eq["cd_reduction"],
                    cur_eq["pay_mult"],
                ),
            )

        conn.execute("DELETE FROM inventory WHERE id = ?", (item_id,))
        conn.execute(
            """
            INSERT INTO equipped_job_items (user_id, job_name, item_name, rarity, cd_reduction, pay_mult)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(user_id, job_name) DO UPDATE SET
                item_name = excluded.item_name,
                rarity = excluded.rarity,
                cd_reduction = excluded.cd_reduction,
                pay_mult = excluded.pay_mult
            """,
            (user_id, j_name, row["name"], row["rarity"], row["cd_reduction"], row["pay_mult"]),
        )
        conn.commit()

    cd_pct = int(round((row["cd_reduction"] or 0.0) * 100))
    mult = float(row["pay_mult"] or 1.0)
    bonus_txt = f"-{cd_pct}% КД" + (f", x{mult:g} прибыль" if mult > 1.0 else "")
    return True, f"Экипировано на <b>{j_name}</b>: <b>{row['name']}</b> ({row['rarity']}) — <b>{bonus_txt}</b>!"


def sell_item_npc(user_id: int, item_id: int) -> tuple[bool, int, str]:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM inventory WHERE id = ? AND user_id = ?", (item_id, user_id)
        ).fetchone()
        if not row:
            return False, 0, ""
        conn.execute("DELETE FROM inventory WHERE id = ?", (item_id,))
        conn.execute("UPDATE users SET rub = rub + ? WHERE user_id = ?", (row["sell_price"], user_id))
        conn.commit()
        return True, row["sell_price"], row["name"]


def list_item_market(user_id: int, item_id: int, price: int) -> tuple[bool, str]:
    if price < 100:
        return False, "Минимальная цена на рынке — 100 ₽."
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM inventory WHERE id = ? AND user_id = ?", (item_id, user_id)
        ).fetchone()
        if not row:
            return False, "Предмет с таким ID не найден в инвентаре."
        conn.execute("DELETE FROM inventory WHERE id = ?", (item_id,))
        conn.execute(
            """
            INSERT INTO market (seller_id, item_name, rarity, price, job_name, cd_reduction, pay_mult)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                user_id,
                row["name"],
                row["rarity"],
                price,
                row["job_name"] or "",
                row["cd_reduction"] or 0.0,
                row["pay_mult"] or 1.0,
            ),
        )
        conn.commit()
        return True, f"Выставлено на рынок: <b>{row['name']}</b> ({row['rarity']}) за {price:,} ₽."


def get_market_listings(limit: int = 15) -> list[dict]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM market ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
        return [dict(r) for r in rows]


def buy_market_listing(buyer_id: int, listing_id: int) -> tuple[bool, str]:
    buyer = get_user(buyer_id)
    with get_conn() as conn:
        lot = conn.execute("SELECT * FROM market WHERE id = ?", (listing_id,)).fetchone()
        if not lot:
            return False, "Лот не найден или уже куплен."
        if lot["seller_id"] == buyer_id:
            return False, "Нельзя купить собственный лот."
        if buyer["rub"] < lot["price"]:
            return False, "Недостаточно рублей."

        commission = int(lot["price"] * 0.05)
        seller_gets = lot["price"] - commission
        conn.execute("UPDATE users SET rub = rub - ? WHERE user_id = ?", (lot["price"], buyer_id))
        conn.execute("UPDATE users SET rub = rub + ? WHERE user_id = ?", (seller_gets, lot["seller_id"]))
        conn.execute(
            """
            INSERT INTO inventory (user_id, name, rarity, sell_price, job_name, cd_reduction, pay_mult)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                buyer_id,
                lot["item_name"],
                lot["rarity"],
                max(100, lot["price"] // 2),
                lot["job_name"] or "",
                lot["cd_reduction"] or 0.0,
                lot["pay_mult"] or 1.0,
            ),
        )
        conn.execute("DELETE FROM market WHERE id = ?", (listing_id,))
        conn.commit()

    credit_limited_business("lim_market", commission)
    return True, f"Куплено: <b>{lot['item_name']}</b> ({lot['rarity']}) за {lot['price']:,} ₽!"


def count_business_owners(biz_key: str) -> int:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT COUNT(*) AS cnt FROM user_businesses WHERE biz_key = ?", (biz_key,)
        ).fetchone()
        return row["cnt"]


def credit_limited_business(biz_key: str, amount: int):
    if amount <= 0:
        return
    with get_conn() as conn:
        conn.execute(
            "UPDATE user_businesses SET accrued = accrued + ? WHERE biz_key = ?",
            (amount, biz_key),
        )
        conn.commit()


def get_user_businesses(user_id: int) -> list[dict]:
    now = time.time()
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM user_businesses WHERE user_id = ?", (user_id,)
        ).fetchall()
        result = []
        for r in rows:
            d = dict(r)
            hours = (now - (d["last_collect_ts"] or now)) / 3600.0
            d["accrued"] = int(d.get("accrued") or 0) + int(hours * d["hourly_income"])
            result.append(d)
        return result


def buy_business(
    user_id: int,
    biz_key: str,
    name: str,
    price: int,
    hourly: int,
    currency: str = "rub",
    limit: int | None = None,
) -> tuple[bool, str]:
    user = get_user(user_id)
    if limit is not None and count_business_owners(biz_key) >= limit:
        return False, "Лимит на этот бизнес исчерпан!"
    if currency == "rub" and user["rub"] < price:
        return False, "Недостаточно рублей."
    if currency == "usd" and user["usd"] < price:
        return False, "Недостаточно долларов ($)."

    with get_conn() as conn:
        if currency == "rub":
            conn.execute("UPDATE users SET rub = rub - ? WHERE user_id = ?", (price, user_id))
        else:
            conn.execute("UPDATE users SET usd = usd - ? WHERE user_id = ?", (price, user_id))
        conn.execute(
            """
            INSERT INTO user_businesses (user_id, biz_key, name, hourly_income, accrued, last_collect_ts)
            VALUES (?, ?, ?, ?, 0, ?)
            """,
            (user_id, biz_key, name, hourly, time.time()),
        )
        conn.commit()
    return True, f"Ты купил бизнес <b>{name}</b>! Базовый доход: {hourly:,} ₽/час."


def collect_businesses(user_id: int) -> int:
    bizes = get_user_businesses(user_id)
    total = sum(b["accrued"] for b in bizes)
    if total <= 0:
        return 0
    now = time.time()
    with get_conn() as conn:
        conn.execute(
            "UPDATE user_businesses SET accrued = 0, last_collect_ts = ? WHERE user_id = ?",
            (now, user_id),
        )
        conn.execute("UPDATE users SET rub = rub + ? WHERE user_id = ?", (total, user_id))
        conn.commit()
    return total


def create_dice_room(creator_id: int, creator_name: str, bet: int, max_players: int) -> int:
    with get_conn() as conn:
        cur = conn.execute(
            """
            INSERT INTO dice_rooms (creator_id, creator_name, bet, max_players, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (creator_id, creator_name, bet, max_players, time.time()),
        )
        room_id = int(cur.lastrowid)
        conn.execute(
            """
            INSERT INTO dice_room_players (room_id, user_id, nickname, roll)
            VALUES (?, ?, ?, NULL)
            """,
            (room_id, creator_id, creator_name),
        )
        conn.commit()
        return room_id


def get_dice_rooms(limit: int = 10) -> list[dict]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM dice_rooms ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
        result = []
        for r in rows:
            d = dict(r)
            cnt_row = conn.execute(
                "SELECT COUNT(*) AS cnt FROM dice_room_players WHERE room_id = ?", (d["id"],)
            ).fetchone()
            d["players_count"] = cnt_row["cnt"]
            result.append(d)
        return result


def get_dice_room_details(room_id: int) -> tuple[dict | None, list[dict]]:
    with get_conn() as conn:
        room = conn.execute("SELECT * FROM dice_rooms WHERE id = ?", (room_id,)).fetchone()
        if not room:
            return None, []
        players = conn.execute(
            "SELECT * FROM dice_room_players WHERE room_id = ? ORDER BY rowid ASC", (room_id,)
        ).fetchall()
        return dict(room), [dict(p) for p in players]


def join_dice_room(room_id: int, user_id: int, nickname: str) -> tuple[bool, str, list[dict]]:
    room, players = get_dice_room_details(room_id)
    if not room:
        return False, "Комната не найдена.", []
    if any(p["user_id"] == user_id for p in players):
        return False, "Ты уже в этой комнате.", players
    if len(players) >= room["max_players"]:
        return False, "В комнате уже набрано максимум игроков.", players

    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO dice_room_players (room_id, user_id, nickname, roll)
            VALUES (?, ?, ?, NULL)
            """,
            (room_id, user_id, nickname),
        )
        conn.commit()
    _, updated_players = get_dice_room_details(room_id)
    return True, "OK", updated_players


def set_dice_roll(room_id: int, user_id: int, roll: int) -> list[dict]:
    with get_conn() as conn:
        conn.execute(
            "UPDATE dice_room_players SET roll = ? WHERE room_id = ? AND user_id = ?",
            (roll, room_id, user_id),
        )
        conn.commit()
    _, players = get_dice_room_details(room_id)
    return players


def delete_dice_room(room_id: int):
    with get_conn() as conn:
        conn.execute("DELETE FROM dice_room_players WHERE room_id = ?", (room_id,))
        conn.execute("DELETE FROM dice_rooms WHERE id = ?", (room_id,))
        conn.commit()


def get_stats() -> tuple[int, int, int]:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT COUNT(*) AS u, COALESCE(SUM(rub), 0) AS r, COALESCE(SUM(usd), 0) AS d FROM users"
        ).fetchone()
        return row["u"], row["r"], row["d"]
