"""How far a launched run goes (depth.py): rapide | normal | fond, chosen per task, shaping the run's prompt and its time."""
import json
import time

import pytest

from browsie import app, depth, launcher, orchestrator, schedule, service


@pytest.fixture
def prof(tmpdb):
    tmpdb.execute("insert into identities (name,cdp_port,novnc_port,created_at) values ('p',9301,6301,?)", (time.time(),))
    tmpdb.commit()
    return tmpdb


def level(con, tid):
    return con.execute("select depth from tasks where id=?", (tid,)).fetchone()[0]


def test_check_reads_the_words_and_refuses_the_rest():
    assert depth.check("") == depth.check(None) == "normal"
    assert depth.check(" Rapide ") == "rapide" and depth.check("à fond") == "fond"
    assert depth.check(" Quick ") == "rapide" and depth.check("Thorough") == "fond" and depth.check("deep") == "fond"   # the page's words
    assert [depth.LABELS[k] for k in depth.CHOICES] == ["Quick", "Normal", "Thorough"]
    with pytest.raises(depth.BadDepth):
        depth.check("turbo")


def test_a_task_is_normal_unless_asked(prof):
    assert level(prof, service.add_task(prof, "p", "g")) == "normal"
    assert level(prof, service.add_task(prof, "p", "g", depth="fond")) == "fond"
    with pytest.raises(service.Refused, match="unknown level"):
        service.add_task(prof, "p", "g", depth="turbo")


def test_the_page_and_the_launch_set_the_level(prof):
    tid = app.create_task(app.NewTask(identity="p", goal="g", depth="rapide"))["id"]
    assert level(prof, tid) == "rapide"
    app.launch_task(tid, app.Launch(engine="haiku", depth="fond"))   # « Lancer avec » changes it for this run
    assert level(prof, tid) == "fond"
    other = app.create_task(app.NewTask(identity="p", goal="g", depth="fond"))["id"]
    app.launch_task(other, app.Launch(engine="haiku"))               # nothing said: the task keeps its own
    assert level(prof, other) == "fond"


def test_set_depth_is_noted_and_refuses_an_unknown_task(prof):
    tid = service.add_task(prof, "p", "g")
    assert service.set_depth(prof, tid, "rapide") == "rapide" and level(prof, tid) == "rapide"
    assert prof.execute("select message from events where task_id=? and kind='note'", (tid,)).fetchone()[0] == "Level: quick"
    prof.execute("update tasks set updated_at=1 where id=?", (tid,))
    prof.commit()
    service.set_depth(prof, tid, "normal")
    assert prof.execute("select updated_at from tasks where id=?", (tid,)).fetchone()[0] == 1   # not pilot activity
    with pytest.raises(service.Refused):
        service.set_depth(prof, 999, "fond")


def test_the_rules_follow_the_level():
    for engine in ("sonnet", "sonnet-moi"):
        fond, rapide, normal = (launcher.rules_for(engine, x) for x in ("fond", "rapide", "normal"))
        assert "ALL the result pages" in fond and "QUICK level" not in fond
        assert "QUICK level" in rapide and "ALL the" not in rapide
        assert "ALL the" not in normal and "QUICK level" not in normal
        for r in (fond, rapide, normal):
            assert launcher.DEPTH_SLOT.strip() not in r and "check before `termine`" in r   # the rest never changes
    assert "<your scratchpad>" in launcher.rules_for("sonnet-moi", "fond")   # « Mon Claude » reads without the inbox


def test_the_time_ceiling_follows_the_level(monkeypatch):
    monkeypatch.delenv("CLAUDE_MAX_MINUTES", raising=False)
    assert [launcher.max_minutes(x) for x in ("rapide", "normal", "fond")] == [10, 20, 60]
    monkeypatch.setenv("CLAUDE_MAX_MINUTES", "15")   # the machine-wide ceiling still wins
    assert [launcher.max_minutes(x) for x in ("rapide", "normal", "fond")] == [10, 15, 15]


def test_a_run_gets_its_level_in_prompt_and_time(prof, monkeypatch):
    seen = {}

    class P:
        pid, returncode = 424242, 0   # pid inventé, jamais 1 (killpg(1) = kill(-1))
        def __init__(self, cmd, env, **kw):
            seen["env"] = env
        def communicate(self, prompt, timeout=None):
            seen.update(prompt=prompt, timeout=timeout)
            return '{"result": "ok"}', None
    monkeypatch.setattr(launcher.subprocess, "Popen", P)
    monkeypatch.setattr("browsie.cli.notify", lambda *a, **k: None)
    monkeypatch.delenv("CLAUDE_MAX_MINUTES", raising=False)
    for lvl, minutes in (("rapide", 10), ("normal", 20), ("fond", 60)):
        tid = service.add_task(prof, "p", "g", quiet=True, depth=lvl)
        launcher._run(prof.execute("select * from tasks where id=?", (tid,)).fetchone())
        assert seen["timeout"] == minutes * 60 and seen["env"]["BASH_MAX_TIMEOUT_MS"] == str(minutes * 60_000)
        assert ("ALL the result pages" in seen["prompt"]) == (lvl == "fond") and ("QUICK level" in seen["prompt"]) == (lvl == "rapide")


def test_a_schedule_creates_its_tasks_at_its_level(prof):
    sid = service.add_schedule(prof, "p", "g", "* * * * *", depth="fond")
    assert prof.execute("select depth from schedules where id=?", (sid,)).fetchone()[0] == "fond"
    assert schedule.fire(prof, prof.execute("select * from schedules").fetchone()) == 1
    assert level(prof, 1) == "fond"
    with pytest.raises(service.Refused, match="unknown level"):
        service.add_schedule(prof, "p", "g", "* * * * *", depth="turbo")


def test_the_words_choose_the_level_else_the_form_else_normal(prof):
    def read(**item):
        c = lambda h, m, user: (json.dumps({"tasks": [{"profile": "p", "goal": "g", **item}], "note": ""}), {"ms": 1, "cost": 0})
        return orchestrator.read(prof, "x", completer=c)["items"][0]["depth"]
    assert read(depth="fond") == "fond" and read(depth="rapide") == "rapide" and read() == "normal"
    assert read(depth="turbo") == "normal"   # a level the code does not know is never invented
    plan = orchestrator.read(prof, "x", {"depth": "rapide"},
                             completer=lambda h, m, user: (json.dumps({"tasks": [{"profile": "p", "goal": "g"}]}), {"ms": 1, "cost": 0}))
    assert plan["items"][0]["depth"] == "rapide"


def test_a_plan_is_created_at_its_level(prof):
    out = orchestrator.create_item(prof, {"identity": "p", "goal": "g", "depth": "fond"}, "test")
    assert level(prof, out["id"]) == "fond"


def test_the_form_level_reaches_the_words_reader(prof):
    aid = app.create_ask(app.NewAsk(text="liste les annonces", identity="p", depth="fond"))["id"]
    assert json.loads(prof.execute("select defaults from asks where id=?", (aid,)).fetchone()[0])["depth"] == "fond"


def test_a_plan_stored_before_the_level_existed_still_reads(prof):
    from browsie import telegram
    old = {"identity": "p", "goal": "g", "sites": [], "launch": "", "launch_label": "", "decision": "", "egress": "auto",
           "quiet": False, "shared": False, "cron": "", "run_at": None, "when": "maintenant", "notes": [], "missing": []}
    assert telegram._item_lines(old)   # no KeyError


def test_an_admin_run_stays_inside_its_levels_ceiling():
    assert all(depth.RUN_MINUTES[k] < depth.MINUTES[k] for k in depth.CHOICES)


def test_the_answer_is_short_and_in_the_language_of_the_request():
    """A question in French had 299 words of English back (task 2554, 2027-01-01), and a page that says nothing had become a « no » (2558)."""
    from browsie import launcher, orchestrator
    for engine in ("sonnet", "moi"):
        for lvl in ("rapide", "normal", "fond"):
            r = launcher.rules_for(engine, lvl)
            assert "in the language of their request" in r and "in English" not in r
            assert "its first sentence answers" in r and 'never a "no"' in r
    assert "in the language of the request" in orchestrator.SYSTEM


def test_telegram_cuts_an_answer_where_the_app_folds_it():
    from browsie.telegram import _lead
    detail = "\n\n## Detail\n" + "word " * 60
    lead = "Yes, both are easy to reach on foot from the campsite."
    assert _lead(lead + detail) == lead and _lead(lead + detail, True).endswith("word")
    for short in ("Here it is.", "You pressed it. What Browsie wrote just before:"):
        assert "Detail" in _lead(short + detail)
    assert "Detail" in _lead(lead + "\n\n## Detail\nshort") and _lead("") == ""
