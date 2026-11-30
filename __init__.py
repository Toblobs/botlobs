# __init__.py // @toblobs // 21.03.26

import os
import numpy

from datetime import datetime, timezone
from dotenv import load_dotenv

import discord
from discord.ext import commands

from pathlib import Path
BASE_DIR = Path(__file__).resolve().parent

DEFAULT_COLOR = discord.Color.from_rgb(183, 117, 219)

load_dotenv("secrets.env")
BOT_TOKEN = os.getenv("BOT_TOKEN")
GUILD_ID = os.getenv("GUILD_ID")
__version__ = os.getenv("VERSION")

CONVERT_PATH = BASE_DIR / "convert-temp-images"
BANNER_PATH = BASE_DIR / "banners"

TOBLOBS_ID = 762238670656634921
SHADY_LOUNGE_ID = 1140054367312019608

METRICS_CHANNEL = 1484642590115758210
