"""The bound on automatic usage-limit relaunches (browser-agents#2): the service suite runs from `browser_agents/`,
the root offline suite delegates to it so it covers the behaviour too."""
import subprocess
import sys
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1] / "browser_agents"


def test_usage_limit_relaunches_are_bounded():
    done = subprocess.run([sys.executable, "-m", "pytest", "-q", "tests/test_limit_relaunch_bound.py"],
                          cwd=PROJECT, text=True, capture_output=True)
    assert done.returncode == 0, done.stdout + done.stderr
