from __future__ import annotations

import argparse
from pathlib import Path

from .builtins import register_builtins
from .loop import Agent
from .prompt import assemble_prompt
from .tools import ToolRegistry


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="harness")
    parser.add_argument("-p", "--prompt", required=True)
    parser.add_argument("--root", default=".", help="project root; defaults to current working directory")
    args = parser.parse_args(argv)

    root = Path(args.root).resolve()
    agent = Agent(
        tools=register_builtins(ToolRegistry(), str(root)),
        system_prompt=assemble_prompt(str(root)),
    )
    print(agent.ask(args.prompt))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
