"""browsie#21: a task in one sentence with no matching agent must ask which agent, never offer « Create task »."""
import os
import shutil
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "browsie" / "browsie" / "static" / "ui.js"
PROJECT = ROOT / "browsie"


def test_ask_card_asks_for_the_missing_agent():
    ui = UI.read_text()
    card = ui.split("function renderAskCard() {")[1].split("function renderEnginePicker(")[0]
    assert "Which agent should do this?" in card
    assert "New agent" in card and "data-ask-agent=" in card and "data-ask-new-agent=" in card
    assert 'id="btn-ask-confirm"' in card and "disabled" in card


def test_ask_card_render_for_missing_then_picked_agent():
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    script = r"""
    const fs = require('fs');
    const src = fs.readFileSync(process.argv[1], 'utf8');
    const cleanSrc = src.replace(/^export /gm, '').replace(/\ninit\(\);\s*$/, '\n');
    const fn = new Function(
      'window', 'document', 'localStorage', 'location', 'history', 'navigator', 'EventSource', 'fetch',
      cleanSrc + '\nreturn { state, renderAskCard };'
    );
    const noop = () => ({});
    const stubDoc = { querySelector: () => null, querySelectorAll: () => [], documentElement: { dataset: {} }, addEventListener: noop };
    const h = fn({ addEventListener: noop, matchMedia: () => ({ matches: true }) }, stubDoc, { getItem: () => null, setItem: noop }, { hash: '' }, {}, {}, function(){}, noop);
    const assert = (c, m) => { if (!c) throw new Error(m); };
    h.state.profiles = [{ name: 'pro' }, { name: 'perso' }];
    h.state.activeAsk = {
      id: 7, status: 'prete',
      plan: { items: [{ identity: '', goal: 'Read the prices', missing: ['profile'], cron: '' }], note: '' },
    };
    const card = h.renderAskCard();
    assert(card.includes('Which agent should do this?'), 'missing agent question');
    assert(card.includes('data-ask-agent="pro"') && card.includes('data-ask-agent="perso"'), 'agent list');
    assert(card.includes('New agent'), 'new agent button');
    assert(/id="btn-ask-confirm"[^>]*disabled/.test(card), 'create task disabled until picked');
    assert(!card.includes('Ready to start'), 'not ready while agent is missing');
    h.state.askPicks = { 0: 'pro' };
    const picked = h.renderAskCard();
    assert(picked.includes('<strong>pro</strong>'), 'picked agent shown');
    assert(!/id="btn-ask-confirm"[^>]*disabled/.test(picked), 'create task enabled after pick');
    assert(!picked.includes('Which agent should do this?'), 'question gone after pick');
    console.log('ASK_CARD_OK');
    """
    res = subprocess.run([node, "-e", script, str(UI)], capture_output=True, text=True)
    assert res.returncode == 0, f"node failed: {res.stderr}"
    assert "ASK_CARD_OK" in res.stdout


def test_new_agent_button_outside_the_ask_card_is_treated_as_a_normal_click():
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    script = r"""
    const fs = require('fs');
    const src = fs.readFileSync(process.argv[1], 'utf8');
    const cleanSrc = src.replace(/^export /gm, '').replace(/\ninit\(\);\s*$/, '\n');
    const fn = new Function(
      'window', 'document', 'localStorage', 'location', 'history', 'navigator', 'EventSource', 'fetch',
      cleanSrc + '\nreturn { state, openNewCompModal };'
    );
    const mkEl = () => ({
      value: '', hidden: false, textContent: '', innerHTML: '', open: false, disabled: false, content: '',
      dataset: {}, classList: { add() {}, remove() {}, toggle() {} },
      addEventListener() {}, querySelector() { return null; }, querySelectorAll() { return []; },
      matches() { return false; }, focus() {}, showModal() {}, close() {}, setAttribute() {},
    });
    const doc = {
      querySelector() { return mkEl(); }, querySelectorAll() { return []; },
      documentElement: { dataset: {}, classList: { add() {}, remove() {}, toggle() {} } },
      body: { classList: { add() {}, remove() {}, toggle() {} } }, addEventListener() {},
    };
    const noop = () => {};
    const h = fn({ addEventListener: noop, matchMedia: () => ({ matches: true }) }, doc,
      { getItem: () => null, setItem: noop }, { hash: '' }, {}, {}, function(){}, noop);
    const assert = (c, m) => { if (!c) throw new Error(m); };
    h.state.activeAsk = { id: 7, status: 'prete', plan: { items: [{ missing: ['profile'] }] } };
    h.openNewCompModal({ type: 'click', currentTarget: {} });
    assert(h.state.askNewAgent === null, 'a click event must not be used as an ask item index');
    h.openNewCompModal(1);
    assert(h.state.askNewAgent === 1, 'the New agent button in the ask card keeps its item index');
    console.log('NEW_AGENT_OK');
    """
    res = subprocess.run([node, "-e", script, str(UI)], capture_output=True, text=True)
    assert res.returncode == 0, f"node failed: {res.stderr}"
    assert "NEW_AGENT_OK" in res.stdout


def test_create_accepts_an_agent_chosen_on_the_card(tmp_path):
    script = textwrap.dedent("""
        import json
        from browsie import db, orchestrator, service
        con = db.connect()
        service.create_profile(con, "pro")
        aid = orchestrator.add(con, "lis les prix", "the back-office", status="en_cours")
        orchestrator.process(aid, completer=lambda h, m, u: (
            json.dumps({"tasks": [{"goal": "lis les prix"}]}), {"ms": 1, "cost": 0}))
        a = orchestrator.get(con, aid)
        assert a["plan"]["items"][0]["identity"] == "" and a["plan"]["items"][0]["missing"] == ["profile"]
        try:
            orchestrator.create(con, aid, "the back-office")
        except service.Refused as exc:
            assert "to fill in" not in str(exc) and "profile" in str(exc)
        else:
            raise AssertionError("missing agent was created")
        created = orchestrator.create(con, aid, "the back-office", ["pro"])
        assert created[0]["kind"] == "task"
        row = con.execute("select identity, goal from tasks where id=?", (created[0]["id"],)).fetchone()
        assert (row["identity"], row["goal"]) == ("pro", "lis les prix")
        a = orchestrator.get(con, aid)
        assert a["plan"]["items"][0]["identity"] == "pro" and a["plan"]["items"][0]["missing"] == []
        print("ASK_CREATE_OK")
    """)
    env = {k: v for k, v in os.environ.items() if not k.startswith("BROWSIE_")}
    env.update(BROWSIE_HOME=str(tmp_path / "home"), BROWSIE_DB=str(tmp_path / "state.db"),
               BROWSIE_SHARED_DB=str(tmp_path / "shared.db"))
    res = subprocess.run([sys.executable, "-c", script], cwd=PROJECT, env=env, capture_output=True, text=True)
    assert res.returncode == 0, res.stdout + res.stderr
    assert "ASK_CREATE_OK" in res.stdout


def test_create_fills_the_agent_chosen_for_a_later_item_only(tmp_path):
    script = textwrap.dedent("""
        import json
        from browsie import db, orchestrator, service
        con = db.connect()
        service.create_profile(con, "pro")
        service.create_profile(con, "perso")
        aid = orchestrator.add(con, "deux choses", "the back-office", status="en_cours")
        orchestrator.process(aid, completer=lambda h, m, u: (
            json.dumps({"tasks": [{"profile": "pro", "goal": "a"}, {"goal": "b"}]}),
            {"ms": 1, "cost": 0}))
        plan = orchestrator.get(con, aid)["plan"]
        assert plan["items"][0]["missing"] == [], plan
        assert plan["items"][1]["identity"] == "" and plan["items"][1]["missing"] == ["profile"], plan
        created = orchestrator.create(con, aid, "the back-office", ["pro", "perso"])
        assert [c["kind"] for c in created] == ["task", "task"], created
        rows = con.execute("select identity, goal from tasks order by id").fetchall()
        assert [(r["identity"], r["goal"]) for r in rows] == [("pro", "a"), ("perso", "b")]
        plan = orchestrator.get(con, aid)["plan"]
        assert plan["items"][1]["identity"] == "perso" and plan["items"][1]["missing"] == []
        print("ASK_MULTI_OK")
    """)
    env = {k: v for k, v in os.environ.items() if not k.startswith("BROWSIE_")}
    env.update(BROWSIE_HOME=str(tmp_path / "home"), BROWSIE_DB=str(tmp_path / "state.db"),
               BROWSIE_SHARED_DB=str(tmp_path / "shared.db"))
    res = subprocess.run([sys.executable, "-c", script], cwd=PROJECT, env=env, capture_output=True, text=True)
    assert res.returncode == 0, res.stdout + res.stderr
    assert "ASK_MULTI_OK" in res.stdout
