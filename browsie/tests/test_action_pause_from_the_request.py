"""The pause between two actions on a watched site counts from the request for the next action (or from the site's last
turn when that is later): what the previous action took, and the bookkeeping of the call itself, never shortens it.
(CI, 2027-01-02: the action after the day's cap waited 11.969 s of a 12 s gap, the bookkeeping of the call having
taken 31 ms.) The clock is a fake one: every pause is exact and nothing sleeps for real.
"""
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "bin"))
import humanize                                   # noqa: E402


class FakeClock:
    """Stands in for the `time` module inside bin/humanize.py: sleep() moves the clock on, nothing else does."""

    def __init__(self, now):
        self.now = now

    def time(self):
        return self.now

    def sleep(self, seconds):
        self.now += max(0.0, seconds)

    def strftime(self, fmt, *args):
        return time.strftime(fmt, *args)


@pytest.fixture
def clock(monkeypatch):
    monkeypatch.setenv("STEALTH", "1")                    # the hand is opt-in
    monkeypatch.setattr(humanize, "ACTION_GAP", (10.0, 10.0))
    fake = FakeClock(1000.0)
    monkeypatch.setattr(humanize, "time", fake)
    return fake


def test_the_pause_counts_from_the_request_not_from_the_previous_turn(clock):
    assert humanize.pace_action("https://x.com/a", "acme", "") == 0.0      # the first action: nothing to wait for
    clock.now += 9.0                                                         # the previous action took 9 s
    assert humanize.pace_action("https://x.com/b", "acme", "") == pytest.approx(10.0)   # the full gap, from the request


def test_the_bookkeeping_of_the_call_does_not_shorten_its_pause(clock, monkeypatch):
    real_con = humanize._con

    def slow_con():                                                          # a shared DB that takes 50 ms to open
        clock.now += 0.05
        return real_con()
    monkeypatch.setattr(humanize, "_con", slow_con)
    assert humanize.pace_action("https://x.com/a", "acme", "") == 0.0
    assert humanize.pace_action("https://x.com/a", "acme", "") == pytest.approx(10.0)


def test_past_the_day_cap_the_long_gap_is_whole_after_a_slow_action(clock, monkeypatch):
    monkeypatch.setattr(humanize, "ACTION_DAILY", 8)                         # the real cap is 60
    monkeypatch.setattr(humanize, "ACTION_GAP", (0.05, 0.05))
    monkeypatch.setattr(humanize, "ACTION_LONG_GAP", (12.0, 12.0))
    real_con = humanize._con

    def slow_con():
        clock.now += 0.03                                                    # the DB of each call takes 30 ms
        return real_con()
    monkeypatch.setattr(humanize, "_con", slow_con)
    for _ in range(humanize.ACTION_DAILY):
        humanize.pace_action("https://x.com/a", "acme", "")
        clock.now += 0.03                                                    # the action itself takes 30 ms
    assert humanize.pace_action("https://x.com/a", "acme", "") == pytest.approx(12.0)
