"""Phone notifications: which statuses send one, and what the Telegram message carries."""
import json

import pytest

from browsie import cli, service


def sent(monkeypatch):
    out = []
    monkeypatch.setattr(cli, "notify", lambda title, message, url="", ignore=None, task=None, status="", sign="": out.append((title, message, url, ignore)))
    return out


def test_human_step_links_to_the_takeover_page_and_an_end_to_the_task(tmpdb, monkeypatch, tmp_path):
    from browsie import remote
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
    assert out[0][0] == "🧩 pro is stuck on a captcha on example.com" and out[0][1] == "read my messages" and f":{remote.REMOTE_PORT}/h/{tid}/" in out[0][2] and out[0][3] == tid
    assert out[0][2].endswith((tmp_path / "handoff" / f"{tid}.token").read_text())   # « Ignorer » offered, page by token
    cli.set_status(tmpdb, tid, "bloque", "site blocked on https://example.com/x")
    assert out[1][3] == tid                                                          # a blocked site is skippable too
    tmpdb.execute("update tasks set result=? where id=?", ("3 messages " + "x" * 700, tid))
    cli.set_status(tmpdb, tid, "termine")
    assert len(out) == 2                                                             # a task that ended well says nothing
    cli.set_status(tmpdb, tid, "a_verifier")
    assert out[2][0] == "👀 pro wants you to check this" and "3 messages" in out[2][1] and out[2][1].endswith("…")   # cut result: « … »
    assert out[2][2].endswith(f"/#tasks/{tid}") and out[2][3] is None               # « Ouvrir » leads to the task itself
    cli.set_status(tmpdb, tid, "echec", "boom")
    assert out[3][0] == "💥 pro did not make it" and "boom" not in out[3][1]   # it had a result: that is what it says


def test_a_done_task_retires_its_stale_notifications(tmpdb, monkeypatch):
    service._insert(tmpdb, "pro")
    tmpdb.commit()
    tid = service.add_task(tmpdb, "pro", "read my messages", ["example.com"])
    monkeypatch.setattr(service, "release_worker", lambda *a: None)
    monkeypatch.setattr(cli.reconciler, "reconcile_once", lambda: None)
    out, retired = sent(monkeypatch), []
    from browsie import telegram
    monkeypatch.setattr(telegram, "retire", lambda task, *a, **k: retired.append(task))
    tmpdb.execute("update tasks set result='ok' where id=?", (tid,))
    cli.set_status(tmpdb, tid, "termine")
    assert out == [] and retired == [tid]


@pytest.fixture
def phone(monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "t")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "42")
    bodies = []
    monkeypatch.setattr(cli.urllib.request, "urlopen", lambda req, timeout: bodies.append(json.loads(req.data)))
    return bodies


def buttons(body):
    return [(b["text"], b.get("url") or b["callback_data"].split("|", 2)[2]) for row in body["reply_markup"]["inline_keyboard"] for b in row]


def test_the_buttons_of_a_notification(phone):
    take, office = "http://host.ts.net:6302/h/7/x", "http://host.ts.net:8090/#tasks/7"
    cli.notify("a <b>", "x", "http://host.ts.net:6302/")
    cli.notify("login", "x", take, 7, 7, "login")
    cli.notify("sign", "x", take, None, 7, "a_valider", "Post")
    cli.notify("check", "x", office, None, 7, "a_verifier")
    cli.notify("no link", "x", "http://127.0.0.1:6302/h/7/x", 7, 7, "captcha")
    cli.notify("bare name", "x", "http://box:8090/")   # Telegram's 400 « Wrong HTTP URL »
    assert buttons(phone[0]) == [("Open", "http://host.ts.net:6302/")] and "&lt;b&gt;" in phone[0]["text"]
    assert buttons(phone[1]) == [("📱 Log in", take), ("Skip", "ti|7")]
    assert buttons(phone[2]) == [("✅ Read and approve", "tG|7"), ("📱 Take over", take)]
    assert len(phone[2]["reply_markup"]["inline_keyboard"]) == 2   # one under the other: Telegram cuts long labels side by side
    assert buttons(phone[3]) == [("👀 See it", "t|7")]   # its card, in the chat
    assert buttons(phone[4]) == [("Skip", "ti|7")] and "127.0.0.1:6302" in phone[4]["text"]   # « Skip » still works
    assert "reply_markup" not in phone[5] and "box:8090" in phone[5]["text"]


def test_a_text_to_sign_is_told_with_its_own_words(tmpdb, monkeypatch):
    service._insert(tmpdb, "pro")
    tid = service.add_task(tmpdb, "pro", "post on x")
    seal = {"digest": "ab" * 32, "button": "Post", "site": "x.com", "texts": [{"name": "", "text": "See you Monday", "long": True}]}
    tmpdb.execute("update tasks set status='a_valider', seal=? where id=?", (json.dumps(seal), tid))
    tmpdb.commit()
    out = sent(monkeypatch)
    cli._notify_status(tmpdb, tid, "a_valider", "on https://x.com/compose")
    assert out[0][:2] == ("✍️ pro needs your approval on x.com", "“See you Monday”")


def test_link_ok_is_what_telegram_takes_on_a_button():
    from browsie import telegram
    assert telegram.link_ok("http://box.tailnet.ts.net:8090/") and telegram.link_ok("http://100.1.2.3:6302/")
    assert not any(telegram.link_ok(u) for u in ("http://box:8090/", "http://127.0.0.1:8090/", "http://localhost:1/", "", "x"))
    assert telegram._url("Back-office", "http://box:8090/") is None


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


def test_skip_on_a_notification_asks_then_goes_on_without_the_site(tmpdb, monkeypatch, tmp_path):
    from browsie import telegram
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "t")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "42")
    monkeypatch.setattr(telegram, "load_env", lambda: None)
    monkeypatch.setattr(telegram, "SHARED", tmp_path)
    service._insert(tmpdb, "pro")
    tmpdb.commit()
    tid = service.add_task(tmpdb, "pro", "prices on ebay", ["ebay.de"])
    tmpdb.execute("update tasks set status='login', detail='on https://signin.ebay.de/ws/x', launch='finie' where id=?", (tid,))
    tmpdb.commit()
    calls, notif = [], {"message_id": 99, "chat": {"id": 42}}
    tap = lambda n, code, message: {"update_id": n, "callback_query": {"id": f"c{n}", "data": telegram._cb(code, tid), "message": message}}

    def api(method, body, timeout=10):
        calls.append((method, body))
        return {"result": [tap(5, "tix", {"message_id": 98, "chat": {"id": 666}}), tap(6, "ti", notif)]} if method == "getUpdates" else {"ok": True}   # a stranger first
    monkeypatch.setattr(telegram, "_api", api)
    assert telegram.read_once(0) == 2
    assert tmpdb.execute("select status from tasks where id=?", (tid,)).fetchone()[0] == "login"   # asked, not done
    assert any(m == "answerCallbackQuery" and b["text"] == "Refused" for m, b in calls)
    telegram.handle(tap(7, "tix", notif))
    t = tmpdb.execute("select * from tasks where id=?", (tid,)).fetchone()
    assert t["status"] == "en_cours" and "ebay.de" in t["detail"] and t["launch"] == "demandee"   # the AI goes on
    assert telegram.ignored_sites(tid) == {"ebay.de"}
    assert {b["message_id"] for m, b in calls if m == "editMessageText"} == {99}   # all on the notification itself
    telegram.read_once(0)
    assert [b["offset"] for m, b in calls if m == "getUpdates"] == [0, 8 - 1]      # a click is never read twice


def test_links_in_a_phone_message_are_their_domain_only():
    assert cli._domains("login on https://signin.ebay.de/ws/eBayISAPI.dll?SignIn&siteid=77&ru=https%3A%2F%2Fx") == \
        "login on signin.ebay.de"
    assert cli._domains("proof: https://www.leboncoin.fr/ad/1, see also http://a.b/c.") == \
        "proof: www.leboncoin.fr, see also a.b."


def test_a_handled_notification_is_deleted_from_the_chat(tmpdb, monkeypatch, tmp_path):
    from browsie import telegram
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
