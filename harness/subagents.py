from __future__ import annotations

from dataclasses import dataclass

from .loop import Agent
from .model import Model
from .tools import ToolRegistry


@dataclass
class SubagentSpec:
    name: str
    prompt: str
    description: str = ""


class Subagents:
    def __init__(self, model: Model, tools: ToolRegistry) -> None:
        self.model = model
        self.tools = tools
        self.specs: dict[str, SubagentSpec] = {}

    def register(self, name: str, prompt: str, description: str = "") -> None:
        self.specs[name] = SubagentSpec(name, prompt, description)

    def run(self, name: str, task: str) -> str:
        spec = self.specs[name]
        agent = Agent(model=self.model, tools=self.tools, system_prompt=spec.prompt, max_steps=4)
        return agent.ask(task)
