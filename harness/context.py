from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass
class CompactionResult:
    messages: list[dict]
    changed: bool = False
    summary: str = ""
    tokens_before: int = 0
    tokens_after: int = 0


@dataclass
class ContextManager:
    compact_threshold: int = 10000
    keep_recent: int = 6
    compact_tokens: int = 220000
    keep_recent_tokens: int = 40000

    def compact_if_needed(self, messages: list[dict], model: Any | None = None) -> list[dict]:
        return self.compact(messages, model).messages

    def tokens(self, messages: list[dict]) -> int:
        return self._tokens(messages)

    def needs_compaction(self, messages: list[dict]) -> bool:
        return len(messages) >= self.compact_threshold or self.tokens(messages) >= self.compact_tokens

    def compact(self, messages: list[dict], model: Any | None = None) -> CompactionResult:
        tokens_before = self._tokens(messages)
        if not self.needs_compaction(messages):
            return CompactionResult(messages=messages, tokens_before=tokens_before, tokens_after=tokens_before)

        system = [m for m in messages if m.get("role") == "system"]
        rest = [m for m in messages if m.get("role") != "system"]
        older, recent = self._split(rest)
        if not older:
            return CompactionResult(messages=messages, tokens_before=tokens_before, tokens_after=tokens_before)
        if model is None:
            raise RuntimeError("LLM model required for compaction")

        summary = self._summarize(older, model)
        compacted = system + [{"role": "user", "content": "Earlier conversation summary:\n" + summary}] + recent
        return CompactionResult(
            messages=compacted,
            changed=True,
            summary=summary,
            tokens_before=tokens_before,
            tokens_after=self._tokens(compacted),
        )

    def _split(self, rest: list[dict]) -> tuple[list[dict], list[dict]]:
        cut = max(0, len(rest) - self.keep_recent)
        seen = 0
        for i in range(len(rest) - 1, -1, -1):
            seen += self._tokens([rest[i]])
            if seen >= self.keep_recent_tokens:
                cut = min(cut, i)
                break
        while cut < len(rest) and rest[cut].get("role") == "tool":
            cut += 1
        return rest[:cut], rest[cut:]

    def _summarize(self, older: list[dict], model: Any) -> str:
        reply = model.complete([{"role": "user", "content": _summary_prompt(older)}], [])
        summary = str(reply.get("content") or "").strip()
        if not summary:
            raise RuntimeError("compaction summary was empty")
        return summary

    def _tokens(self, messages: list[dict]) -> int:
        return sum(max(1, len(_message_text(m)) // 4) for m in messages)


def _summary_prompt(messages: list[dict]) -> str:
    return """Summarize this older part of an agent session for future continuation.
Do not answer the conversation. Preserve exact file paths, tool results that matter, decisions, current task state, blockers, and next steps.

Use this format:
## Goal
## Progress
## Key Decisions
## Critical Context
## Next Steps

<conversation>
%s
</conversation>""" % _serialize(messages)


def _serialize(messages: list[dict]) -> str:
    rows = []
    for m in messages:
        role = m.get("role", "?")
        text = _message_text(m)
        if role == "tool" and len(text) > 2000:
            text = text[:2000] + f"\n[... {len(text) - 2000} chars truncated]"
        rows.append(f"[{role}]: {text}")
    return "\n\n".join(rows)


def _message_text(m: dict) -> str:
    content = str(m.get("content", ""))
    if m.get("tool_calls"):
        calls = "; ".join(
            f"{c.get('name', '?')}({c.get('arguments') or {}})" for c in m.get("tool_calls") or []
        )
        content = (content + "\n" if content else "") + "[tool calls]: " + calls
    return content
