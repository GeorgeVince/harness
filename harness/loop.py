from __future__ import annotations

import os
import traceback
from dataclasses import dataclass, field
from typing import Any

from .context import ContextManager
from .hooks import Hooks
from .model import Model, model_from_env
from .permissions import PermissionManager
from .persistence import JsonlSession
from .prompt import assemble_prompt
from .tools import ToolRegistry


@dataclass
class Agent:
    model: Model = field(default_factory=model_from_env)
    tools: ToolRegistry = field(default_factory=ToolRegistry)
    context: ContextManager = field(default_factory=ContextManager)
    permissions: PermissionManager = field(default_factory=PermissionManager)
    hooks: Hooks = field(default_factory=Hooks)
    session: JsonlSession = field(default_factory=JsonlSession)
    system_prompt: str = field(default_factory=assemble_prompt)
    max_steps: int | None = 8
    messages: list[dict] = field(default_factory=list)

    def __post_init__(self) -> None:
        if _truthy(os.environ.get("HARNESS_YOLO")):
            self.max_steps = None
        if not self.messages:
            self.messages = self.session.messages()
        if self.system_prompt and not any(m.get("role") == "system" for m in self.messages):
            self.messages.insert(0, {"role": "system", "content": self.system_prompt})

    def ask(self, content: str) -> str:
        self.messages.append({"role": "user", "content": content})
        self.session.log("user", content)
        return self.run()

    def run(self) -> str:
        final = ""
        step = 0
        while self.max_steps is None or step < self.max_steps:
            step += 1
            if self.context.needs_compaction(self.messages):
                self.hooks.fire("before_compaction", messages=self.messages, tokens_before=self.context.tokens(self.messages))
            compaction = self.context.compact(self.messages, self.model)
            self.messages = compaction.messages
            if compaction.changed:
                self.session.log("compaction", {
                    "version": 1,
                    "summary": compaction.summary,
                    "messages": [m for m in self.messages if m.get("role") != "system"],
                    "tokens_before": compaction.tokens_before,
                    "tokens_after": compaction.tokens_after,
                    "reason": "threshold",
                })
                self.hooks.fire("after_compaction", result=compaction)
            descriptors = self.tools.descriptors()
            self.hooks.fire("before_model", messages=self.messages, tools=descriptors)
            reply = self.model.complete(self.messages, descriptors)
            reply.setdefault("role", "assistant")
            reply.setdefault("content", "")
            reply.setdefault("tool_calls", [])
            self.messages.append(reply)
            self.session.log("assistant", reply)
            self.hooks.fire("after_model", reply=reply)
            final = reply.get("content") or ""
            calls = reply.get("tool_calls") or []
            if not calls:
                if "done" not in self.tools:
                    return final
                reminder = "Continue working. Do not finish with plain text; call done only after TASK.md is complete."
                self.messages.append({"role": "user", "content": reminder})
                self.session.log("user", reminder)
                continue
            for call in calls:
                result = self._run_tool(call)
                msg = {
                    "role": "tool",
                    "tool_call_id": call.get("id") or call.get("name"),
                    "name": call.get("name"),
                    "content": result,
                }
                self.messages.append(msg)
                self.session.log("tool_error" if result.startswith("ERROR ") else "tool", {
                    "id": call.get("id"), "name": call.get("name"), "args": call.get("arguments") or {},
                    "result": result,
                })
                if call.get("name") == "done" and not result.startswith("ERROR "):
                    return result
        return "Stopped: max_steps reached before done was called." if "done" in self.tools else final or "Stopped: max_steps reached."

    def _run_tool(self, call: dict[str, Any]) -> str:
        name = call.get("name", "")
        args = call.get("arguments") or {}
        tool = self.tools.get(name)
        if not tool:
            return f"ERROR unknown tool: {name}"
        ok, why = self.permissions.check(tool.permission, name, args)
        if not ok:
            return "ERROR permission denied: " + why
        try:
            self.hooks.fire("before_tool", tool=tool, args=args)
            value = self.tools.run(name, args)
            result = str(value)
            self.hooks.fire("after_tool", tool=tool, args=args, result=result)
            return result
        except Exception as exc:
            return f"ERROR {type(exc).__name__}: {exc}\n{traceback.format_exc(limit=3)}"


def _truthy(value: str | None) -> bool:
    return bool(value) and value.lower() not in {"0", "false", "no", "off"}
