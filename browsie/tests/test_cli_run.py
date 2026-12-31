"""`admin run` end to end through the CLI, on a throw-away DB: the brain and the browser executors are fakes, the
rest (task checks, sites saved, statuses, result, events, exit codes, resume, signals) is the real code."""
import json
import signal
import sys
import time
from types import SimpleNamespace

import pytest

from browsie import cli, db, human, service

LBC = "https://www.leboncoin.fr/recherche?text=golf"


def add_task(con, goal="Golf 6 sur leboncoin.fr, lecture seule", status="en_attente", sites="[]"):
    now = time.time()
    con.execute("insert into identities (name, cdp_port, novnc_port, created_at) values ('p', 9999, 6999, ?)", (now,))
    cur = con.execute("insert into tasks (identity, goal, status, created_at, updated_at, sites) values ('p',?,?,?,?,?)",
                      (goal, status, now, now, sites))
    con.commit()
    return cur.lastrowid


class FakeBrain:
    script = []

    def __init__(self, specs=None, key=None):
        self.key, self.cost = "k", 0.0

    def decide(self, ctx, refusal=None):
        FakeBrain.seen.append((ctx, refusal))
        return FakeBrain.script.pop(0), {"model": "fake@test", "ms": 1, "cost": 0}


@pytest.fixture
def wired(tmpdb, monkeypatch):
    FakeBrain.script, FakeBrain.seen = [], []
    monkeypatch.setattr("browsie.brain.Brain", FakeBrain)
    ident = {"name": "p-t1", "cdp_port": 9999, "novnc_port": 6999, "parent": "p", "proxy": "", "desired": "running", "observed": "running"}

    def prepare(con, tid, urls=None, mode="read", chosen=None):
        t = cli.get_task(con, tid)
        if t["status"] == "en_attente":
            cli.set_status(con, tid, "en_cours")
        return cli.get_task(con, tid), ident, SimpleNamespace(close=lambda: None)
    monkeypatch.setattr(cli, "_prepare", prepare)
    calls = SimpleNamespace(reads=[], steps=[], pages=None)

    def read(con, ident, tid, urls, **kw):
        calls.reads.append((urls, kw))
        pages = calls.pages(urls) if calls.pages else [{"url": u, "final_url": u, "text": "Golf 6 · 3 000 €", "links": []} for u in urls]
        db.add_event(con, tid, "read", json.dumps({"pages": [{"url": p["final_url"]} for p in pages]}))
        needs = next((p.get("needs") for p in pages if p.get("needs")), None)
        if needs:
            cli.set_status(con, tid, needs, "at x")
        return pages, {"needs": needs}
    monkeypatch.setattr(cli, "execute_read", read)
    monkeypatch.setattr(cli, "execute_step", lambda con, ident, tid, url, goal, **kw: calls.steps.append((url, goal)) or
                        {"status": "done", "url": url, "actions": [], "text": "", "links": []})
    monkeypatch.setattr(cli, "notify", lambda *a, **k: None)
    monkeypatch.setattr(cli.reconciler, "reconcile_once", lambda: None)
    return calls


def args(tid, **kw):
    base = dict(id=tid, sites=None, mode="read", hint=None, max_decisions=25, max_pages=60, max_steps=10,
                max_minutes=20, max_cost=0.10, pause="6-11", text_chars=3000, step_budget=90, models=None)
    base.update(kw)
    return SimpleNamespace(**base)


def run_cli(a, capsys):
    with pytest.raises(SystemExit) as exc:
        cli.cmd_run(a)
    lines = [json.loads(l) for l in capsys.readouterr().out.splitlines() if l.startswith("{")]
    return exc.value.code, lines


def test_proposes_and_records(tmpdb, wired, capsys):
    tid = add_task(tmpdb)
    FakeBrain.script = [{"action": "read", "urls": [LBC]}, {"action": "done", "result": "1 annonce à 3 000 €", "evidence": [LBC]}]
    code, lines = run_cli(args(tid), capsys)
    t = cli.get_task(tmpdb, tid)
    assert code == 0 and lines[-1]["run"] == "proposed" and lines[-1]["status"] == "a_verifier"
    assert t["status"] == "a_verifier" and t["result"].startswith("1 annonce à 3 000 €") and LBC in t["result"]
    assert json.loads(t["sites"]) == ["leboncoin.fr"]   # taken from the goal, saved on the task
    kinds = [r[0] for r in tmpdb.execute("select kind from events where task_id=? order by id", (tid,))]
    assert kinds.count("decision") == 2 and kinds.count("run") == 2 and "result" in kinds
    assert wired.reads[0][1]["pause"] == "6-11" and wired.reads[0][1]["echo"] is False


def test_sites_flag_wins_and_is_saved(tmpdb, wired, capsys):
    tid = add_task(tmpdb, goal="Prix MacBook sur Facebook Marketplace")
    FakeBrain.script = [{"action": "read", "urls": [LBC]}, {"action": "ask", "question": "?"}]
    code, lines = run_cli(args(tid, sites=["https://www.facebook.com/marketplace"]), capsys)
    assert json.loads(cli.get_task(tmpdb, tid)["sites"]) == ["facebook.com"]
    assert code == 2 and not wired.reads   # leboncoin was refused: not an allowed site


def test_no_site_refused(tmpdb, wired, capsys):
    tid = add_task(tmpdb, goal="Prix MacBook sur Facebook Marketplace")
    with pytest.raises(SystemExit, match="which sites"):
        cli.cmd_run(args(tid))


@pytest.mark.parametrize("status,msg", [("termine", "create a new task"), ("annulee", "create a new task"), ("a_valider", "final click")])
def test_refused_statuses(tmpdb, wired, status, msg):
    tid = add_task(tmpdb, status=status)
    with pytest.raises(SystemExit, match=msg):
        cli.cmd_run(args(tid))


def test_all_sites_paused(tmpdb, wired):
    tid = add_task(tmpdb)
    service.start_cooldown(tmpdb, "https://www.leboncoin.fr/", "test", 10)
    with pytest.raises(SystemExit, match="paused"):
        cli.cmd_run(args(tid))


def test_human_step_exit_3_and_resume(tmpdb, wired, capsys):
    tid = add_task(tmpdb)
    wired.pages = lambda urls: [{"url": u, "final_url": "https://www.leboncoin.fr/login", "text": "", "needs": "login"} for u in urls]
    FakeBrain.script = [{"action": "read", "urls": [LBC], "notes": "commencé"}]
    code, lines = run_cli(args(tid), capsys)
    assert code == 3 and cli.get_task(tmpdb, tid)["status"] == "login"
    # the human logged in; Claude runs it again: back to en_cours, with the earlier notes and history
    wired.pages = None
    FakeBrain.script = [{"action": "read", "urls": [LBC + "&page=2"]}, {"action": "done", "result": "ok", "evidence": [LBC + "&page=2"]}]
    code, lines = run_cli(args(tid, hint="logged in now"), capsys)
    ctx = FakeBrain.seen[-2][0]
    assert code == 0 and ctx["notes"] == "commencé" and ctx["history"][0]["action"] == "read" and "resumed" in ctx
    assert ctx["hint_from_supervisor"] == "logged in now"
    statuses = [r[0] for r in tmpdb.execute("select message from events where task_id=? and kind='status' order by id", (tid,))]
    assert any(s.startswith("en_cours resumed") for s in statuses)


def test_a_valider_exit_3(tmpdb, wired, capsys, monkeypatch):
    monkeypatch.setattr(cli, "kept_page_open", lambda con, tid: True)   # a page prepared with admin jev --keep
    tid = add_task(tmpdb, goal="Publie sur x.com", sites='["x.com"]')
    FakeBrain.script = [{"action": "jev", "url": "https://x.com/compose/post", "goal": "Click Post"}]
    code, lines = run_cli(args(tid, mode="act"), capsys)
    assert code == 3 and cli.get_task(tmpdb, tid)["status"] == "a_valider" and not wired.steps


def test_a_valider_without_a_prepared_page_goes_back_to_claude(tmpdb, wired, capsys, monkeypatch):
    """2026-10-09, task 107: the autopilot said « image générée, prêt à publier » with nothing prepared."""
    monkeypatch.setattr(cli, "kept_page_open", lambda con, tid: False)
    tid = add_task(tmpdb, goal="Publie sur x.com", sites='["x.com"]')
    FakeBrain.script = [{"action": "jev", "url": "https://x.com/compose/post", "goal": "Click Post"}]
    code, lines = run_cli(args(tid, mode="act"), capsys)
    assert code == 2 and cli.get_task(tmpdb, tid)["status"] != "a_valider" and "prepared page" in lines[-1]["reason"]


def test_a_run_never_takes_back_the_step_it_asked_the_user_for(tmpdb, monkeypatch):
    """Trial, 31/12/2026: « login » then, 2 s later, `task set N en_cours --detail "waiting for login"`: no button left to sign in."""
    service.create_profile(tmpdb, "p")
    tid = service.add_task(tmpdb, "p", "g", quiet=True)
    put = lambda status: cli.cmd_task(SimpleNamespace(action="set", id=tid, status=status, detail="x", no_page=False, click=None))
    tmpdb.execute("update tasks set status='login' where id=?", (tid,))
    tmpdb.commit()
    monkeypatch.setenv("BROWSIE_AGENT", "1")
    for status in ("en_cours", "annulee"):
        with pytest.raises(SystemExit, match="waits for the user"):
            put(status)
    assert tmpdb.execute("select status from tasks where id=?", (tid,)).fetchone()[0] == "login"
    monkeypatch.delenv("BROWSIE_AGENT")   # a person at the terminal signed in on the screen: they may
    put("en_cours")
    assert tmpdb.execute("select status from tasks where id=?", (tid,)).fetchone()[0] == "en_cours"


def test_a_task_waiting_for_a_login_is_not_turned_into_a_last_click(tmpdb, monkeypatch):
    # 2026-12-30: the pilot replaced « login » by « a_valider »: the page asked for a last click over a login form
    monkeypatch.setattr(cli, "kept_page_open", lambda con, tid: True)
    tid = tmpdb.execute(
        "insert into tasks (identity, goal, status, created_at, updated_at) values ('shop', 'x', 'login', 1, 1)").lastrowid
    tmpdb.commit()
    with pytest.raises(SystemExit, match="already waits for the user"):
        cli.cmd_task(SimpleNamespace(action="set", id=tid, status="a_valider", detail="log in please", no_page=False, click=None))
    assert tmpdb.execute("select status from tasks where id=?", (tid,)).fetchone()[0] == "login"
    cli.cmd_task(SimpleNamespace(action="set", id=tid, status="a_valider", detail="ready", no_page=False, click="Post"))
    assert tmpdb.execute("select status from tasks where id=?", (tid,)).fetchone()[0] == "a_valider"


def test_a_blocked_task_can_still_hand_over_a_text(tmpdb, monkeypatch):
    monkeypatch.setattr(cli, "kept_page_open", lambda con, tid: False)
    tid = tmpdb.execute(
        "insert into tasks (identity, goal, status, created_at, updated_at) values ('shop', 'x', 'bloque', 1, 1)").lastrowid
    tmpdb.commit()
    cli.cmd_task(SimpleNamespace(action="set", id=tid, status="a_valider", detail="the draft", no_page=True, click=None))
    t = cli.get_task(tmpdb, tid)
    assert t["status"] == "a_valider" and "text to copy: the draft" in t["detail"]


def test_task_set_a_valider_needs_a_page_or_no_page(tmpdb, monkeypatch):
    monkeypatch.setattr(cli, "kept_page_open", lambda con, tid: False)
    tid = add_task(tmpdb)
    with pytest.raises(SystemExit, match="--no-page"):
        cli.cmd_task(SimpleNamespace(action="set", id=tid, status="a_valider", detail="prêt", no_page=False))
    cli.cmd_task(SimpleNamespace(action="set", id=tid, status="a_valider", detail="brouillon", no_page=True))
    t = cli.get_task(tmpdb, tid)
    assert t["status"] == "a_valider" and t["detail"].startswith(human.NO_PAGE) and "text to copy: brouillon" in t["detail"]


def test_escalate_keeps_task_running(tmpdb, wired, capsys):
    tid = add_task(tmpdb)
    FakeBrain.script = [{"action": "ask", "question": "Quelle région ?"}]
    code, lines = run_cli(args(tid), capsys)
    assert code == 2 and cli.get_task(tmpdb, tid)["status"] == "en_cours" and "Quelle région" in lines[-1]["reason"]


def test_signal_mid_run_prints_and_records(tmpdb, wired, capsys):
    tid = add_task(tmpdb)
    wired.pages = lambda urls: (_ for _ in ()).throw(SystemExit(128 + signal.SIGTERM))
    FakeBrain.script = [{"action": "read", "urls": [LBC]}]
    code, lines = run_cli(args(tid), capsys)
    assert code == 128 + signal.SIGTERM and lines[-1]["run"] == "error" and "interrupted" in lines[-1]["reason"]
    end = [json.loads(m) for (m,) in tmpdb.execute("select message from events where task_id=? and kind='run' order by id", (tid,))][-1]
    assert end["phase"] == "end" and end["run"] == "error"
    for sig in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):   # leave the test process as it was
        signal.signal(sig, signal.SIG_DFL if sig != signal.SIGINT else signal.default_int_handler)


def test_task_add_sites(tmpdb, capsys, monkeypatch):
    add_task(tmpdb)
    cli.cmd_task(SimpleNamespace(action="add", identity="p", goal="x", shared=False, sites=["leboncoin.fr", "www.lacentrale.fr"]))
    tid = int(capsys.readouterr().out.strip())
    assert json.loads(cli.get_task(tmpdb, tid)["sites"]) == ["leboncoin.fr", "lacentrale.fr"]
    with pytest.raises(SystemExit, match="not a site"):
        cli.cmd_task(SimpleNamespace(action="add", identity="p", goal="x", shared=False, sites=["nope"]))


def test_a_hand_off_detail_names_its_site_for_the_human_step_code(tmpdb):
    """cli._handoff writes the detail the human step reads its site from (Skip on Telegram, « done by hand on X »)."""
    tid = add_task(tmpdb)
    ident = {"cdp_port": 1, "name": "p", "proxy": "", "parent": ""}
    for needs, status in (("captcha", "captcha"), ("2fa", "2fa"), ("blocked", "bloque")):
        cli._handoff(tmpdb, tid, ident, needs, "https://www.example.fr/login?x=1", "https://start.example.fr/")
        t = cli.get_task(tmpdb, tid)
        assert t["status"] == status and t["detail"] == "on https://www.example.fr/login?x=1"
        assert human.step_site(t) == "example.fr"


def test_warming_changes_no_status_and_the_first_command_waits_for_it(tmpdb, monkeypatch):
    import threading
    seen = []
    monkeypatch.setattr(cli, "_prepare", lambda con, tid, urls=None, mode="read", chosen=None, warm=False: seen.append(warm) or (None, None, SimpleNamespace(close=lambda: None)))
    tid = add_task(tmpdb, status="en_attente")
    cli.cmd_warm(SimpleNamespace(id=tid))
    assert seen == [True] and cli.get_task(tmpdb, tid)["status"] == "en_attente"
    done = []
    with cli._warming(tid, own=True):
        th = threading.Thread(target=lambda: [done.append(w.__enter__()) for w in [cli._warming(tid)]])
        th.start()
        th.join(0.3)
        assert not done
    th.join(2)
    assert done


def test_warming_leaves_a_paused_site_alone(tmpdb, monkeypatch):
    monkeypatch.setattr(cli, "_prepare", lambda *a, **k: pytest.fail("a browser started for nothing"))
    monkeypatch.setattr(cli.egress, "decide", lambda con, t, urls=None: ("home", "test"))
    tid = add_task(tmpdb, status="en_attente", goal="read https://www.leboncoin.fr/x")
    service.start_cooldown(tmpdb, "https://www.leboncoin.fr/", "test", 10)
    cli.cmd_warm(SimpleNamespace(id=tid))
