"""#61: the sweep takes the folder of a task's copy that was interrupted before it got its row (`tasks.worker` null), and
nothing else without a row: a profile's logins stay for the user to decide (`admin doctor`)."""
import os
import time

import pytest

from browser_agents import db, launcher, reconciler, service

HOUR = 3600


class Driver:
    def __init__(self, containers=()):
        self.containers, self.removed = list(containers), []

    def states(self):
        return {n: "running" for n in self.containers}

    def terminals(self):
        return []

    def remove(self, name, purge):
        self.removed.append(name)


@pytest.fixture
def host(tmpdb, tmp_path, monkeypatch):
    """A sweep over a throw-away state DB and profiles folder: no container engine, no other sweep."""
    profiles = tmp_path / "profiles"
    for mod in (service, reconciler):
        monkeypatch.setattr(mod, "PROFILES_DIR", profiles)
    monkeypatch.setattr(service, "_slot_free", lambda port: True)
    monkeypatch.setattr(reconciler, "DATA", tmp_path / "data")
    monkeypatch.setattr(reconciler, "relay_dir", lambda name: tmp_path / "relay" / name)
    monkeypatch.setattr(reconciler, "prune_replaced", lambda: [])
    monkeypatch.setattr(reconciler, "sweep_tokens", lambda: [])
    monkeypatch.setattr(reconciler, "sweep_daemons", lambda: [])
    monkeypatch.setattr(launcher, "kill_opencode_orphans", lambda: [])
    driver = Driver()
    monkeypatch.setitem(reconciler.DRIVERS, "compose", driver)
    service._insert(tmpdb, "pro")
    tmpdb.commit()
    (profiles / "pro" / "Default").mkdir(parents=True)

    def task(status="termine", identity="pro"):
        tid = service.add_task(tmpdb, identity, "lire", ["example.com"], egress="home")
        tmpdb.execute("update tasks set status=? where id=?", (status, tid))
        tmpdb.commit()
        return tid

    def folder(name, age=2 * HOUR):
        """A copy that stopped half-way: a few files, untouched for `age` seconds."""
        d = profiles / name
        (d / "Default").mkdir(parents=True)
        (d / "Default" / "Cookies").write_text("à moitié copié")
        then = time.time() - age
        for p in (d / "Default" / "Cookies", d / "Default", d):
            os.utime(p, (then, then))
        return d

    return type("Host", (), {"task": staticmethod(task), "folder": staticmethod(folder), "driver": driver, "con": tmpdb,
                             "profiles": profiles})


def test_a_copy_interrupted_before_its_row_is_taken_once_its_task_is_over(host):
    tid = host.task("termine")
    assert host.con.execute("select worker from tasks where id=?", (tid,)).fetchone()[0] is None   # the #61 state
    d = host.folder(f"pro-t{tid}")
    out = reconciler.sweep_leaks()
    assert out["copies"] == [f"pro-t{tid}"] and not d.exists()
    assert (host.profiles / "pro").is_dir()   # the profile itself is never touched


def test_a_task_that_no_longer_exists_leaves_no_copy_behind_either(host):
    d = host.folder("pro-t987")
    assert reconciler.sweep_leaks()["copies"] == ["pro-t987"] and not d.exists()


@pytest.mark.parametrize("why, make", [
    ("a copy being written (nothing touched it for ten minutes only)",
     lambda h: h.folder(f"pro-t{h.task('termine')}", age=600)),
    ("its task still runs: ensure_worker rebuilds it (rmtree) on the next command",
     lambda h: h.folder(f"pro-t{h.task('en_cours')}")),
    ("its task waits for the user's final click", lambda h: h.folder(f"pro-t{h.task('a_valider')}")),
    ("a profile folder without a row, not a task copy: logins kept for the user",
     lambda h: h.folder("ephemere")),
    ("a task that is gone, from a profile that is gone too: not provably a copy of ours",
     lambda h: h.folder("ghost-t12")),
    ("a number that is another profile's task", lambda h: h.folder(f"calcpit-t{h.task('termine')}")),
    ("a folder that merely ends like a copy", lambda h: h.folder("pro-tx1")),
])
def test_everything_else_stays(host, why, make):
    d = make(host)
    out = reconciler.sweep_leaks()
    assert out["copies"] == [] and d.exists(), why


def test_a_copy_that_has_its_row_or_its_container_stays(host):
    row, box = host.task("termine"), host.task("termine")
    live = host.folder(f"pro-t{row}")
    service._insert(host.con, f"pro-t{row}", "tâche", "pro")
    host.con.commit()
    running = host.folder(f"pro-t{box}")
    host.driver.containers.append(f"pro-t{box}")
    out = reconciler.sweep_leaks()
    assert out["copies"] == [] and live.exists() and running.exists()


def test_a_finished_task_with_its_worker_noted_is_not_listed_twice(host):
    tid = host.task("termine")
    host.con.execute("update tasks set worker=? where id=?", (f"pro-t{tid}", tid))
    host.con.commit()
    host.folder(f"pro-t{tid}")
    out = reconciler.sweep_leaks()
    assert out["folders"] == [f"pro-t{tid}"] and out["copies"] == []
    assert not (host.profiles / f"pro-t{tid}").exists()
