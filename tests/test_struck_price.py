"""Issue #42: a crossed-out price is read as the old one, not as the current one.

PAGE_READ of bin/browser-attach runs in headless Chrome on a local page. Standard library only, like the rest of this
folder. Skipped where Chrome cannot run a page; an error of PAGE_READ itself fails."""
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

PAGE = """<!doctype html><meta charset="utf-8"><style>.old { text-decoration: line-through }</style><body>
<div><a href="https://example.com/item/1"><span>$0</span><span class="old">$220</span></a>
<p>A desk, free to a good home, pick it up this week</p></div>
<p>Lamp 15 EUR <s>30 EUR</s></p>
<p>Chair <del><b>40</b> EUR</del><ins>25 EUR</ins></p>
<p>Bike 90 <span class="old">110 <i>EUR</i></span></p>
<div contenteditable="true"><s>my draft</s></div>
<pre id="out"></pre>"""

SCRIPT = """
const out = {};
const before = document.body.innerHTML;
try {
  const read = eval(SOURCE);
  out.read = read('/item/', true, false, false);
  try { read('(', false, false, false); } catch (e) { out.refused = true; }   // a read that fails half-way
} catch (e) { out.error = String(e); }
out.restored = document.body.innerHTML === before;
document.getElementById('out').textContent = JSON.stringify(out);
"""


def page_read_source():
    loader = importlib.machinery.SourceFileLoader("browser_attach_struck_price", str(ATTACH))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod.PAGE_READ


def run_in_chrome():
    chrome = shutil.which("google-chrome") or shutil.which("chromium") or shutil.which("chromium-browser")
    if not chrome:
        raise unittest.SkipTest("no Chrome or Chromium on this machine")
    source = json.dumps(page_read_source()).replace("</", "<\\/")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        page = Path(d) / "page.html"
        page.write_text(f"{PAGE}<script>const SOURCE = {source};{SCRIPT}</script>", encoding="utf-8")
        proc = subprocess.Popen([chrome, "--headless=new", "--no-sandbox", "--disable-gpu", "--disable-dev-shm-usage",
                                 "--no-first-run", "--no-default-browser-check", f"--user-data-dir={Path(d) / 'profile'}",
                                 "--virtual-time-budget=5000", "--dump-dom", page.as_uri()],
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, start_new_session=True,
                                encoding="utf-8")
        try:
            dom, _ = proc.communicate(timeout=90)
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGKILL)   # its own session: Chrome and its helpers only
            proc.communicate()
            raise unittest.SkipTest("Chrome did not answer in 90 s")
    found = re.search(r'<pre id="out">(.*?)</pre>', dom or "", re.S)
    if not found or not found.group(1):
        raise unittest.SkipTest("headless Chrome did not run the page here")
    return json.loads(html.unescape(found.group(1)))


class StruckPrice(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = run_in_chrome()

    def setUp(self):
        self.assertNotIn("error", self.out)

    def test_the_text_says_which_price_is_the_old_one(self):
        lines = self.out["read"]["text"].splitlines()
        for line in ("$0 (was $220)", "Lamp 15 EUR (was 30 EUR)", "Chair (was 40 EUR) 25 EUR",
                     "Bike 90 (was 110 EUR)"):
            self.assertIn(line, lines)

    def test_link_text_and_listing_card_say_it_too(self):
        [link] = self.out["read"]["links"]
        self.assertEqual(link["t"], "$0 (was $220)")
        self.assertIn("$0 (was $220) A desk", link["c"])

    def test_a_field_the_user_types_in_is_not_marked(self):
        self.assertIn("my draft", self.out["read"]["text"].splitlines())

    def test_the_page_is_left_as_it_was(self):
        self.assertTrue(self.out["refused"])
        self.assertTrue(self.out["restored"])


if __name__ == "__main__":
    unittest.main()
