import asyncio
import json
import os
import random
import time
from typing import Dict, List, Optional, Tuple

import asyncpg

DATABASE_URL = (os.getenv("DATABASE_URL") or "").strip()

RUB_PER_USD = 100.0
STARS_PER_USD = 50.0
USD_PER_STAR = 0.02

MAX_LEVEL = 20
MONTH_PASS_PRICE_USD = 1000.0
MONTH_PASS_DURATION_SEC = 30 * 24 * 3600

AUCTION_WAIT_SEC = 24 * 3600
AUCTION_BIDDING_SEC = 30 * 60
AUCTION_OUTBID_WINDOW_SEC = 2 * 60

CRAFT_NOTHING_CHANCE_PCT = 15.0
CRAFT_PASS_NOTHING_CHANCE_PCT = 5.0
MYTHIC_DROP_CHANCE_PCT = 0.01

RARITIES_ORDER: List[str] = [
    "Обычный",
    "Редкий",
    "Эпический",
    "Легендарный",
    "Мифический",
]

RARITY_NON_MYTHIC_BASE_WEIGHTS: Dict[str, float] = {
    "Обычный": 55.0,
    "Редкий": 28.0,
    "Эпический": 12.0,
    "Легендарный": 5.0,
}

RARITY_NON_MYTHIC_PASS_WEIGHTS: Dict[str, float] = {
    "Обычный": 40.0,
    "Редкий": 33.0,
    "Эпический": 18.0,
    "Легендарный": 9.0,
}

RARITY_EFFECTS: Dict[str, dict] = {
    "Обычный": {"work_mult": 1.06, "rating": 5},
    "Редкий": {"work_mult": 1.14, "rating": 15},
    "Эпический": {"work_mult": 1.25, "rating": 35},
    "Легендарный": {"work_mult": 1.40, "rating": 75},
    "Мифический": {"work_mult": 1.65, "rating": 150},
}

# Плавная кривая XP до 20 уровня (~1 месяц активной игры)
LEVEL_XP_THRESHOLDS: Dict[int, int] = {
    1: 0,
    2: 100,
    3: 260,
    4: 500,
    5: 850,
    6: 1300,
    7: 1900,
    8: 2650,
    9: 3600,
    10: 4800,
    11: 6300,
    12: 8100,
    13: 10300,
    14: 13000,
    15: 16200,
    16: 20000,
    17: 24500,
    18: 29800,
    19: 36000,
    20: 43500,
}

LEVEL_BONUSES: Dict[int, dict] = {
    1: {"desc": "Старт игры, доступ к Шахте и базовым механикам."},
    2: {"desc": "Открывается Завод; +1.5% оплаты за каждый уровень и рост лимита энергии."},
    4: {"desc": "Открывается Ферма; +5 к лимиту выносливости каждые 2 уровня."},
    8: {"desc": "Открывается основная работа «Строитель»."},
    10: {"desc": "Открывается «Дальнобойщик» + дополнительный бонус выносливости."},
    14: {"desc": "Открывается работа «Инкассатор»."},
    16: {"desc": "Открывается работа «Автомеханик»."},
    18: {"desc": "Открывается работа «Дилер»."},
    20: {"desc": "Максимальный 20-й уровень: открыт «Хакер» и максимальный бонус уровня (+28.5% ЗП, +50 к лимиту энергии)."},
}

RESOURCES: Dict[str, dict] = {
    "res_iron": {"id": "res_iron", "name": "Железная руда", "sell_rub": 250.0},
    "res_copper": {"id": "res_copper", "name": "Медный слиток", "sell_rub": 400.0},
    "res_grain": {"id": "res_grain", "name": "Золотое зерно", "sell_rub": 350.0},
}

JOB_CRAFT_COST: Dict[str, int] = {
    "res_iron": 2,
    "res_copper": 1,
    "res_grain": 1,
}

CRAFTABLE_JOBS: Dict[str, str] = {
    "job_mine": "Шахта",
    "job_factory": "Завод",
    "job_farm": "Ферма",
    "job_builder": "Строитель",
    "job_trucker": "Дальнобойщик",
    "job_collector": "Инкассатор",
    "job_mechanic": "Автомеханик",
    "job_dealer": "Дилер",
    "job_hacker": "Хакер",
}

JOB_EMOJI: Dict[str, str] = {
    "job_mine": "⛏️",
    "job_factory": "🏭",
    "job_farm": "🌾",
    "job_builder": "🧱",
    "job_trucker": "🚚",
    "job_collector": "🛡️",
    "job_mechanic": "🔧",
    "job_dealer": "💼",
    "job_hacker": "💻",
}

JOB_CRAFT_NAMES: Dict[str, Dict[str, str]] = {
    "job_mine": {
        "Обычный": "Железная кирка шахтёра",
        "Редкий": "Усиленный отбойный молоток",
        "Эпический": "Вибро-бур глубокого залегания",
        "Легендарный": "Плазменный резак породы",
        "Мифический": "Сердце недр «Титан»",
    },
    "job_factory": {
        "Обычный": "Слесарный набор цеха",
        "Редкий": "Точный фрезерный модуль",
        "Эпический": "Автоматический конвейер-манипулятор",
        "Легендарный": "Лазерный станок «Аврора»",
        "Мифический": "Сверхпроводящий заводской узел",
    },
    "job_farm": {
        "Обычный": "Кованая тяпка и лейка",
        "Редкий": "Мотокультиватор «Урожай»",
        "Эпический": "Авто-полив и удобрение «Био+»",
        "Легендарный": "Комбайн «Золотой колос»",
        "Мифический": "Эликсир плодородия «Эдем»",
    },
    "job_builder": {
        "Обычный": "Уровень и мастерок",
        "Редкий": "Лазерный нивелир прораба",
        "Эпический": "Бетононасос «Монолит»",
        "Легендарный": "Экзоскелет каменщика",
        "Мифический": "Нано-каркас «Небоскрёб»",
    },
    "job_trucker": {
        "Обычный": "Навигатор и ремкомплект",
        "Редкий": "Турбо-интеркулер тягача",
        "Эпический": "Пневмоподвеска «Магистраль»",
        "Легендарный": "Автопилот «Горизонт»",
        "Мифический": "Гибридный реактор «Автобан»",
    },
    "job_collector": {
        "Обычный": "Бронированный кейс",
        "Редкий": "Электрошокер инкассатора",
        "Эпический": "Кевларовый щит сопровождения",
        "Легендарный": "GPS-сейф «Форт»",
        "Мифический": "Квантовый замок «Эгида»",
    },
    "job_mechanic": {
        "Обычный": "Набор ключей механика",
        "Редкий": "Диагностический сканер PRO",
        "Эпический": "Гидравлический подъёмник",
        "Легендарный": "Стенд тюнинга «Форсаж»",
        "Мифический": "Молекулярный рем-модуль",
    },
    "job_dealer": {
        "Обычный": "Портфель переговорщика",
        "Редкий": "Планшет аналитики сделок",
        "Эпический": "VIP-пропуск на закрытые торги",
        "Легендарный": "Агентская сеть «Синдикат»",
        "Мифический": "Инсайдерский терминал «Оракул»",
    },
    "job_hacker": {
        "Обычный": "USB-сниффер новичка",
        "Редкий": "Кастомный роутер-прокси",
        "Эпический": "Кластер брутфорса «Нексус»",
        "Легендарный": "Zero-day фреймворк «Призрак»",
        "Мифический": "Квантовый дешифратор «Zero»",
    },
}


def make_job_craft_id(job_id: str, rarity: str) -> str:
    idx = RARITIES_ORDER.index(rarity) + 1
    return f"jcraft_{job_id}_r{idx}"


MYTHIC_SHOP_PRICE_USD = 150.0


def _build_shop_craft_items() -> Dict[str, dict]:
    items: Dict[str, dict] = {}
    for jid, jtitle in CRAFTABLE_JOBS.items():
        mid = make_job_craft_id(jid, "Мифический")
        mname = JOB_CRAFT_NAMES[jid]["Мифический"]
        items[mid] = {
            "id": mid,
            "job_id": jid,
            "job_title": jtitle,
            "name": mname,
            "emoji": JOB_EMOJI.get(jid, "✨"),
            "shop_usd": MYTHIC_SHOP_PRICE_USD,
        }
    return items


SHOP_CRAFT_ITEMS: Dict[str, dict] = _build_shop_craft_items()

FOOD_ITEMS: Dict[str, dict] = {
    "food_shawarma": {
        "id": "food_shawarma",
        "name": "Шаурма «Бомба»",
        "emoji": "🌯",
        "energy": 25,
        "full_restore": False,
        "price_usd": 2.0,
    },
    "food_steak": {
        "id": "food_steak",
        "name": "Стейк Прайм",
        "emoji": "🥩",
        "energy": 45,
        "full_restore": False,
        "price_usd": 5.0,
    },
    "food_elixir": {
        "id": "food_elixir",
        "name": "Эликсир бодрости",
        "emoji": "🧪",
        "energy": 9999,
        "full_restore": True,
        "price_usd": 15.0,
    },
}

JOBS: Dict[str, dict] = {
    "job_mine": {
        "id": "job_mine",
        "tier": "rookie",
        "name": "Шахта",
        "emoji": "⛏️",
        "action_label": "Добыть руду",
        "req_level": 1,
        "pay_min": 500,
        "pay_max": 1000,
        "duration_sec": 4,
        "xp_gain": 30,
        "energy": 5,
        "success_chance": 100,
        "drop_res": "res_iron",
        "drop_chance": 10.0,
    },
    "job_factory": {
        "id": "job_factory",
        "tier": "rookie",
        "name": "Завод",
        "emoji": "🏭",
        "action_label": "Собрать деталь",
        "req_level": 2,
        "pay_min": 800,
        "pay_max": 1300,
        "duration_sec": 5,
        "xp_gain": 45,
        "energy": 7,
        "success_chance": 100,
        "drop_res": "res_copper",
        "drop_chance": 10.0,
    },
    "job_farm": {
        "id": "job_farm",
        "tier": "rookie",
        "name": "Ферма",
        "emoji": "🌾",
        "action_label": "Собрать урожай",
        "req_level": 4,
        "pay_min": 1200,
        "pay_max": 2000,
        "duration_sec": 6,
        "xp_gain": 65,
        "energy": 10,
        "success_chance": 100,
        "drop_res": "res_grain",
        "drop_chance": 10.0,
    },
    "job_builder": {
        "id": "job_builder",
        "tier": "main",
        "name": "Строитель",
        "emoji": "🧱",
        "action_label": "Возвести объект",
        "req_level": 8,
        "pay_min": 2500,
        "pay_max": 4200,
        "duration_sec": 10,
        "xp_gain": 110,
        "energy": 10,
        "success_chance": 88,
    },
    "job_trucker": {
        "id": "job_trucker",
        "tier": "main",
        "name": "Дальнобойщик",
        "emoji": "🚚",
        "action_label": "Доставить груз",
        "req_level": 10,
        "pay_min": 4500,
        "pay_max": 7500,
        "duration_sec": 14,
        "xp_gain": 150,
        "energy": 13,
        "success_chance": 85,
    },
    "job_collector": {
        "id": "job_collector",
        "tier": "main",
        "name": "Инкассатор",
        "emoji": "🛡️",
        "action_label": "Провести рейс",
        "req_level": 14,
        "pay_min": 8000,
        "pay_max": 13000,
        "duration_sec": 18,
        "xp_gain": 210,
        "energy": 16,
        "success_chance": 82,
    },
    "job_mechanic": {
        "id": "job_mechanic",
        "tier": "main",
        "name": "Автомеханик",
        "emoji": "🔧",
        "action_label": "Починить авто",
        "req_level": 16,
        "pay_min": 13000,
        "pay_max": 21000,
        "duration_sec": 22,
        "xp_gain": 270,
        "energy": 18,
        "success_chance": 80,
    },
    "job_dealer": {
        "id": "job_dealer",
        "tier": "main",
        "name": "Дилер",
        "emoji": "💼",
        "action_label": "Закрыть сделку",
        "req_level": 18,
        "pay_min": 21000,
        "pay_max": 34000,
        "duration_sec": 26,
        "xp_gain": 340,
        "energy": 20,
        "success_chance": 77,
    },
    "job_hacker": {
        "id": "job_hacker",
        "tier": "main",
        "name": "Хакер",
        "emoji": "💻",
        "action_label": "Взломать узел",
        "req_level": 20,
        "pay_min": 35000,
        "pay_max": 55000,
        "duration_sec": 30,
        "xp_gain": 450,
        "energy": 24,
        "success_chance": 74,
    },
}

CARS: Dict[str, dict] = {
    "car_low_01": {"id": "car_low_01", "class": "low", "name": "Lada Granta", "price_rub": 65_000, "rating": 10},
    "car_low_02": {"id": "car_low_02", "class": "low", "name": "Kia Rio", "price_rub": 120_000, "rating": 20},
    "car_low_03": {"id": "car_low_03", "class": "low", "name": "Hyundai Solaris", "price_rub": 145_000, "rating": 25},
    "car_mid_01": {"id": "car_mid_01", "class": "mid", "name": "BMW M5 E39", "price_rub": 480_000, "rating": 65},
    "car_mid_02": {"id": "car_mid_02", "class": "mid", "name": "Audi A6", "price_rub": 560_000, "rating": 75},
    "car_mid_03": {"id": "car_mid_03", "class": "mid", "name": "Mercedes C-Class", "price_rub": 690_000, "rating": 90},
    "car_prem_01": {"id": "car_prem_01", "class": "prem", "name": "Porsche 911", "price_rub": 1_850_000, "rating": 210},
    "car_prem_02": {"id": "car_prem_02", "class": "prem", "name": "Lamborghini Urus", "price_rub": 2_900_000, "rating": 320},
    "car_prem_03": {"id": "car_prem_03", "class": "prem", "name": "Rolls-Royce Spectre", "price_rub": 4_500_000, "rating": 500},
}

HOUSES: Dict[str, dict] = {
    "house_c1": {"id": "house_c1", "class": "low", "class_name": "Квартира в спальном районе", "price_rub": 150_000, "max_buy": 5, "work_bonus_pct": 2, "rating": 20},
    "house_c2": {"id": "house_c2", "class": "low", "class_name": "Таунхаус у леса", "price_rub": 320_000, "max_buy": 4, "work_bonus_pct": 4, "rating": 45},
    "house_c3": {"id": "house_c3", "class": "mid", "class_name": "Коттедж бизнес-класса", "price_rub": 750_000, "max_buy": 3, "work_bonus_pct": 7, "rating": 100},
    "house_c4": {"id": "house_c4", "class": "mid", "class_name": "Вилла у реки", "price_rub": 1_350_000, "max_buy": 2, "work_bonus_pct": 10, "rating": 180},
    "house_c5": {"id": "house_c5", "class": "prem", "class_name": "Резиденция «Олимп»", "price_rub": 3_200_000, "max_buy": 1, "work_bonus_pct": 15, "rating": 400},
}

BUSINESSES: Dict[str, dict] = {
    "biz_kiosk": {"id": "biz_kiosk", "name": "Ларек у дома", "emoji": "🏪", "price_rub": 120_000, "limited": False, "rating": 25},
    "biz_cafe": {"id": "biz_cafe", "name": "Кофейня", "emoji": "☕", "price_rub": 350_000, "limited": False, "rating": 60},
    "biz_sto": {"id": "biz_sto", "name": "Автосервис", "emoji": "🛠️", "price_rub": 850_000, "limited": False, "rating": 130},

    "biz_lim_builder": {
        "id": "biz_lim_builder",
        "name": "Стройтрест «Монолит»",
        "emoji": "🧱",
        "price_rub": 500_000,
        "min_auction_rub": 500_000,
        "limited": True,
        "limit": 1,
        "max_per_user": 1,
        "rating": 260,
        "job_id": "job_builder",
        "income_pct": 20.0,
        "income_desc": "получает 20% от зарплаты смен работы «Строитель»",
    },
    "biz_lim_trucker": {
        "id": "biz_lim_trucker",
        "name": "Транспортная база «Магистраль»",
        "emoji": "🚚",
        "price_rub": 750_000,
        "min_auction_rub": 750_000,
        "limited": True,
        "limit": 1,
        "max_per_user": 1,
        "rating": 300,
        "job_id": "job_trucker",
        "income_pct": 15.0,
        "income_desc": "получает 15% от зарплаты смен работы «Дальнобойщик»",
    },
    "biz_lim_collector": {
        "id": "biz_lim_collector",
        "name": "Бронецентр «Форт»",
        "emoji": "🛡️",
        "price_rub": 900_000,
        "min_auction_rub": 900_000,
        "limited": True,
        "limit": 1,
        "max_per_user": 1,
        "rating": 340,
        "job_id": "job_collector",
        "income_pct": 15.0,
        "income_desc": "получает 15% от зарплаты смен работы «Инкассатор»",
    },
    "biz_lim_mechanic": {
        "id": "biz_lim_mechanic",
        "name": "Техцентр «Форсаж»",
        "emoji": "🔧",
        "price_rub": 1_100_000,
        "min_auction_rub": 1_100_000,
        "limited": True,
        "limit": 1,
        "max_per_user": 1,
        "rating": 380,
        "job_id": "job_mechanic",
        "income_pct": 12.0,
        "income_desc": "получает 12% от зарплаты смен работы «Автомеханик»",
    },
    "biz_lim_dealer": {
        "id": "biz_lim_dealer",
        "name": "Торговый дом «Синдикат»",
        "emoji": "💼",
        "price_rub": 1_400_000,
        "min_auction_rub": 1_400_000,
        "limited": True,
        "limit": 1,
        "max_per_user": 1,
        "rating": 420,
        "job_id": "job_dealer",
        "income_pct": 8.0,
        "income_desc": "получает 8% от зарплаты смен работы «Дилер»",
    },
    "biz_lim_hacker": {
        "id": "biz_lim_hacker",
        "name": "Дата-центр «Призрак»",
        "emoji": "💻",
        "price_rub": 1_800_000,
        "min_auction_rub": 1_800_000,
        "limited": True,
        "limit": 1,
        "max_per_user": 1,
        "rating": 460,
        "job_id": "job_hacker",
        "income_pct": 5.0,
        "income_desc": "получает 5% от зарплаты смен работы «Хакер»",
    },
    "biz_bank": {
        "id": "biz_bank",
        "name": "Центральный Банк",
        "emoji": "🏦",
        "price_rub": 800_000,
        "min_auction_rub": 800_000,
        "limited": True,
        "limit": 1,
        "max_per_user": 1,
        "rating": 500,
        "income_desc": "комиссия с вкладов/снятий и 10% в день от всех вкладов",
    },
    "biz_casino": {
        "id": "biz_casino",
        "name": "Гранд Казино",
        "emoji": "🎰",
        "price_rub": 1_500_000,
        "min_auction_rub": 1_500_000,
        "limited": True,
        "limit": 1,
        "max_per_user": 1,
        "rating": 550,
        "income_desc": "БД: 5% при победе, 0% ничья, 100% проигрыш; Кости: 10% от ставок",
    },
    "biz_market": {
        "id": "biz_market",
        "name": "Городской Маркет",
        "emoji": "🛍",
        "price_rub": 1_000_000,
        "min_auction_rub": 1_000_000,
        "limited": True,
        "limit": 1,
        "max_per_user": 1,
        "rating": 480,
        "income_desc": "получает комиссию от продажи лотов на маркете",
    },
}

LIMITED_BIZ_IDS: List[str] = [bid for bid, b in BUSINESSES.items() if b.get("limited")]
STOREFRONT_BIZ_IDS: List[str] = ["biz_kiosk", "biz_cafe", "biz_sto"]


def calc_level_max_energy(level: int, has_pass: bool = False) -> int:
    # База 100 + 5 за каждые 2 уровня (до +50 на 20 ур.) + 30 при Месячном пропуске
    lvl_bonus = (max(1, min(MAX_LEVEL, int(level))) // 2) * 5
    pass_bonus = 30 if has_pass else 0
    return 100 + lvl_bonus + pass_bonus


def calc_level_work_bonus(level: int) -> float:
    # +1.5% к оплате за каждый уровень выше 1-го (на 20 ур. = +28.5%)
    return max(0, min(MAX_LEVEL, int(level)) - 1) * 0.015


def get_all_items_catalog() -> Dict[str, dict]:
    cat: Dict[str, dict] = {}
    for rid, r in RESOURCES.items():
        cat[rid] = {"id": rid, "name": r["name"], "type": "resource"}
    for jid, names in JOB_CRAFT_NAMES.items():
        for rarity, iname in names.items():
            iid = make_job_craft_id(jid, rarity)
            cat[iid] = {"id": iid, "name": iname, "type": "craft"}
    return cat


def _parse_json_dict(val: object) -> dict:
    if isinstance(val, dict):
        return dict(val)
    if isinstance(val, str) and val.strip():
        try:
            parsed = json.loads(val)
            if isinstance(parsed, dict):
                return parsed
        except Exception:
            pass
    return {}


def _parse_json_list(val: object) -> list:
    if isinstance(val, list):
        return list(val)
    if isinstance(val, str) and val.strip():
        try:
            parsed = json.loads(val)
            if isinstance(parsed, list):
                return parsed
        except Exception:
            pass
    return []


class Database:
    def __init__(self, dsn: str = DATABASE_URL) -> None:
        self.dsn = dsn
        self._pool: Optional[asyncpg.Pool] = None
        self._user_locks: Dict[int, asyncio.Lock] = {}

    def _get_user_lock(self, user_id: int) -> asyncio.Lock:
        lock = self._user_locks.get(user_id)
        if lock is None:
            lock = asyncio.Lock()
            self._user_locks[user_id] = lock
        return lock

    async def get_pool(self) -> asyncpg.Pool:
        if not self.dsn:
            raise RuntimeError("Не задана переменная окружения DATABASE_URL!")
        if self._pool is None:
            self._pool = await asyncpg.create_pool(dsn=self.dsn, min_size=1, max_size=10)
        return self._pool

    async def init(self) -> None:
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                await conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS users (
                        user_id BIGINT PRIMARY KEY,
                        username TEXT DEFAULT '',
                        full_name TEXT DEFAULT 'Игрок',
                        level INTEGER DEFAULT 1,
                        xp INTEGER DEFAULT 0,
                        rub DOUBLE PRECISION DEFAULT 15000.0,
                        usd DOUBLE PRECISION DEFAULT 10.0,
                        stars INTEGER DEFAULT 20,
                        bank_rub DOUBLE PRECISION DEFAULT 0.0,
                        last_bank_ts DOUBLE PRECISION DEFAULT 0.0,
                        last_deposit_ts DOUBLE PRECISION DEFAULT 0.0,
                        rookie_energy INTEGER DEFAULT 100,
                        rookie_max_energy INTEGER DEFAULT 100,
                        main_energy INTEGER DEFAULT 100,
                        main_max_energy INTEGER DEFAULT 100,
                        spent_energy INTEGER DEFAULT 0,
                        online_seconds BIGINT DEFAULT 0,
                        last_seen_ts DOUBLE PRECISION DEFAULT 0.0,
                        pass_until DOUBLE PRECISION DEFAULT 0.0,
                        active_job_id TEXT DEFAULT '',
                        active_job_ends_at DOUBLE PRECISION DEFAULT 0.0,
                        inventory_json TEXT DEFAULT '{}',
                        cars_json TEXT DEFAULT '[]',
                        houses_json TEXT DEFAULT '{}',
                        businesses_json TEXT DEFAULT '{}',
                        biz_levels_json TEXT DEFAULT '{}',
                        rookie_energy_ts DOUBLE PRECISION DEFAULT 0.0,
                        main_energy_ts DOUBLE PRECISION DEFAULT 0.0
                    )
                    """
                )
                await conn.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS biz_levels_json TEXT DEFAULT '{}'")
                await conn.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS rookie_energy_ts DOUBLE PRECISION DEFAULT 0.0")
                await conn.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS main_energy_ts DOUBLE PRECISION DEFAULT 0.0")

                await conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS biz_treasury (
                        biz_id TEXT PRIMARY KEY,
                        balance_rub DOUBLE PRECISION DEFAULT 0.0,
                        last_daily_ts DOUBLE PRECISION DEFAULT 0.0
                    )
                    """
                )
                await conn.execute("ALTER TABLE biz_treasury ADD COLUMN IF NOT EXISTS last_daily_ts DOUBLE PRECISION DEFAULT 0.0")

                now = time.time()
                for bid in LIMITED_BIZ_IDS:
                    await conn.execute(
                        """
                        INSERT INTO biz_treasury (biz_id, balance_rub, last_daily_ts)
                        VALUES ($1, 0.0, $2)
                        ON CONFLICT (biz_id) DO NOTHING
                        """,
                        bid,
                        now,
                    )

                await conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS stars_payments (
                        charge_id TEXT PRIMARY KEY,
                        user_id BIGINT NOT NULL,
                        usd_amount DOUBLE PRECISION NOT NULL,
                        stars_amount INTEGER NOT NULL,
                        created_at DOUBLE PRECISION NOT NULL
                    )
                    """
                )

                await conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS dice_rooms (
                        room_id SERIAL PRIMARY KEY,
                        creator_id BIGINT NOT NULL,
                        bet_rub DOUBLE PRECISION NOT NULL,
                        max_seats INTEGER NOT NULL,
                        players_json TEXT NOT NULL,
                        status TEXT DEFAULT 'open',
                        created_at DOUBLE PRECISION NOT NULL
                    )
                    """
                )

                await conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS market_listings (
                        listing_id SERIAL PRIMARY KEY,
                        seller_id BIGINT NOT NULL,
                        item_id TEXT NOT NULL,
                        item_name TEXT NOT NULL,
                        qty INTEGER NOT NULL,
                        price_rub DOUBLE PRECISION NOT NULL,
                        created_at DOUBLE PRECISION NOT NULL
                    )
                    """
                )

                await conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS rentals (
                        rental_id SERIAL PRIMARY KEY,
                        owner_id BIGINT NOT NULL,
                        borrower_id BIGINT DEFAULT 0,
                        item_id TEXT NOT NULL,
                        item_name TEXT NOT NULL,
                        price_per_hour_rub DOUBLE PRECISION NOT NULL,
                        duration_hours INTEGER NOT NULL,
                        status TEXT DEFAULT 'open',
                        ends_at DOUBLE PRECISION DEFAULT 0.0,
                        created_at DOUBLE PRECISION NOT NULL
                    )
                    """
                )

                await conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS auctions (
                        auction_id SERIAL PRIMARY KEY,
                        seller_id BIGINT NOT NULL,
                        item_id TEXT NOT NULL,
                        biz_name TEXT NOT NULL,
                        currency TEXT NOT NULL,
                        start_price DOUBLE PRECISION NOT NULL,
                        min_price DOUBLE PRECISION NOT NULL,
                        current_bid DOUBLE PRECISION DEFAULT 0.0,
                        highest_bidder_id BIGINT DEFAULT 0,
                        status TEXT DEFAULT 'waiting_24h',
                        created_at DOUBLE PRECISION NOT NULL,
                        bidding_starts_at DOUBLE PRECISION NOT NULL,
                        bidding_ends_at DOUBLE PRECISION NOT NULL,
                        last_bid_at DOUBLE PRECISION DEFAULT 0.0
                    )
                    """
                )

        await self.seed_initial_limited_auctions()

    async def is_stars_charge_processed(self, charge_id: str) -> bool:
        if not charge_id:
            return False
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            val = await conn.fetchval("SELECT 1 FROM stars_payments WHERE charge_id = $1", charge_id)
            return bool(val)

    async def record_stars_charge(
        self,
        charge_id: str,
        user_id: int,
        usd_amount: float,
        stars_amount: int,
    ) -> None:
        if not charge_id:
            return
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            await conn.execute(
                """
                INSERT INTO stars_payments (charge_id, user_id, usd_amount, stars_amount, created_at)
                VALUES ($1, $2, $3, $4, $5)
                ON CONFLICT (charge_id) DO NOTHING
                """,
                charge_id,
                int(user_id),
                float(usd_amount),
                int(stars_amount),
                time.time(),
            )

    async def seed_initial_limited_auctions(self) -> None:
        owned_or_sold: set[str] = set()
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            biz_rows = await conn.fetch("SELECT businesses_json FROM users")
            for r in biz_rows:
                for bid, cnt in _parse_json_dict(r["businesses_json"]).items():
                    if int(cnt) > 0 and bid in LIMITED_BIZ_IDS:
                        owned_or_sold.add(bid)

            rows = await conn.fetch(
                """
                SELECT DISTINCT item_id FROM auctions
                WHERE item_id = ANY($1::text[])
                AND status IN ('waiting_24h', 'bidding_30m', 'outbid_2m', 'finished')
                """,
                LIMITED_BIZ_IDS,
            )
            for row in rows:
                if row["item_id"]:
                    owned_or_sold.add(str(row["item_id"]))

            now = time.time()
            starts_at = now + AUCTION_WAIT_SEC
            ends_at = starts_at + AUCTION_BIDDING_SEC

            for bid in LIMITED_BIZ_IDS:
                if bid in owned_or_sold:
                    continue
                b = BUSINESSES[bid]
                min_p = float(b.get("min_auction_rub", b.get("price_rub", 500_000)))
                await conn.execute(
                    """
                    INSERT INTO auctions (
                        seller_id, item_id, biz_name, currency, start_price, min_price,
                        current_bid, highest_bidder_id, status, created_at, bidding_starts_at, bidding_ends_at, last_bid_at
                    ) VALUES (0, $1, $2, 'RUB', $3, $4, 0.0, 0, 'waiting_24h', $5, $6, $7, 0.0)
                    """,
                    bid,
                    f"{b['emoji']} {b['name']}",
                    min_p,
                    min_p,
                    now,
                    starts_at,
                    ends_at,
                )

    def _recalc_level_from_xp(self, xp: int) -> int:
        lvl = 1
        for l_num, thresh in sorted(LEVEL_XP_THRESHOLDS.items()):
            if xp >= thresh:
                lvl = l_num
        return min(MAX_LEVEL, lvl)

    def _row_to_user(self, row: asyncpg.Record) -> dict:
        now = time.time()
        last_seen = float(row["last_seen_ts"] or 0.0)
        added_online = 0
        if last_seen > 0 and 0 < (now - last_seen) <= 3600:
            added_online = int(now - last_seen)

        xp = max(0, int(row["xp"] or 0))
        lvl = self._recalc_level_from_xp(xp)
        pass_until = float(row["pass_until"] or 0.0)
        has_pass = pass_until > now

        expected_max = calc_level_max_energy(lvl, has_pass)
        r_max = max(int(row["rookie_max_energy"] or 100), expected_max)
        m_max = max(int(row["main_max_energy"] or 100), expected_max)

        return {
            "user_id": int(row["user_id"]),
            "username": str(row["username"] or ""),
            "full_name": str(row["full_name"] or "Игрок"),
            "level": lvl,
            "xp": xp,
            "rub": float(row["rub"] or 0.0),
            "usd": float(row["usd"] or 0.0),
            "stars": int(row["stars"] or 0),
            "bank_rub": float(row["bank_rub"] or 0.0),
            "last_bank_ts": float(row["last_bank_ts"] or 0.0),
            "last_deposit_ts": float(row["last_deposit_ts"] or 0.0),
            "rookie_energy": int(row["rookie_energy"] or 0),
            "rookie_max_energy": r_max,
            "main_energy": int(row["main_energy"] or 0),
            "main_max_energy": m_max,
            "rookie_energy_ts": float(row["rookie_energy_ts"] or now),
            "main_energy_ts": float(row["main_energy_ts"] or now),
            "spent_energy": int(row["spent_energy"] or 0),
            "online_seconds": int(row["online_seconds"] or 0) + added_online,
            "last_seen_ts": now,
            "pass_until": pass_until,
            "has_pass": has_pass,
            "active_job_id": str(row["active_job_id"] or ""),
            "active_job_ends_at": float(row["active_job_ends_at"] or 0.0),
            "inventory": _parse_json_dict(row["inventory_json"]),
            "cars": _parse_json_list(row["cars_json"]),
            "houses": _parse_json_dict(row["houses_json"]),
            "businesses": _parse_json_dict(row["businesses_json"]),
            "biz_levels": _parse_json_dict(row["biz_levels_json"]),
        }

    async def ensure_user(self, user_id: int, username: str, full_name: str) -> None:
        now = time.time()
        pool = await self.get_pool()
        async with self._get_user_lock(user_id):
            async with pool.acquire() as conn:
                exists = await conn.fetchval("SELECT 1 FROM users WHERE user_id = $1", user_id)
                if not exists:
                    await conn.execute(
                        """
                        INSERT INTO users (
                            user_id, username, full_name, last_seen_ts, last_bank_ts,
                            rookie_energy_ts, main_energy_ts
                        )
                        VALUES ($1, $2, $3, $4, $5, $4, $4)
                        """,
                        user_id,
                        username,
                        full_name or "Игрок",
                        now,
                        now,
                    )
                else:
                    await conn.execute(
                        """
                        UPDATE users
                        SET username = $1,
                            full_name = CASE WHEN $2 != '' THEN $2 ELSE full_name END,
                            last_seen_ts = $3
                        WHERE user_id = $4
                        """,
                        username,
                        full_name or "",
                        now,
                        user_id,
                    )

    async def get_user(self, user_id: int) -> Optional[dict]:
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            row = await conn.fetchrow("SELECT * FROM users WHERE user_id = $1", user_id)
            if not row:
                return None
            return self._row_to_user(row)

    async def get_all_users(self) -> List[dict]:
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            rows = await conn.fetch("SELECT * FROM users")
            return [self._row_to_user(r) for r in rows]

    async def save_user_fields(self, user_id: int, fields: dict) -> None:
        pool = await self.get_pool()
        async with self._get_user_lock(user_id):
            user = await self.get_user(user_id)
            if not user:
                return
            merged = dict(user)
            merged.update(fields)
            new_xp = max(0, int(merged["xp"]))
            new_lvl = self._recalc_level_from_xp(new_xp)
            has_pass = float(merged["pass_until"]) > time.time()

            expected_max = calc_level_max_energy(new_lvl, has_pass)
            r_max = max(int(merged["rookie_max_energy"]), expected_max)
            m_max = max(int(merged["main_max_energy"]), expected_max)

            # Если вырос лимит энергии от уровня/пропуска — докидываем разницу в текущую энергию
            old_r_max = int(user["rookie_max_energy"])
            old_m_max = int(user["main_max_energy"])
            r_cur = int(merged["rookie_energy"])
            m_cur = int(merged["main_energy"])
            if r_max > old_r_max and "rookie_energy" not in fields:
                r_cur = min(r_max, r_cur + (r_max - old_r_max))
            if m_max > old_m_max and "main_energy" not in fields:
                m_cur = min(m_max, m_cur + (m_max - old_m_max))

            async with pool.acquire() as conn:
                await conn.execute(
                    """
                    UPDATE users SET
                        level = $1,
                        xp = $2,
                        rub = $3,
                        usd = $4,
                        stars = $5,
                        bank_rub = $6,
                        last_bank_ts = $7,
                        last_deposit_ts = $8,
                        rookie_energy = $9,
                        rookie_max_energy = $10,
                        main_energy = $11,
                        main_max_energy = $12,
                        spent_energy = $13,
                        online_seconds = $14,
                        last_seen_ts = $15,
                        pass_until = $16,
                        active_job_id = $17,
                        active_job_ends_at = $18,
                        inventory_json = $19,
                        cars_json = $20,
                        houses_json = $21,
                        businesses_json = $22,
                        biz_levels_json = $23,
                        rookie_energy_ts = $24,
                        main_energy_ts = $25
                    WHERE user_id = $26
                    """,
                    new_lvl,
                    new_xp,
                    float(merged["rub"]),
                    float(merged["usd"]),
                    int(merged["stars"]),
                    float(merged["bank_rub"]),
                    float(merged["last_bank_ts"]),
                    float(merged["last_deposit_ts"]),
                    r_cur,
                    r_max,
                    m_cur,
                    m_max,
                    int(merged["spent_energy"]),
                    int(merged["online_seconds"]),
                    float(merged["last_seen_ts"]),
                    float(merged["pass_until"]),
                    str(merged["active_job_id"] or ""),
                    float(merged["active_job_ends_at"] or 0.0),
                    json.dumps(merged["inventory"] or {}, ensure_ascii=False),
                    json.dumps(merged["cars"] or [], ensure_ascii=False),
                    json.dumps(merged["houses"] or {}, ensure_ascii=False),
                    json.dumps(merged["businesses"] or {}, ensure_ascii=False),
                    json.dumps(merged["biz_levels"] or {}, ensure_ascii=False),
                    float(merged["rookie_energy_ts"]),
                    float(merged["main_energy_ts"]),
                    user_id,
                )

    def calculate_rating(self, user: dict) -> int:
        pts = int(user.get("level", 1)) * 15
        for cid in user.get("cars") or []:
            if cid in CARS:
                pts += int(CARS[cid].get("rating", 0))
        for hid, cnt in (user.get("houses") or {}).items():
            if hid in HOUSES and int(cnt) > 0:
                pts += int(HOUSES[hid].get("rating", 0)) * int(cnt)
        for bid, cnt in (user.get("businesses") or {}).items():
            if bid in BUSINESSES and int(cnt) > 0:
                pts += int(BUSINESSES[bid].get("rating", 0)) * int(cnt)
        return pts

    async def accrue_bank_interest(self, user_id: int) -> Tuple[int, float]:
        user = await self.get_user(user_id)
        if not user:
            return 0, 0.0
        bank_rub = float(user["bank_rub"])
        now = time.time()
        last_ts = float(user["last_bank_ts"] or now)
        if last_ts <= 0:
            last_ts = now
        period_sec = 12 * 3600
        periods = int((now - last_ts) // period_sec)
        if periods <= 0 or bank_rub <= 0:
            if periods > 0:
                await self.save_user_fields(user_id, {"last_bank_ts": last_ts + periods * period_sec})
            return 0, 0.0

        rate = 0.15 if user["has_pass"] else 0.10
        cur_bal = bank_rub
        total_added = 0.0
        for _ in range(periods):
            inc = round(cur_bal * rate, 2)
            cur_bal = round(cur_bal + inc, 2)
            total_added = round(total_added + inc, 2)

        await self.save_user_fields(
            user_id,
            {
                "bank_rub": cur_bal,
                "last_bank_ts": last_ts + periods * period_sec,
            },
        )
        return periods, total_added

    async def start_job_process(self, user_id: int, job_id: str) -> Tuple[bool, str]:
        job = JOBS.get(job_id)
        user = await self.get_user(user_id)
        if not job or not user:
            return False, "Работа не найдена."
        now = time.time()
        if user["active_job_id"] and float(user["active_job_ends_at"]) > now:
            rem = max(1, int(float(user["active_job_ends_at"]) - now))
            return False, f"⏳ Уже идёт работа! Осталось {rem} сек."
        if int(user["level"]) < int(job["req_level"]):
            return False, f"🔒 Требуется {job['req_level']} уровень."

        tier = job.get("tier")
        e_cost = int(job["energy"])
        updates: Dict[str, object] = {
            "spent_energy": int(user["spent_energy"]) + e_cost,
            "active_job_id": job_id,
            "active_job_ends_at": now + float(job["duration_sec"]),
        }

        if tier == "rookie":
            cur_r = int(user["rookie_energy"])
            max_r = int(user["rookie_max_energy"])
            if cur_r < e_cost:
                return False, "🌱 Недостаточно выносливости новичков."
            if cur_r >= max_r:
                updates["rookie_energy_ts"] = now
            updates["rookie_energy"] = cur_r - e_cost
        else:
            cur_m = int(user["main_energy"])
            max_m = int(user["main_max_energy"])
            if cur_m < e_cost:
                return False, "🔥 Недостаточно выносливости основы."
            if cur_m >= max_m:
                updates["main_energy_ts"] = now
            updates["main_energy"] = cur_m - e_cost

        await self.save_user_fields(user_id, updates)
        return True, "OK"

    async def complete_job_process(self, user_id: int, job_id: str) -> Tuple[bool, str]:
        job = JOBS.get(job_id)
        user = await self.get_user(user_id)
        if not job or not user:
            return False, "Ошибка завершения работы."

        await self.save_user_fields(user_id, {"active_job_id": "", "active_job_ends_at": 0.0})

        # Новичковые работы без риска (100% успех), основные — с шансом провала
        success_chance = 100.0 if job.get("tier") == "rookie" else float(job.get("success_chance", 100))
        if success_chance < 100.0 and random.uniform(0.0, 100.0) > success_chance:
            return True, f"💥 Смена на «<b>{job['name']}</b>» прошла неудачно — оплата не начислена."

        base_pay = random.uniform(float(job["pay_min"]), float(job["pay_max"]))
        mult = 1.0

        inv = dict(user["inventory"] or {})
        for r_name in RARITIES_ORDER:
            cid = make_job_craft_id(job_id, r_name)
            if int(inv.get(cid, 0)) > 0:
                mult = max(mult, float(RARITY_EFFECTS[r_name]["work_mult"]))

        for hid, cnt in (user["houses"] or {}).items():
            if hid in HOUSES and int(cnt) > 0:
                mult += (float(HOUSES[hid].get("work_bonus_pct", 0)) / 100.0) * int(cnt)

        lvl = int(user["level"])
        mult += calc_level_work_bonus(lvl)

        if user.get("has_pass"):
            mult += 0.30

        final_pay = round(base_pay * mult, 2)
        base_xp = int(job["xp_gain"])
        xp_gain = int(round(base_xp * 1.25)) if user.get("has_pass") else base_xp
        new_xp = int(user["xp"]) + xp_gain

        drop_line = ""
        drop_res = job.get("drop_res")
        drop_chance = float(job.get("drop_chance", 0.0))
        if drop_res and drop_res in RESOURCES and drop_chance > 0:
            if random.uniform(0.0, 100.0) < drop_chance:
                inv[drop_res] = int(inv.get(drop_res, 0)) + 1
                drop_line = f"\n📦 Добыт ресурс: <b>{RESOURCES[drop_res]['name']}</b> x1"

        await self.save_user_fields(
            user_id,
            {
                "rub": round(float(user["rub"]) + final_pay, 2),
                "xp": new_xp,
                "inventory": inv,
            },
        )

        for bid, b in BUSINESSES.items():
            if b.get("limited") and b.get("job_id") == job_id:
                pct = float(b.get("income_pct", 0.0))
                if pct > 0:
                    await self.add_biz_treasury(bid, round(final_pay * (pct / 100.0), 2))

        return (
            True,
            f"✅ Смена завершена! {job['emoji']} <b>{job['name']}</b>\n"
            f"💵 Оплата: <b>+{final_pay:,.2f} ₽</b> (множитель x{mult:.2f})\n"
            f"✨ Опыт: <b>+{xp_gain} XP</b>{drop_line}",
        )

    async def add_biz_treasury(self, biz_id: str, amount_rub: float) -> None:
        if biz_id not in BUSINESSES or not BUSINESSES[biz_id].get("limited"):
            return
        amt = round(float(amount_rub), 2)
        if amt <= 0:
            return
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            await conn.execute(
                """
                INSERT INTO biz_treasury (biz_id, balance_rub, last_daily_ts)
                VALUES ($1, 0.0, $2)
                ON CONFLICT (biz_id) DO NOTHING
                """,
                biz_id,
                time.time(),
            )
            await conn.execute(
                "UPDATE biz_treasury SET balance_rub = ROUND((balance_rub + $1)::numeric, 2)::double precision WHERE biz_id = $2",
                amt,
                biz_id,
            )

    async def process_daily_bank_treasury(self) -> None:
        now = time.time()
        day_sec = 24 * 3600
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                row = await conn.fetchrow(
                    "SELECT balance_rub, last_daily_ts FROM biz_treasury WHERE biz_id = 'biz_bank' FOR UPDATE"
                )
                if not row:
                    return
                last_daily = float(row["last_daily_ts"] or 0.0)
                if last_daily <= 0:
                    await conn.execute("UPDATE biz_treasury SET last_daily_ts = $1 WHERE biz_id = 'biz_bank'", now)
                    return

                days = int((now - last_daily) // day_sec)
                if days <= 0:
                    return

                total_deposits = await conn.fetchval(
                    "SELECT COALESCE(SUM(GREATEST(0.0, bank_rub)), 0.0) FROM users"
                )
                per_day_inc = round(float(total_deposits or 0.0) * 0.10, 2)
                total_inc = round(per_day_inc * days, 2)

                await conn.execute(
                    """
                    UPDATE biz_treasury
                    SET balance_rub = ROUND((balance_rub + $1)::numeric, 2)::double precision,
                        last_daily_ts = $2
                    WHERE biz_id = 'biz_bank'
                    """,
                    total_inc,
                    last_daily + days * day_sec,
                )

    async def get_biz_treasury(self, biz_id: str) -> float:
        if biz_id == "biz_bank":
            await self.process_daily_bank_treasury()
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            val = await conn.fetchval("SELECT balance_rub FROM biz_treasury WHERE biz_id = $1", biz_id)
            return float(val) if val is not None else 0.0

    async def claim_biz_treasury(self, user_id: int, biz_id: str) -> Tuple[bool, str]:
        user = await self.get_user(user_id)
        if not user:
            return False, "Игрок не найден."
        if int((user.get("businesses") or {}).get(biz_id, 0)) <= 0:
            return False, "У вас нет этого лимитированного бизнеса."

        if biz_id == "biz_bank":
            await self.process_daily_bank_treasury()

        pool = await self.get_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                tr = await conn.fetchval(
                    "SELECT balance_rub FROM biz_treasury WHERE biz_id = $1 FOR UPDATE",
                    biz_id,
                )
                claimed = float(tr or 0.0)
                if claimed <= 0:
                    return False, "В казне этого бизнеса пока пусто."
                await conn.execute("UPDATE biz_treasury SET balance_rub = 0.0 WHERE biz_id = $1", biz_id)

        await self.save_user_fields(user_id, {"rub": round(float(user["rub"]) + claimed, 2)})
        bname = BUSINESSES.get(biz_id, {}).get("name", biz_id)
        return True, f"💰 Забрана казна бизнеса «<b>{bname}</b>»: <b>+{claimed:,.2f} ₽</b>!"

    async def buy_storefront_business(self, user_id: int, biz_id: str) -> Tuple[bool, str]:
        b = BUSINESSES.get(biz_id)
        user = await self.get_user(user_id)
        if not b or not user or b.get("limited"):
            return False, "Этот бизнес нельзя купить напрямую."
        price = float(b["price_rub"])
        if float(user["rub"]) < price:
            return False, f"❌ Недостаточно рублей (нужно <b>{price:,.0f} ₽</b>)."
        biz_map = dict(user.get("businesses") or {})
        biz_map[biz_id] = int(biz_map.get(biz_id, 0)) + 1
        await self.save_user_fields(
            user_id,
            {
                "rub": round(float(user["rub"]) - price, 2),
                "businesses": biz_map,
            },
        )
        return True, f"🏢 Куплен бизнес: <b>{b['name']}</b> (1 ур.)!"

    # ================= КОСТИ ОНЛАЙН =================

    async def create_dice_room(self, creator_id: int, bet_rub: float, max_seats: int) -> Tuple[bool, str, Optional[int]]:
        if bet_rub <= 0 or not (2 <= max_seats <= 5):
            return False, "❌ Ставка > 0, мест от 2 до 5.", None
        user = await self.get_user(creator_id)
        if not user or float(user["rub"]) < bet_rub:
            return False, "❌ Недостаточно рублей для создания комнаты.", None

        await self.save_user_fields(creator_id, {"rub": round(float(user["rub"]) - bet_rub, 2)})
        await self.add_biz_treasury("biz_casino", round(bet_rub * 0.10, 2))
        now = time.time()
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            room_id = await conn.fetchval(
                """
                INSERT INTO dice_rooms (creator_id, bet_rub, max_seats, players_json, status, created_at)
                VALUES ($1, $2, $3, $4, 'open', $5)
                RETURNING room_id
                """,
                creator_id,
                bet_rub,
                max_seats,
                json.dumps([creator_id]),
                now,
            )
        return True, f"🎲 Комната <b>#{room_id}</b> создана! Ставка: <b>{bet_rub:,.0f} ₽</b>, мест: <b>1/{max_seats}</b>.", int(room_id)

    async def join_dice_room(self, user_id: int, room_id: int) -> Tuple[bool, str]:
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                room = await conn.fetchrow(
                    "SELECT * FROM dice_rooms WHERE room_id = $1 AND status = 'open' FOR UPDATE",
                    room_id,
                )
                if not room:
                    return False, "❌ Комната не найдена или уже закрыта."
                players = [int(x) for x in _parse_json_list(room["players_json"])]
                if user_id in players:
                    return False, "Вы уже в этой комнате."
                if len(players) >= int(room["max_seats"]):
                    return False, "❌ В комнате нет свободных мест."

                bet = float(room["bet_rub"])
                user = await self.get_user(user_id)
                if not user or float(user["rub"]) < bet:
                    return False, f"❌ Нужно <b>{bet:,.0f} ₽</b> для входа."

                await self.save_user_fields(user_id, {"rub": round(float(user["rub"]) - bet, 2)})
                await self.add_biz_treasury("biz_casino", round(bet * 0.10, 2))
                players.append(user_id)
                should_finish = len(players) >= int(room["max_seats"])
                new_status = "finished" if should_finish else "open"

                await conn.execute(
                    "UPDATE dice_rooms SET players_json = $1, status = $2 WHERE room_id = $3",
                    json.dumps(players),
                    new_status,
                    room_id,
                )

        if should_finish:
            return await self._settle_dice_room(room_id, players, bet)
        return True, f"✅ Вы вошли в комнату <b>#{room_id}</b> ({len(players)}/{room['max_seats']})."

    async def _settle_dice_room(self, room_id: int, players: List[int], bet_rub: float) -> Tuple[bool, str]:
        rolls = {pid: random.randint(1, 6) + random.randint(1, 6) for pid in players}
        max_roll = max(rolls.values())
        winners = [pid for pid, val in rolls.items() if val == max_roll]
        pot = round(bet_rub * len(players) * 0.90, 2)
        prize_each = round(pot / len(winners), 2)

        users_cache: Dict[int, Optional[dict]] = {}
        for pid in players:
            u = await self.get_user(pid)
            users_cache[pid] = u
            if pid in winners and u:
                await self.save_user_fields(pid, {"rub": round(float(u["rub"]) + prize_each, 2)})

        lines = [f"🎲 <b>Итоги комнаты #{room_id}</b> (призовой банк: <b>{pot:,.0f} ₽</b>, 10% в казну казино):"]
        for pid in players:
            u = users_cache.get(pid)
            uname = u["full_name"] if u else f"ID {pid}"
            lines.append(f"• {uname}: <b>{rolls[pid]}</b>")

        win_names = ", ".join(
            (users_cache.get(w)["full_name"] if users_cache.get(w) else f"ID {w}")
            for w in winners
        )
        lines.append(f"\n🏆 Победитель(и): <b>{win_names}</b> — по <b>{prize_each:,.2f} ₽</b>!")
        return True, "\n".join(lines)

    async def finish_dice_room(self, room_id: int, requester_id: Optional[int] = None) -> Tuple[bool, str, List[int]]:
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                room = await conn.fetchrow(
                    "SELECT * FROM dice_rooms WHERE room_id = $1 AND status = 'open' FOR UPDATE",
                    room_id,
                )
                if not room:
                    return False, "❌ Комната не найдена или уже завершена.", []
                players: List[int] = [int(x) for x in _parse_json_list(room["players_json"])]
                if requester_id is not None and int(room["creator_id"]) != int(requester_id):
                    return False, "❌ Запустить досрочно может только создатель комнаты.", players
                if len(players) < 2:
                    return False, "❌ Нужно минимум 2 игрока.", players

                await conn.execute("UPDATE dice_rooms SET status = 'finished' WHERE room_id = $1", room_id)

        ok, msg = await self._settle_dice_room(room_id, players, float(room["bet_rub"]))
        return ok, msg, players

    # ================= МАРКЕТ =================

    async def add_market_listing(self, seller_id: int, item_id: str, qty: int, price_rub: float) -> Tuple[bool, str]:
        if qty <= 0 or price_rub <= 0:
            return False, "❌ Количество и цена должны быть больше 0."
        user = await self.get_user(seller_id)
        if not user:
            return False, "❌ Игрок не найден."

        if item_id in CARS:
            item_name = f"🚗 {CARS[item_id]['name']}"
        elif item_id in HOUSES:
            item_name = f"🏠 {HOUSES[item_id]['class_name']}"
        else:
            cat = get_all_items_catalog()
            if item_id not in cat:
                return False, "❌ Неизвестный ID объекта."
            inv = dict(user.get("inventory") or {})
            if int(inv.get(item_id, 0)) < qty:
                return False, "❌ Недостаточно предметов в инвентаре."
            inv[item_id] = int(inv[item_id]) - qty
            if inv[item_id] <= 0:
                inv.pop(item_id, None)
            await self.save_user_fields(seller_id, {"inventory": inv})
            item_name = cat[item_id]["name"]

        pool = await self.get_pool()
        async with pool.acquire() as conn:
            lid = await conn.fetchval(
                """
                INSERT INTO market_listings (seller_id, item_id, item_name, qty, price_rub, created_at)
                VALUES ($1, $2, $3, $4, $5, $6)
                RETURNING listing_id
                """,
                seller_id,
                item_id,
                item_name,
                qty,
                price_rub,
                time.time(),
            )
        return True, f"✅ Лот <b>#{lid}</b> («<b>{item_name}</b>» x{qty} за <b>{price_rub:,.0f} ₽</b>) выставлен на маркет!"

    async def buy_market_listing(self, buyer_id: int, listing_id: int) -> Tuple[bool, str]:
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                lot = await conn.fetchrow(
                    "SELECT * FROM market_listings WHERE listing_id = $1 FOR UPDATE",
                    listing_id,
                )
                if not lot:
                    return False, "❌ Лот не найден или уже выкуплен."

                buyer = await self.get_user(buyer_id)
                if not buyer:
                    return False, "❌ Покупатель не найден."
                price = float(lot["price_rub"])
                if float(buyer["rub"]) < price:
                    return False, f"❌ Недостаточно рублей (нужно <b>{price:,.0f} ₽</b>)."

                seller_id = int(lot["seller_id"])
                item_id = str(lot["item_id"])
                qty = int(lot["qty"])

                if item_id in CARS:
                    cars = list(buyer.get("cars") or [])
                    if item_id not in cars:
                        cars.append(item_id)
                    await self.save_user_fields(buyer_id, {"rub": round(float(buyer["rub"]) - price, 2), "cars": cars})
                elif item_id in HOUSES:
                    houses = dict(buyer.get("houses") or {})
                    houses[item_id] = int(houses.get(item_id, 0)) + qty
                    await self.save_user_fields(buyer_id, {"rub": round(float(buyer["rub"]) - price, 2), "houses": houses})
                else:
                    inv = dict(buyer.get("inventory") or {})
                    inv[item_id] = int(inv.get(item_id, 0)) + qty
                    await self.save_user_fields(buyer_id, {"rub": round(float(buyer["rub"]) - price, 2), "inventory": inv})

                seller = await self.get_user(seller_id) if seller_id > 0 else None
                # С Месячным пропуском комиссия продавца снижается до 1% (без пропуска — 5%)
                comm = 0.01 if (seller and seller.get("has_pass")) else 0.05
                fee_rub = round(price * comm, 2)
                payout = round(price - fee_rub, 2)

                await self.add_biz_treasury("biz_market", fee_rub)

                if seller:
                    await self.save_user_fields(seller_id, {"rub": round(float(seller["rub"]) + payout, 2)})

                await conn.execute("DELETE FROM market_listings WHERE listing_id = $1", listing_id)

        return True, f"✅ Куплено: <b>{lot['item_name']}</b> (x{qty}) за <b>{price:,.0f} ₽</b>!"

    # ================= АРЕНДА =================

    def _is_craft_item(self, item_id: str) -> bool:
        if item_id.startswith("jcraft_") or item_id in SHOP_CRAFT_ITEMS:
            return True
        for jid in JOB_CRAFT_NAMES:
            for r in RARITIES_ORDER:
                if make_job_craft_id(jid, r) == item_id:
                    return True
        return False

    async def create_rental(self, owner_id: int, item_id: str, price_per_hour_rub: float, duration_hours: int) -> Tuple[bool, str]:
        if not self._is_craft_item(item_id):
            return False, "❌ В аренду можно сдавать только крафт-предметы."
        if price_per_hour_rub <= 0 or not (1 <= duration_hours <= 72):
            return False, "❌ Цена > 0, срок от 1 до 72 часов."

        user = await self.get_user(owner_id)
        if not user:
            return False, "❌ Игрок не найден."
        inv = dict(user.get("inventory") or {})
        if int(inv.get(item_id, 0)) < 1:
            return False, "❌ У вас нет этого крафт-предмета в инвентаре."

        inv[item_id] = int(inv[item_id]) - 1
        if inv[item_id] <= 0:
            inv.pop(item_id, None)
        await self.save_user_fields(owner_id, {"inventory": inv})

        item_name = get_all_items_catalog().get(item_id, {}).get("name", item_id)
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            rid = await conn.fetchval(
                """
                INSERT INTO rentals (owner_id, item_id, item_name, price_per_hour_rub, duration_hours, status, created_at)
                VALUES ($1, $2, $3, $4, $5, 'open', $6)
                RETURNING rental_id
                """,
                owner_id,
                item_id,
                item_name,
                price_per_hour_rub,
                duration_hours,
                time.time(),
            )
        return True, f"⏳ Предложение аренды <b>#{rid}</b> («<b>{item_name}</b>» на {duration_hours} ч.) создано!"

    async def take_rental(self, borrower_id: int, rental_id: int) -> Tuple[bool, str]:
        await self.process_expired_rentals()
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                r = await conn.fetchrow(
                    "SELECT * FROM rentals WHERE rental_id = $1 AND status = 'open' FOR UPDATE",
                    rental_id,
                )
                if not r:
                    return False, "❌ Аренда недоступна."
                if int(r["owner_id"]) == borrower_id:
                    return False, "❌ Нельзя арендовать собственный предмет."

                total = round(float(r["price_per_hour_rub"]) * int(r["duration_hours"]), 2)
                borrower = await self.get_user(borrower_id)
                if not borrower or float(borrower["rub"]) < total:
                    return False, f"❌ Нужно <b>{total:,.0f} ₽</b> для аренды."

                item_id = str(r["item_id"])
                inv = dict(borrower.get("inventory") or {})
                inv[item_id] = int(inv.get(item_id, 0)) + 1
                await self.save_user_fields(borrower_id, {"rub": round(float(borrower["rub"]) - total, 2), "inventory": inv})

                owner = await self.get_user(int(r["owner_id"]))
                if owner:
                    await self.save_user_fields(int(r["owner_id"]), {"rub": round(float(owner["rub"]) + total, 2)})

                ends_at = time.time() + int(r["duration_hours"]) * 3600
                await conn.execute(
                    "UPDATE rentals SET borrower_id = $1, status = 'active', ends_at = $2 WHERE rental_id = $3",
                    borrower_id,
                    ends_at,
                    rental_id,
                )

        return True, f"✅ Вы арендовали «<b>{r['item_name']}</b>» на <b>{r['duration_hours']} ч.</b> за <b>{total:,.0f} ₽</b>!"

    async def process_expired_rentals(self) -> None:
        now = time.time()
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            expired = await conn.fetch("SELECT * FROM rentals WHERE status = 'active' AND ends_at <= $1", now)

        for r in expired:
            item_id = str(r["item_id"])
            owner_id = int(r["owner_id"])
            borrower_id = int(r["borrower_id"])

            borrower = await self.get_user(borrower_id)
            if borrower:
                binv = dict(borrower.get("inventory") or {})
                if int(binv.get(item_id, 0)) > 0:
                    binv[item_id] = int(binv[item_id]) - 1
                    if binv[item_id] <= 0:
                        binv.pop(item_id, None)
                    await self.save_user_fields(borrower_id, {"inventory": binv})

            owner = await self.get_user(owner_id)
            if owner:
                oinv = dict(owner.get("inventory") or {})
                oinv[item_id] = int(oinv.get(item_id, 0)) + 1
                await self.save_user_fields(owner_id, {"inventory": oinv})

            async with pool.acquire() as conn:
                await conn.execute("UPDATE rentals SET status = 'returned' WHERE rental_id = $1", int(r["rental_id"]))

    # ================= АУКЦИОН =================

    async def create_limited_business_auction(self, seller_id: int, biz_id: str, currency: str, min_price: float) -> Tuple[bool, str]:
        b = BUSINESSES.get(biz_id)
        if not b or not b.get("limited"):
            return False, "❌ На аукцион можно выставлять только лимитированные бизнесы или крафт-предметы."
        curr = currency.upper()
        if curr not in ("RUB", "USD"):
            return False, "❌ Валюта должна быть RUB или USD."
        if min_price <= 0:
            return False, "❌ Минимальная ставка должна быть больше 0."

        user = await self.get_user(seller_id)
        if not user:
            return False, "❌ Игрок не найден."
        biz_map = dict(user.get("businesses") or {})
        if int(biz_map.get(biz_id, 0)) < 1:
            return False, "❌ У вас нет этого лимитированного бизнеса."

        biz_map[biz_id] = int(biz_map[biz_id]) - 1
        if biz_map[biz_id] <= 0:
            biz_map.pop(biz_id, None)
        await self.save_user_fields(seller_id, {"businesses": biz_map})

        now = time.time()
        starts_at = now + AUCTION_WAIT_SEC
        ends_at = starts_at + AUCTION_BIDDING_SEC

        pool = await self.get_pool()
        async with pool.acquire() as conn:
            aid = await conn.fetchval(
                """
                INSERT INTO auctions (
                    seller_id, item_id, biz_name, currency, start_price, min_price,
                    current_bid, highest_bidder_id, status, created_at, bidding_starts_at, bidding_ends_at, last_bid_at
                ) VALUES ($1, $2, $3, $4, $5, $6, 0.0, 0, 'waiting_24h', $7, $8, $9, 0.0)
                RETURNING auction_id
                """,
                seller_id,
                biz_id,
                f"{b['emoji']} {b['name']}",
                curr,
                min_price,
                min_price,
                now,
                starts_at,
                ends_at,
            )

        return True, f"🏛 Лот <b>#{aid}</b> («<b>{b['name']}</b>») выставлен! Старт через <b>24 часа</b>, торги <b>30 минут</b>."

    async def create_craft_item_auction(self, seller_id: int, item_id: str, currency: str, min_price: float) -> Tuple[bool, str]:
        if not self._is_craft_item(item_id):
            return False, "❌ Это не крафт-предмет."
        curr = currency.upper()
        if curr not in ("RUB", "USD"):
            return False, "❌ Валюта должна быть RUB или USD."
        if min_price <= 0:
            return False, "❌ Минимальная ставка должна быть больше 0."

        user = await self.get_user(seller_id)
        if not user:
            return False, "❌ Игрок не найден."
        inv = dict(user.get("inventory") or {})
        if int(inv.get(item_id, 0)) < 1:
            return False, "❌ У вас нет этого крафт-предмета в инвентаре."

        inv[item_id] = int(inv[item_id]) - 1
        if inv[item_id] <= 0:
            inv.pop(item_id, None)
        await self.save_user_fields(seller_id, {"inventory": inv})

        item_name = get_all_items_catalog().get(item_id, {}).get("name", item_id)
        now = time.time()
        starts_at = now + AUCTION_WAIT_SEC
        ends_at = starts_at + AUCTION_BIDDING_SEC

        pool = await self.get_pool()
        async with pool.acquire() as conn:
            aid = await conn.fetchval(
                """
                INSERT INTO auctions (
                    seller_id, item_id, biz_name, currency, start_price, min_price,
                    current_bid, highest_bidder_id, status, created_at, bidding_starts_at, bidding_ends_at, last_bid_at
                ) VALUES ($1, $2, $3, $4, $5, $6, 0.0, 0, 'waiting_24h', $7, $8, $9, 0.0)
                RETURNING auction_id
                """,
                seller_id,
                item_id,
                f"🔨 {item_name}",
                curr,
                min_price,
                min_price,
                now,
                starts_at,
                ends_at,
            )

        return True, f"🏛 Крафт-лот <b>#{aid}</b> («<b>{item_name}</b>») выставлен! Старт через <b>24 часа</b>, торги <b>30 минут</b>."

    async def place_auction_bid(self, bidder_id: int, auction_id: int, bid_amount: float) -> Tuple[bool, str, Optional[int]]:
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                auc = await conn.fetchrow(
                    "SELECT * FROM auctions WHERE auction_id = $1 FOR UPDATE",
                    auction_id,
                )
                if not auc:
                    return False, "❌ Аукцион не найден.", None

                st = str(auc["status"])
                if st == "waiting_24h":
                    return False, "⏳ Торги по этому лоту ещё не начались (ожидание 24 часов).", None
                if st not in ("bidding_30m", "outbid_2m"):
                    return False, "❌ Торги по этому лоту уже завершены.", None

                curr = str(auc["currency"])
                min_p = float(auc["min_price"] or auc["start_price"] or 0.0)
                cur_bid = float(auc["current_bid"] or 0.0)
                required_min = min_p if cur_bid <= 0 else round(cur_bid * 1.01, 2)

                if bid_amount < required_min:
                    sym = "₽" if curr == "RUB" else "$"
                    return False, f"❌ Минимальная ставка сейчас: <b>{required_min:,.2f} {sym}</b>.", None

                bidder = await self.get_user(bidder_id)
                if not bidder:
                    return False, "❌ Игрок не найден.", None

                bal_field = "rub" if curr == "RUB" else "usd"
                if float(bidder[bal_field]) < bid_amount:
                    sym = "₽" if curr == "RUB" else "$"
                    return False, f"❌ Недостаточно средств (нужно <b>{bid_amount:,.2f} {sym}</b>).", None

                await self.save_user_fields(bidder_id, {bal_field: round(float(bidder[bal_field]) - bid_amount, 2)})

                prev_bidder_id = int(auc["highest_bidder_id"] or 0)
                if prev_bidder_id > 0 and cur_bid > 0:
                    prev_u = await self.get_user(prev_bidder_id)
                    if prev_u:
                        await self.save_user_fields(prev_bidder_id, {bal_field: round(float(prev_u[bal_field]) + cur_bid, 2)})

                now = time.time()
                await conn.execute(
                    """
                    UPDATE auctions
                    SET current_bid = $1, highest_bidder_id = $2, status = 'outbid_2m', last_bid_at = $3
                    WHERE auction_id = $4
                    """,
                    bid_amount,
                    bidder_id,
                    now,
                    auction_id,
                )

        sym = "₽" if curr == "RUB" else "$"
        seller_id = int(auc["seller_id"] or 0)
        return True, f"✅ Ставка <b>{bid_amount:,.2f} {sym}</b> принята! Таймер перебива: <b>2 минуты</b>.", seller_id

    async def _return_unsold_auction_lot(self, auc: asyncpg.Record) -> None:
        seller_id = int(auc["seller_id"] or 0)
        item_id = str(auc["item_id"] or "")
        if item_id in LIMITED_BIZ_IDS and seller_id <= 0:
            now = time.time()
            starts_at = now + AUCTION_WAIT_SEC
            ends_at = starts_at + AUCTION_BIDDING_SEC
            b = BUSINESSES[item_id]
            min_p = float(b.get("min_auction_rub", b.get("price_rub", 500_000)))
            pool = await self.get_pool()
            async with pool.acquire() as conn:
                await conn.execute(
                    """
                    INSERT INTO auctions (
                        seller_id, item_id, biz_name, currency, start_price, min_price,
                        current_bid, highest_bidder_id, status, created_at, bidding_starts_at, bidding_ends_at, last_bid_at
                    ) VALUES (0, $1, $2, 'RUB', $3, $4, 0.0, 0, 'waiting_24h', $5, $6, $7, 0.0)
                    """,
                    item_id,
                    f"{b['emoji']} {b['name']}",
                    min_p,
                    min_p,
                    now,
                    starts_at,
                    ends_at,
                )
            return

        if seller_id <= 0 or not item_id:
            return
        seller = await self.get_user(seller_id)
        if not seller:
            return
        if item_id in BUSINESSES:
            biz_map = dict(seller.get("businesses") or {})
            bcfg = BUSINESSES[item_id]
            if bcfg.get("limited"):
                biz_map[item_id] = 1
            else:
                biz_map[item_id] = int(biz_map.get(item_id, 0)) + 1
            await self.save_user_fields(seller_id, {"businesses": biz_map})
        else:
            inv = dict(seller.get("inventory") or {})
            inv[item_id] = int(inv.get(item_id, 0)) + 1
            await self.save_user_fields(seller_id, {"inventory": inv})

    async def _finalize_sold_auction_lot(self, auc: asyncpg.Record) -> None:
        winner_id = int(auc["highest_bidder_id"] or 0)
        seller_id = int(auc["seller_id"] or 0)
        item_id = str(auc["item_id"] or "")
        curr = str(auc["currency"] or "RUB")
        final_bid = float(auc["current_bid"] or 0.0)
        bal_field = "rub" if curr == "RUB" else "usd"

        if winner_id > 0:
            winner = await self.get_user(winner_id)
            if winner and item_id:
                if item_id in BUSINESSES:
                    biz_map = dict(winner.get("businesses") or {})
                    bcfg = BUSINESSES[item_id]
                    if bcfg.get("limited"):
                        if int(biz_map.get(item_id, 0)) < 1:
                            biz_map[item_id] = 1
                        else:
                            await self.save_user_fields(winner_id, {bal_field: round(float(winner[bal_field]) + final_bid, 2)})
                            return
                    else:
                        biz_map[item_id] = int(biz_map.get(item_id, 0)) + 1
                    levels_map = dict(winner.get("biz_levels") or {})
                    levels_map.setdefault(item_id, 1)
                    await self.save_user_fields(winner_id, {"businesses": biz_map, "biz_levels": levels_map})
                else:
                    inv = dict(winner.get("inventory") or {})
                    inv[item_id] = int(inv.get(item_id, 0)) + 1
                    await self.save_user_fields(winner_id, {"inventory": inv})

        if seller_id > 0 and final_bid > 0:
            seller = await self.get_user(seller_id)
            if seller:
                await self.save_user_fields(seller_id, {bal_field: round(float(seller[bal_field]) + final_bid, 2)})

    async def tick_auctions(self) -> List[Dict[str, object]]:
        now = time.time()
        notifications: List[Dict[str, object]] = []

        pool = await self.get_pool()
        async with pool.acquire() as conn:
            rows = await conn.fetch("SELECT * FROM auctions WHERE status IN ('waiting_24h', 'bidding_30m', 'outbid_2m')")

        for a in rows:
            aid = int(a["auction_id"])
            st = str(a["status"])
            lot_title = str(a["biz_name"])
            seller_id = int(a["seller_id"] or 0)
            winner_id = int(a["highest_bidder_id"] or 0)
            cur_bid = float(a["current_bid"] or 0.0)
            sym = "₽" if str(a["currency"]) == "RUB" else "$"

            if st == "waiting_24h" and now >= float(a["bidding_starts_at"] or 0):
                async with pool.acquire() as conn:
                    updated = await conn.execute(
                        "UPDATE auctions SET status = 'bidding_30m' WHERE auction_id = $1 AND status = 'waiting_24h'",
                        aid,
                    )
                if updated == "UPDATE 1" and seller_id > 0:
                    notifications.append({
                        "user_id": seller_id,
                        "text": f"🟢 Начались торги по вашему лоту #{aid} (<b>{lot_title}</b>)! Окно ставок: <b>30 минут</b>.",
                    })

            elif st == "bidding_30m" and now >= float(a["bidding_ends_at"] or 0):
                async with pool.acquire() as conn:
                    async with conn.transaction():
                        locked = await conn.fetchrow(
                            "SELECT * FROM auctions WHERE auction_id = $1 AND status = 'bidding_30m' FOR UPDATE",
                            aid,
                        )
                        if not locked:
                            continue
                        if winner_id <= 0 or cur_bid <= 0:
                            await self._return_unsold_auction_lot(locked)
                            await conn.execute("UPDATE auctions SET status = 'expired_returned' WHERE auction_id = $1", aid)
                            if seller_id > 0:
                                notifications.append({
                                    "user_id": seller_id,
                                    "text": f"↩️ По лоту #{aid} (<b>{lot_title}</b>) за 30 минут не поступило ставок. Лот возвращён вам и доступен для повторного выставления.",
                                })
                        else:
                            await self._finalize_sold_auction_lot(locked)
                            await conn.execute("UPDATE auctions SET status = 'finished' WHERE auction_id = $1", aid)
                            notifications.append({
                                "user_id": winner_id,
                                "text": f"🏆 Вы выиграли лот #{aid} (<b>{lot_title}</b>) за <b>{cur_bid:,.2f} {sym}</b>!",
                            })
                            if seller_id > 0:
                                notifications.append({
                                    "user_id": seller_id,
                                    "text": f"💵 Ваш лот #{aid} (<b>{lot_title}</b>) продан за <b>{cur_bid:,.2f} {sym}</b>!",
                                })

            elif st == "outbid_2m":
                last_bid_at = float(a["last_bid_at"] or now)
                if (now - last_bid_at) >= AUCTION_OUTBID_WINDOW_SEC:
                    async with pool.acquire() as conn:
                        async with conn.transaction():
                            locked = await conn.fetchrow(
                                "SELECT * FROM auctions WHERE auction_id = $1 AND status = 'outbid_2m' FOR UPDATE",
                                aid,
                            )
                            if not locked:
                                continue
                            await self._finalize_sold_auction_lot(locked)
                            await conn.execute("UPDATE auctions SET status = 'finished' WHERE auction_id = $1", aid)
                            if winner_id > 0:
                                notifications.append({
                                    "user_id": winner_id,
                                    "text": f"🏆 Время перебива вышло — вы выиграли лот #{aid} (<b>{lot_title}</b>) за <b>{cur_bid:,.2f} {sym}</b>!",
                                })
                            if seller_id > 0:
                                notifications.append({
                                    "user_id": seller_id,
                                    "text": f"💵 Лот #{aid} (<b>{lot_title}</b>) завершён! Выплата: <b>{cur_bid:,.2f} {sym}</b>.",
                                })

        return notifications
