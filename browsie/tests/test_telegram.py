"""The Telegram bot: one living message, driven by fake updates (no network)."""
import json
import re
import time

import pytest

from browsie import db, human, service, telegram


@pytest.fixture
def bot(tmpdb, monkeypatch, tmp_path):
    from browsie import remote
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "t")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "42")
    monkeypatch.setattr(telegram, "SHARED", tmp_path)
    monkeypatch.setattr(remote, "TOKENS", tmp_path / "handoff")   # never the real instance's take-over tokens
    monkeypatch.setattr(service, "public_base", lambda: "http://pc.ts.net")
    clock = [time.time()]
    monkeypatch.setattr(telegram, "_now", lambda: clock[0])
    sent = []

    def api(method, body, timeout=10):
        sent.append((method, body))
        for row in (body.get("reply_markup") or {}).get("inline_keyboard") or []:
            for b in row:
                assert len(b.get("callback_data", "").encode()) <= 64 and b["text"]
        return {"ok": True, "result": {"message_id": 500}}
    monkeypatch.setattr(telegram, "_api", api)

    class Bot:
        n = 0
        sent_all = sent

        def text(self, s, chat=42, date=None, to=None):
            Bot.n += 1
            telegram.handle({"update_id": Bot.n, "message": {"message_id": Bot.n, "chat": {"id": chat}, "text": s,
                                                             "date": date or clock[0],
                                                             **({"reply_to_message": {"message_id": to}} if to else {})}})
            return self.last()

        def tap(self, label, chat=42, stale=False, on=500):
            """Tap the button whose text contains `label` on the last menu shown."""
            kb = self.last()[1]
            btns = [b for row in kb for b in row if "callback_data" in b]
            b = next((b for b in btns if b["text"] == label), None) or next(b for b in btns if label in b["text"])
            Bot.n += 1
            telegram.handle({"update_id": Bot.n, "callback_query": {"id": f"c{Bot.n}", "data": b["callback_data"],
                                                                     "message": {"message_id": on, "chat": {"id": chat}}}}, stale)
            return self.last()

        def labels(self):
            return [b["text"] for row in self.last()[1] for b in row]

        def last(self):
            m, b = next((m, b) for m, b in reversed(sent) if m in ("sendMessage", "editMessageText"))
            return b["text"], b["reply_markup"]["inline_keyboard"]

        def toast(self):
            return next(b for m, b in reversed(sent) if m == "answerCallbackQuery")

        def beat(self, age=0):
            db.set_meta(tmpdb, "reconciler_beat", clock[0] - age)

        def advance(self, s):
            clock[0] += s

    return Bot()


def add(con, goal="prices on ebay", status="", name="pro", **kw):
    if not con.execute("select 1 from identities where name=?", (name,)).fetchone():
        service._insert(con, name)
    tid = service.add_task(con, name, goal)
    kw = {**({"status": status} if status else {}), **kw}
    if kw:
        con.execute(f"update tasks set {', '.join(k + '=?' for k in kw)} where id=?", (*kw.values(), tid))
    con.commit()
    return tid


def get(con, tid):
    return con.execute("select * from tasks where id=?", (tid,)).fetchone()


# ---- the first screen ---------------------------------------------------------------------------------------------

def test_the_first_screen_says_who_needs_you_and_stays_short(bot, tmpdb):
    bot.beat()
    text, _ = bot.text("/menu")
    assert text.startswith("😴 <b>All quiet</b>") and "PC" not in text and bot.labels()[-1].endswith("Open app")
    add(tmpdb, "watch a price", "en_cours", updated_at=time.time())
    add(tmpdb, "read", "termine", updated_at=time.time())
    add(tmpdb, "a test", "termine", updated_at=time.time(), quiet=1)
    assert bot.text("/menu")[0].startswith("⚙️ <b>All good, I'm on it</b>\n⚙️ 1 at work · 🎉 1 done today")
    ids = [add(tmpdb, f"login {i}", "login") for i in range(7)]
    text, kb = bot.text("/menu")
    assert "👋 <b>7 tasks need you</b>" in text and sum(l.startswith("🔑 pro") for l in bot.labels()) == telegram.HOME_MAX
    assert "👋 All 7" in bot.labels() and len(text.splitlines()) <= 5
    bot.tap("All 7")
    assert sum(l.startswith("🔑 pro") for l in bot.labels()) == len(ids)


def test_a_silent_pc_is_said_and_a_healthy_one_is_not(bot, tmpdb):
    assert "has not started Browsie yet" in bot.text("/menu")[0]
    bot.beat()
    assert "PC" not in bot.text("/menu")[0]
    bot.beat(age=1500)
    assert "silent for 25 min: nothing moves" in bot.text("/menu")[0]


def test_lists_have_three_tabs_and_leave_ended_tests_to_the_app(bot, tmpdb):
    wait, run = add(tmpdb, "check me", "a_verifier"), add(tmpdb, "going")
    add(tmpdb, "a test", "termine", quiet=1)
    waiting_test = add(tmpdb, "waiting test", "login", quiet=1)
    assert "Nothing" not in bot.text("/tasks")[0] and any("going" in l for l in bot.labels())
    bot.tap("👋 You")
    assert any("check me" in l for l in bot.labels()) and any("waiting test" in l for l in bot.labels())
    assert "Nothing finished yet" in bot.tap("🏁 Done")[0]
    for i in range(10):
        add(tmpdb, f"n{i}", "termine", updated_at=i + 1)
    bot.tap("🏁 Done")
    assert any("n9" in l for l in bot.labels()) and not any("n1" in l for l in bot.labels())
    bot.tap("Older")
    assert any("n1" in l for l in bot.labels())
    bot.tap("n1")
    bot.tap("← Back")   # the page of the list it came from
    assert any("n1" in l for l in bot.labels()) and get(tmpdb, wait) and get(tmpdb, run) and get(tmpdb, waiting_test)


# ---- a task's card ------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("row,line", [
    ({"status": "login", "detail": "login needed on https://signin.ebay.de/x"}, "🔑 pro needs you to log in to ebay.de"),
    ({"status": "captcha", "detail": "on https://www.ebay.de/x"}, "🧩 pro is stuck on a captcha on ebay.de"),
    ({"status": "2fa", "detail": "2FA code needed on https://x.com/login"}, "🔢 pro needs a code for x.com"),
    ({"status": "bloque", "detail": "site blocked on https://www.ebay.de/x"}, "🚧 pro is blocked by ebay.de"),
    ({"status": "a_valider", "detail": "final click on https://x.com/compose"}, "👆 pro needs your last click on x.com"),
    ({"status": "a_verifier"}, "👀 pro wants you to check this"), ({"status": "termine"}, "🎉 pro did it"),
    ({"status": "echec"}, "💥 pro did not make it"), ({"status": "annulee"}, "🚫 pro was stopped"),
    ({"launch": "demandee"}, "⏳ pro is starting"), ({}, "⏳ pro is waiting to start"),
    ({"status": "en_cours", "launch": "erreur"}, "😴 pro stopped moving")])
def test_a_task_is_told_in_one_line(tmpdb, row, line):
    t = get(tmpdb, add(tmpdb, **row))
    assert telegram.headline(t, rich=False).startswith(line)
    assert telegram.said(t) == ""   # its detail only repeats the line


def test_a_human_step_is_answered_in_two_taps(bot, tmpdb):
    from browsie import remote
    bot.beat()
    tid = add(tmpdb, status="login", detail="login needed on https://signin.ebay.de/x", launch="finie", launch_engine="haiku")
    bot.text("/menu")
    text, kb = bot.tap("prices on ebay")
    assert bot.labels()[:3] == ["📱 Log in", "✅ Done", "Skip"] and len(text.splitlines()) == 2
    assert f":{remote.REMOTE_PORT}/h/{tid}/" in kb[0][0]["url"]
    assert "Go on without ebay.de?" in bot.tap("Skip")[0]
    bot.tap("No")
    assert get(tmpdb, tid)["status"] == "login"
    bot.tap("Skip")
    bot.tap("Yes, skip")
    t = get(tmpdb, tid)
    assert (t["status"], t["launch"]) == ("en_cours", "demandee") and "ebay.de" in bot.toast()["text"]
    other = add(tmpdb, "post on x", "2fa", detail="2FA code needed on https://x.com/login", launch="finie", launch_engine="haiku")
    bot.text("/menu")
    bot.tap("post on x")
    bot.tap("✅ Done")
    assert (get(tmpdb, other)["status"], get(tmpdb, other)["launch"]) == ("en_cours", "demandee")


def test_start_uses_the_tasks_own_ai_never_my_claude(bot, tmpdb):
    tid = add(tmpdb, launch_engine="haiku")
    bot.text("/tasks")
    bot.tap("prices")
    assert any(l.startswith("▶️ Start (Haiku 5.5") for l in bot.labels())
    bot.tap("Start")
    assert (get(tmpdb, tid)["launch"], get(tmpdb, tid)["launch_engine"]) == ("demandee", "haiku")
    from browsie.launcher import engines, resume_engine
    full = next(k for k, e in engines().items() if e.get("full"))
    assert telegram._engine({"launch_engine": full}) == resume_engine() == telegram._engine()


def test_stop_and_close_ask_first(bot, tmpdb):
    tid = add(tmpdb)
    bot.text("/tasks")
    bot.tap("prices")
    assert "Stop <b>pro</b>?" in bot.tap("⏹ Stop")[0]
    bot.tap("No")
    assert get(tmpdb, tid)["wish"] == ""
    bot.tap("⏹ Stop")
    assert "Stopping" in bot.tap("Yes, stop")[0] and get(tmpdb, tid)["wish"] == "stop"
    done = add(tmpdb, "read", "a_verifier", result="Read.")
    bot.text("/menu")
    bot.tap("read")
    assert "Close it as done?" in bot.tap("Looks good")[0]
    bot.tap("Yes, done")
    assert get(tmpdb, done)["wish"] == "termine"
    click = add(tmpdb, "publish it", "a_valider", detail="on https://x.com/compose", final_click="Post all")
    bot.text("/menu")
    bot.tap("publish it")
    assert "Did you click “Post all”?" in bot.tap("✅ Done")[0]   # the site's own button
    bot.tap("Yes, done")
    assert get(tmpdb, click)["wish"] == "termine"


def test_reply_goes_to_the_ai_whatever_the_status(bot, tmpdb):
    wait = add(tmpdb, "vinted listing", "a_valider", detail="listing ready")
    bot.text("/menu")
    assert "listing ready" in bot.tap("vinted")[0]   # what it says beyond the headline is kept
    assert "What should change" in bot.tap("💬 Reply")[0]
    bot.text("set the condition to New")
    t = get(tmpdb, wait)
    assert (t["status"], t["followup"], t["launch"]) == ("en_cours", "set the condition to New", "demandee")
    done = add(tmpdb, "read", "termine", result="ok", updated_at=time.time())
    bot.text("/tasks")
    bot.tap("🏁 Done")
    bot.tap("read")
    assert not any("Stop" in l for l in bot.labels())
    bot.tap("💬 Reply")
    assert "Your note is waiting" in bot.text("Add the prices")[0] and get(tmpdb, done)["followup"] == "Add the prices"


def test_a_text_sent_as_a_reply_goes_to_that_task(bot, tmpdb):
    a, b = add(tmpdb, "first", "login"), add(tmpdb, "second", "termine", result="ok")
    telegram.track("42", 90, a, "login")
    bot.text("Use the Google account", to=90)   # to a notification
    assert get(tmpdb, a)["followup"] == "Use the Google account"
    bot.text("/tasks")
    bot.tap("🏁 Done")
    bot.tap("second")
    bot.text("Once more", to=500)   # to the card on the screen
    assert get(tmpdb, b)["followup"] == "Once more" and tmpdb.execute("select count(*) from tasks").fetchone()[0] == 2


def test_a_long_result_is_cut_and_the_whole_one_comes_in_messages(bot, tmpdb):
    result = "\n".join(f"line {i} " + "x" * 80 for i in range(120))   # ~10 000 characters
    add(tmpdb, "read", "termine", result=result)
    add(tmpdb, "links", "termine", result="[Baignoire L](https://ex.fr/p?a=1&b=2)")
    bot.text("/tasks")
    bot.tap("🏁 Done")
    text, _ = bot.tap("read")
    assert text.count("line ") < 12 and "…</blockquote>" in text
    before = len(bot.sent_all)
    bot.tap("Full result")
    msgs = [b for m, b in bot.sent_all[before:] if m == "sendMessage" and "reply_markup" not in b]
    assert len(msgs) == 3 and all(len(b["text"]) <= 4096 for b in msgs) and "".join(b["text"] for b in msgs).count("line ") == 120
    assert telegram.sweep() == 0   # asked for: they stay until /clear
    bot.tap("← Back")
    assert '<a href="https://ex.fr/p?a=1&amp;b=2">Baignoire L</a>' in bot.tap("links")[0]


def test_watch_live_opens_the_agent_at_work(bot, tmpdb):
    """The same page as in the app (watch.py), on the profile itself or on a copy; no link carries a screen's password."""
    service._insert(tmpdb, "pro")
    service._insert(tmpdb, "pro-t9", parent="pro")
    tid = service.add_task(tmpdb, "pro", "prices on ebay", ["ebay.de"])
    tmpdb.execute("update identities set observed='running'")
    for shared in (1, 0):
        tmpdb.execute("update tasks set status='en_cours', updated_at=?, shared=?, worker='pro-t9' where id=?", (telegram._now(), shared, tid))
        tmpdb.commit()
        bot.text("/tasks")
        bot.tap("prices")
        url = next(b["url"] for row in bot.last()[1] for b in row if b["text"].endswith("Watch"))
        assert f"/h/{tid}/" in url and url.endswith("/watch") and "pwd=" not in url


# ---- a new task ---------------------------------------------------------------------------------------------------

@pytest.fixture
def no_reader(monkeypatch):
    from browsie import orchestrator

    def config():
        raise service.Refused("no reader")
    monkeypatch.setattr(orchestrator, "config", config)


def test_words_become_a_task_on_the_default_agent_or_the_one_picked(bot, tmpdb, no_reader):
    service._insert(tmpdb, "pro")
    service._insert(tmpdb, "old")
    service.delete_profile(tmpdb, "old")
    tmpdb.commit()
    text, _ = bot.text("Get the prices of Golf 6")
    assert text.startswith("📝 <b>Browsie</b> · now") and "Golf 6" in text   # nobody named: no question
    text, _ = bot.tap("👤 Account")
    assert "Who should do it?" in text and "Golf 6" in text and "pro" in bot.labels() and "old" not in bot.labels()
    text, _ = bot.tap("pro")
    assert text.startswith("📝 <b>pro</b> · now") and "Golf 6" in text and len(text.splitlines()) == 2
    bot.tap("▶️ Go")
    t = tmpdb.execute("select * from tasks").fetchone()
    assert (t["identity"], t["goal"], t["launch"], t["quiet"], t["created_by"]) == ("pro", "Get the prices of Golf 6", "demandee", 0, "telegram")
    assert "pro</b> is starting" in bot.last()[0]
    assert bot.text("Read my messages")[0].startswith("📝 <b>pro</b>")   # the agent is remembered
    bot.tap("👤 Account")
    assert "A fresh browser" in bot.tap("A fresh browser")[0]
    bot.tap("Cancel")
    assert tmpdb.execute("select count(*) from tasks").fetchone()[0] == 1 and "draft" not in telegram._chat("42")


def test_the_agent_of_a_plan_can_be_changed_and_the_rest_is_kept(bot, tmpdb):
    from browsie import orchestrator
    service._insert(tmpdb, "pro")
    item = {"identity": service.DEFAULT, "goal": "Read my messages", "sites": ["x.com"], "launch": "haiku", "launch_label": "Claude Haiku 5.5", "decision": "",
            "egress": "home", "depth": "rapide", "shared": False, "quiet": True, "cron": "", "run_at": None, "when": "now", "notes": [], "missing": []}
    tmpdb.execute("insert into asks (text, status, source, plan, created_at, updated_at) values ('x', 'prete', 'Telegram', ?, 1, 1)", (json.dumps({"items": [item]}),))
    tmpdb.commit()
    aid = tmpdb.execute("select max(id) from asks").fetchone()[0]
    assert orchestrator.get(tmpdb, aid)["status"] == "prete"
    bot.text("/menu")
    st = telegram._chat("42")
    st["screen"] = ["ask", [aid]]
    telegram._save("42", st)
    telegram.refresh()
    assert "Got it" in bot.last()[0] and "<b>Browsie</b> · now" in bot.last()[0] and "▶️ Go" in bot.labels()
    bot.tap("👤 Account")
    text, _ = bot.tap("pro")
    assert "Haiku 5.5" in text and "x.com · undercover: never · quick · test, no notification" in text
    bot.tap("▶️ Go")
    t = tmpdb.execute("select * from tasks").fetchone()
    assert (t["identity"], t["egress"], t["depth"], t["quiet"], t["launch_engine"], json.loads(t["sites"])) == ("pro", "home", "rapide", 1, "haiku", ["x.com"])


def test_a_refused_text_comes_back_with_its_question(bot, tmpdb):
    add(tmpdb, "x", "login")
    bot.text("/menu")
    bot.tap("🔑 pro")
    bot.tap("💬 Reply")
    tmpdb.execute("update tasks set wish='stop'")
    tmpdb.commit()
    text, _ = bot.text("do it <again>")
    assert text.startswith("⚠️") and "<code>do it &lt;again&gt;</code>" in text and "What should change" in text


def test_commands(bot, tmpdb, no_reader):
    assert [c["command"] for c in telegram.COMMANDS] == ["menu", "task", "tasks", "clear"]
    for c in telegram.COMMANDS:
        assert re.fullmatch(r"[\x20-\x7e]{3,256}", c["description"]), c
    service._insert(tmpdb, "pro")
    tmpdb.commit()
    for cmd in ("/tasks", "/taches"):
        assert "⚙️ Going" in bot.text(cmd)[0], cmd
    for cmd in ("/task", "/new", "/tache"):
        bot.text(f"{cmd} find a flight")
        assert telegram._chat("42")["draft"]["goal"] == "find a flight", cmd
    assert "What should I do?" in bot.text("/task")[0]
    assert "All quiet" in bot.text("/start")[0]


# ---- one living message -------------------------------------------------------------------------------------------

def test_a_tapped_notification_becomes_the_screen(bot, tmpdb):
    tid = add(tmpdb, status="login")
    bot.text("/menu")
    telegram.track("42", 700, tid, "login")
    bot.sent_all.clear()
    telegram.handle({"update_id": 9, "callback_query": {"id": "z", "data": telegram._cb("ti", tid), "message": {"message_id": 700, "chat": {"id": 42}}}})
    calls = [(m, b.get("message_id")) for m, b in bot.sent_all if m != "answerCallbackQuery"]
    assert calls == [("deleteMessage", 500), ("editMessageText", 700)] and "Yes, skip" in bot.labels()
    tmpdb.execute("update tasks set status='en_cours'")
    tmpdb.commit()
    assert telegram.sweep() == 0   # the screen is no notification any more
    bot.tap("Yes, skip", on=700)
    assert bot.toast()["show_alert"] is False or bot.toast()["text"]


def test_an_answer_never_lands_above_a_notification(bot, tmpdb):
    bot.text("/menu")
    bot.sent_all.clear()
    bot.text("/tasks")
    assert [m for m, _ in bot.sent_all] == ["deleteMessage", "editMessageText"]   # nothing below: drawn in place
    telegram.track("42", 700, add(tmpdb, status="login"), "login")
    bot.sent_all.clear()
    bot.text("/tasks")
    assert [m for m, _ in bot.sent_all] == ["deleteMessage", "deleteMessage", "sendMessage"]


def test_clear_deletes_everything_but_the_menu(bot, tmpdb, monkeypatch):
    bot.text("/menu")
    telegram.track("42", 7)
    telegram.track("42", 8)
    sent = []
    real = telegram._api
    monkeypatch.setattr(telegram, "_api", lambda m, b, timeout=10: sent.append((m, b)) or real(m, b, timeout))
    bot.text("/clear")
    assert [b["message_ids"] for m, b in sent if m == "deleteMessages"] == [[7, 8]]
    assert not any(m == "sendMessage" for m, _ in sent)


def test_strangers_and_stale_buttons(bot, tmpdb):
    with pytest.raises(StopIteration):   # nothing sent to a stranger
        bot.text("/menu", chat=666)
    bot.text("/menu")
    telegram.handle({"update_id": 99, "callback_query": {"id": "z", "data": telegram._cb("t", 99),
                                                         "message": {"message_id": 500, "chat": {"id": 42}}}})
    assert "not found" in bot.toast()["text"]
    for old in ("m|browsie|pl", "ign|browsie|4", "m|browsie|ee|haiku"):   # a button of an older version still in the chat
        telegram.handle({"update_id": 100, "callback_query": {"id": "z", "data": old, "message": {"message_id": 500, "chat": {"id": 42}}}})
        assert "gone" in bot.toast()["text"] and "All quiet" in bot.last()[0]


def test_updates_for_another_instance_are_queued_for_it(bot, monkeypatch):
    other = {"update_id": 7, "callback_query": {"id": "c", "data": "m|my-project|h", "message": {"chat": {"id": 42}}}}
    calls = []
    monkeypatch.setattr(telegram, "_api", lambda m, b, timeout=10: calls.append(m) or {"result": [other] if m == "getUpdates" else {}})
    telegram.read_once(0)
    assert calls == ["getUpdates"]                     # not handled here
    monkeypatch.setattr(telegram, "INSTANCE", "my-project")
    handled = []
    monkeypatch.setattr(telegram, "handle", lambda u, stale=False: handled.append(u))
    assert telegram.drain() == 1 and handled == [other]


def test_callback_data_never_exceeds_telegram_limit(bot, tmpdb, no_reader):
    with pytest.raises(ValueError):
        telegram._cb("tl", "@" + "x" * 60, 0)
    name = "un-profil-au-nom-tres-long-2026"
    service._insert(tmpdb, name)
    tmpdb.commit()
    bot.text("go")
    bot.tap("👤 Account")
    assert f"<b>{name}</b>" in bot.tap(name)[0]


def test_the_screen_follows_the_db_but_never_under_the_thumb(bot, tmpdb):
    bot.text("/menu")
    bot.sent_all.clear()
    telegram.refresh()
    assert bot.sent_all == []                                          # nothing changed: no edit
    tid = add(tmpdb, "x", "captcha")
    telegram.refresh()
    assert [m for m, _ in bot.sent_all] == ["editMessageText"] and "1 task needs you" in bot.last()[0]
    bot.tap("🧩 pro")
    for step in ("💬 Reply", "⏹ Stop"):                                 # a question, a confirmation
        bot.tap(step)
        bot.sent_all.clear()
        tmpdb.execute("update tasks set status=iif(status='captcha', 'login', 'captcha')")
        tmpdb.commit()
        telegram.refresh()
        assert bot.sent_all == [], step
        telegram.handle({"update_id": 9, "callback_query": {"id": "z", "data": telegram._cb("t", tid), "message": {"message_id": 500, "chat": {"id": 42}}}})
    st = telegram._chat("42")
    st["screen"] = ["profiles", []]   # a screen of an older version
    telegram._save("42", st)
    telegram.refresh()
    assert "needs you" in bot.last()[0]


def test_cancel_returns_to_the_screen_the_question_came_from(bot, tmpdb):
    add(tmpdb, "x", "login")
    bot.text("/menu")
    bot.tap("🔑 pro")
    bot.tap("💬 Reply")
    assert "log in" in bot.tap("Cancel")[0]
    assert telegram._chat("42").get("waiting") is None


def test_typed_answer_goes_to_the_instance_that_asked(bot, monkeypatch):
    monkeypatch.setattr(telegram, "INSTANCE", "my-project")
    bot.text("/task")
    monkeypatch.setattr(telegram, "INSTANCE", "browsie")
    assert telegram._target({"message": {"chat": {"id": 42}, "text": "pro"}}) == "my-project"


def test_an_old_tap_or_text_does_nothing(bot, tmpdb):
    tid = add(tmpdb)
    bot.text("/tasks")
    bot.tap("prices")
    bot.tap("⏹ Stop")
    bot.tap("Yes, stop", stale=True)
    assert "too old" in bot.toast()["text"] and get(tmpdb, tid)["wish"] == ""
    text, _ = bot.text("Find a flight", date=time.time() - 1200)
    assert "too old" in text and "<code>Find a flight</code>" in text and "draft" not in telegram._chat("42")


def test_updates_after_a_reading_gap_are_stale(bot, tmpdb, monkeypatch):
    service._insert(tmpdb, "pro")
    tmpdb.commit()
    tid = service.add_task(tmpdb, "pro", "x")
    sh = telegram._shared()
    sh.execute("insert or replace into telegram_state (key, value) values ('polled_at', ?)", (str(time.time() - 1200),))
    sh.commit()
    sh.close()
    tap = {"update_id": 9, "callback_query": {"id": "c", "data": telegram._cb("tSx", tid),
                                              "message": {"message_id": 500, "chat": {"id": 42}}}}
    api = telegram._api
    monkeypatch.setattr(telegram, "_api", lambda m, b, timeout=10: {"result": [tap]} if m == "getUpdates" else api(m, b))
    telegram.read_once(0)
    assert "too old" in bot.toast()["text"] and tmpdb.execute("select wish from tasks").fetchone()[0] == ""
    telegram.read_once(0)   # the gap is closed: the same tap counts now
    assert tmpdb.execute("select wish from tasks").fetchone()[0] == "stop"


def test_a_bug_is_told_and_refusals_are_english(bot, tmpdb, monkeypatch):
    tid = add(tmpdb, "x")
    assert telegram.ignore(tmpdb, tid).endswith("(waiting).")   # the status as the page says it, never the stored word
    with pytest.raises(service.Refused, match="waiting"):
        human.finish(tmpdb, tid, "Telegram")
    assert telegram.fr("task #3 a_verifier: someone is driving it") == "task #3 result to check: someone is driving it"
    assert telegram.fr("task #3 login: create a new task") == "task #3 login needed: create a new task"
    assert telegram.fr("the login page is open (login)") == "the login page is open (login needed)"   # an ordinary word stays
    bot.text("/tasks")
    monkeypatch.setattr(telegram, "on_tap", lambda *a: 1 / 0)
    bot.tap("pro")
    assert "broke" in bot.toast()["text"] and bot.toast()["show_alert"]


# ---- signing ------------------------------------------------------------------------------------------------------

def _to_sign(con, text="See you <b>Monday</b>", **kw):
    tid = add(con, "post on x")
    seal = {"digest": "ab" * 32, "button": "Post", "url": "https://x.com/compose", "site": "x.com", "who": "@pro_x", "around": "Audience: Everyone", "boxes": [["Share publicly", True]],
            "cut": False, "again": False, "beyond": False, "images": 1,
            "videos": 0, "careful": False, "edit": 0, "shot": "", "texts": [{"name": "Post text", "text": text, "long": True}], **kw}
    con.execute("update tasks set status='a_valider', detail='post ready', final_click='Post', seal=? where id=?", (json.dumps(seal), tid))
    con.commit()
    return tid


def test_read_and_sign_shows_the_whole_text_then_records_the_tap(bot, tmpdb):
    bot.beat()
    tid = _to_sign(tmpdb)
    bot.text("/menu")
    text, _ = bot.tap("✍️ pro")   # straight to the text, no screen between
    assert "<b>pro</b> on x\u2060.com, as <b>@\u2060pro_x</b>" in text and "<blockquote>See you &lt;b&gt;Monday&lt;/b&gt;</blockquote>" in text
    assert "1 image" in text and "Audience: Everyone" in text and "☑ Share publicly" in text
    assert get(tmpdb, tid)["signing"] == ""   # reading signs nothing
    n = len(bot.sent_all)
    telegram.refresh()
    assert len(bot.sent_all) == n   # never redrawn under the thumb
    bot.tap("Approve and post")
    assert get(tmpdb, tid)["signing"] == "sign"
    assert tuple(tmpdb.execute("select task_id, source, outcome from signatures").fetchone()) == (tid, "Telegram", "")
    assert "is pressing the button you approved" in bot.last()[0] and "✅ Done" not in bot.labels() and not any("Stop" in l for l in bot.labels())
    bot.sent_all.clear()
    tmpdb.execute("update tasks set status='termine', signing='', seal='', result='“Post” pressed on x.com, approved by you.'")
    tmpdb.commit()
    telegram.refresh()   # it went through: a new silent message, with confetti
    assert [m for m, _ in bot.sent_all] == ["deleteMessage", "sendMessage"]
    assert bot.sent_all[1][1]["message_effect_id"] == telegram.CONFETTI and bot.sent_all[1][1]["disable_notification"] and "🎉" in bot.last()[0]
    bot.sent_all.clear()
    telegram.refresh()
    assert bot.sent_all == []


def test_no_confetti_when_nothing_was_sent(bot, tmpdb):
    _to_sign(tmpdb)
    bot.text("/menu")
    bot.tap("✍️ pro")
    bot.tap("Approve and post")
    tmpdb.execute("update tasks set signing='', detail='Nothing was sent: the page changed after you read it. Check it again.'")
    tmpdb.commit()
    bot.sent_all.clear()
    telegram.refresh()
    assert [m for m, _ in bot.sent_all] == ["editMessageText"] and "Nothing was sent" in bot.last()[0] and "✅ Read and approve" in bot.labels()


def test_a_text_changed_since_the_message_is_not_signed(bot, tmpdb):
    tid = _to_sign(tmpdb)
    bot.text("/menu")
    bot.tap("✍️ pro")
    tmpdb.execute("update tasks set seal=replace(seal, ?, ?)", ("ab" * 32, "cd" * 32))
    tmpdb.commit()
    bot.tap("Approve and post")
    assert get(tmpdb, tid)["signing"] == ""


@pytest.mark.parametrize("kw", [{"text": "word " * 1100}, {"cut": True}])
def test_what_does_not_fit_the_phone_is_not_signed_on_half_of_it(bot, tmpdb, kw):
    _to_sign(tmpdb, **kw)
    bot.text("/menu")
    text, _ = bot.tap("✍️ pro")
    assert "too much to read here" in text and not any("Approve" in l for l in bot.labels())


# ---- words --------------------------------------------------------------------------------------------------------

def test_durations_and_counts():
    assert [telegram._dur(s) for s in (5, 59, 60, 3599, 3600, 7500, 86399, 86400, 3 * 86400 + 4 * 3600 + 120)] == \
        ["5 s", "59 s", "1 min", "59 min", "1 h 00", "2 h 05", "23 h 59", "1 d 0 h", "3 d 4 h"]
    assert [telegram._n(n, "task") for n in (0, 1, 2)] == ["0 tasks", "1 task", "2 tasks"]
    assert telegram.task_url(12).endswith("/#tasks/12")


FRENCH = re.compile(r"[éèêëàâçùûôîïœ«»]|\b(le|la|les|des|une|pour|avec|dans|sur|aucun|aucune|tâche|tâches|tache|réglages|annuler|"
                    r"profil|profils|ignorer|lancer|arrêter|supprimer|erreur|oui|non|maj|jamais|rien|comptes?|résultat|ouvrir|"
                    r"reprendre|nouvelle|nouveau|demandé|terminé|échec|planifier|planifiées|consigne|moteur|modèle|essais?|"
                    r"attend|connexion|requise|valider|vérifier|éphémère|ephemere|actualiser|retour|sortie|niveau|quand|"
                    r"ajouter|choisis|clics)\b", re.I)


def seen(text, kb=None):
    """Everything a person reads on a screen: its text without the tags, and each button's label."""
    return re.sub(r"<[^>]+>", "", text) + "\n" + "\n".join(b["text"] for row in (kb or []) for b in row)


def test_every_screen_is_english_and_short(bot, tmpdb, monkeypatch):
    """Every card, list, question and confirmation for sample tasks: no French word, no stored status, few lines and buttons."""
    from browsie import orchestrator
    bot.beat()
    shots, ids = {}, {}
    for status in telegram.TASK_FR:
        ids[status] = add(tmpdb, "Get the prices of Golf 6 cars", status, detail="on https://www.ebay.de/x" if status in db.NEEDS_HUMAN else "",
                          result="4 500 EUR" if status in ("termine", "a_verifier") else "", launch="finie", updated_at=time.time())
    signed = _to_sign(tmpdb)

    def keep(label, call):
        try:
            text, kb = call()[:2]
        except service.Refused as exc:
            shots[label] = telegram.fr(exc)
            return
        shots[label] = seen(text, kb)
        assert len(text.splitlines()) <= 14 and len(kb) <= 6 or label.startswith("list"), f"{label}: too long\n{shots[label]}"
    keep("home", lambda: telegram.home(tmpdb))
    for seg in telegram.SEGS:
        keep(f"list {seg}", lambda: telegram.tasks(tmpdb, seg))
    for status, tid in {**ids, "signed": signed}.items():
        for f in (telegram.task, telegram.task_stop_confirm, telegram.task_ignore_confirm, telegram.task_finish_confirm, telegram.task_sign_confirm):
            keep(f"{f.__name__} {status}", lambda: f(tmpdb, tid))
    keep("pick", lambda: telegram.pick_profile(tmpdb))
    for what in telegram.ASK:
        keep(f"ask {what}", lambda: telegram.ask({}, what, "7"))
    item = {"identity": "pro", "goal": "Get the prices", "sites": ["leboncoin.fr"], "launch": "sonnet", "launch_label": "Claude Sonnet 5.5", "decision": "jev",
            "egress": "proxy", "depth": "fond", "shared": True, "quiet": True, "cron": "", "run_at": None, "when": "now", "notes": ["the site is not allowed"], "missing": []}
    for status, extra in {"demandee": {}, "en_cours": {}, "erreur": {"message": "nothing could be read"}, "annulee": {}, "prete": {},
                          "creee": {"created": [{"kind": "task", "id": 1}]}}.items():
        a = {"status": status, "text": "Get the prices", "message": "", "created": [], "parent": None, "plan": {"items": [item], "note": "Two sites"}, **extra}
        monkeypatch.setattr(orchestrator, "get", lambda con, aid, a=a: a)
        keep(f"request {status}", lambda: telegram.ask_view(tmpdb, 1))
    assert len(shots) > 60
    stored = {"en_attente", "en_cours", "a_valider", "a_verifier", "termine", "echec", "annulee"}
    for label, shown in shots.items():
        hit = FRENCH.search(shown)
        assert not hit, f"{label}: French left ({hit.group(0)!r}) in:\n{shown}"
        assert not (set(re.findall(r"[a-z_]+", shown)) & stored), label


def test_a_missing_engine_is_said_without_the_config_file():
    from browsie import engines
    assert telegram.fr(f"no agent was named: pick one, or the one used by default is {engines.missing('run')}") \
        == "No AI is set up yet: pick one in the app, under Settings."


def test_a_long_button_and_the_descriptions_are_said_whole(bot, tmpdb):
    label = "Place the order and pay 1,250.00 EUR every month from today"
    _to_sign(tmpdb, button=label, prose="A mug made by hand & fired twice.")
    bot.text("/menu")
    text, _ = bot.tap("✍️ pro")
    assert f"The button says: <b>{label}</b>" in text and "✅ Approve" in bot.labels()
    assert "<blockquote expandable>A mug made by hand &amp; fired twice.</blockquote>" in text


def test_a_reply_to_the_text_to_sign_goes_to_its_task(bot, tmpdb, monkeypatch):
    got = []
    monkeypatch.setattr(human, "send_back", lambda con, tid, text, by: got.append((tid, text)))
    tid = _to_sign(tmpdb)
    bot.text("/menu")
    bot.tap("✍️ pro")
    bot.text("make it shorter", to=500)
    assert got == [(tid, "make it shorter")] and "draft" not in telegram._chat("42")
    bot.text("/menu")
    bot.text("Find a flight", to=500)   # the menu speaks of no task: a new one
    assert len(got) == 1


def test_an_old_done_runs_nothing(bot, tmpdb):
    tid = add(tmpdb, status="login")
    bot.text("/menu")
    bot.tap("pro")
    bot.tap("Done", stale=True)
    assert "too old" in bot.toast()["text"] and get(tmpdb, tid)["status"] == "login"


@pytest.mark.parametrize("typed", ["if (a && b < c) { x(); }\n" * 110, "&" * 4000, "word " * 800])
def test_a_long_refused_text_comes_back_in_valid_html(bot, typed):
    text = telegram._fit(telegram.retry({}, "goal", "", "no <b> here", typed)[0])
    assert text.count("<code>") == text.count("</code>") == 1 and not re.search(r"&(?!amp;|lt;|gt;)", text)
    assert len(re.sub(r"<[^>]*>", "", text).replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")) <= 4096
    long = telegram._fit("<b>x</b><blockquote>" + "&amp;" * 5000 + "</blockquote>")
    assert long.endswith("…</blockquote>") and not re.search(r"&(?!amp;)", long)


def test_a_written_yes_approves_the_text_just_read_only(bot, tmpdb):
    tid = _to_sign(tmpdb)
    bot.text("/menu")
    bot.tap("✍️ pro")   # the text is on the screen
    bot.tap("Change it")
    bot.text("yes, post it")
    assert get(tmpdb, tid)["signing"] == "sign"


@pytest.mark.parametrize("kw,said", [({"careful": True}, "yes, post it"), ({}, "perfect"), ({}, "yes, post it")])
def test_a_written_yes_shows_the_text_first_when_in_doubt(bot, tmpdb, monkeypatch, kw, said):
    monkeypatch.setattr(human, "send_back", lambda *a: pytest.fail("not an instruction"))
    tid = _to_sign(tmpdb, **kw)
    bot.text("/menu")
    bot.tap("✍️ pro")
    bot.tap("Change it")
    if not kw and said != "perfect":   # another text took its place since
        tmpdb.execute("update tasks set seal=replace(seal, 'abab', 'cdcd') where id=?", (tid,))
        tmpdb.commit()
    bot.text(said)
    assert get(tmpdb, tid)["signing"] == "" and "See you" in bot.last()[0]
