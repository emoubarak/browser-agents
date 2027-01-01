"""Tasks said in plain words (orchestrator.py): the model's plan is checked by the code, nothing exists before
« Créer », and Telegram / the page / the terminal share one path. The model is a fake (no network)."""
import datetime as dt
import json
import time

import pytest

from browsie import app, db, orchestrator, schedule, service, telegram
from browsie.service import Refused


def answer(*tasks, note=""):
    """A fake reader that answers this plan, and records the prompt it got."""
    seen = []

    def complete(h, m, user):
        seen.append(user)
        return json.dumps({"tasks": list(tasks), "note": note}), {"ms": 5, "cost": 0.0002}
    complete.seen = seen
    return complete


@pytest.fixture
def profiles(tmpdb):
    for name in ("pro", "perso"):
        service.create_profile(tmpdb, name, "comptes freelance" if name == "pro" else "")
    return tmpdb


def test_a_weekly_task_on_a_named_profile_with_an_engine(profiles):
    c = answer({"profile": "pro", "goal": "relève les prix des Golf 6 sur leboncoin.fr", "engine": "sonnet",
                "when": {"kind": "cron", "cron": "30 8 * * 1"}, "quiet": True})
    plan = orchestrator.read(profiles, "chaque lundi 8h30 sur pro avec sonnet, relève les prix des Golf 6 sur leboncoin.fr",
                             completer=c)
    it = plan["items"][0]
    assert (it["identity"], it["launch"], it["cron"], it["run_at"], it["quiet"]) == ("pro", "sonnet", "30 8 * * 1", None, True)
    assert it["when"] == schedule.describe("30 8 * * 1") and not it["missing"] and not it["notes"]
    ctx = c.seen[0]   # the model is told the profiles, the engines (never « Mon Claude ») and the time
    assert '"pro"' in ctx and "comptes freelance" in ctx and '"sonnet"' in ctx and "sonnet-moi" not in ctx
    assert "local time" in ctx and '"now"' in ctx and '"engines"' in ctx


def test_the_same_request_in_english(profiles):
    c = answer({"profile": "pro", "goal": "check the prices of Golf 6 on leboncoin.fr", "engine": "sonnet",
                "when": {"kind": "cron", "cron": "30 8 * * 1"}, "quiet": True})
    plan = orchestrator.read(profiles, "every monday at 8:30 on pro with Sonnet, check the prices of Golf 6 on leboncoin.fr",
                             completer=c)
    it = plan["items"][0]
    assert (it["identity"], it["launch"], it["cron"], it["quiet"]) == ("pro", "sonnet", "30 8 * * 1", True)
    assert not it["missing"] and not it["notes"] and plan["engine"] == "test · test"
    # the model is told, in the prompt, how both languages read (examples of each)
    for words in ("every monday at 8:30", "with sonnet", "avec sonnet", "tous les lundis", "my connection", "ma connexion",
                  "quickly", "vite", "no notification", "sans notification"):
        assert words in orchestrator.SYSTEM.lower()
    assert "in the language of the request" in orchestrator.SYSTEM and "Lancer" not in orchestrator.SYSTEM


def test_what_the_model_got_wrong_is_said_never_invented(profiles, monkeypatch):
    past = (dt.datetime.now() - dt.timedelta(days=1)).strftime("%Y-%m-%d %H:%M")
    plan = orchestrator.read(profiles, "x", completer=answer(
        {"profile": "acme", "goal": "poste ça", "engine": "?modele qui n'existe pas", "when": {"kind": "at", "at": past},
         "egress": "proxy", "sites": ["pas un site !"]}))
    it = plan["items"][0]
    assert it["identity"] == service.DEFAULT and it["missing"] == ["a proxy in Settings"] and it["launch"] == ""
    assert it["egress"] == "proxy" and it["sites"] == [] and it["run_at"] is None   # no proxy set: never turned into a run on this PC's IP
    notes = " ".join(it["notes"])
    assert "acme" in notes and "not found" in notes and "passed" in notes and "proxy" in notes


def test_defaults_of_the_form_fill_what_the_words_leave_out(profiles):
    plan = orchestrator.read(profiles, "x", {"identity": "perso", "launch": "haiku", "quiet": True},
                             completer=answer({"goal": "lis mes notifications", "engine": ""}))
    it = plan["items"][0]
    assert (it["identity"], it["launch"], it["quiet"]) == ("perso", "haiku", True) and "as in the form" in it["notes"][0]
    plan = orchestrator.read(profiles, "x", {"identity": "perso", "launch": "haiku"},
                             completer=answer({"goal": "g", "engine": "none"}))
    assert plan["items"][0]["launch"] == ""   # « ne la lance pas » beats the remembered engine


def test_my_claude_is_never_read_from_words(profiles):
    plan = orchestrator.read(profiles, "x", {"launch": "sonnet-moi"}, completer=answer({"profile": "pro", "goal": "g"}))
    assert plan["items"][0]["launch"] == "sonnet"


def test_a_model_named_in_words_is_found_in_the_catalog(profiles):
    db.set_meta(profiles, "openrouter_models", {"google/gemini-3-flash": {"label": "Google: Gemini 3 Flash"},
                                                 "google/gemini-3-flash-preview": {"label": "Google: Gemini 3 Flash Preview"},
                                                 "z-ai/glm-5": {"label": "Z.ai: GLM 5"}})
    plan = orchestrator.read(profiles, "x", completer=answer({"profile": "pro", "goal": "g", "engine": "?gemini 3 flash"},
                                                             {"profile": "perso", "goal": "h", "engine": "?GLM-5"}))
    assert [i["launch"] for i in plan["items"]] == ["openrouter/google/gemini-3-flash", "openrouter/z-ai/glm-5"]


def test_create_makes_tasks_and_schedules_once(profiles):
    aid = orchestrator.add(profiles, "deux choses", "Telegram")
    profiles.execute("update asks set status='en_cours' where id=?", (aid,))
    profiles.commit()
    orchestrator.process(aid, completer=answer(
        {"profile": "pro", "goal": "a", "engine": "haiku", "quiet": True},
        {"profile": "perso", "goal": "b", "when": {"kind": "cron", "cron": "0 7 * * *"}, "quiet": True}))
    a = orchestrator.get(profiles, aid)
    assert a["status"] == "prete" and a["engine"] == "test · test" and a["cost"] == 0.0002
    assert not profiles.execute("select 1 from tasks").fetchone()   # nothing before « Créer »
    created = orchestrator.create(profiles, aid, "Telegram")
    assert [c["kind"] for c in created] == ["task", "schedule"]
    t = profiles.execute("select * from tasks").fetchone()
    assert (t["goal"], t["launch"], t["launch_engine"], t["quiet"]) == ("a", "demandee", "haiku", 1)
    assert profiles.execute("select cron, identity from schedules").fetchone()[:] == ("0 7 * * *", "perso")
    with pytest.raises(Refused, match="already"):   # a double tap creates nothing more
        orchestrator.create(profiles, aid, "Telegram")


def test_an_incomplete_plan_is_not_created(profiles):
    aid = orchestrator.add(profiles, "x", "le back-office")
    profiles.execute("update asks set status='en_cours' where id=?", (aid,))
    profiles.commit()
    orchestrator.process(aid, completer=answer({"goal": ""}))
    with pytest.raises(Refused, match="goal"):
        orchestrator.create(profiles, aid, "le back-office")
    assert orchestrator.get(profiles, aid)["status"] == "prete" and not profiles.execute("select 1 from tasks").fetchone()


def test_an_unreadable_answer_ends_in_error_never_spinning(profiles):
    aid = orchestrator.add(profiles, "x", "le back-office")
    profiles.execute("update asks set status='en_cours' where id=?", (aid,))
    profiles.commit()
    orchestrator.process(aid, completer=lambda h, m, u: ("je ne sais pas", {}))
    a = orchestrator.get(profiles, aid)
    assert a["status"] == "erreur" and "unreadable" in a["message"]
    old = orchestrator.add(profiles, "y", "le back-office")
    profiles.execute("update asks set status='en_cours', updated_at=? where id=?", (time.time() - 600, old))
    profiles.commit()
    orchestrator.tick(profiles)
    assert orchestrator.get(profiles, old)["status"] == "erreur"


def test_a_correction_sends_the_first_plan_with_it(profiles):
    first = orchestrator.add(profiles, "relève les prix sur pro", "Telegram", {"launch": "haiku"})
    profiles.execute("update asks set status='en_cours' where id=?", (first,))
    profiles.commit()
    orchestrator.process(first, completer=answer({"profile": "pro", "goal": "relève les prix"}))
    fix = orchestrator.add(profiles, "plutôt sur perso", "Telegram", parent=first)
    assert orchestrator.get(profiles, fix)["defaults"] == {"launch": "haiku"}   # the first form's choices stay
    profiles.execute("update asks set status='en_cours' where id=?", (fix,))
    profiles.commit()
    c = answer({"profile": "perso", "goal": "relève les prix"})
    orchestrator.process(fix, completer=c)
    assert "plutôt sur perso" in c.seen[0] and '"profile": "pro"' in c.seen[0]
    assert orchestrator.get(profiles, fix)["plan"]["items"][0]["identity"] == "perso"


def test_reader_settings(monkeypatch, tmp_path):
    monkeypatch.undo()   # the real config(), not the tests' « no reader »
    from browsie import runtime
    monkeypatch.setattr(runtime, "ENV_FILE", tmp_path / "no.env")   # never this machine's .env (its ORCHESTRATOR_MODEL)
    monkeypatch.setenv("ORCHESTRATOR_HARNESS", "claude")
    monkeypatch.delenv("ORCHESTRATOR_MODEL", raising=False)
    config = tmp_path / "config.toml"
    config.write_text('[use]\nread = "haiku"\n')
    monkeypatch.setenv("BROWSIE_CONFIG", str(config))
    assert orchestrator.config() == ("claude", "haiku")
    monkeypatch.setenv("ORCHESTRATOR_HARNESS", "opencode")
    monkeypatch.setenv("ORCHESTRATOR_MODEL", "openrouter/z-ai/glm-5")
    assert orchestrator.config() == ("opencode", "openrouter/z-ai/glm-5")
    monkeypatch.setenv("LAUNCH_ENGINES", "local")   # the private instance: its goals never leave the machine
    with pytest.raises(Refused, match="local-only"):
        orchestrator.config()


def test_a_local_reader_needs_no_openrouter_key_and_a_payant_one_does(monkeypatch, tmp_path):
    monkeypatch.undo()
    from browsie import brain, runtime
    monkeypatch.setattr(runtime, "ENV_FILE", tmp_path / "no.env")
    monkeypatch.setattr(brain, "api_key", lambda: None)
    monkeypatch.delenv("LAUNCH_ENGINES", raising=False)
    monkeypatch.delenv("LOCAL_ONLY", raising=False)
    monkeypatch.setenv("ORCHESTRATOR_HARNESS", "api")
    monkeypatch.setenv("ORCHESTRATOR_MODEL", "local-model@local:off")
    assert orchestrator.config() == ("api", "local-model@local:off")           # the bug: it asked for the key here
    monkeypatch.setenv("ORCHESTRATOR_MODEL", "local-model@local:off,deepseek/deepseek-v4.1-flash@together:off")
    assert orchestrator.config()[1].startswith("local-model@local:off,")       # a local first spec is enough
    monkeypatch.setenv("ORCHESTRATOR_MODEL", "deepseek/deepseek-v4.1-flash@together:off")
    with pytest.raises(Refused, match="OPENROUTER_API_KEY"):
        orchestrator.config()
    monkeypatch.setenv("ORCHESTRATOR_MODEL", "deepseek/deepseek-v4.1-flash@together:off,@bad")
    with pytest.raises(Refused, match="cannot read"):
        orchestrator.config()
    monkeypatch.setattr(brain, "api_key", lambda: "k")
    monkeypatch.setenv("ORCHESTRATOR_MODEL", "deepseek/deepseek-v4.1-flash")      # no provider: OpenRouter picks
    assert orchestrator.config()[0] == "api"


def test_the_reader_falls_back_from_local_to_the_payant_model(monkeypatch):
    from browsie import brain
    calls = []

    def completer(spec, messages, key, timeout=0, max_tokens=0):
        calls.append((spec.label, key, timeout))
        if spec.provider == brain.LOCAL and spec.model != "ok":
            raise brain.BrainError("local down")
        return '{"tasks": []}', {"model": spec.label, "cost": 0.0, "finish": "stop"}

    specs = brain.parse_specs("local-model@local:off,deepseek/x@together:off", provider_optional=True)
    text, meta = brain.complete_any(specs, [], "k", timeout=90, completer=completer)
    assert meta["model"] == "x@together" and meta["fallback"] and [c[0] for c in calls] == ["local-model@local", "x@together"]
    assert calls[0][2] == brain.LOCAL_FIRST_TIMEOUT and calls[1][2] == 90      # a failing local never waits the whole 90 s
    calls.clear()
    with pytest.raises(brain.BrainError, match="no OpenRouter key"):          # no key: the payant spec is never tried
        brain.complete_any(specs, [], None, completer=completer)
    assert [c[0] for c in calls] == ["local-model@local"]
    ok = brain.parse_specs("ok@local:off", provider_optional=True)
    assert brain.complete_any(ok, [], None, completer=completer)[1]["fallback"] is False and calls[-1][1] == "local"
    # an empty or cut answer fails over too
    seq = iter([("", {"finish": "stop"}), ('{"a":1}', {"finish": "stop"})])
    assert brain.complete_any(specs, [], "k", completer=lambda *a, **k: next(seq))[0] == '{"a":1}'


def test_no_payant_reader_on_a_local_only_instance(monkeypatch):
    from browsie import brain
    monkeypatch.setenv("LAUNCH_ENGINES", "local")
    with pytest.raises(ValueError, match="local-only"):
        brain.parse_specs("local-model@local:off,deepseek/x", provider_optional=True)
    from browsie import runtime
    specs = [brain.Spec("deepseek/x", "", "off")]
    monkeypatch.setattr(runtime, "local_only", lambda: True)
    with pytest.raises(brain.BrainError, match="local-only"):             # even handed straight to complete_any
        brain.complete_any(specs, [], "k", completer=lambda *a, **k: ("x", {}))


def test_one_shot_never_puts_the_words_on_a_command_line(monkeypatch):
    from browsie import launcher
    calls, killed = [], []

    class P:
        # pid inventé, et le kill du groupe remplacé : avec pid=1 et os.killpg réel, one_shot faisait kill(-1) et tuait
        # toute la session utilisateur (3 fois la nuit du 17/11/2026).
        returncode, pid = 0, 424242
        stdout = json.dumps({"result": '{"tasks": []}', "total_cost_usd": 0.001})

        def __init__(self, cmd, **kw):
            self.cmd, self.kw = cmd, kw

        def communicate(self, input=None, timeout=None):
            calls.append((self.cmd, input, self.kw))
            return P.stdout, ""
    monkeypatch.setattr(launcher.subprocess, "Popen", P)
    monkeypatch.setattr(launcher, "_killpg", lambda pid, sig: killed.append(pid))
    text, meta = launcher.one_shot("claude", "haiku", "SYS", "secret goal")
    assert killed == [424242]   # ce que l'appel laisse derrière lui (serveur opencode) est tué avec son groupe (#23)
    cmd, stdin, kw = calls[0]
    assert text == '{"tasks": []}' and meta["cost"] == 0.001 and stdin == "secret goal"
    assert not any("secret" in a for a in cmd) and "--tools" in cmd and cmd[cmd.index("--tools") + 1] == ""
    assert "--no-session-persistence" in cmd and kw["cwd"] != str(launcher.HOME)   # not the repo's CLAUDE.md
    P.stdout = '{"type":"text","part":{"text":"{\\"tasks\\": []}"}}\n'
    launcher.one_shot("opencode", "openrouter/x/y", "SYS", "secret goal")
    cmd, stdin, kw = calls[1]
    assert not any("secret" in a for a in cmd) and "secret goal" in stdin
    assert json.loads(kw["env"]["OPENCODE_CONFIG_CONTENT"])["agent"]["jev-lecture"]["tools"] == {"*": False}


def test_the_page_routes(profiles):
    aid = app.create_ask(app.NewAsk(text="sur pro, poste mon texte", identity="pro", launch="haiku"))["id"]
    assert orchestrator.get(profiles, aid)["defaults"] == {"identity": "pro", "launch": "haiku", "quiet": False}
    profiles.execute("update asks set status='en_cours' where id=?", (aid,))
    profiles.commit()
    orchestrator.process(aid, completer=answer({"profile": "pro", "goal": "poste mon texte", "engine": "none", "quiet": True}))
    assert app.get_ask(aid)["status_fr"] == "understood"
    r = app.create_from_ask(aid)
    assert r["created"][0]["kind"] == "task" and r["message"].startswith("Created: task #")


def test_telegram_typed_words_become_a_plan_then_a_task(profiles, monkeypatch, tmp_path):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "t")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "42")
    monkeypatch.setattr(telegram, "SHARED", tmp_path)
    monkeypatch.setattr(orchestrator, "config", lambda: ("api", "m"))
    sent = []
    monkeypatch.setattr(telegram, "_api", lambda method, body, timeout=10: sent.append((method, body)) or
                        {"ok": True, "result": {"message_id": 500}})
    last = lambda: next(b for m, b in reversed(sent) if m in ("sendMessage", "editMessageText"))
    telegram.handle({"update_id": 1, "message": {"message_id": 1, "chat": {"id": 42}, "date": time.time(),
                                                 "text": "demain 9h sur pro avec haiku : relève mes messages, en test"}})
    assert "Reading you" in last()["text"]
    aid = profiles.execute("select id from asks").fetchone()[0]
    assert orchestrator.get(profiles, aid)["source"] == "Telegram"
    profiles.execute("update asks set status='en_cours' where id=?", (aid,))
    profiles.commit()
    at = (dt.datetime.now() + dt.timedelta(days=1)).replace(hour=9, minute=0).strftime("%Y-%m-%d %H:%M")
    orchestrator.process(aid, completer=answer({"profile": "pro", "goal": "relève mes messages", "engine": "haiku",
                                                "when": {"kind": "at", "at": at}, "quiet": True}))
    telegram.refresh()   # the menu follows by itself
    body = last()
    assert "Got it" in body["text"] and "relève mes messages" in body["text"]
    btn = next(b for row in body["reply_markup"]["inline_keyboard"] for b in row if b["text"] == "🗓 Plan it")
    telegram.handle({"update_id": 2, "callback_query": {"id": "c", "data": btn["callback_data"],
                                                        "message": {"message_id": 500, "chat": {"id": 42}}}})
    s = profiles.execute("select * from schedules").fetchone()
    assert s["identity"] == "pro" and s["engine"] == "haiku" and s["run_at"] and s["quiet"] == 1
    assert "Planned" in last()["text"] and "relève mes messages" in last()["text"]


def test_the_goal_keeps_its_layout_and_sites_need_a_limit(profiles):
    text = "Sur pro, soumets calcpit.com à l'annuaire jayde.com :\n- formulaire GRATUIT\n- arrête-toi avant « Envoyer »."
    plan = orchestrator.read(profiles, text, completer=answer(
        {"profile": "pro", "goal": "soumets calcpit.com à l'annuaire jayde.com : formulaire GRATUIT ; arrête-toi avant « Envoyer ».",
         "sites": ["jayde.com"]}))
    it = plan["items"][0]
    assert it["goal"] == "soumets calcpit.com à l'annuaire jayde.com :\n- formulaire GRATUIT\n- arrête-toi avant « Envoyer »."
    assert it["sites"] == []   # named, not a limit: the agent may still open calcpit.com
    plan = orchestrator.read(profiles, "sur pro, uniquement sur leboncoin.fr : relève les Golf", completer=answer(
        {"profile": "pro", "goal": "relève les Golf", "sites": ["leboncoin.fr", "lacentrale.fr"]}))
    assert plan["items"][0]["sites"] == ["leboncoin.fr"] and "lacentrale.fr" in plan["items"][0]["notes"][0]


def test_sites_need_a_limit_said_in_either_language(profiles):
    for said in ("only on leboncoin.fr", "exclusively on leboncoin.fr", "stay on leboncoin.fr", "limited to leboncoin.fr",
                 "restrict it to leboncoin.fr", "nothing else than leboncoin.fr", "uniquement sur leboncoin.fr",
                 "rien d'autre que leboncoin.fr"):
        plan = orchestrator.read(profiles, f"on pro, {said}: check the Golf", completer=answer(
            {"profile": "pro", "goal": "check the Golf", "sites": ["leboncoin.fr"]}))
        assert plan["items"][0]["sites"] == ["leboncoin.fr"], said
    plan = orchestrator.read(profiles, "on pro, account status (warnings, restrictions) on tiktok.com", completer=answer(
        {"profile": "pro", "goal": "account status", "sites": ["tiktok.com"]}))
    assert plan["items"][0]["sites"] == []   # « restrictions » is not a limit to some sites
    plan = orchestrator.read(profiles, "on pro, post on leboncoin.fr", completer=answer(
        {"profile": "pro", "goal": "post", "sites": ["leboncoin.fr"]}))
    assert plan["items"][0]["sites"] == []   # only named: no limit


def test_my_claude_is_never_taken_from_the_words_in_either_language(profiles):
    for said in ("?my claude", "?mon Claude", "?My Claude"):
        plan = orchestrator.read(profiles, "with my Claude, check x", {"launch": "haiku"},
                                 completer=answer({"profile": "pro", "goal": "check x", "engine": said}))
        it = plan["items"][0]
        assert it["launch"] == "haiku" and any("My Claude" in n for n in it["notes"]), said
    plan = orchestrator.read(profiles, "with my Claude, check x", completer=answer(
        {"profile": "pro", "goal": "check x", "engine": "?my claude"}))
    assert plan["items"][0]["launch"] == "" and len(plan["items"][0]["notes"]) == 1   # no default: not run
    plan = orchestrator.read(profiles, "x", {"launch": "sonnet-moi"}, completer=answer({"profile": "pro", "goal": "g", "engine": "?my claude"}))
    assert plan["items"][0]["launch"] == "sonnet" and len(plan["items"][0]["notes"]) == 1   # one note, not two


def test_whole_words_pick_the_model(profiles):
    db.set_meta(profiles, "openrouter_models", {k: {"label": k} for k in (
        "google/gemini-3.5-flash", "google/gemini-3-flash-preview", "google/gemini-3-flash-preview:batch")})
    assert orchestrator.find_model(profiles, "gemini 3 flash") == "openrouter/google/gemini-3-flash-preview"
    assert orchestrator.find_model(profiles, "gemini 3.5 flash") == "openrouter/google/gemini-3.5-flash"


def test_an_agent_run_cannot_ask_nor_plan(monkeypatch, capsys):
    from browsie import cli
    monkeypatch.setenv("BROWSIE_AGENT", "1")
    for argv in (["admin", "ask", "crée 50 tâches"], ["admin", "schedule", "add", "pro", "x", "--cron", "* * * * *"]):
        monkeypatch.setattr("sys.argv", argv)
        with pytest.raises(SystemExit, match="refusé"):
            cli.main()


def test_a_correction_cancels_the_plan_it_corrects_and_a_vanished_parent_errs(profiles):
    first = orchestrator.add(profiles, "sur pro relève les prix", "Telegram", status="en_cours")
    orchestrator.process(first, completer=answer({"profile": "pro", "goal": "relève les prix"}))
    fix = orchestrator.add(profiles, "plutôt perso", "Telegram", parent=first, status="en_cours")
    assert orchestrator.get(profiles, first)["status"] == "annulee"
    profiles.execute("delete from asks where id=?", (first,))
    profiles.commit()
    orchestrator.process(fix, completer=answer({"profile": "perso", "goal": "x"}))
    assert orchestrator.get(profiles, fix)["status"] == "erreur"


def test_a_failure_while_creating_is_recorded(profiles, monkeypatch):
    aid = orchestrator.add(profiles, "x", "le back-office", status="en_cours")
    orchestrator.process(aid, completer=answer({"profile": "pro", "goal": "a", "quiet": True},
                                               {"profile": "pro", "goal": "b", "quiet": True}))
    real, n = service.add_task, []

    def flaky(*a, **kw):
        n.append(1)
        if len(n) == 2:
            raise ValueError("base occupée")
        return real(*a, **kw)
    monkeypatch.setattr(service, "add_task", flaky)
    with pytest.raises(ValueError):
        orchestrator.create(profiles, aid, "le back-office")
    a = orchestrator.get(profiles, aid)
    assert a["status"] == "creee" and len(a["created"]) == 1 and "base occupée" in a["message"]


def test_a_reader_that_fails_is_said_in_plain_words():
    """A trial, 31/12/2026: the free model's refusal was shown as it came, a page of JSON."""
    raw = 'opencode : error\\",\\"error\\":{\\"type\\":\\"FreeUsageLimitError\\",\\"message\\":\\"Free usage limit reached. https://opencode.ai/go'
    assert "reached its limit" in orchestrator.said_plainly(raw)
    assert "not signed in" in orchestrator.said_plainly("Not logged in · Please run /login")
    assert "{" not in orchestrator.said_plainly('claude: {"a": 1}')
    assert orchestrator.said_plainly("no task found in the request") == "no task found in the request"


@pytest.mark.parametrize("text", ["Find the cheapest travel book on https://books.toscrape.com and tell me its price", "Read my unread messages on LinkedIn", "Ouvre mon panier Vinted",
                                  "What is the title of https://example.com", "Get my last invoice from OVH"])
def test_an_obvious_request_is_read_by_no_model(profiles, text, monkeypatch):
    monkeypatch.setattr(orchestrator, "complete", lambda *a, **k: pytest.fail("a model was asked"), raising=False)
    assert orchestrator.obvious(profiles, text)
    it = orchestrator.as_written(profiles, text, {})["items"][0]
    assert it["goal"] == text and not it["cron"] and not it["run_at"]


@pytest.mark.parametrize("text", ["Every Monday at 9:00, list the new flats in Lyon", "Post it tomorrow on X", "poste sur X ce soir", "Publica en X mañana", "post on X the 5th",
                                  "publie sur X à dix-huit heures", "le 5 du mois télécharge la facture", "Find the price with sonnet", "only on example.com find the price",
                                  "Find the price and also post it on X", "Open the site. Then read it", "find the price\npost it", "Finde den Preis auf amazon.de morgen",
                                  "read the messages of pro", "run a test on the site", "post on X on mon", "open the site in a bit", "x" * 301,
                                  "Post hello on my X", "Post hello on my X tmrw", "Read my X 2027-01-05", "lis mon X dans la soirée", "Post hello on my X, my LinkedIn, my Facebook",
                                  "surveille mes messages Vinted", "Keep checking the price of the PS5", "Open my X but show me first", "find the price fortnightly", "ouvre X le quinze",
                                  "trouve le prix et envoie un message", "read the price and buy it",
                                  "Read my mail and archive it", "get me a taxi", "ouvre Vinted et mets en vente mon vélo"])
def test_a_doubt_goes_to_the_reader(profiles, text):
    assert not orchestrator.obvious(profiles, text)


def test_the_time_picked_in_the_menu_is_never_lost(profiles):
    aid = orchestrator.add(profiles, "Find the cheapest travel book on https://books.toscrape.com", "the back-office", {"go": True, "cron": "30 7 * * *"})
    profiles.execute("update asks set status='en_cours' where id=?", (aid,))
    profiles.commit()
    orchestrator.process(aid, completer=lambda *a: pytest.fail("a model was asked"))
    a = orchestrator.get(profiles, aid)
    assert a["plan"]["items"][0]["cron"] == "30 7 * * *" and "07:30" in a["plan"]["items"][0]["when"] and not a["created"]   # one tap creates it
    aid = orchestrator.add(profiles, "Post the bread of the day on my X", "the back-office", {"go": True, "cron": "30 7 * * *"})
    profiles.execute("update asks set status='en_cours' where id=?", (aid,))
    profiles.commit()

    def down(*a):
        raise Refused("no reader")
    orchestrator.process(aid, completer=down)
    a = orchestrator.get(profiles, aid)
    assert not a["created"] and all(i["cron"] == "30 7 * * *" for i in (a["plan"] or {}).get("items", []))
    with pytest.raises(Refused):
        orchestrator.add(profiles, "x", "the back-office", {"cron": "99 7 * * *"})
