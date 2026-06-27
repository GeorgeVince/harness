from __future__ import annotations

import json
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass
class JsonlSession:
    path: str | None = None

    def log(self, event: str, data: Any) -> None:
        if not self.path:
            return
        p = Path(self.path)
        p.parent.mkdir(parents=True, exist_ok=True)
        rec = {"ts": time.time(), "event": event, "data": data}
        with p.open("a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False, default=str) + "\n")

    def load(self) -> list[dict]:
        if not self.path or not Path(self.path).exists():
            return []
        with Path(self.path).open(encoding="utf-8") as f:
            return [json.loads(line) for line in f if line.strip()]
