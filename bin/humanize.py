#!/usr/bin/env python3
"""The hand a worker uses on a page: the mouse, the keys, the pace between actions.

What a site that scores behaviour reads is not the browser's version, it is the gestures: a cursor that
appears on a button without travelling to it, a 280-character post that appears in one call, a page scrolled
by a script rather than a wheel, clicks at the same interval all day. jev-ultrafast does none of the gestures;
here they are added, at the CDP layer, by:

- bin/upstream_check.py, which wraps the `cdp` the official jev-ultrafast calls (every click it makes, every
  text it types);
- bin/browser-attach, for its own clicks (`admin click`, `--click`) and its own scrolls (`--scroll`).

What is added, and what it costs:
- a mouse path before every press: 3 to 9 mouseMoved events and 0.06 to 0.5 s (measured 2026-12-01 on
  Chrome 158 headless: the click that follows is `isTrusted: true`, the page counts the moves);
- a short text typed key by key at 11 to 28 characters a second; over TYPE_CHARS_MAX characters a person
  pastes, so `Input.insertText` stays;
- the window scrolled by a wheel gesture, with the script's `scrollBy` kept as the fallback when the wheel
  does not move the page;
- on the networks that score behaviour (WATCHED), two actions on one site through one exit IP are never closer
  than ACTION_GAP seconds — the pause belongs to the site and the IP, not to the identity (every worker of this
  machine shares one IP, so two identities must not act on X at the same time); past ACTION_DAILY actions of one
  identity in one day on that site, every action there waits ACTION_LONG_GAP.

`STEALTH=1` turns all of it on (opt-in, off by default; `HUMAN_INPUT=1` is the legacy spelling and `HUMAN_INPUT=0`
forces it off). Stdlib only: bin/browser-attach runs with nothing but jev-ultrafast installed.

Measured 2026-12-01, on a task that reads 5 pages and presses 6 controls: +6.4 s. A post typed on X:
+17 s for 280 characters.
"""
import math
import os
import random
import re
import sqlite3
import time
import zlib
from pathlib import Path
from urllib.parse import urlparse

CHAR_MS = (35.0, 95.0)          # a fast typist: 11 to 28 characters a second
TYPE_CHARS_MAX = 300            # longer than that, a person pastes: one insertText
MOVE_MS = (0.02, 0.06)
ACTION_GAP = (1.2, 3.0)         # s between two actions on a watched site, one identity, one exit IP
ACTION_LONG_GAP = (12.0, 25.0)  # after the day's quota is spent
ACTION_DAILY = int(os.environ.get("ACTION_DAILY_MAX", "60"))

# The networks that score behaviour rather than the browser: X, Instagram, TikTok, Facebook, Reddit, LinkedIn.
# A click on a shop's cart does not need a cursor path; a click on X's composer does. WATCHED_SITES in .env adds more.
WATCHED = {"x.com", "twitter.com", "instagram.com", "facebook.com", "tiktok.com", "reddit.com", "linkedin.com"}

# site_of and has_site, copied from browsie/service.py (keep the three copies identical)
PUBLIC_SLD = {"co", "com", "net", "org", "gov", "gouv", "ac", "edu", "ne", "or", "asso", "nom", "ltd", "plc", "sch", "mil"}
_SCHEME = re.compile(r"([a-z][a-z0-9+.-]*):(?!\d)", re.I)


def stealth():
    """The opt-in stealth switch: STEALTH=1 (or true/on/yes). Off by default."""
    return os.environ.get("STEALTH", "").strip().lower() in ("1", "true", "on", "yes")


def enabled():
    """Whether the hand is human: STEALTH=1 (or legacy HUMAN_INPUT=1) turns it on; HUMAN_INPUT=0 forces it off."""
    v = os.environ.get("HUMAN_INPUT", "").strip().lower()
    if v in ("0", "false", "off", "no"):
        return False
    return v in ("1", "true", "on", "yes") or stealth()


def site_of(url):
    labels = (urlparse(url if "//" in url else "//" + url).hostname or "").lower().split(".")
    if len(labels) >= 3 and len(labels[-1]) == 2 and labels[-2] in PUBLIC_SLD:
        return ".".join(labels[-3:])
    return ".".join(labels[-2:])


def has_site(url):
    u = (url or "").strip()
    scheme = _SCHEME.match(u)
    if scheme and scheme.group(1).lower() not in ("http", "https"):
        return False
    return bool(site_of(u))


def watched(url):
    """The networks that score behaviour, plus whatever WATCHED_SITES in .env adds."""
    extra = {d.strip().lower() for d in os.environ.get("WATCHED_SITES", "").split(",") if d.strip()}
    return site_of(url) in WATCHED | extra


def care(url, egress=""):
    """Whether this site is worth being careful about: a network that scores behaviour, or one that refused the exit
    we are on more than half of its last 10 pages (`exit_rep`, what bin/browser-attach learned page by page). The
    evidence beats the guess: a shop that never blocked us is not paced, a site that keeps handing us a captcha is.
    """
    if watched(url):
        return True
    site = site_of(url)
    if not site:
        return False
    try:
        con = _con()
        try:
            r = con.execute("select ok, refused, last_refused from exit_rep where domain=? and side=?",
                            (site, "proxy" if egress == "proxy" else "home")).fetchone()
        finally:
            con.close()
    except sqlite3.Error:
        return False
    return bool(r) and r[1] >= 5 and r[2] and time.time() - r[2] < 86400


CORES = (4, 6, 8, 12)      # the machine has 16: a worker that answers 8 reads like someone's PC, not a container
SCREENS = ((1920, 1080), (1600, 900), (1440, 900), (1366, 768))   # the desktops a fleet of identities can have


def variant(name, choices):
    """A deterministic choice from `choices` for this identity: the same name always gets the same thing, and a
    copy of a profile (`name-t3`) keeps its parent's. Used for cores and for the desktop screen."""
    return choices[zlib.crc32(re.sub(r"-t\d+$", "", (name or "").lower()).encode()) % len(choices)]


def cores_for(name):
    """The core count a worker declares, fixed by the identity's name (a copy of a profile keeps its parent's):
    14 identities all answering this machine's 16 cores is a fleet, not 14 people. None when the hand is off."""
    if not enabled() or not name:
        return None
    return variant(name, CORES)


def set_cores(cdp, name):
    """Declare this identity's core count on a tab: fourteen identities all answering this machine's 16 cores is a
    fleet, not fourteen people. `cdp` is the caller's own CDP caller. Returns the number set, None when the hand is
    off, the identity is unknown or the tab refuses the override. Measured 2026-12-01 on Chrome 158: the override
    holds for that tab's session."""
    cores = cores_for(name)
    if not cores:
        return None
    try:
        cdp("Emulation.setHardwareConcurrencyOverride", hardwareConcurrency=cores)
    except Exception:
        return None
    return cores


def mouse_path(last, x, y):
    """The points a hand travels through from `last` to (x, y): an arc, a wobble, never a jump.
    A list of (x, y) ending exactly at the target; empty when the cursor is already there."""
    x0, y0 = last if last else (0, 0)
    d = math.hypot(x - x0, y - y0)
    if d < 14:
        return []
    steps = min(9, max(3, round(d / 60)))
    nx, ny = (y - y0) / d, -(x - x0) / d           # the normal to the line: a hand curves, it does not rule
    sway = min(12.0, d * 0.12) * random.choice((-1, 1))
    pts = []
    for i in range(1, steps):
        t = i / steps
        off = sway * math.sin(math.pi * t) + random.uniform(-3, 3)
        pts.append((max(0, round(x0 + (x - x0) * t + nx * off)), max(0, round(y0 + (y - y0) * t + ny * off))))
    pts.append((x, y))
    return pts


def keystrokes(text):
    """(character, pause in seconds) for each character of `text`."""
    for ch in text:
        yield ch, random.uniform(*CHAR_MS) / 1000.0


def key(cdp, session, ch):
    """One key press: down, the character, up (for fields that ignore inserted text).
    A character with no key of its own (an accent, an emoji) is a plain char event."""
    if ch.isascii() and ch.isalpha():
        code, vk = "Key" + ch.upper(), ord(ch.upper())
    elif ch.isdigit():
        code, vk = "Digit" + ch, ord(ch)
    else:
        cdp("Input.dispatchKeyEvent", session_id=session, type="char", key=ch, text=ch, unmodifiedText=ch)
        return
    cdp("Input.dispatchKeyEvent", session_id=session, type="rawKeyDown", key=ch, code=code, windowsVirtualKeyCode=vk)
    cdp("Input.dispatchKeyEvent", session_id=session, type="char", key=ch, text=ch, unmodifiedText=ch)
    cdp("Input.dispatchKeyEvent", session_id=session, type="keyUp", key=ch, code=code, windowsVirtualKeyCode=vk)


def move_cursor(cdp, session, x, y, cursor=None, sleep=time.sleep):
    """Walk the cursor to (x, y) on this tab. `cursor` is the caller's {session: (x, y)} memory of where it last
    was; without it (a fresh CDP connection) the path starts at the corner of the page, where Chrome's own cursor is."""
    for px, py in mouse_path((cursor or {}).get(session), x, y):
        cdp("Input.dispatchMouseEvent", session_id=session, type="mouseMoved", x=px, y=py, button="none", buttons=0)
        sleep(random.uniform(*MOVE_MS))
    if cursor is not None:
        cursor[session] = (x, y)


def wrap_cdp(cdp):
    """`cdp` with the mouse and the keyboard made human: every press is preceded by a path, every short text
    typed key by key. The cursor of each session is remembered between calls."""
    if not enabled():
        return cdp
    cursor = {}

    def human_cdp(method, session_id=None, **params):
        if method == "Input.dispatchMouseEvent":
            kind, x, y = params.get("type"), params.get("x"), params.get("y")
            if kind == "mouseMoved" and x is not None and y is not None:
                cursor[session_id] = (x, y)
            elif kind == "mousePressed" and x is not None and y is not None:
                move_cursor(cdp, session_id, x, y, cursor)
            return cdp(method, session_id=session_id, **params)
        if method == "Input.insertText":
            text = params.get("text") or ""
            if 0 < len(text) <= TYPE_CHARS_MAX:
                for ch, ms in keystrokes(text):
                    key(cdp, session_id, ch)
                    time.sleep(ms)
                return {}
            return cdp(method, session_id=session_id, **params)
        return cdp(method, session_id=session_id, **params)

    return human_cdp


def scroll_window(cdp, session):
    """Scroll the window with the wheel. True when the page moved; the caller keeps its scripted scroll for the
    inner scrollers, and as the fallback when the wheel did nothing.
    The wheel's effect is not seen in the same tick it is dispatched (measured 2026-12-01, Chrome 158 headless:
    the first look after the event still says 0, the next says 443), so the check waits, and one more wheel is
    tried before giving up."""
    try:
        def value(expr):
            return ((cdp("Runtime.evaluate", session_id=session, expression=expr, returnByValue=True)
                     .get("result") or {}).get("value")) or 0
        width, height = value("innerWidth") or 1200, value("innerHeight") or 780
        before = value("window.scrollY")
        for _ in range(2):
            cdp("Input.dispatchMouseEvent", session_id=session, type="mouseWheel",
                x=random.randint(int(width * 0.3), int(width * 0.7)), y=random.randint(int(height * 0.3), int(height * 0.7)),
                deltaX=0, deltaY=random.randint(int(height * 0.8), int(height * 1.0)))
            time.sleep(0.2)
            if value("window.scrollY") != before:
                return True
        return False
    except Exception:
        return False


def _con():
    db = Path(os.environ.get("BROWSIE_SHARED_DB") or Path.home() / ".local" / "share" / "browsie" / "shared.db")
    db.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(db, timeout=30, isolation_level=None)
    con.execute("create table if not exists site_visits (domain text primary key, last_at real not null)")
    con.execute("create table if not exists action_counts (identity text, domain text, day text, n integer not null, "
               "primary key (identity, domain, day))")
    con.execute("create table if not exists exit_rep (domain text, side text, ok integer not null, refused integer not null, "
               "last_refused real not null, last_ok real not null, primary key (domain, side))")
    return con


def pace_action(url, identity="", egress=""):
    """Reserve this site's next turn for an action, the way pace() does for a page load — for the sites that are worth
    being careful about (WATCHED, or one that refused this exit half of its last 10 pages). Returns the pause asked of
    this call, counted from its request (0 when the site does not read gestures)."""
    if not enabled() or not has_site(url) or not care(url, egress):
        return 0.0
    site, now = site_of(url), time.time()
    key = f"{site}|{egress}|act" if egress else f"{site}|act"
    day = time.strftime("%Y-%m-%d")
    try:
        con = _con()
        try:
            con.execute("begin immediate")
            row = con.execute("select last_at from site_visits where domain=?", (key,)).fetchone()
            done = con.execute("select n from action_counts where identity=? and domain=? and day=?",
                               (identity or "unknown", site, day)).fetchone()
            count = (done[0] if done else 0) + 1
            con.execute("insert or replace into action_counts (identity, domain, day, n) values (?,?,?,?)",
                        (identity or "unknown", site, day, count))
            gap = ACTION_GAP if count <= ACTION_DAILY else ACTION_LONG_GAP
            # the caller asks for an action once the previous one is over: the gap counts from this request, or from the
            # site's last turn when that is later, so what the previous action took never shortens the pause
            slot = now if row is None else max(now, row[0]) + random.uniform(*gap)
            con.execute("insert or replace into site_visits (domain, last_at) values (?, ?)", (key, slot))
            con.execute("commit")
        finally:
            con.close()
    except sqlite3.Error:
        slot = time.time() + random.uniform(*ACTION_GAP)   # no bookkeeping: still never faster than a person
    # the pause is counted from this call's request (the bookkeeping above is not a pause); the sleep ends at the turn
    wait = slot - now
    delay = slot - time.time()
    if delay > 0:
        time.sleep(delay)
    return max(0.0, wait)


def actions_today(url, identity=""):
    """How many actions this identity has already taken on this site today (0 when it is not a watched one)."""
    if not has_site(url) or not watched(url):
        return 0
    try:
        con = _con()
        try:
            r = con.execute("select n from action_counts where identity=? and domain=? and day=?",
                            (identity or "unknown", site_of(url), time.strftime("%Y-%m-%d"))).fetchone()
            return r[0] if r else 0
        finally:
            con.close()
    except sqlite3.Error:
        return 0
