"""A task a terminal drives gets no AI on « Done », « Skip » or a reply (browsie#49): the service suite runs from
`browsie/`, the root offline suite delegates to it so it covers the behaviour too."""
import subprocess
import sys
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1] / "browsie"


def test_a_task_driven_from_a_terminal_gets_no_ai():
    done = subprocess.run([sys.executable, "-m", "pytest", "-q", "tests/test_terminal_drives.py"],
                          cwd=PROJECT, text=True, capture_output=True)
    assert done.returncode == 0, done.stdout + done.stderr
