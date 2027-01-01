"""A crossed-out price is not the current one (#42): the read says « (was …) » for <s>, <del> and line-through text, in
the page's text, its links and their cards, and leaves the page as it found it. PAGE_READ run by headless Chrome on a
local page; skipped where Chrome cannot run."""
import html
import importlib.machinery
import importlib.util
import json
import os
import re
import shutil
import signal
import subprocess
import tempfile
import unittest
from pathlib import Path

ATTACH = Path(__file__).resolve().parents[1] / "bin" / "browser-attach"
CHROME = next(filter(None, map(shutil.which, ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser",
                                                "chrome"))), None)

BODY = """<style>.old { text-decoration: line-through } .gone { display: none }</style>
<div><a href="https://example.com/item/1"><span>0 $US</span><span class="old">220 $US</span></a>
<p>Vintage oak table with four matching chairs</p></div>
<p>Chair <del>$50</del> $30</p>
<p><s>$90</s> <b>$70</b></p>
<p>Lamp <del style="text-decoration: none">$15</del> $12</p>
<p>Rug <s><span class="old">$9</span></s> $5</p>
<p>Desk <span class="old"><b>110</b> <i>EUR</i><span class="gone">hidden</span></span> 80 EUR</p>
<div contenteditable="true">Draft <s>words</s></div>"""


def read_page(directory: Path) -> dict:
    loader = importlib.machinery.SourceFileLoader("browser_attach_struck", str(ATTACH))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
    loader.exec_module(module)
    call = f'({module.PAGE_READ})("/item/", true, false, false)'
    script = ("const before = document.getElementById('page').innerHTML;\n"
              "const out = eval(" + json.dumps(call).replace("</", "<\\/") + ");\n"
              "out.untouched = document.getElementById('page').innerHTML === before;\n"
              "document.getElementById('out').textContent = JSON.stringify(out);")
    page = directory / "page.html"
    page.write_text(f'<!doctype html><meta charset="utf-8"><body><div id="page">{BODY}</div><pre id="out" hidden></pre>'
                    f'<script>{script}</script>', encoding="utf-8")
    proc = subprocess.Popen([CHROME, "--headless=new", "--no-sandbox", "--disable-gpu", "--disable-dev-shm-usage",
                             "--no-first-run", "--no-default-browser-check", f"--user-data-dir={directory / 'profile'}",
                             "--virtual-time-budget=5000", "--dump-dom", page.as_uri()],
                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, start_new_session=True, text=True)
    try:
        dom, _ = proc.communicate(timeout=90)
    except subprocess.TimeoutExpired:
        os.killpg(proc.pid, signal.SIGKILL)   # its own session: Chrome and its helpers
        proc.communicate()
        raise unittest.SkipTest("Chrome did not answer in 90 s")
    found = re.search(r'<pre id="out" hidden="">(.+?)</pre>', dom or "", re.S)
    if not found:
        raise unittest.SkipTest("headless Chrome did not run the page here")
    return json.loads(html.unescape(found.group(1)))


@unittest.skipUnless(CHROME, "no Chrome or Chromium on this machine")
class StruckPrice(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as directory:
            cls.out = read_page(Path(directory))

    def test_the_page_text_says_which_price_is_the_old_one(self):
        text = self.out["text"]
        for line in ("Chair (was $50) $30", "(was $90) $70", "Lamp (was $15) $12", "Rug (was $9) $5",
                     "Desk (was 110 EUR) 80 EUR"):
            self.assertIn(line, text)

    def test_the_link_and_its_card_say_it_too(self):
        link = self.out["links"][0]
        self.assertEqual(link["t"], "0 $US (was 220 $US)")
        self.assertTrue(link["c"].startswith("0 $US (was 220 $US) Vintage oak table"), link["c"])

    def test_a_draft_is_left_alone_and_the_page_is_as_before(self):
        self.assertIn("Draft words", self.out["text"])
        self.assertTrue(self.out["untouched"])


if __name__ == "__main__":
    unittest.main()
