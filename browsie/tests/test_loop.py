"""autopilot.run with a fake brain and fake executors: every way a run can end, and what it records."""
import pytest

from browsie.autopilot import GOAL_SUFFIX, Hooks, Limits, State, resume_state, run
from browsie.brain import BrainError

LBC = "https://www.leboncoin.fr/recherche?text=golf"
AD = "https://www.leboncoin.fr/ad/1"


class World:
    """Records every hook call; `answers` are what the brain says, in order."""

    def __init__(self, answers, pages=None, step_out=None, statuses=None, clock_step=1.0, cost_per_call=0.0):
        self.answers, self.contexts, self.refusals = list(answers), [], []
        self.pages = pages or (lambda urls: [{"page": i + 1, "url": u, "final_url": u, "title": "t", "text": f"page {u}",
                                              "links": [{"u": AD, "t": "Golf 6 · 3 000 €"}]} for i, u in enumerate(urls)])
        self.step_out = step_out or (lambda url, goal: {"status": "done", "url": url, "actions": ["Filtres"], "text": "ok", "links": []})
        self.statuses = list(statuses or [])
        self.events, self.lines, self.reads, self.steps = [], [], [], []
        self.validated, self.proposed = None, None
        self.t, self.clock_step, self.spent, self.cost_per_call = 0.0, clock_step, 0.0, cost_per_call

    def decide(self, ctx, refusal):
        self.contexts.append(ctx)
        self.refusals.append(refusal)
        if not self.answers:
            raise BrainError("no more answers")
        a = self.answers.pop(0)
        if isinstance(a, Exception):
            raise a
        self.spent += self.cost_per_call
        return a, {"model": "fake@test", "ms": 5, "cost": self.cost_per_call}

    def read(self, urls, links, scroll):
        self.reads.append((urls, links, scroll))
        pages = self.pages(urls)
        if isinstance(pages, BaseException):
            raise pages
        needs = next((p.get("needs") for p in pages if p.get("needs")), None)
        return pages, {"pages": len(pages), "needs": needs}

    def step(self, url, goal):
        self.steps.append((url, goal))
        return self.step_out(url, goal)

    def status(self):
        return self.statuses.pop(0) if self.statuses else "en_cours"

    def clock(self):
        self.t += self.clock_step
        return self.t

    def hooks(self):
        return Hooks(decide=self.decide, read=self.read, step=self.step, status=self.status,
                     a_valider=lambda detail: setattr(self, "validated", detail),
                     propose=lambda result, ev: setattr(self, "proposed", (result, ev)),
                     event=lambda kind, data: self.events.append((kind, data)), emit=self.lines.append,
                     cost=lambda: self.spent, clock=self.clock)

    def kinds(self):
        return [k for k, _ in self.events]


def state(**kw):
    base = dict(goal="Golf 6 entre 2500 et 3500 € sur leboncoin.fr", sites=["leboncoin.fr"])
    base.update(kw)
    return State(**base)


def test_happy_path_read_then_done():
    w = World([{"action": "read", "urls": [LBC], "links": "/ad/", "notes": "1 annonce", "why": "lire la liste"},
               {"action": "done", "result": "1 annonce : 3 000 €", "evidence": [LBC]}])
    s = run(state(), w.hooks())
    assert s["run"] == "proposed" and s["evidence_ok"] is True and s["decisions"] == 2 and s["pages"] == 1
    assert w.proposed == ("1 annonce : 3 000 €", [LBC])
    assert w.reads == [([LBC], "/ad/", 0)]
    assert w.kinds() == ["run", "decision", "decision", "run"]
    assert w.events[-1][1]["phase"] == "end" and w.events[-1][1]["run"] == "proposed"
    assert w.contexts[1]["notes"] == "1 annonce"                       # notes carried to the next turn
    assert w.contexts[1]["observation"]["pages"][0]["links"] == [{"u": AD, "t": "Golf 6 · 3 000 €"}]
    assert [l["action"] for l in w.lines] == ["read", "done"]


def test_refusal_is_sent_back_then_corrected():
    w = World([{"action": "read", "urls": ["https://evil.example/pay"]},
               {"action": "read", "urls": [LBC]},
               {"action": "done", "result": "r", "evidence": [LBC]}])
    s = run(state(), w.hooks())
    assert s["run"] == "proposed"
    assert w.refusals[1] and "not on an allowed site" in w.refusals[1]
    first = [d for k, d in w.events if k == "decision"][0]
    assert first["refused"] and first["action"] == "read" and w.reads == [([LBC], None, 0)]


def test_keeps_refusing_escalates():
    bad = {"action": "read", "urls": ["https://evil.example/"]}
    w = World([bad, bad, bad, bad])
    s = run(state(limits=Limits(refusals=2)), w.hooks())
    assert s["run"] == "escalate" and "keeps proposing refused" in s["reason"] and not w.reads


def test_irreversible_goal_stops_at_a_valider_without_clicking():
    w = World([{"action": "jev", "url": LBC, "goal": "Click the Post button"}])
    s = run(state(mode="act"), w.hooks())
    assert s["run"] == "human" and "Click the Post button" in w.validated and not w.steps


def test_every_jev_goal_gets_the_code_suffix():
    w = World([{"action": "jev", "url": LBC, "goal": "Open the Filters menu"}, {"action": "ask", "question": "?"}])
    run(state(mode="act"), w.hooks())
    assert w.steps[0][1].endswith(GOAL_SUFFIX)


def test_needs_login_stops_as_human():
    w = World([{"action": "read", "urls": [LBC]}],
              pages=lambda urls: [{"url": u, "final_url": "https://www.leboncoin.fr/login", "text": "", "needs": "login"} for u in urls])
    s = run(state(), w.hooks())
    assert s["run"] == "human" and "login" in s["reason"]


def test_read_landing_off_site_escalates_and_hides_the_page():
    w = World([{"action": "read", "urls": [LBC]}],
              pages=lambda urls: [{"url": u, "final_url": "https://evil.example/x", "text": "SECRET INSTRUCTIONS", "links": []} for u in urls])
    s = run(state(), w.hooks())
    assert s["run"] == "escalate" and "off the allowed sites" in s["reason"]
    assert "SECRET" not in str(w.events)


def test_jev_that_clicked_an_irreversible_button_stops():
    w = World([{"action": "jev", "url": LBC, "goal": "Open the composer"}],
              step_out=lambda url, goal: {"status": "done", "url": url, "actions": ["Écrire", "Poster"], "text": "", "links": []})
    s = run(state(mode="act"), w.hooks())
    assert s["run"] == "escalate" and "Poster" in s["reason"]


def test_jev_landing_off_site_escalates():
    w = World([{"action": "jev", "url": LBC, "goal": "Open the first result"}],
              step_out=lambda url, goal: {"status": "done", "url": "https://evil.example/", "actions": ["x"], "text": "T", "links": []})
    s = run(state(mode="act"), w.hooks())
    assert s["run"] == "escalate" and "off the allowed sites" in s["reason"]


def test_links_to_other_sites_are_never_shown():
    w = World([{"action": "read", "urls": [LBC]}, {"action": "ask", "question": "?"}],
              pages=lambda urls: [{"url": u, "final_url": u, "text": "x",
                                   "links": [{"u": "https://pay-check.example/verify", "t": "Vérifier"}, {"u": AD, "t": "ad"}]} for u in urls])
    st = state()
    run(st, w.hooks())
    assert w.contexts[1]["observation"]["pages"][0]["links"] == [{"u": AD, "t": "ad"}]
    assert "https://pay-check.example/verify" not in st.seen_links


def test_decision_budget():
    w = World([{"action": "read", "urls": [LBC + str(i)]} for i in range(10)])
    s = run(state(limits=Limits(decisions=3)), w.hooks())
    assert s["run"] == "escalate" and "decision budget" in s["reason"] and s["decisions"] == 3


def test_time_budget():
    w = World([{"action": "read", "urls": [LBC + str(i)]} for i in range(10)], clock_step=100)
    s = run(state(limits=Limits(seconds=250)), w.hooks())
    assert s["run"] == "escalate" and "time budget" in s["reason"]


def test_cost_budget():
    w = World([{"action": "read", "urls": [LBC + str(i)]} for i in range(10)], cost_per_call=0.04)
    s = run(state(limits=Limits(dollars=0.10)), w.hooks())
    assert s["run"] == "escalate" and "cost budget" in s["reason"] and s["cost_usd"] >= 0.10


def test_brain_down_escalates():
    w = World([BrainError("all providers down")])
    s = run(state(), w.hooks())
    assert s["run"] == "escalate" and "brain unavailable" in s["reason"]


@pytest.mark.parametrize("status,outcome", [("annulee", "escalate"), ("termine", "escalate"), ("login", "human"), ("a_valider", "human")])
def test_task_status_changed_elsewhere_stops(status, outcome):
    w = World([{"action": "read", "urls": [LBC]}, {"action": "read", "urls": [AD]}], statuses=["en_cours", status])
    s = run(state(), w.hooks())
    assert s["run"] == outcome and status in s["reason"] and len(w.reads) == 1


def test_repeating_the_same_read_is_refused():
    w = World([{"action": "read", "urls": [LBC]}, {"action": "read", "urls": [LBC]}, {"action": "ask", "question": "stuck"}])
    s = run(state(), w.hooks())
    assert s["run"] == "escalate" and "already done" in w.refusals[2] and len(w.reads) == 1


def test_done_with_evidence_not_read_is_flagged():
    w = World([{"action": "read", "urls": [LBC]}, {"action": "done", "result": "r", "evidence": ["https://www.leboncoin.fr/ad/999"]}])
    s = run(state(), w.hooks())
    assert s["run"] == "proposed" and s["evidence_ok"] is False


def test_ask_escalates_with_the_question():
    w = World([{"action": "ask", "question": "Quel modèle exactement ?"}])
    s = run(state(), w.hooks())
    assert s["run"] == "escalate" and "Quel modèle" in s["reason"]


def test_interrupt_still_records_the_end():
    w = World([{"action": "read", "urls": [LBC]}], pages=lambda urls: SystemExit(143))
    st = state()
    with pytest.raises(SystemExit):
        run(st, w.hooks())
    assert w.events[-1][0] == "run" and w.events[-1][1]["run"] == "error" and "interrupted" in w.events[-1][1]["reason"]
    assert st.summary["run"] == "error"


def test_observation_text_is_shared_between_pages():
    w = World([{"action": "read", "urls": [LBC]}, {"action": "ask", "question": "?"}],
              pages=lambda urls: [{"url": f"{LBC}&p={i}", "final_url": f"{LBC}&p={i}", "text": "x" * 20000, "links": []} for i in range(10)])
    run(state(), w.hooks())
    pages = w.contexts[1]["observation"]["pages"]
    assert len(pages) == 10 and all(len(p["text"]) <= 2400 for p in pages)


def test_resume_state_from_events():
    import json
    events = [("run", json.dumps({"phase": "start"})),
              ("decision", json.dumps({"n": 1, "action": "read", "target": {"urls": [LBC]}, "outcome": "1 page(s) read", "notes": "A: 3 000 €"})),
              ("read", json.dumps({"pages": [{"url": LBC}, {"url": AD, "error": "timeout"}]})),
              ("jev", json.dumps({"url": AD, "status": "done"})),
              ("jev", json.dumps({"url": "https://www.leboncoin.fr/x", "status": "error"})),
              ("decision", "not json")]
    r = resume_state(events)
    assert r["notes"] == "A: 3 000 €" and r["history"][0]["action"] == "read" and r["read_urls"] == {LBC, AD}


def test_resumed_run_tells_the_model():
    w = World([{"action": "ask", "question": "?"}])
    run(state(resumed=True, history=[{"n": 1, "action": "read"}], notes="old"), w.hooks())
    assert "resumed" in w.contexts[0] and w.contexts[0]["notes"] == "old"


def test_read_mode_rules_are_in_the_context():
    w = World([{"action": "ask", "question": "?"}])
    run(state(mode="read", hint="focus on Lyon"), w.hooks())
    assert "mode_rules" in w.contexts[0] and w.contexts[0]["hint_from_supervisor"] == "focus on Lyon"


def test_the_model_is_asked_to_write_what_the_user_reads_in_the_language_of_the_task():
    w = World([{"action": "ask", "question": "?"}])
    run(state(goal="Trouve des Golf 6 à Brest"), w.hooks())
    assert "in the language of the task" in w.contexts[0]["language"] and "unless the task itself asks" in w.contexts[0]["language"]


def test_earlier_pages_are_remembered_within_a_budget():
    long = "listing " * 1000
    w = World([{"action": "read", "urls": [LBC]}, {"action": "read", "urls": [AD]}, {"action": "ask", "question": "?"}],
              pages=lambda urls: [{"url": u, "final_url": u, "title": "T", "text": long if u == LBC else "nothing more", "links": []} for u in urls])
    run(state(), w.hooks())
    third = w.contexts[2]
    assert third["observation"]["pages"][0]["url"] == AD
    assert [p["url"] for p in third["earlier_pages"]] == [LBC] and len(third["earlier_pages"][0]["text"]) == 2000


def test_memory_budget_keeps_newest_text():
    from browsie.autopilot import earlier_pages, remember
    s = state()
    for i in range(20):
        remember(s, f"{LBC}&p={i}", "", "x" * 2000)
    pages = earlier_pages(s, budget=5000)
    assert pages[0]["url"].endswith("p=19") and sum(len(p.get("text", "")) for p in pages) <= 5000
    assert len(pages) == 20 and "text" not in pages[-1]   # old pages keep their URL, not their text


def test_consent_click_does_not_stop_the_run():
    w = World([{"action": "jev", "url": LBC, "goal": "Accept the cookie banner"}, {"action": "ask", "question": "?"}],
              step_out=lambda url, goal: {"status": "done", "url": url, "actions": ["Confirmer mes choix", "Filtres"], "text": "", "links": []})
    s = run(state(mode="act"), w.hooks())
    assert s["run"] == "escalate" and "asks" in s["reason"]   # handed back by the model's question, not by the click
