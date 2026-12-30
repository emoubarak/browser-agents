"""The desktop sidebar collapse behaviour (browsie#7): the root offline suite covers it too."""
import subprocess
import sys
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1] / "browsie"


def test_sidebar_collapse_toggle_and_persistence():
    done = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "tests/test_sidebar_collapse.py"],
        cwd=PROJECT,
        text=True,
        capture_output=True,
    )
    assert done.returncode == 0, done.stdout + done.stderr
