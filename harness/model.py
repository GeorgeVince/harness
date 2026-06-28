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
        if any(t.get("name") == "done" for t in tools):
            return {"role": "assistant", "content": "", "tool_calls": [
                {"id": "done", "name": "done", "arguments": {"summary": "Done."}}
            ]}
        return {"role": "assistant", "content": "Done."}


@dataclass
class OpenAIChatModel:
    model: str = "gpt-4o-mini"
    api_key: str = field(default_factory=lambda: os.environ.get("OPENAI_API_KEY", ""))
    base_url: str = "https://api.openai.com/v1"

    def complete(self, messages: list[dict], tools: list[dict]) -> dict:
        body = {
            "model": self.model,
            "messages": [self._msg(m) for m in messages],
            "tools": [{"type": "function", "function": {
                "name": t["name"], "description": t.get("description", ""),
                "parameters": t.get("parameters", {"type": "object"})}}
                for t in tools],
        }
        headers = {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}
        data = self._post(self._chat_url(), body, headers)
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

    def _chat_url(self) -> str:
        url = self.base_url.rstrip("/")
        return url if url.endswith("/chat/completions") else f"{url}/chat/completions"

    def _post(self, url: str, body: dict, headers: dict) -> dict:
        req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={"Content-Type": "application/json", **headers})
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
        return OpenAIChatModel(
            model=os.environ.get("OPENAI_MODEL", "gpt-4o-mini"),
            base_url=os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1"),
        )
    return ScriptedModel()
