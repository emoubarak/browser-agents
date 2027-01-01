"""Issue #49: a 2FA done by hand on a task a terminal drives (`admin read --keep`, `admin click`, no run of its own)
must not start an AI on it: that AI opens another page in the kept tab while the terminal is about to read what the code
unlocked. « Done », « Skip » and a reply give the task back to the terminal. Standard library only, like the rest of
this folder.
"""
import contextlib
import io
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]


class TerminalStepDone(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        empty = ("LAUNCH_ENGINES", "LOCAL_ONLY", "LOCAL_MODEL_URL", "OPENROUTER_API_KEY", "TELEGRAM_BOT_TOKEN",
                 "TELEGRAM_CHAT_ID", "NTFY_URL", "BROWSIE_LAUNCHED", "BROWSIE_AGENT", "BROWSIE_GUARD_REQUIRED")
        self.env = {k: os.environ.get(k) for k in
                    ("BROWSIE_DB", "BROWSIE_SHARED_DB", "BROWSIE_HOME", "BROWSIE_CONFIG", "BROWSIE_INSTANCE", *empty)}
        for k in empty:
            os.environ[k] = ""
        tmp = Path(self.tmp.name)
        os.environ["BROWSIE_DB"] = str(tmp / "state.db")
        os.environ["BROWSIE_SHARED_DB"] = str(tmp / "shared.db")
        os.environ["BROWSIE_HOME"] = str(tmp)
        os.environ["BROWSIE_CONFIG"] = str(tmp / "config.toml")
        os.environ["BROWSIE_INSTANCE"] = "browsie"
        # a default AI is configured: without one nothing would be started anyway
        (tmp / "config.toml").write_text('[use]\nrun = "haiku"\nresume = "haiku"\n')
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

    def waiting_2fa(self, steps=True, engine="", goal="read the recovery codes on example.com"):
        """A task waiting on a 2FA code; `steps`: a page was read on it from a terminal; `engine`: a run was asked on it."""
        tid = self.service.add_task(self.con, "p", goal, ["example.com"], shared=True)
        if steps:
            self.db.add_event(self.con, tid, "read", json.dumps({"pages": [{"url": "https://example.com/security"}]}))
        self.con.execute("update tasks set status='2fa', detail='on https://example.com/2fa', launch_engine=? where id=?",
                         (engine, tid))
        self.con.commit()
        return tid

    def task(self, tid):
        return self.con.execute("select * from tasks where id=?", (tid,)).fetchone()

    def journal(self, tid):
        return [m for (m,) in self.con.execute("select message from events where task_id=? order by id", (tid,))]

    def end(self, tid):
        """The terminal ends its task."""
        self.con.execute("update tasks set status='termine', updated_at=? where id=?", (time.time() + 1, tid))
        self.con.commit()

    def show(self, tid):
        """What `admin task show N` prints."""
        from browsie import cli
        out = io.StringIO()
        with mock.patch.object(sys, "argv", ["admin", "task", "show", str(tid)]), contextlib.redirect_stdout(out):
            cli.main()
        return out.getvalue()

    def assert_no_ai(self, tid):
        t = self.task(tid)
        self.assertEqual((t["status"], t["launch"], t["launch_engine"]), ("en_cours", "", ""))

    def test_done_gives_the_page_back_and_starts_no_ai(self):
        tid = self.waiting_2fa()
        said = self.human.step_done(self.con, tid, "the take-over page")
        self.assert_no_ai(tid)
        self.assertIn("no AI was started", said)
        self.assertTrue(any("given back to the terminal" in m for m in self.journal(tid)), self.journal(tid))

    def test_skip_starts_no_ai(self):
        tid = self.waiting_2fa()
        self.assertIn("no AI was started", self.human.ignore(self.con, tid, "the back-office"))
        self.assert_no_ai(tid)

    def test_a_reply_is_kept_for_the_terminal(self):
        tid = self.waiting_2fa()
        said = self.human.send_back(self.con, tid, "I did not get a code", "the take-over page", cant=True)
        self.assert_no_ai(tid)
        self.assertIn("no AI was started", said)
        self.assertIn("I did not get a code", self.task(tid)["followup"])
        self.assertTrue(any("(the terminal): " in m for m in self.journal(tid)), self.journal(tid))

    def test_a_reply_is_printed_once_by_task_show(self):
        tid = self.waiting_2fa()
        self.human.send_back(self.con, tid, "use the backup code", "the back-office")
        self.assertIn('"followup": "The user wrote in Browsie: use the backup code"', self.show(tid))
        self.assertEqual(self.task(tid)["followup"], "")
        self.assertIn('"followup": ""', self.show(tid))

    def test_an_ended_terminal_task_keeps_no_unread_reply_and_no_password(self):
        from browsie import launcher, passwords
        passwords.tick(self.con)   # its first pass only marks where to start from
        tid = self.waiting_2fa(goal="sign in to example.com with password Zx9!kQ2v and read the recovery codes")
        self.human.send_back(self.con, tid, "I did not get a code", "the back-office")
        launcher.taken_up(self.con)
        self.assertIn("I did not get a code", self.task(tid)["followup"])   # the task is open: the words wait
        self.end(tid)
        launcher.taken_up(self.con)
        passwords.tick(self.con)
        self.assertEqual(self.task(tid)["followup"], "")
        self.assertNotIn("Zx9!kQ2v", self.task(tid)["goal"])

    def test_a_follow_up_that_asks_for_a_run_is_not_dropped(self):
        from browsie import launcher
        tid = self.waiting_2fa()
        self.end(tid)
        self.service.request_followup(self.con, tid, "read them again", "haiku")
        launcher.taken_up(self.con)
        self.assertEqual((self.task(tid)["followup"], self.task(tid)["launch"]), ("read them again", "demandee"))

    def test_the_questions_promise_no_ai_on_a_terminal_task(self):
        tid = self.waiting_2fa()
        self.assertEqual(self.human.actions(self.task(tid))["confirm"], "Step “2FA code” done by hand? The task goes on.")
        self.con.execute("update tasks set status='a_valider' where id=?", (tid,))
        self.assertNotIn("AI", self.human.actions(self.task(tid))["skip_confirm"])
        page = (ROOT / "browsie" / "browsie" / "remote.html").read_text(encoding="utf-8")
        self.assertNotIn("The AI takes the page back", page)

    def test_a_run_can_still_be_asked(self):
        tid = self.waiting_2fa()
        self.human.step_done(self.con, tid, "the back-office")
        self.con.execute("update tasks set updated_at=0 where id=?", (tid,))   # the terminal has been gone for a while
        self.service.request_launch(self.con, tid, "haiku")
        self.assertEqual((self.task(tid)["launch"], self.task(tid)["launch_engine"]), ("demandee", "haiku"))

    def test_a_task_a_run_was_asked_on_is_resumed(self):
        tid = self.waiting_2fa(engine="haiku")
        self.human.step_done(self.con, tid, "the back-office")
        self.assertEqual(self.task(tid)["launch"], "demandee")

    def test_a_task_nothing_was_done_on_is_started(self):
        tid = self.waiting_2fa(steps=False)
        self.human.step_done(self.con, tid, "the back-office")
        self.assertEqual(self.task(tid)["launch"], "demandee")


if __name__ == "__main__":
    unittest.main()
