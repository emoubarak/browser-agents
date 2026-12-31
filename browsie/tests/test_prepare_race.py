"""Two commands on a task that has no worker yet (#55): `admin read N a & admin read N b` made each of them copy the
profile into the same folder at once (FileExistsError for one, shutil.Error for the other, whose peer's rmtree had
removed files under its copy). One of them creates the copy, the other waits for it and finds it."""
import shutil
import threading
from pathlib import Path
import time

import pytest

from browsie import cli, db, service


@pytest.fixture
def host(tmpdb, tmp_path, monkeypatch):
    """A profile `pro` with a small folder, no browser: the reconciler 'starts' what is asked, the port answers."""
    monkeypatch.setattr(service, "PROFILES_DIR", tmp_path / "profiles")
    monkeypatch.setattr(service, "DATA", tmp_path / "data")
    monkeypatch.setattr(cli, "DATA", tmp_path / "data")
    monkeypatch.setattr(service, "_slot_free", lambda port: True)
    service._insert(tmpdb, "pro")
    tmpdb.commit()
    (tmp_path / "profiles" / "pro" / "Default").mkdir(parents=True)
    (tmp_path / "profiles" / "pro" / "Default" / "Cookies").write_text("cookies")

    def reconcile():
        con = db.connect()
        con.execute("update identities set observed='running' where desired='running'")
        con.commit()
        con.close()
    monkeypatch.setattr(cli.reconciler, "reconcile_once", reconcile)
    monkeypatch.setattr(service, "wait_ready", lambda port, timeout=90: True)
    monkeypatch.setattr("socket.create_connection", lambda *a, **k: type("S", (), {"close": lambda self: None})())
    monkeypatch.setattr(service, "sync_cookies_forward", lambda con, tid: None)
    monkeypatch.setattr(cli, "note_terminal_session", lambda con, tid: None)
    return tmp_path


def test_two_first_commands_on_a_new_task_make_one_copy(tmpdb, host, monkeypatch):
    tid = service.add_task(tmpdb, "pro", "lire", ["example.com"])
    copies = []
    real_copytree = shutil.copytree

    def slow_copytree(src, dst, *a, **k):   # a profile of a few hundred MB takes seconds: the window of the race
        if Path(dst).parent == host / "profiles":   # shutil calls itself for each sub-folder: only the copy as a whole counts
            copies.append(dst)
            time.sleep(0.5)
        return real_copytree(src, dst, *a, **k)
    monkeypatch.setattr(service.shutil, "copytree", slow_copytree)

    start = threading.Barrier(2)
    outcomes, locks = [], []

    def command():
        con = db.connect()
        try:
            start.wait()
            t, ident, lock = cli._prepare(con, tid, ["https://example.com/"])
            locks.append(lock)   # a read holds the worker's lock until it ends
            outcomes.append(("ok", ident["name"]))
        except SystemExit as exc:   # the one-driver-per-worker rule, said in words
            outcomes.append(("exit", str(exc)))
        except BaseException as exc:   # a traceback: what the ticket is about
            outcomes.append(("crash", f"{type(exc).__name__}: {exc}"))
        finally:
            con.close()

    threads = [threading.Thread(target=command) for _ in range(2)]
    for th in threads:
        th.start()
    for th in threads:
        th.join(30)
    for lock in locks:
        lock.close()

    assert not [o for o in outcomes if o[0] == "crash"], outcomes
    assert len(outcomes) == 2 and any(o[0] == "ok" for o in outcomes), outcomes
    assert all(o[0] == "ok" or "already driven" in o[1] for o in outcomes), outcomes   # the loser is refused in words
    assert len(copies) == 1                                                             # one copy of the profile, not two
    rows = tmpdb.execute("select name from identities where parent='pro'").fetchall()
    assert [r["name"] for r in rows] == [f"pro-t{tid}"]
    assert (host / "profiles" / f"pro-t{tid}" / "Default" / "Cookies").read_text() == "cookies"   # whole, not half
    assert tmpdb.execute("select worker from tasks where id=?", (tid,)).fetchone()[0] == f"pro-t{tid}"
    # the way out is decided and written once, not once per command
    notes = tmpdb.execute("select message from events where task_id=? and message like 'Internet exit%'", (tid,)).fetchall()
    assert len(notes) == 1, [n[0] for n in notes]


def test_the_creation_lock_is_not_the_workers_lock(tmpdb, host):
    """`<worker>.lock` is what says « already driven » (and what the reaper reads): a command still creating the copy
    must not make the worker look driven, and a second one waits instead of being refused."""
    import fcntl
    tid = service.add_task(tmpdb, "pro", "lire", ["example.com"])
    locks = host / "data" / "locks"
    with service.preparing(tid):
        assert (locks / f"task-{tid}.lock").exists() and not (locks / f"pro-t{tid}.lock").exists()
        with pytest.raises(service.Refused, match="still being prepared"):
            with service.preparing(tid, timeout=0.3):
                pass
        with open(locks / f"pro-t{tid}.lock", "w") as worker_lock:
            fcntl.flock(worker_lock, fcntl.LOCK_EX | fcntl.LOCK_NB)   # free: nothing drives it
    with service.preparing(tid, timeout=0.3):   # free again once the first one leaves
        pass
