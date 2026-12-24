"""The owner's engines (config.toml), the common verbs and the migration from the former built-in models."""
import json
import sys

import pytest

from browser_agents import brain, db, engines, launcher, migrate_engines, verbs
from browser_agents.translate import available as translation_available   # before conftest turns it off


@pytest.fixture
def config(monkeypatch, tmp_path):
    path = tmp_path / "config.toml"
    monkeypatch.setenv("BROWSER_AGENTS_CONFIG", str(path))
    return path.write_text


ECHO = f'command = ["{sys.executable}", "-c", "import sys; print(sys.stdin.read().upper())"]'


def test_no_model_without_a_setting(config):
    with pytest.raises(ValueError, match="no engine configured"):
        brain.parse_specs()


def test_engine_table_is_the_autopilot_model(config):
    config(f'[engine]\ntype = "command"\n{ECHO}\n')
    [spec] = brain.parse_specs()
    assert (spec.model, spec.provider) == ("default", "engine")
    text, meta = brain.complete(spec, [{"role": "user", "content": "go"}], "local")
    assert text == "GO" and meta["cost"] == 0


def test_brain_models_wins_and_can_name_an_engine(config, monkeypatch):
    config('[engines.mine]\ntype = "openai"\nbase_url = "http://127.0.0.1:9/v1"\nmodel = "m"\napi_key_env = "NO_SUCH_KEY"\n')
    monkeypatch.setenv("BRAIN_MODELS", "mine@engine")
    [spec] = brain.parse_specs()
    with pytest.raises(brain.BrainError, match="NO_SUCH_KEY is not set"):
        brain.complete(spec, [], "x")


def test_a_failing_command_is_a_brain_error(config):
    config(f'[engine]\ntype = "command"\ncommand = ["{sys.executable}", "-c", "raise SystemExit(3)"]\n')
    with pytest.raises(brain.BrainError, match="exited 3"):
        brain.complete(brain.parse_specs()[0], [], "local")


def test_run_with_offers_only_an_unguarded_command(config):
    config('[engines.a]\ntype = "command"\ncommand = ["a"]\n'
           '[engines.b]\ntype = "command"\ncommand = ["b", "{prompt}"]\nunguarded = true\n'
           '[engines.sonnet]\ntype = "command"\ncommand = ["x"]\nunguarded = true\n')
    offer = launcher.engines()
    assert "a" not in offer and offer["sonnet"]["harness"] == "claude"   # the built-in keeps its name
    assert offer["b"]["harness"] == "command" and launcher.command(1, "b") == ["b", "{prompt}"]
    assert launcher.engine_args("b") == ([], {})


def test_launch_engines_still_filters_own_entries(config, monkeypatch):
    config('[engines.b]\ntype = "command"\ncommand = ["b"]\nunguarded = true\n')
    monkeypatch.setenv("LAUNCH_ENGINES", "local")
    assert "b" not in launcher.engines()


def test_config_shows_variable_names_never_values(config, monkeypatch):
    config('[engine]\ntype = "openai"\nbase_url = "u"\nmodel = "m"\napi_key_env = "MY_KEY"\n')
    monkeypatch.setenv("MY_KEY", "s3cret")
    shown = json.dumps(verbs.effective_config())
    assert "MY_KEY" in shown and "s3cret" not in shown


def test_install_writes_once_and_uninstall_removes_only_its_own(config, monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    calls = []
    monkeypatch.setattr(verbs, "_systemctl", lambda *a: calls.append(a) or type("D", (), {"returncode": 0})())
    path = engines.config_path()
    assert verbs.install("[Unit]\n", False) == 0 and calls == [("daemon-reload",)]
    path.write_text("# mine\n")
    unit = tmp_path / "home/.config/systemd/user" / verbs.RECONCILER_UNIT
    unit.write_text(unit.read_text() + "# edited\n")
    verbs.install("[Unit]\n", False)
    assert path.read_text() == "# mine\n" and unit.read_text().endswith("# edited\n")
    verbs.uninstall("[Unit]\n", False)
    assert unit.exists() and path.exists()
    unit.write_text("[Unit]\n")   # as `daemon install` writes it
    verbs.uninstall("[Unit]\n", True)
    assert not unit.exists() and not path.exists()


def test_nothing_configured_says_what_to_set(config, monkeypatch):
    from browser_agents import decision, media, orchestrator, service, translate
    for name in ("ORCHESTRATOR_HARNESS", "ORCHESTRATOR_MODEL", "TRANSLATE_MODELS", "TRANSLATE_MODEL", "DECISION_PROVIDER",
                 "TEXT_MODEL", "TEXT_MODEL_BASE_URL", "LOCAL_MODEL"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("TEXT_MODEL_API_KEY", "k")
    with pytest.raises(decision.NotConfigured, match=r"\[use\] click"):
        decision.env("")
    assert "TEXT_MODEL_API_KEY" not in decision.env("jev")   # the library's own model is never reached
    with pytest.raises(media.MediaError, match=r"\[use\] image"):
        media.image_engine("")
    assert translate.models() == [] and "[use] translate" in translation_available()
    assert engines.resolved("run") == "" and launcher.default_engine() == ""
    with pytest.raises(ValueError, match=r"\[use\] run"):
        launcher.engine_args("")
    assert all(engines.USES[name][1] in engines.missing(name) for name in engines.USES)


def test_one_engine_table_serves_every_use_and_use_overrides_it(config, monkeypatch):
    from browser_agents import decision, translate
    for name in ("TRANSLATE_MODELS", "TRANSLATE_MODEL", "DECISION_PROVIDER", "TEXT_MODEL", "TEXT_MODEL_BASE_URL"):
        monkeypatch.delenv(name, raising=False)
    config('[engine]\ntype = "openai"\nbase_url = "http://127.0.0.1:9/v1"\nmodel = "m"\n')
    env = decision.env("")
    assert (env["TYPESAFE_MODEL"], env["DECISION_OPENROUTER_BASE_URL"], env["TEXT_MODEL"]) == ("m", "http://127.0.0.1:9/v1", "m")
    assert translate.models() == ["default@engine"]
    config('[use]\ntranslate = "x@local"\nclick = "openrouter/a/b"\nimage = "a/img"\n')
    assert translate.models() == ["x@local"] and decision.env("")["TYPESAFE_MODEL"] == "a/b"


def _instance(monkeypatch, names):
    """An instance's settings by name only (dummy values), as the migration sees them."""
    for name in ("BRAIN_MODELS", "ORCHESTRATOR_HARNESS", "ORCHESTRATOR_MODEL", "TRANSLATE_MODELS", "TRANSLATE_MODEL",
                 "DECISION_PROVIDER", "TEXT_MODEL", "TEXT_MODEL_BASE_URL", "TEXT_MODEL_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    for name in names:
        monkeypatch.setenv(name, "dummy")


def test_migration_writes_what_the_code_asked_before(config, monkeypatch):
    _instance(monkeypatch, ["TEXT_MODEL_API_KEY"])   # an instance with keys only
    assert migrate_engines.main([]) == 0
    assert [s.label for s in brain.parse_specs()] == ["deepseek-v4.1-flash@together", "gpt-oss-120b@cerebras"]
    assert engines.use("click") == "jev" and engines.openai_for("type")["model"] == "deepseek-chat"
    assert engines.resolved("image") == "openai/gpt-image-2.6-sunburst" and engines.resolved("run") == "sonnet"
    before = engines.config_path().read_text()
    assert migrate_engines.main([]) == 0 and engines.config_path().read_text() == before


def test_migration_leaves_what_the_settings_already_answer(config, monkeypatch):
    _instance(monkeypatch, ["BRAIN_MODELS", "ORCHESTRATOR_MODEL", "TEXT_MODEL", "TEXT_MODEL_BASE_URL", "TEXT_MODEL_API_KEY"])
    assert migrate_engines.main([]) == 0
    assert not {"autopilot", "read", "type"} & set(engines.load()["use"])


def test_migration_never_edits_a_file_the_owner_wrote(config):
    config("# mine\n")
    assert migrate_engines.main([]) == 1 and engines.config_path().read_text() == "# mine\n"


def test_an_older_instance_is_migrated_once_when_the_reconciler_starts(config, monkeypatch, tmp_path):
    monkeypatch.setenv("BROWSER_AGENTS_DB", str(tmp_path / "state.db"))
    _instance(monkeypatch, [])
    con = db.connect()
    con.execute("delete from meta where key=?", (db.ENGINES_CHOSEN,))   # a database made by an older version
    con.commit()
    migrate_engines.at_start()
    assert engines.resolved("image") == "openai/gpt-image-2.6-sunburst"
    engines.config_path().unlink()   # the owner's later choice stays
    migrate_engines.at_start()
    assert not engines.config_path().exists()


def test_a_new_instance_gets_no_model(config, monkeypatch, tmp_path):
    monkeypatch.setenv("BROWSER_AGENTS_DB", str(tmp_path / "state.db"))
    _instance(monkeypatch, [])
    db.connect().close()
    migrate_engines.at_start()
    assert not engines.config_path().exists()


def test_migration_help_writes_nothing(config):
    with pytest.raises(SystemExit):
        migrate_engines.main(["--help"])
    assert not engines.config_path().exists()


def test_doctor_under_a_foreign_home_runs_no_container_engine(monkeypatch, tmp_path, capsys):
    """conftest refuses podman and docker in tests: reaching one would fail the run."""
    from browser_agents import doctor
    monkeypatch.setenv("HOME", str(tmp_path))
    doctor.main(as_json=True)
    rows = json.loads(capsys.readouterr().out)
    assert all(set(r) == {"status", "name", "detail"} for r in rows)
    assert any("container checks skipped" in r["name"] for r in rows) and not any("could not run" in r["name"] for r in rows)
