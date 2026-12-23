"""Offline regression tests for ending a task with an automatic usage-limit relaunch."""
import time
from types import SimpleNamespace

import pytest

from browser_agents import cli, launcher, service


@pytest.fixture(autouse=True)
def no_reconciler(monkeypatch):
    monkeypatch.setattr(cli.reconciler, "reconcile_once", lambda: None)


@pytest.fixture
def profile(tmpdb):
    tmpdb.execute("insert into identities (name,cdp_port,novnc_port,created_at) values ('p',9301,6301,?)",
                  (time.time(),))
    tmpdb.commit()


def _running_task(con, goal="g"):
    tid = service.add_task(con, "p", goal, quiet=True)
    con.execute("update tasks set status='en_cours', launch='en_cours', launch_engine='sonnet' where id=?", (tid,))
    con.commit()
    launcher._wait_for_limit(con, tid, {"reprise": time.time() + 3600})
    con.commit()
    return tid


def _end(con, tid):
    cli.set_status(con, tid, "termine")
    return con.execute("select status, launch, followup from tasks where id=?", (tid,)).fetchone()


def test_ending_drops_the_automatic_limit_relaunch(profile, tmpdb):
    tid = _running_task(tmpdb)
    row = _end(tmpdb, tid)
    assert row["status"] == "termine"
    assert row["launch"] == ""
    assert row["followup"] == ""


def test_final_click_is_accepted_after_the_automatic_relaunch_is_ended(profile, tmpdb, monkeypatch):
    ended = _running_task(tmpdb, "finished")
    _end(tmpdb, ended)
    other = service.add_task(tmpdb, "p", "another task", quiet=True)
    monkeypatch.delenv("BROWSER_AGENTS_LAUNCHED", raising=False)
    monkeypatch.delenv("BROWSER_AGENTS_AGENT", raising=False)

    def past_the_guard(con, tid):
        raise SystemExit("past the guard")

    monkeypatch.setattr(cli, "_kept_page", past_the_guard)
    with pytest.raises(SystemExit, match="past the guard"):
        cli.cmd_click(SimpleNamespace(id=other, label="Save", near=None, option=False, final="save it", css=False))


def test_a_user_followup_survives_ending_and_reopens_the_task(profile, tmpdb, monkeypatch):
    tid = _running_task(tmpdb)
    service.request_followup(tmpdb, tid, "Change the title")
    row = _end(tmpdb, tid)
    assert row["status"] == "termine"
    assert row["launch"] == "demandee"
    assert row["followup"] == "Change the title"

    tmpdb.execute("update tasks set launch_at=? where id=?", (time.time() - 1, tid))
    tmpdb.commit()
    started = []
    monkeypatch.setattr(launcher, "_start", started.append)
    launcher._children.clear()
    assert launcher.tick(tmpdb) == [tid]
    assert started == [tid]
