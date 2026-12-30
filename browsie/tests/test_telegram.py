"""The Telegram menu: the back-office's profiles and new-task form, driven by fake updates (no network)."""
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

        def text(self, s, chat=42, date=None):
            Bot.n += 1
            telegram.handle({"update_id": Bot.n, "message": {"message_id": Bot.n, "chat": {"id": chat}, "text": s,
                                                             "date": date or clock[0]}})
            return self.last()

        def tap(self, label, chat=42, stale=False):
            """Tap the button whose text contains `label` on the last menu shown."""
            kb = self.last()[1]
            btns = [b for row in kb for b in row if "callback_data" in b]
            b = next((b for b in btns if b["text"] == label), None) or next(b for b in btns if label in b["text"])
            Bot.n += 1
            telegram.handle({"update_id": Bot.n, "callback_query": {"id": f"c{Bot.n}", "data": b["callback_data"],
                                                                     "message": {"message_id": 500, "chat": {"id": chat}}}}, stale)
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


def test_menu_creates_a_profile_then_gives_it_a_task_launched_with_an_engine(bot, tmpdb, monkeypatch):
    for k, v in (("PROXY_HOST", "gw.example"), ("PROXY_USER", "u"), ("PROXY_PASS", "p")):
        monkeypatch.setenv(k, v)
    text, kb = bot.text("/menu")
    assert "Profiles: 0" in text
    bot.tap("New profile")
    assert "note" in bot.text("Pro")[0]   # lower-cased, then the note is asked
    text, _ = bot.text("my freelance accounts")
    assert "Profile created" in text and "<b>pro</b>" in text
    p = tmpdb.execute("select * from identities where name='pro'").fetchone()
    assert p["notes"] == "my freelance accounts" and p["desired"] == "running"
    bot.tap("New task")
    text, _ = bot.last()
    assert "Write what to do" in text
    text, kb = bot.text("Get the prices of Golf 6")
    assert "Profile: <b>pro</b>" in text and "Golf 6" in text and "Run with: Claude Sonnet 5.5" in text
    assert "▶️ Add and run (Sonnet 5.5)" in bot.labels() and "⚙️ Model: Claude Sonnet 5.5 · Claude Code" in bot.labels()   # T1: one button, not seven
    bot.tap("Sites")
    bot.text("leboncoin.fr, https://www.lacentrale.fr/x")
    assert "Undercover: Auto (default)\n" in bot.last()[0] and "Undercover: Never\n" in bot.tap("Undercover")[0]
    for shown in ("If blocked", "Auto", "Always"):   # one tap each: never, if blocked, auto, always, then back to the default
        text, _ = bot.tap("Undercover")
        assert f"Undercover: {shown}\n" in text
    bot.tap("Test, no notification")
    bot.tap("Model:")
    text, _ = bot.tap("Haiku")
    assert "Add and run (Haiku 5.5" in str(bot.labels())
    text, _ = bot.tap("Add and run")
    t = tmpdb.execute("select * from tasks order by id desc").fetchone()
    assert t["identity"] == "pro" and t["goal"] == "Get the prices of Golf 6" and t["egress"] == "proxy" and t["quiet"] == 1
    assert json.loads(t["sites"]) == ["leboncoin.fr", "lacentrale.fr"]
    assert t["launch"] == "demandee" and t["launch_engine"] == "haiku"
    assert f"Task #{t['id']} added" in text
    ev = tmpdb.execute("select message from events where task_id=? and kind='launch'", (t["id"],)).fetchone()[0]
    assert "Telegram" in ev
    # remembered for the next task: the profile and the engine; typed text alone starts it
    text, _ = bot.text("Read my messages")
    assert "Profile: <b>pro</b>" in text and "Add and run (Haiku 5.5" in str(bot.labels())


def test_an_ephemeral_task_has_no_profile_browser_option_and_waits_when_not_launched(bot, tmpdb):
    bot.text("/tache Find a flight Paris Lisbon")
    text, kb = bot.last()
    assert "On which profile" in text
    text, kb = bot.tap("Ephemeral")
    assert "Ephemeral (no profile)" in text and "profile's own browser" not in str(kb)
    bot.tap("Model:")
    text, _ = bot.tap("Don't run")
    assert "don't run" in text and "➕ Add task, don't run" in bot.labels()
    bot.tap("Add task, don't run")
    t = tmpdb.execute("select * from tasks order by id desc").fetchone()
    assert t["identity"] == "ephemere" and t["launch"] == "" and t["shared"] == 0 and t["quiet"] == 0


def test_refusals_are_shown_with_the_typed_text_and_nothing_is_created(bot, tmpdb):
    service._insert(tmpdb, "pro")
    tmpdb.commit()
    bot.text("/menu")
    bot.tap("New profile")
    text, _ = bot.text("Not Valid!")
    assert "Invalid name" in text and "<code>Not Valid!</code>" in text   # T3: the text comes back, the question stays
    text, _ = bot.text("pro")
    assert "already exists" in text and "Name of the new profile" in text
    bot.text("/tache do something")
    bot.tap("pro")
    bot.tap("In the profile's own browser")
    for _ in range(4):   # default → never → if blocked → auto → always
        bot.tap("Undercover")
    bot.tap("Add and run")
    assert bot.toast()["text"] and bot.toast()["show_alert"]
    assert tmpdb.execute("select count(*) from tasks").fetchone()[0] == 0


def test_a_refused_site_list_is_rephrased_and_keeps_the_text(bot, tmpdb):
    bot.text("/tache read my messages")
    bot.tap("Ephemeral")
    bot.tap("Sites")
    text, kb = bot.text("fiverr.com, nope")
    assert "“nope” is not a site" in text and "not a site:" not in text and "<code>fiverr.com, nope</code>" in text
    text, _ = bot.text("fiverr.com")   # the question stayed open: the corrected answer lands in the form
    assert "Allowed sites: fiverr.com" in text


def test_profile_card_actions_accounts_site_by_site(bot, tmpdb):
    service._insert(tmpdb, "pro")
    tmpdb.execute("update identities set observed='running', accounts='[\"fiverr.com\"]', sites='[\"fiverr.com\"]' where name='pro'")
    tmpdb.commit()
    bot.text("/profils")
    text, kb = bot.tap("pro")
    assert "✓ fiverr.com" in text
    bot.tap("🔕 fiverr.com")
    assert json.loads(tmpdb.execute("select watch from identities").fetchone()[0]) == ["fiverr.com"]
    for stored in ("home", "backup", "auto", ""):   # it has an account: Always is skipped
        bot.tap("Undercover")
        assert tmpdb.execute("select egress from identities").fetchone()[0] == stored
    text, _ = bot.tap("Accounts")
    assert "✖ fiverr.com" in bot.labels() and "+ Add" in bot.labels()   # T9: no retyping of the whole list
    bot.tap("+ Add")
    text, _ = bot.text("upwork.com, malt.fr")
    assert json.loads(tmpdb.execute("select accounts from identities").fetchone()[0]) == ["fiverr.com", "upwork.com", "malt.fr"]
    bot.tap("✖ fiverr.com")
    assert json.loads(tmpdb.execute("select accounts from identities").fetchone()[0]) == ["upwork.com", "malt.fr"]
    bot.tap("+ Add")
    text, _ = bot.text("not a site")
    assert "site" in text and "<code>not a site</code>" in text
    bot.tap("Cancel")
    assert "pro's accounts" in bot.last()[0]   # T5: back to the screen the question came from
    bot.tap("← Profile")
    bot.tap("Stop")
    assert tmpdb.execute("select desired from identities").fetchone()[0] == "stopped"
    bot.tap("Delete")
    assert "will be erased" in bot.last()[0]   # one choice: deleting a profile erases its logins
    assert [b["text"] for row in bot.last()[1] for b in row if "callback_data" in b] == ["Delete", "No, cancel"]
    bot.tap("Delete")
    r = tmpdb.execute("select desired, purge from identities").fetchone()
    assert (r["desired"], r["purge"]) == ("deleted", 1)


def test_a_refused_rename_keeps_the_text_and_cancel_returns_to_the_profile(bot, tmpdb):
    service._insert(tmpdb, "pro")
    tmpdb.execute("update identities set observed='stopped', desired='stopped' where name='pro'")
    tmpdb.commit()
    bot.text("/profils")
    bot.tap("pro")
    bot.tap("Rename")
    text, _ = bot.text("Pro 2")
    assert "invalid name" in text.lower() and "<code>Pro 2</code>" in text and "New name for the profile" in text
    text, _ = bot.tap("Cancel")
    assert text.startswith("<b>pro</b>")


def test_task_view_launches_with_the_remembered_engine_and_ignores_after_a_confirmation(bot, tmpdb):
    from browsie import remote
    service._insert(tmpdb, "pro")
    tmpdb.commit()
    tid = service.add_task(tmpdb, "pro", "prices on ebay", ["ebay.de"])
    bot.text("/taches")
    text, kb = bot.tap(f"#{tid}")
    assert "waiting" in text and "▶️ Run (Antigravity · Gemini 4 Carbon)" in bot.labels() and "Other model…" in bot.labels()
    assert sum("Run" in l for l in bot.labels()) == 1   # T1: one launch button
    assert "💬 Instruction" in bot.labels() and "⏱" in text and "updated " in text   # T8, T7
    bot.tap("Other model")
    assert any(l.startswith("Claude Haiku 5.5") and l.endswith("· Claude Code") for l in bot.labels())
    bot.tap("Haiku")
    t = tmpdb.execute("select launch, launch_engine from tasks").fetchone()
    assert (t["launch"], t["launch_engine"]) == ("demandee", "haiku")
    tmpdb.execute("update tasks set status='login', detail='login needed on https://signin.ebay.de/x', launch='finie' where id=?", (tid,))
    tmpdb.commit()
    text, kb = bot.tap("Refresh")
    urls = [b.get("url", "") for row in kb for b in row]
    assert any(f":{remote.REMOTE_PORT}/h/{tid}/" in u for u in urls)
    labels = bot.labels()
    assert labels[:3] == ["📱 Take over", "✅ Done", "Skip"]   # what waits for you comes first
    assert any(l.startswith("▶️ Resume (Haiku 5.5") for l in labels)   # the remembered engine
    text, _ = bot.tap("Skip")
    assert "Skip the “login needed” step" in text and "ebay.de" in text   # T4: Yes / No first
    assert tmpdb.execute("select status from tasks").fetchone()[0] == "login"
    bot.tap("No")
    assert tmpdb.execute("select status from tasks").fetchone()[0] == "login"
    bot.tap("Skip")
    bot.tap("Yes, skip")
    t = tmpdb.execute("select status, launch from tasks").fetchone()
    assert (t["status"], t["launch"]) == ("en_cours", "demandee")
    assert "ebay.de" in bot.toast()["text"]


def test_done_on_a_human_step_and_an_instruction(bot, tmpdb):
    service._insert(tmpdb, "pro")
    tmpdb.commit()
    tid = service.add_task(tmpdb, "pro", "post on x")
    tmpdb.execute("update tasks set status='2fa', detail='2FA code needed on https://x.com/login', launch='finie', launch_engine='haiku' where id=?", (tid,))
    tmpdb.commit()
    bot.text("/taches")
    bot.tap(f"#{tid}")
    bot.tap("Done")
    t = tmpdb.execute("select status, launch, detail from tasks").fetchone()
    assert (t["status"], t["launch"]) == ("en_cours", "demandee") and "2FA" in t["detail"]
    assert "Haiku" in bot.toast()["text"]
    bot.tap("Instruction")
    assert "Your instruction for task" in bot.last()[0]
    text, _ = bot.text("Add an emoji to the post")
    assert "Instruction sent" in text and "An instruction is waiting" in text
    assert tmpdb.execute("select followup from tasks").fetchone()[0] == "Add an emoji to the post"


def test_validate_a_result_and_a_final_click_with_a_confirmation(bot, tmpdb):
    from browsie import remote
    service._insert(tmpdb, "pro")
    tmpdb.commit()
    tid = service.add_task(tmpdb, "pro", "post on x")
    tmpdb.execute("update tasks set status='a_verifier', result='Posted.' where id=?", (tid,))
    tmpdb.commit()
    bot.text("/taches")
    bot.tap(f"#{tid}")
    assert "✅ Done" in bot.labels() and "▶️ Verify (Antigravity · Gemini 4 Carbon)" in bot.labels()
    text, _ = bot.tap("✅ Done")
    assert "Is the result of task" in text
    bot.tap("Yes, done")
    assert tmpdb.execute("select wish from tasks").fetchone()[0] == "termine"
    assert "Finishing" in bot.last()[0] and not any("Stop" in l for l in bot.labels())
    tmpdb.execute("update tasks set wish='', status='a_valider', detail='final click on https://x.com/compose', "
                  "final_click='Post all' where id=?", (tid,))
    tmpdb.commit()
    bot.tap("Refresh")
    assert "✅ Done" in bot.labels() and "Skip" in bot.labels()
    assert not any("posted" in b.lower() for b in bot.labels())
    text, _ = bot.tap("✅ Done")
    assert "Did you click “Post all”?" in text   # the confirmation names the site's own button
    bot.tap("Yes, done")
    assert tmpdb.execute("select wish from tasks").fetchone()[0] == "termine"


def test_send_back_on_a_waiting_task(bot, tmpdb):
    """« Hand back to the AI » on a human step: the typed text is an instruction and the task is running again."""
    service._insert(tmpdb, "pro")
    tmpdb.commit()
    tid = service.add_task(tmpdb, "pro", "vinted listing")
    tmpdb.execute("update tasks set status='a_valider', detail='listing ready' where id=?", (tid,))
    tmpdb.commit()
    bot.text("/taches")
    bot.tap(f"#{tid}")
    assert f"💬 {human.SEND_BACK}" in bot.labels() and "💬 Instruction" not in bot.labels()
    text, _ = bot.tap(human.SEND_BACK)
    assert "what is left to do" in text
    bot.text("set the condition to New")
    t = tmpdb.execute("select status, followup, launch from tasks where id=?", (tid,)).fetchone()
    assert tuple(t) == ("en_cours", "set the condition to New", "demandee")
    assert bot.last()[0].startswith("✅")


def test_task_view_stops_and_deletes_with_a_confirmation_and_goes_back_to_its_list(bot, tmpdb):
    service._insert(tmpdb, "pro")
    tmpdb.commit()
    tid = service.add_task(tmpdb, "pro", "prices on ebay", ["ebay.de"])
    bot.text("/profils")
    bot.tap("pro")
    bot.tap("Tasks")
    bot.tap(f"#{tid}")
    assert "Delete" not in str(bot.last()[1]) and "← List" in bot.labels()   # only an ended task is deleted
    text, kb = bot.tap("Stop")
    assert "Stop task" in text and tmpdb.execute("select wish from tasks").fetchone()[0] == ""   # T4
    bot.tap("No")
    text, kb = bot.tap("Stop")
    text, kb = bot.tap("Yes, stop")
    assert tmpdb.execute("select wish from tasks").fetchone()[0] == "stop" and "Stopping" in text
    tmpdb.execute("update tasks set wish='', status='annulee'")
    tmpdb.commit()
    text, kb = bot.tap("Refresh")
    assert "Stop" not in str(kb)
    text, _ = bot.tap("Delete")
    assert "for good" in str(bot.last()[1]) and tmpdb.execute("select wish from tasks").fetchone()[0] == ""
    bot.tap("Yes, delete")
    assert tmpdb.execute("select wish from tasks").fetchone()[0] == "delete"
    assert "pro's tasks" in bot.last()[0]   # T5: the list it came from
    bot.tap("← Profile")
    assert bot.last()[0].startswith("<b>pro</b>")


def test_a_stop_on_an_ended_task_is_refused_in_english(bot, tmpdb):
    service._insert(tmpdb, "pro")
    tmpdb.commit()
    tid = service.add_task(tmpdb, "pro", "x")
    bot.text("/taches")
    bot.tap(f"#{tid}")
    tmpdb.execute("update tasks set status='termine' where id=?", (tid,))
    tmpdb.commit()
    telegram.handle({"update_id": 77, "callback_query": {"id": "z", "data": telegram._cb("tSx", tid),
                                                         "message": {"message_id": 500, "chat": {"id": 42}}}})
    assert bot.toast()["text"] == f"Task #{tid} is already done" and bot.toast()["show_alert"]
    # the raw stored statuses a service message quotes are spelled out as the page says them
    assert telegram.fr("task #3 a_verifier: someone is driving it") == "task #3 result to check: someone is driving it"
    assert telegram.fr("nothing to skip (en_attente)") == "nothing to skip (waiting)"
    assert telegram.fr("task #3 login: create a new task") == "task #3 login needed: create a new task"
    assert telegram.fr("the login page is open (login)") == "the login page is open (login needed)"   # an ordinary word stays


def test_a_cut_result_ends_with_dots_and_the_whole_one_comes_in_messages(bot, tmpdb):
    service._insert(tmpdb, "pro")
    tmpdb.commit()
    tid = service.add_task(tmpdb, "pro", "read")
    result = "\n".join(f"line {i} " + "x" * 80 for i in range(120))   # ~10 000 characters
    tmpdb.execute("update tasks set status='termine', result=? where id=?", (result, tid))
    tmpdb.commit()
    bot.text("/taches")
    text, _ = bot.tap(f"#{tid}")
    assert text.count("line ") < 120 and "…" in text and "📄 Full result" in bot.labels()   # T2
    before = len(bot.sent_all)
    bot.tap("Full result")
    msgs = [b for m, b in bot.sent_all[before:] if m == "sendMessage" and "reply_markup" not in b]
    assert len(msgs) == 3 and all(len(b["text"]) <= 4096 for b in msgs) and "".join(b["text"] for b in msgs).count("line ") == 120
    assert "3 messages" in bot.toast()["text"]
    sh = telegram._shared()
    assert sh.execute("select count(*) from telegram_msgs where chat_id='42'").fetchone()[0] >= 1   # /clear knows them
    sh.close()


def test_home_and_task_show_freshness_and_pc_health(bot, tmpdb):
    text, _ = bot.text("/menu")
    assert "updated " in text and "PC never seen" in text   # T7
    bot.beat()
    text, _ = bot.tap("Profiles")
    assert "PC OK" in text
    bot.beat(age=1500)
    text, _ = bot.tap("← Menu")
    assert "PC silent for 25 min" in text and "nothing will start" in text


def test_an_old_tap_never_runs_a_destructive_action(bot, tmpdb):
    service._insert(tmpdb, "pro")
    tmpdb.commit()
    tid = service.add_task(tmpdb, "pro", "x")
    bot.text("/taches")
    bot.tap(f"#{tid}")
    bot.tap("Stop")
    bot.tap("Yes, stop", stale=True)
    assert "too old" in bot.toast()["text"] and tmpdb.execute("select wish from tasks").fetchone()[0] == ""
    bot.tap("Yes, stop")
    assert tmpdb.execute("select wish from tasks").fetchone()[0] == "stop"
    # a typed text has a date: too old, it is shown back, not acted on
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


def test_paused_sites_can_be_released_with_a_confirmation(bot, tmpdb):
    service.start_cooldown(tmpdb, "https://www.ebay.de/x", "captcha", 30)
    text, _ = bot.text("/menu")
    assert "1 site paused" in text and "⏸ Paused sites (1)" in bot.labels()
    text, _ = bot.tap("Paused sites")
    assert "ebay.de · 29 min left" in text or "ebay.de · 30 min left" in text
    bot.tap("Lift pause: ebay.de")
    assert "Lift the pause on ebay.de?" in bot.last()[0]
    bot.tap("No")
    assert "<b>Paused sites</b>" in bot.last()[0] and service.cooldown_left(tmpdb, "https://ebay.de/")[0] > 0
    bot.tap("Lift pause: ebay.de")
    text, _ = bot.tap("Yes, lift the pause")
    assert service.cooldown_left(tmpdb, "https://ebay.de/")[0] == 0 and "Pause lifted" in bot.toast()["text"]
    assert "Paused sites" not in str(bot.labels())


def test_a_blocked_task_offers_to_lift_its_site_pause(bot, tmpdb):
    service._insert(tmpdb, "pro")
    tmpdb.commit()
    tid = service.add_task(tmpdb, "pro", "x")
    tmpdb.execute("update tasks set status='bloque', detail='site blocked on https://www.ebay.de/x' where id=?", (tid,))
    tmpdb.commit()
    service.start_cooldown(tmpdb, "https://www.ebay.de/x", "captcha", 30)
    bot.text("/taches")
    bot.tap(f"#{tid}")
    assert "Lift pause: ebay.de" in bot.labels() and "Skip" in bot.labels() and "✅ Done" in bot.labels()
    bot.tap("Lift pause")
    bot.tap("No")
    assert f"<b>Task #{tid}</b>" in bot.last()[0]   # back to the task, not the paused list


def test_waiting_list_has_take_over_in_one_tap(bot, tmpdb):
    from browsie import remote
    service._insert(tmpdb, "pro")
    tmpdb.commit()
    tid = service.add_task(tmpdb, "pro", "x")
    tmpdb.execute("update tasks set status='captcha' where id=?", (tid,))
    tmpdb.commit()
    bot.text("/menu")
    text, kb = bot.tap("Needs you")
    row = next(r for r in kb if f"#{tid}" in r[0]["text"])
    assert row[1]["text"] == "📱 Take over" and f":{remote.REMOTE_PORT}/h/{tid}/" in row[1]["url"]   # T5


def test_deleted_profiles_are_in_no_picker_or_count(bot, tmpdb):
    service._insert(tmpdb, "pro")
    service._insert(tmpdb, "old")
    tmpdb.commit()
    service.delete_profile(tmpdb, "old")
    text, _ = bot.text("/menu")
    assert "Profiles: 1" in text
    bot.tap("New task")
    assert "old" not in str(bot.labels()) and "pro" in bot.labels()   # T9


def test_long_profile_names_travel_as_a_short_ref(bot, tmpdb):
    name = "un-profil-au-nom-tres-long-2026"
    service._insert(tmpdb, name)
    tmpdb.execute("update identities set accounts=?, sites=? where name=?",
                  (json.dumps([f"site{i}.com" for i in range(12)]), json.dumps([f"site{i}.com" for i in range(12)]), name))
    tmpdb.commit()
    bot.text("/profils")
    text, kb = bot.tap(name)
    assert text.startswith(f"<b>{name}</b>") and sum("🔕" in l for l in bot.labels()) == 12   # T10: every bell fits
    bot.tap("🔕 site11.com")
    assert json.loads(tmpdb.execute("select watch from identities").fetchone()[0]) == ["site11.com"]
    bot.tap("Tasks")
    assert f"{name}'s tasks" in bot.last()[0]
    bot.tap("← Profile")
    bot.tap("Accounts")
    bot.tap("✖ site3.com")
    assert "site3.com" not in json.loads(tmpdb.execute("select accounts from identities").fetchone()[0])
    assert telegram._ref("pro") == "pro" and telegram._ref(name).startswith("~")


def test_strangers_and_stale_buttons(bot, tmpdb):
    with pytest.raises(StopIteration):   # nothing sent to a stranger
        bot.text("/menu", chat=666)
    bot.text("/menu")
    telegram.handle({"update_id": 99, "callback_query": {"id": "z", "data": telegram._cb("p", "gone"),
                                                         "message": {"message_id": 500, "chat": {"id": 42}}}})
    assert "not found" in bot.toast()["text"]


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


def test_callback_data_never_exceeds_telegram_limit():
    with pytest.raises(ValueError):
        telegram._cb("tl", "@" + "x" * 60, 0)
    assert len(telegram._cb("pdx", "a" * 32).encode()) <= 64
    assert len(telegram._cb("pw", telegram._ref("a" * 32), 39, telegram._key("x")).encode()) <= 64


def methods(sent):
    import collections
    return collections.Counter(m for m, _ in sent)


def test_one_pinned_menu_edited_in_place_and_a_typed_menu_brings_it_back_down(bot, tmpdb, monkeypatch):
    sent = []
    real = telegram._api
    monkeypatch.setattr(telegram, "_api", lambda m, b, timeout=10: sent.append((m, b)) or real(m, b, timeout))
    bot.text("/menu")
    bot.tap("New profile")
    bot.text("pro")
    bot.text("Skip")
    c = methods(sent)
    assert c["sendMessage"] == 1 and c["pinChatMessage"] == 1          # one menu, pinned once
    assert c["editMessageText"] == 3 and c["deleteMessage"] == 3       # every answer drawn on it, every typed text gone
    bot.text("/menu")                                                  # T9: asked by name, the menu moves to the bottom
    c = methods(sent)
    assert c["sendMessage"] == 2 and c["pinChatMessage"] == 2 and c["deleteMessage"] == 5   # the text and the old menu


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


def test_the_menu_follows_the_db(bot, tmpdb, monkeypatch):
    bot.text("/menu")
    assert "Tasks: 0 running" in bot.last()[0]
    sent = []
    real = telegram._api
    monkeypatch.setattr(telegram, "_api", lambda m, b, timeout=10: sent.append((m, b)) or real(m, b, timeout))
    telegram.refresh()
    assert sent == []                                                  # nothing changed: no edit
    service._insert(tmpdb, "pro")
    tmpdb.commit()
    tid = service.add_task(tmpdb, "pro", "x")
    tmpdb.execute("update tasks set status='captcha' where id=?", (tid,))
    tmpdb.commit()
    telegram.refresh()
    assert [m for m, _ in sent] == ["editMessageText"] and "1 waiting for you" in sent[0][1]["text"]
    bot.tap("New profile")                                             # a question: never redrawn under the thumb
    sent.clear()
    telegram.refresh()
    assert sent == []
    bot.tap("Cancel")
    bot.tap("Tasks")
    bot.tap(f"#{tid}")
    bot.tap("Stop")                                                    # a confirmation neither
    sent.clear()
    tmpdb.execute("update tasks set status='en_cours' where id=?", (tid,))
    tmpdb.commit()
    telegram.refresh()
    assert sent == []


def test_cancel_returns_to_the_screen_the_question_came_from(bot, tmpdb):
    service._insert(tmpdb, "pro")
    tmpdb.commit()
    tid = service.add_task(tmpdb, "pro", "x")
    bot.text("/taches")
    bot.tap(f"#{tid}")
    bot.tap("Instruction")
    text, _ = bot.tap("Cancel")
    assert text.startswith(f"<b>Task #{tid}</b>")   # T5
    bot.text("/profils")
    bot.tap("pro")
    bot.tap("New task")
    bot.text("do something")
    text, _ = bot.tap("Goal")
    text, _ = bot.tap("Cancel")
    assert "New task" in text and "do something" in text               # a question of the form: back to the form
    text, _ = bot.tap("Cancel")
    assert text.startswith("<b>pro</b>")                               # the form: back to the profile


def test_a_stale_bell_or_profile_button_does_nothing(bot, tmpdb):
    service._insert(tmpdb, "pro")
    tmpdb.execute("update identities set accounts='[\"a.com\", \"b.com\"]' where name='pro'")
    tmpdb.commit()
    bot.text("/profils")
    bot.tap("pro")
    tmpdb.execute("update identities set accounts='[\"b.com\"]' where name='pro'")
    tmpdb.commit()
    telegram.handle({"update_id": 1, "callback_query": {"id": "z", "data": telegram._cb("pw", "pro", 0, telegram._key("a.com")),
                                                        "message": {"message_id": 500, "chat": {"id": 42}}}})
    assert "changed" in bot.toast()["text"] and tmpdb.execute("select watch from identities").fetchone()[0] == "[]"
    service.delete_profile(tmpdb, "pro")
    telegram.handle({"update_id": 2, "callback_query": {"id": "y", "data": telegram._cb("ps", "pro"),
                                                        "message": {"message_id": 500, "chat": {"id": 42}}}})
    assert tmpdb.execute("select desired from identities").fetchone()[0] == "deleted"


def test_a_long_goal_is_kept_whole(bot, tmpdb):
    text, _ = bot.text("x" * 5000)
    assert "New task" in text and telegram._chat("42")["draft"]["goal"] == "x" * 5000


def test_typed_answer_goes_to_the_instance_that_asked(bot, monkeypatch):
    monkeypatch.setattr(telegram, "INSTANCE", "my-project")
    bot.text("/menu")
    bot.tap("New profile")
    monkeypatch.setattr(telegram, "INSTANCE", "browsie")
    assert telegram._target({"message": {"chat": {"id": 42}, "text": "pro"}}) == "my-project"


def test_notification_ignore_asks_then_keeps_a_line_and_the_task_link(bot, tmpdb):
    service._insert(tmpdb, "pro")
    tmpdb.commit()
    tid = service.add_task(tmpdb, "pro", "prices on ebay")
    tmpdb.execute("update tasks set status='login', detail='login needed on https://signin.ebay.de/x', launch='finie' where id=?", (tid,))
    tmpdb.commit()
    notif = {"message_id": 77, "chat": {"id": 42}, "text": f"Task #{tid} (pro): login needed\nprices on ebay"}
    telegram.handle({"update_id": 1, "callback_query": {"id": "a", "data": f"ign|{telegram.INSTANCE}|{tid}", "message": notif}})
    assert tmpdb.execute("select status from tasks").fetchone()[0] == "login"   # T4: asked first
    m, b = next((m, b) for m, b in reversed(bot.sent_all) if m == "editMessageReplyMarkup")
    row = b["reply_markup"]["inline_keyboard"][0]
    assert [x["text"] for x in row] == ["Yes, skip this step", "No"] and b["message_id"] == 77
    telegram.handle({"update_id": 2, "callback_query": {"id": "b", "data": row[1]["callback_data"], "message": notif}})
    m, b = next((m, b) for m, b in reversed(bot.sent_all) if m == "editMessageReplyMarkup")
    assert [x["text"] for x in b["reply_markup"]["inline_keyboard"][0]] == ["Open to log in", "Skip"]   # « No »: as before
    telegram.handle({"update_id": 3, "callback_query": {"id": "c", "data": row[0]["callback_data"], "message": notif}, "stale": True})
    assert tmpdb.execute("select status from tasks").fetchone()[0] == "login" and "too old" in bot.toast()["text"].lower()
    telegram.handle({"update_id": 4, "callback_query": {"id": "d", "data": row[0]["callback_data"], "message": notif}})
    assert tmpdb.execute("select status from tasks").fetchone()[0] == "en_cours"
    m, b = next((m, b) for m, b in reversed(bot.sent_all) if m == "editMessageText")
    assert b["message_id"] == 77 and "Skipped from the phone" in b["text"] and "login needed" in b["text"]
    row = b["reply_markup"]["inline_keyboard"][0]
    assert row[0]["text"] == "Open task" and row[0]["url"] == f"http://pc.ts.net:{telegram.BACKOFFICE_PORT}/#tasks/{tid}"
    for m, body in bot.sent_all:   # the question, its answers, the line written on the notification: all English
        said = seen(body.get("text", "")) + seen("", body.get("reply_markup", {}).get("inline_keyboard", []))
        assert not FRENCH.search(said), (m, said)


def test_an_unexpected_error_and_the_full_result_header_are_english(bot, tmpdb, monkeypatch):
    service._insert(tmpdb, "pro")
    tmpdb.commit()
    tid = service.add_task(tmpdb, "pro", "read")
    tmpdb.execute("update tasks set status='termine', result=? where id=?", ("x" * 5000, tid))
    tmpdb.commit()
    bot.text("/taches")
    bot.tap(f"#{tid}")
    before = len(bot.sent_all)
    bot.tap("Full result")
    header = next(b["text"] for m, b in bot.sent_all[before:] if m == "sendMessage" and "reply_markup" not in b)
    assert header.startswith(f"Task #{tid} · full result") and not FRENCH.search(header)
    monkeypatch.setattr(telegram, "on_tap", lambda *a: 1 / 0)   # a bug in the bot: the phone is told, in English
    bot.tap("Refresh")
    assert bot.toast()["text"].startswith("Error") and bot.toast()["show_alert"] and not FRENCH.search(bot.toast()["text"])


def test_human_refusals_reach_the_phone_in_english(tmpdb):
    service._insert(tmpdb, "pro")
    tmpdb.commit()
    tid = service.add_task(tmpdb, "pro", "x")
    line = telegram.ignore(tmpdb, tid)
    assert line.startswith(f"Task #{tid}") and line.endswith("(waiting).")   # capitalised, closed, the status as the page says it
    with pytest.raises(service.Refused, match="waiting"):
        human.finish(tmpdb, tid, "Telegram")


def test_lists_have_the_pages_tabs_and_hide_test_tasks(bot, tmpdb):
    """Mirror of the page's tabs (« Needs you » counts a_verifier) and its « Hide tests » switch."""
    service._insert(tmpdb, "pro")
    tmpdb.commit()
    a = service.add_task(tmpdb, "pro", "to check")
    b = service.add_task(tmpdb, "pro", "a test", quiet=True)
    tmpdb.execute("update tasks set status='a_verifier' where id=?", (a,))
    tmpdb.execute("update tasks set status='termine' where id=?", (b,))
    tmpdb.commit()
    bot.text("/menu")
    assert "✋ Needs you (1)" in bot.labels()
    text, kb = bot.tap("Needs you (1)")
    assert any(f"#{a}" in b["text"] for row in kb for b in row)
    text, kb = bot.tap("All")
    assert "1 test hidden" in text and not any(f"#{b}" in x["text"] for row in kb for x in row)
    text, kb = bot.tap("Show tests")
    assert any(f"#{b}" in x["text"] for row in kb for x in row) and "🧪 Hide tests" in bot.labels()


def test_hide_tests_never_hides_a_quiet_task_that_is_waiting(bot, tmpdb):
    service._insert(tmpdb, "pro")
    tmpdb.commit()
    a = service.add_task(tmpdb, "pro", "quiet but stuck", quiet=True)
    tmpdb.execute("update tasks set status='captcha' where id=?", (a,))
    tmpdb.commit()
    bot.text("/menu")
    assert "✋ Needs you (1)" in bot.labels()


def test_orphan_task_and_decision_before_launch(bot, tmpdb, monkeypatch):
    from browsie import decision
    monkeypatch.setattr(decision, "available", lambda: {"jev": {"label": "Jev (TypeSafe)"}})
    service._insert(tmpdb, "pro")
    tmpdb.commit()
    tid = service.add_task(tmpdb, "pro", "x")
    tmpdb.execute("update tasks set status='en_cours', updated_at=? where id=?", (time.time() - 3600, tid))
    tmpdb.commit()
    bot.text("/taches")
    text, _ = bot.tap(f"#{tid}")
    assert "Nobody is driving" in text and any(l.startswith("▶️ Resume") for l in bot.labels())
    text, _ = bot.tap("Other model")
    assert "Clicks picked by: <b>Default: Jev (TypeSafe)</b>" in text
    bot.tap("Who picks the clicks")
    assert "Other OpenRouter model" in " ".join(bot.labels())
    stored = lambda: tmpdb.execute("select decision_engine from tasks where id=?", (tid,)).fetchone()[0]
    bot.tap("Jev (TypeSafe)")
    assert stored() == "jev"
    bot.tap("Who picks the clicks")
    bot.tap("Default: ")
    assert stored() == ""


def test_new_task_can_be_planned_and_managed(bot, tmpdb):
    """« When » of the page's form: a schedule; then Run now, Pause, Delete (confirmed)."""
    service._insert(tmpdb, "pro")
    tmpdb.commit()
    bot.text("/tache check the prices")
    bot.tap("pro")
    bot.tap("When")
    text, _ = bot.tap("Monday to Friday at 9:00")
    assert "When: <b>" in text and "🗓 Schedule" in bot.labels()
    text, _ = bot.tap("Schedule")
    sid, cron, goal = tmpdb.execute("select id, cron, goal from schedules").fetchone()
    assert cron == "0 9 * * 1-5" and goal == "check the prices" and not tmpdb.execute("select 1 from tasks").fetchone()
    assert f"Schedule #{sid}" in text
    bot.tap("Pause")
    assert tmpdb.execute("select enabled from schedules").fetchone()[0] == 0
    bot.tap("Resume")
    bot.tap("Run now")
    assert tmpdb.execute("select enabled, next_run from schedules").fetchone()[1] < time.time()
    text, _ = bot.tap("Delete")
    assert "Tasks already created stay" in text
    bot.tap("Yes, delete")
    assert not tmpdb.execute("select 1 from schedules").fetchone()


def test_a_date_is_typed_in_english_or_in_french():
    import datetime as dt
    now = dt.datetime(2026, 10, 16, 14, 0).timestamp()   # a Friday
    at = lambda s: dt.datetime.fromtimestamp(telegram.parse_when(s, now)).strftime("%d/%m/%Y %H:%M")
    # what the prompt shows
    assert at("18/10 9:00") == "18/10/2026 09:00" and at("18/10/2026 09:30") == "18/10/2026 09:30"
    assert at("tomorrow 14:00") == "17/10/2026 14:00" and at("tomorrow at 9:30") == "17/10/2026 09:30"
    assert at("monday 8:30") == "19/10/2026 08:30" and at("Saturday 8:30") == "17/10/2026 08:30"   # « saturday » is not cut by « at »
    assert at("friday 9:00") == "23/10/2026 09:00" and at("friday 18:00") == "16/10/2026 18:00"    # today if the time is still ahead
    assert at("today 18:00") == "16/10/2026 18:00" and at("9:30") == "17/10/2026 09:30" and at("18:00") == "16/10/2026 18:00"
    assert at("9am") == "17/10/2026 09:00" and at("6:15 pm") == "16/10/2026 18:15" and at("tomorrow 12am") == "17/10/2026 00:00"
    # the old French forms keep working
    assert at("18/10 9h") == "18/10/2026 09:00" and at("demain 14h30") == "17/10/2026 14:30" and at("demain à 8h") == "17/10/2026 08:00"
    assert at("9h") == "17/10/2026 09:00" and at("18h") == "16/10/2026 18:00" and at("01/02/27 08:15") == "01/02/2027 08:15"
    assert at("lundi 8h30") == "19/10/2026 08:30" and at("aujourd'hui 18h") == "16/10/2026 18:00"
    for bad in ("yesterday 9:00", "hier", "15/10 9:00", "15/10 9h", "31/02 9h", "9", "tomorrow", "today 9:00", "13pm", "25:00"):
        with pytest.raises(service.Refused):
            telegram.parse_when(bad, now)
    with pytest.raises(service.Refused, match="tomorrow 14:00"):   # the refusal tells the English forms
        telegram.parse_when("sometime", now)


def test_profile_declares_and_reconnects_an_account(bot, tmpdb, monkeypatch):
    service._insert(tmpdb, "pro")
    tmpdb.execute("update identities set observed='running', accounts='[\"fiverr.com\"]' where name='pro'")
    tmpdb.commit()
    real = service.list_profiles
    def fake(con):
        out = real(con)
        for p in out:
            if p["name"] == "pro":
                p["account_status"] = [{"site": "fiverr.com", "state": "lost"}, {"site": "malt.fr", "state": "extra"}]
        return out
    monkeypatch.setattr(service, "list_profiles", fake)
    bot.text("/profils")
    bot.tap("pro")
    assert "+ Add malt.fr" in bot.labels() and "🔑 Log back in: fiverr.com" in bot.labels()
    bot.tap("Add malt.fr")
    assert json.loads(tmpdb.execute("select accounts from identities where name='pro'").fetchone()[0]) == ["fiverr.com", "malt.fr"]
    text, _ = bot.tap("Log back in: fiverr.com")
    t = tmpdb.execute("select id, status, goal from tasks").fetchone()
    assert t["status"] == "login" and "fiverr.com" in t["goal"] and f"Task #{t['id']}" in text


def test_any_catalog_model_and_the_consigne_model(bot, tmpdb, monkeypatch):
    """The page's « Other OpenRouter model… »: a search, a tap, the task launched with it; an instruction's own model."""
    from browsie import launcher
    monkeypatch.setattr(launcher, "openrouter_models", lambda refresh=False: {
        "google/gemini-4-argon": {"label": "Google: Gemini 4 Argon"}, "z-ai/glm-5": {"label": "Z.ai: GLM 5"}})
    monkeypatch.setattr(launcher, "opencode_models", lambda refresh=False: {})
    service._insert(tmpdb, "pro")
    tmpdb.commit()
    tid = service.add_task(tmpdb, "pro", "x")
    bot.text("/taches")
    bot.tap(f"#{tid}")
    bot.tap("Other model")
    assert "DeepSeek V4.1 Flash (OpenRouter) · opencode" in bot.labels() and "🔎 Other OpenRouter model…" in bot.labels()
    assert not any("Other Opencode model" in l for l in bot.labels())   # an empty catalog offers no search
    text, _ = bot.tap("Other OpenRouter model")
    assert "Type part of the model name" in text
    text, _ = bot.text("gemini")
    assert "1 found" in text
    bot.tap("Gemini 4 Argon")
    t = tmpdb.execute("select launch, launch_engine from tasks where id=?", (tid,)).fetchone()
    assert tuple(t) == ("demandee", "openrouter/google/gemini-4-argon")
    tmpdb.execute("update tasks set launch='finie' where id=?", (tid,))
    tmpdb.commit()
    bot.tap("Refresh")
    text, _ = bot.tap("Instruction")
    assert "With: <b>Google: Gemini 4 Argon (OpenRouter) · opencode</b>" in text
    bot.tap("Change model")
    bot.tap("Haiku")
    bot.text("add the price")
    ev = tmpdb.execute("select message from events where task_id=? and kind='consigne'", (tid,)).fetchone()[0]
    assert "Claude Haiku" in ev and "add the price" in ev


def test_markdown_links_of_a_result_are_clickable(bot, tmpdb):
    # task 241: products named in the result must open from the phone, not show as raw [name](url)
    service._insert(tmpdb, "pro")
    tmpdb.commit()
    tid = service.add_task(tmpdb, "pro", "read")
    result = "- [Baignoire L](https://ex.fr/p?a=1&b=2) : 3 < 4 €\n" + "\n".join("x" * 80 for _ in range(60))
    tmpdb.execute("update tasks set status='termine', result=? where id=?", (result, tid))
    tmpdb.commit()
    bot.text("/taches")
    text, _ = bot.tap(f"#{tid}")
    assert '<a href="https://ex.fr/p?a=1&amp;b=2">Baignoire L</a> : 3 &lt; 4 €' in text
    before = len(bot.sent_all)
    bot.tap("Full result")
    first = [b for m, b in bot.sent_all[before:] if m == "sendMessage" and "reply_markup" not in b][0]
    assert first["parse_mode"] == "HTML" and '<a href="https://ex.fr/p?a=1&amp;b=2">Baignoire L</a>' in first["text"]


# ---- the phone speaks English: typed words in both languages, and nothing French on any screen ----------------

def test_typed_words_work_in_english_and_in_french(bot, tmpdb):
    service._insert(tmpdb, "pro")
    tmpdb.commit()
    for word in ("none", "None", "nothing", "no limit", "aucun", "Aucune", "rien", "-"):   # « no site limit »
        bot.text("/tache read my messages")
        bot.tap("pro")
        bot.tap("Sites")
        bot.text("fiverr.com")
        assert "Allowed sites: fiverr.com" in bot.last()[0]
        bot.tap("Sites")
        text, _ = bot.text(word)
        assert "Allowed sites: no limit" in text, word
    for i, word in enumerate(("Skip", "skip", "Passer", "passer")):   # the profile's note, left empty
        bot.text("/menu")
        bot.tap("New profile")
        bot.text(f"p{i}")
        text, _ = bot.text(word)
        assert "Profile created" in text
        assert tmpdb.execute("select notes from identities where name=?", (f"p{i}",)).fetchone()[0] == ""
    bot.text("/menu")
    bot.tap("New profile")
    bot.text("p9")
    bot.tap("Skip")   # the button of that question, not only the typed word
    assert "Profile created" in bot.toast()["text"] and tmpdb.execute("select notes from identities where name='p9'").fetchone()[0] == ""


def test_slash_commands_keep_their_names_with_english_descriptions_and_aliases(bot, tmpdb):
    assert [c["command"] for c in telegram.COMMANDS] == ["menu", "tache", "taches", "profils", "clear"]   # the names are unchanged
    for c in telegram.COMMANDS:
        assert re.fullmatch(r"[\x20-\x7e]{3,256}", c["description"]), c   # plain English, within Telegram's limits
    service._insert(tmpdb, "pro")
    tmpdb.commit()
    for cmd, head in (("/taches", "<b>Tasks</b>"), ("/tasks", "<b>Tasks</b>"), ("/profils", "<b>Profiles</b>"),
                      ("/profiles", "<b>Profiles</b>"), ("/menu", "<b>")):
        assert bot.text(cmd)[0].startswith(head), cmd
    for cmd in ("/tache", "/task", "/new", "/nouvelle"):
        text, _ = bot.text(f"{cmd} find a flight")
        assert "On which profile" in text and telegram._chat("42")["draft"]["goal"] == "find a flight", cmd
    assert "Open tasks" not in bot.text("/start")[0] and bot.last()[0].startswith("<b>")   # anything else: the menu


def test_durations_dates_and_counts_are_english():
    assert [telegram._dur(s) for s in (5, 59, 60, 3599, 3600, 7500, 86399, 86400, 3 * 86400 + 4 * 3600 + 120)] == \
        ["5 s", "59 s", "1 min", "59 min", "1 h 00", "2 h 05", "23 h 59", "1 d 0 h", "3 d 4 h"]
    assert [telegram._n(n, "task") for n in (0, 1, 2)] == ["0 tasks", "1 task", "2 tasks"]
    assert telegram._n(1, "copy", "copies") == "1 copy" and telegram._n(3, "copy", "copies") == "3 copies"
    import datetime as dt
    ts = dt.datetime(2026, 11, 21, 9, 5).timestamp()
    assert telegram._stamp(ts) == "Sat 21 Nov 09:05"   # month names that no machine locale can change
    assert telegram.task_url(12).endswith("/#tasks/12")   # the English address; the page still opens #taches/12


FRENCH = re.compile(r"[éèêëàâçùûôîïœ«»]|\b(le|la|les|des|une|pour|avec|dans|sur|aucun|aucune|tâche|tâches|tache|réglages|annuler|"
                    r"profil|profils|ignorer|lancer|arrêter|supprimer|erreur|oui|non|maj|jamais|rien|comptes?|résultat|ouvrir|"
                    r"reprendre|nouvelle|nouveau|demandé|terminé|échec|planifier|planifiées|consigne|moteur|modèle|essais?|"
                    r"attend|connexion|requise|valider|vérifier|éphémère|ephemere|actualiser|retour|sortie|niveau|quand|"
                    r"ajouter|choisis|clics)\b", re.I)


def seen(text, kb=None):
    """Everything a person reads on a screen: its text without the tags, and each button's label."""
    return re.sub(r"<[^>]+>", "", text) + "\n" + "\n".join(b["text"] for row in (kb or []) for b in row)


def test_every_screen_the_phone_shows_is_english(bot, tmpdb, monkeypatch):
    """Renders the menu, every list, card, form, question and confirmation for sample tasks (English goals), and reads
    their text and buttons for a French accent or word. What other modules write (the page's sentences, schedule
    descriptions, the orchestrator's plan) is replaced by neutral English here: their own tests check it."""
    from browsie import orchestrator, remote, schedule
    eng = {"sonnet": {"label": "Claude Sonnet 5.5", "harness": "claude"}, "haiku": {"label": "Claude Haiku 5.5", "harness": "claude"}}
    monkeypatch.setattr(telegram, "_engines", lambda: eng)
    monkeypatch.setattr(telegram, "_decisions", lambda: {"jev": {"label": "Jev"}, "local": {"label": "Local model"}})
    monkeypatch.setattr(remote, "actions", lambda t: {"done": "Done", "confirm": "Did you make the last click?",
                                                      "skip_confirm": "You will not make this click.", "skip": True, "back": True})
    monkeypatch.setattr(schedule, "describe", lambda expr: "Monday to Friday at 9:00")
    monkeypatch.setattr(human, "SEND_BACK", "Hand back to the AI")
    real = service.list_profiles

    def fake(con):
        out = real(con)
        for p in out:
            if p["name"] == "pro":
                p["account_status"] = [{"site": "fiverr.com", "state": "ok", "watch": True}, {"site": "malt.fr", "state": "lost"},
                                       {"site": "a.com", "state": "extra"}, {"site": "b.com", "state": "unchecked"}]
        return out
    monkeypatch.setattr(service, "list_profiles", fake)
    for name, obs, des in (("pro", "running", "running"), ("old", "stopped", "stopped"), ("nap", "running", "sleeping"),
                           ("new", "starting", "running")):
        service._insert(tmpdb, name)
        tmpdb.execute("update identities set observed=?, desired=?, accounts='[\"fiverr.com\", \"malt.fr\"]' where name=?", (obs, des, name))
    tmpdb.commit()
    shots = {}
    ids = {}
    for status, detail in (("en_attente", ""), ("en_cours", "reading page 2"), ("login", "login needed on https://signin.ebay.de/x"),
                           ("captcha", "captcha on https://www.ebay.de/x"), ("2fa", "2FA code needed on https://x.com/login"),
                           ("a_valider", "final click on https://x.com/compose"), ("a_verifier", "result to check"),
                           ("bloque", "site blocked on https://www.ebay.de/x"), ("termine", ""), ("echec", "the page never loaded"),
                           ("annulee", "")):
        tid = service.add_task(tmpdb, "pro", f"Get the prices of Golf 6 cars, batch {len(ids) + 1}", ["leboncoin.fr"])
        ids[status] = tid
        tmpdb.execute("update tasks set status=?, detail=?, result=?, launch='finie', launch_engine='sonnet', final_click=? where id=?",
                      (status, detail, "- [Golf 6](https://ex.fr/p) 4 500 EUR\n" * 3 if status in ("termine", "a_verifier") else "",
                       "Post all" if status == "a_valider" else "", tid))
    eph = service.add_task(tmpdb, service.EPHEMERAL, "Find a flight")
    quiet = service.add_task(tmpdb, "pro", "a test", quiet=True)
    stuck = service.add_task(tmpdb, "pro", "Nobody drives this")
    tmpdb.execute("update tasks set status='en_cours', updated_at=? where id=?", (time.time() - 90000, stuck))
    wished = service.add_task(tmpdb, "pro", "Being stopped")
    tmpdb.execute("update tasks set wish='stop', followup='Add the price', launch='demandee', launch_engine='haiku' where id=?", (wished,))
    tmpdb.commit()
    service.start_cooldown(tmpdb, "https://www.ebay.de/x", "captcha", 30)
    cron = service.add_schedule(tmpdb, "pro", "Check the prices", "0 9 * * 1-5", None, "sonnet")
    once = service.add_schedule(tmpdb, "pro", "Check once", "", time.time() + 7200, "")
    tmpdb.execute("update schedules set message='the profile is busy' where id=?", (once,))
    tmpdb.commit()
    bot.beat()

    def add(label, screen):
        shots[label] = seen(*screen[:2])

    def refused(label, fn, *a):
        try:
            fn(*a)
        except service.Refused as exc:
            shots[label] = telegram.fr(exc)
    add("home", telegram.home(tmpdb))
    for k in ("all", "todo", "open", "done", "@pro", "todo@pro"):
        add(f"tasks {k}", telegram.tasks(tmpdb, k))
    add("tasks page 2", telegram.tasks(tmpdb, "all", 8))
    telegram._ctx["st"] = {"prefs": {"show_quiet": True}}
    add("tasks with tests", telegram.tasks(tmpdb, "all"))
    telegram._ctx["st"] = {}
    for status, tid in ids.items():
        add(f"task {status}", telegram.task(tmpdb, tid))
        add(f"engines {status}", telegram.engines(tmpdb, tid))
        refused(f"stop {status}", lambda t: add(f"stop {status}", telegram.task_stop_confirm(tmpdb, t)), tid)
        refused(f"ignore {status}", lambda t: add(f"ignore {status}", telegram.task_ignore_confirm(tmpdb, t)), tid)
        refused(f"finish {status}", lambda t: add(f"finish {status}", telegram.task_finish_confirm(tmpdb, t)), tid)
        add(f"delete {status}", telegram.task_delete_confirm(tmpdb, tid))
    for tid in (eph, stuck, wished):
        add(f"task {tid}", telegram.task(tmpdb, tid))
    for name in ("pro", "old", "nap", "new"):
        add(f"profile {name}", telegram.profile(tmpdb, name))
        add(f"accounts {name}", telegram.accounts(tmpdb, name))
        add(f"delete profile {name}", telegram.delete_confirm(tmpdb, name))
    add("profiles", telegram.profiles(tmpdb))
    add("paused", telegram.paused(tmpdb))
    add("cooldown confirm", telegram.cooldown_confirm(telegram._key("ebay.de"), ("pz",)))
    add("schedules", telegram.schedules(tmpdb))
    for sid in (cron, once):
        add(f"schedule {sid}", telegram.schedule_view(tmpdb, sid))
    tmpdb.execute("update schedules set enabled=0, message='' where id in (?, ?)", (cron, once))
    for sid in (cron, once):
        add(f"schedule off {sid}", telegram.schedule_view(tmpdb, sid))
    # the new-task form, its pickers and every question
    st = {"prefs": {}}
    for i, d in enumerate(({}, {"egress": "home", "depth": "fond", "sites": ["a.com", "b.fr"], "quiet": True, "shared": True},
                           {"egress": "proxy", "depth": "rapide", "decision": "local", "cron": "0 9 * * 1-5"},
                           {"run_at": time.time() + 3600, "launch": "", "identity": service.EPHEMERAL})):
        telegram._new_draft(st, d.get("identity", "pro"), "Get the prices of Golf 6 cars")
        st["draft"].update(d)
        add(f"draft {i}", telegram.draft(tmpdb, st))
    add("when", telegram.draft_when(tmpdb, st))
    add("pick profile", telegram.pick_profile(tmpdb))
    for ctx in (["d"], ["t", ids["en_attente"]], ["f", ids["en_cours"]]):
        add(f"engine picker {ctx[0]}", telegram.engine_picker(tmpdb, st, ctx))
        add(f"decision picker {ctx[0]}", telegram.decision_picker(tmpdb, st, ctx))
    add("followup", telegram._ask_followup(tmpdb, {"prefs": {}}, ids["en_cours"]))
    for what in telegram.ASK:
        add(f"ask {what}", telegram.ask({}, what, "pro" if what not in ("followup", "sendback") else "7"))
    add("retry", telegram.retry({}, "goal", "", "Invalid site (e.g. leboncoin.fr)", "x" * 4000))
    add("confirm", telegram.confirm("Sure?", ("a",), ("b",)))
    # a task said in plain words: every state of the request, and its plan
    item = {"identity": "pro", "goal": "Get the prices of Golf 6 cars", "sites": ["leboncoin.fr"], "launch": "sonnet", "launch_label": "Claude Sonnet 5.5",
            "decision": "local", "egress": "proxy", "depth": "fond", "shared": True, "quiet": True, "cron": "", "run_at": None,
            "when": "now", "notes": ["The site is not allowed"], "missing": []}
    plan = {"items": [item], "engine": "sonnet", "ms": 3200, "cost": 0.0012, "note": "Two sites were named"}
    reqs = {"demandee": {}, "en_cours": {}, "erreur": {"message": "nothing could be read"},
            "creee": {"created": [{"kind": "task", "id": 1}, {"kind": "schedule", "id": 2}]}, "annulee": {},
            "prete": {"plan": plan}, "prete2": {"plan": {**plan, "items": [item, {**item, "launch": "", "missing": ["goal"]}]}}}
    for status, extra in reqs.items():
        a = {"status": status.rstrip("2"), "text": "Get the prices of Golf 6 cars", "message": "", "created": [], "parent": None, **extra}
        monkeypatch.setattr(orchestrator, "get", lambda con, aid, a=a: a)
        add(f"request {status}", telegram.ask_view(tmpdb, 1))
    # the refusals and toasts built by the bot itself
    st = {"prefs": {}}
    telegram._ctx.update(st=st, chat="42", stale=False)
    for label, call in (("profile", lambda: telegram._profile_row(tmpdb, "nope")), ("task", lambda: telegram._task_row(tmpdb, 999)),
                        ("schedule", lambda: telegram._schedule_row(tmpdb, 999)), ("pause", lambda: telegram._cooldown_of("zzz")),
                        ("deref", lambda: telegram._deref(tmpdb, "~zzzzzz")), ("engine", lambda: telegram._apply_engine(tmpdb, {"pick_ctx": ["d"], "draft": {}}, "nope/x")),
                        ("closed", lambda: telegram._apply_engine(tmpdb, {}, "sonnet")), ("stale", lambda: telegram.on_tap(tmpdb, st, "tSx", [str(ids["en_attente"])]))):
        if label == "stale":
            telegram._ctx["stale"] = True
        refused(f"refusal {label}", call)
        telegram._ctx["stale"] = False
    for action, args in (("ps", ["old"]), ("pp", ["pro"]), ("pw", ["pro", "0", telegram._key("fiverr.com")]), ("pX", ["pro", "2", telegram._key("a.com")]),
                         ("pax", ["pro", telegram._key("fiverr.com")]), ("tq", ["all"]), ("tL", [str(ids["en_attente"]), "sonnet"]),
                         ("tSx", [str(wished)]), ("sN", [str(cron)]), ("sP", [str(cron)]), ("sDx", [str(once)]), ("cdx", [telegram._key("ebay.de")]),
                         ("x", []), ("dc", []), ("nt", [""]), ("dr", [])):
        try:
            text, kb, toast = telegram.on_tap(tmpdb, st, action, args)
        except service.Refused as exc:
            shots[f"tap {action}"] = telegram.fr(exc)
            continue
        shots[f"tap {action}"] = seen(text, kb) + "\n" + toast
    # every screen above was drawn: now read them
    assert len(shots) > 150
    for label, shown in shots.items():
        hit = FRENCH.search(shown)
        assert not hit, f"{label}: French left ({hit.group(0)!r}) in:\n{shown}"
    # and the words of a status are the ones the page uses, never the stored value
    stored = {"en_attente", "en_cours", "a_valider", "a_verifier", "termine", "echec", "annulee"}
    for label, shown in shots.items():
        if label.startswith(("task ", "tasks ")):
            assert not (set(re.findall(r"[a-z_]+", shown)) & stored), label
    assert "ready to send" in shots[f"task a_valider"] and "result to check" in shots["task a_verifier"] and "login needed" in shots["task login"]
    assert "site blocked" in shots["task bloque"] and "2FA code" in shots["task 2fa"] and "failed" in shots["task echec"]
    assert "cancelled" in shots["task annulee"] and "done" in shots["task termine"] and "waiting" in shots["task en_attente"]


def test_watch_live_opens_the_agent_at_work(bot, tmpdb):
    """The same page as in the app (watch.py), on the profile itself or on a copy; no link carries a screen's password."""
    service._insert(tmpdb, "pro")
    service._insert(tmpdb, "pro-t9", parent="pro")
    tid = service.add_task(tmpdb, "pro", "prices on ebay", ["ebay.de"])
    tmpdb.execute("update identities set observed='running'")
    for shared in (1, 0):
        tmpdb.execute("update tasks set status='en_cours', updated_at=?, shared=?, worker='pro-t9' where id=?", (telegram._now(), shared, tid))
        tmpdb.commit()
        bot.text("/taches")
        bot.tap(f"#{tid}")
        url = next(b["url"] for row in bot.last()[1] for b in row if b["text"].endswith("Watch live"))
        assert f"/h/{tid}/" in url and url.endswith("/watch") and "pwd=" not in url


def _to_sign(con, text="See you <b>Monday</b>", **kw):
    service._insert(con, "pro")
    tid = service.add_task(con, "pro", "post on x")
    seal = {"digest": "ab" * 32, "button": "Post", "url": "https://x.com/compose", "site": "x.com", "around": "Audience: Everyone", "boxes": [["Share publicly", True]],
            "cut": False, "again": False, "beyond": False, "images": 1,
            "videos": 0, "careful": False, "edit": 0, "shot": "", "texts": [{"name": "Post text", "text": text, "long": True}], **kw}
    con.execute("update tasks set status='a_valider', detail='post ready', final_click='Post', seal=? where id=?", (json.dumps(seal), tid))
    con.commit()
    return tid


def test_read_and_sign_shows_the_whole_text_then_records_the_tap(bot, tmpdb):
    tid = _to_sign(tmpdb)
    bot.text("/taches")
    bot.tap(f"#{tid}")
    text, _ = bot.tap("Read and sign")
    assert "See you &lt;b&gt;Monday&lt;/b&gt;" in text and "1 image" in text and "Audience: Everyone" in text and "☑ Share publicly" in text and "press “Post”" in text
    assert tmpdb.execute("select signing from tasks").fetchone()[0] == ""   # reading signs nothing
    bot.tap("Sign “Post”")
    assert tmpdb.execute("select signing from tasks").fetchone()[0] == "sign"
    assert tuple(tmpdb.execute("select task_id, source, outcome from signatures").fetchone()) == (tid, "Telegram", "")
    assert "Pressing the button you signed" in bot.last()[0] and "✅ Done" not in bot.labels()


def test_a_text_changed_since_the_message_is_not_signed(bot, tmpdb):
    tid = _to_sign(tmpdb)
    bot.text("/taches")
    bot.tap(f"#{tid}")
    bot.tap("Read and sign")
    tmpdb.execute("update tasks set seal=replace(seal, ?, ?)", ("ab" * 32, "cd" * 32))
    tmpdb.commit()
    bot.tap("Sign “Post”")
    assert tmpdb.execute("select signing from tasks").fetchone()[0] == ""


def test_a_text_too_long_for_the_phone_is_not_signed_on_half_of_it(bot, tmpdb):
    tid = _to_sign(tmpdb, "word " * 1100)
    bot.text("/taches")
    bot.tap(f"#{tid}")
    text, _ = bot.tap("Read and sign")
    assert "too long" in text and not any(l.startswith("✍️ Sign") for l in bot.labels())
