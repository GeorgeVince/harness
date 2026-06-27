from __future__ import annotations

import json
import os
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Protocol


class Model(Protocol):
    def complete(self, messages: list[dict], tools: list[dict]) -> dict: ...


@dataclass
class ScriptedModel:
    """Test/dry-run model that returns preloaded assistant messages."""

    replies: list[dict] = field(default_factory=list)

    def complete(self, messages: list[dict], tools: list[dict]) -> dict:
        if self.replies:
            return self.replies.pop(0)
        return {"role": "assistant", "content": "Done."}


@dataclass
class OpenAIChatModel:
    model: str = "gpt-4o-mini"
    api_key: str = field(default_factory=lambda: os.environ.get("OPENAI_API_KEY", ""))
    base_url: str = "https://api.openai.com/v1/chat/completions"

    def complete(self, messages: list[dict], tools: list[dict]) -> dict:
        body = {
            "model": self.model,
            "messages": [self._msg(m) for m in messages],
            "tools": [{"type": "function", "function": {
                "name": t["name"], "description": t.get("description", ""),
                "parameters": t.get("parameters", {"type": "object"})}}
                for t in tools],
        }
        data = self._post(self.base_url, body, {"Authorization": f"Bearer {self.api_key}"})
        msg = data["choices"][0]["message"]
        calls = []
        for c in msg.get("tool_calls") or []:
            fn = c.get("function", {})
            calls.append({"id": c.get("id"), "name": fn.get("name"), "arguments": _json(fn.get("arguments"))})
        return {"role": "assistant", "content": msg.get("content") or "", "tool_calls": calls}

    def _msg(self, m: dict) -> dict:
        out = {"role": m["role"], "content": m.get("content", "")}
        if m.get("tool_call_id"):
            out["tool_call_id"] = m["tool_call_id"]
        if m.get("tool_calls"):
            out["tool_calls"] = [{"id": c.get("id") or c["name"], "type": "function",
                                  "function": {"name": c["name"], "arguments": json.dumps(c.get("arguments", {}))}}
                                 for c in m["tool_calls"]]
        return out

    def _post(self, url: str, body: dict, headers: dict) -> dict:
        if not self.api_key:
            raise RuntimeError("OPENAI_API_KEY is not set")
        req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={"Content-Type": "application/json", **headers})
        with urllib.request.urlopen(req, timeout=90) as r:
            return json.loads(r.read().decode())


@dataclass
class AnthropicModel:
    model: str = "claude-3-5-haiku-latest"
    api_key: str = field(default_factory=lambda: os.environ.get("ANTHROPIC_API_KEY", ""))
    url: str = "https://api.anthropic.com/v1/messages"
    max_tokens: int = 2048

    def complete(self, messages: list[dict], tools: list[dict]) -> dict:
        system = "\n\n".join(m.get("content", "") for m in messages if m.get("role") == "system")
        body = {
            "model": self.model, "max_tokens": self.max_tokens, "system": system,
            "messages": [self._msg(m) for m in messages if m.get("role") != "system"],
            "tools": [{"name": t["name"], "description": t.get("description", ""),
                       "input_schema": t.get("parameters", {"type": "object"})} for t in tools],
        }
        data = self._post(body)
        text, calls = [], []
        for block in data.get("content", []):
            if block.get("type") == "text":
                text.append(block.get("text", ""))
            if block.get("type") == "tool_use":
                calls.append({"id": block.get("id"), "name": block.get("name"), "arguments": block.get("input") or {}})
        return {"role": "assistant", "content": "\n".join(text), "tool_calls": calls}

    def _msg(self, m: dict) -> dict:
        if m.get("role") == "tool":
            return {"role": "user", "content": [{"type": "tool_result", "tool_use_id": m.get("tool_call_id"),
                                                  "content": m.get("content", "")}]}
        if m.get("tool_calls"):
            content = []
            if m.get("content"):
                content.append({"type": "text", "text": m["content"]})
            content += [{"type": "tool_use", "id": c.get("id") or c["name"], "name": c["name"],
                         "input": c.get("arguments", {})} for c in m["tool_calls"]]
            return {"role": "assistant", "content": content}
        return {"role": m.get("role", "user"), "content": m.get("content", "")}

    def _post(self, body: dict) -> dict:
        if not self.api_key:
            raise RuntimeError("ANTHROPIC_API_KEY is not set")
        req = urllib.request.Request(self.url, data=json.dumps(body).encode(), headers={
            "Content-Type": "application/json", "x-api-key": self.api_key, "anthropic-version": "2023-06-01"})
        with urllib.request.urlopen(req, timeout=90) as r:
            return json.loads(r.read().decode())


def _json(value: Any) -> dict:
    if isinstance(value, dict):
        return value
    try:
        return json.loads(value or "{}")
    except json.JSONDecodeError:
        return {"_raw": value}


def model_from_env() -> Model:
    provider = os.environ.get("HARNESS_PROVIDER", "scripted").lower()
    if provider == "openai":
        return OpenAIChatModel(model=os.environ.get("OPENAI_MODEL", "gpt-4o-mini"))
    if provider == "anthropic":
        return AnthropicModel(model=os.environ.get("ANTHROPIC_MODEL", "claude-3-5-haiku-latest"))
    return ScriptedModel()
