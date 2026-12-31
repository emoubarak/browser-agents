"""A lost take-over capture must not make the next form submission wait the full 20 s: only its own retry gets
that time, so a picture still follows a page change within 3 s after an earlier loss."""
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "browsie"))

from browsie import remote


class FakeCDP:
    def __init__(self, lost):
        self.lost, self.closed, self.waits = lost, False, []
        self._timeout = 20
        self.sock = SimpleNamespace(settimeout=self.waits.append)

    def call(self, method, **params):
        if self.lost:
            raise TimeoutError("timed out")
        return {"data": "/9j/"}

    def close(self):
        self.closed = True


def capture(tid, cdp):
    s = remote.Session.__new__(remote.Session)
    s.tid, s.cdp, s.closed = tid, cdp, False
    return s.capture(quality=62)


class ShotAfterLoss(unittest.TestCase):
    def test_two_submissions_after_a_lost_capture_each_start_at_shot_timeout(self):
        remote.LOST.clear()
        try:
            for _ in range(2):
                lost = FakeCDP(lost=True)
                with self.assertRaises(remote.Wedged):
                    capture(1, lost)
                self.assertEqual(lost.waits, [remote.SHOT_S])
                again = FakeCDP(lost=False)
                self.assertEqual(capture(1, again), "/9j/")
                self.assertEqual(again.waits[0], again._timeout)   # the retry still gets the full time
        finally:
            remote.LOST.clear()


if __name__ == "__main__":
    unittest.main()
