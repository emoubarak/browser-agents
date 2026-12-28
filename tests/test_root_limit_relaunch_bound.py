"""The bound on automatic usage-limit relaunches (browsie#2): the service suite runs from `browsie/`,
the root offline suite delegates to it so it covers the behaviour too."""
import subprocess
import sys
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1] / "browsie"


def test_usage_limit_relaunches_are_bounded():
    done = subprocess.run([sys.executable, "-m", "pytest", "-q", "tests/test_limit_relaunch_bound.py"],
                          cwd=PROJECT, text=True, capture_output=True)
    assert done.returncode == 0, done.stdout + done.stderr
