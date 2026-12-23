"""#139: an `en_cours` task whose browser copy has stopped or is gone ends in `echec` with the reason, at the next
pass of the daemon (#946, #1053: the container exited; #896: no container at all)."""
import time

import pytest

from browser_agents import cli, orphans, service

HOUR = 3600


@pytest.fixture(autouse=True)
def quiet_host(monkeypatch, tmp_path):
    monkeypatch.setattr(cli.reconciler, "reconcile_once", lambda: None)
    monkeypatch.setattr(orphans, "DATA", tmp_path / "data")


@pytest.fixture
def phone(monkeypatch):
    sent = []
    monkeypatch.setattr(cli, "notify", lambda title, message, url="", *a, **k: sent.append(title))
    return sent


@pytest.fixture
def profile(tmpdb, tmp_path, monkeypatch):
    monkeypatch.setattr(service, "PROFILES_DIR", tmp_path / "profiles")
    monkeypatch.setattr(service, "_slot_free", lambda port: True)
    service._insert(tmpdb, "pro")
    tmpdb.commit()
    (tmp_path / "profiles" / "pro" / "Default").mkdir(parents=True)


def task_with_copy(con, status="en_cours", age=0.0):
    """A task on its own copy of the profile, last active `age` seconds ago."""
    tid = service.add_task(con, "pro", "lire", ["example.com"])
    service.ensure_worker(con, con.execute("select * from tasks where id=?", (tid,)).fetchone())
    con.execute("update tasks set status=?, updated_at=? where id=?", (status, time.time() - age, tid))
    con.commit()
    return tid


def test_a_task_whose_copy_stopped_ends_in_echec(tmpdb, profile, phone):
    """#946, #1053: the copy exited, the task stayed `en_cours` for ever."""
    now = time.time()
    tid = task_with_copy(tmpdb, age=2 * HOUR)
    done = orphans.reap(tmpdb, now=now, boot=now - 10 * HOUR, held=set(), states={"pro-t%d" % tid: "stopped"})
    assert done["gone"] == [tid]
    t = tmpdb.execute("select status, detail from tasks where id=?", (tid,)).fetchone()
    assert t["status"] == "echec" and "stopped or gone" in t["detail"] and f"admin task set {tid} en_cours" in t["detail"]
    assert phone == [f"Task #{tid} (pro): failed"]   # the usual echec message, once


def test_a_task_whose_container_is_absent_ends_in_echec(tmpdb, profile, phone):
    """#896: no container at all."""
    now = time.time()
    tid = task_with_copy(tmpdb, age=2 * HOUR)
    done = orphans.reap(tmpdb, now=now, boot=now - 10 * HOUR, held=set(), states={})
    assert done["gone"] == [tid]
    assert tmpdb.execute("select status from tasks where id=?", (tid,)).fetchone()[0] == "echec"


def test_a_task_whose_copy_row_is_gone_ends_too(tmpdb, profile, phone):
    now = time.time()
    tid = task_with_copy(tmpdb, age=2 * HOUR)
    tmpdb.execute("delete from identities where name=?", (f"pro-t{tid}",))
    tmpdb.commit()
    done = orphans.reap(tmpdb, now=now, boot=now - 10 * HOUR, held=set(), states={})
    assert done["gone"] == [tid]


def test_a_copy_running_keeps_its_task(tmpdb, profile, phone):
    now = time.time()
    tid = task_with_copy(tmpdb, age=2 * HOUR)
    done = orphans.reap(tmpdb, now=now, boot=now - 10 * HOUR, held=set(), states={"pro-t%d" % tid: "running"})
    assert not any(done.values())
    assert tmpdb.execute("select status from tasks where id=?", (tid,)).fetchone()[0] == "en_cours"


def test_a_copy_the_reaper_stopped_is_left_to_its_next_command(tmpdb, profile, phone):
    """IDLE_STOP stopped the copy on purpose: the task stays, its next command starts the copy again."""
    now = time.time()
    tid = task_with_copy(tmpdb, age=2 * HOUR)
    tmpdb.execute("update identities set desired='stopped' where name=?", (f"pro-t{tid}",))
    tmpdb.commit()
    done = orphans.reap(tmpdb, now=now, boot=now - 10 * HOUR, held=set(), states={"pro-t%d" % tid: "stopped"})
    assert not any(done.values())
    assert tmpdb.execute("select status from tasks where id=?", (tid,)).fetchone()[0] == "en_cours"


def test_without_states_nothing_changes(tmpdb, profile, phone):
    """A caller with no container states (a test, the engine down) leaves the check alone."""
    now = time.time()
    tid = task_with_copy(tmpdb, age=2 * HOUR)
    done = orphans.reap(tmpdb, now=now, boot=now - 10 * HOUR, held=set())
    assert not any(done.values())
    assert tmpdb.execute("select status from tasks where id=?", (tid,)).fetchone()[0] == "en_cours"