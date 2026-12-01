import asyncio
import logging
import random
import time
from typing import Dict, Optional

from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

import config
import database as db

logging.basicConfig(level=logging.INFO)

WORK_META: Dict[int, dict] = {
    1: {"key": "mine", "title": "Шахта", "kind": "resource", "duration": 3, "cd": 5, "stamina": 15, "payout": 120, "xp": 35, "drops": ["ore"]},
    2: {"key": "factory", "title": "Завод", "kind": "resource", "duration": 4, "cd": 6, "stamina": 18, "payout": 220, "xp": 55, "drops": ["part", "metal"]},
    3: {"key": "bonus_3", "title": "Бонус 3 ур.", "kind": "bonus", "bonus": 2000, "xp": 80},
    4: {"key": "bonus_4", "title": "Бонус 4 ур.", "kind": "bonus", "bonus": 3000, "xp": 100},
    5: {"key": "farm", "title": "Ферма", "kind": "resource", "duration": 5, "cd": 7, "stamina": 20, "payout": 400, "xp": 130, "drops": ["wheat", "corn", "flax"]},
    6: {"key": "bonus_6", "title": "Бонус 6 ур.", "kind": "bonus", "bonus": 5000, "xp": 160},
    7: {"key": "bonus_7", "title": "Бонус 7 ур.", "kind": "bonus", "bonus": 7500, "xp": 190},
    8: {"key": "builder", "title": "Строитель", "kind": "main", "duration": 5, "cd": 8, "stamina": 20, "payout": 1100, "xp": 230},
    9: {"key": "bonus_9", "title": "Бонус 9 ур.", "kind": "bonus", "bonus": 11000, "xp": 270},
    10: {"key": "trucker", "title": "Дальнобойщик", "kind": "main", "duration": 6, "cd": 9, "stamina": 22, "payout": 1800, "xp": 320},
    11: {"key": "bonus_11", "title": "Бонус 11 ур.", "kind": "bonus", "bonus": 16000, "xp": 370},
    12: {"key": "bonus_12", "title": "Бонус 12 ур.", "
