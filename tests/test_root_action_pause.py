"""The pause between two actions on a watched site is whole: the time the call spends on its own bookkeeping, or the
previous action took, is not taken off it (#59: 11.969 s waited of a 12 s gap).

The clock is a fake one, so every pause is exact and nothing sleeps for real. Standard library only: CI runs this
folder with unittest discover as well as pytest.
"""
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
with mock.patch.object(sys, "path", [str(ROOT / "bin"), *sys.path]):
    import humanize   # noqa: E402


class Clock:
    """Stands in for the `time` module inside bin/humanize.py: only sleep() and the test move it on."""

    def __init__(self):
        self.now = 1000.0

    def time(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds

    def strftime(self, fmt):
        return time.strftime(fmt)


class ActionPause(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = mock.patch.dict(os.environ, {"STEALTH": "1", "HUMAN_INPUT": "",
                                           "BROWSIE_SHARED_DB": str(Path(tmp.name) / "shared.db")})
        env.start()
        self.addCleanup(env.stop)
        self.clock = Clock()
        real_con = humanize._con

        def slow_con():                      # each call spends 30 ms opening the shared DB
            self.clock.now += 0.03
            return real_con()
        for name, value in {"time": self.clock, "_con": slow_con, "ACTION_GAP": (2.0, 2.0),
                            "ACTION_LONG_GAP": (12.0, 12.0), "ACTION_DAILY": 2}.items():
            patcher = mock.patch.object(humanize, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def act(self):
        return humanize.pace_action("https://x.com/a", "acme", "")

    def test_the_bookkeeping_of_the_call_does_not_shorten_its_pause(self):
        self.assertEqual(self.act(), 0.0)    # the first action has nothing to wait for
        self.assertAlmostEqual(self.act(), 2.0)

    def test_past_the_day_cap_the_long_gap_is_whole(self):
        self.act()
        self.act()
        self.assertAlmostEqual(self.act(), 12.0)

    def test_a_slow_previous_action_does_not_shorten_the_pause(self):
        self.act()
        self.clock.now += 9.0                # the action itself took longer than the gap
        before = self.clock.now
        self.assertAlmostEqual(self.act(), 2.0)
        self.assertAlmostEqual(self.clock.now - before, 2.0)     # and it is really slept


if __name__ == "__main__":
    unittest.main()
