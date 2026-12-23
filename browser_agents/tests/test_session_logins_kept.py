"""A login that only a session cookie holds survives the browser's restart (#45, #66): the reconciler gives such cookies an
expiry, so Chrome writes them into the profile folder (already the persistent volume), and `profile stop` does it a last
time before the browser goes. Recreating `recherche` (a new image, a new timezone) used to log Reddit and X out."""
import json
import time
from types import SimpleNamespace

import pytest

from browser_agents import cli, db, doctor, orphans, reconciler, service

NOW = 1_800_000_000.0
YEAR = service.KEEP_SESSION_DAYS * 86400


def ck(name, domain, session=True, expires=-1, **more):
    return {"name": name, "value": "secret-" + name, "domain": domain, "path": "/", "secure": True, "httpOnly": True,
            "sameSite": "Lax", "session": session, "expires": expires, "size": 9, "sourceScheme": "Secure", "sourcePort": 443,
            "priority": "Medium", **more}


JAR = [
    ck("reddit_session", ".reddit.com"), ck("loid", ".reddit.com"), ck("csrf_token", "www.reddit.com"),   # logged in, session only
    ck("auth_token", ".x.com"), ck("ct0", ".x.com"), ck("guest_id", ".x.com", session=False, expires=NOW + 9e6),
    ck("user_session", "github.com", session=False, expires=NOW + 9e6), ck("_gh_sess", "github.com"),     # persistent login
    ck("_ga_session", ".example.org"),                                                                    # not a login site
    ck("sessionid", ".instagram.com", session=False, expires=NOW + 9e6),
]


def test_every_session_cookie_of_a_site_held_by_a_session_login_gets_an_expiry():
    keep = service.session_cookies_to_keep(JAR, {}, NOW)
    assert sorted((c["domain"], c["name"]) for c in keep) == [(".reddit.com", "loid"), (".reddit.com", "reddit_session"),
                                                              (".x.com", "auth_token"), (".x.com", "ct0"),
                                                              ("www.reddit.com", "csrf_token")]
    assert {c["expires"] for c in keep} == {NOW + YEAR}
    assert all("session" not in c and "size" not in c for c in keep)         # only what Storage.setCookies takes
    assert all(c["value"] == "secret-" + c["name"] and c["sourcePort"] == 443 and c["httpOnly"] for c in keep)


def test_a_site_that_already_survives_a_restart_is_left_alone():
    """github.com's login cookie expires: its other session cookies behave as they always did; nothing is rewritten."""
    keep = service.session_cookies_to_keep(JAR, {}, NOW)
    assert not [c for c in keep if c["domain"] in ("github.com", ".example.org", ".instagram.com")]
    assert service.session_cookies_to_keep([c for c in JAR if c["domain"] in ("github.com", ".instagram.com")], {}, NOW) == []


def test_a_learned_login_cookie_counts_too():
    jar = [ck("remember-me", "www.malt.fr"), ck("other", "www.malt.fr"), ck("analytics_session_id", "www.shop.test")]
    assert [c["name"] for c in service.session_cookies_to_keep(jar, {}, NOW)] == ["remember-me", "other"]
    learned = {"shop.test": {"analytics_session_id"}}
    assert {c["name"] for c in service.session_cookies_to_keep(jar, learned, NOW)} == {"remember-me", "other", "analytics_session_id"}


def test_a_cookie_without_the_session_flag_but_no_expiry_is_a_session_cookie():
    jar = [ck("auth_token", ".x.com", session=False, expires=0)]
    assert [c["name"] for c in service.session_cookies_to_keep(jar, {}, NOW)] == ["auth_token"]


def test_keep_sets_them_once_and_says_which_sites(monkeypatch):
    sent = []
    monkeypatch.setattr(service, "_site_cookies", lambda port: list(JAR))
    monkeypatch.setattr(service, "_set_cookies", lambda port, cookies: sent.append((port, cookies)))
    monkeypatch.setattr(service, "learned_login_cookies", lambda: {})
    assert service.keep_session_logins(9317, now=NOW) == ["reddit.com", "x.com"]
    assert len(sent) == 1 and sent[0][0] == 9317 and len(sent[0][1]) == 5
    # once Chrome reports them with their expiry there is nothing left to do: no write, nothing said
    done = [dict(c, session=False, expires=NOW + YEAR) for c in JAR if c["domain"] != "github.com"]
    monkeypatch.setattr(service, "_site_cookies", lambda port: done)
    sent.clear()
    assert service.keep_session_logins(9317, now=NOW) == [] and not sent


def test_session_logins_is_empty_once_they_are_kept(monkeypatch):
    monkeypatch.setattr(service, "learned_login_cookies", lambda: {})
    monkeypatch.setattr(service, "_site_cookies", lambda port: list(JAR))
    assert orphans.session_logins(9317) == ["reddit.com", "x.com"]
    monkeypatch.setattr(service, "_site_cookies", lambda port: [dict(c, session=False, expires=NOW + YEAR) for c in JAR])
    assert orphans.session_logins(9317) == []


def test_a_cookie_chrome_refuses_does_not_spoil_the_others(monkeypatch):
    calls = []

    class Fake:
        def __init__(self, port):
            pass

        def call(self, method, **params):
            calls.append([c["name"] for c in params["cookies"]])
            if any(c["name"] == "bad" for c in params["cookies"]):
                raise OSError("Storage.setCookies: Invalid cookie fields")
            return {}

        def close(self):
            pass
    monkeypatch.setattr("browser_agents.cdp.CDP", Fake)
    REAL_SET_COOKIES(9317, [{"name": "a"}, {"name": "bad"}, {"name": "c"}])
    assert calls == [["a", "bad", "c"], ["a"], ["bad"], ["c"]]


REAL_SET_COOKIES = service._set_cookies   # conftest replaces it for every test: this is the real one


# ---- profile stop: the last look before the browser goes ---------------------------------------------------------

@pytest.fixture
def profile(tmpdb, tmp_path, monkeypatch):
    monkeypatch.setattr(service, "PROFILES_DIR", tmp_path / "profiles")
    monkeypatch.setattr(service, "_slot_free", lambda port: True)
    service._insert(tmpdb, "recherche")
    tmpdb.execute("update identities set observed='running', desired='running' where name='recherche'")
    tmpdb.commit()
    return tmpdb


def test_stop_puts_the_logins_on_disk_before_it_asks_for_the_stop(profile, monkeypatch):
    seen = []

    def keep(port):
        seen.append((port, profile.execute("select desired from identities where name='recherche'").fetchone()[0]))
        return ["reddit.com", "x.com"]
    monkeypatch.setattr(service, "keep_session_logins", keep)
    out = service.stop_profile(profile, "recherche")
    port = profile.execute("select cdp_port from identities where name='recherche'").fetchone()[0]
    assert out == {"kept": ["reddit.com", "x.com"], "error": None} and seen == [(port, "running")]   # before: still running
    assert profile.execute("select desired from identities where name='recherche'").fetchone()[0] == "stopped"


def test_a_browser_that_does_not_answer_never_holds_the_stop_back(profile, monkeypatch):
    def boom(port):
        raise OSError("CDP handshake failed")
    monkeypatch.setattr(service, "keep_session_logins", boom)
    out = service.stop_profile(profile, "recherche")
    assert out["kept"] == [] and "CDP handshake failed" in out["error"]
    assert profile.execute("select desired from identities where name='recherche'").fetchone()[0] == "stopped"


def test_a_stopped_profile_or_a_task_copy_is_not_looked_at(profile, monkeypatch):
    monkeypatch.setattr(service, "keep_session_logins", lambda port: pytest.fail("no browser to read here"))
    profile.execute("update identities set observed='stopped' where name='recherche'")
    profile.commit()
    assert service.stop_profile(profile, "recherche") == {"kept": [], "error": None}
    service._insert(profile, "recherche-t5", parent="recherche")
    profile.execute("update identities set observed='running' where name='recherche-t5'")
    profile.commit()
    assert service.stop_profile(profile, "recherche-t5")["kept"] == []


def test_a_profile_with_a_task_is_still_refused_and_nothing_is_touched(profile, monkeypatch):
    monkeypatch.setattr(service, "keep_session_logins", lambda port: pytest.fail("refused before any browser is read"))
    tid = service.add_task(profile, "recherche", "lire", ["example.com"])
    profile.execute("update tasks set status='en_cours' where id=?", (tid,))
    profile.commit()
    with pytest.raises(service.Refused):
        service.stop_profile(profile, "recherche")


def test_the_cli_says_what_it_put_on_disk_and_what_it_could_not_check(profile, monkeypatch, capsys):
    monkeypatch.setattr(cli.reconciler, "reconcile_once", lambda: None)
    monkeypatch.setattr(service, "keep_session_logins", lambda port: ["reddit.com"])
    cli.cmd_profile(SimpleNamespace(action="stop", name="recherche"))
    out = capsys.readouterr()
    assert "mises sur disque avant l'arrêt : reddit.com" in out.out and "stop: done" in out.out and not out.err
    profile.execute("update identities set observed='running', desired='running' where name='recherche'")
    profile.commit()
    monkeypatch.setattr(service, "keep_session_logins", lambda port: (_ for _ in ()).throw(OSError("closed")))
    cli.cmd_profile(SimpleNamespace(action="stop", name="recherche"))
    out = capsys.readouterr()
    assert "stop: done" in out.out and "cookies de session non vérifiés" in out.err and "closed" in out.err


# ---- the reconciler's minute -----------------------------------------------------------------------------------

def test_the_reconciler_keeps_the_logins_of_every_running_profile_each_minute(profile, monkeypatch, capsys):
    service._insert(profile, "pro")
    profile.execute("update identities set observed='running' where name='pro'")
    service._insert(profile, "recherche-t5", parent="recherche")
    profile.execute("update identities set observed='running' where name='recherche-t5'")
    profile.commit()
    monkeypatch.setattr(reconciler, "logged_in_sites", lambda port: [])
    asked = []

    def keep(port):
        asked.append(port)
        if port == ports["pro"]:
            raise OSError("busy")
        return ["reddit.com", "x.com"]
    ports = {r["name"]: r["cdp_port"] for r in profile.execute("select name, cdp_port from identities")}
    monkeypatch.setattr(service, "keep_session_logins", keep)
    reconciler.refresh_sites()
    assert sorted(asked) == sorted([ports["recherche"], ports["pro"]])   # profiles, never a task's copy
    said = capsys.readouterr().out
    assert "keep: recherche" in said and "reddit.com, x.com" in said and "keep: pro not done" in said
    assert "secret" not in said


# ---- doctor: before a recreation -------------------------------------------------------------------------------

def _wrong(monkeypatch, tmpdb, observed="running", sites=("reddit.com", "x.com")):
    from browser_agents import runtime
    monkeypatch.setattr(runtime, "exit_tz_state", lambda: {})
    monkeypatch.setattr(runtime, "worker_tz", lambda proxied=False: "America/New_York")
    monkeypatch.setattr(doctor, "container_zones", lambda: {"recherche": "Europe/Paris"})
    service._insert(tmpdb, "recherche")
    tmpdb.execute("update identities set observed=? where name='recherche'", (observed,))
    tmpdb.commit()
    monkeypatch.setattr(orphans, "session_logins", lambda port: list(sites))
    doctor.RESULTS.clear()
    doctor.check_timezone()
    return doctor.RESULTS[-1]


def test_doctor_names_the_logins_a_recreation_would_cut(tmpdb, monkeypatch, tmp_path):
    monkeypatch.setattr(service, "PROFILES_DIR", tmp_path / "profiles")
    monkeypatch.setattr(service, "_slot_free", lambda port: True)
    level, what, hint = _wrong(monkeypatch, tmpdb)
    assert level == "WARN" and "recherche (Europe/Paris, wanted America/New_York)" in what
    assert "recherche: login(s) held by a session cookie only" in what and "reddit.com, x.com" in what
    assert "within a minute" in hint and "bin/admin profile stop NAME" in hint and "en_cours" in hint


def test_doctor_says_a_recreation_cuts_nothing_once_they_are_on_disk(tmpdb, monkeypatch, tmp_path):
    monkeypatch.setattr(service, "PROFILES_DIR", tmp_path / "profiles")
    monkeypatch.setattr(service, "_slot_free", lambda port: True)
    level, what, hint = _wrong(monkeypatch, tmpdb, sites=())
    assert "session cookie" not in what and "recreating does not log you out of Reddit, X" in hint


def test_doctor_does_not_claim_what_it_could_not_read(tmpdb, monkeypatch, tmp_path):
    monkeypatch.setattr(service, "PROFILES_DIR", tmp_path / "profiles")
    monkeypatch.setattr(service, "_slot_free", lambda port: True)
    level, what, hint = _wrong(monkeypatch, tmpdb, observed="stopped", sites=())
    assert "session cookies not checked" in what and "recreating does not log you out" not in hint
