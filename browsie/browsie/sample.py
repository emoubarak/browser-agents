"""The sample task: what Browsie does, seen in one click before any AI or account is connected. A fixed script, not a model: on
a public demo shop it signs in with the login printed on the page, puts one bag in the cart, fills in the order form, and stops
before the last button, as every task does. The human takes over, presses it, and gets the receipt.

`python -m browsie.sample N` runs it inside `admin claude N` (launcher.command), which owns the time limit, the stop and the
timeline like any other run."""
import base64
import json
import sys
import threading
import time
from pathlib import Path

from . import db
from .cdp import CDP

ENGINE = "sample"
ENTRY = {"label": "Sample script", "harness": ENGINE, "args": []}
SITE = "saucedemo.com"
URL = f"https://www.{SITE}/"
FINAL = "Finish"
GOAL = "Sample: order a backpack on a demo shop, and leave the last click to me"
LOAD_S = 90   # a slow computer needs it; without internet the browser shows its own error page, which ends the wait after 20 s
START_S = 300   # the first start of a browser on a new computer is the slowest it will ever have
# (what the timeline says, what is typed, what is pressed, what the next page shows)
STEPS = [
    ("Sign in with the login shown on the page", {"#user-name": "standard_user", "#password": "secret_sauce"},
     ["#login-button"], "#add-to-cart-sauce-labs-backpack"),
    ("Put the backpack in the cart", {}, ["#add-to-cart-sauce-labs-backpack", ".shopping_cart_link"], "#checkout"),
    ("Start the order", {}, ["#checkout"], "#first-name"),
    ("Fill in the order form", {"#first-name": "Sample", "#last-name": "Shopper", "#postal-code": "10001"},
     ["#continue"], "#finish"),
]


class Unreachable(Exception):
    """The demo shop did not show what the script expects."""


ONE_AT_A_TIME = threading.Lock()   # the back-office is the only one that asks (POST /api/sample), in one process


def open_sample(con) -> int | None:
    """The sample still going on, if any: one at a time."""
    marks = ",".join("?" * len(db.DONE))
    row = con.execute(f"select id from tasks where goal=? and status not in ({marks}) order by id desc limit 1",
                      (GOAL, *db.DONE)).fetchone()
    return row["id"] if row else None


def ask(con, source: str = "the back-office") -> dict:
    """Create the sample task and ask the host to run it: {id, existing}. Two requests at the same moment: the second one
    waits (add_task commits on its way, a transaction would not hold), then finds the first one's task."""
    with ONE_AT_A_TIME:
        return _ask(con, source)


def _ask(con, source: str) -> dict:
    from . import provenance, service
    tid = open_sample(con)
    if tid:
        if con.execute("select launch from tasks where id=?", (tid,)).fetchone()["launch"] == "erreur":
            service.request_launch(con, tid, ENGINE, source)
        return {"id": tid, "existing": True}
    tid = service.add_task(con, service.EPHEMERAL, GOAL, sites=[SITE], egress="home", created_by=provenance.of_source(source))
    service.request_launch(con, tid, ENGINE, source)
    return {"id": tid, "existing": False}


def _find(c, css: str) -> str | None:
    return (c.call("Runtime.evaluate", expression=f"document.querySelector({json.dumps(css)})").get("result") or {}).get("objectId")


def _on_error_page(c) -> bool:
    return str((c.call("Runtime.evaluate", expression="location.href").get("result") or {}).get("value")).startswith("chrome-error:")


def _shown(c) -> str:
    """What the page says instead, so that a failure tells a shop that is down from a connection that is."""
    try:
        text = (c.call("Runtime.evaluate", expression="(document.title + ' | ' + (document.body?.innerText || '')).replace(/\\s+/g, ' ').slice(0, 160)")
                .get("result") or {}).get("value")
    except OSError:
        text = ""
    return f" (the page shows: “{text}”)" if text and text.strip(" |") else " (the page is empty)"


def _wait(c, css: str, seconds: float = LOAD_S) -> str:
    start = time.monotonic()
    while (waited := time.monotonic() - start) < seconds:
        try:
            oid = _find(c, css)
            if not oid and waited > 20 and _on_error_page(c):
                break
        except OSError:   # the page is changing under us
            oid = None
        if oid:
            return oid
        time.sleep(0.2)
    raise Unreachable(f"the demo shop ({SITE}) did not answer as expected{_shown(c)}")


def _type(c, css: str, text: str) -> None:
    from .media import _mouse_click
    _mouse_click(c, _wait(c, css), css)
    for ch in text:   # key by key: whoever watches sees it being typed
        c.call("Input.dispatchKeyEvent", type="keyDown", text=ch, key=ch)
        c.call("Input.dispatchKeyEvent", type="keyUp", key=ch)
        time.sleep(0.04)


def _step(con, c, tid: int, step, since: float) -> None:
    from .media import _mouse_click
    said, fields, buttons, then = step
    done = []
    for css, text in fields.items():
        _type(c, css, text)
        done.append(f"typed “{text}”")
    for css in buttons:
        _mouse_click(c, _wait(c, css), css)
        time.sleep(0.4)
    _wait(c, then)
    time.sleep(0.4)   # the page is painted before its picture is taken
    shot = db.db_path().parent / "shots" / str(tid) / f"{int(time.time() * 1000)}.jpg"
    shot.parent.mkdir(parents=True, exist_ok=True)
    shot.write_bytes(base64.b64decode(c.call("Page.captureScreenshot", format="jpeg", quality=70)["data"]))
    url = (c.call("Runtime.evaluate", expression="location.href").get("result") or {}).get("value")
    db.add_event(con, tid, "jev", json.dumps({"goal": said, "start": URL, "status": "done", "url": url, "actions": done, "calls": 0,
                                               "needs": None, "ms": round((time.monotonic() - since) * 1000), "shot": shot.name},
                                              ensure_ascii=False))
    con.commit()


def _total(c) -> str:
    text = (c.call("Runtime.evaluate", expression="document.querySelector('.summary_total_label')?.innerText || ''")
            .get("result") or {}).get("value") or ""
    return text.partition("$")[2].strip()


def run(tid: int) -> str:
    """The whole sample; returns the summary the timeline shows."""
    from . import cli, service
    from .reconciler import _own_tab
    con = db.connect()
    t, ident, lock = cli._prepare(con, tid, [URL], "act")
    try:
        service.wait_ready(ident["cdp_port"], START_S)
        browser = CDP(ident["cdp_port"])
        try:
            target = browser.call("Target.createTarget", url=URL)["targetId"]
        finally:
            browser.close()
        _own_tab(ident["name"], target, tid)
        cli.note_gestures(tid)
        from . import cdp
        if cdp.FEED:
            cdp.FEED.say("go", target, site=SITE)
        c = CDP(ident["cdp_port"], timeout=60, target=target)
        try:
            c.call("Page.bringToFront")
            for step in STEPS:
                since = time.monotonic()
                if step is STEPS[0]:
                    _wait(c, "#user-name")
                _step(con, c, tid, step, since)
            total = _total(c)
        finally:
            c.close()
    except (Unreachable, OSError) as exc:
        cli.set_status(con, tid, "echec", f"{exc}. Check this computer's internet connection, then try the sample again.")
        return f"The sample stopped: {exc}."
    finally:
        lock.close()
    price = f"${total} with tax" if total else "ready"
    con.execute("update tasks set result=?, final_click=? where id=?",
                (f"**One backpack, {price}.** The cart and the order form were filled in for you. The last click was left to you.\n\n"
                 "This is a demo shop: no money, no delivery.", FINAL, tid))
    con.commit()
    cli.set_status(con, tid, "a_valider", f"the order is filled in ({price}); a demo shop, nothing is really bought")
    return f"The order is filled in. Take over and click “{FINAL}”."


if __name__ == "__main__":
    print(run(int(sys.argv[1])))
