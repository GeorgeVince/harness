from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

from .tools import ToolRegistry


def register_builtins(registry: ToolRegistry, root: str = ".") -> ToolRegistry:
    base = Path(root).resolve()

    def inside(path: str) -> Path:
        p = (base / path).resolve() if not Path(path).is_absolute() else Path(path).resolve()
        try:
            p.relative_to(base)
        except ValueError:
            raise PermissionError(f"path escapes root: {path}")
        return p

    registry.register("read", "read", lambda a: _read(inside(a["path"]), a),
        "Read a text file under the project root.",
        {"type": "object", "properties": {"path": {"type": "string"}, "offset": {"type": "integer"}, "limit": {"type": "integer"}}, "required": ["path"]})

    registry.register("write", "write", lambda a: _write(inside(a["path"]), a.get("content", "")),
        "Create or overwrite a text file.",
        {"type": "object", "properties": {"path": {"type": "string"}, "content": {"type": "string"}}, "required": ["path", "content"]})

    registry.register("edit", "write", lambda a: _edit(inside(a["path"]), a["old"], a["new"]),
        "Replace one unique exact text fragment in a file.",
        {"type": "object", "properties": {"path": {"type": "string"}, "old": {"type": "string"}, "new": {"type": "string"}}, "required": ["path", "old", "new"]})

    registry.register("ls", "read", lambda a: _ls(inside(a.get("path", "."))),
        "List files/directories.",
        {"type": "object", "properties": {"path": {"type": "string"}}})

    registry.register("bash", "exec", lambda a: _bash(a["command"], base, int(a.get("timeout", 30))),
        "Run a shell command in the project root.",
        {"type": "object", "properties": {"command": {"type": "string"}, "timeout": {"type": "integer"}}, "required": ["command"]})
    return registry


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
