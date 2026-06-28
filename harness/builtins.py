from __future__ import annotations

import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .skills import SkillRegistry
from .tools import ToolRegistry


def register_builtins(registry: ToolRegistry, root: str = ".") -> ToolRegistry:
    base = Path(root).resolve()

    def resolve_path(path: str) -> Path:
        p = (base / path).resolve() if not Path(path).is_absolute() else Path(path).resolve()
        try:
            p.relative_to(base)
        except ValueError:
            raise PermissionError(f"path escapes root: {path}")
        return p

    def schema(properties: dict[str, dict], required: list[str] | None = None) -> dict:
        out = {"type": "object", "properties": properties}
        if required:
            out["required"] = required
        return out

    registry.register(
        name="read",
        permission="read",
        handler=lambda args: _read(resolve_path(args["path"]), args),
        description="Read a text file under the project root.",
        schema=schema({"path": {"type": "string"}, "offset": {"type": "integer"}, "limit": {"type": "integer"}}, ["path"]),
    )
    registry.register(
        name="write",
        permission="write",
        handler=lambda args: _write(resolve_path(args["path"]), args.get("content", "")),
        description="Create or overwrite a text file.",
        schema=schema({"path": {"type": "string"}, "content": {"type": "string"}}, ["path", "content"]),
    )
    registry.register(
        name="edit",
        permission="write",
        handler=lambda args: _edit(resolve_path(args["path"]), args["old"], args["new"]),
        description="Replace one unique exact text fragment in a file.",
        schema=schema({"path": {"type": "string"}, "old": {"type": "string"}, "new": {"type": "string"}}, ["path", "old", "new"]),
    )
    registry.register(
        name="ls",
        permission="read",
        handler=lambda args: _ls(resolve_path(args.get("path", "."))),
        description="List files/directories.",
        schema=schema({"path": {"type": "string"}}),
    )
    registry.register(
        name="bash",
        permission="exec",
        handler=lambda args: _bash(args["command"], base, int(args.get("timeout", 30))),
        description="Run a shell command in the project root.",
        schema=schema({"command": {"type": "string"}, "timeout": {"type": "integer"}}, ["command"]),
    )
    registry.register(
        name="checkpoint",
        permission="read",
        handler=lambda args: _checkpoint(base, args.get("summary") or "Checkpoint."),
        description=(
            "Write a progress checkpoint to .harness/checkpoints/<timestamp>.md, then continue working. "
            "Use this during long tasks after meaningful progress, when blocked, or before trying a new approach. "
            "The summary should cover work completed, work left to do, and current issues."
        ),
        schema=schema({
            "summary": {
                "type": "string",
                "description": "Work completed, work left to do, current issues, and next step.",
            }
        }, ["summary"]),
    )
    registry.register(
        name="done",
        permission="read",
        handler=lambda args: _done(base, args.get("summary") or "Done."),
        description=(
            "Finish the run only after TASK.md in the project root has been read and completed. "
            "This writes the final checkpoint to .harness/checkpoints/<timestamp>.md. "
            "The summary must cover work completed, work left to do, and current issues. "
            "Analyse previous checkpoint files, spot patterns/reasons for stopping, and suggest one possible out-of-the-box solution."
        ),
        schema=schema({
            "summary": {
                "type": "string",
                "description": "Work completed, work left, current issues, checkpoint-stop patterns, and one out-of-the-box solution.",
            }
        }, ["summary"]),
    )
    SkillRegistry(base).register_tool(registry)
    return registry


def _checkpoint(base: Path, summary: str) -> str:
    path = _write_checkpoint(base, summary)
    return f"Checkpoint written: {path.relative_to(base).as_posix()}"


def _done(base: Path, summary: str) -> str:
    path = _write_checkpoint(base, summary)
    return f"{summary}\n\nCheckpoint written: {path.relative_to(base).as_posix()}"


def _write_checkpoint(base: Path, summary: str) -> Path:
    checkpoint_dir = base / ".harness" / "checkpoints"
    checkpoint_dir.mkdir(parents=True, exist_ok=True)
    path = checkpoint_dir / f"{datetime.now(timezone.utc):%Y%m%d-%H%M%S-%fZ}.md"
    path.write_text(summary.rstrip() + "\n", encoding="utf-8")
    return path


def _read(path: Path, args: dict[str, Any]) -> str:
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()
    off = max(int(args.get("offset", 1)), 1) - 1
    lim = int(args.get("limit", 200))
    chunk = lines[off:off + lim]
    suffix = "\n...truncated..." if off + lim < len(lines) else ""
    return "\n".join(chunk) + suffix


def _write(path: Path, content: str) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return f"wrote {path}"


def _edit(path: Path, old: str, new: str) -> str:
    text = path.read_text(encoding="utf-8")
    count = text.count(old)
    if count != 1:
        raise ValueError(f"edit target must occur exactly once, found {count}")
    path.write_text(text.replace(old, new, 1), encoding="utf-8")
    return f"edited {path}"


def _ls(path: Path) -> str:
    if path.is_file():
        return str(path)
    rows = []
    for p in sorted(path.iterdir()):
        rows.append(("d " if p.is_dir() else "f ") + p.name)
    return "\n".join(rows)


def _bash(command: str, cwd: Path, timeout: int) -> str:
    cp = subprocess.run(command, shell=True, cwd=cwd, capture_output=True, text=True, timeout=timeout)
    out = (cp.stdout or "") + (cp.stderr or "")
    if len(out) > 12000:
        out = out[-12000:] + "\n...truncated..."
    return f"exit {cp.returncode}\n{out}"
