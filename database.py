from functools import lru_cache
import json
import os
import random
import time
from typing import Any, Dict, List, Optional, Tuple, Union

import asyncpg

DATABASE_URL = (os.getenv("DATABASE_URL") or "").strip()

RUB_PER_USD = 100.0
START_RUB = 15_000.0
START_USD = 50.0
START_HP = 100
MAX_HP = 100
START_ENERGY = 100
START_STAMINA = 100

MAX_LEVEL = 20
MAX_BIZ_UPGRADE_LEVEL = 5
MAX_ASSET_UPGRADE_LEVEL = 5
MAX_HOUSES_TOTAL = 15
MAX_REGULAR_BIZ_PER_USER = 3
MAX_LIMITED_BIZ_SERVERWIDE = 1

# Регенерация: желтая энергия (основные работы) и голубая выносливость (продвинутые работы)
BASIC_ENERGY_STEP = 1
BASIC_ENERGY_INTERVAL_SEC = 120
ADV_STAMINA_STEP = 1
ADV_STAMINA_INTERVAL_SEC = 180

# Банк: пополнение 2%, снятие 3%, начисление +10% каждые 12 часов
BANK_PERIOD_SEC = 12 * 3600
BANK_INTEREST_RATE = 0.10
BANK_DEPOSIT_FEE = 0.02
BANK_WITHDRAW_FEE = 0.03

# Маркет и аренда
MARKET_FEE_RATE = 0.05
MARKET_MAX_LOTS = 10
RENTAL_MIN_HOURS = 3
RENTAL_MAX_HOURS = 72

# Казино
BJ_WIN_TREASURY_RATE = 0.05
BJ_LOSS_TREASURY_RATE = 0.10
DICE_TREASURY_RATE = 0.10

# Аукцион: 2 дня (48 часов), без продления при перебиве, минимальный перебив +10%
AUCTION_DURATION_SEC = 48 * 3600
AUCTION_MIN_OUTBID_MULT = 1.10

# Пропуск и кейсы
MONTH_PASS_PRICE_USD = 250.0
MONTH_PASS_DURATION_SEC = 30 * 86400
MYTHIC_SHOP_PRICE_USD = 300.0
ELITE_CASE_PRICE_USD = 250.0
PITY_GUARANTEE_EVERY = 20

CASE_SHARD_RECIPES: Dict[str, int] = {
    "case_auto": 100,
    "case_house": 120,
    "case_elite": 250,
}

CRAFT_SALVAGE_SHARDS: Dict[str, int] = {
    "Обычный": 5,
    "Редкий": 15,
    "Эпический": 40,
    "Легендарный": 110,
    "Мифический": 300,
}

BIZ_UPGRADE_RULES: Dict[int, Tuple[float, float]] = {
    1: (80.0, 0.50),
    2: (60.0, 1.00),
    3: (40.0, 1.80),
    4: (20.0, 3.00),
}

# Крафт: Мифик 0.01%, Лего 1%, Ничего 10% (5% с пропуском)
CRAFT_NOTHING_CHANCE_PCT = 10.0
CRAFT_PASS_NOTHING_CHANCE_PCT = 5.0
MYTHIC_DROP_CHANCE_PCT = 0.01

RARITIES_ORDER: List[str] = [
    "Обычный",
    "Редкий",
    "Эпический",
    "Легендарный",
    "Мифический",
]

RARITY_EFFECTS: Dict[str, Dict[str, Any]] = {
    "Обычный": {
        "work_mult": 1.15,
        "cd_mult": 1.0,
        "desc": "+15% к зарплате на работе, КД не режет",
    },
    "Редкий": {
        "work_mult": 1.30,
        "cd_mult": 0.90,
        "desc": "+30% к зарплате, режет КД на 10%",
    },
    "Эпический": {
        "work_mult": 1.50,
        "cd_mult": 0.75,
        "desc": "+50% к зарплате, режет КД на 25%",
    },
    "Легендарный": {
        "work_mult": 1.75,
        "cd_mult": 0.50,
        "desc": "+75% к зарплате, режет КД на 50%",
    },
    "Мифический": {
        "work_mult": 2.00,
        "cd_mult": 0.0,
        "desc": "x2 к зарплате и 0 сек. КД (мгновенный результат)",
    },
}

RARITY_NON_MYTHIC_BASE_WEIGHTS: Dict[str, float] = {
    "Обычный": 54.99,
    "Редкий": 22.00,
    "Эпический": 11.00,
    "Легендарный": 1.00,
}

RARITY_NON_MYTHIC_PASS_WEIGHTS: Dict[str, float] = {
    "Обычный": 49.99,
    "Редкий": 25.00,
    "Эпический": 14.00,
    "Легендарный": 1.00,
}

LEVEL_XP_THRESHOLDS: Dict[int, int] = {
    1: 0,
    2: 100,
    3: 250,
    4: 450,
    5: 700,
    6: 1000,
    7: 1400,
    8: 1900,
    9: 2500,
    10: 3200,
    11: 4000,
    12: 5000,
    13: 6200,
    14: 7600,
    15: 9200,
    16: 11000,
    17: 13200,
    18: 15800,
    19: 19000,
    20: 23000,
}

MAIN_MENU_LAYOUT: List[List[str]] = [
    ["👤 Профиль"],
    ["💼 Работы", "🔨 Крафт", "🛒 Магазин"],
    ["🛍 Маркет", "🏢 Бизнесы"],
    ["🏦 Банк", "🎰 Казино", "🏛 Аукцион", "🏆 Рейтинги"],
    ["📖 Гайды"],
]

CRAFT_GRID_PATTERN: List[int] = [3, 2, 3, 2]

RESOURCES: Dict[str, Dict[str, Any]] = {
    "res_ore": {
        "id": "res_ore",
        "name": "⛏️ Рудная крошка",
        "sell_rub": 650.0,
        "source": "Шахта",
        "desc": "Базовый ресурс с шахты. Используется в крафте и продаётся скупщику.",
    },
    "res_parts": {
        "id": "res_parts",
        "name": "⚙️ Заводская деталь",
        "sell_rub": 700.0,
        "source": "Завод",
        "desc": "Базовая деталь с завода. Нужна для сборки рабочих инструментов.",
    },
    "res_crop": {
        "id": "res_crop",
        "name": "🌾 Отборный урожай",
        "sell_rub": 600.0,
        "source": "Ферма",
        "desc": "Базовый урожай с фермы. Идёт в рецепты крафта и на сдачу скупщику.",
    },
    "res_alloy": {
        "id": "res_alloy",
        "name": "🔩 Промышленный сплав",
        "sell_rub": 1_800.0,
        "source": "Строитель / Автомеханик",
        "desc": "Усиленный сплав для продвинутого крафта.",
    },
    "res_cargo": {
        "id": "res_cargo",
        "name": "📦 Контрактный груз",
        "sell_rub": 2_200.0,
        "source": "Дальнобойщик / Инкассатор",
        "desc": "Редкий логистический ресурс для топовых рецептов.",
    },
    "res_cipher": {
        "id": "res_cipher",
        "name": "💾 Крипто-модуль",
        "sell_rub": 4_500.0,
        "source": "Хакер",
        "desc": "Топовый цифровой ресурс с работы хакера.",
    },
}

JOBS: Dict[str, Dict[str, Any]] = {
    "job_mine": {
        "id": "job_mine",
        "name": "Шахта",
        "emoji": "⛏️",
        "tier": "basic",
        "req_level": 1,
        "pay_min": 1_600,
        "pay_max": 2_400,
        "duration_sec": 12,
        "xp_gain": 25,
        "energy": 10,
        "hp_loss": 2,
        "success_chance": 100.0,
        "drop_res": "res_ore",
        "drop_chance": 12.0,
        "action_label": "Копать породу",
        "desc": "Добыча породы в забое. Стабильный старт с шансом найти рудную крошку.",
    },
    "job_factory": {
        "id": "job_factory",
        "name": "Завод",
        "emoji": "🏭",
        "tier": "basic",
        "req_level": 1,
        "pay_min": 1_750,
        "pay_max": 2_550,
        "duration_sec": 14,
        "xp_gain": 28,
        "energy": 11,
        "hp_loss": 2,
        "success_chance": 100.0,
        "drop_res": "res_parts",
        "drop_chance": 12.0,
        "action_label": "Собрать узел",
        "desc": "Сборка узлов на конвейере с шансом получить заводскую деталь.",
    },
    "job_farm": {
        "id": "job_farm",
        "name": "Ферма",
        "emoji": "🌾",
        "tier": "basic",
        "req_level": 1,
        "pay_min": 1_550,
        "pay_max": 2_300,
        "duration_sec": 12,
        "xp_gain": 24,
        "energy": 10,
        "hp_loss": 1,
        "success_chance": 100.0,
        "drop_res": "res_crop",
        "drop_chance": 12.0,
        "action_label": "Собрать урожай",
        "desc": "Работа на полях с шансом собрать отборный урожай.",
    },
    "job_builder": {
        "id": "job_builder",
        "name": "Строитель",
        "emoji": "🏗",
        "tier": "advanced",
        "req_level": 4,
        "pay_min": 6_500,
        "pay_max": 9_500,
        "duration_sec": 20,
        "xp_gain": 55,
        "energy": 15,
        "hp_loss": 5,
        "success_chance": 88.0,
        "drop_res": "res_alloy",
        "drop_chance": 10.0,
        "action_label": "Возвести конструкцию",
        "desc": "Высотные и монолитные работы с повышенной оплатой и риском срыва.",
    },
    "job_mechanic": {
        "id": "job_mechanic",
        "name": "Автомеханик",
        "emoji": "🔧",
        "tier": "advanced",
        "req_level": 7,
        "pay_min": 11_000,
        "pay_max": 16_000,
        "duration_sec": 24,
        "xp_gain": 80,
        "energy": 18,
        "hp_loss": 5,
        "success_chance": 86.0,
        "drop_res": "res_alloy",
        "drop_chance": 12.0,
        "action_label": "Перебрать двигатель",
        "desc": "Тюнинг и ремонт сложных агрегатов за высокий чек.",
    },
    "job_trucker": {
        "id": "job_trucker",
        "name": "Дальнобойщик",
        "emoji": "🚛",
        "tier": "advanced",
        "req_level": 10,
        "pay_min": 18_000,
        "pay_max": 26_000,
        "duration_sec": 28,
        "xp_gain": 115,
        "energy": 20,
        "hp_loss": 6,
        "success_chance": 84.0,
        "drop_res": "res_cargo",
        "drop_chance": 10.0,
        "action_label": "Выполнить рейс",
        "desc": "Дальние магистральные перевозки ценных грузов.",
    },
    "job_collector": {
        "id": "job_collector",
        "name": "Инкассатор",
        "emoji": "🛡",
        "tier": "advanced",
        "req_level": 13,
        "pay_min": 28_000,
        "pay_max": 40_000,
        "duration_sec": 32,
        "xp_gain": 150,
        "energy": 22,
        "hp_loss": 7,
        "success_chance": 82.0,
        "drop_res": "res_cargo",
        "drop_chance": 12.0,
        "action_label": "Провести перевозку",
        "desc": "Сопровождение крупных сумм и ценностей.",
    },
    "job_dealer": {
        "id": "job_dealer",
        "name": "Дилер",
        "emoji": "💼",
        "tier": "advanced",
        "req_level": 16,
        "pay_min": 42_000,
        "pay_max": 60_000,
        "duration_sec": 35,
        "xp_gain": 195,
        "energy": 24,
        "hp_loss": 8,
        "success_chance": 80.0,
        "drop_res": "res_cipher",
        "drop_chance": 9.0,
        "action_label": "Закрыть сделку",
        "desc": "Крупные закрытые сделки с высокой маржой.",
    },
    "job_hacker": {
        "id": "job_hacker",
        "name": "Хакер",
        "emoji": "💻",
        "tier": "advanced",
        "req_level": 19,
        "pay_min": 68_000,
        "pay_max": 92_000,
        "duration_sec": 40,
        "xp_gain": 260,
        "energy": 26,
        "hp_loss": 9,
        "success_chance": 78.0,
        "drop_res": "res_cipher",
        "drop_chance": 12.0,
        "action_label": "Взломать узел",
        "desc": "Топовая работа с максимальным выхлопом: при полной раскачке за ~6 смен даёт около 1 000 000 ₽.",
    },
}

JOB_EMOJI: Dict[str, str] = {jid: j["emoji"] for jid, j in JOBS.items()}
CRAFTABLE_JOBS: Dict[str, str] = {jid: j["name"] for jid, j in JOBS.items()}

JOB_CRAFT_RECIPES: Dict[str, Dict[str, int]] = {
    "job_mine": {"res_ore": 1, "res_parts": 1, "res_crop": 1},
    "job_factory": {"res_ore": 2, "res_parts": 2, "res_crop": 1},
    "job_farm": {"res_ore": 1, "res_parts": 2, "res_crop": 2},
    "job_builder": {"res_ore": 3, "res_parts": 3, "res_crop": 2, "res_alloy": 1},
    "job_mechanic": {"res_ore": 4, "res_parts": 4, "res_crop": 3, "res_alloy": 2},
    "job_trucker": {"res_ore": 5, "res_parts": 5, "res_crop": 4, "res_cargo": 1},
    "job_collector": {"res_ore": 6, "res_parts": 6, "res_crop": 5, "res_cargo": 2},
    "job_dealer": {"res_ore": 8, "res_parts": 8, "res_crop": 7, "res_cipher": 1},
    "job_hacker": {"res_ore": 10, "res_parts": 10, "res_crop": 10, "res_cipher": 2},
}

JOB_CRAFT_NAMES: Dict[str, Dict[str, str]] = {
    "job_mine": {
        "Обычный": "Ржавая кирка",
        "Редкий": "Стальная кирка",
        "Эпический": "Титановый бур",
        "Легендарный": "Кристальный отбойник",
        "Мифический": "Квантовый резак недр",
    },
    "job_factory": {
        "Обычный": "Ручной гаечный ключ",
        "Редкий": "Пневмошуруповёрт",
        "Эпический": "Лазерный стапель",
        "Легендарный": "Автоматический манипулятор",
        "Мифический": "Нейро-фабрикатор X2",
    },
    "job_farm": {
        "Обычный": "Простой серп",
        "Редкий": "Усиленная коса",
        "Эпический": "Мини-комбайн",
        "Легендарный": "Агро-дроны",
        "Мифический": "Синтезатор био-урожая",
    },
    "job_builder": {
        "Обычный": "Строительный мастерок",
        "Редкий": "Лазерный уровень",
        "Эпический": "Экзо-пояс монтажника",
        "Легендарный": "Гидро-бетононасос",
        "Мифический": "Нано-каркас архитектора",
    },
    "job_mechanic": {
        "Обычный": "Набор ключей механика",
        "Редкий": "Диагностический сканер",
        "Эпический": "Турбо-стенд",
        "Легендарный": "Смарт-подъёмник",
        "Мифический": "Гипер-инжектор скорости",
    },
    "job_trucker": {
        "Обычный": "Навигатор в кабину",
        "Редкий": "Усиленная подвеска",
        "Эпический": "Автопилот трассы",
        "Легендарный": "Гибридный тягач-модуль",
        "Мифический": "Варп-двигатель магистрали",
    },
    "job_collector": {
        "Обычный": "Бронежилет стажёра",
        "Редкий": "Усиленный кейс",
        "Эпический": "Тактический щит",
        "Легендарный": "Бронекапсула инкассатора",
        "Мифический": "Поле защиты банков",
    },
    "job_dealer": {
        "Обычный": "Кожаный портфель",
        "Редкий": "Зашифрованный планшет",
        "Эпический": "Аналитический терминал",
        "Легендарный": "VIP-контрактёр",
        "Мифический": "Оракул сверхсделок",
    },
    "job_hacker": {
        "Обычный": "Базовый скрипт-кит",
        "Редкий": "Прокси-кластер",
        "Эпический": "Эксплойт-станция",
        "Легендарный": "Нейро-дешифратор",
        "Мифический": "Призрак нулевого дня",
    },
}

JOB_CRAFT_SELL_RUB: Dict[str, float] = {
    "Обычный": 1_500.0,
    "Редкий": 4_500.0,
    "Эпический": 14_000.0,
    "Легендарный": 45_000.0,
    "Мифический": 180_000.0,
}


def make_job_craft_id(job_id: str, rarity: str) -> str:
    idx = RARITIES_ORDER.index(rarity) + 1
    return f"jcraft_{job_id}_{idx}"


SHOP_CRAFT_ITEMS: Dict[str, Dict[str, Any]] = {
    make_job_craft_id(jid, "Мифический"): {
        "id": make_job_craft_id(jid, "Мифический"),
        "job_id": jid,
        "job_title": j["name"],
        "emoji": j["emoji"],
        "rarity": "Мифический",
        "name": JOB_CRAFT_NAMES[jid]["Мифический"],
        "work_mult": 2.0,
        "cd_mult": 0.0,
        "shop_usd": MYTHIC_SHOP_PRICE_USD,
        "sell_rub": 180_000.0,
        "desc": f"Мифический предмет для работы «{j['name']}»: x2 к зарплате и 0 сек. КД.",
    }
    for jid, j in JOBS.items()
}

FOOD_ITEMS: Dict[str, Dict[str, Any]] = {
    "food_snack": {
        "id": "food_snack",
        "name": "Энергетический батончик",
        "emoji": "🍫",
        "price_usd": 15.0,
        "energy": 25,
        "hp": 15,
        "full_restore": False,
        "desc": "+25 энергии/выносливости и +15 HP.",
    },
    "food_meal": {
        "id": "food_meal",
        "name": "Плотный обед шефа",
        "emoji": "🍔",
        "price_usd": 35.0,
        "energy": 60,
        "hp": 40,
        "full_restore": False,
        "desc": "+60 энергии/выносливости и +40 HP.",
    },
    "food_elixir": {
        "id": "food_elixir",
        "name": "Полный восстановительный сет",
        "emoji": "🥤",
        "price_usd": 75.0,
        "energy": 999,
        "hp": 100,
        "full_restore": True,
        "desc": "Полностью восстанавливает энергию, выносливость и HP.",
    },
}

CARS: Dict[str, Dict[str, Any]] = {
    "car_lada_2107": {
        "id": "car_lada_2107",
        "name": "Lada 2107",
        "class": "low",
        "price_rub": 65_000,
        "salvage_rub": 25_000,
        "shards": 15,
        "work_bonus_pct": 4,
        "cups": 8,
        "desc": "Классика низкого класса: +4% к ЗП, +8 кубков.",
    },
    "car_nexia": {
        "id": "car_nexia",
        "name": "Daewoo Nexia",
        "class": "low",
        "price_rub": 110_000,
        "salvage_rub": 40_000,
        "shards": 25,
        "work_bonus_pct": 7,
        "cups": 14,
        "desc": "Надёжный седан низкого класса: +7% к ЗП, +14 кубков.",
    },
    "car_camry": {
        "id": "car_camry",
        "name": "Toyota Camry XV70",
        "class": "mid",
        "price_rub": 280_000,
        "salvage_rub": 110_000,
        "shards": 60,
        "work_bonus_pct": 14,
        "cups": 28,
        "desc": "Бизнес-комфорт среднего класса: +14% к ЗП, +28 кубков.",
    },
    "car_e39": {
        "id": "car_e39",
        "name": "BMW 5-series E39",
        "class": "mid",
        "price_rub": 360_000,
        "salvage_rub": 145_000,
        "shards": 80,
        "work_bonus_pct": 18,
        "cups": 36,
        "desc": "Легенда среднего класса: +18% к ЗП, +36 кубков.",
    },
    "car_m5_cs": {
        "id": "car_m5_cs",
        "name": "BMW M5 CS",
        "class": "prem",
        "price_rub": 750_000,
        "salvage_rub": 320_000,
        "shards": 180,
        "work_bonus_pct": 30,
        "cups": 65,
        "desc": "Премиум-спорткар: +30% к ЗП, +65 кубков.",
    },
    "car_gt63": {
        "id": "car_gt63",
        "name": "Mercedes-AMG GT 63",
        "class": "prem",
        "price_rub": 950_000,
        "salvage_rub": 410_000,
        "shards": 230,
        "work_bonus_pct": 38,
        "cups": 85,
        "desc": "Топовый премиум: +38% к ЗП, +85 кубков.",
    },
}

HOUSES: Dict[str, Dict[str, Any]] = {
    "house_room": {
        "id": "house_room",
        "class": "low",
        "class_name": "Комната в общежитии",
        "price_rub": 80_000,
        "salvage_rub": 30_000,
        "shards": 18,
        "max_buy": 5,
        "work_bonus_pct": 5,
        "cups": 10,
        "desc": "Базовое жильё: +5% к ЗП, +10 кубков за объект.",
    },
    "house_flat": {
        "id": "house_flat",
        "class": "mid",
        "class_name": "Квартира в новостройке",
        "price_rub": 260_000,
        "salvage_rub": 100_000,
        "shards": 55,
        "max_buy": 5,
        "work_bonus_pct": 12,
        "cups": 25,
        "desc": "Жильё среднего класса: +12% к ЗП, +25 кубков за объект.",
    },
    "house_villa": {
        "id": "house_villa",
        "class": "prem",
        "class_name": "Загородная вилла",
        "price_rub": 700_000,
        "salvage_rub": 290_000,
        "shards": 165,
        "max_buy": 5,
        "work_bonus_pct": 25,
        "cups": 60,
        "desc": "Премиум-особняк: +25% к ЗП, +60 кубков за объект.",
    },
}

CASES: Dict[str, Dict[str, Any]] = {
    "case_auto": {
        "id": "case_auto",
        "name": "Автокейс",
        "emoji": "🚘",
        "kind": "auto",
        "currency": "RUB",
        "price": 120_000.0,
        "pity_every": PITY_GUARANTEE_EVERY,
        "normal_weights": {"low": 70.0, "mid": 29.0, "prem": 1.0},
        "pity_weights": {"mid": 95.0, "prem": 5.0},
        "desc": "Выпадает авто: 70% обычный, 29% средний, 1% элитный. Каждый 20-й кейс — гарант (95% средний / 5% элитный).",
    },
    "case_house": {
        "id": "case_house",
        "name": "Жилищный кейс",
        "emoji": "🏡",
        "kind": "house",
        "currency": "RUB",
        "price": 135_000.0,
        "pity_every": PITY_GUARANTEE_EVERY,
        "normal_weights": {"low": 70.0, "mid": 29.0, "prem": 1.0},
        "pity_weights": {"mid": 95.0, "prem": 5.0},
        "desc": "Выпадает жильё: 70% обычный, 29% средний, 1% элитный. Каждый 20-й кейс — гарант (95% средний / 5% элитный).",
    },
    "case_elite": {
        "id": "case_elite",
        "name": "Элитный кейс",
        "emoji": "👑",
        "kind": "elite",
        "currency": "USD",
        "price": ELITE_CASE_PRICE_USD,
        "pity_every": 0,
        "normal_weights": {"mid": 90.0, "prem": 10.0},
        "pity_weights": {"mid": 90.0, "prem": 10.0},
        "desc": "Только средний (90%) и элитный (10%) класс авто или жилья за доллары ($).",
    },
}

# Магазин БЕЗ прямой продажи машин и домов — вместо них кейсы, аптечки HP, бустеры, ускорители КД и крафт-паки
SHOP_ITEMS: Dict[str, Dict[str, Any]] = {
    "case_auto": {
        "id": "case_auto",
        "name": "Автокейс",
        "emoji": "🚘",
        "category": "case",
        "currency": "RUB",
        "price": 120_000.0,
        "grant_type": "case",
        "grant_id": "case_auto",
        "grant_qty": 1,
        "desc": "Кейс с машинами (70% обычный / 29% средний / 1% элита; гарант на 20-й).",
    },
    "case_house": {
        "id": "case_house",
        "name": "Жилищный кейс",
        "emoji": "🏡",
        "category": "case",
        "currency": "RUB",
        "price": 135_000.0,
        "grant_type": "case",
        "grant_id": "case_house",
        "grant_qty": 1,
        "desc": "Кейс с домами (70% обычный / 29% средний / 1% элита; гарант на 20-й).",
    },
    "case_elite": {
        "id": "case_elite",
        "name": "Элитный кейс",
        "emoji": "👑",
        "category": "case",
        "currency": "USD",
        "price": ELITE_CASE_PRICE_USD,
        "grant_type": "case",
        "grant_id": "case_elite",
        "grant_qty": 1,
        "desc": "Только средний (90%) и элитный (10%) класс авто/домов за $.",
    },
    "med_small": {
        "id": "med_small",
        "name": "Аптечка малая",
        "emoji": "🩹",
        "category": "med",
        "currency": "RUB",
        "price": 4_500.0,
        "hp_restore": 35,
        "desc": "Восстанавливает +35 HP (не выше максимума).",
    },
    "med_big": {
        "id": "med_big",
        "name": "Аптечка продвинутая",
        "emoji": "🩺",
        "category": "med",
        "currency": "RUB",
        "price": 10_000.0,
        "hp_restore": 75,
        "desc": "Восстанавливает +75 HP.",
    },
    "med_full": {
        "id": "med_full",
        "name": "Реанимационный набор",
        "emoji": "💊",
        "category": "med",
        "currency": "USD",
        "price": 25.0,
        "hp_restore": 999,
        "desc": "Полностью восстанавливает HP до 100%.",
    },
    "boost_energy": {
        "id": "boost_energy",
        "name": "Бустер энергии",
        "emoji": "⚡️",
        "category": "boost",
        "currency": "RUB",
        "price": 8_000.0,
        "energy_restore": 50,
        "stamina_restore": 0,
        "desc": "Восстанавливает +50 желтой энергии для базовых работ.",
    },
    "boost_stamina": {
        "id": "boost_stamina",
        "name": "Бустер выносливости",
        "emoji": "💧",
        "category": "boost",
        "currency": "RUB",
        "price": 14_000.0,
        "energy_restore": 0,
        "stamina_restore": 50,
        "desc": "Восстанавливает +50 голубой выносливости для продвинутых работ.",
    },
    "boost_all_vit": {
        "id": "boost_all_vit",
        "name": "Тотальный стимулятор",
        "emoji": "🔋",
        "category": "boost",
        "currency": "USD",
        "price": 40.0,
        "energy_restore": 999,
        "stamina_restore": 999,
        "hp_restore": 100,
        "desc": "Полностью восстанавливает энергию, выносливость и HP.",
    },
    "cd_boost_1": {
        "id": "cd_boost_1",
        "name": "Ускоритель КД (1 смена)",
        "emoji": "⏩",
        "category": "cd",
        "currency": "RUB",
        "price": 9_500.0,
        "cd_charges": 1,
        "cd_mult": 0.5,
        "desc": "Режет время следующей смены на 50%.",
    },
    "cd_boost_3": {
        "id": "cd_boost_3",
        "name": "Турбо-ускоритель КД (3 смены)",
        "emoji": "⏭",
        "category": "cd",
        "currency": "USD",
        "price": 30.0,
        "cd_charges": 3,
        "cd_mult": 0.25,
        "desc": "Режет время следующих 3 смен на 75%.",
    },
    "pack_starter_craft": {
        "id": "pack_starter_craft",
        "name": "Стартовый крафт-набор",
        "emoji": "🧰",
        "category": "pack",
        "currency": "RUB",
        "price": 18_000.0,
        "items": {"res_ore": 4, "res_parts": 4, "res_crop": 4},
        "desc": "4 руды, 4 детали и 4 урожая — хватит на серию базовых крафтов.",
    },
    "pack_adv_craft": {
        "id": "pack_adv_craft",
        "name": "Продвинутый крафт-пак",
        "emoji": "📦",
        "category": "pack",
        "currency": "RUB",
        "price": 55_000.0,
        "items": {"res_ore": 6, "res_parts": 6, "res_crop": 6, "res_alloy": 2, "res_cargo": 1},
        "desc": "Базовые ресурсы + сплавы и контрактный груз для продвинутого крафта.",
    },
    "pack_pro_craft": {
        "id": "pack_pro_craft",
        "name": "Синдикат-пак крафта",
        "emoji": "💠",
        "category": "pack",
        "currency": "USD",
        "price": 95.0,
        "items": {"res_ore": 10, "res_parts": 10, "res_crop": 10, "res_alloy": 3, "res_cargo": 2, "res_cipher": 2},
        "desc": "Большой набор ресурсов включая крипто-модули.",
    },
}

DAILY_QUEST_TEMPLATES: List[Dict[str, Any]] = [
    {
        "code": "q_work_5",
        "title": "Работяга смены",
        "desc": "Заверши 5 рабочих смен",
        "metric": "work_shifts",
        "target": 5,
        "reward_rub": 18_000.0,
        "reward_usd": 0.0,
        "reward_xp": 80,
        "reward_shards": 10,
    },
    {
        "code": "q_craft_3",
        "title": "Мастер цеха",
        "desc": "Проведи 3 попытки крафта",
        "metric": "crafts",
        "target": 3,
        "reward_rub": 15_000.0,
        "reward_usd": 5.0,
        "reward_xp": 75,
        "reward_shards": 12,
    },
    {
        "code": "q_case_2",
        "title": "Охотник за кейсами",
        "desc": "Открой 2 любых кейса",
        "metric": "cases_opened",
        "target": 2,
        "reward_rub": 25_000.0,
        "reward_usd": 10.0,
        "reward_xp": 100,
        "reward_shards": 20,
    },
    {
        "code": "q_dice_win_1",
        "title": "Удачный бросок",
        "desc": "Выиграй 1 раз в костях",
        "metric": "dice_wins",
        "target": 1,
        "reward_rub": 20_000.0,
        "reward_usd": 5.0,
        "reward_xp": 70,
        "reward_shards": 10,
    },
]

BUSINESSES: Dict[str, Dict[str, Any]] = {
    "biz_stall": {
        "id": "biz_stall",
        "name": "Ларёк рядом с домом",
        "emoji": "🏪",
        "limited": False,
        "price_rub": 120_000,
        "work_bonus_pct": 6,
        "cups": 18,
        "desc": "Обычный бизнес (до 3 шт. на аккаунт): +6% к зарплате, +18 кубков.",
    },
    "biz_247": {
        "id": "biz_247",
        "name": "Магазин 24/7",
        "emoji": "🏬",
        "limited": False,
        "price_rub": 290_000,
        "work_bonus_pct": 13,
        "cups": 35,
        "desc": "Обычный бизнес (до 3 шт. на аккаунт): +13% к зарплате, +35 кубков.",
    },
    "biz_cafe": {
        "id": "biz_cafe",
        "name": "Кафе",
        "emoji": "☕️",
        "limited": False,
        "price_rub": 480_000,
        "work_bonus_pct": 20,
        "cups": 55,
        "desc": "Обычный бизнес (до 3 шт. на аккаунт): +20% к зарплате, +55 кубков.",
    },
    "biz_bank": {
        "id": "biz_bank",
        "name": "Центральный Банк",
        "emoji": "🏦",
        "limited": True,
        "price_rub": 1_500_000,
        "cups": 120,
        "income_desc": "Получает комиссии с пополнений, снятий вклада и переводов",
        "desc": "Лимитный бизнес (1 шт. на весь сервер): казна пополняется комиссиями банка.",
    },
    "biz_casino": {
        "id": "biz_casino",
        "name": "Королевское Казино",
        "emoji": "🎰",
        "limited": True,
        "price_rub": 1_800_000,
        "cups": 140,
        "income_desc": "Получает процент с блэкджека и костей",
        "desc": "Лимитный бизнес (1 шт. на весь сервер): казна пополняется комиссиями казино.",
    },
    "biz_market": {
        "id": "biz_market",
        "name": "Торговый Маркет",
        "emoji": "🛍",
        "limited": True,
        "price_rub": 1_400_000,
        "cups": 115,
        "income_desc": "Получает 5% комиссию со сделок рынка",
        "desc": "Лимитный бизнес (1 шт. на весь сервер): казна пополняется комиссиями маркета.",
    },
    "biz_lim_builder": {
        "id": "biz_lim_builder",
        "name": "Строительный Холдинг",
        "emoji": "🏗",
        "limited": True,
        "price_rub": 900_000,
        "cups": 80,
        "income_desc": "Казна растёт от смен на работе «Строитель»",
        "desc": "Лимитный бизнес работы «Строитель» (1 шт. на весь сервер).",
    },
    "biz_lim_mechanic": {
        "id": "biz_lim_mechanic",
        "name": "Моторный Концерн",
        "emoji": "🔧",
        "limited": True,
        "price_rub": 1_050_000,
        "cups": 90,
        "income_desc": "Казна растёт от смен на работе «Автомеханик»",
        "desc": "Лимитный бизнес работы «Автомеханик» (1 шт. на весь сервер).",
    },
    "biz_lim_trucker": {
        "id": "biz_lim_trucker",
        "name": "Магистральный Логист",
        "emoji": "🚛",
        "limited": True,
        "price_rub": 1_200_000,
        "cups": 100,
        "income_desc": "Казна растёт от смен на работе «Дальнобойщик»",
        "desc": "Лимитный бизнес работы «Дальнобойщик» (1 шт. на весь сервер).",
    },
    "biz_lim_collector": {
        "id": "biz_lim_collector",
        "name": "Броне-Инкассация",
        "emoji": "🛡",
        "limited": True,
        "price_rub": 1_350_000,
        "cups": 110,
        "income_desc": "Казна растёт от смен на работе «Инкассатор»",
        "desc": "Лимитный бизнес работы «Инкассатор» (1 шт. на весь сервер).",
    },
    "biz_lim_dealer": {
        "id": "biz_lim_dealer",
        "name": "Синдикат Сделок",
        "emoji": "💼",
        "limited": True,
        "price_rub": 1_600_000,
        "cups": 130,
        "income_desc": "Казна растёт от смен на работе «Дилер»",
        "desc": "Лимитный бизнес работы «Дилер» (1 шт. на весь сервер).",
    },
    "biz_lim_hacker": {
        "id": "biz_lim_hacker",
        "name": "Кибер-Синдикат",
        "emoji": "💻",
        "limited": True,
        "price_rub": 2_000_000,
        "cups": 160,
        "income_desc": "Казна растёт от смен на работе «Хакер»",
        "desc": "Лимитный бизнес работы «Хакер» (1 шт. на весь сервер).",
    },
}

STOREFRONT_BIZ_IDS: List[str] = ["biz_stall", "biz_247", "biz_cafe"]
LIMITED_BIZ_IDS: List[str] = [bid for bid, cfg in BUSINESSES.items() if cfg.get("limited")]

JOB_TO_LIMITED_BIZ: Dict[str, str] = {
    "job_builder": "biz_lim_builder",
    "job_mechanic": "biz_lim_mechanic",
    "job_trucker": "biz_lim_trucker",
    "job_collector": "biz_lim_collector",
    "job_dealer": "biz_lim_dealer",
    "job_hacker": "biz_lim_hacker",
}


def get_player_status(cups: int, earned_rub: float, level: int) -> str:
    if cups >= 500 or earned_rub >= 2_500_000 or level >= 18:
        return "👑 Легенда города"
    if cups >= 220 or earned_rub >= 800_000 or level >= 12:
        return "💎 Магнат"
    if cups >= 80 or earned_rub >= 200_000 or level >= 6:
        return "🔥 Делец"
    return "🌱 Новичок"


@lru_cache(maxsize=1)
def get_all_items_catalog() -> Dict[str, Dict[str, Any]]:
    cat: Dict[str, Dict[str, Any]] = {}
    for rid, r in RESOURCES.items():
        cat[rid] = {"id": rid, "name": r["name"], "kind": "res", "sell_rub": r["sell_rub"]}
    for jid, j in JOBS.items():
        for rarity in RARITIES_ORDER:
            cid = make_job_craft_id(jid, rarity)
            eff = RARITY_EFFECTS[rarity]
            cat[cid] = {
                "id": cid,
                "name": JOB_CRAFT_NAMES[jid][rarity],
                "kind": "craft",
                "job_id": jid,
                "rarity": rarity,
                "work_mult": eff["work_mult"],
                "cd_mult": eff["cd_mult"],
                "sell_rub": JOB_CRAFT_SELL_RUB[rarity],
            }
    return cat


def compute_level_from_xp(xp: int) -> int:
    lvl = 1
    for l_num, req_xp in sorted(LEVEL_XP_THRESHOLDS.items()):
        if xp >= req_xp:
            lvl = l_num
    return min(MAX_LEVEL, lvl)


def roll_craft_rarity(has_pass: bool = False) -> Optional[str]:
    nothing_pct = CRAFT_PASS_NOTHING_CHANCE_PCT if has_pass else CRAFT_NOTHING_CHANCE_PCT
    roll = random.uniform(0.0, 100.0)
    if roll < MYTHIC_DROP_CHANCE_PCT:
        return "Мифический"
    if roll < MYTHIC_DROP_CHANCE_PCT + 1.0:
        return "Легендарный"
    if roll >= 100.0 - nothing_pct:
        return None

    weights = RARITY_NON_MYTHIC_PASS_WEIGHTS if has_pass else RARITY_NON_MYTHIC_BASE_WEIGHTS
    pool = ["Обычный", "Редкий", "Эпический"]
    return random.choices(pool, weights=[weights[r] for r in pool], k=1)[0]


def _decode_json_dict(raw: Any) -> Dict[str, Any]:
    if isinstance(raw, dict):
        return dict(raw)
    if isinstance(raw, str) and raw.strip():
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, dict):
                return dict(parsed)
        except Exception:
            pass
    return {}


def _decode_json_list(raw: Any) -> List[Any]:
    if isinstance(raw, list):
        return list(raw)
    if isinstance(raw, str) and raw.strip():
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, list):
                return list(parsed)
        except Exception:
            pass
    return []


def _adjust_count_map(mapping: Dict[str, int], key: str, delta: int) -> Dict[str, int]:
    updated = dict(mapping)
    new_val = int(updated.get(key, 0)) + int(delta)
    if new_val <= 0:
        updated.pop(key, None)
    else:
        updated[key] = new_val
    return updated


class Database:
    def __init__(self, dsn: Optional[str] = None) -> None:
        self.dsn = (dsn or DATABASE_URL).strip()
        self.pool: Optional[asyncpg.Pool] = None

    async def get_pool(self) -> asyncpg.Pool:
        if self.pool is None:
            if not self.dsn:
                raise RuntimeError("Не задана строка подключения DATABASE_URL!")
            self.pool = await asyncpg.create_pool(dsn=self.dsn, min_size=1, max_size=10)
        return self.pool

    async def close(self) -> None:
        if self.pool is not None:
            await self.pool.close()
            self.pool = None

    async def _migrate_users_table(self, conn: asyncpg.Connection) -> None:
        migrations = [
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS username TEXT NOT NULL DEFAULT '';",
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS full_name TEXT NOT NULL DEFAULT 'Игрок';",
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS level INT NOT NULL DEFAULT 1;",
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS xp INT NOT NULL DEFAULT 0;",
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS hp INT NOT NULL DEFAULT 100;",
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS max_hp INT NOT NULL DEFAULT 100;",
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS rub DOUBLE PRECISION NOT NULL DEFAULT 15000.0;",
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS usd DOUBLE PRECISION NOT NULL DEFAULT 50.0;",
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS bank_rub DOUBLE PRECISION NOT NULL DEFAULT 0.0;",
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS earned_rub DOUBLE PRECISION NOT NULL DEFAULT 15000.0;",
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS cups INT NOT NULL DEFAULT 0;",
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS energy INT NOT NULL DEFAULT 100;",
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS max_energy INT NOT NULL DEFAULT 100;",
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS energy_ts DOUBLE PRECISION NOT NULL DEFAULT 0.0;",
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS stamina INT NOT NULL DEFAULT 100;",
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS max_stamina INT NOT NULL DEFAULT 100;",
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS stamina_ts DOUBLE PRECISION NOT NULL DEFAULT 0.0;",
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS pass_until DOUBLE PRECISION NOT NULL DEFAULT 0.0;",
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS last_bank_ts DOUBLE PRECISION NOT NULL DEFAULT 0.0;",
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS active_job_id TEXT NOT NULL DEFAULT '';",
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS active_job_ends_at DOUBLE PRECISION NOT NULL DEFAULT 0.0;",
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS inventory_json TEXT NOT NULL DEFAULT '{}';",
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS cars_json TEXT NOT NULL DEFAULT '[]';",
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS houses_json TEXT NOT NULL DEFAULT '{}';",
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS businesses_json TEXT NOT NULL DEFAULT '{}';",
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS biz_levels_json TEXT NOT NULL DEFAULT '{}';",
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS last_bonus_ts DOUBLE PRECISION NOT NULL DEFAULT 0.0;",
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS bonus_streak INT NOT NULL DEFAULT 0;",
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS cases_json TEXT NOT NULL DEFAULT '{}';",
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS case_shards INT NOT NULL DEFAULT 0;",
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS auto_pity INT NOT NULL DEFAULT 0;",
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS house_pity INT NOT NULL DEFAULT 0;",
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS asset_upgrades_json TEXT NOT NULL DEFAULT '{}';",
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS cd_boost_charges INT NOT NULL DEFAULT 0;",
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS cd_boost_mult DOUBLE PRECISION NOT NULL DEFAULT 1.0;",
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS quests_json TEXT NOT NULL DEFAULT '{}';",
            "ALTER TABLE auctions ADD COLUMN IF NOT EXISTS ends_at DOUBLE PRECISION NOT NULL DEFAULT 0.0;",
            "ALTER TABLE auctions ADD COLUMN IF NOT EXISTS status TEXT NOT NULL DEFAULT 'active';",
            "ALTER TABLE auctions ADD COLUMN IF NOT EXISTS current_bid DOUBLE PRECISION NOT NULL DEFAULT 0.0;",
            "ALTER TABLE auctions ADD COLUMN IF NOT EXISTS highest_bidder_id BIGINT;",
            "ALTER TABLE auctions ADD COLUMN IF NOT EXISTS highest_bid_ts_ms BIGINT;",
            "CREATE INDEX IF NOT EXISTS idx_users_username_lower ON users (LOWER(username));",
        ]
        for stmt in migrations:
            await conn.execute(stmt)

    async def init(self) -> None:
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            await conn.execute(
                """
                CREATE TABLE IF NOT EXISTS users (
                    user_id BIGINT PRIMARY KEY,
                    username TEXT NOT NULL DEFAULT '',
                    full_name TEXT NOT NULL DEFAULT 'Игрок',
                    level INT NOT NULL DEFAULT 1,
                    xp INT NOT NULL DEFAULT 0,
                    hp INT NOT NULL DEFAULT 100,
                    max_hp INT NOT NULL DEFAULT 100,
                    rub DOUBLE PRECISION NOT NULL DEFAULT 15000.0,
                    usd DOUBLE PRECISION NOT NULL DEFAULT 50.0,
                    bank_rub DOUBLE PRECISION NOT NULL DEFAULT 0.0,
                    earned_rub DOUBLE PRECISION NOT NULL DEFAULT 15000.0,
                    cups INT NOT NULL DEFAULT 0,
                    energy INT NOT NULL DEFAULT 100,
                    max_energy INT NOT NULL DEFAULT 100,
                    energy_ts DOUBLE PRECISION NOT NULL DEFAULT 0.0,
                    stamina INT NOT NULL DEFAULT 100,
                    max_stamina INT NOT NULL DEFAULT 100,
                    stamina_ts DOUBLE PRECISION NOT NULL DEFAULT 0.0,
                    pass_until DOUBLE PRECISION NOT NULL DEFAULT 0.0,
                    last_bank_ts DOUBLE PRECISION NOT NULL DEFAULT 0.0,
                    active_job_id TEXT NOT NULL DEFAULT '',
                    active_job_ends_at DOUBLE PRECISION NOT NULL DEFAULT 0.0,
                    inventory_json TEXT NOT NULL DEFAULT '{}',
                    cars_json TEXT NOT NULL DEFAULT '[]',
                    houses_json TEXT NOT NULL DEFAULT '{}',
                    businesses_json TEXT NOT NULL DEFAULT '{}',
                    biz_levels_json TEXT NOT NULL DEFAULT '{}',
                    last_bonus_ts DOUBLE PRECISION NOT NULL DEFAULT 0.0,
                    bonus_streak INT NOT NULL DEFAULT 0,
                    cases_json TEXT NOT NULL DEFAULT '{}',
                    case_shards INT NOT NULL DEFAULT 0,
                    auto_pity INT NOT NULL DEFAULT 0,
                    house_pity INT NOT NULL DEFAULT 0,
                    asset_upgrades_json TEXT NOT NULL DEFAULT '{}',
                    cd_boost_charges INT NOT NULL DEFAULT 0,
                    cd_boost_mult DOUBLE PRECISION NOT NULL DEFAULT 1.0,
                    quests_json TEXT NOT NULL DEFAULT '{}'
                );

                CREATE TABLE IF NOT EXISTS biz_treasury (
                    biz_id TEXT PRIMARY KEY,
                    balance_rub DOUBLE PRECISION NOT NULL DEFAULT 0.0,
                    last_daily_ts DOUBLE PRECISION NOT NULL DEFAULT 0.0
                );

                CREATE TABLE IF NOT EXISTS market_listings (
                    listing_id SERIAL PRIMARY KEY,
                    seller_id BIGINT NOT NULL,
                    item_id TEXT NOT NULL,
                    item_name TEXT NOT NULL,
                    category TEXT NOT NULL,
                    qty INT NOT NULL,
                    price_rub DOUBLE PRECISION NOT NULL,
                    created_at DOUBLE PRECISION NOT NULL
                );

                CREATE TABLE IF NOT EXISTS rentals (
                    rental_id SERIAL PRIMARY KEY,
                    owner_id BIGINT NOT NULL,
                    renter_id BIGINT,
                    item_id TEXT NOT NULL,
                    item_name TEXT NOT NULL,
                    price_per_hour_rub DOUBLE PRECISION NOT NULL,
                    duration_hours INT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'open',
                    starts_at DOUBLE PRECISION,
                    ends_at DOUBLE PRECISION
                );

                CREATE TABLE IF NOT EXISTS auctions (
                    auction_id SERIAL PRIMARY KEY,
                    seller_id BIGINT NOT NULL,
                    item_type TEXT NOT NULL,
                    item_id TEXT NOT NULL,
                    item_name TEXT NOT NULL,
                    currency TEXT NOT NULL,
                    min_price DOUBLE PRECISION NOT NULL,
                    current_bid DOUBLE PRECISION NOT NULL DEFAULT 0.0,
                    highest_bidder_id BIGINT,
                    highest_bid_ts_ms BIGINT,
                    created_at DOUBLE PRECISION NOT NULL,
                    ends_at DOUBLE PRECISION NOT NULL,
                    status TEXT NOT NULL DEFAULT 'active'
                );

                CREATE TABLE IF NOT EXISTS dice_rooms (
                    room_id SERIAL PRIMARY KEY,
                    creator_id BIGINT NOT NULL,
                    bet_rub DOUBLE PRECISION NOT NULL,
                    max_seats INT NOT NULL,
                    players_json TEXT NOT NULL DEFAULT '[]',
                    status TEXT NOT NULL DEFAULT 'open'
                );

                CREATE TABLE IF NOT EXISTS blackjack_games (
                    user_id BIGINT PRIMARY KEY,
                    bet_rub DOUBLE PRECISION NOT NULL,
                    player_cards_json TEXT NOT NULL,
                    dealer_cards_json TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'playing',
                    created_at DOUBLE PRECISION NOT NULL
                );

                CREATE TABLE IF NOT EXISTS stars_charges (
                    charge_id TEXT PRIMARY KEY,
                    user_id BIGINT NOT NULL,
                    usd_amount DOUBLE PRECISION NOT NULL,
                    stars_amount INT NOT NULL,
                    created_at DOUBLE PRECISION NOT NULL
                );
                """
            )
            await self._migrate_users_table(conn)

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

    def _apply_regen(self, user: Dict[str, Any], now: Optional[float] = None) -> Tuple[Dict[str, Any], Dict[str, Any]]:
        ts_now = now if now is not None else time.time()
        patched = dict(user)
        updates: Dict[str, Any] = {}

        e_cur = int(patched["energy"])
        e_max = int(patched["max_energy"])
        e_ts = float(patched["energy_ts"] or ts_now)
        if e_cur < e_max:
            ticks = int(max(0.0, ts_now - e_ts) // BASIC_ENERGY_INTERVAL_SEC)
            if ticks > 0:
                e_cur = min(e_max, e_cur + ticks * BASIC_ENERGY_STEP)
                e_ts = e_ts + ticks * BASIC_ENERGY_INTERVAL_SEC
                patched["energy"] = e_cur
                patched["energy_ts"] = e_ts
                updates["energy"] = e_cur
                updates["energy_ts"] = e_ts
        else:
            patched["energy_ts"] = ts_now

        s_cur = int(patched["stamina"])
        s_max = int(patched["max_stamina"])
        s_ts = float(patched["stamina_ts"] or ts_now)
        if s_cur < s_max:
            ticks = int(max(0.0, ts_now - s_ts) // ADV_STAMINA_INTERVAL_SEC)
            if ticks > 0:
                s_cur = min(s_max, s_cur + ticks * ADV_STAMINA_STEP)
                s_ts = s_ts + ticks * ADV_STAMINA_INTERVAL_SEC
                patched["stamina"] = s_cur
                patched["stamina_ts"] = s_ts
                updates["stamina"] = s_cur
                updates["stamina_ts"] = s_ts
        else:
            patched["stamina_ts"] = ts_now

        return patched, updates

    def _row_to_user(self, row: asyncpg.Record) -> Dict[str, Any]:
        now = time.time()
        d = dict(row)
        d["username"] = str(d.get("username") or "").lstrip("@")
        d["full_name"] = str(d.get("full_name") or "Игрок")
        d["level"] = int(d.get("level") if d.get("level") is not None else 1)
        d["xp"] = int(d.get("xp") if d.get("xp") is not None else 0)
        d["hp"] = int(d.get("hp") if d.get("hp") is not None else START_HP)
        d["max_hp"] = int(d.get("max_hp") if d.get("max_hp") is not None else MAX_HP)
        d["rub"] = round(float(d.get("rub") if d.get("rub") is not None else 0.0), 2)
        d["usd"] = round(float(d.get("usd") if d.get("usd") is not None else 0.0), 2)
        d["bank_rub"] = round(float(d.get("bank_rub") if d.get("bank_rub") is not None else 0.0), 2)
        d["earned_rub"] = round(float(d.get("earned_rub") if d.get("earned_rub") is not None else d["rub"]), 2)
        d["cups"] = int(d.get("cups") if d.get("cups") is not None else 0)
        d["energy"] = int(d.get("energy") if d.get("energy") is not None else START_ENERGY)
        d["max_energy"] = int(d.get("max_energy") if d.get("max_energy") is not None else START_ENERGY)
        d["energy_ts"] = float(d.get("energy_ts") if d.get("energy_ts") is not None else now)
        d["stamina"] = int(d.get("stamina") if d.get("stamina") is not None else START_STAMINA)
        d["max_stamina"] = int(d.get("max_stamina") if d.get("max_stamina") is not None else START_STAMINA)
        d["stamina_ts"] = float(d.get("stamina_ts") if d.get("stamina_ts") is not None else now)
        d["pass_until"] = float(d.get("pass_until") if d.get("pass_until") is not None else 0.0)
        d["has_pass"] = d["pass_until"] > now
        d["last_bank_ts"] = float(d.get("last_bank_ts") if d.get("last_bank_ts") is not None else now)
        d["active_job_id"] = str(d.get("active_job_id") or "")
        d["active_job_ends_at"] = float(d.get("active_job_ends_at") if d.get("active_job_ends_at") is not None else 0.0)
        d["last_bonus_ts"] = float(d.get("last_bonus_ts") if d.get("last_bonus_ts") is not None else 0.0)
        d["bonus_streak"] = int(d.get("bonus_streak") if d.get("bonus_streak") is not None else 0)
        d["case_shards"] = int(d.get("case_shards") if d.get("case_shards") is not None else 0)
        d["auto_pity"] = max(0, min(PITY_GUARANTEE_EVERY, int(d.get("auto_pity") or 0)))
        d["house_pity"] = max(0, min(PITY_GUARANTEE_EVERY, int(d.get("house_pity") or 0)))
        d["cd_boost_charges"] = max(0, int(d.get("cd_boost_charges") or 0))
        d["cd_boost_mult"] = float(d.get("cd_boost_mult") if d.get("cd_boost_mult") is not None else 1.0)
        d["cases"] = {
            str(k): int(v)
            for k, v in _decode_json_dict(d.get("cases_json")).items()
            if int(v) > 0
        }
        d["asset_upgrades"] = {
            str(k): max(1, min(MAX_ASSET_UPGRADE_LEVEL, int(v)))
            for k, v in _decode_json_dict(d.get("asset_upgrades_json")).items()
        }
        d["quests"] = _decode_json_dict(d.get("quests_json"))
        d["inventory"] = {
            str(k): int(v)
            for k, v in _decode_json_dict(d.get("inventory_json")).items()
            if int(v) > 0
        }
        d["cars"] = [str(x) for x in _decode_json_list(d.get("cars_json"))]
        d["houses"] = {
            str(k): int(v)
            for k, v in _decode_json_dict(d.get("houses_json")).items()
            if int(v) > 0
        }
        d["businesses"] = {
            str(k): int(v)
            for k, v in _decode_json_dict(d.get("businesses_json")).items()
            if int(v) > 0
        }
        d["biz_levels"] = {
            str(k): max(1, min(MAX_BIZ_UPGRADE_LEVEL, int(v)))
            for k, v in _decode_json_dict(d.get("biz_levels_json")).items()
        }
        d["status"] = get_player_status(d["cups"], d["earned_rub"], d["level"])
        return d

    async def ensure_user(self, user_id: int, username: str = "", full_name: str = "Игрок") -> Dict[str, Any]:
        pool = await self.get_pool()
        now = time.time()
        clean_username = (username or "").strip().lstrip("@")
        clean_name = (full_name or "Игрок").strip()[:40] or "Игрок"
        async with pool.acquire() as conn:
            existing = await conn.fetchrow("SELECT * FROM users WHERE user_id = $1", user_id)
            if existing:
                patch: Dict[str, Any] = {}
                if clean_username and existing["username"] != clean_username:
                    patch["username"] = clean_username
                if clean_name and clean_name != "Игрок" and existing["full_name"] != clean_name:
                    patch["full_name"] = clean_name
                if patch:
                    await self.save_user_fields(user_id, patch)
                    existing = await conn.fetchrow("SELECT * FROM users WHERE user_id = $1", user_id)
                user = self._row_to_user(existing)
                regen_user, updates = self._apply_regen(user, now)
                if updates:
                    await self.save_user_fields(user_id, updates)
                return regen_user

            await conn.execute(
                """
                INSERT INTO users (
                    user_id, username, full_name, level, xp, hp, max_hp,
                    rub, usd, bank_rub, earned_rub, cups,
                    energy, max_energy, energy_ts,
                    stamina, max_stamina, stamina_ts,
                    pass_until, last_bank_ts
                )
                VALUES ($1, $2, $3, 1, 0, $4, $5, $6, $7, 0.0, $6, 0, $8, $8, $9, $10, $10, $9, 0.0, $9)
                """,
                user_id,
                clean_username,
                clean_name,
                START_HP,
                MAX_HP,
                START_RUB,
                START_USD,
                START_ENERGY,
                now,
                START_STAMINA,
            )
            row = await conn.fetchrow("SELECT * FROM users WHERE user_id = $1", user_id)
            return self._row_to_user(row)

    async def touch_user_profile(self, user_id: int, username: str = "", full_name: str = "Игрок") -> Dict[str, Any]:
        return await self.ensure_user(user_id=user_id, username=username, full_name=full_name)

    async def get_user(self, user_id: int) -> Optional[Dict[str, Any]]:
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            row = await conn.fetchrow("SELECT * FROM users WHERE user_id = $1", user_id)
            if not row:
                return None
            user = self._row_to_user(row)
            regen_user, updates = self._apply_regen(user)
            if updates:
                await self.save_user_fields(user_id, updates)
            return regen_user

    async def find_user_by_username(self, username: str) -> Optional[Dict[str, Any]]:
        clean = (username or "").strip().lstrip("@").lower()
        if not clean:
            return None
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            row = await conn.fetchrow("SELECT * FROM users WHERE LOWER(username) = $1 LIMIT 1", clean)
            if not row:
                return None
            user = self._row_to_user(row)
            regen_user, updates = self._apply_regen(user)
            if updates:
                await self.save_user_fields(int(user["user_id"]), updates)
            return regen_user

    async def resolve_user(self, target: Union[int, str]) -> Optional[Dict[str, Any]]:
        if isinstance(target, int):
            return await self.get_user(target)
        raw = str(target or "").strip()
        if not raw:
            return None
        if raw.isdigit():
            return await self.get_user(int(raw))
        return await self.find_user_by_username(raw)

    async def get_all_users(self) -> List[Dict[str, Any]]:
        pool = await self.get_pool()
        now = time.time()
        async with pool.acquire() as conn:
            rows = await conn.fetch("SELECT * FROM users")
            out: List[Dict[str, Any]] = []
            for r in rows:
                u, _ = self._apply_regen(self._row_to_user(r), now)
                out.append(u)
            return out

    async def save_user_fields(self, user_id: int, fields: Dict[str, Any]) -> None:
        if not fields:
            return
        pool = await self.get_pool()
        json_map = {
            "inventory": "inventory_json",
            "cars": "cars_json",
            "houses": "houses_json",
            "businesses": "businesses_json",
            "biz_levels": "biz_levels_json",
            "cases": "cases_json",
            "asset_upgrades": "asset_upgrades_json",
            "quests": "quests_json",
        }
        mapping: Dict[str, Any] = {}
        for k, v in fields.items():
            if k == "has_pass":
                continue
            if k in json_map:
                mapping[json_map[k]] = json.dumps(v, ensure_ascii=False)
            else:
                mapping[k] = v

        if not mapping:
            return

        cols = list(mapping.keys())
        set_clause = ", ".join(f"{col} = ${idx + 2}" for idx, col in enumerate(cols))
        values = [mapping[col] for col in cols]
        async with pool.acquire() as conn:
            await conn.execute(f"UPDATE users SET {set_clause} WHERE user_id = $1", user_id, *values)

    async def add_earned_rub(self, user_id: int, delta_rub: float) -> None:
        if delta_rub <= 0:
            return
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            await conn.execute(
                "UPDATE users SET earned_rub = ROUND((earned_rub + $1)::numeric, 2) WHERE user_id = $2",
                round(float(delta_rub), 2),
                user_id,
            )

    async def adjust_balance(
        self,
        user_id: int,
        rub_delta: float = 0.0,
        usd_delta: float = 0.0,
        track_earned_rub: bool = False,
    ) -> Tuple[bool, str]:
        rub_d = round(float(rub_delta), 2)
        usd_d = round(float(usd_delta), 2)
        if rub_d == 0.0 and usd_d == 0.0:
            return True, "OK"

        pool = await self.get_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                row = await conn.fetchrow("SELECT * FROM users WHERE user_id = $1 FOR UPDATE", user_id)
                if not row:
                    return False, "❌ Профиль не найден."
                user = self._row_to_user(row)
                new_rub = round(float(user["rub"]) + rub_d, 2)
                new_usd = round(float(user["usd"]) + usd_d, 2)
                if new_rub < 0:
                    return False, "❌ Недостаточно рублей на балансе."
                if new_usd < 0:
                    return False, "❌ Недостаточно долларов ($) на балансе."

                earned_add = rub_d if (track_earned_rub and rub_d > 0) else 0.0
                await conn.execute(
                    """
                    UPDATE users
                    SET rub = $1,
                        usd = $2,
                        earned_rub = ROUND((earned_rub + $3)::numeric, 2)
                    WHERE user_id = $4
                    """,
                    new_rub,
                    new_usd,
                    earned_add,
                    user_id,
                )
        return True, "OK"

    async def transfer_funds(
        self,
        sender_id: int,
        recipient_target: Union[int, str],
        amount: float,
        currency: str = "RUB",
        fee_rate: float = BANK_DEPOSIT_FEE,
        treasury_biz_id: Optional[str] = "biz_bank",
    ) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
        curr = (currency or "RUB").upper().strip()
        if curr not in ("RUB", "USD"):
            return False, "❌ Валюта перевода должна быть RUB или USD.", None
        amt = round(float(amount), 2)
        if amt <= 0:
            return False, "❌ Сумма перевода должна быть больше 0.", None

        recipient = await self.resolve_user(recipient_target)
        if not recipient:
            return False, "❌ Получатель не найден в базе.", None
        recipient_id = int(recipient["user_id"])
        if recipient_id == int(sender_id):
            return False, "❌ Нельзя перевести средства самому себе.", None

        safe_fee_rate = max(0.0, min(0.5, float(fee_rate)))
        fee = round(amt * safe_fee_rate, 2)
        payout = round(amt - fee, 2)
        if payout <= 0:
            return False, "❌ Сумма перевода слишком мала после удержания комиссии.", None

        bal_col = "rub" if curr == "RUB" else "usd"
        sym = "₽" if curr == "RUB" else "$"
        fee_in_rub = fee if curr == "RUB" else round(fee * RUB_PER_USD, 2)

        pool = await self.get_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                s_row = await conn.fetchrow("SELECT * FROM users WHERE user_id = $1 FOR UPDATE", sender_id)
                r_row = await conn.fetchrow("SELECT * FROM users WHERE user_id = $1 FOR UPDATE", recipient_id)
                if not s_row or not r_row:
                    return False, "❌ Один из профилей не найден.", None

                sender = self._row_to_user(s_row)
                if float(sender[bal_col]) < amt:
                    return False, f"❌ Недостаточно средств (нужно <b>{amt:,.2f} {sym}</b>).", None

                earned_add = payout if curr == "RUB" else round(payout * RUB_PER_USD, 2)
                await conn.execute(
                    f"UPDATE users SET {bal_col} = ROUND(({bal_col} - $1)::numeric, 2) WHERE user_id = $2",
                    amt,
                    sender_id,
                )
                await conn.execute(
                    f"""
                    UPDATE users
                    SET {bal_col} = ROUND(({bal_col} + $1)::numeric, 2),
                        earned_rub = ROUND((earned_rub + $2)::numeric, 2)
                    WHERE user_id = $3
                    """,
                    payout,
                    earned_add,
                    recipient_id,
                )

                if fee_in_rub > 0 and treasury_biz_id and treasury_biz_id in BUSINESSES:
                    await conn.execute(
                        """
                        INSERT INTO biz_treasury (biz_id, balance_rub, last_daily_ts)
                        VALUES ($1, $2, $3)
                        ON CONFLICT (biz_id) DO UPDATE
                        SET balance_rub = ROUND((biz_treasury.balance_rub + $2)::numeric, 2)
                        """,
                        treasury_biz_id,
                        fee_in_rub,
                        time.time(),
                    )

        info = {
            "sender_id": sender_id,
            "sender_name": sender["full_name"],
            "recipient_id": recipient_id,
            "recipient_name": recipient["full_name"],
            "amount": amt,
            "fee": fee,
            "fee_rub": fee_in_rub,
            "payout": payout,
            "currency": curr,
            "symbol": sym,
        }
        fee_line = f"\n🏛 Комиссия банка ({safe_fee_rate * 100:g}%): <b>{fee:,.2f} {sym}</b> · Зачислено: <b>{payout:,.2f} {sym}</b>" if fee > 0 else ""
        msg = (
            f"✅ Перевод выполнен!\n"
            f"👤 Получатель: <b>{recipient['full_name']}</b> (<code>{recipient_id}</code>)\n"
            f"💸 Сумма: <b>{amt:,.2f} {sym}</b>{fee_line}"
        )
        return True, msg, info

    async def give_item(self, user_id: int, item_id: str, qty: int = 1) -> Tuple[bool, str]:
        if qty <= 0:
            return False, "❌ Количество должно быть больше 0."
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                row = await conn.fetchrow("SELECT * FROM users WHERE user_id = $1 FOR UPDATE", user_id)
                if not row:
                    return False, "❌ Профиль не найден."
                user = self._row_to_user(row)
                inv = _adjust_count_map(user.get("inventory") or {}, item_id, int(qty))
                await conn.execute(
                    "UPDATE users SET inventory_json = $1 WHERE user_id = $2",
                    json.dumps(inv, ensure_ascii=False),
                    user_id,
                )
        return True, "OK"

    async def take_item(self, user_id: int, item_id: str, qty: int = 1) -> Tuple[bool, str]:
        if qty <= 0:
            return False, "❌ Количество должно быть больше 0."
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                row = await conn.fetchrow("SELECT * FROM users WHERE user_id = $1 FOR UPDATE", user_id)
                if not row:
                    return False, "❌ Профиль не найден."
                user = self._row_to_user(row)
                cur_inv = dict(user.get("inventory") or {})
                if int(cur_inv.get(item_id, 0)) < int(qty):
                    return False, "❌ Недостаточно предметов в инвентаре."
                inv = _adjust_count_map(cur_inv, item_id, -int(qty))
                await conn.execute(
                    "UPDATE users SET inventory_json = $1 WHERE user_id = $2",
                    json.dumps(inv, ensure_ascii=False),
                    user_id,
                )
        return True, "OK"

    def get_inventory_summary(self, user: Dict[str, Any]) -> List[Dict[str, Any]]:
        cat = get_all_items_catalog()
        result: List[Dict[str, Any]] = []
        for item_id, qty in (user.get("inventory") or {}).items():
            if int(qty) <= 0:
                continue
            meta = cat.get(item_id) or {"id": item_id, "name": item_id, "kind": "unknown", "sell_rub": 0.0}
            result.append(
                {
                    "id": item_id,
                    "name": meta.get("name", item_id),
                    "kind": meta.get("kind", "unknown"),
                    "rarity": meta.get("rarity"),
                    "qty": int(qty),
                    "sell_rub": float(meta.get("sell_rub") or 0.0),
                }
            )
        return result

    # ==================== ПРОПУСКИ И МИФИКИ (ТОЛЬКО ЗА $) ====================

    async def buy_month_pass_usd(self, user_id: int) -> Tuple[bool, str]:
        now = time.time()
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                row = await conn.fetchrow("SELECT * FROM users WHERE user_id = $1 FOR UPDATE", user_id)
                if not row:
                    return False, "❌ Профиль не найден."
                user = self._row_to_user(row)
                price = round(float(MONTH_PASS_PRICE_USD), 2)
                if float(user["usd"]) < price:
                    return False, f"❌ Недостаточно долларов (нужно <b>{price:,.2f} $</b>)."

                cur_until = float(user.get("pass_until") or 0.0)
                new_until = max(cur_until, now) + float(MONTH_PASS_DURATION_SEC)
                await self.save_user_fields(
                    user_id,
                    {
                        "usd": round(float(user["usd"]) - price, 2),
                        "pass_until": new_until,
                    },
                )

        return True, (
            f"🎟 <b>Месячный пропуск активирован на 30 дней!</b>\n"
            f"💲 Списано: <b>{price:,.2f} $</b>"
        )

    async def buy_mythic_item_usd(self, user_id: int, item_id: str) -> Tuple[bool, str]:
        item = SHOP_CRAFT_ITEMS.get(item_id)
        if not item:
            return False, "❌ Мифический предмет не найден."

        pool = await self.get_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                row = await conn.fetchrow("SELECT * FROM users WHERE user_id = $1 FOR UPDATE", user_id)
                if not row:
                    return False, "❌ Профиль не найден."
                user = self._row_to_user(row)
                price = round(float(item.get("shop_usd") or MYTHIC_SHOP_PRICE_USD), 2)
                if float(user["usd"]) < price:
                    return False, f"❌ Недостаточно долларов (нужно <b>{price:,.2f} $</b>)."

                inv = _adjust_count_map(user.get("inventory") or {}, item_id, 1)
                await self.save_user_fields(
                    user_id,
                    {
                        "usd": round(float(user["usd"]) - price, 2),
                        "inventory": inv,
                    },
                )

        return True, (
            f"✨ Куплен мифический предмет: <b>{item['name']}</b>!\n"
            f"💲 Списано: <b>{price:,.2f} $</b> · Эффект: <b>x2 ЗП и 0 сек. КД</b>."
        )

    # ==================== КЕЙСЫ, ГАРАНТ (20-Й КЕЙС), X5 И ОСКОЛКИ ====================

    def _pick_asset_by_class(self, kind: str, tier_class: str, houses_map: Dict[str, int]) -> Tuple[str, str, str]:
        if kind == "auto":
            pool_ids = [cid for cid, cfg in CARS.items() if cfg.get("class") == tier_class]
            if not pool_ids:
                pool_ids = list(CARS.keys())
            chosen_id = random.choice(pool_ids)
            return "car", chosen_id, f"🚗 {CARS[chosen_id]['name']}"

        if kind == "house":
            pool_ids = [hid for hid, cfg in HOUSES.items() if cfg.get("class") == tier_class]
            if not pool_ids:
                pool_ids = list(HOUSES.keys())
            chosen_id = random.choice(pool_ids)
            return "house", chosen_id, f"🏠 {HOUSES[chosen_id]['class_name']}"

        candidates: List[Tuple[str, str, str]] = []
        for cid, cfg in CARS.items():
            if cfg.get("class") == tier_class:
                candidates.append(("car", cid, f"🚗 {cfg['name']}"))
        for hid, cfg in HOUSES.items():
            if cfg.get("class") == tier_class:
                candidates.append(("house", hid, f"🏠 {cfg['class_name']}"))
        if not candidates:
            return self._pick_asset_by_class("auto", tier_class, houses_map)
        return random.choice(candidates)

    async def buy_shop_item(self, user_id: int, item_id: str, qty: int = 1) -> Tuple[bool, str]:
        qty = max(1, int(qty))
        cfg = SHOP_ITEMS.get(item_id)
        if not cfg:
            return False, "❌ Товар не найден в магазине."

        curr = str(cfg.get("currency") or "RUB").upper()
        sym = "₽" if curr == "RUB" else "$"
        bal_col = "rub" if curr == "RUB" else "usd"
        total_price = round(float(cfg["price"]) * qty, 2)

        pool = await self.get_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                row = await conn.fetchrow("SELECT * FROM users WHERE user_id = $1 FOR UPDATE", user_id)
                if not row:
                    return False, "❌ Профиль не найден."
                user = self._row_to_user(row)
                if float(user[bal_col]) < total_price:
                    return False, f"❌ Недостаточно средств (нужно <b>{total_price:,.2f} {sym}</b>)."

                new_bal = round(float(user[bal_col]) - total_price, 2)
                updates: Dict[str, Any] = {bal_col: new_bal}
                cat_kind = cfg.get("category")

                if cat_kind == "case":
                    case_id = str(cfg.get("grant_id") or item_id)
                    cases = _adjust_count_map(user.get("cases") or {}, case_id, qty * int(cfg.get("grant_qty") or 1))
                    updates["cases"] = cases
                elif cat_kind == "med":
                    hp_add = int(cfg.get("hp_restore") or 0) * qty
                    max_hp = int(user.get("max_hp") or MAX_HP)
                    updates["hp"] = min(max_hp, int(user.get("hp") or 0) + hp_add)
                elif cat_kind == "boost":
                    e_add = int(cfg.get("energy_restore") or 0) * qty
                    s_add = int(cfg.get("stamina_restore") or 0) * qty
                    hp_add = int(cfg.get("hp_restore") or 0) * qty
                    updates["energy"] = min(int(user.get("max_energy") or START_ENERGY), int(user.get("energy") or 0) + e_add)
                    updates["stamina"] = min(int(user.get("max_stamina") or START_STAMINA), int(user.get("stamina") or 0) + s_add)
                    if hp_add > 0:
                        updates["hp"] = min(int(user.get("max_hp") or MAX_HP), int(user.get("hp") or 0) + hp_add)
                elif cat_kind == "cd":
                    charges = int(cfg.get("cd_charges") or 1) * qty
                    new_mult = min(float(user.get("cd_boost_mult") or 1.0), float(cfg.get("cd_mult") or 1.0))
                    updates["cd_boost_charges"] = int(user.get("cd_boost_charges") or 0) + charges
                    updates["cd_boost_mult"] = new_mult
                elif cat_kind == "pack":
                    inv = dict(user.get("inventory") or {})
                    for res_id, res_qty in (cfg.get("items") or {}).items():
                        inv = _adjust_count_map(inv, str(res_id), int(res_qty) * qty)
                    updates["inventory"] = inv

                await self.save_user_fields(user_id, updates)

        return True, f"✅ Куплено: <b>{cfg['emoji']} {cfg['name']}</b> (x{qty}) за <b>{total_price:,.2f} {sym}</b>."

    async def open_cases_batch(
        self,
        user_id: int,
        case_id: str,
        qty: int = 1,
        buy_if_missing: bool = False,
    ) -> Tuple[bool, str, Dict[str, Any]]:
        qty = max(1, min(20, int(qty)))
        c_cfg = CASES.get(case_id)
        if not c_cfg:
            return False, "❌ Кейс не найден.", {}

        pool = await self.get_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                row = await conn.fetchrow("SELECT * FROM users WHERE user_id = $1 FOR UPDATE", user_id)
                if not row:
                    return False, "❌ Профиль не найден.", {}
                user = self._row_to_user(row)

                cases = dict(user.get("cases") or {})
                have_cases = int(cases.get(case_id, 0))
                need_buy = max(0, qty - have_cases)
                if need_buy > 0 and not buy_if_missing:
                    return False, f"❌ Недостаточно кейсов «<b>{c_cfg['name']}</b>» (нужно {qty}, есть {have_cases}).", {}

                cur_rub = float(user.get("rub") or 0.0)
                cur_usd = float(user.get("usd") or 0.0)
                if need_buy > 0:
                    total_buy_price = round(float(c_cfg["price"]) * need_buy, 2)
                    if c_cfg["currency"] == "RUB":
                        if cur_rub < total_buy_price:
                            return False, f"❌ Недостаточно рублей (нужно <b>{total_buy_price:,.0f} ₽</b>).", {}
                        cur_rub = round(cur_rub - total_buy_price, 2)
                    else:
                        if cur_usd < total_buy_price:
                            return False, f"❌ Недостаточно долларов (нужно <b>{total_buy_price:,.2f} $</b>).", {}
                        cur_usd = round(cur_usd - total_buy_price, 2)

                used_from_inv = min(have_cases, qty)
                if used_from_inv > 0:
                    cases = _adjust_count_map(cases, case_id, -used_from_inv)

                kind = str(c_cfg["kind"])
                pity_every = int(c_cfg.get("pity_every") or 0)
                auto_pity = int(user.get("auto_pity") or 0)
                house_pity = int(user.get("house_pity") or 0)
                houses_map = dict(user.get("houses") or {})
                cars_list = list(user.get("cars") or [])

                drop_lines: List[str] = []
                pity_hits = 0
                tier_names = {"low": "Обычный", "mid": "Средний класс", "prem": "Элитный класс"}

                for _ in range(qty):
                    pity_triggered = False
                    if kind == "auto" and pity_every > 0:
                        auto_pity += 1
                        if auto_pity >= pity_every:
                            pity_triggered = True
                            pity_hits += 1
                            auto_pity = 0
                    elif kind == "house" and pity_every > 0:
                        house_pity += 1
                        if house_pity >= pity_every:
                            pity_triggered = True
                            pity_hits += 1
                            house_pity = 0

                    weights = c_cfg["pity_weights"] if pity_triggered else c_cfg["normal_weights"]
                    tiers = list(weights.keys())
                    tier_weights = [float(weights[t]) for t in tiers]
                    chosen_tier = random.choices(tiers, weights=tier_weights, k=1)[0]

                    asset_kind, asset_id, asset_label = self._pick_asset_by_class(kind, chosen_tier, houses_map)
                    note_suffix = ""
                    if asset_kind == "car":
                        cars_list.append(asset_id)
                    else:
                        total_houses = sum(int(v) for v in houses_map.values())
                        h_cfg = HOUSES.get(asset_id) or {}
                        max_same = int(h_cfg.get("max_buy") or 5)
                        cur_same = int(houses_map.get(asset_id, 0))
                        if total_houses < MAX_HOUSES_TOTAL and cur_same < max_same:
                            houses_map = _adjust_count_map(houses_map, asset_id, 1)
                        else:
                            comp_rub = round(float(h_cfg.get("salvage_rub") or 30_000.0), 2)
                            cur_rub = round(cur_rub + comp_rub, 2)
                            note_suffix = f" [лимит -> +{comp_rub:,.0f} ₽]"

                    g_mark = " ✨ГАРАНТ" if pity_triggered else ""
                    drop_lines.append(f"• <b>{asset_label}</b> ({tier_names.get(chosen_tier, chosen_tier)}){g_mark}{note_suffix}")

                updates: Dict[str, Any] = {
                    "rub": cur_rub,
                    "usd": cur_usd,
                    "cases": cases,
                    "cars": cars_list,
                    "houses": houses_map,
                    "auto_pity": auto_pity,
                    "house_pity": house_pity,
                }
                await self.save_user_fields(user_id, updates)

        info = {
            "case_id": case_id,
            "qty": qty,
            "pity_hits": pity_hits,
            "auto_pity": auto_pity,
            "house_pity": house_pity,
        }
        header = f"{c_cfg['emoji']} <b>Открыто {c_cfg['name']} x{qty}</b>"
        if pity_hits > 0:
            header += f" (✨ сработал гарант: <b>{pity_hits}</b>)"
        msg = header + "\n━━━━━━━━━━━━━━━━━━━━\n" + "\n".join(drop_lines)
        return True, msg, info

    async def open_case(self, user_id: int, case_id: str, buy_if_missing: bool = False) -> Tuple[bool, str, Dict[str, Any]]:
        return await self.open_cases_batch(user_id=user_id, case_id=case_id, qty=1, buy_if_missing=buy_if_missing)

    async def craft_case_from_shards(self, user_id: int, case_id: str = "case_auto", shards_cost: Optional[int] = None) -> Tuple[bool, str]:
        if case_id not in CASES:
            return False, "❌ Неизвестный кейс."
        cost = int(shards_cost) if shards_cost is not None else int(CASE_SHARD_RECIPES.get(case_id, 100))
        cost = max(10, cost)

        pool = await self.get_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                row = await conn.fetchrow("SELECT * FROM users WHERE user_id = $1 FOR UPDATE", user_id)
                if not row:
                    return False, "❌ Профиль не найден."
                user = self._row_to_user(row)
                cur_shards = int(user.get("case_shards") or 0)
                if cur_shards < cost:
                    return False, f"❌ Недостаточно осколков (нужно <b>{cost}</b>, у вас <b>{cur_shards}</b>)."

                cases = _adjust_count_map(user.get("cases") or {}, case_id, 1)
                await self.save_user_fields(
                    user_id,
                    {
                        "case_shards": cur_shards - cost,
                        "cases": cases,
                    },
                )

        c_cfg = CASES[case_id]
        return True, f"✨ Собрано из {cost} осколков: <b>{c_cfg['emoji']} {c_cfg['name']}</b> (+1)!"

    async def salvage_craft_to_shards(self, user_id: int, item_id: str, qty: int = 1) -> Tuple[bool, str]:
        qty = max(1, int(qty))
        meta = get_all_items_catalog().get(item_id)
        if not meta or meta.get("kind") != "craft":
            return False, "❌ В осколки можно разобрать только крафт-предмет."
        rarity = str(meta.get("rarity") or "Обычный")
        shards_per_one = int(CRAFT_SALVAGE_SHARDS.get(rarity, 5))

        pool = await self.get_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                row = await conn.fetchrow("SELECT * FROM users WHERE user_id = $1 FOR UPDATE", user_id)
                if not row:
                    return False, "❌ Профиль не найден."
                user = self._row_to_user(row)
                inv = dict(user.get("inventory") or {})
                if int(inv.get(item_id, 0)) < qty:
                    return False, "❌ Недостаточно крафт-предметов в инвентаре."

                new_inv = _adjust_count_map(inv, item_id, -qty)
                total_shards = shards_per_one * qty
                await self.save_user_fields(
                    user_id,
                    {
                        "inventory": new_inv,
                        "case_shards": int(user.get("case_shards") or 0) + total_shards,
                    },
                )

        return True, f"🧩 Разобрано <b>{meta['name']} x{qty}</b> -> получено <b>+{total_shards} осколков кейсов</b>."

    # ==================== ТЮНИНГ И РАЗБОР ДУБЛЕЙ ====================

    async def upgrade_car(self, user_id: int, car_id: str) -> Tuple[bool, str]:
        cfg = CARS.get(car_id)
        if not cfg:
            return False, "❌ Машина не найдена."

        pool = await self.get_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                row = await conn.fetchrow("SELECT * FROM users WHERE user_id = $1 FOR UPDATE", user_id)
                if not row:
                    return False, "❌ Профиль не найден."
                user = self._row_to_user(row)
                if car_id not in (user.get("cars") or []):
                    return False, "❌ У вас нет этой машины."

                upgrades = dict(user.get("asset_upgrades") or {})
                cur_lvl = int(upgrades.get(car_id, 1))
                if cur_lvl >= MAX_ASSET_UPGRADE_LEVEL:
                    return False, f"❌ Машина уже прокачана до максимума ({MAX_ASSET_UPGRADE_LEVEL} ур.)."

                cost = round(float(cfg["price_rub"]) * 0.35 * cur_lvl, 2)
                if float(user["rub"]) < cost:
                    return False, f"❌ Для тюнинга нужно <b>{cost:,.0f} ₽</b>."

                new_lvl = cur_lvl + 1
                upgrades[car_id] = new_lvl
                await self.save_user_fields(
                    user_id,
                    {
                        "rub": round(float(user["rub"]) - cost, 2),
                        "asset_upgrades": upgrades,
                    },
                )

        return True, (
            f"🔧 <b>Тюнинг выполнен — {cfg['name']}</b>\n"
            f"📈 Уровень: <b>{cur_lvl} → {new_lvl}</b> (+{(new_lvl - 1) * 3}% к ЗП и +{(new_lvl - 1) * 10} кубков за объект)."
        )

    async def upgrade_house(self, user_id: int, house_id: str) -> Tuple[bool, str]:
        cfg = HOUSES.get(house_id)
        if not cfg:
            return False, "❌ Дом не найден."

        pool = await self.get_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                row = await conn.fetchrow("SELECT * FROM users WHERE user_id = $1 FOR UPDATE", user_id)
                if not row:
                    return False, "❌ Профиль не найден."
                user = self._row_to_user(row)
                if int((user.get("houses") or {}).get(house_id, 0)) <= 0:
                    return False, "❌ У вас нет этого жилья."

                upgrades = dict(user.get("asset_upgrades") or {})
                cur_lvl = int(upgrades.get(house_id, 1))
                if cur_lvl >= MAX_ASSET_UPGRADE_LEVEL:
                    return False, f"❌ Жильё уже улучшено до максимума ({MAX_ASSET_UPGRADE_LEVEL} ур.)."

                cost = round(float(cfg["price_rub"]) * 0.35 * cur_lvl, 2)
                if float(user["rub"]) < cost:
                    return False, f"❌ Для улучшения нужно <b>{cost:,.0f} ₽</b>."

                new_lvl = cur_lvl + 1
                upgrades[house_id] = new_lvl
                await self.save_user_fields(
                    user_id,
                    {
                        "rub": round(float(user["rub"]) - cost, 2),
                        "asset_upgrades": upgrades,
                    },
                )

        return True, (
            f"🏗 <b>Ремонт завершён — {cfg['class_name']}</b>\n"
            f"📈 Уровень: <b>{cur_lvl} → {new_lvl}</b> (+{(new_lvl - 1) * 3}% к ЗП и +{(new_lvl - 1) * 10} кубков за объект)."
        )

    async def salvage_duplicate_car(self, user_id: int, car_id: str, mode: str = "rub") -> Tuple[bool, str]:
        cfg = CARS.get(car_id)
        if not cfg:
            return False, "❌ Машина не найдена."
        mode = (mode or "rub").lower().strip()
        if mode not in ("rub", "shards"):
            return False, "❌ Режим разбора должен быть 'rub' или 'shards'."

        pool = await self.get_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                row = await conn.fetchrow("SELECT * FROM users WHERE user_id = $1 FOR UPDATE", user_id)
                if not row:
                    return False, "❌ Профиль не найден."
                user = self._row_to_user(row)
                cars = list(user.get("cars") or [])
                if cars.count(car_id) < 2:
                    return False, "❌ Разобрать можно только дубликат (нужно минимум 2 одинаковых авто)."

                cars.remove(car_id)
                if mode == "rub":
                    gain = round(float(cfg.get("salvage_rub") or 25_000.0), 2)
                    await self.save_user_fields(
                        user_id,
                        {
                            "cars": cars,
                            "rub": round(float(user["rub"]) + gain, 2),
                            "earned_rub": round(float(user["earned_rub"]) + gain, 2),
                        },
                    )
                    return True, f"♻️ Дубликат <b>{cfg['name']}</b> разобран: получено <b>+{gain:,.0f} ₽</b>."

                shards_gain = int(cfg.get("shards") or 15)
                await self.save_user_fields(
                    user_id,
                    {
                        "cars": cars,
                        "case_shards": int(user.get("case_shards") or 0) + shards_gain,
                    },
                )
                return True, f"🧩 Дубликат <b>{cfg['name']}</b> переплавлен: получено <b>+{shards_gain} осколков кейсов</b>."

    async def salvage_duplicate_house(self, user_id: int, house_id: str, mode: str = "rub") -> Tuple[bool, str]:
        cfg = HOUSES.get(house_id)
        if not cfg:
            return False, "❌ Дом не найден."
        mode = (mode or "rub").lower().strip()
        if mode not in ("rub", "shards"):
            return False, "❌ Режим разбора должен быть 'rub' или 'shards'."

        pool = await self.get_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                row = await conn.fetchrow("SELECT * FROM users WHERE user_id = $1 FOR UPDATE", user_id)
                if not row:
                    return False, "❌ Профиль не найден."
                user = self._row_to_user(row)
                houses = dict(user.get("houses") or {})
                if int(houses.get(house_id, 0)) < 2:
                    return False, "❌ Разобрать можно только дубликат жилья (нужно минимум 2 одинаковых объекта)."

                new_houses = _adjust_count_map(houses, house_id, -1)
                if mode == "rub":
                    gain = round(float(cfg.get("salvage_rub") or 30_000.0), 2)
                    await self.save_user_fields(
                        user_id,
                        {
                            "houses": new_houses,
                            "rub": round(float(user["rub"]) + gain, 2),
                            "earned_rub": round(float(user["earned_rub"]) + gain, 2),
                        },
                    )
                    return True, f"♻️ Дубликат «<b>{cfg['class_name']}</b>» разобран: получено <b>+{gain:,.0f} ₽</b>."

                shards_gain = int(cfg.get("shards") or 18)
                await self.save_user_fields(
                    user_id,
                    {
                        "houses": new_houses,
                        "case_shards": int(user.get("case_shards") or 0) + shards_gain,
                    },
                )
                return True, f"🧩 Дубликат «<b>{cfg['class_name']}</b>» разобран: получено <b>+{shards_gain} осколков кейсов</b>."

    # ==================== БИЗНЕСЫ: ПОКУПКА (3 ОБЫЧНЫХ / 1 ЛИМИТ НА СЕРВЕР), ПРОКАЧКА 1-5, КАЗНА ====================

    async def buy_business(self, user_id: int, biz_id: str) -> Tuple[bool, str]:
        b_cfg = BUSINESSES.get(biz_id)
        if not b_cfg:
            return False, "❌ Бизнес не найден."

        price = round(float(b_cfg["price_rub"]), 2)
        is_limited = bool(b_cfg.get("limited"))

        pool = await self.get_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                row = await conn.fetchrow("SELECT * FROM users WHERE user_id = $1 FOR UPDATE", user_id)
                if not row:
                    return False, "❌ Профиль не найден."
                user = self._row_to_user(row)

                if float(user["rub"]) < price:
                    return False, f"❌ Недостаточно рублей для покупки (нужно <b>{price:,.0f} ₽</b>)."

                biz_map = dict(user.get("businesses") or {})
                cur_cnt = int(biz_map.get(biz_id, 0))

                if is_limited:
                    if cur_cnt >= MAX_LIMITED_BIZ_SERVERWIDE:
                        return False, "❌ Этот лимитированный бизнес уже принадлежит вам (лимит: 1 шт. на сервер)."
                    all_rows = await conn.fetch("SELECT user_id, businesses_json FROM users WHERE user_id <> $1", user_id)
                    for other in all_rows:
                        other_biz = _decode_json_dict(other["businesses_json"])
                        if int(other_biz.get(biz_id, 0)) > 0:
                            return False, f"❌ Лимитированный бизнес «<b>{b_cfg['name']}</b>» уже занят другим игроком (1 шт. на весь сервер)."
                else:
                    if cur_cnt >= MAX_REGULAR_BIZ_PER_USER:
                        return False, f"❌ Лимит этого бизнеса: не более <b>{MAX_REGULAR_BIZ_PER_USER} шт.</b> на один аккаунт."

                biz_map[biz_id] = cur_cnt + 1
                biz_levels = dict(user.get("biz_levels") or {})
                biz_levels.setdefault(biz_id, 1)

                await self.save_user_fields(
                    user_id,
                    {
                        "rub": round(float(user["rub"]) - price, 2),
                        "businesses": biz_map,
                        "biz_levels": biz_levels,
                    },
                )

        kind_label = "лимитированный бизнес (1/сервер)" if is_limited else f"бизнес ({cur_cnt + 1}/{MAX_REGULAR_BIZ_PER_USER} на аккаунт)"
        return True, f"{b_cfg['emoji']} Приобретён {kind_label}: <b>{b_cfg['name']}</b> за <b>{price:,.0f} ₽</b>!"

    async def upgrade_business(self, user_id: int, biz_id: str) -> Tuple[bool, str]:
        b_cfg = BUSINESSES.get(biz_id)
        if not b_cfg:
            return False, "❌ Бизнес не найден."

        pool = await self.get_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                row = await conn.fetchrow("SELECT * FROM users WHERE user_id = $1 FOR UPDATE", user_id)
                if not row:
                    return False, "❌ Профиль не найден."
                user = self._row_to_user(row)

                if int((user.get("businesses") or {}).get(biz_id, 0)) <= 0:
                    return False, "❌ У вас нет этого бизнеса."

                biz_levels = dict(user.get("biz_levels") or {})
                cur_lvl = max(1, min(MAX_BIZ_UPGRADE_LEVEL, int(biz_levels.get(biz_id, 1))))
                if cur_lvl >= MAX_BIZ_UPGRADE_LEVEL:
                    return False, f"❌ Бизнес уже прокачан до максимального <b>{MAX_BIZ_UPGRADE_LEVEL}</b> уровня."

                chance, mult = BIZ_UPGRADE_RULES.get(cur_lvl, (50.0, 1.0))
                cost = round(float(b_cfg["price_rub"]) * float(mult), 2)
                if float(user["rub"]) < cost:
                    return False, f"❌ Для прокачки нужно <b>{cost:,.0f} ₽</b>."

                new_rub = round(float(user["rub"]) - cost, 2)
                success = random.uniform(0.0, 100.0) < float(chance)
                if success:
                    new_lvl = cur_lvl + 1
                    biz_levels[biz_id] = new_lvl
                    await self.save_user_fields(user_id, {"rub": new_rub, "biz_levels": biz_levels})
                    return True, f"🎉 Успешная прокачка! «<b>{b_cfg['name']}</b>» теперь <b>{new_lvl} ур.</b> (списано {cost:,.0f} ₽)."

                await self.save_user_fields(user_id, {"rub": new_rub})
                return False, f"💥 Прокачка не удалась (шанс был {chance:g}%). Уровень «<b>{b_cfg['name']}</b>» остался <b>{cur_lvl}</b> (списано {cost:,.0f} ₽)."

    async def get_limited_businesses_overview(self) -> List[Dict[str, Any]]:
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            treasury_rows = await conn.fetch("SELECT biz_id, balance_rub FROM biz_treasury")
            treasury_map: Dict[str, float] = {
                str(r["biz_id"]): round(float(r["balance_rub"] or 0.0), 2)
                for r in treasury_rows
            }
            user_rows = await conn.fetch("SELECT user_id, full_name, username, businesses_json, biz_levels_json FROM users")

        owners_by_biz: Dict[str, Dict[str, Any]] = {}
        for urow in user_rows:
            u_biz = _decode_json_dict(urow["businesses_json"])
            u_lvls = _decode_json_dict(urow["biz_levels_json"])
            for bid in LIMITED_BIZ_IDS:
                if int(u_biz.get(bid, 0)) > 0:
                    owners_by_biz[bid] = {
                        "owner_id": int(urow["user_id"]),
                        "owner_name": str(urow["full_name"] or "Игрок"),
                        "owner_username": str(urow["username"] or ""),
                        "level": max(1, min(MAX_BIZ_UPGRADE_LEVEL, int(u_lvls.get(bid, 1)))),
                    }

        result: List[Dict[str, Any]] = []
        for bid in LIMITED_BIZ_IDS:
            b_cfg = BUSINESSES[bid]
            own = owners_by_biz.get(bid)
            result.append(
                {
                    "biz_id": bid,
                    "name": b_cfg["name"],
                    "emoji": b_cfg["emoji"],
                    "price_rub": float(b_cfg["price_rub"]),
                    "treasury_rub": treasury_map.get(bid, 0.0),
                    "owner_id": own["owner_id"] if own else None,
                    "owner_name": own["owner_name"] if own else None,
                    "owner_username": own["owner_username"] if own else None,
                    "level": own["level"] if own else 1,
                }
            )
        return result

    # ==================== КВЕСТЫ ====================

    async def get_or_refresh_quests(self, user_id: int) -> List[Dict[str, Any]]:
        user = await self.get_user(user_id)
        if not user:
            return []
        now = time.time()
        q_state = dict(user.get("quests") or {})
        reset_at = float(q_state.get("reset_at") or 0.0)
        items = q_state.get("items")

        if not isinstance(items, list) or len(items) == 0 or now >= reset_at:
            fresh_items: List[Dict[str, Any]] = []
            for tpl in DAILY_QUEST_TEMPLATES:
                fresh_items.append(
                    {
                        "code": tpl["code"],
                        "title": tpl["title"],
                        "desc": tpl["desc"],
                        "metric": tpl["metric"],
                        "progress": 0,
                        "target": int(tpl["target"]),
                        "claimed": False,
                        "reward_rub": float(tpl["reward_rub"]),
                        "reward_usd": float(tpl["reward_usd"]),
                        "reward_xp": int(tpl["reward_xp"]),
                        "reward_shards": int(tpl["reward_shards"]),
                    }
                )
            q_state = {"reset_at": now + 86400.0, "items": fresh_items}
            await self.save_user_fields(user_id, {"quests": q_state})
            return fresh_items

        return items

    async def record_quest_progress(self, user_id: int, metric: str, amount: int = 1) -> None:
        if amount <= 0:
            return
        items = await self.get_or_refresh_quests(user_id)
        if not items:
            return
        user = await self.get_user(user_id)
        if not user:
            return
        q_state = dict(user.get("quests") or {})
        changed = False
        for q in items:
            if q.get("metric") == metric and not q.get("claimed"):
                cur_p = int(q.get("progress") or 0)
                tgt = int(q.get("target") or 1)
                if cur_p < tgt:
                    q["progress"] = min(tgt, cur_p + int(amount))
                    changed = True
        if changed:
            q_state["items"] = items
            await self.save_user_fields(user_id, {"quests": q_state})

    async def claim_quest_reward(self, user_id: int, quest_code: str) -> Tuple[bool, str]:
        items = await self.get_or_refresh_quests(user_id)
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                row = await conn.fetchrow("SELECT * FROM users WHERE user_id = $1 FOR UPDATE", user_id)
                if not row:
                    return False, "❌ Профиль не найден."
                user = self._row_to_user(row)
                q_state = dict(user.get("quests") or {})
                q_list = list(q_state.get("items") or items)
                target_q: Optional[Dict[str, Any]] = None
                for q in q_list:
                    if q.get("code") == quest_code:
                        target_q = q
                        break

                if not target_q:
                    return False, "❌ Квест не найден."
                if target_q.get("claimed"):
                    return False, "❌ Награда за этот квест уже получена."
                if int(target_q.get("progress") or 0) < int(target_q.get("target") or 1):
                    return False, "❌ Квест ещё не выполнен."

                target_q["claimed"] = True
                q_state["items"] = q_list

                r_rub = round(float(target_q.get("reward_rub") or 0.0), 2)
                r_usd = round(float(target_q.get("reward_usd") or 0.0), 2)
                r_xp = int(target_q.get("reward_xp") or 0)
                r_shards = int(target_q.get("reward_shards") or 0)

                new_xp = int(user["xp"]) + r_xp
                new_lvl = compute_level_from_xp(new_xp)

                await self.save_user_fields(
                    user_id,
                    {
                        "rub": round(float(user["rub"]) + r_rub, 2),
                        "usd": round(float(user["usd"]) + r_usd, 2),
                        "earned_rub": round(float(user["earned_rub"]) + r_rub, 2),
                        "xp": new_xp,
                        "level": new_lvl,
                        "case_shards": int(user.get("case_shards") or 0) + r_shards,
                        "quests": q_state,
                    },
                )

        parts: List[str] = []
        if r_rub > 0:
            parts.append(f"<b>+{r_rub:,.0f} ₽</b>")
        if r_usd > 0:
            parts.append(f"<b>+{r_usd:,.2f} $</b>")
        if r_shards > 0:
            parts.append(f"<b>+{r_shards} осколков</b>")
        if r_xp > 0:
            parts.append(f"<b>+{r_xp} XP</b>")
        return True, f"🎯 Квест «<b>{target_q['title']}</b>» выполнен! Награда: " + " · ".join(parts)

    # ==================== БОНУС, БАНК, РАБОТЫ, МАРКЕТ, АРЕНДА, АУКЦИОН, КАЗИНО ====================

    async def get_bonus_state(self, user_id: int, cooldown_sec: float = 86400.0, streak_reset_sec: float = 172800.0) -> Dict[str, Any]:
        user = await self.get_user(user_id)
        if not user:
            return {"ready": False, "remaining_sec": cooldown_sec, "streak": 0}
        now = time.time()
        last_ts = float(user.get("last_bonus_ts") or 0.0)
        streak = int(user.get("bonus_streak") or 0)
        elapsed = max(0.0, now - last_ts)
        if last_ts > 0 and elapsed < cooldown_sec:
            return {
                "ready": False,
                "remaining_sec": round(cooldown_sec - elapsed, 1),
                "streak": streak,
            }
        effective_streak = streak if (last_ts > 0 and elapsed <= streak_reset_sec) else 0
        return {
            "ready": True,
            "remaining_sec": 0.0,
            "streak": effective_streak,
        }

    async def claim_daily_bonus(
        self,
        user_id: int,
        base_rub: float = 5_000.0,
        streak_step_rub: float = 1_500.0,
        max_streak: int = 7,
        bonus_usd: float = 10.0,
        cooldown_sec: float = 86400.0,
        streak_reset_sec: float = 172800.0,
    ) -> Tuple[bool, str, Dict[str, Any]]:
        now = time.time()
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                row = await conn.fetchrow("SELECT * FROM users WHERE user_id = $1 FOR UPDATE", user_id)
                if not row:
                    return False, "❌ Профиль не найден.", {}
                user = self._row_to_user(row)
                last_ts = float(user.get("last_bonus_ts") or 0.0)
                old_streak = int(user.get("bonus_streak") or 0)
                elapsed = max(0.0, now - last_ts)

                if last_ts > 0 and elapsed < cooldown_sec:
                    rem = int(cooldown_sec - elapsed)
                    hours = rem // 3600
                    mins = (rem % 3600) // 60
                    return False, f"⏳ Ежедневный бонус будет доступен через <b>{hours}ч {mins}м</b>.", {"remaining_sec": rem}

                if last_ts > 0 and elapsed <= streak_reset_sec:
                    new_streak = min(max_streak, old_streak + 1)
                else:
                    new_streak = 1

                pass_mult = 1.25 if user.get("has_pass") else 1.0
                reward_rub = round((base_rub + (new_streak - 1) * streak_step_rub) * pass_mult, 2)
                reward_usd = round(float(bonus_usd) * (1.2 if user.get("has_pass") else 1.0), 2)

                await conn.execute(
                    """
                    UPDATE users
                    SET rub = ROUND((rub + $1)::numeric, 2),
                        usd = ROUND((usd + $2)::numeric, 2),
                        earned_rub = ROUND((earned_rub + $1)::numeric, 2),
                        last_bonus_ts = $3,
                        bonus_streak = $4
                    WHERE user_id = $5
                    """,
                    reward_rub,
                    reward_usd,
                    now,
                    new_streak,
                    user_id,
                )

        info = {"streak": new_streak, "rub": reward_rub, "usd": reward_usd}
        msg = (
            f"🎁 <b>Ежедневный бонус получен!</b> (Стрик: <b>{new_streak} дн.</b>)\n"
            f"💵 Начислено: <b>+{reward_rub:,.2f} ₽</b>"
            + (f" и <b>+{reward_usd:,.2f} $</b>" if reward_usd > 0 else "")
        )
        return True, msg, info

    async def calculate_cups(self, user: Dict[str, Any]) -> int:
        base_cups = int(user.get("cups") or 0)
        upgrades = user.get("asset_upgrades") or {}

        car_cups = 0
        for cid in (user.get("cars") or []):
            if cid in CARS:
                u_lvl = max(1, min(MAX_ASSET_UPGRADE_LEVEL, int(upgrades.get(cid, 1))))
                car_cups += int(CARS[cid].get("cups", 0)) + (u_lvl - 1) * 10

        house_cups = 0
        for hid, cnt in (user.get("houses") or {}).items():
            if hid in HOUSES and int(cnt) > 0:
                u_lvl = max(1, min(MAX_ASSET_UPGRADE_LEVEL, int(upgrades.get(hid, 1))))
                house_cups += (int(HOUSES[hid].get("cups", 0)) + (u_lvl - 1) * 10) * int(cnt)

        biz_levels = user.get("biz_levels") or {}
        biz_cups = 0
        for bid, cnt in (user.get("businesses") or {}).items():
            if bid in BUSINESSES and int(cnt) > 0:
                b_cfg = BUSINESSES[bid]
                lvl = max(1, min(MAX_BIZ_UPGRADE_LEVEL, int(biz_levels.get(bid, 1))))
                biz_cups += (int(b_cfg.get("cups", 0)) + max(0, lvl - 1) * 15) * int(cnt)
        return base_cups + car_cups + house_cups + biz_cups

    async def add_biz_treasury(self, biz_id: str, amount_rub: float) -> None:
        if amount_rub <= 0 or biz_id not in BUSINESSES:
            return
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            await conn.execute(
                """
                INSERT INTO biz_treasury (biz_id, balance_rub, last_daily_ts)
                VALUES ($1, $2, $3)
                ON CONFLICT (biz_id) DO UPDATE
                SET balance_rub = ROUND((biz_treasury.balance_rub + $2)::numeric, 2)
                """,
                biz_id,
                round(float(amount_rub), 2),
                time.time(),
            )

    async def get_biz_treasury(self, biz_id: str) -> float:
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            row = await conn.fetchrow("SELECT balance_rub FROM biz_treasury WHERE biz_id = $1", biz_id)
            return round(float(row["balance_rub"]), 2) if row else 0.0

    async def claim_biz_treasury(self, user_id: int, biz_id: str) -> Tuple[bool, str]:
        user = await self.get_user(user_id)
        if not user:
            return False, "❌ Профиль не найден."
        if int((user.get("businesses") or {}).get(biz_id, 0)) <= 0:
            return False, "❌ У вас нет этого лимитированного бизнеса."
        b_cfg = BUSINESSES.get(biz_id)
        if not b_cfg or not b_cfg.get("limited"):
            return False, "❌ У этого бизнеса нет отдельной казны."

        pool = await self.get_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                row = await conn.fetchrow("SELECT balance_rub FROM biz_treasury WHERE biz_id = $1 FOR UPDATE", biz_id)
                tr = round(float(row["balance_rub"]), 2) if row else 0.0
                if tr <= 0:
                    return False, f"В казне «<b>{b_cfg['name']}</b>» пока <b>0 ₽</b>."

                lvl = max(1, min(MAX_BIZ_UPGRADE_LEVEL, int((user.get("biz_levels") or {}).get(biz_id, 1))))
                bonus_pct = (lvl - 1) * 15
                total_payout = round(tr * (1.0 + bonus_pct / 100.0), 2)

                await conn.execute("UPDATE biz_treasury SET balance_rub = 0.0 WHERE biz_id = $1", biz_id)
                await conn.execute(
                    """
                    UPDATE users
                    SET rub = ROUND((rub + $1)::numeric, 2),
                        earned_rub = ROUND((earned_rub + $1)::numeric, 2)
                    WHERE user_id = $2
                    """,
                    total_payout,
                    user_id,
                )

        bonus_note = f" (включая +{bonus_pct}% за {lvl} ур.)" if bonus_pct > 0 else ""
        return True, f"💰 Забрано из казны «<b>{b_cfg['name']}</b>»: <b>+{total_payout:,.2f} ₽</b>{bonus_note}."

    async def accrue_bank_interest(self, user_id: int) -> Tuple[int, float]:
        user = await self.get_user(user_id)
        if not user:
            return 0, 0.0
        bank_bal = float(user.get("bank_rub") or 0.0)
        last_ts = float(user.get("last_bank_ts") or time.time())
        now = time.time()

        if bank_bal <= 0:
            await self.save_user_fields(user_id, {"last_bank_ts": now})
            return 0, 0.0

        elapsed = max(0.0, now - last_ts)
        periods = int(elapsed // BANK_PERIOD_SEC)
        if periods <= 0:
            return 0, 0.0

        rate = BANK_INTEREST_RATE * (1.15 if user.get("has_pass") else 1.0)
        cur_bank = bank_bal
        total_added = 0.0
        for _ in range(periods):
            inc = round(cur_bank * rate, 2)
            cur_bank = round(cur_bank + inc, 2)
            total_added = round(total_added + inc, 2)

        new_last_ts = last_ts + periods * BANK_PERIOD_SEC
        await self.save_user_fields(
            user_id,
            {
                "bank_rub": cur_bank,
                "earned_rub": round(float(user.get("earned_rub") or 0.0) + total_added, 2),
                "last_bank_ts": new_last_ts,
            },
        )
        return periods, total_added

    async def process_daily_bank_treasury(self) -> None:
        pool = await self.get_pool()
        now = time.time()
        async with pool.acquire() as conn:
            row = await conn.fetchrow("SELECT balance_rub, last_daily_ts FROM biz_treasury WHERE biz_id = 'biz_bank'")
            if not row:
                return
            last_daily = float(row["last_daily_ts"] or now)
            if now - last_daily >= 86400:
                top_users = await conn.fetch("SELECT SUM(bank_rub) AS total_bank FROM users")
                total_bank = float(top_users[0]["total_bank"] or 0.0) if top_users else 0.0
                daily_div = round(total_bank * 0.005, 2)
                await conn.execute(
                    """
                    UPDATE biz_treasury
                    SET balance_rub = ROUND((balance_rub + $1)::numeric, 2),
                        last_daily_ts = $2
                    WHERE biz_id = 'biz_bank'
                    """,
                    daily_div,
                    now,
                )

    def _calc_work_bonus_multiplier(self, user: Dict[str, Any], job_id: str) -> Tuple[float, float]:
        lvl = int(user.get("level") or 1)
        level_mult = 1.0 + max(0, lvl - 1) * 0.025
        pass_mult = 1.25 if user.get("has_pass") else 1.0

        upgrades = user.get("asset_upgrades") or {}
        asset_bonus_pct = 0.0
        for cid in (user.get("cars") or []):
            if cid in CARS:
                u_lvl = max(1, min(MAX_ASSET_UPGRADE_LEVEL, int(upgrades.get(cid, 1))))
                asset_bonus_pct += float(CARS[cid].get("work_bonus_pct", 0)) + (u_lvl - 1) * 3.0
        for hid, cnt in (user.get("houses") or {}).items():
            if hid in HOUSES and int(cnt) > 0:
                u_lvl = max(1, min(MAX_ASSET_UPGRADE_LEVEL, int(upgrades.get(hid, 1))))
                asset_bonus_pct += (float(HOUSES[hid].get("work_bonus_pct", 0)) + (u_lvl - 1) * 3.0) * int(cnt)
        for bid, cnt in (user.get("businesses") or {}).items():
            if bid in BUSINESSES and int(cnt) > 0 and not BUSINESSES[bid].get("limited"):
                lvl_b = max(1, min(MAX_BIZ_UPGRADE_LEVEL, int((user.get("biz_levels") or {}).get(bid, 1))))
                base_b = float(BUSINESSES[bid].get("work_bonus_pct", 0))
                asset_bonus_pct += base_b * (1.0 + (lvl_b - 1) * 0.15) * int(cnt)

        asset_mult = 1.0 + asset_bonus_pct / 100.0

        best_pay_mult = 1.0
        best_cd_mult = 1.0
        inv = user.get("inventory") or {}
        for rarity in RARITIES_ORDER:
            craft_id = make_job_craft_id(job_id, rarity)
            if int(inv.get(craft_id, 0)) > 0:
                eff = RARITY_EFFECTS[rarity]
                if float(eff["work_mult"]) > best_pay_mult:
                    best_pay_mult = float(eff["work_mult"])
                if float(eff["cd_mult"]) < best_cd_mult:
                    best_cd_mult = float(eff["cd_mult"])

        return level_mult * pass_mult * asset_mult * best_pay_mult, best_cd_mult

    def get_work_bonuses_breakdown(self, user: Dict[str, Any], job_id: str) -> Dict[str, Any]:
        pay_mult, craft_cd_mult = self._calc_work_bonus_multiplier(user, job_id)
        cd_charges = int(user.get("cd_boost_charges") or 0)
        boost_cd_mult = float(user.get("cd_boost_mult") or 1.0) if cd_charges > 0 else 1.0
        effective_cd_mult = min(craft_cd_mult, boost_cd_mult)
        return {
            "pay_mult": round(pay_mult, 3),
            "pay_bonus_pct": round((pay_mult - 1.0) * 100.0, 1),
            "craft_cd_mult": round(craft_cd_mult, 3),
            "boost_cd_mult": round(boost_cd_mult, 3),
            "cd_charges": cd_charges,
            "effective_cd_mult": round(effective_cd_mult, 3),
            "cd_reduction_pct": round((1.0 - effective_cd_mult) * 100.0, 1),
        }

    async def start_job_process(self, user_id: int, job_id: str) -> Tuple[bool, str, float, Optional[str]]:
        job = JOBS.get(job_id)
        if not job:
            return False, "❌ Работа не найдена.", 0.0, None

        user = await self.get_user(user_id)
        if not user:
            return False, "❌ Профиль не найден.", 0.0, None

        now = time.time()
        if user.get("active_job_id") and float(user.get("active_job_ends_at") or 0.0) > now:
            rem = int(float(user["active_job_ends_at"]) - now)
            return False, f"⏳ У вас уже идёт смена! Осталось ~{rem} сек.", 0.0, None

        lvl = int(user["level"])
        req_lvl = int(job["req_level"])
        if lvl < req_lvl:
            return False, f"❌ Нужен {req_lvl} уровень (у вас {lvl}).", 0.0, None

        if int(user.get("hp") or 0) <= 0:
            return False, "❌ У вас закончилось HP! Купите аптечку в магазине.", 0.0, None

        is_basic = job.get("tier") == "basic"
        cost = int(job["energy"])
        if is_basic and int(user["energy"]) < cost:
            return False, f"❌ Недостаточно энергии (нужно {cost}).", 0.0, None
        if not is_basic and int(user["stamina"]) < cost:
            return False, f"❌ Недостаточно выносливости (нужно {cost}).", 0.0, None

        _, cd_mult = self._calc_work_bonus_multiplier(user, job_id)
        cd_charges = int(user.get("cd_boost_charges") or 0)
        if cd_charges > 0:
            cd_mult = min(cd_mult, float(user.get("cd_boost_mult") or 1.0))
            cd_charges -= 1

        actual_duration = max(0.0, round(float(job["duration_sec"]) * cd_mult, 2))

        updates: Dict[str, Any] = {
            "hp": max(0, int(user["hp"]) - int(job.get("hp_loss", 1))),
            "cd_boost_charges": cd_charges,
            "cd_boost_mult": 1.0 if cd_charges <= 0 else float(user.get("cd_boost_mult") or 1.0),
        }
        if is_basic:
            updates["energy"] = max(0, int(user["energy"]) - cost)
        else:
            updates["stamina"] = max(0, int(user["stamina"]) - cost)

        if actual_duration <= 0.0:
            await self.save_user_fields(user_id, updates)
            _, result_text = await self.complete_job_process(user_id, job_id)
            return True, result_text, 0.0, result_text

        updates["active_job_id"] = job_id
        updates["active_job_ends_at"] = now + actual_duration
        await self.save_user_fields(user_id, updates)
        return True, "STARTED", actual_duration, None

    async def complete_job_process(self, user_id: int, job_id: str) -> Tuple[bool, str]:
        job = JOBS.get(job_id)
        if not job:
            return False, "❌ Работа не найдена."
        user = await self.get_user(user_id)
        if not user:
            return False, "❌ Профиль не найден."

        pay_mult, _ = self._calc_work_bonus_multiplier(user, job_id)
        success_chance = float(job.get("success_chance", 100.0))
        rolled_success = random.uniform(0.0, 100.0) <= success_chance

        inv = dict(user.get("inventory") or {})
        dropped_text = ""
        drop_res = job.get("drop_res")
        drop_chance = float(job.get("drop_chance", 0.0))
        if rolled_success and drop_res and drop_res in RESOURCES and drop_chance > 0:
            if random.uniform(0.0, 100.0) <= drop_chance:
                inv = _adjust_count_map(inv, str(drop_res), 1)
                dropped_text = f"\n🎁 Выпало: <b>{RESOURCES[drop_res]['name']}</b> (+1)"

        xp_gain = int(job.get("xp_gain", 20))
        if user.get("has_pass"):
            xp_gain = int(round(xp_gain * 1.25))

        new_xp = int(user["xp"]) + xp_gain
        old_lvl = int(user["level"])
        new_lvl = compute_level_from_xp(new_xp)
        lvl_line = f"\n🎉 Повышение уровня: <b>{old_lvl} → {new_lvl}</b>!" if new_lvl > old_lvl else ""

        if not rolled_success:
            fail_pay = round(random.uniform(float(job["pay_min"]) * 0.2, float(job["pay_max"]) * 0.35) * pay_mult, 2)
            await self.save_user_fields(
                user_id,
                {
                    "rub": round(float(user["rub"]) + fail_pay, 2),
                    "earned_rub": round(float(user["earned_rub"]) + fail_pay, 2),
                    "xp": new_xp,
                    "level": new_lvl,
                    "active_job_id": "",
                    "active_job_ends_at": 0.0,
                    "inventory": inv,
                },
            )
            return False, (
                f"⚠️ <b>Смена на работе «{job['name']}» прошла со сбоем</b>\n"
                f"💵 Выплачено: <b>+{fail_pay:,.2f} ₽</b> · ✨ Опыт: <b>+{xp_gain} XP</b>{dropped_text}{lvl_line}"
            )

        base_pay = random.uniform(float(job["pay_min"]), float(job["pay_max"]))
        final_pay = round(base_pay * pay_mult, 2)

        lim_biz_id = JOB_TO_LIMITED_BIZ.get(job_id)
        if lim_biz_id:
            await self.add_biz_treasury(lim_biz_id, round(final_pay * 0.08, 2))

        await self.save_user_fields(
            user_id,
            {
                "rub": round(float(user["rub"]) + final_pay, 2),
                "earned_rub": round(float(user["earned_rub"]) + final_pay, 2),
                "xp": new_xp,
                "level": new_lvl,
                "active_job_id": "",
                "active_job_ends_at": 0.0,
                "inventory": inv,
            },
        )
        return True, (
            f"✅ <b>Смена завершена — {job['emoji']} {job['name']}</b>\n"
            f"💵 Заработано: <b>+{final_pay:,.2f} ₽</b>\n"
            f"✨ Получено опыта: <b>+{xp_gain} XP</b>{dropped_text}{lvl_line}"
        )

    # ==================== КЛАССИЧЕСКИЙ БЛЭКДЖЕК ====================

    def _bj_card_value(self, card: str) -> int:
        rank = card.split("_", 1)[0]
        if rank in ("J", "Q", "K"):
            return 10
        if rank == "A":
            return 11
        return int(rank)

    def _bj_hand_score(self, cards: List[str]) -> int:
        total = sum(self._bj_card_value(c) for c in cards)
        aces = sum(1 for c in cards if c.startswith("A_"))
        while total > 21 and aces > 0:
            total -= 10
            aces -= 1
        return total

    def _bj_draw_card(self) -> str:
        ranks = ["2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K", "A"]
        suits = ["♠️", "♥️", "♦️", "♣️"]
        return f"{random.choice(ranks)}_{random.choice(suits)}"

    def _bj_format_cards(self, cards: List[str]) -> str:
        return " ".join(c.replace("_", "") for c in cards)

    async def get_blackjack_game(self, user_id: int) -> Optional[Dict[str, Any]]:
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            row = await conn.fetchrow("SELECT * FROM blackjack_games WHERE user_id = $1", user_id)
            if not row:
                return None
            return {
                "user_id": int(row["user_id"]),
                "bet_rub": float(row["bet_rub"]),
                "player_cards": [str(x) for x in _decode_json_list(row["player_cards_json"])],
                "dealer_cards": [str(x) for x in _decode_json_list(row["dealer_cards_json"])],
                "status": str(row["status"]),
                "created_at": float(row["created_at"]),
            }

    async def start_blackjack_game(self, user_id: int, bet_rub: float) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
        bet = round(float(bet_rub), 2)
        if bet <= 0:
            return False, "❌ Ставка должна быть больше 0.", None

        pool = await self.get_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                existing = await conn.fetchrow("SELECT * FROM blackjack_games WHERE user_id = $1 FOR UPDATE", user_id)
                if existing and existing["status"] == "playing":
                    return False, "❌ У вас уже идёт активная раздача в Блэкджеке.", None

                u_row = await conn.fetchrow("SELECT * FROM users WHERE user_id = $1 FOR UPDATE", user_id)
                if not u_row:
                    return False, "❌ Профиль не найден.", None
                user = self._row_to_user(u_row)
                if float(user["rub"]) < bet:
                    return False, f"❌ Недостаточно рублей для ставки (нужно <b>{bet:,.2f} ₽</b>).", None

                await conn.execute(
                    "UPDATE users SET rub = ROUND((rub - $1)::numeric, 2) WHERE user_id = $2",
                    bet,
                    user_id,
                )
                p_cards = [self._bj_draw_card(), self._bj_draw_card()]
                d_cards = [self._bj_draw_card(), self._bj_draw_card()]
                now = time.time()

                await conn.execute(
                    """
                    INSERT INTO blackjack_games (user_id, bet_rub, player_cards_json, dealer_cards_json, status, created_at)
                    VALUES ($1, $2, $3, $4, 'playing', $5)
                    ON CONFLICT (user_id) DO UPDATE
                    SET bet_rub = $2, player_cards_json = $3, dealer_cards_json = $4, status = 'playing', created_at = $5
                    """,
                    user_id,
                    bet,
                    json.dumps(p_cards),
                    json.dumps(d_cards),
                    now,
                )

                p_score = self._bj_hand_score(p_cards)
                if p_score == 21:
                    return await self._settle_blackjack_tx(conn, user_id, bet, p_cards, d_cards, is_blackjack=True)

        state_data = {
            "bet_rub": bet,
            "player_cards": p_cards,
            "dealer_cards": d_cards,
            "player_score": p_score,
            "dealer_open_card": d_cards[0].replace("_", ""),
            "can_double": True,
            "finished": False,
        }
        msg = (
            f"🃏 <b>Блэкджек</b> · Ставка: <b>{bet:,.2f} ₽</b>\n"
            f"Дилер: <b>{d_cards[0].replace('_', '')}</b> [🂠]\n"
            f"Ваши карты: <b>{self._bj_format_cards(p_cards)}</b> (<b>{p_score}</b>)"
        )
        return True, msg, state_data

    async def hit_blackjack_game(self, user_id: int) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                game = await conn.fetchrow("SELECT * FROM blackjack_games WHERE user_id = $1 FOR UPDATE", user_id)
                if not game or game["status"] != "playing":
                    return False, "❌ Активная раздача не найдена.", None

                bet = float(game["bet_rub"])
                p_cards = [str(x) for x in _decode_json_list(game["player_cards_json"])]
                d_cards = [str(x) for x in _decode_json_list(game["dealer_cards_json"])]
                p_cards.append(self._bj_draw_card())
                p_score = self._bj_hand_score(p_cards)

                if p_score > 21:
                    return await self._settle_blackjack_tx(conn, user_id, bet, p_cards, d_cards)
                if p_score == 21:
                    return await self._settle_blackjack_tx(conn, user_id, bet, p_cards, d_cards)

                await conn.execute(
                    "UPDATE blackjack_games SET player_cards_json = $1 WHERE user_id = $2",
                    json.dumps(p_cards),
                    user_id,
                )

        state_data = {
            "bet_rub": bet,
            "player_cards": p_cards,
            "dealer_cards": d_cards,
            "player_score": p_score,
            "dealer_open_card": d_cards[0].replace("_", ""),
            "can_double": False,
            "finished": False,
        }
        msg = (
            f"🃏 <b>Блэкджек</b> · Ставка: <b>{bet:,.2f} ₽</b>\n"
            f"Дилер: <b>{d_cards[0].replace('_', '')}</b> [🂠]\n"
            f"Ваши карты: <b>{self._bj_format_cards(p_cards)}</b> (<b>{p_score}</b>)"
        )
        return True, msg, state_data

    async def stand_blackjack_game(self, user_id: int) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                game = await conn.fetchrow("SELECT * FROM blackjack_games WHERE user_id = $1 FOR UPDATE", user_id)
                if not game or game["status"] != "playing":
                    return False, "❌ Активная раздача не найдена.", None
                bet = float(game["bet_rub"])
                p_cards = [str(x) for x in _decode_json_list(game["player_cards_json"])]
                d_cards = [str(x) for x in _decode_json_list(game["dealer_cards_json"])]
                return await self._settle_blackjack_tx(conn, user_id, bet, p_cards, d_cards)

    async def double_blackjack_game(self, user_id: int) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                game = await conn.fetchrow("SELECT * FROM blackjack_games WHERE user_id = $1 FOR UPDATE", user_id)
                if not game or game["status"] != "playing":
                    return False, "❌ Активная раздача не найдена.", None
                p_cards = [str(x) for x in _decode_json_list(game["player_cards_json"])]
                if len(p_cards) != 2:
                    return False, "❌ Удвоить можно только на первых двух картах.", None

                extra_bet = round(float(game["bet_rub"]), 2)
                u_row = await conn.fetchrow("SELECT * FROM users WHERE user_id = $1 FOR UPDATE", user_id)
                if not u_row:
                    return False, "❌ Профиль не найден.", None
                user = self._row_to_user(u_row)
                if float(user["rub"]) < extra_bet:
                    return False, f"❌ Недостаточно рублей для удвоения (нужно <b>{extra_bet:,.2f} ₽</b>).", None

                await conn.execute(
                    "UPDATE users SET rub = ROUND((rub - $1)::numeric, 2) WHERE user_id = $2",
                    extra_bet,
                    user_id,
                )
                new_bet = round(extra_bet * 2.0, 2)
                d_cards = [str(x) for x in _decode_json_list(game["dealer_cards_json"])]
                p_cards.append(self._bj_draw_card())
                return await self._settle_blackjack_tx(conn, user_id, new_bet, p_cards, d_cards)

    async def _settle_blackjack_tx(
        self,
        conn: asyncpg.Connection,
        user_id: int,
        bet: float,
        p_cards: List[str],
        d_cards: List[str],
        is_blackjack: bool = False,
    ) -> Tuple[bool, str, Dict[str, Any]]:
        await conn.execute("UPDATE blackjack_games SET status = 'finished' WHERE user_id = $1", user_id)

        p_score = self._bj_hand_score(p_cards)
        if p_score <= 21:
            while self._bj_hand_score(d_cards) < 17:
                d_cards.append(self._bj_draw_card())
        d_score = self._bj_hand_score(d_cards)

        if p_score > 21:
            treasury_cut = round(bet * BJ_LOSS_TREASURY_RATE, 2)
            await conn.execute(
                "UPDATE biz_treasury SET balance_rub = ROUND((balance_rub + $1)::numeric, 2) WHERE biz_id = 'biz_casino'",
                treasury_cut,
            )
            outcome = "loss"
            summary = f"💥 Перебор (<b>{p_score}</b>). Проигрыш <b>{bet:,.2f} ₽</b> (в казну казино: {treasury_cut:,.2f} ₽)."
        elif d_score > 21 or p_score > d_score:
            gross_win = round(bet * (1.5 if is_blackjack and len(p_cards) == 2 else 1.0), 2)
            treasury_cut = round(gross_win * BJ_WIN_TREASURY_RATE, 2)
            net_win = round(gross_win - treasury_cut, 2)
            payout_total = round(bet + net_win, 2)
            await conn.execute(
                "UPDATE biz_treasury SET balance_rub = ROUND((balance_rub + $1)::numeric, 2) WHERE biz_id = 'biz_casino'",
                treasury_cut,
            )
            await conn.execute(
                """
                UPDATE users
                SET rub = ROUND((rub + $1)::numeric, 2),
                    earned_rub = ROUND((earned_rub + $2)::numeric, 2)
                WHERE user_id = $3
                """,
                payout_total,
                net_win,
                user_id,
            )
            outcome = "win"
            bj_tag = " (БЛЭКДЖЕК!)" if is_blackjack and len(p_cards) == 2 else ""
            summary = f"🏆 Победа{bj_tag}! (<b>{p_score}</b> против <b>{d_score}</b>). Выигрыш: <b>+{net_win:,.2f} ₽</b>."
        elif p_score == d_score:
            await conn.execute(
                "UPDATE users SET rub = ROUND((rub + $1)::numeric, 2) WHERE user_id = $2",
                bet,
                user_id,
            )
            outcome = "push"
            summary = f"🤝 Ничья (<b>{p_score} : {d_score}</b>). Ставка <b>{bet:,.2f} ₽</b> возвращена."
        else:
            treasury_cut = round(bet * BJ_LOSS_TREASURY_RATE, 2)
            await conn.execute(
                "UPDATE biz_treasury SET balance_rub = ROUND((balance_rub + $1)::numeric, 2) WHERE biz_id = 'biz_casino'",
                treasury_cut,
            )
            outcome = "loss"
            summary = f"😔 Дилер сильнее (<b>{d_score}</b> против <b>{p_score}</b>). Проигрыш <b>{bet:,.2f} ₽</b>."

        msg = (
            f"🃏 <b>Итог раздачи</b> · Ставка: <b>{bet:,.2f} ₽</b>\n"
            f"Ваши карты: <b>{self._bj_format_cards(p_cards)}</b> (<b>{p_score}</b>)\n"
            f"Дилер: <b>{self._bj_format_cards(d_cards)}</b> (<b>{d_score}</b>)\n\n"
            f"{summary}"
        )
        return True, msg, {
            "finished": True,
            "outcome": outcome,
            "bet_rub": bet,
            "player_score": p_score,
            "dealer_score": d_score,
        }

    # ==================== МАРКЕТ, АРЕНДА И АУКЦИОН ====================

    async def count_user_market_lots(self, user_id: int) -> int:
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            row = await conn.fetchrow("SELECT COUNT(*) AS cnt FROM market_listings WHERE seller_id = $1", user_id)
            return int(row["cnt"] or 0) if row else 0

    async def add_market_listing(
        self,
        seller_id: int,
        category: str,
        item_id: str,
        qty: int,
        price_rub: float,
    ) -> Tuple[bool, str]:
        if qty <= 0 or price_rub <= 0:
            return False, "❌ Количество и цена должны быть больше нуля."

        cur_lots = await self.count_user_market_lots(seller_id)
        if cur_lots >= MARKET_MAX_LOTS:
            return False, f"❌ Достигнут лимит активных лотов на рынке ({MARKET_MAX_LOTS}/{MARKET_MAX_LOTS})."

        user = await self.get_user(seller_id)
        if not user:
            return False, "❌ Профиль не найден."

        item_name = item_id
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                if category == "car":
                    cars = list(user.get("cars") or [])
                    if item_id not in cars or item_id not in CARS:
                        return False, "❌ Машина не найдена в гараже."
                    cars.remove(item_id)
                    item_name = f"🚗 {CARS[item_id]['name']}"
                    qty = 1
                    await conn.execute(
                        "UPDATE users SET cars_json = $1 WHERE user_id = $2",
                        json.dumps(cars, ensure_ascii=False),
                        seller_id,
                    )
                elif category == "house":
                    houses = dict(user.get("houses") or {})
                    if int(houses.get(item_id, 0)) < qty or item_id not in HOUSES:
                        return False, "❌ Недостаточно домов."
                    houses = _adjust_count_map(houses, item_id, -qty)
                    item_name = f"🏠 {HOUSES[item_id]['class_name']}"
                    await conn.execute(
                        "UPDATE users SET houses_json = $1 WHERE user_id = $2",
                        json.dumps(houses, ensure_ascii=False),
                        seller_id,
                    )
                else:
                    inv = dict(user.get("inventory") or {})
                    if int(inv.get(item_id, 0)) < qty:
                        return False, "❌ Недостаточно предметов в инвентаре."
                    cat = get_all_items_catalog()
                    item_name = cat.get(item_id, {}).get("name", item_id)
                    inv = _adjust_count_map(inv, item_id, -qty)
                    await conn.execute(
                        "UPDATE users SET inventory_json = $1 WHERE user_id = $2",
                        json.dumps(inv, ensure_ascii=False),
                        seller_id,
                    )

                row = await conn.fetchrow(
                    """
                    INSERT INTO market_listings (seller_id, item_id, item_name, category, qty, price_rub, created_at)
                    VALUES ($1, $2, $3, $4, $5, $6, $7)
                    RETURNING listing_id
                    """,
                    seller_id,
                    item_id,
                    item_name,
                    category,
                    qty,
                    round(float(price_rub), 2),
                    time.time(),
                )

        return True, f"✅ Лот <b>#{row['listing_id']}</b> выставлен на рынок: <b>{item_name}</b> (x{qty}) за <b>{price_rub:,.2f} ₽</b>."

    async def cancel_market_listing(self, user_id: int, listing_id: int) -> Tuple[bool, str]:
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                lot = await conn.fetchrow("SELECT * FROM market_listings WHERE listing_id = $1 FOR UPDATE", listing_id)
                if not lot:
                    return False, "❌ Лот не найден."
                if int(lot["seller_id"]) != user_id:
                    return False, "❌ Это не ваш лот."

                seller_row = await conn.fetchrow("SELECT * FROM users WHERE user_id = $1 FOR UPDATE", user_id)
                if not seller_row:
                    return False, "❌ Профиль продавца не найден."

                await conn.execute("DELETE FROM market_listings WHERE listing_id = $1", listing_id)
                seller = self._row_to_user(seller_row)
                cat_kind = str(lot["category"])
                item_id = str(lot["item_id"])
                qty = int(lot["qty"])

                if cat_kind == "car":
                    cars = list(seller.get("cars") or [])
                    cars.append(item_id)
                    await conn.execute("UPDATE users SET cars_json = $1 WHERE user_id = $2", json.dumps(cars, ensure_ascii=False), user_id)
                elif cat_kind == "house":
                    houses = _adjust_count_map(seller.get("houses") or {}, item_id, qty)
                    await conn.execute("UPDATE users SET houses_json = $1 WHERE user_id = $2", json.dumps(houses, ensure_ascii=False), user_id)
                else:
                    inv = _adjust_count_map(seller.get("inventory") or {}, item_id, qty)
                    await conn.execute("UPDATE users SET inventory_json = $1 WHERE user_id = $2", json.dumps(inv, ensure_ascii=False), user_id)

        return True, f"↩️ Лот <b>#{listing_id}</b> снят с продажи и возвращён вам."

    async def buy_market_listing(self, buyer_id: int, listing_id: int) -> Tuple[bool, str]:
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                lot = await conn.fetchrow("SELECT * FROM market_listings WHERE listing_id = $1 FOR UPDATE", listing_id)
                if not lot:
                    return False, "❌ Лот уже продан или снят."
                seller_id = int(lot["seller_id"])
                if seller_id == buyer_id:
                    return False, "❌ Нельзя купить собственный лот."

                price = round(float(lot["price_rub"]), 2)
                buyer_row = await conn.fetchrow("SELECT * FROM users WHERE user_id = $1 FOR UPDATE", buyer_id)
                if not buyer_row:
                    return False, "❌ Профиль покупателя не найден."
                buyer = self._row_to_user(buyer_row)
                if float(buyer["rub"]) < price:
                    return False, f"❌ Недостаточно рублей (нужно <b>{price:,.2f} ₽</b>)."

                fee = round(price * MARKET_FEE_RATE, 2)
                payout = round(price - fee, 2)
                cat_kind = str(lot["category"])
                item_id = str(lot["item_id"])
                qty = int(lot["qty"])

                if cat_kind == "car":
                    cars = list(buyer.get("cars") or [])
                    cars.append(item_id)
                    await conn.execute(
                        "UPDATE users SET rub = ROUND((rub - $1)::numeric, 2), cars_json = $2 WHERE user_id = $3",
                        price,
                        json.dumps(cars, ensure_ascii=False),
                        buyer_id,
                    )
                elif cat_kind == "house":
                    houses = _adjust_count_map(buyer.get("houses") or {}, item_id, qty)
                    await conn.execute(
                        "UPDATE users SET rub = ROUND((rub - $1)::numeric, 2), houses_json = $2 WHERE user_id = $3",
                        price,
                        json.dumps(houses, ensure_ascii=False),
                        buyer_id,
                    )
                else:
                    inv = _adjust_count_map(buyer.get("inventory") or {}, item_id, qty)
                    await conn.execute(
                        "UPDATE users SET rub = ROUND((rub - $1)::numeric, 2), inventory_json = $2 WHERE user_id = $3",
                        price,
                        json.dumps(inv, ensure_ascii=False),
                        buyer_id,
                    )

                await conn.execute(
                    """
                    UPDATE users
                    SET rub = ROUND((rub + $1)::numeric, 2),
                        earned_rub = ROUND((earned_rub + $1)::numeric, 2)
                    WHERE user_id = $2
                    """,
                    payout,
                    seller_id,
                )
                await conn.execute(
                    """
                    UPDATE biz_treasury
                    SET balance_rub = ROUND((balance_rub + $1)::numeric, 2)
                    WHERE biz_id = 'biz_market'
                    """,
                    fee,
                )
                await conn.execute("DELETE FROM market_listings WHERE listing_id = $1", listing_id)

        return True, (
            f"✅ Покупка завершена! Вы приобрели <b>{lot['item_name']}</b> (x{qty}) за <b>{price:,.2f} ₽</b>.\n"
            f"🏛 Комиссия маркета (5%): <b>{fee:,.2f} ₽</b>."
        )

    async def create_rental(self, owner_id: int, item_id: str, price_per_hour_rub: float, duration_hours: int) -> Tuple[bool, str]:
        if price_per_hour_rub <= 0:
            return False, "❌ Цена за час должна быть больше 0."
        if not (RENTAL_MIN_HOURS <= duration_hours <= RENTAL_MAX_HOURS):
            return False, f"❌ Срок аренды должен быть от <b>{RENTAL_MIN_HOURS}</b> до <b>{RENTAL_MAX_HOURS}</b> часов."

        meta = get_all_items_catalog().get(item_id)
        if not meta or meta.get("kind") != "craft":
            return False, "❌ В аренду можно сдавать только крафт-предметы."

        pool = await self.get_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                row = await conn.fetchrow("SELECT * FROM users WHERE user_id = $1 FOR UPDATE", owner_id)
                if not row:
                    return False, "❌ Профиль не найден."
                user = self._row_to_user(row)
                inv = dict(user.get("inventory") or {})
                if int(inv.get(item_id, 0)) <= 0:
                    return False, "❌ У вас нет этого крафт-предмета."

                inv = _adjust_count_map(inv, item_id, -1)
                await conn.execute(
                    "UPDATE users SET inventory_json = $1 WHERE user_id = $2",
                    json.dumps(inv, ensure_ascii=False),
                    owner_id,
                )
                created = await conn.fetchrow(
                    """
                    INSERT INTO rentals (owner_id, item_id, item_name, price_per_hour_rub, duration_hours, status)
                    VALUES ($1, $2, $3, $4, $5, 'open')
                    RETURNING rental_id
                    """,
                    owner_id,
                    item_id,
                    meta["name"],
                    round(float(price_per_hour_rub), 2),
                    int(duration_hours),
                )

        total_cost = round(float(price_per_hour_rub) * int(duration_hours), 2)
        return True, (
            f"✅ Предложение аренды <b>#{created['rental_id']}</b> создано!\n"
            f"🔨 Предмет: <b>{meta['name']}</b>\n"
            f"💵 Ставка: <b>{price_per_hour_rub:,.2f} ₽/ч</b> · Срок: <b>{duration_hours} ч.</b> (итого <b>{total_cost:,.2f} ₽</b>)."
        )

    async def take_rental(self, renter_id: int, rental_id: int) -> Tuple[bool, str]:
        now = time.time()
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                rent = await conn.fetchrow("SELECT * FROM rentals WHERE rental_id = $1 FOR UPDATE", rental_id)
                if not rent or rent["status"] != "open":
                    return False, "❌ Предложение аренды уже недоступно."
                owner_id = int(rent["owner_id"])
                if owner_id == renter_id:
                    return False, "❌ Нельзя взять в аренду собственный предмет."

                total_cost = round(float(rent["price_per_hour_rub"]) * int(rent["duration_hours"]), 2)
                renter_row = await conn.fetchrow("SELECT * FROM users WHERE user_id = $1 FOR UPDATE", renter_id)
                if not renter_row:
                    return False, "❌ Профиль не найден."
                renter = self._row_to_user(renter_row)
                if float(renter["rub"]) < total_cost:
                    return False, f"❌ Недостаточно рублей (нужно <b>{total_cost:,.2f} ₽</b>)."

                inv = _adjust_count_map(renter.get("inventory") or {}, str(rent["item_id"]), 1)
                ends_at = now + int(rent["duration_hours"]) * 3600
                await conn.execute(
                    "UPDATE users SET rub = ROUND((rub - $1)::numeric, 2), inventory_json = $2 WHERE user_id = $3",
                    total_cost,
                    json.dumps(inv, ensure_ascii=False),
                    renter_id,
                )
                await conn.execute(
                    """
                    UPDATE users
                    SET rub = ROUND((rub + $1)::numeric, 2),
                        earned_rub = ROUND((earned_rub + $1)::numeric, 2)
                    WHERE user_id = $2
                    """,
                    total_cost,
                    owner_id,
                )
                await conn.execute(
                    """
                    UPDATE rentals
                    SET renter_id = $1, status = 'active', starts_at = $2, ends_at = $3
                    WHERE rental_id = $4
                    """,
                    renter_id,
                    now,
                    ends_at,
                    rental_id,
                )

        return True, (
            f"✅ Вы взяли в аренду <b>{rent['item_name']}</b> на <b>{rent['duration_hours']} ч.</b> за <b>{total_cost:,.2f} ₽</b>!\n"
            f"Предмет добавлен в инвентарь на время аренды."
        )

    async def process_expired_rentals(self) -> None:
        now = time.time()
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            expired = await conn.fetch("SELECT * FROM rentals WHERE status = 'active' AND ends_at <= $1", now)
            for r in expired:
                async with conn.transaction():
                    fresh = await conn.fetchrow("SELECT * FROM rentals WHERE rental_id = $1 FOR UPDATE", r["rental_id"])
                    if not fresh or fresh["status"] != "active":
                        continue
                    item_id = str(fresh["item_id"])
                    owner_id = int(fresh["owner_id"])
                    renter_id = int(fresh["renter_id"])

                    renter_row = await conn.fetchrow("SELECT * FROM users WHERE user_id = $1 FOR UPDATE", renter_id)
                    if renter_row:
                        r_inv = _adjust_count_map(self._row_to_user(renter_row).get("inventory") or {}, item_id, -1)
                        await conn.execute(
                            "UPDATE users SET inventory_json = $1 WHERE user_id = $2",
                            json.dumps(r_inv, ensure_ascii=False),
                            renter_id,
                        )

                    owner_row = await conn.fetchrow("SELECT * FROM users WHERE user_id = $1 FOR UPDATE", owner_id)
                    if owner_row:
                        o_inv = _adjust_count_map(self._row_to_user(owner_row).get("inventory") or {}, item_id, 1)
                        await conn.execute(
                            "UPDATE users SET inventory_json = $1 WHERE user_id = $2",
                            json.dumps(o_inv, ensure_ascii=False),
                            owner_id,
                        )

                    await conn.execute("UPDATE rentals SET status = 'finished' WHERE rental_id = $1", r["rental_id"])

    async def create_auction_lot(
        self,
        seller_id: int,
        item_type: str,
        item_id: str,
        currency: str,
        min_price: float,
    ) -> Tuple[bool, str]:
        if min_price <= 0:
            return False, "❌ Минимальная цена должна быть больше 0."
        if currency not in ("RUB", "USD"):
            return False, "❌ Валюта должна быть RUB или USD."

        pool = await self.get_pool()
        now = time.time()
        ends_at = now + AUCTION_DURATION_SEC
        item_name = item_id

        async with pool.acquire() as conn:
            async with conn.transaction():
                row = await conn.fetchrow("SELECT * FROM users WHERE user_id = $1 FOR UPDATE", seller_id)
                if not row:
                    return False, "❌ Профиль не найден."
                user = self._row_to_user(row)

                if item_type == "biz":
                    b_cfg = BUSINESSES.get(item_id)
                    if not b_cfg or not b_cfg.get("limited"):
                        return False, "❌ На аукцион можно выставлять только лимитированные бизнесы."
                    biz_map = dict(user.get("businesses") or {})
                    if int(biz_map.get(item_id, 0)) <= 0:
                        return False, "❌ У вас нет этого лимитированного бизнеса."
                    biz_map = _adjust_count_map(biz_map, item_id, -1)
                    item_name = f"{b_cfg['emoji']} {b_cfg['name']}"
                    await conn.execute(
                        "UPDATE users SET businesses_json = $1 WHERE user_id = $2",
                        json.dumps(biz_map, ensure_ascii=False),
                        seller_id,
                    )
                else:
                    meta = get_all_items_catalog().get(item_id)
                    if not meta or meta.get("kind") != "craft":
                        return False, "❌ На аукцион можно выставлять только крафт-предметы."
                    inv = dict(user.get("inventory") or {})
                    if int(inv.get(item_id, 0)) <= 0:
                        return False, "❌ У вас нет этого крафт-предмета."
                    inv = _adjust_count_map(inv, item_id, -1)
                    item_name = f"🔨 {meta['name']}"
                    await conn.execute(
                        "UPDATE users SET inventory_json = $1 WHERE user_id = $2",
                        json.dumps(inv, ensure_ascii=False),
                        seller_id,
                    )

                created = await conn.fetchrow(
                    """
                    INSERT INTO auctions (
                        seller_id, item_type, item_id, item_name, currency,
                        min_price, current_bid, created_at, ends_at, status
                    )
                    VALUES ($1, $2, $3, $4, $5, $6, 0.0, $7, $8, 'active')
                    RETURNING auction_id
                    """,
                    seller_id,
                    item_type,
                    item_id,
                    item_name,
                    currency,
                    round(float(min_price), 2),
                    now,
                    ends_at,
                )

        sym = "₽" if currency == "RUB" else "$"
        return True, (
            f"🏛 Лот <b>#{created['auction_id']}</b> выставлен на аукцион!\n"
            f"📦 Лот: <b>{item_name}</b>\n"
            f"💰 Мин. ставка: <b>{min_price:,.2f} {sym}</b> · Длительность: <b>48 ч.</b> (минимальный перебив <b>+10%</b>)."
        )

    async def place_auction_bid(self, bidder_id: int, auction_id: int, amount: float) -> Tuple[bool, str, Optional[int], Optional[int]]:
        bid_ts_ms = time.time_ns() // 1_000_000
        now_sec = bid_ts_ms / 1000.0

        pool = await self.get_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                auc = await conn.fetchrow("SELECT * FROM auctions WHERE auction_id = $1 FOR UPDATE", auction_id)
                if not auc or auc["status"] != "active":
                    return False, "❌ Торги по этому лоту уже завершены.", None, None
                if now_sec >= float(auc["ends_at"]):
                    return False, "❌ Время аукциона уже вышло!", None, None

                seller_id = int(auc["seller_id"])
                if seller_id == bidder_id:
                    return False, "❌ Нельзя ставить на свой же лот.", None, None

                curr = str(auc["currency"])
                sym = "₽" if curr == "RUB" else "$"
                min_price = float(auc["min_price"])
                cur_bid = float(auc["current_bid"] or 0.0)
                prev_bidder_id = int(auc["highest_bidder_id"]) if auc["highest_bidder_id"] is not None else None

                required_bid = min_price if cur_bid <= 0 else round(cur_bid * AUCTION_MIN_OUTBID_MULT, 2)
                amount = round(float(amount), 2)
                if amount < required_bid:
                    return False, f"❌ Минимально допустимая ставка сейчас: <b>{required_bid:,.2f} {sym}</b> (шаг перебива +10%).", None, None

                bidder_row = await conn.fetchrow("SELECT * FROM users WHERE user_id = $1 FOR UPDATE", bidder_id)
                if not bidder_row:
                    return False, "❌ Профиль не найден.", None, None
                bidder = self._row_to_user(bidder_row)
                bal_field = "rub" if curr == "RUB" else "usd"
                if float(bidder[bal_field]) < amount:
                    return False, f"❌ Недостаточно средств на балансе (нужно <b>{amount:,.2f} {sym}</b>).", None, None

                if prev_bidder_id is not None and cur_bid > 0:
                    prev_row = await conn.fetchrow("SELECT * FROM users WHERE user_id = $1 FOR UPDATE", prev_bidder_id)
                    if prev_row:
                        await conn.execute(
                            f"UPDATE users SET {bal_field} = ROUND(({bal_field} + $1)::numeric, 2) WHERE user_id = $2",
                            cur_bid,
                            prev_bidder_id,
                        )

                await conn.execute(
                    f"UPDATE users SET {bal_field} = ROUND(({bal_field} - $1)::numeric, 2) WHERE user_id = $2",
                    amount,
                    bidder_id,
                )
                await conn.execute(
                    """
                    UPDATE auctions
                    SET current_bid = $1, highest_bidder_id = $2, highest_bid_ts_ms = $3
                    WHERE auction_id = $4
                    """,
                    amount,
                    bidder_id,
                    bid_ts_ms,
                    auction_id,
                )

        return True, f"✅ Ваша ставка <b>{amount:,.2f} {sym}</b> принята по лоту <b>#{auction_id}</b>!", seller_id, prev_bidder_id

    async def settle_expired_auctions(self) -> List[Dict[str, Any]]:
        now_sec = time.time()
        notifications: List[Dict[str, Any]] = []

        pool = await self.get_pool()
        async with pool.acquire() as conn:
            expired = await conn.fetch("SELECT * FROM auctions WHERE status = 'active' AND ends_at <= $1 ORDER BY auction_id ASC", now_sec)
            for auc in expired:
                async with conn.transaction():
                    fresh = await conn.fetchrow("SELECT * FROM auctions WHERE auction_id = $1 FOR UPDATE", auc["auction_id"])
                    if not fresh or fresh["status"] != "active":
                        continue

                    seller_id = int(fresh["seller_id"])
                    item_type = str(fresh["item_type"])
                    item_id = str(fresh["item_id"])
                    item_name = str(fresh["item_name"])
                    curr = str(fresh["currency"])
                    sym = "₽" if curr == "RUB" else "$"
                    bid = float(fresh["current_bid"] or 0.0)
                    winner_id = int(fresh["highest_bidder_id"]) if fresh["highest_bidder_id"] is not None else None

                    await conn.execute("UPDATE auctions SET status = 'finished' WHERE auction_id = $1", fresh["auction_id"])

                    if winner_id is None or bid <= 0:
                        seller_row = await conn.fetchrow("SELECT * FROM users WHERE user_id = $1 FOR UPDATE", seller_id)
                        if seller_row:
                            seller = self._row_to_user(seller_row)
                            if item_type == "biz":
                                biz_map = _adjust_count_map(seller.get("businesses") or {}, item_id, 1)
                                await conn.execute(
                                    "UPDATE users SET businesses_json = $1 WHERE user_id = $2",
                                    json.dumps(biz_map, ensure_ascii=False),
                                    seller_id,
                                )
                            else:
                                inv = _adjust_count_map(seller.get("inventory") or {}, item_id, 1)
                                await conn.execute(
                                    "UPDATE users SET inventory_json = $1 WHERE user_id = $2",
                                    json.dumps(inv, ensure_ascii=False),
                                    seller_id,
                                )
                        notifications.append(
                            {
                                "user_id": seller_id,
                                "text": f"🏛 Аукцион по лоту <b>#{fresh['auction_id']}</b> (<b>{item_name}</b>) завершён без ставок — лот возвращён вам.",
                            }
                        )
                    else:
                        winner_row = await conn.fetchrow("SELECT * FROM users WHERE user_id = $1 FOR UPDATE", winner_id)
                        if winner_row:
                            winner = self._row_to_user(winner_row)
                            if item_type == "biz":
                                biz_map = _adjust_count_map(winner.get("businesses") or {}, item_id, 1)
                                await conn.execute(
                                    "UPDATE users SET businesses_json = $1 WHERE user_id = $2",
                                    json.dumps(biz_map, ensure_ascii=False),
                                    winner_id,
                                )
                            else:
                                inv = _adjust_count_map(winner.get("inventory") or {}, item_id, 1)
                                await conn.execute(
                                    "UPDATE users SET inventory_json = $1 WHERE user_id = $2",
                                    json.dumps(inv, ensure_ascii=False),
                                    winner_id,
                                )

                        bal_field = "rub" if curr == "RUB" else "usd"
                        earned_add_rub = bid if curr == "RUB" else round(bid * RUB_PER_USD, 2)
                        await conn.execute(
                            f"""
                            UPDATE users
                            SET {bal_field} = ROUND(({bal_field} + $1)::numeric, 2),
                                earned_rub = ROUND((earned_rub + $2)::numeric, 2)
                            WHERE user_id = $3
                            """,
                            bid,
                            earned_add_rub,
                            seller_id,
                        )
                        notifications.append(
                            {
                                "user_id": winner_id,
                                "text": f"🏆 Вы выиграли лот <b>#{fresh['auction_id']}</b> (<b>{item_name}</b>) за <b>{bid:,.2f} {sym}</b>!",
                            }
                        )
                        notifications.append(
                            {
                                "user_id": seller_id,
                                "text": f"💰 Лот <b>#{fresh['auction_id']}</b> (<b>{item_name}</b>) продан за <b>{bid:,.2f} {sym}</b>! Средства начислены.",
                            }
                        )

        return notifications

    async def create_dice_room(self, creator_id: int, bet_rub: float, max_seats: int) -> Tuple[bool, str, Optional[int]]:
        if bet_rub <= 0:
            return False, "❌ Ставка должна быть больше 0.", None
        if not (2 <= max_seats <= 5):
            return False, "❌ Количество мест в комнате должно быть от 2 до 5.", None

        pool = await self.get_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                row = await conn.fetchrow("SELECT * FROM users WHERE user_id = $1 FOR UPDATE", creator_id)
                if not row:
                    return False, "❌ Профиль не найден.", None
                user = self._row_to_user(row)
                if float(user["rub"]) < bet_rub:
                    return False, "❌ Недостаточно рублей для ставки.", None

                await conn.execute(
                    "UPDATE users SET rub = ROUND((rub - $1)::numeric, 2) WHERE user_id = $2",
                    round(float(bet_rub), 2),
                    creator_id,
                )
                room = await conn.fetchrow(
                    """
                    INSERT INTO dice_rooms (creator_id, bet_rub, max_seats, players_json, status)
                    VALUES ($1, $2, $3, $4, 'open')
                    RETURNING room_id
                    """,
                    creator_id,
                    round(float(bet_rub), 2),
                    max_seats,
                    json.dumps([creator_id]),
                )

        return True, f"🎲 Создана комната <b>#{room['room_id']}</b>! Ставка: <b>{bet_rub:,.0f} ₽</b> · Мест: <b>1/{max_seats}</b>.", int(room["room_id"])

    async def join_dice_room(self, user_id: int, room_id: int) -> Tuple[bool, str, Optional[Tuple[str, List[int]]]]:
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                room = await conn.fetchrow("SELECT * FROM dice_rooms WHERE room_id = $1 FOR UPDATE", room_id)
                if not room or room["status"] != "open":
                    return False, "❌ Комната уже закрыта.", None

                players = [int(x) for x in _decode_json_list(room["players_json"])]
                max_seats = int(room["max_seats"])
                bet = float(room["bet_rub"])
                if user_id in players:
                    return False, "❌ Вы уже в этой комнате.", None
                if len(players) >= max_seats:
                    return False, "❌ Свободных мест нет.", None

                u_row = await conn.fetchrow("SELECT * FROM users WHERE user_id = $1 FOR UPDATE", user_id)
                if not u_row:
                    return False, "❌ Профиль не найден.", None
                user = self._row_to_user(u_row)
                if float(user["rub"]) < bet:
                    return False, "❌ Недостаточно рублей для входа.", None

                await conn.execute(
                    "UPDATE users SET rub = ROUND((rub - $1)::numeric, 2) WHERE user_id = $2",
                    round(bet, 2),
                    user_id,
                )
                players.append(user_id)
                await conn.execute(
                    "UPDATE dice_rooms SET players_json = $1 WHERE room_id = $2",
                    json.dumps(players),
                    room_id,
                )

                if len(players) >= max_seats:
                    summary, all_pids = await self._resolve_dice_tx(conn, room_id, bet, players)
                    return True, summary, (summary, all_pids)

        return True, f"✅ Вы вошли в комнату <b>#{room_id}</b> ({len(players)}/{max_seats}).", None

    async def finish_dice_room(self, room_id: int, requester_id: int) -> Tuple[bool, str, List[int]]:
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                room = await conn.fetchrow("SELECT * FROM dice_rooms WHERE room_id = $1 FOR UPDATE", room_id)
                if not room or room["status"] != "open":
                    return False, "❌ Комната уже завершена.", []
                if int(room["creator_id"]) != requester_id:
                    return False, "❌ Запустить комнату досрочно может только создатель.", []
                players = [int(x) for x in _decode_json_list(room["players_json"])]
                if len(players) < 2:
                    return False, "❌ Нужно минимум 2 игрока.", []
                summary, all_pids = await self._resolve_dice_tx(conn, room_id, float(room["bet_rub"]), players)
                return True, summary, all_pids

    async def cleanup_stale_dice_rooms(self, max_age_sec: float = 3600.0) -> int:
        pool = await self.get_pool()
        refunded = 0
        async with pool.acquire() as conn:
            open_rooms = await conn.fetch("SELECT * FROM dice_rooms WHERE status = 'open'")
            for r in open_rooms:
                async with conn.transaction():
                    fresh = await conn.fetchrow("SELECT * FROM dice_rooms WHERE room_id = $1 FOR UPDATE", r["room_id"])
                    if not fresh or fresh["status"] != "open":
                        continue
                    players = [int(x) for x in _decode_json_list(fresh["players_json"])]
                    bet = round(float(fresh["bet_rub"]), 2)
                    for pid in players:
                        await conn.execute(
                            "UPDATE users SET rub = ROUND((rub + $1)::numeric, 2) WHERE user_id = $2",
                            bet,
                            pid,
                        )
                    await conn.execute("UPDATE dice_rooms SET status = 'cancelled' WHERE room_id = $1", fresh["room_id"])
                    refunded += 1
        return refunded

    async def _resolve_dice_tx(self, conn: asyncpg.Connection, room_id: int, bet: float, players: List[int]) -> Tuple[str, List[int]]:
        await conn.execute("UPDATE dice_rooms SET status = 'finished' WHERE room_id = $1", room_id)
        rolls = {pid: random.randint(1, 6) + random.randint(1, 6) for pid in players}
        max_roll = max(rolls.values())
        winners = [pid for pid, val in rolls.items() if val == max_roll]

        total_pot = round(bet * len(players), 2)
        treasury_cut = round(total_pot * DICE_TREASURY_RATE, 2)
        prize_pool = round(total_pot - treasury_cut, 2)
        each_win = round(prize_pool / len(winners), 2)

        await conn.execute(
            "UPDATE biz_treasury SET balance_rub = ROUND((balance_rub + $1)::numeric, 2) WHERE biz_id = 'biz_casino'",
            treasury_cut,
        )

        lines = [f"🎲 <b>Итоги комнаты #{room_id}</b> (банк: <b>{total_pot:,.0f} ₽</b>, в казну казино 10%: <b>{treasury_cut:,.0f} ₽</b>)"]
        for pid in players:
            u_row = await conn.fetchrow("SELECT full_name FROM users WHERE user_id = $1", pid)
            uname = u_row["full_name"] if u_row else str(pid)
            mark = " 🏆" if pid in winners else ""
            lines.append(f"• <b>{uname}</b>: <b>{rolls[pid]}</b> очков{mark}")

        for wid in winners:
            await conn.execute(
                """
                UPDATE users
                SET rub = ROUND((rub + $1)::numeric, 2),
                    earned_rub = ROUND((earned_rub + $1)::numeric, 2)
                WHERE user_id = $2
                """,
                each_win,
                wid,
            )

        lines.append(f"💵 Выигрыш победителя(ей): <b>+{each_win:,.2f} ₽</b>")
        return "\n".join(lines), players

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
                user_id,
                round(float(usd_amount), 2),
                int(stars_amount),
                time.time(),
            )
