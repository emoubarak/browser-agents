"""Undercover, page by page (egress.py): one task, two browsers, each page on the side it belongs to, and what the four
choices (never, if-blocked, auto, always) allow. Nothing here loads a page: browser-attach is replaced."""
import json
from types import SimpleNamespace

import pytest

from browsie import cli, db, egress, media, orchestrator, orphans, service, settings

LBC = "https://www.leboncoin.fr"


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    monkeypatch.setattr(egress, "load_env", lambda: None)
    monkeypatch.setattr(cli, "load_env", lambda: None)
    monkeypatch.setattr(egress, "provider_refuses", lambda: "")
    for k in ("UNDERCOVER", "PROXY_AUTO", "PROXY_BUDGET_GB", "PROXY_CONFIGURED"):
        monkeypatch.delenv(k, raising=False)
    for k, v in (("PROXY_HOST", "gw.example"), ("PROXY_USER", "u"), ("PROXY_PASS", "p")):
        monkeypatch.setenv(k, v)


@pytest.fixture
def pro(tmpdb, tmp_path, monkeypatch):
    """A profile with an account on Leboncoin and Reddit."""
    monkeypatch.setattr(service, "PROFILES_DIR", tmp_path / "profiles")
    monkeypatch.setattr(service, "_slot_free", lambda port: True)
    service._insert(tmpdb, "pro")
    tmpdb.execute("update identities set accounts=? where name='pro'", (json.dumps(["leboncoin.fr", "reddit.com"]),))
    tmpdb.commit()
    (tmp_path / "profiles" / "pro" / "Default").mkdir(parents=True)
    (tmp_path / "profiles" / "pro" / "Default" / "Cookies").write_text("the identity's cookies")
    return tmp_path / "profiles"


@pytest.fixture
def web(monkeypatch):
    """browser-attach replaced by `web.answer(side, url)` -> what the page gives; `web.seen` = [(side, urls)] per command."""
    w = SimpleNamespace(seen=[], answer=lambda side, url: {"text": "ok"}, asked=[], steps=[])

    def prepare(con, tid, urls=None, mode="read", chosen=None):
        t = egress.ensure_decided(con, cli.get_task(con, tid), urls, mode, chosen)
        ident = service.ensure_worker(con, t)
        return egress.check_worker(con, t, ident), ident, SimpleNamespace(close=lambda: None)

    def child(cmd, **kw):
        side = "undercover" if w.proxied(cmd) else "account"
        if "--read" not in cmd:
            url = cmd[cmd.index("--") + 1]
            w.steps.append((side, url))
            out = {"status": "done", "url": url, "actions": [], "needs": None, "text": "ok", **w.answer(side, url)}
            return SimpleNamespace(communicate=lambda: (json.dumps(out) + "\n", ""))
        urls = cmd[cmd.index("--read") + 1:]
        w.seen.append((side, urls))
        lines = []
        for i, u in enumerate(urls):
            rec = {"page": i + 1, "url": u, **w.answer(side, u)}
            lines.append(json.dumps(rec) + "\n")
            if rec.get("needs"):
                break   # a page that needs a human stops the read, as browser-attach does
        lines.append(json.dumps({"end": {"needs": rec.get("needs")}}) + "\n")
        return SimpleNamespace(stdout=iter(lines), wait=lambda: 0, returncode=0)
    w.proxied = lambda cmd: cmd[cmd.index("--name") + 1].endswith("-u")
    monkeypatch.setattr(cli, "_prepare", prepare)
    monkeypatch.setattr(cli, "_run_child", child)
    monkeypatch.setattr(cli, "notify", lambda *a, **k: w.asked.append(a[0]))
    monkeypatch.setattr(cli.reconciler, "reconcile_once", lambda *a, **k: None)
    monkeypatch.setattr(cli.net, "cut_during", lambda since: False)
    return w


def task(con, goal="read", **kw):
    return service.add_task(con, "pro", goal, kw.pop("sites", []), **kw)


def read(tid, *urls, **flags):
    cli.cmd_read(SimpleNamespace(id=tid, urls=list(urls), links=None, pause="6-11", scroll=0, text_chars=100, link_cards=False,
                                 images=False, click=None, page_data=False, **flags))


def exits(con, tid):
    return [m for (m,) in con.execute("select message from events where task_id=? and message like 'Internet exit: %' order by id", (tid,))]


def pages(n, base=LBC + "/ad/"):
    return [f"{base}{i}" for i in range(n)]


# ---- one task, both sides ---------------------------------------------------------------------------------------------

def test_favourites_with_the_account_then_the_market_undercover_then_the_message(tmpdb, pro, web):
    """The case it is made for: « compare my Leboncoin favourites to the market and prepare a message to the cheapest »."""
    tid = task(tmpdb, "compare my favourites on leboncoin.fr to the market and prepare a message")
    read(tid, LBC + "/favorites")
    home = cli.get_task(tmpdb, tid)["worker"]
    read(tid, *pages(40), public=True)
    t = cli.get_task(tmpdb, tid)
    under = t["worker"]
    assert t["spare"] == home and under != home
    assert (pro / home / "Default" / "Cookies").exists() and not (pro / under / "Default" / "Cookies").exists()   # no cookie undercover
    cli.cmd_jev(SimpleNamespace(id=tid, url=LBC + "/ad/3", goal="write the message", links=None, pause="6-11", keep=True, budget=9,
                                text_chars=100))
    t = cli.get_task(tmpdb, tid)
    assert (t["worker"], t["spare"], t["egress_used"]) == (home, under, "home")                 # the same two browsers, kept
    assert [(s, len(u)) for s, u in web.seen] == [("account", 1), ("undercover", 1), ("undercover", 39)]   # the scout, then the rest
    assert web.steps == [("account", LBC + "/ad/3")] and web.asked == []
    assert len(exits(tmpdb, tid)) == 3                                                         # one line per change, with its reason
    assert service.home_copy(tmpdb, t) == home


def test_one_command_with_both_kinds_of_pages_is_split_and_comes_back_in_order(tmpdb, pro, web, capsys):
    tid = task(tmpdb)
    urls = [LBC + "/a", "https://books.example/1", LBC + "/b", "https://books.example/2"]
    read(tid, *urls)
    assert web.seen == [("undercover", [urls[1], urls[3]]), ("account", [urls[0], urls[2]])]
    out = [json.loads(x) for x in capsys.readouterr().out.splitlines()]
    assert {(p["page"], p["url"]) for p in out if "page" in p} == set(enumerate(urls, 1))
    assert out[-1]["read"] == 4 and out[-1]["asked"] == 4


def test_a_login_wall_undercover_goes_back_to_the_account_for_that_site_only(tmpdb, pro, web):
    web.answer = lambda side, url: {"needs": "login"} if side == "undercover" and "leboncoin" in url else {"text": "ok"}
    tid = task(tmpdb)
    ads, books = pages(6), pages(2, "https://books.example/")
    read(tid, *ads, *books)
    assert ("account", ads) in web.seen and not any(s == "account" and books[0] in u for s, u in web.seen)
    assert web.asked == [] and egress.login_sites() == set()
    read(tid, *pages(8, LBC + "/other/"))
    assert web.seen[-1][0] == "account"                                                        # settled: not scouted again in this task


# ---- refused on this PC's IP ------------------------------------------------------------------------------------------

@pytest.mark.parametrize("needs", ["captcha", "blocked"])
@pytest.mark.parametrize("wish", ["auto", "if-blocked"])
def test_a_public_page_refused_at_home_is_read_undercover(tmpdb, pro, web, wish, needs):
    web.answer = lambda side, url: {"needs": needs} if side == "account" else {"text": "ok"}
    tid = task(tmpdb, egress=wish)
    read(tid, *pages(3))
    assert web.seen[0] == ("account", pages(3)) and {s for s, _ in web.seen[1:]} == {"undercover"}
    t = cli.get_task(tmpdb, tid)
    assert web.asked == [] and t["status"] != "bloque"
    assert "refused this PC's IP" in exits(tmpdb, tid)[-1]
    assert bool(service.cooldown_left(tmpdb, LBC)[0]) == (needs == "blocked")                    # its IP rests there; undercover goes on
    read(tid, LBC + "/more")
    assert web.seen[-1] == ("undercover", [LBC + "/more"])


def test_never_a_page_of_the_account_nor_an_action_nor_a_test_task(tmpdb, pro, web):
    web.answer = lambda side, url: {"needs": "captcha"}
    for kw, flags in (({"goal": "read my messages on leboncoin.fr"}, {}), ({"quiet": True}, {}), ({"egress": "never"}, {}), ({}, {"keep": True})):
        tid = task(tmpdb, **kw)
        read(tid, LBC + "/x", **flags)
        assert {s for s, _ in web.seen} == {"account"} and cli.get_task(tmpdb, tid)["status"] == "captcha", kw


def test_refused_on_both_sides_stops_for_the_human_on_the_accounts_browser(tmpdb, pro, web):
    web.answer = lambda side, url: {"needs": "captcha"} if side == "account" else {"refused": "captcha"}
    tid = task(tmpdb)
    read(tid, LBC + "/x")
    t = cli.get_task(tmpdb, tid)
    assert [s for s, _ in web.seen] == ["account", "undercover"]                                 # once each, no ping-pong
    assert t["status"] == "captcha" and t["egress_used"] == "home" and not t["worker"].endswith("-u")
    assert len(web.asked) == 1


def test_a_site_that_refuses_undercover_is_tried_at_home_once(tmpdb, pro, web):
    web.answer = lambda side, url: {"refused": "blocked"} if side == "undercover" else {"text": "ok"}
    tid = task(tmpdb)
    read(tid, *pages(3, "https://shop.example/"))
    assert [s for s, _ in web.seen] == ["undercover", "account"] and web.asked == []


def test_a_step_that_already_clicked_is_never_done_twice(tmpdb, pro, web):
    web.answer = lambda side, url: {"needs": "captcha", "actions": ["click Search"]}
    tid = task(tmpdb)
    cli.cmd_jev(SimpleNamespace(id=tid, url=LBC + "/s", goal="search", links=None, pause="6-11", keep=False, budget=9, text_chars=100))
    assert web.steps == [("account", LBC + "/s")] and cli.get_task(tmpdb, tid)["status"] == "captcha"


# ---- the four choices -------------------------------------------------------------------------------------------------

def test_always_never_leaves_through_this_pc(tmpdb, pro, web, monkeypatch):
    web.answer = lambda side, url: {"needs": "login"}
    tid = task(tmpdb, egress="always")
    read(tid, LBC + "/x")
    assert {s for s, _ in web.seen} == {"undercover"} and cli.get_task(tmpdb, tid)["status"] == "login"
    monkeypatch.delenv("PROXY_HOST")
    with pytest.raises(service.Refused, match="no|none"):
        task(tmpdb, egress="always")
    with pytest.raises(egress.Refused):                                                        # the proxy removed while it waits
        egress.decide(tmpdb, cli.get_task(tmpdb, tid), [LBC])


def test_if_blocked_stays_at_home_as_long_as_nothing_refuses(tmpdb, pro, web):
    tid = task(tmpdb, egress="if-blocked")
    read(tid, *pages(30, "https://books.example/"))
    assert [s for s, _ in web.seen] == ["account"]


def test_the_most_precise_choice_wins(tmpdb, pro, monkeypatch):
    got = lambda **kw: cli.get_task(tmpdb, task(tmpdb, **kw))["egress"]
    assert got() == "auto"
    monkeypatch.setenv("UNDERCOVER", "if-blocked")
    assert got() == "backup"
    egress.set_profile_wish(tmpdb, "pro", "never")
    assert got() == "home" and got(egress="auto") == "auto" and got(egress="always") == "proxy"
    egress.set_profile_wish(tmpdb, "pro", "")
    monkeypatch.delenv("UNDERCOVER")
    db.set_meta(tmpdb, "settings", {"UNDERCOVER": {"set": True, "hint": "never"}})              # the back-office: no .env there
    assert got() == "home"


def test_a_profile_with_accounts_cannot_be_always_undercover(tmpdb, pro):
    with pytest.raises(egress.Refused, match="has accounts"):
        egress.set_profile_wish(tmpdb, "pro", "always")
    with pytest.raises(egress.Refused, match="unknown internet exit"):
        egress.set_profile_wish(tmpdb, "pro", "sometimes")
    service._insert(tmpdb, "blank")
    assert egress.set_profile_wish(tmpdb, "blank", "always") == "proxy"


def test_a_schedule_without_a_choice_follows_the_profile_of_the_day(tmpdb, pro):
    sid = service.add_schedule(tmpdb, "pro", "read", cron="0 9 * * *")
    assert tmpdb.execute("select egress from schedules where id=?", (sid,)).fetchone()[0] == ""


def test_signing_in_again_is_possible_whatever_the_app_says(tmpdb, pro, monkeypatch):
    monkeypatch.setenv("UNDERCOVER", "always")
    monkeypatch.setattr(service, "wake", lambda *a: None)
    tid = service.reconnect_profile(tmpdb, "pro", "leboncoin.fr")["id"]
    assert cli.get_task(tmpdb, tid)["shared"] == 1


def test_a_masked_ip_asked_in_plain_words_never_leaves_through_this_pc(tmpdb, pro, monkeypatch):
    """It used to fall back to Auto with a note nobody reads."""
    monkeypatch.delenv("PROXY_HOST")
    ask = lambda way: orchestrator.read(tmpdb, "x", completer=lambda *a, **k: (json.dumps(
        {"tasks": [{"profile": "pro", "goal": "read the prices", "egress": way, "when": {"kind": "now"}}]}), {"ms": 1, "cost": 0}))["items"][0]
    it = ask("proxy")
    assert it["missing"] == ["a proxy in Settings"]
    with pytest.raises(service.Refused, match="a proxy in Settings"):
        orchestrator.create_item(tmpdb, it, "test")
    assert not tmpdb.execute("select 1 from tasks").fetchone()
    for way, stored in (("", "home"), ("backup", "backup"), ("home", "home")):   # nothing said: what the profile says
        egress.set_profile_wish(tmpdb, "pro", "never")
        tid = orchestrator.create_item(tmpdb, ask(way), "test")["id"]
        assert cli.get_task(tmpdb, tid)["egress"] == stored


def test_the_page_counts_the_pages_of_each_side(tmpdb, pro, web):
    from browsie import app
    tid = task(tmpdb)
    read(tid, LBC + "/a", *pages(6, "https://books.example/"))
    cli.cmd_jev(SimpleNamespace(id=tid, url=LBC + "/a", goal="write", links=None, pause="6-11", keep=True, budget=9, text_chars=100))
    t = app._enrich_tasks(tmpdb, tmpdb.execute(app._TASK_COLS + "where id=?", (tid,)))[0]
    assert (t["pages_home"], t["pages_proxy"]) == (2, 6)


def test_the_api_takes_the_words_of_the_app(tmpdb, pro):
    from fastapi import HTTPException
    from browsie import app
    assert app.put_undercover("pro", app.Undercover(choice="if-blocked")) == {"choice": "backup"}
    assert cli.get_task(tmpdb, app.create_task(app.NewTask(identity="pro", goal="g"))["id"])["egress"] == "backup"
    assert cli.get_task(tmpdb, app.create_task(app.NewTask(identity="pro", goal="g", egress="never"))["id"])["egress"] == "home"
    with pytest.raises(HTTPException):
        app.put_undercover("pro", app.Undercover(choice="always"))                             # it has accounts
    said = app.health()["undercover"]
    assert (said["choice"], said["proxy"]) == ("auto", True)


def test_a_run_that_may_use_the_accounts_keeps_other_runs_off_their_sites(tmpdb, pro):
    from browsie import launcher
    for wish, held in (("auto", {"leboncoin.fr"}), ("if-blocked", {"leboncoin.fr"}), ("always", set())):
        tid = task(tmpdb, sites=["leboncoin.fr", "books.example"], egress=wish)
        tmpdb.execute("update tasks set egress_used='proxy' where id=?", (tid,))
        assert launcher._holds(cli.get_task(tmpdb, tid), tmpdb) == held, wish


def test_settings_know_the_choice():
    assert settings.clean({"UNDERCOVER": "if-blocked"}) == {"UNDERCOVER": "if-blocked"}
    with pytest.raises(settings.Invalid):
        settings.clean({"UNDERCOVER": "maybe"})


# ---- both browsers live and go together -------------------------------------------------------------------------------

def test_both_browsers_go_with_the_task(tmpdb, pro, web):
    tid = task(tmpdb)
    read(tid, LBC + "/a", "https://books.example/1")
    t = cli.get_task(tmpdb, tid)
    names = {t["worker"], t["spare"]}
    assert len(names) == 2
    cli.set_status(tmpdb, tid, "termine")
    assert {r[0] for r in tmpdb.execute("select name from identities where desired='deleted' and purge=1")} == names


def test_the_waiting_undercover_browser_gives_its_memory_back(tmpdb, pro, web, monkeypatch):
    tid = task(tmpdb)
    read(tid, LBC + "/a", "https://books.example/1")                                          # ends with the account: undercover waits
    t = cli.get_task(tmpdb, tid)
    now = t["updated_at"]
    state = lambda n: tmpdb.execute("select desired from identities where name=?", (n,)).fetchone()[0]
    orphans.reap(tmpdb, now=now + 60, boot=0, held=set())
    assert state(t["spare"]) == "running"
    orphans.reap(tmpdb, now=now + orphans.SPARE_STOP + 60, boot=0, held=set())
    assert state(t["spare"]) == "stopped" and state(t["worker"]) == "running"
    read(tid, "https://books.example/2")
    assert state(t["spare"]) == "running"                                                      # started again for its next page


def test_one_command_at_a_time_drives_the_task_whichever_browser(tmpdb, pro, web, tmp_path, monkeypatch):
    import fcntl
    tid = task(tmpdb)
    read(tid, LBC + "/a", "https://books.example/1")
    t = cli.get_task(tmpdb, tid)
    monkeypatch.setattr(cli, "DATA", tmp_path / "d")
    (tmp_path / "d" / "locks").mkdir(parents=True)
    with open(tmp_path / "d" / "locks" / f"{t['spare']}.lock", "w") as other:
        fcntl.flock(other, fcntl.LOCK_EX)
        with pytest.raises(SystemExit, match="already driven"):
            cli._hold(egress.browsers_of(tmpdb, t))


def test_files_of_one_browser_are_found_from_the_other(tmp_path, monkeypatch):
    monkeypatch.setattr(media, "files_dir", lambda w: tmp_path / w)
    for w in ("a", "b"):
        (tmp_path / w).mkdir()
    (tmp_path / "a" / "pages.jsonl").write_text("new")
    (tmp_path / "a" / "photo.png").write_text("a")
    (tmp_path / "b" / "photo.png").write_text("b")
    (tmp_path / "a" / "key.txt").symlink_to("/etc/hostname")
    media.share_files("b", ["b", "a"])
    assert (tmp_path / "b" / "pages.jsonl").read_text() == "new" and (tmp_path / "b" / "photo.png").read_text() == "b"
    assert not (tmp_path / "b" / "key.txt").exists()                                           # a link is never followed


# ---- found by the independent check of 2026-12-30 -----------------------------------------------------------------------

def test_a_proxy_profile_never_follows_settings_to_this_pc(tmpdb, pro, web, monkeypatch):
    service._insert(tmpdb, "anon", proxy="residential")
    tmpdb.commit()
    monkeypatch.setenv("UNDERCOVER", "never")
    tid = service.add_task(tmpdb, "anon", "read", [])
    read(tid, "https://shop.example/1")
    t = cli.get_task(tmpdb, tid)
    assert t["egress_used"] == "proxy" and tmpdb.execute("select proxy from identities where name=?", (t["worker"],)).fetchone()[0]
    with pytest.raises(egress.Refused, match="created on the proxy"):
        egress.set_profile_wish(tmpdb, "anon", "never")


def test_a_task_running_before_the_update_gets_its_second_browser(tmpdb, pro, web):
    """Its undercover browser has the name the account's one gets now."""
    tid = task(tmpdb)
    service._insert(tmpdb, f"pro-t{tid}", "x", "pro", proxy="residential")
    tmpdb.execute("update tasks set worker=?, egress_used='proxy' where id=?", (f"pro-t{tid}", tid))
    tmpdb.commit()
    read(tid, LBC + "/a")
    t = cli.get_task(tmpdb, tid)
    assert (t["worker"], t["spare"]) == (f"pro-t{tid}-h", f"pro-t{tid}")
    assert (pro / t["worker"] / "Default" / "Cookies").exists()
    from browsie import reconciler
    assert reconciler.TASK_COPY.match(t["worker"])["task"] == str(tid)


def test_a_proxy_profile_back_from_never(tmpdb, pro, web):
    service._insert(tmpdb, "anon", proxy="residential")
    tmpdb.commit()
    tid = service.add_task(tmpdb, "anon", "read", [], egress="home")
    web.proxied = lambda cmd: bool(tmpdb.execute("select proxy from identities where name=?", (cmd[cmd.index("--name") + 1],)).fetchone()[0])
    read(tid, "https://shop.example/1")
    egress.rewish(tmpdb, cli.get_task(tmpdb, tid), "auto")
    read(tid, "https://shop.example/2")
    assert [s for s, _ in web.seen] == ["account", "undercover"]


def test_what_the_agent_calls_the_accounts_never_goes_undercover(tmpdb, pro, web):
    web.answer = lambda side, url: {"needs": "captcha"} if side == "account" else {"text": "ok"}
    tid = task(tmpdb)
    read(tid, LBC + "/my-prices", account=True)
    assert [s for s, _ in web.seen] == ["account"] and cli.get_task(tmpdb, tid)["status"] == "captcha"
    tid = task(tmpdb)
    read(tid, LBC + "/1")                                                                      # a public page: this one moved
    assert web.seen[-1][0] == "undercover"
    web.answer = lambda side, url: {"text": "ok"}
    read(tid, LBC + "/messages", account=True)
    assert web.seen[-1] == ("account", [LBC + "/messages"])


def test_a_site_moved_undercover_comes_home_when_the_limit_is_reached(tmpdb, pro, web, monkeypatch):
    web.answer = lambda side, url: {"needs": "captcha"} if side == "account" else {"text": "ok"}
    tid = task(tmpdb)
    read(tid, LBC + "/1")
    monkeypatch.setattr(egress, "_budget_spent", lambda: True)
    web.answer = lambda side, url: {"text": "ok"}
    read(tid, LBC + "/2")
    assert web.seen[-1] == ("account", [LBC + "/2"])


def test_after_an_action_its_site_is_read_where_the_action_was(tmpdb, pro, web):
    web.answer = lambda side, url: {"needs": "captcha"} if side == "account" else {"text": "ok"}
    tid = task(tmpdb)
    read(tid, LBC + "/1")
    web.answer = lambda side, url: {"text": "ok"}
    cli.cmd_jev(SimpleNamespace(id=tid, url=LBC + "/ad/3", goal="add to the basket", links=None, pause="6-11", keep=True, budget=9, text_chars=100))
    read(tid, LBC + "/basket")
    assert web.seen[-1] == ("account", [LBC + "/basket"])


def test_never_keeps_the_browser_of_the_account(tmpdb, pro, web):
    tid = task(tmpdb)
    read(tid, LBC + "/a", "https://books.example/1")
    t = cli.get_task(tmpdb, tid)
    home, under = service.home_copy(tmpdb, t), t["spare"]
    t = egress.rewish(tmpdb, t, "never")
    state = dict(tmpdb.execute("select name, desired from identities where parent='pro'").fetchall())
    assert state == {home: "running", under: "deleted"} and (t["worker"], t["spare"], t["egress_used"]) == (home, "", "home")


def test_a_refusing_site_goes_home_along_with_the_one_that_wants_a_login(tmpdb, pro, web):
    web.answer = lambda side, url: {"text": "ok"} if side == "account" else {"refused": "captcha"} if "bbb" in url else {"needs": "login"}
    tid = task(tmpdb)
    read(tid, "https://bbb.example/1", "https://aaa.example/1")
    assert web.seen[-1] == ("account", ["https://bbb.example/1", "https://aaa.example/1"]) and web.asked == []


def test_a_login_wall_undercover_on_a_site_paused_here_waits_for_nobody(tmpdb, pro, web, capsys):
    service.start_cooldown(tmpdb, "https://aaa.example/1", "x", 60)
    web.answer = lambda side, url: {"needs": "login"}
    tid = task(tmpdb)
    pages, end = cli.read_pages(cli.Browser(tmpdb, tid), ["https://aaa.example/1"], None)
    assert pages == [] and end["needs"] is None and "pause" in end["error"] and web.asked == []
    with pytest.raises(SystemExit, match="paused"):
        read(tid, "https://aaa.example/1")


def test_a_terminal_keeps_its_browser(tmpdb, pro, web):
    tid = task(tmpdb)
    read(tid, "https://books.example/1")
    db.add_event(tmpdb, tid, "note", "Terminal: ls")
    tmpdb.commit()
    read(tid, LBC + "/a")
    t = cli.get_task(tmpdb, tid)
    orphans.reap(tmpdb, now=t["updated_at"] + orphans.SPARE_STOP + 60, boot=0, held=set())
    assert tmpdb.execute("select desired from identities where name=?", (t["spare"],)).fetchone()[0] == "running"


def test_an_account_is_not_added_to_an_agent_that_is_always_undercover(tmpdb, pro):
    service._insert(tmpdb, "blank")
    egress.set_profile_wish(tmpdb, "blank", "always")
    with pytest.raises(service.Refused, match="always undercover"):
        service.set_accounts(tmpdb, "blank", ["vinted.fr"])


def test_schedules_made_before_the_setting_follow_it(tmpdb, pro):
    tmpdb.execute("alter table identities drop column egress")
    for way in ("auto", "home"):
        tmpdb.execute("insert into schedules (identity, goal, cron, egress, created_at) values ('pro', 'x', '0 9 * * *', ?, 0)", (way,))
    db.migrate(tmpdb)
    assert [r[0] for r in tmpdb.execute("select egress from schedules order by id")] == ["", "home"]
    db.migrate(tmpdb)
