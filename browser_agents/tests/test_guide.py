"""`admin guide`: the skill's side sheets. A launched run (Claude Code: Bash(bin/admin) and Write only) can read them no
other way, so every sheet SKILL.md names must print, inside a run too, and nothing else than a sheet may."""
import re
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from browser_agents import bash_guard, cli

ROOT = Path(__file__).resolve().parents[2]
SKILL = (ROOT / ".claude" / "skills" / "browser-agents" / "SKILL.md").read_text(encoding="utf-8")
SHEETS = {f.stem for f in cli.GUIDES.glob("*.md")}


def test_every_sheet_is_named_in_the_skill_and_exists():
    named = set(re.findall(r"bin/admin guide ([a-z-]+)", SKILL))
    assert named == SHEETS


@pytest.mark.parametrize("topic", sorted(SHEETS))
def test_a_sheet_prints_and_passes_the_guard_of_a_run(topic, capsys, monkeypatch):
    assert bash_guard.problem(f"bin/admin guide {topic}") is None
    monkeypatch.setenv("BROWSER_AGENTS_AGENT", "1")
    a = SimpleNamespace(cmd="guide", topic=topic)
    cli.agent_gate(a)
    cli.cmd_guide(a)
    assert capsys.readouterr().out == (cli.GUIDES / f"{topic}.md").read_text(encoding="utf-8")


def test_no_topic_lists_them(capsys):
    cli.cmd_guide(SimpleNamespace(cmd="guide", topic=None))
    assert {x.split(":")[0] for x in capsys.readouterr().out.splitlines()} == SHEETS


@pytest.mark.parametrize("topic", ["../SKILL", "/etc/passwd", "tiktok.md", "nope"])
def test_a_path_or_an_unknown_name_is_refused(topic):
    with pytest.raises(SystemExit):
        cli.cmd_guide(SimpleNamespace(cmd="guide", topic=topic))


def test_from_the_command_line():
    out = subprocess.run([sys.executable, "-m", "browser_agents.cli", "guide", "leboncoin"], cwd=ROOT / "browser_agents",
                         capture_output=True, text=True, timeout=30)
    assert out.returncode == 0 and "searchData" in out.stdout, out.stderr
