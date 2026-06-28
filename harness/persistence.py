from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass
class JsonlSession:
    path: str | None = None
    folder_name: str | None = None

    @classmethod
    def for_root(cls, root: str | Path) -> "JsonlSession":
        return cls(folder_name=Path(root).resolve().name)

    def file(self) -> Path | None:
        if self.path == "":
            return None
        if self.path:
            return Path(self.path)
        folder = self.folder_name or Path.cwd().resolve().name
        return Path(os.environ.get("HARNESS_HOME", "/workspace")) / ".sessions" / folder

    def log(self, event: str, data: Any) -> None:
        p = self.file()
        if p is None:
            return
        p.parent.mkdir(parents=True, exist_ok=True)
        rec = {"ts": time.time(), "event": event, "data": data}
        with p.open("a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False, default=str) + "\n")

    def load(self) -> list[dict]:
        p = self.file()
        if p is None or not p.exists():
            return []
        with p.open(encoding="utf-8") as f:
            return [json.loads(line) for line in f if line.strip()]

    def messages(self) -> list[dict]:
        out = []
        for rec in self.load():
            event, data = rec.get("event"), rec.get("data")
            if event == "compaction" and isinstance(data, dict) and isinstance(data.get("messages"), list):
                out = list(data["messages"])
            elif event == "user":
                out.append({"role": "user", "content": data})
            elif event == "assistant" and isinstance(data, dict):
                out.append(data)
            elif event in {"tool", "tool_error"} and isinstance(data, dict):
                out.append({
                    "role": "tool",
                    "tool_call_id": data.get("id") or data.get("name"),
                    "name": data.get("name"),
                    "content": data.get("result") or data.get("error") or "",
                })
        return out
