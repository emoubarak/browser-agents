"""Which way a task leaves (egress.py): the rule, its record, a blank browser on the proxy (never the identity's
cookies), and the way back home when a page asks to log in."""
import json
from types import SimpleNamespace

import pytest

from browsie import cli, db, egress, service

REAL_REFUSES = egress.provider_refuses   # conftest replaces it for every test


@pytest.fixture(autouse=True)
def no_real_env(monkeypatch):
    """Never the instance's real .env (its PROXY_* would decide for the test)."""
    monkeypatch.setattr(egress, "load_env", lambda: None)


@pytest.fixture
def proxy_env(monkeypatch):
    for k, v in (("PROXY_HOST", "gw.example"), ("PROXY_USER", "u"), ("PROXY_PASS", "p")):
        monkeypatch.setenv(k, v)
    monkeypatch.delenv("PROXY_AUTO", raising=False)


@pytest.fixture
def profile(tmpdb, tmp_path, monkeypatch):
    monkeypatch.setattr(service, "PROFILES_DIR", tmp_path / "profiles")
    monkeypatch.setattr(service, "_slot_free", lambda port: True)
    service._insert(tmpdb, "pro")
    tmpdb.commit()
    (tmp_path / "profiles" / "pro" / "Default").mkdir(parents=True)
    (tmp_path / "profiles" / "pro" / "Default" / "Cookies").write_text("the identity's cookies")
    return tmp_path / "profiles"


def task(con, sites=(), **cols):
    tid = service.add_task(con, "pro", "lire", list(sites))
    for k, v in cols.items():
        con.execute(f"update tasks set {k}=? where id=?", (v, tid))
    con.commit()
    return con.execute("select * from tasks where id=?", (tid,)).fetchone()


# ---- the rule -------------------------------------------------------------------------------------------------------

def test_reads_without_an_account_go_through_the_proxy(tmpdb, profile, proxy_env):
    assert egress.decide(tmpdb, task(tmpdb, ["books.toscrape.com"]))[0] == "proxy"


def test_home_cases(tmpdb, profile, proxy_env, monkeypatch):
    tmpdb.execute("update identities set accounts=? where name='pro'", (json.dumps(["leboncoin.fr"]),))
    tmpdb.execute("update identities set sites=? where name='pro'", (json.dumps(["facebook.com"]),))
    tmpdb.commit()
    assert egress.decide(tmpdb, task(tmpdb, ["leboncoin.fr"], goal="lire mes annonces"))[0] == "home"   # its own account
    assert egress.decide(tmpdb, task(tmpdb, ["facebook.com"], goal="Vinted connecté ?"))[0] == "home"
    assert egress.decide(tmpdb, task(tmpdb, ["toscrape.com"]), mode="act")[0] == "home"
    assert egress.decide(tmpdb, task(tmpdb, ["toscrape.com"], shared=1))[0] == "home"
    assert egress.decide(tmpdb, task(tmpdb, ["toscrape.com"], egress="home"))[0] == "home"
    assert egress.decide(tmpdb, task(tmpdb, []))[0] == egress.PENDING              # nothing known: waits for a URL (M7)
    assert egress.decide(tmpdb, task(tmpdb, [], goal="lire sur toscrape.com"))[0] == "proxy"   # the goal names the site
    egress.learn_login("https://quotes.toscrape.com/login", "test")
    assert egress.decide(tmpdb, task(tmpdb, ["toscrape.com"]))[0] == "home"        # learned: asks to log in
    monkeypatch.setenv("PROXY_AUTO", "0")
    assert egress.decide(tmpdb, task(tmpdb, ["example.org"]))[0] == "home"


def test_a_refused_provider_sends_auto_home_but_never_an_explicit_proxy(tmpdb, profile, proxy_env, monkeypatch):
    monkeypatch.setattr(egress, "provider_refuses", lambda: "USER_RATE_LIMIT_EXCEEDED")
    way, why = egress.decide(tmpdb, task(tmpdb, ["github.com"]))
    assert way == "home" and "USER_RATE_LIMIT_EXCEEDED" in why
    assert egress.decide(tmpdb, task(tmpdb, ["github.com"], egress="proxy"))[0] == "proxy"   # asked: fails closed, not home


def test_asked_for_the_proxy_without_credentials_never_leaves_from_home(tmpdb, profile, monkeypatch):
    for k in ("PROXY_HOST", "PROXY_USER", "PROXY_PASS", "PROXY_CONFIGURED"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(egress, "load_env", lambda: None)
    with pytest.raises(egress.Refused):
        egress.decide(tmpdb, task(tmpdb, ["toscrape.com"], egress="proxy"))
    with pytest.raises(egress.Refused):
        service.add_task(tmpdb, "pro", "x", [], False, True, True)
    assert egress.decide(tmpdb, task(tmpdb, ["toscrape.com"]))[0] == "home"   # auto still falls back


def test_the_backoffice_accepts_a_proxy_task_from_the_flag_alone(tmpdb, profile, monkeypatch):
    """The back-office container gets PROXY_CONFIGURED from compose.yaml, never the credentials (2026-10-10: every
    « IP masquée (proxy) » task was refused there although .env had PROXY_*)."""
    for k in ("PROXY_HOST", "PROXY_USER", "PROXY_PASS"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("PROXY_CONFIGURED", "1")
    assert service.add_task(tmpdb, "pro", "x", [], egress="proxy")


def test_the_urls_of_the_call_count_when_the_task_names_no_site(tmpdb, profile, proxy_env):
    tmpdb.execute("update identities set accounts=? where name='pro'", (json.dumps(["leboncoin.fr"]),))
    tmpdb.commit()
    t = task(tmpdb, [], goal="lire mon compte")
    assert egress.decide(tmpdb, t, ["https://www.leboncoin.fr/ad/1"])[0] == "home"
    assert egress.decide(tmpdb, t, ["https://books.toscrape.com/"])[0] == "proxy"


# ---- what a proxied task runs on ------------------------------------------------------------------------------------

def test_a_proxied_task_gets_a_blank_browser_and_no_cookie_sync(tmpdb, profile, proxy_env):
    t = egress.ensure_decided(tmpdb, task(tmpdb, ["toscrape.com"]))
    assert t["egress_used"] == "proxy"
    note = tmpdb.execute("select message from events where task_id=? and kind='note'", (t["id"],)).fetchone()[0]
    assert note.startswith("Internet exit: undercover, residential proxy")
    row = service.ensure_worker(tmpdb, t)
    assert row["proxy"] == "residential"
    assert not (profile / row["name"] / "Default" / "Cookies").exists()            # nothing of the identity copied
    assert service._task_browsers(tmpdb, t["id"]) is None                          # no cookie sync either way
    assert service.sync_cookies_back(tmpdb, t["id"]).startswith("nothing")
    assert service.sync_cookies_forward(tmpdb, t["id"]) is None


def test_a_home_task_still_copies_the_profile(tmpdb, profile, proxy_env):
    tmpdb.execute("update identities set accounts=? where name='pro'", (json.dumps(["leboncoin.fr"]),))
    tmpdb.commit()
    t = egress.ensure_decided(tmpdb, task(tmpdb, ["leboncoin.fr"], goal="lire mes messages"))
    row = service.ensure_worker(tmpdb, t)
    assert t["egress_used"] == "home" and row["proxy"] == ""
    assert (profile / row["name"] / "Default" / "Cookies").read_text() == "the identity's cookies"


def test_an_action_goes_home_and_the_undercover_browser_waits(tmpdb, profile, proxy_env):
    t = egress.ensure_decided(tmpdb, task(tmpdb, ["toscrape.com"]))
    under = service.ensure_worker(tmpdb, t)["name"]
    form = ["https://quotes.toscrape.com/form"]
    t = egress.ensure_decided(tmpdb, cli.get_task(tmpdb, t["id"]), form, mode="act")
    assert t["egress_used"] == "home" and t["worker"] is None and t["spare"] == under
    home = service.ensure_worker(tmpdb, t)["name"]
    assert home != under and (profile / home / "Default" / "Cookies").exists()
    t = egress.ensure_decided(tmpdb, cli.get_task(tmpdb, t["id"]), form)              # the form is in that browser: a later read too
    assert t["egress_used"] == "home" and t["worker"] == home
    t = egress.ensure_decided(tmpdb, t, ["https://books.toscrape.org/"])              # another site: undercover again, same browser
    assert (t["egress_used"], t["worker"], t["spare"]) == ("proxy", under, home)


# ---- a page asks to log in on the blank browser ---------------------------------------------------------------------

def test_login_on_the_proxy_goes_home_without_notifying(tmpdb, profile, proxy_env, monkeypatch):
    t = egress.ensure_decided(tmpdb, task(tmpdb, ["toscrape.com"]))
    ident = service.ensure_worker(tmpdb, t)
    tmpdb.execute("update identities set desired='deleted' where name=?", (ident["name"],))
    tmpdb.commit()
    notified = []
    monkeypatch.setattr(cli, "notify", lambda *a, **k: notified.append(a))
    assert cli._leave_proxy(tmpdb, t["id"], ident, "https://quotes.toscrape.com/login")
    t = cli.get_task(tmpdb, t["id"])
    assert t["egress_used"] == "home" and t["status"] == "en_attente" and not notified
    assert "toscrape.com" in egress.login_sites()


def test_login_on_the_anon_profile_is_an_ordinary_hand_off(tmpdb, profile, proxy_env):
    service._insert(tmpdb, "anon", proxy="residential")
    tmpdb.commit()
    tid = service.add_task(tmpdb, "anon", "lire", ["toscrape.com"])
    ident = service.ensure_worker(tmpdb, tmpdb.execute("select * from tasks where id=?", (tid,)).fetchone())
    assert not cli._leave_proxy(tmpdb, tid, ident, "https://quotes.toscrape.com/login")


def test_cmd_read_rereads_from_the_login_page_at_home(tmpdb, profile, proxy_env, monkeypatch):
    t = task(tmpdb, ["toscrape.com"])
    rows = {"proxy": {"name": f"pro-t{t['id']}", "proxy": "residential", "parent": "pro"},
            "home": {"name": f"pro-t{t['id']}", "proxy": "", "parent": "pro"}}

    def prepare(con, tid, urls=None, mode="read", chosen=None):
        cur = egress.ensure_decided(con, cli.get_task(con, tid), urls, mode, chosen)
        return cur, rows[cur["egress_used"]], SimpleNamespace(close=lambda: None)
    reads = []

    def read(con, ident, tid, urls, **kw):
        reads.append((ident["proxy"], urls))
        if ident["proxy"]:
            assert cli._leave_proxy(con, tid, ident, urls[1])
            return [{"url": urls[0]}, {"url": urls[1], "needs": "login"}], {"needs": "login", "switched": "home", "unread": urls[1:]}
        return [{"url": u} for u in urls], {"needs": None}
    monkeypatch.setattr(cli, "_prepare", prepare)
    monkeypatch.setattr(cli, "execute_read", read)
    urls = ["https://quotes.toscrape.com/", "https://quotes.toscrape.com/login", "https://quotes.toscrape.com/page/2/"]
    cli.cmd_read(SimpleNamespace(id=t["id"], urls=urls, links=None, pause="6-11", scroll=0, text_chars=100,
                                 link_cards=False, images=False, click=None, page_data=False))
    assert reads == [("residential", urls), ("", urls[1:])]


def test_local_pages_are_no_site(tmpdb, profile, proxy_env):
    assert egress.task_sites(task(tmpdb, []), ["data:text/html,x", "about:blank"]) == []


def test_a_task_started_before_the_rule_keeps_its_home_copy(tmpdb, profile, proxy_env):
    """Review 2026-10-08: such a task was recorded 'proxy' while on a home copy, then stuck (worker cleared, copy kept)."""
    t = task(tmpdb, ["toscrape.com"])
    row = service.ensure_worker(tmpdb, t)                       # the old way: a copy of the profile, egress undecided
    assert row["proxy"] == "" and cli.get_task(tmpdb, t["id"])["egress_used"] == ""
    t = egress.ensure_decided(tmpdb, cli.get_task(tmpdb, t["id"]))
    assert t["egress_used"] == "proxy" and t["worker"] is None and t["spare"] == row["name"]   # kept: it goes undercover beside it
    t = egress.switch_home(tmpdb, t, "test")
    assert t["worker"] == row["name"] and not t["spare"]
    assert tmpdb.execute("select desired from identities where name=?", (row["name"],)).fetchone()[0] == "running"


def test_no_switch_while_another_command_drives_the_worker(tmpdb, profile, proxy_env, monkeypatch, tmp_path):
    import fcntl
    monkeypatch.setattr(cli, "DATA", tmp_path)
    t = egress.ensure_decided(tmpdb, task(tmpdb, ["toscrape.com"]))
    service.ensure_worker(tmpdb, t)
    (tmp_path / "locks").mkdir()
    lock = open(tmp_path / "locks" / f"pro-t{t['id']}-u.lock", "w")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)             # `admin run` holds it
    with pytest.raises(SystemExit, match="already driven"):
        cli._prepare(tmpdb, t["id"], mode="act")                # would send it home and drop the running copy
    assert cli.get_task(tmpdb, t["id"])["egress_used"] == "proxy"
    lock.close()


def test_the_site_learned_is_the_one_asked_not_the_sign_in_redirect(tmpdb, profile, proxy_env, monkeypatch):
    t = egress.ensure_decided(tmpdb, task(tmpdb, ["toscrape.com"]))
    ident = service.ensure_worker(tmpdb, t)
    monkeypatch.setattr(cli, "_handoff", lambda *a: pytest.fail("no hand-off on the proxy"))

    class Proc:
        stdout = iter([json.dumps({"page": 1, "url": "https://quotes.toscrape.com/x",
                                   "final_url": "https://accounts.google.com/signin", "needs": "login"}) + "\n",
                       json.dumps({"end": {"needs": "login"}}) + "\n"])
        def wait(self): return 0
    monkeypatch.setattr(cli, "_run_child", lambda cmd, **kw: Proc())
    pages, end = cli.execute_read(tmpdb, ident, t["id"], ["https://quotes.toscrape.com/x"], echo=False)
    assert end["switched"] == "home"
    assert egress.login_sites() == {"toscrape.com"}
    assert egress.forget_login("toscrape.com") and egress.login_sites() == set()


def test_login_on_a_task_asked_on_the_proxy_never_goes_home(tmpdb, profile, proxy_env):
    """The « proxy » box (egress=proxy, e.g. « Éphémère » + « proxy »): a login page is an ordinary hand-off, never
    a switch to this machine's IP."""
    t = egress.ensure_decided(tmpdb, task(tmpdb, ["toscrape.com"], egress="proxy"))
    ident = service.ensure_worker(tmpdb, t)
    assert not cli._leave_proxy(tmpdb, t["id"], ident, "https://quotes.toscrape.com/login")
    t = cli.get_task(tmpdb, t["id"])
    assert t["egress_used"] == "proxy" and t["worker"] == ident["name"]
    assert "toscrape.com" not in egress.login_sites()


def test_exec_refuses_a_task_on_its_profiles_own_browser(tmpdb, profile, proxy_env):
    tid = service.add_task(tmpdb, "pro", "lire", ["toscrape.com"], shared=True)
    with pytest.raises(SystemExit, match="--shared"):
        cli.cmd_exec(SimpleNamespace(id=tid, command=["--", "id"], timeout=5, max_chars=100))


def test_a_tunnel_error_is_not_the_providers_fault():
    """A dead site gives ERR_TUNNEL_CONNECTION_FAILED through the proxy (task 118, a .invalid host): the task goes home,
    but the provider is not marked failing for every task; an auth or quota refusal is."""
    from browsie import egress
    assert egress.site_side(egress.proxy_error("RuntimeError: net::ERR_TUNNEL_CONNECTION_FAILED"))
    assert not egress.site_side(egress.proxy_error("net::ERR_PROXY_AUTH_UNSUPPORTED"))
    assert not egress.site_side(egress.proxy_error("refused: USER_RATE_LIMIT_EXCEEDED"))


# ---- a site of the profile's accounts: scouted on the proxy first (task 215) ---------------------------------------

def test_an_account_site_is_read_with_the_account_but_many_pages_undercover(tmpdb, profile, proxy_env):
    """A logged-out page can differ without saying so (prices, a feed): a few pages of a site the profile has an account on are
    read with it. BATCH pages at once, or pages the agent calls public, go undercover, in parallel (task 215)."""
    tmpdb.execute("update identities set sites=? where name='pro'", (json.dumps(["leboncoin.fr"]),))
    tmpdb.commit()
    many = [f"https://www.leboncoin.fr/recherche?page={i}" for i in range(egress.BATCH)]
    t = task(tmpdb, [], goal="Trouve moi des PC fixes en vente sur leboncoin.fr")
    assert egress.decide(tmpdb, t, many[:-1])[0] == "home" and egress.decide(tmpdb, t, many)[0] == "proxy"
    assert egress.decide(tmpdb, t, many[:1], public=True)[0] == "proxy" and egress.decide(tmpdb, t, many, public=False)[0] == "home"
    for goal in ("Poste l'annonce de mon compte leboncoin.fr", "Publie l'annonce des rayneo de mon leboncoin sur leboncoin.fr",
                 "regarde mes messages sur leboncoin.fr", "[test] leboncoin.fr connecté ?"):
        t = task(tmpdb, [], goal=goal)
        assert egress.decide(tmpdb, t, many)[0] == "home", goal
        assert egress.decide(tmpdb, t, many, public=True)[0] == "proxy", goal          # its public part, said by the agent
        assert egress.decide(tmpdb, t, many, mode="act", public=True)[0] == "home", goal
    assert egress.decide(tmpdb, task(tmpdb, [], goal="une montre connectée sur leboncoin.fr"), many)[0] == "proxy"
    egress.learn_login("https://www.leboncoin.fr/x", "test")                     # learned: home, no scout
    assert egress.decide(tmpdb, task(tmpdb, [], goal="PC sur leboncoin.fr"), many)[0] == "home"


def _attach_stub(monkeypatch, answer):
    """browser-attach replaced: `answer(urls)` gives the pages it reads; every call's URLs are recorded."""
    calls = []

    def run(cmd, **kw):
        urls = cmd[cmd.index("--read") + 1:]
        calls.append(urls)
        lines = [json.dumps({"page": i + 1, **p}) + "\n" for i, p in enumerate(answer(urls))] + [json.dumps({"end": {"shot": "s.jpg"}}) + "\n"]
        return SimpleNamespace(stdout=iter(lines), wait=lambda: 0)
    monkeypatch.setattr(cli, "_run_child", run)
    monkeypatch.setattr(cli, "_attach_cmd", lambda *a: ["browser-attach"])
    return calls


def _scout_task(tmpdb, monkeypatch):
    tmpdb.execute("update identities set sites=? where name='pro'", (json.dumps(["leboncoin.fr"]),))
    tmpdb.commit()
    many = [f"https://www.leboncoin.fr/{i}" for i in range(egress.BATCH)]
    t = egress.ensure_decided(tmpdb, task(tmpdb, ["leboncoin.fr"], goal="PC sur leboncoin.fr"), many)
    assert t["egress_used"] == "proxy"
    return t, service.ensure_worker(tmpdb, t)


def test_the_scout_reads_one_page_then_the_rest_in_parallel(tmpdb, profile, proxy_env, monkeypatch):
    t, ident = _scout_task(tmpdb, monkeypatch)
    calls = _attach_stub(monkeypatch, lambda urls: [{"url": u, "text": "ok"} for u in urls])
    urls = [f"https://www.leboncoin.fr/recherche?page={i}" for i in range(1, 6)]
    pages, end = cli.execute_read(tmpdb, ident, t["id"], urls, echo=False)
    assert calls == [urls[:1], urls[1:]]                                          # the scout alone, then the rest at once
    assert [p["url"] for p in pages] == urls and [p["page"] for p in pages] == [1, 2, 3, 4, 5]
    notes = [r[0] for r in tmpdb.execute("select message from events where task_id=? and kind='note'", (t["id"],))]
    assert any(n.startswith(egress.SCOUTED + "leboncoin.fr ") for n in notes)
    calls.clear()
    cli.execute_read(tmpdb, ident, t["id"], urls, echo=False)                    # scouted once per task
    assert calls == [urls]


def test_a_login_wall_on_the_scout_sends_only_this_task_home(tmpdb, profile, proxy_env, monkeypatch):
    t, ident = _scout_task(tmpdb, monkeypatch)
    monkeypatch.setattr(cli, "_handoff", lambda *a: pytest.fail("no hand-off: the profile is logged in"))
    calls = _attach_stub(monkeypatch, lambda urls: [{"url": u, "needs": "login"} for u in urls])
    urls = [f"https://www.leboncoin.fr/messages?{i}" for i in range(3)]
    pages, end = cli.execute_read(tmpdb, ident, t["id"], urls, echo=False)
    assert calls == [urls[:1]]                                                    # one page hit the wall, not three
    assert end["switched"] == "home" and end["unread"] == urls
    assert cli.get_task(tmpdb, t["id"])["egress_used"] == "home"
    assert egress.login_sites() == set()                                          # never learned for every task


def test_the_user_moves_a_home_task_to_the_proxy(tmpdb, profile, proxy_env):
    t = egress.ensure_decided(tmpdb, task(tmpdb, ["toscrape.com"], egress="home"))
    row = service.ensure_worker(tmpdb, t)
    t = egress.rewish(tmpdb, cli.get_task(tmpdb, t["id"]), "auto")
    assert t["egress"] == "auto" and t["worker"] == row["name"]                     # nothing lost: the next page decides
    t = egress.ensure_decided(tmpdb, t)
    assert t["egress_used"] == "proxy" and t["spare"] == row["name"]
    under = service.ensure_worker(tmpdb, t)["name"]
    t = egress.rewish(tmpdb, cli.get_task(tmpdb, t["id"]), "never")                 # never: its undercover browser goes
    assert t["egress"] == "home" and t["worker"] == row["name"] and not t["spare"]
    assert tmpdb.execute("select desired from identities where name=?", (under,)).fetchone()[0] == "deleted"
    assert egress.ensure_decided(tmpdb, t)["egress_used"] == "home"
    with pytest.raises(egress.Refused):
        egress.rewish(tmpdb, task(tmpdb, ["toscrape.com"], shared=1), "proxy")


def test_a_consigne_on_an_ended_task_decides_its_way_out_again(tmpdb, profile, proxy_env, monkeypatch):
    """Task 215: ended at home, its consigne « utilise le proxy pour paralléliser » ran at home again."""
    tmpdb.execute("update identities set sites=? where name='pro'", (json.dumps(["leboncoin.fr"]),))
    tmpdb.commit()
    t = task(tmpdb, ["leboncoin.fr"], goal="PC sur leboncoin.fr", egress_used="home", status="termine", worker="pro-t1")
    service.request_followup(tmpdb, t["id"], "va jusqu'au bout", engine="sonnet")
    t = cli.get_task(tmpdb, t["id"])
    assert t["egress_used"] == "" and t["worker"] is None and t["launch"] == "demandee"
    many = [f"https://www.leboncoin.fr/{i}" for i in range(egress.BATCH)]
    assert egress.ensure_decided(tmpdb, t, many)["egress_used"] == "proxy"
    kept = task(tmpdb, ["leboncoin.fr"], egress="home", egress_used="home", status="termine")   # asked home: kept
    service.request_followup(tmpdb, kept["id"], "encore", engine="sonnet")
    assert cli.get_task(tmpdb, kept["id"])["egress_used"] == "home"


def test_out_in_a_launched_run_goes_to_the_tasks_files(tmpdb, profile, proxy_env, monkeypatch, tmp_path):
    from browsie import media
    monkeypatch.setenv("BROWSIE_AGENT", "1")
    monkeypatch.setattr(cli, "DATA", tmp_path / "data")
    monkeypatch.setattr(media, "files_dir", lambda worker: tmp_path / "relay" / worker / "files")
    t = egress.ensure_decided(tmpdb, task(tmpdb, ["toscrape.com"]))
    ident = service.ensure_worker(tmpdb, t)
    monkeypatch.setattr(cli, "_prepare", lambda con, tid, urls=None, mode="read", chosen=None: (cli.get_task(con, tid), ident,
                                                                                   SimpleNamespace(close=lambda: None)))
    _attach_stub(monkeypatch, lambda urls: [{"url": u, "text": "x" * 50} for u in urls])
    a = SimpleNamespace(id=t["id"], urls=["https://books.toscrape.com/1", "https://books.toscrape.com/2"], links=None,
                        pause="6-11", scroll=0, text_chars=100, link_cards=False, images=False, click=None,
                        page_data=False, out="pages.jsonl", cached=0)
    cli.cmd_read(a)
    cli.cmd_read(a)                                                               # appended, not replaced
    lines = (tmp_path / "relay" / ident["name"] / "files" / "pages.jsonl").read_text().splitlines()
    assert len(lines) == 4 and json.loads(lines[0])["text"] == "x" * 50
    a.out = "/home/user/.ssh/id_ed25519"                                         # a path of this machine: refused
    with pytest.raises(SystemExit, match="nom de fichier seul"):
        cli.cmd_read(a)


def test_a_captcha_kept_on_every_proxy_ip_is_read_on_the_logged_in_profile(tmpdb, profile, proxy_env, monkeypatch):
    """Task 217: logged out, Leboncoin challenges search pages from 20 on; the logged-in profile reads them."""
    t, ident = _scout_task(tmpdb, monkeypatch)
    tmpdb.execute("insert into events (task_id, ts, kind, message) values (?, 0, 'note', ?)",
                  (t["id"], egress.SCOUTED + "leboncoin.fr se lit"))
    tmpdb.commit()
    monkeypatch.setattr(cli, "_handoff", lambda *a: pytest.fail("no human: the profile is logged in"))
    deep = "https://www.leboncoin.fr/recherche?page=25"
    _attach_stub(monkeypatch, lambda urls: [{"url": u, **({"refused": "captcha"} if u == deep else {"text": "ok"})} for u in urls])
    urls = ["https://www.leboncoin.fr/recherche?page=2", deep]
    pages, end = cli.execute_read(tmpdb, ident, t["id"], urls, echo=False)
    assert end["switched"] == "home" and end["unread"] == [deep]
    assert cli.get_task(tmpdb, t["id"])["egress_used"] == "home" and egress.login_sites() == set()
    # a site without an account: one refused page among others is that page's problem (#124); all of them, it is tried at home once
    asked = []
    monkeypatch.setattr(cli, "_handoff", lambda *a: asked.append(a[3]))
    for cols, all_refused, moved in (({}, False, None), ({}, True, "home"), ({"quiet": 1}, True, None), ({"egress": "proxy"}, True, None)):
        t2 = egress.ensure_decided(tmpdb, task(tmpdb, ["toscrape.com"], **cols))
        _attach_stub(monkeypatch, lambda urls: [{"url": u, **({"refused": "captcha"} if all_refused or u.endswith("x") else {"text": "ok"})} for u in urls])
        pages, end = cli.execute_read(tmpdb, service.ensure_worker(tmpdb, t2), t2["id"], ["https://toscrape.com/x", "https://toscrape.com/y"], echo=False)
        assert asked == [] and end.get("switched") == moved and pages[0]["refused"] == "captcha", (cols, all_refused)


def test_a_launched_run_never_takes_a_task_off_the_proxy(tmpdb, profile, proxy_env, monkeypatch):
    """Review 2026-10-17: rewish wrote egress before switch_home's last lock read it."""
    masked = egress.ensure_decided(tmpdb, task(tmpdb, ["toscrape.com"], egress="proxy"))
    home = egress.ensure_decided(tmpdb, task(tmpdb, ["toscrape.com"], egress="home"))
    monkeypatch.setenv("BROWSIE_AGENT", "1")
    monkeypatch.setenv("BROWSIE_LAUNCHED", str(masked["id"]))
    for wish in ("home", "auto"):
        with pytest.raises(egress.Refused):
            egress.rewish(tmpdb, cli.get_task(tmpdb, masked["id"]), wish)
    assert cli.get_task(tmpdb, masked["id"])["egress_used"] == "proxy"
    with pytest.raises(egress.Refused, match="own task"):                    # another task's way out
        egress.rewish(tmpdb, cli.get_task(tmpdb, home["id"]), "auto")
    monkeypatch.setenv("BROWSIE_LAUNCHED", str(home["id"]))
    with pytest.raises(egress.Refused, match="Never"):                       # the user's choice, until they write again (« use the proxy »)
        egress.rewish(tmpdb, cli.get_task(tmpdb, home["id"]), "auto")
    db.add_event(tmpdb, home["id"], "consigne", "use the proxy")
    assert egress.rewish(tmpdb, cli.get_task(tmpdb, home["id"]), "auto")["egress"] == "auto"


def test_an_action_on_a_blank_by_design_profile_keeps_its_way(tmpdb, profile, proxy_env):
    service._insert(tmpdb, "anon", proxy="residential")
    tmpdb.commit()
    tid = service.add_task(tmpdb, "anon", "lire", ["toscrape.com"])
    assert egress.decide(tmpdb, cli.get_task(tmpdb, tid), mode="act")[0] == "proxy"
    eph = service.add_task(tmpdb, service.EPHEMERAL, "remplir un formulaire", ["toscrape.com"])
    assert egress.decide(tmpdb, cli.get_task(tmpdb, eph), mode="act")[0] == "proxy"


def test_an_automatic_proxied_task_holds_its_account_sites(tmpdb, profile, proxy_env):
    from browsie import launcher
    tmpdb.execute("update identities set sites=? where name='pro'", (json.dumps(["leboncoin.fr"]),))
    tmpdb.commit()
    t = task(tmpdb, ["leboncoin.fr", "toscrape.com"], egress_used="proxy")
    assert launcher._holds(t, tmpdb) == {"leboncoin.fr"}                         # may fall back home there
    assert launcher._holds(task(tmpdb, ["leboncoin.fr"], egress="proxy", egress_used="proxy"), tmpdb) == set()


def test_account_goal_false_positives():
    for goal in ("envoie-moi la liste des PC", "réponds en tableau", "un poste fixe gamer pas cher", "PC pour le poste de travail"):
        assert not egress.ACCOUNT_GOAL.search(goal), goal
    for goal in ("Poste l'annonce de mon compte", "poster un fil", "réponds aux messages", "envoie le message au vendeur"):
        assert egress.ACCOUNT_GOAL.search(goal), goal
    # the same in English: first-person account phrases and login checks only
    for goal in ("find cheap PCs on leboncoin.fr", "read the posts about my city", "send me the list of laptops", "tweet counts per day"):
        assert not egress.ACCOUNT_GOAL.search(goal), goal
    for goal in ("read my messages on leboncoin.fr", "check my own account", "is Vinted logged in?", "am I still logged in on x.com", "am I logged in on vinted"):
        assert egress.ACCOUNT_GOAL.search(goal), goal


# ---- a --proxy profile: the way out its worker really has (#67) ------------------------------------------------------

@pytest.fixture
def anon(tmpdb, profile, proxy_env):
    """A profile made with `--proxy residential` that holds a login of its own, and a site it has an account on."""
    service._insert(tmpdb, "anon", proxy="residential")
    tmpdb.execute("update identities set accounts=? where name='anon'", (json.dumps(["leboncoin.fr"]),))
    tmpdb.commit()
    (profile / "anon" / "Default").mkdir(parents=True)
    (profile / "anon" / "Default" / "Cookies").write_text("the anon identity's cookies")
    return profile


def anon_task(con, sites=("toscrape.com",), **cols):
    tid = service.add_task(con, "anon", "lire", list(sites))
    for k, v in cols.items():
        con.execute(f"update tasks set {k}=? where id=?", (v, tid))
    con.commit()
    return con.execute("select * from tasks where id=?", (tid,)).fetchone()


def notes(con, tid):
    return [r[0] for r in con.execute("select message from events where task_id=? and kind='note' order by id", (tid,))]


def test_egress_home_on_a_proxy_profile_really_leaves_from_the_machine(tmpdb, anon):
    """Task 764: `--egress home` on a `--proxy` profile wrote « IP de la machine » and left through the proxy (203.0.113.13
    against the machine's 203.0.113.10): ensure_worker took the profile's own proxy over the task's choice."""
    t = egress.ensure_decided(tmpdb, anon_task(tmpdb, egress="home"))
    assert t["egress_used"] == "home"
    row = service.ensure_worker(tmpdb, t)
    assert row["proxy"] == ""                                                       # the browser has no proxy: this machine's IP
    assert not (anon / row["name"] / "Default" / "Cookies").exists()               # a blank copy: the identity never shows this IP
    assert service._task_browsers(tmpdb, t["id"]) is None                           # and no cookie goes back to the profile
    assert service.sync_cookies_back(tmpdb, t["id"]).startswith("nothing")
    assert service.sync_cookies_forward(tmpdb, t["id"]) is None
    assert any("this PC's IP" in n and "blank browser" in n for n in notes(tmpdb, t["id"]))


@pytest.mark.parametrize("why", ["account goal", "login site", "auto off", "shared"])
def test_a_proxy_profile_stays_on_the_proxy_whatever_the_rule_says(tmpdb, anon, monkeypatch, why):
    """Only an explicit `--egress home` takes a task off a `--proxy` profile's proxy. Every other case the rule sends home
    (an account goal, a site that asks for a login, PROXY_AUTO=0, --shared) used to write « IP de la machine » on a
    worker that left through the proxy anyway: the record now says what really happens."""
    cols = {}
    if why == "account goal":
        cols = {"goal": "lire mes annonces"}
    elif why == "login site":
        egress.learn_login("https://quotes.toscrape.com/login", "test")
    elif why == "auto off":
        monkeypatch.setenv("PROXY_AUTO", "0")
    else:
        cols = {"shared": 1}
    sites = ("leboncoin.fr",) if why == "account goal" else ("toscrape.com",)
    t = egress.ensure_decided(tmpdb, anon_task(tmpdb, sites, **cols))
    assert t["egress_used"] == "proxy"
    row = service.ensure_worker(tmpdb, t)
    assert row["proxy"] == "residential"
    assert "residential proxy" in notes(tmpdb, t["id"])[-1] and "this PC's IP" not in notes(tmpdb, t["id"])[-1]


def test_a_task_with_no_url_yet_on_a_proxy_profile_is_not_left_pending(tmpdb, anon):
    """`attente` means a provisional copy of the profile that may go home: not for a profile that never shows this IP."""
    t = egress.ensure_decided(tmpdb, anon_task(tmpdb, ()))
    assert t["egress_used"] == "proxy"
    row = service.ensure_worker(tmpdb, t)
    assert row["proxy"] == "residential" and not (anon / row["name"] / "Default" / "Cookies").exists()


def test_a_proxy_profile_without_a_configured_proxy_refuses_instead_of_saying_home(tmpdb, anon, monkeypatch):
    for k in ("PROXY_HOST", "PROXY_USER", "PROXY_PASS"):
        monkeypatch.delenv(k)
    with pytest.raises(egress.Refused, match="--egress home"):
        egress.decide(tmpdb, anon_task(tmpdb))
    assert egress.decide(tmpdb, anon_task(tmpdb, egress="home"))[0] == "home"          # the explicit choice still goes


def test_a_shared_task_cannot_ask_home_on_a_proxy_profile(tmpdb, anon):
    """The profile's own browser is the one on the proxy: nothing to copy and send home."""
    with pytest.raises(service.Refused, match="proxy"):
        service.add_task(tmpdb, "anon", "lire", ["toscrape.com"], shared=True, egress="home")


def test_the_worker_found_against_the_record(tmpdb, anon):
    """A worker whose own way out (its `proxy` column, what its container is given) differs from the task's record: a
    task that asked for it is refused, an automatic one gets its record corrected and says so."""
    t = egress.ensure_decided(tmpdb, anon_task(tmpdb, egress="home"))
    leaking = {"name": "anon-t1", "proxy": "residential"}
    with pytest.raises(egress.Refused, match="asked for"):
        egress.check_worker(tmpdb, t, leaking)
    auto = anon_task(tmpdb, egress_used="home")
    fixed = egress.check_worker(tmpdb, auto, leaking)
    assert fixed["egress_used"] == "proxy" and "residential proxy" in notes(tmpdb, auto["id"])[-1]
    assert egress.check_worker(tmpdb, t, {"name": "x", "proxy": ""}) is t                  # agrees: nothing written


def test_the_measured_exit_ip_goes_in_the_timeline_once(tmpdb, anon):
    t = egress.ensure_decided(tmpdb, anon_task(tmpdb, egress="home"))
    home, proxied = {"name": "anon-t1", "proxy": ""}, {"name": "anon-t1", "proxy": "residential"}
    egress.note_measured(tmpdb, t["id"], home, "203.0.113.10", True)
    egress.note_measured(tmpdb, t["id"], home, "203.0.113.10", True)                    # same again: no second line
    assert notes(tmpdb, t["id"])[-1] == "Internet exit measured: 203.0.113.10 (this PC's IP)"
    assert sum(n.startswith("Internet exit measured") for n in notes(tmpdb, t["id"])) == 1
    egress.note_measured(tmpdb, t["id"], proxied, "203.0.113.13", False)
    assert notes(tmpdb, t["id"])[-1] == "Internet exit measured: 203.0.113.13 (residential proxy)"
    egress.note_measured(tmpdb, t["id"], home, "203.0.113.13", False)                    # no proxy on it, yet not the machine's IP
    assert "WARNING" in notes(tmpdb, t["id"])[-1] and "203.0.113.13" in notes(tmpdb, t["id"])[-1]
    egress.note_measured(tmpdb, t["id"], home, None, False)                               # nothing measured: nothing written
    assert len(notes(tmpdb, t["id"])) == 4


def test_a_read_and_a_step_write_the_ip_their_browser_was_measured_with(tmpdb, anon, monkeypatch):
    """#67: browser-attach says the exit IP (`egress` of a read's end line, `ip` of a step) for a home worker too, and the
    timeline carries it: « Sortie mesurée : ... (IP de la machine) » instead of the intention alone."""
    t = egress.ensure_decided(tmpdb, anon_task(tmpdb, egress="home"))
    ident = service.ensure_worker(tmpdb, t)
    assert ident["proxy"] == ""
    monkeypatch.setattr(cli, "_attach_cmd", lambda *a: ["browser-attach"])
    lines = [json.dumps({"page": 1, "url": "https://api.ipify.org/", "text": "ok"}) + "\n",
             json.dumps({"end": {"egress": "203.0.113.10", "egress_home": True}}) + "\n"]
    monkeypatch.setattr(cli, "_run_child", lambda cmd, **kw: SimpleNamespace(stdout=iter(lines), wait=lambda: 0))
    cli.execute_read(tmpdb, ident, t["id"], ["https://api.ipify.org/"], echo=False)
    assert notes(tmpdb, t["id"])[-1] == "Internet exit measured: 203.0.113.10 (this PC's IP)"
    step = json.dumps({"status": "done", "url": "https://api.ipify.org/", "actions": [], "text": "", "ip": "203.0.113.10",
                       "ip_home": True})
    monkeypatch.setattr(cli, "_run_child", lambda cmd, **kw: SimpleNamespace(
        communicate=lambda: (step + "\n", ""), terminate=lambda: None))
    cli.execute_step(tmpdb, ident, t["id"], "https://api.ipify.org/", "lire")
    assert sum(n.startswith("Internet exit measured") for n in notes(tmpdb, t["id"])) == 1                  # same IP: said once
    jev = json.loads(tmpdb.execute("select message from events where task_id=? and kind='jev'", (t["id"],)).fetchone()[0])
    assert jev["ip"] == "203.0.113.10"
    # a measurement that says nothing (offline: no `ip`, or the machine's address could not be told) writes nothing
    step = json.dumps({"status": "done", "url": "https://x/", "actions": [], "text": "", "ip": "9.9.9.9", "ip_home": None})
    cli.execute_step(tmpdb, ident, t["id"], "https://x/", "lire")
    assert sum(n.startswith("Internet exit measured") for n in notes(tmpdb, t["id"])) == 1


# ---- the review of #67: rows written before it, and the locks that were missing ---------------------------------------

def test_a_row_from_before_the_fix_does_not_leave_from_the_machine_after_a_purge(tmpdb, anon):
    """An automatic task of a --proxy profile recorded `egress_used = home` by the old rule (account goal, learned login site,
    PROXY_AUTO=0, --shared); its copy was purged and the task reopened: the new copy is on the proxy, and the record says so."""
    t = anon_task(tmpdb, egress_used="home", worker=None)
    row = service.ensure_worker(tmpdb, t)
    assert row["proxy"] == "residential" and not (anon / row["name"] / "Default" / "Cookies").exists()
    t = egress.check_worker(tmpdb, cli.get_task(tmpdb, t["id"]), row)
    assert t["egress_used"] == "proxy" and "residential proxy" in notes(tmpdb, t["id"])[-1]


def test_a_shared_task_of_a_proxy_profile_is_refused_without_a_proxy_configured(tmpdb, anon, monkeypatch):
    for k in ("PROXY_HOST", "PROXY_USER", "PROXY_PASS"):
        monkeypatch.delenv(k)
    with pytest.raises(egress.Refused, match="--egress home"):
        egress.decide(tmpdb, anon_task(tmpdb, shared=1))


def test_switch_home_never_takes_an_automatic_task_off_a_proxy_profile(tmpdb, anon):
    t = egress.ensure_decided(tmpdb, anon_task(tmpdb))
    with pytest.raises(egress.Refused, match="a --proxy profile"):
        egress.switch_home(tmpdb, t, "essai")
    home = egress.ensure_decided(tmpdb, anon_task(tmpdb, egress="home"))
    assert egress.switch_home(tmpdb, home, "choisi")["egress_used"] == "home"        # the user's own choice still goes


def test_a_task_recorded_home_on_the_proxy_is_put_right_by_the_user(tmpdb, anon):
    """Task 764's state: egress=home, egress_used=home, a worker with the proxy. `admin task egress N home` did nothing."""
    t = anon_task(tmpdb, egress="home", egress_used="home")
    tmpdb.execute("update tasks set worker=? where id=?", (f"anon-t{t['id']}", t["id"]))
    service._insert(tmpdb, f"anon-t{t['id']}", "", "anon", proxy="residential")
    tmpdb.commit()
    t = egress.rewish(tmpdb, cli.get_task(tmpdb, t["id"]), "home")
    assert t["worker"] is None and t["egress_used"] == ""
    assert tmpdb.execute("select desired from identities where name=?", (f"anon-t{t['id']}",)).fetchone()[0] == "deleted"
    tmpdb.execute("delete from identities where name=?", (f"anon-t{t['id']}",))   # the reconciler took it away (cli._prepare waits for it)
    tmpdb.commit()
    t = egress.ensure_decided(tmpdb, t)
    assert t["egress_used"] == "home" and service.ensure_worker(tmpdb, t)["proxy"] == ""


# ---- is the login good? said on the page « Undercover » --------------------------------------------------------------

@pytest.mark.parametrize("answer,ok,text,fix", [
    ((200, "OK"), True, "Connected", ""), ((407, "NO_USER"), False, "Login or password not recognized", "login"), ((407, "TRAFFIC_EXHAUSTED"), False, "No gigabytes left", "topup"),
    ((407, "SOMETHING_NEW"), False, "Refused by your provider", "provider"), ((407, ""), False, "Refused by your provider", "provider"), ((503, "NO_RAY"), False, "No address in this country right now", "country"),
    ((502, "Bad Gateway"), False, "Your provider answers with an error", "wait"), ((403, ""), False, "Your provider answers with an error", "wait"), ((0, ""), False, "Your provider does not answer", "wait")])
def test_a_login_just_saved_is_tried(tmp_path, monkeypatch, proxy_env, answer, ok, text, fix):
    monkeypatch.setattr("browsie.runtime.DATA", tmp_path)
    asked = []
    monkeypatch.setattr(egress, "_ask_provider", lambda: asked.append(1) or answer)
    assert not egress.check_provider(tmp_path) and not asked             # nobody waits: nothing leaves this computer
    egress.ask_check(tmp_path)
    assert egress.provider_state(tmp_path)["checking"]
    assert egress.check_provider(tmp_path) and len(asked) == 1
    assert egress.provider_state(tmp_path) == {"checking": False, "ok": ok, "text": text, "fix": fix}
    assert not egress.check_provider(tmp_path, now=egress.time.time() + 60)
    assert egress.check_provider(tmp_path, now=egress.time.time() + 700) is not ok   # a refusal is asked again by itself (a top-up), a yes is not
    monkeypatch.setenv("UNDERCOVER", "never")
    assert not egress.check_provider(tmp_path, now=egress.time.time() + 9000)        # never used: never asked


def test_a_failure_met_by_a_task_is_said_for_what_it_is(tmp_path, monkeypatch):
    monkeypatch.setattr("browsie.runtime.DATA", tmp_path)
    egress.note_proxy_failure("net::ERR_PROXY_CONNECTION_FAILED")
    assert egress.provider_state(tmp_path)["text"] == "Your provider does not answer"


def test_no_answer_is_never_taken_for_a_yes(tmp_path, monkeypatch, proxy_env):
    monkeypatch.setattr("browsie.runtime.DATA", tmp_path)
    said = [(0, ""), (407, "NO_USER"), (503, "NO_RAY")]
    monkeypatch.setattr(egress, "_ask_provider", lambda: said.pop(0))
    egress.ask_check(tmp_path)
    egress.check_provider(tmp_path)
    assert REAL_REFUSES() == "NO_USER"                                   # asked for real, not read from the file
    (tmp_path / "proxy-probe.json").unlink()
    assert REAL_REFUSES() == "" and not egress.provider_state(tmp_path)["ok"]   # not the account: tasks go on, the page says it


def test_the_try_goes_the_way_the_pages_will(monkeypatch, proxy_env):
    """The same login, country and range of ports; only a 2xx is a yes, and what is no proxy is no answer."""
    import base64, socket, threading
    srv = socket.create_server(("127.0.0.1", 0))
    answers = [b"HTTP/1.1 407 NO_USER\r\n\r\n", b"HTTP/1.1 200 OK\r\n\r\n", b"HTTP/1.1 503 NO_RAY\r\n\r\n", b"SSH-2.0-x\r\n", b""]
    real, asked, heard = socket.create_connection, [], []
    def serve():
        for a in answers:
            c, _ = srv.accept()
            heard.append(c.recv(500)), c.sendall(a), c.close()
    threading.Thread(target=serve, daemon=True).start()
    monkeypatch.setattr(socket, "create_connection", lambda where, timeout: asked.append(where) or real(srv.getsockname(), timeout))
    monkeypatch.setenv("PROXY_PARAMS", "__cr.be;sessttl.120")
    assert [egress._ask_provider() for _ in answers] == [(407, "NO_USER"), (200, "OK"), (503, "NO_RAY"), (0, ""), (0, "")]
    assert all(h == "gw.example" and 10000 <= p <= 19999 for h, p in asked)
    assert base64.b64encode(b"u__cr.be;sessttl.120:p") in heard[0]
    srv.close()
    assert egress._ask_provider() == (0, "")
