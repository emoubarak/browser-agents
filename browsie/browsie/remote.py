"""Taking over the page a task left for the human (« Reprendre la main »): the one link of every task waiting for a
human (login, captcha, 2FA, final click to validate, blocked site), from Telegram, the back-office or the terminal.

The page (remote.html, redesigned 2026-11-21): a thin bar (the site, the state in one word), the tab, one main button and a ⋯ menu for
the rest (translation, the task's details in full, « Renvoyer à l'IA », the other views, Neko, « Ignorer »). It adapts to what opens it:

- a phone (coarse pointer or a narrow screen, view "phone"): only the task's tab, given the phone's screen, and its browser (phone.py: an
  Android Chrome User-Agent with its Client Hints, touch emulation) when the page in the tab is built for a phone; a page built for a
  desktop keeps the desktop browser it was loaded with, laid out at the width it needs and shown whole, scaled down (Session.layout:
  nothing is loaded again). Screenshots of it every few tenths of a second; a tap is a touch there, or a click on a desktop page (sent
  at once; on a draft to validate, which keeps its desktop size, or a page shown scaled down, after TAP_MS so the first half of a double
  tap, which zooms, never taps), a vertical swipe scrolls, a horizontal drag is a drag on the page (captcha sliders; on a draft it only
  pans the view), a pinch zooms the image, and one finger then moves it. The phone's own keyboard types into the site's field: each
  frame carries the map of the fields on screen (controls.js fields(), header X-Fields), the page focuses an invisible relay of the
  field's kind in the touch's own handler, and what is typed comes here as keyboard operations (/input: text, keys, a replaced value);
- a PC (view "pc"): the same screenshots at the window's size with the desktop browser (no User-Agent, no touch; a page wider than the
  window laid out at its own width and scaled down, « PC version » on a phone included): the mouse
  clicks, drags and hovers, the wheel scrolls where the pointer is, the keyboard types (/input too). Neko (view "neko": the worker's real
  desktop) is one menu row away, with the task's tab brought to the front first and any emulated size cleared (/neko).
A touch or a click on a native control (a select's list, a date, a colour…) is never sent: the page opens its own sheet (controls.py).
In every view, a page in neither the user's language nor English is translated into theirs in the tab itself (translate.py); the original text
is back before the agent gets the tab again. The main button of human.actions (« C'est fait » on login/captcha/2FA/blocked: the task
goes on; on a_valider « J'ai cliqué « Submit » », the site's own label, else « C'est fait »: the task is termine through the host) and
« Ignorer » (human.ignore, where the task can go on without the site) ask a second tap; « Renvoyer à l'IA » sends a text
(human.send_back: the task is « en cours » again, the IA takes the page back with it). One device drives at a time (HOLDERS): a second
one opening the link sees a read-only notice and a button to take over, so a phone and a PC never fight over the tab's size; it gets
the page by itself once the first one has been silent for HOLD_S, or at once when that page closes (/leave).
The emulated size and browser live on the device page's own CDP connection: they go when the connection closes (done, ignored, the
page left alone for IDLE_S, another view opened, or the reconciler restarting), so the agent always gets its desktop back; the
translated text is put back by drop() before it returns. The phone's own Chrome reports what it measured (/beacon, and with the last
action): one line of the task's journal, the only view of the real device from here.

Served by the reconciler (host side: it reaches the workers' CDP; the back-office container does not) on
127.0.0.1:REMOTE_PORT, exposed by the user with `tailscale serve`. A link carries a random token per task; it works
only while the task waits for a human (cli.set_status calls forget() when the task ends: the token goes, the link then
shows « Cette tâche est terminée »).
"""
import base64
import hmac
import json
import os
import re
import secrets
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import controls, db, hands, passwords, phone, translate
from .cdp import CDP
from .runtime import BACKOFFICE_PORT, DATA, INSTANCE, REMOTE_PORT, stealth_enabled

HUMAN = db.NEEDS_HUMAN                  # every status with a human step: the link works while the task is in one
SKIPPABLE = ("login", "captcha", "2fa", "bloque")   # « Ignorer » makes sense: the task can go on without that site
TOKENS = DATA / "handoff"
IDLE_S = 120    # a phone page left alone: its size goes after this (10 min left tabs phone-sized for the agent)
HOLD_S = 8      # a device that asked for a frame or the state within this is still driving the page
ENTER_OPENS = ("select", "color", "file")   # the controls on which Enter opens a widget; on others it submits a form
CTL_RECHECK_S = 0.2   # a choice applied in the tab is read again after this: a site may put the old one back
LOCK_S = 12     # how long closing a session waits for a /shot that holds it (a wedged capture is not waited for longer)
SHOT_S = 3     # a capture that takes longer is lost, not slow: about 1 sign-in in 50 changed the page under it, and Chrome never answered
QUICK_S = 0.8  # the same just after a click or a key: a form sent changes the page under the very next capture, every time (8 of 8, 31/12/2026)
SLOW_S = 60    # the one retry after a loss gets the full time: a page really that slow is not cut off, the next frame starts at SHOT_S
LAYOUT_S = 1.5  # how often the page of a held tab is measured again: another address, or a part grown wider than the screen
TALL_MAX = 3200 # the tallest a page laid out wider than the screen is made (its height follows the screen's proportions)
TOUCH_S = 0.04  # a tap's finger stays down this long (a shorter touch is not always taken for a tap)
PAGE_FILE = Path(__file__).parent / "remote.html"
_GEIST = Path(__file__).parent / "static" / "vendor" / "fonts" / "Geist.woff2"
FONTS = {"/h/geist.woff2": _GEIST, "/static/vendor/fonts/Geist.woff2": _GEIST}   # under /h: with one address, /static asks for the app's password
_PAGE: tuple[float, str] = (0.0, "")
PROBE = secrets.token_urlsafe(18)   # answered on /h/0/<PROBE>: how check_base() knows an address leads here


def page_html() -> str:
    """The page, read again when its file changed: a fix of the page alone is served at the next load, without restarting the
    reconciler (a restart cuts the human's take-over, #95)."""
    global _PAGE
    mtime = PAGE_FILE.stat().st_mtime
    if mtime != _PAGE[0]:
        _PAGE = (mtime, PAGE_FILE.read_text())
    return _PAGE[1]


PAGE = page_html()

STATUS_FR = {"login": "Login needed", "captcha": "Captcha", "2fa": "2FA code", "a_valider": "Ready to send",   # what the page says (English since 2026-11-21)
             "bloque": "Site blocked", "a_verifier": "Result to check", "termine": "Done", "echec": "Failed",
             "annulee": "Cancelled", "en_cours": "Running", "en_attente": "Waiting"}
STATE_WORD = {"login": "Login", "captcha": "Captcha", "2fa": "Code", "a_valider": "Ready", "bloque": "Blocked",
              "a_verifier": "To check"}   # the take-over page's bar: the state in one word
HINT = {"a_verifier": "Read the result, then tap Done", "login": "Sign in, then tap I'm signed in", "captcha": "Solve the captcha, then tap Done",
        "2fa": "Enter the code you received, then tap Done", "bloque": "Get through the check, then tap Done",
        "a_valider": "Check it, make the last click, then tap Done"}   # the line that stays above the page (the full sentence is in "Task details")
TAKE_OVER = "the take-over page"   # the `source` given to human.*: it ends up in the journal ("… (from the take-over page)")


def jpeg_size(data: bytes) -> tuple[int, int] | None:
    """(width, height) of a JPEG, read from its first frame header."""
    i = 2
    while i + 9 <= len(data):
        if data[i + 1] in (0xC0, 0xC1, 0xC2):
            return int.from_bytes(data[i + 7:i + 9], "big"), int.from_bytes(data[i + 5:i + 7], "big")
        i += 2 + int.from_bytes(data[i + 2:i + 4], "big")
    return None


def inner_size(c: CDP) -> list | None:
    """[width, height, devicePixelRatio] of the size the tab is laid out at, None when it cannot say."""
    v = (c.call("Runtime.evaluate", expression="[innerWidth, innerHeight, devicePixelRatio]", returnByValue=True).get("result") or {}).get("value")
    return v if isinstance(v, list) and len(v) == 3 and all(v) else None


def page_area(inner: list | None, picture: tuple[int, int] | None) -> tuple[int, int, tuple[float, float]] | None:
    """(width, height, part) of the page in a picture of its whole window: the CSS size it shows, and the share of the picture it fills
    from the top-left corner. A jev step lays the tab out at 1120 x 780 in a 1920 px window and the rest of the picture is blank: the
    page that shows it crops it to `part`, the tab is never touched."""
    if not inner or not picture:
        return None
    shown, part = [], []
    for side, full in zip(inner[:2], picture):
        fill = side * inner[2] / full
        shown.append(round(min(side, full / inner[2])))
        part.append(1.0 if fill > 0.99 else round(fill, 4))
    return shown[0], shown[1], (part[0], part[1])


def token(tid: int) -> str:
    TOKENS.mkdir(parents=True, exist_ok=True)
    path = TOKENS / f"{tid}.token"
    if not path.exists():
        path.write_text(secrets.token_urlsafe(18))
        path.chmod(0o600)
    return path.read_text().strip()


def link(tid: int) -> str:
    from .service import public_base
    return f"{one_address() or f'{public_base()}:{REMOTE_PORT}'}/h/{tid}/{token(tid)}"


def one_address() -> str:
    """The back-office's own address when /h there leads to this page (docs/deploy.md, "One address"), else "". The host
    writes it (check_base): the back-office container reads it to build the same links."""
    try:
        return (TOKENS / "base").read_text().strip()
    except OSError:
        return ""


def check_base() -> str:
    """Ask the back-office's address for /h/0/<PROBE>, which only this process answers. No answer at all (network down)
    changes nothing; another answer means /h is not routed here: the links use this page's own port. Never raises."""
    import http.client
    import urllib.error
    import urllib.request
    from .service import backoffice_base, public_base
    base, path = backoffice_base(), TOKENS / "base"
    try:
        with urllib.request.urlopen(f"{base}/h/0/{PROBE}", timeout=5) as r:
            here = r.read(200).decode("latin-1") == PROBE
        if base.startswith("https:") and not public_base().startswith("https:"):
            here = False   # Neko stays on http there: a browser refuses to show it inside an https page
    except urllib.error.HTTPError:
        here = False
    except (OSError, ValueError, http.client.HTTPException):
        if one_address() in ("", base):
            return one_address()
        here = False   # another address than the one checked last time
    try:
        if here:
            TOKENS.mkdir(parents=True, exist_ok=True)
            path.write_text(base)
        else:
            path.unlink(missing_ok=True)
    except OSError:
        pass
    return one_address()


def office_link(tid: int) -> str:
    """The task in the back-office (its row unfolded): where the page sends the human once the step is done."""
    from .service import backoffice_base
    return f"{backoffice_base()}/#tasks/{tid}"


def mark_bars(tid: int, hidden: bool) -> None:
    """Note in data/handoff/ whether the task's tab has its scrollbars hidden (#106): hidden scrollbars survive a closed CDP
    connection (phone.py, measured 2026-11-22), so a reconciler that dies mid take-over leaves the agent a tab without them.
    The marker is the note a restart reads (restore_bars). Never raises."""
    path = TOKENS / f"{tid}.bars"
    try:
        if hidden:
            TOKENS.mkdir(parents=True, exist_ok=True)
            path.write_text("hidden")
        else:
            path.unlink()
    except OSError:
        pass


def link_of(t) -> str | None:
    """The take-over link of a task row, None unless it waits for a human (the back-office's « Ouvrir la page »)."""
    if not t or t["status"] not in HUMAN:
        return None
    try:
        return link(t["id"])
    except OSError:
        return None


def watch_link(t) -> str | None:
    """The page that shows the agent at work (watch.py), while it works; None otherwise."""
    if not t or t["status"] != "en_cours":
        return None
    try:
        return f"{link(t['id'])}/watch"
    except OSError:
        return None


def step_site(t) -> str:
    """The site the human step is on: the URL of its detail (« connexion requise sur https://… »), else the first site
    the task is limited to, else "" (the page then says « le site »)."""
    from .human import step_site as from_detail
    site = from_detail(t)
    if site:
        return site
    m = re.search(r"https?://\S+", t["detail"] or "")
    if m:
        from .service import site_of
        return site_of(m.group(0).rstrip(":;,)"))
    try:
        sites = json.loads(t["sites"] or "[]")
    except (ValueError, TypeError):
        sites = []
    return sites[0] if sites else ""


def instruction(t) -> str:
    """What to do, in French, for the task's status: one sentence the page shows above the tab (human.actions)."""
    return actions(t)["todo"]


def hint(t, act: dict) -> str:
    """The one line that stays on screen above the page: what to do, with the button's own name when the task said it."""
    if act.get("nopage"):
        return act["todo"]
    if t["status"] == "a_valider" and act.get("click"):
        return f"Check it, press “{act['click']}”, then tap Done"
    return HINT.get(t["status"], "")


def actions(t) -> dict:
    """The human step's sentence and buttons (human.actions), with the site the step is on."""
    from .human import actions as of
    return of(t, step_site(t))


def to_front(tid: int) -> dict:
    """Bring the task's tab to the front of its browser and clear any phone size: what Neko then shows is the page the
    task left for the human, not whatever tab was in front. Returns {} or why it could not (_error)."""
    drop(tid)
    con = db.connect()
    try:
        t = con.execute("select * from tasks where id=?", (tid,)).fetchone()
        if not t:
            return {"error": "The task no longer exists."}
        port, target = blocked_tab(con, t)
    except Exception as exc:
        return _error(exc)
    finally:
        con.close()
    try:
        c = CDP(port, timeout=10, target=target)
        try:
            if t["status"] != "a_valider":   # a draft's tab is never resized, not even to its own size (X drops drafts)
                desktop(c)
            c.call("Page.bringToFront")
        finally:
            c.close()
    except Exception as exc:
        return _error(exc)
    return {}


def browser_run(t) -> str:
    """Which run of the task's browser answers now ("" = none): « Full browser » shows a screen, not the page, so this is
    how it learns that the browser went off or restarted under it."""
    import urllib.request
    con = db.connect()
    try:
        r = con.execute("select cdp_port from identities where name=?", (worker_of(t),)).fetchone()
    finally:
        con.close()
    try:
        return json.load(urllib.request.urlopen(f"http://127.0.0.1:{r['cdp_port']}/json/version", timeout=2))["webSocketDebuggerUrl"].rsplit("/", 1)[-1]
    except (OSError, ValueError, KeyError, TypeError):
        return ""


def screen(t, wait: float = 6) -> str:
    """The address of the task's full browser once Neko answers ("" = not yet). Neko comes up about a second after the browser:
    opened in between, its page stays on its login form. Read again at each opening: a restart can change the password."""
    import urllib.request
    from .service import novnc_url
    con = db.connect()
    try:
        r = con.execute("select novnc_port from identities where name=?", (worker_of(t),)).fetchone()
    finally:
        con.close()
    end = time.time() + wait
    while r:
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{r['novnc_port']}/health", timeout=2).close()
            return novnc_url(r["novnc_port"])
        except (OSError, ValueError):   # refused, reset, or cut while it starts
            if time.time() > end:
                break
            time.sleep(0.15)
    return ""


def reopen(tid: int) -> None:
    """« Open the site » on a draft that went with its browser: the human does it by hand, on a fresh page."""
    con = db.connect()
    try:
        t = con.execute("select * from tasks where id=?", (tid,)).fetchone()
        with _TABS:
            try:
                blocked_tab(con, t)
            except DraftGone:
                port = con.execute("select cdp_port from identities where name=?", (worker_of(t),)).fetchone()["cdp_port"]
                m = re.search(r"https?://\S+", t["detail"] or "")
                open_login_tab(port, worker_of(t), t, m.group(0) if m else "")
    finally:
        con.close()


def _task(tid: int):
    con = db.connect()
    try:
        return con.execute("select * from tasks where id=?", (tid,)).fetchone()
    finally:
        con.close()


class Starting(Exception):
    """The task's browser is off (asleep, stopped, the machine restarted): it has been asked for, the page waits for it."""


class DraftGone(LookupError):
    """The page the AI had prepared is closed: opening its address again would show an empty form as if nothing happened."""


START_MAX_S = 120         # past this, a browser that still does not answer is a failure the page names
_starting: dict = {}      # {worker: (when this process first saw it off, when it last did)}
_TABS = threading.RLock()   # one look-up at a time: two devices on a task whose page is gone must not open it twice


def worker_of(t) -> str:
    """The identity whose browser holds the task's page: the profile's own, or the task's copy."""
    return t["identity"] if t["shared"] else (t["worker"] or t["identity"])


def _revive(con, worker: str, exc: OSError):
    """The browser does not answer: ask for its start when nobody did (a wish, the reconciler acts), and say so."""
    r = con.execute("select desired, observed, message from identities where name=?", (worker,)).fetchone()
    since, last = _starting.get(worker, (0, 0))
    if time.time() - last > 15:   # nobody was waiting for it since: another start
        since = time.time()
    _starting[worker] = (since, time.time())
    if r["desired"] in ("sleeping", "stopped"):
        con.execute("update identities set desired='running', message='', used_at=? where name=? and desired in ('sleeping', 'stopped')",
                    (time.time(), worker))
        con.commit()
    elif r["observed"] == "error" and time.time() - since > 8:   # the error of before this start stays a few seconds
        raise OSError(f"refused: the browser did not start: {r['message']}") from exc
    if time.time() - since > START_MAX_S:
        raise exc
    raise Starting() from exc


def blocked_tab(con, t, revive: bool = True) -> tuple[int, str]:
    """(CDP port, target id) of the page this task left open for the human: a tab recorded for the task (bin/browser-attach
    own()) still open, preferably on the site the status names. A browser that is off is started (Starting), and a page
    that went with it is opened again on its address, except a prepared draft (DraftGone): `revive=False` does neither."""
    with _TABS:
        return _blocked_tab(con, t, revive)


def _blocked_tab(con, t, revive: bool) -> tuple[int, str]:
    import urllib.request
    worker = worker_of(t)
    own = bool(t["shared"] or t["worker"])   # a task whose copy is gone: the profile's browser is not its own, never start it
    ident = con.execute("select cdp_port from identities where name=? and desired != 'deleted'", (worker,)).fetchone()
    if not ident:
        raise LookupError("the task's browser no longer exists")
    port = ident["cdp_port"]
    try:
        owned = json.loads((DATA / "tabs" / f"{worker}.json").read_text())
    except (OSError, ValueError):
        owned = {}
    try:
        tabs = json.load(urllib.request.urlopen(f"http://127.0.0.1:{port}/json", timeout=5))
        _starting.pop(worker, None)
    except OSError as exc:
        if not own:
            raise LookupError("the task's browser no longer exists") from exc
        if not revive:
            raise
        _revive(con, worker, exc)
    pages = {p["id"]: p.get("url", "") for p in tabs if p.get("type") == "page"}
    mine = [tid for tid, task in owned.items() if task == t["id"] and tid in pages]
    from .service import site_of
    m = re.search(r"https?://\S+", t["detail"] or "")
    want = site_of(m.group(0).rstrip(":;,)")) if m else ""
    if not mine:
        if not own:
            raise LookupError("the task's browser no longer exists")
        if t["status"] == "a_valider":
            raise DraftGone("the page the AI had prepared is no longer open")
        if not revive:
            raise LookupError("the blocked page is no longer open")
        return port, open_login_tab(port, worker, t, m.group(0).rstrip(":;,)") if m else "")
    shown = [x for x in FOLLOW.get(t["id"], []) if x in mine]   # a page opened another tab under the human's hand: that one, then back
    best = [x for x in mine if want and site_of(pages[x]) == want] or mine
    return port, (shown or best)[-1]


def open_login_tab(port: int, worker: str, t, url: str) -> str:
    """A task that owns no tab (« Se reconnecter » asked from the back-office, whose container has no CDP:
    app.reconnect_profile; or its browser was restarted since) gets one here, on the URL of its detail or the site's root, recorded as the task's (the
    same file and lock as bin/browser-attach own() and the bell's reconnect_task), so the page goes on as usual."""
    if not url:
        try:
            sites = json.loads(t["sites"] or "[]")
        except (ValueError, TypeError):
            sites = []
        if not sites:
            raise LookupError("the blocked page is no longer open")
        url = f"https://{sites[0]}/"
    url = url.rstrip(":;,)")
    from .reconciler import _own_tab, note_login_cookie
    if t["status"] == "login":
        note_login_cookie(port, t["id"], url)   # before the human does anything
    c = CDP(port, timeout=10)
    try:
        target = c.call("Target.createTarget", url=url)["targetId"]
    finally:
        c.close()
    _own_tab(worker, target, t["id"])
    return target


FR_ERRORS = (   # what the browser side says, and what the page shows (the raw text stays in a details line)
    (r"refused|handshake|connection closed|Connection refused|Errno 111", "The task's browser is not responding."),
    (r"^no .* within|timed? ?out", "The task's browser is taking too long to respond."),
    (r"No target|target.*(closed|not found|detached)|Session with given id", "The task's tab was closed."),
    (r"Not allowed|not allowed", "The task's browser refuses this action."),
)


def fr_error(exc: BaseException) -> str:
    """An English line for an error the browser side raised; the messages of ours (LookupError) stay as they are."""
    if isinstance(exc, Starting):
        return "Starting the browser. The page opens as soon as it answers, in a few seconds"
    raw = str(exc)[:200] or exc.__class__.__name__
    if isinstance(exc, LookupError):
        return raw
    for pat, fr in FR_ERRORS:
        if re.search(pat, raw, re.I):
            return fr
    return "The task's page is not responding."


def _error(exc: BaseException) -> dict:
    said = fr_error(exc).strip()   # our own LookupError texts are lowercase sentence parts: the page puts "Retrying…" after this one
    out = {"error": (said[:1].upper() + said[1:]).rstrip(".") + ".", "raw": str(exc)[:200]}
    if isinstance(exc, Starting):
        out["starting"] = True
    if isinstance(exc, LookupError) and re.search("no longer (open|exists)", str(exc)):
        out["fatal"] = True   # no tab to show: retrying cannot help, the page says it once
        out["draft"], out["nobrowser"] = isinstance(exc, DraftGone), "browser no longer exists" in str(exc)
    return out


VIEWS = ("phone", "pc", "neko")


class Wedged(OSError):
    """The browser did not answer a capture: the session is closed, a new one works."""


class Session:
    """One device on one blocked tab: the device's CDP connection (the emulated screen and browser live on it), the last size
    asked, and the tab's translator. `view` is "phone" (the touch page: the phone's screen and browser, screenshots, touches, the
    phone's keyboard through the relay), "pc" (the same screenshots at the PC window's size with the desktop browser: mouse, wheel and
    physical keyboard) or "neko" (Neko shows the worker's whole desktop; only the translator is held here)."""

    def __init__(self, tid: int, port: int, target: str, keep: bool = False, view: str = "phone", status: str = "login"):
        """`keep`: the page holds a draft the task prepared (a_valider): its size is left alone (X rebuilds its composer
        on a layout change and drops the drafts: task 114, 2026-10-10), the phone sees the desktop scaled down; no mobile
        User-Agent, no touch, no translation either (the draft is the user's own text)."""
        self.tid, self.port, self.target, self.view, self.status = tid, port, target, view, status
        self.closed = False       # set first thing by close(): a fit() that is still running starts nothing more
        self.cdp = CDP(port, timeout=20, target=target) if view != "neko" else None
        self.size, self.lock, self.used, self.keep = None, threading.Lock(), time.time(), keep
        self.touch = False        # the tab claims to be a phone (taps and drags are touches)
        self.ctl_ctx = None       # the isolated world of the native-controls script (controls.py), made when first needed
        self.base = None          # the device's screen as asked (w, h, dpr), clamped; self.size is what the tab is laid out at
        self.desktop = False      # the page is built for a desktop: the desktop browser, laid out at the width it needs
        self.wide = 0             # the width the page is laid out at (the screen's, or wider)
        self.widest = 0           # the widest it was during this take-over (the journal)
        self.href = ""            # the address it was measured on (for the journal and the logs)
        self.t0 = None            # the document it was measured on (performance.timeOrigin): another one is laid out again
        self.doc0 = None          # the document in the tab when the phone's browser was put on (loaded by the desktop worker)
        self.rest = 0             # the cut widening could not remove on this document (a decoration past the edge): not widened for again
        self.decided = False      # the page was measured: the browser it gets (phone or desktop) is chosen
        self.hidden = False       # the tab's scrollbars are hidden
        self.gen = 0              # the layout's number, carried by each frame: a point sent from an older layout is refused
        self.checked = 0.0        # when it was last measured (LAYOUT_S)
        self.device: dict = {}    # what the human's browser measured of itself (/beacon: Chrome version, keyboard), for the journal
        self.drag: dict | None = None   # a live drag in progress: the finger (or the mouse button) is down on the page ({"at", "x", "y"})
        self.captcha = False      # a captcha is on screen (controls.js fields()): sharper frames
        self.cast: "ScreenCast | None" = None   # frames pushed by Chrome while a finger drags (/stream), on a connection of their own
        self.tr: translate.PageTranslator | None = None
        self.tr_into = "fr"       # the language it writes, kept for the journal once it has stopped
        self.known: set[str] = set()   # the tabs this page had already opened: only a new one is followed
        if self.cdp:
            self.cdp.call("Page.bringToFront")
            try:   # two take-overs may share one browser: without this the tab that is not in front is frozen, and a wheel sent to it
                self.cdp.call("Emulation.setFocusEmulationEnabled", enabled=True)   # was never answered (LWS, 2027-01-02: 20 s, then an error)
            except Exception as exc:
                print(f"take-over: focus not emulated: {type(exc).__name__}: {str(exc)[:100]}", flush=True)
            self.known = set(self.children())
        else:
            self.start_translation()

    def children(self) -> list[str]:
        """The tabs the shown page opened (target=_blank, window.open), still there."""
        try:
            infos = self.cdp.call("Target.getTargets").get("targetInfos") or []
        except TimeoutError:
            raise
        except OSError:   # a browser that does not say: nothing to follow
            return []
        return [x["targetId"] for x in infos if x.get("type") == "page" and x.get("openerId") == self.target]

    flat = False   # a frame of another site is on the page: laid out at density 1, only the picture is enlarged (look_at_frames)
    own = False    # Cloudflare checks this browser: it keeps the identity it has (no phone User-Agent, no touch)
    CHECKS = ("challenges.cloudflare.com",)   # the frames in which a site checks the browser itself

    def frames(self) -> list[str]:
        """The hosts of the other sites' frames on the page (each in a process of its own, closed shadow roots included: Turnstile's)."""
        try:
            infos = self.cdp.call("Target.getTargets").get("targetInfos") or []
        except TimeoutError:
            raise
        except OSError:
            return []
        return [urllib.parse.urlsplit(x.get("url") or "").hostname or "" for x in infos if x.get("type") == "iframe" and x.get("parentId") == self.target]

    def look_at_frames(self) -> bool:
        """Sets `flat` and `own` from the frames on the page; True when one of them has just come on.
        flat: Chrome gives a frame of another site its size in real pixels, not in CSS ones: at density 2, Turnstile's 300 x 65 was
        laid out at 150 x 33, its box cut and out of reach (LWS on a phone, 2027-01-02; measured on Chrome 159). Kept until another document.
        own: the page said Android while Cloudflare's frame said Linux, and the pass is tied to the browser that got it: won as a phone, it
        is worth nothing to the agent that takes the tab back. Kept to the end of the take-over, for the same reason."""
        hosts = self.frames()
        new = (bool(hosts) and not self.flat, any(h in self.CHECKS for h in hosts) and not self.own)
        self.flat, self.own = self.flat or new[0], self.own or new[1]
        return any(new)

    def density(self, scale: float) -> float:
        return 1.0 if self.flat else scale

    def reapply(self) -> None:
        """The same layout with the density and the browser look_at_frames() chose: the width does not change, a captcha does not start over."""
        w, h, scale = self.size
        if self.desktop:
            phone.desktop_size(self.cdp, w, h, self.density(scale), hide_bars=self.hidden)
            return
        if self.own and self.touch:
            phone.plain(self.cdp)
            self.touch = False
        phone.apply(self.cdp, w, h, self.density(scale))

    shown = None  # the document (performance.timeOrigin) in the last picture sent
    acted = 0.0   # when a click or a key last went to the page: it may be changing (QUICK_S)
    STALE = re.compile(r"Cannot find context|script error|No frame|navigated|Target closed", re.I)

    def ctl(self, expression: str):
        """`jevCtl.<expression>` (controls.js) in the tab's own isolated world, as data; None when the tab has no answer (no control, no
        script). The world is made with Page.createIsolatedWorld (no Runtime.enable), and the script is put in only right after the
        world was made here: a cached context id that no longer answers is stale (ids restart in each new renderer process: it can now be
        the SITE's own world, where the script must never go), so the world is made again. Only a stale context is retried; a timeout or a
        closed connection raises like any other CDP call (the handler drops the session: a socket cut in the middle of a frame is not
        safe to read on)."""
        if not self.cdp:
            return None

        def run(expr: str):
            r = self.cdp.call("Runtime.evaluate", expression=expr, contextId=self.ctl_ctx, returnByValue=True)
            if r.get("exceptionDetails"):
                raise OSError("script error")
            return (r.get("result") or {}).get("value")

        try:
            for _ in range(2):
                fresh = False
                try:
                    if self.ctl_ctx is None:
                        frame = self.cdp.call("Page.getFrameTree")["frameTree"]["frame"]["id"]
                        self.ctl_ctx = self.cdp.call("Page.createIsolatedWorld", frameId=frame, worldName=controls.WORLD)["executionContextId"]
                        fresh = True
                    raw = run(controls.call(expression))
                    if raw is None:
                        if not fresh:   # a cached id without the script: stale, not a world to inject into
                            self.ctl_ctx = None
                            continue
                        self.cdp.call("Runtime.evaluate", expression=controls.script(), contextId=self.ctl_ctx)
                        raw = run(controls.call(expression))
                    return json.loads(raw) if raw else None
                except OSError as exc:
                    if not self.STALE.search(str(exc)):
                        raise
                    self.ctl_ctx = None
        except (KeyError, TypeError, ValueError, AttributeError):
            pass
        return None

    def capture(self, **how) -> str:
        """The page's picture (base64). Asked while the page changes, Chrome may never answer (measured 2026-12-30: 1 of 51 sign-ins, the
        phone frozen for 20 s and more, « Done » included): after SHOT_S the connection is closed, which lets everyone waiting for it go,
        and `Wedged` tells the caller to start again on a new one, which answers at once."""
        c, again = self.cdp, time.time() - LOST.pop(self.tid, 0) < SLOW_S   # one retry only: a later frame starts at SHOT_S
        c.sock.settimeout(c._timeout if again else QUICK_S if time.time() - self.acted < SHOT_S else SHOT_S)
        try:
            if self.flat and self.size and self.size[2] > 1:   # the density the page does not have is given to its picture
                at = c.call("Page.getLayoutMetrics").get("cssVisualViewport") or {}   # a clip is placed in the document: where the screen is in it
                how["clip"] = {"x": at.get("pageX", 0), "y": at.get("pageY", 0), "width": self.size[0], "height": self.size[1], "scale": self.size[2]}
            data = c.call("Page.captureScreenshot", format="jpeg", optimizeForSpeed=True, **how)["data"]
            c.sock.settimeout(c._timeout)
            return data
        except TimeoutError as exc:
            LOST[self.tid] = time.time()
            self.closed = True
            c.close()
            raise Wedged("the page changed while it was being photographed") from exc

    def picture(self) -> tuple[str, tuple | None]:
        """The frame for the take-over page, and the part of it that is the page (page_area, a draft only)."""
        sharp = self.captcha or self.drag   # a captcha's text is drawn to be hard to read: no compression noise on top
        # a page shown scaled down (a desktop page on a phone) has smaller letters: less compression on them
        data = self.capture(quality=90 if sharp else 75 if self.keep or self.view == "pc" or self.desktop else 62)
        if not self.keep:
            return data, None
        seen = jpeg_size(base64.b64decode(data))   # a draft's page may be laid out smaller than its window (a jev step's 1120 x 780) while
        self.size = (*seen, 1.0) if seen else self.size   # the capture is the whole window: a point of it is the window's
        return data, page_area(inner_size(self.cdp), seen)   # a point stays the window's: the page shows the picture cropped

    def escape_open_list(self) -> None:
        """Close the native list or picker that the focused control has open (the widget Chrome draws outside the page, which nobody could
        see: the user's touch on task 874 left one, and it keeps the next touches for itself). Escape is sent ONLY while the control
        reports itself open (`:open`): to a site, Escape closes its own modal and runs its handlers. Never raises."""
        try:
            if self.ctl("openActive()"):
                for kind in ("keyDown", "keyUp"):
                    self.cdp.call("Input.dispatchKeyEvent", type=kind, key="Escape", code="Escape", windowsVirtualKeyCode=27)
        except Exception as exc:
            print(f"take-over: native list not closed: {type(exc).__name__}: {str(exc)[:100]}", flush=True)

    def after_touch(self, before):
        """What a touch or a Tab did to the focus: a new native control that took it (its sheet, and its open widget closed), a field with
        suggestions that has it (the « Suggestions » button), the text field that has it (the phone's keyboard goes there: `field`, or
        `field: None` when none has it, so the page closes its keyboard), or nothing. → the answer's extra keys."""
        info = self.ctl("activeInfo()")
        if not info:
            return {"field": self.ctl("field()")}
        if info["kind"] == "list":
            return {"suggest": {"id": info["id"]}, "field": self.ctl("field()")}
        if info["id"] == before:
            return {}
        found = self.ctl("active()")
        self.escape_open_list()
        return {"control": found} if found else {}

    def start_translation(self) -> None:
        """The translator of this tab, unless it is a draft, a local-only instance or there is no key. A failure here never
        takes the take-over down: the page is simply not translated."""
        if self.keep or self.tr or self.closed or not translating():
            return
        try:
            self.tr = translate.PageTranslator(self.port, self.target, TR_MODE.get(self.tid, "auto")).start()
            self.tr_into = getattr(self.tr, "lang", "fr")
        except Exception as exc:
            print(f"take-over: translation not started: {type(exc).__name__}: {str(exc)[:120]}", flush=True)
            self.tr = None

    def fit(self, w: int, h: int, dpr: float) -> None:
        if self.keep:
            if not self.size:
                r = self.cdp.call("Runtime.evaluate", expression="[innerWidth, innerHeight]", returnByValue=True)
                v = (r.get("result") or {}).get("value") or [1920, 959]
                self.size = (int(v[0]), int(v[1]), 1.0)
                self.escape_open_list()
            return
        if self.view == "pc":   # the PC window's size, the desktop browser as it is (no User-Agent, no touch)
            base = (max(320, min(w, 2560)), max(300, min(h, 1600)), round(max(1.0, min(dpr, 2.0)), 2))
        else:
            base = (max(320, min(w, 900)), max(400, min(h, 2000)), round(max(1.0, min(dpr, 2.0)), 2))
        if base != self.base and not (self.drag and self.base):   # the first frame, or the screen changed (rotation, window, keyboard)
            first, same_width = self.base is None, bool(self.base) and self.base[0] == base[0]
            self.base = base
            self.look_at_frames()
            self.layout(first, same_width)
            if first:
                self.escape_open_list()
                self.start_translation()   # unless closed meanwhile
            return
        if not self.drag and time.monotonic() - self.checked > LAYOUT_S:
            self.relayout()

    def measure(self) -> dict | None:
        """How much of the page the screen cuts (controls.js layout()), None when the tab cannot say (no page, no script)."""
        m = self.ctl("layout()")
        return m if isinstance(m, dict) and "sw" in m else None

    def cut(self, m: dict) -> int:
        """What the screen cuts of the page, the PC's own scrollbar aside: at the window's width with its bars shown, a page exactly as wide
        as the window (a 100vw box) passes under the bar by its width; that is no reason to scale the page down by 1 % (review 2026-11-22)."""
        over = phone.overflow(m)
        bar = max(0, int(m.get("iw", 0)) - int(m.get("cw", 0)))
        right = max(0, int(m.get("sw", 0)) - int(m.get("cw", 0)))
        if not self.hidden and bar and right <= bar:
            over -= right
        return over

    def layout(self, first: bool, same_width: bool = False) -> None:
        """Lay the tab out for the device, from the page as it is (nothing loaded again, nothing remembered: a new session, a restarted
        service, decide the same from the same page). On a phone, first: the phone's screen, then the page measured on it (decide()). A
        PC: the desktop browser, at the window's width or the page's. Only the screen's height changed (the phone's keyboard, the bar): the
        width the page has stays, never narrowed and widened again (a slider starts over when its page is resized)."""
        w, h, dpr = self.base
        if first and self.view == "phone":
            phone.apply(self.cdp, w, h, self.density(dpr))
            self.size, self.wide = (w, h, dpr), w
            self.widest = max(self.widest, w)
            self.decide(self.measure())
            return
        if self.view == "pc":
            self.desktop, self.decided = True, True
        self.size_to(self.wide if same_width and self.wide else w)
        self.widen()

    def decide(self, m: dict | None) -> None:
        """The browser this tab gets on a phone, once, from the page measured on the phone's screen. A page built for a phone (a viewport
        that follows the device, nothing cut, or a cut that widening does not shrink: a decoration past the edge of a phone page) keeps the
        phone's width and gets the phone's browser (User-Agent, touch); any other page keeps the desktop browser it was loaded with and is
        laid out at the width it needs. A page that cannot be measured yet (loading, no script) gets the phone's browser for now, as before,
        and is decided at the first measure (relayout). The pages loaded later in this take-over are loaded with the browser chosen here,
        so they keep it: their scripts chose mouse or touch with it."""
        w, h, dpr = self.base
        desktop = False
        if m:
            self.decided = True
            if not phone.fits(m):
                desktop = True
                if m.get("resp"):   # a phone page with something past its edge? its cut stays the same at any width
                    over = phone.overflow(m)
                    phone.apply(self.cdp, w + over, round(h * (w + over) / w), self.density(dpr))
                    wider = self.measure()
                    phone.apply(self.cdp, w, h, self.density(dpr))
                    if wider and phone.overflow(wider) >= over:
                        desktop, self.rest = False, over
        if desktop:
            self.desktop, self.touch = True, False
            self.size_to(w)
            self.widen(None)
            return
        self.desktop = False
        try:
            if self.own:
                pass
            elif stealth_enabled():
                phone.identity(self.cdp, phone.ua_profile(self.cdp, self.port))
            else:
                phone.touch(self.cdp)   # touch input only: no spoofed phone identity when stealth is off
            self.touch = not self.own
            self.doc0 = (m or {}).get("t0") or self.ctl("doc()")
        except Exception as exc:   # the size alone, as before: a take-over never fails on the User-Agent
            print(f"take-over: mobile browser not applied: {type(exc).__name__}: {str(exc)[:120]}", flush=True)
            self.touch = False
            try:
                phone.clear(self.cdp)
            except Exception:
                pass
            phone.apply(self.cdp, w, h, self.density(dpr))
        self.size, self.wide = (w, h, dpr), w
        self.t0, self.href, self.checked = (m or {}).get("t0"), (m or {}).get("href", ""), time.monotonic()

    def size_to(self, width: int) -> None:
        """The tab laid out `width` CSS px wide, as tall as the device's screen is for that width (the capture fills it once scaled)."""
        w, h, dpr = self.base
        height = min(TALL_MAX, round(h * width / w))
        scale = phone.scale_for(w, width, dpr)
        if self.desktop:
            self.hidden = self.view == "phone" or width > w
            mark_bars(self.tid, self.hidden)
            phone.desktop_size(self.cdp, width, height, self.density(scale), hide_bars=self.hidden)
        else:
            phone.apply(self.cdp, width, height, self.density(scale))
        if (width, height, scale) != self.size:
            self.gen += 1
        self.size, self.wide = (width, height, scale), width
        self.widest = max(self.widest, width)

    def widen(self, m: dict | None = None) -> None:
        """A page the screen cuts (wider than it, or starting left of it) gets the width it needs, as a phone's browser lays out a desktop
        page: five steps at most (phone.wider: the cut, then the cut over what the last step gave back), never past phone.WIDE_MAX, and
        back to the best width seen when widening does not help (a page whose overflow follows the screen's width). What is left cut then
        is remembered for this document (rest): the page is not widened for it again every LAYOUT_S (review of 2026-11-22: 448 → 488 →
        448 at each check)."""
        m = m or self.measure()
        self.checked = time.monotonic()
        if not m:
            return
        self.t0, self.href = m.get("t0"), m.get("href", "")
        best, before = (self.cut(m), self.wide), None
        for _ in range(5):
            want = phone.wider(self.wide, self.cut(m), before)
            if want <= self.wide:
                break
            before = (self.wide, self.cut(m))
            self.size_to(want)
            m = self.measure()
            if not m:
                return
            if self.cut(m) >= best[0]:
                break
            best = (self.cut(m), self.wide)
        if best[1] != self.wide:
            self.size_to(best[1])
        self.rest = best[0]

    def relayout(self) -> None:
        """The page measured again (every LAYOUT_S, never during a drag). Not decided yet: decided now (a desktop page drops the phone's
        browser it got for the meantime). Another document (performance.timeOrigin, not the address: a replaceState that adds a parameter
        is the same page) is laid out again from the screen's width, unless a captcha is on screen (a slider starts over when its page is
        resized). The same page cut by more than what widening could not remove is widened."""
        m = self.measure()
        self.checked = time.monotonic()
        if not m:
            return
        if m.get("t0") != self.t0 and self.flat and not self.frames():   # another page, without such a frame: its own density again
            self.flat = False
            self.reapply()
        elif self.look_at_frames():
            self.reapply()
        if self.view == "phone" and not self.decided:
            self.decided = True
            if not phone.fits(m):
                try:
                    phone.plain(self.cdp)
                except Exception:
                    pass
                self.desktop, self.touch = True, False
                self.size_to(self.base[0])
                self.widen(None)
            return
        if m.get("t0") != self.t0 and not self.captcha:
            self.rest = 0
            if self.wide != self.base[0]:
                self.size_to(self.base[0])
                m = self.measure()
            self.widen(m)
        elif self.cut(m) > self.rest + (0 if self.desktop or self.view == "pc" else 2):   # a phone page keeps its pixel or two of rounding
            self.widen(m)

    def drag_touch(self) -> bool:
        """Whether a drag on this tab is a finger (touch events) or the mouse. A finger only on a page loaded while the tab claimed to be a
        phone: the page the desktop worker loaded set up its slider for the mouse (it saw no touch screen), and a touch drag sends no
        mousemove (measured 2026-11-22: a slider bound to the mouse at load received touchmove only)."""
        if not self.touch:
            return False
        now = self.ctl("doc()")
        return now is not None and self.doc0 is not None and now != self.doc0

    def screencast(self) -> "ScreenCast":
        """Chrome's pushed frames of this tab, at the emulated size (started on the first /stream, stopped by sweep when left alone)."""
        if not self.cast or self.cast.stopped:
            w, h, dpr = self.size or (390, 700, 2)
            self.cast = ScreenCast(self.port, self.target, int(w * dpr), int(h * dpr), 90 if self.captcha else 80)
        return self.cast

    def journal(self, stats: dict | None, lang: str) -> None:
        """What this take-over did to the tab, as one line of the task's journal (the user sees it in the back-office)."""
        parts = []
        if self.base and self.widest > self.base[0]:
            parts.append(f"{'desktop ' if self.desktop else ''}page laid out {self.widest} px wide to show it whole on a {self.base[0]} px screen")
        if stats and stats["texts"]:
            line = translate.summary(stats, lang, self.tr_into)
            parts.append(line[0].lower() + line[1:])
        if self.device:
            parts.append(device_line(self.device))
        if not parts:
            return
        try:
            con = db.connect()
            try:
                db.add_event(con, self.tid, "note", ("Take-over on phone: " if self.view == "phone" else "Take-over on PC: ") + "; ".join(parts))
                con.commit()
            finally:
                con.close()
        except Exception:
            pass

    def close(self) -> None:
        """The agent's tab back, as it was: the original text first (nothing a late answer can write again), then its own screen and
        browser, then the connection. The session is marked closed before anything else, and the session's lock is taken (it is
        held by a /shot that is loading the mobile version): a fit() that is running finds the flag and starts no translator, and the
        connection is never read by two threads. A lock held longer than LOCK_S (a wedged screenshot) is not waited for."""
        self.closed = True
        got = self.lock.acquire(timeout=LOCK_S)
        try:
            try:
                drag_up(self)   # a finger left down (the phone went away mid-drag) comes up before anything else
            except Exception:
                pass
            if self.cast:
                self.cast.stop()
                self.cast = None
            stats, lang = None, "unknown"
            if self.tr:
                lang = self.tr.info.get("lang", "unknown")
                try:
                    stats = self.tr.stop()
                except Exception:
                    pass
                self.tr = None
            mark_bars(self.tid, False)   # whatever happened, the tab's scrollbars are shown again when the session ends
            if self.cdp:
                try:
                    if not self.keep:
                        desktop(self.cdp)
                except Exception:
                    pass
                try:
                    self.cdp.close()
                except Exception:
                    pass
        finally:
            if got:
                self.lock.release()
        self.journal(stats, lang)


def times(n: int) -> str:
    return "once" if n == 1 else f"{n} times"


def device_line(d: dict) -> str:
    """What the human's own browser measured (/beacon), in English: its Chrome, whether the keyboard shrank the page as the page asks
    (interactive-widget), whether a field typed through the relay. The only way to know what the real phone does (2026-11-21: the
    Pixel 8 Pro is not reachable from here)."""
    parts = [f"Chrome {d['chrome']}" if d.get("chrome") else "unknown browser"]
    if "kb" in d:
        parts.append(f"keyboard open, page shrunk by {d['kb']} px" if d["kb"] > 0 else "keyboard: the page did not shrink")
    if d.get("vk") is not None:
        parts.append("virtual keyboard API available" if d["vk"] else "no virtual keyboard API")
    if d.get("typed"):
        parts.append(f"phone keyboard used {times(d['typed'])}")
    if d.get("relay_late"):
        parts.append(f"keyboard requested after the server's reply {times(d['relay_late'])}")
    return "device: " + ", ".join(parts)


def desktop(c: CDP) -> None:
    """The tab's own size and browser back (phone.clear). A clear alone leaves a size set by a connection that died (a
    reconciler restart, a phone gone): an explicit "no override" (0, 0) first, then the clear, undoes it (checked 2026-10-10)."""
    phone.clear(c)


SESSIONS: dict[int, Session] = {}
FOLLOW: dict[int, list[str]] = {}   # task -> the tabs the human went through: the page, then the tab it opened (the last one is shown)
OPENED_S = 15   # a tab that opens within this long after a gesture of the human is theirs
LOST: dict[int, float] = {}   # task -> when a capture of its page was last lost (Session.capture)
TR_MODE: dict[int, str] = {}                 # task -> "auto" | "on" | "off": what the human chose for the translation, kept across devices
HOLDERS: dict[int, tuple[str, float]] = {}   # task -> (the device driving its page, when it last showed up)
_SLOCK = threading.Lock()


def hold(tid: int, client: str, take: bool = False) -> bool:
    """Whether this device drives the task's page: it held it already, nobody did within HOLD_S, or it takes it
    (« Prendre la main ici »). A device without an id (an old page) always drives: nothing changes for it."""
    if not client:
        hands.mark(tid)
        return True
    with _SLOCK:
        h, now = HOLDERS.get(tid), time.time()
        if h and h[0] != client and now - h[1] < HOLD_S and not take:
            return False
        HOLDERS[tid] = (client, now)
    hands.mark(tid)   # the run that still goes keeps off this page
    return True


def leave(tid: int, client: str) -> bool:
    """The device that drives the page lets it go (its page closed): only that device can, never another one."""
    with _SLOCK:
        h = HOLDERS.get(tid)
        if client and h and h[0] == client:
            HOLDERS.pop(tid, None)
            hands.clear(tid)
            return True
    return False


def session(tid: int, view: str = "phone") -> Session:
    """The task's session of this kind. A session of the other kind (a phone, then a PC, or the reverse) is closed first: the tab
    is then back to the agent for an instant, with its original text."""
    while True:
        stale = None
        with _SLOCK:
            s = SESSIONS.get(tid)
            if s and s.view == view:
                return s
            if s:
                stale = SESSIONS.pop(tid)
            else:
                con = db.connect()
                try:
                    t = con.execute("select * from tasks where id=?", (tid,)).fetchone()
                    if not t:
                        raise LookupError("the task no longer exists")
                    port, target = blocked_tab(con, t)
                finally:
                    con.close()
                s = SESSIONS[tid] = Session(tid, port, target, keep=t["status"] == "a_valider", view=view, status=t["status"])
                return s
        stale.close()


def drop(tid: int, only: Session | None = None) -> None:
    """Close the task's session; with `only`, that one and never the one that already took its place."""
    with _SLOCK:
        if only is not None and SESSIONS.get(tid) is not only:
            return
        s = SESSIONS.pop(tid, None)
    if s:
        s.close()


def follow(s: Session) -> bool:
    """A gesture opened a new tab (« Connexion » on lws.fr, 2027-01-02: the button looked dead, three clicks left three hidden tabs): the
    take-over goes to it, as a phone's browser does. True: the session is closed, the next one shows that tab. Never on a draft."""
    if s.keep or not s.cdp or s.drag or time.time() - s.acted > OPENED_S:
        return False
    with s.lock:
        if s.closed:
            return False
        new = [x for x in s.children() if x not in s.known]
    if not new:
        return False
    from .reconciler import _own_tab
    con = db.connect()
    try:
        _own_tab(worker_of(con.execute("select * from tasks where id=?", (s.tid,)).fetchone()), new[-1], s.tid)
    finally:
        con.close()
    FOLLOW[s.tid] = [x for x in FOLLOW.get(s.tid, []) if x != s.target] + [s.target, new[-1]]
    drop(s.tid, s)
    return True


def previous_tab(s: Session) -> bool:
    """« Previous tab »: back to the page that opened this one, which closes (what Back does on a phone)."""
    path = FOLLOW.get(s.tid, [])
    if len(path) < 2 or path[-1] != s.target:
        return False
    port = s.port
    FOLLOW[s.tid] = path[:-1]
    drop(s.tid, s)
    c = CDP(port, timeout=10)
    try:
        c.call("Target.closeTarget", targetId=path[-1])
    finally:
        c.close()
    return True


def busy() -> list[int]:
    """The tasks a human is taking over right now (a session used within IDLE_S): the reconciler does not restart under them (#95)."""
    now = time.time()
    return sorted(tid for tid, s in list(SESSIONS.items()) if now - s.used < IDLE_S)


def sweep() -> None:
    """Give the agent its desktop back: sessions of tasks no longer waiting, or left alone for IDLE_S; and lift a finger left down."""
    for s in list(SESSIONS.values()):
        if s.cast and time.time() - s.cast.used > CAST_IDLE_S:
            s.cast.stop()
            s.cast = None
        if s.drag and time.time() - s.drag["at"] > DRAG_LEFT_S and s.lock.acquire(timeout=1):
            try:
                drag_up(s)
            except Exception:
                pass
            finally:
                s.lock.release()
    for tid, s in list(SESSIONS.items()):
        t = _task(tid)
        if not t or t["status"] not in HUMAN or time.time() - s.used > IDLE_S:
            drop(tid)
            if not t or t["status"] not in HUMAN:
                FOLLOW.pop(tid, None)
    with _SLOCK:
        for tid, (_, at) in list(HOLDERS.items()):
            if time.time() - at > IDLE_S:
                HOLDERS.pop(tid, None)


def resume(con, tid: int) -> str:
    """« C'est fait » / « J'ai cliqué « … » »: the step done by hand (human.py: the task goes on, a pilot with it), or the
    final click of an a_valider (the task ends through the host, the normal way)."""
    from . import human
    from .service import Refused
    t = con.execute("select status from tasks where id=?", (tid,)).fetchone()
    try:
        if t and t["status"] == "a_valider":
            return human.finish(con, tid, TAKE_OVER)
        return human.step_done(con, tid, TAKE_OVER)
    except Refused as exc:
        raise Undone(str(exc)) from exc


class Undone(Exception):
    """A take-over action the task refused (already resumed, not waiting): the page says so, never « c'est noté »."""


def send_back(con, tid: int, text: str, cant: bool = False) -> str:
    """« Renvoyer à l'IA »: what the human says goes to the IA, the task is « en cours » again (human.send_back)."""
    from . import human
    from .service import Refused
    try:
        return human.send_back(con, tid, text, TAKE_OVER, cant=cant)
    except Refused as exc:
        raise Undone(str(exc)) from exc


def skip(con, tid: int) -> str:
    """« Ignorer »: the human will not do this step; the task goes on without that site (human.ignore)."""
    from . import human
    from .service import Refused
    try:
        return human.ignore(con, tid, TAKE_OVER)
    except Refused as exc:
        raise Undone(str(exc)) from exc


def translating() -> bool:
    """Whether a tab held by a human is translated on this instance (TRANSLATE=0 turns it off; no key, or a local-only
    instance, makes it unavailable)."""
    return os.environ.get("TRANSLATE") != "0" and not translate.available()


def tr_info(s: "Session | None") -> dict | None:
    """The translation's state for the page's buttons: None when this tab is not translated at all (a draft, no key, a
    local-only instance), else the page's language, whether it is being translated, how far, and why not."""
    tr = s.tr if s else None   # read once: a session closing at this moment sets it to None
    if not tr:
        return None
    snap = tr.snapshot()
    snap["lang_name"] = translate.language_name(snap["lang"])   # the English name: the take-over page's menu row
    snap["into"] = translate.language_name(getattr(tr, "lang", "fr"))
    return snap


def forget(tid: int) -> None:
    """The task is over: its take-over link stops working (the token goes)."""
    drop(tid)
    with _SLOCK:
        HOLDERS.pop(tid, None)
        TR_MODE.pop(tid, None)
    tok = TOKENS / f"{tid}.token"
    if tok.exists():   # kept as « ended »: its own link then says what became of the task, a guessed one says nothing
        tok.replace(TOKENS / f"{tid}.ended")


KEYS = {"Enter": (13, "\r"), "Backspace": (8, ""), "Tab": (9, ""), "Delete": (46, ""), "Escape": (27, ""), "ArrowLeft": (37, ""),
        "ArrowUp": (38, ""), "ArrowRight": (39, ""), "ArrowDown": (40, ""), "Home": (36, ""), "End": (35, ""), "PageUp": (33, ""),
        "PageDown": (34, ""), " ": (32, " ")}
SHORTCUTS = {"a": "selectAll", "z": "undo", "y": "redo", "x": "cut", "c": "copy"}   # Ctrl/Cmd + letter on the PC: Chrome's editing commands
OPS_MAX = 400   # keyboard operations in one request (a pasted text is one)
POINTER = {"tap": ("x", "y"), "drag": ("points",), "scroll": ("dy",), "wheel": ("x", "y"), "hover": ("x", "y"), "press": ("x", "y")}   # actions at a point
DRAG_GAP_MS = 60      # a live drag's points are replayed with the time they took, a long pause cut to this (the network's gaps are not the finger's)
DRAG_LEFT_S = 5       # a finger down this long without news (the phone went away mid-drag) is lifted by sweep()


class ScreenCast:
    """Frames pushed by Chrome (Page.startScreencast) on a CDP connection of their own, read by a thread: during a drag the image follows
    the finger at the page's own pace (a captured screenshot takes ~130 ms, so polling stays near 4 frames a second, measured 2026-11-21 on a
    slider, #93). Each frame is acknowledged at once; the latest one is kept for /stream."""

    area, inner, measured = None, None, 0.0   # measure()

    def __init__(self, port: int, target: str, w: int, h: int, quality: int):
        self.port, self.target = port, target
        self.c = CDP(port, timeout=10, target=target)
        self.c.sock.settimeout(None)   # the reader waits for frames as long as needed; stop() closes the socket
        self.cond, self.send_lock = threading.Condition(), threading.Lock()
        self.frame, self.seq, self.stopped, self.used, self._id = None, 0, False, time.time(), 10_000
        self.size = (0, 0)   # the page's own size, in the CSS pixels its gestures are given in
        self._send("Page.startScreencast", format="jpeg", quality=quality, maxWidth=w, maxHeight=h, everyNthFrame=1)
        threading.Thread(target=self._run, daemon=True, name="screencast").start()

    def _send(self, method: str, **params) -> None:
        """A command without waiting for its answer (the reader skips answers): the screencast's own start, acks and stop."""
        with self.send_lock:
            self._id += 1
            payload = json.dumps({"id": self._id, "method": method, "params": params}).encode()
            mask, n = os.urandom(4), len(payload)
            head = bytes([0x81]) + (bytes([0x80 | n]) if n < 126 else bytes([0x80 | 126]) + n.to_bytes(2, "big") if n < 65536
                                    else bytes([0x80 | 127]) + n.to_bytes(8, "big"))
            self.c.sock.sendall(head + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(payload)))

    def _run(self) -> None:
        try:
            while not self.stopped:
                msg = b""
                while True:
                    b1, data = self.c._frame()
                    msg += data
                    if b1 & 0x80:
                        break
                if b1 & 0x0F not in (0, 1):
                    continue
                r = json.loads(msg)
                if r.get("method") == "Page.screencastFrame":
                    p = r["params"]
                    self._send("Page.screencastFrameAck", sessionId=p["sessionId"])
                    with self.cond:
                        seen = p.get("metadata") or {}
                        self.size = (seen.get("deviceWidth") or 0, seen.get("deviceHeight") or 0)
                        self.frame, self.seq = base64.b64decode(p["data"]), self.seq + 1
                        self.cond.notify_all()
        except Exception:
            pass
        finally:
            self.stopped = True
            with self.cond:
                self.cond.notify_all()

    def next(self, seq: int, timeout: float) -> tuple[int, bytes | None]:
        """The first frame after `seq` (or the latest one when none came within `timeout`)."""
        self.used = time.time()
        with self.cond:
            self.cond.wait_for(lambda: self.seq > seq or self.stopped, timeout)
            return self.seq, self.frame

    def measure(self) -> None:
        """self.area (page_area) for these frames, asked on a connection of its own (this one belongs to the reader). The window is
        pictured again only when the size the tab is laid out at has changed."""
        self.measured = time.time()
        try:
            c = CDP(self.port, timeout=3, target=self.target)
            try:
                inner = inner_size(c)
                if inner != self.inner:
                    shot = c.call("Page.captureScreenshot", format="jpeg", quality=1, optimizeForSpeed=True)["data"]
                    self.area, self.inner = page_area(inner, jpeg_size(base64.b64decode(shot))), inner
            finally:
                c.close()
        except (OSError, KeyError, ValueError):
            pass   # the page is changing: the last answer stays

    def stop(self) -> None:
        if self.stopped:
            return
        self.stopped = True
        try:
            self._send("Page.stopScreencast")
        except Exception:
            pass
        try:
            self.c.sock.shutdown(2)
        except OSError:
            pass
        try:
            self.c.close()
        except Exception:
            pass


STREAM_S = 60      # one /stream lasts at most this long (a drag is a few seconds; the page asks again if needed)
CAST_IDLE_S = 15   # a screencast nobody read for this long is stopped by sweep()


def drag_moves(s: "Session", pts: list) -> tuple[int, dict]:
    """A live drag's points as the finger made them, each after the time it really took (a person's pace and hesitations, not a path
    replayed evenly), the session's lock taken for each point only: a frame can be captured between two of them, so the image follows."""
    for p in list(pts)[:200]:
        time.sleep(max(0.0, min(float(p[2] if len(p) > 2 else 16), DRAG_GAP_MS)) / 1000)
        with s.lock:
            if not s.drag or s.closed:
                return 409, {"error": "No drag in progress."}
            w, h = (s.size or (390, 700, 2))[:2]
            x, y = float(p[0]) * w, float(p[1]) * h
            if s.drag.get("touch"):
                s.cdp.call("Input.dispatchTouchEvent", type="touchMove", touchPoints=[{"x": x, "y": y}])
            else:
                s.cdp.call("Input.dispatchMouseEvent", type="mouseMoved", x=x, y=y, button="left", buttons=1)
            s.drag.update(at=time.time(), x=x, y=y)
            s.used = time.time()
    return 200, {"ok": True}


def drag_up(s: "Session") -> None:
    """The finger (or the mouse button) of a live drag comes up where it was; nothing when none is down."""
    d, s.drag = s.drag, None
    if not d or not s.cdp:
        return
    if d.get("touch"):
        s.cdp.call("Input.dispatchTouchEvent", type="touchEnd", touchPoints=[])
    else:
        s.cdp.call("Input.dispatchMouseEvent", type="mouseReleased", x=d["x"], y=d["y"], button="left", buttons=0, clickCount=1)


def _view(v) -> str:
    return v if v in ("phone", "pc") else "phone"


def device_facts(body: dict) -> dict:
    """The beacon's facts, bounded (it comes from the page: never trusted beyond a number or a flag)."""
    def num(k, hi):
        try:
            return max(0, min(int(body[k]), hi)) if k in body else None
        except (TypeError, ValueError):
            return None
    return {"chrome": num("chrome", 999), "kb": num("kb", 4000), "typed": num("typed", 100000), "relay_late": num("relay_late", 100000),
            "vk": bool(body["vk"]) if "vk" in body else None}


def press(c, key: str, mods: int = 0, n: int = 1, commands: list | None = None) -> None:
    """A key pressed n times in the tab (CDP modifiers: 1 Alt, 2 Ctrl, 4 Meta, 8 Shift)."""
    vk, text = KEYS.get(key, (ord(key.upper()) if len(key) == 1 else 0, ""))
    code = "Space" if key == " " else key if key in KEYS else f"Key{key.upper()}" if len(key) == 1 and key.isalpha() else key
    for _ in range(max(1, min(n, 200))):
        c.call("Input.dispatchKeyEvent", type="keyDown", key=key, code=code, windowsVirtualKeyCode=vk, modifiers=mods,
               **({"text": text} if text and not mods & 6 else {}), **({"commands": commands} if commands else {}))
        c.call("Input.dispatchKeyEvent", type="keyUp", key=key, code=code, windowsVirtualKeyCode=vk, modifiers=mods)


def type_ops(s: "Session", ops: list) -> dict:
    """The keyboard, in order: {"t": text} typed (Input.insertText: a capital, an accent, an emoji or a word Gboard composed arrive as
    they are), {"k": key, "m": modifiers, "n": times} pressed (Backspace, Enter, arrows… and Ctrl/Cmd + a, z, y, x, c on the PC),
    {"r": text} replacing the whole field (a password manager filled the relay: select all, then the text). Enter on a select, a colour
    or a file field opens the sheet instead (the browser would open its invisible widget); Tab can land on such a control. → the
    answer's extra keys (control, suggest, field, copied)."""
    c, extra = s.cdp, {}
    for op in list(ops)[:OPS_MAX]:
        if "t" in op:
            text = str(op["t"])[:2000]
            if text:
                c.call("Input.insertText", text=text)
        elif "r" in op:
            press(c, "a", 2, commands=["selectAll"])
            c.call("Input.insertText", text=str(op["r"])[:2000])
        elif "k" in op:
            key, mods, n = str(op["k"]), int(op.get("m") or 0) & 15, int(op.get("n") or 1)
            if key == "Enter" and not mods:
                info = s.ctl("activeInfo()")
                if info and info["kind"] in ENTER_OPENS:
                    found = s.ctl("active()")
                    if found:
                        return {"control": found}
            if len(key) == 1 and key.lower() in SHORTCUTS and mods & 6:
                if key.lower() in "cx":   # the worker's selection goes to the PC's clipboard (the page writes it)
                    extra["copied"] = s.ctl("selection()") or ""
                press(c, key.lower(), mods, n, commands=[SHORTCUTS[key.lower()]] if not (key.lower() == "z" and mods & 8) else ["redo"])
                continue
            if key not in KEYS:
                raise ValueError(f"unknown key: {key[:20]}")
            before = s.ctl("activeId()") if key == "Tab" else 0
            press(c, key, mods, n)
            if key == "Tab":   # the focus reached a native control, a field with suggestions or another text field
                extra.update(s.after_touch(before))
                if extra.get("control"):
                    return extra
    return extra

GONE = """<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex"><title>{title}</title><style>
:root{{color-scheme:light dark;--bg:#f5f5f7;--fg:#1d1d1f;--mut:#6e6e73;--acc:#0071e3;--card:#fff}}
@media (prefers-color-scheme:dark){{:root{{--bg:#000;--fg:#f5f5f7;--mut:#98989d;--acc:#0a84ff;--card:#1c1c1e}}}}
body{{margin:0;min-height:100dvh;display:flex;align-items:center;justify-content:center;background:var(--bg);color:var(--fg);
font:16px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",system-ui,sans-serif;padding:24px 16px;box-sizing:border-box}}
main{{max-width:420px;width:100%;background:var(--card);border-radius:16px;padding:22px 20px;box-shadow:0 1px 2px rgba(0,0,0,.05),0 4px 16px rgba(0,0,0,.06)}}
h1{{font-size:20px;margin:0 0 8px;letter-spacing:-.01em}}p{{margin:0 0 10px;color:var(--mut)}}
a{{display:inline-block;margin-top:6px;color:var(--acc);font-weight:600;text-decoration:none}}
</style></head><body><main><h1>{title}</h1><p>{text}</p>{more}</main></body></html>"""


def gone_page(tid: int, t) -> bytes:
    """The page of a link whose task is over or deleted: what happened and where to see the task."""
    if t is None:
        title, text, more = "This task has been deleted", f"Task #{tid} no longer exists: this link goes nowhere.", ""
    else:
        status = STATUS_FR.get(t["status"], t["status"])
        title = "This task is finished" if t["status"] in ("termine", "echec", "annulee") else "This task no longer needs anything from you"
        text = f"Task #{tid} ({status}): nothing left to do here."
        if t["detail"]:
            text += f" {_esc(t['detail'][:200])}"
        more = f'<a href="{_esc(office_link(tid))}">See the task</a>'
    # in the back-office's panel (?embed=<its origin>) there is nothing to show: the panel closes and says it
    more += ("<script>(() => { const app = new URLSearchParams(location.search).get('embed'); if (app && parent !== window) "
             "parent.postMessage({browsie: 'over', text: document.querySelector('h1').textContent + '.'}, app); })();</script>")
    return GONE.format(title=title, text=text, more=more).encode()


class Handler(BaseHTTPRequestHandler):
    server_version = "jev-remote"

    def log_message(self, fmt, *args):   # one line per page load and action, never the token, never the frames
        # a malformed request (a scanner, TLS on this plain port) is logged before path/command/headers exist
        raw, headers = getattr(self, "path", "") or "", getattr(self, "headers", None)
        if ("/shot" in raw or "/hover" in raw or raw.startswith("/h/0/")) and not fmt.startswith("code"):
            return
        path = re.sub(r"^(/h/\d+/)[^/?]+", r"\1…", raw.split("?")[0])
        full = (headers.get("User-Agent") or "") if headers else ""
        chrome = re.search(r"Chrome/(\d+)", full)   # the version comes after the 80 characters kept: said apart (a phone's Chrome)
        ua = full[:80] + (f" … Chrome/{chrome.group(1)}" if chrome and len(full) > 80 else "")
        print(f"take-over: {getattr(self, 'command', None) or '?'} {path} -> {args[1] if len(args) > 1 else ''} [{ua}]", flush=True)

    def _auth(self):
        """(task id, action, token ok). A token that is wrong, or gone because the task ended (forget), is not ok: the
        page then says what became of the task (gone_page) instead of a bare 404."""
        m = re.match(r"^/h/(\d+)/([A-Za-z0-9_-]+)(/[a-z]+)?$", self.path.split("?")[0])
        if not m:
            return None, None, False
        tid = int(m.group(1))
        path = TOKENS / f"{tid}.token"
        ok = path.exists() and hmac.compare_digest(path.read_text().strip(), m.group(2))
        if not ok:   # the link of a task that ended: "ended"; a wrong token: False (a bare 404, nothing shown)
            old = TOKENS / f"{tid}.ended"
            ok = "ended" if old.exists() and hmac.compare_digest(old.read_text().strip(), m.group(2)) else False
        return tid, (m.group(3) or "/")[1:], ok

    def _query(self) -> dict:
        return dict(x.split("=", 1) for x in (self.path.split("?", 1)[1].split("&") if "?" in self.path else []) if "=" in x)

    def _send(self, code: int, body: bytes, ctype: str = "application/json; charset=utf-8", extra: dict | None = None) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, code: int, obj) -> None:
        self._send(code, json.dumps(obj, ensure_ascii=False).encode())

    def _gone(self, tid: int, t, action: str):
        """The task is over or deleted: the page in French, JSON (410) for the page's own calls."""
        if action == "live":   # a phone unlocked after the end: the page that watched learns it is over
            return self._send(200, b"event: over\ndata: {}\n\n", "text/event-stream")
        if action in ("", "watch"):
            return self._send(410 if t is None else 200, gone_page(tid, t), "text/html; charset=utf-8")
        return self._json(410, {"gone": True, "status": t["status"] if t else "supprimee",
                                "detail": (t["detail"] if t else "") or ""})

    def do_GET(self):
        font = FONTS.get(self.path.split("?")[0])   # public files of the engine, no token: the page's own typeface
        if font:
            return self._send(200, font.read_bytes(), "font/woff2", {"Cache-Control": "public, max-age=604800"})
        if self.path == f"/h/0/{PROBE}":
            return self._send(200, PROBE.encode(), "text/plain; charset=utf-8")
        tid, action, ok = self._auth()
        if tid is None:
            return self._send(404, b"not found", "text/plain; charset=utf-8")
        t = _task(tid)
        if not ok:   # a wrong token says nothing; the link of a task that ended says what became of it
            return self._send(404, b"not found", "text/plain; charset=utf-8")
        if ok == "ended":
            return self._gone(tid, t, action)
        if t is None or (action == "" and t["status"] not in HUMAN):
            return self._gone(tid, t, action)
        if action in ("watch", "live"):   # the agent at work, look only
            from . import watch
            return watch.page(self, t) if action == "watch" else watch.stream(self, t)
        if action == "":
            from .service import novnc_url, shown_name
            con = db.connect()
            try:
                w = con.execute("select novnc_port from identities where name=?", (worker_of(t),)).fetchone()
                at = con.execute("select handle from logins where identity=? and site=?", (t["identity"], step_site(t))).fetchone()
                whose = ", ".join(x for x in (shown_name(con, t["identity"]), at and at["handle"]) if x)
                from .human import terminal_drives
                terminal = terminal_drives(con, t)
            finally:
                con.close()
            act = actions({**dict(t), "terminal": terminal})
            page = (page_html().replace("{{TID}}", str(tid)).replace("{{IDENT}}", _esc(whose))
                    .replace("{{TERMINAL}}", "1" if terminal else "")
                    .replace("{{GOAL}}", _esc(passwords.hide(t["goal"])[:600])).replace("{{SITE_TITLE}}", _esc(step_site(t) or "Task page")).replace("{{NEKO}}", _esc(novnc_url(w["novnc_port"]) if w else ""))
                    .replace("{{STATUS}}", _esc(t["status"])).replace("{{STATUS_FR}}", _esc(STATUS_FR.get(t["status"], t["status"])))
                    .replace("{{STATUS_LABELS}}", json.dumps(STATUS_FR).replace("<", "\\u003c"))
                    .replace("{{SKIP}}", "1" if act["skip"] else "").replace("{{DONE}}", _esc(act["done"] or "Done"))
                    .replace("{{BACKHINT}}", _esc(act["back_hint"])).replace("{{REASONS}}", json.dumps(act.get("reasons") or []).replace("<", "\\u003c")).replace("{{BACK}}", "1" if act["back"] else "").replace("{{SKIPHINT}}", _esc(act["skip_confirm"]))
                    .replace("{{NOPAGE}}", "1" if act.get("nopage") else "").replace("{{RESULT}}", _esc((t["result"] or "")[:6000]))
                    .replace("{{DETAIL}}", _esc((t["detail"] or "")[:600])).replace("{{SITE}}", _esc(step_site(t)))
                    .replace("{{TODO}}", _esc(act["todo"])).replace("{{OFFICE}}", _esc(office_link(tid)))
                    .replace("{{STATE}}", _esc(STATE_WORD.get(t["status"], STATUS_FR.get(t["status"], t["status"]))))
                    .replace("{{HINT}}", _esc(hint(t, act)))
                    .replace("{{CONFIRM}}", _esc(act["confirm"]))
                    .replace("{{AUTOCOMPLETE}}", "one-time-code" if t["status"] == "2fa" else "on")
                    .replace("{{INPUTMODE}}", "numeric" if t["status"] == "2fa" else "text"))
            return self._send(200, page.encode(), "text/html; charset=utf-8")
        q = self._query()
        client = q.get("c", "")
        if action == "neko":   # the PC: the task's tab to the front, its desktop size back, then Neko
            if t["status"] not in HUMAN:
                return self._json(409, {"status": t["status"], "detail": t["detail"]})
            if not hold(tid, client, take=q.get("take") == "1"):
                return self._json(423, {"ok": False, "held": True})
            why = to_front(tid)
            url = "" if why else screen(t)
            if not why and not url:
                why = {"error": "The full browser is not answering yet."}
            if not why and t["status"] != "a_valider" and translating():
                try:
                    if not session(tid, view="neko").tr:   # Neko shows the tab: its text is translated here too (no emulation)
                        drop(tid)
                except Exception as exc:
                    print(f"take-over: pc session not started: {type(exc).__name__}: {str(exc)[:120]}", flush=True)
            return self._json(200, {"ok": not why, "error": "", "url": url, **why})
        if action == "state":
            held = not hold(tid, client, take=q.get("take") == "1")
            s = SESSIONS.get(tid)
            if s and not held:
                s.used = time.time()   # a PC page polls here while Neko shows the tab: its translator is not idle
            return self._json(200, {"status": t["status"], "detail": t["detail"], "waiting": t["status"] in HUMAN, "held": held,
                                    "tr": tr_info(s), **({"run": browser_run(t)} if q.get("run") and t["status"] in HUMAN else {})})
        if action == "stream":   # the frames Chrome pushes, as an MJPEG stream the page shows while a finger drags (#93)
            s = SESSIONS.get(tid)
            if t["status"] not in HUMAN or not s or not s.cdp or not s.size:
                return self._json(409, {"error": "Nothing to stream."})
            if not hold(tid, client):
                return self._json(423, {"held": True})
            try:
                cast = s.screencast()
            except Exception as exc:
                return self._json(503, _error(exc))
            self.send_response(200)
            self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=jevframe")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            seq, end = 0, time.time() + STREAM_S
            try:
                while time.time() < end and not s.closed:
                    seq, frame = cast.next(seq, 2.0)
                    if cast.stopped:
                        break
                    if frame:
                        self.wfile.write(b"--jevframe\r\nContent-Type: image/jpeg\r\nContent-Length: " + str(len(frame)).encode() + b"\r\n\r\n" + frame + b"\r\n")
                        self.wfile.flush()
                    s.used = time.time()
            except (BrokenPipeError, ConnectionResetError, OSError):
                pass   # the page went back to its frames: it closed the stream
            return
        if action == "shot":
            if t["status"] not in HUMAN:
                drop(tid)
                return self._json(409, {"status": t["status"], "detail": t["detail"]})
            if not hold(tid, client, take=q.get("take") == "1"):
                return self._json(423, {"held": True})
            for tries in (1, 2):   # a lost capture is taken again on a new connection: the phone only sees one slow frame
                try:
                    s, area = None, None
                    s = session(tid, view=_view(q.get("v")))
                    if follow(s):
                        s = session(tid, view=_view(q.get("v")))
                    with s.lock:
                        if s.closed:   # it went while this frame waited its turn
                            raise Wedged("the page is reloading")
                        s.used = time.time()
                        s.fit(int(float(q.get("w", 390))), int(float(q.get("h", 700))), float(q.get("dpr", 2)))
                        data, area = s.picture()
                        fields = s.ctl("fields()") if q.get("f") == "1" and not s.drag else None   # where a touch types (not read mid-drag: speed)
                        if fields is not None:
                            now = fields.get("d")   # read after the picture: if the page has just changed, the picture may be the old one's
                            if s.shown and now != s.shown:   # taken again it is the new one's, and a tap on it is good (it was refused, and
                                data, area = s.picture()     # refused again on OVH, 2027-01-02)
                            s.shown = now
                            if s.keep:   # the page places the fields on the image: by the image's size, like a touch
                                fields["w"], fields["h"] = s.size[:2]
                            s.captcha = bool(fields.get("cap"))
                            if s.view == "phone" and (s.keep or s.desktop):   # shown scaled down: the page frames the form
                                from .human import final_click
                                fields["box"] = s.ctl(f"formBox({json.dumps(final_click(t))})")
                    break
                except Exception as exc:
                    drop(tid, s)
                    if tries == 2 or not isinstance(exc, Wedged):
                        return self._json(503, _error(exc))
            extra = {"X-Tr": json.dumps(tr_info(s)), "X-Layout": str(s.gen)}   # the page echoes it with a point (a layout changed since: refused)
            path = FOLLOW.get(tid, [])
            if len(path) > 1 and path[-1] == s.target:
                extra["X-Tab"] = s.target[:8]   # a tab the page opened: the menu offers the way back
            if fields is not None:
                extra["X-Fields"] = json.dumps(fields, ensure_ascii=True, separators=(",", ":"))
            if area and area[2] != (1.0, 1.0):
                extra["X-Part"] = json.dumps(area[2])
            return self._send(200, base64.b64decode(data), "image/jpeg", extra)
        return self._send(404, b"", "text/plain")

    def do_POST(self):
        tid, action, ok = self._auth()
        if tid is None:
            return self._send(404, b"not found", "text/plain; charset=utf-8")
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0) or 0) or b"{}")
        except ValueError:
            body = {}
        t = _task(tid)
        if not ok:
            return self._send(404, b"not found", "text/plain; charset=utf-8")
        if ok == "ended":
            return self._gone(tid, t, action)
        if t is None:
            return self._gone(tid, t, action)
        if action == "leave":   # the page that drove the tab is closing (pagehide): the next device gets it at once, not after HOLD_S
            return self._json(200, {"ok": leave(tid, str(body.get("c") or ""))})
        if action in ("done", "ignore", "back"):
            s = SESSIONS.get(tid)
            if s and isinstance(body.get("device"), dict):   # what the phone measured, in the journal line written as the session closes
                s.device.update({k: v for k, v in device_facts(body["device"]).items() if v is not None})
            drop(tid)
            con = db.connect()
            try:
                msg = (resume(con, tid) if action == "done" else skip(con, tid) if action == "ignore"
                       else send_back(con, tid, str(body.get("text") or "")[:4000], cant=bool(body.get("cant"))))
            except Undone as exc:
                why = str(exc).strip().rstrip(".")   # the refusal may end with a full stop already (human.Refused)
                return self._json(409, {"ok": False, "error": f"{why[:1].upper()}{why[1:]}."})
            finally:
                con.close()
            return self._json(200, {"ok": True, "message": msg, "office": office_link(tid), "ended": action != "done" and t["launch_engine"] == "sample"})
        if t["status"] not in HUMAN:
            return self._json(409, {"status": t["status"]})
        if not hold(tid, str(body.get("c") or "")):
            return self._json(423, {"held": True})
        if action == "reopen":
            try:
                reopen(tid)
            except Exception as exc:
                return self._json(503, _error(exc))
            return self._json(200, {"ok": True})
        if action == "translate":   # « Traduire » / « Voir l'original »
            mode = body.get("mode")
            if mode not in ("auto", "on", "off"):
                return self._json(400, {"error": "incomplete request"})
            TR_MODE[tid] = mode
            s = SESSIONS.get(tid)
            if s and s.tr:
                s.tr.set_mode(mode)
            return self._json(200, {"ok": True, "tr": tr_info(s)})
        if action == "labels":   # the sheet's option labels in the user's language, when the page is translated
            s = SESSIONS.get(tid)
            tr = s.tr if s else None
            if not tr or not tr.key or not tr.info.get("on"):   # only while the page is translated (docs/policy.md)
                return self._json(200, {"labels": {}})
            out, st = controls.translate_labels([str(x)[:200] for x in (body.get("texts") or [])], tr.info.get("lang", "unknown"), tr.key,
                                                tr.asker, tr.stopping.is_set, into=getattr(tr, "lang", "fr"))
            for k in ("texts", "calls", "ms", "cost"):
                tr.stats[k] += st[k]
            return self._json(200, {"labels": out, "error": translate.fr_reason(st["error"]) if st["error"] and not out else ""})
        if action == "beacon":   # what the human's browser measured of itself (its Chrome, its keyboard): one line of the journal
            s = SESSIONS.get(tid)
            if s:
                s.device.update({k: v for k, v in device_facts(body).items() if v is not None})
            return self._json(200, {"ok": True})
        s = None
        try:
            s = session(tid, view=_view(body.get("v")))
            if action == "prevtab":
                return self._json(200, {"ok": previous_tab(s)})
            if action == "move":   # outside the session's lock between two points: the frames keep coming while the finger moves
                return self._json(*drag_moves(s, body["pts"]))
            with s.lock:
                if s.closed:   # its connection was lost while this waited its turn: nothing was sent to the page
                    return self._json(503, {"error": "The page is reloading: tap again."})
                s.used = time.time()
                c, (w, h) = s.cdp, (s.size or (390, 700, 2))[:2]
                if s.size is None and action in POINTER and not (action == "drag" and s.keep):   # a fresh session no frame has sized yet:
                    [float(body[k]) if k != "points" else body[k][0] for k in POINTER[action]]   # (a malformed request is still a 400)
                    return self._json(503, {"error": "The page is reloading: tap again."})   # a point would land elsewhere
                if action in ("tap", "press", "drag") and "g" in body and str(body["g"]) != str(s.gen):   # the frame the finger saw was laid
                    return self._json(503, {"error": "The page changed: tap again."})                  # out at another width (review 2026-11-22)
                if action in ("tap", "press", "drag") and body.get("d") and (s.ctl("doc()") or body["d"]) != body["d"]:   # another page took the
                    return self._json(503, {"error": "The page changed: look, then tap again."})   # place of the one in the picture (an empty post sent)
                s.acted = time.time()
                if action == "tap":
                    x, y = float(body["x"]) * w, float(body["y"]) * h
                    found = s.ctl(f"hit({x:.1f}, {y:.1f})")   # a native control opens outside the page: no touch, the sheet instead
                    if found:
                        return self._json(200, {"ok": True, "control": found})
                    before = s.ctl("activeId()")
                    if s.touch:   # a finger: touchstart, touchend, then the click (what a site that listens to touches expects)
                        c.call("Input.dispatchTouchEvent", type="touchStart", touchPoints=[{"x": x, "y": y}])
                        time.sleep(TOUCH_S)
                        c.call("Input.dispatchTouchEvent", type="touchEnd", touchPoints=[])
                    else:   # a mouse (the PC, a draft kept at its desktop size): a double click is two requests, the second counted 2
                        n = max(1, min(int(body.get("n") or 1), 3))
                        c.call("Input.dispatchMouseEvent", type="mouseMoved", x=x, y=y, button="none")
                        c.call("Input.dispatchMouseEvent", type="mousePressed", x=x, y=y, button="left", buttons=1, clickCount=n)   # buttons as a real mouse
                        c.call("Input.dispatchMouseEvent", type="mouseReleased", x=x, y=y, button="left", buttons=0, clickCount=n)   # sends them (Puppeteer: 1 then 0)
                    extra = s.after_touch(before)   # a control a layer of the site focused, a field with suggestions, a text field
                    if extra:
                        return self._json(200, {"ok": True, **extra})
                elif action == "scroll":
                    c.call("Input.dispatchMouseEvent", type="mouseWheel", x=w / 2, y=h / 2, deltaX=0,
                           deltaY=max(-3000, min(3000, float(body["dy"]))))
                elif action == "wheel":   # the PC's wheel, where the pointer is (a list inside the page scrolls, not only the page)
                    c.call("Input.dispatchMouseEvent", type="mouseWheel", x=float(body["x"]) * w, y=float(body["y"]) * h,
                           deltaX=max(-3000, min(3000, float(body.get("dx") or 0))), deltaY=max(-3000, min(3000, float(body.get("dy") or 0))))
                elif action == "hover":   # the PC's pointer moving over the page: menus that open on hover, a button's own cursor
                    c.call("Input.dispatchMouseEvent", type="mouseMoved", x=float(body["x"]) * w, y=float(body["y"]) * h, button="none")
                elif action == "input":   # the keyboard: the phone's (its relay) or the PC's, in order
                    return self._json(200, {"ok": True, **type_ops(s, body["ops"])})
                elif action == "press":   # a live drag begins: the finger goes down (a captcha slider), it moves with /move, comes up with /release
                    if s.keep:
                        return self._json(409, {"error": "No dragging on a draft."})
                    drag_up(s)
                    x, y = float(body["x"]) * w, float(body["y"]) * h
                    finger = s.drag_touch()   # a finger only on a page loaded while the tab claimed to be a phone
                    if finger:
                        c.call("Input.dispatchTouchEvent", type="touchStart", touchPoints=[{"x": x, "y": y}])
                    else:
                        c.call("Input.dispatchMouseEvent", type="mouseMoved", x=x, y=y, button="none")
                        c.call("Input.dispatchMouseEvent", type="mousePressed", x=x, y=y, button="left", buttons=1, clickCount=1)
                    s.drag = {"at": time.time(), "x": x, "y": y, "touch": finger}
                elif action == "release":
                    if s.drag and "x" in body:
                        s.drag.update(x=float(body["x"]) * w, y=float(body["y"]) * h)
                    drag_up(s)
                elif action == "drag":   # a slider: press, move along the path, release
                    if s.keep:   # a draft: a drag selects its text or moves its image (R2); the page only pans the view
                        return self._json(409, {"error": "No dragging on a draft"})
                    pts = [(float(p[0]) * w, float(p[1]) * h) for p in body["points"]][:80]
                    if s.drag_touch():   # the finger goes down, along the path, and up: the touchmove a mobile slider listens to
                        c.call("Input.dispatchTouchEvent", type="touchStart", touchPoints=[{"x": pts[0][0], "y": pts[0][1]}])
                        for x, y in pts[1:]:
                            c.call("Input.dispatchTouchEvent", type="touchMove", touchPoints=[{"x": x, "y": y}])
                            time.sleep(0.012)
                        c.call("Input.dispatchTouchEvent", type="touchEnd", touchPoints=[])
                    else:   # a slider: press, move along the path, release
                        c.call("Input.dispatchMouseEvent", type="mouseMoved", x=pts[0][0], y=pts[0][1], button="none")
                        c.call("Input.dispatchMouseEvent", type="mousePressed", x=pts[0][0], y=pts[0][1], button="left", buttons=1, clickCount=1)
                        for x, y in pts[1:]:
                            c.call("Input.dispatchMouseEvent", type="mouseMoved", x=x, y=y, button="left", buttons=1)
                            time.sleep(0.012)
                        c.call("Input.dispatchMouseEvent", type="mouseReleased", x=pts[-1][0], y=pts[-1][1], button="left", buttons=0, clickCount=1)
                elif action == "type":
                    c.call("Input.insertText", text=str(body["text"])[:2000])
                elif action == "key":
                    if body["key"] == "Enter":   # Enter on a select, a colour or a file field opens its (invisible) widget: the sheet instead
                        info = s.ctl("activeInfo()")   # (on a date or a text field Enter submits the form: sent as always)
                        if info and info["kind"] in ENTER_OPENS:
                            found = s.ctl("active()")
                            if found:
                                return self._json(200, {"ok": True, "control": found})
                    before = s.ctl("activeId()") if body["key"] == "Tab" else 0
                    vk, text = KEYS[body["key"]]
                    c.call("Input.dispatchKeyEvent", type="keyDown", key=body["key"], code=body["key"],
                           windowsVirtualKeyCode=vk, **({"text": text} if text else {}))
                    c.call("Input.dispatchKeyEvent", type="keyUp", key=body["key"], code=body["key"], windowsVirtualKeyCode=vk)
                    if body["key"] == "Tab":   # the focus reached a native control or a field with suggestions
                        extra = s.after_touch(before)
                        if extra:
                            return self._json(200, {"ok": True, **extra})
                elif action == "describe":   # the sheet of a field with suggestions, asked by its button: the options and the text typed so far
                    found = s.ctl(f"describeId({int(body['id'])})")
                    return self._json(200, {"ok": bool(found), "control": found})
                elif action == "control":   # the choice made in the sheet, applied in the tab and read back
                    ident = int(body["id"])
                    change = {"index": int(body["index"])} if "index" in body else {"value": str(body.get("value", ""))[:500]}
                    done = s.ctl(f"apply({ident}, {json.dumps(change)})")
                    if not done:
                        return self._json(503, {"error": "The page is not responding."})
                    if not done.get("ok"):
                        return self._json(200, {"ok": False, "error": "This choice no longer exists on the page."})
                    want = change.get("index", change.get("value"))
                    got = done.get("index", done.get("value"))
                    # the browser may refuse a value (a date out of its format) or normalise it (a colour's case): accepted is what it took
                    accepted = got == want or (isinstance(want, str) and str(got).lower() == want.lower())
                    time.sleep(CTL_RECHECK_S)   # a site that draws its own copy of the select puts the old choice back
                    again = s.ctl(f"read({ident})") or {}
                    kept = bool(again.get("ok")) and again.get("index", again.get("value")) == got
                    return self._json(200, {"ok": True, "accepted": accepted, "kept": kept and accepted, "text": again.get("text", ""),
                                            "value": again.get("value", "")})
                else:
                    return self._json(404, {"error": "Unknown action"})
        except (KeyError, ValueError, TypeError, IndexError) as exc:
            return self._json(400, {"error": "incomplete request", "raw": str(exc)[:200]})
        except Exception as exc:
            drop(tid, s)
            return self._json(503, _error(exc))
        return self._json(200, {"ok": True})


def _esc(s: str) -> str:
    import html
    return html.escape(s or "", quote=True)


_server = None


def restore_bars() -> None:
    """Show the scrollbars again on the tabs a crashed reconciler left them hidden on (#106): the markers in data/handoff/
    name those tasks. Only the tabs of tasks still waiting for a human get their bars back (no tab is opened), and each marker
    is dropped whether it worked or not. Never raises."""
    try:
        paths = sorted(TOKENS.glob("*.bars"))
    except OSError:
        return
    for path in paths:
        try:
            tid = int(path.stem)
        except ValueError:
            continue
        try:
            t = _task(tid)
            if t and t["status"] in HUMAN:
                con = db.connect()
                try:
                    port, target = blocked_tab(con, t, revive=False)
                finally:
                    con.close()
                c = CDP(port, timeout=20, target=target)
                try:
                    phone.bars(c, False)
                finally:
                    c.close()
        except Exception as exc:
            print(f"take-over: scrollbars not restored for task {tid}: {type(exc).__name__}: {str(exc)[:100]}", flush=True)
        finally:
            try:
                path.unlink()
            except OSError:
                pass


def serve() -> int:
    """Start the take-over page in a thread of this process (the reconciler); idempotent. Returns its port."""
    global _server
    if _server is None:
        restore_bars()   # a restart after a crash: the hidden scrollbars of the tabs it left behind come back
        _server = ThreadingHTTPServer(("127.0.0.1", REMOTE_PORT), Handler)
        _server.daemon_threads = True
        threading.Thread(target=_server.serve_forever, daemon=True, name=f"remote-{INSTANCE}").start()
    return REMOTE_PORT
