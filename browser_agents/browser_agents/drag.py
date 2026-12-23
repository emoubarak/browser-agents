"""`admin drag`: move an item of a list by drag and drop, with the mouse, on the page a `admin jev --keep` step left open
(no model). Made for the lists a site only reorders that way: LinkedIn's « Reorder » skills (dnd-kit, 75 rows in a
scrolling modal, #183), a portfolio, a board.

The item and the target are named by their text. The item goes just before the target (`after`: just after), or to a
place of its own list (`#1` = the top). What happens, in order: the rows and their drag handle are found; the handle is
pressed; the pointer crosses the threshold these libraries wait for; the list is scrolled by the wheel, the button held,
until the place is in view; the pointer stops on it; the gap the list opens is compared with the place wanted; only then
the button is released, and the order is read back. A list that opens its gap elsewhere gets the item back where it was:
many lists save on drop, so a wrong drop is worse than none.

Two kinds of lists, told apart by what the browser does once the item is moved: lists that follow the pointer (dnd-kit,
react-beautiful-dnd, SortableJS's fallback) get mouse events, always with `buttons=1` (without it they take the button for
released); native HTML5 ones (`draggable=true`) start a drag of the system, intercepted (Input.setInterceptDrags) and
played back with Input.dispatchDragEvent."""
import base64
import json
import random
import time
from pathlib import Path

from .media import MediaError, _pace, _settle, humanize, is_final

HOLD_S = 0.15          # between the press and the first move: lists with a long-press threshold are rare on a desktop
GAP_S = 0.3            # the time a list takes to open its gap (dnd-kit, SortableJS: 150 to 250 ms)
READ_BACK_S = 4.0      # how long the new order may take to be drawn after the drop

# Finds the item, its list and the target, and returns them as one object the other functions are called on (nothing is
# written in the page). Rows are looked for from the surest sign to the weakest: an explicit handle or a draggable row,
# then a button that says « move / reorder », then plain list rows (SortableJS marks nothing before the press).
_FIND = r"""((item, target, after, css) => {
  const flat = (v) => (v || '').replace(/\s+/g, ' ').trim().toLowerCase();
  const ok = (e) => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
  const up = (e) => e.parentElement || (e.getRootNode().host || null);
  const all = []; const walk = (root) => root.querySelectorAll('*').forEach((e) => { all.push(e); if (e.shadowRoot) walk(e.shadowRoot); });
  walk(document);
  const STRONG = '[draggable=true], [aria-roledescription*=sortable i], [aria-roledescription*=drag i], [data-rbd-drag-handle-draggable-id], ' +
    '[data-rfd-drag-handle-draggable-id], [data-drag-handle], [class*=drag-handle i], [class*=draghandle i], .ui-sortable-handle';
  const SAYS = /\b(drag|reorder|rearrange|move)\b|glisser|d[ée]placer|r[ée]organiser|r[ée]ordonner/i;
  const strong = (e) => e.matches(STRONG);
  const weak = (e) => e.matches('button, [role=button]') && SAYS.test((e.getAttribute('aria-label') || '') + ' ' + (e.title || ''));
  const plain = (e) => e.matches('li, [role=listitem], [role=option], tr');
  const has = (e, is) => is(e) || [...e.querySelectorAll('*')].some(is);
  const name = (e) => { const lines = (e.innerText || '').split('\n').map((l) => l.trim()).filter(Boolean);
    const img = e.querySelector('img[alt]:not([alt=""])');
    return (lines.find((l) => /\p{L}/u.test(l)) || lines[0] || e.getAttribute('aria-label') || (img && img.alt) || '').slice(0, 120); };
  const words = (e) => [...(e.innerText || '').split('\n'), e.innerText, e.getAttribute('aria-label'), ...[...e.querySelectorAll('img[alt]')].map((i) => i.alt)].map(flat).filter(Boolean);
  const kids = (list, is) => [...list.children].filter((k) => ok(k) && has(k, is));
  // the lists made of rows that hold `is`: {list, rows}
  const lists = (is) => { const seen = new Map(); for (const h of all) { if (!is(h) || !ok(h)) continue;
    for (let row = h; row.parentElement; row = row.parentElement) { const list = row.parentElement; if (seen.has(list)) break;
      const rows = kids(list, is); if (rows.length > 1) { seen.set(list, rows); break; } } }
    return [...seen].map(([list, rows]) => ({list, rows, is})); };
  const dialog = all.filter((e) => e.matches('[role=dialog], dialog[open], [aria-modal=true]') && ok(e)).pop();
  const inDialog = (e) => { for (; dialog && e; e = up(e)) if (e === dialog) return true; return false; };
  const match = (groups, label) => { const w = flat(label); const cells = groups.flatMap((g) => g.rows.map((row) => ({g, row})));
    for (const test of [(v) => v === w, (v) => v.startsWith(w), (v) => v.includes(w)]) {
      let m = cells.filter((c) => words(c.row).some(test)); const mine = m.filter((c) => inDialog(c.row)); if (mine.length) m = mine;
      m = m.filter((c) => !m.some((o) => o.row !== c.row && c.row.contains(o.row)));   // a board's column holds its cards
      if (m.length) return m; } return []; };
  const query = (sel) => all.filter((e) => e.matches(sel) && ok(e))[0] || null;
  const S = {flat, name, kids, after};
  let groups = [], found = [];
  if (css) { let row; try { row = query(item); } catch (e) { return {error: 'invalid CSS selector: ' + item}; }
    if (!row) return {error: 'no visible element ' + item + ' in the page'};
    const is = (e) => e.parentElement === row.parentElement && e.tagName === row.tagName;
    groups = [{list: row.parentElement, rows: [...row.parentElement.children].filter((e) => ok(e) && is(e)), is}]; found = [{g: groups[0], row}]; }
  else for (const is of [strong, weak, plain]) { groups = lists(is); found = match(groups, item); if (found.length) break; }
  if (!found.length) return {error: 'no item “' + item + '” in a list that can be reordered (looked for in the rows that have a drag handle, ' +
    'are draggable or are plain list rows; `admin page N` shows the page, --css takes selectors)'};
  if (found.length > 1) return {error: found.length + ' items match “' + item + '”: ' + found.slice(0, 8).map((c) => name(c.row)).join(' | ') + ': give the full text, or --css'};
  S.row = found[0].row; S.list = found[0].g.list; S.is = found[0].g.is; S.rows = found[0].g.rows; S.i = S.rows.indexOf(S.row); S.item = name(S.row);
  const handles = [S.row, ...S.row.querySelectorAll('*')].filter((e) => ok(e) && (strong(e) || weak(e)));
  S.grip = handles.find((e) => e !== S.row && e.getAttribute('draggable') !== 'true') || handles[0] || S.row;
  S.tlist = S.list; S.trows = S.rows; const pos = /^#(\d+)$/.exec(target.trim());
  if (pos) { S.k = +pos[1] - 1; if (S.k < 0 || S.k >= S.rows.length) return {error: 'no place ' + target + ': the list has ' + S.rows.length + ' items'}; }
  else { let row = null, g = null;
    if (css) { try { row = query(target); } catch (e) { return {error: 'invalid CSS selector: ' + target}; }
      if (!row) return {error: 'no visible element ' + target + ' in the page'}; g = S.rows.includes(row) ? groups[0] : null; }
    else { let t = match([found[0].g], target); if (!t.length) t = match(groups.filter((x) => x !== found[0].g), target);
      if (t.length > 1) return {error: t.length + ' items match the target “' + target + '”: ' + t.slice(0, 8).map((c) => name(c.row)).join(' | ') + ': give the full text, or #K'};
      if (t.length) { row = t[0].row; g = t[0].g; }
      else row = all.filter((e) => ok(e) && [e.innerText, e.getAttribute('aria-label')].some((v) => flat(v) === flat(target))).pop() || null; }
    if (!row) return {error: 'no target “' + target + '” in the page'};
    if (row === S.row) return {error: 'the item and the target are the same: “' + S.item + '”'};
    if (!g) { S.zone = row; S.zoneWords = name(row); }
    else { const j = g.rows.indexOf(row); S.tlist = g.list; S.trows = g.rows;
      S.k = g.list === S.list ? (S.i < j ? (after ? j : j - 1) : (after ? j + 1 : j)) : j + (after ? 1 : 0); } }
  S.same = !S.zone && S.tlist === S.list;
  if (!S.zone) { const box = S.tlist.getBoundingClientRect(); S.slots = S.trows.map((e) => { const r = e.getBoundingClientRect();
      return {x: r.left - box.left, y: r.top - box.top, w: r.width, h: r.height}; });
    const r = S.trows.map((e) => e.getBoundingClientRect()); S.vertical = r.length < 2 || r[0].bottom <= r[1].top + 2;
    S.tail = box.height - (S.slots[S.slots.length - 1].y + S.slots[S.slots.length - 1].h); }
  return S; })"""
_INFO = """function () { return this.error ? {error: this.error} : {item: this.item, i: this.i, k: this.k, n: this.trows.length, same: this.same,
  zone: this.zone ? this.zoneWords : null, vertical: !!this.vertical}; }"""

# Where the pointer should stop now: the place wanted, read from the list's own box (the rows move during the drag, the
# list does not), and how far the scrolling block around it must go to bring that place to its middle.
_AIM = """function (k, frac) { const el = this.zone || this.tlist; let sc = el;
  while (sc && !(/auto|scroll|overlay/.test(getComputedStyle(sc).overflowY) && sc.scrollHeight > sc.clientHeight + 4)) sc = sc.parentElement || (sc.getRootNode().host || null);
  if (!sc || sc === document.body || sc === document.documentElement) sc = document.scrollingElement; this.scroller = sc;
  const page = sc === document.scrollingElement; const b = page ? {left: 0, top: 0, right: innerWidth, bottom: innerHeight} : sc.getBoundingClientRect();
  const v = {left: Math.max(0, b.left), top: Math.max(0, b.top), right: Math.min(innerWidth, b.right), bottom: Math.min(innerHeight, b.bottom)};
  const r = el.getBoundingClientRect(); let x, y;
  if (this.zone) { x = r.left + r.width / 2; y = r.top + r.height / 2; }
  else { const s = this.slots[Math.min(k, this.slots.length - 1)]; x = r.left + s.x + s.w * (this.vertical ? 0.5 : frac); y = r.top + s.y + s.h * (this.vertical ? frac : 0.5); }
  const want = y - (v.top + v.bottom) / 2; const max = sc.scrollHeight - sc.clientHeight;
  const dy = Math.max(-sc.scrollTop, Math.min(max - sc.scrollTop, want));
  return {x, y, dy, mx: (v.left + v.right) / 2, my: (v.top + v.bottom) / 2, at: sc.scrollTop, seen: y > v.top && y < v.bottom && x > v.left && x < v.right}; }"""
_SCROLL_BY = "function (dy) { this.scroller.scrollBy({top: dy, behavior: 'instant'}); return this.scroller.scrollTop; }"
_SCROLL_TOP = "function () { return this.scroller.scrollTop; }"

# The place the list has opened for the item, 0-based: the hole between two rows, before the first or after the last.
# null: no hole to see (a grid, a list that only draws a line).
_GAP = """function () { if (!this.same || !this.vertical) return null; const box = this.list.getBoundingClientRect(); const h = this.slots[this.i].h;
  const r = this.rows.filter((e) => e !== this.row && e.isConnected).map((e) => e.getBoundingClientRect()).sort((a, b) => a.top - b.top);
  if (!r.length) return null; const gaps = [r[0].top - box.top - this.slots[0].y]; const base = this.slots.length > 1 ?
  this.slots[1].y - this.slots[0].y - this.slots[0].h : 0; for (let n = 1; n < r.length; n++) gaps.push(r[n].top - r[n - 1].bottom - base);
  gaps.push(box.bottom - r[r.length - 1].bottom - this.tail); const big = Math.max(...gaps); return big > h * 0.5 ? gaps.indexOf(big) : null; }"""
_ORDER = """function () { const list = this.tlist.isConnected ? this.tlist : null; const src = this.list.isConnected ? this.list : null;
  const names = (l) => l ? [...l.children].filter((e) => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0; }).filter((e) =>
  this.is(e) || [...e.querySelectorAll('*')].some(this.is)).map(this.name) : null;
  return {order: this.zone ? null : names(list), source: names(src), place: this.zone || !list ? -1 : this.kids(list, this.is).indexOf(this.row),
  inZone: !!this.zone && this.zone.contains(this.row), there: this.row.isConnected || (document.body.innerText || '').includes(this.item)}; }"""


class DragFailed(MediaError):
    """The item is not where it was asked: `info` is the JSON the command prints (where it is, the order) before exit 1."""

    def __init__(self, message: str, info: dict):
        super().__init__(message)
        self.info = info


class _Held:
    """The mouse with the item in hand: the same gesture on both kinds of lists."""

    def __init__(self, c):
        self.c, self.at, self.data = c, (0.0, 0.0), None
        h = humanize()
        self.hand = h if h and h.enabled() else None

    def _mouse(self, kind: str, x: float, y: float, **more) -> None:
        self.c.call("Input.dispatchMouseEvent", type=kind, x=x, y=y, **more)

    def _over(self, x: float, y: float, kind: str = "dragOver") -> None:
        self.c.call("Input.dispatchDragEvent", type=kind, x=x, y=y, data=self.data)

    def take(self, x: float, y: float, away: int) -> None:
        """Press at (x, y) and move a little towards the target (`away`: 1 down, -1 up) to start the drag."""
        if self.hand:
            self.hand.move_cursor(lambda method, session_id=None, **p: self.c.call(method, **p), None, x, y)
        else:
            self._mouse("mouseMoved", x, y, button="none", buttons=0)
        self._mouse("mousePressed", x, y, button="left", buttons=1, clickCount=1)
        self.at = (x, y)
        time.sleep(HOLD_S)
        for step in (4, 9, 14):
            self._mouse("mouseMoved", x, y + away * step, button="left", buttons=1)
            time.sleep(0.04)
        self.at = (x, y + away * 14)
        try:   # a native drag: the browser hands over what is dragged instead of sending mouse events
            self.data = self.c.wait("Input.dragIntercepted", timeout=0.4)["data"]
            self._over(*self.at, kind="dragEnter")
        except OSError:
            self.data = None

    def move(self, x: float, y: float) -> None:
        path = self.hand.mouse_path(self.at, x, y) if self.hand else []
        if not path or path[-1] != (x, y):
            path = [(self.at[0] + (x - self.at[0]) * i / 8, self.at[1] + (y - self.at[1]) * i / 8) for i in range(1, 9)]
        for px, py in path:
            if self.data is not None:
                self._over(px, py)
            else:
                self._mouse("mouseMoved", px, py, button="left", buttons=1)
            time.sleep(random.uniform(0.015, 0.04))
        self.at = (x, y)

    def wheel(self, dy: float) -> None:
        self._mouse("mouseWheel", *self.at, deltaX=0, deltaY=dy, buttons=1)

    def drop(self) -> None:
        if self.data is not None:
            self._over(*self.at, kind="drop")
        self._mouse("mouseReleased", *self.at, button="left", buttons=0, clickCount=1)

    def cancel(self, escape: bool) -> None:
        if self.data is not None:
            self._over(*self.at, kind="dragCancel")
        elif escape:
            for kind in ("keyDown", "keyUp"):
                self.c.call("Input.dispatchKeyEvent", type=kind, key="Escape", code="Escape", windowsVirtualKeyCode=27)
            time.sleep(0.2)
        self._mouse("mouseReleased", *self.at, button="left", buttons=0, clickCount=1)


def drag(port: int, target: str, item: str, to: str, shot: Path | None = None, after: bool = False,
         css: bool = False, dry_run: bool = False) -> dict:
    """Drag `item` just before `to` (`after`: just after; `#K`: the Kth place of its list; any other element: onto it) in
    the page `target`, and read the order back. `dry_run`: everything but the drop, the item is put back where it was."""
    from .cdp import CDP
    c = CDP(port, timeout=20, target=target)
    try:
        res = c.call("Runtime.evaluate", expression=f"{_FIND}({json.dumps(item)}, {json.dumps(to)}, {json.dumps(after)}, {json.dumps(css)})")
        oid = (res.get("result") or {}).get("objectId")
        if not oid:
            raise MediaError("the page could not be searched: " + str((res.get("exceptionDetails") or {}).get("exception", {}).get("description", ""))[:200])

        def on(fn: str, *args):
            r = c.call("Runtime.callFunctionOn", objectId=oid, functionDeclaration=fn, arguments=[{"value": v} for v in args], returnByValue=True)
            if r.get("exceptionDetails"):
                raise MediaError("the list changed while it was being read: " + str(r["exceptionDetails"].get("exception", {}).get("description", ""))[:200])
            return (r.get("result") or {}).get("value")

        info = on(_INFO)
        if info.get("error"):
            raise MediaError(info["error"])
        if info["zone"] and (is_final(to) or is_final(info["zone"])):   # a bin, a « Publish » column: what it does cannot be taken back
            raise MediaError(f"« {info['zone'][:60]} » est un clic final de l'utilisateur : passe la tâche en a_valider")
        i, k, same = info["i"], info.get("k"), info["same"]
        out = {"dragged": info["item"], "from": i + 1}
        if same and i == k:
            return {**out, "to": k + 1, "of": info["n"], "already": True, "order": on(_ORDER)["order"][:12]}
        waited = _pace(c)
        grip = c.call("Runtime.callFunctionOn", objectId=oid, functionDeclaration="function () { return this.grip; }")["result"]["objectId"]
        hit = _settle(c, grip)
        if not hit or hit.get("offscreen"):
            raise MediaError(f"“{info['item']}” cannot be brought into view: nothing moved")
        if not hit.get("inside"):
            raise MediaError(f"“{info['item']}” is covered by another element where it would be taken: nothing moved")

        def bring(place, frac: float) -> dict:
            """Scroll (button held) until the place is in the middle of its block, then the point to stop on."""
            aim = on(_AIM, place, frac)
            for _ in range(12):
                if abs(aim["dy"]) < 24:
                    break
                hand.move(aim["mx"], aim["my"])   # away from the edges, where these lists scroll by themselves
                before = aim["at"]
                if hand.data is None:
                    hand.wheel(aim["dy"])
                    time.sleep(0.25)
                if abs(on(_SCROLL_TOP) - before) < 2:   # a native drag takes no wheel, nor does a block that traps it
                    on(_SCROLL_BY, aim["dy"])
                    time.sleep(0.1)
                last = None
                for _ in range(20):   # a smooth scroll is still moving
                    now = on(_SCROLL_TOP)
                    if now == last:
                        break
                    last = now
                    time.sleep(0.08)
                aim = on(_AIM, place, frac)
            return aim

        c.watch.add("Input.dragIntercepted")
        c.call("Input.setInterceptDrags", enabled=True)
        hand = _Held(c)
        down = (k > i) if same else (on(_AIM, k or 0, 0.5)["y"] > hit["y"])
        held = True
        try:
            hand.take(hit["x"], hit["y"], 1 if down else -1)
            # the far side of the place first: a list that splits each row in two halves (before / after) reads it right
            fracs = (0.7, 0.5, 0.9, 1.2) if (down if same else k is not None and k >= info["n"]) else (0.3, 0.5, 0.1, -0.2)
            gap = None
            for frac in fracs:
                aim = bring(k, frac)
                if not aim["seen"] and frac == fracs[0]:
                    hand.move(hit["x"], hit["y"]); hand.cancel(escape=True); held = False
                    raise MediaError(f"the place of “{to}” cannot be brought into view: nothing moved")
                x = hit["x"] if same and info["vertical"] else aim["x"]   # straight up or down, on the column of handles
                hand.move(x, aim["y"])
                hand.move(x, aim["y"] + (1 if down else -1))   # a list re-reads its state on a move, not on a pause
                time.sleep(GAP_S)
                gap = on(_GAP) if same else None
                if gap == k or hand.data is not None or not same or not info["vertical"]:
                    break
            lost = gap is not None and gap not in (i, k)
            if not lost and same and info["vertical"] and gap != k and hand.data is None:   # no gap to see: back on the first aim
                aim = on(_AIM, k, fracs[0])
                hand.move(hit["x"], aim["y"])
                time.sleep(GAP_S)
            if dry_run or lost:
                picture = _picture(c, shot)
                home = bring(i, 0.5) if same else {"x": hit["x"], "y": hit["y"]}
                hand.move(hit["x"] if info["vertical"] else home["x"], home["y"])
                time.sleep(GAP_S)
                hand.cancel(escape=not same or on(_GAP) != i)
                held = False
                time.sleep(0.6)
                order = on(_ORDER)
                info_out = {**out, "dropped": False, "now": (order["source"] or []).index(info["item"]) + 1 if info["item"] in (order["source"] or []) else None,
                            "order": (order["source"] or [])[:12], **picture}
                if lost:
                    raise DragFailed(f"the list opened place {gap + 1} instead of {k + 1}: not dropped, the item went back", {**info_out, "opened": gap + 1})
                return {**info_out, "would_go_to": k + 1 if k is not None else info["zone"],
                        "gap_seen": gap == k if same else None, "how": "native" if hand.data is not None else "mouse"}
            hand.drop()
            held = False
        finally:
            if held:   # an error on the way: never leave the button down, nor drop on what is under it
                try:
                    hand.cancel(escape=True)
                except OSError:
                    pass
            try:
                c.call("Input.setInterceptDrags", enabled=False)
            except OSError:
                pass

        def arrived() -> tuple[bool, dict]:
            o = on(_ORDER)
            if info["zone"]:
                return o["inZone"] or (o["there"] and info["item"] not in (o["source"] or [])), o
            names = o["order"] or []
            if names.count(info["item"]) == 1:
                at = names.index(info["item"])
            else:
                at = o["place"]
            o["at"] = at
            return (at == k if same else at >= 0), o

        end = time.monotonic() + READ_BACK_S
        done, state = arrived()
        while not done and time.monotonic() < end:
            time.sleep(0.25)
            done, state = arrived()
        if done:   # a site that refuses the change puts the old order back
            time.sleep(1.2)
            done, state = arrived()
        out["how"] = "native" if hand.data is not None else "mouse"
        if info["zone"]:
            out["onto"] = info["zone"]
        else:
            out.update(to=state["at"] + 1 if state["at"] >= 0 else None, of=len(state["order"] or []), order=(state["order"] or [])[:12])
        if waited:
            out["waited_ms"] = round(waited * 1000)
        out.update(_picture(c, shot))
        if not done:
            raise DragFailed(f"“{info['item']}” was dropped but is not " + (f"in “{info['zone'][:60]}”" if info["zone"] else
                             f"at place {k + 1}") + ": read `order` and the page before trying again", out)
        return out
    finally:
        c.close()


def _picture(c, shot: Path | None) -> dict:
    if not shot:
        return {}
    shot.parent.mkdir(parents=True, exist_ok=True)
    shot.write_bytes(base64.b64decode(c.call("Page.captureScreenshot", format="jpeg", quality=70)["data"]))
    return {"shot": str(shot)}
