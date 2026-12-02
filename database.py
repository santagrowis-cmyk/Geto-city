import asyncio
import json
import time
from typing import Any, Dict, List, Optional, Tuple
import aiosqlite

DB_NAME = "economy_game.db"

RUB_PER_USD = 2000.0
STARS_PER_USD = 2.0
USD_PER_STAR = 1.5

RARITIES_ORDER: List[str] = [
    "Обычный",
    "Редкий",
    "Эпический",
    "Легендарный",
    "Мифический",
]

RARITY_BASE_WEIGHTS: Dict[str, float] = {
    "Обычный": 42.0,
    "Редкий": 27.0,
    "Эпический": 17.0,
    "Легендарный": 9.5,
    "Мифический": 4.5,
}

RARITY_PASS_WEIGHT_DELTA: Dict[str, float] = {
    "Обычный": -12.0,
    "Редкий": 2.0,
    "Эпический": 4.0,
    "Легендарный": 3.5,
    "Мифический": 2.5,
}

RARITY_EFFECTS: Dict[str, Dict[str, Any]] = {
    "Обычный": {"work_mult": 1.06, "cd_mult": 0.96, "sell_rub": 1500},
    "Редкий": {"work_mult": 1.14, "cd_mult": 0.92, "sell_rub": 4200},
    "Эпический": {"work_mult": 1.25, "cd_mult": 0.87, "sell_rub": 11500},
    "Легендарный": {"work_mult": 1.40, "cd_mult": 0.80, "sell_rub": 28000},
    "Мифический": {"work_mult": 1.65, "cd_mult": 0.72, "sell_rub": 75000},
}

JOB_CRAFT_COST: Dict[str, int] = {
    "res_iron": 3,
    "res_parts": 2,
    "res_gold": 1,
}

RESOURCES: Dict[str, Dict[str, Any]] = {
    "res_iron": {"id": "res_iron", "name": "Железная руда", "sell_rub": 150},
    "res_gold": {"id": "res_gold", "name": "Золотой слиток", "sell_rub": 600},
    "res_core": {"id": "res_core", "name": "Редкий сплав", "sell_rub": 1800},
    "res_crop": {"id": "res_crop", "name": "Отборный урожай", "sell_rub": 180},
    "res_parts": {"id": "res_parts", "name": "Заводские детали", "sell_rub": 450},
}

CRAFTABLE_JOBS: Dict[str, str] = {
    "job_builder": "Строитель",
    "job_trucker": "Дальнобойщик",
    "job_collector": "Инкассатор",
    "job_mechanic": "Автомеханик",
    "job_dealer": "Дилер",
    "job_hacker": "Хакер",
}

JOB_CRAFT_NAMES: Dict[str, Dict[str, str]] = {
    "job_builder": {
        "Обычный": "Строительная каска и мастерок",
        "Редкий": "Лазерный уровень и перфоратор",
        "Эпический": "Гидравлический подъёмник",
        "Легендарный": "Экзо-каркас прораба",
        "Мифический": "Нано-молот Архитектора",
    },
    "job_trucker": {
        "Обычный": "Навигатор и ремкомплект",
        "Редкий": "Усиленная подвеска фуры",
        "Эпический": "Турбо-двигатель трала",
        "Легендарный": "Автопилот дальнего рейса",
        "Мифический": "Гипер-тягач «Горизонт»",
    },
    "job_collector": {
        "Обычный": "Бронежилет и сумка инкассатора",
        "Редкий": "Укреплённый броневик",
        "Эпический": "Спутниковый трекер и сейф-кейс",
        "Легендарный": "Титан-инкассатор",
        "Мифический": "Квантовый бронированный кортеж",
    },
    "job_mechanic": {
        "Обычный": "Набор ключей и домкрат",
        "Редкий": "Диагностический сканер",
        "Эпический": "Сварочный и турбо-стенд",
        "Легендарный": "Роботизированный подъёмник",
        "Мифический": "Мастерская «Абсолют»",
    },
    "job_dealer": {
        "Обычный": "Визитница и кейс",
        "Редкий": "Защищённый канал связи",
        "Эпический": "VIP-контракты и портфель",
        "Легендарный": "Синдикат-связи",
        "Мифический": "Теневой король сделок",
    },
    "job_hacker": {
        "Обычный": "Скрипт-набор и прокси",
        "Редкий": "Кастомный эксплойт-пак",
        "Эпический": "Кластер брутфорса",
        "Легендарный": "Нейро-дешифратор",
        "Мифический": "Нулевой день «Призрак»",
    },
}


def make_job_craft_id(job_id: str, rarity: str) -> str:
    idx = RARITIES_ORDER.index(rarity) + 1
    return f"jcraft_{job_id}_r{idx}"


def parse_job_craft_id(item_id: str) -> Optional[Tuple[str, str]]:
    if not item_id.startswith("jcraft_"):
        return None
    parts = item_id.split("_")
    if len(parts) < 4 or not parts[-1].startswith("r") or not parts[-1][1:].isdigit():
        return None
    r_num = int(parts[-1][1:])
    if r_num < 1 or r_num > len(RARITIES_ORDER):
        return None
    job_id = "_".join(parts[1:-1])
    if job_id not in CRAFTABLE_JOBS:
        return None
    return job_id, RARITIES_ORDER[r_num - 1]


SHOP_CRAFT_ITEMS: Dict[str, Dict[str, Any]] = {
    "cr_leg_1": {
        "id": "cr_leg_1",
        "name": "Хроно-бур «Атлант»",
        "rarity": "Легендарный",
        "shop_usd": 150,
        "work_mult": 1.32,
        "cd_mult": 0.83,
        "sell_rub": 28000,
    },
    "cr_leg_2": {
        "id": "cr_leg_2",
        "name": "Квантовый манипулятор",
        "rarity": "Легендарный",
        "shop_usd": 150,
        "work_mult": 1.35,
        "cd_mult": 0.82,
        "sell_rub": 30000,
    },
    "cr_myth_1": {
        "id": "cr_myth_1",
        "name": "Ядро гипер-синтеза",
        "rarity": "Мифический",
        "shop_usd": 500,
        "work_mult": 1.55,
        "cd_mult": 0.75,
        "sell_rub": 85000,
    },
    "cr_myth_2": {
        "id": "cr_myth_2",
        "name": "Перчатка Творца",
        "rarity": "Мифический",
        "shop_usd": 500,
        "work_mult": 1.60,
        "cd_mult": 0.72,
        "sell_rub": 95000,
    },
}

FOOD_ITEMS: Dict[str, Dict[str, Any]] = {
    "food_1": {"id": "food_1", "name": "Шаурма «Бомба»", "energy": 25, "price_usd": 10, "price_rub": 2000},
    "food_2": {"id": "food_2", "name": "Стейк Прайм", "energy": 60, "price_usd": 22, "price_rub": 4500},
    "food_3": {"id": "food_3", "name": "Эликсир бодрости", "energy": 100, "price_usd": 35, "price_rub": 7000},
}

JOBS: Dict[str, Dict[str, Any]] = {
    "job_mine": {
        "id": "job_mine",
        "name": "Шахта",
        "tier": "rookie",
        "pay_rub": 2200,
        "success_chance": 85,
        "energy": 12,
        "cd": 25,
        "drops": ["res_iron", "res_gold", "res_core"],
    },
    "job_factory": {
        "id": "job_factory",
        "name": "Завод",
        "tier": "rookie",
        "pay_rub": 2600,
        "success_chance": 85,
        "energy": 14,
        "cd": 30,
        "drops": ["res_parts", "res_iron", "res_core"],
    },
    "job_farm": {
        "id": "job_farm",
        "name": "Ферма",
        "tier": "rookie",
        "pay_rub": 2000,
        "success_chance": 88,
        "energy": 10,
        "cd": 20,
        "drops": ["res_crop", "res_iron"],
    },
    "job_builder": {
        "id": "job_builder",
        "name": "Строитель",
        "tier": "main",
        "pay_rub": 5500,
        "success_chance": 78,
        "energy": 20,
        "cd": 45,
        "drops": ["res_iron", "res_parts"],
    },
    "job_trucker": {
        "id": "job_trucker",
        "name": "Дальнобойщик",
        "tier": "main",
        "pay_rub": 8500,
        "success_chance": 75,
        "energy": 25,
        "cd": 60,
        "drops": ["res_parts", "res_gold"],
    },
    "job_collector": {
        "id": "job_collector",
        "name": "Инкассатор",
        "tier": "main",
        "pay_rub": 12000,
        "success_chance": 70,
        "energy": 28,
        "cd": 75,
        "drops": ["res_gold", "res_core"],
    },
    "job_mechanic": {
        "id": "job_mechanic",
        "name": "Автомеханик",
        "tier": "main",
        "pay_rub": 9500,
        "success_chance": 76,
        "energy": 22,
        "cd": 55,
        "drops": ["res_parts", "res_iron"],
    },
    "job_dealer": {
        "id": "job_dealer",
        "name": "Дилер",
        "tier": "main",
        "pay_rub": 16500,
        "success_chance": 65,
        "energy": 32,
        "cd": 90,
        "drops": ["res_gold", "res_core"],
    },
    "job_hacker": {
        "id": "job_hacker",
        "name": "Хакер",
        "tier": "main",
        "pay_rub": 22000,
        "success_chance": 60,
        "energy": 35,
        "cd": 110,
        "drops": ["res_core", "res_gold"],
    },
}

# Лимитированные бизнесы: строгий лимит на сервер + максимум 1 шт. на игрока.
# Прибыль идёт в казну (% от действий/заработка других игроков), у игрока ничего не списывается.
BUSINESSES: Dict[str, Dict[str, Any]] = {
    "biz_work_builder": {
        "id": "biz_work_builder",
        "name": "Строительная корпорация",
        "price_rub": 220000,
        "limited": True,
        "limit": 5,
        "max_per_user": 1,
        "source_type": "job",
        "linked_job": "job_builder",
        "cut_pct": 10.0,
    },
    "biz_work_trucker": {
        "id": "biz_work_trucker",
        "name": "Транспортно-логистический холдинг",
        "price_rub": 280000,
        "limited": True,
        "limit": 5,
        "max_per_user": 1,
        "source_type": "job",
        "linked_job": "job_trucker",
        "cut_pct": 9.0,
    },
    "biz_work_collector": {
        "id": "biz_work_collector",
        "name": "Служба бронеперевозок",
        "price_rub": 360000,
        "limited": True,
        "limit": 4,
        "max_per_user": 1,
        "source_type": "job",
        "linked_job": "job_collector",
        "cut_pct": 8.0,
    },
    "biz_work_mechanic": {
        "id": "biz_work_mechanic",
        "name": "Сеть техцентров и СТО",
        "price_rub": 300000,
        "limited": True,
        "limit": 5,
        "max_per_user": 1,
        "source_type": "job",
        "linked_job": "job_mechanic",
        "cut_pct": 9.5,
    },
    "biz_work_dealer": {
        "id": "biz_work_dealer",
        "name": "Торговый синдикат",
        "price_rub": 450000,
        "limited": True,
        "limit": 3,
        "max_per_user": 1,
        "source_type": "job",
        "linked_job": "job_dealer",
        "cut_pct": 7.5,
    },
    "biz_work_hacker": {
        "id": "biz_work_hacker",
        "name": "Кибер-синдикат",
        "price_rub": 600000,
        "limited": True,
        "limit": 3,
        "max_per_user": 1,
        "source_type": "job",
        "linked_job": "job_hacker",
        "cut_pct": 7.0,
    },
    "biz_casino": {
        "id": "biz_casino",
        "name": "Казино",
        "price_rub": 750000,
        "limited": True,
        "limit": 3,
        "max_per_user": 1,
        "source_type": "casino",
        "linked_job": None,
        "cut_pct": 6.0,
    },
    "biz_market": {
        "id": "biz_market",
        "name": "Маркет",
        "price_rub": 400000,
        "limited": True,
        "limit": 4,
        "max_per_user": 1,
        "source_type": "market",
        "linked_job": None,
        "cut_pct": 5.0,
    },
    "biz_bank": {
        "id": "biz_bank",
        "name": "Банк",
        "price_rub": 850000,
        "limited": True,
        "limit": 3,
        "max_per_user": 1,
        "source_type": "bank",
        "linked_job": None,
        "cut_pct": 4.0,
    },
    "biz_kiosk": {
        "id": "biz_kiosk",
        "name": "Ларёк у метро",
        "price_rub": 40000,
        "limited": False,
        "limit": None,
        "max_per_user": None,
        "source_type": None,
        "linked_job": None,
        "cut_pct": 0.0,
    },
    "biz_factory": {
        "id": "biz_factory",
        "name": "Частный завод",
        "price_rub": 500000,
        "limited": False,
        "limit": None,
        "max_per_user": None,
        "source_type": None,
        "linked_job": None,
        "cut_pct": 0.0,
    },
}

CARS: Dict[str, Dict[str, Any]] = {}

_low_names = [
    "Lada Granta", "ВАЗ-2114", "Daewoo Nexia", "Chevrolet Cobalt", "Renault Logan",
    "Hyundai Solaris", "Kia Rio", "Volkswagen Polo", "Skoda Rapid", "Nissan Almera",
    "Toyota Corolla E150", "Ford Focus II", "Mazda 3 BK", "Opel Astra H", "Mitsubishi Lancer IX",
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
    "Ford Mustang EcoBoost", "Dodge Charger SXT", "Jeep Grand Cherokee", "Nissan 350Z", "Audi S4 B8",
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
    "Ferrari F8 Tributo", "Porsche Panamera Turbo S", "Range Rover Autobiography", "Aston Martin Vantage", "McLaren 720S",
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


def get_job_craft_catalog() -> Dict[str, Dict[str, Any]]:
    catalog: Dict[str, Dict[str, Any]] = {}
    for job_id, job_title in CRAFTABLE_JOBS.items():
        names_map = JOB_CRAFT_NAMES.get(job_id, {})
        for rarity in RARITIES_ORDER:
            item_id = make_job_craft_id(job_id, rarity)
            eff = RARITY_EFFECTS[rarity]
            catalog[item_id] = {
                "id": item_id,
                "name": f"{names_map.get(rarity, rarity)} ({job_title})",
                "rarity": rarity,
                "job_id": job_id,
                "job_name": job_title,
                "work_mult": eff["work_mult"],
                "cd_mult": eff["cd_mult"],
                "sell_rub": eff["sell_rub"],
                "category": "job_craft",
            }
    return catalog


def get_all_items_catalog() -> Dict[str, Dict[str, Any]]:
    catalog: Dict[str, Dict[str, Any]] = {}
    for k, v in get_job_craft_catalog().items():
        catalog[k] = v
    for k, v in SHOP_CRAFT_ITEMS.items():
        catalog[k] = {**v, "category": "shop_craft"}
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
                    rookie_energy INTEGER NOT NULL DEFAULT 100,
                    rookie_max_energy INTEGER NOT NULL DEFAULT 100,
                    main_energy INTEGER NOT NULL DEFAULT 100,
                    main_max_energy INTEGER NOT NULL DEFAULT 100,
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

                CREATE TABLE IF NOT EXISTS biz_treasury (
                    biz_id TEXT PRIMARY KEY,
                    treasury_rub REAL NOT NULL DEFAULT 0.0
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
                    status TEXT NOT NULL DEFAULT 'open',
                    started_at REAL,
                    ends_at REAL
                );

                CREATE TABLE IF NOT EXISTS auctions (
                    auction_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    seller_id INTEGER NOT NULL,
                    biz_id TEXT NOT NULL,
                    biz_name TEXT NOT NULL,
                    currency TEXT NOT NULL,
                    start_price REAL NOT NULL,
                    current_bid REAL NOT NULL,
                    highest_bidder_id INTEGER,
                    ends_at REAL NOT NULL,
                    status TEXT NOT NULL DEFAULT 'active'
                );
            """)
            for bid in BUSINESSES.keys():
                await db.execute(
                    "INSERT OR IGNORE INTO biz_treasury (biz_id, treasury_rub) VALUES (?, 0.0)",
                    (bid,),
                )
            # Нормализация лимитированных бизнесов: не более max_per_user (1) на игрока
            db.row_factory = aiosqlite.Row
            cur = await db.execute("SELECT user_id, businesses_json FROM users")
            for row in await cur.fetchall():
                bmap = json.loads(row["businesses_json"] or "{}")
                changed = False
                for bid, bcfg in BUSINESSES.items():
                    if bcfg.get("limited") and int(bmap.get(bid, 0)) > int(bcfg.get("max_per_user") or 1):
                        bmap[bid] = int(bcfg.get("max_per_user") or 1)
                        changed = True
                if changed:
                    await db.execute(
                        "UPDATE users SET businesses_json = ? WHERE user_id = ?",
                        (json.dumps(bmap, ensure_ascii=False), row["user_id"]),
                    )
            await db.commit()

    async def buy_business_safe(self, user_id: int, biz_id: str) -> Tuple[bool, str]:
        """Атомарная покупка бизнеса с проверкой лимита на игрока и лимита на сервер."""
        b = BUSINESSES.get(biz_id)
        if not b:
            return False, "Бизнес не найден."

        async with self._lock:
            async with aiosqlite.connect(self.db_path) as db:
                db.row_factory = aiosqlite.Row
                cur = await db.execute("SELECT rub, businesses_json FROM users WHERE user_id = ?", (user_id,))
                row = await cur.fetchone()
                if not row:
                    return False, "Игрок не найден."

                rub_bal = float(row["rub"])
                price = float(b["price_rub"])
                if rub_bal < price:
                    return False, "❌ Недостаточно рублей для покупки бизнеса."

                biz_map = json.loads(row["businesses_json"] or "{}")
                cur_owned = int(biz_map.get(biz_id, 0))

                if b.get("limited"):
                    max_per_user = int(b.get("max_per_user") or 1)
                    if cur_owned >= max_per_user:
                        return False, f"❌ Лимит: нельзя иметь больше <b>{max_per_user}</b> шт. бизнеса «{b['name']}» в одни руки!"

                    total_taken = 0
                    cur_all = await db.execute("SELECT businesses_json FROM users")
                    for r_all in await cur_all.fetchall():
                        m_all = json.loads(r_all["businesses_json"] or "{}")
                        total_taken += int(m_all.get(biz_id, 0))

                    server_limit = int(b.get("limit") or 1)
                    if total_taken >= server_limit:
                        return False, f"❌ Все лимитированные места бизнеса «{b['name']}» ({server_limit}) уже заняты!"

                biz_map[biz_id] = cur_owned + 1
                await db.execute(
                    "UPDATE users SET rub = ?, businesses_json = ? WHERE user_id = ?",
                    (round(rub_bal - price, 2), json.dumps(biz_map, ensure_ascii=False), user_id),
                )
                await db.commit()

        return True, f"🏢 Вы купили бизнес «<b>{b['name']}</b>»!"

    async def distribute_limited_biz_profit(
        self,
        source_type: str,
        amount_rub: float,
        job_id: Optional[str] = None,
    ) -> None:
        if amount_rub <= 0:
            return

        matching_biz_ids: List[str] = []
        for bid, b in BUSINESSES.items():
            if not b.get("limited"):
                continue
            if b.get("source_type") != source_type:
                continue
            if source_type == "job" and b.get("linked_job") != job_id:
                continue
            matching_biz_ids.append(bid)

        if not matching_biz_ids:
            return

        async with self._lock:
            async with aiosqlite.connect(self.db_path) as db:
                db.row_factory = aiosqlite.Row
                cur = await db.execute("SELECT businesses_json FROM users")
                rows = await cur.fetchall()

                owners_count: Dict[str, int] = {bid: 0 for bid in matching_biz_ids}
                for r in rows:
                    bmap = json.loads(r["businesses_json"] or "{}")
                    for bid in matching_biz_ids:
                        owners_count[bid] += int(bmap.get(bid, 0))

                for bid in matching_biz_ids:
                    cnt = owners_count[bid]
                    if cnt <= 0:
                        continue
                    cut_pct = float(BUSINESSES[bid].get("cut_pct", 0.0))
                    total_cut = round(amount_rub * (cut_pct / 100.0), 2)
                    if total_cut > 0:
                        await db.execute(
                            "UPDATE biz_treasury SET treasury_rub = treasury_rub + ? WHERE biz_id = ?",
                            (total_cut, bid),
                        )
                await db.commit()

    async def get_biz_treasury(self, biz_id: str) -> float:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cur = await db.execute("SELECT treasury_rub FROM biz_treasury WHERE biz_id = ?", (biz_id,))
            row = await cur.fetchone()
            return float(row["treasury_rub"]) if row else 0.0

    async def claim_biz_treasury(self, user_id: int, biz_id: str) -> Tuple[bool, str]:
        user = await self.get_user(user_id)
        if not user:
            return False, "Игрок не найден."
        owned_qty = int(user["businesses"].get(biz_id, 0))
        if owned_qty <= 0:
            return False, "У вас нет этого бизнеса."

        async with self._lock:
            async with aiosqlite.connect(self.db_path) as db:
                db.row_factory = aiosqlite.Row
                cur = await db.execute("SELECT treasury_rub FROM biz_treasury WHERE biz_id = ?", (biz_id,))
                row = await cur.fetchone()
                avail = float(row["treasury_rub"]) if row else 0.0
                if avail <= 0:
                    return False, "В казне этого бизнеса пока пусто."

                total_owners = 0
                cur_all = await db.execute("SELECT businesses_json FROM users")
                for r in await cur_all.fetchall():
                    m = json.loads(r["businesses_json"] or "{}")
                    total_owners += int(m.get(biz_id, 0))

                share = round(avail * (owned_qty / max(1, total_owners)), 2)
                if share <= 0:
                    return False, "Недостаточно средств в казне для вывода."

                await db.execute(
                    "UPDATE biz_treasury SET treasury_rub = MAX(0.0, treasury_rub - ?) WHERE biz_id = ?",
                    (share, biz_id),
                )
                await db.execute(
                    "UPDATE users SET rub = rub + ? WHERE user_id = ?",
                    (share, user_id),
                )
                await db.commit()
        return True, f"Выведено из казны: <b>+{share:,.2f} ₽</b>!"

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
        bonus_pct = 0.0
        for house_id, qty in user.get("houses", {}).items():
            house = HOUSES.get(house_id)
            if house:
                bonus_pct += float(house["work_bonus_pct"]) * int(qty)
        return 1.0 + (bonus_pct / 100.0)

    def _item_boosts_for_job(self, item_id: str, job_id: str) -> Tuple[float, float]:
        if item_id in SHOP_CRAFT_ITEMS:
            it = SHOP_CRAFT_ITEMS[item_id]
            return float(it["work_mult"]), float(it["cd_mult"])
        parsed = parse_job_craft_id(item_id)
        if parsed:
            craft_job_id, rarity = parsed
            if craft_job_id == job_id:
                eff = RARITY_EFFECTS[rarity]
                return float(eff["work_mult"]), float(eff["cd_mult"])
        return 1.0, 1.0

    def calculate_craft_item_boosts(self, user: Dict[str, Any], job_id: str) -> Tuple[float, float]:
        work_mult = 1.0
        cd_mult = 1.0
        inv = user.get("inventory", {})
        for item_id, qty in inv.items():
            if qty > 0:
                w, c = self._item_boosts_for_job(item_id, job_id)
                work_mult *= w
                cd_mult *= c
        return work_mult, cd_mult

    async def accrue_bank_interest(self, user_id: int) -> Tuple[int, float]:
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
        count = 0
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cur = await db.execute("SELECT businesses_json FROM users")
            rows = await cur.fetchall()
            for r in rows:
                biz_map = json.loads(r["businesses_json"] or "{}")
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
        if int(inv.get(item_id, 0)) < qty or qty <= 0 or price_rub <= 0:
            return False, "Проверьте количество, цену и наличие предмета в инвентаре."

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

                fee_rate = 0.02 if buyer["has_pass"] else 0.05
                base_price = float(lot["price_rub"])
                total_cost = round(base_price * (1.0 + fee_rate), 2)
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
                    (base_price, lot["seller_id"]),
                )
                await db.execute("DELETE FROM market_listings WHERE listing_id = ?", (listing_id,))
                await db.commit()

        await self.distribute_limited_biz_profit("market", base_price)
        return True, f"Куплено: {lot['item_name']} x{lot['qty']}!"

    async def create_rental(self, owner_id: int, item_id: str, price_per_hour_rub: float, duration_hours: int) -> Tuple[bool, str]:
        catalog = get_all_items_catalog()
        item = catalog.get(item_id)
        if not item or item.get("category") not in ("job_craft", "shop_craft"):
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
                    (owner_id, item_id, item["name"], price_per_hour_rub, duration_hours),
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

    async def get_user_active_rental_boosts(self, user_id: int, job_id: str) -> Tuple[float, float]:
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
                w, c = self._item_boosts_for_job(r["item_id"], job_id)
                work_mult *= w
                cd_mult *= c
        return work_mult, cd_mult

    async def create_limited_business_auction(
        self, seller_id: int, biz_id: str, currency: str, start_price: float, duration_hours: int = 24
    ) -> Tuple[bool, str]:
        biz = BUSINESSES.get(biz_id)
        if not biz or not biz.get("limited"):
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
                if bid_amount <= 0:
                    return False, "Ставка должна быть больше 0."

                cur_u = await db.execute("SELECT * FROM users WHERE user_id = ?", (bidder_id,))
                u_row = await cur_u.fetchone()
                bidder = self._row_to_user(u_row)

                curr = auc["currency"]
                bal_field = "rub" if curr == "RUB" else "usd"
                curr_label = "₽" if curr == "RUB" else "$"

                user_rub = float(bidder["rub"])
                user_usd = float(bidder["usd"])
                if float(bidder[bal_field]) >= bid_amount:
                    effective_bid = bid_amount
                    pay_currency = curr
                else:
                    if curr == "RUB":
                        alt_usd_needed = bid_amount / RUB_PER_USD
                        if user_usd >= alt_usd_needed:
                            effective_bid = bid_amount
                            pay_currency = "USD_CONVERTED"
                        else:
                            return False, f"Недостаточно средств (нужно {bid_amount:,.2f} ₽ или {alt_usd_needed:,.2f} $)."
                    else:
                        alt_rub_needed = bid_amount * RUB_PER_USD
                        if user_rub >= alt_rub_needed:
                            effective_bid = bid_amount
                            pay_currency = "RUB_CONVERTED"
                        else:
                            return False, f"Недостаточно средств (нужно {bid_amount:,.2f} $ или {alt_rub_needed:,.2f} ₽)."

                if effective_bid <= float(auc["current_bid"]):
                    return False, f"Ставка должна быть выше текущей ({float(auc['current_bid']):,.2f} {curr_label})."

                prev_bidder_id = auc["highest_bidder_id"]
                prev_bid = float(auc["current_bid"])
                if prev_bidder_id and prev_bidder_id != bidder_id:
                    await db.execute(
                        f"UPDATE users SET {bal_field} = {bal_field} + ? WHERE user_id = ?",
                        (prev_bid, prev_bidder_id),
                    )

                if pay_currency == curr:
                    await db.execute(
                        f"UPDATE users SET {bal_field} = {bal_field} - ? WHERE user_id = ?",
                        (effective_bid, bidder_id),
                    )
                elif pay_currency == "USD_CONVERTED":
                    usd_spent = round(effective_bid / RUB_PER_USD, 2)
                    await db.execute(
                        "UPDATE users SET usd = usd - ? WHERE user_id = ?",
                        (usd_spent, bidder_id),
                    )
                elif pay_currency == "RUB_CONVERTED":
                    rub_spent = round(effective_bid * RUB_PER_USD, 2)
                    await db.execute(
                        "UPDATE users SET rub = rub - ? WHERE user_id = ?",
                        (rub_spent, bidder_id),
                    )

                await db.execute(
                    """
                    UPDATE auctions
                    SET current_bid = ?, highest_bidder_id = ?
                    WHERE auction_id = ?
                    """,
                    (effective_bid, bidder_id, auction_id),
                )
                await db.commit()
        return True, f"Ставка {effective_bid:,.2f} {curr_label} принята!"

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
