"""brain.py: parsing the model's answer, the model chain, retries and fallbacks (no network: a fake completer)."""
import os
import pytest

from browser_agents.brain import Brain, BrainError, Spec, parse_json, parse_specs


def test_parse_json_tolerant():
    assert parse_json('{"action": "read"}') == {"action": "read"}
    assert parse_json('```json\n{"action": "done", "result": "x"}\n```') == {"action": "done", "result": "x"}
    assert parse_json('Sure! {"action": "ask"} hope it helps') == {"action": "ask"}
    assert parse_json('{"action":"read","urls":["https://a.fr"],"scroll":2}}') == {"action": "read", "urls": ["https://a.fr"], "scroll": 2}
    assert parse_json('{"action": "ask"} then {"x": 1}') == {"action": "ask"}
    for bad in ("", "no json here", "[1, 2]", "{broken"):
        with pytest.raises(ValueError):
            parse_json(bad)


def test_parse_specs(monkeypatch):
    monkeypatch.delenv("BRAIN_MODELS", raising=False)
    with pytest.raises(ValueError, match="no engine configured"):   # no built-in model (test_engines: the migration)
        parse_specs()
    from browser_agents.migrate_engines import FORMER_MODELS
    former = parse_specs(FORMER_MODELS)
    assert former[0] == Spec("deepseek/deepseek-v4.1-flash", "together", "off") and former[1].provider == "cerebras"
    assert parse_specs("a/b@groq:low, c/d@together") == [Spec("a/b", "groq", "low"), Spec("c/d", "together", "off")]
    monkeypatch.setenv("BRAIN_MODELS", "x/y@cerebras:none")
    assert parse_specs() == [Spec("x/y", "cerebras", "none")]
    for bad in ("nomodel", "a/b@", "a/b@p:fast"):
        with pytest.raises(ValueError):
            parse_specs(bad)


class Completer:
    def __init__(self, script):
        self.script, self.calls = script, []

    def __call__(self, spec, messages, key, **kw):
        self.calls.append((spec.provider, messages))
        out = self.script.pop(0)
        if isinstance(out, Exception):
            raise out
        return out, {"model": spec.label, "ms": 3, "cost": 0.0001}


SPECS = [Spec("m/primary", "together"), Spec("m/fallback", "cerebras", "low")]


def test_first_answer_used():
    c = Completer(['{"action": "read", "urls": ["u"]}'])
    obj, meta = Brain(SPECS, key="k", completer=c).decide({"task": "t"})
    assert obj["action"] == "read" and meta["fallback"] is False and meta["attempts"] == 1


def test_invalid_json_retried_on_same_model_with_the_error():
    c = Completer(["I think you should read", '{"action": "ask"}'])
    obj, meta = Brain(SPECS, key="k", completer=c).decide({"task": "t"})
    assert obj == {"action": "ask"} and meta["attempts"] == 2 and [p for p, _ in c.calls] == ["together", "together"]
    assert "not one JSON object" in c.calls[1][1][-1]["content"]


def test_provider_error_falls_back():
    c = Completer([BrainError("together: HTTP 503"), '{"action": "ask"}'])
    obj, meta = Brain(SPECS, key="k", completer=c).decide({"task": "t"})
    assert meta["fallback"] is True and [p for p, _ in c.calls] == ["together", "cerebras"]


def test_two_bad_answers_then_fallback_then_give_up():
    c = Completer(["nope", "still nope", BrainError("cerebras down")])
    with pytest.raises(BrainError, match="cerebras down"):
        Brain(SPECS, key="k", completer=c).decide({"task": "t"})


def test_refusal_is_appended_for_the_model():
    c = Completer(['{"action": "ask"}'])
    Brain(SPECS, key="k", completer=c).decide({"task": "t"}, refusal="not an allowed site")
    assert "refused by the supervisor: not an allowed site" in c.calls[0][1][-1]["content"]


def test_cost_is_summed():
    b = Brain(SPECS, key="k", completer=Completer(['{"action": "ask"}', '{"action": "ask"}']))
    b.decide({}), b.decide({})
    assert b.cost == pytest.approx(0.0002)


def test_missing_key(monkeypatch):
    with pytest.raises(BrainError, match="OPENROUTER_API_KEY"):
        Brain(SPECS, key="", completer=Completer([])).decide({})


def test_api_key_never_in_messages():
    c = Completer(['{"action": "ask"}'])
    Brain(SPECS, key="sk-secret-123", completer=c).decide({"task": "t"})
    assert "sk-secret-123" not in str(c.calls)


def test_a_local_only_instance_never_reaches_openrouter(monkeypatch):
    from browser_agents import brain
    monkeypatch.setenv("LAUNCH_ENGINES", "local")
    assert brain.parse_specs("qwen@local:off")[0].provider == "local"
    with pytest.raises(ValueError):
        brain.parse_specs("qwen@local:off,deepseek/deepseek-v4.1-flash@together")


def test_models_from_the_instance_env(monkeypatch):
    """BRAIN_MODELS set in « Réglages » (the .env) and not in the shell: the autopilot uses it (23/11/2026)."""
    from browser_agents import brain, runtime
    monkeypatch.delenv("BRAIN_MODELS", raising=False)
    monkeypatch.delenv("BRAIN_LOCAL_URL", raising=False)

    def fake_load():
        os.environ["BRAIN_MODELS"] = "qwen3.8@local:off"
        os.environ["BRAIN_LOCAL_URL"] = "http://machine:8089/v1"
    monkeypatch.setattr(runtime, "load_env", fake_load)
    assert [s.label for s in brain.parse_specs()] == ["qwen3.8@local"]
    assert brain.local_url() == "http://machine:8089/v1/chat/completions"
    monkeypatch.delenv("BRAIN_MODELS"); monkeypatch.delenv("BRAIN_LOCAL_URL")
