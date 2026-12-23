"""#16: a session renewed in the task's copy without any login hand-off (a TikTok profile edit confirmed by hand: no
`login`/`2fa`/`captcha` event) goes back to the profile at the end of the task, before the copy is released. The copy
held the renewed session with a later expiry than the profile; nothing wrote it back, the copy died and the profile
kept the revoked session (tasks 273 -> 276/277 fell onto the login page). A skipped hand-off still brings nothing back
(tasks 75 and 76)."""
import sqlite3
import time

import pytest

from browser_agents import db, service

NOW = 1_800_000_000.0
YEAR = 365 * 86400


def ck(name, value, expires=NOW + YEAR, domain=".tiktok.com", **more):
    session = expires <= 0
    return {"name": name, "value": value, "domain": domain, "path": "/", "secure": True, "httpOnly": True, "sameSite": "None",
            "session": session, "expires": -1 if session else expires, "size": 9, "sourceScheme": "Secure", "sourcePort": 443,
            "priority": "Medium", **more}


def chrome_cookies(path, rows, domain=".tiktok.com"):
    """A fake `Cookies` SQLite with Chrome's columns for what we read: the jar of a fake browser."""
    con = sqlite3.connect(path)
    con.execute("drop table if exists cookies")
    con.execute("create table cookies (host_key text, name text, value text, path text, expires_utc integer, is_persistent integer, "
                "is_secure integer, is_httponly integer)")
    for name, value, expires in rows:
        con.execute("insert into cookies values (?, ?, ?, '/', ?, ?, 1, 1)",
                    (domain, name, value, (int(expires) + 11644473600) * 1_000_000 if expires > 0 else 0, int(expires > 0)))
    con.commit()
    con.close()


def jar(path, domain=".tiktok.com"):
    con = sqlite3.connect(path)
    rows = con.execute("select name, value, expires_utc, is_persistent from cookies").fetchall()
    con.close()
    return [ck(n, v, e / 1_000_000 - 11644473600 if p else -1, domain=domain) for n, v, e, p in rows]


@pytest.fixture
def world(tmpdb, monkeypatch, tmp_path):
    """A running profile `hotfix` logged into TikTok, and the copy of its task 1, each with a fake Cookies file."""
    service._insert(tmpdb, "hotfix")
    tmpdb.execute("update identities set observed='running', desired='running', cdp_port=9301 where name='hotfix'")
    tid = service.add_task(tmpdb, "hotfix", "éditer le profil", ["tiktok.com"])
    service._insert(tmpdb, f"hotfix-t{tid}", f"task #{tid}", "hotfix")
    tmpdb.execute("update identities set observed='running', cdp_port=9399 where name=?", (f"hotfix-t{tid}",))
    tmpdb.execute("update tasks set worker=? where id=?", (f"hotfix-t{tid}", tid))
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
    chrome_cookies(files[9301], [("sessionid", "s0", start), ("sid_guard", "g0", start), ("tt_csrf", "t0", start)])
    chrome_cookies(files[9399], [("sessionid", "s0", start), ("sid_guard", "g0", start), ("tt_csrf", "t0", start)])
    from browser_agents import cli
    monkeypatch.setattr(cli.reconciler, "reconcile_once", lambda: None)
    monkeypatch.setattr(service, "close_task_tabs", lambda con, tid: 0)
    return type("W", (), {"con": tmpdb, "tid": tid, "files": files, "written": written, "woke": woke, "start": start})


def renew(w, **new):
    """The copy holds the renewed session: a new value with a LATER expiry than the profile's."""
    rows = [("sessionid", "s1", w.start + new.get("sessionid_by", 3600)),
            ("sid_guard", "g1", w.start + new.get("sid_guard_by", 3600)),
            ("tt_csrf", "t0", w.start)]
    chrome_cookies(w.files[9399], rows)


def sync_events(w):
    return [e["message"] for e in w.con.execute("select message from events where kind='sync' order by id")]


def test_a_session_renewed_without_a_handoff_goes_back_before_the_copy_goes(world):
    renew(world)                                        # no login/2fa/captcha event: the edit was confirmed by hand
    from browser_agents import cli
    cli.set_status(world.con, world.tid, "termine", "done")
    assert world.written == [(9301, ["sessionid", "sid_guard"])]
    assert len(sync_events(world)) == 1 and "tiktok.com" in sync_events(world)[0]
    # the copy is scheduled for deletion: the renewed session reached the profile before it goes
    assert world.con.execute("select desired from identities where name=?", (f"hotfix-t{world.tid}",)).fetchone()[0] == "deleted"


def test_a_skipped_handoff_still_brigs_nothing_back(world):
    renew(world)
    db.add_event(world.con, world.tid, "status", "login login on https://www.tiktok.com/")
    db.add_event(world.con, world.tid, "status", "en_cours login skipped by you")
    from browser_agents import cli
    cli.set_status(world.con, world.tid, "termine", "done")
    assert world.written == []
    assert sync_events(world) == ["renewed sessions not copied back: a login, 2FA or captcha hand-off was skipped"]


def test_a_cookie_the_profile_does_not_hold_is_not_carried(world):
    renew(world)
    chrome_cookies(world.files[9399], [("sessionid", "s1", world.start + 3600), ("_ga", "g1", world.start + 3600)])
    from browser_agents import cli
    cli.set_status(world.con, world.tid, "termine", "done")
    assert world.written == [(9301, ["sessionid"])]   # _ga: the profile never held it; sessionid renewed by the copy


def test_a_cookie_the_profile_holds_with_a_later_expiry_is_left_alone(world):
    renew(world, sessionid_by=60)                       # copy's sessionid expires 60 s later than the profile's
    chrome_cookies(world.files[9301], [("sessionid", "s0", world.start + 3600),   # the profile renewed meanwhile
                                       ("sid_guard", "g0", world.start), ("tt_csrf", "t0", world.start)])
    from browser_agents import cli
    cli.set_status(world.con, world.tid, "termine", "done")
    assert world.written == [(9301, ["sid_guard"])]


def test_a_shared_task_has_no_copy_and_nothing_to_carry(world):
    world.con.execute("update tasks set shared=1 where id=?", (world.tid,))
    world.con.commit()
    assert service.sync_renewed_sessions(world.con, world.tid) is None
    service.set_write_back(world.con, "hotfix", "always")
    assert service.sync_renewed_sessions(world.con, world.tid) is None   # `always`: sync_renewals covers it (#145)