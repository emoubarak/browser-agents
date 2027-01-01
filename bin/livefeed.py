"""What the agent's hand is doing, for « Watch live » (stdlib only): one JSON line per real gesture in
data/live/<task>.jsonl, read by the watch page (browsie/watch.py), which draws the agent's ball on it.

A line is {"t": time, "k": kind, "tab": target id, ...}:
  go     a page is being opened (`site`, `away` when it leaves through the proxy)
  read   that page answered: the agent has it in front of it
  press  a mouse press (`x`, `y` in the page's CSS pixels)
  at     a field is used without a press: typed into, a list set, a file dropped (`x`, `y`)
  type   text is being typed: never which text
  scroll the page is scrolled
  close  the tab is closed
  own    Browsie uses the tab for itself (its address check, the proxy relay): nothing to show until the next `go`
  plan   a read of `n` pages starts
  page   one of them is read
Nothing else is noted: no text, no path, no query. Written before the gesture, best effort: a full disk or a missing
folder never stops a run. The file starts again after a silence (IDLE): it holds the last minutes, not a history. The site cannot see any of it: nothing is added to the page."""
import json
import os
import threading
import time
from urllib.parse import urlparse

MAX = 400_000   # bytes: past this the file starts again (a page watching it follows)
IDLE = 300      # s without a gesture: what is in the file is of no use to anyone
EVERY = {"type": 0.4, "scroll": 0.4}   # s: a text typed key by key is one gesture, not sixty


def ours(url) -> bool:
    """Browsie's own errand in a tab of the task, not a page of it: its address check, a slot of the proxy relay."""
    return str(url or "").startswith(("https://api.ipify.org", "http://api.ipify.org", "http://127.0.0.1:3128/"))


def site_of(url) -> str:
    try:
        u = urlparse(url or "")
        return "" if ours(url) or u.scheme not in ("http", "https") else (u.hostname or "").removeprefix("www.")
    except ValueError:   # "http://[abc/": the browser refuses it, not us
        return ""


class Feed:
    def __init__(self, path, away: bool = False):
        self.path, self.away = str(path), away
        self._last, self._lock = {}, threading.Lock()

    def say(self, kind: str, tab: str | None = None, **more) -> None:
        now = time.time()
        gap = EVERY.get(kind)
        with self._lock:
            if gap and now - self._last.get((kind, tab), 0) < gap:
                return
            self._last[(kind, tab)] = now
            try:
                os.makedirs(os.path.dirname(self.path), exist_ok=True)
                try:
                    was = os.stat(self.path)
                    fresh = was.st_size > MAX or now - was.st_mtime > IDLE
                except FileNotFoundError:
                    fresh = False
                line = json.dumps({"t": round(now, 3), "k": kind, "tab": tab, **more}, ensure_ascii=False) + "\n"
                with open(self.path, "w" if fresh else "a", encoding="utf-8") as f:
                    f.write(line)
            except OSError:
                pass

    def saw(self, method: str, params: dict, tab: str | None) -> None:
        """A CDP command about to be sent to `tab`: the gesture it is, if it is one."""
        kind = params.get("type")
        if method == "Page.navigate":
            site = site_of(params.get("url"))
            if ours(params.get("url")):
                self.say("own", tab)
            elif site:
                self.say("go", tab, site=site, **({"away": True} if self.away else {}))
        elif method == "Input.dispatchMouseEvent" and kind == "mousePressed":
            self.say("press", tab, x=params.get("x"), y=params.get("y"))
        elif method == "Input.dispatchMouseEvent" and kind == "mouseWheel":
            self.say("scroll", tab)
        elif method == "Input.insertText" or (method == "Input.dispatchKeyEvent" and params.get("text") and kind != "keyUp"):
            self.say("type", tab)


def wrap(cdp, feed: Feed):
    """browser-harness' `cdp(method, session_id=None, **params)`, each gesture noted on its way."""
    tabs = {}   # session id -> target id

    def noted(method, session_id=None, **params):
        tab = tabs.get(session_id)
        if tab:
            feed.saw(method, params, tab)
        elif method == "Target.closeTarget":
            feed.say("close", params.get("targetId"))
        out = cdp(method, session_id=session_id, **params)
        if method == "Target.attachToTarget" and isinstance(out, dict) and out.get("sessionId"):
            tabs[out["sessionId"]] = params.get("targetId")
        elif tab and method == "Page.navigate" and site_of(params.get("url")) and not (out or {}).get("errorText"):
            feed.say("read", tab)
        return out

    noted.__wrapped__ = cdp
    return noted
