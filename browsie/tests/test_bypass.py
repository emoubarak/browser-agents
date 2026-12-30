"""« Bypass all approvals » (BYPASS_APPROVALS=1): off, the final click stays the human's; on, nothing is refused for its
words, a launched run is told to make the click, and a read-only autopilot run stays read-only."""
import time
from types import SimpleNamespace

import pytest

from browsie import app, autopilot, cli, final_words, launcher, media, runtime, settings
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
def test_a_launched_run_is_told(monkeypatch, engine):
    plain = launcher.rules_for(engine, "normal")
    assert "then `a_valider`: the user publishes it themselves" in plain and "APPROVALS ARE OFF" not in plain
    monkeypatch.setenv("BYPASS_APPROVALS", "1")
    rules = launcher.rules_for(engine, "normal")
    assert "APPROVALS ARE OFF" in rules and "the user publishes it themselves" not in rules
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
    assert msg == 'Final click made by the agent (approvals bypassed): "Publish"'
