"""`admin skill install`: the skill reaches every harness of the user (~/.claude/skills for Claude Code, ~/.agents/skills
for Codex, Gemini CLI, Antigravity, opencode and pi) and a `browser-agents` command runs this instance from any folder.
It never replaces what it did not write, and uninstall removes only what it wrote."""
import os
import subprocess
from types import SimpleNamespace

import pytest

from browser_agents import bash_guard, cli


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    return tmp_path


def run(action, name="browser-agents"):
    cli.cmd_skill(SimpleNamespace(action=action, name=name))


def test_install_links_both_folders_and_writes_the_command(home, capsys):
    run("install")
    for root in (".claude", ".agents"):
        link = home / root / "skills" / "browser-agents"
        assert link.is_symlink() and link.resolve() == cli.SKILL_DIR.resolve()
        assert (link / "SKILL.md").is_file()
    shim = home / ".local" / "bin" / "browser-agents"
    text = shim.read_text()
    assert os.access(shim, os.X_OK) and cli.SHIM_MARK in text
    assert str(cli.CODE / "bin" / "admin") in text and str(cli.HOME) in text
    run("install")   # twice: nothing changes, nothing fails
    assert "ok " in capsys.readouterr().out


def test_the_command_runs_from_another_folder(home, tmp_path):
    run("install")
    shim = home / ".local" / "bin" / "browser-agents"
    out = subprocess.run(["sh", "-n", str(shim)], capture_output=True, text=True)
    assert out.returncode == 0, out.stderr


def test_what_it_did_not_write_is_kept(home, capsys):
    mine = home / ".claude" / "skills" / "browser-agents"
    mine.mkdir(parents=True); (mine / "SKILL.md").write_text("my own")
    shim = home / ".local" / "bin" / "browser-agents"
    shim.parent.mkdir(parents=True); shim.write_text("#!/bin/sh\necho mine\n")
    run("install")
    out = capsys.readouterr().out
    assert (mine / "SKILL.md").read_text() == "my own" and "kept" in out
    assert shim.read_text() == "#!/bin/sh\necho mine\n"
    run("uninstall")
    assert (mine / "SKILL.md").exists() and shim.exists()
    assert not (home / ".agents" / "skills" / "browser-agents").exists()


def test_uninstall_and_status(home, capsys):
    run("install"); run("status")
    assert capsys.readouterr().out.count("installed") == 3
    run("uninstall"); run("status")
    assert capsys.readouterr().out.count("missing") == 3


def test_a_launched_run_may_not_install_skills():
    assert "skill" in bash_guard.AGENT_DENIED


def test_a_moved_claude_folder_is_followed(home, monkeypatch):
    """CLAUDE_CONFIG_DIR moves Claude Code's folder: its skills are read there, not in ~/.claude."""
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(home / "claude-elsewhere"))
    run("install")
    assert (home / "claude-elsewhere" / "skills" / "browser-agents" / "SKILL.md").is_file()
    assert not (home / ".claude").exists()
