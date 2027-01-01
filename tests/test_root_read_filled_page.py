"""A filled kept page is not loaded again (browsie#35): the root offline suite covers it too."""
import subprocess
import sys
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1] / "browsie"


def test_a_filled_kept_page_is_not_loaded_again():
    done = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "tests/test_read_filled_page.py"],
        cwd=PROJECT,
        text=True,
        capture_output=True,
    )
    assert done.returncode == 0, done.stdout + done.stderr
