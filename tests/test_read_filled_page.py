"""`admin read` never loads the kept page again once something was typed or uploaded in it (#35: a read `--keep` of the
same address emptied a filled listing form, photos included), and `admin page --fields` says what is attached and ticked.

The first tests play the browser; the last ones run the page's scripts in headless Chrome and are skipped without one.
Standard library only: CI runs this folder with unittest discover as well as pytest.
"""
import contextlib
import gzip
import io
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "browsie") not in sys.path:
    sys.path.insert(0, str(ROOT / "browsie"))

from browsie import cdp, cli, db, media, pages, service, telegram   # noqa: E402

CHROME = shutil.which("google-chrome") or shutil.which("chromium") or shutil.which("chromium-browser")
SELL = "https://shop.example.com/sell"


class Loaded(Exception):
    """The read went on to the browser."""


def temp_data(case):
    """A database, and the kept pages next to it, of this test's own."""
    tmp = Path(tempfile.mkdtemp())
    case.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
    patcher = mock.patch.dict(os.environ, {"BROWSIE_DB": str(tmp / "state.db"), "BROWSIE_SHARED_DB": str(tmp / "shared.db"),
                                           "BROWSIE_CONFIG": str(tmp / "config.toml")})
    patcher.start()
    case.addCleanup(patcher.stop)
    return tmp


class Read(unittest.TestCase):
    """`admin read` on a task whose kept page answers `held`: the addresses of a page with something typed in it."""

    def setUp(self):
        temp_data(self)

    def read(self, url, held, keep=True):
        page = SimpleNamespace(call=lambda method, **p: {"result": {"value": held}}, close=lambda: None)

        def loaded(*a, **k):
            raise Loaded

        a = SimpleNamespace(id=7, urls=[url], keep=keep, links=None, pause="6-11", scroll=0, text_chars=100, link_cards=False,
                            images=False, click=None, page_data=False, cached=0, out=None)
        with mock.patch.object(cli.db, "connect", lambda *a, **k: None), \
                mock.patch.object(cli, "get_task", lambda con, tid: {"status": "en_cours", "shared": 0}), \
                mock.patch.object(cli, "agent_sites", lambda *a, **k: None), \
                mock.patch.object(cli, "agent_mode", lambda: False), \
                mock.patch.object(telegram, "ignored_sites", lambda tid: set()), \
                mock.patch.object(cli, "_kept_in", lambda con, t, **kw: ({"cdp_port": 1}, "T")), \
                mock.patch.object(cdp, "CDP", lambda *a, **k: page), \
                mock.patch.object(cli, "read_pages", loaded), \
                contextlib.redirect_stdout(io.StringIO()):
            cli.cmd_read(a)

    def refused(self, url, held, keep=True):
        with self.assertRaises(SystemExit) as e:
            self.read(url, held, keep)
        self.assertIn("admin page 7 --fields", str(e.exception))

    def test_keep_on_the_filled_page_is_refused(self):
        self.refused(SELL, [SELL])
        self.refused(SELL + "/#photos", [SELL])

    def test_a_read_without_keep_would_close_the_filled_tab_too(self):
        self.refused(SELL, [SELL], keep=False)

    def test_the_address_a_moving_form_was_loaded_at_is_refused(self):
        self.refused(SELL, [SELL + "/step-2", SELL])

    def test_an_address_that_redirected_to_the_filled_page_is_refused(self):
        asked, landed = "https://shop.example.com/new", "https://shop.example.com/sell/draft"
        kept = pages.path(7)   # as bin/browser-attach keeps it (keep_page)
        kept.parent.mkdir(parents=True)
        with gzip.open(kept, "wt", encoding="utf-8") as f:
            f.write(json.dumps({"at": time.time() - 86400, "url": asked, "final_url": landed}) + "\n")
        self.refused(asked, [landed])
        self.refused(asked, [landed], keep=False)

    def test_an_untouched_page_is_read(self):
        with self.assertRaises(Loaded):
            self.read(SELL, [])

    def test_another_address_is_read(self):
        with self.assertRaises(Loaded):
            self.read("https://shop.example.com/help", [SELL])


class Browsers(unittest.TestCase):
    """The guard looks for the kept page, and leaves the task's two browsers where they are."""

    def test_a_page_in_the_spare_browser_is_looked_at_without_switching(self):
        tmp = temp_data(self)
        con = db.connect()
        self.addCleanup(con.close)
        service._insert(con, "work")
        service._insert(con, "work-home", parent="work")
        service._insert(con, "work-away", parent="work", proxy="residential")
        tid = service.add_task(con, "work", "post the listing", [])
        con.execute("update tasks set worker='work-away', spare='work-home', egress_used='proxy' where id=?", (tid,))
        con.commit()
        (tmp / "work-home.json").write_text(json.dumps({"T": tid}))   # the spare holds the task's tab
        page = SimpleNamespace(call=lambda method, **p: {"result": {"value": [SELL]}}, close=lambda: None)

        def state():
            return (tuple(con.execute("select worker, spare, egress_used from tasks where id=?", (tid,)).fetchone()),
                    con.execute("select count(*) from events where task_id=?", (tid,)).fetchone()[0])

        before = state()
        with mock.patch.object(service, "TABS_DIR", tmp), \
                mock.patch.object(media, "task_tab", lambda port, owned, t: next(iter(owned), None)), \
                mock.patch.object(cdp, "CDP", lambda *a, **k: page):
            self.assertEqual(cli.filled_page_refusal(con, tid, ["https://shop.example.com/help"]), "")
            self.assertEqual(state(), before)
            self.assertIn("admin page", cli.filled_page_refusal(con, tid, [SELL]))   # it was found there
            self.assertEqual(state(), before)


PAGES = {
    "/sell": """<!doctype html><meta charset="utf-8"><title>Sell</title>
<form action="/done"><input aria-label="Title" name="title"><button>Save</button></form>
<input type="search" aria-label="Search">
<input type="file" name="photos" multiple>
<label><input type="radio" name="state" checked> Used</label>
<label><input type="checkbox" name="pickup"> Pickup</label>
""",
    "/done": """<!doctype html><meta charset="utf-8"><title>Done</title><input aria-label="Other">""",
}


class Site(BaseHTTPRequestHandler):
    def do_GET(self):
        body = PAGES.get(self.path.split("?")[0], "").encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


@unittest.skipUnless(CHROME, "no Chrome")
class Form(unittest.TestCase):
    """A listing form, through the real CDP path."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        for patcher in (mock.patch.dict(os.environ, {"BROWSIE_SHARED_DB": str(self.tmp / "shared.db")}),
                        mock.patch.object(media, "_pace", lambda *a, **k: 0.0),
                        mock.patch.object(media, "humanize", lambda: None)):
            patcher.start()
            self.addCleanup(patcher.stop)
        server = ThreadingHTTPServer(("127.0.0.1", 0), Site)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.base = f"http://127.0.0.1:{server.server_address[1]}"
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
        self.page = cdp.CDP(self.port, timeout=20, target=self.target)
        self.addCleanup(self.page.close)
        self.page.call("Page.enable")
        self.page.call("Page.navigate", url=self.base + "/sell")
        time.sleep(0.8)

    def held(self):
        return media.filled_addresses(self.port, self.target)

    def type(self, text, field, **how):
        media.type_text(self.port, self.target, text, field, **how)

    def test_typed_text_marks_the_page_wherever_the_form_moves(self):
        self.assertEqual(self.held(), [])
        self.type("Bike", "Title")
        self.assertIn(self.base + "/sell", self.held())
        self.page.call("Runtime.evaluate", expression="history.pushState(null, '', '/step-2')")
        self.assertEqual(self.held(), [self.base + "/step-2", self.base + "/sell"])

    def test_a_search_box_does_not(self):
        self.type("bike", "Search")
        self.assertEqual(self.held(), [])

    def test_the_page_enter_loads_is_not_marked(self):
        self.type("Bike", "Title", enter=True)
        time.sleep(0.8)
        url = self.page.call("Runtime.evaluate", expression="location.href", returnByValue=True)["result"]["value"]
        self.assertTrue(url.startswith(self.base + "/done"), url)
        self.assertEqual(self.held(), [])

    def test_photos_mark_the_page_and_fields_lists_them_with_the_ticked_boxes(self):
        photo = self.tmp / "photo.png"
        photo.write_bytes(b"\x89PNG")
        media.upload(self.port, self.target, [str(photo)])
        self.assertIn(self.base + "/sell", self.held())
        rows = media.fields(self.port, self.target)
        self.assertEqual([r["n"] for r in rows if "n" in r], [1, 2])   # the numbering of --field "#N" is unchanged
        self.assertEqual([r for r in rows if "n" not in r], [
            {"tag": "input", "type": "file", "name": "photos", "files": ["photo.png"]},
            {"tag": "input", "type": "radio", "name": "Used", "ticked": True}])


if __name__ == "__main__":
    unittest.main()
