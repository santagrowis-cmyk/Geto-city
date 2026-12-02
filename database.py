import asyncio
import json
import random
import time
from typing import Any, Dict, List, Optional, Tuple
import aiosqlite

DB_NAME = "economy_game.db"

RUB_PER_USD = 2000.0
STARS_PER_USD = 2.0
USD_PER_STAR = 1.5

AUCTION_WAIT_SEC = 24 * 3600
AUCTION_BID_WINDOW_SEC = 30 * 60
AUCTION_OUTBID_WINDOW_SEC = 2 * 60

MAX_LEVEL = 20

LEVEL_XP_THRESHOLDS: Dict[int, int] = {
    1: 0,
    2: 60,
    3: 140,
    4: 240,
    5: 370,
    6: 530,
    7: 720,
    8: 950,
    9: 1220,
    10: 1540,
    11: 1910,
    12: 2340,
    13: 2830,
    14: 3390,
    15: 4020,
    16: 4730,
    17: 5530,
    18: 6430,
    19: 7450,
    20: 8600,
}

LEVEL_BONUSES: Dict[int, Dict[str, Any]] = {
    3: {"title": "Бонус ур. 3", "pay_bonus_pct": 4, "xp_bonus_pct": 5, "desc": "+4% к зарплате на работах и +5% к опыту"},
    4: {"title": "Бонус ур. 4", "pay_bonus_pct": 5, "xp_bonus_pct": 5, "desc": "+5% к зарплате на работах и +5% к опыту"},
    6: {"title": "Бонус ур. 6", "pay_bonus_pct": 7, "xp_bonus_pct": 8, "desc": "+7% к зарплате на работах и +8% к опыту"},
    7: {"title": "Бонус ур. 7", "pay_bonus_pct": 8, "xp_bonus_pct": 8, "desc": "+8% к зарплате на работах и +8% к опыту"},
    9: {"title": "Бонус ур. 9", "pay_bonus_pct": 10, "xp_bonus_pct": 10, "desc": "+10% к зарплате на работах и +10% к опыту"},
    11: {"title": "Бонус ур. 11", "pay_bonus_pct": 12, "xp_bonus_pct": 12, "desc": "+12% к зарплате на работах и +12% к опыту"},
    12: {"title": "Бонус ур. 12", "pay_bonus_pct": 14, "xp_bonus_pct": 12, "desc": "+14% к зарплате на работах и +12% к опыту"},
    13: {"title": "Бонус ур. 13", "pay_bonus_pct": 16, "xp_bonus_pct": 15, "desc": "+16% к зарплате на работах и +15% к опыту"},
    15: {"title": "Бонус ур. 15", "pay_bonus_pct": 18, "xp_bonus_pct": 15, "desc": "+18% к зарплате на работах и +15% к опыту"},
    16: {"title": "Бонус ур. 16", "pay_bonus_pct": 20, "xp_bonus_pct": 18, "desc": "+20% к зарплате на работах и +18% к опыту"},
    18: {"title": "Бонус ур. 18", "pay_bonus_pct": 24, "xp_bonus_pct": 20, "desc": "+24% к зарплате на работах и +20% к опыту"},
}

CRAFT_NOTHING_CHANCE_PCT = 10.0

RARITIES_ORDER: List[str] = [
    "Обычный",
    "Редкий",
    "Эпический",
    "Легендарный",
    "Мифический",
]

# Проценты от общего числа крафтов (сумма редкостей = 90%, ещё 10% — «Ничего не выпало»)
RARITY_BASE_WEIGHTS: Dict[str, float] = {
    "Обычный": 60.0,
    "Редкий": 22.999,
    "Эпический": 6.0,
    "Легендарный": 1.0,
    "Мифический": 0.001,
}

# При активном пропуске шансы редких+ слегка поднимаются за счёт «Обычного»
RARITY_PASS_WEIGHT_DELTA: Dict[str, float] = {
    "Обычный": -5.0,
    "Редкий": 2.5,
    "Эпический": 1.5,
    "Легендарный": 0.995,
    "Мифический": 0.005,
}

RARITY_EFFECTS: Dict[str, Dict[str, Any]] = {
    "Обычный": {"work_mult": 1.06, "cd_mult": 1.0, "sell_rub": 1500},
    "Редкий": {"work_mult": 1.14, "cd_mult": 1.0, "sell_rub": 4200},
    "Эпический": {"work_mult": 1.25, "cd_mult": 1.0, "sell_rub": 11500},
    "Легендарный": {"work_mult": 1.40, "cd_mult": 1.0, "sell_rub": 28000},
    "Мифический": {"work_mult": 1.65, "cd_mult": 1.0, "sell_rub": 75000},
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

# Крафт-предметы доступны для всех работ, включая Шахту, Завод, Ферму и основные работы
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
    "job_builder": "🏗️",
    "job_trucker": "🚚",
    "job_collector": "💰",
    "job_mechanic": "🔧",
    "job_dealer": "🤝",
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
    "cr_dollar_1": {
        "id": "cr_dollar_1",
        "name": "Набор мастера (+15% к ЗП)",
        "emoji": "🔧",
        "rarity": "Редкий",
        "shop_usd": 25,
        "work_mult": 1.15,
        "cd_mult": 1.0,
        "sell_rub": 4500,
    },
    "cr_dollar_2": {
        "id": "cr_dollar_2",
        "name": "Профи-комплект (+30% к ЗП)",
        "emoji": "⚙️",
        "rarity": "Эпический",
        "shop_usd": 60,
        "work_mult": 1.30,
        "cd_mult": 1.0,
        "sell_rub": 12000,
    },
}

FOOD_ITEMS: Dict[str, Dict[str, Any]] = {
    "food_1": {"id": "food_1", "name": "Шаурма «Бомба»", "emoji": "🌯", "energy": 25, "price_usd": 5, "price_rub": 2000},
    "food_2": {"id": "food_2", "name": "Стейк Прайм", "emoji": "🥩", "energy": 60, "price_usd": 8, "price_rub": 4500},
    "food_3": {"id": "food_3", "name": "Эликсир бодрости", "emoji": "⚡", "energy": 100, "price_usd": 15, "price_rub": 7000},
}

JOBS: Dict[str, Dict[str, Any]] = {
    "job_mine": {
        "id": "job_mine",
        "name": "Шахта",
        "emoji": "⛏️",
        "action_label": "Копать",
        "tier": "rookie",
        "req_level": 1,
        "duration_sec": 3,
        "pay_min": 1500,
        "pay_max": 2800,
        "xp_gain": 22,
        "success_chance": 88,
        "energy": 10,
        "drops": ["res_iron", "res_gold", "res_core"],
    },
    "job_factory": {
        "id": "job_factory",
        "name": "Завод",
        "emoji": "🏭",
        "action_label": "Работать на станке",
        "tier": "rookie",
        "req_level": 2,
        "duration_sec": 8,
        "pay_min": 2200,
        "pay_max": 3900,
        "xp_gain": 28,
        "success_chance": 85,
        "energy": 12,
        "drops": ["res_parts", "res_iron", "res_core"],
    },
    "job_farm": {
        "id": "job_farm",
        "name": "Ферма",
        "emoji": "🌾",
        "action_label": "Собирать урожай",
        "tier": "rookie",
        "req_level": 5,
        "duration_sec": 15,
        "pay_min": 3600,
        "pay_max": 6200,
        "xp_gain": 36,
        "success_chance": 86,
        "energy": 14,
        "drops": ["res_crop", "res_iron"],
    },
    "job_builder": {
        "id": "job_builder",
        "name": "Строитель",
        "emoji": "🏗️",
        "action_label": "Строить объект",
        "tier": "main",
        "req_level": 8,
        "duration_sec": 25,
        "pay_min": 6500,
        "pay_max": 11000,
        "xp_gain": 46,
        "success_chance": 80,
        "energy": 18,
        "drops": ["res_iron", "res_parts"],
    },
    "job_trucker": {
        "id": "job_trucker",
        "name": "Дальнобойщик",
        "emoji": "🚚",
        "action_label": "Вести рейс",
        "tier": "main",
        "req_level": 10,
        "duration_sec": 38,
        "pay_min": 9500,
        "pay_max": 16000,
        "xp_gain": 55,
        "success_chance": 78,
        "energy": 22,
        "drops": ["res_parts", "res_gold"],
    },
    "job_collector": {
        "id": "job_collector",
        "name": "Инкассатор",
        "emoji": "💰",
        "action_label": "Провести перевозку",
        "tier": "main",
        "req_level": 14,
        "duration_sec": 52,
        "pay_min": 14000,
        "pay_max": 24000,
        "xp_gain": 66,
        "success_chance": 74,
        "energy": 26,
        "drops": ["res_gold", "res_core"],
    },
    "job_mechanic": {
        "id": "job_mechanic",
        "name": "Автомеханик",
        "emoji": "🔧",
        "action_label": "Чинить авто",
        "tier": "main",
        "req_level": 17,
        "duration_sec": 65,
        "pay_min": 18500,
        "pay_max": 31000,
        "xp_gain": 76,
        "success_chance": 76,
        "energy": 28,
        "drops": ["res_parts", "res_iron"],
    },
    "job_dealer": {
        "id": "job_dealer",
        "name": "Дилер",
        "emoji": "🤝",
        "action_label": "Заключить сделку",
        "tier": "main",
        "req_level": 19,
        "duration_sec": 78,
        "pay_min": 24000,
        "pay_max": 41000,
        "xp_gain": 88,
        "success_chance": 68,
        "energy": 32,
        "drops": ["res_gold", "res_core"],
    },
    "job_hacker": {
        "id": "job_hacker",
        "name": "Хакер",
        "emoji": "💻",
        "action_label": "Программировать",
        "tier": "main",
        "req_level": 20,
        "duration_sec": 90,
        "pay_min": 32000,
        "pay_max": 55000,
        "xp_gain": 105,
        "success_chance": 65,
        "energy": 35,
        "drops": ["res_core", "res_gold"],
    },
}

STOREFRONT_BIZ_IDS: List[str] = [
    "biz_supermarket",
    "biz_cafe",
    "biz_restaurant",
]

BUSINESSES: Dict[str, Dict[str, Any]] = {
    "biz_supermarket": {
        "id": "biz_supermarket",
        "name": "Супермаркет",
        "emoji": "🛒",
        "price_rub": 150000,
        "limited": False,
        "limit": None,
        "max_per_user": None,
        "source_type": None,
        "linked_job": None,
        "cut_pct": 0.0,
        "min_auction_rub": 150000,
    },
    "biz_cafe": {
        "id": "biz_cafe",
        "name": "Кафе",
        "emoji": "☕",
        "price_rub": 220000,
        "limited": False,
        "limit": None,
        "max_per_user": None,
        "source_type": None,
        "linked_job": None,
        "cut_pct": 0.0,
        "min_auction_rub": 220000,
    },
    "biz_restaurant": {
        "id": "biz_restaurant",
        "name": "Ресторан",
        "emoji": "🍽️",
        "price_rub": 380000,
        "limited": False,
        "limit": None,
        "max_per_user": None,
        "source_type": None,
        "linked_job": None,
        "cut_pct": 0.0,
        "min_auction_rub": 380000,
    },
    "biz_work_builder": {
        "id": "biz_work_builder",
        "name": "Строительная корпорация",
        "emoji": "🏗️",
        "price_rub": 250000,
        "min_auction_rub": 250000,
        "limited": True,
        "limit": 5,
        "max_per_user": 1,
        "source_type": "job",
        "linked_job": "job_builder",
        "cut_pct": 10.0,
        "income_desc": "10% от успешных выплат на работе «Строитель»",
    },
    "biz_work_trucker": {
        "id": "biz_work_trucker",
        "name": "Транспортно-логистический холдинг",
        "emoji": "🚚",
        "price_rub": 350000,
        "min_auction_rub": 350000,
        "limited": True,
        "limit": 5,
        "max_per_user": 1,
        "source_type": "job",
        "linked_job": "job_trucker",
        "cut_pct": 9.0,
        "income_desc": "9% от успешных выплат на работе «Дальнобойщик»",
    },
    "biz_work_collector": {
        "id": "biz_work_collector",
        "name": "Служба бронеперевозок",
        "emoji": "💰",
        "price_rub": 500000,
        "min_auction_rub": 500000,
        "limited": True,
        "limit": 4,
        "max_per_user": 1,
        "source_type": "job",
        "linked_job": "job_collector",
        "cut_pct": 8.0,
        "income_desc": "8% от успешных выплат на работе «Инкассатор»",
    },
    "biz_work_mechanic": {
        "id": "biz_work_mechanic",
        "name": "Сеть техцентров и СТО",
        "emoji": "🔧",
        "price_rub": 650000,
        "min_auction_rub": 650000,
        "limited": True,
        "limit": 5,
        "max_per_user": 1,
        "source_type": "job",
        "linked_job": "job_mechanic",
        "cut_pct": 9.5,
        "income_desc": "9.5% от успешных выплат на работе «Автомеханик»",
    },
    "biz_work_dealer": {
        "id": "biz_work_dealer",
        "name": "Торговый синдикат",
        "emoji": "🤝",
        "price_rub": 900000,
        "min_auction_rub": 900000,
        "limited": True,
        "limit": 3,
        "max_per_user": 1,
        "source_type": "job",
        "linked_job": "job_dealer",
        "cut_pct": 7.5,
        "income_desc": "7.5% от успешных выплат на работе «Дилер»",
    },
    "biz_work_hacker": {
        "id": "biz_work_hacker",
        "name": "Кибер-синдикат",
        "emoji": "💻",
        "price_rub": 1200000,
        "min_auction_rub": 1200000,
        "limited": True,
        "limit": 3,
        "max_per_user": 1,
        "source_type": "job",
        "linked_job": "job_hacker",
        "cut_pct": 7.0,
        "income_desc": "7% от успешных выплат на работе «Хакер»",
    },
    "biz_casino": {
        "id": "biz_casino",
        "name": "Казино",
        "emoji": "🎰",
        "price_rub": 1500000,
        "min_auction_rub": 1500000,
        "limited": True,
        "limit": 3,
        "max_per_user": 1,
        "source_type": "casino",
        "linked_job": None,
        "cut_pct": 6.0,
        "income_desc": "6% от каждой ставки в Блэкджеке и Костях онлайн",
    },
    "biz_market": {
        "id": "biz_market",
        "name": "Маркет",
        "emoji": "🛍️",
        "price_rub": 550000,
        "min_auction_rub": 550000,
        "limited": True,
        "limit": 4,
        "max_per_user": 1,
        "source_type": "market",
        "linked_job": None,
        "cut_pct": 5.0,
        "income_desc": "5% от суммы каждой покупки на рынке игроков",
    },
    "biz_bank": {
        "id": "biz_bank",
        "name": "Банк",
        "emoji": "🏦",
        "price_rub": 800000,
        "min_auction_rub": 800000,
        "limited": True,
        "limit": 3,
        "max_per_user": 1,
        "source_type": "bank",
        "linked_job": None,
        "cut_pct": 4.0,
        "income_desc": "4% от суммы каждого пополнения вклада игроками",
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


def calculate_level_from_xp(xp: int) -> int:
    lvl = 1
    for l_num in range(1, MAX_LEVEL + 1):
        if xp >= LEVEL_XP_THRESHOLDS[l_num]:
            lvl = l_num
        else:
            break
    return lvl


def get_bonus_multipliers_for_level(level: int) -> Tuple[float, float]:
    pay_pct = 0.0
    xp_pct = 0.0
    for l_num, binfo in LEVEL_BONUSES.items():
        if level >= l_num:
            pay_pct += float(binfo.get("pay_bonus_pct", 0.0))
            xp_pct += float(binfo.get("xp_bonus_pct", 0.0))
    return 1.0 + (pay_pct / 100.0), 1.0 + (xp_pct / 100.0)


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
                    xp INTEGER NOT NULL DEFAULT 0,
                    level INTEGER NOT NULL DEFAULT 1,
                    rookie_energy INTEGER NOT NULL DEFAULT 100,
                    rookie_max_energy INTEGER NOT NULL DEFAULT 100,
                    main_energy INTEGER NOT NULL DEFAULT 100,
                    main_max_energy INTEGER NOT NULL DEFAULT 100,
                    spent_energy INTEGER NOT NULL DEFAULT 0,
                    online_seconds INTEGER NOT NULL DEFAULT 0,
                    last_seen_ts REAL NOT NULL DEFAULT 0.0,
                    pass_until REAL NOT NULL DEFAULT 0.0,
                    active_job_id TEXT,
                    active_job_ends_at REAL NOT NULL DEFAULT 0.0,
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
                    min_price REAL NOT NULL,
                    start_price REAL NOT NULL,
                    current_bid REAL NOT NULL,
                    highest_bidder_id INTEGER,
                    created_at REAL NOT NULL DEFAULT 0.0,
                    bidding_starts_at REAL NOT NULL DEFAULT 0.0,
                    bidding_ends_at REAL NOT NULL DEFAULT 0.0,
                    last_bid_at REAL,
                    status TEXT NOT NULL DEFAULT 'bidding_30m',
                    notified INTEGER NOT NULL DEFAULT 0
                );

                CREATE TABLE IF NOT EXISTS dice_rooms (
                    room_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    creator_id INTEGER NOT NULL,
                    bet_rub REAL NOT NULL,
                    max_seats INTEGER NOT NULL,
                    players_json TEXT NOT NULL DEFAULT '[]',
                    status TEXT NOT NULL DEFAULT 'open',
                    created_at REAL NOT NULL
                );
            """)

            cur_u_cols = await db.execute("PRAGMA table_info(users)")
            u_cols = {r[1] for r in await cur_u_cols.fetchall()}
            u_migrations = [
                ("xp", "INTEGER NOT NULL DEFAULT 0"),
                ("level", "INTEGER NOT NULL DEFAULT 1"),
                ("active_job_id", "TEXT"),
                ("active_job_ends_at", "REAL NOT NULL DEFAULT 0.0"),
            ]
            for col_name, col_def in u_migrations:
                if col_name not in u_cols:
                    await db.execute(f"ALTER TABLE users ADD COLUMN {col_name} {col_def}")

            cur_a_cols = await db.execute("PRAGMA table_info(auctions)")
            a_cols = {r[1] for r in await cur_a_cols.fetchall()}
            a_migrations = [
                ("min_price", "REAL NOT NULL DEFAULT 0.0"),
                ("created_at", "REAL NOT NULL DEFAULT 0.0"),
                ("bidding_starts_at", "REAL NOT NULL DEFAULT 0.0"),
                ("bidding_ends_at", "REAL NOT NULL DEFAULT 0.0"),
                ("last_bid_at", "REAL"),
                ("notified", "INTEGER NOT NULL DEFAULT 0"),
            ]
            for col_name, col_def in a_migrations:
                if col_name not in a_cols:
                    await db.execute(f"ALTER TABLE auctions ADD COLUMN {col_name} {col_def}")

            for bid in BUSINESSES.keys():
                await db.execute(
                    "INSERT OR IGNORE INTO biz_treasury (biz_id, treasury_rub) VALUES (?, 0.0)",
                    (bid,),
                )

            now = time.time()
            for bid, bcfg in BUSINESSES.items():
                if bcfg.get("limited"):
                    cur_lot = await db.execute(
                        """
                        SELECT auction_id FROM auctions
                        WHERE biz_id = ? AND status IN ('waiting_24h', 'bidding_30m', 'outbid_2m')
                        LIMIT 1
                        """,
                        (bid,),
                    )
                    if await cur_lot.fetchone() is None:
                        min_p = float(bcfg.get("min_auction_rub") or bcfg["price_rub"])
                        await db.execute(
                            """
                            INSERT INTO auctions (
                                seller_id, biz_id, biz_name, currency, min_price, start_price,
                                current_bid, highest_bidder_id, created_at, bidding_starts_at,
                                bidding_ends_at, last_bid_at, status, notified
                            ) VALUES (0, ?, ?, 'RUB', ?, ?, ?, NULL, ?, ?, ?, NULL, 'bidding_30m', 0)
                            """,
                            (
                                bid,
                                bcfg["name"],
                                min_p,
                                min_p,
                                min_p,
                                now,
                                now,
                                now + AUCTION_BID_WINDOW_SEC,
                            ),
                        )

            await db.commit()

    async def buy_storefront_business(self, user_id: int, biz_id: str) -> Tuple[bool, str]:
        if biz_id not in STOREFRONT_BIZ_IDS:
            return False, "Этот бизнес нельзя купить напрямую на витрине — он разыгрывается на аукционе."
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
                biz_map[biz_id] = int(biz_map.get(biz_id, 0)) + 1
                await db.execute(
                    "UPDATE users SET rub = ?, businesses_json = ? WHERE user_id = ?",
                    (round(rub_bal - price, 2), json.dumps(biz_map, ensure_ascii=False), user_id),
                )
                await db.commit()

        return True, f"{b['emoji']} Вы купили бизнес «<b>{b['name']}</b>»!"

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
                    if owners_count[bid] <= 0:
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
        xp_val = int(d.get("xp") or 0)
        d["level"] = calculate_level_from_xp(xp_val)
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

    async def start_job_process(self, user_id: int, job_id: str) -> Tuple[bool, str]:
        job = JOBS.get(job_id)
        if not job:
            return False, "Работа не найдена."

        async with self._lock:
            async with aiosqlite.connect(self.db_path) as db:
                db.row_factory = aiosqlite.Row
                cur = await db.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
                row = await cur.fetchone()
                if not row:
                    return False, "Игрок не найден."
                user = self._row_to_user(row)
                now = time.time()

                active_ends = float(user.get("active_job_ends_at") or 0.0)
                if user.get("active_job_id") and active_ends > now:
                    rem = max(1, int(active_ends - now))
                    return False, f"⏳ У вас уже идёт работа! Осталось <b>{rem} сек.</b>"

                lvl = int(user["level"])
                req_lvl = int(job["req_level"])
                if lvl < req_lvl:
                    return False, f"🔒 Нужен <b>{req_lvl} уровень</b> (у вас сейчас <b>{lvl} уровень</b>)."

                is_rookie = job.get("tier") == "rookie"
                stamina_field = "rookie_energy" if is_rookie else "main_energy"
                stamina_label = "выносливости новичков" if is_rookie else "выносливости основы"
                cur_stamina = int(user[stamina_field])
                need_stamina = int(job["energy"])

                if cur_stamina < need_stamina:
                    return False, f"⚡ Не хватает {stamina_label} (нужно <b>{need_stamina}</b>, у вас <b>{cur_stamina}</b>)."

                dur = float(job["duration_sec"])
                await db.execute(
                    """
                    UPDATE users
                    SET active_job_id = ?, active_job_ends_at = ?
                    WHERE user_id = ?
                    """,
                    (job_id, now + dur, user_id),
                )
                await db.commit()
        return True, ""

    async def complete_job_process(self, user_id: int, job_id: str) -> Tuple[bool, str]:
        job = JOBS.get(job_id)
        if not job:
            return False, "Работа не найдена."

        async with self._lock:
            async with aiosqlite.connect(self.db_path) as db:
                db.row_factory = aiosqlite.Row
                cur = await db.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
                row = await cur.fetchone()
                if not row:
                    return False, "Игрок не найден."
                user = self._row_to_user(row)
                now = time.time()

                is_rookie = job.get("tier") == "rookie"
                stamina_field = "rookie_energy" if is_rookie else "main_energy"
                cur_stamina = int(user[stamina_field])
                need_stamina = int(job["energy"])
                new_stamina = max(0, cur_stamina - need_stamina)
                new_spent = int(user["spent_energy"]) + need_stamina

                lvl_before = int(user["level"])
                pay_bonus_mult, xp_bonus_mult = get_bonus_multipliers_for_level(lvl_before)
                item_work_mult, _ = self.calculate_craft_item_boosts(user, job_id)
                rent_work_mult, _ = await self._get_rental_boosts_locked(db, user_id, job_id, now)
                house_work_mult = self.calculate_house_work_bonus(user)
                pass_pay_mult = 1.25 if user["has_pass"] else 1.0

                success = random.randint(1, 100) <= int(job["success_chance"])
                em = job["emoji"]

                if success:
                    base_roll = random.uniform(float(job["pay_min"]), float(job["pay_max"]))
                    pay = round(
                        base_roll * pay_bonus_mult * item_work_mult * rent_work_mult * house_work_mult * pass_pay_mult,
                        2,
                    )
                    xp_gain = max(1, int(round(float(job["xp_gain"]) * xp_bonus_mult)))
                    new_xp = int(user["xp"]) + xp_gain
                    new_lvl = calculate_level_from_xp(new_xp)

                    inv = dict(user["inventory"])
                    drops_pool = job.get("drops") or list(RESOURCES.keys())
                    drop_count = 2 if is_rookie else 1
                    dropped_items: List[str] = []
                    for _ in range(drop_count):
                        rid = random.choice(drops_pool)
                        inv[rid] = int(inv.get(rid, 0)) + 1
                        dropped_items.append(RESOURCES[rid]["name"])

                    await db.execute(
                        """
                        UPDATE users
                        SET rub = ?, xp = ?, level = ?,
                            rookie_energy = CASE WHEN ? = 'rookie_energy' THEN ? ELSE rookie_energy END,
                            main_energy = CASE WHEN ? = 'main_energy' THEN ? ELSE main_energy END,
                            spent_energy = ?,
                            active_job_id = NULL, active_job_ends_at = 0.0,
                            inventory_json = ?
                        WHERE user_id = ?
                        """,
                        (
                            round(float(user["rub"]) + pay, 2),
                            new_xp,
                            new_lvl,
                            stamina_field,
                            new_stamina,
                            stamina_field,
                            new_stamina,
                            new_spent,
                            json.dumps(inv, ensure_ascii=False),
                            user_id,
                        ),
                    )
                    await db.commit()

                    if not is_rookie:
                        await self.distribute_limited_biz_profit("job", pay, job_id=job_id)

                    lvl_up_line = f"\n🎉 <b>Новый уровень: {new_lvl}!</b>" if new_lvl > lvl_before else ""
                    drops_str = ", ".join(dropped_items)
                    msg = (
                        f"✅ <b>Готово!</b> {em} <b>{job['name']}</b>\n"
                        f"💵 Заработок: <b>+{pay:,.2f} ₽</b>\n"
                        f"✨ Опыт: <b>+{xp_gain} XP</b> (всего {new_xp} XP)\n"
                        f"📦 Ресурсы: <b>{drops_str}</b>{lvl_up_line}"
                    )
                else:
                    xp_gain = max(1, int(round(float(job["xp_gain"]) * 0.35 * xp_bonus_mult)))
                    new_xp = int(user["xp"]) + xp_gain
                    new_lvl = calculate_level_from_xp(new_xp)
                    await db.execute(
                        """
                        UPDATE users
                        SET xp = ?, level = ?,
                            rookie_energy = CASE WHEN ? = 'rookie_energy' THEN ? ELSE rookie_energy END,
                            main_energy = CASE WHEN ? = 'main_energy' THEN ? ELSE main_energy END,
                            spent_energy = ?,
                            active_job_id = NULL, active_job_ends_at = 0.0
                        WHERE user_id = ?
                        """,
                        (
                            new_xp,
                            new_lvl,
                            stamina_field,
                            new_stamina,
                            stamina_field,
                            new_stamina,
                            new_spent,
                            user_id,
                        ),
                    )
                    await db.commit()
                    lvl_up_line = f"\n🎉 <b>Новый уровень: {new_lvl}!</b>" if new_lvl > lvl_before else ""
                    msg = (
                        f"❌ <b>Неудачная попытка!</b> {em} <b>{job['name']}</b>\n"
                        f"Деньги не получены, но начислено <b>+{xp_gain} XP</b>.{lvl_up_line}"
                    )

        return True, msg

    async def _get_rental_boosts_locked(
        self, conn: aiosqlite.Connection, user_id: int, job_id: str, now: float
    ) -> Tuple[float, float]:
        work_mult = 1.0
        cd_mult = 1.0
        cur = await conn.execute(
            "SELECT item_id FROM rentals WHERE renter_id = ? AND status = 'active' AND ends_at > ?",
            (user_id, now),
        )
        for r in await cur.fetchall():
            w, c = self._item_boosts_for_job(r["item_id"], job_id)
            work_mult *= w
            cd_mult *= c
        return work_mult, cd_mult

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

    async def create_limited_business_auction(
        self, seller_id: int, biz_id: str, currency: str, min_price: float
    ) -> Tuple[bool, str]:
        biz = BUSINESSES.get(biz_id)
        if not biz or not biz.get("limited"):
            return False, "На аукцион можно выставлять только лимитированные бизнесы."
        currency = currency.upper()
        if currency not in ("RUB", "USD"):
            return False, "Валюта аукциона должна быть RUB или USD."
        if min_price <= 0:
            return False, "Минимальная ставка должна быть больше 0."

        user = await self.get_user(seller_id)
        if not user:
            return False, "Игрок не найден."
        biz_map = dict(user["businesses"])
        if int(biz_map.get(biz_id, 0)) < 1:
            return False, "У вас нет этого лимитированного бизнеса."

        biz_map[biz_id] = int(biz_map.get(biz_id, 0)) - 1
        if biz_map[biz_id] <= 0:
            biz_map.pop(biz_id, None)
        await self.save_user_fields(seller_id, {"businesses": biz_map})

        now = time.time()
        bid_start = now + AUCTION_WAIT_SEC
        bid_end = bid_start + AUCTION_BID_WINDOW_SEC

        async with self._lock:
            async with aiosqlite.connect(self.db_path) as db:
                await db.execute(
                    """
                    INSERT INTO auctions (
                        seller_id, biz_id, biz_name, currency, min_price, start_price, current_bid,
                        highest_bidder_id, created_at, bidding_starts_at, bidding_ends_at,
                        last_bid_at, status, notified
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, NULL, ?, ?, ?, NULL, 'waiting_24h', 0)
                    """,
                    (
                        seller_id, biz_id, biz["name"], currency, min_price, min_price, min_price,
                        now, bid_start, bid_end,
                    ),
                )
                await db.commit()
        return (
            True,
            f"🏛 Бизнес «<b>{biz['name']}</b>» поставлен на аукцион!\n"
            f"Минимальная ставка: <b>{min_price:,.2f} {currency}</b>.\n"
            f"Старт торгов через <b>24 часа</b> (окно <b>30 минут</b>).",
        )

    async def tick_auctions(self) -> List[Dict[str, Any]]:
        now = time.time()
        notifications: List[Dict[str, Any]] = []

        async with self._lock:
            async with aiosqlite.connect(self.db_path) as db:
                db.row_factory = aiosqlite.Row

                cur_wait = await db.execute(
                    "SELECT * FROM auctions WHERE status = 'waiting_24h' AND bidding_starts_at <= ?",
                    (now,),
                )
                for lot in await cur_wait.fetchall():
                    new_end = max(now + AUCTION_BID_WINDOW_SEC, float(lot["bidding_ends_at"] or 0.0))
                    await db.execute(
                        "UPDATE auctions SET status = 'bidding_30m', bidding_ends_at = ? WHERE auction_id = ?",
                        (new_end, lot["auction_id"]),
                    )
                    if int(lot["seller_id"]) > 0:
                        notifications.append({
                            "user_id": int(lot["seller_id"]),
                            "text": (
                                f"🔔 <b>Аукцион начался!</b>\n"
                                f"Прошло 24 часа — открыт приём ставок на «<b>{lot['biz_name']}</b>» (лот #{lot['auction_id']}) на <b>30 минут</b>."
                            ),
                        })

                cur_act = await db.execute(
                    "SELECT * FROM auctions WHERE status IN ('bidding_30m', 'outbid_2m')"
                )
                for lot in await cur_act.fetchall():
                    aid = int(lot["auction_id"])
                    seller_id = int(lot["seller_id"])
                    biz_id = lot["biz_id"]
                    biz_name = lot["biz_name"]
                    curr = lot["currency"]
                    curr_sym = "₽" if curr == "RUB" else "$"
                    bal_field = "rub" if curr == "RUB" else "usd"
                    winner_id = lot["highest_bidder_id"]
                    bid_val = float(lot["current_bid"])
                    min_price = float(lot["min_price"] or lot["start_price"] or 0.0)
                    last_bid_at = lot["last_bid_at"]
                    bid_end = float(lot["bidding_ends_at"] or 0.0)

                    if winner_id is not None and last_bid_at is not None:
                        if now - float(last_bid_at) >= AUCTION_OUTBID_WINDOW_SEC:
                            cur_w = await db.execute("SELECT businesses_json FROM users WHERE user_id = ?", (winner_id,))
                            w_row = await cur_w.fetchone()
                            if w_row:
                                w_biz = json.loads(w_row["businesses_json"] or "{}")
                                w_biz[biz_id] = min(int(BUSINESSES[biz_id].get("max_per_user") or 1), int(w_biz.get(biz_id, 0)) + 1)
                                await db.execute(
                                    "UPDATE users SET businesses_json = ? WHERE user_id = ?",
                                    (json.dumps(w_biz, ensure_ascii=False), winner_id),
                                )
                            if seller_id > 0:
                                await db.execute(
                                    f"UPDATE users SET {bal_field} = {bal_field} + ? WHERE user_id = ?",
                                    (bid_val, seller_id),
                                )
                            await db.execute("UPDATE auctions SET status = 'sold', notified = 1 WHERE auction_id = ?", (aid,))

                            notifications.append({
                                "user_id": int(winner_id),
                                "text": (
                                    f"🏆 <b>Вы выиграли аукцион!</b>\n"
                                    f"Бизнес «<b>{biz_name}</b>» (лот #{aid}) перешёл к вам за <b>{bid_val:,.2f} {curr_sym}</b>."
                                ),
                            })
                            if seller_id > 0:
                                notifications.append({
                                    "user_id": seller_id,
                                    "text": (
                                        f"💵 <b>Ваш бизнес продан на аукционе!</b>\n"
                                        f"Лот #{aid} («<b>{biz_name}</b>») выкуплен за <b>{bid_val:,.2f} {curr_sym}</b>."
                                    ),
                                })
                    else:
                        if now >= bid_end:
                            if seller_id > 0:
                                cur_s = await db.execute("SELECT businesses_json FROM users WHERE user_id = ?", (seller_id,))
                                s_row = await cur_s.fetchone()
                                if s_row:
                                    s_biz = json.loads(s_row["businesses_json"] or "{}")
                                    s_biz[biz_id] = min(int(BUSINESSES[biz_id].get("max_per_user") or 1), int(s_biz.get(biz_id, 0)) + 1)
                                    await db.execute(
                                        "UPDATE users SET businesses_json = ? WHERE user_id = ?",
                                        (json.dumps(s_biz, ensure_ascii=False), seller_id),
                                    )
                                await db.execute(
                                    "UPDATE auctions SET status = 'returned_no_bids', notified = 1 WHERE auction_id = ?",
                                    (aid,),
                                )
                                notifications.append({
                                    "user_id": seller_id,
                                    "text": (
                                        f"↩️ <b>Никто не поставил минимальную ставку ({min_price:,.2f} {curr_sym}) за 30 минут.</b>\n"
                                        f"Бизнес «<b>{biz_name}</b>» возвращён в ваши бизнесы — можете выставить его снова сразу же!"
                                    ),
                                })
                            else:
                                await db.execute(
                                    "UPDATE auctions SET bidding_starts_at = ?, bidding_ends_at = ? WHERE auction_id = ?",
                                    (now, now + AUCTION_BID_WINDOW_SEC, aid),
                                )

                await db.commit()

        return notifications

    async def place_auction_bid(self, bidder_id: int, auction_id: int, bid_amount: float) -> Tuple[bool, str, Optional[int]]:
        await self.tick_auctions()
        now = time.time()

        async with self._lock:
            async with aiosqlite.connect(self.db_path) as db:
                db.row_factory = aiosqlite.Row
                cur = await db.execute("SELECT * FROM auctions WHERE auction_id = ?", (auction_id,))
                auc = await cur.fetchone()
                if not auc:
                    return False, "Аукцион не найден.", None

                status = auc["status"]
                if status == "waiting_24h":
                    rem = max(0.0, float(auc["bidding_starts_at"]) - now)
                    return False, f"⏳ Ставки ещё не открыты! До старта торгов осталось <b>{int(rem//3600)}ч {int((rem%3600)//60)}м</b>.", None
                if status not in ("bidding_30m", "outbid_2m"):
                    return False, "Этот аукцион уже завершён.", None

                if status == "bidding_30m" and now > float(auc["bidding_ends_at"]):
                    return False, "Время приёма ставок (30 минут) уже вышло.", None

                if status == "outbid_2m" and auc["last_bid_at"] is not None:
                    if now - float(auc["last_bid_at"]) > AUCTION_OUTBID_WINDOW_SEC:
                        return False, "Время на перебив ставки (2 минуты) уже вышло.", None

                if int(auc["seller_id"]) == bidder_id:
                    return False, "Нельзя ставить на свой лот.", None
                if bid_amount <= 0:
                    return False, "Ставка должна быть больше 0.", None

                cur_u = await db.execute("SELECT * FROM users WHERE user_id = ?", (bidder_id,))
                u_row = await cur_u.fetchone()
                if not u_row:
                    return False, "Игрок не найден.", None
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
                        alt_usd_needed = round(bid_amount / RUB_PER_USD, 2)
                        if user_usd >= alt_usd_needed:
                            effective_bid = bid_amount
                            pay_currency = "USD_CONVERTED"
                        else:
                            return False, f"Недостаточно средств (нужно {bid_amount:,.2f} ₽ или {alt_usd_needed:,.2f} $).", None
                    else:
                        alt_rub_needed = round(bid_amount * RUB_PER_USD, 2)
                        if user_rub >= alt_rub_needed:
                            effective_bid = bid_amount
                            pay_currency = "RUB_CONVERTED"
                        else:
                            return False, f"Недостаточно средств (нужно {bid_amount:,.2f} $ или {alt_rub_needed:,.2f} ₽).", None

                min_req = float(auc["min_price"] or auc["start_price"] or 0.0)
                cur_highest = float(auc["current_bid"])
                has_prev_bid = auc["highest_bidder_id"] is not None
                if has_prev_bid and effective_bid <= cur_highest:
                    return False, f"Ставка должна быть выше текущей ({cur_highest:,.2f} {curr_label}).", None
                if not has_prev_bid and effective_bid < min_req:
                    return False, f"Минимальная ставка для этого лота: <b>{min_req:,.2f} {curr_label}</b>.", None

                prev_bidder_id = auc["highest_bidder_id"]
                if prev_bidder_id and int(prev_bidder_id) != bidder_id:
                    await db.execute(
                        f"UPDATE users SET {bal_field} = {bal_field} + ? WHERE user_id = ?",
                        (cur_highest, int(prev_bidder_id)),
                    )

                if pay_currency == curr:
                    await db.execute(
                        f"UPDATE users SET {bal_field} = {bal_field} - ? WHERE user_id = ?",
                        (effective_bid, bidder_id),
                    )
                elif pay_currency == "USD_CONVERTED":
                    usd_spent = round(effective_bid / RUB_PER_USD, 2)
                    await db.execute("UPDATE users SET usd = usd - ? WHERE user_id = ?", (usd_spent, bidder_id))
                elif pay_currency == "RUB_CONVERTED":
                    rub_spent = round(effective_bid * RUB_PER_USD, 2)
                    await db.execute("UPDATE users SET rub = rub - ? WHERE user_id = ?", (rub_spent, bidder_id))

                await db.execute(
                    """
                    UPDATE auctions
                    SET current_bid = ?, highest_bidder_id = ?, last_bid_at = ?, status = 'outbid_2m'
                    WHERE auction_id = ?
                    """,
                    (effective_bid, bidder_id, now, auction_id),
                )
                await db.commit()

        return (
            True,
            f"✅ Ставка <b>{effective_bid:,.2f} {curr_label}</b> принята! Если в течение <b>2 минут</b> никто не перебьёт — лот ваш.",
            int(auc["seller_id"]),
        )

    async def create_dice_room(self, creator_id: int, bet_rub: float, max_seats: int) -> Tuple[bool, str, Optional[int]]:
        if bet_rub <= 0:
            return False, "Ставка должна быть больше 0.", None
        if max_seats < 2 or max_seats > 5:
            return False, "Количество мест в комнате должно быть от 2 до 5.", None

        async with self._lock:
            async with aiosqlite.connect(self.db_path) as db:
                db.row_factory = aiosqlite.Row
                cur = await db.execute("SELECT rub FROM users WHERE user_id = ?", (creator_id,))
                row = await cur.fetchone()
                if not row or float(row["rub"]) < bet_rub:
                    return False, "❌ Недостаточно рублей для создания комнаты с такой ставкой.", None

                players = [creator_id]
                await db.execute("UPDATE users SET rub = rub - ? WHERE user_id = ?", (bet_rub, creator_id))
                cur_ins = await db.execute(
                    """
                    INSERT INTO dice_rooms (creator_id, bet_rub, max_seats, players_json, status, created_at)
                    VALUES (?, ?, ?, ?, 'open', ?)
                    """,
                    (creator_id, bet_rub, max_seats, json.dumps(players), time.time()),
                )
                room_id = cur_ins.lastrowid
                await db.commit()
        return True, f"🎲 Комната #{room_id} создана! Ставка: <b>{bet_rub:,.2f} ₽</b>, мест: <b>1/{max_seats}</b>.", room_id

    async def join_dice_room(self, user_id: int, room_id: int) -> Tuple[bool, str]:
        async with self._lock:
            async with aiosqlite.connect(self.db_path) as db:
                db.row_factory = aiosqlite.Row
                cur = await db.execute("SELECT * FROM dice_rooms WHERE room_id = ? AND status = 'open'", (room_id,))
                room = await cur.fetchone()
                if not room:
                    return False, "Комната закрыта или не найдена."

                players: List[int] = json.loads(room["players_json"] or "[]")
                if user_id in players:
                    return False, "Вы уже в этой комнате."
                if len(players) >= int(room["max_seats"]):
                    return False, "Все места в комнате уже заняты."

                bet_rub = float(room["bet_rub"])
                cur_u = await db.execute("SELECT rub FROM users WHERE user_id = ?", (user_id,))
                u_row = await cur_u.fetchone()
                if not u_row or float(u_row["rub"]) < bet_rub:
                    return False, f"❌ Недостаточно рублей (нужно {bet_rub:,.2f} ₽)."

                players.append(user_id)
                await db.execute("UPDATE users SET rub = rub - ? WHERE user_id = ?", (bet_rub, user_id))
                await db.execute(
                    "UPDATE dice_rooms SET players_json = ? WHERE room_id = ?",
                    (json.dumps(players), room_id),
                )
                await db.commit()
        return True, f"✅ Вы вошли в комнату #{room_id} ({len(players)}/{room['max_seats']} игроков)."

    async def finish_dice_room(self, room_id: int, requester_id: Optional[int] = None) -> Tuple[bool, str, List[int]]:
        async with self._lock:
            async with aiosqlite.connect(self.db_path) as db:
                db.row_factory = aiosqlite.Row
                cur = await db.execute("SELECT * FROM dice_rooms WHERE room_id = ? AND status = 'open'", (room_id,))
                room = await cur.fetchone()
                if not room:
                    return False, "Комната уже завершена или не найдена.", []

                if requester_id is not None and int(room["creator_id"]) != int(requester_id):
                    return False, "Запустить игру может только создатель комнаты.", []

                players: List[int] = json.loads(room["players_json"] or "[]")
                if len(players) < 2:
                    return False, "Для старта нужно минимум 2 живых игрока.", []

                bet_rub = float(room["bet_rub"])
                pot = round(bet_rub * len(players), 2)

                rolls: Dict[int, int] = {pid: random.randint(1, 6) for pid in players}
                max_roll = max(rolls.values())
                winners = [pid for pid, val in rolls.items() if val == max_roll]
                prize_each = round(pot / len(winners), 2)

                for wid in winners:
                    await db.execute("UPDATE users SET rub = rub + ? WHERE user_id = ?", (prize_each, wid))

                await db.execute("UPDATE dice_rooms SET status = 'finished' WHERE room_id = ?", (room_id,))
                await db.commit()

        lines = [f"🎲 <b>Кости онлайн — Комната #{room_id} завершена!</b>", f"Банк: <b>{pot:,.2f} ₽</b>\n"]
        for pid, val in rolls.items():
            mark = " 🏆" if pid in winners else ""
            lines.append(f"• Игрок <code>{pid}</code> выбросил: <b>{val}</b>{mark}")
        lines.append(f"\nПобедитель(и) получают по <b>{prize_each:,.2f} ₽</b>!")

        for _ in players:
            await self.distribute_limited_biz_profit("casino", bet_rub)

        return True, "\n".join(lines), players
