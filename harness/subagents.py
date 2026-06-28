from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .loop import Agent
from .model import Model
from .tools import ToolRegistry


# Example:
#   subagents/reviewer.md
#     # Reviewer
#     description: Reviews changes for bugs.
#     You are a focused code reviewer...
#
# The orchestrator prompt gets only:
#   - reviewer: Reviews changes for bugs.
# delegate({"name": "reviewer", "task": "review this diff"}) runs a fresh Agent with reviewer.md as its system prompt.


@dataclass(frozen=True)
class Subagent:
    name: str
    path: Path
    description: str


class SubagentRegistry:
    def __init__(self, root: str | Path, model: Model, tools: ToolRegistry, folder: str = "subagents") -> None:
        self.root = Path(root).resolve()
        self.model = model
        self.tools = tools
        self.folder = folder
        self._subagents = {subagent.name: subagent for subagent in self._discover()}

    def instructions(self) -> str:
        if not self._subagents:
            return ""
        rows = [f"- {subagent.name}: {subagent.description}" for subagent in self._subagents.values()]
        return (
            "You are the orchestrator. For tasks that benefit from specialist help, "
            "delegate focused subtasks, read the results, and continue until you can give the final answer.\n"
            "Available subagents:\n" + "\n".join(rows)
        )

    def register_tool(self, registry: ToolRegistry) -> ToolRegistry:
        if not self._subagents:
            return registry
        registry.register(
            name="delegate",
            permission="read",
            handler=lambda args: self.run(args["name"], args["task"]),
            description="Run a focused task with one available subagent.",
            schema={
                "type": "object",
                "properties": {
                    "name": {"type": "string", "enum": sorted(self._subagents)},
                    "task": {"type": "string"},
                },
                "required": ["name", "task"],
            },
        )
        return registry

    def run(self, name: str, task: str) -> str:
        prompt = self._subagents[name].path.read_text(encoding="utf-8")
        agent = Agent(model=self.model, tools=self.tools, system_prompt=prompt, max_steps=4)
        return agent.ask(task)

    def _discover(self) -> list[Subagent]:
        subagents_dir = self.root / self.folder
        if not subagents_dir.is_dir():
            return []
        return [self._subagent(path) for path in sorted(subagents_dir.glob("*.md"))]

    def _subagent(self, path: Path) -> Subagent:
        text = path.read_text(encoding="utf-8")
        description = _description(text, path.stem)
        return Subagent(name=path.stem, path=path, description=description)


def _description(text: str, fallback: str) -> str:
    for line in text.splitlines():
        line = line.strip()
        if line.lower().startswith("description:"):
            return line.split(":", 1)[1].strip()
    return next((line.strip("# ") for line in text.splitlines() if line.strip()), fallback)
