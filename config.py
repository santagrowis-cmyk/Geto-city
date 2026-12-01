import os

BOT_TOKEN = os.getenv("9178367096:AAGj8gg1FK6V8ImDEg-I8rNv_im89PyteQo", "").strip()

# Стартовые ресурсы
START_RUBLES = 100
START_SMALL_FOOD = 1
START_BIG_FOOD = 1
MAX_LEVEL = 20

# Выносливость (0 -> 100% за указанное время в секундах)
RESOURCE_STAMINA_MAX = 100
RESOURCE_STAMINA_REGEN_SECONDS = 90 * 60      # 1.5 часа (90 минут)
MAIN_STAMINA_MAX = 100
MAIN_STAMINA_REGEN_SECONDS = 3 * 3600      # 3 часа

SMALL_FOOD_MAIN_STAMINA_RESTORE = 20       # +20% основной выносливости
BIG_FOOD_MAIN_STAMINA_RESTORE = 50         # +50% основной выносливости

# Бизнес: время до сбора дохода по уровням (0..5) в часах
BUSINESS_COLLECT_HOURS = {
    0: 2.0,
    1: 2.5,
    2: 3.5,
    3: 5.0,
    4: 6.0,
    5: 8.0,
}

# Редкости инструментов (у каждой работы свой)
TOOL_TIERS = {
    "common": {
        "name": "Обычный",
        "cd_reduction": 0.0,
        "income_bonus": 0.10,
        "x2_chance": 0.0,
        "always_x2": False,
    },
    "rare": {
        "name": "Редкий",
        "cd_reduction": 0.10,
        "income_bonus": 0.15,
        "x2_chance": 0.0,
        "always_x2": False,
    },
    "epic": {
        "name": "Эпический",
        "cd_reduction": 0.20,
        "income_bonus": 0.30,
        "x2_chance": 0.0,
        "always_x2": False,
    },
    "legendary": {
        "name": "Легендарный",
        "cd_reduction": 0.50,
        "income_bonus": 0.50,
        "x2_chance": 0.05,
        "always_x2": False,
    },
    "mythic": {
        "name": "Мифический",
        "cd_reduction": 0.80,
        "income_bonus": 0.0,
        "x2_chance": 0.0,
        "always_x2": True,
    },
}

# Казино: комиссии в казну
BLACKJACK_WIN_MULT = 2.0
BLACKJACK_HOUSE_FEE = 0.05  # 5%
DICE_HOUSE_FEE = 0.10       # 10%
import os

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()

# Стартовые ресурсы
START_RUBLES = 100
START_SMALL_FOOD = 1
START_BIG_FOOD = 1
MAX_LEVEL = 20

# Выносливость (0 -> 100% за указанное время в секундах)
RESOURCE_STAMINA_MAX = 100
RESOURCE_STAMINA_REGEN_SECONDS = 90 * 60      # 1.5 часа (90 минут)
MAIN_STAMINA_MAX = 100
MAIN_STAMINA_REGEN_SECONDS = 3 * 3600      # 3 часа

SMALL_FOOD_MAIN_STAMINA_RESTORE = 20       # +20% основной выносливости
BIG_FOOD_MAIN_STAMINA_RESTORE = 50         # +50% основной выносливости

# Бизнес: время до сбора дохода по уровням (0..5) в часах
BUSINESS_COLLECT_HOURS = {
    0: 2.0,
    1: 2.5,
    2: 3.5,
    3: 5.0,
    4: 6.0,
    5: 8.0,
}

# Редкости инструментов (у каждой работы свой)
TOOL_TIERS = {
    "common": {
        "name": "Обычный",
        "cd_reduction": 0.0,
        "income_bonus": 0.10,
        "x2_chance": 0.0,
        "always_x2": False,
    },
    "rare": {
        "name": "Редкий",
        "cd_reduction": 0.10,
        "income_bonus": 0.15,
        "x2_chance": 0.0,
        "always_x2": False,
    },
    "epic": {
        "name": "Эпический",
        "cd_reduction": 0.20,
        "income_bonus": 0.30,
        "x2_chance": 0.0,
        "always_x2": False,
    },
    "legendary": {
        "name": "Легендарный",
        "cd_reduction": 0.50,
        "income_bonus": 0.50,
        "x2_chance": 0.05,
        "always_x2": False,
    },
    "mythic": {
        "name": "Мифический",
        "cd_reduction": 0.80,
        "income_bonus": 0.0,
        "x2_chance": 0.0,
        "always_x2": True,
    },
}

# Казино: комиссии в казну
BLACKJACK_WIN_MULT = 2.0
BLACKJACK_HOUSE_FEE = 0.05  # 5%
DICE_HOUSE_FEE = 0.10       # 10%
