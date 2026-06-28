from harness import Agent, ContextManager, OpenAIChatModel, PermissionManager, ScriptedModel, SubagentRegistry, ToolRegistry, assemble_prompt, model_from_env, register_builtins
from harness.cli import main


def test_tool_registry_runs_handler():
    reg = ToolRegistry()
    reg.register("double", "read", lambda a: a["x"] * 2, "double x")
    assert reg.run("double", {"x": 3}) == 6
    assert reg.descriptors()[0]["name"] == "double"


def test_agent_tool_loop_edits_file(tmp_path):
    (tmp_path / "a.txt").write_text("hello old", encoding="utf-8")
    model = ScriptedModel([
        {"role": "assistant", "content": "", "tool_calls": [
            {"id": "c1", "name": "edit", "arguments": {"path": "a.txt", "old": "old", "new": "new"}}
        ]},
        {"role": "assistant", "content": "done"},
    ])
    tools = register_builtins(ToolRegistry(), str(tmp_path))
    agent = Agent(model=model, tools=tools, system_prompt="test")
    assert agent.ask("change it") == "done"
    assert (tmp_path / "a.txt").read_text(encoding="utf-8") == "hello new"


def test_permissions_deny_writes(tmp_path):
    (tmp_path / "a.txt").write_text("x", encoding="utf-8")
    model = ScriptedModel([
        {"role": "assistant", "content": "", "tool_calls": [
            {"id": "c1", "name": "write", "arguments": {"path": "a.txt", "content": "y"}}
        ]},
        {"role": "assistant", "content": "blocked"},
    ])
    agent = Agent(
        model=model,
        tools=register_builtins(ToolRegistry(), str(tmp_path)),
        permissions=PermissionManager(mode="deny_writes"),
        system_prompt="test",
    )
    assert agent.ask("write") == "blocked"
    assert (tmp_path / "a.txt").read_text(encoding="utf-8") == "x"
    assert "permission denied" in agent.messages[-2]["content"]


def test_context_compacts_old_messages():
    ctx = ContextManager(compact_threshold=5, keep_recent=2)
    msgs = [{"role": "system", "content": "sys"}] + [{"role": "user", "content": str(i)} for i in range(6)]
    compacted = ctx.compact_if_needed(msgs)
    assert compacted[0]["content"] == "sys"
    assert "Earlier conversation summary" in compacted[1]["content"]
    assert [m["content"] for m in compacted[-2:]] == ["4", "5"]


def test_builtin_path_confinement(tmp_path):
    agent = Agent(
        model=ScriptedModel([
            {"role": "assistant", "content": "", "tool_calls": [
                {"id": "c", "name": "read", "arguments": {"path": "../nope"}}
            ]},
            {"role": "assistant", "content": "ok"},
        ]),
        tools=register_builtins(ToolRegistry(), str(tmp_path)),
        system_prompt="test",
    )
    agent.ask("escape")
    assert "path escapes root" in agent.messages[-2]["content"]


def test_openai_base_url_can_point_localhost(monkeypatch):
    monkeypatch.setenv("HARNESS_PROVIDER", "openai")
    monkeypatch.setenv("OPENAI_BASE_URL", "http://localhost:8000/v1")
    model = model_from_env()
    assert isinstance(model, OpenAIChatModel)
    assert model._chat_url() == "http://localhost:8000/v1/chat/completions"


def test_cli_prompt_uses_current_dir(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    assert main(["-p", "hello"]) == 0
    assert capsys.readouterr().out == "Done.\n"


def test_cli_trace_prints_progress(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    assert main(["-p", "hello", "--trace"]) == 0
    captured = capsys.readouterr()
    assert captured.out == "Done.\n"
    assert "model:" in captured.err


def test_skills_are_progressively_disclosed(tmp_path):
    skills_dir = tmp_path / "skills"
    skills_dir.mkdir()
    (skills_dir / "debug.md").write_text(
        "# Debug\n\ndescription: Use when tests fail.\n\nSECRET detailed steps\n",
        encoding="utf-8",
    )

    prompt = assemble_prompt(str(tmp_path))
    assert "load_skill" in prompt
    assert "debug: Use when tests fail." in prompt
    assert "SECRET" not in prompt

    tools = register_builtins(ToolRegistry(), str(tmp_path))
    assert "SECRET detailed steps" in tools.run("load_skill", {"name": "debug"})


def test_subagents_are_delegated_to(tmp_path):
    subagents_dir = tmp_path / "subagents"
    subagents_dir.mkdir()
    (subagents_dir / "reviewer.md").write_text(
        "# Reviewer\n\ndescription: Reviews changes.\n\nSECRET reviewer prompt\n",
        encoding="utf-8",
    )
    model = ScriptedModel([{"role": "assistant", "content": "reviewed"}])
    subagents = SubagentRegistry(tmp_path, model, register_builtins(ToolRegistry(), str(tmp_path)))

    assert "orchestrator" in subagents.instructions()
    assert "reviewer: Reviews changes." in subagents.instructions()
    assert "SECRET" not in subagents.instructions()

    tools = subagents.register_tool(ToolRegistry())
    assert tools.run("delegate", {"name": "reviewer", "task": "check this"}) == "reviewed"
