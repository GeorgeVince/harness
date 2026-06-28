from __future__ import annotations

from pathlib import Path

from .skills import SkillRegistry

BASE_PROMPT = """You are a concise task agent working in the current directory.
Use tools only when they help. Inspect before changing files, make the smallest safe change,
and report what changed. You may use the filesystem, internet, and installed tools; install
and execute things when needed. If TASK.md exists, use it as the task source. For long tasks,
call checkpoint after meaningful progress or blockers, then continue. Finish by calling done
only after TASK.md is complete; done writes the final checkpoint file."""


def assemble_prompt(root: str = ".", extra: str = "", project_file: str = "AGENTS.md", skills: SkillRegistry | None = None) -> str:
    parts = [BASE_PROMPT]
    p = Path(root) / project_file
    if p.exists():
        parts.append(f"Project instructions from {project_file}:\n" + p.read_text(encoding="utf-8"))
    skill_instructions = (skills or SkillRegistry(root)).instructions()
    if skill_instructions:
        parts.append(skill_instructions)
    if extra:
        parts.append(extra)
    return "\n\n".join(parts)
