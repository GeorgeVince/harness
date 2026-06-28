from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .tools import ToolRegistry


# Example:
#   skills/debug.md
#     # Debug
#     description: Use when tests fail.
#     Full debugging instructions...
#
# The prompt gets only:
#   - debug: Use when tests fail.
# load_skill({"name": "debug"}) returns the whole debug.md file.


@dataclass(frozen=True)
class Skill:
    name: str
    path: Path
    description: str


class SkillRegistry:
    def __init__(self, root: str | Path = ".", folder: str = "skills") -> None:
        self.root = Path(root).resolve()
        self.folder = folder
        self._skills = {skill.name: skill for skill in self._discover()}

    def instructions(self) -> str:
        if not self._skills:
            return ""
        rows = [f"- {skill.name}: {skill.description}" for skill in self._skills.values()]
        return "Available skills. Load one with the load_skill tool only when it is relevant:\n" + "\n".join(rows)

    def register_tool(self, registry: ToolRegistry) -> ToolRegistry:
        if not self._skills:
            return registry
        registry.register(
            name="load_skill",
            permission="read",
            handler=lambda args: self.load(args["name"]),
            description="Load the full instructions for one available skill.",
            schema={
                "type": "object",
                "properties": {"name": {"type": "string", "enum": sorted(self._skills)}},
                "required": ["name"],
            },
        )
        return registry

    def load(self, name: str) -> str:
        return self._skills[name].path.read_text(encoding="utf-8")

    def _discover(self) -> list[Skill]:
        skills_dir = self.root / self.folder
        if not skills_dir.is_dir():
            return []
        return [self._skill(path) for path in sorted(skills_dir.glob("*.md"))]

    def _skill(self, path: Path) -> Skill:
        text = path.read_text(encoding="utf-8")
        description = _description(text, path.stem)
        return Skill(name=path.stem, path=path, description=description)


def _description(text: str, fallback: str) -> str:
    for line in text.splitlines():
        line = line.strip()
        if line.lower().startswith("description:"):
            return line.split(":", 1)[1].strip()
    return next((line.strip("# ") for line in text.splitlines() if line.strip()), fallback)
