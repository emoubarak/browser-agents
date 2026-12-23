"""A profile set to `write_back = always` takes, at the end of every task, the cookies its copy renewed (#145: the
Facebook session of `content-management` died about every day because a renewed `xs`/`fr` stayed in the deleted copy)."""
import json
import sqlite3
import time

import pytest

from browser_agents import db, service

NOW = 1_800_000_000.0
YEAR = 365 * 86400
LEARNED = {}


def ck(name, value, expires=NOW + YEAR, domain=".facebook.com", **more):
    session = expires <= 0
    return {"name": name, "value": value, "domain": domain, "path": "/", "secure": True, "httpOnly": True, "sameSite": "None",
            "session": session, "expires": -1 if session else expires, "size": 9, "sourceScheme": "Secure", "sourcePort": 443,
            "priority": "Medium", **more}


def merge(base, copy, profile):
    return service.merge_back(service.cookie_base(base), copy, profile, LEARNED, NOW)


def names(written):
    return {c["name"]: c for c in written}


# --- the rules, as pure functions ----------------------------------------------------------------------

def test_a_rotated_value_with_the_same_expiry_goes_back():
    """The case the old rule (only a later expiry) never copied: the site swaps xs for a new value, same expiry."""
    start = [ck("c_user", "u1"), ck("xs", "old")]
    copy = [ck("c_user", "u1"), ck("xs", "new")]
    written, said = merge(start, copy, start)
    assert names(written)["xs"]["value"] == "new" and list(names(written)) == ["xs"]
    assert said == ["facebook.com: xs value changed"]


def test_an_extended_cookie_and_a_new_one_go_back_and_the_message_holds_names_only():
    start = [ck("c_user", "u1"), ck("fr", "f1", NOW + 90 * 86400)]
    copy = [ck("c_user", "u1"), ck("fr", "f1", NOW + 91 * 86400), ck("oo", "optout", NOW + 30 * 86400)]
    written, said = merge(start, copy, start)
    assert sorted(names(written)) == ["fr", "oo"]
    assert said == ["facebook.com: fr extended, oo new"]
    assert "f1" not in " ".join(said) and "optout" not in " ".join(said)


def test_a_cookie_the_copy_did_not_touch_is_left_alone():
    start = [ck("c_user", "u1"), ck("xs", "x1")]
    assert merge(start, start, start) == ([], [])


def test_two_parallel_tasks_the_stale_one_loses():
    """Task A and B start from the same profile. B ends first and writes its xs; A's copy holds an older renewal of the
    same cookie (earlier expiry): the profile keeps B's. A later expiry would have won."""
    start = [ck("c_user", "u1"), ck("xs", "x0", NOW + YEAR)]
    profile_after_b = [ck("c_user", "u1"), ck("xs", "xB", NOW + YEAR + 600)]
    copy_a_older = [ck("c_user", "u1"), ck("xs", "xA", NOW + YEAR + 60)]
    assert merge(start, copy_a_older, profile_after_b) == ([], [])
    copy_a_newer = [ck("c_user", "u1"), ck("xs", "xA2", NOW + YEAR + 1200)]
    assert names(merge(start, copy_a_newer, profile_after_b)[0])["xs"]["value"] == "xA2"
    same_expiry = [ck("c_user", "u1"), ck("xs", "xC", NOW + YEAR + 600)]
    assert merge(start, same_expiry, profile_after_b) == ([], [])   # equal: the profile stays


def test_a_login_done_on_the_profile_meanwhile_is_not_overwritten_by_an_older_copy():
    start = [ck("c_user", "u1"), ck("xs", "x0")]
    profile = [ck("c_user", "u2", NOW + YEAR + 3600), ck("xs", "x2", NOW + YEAR + 3600)]
    copy = [ck("c_user", "u1"), ck("xs", "x1", NOW + YEAR + 5)]
    assert merge(start, copy, profile) == ([], [])


def test_a_copy_on_a_login_wall_writes_nothing():
    """Logged out: no c_user (Facebook deletes it), but fr/sb/datr were renewed on the login page. Nothing goes back, or
    the profile would get the visitor's cookies."""
    start = [ck("c_user", "u1"), ck("xs", "x1"), ck("fr", "f1"), ck("sb", "s1")]
    copy = [ck("fr", "visitor", NOW + YEAR + 9), ck("sb", "visitor", NOW + YEAR + 9), ck("datr", "new", NOW + YEAR)]
    assert merge(start, copy, start) == ([], [])


def test_session_cookies_anti_bot_cookies_and_a_cookie_the_profile_dropped_stay_out():
    start = [ck("c_user", "u1"), ck("xs", "x1"), ck("tmp", "t1")]
    copy = [ck("c_user", "u1"), ck("xs", "x1"), ck("tmp", "t2", NOW + YEAR + 1), ck("sess", "s", -1),
            ck("datadome", "d", NOW + 86400)]
    profile = [ck("c_user", "u1"), ck("xs", "x1")]              # tmp: dropped in the profile (a logout there)
    assert merge(start, copy, profile) == ([], [])
    expired = [ck("c_user", "u1"), ck("xs", "x2", NOW - 10)]
    assert merge(start, expired, start) == ([], [])             # already expired: nothing


def test_a_site_without_a_login_cookie_in_the_copy_is_not_written():
    other = [ck("_ga", "g1", domain=".example.org")]
    assert merge(other, [ck("_ga", "g2", NOW + YEAR + 1, domain=".example.org")], other) == ([], [])


# --- the whole flow, with a fake Chrome Cookies file ------------------------------------------------------

def chrome_cookies(path, rows):
    """A fake `Cookies` SQLite with Chrome's columns for what we read: the jar of a fake browser."""
    con = sqlite3.connect(path)
    con.execute("drop table if exists cookies")
    con.execute("create table cookies (host_key text, name text, value text, path text, expires_utc integer, is_persistent integer, "
                "is_secure integer, is_httponly integer)")
    for name, value, expires in rows:
        con.execute("insert into cookies values ('.facebook.com', ?, ?, '/', ?, ?, 1, 1)",
                    (name, value, (int(expires) + 11644473600) * 1_000_000 if expires > 0 else 0, int(expires > 0)))
    con.commit()
    con.close()


def jar(path):
    con = sqlite3.connect(path)
    rows = con.execute("select name, value, expires_utc, is_persistent from cookies").fetchall()
    con.close()
    return [ck(n, v, e / 1_000_000 - 11644473600 if p else -1) for n, v, e, p in rows]


@pytest.fixture
def world(tmpdb, monkeypatch, tmp_path):
    """A running profile `pro` and the copy of task 1, each with its fake Cookies file; CDP is replaced by those files."""
    service._insert(tmpdb, "pro")
    tmpdb.execute("update identities set observed='running', desired='running', cdp_port=9301 where name='pro'")
    tid = service.add_task(tmpdb, "pro", "lire", ["facebook.com"])
    service._insert(tmpdb, f"pro-t{tid}", f"task #{tid}", "pro")
    tmpdb.execute("update identities set observed='running', cdp_port=9399 where name=?", (f"pro-t{tid}",))
    tmpdb.execute("update tasks set worker=? where id=?", (f"pro-t{tid}", tid))
    tmpdb.commit()
    files = {9301: tmp_path / "profile.sqlite", 9399: tmp_path / "copy.sqlite"}
    written = []
    monkeypatch.setattr(service, "_site_cookies", lambda port: jar(files[port]))
    monkeypatch.setattr(service, "_set_cookies", lambda port, cookies: written.append((port, [c["name"] for c in cookies])))
    monkeypatch.setattr(service, "learned_login_cookies", lambda: {})
    woke = []
    monkeypatch.setattr(service, "awake", lambda con, name, timeout=90: woke.append(name) or
                        dict(con.execute("select * from identities where name=?", (name,)).fetchone()) | {"observed": "running"})
    start = int(time.time()) + YEAR
    for f in files.values():
        chrome_cookies(f, [("c_user", "u1", start), ("xs", "x0", start), ("fr", "f0", start)])
    return type("W", (), {"con": tmpdb, "tid": tid, "files": files, "written": written, "woke": woke, "start": start})


def renew_in_copy(w, **new):
    chrome_cookies(w.files[9399], [("c_user", "u1", w.start), ("xs", new.get("xs", "x0"), w.start + new.get("xs_by", 0)),
                                   ("fr", "f0", w.start)])


def test_the_default_is_the_old_behaviour(world):
    assert service.write_back_mode(world.con, "pro") == "handoff"
    assert service.sync_renewals(world.con, world.tid) is None
    with pytest.raises(service.Refused):
        service.set_write_back(world.con, "pro", "sometimes")
    assert service.set_write_back(world.con, "pro", "always") == "always"
    assert service.write_back_mode(world.con, "pro") == "always"


def test_the_base_holds_hashes_never_values_and_is_taken_once(world):
    service.take_cookie_base(world.con, world.tid, 9399)
    raw = world.con.execute("select data from cookie_bases where task_id=?", (world.tid,)).fetchone()["data"]
    assert "x0" not in raw and "u1" not in raw and len(json.loads(raw)) == 3
    renew_in_copy(world, xs="x1")
    service.take_cookie_base(world.con, world.tid, 9399)      # second command: the first state stays
    assert world.con.execute("select data from cookie_bases where task_id=?", (world.tid,)).fetchone()["data"] == raw


def test_a_renewal_in_the_copy_reaches_the_profile_at_the_end(world):
    service.set_write_back(world.con, "pro", "always")
    service.take_cookie_base(world.con, world.tid, 9399)
    renew_in_copy(world, xs="x1")                              # rotated, same expiry
    msg = service.sync_renewals(world.con, world.tid)
    assert msg == "1 renewed cookie copied back to profile pro (facebook.com: xs value changed)"
    assert world.written == [(9301, ["xs"])]


def test_a_copy_that_changed_nothing_does_not_wake_a_sleeping_profile(world):
    service.set_write_back(world.con, "pro", "always")
    world.con.execute("update identities set desired='sleeping', observed='sleeping' where name='pro'")
    service.take_cookie_base(world.con, world.tid, 9399)
    assert service.sync_renewals(world.con, world.tid) == "no cookie renewed in the copy"
    assert world.woke == [] and world.written == []
    renew_in_copy(world, xs="x1")
    assert service.sync_renewals(world.con, world.tid).startswith("1 renewed cookie copied back")
    assert world.woke == ["pro"]


def test_nothing_goes_back_after_a_skipped_hand_off(world):
    service.set_write_back(world.con, "pro", "always")
    service.take_cookie_base(world.con, world.tid, 9399)
    renew_in_copy(world, xs="x1")
    db.add_event(world.con, world.tid, "status", "login login on https://www.facebook.com/")
    db.add_event(world.con, world.tid, "status", "en_cours login skipped by you")
    msg = service.sync_renewals(world.con, world.tid)
    assert "skipped" in msg and world.written == []


def test_a_task_without_a_recorded_base_or_a_stopped_profile_writes_nothing(world):
    service.set_write_back(world.con, "pro", "always")
    assert "not recorded" in service.sync_renewals(world.con, world.tid)
    service.take_cookie_base(world.con, world.tid, 9399)
    renew_in_copy(world, xs="x1")
    world.con.execute("update identities set desired='stopped', observed='stopped' where name='pro'")
    assert service.sync_renewals(world.con, world.tid).startswith("profile stopped")
    assert world.written == []


def test_a_parallel_task_that_ended_first_is_not_overwritten(world):
    service.set_write_back(world.con, "pro", "always")
    service.take_cookie_base(world.con, world.tid, 9399)
    renew_in_copy(world, xs="xA", xs_by=60)
    chrome_cookies(world.files[9301], [("c_user", "u1", world.start), ("xs", "xB", world.start + 600), ("fr", "f0", world.start)])
    msg = service.sync_renewals(world.con, world.tid)
    assert msg.startswith("cookies changed in the copy, none taken") and world.written == []


def test_ending_a_task_copies_back_what_the_copy_renewed_then_forgets_its_base(world, monkeypatch):
    from browser_agents import cli
    monkeypatch.setattr(cli.reconciler, "reconcile_once", lambda: None)
    monkeypatch.setattr(service, "close_task_tabs", lambda con, tid: 0)
    service.set_write_back(world.con, "pro", "always")
    service.take_cookie_base(world.con, world.tid, 9399)
    renew_in_copy(world, xs="x1")
    cli.set_status(world.con, world.tid, "termine", "done")
    events = [e["message"] for e in world.con.execute("select message from events where kind='sync'")]
    assert events == ["1 renewed cookie copied back to profile pro (facebook.com: xs value changed)"]
    assert world.con.execute("select count(*) from cookie_bases").fetchone()[0] == 0


def test_a_profile_left_on_handoff_is_not_touched_at_the_end(world, monkeypatch):
    from browser_agents import cli
    monkeypatch.setattr(cli.reconciler, "reconcile_once", lambda: None)
    monkeypatch.setattr(service, "close_task_tabs", lambda con, tid: 0)
    renew_in_copy(world, xs="x1")
    cli.set_status(world.con, world.tid, "termine", "done")
    assert world.written == [] and not world.con.execute("select 1 from events where kind='sync'").fetchone()


def test_screen_size_cookies_and_short_lived_ones_are_not_carried():
    """Measured on Facebook: wd and dpr follow the copy's window, alsfid lives a minute: noise, not a session."""
    start = [ck("c_user", "u1"), ck("wd", "1x1", NOW + 7 * 86400)]
    copy = start + [ck("alsfid", "a", NOW + 60), ck("dpr", "1", NOW + 7 * 86400)]
    copy[1] = ck("wd", "2x2", NOW + 7 * 86400 + 5)
    assert merge(start, copy, start) == ([], [])
