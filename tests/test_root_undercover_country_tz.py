"""The time zone of a browser on the proxy follows the country picked in Undercover (browsie#66): the service suite runs
from `browsie/`, the root offline suite delegates to it so it covers the behaviour too."""
import subprocess
import sys
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1] / "browsie"


def test_the_time_zone_follows_the_undercover_country():
    done = subprocess.run([sys.executable, "-m", "pytest", "-q", "tests/test_undercover_country_tz.py"],
                          cwd=PROJECT, text=True, capture_output=True)
    assert done.returncode == 0, done.stdout + done.stderr
