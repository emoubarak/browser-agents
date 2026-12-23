"""`admin select` and `admin page --fields` on a real DOM (headless Chrome, the real CDP path): native <select> lists in a
scrolling modal, as on LinkedIn's "Add project" dialog (pages/select-modal.html: two "Month" lists, "Year", "Associated with",
React-like controlled lists with a value tracker, one list that ignores every change)."""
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
PAGE = (Path(__file__).parent / "pages" / "select-modal.html").as_uri()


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


def choose(page, field, option, **k):
    port, target, _ = page
    return media.select_option(port, target, field, option, **k)


def held(js, sel):
    return js(f"(() => {{ const s = document.querySelector('{sel}'); const o = s.options[s.selectedIndex]; return o ? o.text : null; }})()")


def test_fields_lists_the_lists_in_one_numbering(page):
    port, target, js = page
    rows = media.fields(port, target)
    assert [(r["n"], r["tag"]) for r in rows] == [(1, "input"), (2, "select"), (3, "select"), (4, "select"), (5, "select"),
                                                  (6, "select"), (7, "select")]
    name, sm, sy, em, ey, assoc, vis = rows
    assert name["caption"] == "Project name*" and name["value"] == ""
    assert (sm["name"], sm["caption"], sm["value"]) == ("Month", "Start date*", "Month")   # the placeholder option is the value
    assert sm["options"][:3] == ["Month", "January", "February"] and len(sm["options"]) == 12 and sm["options_total"] == 13
    assert (em["caption"], ey["caption"]) == ("End date (or expected)", "End date (or expected)")
    assert sy["options_total"] == 38 and len(sy["options"]) == 12      # truncated list, the full count says so
    assert (assoc["caption"], assoc["value"]) == ("Associated with", "Select an option")
    assert "options_total" not in vis and vis["options"] == ["Public", "Connections only"] and vis["value"] == "Public"


def test_the_same_number_reaches_the_same_field_for_type_and_select(page):
    port, target, js = page
    # typing into #1 (the text box) still works, and `#2` is the first list for both commands
    media.type_text(port, target, "STUDIO site", "#1")
    assert js("document.getElementById('name').value") == "STUDIO site"
    out = choose(page, "#2", "March")
    assert (out["n"], out["selected"]) == (2, "March") and held(js, "#sm") == "March"
    out = choose(page, "#4", "June")
    assert (out["n"], out["selected"]) == (4, "June") and held(js, "#em") == "June"
    with pytest.raises(media.MediaError, match="is a list.*admin select"):
        media.type_text(port, target, "x", "#3")                      # a list is not a text field
    with pytest.raises(media.MediaError, match="field #1 is a input, not a list"):
        choose(page, "#1", "March")
    with pytest.raises(media.MediaError, match="no field #9: the page has 7"):
        choose(page, "#9", "March")


def test_default_field_of_type_and_page_never_lands_on_a_list(page):
    port, target, js = page
    assert media.page_text(port, target)["field"]["name"] == "Project name*"   # no focus: the editable one, not a <select>
    seen = media.page_text(port, target, "#3")["field"]                       # `#N` may name a list: its chosen option is the text
    assert seen["text"] == "Year" and seen["name"] == "Year"
    choose(page, "#3", "2019")
    assert media.page_text(port, target, "#3")["field"]["text"] == "2019"


def test_a_controlled_list_sees_the_change_and_the_events_bubble(page):
    port, target, js = page
    out = choose(page, "Month", "march", nth=1)
    assert (out["selected"], out["n"], out["caption"]) == ("March", 2, "Start date*")
    ev = js("window.__events")
    assert ev[:3] == ["sm:input", "sm:change:seen", "document:sm:change:bubbles"], ev   # input then change, React saw it
    assert held(js, "#sm") == "March" and held(js, "#em") == "Month"                    # the end date's list is untouched
    time.sleep(0.2)
    assert json.loads(js("document.getElementById('log').textContent")) == {"vis": "Public", "startMonth": "March"}
    time.sleep(0.3)
    assert held(js, "#sm") == "March"                                                   # the re-render from the state kept it


def test_the_fixture_is_a_real_trap_for_the_element_own_setter(page):
    port, target, js = page
    js("(() => { const s = document.getElementById('sm'); s.value = 'March'; s.dispatchEvent(new Event('change', {bubbles: true})); })()")
    assert "sm:change:ignored" in js("window.__events")                                 # what a naive `el.value = x` gets on a React list
    time.sleep(0.3)
    assert json.loads(js("document.getElementById('log').textContent")) == {"vis": "Public"}   # the state never heard of March


def test_the_nth_month_list_and_the_year_lists(page):
    assert choose(page, "Month", "May", nth=2)["n"] == 4                                  # the end date's
    assert choose(page, "Year", "2020", nth=2)["n"] == 5
    _, _, js = page
    assert (held(js, "#sm"), held(js, "#em"), held(js, "#sy"), held(js, "#ey")) == ("Month", "May", "Year", "2020")
    with pytest.raises(media.MediaError, match="only 2 list.*named “Month”, not 3"):
        choose(page, "Month", "May", nth=3)


def test_a_caption_picks_the_list_that_holds_the_option(page):
    _, _, js = page
    assert choose(page, "Start date", "Mar")["n"] == 2          # « Start date » names a month and a year list: the one with « Mar »
    assert choose(page, "Start date", "2019")["n"] == 3         # ...and the one with 2019
    assert (held(js, "#sm"), held(js, "#sy")) == ("March", "2019")
    assert choose(page, "end date", "dec")["n"] == 4            # case ignored, prefix of the only « Dec… »
    assert held(js, "#em") == "December"


def test_a_label_naming_two_lists_is_refused_not_guessed(page):
    with pytest.raises(media.MediaError) as e:
        choose(page, "Month", "March")
    msg = str(e.value)
    assert "2 lists match “Month” and hold “March”" in msg and "#2 (Start date*)" in msg and "#4 (End date (or expected))" in msg
    assert "--nth" in msg
    _, _, js = page
    assert held(js, "#sm") == "Month" and held(js, "#em") == "Month"      # nothing was chosen


def test_exact_then_unique_prefix_and_spaces_ignored(page):
    _, _, js = page
    assert choose(page, "Associated with", "Acme")["selected"] == "Acme"      # the exact label wins over « Acme Labs »
    assert choose(page, "Associated with", "acme l")["selected"] == "Acme Labs"   # case and spaces ignored
    assert choose(page, "Associated with", "the brand")["selected"] == "THE BRAND"     # a no-break space in the page
    assert choose(page, "Associated with", "Select an option")["selected"] == "Select an option"   # the placeholder is an option
    assert held(js, "#assoc") == "Select an option"


def test_no_match_gives_the_options_and_changes_nothing(page):
    _, _, js = page
    with pytest.raises(media.SelectFailed, match="no option “Zebra”") as e:
        choose(page, "Associated with", "Zebra")
    info = e.value.info
    assert info["field"] == "Associated with" and info["selected"] == "Select an option"
    assert info["options"] == ["Select an option", "STUDIO", "Acme", "Acme Labs", "THE BRAND"]   # « Archived company » is disabled
    with pytest.raises(media.SelectFailed, match="no option “Archived”"):
        choose(page, "Associated with", "Archived")                                    # a disabled option is never chosen
    with pytest.raises(media.SelectFailed, match="several options start with “Ac”: Acme, Acme Labs"):
        choose(page, "Associated with", "Ac")
    assert held(js, "#assoc") == "Select an option" and js("window.__events") == []   # no event either


def test_a_page_that_puts_the_old_option_back_is_an_error(page):
    _, _, js = page
    with pytest.raises(media.SelectFailed, match="put “.*” back") as e:
        choose(page, "Visibility", "Connections only")
    assert e.value.info["selected"] != "Connections only" and "error" in e.value.info
    assert held(js, "#vis") == "Public"


def test_empty_label_and_unknown_field(page):
    with pytest.raises(media.MediaError, match="option label is empty"):
        choose(page, "Month", "  ", nth=1)
    with pytest.raises(media.MediaError, match="no list .*named “Country”.*7 lists|no list .*named “Country”"):
        choose(page, "Country", "France")


def test_a_screenshot_is_taken_when_asked(page, tmp_path):
    out = choose(page, "Month", "April", nth=1, shot=tmp_path / "s" / "a.jpg")
    assert out["shot"] == str(tmp_path / "s" / "a.jpg") and (tmp_path / "s" / "a.jpg").stat().st_size > 1000
