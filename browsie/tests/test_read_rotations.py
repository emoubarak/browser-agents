"""How many times `admin read` loads a page the site refuses (#70). On the residential proxy a refused page is loaded
again on a new exit IP, up to IP_ROTATIONS (3) more times: four loads of a protected site where a test meant one. The
cap is now an option of the read (`--rotations N`, `--no-rotate`), and a test task (`--quiet`) never swaps by default."""
import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace
from urllib.request import urlopen

import pytest

from browsie import cli, egress, service


@pytest.fixture(autouse=True)
def stealth_on(attach, monkeypatch):
    """These tests exercise the default swaps: stealth mode on (opt-in since 23/12/2026)."""
    monkeypatch.setenv("STEALTH", "1")
    monkeypatch.setattr(attach, "ROTATIONS", 3)


# ---- bin/browser-attach: a local page that always says « Access Denied », its loads counted by the server ---------------

@pytest.fixture
def denied_site():
    hits = []

    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            hits.append(self.path)
            body = b"<html><body><h1>Access Denied</h1></body></html>"
            self.send_response(403)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass
    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}/", hits
    srv.shutdown()


def _read(attach, monkeypatch, url, rotations=None, rotate=True):
    """read_at on a stand-in browser that really fetches the page (so the server counts), with an IP swap that is counted
    too. Returns (record, needs, swaps)."""
    page = {}

    def load(session, u, timeout=15.0):
        try:
            page["text"] = urlopen(u, timeout=5).read().decode()
        except Exception as exc:   # an HTTP 403 raises, its body is the page
            page["text"] = getattr(exc, "read", lambda: b"")().decode()
    swaps = []
    monkeypatch.setattr(attach, "pace", lambda u, gap, egress=None: 0)
    monkeypatch.setattr(attach, "load", load)
    monkeypatch.setattr(attach, "visible_text", lambda s: page["text"])
    monkeypatch.setattr(attach, "probe", lambda s: {})
    monkeypatch.setattr(attach, "clear_challenge", lambda s: "captcha")
    monkeypatch.setattr(attach, "refuse_consent", lambda s: None)
    monkeypatch.setattr(attach, "is_pdf", lambda s: False)
    monkeypatch.setattr(attach, "mark_visit", lambda *a, **k: None)
    monkeypatch.setattr(attach, "keep_page", lambda *a, **k: None)
    monkeypatch.setattr(attach, "read_page", lambda *a, **k: {"url": url, "title": "", "text": page["text"], "links": None, "images": None})
    a = SimpleNamespace(pause=(0, 0), click=None, links=None, text_chars=100, link_cards=False, images=False, scroll=0,
                        page_data=False, task=1)
    if rotations is not None:
        a.rotations = rotations
    rec, needs = attach.read_at(a, "s", url, 1, rotate=(lambda: swaps.append(1) or "203.0.113.9") if rotate else None)
    return rec, needs, len(swaps)


def test_a_refused_page_is_loaded_four_times_by_default(attach, monkeypatch, denied_site):
    """The behaviour the ticket measured, kept for the reads that want it: the first load plus IP_ROTATIONS (3) swaps."""
    url, hits = denied_site
    rec, needs, swaps = _read(attach, monkeypatch, url)
    assert needs == "blocked" and len(hits) == 4 and swaps == 3 and rec["rotations"] == 3
    assert rec["rotations_max"] == 3   # still refused with every swap spent: the line says so


def test_no_swap_loads_a_refused_page_once_and_says_so(attach, monkeypatch, denied_site):
    url, hits = denied_site
    rec, needs, swaps = _read(attach, monkeypatch, url, rotations=0)
    assert needs == "blocked" and len(hits) == 1 and swaps == 0
    assert "rotations" not in rec and rec["rotations_max"] == 0 and rec["needs"] == "blocked"


def test_a_cap_of_n_swaps_loads_n_plus_one_times(attach, monkeypatch, denied_site):
    url, hits = denied_site
    rec, needs, swaps = _read(attach, monkeypatch, url, rotations=1)
    assert len(hits) == 2 and swaps == 1 and rec["rotations"] == 1 and rec["rotations_max"] == 1


def test_the_environment_still_sets_the_default_cap(attach, monkeypatch, denied_site):
    url, hits = denied_site
    monkeypatch.setattr(attach, "ROTATIONS", 0)   # IP_ROTATIONS=0, read at import: the old workaround keeps working
    rec, needs, swaps = _read(attach, monkeypatch, url)
    assert len(hits) == 1 and swaps == 0 and rec["rotations_max"] == 0


def test_a_page_that_loads_says_nothing_about_swaps(attach, monkeypatch):
    page = {"text": "Bonjour"}
    monkeypatch.setattr(attach, "pace", lambda u, gap, egress=None: 0)
    monkeypatch.setattr(attach, "load", lambda s, u, timeout=15.0: None)
    monkeypatch.setattr(attach, "visible_text", lambda s: page["text"])
    monkeypatch.setattr(attach, "probe", lambda s: {})
    monkeypatch.setattr(attach, "refuse_consent", lambda s: None)
    monkeypatch.setattr(attach, "is_pdf", lambda s: False)
    monkeypatch.setattr(attach, "mark_visit", lambda *a, **k: None)
    monkeypatch.setattr(attach, "keep_page", lambda *a, **k: None)
    monkeypatch.setattr(attach, "read_page", lambda *a, **k: {"url": "https://x.fr/", "title": "", "text": "Bonjour", "links": None, "images": None})
    a = SimpleNamespace(pause=(0, 0), click=None, links=None, text_chars=100, link_cards=False, images=False, scroll=0,
                        page_data=False, task=1, rotations=0)
    rec, needs = attach.read_at(a, "s", "https://x.fr/", 1, rotate=lambda: pytest.fail("no swap for a page that loads"))
    assert needs is None and "rotations_max" not in rec and "rotations" not in rec


def test_off_the_proxy_there_is_nothing_to_swap_and_nothing_to_say(attach, monkeypatch, denied_site):
    url, hits = denied_site
    rec, needs, swaps = _read(attach, monkeypatch, url, rotate=False)   # this machine's IP: no relay to ask
    assert needs == "blocked" and len(hits) == 1 and "rotations_max" not in rec


def test_the_command_line_of_browser_attach_takes_the_option(attach, monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["browser-attach", "--help"])
    with pytest.raises(SystemExit):
        attach.main()
    assert "--rotations" in capsys.readouterr().out


# ---- admin read: the option, and the default of a test task ---------------------------------------------------------

@pytest.fixture
def proxied(tmpdb, tmp_path, monkeypatch):
    monkeypatch.setattr(egress, "load_env", lambda: None)
    for k, v in (("PROXY_HOST", "gw.example"), ("PROXY_USER", "u"), ("PROXY_PASS", "p")):
        monkeypatch.setenv(k, v)
    monkeypatch.setattr(service, "PROFILES_DIR", tmp_path / "profiles")
    monkeypatch.setattr(service, "_slot_free", lambda port: True)
    service._insert(tmpdb, "pro")
    tmpdb.commit()
    return tmpdb


def _task(con, quiet=False, goal="lire", sites=("books.toscrape.com",)):
    tid = service.add_task(con, "pro", goal, list(sites), False, quiet)
    con.execute("update tasks set egress_used='proxy' where id=?", (tid,))
    con.commit()
    return tid, service.ensure_worker(con, con.execute("select * from tasks where id=?", (tid,)).fetchone())


def _commands(monkeypatch, pages=None):
    """browser-attach replaced: the command lines it was started with."""
    cmds = []

    def run(cmd, **kw):
        cmds.append(cmd)
        urls = cmd[cmd.index("--read") + 1:]
        lines = [json.dumps({"page": i + 1, "url": u, "text": "ok"}) + "\n" for i, u in enumerate(urls)]
        return SimpleNamespace(stdout=iter(lines + [json.dumps({"end": {}}) + "\n"]), wait=lambda: 0, returncode=0)
    monkeypatch.setattr(cli, "_run_child", run)
    return cmds


def _rot(cmd):
    return next((c.split("=", 1)[1] for c in cmd if c.startswith("--rotations=")), None)


URLS = ["https://books.toscrape.com/", "https://books.toscrape.com/catalogue/page-2.html"]


def test_a_test_task_never_swaps_ips_unless_told_to(proxied, monkeypatch):
    """CLAUDE.md: a bot-protected site is touched at most once per test, and a test is a `--quiet` task."""
    cmds = _commands(monkeypatch)
    tid, ident = _task(proxied, quiet=True)
    cli.execute_read(proxied, ident, tid, URLS, echo=False)
    assert _rot(cmds[-1]) == "0"
    cli.execute_read(proxied, ident, tid, URLS, echo=False, rotations=2)   # asked: the option wins over the test default
    assert _rot(cmds[-1]) == "2"


def test_a_real_task_keeps_the_swaps_by_default(proxied, monkeypatch):
    cmds = _commands(monkeypatch)
    tid, ident = _task(proxied, quiet=False)
    cli.execute_read(proxied, ident, tid, URLS, echo=False)
    assert _rot(cmds[-1]) is None   # nothing passed: IP_ROTATIONS of the environment (3) decides, as before
    cli.execute_read(proxied, ident, tid, URLS, echo=False, rotations=0)
    assert _rot(cmds[-1]) == "0"


def test_stealth_off_never_swaps_by_default(proxied, monkeypatch):
    """IP rotation is opt-in: with STEALTH unset a real task gets --rotations=0 unless it asks."""
    monkeypatch.delenv("STEALTH", raising=False)
    cmds = _commands(monkeypatch)
    tid, ident = _task(proxied, quiet=False)
    cli.execute_read(proxied, ident, tid, URLS, echo=False)
    assert _rot(cmds[-1]) == "0"
    cli.execute_read(proxied, ident, tid, URLS, echo=False, rotations=2)
    assert _rot(cmds[-1]) == "2"   # an explicit ask still wins


def test_the_scout_page_is_capped_too(proxied, monkeypatch):
    """A site of the profile's accounts is scouted: its first page is read alone, then the rest. Both carry the cap."""
    proxied.execute("update identities set sites=? where name='pro'", (json.dumps(["leboncoin.fr"]),))
    proxied.commit()
    cmds = _commands(monkeypatch)
    tid, ident = _task(proxied, quiet=True, goal="PC sur leboncoin.fr", sites=("leboncoin.fr",))
    urls = [f"https://www.leboncoin.fr/recherche?page={i}" for i in range(1, 4)]
    cli.execute_read(proxied, ident, tid, urls, echo=False)
    assert len(cmds) == 2 and [_rot(c) for c in cmds] == ["0", "0"]


def test_the_summary_line_says_which_cap_the_read_had(proxied, monkeypatch, capsys):
    _commands(monkeypatch)
    tid, ident = _task(proxied, quiet=True)
    monkeypatch.setattr(cli, "_prepare", lambda con, t, urls=None, mode="read", chosen=None: (cli.get_task(con, t), ident, SimpleNamespace(close=lambda: None)))
    cli.cmd_read(SimpleNamespace(id=tid, urls=URLS, links=None, pause="6-11", scroll=0, text_chars=100, link_cards=False,
                                 images=False, click=None, page_data=False, rotations=None, no_rotate=False))
    summary = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert summary["rotations_max"] == 0   # a test task: no swap, said


def _parse(monkeypatch, *argv):
    got = {}
    monkeypatch.setattr(cli, "cmd_read", lambda a: got.update(vars(a)))
    monkeypatch.setattr(sys, "argv", ["admin", "read", "1", "https://books.toscrape.com/", *argv])
    cli.main()
    return got


def test_admin_read_takes_no_rotate_and_rotations(monkeypatch):
    assert _parse(monkeypatch)["rotations"] is None
    got = _parse(monkeypatch, "--no-rotate")
    assert got["no_rotate"] is True
    assert _parse(monkeypatch, "--rotations", "2")["rotations"] == 2


def test_the_option_is_checked_before_anything_loads(monkeypatch, capsys):
    for bad in (["--rotations", "-1"], ["--rotations", "50"], ["--rotations", "2", "--no-rotate"]):
        a = SimpleNamespace(rotations=int(bad[1]), no_rotate="--no-rotate" in bad)
        with pytest.raises(SystemExit) as e:
            cli._rotations_arg(a)
        assert "--rotations" in str(e.value) or "--no-rotate" in str(e.value)
    assert cli._rotations_arg(SimpleNamespace(rotations=None, no_rotate=False)) is None
    assert cli._rotations_arg(SimpleNamespace(rotations=None, no_rotate=True)) == 0
    assert cli._rotations_arg(SimpleNamespace(rotations=3, no_rotate=False)) == 3
    assert cli._rotations_arg(SimpleNamespace()) is None   # a caller that has neither (a test, `admin run`)


def test_the_help_of_admin_read_names_the_option(monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["admin", "read", "--help"])
    with pytest.raises(SystemExit):
        cli.main()
    out = capsys.readouterr().out
    assert "--no-rotate" in out and "--rotations" in out and "IP_ROTATIONS" in out


# ---- #124: a refusal on a proxy IP is that IP's, never the site's for the whole machine --------------------------------

def _cooldowns():
    from browsie import db
    sh = db.shared()
    try:
        return [r[0] for r in sh.execute("select domain from cooldowns")]
    finally:
        sh.close()


def test_a_blocked_page_on_a_proxy_ip_pauses_nothing(proxied):
    """Task 948: Google's /sorry/ on a residential IP paused google.com for 120 min, home IP included."""
    tid, ident = _task(proxied)
    assert ident["proxy"]
    cli._handoff(proxied, tid, ident, "blocked", "https://www.google.com/search?q=x", "https://www.google.com/search?q=x")
    assert _cooldowns() == []


def test_a_blocked_page_on_the_home_ip_still_pauses_the_site(proxied):
    """--egress home: the IP is shared by every identity of the machine, so the pause stays."""
    tid, _ = _task(proxied)
    cli._handoff(proxied, tid, {"cdp_port": 1, "name": "home", "proxy": "", "parent": "pro"}, "blocked", "https://www.google.com/search?q=x", "")
    assert _cooldowns() == ["google.com"]
    assert cli.get_task(proxied, tid)["status"] == "bloque"


def test_a_refusal_on_the_proxy_stays_on_the_page(attach):
    rec = {"url": "https://www.google.com/search?q=1", "needs": "captcha"}
    assert attach.proxy_refusal(rec, "captcha", lambda: "1.2.3.4") is None
    assert rec["refused"] == "captcha" and rec["needs"] is None
    rec = {"url": "https://x.fr/", "needs": "blocked"}
    assert attach.proxy_refusal(rec, "blocked", None) == "blocked" and "refused" not in rec   # home IP: unchanged
    rec = {"url": "https://x.fr/login", "needs": "login"}
    assert attach.proxy_refusal(rec, "login", lambda: "1.2.3.4") == "login"   # a login still stops the read


def test_over_half_of_a_full_window_refused_stops_the_site(attach):
    w = attach.RefusalWatch()
    url = "https://www.google.com/search?q="
    n = attach.REFUSAL_WINDOW
    # the last 10 of 20 refused (exactly half): the read goes on
    for i in range(n):
        assert w.note({"url": f"{url}{i}", "refused": "captcha" if i >= n - attach.REFUSAL_MAX else None}, None) is None
    assert w.note({"url": url + "x"}, None) is None   # one more good page pushes a refused one out
    # a refused page makes it 11 of 20: stop
    assert w.note({"url": url + "y", "refused": "captcha"}, None) == "google.com"
    assert "google.com" in attach.refusal_message("google.com") and "nothing is paused" in attach.refusal_message("google.com")


def test_the_window_is_per_site_and_ignores_blank_pages(attach):
    w = attach.RefusalWatch()
    for i in range(attach.REFUSAL_WINDOW):
        assert w.note({"url": f"https://a.fr/{i}", "refused": "blocked"}, None) in (None, "a.fr")
    assert w.note({"url": "https://b.fr/1", "refused": "blocked"}, None) is None   # another site starts its own window
    assert w.note({"url": "https://a.fr/z", "empty": True}, None) is None          # a blank page says nothing


def test_a_page_refused_on_the_proxy_is_not_read_and_does_not_make_the_task_blocked(proxied, monkeypatch, capsys):
    """The page is noted refused in its line, the others are read, no pause, no `bloque`."""
    def run(cmd, **kw):
        urls = cmd[cmd.index("--read") + 1:]
        lines = [json.dumps({"page": i + 1, "url": u, "text": "" if i == 0 else "ok", "needs": None,
                             **({"refused": "captcha"} if i == 0 else {})}) + "\n" for i, u in enumerate(urls)]
        return SimpleNamespace(stdout=iter(lines + [json.dumps({"end": {"pages": len(urls), "needs": None}}) + "\n"]),
                               wait=lambda: 0, returncode=0)
    monkeypatch.setattr(cli, "_run_child", run)
    tid, ident = _task(proxied, sites=("google.com",))
    urls = ["https://www.google.com/search?q=1", "https://www.google.com/search?q=2"]
    pages, end = cli.execute_read(proxied, ident, tid, urls, echo=False)
    assert [p.get("refused") for p in pages] == ["captcha", None]
    assert _cooldowns() == [] and cli.get_task(proxied, tid)["status"] != "bloque"
    ev = [json.loads(e["message"]) for e in proxied.execute("select message from events where kind='read'")]
    assert ev[-1]["pages"][0]["refused"] == "captcha"
