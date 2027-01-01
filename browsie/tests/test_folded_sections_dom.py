"""#45: a page whose content sits in folded sections read as its titles alone, and nothing said so (headless Chrome, the
real PAGE_READ of `admin read`)."""
import shutil
import socket
import subprocess
import time
import urllib.request

import pytest

from browsie.cdp import CDP

CHROME = shutil.which("google-chrome") or shutil.which("chromium") or shutil.which("chromium-browser")

PAGE = """<!doctype html><meta charset="utf-8"><title>Renew a passport</title>
<style>.collapse { visibility: hidden; max-height: 0; overflow: hidden }</style>
<body>
<nav><button aria-expanded="false" aria-controls="menu">Menu</button><div id="menu" hidden>Every menu entry</div></nav>
<main>
  <p>Renewing a passport: what it costs and what to bring depends on your age. Open the section that applies to you.
     The request is filed at a town hall, on appointment, and the passport is collected at the same place later on.</p>
  <h3><button aria-expanded="false" aria-controls="adult">Adult</button></h3>
  <div id="adult" class="collapse">
    <p>The stamp costs <strong>86 euros</strong>.</p>
    <ul><li>An identity photo</li><li>A proof of address</li></ul>
    <h4><button aria-expanded="false" aria-controls="abroad">Born abroad</button></h4>
    <div id="abroad" class="collapse">A birth certificate</div>
  </div>
  <details><summary>Child</summary><table><tr><td>Under 15</td><td>17 euros</td></tr></table></details>
  <h3><button aria-expanded="false" aria-controls="later">Lost passport</button></h3>
  <div id="later" hidden></div>
  <h3><button aria-expanded="true" aria-controls="open">Delays</button></h3>
  <div id="open">Allow six weeks</div>
</main>
"""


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


def test_folded_sections_are_read_without_opening_them(chrome, attach, tmp_path):
    port, target = chrome
    (tmp_path / "folded.html").write_text(PAGE, encoding="utf-8")
    c = CDP(port, timeout=20, target=target)

    def js(expr):
        r = c.call("Runtime.evaluate", expression=expr, returnByValue=True)
        assert not r.get("exceptionDetails"), r
        return r["result"].get("value")

    try:
        c.call("Page.enable")
        c.call("Page.navigate", url=(tmp_path / "folded.html").as_uri())
        time.sleep(0.8)
        text = js(f"{attach.PAGE_READ}(null, false, false, false)")["text"]
        for words in ("86 euros", "An identity photo", "A proof of address", "A birth certificate", "17 euros"):
            assert text.count(words) == 1, (words, text)
        assert text.count("Allow six weeks") == 1          # an open section is not read twice
        assert "Every menu entry" not in text              # a closed menu is no section
        assert 'not read (open one with --click "<title>"): Lost passport]' in text   # nothing to read yet: said
        assert js("document.querySelectorAll('[aria-expanded=false]').length") == 4   # nothing was opened
        assert js("document.querySelector('details').open") is False
    finally:
        c.close()
