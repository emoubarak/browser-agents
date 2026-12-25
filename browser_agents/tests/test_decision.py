"""The « Décision » select: which decision model a task's jev steps ask (decision.py, tasks.decision_engine).
Since 2026-12-23: Jev (TypeSafe) or an OpenRouter model only; the local Clef-Flash / WebJev choices are gone."""
import os
import time

import pytest

from browser_agents import app, decision, service


@pytest.fixture
def prof(tmpdb, monkeypatch):
    monkeypatch.delenv("DECISION_LOCAL_URL", raising=False)
    tmpdb.execute("insert into identities (name,cdp_port,novnc_port,created_at) values ('p',9301,6301,?)", (time.time(),))
    tmpdb.commit()
    return tmpdb


def test_only_jev_is_offered_even_with_a_local_decision_server(monkeypatch):
    monkeypatch.delenv("DECISION_LOCAL_URL", raising=False)
    assert list(decision.available()) == ["jev"]
    monkeypatch.setenv("DECISION_LOCAL_URL", "http://127.0.0.1:9/v1")
    assert list(decision.available()) == ["jev"]
    assert [d["key"] for d in app.decisions()["decisions"]] == ["jev"]
    assert app.decisions()["openrouter"] is True


def test_removed_local_decision_keys_fall_back_to_the_default(monkeypatch):
    monkeypatch.setenv("DECISION_LOCAL_URL", "http://127.0.0.1:9/v1")
    for k in ("clef-flash", "clef-flash-igpu", "clef-flash-rtx", "webjev-igpu"):
        assert k not in decision.available()
        assert "DECISION_PROVIDER" not in decision.env(k)


def test_an_openrouter_model_can_decide(prof, monkeypatch):
    tid = service.add_task(prof, "p", "a", decision="openrouter/deepseek/deepseek-v4.1-flash")
    assert prof.execute("select decision_engine from tasks where id=?", (tid,)).fetchone()[0] == \
        "openrouter/deepseek/deepseek-v4.1-flash"
    env = decision.env("openrouter/deepseek/deepseek-v4.1-flash")
    assert env["DECISION_PROVIDER"] == "openrouter" and env["TYPESAFE_MODEL"] == "deepseek/deepseek-v4.1-flash"
    assert env.get("TEXT_MODEL") == os.environ.get("TEXT_MODEL")   # untouched: .env already points it at OpenRouter
    with pytest.raises(service.Refused):
        service.set_decision(prof, tid, "openrouter/")   # no model: not a key


def test_an_openrouter_decision_never_runs_on_a_local_only_instance(prof, monkeypatch):
    monkeypatch.setenv("LAUNCH_ENGINES", "local")
    assert app.decisions()["openrouter"] is False
    with pytest.raises(service.Refused):
        service.add_task(prof, "p", "a", decision="openrouter/deepseek/deepseek-v4.1-flash")


def test_a_task_keeps_its_choice_and_refuses_one_the_instance_lacks(prof):
    with pytest.raises(service.Refused):
        service.add_task(prof, "p", "a", decision="clef-flash-igpu")
    with pytest.raises(service.Refused):
        service.add_task(prof, "p", "a", decision="webjev-igpu")
    tid = service.add_task(prof, "p", "a", decision="jev")
    assert prof.execute("select decision_engine from tasks where id=?", (tid,)).fetchone()[0] == "jev"
    service.set_decision(prof, tid, "")
    assert prof.execute("select decision_engine from tasks where id=?", (tid,)).fetchone()[0] == ""
    service.set_decision(prof, tid, "openrouter/deepseek/deepseek-v4.1-flash")
    assert prof.execute("select decision_engine from tasks where id=?", (tid,)).fetchone()[0] == \
        "openrouter/deepseek/deepseek-v4.1-flash"
    with pytest.raises(service.Refused):
        service.set_decision(prof, tid, "gpt")


ENGINE = '[engine]\ntype = "openai"\nbase_url = "http://127.0.0.1:9/v1"\nmodel = "my-model"\n'


@pytest.fixture
def config(tmp_path, monkeypatch):
    for k in ("DECISION_PROVIDER", "TYPESAFE_MODEL", "DECISION_OPENROUTER_BASE_URL"):
        monkeypatch.delenv(k, raising=False)
    path = tmp_path / "config.toml"
    monkeypatch.setenv("BROWSER_AGENTS_CONFIG", str(path))
    return path.write_text


def test_the_default_names_the_engine_and_jev_stays_typesafe(config):
    config(ENGINE)
    assert decision.default_label() == "my-model ([engine])"
    env = decision.env("")
    assert env["TYPESAFE_MODEL"] == "my-model" and env["DECISION_OPENROUTER_BASE_URL"] == "http://127.0.0.1:9/v1"
    assert "DECISION_PROVIDER" not in decision.env("jev")


def test_jev_picked_on_a_task_wins_over_the_environments_provider(config, monkeypatch):
    config(ENGINE)
    monkeypatch.setenv("DECISION_PROVIDER", "openrouter")
    monkeypatch.setenv("TYPESAFE_MODEL", "vendor/model")
    assert decision.default_label() == "vendor/model, DECISION_PROVIDER=openrouter"
    env = decision.env("jev")
    assert "DECISION_PROVIDER" not in env and "TYPESAFE_MODEL" not in env
    assert decision.env("")["DECISION_PROVIDER"] == "openrouter"


@pytest.mark.parametrize("toml,label", [
    ('[use]\nclick = "jev"\n' + ENGINE, "Jev (TypeSafe)"),
    ('[use]\nclick = "openrouter/vendor/model"\n', "vendor/model (OpenRouter)"),
    ('[use]\nclick = "mine"\n[engines.mine]\ntype = "openai"\nbase_url = "http://x/v1"\nmodel = "m"\n', "m ([engines.mine])"),
    ("", "not configured"),
])
def test_the_default_label_for_each_configuration(config, toml, label):
    config(toml)
    assert decision.default_label() == label


def test_the_back_office_gets_the_name_the_host_published(prof, config):
    from browser_agents import db
    config(ENGINE)
    assert app.decisions()["default"] == ""
    db.set_meta(prof, "decision_default", decision.default_label())
    assert app.decisions()["default"] == "my-model ([engine])"


def test_telegram_names_the_default(config):
    from browser_agents import telegram
    config(ENGINE)
    assert telegram._decision_label("") == "Default: my-model ([engine])"
    assert telegram._decision_label("jev") == "Jev (TypeSafe)"


def test_doctor_names_the_openrouter_click_that_beats_the_environment(monkeypatch):
    from browser_agents import engines
    monkeypatch.setenv("DECISION_PROVIDER", "openrouter")
    monkeypatch.setattr(engines, "use", lambda name: "openrouter/vendor/model" if name == "click" else "")
    assert engines.resolved("click") == "openrouter/vendor/model"
