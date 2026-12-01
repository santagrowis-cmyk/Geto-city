import sqlite3
import time

DB_PATH = "game_bot.db"
STAMINA_REGEN_SEC = 120  # +1 стамина каждые 2 минуты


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
                stamina INTEGER DEFAULT 100,
                max_stamina INTEGER DEFAULT 100,
                last_stamina_ts REAL DEFAULT 0,
                last_bank_ts REAL DEFAULT 0,
                last_daily_ts REAL DEFAULT 0,
                daily_streak INTEGER DEFAULT 0,
                last_nick_ts REAL DEFAULT 0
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
                sell_price INTEGER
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
                price INTEGER
            );

            CREATE TABLE IF NOT EXISTS dice_rooms (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                creator_id INTEGER,
                creator_name TEXT,
                bet INTEGER,
                created_at REAL
            );
            """
        )
        cols = [r["name"] for r in conn.execute("PRAGMA table_info(user_businesses)").fetchall()]
        if "accrued" not in cols:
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

        if user["stamina"] < user["max_stamina"]:
            elapsed = now - user["last_stamina_ts"]
            regen = int(elapsed // STAMINA_REGEN_SEC)
            if regen > 0:
                new_stamina = min(user["max_stamina"], user["stamina"] + regen)
                new_ts = (
                    now
                    if new_stamina == user["max_stamina"]
                    else user["last_stamina_ts"] + regen * STAMINA_REGEN_SEC
                )
                conn.execute(
                    "UPDATE users SET stamina = ?, last_stamina_ts = ? WHERE user_id = ?",
                    (new_stamina, new_ts, user_id),
                )
                conn.commit()
                user["stamina"] = new_stamina
                user["last_stamina_ts"] = new_ts
        else:
            conn.execute("UPDATE users SET last_stamina_ts = ? WHERE user_id = ?", (now, user_id))
            conn.commit()
            user["last_stamina_ts"] = now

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


def spend_stamina(user_id: int, amount: int) -> bool:
    user = get_user(user_id)
    if user["stamina"] < amount:
        return False
    now = time.time()
    new_stamina = user["stamina"] - amount
    ts = now if user["stamina"] == user["max_stamina"] else user["last_stamina_ts"]
    update_user(user_id, stamina=new_stamina, last_stamina_ts=ts)
    return True


def calc_bank_interest(user_id: int) -> int:
    user = get_user(user_id)
    now = time.time()
    if user["bank"] <= 0:
        update_user(user_id, last_bank_ts=now)
        return 0
    days = int((now - user["last_bank_ts"]) // 86400)
    if days > 0:
        new_bank = int(user["bank"] * (1.03 ** days))
        update_user(user_id, bank=new_bank, last_bank_ts=user["last_bank_ts"] + days * 86400)
        return new_bank
    return user["bank"]


def add_item(user_id: int, name: str, rarity: str, sell_price: int):
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO inventory (user_id, name, rarity, sell_price) VALUES (?, ?, ?, ?)",
            (user_id, name, rarity, sell_price),
        )
        conn.commit()


def get_inventory(user_id: int) -> list[dict]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM inventory WHERE user_id = ? ORDER BY id DESC", (user_id,)
        ).fetchall()
        return [dict(r) for r in rows]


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
            "INSERT INTO market (seller_id, item_name, rarity, price) VALUES (?, ?, ?, ?)",
            (user_id, row["name"], row["rarity"], price),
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
            "INSERT INTO inventory (user_id, name, rarity, sell_price) VALUES (?, ?, ?, ?)",
            (buyer_id, lot["item_name"], lot["rarity"], max(100, lot["price"] // 2)),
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
            hours = (now - d["last_collect_ts"]) / 3600.0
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


def create_dice_room(creator_id: int, creator_name: str, bet: int) -> int:
    with get_conn() as conn:
        cur = conn.execute(
            "INSERT INTO dice_rooms (creator_id, creator_name, bet, created_at) VALUES (?, ?, ?, ?)",
            (creator_id, creator_name, bet, time.time()),
        )
        conn.commit()
        return int(cur.lastrowid)


def get_dice_rooms(limit: int = 10) -> list[dict]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM dice_rooms ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
        return [dict(r) for r in rows]


def pop_dice_room(room_id: int) -> dict | None:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM dice_rooms WHERE id = ?", (room_id,)).fetchone()
        if not row:
            return None
        conn.execute("DELETE FROM dice_rooms WHERE id = ?", (room_id,))
        conn.commit()
        return dict(row)


def get_stats() -> tuple[int, int, int]:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT COUNT(*) AS u, COALESCE(SUM(rub), 0) AS r, COALESCE(SUM(usd), 0) AS d FROM users"
        ).fetchone()
        return row["u"], row["r"], row["d"]
