from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from harness import Agent, ScriptedModel, ToolRegistry, register_builtins

model = ScriptedModel([
    {"role": "assistant", "content": "I'll inspect the file.", "tool_calls": [
        {"id": "1", "name": "read", "arguments": {"path": "main.py"}}
    ]},
    {"role": "assistant", "content": "Found the bug; applying a minimal edit.", "tool_calls": [
        {"id": "2", "name": "edit", "arguments": {"path": "main.py", "old": "return a - b", "new": "return a + b"}}
    ]},
    {"role": "assistant", "content": "Now I'll run tests.", "tool_calls": [
        {"id": "3", "name": "bash", "arguments": {"command": "python -m pytest -q", "timeout": 20}}
    ]},
    {"role": "assistant", "content": "Fixed demo/main.py and tests pass."},
])

root = Path(__file__).parent
agent = Agent(model=model, tools=register_builtins(ToolRegistry(), str(root)), system_prompt="Demo coding agent")
print(agent.ask("Fix the failing add function."))
