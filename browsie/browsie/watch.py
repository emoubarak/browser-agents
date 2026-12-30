"""« Watch live »: the agent at work, look only. The page (watch.html) shows the tab the agent is in, wherever that tab is
(behind another one, or in a proxied context the browser's screen never shows), and the agent's ball on it, placed by its real
gestures (bin/livefeed.py). Between two pages the last picture stays: never an empty tab.

One stream per page that watches (/h/<task>/<token>/live, server-sent events), all of it read from the outside:
  state  {status, label, says, spot?}      the task's row; `spot` is where the human is needed, as fractions of the page
  tabs   {tabs: [id...], rest: [id...]}    the agent's open pages: the first ones with a picture, the rest without
  frame  {tab, w, h, img}                  a picture of one of them (JPEG, base64)
  act    {t, k, tab, ...}                  a gesture; the first is {k: plan, n, done} when a read of n pages is going on
  over   {}                                the task ended"""
import base64
import json
import time
import urllib.request
from pathlib import Path

from . import db
from .cdp import CDP
from .runtime import DATA, livefeed

PAGE_FILE = Path(__file__).parent / "watch.html"
TILES = 9          # pages shown at once: past that, a page is a ball without a picture
LOOK_S = 0.08      # between two looks at the gestures and the pictures
TABS_S = 0.7       # between two looks at the open tabs and the task's row
ONE = (1280, 800, 72)     # largest picture (width, height, JPEG quality) of a page shown alone
MANY = (520, 340, 50)     # and of one page among several
GAP_ONE, GAP_MANY = 0.12, 0.45   # s between two pictures of the same page
PING_S = 12
STUCK_S = 20        # a page that watches and reads nothing any more is let go
BLANK = ("", "about:blank", "chrome://newtab/", "chrome://new-tab-page/")
# where a person is needed: the button of the last click, else the field to fill in, else nothing (the ball stays in the middle)
SPOT = """(label => { const seen = e => { const r = e.getBoundingClientRect(); return r.width > 8 && r.height > 8 && r.top >= 0 && r.bottom <= innerHeight; };
  const flat = v => (v || '').replace(/\\s+/g, ' ').trim().toLowerCase();
  const e = (label && [...document.querySelectorAll('button,a,[role=button],input[type=submit],input[type=button]')].find(x => seen(x) && [x.innerText, x.value, x.getAttribute('aria-label')].some(v => flat(v) === flat(label))))
    || [...document.querySelectorAll('input[type=password],input[autocomplete=one-time-code],input[type=email],input[type=text],input:not([type])')].find(seen);
  if (!e) return null; const r = e.getBoundingClientRect(); return [(r.left + r.width / 2) / innerWidth, (r.top + r.height / 2) / innerHeight]; })"""


def page(h, t) -> None:
    from .remote import _esc, office_link
    from .service import novnc_url
    con = db.connect()
    try:
        w = con.execute("select novnc_port from identities where name=?", (_worker(t),)).fetchone()
    finally:
        con.close()
    html = (PAGE_FILE.read_text(encoding="utf-8").replace("{{GOAL}}", _esc(t["goal"][:300]))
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
    casts, sent, state, shown, tabs, hushed = {}, {}, None, None, [], set()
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
                    tabs = own_tabs(_worker(t), port, tid, known) if port else []
                except (OSError, ValueError):
                    pass   # its browser is starting, or just went: the last picture stays
                many = len(tabs) > 1
                front = tabs[:TILES]
                for x in [x for x, c in casts.items() if x not in front or c.stopped or c.many != many]:
                    casts.pop(x).stop()
                for x in front:
                    if x not in casts:
                        try:
                            casts[x] = ScreenCast(port, x, *(MANY if many else ONE))
                            casts[x].many = many
                            sent[x] = (0, 0.0)
                        except OSError:
                            pass   # closed between the list and now
                if tabs != shown:
                    shown = tabs
                    say("tabs", {"tabs": front, "rest": tabs[TILES:]})
                s = {"status": t["status"], "label": STATUS_FR.get(t["status"], t["status"]), "waiting": t["status"] in db.NEEDS_HUMAN,
                     "away": t["egress_used"] == "proxy"}
                if s != state:
                    state = dict(s)
                    if s["waiting"] and front:
                        try:
                            s["spot"], s["tab"] = spot_of(port, front[-1], t["final_click"] or ""), front[-1]
                        except (OSError, ValueError):
                            pass
                    say("state", s)
            for g in gestures.new():
                x = g.get("tab")
                if g["k"] == "own":
                    hushed.add(x)
                    continue
                if g["k"] == "go" and x in hushed:   # what the tab showed until now was not a page of the task
                    hushed.discard(x)
                    if x in casts:
                        sent[x] = (casts[x].seq, 0.0)
                say("act", g)
            for x, c in casts.items():
                if x in hushed:
                    continue
                seq, at = sent.get(x, (0, 0.0))
                if c.seq > seq and now - at >= (GAP_MANY if c.many else GAP_ONE):
                    with c.cond:
                        seq, img, size = c.seq, c.frame, c.size
                    sent[x] = (seq, now)
                    say("frame", {"tab": x, "w": size[0], "h": size[1], "img": base64.b64encode(img).decode()})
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
