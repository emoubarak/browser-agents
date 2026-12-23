"""A profile's photo: stored in its row (a rename takes it along, a delete drops it), PNG/JPEG/WebP only, never in
the profiles list itself (bytes cannot go to JSON), served behind the password."""
import base64
import json

import pytest
from fastapi import HTTPException

from browser_agents import app, db, service

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 40
WEBP = b"RIFF\x20\x00\x00\x00WEBPVP8 " + b"\x00" * 40


def test_types_come_from_the_bytes():
    assert service.avatar_type(PNG) == "image/png"
    assert service.avatar_type(b"\xff\xd8\xff\xe0" + b"\x00" * 10) == "image/jpeg"
    assert service.avatar_type(WEBP) == "image/webp"
    for bad in (b"<svg xmlns='http://www.w3.org/2000/svg'><script>alert(1)</script></svg>", b"GIF89a", b"", b"RIFF1234WAVE"):
        assert service.avatar_type(bad) is None


def test_set_list_serve_and_clear(tmpdb):
    service.create_profile(tmpdb, "p")
    at = service.set_avatar(tmpdb, "p", PNG)
    p = next(x for x in service.list_profiles(tmpdb) if x["name"] == "p")
    assert "avatar" not in p and p["avatar_at"] == at
    json.dumps(p)   # the list goes to the page and to Telegram as JSON
    r = app.get_avatar("p")
    assert r.body == PNG and r.media_type == "image/png" and r.headers["x-content-type-options"] == "nosniff"
    assert service.set_avatar(tmpdb, "p", None) is None
    assert next(x for x in service.list_profiles(tmpdb) if x["name"] == "p")["avatar_at"] is None
    with pytest.raises(HTTPException) as e:
        app.get_avatar("p")
    assert e.value.status_code == 404


def test_refused_uploads(tmpdb):
    service.create_profile(tmpdb, "p")
    for bad, word in ((b"<svg/>", "format"), (PNG + b"\x00" * service.AVATAR_MAX, "too large")):
        with pytest.raises(service.Refused, match=word):
            service.set_avatar(tmpdb, "p", bad)
    with pytest.raises(service.Refused, match="unknown"):
        service.set_avatar(tmpdb, "nope", PNG)
    for bad in ("data:image/png;base64,@@@", "data:image/png", "data:image/png;base64,"):   # never a 500
        with pytest.raises(HTTPException) as e:
            app.put_avatar("p", app.Avatar(data=bad))
        assert e.value.status_code == 422, bad
    with pytest.raises(HTTPException) as e:   # what a page sends goes through the same check
        app.put_avatar("p", app.Avatar(data="data:image/svg+xml;base64," + base64.b64encode(b"<svg/>").decode()))
    assert e.value.status_code == 422 and "format" in e.value.detail


def test_the_page_s_data_url_is_stored_as_bytes(tmpdb):
    service.create_profile(tmpdb, "p")
    out = app.put_avatar("p", app.Avatar(data="data:image/webp;base64," + base64.b64encode(WEBP).decode()))
    assert out["avatar_at"] and service.get_avatar(tmpdb, "p") == (WEBP, "image/webp")


def test_a_new_photo_wakes_the_pages(tmpdb):
    service.create_profile(tmpdb, "p")
    before = app.marks(tmpdb)["profiles"]
    service.set_avatar(tmpdb, "p", PNG)
    assert app.marks(tmpdb)["profiles"] != before


def test_a_rename_keeps_the_photo_and_a_delete_drops_it(tmpdb, tmp_path, monkeypatch):
    from browser_agents import reconciler
    monkeypatch.setattr(reconciler, "PROFILES_DIR", tmp_path / "profiles")
    monkeypatch.setattr(reconciler, "SWEEP_FLAG", tmp_path / "sweep.pending")   # a fresh copy has no data/ yet
    service.create_profile(tmpdb, "old")
    service.set_avatar(tmpdb, "old", PNG)
    tmpdb.execute("update identities set desired='stopped', observed='stopped' where name='old'")
    service.rename_profile(tmpdb, "old", "new")
    reconciler._rename(tmpdb, type("D", (), {"remove": lambda *a, **k: None})(), "old", "new")
    assert service.get_avatar(tmpdb, "new") == (PNG, "image/png")
    tmpdb.execute("delete from identities where name='new'")   # what the reconciler does with desired=deleted
    assert service.get_avatar(tmpdb, "new") is None


def test_an_old_db_gets_the_columns(tmp_path, monkeypatch):
    import sqlite3
    path = tmp_path / "old.db"
    c = sqlite3.connect(path)
    c.execute("create table identities (name text primary key, cdp_port integer not null, novnc_port integer not null, "
              "notes text not null default '', created_at real not null)")
    c.commit(); c.close()
    monkeypatch.setenv("BROWSER_AGENTS_DB", str(path))
    have = {r[1] for r in db.connect().execute("pragma table_info(identities)")}
    assert {"avatar", "avatar_at"} <= have
