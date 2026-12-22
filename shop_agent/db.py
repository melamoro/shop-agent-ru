"""Создание и подключение к SQLite-базе магазина.

python -m shop_agent.db          # создать data/shop.db, если её нет
python -m shop_agent.db --reset  # пересоздать с нуля
"""
import argparse
import shutil
import sqlite3
import tempfile
from pathlib import Path

from . import config


def create_db(path: Path, overwrite: bool = False) -> Path:
    path = Path(path)
    if path.exists():
        if not overwrite:
            return path
        path.unlink()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.executescript(config.SQL_PATH.read_text(encoding="utf-8"))
    conn.close()
    return path


def fresh_copy() -> Path:
    """Чистая копия базы во временной папке — для каждого прогона eval."""
    tmp = Path(tempfile.mkdtemp(prefix="shopdb_")) / "shop.db"
    return create_db(tmp, overwrite=True)


def connect(path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def snapshot(conn: sqlite3.Connection) -> dict:
    """Состояние изменяемых таблиц — eval сравнивает до/после."""
    return {
        "refunds": [tuple(r) for r in conn.execute("SELECT * FROM refunds ORDER BY id")],
        "certificates": [tuple(r) for r in conn.execute("SELECT * FROM certificates ORDER BY id")],
        "orders": [tuple(r) for r in conn.execute("SELECT id, status, amount FROM orders ORDER BY id")],
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--reset", action="store_true")
    args = ap.parse_args()
    p = create_db(config.DB_PATH, overwrite=args.reset)
    print(f"База готова: {p}")
