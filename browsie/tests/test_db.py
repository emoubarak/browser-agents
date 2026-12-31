"""The state DB: an old file migrates in place, and every status is known everywhere it is shown."""
import re
import sqlite3
import time
from pathlib import Path

import pytest

from browsie import db, egress, service

# the labels and filters both interfaces (the page) draw tasks with
PAGE = (Path(__file__).resolve().parents[1] / "browsie" / "static" / "ui.js").read_text()
DOCS = (Path(__file__).resolve().parents[2] / "docs" / "index.html").read_text()


def test_old_db_migrates(tmp_path, monkeypatch):
    path = tmp_path / "state.db"
    old = sqlite3.connect(path)
    old.executescript("""
      create table identities (name text primary key, cdp_port integer not null, novnc_port integer not null,
        notes text not null default '', created_at real not null);
      create table tasks (id integer primary key autoincrement, identity text not null, goal text not null,
        status text not null default 'en_attente', detail text not null default '', result text not null default '',
        created_at real not null, updated_at real not null);
      create table events (id integer primary key autoincrement, task_id integer not null, ts real not null,
        kind text not null, message text not null);
      insert into tasks (identity, goal, created_at, updated_at) values ('p', 'old task', 0, 0);""")
    old.commit()
    old.close()
    monkeypatch.setenv("BROWSIE_DB", str(path))
    con = db.connect()
    cols = {r[1] for r in con.execute("pragma table_info(tasks)")}
    assert {"worker", "shared", "sites"} <= cols
    assert con.execute("select sites from tasks").fetchone()[0] == "[]"


def test_cooldowns_move_to_the_shared_db(tmp_path, monkeypatch):
    monkeypatch.setenv("BROWSIE_DB", str(tmp_path / "a.db"))
    con = db.connect()
    con.execute("insert into cooldowns (domain, until, reason) values ('leboncoin.fr', 9e9, 'old version')")
    con.commit()
    db.connect().close()                      # the next connect moves it
    assert con.execute("select count(*) from cooldowns").fetchone()[0] == 0
    sh = db.shared(readonly=True)
    assert sh.execute("select domain from cooldowns").fetchall()[0][0] == "leboncoin.fr"
    assert sh.execute("select count(*) from site_visits").fetchone()[0] == 0


def test_a_pause_is_seen_by_every_instance(tmp_path, monkeypatch):
    monkeypatch.setenv("BROWSIE_DB", str(tmp_path / "main.db"))
    service.start_cooldown(db.connect(), "https://www.leboncoin.fr/ad/1", "task #1", 30)
    monkeypatch.setenv("BROWSIE_DB", str(tmp_path / "car.db"))   # another instance, same machine
    left, why = service.cooldown_left(db.connect(), "https://m.leboncoin.fr/x")
    assert 29 * 60 < left <= 30 * 60 and "task #1" in why


# Pages that belong to no site: a refusal read there says nothing about any site, and the pause table is machine-wide (#75).
NO_SITE = ["data:text/html,<h1>Access Denied</h1>", "data:text/html,<a href='http://x.com/'>Access Denied</a>", "about:blank",
           "file:///tmp/refused.html", "blob:https://example.org/3f1c8a52", "chrome://version", "javascript:void(0)",
           "ftp://files.example.org/a", "https:///", ""]


@pytest.mark.parametrize("url", NO_SITE)
def test_a_page_with_no_site_never_pauses_one(tmpdb, url):
    service.start_cooldown(tmpdb, url, "test", 120)
    assert service.cooldown_left(tmpdb, "data:text/html,<h1>Autre page locale</h1>") == (0.0, "")
    assert service.cooldown_left(tmpdb, url) == (0.0, "")
    assert db.shared(readonly=True).execute("select count(*) from cooldowns").fetchone()[0] == 0


def test_a_pause_row_an_older_version_wrote_for_a_page_with_no_site_pauses_nothing(tmpdb):
    sh = db.shared()
    sh.execute("insert into cooldowns (domain, until, reason) values ('data', ?, 'test')", (time.time() + 7200,))
    sh.commit()
    sh.close()
    assert service.cooldown_left(tmpdb, "data:text/html,<h1>Autre page locale</h1>") == (0.0, "")
    assert service.cooldown_left(tmpdb, "about:blank") == (0.0, "")


def test_real_addresses_still_pause_their_site_with_or_without_scheme(tmpdb):
    service.start_cooldown(tmpdb, "https://www.leboncoin.fr/ad/1", "a", 30)
    service.start_cooldown(tmpdb, "mouser.fr/x", "b", 30)
    service.start_cooldown(tmpdb, "http://shop.amazon.co.uk/y", "c", 30)
    assert service.cooldown_left(tmpdb, "https://m.leboncoin.fr/")[0] > 0
    assert service.cooldown_left(tmpdb, "https://www.mouser.fr/")[0] > 0
    assert service.cooldown_left(tmpdb, "https://amazon.co.uk/")[0] > 0
    assert service.cooldown_left(tmpdb, "https://ebay.fr/")[0] == 0


@pytest.mark.parametrize("url", NO_SITE)
def test_a_login_wall_on_a_page_with_no_site_teaches_no_site(tmpdb, url):
    egress.learn_login(url, "test")
    assert egress.login_sites() == set()


def test_readonly_shared_without_file(tmp_path, monkeypatch):
    monkeypatch.setenv("BROWSIE_SHARED_DB", str(tmp_path / "none" / "shared.db"))
    assert db.shared(readonly=True).execute("select count(*) from cooldowns").fetchone()[0] == 0


def test_status_sets_are_consistent():
    assert set(db.NEEDS_HUMAN) <= set(db.ACTIVE) <= set(db.STATUSES)
    assert not set(db.DONE) & set(db.ACTIVE) and set(db.DONE) <= set(db.STATUSES)
    assert "a_verifier" in db.ACTIVE and "a_verifier" not in db.NEEDS_HUMAN   # no phone ping: Claude verifies it
    assert service.ACTIVE is db.ACTIVE


def test_every_status_is_shown_by_the_back_office():
    labels = re.search(r"const TASK=\{(.*?)\};", PAGE).group(1)
    order = re.search(r"const ORDER=\[(.*?)\];", PAGE).group(1)
    active = re.search(r'"@active":\[(.*?)\]', PAGE).group(1)
    for s in db.STATUSES:
        assert re.search(rf'["\']?{s}["\']?:', labels), f"no label for {s}"
        assert f'"{s}"' in order, f"{s} missing from ORDER"
    for s in db.ACTIVE:
        assert f'"{s}"' in active, f"{s} missing from the @active filter"
    # the page sorts tasks with the same sets as db.py
    for name, values in (("ACTIVE", db.ACTIVE), ("NEEDS_HUMAN", db.NEEDS_HUMAN)):
        listed = re.findall(r'"([^"]+)"', re.search(rf"export const {name}=\[(.*?)\];", PAGE).group(1))
        assert tuple(listed) == tuple(values), name


def test_every_status_is_documented():
    for s in db.STATUSES:
        assert f"<code>{s}</code>" in DOCS, f"docs/index.html does not mention {s}"


def test_event_kinds_are_drawn():
    for kind in ("decision", "run", "read", "jev"):
        assert re.search(rf"\b{kind}\s*:", re.search(r"const KIND=\{(.*?)\};", PAGE).group(1)), kind


# ---- cookies between a profile and its task copy ---------------------------------------------------------------------

def _ck(name, value, expires=-1, session=None):
    c = {"name": name, "value": value, "domain": ".lacentrale.fr", "path": "/", "expires": expires}
    if session is not None:
        c["session"] = session
    return c


def test_fresh_cookies_add_and_extend_only():
    from browsie.service import fresh_cookies
    src = [_ck("auth", "tok", 2000), _ck("old", "x", 1000), _ck("same", "s", 1500), _ck("sid", "logged", session=True)]
    dst = [_ck("old", "y", 1500), _ck("same", "s", 1500), _ck("sid", "anon", session=True), _ck("mine", "m", 9999)]
    back = {c["name"] for c in fresh_cookies(src, dst, sessions=False)}
    assert back == {"auth"}                               # never a session cookie, never an earlier expiry
    forward = {c["name"]: c for c in fresh_cookies(src, dst, sessions=True)}
    assert set(forward) == {"auth", "sid"} and "expires" not in forward["sid"]   # the profile's login session reaches the copy
    assert fresh_cookies(src, src, sessions=True) == []   # nothing new: nothing written


def test_rename_profile_moves_every_reference(tmpdb, tmp_path, monkeypatch):
    from browsie import reconciler
    monkeypatch.setattr(reconciler, "PROFILES_DIR", tmp_path / "profiles")
    monkeypatch.setattr(reconciler, "SWEEP_FLAG", tmp_path / "sweep.pending")   # no data/ in a fresh copy
    (tmp_path / "profiles" / "old").mkdir(parents=True)
    service.create_profile(tmpdb, "old")
    service.create_profile(tmpdb, "taken")
    tmpdb.execute("insert into tasks (identity, goal, status, created_at, updated_at) values ('old','g','termine',0,0)")
    tmpdb.commit()
    for bad in ("Bad Name", "taken", "old"):
        try:
            service.rename_profile(tmpdb, "old", bad)
            assert False, bad
        except service.Refused:
            pass
    tmpdb.execute("update identities set desired='stopped', observed='stopped' where name='old'")
    service.rename_profile(tmpdb, "old", "new")
    drv = type("D", (), {"remove": lambda *a, **k: None})()
    reconciler._rename(tmpdb, drv, "old", "new")
    assert tmpdb.execute("select identity from tasks").fetchone()[0] == "new"
    assert tmpdb.execute("select name, rename_to from identities where name='new'").fetchone()[1] == ""
    assert not tmpdb.execute("select 1 from identities where name='old'").fetchone()
    assert (tmp_path / "profiles" / "new").is_dir() and not (tmp_path / "profiles" / "old").exists()
    assert service.now_called(tmpdb, "old") == "new"   # the scripts that knew it by its old name still find it
