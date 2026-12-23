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


def test_removed_local_decision_keys_fall_back_to_jev(monkeypatch):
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
    assert prof.execute("select decision_engine from tasks where id=?", (tid,)).fetchone()[0] == ""
    service.set_decision(prof, tid, "openrouter/deepseek/deepseek-v4.1-flash")
    assert prof.execute("select decision_engine from tasks where id=?", (tid,)).fetchone()[0] == \
        "openrouter/deepseek/deepseek-v4.1-flash"
    with pytest.raises(service.Refused):
        service.set_decision(prof, tid, "gpt")
