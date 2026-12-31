"""One pair of hands on a page (#29), and a run that sees its own task only (#30)."""
import os
import sys
import time

import pytest

from browsie import cli, hands, orphans, remote, service


@pytest.fixture
def task(tmpdb, tmp_path, monkeypatch):
    monkeypatch.setattr(hands, "DATA", tmp_path)
    monkeypatch.setattr(orphans, "viewer_ports", lambda: set())
    monkeypatch.setattr(remote, "HOLDERS", {})
    service._insert(tmpdb, "work")
    tid = service.add_task(tmpdb, "work", "post on clipfeed.test", [])
    tmpdb.execute("update tasks set status='login' where id=?", (tid,))
    tmpdb.commit()
    return tmpdb, tid


def row(con, tid):
    return con.execute("select * from tasks where id=?", (tid,)).fetchone()


def test_the_open_take_over_page_holds_the_page_until_it_closes(task):
    con, tid = task
    assert not hands.held(row(con, tid))
    assert remote.hold(tid, "phone")
    assert hands.held(row(con, tid))
    assert not remote.hold(tid, "laptop") and not remote.leave(tid, "laptop")
    assert hands.held(row(con, tid))   # another device leaving changes nothing
    assert remote.leave(tid, "phone")
    assert not hands.held(row(con, tid))


def test_a_page_closed_without_a_word_is_given_back_after_a_moment(task, tmp_path):
    con, tid = task
    hands.mark(tid)
    old = time.time() - hands.HELD_S - 1
    os.utime(tmp_path / "hands" / str(tid), (old, old))
    assert not hands.held(row(con, tid))


def test_the_full_browser_counts_only_while_the_task_waits(task, monkeypatch):
    con, tid = task
    monkeypatch.setattr(orphans, "viewer_ports", lambda: {8123})
    assert hands.held(row(con, tid), 8123) and not hands.held(row(con, tid), 8200)
    con.execute("update tasks set status='en_cours' where id=?", (tid,))
    assert not hands.held(row(con, tid), 8123)   # watching a task at work stops nothing


def test_the_run_keeps_off_a_page_in_hand_and_a_terminal_does_not(task, monkeypatch):
    con, tid = task
    ident = con.execute("select * from identities where name='work'").fetchone()
    hands.mark(tid)
    cli.keep_off(row(con, tid), ident)
    monkeypatch.setenv("BROWSIE_AGENT", "1")
    with pytest.raises(SystemExit, match="the user has this page open"):
        cli.keep_off(row(con, tid), ident)
    hands.clear(tid)
    cli.keep_off(row(con, tid), ident)


@pytest.mark.parametrize("words", [["task", "show", "{n}"], ["read", "{n}", "https://a.test/"], ["type", "{n}", "x"], ["task", "log", "{n}", "x"]])
def test_a_run_sees_its_own_task_only(task, monkeypatch, capsys, words):
    con, tid = task
    other = service.add_task(con, "work", "log in, my password is demo1234", [])
    monkeypatch.setenv("BROWSIE_AGENT", "1")
    monkeypatch.setenv("BROWSIE_LAUNCHED", str(tid))
    monkeypatch.setattr(sys, "argv", ["admin", *(w.format(n=other) for w in words)])
    with pytest.raises(SystemExit, match=f"works on task {tid}"):
        cli.main()
    monkeypatch.setattr(sys, "argv", ["admin", "task", "list"])
    cli.main()
    out = capsys.readouterr().out
    assert f"#{tid} " in out and "demo1234" not in out
