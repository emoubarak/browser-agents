"""`admin click` on a table wider than the window (headless Chrome, the real CDP path), task 1434: TikTok Studio's posts table
at 1120 px has its last action icons outside the window (pages/wide-table.html: the table scrolls inside its own container).
The control is scrolled into view, horizontally too, before it is judged and clicked; the final-click rule is unchanged."""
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
PAGE = (Path(__file__).parent / "pages" / "wide-table.html").as_uri()
ROW = "il me fait la tête"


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
    """The table at 1120 x 780 (jev's window), loaded afresh: (port, target, js)."""
    port, target = chrome
    c = CDP(port, timeout=20, target=target)
    c.call("Page.enable")
    c.call("Emulation.setDeviceMetricsOverride", width=1120, height=780, deviceScaleFactor=1, mobile=False)
    c.call("Page.navigate", url=PAGE)
    time.sleep(0.8)

    def js(expr):
        r = c.call("Runtime.evaluate", expression=expr, returnByValue=True)
        assert not r.get("exceptionDetails"), r
        return r["result"].get("value")

    yield port, target, js
    c.close()


def test_the_control_really_starts_outside_the_window(page):
    _, _, js = page
    assert js("document.getElementById('main').scrollLeft") == 0
    assert js("document.querySelector('.more').getBoundingClientRect().left") > js("innerWidth")


def test_a_final_click_on_a_label_scrolls_the_table_and_presses_the_control_of_its_row(page):
    port, target, js = page
    assert media.click(port, target, "Supprimer", near=ROW, final=True) == {"clicked": "Supprimer"}
    assert js("document.title") == "supprimer-2"            # the row asked for, not the one before or after
    assert js("document.getElementById('main').scrollLeft") > 0


def test_without_final_a_final_label_is_still_refused_whether_or_not_it_is_on_screen(page):
    port, target, js = page
    with pytest.raises(media.MediaError, match="clic final"):
        media.click(port, target, "Supprimer", near=ROW)
    with pytest.raises(media.MediaError, match="clic final"):
        media.click(port, target, "Supprimer")
    assert js("document.title") == "Publications (wide table)"      # nothing was pressed


def test_a_label_nobody_carries_says_what_to_do_instead(page):
    port, target, _ = page
    with pytest.raises(media.MediaError, match=r"no visible button “Plus d'options”.*tooltip.*--css"):
        media.click(port, target, "Plus d'options", near=ROW, final=True)


def test_a_bare_menu_button_off_screen_opens_without_final_then_its_final_item_still_needs_final(page):
    port, target, js = page
    sel = 'button[data-tt="Clickable"]'
    media.click(port, target, sel, near="chantage affectif", css=True)      # no --final: it only opens a menu
    assert js("document.title") == "menu-opened"
    assert js("document.getElementById('main').scrollLeft") > 0
    with pytest.raises(media.MediaError, match="clic final"):
        media.click(port, target, "Supprimer")
    assert js("document.title") == "menu-opened"
    media.click(port, target, "Supprimer", final=True)
    assert js("document.title") == "supprimer-menu"


def test_a_bare_button_that_is_not_a_menu_opener_is_still_taken_for_a_final_click(page):
    port, target, js = page
    with pytest.raises(media.MediaError, match="clic final"):
        media.click(port, target, "span.circle", near="chantage affectif", css=True)
    assert js("document.title") == "Publications (wide table)"


def test_a_menu_opener_that_has_words_is_judged_on_them(page):
    port, target, js = page
    js("(() => { const b = document.querySelector('.more'); b.textContent = 'Delete account'; })()")
    with pytest.raises(media.MediaError, match="clic final"):
        media.click(port, target, 'button[data-tt="Clickable"]', css=True)
    assert js("document.title") == "Publications (wide table)"
