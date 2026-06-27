from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable


@dataclass
class Tool:
    name: str
    permission: str
    handler: Callable[[dict[str, Any]], Any]
    description: str = ""
    schema: dict[str, Any] | None = None

    def descriptor(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "permission": self.permission,
            "description": self.description,
            "parameters": self.schema or {"type": "object", "properties": {}},
        }


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, Tool] = {}

    def register(
        self,
        name: str,
        permission: str,
        handler: Callable[[dict[str, Any]], Any],
        description: str = "",
        schema: dict[str, Any] | None = None,
    ) -> Tool:
        tool = Tool(name, permission, handler, description, schema)
        self._tools[name] = tool
        return tool

    def tool(self, name: str, permission: str = "read", description: str = "", schema: dict[str, Any] | None = None):
        def deco(fn: Callable[[dict[str, Any]], Any]):
            self.register(name, permission, fn, description, schema)
            return fn
        return deco

    def get(self, name: str) -> Tool | None:
        return self._tools.get(name)

    def require(self, name: str) -> Tool:
        tool = self.get(name)
        if not tool:
            raise KeyError(f"unknown tool: {name}")
        return tool

    def descriptors(self) -> list[dict[str, Any]]:
        return [t.descriptor() for t in self._tools.values()]

    def run(self, name: str, args: dict[str, Any]) -> Any:
        return self.require(name).handler(args or {})

    def __contains__(self, name: str) -> bool:
        return name in self._tools
