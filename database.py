import asyncio
from datetime import datetime, timezone
import json
import os
import random
import time
from typing import Any, Dict, List, Optional, Tuple

import asyncpg

DATABASE_URL = (os.getenv("DATABASE_URL") or os.getenv("POSTGRES_URL") or "").strip()

MAX_LEVEL = 100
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
    15: 8500,
    20: 16000,
    25: 27000,
    30: 42000,
    40: 80000,
    50: 140000,
    75: 320000,
    100: 700000,
}

MAIN_MENU_LAYOUT: List[List[str]] = [
    ["👤 Профиль", "💼 Работы", "🔨 Крафт"],
    ["🏢 Бизнесы", "🛍 Маркет", "🏛 Аукцион"],
    ["🎰 Казино", "🏦 Банк", "🛒 Магазин"],
    ["🏆 Рейтинги", "📖 Гайды"],
]

BONUS_COOLDOWN_SEC = 24 * 3600
BONUS_BASE_RUB = 10000.0
BONUS_PASS_RUB = 20000.0
BONUS_BASE_RES_QTY = 3
BONUS_PASS_RES_QTY = 6

MONTH_PASS_PRICE_USD = 1000.0
MONTH_PASS_DURATION_SEC = 30 * 24 * 3600
MYTHIC_SHOP_PRICE_USD = 250.0

BANK_INTEREST_RATE = 0.04
BANK_PERIOD_SEC = 12 * 3600
BANK_DEPOSIT_FEE = 0.02
BANK_WITHDRAW_FEE = 0.03

MARKET_FEE_RATE = 0.05
MARKET_MAX_LOTS = 10

AUCTION_DURATION_SEC = 48 * 3600
AUCTION_MIN_OUTBID_MULT = 1.10

LIMITED_BIZ_CYCLE_SEC = 14 * 24 * 3600
LIMITED_BIZ_REFUND_RATE = 0.50
LIMITED_BIZ_COOLDOWN_SEC = 21 * 24 * 3600

RENTAL_MIN_HOURS = 1
RENTAL_MAX_HOURS = 72

MAX_REGULAR_BIZ_PER_USER = 3
MAX_BIZ_UPGRADE_LEVEL = 5
MAX_ASSET_UPGRADE_LEVEL = 5
PITY_GUARANTEE_EVERY = 20

MYTHIC_DROP_CHANCE_PCT = 0.2
CRAFT_NOTHING_CHANCE_PCT = 14.0
CRAFT_PASS_NOTHING_CHANCE_PCT = 7.0

HACKER_USD_CHANCE_PCT = 5.0
HACKER_USD_MIN = 5.0
HACKER_USD_MAX = 20.0

RARITIES_ORDER: List[str] = ["Обычный", "Редкий", "Эпический", "Легендарный", "Мифический"]
RARITY_EFFECTS: Dict[str, Dict[str, Any]] = {
    "Обычный": {
        "pay_bonus_pct": 5.0,
        "cd_reduction_pct": 5.0,
        "desc": "+5% к оплате профессии, -5% к времени смены",
    },
    "Редкий": {
        "pay_bonus_pct": 12.0,
        "cd_reduction_pct": 12.0,
        "desc": "+12% к оплате профессии, -12% к времени смены",
    },
    "Эпический": {
        "pay_bonus_pct": 22.0,
        "cd_reduction_pct": 22.0,
        "desc": "+22% к оплате профессии, -22% к времени смены",
    },
    "Легендарный": {
        "pay_bonus_pct": 40.0,
        "cd_reduction_pct": 35.0,
        "desc": "+40% к оплате профессии, -35% к времени смены",
    },
    "Мифический": {
        "pay_bonus_pct": 100.0,
        "cd_reduction_pct": 100.0,
        "desc": "x2 к оплате профессии и 0 сек. КД смены",
    },
}

CRAFT_SALVAGE_SHARDS: Dict[str, int] = {
    "Обычный": 5,
    "Редкий": 12,
    "Эпический": 25,
    "Легендарный": 60,
    "Мифический": 150,
}

RESOURCES: Dict[str, Dict[str, Any]] = {
    "res_wood": {"name": "🪵 Древесина", "sell_rub": 120.0},
    "res_ore": {"name": "⛏ Руда", "sell_rub": 180.0},
    "res_fiber": {"name": "🧵 Волокно", "sell_rub": 140.0},
    "res_circuit": {"name": "🔌 Микросхема", "sell_rub": 320.0},
    "res_chemical": {"name": "🧪 Реактив", "sell_rub": 260.0},
    "res_crystal": {"name": "💎 Кристалл", "sell_rub": 480.0},
}

CRAFTABLE_JOBS: Dict[str, str] = {
    "courier": "Курьер",
    "mechanic": "Автомеханик",
    "builder": "Строитель",
    "miner": "Шахтёр",
    "engineer": "Инженер",
    "chemist": "Химик",
    "hacker": "Хакер",
    "architect": "Архитектор",
    "alchemist": "Алхимик",
}

JOB_EMOJI: Dict[str, str] = {
    "courier": "🏃",
    "mechanic": "🔧",
    "builder": "🧱",
    "miner": "⛏",
    "engineer": "⚙️",
    "chemist": "🧪",
    "hacker": "💻",
    "architect": "📐",
    "alchemist": "🔮",
}

CRAFT_GRID_PATTERN: List[int] = [3, 3, 3]

JOB_CRAFT_RECIPES: Dict[str, Dict[str, int]] = {
    "courier": {"res_fiber": 2, "res_wood": 1},
    "mechanic": {"res_ore": 2, "res_circuit": 1},
    "builder": {"res_wood": 3, "res_ore": 1},
    "miner": {"res_ore": 3, "res_crystal": 1},
    "engineer": {"res_circuit": 2, "res_ore": 2},
    "chemist": {"res_chemical": 2, "res_fiber": 1},
    "hacker": {"res_circuit": 3, "res_crystal": 1},
    "architect": {"res_wood": 2, "res_crystal": 2},
    "alchemist": {"res_chemical": 2, "res_crystal": 2},
}

JOB_CRAFT_NAMES: Dict[str, Dict[str, str]] = {
    "courier": {
        "Обычный": "Пояс курьера",
        "Редкий": "Лёгкий рюкзак",
        "Эпический": "Карбоновый кейс",
        "Легендарный": "Турбо-экзоскелет",
        "Мифический": "Вечный двигатель скорости",
    },
    "mechanic": {
        "Обычный": "Набор ключей",
        "Редкий": "Диагностический сканер",
        "Эпический": "Гидравлический стенд",
        "Легендарный": "Квантовый ремкомплект",
        "Мифический": "Сердце синдиката механики",
    },
    "builder": {
        "Обычный": "Уровень и кельма",
        "Редкий": "Лазерный нивелир",
        "Эпический": "Экзо-перфоратор",
        "Легендарный": "Сверхпрочный каркас",
        "Мифический": "Омега-конструктор",
    },
    "miner": {
        "Обычный": "Усиленная кирка",
        "Редкий": "Вибро-бур",
        "Эпический": "Плазменный резак",
        "Легендарный": "Сейсмо-экстрактор",
        "Мифический": "Глубинный резонатор",
    },
    "engineer": {
        "Обычный": "Паяльная станция",
        "Редкий": "Осциллограф",
        "Эпический": "ЧПУ-модуль",
        "Легендарный": "Нейро-контроллер",
        "Мифический": "Ядро гениального инженера",
    },
    "chemist": {
        "Обычный": "Лабораторный набор",
        "Редкий": "Центрифуга",
        "Эпический": "Хроматограф",
        "Легендарный": "Синтезатор эликсиров",
        "Мифический": "Философский катализатор",
    },
    "hacker": {
        "Обычный": "Аппаратный ключ",
        "Редкий": "Кастомный терминал",
        "Эпический": "Спутниковый узел",
        "Легендарный": "Квантовый дешифратор",
        "Мифический": "Призрак сети",
    },
    "architect": {
        "Обычный": "Чертёжный планшет",
        "Редкий": "3D-сканер макетов",
        "Эпический": "Голографический стол",
        "Легендарный": "Матрица мегаполиса",
        "Мифический": "Архитектор реальности",
    },
    "alchemist": {
        "Обычный": "Ступка и колбы",
        "Редкий": "Перегонный куб",
        "Эпический": "Астральный тигель",
        "Легендарный": "Эликсир абсолюта",
        "Мифический": "Абсолютный алхимический камень",
    },
}


def make_job_craft_id(job_id: str, rarity: str) -> str:
    return f"craft_{job_id}_{rarity}"


def parse_job_craft_id(item_id: str) -> Optional[Tuple[str, str]]:
    if not item_id.startswith("craft_"):
        return None
    rest = item_id[len("craft_") :]
    for rar in RARITIES_ORDER:
        suffix = f"_{rar}"
        if rest.endswith(suffix):
            jid = rest[: -len(suffix)]
            if jid in CRAFTABLE_JOBS:
                return jid, rar
    return None


def roll_craft_rarity(has_pass: bool = False) -> Optional[str]:
    nothing_pct = CRAFT_PASS_NOTHING_CHANCE_PCT if has_pass else CRAFT_NOTHING_CHANCE_PCT
    r = random.uniform(0.0, 100.0)
    if r < nothing_pct:
        return None
    if r < nothing_pct + MYTHIC_DROP_CHANCE_PCT:
        return "Мифический"
    if r < nothing_pct + MYTHIC_DROP_CHANCE_PCT + 1.0:
        return "Легендарный"
    rem_roll = random.uniform(0.0, 100.0)
    if rem_roll < 18.0:
        return "Эпический"
    if rem_roll < 48.0:
        return "Редкий"
    return "Обычный"


SHOP_CRAFT_ITEMS: Dict[str, Dict[str, Any]] = {
    jid: {
        "item_id": make_job_craft_id(jid, "Мифический"),
        "name": JOB_CRAFT_NAMES[jid]["Мифический"],
        "emoji": JOB_EMOJI.get(jid, "✨"),
        "job_id": jid,
    }
    for jid in CRAFTABLE_JOBS
}

JOBS: Dict[str, Dict[str, Any]] = {
    "courier": {
        "name": "Курьер",
        "emoji": "🏃",
        "tier": "basic",
        "req_level": 1,
        "pay_min": 650,
        "pay_max": 1100,
        "duration_sec": 6.0,
        "energy": 10,
        "hp_loss": 2,
        "xp_gain": 25,
        "success_chance": 95.0,
        "drop_res": "res_fiber",
        "drop_chance": 28.0,
        "desc": "Доставка срочных посылок по району.",
    },
    "mechanic": {
        "name": "Автомеханик",
        "emoji": "🔧",
        "tier": "basic",
        "req_level": 2,
        "pay_min": 1100,
        "pay_max": 1750,
        "duration_sec": 8.0,
        "energy": 14,
        "hp_loss": 3,
        "xp_gain": 38,
        "success_chance": 92.0,
        "drop_res": "res_ore",
        "drop_chance": 26.0,
        "desc": "Ремонт двигателей, подвески и электрики.",
    },
    "builder": {
        "name": "Строитель",
        "emoji": "🧱",
        "tier": "basic",
        "req_level": 3,
        "pay_min": 1650,
        "pay_max": 2500,
        "duration_sec": 10.0,
        "energy": 18,
        "hp_loss": 5,
        "xp_gain": 52,
        "success_chance": 90.0,
        "drop_res": "res_wood",
        "drop_chance": 30.0,
        "desc": "Возведение конструкций и отделочные работы.",
    },
    "miner": {
        "name": "Шахтёр",
        "emoji": "⛏",
        "tier": "adv",
        "req_level": 4,
        "pay_min": 2400,
        "pay_max": 3600,
        "duration_sec": 12.0,
        "energy": 16,
        "hp_loss": 6,
        "xp_gain": 70,
        "success_chance": 88.0,
        "drop_res": "res_crystal",
        "drop_chance": 22.0,
        "desc": "Добыча редких пород и кристаллов в забое.",
    },
    "engineer": {
        "name": "Инженер",
        "emoji": "⚙️",
        "tier": "adv",
        "req_level": 6,
        "pay_min": 3400,
        "pay_max": 5100,
        "duration_sec": 14.0,
        "energy": 20,
        "hp_loss": 4,
        "xp_gain": 95,
        "success_chance": 87.0,
        "drop_res": "res_circuit",
        "drop_chance": 25.0,
        "desc": "Проектирование и настройка сложных систем.",
    },
    "chemist": {
        "name": "Химик",
        "emoji": "🧪",
        "tier": "adv",
        "req_level": 8,
        "pay_min": 4600,
        "pay_max": 6900,
        "duration_sec": 15.0,
        "energy": 22,
        "hp_loss": 5,
        "xp_gain": 120,
        "success_chance": 85.0,
        "drop_res": "res_chemical",
        "drop_chance": 26.0,
        "desc": "Синтез реагентов и лабораторные испытания.",
    },
    "hacker": {
        "name": "Хакер",
        "emoji": "💻",
        "tier": "adv",
        "req_level": 10,
        "pay_min": 6200,
        "pay_max": 9200,
        "duration_sec": 16.0,
        "energy": 24,
        "hp_loss": 3,
        "xp_gain": 155,
        "success_chance": 83.0,
        "drop_res": "res_circuit",
        "drop_chance": 28.0,
        "desc": "Аудит безопасности и сетевые операции (шанс 5% найти 5–20 $).",
    },
    "architect": {
        "name": "Архитектор",
        "emoji": "📐",
        "tier": "adv",
        "req_level": 12,
        "pay_min": 8200,
        "pay_max": 12000,
        "duration_sec": 18.0,
        "energy": 26,
        "hp_loss": 2,
        "xp_gain": 195,
        "success_chance": 85.0,
        "drop_res": "res_crystal",
        "drop_chance": 24.0,
        "desc": "Проектирование крупных объектов и кварталов.",
    },
    "alchemist": {
        "name": "Алхимик",
        "emoji": "🔮",
        "tier": "adv",
        "req_level": 15,
        "pay_min": 11500,
        "pay_max": 16500,
        "duration_sec": 20.0,
        "energy": 30,
        "hp_loss": 4,
        "xp_gain": 250,
        "success_chance": 82.0,
        "drop_res": "res_chemical",
        "drop_chance": 30.0,
        "desc": "Создание редких эликсиров и трансмутация.",
    },
}

CARS: Dict[str, Dict[str, Any]] = {
    "car_sedan_std": {
        "name": "Городской Седан",
        "tier": "Обычный",
        "price_rub": 45000.0,
        "salvage_rub": 18000.0,
        "shards": 15,
        "work_bonus_pct": 5.0,
        "cups": 15,
        "desc": "Надёжный седан для ежедневных поездок.",
    },
    "car_coupe_sport": {
        "name": "Спортивное Купе",
        "tier": "Средний",
        "price_rub": 180000.0,
        "salvage_rub": 72000.0,
        "shards": 45,
        "work_bonus_pct": 14.0,
        "cups": 45,
        "desc": "Динамичное купе с острым откликом.",
    },
    "car_hyper_gt": {
        "name": "Гиперкар GT-X",
        "tier": "Элита",
        "price_rub": 750000.0,
        "salvage_rub": 300000.0,
        "shards": 120,
        "work_bonus_pct": 30.0,
        "cups": 120,
        "desc": "Коллекционный гиперкар высшего класса.",
    },
}

HOUSES: Dict[str, Dict[str, Any]] = {
    "house_flat_std": {
        "class_name": "Квартира в спальном районе",
        "tier": "Обычный",
        "price_rub": 60000.0,
        "salvage_rub": 24000.0,
        "shards": 18,
        "work_bonus_pct": 6.0,
        "cups": 20,
        "desc": "Уютная квартира с базовым комфортом.",
    },
    "house_loft_mid": {
        "class_name": "Пентхаус-Лофт",
        "tier": "Средний",
        "price_rub": 240000.0,
        "salvage_rub": 96000.0,
        "shards": 55,
        "work_bonus_pct": 16.0,
        "cups": 60,
        "desc": "Просторный лофт с панорамным видом.",
    },
    "house_villa_elite": {
        "class_name": "Резиденция у залива",
        "tier": "Элита",
        "price_rub": 950000.0,
        "salvage_rub": 380000.0,
        "shards": 150,
        "work_bonus_pct": 35.0,
        "cups": 150,
        "desc": "Элитная вилла с частным причалом.",
    },
}

CASES: Dict[str, Dict[str, Any]] = {
    "case_auto": {
        "name": "Автокейс",
        "emoji": "🚗",
        "kind": "auto",
        "currency": "RUB",
        "price": 35000.0,
        "desc": "Выпадает автомобиль (Обычный / Средний / Элита). Гарант на 20-й кейс.",
    },
    "case_house": {
        "name": "Жилищный кейс",
        "emoji": "🏠",
        "kind": "house",
        "currency": "RUB",
        "price": 45000.0,
        "desc": "Выпадает недвижимость (Обычный / Средний / Элита). Гарант на 20-й кейс.",
    },
    "case_elite": {
        "name": "Элитный кейс",
        "emoji": "👑",
        "kind": "elite",
        "currency": "USD",
        "price": 120.0,
        "desc": "90% Средний класс / 10% Элита (авто или недвижимость, без обычного класса).",
    },
}

SHOP_ITEMS: Dict[str, Dict[str, Any]] = {
    "case_auto": {
        "name": "Автокейс",
        "emoji": "🚗",
        "category": "case",
        "currency": "RUB",
        "price": 35000.0,
        "desc": "Кейс с автомобилями (гарант на 20-й).",
    },
    "case_house": {
        "name": "Жилищный кейс",
        "emoji": "🏠",
        "category": "case",
        "currency": "RUB",
        "price": 45000.0,
        "desc": "Кейс с недвижимостью (гарант на 20-й).",
    },
    "case_elite": {
        "name": "Элитный кейс",
        "emoji": "👑",
        "category": "case",
        "currency": "case_usd_only",
        "price": 120.0,
        "desc": "Только Средний и Элитный класс (120 $).",
    },
    "energy_tonic": {
        "name": "Энергетический тоник",
        "emoji": "⚡️",
        "category": "boost",
        "currency": "RUB",
        "price": 1500.0,
        "energy_restore": 60,
        "stamina_restore": 40,
        "desc": "Восстанавливает +60 ⚡️ энергии и +40 💧 выносливости.",
    },
    "cd_booster_x2": {
        "name": "Ускоритель смен (3 смены)",
        "emoji": "⏩",
        "category": "cd",
        "currency": "RUB",
        "price": 4500.0,
        "cd_charges": 3,
        "cd_mult": 0.5,
        "desc": "Сокращает время следующих 3 смен в 2 раза.",
    },
    "craft_pack_basic": {
        "name": "Базовый крафт-пак",
        "emoji": "🧰",
        "category": "pack",
        "currency": "RUB",
        "price": 5000.0,
        "res_grant": {"res_wood": 3, "res_ore": 3, "res_fiber": 3},
        "desc": "Выдаёт по 3 ед. древесины, руды и волокна.",
    },
    "craft_pack_pro": {
        "name": "Продвинутый крафт-пак",
        "emoji": "🔬",
        "category": "pack",
        "currency": "RUB",
        "price": 14000.0,
        "res_grant": {"res_circuit": 3, "res_chemical": 3, "res_crystal": 2},
        "desc": "Выдаёт микросхемы, реактивы и кристаллы.",
    },
}

BUSINESSES: Dict[str, Dict[str, Any]] = {
    "biz_kiosk": {
        "name": "Торговый Павильон",
        "emoji": "🏪",
        "limited": False,
        "price_rub": 120000.0,
        "pay_bonus_pct": 4.0,
        "cups": 15,
        "desc": "Обычный бизнес: +4% к оплате смен за каждый уровень (до 3 шт. на аккаунт).",
    },
    "biz_workshop": {
        "name": "Частная Мастерская",
        "emoji": "🏭",
        "limited": False,
        "price_rub": 260000.0,
        "pay_bonus_pct": 7.0,
        "cups": 30,
        "desc": "Обычный бизнес: +7% к оплате смен за каждый уровень (до 3 шт. на аккаунт).",
    },
    "biz_studio": {
        "name": "IT-Студия",
        "emoji": "💻",
        "limited": False,
        "price_rub": 520000.0,
        "pay_bonus_pct": 11.0,
        "cups": 55,
        "desc": "Обычный бизнес: +11% к оплате смен за каждый уровень (до 3 шт. на аккаунт).",
    },
    "biz_casino": {
        "name": "Казино",
        "emoji": "🎰",
        "limited": True,
        "price_rub": 20000000.0,
        "hourly_income_rub": 85000.0,
        "cups": 260,
        "desc": "Лимитированный бизнес (14 дн. цикл, затем аукцион с возвратом 50% и баном на 21 дн.).",
    },
    "biz_cyber_syndicate": {
        "name": "Кибер-Синдикат",
        "emoji": "🛰",
        "limited": True,
        "price_rub": 18000000.0,
        "hourly_income_rub": 76000.0,
        "cups": 240,
        "desc": "Лимитированный бизнес (14 дн. цикл, затем аукцион с возвратом 50% и баном на 21 дн.).",
    },
    "biz_bank": {
        "name": "Банк",
        "emoji": "🏦",
        "limited": True,
        "price_rub": 16000000.0,
        "hourly_income_rub": 68000.0,
        "cups": 220,
        "desc": "Лимитированный бизнес: получает комиссии банка + пассивную казну (цикл 14 дн.).",
    },
    "biz_deal_syndicate": {
        "name": "Синдикат Сделок",
        "emoji": "🤝",
        "limited": True,
        "price_rub": 15000000.0,
        "hourly_income_rub": 64000.0,
        "cups": 205,
        "desc": "Лимитированный бизнес (14 дн. цикл, затем аукцион с возвратом 50% и баном на 21 дн.).",
    },
    "biz_market": {
        "name": "Маркет",
        "emoji": "🛍",
        "limited": True,
        "price_rub": 15000000.0,
        "hourly_income_rub": 62000.0,
        "cups": 200,
        "desc": "Лимитированный бизнес: получает комиссии маркета + пассивную казну (цикл 14 дн.).",
    },
    "biz_armored_incasso": {
        "name": "Броне-Инкассация",
        "emoji": "🛡",
        "limited": True,
        "price_rub": 13500000.0,
        "hourly_income_rub": 56000.0,
        "cups": 185,
        "desc": "Лимитированный бизнес (14 дн. цикл, затем аукцион с возвратом 50% и баном на 21 дн.).",
    },
    "biz_trunk_logistics": {
        "name": "Магистральный Логист",
        "emoji": "🚚",
        "limited": True,
        "price_rub": 12000000.0,
        "hourly_income_rub": 50000.0,
        "cups": 170,
        "desc": "Лимитированный бизнес (14 дн. цикл, затем аукцион с возвратом 50% и баном на 21 дн.).",
    },
    "biz_motor_concern": {
        "name": "Моторный Концерн",
        "emoji": "🏎",
        "limited": True,
        "price_rub": 10000000.0,
        "hourly_income_rub": 42000.0,
        "cups": 150,
        "desc": "Лимитированный бизнес (14 дн. цикл, затем аукцион с возвратом 50% и баном на 21 дн.).",
    },
    "biz_construction_holding": {
        "name": "Строительный Холдинг",
        "emoji": "🏗",
        "limited": True,
        "price_rub": 8000000.0,
        "hourly_income_rub": 34000.0,
        "cups": 130,
        "desc": "Лимитированный бизнес (14 дн. цикл, затем аукцион с возвратом 50% и баном на 21 дн.).",
    },
}

STOREFRONT_BIZ_IDS: List[str] = ["biz_kiosk", "biz_workshop", "biz_studio"]
LIMITED_BIZ_IDS: List[str] = [
    "biz_casino",
    "biz_cyber_syndicate",
    "biz_bank",
    "biz_deal_syndicate",
    "biz_market",
    "biz_armored_incasso",
    "biz_trunk_logistics",
    "biz_motor_concern",
    "biz_construction_holding",
]

QUEST_TEMPLATES: List[Dict[str, Any]] = [
    {
        "code": "q_work_5",
        "title": "Рабочий ритм",
        "desc": "Завершите 5 рабочих смен",
        "metric": "work_shifts",
        "target": 5,
        "reward_rub": 8000.0,
        "reward_usd": 0.0,
        "reward_shards": 10,
        "reward_xp": 80,
    },
    {
        "code": "q_craft_2",
        "title": "Мастер цеха",
        "desc": "Проведите 2 попытки крафта",
        "metric": "crafts",
        "target": 2,
        "reward_rub": 6000.0,
        "reward_usd": 0.0,
        "reward_shards": 15,
        "reward_xp": 70,
    },
    {
        "code": "q_case_1",
        "title": "Охотник за трофеями",
        "desc": "Откройте 1 любой кейс",
        "metric": "cases_opened",
        "target": 1,
        "reward_rub": 10000.0,
        "reward_usd": 0.0,
        "reward_shards": 12,
        "reward_xp": 90,
    },
    {
        "code": "q_dice_1",
        "title": "Азартный бросок",
        "desc": "Сыграйте 1 партию в Кости",
        "metric": "dice_wins",
        "target": 1,
        "reward_rub": 7500.0,
        "reward_usd": 0.0,
        "reward_shards": 8,
        "reward_xp": 65,
    },
]


def get_all_items_catalog() -> Dict[str, Dict[str, Any]]:
    catalog: Dict[str, Dict[str, Any]] = {}
    for rid, r_cfg in RESOURCES.items():
        catalog[rid] = {
            "id": rid,
            "name": r_cfg["name"],
            "kind": "res",
            "rarity": "Обычный",
            "sell_rub": float(r_cfg["sell_rub"]),
        }
    rar_sell_mult = {
        "Обычный": 1.0,
        "Редкий": 2.2,
        "Эпический": 4.5,
        "Легендарный": 10.0,
        "Мифический": 25.0,
    }
    for jid, rar_map in JOB_CRAFT_NAMES.items():
        for rar, title in rar_map.items():
            iid = make_job_craft_id(jid, rar)
            catalog[iid] = {
                "id": iid,
                "name": title,
                "kind": "craft",
                "job_id": jid,
                "rarity": rar,
                "sell_rub": round(900.0 * rar_sell_mult.get(rar, 1.0), 2),
            }
    return catalog


def _parse_json_dict(val: Any) -> Dict[str, Any]:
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


def _parse_json_list(val: Any) -> List[Any]:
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


def _compute_level_from_xp(xp: int) -> int:
    lvl = 1
    for req_lvl in sorted(LEVEL_XP_THRESHOLDS.keys()):
        if xp >= LEVEL_XP_THRESHOLDS[req_lvl]:
            lvl = req_lvl
    return min(MAX_LEVEL, max(1, lvl))


def _hand_total(cards: List[Tuple[int, str]]) -> Tuple[int, bool]:
    total = 0
    aces = 0
    for rank, _ in cards:
        if rank == 1:
            aces += 1
            total += 11
        elif rank >= 10:
            total += 10
        else:
            total += rank
    while total > 21 and aces > 0:
        total -= 10
        aces -= 1
    is_soft = aces > 0 and total <= 21
    return total, is_soft


def _format_cards(cards: List[Tuple[int, str]]) -> str:
    rank_names = {1: "A", 11: "J", 12: "Q", 13: "K"}
    parts = []
    for r, suit in cards:
        rn = rank_names.get(r, str(r))
        parts.append(f"{rn}{suit}")
    return " ".join(parts)


class Database:
    def __init__(self, dsn: str = DATABASE_URL) -> None:
        self._dsn = dsn
        self._pool: Optional[asyncpg.Pool] = None
        self._init_lock = asyncio.Lock()
        self._bj_sessions: Dict[int, Dict[str, Any]] = {}

    async def get_pool(self) -> asyncpg.Pool:
        if self._pool is not None:
            return self._pool
        async with self._init_lock:
            if self._pool is not None:
                return self._pool
            if not self._dsn:
                raise RuntimeError("Не задана строка подключения DATABASE_URL!")
            self._pool = await asyncpg.create_pool(dsn=self._dsn, min_size=1, max_size=10)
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
                    rub DOUBLE PRECISION NOT NULL DEFAULT 15000.0,
                    usd DOUBLE PRECISION NOT NULL DEFAULT 0.0,
                    bank_rub DOUBLE PRECISION NOT NULL DEFAULT 0.0,
                    last_bank_ts DOUBLE PRECISION NOT NULL DEFAULT 0.0,
                    earned_rub DOUBLE PRECISION NOT NULL DEFAULT 0.0,
                    level INTEGER NOT NULL DEFAULT 1,
                    xp INTEGER NOT NULL DEFAULT 0,
                    energy INTEGER NOT NULL DEFAULT 100,
                    max_energy INTEGER NOT NULL DEFAULT 100,
                    stamina INTEGER NOT NULL DEFAULT 100,
                    max_stamina INTEGER NOT NULL DEFAULT 100,
                    auto_pity INTEGER NOT NULL DEFAULT 0,
                    house_pity INTEGER NOT NULL DEFAULT 0,
                    case_shards INTEGER NOT NULL DEFAULT 0,
                    pass_until DOUBLE PRECISION NOT NULL DEFAULT 0.0,
                    last_bonus_ts DOUBLE PRECISION NOT NULL DEFAULT 0.0,
                    bonus_streak INTEGER NOT NULL DEFAULT 0,
                    cd_boost_charges INTEGER NOT NULL DEFAULT 0,
                    cd_boost_mult DOUBLE PRECISION NOT NULL DEFAULT 1.0,
                    active_job_id TEXT NOT NULL DEFAULT '',
                    active_job_started_at DOUBLE PRECISION NOT NULL DEFAULT 0.0,
                    active_job_ends_at DOUBLE PRECISION NOT NULL DEFAULT 0.0,
                    inventory_json TEXT NOT NULL DEFAULT '{}',
                    cases_json TEXT NOT NULL DEFAULT '{}',
                    cars_json TEXT NOT NULL DEFAULT '[]',
                    houses_json TEXT NOT NULL DEFAULT '{}',
                    asset_upgrades_json TEXT NOT NULL DEFAULT '{}',
                    businesses_json TEXT NOT NULL DEFAULT '{}',
                    biz_levels_json TEXT NOT NULL DEFAULT '{}',
                    created_at DOUBLE PRECISION NOT NULL DEFAULT 0.0
                );

                CREATE TABLE IF NOT EXISTS limited_businesses (
                    biz_id TEXT PRIMARY KEY,
                    owner_id BIGINT,
                    owner_name TEXT NOT NULL DEFAULT '',
                    level INTEGER NOT NULL DEFAULT 1,
                    treasury_rub DOUBLE PRECISION NOT NULL DEFAULT 0.0,
                    owned_since DOUBLE PRECISION NOT NULL DEFAULT 0.0,
                    last_tick_ts DOUBLE PRECISION NOT NULL DEFAULT 0.0,
                    last_purchase_rub DOUBLE PRECISION NOT NULL DEFAULT 0.0
                );

                CREATE TABLE IF NOT EXISTS limited_biz_bans (
                    user_id BIGINT NOT NULL,
                    biz_id TEXT NOT NULL,
                    banned_until DOUBLE PRECISION NOT NULL,
                    PRIMARY KEY (user_id, biz_id)
                );

                CREATE TABLE IF NOT EXISTS market_listings (
                    listing_id SERIAL PRIMARY KEY,
                    seller_id BIGINT NOT NULL,
                    category TEXT NOT NULL,
                    item_id TEXT NOT NULL,
                    item_name TEXT NOT NULL,
                    qty INTEGER NOT NULL,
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
                    duration_hours INTEGER NOT NULL,
                    status TEXT NOT NULL DEFAULT 'open',
                    created_at DOUBLE PRECISION NOT NULL,
                    started_at DOUBLE PRECISION,
                    ends_at DOUBLE PRECISION
                );

                CREATE TABLE IF NOT EXISTS auctions (
                    auction_id SERIAL PRIMARY KEY,
                    seller_id BIGINT,
                    item_type TEXT NOT NULL,
                    item_id TEXT NOT NULL,
                    item_name TEXT NOT NULL,
                    currency TEXT NOT NULL DEFAULT 'RUB',
                    min_price DOUBLE PRECISION NOT NULL,
                    current_bid DOUBLE PRECISION NOT NULL DEFAULT 0.0,
                    highest_bidder_id BIGINT,
                    status TEXT NOT NULL DEFAULT 'active',
                    created_at DOUBLE PRECISION NOT NULL,
                    ends_at DOUBLE PRECISION NOT NULL
                );

                CREATE TABLE IF NOT EXISTS dice_rooms (
                    room_id SERIAL PRIMARY KEY,
                    creator_id BIGINT NOT NULL,
                    bet_rub DOUBLE PRECISION NOT NULL,
                    max_seats INTEGER NOT NULL,
                    status TEXT NOT NULL DEFAULT 'open',
                    players_json TEXT NOT NULL DEFAULT '[]',
                    created_at DOUBLE PRECISION NOT NULL
                );

                CREATE TABLE IF NOT EXISTS daily_quests (
                    user_id BIGINT NOT NULL,
                    quest_date TEXT NOT NULL,
                    code TEXT NOT NULL,
                    title TEXT NOT NULL,
                    desc_text TEXT NOT NULL,
                    metric TEXT NOT NULL,
                    progress INTEGER NOT NULL DEFAULT 0,
                    target INTEGER NOT NULL DEFAULT 1,
                    reward_rub DOUBLE PRECISION NOT NULL DEFAULT 0.0,
                    reward_usd DOUBLE PRECISION NOT NULL DEFAULT 0.0,
                    reward_shards INTEGER NOT NULL DEFAULT 0,
                    reward_xp INTEGER NOT NULL DEFAULT 0,
                    claimed BOOLEAN NOT NULL DEFAULT FALSE,
                    PRIMARY KEY (user_id, quest_date, code)
                );

                CREATE TABLE IF NOT EXISTS stars_payments (
                    charge_id TEXT PRIMARY KEY,
                    user_id BIGINT NOT NULL,
                    usd_amount DOUBLE PRECISION NOT NULL,
                    stars_amount INTEGER NOT NULL,
                    created_at DOUBLE PRECISION NOT NULL
                );
                """
            )

            migrations = [
                "ALTER TABLE users ADD COLUMN IF NOT EXISTS username TEXT NOT NULL DEFAULT '';",
                "ALTER TABLE users ADD COLUMN IF NOT EXISTS full_name TEXT NOT NULL DEFAULT 'Игрок';",
                "ALTER TABLE users ADD COLUMN IF NOT EXISTS status TEXT NOT NULL DEFAULT 'Гражданин';",
                "ALTER TABLE users ADD COLUMN IF NOT EXISTS rub DOUBLE PRECISION NOT NULL DEFAULT 15000.0;",
                "ALTER TABLE users ADD COLUMN IF NOT EXISTS usd DOUBLE PRECISION NOT NULL DEFAULT 0.0;",
                "ALTER TABLE users ADD COLUMN IF NOT EXISTS bank_rub DOUBLE PRECISION NOT NULL DEFAULT 0.0;",
                "ALTER TABLE users ADD COLUMN IF NOT EXISTS last_bank_ts DOUBLE PRECISION NOT NULL DEFAULT 0.0;",
                "ALTER TABLE users ADD COLUMN IF NOT EXISTS earned_rub DOUBLE PRECISION NOT NULL DEFAULT 0.0;",
                "ALTER TABLE users ADD COLUMN IF NOT EXISTS level INTEGER NOT NULL DEFAULT 1;",
                "ALTER TABLE users ADD COLUMN IF NOT EXISTS xp INTEGER NOT NULL DEFAULT 0;",
                "ALTER TABLE users ADD COLUMN IF NOT EXISTS energy INTEGER NOT NULL DEFAULT 100;",
                "ALTER TABLE users ADD COLUMN IF NOT EXISTS max_energy INTEGER NOT NULL DEFAULT 100;",
                "ALTER TABLE users ADD COLUMN IF NOT EXISTS stamina INTEGER NOT NULL DEFAULT 100;",
                "ALTER TABLE users ADD COLUMN IF NOT EXISTS max_stamina INTEGER NOT NULL DEFAULT 100;",
                "ALTER TABLE users ADD COLUMN IF NOT EXISTS auto_pity INTEGER NOT NULL DEFAULT 0;",
                "ALTER TABLE users ADD COLUMN IF NOT EXISTS house_pity INTEGER NOT NULL DEFAULT 0;",
                "ALTER TABLE users ADD COLUMN IF NOT EXISTS case_shards INTEGER NOT NULL DEFAULT 0;",
                "ALTER TABLE users ADD COLUMN IF NOT EXISTS pass_until DOUBLE PRECISION NOT NULL DEFAULT 0.0;",
                "ALTER TABLE users ADD COLUMN IF NOT EXISTS last_bonus_ts DOUBLE PRECISION NOT NULL DEFAULT 0.0;",
                "ALTER TABLE users ADD COLUMN IF NOT EXISTS bonus_streak INTEGER NOT NULL DEFAULT 0;",
                "ALTER TABLE users ADD COLUMN IF NOT EXISTS cd_boost_charges INTEGER NOT NULL DEFAULT 0;",
                "ALTER TABLE users ADD COLUMN IF NOT EXISTS cd_boost_mult DOUBLE PRECISION NOT NULL DEFAULT 1.0;",
                "ALTER TABLE users ADD COLUMN IF NOT EXISTS active_job_id TEXT NOT NULL DEFAULT '';",
                "ALTER TABLE users ADD COLUMN IF NOT EXISTS active_job_started_at DOUBLE PRECISION NOT NULL DEFAULT 0.0;",
                "ALTER TABLE users ADD COLUMN IF NOT EXISTS active_job_ends_at DOUBLE PRECISION NOT NULL DEFAULT 0.0;",
                "ALTER TABLE users ADD COLUMN IF NOT EXISTS inventory_json TEXT NOT NULL DEFAULT '{}';",
                "ALTER TABLE users ADD COLUMN IF NOT EXISTS cases_json TEXT NOT NULL DEFAULT '{}';",
                "ALTER TABLE users ADD COLUMN IF NOT EXISTS cars_json TEXT NOT NULL DEFAULT '[]';",
                "ALTER TABLE users ADD COLUMN IF NOT EXISTS houses_json TEXT NOT NULL DEFAULT '{}';",
                "ALTER TABLE users ADD COLUMN IF NOT EXISTS asset_upgrades_json TEXT NOT NULL DEFAULT '{}';",
                "ALTER TABLE users ADD COLUMN IF NOT EXISTS businesses_json TEXT NOT NULL DEFAULT '{}';",
                "ALTER TABLE users ADD COLUMN IF NOT EXISTS biz_levels_json TEXT NOT NULL DEFAULT '{}';",
                "ALTER TABLE users ADD COLUMN IF NOT EXISTS created_at DOUBLE PRECISION NOT NULL DEFAULT 0.0;",
                "ALTER TABLE limited_businesses ADD COLUMN IF NOT EXISTS owner_name TEXT NOT NULL DEFAULT '';",
                "ALTER TABLE limited_businesses ADD COLUMN IF NOT EXISTS level INTEGER NOT NULL DEFAULT 1;",
                "ALTER TABLE limited_businesses ADD COLUMN IF NOT EXISTS treasury_rub DOUBLE PRECISION NOT NULL DEFAULT 0.0;",
                "ALTER TABLE limited_businesses ADD COLUMN IF NOT EXISTS owned_since DOUBLE PRECISION NOT NULL DEFAULT 0.0;",
                "ALTER TABLE limited_businesses ADD COLUMN IF NOT EXISTS last_tick_ts DOUBLE PRECISION NOT NULL DEFAULT 0.0;",
                "ALTER TABLE limited_businesses ADD COLUMN IF NOT EXISTS last_purchase_rub DOUBLE PRECISION NOT NULL DEFAULT 0.0;",
            ]
            for sql_mig in migrations:
                await conn.execute(sql_mig)

            now = time.time()
            for bid in LIMITED_BIZ_IDS:
                b_cfg = BUSINESSES[bid]
                await conn.execute(
                    """
                    INSERT INTO limited_businesses (biz_id, owner_id, owner_name, level, treasury_rub, owned_since, last_tick_ts, last_purchase_rub)
                    VALUES ($1, NULL, '', 1, 0.0, 0.0, $2, $3)
                    ON CONFLICT (biz_id) DO NOTHING
                    """,
                    bid,
                    now,
                    float(b_cfg["price_rub"]),
                )

    async def close(self) -> None:
        if self._pool is not None:
            await self._pool.close()
            self._pool = None

    def _hydrate_user(self, row: asyncpg.Record) -> Dict[str, Any]:
        now = time.time()
        pass_until = float(row["pass_until"] or 0.0)
        d = dict(row)
        d["has_pass"] = pass_until > now
        d["inventory"] = _parse_json_dict(row["inventory_json"])
        d["cases"] = _parse_json_dict(row["cases_json"])
        d["cars"] = _parse_json_list(row["cars_json"])
        d["houses"] = _parse_json_dict(row["houses_json"])
        d["asset_upgrades"] = _parse_json_dict(row["asset_upgrades_json"])
        d["businesses"] = _parse_json_dict(row["businesses_json"])
        d["biz_levels"] = _parse_json_dict(row["biz_levels_json"])
        return d

    async def ensure_user(self, user_id: int, username: str = "", full_name: str = "Игрок") -> Dict[str, Any]:
        pool = await self.get_pool()
        now = time.time()
        clean_name = (full_name or "Игрок").strip() or "Игрок"
        clean_user = (username or "").strip()
        async with pool.acquire() as conn:
            await conn.execute(
                """
                INSERT INTO users (
                    user_id, username, full_name, last_bank_ts, created_at
                ) VALUES ($1, $2, $3, $4, $4)
                ON CONFLICT (user_id) DO UPDATE SET
                    username = CASE WHEN EXCLUDED.username <> '' THEN EXCLUDED.username ELSE users.username END,
                    full_name = CASE WHEN EXCLUDED.full_name <> 'Игрок' THEN EXCLUDED.full_name ELSE users.full_name END
                """,
                int(user_id),
                clean_user,
                clean_name,
                now,
            )
            row = await conn.fetchrow("SELECT * FROM users WHERE user_id = $1", int(user_id))
        assert row is not None
        return self._hydrate_user(row)

    async def get_user(self, user_id: int) -> Optional[Dict[str, Any]]:
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            row = await conn.fetchrow("SELECT * FROM users WHERE user_id = $1", int(user_id))
        return self._hydrate_user(row) if row else None

    async def get_all_users(self) -> List[Dict[str, Any]]:
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            rows = await conn.fetch("SELECT * FROM users")
        return [self._hydrate_user(r) for r in rows]

    async def resolve_user(self, target: str) -> Optional[Dict[str, Any]]:
        raw = (target or "").strip()
        if not raw:
            return None
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            if raw.lstrip("@").isdigit():
                row = await conn.fetchrow("SELECT * FROM users WHERE user_id = $1", int(raw.lstrip("@")))
            else:
                uname = raw.lstrip("@").lower()
                row = await conn.fetchrow("SELECT * FROM users WHERE LOWER(username) = $1", uname)
        return self._hydrate_user(row) if row else None

    async def save_user_fields(self, user_id: int, fields: Dict[str, Any]) -> None:
        if not fields:
            return
        allowed = {
            "username",
            "full_name",
            "status",
            "rub",
            "usd",
            "bank_rub",
            "last_bank_ts",
            "earned_rub",
            "level",
            "xp",
            "energy",
            "max_energy",
            "stamina",
            "max_stamina",
            "auto_pity",
            "house_pity",
            "case_shards",
            "pass_until",
            "last_bonus_ts",
            "bonus_streak",
            "cd_boost_charges",
            "cd_boost_mult",
            "active_job_id",
            "active_job_started_at",
            "active_job_ends_at",
            "inventory_json",
            "cases_json",
            "cars_json",
            "houses_json",
            "asset_upgrades_json",
            "businesses_json",
            "biz_levels_json",
        }
        to_set: Dict[str, Any] = {}
        for k, v in fields.items():
            if k in allowed:
                if isinstance(v, (dict, list)):
                    to_set[k] = json.dumps(v, ensure_ascii=False)
                else:
                    to_set[k] = v
        if not to_set:
            return

        pool = await self.get_pool()
        assignments = [f"{col} = ${idx + 2}" for idx, col in enumerate(to_set.keys())]
        params = [int(user_id)] + list(to_set.values())
        sql = f"UPDATE users SET {', '.join(assignments)} WHERE user_id = $1"
        async with pool.acquire() as conn:
            await conn.execute(sql, *params)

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
                    return False, "❌ Пользователь не найден."
                new_rub = round(float(row["rub"] or 0.0) + float(rub_delta), 2)
                new_usd = round(float(row["usd"] or 0.0) + float(usd_delta), 2)
                if new_rub < -1e-6:
                    return False, "❌ Недостаточно рублей на балансе."
                if new_usd < -1e-6:
                    return False, "❌ Недостаточно долларов ($) на балансе."
                new_rub = max(0.0, new_rub)
                new_usd = max(0.0, new_usd)
                new_earned = float(row["earned_rub"] or 0.0)
                if track_earned_rub and rub_delta > 0:
                    new_earned = round(new_earned + float(rub_delta), 2)
                await conn.execute(
                    "UPDATE users SET rub = $2, usd = $3, earned_rub = $4 WHERE user_id = $1",
                    int(user_id),
                    new_rub,
                    new_usd,
                    new_earned,
                )
        return True, "OK"

    async def grant_xp(self, user_id: int, xp_amount: int) -> Tuple[int, bool]:
        if xp_amount <= 0:
            u = await self.get_user(user_id)
            return int(u["level"] if u else 1), False
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                row = await conn.fetchrow("SELECT level, xp FROM users WHERE user_id = $1 FOR UPDATE", int(user_id))
                if not row:
                    return 1, False
                old_lvl = int(row["level"] or 1)
                new_xp = int(row["xp"] or 0) + int(xp_amount)
                new_lvl = max(old_lvl, _compute_level_from_xp(new_xp))
                await conn.execute("UPDATE users SET xp = $2, level = $3 WHERE user_id = $1", int(user_id), new_xp, new_lvl)
        return new_lvl, new_lvl > old_lvl

    async def give_item(self, user_id: int, item_id: str, qty: int = 1) -> None:
        if qty <= 0:
            return
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                row = await conn.fetchrow("SELECT inventory_json FROM users WHERE user_id = $1 FOR UPDATE", int(user_id))
                if not row:
                    return
                inv = _parse_json_dict(row["inventory_json"])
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
                    return False, "❌ Пользователь не найден."
                inv = _parse_json_dict(row["inventory_json"])
                have = int(inv.get(item_id, 0))
                if have < int(qty):
                    return False, "❌ Недостаточно предметов в инвентаре."
                rem = have - int(qty)
                if rem <= 0:
                    inv.pop(item_id, None)
                else:
                    inv[item_id] = rem
                await conn.execute("UPDATE users SET inventory_json = $2 WHERE user_id = $1", int(user_id), json.dumps(inv, ensure_ascii=False))
        return True, "OK"

    def get_inventory_summary(self, user: Dict[str, Any]) -> List[Dict[str, Any]]:
        cat = get_all_items_catalog()
        inv = user.get("inventory") or {}
        out: List[Dict[str, Any]] = []
        for iid, qty in inv.items():
            q = int(qty or 0)
            if q <= 0:
                continue
            meta = cat.get(iid)
            if not meta:
                out.append(
                    {
                        "id": iid,
                        "name": iid,
                        "kind": "misc",
                        "rarity": "Обычный",
                        "qty": q,
                        "sell_rub": 100.0,
                    }
                )
            else:
                out.append(
                    {
                        "id": iid,
                        "name": meta["name"],
                        "kind": meta["kind"],
                        "rarity": meta.get("rarity") or "Обычный",
                        "qty": q,
                        "sell_rub": float(meta.get("sell_rub") or 0.0),
                    }
                )
        return out

    async def calculate_cups(self, user: Dict[str, Any]) -> int:
        cups = int(user.get("level") or 1) * 5
        upgrades = user.get("asset_upgrades") or {}
        biz_lvls = user.get("biz_levels") or {}

        for cid in (user.get("cars") or []):
            cfg = CARS.get(cid)
            if cfg:
                u_lvl = int(upgrades.get(cid, 1))
                cups += int(cfg.get("cups", 0)) + (u_lvl - 1) * 10

        for hid, q in (user.get("houses") or {}).items():
            cnt = int(q or 0)
            cfg = HOUSES.get(hid)
            if cnt > 0 and cfg:
                u_lvl = int(upgrades.get(hid, 1))
                cups += cnt * (int(cfg.get("cups", 0)) + (u_lvl - 1) * 10)

        for bid, q in (user.get("businesses") or {}).items():
            cnt = int(q or 0)
            cfg = BUSINESSES.get(bid)
            if cnt > 0 and cfg:
                b_lvl = int(biz_lvls.get(bid, 1))
                cups += cnt * (int(cfg.get("cups", 0)) + (b_lvl - 1) * 15)

        return cups

    # ==================== БОНУС И ПЕРЕВОДЫ ====================

    async def get_bonus_state(self, user_id: int) -> Dict[str, Any]:
        u = await self.get_user(user_id)
        if not u:
            return {"ready": True, "remaining_sec": 0.0, "streak": 0}
        now = time.time()
        last_ts = float(u.get("last_bonus_ts") or 0.0)
        streak = int(u.get("bonus_streak") or 0)
        if last_ts <= 0 or (now - last_ts) >= BONUS_COOLDOWN_SEC:
            return {"ready": True, "remaining_sec": 0.0, "streak": streak}
        return {"ready": False, "remaining_sec": BONUS_COOLDOWN_SEC - (now - last_ts), "streak": streak}

    async def claim_daily_bonus(self, user_id: int) -> Tuple[bool, str, Dict[str, Any]]:
        pool = await self.get_pool()
        now = time.time()
        async with pool.acquire() as conn:
            async with conn.transaction():
                row = await conn.fetchrow("SELECT * FROM users WHERE user_id = $1 FOR UPDATE", int(user_id))
                if not row:
                    return False, "❌ Профиль не найден.", {}
                last_ts = float(row["last_bonus_ts"] or 0.0)
                if last_ts > 0 and (now - last_ts) < BONUS_COOLDOWN_SEC:
                    rem = BONUS_COOLDOWN_SEC - (now - last_ts)
                    h = int(rem // 3600)
                    m = int((rem % 3600) // 60)
                    return False, f"⏳ Ежедневный бонус ещё не готов. Осталось: <b>{h}ч {m}м</b>.", {}

                streak = int(row["bonus_streak"] or 0)
                if last_ts > 0 and (now - last_ts) <= BONUS_COOLDOWN_SEC * 2:
                    streak += 1
                else:
                    streak = 1

                has_pass = float(row["pass_until"] or 0.0) > now
                rub_reward = BONUS_PASS_RUB if has_pass else BONUS_BASE_RUB
                res_qty = BONUS_PASS_RES_QTY if has_pass else BONUS_BASE_RES_QTY

                res_id = random.choice(list(RESOURCES.keys()))
                res_name = RESOURCES[res_id]["name"]

                inv = _parse_json_dict(row["inventory_json"])
                inv[res_id] = int(inv.get(res_id, 0)) + res_qty

                new_rub = round(float(row["rub"] or 0.0) + rub_reward, 2)
                new_earned = round(float(row["earned_rub"] or 0.0) + rub_reward, 2)

                await conn.execute(
                    """
                    UPDATE users
                    SET rub = $2, earned_rub = $3, last_bonus_ts = $4, bonus_streak = $5, inventory_json = $6
                    WHERE user_id = $1
                    """,
                    int(user_id),
                    new_rub,
                    new_earned,
                    now,
                    streak,
                    json.dumps(inv, ensure_ascii=False),
                )

        pass_tag = " 🎟 (буст пропуска)" if has_pass else ""
        msg = (
            f"🎁 <b>Ежедневный бонус получен!</b>{pass_tag}\n"
            f"• Начислено: <b>+{rub_reward:,.0f} ₽</b>\n"
            f"• Ресурс для крафта: <b>{res_name}</b> — <b>+{res_qty} шт.</b>\n"
            f"• Стрик бонуса: <b>{streak} дн.</b>"
        )
        return True, msg, {"rub": rub_reward, "res_id": res_id, "res_qty": res_qty, "streak": streak}

    async def transfer_funds(
        self,
        sender_id: int,
        recipient_target: Any,
        amount: float,
        currency: str = "RUB",
        fee_rate: float = BANK_DEPOSIT_FEE,
        treasury_biz_id: str = "biz_bank",
    ) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
        if amount <= 0:
            return False, "❌ Сумма перевода должна быть больше 0.", None
        recipient = await self.resolve_user(str(recipient_target))
        if not recipient:
            return False, "❌ Получатель не найден.", None
        rec_id = int(recipient["user_id"])
        if rec_id == int(sender_id):
            return False, "❌ Нельзя перевести средства самому себе.", None

        curr = "USD" if str(currency).upper() == "USD" else "RUB"
        sym = "$" if curr == "USD" else "₽"
        amt = round(float(amount), 2)
        fee = round(amt * float(fee_rate), 2)
        payout = round(amt - fee, 2)
        if payout <= 0:
            return False, "❌ Сумма слишком мала после вычета комиссии.", None

        pool = await self.get_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                s_row = await conn.fetchrow(
                    "SELECT user_id, full_name, rub, usd FROM users WHERE user_id = $1 FOR UPDATE",
                    int(sender_id),
                )
                r_row = await conn.fetchrow(
                    "SELECT user_id, full_name, rub, usd, earned_rub FROM users WHERE user_id = $1 FOR UPDATE",
                    rec_id,
                )
                if not s_row or not r_row:
                    return False, "❌ Профиль отправителя или получателя не найден.", None

                if curr == "RUB":
                    if float(s_row["rub"] or 0.0) < amt:
                        return False, "❌ Недостаточно рублей для перевода.", None
                    await conn.execute(
                        "UPDATE users SET rub = $2 WHERE user_id = $1",
                        int(sender_id),
                        round(float(s_row["rub"]) - amt, 2),
                    )
                    await conn.execute(
                        "UPDATE users SET rub = $2, earned_rub = $3 WHERE user_id = $1",
                        rec_id,
                        round(float(r_row["rub"]) + payout, 2),
                        round(float(r_row["earned_rub"]) + payout, 2),
                    )
                    if fee > 0:
                        await conn.execute(
                            "UPDATE limited_businesses SET treasury_rub = treasury_rub + $2 WHERE biz_id = $1",
                            treasury_biz_id,
                            fee,
                        )
                else:
                    if float(s_row["usd"] or 0.0) < amt:
                        return False, "❌ Недостаточно долларов ($) для перевода.", None
                    await conn.execute(
                        "UPDATE users SET usd = $2 WHERE user_id = $1",
                        int(sender_id),
                        round(float(s_row["usd"]) - amt, 2),
                    )
                    await conn.execute(
                        "UPDATE users SET usd = $2 WHERE user_id = $1",
                        rec_id,
                        round(float(r_row["usd"]) + payout, 2),
                    )

        msg = (
            f"✅ <b>Перевод выполнен!</b>\n"
            f"Получатель: <b>{r_row['full_name']}</b> (<code>{rec_id}</code>)\n"
            f"Отправлено: <b>{amt:,.2f} {sym}</b> · Комиссия: <b>{fee:,.2f} {sym}</b>\n"
            f"Зачислено получателю: <b>+{payout:,.2f} {sym}</b>"
        )
        return True, msg, {
            "sender_name": s_row["full_name"],
            "recipient_id": rec_id,
            "payout": payout,
            "symbol": sym,
        }

    # ==================== МАГАЗИН, ПРОПУСК, КЕЙСЫ И ОСКОЛКИ ====================

    async def buy_month_pass_usd(self, user_id: int) -> Tuple[bool, str]:
        pool = await self.get_pool()
        now = time.time()
        async with pool.acquire() as conn:
            async with conn.transaction():
                row = await conn.fetchrow("SELECT usd, pass_until FROM users WHERE user_id = $1 FOR UPDATE", int(user_id))
                if not row:
                    return False, "❌ Профиль не найден."
                usd_bal = float(row["usd"] or 0.0)
                if usd_bal < MONTH_PASS_PRICE_USD:
                    return False, f"❌ Нужно <b>{MONTH_PASS_PRICE_USD:,.0f} $</b> (у вас {usd_bal:,.2f} $)."
                cur_until = float(row["pass_until"] or 0.0)
                base_ts = cur_until if cur_until > now else now
                new_until = base_ts + MONTH_PASS_DURATION_SEC
                await conn.execute(
                    "UPDATE users SET usd = $2, pass_until = $3 WHERE user_id = $1",
                    int(user_id),
                    round(usd_bal - MONTH_PASS_PRICE_USD, 2),
                    new_until,
                )
        until_str = datetime.fromtimestamp(new_until, tz=timezone.utc).strftime("%d.%m.%Y %H:%M UTC")
        return True, f"🎟 <b>Месячный пропуск активирован!</b> Действует до <b>{until_str}</b>."

    async def buy_mythic_item_usd(self, user_id: int, job_id: str) -> Tuple[bool, str]:
        m_cfg = SHOP_CRAFT_ITEMS.get(job_id)
        if not m_cfg:
            return False, "❌ Мифический предмет не найден."
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                row = await conn.fetchrow("SELECT usd, inventory_json FROM users WHERE user_id = $1 FOR UPDATE", int(user_id))
                if not row:
                    return False, "❌ Профиль не найден."
                usd_bal = float(row["usd"] or 0.0)
                if usd_bal < MYTHIC_SHOP_PRICE_USD:
                    return False, f"❌ Нужно <b>{MYTHIC_SHOP_PRICE_USD:,.0f} $</b> (у вас {usd_bal:,.2f} $)."
                inv = _parse_json_dict(row["inventory_json"])
                iid = m_cfg["item_id"]
                inv[iid] = int(inv.get(iid, 0)) + 1
                await conn.execute(
                    "UPDATE users SET usd = $2, inventory_json = $3 WHERE user_id = $1",
                    int(user_id),
                    round(usd_bal - MYTHIC_SHOP_PRICE_USD, 2),
                    json.dumps(inv, ensure_ascii=False),
                )
        return True, f"✨ Вы приобрели <b>{m_cfg['name']}</b> [<b>Мифический</b>] за <b>{MYTHIC_SHOP_PRICE_USD:,.0f} $</b>!"

    async def buy_shop_item(self, user_id: int, item_id: str, qty: int = 1) -> Tuple[bool, str]:
        cfg = SHOP_ITEMS.get(item_id)
        if not cfg or qty <= 0:
            return False, "❌ Товар не найден."

        curr = str(cfg.get("currency") or "RUB")
        unit_price = float(cfg.get("price") or 0.0)
        total_price = round(unit_price * qty, 2)

        pool = await self.get_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                row = await conn.fetchrow("SELECT * FROM users WHERE user_id = $1 FOR UPDATE", int(user_id))
                if not row:
                    return False, "❌ Профиль не найден."

                rub_bal = float(row["rub"] or 0.0)
                usd_bal = float(row["usd"] or 0.0)

                if curr == "USD" or curr == "case_usd_only":
                    if usd_bal < total_price:
                        return False, f"❌ Недостаточно долларов ($). Нужно <b>{total_price:,.2f} $</b>."
                    usd_bal = round(usd_bal - total_price, 2)
                else:
                    if rub_bal < total_price:
                        return False, f"❌ Недостаточно рублей. Нужно <b>{total_price:,.2f} ₽</b>."
                    rub_bal = round(rub_bal - total_price, 2)

                cases = _parse_json_dict(row["cases_json"])
                inv = _parse_json_dict(row["inventory_json"])
                energy = int(row["energy"] or 0)
                max_energy = int(row["max_energy"] or 100)
                stamina = int(row["stamina"] or 0)
                max_stamina = int(row["max_stamina"] or 100)
                cd_charges = int(row["cd_boost_charges"] or 0)
                cd_mult = float(row["cd_boost_mult"] or 1.0)

                cat = cfg.get("category")
                if cat == "case":
                    cases[item_id] = int(cases.get(item_id, 0)) + int(qty)
                elif cat == "boost":
                    energy = min(max_energy, energy + int(cfg.get("energy_restore", 0)) * qty)
                    stamina = min(max_stamina, stamina + int(cfg.get("stamina_restore", 0)) * qty)
                elif cat == "cd":
                    cd_charges += int(cfg.get("cd_charges", 1)) * qty
                    cd_mult = min(cd_mult, float(cfg.get("cd_mult", 0.5)))
                elif cat == "pack":
                    for rid, r_q in (cfg.get("res_grant") or {}).items():
                        inv[rid] = int(inv.get(rid, 0)) + int(r_q) * qty

                await conn.execute(
                    """
                    UPDATE users
                    SET rub = $2, usd = $3, cases_json = $4, inventory_json = $5,
                        energy = $6, stamina = $7, cd_boost_charges = $8, cd_boost_mult = $9
                    WHERE user_id = $1
                    """,
                    int(user_id),
                    rub_bal,
                    usd_bal,
                    json.dumps(cases, ensure_ascii=False),
                    json.dumps(inv, ensure_ascii=False),
                    energy,
                    stamina,
                    cd_charges,
                    cd_mult,
                )

        sym = "$" if curr in ("USD", "case_usd_only") else "₽"
        return True, f"✅ Куплено: <b>{cfg['name']}</b> (x{qty}) за <b>{total_price:,.2f} {sym}</b>."

    def _roll_single_case(self, kind: str, pity_count: int) -> Tuple[str, str, str, int]:
        is_pity = (kind in ("auto", "house")) and (pity_count + 1 >= PITY_GUARANTEE_EVERY)
        if kind == "elite":
            tier = "Элита" if random.uniform(0.0, 100.0) < 10.0 else "Средний"
            asset_kind = random.choice(["auto", "house"])
        elif is_pity:
            tier = "Элита" if random.uniform(0.0, 100.0) < 5.0 else "Средний"
            asset_kind = kind
        else:
            r = random.uniform(0.0, 100.0)
            if r < 1.0:
                tier = "Элита"
            elif r < 30.0:
                tier = "Средний"
            else:
                tier = "Обычный"
            asset_kind = kind

        if asset_kind == "auto":
            pool_ids = [cid for cid, c in CARS.items() if c.get("tier") == tier] or list(CARS.keys())
            picked_id = random.choice(pool_ids)
            return "auto", picked_id, CARS[picked_id]["name"], (0 if is_pity else pity_count + 1)
        else:
            pool_ids = [hid for hid, h in HOUSES.items() if h.get("tier") == tier] or list(HOUSES.keys())
            picked_id = random.choice(pool_ids)
            return "house", picked_id, HOUSES[picked_id]["class_name"], (0 if is_pity else pity_count + 1)

    async def open_cases_batch(
        self,
        user_id: int,
        case_id: str,
        qty: int = 1,
        buy_if_missing: bool = True,
    ) -> Tuple[bool, str, List[Dict[str, Any]]]:
        c_cfg = CASES.get(case_id)
        if not c_cfg or qty <= 0:
            return False, "❌ Кейс не найден.", []

        pool = await self.get_pool()
        drops: List[Dict[str, Any]] = []
        bought_extra = 0

        async with pool.acquire() as conn:
            async with conn.transaction():
                row = await conn.fetchrow("SELECT * FROM users WHERE user_id = $1 FOR UPDATE", int(user_id))
                if not row:
                    return False, "❌ Профиль не найден.", []

                cases = _parse_json_dict(row["cases_json"])
                have_cnt = int(cases.get(case_id, 0))
                rub_bal = float(row["rub"] or 0.0)
                usd_bal = float(row["usd"] or 0.0)

                if have_cnt < qty:
                    if not buy_if_missing:
                        return False, f"❌ Недостаточно кейсов ({have_cnt}/{qty}).", []
                    need_buy = qty - have_cnt
                    unit_p = float(c_cfg["price"])
                    cost = round(unit_p * need_buy, 2)
                    if c_cfg["currency"] == "USD":
                        if usd_bal < cost:
                            return False, f"❌ Не хватает {need_buy} шт. кейса ({cost:,.2f} $).", []
                        usd_bal = round(usd_bal - cost, 2)
                    else:
                        if rub_bal < cost:
                            return False, f"❌ Не хватает {need_buy} шт. кейса ({cost:,.2f} ₽).", []
                        rub_bal = round(rub_bal - cost, 2)
                    have_cnt += need_buy
                    bought_extra = need_buy

                cases[case_id] = have_cnt - qty

                cars = _parse_json_list(row["cars_json"])
                houses = _parse_json_dict(row["houses_json"])
                auto_pity = int(row["auto_pity"] or 0)
                house_pity = int(row["house_pity"] or 0)

                for _ in range(qty):
                    pity_in = auto_pity if c_cfg["kind"] == "auto" else house_pity
                    a_kind, a_id, a_name, next_pity = self._roll_single_case(c_cfg["kind"], pity_in)
                    if c_cfg["kind"] == "auto":
                        auto_pity = next_pity
                    elif c_cfg["kind"] == "house":
                        house_pity = next_pity

                    if a_kind == "auto":
                        cars.append(a_id)
                        drops.append({"type": "auto", "id": a_id, "name": a_name})
                    else:
                        houses[a_id] = int(houses.get(a_id, 0)) + 1
                        drops.append({"type": "house", "id": a_id, "name": a_name})

                await conn.execute(
                    """
                    UPDATE users
                    SET rub = $2, usd = $3, cases_json = $4, cars_json = $5, houses_json = $6,
                        auto_pity = $7, house_pity = $8
                    WHERE user_id = $1
                    """,
                    int(user_id),
                    rub_bal,
                    usd_bal,
                    json.dumps(cases, ensure_ascii=False),
                    json.dumps(cars, ensure_ascii=False),
                    json.dumps(houses, ensure_ascii=False),
                    auto_pity,
                    house_pity,
                )

        drop_lines = [f"• {'🚗' if d['type'] == 'auto' else '🏠'} <b>{d['name']}</b>" for d in drops]
        extra_note = f" (докуплено {bought_extra} шт.)" if bought_extra > 0 else ""
        msg = f"📦 <b>Открыто {c_cfg['name']} x{qty}{extra_note}:</b>\n" + "\n".join(drop_lines)
        return True, msg, drops

    async def craft_case_from_shards(self, user_id: int, case_id: str, shards_cost: int) -> Tuple[bool, str]:
        c_cfg = CASES.get(case_id)
        if not c_cfg:
            return False, "❌ Кейс не найден."
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                row = await conn.fetchrow("SELECT case_shards, cases_json FROM users WHERE user_id = $1 FOR UPDATE", int(user_id))
                if not row:
                    return False, "❌ Профиль не найден."
                shards = int(row["case_shards"] or 0)
                if shards < int(shards_cost):
                    return False, f"❌ Нужно <b>{shards_cost}</b> осколков (у вас {shards})."
                cases = _parse_json_dict(row["cases_json"])
                cases[case_id] = int(cases.get(case_id, 0)) + 1
                await conn.execute(
                    "UPDATE users SET case_shards = $2, cases_json = $3 WHERE user_id = $1",
                    int(user_id),
                    shards - int(shards_cost),
                    json.dumps(cases, ensure_ascii=False),
                )
        return True, f"🧩 Собран кейс <b>{c_cfg['emoji']} {c_cfg['name']}</b> за <b>{shards_cost}</b> осколков!"

    async def salvage_craft_to_shards(self, user_id: int, item_id: str, qty: int = 1) -> Tuple[bool, str]:
        cat = get_all_items_catalog().get(item_id)
        if not cat or cat.get("kind") != "craft":
            return False, "❌ Этот предмет нельзя разобрать в осколки."
        rar = str(cat.get("rarity") or "Обычный")
        per_one = CRAFT_SALVAGE_SHARDS.get(rar, 5)
        total_shards = per_one * int(qty)

        ok, err = await self.take_item(user_id, item_id, int(qty))
        if not ok:
            return False, err

        pool = await self.get_pool()
        async with pool.acquire() as conn:
            await conn.execute(
                "UPDATE users SET case_shards = case_shards + $2 WHERE user_id = $1",
                int(user_id),
                total_shards,
            )
        return True, f"🧩 Разобрано <b>{cat['name']}</b> (x{qty}) -> <b>+{total_shards} осколков</b>."

    # ==================== ГАРАЖ И НЕДВИЖИМОСТЬ ====================

    async def upgrade_car(self, user_id: int, car_id: str) -> Tuple[bool, str]:
        cfg = CARS.get(car_id)
        if not cfg:
            return False, "❌ Авто не найдено."
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                row = await conn.fetchrow("SELECT rub, cars_json, asset_upgrades_json FROM users WHERE user_id = $1 FOR UPDATE", int(user_id))
                if not row:
                    return False, "❌ Профиль не найден."
                cars = _parse_json_list(row["cars_json"])
                if car_id not in cars:
                    return False, "❌ У вас нет такого авто."
                upgrades = _parse_json_dict(row["asset_upgrades_json"])
                cur_lvl = int(upgrades.get(car_id, 1))
                if cur_lvl >= MAX_ASSET_UPGRADE_LEVEL:
                    return False, "❌ Достигнут максимальный уровень тюнинга."
                cost = round(float(cfg["price_rub"]) * 0.35 * cur_lvl, 2)
                rub_bal = float(row["rub"] or 0.0)
                if rub_bal < cost:
                    return False, f"❌ Нужно <b>{cost:,.0f} ₽</b> для тюнинга."
                upgrades[car_id] = cur_lvl + 1
                await conn.execute(
                    "UPDATE users SET rub = $2, asset_upgrades_json = $3 WHERE user_id = $1",
                    int(user_id),
                    round(rub_bal - cost, 2),
                    json.dumps(upgrades, ensure_ascii=False),
                )
        return True, f"🔧 <b>{cfg['name']}</b> прокачан до <b>{cur_lvl + 1} ур.</b>!"

    async def salvage_duplicate_car(self, user_id: int, car_id: str, mode: str = "rub") -> Tuple[bool, str]:
        cfg = CARS.get(car_id)
        if not cfg:
            return False, "❌ Авто не найдено."
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                row = await conn.fetchrow("SELECT rub, case_shards, cars_json FROM users WHERE user_id = $1 FOR UPDATE", int(user_id))
                if not row:
                    return False, "❌ Профиль не найден."
                cars = _parse_json_list(row["cars_json"])
                if cars.count(car_id) < 2:
                    return False, "❌ Разобрать можно только дубликат (нужно минимум 2 шт.)."
                cars.remove(car_id)
                if mode == "shards":
                    sh_add = int(cfg["shards"])
                    await conn.execute(
                        "UPDATE users SET cars_json = $2, case_shards = case_shards + $3 WHERE user_id = $1",
                        int(user_id),
                        json.dumps(cars, ensure_ascii=False),
                        sh_add,
                    )
                    return True, f"🧩 Дубликат <b>{cfg['name']}</b> разобран на <b>+{sh_add} осколков</b>!"
                else:
                    rub_add = round(float(cfg["salvage_rub"]), 2)
                    await conn.execute(
                        "UPDATE users SET cars_json = $2, rub = rub + $3, earned_rub = earned_rub + $3 WHERE user_id = $1",
                        int(user_id),
                        json.dumps(cars, ensure_ascii=False),
                        rub_add,
                    )
                    return True, f"♻️ Дубликат <b>{cfg['name']}</b> разобран на <b>+{rub_add:,.0f} ₽</b>!"

    async def upgrade_house(self, user_id: int, house_id: str) -> Tuple[bool, str]:
        cfg = HOUSES.get(house_id)
        if not cfg:
            return False, "❌ Недвижимость не найдена."
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                row = await conn.fetchrow("SELECT rub, houses_json, asset_upgrades_json FROM users WHERE user_id = $1 FOR UPDATE", int(user_id))
                if not row:
                    return False, "❌ Профиль не найден."
                houses = _parse_json_dict(row["houses_json"])
                if int(houses.get(house_id, 0)) <= 0:
                    return False, "❌ У вас нет этой недвижимости."
                upgrades = _parse_json_dict(row["asset_upgrades_json"])
                cur_lvl = int(upgrades.get(house_id, 1))
                if cur_lvl >= MAX_ASSET_UPGRADE_LEVEL:
                    return False, "❌ Достигнут максимальный уровень улучшения."
                cost = round(float(cfg["price_rub"]) * 0.35 * cur_lvl, 2)
                rub_bal = float(row["rub"] or 0.0)
                if rub_bal < cost:
                    return False, f"❌ Нужно <b>{cost:,.0f} ₽</b> для улучшения."
                upgrades[house_id] = cur_lvl + 1
                await conn.execute(
                    "UPDATE users SET rub = $2, asset_upgrades_json = $3 WHERE user_id = $1",
                    int(user_id),
                    round(rub_bal - cost, 2),
                    json.dumps(upgrades, ensure_ascii=False),
                )
        return True, f"🔧 <b>{cfg['class_name']}</b> улучшен до <b>{cur_lvl + 1} ур.</b>!"

    async def salvage_duplicate_house(self, user_id: int, house_id: str, mode: str = "rub") -> Tuple[bool, str]:
        cfg = HOUSES.get(house_id)
        if not cfg:
            return False, "❌ Недвижимость не найдена."
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                row = await conn.fetchrow("SELECT rub, case_shards, houses_json FROM users WHERE user_id = $1 FOR UPDATE", int(user_id))
                if not row:
                    return False, "❌ Профиль не найден."
                houses = _parse_json_dict(row["houses_json"])
                cnt = int(houses.get(house_id, 0))
                if cnt < 2:
                    return False, "❌ Разобрать можно только дубликат (нужно минимум 2 шт.)."
                houses[house_id] = cnt - 1
                if mode == "shards":
                    sh_add = int(cfg["shards"])
                    await conn.execute(
                        "UPDATE users SET houses_json = $2, case_shards = case_shards + $3 WHERE user_id = $1",
                        int(user_id),
                        json.dumps(houses, ensure_ascii=False),
                        sh_add,
                    )
                    return True, f"🧩 Дубликат <b>{cfg['class_name']}</b> разобран на <b>+{sh_add} осколков</b>!"
                else:
                    rub_add = round(float(cfg["salvage_rub"]), 2)
                    await conn.execute(
                        "UPDATE users SET houses_json = $2, rub = rub + $3, earned_rub = earned_rub + $3 WHERE user_id = $1",
                        int(user_id),
                        json.dumps(houses, ensure_ascii=False),
                        rub_add,
                    )
                    return True, f"♻️ Дубликат <b>{cfg['class_name']}</b> разобран на <b>+{rub_add:,.0f} ₽</b>!"

    # ==================== БОНУСЫ РАБОТ И СМЕНЫ ====================

    async def get_active_rental_for_job(self, user_id: int, job_id: str) -> Optional[Dict[str, Any]]:
        now = time.time()
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            rows = await conn.fetch(
                "SELECT * FROM rentals WHERE status = 'active' AND renter_id = $1 AND ends_at > $2",
                int(user_id),
                now,
            )
        for r in rows:
            parsed = parse_job_craft_id(str(r["item_id"]))
            if parsed and parsed[0] == job_id:
                return dict(r)
        return None

    def get_work_bonuses_breakdown(self, user: Dict[str, Any], job_id: str, rental_rarity: Optional[str] = None) -> Dict[str, Any]:
        pay_bonus_pct = 0.0
        cd_reduction_pct = 0.0
        zero_cd = False

        if user.get("has_pass"):
            pay_bonus_pct += 25.0
            cd_reduction_pct += 10.0

        upgrades = user.get("asset_upgrades") or {}
        for cid in (user.get("cars") or []):
            c_cfg = CARS.get(cid)
            if c_cfg:
                u_lvl = int(upgrades.get(cid, 1))
                pay_bonus_pct += float(c_cfg.get("work_bonus_pct", 0.0)) + (u_lvl - 1) * 3.0

        for hid, q in (user.get("houses") or {}).items():
            cnt = int(q or 0)
            h_cfg = HOUSES.get(hid)
            if cnt > 0 and h_cfg:
                u_lvl = int(upgrades.get(hid, 1))
                pay_bonus_pct += cnt * (float(h_cfg.get("work_bonus_pct", 0.0)) + (u_lvl - 1) * 3.0)

        biz_lvls = user.get("biz_levels") or {}
        for bid, q in (user.get("businesses") or {}).items():
            cnt = int(q or 0)
            b_cfg = BUSINESSES.get(bid)
            if cnt > 0 and b_cfg and not b_cfg.get("limited"):
                b_lvl = int(biz_lvls.get(bid, 1))
                pay_bonus_pct += cnt * float(b_cfg.get("pay_bonus_pct", 0.0)) * (1.0 + 0.15 * (b_lvl - 1))

        inv = user.get("inventory") or {}
        best_rar_idx = -1
        for iid, q in inv.items():
            if int(q or 0) <= 0:
                continue
            parsed = parse_job_craft_id(iid)
            if parsed and parsed[0] == job_id:
                r_idx = RARITIES_ORDER.index(parsed[1])
                if r_idx > best_rar_idx:
                    best_rar_idx = r_idx

        if rental_rarity and rental_rarity in RARITIES_ORDER:
            r_idx = RARITIES_ORDER.index(rental_rarity)
            if r_idx > best_rar_idx:
                best_rar_idx = r_idx

        if best_rar_idx >= 0:
            rar_name = RARITIES_ORDER[best_rar_idx]
            eff = RARITY_EFFECTS[rar_name]
            pay_bonus_pct += float(eff["pay_bonus_pct"])
            if rar_name == "Мифический":
                zero_cd = True
                cd_reduction_pct = 100.0
            else:
                cd_reduction_pct += float(eff["cd_reduction_pct"])

        cd_reduction_pct = min(90.0 if not zero_cd else 100.0, cd_reduction_pct)
        cd_mult = 0.0 if zero_cd else max(0.1, round(1.0 - cd_reduction_pct / 100.0, 4))

        charges = int(user.get("cd_boost_charges") or 0)
        boost_mult = float(user.get("cd_boost_mult") or 1.0)
        if charges > 0 and not zero_cd:
            cd_mult = round(cd_mult * boost_mult, 4)

        pay_mult = round(1.0 + pay_bonus_pct / 100.0, 4)
        return {
            "pay_bonus_pct": round(pay_bonus_pct, 2),
            "pay_mult": pay_mult,
            "cd_reduction_pct": round(cd_reduction_pct, 2),
            "effective_cd_mult": cd_mult,
            "zero_cd": zero_cd,
        }

    async def start_job_process(self, user_id: int, job_id: str) -> Tuple[bool, str, float, Optional[str]]:
        j = JOBS.get(job_id)
        if not j:
            return False, "❌ Профессия не найдена.", 0.0, None

        rental = await self.get_active_rental_for_job(user_id, job_id)
        rental_rar = None
        if rental:
            parsed = parse_job_craft_id(str(rental["item_id"]))
            if parsed:
                rental_rar = parsed[1]

        pool = await self.get_pool()
        now = time.time()
        async with pool.acquire() as conn:
            async with conn.transaction():
                row = await conn.fetchrow("SELECT * FROM users WHERE user_id = $1 FOR UPDATE", int(user_id))
                if not row:
                    return False, "❌ Профиль не найден.", 0.0, None

                user_d = self._hydrate_user(row)
                if int(user_d["level"]) < int(j["req_level"]):
                    return False, f"❌ Нужен {j['req_level']} уровень.", 0.0, None

                active_jid = str(user_d.get("active_job_id") or "")
                active_ends = float(user_d.get("active_job_ends_at") or 0.0)
                if active_jid and active_ends > now:
                    return False, f"⏳ У вас уже идёт смена ({active_jid}). Дождитесь завершения.", 0.0, None

                cost = int(j["energy"])
                if j.get("tier") == "basic":
                    if int(user_d["energy"]) < cost:
                        return False, f"❌ Недостаточно ⚡️ энергии ({user_d['energy']}/{cost}).", 0.0, None
                    new_energy = int(user_d["energy"]) - cost
                    new_stamina = int(user_d["stamina"])
                else:
                    if int(user_d["stamina"]) < cost:
                        return False, f"❌ Недостаточно 💧 выносливости ({user_d['stamina']}/{cost}).", 0.0, None
                    new_energy = int(user_d["energy"])
                    new_stamina = int(user_d["stamina"]) - cost

                b = self.get_work_bonuses_breakdown(user_d, job_id, rental_rarity=rental_rar)
                duration = 0.0 if b["zero_cd"] else max(0.0, round(float(j["duration_sec"]) * float(b["effective_cd_mult"]), 2))

                cd_charges = int(user_d.get("cd_boost_charges") or 0)
                if cd_charges > 0 and not b["zero_cd"]:
                    cd_charges -= 1

                if duration <= 0.0:
                    await conn.execute(
                        "UPDATE users SET energy = $2, stamina = $3, cd_boost_charges = $4 WHERE user_id = $1",
                        int(user_id),
                        new_energy,
                        new_stamina,
                        cd_charges,
                    )
                else:
                    await conn.execute(
                        """
                        UPDATE users
                        SET energy = $2, stamina = $3, cd_boost_charges = $4,
                            active_job_id = $5, active_job_started_at = $6, active_job_ends_at = $7
                        WHERE user_id = $1
                        """,
                        int(user_id),
                        new_energy,
                        new_stamina,
                        cd_charges,
                        job_id,
                        now,
                        now + duration,
                    )

        if duration <= 0.0:
            _, res_text = await self.complete_job_process(user_id, job_id, rental_rarity=rental_rar)
            return True, "Мгновенно", 0.0, res_text

        return True, "Запущено", duration, None

    async def complete_job_process(self, user_id: int, job_id: str, rental_rarity: Optional[str] = None) -> Tuple[bool, str]:
        j = JOBS.get(job_id)
        if not j:
            return False, "❌ Работа не найдена."

        if rental_rarity is None:
            rental = await self.get_active_rental_for_job(user_id, job_id)
            if rental:
                parsed = parse_job_craft_id(str(rental["item_id"]))
                if parsed:
                    rental_rarity = parsed[1]

        pool = await self.get_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                row = await conn.fetchrow("SELECT * FROM users WHERE user_id = $1 FOR UPDATE", int(user_id))
                if not row:
                    return False, "❌ Профиль не найден."

                user_d = self._hydrate_user(row)
                b = self.get_work_bonuses_breakdown(user_d, job_id, rental_rarity=rental_rar)

                success = random.uniform(0.0, 100.0) <= float(j["success_chance"])
                rub_bal = float(user_d["rub"] or 0.0)
                usd_bal = float(user_d["usd"] or 0.0)
                earned_bal = float(user_d["earned_rub"] or 0.0)
                xp_val = int(user_d["xp"] or 0)
                lvl_val = int(user_d["level"] or 1)
                inv = dict(user_d["inventory"])

                pay_final = 0.0
                usd_found = 0.0
                dropped_res_name: Optional[str] = None

                if success:
                    base_pay = random.uniform(float(j["pay_min"]), float(j["pay_max"]))
                    pay_final = round(base_pay * float(b["pay_mult"]), 2)
                    rub_bal = round(rub_bal + pay_final, 2)
                    earned_bal = round(earned_bal + pay_final, 2)
                    xp_val += int(j["xp_gain"])
                    lvl_val = max(lvl_val, _compute_level_from_xp(xp_val))

                    drop_res = j.get("drop_res")
                    drop_chance = float(j.get("drop_chance") or 0.0)
                    if drop_res in RESOURCES and random.uniform(0.0, 100.0) <= drop_chance:
                        inv[drop_res] = int(inv.get(drop_res, 0)) + 1
                        dropped_res_name = RESOURCES[drop_res]["name"]

                    if job_id == "hacker" and random.uniform(0.0, 100.0) <= HACKER_USD_CHANCE_PCT:
                        usd_found = round(random.uniform(HACKER_USD_MIN, HACKER_USD_MAX), 2)
                        usd_bal = round(usd_bal + usd_found, 2)
                else:
                    xp_val += max(5, int(j["xp_gain"]) // 4)
                    lvl_val = max(lvl_val, _compute_level_from_xp(xp_val))

                await conn.execute(
                    """
                    UPDATE users
                    SET rub = $2, usd = $3, earned_rub = $4, xp = $5, level = $6,
                        inventory_json = $7, active_job_id = '', active_job_started_at = 0.0, active_job_ends_at = 0.0
                    WHERE user_id = $1
                    """,
                    int(user_id),
                    rub_bal,
                    usd_bal,
                    earned_bal,
                    xp_val,
                    lvl_val,
                    json.dumps(inv, ensure_ascii=False),
                )

        if not success:
            return True, f"⚠️ <b>Смена не удалась ({j['emoji']} {j['name']})</b> — заказ сорвался, но вы получили немного опыта."

        lines = [
            f"✅ <b>Смена завершена — {j['emoji']} {j['name']}</b>",
            f"💵 Оплата: <b>+{pay_final:,.2f} ₽</b> (бонус +{b['pay_bonus_pct']:g}%)",
            f"✨ Опыт: <b>+{int(j['xp_gain'])} XP</b> (уровень: <b>{lvl_val}</b>)",
        ]
        if dropped_res_name:
            lines.append(f"🎁 Найден ресурс: <b>{dropped_res_name}</b> (+1)")
        if usd_found > 0:
            lines.append(f"💻 Удачный взлом! Найдено: <b>+{usd_found:,.2f} $</b>")
        return True, "\n".join(lines)

    # ==================== БИЗНЕСЫ, 14-ДНЕВНЫЙ ЦИКЛ И БАНК ====================

    async def get_biz_treasury(self, biz_id: str) -> float:
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            row = await conn.fetchrow("SELECT treasury_rub FROM limited_businesses WHERE biz_id = $1", biz_id)
        return float(row["treasury_rub"] or 0.0) if row else 0.0

    async def add_biz_treasury(self, biz_id: str, amount_rub: float) -> None:
        if amount_rub <= 0:
            return
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            await conn.execute(
                "UPDATE limited_businesses SET treasury_rub = treasury_rub + $2 WHERE biz_id = $1",
                biz_id,
                round(float(amount_rub), 2),
            )

    async def get_limited_businesses_overview(self) -> List[Dict[str, Any]]:
        pool = await self.get_pool()
        now = time.time()
        async with pool.acquire() as conn:
            rows = await conn.fetch("SELECT * FROM limited_businesses ORDER BY biz_id")
        by_id = {r["biz_id"]: dict(r) for r in rows}
        out: List[Dict[str, Any]] = []
        for bid in LIMITED_BIZ_IDS:
            b_cfg = BUSINESSES[bid]
            db_row = by_id.get(bid) or {}
            owned_since = float(db_row.get("owned_since") or 0.0)
            cycle_left = max(0.0, (owned_since + LIMITED_BIZ_CYCLE_SEC) - now) if (db_row.get("owner_id") and owned_since > 0) else 0.0
            out.append(
                {
                    "biz_id": bid,
                    "name": b_cfg["name"],
                    "emoji": b_cfg["emoji"],
                    "price_rub": float(b_cfg["price_rub"]),
                    "owner_id": db_row.get("owner_id"),
                    "owner_name": db_row.get("owner_name") or "",
                    "level": int(db_row.get("level") or 1),
                    "treasury_rub": float(db_row.get("treasury_rub") or 0.0),
                    "cycle_left_sec": cycle_left,
                }
            )
        return out

    async def buy_business(self, user_id: int, biz_id: str) -> Tuple[bool, str]:
        b_cfg = BUSINESSES.get(biz_id)
        if not b_cfg:
            return False, "❌ Бизнес не найден."
        if b_cfg.get("limited"):
            return False, "❌ Лимитированные бизнесы разыгрываются через <b>Аукцион</b>."

        price = float(b_cfg["price_rub"])
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                row = await conn.fetchrow("SELECT rub, businesses_json, biz_levels_json FROM users WHERE user_id = $1 FOR UPDATE", int(user_id))
                if not row:
                    return False, "❌ Профиль не найден."
                rub_bal = float(row["rub"] or 0.0)
                if rub_bal < price:
                    return False, f"❌ Нужно <b>{price:,.0f} ₽</b>."
                owned = _parse_json_dict(row["businesses_json"])
                lvls = _parse_json_dict(row["biz_levels_json"])
                cur_cnt = int(owned.get(biz_id, 0))
                if cur_cnt >= MAX_REGULAR_BIZ_PER_USER:
                    return False, f"❌ Максимум {MAX_REGULAR_BIZ_PER_USER} шт. этого бизнеса на аккаунт."
                owned[biz_id] = cur_cnt + 1
                lvls.setdefault(biz_id, 1)
                await conn.execute(
                    "UPDATE users SET rub = $2, businesses_json = $3, biz_levels_json = $4 WHERE user_id = $1",
                    int(user_id),
                    round(rub_bal - price, 2),
                    json.dumps(owned, ensure_ascii=False),
                    json.dumps(lvls, ensure_ascii=False),
                )
        return True, f"🏢 Приобретён бизнес <b>{b_cfg['emoji']} {b_cfg['name']}</b> за <b>{price:,.0f} ₽</b>!"

    async def upgrade_business(self, user_id: int, biz_id: str) -> Tuple[bool, str]:
        b_cfg = BUSINESSES.get(biz_id)
        if not b_cfg:
            return False, "❌ Бизнес не найден."
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                row = await conn.fetchrow("SELECT rub, businesses_json, biz_levels_json FROM users WHERE user_id = $1 FOR UPDATE", int(user_id))
                if not row:
                    return False, "❌ Профиль не найден."
                owned = _parse_json_dict(row["businesses_json"])
                if int(owned.get(biz_id, 0)) <= 0:
                    return False, "❌ У вас нет этого бизнеса."
                lvls = _parse_json_dict(row["biz_levels_json"])
                cur_lvl = int(lvls.get(biz_id, 1))
                if cur_lvl >= MAX_BIZ_UPGRADE_LEVEL:
                    return False, "❌ Достигнут максимальный уровень бизнеса (5)."
                cost = round(float(b_cfg["price_rub"]) * 0.4 * cur_lvl, 2)
                rub_bal = float(row["rub"] or 0.0)
                if rub_bal < cost:
                    return False, f"❌ Нужно <b>{cost:,.0f} ₽</b> для прокачки."
                lvls[biz_id] = cur_lvl + 1
                await conn.execute(
                    "UPDATE users SET rub = $2, biz_levels_json = $3 WHERE user_id = $1",
                    int(user_id),
                    round(rub_bal - cost, 2),
                    json.dumps(lvls, ensure_ascii=False),
                )
                if b_cfg.get("limited"):
                    await conn.execute("UPDATE limited_businesses SET level = $2 WHERE biz_id = $1", biz_id, cur_lvl + 1)
        return True, f"📈 Бизнес <b>{b_cfg['name']}</b> прокачан до <b>{cur_lvl + 1} ур.</b>!"

    async def claim_biz_treasury(self, user_id: int, biz_id: str) -> Tuple[bool, str]:
        b_cfg = BUSINESSES.get(biz_id)
        if not b_cfg or not b_cfg.get("limited"):
            return False, "❌ Казна доступна только для лимитированных бизнесов."
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                lb = await conn.fetchrow("SELECT owner_id, treasury_rub FROM limited_businesses WHERE biz_id = $1 FOR UPDATE", biz_id)
                if not lb or int(lb["owner_id"] or 0) != int(user_id):
                    return False, "❌ Вы не являетесь владельцем этого бизнеса."
                amt = round(float(lb["treasury_rub"] or 0.0), 2)
                if amt <= 0:
                    return False, "ℹ️ Казна бизнеса пока пуста."
                await conn.execute("UPDATE limited_businesses SET treasury_rub = 0.0 WHERE biz_id = $1", biz_id)
                await conn.execute(
                    "UPDATE users SET rub = rub + $2, earned_rub = earned_rub + $2 WHERE user_id = $1",
                    int(user_id),
                    amt,
                )
        return True, f"💰 Собрана казна <b>{b_cfg['name']}</b>: <b>+{amt:,.2f} ₽</b>!"

    async def process_daily_bank_treasury(self) -> List[Dict[str, Any]]:
        now = time.time()
        notifications: List[Dict[str, Any]] = []
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                rows = await conn.fetch("SELECT * FROM limited_businesses FOR UPDATE")
                for lb in rows:
                    bid = lb["biz_id"]
                    b_cfg = BUSINESSES.get(bid)
                    if not b_cfg:
                        continue
                    owner_id = lb["owner_id"]
                    last_tick = float(lb["last_tick_ts"] or now)
                    elapsed_h = max(0.0, (now - last_tick) / 3600.0)
                    if owner_id and elapsed_h >= 0.05:
                        lvl = int(lb["level"] or 1)
                        hourly = float(b_cfg.get("hourly_income_rub") or 25000.0) * (1.0 + 0.25 * (lvl - 1))
                        inc = round(hourly * elapsed_h, 2)
                        await conn.execute(
                            "UPDATE limited_businesses SET treasury_rub = treasury_rub + $2, last_tick_ts = $3 WHERE biz_id = $1",
                            bid,
                            inc,
                            now,
                        )
                    else:
                        await conn.execute("UPDATE limited_businesses SET last_tick_ts = $2 WHERE biz_id = $1", bid, now)

                    owned_since = float(lb["owned_since"] or 0.0)
                    if owner_id and owned_since > 0 and (now - owned_since) >= LIMITED_BIZ_CYCLE_SEC:
                        uid = int(owner_id)
                        last_paid = float(lb["last_purchase_rub"] or b_cfg["price_rub"])
                        refund = round(last_paid * LIMITED_BIZ_REFUND_RATE, 2)
                        treasury_left = round(float(lb["treasury_rub"] or 0.0), 2)

                        u_row = await conn.fetchrow("SELECT businesses_json, biz_levels_json FROM users WHERE user_id = $1 FOR UPDATE", uid)
                        if u_row:
                            owned = _parse_json_dict(u_row["businesses_json"])
                            lvls = _parse_json_dict(u_row["biz_levels_json"])
                            owned.pop(bid, None)
                            lvls.pop(bid, None)
                            await conn.execute(
                                "UPDATE users SET rub = rub + $2, earned_rub = earned_rub + $3, businesses_json = $4, biz_levels_json = $5 WHERE user_id = $1",
                                uid,
                                round(refund + treasury_left, 2),
                                round(refund + treasury_left, 2),
                                json.dumps(owned, ensure_ascii=False),
                                json.dumps(lvls, ensure_ascii=False),
                            )

                        await conn.execute(
                            """
                            INSERT INTO limited_biz_bans (user_id, biz_id, banned_until)
                            VALUES ($1, $2, $3)
                            ON CONFLICT (user_id, biz_id) DO UPDATE SET banned_until = EXCLUDED.banned_until
                            """,
                            uid,
                            bid,
                            now + LIMITED_BIZ_COOLDOWN_SEC,
                        )

                        await conn.execute(
                            """
                            UPDATE limited_businesses
                            SET owner_id = NULL, owner_name = '', level = 1, treasury_rub = 0.0,
                                owned_since = 0.0, last_tick_ts = $2
                            WHERE biz_id = $1
                            """,
                            bid,
                            now,
                        )

                        existing_auc = await conn.fetchrow(
                            "SELECT auction_id FROM auctions WHERE item_type = 'biz' AND item_id = $1 AND status = 'active'",
                            bid,
                        )
                        if not existing_auc:
                            start_price = float(b_cfg["price_rub"])
                            await conn.execute(
                                """
                                INSERT INTO auctions (
                                    seller_id, item_type, item_id, item_name, currency,
                                    min_price, current_bid, highest_bidder_id, status, created_at, ends_at
                                ) VALUES (NULL, 'biz', $1, $2, 'RUB', $3, 0.0, NULL, 'active', $4, $5)
                                """,
                                bid,
                                f"{b_cfg['emoji']} {b_cfg['name']}",
                                start_price,
                                now,
                                now + AUCTION_DURATION_SEC,
                            )

                        notifications.append(
                            {
                                "user_id": uid,
                                "text": (
                                    f"⏳ <b>Завершился 14-дневный цикл бизнеса {b_cfg['emoji']} {b_cfg['name']}!</b>\n"
                                    f"• Возврат 50% ставки: <b>+{refund:,.0f} ₽</b>\n"
                                    f"• Остаток казны: <b>+{treasury_left:,.0f} ₽</b>\n"
                                    f"• Бизнес выставлен на аукцион, а для вас действует антимонопольный запрет на этот бизнес на <b>21 день</b>."
                                ),
                            }
                        )
        return notifications

    async def accrue_bank_interest(self, user_id: int) -> Tuple[bool, float]:
        pool = await self.get_pool()
        now = time.time()
        added_total = 0.0
        async with pool.acquire() as conn:
            async with conn.transaction():
                row = await conn.fetchrow("SELECT bank_rub, last_bank_ts, pass_until FROM users WHERE user_id = $1 FOR UPDATE", int(user_id))
                if not row:
                    return False, 0.0
                bank_bal = float(row["bank_rub"] or 0.0)
                last_ts = float(row["last_bank_ts"] or now)
                if bank_bal <= 0 or last_ts <= 0 or (now - last_ts) < BANK_PERIOD_SEC:
                    return True, 0.0
                periods = int((now - last_ts) // BANK_PERIOD_SEC)
                has_pass = float(row["pass_until"] or 0.0) > now
                rate = BANK_INTEREST_RATE * (1.15 if has_pass else 1.0)
                cur = bank_bal
                for _ in range(periods):
                    inc = round(cur * rate, 2)
                    cur = round(cur + inc, 2)
                    added_total = round(added_total + inc, 2)
                new_last_ts = last_ts + periods * BANK_PERIOD_SEC
                await conn.execute(
                    "UPDATE users SET bank_rub = $2, earned_rub = earned_rub + $3, last_bank_ts = $4 WHERE user_id = $1",
                    int(user_id),
                    cur,
                    added_total,
                    new_last_ts,
                )
        return True, added_total

    # ==================== МАРКЕТ И АРЕНДА ====================

    async def add_market_listing(self, seller_id: int, category: str, item_id: str, qty: int, price_rub: float) -> Tuple[bool, str]:
        if qty <= 0 or price_rub <= 0:
            return False, "❌ Укажите положительное количество и цену."
        pool = await self.get_pool()
        now = time.time()
        item_name = ""

        async with pool.acquire() as conn:
            async with conn.transaction():
                cnt_row = await conn.fetchrow("SELECT COUNT(*) AS c FROM market_listings WHERE seller_id = $1", int(seller_id))
                if int(cnt_row["c"] or 0) >= MARKET_MAX_LOTS:
                    return False, f"❌ Максимум {MARKET_MAX_LOTS} активных лотов на маркете."

                row = await conn.fetchrow("SELECT inventory_json, cars_json, houses_json FROM users WHERE user_id = $1 FOR UPDATE", int(seller_id))
                if not row:
                    return False, "❌ Профиль не найден."

                if category == "inv":
                    inv = _parse_json_dict(row["inventory_json"])
                    have = int(inv.get(item_id, 0))
                    if have < qty:
                        return False, "❌ Недостаточно предметов в инвентаре."
                    rem = have - qty
                    if rem <= 0:
                        inv.pop(item_id, None)
                    else:
                        inv[item_id] = rem
                    cat = get_all_items_catalog().get(item_id)
                    item_name = cat["name"] if cat else item_id
                    await conn.execute("UPDATE users SET inventory_json = $2 WHERE user_id = $1", int(seller_id), json.dumps(inv, ensure_ascii=False))
                elif category == "car":
                    cars = _parse_json_list(row["cars_json"])
                    if item_id not in cars or item_id not in CARS:
                        return False, "❌ Машина не найдена в гараже."
                    cars.remove(item_id)
                    qty = 1
                    item_name = CARS[item_id]["name"]
                    await conn.execute("UPDATE users SET cars_json = $2 WHERE user_id = $1", int(seller_id), json.dumps(cars, ensure_ascii=False))
                elif category == "house":
                    houses = _parse_json_dict(row["houses_json"])
                    have = int(houses.get(item_id, 0))
                    if have < qty or item_id not in HOUSES:
                        return False, "❌ Недостаточно недвижимости."
                    rem = have - qty
                    if rem <= 0:
                        houses.pop(item_id, None)
                    else:
                        houses[item_id] = rem
                    item_name = HOUSES[item_id]["class_name"]
                    await conn.execute("UPDATE users SET houses_json = $2 WHERE user_id = $1", int(seller_id), json.dumps(houses, ensure_ascii=False))
                else:
                    return False, "❌ Неизвестная категория лота."

                rec = await conn.fetchrow(
                    """
                    INSERT INTO market_listings (seller_id, category, item_id, item_name, qty, price_rub, created_at)
                    VALUES ($1, $2, $3, $4, $5, $6, $7)
                    RETURNING listing_id
                    """,
                    int(seller_id),
                    category,
                    item_id,
                    item_name,
                    int(qty),
                    round(float(price_rub), 2),
                    now,
                )

        return True, f"✅ Лот <b>#{rec['listing_id']}</b> ({item_name} x{qty}) выставлен за <b>{price_rub:,.0f} ₽</b>!"

    async def buy_market_listing(self, buyer_id: int, listing_id: int) -> Tuple[bool, str]:
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                lot = await conn.fetchrow("SELECT * FROM market_listings WHERE listing_id = $1 FOR UPDATE", int(listing_id))
                if not lot:
                    return False, "❌ Лот не найден или уже продан."
                seller_id = int(lot["seller_id"])
                if seller_id == int(buyer_id):
                    return False, "❌ Нельзя купить собственный лот."

                price = round(float(lot["price_rub"]), 2)
                b_row = await conn.fetchrow("SELECT rub, inventory_json, cars_json, houses_json FROM users WHERE user_id = $1 FOR UPDATE", int(buyer_id))
                if not b_row:
                    return False, "❌ Профиль покупателя не найден."
                buyer_rub = float(b_row["rub"] or 0.0)
                if buyer_rub < price:
                    return False, f"❌ Нужно <b>{price:,.0f} ₽</b>."

                fee = round(price * MARKET_FEE_RATE, 2)
                seller_payout = round(price - fee, 2)

                cat_kind = str(lot["category"])
                item_id = str(lot["item_id"])
                qty = int(lot["qty"] or 1)

                if cat_kind == "inv":
                    inv = _parse_json_dict(b_row["inventory_json"])
                    inv[item_id] = int(inv.get(item_id, 0)) + qty
                    await conn.execute(
                        "UPDATE users SET rub = $2, inventory_json = $3 WHERE user_id = $1",
                        int(buyer_id),
                        round(buyer_rub - price, 2),
                        json.dumps(inv, ensure_ascii=False),
                    )
                elif cat_kind == "car":
                    cars = _parse_json_list(b_row["cars_json"])
                    cars.append(item_id)
                    await conn.execute(
                        "UPDATE users SET rub = $2, cars_json = $3 WHERE user_id = $1",
                        int(buyer_id),
                        round(buyer_rub - price, 2),
                        json.dumps(cars, ensure_ascii=False),
                    )
                elif cat_kind == "house":
                    houses = _parse_json_dict(b_row["houses_json"])
                    houses[item_id] = int(houses.get(item_id, 0)) + qty
                    await conn.execute(
                        "UPDATE users SET rub = $2, houses_json = $3 WHERE user_id = $1",
                        int(buyer_id),
                        round(buyer_rub - price, 2),
                        json.dumps(houses, ensure_ascii=False),
                    )

                await conn.execute(
                    "UPDATE users SET rub = rub + $2, earned_rub = earned_rub + $2 WHERE user_id = $1",
                    seller_id,
                    seller_payout,
                )
                if fee > 0:
                    await conn.execute("UPDATE limited_businesses SET treasury_rub = treasury_rub + $2 WHERE biz_id = 'biz_market'", fee)

                await conn.execute("DELETE FROM market_listings WHERE listing_id = $1", int(listing_id))

        return True, f"🛍 Куплен лот <b>#{listing_id}</b> ({lot['item_name']} x{qty}) за <b>{price:,.0f} ₽</b>!"

    async def cancel_market_listing(self, seller_id: int, listing_id: int) -> Tuple[bool, str]:
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                lot = await conn.fetchrow("SELECT * FROM market_listings WHERE listing_id = $1 FOR UPDATE", int(listing_id))
                if not lot or int(lot["seller_id"]) != int(seller_id):
                    return False, "❌ Лот не найден или принадлежит другому игроку."

                row = await conn.fetchrow("SELECT inventory_json, cars_json, houses_json FROM users WHERE user_id = $1 FOR UPDATE", int(seller_id))
                if row:
                    cat_kind = str(lot["category"])
                    item_id = str(lot["item_id"])
                    qty = int(lot["qty"] or 1)
                    if cat_kind == "inv":
                        inv = _parse_json_dict(row["inventory_json"])
                        inv[item_id] = int(inv.get(item_id, 0)) + qty
                        await conn.execute("UPDATE users SET inventory_json = $2 WHERE user_id = $1", int(seller_id), json.dumps(inv, ensure_ascii=False))
                    elif cat_kind == "car":
                        cars = _parse_json_list(row["cars_json"])
                        cars.append(item_id)
                        await conn.execute("UPDATE users SET cars_json = $2 WHERE user_id = $1", int(seller_id), json.dumps(cars, ensure_ascii=False))
                    elif cat_kind == "house":
                        houses = _parse_json_dict(row["houses_json"])
                        houses[item_id] = int(houses.get(item_id, 0)) + qty
                        await conn.execute("UPDATE users SET houses_json = $2 WHERE user_id = $1", int(seller_id), json.dumps(houses, ensure_ascii=False))

                await conn.execute("DELETE FROM market_listings WHERE listing_id = $1", int(listing_id))
        return True, f"🗑 Лот <b>#{listing_id}</b> снят с маркета и возвращён вам."

    async def create_rental(self, owner_id: int, item_id: str, price_per_hour_rub: float, duration_hours: int) -> Tuple[bool, str]:
        if price_per_hour_rub <= 0:
            return False, "❌ Цена за час должна быть больше 0."
        if duration_hours < RENTAL_MIN_HOURS or duration_hours > RENTAL_MAX_HOURS:
            return False, f"❌ Срок аренды должен быть от {RENTAL_MIN_HOURS} до {RENTAL_MAX_HOURS} ч."

        cat = get_all_items_catalog().get(item_id)
        if not cat or cat.get("kind") != "craft":
            return False, "❌ В аренду можно сдавать только крафт-предметы."

        ok, err = await self.take_item(owner_id, item_id, 1)
        if not ok:
            return False, err

        pool = await self.get_pool()
        now = time.time()
        async with pool.acquire() as conn:
            rec = await conn.fetchrow(
                """
                INSERT INTO rentals (owner_id, renter_id, item_id, item_name, price_per_hour_rub, duration_hours, status, created_at)
                VALUES ($1, NULL, $2, $3, $4, $5, 'open', $6)
                RETURNING rental_id
                """,
                int(owner_id),
                item_id,
                cat["name"],
                round(float(price_per_hour_rub), 2),
                int(duration_hours),
                now,
            )
        return True, f"🔑 Предложение аренды <b>#{rec['rental_id']}</b> ({cat['name']}) создано на <b>{duration_hours} ч.</b>!"

    async def take_rental(self, renter_id: int, rental_id: int) -> Tuple[bool, str]:
        pool = await self.get_pool()
        now = time.time()
        async with pool.acquire() as conn:
            async with conn.transaction():
                r = await conn.fetchrow("SELECT * FROM rentals WHERE rental_id = $1 FOR UPDATE", int(rental_id))
                if not r or r["status"] != "open":
                    return False, "❌ Предложение аренды недоступно."
                owner_id = int(r["owner_id"])
                if owner_id == int(renter_id):
                    return False, "❌ Нельзя арендовать собственный предмет."

                total_cost = round(float(r["price_per_hour_rub"]) * int(r["duration_hours"]), 2)
                b_row = await conn.fetchrow("SELECT rub FROM users WHERE user_id = $1 FOR UPDATE", int(renter_id))
                if not b_row or float(b_row["rub"] or 0.0) < total_cost:
                    return False, f"❌ Нужно <b>{total_cost:,.0f} ₽</b> для аренды."

                ends_at = now + int(r["duration_hours"]) * 3600
                await conn.execute("UPDATE users SET rub = rub - $2 WHERE user_id = $1", int(renter_id), total_cost)
                await conn.execute("UPDATE users SET rub = rub + $2, earned_rub = earned_rub + $2 WHERE user_id = $1", owner_id, total_cost)
                await conn.execute(
                    "UPDATE rentals SET status = 'active', renter_id = $2, started_at = $3, ends_at = $4 WHERE rental_id = $1",
                    int(rental_id),
                    int(renter_id),
                    now,
                    ends_at,
                )
        return True, f"🔑 Вы арендовали <b>{r['item_name']}</b> на <b>{r['duration_hours']} ч.</b> за <b>{total_cost:,.0f} ₽</b>!"

    async def process_expired_rentals(self) -> None:
        now = time.time()
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                rows = await conn.fetch("SELECT * FROM rentals WHERE status = 'active' AND ends_at <= $1 FOR UPDATE", now)
                for r in rows:
                    owner_id = int(r["owner_id"])
                    item_id = str(r["item_id"])
                    u_row = await conn.fetchrow("SELECT inventory_json FROM users WHERE user_id = $1 FOR UPDATE", owner_id)
                    if u_row:
                        inv = _parse_json_dict(u_row["inventory_json"])
                        inv[item_id] = int(inv.get(item_id, 0)) + 1
                        await conn.execute("UPDATE users SET inventory_json = $2 WHERE user_id = $1", owner_id, json.dumps(inv, ensure_ascii=False))
                    await conn.execute("UPDATE rentals SET status = 'completed' WHERE rental_id = $1", int(r["rental_id"]))

    # ==================== АУКЦИОН ====================

    async def create_auction_lot(self, seller_id: int, item_type: str, item_id: str, currency: str, min_price: float) -> Tuple[bool, str]:
        if min_price <= 0:
            return False, "❌ Стартовая цена должна быть больше 0."
        curr = "USD" if str(currency).upper() == "USD" else "RUB"
        pool = await self.get_pool()
        now = time.time()
        item_name = ""

        async with pool.acquire() as conn:
            async with conn.transaction():
                row = await conn.fetchrow("SELECT inventory_json, businesses_json, biz_levels_json FROM users WHERE user_id = $1 FOR UPDATE", int(seller_id))
                if not row:
                    return False, "❌ Профиль не найден."

                if item_type == "craft":
                    inv = _parse_json_dict(row["inventory_json"])
                    if int(inv.get(item_id, 0)) <= 0:
                        return False, "❌ Предмет не найден в инвентаре."
                    cat = get_all_items_catalog().get(item_id)
                    if not cat or cat.get("kind") != "craft":
                        return False, "❌ На аукцион можно выставлять только крафт-предметы."
                    inv[item_id] = int(inv[item_id]) - 1
                    if inv[item_id] <= 0:
                        inv.pop(item_id, None)
                    item_name = cat["name"]
                    await conn.execute("UPDATE users SET inventory_json = $2 WHERE user_id = $1", int(seller_id), json.dumps(inv, ensure_ascii=False))
                elif item_type == "biz":
                    b_cfg = BUSINESSES.get(item_id)
                    if not b_cfg or not b_cfg.get("limited"):
                        return False, "❌ Выставлять на аукцион можно только лимитированные бизнесы."
                    owned = _parse_json_dict(row["businesses_json"])
                    lvls = _parse_json_dict(row["biz_levels_json"])
                    if int(owned.get(item_id, 0)) <= 0:
                        return False, "❌ Вы не владеете этим бизнесом."
                    owned.pop(item_id, None)
                    lvls.pop(item_id, None)
                    item_name = f"{b_cfg['emoji']} {b_cfg['name']}"
                    await conn.execute(
                        "UPDATE users SET businesses_json = $2, biz_levels_json = $3 WHERE user_id = $1",
                        int(seller_id),
                        json.dumps(owned, ensure_ascii=False),
                        json.dumps(lvls, ensure_ascii=False),
                    )
                    await conn.execute("UPDATE limited_businesses SET owner_id = NULL, owner_name = '' WHERE biz_id = $1", item_id)
                else:
                    return False, "❌ Неверный тип лота."

                rec = await conn.fetchrow(
                    """
                    INSERT INTO auctions (
                        seller_id, item_type, item_id, item_name, currency,
                        min_price, current_bid, highest_bidder_id, status, created_at, ends_at
                    ) VALUES ($1, $2, $3, $4, $5, $6, 0.0, NULL, 'active', $7, $8)
                    RETURNING auction_id
                    """,
                    int(seller_id),
                    item_type,
                    item_id,
                    item_name,
                    curr,
                    round(float(min_price), 2),
                    now,
                    now + AUCTION_DURATION_SEC,
                )

        sym = "$" if curr == "USD" else "₽"
        return True, f"🏛 Лот <b>#{rec['auction_id']}</b> ({item_name}) выставлен на 48 ч. со старта <b>{min_price:,.0f} {sym}</b>!"

    async def place_auction_bid(self, bidder_id: int, auc_id: int, amount: float) -> Tuple[bool, str, Optional[Dict[str, Any]], Optional[int]]:
        if amount <= 0:
            return False, "❌ Ставка должна быть больше 0.", None, None
        pool = await self.get_pool()
        now = time.time()
        prev_bidder_id: Optional[int] = None

        async with pool.acquire() as conn:
            async with conn.transaction():
                auc = await conn.fetchrow("SELECT * FROM auctions WHERE auction_id = $1 FOR UPDATE", int(auc_id))
                if not auc or auc["status"] != "active" or float(auc["ends_at"]) <= now:
                    return False, "❌ Аукцион уже завершён или не найден.", None, None

                if auc["seller_id"] is not None and int(auc["seller_id"]) == int(bidder_id):
                    return False, "❌ Нельзя ставить на свой собственный лот.", None, None

                if str(auc["item_type"]) == "biz":
                    ban_row = await conn.fetchrow(
                        "SELECT banned_until FROM limited_biz_bans WHERE user_id = $1 AND biz_id = $2",
                        int(bidder_id),
                        str(auc["item_id"]),
                    )
                    if ban_row and float(ban_row["banned_until"] or 0.0) > now:
                        rem_d = (float(ban_row["banned_until"]) - now) / 86400.0
                        return False, f"❌ Антимонопольный запрет на этот бизнес ещё <b>{rem_d:.1f} дн.</b>.", None, None

                curr = str(auc["currency"] or "RUB")
                sym = "$" if curr == "USD" else "₽"
                cur_bid = float(auc["current_bid"] or 0.0)
                min_p = float(auc["min_price"] or 0.0)
                req_min = min_p if cur_bid <= 0 else round(cur_bid * AUCTION_MIN_OUTBID_MULT, 2)
                bid_val = round(float(amount), 2)

                if bid_val < req_min:
                    return False, f"❌ Минимальная ставка сейчас: <b>{req_min:,.2f} {sym}</b>.", None, None

                u_row = await conn.fetchrow("SELECT rub, usd FROM users WHERE user_id = $1 FOR UPDATE", int(bidder_id))
                if not u_row:
                    return False, "❌ Профиль не найден.", None, None

                if curr == "USD":
                    if float(u_row["usd"] or 0.0) < bid_val:
                        return False, f"❌ Недостаточно долларов ($). Нужно <b>{bid_val:,.2f} $</b>.", None, None
                    await conn.execute("UPDATE users SET usd = usd - $2 WHERE user_id = $1", int(bidder_id), bid_val)
                else:
                    if float(u_row["rub"] or 0.0) < bid_val:
                        return False, f"❌ Недостаточно рублей. Нужно <b>{bid_val:,.2f} ₽</b>.", None, None
                    await conn.execute("UPDATE users SET rub = rub - $2 WHERE user_id = $1", int(bidder_id), bid_val)

                if auc["highest_bidder_id"] is not None and cur_bid > 0:
                    prev_bidder_id = int(auc["highest_bidder_id"])
                    if curr == "USD":
                        await conn.execute("UPDATE users SET usd = usd + $2 WHERE user_id = $1", prev_bidder_id, cur_bid)
                    else:
                        await conn.execute("UPDATE users SET rub = rub + $2 WHERE user_id = $1", prev_bidder_id, cur_bid)

                await conn.execute(
                    "UPDATE auctions SET current_bid = $2, highest_bidder_id = $3 WHERE auction_id = $1",
                    int(auc_id),
                    bid_val,
                    int(bidder_id),
                )

        return True, f"✅ Ваша ставка <b>{bid_val:,.2f} {sym}</b> по лоту <b>#{auc_id}</b> принята!", dict(auc), prev_bidder_id

    async def settle_expired_auctions(self) -> List[Dict[str, Any]]:
        now = time.time()
        notes: List[Dict[str, Any]] = []
        pool = await self.get_pool()

        async with pool.acquire() as conn:
            async with conn.transaction():
                rows = await conn.fetch("SELECT * FROM auctions WHERE status = 'active' AND ends_at <= $1 FOR UPDATE", now)
                for auc in rows:
                    auc_id = int(auc["auction_id"])
                    winner_id = auc["highest_bidder_id"]
                    bid_val = round(float(auc["current_bid"] or 0.0), 2)
                    curr = str(auc["currency"] or "RUB")
                    sym = "$" if curr == "USD" else "₽"
                    item_type = str(auc["item_type"])
                    item_id = str(auc["item_id"])
                    seller_id = auc["seller_id"]

                    if winner_id is not None and bid_val > 0:
                        wid = int(winner_id)
                        w_row = await conn.fetchrow("SELECT * FROM users WHERE user_id = $1 FOR UPDATE", wid)
                        if w_row:
                            if item_type == "craft":
                                inv = _parse_json_dict(w_row["inventory_json"])
                                inv[item_id] = int(inv.get(item_id, 0)) + 1
                                await conn.execute(
                                    "UPDATE users SET inventory_json = $2 WHERE user_id = $1",
                                    wid,
                                    json.dumps(inv, ensure_ascii=False),
                                )
                            elif item_type == "biz":
                                owned = _parse_json_dict(w_row["businesses_json"])
                                lvls = _parse_json_dict(w_row["biz_levels_json"])
                                owned[item_id] = 1
                                lvls[item_id] = 1
                                await conn.execute(
                                    "UPDATE users SET businesses_json = $2, biz_levels_json = $3 WHERE user_id = $1",
                                    wid,
                                    json.dumps(owned, ensure_ascii=False),
                                    json.dumps(lvls, ensure_ascii=False),
                                )
                                await conn.execute(
                                    """
                                    UPDATE limited_businesses
                                    SET owner_id = $2, owner_name = $3, level = 1, treasury_rub = 0.0,
                                        owned_since = $4, last_tick_ts = $4, last_purchase_rub = $5
                                    WHERE biz_id = $1
                                    """,
                                    item_id,
                                    wid,
                                    str(w_row["full_name"] or "Игрок"),
                                    now,
                                    bid_val if curr == "RUB" else float(BUSINESSES.get(item_id, {}).get("price_rub") or 0.0),
                                )

                        if seller_id is not None:
                            if curr == "USD":
                                await conn.execute("UPDATE users SET usd = usd + $2 WHERE user_id = $1", int(seller_id), bid_val)
                            else:
                                await conn.execute(
                                    "UPDATE users SET rub = rub + $2, earned_rub = earned_rub + $2 WHERE user_id = $1",
                                    int(seller_id),
                                    bid_val,
                                )

                        notes.append(
                            {
                                "user_id": wid,
                                "text": f"🏆 Вы выиграли аукцион по лоту <b>#{auc_id}</b> ({auc['item_name']}) за <b>{bid_val:,.2f} {sym}</b>!",
                            }
                        )
                    else:
                        if seller_id is not None:
                            s_row = await conn.fetchrow("SELECT inventory_json, businesses_json, biz_levels_json FROM users WHERE user_id = $1 FOR UPDATE", int(seller_id))
                            if s_row:
                                if item_type == "craft":
                                    inv = _parse_json_dict(s_row["inventory_json"])
                                    inv[item_id] = int(inv.get(item_id, 0)) + 1
                                    await conn.execute("UPDATE users SET inventory_json = $2 WHERE user_id = $1", int(seller_id), json.dumps(inv, ensure_ascii=False))
                                elif item_type == "biz":
                                    owned = _parse_json_dict(s_row["businesses_json"])
                                    lvls = _parse_json_dict(s_row["biz_levels_json"])
                                    owned[item_id] = 1
                                    lvls[item_id] = 1
                                    await conn.execute(
                                        "UPDATE users SET businesses_json = $2, biz_levels_json = $3 WHERE user_id = $1",
                                        int(seller_id),
                                        json.dumps(owned, ensure_ascii=False),
                                        json.dumps(lvls, ensure_ascii=False),
                                    )
                                    await conn.execute(
                                        "UPDATE limited_businesses SET owner_id = $2, owned_since = $3, last_tick_ts = $3 WHERE biz_id = $1",
                                        item_id,
                                        int(seller_id),
                                        now,
                                    )

                    await conn.execute("UPDATE auctions SET status = 'finished' WHERE auction_id = $1", auc_id)

        return notes

    # ==================== БЛЭКДЖЕК И КОСТИ ====================

    def _draw_deck(self) -> List[Tuple[int, str]]:
        suits = ["♠️", "♥️", "♦️", "♣️"]
        deck = [(r, s) for r in range(1, 14) for s in suits]
        random.shuffle(deck)
        return deck

    async def start_blackjack_game(self, user_id: int, bet_rub: float) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
        bet = round(float(bet_rub), 2)
        if bet <= 0:
            return False, "❌ Ставка должна быть больше 0.", None

        pool = await self.get_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                row = await conn.fetchrow("SELECT rub FROM users WHERE user_id = $1 FOR UPDATE", int(user_id))
                if not row:
                    return False, "❌ Профиль не найден.", None
                rub_bal = float(row["rub"] or 0.0)
                if rub_bal < bet:
                    return False, f"❌ Недостаточно рублей (баланс: {rub_bal:,.2f} ₽).", None
                await conn.execute("UPDATE users SET rub = $2 WHERE user_id = $1", int(user_id), round(rub_bal - bet, 2))

        deck = self._draw_deck()
        player_cards = [deck.pop(), deck.pop()]
        dealer_cards = [deck.pop(), deck.pop()]

        p_tot, _ = _hand_total(player_cards)
        d_tot, _ = _hand_total(dealer_cards)

        if p_tot == 21 or d_tot == 21:
            return await self._settle_blackjack(user_id, bet, deck, player_cards, dealer_cards)

        self._bj_sessions[int(user_id)] = {
            "bet": bet,
            "deck": deck,
            "player": player_cards,
            "dealer": dealer_cards,
        }
        can_double = (rub_bal - bet) >= bet
        text = (
            f"🃏 <b>Блэкджек</b> · Ставка: <b>{bet:,.0f} ₽</b>\n"
            f"Дилер: <code>{_format_cards([dealer_cards[0]])} [?]</code>\n"
            f"Ваши карты: <code>{_format_cards(player_cards)}</code> (<b>{p_tot}</b>)"
        )
        return True, text, {"finished": False, "can_double": can_double}

    async def hit_blackjack_game(self, user_id: int) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
        sess = self._bj_sessions.get(int(user_id))
        if not sess:
            return False, "❌ Активная партия не найдена.", None

        deck = sess["deck"]
        player = sess["player"]
        dealer = sess["dealer"]
        bet = float(sess["bet"])

        player.append(deck.pop())
        p_tot, _ = _hand_total(player)
        if p_tot >= 21:
            self._bj_sessions.pop(int(user_id), None)
            return await self._settle_blackjack(user_id, bet, deck, player, dealer)

        text = (
            f"🃏 <b>Блэкджек</b> · Ставка: <b>{bet:,.0f} ₽</b>\n"
            f"Дилер: <code>{_format_cards([dealer[0]])} [?]</code>\n"
            f"Ваши карты: <code>{_format_cards(player)}</code> (<b>{p_tot}</b>)"
        )
        return True, text, {"finished": False}

    async def stand_blackjack_game(self, user_id: int) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
        sess = self._bj_sessions.pop(int(user_id), None)
        if not sess:
            return False, "❌ Активная партия не найдена.", None
        return await self._settle_blackjack(user_id, float(sess["bet"]), sess["deck"], sess["player"], sess["dealer"])

    async def double_blackjack_game(self, user_id: int) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
        sess = self._bj_sessions.get(int(user_id))
        if not sess:
            return False, "❌ Активная партия не найдена.", None

        extra_bet = float(sess["bet"])
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                row = await conn.fetchrow("SELECT rub FROM users WHERE user_id = $1 FOR UPDATE", int(user_id))
                if not row or float(row["rub"] or 0.0) < extra_bet:
                    return False, "❌ Недостаточно средств для удвоения.", None
                await conn.execute("UPDATE users SET rub = rub - $2 WHERE user_id = $1", int(user_id), extra_bet)

        self._bj_sessions.pop(int(user_id), None)
        total_bet = round(extra_bet * 2.0, 2)
        deck = sess["deck"]
        player = sess["player"]
        dealer = sess["dealer"]
        player.append(deck.pop())
        return await self._settle_blackjack(user_id, total_bet, deck, player, dealer)

    async def _settle_blackjack(
        self,
        user_id: int,
        bet: float,
        deck: List[Tuple[int, str]],
        player: List[Tuple[int, str]],
        dealer: List[Tuple[int, str]],
    ) -> Tuple[bool, str, Dict[str, Any]]:
        p_tot, _ = _hand_total(player)
        while _hand_total(dealer)[0] < 17 and p_tot <= 21:
            dealer.append(deck.pop())
        d_tot, _ = _hand_total(dealer)

        payout = 0.0
        outcome = ""
        if p_tot > 21:
            outcome = f"💥 Перебор ({p_tot})! Вы проиграли <b>{bet:,.0f} ₽</b>."
        elif d_tot > 21:
            payout = round(bet * 2.0, 2)
            outcome = f"🎉 Дилер перебрал ({d_tot})! Вы выиграли <b>+{bet:,.0f} ₽</b>."
        elif p_tot > d_tot:
            payout = round(bet * 2.0, 2)
            outcome = f"🏆 Победа ({p_tot} против {d_tot})! Вы выиграли <b>+{bet:,.0f} ₽</b>."
        elif p_tot < d_tot:
            outcome = f"😔 Дилер сильнее ({d_tot} против {p_tot}). Проигрыш <b>{bet:,.0f} ₽</b>."
        else:
            payout = bet
            outcome = f"🤝 Ничья ({p_tot}). Ставка <b>{bet:,.0f} ₽</b> возвращена."

        if payout > 0:
            pool = await self.get_pool()
            async with pool.acquire() as conn:
                earned_add = max(0.0, round(payout - bet, 2))
                await conn.execute(
                    "UPDATE users SET rub = rub + $2, earned_rub = earned_rub + $3 WHERE user_id = $1",
                    int(user_id),
                    payout,
                    earned_add,
                )

        text = (
            f"🃏 <b>Итог Блэкджека</b>\n"
            f"Дилер: <code>{_format_cards(dealer)}</code> (<b>{d_tot}</b>)\n"
            f"Вы: <code>{_format_cards(player)}</code> (<b>{p_tot}</b>)\n\n"
            f"{outcome}"
        )
        return True, text, {"finished": True, "payout": payout}

    async def create_dice_room(self, creator_id: int, bet_rub: float, max_seats: int) -> Tuple[bool, str, Optional[int]]:
        bet = round(float(bet_rub), 2)
        if bet <= 0:
            return False, "❌ Ставка должна быть больше 0.", None
        if max_seats < 2 or max_seats > 5:
            return False, "❌ Число мест в комнате должно быть от 2 до 5.", None

        pool = await self.get_pool()
        now = time.time()
        async with pool.acquire() as conn:
            async with conn.transaction():
                row = await conn.fetchrow("SELECT rub, full_name FROM users WHERE user_id = $1 FOR UPDATE", int(creator_id))
                if not row or float(row["rub"] or 0.0) < bet:
                    return False, f"❌ Нужно <b>{bet:,.0f} ₽</b> для создания комнаты.", None
                await conn.execute("UPDATE users SET rub = rub - $2 WHERE user_id = $1", int(creator_id), bet)
                players = [{"user_id": int(creator_id), "name": str(row["full_name"] or "Игрок")}]
                rec = await conn.fetchrow(
                    """
                    INSERT INTO dice_rooms (creator_id, bet_rub, max_seats, status, players_json, created_at)
                    VALUES ($1, $2, $3, 'open', $4, $5)
                    RETURNING room_id
                    """,
                    int(creator_id),
                    bet,
                    int(max_seats),
                    json.dumps(players, ensure_ascii=False),
                    now,
                )
        rid = int(rec["room_id"])
        return True, f"🎲 Создана комната костей <b>#{rid}</b> (ставка <b>{bet:,.0f} ₽</b>, мест: 1/{max_seats}).", rid

    async def join_dice_room(self, user_id: int, room_id: int) -> Tuple[bool, str, Optional[Tuple[str, List[int]]]]:
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                room = await conn.fetchrow("SELECT * FROM dice_rooms WHERE room_id = $1 FOR UPDATE", int(room_id))
                if not room or room["status"] != "open":
                    return False, "❌ Комната не найдена или уже закрыта.", None

                players = _parse_json_list(room["players_json"])
                if any(int(p.get("user_id")) == int(user_id) for p in players):
                    return False, "❌ Вы уже в этой комнате.", None

                max_seats = int(room["max_seats"])
                if len(players) >= max_seats:
                    return False, "❌ В комнате нет свободных мест.", None

                bet = round(float(room["bet_rub"]), 2)
                u_row = await conn.fetchrow("SELECT rub, full_name FROM users WHERE user_id = $1 FOR UPDATE", int(user_id))
                if not u_row or float(u_row["rub"] or 0.0) < bet:
                    return False, f"❌ Нужно <b>{bet:,.0f} ₽</b> для входа.", None

                await conn.execute("UPDATE users SET rub = rub - $2 WHERE user_id = $1", int(user_id), bet)
                players.append({"user_id": int(user_id), "name": str(u_row["full_name"] or "Игрок")})

                if len(players) >= max_seats:
                    summary_text, pids = await self._resolve_dice_pot_tx(conn, int(room_id), bet, players)
                    return True, "✅ Комната заполнена, раунд завершён!", (summary_text, pids)

                await conn.execute("UPDATE dice_rooms SET players_json = $2 WHERE room_id = $1", int(room_id), json.dumps(players, ensure_ascii=False))
        return True, f"✅ Вы вошли в комнату <b>#{room_id}</b> ({len(players)}/{max_seats}).", None

    async def finish_dice_room(self, room_id: int, requester_id: int) -> Tuple[bool, str, List[int]]:
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                room = await conn.fetchrow("SELECT * FROM dice_rooms WHERE room_id = $1 FOR UPDATE", int(room_id))
                if not room or room["status"] != "open":
                    return False, "❌ Комната не найдена или уже закрыта.", []
                players = _parse_json_list(room["players_json"])
                if len(players) < 2:
                    return False, "❌ Для старта нужно минимум 2 игрока.", []
                bet = round(float(room["bet_rub"]), 2)
                summary_text, pids = await self._resolve_dice_pot_tx(conn, int(room_id), bet, players)
                return True, summary_text, pids

    async def _resolve_dice_pot_tx(
        self,
        conn: asyncpg.Connection,
        room_id: int,
        bet: float,
        players: List[Dict[str, Any]],
    ) -> Tuple[str, List[int]]:
        rolls: List[Dict[str, Any]] = []
        for p in players:
            r1 = random.randint(1, 6)
            r2 = random.randint(1, 6)
            rolls.append({"user_id": int(p["user_id"]), "name": str(p["name"]), "total": r1 + r2, "d1": r1, "d2": r2})

        max_roll = max(x["total"] for x in rolls)
        winners = [x for x in rolls if x["total"] == max_roll]
        total_pot = round(bet * len(players), 2)
        share = round(total_pot / len(winners), 2)

        for w in winners:
            await conn.execute(
                "UPDATE users SET rub = rub + $2, earned_rub = earned_rub + $3 WHERE user_id = $1",
                int(w["user_id"]),
                share,
                max(0.0, round(share - bet, 2)),
            )

        await conn.execute("UPDATE dice_rooms SET status = 'finished', players_json = $2 WHERE room_id = $1", int(room_id), json.dumps(rolls, ensure_ascii=False))

        lines = [f"🎲 <b>Итоги комнаты костей #{room_id}</b> · Банк: <b>{total_pot:,.0f} ₽</b>"]
        for x in rolls:
            mark = "👑" if x["total"] == max_roll else "•"
            lines.append(f"{mark} <b>{x['name']}</b>: [{x['d1']}+{x['d2']}] = <b>{x['total']}</b>")
        win_names = ", ".join(w["name"] for w in winners)
        lines.append(f"\n🏆 Победитель(и): <b>{win_names}</b> (+<b>{share:,.0f} ₽</b> каждому)")
        return "\n".join(lines), [int(x["user_id"]) for x in players]

    # ==================== КВЕСТЫ И TELEGRAM STARS ====================

    async def get_or_refresh_quests(self, user_id: int) -> List[Dict[str, Any]]:
        today_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            rows = await conn.fetch(
                "SELECT * FROM daily_quests WHERE user_id = $1 AND quest_date = $2 ORDER BY code",
                int(user_id),
                today_str,
            )
            if not rows:
                for tpl in QUEST_TEMPLATES:
                    await conn.execute(
                        """
                        INSERT INTO daily_quests (
                            user_id, quest_date, code, title, desc_text, metric,
                            progress, target, reward_rub, reward_usd, reward_shards, reward_xp, claimed
                        ) VALUES ($1, $2, $3, $4, $5, $6, 0, $7, $8, $9, $10, $11, FALSE)
                        ON CONFLICT (user_id, quest_date, code) DO NOTHING
                        """,
                        int(user_id),
                        today_str,
                        tpl["code"],
                        tpl["title"],
                        tpl["desc"],
                        tpl["metric"],
                        int(tpl["target"]),
                        float(tpl["reward_rub"]),
                        float(tpl["reward_usd"]),
                        int(tpl["reward_shards"]),
                        int(tpl["reward_xp"]),
                    )
                rows = await conn.fetch(
                    "SELECT * FROM daily_quests WHERE user_id = $1 AND quest_date = $2 ORDER BY code",
                    int(user_id),
                    today_str,
                )

        return [
            {
                "code": r["code"],
                "title": r["title"],
                "desc": r["desc_text"],
                "metric": r["metric"],
                "progress": int(r["progress"] or 0),
                "target": int(r["target"] or 1),
                "reward_rub": float(r["reward_rub"] or 0.0),
                "reward_usd": float(r["reward_usd"] or 0.0),
                "reward_shards": int(r["reward_shards"] or 0),
                "reward_xp": int(r["reward_xp"] or 0),
                "claimed": bool(r["claimed"]),
            }
            for r in rows
        ]

    async def record_quest_progress(self, user_id: int, metric: str, amount: int = 1) -> None:
        if amount <= 0:
            return
        await self.get_or_refresh_quests(user_id)
        today_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            await conn.execute(
                """
                UPDATE daily_quests
                SET progress = LEAST(target, progress + $4)
                WHERE user_id = $1 AND quest_date = $2 AND metric = $3 AND claimed = FALSE
                """,
                int(user_id),
                today_str,
                str(metric),
                int(amount),
            )

    async def claim_quest_reward(self, user_id: int, code: str) -> Tuple[bool, str]:
        await self.get_or_refresh_quests(user_id)
        today_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                q = await conn.fetchrow(
                    "SELECT * FROM daily_quests WHERE user_id = $1 AND quest_date = $2 AND code = $3 FOR UPDATE",
                    int(user_id),
                    today_str,
                    str(code),
                )
                if not q:
                    return False, "❌ Квест не найден."
                if bool(q["claimed"]):
                    return False, "❌ Награда по этому квесту уже получена."
                if int(q["progress"] or 0) < int(q["target"] or 1):
                    return False, "❌ Квест ещё не выполнен."

                r_rub = round(float(q["reward_rub"] or 0.0), 2)
                r_usd = round(float(q["reward_usd"] or 0.0), 2)
                r_shards = int(q["reward_shards"] or 0)
                r_xp = int(q["reward_xp"] or 0)

                await conn.execute(
                    "UPDATE daily_quests SET claimed = TRUE WHERE user_id = $1 AND quest_date = $2 AND code = $3",
                    int(user_id),
                    today_str,
                    str(code),
                )
                await conn.execute(
                    """
                    UPDATE users
                    SET rub = rub + $2, earned_rub = earned_rub + $2, usd = usd + $3,
                        case_shards = case_shards + $4, xp = xp + $5
                    WHERE user_id = $1
                    """,
                    int(user_id),
                    r_rub,
                    r_usd,
                    r_shards,
                    r_xp,
                )

        if r_xp > 0:
            await self.grant_xp(user_id, 0)
        return True, f"🎁 Награда за <b>{q['title']}</b> получена: +{r_rub:,.0f} ₽, +{r_shards} осколков, +{r_xp} XP!"

    async def is_stars_charge_processed(self, charge_id: str) -> bool:
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            row = await conn.fetchrow("SELECT 1 FROM stars_payments WHERE charge_id = $1", str(charge_id))
        return row is not None

    async def record_stars_charge(self, charge_id: str, user_id: int, usd_amount: float, stars_amount: int) -> None:
        pool = await self.get_pool()
        async with pool.acquire() as conn:
            await conn.execute(
                """
                INSERT INTO stars_payments (charge_id, user_id, usd_amount, stars_amount, created_at)
                VALUES ($1, $2, $3, $4, $5)
                ON CONFLICT (charge_id) DO NOTHING
                """,
                str(charge_id),
                int(user_id),
                round(float(usd_amount), 2),
                int(stars_amount),
                time.time(),
            )
