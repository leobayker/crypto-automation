"""
Конфігурація ботів — завантажується з .env файлу.
"""

import os
from dotenv import load_dotenv

load_dotenv()

# ─── API ───────────────────────────────────────────
CLUSTER = os.getenv("CLUSTER", "mainnet")
API_URL = (
    "https://zo-mainnet.n1.xyz"
    if CLUSTER == "mainnet"
    else "https://zo-devnet.n1.xyz"
)

# ─── Ринок ─────────────────────────────────────────
SYMBOL = os.getenv("SYMBOL", "SUIUSD")

# ─── Guardian ──────────────────────────────────────
TRIGGER_PRICE_LOW  = float(os.getenv("TRIGGER_PRICE_LOW",  "0.70"))   # лонг під ризиком (падіння)
TRIGGER_PRICE_HIGH = float(os.getenv("TRIGGER_PRICE_HIGH", "1.20"))   # шорти під ризиком (ріст)
SLIPPAGE_PCT = float(os.getenv("SLIPPAGE_PCT", "1.0"))
POLL_INTERVAL_SEC = int(os.getenv("POLL_INTERVAL_SEC", "5"))

# ─── Приватні ключі (base58, Phantom export) ───────
MAIN_PRIVATE_KEY = os.getenv("MAIN_PRIVATE_KEY", "")
HEDGE1_PRIVATE_KEY = os.getenv("HEDGE1_PRIVATE_KEY", "")
HEDGE2_PRIVATE_KEY = os.getenv("HEDGE2_PRIVATE_KEY", "")

# ─── Opener ────────────────────────────────────────
MAIN_SIZE = float(os.getenv("MAIN_SIZE", "2400"))      # розмір лонгу на main (SUI)
MAIN_PRICE = float(os.getenv("MAIN_PRICE", "0.86"))    # ціна для LIMIT ордеру
HEDGE_SPLIT = os.getenv("HEDGE_SPLIT", "50/50")        # як розбити між hedge1/hedge2

# ─── Telegram ──────────────────────────────────────
TG_BOT_TOKEN = os.getenv("TG_BOT_TOKEN", "")
TG_CHAT_ID = os.getenv("TG_CHAT_ID", "")
