"""« Finish without asking »: off, the final click stays the human's, whatever presses it (the agent or the click model); on,
nothing is refused for its words, a launched run is told to make the click, and a read-only autopilot run stays read-only. The
choice belongs to each task; BYPASS_APPROVALS in Settings is what a new one starts with."""
import json
import time
from types import SimpleNamespace

import pytest

from browsie import app, autopilot, cli, db, final_words, launcher, media, orchestrator, runtime, schedule, service, settings, telegram
from browsie.cdp import CDP
from test_select_dom import chrome  # noqa: F401  (the headless Chrome fixture)


@pytest.fixture
def on(monkeypatch):
    monkeypatch.setenv("BYPASS_APPROVALS", "1")


@pytest.fixture
def env_file(monkeypatch, tmp_path):
    env = tmp_path / ".env"
    monkeypatch.setattr(runtime, "ENV_FILE", env)
    monkeypatch.setenv("BYPASS_APPROVALS", "x")   # what the test leaves in os.environ is undone after it
    monkeypatch.delenv("BYPASS_APPROVALS")
    return env


def test_off_by_default_and_followed_live_from_the_instance_env(env_file):
    assert not runtime.bypass_enabled() and final_words.is_final("Publish")
    env_file.write_text("BYPASS_APPROVALS=1\n")
    runtime.load_env()
    assert runtime.bypass_enabled() and not final_words.is_final("Publish")
    env_file.write_text("")   # turned off in Settings while a process runs
    assert not runtime.bypass_enabled() and final_words.is_final("Publish")


def test_the_autopilot_under_way_follows_it_too(env_file):
    st = _state(mode="act", bypass=runtime.bypass_enabled)
    env_file.write_text("BYPASS_APPROVALS=1\n")
    assert st.free
    env_file.write_text("BYPASS_APPROVALS=0\n")
    assert not st.free


def test_a_run_inherits_the_shell_value_only(env_file, monkeypatch):
    env_file.write_text("BYPASS_APPROVALS=1\n")
    assert runtime.bypass_enabled() and runtime.bypass_from_file()
    monkeypatch.setattr(runtime, "_bypass_ours", None)
    assert runtime.bypass_enabled() and not runtime.bypass_from_file()


@pytest.mark.parametrize("value,wanted", [("1", True), ("on", True), ("0", False), ("", False), ("no", False)])
def test_only_an_explicit_yes_turns_it_on(monkeypatch, value, wanted):
    monkeypatch.setenv("BYPASS_APPROVALS", value)
    assert final_words.bypass() is wanted


def test_the_words_rule_refuses_nothing_when_on(on):
    assert final_words.final_word("Buy now") is None
    assert final_words.label_refusal("Delete") is None
    assert final_words.control_refusal("Next", "buy-now") is None
    assert final_words.says_final("Publish")   # still known as a final word: the timeline names it
    cli._refuse_final_clicks(["Add to cart"])


@pytest.fixture
def form(chrome, monkeypatch):
    port, target = chrome
    monkeypatch.setattr(media, "_pace", lambda *a, **k: 0)
    c = CDP(port, timeout=20, target=target)
    c.call("Runtime.evaluate", expression="""window.clicked = [];
      document.body.innerHTML = '<button id="pub">Publish</button><p><button id="buy" data-testid="buy-now">Continue</button></p>'
        + '<p><button class="ico" style="width:40px;height:40px"></button></p>';
      document.querySelectorAll('button').forEach((b) => b.addEventListener('click', () => window.clicked.push(b.id || 'icon')));""")
    yield port, target, lambda: c.call("Runtime.evaluate", expression="window.clicked", returnByValue=True)["result"]["value"]
    c.close()


CASES = [("Publish", False, "pub"), ("Continue", False, "buy"), ("button.ico", True, "icon")]


@pytest.mark.parametrize("label,css,_id", CASES)
def test_off_the_page_gets_no_final_click(form, label, css, _id):
    port, target, clicked = form
    with pytest.raises(media.MediaError, match="clic final"):
        media.click(port, target, label, css=css)
    assert clicked() == []


@pytest.mark.parametrize("label,css,_id", CASES)
def test_on_the_agent_presses_it_once(form, on, label, css, _id):
    port, target, clicked = form
    media.click(port, target, label, css=css)
    assert clicked() == [_id]


@pytest.mark.parametrize("label,css", [("Post", False), ("[data-testid=tweetButton]", True)])
def test_on_an_x_post_button_that_replaced_an_edit_is_still_refused(form, on, label, css):
    """Not an approval: the click would publish a second post instead of saving the edit (#176)."""
    port, target, clicked = form
    c = CDP(port, timeout=20, target=target)
    c.call("Runtime.evaluate", expression="""document.body.innerHTML = '<div role="dialog"><h2>Edit post</h2><button data-testid="tweetButton">Post</button></div>';
      document.querySelector('button').addEventListener('click', () => window.clicked.push('post'));""")
    c.close()
    with pytest.raises(media.MediaError, match="NEW post"):
        media.click(port, target, label, css=css)
    assert clicked() == []


def _state(**k):
    return autopilot.State(goal="Publish the listing", sites=["shop.example"], **k)


JEV = {"action": "jev", "url": "https://shop.example/new", "goal": "Click Publish"}


def test_autopilot_makes_the_click_only_in_act_mode():
    assert autopilot.validate(JEV, _state(mode="act"))["action"] == "a_valider"
    assert autopilot.validate(JEV, _state(mode="act", bypass=lambda: True))["action"] == "jev"
    assert autopilot.validate(JEV, _state(mode="read", bypass=lambda: True))["action"] == "a_valider"
    assert "approvals" in autopilot.context(_state(mode="act", bypass=lambda: True), 0, 0)
    assert "approvals" not in autopilot.context(_state(mode="read", bypass=lambda: True), 0, 0)


@pytest.mark.parametrize("engine", ["sonnet", "sonnet-moi"])
def test_a_launched_run_is_told(engine):
    plain = launcher.rules_for(engine, "normal")
    assert "then `a_valider`: the user publishes it themselves" in plain and "FINISHES WITHOUT ASKING" not in plain
    rules = launcher.rules_for(engine, "normal", True)
    assert "FINISHES WITHOUT ASKING" in rules and "the user publishes it themselves" not in rules
    assert "login, captcha, 2FA" in rules   # what the agent cannot pass alone still stops
    (launcher.GOAL + rules).format(tid=7, identity="p", goal="g", home="/h", inbox="/i")   # no stray brace


def test_the_setting_is_offered_and_checked():
    assert settings.clean({"BYPASS_APPROVALS": "1"}) == {"BYPASS_APPROVALS": "1"}
    with pytest.raises(settings.Invalid):
        settings.clean({"BYPASS_APPROVALS": "maybe"})
    assert "BYPASS_APPROVALS" in settings.keys_for(True)


def test_health_tells_the_page_and_counts_quiet_tasks(tmpdb):
    from browsie import db, service
    tmpdb.execute("insert into identities (name,cdp_port,novnc_port,created_at) values ('p',9301,6301,?)", (time.time(),))
    for quiet in (0, 1, 1):
        tmpdb.execute("insert into tasks (identity,goal,status,quiet,created_at,updated_at) values ('p','g','termine',?,1,1)", (quiet,))
    tmpdb.commit()
    h = app.health()
    assert (h["tasks_total"], h["tasks_quiet"], h["bypass"]) == (3, 2, False)
    p = service.list_profiles(tmpdb)[0]
    assert (p["tasks"], p["tasks_quiet"]) == (3, 2)
    db.set_meta(tmpdb, "settings", {"BYPASS_APPROVALS": {"set": True, "from": ".env", "hint": "1"}})
    tmpdb.commit()
    assert app.health()["bypass"] is True


def test_the_timeline_says_who_clicked(tmpdb, monkeypatch, on, capsys):
    tmpdb.execute("insert into identities (name,cdp_port,novnc_port,created_at) values ('p',9301,6301,?)", (time.time(),))
    tid = tmpdb.execute("insert into tasks (identity,goal,status,created_at,updated_at) values ('p','g','en_cours',1,1)").lastrowid
    tmpdb.commit()
    monkeypatch.setattr(cli, "_kept_page", lambda con, i: ({}, {"cdp_port": 1, "name": "p"}, "t"))
    monkeypatch.setattr(media, "click", lambda *a, **k: {"clicked": a[2]})
    cli.cmd_click(SimpleNamespace(id=tid, label="Publish"))
    msg = tmpdb.execute("select message from events where task_id=? order by id desc", (tid,)).fetchone()[0]
    assert msg == 'Final click made by the agent (finishes without asking): "Publish"'


# ---- each task its own choice ------------------------------------------------------------------------------------------

@pytest.fixture
def agent(tmpdb, env_file):
    tmpdb.execute("insert into identities (name,cdp_port,novnc_port,created_at) values ('p',9301,6301,1)")
    tmpdb.commit()
    return lambda on=None: service.add_task(tmpdb, "p", "Publish the listing", quiet=True, created_by="test", autofinish=on)


def test_a_new_task_starts_with_the_setting_then_keeps_its_choice(tmpdb, agent, env_file):
    asks, goes = agent(), agent(True)
    assert (runtime.finishes(tmpdb, asks), runtime.finishes(tmpdb, goes)) == (False, True)
    env_file.write_text("BYPASS_APPROVALS=1\n")
    assert runtime.finishes(tmpdb, agent()) and not runtime.finishes(tmpdb, agent(False))
    assert not runtime.finishes(tmpdb, asks)   # made before: it keeps what it was told
    env_file.write_text("")
    assert runtime.finishes(tmpdb, goes) and not final_words.is_final("Publish")
    assert not runtime.finishes(tmpdb, asks) and final_words.is_final("Publish")   # one process, two tasks: never the other's


def test_the_page_reads_the_setting_the_host_published(tmpdb, agent, env_file):
    db.set_meta(tmpdb, "settings", {"BYPASS_APPROVALS": {"set": True, "from": ".env", "hint": "1"}})
    assert not env_file.exists() and runtime.finishes(tmpdb, agent())   # its container has no .env


def test_a_task_older_than_the_choice_follows_the_setting(tmpdb, agent, env_file):
    tid = agent(True)
    tmpdb.execute("update tasks set autofinish=null")
    assert not runtime.finishes(tmpdb, tid)
    env_file.write_text("BYPASS_APPROVALS=1\n")
    assert runtime.finishes(tmpdb, tid)


def test_it_is_changed_while_the_task_runs(tmpdb, agent):
    tid = agent()
    st = _state(mode="act", bypass=lambda: runtime.finishes(tmpdb, tid))
    assert not st.free and app.set_task_autofinish(tid, app.Autofinish(on=True))["autofinish"] and st.free
    service.set_autofinish(tmpdb, tid, False)
    assert not st.free
    notes = [r[0] for r in tmpdb.execute("select message from events where task_id=? and kind='note'", (tid,))]
    assert [n.split(" (")[0] for n in notes] == ["Finish without asking: on", "Finish without asking: off"]
    with pytest.raises(service.Refused):
        service.set_autofinish(tmpdb, 999, True)


def test_a_run_cannot_give_itself_the_right(monkeypatch):
    monkeypatch.setenv("BROWSIE_AGENT", "1")
    for words in (dict(cmd="task", action="autofinish"), dict(cmd="task", action="add")):
        with pytest.raises(SystemExit):
            cli.agent_gate(SimpleNamespace(**words))


def test_my_claude_cannot_either_but_the_terminal_can(monkeypatch):
    monkeypatch.delenv("BROWSIE_AGENT", raising=False)
    both = (SimpleNamespace(cmd="task", action="autofinish"), SimpleNamespace(cmd="task", action="add", autofinish=True))
    monkeypatch.delenv("BROWSIE_LAUNCHED", raising=False)
    for words in both:
        cli.agent_gate(words)
    monkeypatch.setenv("BROWSIE_LAUNCHED", "7")
    for words in both:
        with pytest.raises(SystemExit):
            cli.agent_gate(words)
    cli.agent_gate(SimpleNamespace(cmd="task", action="add", autofinish=None))


def test_turned_on_during_the_run_it_is_told_once_when_it_stops(tmpdb, agent, monkeypatch):
    tid = agent(True)
    monkeypatch.setenv("BROWSIE_TOLD_TO_STOP", "1")
    monkeypatch.setattr(cli, "kept_page_open", lambda *a: True)
    stop = lambda: cli.cmd_task(SimpleNamespace(action="set", id=tid, status="a_valider", detail="ready", click="Publish", tab=None, no_page=False))
    with pytest.raises(SystemExit, match="turned on"):
        stop()
    try:
        stop()
    except SystemExit as exc:
        assert "turned on" not in str(exc)
    assert tmpdb.execute("select count(*) from events where task_id=? and message=?", (tid, cli.TOLD_ON)).fetchone()[0] == 1


@pytest.mark.parametrize("form, sends", [
    ("<form method=post><input aria-label=Name><button>Small</button><button>Submit order</button></form>", False),   # Enter presses the first one
    ("<form method=post><input aria-label=Name><button type=button>Help</button><button>Submit order</button></form>", True),
    ("<form><input aria-label=Name><button>Buy now</button></form>", True),
    ("<form method=post><input aria-label=Name></form>", True),
    ("<form method=post id=f></form><input form=f aria-label=Name><input type=submit form=f value='Place order'>", True),
    ("<input aria-label=Name placeholder='Write a message'>", True),
    ("<form method=get><input aria-label=Name><button>Submit</button></form>", False),
    ("<form method=post role=search><input aria-label=Name><button>Submit</button></form>", False),
    ("<input type=search aria-label=Name placeholder='Search messages'>", False)])
def test_enter_that_presses_a_last_button(chrome, form, sends):
    port, target = chrome
    c = CDP(port, timeout=20, target=target)
    c.call("Runtime.evaluate", expression=f"document.body.innerHTML = {json.dumps(form)}; window.sent = 0;"
           "document.querySelectorAll('form').forEach((f) => f.addEventListener('submit', (e) => { e.preventDefault(); window.sent++; }))")
    got = lambda e: c.call("Runtime.evaluate", expression=e, returnByValue=True)["result"]["value"]
    try:
        if sends:
            with pytest.raises(media.MediaError, match="final click"):
                media.type_text(port, target, "Ada", "Name", enter=True, hold=True)
            assert got("document.querySelector('input').value") == "" and got("window.sent") == 0
        else:
            media.type_text(port, target, "Ada", "Name", enter=True, hold=True)
            assert got("document.querySelector('input').value") == "Ada"
    finally:
        c.close()


def test_enter_in_a_message_box_is_the_last_click_too(chrome):
    port, target = chrome
    c = CDP(port, timeout=20, target=target)
    c.call("Runtime.evaluate", expression="document.body.innerHTML = '<div contenteditable aria-label=\"Message\">.</div><input id=tag aria-label=Tags>'")
    read = lambda: c.call("Runtime.evaluate", expression="document.querySelector('div').innerText", returnByValue=True)["result"]["value"]
    try:
        with pytest.raises(media.MediaError, match="final click"):
            media.type_text(port, target, "hello", "Message", enter=True, hold=True)
        assert read() == "."   # refused before a letter
        media.type_text(port, target, "car", "Tags", enter=True, hold=True)
        media.type_text(port, target, "hello", "Message", enter=True)
        assert "hello" in read()
    finally:
        c.close()


def test_telegram_says_it_when_the_setting_is_on(tmpdb, agent, env_file):
    env_file.write_text("BYPASS_APPROVALS=1\n")
    st = {}
    telegram._new_draft(st, "Publish the listing", identity="p")
    assert "finishes without asking" in telegram.draft(tmpdb, st)[0] and st["draft"]["autofinish"] is True
    env_file.write_text("")   # turned off after the card: the card's word holds
    assert runtime.finishes(tmpdb, orchestrator.create_item(tmpdb, st["draft"], "Telegram")["id"])


def test_a_schedule_gives_it_to_each_of_its_tasks(tmpdb, agent, env_file):
    asks = service.add_schedule(tmpdb, "p", "Post the news", cron="0 9 * * *")
    goes = service.add_schedule(tmpdb, "p", "Post the news", cron="0 9 * * *", autofinish=True)
    env_file.write_text("BYPASS_APPROVALS=1\n")   # turned on later: what was planned does not change
    row = lambda sid: tmpdb.execute("select * from schedules where id=?", (sid,)).fetchone()
    assert [runtime.finishes(tmpdb, schedule.fire(tmpdb, row(s))) for s in (asks, goes)] == [False, True]
    tmpdb.execute("update schedules set next_run=123")
    service.update_schedule(tmpdb, goes, autofinish=False)
    assert row(goes)["next_run"] == 123   # one that is due is not skipped
    assert row(goes)["autofinish"] == 0 and row(goes)["cron"] == "0 9 * * *" and row(goes)["enabled"]


def test_a_request_in_plain_words_carries_the_box_choice_never_its_words(tmpdb, agent):
    words = {"tasks": [{"profile": "p", "goal": "publish it without asking me", "autofinish": True}]}
    for picked in (True, False):
        plan = orchestrator.normalize(tmpdb, words, {"autofinish": picked})
        made = orchestrator.create_item(tmpdb, {**plan["items"][0], "missing": []}, "the back-office")
        assert runtime.finishes(tmpdb, made["id"]) is picked
    assert orchestrator.normalize(tmpdb, words, {})["items"][0]["autofinish"] is False   # said on the card: the setting, read then
    aid = orchestrator.add(tmpdb, "publish it", "the back-office", {"autofinish": False})
    assert orchestrator.get(tmpdb, aid)["defaults"] == {"autofinish": False}


# ---- the click model follows the same rule -----------------------------------------------------------------------------

PAGE = """
<form id=post method=post><textarea></textarea><button>Submit</button><button type=button>Valider</button></form>
<button id=pub>Publish</button><button id=ad>Post an ad</button><button id=cart>Ajouter au panier</button>
<button id=del aria-label="Delete listing"><i>x</i></button><button id=plane data-testid="sendButton"><i>x</i></button>
<form role=search><input><button>Submit</button></form>
<div class="location-popover"><input><button>Valider</button><button>Confirm</button></div>
<div class="price-filter"><button>Apply</button></div><div id=cookie-box><button>Accept all</button></div>
<div id=nav><a href="https://shop.example/how">Buy a used car: how to do it</a> <a href="https://shop.example/u">Sign up</a>
<a href="https://shop.example/?add-to-cart=3">Add to cart</a> <a href="#">Send</a></div>
<div id=misc><button role=tab>Comments</button><label><input type=checkbox>I accept the terms</label><button>Order by date</button>
<button>Next</button><button>The post you reply to was deleted</button></div>
<form id=steps method=post><input><button>Create a project</button></form>"""
HELD = {"#post button": "Submit", "#post button + button": "Valider", "#pub": "Publish", "#cart": "Ajouter au panier", "#del": "Delete listing",
        "#plane": "plane send Button", "#nav a:nth-of-type(3)": "Add to cart", "#nav a:nth-of-type(4)": "Send"}
MORE = {   # an independent check pressed these with the first version of the rule (01/01/2027)
    "<p>Total</p><button>Place your order</button>": 1, "<form method=post><input type=submit value='Place your order'></form>": 1,
    "<form method=post><button>Payer ma commande</button></form>": 1, "<button>Valider ma commande</button>": 1, "<button>Publier mon annonce</button>": 1,
    "<button>Submit your application</button>": 1, "<div role=dialog><button>Delete your account</button></div>": 1,
    "<div role=dialog><button>Supprimer mon annonce</button></div>": 1, "<textarea>hi</textarea><button>Send a message</button>": 1,
    "<div contenteditable>hi</div><button aria-label='Envoyer un message'><i></i></button>": 1, "<textarea>x</textarea><button>Create listing</button>": 1,
    "<textarea>x</textarea><button>Apply</button>": 1, "<textarea>x</textarea><button>Valider</button>": 1,
    "<div class=jobsearch-Apply><button>Submit</button></div>": 1, "<div class=booking-location><button>Confirm</button></div>": 1,
    "<div role=dialog><button>Yes, delete</button></div>": 1, "<div role=dialog><button>Oui, supprimer</button></div>": 1,
    "<button>Save and publish</button>": 1, "<button>Enregistrer et publier</button>": 1, "<button>Mettre en ligne</button>": 1,
    "<button>Déposer mon annonce</button>": 1, "<button>Place bid</button>": 1, "<button>Make offer</button>": 1, "<button>Finaliser mon achat</button>": 1,
    "<div class=cookie-box><button>Accept and pay</button></div>": 1, "<button>Confirm order</button>": 1,
    # and these stay pressed: opening a form, a search written in a text area, signing in, a step
    "<textarea></textarea><button>Send a message</button>": 0, "<button>Déposer une annonce</button>": 0, "<button>Save</button>": 0,
    "<form role=search><textarea>used car</textarea><button>Submit</button></form>": 0, "<form action=/search><textarea>x</textarea><button>Valider</button></form>": 0,
    "<form method=post><input type=password><button>Se connecter</button></form>": 0, "<button>Continue</button>": 0, "<button>Accept and continue</button>": 1,
    "<div class=searchFilter><button>Confirm</button></div>": 0, "<button>Complete your profile</button>": 0, "<button>Create a listing</button>": 0}
PRESSED = ["#ad", "[role=search] button", ".location-popover button", ".location-popover button + button", ".price-filter button", "#cookie-box button",
           "#nav a", "#nav a:nth-of-type(2)", "[role=tab]", "label", "label input", "#misc button:nth-of-type(2)", "#misc button:nth-of-type(3)",
           "#misc button:nth-of-type(4)", "#steps button"]


def test_the_click_model_is_stopped_before_the_last_click_only(chrome):
    port, target = chrome
    c = CDP(port, timeout=20, target=target)
    import json
    c.call("Runtime.evaluate", expression=f"document.body.innerHTML = {json.dumps(PAGE)}")
    def word(sel):
        out = c.call("Runtime.evaluate", expression=f"({final_words.STEP_JS}).call(document.querySelector({json.dumps(sel)}))", returnByValue=True)["result"]
        assert out.get("type") == "string", (sel, out)
        return final_words.step_word(out["value"])
    try:
        assert {s: word(s) for s in HELD} == HELD
        assert {s: word(s) for s in PRESSED} == dict.fromkeys(PRESSED)
        got = {}
        for html in MORE:
            c.call("Runtime.evaluate", expression=f"document.body.innerHTML = {json.dumps(html)}")
            got[html] = int(bool(word("button, input[type=submit]")))
        assert {h for h in MORE if got[h] != MORE[h]} == set()
    finally:
        c.close()


@pytest.mark.parametrize("env,on,hold", [({"BROWSIE_LAUNCHED": "1"}, False, "1"), ({"BROWSIE_LAUNCHED": "1"}, True, "0"), ({}, False, "0")])
def test_a_step_is_held_in_a_launched_run_not_at_the_terminal(tmpdb, agent, monkeypatch, env, on, hold):
    tid, seen = agent(on), {}
    for k in ("BROWSIE_LAUNCHED", "BROWSIE_AGENT"):
        monkeypatch.delenv(k, raising=False)
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    class Child:
        def communicate(self):
            return '{"status": "held", "final_click": "Publish", "url": "https://shop.example/new", "actions": ["Next"], "needs": null, "text": "x"}', ""
    monkeypatch.setattr(cli, "_run_child", lambda cmd, **k: seen.update(k["env"]) or Child())
    monkeypatch.setattr(cli, "_attach_cmd", lambda *a: ["attach"])
    ident = tmpdb.execute("select * from identities where name='p'").fetchone()
    out = cli.execute_step(tmpdb, ident, tid, "https://shop.example/new", "publish", keep=True)
    assert seen["BROWSIE_HOLD_FINAL"] == hold
    assert "nothing was pressed" in out["next"] and tmpdb.execute("select final_click from tasks where id=?", (tid,)).fetchone()[0] == "Publish"
