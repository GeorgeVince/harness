from __future__ import annotations

from dataclasses import dataclass


@dataclass
class ContextManager:
    compact_threshold: int = 18
    keep_recent: int = 6
    summary_chars: int = 3000

    def compact_if_needed(self, messages: list[dict]) -> list[dict]:
        if len(messages) < self.compact_threshold:
            return messages
        system = [m for m in messages if m.get("role") == "system"]
        rest = [m for m in messages if m.get("role") != "system"]
        older = rest[:-self.keep_recent]
        recent = rest[-self.keep_recent:]
        if not older:
            return messages
        return system + [self._summarize(older)] + recent

    def _summarize(self, older: list[dict]) -> dict:
        lines = []
        for m in older:
            role = m.get("role", "?")
            content = str(m.get("content", ""))
            if m.get("tool_calls"):
                names = ", ".join(c.get("name", "?") for c in m["tool_calls"])
                content += f" [tool calls: {names}]"
            lines.append(f"{role}: {content}")
        text = "\n".join(lines)
        if len(text) > self.summary_chars:
            text = text[-self.summary_chars:]
        return {"role": "system", "content": "Earlier conversation summary:\n" + text}
