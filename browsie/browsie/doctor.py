"""`admin doctor`: audit the whole system in one go (secrets, services, workers, network, host).

Each check prints OK / WARN / FAIL with what to do, in English: the back-office shows the lines that are not OK
(reconciler.doctor_summary). It changes nothing and never prints a secret. Exit code 1 if anything FAILs.
"""
import base64
import contextlib
import json
import os
import pwd
import re
import shutil
import socket
import sqlite3
import stat
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

from . import db
from .orphans import STALE_END, STATUS_EN   # not `orphans`: check_leaks has a local of that name
from .runtime import (label_format, BACKOFFICE_PORT, CODE, DAEMON_PREFIX, DRIVERS, ENV_FILE, HOME, INSTANCE, MAIN, PROFILES_DIR,
                      PROJECT, RECONCILER_UNIT, REMOTE_PORT, SHARED, compose_cmd, engine, load_env, project_filter)

RESULTS: list[tuple[str, str, str]] = []


def rec(level: str, what: str, hint: str = "") -> None:
    if hint and shutil.which("docker") and not shutil.which("podman"):
        hint = hint.replace("podman ", "docker ")
    RESULTS.append((level, what, hint))
    mark = {"OK": "\033[32m ok \033[0m", "WARN": "\033[33mwarn\033[0m", "FAIL": "\033[31mFAIL\033[0m"}[level]
    print(f"[{mark}] {what}" + (f"\n         -> {hint}" if hint and level != "OK" else ""))


def sh(*cmd: str) -> str:
    return subprocess.run(list(cmd), capture_output=True, text=True).stdout.strip()


def _s(n: int) -> str:
    return "" if n == 1 else "s"


def _auth_off() -> bool:
    return os.environ.get("BACKOFFICE_AUTH", "").strip().lower() in ("off", "none", "0", "false", "no")


def check_secrets() -> None:
    env = ENV_FILE
    if not env.exists():
        return rec("FAIL", f"secrets file missing: {env}", f"cp .env.example {env} && chmod 600 {env}")
    mode = stat.S_IMODE(env.stat().st_mode)
    rec("OK" if mode & 0o077 == 0 else "FAIL", f"secrets file permissions: {oct(mode)}", f"chmod 600 {env}")
    load_env()
    if _auth_off():
        rec("OK", "back-office without password (BACKOFFICE_AUTH=off): keep it on a private network only", "")
    else:
        rec("OK" if os.environ.get("BACKOFFICE_PASSWORD") else "FAIL", "BACKOFFICE_PASSWORD is set",
            f"add it to {env}: the back-office needs it to create browsers")
    tg = os.environ.get("TELEGRAM_BOT_TOKEN") and os.environ.get("TELEGRAM_CHAT_ID")
    rec("OK" if tg or os.environ.get("NTFY_URL") else "WARN",
        f"phone notifications: {'Telegram' if tg else 'ntfy' if os.environ.get('NTFY_URL') else 'none'}",
        "add TELEGRAM_BOT_TOKEN + TELEGRAM_CHAT_ID (or NTFY_URL) to .env: without them a captcha waits and you never know")
    if tg or os.environ.get("NTFY_URL"):
        base = os.environ.get("PUBLIC_BASE", "127.0.0.1")
        from .telegram import link_ok
        if "127.0.0.1" in base:
            rec("WARN", "notification links open from the phone (PUBLIC_BASE)",
                "set PUBLIC_BASE to this machine's tailnet name and NEKO_NAT1TO1 to its tailnet IP (docs/deploy.md)")
        else:
            rec("OK" if link_ok(base) or not tg else "FAIL", f"Telegram accepts the PUBLIC_BASE links ({base})",
                "a name without a dot (http://machine) is refused: every notification and the menu fail; "
                "use the full name, e.g. http://machine.tailnet.ts.net (Settings)")
    key = os.environ.get("TYPESAFE_API_KEY")
    rc = Path.home() / ".bashrc"
    if not key and rc.exists():
        key = re.search(r"^\s*export\s+TYPESAFE_API_KEY=", rc.read_text(), re.M)
    from .engines import use
    click = use("click")
    if key or click == "jev":
        rec("OK" if key else "FAIL", "TYPESAFE_API_KEY available to jev", "export TYPESAFE_API_KEY=… in ~/.bashrc")
    else:
        rec("OK", f"clicks: picked by {click}" if click else "clicks: picked by the AI that does the task (no click model chosen)")
    pw = os.environ.get("VNC_PASSWORD")
    from .runtime import bypass_enabled
    rec("OK", "new tasks: " + ("finish without asking, the agent makes the final clicks itself (BYPASS_APPROVALS=1)" if bypass_enabled()
                               else "the final click stays with you"))
    rec("OK", "browser screens (Neko): " + ("your own password, asked by each one" if pw else "one random password each"))
    # the autopilot (admin run): config only, never a live call (doctor runs every 5 min inside the reconciler)
    from .brain import NO_ENGINE, OWN, api_key, parse_specs
    specs = []
    try:
        specs = parse_specs()
        rec("OK", "autopilot models: " + ", ".join(s.label for s in specs))
    except ValueError as exc:
        level = "WARN" if NO_ENGINE in str(exc) else "FAIL"
        rec(level, f"autopilot engine: {exc}", "docs/engines.md; `admin jev`, `admin read` and « Run with » work without it")
    if any(s.provider not in OWN for s in specs):
        rec("OK" if api_key() else "WARN", "OPENROUTER_API_KEY available (admin run)",
            "export OPENROUTER_API_KEY=… in ~/.bashrc or in .env: without it `admin run` is unavailable (admin jev/read still work)")
    check_engines()
    check_uses()


def check_engines() -> None:
    from . import engines
    try:
        cfg = engines.load()
    except ValueError as exc:
        return rec("FAIL", str(exc), "fix the file (docs/engines.md)")
    tables = {**(cfg.get("engines") or {}), **({"engine": cfg["engine"]} if cfg.get("engine") else {})}
    for name, e in tables.items():
        why = engines.problem(e) if isinstance(e, dict) else "not a table"
        if why:
            rec("FAIL", f"engine {name}: {why}", str(engines.config_path()))


def check_uses() -> None:
    """Which model each use would ask; a use with nothing configured says what to set."""
    from . import engines
    for name in engines.USES:
        now = engines.resolved(name)
        rec("OK" if now else "WARN", f"model for {name}: {now or 'none'}", "" if now else engines.missing(name))


# Data folders the engine wrote under a former name (#105): a process started before a rename (a long `admin run`) recreates
# one with its own copy of the machine-wide pauses and pacing, which nothing reads any more.
LEGACY_DATA = ("jevadmin", "browser-agents")


def legacy_data(base: Path) -> list[Path]:
    return [base / n for n in LEGACY_DATA if (base / n).exists()]


def check_instance() -> None:
    rec("OK", f"instance {INSTANCE}: folder {HOME}" + ("" if MAIN else f", engine {CODE}")
        + f", back-office :{BACKOFFICE_PORT}, background service {RECONCILER_UNIT}")
    rec("OK", f"site pauses and pacing, shared by every instance (one IP): {SHARED / 'shared.db'}")
    old = legacy_data(SHARED.parent)
    if old:
        rec("WARN", f"data folder of the engine's former name: {', '.join(str(p) for p in old)}",
            "a process started before the rename still writes there: find it (fuser -v FOLDER/shared.db), let it end, merge its "
            f"shared.db into {SHARED / 'shared.db'} (insert or ignore, the larger last_at) and remove the folder (#105)")
    others = sorted({l for l in ("" if foreign_home() else sh(engine(), "ps", "-a", "--format", label_format("com.docker.compose.project"))).split()
                     if l and l != PROJECT})
    if others:
        rec("OK", f"other compose projects on this engine (never touched): {', '.join(others)}")


def check_host() -> None:
    rec("OK" if shutil.which("uv") else "FAIL", "uv installed", "https://docs.astral.sh/uv/ (curl -LsSf https://astral.sh/uv/install.sh | sh)")
    try:
        compose_cmd()
        rec("OK", f"container engine: {engine()} + compose")
    except SystemExit as e:
        rec("FAIL", str(e))
    linger = sh("loginctl", "show-user", os.environ.get("USER", ""), "-p", "Linger")
    rec("OK" if "yes" in linger else "FAIL", "linger on (services survive logout and reboot)", "loginctl enable-linger $USER")
    unit = sh("systemctl", "--user", "is-active", RECONCILER_UNIT)
    rec("OK" if unit == "active" else "FAIL", f"background service: {unit or 'unknown'}", f"bin/admin daemon install (or systemctl --user restart {RECONCILER_UNIT})")
    props = sh("systemctl", "--user", "show", RECONCILER_UNIT, "-p", "KillMode")
    rec("OK" if "process" in props else "FAIL", f"background service: {props}",
        "old unit: `bin/admin daemon install` (otherwise a restart kills the workers' port forwards)")
    started = sh("systemctl", "--user", "show", RECONCILER_UNIT, "-p", "ActiveEnterTimestampMonotonic")
    try:
        import time
        from datetime import datetime
        newest = max(f.stat().st_mtime for f in (CODE / "browsie" / "browsie").glob("*.py"))
        # the reconciler writes the stamp of the code it holds on every pass: an edit reloads it in place (exec), so the
        # unit's start time no longer says what code is in memory. A DB the reconciler never wrote to falls back on systemd.
        stamp = (db.get_meta(db.connect(readonly=True)).get("reconciler_code") or {}).get("value")
        if stamp is None:
            ts = sh("systemctl", "--user", "show", RECONCILER_UNIT, "-p", "ActiveEnterTimestamp").split("=", 1)[1]
            stamp = datetime.strptime(ts.rsplit(" ", 1)[0].split(" ", 1)[1], "%Y-%m-%d %H:%M:%S").timestamp()
        # +1 s: the stamps are second-granular and a reload lands in the same second
        rec("OK" if newest <= stamp + 1 else "WARN", "the background service runs the current code",
            f"the code changed since it started: systemctl --user restart {RECONCILER_UNIT} (workers survive)")
    except Exception:
        pass
    if shutil.which("podman"):
        pr = sh("systemctl", "--user", "is-enabled", "podman-restart.service")
        rec("OK" if pr == "enabled" else "WARN", f"podman-restart.service: {pr or 'absent'}",
            "systemctl --user enable podman-restart.service (restarts the back-office after a reboot)")
    ac = sh("gsettings", "get", "org.gnome.settings-daemon.plugins.power", "sleep-inactive-ac-type")
    if ac:
        rec("OK" if "nothing" in ac else "WARN", f"suspend on AC power: {ac}", "Settings > Power: never suspend, or the workers stop")
    free = shutil.disk_usage(HOME).free / 2**30
    rec("OK" if free > 5 else "WARN", f"{free:.0f} GB free on the disk", "free some space: podman system prune, old profiles/ folders")
    route = sh("ip", "route", "get", "1.1.1.1")
    m = re.search(r"dev (\S+)", route)
    dev = m.group(1) if m else "?"
    tether = dev.startswith(("usb", "wwan", "ppp", "rndis")) or dev.startswith("enx")
    rec("WARN" if tether else "OK", f"internet goes out through {dev}" + (" (looks like mobile tethering)" if tether else ""),
        "a mobile or shared IP is badly seen by sites and drops: use a wired residential line for real accounts")


def check_backoffice() -> None:
    running = sh(engine(), "ps", *project_filter("backoffice"), "--format", "{{.Status}}")
    if not running:
        return rec("WARN", "back-office container not running", "bin/admin serve")
    pw = os.environ.get("BACKOFFICE_PASSWORD", "")
    req = urllib.request.Request(f"http://127.0.0.1:{BACKOFFICE_PORT}/api/profiles",
                                 headers={"Authorization": "Basic " + base64.b64encode(f"x:{pw}".encode()).decode()})
    try:
        code = urllib.request.urlopen(req, timeout=5).status
    except Exception as exc:
        code = getattr(exc, "code", str(exc))
    rec("OK" if code == 200 else "FAIL", f"back-office answers on :{BACKOFFICE_PORT} (HTTP {code})",
        f"password changed in .env? recreate it: podman rm -f {PROJECT}_backoffice_1 && bin/admin serve")
    if not _auth_off() and os.environ.get("BACKOFFICE_PASSWORD") in (None, "", "change-me"):
        rec("FAIL", "back-office password is empty or the default", f"set a real BACKOFFICE_PASSWORD in {ENV_FILE}, then bin/admin serve")


def check_profiles() -> None:
    con = db.connect()
    states = DRIVERS["compose"].states()
    rows = con.execute("select * from identities order by name").fetchall()
    if not rows:
        return rec("OK", "no profile yet")
    for r in rows:
        n = r["name"]
        st = states.get(n, "missing")
        want = "running" if r["desired"] == "running" else "stopped"
        if r["observed"] == "error":
            rec("FAIL", f"profile {n}: error: {r['message']}", f"bin/admin profile stop {n} && bin/admin profile start {n}, then read its logs (podman logs)")
        elif want == "running" and st != "running":
            rec("WARN", f"profile {n}: should be running, the container is {st}", "the background service will start it; otherwise `bin/admin reconcile`")
        elif want == "running":
            for label, port in (("Neko", r["novnc_port"]), ("WebRTC", r["novnc_port"] + 1000), ("CDP", r["cdp_port"])):
                try:
                    socket.create_connection(("127.0.0.1", port), timeout=2).close()
                    rec("OK", f"profile {n}: {label} port {port} reachable")
                except OSError:
                    rec("FAIL", f"profile {n}: {label} port {port} NOT reachable (container up)",
                        f"dead port forward: the background service recreates it in ~12 s, otherwise podman rm -f {n}")
        elif r["desired"] == "sleeping":
            rec("OK", f"profile {n}: asleep (nobody uses it; it wakes up on next use)")
        else:
            rec("OK", f"profile {n}: stopped, as wanted")
        folder = PROFILES_DIR / n
        if folder.exists():
            if folder.stat().st_uid != os.getuid():
                rec("FAIL", f"profile {n}: folder owned by uid {folder.stat().st_uid}", f"sudo chown -R $USER {folder}")
            size = sum(f.stat().st_size for f in folder.rglob("*") if f.is_file()) / 2**20
            rec("OK" if size < 1500 else "WARN", f"profile {n}: folder of {size:.0f} MB", f"empty the browser cache: rm -rf {folder}/Default/Cache (profile stopped)")
        else:
            rec("WARN", f"profile {n}: folder profiles/{n} missing (created at next start)", f"bin/admin profile start {n}")
    orphans = [d.name for d in PROFILES_DIR.glob("*") if d.is_dir() and d.name not in {r["name"] for r in rows}] \
        if PROFILES_DIR.exists() else []
    from .reconciler import COPY_QUIET_S, TASK_COPY
    names = {r["name"] for r in rows}
    for n in orphans:
        m = TASK_COPY.match(n)
        task = m and con.execute("select status, identity from tasks where id=?", (int(m["task"]),)).fetchone()
        if m and m["profile"] in names and (not task or (task["status"] in db.DONE and task["identity"] == m["profile"])):
            # a task's browser copy (a copy of a profile's logins): the background sweep removes it once untouched for
            # an hour (reconciler.leftover_copies); nothing for the user to decide
            rec("OK", f"folder profiles/{n}: leftover browser copy of task #{m['task']} (profile {m['profile']}), "
                      f"removed automatically once untouched for {COPY_QUIET_S // 60} min")
            continue
        # deleting a profile erases its folder: one left is a leftover; it holds logins, so the user decides
        rec("WARN", f"folder profiles/{n} has no profile: the cookies and logins of a deleted profile (or of one replaced, like "
                    f"\"anon\" by \"Ephemeral\" on 2026-10-09), {sum(f.stat().st_size for f in (PROFILES_DIR / n).rglob('*') if f.is_file()) / 2**20:.0f} MB",
            f"your call: delete it, rm -rf {PROFILES_DIR / n}; or keep it, bin/admin profile add {n} --no-start")
    tasks = con.execute(f"select count(*) from tasks where status in ({','.join('?' * len(db.ACTIVE))})", db.ACTIVE).fetchone()[0]
    rec("OK", f"{tasks} task{_s(tasks)} waiting or running")   # normal work, not a problem (stale ones: check_leaks)


def check_worker_chrome() -> None:
    """The Chrome of the worker image against Google's stable (#54). Never an alarm for what cannot be known."""
    from . import worker_chrome as wc
    have = wc.image_version()
    if not have:
        return rec("OK", "browsers' Chrome: image missing or unreadable, not checked")
    stable = wc.stable_version()
    behind = wc.majors_behind(have, stable)
    if behind is None:
        return rec("OK", f"browsers' Chrome: {have} in the image; Google's stable version unreadable (offline?), not checked")
    rec("WARN" if behind > wc.MAX_BEHIND else "OK",
        f"browsers' Chrome: {have} in the image, {stable} stable ({behind} major version{_s(behind)} behind)"
        + (": sites read this version in every request" if behind > wc.MAX_BEHIND else ""),
        "rebuild the image when no task is running (`bin/admin task list | grep en_cours` is empty): `bin/admin build`; "
        "copies created afterwards use it, a profile already started keeps the old one until it is recreated. "
        "Nothing is rebuilt automatically.")


def running_containers() -> list[dict]:
    """`inspect` of this instance's running containers (compose project label): one `ps`, one `inspect`."""
    import json
    ids = sh(engine(), "ps", "-q", "--filter", f"label=com.docker.compose.project={PROJECT}").split()
    if not ids:
        return []
    return json.loads(subprocess.run([engine(), "inspect", *ids], capture_output=True, text=True).stdout or "[]")


def container_zones() -> dict[str, str]:
    """worker name -> the TZ its running container was created with (this instance's `worker-*` services)."""
    zones = {}
    for c in running_containers():
        svc = ((c.get("Config") or {}).get("Labels") or {}).get("com.docker.compose.service", "")
        if svc.startswith("worker-"):
            env = dict(e.split("=", 1) for e in (c.get("Config") or {}).get("Env") or [] if "=" in e)
            zones[svc[len("worker-"):]] = env.get("TZ", "")
    return zones


def check_timezone() -> None:
    """The browsers' timezone against the zone of the IP they leave through (#53): what is configured, then what the
    running containers were really created with (compose only recreates a container the next time it starts)."""
    from .runtime import EXIT_TZ_FILE, exit_tz_state, stealth_enabled, worker_tz
    state, home, proxy = exit_tz_state(), worker_tz(False), worker_tz(True)
    if not stealth_enabled():
        rec("OK", f"browsers' timezone: {home} (stealth off: this PC's zone, or WORKER_TZ)", "")
    else:
        seen = state.get("seen_tz")
        if seen and seen != home:
            rec("WARN", f"browsers' timezone {home} on this PC's IP, but this IP ({state.get('seen_ip')}) is in {seen}: "
                        "a timezone that does not match the IP is a sign of a proxy to sites",
                f"set WORKER_TZ={seen} in Settings (Stealth, optional) or in .env, or delete {EXIT_TZ_FILE} so that "
                "the background service reads it again; each container takes it when it is (re)created")
        elif seen:
            rec("OK", f"browsers' timezone: {home} on this PC's IP (which is in {seen}), {proxy} on the proxy")
        else:
            rec("OK", f"browsers' timezone: {home} on this PC's IP, {proxy} on the proxy; "
                      "exit IP timezone not read yet (the background service does it on its next pass)")
    con = db.connect()
    proxied = {r["name"]: bool(r["proxy"]) for r in con.execute("select name, proxy from identities")}
    wrong = [(n, got, worker_tz(proxied[n])) for n, got in sorted(container_zones().items())
             if n in proxied and got != worker_tz(proxied[n])]
    if wrong:
        fragile = session_only_logins(con, [n for n, _, _ in wrong])
        lost = {n: s for n, s in fragile.items() if s != []}
        rec("WARN", f"{len(wrong)} running browser{_s(len(wrong))} {'does' if len(wrong) == 1 else 'do'} not have the wanted timezone: "
                    + ", ".join(f"{n} ({got or 'none'}, wanted {want})" for n, got, want in wrong[:5])
                    + "".join(f"; {n}: " + (f"login(s) held by a session cookie only, lost when it is recreated ({', '.join(s)})"
                                            if s else "session cookies not checked (browser unreadable)")
                              for n, s in lost.items()),
            "compose recreates a container whose configuration changed the next time it starts: `bin/admin profile stop NAME` "
            "then `bin/admin profile start NAME` (it also takes the latest image), when `bin/admin task list | grep en_cours` "
            "is empty. "
            + ("A login held only by a session cookie is lost with the browser: the background service writes these "
               "cookies to disk within a minute (`keep:` in its log), `profile stop` does too before stopping; run "
               "`bin/admin doctor` again, this note goes away when it is done" if lost else
               "No login depends on a session cookie any more (cookies written to disk with an expiry date): "
               "recreating does not log you out of Reddit, X or the others"))


ROOTFS_PROBE = 'for d; do [ -e "$d/etc/passwd" ] || echo "$d"; done'   # what `podman exec` reads to find its user


def unmounted_rootfs(dirs: list[str], prefix: list[str] | None = None) -> list[str]:
    """Among these container root filesystems (their `MergedDir`), the ones the host cannot read: `podman exec` finds its
    user in `<MergedDir>/etc/passwd`, and an empty folder gives « unable to find user root: no matching entries in passwd
    file ». Read in podman's own mount namespace (`podman unshare`, rootless storage is mounted only there); it only
    looks, it never runs anything in a container (an `exec` as a probe would itself unmount a container whose mount
    podman lost track of, see check_podman_store). `prefix=[]` runs the script in this process (tests)."""
    if not dirs:
        return []
    if prefix is None:
        if engine() != "podman":
            return []   # docker keeps its mounts in the daemon's namespace: nothing to compare
        prefix = [engine(), "unshare"]
    p = subprocess.run([*prefix, "sh", "-c", ROOTFS_PROBE, "sh", *dirs], capture_output=True, text=True, timeout=30)
    return p.stdout.split() if p.returncode == 0 else []   # unreadable is not an alarm


def merged_dir(container: dict) -> str:
    """A container's root filesystem on the host. Podman's `inspect` gives the overlay's `UpperDir` (`.../<layer>/diff`)
    and no `MergedDir`: the mount is its sibling `merged`."""
    data = (container.get("GraphDriver") or {}).get("Data") or {}
    upper = data.get("UpperDir") or ""
    return data.get("MergedDir") or (upper[:-len("/diff")] + "/merged" if upper.endswith("/diff") else "")


def check_exec_works() -> None:
    """A running worker whose root filesystem podman no longer shows on the host still runs, but `podman exec` fails on it
    (#76): `admin exec`, a health check or a hand check cannot enter it until its mount is restored."""
    containers = running_containers()
    mounts = {c["Name"].lstrip("/"): merged_dir(c) for c in containers}
    missing = set(unmounted_rootfs([d for d in mounts.values() if d]))
    broken = sorted(n for n, d in mounts.items() if d in missing)
    if not broken:
        return rec("OK", f"running containers: {len(containers)}, `podman exec` finds its user in each")
    rec("WARN", f"{len(broken)} running container{_s(len(broken))} whose filesystem podman no longer shows: {', '.join(broken[:5])}: "
                "they run, but `podman exec` fails or will fail on them (\"unable to find user root\", #76)",
        "not the image nor a removed layer: the cause is the `podman_store` check below. Without restarting anything, once "
        "per container listed (a container already mounted would be counted twice): "
        + " ; ".join(f"podman unshare podman mount {n}" for n in broken[:5]))


CONMON_STORE = re.compile(r"(?:^|\s)-n (\S+) .*?--exit-command-arg --root --exit-command-arg (\S+)")


def foreign_store_containers(ps_text: str, own_root: str, project: str) -> list[tuple[str, str]]:
    """(container, graph root) of the processes `conmon` (one per running podman container, whatever store it lives in)
    named `<project>_...` that run in another podman storage than `own_root`."""
    out = []
    for line in ps_text.splitlines():
        m = CONMON_STORE.search(line) if "conmon" in line else None
        if m and m.group(1).startswith(f"{project}_") and m.group(2).rstrip("/") != own_root.rstrip("/"):
            out.append((m.group(1), m.group(2)))
    return out


def check_podman_store() -> None:
    """The cause of #76: a podman started with another graph root (`XDG_DATA_HOME=/somewhere podman ...`, which a test
    harness gives a launched run, and `bin/admin` then passes on to every podman it starts) keeps its own containers
    but shares this user's run folder (/run/user/UID/containers). Its first mount rewrites `overlay-layers/mountpoints.json`
    there and drops the records of every layer it does not know: this storage no longer knows its running containers are
    mounted, the next `podman exec` on one mounts it and unmounts it again, and the host loses the only mount it had
    (measured 2026-11-20 on throw-away containers: exec fine, store B starts a container, first exec works, the second
    fails). The strangers also copy this instance's compose names, bind its ports (6317...) and mount its profile folders."""
    if engine() != "podman":
        return
    own = sh(engine(), "info", "--format", "{{.Store.GraphRoot}}")
    if not own:
        return rec("OK", "podman storage: not checked (`podman info` unreadable)")
    strangers = foreign_store_containers(sh("ps", "-eo", "args="), own, PROJECT)
    if not strangers:
        return rec("OK", f"podman storage: every container of the instance is in {own}")
    stores = sorted({root for _, root in strangers})
    cmds = []
    for name, root in strangers[:3]:
        home = root[:-len("/containers/storage")] if root.endswith("/containers/storage") else ""
        cmds.append(f"XDG_DATA_HOME={home} podman rm -f {name}" if home else f"podman --root {root} rm -f {name}")
    rec("WARN", f"{len(strangers)} container{_s(len(strangers))} of the instance run in another podman storage ({', '.join(stores)}): "
                + ", ".join(n for n, _ in strangers[:5]) + ". A podman started with another XDG_DATA_HOME or --root erases the "
                "mount points of the containers of this storage (`podman exec` then fails, #76), takes the workers' ports "
                "and mounts the same profile folders",
        "stop them with the variable that created them: " + " ; ".join(cmds) + ". Then remount the containers that the "
        "\"running containers\" check lists. Never run `bin/admin` or podman with an XDG_DATA_HOME or --root that switches "
        "storage (docs/deploy.md).")


def session_only_logins(con, names: list[str]) -> dict[str, list[str] | None]:
    """For each profile among `names` (a task's copy holds no login worth keeping: left out): the sites it is logged in on
    by a session cookie only (orphans.session_logins; a restart would log it out), [] for none, None when that could not
    be told (its browser is not known to run, or does not answer)."""
    from . import orphans
    out = {}
    for n in names:
        row = con.execute("select cdp_port, observed from identities where name=? and parent is null", (n,)).fetchone()
        if not row:
            continue
        try:
            if row["observed"] != "running":
                raise OSError("not running")
            out[n] = orphans.session_logins(row["cdp_port"])
        except Exception:
            out[n] = None
    return out


def check_leaks() -> None:
    """What should have gone with a worker or a task (the reconciler sweeps it every 10 min)."""
    import json
    import time
    con = db.connect()
    rows = {r["name"]: r for r in con.execute("select * from identities")}
    keep = [n for n, r in rows.items() if r["desired"] == "running"]
    try:
        p = subprocess.run([str(CODE / "bin/browser-attach"), "--sweep-daemons", "--dry-run", "--prefix", DAEMON_PREFIX, "--keep", *keep],
                           capture_output=True, text=True, timeout=120)
        stale = json.loads(p.stdout.strip().splitlines()[-1])["stale_daemons"]
        rec("OK" if not stale else "WARN", f"{len(stale)} agent daemon{_s(len(stale))} of a worker that is gone or stopped"
            + (f": {', '.join(stale[:5])}" if stale else ""), "the background service stops them within 10 min; right now: bin/admin reconcile")
    except Exception as exc:
        rec("WARN", f"agent daemons unreadable: {exc}")
    orphans = [n for n in DRIVERS["compose"].states() if n not in rows]
    rec("OK" if not orphans else "WARN", f"{len(orphans)} worker container{_s(len(orphans))} without a profile"
        + (f": {', '.join(orphans)}" if orphans else ""), "the background service removes them within 10 min; right now: bin/admin reconcile")
    for n, r in rows.items():
        if r["observed"] != "running":
            continue
        try:
            pages = [t for t in json.load(urllib.request.urlopen(f"http://127.0.0.1:{r['cdp_port']}/json", timeout=3))
                     if t.get("type") == "page"]
        except Exception:
            continue
        rec("OK" if len(pages) <= 4 else "WARN", f"profile {n}: {len(pages)} tab{_s(len(pages))} open",
            "a take-over waiting for you, or tabs opened by hand in Neko: look at it through its Neko link")
    marks = ",".join("?" * len(db.ACTIVE))
    old = con.execute(f"select id, status, updated_at from tasks where status in ({marks}) and updated_at < ?",
                      (*db.ACTIVE, time.time() - STALE_END)).fetchall()
    rec("OK" if not old else "WARN", f"{len(old)} task{_s(len(old))} with no activity for over a day"
        + (": " + ", ".join(f"#{t['id']} {STATUS_EN.get(t['status'], t['status'])}" for t in old) if old else ""),
        "a running one is ended by the reconciler within a minute (orphans.py); one waiting for you keeps its browser on: "
        "finish it, or bin/admin task set N annulee")


def serve_status() -> dict | None:
    """`tailscale serve status --json`, or None when tailscale is not here or this user cannot read it (the private
    instance). Its TCP entries say how each port is served: type `http` means Tailscale terminates TLS on it
    (`--https=P`), type `tcp` forwards the raw port (`--tcp=P`), which is plain http."""
    if not shutil.which("tailscale"):
        return None
    try:
        return json.loads(sh("tailscale", "serve", "status", "--json") or "{}")
    except ValueError:
        return None


def served_ports() -> set[str] | None:
    """Ports `tailscale serve` forwards, or None when nothing needs it (PUBLIC_BASE on loopback, no tailscale) or this
    user cannot read it (the private instance)."""
    load_env()
    if "127.0.0.1" in os.environ.get("PUBLIC_BASE", "127.0.0.1"):
        return None
    status = serve_status()
    return None if status is None else set(status.get("TCP", {}))


def https_ports(status: dict) -> set[str]:
    """The ports `tailscale serve` answers over TLS: `--https=P` writes {"HTTPS": true}, `--tcp=P` writes
    {"TCPForward": "127.0.0.1:P"} (raw port, plain http) in `tailscale serve status --json` (measured 2026-11-22)."""
    return {str(port) for port, entry in (status.get("TCP") or {}).items()
            if isinstance(entry, dict) and entry.get("HTTPS")}


def check_public_base() -> None:
    """#10 (2026-11-02, task 257): Brave and Chrome never keep http:// on a name ending in .ts.net: they retry it as
    https, and a port exposed with `tailscale serve --tcp` has no certificate there, so the link dies
    (ERR_CONNECTION_CLOSED, then ERR_SSL_PROTOCOL_ERROR). The take-over page and every « Watch live » button then
    read as dead from another PC or the phone, while `curl` on the host answers 200."""
    load_env()
    base = os.environ.get("PUBLIC_BASE", "127.0.0.1")
    url = urllib.parse.urlsplit(base)
    host = url.hostname or ""
    if "127.0.0.1" in base or not host or not shutil.which("tailscale"):
        return rec("OK", f"links stay on this machine (PUBLIC_BASE {base}): nothing to expose")
    status = serve_status()
    if status is None:
        return rec("OK", "`tailscale serve status` unreadable for this user: the PUBLIC_BASE scheme not checked")
    from .service import NOVNC_BASE, PORT_SPAN
    tls = https_ports(status)
    from .remote import one_address
    one = one_address()   # /h on the back-office's address leads to the take-over page: its own port need not be served
    interfaces = [str(p) for p in ((BACKOFFICE_PORT,) if one else (BACKOFFICE_PORT, REMOTE_PORT))]
    serve_https = (f"for p in {BACKOFFICE_PORT} {REMOTE_PORT} $(seq {NOVNC_BASE} {NOVNC_BASE + PORT_SPAN - 1}); do "
                   f"tailscale serve --bg --https=$p http://127.0.0.1:$p; done")
    rec("OK", f"take-over page on the app's own address ({one}/h)" if one else
        f"take-over page on its own port {REMOTE_PORT}: works, one more port to serve (one address: docs/deploy.md)")
    if host.endswith(".ts.net") and url.scheme != "https":
        rec("WARN", f"PUBLIC_BASE is http://{host}: browsers force https on every *.ts.net link (#10)",
            "the take-over page and the Neko links close the connection from the phone and from the other PCs "
            "(ERR_SSL_PROTOCOL_ERROR), even though the port answers on this machine. Two ways out: serve every port "
            f"over TLS and set PUBLIC_BASE=https://{host} ({serve_https}), or keep the plain TCP ports and use this "
            "machine's tailnet IP, PUBLIC_BASE=http://100.x.y.z (Telegram takes an IP; a bare name such as "
            "http://machine does not, see telegram.link_ok)")
    elif url.scheme == "https" and any(p not in tls for p in interfaces):
        rec("WARN", f"PUBLIC_BASE is https://{host} but its back-office ports are not served over TLS (#10)",
            "the menu and the take-over page get ERR_SSL_PROTOCOL_ERROR: " + serve_https)
    else:
        rec("OK", f"PUBLIC_BASE {base}: the browser has no reason to upgrade it")


def unexposed_hint(novnc_port: int, served: set[str] | None) -> str:
    """What a profile card says when its Neko page or its WebRTC media port is not forwarded: without the media port
    Neko loads forever (a content profile, 2026-11-13: 7311 missing while the HTTPS range was exposed)."""
    if served is None:
        return ""
    cmds = [f"tailscale serve --bg --https={p} http://127.0.0.1:{p}" for p in (novnc_port,) if str(p) not in served]
    cmds += [f"tailscale serve --bg --tcp={p} tcp://127.0.0.1:{p}" for p in (novnc_port + 1000,) if str(p) not in served]
    return ("Browser unreachable from the tailnet (Neko loads forever): port not exposed. On the host: "
            + " ; ".join(cmds)) if cmds else ""


def check_exposure() -> None:
    """Every browser link (Neko on PUBLIC_BASE:port) works only if `tailscale serve` forwards that port: the instance's
    whole range (100 slots, Neko and its media port) is exposed once, so a task copy on any slot has a live link."""
    from .service import NOVNC_BASE, PORT_SPAN
    load_env()
    if "127.0.0.1" in os.environ.get("PUBLIC_BASE", "127.0.0.1") or not shutil.which("tailscale"):
        return rec("OK", "browser links stay on this machine (PUBLIC_BASE on loopback): nothing to expose")
    served = served_ports()
    if served is None:
        return rec("OK", "`tailscale serve status` unreadable for this user: exposure not checked")
    want = [p for n in range(NOVNC_BASE, NOVNC_BASE + PORT_SPAN) for p in (n, n + 1000)]
    missing = [p for p in want if str(p) not in served]
    rec("OK" if not missing else "WARN", f"browser links reachable from the tailnet: {len(want) - len(missing)}/{len(want)} ports exposed",
        f"some tasks will get a dead \"Watch live\" link: interfaces over HTTPS (PUBLIC_BASE=https://…, otherwise Brave uses https "
        f"and shows ERR_SSL_PROTOCOL_ERROR): for p in $(seq {NOVNC_BASE} {NOVNC_BASE + PORT_SPAN - 1}); do tailscale serve --bg --https=$p http://127.0.0.1:$p; done ; "
        f"media over TCP: for p in $(seq {NOVNC_BASE + 1000} {NOVNC_BASE + 1000 + PORT_SPAN - 1}); do tailscale serve --bg --tcp=$p tcp://127.0.0.1:$p; done")


def check_human_hand() -> None:
    """The hand the workers use on a page (bin/humanize.py): the gestures, the keystrokes, the pause between
    actions, and how many actions each identity already took today on the sites that score behaviour."""
    sys.path.insert(0, str(CODE / "bin"))
    import humanize
    if not humanize.enabled():
        return rec("OK", "stealth mode off (default): plain clicks and typing, no cursor path, no action pauses",
                   "set STEALTH=1 in Settings (Stealth, optional) to turn on human-like gestures and pacing: "
                   "only where you are allowed to")
    rec("OK", f"human gestures on: a cursor path before every press, a text under {humanize.TYPE_CHARS_MAX} characters "
              f"typed key by key, the window scrolled by a wheel, {humanize.ACTION_GAP[0]:.1f} to {humanize.ACTION_GAP[1]:.1f} s "
              f"between two actions on a watched site ({', '.join(sorted(humanize.WATCHED))}), "
              f"{humanize.ACTION_DAILY} per identity per day before the pause grows to "
              f"{humanize.ACTION_LONG_GAP[0]:.0f} to {humanize.ACTION_LONG_GAP[1]:.0f} s")
    try:
        con = sqlite3.connect(str(SHARED / "shared.db"), timeout=10)
        rows = con.execute("select identity, domain, n from action_counts where day=? order by n desc",
                           (time.strftime("%Y-%m-%d"),)).fetchall()
        con.close()
    except sqlite3.Error:
        return
    over = [r for r in rows if r[2] >= humanize.ACTION_DAILY]
    if over:
        # The slower pace past the cap is the throttle doing its job, not a fault: reported, never a warning.
        rec("OK", "past the day's cap, slower pace as intended (" +
            f"{humanize.ACTION_LONG_GAP[0]:.0f} to {humanize.ACTION_LONG_GAP[1]:.0f} s per action): " +
            ", ".join(f"{ident} on {domain} ({n})" for ident, domain, n in over[:6]))


def check_proxy_data() -> None:
    """What the residential proxy has billed this month, and whether each site is sent to the exit that answered it.
    The relay inside each proxied worker counts every byte that passes through it; the reconciler reads that counter
    every 10 minutes, so nothing is ever asked of the provider."""
    from . import egress
    used = egress.proxy_bytes(31)
    try:
        cap = float(os.environ.get("PROXY_BUDGET_GB", "") or 0)
    except ValueError:
        cap = 0.0
    if not used:
        rec("OK", "no proxy bytes recorded yet: the reconciler reads each proxied worker's relay every 10 minutes")
    elif cap and used / 1e9 >= cap:
        rec("WARN", f"the residential proxy billed {used / 1e9:.2f} GB in 31 days: the budget (PROXY_BUDGET_GB = {cap}) "
                    "is spent, so reads now go through this PC's IP",
                "raise PROXY_BUDGET_GB in Settings, or see `admin proxy usage --days 31` for which days took it")
    else:
        rec("OK", f"residential proxy billed {used / 1e9:.2f} GB in 31 days" +
                  (f" of {cap} GB: {cap - used / 1e9:.2f} left" if cap else " (no budget set)") +
                  "; Chrome's own background traffic (gvt1, gstatic, its components) is refused at the relay")
    dead = [d for d in (r[0] for r in db.shared().execute("select domain from exit_rep"))
            if all(egress.exit_rep(d)[s]["refused_recent"] for s in ("home", "proxy"))]
    if dead:
        rec("WARN", "these sites refused both this PC's IP and a residential IP, so no worker should load them: " +
            ", ".join(sorted(dead)[:8]), "read them at the terminal with a browser you control")


def check_mail_pipe() -> None:
    """Whether an account can be created and its code read (account helpers, opt-in): the mailbox, the alias domain,
    and what each alias domain got through on the sites. The mailbox is read, never written."""
    from . import accounts, mail
    if not mail.configured() and not accounts.alias_domain():
        return rec("OK", "account creation: not set up (optional, Settings → Mail and accounts)")
    if not mail.configured():
        rec("WARN", "no mailbox credentials (MAIL_IMAP_USER, MAIL_IMAP_PASSWORD): a code a site mails cannot be read, "
                    "so an account cannot be verified",
                    "set an app password in Settings → Mail and accounts")
    else:
        rec("OK", f"IMAP configured for {mail.user()} on {mail.host()} (read only: the harness never sends mail)")
        try:
            import imaplib
            con = imaplib.IMAP4_SSL(mail.host(), int(mail.port()))
            try:
                con.login(mail.user(), mail.password())
                rec("OK", f"the mailbox {mail.user()} answers IMAP: a code can be read")
            except imaplib.IMAP4.error as exc:
                rec("FAIL", f"IMAP refused {mail.user()}: {exc}",
                    "the app password is wrong or IMAP is off in the mailbox's settings")
            finally:
                try:
                    con.close()
                except Exception:
                    pass
                con.logout()
        except OSError as exc:
            rec("FAIL", f"cannot reach {mail.host()}:{mail.port()}: {exc}", "check the network, the mailbox is unreachable")
    if not accounts.alias_domain():
        rec("WARN", "no alias domain (MAIL_ALIAS_DOMAIN): an identity cannot get an address of its own",
            "turn on Email Routing with a catch-all on one of your Cloudflare domains, and name it here")
    else:
        sh = db.shared(readonly=True)
        rows = sh.execute("select domain, site, ok, flagged from mail_rep order by domain, site").fetchall()
        today = sh.execute("select count(*) c from mailboxes where created_at >= ?",
                           (accounts.today_start(),)).fetchone()["c"]
        sh.close()
        flagged = sorted({r["domain"] for r in rows if r["flagged"]})
        rec("OK" if not flagged else "WARN",
            f"alias domain {accounts.alias_domain()}: {today} addresses created today "
            f"(ALIASES_PER_DAY {accounts.aliases_per_day()})" +
            (f"; these domains were flagged by a site and are not used for a new account: {', '.join(flagged)}"
             if flagged else "; no site flagged a domain yet"),
            "a domain a site flagged is dropped for new accounts; see `admin mail --domains`")
    phones = db.shared(readonly=True).execute("select count(*) c from phones").fetchone()["c"]
    if not phones:
        rec("OK", "no phone number in the pool: every SMS code so far comes from the phone's own number")
    check_sms_pipe()


def check_sms_pipe() -> None:
    """The phone side of the code chain: the phone posts every SMS to sms-relais, which mails it here.
    If the relay is silent, an SMS code never arrives."""
    from . import mail
    import json
    import urllib.request
    import urllib.error
    url = mail.relay_url() + "/status"
    try:
        with urllib.request.urlopen(url, timeout=6) as r:
            st = json.loads(r.read().decode())
    except (urllib.error.URLError, OSError) as exc:
        if not os.environ.get("SMS_RELAY_URL") and not sh("systemctl", "--user", "list-unit-files", "--no-legend", "sms-relais.service"):
            return rec("OK", "SMS codes: no relay set up (optional)")
        rec("FAIL", f"the SMS relay at {url} does not answer: {exc}",
            "start it with `systemctl --user start sms-relais.service`; without it an SMS code is lost")
        return
    if st.get("derniere_erreur"):
        rec("WARN", f"the SMS relay last failed: {st['derniere_erreur']}",
            "the mailbox's SMTP is refusing the mail, the code a site sends by SMS is not in the mailbox")
    elif not st.get("dernier_sms"):
        rec("WARN", "the SMS relay has never received an SMS",
            "check the forwarding rule on the phone (its URL must be the relay's /sms with the HMAC signature)")
    else:
        phones = st.get("telephones") or {}
        rec("OK", f"the SMS relay forwards: last SMS {st['dernier_sms']}, last mail {st['dernier_mail']}, "
                  f"phones {[p for p in phones]} — a code sent by SMS reaches the mailbox")


def foreign_home() -> bool:
    """$HOME is not the account's home (a test sandbox): a podman run from there uses another storage with the same run
    folder, which unmounts the running workers (docs/engineering-notes.md)."""
    return os.path.realpath(os.path.expanduser("~")) != os.path.realpath(pwd.getpwuid(os.getuid()).pw_dir)


def main(as_json: bool = False) -> int:
    RESULTS.clear()
    if not as_json:
        return _run_checks()
    with contextlib.redirect_stdout(sys.stderr):
        code = _run_checks()
    names = {"OK": "ok", "WARN": "warning", "FAIL": "failure"}
    print(json.dumps([{"status": names[level], "name": what, "detail": hint if level != "OK" else ""}
                      for level, what, hint in RESULTS]))
    return code


def _run_checks() -> int:
    steps = (check_instance, check_secrets, check_host, check_backoffice, check_public_base, check_exposure, check_profiles,
             check_worker_chrome, check_timezone, check_human_hand, check_proxy_data, check_mail_pipe, check_exec_works,
             check_podman_store, check_leaks)
    if foreign_home():
        steps = (check_instance, check_secrets)
        rec("WARN", "container checks skipped: HOME is not this account's", "run `admin doctor` with your own HOME")
    for step in steps:
        print(f"\n== {step.__name__[6:]}")
        try:
            step()
        except Exception as exc:  # an audit must never crash on one check
            rec("WARN", f"{step.__name__} could not run: {exc}")
    fails = sum(1 for r in RESULTS if r[0] == "FAIL")
    warns = sum(1 for r in RESULTS if r[0] == "WARN")
    print(f"\n{len(RESULTS)} checks: {fails} FAIL, {warns} warn")
    return 1 if fails else 0
