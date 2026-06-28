import pytest

from harness import Agent, ContextManager, JsonlSession, OpenAIChatModel, PermissionManager, ScriptedModel, ToolRegistry, assemble_prompt, model_from_env, register_builtins
from harness.cli import main


@pytest.fixture(autouse=True)
def harness_home(tmp_path, monkeypatch):
    monkeypatch.setenv("HARNESS_HOME", str(tmp_path / "home"))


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
        {"role": "assistant", "content": "", "tool_calls": [
            {"id": "done", "name": "done", "arguments": {"summary": "done"}}
        ]},
    ])
    tools = register_builtins(ToolRegistry(), str(tmp_path))
    agent = Agent(model=model, tools=tools, system_prompt="test")
    assert agent.ask("change it").startswith("done\n\nCheckpoint written: .harness/checkpoints/")
    assert (tmp_path / "a.txt").read_text(encoding="utf-8") == "hello new"


def test_done_tool_description_requests_checkpoint_summary(tmp_path):
    done = register_builtins(ToolRegistry(), str(tmp_path)).require("done").descriptor()

    assert "final checkpoint" in done["description"]
    assert "work completed" in done["description"]
    assert "work left to do" in done["description"]
    assert "previous checkpoint files" in done["description"]
    assert "out-of-the-box solution" in done["description"]


def test_checkpoint_tool_writes_progress_without_finishing(tmp_path):
    tools = register_builtins(ToolRegistry(), str(tmp_path))

    result = tools.run("checkpoint", {"summary": "halfway"})
    checkpoints = list((tmp_path / ".harness" / "checkpoints").glob("*.md"))

    assert result.startswith("Checkpoint written: .harness/checkpoints/")
    assert len(checkpoints) == 1
    assert checkpoints[0].read_text(encoding="utf-8") == "halfway\n"


def test_done_tool_writes_checkpoint_file(tmp_path):
    tools = register_builtins(ToolRegistry(), str(tmp_path))

    result = tools.run("done", {"summary": "finished"})
    checkpoints = list((tmp_path / ".harness" / "checkpoints").glob("*.md"))

    assert result.startswith("finished\n\nCheckpoint written: .harness/checkpoints/")
    assert len(checkpoints) == 1
    assert checkpoints[0].read_text(encoding="utf-8") == "finished\n"


def test_done_tool_prevents_plain_text_finish(tmp_path):
    (tmp_path / "TASK.md").write_text("change a.txt", encoding="utf-8")
    model = ScriptedModel([
        {"role": "assistant", "content": "premature"},
        {"role": "assistant", "content": "", "tool_calls": [
            {"id": "done", "name": "done", "arguments": {"summary": "finished TASK.md"}}
        ]},
    ])
    agent = Agent(model=model, tools=register_builtins(ToolRegistry(), str(tmp_path)), system_prompt="test")

    assert agent.ask("do TASK.md").startswith("finished TASK.md\n\nCheckpoint written: .harness/checkpoints/")
    assert agent.messages[3]["content"] == "Continue working. Do not finish with plain text; call done only after TASK.md is complete."


def test_permissions_deny_writes(tmp_path):
    (tmp_path / "a.txt").write_text("x", encoding="utf-8")
    model = ScriptedModel([
        {"role": "assistant", "content": "", "tool_calls": [
            {"id": "c1", "name": "write", "arguments": {"path": "a.txt", "content": "y"}}
        ]},
        {"role": "assistant", "content": "", "tool_calls": [
            {"id": "done", "name": "done", "arguments": {"summary": "blocked"}}
        ]},
    ])
    agent = Agent(
        model=model,
        tools=register_builtins(ToolRegistry(), str(tmp_path)),
        permissions=PermissionManager(mode="deny_writes"),
        system_prompt="test",
    )
    assert agent.ask("write").startswith("blocked\n\nCheckpoint written: .harness/checkpoints/")
    assert (tmp_path / "a.txt").read_text(encoding="utf-8") == "x"
    assert any("permission denied" in m.get("content", "") for m in agent.messages)


def test_context_compacts_old_messages():
    ctx = ContextManager(compact_threshold=5, keep_recent=2)
    msgs = [{"role": "system", "content": "sys"}] + [{"role": "user", "content": str(i)} for i in range(6)]
    compacted = ctx.compact_if_needed(msgs, ScriptedModel([{"role": "assistant", "content": "summary"}]))
    assert compacted[0]["content"] == "sys"
    assert compacted[1]["role"] == "user"
    assert compacted[1]["content"] == "Earlier conversation summary:\nsummary"
    assert [m["content"] for m in compacted[-2:]] == ["4", "5"]


def test_context_drops_orphan_leading_tool_after_compaction():
    ctx = ContextManager(compact_threshold=5, keep_recent=2)
    msgs = [{"role": "system", "content": "sys"}] + [{"role": "user", "content": str(i)} for i in range(4)] + [{"role": "tool", "content": "orphan"}, {"role": "user", "content": "new"}]
    compacted = ctx.compact_if_needed(msgs, ScriptedModel([{"role": "assistant", "content": "summary"}]))
    assert [m["role"] for m in compacted] == ["system", "user", "user"]


def test_builtin_path_confinement(tmp_path):
    agent = Agent(
        model=ScriptedModel([
            {"role": "assistant", "content": "", "tool_calls": [
                {"id": "c", "name": "read", "arguments": {"path": "../nope"}}
            ]},
            {"role": "assistant", "content": "", "tool_calls": [
                {"id": "done", "name": "done", "arguments": {"summary": "ok"}}
            ]},
        ]),
        tools=register_builtins(ToolRegistry(), str(tmp_path)),
        system_prompt="test",
    )
    agent.ask("escape")
    assert any("path escapes root" in m.get("content", "") for m in agent.messages)


def test_default_session_uses_harness_home_and_folder(tmp_path):
    root = tmp_path / "project"
    root.mkdir()
    session = JsonlSession.for_root(root)
    session.log("user", "hi")

    assert session.file() == tmp_path / "home" / ".sessions" / "project"
    assert session.load()[0]["data"] == "hi"


def test_agent_auto_resumes_session(tmp_path):
    session = JsonlSession(str(tmp_path / "session.jsonl"))
    session.log("user", "old question")
    session.log("assistant", {"role": "assistant", "content": "old answer"})

    agent = Agent(model=ScriptedModel(), session=session, system_prompt="sys")

    assert [m["role"] for m in agent.messages] == ["system", "user", "assistant"]
    assert agent.messages[-1]["content"] == "old answer"


def test_session_resumes_from_latest_compaction(tmp_path):
    session = JsonlSession(str(tmp_path / "session.jsonl"))
    session.log("user", "old question")
    session.log("assistant", {"role": "assistant", "content": "old answer"})
    session.log("compaction", {"messages": [{"role": "user", "content": "Earlier conversation summary:\nsummary"}]})
    session.log("user", "after")

    assert session.messages() == [
        {"role": "user", "content": "Earlier conversation summary:\nsummary"},
        {"role": "user", "content": "after"},
    ]


def test_agent_compaction_hooks_fire(tmp_path):
    seen = []
    agent = Agent(
        model=ScriptedModel([
            {"role": "assistant", "content": "compact summary"},
            {"role": "assistant", "content": "answer"},
        ]),
        context=ContextManager(compact_threshold=2, keep_recent=1),
        system_prompt="sys",
        max_steps=1,
        messages=[{"role": "system", "content": "sys"}, {"role": "user", "content": "old"}],
    )
    agent.hooks.before_compaction.append(lambda **kw: seen.append(("before", kw["tokens_before"])))
    agent.hooks.after_compaction.append(lambda **kw: seen.append(("after", kw["result"].summary)))

    assert agent.ask("new") == "answer"
    assert seen == [("before", 3), ("after", "compact summary")]


def test_agent_logs_llm_compaction(tmp_path):
    session = JsonlSession(str(tmp_path / "session.jsonl"))
    session.log("user", "old question")
    session.log("assistant", {"role": "assistant", "content": "old answer"})
    agent = Agent(
        model=ScriptedModel([
            {"role": "assistant", "content": "compact summary"},
            {"role": "assistant", "content": "new answer"},
        ]),
        context=ContextManager(compact_threshold=3, keep_recent=1),
        session=session,
        system_prompt="sys",
        max_steps=1,
    )

    assert agent.ask("new question") == "new answer"
    compactions = [r for r in session.load() if r["event"] == "compaction"]
    assert compactions[-1]["data"]["version"] == 1
    assert compactions[-1]["data"]["summary"] == "compact summary"
    assert session.messages()[0]["content"] == "Earlier conversation summary:\ncompact summary"


def test_openai_base_url_can_point_localhost(monkeypatch):
    monkeypatch.setenv("HARNESS_PROVIDER", "openai")
    monkeypatch.setenv("OPENAI_BASE_URL", "http://localhost:8000/v1")
    model = model_from_env()
    assert isinstance(model, OpenAIChatModel)
    assert model._chat_url() == "http://localhost:8000/v1/chat/completions"


def test_cli_version(capsys):
    with pytest.raises(SystemExit) as exc:
        main(["--version"])
    assert exc.value.code == 0
    assert capsys.readouterr().out == "harness 0.1\n"


def test_cli_short_version(capsys):
    with pytest.raises(SystemExit) as exc:
        main(["-V"])
    assert exc.value.code == 0
    assert capsys.readouterr().out == "harness 0.1\n"


def test_cli_prompt_uses_current_dir(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    assert main(["-p", "hello"]) == 0
    assert capsys.readouterr().out.startswith("Done.\n\nCheckpoint written: .harness/checkpoints/")


def test_cli_trace_prints_progress(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    assert main(["-p", "hello", "--trace"]) == 0
    captured = capsys.readouterr()
    assert captured.out.startswith("Done.\n\nCheckpoint written: .harness/checkpoints/")
    assert "model:" in captured.err


def test_yolo_env_disables_max_steps(tmp_path, monkeypatch):
    monkeypatch.setenv("HARNESS_YOLO", "1")
    replies = [
        {"role": "assistant", "content": "", "tool_calls": [
            {"id": str(i), "name": "ls", "arguments": {"path": "."}}
        ]}
        for i in range(9)
    ] + [{"role": "assistant", "content": "", "tool_calls": [
        {"id": "done", "name": "done", "arguments": {"summary": "done"}}
    ]}]
    agent = Agent(
        model=ScriptedModel(replies),
        tools=register_builtins(ToolRegistry(), str(tmp_path)),
        system_prompt="test",
    )
    assert agent.max_steps is None
    assert agent.ask("go").startswith("done\n\nCheckpoint written: .harness/checkpoints/")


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
