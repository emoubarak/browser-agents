"""Phone notifications: which statuses send one, and what the Telegram message carries."""
import json

from browser_agents import cli, service


def sent(monkeypatch):
    out = []
    monkeypatch.setattr(cli, "notify", lambda title, message, url="", ignore=None, task=None, status="": out.append((title, message, url, ignore)))
    return out


def test_human_step_links_to_the_takeover_page_and_an_end_to_the_task(tmpdb, monkeypatch, tmp_path):
    from browser_agents import remote
    monkeypatch.setattr(remote, "TOKENS", tmp_path / "handoff")
    service._insert(tmpdb, "pro")
    tmpdb.commit()
    tid = service.add_task(tmpdb, "pro", "read my messages", ["example.com"])
    monkeypatch.setattr(service, "release_worker", lambda *a: None)
    monkeypatch.setattr(cli.reconciler, "reconcile_once", lambda: None)
    out = sent(monkeypatch)
    cli.set_status(tmpdb, tid, "en_cours")
    assert out == []
    cli.set_status(tmpdb, tid, "captcha", "on https://example.com/login")
    assert out[0][0].endswith(f"#{tid} (pro): captcha to solve") and "captcha à résoudre" not in out[0][0] and f":{remote.REMOTE_PORT}/h/{tid}/" in out[0][2] and out[0][3] == tid
    assert out[0][2].endswith((tmp_path / "handoff" / f"{tid}.token").read_text())   # « Ignorer » offered, page by token
    cli.set_status(tmpdb, tid, "bloque", "site blocked on https://example.com/x")
    assert out[1][3] == tid                                                          # a blocked site is skippable too
    tmpdb.execute("update tasks set result=? where id=?", ("3 messages " + "x" * 700, tid))
    cli.set_status(tmpdb, tid, "termine")
    assert len(out) == 2                                                             # a task that ended well says nothing
    cli.set_status(tmpdb, tid, "a_verifier")
    assert out[2][0].endswith("): result to check") and "3 messages" in out[2][1] and out[2][1].endswith("…")   # cut result: « … »
    assert out[2][2].endswith(f"/#tasks/{tid}") and out[2][3] is None               # « Ouvrir » leads to the task itself
    cli.set_status(tmpdb, tid, "echec", "boom")
    assert out[3][0].endswith("): failed")


def test_a_done_task_retires_its_stale_notifications(tmpdb, monkeypatch):
    service._insert(tmpdb, "pro")
    tmpdb.commit()
    tid = service.add_task(tmpdb, "pro", "read my messages", ["example.com"])
    monkeypatch.setattr(service, "release_worker", lambda *a: None)
    monkeypatch.setattr(cli.reconciler, "reconcile_once", lambda: None)
    out, retired = sent(monkeypatch), []
    from browser_agents import telegram
    monkeypatch.setattr(telegram, "retire", lambda task, *a, **k: retired.append(task))
    tmpdb.execute("update tasks set result='ok' where id=?", (tid,))
    cli.set_status(tmpdb, tid, "termine")
    assert out == [] and retired == [tid]


def test_telegram_button_only_for_a_reachable_link(monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "t")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "42")
    bodies = []
    monkeypatch.setattr(cli.urllib.request, "urlopen", lambda req, timeout: bodies.append(json.loads(req.data)))
    cli.notify("Task #1", "a <b>", "http://host.ts.net:6302/?usr=jev&pwd=jev")
    cli.notify("Task #2", "x", "http://127.0.0.1:6302/")
    cli.notify("Task #3", "x", "http://box:8090/#tasks/3")   # a bare name: Telegram's 400 « Wrong HTTP URL »
    assert bodies[0]["reply_markup"]["inline_keyboard"][0][0]["url"].startswith("http://host.ts.net")
    assert bodies[0]["reply_markup"]["inline_keyboard"][0][0]["text"] == "Open"   # not a task link
    assert "&lt;b&gt;" in bodies[0]["text"]
    cli.notify("Task #4", "x", "http://host.ts.net:8090/#tasks/4")
    cli.notify("Tâche #5", "x", "http://host.ts.net:8090/#taches/5")   # a link written before the English UI
    assert [b["reply_markup"]["inline_keyboard"][0][0]["text"] for b in bodies[3:]] == ["View task", "View task"]
    assert "reply_markup" not in bodies[1] and "127.0.0.1:6302" in bodies[1]["text"]
    assert "reply_markup" not in bodies[2] and "box:8090" in bodies[2]["text"]


def test_link_ok_is_what_telegram_takes_on_a_button():
    from browser_agents import telegram
    assert telegram.link_ok("http://box.tailnet.ts.net:8090/") and telegram.link_ok("http://100.1.2.3:6302/")
    assert not any(telegram.link_ok(u) for u in ("http://box:8090/", "http://127.0.0.1:8090/", "http://localhost:1/", "", "x"))
    assert telegram._url("Back-office", "http://box:8090/") is None


def test_a_human_step_offers_open_and_ignore(monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "t")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "42")
    bodies = []
    monkeypatch.setattr(cli.urllib.request, "urlopen", lambda req, timeout: bodies.append(json.loads(req.data)))
    cli.notify("Task #7", "login needed", "http://host.ts.net:6302/", 7)
    cli.notify("Task #8", "login needed", "http://127.0.0.1:6302/", 8)   # no public link: « Skip » still works
    row = bodies[0]["reply_markup"]["inline_keyboard"][0]
    assert row[0]["url"].startswith("http://host.ts.net") and row[0]["text"] == "Open to log in" and row[1]["text"] == "Skip" and row[1]["callback_data"].endswith("|7")
    assert [b["text"] for b in bodies[1]["reply_markup"]["inline_keyboard"][0]] == ["Skip"]


def test_the_same_message_goes_once_a_minute_and_the_terminal_line_never(monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "t")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "42")
    bodies = []
    monkeypatch.setattr(cli.urllib.request, "urlopen", lambda req, timeout: bodies.append(json.loads(req.data)))
    msg = ("Sonnet: error (code 1) in 40 s, 3 turns · resume in the terminal: cd /home/x && claude --resume "
           "0f3b2c1a-1111-2222-3333-444444444444\nThe post could not be published.")
    cli.notify("Task #9 (pro): Claude Sonnet 5.5 error (code 1)", msg, "http://host.ts.net:8090/#tasks/9")
    cli.notify("Task #9 (pro): Claude Sonnet 5.5 error (code 1)", msg, "http://host.ts.net:8090/#tasks/9")
    assert len(bodies) == 1
    assert "claude --resume" not in bodies[0]["text"] and "resume in the terminal" not in bodies[0]["text"]
    assert "error (code 1) in 40 s, 3 turns\nThe post" in bodies[0]["text"]
    cli.notify("Task #9 (pro): failed", "something else", "http://host.ts.net:8090/#tasks/9")   # a different message goes
    assert len(bodies) == 2
    assert cli._for_phone("ok\ncd /home/x && claude --resume abc\nfin") == "ok\nfin"
    # an end line written before the English UI is cleaned the same way
    assert cli._for_phone("Sonnet : fini en 4 s · reprendre au terminal : cd /x && claude --resume abc\nok") == "Sonnet : fini en 4 s\nok"


def test_ignore_click_asks_then_goes_on_without_the_site(tmpdb, monkeypatch, tmp_path):
    from browser_agents import telegram
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "t")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "42")
    monkeypatch.setattr(telegram, "load_env", lambda: None)
    monkeypatch.setattr(telegram, "SHARED", tmp_path)
    service._insert(tmpdb, "pro")
    tmpdb.commit()
    tid = service.add_task(tmpdb, "pro", "prices on ebay", ["ebay.de"])
    tmpdb.execute("update tasks set status='login', detail='on https://signin.ebay.de/ws/x', launch='finie' where id=?", (tid,))
    tmpdb.commit()
    calls = []
    notif = {"message_id": 99, "chat": {"id": 42}, "text": "Task: login needed"}

    def api(method, body, timeout=10):
        calls.append((method, body))
        if method == "getUpdates":
            return {"result": [
                {"update_id": 5, "callback_query": {"id": "c1", "data": f"ign|{telegram.INSTANCE}|{tid}", "message": notif}},
                {"update_id": 6, "callback_query": {"id": "c2", "data": f"igy|{telegram.INSTANCE}|{tid}", "message": notif}},
                {"update_id": 7, "callback_query": {"id": "c3", "data": f"igy|{telegram.INSTANCE}|{tid}",
                                                    "message": {"message_id": 98, "chat": {"id": 666}}}}]}   # a stranger
        return {"ok": True}
    monkeypatch.setattr(telegram, "_api", api)
    assert telegram.read_once(0) == 3
    t = tmpdb.execute("select * from tasks where id=?", (tid,)).fetchone()
    assert t["status"] == "en_cours" and "ebay.de" in t["detail"]
    assert t["launch"] == "demandee"                                     # launched from the back-office: Claude goes on
    assert telegram.ignored_sites(tid) == {"ebay.de"}
    assert [m for m, _ in calls].count("editMessageReplyMarkup") == 1    # the question; the stranger's click did nothing
    assert [m for m, _ in calls].count("editMessageText") == 1           # « Skipped » written on the notification
    assert any(m == "answerCallbackQuery" and b["text"] == "Refused" for m, b in calls)
    telegram.read_once(0)
    offsets = [b["offset"] for m, b in calls if m == "getUpdates"]
    assert offsets == [0, 8]                                             # a click is never read twice


def test_links_in_a_phone_message_are_their_domain_only():
    assert cli._domains("login on https://signin.ebay.de/ws/eBayISAPI.dll?SignIn&siteid=77&ru=https%3A%2F%2Fx") == \
        "login on signin.ebay.de"
    assert cli._domains("proof: https://www.leboncoin.fr/ad/1, see also http://a.b/c.") == \
        "proof: www.leboncoin.fr, see also a.b."


def test_a_handled_notification_is_deleted_from_the_chat(tmpdb, monkeypatch, tmp_path):
    from browser_agents import telegram
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "t")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "42")
    monkeypatch.setattr(telegram, "SHARED", tmp_path)
    service._insert(tmpdb, "pro")
    tmpdb.commit()
    tid = service.add_task(tmpdb, "pro", "prices on ebay", ["ebay.de"])
    tmpdb.execute("update tasks set status='login' where id=?", (tid,))
    tmpdb.commit()
    deleted = []
    monkeypatch.setattr(telegram, "_safe", lambda m, b: deleted.append((m, b["message_id"])))
    telegram.track("42", 10, tid, "login")
    telegram.track("42", 11, tid, "captcha")      # an older step of the same task
    telegram.track("42", 12)                      # a message of no task: only /clear touches it
    assert telegram.sweep() == 1 and deleted == [("deleteMessage", 11)]   # still in « login »: only the outdated one goes
    tmpdb.execute("update tasks set status='en_cours' where id=?", (tid,))
    tmpdb.commit()
    deleted.clear()
    assert telegram.sweep() == 1 and deleted == [("deleteMessage", 10)]   # the login was done: its message goes
    assert telegram.sweep() == 0
