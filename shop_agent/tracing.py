"""Трейсы: один JSONL-файл на прогон, по строке на событие (запрос, вызов модели, инструмент, подтверждение, стоп)."""
import json
import time
import uuid
from pathlib import Path

from . import config


class Tracer:
    def __init__(self, run_id: str | None = None, directory: Path | None = None, enabled: bool = True):
        self.run_id = run_id or time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6]
        self.enabled = enabled
        self.path = (directory or config.TRACES_DIR) / f"{self.run_id}.jsonl"
        if enabled:
            self.path.parent.mkdir(parents=True, exist_ok=True)

    def log(self, event: str, **data) -> None:
        if not self.enabled:
            return
        rec = {"ts": round(time.time(), 3), "run_id": self.run_id, "event": event, **data}
        with self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False, default=str) + "\n")
