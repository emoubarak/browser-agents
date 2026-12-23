"""tools/test-fresh keeps the whole pytest output and ends with the failing tests' names (#79): a pre-push once
refused a commit on 1 failed test whose name was lost with the output, and six relances never reproduced it."""
import shutil
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]


# test-fresh refuses to run outside its own PID namespace; some hosts (GitHub's runners) forbid user namespaces
NO_UNSHARE = subprocess.run(["unshare", "-rpf", "--mount-proc", "true"], capture_output=True).returncode != 0 \
    if shutil.which("unshare") else True


@pytest.mark.skipif(NO_UNSHARE, reason="unshare -rpf unavailable here: test-fresh refuses to run without it")
def test_test_fresh_keeps_the_output_and_names_the_failing_test(tmp_path):
    repo = tmp_path / "repo"
    for d in ("tools", "browser_agents", "tests"):
        (repo / d).mkdir(parents=True)
    shutil.copy2(REPO / "tools" / "test-fresh", repo / "tools" / "test-fresh")
    (repo / "browser_agents" / "pyproject.toml").write_text(
        '[project]\nname = "fresh-probe"\nversion = "0"\nrequires-python = ">=3.11"\ndependencies = ["pytest"]\n')
    (repo / "tests" / "test_boom.py").write_text('def test_boom():\n    assert 1 == 2, "boom"\n')
    git = ["git", "-C", str(repo)]
    subprocess.run(git + ["init", "-q"], check=True)
    subprocess.run(git + ["add", "-A"], check=True)
    subprocess.run(git + ["-c", "user.name=test", "-c", "user.email=test@example.invalid", "commit", "-qm", "x"], check=True)
    # no extra -q here: test-fresh already runs pytest -q, and -q -q would drop pytest's own count line
    r = subprocess.run([str(repo / "tools" / "test-fresh"), "tests/test_boom.py"],
                       capture_output=True, text=True, timeout=600)
    assert r.returncode != 0, r.stdout
    lines = [l for l in r.stdout.splitlines() if l.strip()]
    # the whole pytest output is kept: the failed count line is still there ...
    assert any("1 failed" in l for l in lines), r.stdout
    # ... and the last line names the failing test (#79)
    assert "tests/test_boom.py::test_boom" in lines[-1], lines[-1]