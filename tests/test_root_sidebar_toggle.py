"""The desktop sidebar toggle (browsie#7): the back-office UI test runs from `browsie/`,
the root offline suite delegates to it so it covers the behaviour too."""
import subprocess
import sys
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1] / "browsie"


def test_sidebar_toggle_and_persistence():
    done = subprocess.run([sys.executable, "-m", "pytest", "-q", "tests/test_sidebar_toggle.py"],
                          cwd=PROJECT, text=True, capture_output=True)
    assert done.returncode == 0, done.stdout + done.stderr
