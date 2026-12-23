"""Nothing stays on that should not (#23, #29): the copies of tasks nobody drives any more (orphans.py), a failed
task that never gets a new copy, the opencode catalog read once per TTL, opencode's servers killed with their call."""
import os
import subprocess
import sys
import time

import pytest

from browser_agents import cli, db, launcher, orphans, reconciler, service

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


def task_with_copy(con, status="en_cours", age=0.0, **cols):
    """A task on its own copy of the profile, last active `age` seconds ago."""
    tid = service.add_task(con, "pro", "lire", ["example.com"])
    service.ensure_worker(con, con.execute("select * from tasks where id=?", (tid,)).fetchone())
    con.execute("update tasks set status=?, updated_at=? where id=?", (status, time.time() - age, tid))
    for k, v in cols.items():
        con.execute(f"update tasks set {k}=? where id=?", (v, tid))
    con.commit()
    return tid


def row(con, tid):
    return con.execute("select t.*, i.desired from tasks t left join identities i on i.name = t.worker "
                       "where t.id=?", (tid,)).fetchone()


# ---- a failed task never starts a new copy ---------------------------------------------------------------------------

def test_a_command_on_a_failed_task_never_starts_a_copy(tmpdb, profile):
    """t386 and t436 (2026-11-16): set to `echec`, then a command started a fresh copy that nothing ever released."""
    tid = task_with_copy(tmpdb, status="echec")
    tmpdb.execute("update identities set desired='deleted' where parent is not null")   # released at its end
    tmpdb.execute("update tasks set worker=NULL where id=?", (tid,))
    tmpdb.commit()
    with pytest.raises(SystemExit, match=rf"task {tid} is echec: .*admin task set {tid} en_cours"):
        cli._prepare(tmpdb, tid)
    assert tmpdb.execute("select count(*) from identities where name=?", (f"pro-t{tid}",)).fetchone()[0] == 1   # no new one
    for status in ("termine", "annulee"):
        tmpdb.execute("update tasks set status=? where id=?", (status, tid))
        with pytest.raises(SystemExit, match="create a new task instead"):
            cli._prepare(tmpdb, tid)


# ---- the reaper ------------------------------------------------------------------------------------------------------

def test_a_task_driven_before_a_crash_ends_in_echec_and_its_copy_goes(tmpdb, profile, phone):
    """t290, t292 (my-project, 2026-11-01), t298, t299 (2026-11-09), t418 (2026-11-16): the PC crashed under them, they
    stayed `en_cours` and their copies started again at every boot."""
    now = time.time()
    tid = task_with_copy(tmpdb, age=10 * HOUR)
    done = orphans.reap(tmpdb, now=now, boot=now - 2 * HOUR, held=set())
    assert done["abandoned"] == [tid]
    t = row(tmpdb, tid)
    assert t["status"] == "echec" and "the machine restarted" in t["detail"] and t["desired"] == "deleted"
    assert phone == [f"Task #{tid} (pro): failed"]   # the usual echec message, once


def test_a_task_from_before_the_boot_waits_for_a_resumed_session(tmpdb, profile, phone):
    """BOOT_GRACE: a terminal session resumed after the boot may still go on with it."""
    now = time.time()
    tid = task_with_copy(tmpdb, age=HOUR)
    assert not orphans.reap(tmpdb, now=now, boot=now - 10 * 60, held=set())["abandoned"]
    assert row(tmpdb, tid)["status"] == "en_cours"


def test_a_driven_task_or_a_launched_run_is_never_touched(tmpdb, profile, tmp_path, phone):
    now = time.time()
    driven = task_with_copy(tmpdb, age=10 * HOUR)
    launched = task_with_copy(tmpdb, age=10 * HOUR, launch="en_cours")
    lock = tmp_path / "data" / "locks" / f"pro-t{driven}.lock"
    lock.parent.mkdir(parents=True)
    lock.touch()
    done = orphans.reap(tmpdb, now=now, boot=now - 2 * HOUR, held={lock.stat().st_ino})
    assert not any(done.values())
    assert row(tmpdb, driven)["status"] == row(tmpdb, launched)["status"] == "en_cours" and not phone


def test_a_real_flock_is_seen_without_taking_it(tmpdb, profile, tmp_path):
    import fcntl
    lock = tmp_path / "data" / "locks" / "pro-t1.lock"
    lock.parent.mkdir(parents=True)
    with open(lock, "w") as f:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        assert orphans.driven("pro-t1", orphans.locked_inodes())
    assert not orphans.driven("pro-t1", orphans.locked_inodes())


def test_an_idle_copy_is_stopped_and_the_next_command_starts_it_again(tmpdb, profile, phone):
    now = time.time()
    tid = task_with_copy(tmpdb, age=orphans.IDLE_STOP + 60)
    done = orphans.reap(tmpdb, now=now, boot=now - 3 * orphans.IDLE_STOP, held=set())
    assert done["stopped"] == [tid] and row(tmpdb, tid)["desired"] == "stopped" and row(tmpdb, tid)["status"] == "en_cours"
    assert phone == [f"Task #{tid} (pro): copy stopped"]
    assert not orphans.reap(tmpdb, now=now + 60, boot=now - 3 * orphans.IDLE_STOP, held=set())["stopped"]   # once
    ident = service.ensure_worker(tmpdb, cli.get_task(tmpdb, tid))
    assert ident["desired"] == "running" and ident["name"] == f"pro-t{tid}"   # the same copy, logins kept


def test_the_alert_is_in_english_and_links_to_the_english_address(tmpdb, profile, monkeypatch):
    sent = []
    monkeypatch.setattr(cli, "notify", lambda title, message, url="", *a, **k: sent.append((message, url)))
    now = time.time()
    tid = task_with_copy(tmpdb, status="a_valider", age=orphans.HUMAN_ALERT + 60)
    orphans.reap(tmpdb, now=now, boot=now - 2 * HOUR, held=set())
    message, url = sent[0]
    assert "status: to review" in message and "cancel it" in message and url.endswith(f"/#tasks/{tid}")
    assert orphans._ago(5 * HOUR) == "5 h" and orphans._ago(72 * HOUR) == "3 d"


def test_a_task_waiting_for_a_human_is_told_once_and_left_as_it_is(tmpdb, profile, phone):
    """t269 (my-project): `login` for 27 days without a word. One alert; the task and its copy are left alone."""
    now = time.time()
    tid = task_with_copy(tmpdb, status="login", age=orphans.HUMAN_ALERT + 60)
    before = dict(row(tmpdb, tid))
    for _ in range(2):
        orphans.reap(tmpdb, now=now, boot=now - 2 * HOUR, held=set())
    assert phone == [f"Task #{tid} (pro): waiting for 24 h"]
    assert dict(row(tmpdb, tid)) == before   # not even an event: its date stays the date of the human step


def test_a_running_task_nobody_drives_ends_after_a_day(tmpdb, profile, phone):
    """#100: #491, #494, #613 and #839 stayed `en_cours` for 3 to 4 days after their copies were stopped: nothing went on."""
    now = time.time()
    boot = now - 10 * 24 * HOUR
    tid = task_with_copy(tmpdb, age=orphans.IDLE_STOP + 60)
    assert orphans.reap(tmpdb, now=now, boot=boot, held=set())["stopped"] == [tid]   # the copy first, at 6 h (and that note is activity)
    assert row(tmpdb, tid)["status"] == "en_cours" and row(tmpdb, tid)["desired"] == "stopped"
    soon = orphans.reap(tmpdb, now=now + orphans.STALE_END - 60, boot=boot, held=set())
    assert not soon["stale"] and row(tmpdb, tid)["status"] == "en_cours"   # not a minute before the day is over
    done = orphans.reap(tmpdb, now=now + orphans.STALE_END + 60, boot=boot, held=set())
    assert done["stale"] == [tid]
    t = row(tmpdb, tid)
    assert t["status"] == "echec" and t["desired"] == "deleted"
    assert "Abandoned: no activity for 24 h" in t["detail"] and f"admin task set {tid} en_cours" in t["detail"] and "reopen" in t["detail"]
    assert phone == [f"Task #{tid} (pro): copy stopped", f"Task #{tid} (pro): failed"]   # the two alerts of its life, once each
    assert not any(orphans.reap(tmpdb, now=now + 2 * orphans.STALE_END, boot=boot, held=set()).values())   # nothing left to do


def test_the_day_is_for_a_task_nobody_drives_only(tmpdb, profile, tmp_path, phone):
    now = time.time()
    boot = now - 30 * 24 * HOUR
    driven = task_with_copy(tmpdb, age=3 * 24 * HOUR)
    launched = task_with_copy(tmpdb, age=3 * 24 * HOUR, launch="demandee")
    waiting = task_with_copy(tmpdb, status="login", age=3 * 24 * HOUR)
    check = task_with_copy(tmpdb, status="a_verifier", age=3 * 24 * HOUR)
    lock = tmp_path / "data" / "locks" / f"pro-t{driven}.lock"
    lock.parent.mkdir(parents=True)
    lock.touch()
    done = orphans.reap(tmpdb, now=now, boot=boot, held={lock.stat().st_ino})
    assert not done["stale"]
    assert [row(tmpdb, i)["status"] for i in (driven, launched, waiting, check)] == ["en_cours", "en_cours", "login", "a_verifier"]


def test_a_login_done_by_hand_in_a_stopped_copy_is_never_thrown_away(tmpdb, profile, phone):
    """Review 22/11: ending such a task released the copy without copying its cookies back (a stopped copy cannot), the login
    the human did was lost. Told once, left as it is."""
    now = time.time()
    boot = now - 10 * 24 * HOUR
    tid = task_with_copy(tmpdb, age=orphans.STALE_END + 60)
    for status in ("login", "en_cours"):   # a hand-off the human did: the task went on after it
        db.add_event(tmpdb, tid, "status", f"{status} https://example.com/")
    tmpdb.execute("update identities set desired='stopped' where name=?", (f"pro-t{tid}",))
    tmpdb.execute("update tasks set updated_at=? where id=?", (now - orphans.STALE_END - 60, tid))
    tmpdb.commit()
    for _ in range(2):
        done = orphans.reap(tmpdb, now=now, boot=boot, held=set())
    assert done["alerted"] == [] and row(tmpdb, tid)["status"] == "en_cours" and row(tmpdb, tid)["desired"] == "stopped"
    assert phone == [f"Task #{tid} (pro): no pilot for 24 h"]   # once


def test_a_shared_task_driven_by_a_command_is_never_ended(tmpdb, profile, tmp_path, phone):
    """Review 22/11: a --shared task has no copy (worker is NULL) and its command locks the profile's name."""
    now = time.time()
    tid = service.add_task(tmpdb, "pro", "dans le navigateur du profil", ["example.com"], shared=True)
    tmpdb.execute("update tasks set status='en_cours', updated_at=? where id=?", (now - 2 * orphans.STALE_END, tid))
    tmpdb.commit()
    lock = tmp_path / "data" / "locks" / "pro.lock"
    lock.parent.mkdir(parents=True)
    lock.touch()
    assert not orphans.reap(tmpdb, now=now, boot=now - 30 * 24 * HOUR, held={lock.stat().st_ino})["stale"]
    assert row(tmpdb, tid)["status"] == "en_cours"


def test_a_shared_task_without_a_copy_ends_too(tmpdb, profile, phone):
    now = time.time()
    tid = service.add_task(tmpdb, "pro", "dans le navigateur du profil", ["example.com"], shared=True)
    tmpdb.execute("update tasks set status='en_cours', updated_at=? where id=?", (now - 2 * orphans.STALE_END, tid))
    tmpdb.commit()
    assert orphans.reap(tmpdb, now=now, boot=now - 30 * 24 * HOUR, held=set())["stale"] == [tid]
    assert row(tmpdb, tid)["status"] == "echec"


def test_a_test_nobody_started_expires_and_another_is_told_once(tmpdb, profile, phone):
    """#100: #156 (a test planned on 12 October) waited 977 h as `en_attente`."""
    now = time.time()
    boot = now - 60 * 24 * HOUR
    old = now - orphans.WAIT_EXPIRE - 60
    quiet = service.add_task(tmpdb, "pro", "TEST planification, ne rien faire", quiet=True)
    wanted = service.add_task(tmpdb, "pro", "à lancer un jour")
    young = service.add_task(tmpdb, "pro", "récente", quiet=True)
    for tid, ts in ((quiet, old), (wanted, old), (young, now - orphans.WAIT_EXPIRE + 3600)):
        tmpdb.execute("update tasks set updated_at=? where id=?", (ts, tid))
    tmpdb.commit()
    for _ in range(2):
        done = orphans.reap(tmpdb, now=now, boot=boot, held=set())
    assert row(tmpdb, quiet)["status"] == "annulee" and "Expired: still waiting after 7 d" in row(tmpdb, quiet)["detail"]
    assert row(tmpdb, wanted)["status"] == "en_attente" and row(tmpdb, young)["status"] == "en_attente"
    assert phone == [f"Task #{wanted} (pro): waiting for 7 d, never started"]   # the quiet one is never told, the other once


def test_the_copy_of_an_ended_task_is_released(tmpdb, profile, phone):
    now = time.time()
    tid = task_with_copy(tmpdb, status="echec", age=orphans.RELEASE_DELAY + 60)
    assert orphans.reap(tmpdb, now=now, boot=now - HOUR, held=set())["released"] == [tid]
    assert row(tmpdb, tid)["desired"] == "deleted" and not phone


def test_a_task_that_just_ended_keeps_its_copy_a_few_minutes(tmpdb, profile, phone):
    """Relecture 17/11: set_status records the end first, then tells the phone and copies the logins back into the
    profile before it releases the copy itself; the reaper must not take the copy in between."""
    now = time.time()
    tid = task_with_copy(tmpdb, status="termine", age=30)
    assert orphans.reap(tmpdb, now=now, boot=now - HOUR, held=set())["released"] == []
    assert row(tmpdb, tid)["desired"] == "running"


def test_a_task_from_before_the_boot_is_left_alone_during_the_grace(tmpdb, profile, phone):
    """Relecture 17/11: stopping its copy during the grace wrote a note (updated_at = now) and the task, now
    « active after the boot », was never called abandoned: en_cours for ever."""
    now = time.time()
    tid = task_with_copy(tmpdb, age=10 * HOUR)
    done = orphans.reap(tmpdb, now=now, boot=now - 10 * 60, held=set())
    assert not any(done.values()) and row(tmpdb, tid)["desired"] == "running" and not phone
    later = orphans.reap(tmpdb, now=now + orphans.BOOT_GRACE, boot=now - 10 * 60, held=set())
    assert later["abandoned"] == [tid]   # once the grace is over, it ends in echec as it should


def test_a_task_from_before_the_boot_needs_hours_idle_to_be_abandoned(tmpdb, profile, phone):
    """Relecture 17/11: a session resumed from the laptop may come back more than 30 min after the boot."""
    now = time.time()
    tid = task_with_copy(tmpdb, age=3 * HOUR)
    done = orphans.reap(tmpdb, now=now, boot=now - 2 * HOUR, held=set())
    assert not any(done.values()) and row(tmpdb, tid)["status"] == "en_cours"


def test_a_copy_started_again_is_not_stopped_while_it_comes_up(tmpdb, profile, phone):
    """Relecture 17/11: the command that starts a stopped copy waits up to 90 s for it; the reaper saw a copy asked
    for, idle for hours, and stopped it again."""
    now = time.time()
    tid = task_with_copy(tmpdb, age=orphans.IDLE_STOP + 60)
    assert orphans.reap(tmpdb, now=now, boot=now - 3 * orphans.IDLE_STOP, held=set())["stopped"] == [tid]
    service.ensure_worker(tmpdb, cli.get_task(tmpdb, tid))   # a command on the task: the copy is asked again
    assert not orphans.reap(tmpdb, now=time.time(), boot=now - 3 * orphans.IDLE_STOP, held=set())["stopped"]
    assert row(tmpdb, tid)["desired"] == "running"


def test_one_bad_task_does_not_stop_the_pass(tmpdb, profile, phone, monkeypatch):
    now = time.time()
    bad = task_with_copy(tmpdb, status="login", age=orphans.HUMAN_ALERT + 60)
    good = task_with_copy(tmpdb, status="captcha", age=orphans.HUMAN_ALERT + 60)
    real = orphans._alert

    def alert(t, *a):
        if t["id"] == bad:
            raise RuntimeError("boom")
        return real(t, *a)
    monkeypatch.setattr(orphans, "_alert", alert)
    done = orphans.reap(tmpdb, now=now, boot=now - 2 * HOUR, held=set())
    assert done["alerted"] == [good] and phone == [f"Task #{good} (pro): waiting for 24 h"]


def test_a_quiet_task_never_notifies(tmpdb, profile, phone):
    now = time.time()
    task_with_copy(tmpdb, age=10 * HOUR, quiet=1)
    task_with_copy(tmpdb, status="captcha", age=orphans.HUMAN_ALERT + 60, quiet=1)
    orphans.reap(tmpdb, now=now, boot=now - 2 * HOUR, held=set())
    assert not phone


def test_boot_time_is_this_boot():
    assert time.time() - 10 * 365 * 86400 < orphans.boot_time() <= time.time()


# ---- the opencode catalog --------------------------------------------------------------------------------------------

def test_an_unchanged_catalog_is_read_once_per_ttl(tmpdb, monkeypatch):
    """#23: `updated` was only written on a change, so an unchanged catalog was read again on every pass."""
    calls = []
    def fetch(refresh=False):
        calls.append(1)
        return {"opencode/a": {"label": "a"}}
    monkeypatch.setattr(launcher, "opencode_models", fetch)
    monkeypatch.setattr(launcher, "openrouter_models", lambda refresh=False: {"x/y": {"label": "y"}})
    db.set_meta(tmpdb, "opencode_models", {"opencode/a": {"label": "a"}})
    tmpdb.execute("update meta set updated=? where key='opencode_models'", (time.time() - launcher.OPENCODE_TTL - 1,))
    tmpdb.commit()
    for _ in range(5):
        reconciler.publish_harness_catalogs(tmpdb)
    assert len(calls) == 1
    assert time.time() - db.get_meta(tmpdb)["opencode_models"]["updated"] < 60


def test_a_failed_read_keeps_the_last_catalog_and_waits_its_ttl(tmpdb, monkeypatch):
    def boom(refresh=False):
        raise RuntimeError("down")
    monkeypatch.setattr(launcher, "opencode_models", boom)
    monkeypatch.setattr(launcher, "openrouter_models", lambda refresh=False: {})
    db.set_meta(tmpdb, "opencode_models", {"opencode/a": {"label": "a"}})
    tmpdb.execute("update meta set updated=0")
    tmpdb.commit()
    reconciler.publish_harness_catalogs(tmpdb)
    meta = db.get_meta(tmpdb)
    assert meta["opencode_models"]["value"] == {"opencode/a": {"label": "a"}}
    assert time.time() - meta["opencode_models"]["updated"] < 60


def fake_opencode(tmp_path, body: str) -> str:
    path = tmp_path / "bin" / "opencode"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("#!/bin/sh\n" + body)
    path.chmod(0o755)
    return str(path)


def alive(pid: int) -> bool:
    try:
        with open(f"/proc/{pid}/stat") as f:
            return f.read().split(") ")[1][0] != "Z"
    except OSError:
        return False


def test_the_server_opencode_models_leaves_behind_is_killed_at_once(tmp_path, monkeypatch):
    """`opencode models --standalone` starts `opencode serve --stdio`, which outlived it under the daemon (#23). Here a
    helper that keeps the output open: the listing comes back at once, and the helper dies with the call."""
    pidfile = tmp_path / "helper.pid"
    binary = fake_opencode(tmp_path, f"sleep 300 &\necho $! > {pidfile}\necho opencode/gpt-6-luna\n")
    monkeypatch.setattr(launcher, "opencode_bin", lambda: binary)
    monkeypatch.setattr(launcher, "DATA", tmp_path)
    launcher._catalog_cache.clear()
    t0 = time.monotonic()
    assert launcher.opencode_models(refresh=True) == {"opencode/gpt-6-luna": {"label": "gpt-6-luna"}}
    assert time.monotonic() - t0 < 5
    helper = int(pidfile.read_text())
    deadline = time.monotonic() + 3
    while alive(helper) and time.monotonic() < deadline:
        time.sleep(0.05)
    assert not alive(helper)


def test_a_listing_that_hangs_is_killed_whole_and_the_catalog_kept(tmp_path, monkeypatch):
    pidfile = tmp_path / "helper.pid"
    binary = fake_opencode(tmp_path, f"sleep 300 &\necho $! > {pidfile}\nsleep 30\n")
    monkeypatch.setattr(launcher, "opencode_bin", lambda: binary)
    monkeypatch.setattr(launcher, "DATA", tmp_path)
    monkeypatch.setattr(launcher, "OPENCODE_LIST_TIMEOUT", 1)
    launcher._catalog_cache.clear()
    launcher._catalog_cache["opencode"] = (0.0, {"opencode/old": {"label": "old"}})
    t0 = time.monotonic()
    assert launcher.opencode_models(refresh=True) == {"opencode/old": {"label": "old"}}
    assert time.monotonic() - t0 < 5
    time.sleep(0.2)
    assert not alive(int(pidfile.read_text()))


def test_a_failed_listing_never_stores_an_empty_catalog(tmp_path, monkeypatch):
    binary = fake_opencode(tmp_path, "echo 'not logged in' >&2\nexit 1\n")
    monkeypatch.setattr(launcher, "opencode_bin", lambda: binary)
    monkeypatch.setattr(launcher, "DATA", tmp_path)
    launcher._catalog_cache.clear()
    launcher._write_catalog("opencode", {"opencode/old": {"label": "old"}})
    assert launcher.opencode_models(refresh=True) == {"opencode/old": {"label": "old"}}
    assert launcher._read_catalog("opencode", float("inf")) == {"opencode/old": {"label": "old"}}


def test_only_orphan_servers_of_this_instance_are_killed(tmp_path):
    """An orphan: `opencode serve --stdio` reparented to systemd/init, in this instance's folder. A server whose client
    still runs, one of another folder, the desktop's `serve --service`: never."""
    home, other = tmp_path / "home", tmp_path / "other"
    home.mkdir()
    other.mkdir()
    fake = tmp_path / "bin" / "opencode"
    fake.parent.mkdir()
    fake.write_text("")
    py = sys.executable
    sleeper = "import time; time.sleep(60)"

    def orphan(cwd, *args):   # started by a shell that exits at once: reparented
        p = subprocess.run(["bash", "-c", f"(cd {cwd} && exec -a {fake} {py} -c '{sleeper}' {' '.join(args)}) "
                            "</dev/null >/dev/null 2>&1 & echo $!"], capture_output=True, text=True, check=True)
        return int(p.stdout.split()[-1])

    ours = orphan(home, "serve", "--stdio", "--port", "0")
    service_ = orphan(home, "serve", "--service")
    elsewhere = orphan(other, "serve", "--stdio", "--port", "0")
    child = subprocess.Popen(["bash", "-c", f"exec -a {fake} {py} -c '{sleeper}' serve --stdio --port 0"], cwd=home)
    try:
        time.sleep(0.5)
        parent = open(f"/proc/{ours}/stat").read().split(") ")[1].split()[1]
        if open(f"/proc/{parent}/comm").read().strip() not in ("systemd", "init") and parent != "1":
            pytest.skip("the orphan was reparented to a subreaper other than systemd/init")
        found = launcher.opencode_orphans(home, min_age=0)
        assert ours in found and service_ not in found and elsewhere not in found and child.pid not in found
        assert launcher.opencode_orphans(home, min_age=3600) == []   # too young to be called an orphan
        assert launcher.kill_opencode_orphans(home, min_age=0) == [ours]
        time.sleep(0.2)
        assert not alive(ours) and alive(service_) and alive(elsewhere) and alive(child.pid)
    finally:
        for p in (ours, service_, elsewhere):
            try:
                os.kill(p, 9)
            except ProcessLookupError:
                pass
        child.kill()
        child.wait()
