from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class PermissionManager:
    """Tiny permission layer. Modes: auto, ask, deny_writes."""

    mode: str = "auto"
    allowed: set[str] = field(default_factory=set)
    denied: set[str] = field(default_factory=set)

    def check(self, permission: str, tool: str, args: dict) -> tuple[bool, str]:
        key = f"{permission}:{tool}"
        if tool in self.denied or key in self.denied:
            return False, f"denied by policy: {key}"
        if self.mode == "deny_writes":
            if permission in {"write", "exec", "danger"}:
                return False, f"writes/exec disabled: {key}"
            return True, "allowed"
        if self.mode == "auto" or tool in self.allowed or key in self.allowed:
            return True, "allowed"
        if self.mode == "ask":
            answer = input(f"Allow {tool}({args}) [{permission}]? y/N ")
            return (answer.lower().startswith("y"), "user decision")
        return False, f"unknown permission mode: {self.mode}"
