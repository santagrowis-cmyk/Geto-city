import sqlite3
import time
from typing import Dict, Optional

import config

DB_PATH = "geto_city.db"

UNIQUE_BIZ_KEYS = (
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
                custom_nick TEXT,
                last_nick_change_at REAL NOT NULL DEFAULT 0.0,
                daily_streak INTEGER NOT NULL DEFAULT 0,
                last_daily_at REAL NOT NULL DEFAULT 0.0,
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

            CREATE TABLE IF NOT EXISTS resource_stamina (
                user_id INTEGER NOT NULL,
                work_key TEXT NOT NULL,
                stamina REAL NOT NULL DEFAULT 100.0,
                updated_at REAL NOT NULL,
                PRIMARY KEY (user_id, work_key)
            );

            CREATE TABLE IF NOT EXISTS inventory (
                user_id INTEGER NOT NULL,
                item_key TEXT NOT NULL,
                qty INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY (user_id, item_key)
            );

            CREATE TABLE IF NOT EXISTS tools (
                user_id INTEGER NOT NULL,
                work_key TEXT NOT NULL,
                tier TEXT,
                PRIMARY KEY (user_id, work_key)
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
        cols = [r["name"] for r in conn.execute("PRAGMA table_info(users)").fetchall()]
        if "dollars" not in cols:
            conn.execute("ALTER TABLE users ADD COLUMN dollars INTEGER NOT NULL DEFAULT 0")
        if "custom_nick" not in cols:
            conn.execute("ALTER TABLE users ADD COLUMN custom_nick TEXT")
        if "last_nick_change_at" not in cols:
            conn.execute("ALTER TABLE users ADD COLUMN last_nick_change_at REAL NOT NULL DEFAULT 0.0")
        if "daily_streak" not in cols:
            conn.execute("ALTER TABLE users ADD COLUMN daily_streak INTEGER NOT NULL DEFAULT 0")
        if "last_daily_at" not in cols:
            conn.execute("ALTER TABLE users ADD COLUMN last_daily_at REAL NOT NULL DEFAULT 0.0")

        ucols = [r["name"] for r in conn.execute("PRAGMA table_info(unique_businesses)").fetchall()]
        if "sell_price" not in ucols:
            conn.execute("ALTER TABLE unique_businesses ADD COLUMN sell_price INTEGER")

        for ub_key in UNIQUE_BIZ_KEYS:
            conn.execute(
                """
                INSERT OR IGNORE INTO unique_businesses (biz_key, owner_id, level, accrued, sell_price)
                VALUES (?, NULL, 0, 0, NULL)
                """,
                (ub_key,),
            )
        conn.commit()


def _regen_stamina(
    current: float,
    max_val: float,
    regen_seconds: float,
    updated_at: float,
    now: float,
) -> tuple[float, float]:
    if current >= max_val:
        return max_val, now
    elapsed = max(0.0, now - updated_at)
    restored = (elapsed / regen_seconds) * max_val
    new_val = min(max_val, current + restored)
    return new_val, now


def ensure_user(user_id: int, username: Optional[str] = None) -> sqlite3.Row:
    now = time.time()
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)).fetchone()
        if row is None:
            conn.execute(
                """
                INSERT INTO users (
                    user_id, username, custom_nick, last_nick_change_at,
                    daily_streak, last_daily_at, balance, dollars, bank, level, xp,
                    small_food, big_food, main_stamina, main_stamina_updated_at, created_at
                ) VALUES (?, ?, NULL, 0.0, 0, 0.0, ?, 0, 0, 1, 0, ?, ?, ?, ?, ?)
                """,
                (
                    user_id,
                    username,
                    config.START_RUBLES,
                    config.START_SMALL_FOOD,
                    config.START_BIG_FOOD,
                    float(config.MAIN_STAMINA_MAX),
                    now,
                    now,
                ),
            )
            for work_key in ("mine", "factory", "farm"):
                conn.execute(
                    """
                    INSERT OR IGNORE INTO resource_stamina (user_id, work_key, stamina, updated_at)
                    VALUES (?, ?, ?, ?)
                    """,
                    (user_id, work_key, float(config.RESOURCE_STAMINA_MAX), now),
                )
            conn.commit()
        elif username and row["username"] != username:
            conn.execute("UPDATE users SET username = ? WHERE user_id = ?", (username, user_id))
            conn.commit()

        row = conn.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)).fetchone()
        regen_stamina, _ = _regen_stamina(
            float(row["main_stamina"]),
            float(config.MAIN_STAMINA_MAX),
            float(config.MAIN_STAMINA_REGEN_SECONDS),
            float(row["main_stamina_updated_at"]),
            now,
        )
        if abs(regen_stamina - float(row["main_stamina"])) > 1e-6 or now - float(row["main_stamina_updated_at"]) >= 1.0:
            conn.execute(
                "UPDATE users SET main_stamina = ?, main_stamina_updated_at = ? WHERE user_id = ?",
                (regen_stamina, now, user_id),
            )
            conn.commit()
            row = conn.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)).fetchone()
        return row


def get_resource_stamina(user_id: int, work_key: str) -> float:
    now = time.time()
    ensure_user(user_id)
    with get_connection() as conn:
        row = conn.execute(
            "SELECT stamina, updated_at FROM resource_stamina WHERE user_id = ? AND work_key = ?",
            (user_id, work_key),
        ).fetchone()
        if row is None:
            conn.execute(
                "INSERT INTO resource_stamina (user_id, work_key, stamina, updated_at) VALUES (?, ?, ?, ?)",
                (user_id, work_key, float(config.RESOURCE_STAMINA_MAX), now),
            )
            conn.commit()
            return float(config.RESOURCE_STAMINA_MAX)

        val, _ = _regen_stamina(
            float(row["stamina"]),
            float(config.RESOURCE_STAMINA_MAX),
            float(config.RESOURCE_STAMINA_REGEN_SECONDS),
            float(row["updated_at"]),
            now,
        )
        conn.execute(
            "UPDATE resource_stamina SET stamina = ?, updated_at = ? WHERE user_id = ? AND work_key = ?",
            (val, now, user_id, work_key),
        )
        conn.commit()
        return val


def set_resource_stamina(user_id: int, work_key: str, stamina: float) -> None:
    now = time.time()
    clamped = max(0.0, min(float(config.RESOURCE_STAMINA_MAX), stamina))
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO resource_stamina (user_id, work_key, stamina, updated_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(user_id, work_key)
            DO UPDATE SET stamina = excluded.stamina, updated_at = excluded.updated_at
            """,
            (user_id, work_key, clamped, now),
        )
        conn.commit()


def set_main_stamina(user_id: int, stamina: float) -> None:
    now = time.time()
    clamped = max(0.0, min(float(config.MAIN_STAMINA_MAX), stamina))
    with get_connection() as conn:
        conn.execute(
            "UPDATE users SET main_stamina = ?, main_stamina_updated_at = ? WHERE user_id = ?",
            (clamped, now, user_id),
        )
        conn.commit()


def add_item(user_id: int, item_key: str, delta: int) -> int:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT qty FROM inventory WHERE user_id = ? AND item_key = ?",
            (user_id, item_key),
        ).fetchone()
        current = int(row["qty"]) if row else 0
        new_qty = max(0, current + delta)
        conn.execute(
            """
            INSERT INTO inventory (user_id, item_key, qty)
            VALUES (?, ?, ?)
            ON CONFLICT(user_id, item_key) DO UPDATE SET qty = excluded.qty
            """,
            (user_id, item_key, new_qty),
        )
        conn.commit()
        return new_qty


def get_inventory(user_id: int) -> Dict[str, int]:
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT item_key, qty FROM inventory WHERE user_id = ? AND qty > 0",
            (user_id,),
        ).fetchall()
        return {r["item_key"]: int(r["qty"]) for r in rows}


def get_tool_tier(user_id: int, work_key: str) -> Optional[str]:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT tier FROM tools WHERE user_id = ? AND work_key = ?",
            (user_id, work_key),
        ).fetchone()
        return row["tier"] if row else None


def set_tool_tier(user_id: int, work_key: str, tier: str) -> None:
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO tools (user_id, work_key, tier)
            VALUES (?, ?, ?)
            ON CONFLICT(user_id, work_key) DO UPDATE SET tier = excluded.tier
            """,
            (user_id, work_key, tier),
        )
        conn.commit()


def add_casino_treasury(delta: int) -> None:
    with get_connection() as conn:
        conn.execute(
            "UPDATE casino_treasury SET balance = MAX(0, balance + ?) WHERE id = 1",
            (delta,),
        )
        conn.commit()
