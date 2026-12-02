import asyncio
import json
import time
from typing import Any, Dict, List, Optional, Tuple
import aiosqlite

DB_NAME = "economy_game.db"

# Курсы валют
RUB_PER_USD = 2000.0
STARS_PER_USD = 2.0        # 1 $ = 2 звезды
USD_PER_STAR = 1.5         # 1 звезда = 1.5 $ (для пакетов/обмена)

# Предметы крафта (обычные + легендарные по 150$ + мифические по 500$)
CRAFT_ITEMS: Dict[str, Dict[str, Any]] = {
    # Обычные / редкие / эпические (примеры с ID)
    "cr_1": {
        "id": "cr_1",
        "name": "Усиленная кирка",
        "rarity": "Обычный",
        "shop_usd": None,
        "work_mult": 1.05,
        "cd_mult": 0.97,
        "base_sell_rub": 1200,
    },
    "cr_2": {
        "id": "cr_2",
        "name": "Инженерный набор",
        "rarity": "Редкий",
        "shop_usd": None,
        "work_mult": 1.10,
        "cd_mult": 0.95,
        "base_sell_rub": 3500,
    },
    "cr_3": {
        "id": "cr_3",
        "name": "Турбо-экзоскелет",
        "rarity": "Эпический",
        "shop_usd": None,
        "work_mult": 1.18,
        "cd_mult": 0.90,
        "base_sell_rub": 9000,
    },
    # Легендарные крафт-предметы — 150 $ в магазине за $
    "cr_leg_1": {
        "id": "cr_leg_1",
        "name": "Хроно-бур «Атлант»",
        "rarity": "Легендарный",
        "shop_usd": 150,
        "work_mult": 1.30,
        "cd_mult": 0.85,
        "base_sell_rub": 25000,
    },
    "cr_leg_2": {
        "id": "cr_leg_2",
        "name": "Квантовый манипулятор",
        "rarity": "Легендарный",
        "shop_usd": 150,
        "work_mult": 1.32,
        "cd_mult": 0.84,
        "base_sell_rub": 26000,
    },
    # Мифические крафт-предметы — 500 $ в магазине за $
    "cr_myth_1": {
        "id": "cr_myth_1",
        "name": "Ядро гипер-синтеза",
        "rarity": "Мифический",
        "shop_usd": 500,
        "work_mult": 1.55,
        "cd_mult": 0.75,
        "base_sell_rub": 85000,
    },
    "cr_myth_2": {
        "id": "cr_myth_2",
        "name": "Перчатка Творца",
        "rarity": "Мифический",
        "shop_usd": 500,
        "work_mult": 1.60,
        "cd_mult": 0.72,
        "base_sell_rub": 90000,
    },
}

# Хавчики (восстановление энергии)
FOOD_ITEMS: Dict[str, Dict[str, Any]] = {
    "food_1": {"id": "food_1", "name": "Шаурма «Бомба»", "energy": 25, "price_usd": 10, "price_rub": 2000},
    "food_2": {"id": "food_2", "name": "Стейк Прайм", "energy": 60, "price_usd": 22, "price_rub": 4500},
    "food_3": {"id": "food_3", "name": "Эликсир бодрости", "energy": 100, "price_usd": 35, "price_rub": 7000},
}

# Ресурсы для крафта / скупщика
RESOURCES: Dict[str, Dict[str, Any]] = {
    "res_iron": {"id": "res_iron", "name": "Железная руда", "sell_rub": 150},
    "res_gold": {"id": "res_gold", "name": "Золотой слиток", "sell_rub": 600},
    "res_core": {"id": "res_core", "name": "Редкий сплав", "sell_rub": 1800},
}

# Рецепты крафта: output_item_id -> {"chance": %, "materials": {res_id: qty}}
CRAFT_RECIPES: Dict[str, Dict[str, Any]] = {
    "cr_1": {"chance": 85, "materials": {"res_iron": 5}},
    "cr_2": {"chance": 65, "materials": {"res_iron": 8, "res_gold": 3}},
    "cr_3": {"chance": 45, "materials": {"res_gold": 6, "res_core": 2}},
    "cr_leg_1": {"chance": 25, "materials": {"res_gold": 12, "res_core": 5}},
    "cr_leg_2": {"chance": 22, "materials": {"res_gold": 15, "res_core": 6}},
    "cr_myth_1": {"chance": 12, "materials": {"res_core": 12, "res_gold": 25}},
    "cr_myth_2": {"chance": 10, "materials": {"res_core": 15, "res_gold": 30}},
}

# Работы: base_pay_rub, success_chance (%), energy_cost, cooldown_sec
JOBS: Dict[str, Dict[str, Any]] = {
    "job_loader": {
        "id": "job_loader",
        "name": "Грузчик на складе",
        "pay_rub": 2500,
        "success_chance": 80,
        "energy": 15,
        "cd": 30,
    },
    "job_mechanic": {
        "id": "job_mechanic",
        "name": "Автомеханик",
        "pay_rub": 7500,
        "success_chance": 70,
        "energy": 25,
        "cd": 60,
    },
    "job_architect": {
        "id": "job_architect",
        "name": "Главный инженер",
        "pay_rub": 22000,
        "success_chance": 60,
        "energy": 40,
        "cd": 120,
    },
}

# Бизнесы:
# limited=True -> доход идёт от игроков (включая маркет)
# limited=False -> доход не от игроков
BUSINESSES: Dict[str, Dict[str, Any]] = {
    "biz_kiosk": {
        "id": "biz_kiosk",
        "name": "Ларёк у метро",
        "price_rub": 40000,
        "income_rub_per_cycle": 3500,
        "limited": False,
        "limit": None,
    },
    "biz_cafe": {
        "id": "biz_cafe",
        "name": "Кофейня",
        "price_rub": 120000,
        "income_rub_per_cycle": 12000,
        "limited": True,
        "limit": 50,  # Лимит 50
    },
    "biz_market": {
        "id": "biz_market",
        "name": "Маркет",
        "price_rub": 250000,
        "income_rub_per_cycle": 25000,
        "limited": True,  # Доход от игроков -> лимитированный
        "limit": 20,
    },
    "biz_factory": {
        "id": "biz_factory",
        "name": "Частный завод",
        "price_rub": 500000,
        "income_rub_per_cycle": 48000,
        "limited": False,
        "limit": None,
    },
    "biz_mall": {
        "id": "biz_mall",
        "name": "Торговый центр",
        "price_rub": 950000,
        "income_rub_per_cycle": 90000,
        "limited": True,
        "limit": 10,
    },
}

# Автосалон за рубли (3 класса):
# Низкий класс: 15 машин (+1 рейтинг)
# Средний класс: 20 машин (+3 рейтинг)
# Премиум-класс: 10 машин (+8 рейтинг, цель ~1 неделя активной игры)
CARS: Dict[str, Dict[str, Any]] = {}

_low_names = [
    "Lada Granta", "ВАЗ-2114", "Daewoo Nexia", "Chevrolet Cobalt", "Renault Logan",
    "Hyundai Solaris", "Kia Rio", "Volkswagen Polo", "Skoda Rapid", "Nissan Almera",
    "Toyota Corolla E150", "Ford Focus II", "Mazda 3 BK", "Opel Astra H", "Mitsubishi Lancer IX"
]
for i, name in enumerate(_low_names, start=1):
    CARS[f"car_low_{i:02d}"] = {
        "id": f"car_low_{i:02d}",
        "name": name,
        "class": "low",
        "class_label": "Низкий класс",
        "price_rub": 15000 + i * 3500,
        "quality": 20 + i * 2,
        "rating": 1,
    }

_mid_names = [
    "BMW E39 530i", "Mercedes-Benz W211", "Audi A6 C6", "Volkswagen Golf GTI", "Toyota Camry XV50",
    "Honda Accord VIII", "Mazda 6 GJ", "Subaru WRX", "Lexus IS250", "Infiniti G35",
    "Volvo S60", "Peugeot 508", "Kia Stinger", "Hyundai Sonata DN8", "Skoda Octavia A8",
    "Ford Mustang EcoBoost", "Dodge Charger SXT", "Jeep Grand Cherokee", "Nissan 350Z", "Audi S4 B8"
]
for i, name in enumerate(_mid_names, start=1):
    CARS[f"car_mid_{i:02d}"] = {
        "id": f"car_mid_{i:02d}",
        "name": name,
        "class": "mid",
        "class_label": "Средний класс",
        "price_rub": 110000 + i * 18000,
        "quality": 50 + i * 2,
        "rating": 3,
    }

_prem_names = [
    "Porsche 911 Carrera", "Mercedes-AMG GT 63", "BMW M5 F90", "Audi RS6 Avant", "Lamborghini Huracan",
    "Ferrari F8 Tributo", "Porsche Panamera Turbo S", "Range Rover Autobiography", "Aston Martin Vantage", "McLaren 720S"
]
for i, name in enumerate(_prem_names, start=1):
    CARS[f"car_prem_{i:02d}"] = {
        "id": f"car_prem_{i:02d}",
        "name": name,
        "class": "prem",
        "class_label": "Премиум-класс",
        "price_rub": 1400000 + i * 220000,
        "quality": 85 + i,
        "rating": 8,
    }

# Дома (5 классов, не легендарные/мифические)
# Лимиты покупок по классам: 5, 4, 3, 2, 1 (максимум 15 домов)
HOUSES: Dict[str, Dict[str, Any]] = {
    "house_c1": {
        "id": "house_c1",
        "class_num": 1,
        "class_name": "1 класс · Студия у окраины",
        "price_rub": 80000,
        "max_buy": 5,
        "work_bonus_pct": 4,
        "rating": 2,
    },
    "house_c2": {
        "id": "house_c2",
        "class_num": 2,
        "class_name": "2 класс · Таунхаус",
        "price_rub": 220000,
        "max_buy": 4,
        "work_bonus_pct": 8,
        "rating": 5,
    },
    "house_c3": {
        "id": "house_c3",
        "class_num": 3,
        "class_name": "3 класс · Коттедж у леса",
        "price_rub": 550000,
        "max_buy": 3,
        "work_bonus_pct": 14,
        "rating": 10,
    },
    "house_c4": {
        "id": "house_c4",
        "class_num": 4,
        "class_name": "4 класс · Панорамная вилла",
        "price_rub": 1200000,
        "max_buy": 2,
        "work_bonus_pct": 22,
        "rating": 18,
    },
    "house_c5": {
        "id": "house_c5",
        "class_num": 5,
        "class_name": "5 класс · Императорский особняк",
        "price_rub": 2500000,
        "max_buy": 1,
        "work_bonus_pct": 35,
        "rating": 30,
    },
}

MONTH_PASS_PRICE_USD = 1000
MONTH_PASS_DURATION_SEC = 30 * 24 * 3600


def get_all_items_catalog() -> Dict[str, Dict[str, Any]]:
    """Единый справочник всех предметов с ID для админки."""
    catalog: Dict[str, Dict[str, Any]] = {}
    for k, v in CRAFT_ITEMS.items():
        catalog[k] = {**v, "category": "craft"}
    for k, v in FOOD_ITEMS.items():
        catalog[k] = {**v, "category": "food"}
    for k, v in RESOURCES.items():
        catalog[k] = {**v, "category": "resource"}
    for k, v in CARS.items():
        catalog[k] = {**v, "category": "car"}
    for k, v in HOUSES.items():
        catalog[k] = {**v, "category": "house"}
    return catalog


class Database:
    def __init__(self, db_path: str = DB_NAME):
        self.db_path = db_path
        self._lock = asyncio.Lock()

    async def init(self) -> None:
        async with aiosqlite.connect(self.db_path) as db:
            await db.executescript("""
                CREATE TABLE IF NOT EXISTS users (
                    user_id INTEGER PRIMARY KEY,
                    username TEXT,
                    full_name TEXT,
                    rub REAL NOT NULL DEFAULT 10000.0,
                    usd REAL NOT NULL DEFAULT 0.0,
                    stars INTEGER NOT NULL DEFAULT 0,
                    bank_rub REAL NOT NULL DEFAULT 0.0,
                    last_deposit_ts REAL NOT NULL DEFAULT 0.0,
                    energy INTEGER NOT NULL DEFAULT 100,
                    max_energy INTEGER NOT NULL DEFAULT 100,
                    spent_energy INTEGER NOT NULL DEFAULT 0,
                    online_seconds INTEGER NOT NULL DEFAULT 0,
                    last_seen_ts REAL NOT NULL DEFAULT 0.0,
                    work_cd_until REAL NOT NULL DEFAULT 0.0,
                    pass_until REAL NOT NULL DEFAULT 0.0,
                    inventory_json TEXT NOT NULL DEFAULT '{}',
                    cars_json TEXT NOT NULL DEFAULT '[]',
                    houses_json TEXT NOT NULL DEFAULT '{}',
                    businesses_json TEXT NOT NULL DEFAULT '{}',
                    created_at REAL NOT NULL DEFAULT 0.0
                );

                CREATE TABLE IF NOT EXISTS market_listings (
                    listing_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    seller_id INTEGER NOT NULL,
                    item_id TEXT NOT NULL,
                    item_name TEXT NOT NULL,
                    qty INTEGER NOT NULL,
                    price_rub REAL NOT NULL,
                    created_at REAL NOT NULL
                );

                CREATE TABLE IF NOT EXISTS rentals (
                    rental_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    owner_id INTEGER NOT NULL,
                    renter_id INTEGER,
                    item_id TEXT NOT NULL,
                    item_name TEXT NOT NULL,
                    price_per_hour_rub REAL NOT NULL,
                    duration_hours INTEGER NOT NULL,
                    status TEXT NOT NULL DEFAULT 'open', -- open | active | finished
                    started_at REAL,
                    ends_at REAL
                );

                CREATE TABLE IF NOT EXISTS auctions (
                    auction_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    seller_id INTEGER NOT NULL,
                    biz_id TEXT NOT NULL,
                    biz_name TEXT NOT NULL,
                    currency TEXT NOT NULL, -- 'RUB' or 'USD'
                    start_price REAL NOT NULL,
                    current_bid REAL NOT NULL,
                    highest_bidder_id INTEGER,
                    ends_at REAL NOT NULL,
                    status TEXT NOT NULL DEFAULT 'active' -- active | closed
                );
            """)
            await db.commit()

    async def ensure_user(self, user_id: int, username: str = "", full_name: str = "") -> Dict[str, Any]:
        now = time.time()
        async with self._lock:
            async with aiosqlite.connect(self.db_path) as db:
                db.row_factory = aiosqlite.Row
                cur = await db.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
                row = await cur.fetchone()
                if not row:
                    await db.execute(
                        """
                        INSERT INTO users (
                            user_id, username, full_name, last_deposit_ts, last_seen_ts, created_at
                        ) VALUES (?, ?, ?, ?, ?, ?)
                        """,
                        (user_id, username or "", full_name or "Игрок", now, now, now),
                    )
                    await db.commit()
                    cur = await db.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
                    row = await cur.fetchone()
                else:
                    # Учитываем время онлайн в боте между действиями (кап 300 сек за один шаг)
                    elapsed = max(0.0, min(now - (row["last_seen_ts"] or now), 300.0))
                    new_online = int(row["online_seconds"]) + int(elapsed)
                    await db.execute(
                        """
                        UPDATE users
                        SET username = ?, full_name = ?, online_seconds = ?, last_seen_ts = ?
                        WHERE user_id = ?
                        """,
                        (username or row["username"], full_name or row["full_name"], new_online, now, user_id),
                    )
                    await db.commit()
                    cur = await db.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
                    row = await cur.fetchone()

                return self._row_to_user(row)

    def _row_to_user(self, row: aiosqlite.Row) -> Dict[str, Any]:
        d = dict(row)
        d["inventory"] = json.loads(d.pop("inventory_json") or "{}")
        d["cars"] = json.loads(d.pop("cars_json") or "[]")
        d["houses"] = json.loads(d.pop("houses_json") or "{}")
        d["businesses"] = json.loads(d.pop("businesses_json") or "{}")
        d["has_pass"] = float(d.get("pass_until") or 0.0) > time.time()
        return d

    async def get_user(self, user_id: int) -> Optional[Dict[str, Any]]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cur = await db.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
            row = await cur.fetchone()
            return self._row_to_user(row) if row else None

    async def save_user_fields(self, user_id: int, fields: Dict[str, Any]) -> None:
        if "inventory" in fields:
            fields["inventory_json"] = json.dumps(fields.pop("inventory"), ensure_ascii=False)
        if "cars" in fields:
            fields["cars_json"] = json.dumps(fields.pop("cars"), ensure_ascii=False)
        if "houses" in fields:
            fields["houses_json"] = json.dumps(fields.pop("houses"), ensure_ascii=False)
        if "businesses" in fields:
            fields["businesses_json"] = json.dumps(fields.pop("businesses"), ensure_ascii=False)
        fields.pop("has_pass", None)

        if not fields:
            return
        set_clause = ", ".join(f"{k} = ?" for k in fields.keys())
        values = list(fields.values()) + [user_id]
        async with self._lock:
            async with aiosqlite.connect(self.db_path) as db:
                await db.execute(f"UPDATE users SET {set_clause} WHERE user_id = ?", values)
                await db.commit()

    def calculate_rating(self, user: Dict[str, Any]) -> int:
        rating = 0
        for car_id in user.get("cars", []):
            car = CARS.get(car_id)
            if car:
                rating += int(car["rating"])
        for house_id, qty in user.get("houses", {}).items():
            house = HOUSES.get(house_id)
            if house:
                rating += int(house["rating"]) * int(qty)
        return rating

    def calculate_house_work_bonus(self, user: Dict[str, Any]) -> float:
        """Возвращает множитель зарплаты от домов (например, 1.25 = +25%)."""
        bonus_pct = 0.0
        for house_id, qty in user.get("houses", {}).items():
            house = HOUSES.get(house_id)
            if house:
                bonus_pct += float(house["work_bonus_pct"]) * int(qty)
        return 1.0 + (bonus_pct / 100.0)

    def calculate_craft_item_boosts(self, user: Dict[str, Any]) -> Tuple[float, float]:
        """Возвращает (work_mult, cd_mult) от крафт-предметов в инвентаре."""
        work_mult = 1.0
        cd_mult = 1.0
        inv = user.get("inventory", {})
        for item_id, qty in inv.items():
            if qty > 0 and item_id in CRAFT_ITEMS:
                it = CRAFT_ITEMS[item_id]
                work_mult *= float(it["work_mult"])
                cd_mult *= float(it["cd_mult"])
        return work_mult, cd_mult

    async def accrue_bank_interest(self, user_id: int) -> Tuple[int, float]:
        """
        Каждые 12 часов начисляет +10% на вклад (или +15% при активном месячном пропуске).
        Возвращает (число_начисленных_периодов, сумма_начислений).
        """
        user = await self.get_user(user_id)
        if not user:
            return 0, 0.0
        bank_rub = float(user["bank_rub"])
        last_ts = float(user["last_deposit_ts"] or time.time())
        now = time.time()
        period_sec = 12 * 3600

        if bank_rub <= 0 or now - last_ts < period_sec:
            return 0, 0.0

        periods = int((now - last_ts) // period_sec)
        rate = 0.15 if user["has_pass"] else 0.10
        new_balance = bank_rub * ((1.0 + rate) ** periods)
        added = round(new_balance - bank_rub, 2)
        new_last_ts = last_ts + periods * period_sec

        await self.save_user_fields(user_id, {
            "bank_rub": round(new_balance, 2),
            "last_deposit_ts": new_last_ts,
        })
        return periods, added

    async def count_limited_business_owners(self, biz_id: str) -> int:
        """Считает, сколько лимитированных бизнесов данного типа уже куплено/выдано."""
        count = 0
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cur = await db.execute("SELECT businesses_json FROM users")
            rows = await cur.fetchall()
            for r in rows:
                biz_map = json.loads(r["businesses_json"] or "{}")
                if int(biz_map.get(biz_id, 0)) > 0:
                    count += int(biz_map.get(biz_id, 0))
        return count

    async def get_all_users(self) -> List[Dict[str, Any]]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cur = await db.execute("SELECT * FROM users")
            rows = await cur.fetchall()
            return [self._row_to_user(r) for r in rows]

    async def add_market_listing(self, seller_id: int, item_id: str, qty: int, price_rub: float) -> Tuple[bool, str]:
        catalog = get_all_items_catalog()
        item = catalog.get(item_id)
        if not item:
            return False, "Предмет не найден."
        user = await self.get_user(seller_id)
        if not user:
            return False, "Пользователь не найден."
        inv = user["inventory"]
        if int(inv.get(item_id, 0)) < qty:
            return False, "Недостаточно предметов в инвентаре."

        inv[item_id] = int(inv.get(item_id, 0)) - qty
        if inv[item_id] <= 0:
            inv.pop(item_id, None)

        await self.save_user_fields(seller_id, {"inventory": inv})
        async with self._lock:
            async with aiosqlite.connect(self.db_path) as db:
                await db.execute(
                    """
                    INSERT INTO market_listings (seller_id, item_id, item_name, qty, price_rub, created_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (seller_id, item_id, item["name"], qty, price_rub, time.time()),
                )
                await db.commit()
        return True, "Лот выставлен на рынок."

    async def buy_market_listing(self, buyer_id: int, listing_id: int) -> Tuple[bool, str]:
        async with self._lock:
            async with aiosqlite.connect(self.db_path) as db:
                db.row_factory = aiosqlite.Row
                cur = await db.execute("SELECT * FROM market_listings WHERE listing_id = ?", (listing_id,))
                lot = await cur.fetchone()
                if not lot:
                    return False, "Лот уже продан или снят."
                if lot["seller_id"] == buyer_id:
                    return False, "Нельзя купить собственный лот."

                cur_b = await db.execute("SELECT * FROM users WHERE user_id = ?", (buyer_id,))
                buyer_row = await cur_b.fetchone()
                if not buyer_row:
                    return False, "Покупатель не найден."
                buyer = self._row_to_user(buyer_row)

                # Комиссия рынка: 5% обычно, 2% с месячным пропуском
                fee_rate = 0.02 if buyer["has_pass"] else 0.05
                total_cost = round(float(lot["price_rub"]) * (1.0 + fee_rate), 2)
                if float(buyer["rub"]) < total_cost:
                    return False, f"Недостаточно рублей (нужно {total_cost:,.0f} ₽ с учётом комиссии {fee_rate*100:.0f}%)."

                buyer_inv = buyer["inventory"]
                buyer_inv[lot["item_id"]] = int(buyer_inv.get(lot["item_id"], 0)) + int(lot["qty"])

                await db.execute(
                    "UPDATE users SET rub = rub - ?, inventory_json = ? WHERE user_id = ?",
                    (total_cost, json.dumps(buyer_inv, ensure_ascii=False), buyer_id),
                )
                await db.execute(
                    "UPDATE users SET rub = rub + ? WHERE user_id = ?",
                    (float(lot["price_rub"]), lot["seller_id"]),
                )
                await db.execute("DELETE FROM market_listings WHERE listing_id = ?", (listing_id,))
                await db.commit()
        return True, f"Куплено: {lot['item_name']} x{lot['qty']}!"

    async def create_rental(self, owner_id: int, item_id: str, price_per_hour_rub: float, duration_hours: int) -> Tuple[bool, str]:
        if item_id not in CRAFT_ITEMS:
            return False, "В аренду можно сдавать только крафт-предметы."
        if price_per_hour_rub <= 0 or duration_hours <= 0:
            return False, "Цена за час и длительность должны быть больше 0."
        user = await self.get_user(owner_id)
        if not user:
            return False, "Игрок не найден."
        inv = user["inventory"]
        if int(inv.get(item_id, 0)) < 1:
            return False, "У вас нет этого крафт-предмета в инвентаре."

        inv[item_id] -= 1
        if inv[item_id] <= 0:
            inv.pop(item_id, None)
        await self.save_user_fields(owner_id, {"inventory": inv})

        async with self._lock:
            async with aiosqlite.connect(self.db_path) as db:
                await db.execute(
                    """
                    INSERT INTO rentals (owner_id, item_id, item_name, price_per_hour_rub, duration_hours, status)
                    VALUES (?, ?, ?, ?, ?, 'open')
                    """,
                    (owner_id, item_id, CRAFT_ITEMS[item_id]["name"], price_per_hour_rub, duration_hours),
                )
                await db.commit()
        return True, "Предмет выставлен в аренду."

    async def take_rental(self, renter_id: int, rental_id: int) -> Tuple[bool, str]:
        now = time.time()
        async with self._lock:
            async with aiosqlite.connect(self.db_path) as db:
                db.row_factory = aiosqlite.Row
                cur = await db.execute("SELECT * FROM rentals WHERE rental_id = ? AND status = 'open'", (rental_id,))
                r = await cur.fetchone()
                if not r:
                    return False, "Аренда недоступна."
                if r["owner_id"] == renter_id:
                    return False, "Нельзя арендовать свой предмет."

                cur_u = await db.execute("SELECT * FROM users WHERE user_id = ?", (renter_id,))
                u_row = await cur_u.fetchone()
                renter = self._row_to_user(u_row)
                total_rub = round(float(r["price_per_hour_rub"]) * int(r["duration_hours"]), 2)
                if float(renter["rub"]) < total_rub:
                    return False, f"Недостаточно рублей (нужно {total_rub:,.0f} ₽)."

                ends_at = now + int(r["duration_hours"]) * 3600
                await db.execute("UPDATE users SET rub = rub - ? WHERE user_id = ?", (total_rub, renter_id))
                await db.execute("UPDATE users SET rub = rub + ? WHERE user_id = ?", (total_rub, r["owner_id"]))
                await db.execute(
                    """
                    UPDATE rentals
                    SET renter_id = ?, status = 'active', started_at = ?, ends_at = ?
                    WHERE rental_id = ?
                    """,
                    (renter_id, now, ends_at, rental_id),
                )
                await db.commit()
        return True, f"Вы арендовали {r['item_name']} на {r['duration_hours']} ч.!"

    async def process_expired_rentals(self) -> None:
        """Возвращает арендованные крафт-предметы владельцам по истечении срока."""
        now = time.time()
        async with self._lock:
            async with aiosqlite.connect(self.db_path) as db:
                db.row_factory = aiosqlite.Row
                cur = await db.execute(
                    "SELECT * FROM rentals WHERE status = 'active' AND ends_at <= ?",
                    (now,),
                )
                expired = await cur.fetchall()
                for r in expired:
                    cur_o = await db.execute("SELECT inventory_json FROM users WHERE user_id = ?", (r["owner_id"],))
                    o_row = await cur_o.fetchone()
                    if o_row:
                        inv = json.loads(o_row["inventory_json"] or "{}")
                        inv[r["item_id"]] = int(inv.get(r["item_id"], 0)) + 1
                        await db.execute(
                            "UPDATE users SET inventory_json = ? WHERE user_id = ?",
                            (json.dumps(inv, ensure_ascii=False), r["owner_id"]),
                        )
                    await db.execute("UPDATE rentals SET status = 'finished' WHERE rental_id = ?", (r["rental_id"],))
                if expired:
                    await db.commit()

    async def get_user_active_rental_boosts(self, user_id: int) -> Tuple[float, float]:
        await self.process_expired_rentals()
        now = time.time()
        work_mult = 1.0
        cd_mult = 1.0
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cur = await db.execute(
                "SELECT item_id FROM rentals WHERE renter_id = ? AND status = 'active' AND ends_at > ?",
                (user_id, now),
            )
            rows = await cur.fetchall()
            for r in rows:
                it = CRAFT_ITEMS.get(r["item_id"])
                if it:
                    work_mult *= float(it["work_mult"])
                    cd_mult *= float(it["cd_mult"])
        return work_mult, cd_mult

    async def create_limited_business_auction(
        self, seller_id: int, biz_id: str, currency: str, start_price: float, duration_hours: int = 24
    ) -> Tuple[bool, str]:
        biz = BUSINESSES.get(biz_id)
        if not biz or not biz["limited"]:
            return False, "На аукцион можно выставлять только лимитированные бизнесы."
        currency = currency.upper()
        if currency not in ("RUB", "USD"):
            return False, "Валюта аукциона должна быть RUB или USD."
        if start_price <= 0:
            return False, "Начальная цена должна быть больше 0."

        user = await self.get_user(seller_id)
        if not user:
            return False, "Игрок не найден."
        biz_map = user["businesses"]
        if int(biz_map.get(biz_id, 0)) < 1:
            return False, "У вас нет этого бизнеса."

        biz_map[biz_id] -= 1
        if biz_map[biz_id] <= 0:
            biz_map.pop(biz_id, None)
        await self.save_user_fields(seller_id, {"businesses": biz_map})

        ends_at = time.time() + duration_hours * 3600
        async with self._lock:
            async with aiosqlite.connect(self.db_path) as db:
                await db.execute(
                    """
                    INSERT INTO auctions (seller_id, biz_id, biz_name, currency, start_price, current_bid, ends_at, status)
                    VALUES (?, ?, ?, ?, ?, ?, ?, 'active')
                    """,
                    (seller_id, biz_id, biz["name"], currency, start_price, start_price, ends_at),
                )
                await db.commit()
        return True, f"Бизнес «{biz['name']}» выставлен на аукцион ({currency})!"

    async def place_auction_bid(self, bidder_id: int, auction_id: int, bid_amount: float) -> Tuple[bool, str]:
        now = time.time()
        async with self._lock:
            async with aiosqlite.connect(self.db_path) as db:
                db.row_factory = aiosqlite.Row
                cur = await db.execute("SELECT * FROM auctions WHERE auction_id = ? AND status = 'active'", (auction_id,))
                auc = await cur.fetchone()
                if not auc:
                    return False, "Аукцион не найден или завершён."
                if now >= float(auc["ends_at"]):
                    return False, "Время аукциона истекло."
                if auc["seller_id"] == bidder_id:
                    return False, "Нельзя ставить на свой лот."
                if bid_amount <= float(auc["current_bid"]):
                    return False, f"Ставка должна быть выше текущей ({auc['current_bid']})."

                cur_u = await db.execute("SELECT * FROM users WHERE user_id = ?", (bidder_id,))
                u_row = await cur_u.fetchone()
                bidder = self._row_to_user(u_row)

                curr = auc["currency"]
                bal_field = "rub" if curr == "RUB" else "usd"
                if float(bidder[bal_field]) < bid_amount:
                    return False, f"Недостаточно средств ({curr})."

                # Возвращаем ставку прошлому лидеру, если был
                prev_bidder_id = auc["highest_bidder_id"]
                prev_bid = float(auc["current_bid"])
                if prev_bidder_id and prev_bidder_id != bidder_id:
                    await db.execute(
                        f"UPDATE users SET {bal_field} = {bal_field} + ? WHERE user_id = ?",
                        (prev_bid, prev_bidder_id),
                    )

                # Списываем новую ставку с текущего лидера
                await db.execute(
                    f"UPDATE users SET {bal_field} = {bal_field} - ? WHERE user_id = ?",
                    (bid_amount, bidder_id),
                )
                await db.execute(
                    """
                    UPDATE auctions
                    SET current_bid = ?, highest_bidder_id = ?
                    WHERE auction_id = ?
                    """,
                    (bid_amount, bidder_id, auction_id),
                )
                await db.commit()
        return True, f"Ставка {bid_amount} {curr} принята!"

    async def settle_finished_auctions(self) -> None:
        now = time.time()
        async with self._lock:
            async with aiosqlite.connect(self.db_path) as db:
                db.row_factory = aiosqlite.Row
                cur = await db.execute("SELECT * FROM auctions WHERE status = 'active' AND ends_at <= ?", (now,))
                rows = await cur.fetchall()
                for auc in rows:
                    curr = auc["currency"]
                    bal_field = "rub" if curr == "RUB" else "usd"
                    winner_id = auc["highest_bidder_id"]
                    if winner_id:
                        cur_w = await db.execute("SELECT businesses_json FROM users WHERE user_id = ?", (winner_id,))
                        w_row = await cur_w.fetchone()
                        if w_row:
                            w_biz = json.loads(w_row["businesses_json"] or "{}")
                            w_biz[auc["biz_id"]] = int(w_biz.get(auc["biz_id"], 0)) + 1
                            await db.execute(
                                "UPDATE users SET businesses_json = ? WHERE user_id = ?",
                                (json.dumps(w_biz, ensure_ascii=False), winner_id),
                            )
                        await db.execute(
                            f"UPDATE users SET {bal_field} = {bal_field} + ? WHERE user_id = ?",
                            (float(auc["current_bid"]), auc["seller_id"]),
                        )
                    else:
                        # Никто не поставил — возвращаем бизнес продавцу
                        cur_s = await db.execute("SELECT businesses_json FROM users WHERE user_id = ?", (auc["seller_id"],))
                        s_row = await cur_s.fetchone()
                        if s_row:
                            s_biz = json.loads(s_row["businesses_json"] or "{}")
                            s_biz[auc["biz_id"]] = int(s_biz.get(auc["biz_id"], 0)) + 1
                            await db.execute(
                                "UPDATE users SET businesses_json = ? WHERE user_id = ?",
                                (json.dumps(s_biz, ensure_ascii=False), auc["seller_id"]),
                            )
                    await db.execute("UPDATE auctions SET status = 'closed' WHERE auction_id = ?", (auc["auction_id"],))
                if rows:
                    await db.commit()
