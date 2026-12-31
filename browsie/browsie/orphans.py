"""Nothing stays on that should not (#29): the browser copies of tasks nobody drives any more.

A task's copy is released when its status moves to an end (`cli.set_status`), by whoever drives it. When the driver
dies without a word (the PC crashed, a terminal session was closed, a collection run was killed), the task stays
`en_cours` for ever and its copy is started again at every boot: seven of them on 2026-11-16, the oldest 16 days old.
The reconciler runs reap() about once a minute (and at its start), outside its lock (set_status runs a pass):

- a copy whose task is over (a command once started one after `echec`): released;
- an `en_cours` task whose last activity is older than this boot, BOOT_GRACE after the boot (time for a resumed
  session to go on): nothing can drive it any more, it ends in `echec` with the reason (its copy goes, the phone is
  told, as for any echec);
- an `en_cours` task nobody drives whose browser copy has stopped or is gone (#139: #946, #1053 exited, #896 had no
  container): it ends in `echec` with the reason, at the next pass of the daemon (`states` given by the caller, the
  container states of this instance's copies); a copy the reaper itself stopped at IDLE_STOP is left alone (its next
  command starts it again), and a task whose copy holds a login done by hand is left to its alert below;
- an `en_cours` task nobody drives that has had no activity for STALE_END (a day: the copy had been stopped at IDLE_STOP,
  that note counts as activity): it ends in `echec` with the reason, its copy goes, the phone is told as for any echec
  (#100: #491, #494, #613 and #839 stayed « en cours » for 3 to 4 days after their copies were stopped, nothing took them
  further). A task whose copy holds a login the human did by hand is told once and left. An instruction added to an ended
  task reopens it (service.request_followup), `admin task set N en_cours` too;
- an `en_attente` task idle for WAIT_EXPIRE (a week): a quiet one (a test nobody will start) is cancelled, another is
  told once (#100: #156, a test planned on 12 October, waited 977 h);
- an `en_attente` / `en_cours` task idle for IDLE_STOP whose copy still runs: the copy is stopped (one alert); the task
  stays as it is and its next command starts the copy again (service.ensure_worker);
- the undercover browser of a task that has gone on at home for SPARE_STOP (egress.activate): stopped, it holds no login and
  starts again when a page needs it. The other way round nothing is stopped: a form or a login may wait in that one;
- a task waiting for a human (login, captcha...) for HUMAN_ALERT: one alert, the copy stays (the human needs it).

Never a task someone drives right now: its worker's lock held (`admin read`, `admin jev`, `admin run`), a launch
asked or running (the launcher has its own watch, launcher.tick), or any activity within the delays above.
"""
import json
import os
import time
from pathlib import Path

from . import db
from .runtime import BACKOFFICE_PORT, DATA, media_port

BOOT_GRACE = 30 * 60     # s after the boot before a task last driven before it is called abandoned
IDLE_STOP = 6 * 3600     # s without any activity before an idle task's copy is stopped
SPARE_STOP = 10 * 60     # s after which the undercover browser of a task back at home gives its memory back
HUMAN_ALERT = 24 * 3600  # s a task may wait for a human before the phone is told again
STALE_END = 24 * 3600    # s an `en_cours` task nobody drives may stay without activity before it ends in echec (the doctor's « over a day »)
WAIT_EXPIRE = 7 * 24 * 3600   # s an `en_attente` task may wait for its first run: a quiet one is then cancelled, another one told once
EVERY = 60               # s between two passes of the daemon
RELEASE_DELAY = 5 * 60   # s after a task ended before its copy goes: set_status still copies its logins back (relecture 17/11)
ALERTS_KEY = "reaper_alerts"   # meta: {task id: updated_at alerted}, so an alert goes once (the task is never touched)
HUMAN = tuple(s for s in db.ACTIVE if s != "en_cours")


def boot_time() -> float:
    """When this boot started (epoch): every process of an earlier boot is gone."""
    for line in Path("/proc/stat").read_text().splitlines():
        if line.startswith("btime "):
            return float(line.split()[1])
    raise OSError("no btime in /proc/stat")


def locked_inodes() -> set[int]:
    """Inodes of the files someone holds a flock on (/proc/locks): reading it never takes a lock, so a command that
    starts at that very moment is never refused because of us."""
    import re
    held = set()
    try:
        text = Path("/proc/locks").read_text()
    except OSError:
        return held
    for line in text.splitlines():   # "1: FLOCK  ADVISORY  WRITE 3225 00:2b:1234567 0 EOF" ("1: -> FLOCK ..." waits)
        if "FLOCK" in line.split():
            m = re.search(r"\s[0-9a-f]+:[0-9a-f]+:(\d+)\s", line)
            if m:
                held.add(int(m.group(1)))
    return held


def driven(worker: str | None, held: set[int]) -> bool:
    """True when a command holds the worker's lock (cli._prepare keeps it for the whole command)."""
    if not worker:
        return False
    try:
        return (DATA / "locks" / f"{worker}.lock").stat().st_ino in held
    except OSError:
        return False


# how a task status reads in a message shown to the user (the stored value stays French)
STATUS_EN = {"en_attente": "waiting", "en_cours": "running", "login": "login needed", "captcha": "captcha", "2fa": "2FA code",
             "a_valider": "ready to send", "a_verifier": "result to check", "bloque": "site blocked"}


def _copy_gone(t, states: dict[str, str]) -> bool:
    """True when the task's browser copy has no running container: its identity row is gone (the container went with
    it), or it should run and is stopped (#139)."""
    if not t["worker"]:
        return False   # a --shared task drives the profile itself: no container of its own
    if t["copy_of"] is None:
        return True    # no identity row: the copy is gone
    return t["copy_desired"] == "running" and states.get(t["worker"]) != "running"


def _ago(seconds: float) -> str:
    h = seconds / 3600
    return f"{h / 24:.0f} d" if h >= 48 else f"{h:.0f} h"


def _alert(t, title: str, message: str) -> None:
    if t["quiet"]:   # a test task never notifies the phone
        return
    from . import service
    from .cli import notify
    notify(f"⚠️ {t['identity']}, task #{t['id']}: {title}", message, f"{service.backoffice_base()}/#tasks/{t['id']}", task=t["id"], status=t["status"])


def reap(con, now: float | None = None, boot: float | None = None, held: set[int] | None = None,
         states: dict[str, str] | None = None) -> dict:
    """One pass. Returns what it did: {"released": [ids], "abandoned": [ids], "stale": [ids], "expired": [ids], "stopped": [ids],
    "gone": [ids], "alerted": [ids]}. `states`: the container state of every identity of this instance (name ->
    "running" | "stopped", absent = gone), read by the caller (reconciler.reap_and_log); None (a test, or the engine
    unreadable) leaves the #139 check alone, nothing else changes."""
    from . import service
    from .cli import set_status
    now = time.time() if now is None else now
    boot = boot_time() if boot is None else boot
    held = locked_inodes() if held is None else held
    out = {"released": [], "abandoned": [], "stale": [], "expired": [], "stopped": [], "gone": [], "alerted": []}
    # 1. copies of ended tasks: release_worker again (its lanes too); the reconciler deletes them on its next pass
    for t in con.execute(f"select distinct t.id, t.worker, t.spare, t.updated_at from tasks t join identities i on i.name in (t.worker, t.spare) "
                         f"where i.parent is not null and i.desired != 'deleted' "
                         f"and t.status in ({','.join('?' * len(db.DONE))})", db.DONE).fetchall():
        # not in the minutes after the end: set_status is still telling the phone and copying the logins back into the
        # profile before it releases the copy itself; taking the copy now would lose a login made by hand
        if driven(t["worker"], held) or driven(t["spare"], held) or now - (t["updated_at"] or 0) < RELEASE_DELAY:
            continue
        try:
            service.release_worker(con, t["id"])
            out["released"].append(t["id"])
        except Exception as exc:   # one bad row must not stop the pass (its alerts would go again every minute)
            print(f"reap: release of task {t['id']} failed: {exc}", flush=True)
    # 1b. undercover browsers waiting beside the one in use: the last change of side is their last use
    for r in con.execute("select i.name, t.id, (select max(ts) from events e where e.task_id = t.id and e.kind = 'note' "
                         "and e.message like 'Internet exit: this PC%') as since from tasks t join identities i on i.name = t.spare "
                         "where i.parent is not null and i.proxy != '' and i.desired = 'running'").fetchall():
        if con.execute("select 1 from events where task_id=? and kind='note' and message like 'Terminal: %'", (r["id"],)).fetchone():
            continue   # `admin exec`: a terminal goes with its browser, and its /work was promised for the whole task
        if not driven(r["name"], held) and now - (r["since"] or 0) > SPARE_STOP:
            con.execute("update identities set desired='stopped' where name=? and desired='running'", (r["name"],))
            con.commit()
    alerts = (db.get_meta(con).get(ALERTS_KEY) or {}).get("value") or {}
    marks = ",".join("?" * len(db.ACTIVE))
    rows = con.execute(f"select t.*, i.parent as copy_of, i.desired as copy_desired from tasks t "
                       f"left join identities i on i.name = t.worker "
                       f"where t.status in ({marks}, 'en_attente') order by t.id", db.ACTIVE).fetchall()
    for t in rows:
        try:
            _reap_one(con, t, now, boot, held, alerts, out, set_status, states)
        except Exception as exc:   # one bad row must not stop the pass before set_meta (its alerts would go every minute)
            print(f"reap: task {t['id']} skipped: {exc}", flush=True)
    live = {str(r["id"]) for r in rows}
    kept = {k: v for k, v in alerts.items() if k in live}
    if out["alerted"] or kept != alerts:
        db.set_meta(con, ALERTS_KEY, kept)
    return out


def _reap_one(con, t, now, boot, held, alerts, out, set_status, states=None) -> None:
    from . import service
    if t["wish"]:
        return   # the host is acting on it (stop, delete, end): never race a pending wish
    if t["launch"] in ("demandee", "en_cours") or driven(t["identity"] if t["shared"] else t["worker"], held) or driven(t["spare"], held):   # a --shared task has no copy: cli locks the profile's name
        return
    idle = now - (t["updated_at"] or 0)
    before_boot = t["status"] == "en_cours" and (t["updated_at"] or 0) < boot
    # abandoned: driven before this boot, nothing since the grace AND idle for IDLE_STOP (a session resumed from the
    # laptop may only come back later: 30 min alone was too short, relecture 17/11)
    if before_boot and now - boot > BOOT_GRACE and idle > IDLE_STOP:
        tm = time.localtime(t["updated_at"] or 0)
        when = f"{tm.tm_mday} {time.strftime('%b %H:%M', tm)}"
        set_status(con, t["id"], "echec", f"Abandoned: the machine restarted during the task (last activity "
                   f"on {when}), nothing was driving it any more. Reopen it (admin task set {t['id']} en_cours) or recreate it.")
        out["abandoned"].append(t["id"])
    elif before_boot:
        pass   # its fate is the branch above, once the grace and IDLE_STOP are past: stopping its copy now would
        #        write a note (updated_at = now) and it would never be called abandoned (relecture 17/11)
    elif t["status"] == "en_cours" and idle > STALE_END and service.had_handoff(con, t["id"]):
        # a login the human did by hand lives in the (stopped) copy only: ending the task would release the copy without
        # copying it back (service.sync_cookies_back wants a running copy), so this one is told, once, and left (review 22/11)
        if alerts.get(str(t["id"])) != t["updated_at"]:
            _alert(t, f"no pilot for {_ago(idle)}", "A login you did by hand is only in its browser copy. Resume it (« Resume » in "
                   "the back-office) so the login is copied back, or cancel it (admin task set N annulee).")
            alerts[str(t["id"])] = t["updated_at"]
            out["alerted"].append(t["id"])
    elif t["status"] == "en_cours" and idle > STALE_END:
        # nobody drives it (no lock, no launch) and nothing was written on it for a day: its pilot is gone for good (#100). The
        # copy had been stopped at IDLE_STOP and holds no login done by hand (the branch above): ending the task releases it.
        set_status(con, t["id"], "echec", f"Abandoned: no activity for {_ago(idle)} and nothing was driving it (its browser copy "
                   f"is released). Add an instruction to reopen it (or admin task set {t['id']} en_cours), or create it again.")
        out["stale"].append(t["id"])
    elif t["status"] == "en_cours" and states is not None and _copy_gone(t, states):
        # #139 (#946, #1053, #896): the copy stopped or is gone while the task still runs and nothing drives it. A copy
        # the reaper stopped at IDLE_STOP (desired='stopped') is left alone: its next command starts it again. A login
        # done by hand lives in the copy only: left to the alert branch below, as above.
        if not service.had_handoff(con, t["id"]):
            set_status(con, t["id"], "echec", f"Browser copy is stopped or gone while the task still runs and nothing drives "
                       f"it. Reopen it (admin task set {t['id']} en_cours) or create it again.")
            out["gone"].append(t["id"])
    elif t["status"] == "en_attente" and idle > WAIT_EXPIRE:
        if t["quiet"]:   # a test nobody started: it expires, as the others of its kind
            set_status(con, t["id"], "annulee", f"Expired: still waiting after {_ago(idle)}, nobody started it. Create it again "
                       "if it is still wanted.")
            out["expired"].append(t["id"])
        elif alerts.get(str(t["id"])) != t["updated_at"]:
            _alert(t, f"waiting for {_ago(idle)}, never started", "Nobody has started it. Run it from the back-office or the terminal, "
                   "or cancel it (admin task set N annulee).")
            alerts[str(t["id"])] = t["updated_at"]
            out["alerted"].append(t["id"])
    elif (t["status"] in ("en_cours", "en_attente") and t["copy_of"] and t["copy_desired"] == "running"
          and idle > IDLE_STOP):
        con.execute("update identities set desired='stopped' where name in (?,?) and parent is not null and desired='running'",
                    (t["worker"], t["spare"]))
        db.add_event(con, t["id"], "note", f"Browser copy stopped: no activity for {_ago(idle)} "
                     "(it starts again on the next command on the task)")
        con.commit()
        _alert(t, "copy stopped", f"no activity for {_ago(idle)}; the task stays {STATUS_EN.get(t['status'], t['status'])}, its copy "
               "starts again on the next command")
        out["stopped"].append(t["id"])
    elif t["status"] in HUMAN and idle > HUMAN_ALERT and alerts.get(str(t["id"])) != t["updated_at"]:
        _alert(t, f"waiting for {_ago(idle)}", f"status: {STATUS_EN.get(t['status'], t['status'])}. It is still waiting for someone and "
               "keeps its browser on; do the step, or cancel it (admin task set N annulee)")
        alerts[str(t["id"])] = t["updated_at"]
        out["alerted"].append(t["id"])


# ---- a profile nobody uses goes to sleep (its container stops), the next use wakes it (service.wake) ---------------
# 20/11/2026, the user: « fais en sorte que la ram soit utilisée que quand y a besoin ». Eleven profiles kept a Chrome up
# 24/7 for nothing (~1.3 GB). A sleeping profile keeps its folder (every persistent login); waking it costs a few
# seconds, paid by the first command or by the « Ouvrir » that needs it.

SLEEP_MIN = 20   # min without any use before a profile sleeps: longer than a pause between two steps of one session
#                  or a human gone to fetch a 2FA code, short enough that a profile used once in an evening frees its RAM


def sleep_after() -> float:
    """The idle delay in seconds (PROFILE_SLEEP_MIN in .env, minutes; 0 = never sleep)."""
    try:
        return max(0.0, float(os.environ.get("PROFILE_SLEEP_MIN") or SLEEP_MIN)) * 60
    except ValueError:
        return SLEEP_MIN * 60


def viewer_ports() -> set[int]:
    """Local ports with an established TCP connection on this machine (/proc/net/tcp, tcp6): a Neko page open on a
    profile holds its web UI port (its websocket) and often its media port, whoever opened it (this PC's browser, or
    `tailscale serve` for the phone and the laptop). Never the CDP port: the agent daemons and refresh_sites hold it."""
    ports = set()
    for f in ("/proc/net/tcp", "/proc/net/tcp6"):
        try:
            lines = Path(f).read_text().splitlines()[1:]
        except OSError:
            continue
        for line in lines:   # "  0: 0100007F:18A5 0100007F:9C40 01 ..." (01 = ESTABLISHED)
            parts = line.split()
            if len(parts) > 3 and parts[3] == "01":
                try:
                    ports.add(int(parts[1].rsplit(":", 1)[1], 16))
                except (IndexError, ValueError):
                    pass
    return ports


def session_logins(port: int) -> list[str]:
    """Sites the running profile is logged in on only by a session cookie (no expiry): a restart of its browser, so a
    sleep, would log it out. Seen 20/11 on `recherche` (reddit.com, x.com: cookies carried over from Brave). The
    reconciler gives such cookies an expiry (service.keep_session_logins, #45): this is empty a minute after."""
    from .service import _site_cookies, learned_login_cookies, session_only_sites
    return sorted(session_only_sites(_site_cookies(port), learned_login_cookies()))


def in_use(con, p, now: float, held: set[int], viewers: set[int], idle: float) -> str:
    """Why the profile `p` (an identities row) must stay awake, in English for the log; '' when nobody uses it."""
    name = p["name"]
    # its own lock only: a command on one of its copies drives the copy, not this browser (its task's activity counts
    # below, without writing used_at: used_at must keep meaning « this very browser was used », sync_cookies_forward)
    if driven(name, held):
        return "a command is driving it"
    if {p["novnc_port"], media_port(p["novnc_port"])} & viewers:
        return "its screen is open"
    marks = ",".join("?" * len(db.ACTIVE))
    human = ",".join("?" * len(db.NEEDS_HUMAN))
    # a --shared task holds this very browser: while it waits for a human (its page must stay), or runs and was driven
    # within IDLE_STOP (a terminal session gone without closing it must not keep the profile up for ever, as t491/t494
    # would on copies); a task on a copy only while it waits for a human, who may sign in on the profile
    t = con.execute(f"select sum(launch in ('demandee', 'en_cours')) launched, "
                    f"sum(shared = 1 and (status in ({human}) or status = 'en_cours' and updated_at > ?)) shared, "
                    f"sum(shared = 0 and status in ({human})) human, "
                    f"max(updated_at) last, max(launch_at) launch_at from tasks where identity=?",
                    (*db.NEEDS_HUMAN, now - IDLE_STOP, *db.NEEDS_HUMAN, name)).fetchone()
    if t["launched"]:
        return "a launch is requested or running"
    if t["shared"]:
        return "a task runs on its own browser"
    if t["human"]:
        return "a task is waiting for someone"
    last = max(p["used_at"] or 0, p["created_at"] or 0, t["last"] or 0, t["launch_at"] or 0)
    if now - last < idle:
        return f"used {int((now - last) // 60)} min ago"
    return ""


_kept: dict[str, str] = {}   # profile -> why it stays awake although idle, logged once


def sleep_idle(con, now: float | None = None, held: set[int] | None = None, viewers: set[int] | None = None,
               idle: float | None = None) -> dict:
    """One pass of the reconciler (outside its lock, about once a minute). Returns {"asleep": [names], "woken": [names]}.
    - an awake profile (desired running, its browser up) that nobody uses for `idle` seconds (in_use) goes to sleep:
      desired='sleeping', the reconciler stops its container. Never one that holds a login only a session cookie keeps.
      A use seen now (a command's lock, an open screen) counts as its last use, so the delay starts when it ends.
    - a sleeping profile a --shared task needs (a reconnection waiting for a human) is woken.
    A profile the user stopped is never touched. Nothing here reads a browser but session_logins, once a profile is
    about to sleep: refresh_sites, doctor and this pass never count as a use."""
    from .service import EPHEMERAL, wake
    now = time.time() if now is None else now
    idle = sleep_after() if idle is None else idle
    out = {"asleep": [], "woken": []}
    if idle <= 0:
        return out
    fresh_held = locked_inodes if held is None else (lambda: held)        # given by a test: fixed
    fresh_viewers = viewer_ports if viewers is None else (lambda: viewers)
    held, viewers = fresh_held(), fresh_viewers()
    marks = ",".join("?" * len(db.NEEDS_HUMAN))
    for p in con.execute("select * from identities where parent is null and name != ? and desired in ('running', 'sleeping')",
                         (EPHEMERAL,)).fetchall():
        name = p["name"]
        if p["desired"] == "sleeping":
            if con.execute(f"select 1 from tasks where identity=? and shared=1 and status in ({marks})",
                           (name, *db.NEEDS_HUMAN)).fetchone():
                wake(con, name)
                out["woken"].append(name)
            continue
        why = in_use(con, p, now, held, viewers, idle)
        if why in ("a command is driving it", "its screen is open"):   # its last use is now
            con.execute("update identities set used_at=? where name=?", (now, name))
            con.commit()
        if why or p["observed"] != "running":   # starting, in error: the reconciler's business first
            _kept.pop(name, None)
            continue
        try:
            fragile = session_logins(p["cdp_port"])
        except Exception as exc:   # a busy or odd browser: this profile next pass, the others now
            print(f"sleep: {name} not read ({type(exc).__name__}), next pass", flush=True)
            continue
        if fragile:
            note = f"stays awake: its login on {', '.join(fragile)} only holds on a session cookie (it would be lost when stopped)"
            if _kept.get(name) != note:
                print(f"sleep: {name} {note}", flush=True)
                _kept[name] = note
            continue
        # a screen opened or a command started while the browsers were read: read again, right before the write
        if in_use(con, con.execute("select * from identities where name=?", (name,)).fetchone(), now,
                  fresh_held(), fresh_viewers(), idle):
            continue
        # compare-and-set: a wake or a use written since the read above wins (its used_at is newer)
        cur = con.execute("update identities set desired='sleeping' where name=? and parent is null and desired='running' "
                          "and coalesce(used_at, 0) < ?", (name, now - idle))
        con.commit()
        if cur.rowcount:
            _kept.pop(name, None)
            out["asleep"].append(name)
    return out
