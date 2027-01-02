"""« Watch live »: the agent at work, look only. The page (watch.html) shows the tab the agent is in, wherever that tab is
(behind another one, or in a proxied context the browser's screen never shows), and the agent's ball on it, placed by its real
gestures (bin/livefeed.py). Between two pages the last picture stays: never an empty tab.

One stream per page that watches (/h/<task>/<token>/live, server-sent events), all of it read from the outside:
  state  {status, label, says, spot?}      the task's row; `spot` is where the human is needed, as fractions of the page
  tabs   {tabs: [id...], rest: [id...]}    the agent's open pages: the first ones with a picture, the rest without
  frame  {tab, w, h, img, part?}           a picture of one of them (JPEG, base64); `part`: the share of it the page fills, from its
                                           top-left corner, when the tab is laid out smaller than its window (w, h are then the page's)
  act    {t, k, tab, ...}                  a gesture; the first is {k: plan, n, done} when a read of n pages is going on
  over   {}                                the task ended"""
import base64
import json
import threading
import time
import urllib.request
from pathlib import Path

from . import db, passwords
from .cdp import CDP
from .runtime import DATA, livefeed

PAGE_FILE = Path(__file__).parent / "watch.html"
TILES = 9          # pages shown at once: past that, a page is a ball without a picture
LOOK_S = 0.08      # between two looks at the gestures and the pictures
TABS_S = 0.7       # between two looks at the open tabs and the task's row
ONE = (1280, 800, 72)     # largest picture (width, height, JPEG quality) of a page shown alone
MANY = 40                 # JPEG quality of one page among several
GAP_ONE, GAP_MANY = 0.12, 0.8    # s between two pictures of the same page
MUTE_S = 1.5       # a page alone that pushed no picture by then is photographed instead (Snaps)
PAINT_S = 0.25     # from a page's answer to its first picture
IDLE_S = 4         # a tab Browsie keeps for itself this long is not a page of the task any more
PING_S = 12
STUCK_S = 20        # a page that watches and reads nothing any more is let go
BLANK = ("", "about:blank", "chrome://newtab/", "chrome://new-tab-page/")
# where a person is needed: the button of the last click, else the field to fill in, else nothing (the ball waits beside the page)
SPOT = """(label => { const seen = e => { const r = e.getBoundingClientRect(); return r.width > 8 && r.height > 8 && r.top >= 0 && r.bottom <= innerHeight; };
  const flat = v => (v || '').replace(/\\s+/g, ' ').trim().toLowerCase();
  const e = (label && [...document.querySelectorAll('button,a,[role=button],input[type=submit],input[type=button]')].find(x => seen(x) && [x.innerText, x.value, x.getAttribute('aria-label')].some(v => flat(v) === flat(label))))
    || [...document.querySelectorAll('input[type=password],input[autocomplete=one-time-code],input[type=email],input[type=text],input:not([type])')].filter(seen).sort((a, b) => !!a.value - !!b.value)[0];
  if (!e) return null; const r = e.getBoundingClientRect(); return [Math.min(1, r.right / innerWidth), (r.top + r.height / 2) / innerHeight]; })"""


def page(h, t) -> None:
    from .remote import _esc, office_link
    from .service import novnc_url
    con = db.connect()
    try:
        w = con.execute("select novnc_port from identities where name=?", (_worker(t),)).fetchone()
    finally:
        con.close()
    html = (PAGE_FILE.read_text(encoding="utf-8").replace("{{GOAL}}", _esc(passwords.hide(t["goal"])[:300]))
            .replace("{{OFFICE}}", _esc(office_link(t["id"]))).replace("{{FULL}}", _esc(novnc_url(w["novnc_port"]) if w else "")))
    h._send(200, html.encode(), "text/html; charset=utf-8")


def _worker(t) -> str:
    from .remote import worker_of
    return worker_of(t)


def own_tabs(worker: str, port: int, tid: int, known=()) -> list[str]:
    """The task's open pages, oldest first, without the ones that show nothing yet. A page already shown (`known`) stays while
    Browsie uses its tab for itself (another address between two pages)."""
    try:
        owned = json.loads((DATA / "tabs" / f"{worker}.json").read_text())
    except (OSError, ValueError):
        return []
    with urllib.request.urlopen(f"http://127.0.0.1:{port}/json", timeout=2) as r:
        open_ = {p["id"]: p.get("url", "") for p in json.load(r) if p.get("type") == "page"}
    return [x for x, task in owned.items() if task == tid and open_.get(x, "") not in BLANK
            and (x in known or not livefeed.ours(open_[x]))]


class Gestures:
    """The new lines of data/live/<task>.jsonl since the last look; the file may start again (livefeed.MAX)."""

    def __init__(self, tid: int, back: float = 20):
        self.path, self.at = DATA / "live" / f"{tid}.jsonl", 0
        self.since = time.time() - back   # a page just opened: what the agent did a moment ago says where it is
        self.first = True

    def new(self) -> list[dict]:
        out = self._new()
        if self.first:   # the count of a read going on starts from its beginning, whenever the page is opened
            self.first, n, done, left = False, 0, 0, []
            for g in out:
                if g["k"] == "plan":
                    n, done = g.get("n") or 0, 0
                elif g["k"] == "page":
                    done += 1
                elif g["t"] >= self.since:
                    left.append(g)
            return ([{"k": "plan", "n": n, "done": done}] if done < n else []) + left
        return out

    def _new(self) -> list[dict]:
        try:
            size = self.path.stat().st_size
            if size < self.at:
                self.at = 0
            if size == self.at:
                return []
            with open(self.path, "rb") as f:
                f.seek(self.at)
                raw = f.read()
        except OSError:
            return []
        raw = raw[:raw.rfind(b"\n") + 1]   # a line being written is read at the next look
        self.at += len(raw)
        out = []
        for line in raw.splitlines():
            try:
                g = json.loads(line)
                if g["t"] and g["k"]:
                    out.append(g)
            except (ValueError, KeyError, TypeError):
                continue
        return out


class Snaps:
    """One page photographed again and again, with the same face as remote.ScreenCast. A tab in a proxied context pushes no
    picture of its own (measured 2026-12-30: 9 screencasts, 0 frame in 10 s) but answers a screenshot in about 50 ms."""

    area = None   # remote.page_area of the last picture

    def __init__(self, port: int, target: str, gap: float, quality: int):
        self.c, self.gap, self.quality = CDP(port, timeout=5, target=target), gap, quality
        self.cond, self.frame, self.seq, self.size, self.at, self.stopped = threading.Condition(), None, 0, (0, 0), 0.0, False
        threading.Thread(target=self._run, daemon=True, name="snaps").start()

    def _run(self) -> None:
        from .remote import inner_size, jpeg_size, page_area
        try:
            while not self.stopped:
                began = time.time()
                url = (self.c.call("Runtime.evaluate", expression="location.href", returnByValue=True).get("result") or {}).get("value")
                if url == "about:blank" or livefeed.ours(url):   # its page is asked, not there yet: Browsie's own errand is still on screen
                    time.sleep(self.gap)
                    continue
                v = self.c.call("Page.getLayoutMetrics").get("cssLayoutViewport") or {}
                img = self.c.call("Page.captureScreenshot", format="jpeg", quality=self.quality, optimizeForSpeed=True)["data"]
                shot = base64.b64decode(img)
                area = page_area(inner_size(self.c), jpeg_size(shot))
                with self.cond:
                    self.frame, self.size, self.area = shot, (v.get("clientWidth") or 0, v.get("clientHeight") or 0), area
                    self.at, self.seq = began, self.seq + 1
                time.sleep(self.gap)
        except (OSError, KeyError, ValueError):
            pass   # the tab is closed, or too busy to answer: the stream takes another one if it is still there
        finally:
            self.stopped = True
            self.c.close()

    def stop(self) -> None:
        self.stopped = True


def last_picture(tid: int) -> bytes | None:
    try:
        return max((DATA / "shots" / str(tid)).glob("*.jpg"), key=lambda p: p.stat().st_mtime).read_bytes()
    except (OSError, ValueError):
        return None


def spot_of(port: int, target: str, label: str = ""):
    c = CDP(port, timeout=3, target=target)
    try:
        return (c.call("Runtime.evaluate", expression=f"{SPOT}({json.dumps(label)})", returnByValue=True).get("result") or {}).get("value")
    finally:
        c.close()


def stream(h, t) -> None:
    from .remote import ScreenCast, STATUS_FR, jpeg_size
    tid = t["id"]
    h.send_response(200)
    for k, v in (("Content-Type", "text/event-stream"), ("Cache-Control", "no-store"), ("X-Accel-Buffering", "no")):
        h.send_header(k, v)
    h.end_headers()

    def say(event: str, obj) -> None:
        h.wfile.write(f"event: {event}\ndata: {json.dumps(obj, ensure_ascii=False)}\n\n".encode())
        h.wfile.flush()

    h.connection.settimeout(STUCK_S)
    casts, sent, state, shown, tabs = {}, {}, None, None, []
    spent, left = set(), 0   # the tabs of a read that is over, still being closed; its pages not read yet
    mine, clear = {}, {}   # tab -> since when Browsie uses it for itself; tab -> from when its pictures are the task's again
    gestures, looked, pinged = Gestures(tid), 0.0, time.time()
    con = db.connect(readonly=True)
    try:
        old = last_picture(tid)
        if old and (size := jpeg_size(old)):
            say("frame", {"tab": None, "w": size[0], "h": size[1], "img": base64.b64encode(old).decode()})
        while True:
            now = time.time()
            if now - looked >= TABS_S:
                looked = now
                t = con.execute("select * from tasks where id=?", (tid,)).fetchone()
                if t is None or t["status"] in db.DONE:
                    return say("over", {})
                w = con.execute("select cdp_port from identities where name=?", (_worker(t),)).fetchone()
                port, known, tabs = (w["cdp_port"] if w else None), tabs, []
                try:
                    tabs = own_tabs(_worker(t), port, tid, [x for x in known if now - mine.get(x, now) < IDLE_S]) if port else []
                except (OSError, ValueError):
                    pass   # its browser is starting, or just went: the last picture stays
                tabs = [x for x in tabs if x not in spent or t["status"] != "en_cours"]
                many = len(tabs) > 1
                front = tabs[:TILES]
                for x in [x for x, c in casts.items() if x not in front or c.stopped or c.many != many]:
                    casts.pop(x).stop()
                for x in front:
                    if (c := casts.get(x)) and not many and not c.seq and now - c.since > MUTE_S and not isinstance(c, Snaps):
                        casts.pop(x).stop()
                    if x not in casts:
                        try:
                            casts[x] = Snaps(port, x, GAP_MANY, MANY) if many else Snaps(port, x, GAP_ONE * 3, ONE[2]) if c else ScreenCast(port, x, *ONE)
                            casts[x].many, casts[x].since = many, now
                            sent[x] = (0, 0.0, sent.get(x, (0, 0, None))[2])
                        except OSError:
                            pass   # closed between the list and now
                if tabs != shown:
                    shown = tabs
                    say("tabs", {"tabs": front, "rest": tabs[TILES:]})
                s = {"status": t["status"], "label": STATUS_FR.get(t["status"], t["status"]), "waiting": t["status"] in db.NEEDS_HUMAN and t["launch"] != "en_cours",   # its AI is still on it (signing in with what was written)
                     "away": t["egress_used"] == "proxy"}
                if s["waiting"] and front:   # looked at again each time: the person goes from a field to the next page
                    try:
                        s["spot"], s["tab"] = spot_of(port, front[-1], t["final_click"] or ""), front[-1]
                    except (OSError, ValueError):   # the page is changing
                        s = {**state, **s} if state else s
                if s != state:
                    state = s
                    say("state", s)
            for g in gestures.new():
                x = g.get("tab")
                if g["k"] == "own":
                    mine.setdefault(x, now)
                    continue
                if g["k"] == "plan":
                    spent, left = set(), (g.get("n") or 0) - (g.get("done") or 0)
                elif g["k"] == "page":
                    left -= 1
                    if left == 0:   # all read: the balls gather now, not when the last tab is closed (up to half a minute)
                        spent = set(tabs)
                elif g["k"] != "close":
                    spent.discard(x)
                if g["k"] == "read" and mine.pop(x, None):   # what the tab showed until now was not a page of the task
                    clear[x] = now + PAINT_S
                say("act", g)
            for x, c in casts.items():
                if x in mine or getattr(c, "at", now) < clear.get(x, 0):
                    continue
                if isinstance(c, ScreenCast) and c.seq and now - c.measured >= TABS_S:
                    c.measure()   # the agent may have laid the tab out at another size since
                seq, at, old = sent.get(x, (0, 0.0, None))
                resized = old is not None and getattr(c, "area", None) != old[1]   # a still page: its last picture again, cropped
                if c.seq and (c.seq > seq or resized) and now - at >= (GAP_MANY if c.many else GAP_ONE):
                    with c.cond:
                        seq, img, size, area = c.seq, c.frame, c.size, getattr(c, "area", None)
                    sent[x] = (seq, now, (img, area))
                    if (img, area) == old:
                        continue   # a page being read hardly moves: nothing to send again
                    frame = {"tab": x, "w": size[0], "h": size[1], "img": base64.b64encode(img).decode()}
                    if area and area[2] != (1.0, 1.0):
                        frame.update(w=area[0], h=area[1], part=area[2])
                    say("frame", frame)
            if now - pinged > PING_S:
                pinged = now
                h.wfile.write(b": ping\n\n")
                h.wfile.flush()
            time.sleep(LOOK_S)
    except (BrokenPipeError, ConnectionResetError, OSError):
        pass   # the page that watched is gone
    finally:
        con.close()
        for c in casts.values():
            c.stop()
