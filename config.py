import os
from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN: str = os.getenv("BOT_TOKEN", "")
CARD_NUMBER: str = os.getenv("CARD_NUMBER", "")

# Поддержка нескольких админов: ADMIN_IDS=111,222  или старый ADMIN_ID=111
_raw_ids = os.getenv("ADMIN_IDS") or os.getenv("ADMIN_ID", "")
ADMIN_IDS: list[int] = [int(x.strip()) for x in _raw_ids.split(",") if x.strip().isdigit()]

if not BOT_TOKEN:
    raise ValueError("BOT_TOKEN не задан в .env файле")
if not ADMIN_IDS:
    raise ValueError("ADMIN_IDS не задан в .env файле")
if not CARD_NUMBER:
    raise ValueError("CARD_NUMBER не задан в .env файле")

PRICE_PER_STAR: int = 250  # сум

TARIFFS: list[dict] = [
    {"stars": stars, "price": stars * PRICE_PER_STAR}
    for stars in (50, 100, 250, 300, 350, 500, 750, 1000, 1500, 2500)
]

# Быстрый доступ: {stars: price}
TARIFFS_MAP: dict[int, int] = {t["stars"]: t["price"] for t in TARIFFS}
