"""A profile nobody uses goes to sleep (orphans.sleep_idle), the next use wakes it (service.wake), a profile the user
stopped never wakes by itself (20/11/2026: « que la ram soit utilisée que quand y a besoin »)."""
import time

import pytest

from browser_agents import app, cli, db, orphans, reconciler, service

MIN = 60
IDLE = 20 * MIN
REAL_SESSION_LOGINS = orphans.session_logins   # the fixture fakes it for every other test


@pytest.fixture(autouse=True)
def host(monkeypatch, tmp_path):
    monkeypatch.setattr(cli.reconciler, "reconcile_once", lambda: None)
    monkeypatch.setattr(orphans, "DATA", tmp_path / "data")
    monkeypatch.setattr(orphans, "session_logins", lambda port: [])
    monkeypatch.setattr(service, "PROFILES_DIR", tmp_path / "profiles")
    monkeypatch.setattr(service, "_slot_free", lambda port: True)
    orphans._kept.clear()


def profile(con, name="pro", age=2 * IDLE, observed="running", desired="running"):
    """A main profile whose browser runs, last used `age` seconds ago."""
    service._insert(con, name)
    con.execute("update identities set observed=?, desired=?, created_at=?, used_at=? where name=?",
                (observed, desired, time.time() - age, time.time() - age, name))
    con.commit()
    return con.execute("select * from identities where name=?", (name,)).fetchone()


def state(con, name="pro"):
    return con.execute("select desired, observed, used_at from identities where name=?", (name,)).fetchone()


def sleep(con, **kw):
    kw.setdefault("held", set())
    kw.setdefault("viewers", set())
    kw.setdefault("idle", IDLE)
    return orphans.sleep_idle(con, **kw)


def task(con, status="en_cours", age=2 * IDLE, shared=False, **cols):
    tid = service.add_task(con, "pro", "lire", ["example.com"], shared=shared)
    con.execute("update tasks set status=?, updated_at=? where id=?", (status, time.time() - age, tid))
    for k, v in cols.items():
        con.execute(f"update tasks set {k}=? where id=?", (v, tid))
    con.commit()
    return tid


def test_an_idle_profile_goes_to_sleep_and_its_container_stops(tmpdb, monkeypatch):
    profile(tmpdb)
    assert sleep(tmpdb)["asleep"] == ["pro"]
    assert state(tmpdb)["desired"] == "sleeping"
    stopped = []

    class Driver:
        def states(self): return {"pro": "running"}
        def stop(self, name): stopped.append((name, state(tmpdb, name)["observed"]))
    monkeypatch.setitem(reconciler.DRIVERS, "compose", Driver())
    reconciler._reconcile_locked()
    # « en veille » is written before the browser stops: a command reading it meanwhile waits for a start
    assert stopped == [("pro", "sleeping")] and state(tmpdb)["observed"] == "sleeping"


def test_the_delay_counts_from_the_last_use(tmpdb):
    profile(tmpdb, age=IDLE - MIN)
    assert not sleep(tmpdb)["asleep"]
    tmpdb.execute("update identities set used_at=?", (time.time() - 2 * IDLE,))
    task(tmpdb, status="termine", age=5 * MIN)   # a task of the profile, on its copy, ended 5 min ago: recent activity
    assert not sleep(tmpdb)["asleep"]
    assert sleep(tmpdb, now=time.time() + IDLE)["asleep"] == ["pro"]


@pytest.mark.parametrize("why", ["lock", "viewer", "media", "launch", "shared", "human"])
def test_never_a_profile_someone_uses_now(tmpdb, tmp_path, why):
    p = profile(tmpdb)
    held, viewers = set(), set()
    if why == "lock":
        name = "pro"
        lock = tmp_path / "data" / "locks" / f"{name}.lock"
        lock.parent.mkdir(parents=True, exist_ok=True)
        lock.touch()
        held = {lock.stat().st_ino}
    elif why == "viewer":
        viewers = {p["novnc_port"]}           # a Neko page open: its websocket
    elif why == "media":
        viewers = {p["novnc_port"] + 1000}    # its WebRTC media over TCP
    elif why == "launch":
        task(tmpdb, status="en_attente", launch="demandee")
    elif why == "shared":
        task(tmpdb, status="en_cours", shared=True)
    elif why == "human":
        task(tmpdb, status="login")           # a task on a copy waits for a human, who may sign in on the profile
    assert not sleep(tmpdb, held=held, viewers=viewers)["asleep"]
    assert state(tmpdb)["desired"] == "running"
    if why in ("lock", "viewer"):             # a use seen now: the delay starts again when it ends
        assert time.time() - state(tmpdb)["used_at"] < 5


def test_an_old_task_on_a_reaped_copy_does_not_keep_it_awake(tmpdb):
    """t491, t494 (en_cours, idle 30 h, copies stopped by the reaper): counting them would keep demo and
    demo3 awake for ever."""
    profile(tmpdb)
    task(tmpdb, status="en_cours", age=30 * 3600)
    assert sleep(tmpdb)["asleep"] == ["pro"]


def test_a_stopped_or_starting_profile_is_left_alone(tmpdb):
    profile(tmpdb, desired="stopped", observed="stopped")
    profile(tmpdb, "calcpit", observed="starting")
    assert not sleep(tmpdb)["asleep"]
    assert state(tmpdb)["desired"] == "stopped" and state(tmpdb, "calcpit")["desired"] == "running"


def test_a_login_kept_by_a_session_cookie_keeps_it_awake(tmpdb, monkeypatch, capsys):
    """recherche on 20/11: reddit.com and x.com held by session cookies only; a restart logs it out."""
    profile(tmpdb)
    monkeypatch.setattr(orphans, "session_logins", lambda port: ["reddit.com", "x.com"])
    assert not sleep(tmpdb)["asleep"] and not sleep(tmpdb)["asleep"]
    assert capsys.readouterr().out.count("reddit.com, x.com") == 1   # said once


def test_session_logins_reads_only_login_cookies_without_expiry(monkeypatch):
    monkeypatch.setattr(service, "learned_login_cookies", lambda: {})
    monkeypatch.setattr(service, "_site_cookies", lambda port: [
        {"name": "reddit_session", "domain": ".reddit.com", "session": True, "expires": -1},
        {"name": "auth_token", "domain": ".x.com", "session": False, "expires": time.time() + 9e7},
        {"name": "user_session", "domain": "github.com", "session": True, "expires": -1}])
    assert REAL_SESSION_LOGINS(9301) == ["github.com", "reddit.com"]   # x.com expires: survives a restart


def test_a_use_written_meanwhile_wins_over_the_sleep(tmpdb, monkeypatch):
    """Compare-and-set: a command that wakes the profile between the check and the write keeps it awake."""
    profile(tmpdb)
    real = orphans.session_logins

    def touched(port):   # the last read before the write: a --shared command arrives right then
        service.wake(tmpdb, "pro")
        return real(port)
    monkeypatch.setattr(orphans, "session_logins", touched)
    assert not sleep(tmpdb)["asleep"] and state(tmpdb)["desired"] == "running"


def test_a_sleeping_profile_a_shared_task_needs_is_woken(tmpdb):
    profile(tmpdb, desired="sleeping", observed="sleeping")
    assert not sleep(tmpdb)["woken"]
    task(tmpdb, status="login", shared=True)   # « Se reconnecter » asked while it slept
    assert sleep(tmpdb)["woken"] == ["pro"] and state(tmpdb)["desired"] == "running"


def test_zero_minutes_turns_it_off(tmpdb, monkeypatch):
    profile(tmpdb)
    monkeypatch.setenv("PROFILE_SLEEP_MIN", "0")
    assert orphans.sleep_after() == 0 and not orphans.sleep_idle(tmpdb, held=set(), viewers=set())["asleep"]
    monkeypatch.setenv("PROFILE_SLEEP_MIN", "5")
    assert orphans.sleep_after() == 300
    monkeypatch.delenv("PROFILE_SLEEP_MIN")
    assert orphans.sleep_after() == orphans.SLEEP_MIN * 60


def test_viewer_ports_reads_established_connections(monkeypatch, tmp_path):
    tcp = tmp_path / "tcp"
    tcp.write_text("  sl  local_address rem_address   st\n"
                   "   0: 0100007F:18A9 0100007F:9C40 01 00000000:00000000\n"    # 6313 established: a Neko page
                   "   1: 0100007F:2471 00000000:0000 0A 00000000:00000000\n")   # 9329 listening only
    real = orphans.Path
    monkeypatch.setattr(orphans, "Path", lambda p: tcp if p == "/proc/net/tcp" else real(tmp_path / "none"))
    assert orphans.viewer_ports() == {0x18A9}


# ---- waking -------------------------------------------------------------------------------------------------------

def test_wake_only_wakes_a_sleeping_profile(tmpdb):
    profile(tmpdb, desired="sleeping", observed="sleeping")
    profile(tmpdb, "studio", desired="stopped", observed="stopped")
    assert service.wake(tmpdb, "pro") and state(tmpdb)["desired"] == "running"
    assert not service.wake(tmpdb, "studio") and state(tmpdb, "studio")["desired"] == "stopped"   # his stop holds


def test_a_shared_task_wakes_its_profile_and_waits_for_it(tmpdb, monkeypatch):
    profile(tmpdb, desired="sleeping", observed="sleeping")
    tid = task(tmpdb, status="en_attente", age=0, shared=True)
    started = []

    def reconcile():   # the reconciler starts it
        started.append(state(tmpdb)["desired"])
        tmpdb.execute("update identities set observed='running' where name='pro'")
        tmpdb.commit()
    monkeypatch.setattr(cli.reconciler, "reconcile_once", reconcile)
    waited = []
    monkeypatch.setattr(service, "wait_ready", lambda port, timeout=90: waited.append(port) or True)
    monkeypatch.setattr("socket.create_connection", lambda *a, **k: type("S", (), {"close": lambda self: None})())
    monkeypatch.setattr(cli, "note_terminal_session", lambda con, tid: None)
    t, ident, lock = cli._prepare(tmpdb, tid)
    lock.close()
    assert started == ["running"] and waited and ident["name"] == "pro" and ident["observed"] == "running"


def test_a_copy_task_does_not_wake_its_profile(tmpdb):
    """A copy is made from the profile's folder: its browser is not needed."""
    profile(tmpdb, desired="sleeping", observed="sleeping")
    tid = task(tmpdb, status="en_attente", age=0)
    (service.PROFILES_DIR / "pro").mkdir(parents=True)
    ident = service.ensure_worker(tmpdb, tmpdb.execute("select * from tasks where id=?", (tid,)).fetchone())
    assert ident["parent"] == "pro" and state(tmpdb)["desired"] == "sleeping"


def test_a_login_made_in_the_copy_wakes_a_sleeping_profile_to_be_kept(tmpdb, monkeypatch):
    """README: a stopped profile gets nothing back; a sleeping one is woken, so no login made during a task is lost."""
    profile(tmpdb, desired="sleeping", observed="sleeping")
    copy = {"cdp_port": 9399, "observed": "running"}

    def browsers(con, tid):
        p = dict(state(con)) | {"cdp_port": 9301, "name": "pro"}
        return copy, p
    monkeypatch.setattr(service, "_task_browsers", browsers)
    woke = []

    def awake(con, name, timeout=90):
        woke.append(timeout)
        con.execute("update identities set desired='running', observed='running' where name=?", (name,))
        return dict(state(con)) | {"cdp_port": 9301, "name": name}
    monkeypatch.setattr(service, "awake", awake)
    monkeypatch.setattr(service, "_copy_cookies", lambda a, b, sessions: 3)
    assert service.sync_cookies_back(tmpdb, 1, ending=True) == "3 cookies copied back to profile pro"
    assert woke == [service.WAKE_SYNC_S]


def test_a_stopped_profile_still_gets_nothing_back(tmpdb, monkeypatch):
    profile(tmpdb, desired="stopped", observed="stopped")
    monkeypatch.setattr(service, "_task_browsers", lambda con, tid: (
        {"cdp_port": 9399, "observed": "running"}, dict(state(con)) | {"cdp_port": 9301, "name": "pro"}))
    monkeypatch.setattr(service, "awake", lambda *a, **k: pytest.fail("a stopped profile is never woken"))
    assert service.sync_cookies_back(tmpdb, 1, ending=True).startswith("profile stopped")


def test_reconnect_from_the_back_office_wakes_it(tmpdb):
    profile(tmpdb, desired="sleeping", observed="sleeping")
    service.reconnect_profile(tmpdb, "pro", "x.com")
    assert state(tmpdb)["desired"] == "running"


def test_a_start_by_the_reconciler_restarts_the_delay(tmpdb, monkeypatch):
    profile(tmpdb, desired="running", observed="sleeping")

    class Driver:
        def states(self): return {}
        def up(self, con, name): pass
    monkeypatch.setitem(reconciler.DRIVERS, "compose", Driver())
    monkeypatch.setattr(service, "ensure_ports", lambda con, name: None)
    monkeypatch.setattr("browser_agents.doctor.unexposed_hint", lambda port, served: "")
    monkeypatch.setattr(reconciler, "_served_ports", lambda: None)
    reconciler._reconcile_locked()
    assert state(tmpdb)["observed"] == "running" and time.time() - state(tmpdb)["used_at"] < 5


def test_the_wake_page(tmpdb):
    html = app.wake_page("pro")
    assert '"pro"' in html and "/api/profiles/" in html and "X-Requested-With" in html and "{{" not in html
    with pytest.raises(app.HTTPException):
        app.wake_page("../x")


def test_a_wake_between_the_read_and_the_stop_keeps_the_container(tmpdb, monkeypatch):
    """The reconciler read desired='sleeping', then a command woke it: no stop under a command that drives it."""
    profile(tmpdb, desired="sleeping", observed="running")
    stopped = []

    class Driver:
        def states(self):   # runs between the pass's read of the row and its write: a wake lands here
            service.wake(tmpdb, "pro")
            return {"pro": "running"}
        def stop(self, name): stopped.append(name)
    monkeypatch.setitem(reconciler.DRIVERS, "compose", Driver())
    reconciler._reconcile_locked()
    assert not stopped and state(tmpdb)["desired"] == "running"


@pytest.mark.parametrize("status,age,awake", [("login", 3 * 24 * 3600, True), ("a_valider", 3600, True),
                                              ("en_cours", 3600, True), ("en_cours", 7 * 3600, False),
                                              ("a_verifier", 60 * 60, False)])
def test_a_shared_task_keeps_its_browser_while_it_needs_it(tmpdb, status, age, awake):
    """A page waiting for a human stays (days if need be); a shared task left en_cours by a closed terminal session
    for more than IDLE_STOP, or a result to check, does not keep the profile up for ever."""
    profile(tmpdb)
    task(tmpdb, status=status, age=age, shared=True)
    assert bool(sleep(tmpdb)["asleep"]) is not awake


def test_the_forward_sync_wakes_only_a_profile_used_after_the_hand_off(tmpdb, monkeypatch):
    """A login made on the profile after the hand-off reaches the copy; otherwise a sleeping profile holds nothing new
    and each command of a copy task would pay a start for nothing."""
    profile(tmpdb, desired="sleeping", observed="sleeping")
    tid = task(tmpdb, status="en_cours", age=0)
    db.add_event(tmpdb, tid, "status", "login connexion requise")
    tmpdb.commit()
    monkeypatch.setattr(service, "_task_browsers", lambda con, t: (
        {"cdp_port": 9399, "observed": "running"},
        dict(con.execute("select cdp_port, observed, desired, used_at, name from identities where name='pro'").fetchone())))
    woke = []
    monkeypatch.setattr(service, "awake", lambda con, name, timeout=90: woke.append(name) or
                        {"cdp_port": 9301, "observed": "running", "desired": "running", "name": name})
    monkeypatch.setattr(service, "_copy_cookies", lambda a, b, sessions: 2)
    tmpdb.execute("update identities set used_at=? where name='pro'", (time.time() - 3600,))   # slept before the hand-off
    assert service.sync_cookies_forward(tmpdb, tid) is None and not woke
    tmpdb.execute("update identities set used_at=? where name='pro'", (time.time() + 1,))      # its screen opened after
    assert service.sync_cookies_forward(tmpdb, tid) == "2 cookies from profile pro pulled into the copy" and woke == ["pro"]


def test_start_refuses_a_profile_being_deleted(tmpdb):
    profile(tmpdb, desired="deleted", observed="running")
    with pytest.raises(service.Refused, match="being deleted"):
        service.start_profile(tmpdb, "pro")


def test_a_command_on_a_copy_is_not_a_use_of_the_profile_browser(tmpdb, tmp_path):
    """It drives the copy: used_at keeps meaning « this very browser was used » (sync_cookies_forward compares it)."""
    profile(tmpdb)
    service._insert(tmpdb, "pro-t9", parent="pro")
    tmpdb.commit()
    lock = tmp_path / "data" / "locks" / "pro-t9.lock"
    lock.parent.mkdir(parents=True, exist_ok=True)
    lock.touch()
    before = state(tmpdb)["used_at"]
    assert sleep(tmpdb, held={lock.stat().st_ino})["asleep"] == ["pro"] and state(tmpdb)["used_at"] == before


def test_a_login_copied_back_waits_for_a_profile_still_waking(tmpdb, monkeypatch):
    """« Ouvrir » on a sleeping profile, and seconds later a copy task with a hand-off ends: the profile is desired
    running but its browser not up yet. It used to fall into « profil arrêté » and the copy (and the login) went."""
    profile(tmpdb, desired="running", observed="starting")
    monkeypatch.setattr(service, "_task_browsers", lambda con, tid: (
        {"cdp_port": 9399, "observed": "running"}, dict(state(con)) | {"cdp_port": 9301, "name": "pro"}))
    woke = []

    def awake(con, name, timeout=90):
        woke.append(name)
        return {"cdp_port": 9301, "observed": "running", "desired": "running", "name": name}
    monkeypatch.setattr(service, "awake", awake)
    monkeypatch.setattr(service, "_copy_cookies", lambda a, b, sessions: 1)
    assert service.sync_cookies_back(tmpdb, 1, ending=True) == "1 cookie copied back to profile pro" and woke


def test_one_pull_wakes_the_profile_once_not_at_every_command(tmpdb, monkeypatch):
    """The wake for a pull rewrites used_at: compared with the hand-off alone, every later command of the copy task
    woke the profile again (~4.5 s and its RAM each time)."""
    profile(tmpdb, desired="sleeping", observed="sleeping")
    tid = task(tmpdb, status="en_cours", age=0)
    db.add_event(tmpdb, tid, "status", "login connexion requise")
    tmpdb.commit()

    def browsers(con, t):
        return ({"cdp_port": 9399, "observed": "running"},
                dict(con.execute("select cdp_port, observed, desired, used_at, name from identities where name='pro'").fetchone()))
    monkeypatch.setattr(service, "_task_browsers", browsers)
    woke = []

    def awake(con, name, timeout=90):   # as the real one: used_at = now, then up
        woke.append(name)
        service.wake(con, name)
        con.execute("update identities set observed='running' where name=?", (name,))
        return dict(con.execute("select * from identities where name=?", (name,)).fetchone())
    monkeypatch.setattr(service, "awake", awake)
    monkeypatch.setattr(service, "_copy_cookies", lambda a, b, sessions: 0)
    tmpdb.execute("update identities set used_at=? where name='pro'", (time.time() + 1,))   # its screen opened after
    msg = service.sync_cookies_forward(tmpdb, tid)
    assert msg == "0 cookies from profile pro pulled into the copy" and woke == ["pro"]   # dated, even for 0
    db.add_event(tmpdb, tid, "sync", msg)   # what cli._prepare records
    tmpdb.execute("update identities set desired='sleeping', observed='sleeping' where name='pro'")   # slept since
    tmpdb.commit()
    assert service.sync_cookies_forward(tmpdb, tid) is None and woke == ["pro"]   # nothing new: no second wake


def test_the_daemon_sweep_keeps_a_profile_woken_meanwhile(monkeypatch, tmp_path):
    """The stale list is read outside the lock; the kill runs under it with the running workers read again."""
    monkeypatch.setattr(reconciler, "DATA", tmp_path)
    calls, running = [], [[]]
    monkeypatch.setattr(reconciler, "_running_names", lambda: list(running[0]))

    def run(keep, dry):
        calls.append((dry, sorted(keep)))
        if dry:
            running[0] = ["pro"]   # « admin jev » on a --shared task wakes pro right after this read
            return ["browser-agents-pro"]
        return []
    monkeypatch.setattr(reconciler, "_sweep_daemons_run", run)
    reconciler.sweep_daemons()
    assert calls == [(True, []), (False, ["pro"])]
    calls.clear()
    monkeypatch.setattr(reconciler, "_sweep_daemons_run", lambda keep, dry: calls.append(dry) or [])
    assert reconciler.sweep_daemons() == [] and calls == [True]   # nothing stale: no kill, no lock


def test_a_profile_in_error_fails_at_once(tmpdb, monkeypatch):
    profile(tmpdb, desired="running", observed="error")
    tid = task(tmpdb, status="en_attente", age=0, shared=True)
    monkeypatch.setattr(service, "wait_ready", lambda *a, **k: pytest.fail("no 90 s wait for a browser in error"))

    def refused(*a, **k):
        raise ConnectionRefusedError
    monkeypatch.setattr("socket.create_connection", refused)
    with pytest.raises(SystemExit, match="not reachable"):
        cli._prepare(tmpdb, tid)
