# database > __init__.py // @toblobs // 10.03.26

import time
import re
from datetime import datetime
from dateutil import relativedelta

from pathlib import Path
import os
import asyncio
import aiosqlite
from dotenv import load_dotenv

DATABASE_COMMIT_COOLDOWN = 10

BASE_DIR = Path(__file__).resolve().parent

DATABASE_PATH = BASE_DIR / "data" / "botlobs.db"

XP_ENABLED = True

XP_MIN = 25
XP_MAX = 50

XP_COOLDOWN = 30

load_dotenv("secrets.env")
BOT_TOKEN = os.getenv("BOT_TOKEN")
GUILD_ID = os.getenv("GUILD_ID")

BOT_ID = 1478062732392661164
