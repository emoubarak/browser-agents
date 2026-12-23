"""`admin click` on a long dropdown that scrolls (ticket #35, task 454, 2026-11-17: in YouTube Studio's « Langue de
la vidéo » list, `admin click 454 "Anglais"` pressed « Kinyarwanda », twice in a row).

The list is animated: the box read in the same call as scrollIntoView is the one from before the scroll finished,
and the mouse then lands on the neighbouring row. The click now scrolls at once, waits for the page to stop moving,
and checks with elementFromPoint that the point is really on the control before sending the mouse events."""
import json
import shutil
import subprocess

import pytest

from browser_agents import media
import browser_agents.cdp as cdp_mod


class FakeList:
    """A page with a long language list whose wanted row is out of view. The fake clock is advanced by the sleeps
    the code makes, so a position measured without waiting is the stale one: the row sits at y = 20 while the list
    is still scrolling and at y = 300 once it has stopped (« Kinyarwanda », the row above, is at y = 20 after)."""
    SETTLE = 0.4          # s: what the animated scroll of the list takes
    WANT = (10, 300)      # where the row « Anglais » really is once the list stopped
    STALE = (10, 20)      # where it was before the scroll

    def __init__(self, covered=False):
        self.covered = covered      # another element sits over the row once the list stopped
        self.t = 0.0                # fake seconds
        self.scrolled = None        # when scrollIntoView was called
        self.read_at = None         # when the box was measured
        self.clicks = []            # the mouse events sent to the page
        self.pressed = False

    def _row(self):
        return self.WANT if self.scrolled is not None and self.t >= self.scrolled + self.SETTLE else self.STALE

    def call(self, method, **p):
        fn = p.get("functionDeclaration")
        if method == "Runtime.evaluate":
            return {"result": {"objectId": "o1"}}                        # _CONTROL / _NEAR / _RADIO found it
        if fn == media._WORDS:
            return {"result": {"value": "Langue de la vidéo Anglais"}}
        if fn == media._CENTER:
            self.scrolled = self.t
            # a function that scrolls and reads the box in the same call (the old _CENTER) measures it mid-scroll
            if "getBoundingClientRect" in fn:
                return {"result": {"value": list(self._row())}}
            return {"result": {"value": None}}
        if fn == media._HIT:
            self.read_at = self.t
            x, y = self._row()
            return {"result": {"value": {"x": x, "y": y, "inside": not self.covered}}}
        if fn == media._PRESS:
            self.pressed = True
        elif method == "Input.dispatchMouseEvent":
            self.clicks.append((p["type"], p["x"], p["y"]))
            if p["type"] == "mousePressed":
                self.pressed = True
        return {}

    def close(self):
        pass


def _page(monkeypatch, fake):
    monkeypatch.setattr(cdp_mod, "CDP", lambda *a, **k: fake)
    monkeypatch.setattr(media.time, "sleep", lambda s: setattr(fake, "t", fake.t + s))


def test_the_click_is_measured_only_after_the_list_stopped(monkeypatch):
    page = FakeList()
    _page(monkeypatch, page)
    media._press(page, "Anglais")
    assert page.scrolled is not None and page.read_at is not None
    assert page.read_at - page.scrolled >= FakeList.SETTLE      # the pause between the scroll and the reading
    assert "instant" in media._CENTER and "scrollIntoView" in media._CENTER
    assert "scrollIntoView" not in media._HIT                   # measured once, not scrolled again


def test_the_mouse_clicks_the_row_it_named(monkeypatch):
    page = FakeList()
    _page(monkeypatch, page)
    assert media.click(1, "t", "Anglais")["clicked"] == "Anglais"
    assert page.pressed and [(t, x, y) for t, x, y in page.clicks if t == "mousePressed"] == [("mousePressed", *FakeList.WANT)]
    # the stale point (10, 20) is « Kinyarwanda » once the list has stopped: nothing was clicked there
    assert not any((x, y) == FakeList.STALE for _, x, y in page.clicks)


def test_a_row_covered_by_something_else_is_not_clicked(monkeypatch):
    page = FakeList(covered=True)
    _page(monkeypatch, page)
    with pytest.raises(media.MediaError, match="covered"):
        media._press(page, "Anglais")
    assert not page.pressed and not page.clicks


def test_an_option_covered_by_something_else_is_not_chosen(monkeypatch):
    page = FakeList(covered=True)
    _page(monkeypatch, page)
    with pytest.raises(media.MediaError, match="covered"):
        media.choose(1, "t", "Programmer")
    assert not page.pressed and not page.clicks


def test_a_control_with_no_box_still_gets_the_script_click(monkeypatch):
    page = FakeList()
    _page(monkeypatch, page)
    page.call = lambda method, **p: ({"result": {"value": None}} if p.get("functionDeclaration") == media._HIT
                                     else FakeList.call(page, method, **p))
    media._press(page, "Anglais")
    assert page.pressed and not page.clicks


def test_hit_check_descends_into_shadow_roots():
    # _CONTROL and _NEAR find controls inside shadow roots: the hit test must follow them, not stop at the host.
    assert "shadowRoot.elementFromPoint" in media._HIT
    assert ".host" in media._HIT
    assert "this.contains(hit)" not in media._HIT


def test_the_button_s_own_layer_over_its_text_is_not_a_cover():   # YouTube Studio « Upload » with --near, 2026-12-19
    assert "this.closest('button, [role=button], a')" in media._HIT


def _hit(cover, nested=False):
    """Run _HIT in node on a 100x100 button at (0, 0); `cover(x, y)` is a JS test of what hides it."""
    js = """const el = (name, parent) => ({name, parentNode: parent, parentElement: parent, closest() { return this.btn ? this
      : (parent ? parent.closest() : null); }}); const page = el('page', null); const btn = el('btn', page); btn.btn = true;
      btn.getBoundingClientRect = () => ({left: 0, top: 0, width: 100, height: 100}); const cover = el('cover', page);
      const inner = el('inner', btn); inner.btn = true; globalThis.innerWidth = 500; globalThis.innerHeight = 500;
      globalThis.document = {elementFromPoint: (x, y) => (%s) ? cover : (%s ? inner : btn)};
      console.log(JSON.stringify((%s).call(btn)));""" % (cover, "true" if nested else "false", media._HIT)
    return json.loads(subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout)


@pytest.mark.skipif(not shutil.which("node"), reason="node absent")
def test_a_covered_centre_is_clicked_beside_the_cover():   # Facebook's bubble over a profile picture, 2026-12-19
    assert _hit("false") == {"x": 50, "y": 50, "inside": True, "kin": True}
    hit = _hit("y < 60")
    assert hit["inside"] and hit["y"] >= 60
    assert not _hit("true")["inside"]                       # a backdrop over everything: still refused
    assert not _hit("y < 60", nested=True)["inside"]        # only another button of the control is free: refused
