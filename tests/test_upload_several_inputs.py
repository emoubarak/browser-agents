"""`admin upload` on a page with several file inputs says which one got the files and what the others are (#53: on
Odoo's product form the photos landed in the « Attach files » panel, the picture stayed empty, and nothing said so).

The first tests play the page; the last one runs the page's script in headless Chrome and is skipped without one.
Standard library only: CI runs this folder with unittest discover as well as pytest.
"""
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.request
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "browsie") not in sys.path:
    sys.path.insert(0, str(ROOT / "browsie"))

from browsie import cdp, media   # noqa: E402

CHROME = shutil.which("google-chrome") or shutil.which("chromium") or shutil.which("chromium-browser")
PAGE = """<!doctype html><meta charset="utf-8"><title>New product</title>
<div name="image_1920"><button aria-label="Edit picture" style="width:40px;height:40px"></button>
<input type="file" id="picture" accept="image/*" style="display:none"></div>
<div><button>Attach files</button><input type="file" id="attachments" multiple style="display:none"></div>
"""


class FakePage:
    """A page whose file inputs are `said`, as the script describes them (the last one is the one filled)."""
    def __init__(self, said):
        self.said, self.filled = said, []

    def call(self, method, **p):
        if method == "Runtime.evaluate":
            expression = p["expression"]
            if not expression.startswith(media._INPUTS):
                return {"result": {"value": "u"}}
            return {"result": {"value": self.said} if expression.endswith(", true)") else {"objectId": "f1"}}
        if method == "DOM.setFileInputFiles":
            self.filled.append(p["objectId"])
        return {}

    def close(self):
        pass


class Answer(unittest.TestCase):
    def upload(self, said):
        page = FakePage(said)
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.dict(os.environ, {"BROWSIE_SHARED_DB": str(Path(tmp) / "shared.db")}), \
                mock.patch.object(cdp, "CDP", lambda *a, **k: page), mock.patch.object(media.time, "sleep"):
            out = media.upload(1, "t", ["/files/photo.webp"])
        self.assertEqual(page.filled, ["f1"])
        return json.loads(json.dumps(out))

    def test_several_inputs_are_named(self):
        out = self.upload(["Edit picture (picture)", "Attach files (attachments)"])
        self.assertEqual(out["input"], "Attach files (attachments)")
        self.assertEqual(out["other_inputs"], ["Edit picture (picture)"])
        self.assertIn("the last of 2", out["how"])
        self.assertIn("--click", out["choose"])

    def test_one_input_changes_nothing(self):
        out = self.upload(["Edit picture (picture)"])
        self.assertEqual(out, {"files": ["/files/photo.webp"], "how": "the page's file input", "url": "u"})


@unittest.skipUnless(CHROME, "no Chrome")
class ProductForm(unittest.TestCase):
    """A picture field and an attachments panel, through the real CDP path."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        env = mock.patch.dict(os.environ, {"BROWSIE_SHARED_DB": str(self.tmp / "shared.db")})
        env.start()
        self.addCleanup(env.stop)
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            self.port = sock.getsockname()[1]
        proc = subprocess.Popen([CHROME, "--headless=new", "--no-sandbox", "--disable-gpu",
                                 f"--remote-debugging-port={self.port}", f"--user-data-dir={self.tmp / 'chrome'}",
                                 "about:blank"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(proc.wait, 10)
        self.addCleanup(proc.terminate)   # cleanups run last first: terminate, then wait
        for _ in range(60):
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{self.port}/json/version", timeout=1)
                break
            except OSError:
                time.sleep(0.25)
        else:
            self.skipTest("Chrome did not start")
        browser = cdp.CDP(self.port)
        self.target = browser.call("Target.createTarget", url="about:blank")["targetId"]
        browser.close()
        (self.tmp / "product.html").write_text(PAGE, encoding="utf-8")
        self.page = cdp.CDP(self.port, timeout=20, target=self.target)
        self.addCleanup(self.page.close)
        self.page.call("Page.enable")
        self.page.call("Page.navigate", url=(self.tmp / "product.html").as_uri())
        time.sleep(0.8)

    def test_the_picture_field_is_listed_beside_the_panel_that_got_the_photo(self):
        photo = self.tmp / "photo.webp"
        photo.write_bytes(b"RIFF\0\0\0\0WEBP")
        out = media.upload(self.port, self.target, [str(photo)])
        self.assertEqual(out.get("input"), "Attach files (attachments)", out)
        self.assertEqual(out.get("other_inputs"), ["Edit picture (picture)"], out)
        counts = self.page.call("Runtime.evaluate", returnByValue=True, expression=
                                "[picture.files.length, attachments.files.length]")["result"]["value"]
        self.assertEqual(counts, [0, 1])


if __name__ == "__main__":
    unittest.main()
