"""The only component that touches containers. Loop: compare desired (DB) with observed (engine), converge.

Run once (`admin reconcile`) or as a service (`admin daemon run`, installed as a systemd user unit).
A failure on one profile is recorded on it (`observed=error`, `message`) and never stops the others.
"""
import fcntl
import json
import os
import re
import subprocess
import sys
import threading
import time
from contextlib import contextmanager
from pathlib import Path

FAILS_BEFORE_RECREATE = 4   # consecutive passes (~12 s): a real outage, not a slow start
_fails: dict[str, int] = {}
_served: tuple[float, set[str] | None] = (0.0, None)   # `tailscale serve` ports, read at most once a minute


def _served_ports() -> set[str] | None:
    global _served
    if time.time() - _served[0] > 60:
        from .doctor import served_ports
        try:
            _served = (time.time(), served_ports())
        except Exception:
            _served = (time.time(), None)
    return _served[1]

from . import db, decision, engines, launcher, orphans
from .runtime import (BACKOFFICE_PORT, CODE, DATA, DAEMON_PREFIX, DRIVERS, HOME, PROFILES_DIR, WORKSPACES, engine, exit_tz_state, load_env, refresh_exit_tz, relay_dir,
                      prune_replaced, workspace, main_skills, sync_skills)


def ROOT_FLAG():
    return DATA / "backoffice.enabled"


def reconcile_once() -> None:
    """One pass, serialized: the CLI and the daemon both call this, and two passes at once used to undo each
    other (one restarting a container the other had just stopped)."""
    load_env()
    with _reconcile_lock():
        _reconcile_locked()
    proxy_usage_once()


PROXY_USE_MIN = 10   # minutes between two reads of a proxied worker's relay counter
_use_seen = 0.0


def proxy_usage_once() -> None:
    """What the residential proxy billed, in bytes. The relay inside each proxied worker counts every byte that goes
    through it (the browser has no other path); the reconciler reads that counter and adds the delta to the shared
    DB by day, which is what egress.py's budget, `admin proxy-usage` and `admin doctor` read. A worker that is
    asleep, stopped or not proxied is skipped; nothing is ever asked of the provider for this.
    """
    global _use_seen
    if time.monotonic() - _use_seen < PROXY_USE_MIN * 60:
        return
    _use_seen = time.monotonic()
    try:
        names = subprocess.run([engine(), "ps", "--format", "{{.Names}}"], capture_output=True, text=True, timeout=15).stdout
    except (OSError, subprocess.TimeoutExpired):
        return
    running = {n.strip() for n in names.splitlines() if "worker-" in n}
    if not running:
        return
    con = db.connect()
    try:
        proxied = {r[0] for r in con.execute("select name from identities where proxy != '' and desired != 'deleted'")}
    finally:
        con.close()
    sh = db.shared()
    try:
        day = time.strftime("%Y-%m-%d")
        for container in running:
            worker = container.split("worker-", 1)[1].rsplit("_", 1)[0]
            if worker not in proxied:
                continue
            try:
                out = subprocess.run([engine(), "exec", container, "curl", "-s", "http://127.0.0.1:3128/stats"],
                                     capture_output=True, text=True, timeout=15).stdout
                s = json.loads(out)
            except (OSError, subprocess.TimeoutExpired, ValueError):
                continue   # the relay is not up yet, or curl is not in this image
            total = int(s.get("up", 0)) + int(s.get("down", 0))
            prev = sh.execute("select up, down, since from proxy_usage where worker=?", (worker,)).fetchone()
            delta = max(0, total - ((prev[0] + prev[1]) if prev else 0))
            if prev and total < prev[0] + prev[1]:   # the worker restarted: its counter starts over
                delta = total
            sh.execute("insert or replace into proxy_usage (worker, up, down, since, updated) values (?,?,?,?,?)",
                       (worker, int(s.get("up", 0)), int(s.get("down", 0)), s.get("since", 0), time.time()))
            if delta:
                sh.execute("insert or replace into proxy_usage_day (day, worker, bytes) values (?,?,?)",
                           (day, worker, ((sh.execute("select bytes from proxy_usage_day where day=? and worker=?",
                                                      (day, worker)).fetchone() or [0])[0]) + delta))
            sh.commit()
    finally:
        sh.close()


@contextmanager
def _reconcile_lock():
    """Passes and sweeps one at a time, whoever runs them (the CLI or the daemon)."""
    DATA.mkdir(parents=True, exist_ok=True)
    with open(DATA / "reconcile.lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def _forget(name: str) -> None:
    """A worker is gone: drop what we kept about it, and ask the daemon loop for a sweep (its browser-harness daemon
    goes then). A flag file, because the CLI removes workers too (`task set N termine`)."""
    _fails.pop(name, None)
    SWEEP_FLAG.touch()
    for f in (DATA / "tabs" / f"{name}.json", DATA / "locks" / f"{name}.lock"):
        f.unlink(missing_ok=True)


SWEEP_EVERY = 600   # s; also right after a worker is removed (SWEEP_FLAG)
SWEEP_FLAG = DATA / "sweep.pending"


def sweep_leaks() -> dict:
    """What can outlive a worker, cleaned up. Run by the reconciler every 10 min and after it removes a worker, and
    by `admin reconcile`:
    - the browser-harness daemon of each worker that is gone or stopped, via bin/browser-attach, which shuts it down
      cleanly (so it also closes the tab it opened for itself) and removes its socket, pid and log files;
    - worker containers of THIS project that no profile owns any more;
    - the folder of a task's copy whose task is over (a removal that failed half-way);
    - the folder of a task's copy that never got its worker (a copy interrupted half-way, `tasks.worker` still null:
      #55, #61): `profiles/<profile>-t<N>` with no profile row and no container, its task over or gone, untouched
      for an hour;
    - our small per-worker files (data/tabs, data/locks) of workers that are gone, and the gestures (data/live) an hour old;
    - opencode servers of this instance whose client is gone (launcher.kill_opencode_orphans, #23);
    - the images our rebuilds replaced (`admin build`, `admin serve`), once no container runs them."""
    import shutil
    import subprocess
    out: dict = {}
    with _reconcile_lock():   # containers and folders: never while a pass creates or removes a worker
        con = db.connect()
        try:
            rows = {r["name"]: r["desired"] for r in con.execute("select name, desired from identities")}
            over = f"status in ({','.join('?' * len(db.DONE))})"
            ended = [r[0] for r in con.execute(f"select worker from tasks where worker is not null and {over} "
                                               f"union select spare from tasks where spare != '' and {over}", db.DONE * 2)]
            drv = DRIVERS["compose"]
            alive = {*drv.states(), *drv.terminals()}
            out["folders"] = [w for w in ended if w not in rows and ((PROFILES_DIR / w).is_dir() or relay_dir(w).is_dir())]
            copies = leftover_copies(con, rows, alive, set(out["folders"]))
        finally:
            con.close()
        out["containers"] = sorted(n for n in alive if n not in rows)
        for n in out["containers"]:
            drv.remove(n, purge=False)
        for w in out["folders"]:
            shutil.rmtree(PROFILES_DIR / w, ignore_errors=True)
            shutil.rmtree(relay_dir(w), ignore_errors=True)
        for w in copies:
            shutil.rmtree(PROFILES_DIR / w, ignore_errors=True)
        out["copies"] = [w for w in copies if not (PROFILES_DIR / w).exists()]
        live = {relay_dir(n).name for n in rows}   # relay folders nobody owns (a copy gone without its folder)
        base = relay_dir("x").parent
        out["relay"] = [d.name for d in base.iterdir() if d.is_dir() and d.name not in live] if base.is_dir() else []
        for d in out["relay"]:
            shutil.rmtree(base / d, ignore_errors=True)
        out["opencode"] = launcher.kill_opencode_orphans()   # also once a minute (reap_and_log); here for `admin reconcile`
        out["images"] = prune_replaced()
        out["tokens"] = sweep_tokens()
        out["uploads"] = _sweep_uploads()
        old, out["files"] = time.time() - 3600, []
        for folder, pattern in ((DATA / "tabs", "*.json"), (DATA / "locks", "*.lock")):
            for f in folder.glob(pattern) if folder.is_dir() else []:
                if f.stem not in rows and f.stat().st_mtime < old:
                    f.unlink(missing_ok=True)
                    out["files"].append(f.name)
        for f in (DATA / "live").glob("*.jsonl"):   # the gestures « Watch live » showed: of no use an hour later
            if f.stat().st_mtime < old:
                f.unlink(missing_ok=True)
                out["files"].append(f.name)
    try:
        out["daemons"] = sweep_daemons()
    except Exception as exc:
        out["daemons_error"] = str(exc)[:200]
    return out


# A task's own browsers: `profiles/<profile>-t<N>` and `-t<N>-u` (undercover; `-h`: at home when the first name is taken), N the task's id (service.ensure_worker).
TASK_COPY = re.compile(r"^(?P<profile>.+)-t(?P<task>\d+)(?:-[uh])?$")
COPY_QUIET_S = 3600   # an interrupted copy is only taken for dead once nothing has touched it for this long


def leftover_copies(con, rows: dict, alive: set, taken: set) -> list[str]:
    """Folders of a task's copy that no row and no container owns and that no sweep above already takes (#61). A copy is
    written first and recorded after (`ensure_worker`: copytree, then the identities row, then `tasks.worker`): a copy
    interrupted in between (#55: two first commands at once) leaves its folder, up to ~300 MB, behind a task whose
    `worker` is null, so the sweep of ended workers never sees it, and a task that is over starts no copy again.
    Taken only when ALL hold: the name is `<profile>-t<N>`, no identities row has it (not even one being removed), no
    container has it, its task is over (or gone, then `<profile>` must still be a known profile) and is a task of that
    profile, and the folder has been untouched for an hour (a copy being written is never taken). Any other folder
    without a row is a profile's logins, kept for the user to decide (`admin doctor` says so)."""
    if not PROFILES_DIR.is_dir():
        return []
    quiet = time.time() - COPY_QUIET_S
    found = []
    for d in sorted(PROFILES_DIR.iterdir()):
        m = TASK_COPY.match(d.name)
        if not m or d.is_symlink() or not d.is_dir() or d.name in rows or d.name in alive or d.name in taken:
            continue
        try:
            if d.stat().st_mtime > quiet:
                continue
        except OSError:
            continue
        task = con.execute("select status, identity from tasks where id=?", (int(m["task"]),)).fetchone()
        if task:
            if task["status"] not in db.DONE or task["identity"] != m["profile"]:
                continue
        elif m["profile"] not in rows:
            continue
        found.append(d.name)
    return found


def _running_names() -> list[str]:
    con = db.connect()
    try:
        return [r[0] for r in con.execute("select name from identities where desired='running'")]
    finally:
        con.close()


def _sweep_daemons_run(keep: list[str], dry: bool) -> list[str]:
    import subprocess
    p = subprocess.run([str(CODE / "bin/browser-attach"), "--sweep-daemons", *(["--dry-run"] if dry else []), "--prefix",
                        DAEMON_PREFIX, "--keep", *keep], capture_output=True, text=True, timeout=300)
    return json.loads(p.stdout.strip().splitlines()[-1])["stale_daemons"]


def sweep_daemons() -> list[str]:
    """The browser-harness daemons of workers gone or not running. Looked for outside the lock; when there is one, the
    kill runs under the lock with the list of running workers read again there: a profile woken meanwhile (a command
    on a --shared task) is running again and keeps its fresh daemon, and its command, which waits for the lock to start
    the browser (cli._prepare), only drives it after the sweep. A wedged daemon can take 15 s to stop: the lock is held
    that long only when something is stale."""
    if not _sweep_daemons_run(_running_names(), dry=True):
        return []
    with _reconcile_lock():
        return _sweep_daemons_run(_running_names(), dry=False)


def _sweep_uploads() -> list[str]:
    from . import given
    con = db.connect()
    try:
        return given.sweep(con, DATA)
    finally:
        con.close()


def sweep_tokens() -> list[str]:
    """Take-over links (remote.py) of tasks that are over or gone: a token must not outlive its task (audit D6: five
    tokens of ended tasks were lying in data/handoff). Returns the file names removed."""
    from .remote import TOKENS
    con = db.connect()
    try:
        open_ids = {r[0] for r in con.execute(f"select id from tasks where status in ({','.join('?' * len(db.ACTIVE))})", db.ACTIVE)}
    finally:
        con.close()
    gone = []
    import time
    for f in TOKENS.glob("*.token") if TOKENS.is_dir() else []:
        if not (f.stem.isdigit() and int(f.stem) in open_ids):
            f.replace(f.with_suffix(".ended"))   # its own link still says what became of the task
            gone.append(f.name)
    for f in TOKENS.glob("*.bars") if TOKENS.is_dir() else []:   # the hidden-scrollbar notes of remote.py (#106)
        if not (f.stem.isdigit() and int(f.stem) in open_ids):
            f.unlink(missing_ok=True)
            gone.append(f.name)
    for f in TOKENS.glob("*.ended") if TOKENS.is_dir() else []:
        if time.time() - f.stat().st_mtime > 7 * 86400:
            f.unlink(missing_ok=True)
    return gone


EXPORT_TTL = 15 * 60


def process_exports(con) -> None:
    """Build the archives the back-office asked for (it has no access to the profile folders) into data/exports/.
    Only a stopped profile: a running browser is mid-write. Old archives are removed."""
    import shutil
    import subprocess
    out_dir = DATA / "exports"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_dir.chmod(0o700)
    for r in con.execute("select * from exports where status='pending'").fetchall():
        ident = con.execute("select desired, observed, parent from identities where name=?", (r["name"],)).fetchone()
        src = PROFILES_DIR / r["name"]
        if not ident or ident["parent"] or not src.is_dir():
            status, msg = "error", "profile not found"
        elif ident["desired"] != "stopped" or ident["observed"] != "stopped":
            status, msg = "error", "stop the profile before exporting it"
        else:
            tmp = out_dir / f"{r['token']}.part"
            p = subprocess.run(["tar", "czf", str(tmp), "-C", str(PROFILES_DIR), r["name"]], capture_output=True, text=True)
            if p.returncode:
                tmp.unlink(missing_ok=True)
                status, msg = "error", (p.stderr.strip()[-200:] or "tar failed")
            else:
                tmp.chmod(0o600)
                tmp.rename(out_dir / f"{r['token']}.tar.gz")
                status, msg = "ready", ""
        con.execute("update exports set status=?, message=? where token=?", (status, msg, r["token"]))
        con.commit()
    old = [r["token"] for r in con.execute("select token from exports where created_at < ?", (time.time() - EXPORT_TTL,))]
    for token in old:
        (out_dir / f"{token}.tar.gz").unlink(missing_ok=True)
        (out_dir / f"{token}.part").unlink(missing_ok=True)
        con.execute("delete from exports where token=?", (token,))
    con.commit()
    known = {r["token"] for r in con.execute("select token from exports")}
    for f in out_dir.iterdir():   # orphans (a served archive is deleted by the back-office; a crash may leave one)
        if f.name.split(".")[0] not in known:
            f.unlink(missing_ok=True)


def _rename(con, driver, name: str, new: str) -> None:
    """The folder, the container and every row that names the profile move to the new name together."""
    if con.execute("select 1 from identities where name=?", (new,)).fetchone() or (PROFILES_DIR / new).exists():
        con.execute("update identities set rename_to='', message=? where name=?", (f"\"{new}\" already exists", name))
        con.commit()
        return
    driver.remove(name, purge=False)
    if (PROFILES_DIR / name).exists():
        (PROFILES_DIR / name).rename(PROFILES_DIR / new)
    if (WORKSPACES / name).exists() and not (WORKSPACES / new).exists():
        (WORKSPACES / name).rename(WORKSPACES / new)
    for sql in ("update identities set name=?, rename_to='' where name=?", "update identities set parent=? where parent=?",
                "update tasks set identity=? where identity=?", "update tasks set worker=? where worker=?", "update tasks set spare=? where spare=?",
                "update exports set name=? where name=?", "update logins set identity=? where identity=?", "update schedules set identity=? where identity=?"):
        con.execute(sql, (new, name))
    con.commit()
    from .service import note_renamed
    note_renamed(con, name, new)
    driver.regenerate(con) if hasattr(driver, "regenerate") else None
    _forget(name)


def _reconcile_locked() -> None:
    con = db.connect()
    try:
        process_exports(con)
        states: dict[str, dict[str, str]] = {}
        for name in [r["name"] for r in con.execute("select name from identities order by name")]:
            row = con.execute("select * from identities where name=?", (name,)).fetchone()  # fresh: desired may have changed
            if row is None:
                continue
            driver = DRIVERS[row["driver"]]
            if row["driver"] not in states:
                states[row["driver"]] = driver.states()
            st = states[row["driver"]].get(name, "missing")
            try:
                if row["rename_to"] and row["desired"] == "stopped" and st != "running":
                    _rename(con, driver, name, row["rename_to"])
                    continue
                if row["desired"] == "deleted":
                    driver.remove(name, bool(row["purge"]))
                    con.execute("delete from identities where name=?", (name,))
                    con.execute("delete from logins where identity=?", (name,))
                    driver.regenerate(con) if hasattr(driver, "regenerate") else None
                    _forget(name)
                elif row["desired"] == "running":
                    if st != "running":   # a start or a wake: its idle delay counts from now (orphans.sleep_idle)
                        con.execute("update identities set observed='starting', message='', used_at=? where name=?",
                                    (time.time(), name))
                        con.commit()
                        from .service import ensure_ports
                        moved = ensure_ports(con, name)
                        if moved:   # its container was made with the old ports: recreate it with the new ones
                            print(f"{name}: {moved}", flush=True)
                            driver.remove(name, purge=False)
                        driver.up(con, name)
                        _fails[name] = 0
                        observed, msg = "running", ""
                    elif driver.reachable([row["cdp_port"], row["novnc_port"], row["novnc_port"] + 1000]):
                        _fails[name] = 0
                        observed, msg = "running", ""
                    else:
                        # container up but its ports are dead (e.g. the port forwarder was killed): self-heal
                        _fails[name] = _fails.get(name, 0) + 1
                        observed, msg = "starting", f"ports unreachable ({_fails[name]}/{FAILS_BEFORE_RECREATE})"
                        if _fails[name] >= FAILS_BEFORE_RECREATE:
                            driver.recreate(con, name)
                            _fails[name] = 0
                            observed, msg = "running", ""
                    if observed == "running":   # up, but a dead link from the phone or the laptop is still a bug
                        from .doctor import unexposed_hint
                        msg = unexposed_hint(row["novnc_port"], _served_ports())
                        if row["forget"] != "[]":
                            from .service import sign_out
                            sign_out(con, name, row["cdp_port"])
                    con.execute("update identities set observed=?, message=? where name=?", (observed, msg, name))
                else:  # stopped, or sleeping (idle: orphans.sleep_idle), which the next use wakes (service.wake)
                    # said before the browser stops: a command reading `observed` meanwhile waits for a start
                    # (cli._prepare) instead of driving a browser on its way out
                    observed = "sleeping" if row["desired"] == "sleeping" else "stopped"
                    cur = con.execute("update identities set observed=?, message='' where name=? and desired=?",
                                      (observed, name, row["desired"]))
                    con.commit()
                    if cur.rowcount and st == "running":   # a wake written since the read above wins: no stop
                        driver.stop(name)
            except Exception as exc:  # one broken profile must not block the rest
                con.execute("update identities set observed='error', message=? where name=?", (str(exc)[:300], name))
            con.commit()
    finally:
        con.close()


_backoffice_fails = 0
_backoffice_recreated = 0   # recreations in a row without the back-office ever coming back
RECREATES_BEFORE_ALERT = 3   # the same crash on boot (#165: a missing module) recreated it every 12 s for days, silently


def heal_backoffice() -> None:
    """Keep the back-office reachable (only once `admin serve` has enabled it)."""
    global _backoffice_fails, _backoffice_recreated
    drv = DRIVERS["compose"]
    if not ROOT_FLAG().exists() or drv.reachable([BACKOFFICE_PORT]):
        _backoffice_fails = _backoffice_recreated = 0
        return
    _backoffice_fails += 1
    if _backoffice_fails >= FAILS_BEFORE_RECREATE:
        print(f"back-office unreachable: {drv.heal_backoffice()}", flush=True)
        _backoffice_fails = 0
        _backoffice_recreated += 1
        if _backoffice_recreated == RECREATES_BEFORE_ALERT:   # once per streak
            try:
                from .cli import notify
                notify("Back-office down", f"{HOME.name}: recreated {_backoffice_recreated} times in a row and still "
                       "unreachable (look at its container logs).")
            except Exception as exc:
                print(f"[back-office alert failed: {exc}]", flush=True)


RESTART_FLAG = DATA / "settings.restart"   # .env changed: this process must start again on it, even after a crash below


def apply_settings(con) -> bool:
    """« Réglages » (settings.py): the back-office's wish goes into .env, the page learns what is set (never a value).
    True: .env changed, the caller restarts this process on it. Each step on its own: one failing never loses the
    restart nor blocks the rest of the pass."""
    from . import settings
    from .runtime import ENV_FILE
    try:
        changed = settings.apply_pending(DATA, ENV_FILE)
    except Exception as exc:   # a .env it cannot write: the wish stays, the page says why
        print(f"settings: {exc}", flush=True)
        db.set_meta(con, "settings_applied", {"keys": [], "at": time.time(), "error": f"the .env file could not be written ({type(exc).__name__})"})
        return False
    if changed:
        RESTART_FLAG.touch()
        print(f"settings: {', '.join(sorted(changed))} written to {ENV_FILE}", flush=True)
    try:
        summary = settings.summary(ENV_FILE, HOME / "instance.env")
        if (db.get_meta(con).get("settings") or {}).get("value") != summary:
            db.set_meta(con, "settings", summary)
        if changed:
            db.set_meta(con, "settings_applied", {"keys": sorted(changed), "at": time.time()})
    except Exception as exc:
        print(f"settings: summary: {exc}", flush=True)
    if set(changed) & settings.BACKOFFICE_KEYS:   # compose hands these to the back-office at `up`
        try:
            print(f"back-office: {DRIVERS['compose'].heal_backoffice(force=True)}", flush=True)
        except Exception as exc:
            print(f"back-office: {exc}", flush=True)
    if any(k.startswith("TELEGRAM_") for k in changed) and os.environ.get("TELEGRAM_BOT_TOKEN") and os.environ.get("TELEGRAM_CHAT_ID"):
        try:
            from .cli import notify   # the proof the bot works, asked for by the save itself
            notify("Telegram is set up", f"Notifications from {HOME.name} arrive here.")
        except Exception as exc:
            print(f"settings: telegram: {exc}", flush=True)
    return RESTART_FLAG.exists()


# ---- host facts for the back-office (it runs in a container and cannot see them) ----------------------

def logged_in_sites(port: int) -> list[str]:
    """Sites a running profile holds an unexpired login cookie for (service.is_login_cookie). Only site names leave
    this function."""
    from .service import _site_cookies, cookie_site, is_login_cookie, learned_login_cookies
    cookies, learned = _site_cookies(port), learned_login_cookies()
    now, found = time.time(), set()
    for ck in cookies:
        site = cookie_site(ck)
        if is_login_cookie(site, ck["name"], learned) and (ck.get("session") or ck.get("expires", 0) > now):
            found.add(site)
    return sorted(found)


# (profile, site) -> consecutive reads without its login cookie, for the watched ones (the bell on an account). The
# phone is told at the 2nd miss in a row (~2 min): a cookie being rotated at the instant of one read is no logout.
_missing: dict[tuple[str, str], int] = {}
MISSES_BEFORE_ALERT = 2


def watch_logouts(name: str, before: list[str], now: list[str], watch: list[str]) -> list[str]:
    """The watched sites of a profile to report as logged out after this read: once per logout, never for a site
    that was not logged in when the watching started (or when the reconciler started)."""
    out = []
    for site in watch:
        key = (name, site)
        if site in now:
            _missing.pop(key, None)
        elif site in before or key in _missing:
            _missing[key] = _missing.get(key, 0) + 1
            if _missing[key] == MISSES_BEFORE_ALERT:
                out.append(site)
    return out


def _own_tab(profile: str, target: str, tid: int) -> None:
    """Record a tab as this task's, as bin/browser-attach does (same file, same lock): the phone page shows it, the task's
    end closes it."""
    from .service import TABS_DIR
    TABS_DIR.mkdir(parents=True, exist_ok=True)
    with open(TABS_DIR / ".lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        path = TABS_DIR / f"{profile}.json"
        try:
            owned = json.loads(path.read_text())
        except (OSError, ValueError):
            owned = {}
        owned = owned if isinstance(owned, dict) else dict.fromkeys(owned)
        owned[target] = tid
        path.write_text(json.dumps(owned))


def reconnect_task(con, name: str, site: str, cdp_port: int) -> int | None:
    """A watched login is gone: a task « Se reconnecter à SITE » on the profile's own browser, waiting for a human
    login on a tab opened on the site. Its notification is a hand-off's (cli._notify_status): « Reprendre la main »
    on the phone (remote.py) and « Ignorer ». refresh_sites ends it when the login is back. None if one is open."""
    from . import service
    from .cdp import CDP
    if open_reconnect(con, name, site):
        return None
    tid = service.add_task(con, name, f"Log back in to {site}", sites=[site], shared=True, created_by="watch")
    db.add_event(con, tid, "watch", site)
    url = f"https://{site}/"
    c = CDP(cdp_port)
    try:
        target = c.call("Target.createTarget", url=url)["targetId"]
    finally:
        c.close()
    _own_tab(name, target, tid)
    detail = f"on {url} (the profile's {site} session is gone)"   # the address must end at a space: human.step_site reads it
    con.execute("update tasks set status='login', detail=?, updated_at=? where id=?", (detail, time.time(), tid))
    db.add_event(con, tid, "status", f"login {detail}")
    con.commit()
    from .cli import _notify_status
    _notify_status(con, tid, "login", detail)
    return tid


def open_reconnect(con, name: str, site: str):
    """The reconnect task of this profile and site still open (not ended), if any."""
    done = ",".join("?" * len(db.DONE))
    return con.execute(f"select t.* from tasks t join events e on e.task_id=t.id and e.kind='watch' and e.message=? "
                       f"where t.identity=? and t.status not in ({done}) and coalesce(t.wish, '') = '' order by t.id desc limit 1",
                       (site, name, *db.DONE)).fetchone()


RECONNECT_GRACE_S = 300   # after « C'est fait » or « Ignorer » without the login seen: the task is closed after this


_cookie_first: dict[int, bool] = {}   # reconnect task -> its login cookie was there before the human did anything


def note_login_cookie(port: int, tid: int, url: str) -> None:
    """The take-over page opens a login on a browser that just started: is its cookie there already? Read now, not at the
    next minute: the human may have signed in by then. Never raises."""
    if tid in _cookie_first:
        return
    from .service import site_of
    try:
        _cookie_first[tid] = site_of(url) in logged_in_sites(port)
    except Exception as exc:
        print(f"login cookie not read for task {tid}: {type(exc).__name__}", flush=True)


def close_reconnects(con, name: str, now_sites: list[str], before: tuple[list[str], float] = ([], float("inf"))) -> None:
    """End the reconnect tasks of a profile: termine once the login is back; annulee when the human said done or
    ignored (status en_cours) and the login is still missing after RECONNECT_GRACE_S. `before`: the sites of the previous
    read and its time. A cookie that was there from the start proves nothing (the site may have ended the session): the
    task then waits for the human's « Done » instead of closing the page under their hands (#2460)."""
    from . import service
    done = ",".join("?" * len(db.DONE))
    for t in con.execute(f"select t.id, t.status, t.created_at, t.updated_at, e.message site from tasks t join events e "
                         f"on e.task_id=t.id and e.kind='watch' where t.identity=? and t.status not in ({done}) "
                         "and coalesce(t.wish, '') = ''",
                         (name, *db.DONE)).fetchall():
        present = t["site"] in now_sites
        if t["id"] not in _cookie_first:   # a profile that just woke up: its last read may be days old, it says nothing
            missed = before[1] >= t["created_at"] - 180 and t["site"] not in before[0]
            _cookie_first[t["id"]] = present and not missed
        elif not present:
            _cookie_first[t["id"]] = False
        if present and t["status"] == "login" and _cookie_first[t["id"]]:
            continue
        if present:
            status, why = "termine", f"{t['site']} session is back"
        elif t["status"] == "en_cours" and time.time() - t["updated_at"] > RECONNECT_GRACE_S:
            status, why = "annulee", f"{t['site']} session is still missing"
        else:
            continue
        _cookie_first.pop(t["id"], None)
        con.execute("update tasks set status=?, detail=?, result=?, updated_at=? where id=?",
                    (status, why, why, time.time(), t["id"]))
        db.add_event(con, t["id"], "status", f"{status} {why}")
        con.commit()
        try:
            service.close_task_tabs(con, t["id"])
        except Exception:
            pass


def refresh_sites() -> None:
    from . import service
    con = db.connect()
    try:
        for r in con.execute("select name, cdp_port, sites, sites_at, watch from identities "
                             "where parent is null and observed='running'").fetchall():
            try:
                now = logged_in_sites(r["cdp_port"])
            except Exception:
                continue   # a busy or starting browser: keep the last known list
            con.execute("update identities set sites=?, sites_at=? where name=?", (json.dumps(now), time.time(), r["name"]))
            service.note_signed(con, r["name"], [*now, *service.visited_unknown(con, r["name"], r["cdp_port"])])
            con.commit()
            try:   # a login a session cookie holds survives the browser's restart (a recreation, a sleep): #45, #66
                kept = service.keep_session_logins(r["cdp_port"])
                if kept:
                    print(f"keep: {r['name']}: login(s) held by a session cookie written to disk ({', '.join(kept)})", flush=True)
            except Exception as exc:   # a busy browser: the next minute
                print(f"keep: {r['name']} not done ({type(exc).__name__}: {str(exc)[:100]})", flush=True)
            for site in watch_logouts(r["name"], json.loads(r["sites"] or "[]"), now, json.loads(r["watch"] or "[]")):
                print(f"logout: {r['name']} lost {site}", flush=True)
                try:
                    reconnect_task(con, r["name"], site, r["cdp_port"])
                except Exception as exc:   # a browser or the phone unreachable never stops the reconciler
                    print(f"reconnect task failed: {exc}", flush=True)
            close_reconnects(con, r["name"], now, (json.loads(r["sites"] or "[]"), r["sites_at"] or 0))
        con.commit()
    finally:
        con.close()


def public_ip() -> str:
    import urllib.request
    return urllib.request.urlopen("https://api.ipify.org", timeout=6).read().decode().strip()


def doctor_summary() -> dict:
    """Run `admin doctor` quietly and keep what is not OK."""
    import contextlib, io
    from . import doctor
    doctor.RESULTS.clear()
    with contextlib.redirect_stdout(io.StringIO()):
        doctor.main()
    bad = [{"level": l, "what": w, "hint": h} for l, w, h in doctor.RESULTS if l != "OK"]
    return {"checks": len(doctor.RESULTS), "fail": sum(b["level"] == "FAIL" for b in bad),
            "warn": sum(b["level"] == "WARN" for b in bad), "items": bad}


def _slow_facts() -> None:
    con = db.connect()
    try:
        from . import remote
        remote.check_base()   # does the back-office's own address lead to the take-over page (/h)? the links follow
        for key, fn in (("public_ip", public_ip), ("exit_tz", refresh_exit_tz), ("doctor", doctor_summary)):
            try:
                db.set_meta(con, key, fn())
            except Exception as exc:
                print(f"{key}: {exc}", flush=True)
    finally:
        con.close()


def publish_harness_catalogs(con) -> None:
    """The opencode model catalogs the back-office container cannot fetch itself: `opencode models`
    needs the host binary and its stored login. Throttled by each meta row's age (the refreshers
    cache on top): a pass only republishes a stale catalog, and the terminal keeps no extra log."""
    import time
    here = launcher.installed_harnesses()
    published = (db.get_meta(con).get("harnesses") or {}).get("value") or []
    moved = {h.get("id") for h in published if h.get("id") in here and h.get("installed") != here[h["id"]]}   # installed or removed since
    for meta_key, ttl, fetch in (("openrouter_models", launcher.OPENROUTER_TTL, launcher.openrouter_models),
                                 ("opencode_models", launcher.OPENCODE_TTL, launcher.opencode_models),
                                 ("harnesses", launcher.OPENCODE_TTL, launcher.harness_catalog)):
        row = (db.get_meta(con).get(meta_key) or {})
        fresh = row and time.time() - (row.get("updated") or 0) < ttl
        if fresh and not (moved and (meta_key == "harnesses" or meta_key == "opencode_models" and "opencode" in moved)):
            continue
        try:
            models = fetch(refresh=True)
        except Exception as exc:
            print(f"{meta_key}: {exc}", flush=True)
            models = None
        # every attempt re-arms the TTL, the same catalog or a failed read included: once `updated` was only
        # written on a change, an unchanged catalog was read again on every pass (an `opencode models` every
        # few seconds, each leaving a server behind: #23); a failed read keeps the last catalog
        db.set_meta(con, meta_key, models or row.get("value") or {})


def workspaces(con) -> None:
    """Every profile has its Claude space, and the back-office (a container) learns where this instance lives on the
    host: the commands it shows (`cd <space> && claude`, `claude --resume`) are typed on the host."""
    from .service import EPHEMERAL   # the throwaway profile: nothing to set up there
    skills = main_skills()
    if (db.get_meta(con).get("main_skills") or {}).get("value") != skills:
        db.set_meta(con, "main_skills", skills)
    # the offered engines too: the back-office container cannot see llama-swap (no LOCAL_MODEL_URL, no route),
    # so the host publishes what `engines()` (live processes, real names) offers and the container shows that.
    try:
        offered = launcher.engines()
    except Exception as exc:
        print(f"engines: {exc}", flush=True)
        offered = None
    if offered is not None and (db.get_meta(con).get("engines") or {}).get("value") != offered:
        db.set_meta(con, "engines", offered)
    publish_harness_catalogs(con)
    # nor config.toml: the host says what the default « Who picks the clicks » asks
    asked = decision.default_label()
    if (db.get_meta(con).get("decision_default") or {}).get("value") != asked:
        db.set_meta(con, "decision_default", asked)
    try:
        cfg_sum = engines.summary()
        if (db.get_meta(con).get("config") or {}).get("value") != cfg_sum:
            db.set_meta(con, "config", cfg_sum)
    except Exception as exc:
        print(f"config summary: {exc}", flush=True)
    try:   # how the person's own AI starts `admin mcp`: paths of the host
        from .mcp_clients import ways
        if (db.get_meta(con).get("mcp_ways") or {}).get("value") != (shown := ways()):
            db.set_meta(con, "mcp_ways", shown)
    except Exception as exc:
        print(f"mcp: {exc}", flush=True)
    for name, wanted in con.execute("select name, skills from identities where parent is null and name != ?", (EPHEMERAL,)).fetchall():
        workspace(name)
        try:
            sync_skills(name, json.loads(wanted or "[]"))
        except (OSError, ValueError) as exc:
            print(f"skills of {name}: {exc}", flush=True)
    if (db.get_meta(con).get("host_home") or {}).get("value") != str(HOME):
        db.set_meta(con, "host_home", str(HOME))


def reap_and_log() -> None:
    """What should not stay on (#23, #29): opencode servers whose client is gone, and the copies of tasks nobody
    drives any more (orphans.py). Outside the pass's lock: ending a task runs a pass (cli.set_status)."""
    try:
        killed = launcher.kill_opencode_orphans()
        if killed:
            print(f"reaper: {len(killed)} orphan opencode server(s) stopped: {killed}", flush=True)
    except Exception as exc:
        print(f"reaper (opencode): {exc}", flush=True)
    try:
        con = db.connect()
        try:
            try:   # the container states of this instance's copies (#139): engine unreadable -> the check is left alone
                # (states() answers {} both when nothing runs and when the engine is down: probe it first)
                states = DRIVERS["compose"].states() if subprocess.run([engine(), "version"], capture_output=True).returncode == 0 else None
            except Exception as exc:
                print(f"reaper: container states unreadable ({type(exc).__name__}), the gone-copy check waits", flush=True)
                states = None
            done = {k: v for k, v in orphans.reap(con, states=states).items() if v}
        finally:
            con.close()
        if done:
            print(f"reaper: {done}", flush=True)
            SWEEP_FLAG.touch()   # their folders, daemons and small files go with the next sweep
    except Exception as exc:
        print(f"reaper: {exc}", flush=True)
    try:   # the profiles nobody uses go to sleep (their containers stop at the next pass); apart: one never blocks the other
        con = db.connect()
        try:
            slept = {k: v for k, v in orphans.sleep_idle(con).items() if v}
        finally:
            con.close()
        if slept:
            print(f"sleep: {slept}", flush=True)
    except Exception as exc:
        print(f"sleep: {exc}", flush=True)


def _sweep_and_log() -> None:
    try:
        found = {k: v for k, v in sweep_leaks().items() if v}
        if found:
            print(f"sweep: {found}", flush=True)
    except Exception as exc:
        print(f"sweep: {exc}", flush=True)


RESTART_WAIT_S = 1800   # new code waits at most this long for a take-over in use to end (#95)


def taking_over() -> list[int]:
    """The tasks a human holds on the take-over page right now (their idle sessions are swept first), [] if the page is not served."""
    try:
        from . import remote
        remote.sweep()
        return remote.busy()
    except Exception:
        return []


def code_stamp() -> float:
    """The newest change to the engine's Python code: a running reconciler compares it with the one it started on."""
    pkg = Path(__file__).resolve().parent
    return max(f.stat().st_mtime for f in pkg.glob("*.py"))


def _wishes_mark(con) -> tuple:
    """What the back-office or Telegram asked and the host has not taken yet (launch, stop, delete, close, « Réglages »,
    a task said in plain words)."""
    from .settings import wish_path
    return (*con.execute("select (select count(*) from tasks where launch='demandee'), (select max(launch_at) from tasks), "
                         "(select count(*) from tasks where wish != ''), (select count(*) from tasks where signing in ('sign','retype')), (select count(*) from asks where status='demandee')").fetchone(),
            wish_path(DATA).exists(), engines.wish_path(DATA).exists())


def _nap(interval: float) -> None:
    """Sleep until the next pass, but wake as soon as a new wish lands: « Envoyer » or « Lancer » started Claude up to
    3.4 s later (one pass is ~0.4 s + the sleep). A wish still waiting (its profile busy) does not wake it again."""
    end = time.monotonic() + interval
    try:
        con = db.connect(readonly=True)
    except Exception:
        time.sleep(interval)
        return
    try:
        first = _wishes_mark(con)
        while time.monotonic() < end:
            time.sleep(0.25)
            if _wishes_mark(con) != first:
                return
    except Exception:   # a busy DB: the rest of the plain sleep
        time.sleep(max(0.0, end - time.monotonic()))
    finally:
        con.close()


def _reload() -> None:
    """Start again on the new code inside this same process (exec, not exit).

    systemd counts every start of the unit (55-boucle.conf: 15 starts in 10 min), and an editing session reloads the
    reconciler every 20 s: on 01/12/2026 the burst was hit, the unit stayed failed for 22 h, no profile woke up.
    An exec keeps the unit running, so only a real crash counts against the limit and notify-failure still fires."""
    try:
        os.execv(sys.executable, [sys.executable, *sys.argv])
    except OSError:   # exec refused (the interpreter is gone, argv too long): systemd restarts as before
        sys.exit(0)


def downloads(con) -> None:
    """A file a person saves on the take-over page shows in the conversation while they are still there. The AI's own runs look
    for theirs themselves (cli.downloaded), and are told the names."""
    from .cli import downloaded
    for r in con.execute(f"select id from tasks where status in ({','.join('?' * len(db.NEEDS_HUMAN))}) and shared=0 and worker!=''",
                         db.NEEDS_HUMAN).fetchall():
        downloaded(con, r["id"], finish=0)   # every pass: one under way is for the next


def run_forever(interval: float = 3.0) -> None:
    print(f"reconciler running (every {interval:g}s)", flush=True)
    try:   # the phone take-over page of blocked tasks (remote.py): host side, it reaches the workers' CDP
        from . import remote
        print(f"take-over page on 127.0.0.1:{remote.serve()}", flush=True)
    except OSError as exc:
        print(f"take-over page not started: {exc}", flush=True)
    try:   # the agent a task runs on when nobody named one: there before the first request
        from . import service
        con = db.connect()
        try:
            service.ensure_default(con)
        finally:
            con.close()
    except Exception as exc:
        print(f"default agent not made: {exc}", flush=True)
    from . import telegram   # the phone menu and « Ignorer » (telegram.py): its own thread, a tap is answered at once
    telegram.start()
    last_sites = last_slow = last_sweep = last_reap = 0.0
    slow = sweeper = None
    started_on, code_seen = code_stamp(), None
    if not exit_tz_state():   # a fresh machine: the exit zone is known before the first worker is created, not 5 min on
        threading.Thread(target=refresh_exit_tz, daemon=True).start()
    while True:
        # Code changed under it (a pull, an edit): stop before acting with the old code, reload in place (_reload:
        # systemd's start limit is for crashes, not for a session that edits the engine). KillMode=process keeps the
        # workers. 2026-10-08: an old reconciler rewrote the compose
        # file without the proxy settings it did not know and recreated a proxied worker on this machine's IP.
        # A human taking over a task (remote.py) is not cut: the restart waits until no take-over is in use (RESTART_WAIT_S at most),
        # and meanwhile this loop acts on nothing with the old code; the take-over page and Telegram run in their own threads (#95).
        try:
            if code_stamp() != started_on:
                held = taking_over()
                if held and time.monotonic() - (code_seen or time.monotonic()) < RESTART_WAIT_S:
                    if code_seen is None:
                        code_seen = time.monotonic()
                        print(f"engine code changed: restarting once the take-over of task {', '.join(map(str, held))} is over", flush=True)
                    time.sleep(interval)
                    continue
                print("engine code changed: reloading on the new code", flush=True)
                _reload()
        except OSError:
            pass
        try:
            reconcile_once()
            heal_backoffice()
            con = db.connect()
            try:
                db.set_meta(con, "reconciler_beat", time.time())
                db.set_meta(con, "reconciler_code", started_on)   # the stamp of the code this process actually runs (doctor.py)
                # every pass probes the connection (net.py, cached 5 s): the outages are recorded for the launcher
                # and for the commands (net.cut_during); meta.net_down_since says whether one lasts now
                from . import net
                net.online()
                db.set_meta(con, "net_down_since", net.state()["down_since"] or 0)
                workspaces(con)
                service.ensure_default(con)   # someone's own agent of that name may have been renamed or deleted
                downloads(con)
            finally:
                con.close()
        except Exception as exc:
            print(f"reconcile error: {exc}", flush=True)
        try:   # « Réglages »: apart, so a failing pass above never holds a saved setting back, nor the reverse
            con = db.connect()
            try:
                restart = apply_settings(con)
                if engines.apply_pending(DATA):
                    db.set_meta(con, "config", engines.summary())
                    db.set_meta(con, "decision_default", decision.default_label())
                    try:
                        db.set_meta(con, "engines", launcher.engines())
                    except Exception:
                        pass
            finally:
                con.close()
        except Exception as exc:
            restart = False
            print(f"settings error: {exc}", flush=True)
        if restart:   # the Telegram bot and every cached value: start again on the new .env (systemd)
            RESTART_FLAG.unlink(missing_ok=True)
            print("settings changed: reloading on the new values", flush=True)
            _reload()
        try:
            now = time.monotonic()
            if now - last_sites > 60:
                last_sites = now
                refresh_sites()
            # doctor and the IP lookup are slow (engine calls, network): in the background, every 5 min
            if now - last_slow > 300 and not (slow and slow.is_alive()):
                last_slow = now
                slow = threading.Thread(target=_slow_facts, daemon=True)
                slow.start()
            if (SWEEP_FLAG.exists() or now - last_sweep > SWEEP_EVERY) and not (sweeper and sweeper.is_alive()):
                last_sweep = now
                SWEEP_FLAG.unlink(missing_ok=True)
                sweeper = threading.Thread(target=_sweep_and_log, daemon=True)
                sweeper.start()
        except Exception as exc:
            print(f"reconcile error: {exc}", flush=True)
        try:   # "Lancer avec Claude" from the back-office: a failing pass above never holds it back, nor the reverse
            con = db.connect()
            try:
                try:
                    from . import remote
                    remote.sweep()   # a task no longer waiting, or a page left alone: its tab gets its desktop size back
                except Exception as exc:
                    print(f"take-over page: {exc}", flush=True)
                for done in launcher.wishes(con):   # « Arrêter » / « Supprimer » before anything starts
                    print(done, flush=True)
                from . import signing
                for tid in signing.tick(con):   # what the human signed: one click each, in its own process
                    print(f"pressing the button signed on task {tid}", flush=True)
                from . import schedule
                for tid in schedule.tick(con):   # due schedules become tasks (and launch wishes) before the launcher looks
                    print(f"scheduled task {tid} created", flush=True)
                from . import orchestrator   # a task said in plain words: read in a thread, created by the human's tap
                for aid in orchestrator.tick(con):
                    print(f"reading ask {aid}", flush=True)
                for tid in launcher.tick(con):
                    print(f"claude started on task {tid}", flush=True)
            finally:
                con.close()
        except Exception as exc:
            print(f"launcher error: {exc}", flush=True)
        if time.monotonic() - last_reap > orphans.EVERY:   # at start, then about once a minute
            last_reap = time.monotonic()
            reap_and_log()
        _nap(interval)
