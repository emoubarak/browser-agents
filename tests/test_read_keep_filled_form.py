"""Issue #35: `admin read N URL --keep` on the kept page loaded it again and emptied the form that had been filled.

Standard library only, like the rest of this folder. No browser: the commands that drive the page are faked.
"""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "browsie") not in sys.path:
    sys.path.insert(0, str(ROOT / "browsie"))

ASKED = "https://example.com/sell"
LANDED = "https://example.com/sell/new"   # where the site redirected
RESULTS = "https://example.com/search?q=desk"
# `browsie.mcp_server` in its own process, its third-party imports stubbed: this folder runs without them
PLAIN = """
import sys
from unittest import mock
for n in ("anyio", "mcp", "mcp.server", "mcp.server.mcpserver", "mcp.server.mcpserver.exceptions", "mcp.types"):
    sys.modules[n] = mock.MagicMock()
from browsie.mcp_server import _plain
sys.stdout.write(_plain(sys.stdin.read()))
"""


class Loaded(Exception):
    """The read went on to load the page."""


class ReadKeepOnAFilledForm(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        d = Path(tmp.name)
        env = mock.patch.dict(os.environ, {
            "BROWSIE_DB": str(d / "state.db"), "BROWSIE_SHARED_DB": str(d / "shared.db"), "BROWSIE_HOME": str(d),
            "BROWSIE_CONFIG": str(d / "config.toml"), "BROWSIE_INSTANCE": "browsie"})
        env.start()
        self.addCleanup(env.stop)
        for k in ("BROWSIE_AGENT", "BROWSIE_LAUNCHED"):
            os.environ.pop(k, None)
        from browsie import cli, db, media, service
        self.cli, self.db, self.media = cli, db, media
        self.commits, self.coming = [], []   # the addresses the tab shows, one per look, after an Enter
        self.con = db.connect()
        self.addCleanup(self.con.close)
        service.create_profile(self.con, "p")
        self.tid = service.add_task(self.con, "p", "sell a desk", ["example.com"], shared=True)
        self.con.commit()
        self.tab, self.url = "T1", LANDED
        ident = {"name": "p", "cdp_port": 1}
        task = self.con.execute("select * from tasks where id=?", (self.tid,)).fetchone()
        for obj, name, value in (
                (cli, "_kept_page", lambda con, tid: (task, ident, self.tab)),
                (cli, "_kept_in", lambda con, t: (ident, self.tab)),
                (cli, "read_pages", mock.Mock(side_effect=Loaded)),
                (media, "tab_url", self.tab_url),
                (media, "type_text", self.type_text)):
            p = mock.patch.object(obj, name, value)
            p.start()
            self.addCleanup(p.stop)

    def tab_url(self, port, target):
        if self.coming:
            self.url = self.coming.pop(0)
        return self.url

    def type_text(self, *a, enter=False, **k):
        if enter:
            self.coming = list(self.commits)
        return {"field": "Title"}

    def type(self, enter=False):
        self.cli.cmd_type(SimpleNamespace(id=self.tid, text="Desk", field=None, replace=False, enter=enter))

    def read(self, url):
        self.cli.cmd_read(SimpleNamespace(id=self.tid, urls=[url], links=None, pause="6-11", scroll=0, text_chars=100,
                                          link_cards=False, images=False, click=None, page_data=False, cached=0,
                                          out=None, keep=True))

    def assert_refused(self, url):
        with self.assertRaises(SystemExit) as stop:
            self.read(url)
        self.assertIn(f"admin page {self.tid} --fields", str(stop.exception))
        return str(stop.exception)

    def test_a_search_that_left_the_page_does_not_hold_it(self):
        self.url = ASKED
        self.db.set_meta(self.con, f"opened:{self.tid}", ASKED)
        self.type()
        self.commits = [ASKED, RESULTS]   # the navigation commits after the first look
        self.type(enter=True)
        for url in (ASKED, RESULTS):
            with self.assertRaises(Loaded):
                self.read(url)

    def test_an_enter_that_stays_on_the_page_keeps_it_held(self):
        with mock.patch.object(self.cli, "ENTER_LOADS_S", 0):   # a tag committed: the address does not change
            self.type(enter=True)
        self.assert_refused(LANDED)

    def test_the_connected_ai_is_told_in_the_words_of_its_tools(self):
        self.type()
        refusal = self.assert_refused(LANDED)
        r = subprocess.run([sys.executable, "-c", PLAIN], input=refusal, capture_output=True, text=True,
                           cwd=ROOT / "browsie")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("Call look", r.stdout)
        self.assertNotIn("bin/admin", r.stdout)

    def test_the_filled_page_is_not_loaded_again(self):
        self.type()
        self.assert_refused(LANDED)
        self.assert_refused(LANDED + "/")

    def test_nor_by_the_address_that_redirected_to_it(self):
        # the first `read --keep`, stopped when it starts the browser: the address asked for is noted by then
        with mock.patch.object(self.cli, "_attach_cmd", lambda *a: []), \
                mock.patch.object(self.cli, "_run_child", mock.Mock(side_effect=Loaded)), self.assertRaises(Loaded):
            self.cli.execute_read(self.con, {"name": "p", "proxy": "", "parent": None}, self.tid, [ASKED], keep=True)
        self.type()
        self.assert_refused(ASKED)

    def test_another_address_is_read(self):
        self.type()
        with self.assertRaises(Loaded):
            self.read("https://example.com/other")

    def test_a_page_nothing_was_put_into_is_read_again(self):
        with self.assertRaises(Loaded):
            self.read(LANDED)

    def test_a_tab_opened_since_is_not_the_filled_one(self):
        self.type()
        self.tab = "T2"
        with self.assertRaises(Loaded):
            self.read(LANDED)

    def test_fields_also_says_the_attached_files_and_ticked_boxes(self):
        ticked = {"type": "checkbox", "name": "Delivery", "checked": True}
        files = {"type": "file", "name": "photos", "files": ["desk.jpg"]}

        class Page:
            def __init__(self, *a, **k):
                pass

            def call(self, method, expression="", **k):
                rows = [{"n": 1}] if expression == self_media._FIELDS else [files, ticked]
                return {"result": {"value": rows}}

            def close(self):
                pass

        self_media = self.media
        with mock.patch("browsie.cdp.CDP", Page):
            self.assertEqual(self.media.fields(1, "T1"), [{"n": 1}, files, ticked])


if __name__ == "__main__":
    unittest.main()
