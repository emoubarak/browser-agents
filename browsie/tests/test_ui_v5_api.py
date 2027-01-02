"""Server-side task filters, profile appearance persistence, and config.toml wish edits."""
import json
import time
import tomllib

import pytest
from fastapi import HTTPException

from browsie import app, db, engines, reconciler, service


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
    monkeypatch.setenv("BROWSIE_CONFIG", str(cfg_file))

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
    m1 = app.marks(tmpdb)["meta"]
    db.set_meta(tmpdb, "harnesses", [{"id": "opencode", "label": "OpenCode", "providers": []}])
    assert app.marks(tmpdb)["meta"] != m1


def test_harness_engine_config_roundtrip_and_launcher_execution(tmp_path, monkeypatch):
    from browsie import launcher

    cfg_file = tmp_path / "config.toml"
    cfg_file.write_text("# browsie config\n", encoding="utf-8")
    monkeypatch.setenv("BROWSIE_CONFIG", str(cfg_file))

    engines.add_wish(tmp_path, {
        "add_engine": {
            "name": "muse-ember",
            "type": "harness",
            "harness": "opencode",
            "provider": "opencode-go",
            "model": "muse-ember-1.1",
            "label": "Muse Ember 1.1",
        },
        "use": {"run": "muse-ember"},
    })
    engines.add_wish(tmp_path, {
        "add_engine": {
            "name": "opus-high",
            "type": "harness",
            "harness": "claude",
            "provider": "anthropic",
            "model": "claude-opus-5-5",
            "effort": "high",
            "label": "Claude Opus 5.5 High",
        },
    })
    engines.add_wish(tmp_path, {
        "add_engine": {
            "name": "pi-router",
            "type": "harness",
            "harness": "pi",
            "provider": "openrouter",
            "model": "deepseek/deepseek-v4.1-flash",
            "label": "Pi DeepSeek",
        },
    })
    assert engines.apply_pending(tmp_path) is True

    s = engines.summary()
    assert s["engines"]["muse-ember"] == {
        "type": "harness",
        "harness": "opencode",
        "provider": "opencode-go",
        "model": "muse-ember-1.1",
        "label": "Muse Ember 1.1",
        "effort": "",
        "removable": True,
    }
    assert s["use"]["run"] == "muse-ember"

    own = launcher.own_engines()
    assert own["muse-ember"]["harness"] == "opencode"
    assert own["muse-ember"]["opencode"] == "opencode-go/muse-ember-1.1"
    assert own["muse-ember"]["custom"] is True
    assert launcher.engine_args("muse-ember") == (["-m", "opencode-go/muse-ember-1.1"], {})
    assert launcher.engine_args("opus-high") == (["--model", "claude-opus-5-5", "--effort", "high"], {})
    assert launcher.engine_args("pi-router") == (["--model", "openrouter/deepseek/deepseek-v4.1-flash"], {})

    # Dynamic opencode-go key also resolves directly
    dyn = launcher.dynamic_engine_entry("opencode-go/muse-ember-1.1")
    assert dyn is not None and dyn["harness"] == "opencode" and dyn["opencode"] == "opencode-go/muse-ember-1.1"

    # Invalid harness or missing provider rejected
    with pytest.raises(engines.ConfigInvalid):
        engines.add_wish(tmp_path, {"add_engine": {"name": "bad1", "type": "harness", "harness": "unknown", "model": "x"}})
    with pytest.raises(engines.ConfigInvalid):
        engines.add_wish(tmp_path, {"add_engine": {"name": "bad2", "type": "harness", "harness": "opencode", "model": "muse-ember-1.1"}})


def test_harness_catalog_parses_providers_and_respects_local_only(tmp_path, monkeypatch, tmpdb):
    from browsie import launcher

    monkeypatch.setattr(launcher, "DATA", tmp_path)
    monkeypatch.setattr(launcher, "openrouter_models", lambda refresh=False: {"deepseek/v4": {"label": "DeepSeek V4"}})
    monkeypatch.setattr(launcher, "local_models", lambda: {"qwen-local": {"label": "Qwen Local"}})
    monkeypatch.setattr(launcher.shutil, "which", lambda b: f"/usr/bin/{b}")

    def fake_probe(cmd, timeout=12):
        exe = str(cmd[0])
        if "opencode" in exe:
            return "opencode-go/muse-ember-1.1\nopencode/kimi-free\nlocal/local-model\n"
        if "agy" in exe:
            return "Fetching available models...\ngemini-4-neon-high\tGemini Neon (High)\nclaude-opus-5-5-high\tClaude Opus 5.5 (High)\n"
        if "pi" in exe:
            return "provider model context\nllama-swap local-model 128K\nopenrouter deepseek/v4 128K\n"
        return ""

    monkeypatch.setattr(launcher, "_probe_cli_models", fake_probe)
    launcher._catalog_cache.clear()

    cat = launcher.harness_catalog(refresh=True)
    by_id = {h["id"]: h for h in cat}
    assert set(["opencode", "claude", "agy", "pi", "openai", "command"]).issubset(by_id)
    oc_provs = {p["id"]: p for p in by_id["opencode"]["providers"]}
    assert oc_provs["opencode-go"]["label"] == "OpenCode Go"
    assert oc_provs["opencode-go"]["models"] == [{"id": "muse-ember-1.1", "label": "Muse Ember 1.1"}]
    assert "openrouter" in oc_provs and "local" in oc_provs

    agy_provs = {p["id"]: p for p in by_id["agy"]["providers"]}
    assert "google" in agy_provs and "anthropic" in agy_provs

    pi_provs = {p["id"]: p for p in by_id["pi"]["providers"]}
    assert "llama-swap" in pi_provs and "openrouter" in pi_provs

    # Stored meta serves /api/harnesses
    db.set_meta(tmpdb, "harnesses", cat)
    assert app.harnesses() == cat

    # Local-only mode hides cloud harnesses and cloud providers
    monkeypatch.setenv("LOCAL_ONLY", "1")
    launcher._catalog_cache.clear()
    loc_cat = {h["id"]: h for h in launcher.harness_catalog(refresh=True)}
    assert "claude" not in loc_cat and "agy" not in loc_cat
    assert [p["id"] for p in loc_cat["opencode"]["providers"]] == ["local"]
    assert [p["id"] for p in loc_cat["pi"]["providers"]] == ["llama-swap"]


def test_legacy_rename_lists_include_browser_agents():
    from browsie import doctor, telegram
    assert "browser-agents" in doctor.LEGACY_DATA
    assert telegram.OLD_NAMES.get("browser-agents") == "browsie"


def test_opencode_models_includes_opencode_go(monkeypatch, tmp_path):
    from browsie import launcher

    class _P:
        returncode = 0
        stdout = "opencode/gpt-6-luna\nopencode-go/muse-ember-1.1\nopenrouter/deepseek/x\n"

    monkeypatch.setattr(launcher, "run_group", lambda *a, **k: _P())
    monkeypatch.setattr(launcher, "opencode_bin", lambda: "opencode")
    monkeypatch.setattr(launcher, "DATA", tmp_path)
    launcher._catalog_cache.clear()
    got = launcher.opencode_models(refresh=True)
    assert "opencode/gpt-6-luna" in got
    assert "opencode-go/muse-ember-1.1" in got
    assert "openrouter/deepseek/x" not in got


def test_hide_and_restore_builtin_engines_and_clear_dangling_use(tmp_path, monkeypatch):
    from browsie import app, db, engines, launcher

    cfg_file = tmp_path / "config.toml"
    cfg_file.write_text('# Header comment\n\n[use]\nclick = "jev"\nrun = "luna"\n', encoding="utf-8")
    monkeypatch.setenv("BROWSIE_CONFIG", str(cfg_file))

    # Hide built-in `luna` (currently default run) and `sonnet` (should also hide `sonnet-moi`)
    engines.add_wish(tmp_path, {"hide_engine": "luna"})
    engines.add_wish(tmp_path, {"hide_engine": "sonnet"})
    assert engines.apply_pending(tmp_path) is True

    text = cfg_file.read_text(encoding="utf-8")
    assert "# Header comment" in text
    parsed = tomllib.loads(text)
    assert parsed["hidden_engines"] == ["luna", "sonnet"]
    assert "run" not in parsed["use"]   # dangling default cleaned automatically

    offered = launcher.engines()
    assert "luna" not in offered
    assert "sonnet" not in offered
    assert "sonnet-moi" not in offered
    assert "haiku" in offered
    # Historical tasks that ran on hidden built-in still resolve via engine_entry()
    assert launcher.engine_entry("luna") is not None
    assert launcher.engine_entry("sonnet") is not None

    # API config endpoint returns hidden_details with friendly labels, and accepts clearing [use] click = null
    db_path = tmp_path / "state.db"
    monkeypatch.setenv("BROWSIE_DB", str(db_path))
    monkeypatch.setattr(app, "DATA", tmp_path)
    con = db.connect()
    try:
        db.set_meta(con, "config", engines.summary())
    finally:
        con.close()

    got_cfg = app.get_config()
    assert got_cfg["hidden"] == ["luna", "sonnet"]
    assert {d["key"]: d["harness"] for d in got_cfg["hidden_details"]} == {"luna": "opencode", "sonnet": "claude"}

    # PUT /api/config with {use: {click: None}} must NOT be dropped by exclude_none
    app.put_config(app.ConfigChange(use={"click": None}))
    assert engines.apply_pending(tmp_path) is True
    assert "click" not in tomllib.loads(cfg_file.read_text(encoding="utf-8")).get("use", {})

    # Restore single built-in then restore all
    app.put_config(app.ConfigChange(restore_engine="luna"))
    assert engines.apply_pending(tmp_path) is True
    assert engines.hidden_engines() == {"sonnet"}
    assert "luna" in launcher.engines()

    app.put_config(app.ConfigChange(restore_engine="*"))
    assert engines.apply_pending(tmp_path) is True
    assert engines.hidden_engines() == set()
    assert "hidden_engines" not in tomllib.loads(cfg_file.read_text(encoding="utf-8"))
    assert "sonnet" in launcher.engines() and "sonnet-moi" in launcher.engines()


def test_engine_config_edge_cases_from_verifier(tmp_path, monkeypatch):
    from browsie import engines

    # 1. Reserved built-in IDs cannot be used as custom engine names (even when hidden),
    #    and hide_engine rejects custom/nonexistent engine keys
    with pytest.raises(engines.ConfigInvalid):
        engines.add_wish(tmp_path, {"add_engine": {"name": "luna", "type": "openai", "base_url": "http://127.0.0.1:8080/v1", "model": "m"}})
    with pytest.raises(engines.ConfigInvalid):
        engines.add_wish(tmp_path, {"hide_engine": "nonexistent"})
    with pytest.raises(engines.ConfigInvalid):
        engines.add_wish(tmp_path, {"hide_engine": "my-custom"})

    # 2. Multi-line hidden_engines with `# comment with ]`, [[array_of_tables]], inline comments,
    #    single-quoted [use] values, -moi cleanup on hide, and full [use] cleanup on remove
    cfg_file = tmp_path / "config.toml"
    cfg_file.write_text(
        '# top\n'
        'hidden_engines = [\n'
        '  "haiku", # keep ] inside comment\n'
        ']\n'
        '\n'
        '[[items]]\n'
        'name = "keep-me"\n'
        '\n'
        '[use]\n'
        "run = 'sonnet-moi' # inline note\n"
        'resume = "sonnet-moi" # inline note 2\n'
        "type = 'myeng'\n"
        'image = "myeng"\n'
        'autopilot = "myeng@engine"\n'
        'read = "myeng@engine:off"\n'
        'translate = "myeng@engine,deepseek/v4" # keep rest\n'
        '\n'
        '[engines.myeng]\n'
        'type = "openai"\n'
        'base_url = "http://127.0.0.1:11434/v1"\n'
        'model = "qwen3"\n',
        encoding="utf-8",
    )
    monkeypatch.setenv("BROWSIE_CONFIG", str(cfg_file))

    engines.add_wish(tmp_path, {"hide_engine": "sonnet"})
    engines.add_wish(tmp_path, {"remove_engine": "myeng"})
    assert engines.apply_pending(tmp_path) is True

    raw = cfg_file.read_text(encoding="utf-8")
    parsed = tomllib.loads(raw)
    assert parsed["hidden_engines"] == ["haiku", "sonnet"]
    assert parsed["items"] == [{"name": "keep-me"}]
    assert "hidden_engines" not in parsed["items"][0]
    assert "myeng" not in (parsed.get("engines") or {})
    u = parsed.get("use") or {}
    assert "run" not in u and "resume" not in u
    assert "type" not in u and "image" not in u
    assert "autopilot" not in u and "read" not in u
    assert u["translate"] == "deepseek/v4"
    assert "# keep rest" in raw

    # 3. Single-line hidden_engines inline comment preserved on update
    cfg_file.write_text('hidden_engines = ["luna"] # my note\n\n[use]\nclick = "jev"\n', encoding="utf-8")
    engines.add_wish(tmp_path, {"hide_engine": "haiku"})
    assert engines.apply_pending(tmp_path) is True
    assert 'hidden_engines = ["haiku", "luna"] # my note' in cfg_file.read_text(encoding="utf-8")


def test_task_enrichment_failed_launch_and_immediate_retry(tmpdb, monkeypatch):
    import json, time
    from browsie import app, db, service

    service.create_profile(tmpdb, "shop")
    tid = service.add_task(tmpdb, "shop", "Check prices", quiet=True)
    now = time.time()
    # Task failed mid-follow-up (status=en_cours, launch=erreur): immediately retryable without waiting 120s
    tmpdb.execute(
        "update tasks set status='en_cours', launch='erreur', launch_engine='muse', updated_at=? where id=?",
        (now, tid),
    )
    db.add_event(
        tmpdb, tid, "read",
        json.dumps({"pages": [{"url": "https://www.leboncoin.fr/ad/1"}, {"url": "https://www.leboncoin.fr/ad/2"}], "ms": 3400}),
    )
    db.add_event(
        tmpdb, tid, "launch",
        "Muse: error (code 1) in 4 s\nError: OpenCode Go 5 hour usage limit reached.",
    )
    tmpdb.commit()

    row = tmpdb.execute("select * from tasks where id=?", (tid,)).fetchone()
    assert db.can_resume(row, now) is True

    # Terminal/unlaunched en_cours task still respects RESUME_AFTER
    tid2 = service.add_task(tmpdb, "shop", "Terminal task", quiet=True)
    tmpdb.execute("update tasks set status='en_cours', launch='', updated_at=? where id=?", (now, tid2))
    tmpdb.commit()
    assert db.can_resume(tmpdb.execute("select * from tasks where id=?", (tid2,)).fetchone(), now) is False

    # API enrichment surfaces launch_error, last_step, can_resume, and status=failed filter
    monkeypatch.setattr(app, "con", lambda: db.connect())
    enriched = app.get_task(tid)
    assert enriched["can_resume"] is True
    assert "OpenCode Go 5 hour usage limit reached" in enriched["launch_error"]
    assert enriched["last_step"] is not None

    failed_ids = [t["id"] for t in app.tasks(status="failed")]
    assert tid in failed_ids

    # Finished task with pending follow-up stays visible under status=active
    tid3 = service.add_task(tmpdb, "shop", "Done then reopened", quiet=True)
    tmpdb.execute("update tasks set status='termine', launch='demandee', followup='more info' where id=?", (tid3,))
    tmpdb.commit()
    active_ids = [t["id"] for t in app.tasks(status="active")]
    assert tid3 in active_ids


def test_launcher_captures_stderr_on_nonzero_exit(tmpdb, monkeypatch):
    from browsie import db, launcher, service

    class P:
        pid, returncode = 424242, 1

        def __init__(self, cmd, env, **kw):
            assert kw.get("stderr") == launcher.subprocess.PIPE

        def communicate(self, prompt=None, timeout=None):
            return "", "\x1b[31m> build\nError: OpenCode Go 5 hour usage limit reached.\x1b[0m\n"

    monkeypatch.setattr(launcher.subprocess, "Popen", P)
    monkeypatch.setattr(launcher, "wait_for_guard", lambda *a, **k: None)
    monkeypatch.setattr(launcher, "opencode_guard_env", lambda *a, **k: {})
    monkeypatch.setattr(launcher, "opencode_skills_env", lambda *a, **k: {})
    monkeypatch.setattr(launcher, "engine_args", lambda e: (["-m", "opencode-go/muse"], {}))
    monkeypatch.setattr(launcher, "command", lambda *a: ["opencode", "run"])
    monkeypatch.setattr(launcher, "harness", lambda e: "opencode")
    monkeypatch.setattr(launcher, "engine_entry", lambda e: {"label": "Muse Ember 1.1", "harness": "opencode"})
    monkeypatch.setattr("browsie.cli.notify", lambda *a, **k: None)

    service.create_profile(tmpdb, "shop")
    tid = service.add_task(tmpdb, "shop", "Check prices", quiet=True)
    tmpdb.execute("update tasks set launch_engine='muse' where id=?", (tid,))
    tmpdb.commit()
    t = tmpdb.execute("select * from tasks where id=?", (tid,)).fetchone()
    launcher._run(t)

    ev = tmpdb.execute("select message from events where task_id=? and kind='launch' order by id desc limit 1", (tid,)).fetchone()
    assert ev is not None
    assert "OpenCode Go 5 hour usage limit reached" in ev["message"]


def test_launch_error_not_overwritten_by_retry_note_and_failed_followup_retryable(tmpdb, monkeypatch):
    from browsie import app, db, service

    service.create_profile(tmpdb, "shop")
    tid = service.add_task(tmpdb, "shop", "Check prices", quiet=True)
    tmpdb.execute(
        "update tasks set status='termine', launch='erreur', launch_engine='sonnet', followup='also check reviews' where id=?",
        (tid,),
    )
    db.add_event(tmpdb, tid, "launch", "Muse Ember 1.1: error (code 1) in 4 s\nError: OpenCode Go 5 hour usage limit reached.")
    db.add_event(tmpdb, tid, "launch", "Follow-up retried once after a run that ended in error")
    tmpdb.commit()

    monkeypatch.setattr(app, "con", lambda: db.connect())
    enriched = app.get_task(tid)
    assert "OpenCode Go 5 hour usage limit reached" in enriched["launch_error"]

    # Retrying a failed follow-up on a `termine` task is allowed by service.request_launch
    db.set_meta(tmpdb, "engines", {"sonnet": {"label": "Claude Sonnet 5.5", "harness": "claude"}})
    tmpdb.commit()
    service.request_launch(tmpdb, tid, "sonnet")
    assert tmpdb.execute("select launch from tasks where id=?", (tid,)).fetchone()["launch"] == "demandee"


def test_stop_on_a_paused_task_does_not_make_it_running(tmpdb, monkeypatch):
    """#9: a paused task (en_cours, no activity for RESUME_AFTER) stays Stopping once Stop is requested: the wish
    itself is not activity, so can_resume never flips to false and the page never falls back to Running."""
    from browsie import app, db, launcher, reconciler, service
    service.create_profile(tmpdb, "shop")
    tid = service.add_task(tmpdb, "shop", "Paused task", quiet=True)
    tmpdb.execute("update tasks set status='en_cours', updated_at=? where id=?",
                  (time.time() - db.RESUME_AFTER - 5, tid))
    tmpdb.commit()
    monkeypatch.setattr(app, "con", lambda: db.connect())
    before = app.get_task(tid)
    assert before["can_resume"] is True and before["wish"] == "" and before["status"] == "en_cours"

    assert app.stop_task(tid) == {"id": tid, "wish": "stop"}
    after = app.get_task(tid)
    assert after["wish"] == "stop" and after["status"] == "en_cours" and after["launch"] == ""
    assert after["can_resume"] is False   # a pending stop is not a resumable orphan
    with pytest.raises(HTTPException) as exc:
        app.launch_task(tid, None)
    assert exc.value.status_code == 422 and "stop in progress" in exc.value.detail

    monkeypatch.setattr(reconciler, "reconcile_once", lambda: None)
    monkeypatch.setattr(launcher, "task_processes", lambda tid: [])
    assert launcher.wishes(tmpdb) == [f"task {tid} stopped"]
    done = tmpdb.execute("select status, wish from tasks where id=?", (tid,)).fetchone()
    assert (done["status"], done["wish"]) == ("annulee", "")


def test_actions_refuse_while_a_wish_is_pending(tmpdb, monkeypatch):
    """Human steps and launches never overwrite a pending stop/end wish."""
    from browsie import human, service
    service.create_profile(tmpdb, "shop")
    tid = service.add_task(tmpdb, "shop", "Waiting task", quiet=True)
    tmpdb.execute("update tasks set status='login', detail='login needed on https://a.fr/login', wish='stop' where id=?",
                  (tid,))
    tmpdb.commit()
    for fn, args in ((human.step_done, (tmpdb, tid, "the back-office")),
                     (human.ignore, (tmpdb, tid, "the back-office")),
                     (service.request_followup, (tmpdb, tid, "go", "sonnet"))):
        with pytest.raises(service.Refused, match="in progress"):
            fn(*args)
    with pytest.raises(service.Refused, match="stop already requested"):
        service.request_stop(tmpdb, tid)
    tmpdb.execute("update tasks set wish='termine' where id=?", (tid,))
    tmpdb.commit()
    with pytest.raises(service.Refused, match="finishing already requested"):
        service.request_stop(tmpdb, tid)


def test_the_app_says_task_and_done_and_keeps_every_setting():
    """One word for a task, one word for its end, and the settings folded under Advanced are all still drawn."""
    import re
    from pathlib import Path
    pkg = Path(__file__).resolve().parents[1] / "browsie"
    ui, page = (pkg / "static" / "ui.js").read_text(), (pkg / "page.html").read_text()
    for old in (">Inbox<", ">Runs<", ">Threads<", "Approve result", "I clicked", "Mark finished", "Mark done", "Run failed"):
        assert old not in ui and old not in page, old
    for new in (">Home<", ">Accounts<", ">Scheduled<", ">New task<"):
        assert new in page, new
    for gone in (">To do<", ">History<", ">Agents<", "renderInboxScreen", "renderRunsScreen", "openNewCompModal"):   # the list on the left is both
        assert gone not in ui and gone not in page, gone
    card = ui.split("function renderInboxCard(t) {")[1].split("function renderThreadRowList(")[0]
    assert "data-task-act" not in card and "data-task-stop" not in card   # one button: the rest is on the task's page
    for kept in ("data-set-click-model", "data-clear-cool", "in-set-filter", "btn-toggle-add-eng", "data-restore-eng", "btn-proxy-cap"):
        assert kept in ui, kept


def _settings_pages(data: dict, more: str = "") -> dict:
    """Every page of the settings as the page draws it, without a browser: {id: html}."""
    import shutil, subprocess
    from pathlib import Path
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    script = r"""
    const src = require('fs').readFileSync(process.argv[1], 'utf8').replace(/^export /gm, '').replace(/\ninit\(\);\s*$/, '\n');
    const noop = () => ({}), none = { getItem: () => null, setItem: noop };
    const h = new Function('window', 'document', 'localStorage', 'sessionStorage', 'location', 'history', 'navigator', 'EventSource', 'fetch',
      src + '\nreturn { state, SET_TABS, SET_PAGES, renderSettingsScreen };')({ addEventListener: noop, matchMedia: () => ({ matches: true }) },
      { querySelector: () => null, querySelectorAll: () => [], documentElement: { dataset: {} }, addEventListener: noop }, none, none, { hash: '' }, {}, {}, function(){}, noop);
    const given = JSON.parse(require('fs').readFileSync(0, 'utf8'));
    Object.assign(h.state, given);
    const out = {};
    for (const [id] of h.SET_TABS) { h.state.settingsTab = id; out[id] = h.renderSettingsScreen(); }
    console.log(JSON.stringify(out));
    """
    ui = Path(__file__).resolve().parents[1] / "browsie" / "static" / "ui.js"
    res = subprocess.run([node, "-e", script, str(ui)], input=json.dumps(data), capture_output=True, text=True)
    assert res.returncode == 0, res.stderr
    return json.loads(res.stdout)


@pytest.mark.parametrize("local", ["", "local"])
def test_every_setting_is_on_one_page_and_only_one(tmpdb, monkeypatch, tmp_path, local):
    """Nothing is lost between the pages of the settings, whatever the install."""
    import re
    monkeypatch.setattr(app, "DATA", tmp_path)
    monkeypatch.setenv("LAUNCH_ENGINES", local)
    got = app.get_settings()
    drawn = [k for html in _settings_pages({"settingsData": got}).values() for k in re.findall(r'data-srow="(\w+)"', html)]
    assert sorted(drawn) == sorted(i["key"] for i in got["items"])


def test_the_plan_says_its_price_before_anything_is_clicked():
    offer = app.plus_offer()
    page = _settings_pages({"plus": {"offered": True, "account": None, "offer": offer}, "usage": {"days": 31, "ais": [{"ai": "", "tasks": 3, "seconds": 0}], "proxy_gb": None}})["usage"]
    assert offer["prices"]["plus"] in page and 'data-incl="trial"' in page and 'data-incl="plus"' in page and "data-incl-more" in page
    left = {"plan": "plus", "left_percent": 40, "extra": False, "renews_at": "2027-02-01T00:00:00Z", "ends_at": None, **offer}
    page = _settings_pages({"plus": {"offered": True, "account": left, "offer": offer, "purchases": "https://x.example"}})["usage"]
    assert "40% left" in page and "Full again on 1 February" in page and 'data-incl="plus"' not in page and "Manage subscription" in page
    for run, card in (("plus", "AI included"), ("haiku", "Your own setup")):   # the one at work, and only that one
        page = _settings_pages({"plus": {"offered": True, "account": left, "offer": offer}, "configData": {"use": {"run": run}}})["usage"]
        assert page.count("In use") == 1 and f"<h3>{card}</h3><span class=\"state-chip ok\">In use" in page
    used = {"days": 31, "ais": [{"ai": "sonnet", "tasks": 2, "seconds": 61}], "proxy_gb": 0.84}
    page = _settings_pages({"plus": {"offered": False}, "usage": used, "configData": {"hidden_details": [{"key": "sonnet", "label": "Claude Sonnet 5.5"}]}})["usage"]
    assert "Claude Sonnet 5.5" in page
    assert 'class="plans"' not in _settings_pages({"plus": {"offered": False}})["usage"]   # a local-only install


def test_what_browsie_works_with_is_said_in_three(tmpdb):
    """It thinks, it clicks, it goes undercover: what each uses now, and its page one click away, out of the list."""
    proxy = {"settingsData": {"items": [{"key": k, "group": "proxy", "label": "", "help": "", "set": True} for k in ("PROXY_HOST", "PROXY_USER", "PROXY_PASS")]}, "usage": {"days": 31, "ais": [], "proxy_gb": 0.84}}
    for state, said in (({"configData": {"use": {"run": "plus"}}, "decisionDefault": "AI included"}, ("AI included", "Nothing to set up", "Off")),
                        ({"decisionDefault": "not configured", "loaded": True}, ("No AI yet", "Nothing yet", "It needs a key", "Off")),
                        ({"decisionDefault": "qwen (OpenRouter)", **proxy}, ("qwen", "With your OpenRouter key", "When it helps", "0.84 GB used in 31 days")),
                        ({"decisionDefault": "mine ([engine])", "configData": {"use": {"run": "plus"}}, "settingsData": {"items": proxy["settingsData"]["items"][:1]}}, ("mine", "Your own model", "Not finished")),
                        ({"decisionDefault": "qwen, DECISION_PROVIDER=ollama"}, ("<strong>qwen</strong>", "Set outside the app")), ({"decisionDefault": "Jev (TypeSafe)"}, ("No key in the settings", "Set up"))):
        page = _settings_pages(state)["usage"]
        parts, listed = page.split('class="parts"')[1].split("</section>")[0], page.split("set-nav-list")[1].split("</nav>")[0]
        assert all(s in parts for s in said), said
        for sub in ("ai", "clicks", "undercover"):
            assert f'data-settings-tab="{sub}"' in parts and f'data-settings-tab="{sub}"' not in listed


def _proxy_page(tmpdb, given=(), provider=None) -> dict:
    got = app.get_settings()
    for i in got["items"]:
        if i["key"] in given:
            i.update(set=True, hint=given[i["key"]], **{"from": ".env"})
    return _settings_pages({"settingsData": got, "health": {"undercover": {"choice": "auto", "proxy": len(given) >= 3, "provider": provider or {}}}})


def test_undercover_is_set_up_on_the_persons_own_account(tmpdb, monkeypatch, tmp_path):
    """Our link says it pays us before it is clicked, and whose account it is; a login that is refused says what to do."""
    from browsie import settings
    monkeypatch.setattr(app, "DATA", tmp_path)
    cta, login = settings.GROUP_CTA["proxy"], {"PROXY_HOST": "gw.dataimpulse.com", "PROXY_USER": "set", "PROXY_PASS": "set", "PROXY_PARAMS": "__cr.be;sessttl.120"}
    page = _proxy_page(tmpdb)["undercover"]
    link = page.index(cta["url"].replace("&", "&amp;"))
    assert page.index("Affiliate link") < link and "sponsored" in page[link:link + 200] and cta["price"] in page
    assert "you are responsible for what you do through it" in page and 'id="prox-user"' in page and "data-prox-check" not in page
    ok = _proxy_page(tmpdb, login, {"ok": True, "text": "Connected"})["undercover"]
    assert "Your provider: DataImpulse" in ok and ">Connected<" in ok and "aff=" not in ok and 'value="Belgium"' in ok
    out = _proxy_page(tmpdb, login, {"ok": False, "text": "No gigabytes left", "fix": "topup"})
    assert "Top up at DataImpulse" in out["undercover"] and "data-prox-check" in out["undercover"]
    assert "No gigabytes left" in out["usage"].split('class="parts"')[1]
    other = _proxy_page(tmpdb, {**login, "PROXY_HOST": "proxy.example.com"}, {"ok": True})["undercover"]
    assert "Your provider: proxy.example.com" in other and "DataImpulse" not in other.split("set-title")[1] and 'id="prox-user"' not in other


def test_a_proxy_line_pasted_whole_is_split(tmpdb):
    import json, shutil, subprocess
    from pathlib import Path
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    src = (Path(__file__).resolve().parents[1] / "browsie" / "static" / "ui.js").read_text()
    part = src.split("const COUNTRIES = ")[1].split("const proxyBusy = ")[0]
    lines = ["http://abc__cr.de:p:w@gw.dataimpulse.com:823", "abc:pw@gw.dataimpulse.com:823", "gw.dataimpulse.com:823:abc:pw", "abc:pw:gw.dataimpulse.com:823", "gw.dataimpulse.com:823@abc:pw",
             'curl -x "http://abc__cr.de,au:pw@gw.dataimpulse.com:823" https://api.ipify.org/', "abc", "a password with spaces", "https://app.dataimpulse.com/plans/1", "mail me:at@example.com", "abc:p@w@gw.dataimpulse.com:823", "1.2.3.4:8080:abc:pw", "abc__cr.de"]
    js = f"""const setItems = () => [], settingPreValue = () => "", COUNTRIES = {part}
    console.log(JSON.stringify({{ lines: {json.dumps(lines)}.map(proxyLine), codes: ["France", "fr", "", "Nowhere", "Côte d’Ivoire", "UK", "Turkey"].map(countryCode),
      params: [proxyParams("", "FR"), proxyParams("__cr.fr;sessttl.120", "BE"), proxyParams("__cr.fr;asn.1;sessttl.30", ""), proxyCountry("__asn.1;cr.de,au"), proxyCountry("__sessttl.120")] }}))"""
    res = subprocess.run([node, "-e", js], capture_output=True, text=True)
    assert res.returncode == 0, res.stderr
    got = json.loads(res.stdout)
    assert [(x["user"], x["pass"], x["host"], x["country"]) if x else None for x in got["lines"]] == [
        ("abc", "p:w", "gw.dataimpulse.com", "DE"), *[("abc", "pw", "gw.dataimpulse.com", "")] * 4, ("abc", "pw", "gw.dataimpulse.com", "DE"), None, None, None,
        None, ("abc", "p@w", "gw.dataimpulse.com", ""), ("abc", "pw", "1.2.3.4", ""), ("abc", "", "", "DE")]
    assert got["codes"] == ["FR", "FR", "", None, "CI", "GB", "TR"]
    assert got["params"] == ["__cr.fr;sessttl.120", "__cr.be;sessttl.120", "__asn.1;sessttl.30", "DE", ""]


def test_what_each_ai_did_lately(tmpdb):
    import time
    now = time.time()
    for engine, status, ago in (("haiku", "termine", 0), ("haiku", "echec", 3), ("plus", "termine", 1), ("", "termine", 1), ("", "en_attente", 0), ("sample", "termine", 0), ("haiku", "termine", 40)):
        at = now - ago * 86400
        tid = tmpdb.execute("insert into tasks (identity, goal, status, launch_engine, created_at, updated_at) values ('ephemere', 'x', ?, ?, ?, ?)", (status, engine, at, at)).lastrowid
        if engine:
            tmpdb.execute("insert into events (task_id, ts, kind, message) values (?, ?, 'launch', 'Claude Haiku 5.5: finished in 79 s, 11 turns, cost $0.017')", (tid, at))
    tmpdb.commit()
    got = {a["ai"]: (a["tasks"], a["seconds"]) for a in app.usage()["ais"]}
    assert got == {"haiku": (2, 158), "plus": (1, 79), "": (1, 0)}


def test_ui_js_pure_helpers_consigne_state_and_result_cleanup():
    import shutil, subprocess
    from pathlib import Path

    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    ui_path = Path(__file__).resolve().parents[1] / "browsie" / "static" / "ui.js"
    # Extract pure helpers via node without executing DOM boot code
    script = """
    const fs = require('fs');
    const src = fs.readFileSync(process.argv[1], 'utf8');
    const cleanSrc = src
      .replace(/^export /gm, '')
      .replace(/\\ninit\\(\\);\\s*$/, '\\n');
    const fn = new Function(
      'window', 'document', 'localStorage', 'location', 'history', 'navigator', 'EventSource', 'fetch',
      cleanSrc + '\\nreturn { parseConsigne, cleanResultText, effectiveTaskState, buildThreadTurns, shortEngineLabel, taskTitle, cardLine };'
    );
    const noop = () => ({});
    const stubDoc = { querySelector: () => null, querySelectorAll: () => [], documentElement: { dataset: {} }, addEventListener: noop };
    const h = fn({ addEventListener: noop, matchMedia: () => ({ matches: true }) }, stubDoc, { getItem: () => null, setItem: noop }, { hash: '' }, {}, {}, function(){}, noop);

    const assert = (c, m) => { if (!c) throw new Error(m); };
    // 1. parseConsigne: English, nested parens, legacy French `Depuis ... :`, source-only, non-provenance
    assert(h.parseConsigne('From the back-office (Muse Ember 1.1): keep SSD').text === 'keep SSD', 'EN consigne');
    const nested = h.parseConsigne('From the back-office (Local model · Muse Glimmer 1.5 30B uncensored (UD-Q4, 262k): coding, agents): keep SSD');
    assert(nested.text === 'keep SSD', 'nested parens text: ' + nested.text);
    const fr = h.parseConsigne('Depuis le back-office (deepseek-v4.1-flash-free (Opencode)) : montre les annonces');
    assert(fr.text === 'montre les annonces', 'FR Depuis consigne: ' + fr.text);
    const srcOnly = h.parseConsigne('From Telegram: ping');
    assert(srcOnly.text === 'ping' && srcOnly.engine === '', 'source-only must not become Queue for CLI: ' + JSON.stringify(srcOnly));
    const plain = h.parseConsigne('From Lyon: bonjour');
    assert(plain.text === 'From Lyon: bonjour' && plain.engine === '', 'non-provenance untouched: ' + JSON.stringify(plain));

    // 2. cleanResultText: EN + FR labels
    assert(h.cleanResultText('[list] Hello') === 'Hello', 'EN [list]');
    assert(h.cleanResultText('[liste] # PC fixe') === '# PC fixe', 'FR [liste]');
    assert(h.cleanResultText('2 fichier(s) joint(s) · Done') === 'Done', 'FR attached');

    // 3. effectiveTaskState edge cases
    assert(h.effectiveTaskState({ status: 'termine', launch: 'erreur', followup: 'retry me' }).key === 'launch_error', 'termine+followup+erreur -> Run failed');
    assert(h.effectiveTaskState({ status: 'en_cours', launch: 'en_cours', followup: 'next msg' }).key === 'running', 'en_cours+launch=en_cours+followup -> Running');
    assert(h.effectiveTaskState({ status: 'termine', launch: 'en_cours', followup: 'next msg' }).key === 'starting', 'termine+launch=en_cours+followup -> Starting');
    assert(h.effectiveTaskState({ status: 'en_attente', launch: 'demandee', launch_waiting_until: '23:15' }).key === 'paused_limit', 'paused_limit');
    assert(h.effectiveTaskState({ status: 'en_cours', launch: 'finie' }).key === 'paused', 'en_cours+finie -> Paused');
    assert(h.effectiveTaskState({ status: 'en_cours', launch: '', can_resume: true, wish: 'stop' }).key === 'stopping', 'pending stop -> Stopping, never Running');
    assert(h.effectiveTaskState({ status: 'en_cours', launch: 'en_cours', wish: 'stop' }).key === 'stopping', 'running+stop -> Stopping');
    assert(h.effectiveTaskState({ status: 'a_valider', wish: 'termine' }).key === 'finishing', 'pending end -> Finishing');
    assert(h.effectiveTaskState({ status: 'annulee', launch: 'en_cours' }).key === 'annulee', 'cancelled+launch=en_cours -> Cancelled, never Running');

    // 4. buildThreadTurns: no duplicate old result onto crashed follow-up turn
    const turns = h.buildThreadTurns(
      { id: 1, goal: 'first', created_at: 10, updated_at: 20, result: 'Turn 1 answer' },
      [
        { kind: 'result', message: '[liste] Turn 1 answer', ts: 15 },
        { kind: 'consigne', message: 'Depuis le back-office (Muse) : second', ts: 18 },
        { kind: 'launch', message: 'Muse: error (code 1) in 4 s', ts: 22 },
      ]
    );
    assert(turns.length === 2, '2 turns');
    assert(turns[0].results.length === 1 && turns[0].results[0].text === 'Turn 1 answer', 'turn 0 clean result');
    assert(turns[1].userText === 'second' && turns[1].results.length === 0, 'turn 1 clean bubble & no stale result');

    // 5. taskTitle: one short line, no [tag], the first sentence only, never cut inside a price or an address
    const title = (g, want) => assert(h.taskTitle(g) === want, 'title: ' + h.taskTitle(g) + ' != ' + want);
    title('[shop] list the three chairs at 25.50 EUR. Stop before publishing.', 'List the three chairs at 25.50 EUR');
    title('open https://example.com/a and read the price\\nthen report it', 'Open https://example.com/a and read the price');
    title('', 'Untitled task');
    title('Contacter le cabinet de M. Dupont pour le devis. Puis attendre.', 'Contacter le cabinet de M. Dupont pour le devis');
    title('Find a flat approx. 50 m2 in Lyon', 'Find a flat approx. 50 m2 in Lyon');
    title('Set the price (e.g. 25 EUR) on the listing', 'Set the price (e.g. 25 EUR) on the listing');
    title('https://example.com/a: read it', 'https://example.com/a: read it');
    title('iPhone 12 prices on three sites', 'iPhone 12 prices on three sites');
    title('Is the renewal paid? Report the amount.', 'Is the renewal paid?');
    title('Schedule the video « Potato Merge Studio demo, episode 39, the long one » for tomorrow at noon', 'Schedule the video « Potato Merge Studio demo, episode 39, the long one…');
    title('[tag]', '[tag]');
    const long = h.taskTitle('word '.repeat(60));
    assert(long.length <= 73 && long.endsWith('…'), 'long title: ' + long);

    // 6. cardLine: one sentence, what the human has to do first
    const line = (t) => h.cardLine(t, h.effectiveTaskState(t));
    assert(line({ status: 'login', needs_human: true, detail: 'login on https://a.fr/login', human: { todo: 'Log in on a.fr, then tap “Done”.' } }) === 'Log in on a.fr, then tap “Done”.', 'login line');
    assert(line({ status: 'a_verifier', result: '**Paid** 12 EUR' }) === 'Check the result: Paid 12 EUR', 'result line');
    assert(h.effectiveTaskState({ status: 'annulee' }).label === 'Cancelled', 'cancelled label');
    assert(line({ status: 'en_cours', launch: 'erreur', launch_error: 'key refused (401)' }) === 'key refused (401)', 'failed line');
    console.log('JS_HELPERS_OK');
    """
    res = subprocess.run([node, "-e", script, str(ui_path)], capture_output=True, text=True)
    assert res.returncode == 0, f"node failed: {res.stderr}"
    assert "JS_HELPERS_OK" in res.stdout







def test_live_panel_links_and_what_it_can_show():
    """« Take over » opens the task's page in the app: the right link for each state, and a tab where a browser would refuse the frame."""
    import re
    import shutil
    import subprocess
    from pathlib import Path
    if not shutil.which("node"):
        pytest.skip("node is not installed")
    pkg = Path(app.__file__).parent
    ui = (pkg / "static" / "ui.js").read_text()
    cut = lambda name: re.search(rf"export (function {name}\(.*?\n}}\n)", ui, re.S).group(1)
    js = next(x for x in ui.splitlines() if x.startswith("const notUpYet")) + cut("taskLive") + cut("canFrame") + """
    const eq = (a, b, m) => { if (JSON.stringify(a) !== JSON.stringify(b)) throw new Error(m + ': ' + JSON.stringify(a)); };
    const t = { id: 4, identity: 'shop', vnc_url: 'http://h:1/', takeover_url: 'http://h:2/h/4/x', human: {} };
    eq(taskLive(t).url, 'http://h:2/h/4/x', 'waiting'); eq(taskLive(t).takeover, true, 'waiting kind');
    eq(taskLive({ ...t, human: { nopage: true } }).takeover, false, 'nothing to click');
    eq(taskLive({ ...t, takeover_url: null }).url, 'http://h:1/', 'running');
    eq(taskLive({ ...t, vnc_url: null }).url, 'http://h:2/h/4/x', 'waiting, its browser asleep');
    eq(taskLive({ ...t, takeover_url: null, vnc_url: null }).url, '/wake/shop', 'asleep');
    eq(notUpYet({ ...t, takeover_url: null, vnc_url: null }), true, 'its own browser is not up: never the empty one of its agent');
    eq(notUpYet({ ...t, takeover_url: null, vnc_url: null, shared: 1 }), false, 'on its agent own browser');
    eq(notUpYet({ ...t, takeover_url: null }), false, 'up');
    const ok = (u, p, want) => eq(canFrame(u, p), want, u + ' in ' + p);
    ok('http://127.0.0.1:8095/h/1/x', 'http://127.0.0.1:8090/', true);
    ok('/h/1/x', 'https://app.tail.ts.net/', true);
    ok('https://pc.tail.ts.net:6301/', 'https://app.tail.ts.net/', true);
    ok('http://pc.tail.ts.net:6301/', 'https://app.tail.ts.net/', false);
    ok('https://pc.tail.ts.net:6301/', 'http://127.0.0.1:8090/', false);
    ok('http://192.168.1.20:6301/', 'http://10.168.1.20:8090/', false);
    ok('https://a.com/', 'https://b.com/', false);
    """
    res = subprocess.run(["node", "-e", js], capture_output=True, text=True)
    assert res.returncode == 0, res.stderr
    page = (pkg / "page.html").read_text()
    for ident in re.findall(r'\$\("#(live[a-z-]*)"\)', ui):   # every part the script drives is in the page
        assert f'id="{ident}"' in page, ident


def test_a_folded_or_replaced_text_is_never_taken_as_read():
    """The phone shows « Approve » once the end was on the screen: not the end of a folded text, nor of the text before."""
    from pathlib import Path
    ui = (Path(__file__).resolve().parents[1] / "browsie" / "static" / "ui.js").read_text()
    eyes = ui.split("signEyes = new IntersectionObserver", 1)[1].split("signRead.add", 1)[0]
    assert "details.sign-more:not([open])" in eyes
    unfold = ui.split("function signTask", 1)[1].split("return;", 1)[0]
    assert "signRead.delete" in unfold and "dockTurned = performance.now()" in unfold
    other = ui.split("function restoreThreadScroll", 1)[1].split("\n}", 1)[0]
    assert "shown !== signShown" in other and "dockTurned = performance.now()" in other
