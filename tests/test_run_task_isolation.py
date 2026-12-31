"""Issue #30: a launched run reads its own task only, and a password written in a
request does not stay in clear in the history once the sign-in is done.

The run that leaked in the trial had ``BROWSIE_AGENT=1``; the launcher also
writes the task it works on in ``BROWSIE_LAUNCHED``. Either mark alone must
confine it: a shell that blanks one of them (seen in a harness run) must not
open every other task of the instance again. Standard library only, like the
rest of this folder.
"""
import contextlib
import io
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
PASSWORD = "demo1234"


class RunTaskIsolation(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.env = {k: os.environ.get(k) for k in
                    ("BROWSIE_DB", "BROWSIE_SHARED_DB", "BROWSIE_HOME", "BROWSIE_CONFIG", "BROWSIE_INSTANCE",
                     "BROWSIE_AGENT", "BROWSIE_LAUNCHED")}
        os.environ.pop("BROWSIE_AGENT", None)
        os.environ.pop("BROWSIE_LAUNCHED", None)
        tmp = Path(self.tmp.name)
        os.environ["BROWSIE_DB"] = str(tmp / "state.db")
        os.environ["BROWSIE_SHARED_DB"] = str(tmp / "shared.db")
        os.environ["BROWSIE_HOME"] = str(tmp)
        os.environ["BROWSIE_CONFIG"] = str(tmp / "config.toml")
        os.environ["BROWSIE_INSTANCE"] = "browsie"
        if str(ROOT / "browsie") not in sys.path:
            sys.path.insert(0, str(ROOT / "browsie"))
        from browsie import cli, db, service
        self.cli, self.db, self.service = cli, db, service
        self.con = db.connect()
        service.create_profile(self.con, "p")
        self.own = service.add_task(self.con, "p", "read the newest listings on example.com", [])
        self.other = service.add_task(
            self.con, "p", f"log in on example.com, my password is {PASSWORD}, then read the listings", [])

    def tearDown(self):
        self.con.close()
        self.tmp.cleanup()
        for k, v in self.env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def run_admin(self, *argv):
        out = io.StringIO()
        with mock.patch.object(sys, "argv", ["admin", *argv]), contextlib.redirect_stdout(out):
            try:
                self.cli.main()
                code = None
            except SystemExit as exc:
                code = exc.code
        return code, out.getvalue()

    def refused(self, code, out):
        self.assertTrue(code not in (None, 0), f"command went through (exit {code!r}): {out}")
        self.assertNotIn(PASSWORD, out)

    def test_an_agent_run_without_a_launched_task_sees_no_task(self):
        os.environ["BROWSIE_AGENT"] = "1"   # what the issue names; no task said
        self.refused(*self.run_admin("task", "show", str(self.other)))
        self.refused(*self.run_admin("task", "list"))

    def test_a_launched_run_sees_its_own_task_only(self):
        os.environ["BROWSIE_LAUNCHED"] = str(self.own)   # the agent flag blanked: still confined
        self.refused(*self.run_admin("task", "show", str(self.other)))
        code, out = self.run_admin("task", "show", str(self.own))
        self.assertIsNone(code)
        self.assertIn("read the newest listings", out)
        self.assertNotIn(PASSWORD, out)
        code, out = self.run_admin("task", "list")
        self.assertIsNone(code)
        self.assertIn(f"#{self.own}", out)
        self.assertNotIn(PASSWORD, out)

    def test_sources_and_a_direct_show_are_refused_too(self):
        os.environ["BROWSIE_AGENT"] = "1"
        os.environ["BROWSIE_LAUNCHED"] = str(self.own)
        self.refused(*self.run_admin("task", "sources"))
        with contextlib.redirect_stdout(io.StringIO()) as out, self.assertRaises(SystemExit):
            self.cli.cmd_task(SimpleNamespace(action="show", id=self.other))
        self.assertNotIn(PASSWORD, out.getvalue())

    def test_the_password_leaves_the_history_once_signed_in(self):
        for goal, secret in ((f"log in, my password is {PASSWORD}, then read", PASSWORD),
                             ("connecte-toi, mot de passe : Soleil42 !", "Soleil42")):
            with self.subTest(goal=goal):
                tid = self.service.add_task(self.con, "p", goal, [])
                self.db.add_event(self.con, tid, "consigne", f"From the back-office (test): {goal}")
                self.con.execute("update tasks set status='login' where id=?", (tid,))
                self.con.commit()
                self.cli.set_status(self.con, tid, "en_cours", "signed in by hand")
                row = self.con.execute("select goal from tasks where id=?", (tid,)).fetchone()
                self.assertNotIn(secret, row["goal"])
                self.assertIn("•••", row["goal"])   # the request stays readable, the secret does not
                history = " ".join(m for (m,) in self.con.execute(
                    "select message from events where task_id=?", (tid,)))
                self.assertNotIn(secret, history)


if __name__ == "__main__":
    unittest.main()
