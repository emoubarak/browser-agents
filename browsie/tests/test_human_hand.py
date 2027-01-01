"""bin/humanize.py: the mouse path, the keystrokes, the pace of actions (offline, no browser).

A site that scores behaviour reads the gestures. Here is the contract of the hand that adds them: a cursor that
travels, a text typed key by key, an action on a watched site never closer than a human's, and a fleet whose
identities do not all answer the same core count.
"""
import math
import os
import random
import sqlite3
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "bin"))
import humanize                                   # noqa: E402
from browsie import service                # noqa: E402


@pytest.fixture(autouse=True)
def stealth_on(monkeypatch):
    """The hand is opt-in (STEALTH=1): this file tests it on. HUMAN_INPUT=0 still forces it off."""
    monkeypatch.setenv("STEALTH", "1")


@pytest.fixture
def fast_gaps(monkeypatch):
    """The real pauses (1.2 to 3 s, then 12 to 25 s) would make the suite crawl; the constants are checked as they are."""
    monkeypatch.setattr(humanize, "ACTION_GAP", (0.02, 0.06))
    monkeypatch.setattr(humanize, "MOVE_MS", (0.0, 0.0))
    monkeypatch.setattr(humanize, "CHAR_MS", (0.0, 0.0))


def _db(path):
    con = sqlite3.connect(str(path), timeout=30, isolation_level=None)
    con.execute("create table if not exists site_visits (domain text primary key, last_at real not null)")
    con.execute("create table if not exists action_counts (identity text, domain text, day text, n integer not null, "
                "primary key (identity, domain, day))")
    con.execute("create table if not exists exit_rep (domain text, side text, ok integer not null, refused integer not null, "
                "last_refused real not null, last_ok real not null, primary key (domain, side))")
    return con


@pytest.fixture
def shared(tmp_path, monkeypatch):
    monkeypatch.setattr(humanize, "_con", lambda: _db(tmp_path / "shared.db"))


def test_the_default_pace_is_a_human_pace():
    assert humanize.ACTION_GAP[0] >= 1.0 and humanize.ACTION_GAP[1] <= 5.0
    assert humanize.ACTION_DAILY >= 20
    assert "x.com" in humanize.WATCHED


def test_site_of_is_service_site_of():
    for u in ("https://x.com/a", "https://www.leboncoin.fr/ad/1", "https://amazon.co.uk/x", "https://fr.farnell.com/y",
              "https://m.example.co.uk/z", "http://localhost:8090/", "https://x.com.au/b"):
        assert humanize.site_of(u) == service.site_of(u)
        assert humanize.has_site(u) == service.has_site(u)


def test_an_address_without_a_site_paces_nothing(shared):
    for u in ("data:text/html,<h1>Access Denied</h1>", "about:blank", "file:///tmp/x.html", "chrome://settings"):
        assert humanize.pace_action(u, "p", "") == 0.0
        assert humanize.actions_today(u, "p") == 0


def test_only_the_sites_that_score_behaviour_are_paced(shared, fast_gaps):
    assert humanize.watched("https://x.com/home") is True
    assert humanize.watched("https://books.toscrape.com/") is False
    assert humanize.pace_action("https://books.toscrape.com/", "acme", "") == 0.0
    assert humanize.actions_today("https://books.toscrape.com/", "acme") == 0


def test_two_actions_on_one_site_are_spaced_for_everyone(shared, fast_gaps):
    first = humanize.pace_action("https://x.com/home", "acme", "")
    assert first == 0.0                                             # the site has no turn reserved yet
    assert humanize.pace_action("https://x.com/profile", "acme", "") >= humanize.ACTION_GAP[0] - 0.01
    assert humanize.actions_today("https://x.com/home", "acme") == 2   # two actions on the site x.com, counted together
    # the pause belongs to the site and the exit IP, not to the identity: every worker of this machine leaves
    # through the same IP, so two identities must not read one site at the same time (service.py:cooldowns)
    assert humanize.pace_action("https://x.com/home", "pro", "") >= humanize.ACTION_GAP[0] - 0.01
    assert humanize.actions_today("https://x.com/home", "pro") == 1
    # a proxied worker leaves through its own IP: it has its own turn, and its own pace
    assert humanize.pace_action("https://x.com/home", "acme", "px:12") == 0.0


def test_past_the_day_cap_of_one_identity_every_action_waits_longer(shared, fast_gaps, monkeypatch):
    monkeypatch.setattr(humanize, "ACTION_DAILY", 8)     # the real cap is 60; a test does not run 60 pauses
    for _ in range(humanize.ACTION_DAILY):
        humanize.pace_action("https://x.com/a", "acme", "")
    assert humanize.actions_today("https://x.com/a", "acme") == humanize.ACTION_DAILY
    assert humanize.actions_today("https://x.com/a", "pro") == 0     # the cap is per identity, the pause is shared
    assert humanize.pace_action("https://x.com/b", "acme", "") >= humanize.ACTION_LONG_GAP[0] - 0.01


def test_the_mouse_walks_to_the_button():
    random.seed(7)
    pts = humanize.mouse_path((10, 10), 500, 400)
    assert pts and pts[-1] == (500, 400) and len(pts) <= 9
    assert all(x >= 0 and y >= 0 for x, y in pts)
    for (ax, ay), (bx, by) in zip(pts, pts[1:]):
        assert math.hypot(bx - ax, by - ay) < math.hypot(500 - 10, 400 - 10)     # it travels, it does not jump
    assert humanize.mouse_path((500, 400), 503, 401) == []                       # the cursor is already there
    assert humanize.mouse_path(None, 5, 5) == []                                 # a press at the corner of the page


def test_a_press_is_preceded_by_moves_and_a_short_text_is_typed(fast_gaps):
    calls = []

    def fake_cdp(method, session_id=None, **params):
        calls.append((method, params))
        return {}

    cdp = humanize.wrap_cdp(fake_cdp)
    cdp("Input.dispatchMouseEvent", session_id="s", type="mousePressed", x=300, y=200, button="left", clickCount=1)
    cdp("Input.dispatchMouseEvent", session_id="s", type="mouseReleased", x=300, y=200, button="left", clickCount=1)
    moves = [p for m, p in calls if m == "Input.dispatchMouseEvent" and p["type"] == "mouseMoved"]
    assert len(moves) >= 3 and moves[-1]["x"] == 300 and moves[-1]["y"] == 200
    assert not [p for m, p in calls if m == "Input.dispatchKeyEvent"]

    cdp("Input.insertText", session_id="s", text="Bonjour à Paris!")
    typed = "".join(p["text"] for m, p in calls if m == "Input.dispatchKeyEvent" and p["type"] == "char")
    assert typed == "Bonjour à Paris!"
    # the cursor is remembered: the next press, 5 px away, does not walk across the page again
    cdp("Input.dispatchMouseEvent", session_id="s", type="mousePressed", x=305, y=205, button="left", clickCount=1)
    assert not [p for m, p in calls if m == "Input.dispatchMouseEvent" and p["type"] == "mouseMoved"][len(moves):]


def test_a_long_text_is_pasted_not_typed():
    calls = []

    def fake_cdp(method, session_id=None, **params):
        calls.append((method, params))
        return {}

    humanize.wrap_cdp(fake_cdp)("Input.insertText", session_id="s", text="x" * (humanize.TYPE_CHARS_MAX + 1))
    assert [m for m, _ in calls] == ["Input.insertText"]


def test_stealth_is_off_by_default(monkeypatch):
    for k in ("STEALTH", "HUMAN_INPUT"):
        monkeypatch.delenv(k, raising=False)
    assert humanize.stealth() is False and humanize.enabled() is False
    monkeypatch.setenv("STEALTH", "1")
    assert humanize.enabled() is True
    monkeypatch.setenv("HUMAN_INPUT", "0")
    assert humanize.enabled() is False   # explicit opt-out wins


def test_the_hand_can_be_turned_off(monkeypatch):
    monkeypatch.setenv("HUMAN_INPUT", "0")
    calls = []

    def fake_cdp(method, session_id=None, **params):
        calls.append((method, params))
        return {}

    cdp = humanize.wrap_cdp(fake_cdp)
    cdp("Input.dispatchMouseEvent", session_id="s", type="mousePressed", x=300, y=200, button="left", clickCount=1)
    cdp("Input.insertText", session_id="s", text="Bonjour")
    assert [m for m, _ in calls] == ["Input.dispatchMouseEvent", "Input.insertText"]
    assert humanize.pace_action("https://x.com/a", "p", "") == 0.0
    assert humanize.cores_for("pro") is None


def test_each_identity_gets_its_own_core_count():
    names = ("pro", "recherche", "cards", "content", "studio", "marketplace", "myshop", "brand")
    cores = {humanize.cores_for(n) for n in names}
    assert all(c in humanize.CORES for c in cores)
    assert len(cores) >= 3, "a fleet that all answers the same number of cores is not varied"
    assert humanize.cores_for("pro") == humanize.cores_for("pro-t9")     # a copy of a profile looks like its parent
    assert humanize.cores_for("") is None


def test_the_scroll_uses_the_wheel():
    calls, scroll = [], [0]

    def fake_cdp(moves=True):
        def call(method, session_id=None, **params):
            if method == "Runtime.evaluate":
                return {"result": {"value": {"innerWidth": 1000, "innerHeight": 800}.get(params["expression"], scroll[0])}}
            if method == "Input.dispatchMouseEvent" and params.get("type") == "mouseWheel" and moves:
                scroll[0] += params["deltaY"]
            calls.append((method, params))            # only the gestures are recorded, not the reads
            return {}
        return call

    assert humanize.scroll_window(fake_cdp(moves=False), "s") is False   # the wheel moved nothing: the script scroll still runs
    wheel = [p for m, p in calls if m == "Input.dispatchMouseEvent" and p["type"] == "mouseWheel"]
    assert wheel and 0 < wheel[0]["deltaY"] <= 800
    calls.clear()
    assert humanize.scroll_window(fake_cdp(moves=True), "s") is True     # a real gesture moved the page


def test_keystrokes_are_a_typing_speed():
    text = "a" * 100
    pauses = [ms for _, ms in humanize.keystrokes(text)]
    assert len(pauses) == 100
    assert all(humanize.CHAR_MS[0] / 1000 <= p <= humanize.CHAR_MS[1] / 1000 for p in pauses)


def test_long_text_is_pasted_not_typed():
    sent = []
    wrapped = humanize.wrap_cdp(lambda method, session_id=None, **params: sent.append((method, params)) or {})
    wrapped("Input.insertText", session_id="s", text="x" * (humanize.TYPE_CHARS_MAX + 1))
    assert [m for m, _ in sent] == ["Input.insertText"]


def test_a_digit_has_its_own_key():
    sent = []
    wrapped = humanize.wrap_cdp(lambda method, session_id=None, **params: sent.append(params.get("code")) or {})
    wrapped("Input.insertText", session_id="s", text="42")
    assert [c for c in sent if c] == ["Digit4", "Digit4", "Digit2", "Digit2"]  # down, up per key


class _FakeCDP:
    def __init__(self, url="https://x.com/home"):
        self.url = url

    def call(self, method, **params):
        return {"result": {"value": self.url}}


def test_media_paces_the_actions_of_a_task(monkeypatch, tmp_path):
    from browsie import media
    monkeypatch.setenv("BROWSIE_SHARED_DB", str(tmp_path / "shared.db"))
    monkeypatch.setenv("BROWSIE_IDENTITY", "pro")
    monkeypatch.setenv("BROWSIE_EGRESS", "home")
    assert media._pace(_FakeCDP()) == 0.0                 # the first action of the day: nothing to wait for
    assert media._pace(_FakeCDP()) > 1.0                  # the second on x.com keeps its gap
    assert media._pace(_FakeCDP("https://mindfactory.fr/")) == 0.0   # a shop does not count gestures
    import sqlite3
    con = sqlite3.connect(tmp_path / "shared.db")
    assert con.execute("select identity, domain from action_counts").fetchall() == [("pro", "x.com")]
    con.close()


def test_a_tab_declares_its_identity_cores(monkeypatch):
    sent = []
    fake = lambda method, **p: sent.append((method, p)) or {}
    assert humanize.set_cores(fake, "pro") in humanize.CORES
    assert sent[0] == ("Emulation.setHardwareConcurrencyOverride", {"hardwareConcurrency": humanize.cores_for("pro")})
    assert humanize.set_cores(fake, "pro") == humanize.set_cores(fake, "pro-t3")   # a copy keeps its parent's number
    monkeypatch.setenv("HUMAN_INPUT", "0")
    assert humanize.set_cores(fake, "pro") is None
    assert humanize.set_cores(lambda *a, **k: (_ for _ in ()).throw(OSError("tab refuses")), "pro") is None


def _feed(con, domain, side, n, ok):
    for _ in range(n):
        con.execute("insert or ignore into exit_rep (domain, side, ok, refused, last_refused, last_ok) values (?,?,0,0,0,0)",
                    (domain, side))
        con.execute("update exit_rep set " + ("ok = ok + 1, last_ok = ?" if ok else "refused = refused + 1, last_refused = ?")
                    + " where domain=? and side=?", (time.time(), domain, side))


def test_a_site_that_refused_this_exit_is_paced_like_a_watched_one(shared, fast_gaps, monkeypatch):
    monkeypatch.setattr(humanize, "ACTION_GAP", (0.5, 0.6))   # longer than a slow machine takes between the two calls below
    con = humanize._con()
    _feed(con, "data-dome-shop.com", "home", 6, ok=False)
    _feed(con, "data-dome-shop.com", "proxy", 6, ok=True)
    con.commit()
    con.close()
    assert humanize.care("https://data-dome-shop.com/category/1", "home"), "the machine saw captchas on this exit: be careful"
    assert not humanize.care("https://data-dome-shop.com/category/1", "proxy"), "the other exit answered: no reason to be careful there"
    humanize.pace_action("https://data-dome-shop.com/category/1", "pro", "home")
    assert humanize.pace_action("https://data-dome-shop.com/category/1", "pro", "home") > 0, "the next action waits its turn"
    assert humanize.pace_action("https://books.toscrape.com/", "pro", "proxy") == 0.0, "a shop that never blocked us is not paced"


def test_the_list_of_sites_to_watch_is_widenable(shared, fast_gaps, monkeypatch):
    monkeypatch.setenv("WATCHED_SITES", "leroymerlin.fr, data-dome-shop.com")
    assert humanize.watched("https://www.leroymerlin.fr/products/x")
    assert humanize.care("https://data-dome-shop.com/", "home")
    monkeypatch.setenv("WATCHED_SITES", "")
    assert not humanize.watched("https://www.leroymerlin.fr/products/x")
