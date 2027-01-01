"""A sandboxed opencode or pi run leaves out the person's global instructions (browsie#36): the service suite runs
from `browsie/`, the root offline suite delegates to it so it covers the behaviour too."""
import subprocess
import sys
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1] / "browsie"


def test_sandboxed_opencode_and_pi_runs_leave_out_the_global_instructions():
    done = subprocess.run([sys.executable, "-m", "pytest", "-q", "tests/test_instructions_above.py"],
                          cwd=PROJECT, text=True, capture_output=True)
    assert done.returncode == 0, done.stdout + done.stderr
