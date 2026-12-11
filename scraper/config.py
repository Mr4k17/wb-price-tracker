from __future__ import annotations

import os
from dataclasses import dataclass


DEFAULT_REGION = {
    "name": os.environ.get("WB_REGION_NAME", "Ульяновск"),
    "latitude": float(os.environ.get("WB_REGION_LAT", "54.3142")),
    "longitude": float(os.environ.get("WB_REGION_LON", "48.4031")),
}

DEFAULT_DEST = os.environ.get("WB_DEST", "").strip() or None

HTTP_TIMEOUT = float(os.environ.get("WB_HTTP_TIMEOUT", "20"))
MAX_RETRIES = int(os.environ.get("WB_MAX_RETRIES", "3"))
USE_PLAYWRIGHT = os.environ.get("WB_USE_PLAYWRIGHT", "1") not in ("0", "false", "False")
PLAYWRIGHT_TIMEOUT_MS = int(os.environ.get("WB_PLAYWRIGHT_TIMEOUT_MS", "45000"))
PROXY_URL = os.environ.get("WB_PROXY_URL", "").strip() or None

RELAY_URL = os.environ.get("WB_RELAY_URL", "").strip() or None
RELAY_KEY = os.environ.get("WB_RELAY_KEY", "").strip() or None

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(ROOT_DIR, "data")
PRODUCTS_FILE = os.path.join(DATA_DIR, "products.json")

TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
