"""bin/browser-attach's step screenshot on a tab left in the background (#134): a --shared profile's browser keeps the
step's tab behind, Chrome never paints it, and the capture waited 1.5 s for nothing. A screencast makes it render."""
import base64
import sys
import types

import pytest


class Calls(list):
    fail: set


@pytest.fixture
def calls(monkeypatch):
    """A stand-in for browser_harness.helpers.cdp: records each call, a capture answers unless `fail` holds its method."""
    seen = Calls()
    fail = set()

    def cdp(method, session_id=None, _response_timeout=None, **params):
        seen.append((method, session_id, _response_timeout))
        if method in fail:
            raise TimeoutError(method)
        return {"data": base64.b64encode(b"jpeg").decode()} if method == "Page.captureScreenshot" else {}
    harness = types.ModuleType("browser_harness")
    helpers = types.ModuleType("browser_harness.helpers")
    helpers.cdp = cdp
    harness.helpers = helpers
    monkeypatch.setitem(sys.modules, "browser_harness", harness)
    monkeypatch.setitem(sys.modules, "browser_harness.helpers", helpers)
    seen.fail = fail
    return seen


def test_a_tab_in_the_background_is_rendered_by_a_screencast_for_its_capture(attach, calls, tmp_path):
    assert attach.screenshot("s1", tmp_path / "shot.jpg", in_front=False) == "shot.jpg"
    assert [c[0] for c in calls] == ["Page.startScreencast", "Page.captureScreenshot", "Page.stopScreencast"]
    assert all(c[1] == "s1" for c in calls)                       # the step's own tab, never another
    assert calls[1][2] == 5.0                                      # a capture that will come: no 1.5 s give-up
    assert (tmp_path / "shot.jpg").read_bytes() == b"jpeg"


def test_a_tab_in_front_takes_its_capture_as_before(attach, calls, tmp_path):
    assert attach.screenshot("s1", tmp_path / "shot.jpg", in_front=True) == "shot.jpg"
    assert [c[0] for c in calls] == ["Page.captureScreenshot"] and calls[0][2] == 5.0


def test_the_screencast_is_stopped_even_when_the_capture_fails(attach, calls, tmp_path):
    calls.fail.add("Page.captureScreenshot")
    assert attach.screenshot("s1", tmp_path / "shot.jpg", in_front=False) is None
    assert [c[0] for c in calls] == ["Page.startScreencast", "Page.captureScreenshot", "Page.stopScreencast"]


def test_without_a_screencast_the_capture_gives_up_fast_as_before(attach, calls, tmp_path):
    calls.fail.add("Page.startScreencast")
    attach.screenshot("s1", tmp_path / "shot.jpg", in_front=False)
    assert [c[0] for c in calls] == ["Page.startScreencast", "Page.captureScreenshot"] and calls[1][2] == 1.5
