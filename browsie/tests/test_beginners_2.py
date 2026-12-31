"""What the second run of the four fake beginners found (31/12/2026)."""
import json
import os
import subprocess
import sys
import time
from types import SimpleNamespace

import pytest

from browsie import cli, db, launcher, service

URL = "https://northbay.test/"


@pytest.fixture
def task(tmpdb):
    service._insert(tmpdb, "work")
    tid = service.add_task(tmpdb, "work", "get my invoice", [])
    tmpdb.commit()
    return tmpdb, tid


def reads(con, tid, *pages):
    db.add_event(con, tid, "read", json.dumps({"pages": list(pages)}))
    con.commit()


def test_stop_never_reaches_the_same_task_number_of_another_browsie(tmp_path):
    def admin(home):
        return subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)", "x/admin", "read", "987655"], cwd=tmp_path,
                                env={**os.environ, "BROWSIE_HOME": str(home)})
    mine, other = admin(launcher.HOME), admin(tmp_path)
    try:
        time.sleep(0.3)
        assert launcher.task_processes(987655) == [mine.pid]
    finally:
        mine.kill(); other.kill(); mine.wait(); other.wait()


@pytest.mark.parametrize("argv, inside", [
    (["{home}/browsie/.venv/bin/admin", "read", "987656"], True), (["/elsewhere/browsie/.venv/bin/admin", "read", "987656"], False),
    (["--project", "{home}/browsie", "admin", "read", "987656"], True), (["--project", "/elsewhere/browsie", "admin", "read", "987656"], False)])
def test_a_command_typed_in_a_terminal_is_known_by_the_admin_it_runs(tmp_path, argv, inside):
    env = {k: v for k, v in os.environ.items() if k != "BROWSIE_HOME"}
    p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)", *(a.format(home=launcher.HOME) for a in argv)], cwd=tmp_path, env=env)
    try:
        time.sleep(0.3)
        assert launcher.task_processes(987656) == ([p.pid] if inside else [])
    finally:
        p.kill(); p.wait()


def test_a_sign_in_is_kept_when_the_page_that_asked_for_it_is_read_afterwards(task):
    con, tid = task
    db.add_event(con, tid, "status", f"login on {URL}")
    db.add_event(con, tid, "status", f"en_cours resumed after login (on {URL})")
    reads(con, tid, {"url": URL, "needs": "login"})
    assert not service.read_past_the_wall(con, tid)
    reads(con, tid, {"url": "https://northbay.test/help", "needs": None})   # a public page of the site proves nothing
    assert not service.read_past_the_wall(con, tid)
    reads(con, tid, {"url": URL + "?from=login", "needs": None, "error": None})
    assert service.read_past_the_wall(con, tid)


def test_a_page_read_a_third_time_with_the_same_text_says_so(task):
    con, tid = task
    page = {"url": URL, "text": "Peugeot 180 EUR Paris"}
    for n in range(3):
        assert not cli.same_again(con, tid, [page])
        reads(con, tid, {"url": URL, "print": cli._print(page["text"]), "needs": None})
    assert "nothing more" in cli.same_again(con, tid, [page])
    assert not cli.same_again(con, tid, [{**page, "text": "another text"}])


def test_the_person_is_told_once_of_a_wall_and_the_button_stays(task, monkeypatch):
    con, tid = task
    con.execute("update tasks set status='login', detail=? where id=?", (f"on {URL}", tid))
    con.commit()
    told = []
    monkeypatch.setattr(cli, "set_status", lambda *a, **k: told.append(a[2:]))
    monkeypatch.setattr(service, "snapshot_login", lambda *a: None)
    ident = {"cdp_port": 1, "parent": None, "proxy": ""}
    cli._handoff(con, tid, ident, "login", URL)
    assert told == []
    cli._handoff(con, tid, ident, "captcha", URL)
    assert told == [("captcha", f"on {URL}")]


def test_an_instruction_waiting_on_an_ended_task_starts_within_seconds(task, monkeypatch):
    con, tid = task
    killed = []
    monkeypatch.setattr(launcher, "_pid_of", lambda t: 4242)
    monkeypatch.setattr(launcher, "harness", lambda e: "claude" if e == "sonnet" else "opencode")
    monkeypatch.setattr(launcher.os, "kill", lambda pid, sig: killed.append(pid))

    def state(**kw):
        for k, v in {"status": "termine", "launch": "en_cours", "followup": "and post it", "wish": "", "launch_engine": "deepseek",
                     "updated_at": time.time() - 60, **kw}.items():
            con.execute(f"update tasks set {k}=? where id=?", (v, tid))
        con.commit()
        killed.clear()
        launcher.end_talk(con)
        return killed == [4242]
    assert state()
    assert launcher._ended_with_next(tid)
    assert not state(updated_at=time.time())          # its last words
    assert not state(followup="")                     # nothing waits
    assert not state(status="en_cours")               # still at work
    assert not state(launch_engine="sonnet")          # its session is given at its end, and resumed


def test_short_pages_that_are_all_there_are_not_waited_for(attach, monkeypatch):
    """The probe gives them a long length: the rest of the reader needs no other rule (checked on real pages by the trial)."""
    monkeypatch.setattr(attach, "MIN_TEXT", 120)
    looks = []

    def state(session):
        looks.append(1)
        return ["text/html", "complete", 56, False, 1, attach.WHOLE, 200, "clipfeed.test"]
    monkeypatch.setattr(attach, "page_state", state)
    assert attach.wait_for_text("s", 20)[5] == attach.WHOLE and len(looks) == 1


@pytest.mark.parametrize("status, after", [("login", "en_cours"), ("captcha", "en_cours"), ("a_valider", "a_valider"), ("en_cours", "en_cours")])
def test_a_task_that_waited_goes_on_once_a_page_answers(task, monkeypatch, status, after):
    con, tid = task
    con.execute("update tasks set status=? where id=?", (status, tid))
    con.commit()
    cli._went_on(con, tid)
    assert con.execute("select status from tasks where id=?", (tid,)).fetchone()[0] == after


def test_a_task_knows_the_repeat_planned_from_the_same_request(task):
    from browsie import orchestrator
    con, tid = task
    sid = service.add_schedule(con, "work", "get my invoice", "0 9 5 * *", None, "", [], False, False, "", "", "")
    orchestrator.tell_planned(con, [{"kind": "task", "id": tid}, {"kind": "schedule", "id": sid}])
    last = con.execute("select message from events where task_id=? order by id desc limit 1", (tid,)).fetchone()[0]
    assert last == f"Already planned from the same request: on day 5 of every month at 09:00 (schedule #{sid})"
