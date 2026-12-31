"""Which account a request means, and where a new one goes (logins.py)."""
import json

import pytest

from browsie import db, logins, service


@pytest.fixture
def con(tmpdb):
    service.ensure_default(tmpdb)
    return tmpdb


def account(con, identity, site, handle="", client=None):
    if not con.execute("select 1 from identities where name=?", (identity,)).fetchone():
        service._insert(con, identity)
    have = json.loads(con.execute("select accounts from identities where name=?", (identity,)).fetchone()[0])
    con.execute("update identities set accounts=? where name=?", (json.dumps([*have, site]), identity))
    if client is not None:
        con.execute("update identities set client=? where name=?", (client, identity))
    if handle:
        logins.note(con, identity, site, handle)
    con.commit()


@pytest.fixture
def two(con):
    account(con, "browsie", "clipfeed.test", "@lea_cooks")
    account(con, "browsie", "northbay.test")
    account(con, "browsie-2", "clipfeed.test", "@lea_laughs", client="")
    return con


@pytest.mark.parametrize("text, identity", [
    ("post hello on clipfeed as @lea_laughs", "browsie-2"), ("Post hello with lea_cooks", "browsie"),
    ("on clipfeed.test, log in as @lea_cooks", "browsie"), ("download my northbay invoice", "browsie")])
def test_the_account_the_words_name_is_the_one(two, text, identity):
    assert logins.choose(two, text)["identity"] == identity


def test_two_accounts_and_no_name_is_a_question_never_a_guess(two):
    got = logins.choose(two, "Post hello on Clipfeed")
    assert got["identity"] == "" and {a["handle"] for a in got["choices"]} == {"@lea_cooks", "@lea_laughs"}


def test_a_request_with_no_site_we_know_needs_no_account(two):
    assert logins.choose(two, "find a used bike under 300 euros in Paris") == {"identity": "", "why": "", "choices": [], "new": None, "said": False}


def test_an_unknown_name_on_a_known_site_is_a_new_account(two):
    got = logins.choose(two, "post hello on clipfeed as @lea_sings")
    assert got["identity"] == "" and got["new"] == {"site": "clipfeed.test", "handle": "@lea_sings"}


def test_a_client_leads_to_its_own_account_and_never_to_another_ones(con):
    account(con, "paul-bakery", "clipfeed.test", "@paulbakery", client="Paul Bakery")
    account(con, "nora-yoga", "clipfeed.test", "@norayoga", client="Nora Yoga")
    account(con, "nora-yoga", "x.com", "@nora", client="Nora Yoga")
    assert logins.choose(con, "Post « open on Sunday » on clipfeed for Paul Bakery")["identity"] == "paul-bakery"
    got = logins.choose(con, "post hello on X for Paul Bakery")
    assert got["identity"] == "" and got["new"]["client"] == "Paul Bakery"


def test_an_agent_made_before_accounts_is_shown_as_a_client(con):
    account(con, "headcoin", "x.com")
    assert [(a["client"], a["site"]) for a in logins.accounts(con)] == [("headcoin", "x.com")]
    assert logins.choose(con, "reply on X with headcoin")["identity"] == "headcoin"


@pytest.mark.parametrize("text, site, named", [
    ("post on X", "x.com", True), ("a 3 x 2 grid", "x.com", False), ("on twitter", "x.com", True), ("see x.com/foo", "x.com", True),
    ("on TikTok", "tiktok.com", True), ("read www.tiktok.com/@a", "tiktok.com", True), ("tiktokers", "tiktok.com", False),
    ("mytiktok.com", "tiktok.com", False)])
def test_a_site_is_known_by_the_name_people_use(text, site, named):
    assert logins.names_site(text, site) is named


def test_a_second_account_of_a_site_gets_its_own_browser_and_a_client_never_shares_one(con):
    assert logins.space_for(con, "clipfeed.test", "lea_cooks") == "browsie"
    account(con, "browsie", "clipfeed.test")
    assert logins.space_for(con, "clipfeed.test", "@lea_laughs") == "browsie-2"
    assert logins.space_for(con, "x.com", "@lea") == "browsie"
    assert logins.space_for(con, "x.com", "@paul", "Paul Bakery") == "paul-bakery"
    assert logins.space_for(con, "tiktok.com", "", "paul bakery") == "paul-bakery"   # same client, no account there yet
    assert logins.space_for(con, "x.com", "@paul2", "Paul Bakery") == "paul-bakery-2"
    assert con.execute("select desired from identities where name='paul-bakery'").fetchone()[0] == "sleeping"   # nothing starts for it


def test_what_a_person_wrote_is_not_changed_by_a_page(con):
    assert logins.note(con, "browsie", "x.com", "me", "said") and not logins.note(con, "browsie", "x.com", "@else", "page")
    assert logins.note(con, "browsie", "x.com", "@mine", "human") and not logins.note(con, "browsie", "x.com", "@other", "page")
    assert con.execute("select handle from logins").fetchone()[0] == "@mine"
    assert logins.clean("me@site.com") == "me@site.com" and logins.clean(" @ ") == ""


# ---- a request, from its words to its task -----------------------------------------------------------------------------

def ask(con, text, go=True, profile=""):
    from browsie import orchestrator
    aid = orchestrator.add(con, text, "the back-office", {"go": go})
    con.execute("update asks set status='en_cours' where id=?", (aid,))
    con.commit()
    orchestrator.process(aid, completer=lambda h, m, u: (json.dumps({"tasks": [{"goal": text, "profile": profile, "engine": "none", "when": {"kind": "now"}}]}), {}))
    return orchestrator.get(con, aid)


def identity_of(con, a):
    return con.execute("select identity from tasks where id=?", (a["created"][0]["id"],)).fetchone()[0]


def test_a_request_starts_by_itself_on_the_account_it_names(two):
    a = ask(two, "Post hello on clipfeed as @lea_laughs", profile="browsie")   # the reader's own idea does not count
    assert a["status"] == "creee" and identity_of(two, a) == "browsie-2"


def test_which_account_is_one_tap_then_it_starts(two):
    from browsie import app, orchestrator
    a = ask(two, "Post hello on clipfeed")
    assert a["status"] == "prete" and a["plan"]["items"][0]["missing"] == ["which account"] and not a["created"]
    with pytest.raises(service.Refused, match="not one of the choices"):
        orchestrator.choose_account(two, a["id"], 0, "someone-else")
    with pytest.raises(service.Refused, match="which account"):
        orchestrator.create_item(two, a["plan"]["items"][0], "the back-office")
    got = app.pick_ask_account(a["id"], app.PickAccount(item=0, identity="browsie-2"))
    assert got["status"] == "creee" and identity_of(two, got) == "browsie-2"


def test_a_new_account_gets_its_browser_when_the_task_is_made_not_before(two):
    from browsie import orchestrator
    a = ask(two, "Post hello on clipfeed as @lea_sings", go=False)
    assert not two.execute("select 1 from logins where handle='@lea_sings'").fetchone()
    orchestrator.create(two, a["id"], "the back-office")
    who = identity_of(two, orchestrator.get(two, a["id"]))
    assert who not in ("browsie", "browsie-2")
    assert two.execute("select handle, source from logins where identity=?", (who,)).fetchone()[:] == ("@lea_sings", "said")


def test_the_name_of_an_account_is_written_from_the_app(two):
    from fastapi import HTTPException

    from browsie import app
    assert app.name_account("browsie", "northbay.test", app.AccountName(handle="gertrude"))["handle"] == "@gertrude"
    assert ("northbay.test", "@gertrude") in {(a["site"], a["handle"]) for a in app.accounts()}
    with pytest.raises(HTTPException):
        app.name_account("browsie", "elsewhere.test", app.AccountName(handle="x"))


# ---- the @ the page shows ------------------------------------------------------------------------------------------------

def page(who, url="https://clipfeed.test/home"):
    return {"url": url, "final_url": url, "signed_in_as": who}


def test_the_account_a_page_shows_is_learned_and_the_wrong_one_is_said(two):
    from browsie import cli
    tid = service.add_task(two, "browsie", "get my invoice")
    assert cli.note_accounts(two, tid, [page("@gertrude", "https://www.northbay.test/")]) == ""
    assert two.execute("select handle, source from logins where site='northbay.test'").fetchone()[:] == ("@gertrude", "page")
    logins.note(two, "browsie", "clipfeed.test", "@lea_cooks", "said")
    assert cli.note_accounts(two, tid, [page("@LEA_cooks")]) == ""
    said = cli.note_accounts(two, tid, [page("@lea_laughs")])
    assert "signed in as @lea_laughs" in said and "for @lea_cooks" in said and f"task set {tid} login" in said
    assert two.execute("select handle from logins where identity='browsie' and site='clipfeed.test'").fetchone()[0] == "@lea_cooks"


def test_an_email_and_an_at_name_are_two_names_of_nobody_can_tell(two):
    logins.note(two, "browsie", "clipfeed.test", "@lea_cooks", "human")
    assert logins.wrong_account(two, "browsie", "clipfeed.test", "lea@mail.test") == ""


def test_adding_an_account_opens_its_sign_in_and_the_second_one_gets_its_own_browser(con):
    from fastapi import HTTPException

    from browsie import app
    one = app.add_account(app.NewAccount(site="https://clipfeed.test/login", handle="lea_cooks"))
    two = app.add_account(app.NewAccount(site="clipfeed.test", handle="@lea_laughs"))
    assert (one["identity"], two["identity"]) == ("browsie", "browsie-2") and one["id"] != two["id"]
    assert con.execute("select status, identity from tasks where id=?", (two["id"],)).fetchone()[:] == ("login", "browsie-2")
    for bad in ({"site": "clipfeed.test", "handle": "lea_cooks"}, {"site": "not a site"}):
        with pytest.raises(HTTPException):
            app.add_account(app.NewAccount(**bad))


def test_the_tasks_of_a_client_are_those_of_all_its_browsers(con):
    from browsie import app
    app.add_account(app.NewAccount(site="clipfeed.test", handle="@paul", client="Paul Bakery"))
    app.add_account(app.NewAccount(site="clipfeed.test", handle="@paul2", client="paul bakery"))
    app.add_account(app.NewAccount(site="clipfeed.test", handle="@lea"))
    assert {t["identity"] for t in app.tasks(client="Paul Bakery")} == {"paul-bakery", "paul-bakery-2"}
    assert {t["identity"] for t in app.tasks(client="")} == {"browsie"} and app.tasks(client="nobody") == []
    app.set_client("browsie", app.ClientLabel(client="  Me  "))
    assert {t["identity"] for t in app.tasks(client="me")} == {"browsie"}


def test_a_name_with_spaces_stays_as_it_is():
    assert logins.clean("  Paul Bakery  Paris ") == "Paul Bakery Paris" and logins.clean("lea") == "@lea" and logins.clean(" @ ") == ""


def test_the_list_shows_the_last_one_touched_first_and_goes_on_from_there(con):
    from browsie import app
    from browsie.db import connect
    ids = [service.add_task(con, "browsie", f"goal {n}", created_by="backoffice") for n in range(4)]
    for n, at in zip(ids, (40, 10, 30, 30)):
        con.execute("update tasks set updated_at=? where id=?", (at, n))
    con.commit()
    order = [ids[0], ids[3], ids[2], ids[1]]
    assert [t["id"] for t in app.tasks(recent=True)] == order
    assert [t["id"] for t in app.tasks(recent=True, limit=2)] + [t["id"] for t in app.tasks(recent=True, limit=2, before_id=order[1])] == order


def test_removing_an_account_signs_out_or_drops_the_browser_opened_for_it(con):
    from browsie import app
    app.add_account(app.NewAccount(site="clipfeed.test", handle="@lea"))
    app.add_account(app.NewAccount(site="other.test", handle="@lea"))
    second = app.add_account(app.NewAccount(site="clipfeed.test", handle="@two"))["identity"]
    with pytest.raises(service.Refused):   # its sign-in is still open
        service.forget_account(con, "browsie", "clipfeed.test")
    con.execute("update tasks set status='annulee'")
    con.commit()
    app.remove_account("browsie", "clipfeed.test")
    r = con.execute("select forget, desired, accounts from identities where name='browsie'").fetchone()
    assert r["forget"] == '["clipfeed.test"]' and r["desired"] == "running" and "clipfeed.test" not in r["accounts"]
    app.remove_account(second, "clipfeed.test")
    assert con.execute("select desired from identities where name=?", (second,)).fetchone()[0] == "deleted"
    assert [(a["site"], a["handle"]) for a in logins.accounts(con) if a["state"] != "leaving"] == [("other.test", "@lea")]
    assert [a["state"] for a in logins.accounts(con) if a["site"] == "clipfeed.test"] == ["leaving"]   # said until it is true


def test_the_prompt_names_the_accounts_of_the_browser_even_with_braces(con):
    logins.note(con, "browsie", "clipfeed.test", "@lea_{x}", "human")
    said = logins.told(con, "browsie")
    assert "clipfeed.test: @lea_{x}" in said.format() and logins.told(con, "nobody") == ""


def test_telegram_asks_which_account_and_the_tap_starts_the_task(con, monkeypatch):
    import json
    import time

    from browsie import orchestrator, telegram
    app_accounts = [("browsie", "@lea_cooks"), ("browsie-2", "@lea_laughs")]
    service.create_profile(con, "browsie-2")
    con.execute("update identities set client='' where name='browsie-2'")
    for n, h in app_accounts:
        logins.note(con, n, "clipfeed.test", h, "human")
    item = {"identity": "browsie", "goal": "Post it on clipfeed", "sites": [], "launch": "", "launch_label": "", "shared": False, "quiet": False, "egress": "",
            "decision": "", "cron": "", "run_at": None, "when": "now", "notes": [], "missing": [orchestrator.WHICH], "account": "",
            "choices": [a for a in logins.accounts(con) if a["site"] == "clipfeed.test"], "new_account": None, "depth": "normal"}
    con.execute("insert into asks (text, source, status, plan, created_at, updated_at) values ('Post it on clipfeed','Telegram','prete',?,?,?)",
                (json.dumps({"items": [item], "note": ""}), time.time(), time.time()))
    con.commit()
    text, kb = telegram.ask_view(con, 1)
    assert "Which account?" in text and [b["text"] for row in kb for b in row][:2] == ["@lea_cooks · clipfeed.test", "@lea_laughs · clipfeed.test"]
    monkeypatch.setattr(telegram, "_ctx", {})
    telegram.on_tap(con, {}, "aP", ["1", "0", "1"])
    it = orchestrator.get(con, 1)["plan"]["items"][0]
    assert it["identity"] == "browsie-2" and not it["choices"] and orchestrator.WHICH not in it["missing"]
    assert telegram._pname("browsie-2") == "Browsie"


from test_select_dom import chrome  # noqa: E402,F401  (the headless Chrome fixture)


def test_sign_out_removes_one_site_and_leaves_the_others(con, chrome):
    from browsie.cdp import CDP
    port, _ = chrome
    c = CDP(port)
    c.call("Storage.setCookies", cookies=[{"name": "sid", "value": "1", "domain": d, "path": "/", "secure": True, "expires": 4e9}
                                          for d in (".clipfeed.test", "www.clipfeed.test", ".other.test")])
    con.execute("update identities set forget='[\"clipfeed.test\"]', sites='[\"clipfeed.test\",\"other.test\"]' where name='browsie'")
    service.sign_out(con, "browsie", port)
    left = {k["domain"] for k in c.call("Storage.getCookies")["cookies"]}
    c.close()
    r = con.execute("select forget, sites from identities where name='browsie'").fetchone()
    assert left == {".other.test"} and tuple(r) == ("[]", '["other.test"]')


def test_reddit_names_keep_their_own_shape(con):
    assert logins.clean("u/lea_restores") == logins.clean("@u/lea_restores") == logins.clean("/u/lea_restores") == "u/lea_restores"
    assert logins.same("@lea_restores", "u/Lea_Restores") and not logins.same("u/lea", "u/leo")


# ---- the traps of 31/12/2026: who the words talk about is not who they act as -------------------------------------------

@pytest.fixture
def clients(con):
    account(con, "browsie", "clipfeed.test", "@lea_cooks", client="")
    account(con, "paul-bakery", "clipfeed.test", "@paulbakery", client="Paul Bakery")
    account(con, "nora-yoga", "clipfeed.test", "@nora.yoga", client="Nora Yoga")
    return con


@pytest.mark.parametrize("text, identity", [
    ("For Paul Bakery, reply to the comment of @nora.yoga on clipfeed", "paul-bakery"),
    ("As Paul Bakery, send a message to @nora.yoga on clipfeed", "paul-bakery"),
    ("reply to @bob on clipfeed for Paul Bakery", "paul-bakery"), ("reply to @bob on clipfeed as @nora.yoga", "nora-yoga"),
    ("from my @lea_cooks account, follow @nora.yoga on clipfeed", "browsie"),
    ("for Paul Bakery post on clipfeed as @nora.yoga", ""), ("like the last post of @lea_cooks on clipfeed", ""),
    ("share the photo with @paulbakery on clipfeed", ""), ("write the same as @nora.yoga on clipfeed", ""), ("follow @bob on clipfeed", "")])
def test_the_one_they_write_to_is_not_the_account_to_use(clients, text, identity):
    got = logins.choose(clients, text)
    assert got["identity"] == identity and bool(got["choices"]) == (not identity) and not got["new"], got


@pytest.mark.parametrize("text", ["reply to @bob on clipfeed", "send a message to @bob on clipfeed", "read the last posts from @nasa on clipfeed",
                                  "chat with @bob on clipfeed", "make a video like @nasa on clipfeed", "post the same photo as @nasa on clipfeed"])
def test_a_stranger_is_never_taken_for_a_new_account(con, text):
    account(con, "browsie", "clipfeed.test", "@lea_cooks", client="")
    got = logins.choose(con, text)
    assert got["identity"] == "browsie" and not got["new"]


@pytest.mark.parametrize("text, identity", [
    ("find work in Paris", ""), ("compare the MacBook Pro prices", ""), ("find a laptop for work", ""), ("find the price of headcoin", ""),
    ("on pro, post hello on X", "pro"), ("post hello on X for headcoin", "headcoin"), ("post hello on X with headcoin", "headcoin")])
def test_an_older_agent_called_like_a_common_word_is_not_picked_by_it(con, text, identity):
    for n in ("pro", "work", "headcoin"):
        account(con, n, "x.com")
    got = logins.choose(con, text)
    assert got["identity"] == identity and not (got["choices"] and not identity)


def test_a_browser_that_holds_both_sites_is_offered_once(con):
    for n in ("pro", "work"):
        account(con, n, "clipfeed.test")
        account(con, n, "tiktok.com")
    assert [a["identity"] for a in logins.choose(con, "post on clipfeed and tiktok")["choices"]] == ["pro", "work"]


def test_no_reader_overrules_the_account_the_words_name(two):
    a = ask(two, "post hello on clipfeed as @lea_laughs", profile="ephemere")
    assert identity_of(two, a) == "browsie-2"
    assert identity_of(two, ask(two, "read the best posts on clipfeed", profile="ephemere")) == "ephemere"


def test_removing_never_deletes_an_agent_the_person_made_nor_one_with_planned_tasks(con):
    account(con, "headcoin", "x.com")
    account(con, "paul-bakery", "clipfeed.test", client="Paul Bakery")
    con.execute("update identities set desired='stopped' where name='headcoin'")
    service.add_schedule(con, "paul-bakery", "read the comments", "0 9 * * *")
    for n, site in (("headcoin", "x.com"), ("paul-bakery", "clipfeed.test")):
        service.forget_account(con, n, site)
        assert con.execute("select desired from identities where name=?", (n,)).fetchone()[0] == "running"
    assert json.loads(con.execute("select forget from identities where name='headcoin'").fetchone()[0]) == ["#stopped", "x.com"]


def test_a_run_does_not_click_on_a_page_signed_in_as_someone_else(con, chrome, monkeypatch):
    from browsie import cli
    from browsie.cdp import CDP
    port, _ = chrome
    account(con, "browsie", "clipfeed.test")
    tid = service.add_task(con, "browsie", "post hello")
    c = CDP(port)
    tab = c.call("Target.createTarget", url="about:blank")["targetId"]
    c.close()
    monkeypatch.setenv("BROWSIE_AGENT", "1")
    monkeypatch.setattr(service, "site_of", lambda u: "clipfeed.test")
    page = CDP(port, target=tab)
    page.call("Runtime.evaluate", expression="document.body.innerHTML = '<header>Signed in as @other</header>'")
    page.close()
    t = cli.get_task(con, tid)
    cli.right_account(con, t, {"cdp_port": port}, tab)   # nobody said whose browser it is
    con.execute("delete from logins")
    logins.note(con, "browsie", "clipfeed.test", "@lea", "human")
    with pytest.raises(SystemExit, match="signed in as @other, and this task is for @lea"):
        cli.right_account(con, t, {"cdp_port": port}, tab)


def test_a_browser_still_waking_up_is_asked_again_and_is_no_error(con):
    con.execute("update identities set forget='[\"clipfeed.test\"]' where name='browsie'")
    service.sign_out(con, "browsie", 1)   # nobody listens there
    assert con.execute("select forget from identities where name='browsie'").fetchone()[0] == '["clipfeed.test"]'


def test_browsie_is_never_offered_twice(con):
    """31/12/2026: five accounts of one site are five browsers, and the phone listed « Browsie » five times."""
    from browsie import telegram
    account(con, "browsie", "clipfeed.test", "@lea_cooks", client="")
    account(con, "browsie-2", "clipfeed.test", "@lea_travels", client="")
    account(con, "browsie-2", "other.test", client="")
    account(con, "paul-bakery", "clipfeed.test", "@paulbakery", client="Paul Bakery")
    assert [logins.told_apart(con, n) for n in ("browsie", "browsie-2", "paul-bakery")] == ["Browsie", "@lea_travels, other.test", "Paul Bakery"]
    labels = [b["text"] for row in telegram.pick_profile(con)[1] for b in row]
    assert labels.count("Browsie") == 1 and "@lea_travels, other.test" in labels


def test_an_old_name_still_leads_to_the_browser(con):
    """31/12/2026: a dozen scripts said « recherche » when its accounts moved to Browsie."""
    account(con, "browsie", "clipfeed.test", "@lea_cooks", client="")
    service.note_renamed(con, "older", "recherche")
    service.note_renamed(con, "recherche", "browsie")
    for name in ("recherche", "older", "Recherche"):
        tid = service.add_task(con, name, "read the comments", quiet=True, created_by="backoffice")
        assert con.execute("select identity from tasks where id=?", (tid,)).fetchone()[0] == "browsie"
    with pytest.raises(service.Refused):
        service.delete_profile(con, "recherche")   # an old name never deletes the browser it leads to
    account(con, "recherche", "other.test", client="")
    assert service.now_called(con, "recherche") == "recherche"   # one that really has the name wins
    with pytest.raises(service.Refused):
        service.add_task(con, "nobody", "read", quiet=True, created_by="backoffice")
