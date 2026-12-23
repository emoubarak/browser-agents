"""`admin select`, `admin page --fields` and `admin click --css` through open shadow roots (headless Chrome, the real CDP path), on
pages/shadow-ods.html: OVHcloud's ODS look-alike (an `ods-select` wrapping a tom-select <select>, an `ods-combobox` with
`ods-combobox-item` children, a button inside a shadow root). Task 1892, 2026-12-09. No real site is touched."""
import json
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
PAGE = (Path(__file__).parent / "pages" / "shadow-ods.html").as_uri()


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
def page(chrome):
    """The modal, loaded afresh for each test: (port, target, js) where js(expr) evaluates in the page."""
    port, target = chrome
    c = CDP(port, timeout=20, target=target)
    c.call("Page.enable")
    c.call("Emulation.setDeviceMetricsOverride", width=800, height=420, deviceScaleFactor=1, mobile=False)
    c.call("Page.navigate", url=PAGE)
    time.sleep(0.8)

    def js(expr):
        r = c.call("Runtime.evaluate", expression=expr, returnByValue=True)
        assert not r.get("exceptionDetails"), r
        return r["result"].get("value")

    yield port, target, js
    c.close()


def events(js):
    return js("window.__events")


def test_fields_reach_the_controls_inside_shadow_roots_with_their_caption(page):
    port, target, js = page
    rows = media.fields(port, target)
    assert [(r["n"], r["tag"]) for r in rows] == [(1, "select"), (2, "ods-combobox"), (3, "select")]   # one row per control
    country, legal, plain = rows
    assert (country["caption"], country["name"]) == ("Country", "country")
    assert country["options"] == ["", "France", "Belgium", "Morocco"] and country["value"] == ""
    assert (legal["caption"], legal["options"]) == ("Legal form", ["Corporation", "Individual", "Association"])
    assert plain["caption"] == "Plain list"


def test_select_a_tom_select_list_in_a_shadow_root_enables_the_form(page):
    port, target, js = page
    assert js("document.getElementById('go').disabled") is True
    out = media.select_option(port, target, "Country", "France")
    assert (out["selected"], out["caption"], out["n"]) == ("France", "Country", 1)
    ev = events(js)
    assert "tomselect.setValue:FR" in ev and "host:input:composed" in ev and "host:change:composed" in ev and "odsChange:country" in ev, ev
    assert js("window.__ods.country") == "FR"
    assert js("document.querySelector('ods-select').shadowRoot.querySelector('input').placeholder") == "France"   # tom-select drew it
    assert js("document.getElementById('go').disabled") is True                  # the combobox is still empty


def test_select_an_ods_combobox_by_its_visible_text(page):
    port, target, js = page
    out = media.select_option(port, target, "Legal form", "individual")
    assert (out["selected"], out["n"], out["caption"]) == ("Individual", 2, "Legal form")
    assert js("document.querySelector('ods-combobox').value") == "indiv" and js("window.__ods.legalform") == "indiv"
    assert js("document.querySelector('ods-combobox').shadowRoot.querySelector('input').value") == "Individual"
    media.select_option(port, target, "#1", "Morocco")                            # `#N` names the same control as in --fields
    assert js("document.getElementById('go').disabled") is False                  # both fields spoke: the button is enabled
    assert media.fields(port, target)[1]["value"] == "Individual"


def test_a_missing_option_in_a_shadow_list_lists_the_options(page):
    port, target, js = page
    with pytest.raises(media.SelectFailed) as exc:
        media.select_option(port, target, "Country", "Atlantis")
    assert exc.value.info["options"] == ["France", "Belgium", "Morocco"] or exc.value.info["options"][-3:] == ["France", "Belgium", "Morocco"]
    assert js("window.__ods.country") is None and "odsChange:country" not in events(js)
    with pytest.raises(media.MediaError, match="no list"):
        media.select_option(port, target, "Nonexistent", "France")


def test_a_plain_select_beside_them_still_works(page):
    port, target, js = page
    out = media.select_option(port, target, "Plain list", "Beta")
    assert out["selected"] == "Beta" and js("document.getElementById('plain').value") == "b"
    assert not any(e.startswith("odsChange") for e in events(js))                 # no ODS host: no odsChange


def test_click_css_finds_a_button_inside_a_shadow_root(page):
    port, target, js = page
    out = media.click(port, target, ".inside", css=True)
    assert out["clicked"] == ".inside" and "inside:clicked" in events(js)
    with pytest.raises(media.MediaError, match="no visible element"):
        media.click(port, target, ".nothing-here", css=True)
