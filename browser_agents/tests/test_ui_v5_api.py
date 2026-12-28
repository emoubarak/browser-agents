"""Server-side task filters, profile appearance persistence, and config.toml wish edits."""
import time
import tomllib

import pytest
from fastapi import HTTPException

from browser_agents import app, db, engines, reconciler, service


def test_tasks_server_side_filters_escaping_and_validation(tmpdb):
    now = time.time()
    service.create_profile(tmpdb, "alpha")
    service.create_profile(tmpdb, "beta")
    t1 = tmpdb.execute(
        "insert into tasks (identity,goal,status,quiet,created_at,updated_at) values ('alpha','Export 100% Stripe_v2 invoice','termine',0,?,?)",
        (now - 300, now - 200),
    ).lastrowid
    t2 = tmpdb.execute(
        "insert into tasks (identity,goal,status,quiet,created_at,updated_at) values ('alpha','[test] quiet check','termine',1,?,?)",
        (now - 200, now - 100),
    ).lastrowid
    t3 = tmpdb.execute(
        "insert into tasks (identity,goal,status,quiet,created_at,updated_at) values ('beta','Read Reddit thread','echec',0,?,?)",
        (now - 100, now - 50),
    ).lastrowid
    tmpdb.commit()

    assert [t["id"] for t in app.tasks(identity="alpha", quiet="0")] == [t1]
    assert [t["id"] for t in app.tasks(identity="alpha")] == [t2, t1]
    assert [t["id"] for t in app.tasks(status="failed")] == [t3]
    assert [t["id"] for t in app.tasks(q="Stripe")] == [t1]
    # Literal % and _ must not act as SQL wildcards
    assert [t["id"] for t in app.tasks(q="%")] == [t1]
    assert [t["id"] for t in app.tasks(q="_v2")] == [t1]
    assert [t["id"] for t in app.tasks(before_id=t3, limit=1)] == [t2]
    assert app.get_task(t1)["goal"] == "Export 100% Stripe_v2 invoice"
    with pytest.raises(HTTPException) as exc:
        app.get_task(999999)
    assert exc.value.status_code == 404
    with pytest.raises(HTTPException) as exc2:
        app.tasks(quiet="invalid")
    assert exc2.value.status_code == 422


def test_profile_appearance_merges_partial_updates_and_resets(tmpdb):
    service.create_profile(tmpdb, "alpha")
    before = app.marks(tmpdb)["profiles"]
    res = app.put_appearance("alpha", app.Appearance(color="mint", mode="photo", mark="code", text="ab"))
    assert res["appearance"] == {"color": "mint", "mode": "photo", "mark": "code", "text": "AB"}
    assert app.marks(tmpdb)["profiles"] != before

    # Partial update must keep existing keys untouched
    res2 = app.put_appearance("alpha", app.Appearance(color="cobalt"))
    assert res2["appearance"] == {"color": "cobalt", "mode": "photo", "mark": "code", "text": "AB"}

    # Empty dict resets everything
    res3 = app.put_appearance("alpha", app.Appearance())
    assert res3["appearance"] == {}

    with pytest.raises(HTTPException) as exc:
        app.put_appearance("alpha", app.Appearance(color="neon-pink"))
    assert exc.value.status_code == 422


def test_config_wish_preserves_comments_subtables_and_recovers_on_bad_toml(tmp_path, monkeypatch):
    cfg_file = tmp_path / "config.toml"
    original = (
        "# Top comment kept forever\n"
        "# Second comment line\n\n"
        "[engine]\n"
        'type = "openai"\n'
        'base_url = "http://127.0.0.1:8080/v1"\n'
        'model = "base-model"\n\n'
        "[use]\n"
        "# Keep my comment inside [use]\n"
        'click = "jev"\n'
        'run = "sonnet"\n\n'
        "[custom.nested]\n"
        'note = "preserve me"\n'
    )
    cfg_file.write_text(original, encoding="utf-8")
    monkeypatch.setenv("BROWSER_AGENTS_CONFIG", str(cfg_file))

    s0 = engines.summary()
    assert s0["engines"]["default"]["removable"] is False

    # Cannot remove [engine] default
    with pytest.raises(engines.ConfigInvalid):
        engines.add_wish(tmp_path, {"remove_engine": "default"})

    engines.add_wish(tmp_path, {
        "use": {"click": "openrouter/google/gemini-2.5-flash", "run": "local"},
        "add_engine": {
            "name": "ollama-local",
            "type": "openai",
            "base_url": "http://127.0.0.1:11434/v1",
            "model": "qwen3-vl:8b",
        },
    })
    assert engines.apply_pending(tmp_path) is True
    assert not engines.wish_path(tmp_path).exists()

    written = cfg_file.read_text(encoding="utf-8")
    assert "# Top comment kept forever" in written
    assert "# Keep my comment inside [use]" in written
    parsed = tomllib.loads(written)
    assert parsed["use"]["click"] == "openrouter/google/gemini-2.5-flash"
    assert parsed["use"]["run"] == "local"
    assert parsed["custom"]["nested"]["note"] == "preserve me"
    assert parsed["engines"]["ollama-local"]["model"] == "qwen3-vl:8b"
    assert engines.summary()["engines"]["ollama-local"]["removable"] is True

    engines.add_wish(tmp_path, {"remove_engine": "ollama-local"})
    assert engines.apply_pending(tmp_path) is True
    parsed2 = tomllib.loads(cfg_file.read_text(encoding="utf-8"))
    assert "ollama-local" not in (parsed2.get("engines") or {})
    assert "# Top comment kept forever" in cfg_file.read_text(encoding="utf-8")

    # Broken config.toml must not leave .applying deadlock behind
    cfg_file.write_text("[use\nbroken toml\n", encoding="utf-8")
    engines.add_wish(tmp_path, {"use": {"click": "jev"}})
    assert engines.apply_pending(tmp_path) is False
    assert not (tmp_path / f"{engines.CONFIG_WISH}.applying").exists()
    assert engines.summary()["error"] != ""

    with pytest.raises(engines.ConfigInvalid):
        engines.add_wish(tmp_path, {"add_engine": {"name": "BAD NAME", "type": "openai", "base_url": "ftp://x", "model": "m"}})


def test_meta_mark_tracks_config_and_reconciler_imports_engines(tmpdb):
    assert hasattr(reconciler, "engines")
    m0 = app.marks(tmpdb)["meta"]
    db.set_meta(tmpdb, "config", {"path": "/x", "use": {"click": "jev"}, "engines": {}, "error": ""})
    assert app.marks(tmpdb)["meta"] != m0
