"""A password written in a request leaves with the end of its task (#30), and a login done during a run is not done twice."""
import json
import time

import pytest

from browsie import db, human, launcher, orchestrator, passwords, service


@pytest.fixture
def con(tmpdb, tmp_path, monkeypatch):
    from browsie import reconciler
    monkeypatch.setattr(launcher, "LOGS", tmp_path / "claude")
    monkeypatch.setattr(reconciler, "reconcile_once", lambda: None)
    (tmp_path / "claude").mkdir()
    service.ensure_default(tmpdb)
    return tmpdb


@pytest.mark.parametrize("text,found", [
    ("log in with my username gertrude and password demo1234, download the invoice", ["demo1234"]),
    ("password: sunshine, then post", ["sunshine"]),
    ("(same password for both: demo1234)", ["demo1234"]),
    ("the password is Tr0ub4dor&3.", ["Tr0ub4dor&3"]),
    ('mot de passe "soleil" puis télécharge', ["soleil"]),
    ("mdp = a.b-c9", ["a.b-c9"]),
    ("change my password on the site", []),
    ("reset the password and write to @bob2 about it", []),
    ("type the password on clipfeed.test, then find 3 bikes under 3000", []),
    ("send the password reset mail to lea9@mail.test", []),
    ("my password is sunshine", ["sunshine"]),
    ("mon mot de passe est soleil, prends la facture", ["soleil"]),
    ("login gertrude / demo1234 then get the invoice", ["demo1234"]),
    ("user: gertrude, pass: demo1234", ["demo1234"]),
    ("Passwords: aaaa1 and bbbb2, one for each", ["aaaa1", "bbbb2"]),
    ("password for site northbay test account is demo1234", ["demo1234"]),
    ("password demo1234.\nThen get the invoice", ["demo1234"]),
    # better one missed than a request spoiled
    ("Check the price of the Navigo pass 2027 every month", []),
    ("Find a museum pass: Paris, 4 days", []),
    ("get my boarding pass for flight AF1234", []),
    ("compare password managers in 2027", []),
    ("log in with my saved password and find the RTX4090 price", []),
    ("tell me if the password is wrong, then stop", []),
    ("the login page asks for a password: open the page and tell me", []),
    ("compare user reviews / prices of 12 phones", []),
    ("", []),
])
def test_what_is_a_password(text, found):
    assert passwords.find(text) == found


def test_only_the_whole_word_is_hidden():
    assert passwords.without("demo1234 demo12345", ["demo1234"]) == f"{passwords.HIDDEN} demo12345"
    assert passwords.without(json.dumps({"p": 'a"b1'}), ['a"b1']) == json.dumps({"p": passwords.HIDDEN}, ensure_ascii=False)


def ended(con, tid, status="termine", launch="finie"):
    con.execute("update tasks set status=?, launch=?, updated_at=? where id=?", (status, launch, time.time() + 1, tid))
    con.commit()


def test_it_leaves_with_the_end_of_the_task(con, tmp_path):
    passwords.tick(con)
    goal = "On northbay.test, username gertrude and password demo1234, get the invoice"
    aid = orchestrator.add(con, goal, "test")
    con.execute("insert into schedules (identity, goal, cron, created_at) values ('browsie', ?, '0 9 5 * *', 1)", (goal,))
    tid = service.add_task(con, "browsie", goal)
    other = service.add_task(con, "browsie", "Say demo1234")
    con.execute("update tasks set schedule=1 where id=?", (tid,))
    con.execute("update asks set created=?, plan=? where id=?", (json.dumps([{"kind": "schedule", "id": 1}]), json.dumps({"items": [{"goal": goal}]}), aid))
    db.add_event(con, tid, "note", "typed demo1234")
    log = tmp_path / "claude" / f"{tid}.log"
    log.write_text("goal: password demo1234\n")
    con.commit()
    assert passwords.tick(con) == []   # it still goes: the AI may need it
    ended(con, tid, launch="en_cours")
    assert passwords.tick(con) == []   # its run has not said its last words
    ended(con, other)
    assert passwords.tick(con) == []
    con.execute("update tasks set launch='finie' where id=?", (tid,))
    assert passwords.tick(con) == [tid]
    left = [*con.execute("select goal from tasks where id=?", (tid,)).fetchone(), *con.execute("select goal from schedules").fetchone(),
            *con.execute("select text, plan from asks").fetchone(), log.read_text(),
            *[r[0] for r in con.execute("select message from events where task_id=?", (tid,))]]
    assert not [x for x in left if "demo1234" in x] and "gertrude" in left[0]
    assert con.execute("select goal from tasks where id=?", (other,)).fetchone()[0] == "Say demo1234"


def test_a_repeat_that_failed_keeps_it(con):
    passwords.tick(con)
    con.execute("insert into schedules (identity, goal, cron, created_at) values ('browsie', 'password demo1234', '0 9 5 * *', 1)")
    tid = service.add_task(con, "browsie", "password demo1234")
    con.execute("update tasks set schedule=1 where id=?", (tid,))
    ended(con, tid, "echec")
    passwords.tick(con)
    con.execute("update tasks set updated_at=? where id=?", (time.time() - passwords.RETRY_S - 5, tid))
    con.commit()
    assert passwords.tick(con) == [tid]
    assert con.execute("select goal from schedules").fetchone()[0] == "password demo1234"


def test_past_tasks_are_left_as_they_are(con):
    tid = service.add_task(con, "browsie", "password demo1234")
    ended(con, tid)
    con.execute("update tasks set updated_at=1")
    assert passwords.tick(con) == [] == passwords.tick(con)
    assert "demo1234" in con.execute("select goal from tasks").fetchone()[0]


def test_a_login_the_run_went_past_is_not_done_again(con):
    tid = service.add_task(con, "browsie", "Get the invoice")
    con.execute("update tasks set launch='en_cours', launch_engine='sonnet', status='login', detail='on https://northbay.test/' where id=?", (tid,))
    con.commit()
    human.step_done(con, tid, "test")
    note = con.execute("select followup from tasks").fetchone()[0]
    assert note
    launcher.taken_up(con)
    assert con.execute("select followup from tasks").fetchone()[0] == note   # still going: its next turn needs it
    ended(con, tid)
    launcher.taken_up(con)
    assert con.execute("select followup from tasks").fetchone()[0] == ""
    con.execute("update tasks set followup=?", (note + "\n\nAlso get November",))
    launcher.taken_up(con)
    assert "November" in con.execute("select followup from tasks").fetchone()[0]


def test_a_sign_in_alone_starts_no_ai(con):
    tid = service.add_task(con, "browsie", "Sign in to clipfeed.test")
    con.execute("update tasks set status='login', detail='login needed on https://clipfeed.test/' where id=?", (tid,))
    db.add_event(con, tid, "status", "login login needed on https://clipfeed.test/")
    con.commit()
    human.step_done(con, tid, "test")
    t = con.execute("select * from tasks").fetchone()
    assert (t["launch"], t["wish"]) == ("", "termine") and "signed in to clipfeed.test" in t["result"]
    assert service.had_handoff(con, tid)   # what is asked next pulls that login into its copy, before Chrome wrote it to disk
    launcher.wishes(con)
    assert con.execute("select status from tasks").fetchone()[0] == "termine"


def test_plan_it_and_do_it_now(con):
    aid = orchestrator.add(con, "each month", "test")
    item = {"identity": "browsie", "goal": "Get the invoice", "cron": "0 9 5 * *", "run_at": None, "missing": []}
    con.execute("update asks set status='prete', plan=? where id=?", (json.dumps({"items": [item]}), aid))
    con.commit()
    assert [c["kind"] for c in orchestrator.create(con, aid, "test", now=True)] == ["task", "schedule"]
    assert con.execute("select count(*) from events where message like 'Already planned%'").fetchone()[0] == 1


def test_the_repeat_made_with_it_loses_it_too(con):
    passwords.tick(con)
    aid = orchestrator.add(con, "each month, password demo1234", "test")
    item = {"identity": "browsie", "goal": "Get it, password demo1234", "cron": "0 9 5 * *", "run_at": None, "missing": []}
    con.execute("update asks set status='prete', plan=? where id=?", (json.dumps({"items": [item]}), aid))
    con.commit()
    task, plan = orchestrator.create(con, aid, "test", now=True)
    ended(con, task["id"])
    assert passwords.tick(con) == [task["id"]]
    assert "demo1234" not in con.execute("select goal from schedules where id=?", (plan["id"],)).fetchone()[0]


def test_a_common_word_goes_only_where_it_is_the_password(con):
    passwords.tick(con)
    tid = service.add_task(con, "browsie", "password: Paris, then list the museums of Paris")
    con.execute("update tasks set result='Paris: 130 museums', output=? where id=?", (json.dumps({"rows": [["Paris", 130]]}), tid))
    ended(con, tid)
    assert passwords.tick(con) == [tid]
    t = con.execute("select * from tasks where id=?", (tid,)).fetchone()
    assert t["goal"] == f"password: {passwords.HIDDEN}, then list the museums of Paris"
    assert t["result"] == "Paris: 130 museums" and json.loads(t["output"]) == {"rows": [["Paris", 130]]}


def test_a_task_that_failed_keeps_it_a_day_for_another_try(con):
    passwords.tick(con)
    tid = service.add_task(con, "browsie", "password demo1234")
    ended(con, tid, "echec")
    assert passwords.tick(con) == [] == passwords.tick(con)
    con.execute("update tasks set updated_at=? where id=?", (time.time() - passwords.RETRY_S - 5, tid))
    con.commit()
    assert passwords.tick(con) == [tid]


def test_no_screen_shows_it_before_the_end(con):
    from browsie import app, telegram
    goal = "Get the invoice, password demo1234"
    aid = orchestrator.add(con, goal, "test")
    item = {"identity": "browsie", "goal": goal, "when": "now", "launch": "", "launch_label": "", "notes": []}
    con.execute("update asks set status='prete', plan=? where id=?", (json.dumps({"items": [item]}), aid))
    con.commit()
    a = orchestrator.get(con, aid)
    assert "demo1234" not in a["shown"] + a["plan"]["items"][0]["shown"] and a["text"] == goal   # « Edit it » needs the words
    assert "demo1234" not in passwords.hide("Done with demo1234", goal)
    source = "".join((app.Path(app.__file__).parent / f).read_text() for f in ("watch.py", "remote.py"))
    assert source.count("passwords.hide(t[\"goal\"])") == 2
    assert "demo1234" not in "\n".join(telegram._item_lines({**item, "sites": [], "egress": "auto", "depth": "", "shared": False, "quiet": False, "decision": ""}))
