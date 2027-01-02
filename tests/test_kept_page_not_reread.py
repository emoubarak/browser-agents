"""`admin read` on the address of the kept page must not reload it once a form was filled there (#35): the reload emptied
the title, price, description and photos.

The tab is a stand-in and the read itself is only recorded; browsie/tests/test_read_filled_page.py runs the page's scripts
in headless Chrome. Standard library only: CI runs this folder with unittest discover as well as pytest.
"""
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "browsie") not in sys.path:
    sys.path.insert(0, str(ROOT / "browsie"))

SELL = "https://example.com/sell"


class Tab:
    """The kept tab: its current document remembers whether it was marked as filled."""

    def __init__(self):
        self.marked = False

    def call(self, method, **p):
        expression = p.get("expression") or ""
        if "__browsie_filled = true" in expression:
            self.marked = True
        return {"result": {"value": self.marked if "__browsie_filled ===" in expression else None}}

    def close(self):
        pass


class KeptPage(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        tmp = Path(tmp.name)
        env = mock.patch.dict(os.environ, {"BROWSIE_DB": str(tmp / "state.db"), "BROWSIE_SHARED_DB": str(tmp / "shared.db"),
                                           "BROWSIE_HOME": str(tmp), "BROWSIE_CONFIG": str(tmp / "config.toml"),
                                           "BROWSIE_INSTANCE": "browsie"})
        env.start()
        self.addCleanup(env.stop)
        os.environ.pop("BROWSIE_AGENT", None)
        os.environ.pop("BROWSIE_LAUNCHED", None)
        from browsie import cdp, cli, db, media, service
        self.cli = cli

        con = db.connect()
        self.addCleanup(con.close)
        service.create_profile(con, "p")
        con.execute("update identities set desired='running', observed='running' where name='p'")
        con.commit()
        self.tid = service.add_task(con, "p", "sell a bike", ["example.com"], shared=True)
        (tmp / "tabs").mkdir()
        (tmp / "tabs" / "p.json").write_text(json.dumps({"T7": self.tid}))

        tab, self.reads = Tab(), []
        pages = json.dumps([{"id": "T7", "type": "page", "url": SELL}]).encode()
        self.patch(service, "TABS_DIR", tmp / "tabs")
        self.patch(media.urllib.request, "urlopen", lambda url, timeout=0: io.BytesIO(pages))
        self.patch(cdp, "CDP", lambda *a, **k: tab)
        self.patch(media, "type_text", lambda *a, **k: {"field": "Title"})
        self.patch(media, "select_option", lambda *a, **k: {"selected": "Bikes"})
        self.patch(cli, "note_gestures", lambda *a, **k: None)
        self.patch(cli, "downloaded", lambda *a, **k: [])
        self.patch(cli, "read_pages", lambda browser, urls, *a, **k: (self.reads.append(list(urls)) or [], {}))

    def patch(self, owner, name, value):
        patcher = mock.patch.object(owner, name, value)
        patcher.start()
        self.addCleanup(patcher.stop)

    def run_command(self, command, **args):
        with contextlib.redirect_stdout(io.StringIO()):
            command(SimpleNamespace(id=self.tid, **args))

    def read(self, keep):
        self.run_command(self.cli.cmd_read, urls=[SELL], links=None, pause="6-11", scroll=0, text_chars=100,
                         link_cards=False, images=False, click=None, page_data=False, cached=0, out=None, keep=keep)

    def assert_refused(self):
        for keep in (True, False):
            with self.subTest(keep=keep):
                with self.assertRaisesRegex(SystemExit, f"already open and filled.*admin page {self.tid} --fields"):
                    self.read(keep)
        self.assertEqual(self.reads, [])

    def test_a_page_with_typed_text_is_not_read_again(self):
        self.run_command(self.cli.cmd_type, text="Bike", field="Title", replace=False)
        self.assert_refused()

    def test_a_page_with_a_chosen_option_is_not_read_again(self):
        self.run_command(self.cli.cmd_select, field="Category", option="Bikes")
        self.assert_refused()

    def test_a_page_with_nothing_filled_is_read(self):
        self.read(True)
        self.assertEqual(self.reads, [[SELL]])


if __name__ == "__main__":
    unittest.main()
