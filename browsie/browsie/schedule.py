"""Scheduled tasks: a cron expression (or one date) that creates an ordinary task, and optionally launches it.

The back-office and the CLI write rows of `schedules` (wishes); the reconciler of the host calls `tick()`, which
creates the task (service.add_task) and asks for its launch (service.request_launch) when a schedule is due. Times are
the host's local time (the reconciler computes `next_run`: the back-office may sit in a container with another zone).
"""
import json
import re
import time
from datetime import datetime, timedelta

from . import db

# a cron run missed (machine off, reconciler down) by more than this is skipped, not run late: "every 5 minutes" must not
# fire a burst on boot. A one-off date is always run, however late: it was asked for.
CATCH_UP = 600
FIELDS = (("minute", 0, 59), ("hour", 0, 23), ("day", 1, 31), ("month", 1, 12), ("weekday", 0, 7))
ALIASES = {"@hourly": "0 * * * *", "@daily": "0 0 * * *", "@midnight": "0 0 * * *", "@weekly": "0 0 * * 0",
           "@monthly": "0 0 1 * *", "@yearly": "0 0 1 1 *", "@annually": "0 0 1 1 *"}
NAMES = {"month": ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"],
         "weekday": ["sun", "mon", "tue", "wed", "thu", "fri", "sat"]}


MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")   # fixed: never the host's locale
DAYS = ("Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")


class BadCron(ValueError):
    pass


def when(ts: float) -> str:
    """A moment for a message, en-GB, 24-hour: 21 Nov 14:30."""
    d = datetime.fromtimestamp(ts)
    return f"{d.day} {MONTHS[d.month - 1]} {d:%H:%M}"


def _num(token: str, kind: str, lo: int) -> int:
    token = token.lower()
    if token in NAMES.get(kind, []):
        return NAMES[kind].index(token) + (1 if kind == "month" else 0)
    if not token.isdigit():
        raise BadCron(f"{kind}: {token!r} is not a number")
    return int(token)


def _field(text: str, kind: str, lo: int, hi: int) -> set[int]:
    out: set[int] = set()
    for part in text.split(","):
        rng, _, step = part.partition("/")
        if step and (not step.isdigit() or int(step) < 1):
            raise BadCron(f"{kind}: invalid step {step!r}")
        if rng == "*":
            a, b = lo, hi
        elif "-" in rng:
            x, _, y = rng.partition("-")
            a, b = _num(x, kind, lo), _num(y, kind, lo)
        else:
            a = _num(rng, kind, lo)
            b = hi if step else a
        if a < lo or b > hi or a > b:
            raise BadCron(f"{kind}: {rng!r} is outside {lo}-{hi}")
        out.update(range(a, b + 1, int(step) if step else 1))
    return out


def parse(expr: str) -> tuple[list[set[int]], bool, bool]:
    """The five sets (minute, hour, day, month, weekday 0-6), and whether day / weekday were restricted."""
    expr = ALIASES.get((expr or "").strip().lower(), (expr or "").strip())
    parts = expr.split()
    if len(parts) != 5:
        raise BadCron("5 fields expected: minute hour day month weekday (e.g. 0 9 * * 1-5), or @daily, @hourly…")
    sets = [_field(p, k, lo, hi) for p, (k, lo, hi) in zip(parts, FIELDS)]
    sets[4] = {d % 7 for d in sets[4]}   # 7 = Sunday too
    return sets, parts[2] != "*", parts[4] != "*"


def next_after(expr: str, after: float) -> float:
    """The first minute strictly after `after` (epoch) the expression matches, in local time. BadCron when it never does."""
    (mins, hours, days, months, wdays), dom, dow = parse(expr)
    t = datetime.fromtimestamp(after).replace(second=0, microsecond=0) + timedelta(minutes=1)
    day = t.replace(hour=0, minute=0)
    for _ in range(366 * 5):   # a 29 February needs up to 4 years
        # cron: when both day-of-month and weekday are restricted, either one matches
        wd = (day.weekday() + 1) % 7
        ok_day = ((day.day in days) or (wd in wdays)) if dom and dow else (day.day in days and wd in wdays)
        if day.month in months and ok_day:
            for h in sorted(hours):
                for m in sorted(mins):
                    c = day.replace(hour=h, minute=m)
                    if c >= t:
                        return c.timestamp()
        day += timedelta(days=1)
    raise BadCron("this expression never matches a date")


def describe(expr: str) -> str:
    """A few words for the usual shapes (« every day at 09:00 »), the expression itself otherwise."""
    expr = ALIASES.get((expr or "").strip().lower(), (expr or "").strip())
    p = expr.split()
    if len(p) != 5:
        return expr
    mi, h, d, mo, w = p
    if p == ["*"] * 5:
        return "every minute"
    if mi.startswith("*/") and p[1:] == ["*"] * 4:
        return "every minute" if mi[2:] == "1" else f"every {mi[2:]} minutes"
    if h == "*" and d == mo == w == "*" and mi.isdigit():
        return f"every hour at :{int(mi):02d}"
    if h.startswith("*/") and mi.isdigit() and d == mo == w == "*":
        return f"every {'hour' if h[2:] == '1' else h[2:] + ' h'} at :{int(mi):02d}"
    if mi.isdigit() and h.isdigit() and mo == "*":
        at = f"{int(h):02d}:{int(mi):02d}"
        if d == w == "*":
            return f"every day at {at}"
        if d == "*" and w == "1-5":
            return f"Monday to Friday at {at}"
        if w == "*" and d.isdigit():
            return f"on day {int(d)} of every month at {at}"
        if d == "*" and w.isdigit() and int(w) <= 7:
            return f"every {DAYS[int(w)]} at {at}"
        if d == "*" and re.fullmatch(r"[0-7](,[0-7])+", w) and w not in ("0,6", "6,0", "6,7"):
            days = sorted({int(x) or 7 for x in w.split(",")})
            if days == [1, 2, 3, 4, 5]:
                return f"Monday to Friday at {at}"
            return f"every day at {at}" if len(days) == 7 else f"every {', '.join(DAYS[x] for x in days[:-1])} and {DAYS[days[-1]]} at {at}"
        if d == "*" and w in ("0,6", "6,0", "6-7", "6,7"):
            return f"weekends at {at}"
    return expr


def check(cron: str, run_at: float | None) -> None:
    """Raises BadCron: exactly one of a cron expression or a date, valid."""
    if bool(cron) == bool(run_at):
        raise BadCron("a recurrence (cron) or a date, not both, not neither")
    if cron:
        next_after(cron, time.time())
    elif run_at < time.time() - 60:
        raise BadCron("this date has passed")


def compute_next(row, now: float) -> float | None:
    if row["cron"]:
        return next_after(row["cron"], now)
    return row["run_at"]


def _fail(con, row, why: str, disable: bool) -> None:
    con.execute("update schedules set message=?, enabled=? where id=?", (why[:300], 0 if disable else row["enabled"], row["id"]))
    con.commit()


def fire(con, row, now: float | None = None) -> int | None:
    """Create the task of a schedule and ask for its launch. Returns the task id (None when skipped or refused)."""
    from . import given, service
    now = now or time.time()
    last = row["last_task"] and con.execute("select status from tasks where id=?", (row["last_task"],)).fetchone()
    if last and last["status"] not in db.DONE and row["cron"]:   # the previous run is not over: never pile them up
        con.execute("update schedules set message=? where id=?", (f"skipped at {datetime.fromtimestamp(now):%H:%M}: task #{row['last_task']} is still running", row["id"]))
        con.commit()
        return None
    try:
        tid = service.add_task(con, row["identity"], row["goal"], json.loads(row["sites"] or "[]"), bool(row["shared"]),
                               bool(row["quiet"]), False, row["decision"], row["egress"], row["depth"],
                               created_by=f"schedule:{row['id']}", autofinish=None if row["autofinish"] is None else bool(row["autofinish"]),
                               files=given.of_schedule(db.db_path().parent, row))
    except service.Refused as exc:
        _fail(con, row, str(exc), disable=not row["cron"])
        return None
    con.execute("update tasks set schedule=? where id=?", (row["id"], tid))
    db.add_event(con, tid, "note", f"Scheduled (#{row['id']}): {describe(row['cron']) if row['cron'] else 'once'}")
    msg = ""
    if row["engine"]:
        try:
            service.request_launch(con, tid, row["engine"], source=f"schedule #{row['id']}")
        except service.Refused as exc:
            msg = f"task #{tid} created but not launched: {exc}"
    con.execute("update schedules set last_run=?, last_task=?, runs=runs+1, message=? where id=?", (now, tid, msg, row["id"]))
    con.commit()
    return tid


def tick(con, now: float | None = None) -> list[int]:
    """One pass of the reconciler: fill missing `next_run`, fire what is due, schedule the next time. Returns the task ids."""
    now = now or time.time()
    started = []
    for row in con.execute("select * from schedules where enabled=1 order by id").fetchall():
        try:
            nxt = row["next_run"]
            if nxt is None:
                nxt = compute_next(row, now)
                con.execute("update schedules set next_run=? where id=?", (nxt, row["id"]))
                con.commit()
            if nxt is None or nxt > now:
                continue
            late = now - nxt
            if row["cron"] and late > CATCH_UP:
                con.execute("update schedules set message=?, next_run=? where id=?",
                            (f"{when(nxt)} missed (machine off?), not made up",
                             next_after(row["cron"], now), row["id"]))
                con.commit()
                continue
            tid = fire(con, row, now)
            if tid:
                started.append(tid)
            if row["cron"]:
                con.execute("update schedules set next_run=? where id=?", (next_after(row["cron"], now), row["id"]))
            else:   # a one-off date is over once it has fired (or was refused, see _fail)
                con.execute("update schedules set enabled=0, next_run=NULL where id=?", (row["id"],))
            con.commit()
        except BadCron as exc:
            _fail(con, row, str(exc), disable=True)
    return started
