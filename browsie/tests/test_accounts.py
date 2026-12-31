"""Which cookies mean « logged in »: the curated list, the generic names, and the ones learned at a login hand-off."""
import json
import time

from browsie import db, human, service


def ck(name, domain, *, http=True, days=390.0, session=False):
    return {"name": name, "domain": domain, "httpOnly": http, "session": session,
            "expires": -1 if session else time.time() + days * 86400}


def test_generic_names_only_for_unlisted_sites():
    learned = {}
    assert service.is_login_cookie("leboncoin.fr", "__Secure-Login", learned)
    assert service.is_login_cookie("exemple.fr", "__Secure-Login-Lax", learned)
    assert service.is_login_cookie("exemple.fr", "remember-me", learned)
    # what a substring match caught on real profiles: anonymous cookies
    for name in ("analytics_session_id", "axeptio_authorized_vendors", "logged_in_currency_v2", "csrftoken", "msToken"):
        assert not service.is_login_cookie("exemple.fr", name, learned), name
    # a listed site trusts only its own cookie: a generic name there means nothing
    assert not service.is_login_cookie("fiverr.com", "remember-me", learned)
    # a learned site too
    assert service.is_login_cookie("exemple.fr", "sid_x", {"exemple.fr": {"sid_x"}})
    assert not service.is_login_cookie("exemple.fr", "remember-me", {"exemple.fr": {"sid_x"}})


def test_account_status_lost_for_learned_sites():
    s = service.account_status(["exemple.fr", "autre.fr"], [], {"exemple.fr": {"sid_x"}})
    assert s == [{"site": "exemple.fr", "state": "lost"}, {"site": "autre.fr", "state": "unchecked"}]


def test_login_cookie_learned_after_handoff(tmpdb, monkeypatch):
    service.create_profile(tmpdb, "p")
    tid = service.add_task(tmpdb, "p", "publier une annonce", quiet=True)
    jar = [ck("visitor", ".exemple.fr"), ck("FPID", ".exemple.fr")]
    monkeypatch.setattr(service, "_site_cookies", lambda port: list(jar))
    tmpdb.execute("update identities set observed='running' where name='p'")
    service.snapshot_login(tmpdb, tid, 1, ["https://auth.exemple.fr/login", "https://www.exemple.fr/deposer"])
    assert service.learn_login_cookies(tmpdb, tid) is None   # nobody signed in yet: the snapshot stays
    jar += [ck("sess", ".exemple.fr"),                        # the login cookie
            ck("ui_pref", ".exemple.fr", http=False),         # readable by scripts: a preference
            ck("tmp", ".exemple.fr", days=0.5),               # an access token renewed from the real one
            ck("cf_clearance", ".exemple.fr"),                # an anti-bot clearance
            ck("other", ".ailleurs.fr")]                      # another site
    assert service.learn_login_cookies(tmpdb, tid) == "login cookie learned: exemple.fr: sess"
    assert service.learned_login_cookies() == {"exemple.fr": {"sess"}}
    assert not tmpdb.execute("select 1 from login_snapshots").fetchone()
    # a listed site is never snapshotted: its cookie is already known
    service.snapshot_login(tmpdb, tid, 1, ["https://www.leboncoin.fr/compte"])
    assert not tmpdb.execute("select 1 from login_snapshots").fetchone()


def test_learned_cookies_survive_an_old_shared_db(tmp_path, monkeypatch):
    import sqlite3
    path = tmp_path / "old.db"
    sqlite3.connect(path).execute("create table cooldowns (domain text)").connection.commit()
    monkeypatch.setenv("BROWSIE_SHARED_DB", str(path))
    assert service.learned_login_cookies() == {}


def test_watch_bell(tmpdb):
    service.create_profile(tmpdb, "p")
    assert service.set_watch(tmpdb, "p", "www.leboncoin.fr", True) == ["leboncoin.fr"]
    tmpdb.execute("""update identities set sites='["leboncoin.fr","x.com"]' where name='p'""")
    st = {a["site"]: a["watch"] for a in next(p for p in service.list_profiles(tmpdb) if p["name"] == "p")["account_status"]}
    assert st == {"leboncoin.fr": True, "x.com": False}
    assert service.set_watch(tmpdb, "p", "leboncoin.fr", False) == []


def test_logout_alert_once_after_two_misses(monkeypatch):
    from browsie import reconciler
    monkeypatch.setattr(reconciler, "_missing", {})
    w = reconciler.watch_logouts
    assert w("p", ["a.fr"], ["a.fr"], ["a.fr"]) == []        # logged in
    assert w("p", ["a.fr"], [], ["a.fr"]) == []              # one miss: maybe a cookie being rotated
    assert w("p", [], ["a.fr"], ["a.fr"]) == []              # back: the count restarts
    assert w("p", ["a.fr"], [], ["a.fr"]) == []
    assert w("p", [], [], ["a.fr"]) == ["a.fr"]              # second miss in a row: the phone is told
    assert w("p", [], [], ["a.fr"]) == []                    # once
    assert w("p", [], [], ["b.fr"]) == []                    # never logged in since watching: nothing to report


def test_logout_makes_a_reconnect_task_closed_when_back(tmpdb, monkeypatch, tmp_path):
    from browsie import cli, reconciler
    monkeypatch.setattr(service, "TABS_DIR", tmp_path / "tabs")
    sent = []
    monkeypatch.setattr(cli, "_notify_status", lambda con, tid, status, detail: sent.append((tid, status)))

    class FakeCDP:
        def __init__(self, port): pass
        def call(self, method, **kw): return {"targetId": "T1"}
        def close(self): pass
    monkeypatch.setattr("browsie.cdp.CDP", FakeCDP)
    monkeypatch.setattr(service, "close_task_tabs", lambda con, tid: 0)
    service.create_profile(tmpdb, "p")
    tid = reconciler.reconnect_task(tmpdb, "p", "leboncoin.fr", 1)
    t = tmpdb.execute("select * from tasks where id=?", (tid,)).fetchone()
    assert (t["status"], t["shared"], t["goal"]) == ("login", 1, "Log back in to leboncoin.fr")
    assert t["detail"].startswith("on https://leboncoin.fr/")   # the site the phone page and « Skip » read
    assert sent == [(tid, "login")]
    assert json.loads((tmp_path / "tabs" / "p.json").read_text()) == {"T1": tid}   # the tab the phone page shows
    assert reconciler.reconnect_task(tmpdb, "p", "leboncoin.fr", 1) is None      # one at a time
    reconciler.close_reconnects(tmpdb, "p", ["x.com"])
    assert tmpdb.execute("select status from tasks where id=?", (tid,)).fetchone()[0] == "login"
    reconciler.close_reconnects(tmpdb, "p", ["leboncoin.fr"])
    assert tmpdb.execute("select status from tasks where id=?", (tid,)).fetchone()[0] == "termine"


def test_close_reconnects_leaves_a_task_with_a_pending_wish(tmpdb, monkeypatch):
    """A stop request waiting on the host wins: watching must not end the task as done in the meantime."""
    from browsie import db as _db, reconciler
    monkeypatch.setattr(service, "close_task_tabs", lambda con, tid: 0)
    service.create_profile(tmpdb, "p")
    tid = service.add_task(tmpdb, "p", "Log back in to a.fr", shared=True)
    _db.add_event(tmpdb, tid, "watch", "a.fr")
    tmpdb.execute("update tasks set status='login', wish='stop' where id=?", (tid,))
    tmpdb.commit()
    assert reconciler.open_reconnect(tmpdb, "p", "a.fr") is None   # a pending stop is not an open reconnect
    reconciler.close_reconnects(tmpdb, "p", ["a.fr"])
    assert tuple(tmpdb.execute("select status, wish from tasks where id=?", (tid,)).fetchone()) == ("login", "stop")


def test_reconnect_ignored_is_closed_after_grace(tmpdb, monkeypatch):
    from browsie import db as _db, reconciler
    monkeypatch.setattr(service, "close_task_tabs", lambda con, tid: 0)
    service.create_profile(tmpdb, "p")
    tid = service.add_task(tmpdb, "p", "Log back in to a.fr", shared=True)
    _db.add_event(tmpdb, tid, "watch", "a.fr")
    tmpdb.execute("update tasks set status='en_cours', updated_at=? where id=?", (time.time() - 10, tid))
    reconciler.close_reconnects(tmpdb, "p", [])
    assert tmpdb.execute("select status from tasks where id=?", (tid,)).fetchone()[0] == "en_cours"
    tmpdb.execute("update tasks set updated_at=? where id=?", (time.time() - 400, tid))
    reconciler.close_reconnects(tmpdb, "p", [])
    assert tmpdb.execute("select status from tasks where id=?", (tid,)).fetchone()[0] == "annulee"


def test_a_reconnect_whose_cookie_was_already_there_waits_for_the_human(tmpdb, monkeypatch):
    """#2460: the profile woke up with the cookie of a login the page said expired; the task closed itself in 28 s."""
    from browsie import db as _db, reconciler
    monkeypatch.setattr(service, "close_task_tabs", lambda con, tid: 0)
    service.create_profile(tmpdb, "p")

    def ask(site):
        tid = service.add_task(tmpdb, "p", f"Log back in to {site}", shared=True)
        _db.add_event(tmpdb, tid, "watch", site)
        tmpdb.execute("update tasks set status='login' where id=?", (tid,))
        tmpdb.commit()
        return tid
    status = lambda tid: tmpdb.execute("select status from tasks where id=?", (tid,)).fetchone()[0]
    a = ask("a.fr")
    old, recent = ([], time.time() - 9999), ([], time.time())
    reconciler.close_reconnects(tmpdb, "p", ["a.fr"], old)        # read days ago, then found on waking: no proof
    reconciler.close_reconnects(tmpdb, "p", ["a.fr"], recent)
    assert status(a) == "login"
    tmpdb.execute("update tasks set status='en_cours' where id=?", (a,))   # « Done »
    reconciler.close_reconnects(tmpdb, "p", ["a.fr"], recent)
    assert status(a) == "termine"
    b = ask("b.fr")
    reconciler.close_reconnects(tmpdb, "p", [], old)              # really logged out, then back
    reconciler.close_reconnects(tmpdb, "p", ["b.fr"], recent)
    assert status(b) == "termine"


def test_a_site_learned_after_the_last_read_is_not_called_logged_out(tmpdb, monkeypatch):
    service.create_profile(tmpdb, "p")
    service.set_accounts(tmpdb, "p", ["exemple.fr"])
    monkeypatch.setattr(service, "learned_login_cookies", lambda: {"exemple.fr": {"sid"}})
    monkeypatch.setattr(service, "login_cookies_learned_at", lambda: {"exemple.fr": 1000.0})
    service.note_signed(tmpdb, "p", ["exemple.fr"])   # signed in there once
    state = lambda: [p for p in service.list_profiles(tmpdb) if p["name"] == "p"][0]["account_status"][0]["state"]
    for read_at, want in ((None, "unchecked"), (500, "unchecked"), (2000, "lost")):
        tmpdb.execute("update identities set sites_at=? where name='p'", (read_at,))
        tmpdb.commit()
        assert state() == want, read_at


def test_signed_in_by_their_word_until_a_page_asks_again(tmpdb, monkeypatch):
    """Karim, 31/12/2026: signed in by hand, « I'm signed in » pressed, and the account said « Not checked »: he signed in twice."""
    monkeypatch.setattr(service, "learned_login_cookies", dict)
    service.create_profile(tmpdb, "p")
    tid = service.add_task(tmpdb, "p", "Sign in to exemple.fr", ["exemple.fr"], quiet=True)
    tmpdb.execute("update tasks set status='login', shared=1, detail='login needed on https://exemple.fr/' where id=?", (tid,))
    tmpdb.commit()
    monkeypatch.setattr(human, "_give_back", lambda tid: None)
    state = lambda: [p for p in service.list_profiles(tmpdb) if p["name"] == "p"][0]["account_status"][0]["state"]
    human.step_done(tmpdb, tid, "the back-office")
    assert state() == "said"
    service.note_signed(tmpdb, "p", ["autre.fr"])   # what the host sees later keeps it
    assert state() == "said"
    service.asks_again(tmpdb, "p", "exemple.fr")
    assert state() == "unchecked"
