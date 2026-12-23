"""#146: an automatic resume is not a login done by hand. A task in `login` given a new command goes back to `en_cours`
with « resumed after login » (cli._prepare) without anyone signing in; `had_handoff` took that for a hand-off done by
hand and copied the copy's cookies back to the profile at the end (task #1223: three resumes on a Facebook login wall,
then four logged-out cookies copied back). The copy-back now goes only when the login was really done: « C'est fait »
(« done by hand » in the event), or a login cookie in the copy."""
import time

import pytest

from browser_agents import cli, db, service

NOW = 1_800_000_000.0
YEAR = 365 * 86400

PROFILE_PORT, COPY_PORT = 9301, 9399


def ck(name, value, expires=NOW + YEAR, domain=".facebook.com"):
    return {"name": name, "value": value, "domain": domain, "path": "/", "secure": True, "httpOnly": True, "sameSite": "None",
            "session": False, "expires": expires, "size": 9, "sourceScheme": "Secure", "sourcePort": 443, "priority": "Medium"}


@pytest.fixture
def world(tmpdb, monkeypatch, tmp_path):
    """A running profile and its task's copy, both on a Facebook login wall (no login cookie), fake cookies per port."""
    service._insert(tmpdb, "pro")
    tmpdb.execute("update identities set observed='running', desired='running', cdp_port=? where name='pro'", (PROFILE_PORT,))
    tid = service.add_task(tmpdb, "pro", "poster", ["facebook.com"])
    service._insert(tmpdb, f"pro-t{tid}", f"task #{tid}", "pro")
    tmpdb.execute("update identities set observed='running', desired='running', cdp_port=? where name=?",
                  (COPY_PORT, f"pro-t{tid}"))
    tmpdb.execute("update tasks set worker=? where id=?", (f"pro-t{tid}", tid))
    tmpdb.commit()
    jars = {PROFILE_PORT: [ck("datr", "d0")], COPY_PORT: [ck("datr", "d0")]}   # logged out on both sides: no c_user
    copied, written = [], []

    def copy_back(a, b, sessions):
        copied.append((a, b))
        return 4
    monkeypatch.setattr(service, "_site_cookies", lambda port: jars[port])
    monkeypatch.setattr(service, "_copy_cookies", copy_back)
    monkeypatch.setattr(service, "_set_cookies", lambda port, cookies: written.append((port, [c["name"] for c in cookies])))
    monkeypatch.setattr(service, "learned_login_cookies", lambda: {})
    monkeypatch.setattr(cli.reconciler, "reconcile_once", lambda: None)
    monkeypatch.setattr(service, "close_task_tabs", lambda con, tid: 0)
    return type("W", (), {"con": tmpdb, "tid": tid, "jars": jars, "copied": copied, "written": written})


def sync_events(w):
    return [e["message"] for e in w.con.execute("select message from events where kind='sync' order by id")]


def test_an_automatic_resume_with_no_login_copies_nothing_back(world):
    """#1223: a new command resumes the task automatically (« resumed after login »), nobody signed in, the copy is on
    the login wall: its cookies stay in the profile, logged-out ones do not go back."""
    db.add_event(world.con, world.tid, "status", "login on https://www.facebook.com/login")
    db.add_event(world.con, world.tid, "status", "en_cours resumed after login (login needed on https://www.facebook.com/login)")
    assert service.had_handoff(world.con, world.tid)          # the resume is still read as a hand-off that went on
    assert not service.handoff_login_done(world.con, world.tid)   # ... but no login was done: nothing goes back (#146)
    cli.set_status(world.con, world.tid, "termine", "done")
    assert world.copied == []
    assert not any("copied back" in m for m in sync_events(world))


def test_a_login_done_by_hand_copies_back_without_checking_the_copy(world):
    """« C'est fait » proves the login: the copy's cookies go back even when the copy browser cannot be checked."""
    db.add_event(world.con, world.tid, "status", "login on https://www.facebook.com/login")
    db.add_event(world.con, world.tid, "status", "en_cours Login done by hand on facebook.com (from the take-over page)")
    assert service.handoff_login_done(world.con, world.tid)
    cli.set_status(world.con, world.tid, "termine", "done")
    assert world.copied == [(COPY_PORT, PROFILE_PORT)]
    assert any("copied back" in m for m in sync_events(world))


def test_an_automatic_resume_with_a_login_cookie_in_the_copy_copies_back(world):
    """The copy holds a login cookie (the login happened, without « C'est fait »): its cookies go back."""
    world.jars[COPY_PORT].append(ck("c_user", "u1"))
    db.add_event(world.con, world.tid, "status", "login on https://www.facebook.com/login")
    db.add_event(world.con, world.tid, "status", "en_cours resumed after login (login needed on https://www.facebook.com/login)")
    assert service.handoff_login_done(world.con, world.tid)
    cli.set_status(world.con, world.tid, "termine", "done")
    assert world.copied == [(COPY_PORT, PROFILE_PORT)]


def test_a_skipped_handoff_copies_nothing_back(world):
    db.add_event(world.con, world.tid, "status", "login on https://www.facebook.com/login")
    db.add_event(world.con, world.tid, "status", "en_cours login skipped on facebook.com: the task goes on without this site (from Telegram)")
    assert not service.handoff_login_done(world.con, world.tid)
    cli.set_status(world.con, world.tid, "termine", "done")
    assert world.copied == []