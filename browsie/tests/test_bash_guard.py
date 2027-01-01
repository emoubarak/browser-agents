"""The PreToolUse hook of « Lancer avec » runs (bash_guard.py): one bin/admin command, nothing the host shell would
run around it; anything goes inside single quotes (it reaches the task's terminal untouched)."""
import json
import subprocess
import sys

import pytest

from browsie import bash_guard, launcher


@pytest.mark.parametrize("cmd", [
    "bin/admin task show 12",
    "bin/admin exec 12 -- 'curl -s https://x.y | head; echo $(id -un) > f && cat f'",
    'bin/admin task log 12 "IP du navigateur : 203.0.113.14 (identiques)"',
    "bin/admin read 12 https://example.com/a?b=1",
    "bin/admin exec 12 -- echo it\\'s",
    "bin/admin read 12 https://example.com/recherche?q=clio",
    "bin/admin exec 12 -- 'ls /files/*.png ~/x'",
    'bin/admin type 12 "Ligne un.\nLigne deux : pourquoi pas ?"',
    'bin/admin task result 12 "# Titre au début\n\n\\## Les meilleures\n| # | Prix |"',
])
def test_allowed(cmd):
    assert bash_guard.problem(cmd) is None


@pytest.mark.parametrize("cmd", [
    "bin/admin exec 12 -- echo $(id -un)",
    "bin/admin exec 12 -- echo `id -un`",
    'bin/admin exec 12 -- "echo $(cat .env)"',
    "bin/admin task show 12 | head",
    "bin/admin task show 12; cat ~/.ssh/id_ed25519",
    "bin/admin task show 12 && id",
    "bin/admin task show 12 > /tmp/x",
    "bin/admin task show 12 &",
    "bin/admin task show 12\nid",
    "cat .env",
    "bin/adminx",
    "bin/admin exec 12 -- 'unterminated",
    "bin/admin exec 12 -- echo ~/.ssh/id_ed25519",
    "bin/admin exec 12 -- echo /home/*/.env",
    "bin/admin exec 12 -- cat /etc/pass[w]d",
    "bin/admin exec 12 -- ls ?",
])
def test_refused(cmd):
    assert bash_guard.problem(cmd)


def test_the_hook_exits_2_with_a_reason():
    run = lambda cmd: subprocess.run([sys.executable, "-I", bash_guard.__file__], input=json.dumps(
        {"tool_name": "Bash", "tool_input": {"command": cmd}}), capture_output=True, text=True)
    bad, good = run("bin/admin exec 3 -- echo $(id -un)"), run("bin/admin exec 3 -- 'echo $(id -un)'")
    assert bad.returncode == 2 and "Refusé" in bad.stderr
    assert good.returncode == 0


def test_launched_runs_carry_the_hook():
    cmd = launcher.command(7, "sonnet")
    settings = json.loads(cmd[cmd.index("--settings") + 1])
    hook = settings["hooks"]["PreToolUse"][0]
    assert hook["matcher"] == "Bash" and "bash_guard.py" in hook["hooks"][0]["command"]


@pytest.mark.parametrize("cmd", [
    'bin/admin task result 12 "Titre\n\n## Les meilleures"',
    "bin/admin task result 12 'Titre\n  # Limites'",
    'bin/admin type 12 "Mon post\n#LocalLLaMA"',
])
def test_a_quoted_heading_line_is_refused_with_the_way_out(cmd):
    """Claude Code refuses these in « don't ask » mode without a word (task 139, 2026-10-10): the hook says why and how."""
    assert bash_guard.problem(cmd) == bash_guard.HEADING


def test_admin_gives_the_heading_back():
    from browsie import cli
    assert cli.arg_text("Titre\n\n\\## Les meilleures\n  \\# Limites\nprix \\# 3") == "Titre\n\n## Les meilleures\n  # Limites\nprix \\# 3"


def test_a_run_writes_only_its_inbox_and_admin_reads_it_once(tmp_path, monkeypatch):
    from browsie import cli
    cmd = launcher.command(7, "sonnet")
    assert cmd[cmd.index("--tools") + 1] == "Bash,Write" and f"Edit(/{launcher.inbox(7)}/**)" in cmd
    agy_settings = json.loads(launcher.command(7)[launcher.command(7).index("--settings") + 1])
    assert f"write_file({launcher.inbox(7)})" in agy_settings["permissions"]["allow"]
    monkeypatch.setenv("BROWSIE_AGENT", "1")
    monkeypatch.setattr(cli, "DATA", tmp_path)
    box = tmp_path / "inbox" / "7"
    box.mkdir(parents=True)
    (box / "r.md").write_text("# Titre\n\n## Les meilleures\nrien d'utile")
    assert cli.arg_text(f"@{box / 'r.md'}") == "# Titre\n\n## Les meilleures\nrien d'utile" and not (box / "r.md").exists()
    assert cli.arg_text(f"@{box / 'r.md'}").startswith("# Titre")   # the same command again, after a refusal: the same text
    (box / "r.md").write_text("new")                                # the name written again: the new text
    assert cli.arg_text(f"@{box / 'r.md'}") == "new" == cli.arg_text(f"@{box / 'r.md'}")
    with pytest.raises(SystemExit, match="no such file"):           # never written: said, not stored as the answer
        cli.arg_text(f"@{box / 'absent.md'}")
    (tmp_path / "secret").write_text("x")
    assert cli.arg_text(f"@{tmp_path / 'secret'}") == f"@{tmp_path / 'secret'}"             # outside the inbox: text
    assert cli.arg_text(f"@{box}/../../secret") == f"@{box}/../../secret"


def test_a_sandboxed_run_leaves_out_the_instructions_above_its_folder(tmpdb):
    """~/browsie sits in the home folder: Claude Code read ~/.claude/CLAUDE.md as the project's (an English question was
    answered in French). « My Claude » keeps them."""
    cmd = launcher.command(7, "haiku")
    out = json.loads(cmd[cmd.index("--settings") + 1])["claudeMdExcludes"]
    home = launcher.HOME.parent
    assert str(home / ".claude/CLAUDE.md") in out and str(home / "CLAUDE.md") in out
    assert str(launcher.HOME / "CLAUDE.md") not in out
    assert "--settings" not in launcher.command(7, "haiku-moi")
