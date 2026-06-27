from __future__ import annotations

from pathlib import Path

BASE_PROMPT = """You are a concise coding agent.
Use tools when needed. When editing files, inspect first, make minimal changes,
and report paths changed. If no tool is needed, answer directly."""


def assemble_prompt(root: str = ".", extra: str = "", project_file: str = "CLAUDE.md") -> str:
    parts = [BASE_PROMPT]
    p = Path(root) / project_file
    if p.exists():
        parts.append(f"Project instructions from {project_file}:\n" + p.read_text(encoding="utf-8"))
    if extra:
        parts.append(extra)
    return "\n\n".join(parts)
