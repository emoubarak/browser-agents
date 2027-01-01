"""A sandboxed opencode or pi run leaves out the person's global instructions (browsie#36), as a Claude run does
(test_bash_guard.py). Fake harnesses: they record what they were started with, not what the real programs then read."""
import time
from pathlib import Path

import pytest

from browsie import brain, launcher, service


@pytest.fixture
def run_fake(tmpdb, tmp_path, monkeypatch):
    """Run a task on a fake `opencode` or `pi`, in an instance of its own: what it got as arguments and environment."""
    tmpdb.execute("insert into identities (name,cdp_port,novnc_port,created_at) values ('p',9301,6301,?)", (time.time(),))
    tmpdb.commit()
    instance = tmp_path / "instance"
    instance.mkdir()
    monkeypatch.setattr(launcher, "HOME", instance)
    monkeypatch.setattr(launcher, "LOGS", tmp_path / "logs")
    monkeypatch.setattr(launcher, "_has_node", lambda path: True)
    monkeypatch.setattr(launcher, "local_models", lambda: {"qwen-x": {"label": "Qwen X"}})
    monkeypatch.setattr(brain, "api_key", lambda: "k")
    monkeypatch.setattr("browsie.cli.notify", lambda *a, **k: None)
    monkeypatch.setenv("LOCAL_MODEL_URL", "http://127.0.0.1:9/")
    monkeypatch.setenv("LOCAL_MODEL", "qwen-x")
    monkeypatch.setenv("PI_CODING_AGENT_DIR", str(tmp_path / "pi-conf"))
    fake = tmp_path / "fake-harness"
    fake.write_text('#!/bin/sh\nd=$(dirname "$0")\nprintf \'%s\\n\' "$@" > "$d/args.txt"\n'
                    'printf \'%s\\n\' "$XDG_CONFIG_HOME" "$OPENCODE_DISABLE_CLAUDE_CODE_PROMPT" > "$d/env.txt"\necho ok\n')
    fake.chmod(0o755)
    monkeypatch.setenv("OPENCODE_BIN", str(fake))
    monkeypatch.setenv("PI_BIN", str(fake))

    def run(engine):
        tid = service.add_task(tmpdb, "p", "Read the prices")
        tmpdb.execute("update tasks set launch_engine=? where id=?", (engine, tid))
        tmpdb.commit()
        assert launcher.run(tid) == 0
        return (tmp_path / "args.txt").read_text(), (tmp_path / "env.txt").read_text().splitlines()
    return run


def test_a_sandboxed_opencode_run_leaves_out_the_global_instructions(run_fake, tmp_path, monkeypatch):
    user = tmp_path / "user-config"
    (user / "opencode").mkdir(parents=True)
    (user / "opencode" / "AGENTS.md").write_text("Always answer in French.")
    (user / "opencode" / "opencode.json").write_text('{"model": "a/b"}')
    (user / "other-tool").mkdir()
    monkeypatch.setenv("XDG_CONFIG_HOME", str(user))
    for _ in range(2):   # the second run finds the links of the first
        _, (config, no_claude_md) = run_fake("deepseek")
    config = Path(config)
    assert config != user and no_claude_md == "1"
    assert not (config / "opencode" / "AGENTS.md").exists()
    assert (config / "opencode" / "opencode.json").read_text() == '{"model": "a/b"}'   # their providers and models stay
    assert (config / "other-tool").is_dir()   # the run's commands find the rest of the configuration
    assert (user / "opencode" / "AGENTS.md").read_text() == "Always answer in French."   # theirs is untouched


def test_a_sandboxed_pi_run_keeps_only_the_instructions_of_its_instance(run_fake, tmp_path):
    (tmp_path / "CLAUDE.md").write_text("Always answer in French.")   # above the instance
    (tmp_path / "instance" / "CLAUDE.md").write_text("- Prices in euros.")
    args, _ = run_fake("qwen-x")
    assert "--no-context-files" in args.splitlines()
    assert "Prices in euros." in args and "answer in French" not in args
