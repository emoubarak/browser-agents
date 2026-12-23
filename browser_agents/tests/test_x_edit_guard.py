"""#176: `admin type` refuses when a dialog above the field holds the focus (X's « Heads up » over « Edit post »), `--replace`
never appends to a field it could not empty, and the final click is refused when « Edit post » fell back to a « Post »
composer. Offline: a local page in headless Chrome and fake CDP pages, nothing touches X."""
import shutil
import socket
import subprocess
import time
import urllib.request
from pathlib import Path

import pytest

from browser_agents import media
from browser_agents.cdp import CDP

CHROME = shutil.which("google-chrome") or shutil.which("chromium") or shutil.which("chromium-browser")
PAGE = (Path(__file__).parent / "pages" / "x-edit.html").as_uri()


# ---- pure parts ------------------------------------------------------------------------------------------------------------

def test_focus_refusal_names_the_dialog_and_its_buttons():
    why = media._focus_refusal({"ok": False, "dialog": "Heads up. Edits are limited. Read more Got it",
                                "buttons": ["Got it", "Cancel"]})
    assert "Heads up" in why and "“Got it”" in why and "“Cancel”" in why and "admin click" in why


@pytest.mark.parametrize("info", [None, {"ok": True}, {"ok": False, "dialog": None}])
def test_no_refusal_when_the_field_has_the_focus_or_nothing_layered_holds_it(info):
    assert media._focus_refusal(info) is None


def test_final_click_refused_when_the_edit_fell_back_to_a_new_post():
    assert "NEW post" in media.x_edit_refusal({"button": "Post", "edit": False, "marked": True})
    assert "NEW post" in media.x_edit_refusal({"button": "Post", "edit": True, "marked": True})


@pytest.mark.parametrize("state", [None, {"button": "Update", "edit": True, "marked": True},
                                   {"button": "Post", "edit": False, "marked": False}])   # a plain new post is fine
def test_final_click_allowed_on_update_or_on_a_page_never_opened_as_an_edit(state):
    assert media.x_edit_refusal(state) is None


class StatePage:
    """A fake CDP page for `media.click(final=True)`: the X composer state it reports, and whether the button was pressed."""
    def __init__(self, state):
        self.state, self.pressed = state, False

    def call(self, method, **p):
        if method == "Runtime.evaluate" and p.get("expression") == media._X_STATE:
            return {"result": {"value": self.state}}
        if method == "Runtime.evaluate":
            return {"result": {"objectId": "o1"}}
        if p.get("functionDeclaration") == media._CENTER:
            return {"result": {"value": [10, 20]}}
        if method == "Input.dispatchMouseEvent" and p.get("type") == "mousePressed":
            self.pressed = True
        if p.get("functionDeclaration") == media._PRESS:
            self.pressed = True
        return {}

    def close(self):
        pass


def _fake(monkeypatch, page):
    import browser_agents.cdp as cdp_mod
    monkeypatch.setattr(cdp_mod, "CDP", lambda *a, **k: page)
    monkeypatch.setattr(media.time, "sleep", lambda s: None)


def test_admin_click_final_refuses_a_post_button_after_an_edit(monkeypatch):
    page = StatePage({"button": "Post", "edit": False, "marked": True})
    _fake(monkeypatch, page)
    with pytest.raises(media.MediaError, match="Edit post.*Post.*Update"):
        media.click(1, "t", "tweetButton", final=True)
    assert not page.pressed


def test_admin_click_final_presses_update(monkeypatch):
    page = StatePage({"button": "Update", "edit": True, "marked": True})
    _fake(monkeypatch, page)
    media.click(1, "t", "tweetButton", final=True)
    assert page.pressed


# ---- the real DOM ----------------------------------------------------------------------------------------------------------

@pytest.fixture(scope="module")
def chrome(tmp_path_factory):
    if not CHROME:
        pytest.skip("no Chrome")
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    proc = subprocess.Popen([CHROME, "--headless=new", "--no-sandbox", "--disable-gpu", f"--remote-debugging-port={port}",
                             f"--user-data-dir={tmp_path_factory.mktemp('chrome')}", "about:blank"],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(60):
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{port}/json/version", timeout=1)
                break
            except OSError:
                time.sleep(0.25)
        else:
            pytest.skip("Chrome did not start")
        b = CDP(port)
        target = b.call("Target.createTarget", url="about:blank")["targetId"]
        b.close()
        yield port, target
    finally:
        proc.terminate()
        proc.wait(5)


@pytest.fixture
def page(chrome, monkeypatch):
    monkeypatch.setattr(media, "_pace", lambda c, identity=None: 0.0)
    port, target = chrome
    c = CDP(port, timeout=20, target=target)
    c.call("Page.enable")
    c.call("Page.navigate", url=PAGE)
    time.sleep(0.8)

    def js(expr):
        return c.call("Runtime.evaluate", expression=expr, returnByValue=True)["result"].get("value")
    yield port, target, js
    c.close()


def test_type_refuses_while_the_heads_up_modal_holds_the_focus(page):
    port, target, js = page
    with pytest.raises(media.MediaError, match=r"Heads up.*“Got it”.*“Cancel”"):
        media.type_text(port, target, "new text", "Post text")
    assert js("document.getElementById('ed').innerText") == "old text"       # nothing typed
    with pytest.raises(media.MediaError, match="Heads up"):
        media.type_text(port, target, "new text", "Post text", replace=True)
    assert js("document.getElementById('ed').innerText") == "old text"       # and nothing deleted either
    assert js("sessionStorage.getItem('ba_x_edit')") == "1"                  # the tab remembers it is an edit


def test_type_works_once_the_modal_is_closed_and_replace_empties_first(page):
    port, target, js = page
    media.click(port, target, "Got it")
    media.type_text(port, target, "fresh", "Post text", replace=True)
    assert js("document.getElementById('ed').innerText") == "fresh"


def test_replace_that_cannot_empty_the_field_raises_instead_of_appending(page, monkeypatch):
    port, target, js = page
    media.click(port, target, "Got it")
    js("document.getElementById('ed').addEventListener('beforeinput', (e) => { if (e.inputType.startsWith('delete')) "
       "e.preventDefault(); })")   # a layer that eats the Backspace
    with pytest.raises(media.MediaError, match="could not empty"):
        media.type_text(port, target, "fresh", "Post text", replace=True)
    assert js("document.getElementById('ed').innerText") == "old text"
