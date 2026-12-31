"""While a person has the page a task waits on, the AI's commands on it are refused: a read reloaded a sign-in page under the
person typing in it, then the AI typed in the same fields (browsie#29). With nobody there, the AI goes on: a request may give
its own credentials.

No browser, no network: each command is stopped at its first step towards the browser. Standard library only: CI runs this
folder with unittest discover as well as pytest.
"""
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "browsie"))

from browsie import cli, db, media, orphans, remote, service

URL = "https://example.com/login"
NOVNC = 6081


class Reached(Exception):
    """The command went on to the browser."""


def reached(*a, **k):
    raise Reached()


class PersonHasThePage(unittest.TestCase):
    def patch(self, patcher):
        patcher.start()
        self.addCleanup(patcher.stop)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.patch(mock.patch.dict(os.environ, {"BROWSIE_DB": str(self.tmp / "state.db"), "BROWSIE_SHARED_DB": str(self.tmp / "shared.db"),
                                                "BROWSIE_CONFIG": str(self.tmp / "config.toml"), "BROWSIE_LAUNCHED": ""}))
        self.viewers = set()   # the local ports with an open connection: a full browser on screen
        for owner, name, value in (
                (remote, "TOKENS", self.tmp / "handoff"), (orphans, "viewer_ports", lambda: self.viewers),
                (service, "TABS_DIR", self.tmp / "tabs"), (service, "preparing", reached), (media, "task_tab", reached),
                (cli, "load_env", lambda: None), (cli, "_attach_cmd", lambda *a: []), (cli, "_scout_page", lambda *a: None),
                (cli, "_run_child", reached), (cli.decision, "env", lambda *a: {}), (cli.lanes, "wanted", lambda *a: 1)):
            self.patch(mock.patch.object(owner, name, value))
        remote.HOLDERS.clear()
        self.addCleanup(remote.HOLDERS.clear)
        self.con = db.connect()
        self.addCleanup(self.con.close)
        self.con.execute("insert into identities (name, cdp_port, novnc_port, created_at) values ('pro', 9301, ?, 0)", (NOVNC,))
        self.con.execute("update identities set observed='running'")
        self.con.commit()
        self.tid = service.add_task(self.con, "pro", "read my orders", ["example.com"], shared=True)
        self.status("login")

    def status(self, status):
        self.con.execute("update tasks set status=?, detail=? where id=?", (status, f"on {URL}", self.tid))
        self.con.commit()

    def commands(self):
        """What each way into the page does: `jev` and `read` as they start, then once they hold the browser, then `type`,
        `click` and the others on the page left open."""
        ident = self.con.execute("select * from identities where name='pro'").fetchone()
        out = {}
        for name, run in (("start", lambda: cli._prepare(self.con, self.tid, [URL])),
                          ("read", lambda: cli.execute_read(self.con, ident, self.tid, [URL], echo=False)),
                          ("jev", lambda: cli.execute_step(self.con, ident, self.tid, URL, "sign in")),
                          ("type, click", lambda: cli._kept_page(self.con, self.tid))):
            try:
                run()
                out[name] = "ran"
            except Reached:
                out[name] = "reached the browser"
            except SystemExit as exc:
                out[name] = str(exc)
        return out

    def assert_refused(self):
        for name, said in self.commands().items():
            self.assertIn("the user has the page", said, name)
        self.assertEqual(self.con.execute("select status from tasks where id=?", (self.tid,)).fetchone()[0], "login")

    def assert_free(self):
        self.assertEqual(set(self.commands().values()), {"reached the browser"})

    def test_the_take_over_page_holds_the_page(self):
        self.assertTrue(remote.hold(self.tid, "phone"))
        self.assert_refused()

    def test_the_full_browser_holds_it_too(self):
        for port in (NOVNC, NOVNC + 1000):   # its web page, its video
            self.viewers = {port}
            self.assert_refused()

    def test_with_nobody_there_the_ai_signs_in_by_itself(self):
        self.viewers = {NOVNC + 1}   # another browser's screen
        self.assert_free()

    def test_a_person_who_left_lets_it_go(self):
        remote.hold(self.tid, "phone")
        self.assertTrue(remote.leave(self.tid, "phone"))   # the page was closed
        self.assert_free()
        remote.hold(self.tid, "phone")
        old = time.time() - remote.IDLE_S - 1   # or it stopped asking long ago
        os.utime(remote.TOKENS / f"{self.tid}.held", (old, old))
        self.assert_free()

    def test_a_task_that_no_longer_waits_is_not_held(self):
        remote.hold(self.tid, "phone")
        self.viewers = {NOVNC}
        self.status("en_cours")   # « I'm signed in »: watching the AI work does not stop it
        self.assert_free()


if __name__ == "__main__":
    unittest.main()
