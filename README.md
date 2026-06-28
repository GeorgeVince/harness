# Harness

Install on the box:

```bash
cd /workspace/harness
uv venv .venv
uv pip install -p .venv/bin/python -e .
ln -sf /workspace/harness/.venv/bin/harness /usr/local/bin/harness
```

Use it:

```bash
harness -p "instructions go here"
```

Sessions auto-resume from JSONL at `$HARNESS_HOME/.sessions/<folder-name>`; `HARNESS_HOME` defaults to `/workspace`.

Use Qwen on the box:

```bash
HARNESS_PROVIDER=openai \
OPENAI_BASE_URL=http://127.0.0.1:8000/v1 \
OPENAI_MODEL=qwen3.6-27b \
HARNESS_YOLO=1 \
harness -p "Read TASK.md and complete the task." --trace
```
