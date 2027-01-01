"""What the audit of 2026-10-09 changed: the pages a task read are kept (resume, --cached), the proxy exit-IP check is
trusted for one browser process."""
import json
import time
from types import SimpleNamespace

import pytest

from browsie import autopilot, cli, pages, service

LBC = "https://www.leboncoin.fr/recherche?text=golf"
AD = "https://www.leboncoin.fr/ad/voitures/1"


def keep(attach, tmpdb, **kw):
    rec = dict(task=7, url=LBC, final_url=LBC, title="Golf", text="Golf 6 3 000 €", links=[{"u": AD, "t": "Golf"}])
    rec.update(kw)
    attach.keep_page(**rec)


def test_kept_pages_are_read_back_in_order(attach, tmpdb, monkeypatch):
    keep(attach, tmpdb)
    keep(attach, tmpdb, url=AD, final_url=AD, title="Ad", text="détail", links=[])
    got = pages.load(7)
    assert [p["url"] for p in got] == [LBC, AD] and got[0]["links"] == [AD]
    assert pages.recent(7, AD, 5)["text"] == "détail"
    assert pages.recent(7, "https://www.leboncoin.fr/ad/voitures/2", 5) is None
    assert pages.load(8) == [] and attach.keep_page(None, LBC, LBC, "", "x", None) is None   # no task: nothing kept


def test_old_pages_are_not_recent(attach, tmpdb, monkeypatch):
    keep(attach, tmpdb)
    later = time.time() + 3600
    monkeypatch.setattr(pages.time, "time", lambda: later)
    assert pages.recent(7, LBC, 30) is None


def test_a_resumed_run_gets_its_texts_and_links_back(attach, tmpdb):
    keep(attach, tmpdb)
    keep(attach, tmpdb, url="https://evil.example/", final_url="https://evil.example/", links=[])
    st = autopilot.State(goal="g", sites=["leboncoin.fr"])
    autopilot.resume_pages(st, pages.load(7))
    assert [m["url"] for m in st.memory] == [LBC] and st.memory[0]["text"].startswith("Golf")
    assert st.seen_links == {AD}


def test_read_cached_serves_the_kept_text_without_a_worker(attach, tmpdb, monkeypatch, capsys):
    service._insert(tmpdb, "p", "", None)
    tid = service.add_task(tmpdb, "p", "g", ["leboncoin.fr"])
    keep(attach, tmpdb, task=tid)
    monkeypatch.setattr(cli, "_prepare", lambda *a, **k: pytest.fail("no worker for a cached page"))
    cli.cmd_read(SimpleNamespace(id=tid, urls=[LBC], links="/ad/", pause="6-11", scroll=0, text_chars=4, link_cards=False,
                                 images=False, click=None, page_data=False, cached=10, out=None))
    lines = [json.loads(x) for x in capsys.readouterr().out.splitlines()]
    assert lines[0]["text"] == "Golf" and lines[0]["links"] == [{"u": AD, "t": ""}] and lines[0]["cached"]
    assert lines[-1]["read"] == 1 and lines[-1]["cached"] == 1


def test_exit_ip_check_is_cached_for_the_same_browser(attach, monkeypatch):
    a = SimpleNamespace(name="w-t1", cdp="http://127.0.0.1:9")
    browser, checks = ["b1"], []
    monkeypatch.setattr(attach, "_browser_id", lambda a: browser[0])
    monkeypatch.setattr(attach, "home_ip", lambda: "1.1.1.1")

    def check(a):
        checks.append(1)
        attach._egress_cache(a, "2.2.2.2")
        return "2.2.2.2"
    monkeypatch.setattr(attach, "check_egress", check)
    assert attach.egress_checked(a) == "2.2.2.2" and attach.egress_checked(a) == "2.2.2.2" and len(checks) == 1
    browser[0] = "b2"   # Chrome restarted (the worker recreated): checked again
    attach.egress_checked(a)
    assert len(checks) == 2
    monkeypatch.setattr(attach, "home_ip", lambda: "2.2.2.2")   # the cached IP is now this machine's: never trusted
    attach.egress_checked(a)
    assert len(checks) == 3
    later = time.time() + 3600
    monkeypatch.setattr(attach.time, "time", lambda: later)   # too old
    attach.egress_checked(a)
    assert len(checks) == 4


def test_a_shorter_later_read_never_hides_the_fuller_text(attach, tmpdb):
    keep(attach, tmpdb, text="Golf 6 3 000 € Brest, 150 000 km")
    keep(attach, tmpdb, text="Golf 6")
    st = autopilot.State(goal="g", sites=["leboncoin.fr"])
    autopilot.resume_pages(st, pages.load(7))
    assert st.memory[0]["text"].endswith("km")


def test_read_cached_with_links_reads_again_a_page_kept_without_them(attach, tmpdb, monkeypatch):
    # task 241: a comparison page read without --links, then asked with --cached --links, gave no link at all
    service._insert(tmpdb, "p", "", None)
    tid = service.add_task(tmpdb, "p", "g", ["leboncoin.fr"])
    keep(attach, tmpdb, task=tid, links=None)
    monkeypatch.setattr(cli, "_prepare", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("live read")))
    with pytest.raises(RuntimeError, match="live read"):
        cli.cmd_read(SimpleNamespace(id=tid, urls=[LBC], links="", pause="6-11", scroll=0, text_chars=4, link_cards=False,
                                     images=False, click=None, page_data=False, cached=10, out=None))


def test_read_cached_with_link_cards_reads_the_live_page(attach, tmpdb, monkeypatch):
    # task 242: « Voir l'offre » links need their card's text, which the kept page does not hold
    service._insert(tmpdb, "p", "", None)
    tid = service.add_task(tmpdb, "p", "g", ["leboncoin.fr"])
    keep(attach, tmpdb, task=tid)
    monkeypatch.setattr(cli, "_prepare", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("live read")))
    with pytest.raises(RuntimeError, match="live read"):
        cli.cmd_read(SimpleNamespace(id=tid, urls=[LBC], links="/ad/", pause="6-11", scroll=0, text_chars=4, link_cards=True,
                                     images=False, click=None, page_data=False, cached=10, out=None))


def test_the_exit_ip_of_a_home_worker_is_measured_cached_and_never_fatal(attach, monkeypatch):
    """#67: a worker that is not on the proxy is measured too (the record said « IP de la machine » on a proxied one and
    nothing checked it). A failed measurement never stops the step and is not retried for MISS_TTL."""
    a = SimpleNamespace(name="w-t2", cdp="http://127.0.0.1:9")
    seen, asked = ["203.0.113.10"], []
    monkeypatch.setattr(attach, "_browser_id", lambda a: "b1")
    monkeypatch.setattr(attach, "home_ip", lambda: "203.0.113.10")

    def browser_ip(timeout=15.0, fetch=False):
        asked.append((timeout, fetch))
        if isinstance(seen[0], Exception):
            raise seen[0]
        return seen[0]
    monkeypatch.setattr(attach, "browser_ip", browser_ip)
    assert attach.exit_seen(a) == "203.0.113.10" and attach.exit_seen(a) == "203.0.113.10" and asked == [(5.0, True)]
    assert attach.at_home("203.0.113.10") is True and attach.at_home("203.0.113.13") is False and attach.at_home(None) is None
    monkeypatch.setattr(attach, "_browser_id", lambda a: "b2")   # another browser process: measured again
    seen[0] = RuntimeError("ipify down")
    assert attach.exit_seen(a) is None and len(asked) == 2
    assert attach.exit_seen(a) is None and len(asked) == 2        # the miss is remembered: no 5 s on every step
    monkeypatch.setattr(attach.time, "time", lambda: time.time() + attach.MISS_TTL + 1)
    seen[0] = "203.0.113.13"
    assert attach.exit_seen(a) == "203.0.113.13" and attach.at_home("203.0.113.13") is False
    monkeypatch.setattr(attach, "home_ip", lambda: (_ for _ in ()).throw(OSError("offline")))
    assert attach.at_home("203.0.113.13") is None                 # the machine's own address unknown: no verdict


def test_a_cached_exit_ip_check_that_found_nothing_is_not_a_check(attach, monkeypatch):
    """exit_seen writes `ip: null` in the file egress_checked reads: a proxied worker must not skip its fail-closed check on it."""
    a = SimpleNamespace(name="w-t3", cdp="http://127.0.0.1:9")
    monkeypatch.setattr(attach, "_browser_id", lambda a: "b1")
    monkeypatch.setattr(attach, "home_ip", lambda: "1.1.1.1")
    attach._egress_cache(a, None)
    checks = []
    monkeypatch.setattr(attach, "check_egress", lambda a: checks.append(1) or "2.2.2.2")
    assert attach.egress_checked(a) == "2.2.2.2" and checks == [1]


def exit_ip_asks(attach, monkeypatch, answers, home="1.1.1.1"):
    """check_egress with browser_ip faked: `answers` are what the fetch then the page load give (a value or an exception)."""
    a = SimpleNamespace(name="w-t4", cdp="http://127.0.0.1:9")
    asked = []
    monkeypatch.setattr(attach, "_browser_id", lambda a: "b1")
    monkeypatch.setattr(attach, "home_ip", lambda: home)

    def browser_ip(timeout=15.0, fetch=False):
        asked.append((timeout, fetch))
        answer = answers[len(asked) - 1]
        if isinstance(answer, Exception):
            raise answer
        return answer
    monkeypatch.setattr(attach, "browser_ip", browser_ip)
    return a, asked


def test_the_proxy_exit_check_asks_with_a_fetch_not_a_page_load(attach, monkeypatch):
    """#73: the check before a proxied browser's first page loaded ipify and waited for it to settle (2.2 s through the proxy);
    the same address read by a fetch from a blank tab takes 1.1 s, by the same network path."""
    a, asked = exit_ip_asks(attach, monkeypatch, ["203.0.113.13"])
    assert attach.check_egress(a) == "203.0.113.13"
    assert asked == [(8.0, True)]   # one fetch, no page load
    assert json.loads((attach.TABS_DIR / "w-t4.egress.json").read_text())["ip"] == "203.0.113.13"   # cached as before
    assert attach.egress_checked(a) == "203.0.113.13" and len(asked) == 1


def test_the_proxy_exit_check_still_fails_closed(attach, monkeypatch):
    # the machine's own address: refused on the fetch's word, no second look
    a, asked = exit_ip_asks(attach, monkeypatch, ["1.1.1.1"])
    with pytest.raises(RuntimeError, match="egress check failed: the browser leaves through 1.1.1.1"):
        attach.check_egress(a)
    assert asked == [(8.0, True)] and not (attach.TABS_DIR / "w-t4.egress.json").exists()
    # nothing said by either way: refused, nothing cached
    a, asked = exit_ip_asks(attach, monkeypatch, [None, None])
    with pytest.raises(RuntimeError, match="leaves through nothing"):
        attach.check_egress(a)
    assert asked == [(8.0, True), (15.0, False)] and not (attach.TABS_DIR / "w-t4.egress.json").exists()
    # an answer that is no address (an error page, a proxy's text) is not an exit IP, whichever way it came
    a, asked = exit_ip_asks(attach, monkeypatch, ["<html>407 Proxy Authentication Required</html>", "Access denied"])
    with pytest.raises(RuntimeError, match="leaves through nothing"):
        attach.check_egress(a)


def test_a_fetch_that_gives_no_address_falls_back_to_the_page_load(attach, monkeypatch):
    for first in (None, RuntimeError("Failed to fetch"), "not an ip"):
        a, asked = exit_ip_asks(attach, monkeypatch, [first, "203.0.113.13"])
        assert attach.check_egress(a) == "203.0.113.13"
        assert asked == [(8.0, True), (15.0, False)]


def test_the_blank_tab_asks_in_clear_first_and_falls_back_to_https(attach):
    """#73: through the proxy every new connection costs the exit's round trips: api.ipify.org from a blank tab took 1.7 s over
    https and 0.95 s over http (same address, before and after a rotation); https stays the fallback inside the same call."""
    js = attach.IP_FETCH
    assert js.index('fetch("http://api.ipify.org') < js.index('.catch(') < js.index('fetch("https://api.ipify.org')
    assert js.count("fetch(") == 2 and "no-store" in js


def test_a_text_cut_says_so_and_the_rest_comes_without_loading_the_page_again(attach, tmpdb, monkeypatch, capsys):
    """2027-01-01: a shop's list cut at 3,000 characters without a word was taken for the whole list, and the answer said that the shop
    did not show its products."""
    assert attach.shown("short", 10) == pages.shown("short", 10) == {"text": "short"}
    long = attach.shown("x" * 25, 10)
    assert long == pages.shown("x" * 25, 10) and long["text"] == "x" * 10 and "15 more" in long["cut"] and "--text-chars 25" in long["cut"]
    service._insert(tmpdb, "p", "", None)
    tid = service.add_task(tmpdb, "p", "g", ["leboncoin.fr"])
    keep(attach, tmpdb, task=tid, text="Golf 6 " + "." * 9000 + " the last one")
    monkeypatch.setattr(cli, "_prepare", lambda *a, **k: pytest.fail("no worker for a cached page"))

    def read(chars):
        cli.cmd_read(SimpleNamespace(id=tid, urls=[LBC], links=None, pause="6-11", scroll=0, text_chars=chars, link_cards=False,
                                     images=False, click=None, page_data=False, cached=10, out=None))
        return json.loads(capsys.readouterr().out.splitlines()[0])
    first = read(None)
    assert len(first["text"]) == cli.FEW_CHARS and "last one" not in first["text"] and first["cut"]
    rest = read(int(first["cut"].split()[-1]))
    assert rest["text"].endswith("the last one") and "cut" not in rest


def test_a_run_is_never_told_that_a_cut_page_has_nothing_more(tmpdb):
    service._insert(tmpdb, "p", "", None)
    tid = service.add_task(tmpdb, "p", "g", ["leboncoin.fr"])
    page = {"url": LBC, "text": "Golf", "cut": "9 more characters: ..."}
    for _ in range(3):
        cli.db.add_event(tmpdb, tid, "read", json.dumps({"pages": [{"url": LBC, "print": cli._print("Golf"), "cut": True}]}))
    assert "nothing more" not in cli.same_again(tmpdb, tid, [page]) and "9 more" in cli.same_again(tmpdb, tid, [page])
    assert cli._enough(tmpdb, tid, [LBC]) == ""
    for _ in range(3):
        cli.db.add_event(tmpdb, tid, "read", json.dumps({"pages": [{"url": LBC, "print": cli._print("Golf")}]}))
    assert "nothing more" in cli._enough(tmpdb, tid, [LBC])
