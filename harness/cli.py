from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .builtins import register_builtins
from .loop import Agent
from .model import model_from_env
from .prompt import assemble_prompt
from .subagents import SubagentRegistry
from .tools import ToolRegistry


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="harness")
    parser.add_argument("-p", "--prompt", required=True)
    parser.add_argument("--root", default=".", help="project root; defaults to current working directory")
    parser.add_argument("--trace", action="store_true", help="show compact agent progress on stderr")
    args = parser.parse_args(argv)

    root = Path(args.root).resolve()
    model = model_from_env()
    child_tools = register_builtins(ToolRegistry(), str(root))
    tools = register_builtins(ToolRegistry(), str(root))
    subagents = SubagentRegistry(root, model, child_tools)
    subagents.register_tool(tools)
    agent = Agent(
        model=model,
        tools=tools,
        system_prompt=assemble_prompt(str(root), extra=subagents.instructions()),
    )
    if args.trace:
        _add_trace(agent)
    print(agent.ask(args.prompt))
    return 0


def _add_trace(agent: Agent) -> None:
    def before_model(messages: list[dict], tools: list[dict]) -> None:
        print(f"🤖 model: {len(messages)} messages, {len(tools)} tools", file=sys.stderr, flush=True)

    def before_tool(tool: object, args: dict) -> None:
        print(f"🔧 {getattr(tool, 'name', 'tool')} {_clip(json.dumps(args, ensure_ascii=False))}", file=sys.stderr, flush=True)

    def after_tool(tool: object, args: dict, result: str) -> None:
        print(f"   → {_clip(result)}", file=sys.stderr, flush=True)

    agent.hooks.before_model.append(before_model)
    agent.hooks.before_tool.append(before_tool)
    agent.hooks.after_tool.append(after_tool)


def _clip(value: str, limit: int = 160) -> str:
    value = " ".join(str(value).split())
    return value if len(value) <= limit else value[:limit - 1] + "…"


if __name__ == "__main__":
    raise SystemExit(main())
