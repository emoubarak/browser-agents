"""bin/upstream_check.py on the official jev-ultrafast, offline (no paid API, no browser).

Run with the pinned package: uv run --project browsie --with "jev-ultrafast @ git+https://github.com/browser-use/
jev-ultrafast@1231850a0bf1a0c0341fe408ef1668dbbfdfac46" pytest browsie/tests/test_upstream_check.py
(skipped when jev-ultrafast is not installed, as in the plain `uv run --project browsie pytest`)."""
import importlib.util
import json
import sys
from pathlib import Path

import pytest

pytest.importorskip("jev_ultrafast")
ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("upstream_check", ROOT / "bin" / "upstream_check.py")
upstream = importlib.util.module_from_spec(spec)
spec.loader.exec_module(upstream)
upstream.apply()

from jev_ultrafast import agent as loop  # noqa: E402
from jev_ultrafast import browser, model  # noqa: E402


def page():
    return {
        "url": "https://example.test/",
        "title": "Search",
        "text": "Search",
        "actions": [
            {"id": "e1", "kind": "fill", "label": "Search", "role": "textbox", "value": "", "node": 10},
            {"id": "e2", "kind": "click", "label": "Open Search", "role": "textbox", "value": "", "node": 10},
            {"id": "e3", "kind": "click", "label": "Go", "role": "button", "value": "", "node": 20},
            {"id": "wait", "kind": "wait", "label": "Wait"},
        ],
    }


def chat(content, m="deepseek/deepseek-v4.1-flash"):
    return {"choices": [{"message": {"content": content}}], "model": m, "usage": {}}


def use(monkeypatch, answers, key="k"):
    monkeypatch.setenv("DECISION_PROVIDER", "openrouter")
    monkeypatch.setenv("OPENROUTER_API_KEY", key)
    monkeypatch.delenv("TYPESAFE_MODEL", raising=False)
    seen = []

    def fake_post(url, k, body, headers=None):
        seen.append((url, k, body, headers))
        content = answers.pop(0)
        if isinstance(content, Exception):
            raise content
        return chat(content)

    monkeypatch.setattr(model, "post_json", fake_post)
    return seen


def test_the_agent_uses_the_patched_choice():
    assert loop.choose is upstream.choose and model.choose is upstream.choose


def test_operation_and_target_become_a_choice(monkeypatch):
    seen = use(monkeypatch, [json.dumps({"operation": "TYPE_TEXT", "operation_confidence": 0.8,
                                         "target": "1", "target_confidence": 0.9})])
    d = model.choose(page(), "Search for X", [])
    assert (d["operation"], d["choice"], d["target"]) == ("TYPE_TEXT", "e1", "1")
    assert d["probabilities"]["e1"] == max(d["probabilities"].values())
    assert abs(sum(d["operation_probabilities"].values()) - 1) < 0.02
    url, k, body, headers = seen[0]
    assert url == "https://openrouter.ai/api/v1/chat/completions" and k == "k"
    assert body["response_format"] == {"type": "json_object"} and headers["X-Title"]


def test_done_takes_no_target(monkeypatch):
    use(monkeypatch, [json.dumps({"operation": "DONE", "target": None})])
    d = model.choose(page(), "Search for X", [])
    assert (d["choice"], d["operation"]) == ("DONE", "DONE")


def test_an_unusable_answer_is_retried_once_then_fails(monkeypatch):
    seen = use(monkeypatch, ["not json at all", "still not json"])
    with pytest.raises(RuntimeError, match="no usable answer"):
        model.choose(page(), "Search for X", [])
    assert len(seen) == 2 and len(seen[1][2]["messages"]) == 4


def test_an_unusable_answer_says_how_it_ended(monkeypatch):
    """An empty answer (a reasoning model that spent its max_tokens thinking) said only « no JSON object in the answer »: the
    reason it ended and the tokens it used are in the error, to tell a cut answer from a refusal."""
    monkeypatch.setenv("DECISION_PROVIDER", "openrouter")
    monkeypatch.setenv("OPENROUTER_API_KEY", "k")
    cut = {"choices": [{"message": {"content": "", "reasoning": "x" * 3000}, "finish_reason": "length"}], "model": "m",
           "usage": {"completion_tokens": 1000}}
    monkeypatch.setattr(model, "post_json", lambda *a, **k: cut)
    with pytest.raises(RuntimeError, match=r"no usable answer \(no JSON object in the answer \[finish_reason=length, 1000 completion "
                                           r"tokens, 0 characters of answer, 3000 of reasoning, starts ''\]"):
        model.choose(page(), "Search for X", [])
    prose = {"choices": [{"message": {"content": "Let me think about the page. The goal asks"}, "finish_reason": "length"}], "model": "m",
             "usage": {"completion_tokens": 1000}}
    monkeypatch.setattr(model, "post_json", lambda *a, **k: prose)
    with pytest.raises(RuntimeError, match=r"42 characters of answer, 0 of reasoning, starts 'Let me think about the page. The goal asks'"):
        model.choose(page(), "Search for X", [])


def test_a_provider_error_is_not_retried(monkeypatch):
    seen = use(monkeypatch, [RuntimeError("Model provider returned HTTP 500; no action executed.")])
    with pytest.raises(RuntimeError, match="HTTP 500"):
        model.choose(page(), "Search for X", [])
    assert len(seen) == 1


def test_no_key_fails_fast_without_a_call(monkeypatch):
    use(monkeypatch, [])
    monkeypatch.delenv("OPENROUTER_API_KEY")
    with pytest.raises(RuntimeError, match="OPENROUTER_API_KEY is missing"):
        model.choose(page(), "Search for X", [])


def test_typesafe_stays_the_default(monkeypatch):
    monkeypatch.delenv("DECISION_PROVIDER", raising=False)
    monkeypatch.setenv("TYPESAFE_API_KEY", "t")
    assert upstream.decision_endpoint() == ("https://api.typesafe.ai/v1/systemone", "t", "jev-latest", False)
    monkeypatch.setenv("DECISION_PROVIDER", "local")
    monkeypatch.setenv("DECISION_LOCAL_URL", "http://127.0.0.1:9/v1/")
    assert upstream.decision_endpoint()[0] == "http://127.0.0.1:9/v1/systemone"
    monkeypatch.setenv("DECISION_PROVIDER", "plus")
    monkeypatch.setenv("DECISION_PLUS_URL", "https://plus.example/v1")
    monkeypatch.setenv("BROWSIE_PLUS_KEY", "brw_x")
    assert upstream.decision_endpoint() == ("https://plus.example/v1/systemone", "brw_x", "jev", False)


def test_spread_is_a_valid_distribution():
    for ids in (["a"], ["a", "b"], ["a", "b", "c", "d"]):
        for conf in (0.0, 0.5, 1.0, 9.0, "x", float("nan")):
            p = upstream.spread(ids, "a", conf)
            assert set(p) == set(ids) and abs(sum(p.values()) - 1) < 1e-9
            assert p["a"] == max(p.values()) and all(0 <= v <= 1 for v in p.values())


def test_fill_freshness_checks_the_field_not_the_whole_page():
    b = browser.Browser.__new__(browser.Browser)
    p = {**page(), "page_key": ["k"], "guards": {"7": ["field"]}}
    seen = []

    def evaluate(expression):
        seen.append(expression)
        return [["k"], ["field"]]   # the field and its form are unchanged; a banner elsewhere ticked

    b.evaluate = evaluate
    assert b.fresh(p, {"kind": "fill", "node": 7})
    assert "c.guard(c.nodes.get(7))" in seen[0]


def test_a_verdict_ignores_free_text_but_not_controls():
    b = browser.Browser.__new__(browser.Browser)
    marker = [1, "u", 0, 0, 800, 600, "t", "Pub 1", [{"id": "e1"}], []]
    p = {"marker": marker}
    b.evaluate = lambda expression: [1, "u", 0, 0, 800, 600, "t", "Pub 2", [{"id": "e1"}], []]
    assert b.settled(p)
    b.evaluate = lambda expression: [1, "u", 0, 0, 800, 600, "t", "Pub 2", [{"id": "e2"}], []]
    assert not b.settled(p)
    b.evaluate = lambda expression: None
    assert not b.settled(p)


def test_done_goes_through_when_only_a_ticker_changed():
    """The agent's own verdict path: upstream asks fresh(page) with no action; the patch answers with settled()."""
    b = browser.Browser.__new__(browser.Browser)
    marker = [1, "u", 0, 0, 800, 600, "t", "Pub 1", [{"id": "e1"}], []]
    b.evaluate = lambda expression: [1, "u", 0, 0, 800, 600, "t", "Pub 2", [{"id": "e1"}], []]
    a = loop.Agent.__new__(loop.Agent)
    a.pending_text = None
    a.state = {"browser": b, "page": {"marker": marker, "fingerprint": "f", "actions": []}, "history": [],
               "decision": {"choice": "DONE"}, "status": "predicted", "plan_index": 0, "started_at": 0.0,
               "decisions": [], "text_calls": [], "elapsed_ms": 0, "goal": "g", "plan": ["g"]}
    a.snapshot = lambda: dict(a.state)
    a.command("act", {"fingerprint": "f"})
    assert a.state["status"] == "done"
    assert b._verdict is False   # reset after the call


def test_the_observation_is_ours():
    assert browser.READ_STATE == upstream.SNAPSHOT.read_text()
    assert "elementFromPoint" in browser.READ_STATE and "cursor==='pointer'" in browser.READ_STATE
    assert browser.READ_STATE in browser.MARKER


def test_the_observation_after_an_action_waits_for_a_window_to_fill(monkeypatch):
    """#58: the address window's skeleton (title and « Close ») is looked at again until its fields are there; the very
    first observation of a page, and one after a `wait`, are left alone."""
    skeleton = {**page(), "actions": [{"id": "e1", "kind": "click", "label": "Close"}], "covered_actions": 9}
    full = {**page(), "actions": [{"id": "e1", "kind": "click", "label": "Close"}, {"id": "e2", "kind": "fill", "label": "Zip"}]}
    seen = []

    def operation(request):
        seen.append(request["screenshot"])
        return [skeleton, full][min(len(seen) - 1, 1)]
    monkeypatch.setattr(browser, "browser_operation", operation)
    monkeypatch.setattr(upstream.time, "sleep", lambda s: None)
    b = browser.Browser.__new__(browser.Browser)
    b.session = "s"
    b.call = lambda *a, **k: {}
    b.after_input = {"kind": "click", "node": 5}
    got = b.observe(screenshot=False)
    assert [a["id"] for a in got["actions"]] == ["e1", "e2"] and len(seen) == 2
    seen.clear()
    b.after_input = None   # the first look at a page, or the look after a `wait`
    assert len(b.observe(screenshot=False)["actions"]) == 1 and len(seen) == 1


def test_a_page_hidden_from_the_observer_is_waited_for_after_a_wait_too(monkeypatch):
    """#58: the page behind a closing window kept its aria-hidden mark for a moment: empty text, only « Scroll down » and
    « Wait ». The model waited a few looks and said BLOCKED. Every look is waited for, the one after a `wait` included."""
    hidden = {**page(), "actions": [{"id": "wait", "kind": "wait", "label": "Wait"}], "text": "", "hidden_text": 120}
    back = {**page(), "text": "Livraison à 19,51 €"}
    looks = []

    def operation(request):
        looks.append(1)
        return hidden if len(looks) < 4 else back
    monkeypatch.setattr(browser, "browser_operation", operation)
    monkeypatch.setattr(upstream.time, "sleep", lambda s: None)
    b = browser.Browser.__new__(browser.Browser)
    b.session = "s"
    b.call = lambda *a, **k: {}
    b.after_input = None   # a look after a `wait`
    assert b.observe(screenshot=False)["text"] == "Livraison à 19,51 €" and len(looks) == 4
    looks.clear()
    b._hidden_gave_up = upstream.HIDDEN_PATIENCE   # a page that stayed hidden twice is not waited for at length again
    clock = [0.0]
    monkeypatch.setattr(upstream.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(upstream.time, "sleep", lambda s: clock.__setitem__(0, clock[0] + s))
    monkeypatch.setattr(browser, "browser_operation", lambda request: hidden)
    b.observe(screenshot=False)
    assert clock[0] == upstream.SETTLE_S


def test_the_decision_is_told_to_stop_when_every_step_is_done(monkeypatch):
    """#58: the demo page showed the delivery message and the model answered WAIT three times, reopened the window and closed it
    again before DONE (4 runs out of 4 went straight to DONE with this paragraph)."""
    monkeypatch.delenv("DECISION_PROVIDER", raising=False)
    monkeypatch.setenv("TYPESAFE_API_KEY", "k")
    sent = []

    def post(url, key, body, headers=None):
        sent.append(body)
        ids = list(body["questions"]["operation"]["criteria"])
        return {"answers": {"operation": {"type": "choice", "choice": "DONE", "confidence": 0.9,
                                          "probabilities": {i: (0.9 if i == "DONE" else 0.1 / (len(ids) - 1)) for i in ids}}},
                "model": "m", "usage": {}}
    monkeypatch.setattr(model, "post_json", post)
    p = {**page(), "fingerprint": "now", "marker": [1, "u", 0, 0, 1, 1, "t", "", "page back", "k"]}
    history = [{"action": "Actualiser", "kind": "click", "text": None, "page_changed": False,
                "_pre": [1, "u", 0, 0, 1, 1, "t", "", "window open", "k"]}]
    d = upstream.choose(p, "goal", history)
    rules = sent[0]["questions"]["operation"]["instructions"]["rules"]
    assert rules.startswith(model.NEXT_ACTION) and rules.endswith(upstream.HISTORY_RULE) and d["choice"] == "DONE"
    assert sent[0]["state"]["recent_actions"][0]["page_changed"] is True   # the page answered after the look: told so


OPEN = [1, "u", 0, 0, 1, 1, "t", "", "window open", "k"]
BACK = [1, "u", 0, 0, 1, 1, "t", "", "page back", "k"]
CLICKED = {"action": "Actualiser", "kind": "click", "text": None, "page_changed": False, "_pre": OPEN}


def openrouter_messages(monkeypatch, history, p=None):
    seen = use(monkeypatch, [json.dumps({"operation": "DONE", "target": None})])
    upstream.choose(p or {**page(), "marker": BACK}, "goal", [dict(h) for h in history])   # choose corrects its entries in place
    system, user = seen[0][2]["messages"]
    return system["content"], json.loads(user["content"])


def test_an_openrouter_decision_gets_the_history_and_the_rules(monkeypatch):
    """#71: the OpenRouter request carried the goal, the page and the operations only: no history, no stop rule. A model that
    does not know what it has just done replays the click or reopens the window it used (the loop #58 showed with the
    default engine once its history is taken away)."""
    system, user = openrouter_messages(monkeypatch, [CLICKED])
    assert user["recent_actions"] == [{"action": "Actualiser", "kind": "click", "text": None, "page_changed": True}]
    for rule in (model.NEXT_ACTION, upstream.HISTORY_RULE, model.TARGET):
        assert rule in system
    assert user["goal"] == "goal" and user["page"]["url"] == "https://example.test/" and "CLICK" in user["operations"]


def test_every_provider_is_told_the_same_history_and_rules(monkeypatch):
    """One source (#71): the same page and history through System One and through OpenRouter give the same recent actions
    (the last 10, the page-changed flag corrected, no `_pre`) and every rule System One's questions carry."""
    history = [{"action": f"a{i}", "kind": "click", "text": None, "page_changed": True} for i in range(11)] + [CLICKED]
    system, user = openrouter_messages(monkeypatch, [dict(h) for h in history])
    monkeypatch.delenv("DECISION_PROVIDER", raising=False)
    monkeypatch.setenv("TYPESAFE_API_KEY", "k")
    sent = []

    def post(url, key, body, headers=None):
        sent.append(body)
        return {"answers": {"operation": {"type": "choice", "choice": "DONE", "confidence": 0.9,
                                          "probabilities": {i: (0.9 if i == "DONE" else 0.1 / 4) for i in body["questions"]["operation"]["criteria"]}}},
                "model": "m", "usage": {}}
    monkeypatch.setattr(model, "post_json", post)
    upstream.choose({**page(), "marker": BACK}, "goal", [dict(h) for h in history])
    body = sent[0]
    assert user["recent_actions"] == body["state"]["recent_actions"] and len(user["recent_actions"]) == 10
    assert user["recent_actions"][-1]["page_changed"] is True and all("_pre" not in a for a in user["recent_actions"])
    rules = [body["questions"]["operation"]["instructions"]["rules"]]
    rules += [r for name, q in body["questions"].items() if name != "operation" for r in q["instructions"]["rules"]]
    assert rules and all(r in system for r in rules)


def test_an_openrouter_retry_keeps_the_rules_and_the_history(monkeypatch):
    seen = use(monkeypatch, ["not json at all", json.dumps({"operation": "DONE", "target": None})])
    upstream.choose({**page(), "marker": BACK}, "goal", [dict(CLICKED)])
    assert len(seen) == 2 and seen[1][2]["messages"][:2] == seen[0][2]["messages"]
    system, user = seen[1][2]["messages"][:2]
    assert upstream.HISTORY_RULE in system["content"] and json.loads(user["content"])["recent_actions"]


def test_the_rules_of_an_openrouter_decision_are_not_said_twice(monkeypatch):
    system, _ = openrouter_messages(monkeypatch, [])
    assert system.count(model.NEXT_ACTION) == 1 and system.count(model.TARGET) == 1 and system.count(upstream.HISTORY_RULE) == 1


def test_an_action_remembers_the_page_it_was_executed_on(monkeypatch):
    a = loop.Agent.__new__(loop.Agent)
    a.pending_text = None
    a.screenshots = False
    b = browser.Browser.__new__(browser.Browser)
    b.fresh = lambda page, action=None: True
    b.observe = lambda screenshot=True: {"fingerprint": "after", "actions": [], "url": "u"}
    b.act = lambda action, page, text=None: None
    click = {"id": "e1", "kind": "click", "label": "Actualiser", "node": 3}
    a.state = {"browser": b, "page": {"fingerprint": "before", "marker": [1, "u", 0, 0, 1, 1, "t", "", "window open", "k"],
                                      "actions": [click], "url": "u"}, "history": [],
               "decision": {"choice": "e1", "operation": "CLICK", "target": "1", "confidence": 0.9,
                            "probabilities": {"e1": 1.0}, "latency_ms": 1, "usage": {}}, "status": "predicted",
               "plan_index": 0, "started_at": 0.0, "decisions": [], "text_calls": [], "elapsed_ms": 0, "goal": "g", "plan": ["g"],
               "record": False}
    a.snapshot = lambda: dict(a.state)
    a.command("act", {"fingerprint": "before"})
    assert a.state["history"][-1]["_pre"] == [1, "u", 0, 0, 1, 1, "t", "", "window open", "k"]


def test_a_click_is_looked_at_again_until_its_menu_shows(monkeypatch):
    """#131: YouTube's account menu shows its items ~0.4 s after the click on « Menu du compte »; jev's look 50 ms after the
    click saw the same page, the model clicked the avatar again and closed the menu. After a click the page is looked at
    again while it is still the one clicked on; after a fill, a `wait` or with no known page before, it is not."""
    before = [1, "u", 0, 0, 1120, 780, "YouTube", "", ["avatar"], "k"]
    menu = [1, "u", 0, 0, 1120, 780, "YouTube", "", ["avatar", "Changer de compte"], "k"]
    looks = []

    def operation(request):
        looks.append(request["screenshot"])
        return {**page(), "marker": before if len(looks) < 3 else menu}
    monkeypatch.setattr(browser, "browser_operation", operation)
    monkeypatch.setattr(upstream.time, "sleep", lambda s: None)
    b = browser.Browser.__new__(browser.Browser)
    b.session, b.call = "s", (lambda *a, **k: {})
    b._pre_marker = before
    b.after_input = {"kind": "click", "node": 5}
    assert b.observe(screenshot=False)["marker"] == menu and len(looks) == 3
    for after in ({"kind": "fill", "node": 5}, {"kind": "wait"}, None):
        looks.clear()
        b.after_input = after
        b.observe(screenshot=False)
        assert len(looks) == 1, after
    looks.clear()
    b._pre_marker, b.after_input = None, {"kind": "click", "node": 5}
    b.observe(screenshot=False)
    assert len(looks) == 1


def test_the_page_a_click_was_executed_on_is_known_to_its_look_only(monkeypatch):
    a = loop.Agent.__new__(loop.Agent)
    a.pending_text = None
    a.screenshots = False
    b = browser.Browser.__new__(browser.Browser)
    b.fresh = lambda page, action=None: True
    seen = []
    b.observe = lambda screenshot=True: seen.append(getattr(b, "_pre_marker", None)) or {"fingerprint": "after", "actions": [], "url": "u"}
    b.act = lambda action, page, text=None: None
    click = {"id": "e1", "kind": "click", "label": "Menu du compte", "node": 3}
    pre = [1, "u", 0, 0, 1, 1, "t", "", "avatar", "k"]
    a.state = {"browser": b, "page": {"fingerprint": "before", "marker": pre, "actions": [click], "url": "u"}, "history": [],
               "decision": {"choice": "e1", "operation": "CLICK", "target": "1", "confidence": 0.9,
                            "probabilities": {"e1": 1.0}, "latency_ms": 1, "usage": {}}, "status": "predicted",
               "plan_index": 0, "started_at": 0.0, "decisions": [], "text_calls": [], "elapsed_ms": 0, "goal": "g", "plan": ["g"],
               "record": False}
    a.snapshot = lambda: dict(a.state)
    a.command("act", {"fingerprint": "before"})
    assert seen == [pre] and b._pre_marker is None


def test_a_look_that_loops_on_its_own_does_not_wait_again_on_a_hidden_page(monkeypatch):
    """browser-attach's first look and its end-of-step looks turn `_settle_hidden` off: they are loops, not 4 s waits each."""
    hidden = {**page(), "actions": [{"id": "wait", "kind": "wait", "label": "Wait"}], "text": "", "hidden_text": 120}
    clock = [0.0]
    monkeypatch.setattr(upstream.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(upstream.time, "sleep", lambda s: clock.__setitem__(0, clock[0] + s))
    monkeypatch.setattr(browser, "browser_operation", lambda request: hidden)
    b = browser.Browser.__new__(browser.Browser)
    b.session, b.call, b.after_input = "s", (lambda *a, **k: {}), None
    b._settle_hidden = False
    b.observe(screenshot=False)
    assert clock[0] == 0.0
    b._settle_hidden = True
    b.observe(screenshot=False)
    assert clock[0] == upstream.HIDDEN_SETTLE_S


def test_rules_of_reads_texts_and_lists_and_keeps_each_once():
    q = lambda rules: {"instructions": {"rules": rules}}
    assert upstream.rules_of({"operation": q("abc def"), "click_target": q(["abc", "ghi"]), "select_target": q(["ghi"])}) == ["abc def", "ghi"]
    assert upstream.rules_of({"operation": q(["abc"]), "click_target": q("xy")}) == ["abc", "xy"]
    assert upstream.rules_of({"operation": q("abc")}) == ["abc"]


def test_a_target_is_taken_as_the_model_wrote_it_when_it_means_an_offered_one():
    """#71: the real model answered the target as the number 1, or as « [1] » (the way the element list shows it): « unknown
    target », the step stopped with no action. The offered ids are texts (« 1 », « 3:2 »)."""
    targets = {"CLICK": {"1": {}, "3:2": {}}}
    ops = {"CLICK": "", "DONE": ""}
    for written in (1, "1", "[1]", " 1 ", "[ 1 ]"):
        assert upstream.parse_openrouter_answer(json.dumps({"operation": "CLICK", "target": written}), ops, targets)[1] == "1", written
    assert upstream.parse_openrouter_answer('{"operation": "CLICK", "target": "[3:2]"}', ops, targets)[1] == "3:2"
    for bad in (2, "[2]", True, None, [1], {"id": 1}, "one"):
        with pytest.raises(ValueError, match="unknown target"):
            upstream.parse_openrouter_answer(json.dumps({"operation": "CLICK", "target": bad}), ops, targets)


def test_the_token_cap_and_the_reasoning_of_an_openrouter_decision_can_be_set(monkeypatch):
    """#71: thinking is counted in max_tokens; with it on, a decision took 5 s and 3 runs in 12 ended `length` with no answer."""
    for name in ("DECISION_MAX_TOKENS", "DECISION_REASONING"):
        monkeypatch.delenv(name, raising=False)
    assert upstream.openrouter_limits() == {"max_tokens": 4000, "reasoning": {"enabled": False}}   # the defaults
    monkeypatch.setenv("DECISION_MAX_TOKENS", "2500")
    monkeypatch.setenv("DECISION_REASONING", "model")
    assert upstream.openrouter_limits() == {"max_tokens": 2500}
    monkeypatch.setenv("DECISION_REASONING", "Low")
    assert upstream.openrouter_limits()["reasoning"] == {"effort": "low"}
    seen = use(monkeypatch, [json.dumps({"operation": "DONE", "target": None})])
    model.choose(page(), "g", [])
    body = seen[0][2]
    assert body["max_tokens"] == 2500 and body["reasoning"] == {"effort": "low"}   # what reaches the request


def test_a_model_that_refuses_reasoning_off_is_asked_again_without_it(monkeypatch):
    monkeypatch.setenv("DECISION_PROVIDER", "openrouter")
    monkeypatch.setenv("OPENROUTER_API_KEY", "k")
    monkeypatch.delenv("DECISION_REASONING", raising=False)
    bodies = []

    def post(url, key, body, headers=None):
        bodies.append(dict(body))
        if "reasoning" in body:
            raise RuntimeError("Model provider returned HTTP 400; no action executed.")
        return chat(json.dumps({"operation": "DONE", "target": None}))
    monkeypatch.setattr(model, "post_json", post)
    assert model.choose(page(), "g", [])["choice"] == "DONE"
    assert ["reasoning" in b for b in bodies] == [True, False] and bodies[1]["max_tokens"] == 4000
    bodies.clear()   # any other provider error is still the caller's
    monkeypatch.setattr(model, "post_json", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("Model provider returned HTTP 500; no action executed.")))
    with pytest.raises(RuntimeError, match="HTTP 500"):
        model.choose(page(), "g", [])


def _open(monkeypatch, url):
    """Browser(url) with the CDP calls recorded: {method: params} of the ones that matter."""
    calls = {}

    def cdp(method, **params):
        calls.setdefault(method, params)
        return {"targetId": "t", "sessionId": "s", "result": {"value": "complete"}}
    monkeypatch.setattr(browser, "ensure_daemon", lambda: None)
    monkeypatch.setattr(browser, "cdp", cdp)
    browser.Browser(url)
    return calls


def test_tiktok_studio_is_laid_out_wide_enough_for_its_posts_table(monkeypatch):
    """Task 1434: upstream's 1120 px put the last action icon of a row outside the window, where the observer never offers it."""
    monkeypatch.delenv("BROWSIE_VIEWPORT", raising=False)
    size = _open(monkeypatch, "https://www.tiktok.com/tiktokstudio/content?tab=scheduled")["Emulation.setDeviceMetricsOverride"]
    assert (size["width"], size["height"]) == (1366, 780)


def test_any_other_site_keeps_upstreams_window(monkeypatch):
    monkeypatch.delenv("BROWSIE_VIEWPORT", raising=False)
    for url in ("https://www.tiktok.com/@someone", "https://example.test/tiktokstudio", "https://www.amazon.fr/"):
        size = _open(monkeypatch, url)["Emulation.setDeviceMetricsOverride"]
        assert (size["width"], size["height"]) == (1120, 780), url


def test_an_instance_can_set_one_window_for_every_site(monkeypatch):
    monkeypatch.setenv("BROWSIE_VIEWPORT", "1440x900")
    size = _open(monkeypatch, "https://example.test/")["Emulation.setDeviceMetricsOverride"]
    assert (size["width"], size["height"]) == (1440, 900)
    assert upstream.viewport_for("https://example.test/", {"BROWSIE_VIEWPORT": "garbage"}) is None
