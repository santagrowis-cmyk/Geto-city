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
    safe_xp = max(0, int(xp or 0))
    lvl = 1
    for l_num in range(1, MAX_LEVEL + 1):
        if safe_xp >= LEVEL_XP_THRESHOLDS[l_num]:
            lvl = l_num
        else:
            break
    if lvl >= MAX_LEVEL:
        return MAX_LEVEL, max(0, safe_xp - LEVEL_XP_THRESHOLDS[MAX_LEVEL]), 0
    cur_base = LEVEL_XP_THRESHOLDS[lvl]
    next_base = LEVEL_XP_THRESHOLDS[lvl + 1]
    return lvl, max(0, safe_xp - cur_base), max(1, next_base - cur_base)


def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, timeout=30.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def _ensure_column(conn: sqlite3.Connection, table: str, column: str, definition: str):
    existing = [r["name"] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()]
    if column not in existing:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")


def init_db():
    with get_conn() as conn:
        conn.executescript(
            """
            PRAGMA journal_mode = WAL;
            PRAGMA synchronous = NORMAL;

            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                nickname TEXT NOT NULL DEFAULT 'Игрок',
                rub INTEGER NOT NULL DEFAULT 1000,
                usd INTEGER NOT NULL DEFAULT 0,
                bank INTEGER NOT NULL DEFAULT 0,
                xp INTEGER NOT NULL DEFAULT 0,
                starter_stamina INTEGER NOT NULL DEFAULT 100,
                max_starter_stamina INTEGER NOT NULL DEFAULT 100,
                work_stamina INTEGER NOT NULL DEFAULT 100,
                max_work_stamina INTEGER NOT NULL DEFAULT 100,
                last_stamina_ts REAL NOT NULL DEFAULT 0,
                last_bank_ts REAL NOT NULL DEFAULT 0,
                last_daily_ts REAL NOT NULL DEFAULT 0,
                daily_streak INTEGER NOT NULL DEFAULT 0,
                last_nick_ts REAL NOT NULL DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS job_cooldowns (
                user_id INTEGER NOT NULL,
                job_name TEXT NOT NULL,
                next_ts REAL NOT NULL DEFAULT 0,
                PRIMARY KEY (user_id, job_name)
            );

            CREATE TABLE IF NOT EXISTS equipped_job_items (
                user_id INTEGER NOT NULL,
                job_name TEXT NOT NULL,
                item_name TEXT NOT NULL,
                rarity TEXT NOT NULL,
                cd_reduction REAL NOT NULL DEFAULT 0.0,
                pay_mult REAL NOT NULL DEFAULT 1.0,
                PRIMARY KEY (user_id, job_name)
            );

            CREATE TABLE IF NOT EXISTS resources (
                user_id INTEGER NOT NULL,
                res_key TEXT NOT NULL,
                qty INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY (user_id, res_key)
            );

            CREATE TABLE IF NOT EXISTS inventory (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                name TEXT NOT NULL,
                rarity TEXT NOT NULL DEFAULT 'Обычный',
                sell_price INTEGER NOT NULL DEFAULT 0,
                job_name TEXT NOT NULL DEFAULT '',
                cd_reduction REAL NOT NULL DEFAULT 0.0,
                pay_mult REAL NOT NULL DEFAULT 1.0
            );

            CREATE TABLE IF NOT EXISTS user_businesses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                biz_key TEXT NOT NULL,
                name TEXT NOT NULL,
                hourly_income INTEGER NOT NULL DEFAULT 0,
                accrued INTEGER NOT NULL DEFAULT 0,
                last_collect_ts REAL NOT NULL DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS market (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                seller_id INTEGER NOT NULL,
                item_name TEXT NOT NULL,
                rarity TEXT NOT NULL DEFAULT 'Обычный',
                price INTEGER NOT NULL DEFAULT 100,
                job_name TEXT NOT NULL DEFAULT '',
                cd_reduction REAL NOT NULL DEFAULT 0.0,
                pay_mult REAL NOT NULL DEFAULT 1.0
            );

            CREATE TABLE IF NOT EXISTS dice_rooms (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                creator_id INTEGER NOT NULL,
                creator_name TEXT NOT NULL,
                bet INTEGER NOT NULL,
                max_players INTEGER NOT NULL DEFAULT 2,
                created_at REAL NOT NULL DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS dice_room_players (
                room_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                nickname TEXT NOT NULL,
                roll INTEGER,
                PRIMARY KEY (room_id, user_id)
            );
            """
        )

        _ensure_column(conn, "users", "xp", "INTEGER NOT NULL DEFAULT 0")
        _ensure_column(conn, "users", "starter_stamina", "INTEGER NOT NULL DEFAULT 100")
        _ensure_column(conn, "users", "max_starter_stamina", "INTEGER NOT NULL DEFAULT 100")
        _ensure_column(conn, "users", "work_stamina", "INTEGER NOT NULL DEFAULT 100")
        _ensure_column(conn, "users", "max_work_stamina", "INTEGER NOT NULL DEFAULT 100")
        _ensure_column(conn, "users", "last_stamina_ts", "REAL NOT NULL DEFAULT 0")
        _ensure_column(conn, "users", "last_bank_ts", "REAL NOT NULL DEFAULT 0")
        _ensure_column(conn, "users", "last_daily_ts", "REAL NOT NULL DEFAULT 0")
        _ensure_column(conn, "users", "daily_streak", "INTEGER NOT NULL DEFAULT 0")
        _ensure_column(conn, "users", "last_nick_ts", "REAL NOT NULL DEFAULT 0")

        _ensure_column(conn, "inventory", "job_name", "TEXT NOT NULL DEFAULT ''")
        _ensure_column(conn, "inventory", "cd_reduction", "REAL NOT NULL DEFAULT 0.0")
        _ensure_column(conn, "inventory", "pay_mult", "REAL NOT NULL DEFAULT 1.0")

        _ensure_column(conn, "market", "job_name", "TEXT NOT NULL DEFAULT ''")
        _ensure_column(conn, "market", "cd_reduction", "REAL NOT NULL DEFAULT 0.0")
        _ensure_column(conn, "market", "pay_mult", "REAL NOT NULL DEFAULT 1.0")

        _ensure_column(conn, "user_businesses", "accrued", "INTEGER NOT NULL DEFAULT 0")
        _ensure_column(conn, "user_businesses", "last_collect_ts", "REAL NOT NULL DEFAULT 0")

        conn.commit()


def user_exists(user_id: int) -> bool:
    with get_conn() as conn:
        row = conn.execute("SELECT 1 FROM users WHERE user_id = ?", (int(user_id),)).fetchone()
        return row is not None


def get_user(user_id: int, default_name: str = "Игрок") -> dict:
    now = time.time()
    clean_name = ((default_name or "Игрок").strip() or "Игрок")[:20]

    with get_conn() as conn:
        row = conn.execute("SELECT * FROM users WHERE user_id = ?", (int(user_id),)).fetchone()
        if not row:
            conn.execute(
                """
                INSERT INTO users (user_id, nickname, last_stamina_ts, last_bank_ts)
                VALUES (?, ?, ?, ?)
                """,
                (int(user_id), clean_name, now, now),
            )
            conn.commit()
            row = conn.execute("SELECT * FROM users WHERE user_id = ?", (int(user_id),)).fetchone()

        user = dict(row)
        last_ts = float(user.get("last_stamina_ts") or now)
        elapsed = now - last_ts
        regen = int(elapsed // STAMINA_REGEN_SEC) if elapsed > 0 else 0

        new_st = int(user.get("starter_stamina") or 0)
        max_st = int(user.get("max_starter_stamina") or 100)
        new_wk = int(user.get("work_stamina") or 0)
        max_wk = int(user.get("max_work_stamina") or 100)
        changed = False

        if regen > 0:
            if new_st < max_st:
                new_st = min(max_st, new_st + regen)
                changed = True
            if new_wk < max_wk:
                new_wk = min(max_wk, new_wk + regen)
                changed = True

            if new_st >= max_st and new_wk >= max_wk:
                new_ts = now
            else:
                new_ts = last_ts + regen * STAMINA_REGEN_SEC
            changed = True
        else:
            new_ts = last_ts
            if new_st >= max_st and new_wk >= max_wk:
                new_ts = now

        if changed or abs(new_ts - last_ts) > 1e-6:
            conn.execute(
                """
                UPDATE users
                SET starter_stamina = ?, work_stamina = ?, last_stamina_ts = ?
                WHERE user_id = ?
                """,
                (new_st, new_wk, new_ts, int(user_id)),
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
    get_user(int(user_id))
    cols = ", ".join(f"{k} = ?" for k in kwargs)
    vals = list(kwargs.values()) + [int(user_id)]
    with get_conn() as conn:
        conn.execute(f"UPDATE users SET {cols} WHERE user_id = ?", vals)
        conn.commit()


def add_balance(user_id: int, rub: int = 0, usd: int = 0):
    get_user(int(user_id))
    with get_conn() as conn:
        conn.execute(
            "UPDATE users SET rub = rub + ?, usd = usd + ? WHERE user_id = ?",
            (int(rub), int(usd), int(user_id)),
        )
        conn.commit()


def add_xp(user_id: int, amount: int) -> tuple[int, bool]:
    if amount <= 0:
        u = get_user(int(user_id))
        return u["level"], False
    old_u = get_user(int(user_id))
    old_lvl = old_u["level"]
    new_xp = int(old_u.get("xp") or 0) + int(amount)
    update_user(int(user_id), xp=new_xp)
    new_u = get_user(int(user_id))
    return new_u["level"], new_u["level"] > old_lvl


def get_job_cd_left(user_id: int, job_name: str) -> int:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT next_ts FROM job_cooldowns WHERE user_id = ? AND job_name = ?",
            (int(user_id), job_name),
        ).fetchone()
    if not row:
        return 0
    return max(0, int(float(row["next_ts"] or 0) - time.time()))


def set_job_cd(user_id: int, job_name: str, seconds: int):
    next_ts = time.time() + max(0, int(seconds))
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO job_cooldowns (user_id, job_name, next_ts) VALUES (?, ?, ?)
            ON CONFLICT(user_id, job_name) DO UPDATE SET next_ts = excluded.next_ts
            """,
            (int(user_id), job_name, next_ts),
        )
        conn.commit()


def get_equipped_job_item(user_id: int, job_name: str) -> dict | None:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM equipped_job_items WHERE user_id = ? AND job_name = ?",
            (int(user_id), job_name),
        ).fetchone()
    return dict(row) if row else None


def get_all_equipped_items(user_id: int) -> list[dict]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM equipped_job_items WHERE user_id = ? ORDER BY job_name ASC",
            (int(user_id),),
        ).fetchall()
    return [dict(r) for r in rows]


def get_resource(user_id: int, res_key: str) -> int:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT qty FROM resources WHERE user_id = ? AND res_key = ?",
            (int(user_id), res_key),
        ).fetchone()
        return int(row["qty"]) if row else 0


def add_resource(user_id: int, res_key: str, delta: int) -> int:
    get_user(int(user_id))
    with get_conn() as conn:
        cur = get_resource(int(user_id), res_key)
        new_qty = max(0, cur + int(delta))
        conn.execute(
            """
            INSERT INTO resources (user_id, res_key, qty) VALUES (?, ?, ?)
            ON CONFLICT(user_id, res_key) DO UPDATE SET qty = excluded.qty
            """,
            (int(user_id), res_key, new_qty),
        )
        conn.commit()
        return new_qty


def spend_stamina(user_id: int, pool: str, amount: int) -> bool:
    user = get_user(int(user_id))
    field = "starter_stamina" if pool == "starter" else "work_stamina"
    cost = max(0, int(amount))
    if int(user[field]) < cost:
        return False

    now = time.time()
    was_full = (
        int(user["starter_stamina"]) >= int(user["max_starter_stamina"])
        and int(user["work_stamina"]) >= int(user["max_work_stamina"])
    )
    new_val = int(user[field]) - cost
    new_ts = now if was_full else float(user["last_stamina_ts"] or now)
    update_user(int(user_id), **{field: new_val, "last_stamina_ts": new_ts})
    return True


def calc_bank_interest(user_id: int) -> int:
    user = get_user(int(user_id))
    now = time.time()
    bank_val = int(user.get("bank") or 0)
    last_bank_ts = float(user.get("last_bank_ts") or now)

    if bank_val <= 0:
        update_user(int(user_id), last_bank_ts=now)
        return 0

    days = int((now - last_bank_ts) // 86400)
    if days > 0:
        new_bank = int(bank_val * (1.03 ** days))
        update_user(
            int(user_id),
            bank=new_bank,
            last_bank_ts=last_bank_ts + days * 86400,
        )
        return new_bank
    return bank_val


def add_item(
    user_id: int,
    name: str,
    rarity: str,
    sell_price: int,
    job_name: str = "",
    cd_reduction: float = 0.0,
    pay_mult: float = 1.0,
):
    get_user(int(user_id))
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO inventory (user_id, name, rarity, sell_price, job_name, cd_reduction, pay_mult)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                int(user_id),
                name,
                rarity,
                int(sell_price),
                job_name or "",
                float(cd_reduction or 0.0),
                float(pay_mult or 1.0),
            ),
        )
        conn.commit()


def get_inventory(user_id: int) -> list[dict]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM inventory WHERE user_id = ? ORDER BY id DESC", (int(user_id),)
        ).fetchall()
        return [dict(r) for r in rows]


def equip_item(user_id: int, item_id: int) -> tuple[bool, str]:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM inventory WHERE id = ? AND user_id = ?", (int(item_id), int(user_id))
        ).fetchone()
        if not row:
            return False, "Предмет с таким ID не найден."

        j_name = row["job_name"] or ""
        if not j_name:
            return False, "Этот предмет нельзя экипировать на работу."

        new_rank = RARITY_ORDER.get(row["rarity"], 0)
        cur_eq = conn.execute(
            "SELECT * FROM equipped_job_items WHERE user_id = ? AND job_name = ?",
            (int(user_id), j_name),
        ).fetchone()

        if cur_eq:
            cur_rank = RARITY_ORDER.get(cur_eq["rarity"], 0)
            if cur_rank > new_rank:
                return (
                    False,
                    f"На работе <b>{j_name}</b> уже стоит более редкий предмет: <b>{cur_eq['item_name']}</b> ({cur_eq['rarity']}).",
                )
            conn.execute(
                """
                INSERT INTO inventory (user_id, name, rarity, sell_price, job_name, cd_reduction, pay_mult)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    int(user_id),
                    cur_eq["item_name"],
                    cur_eq["rarity"],
                    max(500, int(float(cur_eq["pay_mult"] or 1.0) * 2500)),
                    j_name,
                    float(cur_eq["cd_reduction"] or 0.0),
                    float(cur_eq["pay_mult"] or 1.0),
                ),
            )

        conn.execute("DELETE FROM inventory WHERE id = ?", (int(item_id),))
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
            (
                int(user_id),
                j_name,
                row["name"],
                row["rarity"],
                float(row["cd_reduction"] or 0.0),
                float(row["pay_mult"] or 1.0),
            ),
        )
        conn.commit()

    cd_pct = int(round((row["cd_reduction"] or 0.0) * 100))
    pay_bonus_pct = int(round((float(row["pay_mult"] or 1.0) - 1.0) * 100))
    bonus_txt = f"-{cd_pct}% КД" + (f", +{pay_bonus_pct}% к выплате" if pay_bonus_pct > 0 else "")
    return True, f"Экипировано на <b>{j_name}</b>: <b>{row['name']}</b> ({row['rarity']}) — <b>{bonus_txt}</b>!"


def sell_item_npc(user_id: int, item_id: int) -> tuple[bool, int, str]:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM inventory WHERE id = ? AND user_id = ?", (int(item_id), int(user_id))
        ).fetchone()
        if not row:
            return False, 0, ""
        sell_val = int(row["sell_price"] or 0)
        conn.execute("DELETE FROM inventory WHERE id = ?", (int(item_id),))
        conn.execute("UPDATE users SET rub = rub + ? WHERE user_id = ?", (sell_val, int(user_id)))
        conn.commit()
        return True, sell_val, row["name"]


def list_item_market(user_id: int, item_id: int, price: int) -> tuple[bool, str]:
    clean_price = int(price)
    if clean_price < 100:
        return False, "Минимальная цена на рынке — 100 ₽."
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM inventory WHERE id = ? AND user_id = ?", (int(item_id), int(user_id))
        ).fetchone()
        if not row:
            return False, "Предмет с таким ID не найден в инвентаре."
        conn.execute("DELETE FROM inventory WHERE id = ?", (int(item_id),))
        conn.execute(
            """
            INSERT INTO market (seller_id, item_name, rarity, price, job_name, cd_reduction, pay_mult)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                int(user_id),
                row["name"],
                row["rarity"],
                clean_price,
                row["job_name"] or "",
                float(row["cd_reduction"] or 0.0),
                float(row["pay_mult"] or 1.0),
            ),
        )
        conn.commit()
        return True, f"Выставлено на рынок: <b>{row['name']}</b> ({row['rarity']}) за {clean_price:,} ₽."


def get_market_listings(limit: int = 15) -> list[dict]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM market ORDER BY id DESC LIMIT ?", (int(limit),)
        ).fetchall()
        return [dict(r) for r in rows]


def buy_market_listing(buyer_id: int, listing_id: int) -> tuple[bool, str]:
    buyer = get_user(int(buyer_id))
    commission = 0
    with get_conn() as conn:
        lot = conn.execute("SELECT * FROM market WHERE id = ?", (int(listing_id),)).fetchone()
        if not lot:
            return False, "Лот не найден или уже куплен."
        if int(lot["seller_id"]) == int(buyer_id):
            return False, "Нельзя купить собственный лот."
        price = int(lot["price"])
        if int(buyer["rub"]) < price:
            return False, "Недостаточно рублей."

        commission = int(price * 0.05)
        seller_gets = price - commission
        conn.execute("UPDATE users SET rub = rub - ? WHERE user_id = ?", (price, int(buyer_id)))
        conn.execute(
            "UPDATE users SET rub = rub + ? WHERE user_id = ?", (seller_gets, int(lot["seller_id"]))
        )
        conn.execute(
            """
            INSERT INTO inventory (user_id, name, rarity, sell_price, job_name, cd_reduction, pay_mult)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                int(buyer_id),
                lot["item_name"],
                lot["rarity"],
                max(100, price // 2),
                lot["job_name"] or "",
                float(lot["cd_reduction"] or 0.0),
                float(lot["pay_mult"] or 1.0),
            ),
        )
        conn.execute("DELETE FROM market WHERE id = ?", (int(listing_id),))
        conn.commit()

    credit_limited_business("lim_market", commission)
    return True, f"Куплено: <b>{lot['item_name']}</b> ({lot['rarity']}) за {price:,} ₽!"


def count_business_owners(biz_key: str) -> int:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT COUNT(*) AS cnt FROM user_businesses WHERE biz_key = ?", (biz_key,)
        ).fetchone()
        return int(row["cnt"])


def credit_limited_business(biz_key: str, amount: int):
    if int(amount) <= 0:
        return
    with get_conn() as conn:
        conn.execute(
            "UPDATE user_businesses SET accrued = accrued + ? WHERE biz_key = ?",
            (int(amount), biz_key),
        )
        conn.commit()


def get_user_businesses(user_id: int) -> list[dict]:
    now = time.time()
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM user_businesses WHERE user_id = ? ORDER BY id ASC", (int(user_id),)
        ).fetchall()
        result = []
        for r in rows:
            d = dict(r)
            last_ts = float(d.get("last_collect_ts") or now)
            hours = max(0.0, (now - last_ts) / 3600.0)
            d["accrued"] = int(d.get("accrued") or 0) + int(hours * int(d.get("hourly_income") or 0))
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
    user = get_user(int(user_id))
    cost = int(price)
    if limit is not None and count_business_owners(biz_key) >= int(limit):
        return False, f"Лимит на этот бизнес исчерпан ({int(limit)}/{int(limit)})!"
    if currency == "rub" and int(user["rub"]) < cost:
        return False, "Недостаточно рублей."
    if currency == "usd" and int(user["usd"]) < cost:
        return False, "Недостаточно долларов ($)."

    with get_conn() as conn:
        if currency == "rub":
            conn.execute("UPDATE users SET rub = rub - ? WHERE user_id = ?", (cost, int(user_id)))
        else:
            conn.execute("UPDATE users SET usd = usd - ? WHERE user_id = ?", (cost, int(user_id)))
        conn.execute(
            """
            INSERT INTO user_businesses (user_id, biz_key, name, hourly_income, accrued, last_collect_ts)
            VALUES (?, ?, ?, ?, 0, ?)
            """,
            (int(user_id), biz_key, name, int(hourly), time.time()),
        )
        conn.commit()
    return True, f"Ты купил бизнес <b>{name}</b>! Базовый доход: {int(hourly):,} ₽/час."


def collect_businesses(user_id: int) -> int:
    bizes = get_user_businesses(int(user_id))
    total = sum(int(b["accrued"]) for b in bizes)
    if total <= 0:
        return 0
    now = time.time()
    with get_conn() as conn:
        conn.execute(
            "UPDATE user_businesses SET accrued = 0, last_collect_ts = ? WHERE user_id = ?",
            (now, int(user_id)),
        )
        conn.execute("UPDATE users SET rub = rub + ? WHERE user_id = ?", (total, int(user_id)))
        conn.commit()
    return total


def create_dice_room(creator_id: int, creator_name: str, bet: int, max_players: int) -> int:
    clean_name = ((creator_name or "Игрок").strip() or "Игрок")[:20]
    with get_conn() as conn:
        cur = conn.execute(
            """
            INSERT INTO dice_rooms (creator_id, creator_name, bet, max_players, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (int(creator_id), clean_name, int(bet), int(max_players), time.time()),
        )
        room_id = int(cur.lastrowid)
        conn.execute(
            """
            INSERT INTO dice_room_players (room_id, user_id, nickname, roll)
            VALUES (?, ?, ?, NULL)
            """,
            (room_id, int(creator_id), clean_name),
        )
        conn.commit()
        return room_id


def get_dice_rooms(limit: int = 10) -> list[dict]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM dice_rooms ORDER BY id DESC LIMIT ?", (int(limit),)
        ).fetchall()
        result = []
        for r in rows:
            d = dict(r)
            cnt_row = conn.execute(
                "SELECT COUNT(*) AS cnt FROM dice_room_players WHERE room_id = ?", (d["id"],)
            ).fetchone()
            d["players_count"] = int(cnt_row["cnt"])
            result.append(d)
        return result


def get_dice_room_details(room_id: int) -> tuple[dict | None, list[dict]]:
    with get_conn() as conn:
        room = conn.execute("SELECT * FROM dice_rooms WHERE id = ?", (int(room_id),)).fetchone()
        if not room:
            return None, []
        players = conn.execute(
            "SELECT * FROM dice_room_players WHERE room_id = ? ORDER BY rowid ASC", (int(room_id),)
        ).fetchall()
        return dict(room), [dict(p) for p in players]


def join_dice_room(room_id: int, user_id: int, nickname: str) -> tuple[bool, str, list[dict]]:
    room, players = get_dice_room_details(int(room_id))
    if not room:
        return False, "Комната не найдена.", []
    if any(int(p["user_id"]) == int(user_id) for p in players):
        return False, "Ты уже в этой комнате.", players
    if len(players) >= int(room["max_players"]):
        return False, "В комнате уже набрано максимум игроков.", players

    clean_name = ((nickname or "Игрок").strip() or "Игрок")[:20]
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO dice_room_players (room_id, user_id, nickname, roll)
            VALUES (?, ?, ?, NULL)
            """,
            (int(room_id), int(user_id), clean_name),
        )
        conn.commit()
    _, updated_players = get_dice_room_details(int(room_id))
    return True, "OK", updated_players


def set_dice_roll(room_id: int, user_id: int, roll: int) -> list[dict]:
    with get_conn() as conn:
        conn.execute(
            "UPDATE dice_room_players SET roll = ? WHERE room_id = ? AND user_id = ?",
            (int(roll), int(room_id), int(user_id)),
        )
        conn.commit()
    _, players = get_dice_room_details(int(room_id))
    return players


def delete_dice_room(room_id: int):
    with get_conn() as conn:
        conn.execute("DELETE FROM dice_room_players WHERE room_id = ?", (int(room_id),))
        conn.execute("DELETE FROM dice_rooms WHERE id = ?", (int(room_id),))
        conn.commit()


def get_stats() -> tuple[int, int, int]:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT COUNT(*) AS u, COALESCE(SUM(rub), 0) AS r, COALESCE(SUM(usd), 0) AS d FROM users"
        ).fetchone()
        return int(row["u"]), int(row["r"]), int(row["d"])
