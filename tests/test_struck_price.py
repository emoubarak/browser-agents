"""A crossed-out price was read as the current one (#42: « 0 $US220 $US », free and once $220, dropped as over $200).

The real PAGE_READ of `admin read` runs in headless Chrome (only a browser computes a line-through); skipped without one.
Standard library only: CI runs this folder with unittest discover as well as pytest.
"""
import importlib.machinery
import importlib.util
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "browsie") not in sys.path:
    sys.path.insert(0, str(ROOT / "browsie"))

from browsie import cdp   # noqa: E402

CHROME = shutil.which("google-chrome") or shutil.which("chromium") or shutil.which("chromium-browser")
PAGE = """<!doctype html><meta charset="utf-8"><title>Marketplace</title>
<style>.old { text-decoration: line-through }</style>
<main>
<div><a href="https://example.com/item/1"><span>0 $US</span><span class="old">220 $US</span><br>Oak table, Lyon</a></div>
<p>Lamp <s>$45</s>$30</p>
<p>Chair <del>$80</del> $60</p>
<p>Desk <s><span style="display:none">Old price</span>$150<span style="display:none">.</span></s> $90</p>
<p>Shelf <del><s>$70</s></del> $50</p>
<p>Sofa <s> </s>$10</p>
<table><tr><td>Widget</td><td><s>$25</s></td><td>$20</td></tr></table>
<div contenteditable="true">Draft <s>$5</s></div>
<p>""" + "Everything here is second hand and can be collected this week. " * 4 + """</p>
</main>
"""


def page_read():
    loader = importlib.machinery.SourceFileLoader("browser_attach_struck", str(ROOT / "bin" / "browser-attach"))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod.PAGE_READ


@unittest.skipUnless(CHROME, "no Chrome")
class StruckPrice(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        proc = subprocess.Popen([CHROME, "--headless=new", "--no-sandbox", "--disable-gpu",
                                 f"--remote-debugging-port={port}", f"--user-data-dir={self.tmp / 'chrome'}",
                                 "about:blank"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(proc.wait, 10)
        self.addCleanup(proc.terminate)   # cleanups run last first: terminate, then wait
        for _ in range(60):
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{port}/json/version", timeout=1)
                break
            except OSError:
                time.sleep(0.25)
        else:
            self.skipTest("Chrome did not start")
        browser = cdp.CDP(port)
        target = browser.call("Target.createTarget", url="about:blank")["targetId"]
        browser.close()
        (self.tmp / "shop.html").write_text(PAGE, encoding="utf-8")
        self.page = cdp.CDP(port, timeout=20, target=target)
        self.addCleanup(self.page.close)
        self.page.call("Page.enable")
        self.page.call("Page.navigate", url=(self.tmp / "shop.html").as_uri())
        time.sleep(0.8)

    def js(self, expression):
        return self.page.call("Runtime.evaluate", returnByValue=True, expression=expression)["result"]["value"]

    def test_the_old_price_is_said_and_the_page_is_left_as_it_was(self):
        before = self.js("document.body.innerHTML")
        out = self.js(f'{page_read()}("", true, false, false)')
        text = out["text"]
        for words in ("0 $US (was 220 $US)", "Lamp (was $45) $30", "Chair (was $80) $60", "Desk (was $150) $90",
                      "Shelf (was $70) $50"):
            self.assertIn(words, text)
        self.assertIn("Widget\t(was $25)\t$20", text)   # the cells of a row stay apart
        self.assertEqual(text.count("(was "), 6, text)   # nothing for an empty element or a text being edited
        link = out["links"][0]
        self.assertIn("0 $US (was 220 $US)", link["t"])
        self.assertIn("0 $US (was 220 $US)", link["c"])
        self.assertEqual(self.js("document.body.innerHTML"), before)
        self.assertEqual(self.js("document.body.textContent.match(/[\\uFDD0\\uFDD1]/)"), None)


if __name__ == "__main__":
    unittest.main()
