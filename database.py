import json
import os
import random
import time
from typing import Any, Dict, List, Optional, Tuple

import asyncpg

# ==================== ОСНОВНЫЕ НАСТРОЙКИ ЭКОНОМИКИ ====================

RUB_PER_USD: float = 100.0
START_RUB: float = 10_000.0
START_USD: float = 0.0
START_BANK_RUB: float = 0.0

START_HP: int = 100
MAX_HP: int = 100
START_ENERGY: int = 100
MAX_ENERGY: int = 100
START_STAMINA: int = 100
MAX_STAMINA: int = 100

ENERGY_REGEN_SEC: int = 60
STAMINA_REGEN_SEC: int = 60

LIMITED_BIZ_DURATION_SEC: int = 14 * 86400
LIMITED_BIZ_COOLDOWN_SEC: int = 21 * 86400
LIMITED_BIZ_AUCTION_REFUND_RATE: float = 0.50

MAX_LEVEL: int = 20
LEVEL_XP_THRESHOLDS: Dict[int, int] = {
    1: 0,
    2: 120,
    3: 280,
    4: 500,
    5: 800,
    6: 1_200,
    7: 1_700,
    8: 2_300,
    9: 3_000,
    10: 3_800,
    11: 4_700,
    12: 5_700,
    13: 6_800,
    14: 8_000,
    15: 9_400,
    16: 11_000,
    17: 13_000,
    18: 15_500,
    19: 19_000,
    20: 23_000,
}

BANK_INTEREST_RATE: float = 0.10
BANK_PERIOD_SEC: int = 12 * 3600
BANK_DEPOSIT_FEE: float = 0.02
BANK_WITHDRAW_FEE: float = 0.03

PITY_GUARANTEE_EVERY: int = 20
ELITE_CASE_PRICE_USD: float = 50.0
MYTHIC_SHOP_PRICE_USD: float = 150.0
MONTH_PASS_PRICE_USD: float = 15.0
MONTH_PASS_DURATION_SEC: int = 30 * 86400

CRAFT_NOTHING_CHANCE_PCT: float = 20.0
CRAFT_PASS_NOTHING_CHANCE_PCT: float = 10.0
MYTHIC_DROP_CHANCE_PCT: float = 0.25
LEGENDARY_DROP_CHANCE_PCT: float = 1.00

RARITIES_ORDER: List[str] = [
    "Обычный",
    "Необычный",
    "Редкий",
    "Эпический",
    "Легендарный",
    "Мифический",
]

RARITY_EFFECTS: Dict[str, Dict[str, Any]] = {
    "Обычный": {"pay_mult": 1.05, "cd_mult": 0.95, "desc": "+5% к ЗП, -5% КД"},
    "Необычный": {"pay_mult": 1.12, "cd_mult": 0.90, "desc": "+12% к ЗП, -10% КД"},
    "Редкий": {"pay_mult": 1.22, "cd_mult": 0.82, "desc": "+22% к ЗП, -18% КД"},
    "Эпический": {"pay_mult": 1.35, "cd_mult": 0.72, "desc": "+35% к ЗП, -28% КД"},
    "Легендарный": {"pay_mult": 1.55, "cd_mult": 0.55, "desc": "+55% к ЗП, -45% КД"},
    "Мифический": {"pay_mult": 2.00, "cd_mult": 0.00, "desc": "x2 к ЗП и 0 сек. КД"},
}

CRAFT_SALVAGE_SHARDS: Dict[str, int] = {
    "Обычный": 5,
    "Необычный": 12,
    "Редкий": 25,
    "Эпический": 50,
    "Легендарный": 100,
    "Мифический": 200,
}

MARKET_FEE_RATE: float = 0.05
MARKET_MAX_LOTS: int = 10
RENTAL_MIN_HOURS: int = 1
RENTAL_MAX_HOURS: int = 72
AUCTION_DURATION_SEC: int = 48 * 3600
AUCTION_MIN_OUTBID_MULT: float = 1.10

MAX_REGULAR_BIZ_PER_USER: int = 3
MAX_BIZ_UPGRADE_LEVEL: int = 5
MAX_ASSET_UPGRADE_LEVEL: int = 5
MAX_HOUSES_TOTAL: int = 10

MAIN_MENU_LAYOUT: List[List[str]] = [
    ["👤 Профиль", "💼 Работы", "🔨 Крафт"],
    ["🛒 Магазин", "🛍 Маркет", "🏛 Аукцион"],
    ["🏢 Бизнесы", "🎰 Казино", "🏦 Банк"],
    ["🏆 Рейтинги", "📖 Гайды"],
]

# ==================== РЕСУРСЫ И ПРОФЕССИИ ====================

RESOURCES: Dict[str, Dict[str, Any]] = {
    "res_wood": {"name": "Древесина", "sell_rub": 120.0},
    "res_ore": {"name": "Руда", "sell_rub": 180.0},
    "res_cloth": {"name": "Ткань", "sell_rub": 140.0},
    "res_parts": {"name": "Детали", "sell_rub": 260.0},
    "res_chem": {"name": "Реактивы", "sell_rub": 320.0},
    "res_crystal": {"name": "Кристаллы", "sell_rub": 650.0},
}

BASIC_JOB_IDS: List[str] = ["job_mine", "job_factory", "job_farm"]
ADVANCED_JOB_IDS: List[str] = [
    "job_builder",
    "job_mechanic",
    "job_seeker",
    "job_collector",
    "job_dealer",
    "job_hacker",
]

CRAFTABLE_JOBS: Dict[str, str] = {
    "job_mine": "Шахта",
    "job_factory": "Завод",
    "job_farm": "Ферма",
    "job_builder": "Строитель",
    "job_mechanic": "Механик",
    "job_seeker": "Тайнопоищик",
    "job_collector": "Инкассатор",
    "job_dealer": "Дилер",
    "job_hacker": "Хакер",
}

JOB_EMOJI: Dict[str, str] = {
    "job_mine": "⛏",
    "job_factory": "🏭",
    "job_farm": "🌾",
    "job_builder": "🏗",
    "job_mechanic": "🔧",
    "job_seeker": "🕵️",
    "job_collector": "🛡",
    "job_dealer": "💼",
    "job_hacker": "💻",
}

CRAFT_GRID_PATTERN: List[int] = [3, 3, 3]

JOB_CRAFT_RECIPES: Dict[str, Dict[str, int]] = {
    "job_mine": {"res_ore": 4, "res_wood": 2},
    "job_factory": {"res_parts": 4, "res_ore": 2},
    "job_farm": {"res_cloth": 3, "res_wood": 2},
    "job_builder": {"res_wood": 5, "res_ore": 3},
    "job_mechanic": {"res_parts": 4, "res_chem": 2},
    "job_seeker": {"res_cloth": 2, "res_crystal": 1},
    "job_collector": {"res_parts": 3, "res_cloth": 2},
    "job_dealer": {"res_chem": 3, "res_crystal": 1},
    "job_hacker": {"res_parts": 5, "res_chem": 3, "res_crystal": 2},
}

JOB_CRAFT_NAMES: Dict[str, Dict[str, str]] = {
    jid: {
        "Обычный": f"Инструмент {name} (I)",
        "Необычный": f"Усиленный набор {name} (II)",
        "Редкий": f"Мастерский комплект {name} (III)",
        "Эпический": f"Профи-снаряжение {name} (IV)",
        "Легендарный": f"Реликвия {name} (V)",
        "Мифический": f"Абсолют {name} (Mythic)",
    }
    for jid, name in CRAFTABLE_JOBS.items()
}

JOB_CRAFT_SELL_RUB: Dict[str, float] = {
    "Обычный": 1_500.0,
    "Необычный": 3_500.0,
    "Редкий": 8_000.0,
    "Эпический": 18_000.0,
    "Легендарный": 45_000.0,
    "Мифический": 120_000.0,
}


def make_job_craft_id(job_id: str, rarity: str) -> str:
    idx = RARITIES_ORDER.index(rarity) + 1 if rarity in RARITIES_ORDER else 1
    return f"craft_{job_id}_r{idx}"


def get_craft_chances_pct(has_pass: bool = False) -> Dict[str, float]:
    nothing_pct = CRAFT_PASS_NOTHING_CHANCE_PCT if has_pass else CRAFT_NOTHING_CHANCE_PCT
    mythic_pct = MYTHIC_DROP_CHANCE_PCT
    legendary_pct = LEGENDARY_DROP_CHANCE_PCT
    rem_pct = max(0.0, 100.0 - nothing_pct - mythic_pct - legendary_pct)
    return {
        "Ничего": round(nothing_pct, 2),
        "Обычный": round(rem_pct * 0.45, 2),
        "Необычный": round(rem_pct * 0.30, 2),
        "Редкий": round(rem_pct * 0.17, 2),
        "Эпический": round(rem_pct * 0.08, 2),
        "Легендарный": round(legendary_pct, 2),
        "Мифический": round(mythic_pct, 2),
    }


def roll_craft_rarity(has_pass: bool = False) -> Optional[str]:
    nothing_chance = CRAFT_PASS_NOTHING_CHANCE_PCT if has_pass else CRAFT_NOTHING_CHANCE_PCT
    roll = random.uniform(0.0, 100.0)
    if roll < nothing_chance:
        return None
    if roll < nothing_chance + MYTHIC_DROP_CHANCE_PCT:
        return "Мифический"
    if roll < nothing_chance + MYTHIC_DROP_CHANCE_PCT + LEGENDARY_DROP_CHANCE_PCT:
        return "Легендарный"
    rem_pool = ["Обычный", "Необычный", "Редкий", "Эпический"]
    weights = [45.0, 30.0, 17.0, 8.0]
    return random.choices(rem_pool, weights=weights, k=1)[0]


JOBS: Dict[str, Dict[str, Any]] = {
    "job_mine": {
        "name": "Шахта",
        "emoji": "⛏",
        "tier": "basic",
        "req_level": 1,
        "duration_sec": 12.0,
        "pay_min": 1_000,
        "pay_max": 1_700,
        "energy": 10,
        "hp_loss": 3,
        "xp_gain": 40,
        "success_chance": 93.0,
        "drop_res": "res_ore",
        "drop_chance": 40.0,
        "desc": "Добыча руды и стройматериалов в забое.",
    },
    "job_factory": {
        "name": "Завод",
        "emoji": "🏭",
        "tier": "basic",
        "req_level": 2,
        "duration_sec": 18.0,
        "pay_min": 1_600,
        "pay_max": 2_600,
        "energy": 15,
        "hp_loss": 5,
        "xp_gain": 60,
        "success_chance": 90.0,
        "drop_res": "res_parts",
        "drop_chance": 38.0,
        "desc": "Сборка деталей и промышленная обработка.",
    },
    "job_farm": {
        "name": "Ферма",
        "emoji": "🌾",
        "tier": "basic",
        "req_level": 3,
        "duration_sec": 22.0,
        "pay_min": 2_200,
        "pay_max": 3_500,
        "energy": 18,
        "hp_loss": 4,
        "xp_gain": 80,
        "success_chance": 92.0,
        "drop_res": "res_cloth",
        "drop_chance": 42.0,
        "desc": "Выращивание культур, сырьё и текстиль.",
    },
    "job_builder": {
        "name": "Строитель",
        "emoji": "🏗",
        "tier": "advanced",
        "req_level": 4,
        "duration_sec": 24.0,
        "pay_min": 3_200,
        "pay_max": 4_900,
        "energy": 18,
        "hp_loss": 7,
        "xp_gain": 105,
        "success_chance": 88.0,
        "drop_res": "res_wood",
        "drop_chance": 40.0,
        "desc": "Возведение объектов и работа на стройплощадках.",
    },
    "job_mechanic": {
        "name": "Механик",
        "emoji": "🔧",
        "tier": "advanced",
        "req_level": 5,
        "duration_sec": 25.0,
        "pay_min": 4_200,
        "pay_max": 6_400,
        "energy": 20,
        "hp_loss": 6,
        "xp_gain": 125,
        "success_chance": 88.0,
        "drop_res": "res_parts",
        "drop_chance": 38.0,
        "desc": "Тюнинг, диагностика и ремонт сложной техники.",
    },
    "job_seeker": {
        "name": "Тайнопоищик",
        "emoji": "🕵️",
        "tier": "advanced",
        "req_level": 7,
        "duration_sec": 30.0,
        "pay_min": 6_000,
        "pay_max": 9_000,
        "energy": 22,
        "hp_loss": 8,
        "xp_gain": 160,
        "success_chance": 85.0,
        "drop_res": "res_crystal",
        "drop_chance": 26.0,
        "desc": "Поиск редких находок, тайников и кристаллов.",
    },
    "job_collector": {
        "name": "Инкассатор",
        "emoji": "🛡",
        "tier": "advanced",
        "req_level": 9,
        "duration_sec": 32.0,
        "pay_min": 8_200,
        "pay_max": 12_200,
        "energy": 24,
        "hp_loss": 9,
        "xp_gain": 195,
        "success_chance": 85.0,
        "drop_res": "res_cloth",
        "drop_chance": 32.0,
        "desc": "Перевозка ценностей и охрана маршрутов.",
    },
    "job_dealer": {
        "name": "Дилер",
        "emoji": "💼",
        "tier": "advanced",
        "req_level": 12,
        "duration_sec": 36.0,
        "pay_min": 11_500,
        "pay_max": 16_800,
        "energy": 26,
        "hp_loss": 8,
        "xp_gain": 245,
        "success_chance": 84.0,
        "drop_res": "res_chem",
        "drop_chance": 36.0,
        "desc": "Крупные сделки и поставки редких составов.",
    },
    "job_hacker": {
        "name": "Хакер",
        "emoji": "💻",
        "tier": "advanced",
        "req_level": 15,
        "duration_sec": 42.0,
        "pay_min": 16_000,
        "pay_max": 24_000,
        "energy": 28,
        "hp_loss": 6,
        "xp_gain": 320,
        "success_chance": 82.0,
        "drop_res": "res_crystal",
        "drop_chance": 34.0,
        "desc": "Взлом защищённых узлов и цифровые контракты.",
    },
}

# ==================== АВТО И НЕДВИЖИМОСТЬ ====================

CARS: Dict[str, Dict[str, Any]] = {
    "car_lada_2107": {
        "name": "LADA 2107 Классика",
        "tier": "common",
        "price_rub": 25_000.0,
        "work_bonus_pct": 4.0,
        "cups": 15,
        "salvage_rub": 12_000.0,
        "shards": 10,
        "desc": "Надёжный старт для городских поездок.",
    },
    "car_solaris": {
        "name": "Hyundai Solaris",
        "tier": "common",
        "price_rub": 45_000.0,
        "work_bonus_pct": 7.0,
        "cups": 25,
        "salvage_rub": 22_000.0,
        "shards": 15,
        "desc": "Практичный седан с умеренным расходом.",
    },
    "car_camry": {
        "name": "Toyota Camry 3.5",
        "tier": "rare",
        "price_rub": 120_000.0,
        "work_bonus_pct": 14.0,
        "cups": 55,
        "salvage_rub": 60_000.0,
        "shards": 35,
        "desc": "Комфортный бизнес-седан с высокой динамикой.",
    },
    "car_m5_f90": {
        "name": "BMW M5 Competition",
        "tier": "rare",
        "price_rub": 210_000.0,
        "work_bonus_pct": 20.0,
        "cups": 85,
        "salvage_rub": 105_000.0,
        "shards": 55,
        "desc": "Полноприводный спорт-седан с мощным V8.",
    },
    "car_porsche_911": {
        "name": "Porsche 911 Turbo S",
        "tier": "elite",
        "price_rub": 480_000.0,
        "work_bonus_pct": 32.0,
        "cups": 150,
        "salvage_rub": 240_000.0,
        "shards": 110,
        "desc": "Легендарный спорткар для вершины рейтинга.",
    },
    "car_bugatti_chiron": {
        "name": "Bugatti Chiron",
        "tier": "elite",
        "price_rub": 950_000.0,
        "work_bonus_pct": 45.0,
        "cups": 240,
        "salvage_rub": 475_000.0,
        "shards": 180,
        "desc": "Гиперкар элитного класса с максимальным статусом.",
    },
}

HOUSES: Dict[str, Dict[str, Any]] = {
    "house_studio": {
        "class_name": "Студия на окраине",
        "tier": "common",
        "price_rub": 35_000.0,
        "work_bonus_pct": 5.0,
        "cups": 20,
        "salvage_rub": 17_500.0,
        "shards": 12,
        "desc": "Компактное жильё для старта.",
    },
    "house_flat_2": {
        "class_name": "2-комнатная квартира",
        "tier": "common",
        "price_rub": 70_000.0,
        "work_bonus_pct": 9.0,
        "cups": 35,
        "salvage_rub": 35_000.0,
        "shards": 20,
        "desc": "Уютная квартира в спальном районе.",
    },
    "house_townhouse": {
        "class_name": "Таунхаус в центре",
        "tier": "rare",
        "price_rub": 165_000.0,
        "work_bonus_pct": 16.0,
        "cups": 70,
        "salvage_rub": 82_500.0,
        "shards": 45,
        "desc": "Двухуровневое жильё с личным паркингом.",
    },
    "house_cottage": {
        "class_name": "Загородный коттедж",
        "tier": "rare",
        "price_rub": 290_000.0,
        "work_bonus_pct": 24.0,
        "cups": 110,
        "salvage_rub": 145_000.0,
        "shards": 75,
        "desc": "Просторный дом на закрытой территории.",
    },
    "house_villa": {
        "class_name": "Вилла у залива",
        "tier": "elite",
        "price_rub": 620_000.0,
        "work_bonus_pct": 36.0,
        "cups": 180,
        "salvage_rub": 310_000.0,
        "shards": 135,
        "desc": "Элитная резиденция с бассейном и видом на воду.",
    },
    "house_penthouse": {
        "class_name": "Небесный пентхаус",
        "tier": "elite",
        "price_rub": 1_100_000.0,
        "work_bonus_pct": 50.0,
        "cups": 280,
        "salvage_rub": 550_000.0,
        "shards": 220,
        "desc": "Верхний этаж небоскрёба с панорамой города.",
    },
}

# ==================== КЕЙСЫ И МАГАЗИН ====================

CASES: Dict[str, Dict[str, Any]] = {
    "case_auto": {
        "name": "Автокейс",
        "emoji": "🚗",
        "kind": "auto",
        "currency": "RUB",
        "price": 15_000.0,
        "desc": "Выпадают автомобили (обычные, редкие, элитные). Гарант каждый 20-й кейс.",
    },
    "case_house": {
        "name": "Жилищный кейс",
        "emoji": "🏠",
        "kind": "house",
        "currency": "RUB",
        "price": 20_000.0,
        "desc": "Выпадает недвижимость (обычная, редкая, элитная). Гарант каждый 20-й кейс.",
    },
    "case_elite": {
        "name": "Элитный кейс",
        "emoji": "💎",
        "kind": "elite",
        "currency": "USD",
        "price": ELITE_CASE_PRICE_USD,
        "desc": "Только редкие и элитные авто или недвижимость за $.",
    },
}

SHOP_CRAFT_ITEMS: Dict[str, Dict[str, Any]] = {
    make_job_craft_id(jid, "Мифический"): {
        "name": JOB_CRAFT_NAMES[jid]["Мифический"],
        "emoji": JOB_EMOJI.get(jid, "✨"),
        "job_id": jid,
        "rarity": "Мифический",
        "price_usd": MYTHIC_SHOP_PRICE_USD,
        "sell_rub": JOB_CRAFT_SELL_RUB["Мифический"],
    }
    for jid in CRAFTABLE_JOBS
}

SHOP_ITEMS: Dict[str, Dict[str, Any]] = {
    "case_auto": {
        "name": "Автокейс",
        "emoji": "🚗",
        "category": "case",
        "currency": "RUB",
        "price": 15_000.0,
        "desc": "Кейс с автомобилями (гарант на 20-й).",
    },
    "case_house": {
        "name": "Жилищный кейс",
        "emoji": "🏠",
        "category": "case",
        "currency": "RUB",
        "price": 20_000.0,
        "desc": "Кейс с недвижимостью (гарант на 20-й).",
    },
    "case_elite": {
        "name": "Элитный кейс",
        "emoji": "💎",
        "category": "case",
        "currency": "USD",
        "price": ELITE_CASE_PRICE_USD,
        "desc": "Премиум-кейс за $ (редкое и элитное).",
    },
    "med_small": {
        "name": "Малая аптечка",
        "emoji": "🩹",
        "category": "med",
        "currency": "RUB",
        "price": 1_200.0,
        "hp_restore": 35,
        "desc": "Восстанавливает +35 HP.",
    },
    "med_large": {
        "name": "Большая аптечка",
        "emoji": "🩺",
        "category": "med",
        "currency": "RUB",
        "price": 2_800.0,
        "hp_restore": 100,
        "desc": "Полностью восстанавливает HP (+100 HP).",
    },
    "boost_energy": {
        "name": "Энергетик Pro",
        "emoji": "⚡️",
        "category": "boost",
        "currency": "RUB",
        "price": 2_000.0,
        "energy_restore": 50,
        "desc": "Восстанавливает +50 ⚡️ энергии.",
    },
    "boost_stamina": {
        "name": "Изотоник Max",
        "emoji": "💧",
        "category": "boost",
        "currency": "RUB",
        "price": 2_500.0,
        "stamina_restore": 50,
        "desc": "Восстанавливает +50 💧 выносливости.",
    },
    "cd_boost_1": {
        "name": "Турбо-чип КД (x0.5)",
        "emoji": "⏩",
        "category": "cd",
        "currency": "RUB",
        "price": 4_500.0,
        "cd_mult": 0.5,
        "cd_charges": 3,
        "desc": "Сокращает КД смен в 2 раза на ближайшие 3 смены.",
    },
    "cd_boost_3": {
        "name": "Гипер-чип КД (x0.25)",
        "emoji": "🚀",
        "category": "cd",
        "currency": "RUB",
        "price": 9_500.0,
        "cd_mult": 0.25,
        "cd_charges": 5,
        "desc": "Сокращает КД смен в 4 раза на ближайшие 5 смен.",
    },
    "pack_starter": {
        "name": "Стартовый крафт-пак",
        "emoji": "🧰",
        "category": "pack",
        "currency": "RUB",
        "price": 4_000.0,
        "resources": {"res_wood": 4, "res_ore": 4, "res_cloth": 4},
        "desc": "Набор базовых ресурсов для крафта.",
    },
    "pack_master": {
        "name": "Набор мастера",
        "emoji": "📦",
        "category": "pack",
        "currency": "RUB",
        "price": 11_000.0,
        "resources": {"res_parts": 4, "res_chem": 4, "res_crystal": 2},
        "desc": "Продвинутые материалы и кристаллы.",
    },
}

# ==================== БИЗНЕСЫ ====================

BUSINESSES: Dict[str, Dict[str, Any]] = {
    "biz_kiosk": {
        "name": "Уличный ларёк",
        "emoji": "🏪",
        "limited": False,
        "auction_only": False,
        "price_rub": 45_000.0,
        "income_per_hr": 1_800.0,
        "desc": "Стабильный локальный бизнес.",
    },
    "biz_cafe": {
        "name": "Кофейня у дома",
        "emoji": "☕️",
        "limited": False,
        "auction_only": False,
        "price_rub": 95_000.0,
        "income_per_hr": 4_100.0,
        "desc": "Высокий поток посетителей по утрам и вечерам.",
    },
    "biz_workshop": {
        "name": "Частная мастерская",
        "emoji": "🛠",
        "limited": False,
        "auction_only": False,
        "price_rub": 180_000.0,
        "income_per_hr": 8_200.0,
        "desc": "Доходный сервисный цех.",
    },
    "biz_bank": {
        "name": "Центральный Банк",
        "emoji": "🏦",
        "limited": True,
        "auction_only": False,
        "price_rub": 1_500_000.0,
        "income_per_hr": 25_000.0,
        "desc": "Получает комиссии с банковских операций и переводов.",
    },
    "biz_market": {
        "name": "Главный Маркет",
        "emoji": "🛍",
        "limited": True,
        "auction_only": False,
        "price_rub": 1_100_000.0,
        "income_per_hr": 19_000.0,
        "desc": "Получает комиссию 5% со сделок на Маркете.",
    },
    "biz_casino": {
        "name": "Гранд Казино",
        "emoji": "🎰",
        "limited": True,
        "auction_only": False,
        "price_rub": 1_350_000.0,
        "income_per_hr": 22_000.0,
        "desc": "Флагманское игорное заведение сервера.",
    },
    "biz_job_mine": {
        "name": "Карьер «Шахта»",
        "emoji": "⛏",
        "limited": True,
        "auction_only": True,
        "job_id": "job_mine",
        "price_rub": 750_000.0,
        "income_per_hr": 13_000.0,
        "desc": "Промышленный актив направления «Шахта».",
    },
    "biz_job_factory": {
        "name": "Концерн «Завод»",
        "emoji": "🏭",
        "limited": True,
        "auction_only": True,
        "job_id": "job_factory",
        "price_rub": 880_000.0,
        "income_per_hr": 15_000.0,
        "desc": "Промышленный актив направления «Завод».",
    },
    "biz_job_farm": {
        "name": "Агрохолдинг «Ферма»",
        "emoji": "🌾",
        "limited": True,
        "auction_only": True,
        "job_id": "job_farm",
        "price_rub": 680_000.0,
        "income_per_hr": 11_500.0,
        "desc": "Агроактив направления «Ферма».",
    },
    "biz_job_builder": {
        "name": "Стройтрест «Строитель»",
        "emoji": "🏗",
        "limited": True,
        "auction_only": True,
        "job_id": "job_builder",
        "price_rub": 820_000.0,
        "income_per_hr": 14_000.0,
        "desc": "Девелоперский актив направления «Строитель».",
    },
    "biz_job_mechanic": {
        "name": "Автоцентр «Механик»",
        "emoji": "🔧",
        "limited": True,
        "auction_only": True,
        "job_id": "job_mechanic",
        "price_rub": 790_000.0,
        "income_per_hr": 13_500.0,
        "desc": "Сервисный актив направления «Механик».",
    },
    "biz_job_seeker": {
        "name": "Бюро «Тайнопоищик»",
        "emoji": "🕵️",
        "limited": True,
        "auction_only": True,
        "job_id": "job_seeker",
        "price_rub": 860_000.0,
        "income_per_hr": 14_800.0,
        "desc": "Экспедиционный актив направления «Тайнопоищик».",
    },
    "biz_job_collector": {
        "name": "Бронепарк «Инкассатор»",
        "emoji": "🛡",
        "limited": True,
        "auction_only": True,
        "job_id": "job_collector",
        "price_rub": 950_000.0,
        "income_per_hr": 16_500.0,
        "desc": "Охранно-транспортный актив направления «Инкассатор».",
    },
    "biz_job_dealer": {
        "name": "Синдикат «Дилер»",
        "emoji": "💼",
        "limited": True,
        "auction_only": True,
        "job_id": "job_dealer",
        "price_rub": 1_050_000.0,
        "income_per_hr": 18_000.0,
        "desc": "Торговый актив направления «Дилер».",
    },
    "biz_job_hacker": {
        "name": "Дата-центр «Хакер»",
        "emoji": "💻",
        "limited": True,
        "auction_only": True,
        "job_id": "job_hacker",
        "price_rub": 1_200_000.0,
        "income_per_hr": 20_500.0,
        "desc": "Кибер-актив направления «Хакер».",
    },
}

STOREFRONT_BIZ_IDS: List[str] = ["biz_kiosk", "biz_cafe", "biz_workshop"]
STOREFRONT_LIMITED_BIZ_IDS: List[str] = ["biz_bank", "biz_market", "biz_casino"]
AUCTION_JOB_BIZ_IDS: List[str] = [
    "biz_job_mine",
    "biz_job_factory",
    "biz_job_farm",
    "biz_job_builder",
    "biz_job_mechanic",
    "biz_job_seeker",
    "biz_job_collector",
    "biz_job_dealer",
    "biz_job_hacker",
]
LIMITED_BIZ_IDS: List[str] = STOREFRONT_LIMITED_BIZ_IDS + AUCTION_JOB_BIZ_IDS

# ==================== КВЕСТЫ ====================

DAILY_QUEST_TEMPLATES: List[Dict[str, Any]] = [
    {
        "code": "q_work_3",
        "title": "Рабочая смена",
        "desc": "Завершите 3 рабочие смены",
        "stat_key": "work_shifts",
        "target": 3,
        "reward_rub": 4_500.0,
        "reward_usd": 0.0,
        "reward_shards": 10,
        "reward_xp": 90,
    },
    {
        "code": "q_craft_2",
        "title": "Мастерская крафта",
        "desc": "Проведите 2 попытки крафта",
        "stat_key": "crafts",
        "target": 2,
        "reward_rub": 6_000.0,
        "reward_usd": 0.0,
        "reward_shards": 15,
        "reward_xp": 110,
    },
    {
        "code": "q_cases_2",
        "title": "Охотник за кейсами",
        "desc": "Откройте 2 кейса",
        "stat_key": "cases_opened",
        "target": 2,
        "reward_rub": 5_000.0,
        "reward_usd": 2.0,
        "reward_shards": 20,
        "reward_xp": 120,
    },
    {
        "code": "q_dice_1",
        "title": "Азартный бросок",
        "desc": "Сыграйте 1 раунд в кости",
        "stat_key": "dice_wins",
        "target": 1,
        "reward_rub": 3_500.0,
        "reward_usd": 0.0,
        "reward_shards": 10,
        "reward_xp": 75,
    },
]

BJ_SUITS: List[str] = ["♠️", "♥️", "♦️", "♣️"]
BJ_RANKS: List[Tuple[str, int]] = [
    ("2", 2),
    ("3", 3),
    ("4", 4),
    ("5", 5),
    ("6", 6),
    ("7", 7),
    ("8", 8),
    ("9", 9),
    ("10", 10),
    ("J", 10),
    ("Q", 10),
    ("K", 10),
    ("A", 11),
]


def get_all_items_catalog() -> Dict[str, Dict[str, Any]]:
    cat: Dict[str, Dict[str, Any]] = {}
    for rid, r_cfg in RESOURCES.items():
        cat[rid] = {
            "id": rid,
            "name": r_cfg["name"],
            "kind": "res",
            "rarity": "Обычный",
            "sell_rub": float(r_cfg["sell_rub"]),
        }
    for jid, rar_map in JOB_CRAFT_NAMES.items():
        for rar, title in rar_map.items():
            cid = make_job_craft_id(jid, rar)
            cat[cid] = {
                "id": cid,
                "name": title,
                "kind": "craft",
                "job_id": jid,
                "rarity": rar,
                "sell_rub": float(JOB_CRAFT_SELL_RUB.get(rar, 1500.0)),
            }
    return cat


def compute_level_from_xp(xp: int) -> int:
    val = max(0, int(xp))
    current = 1
    for lvl in range(1, MAX_LEVEL + 1):
        if val >= int(LEVEL_XP_THRESHOLDS.get(lvl, 0)):
            current = lvl
        else:
            break
    return min(MAX_LEVEL, current)


def _bj_hand_value(cards: List[str]) -> int:
    total = 0
    aces = 0
    r_map = dict(BJ_RANKS)
    for c in cards:
        rank = "10" if c.startswith("10") else c[:-1]
        v = r_map.get(rank, 10)
        total += v
        if rank == "A":
            aces += 1
    while total > 21 and aces > 0:
        total -= 10
        aces -= 1
    return total


def _fmt_bj_cards(cards: List[str]) -> str:
    return " ".join(f"<code>{c}</code>" for c in cards)


class Database:
    def __init__(self, dsn: Optional[str] = None) -> None:
        self.dsn = (
            dsn
            or os.getenv("DATABASE_URL")
            or os.getenv("POSTGRES_DSN")
            or "postgresql://postgres:postgres@127.0.0.1:5432/postgres"
        )
        self._pool: Optional[asyncpg.Pool] = None

    async def get_pool(self) -> asyncpg.Pool:
        if self._pool is None:
            self._pool = await asyncpg.create_pool(dsn=self.dsn, min_size=1, max_size=10)
        return self._pool

    async def init(self) -> None:
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            await conn.execute(
                """
                CREATE TABLE IF NOT EXISTS users (
                    user_id BIGINT PRIMARY KEY,
                    username TEXT NOT NULL DEFAULT '',
                    full_name TEXT NOT NULL DEFAULT 'Игрок',
                    status TEXT NOT NULL DEFAULT 'Гражданин',
                    rub DOUBLE PRECISION NOT NULL DEFAULT 10000.0,
                    usd DOUBLE PRECISION NOT NULL DEFAULT 0.0,
                    bank_rub DOUBLE PRECISION NOT NULL DEFAULT 0.0,
                    earned_rub DOUBLE PRECISION NOT NULL DEFAULT 0.0,
                    last_bank_ts DOUBLE PRECISION NOT NULL DEFAULT 0.0,
                    hp INTEGER NOT NULL DEFAULT 100,
                    max_hp INTEGER NOT NULL DEFAULT 100,
                    energy INTEGER NOT NULL DEFAULT 100,
                    max_energy INTEGER NOT NULL DEFAULT 100,
                    last_energy_ts DOUBLE PRECISION NOT NULL DEFAULT 0.0,
                    stamina INTEGER NOT NULL DEFAULT 100,
                    max_stamina INTEGER NOT NULL DEFAULT 100,
                    last_stamina_ts DOUBLE PRECISION NOT NULL DEFAULT 0.0,
                    level INTEGER NOT NULL DEFAULT 1,
                    xp INTEGER NOT NULL DEFAULT 0,
                    auto_pity INTEGER NOT NULL DEFAULT 0,
                    house_pity INTEGER NOT NULL DEFAULT 0,
                    case_shards INTEGER NOT NULL DEFAULT 0,
                    pass_until DOUBLE PRECISION NOT NULL DEFAULT 0.0,
                    cd_boost_mult DOUBLE PRECISION NOT NULL DEFAULT 1.0,
                    cd_boost_charges INTEGER NOT NULL DEFAULT 0,
                    bonus_streak INTEGER NOT NULL DEFAULT 0,
                    last_bonus_ts DOUBLE PRECISION NOT NULL DEFAULT 0.0,
                    active_job_id TEXT NOT NULL DEFAULT '',
                    active_job_ends_at DOUBLE PRECISION NOT NULL DEFAULT 0.0,
                    inventory_json TEXT NOT NULL DEFAULT '{}',
                    cases_json TEXT NOT NULL DEFAULT '{}',
                    cars_json TEXT NOT NULL DEFAULT '[]',
                    houses_json TEXT NOT NULL DEFAULT '{}',
                    asset_upgrades_json TEXT NOT NULL DEFAULT '{}',
                    businesses_json TEXT NOT NULL DEFAULT '{}',
                    biz_levels_json TEXT NOT NULL DEFAULT '{}',
                    biz_acquired_json TEXT NOT NULL DEFAULT '{}',
                    biz_auction_paid_json TEXT NOT NULL DEFAULT '{}',
                    biz_cooldowns_json TEXT NOT NULL DEFAULT '{}'
                );

                CREATE TABLE IF NOT EXISTS biz_treasury (
                    biz_id TEXT PRIMARY KEY,
                    balance_rub DOUBLE PRECISION NOT NULL DEFAULT 0.0
                );

                CREATE TABLE IF NOT EXISTS market_listings (
                    listing_id SERIAL PRIMARY KEY,
                    seller_id BIGINT NOT NULL,
                    category TEXT NOT NULL,
                    item_id TEXT NOT NULL,
                    item_name TEXT NOT NULL,
                    qty INTEGER NOT NULL DEFAULT 1,
                    price_rub DOUBLE PRECISION NOT NULL,
                    created_at DOUBLE PRECISION NOT NULL DEFAULT 0.0
                );

                CREATE TABLE IF NOT EXISTS rentals (
                    rental_id SERIAL PRIMARY KEY,
                    owner_id BIGINT NOT NULL,
                    renter_id BIGINT,
                    item_id TEXT NOT NULL,
                    item_name TEXT NOT NULL,
                    price_per_hour_rub DOUBLE PRECISION NOT NULL,
                    duration_hours INTEGER NOT NULL,
                    status TEXT NOT NULL DEFAULT 'open',
                    ends_at DOUBLE PRECISION NOT NULL DEFAULT 0.0
                );

                CREATE TABLE IF NOT EXISTS auctions (
                    auction_id SERIAL PRIMARY KEY,
                    seller_id BIGINT NOT NULL,
                    item_type TEXT NOT NULL,
                    item_id TEXT NOT NULL,
                    item_name TEXT NOT NULL,
                    currency TEXT NOT NULL DEFAULT 'RUB',
                    min_price DOUBLE PRECISION NOT NULL,
                    current_bid DOUBLE PRECISION NOT NULL DEFAULT 0.0,
                    highest_bidder_id BIGINT,
                    ends_at DOUBLE PRECISION NOT NULL,
                    status TEXT NOT NULL DEFAULT 'active'
                );

                CREATE TABLE IF NOT EXISTS dice_rooms (
                    room_id SERIAL PRIMARY KEY,
                    creator_id BIGINT NOT NULL,
                    bet_rub DOUBLE PRECISION NOT NULL,
                    max_seats INTEGER NOT NULL,
                    players_json TEXT NOT NULL DEFAULT '[]',
                    status TEXT NOT NULL DEFAULT 'open',
                    created_at DOUBLE PRECISION NOT NULL DEFAULT 0.0
                );

                CREATE TABLE IF NOT EXISTS blackjack_games (
                    user_id BIGINT PRIMARY KEY,
                    bet_rub DOUBLE PRECISION NOT NULL,
                    deck_json TEXT NOT NULL,
                    player_cards_json TEXT NOT NULL,
                    dealer_cards_json TEXT NOT NULL,
                    can_double BOOLEAN NOT NULL DEFAULT TRUE,
                    status TEXT NOT NULL DEFAULT 'playing'
                );

                CREATE TABLE IF NOT EXISTS daily_quests (
                    user_id BIGINT NOT NULL,
                    day_key TEXT NOT NULL,
                    code TEXT NOT NULL,
                    title TEXT NOT NULL,
                    desc_text TEXT NOT NULL,
                    stat_key TEXT NOT NULL,
                    progress INTEGER NOT NULL DEFAULT 0,
                    target INTEGER NOT NULL DEFAULT 1,
                    reward_rub DOUBLE PRECISION NOT NULL DEFAULT 0.0,
                    reward_usd DOUBLE PRECISION NOT NULL DEFAULT 0.0,
                    reward_shards INTEGER NOT NULL DEFAULT 0,
                    reward_xp INTEGER NOT NULL DEFAULT 0,
                    claimed BOOLEAN NOT NULL DEFAULT FALSE,
                    PRIMARY KEY (user_id, day_key, code)
                );

                CREATE TABLE IF NOT EXISTS stars_charges (
                    charge_id TEXT PRIMARY KEY,
                    user_id BIGINT NOT NULL,
                    usd_amount DOUBLE PRECISION NOT NULL,
                    stars_amount INTEGER NOT NULL,
                    created_at DOUBLE PRECISION NOT NULL
                );
                """
            )
            await self._migrate_tables(conn)
            for bid in LIMITED_BIZ_IDS:
                await conn.execute(
                    "INSERT INTO biz_treasury (biz_id, balance_rub) VALUES ($1, 0.0) ON CONFLICT (biz_id) DO NOTHING",
                    bid,
                )
            await self._seed_job_auctions(conn)

    async def _seed_job_auctions(self, conn: asyncpg.Connection) -> None:
        now = time.time()
        owned_any: set[str] = set()
        rows = await conn.fetch("SELECT businesses_json FROM users")
        for r in rows:
            b_map = json.loads(r["businesses_json"] or "{}")
            for bid, cnt in b_map.items():
                if int(cnt or 0) > 0:
                    owned_any.add(str(bid))

        for bid in AUCTION_JOB_BIZ_IDS:
            if bid in owned_any:
                continue
            existing = await conn.fetchrow(
                "SELECT 1 FROM auctions WHERE status = 'active' AND item_type = 'biz' AND item_id = $1",
                bid,
            )
            if existing:
                continue
            cfg = BUSINESSES.get(bid)
            if not cfg:
                continue
            start_p = round(float(cfg["price_rub"]) * 0.6, 2)
            await conn.execute(
                """
                INSERT INTO auctions (seller_id, item_type, item_id, item_name, currency, min_price, current_bid, ends_at, status)
                VALUES (0, 'biz', $1, $2, 'RUB', $3, 0.0, $4, 'active')
                """,
                bid,
                f"{cfg['emoji']} {cfg['name']}",
                start_p,
                now + AUCTION_DURATION_SEC,
            )

    async def _migrate_tables(self, conn: asyncpg.Connection) -> None:
        now = time.time()
        user_cols = {
            "username": "TEXT NOT NULL DEFAULT ''",
            "full_name": "TEXT NOT NULL DEFAULT 'Игрок'",
            "status": "TEXT NOT NULL DEFAULT 'Гражданин'",
            "rub": f"DOUBLE PRECISION NOT NULL DEFAULT {START_RUB}",
            "usd": f"DOUBLE PRECISION NOT NULL DEFAULT {START_USD}",
            "bank_rub": f"DOUBLE PRECISION NOT NULL DEFAULT {START_BANK_RUB}",
            "earned_rub": "DOUBLE PRECISION NOT NULL DEFAULT 0.0",
            "last_bank_ts": "DOUBLE PRECISION NOT NULL DEFAULT 0.0",
            "hp": f"INTEGER NOT NULL DEFAULT {START_HP}",
            "max_hp": f"INTEGER NOT NULL DEFAULT {MAX_HP}",
            "energy": f"INTEGER NOT NULL DEFAULT {START_ENERGY}",
            "max_energy": f"INTEGER NOT NULL DEFAULT {MAX_ENERGY}",
            "last_energy_ts": f"DOUBLE PRECISION NOT NULL DEFAULT {now}",
            "stamina": f"INTEGER NOT NULL DEFAULT {START_STAMINA}",
            "max_stamina": f"INTEGER NOT NULL DEFAULT {MAX_STAMINA}",
            "last_stamina_ts": f"DOUBLE PRECISION NOT NULL DEFAULT {now}",
            "level": "INTEGER NOT NULL DEFAULT 1",
            "xp": "INTEGER NOT NULL DEFAULT 0",
            "auto_pity": "INTEGER NOT NULL DEFAULT 0",
            "house_pity": "INTEGER NOT NULL DEFAULT 0",
            "case_shards": "INTEGER NOT NULL DEFAULT 0",
            "pass_until": "DOUBLE PRECISION NOT NULL DEFAULT 0.0",
            "cd_boost_mult": "DOUBLE PRECISION NOT NULL DEFAULT 1.0",
            "cd_boost_charges": "INTEGER NOT NULL DEFAULT 0",
            "bonus_streak": "INTEGER NOT NULL DEFAULT 0",
            "last_bonus_ts": "DOUBLE PRECISION NOT NULL DEFAULT 0.0",
            "active_job_id": "TEXT NOT NULL DEFAULT ''",
            "active_job_ends_at": "DOUBLE PRECISION NOT NULL DEFAULT 0.0",
            "inventory_json": "TEXT NOT NULL DEFAULT '{}'",
            "cases_json": "TEXT NOT NULL DEFAULT '{}'",
            "cars_json": "TEXT NOT NULL DEFAULT '[]'",
            "houses_json": "TEXT NOT NULL DEFAULT '{}'",
            "asset_upgrades_json": "TEXT NOT NULL DEFAULT '{}'",
            "businesses_json": "TEXT NOT NULL DEFAULT '{}'",
            "biz_levels_json": "TEXT NOT NULL DEFAULT '{}'",
            "biz_acquired_json": "TEXT NOT NULL DEFAULT '{}'",
            "biz_auction_paid_json": "TEXT NOT NULL DEFAULT '{}'",
            "biz_cooldowns_json": "TEXT NOT NULL DEFAULT '{}'",
        }
        for col, col_def in user_cols.items():
            await conn.execute(f"ALTER TABLE users ADD COLUMN IF NOT EXISTS {col} {col_def}")

        auction_cols = {
            "seller_id": "BIGINT NOT NULL DEFAULT 0",
            "item_type": "TEXT NOT NULL DEFAULT 'biz'",
            "item_id": "TEXT NOT NULL DEFAULT ''",
            "item_name": "TEXT NOT NULL DEFAULT ''",
            "currency": "TEXT NOT NULL DEFAULT 'RUB'",
            "min_price": "DOUBLE PRECISION NOT NULL DEFAULT 0.0",
            "current_bid": "DOUBLE PRECISION NOT NULL DEFAULT 0.0",
            "highest_bidder_id": "BIGINT",
            "ends_at": f"DOUBLE PRECISION NOT NULL DEFAULT {now + AUCTION_DURATION_SEC}",
            "status": "TEXT NOT NULL DEFAULT 'active'",
        }
        for col, col_def in auction_cols.items():
            await conn.execute(f"ALTER TABLE auctions ADD COLUMN IF NOT EXISTS {col} {col_def}")

        await conn.execute("ALTER TABLE dice_rooms ADD COLUMN IF NOT EXISTS created_at DOUBLE PRECISION NOT NULL DEFAULT 0.0")
        await conn.execute("ALTER TABLE market_listings ADD COLUMN IF NOT EXISTS created_at DOUBLE PRECISION NOT NULL DEFAULT 0.0")
        await conn.execute("ALTER TABLE rentals ADD COLUMN IF NOT EXISTS ends_at DOUBLE PRECISION NOT NULL DEFAULT 0.0")

    async def close(self) -> None:
        if self._pool is not None:
            await self._pool.close()
            self._pool = None

    @staticmethod
    def _decode_user_row(row: asyncpg.Record) -> Dict[str, Any]:
        d = dict(row)
        now = time.time()
        for key, col, default in [
            ("inventory", "inventory_json", {}),
            ("cases", "cases_json", {}),
            ("cars", "cars_json", []),
            ("houses", "houses_json", {}),
            ("asset_upgrades", "asset_upgrades_json", {}),
            ("businesses", "businesses_json", {}),
            ("biz_levels", "biz_levels_json", {}),
            ("biz_acquired", "biz_acquired_json", {}),
            ("biz_auction_paid", "biz_auction_paid_json", {}),
            ("biz_cooldowns", "biz_cooldowns_json", {}),
        ]:
            try:
                d[key] = json.loads(d.get(col) or json.dumps(default))
            except Exception:
                d[key] = default

        pass_until = float(d.get("pass_until") or 0.0)
        d["has_pass"] = pass_until > now
        if int(d.get("cd_boost_charges") or 0) <= 0:
            d["cd_boost_mult"] = 1.0
        return d

    async def ensure_user(self, user_id: int, username: str = "", full_name: str = "Игрок") -> Dict[str, Any]:
        pool = await self.get_pool()
        now = time.time()
        async with pool.acquire() as conn:
            await conn.execute(
                """
                INSERT INTO users (
                    user_id, username, full_name, rub, usd, bank_rub, last_bank_ts,
                    hp, max_hp, energy, max_energy, last_energy_ts, stamina, max_stamina, last_stamina_ts
                )
                VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14, $15)
                ON CONFLICT (user_id) DO UPDATE SET
                    username = CASE WHEN EXCLUDED.username <> '' THEN EXCLUDED.username ELSE users.username END,
                    full_name = CASE WHEN EXCLUDED.full_name <> '' THEN EXCLUDED.full_name ELSE users.full_name END
                """,
                int(user_id),
                username or "",
                full_name or "Игрок",
                START_RUB,
                START_USD,
                START_BANK_RUB,
                now,
                START_HP,
                MAX_HP,
                START_ENERGY,
                MAX_ENERGY,
                now,
                START_STAMINA,
                MAX_STAMINA,
                now,
            )
            row = await conn.fetchrow("SELECT * FROM users WHERE user_id = $1", int(user_id))
        if not row:
            return {}
        await self.regen_vitals(int(user_id))
        fresh = await self.get_user(int(user_id))
        return fresh or self._decode_user_row(row)

    async def get_user(self, user_id: int) -> Optional[Dict[str, Any]]:
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            row = await conn.fetchrow("SELECT * FROM users WHERE user_id = $1", int(user_id))
        return self._decode_user_row(row) if row else None

    async def get_all_users(self) -> List[Dict[str, Any]]:
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            rows = await conn.fetch("SELECT * FROM users")
        return [self._decode_user_row(r) for r in rows]

    async def resolve_user(self, raw_target: str) -> Optional[Dict[str, Any]]:
        cleaned = (raw_target or "").strip()
        if not cleaned:
            return None
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            if cleaned.lstrip("-").isdigit():
                row = await conn.fetchrow("SELECT * FROM users WHERE user_id = $1", int(cleaned))
                return self._decode_user_row(row) if row else None
            uname = cleaned[1:] if cleaned.startswith("@") else cleaned
            row = await conn.fetchrow("SELECT * FROM users WHERE LOWER(username) = LOWER($1)", uname)
            return self._decode_user_row(row) if row else None

    async def save_user_fields(self, user_id: int, fields: Dict[str, Any]) -> None:
        if not fields:
            return
        pool = await self.get_pool()
        json_map = {
            "inventory": "inventory_json",
            "cases": "cases_json",
            "cars": "cars_json",
            "houses": "houses_json",
            "asset_upgrades": "asset_upgrades_json",
            "businesses": "businesses_json",
            "biz_levels": "biz_levels_json",
            "biz_acquired": "biz_acquired_json",
            "biz_auction_paid": "biz_auction_paid_json",
            "biz_cooldowns": "biz_cooldowns_json",
        }
        prepared: Dict[str, Any] = {}
        for k, v in fields.items():
            if k in json_map:
                prepared[json_map[k]] = json.dumps(v, ensure_ascii=False)
            else:
                prepared[k] = v

        cols = list(prepared.keys())
        assigns = ", ".join(f"{c} = ${i + 2}" for i, c in enumerate(cols))
        vals = [prepared[c] for c in cols]
        async with pool.acquire() as conn:
            await conn.execute(f"UPDATE users SET {assigns} WHERE user_id = $1", int(user_id), *vals)

    async def regen_vitals(self, user_id: int) -> Dict[str, int]:
        pool = await self.get_pool()
        now = time.time()
        async with pool.acquire() as conn:
            async with conn.transaction():
                row = await conn.fetchrow(
                    """
                    SELECT energy, max_energy, last_energy_ts, stamina, max_stamina, last_stamina_ts
                    FROM users WHERE user_id = $1 FOR UPDATE
                    """,
                    int(user_id),
                )
                if not row:
                    return {"energy_next_sec": ENERGY_REGEN_SEC, "stamina_next_sec": STAMINA_REGEN_SEC}

                en = int(row["energy"] or 0)
                max_en = int(row["max_energy"] or MAX_ENERGY)
                last_en_ts = float(row["last_energy_ts"] or 0.0)
                if last_en_ts <= 0:
                    last_en_ts = now

                if en >= max_en:
                    en = max_en
                    last_en_ts = now
                    en_next = ENERGY_REGEN_SEC
                else:
                    elapsed_e = max(0.0, now - last_en_ts)
                    gain_e = int(elapsed_e // ENERGY_REGEN_SEC)
                    if gain_e > 0:
                        en = min(max_en, en + gain_e)
                        last_en_ts = now if en >= max_en else (last_en_ts + gain_e * ENERGY_REGEN_SEC)
                    en_next = ENERGY_REGEN_SEC if en >= max_en else max(1, int(ENERGY_REGEN_SEC - ((now - last_en_ts) % ENERGY_REGEN_SEC)))

                st = int(row["stamina"] or 0)
                max_st = int(row["max_stamina"] or MAX_STAMINA)
                last_st_ts = float(row["last_stamina_ts"] or 0.0)
                if last_st_ts <= 0:
                    last_st_ts = now

                if st >= max_st:
                    st = max_st
                    last_st_ts = now
                    st_next = STAMINA_REGEN_SEC
                else:
                    elapsed_s = max(0.0, now - last_st_ts)
                    gain_s = int(elapsed_s // STAMINA_REGEN_SEC)
                    if gain_s > 0:
                        st = min(max_st, st + gain_s)
                        last_st_ts = now if st >= max_st else (last_st_ts + gain_s * STAMINA_REGEN_SEC)
                    st_next = STAMINA_REGEN_SEC if st >= max_st else max(1, int(STAMINA_REGEN_SEC - ((now - last_st_ts) % STAMINA_REGEN_SEC)))

                await conn.execute(
                    """
                    UPDATE users
                    SET energy = $2, last_energy_ts = $3, stamina = $4, last_stamina_ts = $5
                    WHERE user_id = $1
                    """,
                    int(user_id),
                    en,
                    last_en_ts,
                    st,
                    last_st_ts,
                )
        return {"energy_next_sec": en_next, "stamina_next_sec": st_next}

    async def adjust_balance(
        self,
        user_id: int,
        rub_delta: float = 0.0,
        usd_delta: float = 0.0,
        track_earned_rub: bool = False,
    ) -> Tuple[bool, str]:
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                row = await conn.fetchrow("SELECT rub, usd, earned_rub FROM users WHERE user_id = $1 FOR UPDATE", int(user_id))
                if not row:
                    return False, "❌ Профиль не найден."
                cur_rub = float(row["rub"] or 0.0)
                cur_usd = float(row["usd"] or 0.0)
                cur_earned = float(row["earned_rub"] or 0.0)

                new_rub = round(cur_rub + float(rub_delta), 2)
                new_usd = round(cur_usd + float(usd_delta), 2)
                if new_rub < -1e-6:
                    return False, "❌ Недостаточно рублей на балансе."
                if new_usd < -1e-6:
                    return False, "❌ Недостаточно долларов ($) на балансе."

                new_rub = max(0.0, new_rub)
                new_usd = max(0.0, new_usd)
                new_earned = round(cur_earned + max(0.0, float(rub_delta)), 2) if (track_earned_rub and rub_delta > 0) else cur_earned

                await conn.execute(
                    "UPDATE users SET rub = $2, usd = $3, earned_rub = $4 WHERE user_id = $1",
                    int(user_id),
                    new_rub,
                    new_usd,
                    new_earned,
                )
        return True, "OK"

    async def add_xp(self, user_id: int, xp_delta: int) -> Tuple[int, int, bool]:
        if xp_delta <= 0:
            u = await self.get_user(user_id)
            return int((u or {}).get("level") or 1), int((u or {}).get("xp") or 0), False
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                row = await conn.fetchrow("SELECT level, xp FROM users WHERE user_id = $1 FOR UPDATE", int(user_id))
                if not row:
                    return 1, 0, False
                old_lvl = int(row["level"] or 1)
                new_xp = max(0, int(row["xp"] or 0) + int(xp_delta))
                new_lvl = compute_level_from_xp(new_xp)
                await conn.execute("UPDATE users SET xp = $2, level = $3 WHERE user_id = $1", int(user_id), new_xp, new_lvl)
        return new_lvl, new_xp, new_lvl > old_lvl

    async def give_item(self, user_id: int, item_id: str, qty: int = 1) -> None:
        if qty <= 0:
            return
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                row = await conn.fetchrow("SELECT inventory_json FROM users WHERE user_id = $1 FOR UPDATE", int(user_id))
                if not row:
                    return
                inv = json.loads(row["inventory_json"] or "{}")
                inv[item_id] = int(inv.get(item_id, 0)) + int(qty)
                await conn.execute("UPDATE users SET inventory_json = $2 WHERE user_id = $1", int(user_id), json.dumps(inv, ensure_ascii=False))

    async def take_item(self, user_id: int, item_id: str, qty: int = 1) -> Tuple[bool, str]:
        if qty <= 0:
            return False, "❌ Некорректное количество."
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                row = await conn.fetchrow("SELECT inventory_json FROM users WHERE user_id = $1 FOR UPDATE", int(user_id))
                if not row:
                    return False, "❌ Профиль не найден."
                inv = json.loads(row["inventory_json"] or "{}")
                have = int(inv.get(item_id, 0))
                if have < qty:
                    return False, "❌ Недостаточно предметов в инвентаре."
                rem = have - qty
                if rem > 0:
                    inv[item_id] = rem
                else:
                    inv.pop(item_id, None)
                await conn.execute("UPDATE users SET inventory_json = $2 WHERE user_id = $1", int(user_id), json.dumps(inv, ensure_ascii=False))
        return True, "OK"

    def get_inventory_summary(self, user: Dict[str, Any]) -> List[Dict[str, Any]]:
        inv = user.get("inventory") or {}
        cat = get_all_items_catalog()
        out: List[Dict[str, Any]] = []
        for iid, q in inv.items():
            cnt = int(q or 0)
            if cnt <= 0:
                continue
            meta = cat.get(iid)
            if meta:
                out.append(
                    {
                        "id": iid,
                        "name": meta["name"],
                        "kind": meta["kind"],
                        "rarity": meta.get("rarity") or "",
                        "qty": cnt,
                        "sell_rub": float(meta.get("sell_rub") or 0.0),
                    }
                )
        return out

    async def calculate_cups(self, user: Dict[str, Any]) -> int:
        total = int(user.get("level") or 1) * 15
        upgrades = user.get("asset_upgrades") or {}

        for cid in (user.get("cars") or []):
            cfg = CARS.get(cid)
            if cfg:
                u_lvl = int(upgrades.get(cid, 1))
                total += int(cfg.get("cups", 0)) + (u_lvl - 1) * 10

        for hid, cnt in (user.get("houses") or {}).items():
            q = int(cnt or 0)
            cfg = HOUSES.get(hid)
            if q > 0 and cfg:
                u_lvl = int(upgrades.get(hid, 1))
                total += q * (int(cfg.get("cups", 0)) + (u_lvl - 1) * 10)

        for bid, cnt in (user.get("businesses") or {}).items():
            q = int(cnt or 0)
            if q > 0 and bid in BUSINESSES:
                b_lvl = int((user.get("biz_levels") or {}).get(bid, 1))
                base_c = 120 if BUSINESSES[bid].get("limited") else 35
                total += q * (base_c + (b_lvl - 1) * 20)

        return total

    # ==================== БОНУС И ПЕРЕВОДЫ ====================

    async def get_bonus_state(self, user_id: int) -> Dict[str, Any]:
        u = await self.get_user(user_id)
        if not u:
            return {"ready": False, "remaining_sec": 86400.0, "streak": 0}
        now = time.time()
        last_ts = float(u.get("last_bonus_ts") or 0.0)
        streak = int(u.get("bonus_streak") or 0)
        period = 86400.0
        if last_ts <= 0 or (now - last_ts) >= period:
            expired_streak = 0 if (last_ts > 0 and (now - last_ts) > period * 2.0) else streak
            return {"ready": True, "remaining_sec": 0.0, "streak": expired_streak}
        return {"ready": False, "remaining_sec": max(0.0, period - (now - last_ts)), "streak": streak}

    async def claim_daily_bonus(self, user_id: int) -> Tuple[bool, str, float]:
        st = await self.get_bonus_state(user_id)
        if not st["ready"]:
            return False, "❌ Ежедневный бонус ещё не готов.", 0.0
        u = await self.get_user(user_id)
        if not u:
            return False, "❌ Профиль не найден.", 0.0
        now = time.time()
        new_streak = int(st["streak"]) + 1
        reward_rub = round(2_500.0 + min(new_streak, 30) * 350.0, 2)
        reward_shards = 5 + min(new_streak, 15)
        await self.save_user_fields(
            user_id,
            {
                "last_bonus_ts": now,
                "bonus_streak": new_streak,
                "case_shards": int(u.get("case_shards") or 0) + reward_shards,
            },
        )
        await self.adjust_balance(user_id, rub_delta=reward_rub, track_earned_rub=True)
        await self.add_xp(user_id, 50)
        return True, f"🎁 Вы забрали ежедневный бонус (стрик <b>{new_streak} дн.</b>): <b>+{reward_rub:,.2f} ₽</b> и <b>+{reward_shards} осколков</b>!", reward_rub

    async def transfer_funds(
        self,
        sender_id: int,
        recipient_target: Any,
        amount: float,
        currency: str = "RUB",
        fee_rate: float = BANK_DEPOSIT_FEE,
        treasury_biz_id: str = "biz_bank",
    ) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
        amt = round(float(amount), 2)
        if amt <= 0:
            return False, "❌ Сумма перевода должна быть больше 0.", None
        sender = await self.get_user(sender_id)
        if not sender:
            return False, "❌ Профиль отправителя не найден.", None

        recipient = (
            await self.get_user(int(recipient_target))
            if isinstance(recipient_target, int) or str(recipient_target).isdigit()
            else await self.resolve_user(str(recipient_target))
        )
        if not recipient:
            return False, "❌ Получатель не найден.", None
        if int(recipient["user_id"]) == int(sender_id):
            return False, "❌ Нельзя перевести средства самому себе.", None

        curr = "USD" if str(currency).upper() == "USD" else "RUB"
        sym = "$" if curr == "USD" else "₽"

        pool = await self.get_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                s_row = await conn.fetchrow("SELECT rub, usd, full_name FROM users WHERE user_id = $1 FOR UPDATE", int(sender_id))
                r_row = await conn.fetchrow("SELECT user_id, rub, usd, full_name FROM users WHERE user_id = $1 FOR UPDATE", int(recipient["user_id"]))
                if not s_row or not r_row:
                    return False, "❌ Ошибка доступа к счетам.", None

                fee = round(amt * float(fee_rate), 2)
                payout = round(amt - fee, 2)
                if payout <= 0:
                    return False, "❌ Сумма слишком мала после удержания комиссии.", None

                if curr == "USD":
                    if float(s_row["usd"] or 0.0) < amt:
                        return False, "❌ Недостаточно долларов ($) на балансе.", None
                    await conn.execute("UPDATE users SET usd = ROUND((usd - $2)::numeric, 2) WHERE user_id = $1", int(sender_id), amt)
                    await conn.execute("UPDATE users SET usd = ROUND((usd + $2)::numeric, 2) WHERE user_id = $1", int(r_row["user_id"]), payout)
                    if fee > 0:
                        fee_rub = round(fee * RUB_PER_USD, 2)
                        await conn.execute(
                            "INSERT INTO biz_treasury (biz_id, balance_rub) VALUES ($1, $2) ON CONFLICT (biz_id) DO UPDATE SET balance_rub = biz_treasury.balance_rub + $2",
                            treasury_biz_id,
                            fee_rub,
                        )
                else:
                    if float(s_row["rub"] or 0.0) < amt:
                        return False, "❌ Недостаточно рублей на балансе.", None
                    await conn.execute("UPDATE users SET rub = ROUND((rub - $2)::numeric, 2) WHERE user_id = $1", int(sender_id), amt)
                    await conn.execute(
                        "UPDATE users SET rub = ROUND((rub + $2)::numeric, 2), earned_rub = ROUND((earned_rub + $2)::numeric, 2) WHERE user_id = $1",
                        int(r_row["user_id"]),
                        payout,
                    )
                    if fee > 0:
                        await conn.execute(
                            "INSERT INTO biz_treasury (biz_id, balance_rub) VALUES ($1, $2) ON CONFLICT (biz_id) DO UPDATE SET balance_rub = biz_treasury.balance_rub + $2",
                            treasury_biz_id,
                            fee,
                        )

        info = {
            "sender_name": s_row["full_name"],
            "recipient_id": int(r_row["user_id"]),
            "recipient_name": r_row["full_name"],
            "payout": payout,
            "fee": fee,
            "symbol": sym,
        }
        return (
            True,
            f"✅ Перевод отправлен игроку <b>{r_row['full_name']}</b>: зачислено <b>{payout:,.2f} {sym}</b> (комиссия: <b>{fee:,.2f} {sym}</b>).",
            info,
        )

    # ==================== БАНК И КАЗНА ====================

    async def accrue_bank_interest(self, user_id: int) -> Tuple[bool, float]:
        pool = await self.get_pool()
        now = time.time()
        async with pool.acquire() as conn:
            async with conn.transaction():
                row = await conn.fetchrow(
                    "SELECT bank_rub, last_bank_ts, pass_until FROM users WHERE user_id = $1 FOR UPDATE",
                    int(user_id),
                )
                if not row:
                    return False, 0.0
                bank_rub = float(row["bank_rub"] or 0.0)
                last_ts = float(row["last_bank_ts"] or 0.0)
                if last_ts <= 0:
                    await conn.execute("UPDATE users SET last_bank_ts = $2 WHERE user_id = $1", int(user_id), now)
                    return False, 0.0
                if bank_rub <= 0:
                    return False, 0.0
                periods = int((now - last_ts) // BANK_PERIOD_SEC)
                if periods <= 0:
                    return False, 0.0

                has_pass = float(row["pass_until"] or 0.0) > now
                rate = BANK_INTEREST_RATE * (1.15 if has_pass else 1.0)
                cur_bal = bank_rub
                total_added = 0.0
                for _ in range(min(periods, 100)):
                    inc = round(cur_bal * rate, 2)
                    cur_bal = round(cur_bal + inc, 2)
                    total_added = round(total_added + inc, 2)

                new_ts = last_ts + periods * BANK_PERIOD_SEC
                await conn.execute(
                    "UPDATE users SET bank_rub = $2, last_bank_ts = $3 WHERE user_id = $1",
                    int(user_id),
                    cur_bal,
                    new_ts,
                )
        return total_added > 0, total_added

    async def bank_deposit(self, user_id: int, amount: float) -> Tuple[bool, str]:
        amt = round(float(amount), 2)
        if amt <= 0:
            return False, "❌ Сумма должна быть больше 0."
        await self.accrue_bank_interest(user_id)
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                row = await conn.fetchrow("SELECT rub, bank_rub FROM users WHERE user_id = $1 FOR UPDATE", int(user_id))
                if not row or float(row["rub"] or 0.0) < amt:
                    return False, "❌ Недостаточно наличных рублей."
                fee = round(amt * BANK_DEPOSIT_FEE, 2)
                net = round(amt - fee, 2)
                await conn.execute(
                    "UPDATE users SET rub = ROUND((rub - $2)::numeric, 2), bank_rub = ROUND((bank_rub + $3)::numeric, 2) WHERE user_id = $1",
                    int(user_id),
                    amt,
                    net,
                )
                if fee > 0:
                    await conn.execute(
                        "INSERT INTO biz_treasury (biz_id, balance_rub) VALUES ('biz_bank', $1) ON CONFLICT (biz_id) DO UPDATE SET balance_rub = biz_treasury.balance_rub + $1",
                        fee,
                    )
        return True, f"✅ Вклад пополнен на <b>+{net:,.2f} ₽</b> (комиссия банка: <b>{fee:,.2f} ₽</b>)."

    async def bank_withdraw(self, user_id: int, amount: float) -> Tuple[bool, str]:
        amt = round(float(amount), 2)
        if amt <= 0:
            return False, "❌ Сумма должна быть больше 0."
        await self.accrue_bank_interest(user_id)
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                row = await conn.fetchrow("SELECT rub, bank_rub FROM users WHERE user_id = $1 FOR UPDATE", int(user_id))
                if not row or float(row["bank_rub"] or 0.0) < amt:
                    return False, "❌ Недостаточно средств на вкладе."
                fee = round(amt * BANK_WITHDRAW_FEE, 2)
                payout = round(amt - fee, 2)
                await conn.execute(
                    "UPDATE users SET bank_rub = ROUND((bank_rub - $2)::numeric, 2), rub = ROUND((rub + $3)::numeric, 2) WHERE user_id = $1",
                    int(user_id),
                    amt,
                    payout,
                )
                if fee > 0:
                    await conn.execute(
                        "INSERT INTO biz_treasury (biz_id, balance_rub) VALUES ('biz_bank', $1) ON CONFLICT (biz_id) DO UPDATE SET balance_rub = biz_treasury.balance_rub + $1",
                        fee,
                    )
        return True, f"✅ Снято со вклада: <b>+{payout:,.2f} ₽</b> (комиссия банка: <b>{fee:,.2f} ₽</b>)."

    async def add_biz_treasury(self, biz_id: str, amount_rub: float) -> None:
        if amount_rub <= 0:
            return
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            await conn.execute(
                """
                INSERT INTO biz_treasury (biz_id, balance_rub) VALUES ($1, $2)
                ON CONFLICT (biz_id) DO UPDATE SET balance_rub = biz_treasury.balance_rub + $2
                """,
                biz_id,
                round(float(amount_rub), 2),
            )

    async def get_biz_treasury(self, biz_id: str) -> float:
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            row = await conn.fetchrow("SELECT balance_rub FROM biz_treasury WHERE biz_id = $1", biz_id)
        return float(row["balance_rub"] or 0.0) if row else 0.0

    async def process_daily_bank_treasury(self) -> None:
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            for bid in LIMITED_BIZ_IDS:
                cfg = BUSINESSES.get(bid)
                if not cfg:
                    continue
                inc = round(float(cfg.get("income_per_hr") or 0.0) / 4.0, 2)
                if inc > 0:
                    await conn.execute(
                        """
                        INSERT INTO biz_treasury (biz_id, balance_rub) VALUES ($1, $2)
                        ON CONFLICT (biz_id) DO UPDATE SET balance_rub = biz_treasury.balance_rub + $2
                        """,
                        bid,
                        inc,
                    )

    async def claim_biz_treasury(self, user_id: int, biz_id: str) -> Tuple[bool, str]:
        if biz_id not in LIMITED_BIZ_IDS:
            return False, "❌ Казна доступна только для лимитированных бизнесов."
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                u_row = await conn.fetchrow("SELECT businesses_json FROM users WHERE user_id = $1 FOR UPDATE", int(user_id))
                if not u_row:
                    return False, "❌ Профиль не найден."
                owned = json.loads(u_row["businesses_json"] or "{}")
                if int(owned.get(biz_id, 0)) <= 0:
                    return False, "❌ Вы не являетесь владельцем этого бизнеса."
                t_row = await conn.fetchrow("SELECT balance_rub FROM biz_treasury WHERE biz_id = $1 FOR UPDATE", biz_id)
                amount = round(float(t_row["balance_rub"] or 0.0), 2) if t_row else 0.0
                if amount <= 0:
                    return False, "❌ В казне этого бизнеса пока пусто."
                await conn.execute("UPDATE biz_treasury SET balance_rub = 0.0 WHERE biz_id = $1", biz_id)
                await conn.execute(
                    "UPDATE users SET rub = ROUND((rub + $2)::numeric, 2), earned_rub = ROUND((earned_rub + $2)::numeric, 2) WHERE user_id = $1",
                    int(user_id),
                    amount,
                )
        b_name = BUSINESSES[biz_id]["name"]
        return True, f"💰 Вы забрали из казны <b>{b_name}</b>: <b>+{amount:,.2f} ₽</b>!"

    # ==================== КЕЙСЫ, ГАРАНТ И ОСКОЛКИ ====================

    async def open_cases_batch(
        self,
        user_id: int,
        case_id: str,
        qty: int = 1,
        buy_if_missing: bool = False,
    ) -> Tuple[bool, str, List[str]]:
        c_cfg = CASES.get(case_id)
        if not c_cfg:
            return False, "❌ Неизвестный тип кейса.", []
        count = max(1, min(20, int(qty)))

        u = await self.ensure_user(user_id)
        cases_map = dict(u.get("cases") or {})
        have = int(cases_map.get(case_id, 0))

        if have < count:
            if not buy_if_missing:
                return False, f"❌ Недостаточно кейсов ({have}/{count}).", []
            need_buy = count - have
            ok_b, msg_b = await self.buy_shop_item(user_id, case_id, qty=need_buy)
            if not ok_b:
                return False, msg_b, []
            u = await self.get_user(user_id) or u
            cases_map = dict(u.get("cases") or {})
            have = int(cases_map.get(case_id, 0))
            if have < count:
                return False, "❌ Не удалось подготовить кейсы к открытию.", []

        cases_map[case_id] = have - count
        if cases_map[case_id] <= 0:
            cases_map.pop(case_id, None)

        cars_list = list(u.get("cars") or [])
        houses_map = dict(u.get("houses") or {})
        auto_pity = int(u.get("auto_pity") or 0)
        house_pity = int(u.get("house_pity") or 0)
        old_shards = int(u.get("case_shards") or 0)
        shards = old_shards
        rub_comp = 0.0
        drops: List[str] = []

        kind = c_cfg["kind"]
        for _ in range(count):
            if kind == "auto":
                auto_pity += 1
                is_pity = auto_pity >= PITY_GUARANTEE_EVERY
                if is_pity:
                    auto_pity = 0
                    tier = random.choices(["rare", "elite"], weights=[95.0, 5.0], k=1)[0]
                else:
                    tier = random.choices(["common", "rare", "elite"], weights=[70.0, 29.0, 1.0], k=1)[0]
                pool_ids = [cid for cid, cfg in CARS.items() if cfg.get("tier") == tier] or list(CARS.keys())
                picked_id = random.choice(pool_ids)
                cars_list.append(picked_id)
                drops.append(f"🚗 {CARS[picked_id]['name']}")
                shards += 3

            elif kind == "house":
                house_pity += 1
                is_pity = house_pity >= PITY_GUARANTEE_EVERY
                if is_pity:
                    house_pity = 0
                    tier = random.choices(["rare", "elite"], weights=[95.0, 5.0], k=1)[0]
                else:
                    tier = random.choices(["common", "rare", "elite"], weights=[70.0, 29.0, 1.0], k=1)[0]
                pool_ids = [hid for hid, cfg in HOUSES.items() if cfg.get("tier") == tier] or list(HOUSES.keys())
                picked_id = random.choice(pool_ids)
                total_h = sum(int(v or 0) for v in houses_map.values())
                if total_h < MAX_HOUSES_TOTAL:
                    houses_map[picked_id] = int(houses_map.get(picked_id, 0)) + 1
                    drops.append(f"🏠 {HOUSES[picked_id]['class_name']}")
                else:
                    comp = round(float(HOUSES[picked_id]["salvage_rub"]), 2)
                    rub_comp = round(rub_comp + comp, 2)
                    drops.append(f"🏠 {HOUSES[picked_id]['class_name']} (лимит слотов -> +{comp:,.0f} ₽)")
                shards += 4

            else:
                tier = random.choices(["rare", "elite"], weights=[90.0, 10.0], k=1)[0]
                if random.random() < 0.5:
                    pool_ids = [cid for cid, cfg in CARS.items() if cfg.get("tier") == tier] or list(CARS.keys())
                    picked_id = random.choice(pool_ids)
                    cars_list.append(picked_id)
                    drops.append(f"🚗 {CARS[picked_id]['name']}")
                else:
                    pool_ids = [hid for hid, cfg in HOUSES.items() if cfg.get("tier") == tier] or list(HOUSES.keys())
                    picked_id = random.choice(pool_ids)
                    total_h = sum(int(v or 0) for v in houses_map.values())
                    if total_h < MAX_HOUSES_TOTAL:
                        houses_map[picked_id] = int(houses_map.get(picked_id, 0)) + 1
                        drops.append(f"🏠 {HOUSES[picked_id]['class_name']}")
                    else:
                        comp = round(float(HOUSES[picked_id]["salvage_rub"]), 2)
                        rub_comp = round(rub_comp + comp, 2)
                        drops.append(f"🏠 {HOUSES[picked_id]['class_name']} (лимит слотов -> +{comp:,.0f} ₽)")
                shards += 8

        await self.save_user_fields(
            user_id,
            {
                "cases": cases_map,
                "cars": cars_list,
                "houses": houses_map,
                "auto_pity": auto_pity,
                "house_pity": house_pity,
                "case_shards": shards,
            },
        )
        if rub_comp > 0:
            await self.adjust_balance(user_id, rub_delta=rub_comp, track_earned_rub=True)
        await self.add_xp(user_id, 25 * count)

        drops_text = "\n".join(f"• {d}" for d in drops)
        msg = f"📦 Открыто <b>{c_cfg['name']} x{count}</b> (+{shards - old_shards} осколков):\n{drops_text}"
        return True, msg, drops

    async def craft_case_from_shards(self, user_id: int, case_id: str, shards_cost: int) -> Tuple[bool, str]:
        if case_id not in CASES:
            return False, "❌ Неизвестный кейс."
        u = await self.get_user(user_id)
        if not u:
            return False, "❌ Профиль не найден."
        have_shards = int(u.get("case_shards") or 0)
        if have_shards < shards_cost:
            return False, f"❌ Недостаточно осколков ({have_shards}/{shards_cost})."
        cases_map = dict(u.get("cases") or {})
        cases_map[case_id] = int(cases_map.get(case_id, 0)) + 1
        await self.save_user_fields(
            user_id,
            {
                "case_shards": have_shards - shards_cost,
                "cases": cases_map,
            },
        )
        c_cfg = CASES[case_id]
        return True, f"🧩 Вы скрафтили <b>{c_cfg['emoji']} {c_cfg['name']}</b> за {shards_cost} осколков!"

    async def salvage_craft_to_shards(self, user_id: int, item_id: str, qty: int = 1) -> Tuple[bool, str]:
        cat = get_all_items_catalog().get(item_id)
        if not cat or cat.get("kind") != "craft":
            return False, "❌ Разобрать в осколки можно только крафт-предметы."
        ok_t, err_t = await self.take_item(user_id, item_id, qty)
        if not ok_t:
            return False, err_t
        u = await self.get_user(user_id)
        if not u:
            return False, "❌ Профиль не найден."
        rar = str(cat.get("rarity") or "Обычный")
        give_shards = int(CRAFT_SALVAGE_SHARDS.get(rar, 5)) * int(qty)
        await self.save_user_fields(user_id, {"case_shards": int(u.get("case_shards") or 0) + give_shards})
        return True, f"🧩 Разобрано <b>{cat['name']}</b> [{rar}] -> получено <b>+{give_shards} осколков</b>!"

    # ==================== ТЮНИНГ И РАЗБОР ДУБЛЕЙ ====================

    async def upgrade_car(self, user_id: int, car_id: str) -> Tuple[bool, str]:
        cfg = CARS.get(car_id)
        u = await self.get_user(user_id)
        if not cfg or not u:
            return False, "❌ Автомобиль или профиль не найден."
        if car_id not in (u.get("cars") or []):
            return False, "❌ У вас нет этого автомобиля."
        upgrades = dict(u.get("asset_upgrades") or {})
        cur_lvl = int(upgrades.get(car_id, 1))
        if cur_lvl >= MAX_ASSET_UPGRADE_LEVEL:
            return False, "❌ Достигнут максимальный уровень тюнинга."
        cost = round(float(cfg["price_rub"]) * 0.35 * cur_lvl, 2)
        ok_b, err_b = await self.adjust_balance(user_id, rub_delta=-cost)
        if not ok_b:
            return False, err_b
        upgrades[car_id] = cur_lvl + 1
        await self.save_user_fields(user_id, {"asset_upgrades": upgrades})
        return True, f"🔧 Тюнинг <b>{cfg['name']}</b> прокачан до <b>{cur_lvl + 1} ур.</b> (-{cost:,.0f} ₽)!"

    async def salvage_duplicate_car(self, user_id: int, car_id: str, mode: str = "rub") -> Tuple[bool, str]:
        cfg = CARS.get(car_id)
        u = await self.get_user(user_id)
        if not cfg or not u:
            return False, "❌ Не найдено."
        cars = list(u.get("cars") or [])
        if cars.count(car_id) < 2:
            return False, "❌ Разбирать можно только дубликаты (нужно минимум 2 шт.)."
        cars.remove(car_id)
        if mode == "shards":
            shards_add = int(cfg.get("shards") or 10)
            await self.save_user_fields(
                user_id,
                {
                    "cars": cars,
                    "case_shards": int(u.get("case_shards") or 0) + shards_add,
                },
            )
            return True, f"🧩 Дубль <b>{cfg['name']}</b> разобран на <b>+{shards_add} осколков</b>!"
        rub_add = round(float(cfg.get("salvage_rub") or 0.0), 2)
        await self.save_user_fields(user_id, {"cars": cars})
        await self.adjust_balance(user_id, rub_delta=rub_add, track_earned_rub=True)
        return True, f"♻️ Дубль <b>{cfg['name']}</b> разобран за <b>+{rub_add:,.0f} ₽</b>!"

    async def upgrade_house(self, user_id: int, house_id: str) -> Tuple[bool, str]:
        cfg = HOUSES.get(house_id)
        u = await self.get_user(user_id)
        if not cfg or not u:
            return False, "❌ Недвижимость или профиль не найден."
        if int((u.get("houses") or {}).get(house_id, 0)) <= 0:
            return False, "❌ У вас нет этой недвижимости."
        upgrades = dict(u.get("asset_upgrades") or {})
        cur_lvl = int(upgrades.get(house_id, 1))
        if cur_lvl >= MAX_ASSET_UPGRADE_LEVEL:
            return False, "❌ Достигнут максимальный уровень улучшения."
        cost = round(float(cfg["price_rub"]) * 0.35 * cur_lvl, 2)
        ok_b, err_b = await self.adjust_balance(user_id, rub_delta=-cost)
        if not ok_b:
            return False, err_b
        upgrades[house_id] = cur_lvl + 1
        await self.save_user_fields(user_id, {"asset_upgrades": upgrades})
        return True, f"🔧 <b>{cfg['class_name']}</b> улучшена до <b>{cur_lvl + 1} ур.</b> (-{cost:,.0f} ₽)!"

    async def salvage_duplicate_house(self, user_id: int, house_id: str, mode: str = "rub") -> Tuple[bool, str]:
        cfg = HOUSES.get(house_id)
        u = await self.get_user(user_id)
        if not cfg or not u:
            return False, "❌ Не найдено."
        houses = dict(u.get("houses") or {})
        cnt = int(houses.get(house_id, 0))
        if cnt < 2:
            return False, "❌ Разбирать можно только дубликаты (нужно минимум 2 шт.)."
        houses[house_id] = cnt - 1
        if mode == "shards":
            shards_add = int(cfg.get("shards") or 12)
            await self.save_user_fields(
                user_id,
                {
                    "houses": houses,
                    "case_shards": int(u.get("case_shards") or 0) + shards_add,
                },
            )
            return True, f"🧩 Дубль <b>{cfg['class_name']}</b> разобран на <b>+{shards_add} осколков</b>!"
        rub_add = round(float(cfg.get("salvage_rub") or 0.0), 2)
        await self.save_user_fields(user_id, {"houses": houses})
        await self.adjust_balance(user_id, rub_delta=rub_add, track_earned_rub=True)
        return True, f"♻️ Дубль <b>{cfg['class_name']}</b> разобран за <b>+{rub_add:,.0f} ₽</b>!"

    # ==================== МАГАЗИН И STARS ====================

    async def buy_shop_item(self, user_id: int, item_id: str, qty: int = 1) -> Tuple[bool, str]:
        cfg = SHOP_ITEMS.get(item_id)
        if not cfg:
            return False, "❌ Товар не найден."
        count = max(1, min(50, int(qty)))
        u = await self.ensure_user(user_id)
        curr = str(cfg.get("currency") or "RUB")
        total_price = round(float(cfg["price"]) * count, 2)

        if curr == "USD":
            ok_b, err_b = await self.adjust_balance(user_id, usd_delta=-total_price)
        else:
            ok_b, err_b = await self.adjust_balance(user_id, rub_delta=-total_price)
        if not ok_b:
            return False, err_b

        cat = cfg.get("category")
        if cat == "case":
            cases_map = dict(u.get("cases") or {})
            cases_map[item_id] = int(cases_map.get(item_id, 0)) + count
            await self.save_user_fields(user_id, {"cases": cases_map})
        elif cat == "med":
            hp_add = int(cfg.get("hp_restore") or 0) * count
            new_hp = min(int(u.get("max_hp") or MAX_HP), int(u.get("hp") or 0) + hp_add)
            await self.save_user_fields(user_id, {"hp": new_hp})
        elif cat == "boost":
            if "energy_restore" in cfg:
                en_add = int(cfg["energy_restore"]) * count
                new_en = min(int(u.get("max_energy") or MAX_ENERGY), int(u.get("energy") or 0) + en_add)
                await self.save_user_fields(user_id, {"energy": new_en})
            if "stamina_restore" in cfg:
                st_add = int(cfg["stamina_restore"]) * count
                new_st = min(int(u.get("max_stamina") or MAX_STAMINA), int(u.get("stamina") or 0) + st_add)
                await self.save_user_fields(user_id, {"stamina": new_st})
        elif cat == "cd":
            mult = float(cfg.get("cd_mult") or 1.0)
            charges_add = int(cfg.get("cd_charges") or 1) * count
            cur_charges = int(u.get("cd_boost_charges") or 0)
            cur_mult = float(u.get("cd_boost_mult") or 1.0)
            eff_mult = mult if cur_charges <= 0 else min(cur_mult, mult)
            await self.save_user_fields(
                user_id,
                {
                    "cd_boost_mult": eff_mult,
                    "cd_boost_charges": cur_charges + charges_add,
                },
            )
        elif cat == "pack":
            inv = dict(u.get("inventory") or {})
            for rid, q in (cfg.get("resources") or {}).items():
                inv[rid] = int(inv.get(rid, 0)) + int(q) * count
            await self.save_user_fields(user_id, {"inventory": inv})

        sym = "$" if curr == "USD" else "₽"
        return True, f"✅ Куплено: <b>{cfg['name']} x{count}</b> за <b>{total_price:,.2f} {sym}</b>."

    async def buy_month_pass_usd(self, user_id: int) -> Tuple[bool, str]:
        u = await self.ensure_user(user_id)
        ok_b, err_b = await self.adjust_balance(user_id, usd_delta=-MONTH_PASS_PRICE_USD)
        if not ok_b:
            return False, err_b
        now = time.time()
        base_ts = max(now, float(u.get("pass_until") or 0.0))
        new_until = base_ts + MONTH_PASS_DURATION_SEC
        await self.save_user_fields(user_id, {"pass_until": new_until})
        return True, f"🎟 Месячный пропуск активирован на 30 дней (-{MONTH_PASS_PRICE_USD:,.0f} $)!"

    async def buy_mythic_item_usd(self, user_id: int, item_id: str) -> Tuple[bool, str]:
        m_cfg = SHOP_CRAFT_ITEMS.get(item_id)
        if not m_cfg:
            return False, "❌ Мифический предмет не найден."
        ok_b, err_b = await self.adjust_balance(user_id, usd_delta=-MYTHIC_SHOP_PRICE_USD)
        if not ok_b:
            return False, err_b
        await self.give_item(user_id, item_id, 1)
        return True, f"✨ Вы приобрели <b>{m_cfg['name']} [Мифический]</b> за <b>{MYTHIC_SHOP_PRICE_USD:,.0f} $</b>!"

    async def is_stars_charge_processed(self, charge_id: str) -> bool:
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            row = await conn.fetchrow("SELECT 1 FROM stars_charges WHERE charge_id = $1", charge_id)
        return row is not None

    async def record_stars_charge(self, charge_id: str, user_id: int, usd_amount: float, stars_amount: int) -> None:
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            await conn.execute(
                """
                INSERT INTO stars_charges (charge_id, user_id, usd_amount, stars_amount, created_at)
                VALUES ($1, $2, $3, $4, $5)
                ON CONFLICT (charge_id) DO NOTHING
                """,
                charge_id,
                int(user_id),
                float(usd_amount),
                int(stars_amount),
                time.time(),
            )

    # ==================== РАБОТЫ И БОНУСЫ ====================

    async def _get_active_rental_craft_ids(self, user_id: int) -> List[str]:
        pool = await self.get_pool()
        now = time.time()
        async with pool.acquire() as conn:
            rows = await conn.fetch(
                "SELECT item_id FROM rentals WHERE status = 'active' AND renter_id = $1 AND ends_at > $2",
                int(user_id),
                now,
            )
        return [str(r["item_id"]) for r in rows if r.get("item_id")]

    def get_work_bonuses_breakdown(self, user: Dict[str, Any], job_id: str, extra_craft_ids: Optional[List[str]] = None) -> Dict[str, Any]:
        pay_mult = 1.0
        cd_mult = 1.0
        upgrades = user.get("asset_upgrades") or {}

        for cid in (user.get("cars") or []):
            cfg = CARS.get(cid)
            if cfg:
                u_lvl = int(upgrades.get(cid, 1))
                pct = float(cfg.get("work_bonus_pct") or 0.0) + (u_lvl - 1) * 3.0
                pay_mult *= 1.0 + pct / 100.0

        for hid, cnt in (user.get("houses") or {}).items():
            q = int(cnt or 0)
            cfg = HOUSES.get(hid)
            if q > 0 and cfg:
                u_lvl = int(upgrades.get(hid, 1))
                pct = float(cfg.get("work_bonus_pct") or 0.0) + (u_lvl - 1) * 3.0
                pay_mult *= (1.0 + pct / 100.0) ** q

        inv = user.get("inventory") or {}
        cat = get_all_items_catalog()
        owned_craft_ids = [iid for iid, q in inv.items() if int(q or 0) > 0 and cat.get(iid, {}).get("kind") == "craft"]
        all_craft_ids = list(dict.fromkeys(owned_craft_ids + list(extra_craft_ids or [])))

        for iid in all_craft_ids:
            meta = cat.get(iid)
            if not meta:
                continue
            rar = str(meta.get("rarity") or "Обычный")
            eff = RARITY_EFFECTS.get(rar)
            if not eff:
                continue
            same_job = meta.get("job_id") == job_id
            factor = 1.0 if same_job else 0.35
            c_pay = 1.0 + (float(eff["pay_mult"]) - 1.0) * factor
            pay_mult *= c_pay
            if same_job:
                if float(eff["cd_mult"]) <= 0.0:
                    cd_mult = 0.0
                else:
                    c_cd = max(0.1, 1.0 - (1.0 - float(eff["cd_mult"])) * 0.7)
                    cd_mult *= c_cd

        if user.get("has_pass"):
            pay_mult *= 1.25

        if int(user.get("cd_boost_charges") or 0) > 0 and cd_mult > 0.0:
            cd_mult *= float(user.get("cd_boost_mult") or 1.0)

        effective_cd_mult = 0.0 if cd_mult <= 0.0 else max(0.15, cd_mult)
        pay_bonus_pct = round((pay_mult - 1.0) * 100.0, 1)
        cd_reduction_pct = round((1.0 - effective_cd_mult) * 100.0, 1)
        return {
            "pay_mult": round(pay_mult, 3),
            "pay_bonus_pct": pay_bonus_pct,
            "effective_cd_mult": effective_cd_mult,
            "cd_reduction_pct": cd_reduction_pct,
        }

    async def start_job_process(self, user_id: int, job_id: str) -> Tuple[bool, str, float, Optional[str]]:
        job = JOBS.get(job_id)
        if not job:
            return False, "❌ Профессия не найдена.", 0.0, None

        await self.process_expired_rentals()
        u = await self.ensure_user(user_id)
        now = time.time()

        if u.get("active_job_id") and float(u.get("active_job_ends_at") or 0.0) > now:
            return False, "❌ У вас уже идёт активная рабочая смена!", 0.0, None

        if int(u.get("level") or 1) < int(job["req_level"]):
            return False, f"❌ Нужен {job['req_level']} уровень.", 0.0, None

        if int(u.get("hp") or 0) <= int(job["hp_loss"]):
            return False, "❌ Слишком мало HP! Купите аптечку в Магазине.", 0.0, None

        res_cost = int(job["energy"])
        if job.get("tier") == "basic":
            if int(u.get("energy") or 0) < res_cost:
                return False, f"❌ Недостаточно ⚡️ энергии ({u.get('energy')}/{res_cost}).", 0.0, None
            new_energy = int(u["energy"]) - res_cost
            new_stamina = int(u.get("stamina") or 0)
        else:
            if int(u.get("stamina") or 0) < res_cost:
                return False, f"❌ Недостаточно 💧 выносливости ({u.get('stamina')}/{res_cost}).", 0.0, None
            new_energy = int(u.get("energy") or 0)
            new_stamina = int(u["stamina"]) - res_cost

        rented_ids = await self._get_active_rental_craft_ids(user_id)
        b = self.get_work_bonuses_breakdown(u, job_id, extra_craft_ids=rented_ids)
        duration = max(0.0, round(float(job["duration_sec"]) * float(b["effective_cd_mult"]), 2))

        cd_charges = int(u.get("cd_boost_charges") or 0)
        new_charges = max(0, cd_charges - 1) if cd_charges > 0 else 0
        new_cd_mult = float(u.get("cd_boost_mult") or 1.0) if new_charges > 0 else 1.0

        if duration <= 0.0:
            await self.save_user_fields(
                user_id,
                {
                    "energy": new_energy,
                    "stamina": new_stamina,
                    "cd_boost_charges": new_charges,
                    "cd_boost_mult": new_cd_mult,
                },
            )
            _, instant_text = await self._finalize_job_reward(user_id, job_id, u, rented_ids)
            return True, "Мгновенно", 0.0, instant_text

        await self.save_user_fields(
            user_id,
            {
                "energy": new_energy,
                "stamina": new_stamina,
                "active_job_id": job_id,
                "active_job_ends_at": now + duration,
                "cd_boost_charges": new_charges,
                "cd_boost_mult": new_cd_mult,
            },
        )
        return True, "Смена запущена", duration, None

    async def complete_job_process(self, user_id: int, job_id: str) -> Tuple[bool, str]:
        job = JOBS.get(job_id)
        if not job:
            return False, "❌ Работа не найдена."
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                row = await conn.fetchrow(
                    "SELECT * FROM users WHERE user_id = $1 FOR UPDATE",
                    int(user_id),
                )
                if not row:
                    return False, "❌ Профиль не найден."
                if str(row["active_job_id"] or "") != job_id:
                    return False, "⏳ Смена уже была завершена."
                await conn.execute(
                    "UPDATE users SET active_job_id = '', active_job_ends_at = 0.0 WHERE user_id = $1",
                    int(user_id),
                )
        u = self._decode_user_row(row)
        rented_ids = await self._get_active_rental_craft_ids(user_id)
        return await self._finalize_job_reward(user_id, job_id, u, rented_ids)

    async def _finalize_job_reward(
        self,
        user_id: int,
        job_id: str,
        u: Dict[str, Any],
        rented_ids: List[str],
    ) -> Tuple[bool, str]:
        job = JOBS[job_id]
        hp_loss = int(job["hp_loss"])
        new_hp = max(1, int(u.get("hp") or MAX_HP) - hp_loss)
        await self.save_user_fields(user_id, {"hp": new_hp})

        success = random.uniform(0.0, 100.0) <= float(job["success_chance"])
        if not success:
            return False, f"⚠️ <b>Смена не удалась ({job['emoji']} {job['name']})</b> — потеряно <b>-{hp_loss} HP</b>."

        b = self.get_work_bonuses_breakdown(u, job_id, extra_craft_ids=rented_ids)
        base_pay = random.uniform(float(job["pay_min"]), float(job["pay_max"]))
        payout = round(base_pay * float(b["pay_mult"]), 2)
        xp_gain = int(job["xp_gain"]) * (2 if u.get("has_pass") else 1)

        await self.adjust_balance(user_id, rub_delta=payout, track_earned_rub=True)
        new_lvl, _, leveled_up = await self.add_xp(user_id, xp_gain)
        await self.record_quest_progress(user_id, "work_shifts", amount=1)

        drop_line = ""
        drop_res = job.get("drop_res")
        drop_chance = float(job.get("drop_chance") or 0.0)
        if drop_res in RESOURCES and random.uniform(0.0, 100.0) <= drop_chance:
            await self.give_item(user_id, str(drop_res), 1)
            drop_line = f"\n🎁 Дроп: <b>+1 {RESOURCES[str(drop_res)]['name']}</b>"

        lvl_line = f"\n🎉 <b>Новый уровень: {new_lvl}!</b>" if leveled_up else ""
        msg = (
            f"✅ <b>Смена завершена — {job['emoji']} {job['name']}</b>\n"
            f"💵 Оплата: <b>+{payout:,.2f} ₽</b> (бонус: <b>+{b['pay_bonus_pct']:g}%</b>)\n"
            f"✨ Опыт: <b>+{xp_gain} XP</b> · ❤️ HP: <b>{new_hp}/{u.get('max_hp', MAX_HP)}</b>"
            f"{drop_line}{lvl_line}"
        )
        return True, msg

    # ==================== МАРКЕТ И АРЕНДА ====================

    async def get_market_overview_data(self, user_id: int) -> Tuple[List[Dict[str, Any]], int]:
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            lots = await conn.fetch("SELECT * FROM market_listings ORDER BY listing_id DESC LIMIT 10")
            cnt_row = await conn.fetchrow("SELECT COUNT(*) AS c FROM market_listings WHERE seller_id = $1", int(user_id))
        return [dict(r) for r in lots], int((cnt_row["c"] if cnt_row else 0) or 0)

    async def get_market_lots(self, limit: int = 12) -> List[Dict[str, Any]]:
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            rows = await conn.fetch("SELECT * FROM market_listings ORDER BY listing_id DESC LIMIT $1", int(limit))
        return [dict(r) for r in rows]

    async def get_user_market_lots(self, user_id: int) -> List[Dict[str, Any]]:
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            rows = await conn.fetch("SELECT * FROM market_listings WHERE seller_id = $1 ORDER BY listing_id DESC", int(user_id))
        return [dict(r) for r in rows]

    async def add_market_listing(
        self,
        user_id: int,
        category: str,
        item_id: str,
        qty: int,
        price_rub: float,
    ) -> Tuple[bool, str]:
        price = round(float(price_rub), 2)
        if price <= 0:
            return False, "❌ Цена должна быть больше 0."
        count = max(1, int(qty))

        pool = await self.get_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                cnt_row = await conn.fetchrow("SELECT COUNT(*) AS c FROM market_listings WHERE seller_id = $1", int(user_id))
                if int((cnt_row["c"] if cnt_row else 0) or 0) >= MARKET_MAX_LOTS:
                    return False, f"❌ Лимит активных лотов на маркете ({MARKET_MAX_LOTS})."

                row = await conn.fetchrow("SELECT * FROM users WHERE user_id = $1 FOR UPDATE", int(user_id))
                if not row:
                    return False, "❌ Профиль не найден."
                u = self._decode_user_row(row)

                if category == "car":
                    cars = list(u.get("cars") or [])
                    cfg = CARS.get(item_id)
                    if not cfg or item_id not in cars:
                        return False, "❌ Автомобиль не найден в гараже."
                    cars.remove(item_id)
                    item_name = cfg["name"]
                    count = 1
                    await conn.execute("UPDATE users SET cars_json = $2 WHERE user_id = $1", int(user_id), json.dumps(cars, ensure_ascii=False))
                elif category == "house":
                    houses = dict(u.get("houses") or {})
                    cfg = HOUSES.get(item_id)
                    have = int(houses.get(item_id, 0))
                    if not cfg or have < count:
                        return False, "❌ Недостаточно недвижимости для выставления."
                    houses[item_id] = have - count
                    if houses[item_id] <= 0:
                        houses.pop(item_id, None)
                    item_name = cfg["class_name"]
                    await conn.execute("UPDATE users SET houses_json = $2 WHERE user_id = $1", int(user_id), json.dumps(houses, ensure_ascii=False))
                else:
                    inv = dict(u.get("inventory") or {})
                    cat = get_all_items_catalog().get(item_id)
                    have = int(inv.get(item_id, 0))
                    if not cat or have < count:
                        return False, "❌ Недостаточно предметов в инвентаре."
                    inv[item_id] = have - count
                    if inv[item_id] <= 0:
                        inv.pop(item_id, None)
                    item_name = cat["name"]
                    category = "inv"
                    await conn.execute("UPDATE users SET inventory_json = $2 WHERE user_id = $1", int(user_id), json.dumps(inv, ensure_ascii=False))

                lot_row = await conn.fetchrow(
                    """
                    INSERT INTO market_listings (seller_id, category, item_id, item_name, qty, price_rub, created_at)
                    VALUES ($1, $2, $3, $4, $5, $6, $7)
                    RETURNING listing_id
                    """,
                    int(user_id),
                    category,
                    item_id,
                    item_name,
                    count,
                    price,
                    time.time(),
                )
        lot_id = int(lot_row["listing_id"]) if lot_row else 0
        return True, f"🛍 Лот <b>#{lot_id}</b> ({item_name} x{count}) выставлен за <b>{price:,.0f} ₽</b>!"

    async def buy_market_listing(self, buyer_id: int, listing_id: int) -> Tuple[bool, str]:
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                lot = await conn.fetchrow("SELECT * FROM market_listings WHERE listing_id = $1 FOR UPDATE", int(listing_id))
                if not lot:
                    return False, "❌ Лот не найден или уже выкуплен."
                seller_id = int(lot["seller_id"])
                if seller_id == int(buyer_id):
                    return False, "❌ Нельзя выкупить собственный лот."
                price = round(float(lot["price_rub"]), 2)
                buyer = await conn.fetchrow("SELECT * FROM users WHERE user_id = $1 FOR UPDATE", int(buyer_id))
                if not buyer or float(buyer["rub"] or 0.0) < price:
                    return False, "❌ Недостаточно рублей на балансе."

                await conn.execute("DELETE FROM market_listings WHERE listing_id = $1", int(listing_id))
                await conn.execute("UPDATE users SET rub = ROUND((rub - $2)::numeric, 2) WHERE user_id = $1", int(buyer_id), price)

                fee = round(price * MARKET_FEE_RATE, 2)
                seller_payout = round(price - fee, 2)
                await conn.execute(
                    "UPDATE users SET rub = ROUND((rub + $2)::numeric, 2), earned_rub = ROUND((earned_rub + $2)::numeric, 2) WHERE user_id = $1",
                    seller_id,
                    seller_payout,
                )
                if fee > 0:
                    await conn.execute(
                        "INSERT INTO biz_treasury (biz_id, balance_rub) VALUES ('biz_market', $1) ON CONFLICT (biz_id) DO UPDATE SET balance_rub = biz_treasury.balance_rub + $1",
                        fee,
                    )

                b_dec = self._decode_user_row(buyer)
                cat_kind = str(lot["category"])
                item_id = str(lot["item_id"])
                qty = int(lot["qty"] or 1)
                if cat_kind == "car":
                    cars = list(b_dec.get("cars") or [])
                    cars.extend([item_id] * qty)
                    await conn.execute("UPDATE users SET cars_json = $2 WHERE user_id = $1", int(buyer_id), json.dumps(cars, ensure_ascii=False))
                elif cat_kind == "house":
                    houses = dict(b_dec.get("houses") or {})
                    houses[item_id] = int(houses.get(item_id, 0)) + qty
                    await conn.execute("UPDATE users SET houses_json = $2 WHERE user_id = $1", int(buyer_id), json.dumps(houses, ensure_ascii=False))
                else:
                    inv = dict(b_dec.get("inventory") or {})
                    inv[item_id] = int(inv.get(item_id, 0)) + qty
                    await conn.execute("UPDATE users SET inventory_json = $2 WHERE user_id = $1", int(buyer_id), json.dumps(inv, ensure_ascii=False))

        return True, f"✅ Вы купили <b>{lot['item_name']} x{lot['qty']}</b> за <b>{price:,.0f} ₽</b>!"

    async def cancel_market_listing(self, user_id: int, listing_id: int) -> Tuple[bool, str]:
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                lot = await conn.fetchrow("SELECT * FROM market_listings WHERE listing_id = $1 FOR UPDATE", int(listing_id))
                if not lot:
                    return False, "❌ Лот не найден."
                if int(lot["seller_id"]) != int(user_id):
                    return False, "❌ Это не ваш лот."
                u_row = await conn.fetchrow("SELECT * FROM users WHERE user_id = $1 FOR UPDATE", int(user_id))
                if not u_row:
                    return False, "❌ Профиль не найден."
                await conn.execute("DELETE FROM market_listings WHERE listing_id = $1", int(listing_id))
                u = self._decode_user_row(u_row)
                cat_kind = str(lot["category"])
                item_id = str(lot["item_id"])
                qty = int(lot["qty"] or 1)
                if cat_kind == "car":
                    cars = list(u.get("cars") or [])
                    cars.extend([item_id] * qty)
                    await conn.execute("UPDATE users SET cars_json = $2 WHERE user_id = $1", int(user_id), json.dumps(cars, ensure_ascii=False))
                elif cat_kind == "house":
                    houses = dict(u.get("houses") or {})
                    houses[item_id] = int(houses.get(item_id, 0)) + qty
                    await conn.execute("UPDATE users SET houses_json = $2 WHERE user_id = $1", int(user_id), json.dumps(houses, ensure_ascii=False))
                else:
                    inv = dict(u.get("inventory") or {})
                    inv[item_id] = int(inv.get(item_id, 0)) + qty
                    await conn.execute("UPDATE users SET inventory_json = $2 WHERE user_id = $1", int(user_id), json.dumps(inv, ensure_ascii=False))
        return True, f"🗑 Лот <b>#{listing_id}</b> снят с продажи и возвращён."

    async def create_rental(self, owner_id: int, item_id: str, price_per_hour_rub: float, duration_hours: int) -> Tuple[bool, str]:
        pph = round(float(price_per_hour_rub), 2)
        hours = int(duration_hours)
        if pph <= 0:
            return False, "❌ Цена за час должна быть больше 0."
        if not (RENTAL_MIN_HOURS <= hours <= RENTAL_MAX_HOURS):
            return False, f"❌ Срок аренды должен быть от {RENTAL_MIN_HOURS} до {RENTAL_MAX_HOURS} ч."

        cat = get_all_items_catalog().get(item_id)
        if not cat or cat.get("kind") != "craft":
            return False, "❌ В аренду можно сдавать только крафт-предметы."

        ok_t, err_t = await self.take_item(owner_id, item_id, 1)
        if not ok_t:
            return False, err_t

        pool = await self.get_pool()
        async with pool.acquire() as conn:
            row = await conn.fetchrow(
                """
                INSERT INTO rentals (owner_id, item_id, item_name, price_per_hour_rub, duration_hours, status)
                VALUES ($1, $2, $3, $4, $5, 'open')
                RETURNING rental_id
                """,
                int(owner_id),
                item_id,
                cat["name"],
                pph,
                hours,
            )
        rid = int(row["rental_id"]) if row else 0
        return True, f"🔑 Предложение аренды <b>#{rid}</b> ({cat['name']}) создано: <b>{pph:,.0f} ₽/ч</b> на <b>{hours} ч.</b>"

    async def take_rental(self, renter_id: int, rental_id: int) -> Tuple[bool, str]:
        pool = await self.get_pool()
        now = time.time()
        async with pool.acquire() as conn:
            async with conn.transaction():
                r = await conn.fetchrow("SELECT * FROM rentals WHERE rental_id = $1 FOR UPDATE", int(rental_id))
                if not r or str(r["status"]) != "open":
                    return False, "❌ Предложение аренды недоступно."
                owner_id = int(r["owner_id"])
                if owner_id == int(renter_id):
                    return False, "❌ Нельзя арендовать свой собственный предмет."
                total = round(float(r["price_per_hour_rub"]) * int(r["duration_hours"]), 2)
                buyer = await conn.fetchrow("SELECT rub FROM users WHERE user_id = $1 FOR UPDATE", int(renter_id))
                if not buyer or float(buyer["rub"] or 0.0) < total:
                    return False, "❌ Недостаточно рублей для оплаты аренды."

                ends_at = now + int(r["duration_hours"]) * 3600.0
                await conn.execute("UPDATE users SET rub = ROUND((rub - $2)::numeric, 2) WHERE user_id = $1", int(renter_id), total)
                await conn.execute(
                    "UPDATE users SET rub = ROUND((rub + $2)::numeric, 2), earned_rub = ROUND((earned_rub + $2)::numeric, 2) WHERE user_id = $1",
                    owner_id,
                    total,
                )
                await conn.execute(
                    "UPDATE rentals SET renter_id = $2, status = 'active', ends_at = $3 WHERE rental_id = $1",
                    int(rental_id),
                    int(renter_id),
                    ends_at,
                )
        return True, f"🔑 Вы взяли в аренду <b>{r['item_name']}</b> на <b>{r['duration_hours']} ч.</b> за <b>{total:,.0f} ₽</b>!"

    async def process_expired_rentals(self) -> None:
        pool = await self.get_pool()
        now = time.time()
        async with pool.acquire() as conn:
            async with conn.transaction():
                rows = await conn.fetch("SELECT * FROM rentals WHERE status = 'active' AND ends_at <= $1 FOR UPDATE", now)
                for r in rows:
                    owner_id = int(r["owner_id"])
                    item_id = str(r["item_id"])
                    await conn.execute("UPDATE rentals SET status = 'finished' WHERE rental_id = $1", int(r["rental_id"]))
                    u_row = await conn.fetchrow("SELECT inventory_json FROM users WHERE user_id = $1 FOR UPDATE", owner_id)
                    if u_row:
                        inv = json.loads(u_row["inventory_json"] or "{}")
                        inv[item_id] = int(inv.get(item_id, 0)) + 1
                        await conn.execute("UPDATE users SET inventory_json = $2 WHERE user_id = $1", owner_id, json.dumps(inv, ensure_ascii=False))

    # ==================== АУКЦИОН ====================

    async def create_auction_lot(
        self,
        seller_id: int,
        item_type: str,
        item_id: str,
        currency: str,
        min_price: float,
    ) -> Tuple[bool, str]:
        mp = round(float(min_price), 2)
        if mp <= 0:
            return False, "❌ Минимальная цена должна быть больше 0."
        curr = "USD" if str(currency).upper() == "USD" else "RUB"

        pool = await self.get_pool()
        now = time.time()
        async with pool.acquire() as conn:
            async with conn.transaction():
                row = await conn.fetchrow("SELECT * FROM users WHERE user_id = $1 FOR UPDATE", int(seller_id))
                if not row:
                    return False, "❌ Профиль не найден."
                u = self._decode_user_row(row)

                if item_type == "biz":
                    b_cfg = BUSINESSES.get(item_id)
                    owned = dict(u.get("businesses") or {})
                    if not b_cfg or not b_cfg.get("limited") or int(owned.get(item_id, 0)) <= 0:
                        return False, "❌ На аукцион можно выставлять только принадлежащие вам лимитированные бизнесы."
                    owned.pop(item_id, None)
                    lvls = dict(u.get("biz_levels") or {})
                    lvls.pop(item_id, None)
                    acq = dict(u.get("biz_acquired") or {})
                    acq.pop(item_id, None)
                    paid = dict(u.get("biz_auction_paid") or {})
                    paid.pop(item_id, None)
                    item_name = f"{b_cfg['emoji']} {b_cfg['name']}"
                    await conn.execute(
                        """
                        UPDATE users
                        SET businesses_json = $2, biz_levels_json = $3,
                            biz_acquired_json = $4, biz_auction_paid_json = $5
                        WHERE user_id = $1
                        """,
                        int(seller_id),
                        json.dumps(owned, ensure_ascii=False),
                        json.dumps(lvls, ensure_ascii=False),
                        json.dumps(acq, ensure_ascii=False),
                        json.dumps(paid, ensure_ascii=False),
                    )
                elif item_type == "craft":
                    cat = get_all_items_catalog().get(item_id)
                    inv = dict(u.get("inventory") or {})
                    if not cat or cat.get("kind") != "craft" or int(inv.get(item_id, 0)) <= 0:
                        return False, "❌ Крафт-предмет не найден в инвентаре."
                    have = int(inv[item_id])
                    if have > 1:
                        inv[item_id] = have - 1
                    else:
                        inv.pop(item_id, None)
                    item_name = cat["name"]
                    await conn.execute("UPDATE users SET inventory_json = $2 WHERE user_id = $1", int(seller_id), json.dumps(inv, ensure_ascii=False))
                else:
                    return False, "❌ Недопустимый тип лота для аукциона."

                a_row = await conn.fetchrow(
                    """
                    INSERT INTO auctions (seller_id, item_type, item_id, item_name, currency, min_price, current_bid, ends_at, status)
                    VALUES ($1, $2, $3, $4, $5, $6, 0.0, $7, 'active')
                    RETURNING auction_id
                    """,
                    int(seller_id),
                    item_type,
                    item_id,
                    item_name,
                    curr,
                    mp,
                    now + AUCTION_DURATION_SEC,
                )
        aid = int(a_row["auction_id"]) if a_row else 0
        sym = "$" if curr == "USD" else "₽"
        return True, f"🏛 Лот <b>#{aid}</b> ({item_name}) выставлен на 48 ч. со стартовой цены <b>{mp:,.2f} {sym}</b>!"

    async def place_auction_bid(self, bidder_id: int, auc_id: int, amount: float) -> Tuple[bool, str, Optional[int], Optional[int]]:
        bid_amt = round(float(amount), 2)
        if bid_amt <= 0:
            return False, "❌ Ставка должна быть больше 0.", None, None

        pool = await self.get_pool()
        now = time.time()
        async with pool.acquire() as conn:
            async with conn.transaction():
                lot = await conn.fetchrow("SELECT * FROM auctions WHERE auction_id = $1 FOR UPDATE", int(auc_id))
                if not lot or str(lot["status"]) != "active":
                    return False, "❌ Аукцион не найден или уже завершён.", None, None
                if float(lot["ends_at"]) <= now:
                    return False, "❌ Время торгов по этому лоту уже истекло.", None, None
                seller_id = int(lot["seller_id"])
                if seller_id != 0 and seller_id == int(bidder_id):
                    return False, "❌ Нельзя делать ставку на собственный лот.", None, None

                item_type = str(lot["item_type"])
                item_id = str(lot["item_id"])
                if item_type == "biz" and BUSINESSES.get(item_id, {}).get("limited"):
                    b_row = await conn.fetchrow("SELECT biz_cooldowns_json FROM users WHERE user_id = $1 FOR UPDATE", int(bidder_id))
                    if b_row:
                        cds = json.loads(b_row["biz_cooldowns_json"] or "{}")
                        cd_until = float(cds.get(item_id) or 0.0)
                        if cd_until > now:
                            rem_d = max(1, int((cd_until - now + 86399) // 86400))
                            return False, f"❌ Вы уже владели этим лимитированным бизнесом. Повторная покупка доступна через <b>{rem_d} дн.</b>", None, None

                curr = str(lot["currency"] or "RUB")
                sym = "$" if curr == "USD" else "₽"
                cur_bid = float(lot["current_bid"] or 0.0)
                min_p = float(lot["min_price"] or 0.0)
                req_min = min_p if cur_bid <= 0 else round(cur_bid * AUCTION_MIN_OUTBID_MULT, 2)
                if bid_amt < req_min:
                    return False, f"❌ Минимальная ставка по лоту: <b>{req_min:,.2f} {sym}</b>.", None, None

                bidder = await conn.fetchrow("SELECT rub, usd FROM users WHERE user_id = $1 FOR UPDATE", int(bidder_id))
                if not bidder:
                    return False, "❌ Профиль не найден.", None, None

                bal_col = "usd" if curr == "USD" else "rub"
                if float(bidder[bal_col] or 0.0) < bid_amt:
                    return False, f"❌ Недостаточно средств ({sym}) для ставки.", None, None

                prev_bidder_id = int(lot["highest_bidder_id"]) if lot["highest_bidder_id"] else None
                if prev_bidder_id and cur_bid > 0:
                    await conn.execute(
                        f"UPDATE users SET {bal_col} = ROUND(({bal_col} + $2)::numeric, 2) WHERE user_id = $1",
                        prev_bidder_id,
                        cur_bid,
                    )

                await conn.execute(
                    f"UPDATE users SET {bal_col} = ROUND(({bal_col} - $2)::numeric, 2) WHERE user_id = $1",
                    int(bidder_id),
                    bid_amt,
                )
                await conn.execute(
                    "UPDATE auctions SET current_bid = $2, highest_bidder_id = $3 WHERE auction_id = $1",
                    int(auc_id),
                    bid_amt,
                    int(bidder_id),
                )

        return True, f"🔨 Ваша ставка <b>{bid_amt:,.2f} {sym}</b> принята по лоту <b>#{auc_id}</b>!", int(bidder_id), prev_bidder_id

    async def settle_expired_auctions(self) -> List[Dict[str, Any]]:
        pool = await self.get_pool()
        now = time.time()
        notes: List[Dict[str, Any]] = []
        async with pool.acquire() as conn:
            async with conn.transaction():
                lots = await conn.fetch("SELECT * FROM auctions WHERE status = 'active' AND ends_at <= $1 FOR UPDATE", now)
                for lot in lots:
                    aid = int(lot["auction_id"])
                    seller_id = int(lot["seller_id"])
                    winner_id = int(lot["highest_bidder_id"]) if lot["highest_bidder_id"] else None
                    win_bid = round(float(lot["current_bid"] or 0.0), 2)
                    curr = str(lot["currency"] or "RUB")
                    sym = "$" if curr == "USD" else "₽"
                    item_type = str(lot["item_type"])
                    item_id = str(lot["item_id"])
                    item_name = str(lot["item_name"])

                    await conn.execute("UPDATE auctions SET status = 'finished' WHERE auction_id = $1", aid)

                    if winner_id and win_bid > 0:
                        bal_col = "usd" if curr == "USD" else "rub"
                        if seller_id > 0:
                            if bal_col == "rub":
                                await conn.execute(
                                    "UPDATE users SET rub = ROUND((rub + $2)::numeric, 2), earned_rub = ROUND((earned_rub + $2)::numeric, 2) WHERE user_id = $1",
                                    seller_id,
                                    win_bid,
                                )
                            else:
                                await conn.execute(
                                    "UPDATE users SET usd = ROUND((usd + $2)::numeric, 2) WHERE user_id = $1",
                                    seller_id,
                                    win_bid,
                                )

                        w_row = await conn.fetchrow("SELECT * FROM users WHERE user_id = $1 FOR UPDATE", winner_id)
                        if w_row:
                            w = self._decode_user_row(w_row)
                            if item_type == "biz":
                                owned = dict(w.get("businesses") or {})
                                owned[item_id] = 1
                                lvls = dict(w.get("biz_levels") or {})
                                lvls[item_id] = int(lvls.get(item_id, 1))
                                acq = dict(w.get("biz_acquired") or {})
                                acq[item_id] = now
                                paid = dict(w.get("biz_auction_paid") or {})
                                paid_rub = round(win_bid * RUB_PER_USD, 2) if curr == "USD" else win_bid
                                paid[item_id] = paid_rub
                                await conn.execute(
                                    """
                                    UPDATE users
                                    SET businesses_json = $2, biz_levels_json = $3,
                                        biz_acquired_json = $4, biz_auction_paid_json = $5
                                    WHERE user_id = $1
                                    """,
                                    winner_id,
                                    json.dumps(owned, ensure_ascii=False),
                                    json.dumps(lvls, ensure_ascii=False),
                                    json.dumps(acq, ensure_ascii=False),
                                    json.dumps(paid, ensure_ascii=False),
                                )
                            else:
                                inv = dict(w.get("inventory") or {})
                                inv[item_id] = int(inv.get(item_id, 0)) + 1
                                await conn.execute("UPDATE users SET inventory_json = $2 WHERE user_id = $1", winner_id, json.dumps(inv, ensure_ascii=False))

                        notes.append({"user_id": winner_id, "text": f"🏆 Вы выиграли аукцион по лоту <b>#{aid}</b> ({item_name}) за <b>{win_bid:,.2f} {sym}</b>!"})
                        if seller_id > 0:
                            notes.append({"user_id": seller_id, "text": f"💰 Лот <b>#{aid}</b> ({item_name}) продан на аукционе за <b>{win_bid:,.2f} {sym}</b>!"})
                    else:
                        if seller_id > 0:
                            s_row = await conn.fetchrow("SELECT * FROM users WHERE user_id = $1 FOR UPDATE", seller_id)
                            if s_row:
                                s = self._decode_user_row(s_row)
                                if item_type == "biz":
                                    owned = dict(s.get("businesses") or {})
                                    owned[item_id] = 1
                                    lvls = dict(s.get("biz_levels") or {})
                                    lvls[item_id] = int(lvls.get(item_id, 1))
                                    acq = dict(s.get("biz_acquired") or {})
                                    acq[item_id] = now
                                    await conn.execute(
                                        "UPDATE users SET businesses_json = $2, biz_levels_json = $3, biz_acquired_json = $4 WHERE user_id = $1",
                                        seller_id,
                                        json.dumps(owned, ensure_ascii=False),
                                        json.dumps(lvls, ensure_ascii=False),
                                        json.dumps(acq, ensure_ascii=False),
                                    )
                                else:
                                    inv = dict(s.get("inventory") or {})
                                    inv[item_id] = int(inv.get(item_id, 0)) + 1
                                    await conn.execute("UPDATE users SET inventory_json = $2 WHERE user_id = $1", seller_id, json.dumps(inv, ensure_ascii=False))
                            notes.append({"user_id": seller_id, "text": f"↩️ Аукцион по лоту <b>#{aid}</b> ({item_name}) завершился без ставок — лот возвращён."})
        return notes

    # ==================== БИЗНЕСЫ И СЛЁТ ЧЕРЕЗ 14 ДНЕЙ ====================

    async def process_expired_limited_businesses(self) -> List[Dict[str, Any]]:
        pool = await self.get_pool()
        now = time.time()
        notes: List[Dict[str, Any]] = []
        async with pool.acquire() as conn:
            async with conn.transaction():
                rows = await conn.fetch("SELECT * FROM users FOR UPDATE")
                for row in rows:
                    u = self._decode_user_row(row)
                    uid = int(u["user_id"])
                    owned = dict(u.get("businesses") or {})
                    lvls = dict(u.get("biz_levels") or {})
                    acq = dict(u.get("biz_acquired") or {})
                    paid = dict(u.get("biz_auction_paid") or {})
                    cds = dict(u.get("biz_cooldowns") or {})
                    changed = False

                    for bid in LIMITED_BIZ_IDS:
                        if int(owned.get(bid, 0)) <= 0:
                            continue
                        acq_ts = float(acq.get(bid) or 0.0)
                        if acq_ts <= 0:
                            acq[bid] = now
                            changed = True
                            continue
                        if (now - acq_ts) >= LIMITED_BIZ_DURATION_SEC:
                            cfg = BUSINESSES.get(bid) or {}
                            b_name = f"{cfg.get('emoji', '🏢')} {cfg.get('name', bid)}"

                            t_row = await conn.fetchrow("SELECT balance_rub FROM biz_treasury WHERE biz_id = $1 FOR UPDATE", bid)
                            tr_amt = round(float(t_row["balance_rub"] or 0.0), 2) if t_row else 0.0
                            if tr_amt > 0:
                                await conn.execute("UPDATE biz_treasury SET balance_rub = 0.0 WHERE biz_id = $1", bid)

                            auc_bid_rub = float(paid.get(bid) or 0.0)
                            refund_50 = round(auc_bid_rub * LIMITED_BIZ_AUCTION_REFUND_RATE, 2) if auc_bid_rub > 0 else 0.0
                            total_payout = round(tr_amt + refund_50, 2)

                            if total_payout > 0:
                                await conn.execute(
                                    "UPDATE users SET rub = ROUND((rub + $2)::numeric, 2), earned_rub = ROUND((earned_rub + $2)::numeric, 2) WHERE user_id = $1",
                                    uid,
                                    total_payout,
                                )

                            owned.pop(bid, None)
                            lvls.pop(bid, None)
                            acq.pop(bid, None)
                            paid.pop(bid, None)
                            cds[bid] = now + LIMITED_BIZ_COOLDOWN_SEC
                            changed = True

                            notes.append(
                                {
                                    "user_id": uid,
                                    "text": (
                                        f"⏳ Прошло 14 дней владения — лимитированный бизнес <b>{b_name}</b> слетел.\n"
                                        f"💰 Возвращено на баланс: <b>+{total_payout:,.2f} ₽</b> "
                                        f"(казна: <b>{tr_amt:,.2f} ₽</b> + 50% ставки аукциона: <b>{refund_50:,.2f} ₽</b>).\n"
                                        f"🔒 Повторно купить именно этот бизнес можно будет через <b>21 день</b>."
                                    ),
                                }
                            )

                    if changed:
                        await conn.execute(
                            """
                            UPDATE users
                            SET businesses_json = $2, biz_levels_json = $3, biz_acquired_json = $4,
                                biz_auction_paid_json = $5, biz_cooldowns_json = $6
                            WHERE user_id = $1
                            """,
                            uid,
                            json.dumps(owned, ensure_ascii=False),
                            json.dumps(lvls, ensure_ascii=False),
                            json.dumps(acq, ensure_ascii=False),
                            json.dumps(paid, ensure_ascii=False),
                            json.dumps(cds, ensure_ascii=False),
                        )
            await self._seed_job_auctions(conn)
        return notes

    async def buy_business(self, user_id: int, biz_id: str) -> Tuple[bool, str]:
        cfg = BUSINESSES.get(biz_id)
        if not cfg:
            return False, "❌ Бизнес не найден."
        if cfg.get("auction_only"):
            return False, "❌ Этот бизнес приобретается только через Аукцион."
        price = round(float(cfg["price_rub"]), 2)
        is_limited = bool(cfg.get("limited"))
        now = time.time()

        pool = await self.get_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                u_row = await conn.fetchrow("SELECT * FROM users WHERE user_id = $1 FOR UPDATE", int(user_id))
                if not u_row:
                    return False, "❌ Профиль не найден."
                u = self._decode_user_row(u_row)
                if float(u.get("rub") or 0.0) < price:
                    return False, "❌ Недостаточно рублей для покупки бизнеса."

                owned = dict(u.get("businesses") or {})
                lvls = dict(u.get("biz_levels") or {})
                acq = dict(u.get("biz_acquired") or {})
                cds = dict(u.get("biz_cooldowns") or {})

                if is_limited:
                    cd_until = float(cds.get(biz_id) or 0.0)
                    if cd_until > now:
                        rem_d = max(1, int((cd_until - now + 86399) // 86400))
                        return False, f"❌ Вы уже владели этим лимитированным бизнесом. Повторно купить его можно через <b>{rem_d} дн.</b>"

                    all_rows = await conn.fetch("SELECT user_id, businesses_json FROM users FOR UPDATE")
                    for r in all_rows:
                        b_map = json.loads(r["businesses_json"] or "{}")
                        if int(b_map.get(biz_id, 0)) > 0:
                            return False, "❌ Этот лимитированный бизнес уже принадлежит другому игроку."
                    active_auc = await conn.fetchrow(
                        "SELECT 1 FROM auctions WHERE status = 'active' AND item_type = 'biz' AND item_id = $1 FOR UPDATE",
                        biz_id,
                    )
                    if active_auc:
                        return False, "❌ Этот лимитированный бизнес сейчас выставлен на аукцион."
                    owned[biz_id] = 1
                    lvls[biz_id] = int(lvls.get(biz_id, 1))
                    acq[biz_id] = now
                else:
                    cur_cnt = int(owned.get(biz_id, 0))
                    if cur_cnt >= MAX_REGULAR_BIZ_PER_USER:
                        return False, f"❌ Достигнут лимит ({MAX_REGULAR_BIZ_PER_USER} шт.) этого бизнеса на аккаунт."
                    owned[biz_id] = cur_cnt + 1
                    lvls[biz_id] = int(lvls.get(biz_id, 1))

                await conn.execute(
                    """
                    UPDATE users
                    SET rub = ROUND((rub - $2)::numeric, 2),
                        businesses_json = $3,
                        biz_levels_json = $4,
                        biz_acquired_json = $5,
                        biz_cooldowns_json = $6
                    WHERE user_id = $1
                    """,
                    int(user_id),
                    price,
                    json.dumps(owned, ensure_ascii=False),
                    json.dumps(lvls, ensure_ascii=False),
                    json.dumps(acq, ensure_ascii=False),
                    json.dumps(cds, ensure_ascii=False),
                )
        return True, f"🏢 Вы приобрели <b>{cfg['emoji']} {cfg['name']}</b> за <b>{price:,.0f} ₽</b>!"

    async def upgrade_business(self, user_id: int, biz_id: str) -> Tuple[bool, str]:
        cfg = BUSINESSES.get(biz_id)
        if not cfg:
            return False, "❌ Бизнес не найден."
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                u_row = await conn.fetchrow("SELECT * FROM users WHERE user_id = $1 FOR UPDATE", int(user_id))
                if not u_row:
                    return False, "❌ Профиль не найден."
                u = self._decode_user_row(u_row)
                owned = dict(u.get("businesses") or {})
                if int(owned.get(biz_id, 0)) <= 0:
                    return False, "❌ У вас нет этого бизнеса."
                lvls = dict(u.get("biz_levels") or {})
                cur_lvl = int(lvls.get(biz_id, 1))
                if cur_lvl >= MAX_BIZ_UPGRADE_LEVEL:
                    return False, f"❌ Максимальный уровень бизнеса ({MAX_BIZ_UPGRADE_LEVEL}) уже достигнут."
                cost = round(float(cfg["price_rub"]) * 0.45 * cur_lvl, 2)
                if float(u.get("rub") or 0.0) < cost:
                    return False, f"❌ Нужно <b>{cost:,.0f} ₽</b> для прокачки до {cur_lvl + 1} ур."

                lvls[biz_id] = cur_lvl + 1
                await conn.execute(
                    "UPDATE users SET rub = ROUND((rub - $2)::numeric, 2), biz_levels_json = $3 WHERE user_id = $1",
                    int(user_id),
                    cost,
                    json.dumps(lvls, ensure_ascii=False),
                )
        return True, f"📈 Бизнес <b>{cfg['name']}</b> прокачан до <b>{cur_lvl + 1} ур.</b> (-{cost:,.0f} ₽)!"

    async def get_limited_businesses_overview(self, biz_ids: Optional[List[str]] = None) -> List[Dict[str, Any]]:
        target_ids = biz_ids if biz_ids is not None else STOREFRONT_LIMITED_BIZ_IDS
        users = await self.get_all_users()
        now = time.time()
        owner_by_biz: Dict[str, Dict[str, Any]] = {}
        for u in users:
            owned = u.get("businesses") or {}
            lvls = u.get("biz_levels") or {}
            acq = u.get("biz_acquired") or {}
            for bid in target_ids:
                if int(owned.get(bid, 0)) > 0:
                    acq_ts = float(acq.get(bid) or now)
                    left_sec = max(0.0, LIMITED_BIZ_DURATION_SEC - (now - acq_ts))
                    owner_by_biz[bid] = {
                        "owner_id": int(u["user_id"]),
                        "owner_name": str(u["full_name"]),
                        "level": int(lvls.get(bid, 1)),
                        "left_sec": left_sec,
                    }

        out: List[Dict[str, Any]] = []
        for bid in target_ids:
            cfg = BUSINESSES[bid]
            tr = await self.get_biz_treasury(bid)
            info = owner_by_biz.get(bid) or {}
            out.append(
                {
                    "biz_id": bid,
                    "name": cfg["name"],
                    "emoji": cfg["emoji"],
                    "price_rub": float(cfg["price_rub"]),
                    "treasury_rub": tr,
                    "owner_id": info.get("owner_id"),
                    "owner_name": info.get("owner_name"),
                    "level": info.get("level", 1),
                    "left_sec": info.get("left_sec", 0.0),
                }
            )
        return out

    # ==================== КАЗИНО: БЛЭКДЖЕК И КОСТИ ====================

    @staticmethod
    def _build_shuffled_deck() -> List[str]:
        deck = [f"{rank}{suit}" for suit in BJ_SUITS for rank, _ in BJ_RANKS]
        random.shuffle(deck)
        return deck

    async def start_blackjack_game(self, user_id: int, bet_rub: float) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
        bet = round(float(bet_rub), 2)
        if bet < 100:
            return False, "❌ Минимальная ставка в Блэкджек: <b>100 ₽</b>.", None

        pool = await self.get_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                active = await conn.fetchrow("SELECT * FROM blackjack_games WHERE user_id = $1 FOR UPDATE", int(user_id))
                if active and str(active["status"]) == "playing":
                    return False, "❌ У вас уже есть незавершённая партия в Блэкджек.", None

                u_row = await conn.fetchrow("SELECT rub FROM users WHERE user_id = $1 FOR UPDATE", int(user_id))
                if not u_row or float(u_row["rub"] or 0.0) < bet:
                    return False, "❌ Недостаточно рублей для ставки.", None

                await conn.execute("UPDATE users SET rub = ROUND((rub - $2)::numeric, 2) WHERE user_id = $1", int(user_id), bet)
                deck = self._build_shuffled_deck()
                p_cards = [deck.pop(), deck.pop()]
                d_cards = [deck.pop(), deck.pop()]

                p_val = _bj_hand_value(p_cards)
                d_val = _bj_hand_value(d_cards)

                if p_val == 21:
                    payout = round(bet * 2.5, 2)
                    await conn.execute(
                        "UPDATE users SET rub = ROUND((rub + $2)::numeric, 2), earned_rub = ROUND((earned_rub + $2)::numeric, 2) WHERE user_id = $1",
                        int(user_id),
                        payout,
                    )
                    await conn.execute("DELETE FROM blackjack_games WHERE user_id = $1", int(user_id))
                    text = (
                        f"🃏 <b>Блэкджек! Натуральный 21!</b>\n"
                        f"Ваши карты: {_fmt_bj_cards(p_cards)} (<b>{p_val}</b>)\n"
                        f"Карты дилера: {_fmt_bj_cards(d_cards)} (<b>{d_val}</b>)\n"
                        f"🏆 Выигрыш: <b>+{payout:,.2f} ₽</b>"
                    )
                    return True, text, {"finished": True}

                await conn.execute(
                    """
                    INSERT INTO blackjack_games (user_id, bet_rub, deck_json, player_cards_json, dealer_cards_json, can_double, status)
                    VALUES ($1, $2, $3, $4, $5, TRUE, 'playing')
                    ON CONFLICT (user_id) DO UPDATE SET
                        bet_rub = EXCLUDED.bet_rub,
                        deck_json = EXCLUDED.deck_json,
                        player_cards_json = EXCLUDED.player_cards_json,
                        dealer_cards_json = EXCLUDED.dealer_cards_json,
                        can_double = EXCLUDED.can_double,
                        status = EXCLUDED.status
                    """,
                    int(user_id),
                    bet,
                    json.dumps(deck),
                    json.dumps(p_cards),
                    json.dumps(d_cards),
                )

        text = (
            f"🃏 <b>Блэкджек</b> · Ставка: <b>{bet:,.2f} ₽</b>\n"
            f"Ваши карты: {_fmt_bj_cards(p_cards)} (<b>{p_val}</b>)\n"
            f"Открытая карта дилера: <code>{d_cards[0]}</code>"
        )
        return True, text, {"finished": False, "can_double": True}

    async def hit_blackjack_game(self, user_id: int) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                g = await conn.fetchrow("SELECT * FROM blackjack_games WHERE user_id = $1 FOR UPDATE", int(user_id))
                if not g or str(g["status"]) != "playing":
                    return False, "Партия уже завершена.", None

                deck = json.loads(g["deck_json"] or "[]")
                p_cards = json.loads(g["player_cards_json"] or "[]")
                d_cards = json.loads(g["dealer_cards_json"] or "[]")
                bet = float(g["bet_rub"] or 0.0)

                if deck:
                    p_cards.append(deck.pop())
                p_val = _bj_hand_value(p_cards)

                if p_val > 21:
                    await conn.execute("DELETE FROM blackjack_games WHERE user_id = $1", int(user_id))
                    text = (
                        f"💥 <b>Перебор ({p_val})!</b>\n"
                        f"Ваши карты: {_fmt_bj_cards(p_cards)}\n"
                        f"Потеряно: <b>-{bet:,.2f} ₽</b>"
                    )
                    return True, text, {"finished": True}

                if p_val == 21:
                    return await self._resolve_dealer_turn(conn, int(user_id), bet, deck, p_cards, d_cards)

                await conn.execute(
                    "UPDATE blackjack_games SET deck_json = $2, player_cards_json = $3, can_double = FALSE WHERE user_id = $1",
                    int(user_id),
                    json.dumps(deck),
                    json.dumps(p_cards),
                )

        text = (
            f"🃏 <b>Блэкджек</b> · Ставка: <b>{bet:,.2f} ₽</b>\n"
            f"Ваши карты: {_fmt_bj_cards(p_cards)} (<b>{p_val}</b>)\n"
            f"Открытая карта дилера: <code>{d_cards[0]}</code>"
        )
        return True, text, {"finished": False, "can_double": False}

    async def stand_blackjack_game(self, user_id: int) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                g = await conn.fetchrow("SELECT * FROM blackjack_games WHERE user_id = $1 FOR UPDATE", int(user_id))
                if not g or str(g["status"]) != "playing":
                    return False, "Партия уже завершена.", None
                deck = json.loads(g["deck_json"] or "[]")
                p_cards = json.loads(g["player_cards_json"] or "[]")
                d_cards = json.loads(g["dealer_cards_json"] or "[]")
                bet = float(g["bet_rub"] or 0.0)
                return await self._resolve_dealer_turn(conn, int(user_id), bet, deck, p_cards, d_cards)

    async def double_blackjack_game(self, user_id: int) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                g = await conn.fetchrow("SELECT * FROM blackjack_games WHERE user_id = $1 FOR UPDATE", int(user_id))
                if not g or str(g["status"]) != "playing" or not bool(g["can_double"]):
                    return False, "Удвоение недоступно.", None
                bet = float(g["bet_rub"] or 0.0)
                u_row = await conn.fetchrow("SELECT rub FROM users WHERE user_id = $1 FOR UPDATE", int(user_id))
                if not u_row or float(u_row["rub"] or 0.0) < bet:
                    return False, "Недостаточно средств для удвоения.", None

                await conn.execute("UPDATE users SET rub = ROUND((rub - $2)::numeric, 2) WHERE user_id = $1", int(user_id), bet)
                total_bet = round(bet * 2.0, 2)
                deck = json.loads(g["deck_json"] or "[]")
                p_cards = json.loads(g["player_cards_json"] or "[]")
                d_cards = json.loads(g["dealer_cards_json"] or "[]")
                if deck:
                    p_cards.append(deck.pop())

                if _bj_hand_value(p_cards) > 21:
                    await conn.execute("DELETE FROM blackjack_games WHERE user_id = $1", int(user_id))
                    text = (
                        f"💥 <b>Перебор после удвоения ({_bj_hand_value(p_cards)})!</b>\n"
                        f"Ваши карты: {_fmt_bj_cards(p_cards)}\n"
                        f"Потеряно: <b>-{total_bet:,.2f} ₽</b>"
                    )
                    return True, text, {"finished": True}

                return await self._resolve_dealer_turn(conn, int(user_id), total_bet, deck, p_cards, d_cards)

    async def _resolve_dealer_turn(
        self,
        conn: asyncpg.Connection,
        user_id: int,
        bet: float,
        deck: List[str],
        p_cards: List[str],
        d_cards: List[str],
    ) -> Tuple[bool, str, Dict[str, Any]]:
        while _bj_hand_value(d_cards) < 17 and deck:
            d_cards.append(deck.pop())

        p_val = _bj_hand_value(p_cards)
        d_val = _bj_hand_value(d_cards)
        await conn.execute("DELETE FROM blackjack_games WHERE user_id = $1", int(user_id))

        if d_val > 21 or p_val > d_val:
            payout = round(bet * 2.0, 2)
            await conn.execute(
                "UPDATE users SET rub = ROUND((rub + $2)::numeric, 2), earned_rub = ROUND((earned_rub + $2)::numeric, 2) WHERE user_id = $1",
                int(user_id),
                payout,
            )
            outcome = f"🏆 <b>Победа!</b> Выплата: <b>+{payout:,.2f} ₽</b>"
        elif p_val == d_val:
            await conn.execute("UPDATE users SET rub = ROUND((rub + $2)::numeric, 2) WHERE user_id = $1", int(user_id), bet)
            outcome = f"🤝 <b>Ничья!</b> Ставка <b>{bet:,.2f} ₽</b> возвращена."
        else:
            outcome = f"😔 <b>Дилер выиграл.</b> Потеряно: <b>-{bet:,.2f} ₽</b>"

        text = (
            f"🃏 <b>Итог Блэкджека</b>\n"
            f"Ваши карты: {_fmt_bj_cards(p_cards)} (<b>{p_val}</b>)\n"
            f"Карты дилера: {_fmt_bj_cards(d_cards)} (<b>{d_val}</b>)\n"
            f"{outcome}"
        )
        return True, text, {"finished": True}

    async def get_open_dice_rooms(self, limit: int = 10) -> List[Dict[str, Any]]:
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            rows = await conn.fetch("SELECT * FROM dice_rooms WHERE status = 'open' ORDER BY room_id DESC LIMIT $1", int(limit))
        return [dict(r) for r in rows]

    async def create_dice_room(self, creator_id: int, bet_rub: float, max_seats: int) -> Tuple[bool, str, Optional[int]]:
        bet = round(float(bet_rub), 2)
        seats = int(max_seats)
        if bet < 100:
            return False, "❌ Минимальная ставка в костях: <b>100 ₽</b>.", None
        if not (2 <= seats <= 5):
            return False, "❌ Число игроков в комнате должно быть от 2 до 5.", None

        pool = await self.get_pool()
        now = time.time()
        async with pool.acquire() as conn:
            async with conn.transaction():
                u_row = await conn.fetchrow("SELECT rub FROM users WHERE user_id = $1 FOR UPDATE", int(creator_id))
                if not u_row or float(u_row["rub"] or 0.0) < bet:
                    return False, "❌ Недостаточно рублей для создания комнаты.", None
                await conn.execute("UPDATE users SET rub = ROUND((rub - $2)::numeric, 2) WHERE user_id = $1", int(creator_id), bet)
                r_row = await conn.fetchrow(
                    """
                    INSERT INTO dice_rooms (creator_id, bet_rub, max_seats, players_json, status, created_at)
                    VALUES ($1, $2, $3, $4, 'open', $5)
                    RETURNING room_id
                    """,
                    int(creator_id),
                    bet,
                    seats,
                    json.dumps([int(creator_id)]),
                    now,
                )
        room_id = int(r_row["room_id"]) if r_row else 0
        return True, f"🎲 Создана комната костей <b>#{room_id}</b> · Ставка: <b>{bet:,.0f} ₽</b> (1/{seats} игроков).", room_id

    async def join_dice_room(self, user_id: int, room_id: int) -> Tuple[bool, str, Optional[Tuple[str, List[int]]]]:
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                room = await conn.fetchrow("SELECT * FROM dice_rooms WHERE room_id = $1 FOR UPDATE", int(room_id))
                if not room or str(room["status"]) != "open":
                    return False, "❌ Комната уже закрыта или не найдена.", None
                players = [int(x) for x in json.loads(room["players_json"] or "[]")]
                max_seats = int(room["max_seats"])
                bet = round(float(room["bet_rub"]), 2)

                if int(user_id) in players:
                    return False, "❌ Вы уже в этой комнате.", None
                if len(players) >= max_seats:
                    return False, "❌ В комнате нет свободных мест.", None

                u_row = await conn.fetchrow("SELECT rub FROM users WHERE user_id = $1 FOR UPDATE", int(user_id))
                if not u_row or float(u_row["rub"] or 0.0) < bet:
                    return False, "❌ Недостаточно рублей для входа в комнату.", None

                await conn.execute("UPDATE users SET rub = ROUND((rub - $2)::numeric, 2) WHERE user_id = $1", int(user_id), bet)
                players.append(int(user_id))

                if len(players) >= max_seats:
                    summary, all_pids = await self._settle_dice_conn(conn, int(room_id), bet, players)
                    return True, "🎲 Комната заполнена — раунд сыгран!", (summary, all_pids)

                await conn.execute(
                    "UPDATE dice_rooms SET players_json = $2 WHERE room_id = $1",
                    int(room_id),
                    json.dumps(players),
                )
        return True, f"🎲 Вы вошли в комнату <b>#{room_id}</b> ({len(players)}/{max_seats}).", None

    async def finish_dice_room(self, room_id: int, requester_id: Optional[int] = None) -> Tuple[bool, str, List[int]]:
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                room = await conn.fetchrow("SELECT * FROM dice_rooms WHERE room_id = $1 FOR UPDATE", int(room_id))
                if not room or str(room["status"]) != "open":
                    return False, "❌ Комната уже завершена или не найдена.", []
                players = [int(x) for x in json.loads(room["players_json"] or "[]")]
                if len(players) < 2:
                    return False, "❌ Для старта нужно минимум 2 игрока.", []
                if requester_id is not None and int(requester_id) not in players:
                    return False, "❌ Вы не участвуете в этой комнате.", []
                bet = round(float(room["bet_rub"]), 2)
                summary, all_pids = await self._settle_dice_conn(conn, int(room_id), bet, players)
        return True, summary, all_pids

    async def _settle_dice_conn(
        self,
        conn: asyncpg.Connection,
        room_id: int,
        bet: float,
        players: List[int],
    ) -> Tuple[str, List[int]]:
        await conn.execute("UPDATE dice_rooms SET status = 'finished' WHERE room_id = $1", int(room_id))
        rolls: Dict[int, int] = {pid: random.randint(2, 12) for pid in players}
        top_roll = max(rolls.values())
        winners = [pid for pid, r in rolls.items() if r == top_roll]
        pot = round(bet * len(players), 2)
        share = round(pot / len(winners), 2)

        names: Dict[int, str] = {}
        for pid in players:
            urow = await conn.fetchrow("SELECT full_name FROM users WHERE user_id = $1", pid)
            names[pid] = str(urow["full_name"]) if urow else str(pid)

        for wid in winners:
            await conn.execute(
                "UPDATE users SET rub = ROUND((rub + $2)::numeric, 2), earned_rub = ROUND((earned_rub + $2)::numeric, 2) WHERE user_id = $1",
                wid,
                share,
            )
            await self._record_quest_conn(conn, wid, "dice_wins", 1)

        lines = [f"🎲 <b>Итоги комнаты костей #{room_id}</b> · Банк: <b>{pot:,.0f} ₽</b>"]
        for pid in players:
            mark = " 🏆" if pid in winners else ""
            lines.append(f"• <b>{names[pid]}</b> — <b>{rolls[pid]}</b>{mark}")
        win_names = ", ".join(f"<b>{names[w]}</b>" for w in winners)
        lines.append(f"🎉 Победитель(и): {win_names} (+<b>{share:,.2f} ₽</b> каждому)")
        return "\n".join(lines), players

    async def cleanup_stale_dice_rooms(self, max_age_sec: float = 3600.0) -> int:
        pool = await self.get_pool()
        cutoff = time.time() - max(1.0, float(max_age_sec))
        refunded_rooms = 0
        async with pool.acquire() as conn:
            async with conn.transaction():
                rooms = await conn.fetch(
                    "SELECT * FROM dice_rooms WHERE status = 'open' AND created_at > 0 AND created_at <= $1 FOR UPDATE",
                    cutoff,
                )
                for r in rooms:
                    bet = round(float(r["bet_rub"]), 2)
                    players = [int(x) for x in json.loads(r["players_json"] or "[]")]
                    for pid in players:
                        await conn.execute("UPDATE users SET rub = ROUND((rub + $2)::numeric, 2) WHERE user_id = $1", pid, bet)
                    await conn.execute("UPDATE dice_rooms SET status = 'cancelled' WHERE room_id = $1", int(r["room_id"]))
                    refunded_rooms += 1
        return refunded_rooms

    # ==================== КВЕСТЫ ====================

    @staticmethod
    def _current_day_key() -> str:
        return time.strftime("%Y-%m-%d", time.gmtime())

    async def get_or_refresh_quests(self, user_id: int) -> List[Dict[str, Any]]:
        day_key = self._current_day_key()
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            rows = await conn.fetch(
                "SELECT * FROM daily_quests WHERE user_id = $1 AND day_key = $2 ORDER BY code",
                int(user_id),
                day_key,
            )
            if not rows:
                for tpl in DAILY_QUEST_TEMPLATES:
                    await conn.execute(
                        """
                        INSERT INTO daily_quests (
                            user_id, day_key, code, title, desc_text, stat_key,
                            progress, target, reward_rub, reward_usd, reward_shards, reward_xp, claimed
                        )
                        VALUES ($1, $2, $3, $4, $5, $6, 0, $7, $8, $9, $10, $11, FALSE)
                        ON CONFLICT DO NOTHING
                        """,
                        int(user_id),
                        day_key,
                        tpl["code"],
                        tpl["title"],
                        tpl["desc"],
                        tpl["stat_key"],
                        int(tpl["target"]),
                        float(tpl["reward_rub"]),
                        float(tpl["reward_usd"]),
                        int(tpl["reward_shards"]),
                        int(tpl["reward_xp"]),
                    )
                rows = await conn.fetch(
                    "SELECT * FROM daily_quests WHERE user_id = $1 AND day_key = $2 ORDER BY code",
                    int(user_id),
                    day_key,
                )
        return [
            {
                "code": r["code"],
                "title": r["title"],
                "desc": r["desc_text"],
                "stat_key": r["stat_key"],
                "progress": int(r["progress"]),
                "target": int(r["target"]),
                "reward_rub": float(r["reward_rub"]),
                "reward_usd": float(r["reward_usd"]),
                "reward_shards": int(r["reward_shards"]),
                "reward_xp": int(r["reward_xp"]),
                "claimed": bool(r["claimed"]),
            }
            for r in rows
        ]

    async def _record_quest_conn(self, conn: asyncpg.Connection, user_id: int, stat_key: str, amount: int = 1) -> None:
        day_key = self._current_day_key()
        await conn.execute(
            """
            UPDATE daily_quests
            SET progress = LEAST(target, progress + $4)
            WHERE user_id = $1 AND day_key = $2 AND stat_key = $3 AND claimed = FALSE
            """,
            int(user_id),
            day_key,
            stat_key,
            max(1, int(amount)),
        )

    async def record_quest_progress(self, user_id: int, stat_key: str, amount: int = 1) -> None:
        await self.get_or_refresh_quests(user_id)
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            await self._record_quest_conn(conn, user_id, stat_key, amount)

    async def claim_quest_reward(self, user_id: int, code: str) -> Tuple[bool, str]:
        await self.get_or_refresh_quests(user_id)
        day_key = self._current_day_key()
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                q = await conn.fetchrow(
                    "SELECT * FROM daily_quests WHERE user_id = $1 AND day_key = $2 AND code = $3 FOR UPDATE",
                    int(user_id),
                    day_key,
                    code,
                )
                if not q:
                    return False, "❌ Квест не найден."
                if bool(q["claimed"]):
                    return False, "❌ Награда за этот квест уже получена."
                if int(q["progress"]) < int(q["target"]):
                    return False, "❌ Квест ещё не выполнен."

                await conn.execute(
                    "UPDATE daily_quests SET claimed = TRUE WHERE user_id = $1 AND day_key = $2 AND code = $3",
                    int(user_id),
                    day_key,
                    code,
                )

        r_rub = round(float(q["reward_rub"] or 0.0), 2)
        r_usd = round(float(q["reward_usd"] or 0.0), 2)
        r_shards = int(q["reward_shards"] or 0)
        r_xp = int(q["reward_xp"] or 0)

        if r_rub > 0 or r_usd > 0:
            await self.adjust_balance(user_id, rub_delta=r_rub, usd_delta=r_usd, track_earned_rub=r_rub > 0)
        if r_shards > 0:
            u = await self.get_user(user_id)
            if u:
                await self.save_user_fields(user_id, {"case_shards": int(u.get("case_shards") or 0) + r_shards})
        if r_xp > 0:
            await self.add_xp(user_id, r_xp)

        return True, f"🎁 Награда за квест <b>{q['title']}</b> получена!"
