"""The task lifecycle fixes of the 2026-10-10 audit (items M1, M7, M8, M9, M12, D1/D2, D4, D6, the launcher's phone
message): offline, fakes for the browser and for `claude`."""
import json
import time
from types import SimpleNamespace

import pytest

from browsie import cli, db, egress, launcher, media, reconciler, service


@pytest.fixture(autouse=True)
def quiet_host(monkeypatch, tmp_path):
    monkeypatch.setattr(egress, "load_env", lambda: None)
    monkeypatch.setattr(cli.reconciler, "reconcile_once", lambda: None)
    monkeypatch.setattr(cli, "notify", lambda *a, **k: None)
    monkeypatch.setattr("browsie.runtime.DATA", tmp_path / "data")   # egress.note_proxy_failure writes its cache there


@pytest.fixture
def proxy_env(monkeypatch):
    for k, v in (("PROXY_HOST", "gw.example"), ("PROXY_USER", "u"), ("PROXY_PASS", "p")):
        monkeypatch.setenv(k, v)


@pytest.fixture
def profile(tmpdb, tmp_path, monkeypatch):
    monkeypatch.setattr(service, "PROFILES_DIR", tmp_path / "profiles")
    monkeypatch.setattr(service, "_slot_free", lambda port: True)
    service._insert(tmpdb, "pro")
    tmpdb.commit()
    (tmp_path / "profiles" / "pro" / "Default").mkdir(parents=True)
    return tmp_path / "profiles"


def task(con, sites=(), goal="lire", **cols):
    tid = service.add_task(con, "pro", goal, list(sites))
    for k, v in cols.items():
        con.execute(f"update tasks set {k}=? where id=?", (v, tid))
    con.commit()
    return con.execute("select * from tasks where id=?", (tid,)).fetchone()


class Proc:
    def __init__(self, lines):
        self.stdout = iter(json.dumps(x) + "\n" for x in lines)
    def wait(self):
        return 0


# ---- M1: the proxy itself fails on the first pages ------------------------------------------------------------------

PROXY_ERR = "RuntimeError: net::ERR_PROXY_AUTH_UNSUPPORTED"


def test_a_proxy_error_on_the_first_pages_sends_an_auto_task_home(tmpdb, profile, proxy_env, monkeypatch, capsys):
    """Task 113: every page failed with ERR_PROXY_AUTH_UNSUPPORTED and the task died. Now the read goes on from this
    machine's IP, noted in the timeline, and the provider is remembered as failing for the next decisions."""
    t = egress.ensure_decided(tmpdb, task(tmpdb, ["github.com"]))
    ident = service.ensure_worker(tmpdb, t)
    assert ident["proxy"] == "residential"
    urls = ["https://github.com/a", "https://github.com/b"]
    monkeypatch.setattr(cli, "_run_child", lambda cmd, **kw: Proc([{"page": 1, "url": urls[0], "error": PROXY_ERR},
                                                                     {"end": {"pages": 0, "error": PROXY_ERR}}]))
    monkeypatch.setattr(cli, "_handoff", lambda *a: pytest.fail("not a hand-off"))
    pages, end = cli.execute_read(tmpdb, ident, t["id"], urls, echo=False)
    assert end["switched"] == "home" and end["unread"] == urls
    t = cli.get_task(tmpdb, t["id"])
    assert t["egress_used"] == "home" and t["worker"] is None   # the blank copy is dropped, the profile copy comes next
    notes = [m for (m,) in tmpdb.execute("select message from events where task_id=? and kind='note'", (t["id"],))]
    assert any("residential proxy error: net::ERR_PROXY_AUTH_UNSUPPORTED" in m for m in notes)
    from browsie import runtime
    assert json.loads((runtime.DATA / "proxy-probe.json").read_text())["refused"].startswith("net::ERR_PROXY")   # remembered 5 min
    assert json.loads(capsys.readouterr().out.strip().splitlines()[-1])["switched"] == "home"


def test_a_proxy_error_on_an_explicit_proxy_task_fails_clearly(tmpdb, profile, proxy_env, monkeypatch):
    t = egress.ensure_decided(tmpdb, task(tmpdb, ["github.com"], egress="proxy"))
    ident = service.ensure_worker(tmpdb, t)
    monkeypatch.setattr(cli, "_run_child", lambda cmd, **kw: Proc([{"end": {"pages": 0, "error": PROXY_ERR}}]))
    pages, end = cli.execute_read(tmpdb, ident, t["id"], ["https://github.com/a"], echo=False)
    assert "switched" not in end and end["error"].startswith("the residential proxy is failing")
    assert cli.get_task(tmpdb, t["id"])["egress_used"] == "proxy"   # never this machine's IP
    # the step too
    class Done:
        def communicate(self):
            return json.dumps({"status": "error", "url": None, "actions": [], "needs": None, "text": "", "error": PROXY_ERR}), ""
    monkeypatch.setattr(cli, "_run_child", lambda cmd, **kw: Done())
    out = cli.execute_step(tmpdb, ident, t["id"], "https://github.com/a", "lire")
    assert "switched" not in out and "the residential proxy is failing" in out["error"]


def test_a_task_asked_on_the_proxy_never_goes_home(tmpdb, profile, proxy_env):
    """« IP masquée » (--egress proxy): whatever asks for it, switch_home refuses, the task stays on the proxy."""
    t = egress.ensure_decided(tmpdb, task(tmpdb, ["github.com"], egress="proxy"))
    with pytest.raises(service.Refused, match="must go out through the residential proxy"):
        egress.switch_home(tmpdb, t, "residential proxy error: net::ERR_PROXY_CONNECTION_FAILED")
    assert cli.get_task(tmpdb, t["id"])["egress_used"] == "proxy"


def test_a_proxy_error_on_a_step_switches_home_and_cmd_read_exits_on_the_explicit_one(tmpdb, profile, proxy_env, monkeypatch):
    t = egress.ensure_decided(tmpdb, task(tmpdb, ["github.com"]))
    ident = service.ensure_worker(tmpdb, t)
    class Done:
        def communicate(self):
            return json.dumps({"status": "error", "url": None, "actions": [], "needs": None, "text": "", "error": PROXY_ERR}), ""
    monkeypatch.setattr(cli, "_run_child", lambda cmd, **kw: Done())
    out = cli.execute_step(tmpdb, ident, t["id"], "https://github.com/a", "lire")
    assert out["switched"] == "home" and cli.get_task(tmpdb, t["id"])["egress_used"] == "home"
    # cmd_read on a --egress proxy task: the summary, then a clear exit (no silent empty read)
    t2 = task(tmpdb, ["github.com"], egress="proxy")
    monkeypatch.setattr(cli, "_prepare", lambda con, tid, urls=None, mode="read", chosen=None: (cli.get_task(con, tid), ident, SimpleNamespace(close=lambda: None)))
    monkeypatch.setattr(cli, "execute_read", lambda con, ident, tid, urls, **kw: ([], {"error": cli._proxy_error_fr(tid, PROXY_ERR)}))
    with pytest.raises(SystemExit, match="the residential proxy is failing"):
        cli.cmd_read(SimpleNamespace(id=t2["id"], urls=["https://github.com/a"], links=None, pause="6-11", scroll=0, text_chars=100,
                                     link_cards=False, images=False, click=None, page_data=False))


def test_proxy_error_words():
    assert egress.proxy_error("RuntimeError: net::ERR_PROXY_CONNECTION_FAILED") == "net::ERR_PROXY_CONNECTION_FAILED"
    assert egress.proxy_error("net::ERR_TUNNEL_CONNECTION_FAILED") and egress.proxy_error("HTTP/1.1 407 Proxy Authentication Required")
    assert egress.proxy_error("relay: USER_RATE_LIMIT_EXCEEDED") == "USER_RATE_LIMIT_EXCEEDED"
    assert not egress.proxy_error("TimeoutError: page load") and not egress.proxy_error(None) and not egress.proxy_error("net::ERR_NAME_NOT_RESOLVED")


# ---- M7: a command without a URL does not fix the way out -----------------------------------------------------------

def test_a_command_without_a_url_waits_for_the_first_one(tmpdb, profile, proxy_env):
    t = egress.ensure_decided(tmpdb, task(tmpdb, []))          # admin exec / image: no URL, no site known
    assert t["egress_used"] == egress.PENDING
    row = service.ensure_worker(tmpdb, t)                      # a provisional copy of the profile meanwhile
    assert row["proxy"] == ""
    t = egress.ensure_decided(tmpdb, cli.get_task(tmpdb, t["id"]))   # another no-URL command: still waiting, same copy
    assert t["egress_used"] == egress.PENDING and t["worker"] == row["name"]
    t = egress.ensure_decided(tmpdb, t, ["https://quotes.toscrape.com/"])   # first URL, no account: the proxy
    assert t["egress_used"] == "proxy" and t["worker"] is None
    assert t["spare"] == row["name"]                             # the provisional copy (its terminal's /work) waits beside it
    notes = [m for (m,) in tmpdb.execute("select message from events where task_id=? and kind='note'", (t["id"],))]
    assert notes[0].startswith("Internet exit: not decided yet") and notes[-1].startswith("Internet exit: undercover")


def test_the_first_url_can_also_fix_home_and_the_goal_s_sites_count(tmpdb, profile, proxy_env):
    tmpdb.execute("update identities set accounts=? where name='pro'", (json.dumps(["x.com"]),))
    tmpdb.commit()
    t = egress.ensure_decided(tmpdb, task(tmpdb, [], goal="poster un fil"))   # an action in the profile's name
    row = service.ensure_worker(tmpdb, t)
    t = egress.ensure_decided(tmpdb, cli.get_task(tmpdb, t["id"]), ["https://x.com/compose"])
    assert t["egress_used"] == "home" and t["worker"] == row["name"]   # the copy stays, nothing dropped
    t3 = egress.ensure_decided(tmpdb, task(tmpdb, [], goal="lire"))    # a read: a few pages with the account, many undercover
    service.ensure_worker(tmpdb, t3)
    assert egress.ensure_decided(tmpdb, cli.get_task(tmpdb, t3["id"]), ["https://x.com/explore"])["egress_used"] == "home"
    many = [f"https://x.com/explore?{i}" for i in range(egress.BATCH)]
    assert egress.ensure_decided(tmpdb, cli.get_task(tmpdb, t3["id"]), many)["egress_used"] == "proxy"
    t2 = egress.ensure_decided(tmpdb, task(tmpdb, [], goal="poster sur x.com"))   # the goal names the site: decided at once
    assert t2["egress_used"] == "home"


# ---- M8: a human step done without « C'est fait » -------------------------------------------------------------------

def test_a_step_after_a_human_status_puts_the_task_back_en_cours(tmpdb, profile, monkeypatch):
    import socket
    monkeypatch.setattr(service, "wait_ready", lambda port, timeout=90: True)
    monkeypatch.setattr(socket, "create_connection", lambda *a, **k: SimpleNamespace(close=lambda: None))
    monkeypatch.setattr(cli, "DATA", profile.parent / "data")
    pulled = []
    monkeypatch.setattr(service, "sync_cookies_forward", lambda con, tid: pulled.append(tid))
    for status in ("login", "captcha", "2fa", "bloque"):
        t = task(tmpdb, ["a.fr"], status=status, detail="connexion requise sur https://a.fr/login")
        tmpdb.execute("update identities set observed='running' where parent='pro' or name='pro'")
        tmpdb.commit()
        t2, ident, lock = cli._prepare(tmpdb, t["id"], ["https://a.fr/x"])
        lock.close()
        got = cli.get_task(tmpdb, t["id"])
        assert got["status"] == "en_cours" and got["detail"].startswith("resumed after"), status
        assert pulled == [t["id"]]   # its copy is new and the profile is up: a login of a moment ago is not on its disk yet
        pulled.clear()


# ---- M9: cookies go back only after a hand-off that was done ---------------------------------------------------------

def test_had_handoff_counts_only_hand_offs_that_were_done(tmpdb, profile):
    t = task(tmpdb, ["ebay.de"])
    tid = t["id"]
    assert not service.had_handoff(tmpdb, tid)
    db.add_event(tmpdb, tid, "status", "login sur https://signin.ebay.de/")
    assert not service.had_handoff(tmpdb, tid)                       # still waiting: nothing done yet
    db.add_event(tmpdb, tid, "status", "en_cours login skipped on ebay.de: the task goes on without this site (from Telegram)")
    assert not service.had_handoff(tmpdb, tid)                       # « Skip »: no sync back (tasks 75, 76)
    t0 = task(tmpdb, ["ebay.de"])                                    # the same in a row written before the English wording
    db.add_event(tmpdb, t0["id"], "status", "login sur https://signin.ebay.de/")
    db.add_event(tmpdb, t0["id"], "status", "en_cours connexion ignorée sur ebay.de : la tâche continue sans ce site (depuis Telegram)")
    assert not service.had_handoff(tmpdb, t0["id"])
    t1 = task(tmpdb, ["ebay.de"])                                    # « Hand back to the AI » with the human's words: a "skipped" in them is not a skip
    db.add_event(tmpdb, t1["id"], "status", "login on https://signin.ebay.de/")
    db.add_event(tmpdb, t1["id"], "status", "en_cours the login page was skipped by mistake, redo it")
    assert service.had_handoff(tmpdb, t1["id"])
    db.add_event(tmpdb, tid, "status", "captcha sur https://ebay.de/x")
    db.add_event(tmpdb, tid, "status", "termine")
    assert not service.had_handoff(tmpdb, tid)                       # ended while waiting: nothing done
    db.add_event(tmpdb, tid, "status", "2fa sur https://ebay.de/y")
    db.add_event(tmpdb, tid, "status", "en_cours 2FA code done by hand on ebay.de (from the take-over page)")
    assert service.had_handoff(tmpdb, tid)
    t3 = task(tmpdb, ["ebay.de"])
    db.add_event(tmpdb, t3["id"], "status", "2fa sur https://ebay.de/y")
    db.add_event(tmpdb, t3["id"], "status", "en_cours code 2FA faite à la main sur ebay.de (depuis la page de reprise)")
    assert service.had_handoff(tmpdb, t3["id"])
    t2 = task(tmpdb, ["a.fr"])
    db.add_event(tmpdb, t2["id"], "status", "login sur https://a.fr/login")
    db.add_event(tmpdb, t2["id"], "status", "en_cours resumed after login (login needed on https://a.fr/login)")
    assert service.had_handoff(tmpdb, t2["id"])                      # done without « Done » (M8): counts


def test_the_site_of_a_human_step_is_the_first_address_in_any_language(tmpdb):
    from browsie import human
    for detail in ("login needed on https://signin.ebay.de/x: reconnect requested from the back-office",
                   "connexion requise sur https://signin.ebay.de/x : reconnexion demandée depuis le back-office",   # an older row
                   "on https://signin.ebay.de/x: the profile's ebay.de session is gone"):
        assert human.step_site({"detail": detail}) == "ebay.de"
    assert human.step_site({"detail": "login needed"}) == "" == human.step_site({"detail": ""})


def test_a_request_names_where_it_came_from_in_english():
    assert service.source_label("le back-office") == "the back-office"
    assert service.source_label("la page de reprise") == "the take-over page" and service.source_label("le terminal") == "the terminal"
    assert service.source_label("la planification #4") == "schedule #4" and service.source_label("Telegram") == "Telegram"


def test_a_human_step_done_or_skipped_is_written_in_english(tmpdb, profile):
    from browsie import human
    t = task(tmpdb, ["a.fr"], status="login", detail="login needed on https://a.fr/login")
    said = human.ignore(tmpdb, t["id"], "le back-office")
    assert said.startswith("Login skipped on a.fr: the task goes on without this site.")
    ev = [m for (m,) in tmpdb.execute("select message from events where task_id=? and kind in ('status', 'launch') order by id", (t["id"],))]
    assert "en_cours login skipped on a.fr: the task goes on without this site (from the back-office)" in ev
    assert any(m.startswith("Requested from") or m.startswith("Restarted from the back-office") for m in ev), ev
    t2 = task(tmpdb, ["b.fr"], status="2fa", detail="login needed on https://b.fr/")
    assert human.step_done(tmpdb, t2["id"], "Telegram").startswith("2FA code done by hand on b.fr.")
    t3 = task(tmpdb, ["c.fr"], status="a_valider", detail="the form is filled", final_click="Post all")
    assert human.finish(tmpdb, t3["id"], "Telegram") == "Click “Post all” done by hand: the task is ending."
    with pytest.raises(service.Refused, match=r"task #%d: nothing to approve \(running\)" % t["id"]):
        human.finish(tmpdb, t["id"], "Telegram")
    t4 = task(tmpdb, ["d.fr"], status="a_valider", detail="the form is filled", final_click="Post all")
    assert human.ignore(tmpdb, t4["id"], "Telegram").startswith("Click “Post all” skipped by you: nothing is sent.")
    t4 = cli.get_task(tmpdb, t4["id"])
    assert t4["status"] == "en_cours" and t4["launch"] == "demandee" and t4["final_click"] == ""
    t5 = task(tmpdb, ["e.fr"], status="captcha", detail="captcha on https://e.fr/")
    assert human.send_back(tmpdb, t5["id"], "use the Google account\ninstead", "le back-office") == "The AI resumes the task with your instruction."
    assert cli.get_task(tmpdb, t5["id"])["detail"] == "handed back to the AI (captcha): use the Google account instead"


def test_the_buttons_and_sentences_of_a_human_step_are_english(tmpdb, profile):
    from browsie import human
    t = task(tmpdb, ["a.fr"], status="login", detail="login needed on https://a.fr/login")
    a = human.actions(t, "a.fr")
    assert a["done"] == "I'm signed in" and a["todo"] == "Sign in to a.fr, then tap “I'm signed in”." and a["skip"] and a["back"]
    t = task(tmpdb, ["a.fr"], status="a_valider", detail="ready", final_click="Submit")
    a = human.actions(t)
    assert a["done"] == "Done" and "click “Submit” yourself, then tap “Done”" in a["todo"] and not a.get("nopage")
    for head in (human.NO_PAGE, human.NO_PAGE_FR):   # the head of a --no-page detail, in English now and in older rows
        t = task(tmpdb, ["a.fr"], status="a_valider", detail=head + ", text to copy: hello")
        assert human.actions(t)["nopage"]
    t = task(tmpdb, ["a.fr"], status="a_verifier")
    assert human.actions(t)["done"] == "Done" and human.SEND_BACK == "Hand back to the AI"


def test_sync_back_advice_never_asks_for_a_copy_that_is_gone(tmpdb, monkeypatch):
    stopped = {"cdp_port": 1, "observed": "stopped", "name": "pro"}
    running = {"cdp_port": 2, "observed": "running", "name": "pro"}
    monkeypatch.setattr(service, "_task_browsers", lambda con, tid: ({"cdp_port": 9, "observed": "running"}, stopped))
    assert "start it" in service.sync_cookies_back(tmpdb, 1)                      # by hand, mid-task: possible
    assert "run `admin task sync`" not in service.sync_cookies_back(tmpdb, 1, ending=True)        # at the end: the copy goes, say so
    assert "profile itself" in service.sync_cookies_back(tmpdb, 1, ending=True)
    monkeypatch.setattr(service, "_task_browsers", lambda con, tid: ({"cdp_port": 9, "observed": "stopped"}, running))
    assert service.sync_cookies_back(tmpdb, 1).startswith("the task's copy no longer exists")


# ---- M12: a cooldown reason never names the private instance ---------------------------------------------------------

def test_a_local_only_instance_pauses_a_site_under_a_neutral_reason(tmpdb, monkeypatch):
    service.start_cooldown(tmpdb, "https://a.fr/x", "task #1", 10)
    assert "task #1 (" in service.cooldown_left(tmpdb, "https://a.fr/")[1]
    monkeypatch.setenv("LAUNCH_ENGINES", "local")
    service.start_cooldown(tmpdb, "https://b.fr/x", "task #2", 10)
    assert service.cooldown_left(tmpdb, "https://b.fr/")[1] == "another instance"


# ---- D4: termine needs a result ---------------------------------------------------------------------------------------

def test_termine_from_the_cli_needs_a_result_unless_the_task_is_quiet(tmpdb, profile):
    t = task(tmpdb, [])
    with pytest.raises(SystemExit, match="admin task result"):
        cli.cmd_task(SimpleNamespace(action="set", id=t["id"], status="termine", detail=""))
    assert cli.get_task(tmpdb, t["id"])["status"] == "en_attente"
    tmpdb.execute("update tasks set result='essai' where id=?", (t["id"],))
    tmpdb.commit()
    cli.cmd_task(SimpleNamespace(action="set", id=t["id"], status="termine", detail=""))
    assert cli.get_task(tmpdb, t["id"])["status"] == "termine"
    q = task(tmpdb, [], quiet=1)
    cli.cmd_task(SimpleNamespace(action="set", id=q["id"], status="termine", detail=""))   # a test task: allowed
    assert cli.get_task(tmpdb, q["id"])["status"] == "termine"


# ---- D1/D2: read the kept page back; a_valider checks the typed text --------------------------------------------------

def test_same_text_ignores_wrapping_but_not_missing_lines():
    assert media.same_text("Bonjour à tous\n\nDeuxième paragraphe", "Bonjour à tous Deuxième  paragraphe\nAjouter")
    assert not media.same_text("Bonjour à tous\nAbsent", "Bonjour à tous")
    assert not media.same_text("", "quelque chose") and not media.same_text("x", "")


def test_a_valider_is_refused_when_the_typed_text_left_the_composer(tmpdb, profile, monkeypatch):
    t = task(tmpdb, [], typed="Mon post\nligne deux", status="en_cours")
    monkeypatch.setattr(cli, "kept_page_open", lambda con, tid: True)
    seen = {"url": "https://x.com/compose/post", "field": {"name": "Post text", "text": "", "chars": 0}, "dialog": "Quoi de neuf ?"}
    monkeypatch.setattr(cli, "page_check", lambda con, tid: seen)
    with pytest.raises(SystemExit, match="n'est plus dans le composeur"):
        cli.cmd_task(SimpleNamespace(action="set", id=t["id"], status="a_valider", detail="prêt", no_page=False))
    assert cli.get_task(tmpdb, t["id"])["status"] == "en_cours"   # nobody was notified of a « ready » that was not
    seen["field"]["text"] = "Mon post\nligne deux"
    cli.cmd_task(SimpleNamespace(action="set", id=t["id"], status="a_valider", detail="prêt", no_page=False))
    assert cli.get_task(tmpdb, t["id"])["status"] == "a_valider"
    # the dialog may hold it (a modal composer), and an unreadable page does not block
    t2 = task(tmpdb, [], typed="Hello", status="en_cours")
    monkeypatch.setattr(cli, "page_check", lambda con, tid: {"url": "u", "field": None, "dialog": "Draft: Hello"})
    cli.cmd_task(SimpleNamespace(action="set", id=t2["id"], status="a_valider", detail="", no_page=False))
    assert cli.get_task(tmpdb, t2["id"])["status"] == "a_valider"


def test_type_remembers_its_text_and_page_reads_it_back(tmpdb, profile, monkeypatch, capsys):
    t = task(tmpdb, [], status="en_cours")
    ident = {"name": "pro-t1", "cdp_port": 9999}
    monkeypatch.setattr(cli, "_kept_page", lambda con, tid: (cli.get_task(con, tid), ident, "TARGET"))
    monkeypatch.setattr(media, "type_text", lambda port, target, text, label, shot, replace=False: {"chars": len(text), "field": label or "champ actif"})
    cli.cmd_type(SimpleNamespace(id=t["id"], text="Mon post", field=None))
    assert cli.get_task(tmpdb, t["id"])["typed"] == "Mon post"
    monkeypatch.setattr(media, "page_text", lambda port, target, label=None, chars=4000:
                        {"url": "https://x.com/compose/post", "title": "X", "field": {"name": "Post text", "text": "Mon post", "chars": 8}, "dialog": None})
    cli.cmd_page(SimpleNamespace(id=t["id"], field=None, text_chars=4000))
    out = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert out["typed_present"] is True and out["field"]["text"] == "Mon post"
    assert "page" not in [d[10:].split(":")[0] for d in launcher.DENIED]   # the launched Claude may run it


def test_an_empty_text_forgets_the_typed_one_even_on_a_page_without_a_field(tmpdb, profile, monkeypatch, capsys):
    """A form once saved leaves a list and a « Book » button: a_valider advises `admin type ''`, which has no field to type in."""
    t = task(tmpdb, [], status="en_cours", typed="502.00")
    monkeypatch.setattr(cli, "_kept_page", lambda con, tid: (cli.get_task(con, tid), {"name": "pro-t1", "cdp_port": 9999}, "TARGET"))
    why = ["no editable field in the page"]
    tries = []
    def refuse(*a, **k): tries.append(1); raise media.MediaError(why[0])
    monkeypatch.setattr(cli.time, "sleep", lambda s: None)
    monkeypatch.setattr(media, "type_text", refuse)
    with pytest.raises(SystemExit):   # a real text that could not be typed stays a failure, and forgets nothing
        cli.cmd_type(SimpleNamespace(id=t["id"], text="Hello", field=None))
    why[0] = "the page does not answer"
    with pytest.raises(SystemExit):   # the page could not be looked at: nothing says its field is gone
        cli.cmd_type(SimpleNamespace(id=t["id"], text="", field=None))
    assert cli.get_task(tmpdb, t["id"])["typed"] == "502.00"
    why[0] = "no editable field in the page"
    tries.clear()
    cli.cmd_type(SimpleNamespace(id=t["id"], text="", field=None))
    assert cli.get_task(tmpdb, t["id"])["typed"] == "" and json.loads(capsys.readouterr().out.strip().splitlines()[-1]) == {"forgotten": True}
    assert len(tries) == 2   # looked at twice: a page still loading has no field yet


# ---- D6: take-over tokens of ended tasks ------------------------------------------------------------------------------

def test_the_sweep_removes_tokens_of_ended_or_gone_tasks(tmpdb, profile, monkeypatch, tmp_path):
    from browsie import remote
    monkeypatch.setattr(remote, "TOKENS", tmp_path / "handoff")
    live, done = task(tmpdb, [], status="login"), task(tmpdb, [], status="termine")
    (tmp_path / "handoff").mkdir()
    for name in (f"{live['id']}.token", f"{done['id']}.token", "999.token", "x.token"):
        (tmp_path / "handoff" / name).write_text("t")
    assert sorted(reconciler.sweep_tokens()) == sorted([f"{done['id']}.token", "999.token", "x.token"])
    assert (tmp_path / "handoff" / f"{live['id']}.token").exists()


# ---- M10: wishes nobody consumes are countable ------------------------------------------------------------------------

def test_pending_wishes_counts_old_wishes_and_launches(tmpdb, profile):
    now = time.time()
    task(tmpdb, [], wish="stop", updated_at=now - 100)
    task(tmpdb, [], wish="termine", updated_at=now - 10)             # fresh: the reconciler has 60 s
    task(tmpdb, [], launch="demandee", launch_at=now - 300)
    got = db.pending_wishes(tmpdb, now)
    assert (got["wishes"], got["launches"], got["count"]) == (1, 1, 2) and got["oldest_s"] == 300


# ---- the launcher's end message: no duplicate on the phone, the cost token ------------------------------------------

def test_the_run_s_end_tells_the_phone_only_when_no_status_did(prof_launch, tmp_path, monkeypatch):
    prof, fake = prof_launch
    sent = []
    monkeypatch.setattr("browsie.cli.notify", lambda *a, **k: sent.append(a))
    tid = service.add_task(prof, "p", "g", ["a.fr"])
    prof.execute("update tasks set launch_engine='sonnet' where id=?", (tid,))
    prof.commit()
    # the fake claude fails (code 1) after flipping the task to echec: the status change told the phone already
    fake.write_text('#!/bin/sh\ncat > /dev/null\npython3 -c "import sqlite3,os; c=sqlite3.connect(os.environ[\'BROWSIE_DB\']); '
                    'c.execute(\\"update tasks set status=\'echec\' where id=%d\\"); c.commit()"\n'
                    'echo \'{"type":"result","is_error":true,"result":"raté","num_turns":2,"session_id":"abc-123","total_cost_usd":0.0123}\'\nexit 1\n' % tid)
    fake.chmod(0o755)
    assert launcher.run(tid) == 1
    assert sent == []
    msg = prof.execute("select message from events where task_id=? and kind='launch' order by id desc limit 1", (tid,)).fetchone()[0]
    assert "error (code 1)" in msg and ", cost $0.012" in msg and "resume in the terminal: cd" in msg and "claude --resume abc-123" in msg
    # a run that leaves the task en_cours is the silent ending the phone must hear about
    tid2 = service.add_task(prof, "p", "h", ["b.fr"])
    prof.execute("update tasks set status='en_cours', launch_engine='sonnet' where id=?", (tid2,))
    prof.commit()
    fake.write_text('#!/bin/sh\ncat > /dev/null\necho \'{"type":"result","is_error":false,"result":"fini","num_turns":1}\'\n')
    assert launcher.run(tid2) == 0
    assert len(sent) == 1 and "fini" in sent[0][0]


@pytest.fixture
def prof_launch(tmpdb, tmp_path, monkeypatch):
    tmpdb.execute("insert into identities (name,cdp_port,novnc_port,created_at) values ('p',9301,6301,?)", (time.time(),))
    tmpdb.commit()
    fake = tmp_path / "claude"
    monkeypatch.setenv("CLAUDE_BIN", str(fake))
    monkeypatch.setattr(launcher, "LOGS", tmp_path / "logs")
    return tmpdb, fake


def test_a_container_whose_storage_is_gone_is_dropped_and_made_again(tmpdb, monkeypatch, tmp_path):
    """After a reboot podman kept a record whose overlay layer was gone (« Exited 292 years ago »): `up` failed on
    the mount until the record was removed (2026-11-02, demo)."""
    import subprocess
    from browsie import runtime
    d = runtime.ComposeDriver()
    monkeypatch.setattr(runtime, "PROFILES_DIR", tmp_path)
    monkeypatch.setattr(d, "regenerate", lambda con: None)
    monkeypatch.setattr(runtime.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 0, "sha256:abc\n", ""))
    gone = ('Error: unable to start container "f5": mounting storage for container f5: creating overlay mount to '
            '/s/overlay/de6/merged, mount_data="lowerdir=/s/overlay/de6/empty": no such file or directory')
    calls, removed = [], []
    monkeypatch.setattr(d, "_compose", lambda *a: calls.append(a) or subprocess.CompletedProcess(a, 1 if len(calls) == 1 else 0, "", gone))
    monkeypatch.setattr(d, "remove", lambda name, purge: removed.append((name, purge)))
    d.up(tmpdb, "bob")
    assert removed == [("bob", False)] and len(calls) == 2


def test_own_scope_only_under_a_systemd_service(monkeypatch):
    """A worker started from a Routines unit gets its own scope, or systemd kills it with the oneshot (11/12/2026)."""
    import browsie.runtime as rt
    monkeypatch.setattr(rt, "engine", lambda: "podman")
    monkeypatch.setattr(rt.shutil, "which", lambda c: "/usr/bin/" + c)
    monkeypatch.delenv("INVOCATION_ID", raising=False)
    assert rt.own_scope() == []
    monkeypatch.setenv("INVOCATION_ID", "abc")
    assert rt.own_scope()[:3] == ["systemd-run", "--user", "--scope"]
    monkeypatch.setattr(rt, "engine", lambda: "docker")
    assert rt.own_scope() == []
