from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable

Hook = Callable[..., None]


@dataclass
class Hooks:
    before_model: list[Hook] = field(default_factory=list)
    after_model: list[Hook] = field(default_factory=list)
    before_tool: list[Hook] = field(default_factory=list)
    after_tool: list[Hook] = field(default_factory=list)
    before_compaction: list[Hook] = field(default_factory=list)
    after_compaction: list[Hook] = field(default_factory=list)

    def fire(self, name: str, **kw: Any) -> None:
        for hook in getattr(self, name):
            hook(**kw)
