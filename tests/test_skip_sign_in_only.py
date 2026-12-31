"""Issue #25: « Skip » on a task that only asks for a sign-in must end it, not leave it
« en cours » with nobody driving it (« Working... » for ever, no AI ever started).

The task here is a plain task whose goal is exactly « Sign in to SITE »: it has no
« watch » event (it did not come from service.reconnect_profile or the bell) and
``launch`` is empty, as in the report. Standard library only, like the rest of this folder.
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class SkipSignInOnly(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.env = {k: os.environ.get(k) for k in
                    ("BROWSIE_DB", "BROWSIE_SHARED_DB", "BROWSIE_HOME", "BROWSIE_CONFIG", "BROWSIE_INSTANCE",
                     "ORCHESTRATOR_HARNESS", "ORCHESTRATOR_MODEL", "LAUNCH_ENGINES", "LOCAL_ONLY",
                     "OPENROUTER_API_KEY", "TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID", "NTFY_URL")}
        for k in list(self.env)[5:]:
            os.environ[k] = ""
        tmp = Path(self.tmp.name)
        os.environ["BROWSIE_DB"] = str(tmp / "state.db")
        os.environ["BROWSIE_SHARED_DB"] = str(tmp / "shared.db")
        os.environ["BROWSIE_HOME"] = str(tmp)
        os.environ["BROWSIE_CONFIG"] = str(tmp / "config.toml")
        os.environ["BROWSIE_INSTANCE"] = "browsie"
        if str(ROOT / "browsie") not in sys.path:
            sys.path.insert(0, str(ROOT / "browsie"))
        from browsie import db, human, service
        self.db, self.human, self.service = db, human, service
        self.con = db.connect()
        service.create_profile(self.con, "p")

    def tearDown(self):
        self.con.close()
        self.tmp.cleanup()
        for k, v in self.env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def waiting_login(self, goal):
        """A task waiting on a login step, no AI ever started on it (launch empty), no watch event."""
        tid = self.service.add_task(self.con, "p", goal, ["example.com"], shared=True)
        self.con.execute("update tasks set status='login', detail='login needed on https://example.com/' "
                         "where id=?", (tid,))
        self.con.commit()
        t = self.con.execute("select * from tasks where id=?", (tid,)).fetchone()
        self.assertEqual(t["launch"], "")
        self.assertIsNone(self.con.execute("select 1 from events where task_id=? and kind='watch'",
                                           (tid,)).fetchone())
        return tid

    def test_skip_on_a_sign_in_only_task_ends_it(self):
        for goal in ("Sign in to example.com", "Log back in to example.com"):
            with self.subTest(goal=goal):
                tid = self.waiting_login(goal)
                said = self.human.ignore(self.con, tid, "the back-office")
                t = self.con.execute("select * from tasks where id=?", (tid,)).fetchone()
                # It ends (a stop wish for the host, as for a reconnect task), it does not go back en_cours.
                self.assertEqual(t["wish"], "stop")
                self.assertNotEqual(t["status"], "en_cours")
                self.assertEqual(t["launch"], "")
                self.assertEqual(t["result"], "You did not sign in to example.com.")
                self.assertIn("Not signed in to example.com", said)
                events = [m for (m,) in self.con.execute(
                    "select message from events where task_id=? and kind='status'", (tid,))]
                self.assertTrue(any("the task ends" in m for m in events), events)
                self.assertTrue(self.service.skipped_handoff(self.con, tid))
                confirm = self.human.actions(t, "example.com")["skip_confirm"]
                self.assertIn("ends the task", confirm)

    def test_skip_on_a_task_with_another_goal_still_goes_on(self):
        tid = self.waiting_login("read the newest listings on example.com")
        self.human.ignore(self.con, tid, "the back-office")
        t = self.con.execute("select * from tasks where id=?", (tid,)).fetchone()
        self.assertEqual(t["status"], "en_cours")
        self.assertEqual(t["wish"], "")
        self.assertIn("the task goes on without this site", t["detail"])
        confirm = self.human.actions(t, "example.com")["skip_confirm"]
        self.assertIn("goes on without this site", confirm)


if __name__ == "__main__":
    unittest.main()
