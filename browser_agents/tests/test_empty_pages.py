"""A page that comes back with no text is not a page read (#117). On the residential proxy, `admin read` of Google Maps
searches in parallel gave `text: ""`, `needs: null`, no error for up to 90 % of the pages, counted as read: the text was
read right after the consent click, before Maps had drawn, or the browser did not answer in time and `read_page` turned
the timeout into an empty text. Offline: bin/browser-attach's `read_at` on a stand-in browser (a page that draws its text
after a delay on a fake clock, a click that navigates), the throttle of the lanes, and the summary of `admin read`."""
import json
import re
from types import SimpleNamespace

import pytest

from browser_agents import cli, egress, service


@pytest.fixture(autouse=True)
def stealth_rotations(attach, monkeypatch):
    """These tests run with stealth mode on: IP swaps on refused pages by default (opt-in since 23/12/2026)."""
    monkeypatch.setenv("STEALTH", "1")
    monkeypatch.setattr(attach, "ROTATIONS", 3)


FULL = "Pizzeria Chez Marie\n4,6 (212)\nRestaurant\nOuvert\nSaint-Denis\n" * 20
CONSENT = ("Avant d'accéder à Google\nNous utilisons des cookies et des données pour fournir et gérer les services Google, "
           "mesurer l'audience et personnaliser le contenu.\nTout refuser\nTout accepter\nPlus d'options")   # a long banner, over 120 characters
SHELL = "\ue8b6\n\ue5cd\n\ue5d2\n\ue866\nEnregistré\n\ue889\nRécents\n\ue32c\nObtenir l'appli\n\ue314\nRéduire le panneau latéral"   # Maps' side bar, 4 of 50 pages


class Clock:
    """time.sleep and time.monotonic of the stand-in browser: sleeping moves the clock, a test takes no real time."""

    def __init__(self):
        self.now = 0.0

    def sleep(self, s):
        self.now += s

    def monotonic(self):
        return self.now


class Browser:
    """One tab. `draws_at`: seconds after the load when the text appears (None: never). `loads`: how many times the page
    was loaded. `fail_loads`: the errors the next loads raise. `fail_reads`: reads that get no answer from the daemon."""

    def __init__(self, clock, draws_at=0.0, text=FULL, fail_loads=(), fail_reads=0, kind="text/html", shell=None, status=200):
        self.clock, self.draws_at, self.text, self.kind = clock, draws_at, text, kind
        self.shell, self.status = shell, status   # `shell`: what the page shows before its text is drawn
        self.fail_loads, self.fail_reads = list(fail_loads), fail_reads
        self.loads, self.loaded_at, self.origin = 0, None, 0
        self.swaps, self.kept = 0, []
        self.nav = None   # (starts_at, draws_at, text): a click that navigates; the old document stays until it starts
        self.host = "www.google.com"

    def load(self, session, url, timeout=15.0):
        self.loads += 1
        if self.fail_loads:
            raise RuntimeError(self.fail_loads.pop(0))
        self.loaded_at, self.origin = self.clock.now, self.origin + 1

    def shown(self):
        """(origin, ready, text) of the document in the tab now."""
        t = self.clock.now
        if self.nav and t >= self.nav[0]:
            starts, draws, text = self.nav
            return 99, ("complete" if t >= draws else "loading"), (text if t >= draws else "")
        if self.loaded_at is None:
            return self.origin, "loading", ""
        drawn = self.draws_at is not None and t - self.loaded_at >= self.draws_at
        return self.origin, "complete", self.text if drawn else (self.shell or "")

    def state(self, session):
        origin, ready, text = self.shown()
        host = self.host if not (self.nav and self.clock.now >= self.nav[0]) else "www.google.com"
        return [self.kind, ready, len(text.strip()), False, origin, len(re.sub(r"[\s\ue000-\uf8ff]", "", text)), self.status, host]

    def read(self, session, links_rx, text_chars, cards=False, images=False):
        if self.fail_reads:
            self.fail_reads -= 1
            return {"url": None, "title": None, "text": "", "links": None, "images": None, "failed": True}
        return {"url": "https://www.google.com/maps/search/x", "title": "x", "text": self.shown()[2][:text_chars],
                "links": None, "images": None}


@pytest.fixture
def tab(attach, monkeypatch):
    clock = Clock()
    monkeypatch.setattr(attach, "time", SimpleNamespace(sleep=clock.sleep, monotonic=clock.monotonic))
    monkeypatch.setattr(attach, "TEXT_WAIT", 20.0)   # the real limits: the `attach` fixture sets 0 for the other tests
    monkeypatch.setattr(attach, "MIN_TEXT", 120)
    holder = {}

    def make(**kw):
        b = Browser(clock, **kw)
        holder["b"] = b
        monkeypatch.setattr(attach, "pace", lambda u, gap, egress=None: 0)
        monkeypatch.setattr(attach, "load", b.load)
        monkeypatch.setattr(attach, "page_state", b.state)
        monkeypatch.setattr(attach, "read_page", b.read)
        monkeypatch.setattr(attach, "visible_text", lambda s: b.shown()[2])
        monkeypatch.setattr(attach, "probe", lambda s: {})
        monkeypatch.setattr(attach, "refuse_consent", lambda s: None)
        monkeypatch.setattr(attach, "is_pdf", lambda s: False)
        monkeypatch.setattr(attach, "mark_visit", lambda *a, **k: None)
        monkeypatch.setattr(attach, "keep_page", lambda *a, **k: b.kept.append(a))
        monkeypatch.setattr(attach, "evaluate", lambda s, expr, **k: b.kind)
        return b
    make.clock = clock
    return make


def read(attach, b, rotations=None, rotate=True, click=None, scroll=0):
    a = SimpleNamespace(pause=(0, 0), click=click, links=None, text_chars=6000, link_cards=False, images=False,
                        scroll=scroll, page_data=False, task=1, rotations=rotations)

    def swap():
        b.swaps += 1
        return "203.0.113.9"
    return attach.read_at(a, "s", "https://www.google.com/maps/search/x", 1, rotate=swap if rotate else None)


# ---- the page draws late ----------------------------------------------------------------------------------------------

def test_a_page_that_draws_its_text_after_8_seconds_is_read_in_full(attach, tab):
    """The ticket's test: Maps painted its list well after the consent click. The text is waited for, not read blank."""
    b = tab(draws_at=8.0)
    rec, needs = read(attach, b)
    assert rec["text"] == FULL[:6000] and needs is None
    assert "empty" not in rec and "retries" not in rec and "error" not in rec
    assert b.loads == 1 and b.swaps == 0 and len(b.kept) == 1
    assert 8.0 <= tab.clock.now < 12.0                # it waited for the draw, not for the whole limit
    assert rec["text_wait_ms"] >= 8000                # and the line says the text came late


def test_a_page_drawn_at_once_costs_no_wait(attach, tab):
    b = tab(draws_at=0.0)
    rec, needs = read(attach, b)
    assert rec["text"] and "text_wait_ms" not in rec and tab.clock.now == 0.0


def test_the_wait_has_a_limit_and_a_page_that_never_draws_is_loaded_again_then_marked(attach, tab):
    b = tab(draws_at=None)
    rec, needs = read(attach, b)
    assert needs is None and rec["empty"] is True and not rec.get("text")
    assert b.loads == 3                               # the first load, the same context again, a new IP
    assert b.swaps == 1 and rec["rotations"] == 1     # only the third try changes IP
    assert len(rec["retries"]) == 2 and b.kept == []  # told, and never kept for a later --cached read
    assert tab.clock.now >= 3 * attach.TEXT_WAIT      # three waits at their limit


def test_an_empty_page_never_swaps_when_swaps_are_off(attach, tab):
    """CLAUDE.md: a `--quiet` test task (rotations 0) and `--no-rotate` touch a protected site from one IP."""
    b = tab(draws_at=None)
    rec, needs = read(attach, b, rotations=0)
    assert rec["empty"] is True and b.swaps == 0 and "rotations" not in rec
    b2 = tab(draws_at=None)
    rec, needs = read(attach, b2, rotate=False)       # this machine's IP: nothing to swap either
    assert rec["empty"] is True and b2.swaps == 0


def test_the_second_try_on_the_same_context_is_enough_when_the_page_draws_then(attach, tab):
    b = tab(draws_at=None)
    real_load = b.load

    def load(session, url, timeout=15.0):
        real_load(session, url, timeout)
        if b.loads == 2:
            b.draws_at = 0.5                          # the second load of the page draws
    b.load = load
    attach.load = load
    rec, needs = read(attach, b)
    assert rec["text"] and "empty" not in rec and rec["retries"] == ["no text"] and b.loads == 2 and b.swaps == 0


# ---- a skeleton is no page ---------------------------------------------------------------------------------------------

def test_a_page_that_shows_only_its_side_bar_is_not_a_page_read(attach, tab):
    """2 of the 50 Maps pages of the #117 check: `text` was 48 and 75 characters of icons and labels, never the results.
    They passed the « text is not empty » test; they are blank pages all the same."""
    b = tab(draws_at=None, shell=SHELL)
    rec, needs = read(attach, b)
    assert rec["empty"] is True and rec["text"] == SHELL.strip() and "thin" not in rec
    assert b.loads == 3 and b.swaps == 1 and rec["retries"] == ["skeleton only", "skeleton only"] and b.kept == []


def test_a_side_bar_that_fills_in_a_few_seconds_later_is_read_in_full(attach, tab):
    b = tab(draws_at=5.0, shell=SHELL)
    rec, needs = read(attach, b)
    assert rec["text"] == FULL[:6000] and "empty" not in rec and b.loads == 1 and 5.0 <= tab.clock.now < 8.0


def test_a_short_error_page_is_the_sites_answer_not_a_skeleton(attach, tab):
    """A 404 is short and final: no wait, no second load."""
    b = tab(text="404 Not Found", status=404)
    rec, needs = read(attach, b)
    assert rec["text"] == "404 Not Found" and "empty" not in rec and b.loads == 1 and tab.clock.now == 0.0


def test_a_short_text_file_is_not_a_skeleton_either(attach, tab):
    b = tab(text='{"ip": "203.0.113.9"}', kind="application/json")
    rec, needs = read(attach, b)
    assert rec["text"] and "empty" not in rec and b.loads == 1 and tab.clock.now == 0.0


def test_the_skeleton_rule_can_be_turned_off(attach, tab, monkeypatch):
    monkeypatch.setattr(attach, "MIN_TEXT", 0)
    b = tab(draws_at=None, shell=SHELL)
    rec, needs = read(attach, b)
    assert rec["text"] and "empty" not in rec and b.loads == 1


# ---- timeouts under load ----------------------------------------------------------------------------------------------

def test_a_navigation_that_timed_out_is_tried_again(attach, tab):
    """p2b of the ticket: 113 of 196 pages `Page.navigate timed out after 15s`, kept as errors with no text."""
    b = tab(fail_loads=["Page.navigate timed out after 15s waiting for the daemon"])
    rec, needs = read(attach, b)
    assert rec["text"] and "empty" not in rec and "error" not in rec
    assert rec["retries"] == ["RuntimeError: Page.navigate timed out after 15s waiting for the daemon"]
    assert b.loads == 2


def test_a_name_that_does_not_resolve_is_not_asked_again(attach, tab):
    b = tab(fail_loads=["net::ERR_NAME_NOT_RESOLVED"] * 3)
    rec, needs = read(attach, b)
    assert b.loads == 1 and rec["empty"] is True and "ERR_NAME_NOT_RESOLVED" in rec["error"] and "retries" not in rec


def test_a_read_the_daemon_did_not_answer_is_not_a_blank_page(attach, tab):
    """`read_page` turned « Runtime.evaluate timed out after 5s waiting for the daemon » into `text: ""`."""
    b = tab(fail_reads=2)
    rec, needs = read(attach, b)
    assert rec["text"] and "empty" not in rec and b.loads == 1


def test_read_page_says_when_the_browser_did_not_answer(attach, monkeypatch):
    def evaluate(session, expr, timeout=5.0, wait=False):
        raise RuntimeError("Runtime.evaluate timed out after 5s waiting for the daemon")
    monkeypatch.setattr(attach, "evaluate", evaluate)
    page = attach.read_page("s", None, 100)
    assert page["failed"] is True and page["text"] == ""
    monkeypatch.setattr(attach, "evaluate", lambda s, e, timeout=5.0, wait=False: {"url": "u", "title": "t", "text": "hello", "links": None})
    assert "failed" not in attach.read_page("s", None, 100)


# ---- what is left alone -----------------------------------------------------------------------------------------------

def test_a_page_that_needs_a_human_is_not_retried_nor_empty(attach, tab):
    b = tab(text="Access Denied", draws_at=0.0)
    rec, needs = read(attach, b, rotations=0)
    assert needs == "blocked" and "empty" not in rec and b.loads == 1


def test_a_file_that_is_no_text_is_not_waited_for(attach, tab):
    """An image has no text: not an empty page, not read three times."""
    b = tab(kind="image/png", text="", draws_at=0.0)
    rec, needs = read(attach, b)
    assert rec["content_type"] == "image/png" and "empty" not in rec and b.loads == 1 and tab.clock.now == 0.0


# ---- the consent click ------------------------------------------------------------------------------------------------

def test_after_a_consent_click_the_new_page_is_read_not_the_banner(attach, tab, monkeypatch):
    """`--click "Tout refuser"` submits Google's consent form: the old document, with the banner's text, stays until the
    answer arrives (here 6 s, through a busy proxy), then the new one is empty until Maps paints. Neither is the page."""
    b = tab(text=CONSENT, draws_at=0.0)
    b.host = "consent.google.com"

    def expand(session, labels, missed=None):
        b.nav = (tab.clock.now + 6.0, tab.clock.now + 9.0, FULL)   # the navigation starts in 6 s, Maps paints at 9 s
        return list(labels)
    monkeypatch.setattr(attach, "expand", expand)
    rec, needs = read(attach, b, click=["Tout refuser"])
    assert rec["text"] == FULL[:6000] and CONSENT not in rec["text"] and rec["clicked"] == ["Tout refuser"]
    assert b.loads == 1 and "empty" not in rec and len(b.kept) == 1 and b.kept[0][4] == FULL[:6000]


def test_a_consent_click_that_leads_nowhere_reads_nothing(attach, tab, monkeypatch):
    """The click did not submit (or the answer never came): the banner is all the tab holds. It is no page read, it is
    not kept for `--cached`, and the page is loaded again."""
    b = tab(text=CONSENT, draws_at=0.0)
    b.host = "consent.google.com"
    monkeypatch.setattr(attach, "expand", lambda session, labels, missed=None: list(labels))
    rec, needs = read(attach, b, click=["Tout refuser"], rotations=0)
    assert rec["empty"] is True and b.loads == 3 and b.kept == [] and rec["retries"] == ["skeleton only", "skeleton only"]


def test_a_busy_daemon_during_the_consent_navigation_is_not_a_navigation(attach, tab, monkeypatch):
    """A look that gets no answer says nothing: the wait goes on until the new document is there."""
    b = tab(text=CONSENT, draws_at=0.0)
    b.host = "consent.google.com"
    real_state = b.state
    calls = []

    def state(session):
        calls.append(1)
        return None if len(calls) in (2, 3, 4) else real_state(session)   # the daemon does not answer to some looks
    monkeypatch.setattr(attach, "page_state", state)

    def expand(session, labels, missed=None):
        b.nav = (tab.clock.now + 2.0, tab.clock.now + 3.0, FULL)
        return list(labels)
    monkeypatch.setattr(attach, "expand", expand)
    rec, needs = read(attach, b, click=["Tout refuser"])
    assert rec["text"] == FULL[:6000] and b.loads == 1


def test_a_click_that_does_not_navigate_costs_no_wait(attach, tab, monkeypatch):
    """« Voir plus » unfolds a text in the same document: no navigation to wait for."""
    b = tab(draws_at=0.0)
    monkeypatch.setattr(attach, "expand", lambda session, labels, missed=None: list(labels))
    rec, needs = read(attach, b, click=["Voir plus"])
    assert rec["text"] and tab.clock.now == 0.0


# ---- the lanes slow down under load -----------------------------------------------------------------------------------

def test_the_throttle_takes_lanes_away_under_trouble_and_gives_them_back(attach):
    clock = Clock()
    th = attach.Throttle(50, clock=clock.monotonic)
    th.enter()                                         # a lane is reading
    assert th.allowed(49) and th.limit == 50
    th.report(False)
    assert th.limit == 37 and not th.allowed(37) and th.allowed(36)
    th.report(False)                                   # a burst is one signal
    assert th.limit == 37
    clock.now += attach.Throttle.COOLDOWN
    th.report(False)
    assert th.limit == 27 and th.low == 27
    for _ in range(40):
        clock.now += attach.Throttle.COOLDOWN
        th.report(False)
    assert th.limit == attach.Throttle.FLOOR and th.allowed(0) and not th.allowed(attach.Throttle.FLOOR)
    for _ in range(2 * th.limit):                      # clean pages give a lane back
        th.report(True)
    assert th.limit == attach.Throttle.FLOOR + 1 and th.low == attach.Throttle.FLOOR


def test_the_throttle_sees_a_machine_out_of_memory(attach):
    clock = Clock()
    th = attach.Throttle(20, clock=clock.monotonic)
    th.enter()
    assert th.allowed(19, free=8000) and th.limit == 20
    assert not th.allowed(19, free=300) and th.limit == 15


def test_parked_lanes_start_again_when_no_lane_is_reading(attach):
    """The lanes of ranks 0 to 2 stopped (contexts that lost their IP) while the limit sat at its floor: the others must
    not wait for a lane that will never report again."""
    clock = Clock()
    th = attach.Throttle(10, clock=clock.monotonic)
    th.enter()
    for _ in range(20):
        clock.now += attach.Throttle.COOLDOWN
        th.report(False)
    assert th.limit == attach.Throttle.FLOOR and not th.allowed(7)
    th.leave()
    assert th.allowed(7)


def test_a_small_read_never_goes_under_its_own_lanes(attach):
    th = attach.Throttle(2)
    th.report(False)
    assert th.limit == 2 and th.allowed(1)


# ---- admin read: the summary does not count the blanks ----------------------------------------------------------------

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


def _read_with(proxied, monkeypatch, capsys, lines, urls, **extra):
    tid = service.add_task(proxied, "pro", "lire", ["www.google.com"], False, True)
    proxied.execute("update tasks set egress_used='proxy' where id=?", (tid,))
    proxied.commit()
    ident = service.ensure_worker(proxied, proxied.execute("select * from tasks where id=?", (tid,)).fetchone())
    monkeypatch.setattr(cli, "_run_child", lambda cmd, **kw: SimpleNamespace(
        stdout=iter([json.dumps(x) + "\n" for x in lines]), wait=lambda: 0, returncode=0))
    monkeypatch.setattr(cli, "_prepare", lambda con, t, urls=None, mode="read": (cli.get_task(con, t), ident, SimpleNamespace(close=lambda: None)))
    cli.cmd_read(SimpleNamespace(id=tid, urls=urls, links=None, pause="6-11", scroll=0, text_chars=100, link_cards=False,
                                 images=False, click=None, page_data=False, rotations=None, no_rotate=False, **extra))
    out = [json.loads(x) for x in capsys.readouterr().out.strip().splitlines()]
    return tid, out


def test_the_summary_of_admin_read_does_not_count_empty_pages(proxied, monkeypatch, capsys):
    urls = [f"https://www.google.com/maps/search/{i}" for i in range(3)]
    lines = [{"page": 1, "url": urls[0], "text": "ok"},
             {"page": 2, "url": urls[1], "text": "", "empty": True, "retries": ["no text", "no text"]},
             {"page": 3, "url": urls[2], "error": "RuntimeError: Page.navigate timed out after 15s", "empty": True},
             {"end": {"contexts": 3, "empty": 2}}]
    tid, out = _read_with(proxied, monkeypatch, capsys, lines, urls)
    summary = out[-1]
    assert summary["read"] == 1 and summary["asked"] == 3 and summary["empty"] == 2
    assert [p.get("empty") for p in out[:-1]] == [None, True, True]       # each line says it too
    ev = json.loads(proxied.execute("select message from events where task_id=? and kind='read'", (tid,)).fetchone()[0])
    assert ev["empty"] == 2 and [p.get("empty") for p in ev["pages"]] == [None, True, True]


def test_an_empty_page_is_not_a_page_done_for_the_unread_list(proxied, monkeypatch):
    """`done` feeds the outage and login-switch paths: a blank page is read again there."""
    tid = service.add_task(proxied, "pro", "lire", ["www.google.com"], False, True)
    proxied.execute("update tasks set egress_used='proxy' where id=?", (tid,))
    proxied.commit()
    ident = service.ensure_worker(proxied, proxied.execute("select * from tasks where id=?", (tid,)).fetchone())
    urls = ["https://www.google.com/maps/search/a", "https://www.google.com/maps/search/b"]
    lines = [{"page": 1, "url": urls[0], "text": "ok"}, {"page": 2, "url": urls[1], "text": "", "empty": True},
             {"end": {"error": "Page.navigate timed out", "contexts": 2}}]
    monkeypatch.setattr(cli, "_run_child", lambda cmd, **kw: SimpleNamespace(
        stdout=iter([json.dumps(x) + "\n" for x in lines]), wait=lambda: 0, returncode=0))
    calls = []
    monkeypatch.setattr(cli, "_read_after_outage", lambda con, ident, tid, urls, pages, unread, again, attempt, echo:
                        calls.append(unread) or (pages, {}))
    from browser_agents import net
    monkeypatch.setattr(net, "cut_during", lambda since: True)
    cli.execute_read(proxied, ident, tid, urls, echo=False)
    assert calls == [[urls[1]]]


def test_a_blank_kept_by_an_older_version_is_not_served_as_cached(proxied, monkeypatch, capsys, attach):
    from browser_agents import pages
    tid = service.add_task(proxied, "pro", "lire", ["www.google.com"], False, True)
    proxied.commit()
    url = "https://www.google.com/maps/search/a"
    attach.keep_page(tid, url, url, "", "", None)
    got = []
    monkeypatch.setattr(cli, "_prepare", lambda *a, **k: got.append(1) or (_ for _ in ()).throw(SystemExit("went to the worker")))
    with pytest.raises(SystemExit):
        cli.cmd_read(SimpleNamespace(id=tid, urls=[url], links=None, pause="6-11", scroll=0, text_chars=100, link_cards=False,
                                     images=False, click=None, page_data=False, rotations=None, no_rotate=False,
                                     cached=10, out=None))
    assert got == [1] and pages.recent(tid, url, 10)["text"] == ""   # the blank is there, and was not trusted


# ---- what the review of #117 found ---------------------------------------------------------------------------------

def test_a_skeleton_is_judged_on_the_page_not_on_the_cut_text(attach, tab):
    """`--text-chars 100` cuts the text under the 120 characters: that is no skeleton, the page is long."""
    b = tab()
    a = SimpleNamespace(pause=(0, 0), click=None, links=None, text_chars=100, link_cards=False, images=False, scroll=0,
                        page_data=False, task=1, rotations=0)
    rec, needs = attach.read_at(a, "s", "https://www.google.com/maps/search/x", 1)
    assert len(rec["text"]) == 100 and "empty" not in rec and b.loads == 1


def test_an_xml_file_is_not_waited_for(attach):
    assert not attach.is_text_page("text/xml") and not attach.is_text_page("application/xml") and not attach.is_text_page("image/svg+xml")
    assert attach.is_text_page("text/html") and attach.is_text_page("application/xhtml+xml") and attach.is_text_page("text/plain")
    assert attach.is_text_page("application/json") and attach.is_text_page(None)


def test_the_swaps_of_a_read_are_shared_between_its_tries(attach, tab):
    """`--rotations 1`: one swap for the page, however the tries use it (it said `rotations: 2` next to `rotations_max: 1`)."""
    b = tab(draws_at=None)
    rec, needs = read(attach, b, rotations=1)
    assert b.swaps == 1 and rec["rotations"] == 1 and rec["empty"] is True
    b2 = tab(draws_at=None)
    rec, needs = read(attach, b2, rotations=3)
    assert b2.swaps == 1                              # a blank page asks for one swap at most, on its third try


def test_a_refused_page_whose_swap_cannot_be_checked_is_never_loaded_through_it(attach, tab):
    """`rotate()` moves the relay slot to a new port, then checks its IP: when the check fails the port is unknown, and the
    page must not be retried through it (the check's own « Page.navigate timed out » matches the retryable errors)."""
    b = tab(text="Access Denied", draws_at=0.0)

    def rotate():
        raise RuntimeError("Page.navigate timed out after 15s waiting for the daemon")
    a = SimpleNamespace(pause=(0, 0), click=None, links=None, text_chars=6000, link_cards=False, images=False, scroll=0,
                        page_data=False, task=1, rotations=3)
    rec, needs = attach.read_at(a, "s", "https://www.google.com/maps/search/x", 1, rotate=rotate)
    assert b.loads == 1 and rec["ip_lost"] is True and "retries" not in rec


def test_a_blank_page_whose_third_try_cannot_get_a_checked_ip_stops_there(attach, tab):
    b = tab(draws_at=None)

    def rotate():
        raise RuntimeError("context 1: no distinct residential IP")
    a = SimpleNamespace(pause=(0, 0), click=None, links=None, text_chars=6000, link_cards=False, images=False, scroll=0,
                        page_data=False, task=1, rotations=3)
    rec, needs = attach.read_at(a, "s", "https://www.google.com/maps/search/x", 1, rotate=rotate)
    assert b.loads == 2 and rec["ip_lost"] is True and rec["empty"] is True and "no distinct" in rec["error"]


def test_the_autopilot_does_not_take_a_blank_page_for_a_page_read():
    from browser_agents import autopilot
    obs = autopilot.observe_read([{"url": "https://a.fr/", "text": "bonjour tout le monde", "links": None},
                                  {"url": "https://b.fr/", "text": "", "empty": True}], [], ["a.fr", "b.fr"])
    assert obs["pages"][0]["text"] and "error" in obs["pages"][1] and "blank" in obs["pages"][1]["error"]


def test_a_successful_read_on_a_failed_task_ends_it_termine(proxied, monkeypatch, capsys):
    """#179: a read on an `echec` task reopens it; when pages were read the task ends `termine`."""
    url = "https://www.google.com/maps/search/1"
    monkeypatch.setattr(cli, "set_status", lambda con, tid, st, d="": (con.execute("update tasks set status=? where id=?", (st, tid)), con.commit()))
    tid = service.add_task(proxied, "pro", "lire", ["www.google.com"], False, True)
    proxied.execute("update tasks set status='echec' where id=?", (tid,))
    proxied.commit()
    ident = service.ensure_worker(proxied, proxied.execute("select * from tasks where id=?", (tid,)).fetchone())
    seen = {}
    monkeypatch.setattr(cli, "_prepare", lambda con, t, urls=None, mode="read": (seen.setdefault("during", cli.get_task(con, t)["status"]),
                                                                                  (cli.get_task(con, t), ident, SimpleNamespace(close=lambda: None)))[1])
    for lines, final in (([{"page": 1, "url": url, "text": "ok"}], "termine"), ([{"page": 1, "url": url, "text": "", "empty": True}], "echec")):
        proxied.execute("update tasks set status='echec' where id=?", (tid,))
        proxied.commit()
        monkeypatch.setattr(cli, "_run_child", lambda cmd, lines=lines, **kw: SimpleNamespace(
            stdout=iter([json.dumps(x) + "\n" for x in lines]), wait=lambda: 0, returncode=0))
        cli.cmd_read(SimpleNamespace(id=tid, urls=[url], links=None, pause="6-11", scroll=0, text_chars=100, link_cards=False,
                                     images=False, click=None, page_data=False, rotations=None, no_rotate=False))
        assert cli.get_task(proxied, tid)["status"] == final
    assert seen["during"] == "en_cours"


# ---- --wait-for: the menus first, the list later (X search, 2026-12-14) -------------------------------------------------

X_SHELL = "Top\nLatest\nSee new posts\nSearch filters\nPeople you follow\nAdvanced search\nWho to follow\n" * 3   # over MIN_TEXT


def _read_for(attach, monkeypatch, b, regex):
    monkeypatch.setattr(attach, "evaluate", lambda s, expr, **k: [bool(re.search(regex, b.shown()[2])), len(b.shown()[2])])
    a = SimpleNamespace(pause=(0, 0), click=None, links=None, text_chars=6000, link_cards=False, images=False, scroll=0,
                        page_data=False, task=1, rotations=None, wait_for=regex)
    return attach.read_at(a, "s", "https://x.com/search?q=a", 1)[0]


def test_wait_for_reads_the_list_drawn_after_the_menus(attach, tab, monkeypatch):
    b = tab(draws_at=9.0, shell=X_SHELL)
    rec = _read_for(attach, monkeypatch, b, "Pizzeria")
    assert rec["text"] == FULL[:6000] and "wait_for_missed" not in rec and b.loads == 1
    assert 9.0 <= tab.clock.now < 11.0


def test_wait_for_says_when_it_never_came(attach, tab, monkeypatch):
    rec = _read_for(attach, monkeypatch, tab(draws_at=None, shell=X_SHELL), "Pizzeria")
    assert rec["wait_for_missed"] is True and rec["text"] == X_SHELL
    assert 20.0 <= tab.clock.now < 22.0


def test_wait_for_goes_from_admin_to_the_browser():
    ident = {"cdp_port": 1, "name": "w", "parent": None}
    import unittest.mock as m
    with m.patch.object(service, "live_tasks_on", lambda *a: []):
        cmd = cli._attach_cmd(None, ident, 1, SimpleNamespace(text_chars=10, links=None, wait_for=r"/status/\d"))
    assert r"--wait-for=/status/\d" in cmd
