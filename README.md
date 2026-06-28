# Harness

A dependency-free LLM agent harness built as a learning exercise. It is intentionally small, boring Python that shows the moving parts of an agent loop without hiding them behind frameworks.

## Capabilities

- OpenAI-compatible chat completion support, including local servers via `OPENAI_BASE_URL`
- Tool calling with built-in `read`, `write`, `edit`, `ls`, `bash`, `checkpoint`, `done`, and `load_skill` tools
- Path confinement for file tools so the agent stays inside the project root
- Simple permission modes, including automatic approval, interactive approval, and write/exec denial
- JSONL session logging and automatic resume from `$HARNESS_HOME/.sessions/<folder-name>`
- Context compaction with an LLM summary while keeping raw JSONL history
- Project instructions from `AGENTS.md`
- Progressive skill loading from a local `skills/` folder
- CLI tracing for model calls, tool calls, and compaction progress
- Checkpoint files in `.harness/checkpoints/` for partial and final progress

## Install

```bash
cd /workspace/harness
uv venv .venv
uv pip install -p .venv/bin/python -e .
ln -sf /workspace/harness/.venv/bin/harness /usr/local/bin/harness
```

## Use

```bash
harness -p "instructions go here"
```

Sessions auto-resume from JSONL at `$HARNESS_HOME/.sessions/<folder-name>`. `HARNESS_HOME` defaults to `/workspace`.

Long contexts are compacted with an LLM summary. Raw JSONL history is kept, and resumes start from the latest compaction snapshot.

## Use Qwen on the box

```bash
HARNESS_PROVIDER=openai \
OPENAI_BASE_URL=http://127.0.0.1:8000/v1 \
OPENAI_MODEL=qwen3.6-27b \
HARNESS_YOLO=1 \
harness -p "Read TASK.md and complete the task." --trace
```
