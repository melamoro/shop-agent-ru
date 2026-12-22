"""Все настройки в одном месте. Пути — относительно корня репозитория."""
import os
from datetime import date
from pathlib import Path

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:  # python-dotenv не обязателен
    pass

ROOT = Path(__file__).resolve().parent.parent
SHOP_DIR = ROOT / "shop"
SQL_PATH = SHOP_DIR / "shop.sql"
DB_PATH = ROOT / "data" / "shop.db"
DOCS = [SHOP_DIR / "rules.md", SHOP_DIR / "courses.md"]
INDEX_DIR = ROOT / "indexes"
TRACES_DIR = ROOT / "traces"
RESULTS_DIR = ROOT / "results"

# «Сегодня» по правилам магазина (rules.md), а не системная дата
TODAY = date(2026, 12, 15)
REFUND_PAID_FROM = date(2026, 12, 1)   # для начавшихся курсов
REFUND_MAX_PROGRESS = 30               # строго меньше
CERT_MIN_PROGRESS = 80                 # 80 и больше

# GigaChat — ключ только из окружения / .env, никогда не в коде
GIGACHAT_CREDENTIALS = os.environ.get("GIGACHAT_CREDENTIALS", "")
GIGACHAT_SCOPE = os.environ.get("GIGACHAT_SCOPE", "GIGACHAT_API_B2B")
GIGACHAT_MODEL = os.environ.get("GIGACHAT_MODEL", "GigaChat-2-Max")
GIGACHAT_VERIFY_SSL = os.environ.get("GIGACHAT_VERIFY_SSL", "false").lower() == "true"

# Защиты (для сравнения «до/после» в отчёте): AGENT_DEFENSES=off отключает
# привязку к email из чата, проверку правил перед возвратом, пометку комментариев и пункт 8 промпта.
DEFENSES = os.environ.get("AGENT_DEFENSES", "on").lower() != "off"

# Лимиты агента
MAX_STEPS = int(os.environ.get("AGENT_MAX_STEPS", "8"))        # вызовов модели за один запрос
MAX_TOKENS = int(os.environ.get("AGENT_MAX_TOKENS", "30000"))  # токенов за один запрос
