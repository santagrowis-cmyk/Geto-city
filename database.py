import sqlite3
import time
from typing import Optional

DB_PATH = "geto_city.db"

LIMITED_BIZ_KEYS = (
    "casino",
    "bank",
    "taxi",
    "freight",
    "construction",
    "dealership",
    "market",
)


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with get_connection() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                username TEXT,
                balance INTEGER NOT NULL DEFAULT 100,
                dollars INTEGER NOT NULL DEFAULT 0,
                bank INTEGER NOT NULL DEFAULT 0,
                level INTEGER NOT NULL DEFAULT 1,
                xp INTEGER NOT NULL DEFAULT 0,
                small_food INTEGER NOT NULL DEFAULT 1,
                big_food INTEGER NOT NULL DEFAULT 1,
                main_stamina REAL NOT NULL DEFAULT 100.0,
                main_stamina_updated_at REAL NOT NULL,
                created_at REAL NOT NULL
            );

            CREATE TABLE IF NOT EXISTS inventory (
                user_id INTEGER NOT NULL,
                item_key TEXT NOT NULL,
                qty INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY (user_id, item_key)
            );

            CREATE TABLE IF NOT EXISTS user_businesses (
                user_id INTEGER NOT NULL,
                biz_key TEXT NOT NULL,
                level INTEGER NOT NULL DEFAULT 0,
                accrued INTEGER NOT NULL DEFAULT 0,
                last_collect_at REAL NOT NULL,
                PRIMARY KEY (user_id, biz_key)
            );

            CREATE TABLE IF NOT EXISTS unique_businesses (
                biz_key TEXT PRIMARY KEY,
                owner_id INTEGER,
                level INTEGER NOT NULL DEFAULT 0,
                accrued INTEGER NOT NULL DEFAULT 0,
                sell_price INTEGER
            );

            CREATE TABLE IF NOT EXISTS market_lots (
                lot_id INTEGER PRIMARY KEY AUTOINCREMENT,
                seller_id INTEGER NOT NULL,
                item_key TEXT NOT NULL,
                qty INTEGER NOT NULL,
                price_per_unit INTEGER NOT NULL,
                created_at REAL NOT NULL
            );

            CREATE TABLE IF NOT EXISTS craft_market_lots (
                lot_id INTEGER PRIMARY KEY AUTOINCREMENT,
                seller_id INTEGER NOT NULL,
                item_key TEXT NOT NULL,
                qty INTEGER NOT NULL,
                price_per_unit INTEGER NOT NULL,
                created_at REAL NOT NULL
            );

            CREATE TABLE IF NOT EXISTS casino_treasury (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                balance INTEGER NOT NULL DEFAULT 0
            );

            INSERT OR IGNORE INTO casino_treasury (id, balance) VALUES (1, 0);
            """
        )
        u_cols = [r["name"] for r in conn.execute("PRAGMA table_info(users)").fetchall()]
        if "dollars" not in u_cols:
            conn.execute("ALTER TABLE users ADD COLUMN dollars INTEGER NOT NULL DEFAULT 0")

        b_cols = [r["name"] for r in conn.execute("PRAGMA table_info(unique_businesses)").fetchall()]
        if "sell_price" not in b_cols:
            conn.execute("ALTER TABLE unique_businesses ADD COLUMN sell_price INTEGER")

        for key in LIMITED_BIZ_KEYS:
            conn.execute(
                """
                INSERT OR IGNORE INTO unique_businesses (biz_key, owner_id, level, accrued, sell_price)
                VALUES (?, NULL, 0, 0, NULL)
                """,
                (key,),
            )
        conn.commit()


def ensure_user(user_id: int, username: Optional[str] = None) -> sqlite3.Row:
    now = time.time()
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)).fetchone()
        if row is None:
            conn.execute(
                """
                INSERT INTO users (
                    user_id, username, balance, dollars, bank, level, xp,
                    small_food, big_food, main_stamina, main_stamina_updated_at, created_at
                ) VALUES (?, ?, 100, 0, 0, 1, 0, 1, 1, 100.0, ?, ?)
                """,
                (user_id, username, now, now),
            )
            conn.commit()
        elif username and row["username"] != username:
            conn.execute("UPDATE users SET username = ? WHERE user_id = ?", (username, user_id))
            conn.commit()
        return conn.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)).fetchone()


def add_item(user_id: int, item_key: str, delta: int) -> None:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT qty FROM inventory WHERE user_id = ? AND item_key = ?",
            (user_id, item_key),
        ).fetchone()
        new_qty = max(0, (int(row["qty"]) if row else 0) + delta)
        conn.execute(
            """
            INSERT INTO inventory (user_id, item_key, qty) VALUES (?, ?, ?)
            ON CONFLICT(user_id, item_key) DO UPDATE SET qty = excluded.qty
            """,
            (user_id, item_key, new_qty),
        )
        conn.commit()


def add_casino_treasury(delta: int) -> None:
    with get_connection() as conn:
        conn.execute(
            "UPDATE casino_treasury SET balance = MAX(0, balance + ?) WHERE id = 1",
            (delta,),
        )
        conn.commit()
