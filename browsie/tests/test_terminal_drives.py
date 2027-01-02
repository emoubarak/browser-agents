"""A task driven by hand from a terminal (`admin read --keep`, `admin click`), with no run of its own (#49): « Done »,
« Skip » or a reply give the page back and start no AI, which would take the page the terminal is about to read. The same once the
terminal took over from a run that had ended."""
import json
from types import SimpleNamespace

import pytest

from browsie import cli, db, human, service


def _task(con, status="2fa", steps=("read",), **cols):
    service.ensure_default(con)
    tid = service.add_task(con, "browsie", "read the recovery codes", quiet=True)
    for kind in steps:
        db.add_event(con, tid, kind, json.dumps({"pages": [{"url": "https://example.com/codes"}]}))
    cols = {"status": status, "detail": "2FA code needed on https://example.com/codes", **cols}
    con.execute(f"update tasks set {', '.join(f'{k}=?' for k in cols)} where id=?", (*cols.values(), tid))
    con.commit()
    return tid


def _row(con, tid):
    return con.execute("select * from tasks where id=?", (tid,)).fetchone()


def _events(con, tid, kind):
    return [r[0] for r in con.execute("select message from events where task_id=? and kind=? order by id", (tid, kind))]


def _no_run(con, tid):
    t = _row(con, tid)
    assert (t["status"], t["launch"], t["launch_engine"], t["followup"]) == ("en_cours", "", "", "")
    assert not _events(con, tid, "launch")
    assert any(m.startswith("No AI started") for m in _events(con, tid, "note"))


@pytest.mark.parametrize("step", ["read", "jev"])
@pytest.mark.parametrize("act", [human.step_done, human.ignore])
def test_done_and_skip_start_no_ai(tmpdb, step, act):
    tid = _task(tmpdb, steps=(step,))
    said = act(tmpdb, tid, "the take-over page")
    assert "No AI was started" in said
    _no_run(tmpdb, tid)


def test_skipping_the_final_click_starts_no_ai(tmpdb):
    tid = _task(tmpdb, "a_valider", final_click="Publish")
    assert "No AI was started" in human.ignore(tmpdb, tid, "the back-office")
    _no_run(tmpdb, tid)


@pytest.mark.parametrize("cant", [False, True])
def test_a_reply_is_kept_whole_for_the_terminal(tmpdb, capsys, cant):
    tid = _task(tmpdb)
    words = "the code goes to my other phone. " * 10 + "Use the backup one."
    said = human.send_back(tmpdb, tid, words, "the back-office", cant=cant)
    assert said == "Kept for the terminal that drives this task: no AI was started."
    _no_run(tmpdb, tid)
    assert "handed back to the AI" not in _row(tmpdb, tid)["detail"]
    cli.cmd_task(SimpleNamespace(action="show", id=tid))
    assert "Use the backup one." in capsys.readouterr().out


def test_an_empty_reply_changes_nothing(tmpdb):
    tid = _task(tmpdb)
    with pytest.raises(service.Refused, match="empty"):
        human.send_back(tmpdb, tid, " ", "the back-office")
    assert _row(tmpdb, tid)["status"] == "2fa"


def test_the_screens_promise_no_ai(tmpdb):
    pytest.importorskip("fastapi")   # the back-office's own dependency: the root suite runs this file without it
    from browsie import app
    tid = _task(tmpdb)
    t, = app._enrich_tasks(tmpdb, [_row(tmpdb, tid)])
    assert t["terminal"] and "No AI is started" in t["human"]["confirm"]
    click = _task(tmpdb, "a_valider", final_click="Publish")
    t, = app._enrich_tasks(tmpdb, [_row(tmpdb, click)])
    assert "No AI is started" in t["human"]["skip_confirm"]


def test_run_with_still_starts_one(tmpdb):
    tid = _task(tmpdb)
    human.step_done(tmpdb, tid, "the back-office")
    tmpdb.execute("update tasks set updated_at=0 where id=?", (tid,))   # left alone: « Resume » is offered
    tmpdb.commit()
    service.request_launch(tmpdb, tid, "haiku")
    assert (_row(tmpdb, tid)["launch"], _row(tmpdb, tid)["launch_engine"]) == ("demandee", "haiku")


@pytest.mark.parametrize("launch", ["finie", "erreur"])
def test_a_terminal_that_took_over_from_an_ended_run_keeps_the_task(tmpdb, launch):
    tid = _task(tmpdb, steps=("read", "launch", "read"), launch_engine="haiku", launch=launch)
    assert "No AI was started" in human.step_done(tmpdb, tid, "the take-over page")
    t = _row(tmpdb, tid)
    assert (t["status"], t["launch"]) == ("en_cours", launch)


def test_the_list_asks_it_of_open_tasks_only(tmpdb, monkeypatch):
    """One more read of the journal per task: a long list of ended ones must not pay for it."""
    pytest.importorskip("fastapi")
    from browsie import app
    asked = []
    monkeypatch.setattr(human, "terminal_drives", lambda con, t: asked.append(t["id"]) or True)
    ended, waiting = _task(tmpdb, "termine"), _task(tmpdb)
    rows = app._enrich_tasks(tmpdb, [_row(tmpdb, ended), _row(tmpdb, waiting)])
    assert asked == [waiting] and [t["terminal"] for t in rows] == [False, True]


def test_the_take_over_page_offers_nothing_an_ai_would_do():
    """A draft lost with the browser: « Prepare it again » is for an AI, a terminal gets a note."""
    from browsie import remote
    lost = remote.page_html().split("function lostPage(j)")[1].split("function waiting(j)")[0]
    note, again = 'if (BACK && TERMINAL) act("Leave a note for the terminal"', 'else if (BACK) act("Prepare it again"'
    assert lost.index(note) < lost.index(again)


@pytest.mark.parametrize("steps, cols", [
    (("read", "launch"), {"launch_engine": "haiku", "launch": "finie"}),   # its own run read the pages, then ended
    (("read", "launch", "jev"), {"launch_engine": "haiku", "launch": "en_cours"}),   # its run is still at work
    ((), {}),                                                     # nothing was driven by hand: a login watch, say
])
def test_any_other_task_still_gets_its_ai_back(tmpdb, steps, cols):
    tid = _task(tmpdb, steps=steps, **cols)
    said = human.step_done(tmpdb, tid, "the back-office")
    if cols.get("launch") == "en_cours":
        assert "at the end of its turn" in said and _row(tmpdb, tid)["followup"]
    else:
        assert "resumes the task" in said and _row(tmpdb, tid)["launch"] == "demandee"
