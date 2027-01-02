"""After jev, a kept page has the browser's own size again, and `admin click` scrolls a sideways table to find a button
the table has not drawn yet (#57).

jev, the tab and the page are stand-ins; browsie/tests/test_kept_page_size.py runs the page's script in headless Chrome.
Standard library only: CI runs this folder with unittest discover as well as pytest.
"""
import contextlib
import importlib.machinery
import importlib.util
import io
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "browsie") not in sys.path:
    sys.path.insert(0, str(ROOT / "browsie"))

from browsie import cdp, media   # noqa: E402

OWN, JEV = 1600, 1120
PAGE = {"url": "https://example.com/list", "text": "a list", "title": "list", "actions": [], "marker": None}


class Tab:
    """The tab's layout width as Chrome keeps it: an override lasts until it is taken away."""

    def __init__(self):
        self.override = None

    @property
    def inner_width(self):
        return self.override or OWN

    def cdp(self, method, session_id=None, **params):
        if method == "Emulation.setDeviceMetricsOverride":
            self.override = params["width"] or None
        elif method == "Emulation.clearDeviceMetricsOverride":
            self.override = None
        return {"sessionId": "S"} if method == "Target.attachToTarget" else {}


class Width(unittest.TestCase):
    """browser-attach's goal step over a stand-in jev, which lays its tab out at 1120 as the real one does."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        loader = importlib.machinery.SourceFileLoader("browser_attach_57", str(ROOT / "bin" / "browser-attach"))
        self.attach = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
        with mock.patch.object(sys, "path", list(sys.path)):   # it puts bin/ on the path for its own import
            loader.exec_module(self.attach)
        self.tab, self.during = Tab(), lambda: None
        self.patch(self.attach, "TABS_DIR", Path(tmp.name) / "tabs")
        for name, value in {"load_key": None, "start_daemon": None, "exit_seen": None, "pace": 0.0, "front": None,
                            "visible_text": "", "probe": {}, "detect_needs": None, "refuse_consent": None,
                            "dismiss_modal": None, "close_own_tab": None, "mark_visit": None, "keep_page": None,
                            "note_exit": None, "page_targets": {"T": PAGE["url"]},
                            "read_page": {"title": "list", "text": "a list"}}.items():
            self.patch(self.attach, name, lambda *a, _value=value, **k: _value)
        self.fake_jev()

    def patch(self, owner, name, value):
        patcher = mock.patch.object(owner, name, value)
        patcher.start()
        self.addCleanup(patcher.stop)

    def fake_jev(self):
        test, tab = self, self.tab

        class Browser:
            def __init__(self, url):
                self.target, self.session = "T", "S"
                tab.cdp("Emulation.setDeviceMetricsOverride", width=JEV, height=780, deviceScaleFactor=1, mobile=False)

            def call(self, method, **params):
                return tab.cdp(method, **params)

            def observe(self, screenshot=False):
                return PAGE

            def close(self):
                pass

        class Agent:
            screenshots = False

            def __init__(self, url, goal):
                self.browser = agent_module.Browser(url)
                self.state = {"page": PAGE}

            def run(self):
                test.during()
                yield {"history": [], "elapsed_ms": 1, "status": "running"}

            def snapshot(self):
                return {"status": "done", "page": PAGE, "history": [], "decisions": []}

        names = ("browser_harness", "browser_harness.helpers", "browser_harness.admin", "jev_ultrafast", "jev_ultrafast.agent")
        modules = {name: types.ModuleType(name) for name in names}
        modules["browser_harness.helpers"].cdp = tab.cdp
        modules["browser_harness.admin"].ensure_daemon = lambda: None
        agent_module = modules["jev_ultrafast.agent"]
        agent_module.Browser, agent_module.choose = Browser, lambda *a: {}
        modules["jev_ultrafast"].Agent, modules["jev_ultrafast"].agent = Agent, agent_module
        for patcher in (mock.patch.dict(sys.modules, modules), mock.patch.dict(os.environ, {"BROWSIE_HOLD_FINAL": "0"})):
            patcher.start()
            self.addCleanup(patcher.stop)

    def step(self, continued=False):
        a = SimpleNamespace(task=1, name="w", url=PAGE["url"], goal="open the menu", budget=90, links=None, text_chars=100,
                            pause=(6.0, 11.0), continue_target="T" if continued else None, keep_open=True, front=False,
                            shot=None, json=True)
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.attach.run_goal(a)

    def test_after_a_step_that_ends(self):
        self.step()
        self.assertEqual(self.tab.inner_width, OWN)

    def test_after_a_step_cut_by_an_error(self):
        def fail():
            raise RuntimeError("the model did not answer")

        self.during = fail
        self.step()
        self.assertEqual(self.tab.inner_width, OWN)

    def test_after_a_continued_step_that_is_stopped(self):
        self.tab.override = JEV   # left by a step that could not give it back

        def stop():
            self.attach.INTERRUPTED = True
            raise self.attach.Interrupted(15)

        self.during = stop
        with self.assertRaises(self.attach.Interrupted):
            self.step(continued=True)
        self.assertEqual(self.tab.inner_width, OWN)

    def test_after_a_signal_during_the_last_looks(self):
        def stopped(*a, **k):
            raise self.attach.Interrupted(15)

        self.patch(self.attach, "read_page", stopped)
        with self.assertRaises(self.attach.Interrupted):
            self.step()
        self.assertEqual(self.tab.inner_width, OWN)


class Grid:
    """A page whose table draws the row's button only once it has been scrolled sideways."""

    def __init__(self):
        self.scrolled, self.pressed = False, 0

    def call(self, method, **p):
        if method == "Runtime.evaluate":
            if p["expression"].startswith((media._CONTROL, media._CSS_NEAR)):
                return {"result": {"objectId": "row"} if self.scrolled else {"subtype": "null", "value": None}}
            self.scrolled = self.scrolled or "scrollTo" in p["expression"]
            return {"result": {"value": True}}
        if method == "Runtime.callFunctionOn":
            answers = {media._HIT: {"x": 5, "y": 5, "inside": True}, media._WORDS: "More"}
            return {"result": {"value": answers.get(p["functionDeclaration"], False)}}
        if method == "Input.dispatchMouseEvent" and p["type"] == "mousePressed":
            self.pressed += 1
        return {}

    def close(self):
        pass


class Click(unittest.TestCase):
    def click(self, label, **how):
        page = Grid()
        with mock.patch.object(cdp, "CDP", lambda *a, **k: page), mock.patch.object(media, "humanize", lambda: None), \
                mock.patch.object(media.time, "sleep"):
            media.click(1, "t", label, **how)
        self.assertEqual(page.pressed, 1)

    def test_by_label(self):
        self.click("More", nth=2)

    def test_by_css_selector(self):
        self.click("button.row", css=True)


if __name__ == "__main__":
    unittest.main()
