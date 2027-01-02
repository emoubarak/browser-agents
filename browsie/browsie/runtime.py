"""Runtime drivers: how a worker (Neko-streamed browser) is actually run; and where an INSTANCE lives.

The rest of the system talks to the `Driver` interface only. `ComposeDriver` runs each worker as a
compose service (podman or docker, this PC or any VM). A cloud driver (ssh + compose on a remote host,
a managed container service...) is a new class registered in DRIVERS; nothing else changes.

Engine and instance: CODE is this repo (bin/, browsie/, worker/, docs/). HOME is the instance it serves: data/,
profiles/, .env, instance.env, compose.workers.yaml. By default HOME is CODE (this repo is its own instance). Another
project uses the same engine with its own HOME (BROWSIE_HOME, set by that project's bin/admin wrapper): its own
back-office port, worker ports, reconciler unit, compose project and daemon names, all read from HOME/instance.env.
What every instance shares is machine-wide (SHARED: site cooldowns and per-site pacing), because all of them leave
through the same IP.
"""
import functools
import hashlib
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Protocol

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "bin"))   # bin/humanize.py: the hand of the workers
try:
    import humanize, livefeed
except ModuleNotFoundError:   # the back-office image holds this package only: no bin/, and it never starts a worker
    humanize = livefeed = None

CODE = Path(__file__).resolve().parents[2]
HOME = Path(os.environ.get("BROWSIE_HOME") or CODE).resolve()
ROOT = CODE   # kept for code paths (bin/, worker/, browsie/)
MAIN = HOME == CODE   # the engine's own instance: historical names and ports


def _load_file(path: Path, skip: tuple = ()) -> None:
    if path.exists():
        for line in path.read_text().splitlines():
            if line.strip() and not line.lstrip().startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                k = k.strip().removeprefix("export ").strip()   # `export KEY=v` (a .env shared with a shell) counts too
                if k not in skip:
                    os.environ.setdefault(k, v.strip())


_load_file(HOME / "instance.env")   # non-secret settings of this instance (committed in its repo)
INSTANCE = (os.environ.get("BROWSIE_INSTANCE") or HOME.name).lower().replace("_", "-")
PROJECT = INSTANCE   # compose project: container names, and the label that scopes every container lookup
DATA = HOME / "data"
WORKERS_FILE = HOME / "compose.workers.yaml"
ENV_FILE = Path(os.environ.get("BROWSIE_ENV") or HOME / ".env")   # secrets: gitignored, chmod 600
PROFILES_DIR = HOME / "profiles"   # one visible, copyable folder per identity (cookies, logins)
# one Claude space per profile, apart from its browser folder (that one is mounted in the worker and exported): skills,
# MCP servers and notes that a « Mon Claude » run on the profile's tasks loads (launcher.command). Kept when the
# profile is deleted: what is written there by hand cannot be rebuilt.
WORKSPACES = HOME / "workspaces"
BACKOFFICE_PORT = int(os.environ.get("BACKOFFICE_PORT") or 8090)
REMOTE_PORT = int(os.environ.get("REMOTE_PORT") or BACKOFFICE_PORT + 5)   # the phone take-over page (remote.py)
RECONCILER_UNIT = os.environ.get("RECONCILER_UNIT") or ("browsie-reconciler.service" if MAIN else f"{INSTANCE}-reconciler.service")
WORKER_IMAGE = os.environ.get("WORKER_IMAGE") or "browsie-worker"   # one image for every instance: same engine
BACKOFFICE_IMAGE = os.environ.get("BACKOFFICE_IMAGE") or "browsie-backoffice"
DAEMON_PREFIX = "browsie-" if MAIN else f"browsie_{INSTANCE}_"   # browser-harness names: never two instances alike
SHARED = Path(os.environ.get("BROWSIE_SHARED") or Path.home() / ".local" / "share" / "browsie")
# what children (bin/browser-attach, compose) need to find this instance and the shared state
os.environ.setdefault("BROWSIE_HOME", str(HOME))
os.environ.setdefault("BROWSIE_INSTANCE", INSTANCE)


WORKSPACE_NOTE = """# Profile {name}

Claude space of the jev profile "{name}" (instance {home}). What goes here:
- skills in `.claude/skills/<name>/SKILL.md`, MCP servers in `.mcp.json`, notes on the profile in this file;
- a task of this profile launched with "My Claude" loads all three (`--add-dir`, `--mcp-config`);
  the sandboxed launch (Bash and `bin/admin` only) loads none of them.
Run `bin/admin` from {home}, not from here.
"""


def workspace(name: str) -> Path:
    """The profile's Claude space, created with its CLAUDE.md the first time."""
    d = WORKSPACES / name
    if not (d / "CLAUDE.md").exists():
        (d / ".claude" / "skills").mkdir(parents=True, exist_ok=True)
        (d / "CLAUDE.md").write_text(WORKSPACE_NOTE.format(name=name, home=HOME))
    return d


# The user's own Claude skills (the main Claude's): what a profile's space can borrow, one symlink per chosen skill
MAIN_SKILLS = Path(os.environ.get("CLAUDE_SKILLS") or Path.home() / ".claude" / "skills")


def _skill_dirs() -> list[tuple[str, str, Path]]:
    """Every skill the main Claude loads, as (name, source, folder), first one wins on a shared name: its own
    (~/.claude/skills), its claude.ai account's (synced under skills/synced/<account>/), then its enabled plugins'."""
    import json
    claude = MAIN_SKILLS.parent
    # "à toi" ("yours") is a key the page compares to hide that source: it is never rendered, so it stays as it is
    groups: list[tuple[str, list[Path]]] = [("à toi", sorted(MAIN_SKILLS.iterdir()) if MAIN_SKILLS.is_dir() else [])]
    groups.append(("claude.ai account", sorted((MAIN_SKILLS / "synced").glob("*/*"))))
    try:
        enabled = json.loads((claude / "settings.json").read_text()).get("enabledPlugins") or {}
        installed = json.loads((claude / "plugins" / "installed_plugins.json").read_text()).get("plugins") or {}
    except (OSError, ValueError):
        enabled, installed = {}, {}
    for plugin, on in sorted(enabled.items()):
        for inst in installed.get(plugin, []) if on else []:
            if inst.get("scope") == "user" and inst.get("installPath"):
                groups.append((f"plugin {plugin.split('@')[0]}", sorted(Path(inst["installPath"], "skills").glob("*"))))
    out, seen = [], set()
    for source, dirs in groups:
        for d in dirs:
            if (d / "SKILL.md").is_file() and d.name not in seen:
                seen.add(d.name)
                out.append((d.name, source, d))
    return sorted(out, key=lambda x: x[0])


def main_skills() -> list[dict]:
    """The main Claude's skills (a folder with a SKILL.md): [{name, description, source}], by name."""
    out = []
    for name, source, d in _skill_dirs():
        desc = ""
        try:
            m = re.search(r"^description:\s*(.+?)\s*$", (d / "SKILL.md").read_text(errors="replace").split("---")[1], re.M)
            desc = m.group(1).strip("\"'") if m else ""
        except IndexError:
            pass
        out.append({"name": name, "description": desc[:300], "source": source})
    return out


def sync_skills(name: str, wanted: list[str]) -> None:
    """The profile's space borrows exactly `wanted` from the main Claude, as symlinks (they follow the original).
    Only links into the main Claude's folder (~/.claude) are ever added or removed: a skill written by hand stays.
    A link to an old place (a plugin updated to a new folder) is made again to the new one."""
    dest = workspace(name) / ".claude" / "skills"
    dest.mkdir(parents=True, exist_ok=True)
    root, srcs = MAIN_SKILLS.parent, {n: d for n, _, d in _skill_dirs()}
    for l in dest.iterdir():
        target = Path(os.readlink(l)) if l.is_symlink() else None
        if target and target.is_relative_to(root) and (l.name not in wanted or target != srcs.get(l.name)):
            l.unlink()
    for n in wanted:
        l = dest / n
        if n in srcs and not l.exists() and not l.is_symlink():
            l.symlink_to(srcs[n])


def local_only() -> bool:
    """The private instance (LAUNCH_ENGINES=local), or LOCAL_ONLY=1: Claude runs only on the local model (launcher) and the
    autopilot's brain only on @local models (never OpenRouter). jev steps still decide on TypeSafe's remote model:
    accepted for now (the user, 2026-10-09)."""
    engines = [e for e in os.environ.get("LAUNCH_ENGINES", "").replace(" ", "").split(",") if e]
    return os.environ.get("LOCAL_ONLY") == "1" or bool(engines) and all(e.startswith("local") for e in engines)   # the back-office container names its tab after it
os.environ.setdefault("BROWSIE_CODE", str(CODE))
os.environ.setdefault("BROWSIE_SHARED", str(SHARED))
os.environ.setdefault("BROWSIE_SHARED_DB", str(SHARED / "shared.db"))
os.environ["BROWSIE_DAEMON_PREFIX"] = DAEMON_PREFIX
os.environ["BACKOFFICE_PORT"] = str(BACKOFFICE_PORT)
os.environ["BACKOFFICE_IMAGE"] = BACKOFFICE_IMAGE
os.environ.setdefault("CDP_BASE", "9301")    # compose passes the port ranges to the back-office container
os.environ.setdefault("NOVNC_BASE", "6301")


def media_port(web_port: int) -> int:
    """The Neko web UI port is stored as `novnc_port`; its WebRTC TCP mux port sits 1000 above."""
    return web_port + 1000


def proxy_port(cdp_port: int) -> int:
    """The provider's sticky port a proxied worker leaves through (one port = one exit IP): unique per worker on this
    machine because CDP ports are. Same formula in bin/browser-attach (its pacing key): keep both identical."""
    return 10000 + cdp_port % 10000


# Per task copy: the relay's Unix socket and the files folder, shared with the task's terminal. Outside ~ and under neutral names: a
# bind mount's source path is readable in the container (/proc/self/mountinfo), and a path in ~ names the user and
# the repo. Re-created by `up` after a reboot (/run/user is a tmpfs).
RELAY_DIR = Path(os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}") / ("r" + hashlib.sha1(str(HOME).encode()).hexdigest()[:8])


def relay_dir(name: str) -> Path:
    return RELAY_DIR / hashlib.sha1(name.encode()).hexdigest()[:10]


HOSTS = "127.0.0.1\tlocalhost\n::1\tlocalhost\n"   # the terminal's /etc/hosts: not the engine's (LAN IP, container name)


def has_terminal(r) -> bool:
    """A task's own copy can get a terminal container next to its browser (`admin exec`, started on first use): no
    network at all, its only way out is the browser's relay (proxy-relay.py: through the residential proxy on a
    proxied copy, straight out to public addresses only otherwise). A profile's own browser gets none."""
    return bool(r["parent"])


class Driver(Protocol):
    def states(self) -> dict[str, str]: ...          # identity name -> running | stopped
    def up(self, con, name: str) -> None: ...
    def stop(self, name: str) -> None: ...
    def remove(self, name: str, purge: bool) -> None: ...


def compose_cmd() -> list[str]:
    if os.environ.get("COMPOSE_CMD"):
        return os.environ["COMPOSE_CMD"].split()
    if shutil.which("podman"):
        # podman-compose comes with this environment (pyproject.toml, group `host`): a distribution's own can be too old.
        # Ubuntu 24.04's 1.0.6 took the whole project down whenever one service changed: opening the app removed the browsers.
        ours = Path(sys.executable).with_name("podman-compose")
        return [str(ours)] if ours.exists() else ["podman", "compose"]
    if shutil.which("docker"):
        return ["docker", "compose"]
    sys.exit("podman or Docker is needed to run the browsers: install one of them, then start again")


@functools.lru_cache(maxsize=1)
def pod_args() -> tuple[str, ...]:
    """No pod on a new podman install: podman-compose puts a project in one, and podman 4.9 (Ubuntu 24.04) refuses a container
    that has both a pod and `userns_mode`. An instance already in its pod stays there: nothing is recreated."""
    cmd = compose_cmd()
    if not cmd[0].endswith("podman-compose") or not subprocess.run(["podman", "pod", "exists", f"pod_{PROJECT}"], capture_output=True).returncode:
        return ()
    return ("--in-pod=false",)


def in_wsl() -> bool:
    """Linux inside Windows (WSL): Windows' own programs and browser are one call away."""
    return "microsoft" in os.uname().release.lower()


def in_mac_vm() -> bool:
    """The Linux that install.sh sets up on a Mac (a Lima virtual machine). Host only: the containers read BROWSIE_ON."""
    return Path("/run/lima-boot-done").exists() or Path("/mnt/lima-cidata").exists()


def own_scope() -> list[str]:
    """Prefix for a command that starts containers. Called from a systemd service (a Routines task, `INVOCATION_ID` set),
    rootless podman leaves conmon and rootlessport in the caller's cgroup: when the oneshot ends, systemd kills them
    with the kept browser, then fails the unit on the stop timeout (ia-social-coin-programmer, 11/12/2026). Its own
    transient scope makes the worker outlive the caller, as it does from a terminal."""
    if os.environ.get("INVOCATION_ID") and engine() == "podman" and shutil.which("systemd-run"):
        return ["systemd-run", "--user", "--scope", "--quiet", "--collect"]
    return []


def engine() -> str:
    return "docker" if compose_cmd()[0] == "docker" else "podman"


BYPASS = "BYPASS_APPROVALS"
_bypass_ours: str | None = None   # the value bypass_enabled() took from .env, to tell it from one set in the shell


def load_env() -> None:
    """Load secrets from the instance's .env (gitignored) without overriding the shell."""
    _load_file(ENV_FILE, skip=(BYPASS,))   # bypass_enabled reads that one, live


def label_format(key: str) -> str:
    """How `ps --format` prints a container's label: podman 4 has no `.Label`, Docker's `.Labels` is one text."""
    return '{{index .Labels "%s"}}' % key if engine() == "podman" else '{{.Label "%s"}}' % key


def compose_files(workers: bool = True) -> list[str]:
    """The engine's compose.yaml (the back-office; paths come from the environment above) and this instance's
    generated workers file, under this instance's project name."""
    if engine() == "docker":   # Docker maps no uid: the back-office writes data/ as this account, not as root
        os.environ.setdefault("BACKOFFICE_USER", f"{os.getuid()}:{os.getgid()}")
    if in_mac_vm():
        os.environ.setdefault("BROWSIE_ON", "mac")
    return (["-p", PROJECT, "-f", str(CODE / "compose.yaml")]
            + (["-f", str(WORKERS_FILE)] if workers and WORKERS_FILE.exists() else []))


def project_filter(service: str) -> list[str]:
    """`ps` filters for one service of THIS instance: another instance (or another project) on the same engine has
    its own project label."""
    return ["--filter", f"label=com.docker.compose.service={service}", "--filter", f"label=com.docker.compose.project={PROJECT}"]


def count_proxy_use(exe: str, container: str, worker: str) -> None:
    """Read the byte counter of a worker's relay and add what is new to the shared DB, by day. A relay that does not
    answer (a worker on this machine's IP has none on this port) adds nothing, after a few seconds at most. The
    reconciler's timer and a removal may read one worker at once: an older reading than the recorded one is ignored."""
    from . import db
    try:
        out = subprocess.run([exe, "exec", container, "curl", "-s", "-m", "3", "http://127.0.0.1:3128/stats"],
                             capture_output=True, text=True, timeout=5).stdout
        s = json.loads(out)
        up, down, since = int(s["up"]), int(s["down"]), float(s.get("since", 0))
    except (OSError, subprocess.TimeoutExpired, ValueError, KeyError, TypeError):
        return
    key = worker if MAIN else f"{PROJECT}/{worker}"   # the shared DB: two instances may name a worker alike
    sh = db.shared()
    try:
        sh.execute("begin immediate")   # the previous reading and the new one change together, whoever else reads
        # this relay's previous reading: same start time (a restarted one counts from zero). The bare name: a row
        # written before the key named the instance
        prev = sh.execute("select up + down from proxy_usage where worker in (?, ?) and since=? order by 1 desc",
                          (key, worker, since)).fetchone()
        delta = up + down - (prev[0] if prev else 0)
        if delta >= 0:
            sh.execute("insert or replace into proxy_usage (worker, up, down, since, updated) values (?,?,?,?,?)",
                       (key, up, down, since, time.time()))
        if delta > 0:
            sh.execute("insert into proxy_usage_day (day, worker, bytes) values (?,?,?) "
                       "on conflict(day, worker) do update set bytes = bytes + excluded.bytes",
                       (time.strftime("%Y-%m-%d"), worker, delta))
        sh.commit()
    finally:
        sh.close()


def image_knows_proxy() -> bool:
    p = subprocess.run([engine(), "image", "inspect", "--format", '{{index .Config.Labels "jev.proxy"}}', WORKER_IMAGE],
                       capture_output=True, text=True)
    return p.returncode == 0 and p.stdout.strip() == "1"


OLD_IMAGES = DATA / "old-images.json"   # images our rebuilds replaced, removed once no container uses them


def image_id(tag: str) -> str | None:
    p = subprocess.run([engine(), "image", "inspect", "--format", "{{.Id}}", tag], capture_output=True, text=True)
    return p.stdout.strip() or None if p.returncode == 0 else None


def worker_uid() -> int:
    """The uid of the worker's own user, which must own the profile folder. podman's keep-id maps this account onto 1000;
    Docker maps nothing, so the image is built with this account's uid."""
    return 1000 if engine() == "podman" else os.getuid() or 1000


NEKO_ARM = "3.1.6"   # the Neko base of an ARM computer; every other one keeps the Containerfile's


def on_arm() -> bool:
    return os.uname().machine in ("aarch64", "arm64")


def build_worker(**popen) -> subprocess.Popen:
    """Start building the browser image. Docker goes through compose, which is always there: `docker build` needs the buildx plugin."""
    # CHROME_REFRESH: the Containerfile's Chrome upgrade layer runs again once a day instead of coming from the cache, so
    # a rebuild brings the current stable Chrome (#49: a cached image was 7 majors behind)
    args = {"CHROME_REFRESH": time.strftime("%Y-%m-%d"), "WORKER_UID": str(worker_uid())}
    if on_arm():
        args["NEKO"] = NEKO_ARM
    if engine() == "podman":
        flags = [x for k, v in args.items() for x in ("--build-arg", f"{k}={v}")]
        return subprocess.Popen(["podman", "build", "-t", WORKER_IMAGE, *flags, str(CODE / "worker")], **popen)
    spec = {"services": {"worker": {"image": WORKER_IMAGE, "build": {
        "context": str(CODE / "worker"), "dockerfile": "Containerfile", "args": args}}}}
    with tempfile.TemporaryFile("w+") as f:   # JSON is YAML
        json.dump(spec, f)
        f.seek(0)
        return subprocess.Popen([*compose_cmd(), "-p", PROJECT, "-f", "-", "--progress", "plain", "build", "worker"], stdin=f, **popen)


def remember_replaced(old: str | None, tag: str) -> None:
    """A rebuild of `tag` left the previous image untagged (`<none>`): note it, so the sweep removes it once no
    container runs it any more (running workers keep their image until recreated). Only images WE replaced: another
    project on the same engine keeps its own."""
    import json
    new = image_id(tag)
    if not old or old == new:
        return
    try:
        ids = json.loads(OLD_IMAGES.read_text())
    except (OSError, ValueError):
        ids = []
    OLD_IMAGES.parent.mkdir(exist_ok=True)
    OLD_IMAGES.write_text(json.dumps(sorted(set(ids) | {old})))


def prune_replaced() -> list[str]:
    """Remove the replaced images nothing runs any more; keep the others noted for a later sweep."""
    import json
    try:
        ids = json.loads(OLD_IMAGES.read_text())
    except (OSError, ValueError):
        return []
    removed, keep = [], []
    for i in ids:
        if image_id(i) is None:
            continue
        if subprocess.run([engine(), "ps", "-a", "-q", "--filter", f"ancestor={i}"], capture_output=True, text=True).stdout.strip():
            keep.append(i)
        elif subprocess.run([engine(), "rmi", i], capture_output=True).returncode == 0:
            removed.append(i[:12])
        else:
            keep.append(i)
    OLD_IMAGES.write_text(json.dumps(keep))
    return removed


def worker_mem_limit() -> str:
    """Each worker's memory cap for compose (`4g` by default): WORKER_MEM_LIMIT, a number and a unit (512m, 6g)."""
    value = (os.environ.get("WORKER_MEM_LIMIT") or "").strip().lower()
    return value if re.fullmatch(r"\d+(\.\d+)?[kmg]", value) else "4g"


# ---- the browser's timezone is the one of the IP it leaves through (#53) ---------------------------------------------
# A zone that does not match the exit IP is a classic proxy or VPN tell: the machine's line was four hours ahead of Paris
# while every worker said Europe/Paris. A worker on the proxy leaves from the country picked in Undercover (COUNTRY_TZ,
# PROXY_TZ to change; Europe/Paris with no country); every other one from this machine's line: the zone of that IP, looked up
# once and kept in SHARED (one IP for every instance of the machine), or WORKER_TZ when it is set. Fixed once decided: a
# profile keeps its zone for its whole life, a later change of the IP's geolocation only makes `admin doctor` say so.
DEFAULT_TZ = "Europe/Paris"
# The zone of the country a proxied browser opens pages from (Undercover writes it in PROXY_PARAMS, __cr.us): the main zone
# of each country in the page's list (ui.js COUNTRIES). No country picked: DEFAULT_TZ. The test checks the list is covered.
COUNTRY_TZ = {
    "AD": "Europe/Andorra", "AE": "Asia/Dubai", "AF": "Asia/Kabul", "AG": "America/Antigua", "AI": "America/Anguilla",
    "AL": "Europe/Tirane", "AM": "Asia/Yerevan", "AO": "Africa/Luanda", "AR": "America/Argentina/Buenos_Aires", "AS": "Pacific/Pago_Pago",
    "AT": "Europe/Vienna", "AU": "Australia/Sydney", "AW": "America/Aruba", "AZ": "Asia/Baku", "BA": "Europe/Sarajevo",
    "BB": "America/Barbados", "BD": "Asia/Dhaka", "BE": "Europe/Brussels", "BF": "Africa/Ouagadougou", "BG": "Europe/Sofia",
    "BH": "Asia/Bahrain", "BI": "Africa/Bujumbura", "BJ": "Africa/Porto-Novo", "BM": "Atlantic/Bermuda", "BN": "Asia/Brunei",
    "BO": "America/La_Paz", "BR": "America/Sao_Paulo", "BS": "America/Nassau", "BT": "Asia/Thimphu", "BW": "Africa/Gaborone",
    "BY": "Europe/Minsk", "BZ": "America/Belize", "CA": "America/Toronto", "CD": "Africa/Kinshasa", "CF": "Africa/Bangui",
    "CG": "Africa/Brazzaville", "CH": "Europe/Zurich", "CI": "Africa/Abidjan", "CL": "America/Santiago", "CM": "Africa/Douala",
    "CN": "Asia/Shanghai", "CO": "America/Bogota", "CR": "America/Costa_Rica", "CU": "America/Havana", "CV": "Atlantic/Cape_Verde",
    "CW": "America/Curacao", "CY": "Asia/Nicosia", "CZ": "Europe/Prague", "DE": "Europe/Berlin", "DJ": "Africa/Djibouti",
    "DK": "Europe/Copenhagen", "DM": "America/Dominica", "DO": "America/Santo_Domingo", "DZ": "Africa/Algiers", "EC": "America/Guayaquil",
    "EE": "Europe/Tallinn", "EG": "Africa/Cairo", "ER": "Africa/Asmara", "ES": "Europe/Madrid", "ET": "Africa/Addis_Ababa",
    "FI": "Europe/Helsinki", "FJ": "Pacific/Fiji", "FM": "Pacific/Pohnpei", "FO": "Atlantic/Faroe", "FR": "Europe/Paris",
    "GA": "Africa/Libreville", "GB": "Europe/London", "GD": "America/Grenada", "GE": "Asia/Tbilisi", "GF": "America/Cayenne",
    "GH": "Africa/Accra", "GI": "Europe/Gibraltar", "GL": "America/Nuuk", "GM": "Africa/Banjul", "GN": "Africa/Conakry",
    "GP": "America/Guadeloupe", "GQ": "Africa/Malabo", "GR": "Europe/Athens", "GT": "America/Guatemala", "GU": "Pacific/Guam",
    "GW": "Africa/Bissau", "GY": "America/Guyana", "HK": "Asia/Hong_Kong", "HN": "America/Tegucigalpa", "HR": "Europe/Zagreb",
    "HT": "America/Port-au-Prince", "HU": "Europe/Budapest", "ID": "Asia/Jakarta", "IE": "Europe/Dublin", "IL": "Asia/Jerusalem",
    "IM": "Europe/Isle_of_Man", "IN": "Asia/Kolkata", "IQ": "Asia/Baghdad", "IR": "Asia/Tehran", "IS": "Atlantic/Reykjavik",
    "IT": "Europe/Rome", "JE": "Europe/Jersey", "JM": "America/Jamaica", "JO": "Asia/Amman", "JP": "Asia/Tokyo",
    "KE": "Africa/Nairobi", "KG": "Asia/Bishkek", "KH": "Asia/Phnom_Penh", "KI": "Pacific/Tarawa", "KM": "Indian/Comoro",
    "KN": "America/St_Kitts", "KR": "Asia/Seoul", "KW": "Asia/Kuwait", "KY": "America/Cayman", "KZ": "Asia/Almaty",
    "LA": "Asia/Vientiane", "LB": "Asia/Beirut", "LC": "America/St_Lucia", "LI": "Europe/Vaduz", "LK": "Asia/Colombo",
    "LR": "Africa/Monrovia", "LS": "Africa/Maseru", "LT": "Europe/Vilnius", "LU": "Europe/Luxembourg", "LV": "Europe/Riga",
    "LY": "Africa/Tripoli", "MA": "Africa/Casablanca", "MC": "Europe/Monaco", "MD": "Europe/Chisinau", "ME": "Europe/Podgorica",
    "MG": "Indian/Antananarivo", "MH": "Pacific/Majuro", "MK": "Europe/Skopje", "ML": "Africa/Bamako", "MM": "Asia/Yangon",
    "MN": "Asia/Ulaanbaatar", "MO": "Asia/Macau", "MQ": "America/Martinique", "MR": "Africa/Nouakchott", "MS": "America/Montserrat",
    "MT": "Europe/Malta", "MU": "Indian/Mauritius", "MV": "Indian/Maldives", "MW": "Africa/Blantyre", "MX": "America/Mexico_City",
    "MY": "Asia/Kuala_Lumpur", "MZ": "Africa/Maputo", "NA": "Africa/Windhoek", "NC": "Pacific/Noumea", "NE": "Africa/Niamey",
    "NG": "Africa/Lagos", "NI": "America/Managua", "NL": "Europe/Amsterdam", "NO": "Europe/Oslo", "NP": "Asia/Kathmandu",
    "NR": "Pacific/Nauru", "NZ": "Pacific/Auckland", "OM": "Asia/Muscat", "PA": "America/Panama", "PE": "America/Lima",
    "PF": "Pacific/Tahiti", "PG": "Pacific/Port_Moresby", "PH": "Asia/Manila", "PK": "Asia/Karachi", "PL": "Europe/Warsaw",
    "PR": "America/Puerto_Rico", "PS": "Asia/Gaza", "PT": "Europe/Lisbon", "PW": "Pacific/Palau", "PY": "America/Asuncion",
    "QA": "Asia/Qatar", "RE": "Indian/Reunion", "RO": "Europe/Bucharest", "RS": "Europe/Belgrade", "RU": "Europe/Moscow",
    "RW": "Africa/Kigali", "SA": "Asia/Riyadh", "SB": "Pacific/Guadalcanal", "SC": "Indian/Mahe", "SD": "Africa/Khartoum",
    "SE": "Europe/Stockholm", "SG": "Asia/Singapore", "SI": "Europe/Ljubljana", "SK": "Europe/Bratislava", "SL": "Africa/Freetown",
    "SM": "Europe/San_Marino", "SN": "Africa/Dakar", "SO": "Africa/Mogadishu", "SR": "America/Paramaribo", "SS": "Africa/Juba",
    "ST": "Africa/Sao_Tome", "SV": "America/El_Salvador", "SX": "America/Lower_Princes", "SY": "Asia/Damascus", "SZ": "Africa/Mbabane",
    "TC": "America/Grand_Turk", "TD": "Africa/Ndjamena", "TG": "Africa/Lome", "TH": "Asia/Bangkok", "TJ": "Asia/Dushanbe",
    "TL": "Asia/Dili", "TM": "Asia/Ashgabat", "TN": "Africa/Tunis", "TO": "Pacific/Tongatapu", "TR": "Europe/Istanbul",
    "TT": "America/Port_of_Spain", "TV": "Pacific/Funafuti", "TW": "Asia/Taipei", "TZ": "Africa/Dar_es_Salaam", "UA": "Europe/Kyiv",
    "UG": "Africa/Kampala", "US": "America/New_York", "UY": "America/Montevideo", "UZ": "Asia/Tashkent", "VA": "Europe/Vatican",
    "VC": "America/St_Vincent", "VE": "America/Caracas", "VG": "America/Tortola", "VI": "America/St_Thomas", "VN": "Asia/Ho_Chi_Minh",
    "VU": "Pacific/Efate", "WS": "Pacific/Apia", "YE": "Asia/Aden", "YT": "Indian/Mayotte", "ZA": "Africa/Johannesburg",
    "ZM": "Africa/Lusaka", "ZW": "Africa/Harare",
}
EXIT_TZ_FILE = SHARED / "exit-tz.json"   # {tz, ip: decided once; seen_tz, seen_ip, seen_at: the last lookup}
EXIT_TZ_TTL = 6 * 3600   # seconds between two lookups
_TZ_NAME = re.compile(r"[A-Za-z][A-Za-z0-9_+-]*(?:/[A-Za-z0-9_+-]+){0,2}")   # an IANA name: it ends up in the compose file


def tz_name(value) -> str:
    """The zone name when it looks like an IANA one (America/New_York, America/Argentina/Buenos_Aires, UTC), else ''."""
    value = str(value or "").strip()
    return value if _TZ_NAME.fullmatch(value) else ""


def exit_tz_state() -> dict:
    try:
        data = json.loads(EXIT_TZ_FILE.read_text())
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def stealth_enabled() -> bool:
    """The opt-in stealth mode (STEALTH=1): human-like automation and fingerprint variation. Off by default."""
    load_env()
    return (os.environ.get("STEALTH") or "").strip().lower() in ("1", "true", "on", "yes")


def bypass_enabled() -> bool:
    """« Finish without asking » in Settings (BYPASS_APPROVALS=1): what a new task starts with. Off by default. For one task: finishes()."""
    from .final_words import bypass
    from .settings import read_env
    global _bypass_ours
    # Read from .env at every call, never remembered: turning it off in Settings stops a run already under way at its next
    # command. Copied into the environment for what reads it there (final_words, bin/browser-attach).
    if os.environ.get(BYPASS) in (None, _bypass_ours):
        _bypass_ours = read_env(ENV_FILE).get(BYPASS)
        if _bypass_ours is None:
            os.environ.pop(BYPASS, None)
        else:
            os.environ[BYPASS] = _bypass_ours
    return bypass()


def finishes(con, task_id: int) -> bool:
    """« Finish without asking » for one task: may its agent make the final click (publish, send, buy, delete) itself? The
    task's own choice, read from the database at every call (turned off while it runs, the next command stops before the
    click); a task older than the choice follows Settings. Also said in the environment, for what reads the rule there
    (final_words, bin/browser-attach): only for the process that drives this task."""
    global _bypass_ours
    row = con.execute("select autofinish from tasks where id=?", (task_id,)).fetchone()
    if row is None or row["autofinish"] is None:
        return bypass_enabled()
    _bypass_ours = os.environ[BYPASS] = "1" if row["autofinish"] else "0"   # ours: bypass_enabled() reads .env again after it
    return bool(row["autofinish"])


def bypass_from_file() -> bool:
    """The switch in the environment comes from .env: a launched run must not inherit it (it reads .env itself)."""
    return _bypass_ours is not None and os.environ.get(BYPASS) == _bypass_ours


def host_tz() -> str:
    """This machine's own time zone: TZ, else the /etc/localtime link, else empty."""
    env = tz_name(os.environ.get("TZ"))
    if env:
        return env
    try:
        real = str(Path("/etc/localtime").resolve())
        if "zoneinfo/" in real:
            return tz_name(real.split("zoneinfo/", 1)[1])
    except OSError:
        pass
    return ""


def proxy_country() -> str:
    """The country the proxy's pages open from, as Undercover writes it in PROXY_PARAMS (__cr.us;sessttl.120): 'US', or '' for any."""
    found = re.search(r"(?:^|__|;)cr\.([a-z]{2})", os.environ.get("PROXY_PARAMS") or "", re.IGNORECASE)
    return found.group(1).upper() if found else ""


def worker_tz(proxied: bool) -> str:
    """The TZ a worker (and its terminal) gets. No network here: this runs on every compose regeneration.
    Stealth off (default): WORKER_TZ or this machine's time zone. Stealth on: the exit IP's zone for a home worker
    (looked up once, kept), the zone of the country picked in Undercover for a proxied one (Europe/Paris with none)."""
    load_env()
    if not stealth_enabled():
        return tz_name(os.environ.get("WORKER_TZ")) or host_tz() or DEFAULT_TZ
    if proxied:
        return tz_name(os.environ.get("PROXY_TZ")) or COUNTRY_TZ.get(proxy_country(), DEFAULT_TZ)
    return tz_name(os.environ.get("WORKER_TZ")) or tz_name(exit_tz_state().get("tz")) or DEFAULT_TZ


# ---- the language of the browsers, and of the take-over page's translation ------------------------------
LANG_RX = re.compile(r"[a-z]{2,3}(-[A-Z]{2})?")


def user_lang(con=None) -> str:
    """The user's language, "fr-FR": BROWSER_LANG, else the one an instance older than that setting always had, else this
    machine's (LC_ALL, LC_MESSAGES, LANG), else American English. Host side: the back-office container has no locale."""
    load_env()
    asked = (os.environ.get("BROWSER_LANG") or "").strip()
    if LANG_RX.fullmatch(asked):
        return asked
    from . import db
    own = con is None
    try:
        con = con or db.connect(readonly=True)
        r = con.execute("select value from meta where key=?", (db.LANG_KEPT,)).fetchone()
        if r:
            return json.loads(r[0])
    except Exception:
        pass   # no state yet
    finally:
        if own and con:
            con.close()
    said = next((v for v in (os.environ.get(k) for k in ("LC_ALL", "LC_MESSAGES", "LANG")) if v), "")
    m = re.match(r"([a-z]{2,3})(?:_([A-Z]{2}))?(?=[.@]|$)", said)
    return "-".join(p for p in m.groups() if p) if m else "en-US"


def identity_lang(con, r) -> str:
    """The language of this identity's browser: the one of its first start (keep_lang), before it the user's of today. A task's
    copy speaks its profile's; a browser without a profile, today's."""
    from .service import EPHEMERAL
    if r["parent"]:
        p = con.execute("select * from identities where name=?", (r["parent"],)).fetchone()
        return identity_lang(con, p) if p else user_lang(con)
    if r["name"] == EPHEMERAL:
        return user_lang(con)
    return r["lang"] if LANG_RX.fullmatch(r["lang"]) else user_lang(con)


def keep_lang(con, name: str) -> None:
    """At a start: the agent keeps this language from now on (a signed-in account must not see its browser change language)."""
    from .service import EPHEMERAL
    r = con.execute("select * from identities where name=?", (name,)).fetchone()
    owner = r and (r["parent"] or r["name"])
    if owner and owner != EPHEMERAL:
        con.execute("update identities set lang=? where name=? and lang=''", (identity_lang(con, r), owner))
        con.commit()


# ---- the login of a browser's screen (Neko) -----------------------------------------------------------
# Each browser has its own random password, made here. data/neko/PORT.env hands it to the container (never in the generated
# compose file); data/neko/PORT holds what the container really runs with, which is what the links log in with
# (service.novnc_url): a browser created before keeps its old login until it is created again.
# VNC_PASSWORD (.env) replaces them all, and the page then asks for it.

def _private(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")   # 0600 from the start
    with os.fdopen(fd, "w") as f:
        f.write(text)
    os.replace(tmp, path)


def screen_env(port: int) -> Path:
    """The env file with the password of the browser on this port, made the first time."""
    path = DATA / "neko" / f"{port}.env"
    if not path.exists():
        _private(path, f"VNC_PASSWORD={secrets.token_urlsafe(18)}\n")
    return path


# ---- the screen a worker is laid out on ---------------------------------------------------------------
# Every browser on this machine had the same 1920x1080 desktop, the same GPU, the same Chrome, the same fonts:
# fourteen identities reporting one screen is a fleet, not fourteen people. The screen comes from the identity's
# name, so a profile keeps it for its life (a task copy keeps its parent's). WORKER_SCREEN pins one for all.
SCREENS = humanize.SCREENS if humanize else ()
_SCREEN = re.compile(r"^(\d{3,4})x(\d{3,4})$", re.I)


def worker_screen(name: str) -> str:
    """NEKO_DESKTOP_SCREEN of this worker: "1600x900@30". The same seed as bin/humanize.py:cores_for, so the
    screen and the core count of an identity come from one name."""
    load_env()
    value = (os.environ.get("WORKER_SCREEN") or "").strip()
    m = _SCREEN.match(value)
    if m:
        return f"{m.group(1)}x{m.group(2)}@30"
    if not humanize or not humanize.enabled():
        return "1920x1080@30"
    w, h = humanize.variant(name, SCREENS)
    return f"{w}x{h}@30"


def lookup_exit_tz() -> tuple[str, str] | None:
    """(exit IP, its timezone) from a geolocation service, or None. Two services, the second only when the first fails."""
    import urllib.request
    for url, pick in (("https://ipinfo.io/json", lambda d: (d["ip"], d["timezone"])),
                      ("https://ipwho.is/", lambda d: (d["ip"], d["timezone"]["id"]))):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "browsie"})
            with urllib.request.urlopen(req, timeout=6) as r:
                ip, tz = pick(json.load(r))
            if tz_name(tz):
                return str(ip), tz
        except Exception:
            continue
    return None


def refresh_exit_tz(lookup=None, now: float | None = None) -> dict:
    """The reconciler's slow pass: look the exit IP's zone up (at most every EXIT_TZ_TTL) and keep it. The first answer
    becomes `tz`, what the workers get; later answers only go to `seen_*`, which `admin doctor` compares with it.
    Returns the state."""
    now = time.time() if now is None else now
    state = exit_tz_state()
    if not stealth_enabled():
        return state
    if state.get("seen_at") and now - state["seen_at"] < EXIT_TZ_TTL:
        return state
    found = (lookup or lookup_exit_tz)()
    if not found:
        return state   # offline or the services are down: nothing decided, tried again at the next pass
    ip, tz = found
    state.setdefault("tz", tz)
    state.setdefault("ip", ip)
    state.update(seen_tz=tz, seen_ip=ip, seen_at=now)
    EXIT_TZ_FILE.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=EXIT_TZ_FILE.parent, prefix=".exit-tz.")   # atomic: several instances share the file
    with os.fdopen(fd, "w") as f:
        json.dump(state, f)
    os.chmod(tmp, 0o644)   # mkstemp makes it 0600: shared.db next to it is readable by the other users' instances too
    os.replace(tmp, EXIT_TZ_FILE)
    return state


class ComposeDriver:
    def regenerate(self, con) -> None:
        """compose.workers.yaml is derived from the DB: one service + one volume per live identity."""
        rows = con.execute("select * from identities where desired != 'deleted' order by name").fetchall()
        out = ["# GENERATED from the state DB by the reconciler. Do not edit.", "services:" if rows else "services: {}"]
        load_env()
        own_password = bool(os.environ.get("VNC_PASSWORD"))
        from .own_pages import write_policy
        policy = write_policy()
        for f in (DATA / "neko").glob("[0-9]*"):   # a browser that is gone takes its password with it
            if f.name.split(".")[0] not in {str(r["novnc_port"]) for r in rows}:
                f.unlink(missing_ok=True)
        for r in rows:
            # rootless podman: keep-id maps your host uid onto the container's uid 1000, so the profile folder
            # stays yours. Docker: the image is built with your uid (build_worker).
            # Neko starts as root inside the container (its supervisor drops each program to uid 1000): no `user:`.
            podman = engine() == "podman"
            # Docker's own seccomp profile refuses the user namespace Chrome builds its sandbox with: Chrome dies at once (SIGTRAP).
            # worker/seccomp.json is podman's default (containers-common, Apache-2.0), which allows it: no SYS_ADMIN, no --no-sandbox.
            who = ('    userns_mode: "keep-id:uid=1000,gid=1000"' if podman else
                   f"    security_opt: {json.dumps([f'seccomp={CODE / 'worker' / 'seccomp.json'}'])}")
            build = CODE / "worker" if podman else json.dumps({"context": str(CODE / "worker"), "dockerfile": "Containerfile"})
            mux = media_port(r["novnc_port"])
            # WebRTC media rides ONE port (UDP preferred: low latency; TCP as the fallback that crosses
            # `tailscale serve --tcp`), published on the same number inside and out (Neko advertises it). NEKO_NAT1TO1 = the address your browser reaches this host on.
            out += [f"  worker-{r['name']}:", f"    image: {WORKER_IMAGE}", f"    build: {build}", "    shm_size: 2g",
                    # podman caps a container at 2048 tasks (threads count): 48 heavy tabs at once (parallel reads, one
                    # browser context per IP) went over it, Chrome's zygote could not fork and the browser never opened
                    # another tab (2026-10-09). A renderer is about 20-40 threads.
                    "    pids_limit: 16384",
                    # a cap per browser (#29): one runaway page must not take the machine with it (it crashed for want
                    # of RAM, 2026-10 and 2026-11); a busy copy uses ~0.8 GB. WORKER_MEM_LIMIT in .env changes it.
                    f"    mem_limit: {worker_mem_limit()}"]
            # IPv6 off: Neko's UDP mux otherwise tries to bind the link-local fe80:: address and dies ("cannot assign").
            # host GPU for WebGL when there is one (worker/gl-flags: Vulkan on an AMD one, else SwiftShader). Only the render
            # node: podman bakes the device list in at creation, and a whole /dev/dri took card0 with it, which only
            # exists on boots where the OCuLink eGPU comes up; without it every worker failed to start (2026-10-21).
            gpu = ['    devices: ["/dev/dri/renderD128:/dev/dri/renderD128"]'] if Path("/dev/dri/renderD128").exists() else []
            out += gpu + ["    sysctls: [net.ipv6.conf.all.disable_ipv6=1]", who]
            # a task copy shares its relay's socket folder and /files with its terminal: `:z` (shared label), `:Z`
            # would make them private to one container and the other would get EACCES
            term = has_terminal(r)
            tz = worker_tz(bool(r["proxy"]))   # the exit IP's zone for a home worker, France for the proxy's
            relay = f", \"{relay_dir(r['name'])}:/relay:z\", \"{relay_dir(r['name']) / 'files'}:/files:z\"" if term else ""
            out += [f"    ports: [\"127.0.0.1:{r['cdp_port']}:9223\", \"127.0.0.1:{r['novnc_port']}:8080\", \"127.0.0.1:{mux}:{mux}\", \"127.0.0.1:{mux}:{mux}/udp\"]",
                    f"    volumes: [\"{PROFILES_DIR / r['name']}:/profile:Z\", \"{policy}:/etc/opt/chrome/policies/managed/own-pages.json:ro,z\"{relay}]",
                    *([] if own_password else [f"    env_file: [\"{screen_env(r['novnc_port'])}\"]"]),
                    "    environment: [" + ("VNC_PASSWORD, " if own_password else "") + "PUBLIC_BASE, \"PROFILE_NAME=" + r["name"] + "\", "
                    f"\"TZ={tz}\", \"WORKER_LANG={identity_lang(con, r)}\", "
                    f"\"NEKO_DESKTOP_SCREEN={worker_screen(r['name'])}\", "
                    f"\"NEKO_WEBRTC_TCPMUX={mux}\", \"NEKO_WEBRTC_UDPMUX={mux}\", \"NEKO_WEBRTC_NAT1TO1=${{NEKO_NAT1TO1:-127.0.0.1}}\""
                    # a proxied profile: the credentials pass by NAME (values stay in .env), the port is this worker's
                    + (f", PROXY_HOST, PROXY_USER, PROXY_PASS, \"PROXY_PORT={proxy_port(r['cdp_port'])}\", "
                       f"\"PROXY_PARAMS={os.environ.get('PROXY_PARAMS', '')}\", "
                       f"\"RELAY_BLOCK_HOSTS={os.environ.get('RELAY_BLOCK_HOSTS', '')}\"" if r["proxy"] else "")
                    + (", \"RELAY_SOCK=/relay/relay.sock\"" if term else "")
                    + "]",
                    "    restart: unless-stopped"]
            if term:
                out += self._terminal(r["name"], tz)
        WORKERS_FILE.write_text("\n".join(out) + "\n")

    @staticmethod
    def _terminal(name: str, tz: str) -> list[str]:
        """The task's terminal: no network (no route, no DNS), so a command that ignores the proxy settings fails
        instead of leaving through this machine. socat turns the relay's socket into 127.0.0.1:3128 for the tools that
        honour HTTP(S)_PROXY. Nothing of the host is mounted but the relay's folder and a neutral /etc/hosts (the
        engine's names the LAN IP); /work is in memory, as long as the task; no proxy credentials (the relay adds
        them). Same image as the worker (curl, wget, python3, socat): no build."""
        proxy = "http://127.0.0.1:3128"
        who = ['    userns_mode: "keep-id:uid=1000,gid=1000"'] if engine() == "podman" else []
        return [f"  term-{name}:", f"    image: {WORKER_IMAGE}", "    network_mode: none", "    hostname: localhost",
                *who, f'    user: "{worker_uid()}:1000"',
                '    entrypoint: ["socat", "TCP-LISTEN:3128,bind=127.0.0.1,reuseaddr,fork", "UNIX-CONNECT:/relay/relay.sock"]',
                "    working_dir: /work",
                f'    environment: ["HOME=/work", "TZ={tz}", "HTTP_PROXY={proxy}", "HTTPS_PROXY={proxy}", '
                f'"http_proxy={proxy}", "https_proxy={proxy}", "NO_PROXY=", "no_proxy="]',
                f"    volumes: [\"{relay_dir(name)}:/relay:z\", \"{relay_dir(name) / 'files'}:/files:z\", "
                f"\"{relay_dir(name) / 'hosts'}:/etc/hosts:ro,z\"]",
                "    cap_drop: [ALL]", "    security_opt: [no-new-privileges]", "    read_only: true", "    tmpfs: [/tmp, \"/work:mode=1777\"]",
                "    pids_limit: 512", "    mem_limit: 2g", "    restart: unless-stopped"]

    @staticmethod
    def _terminal_dirs(name: str) -> None:
        (relay_dir(name) / "files").mkdir(parents=True, exist_ok=True)
        # never through a link the terminal could have put there (/relay is read-write in it): a fresh file
        hosts = relay_dir(name) / "hosts"
        hosts.unlink(missing_ok=True)
        fd = os.open(hosts, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644)
        with os.fdopen(fd, "w") as f:
            f.write(HOSTS)

    def up_terminal(self, name: str) -> str | None:
        """Start the task copy's terminal (its worker must be up: the relay lives there); its container id."""
        self._terminal_dirs(name)
        p = self._compose("up", "-d", f"term-{name}")
        if p.returncode:
            raise RuntimeError((p.stderr or p.stdout).strip()[-400:] or "compose up failed")
        return self.terminal_id(name)

    def _compose(self, *args: str) -> subprocess.CompletedProcess:
        load_env()
        return subprocess.run(own_scope() + compose_cmd() + [*pod_args()] + compose_files() + list(args), cwd=HOME, capture_output=True,
                              text=True)

    def states(self) -> dict[str, str]:
        # this instance's containers only: another instance or project on the same engine has its own worker-* services
        out = subprocess.run([engine(), "ps", "-a", "--filter", f"label=com.docker.compose.project={PROJECT}",
                              "--format", label_format("com.docker.compose.service") + " {{.State}}"],
                             capture_output=True, text=True).stdout
        res = {}
        for line in out.splitlines():
            svc, _, st = line.partition(" ")
            if svc.startswith("worker-"):
                res[svc[len("worker-"):]] = "running" if st.strip().lower().startswith(("running", "up")) else "stopped"
        return res

    def up(self, con, name: str) -> None:
        (PROFILES_DIR / name).mkdir(parents=True, exist_ok=True)
        row = con.execute("select proxy, parent, novnc_port from identities where name=?", (name,)).fetchone()
        if row and has_terminal(row):
            self._terminal_dirs(name)
        term = bool(row) and has_terminal(row) and bool(self.terminal_id(name, running=False))   # started on first use
        keep_lang(con, name)
        self.regenerate(con)
        mine = os.environ.get("VNC_PASSWORD")
        want = mine or (screen_env(row["novnc_port"]).read_text().strip().partition("=")[2] if row else None)
        has = self._screen_password(name)
        # compose does not see a value passed by name change, nor the content of an env_file: the browser kept its old password and its
        # link stopped on Neko's own login page (2027-01-02, data/neko/*.env made again). "" = the old fixed login, its link still works.
        if want and has not in (None, want) and (mine or has):
            self.remove(name, purge=False)
        # build only when the image is missing: no network/rebuild delay on every restart (`admin build` refreshes it)
        have = image_id(WORKER_IMAGE) is not None
        if have and row and row["proxy"] and not image_knows_proxy():
            # an image older than the proxy feature ignores PROXY_* and Chrome would leave through this machine's IP
            raise RuntimeError("worker image predates the residential proxy: run `admin build`, then start the profile")
        services = [f"worker-{name}"] + ([f"term-{name}"] if term else [])
        if not have:
            made = build_worker(stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            said = made.communicate()[0]
            if made.returncode:
                raise RuntimeError("the browser image could not be built: " + said.strip()[-400:])
        p = self._compose("up", "-d", *services)
        err = p.stderr or p.stdout
        if p.returncode and "no such file" in err and ("overlay-containers" in err or "mounting storage" in err):
            # after a reboot podman kept a record whose storage was gone ("Exited 292 years ago"): every `up` failed,
            # on lstat (2026-10-08) or on the overlay mount (2026-11-02). The profile lives in its bind-mounted
            # folder, so drop the record and retry.
            self.remove(name, purge=False)
            p = self._compose("up", "-d", *services)
        if p.returncode:
            raise RuntimeError((p.stderr or p.stdout).strip()[-400:] or "compose up failed")
        self._note_password(con, name)

    def _screen_password(self, name: str) -> str | None:
        """The password this browser's container was made with: "" = none (the old fixed login), None = no container."""
        ids = self._ids(name)
        said = subprocess.run([engine(), "inspect", "--format", "{{json .Config.Env}}", *ids[:1]], capture_output=True, text=True).stdout if ids else ""
        try:
            return dict(e.split("=", 1) for e in json.loads(said) if "=" in e).get("VNC_PASSWORD") or ""
        except (ValueError, TypeError):
            return None

    def _note_password(self, con, name: str) -> None:
        """Write down the password this browser's screen really runs with (data/neko/PORT), empty when it is one the user chose
        (today's or an earlier one: never in a link)."""
        now = self._screen_password(name)
        if now is None:
            return
        port = con.execute("select novnc_port from identities where name=?", (name,)).fetchone()["novnc_port"]
        here, ours = DATA / "neko" / str(port), DATA / "neko" / f"{port}.env"
        if not now:   # created before: still the old fixed login
            here.unlink(missing_ok=True)
        else:
            _private(here, now if ours.exists() and ours.read_text().strip() == f"VNC_PASSWORD={now}" else "")

    def reachable(self, ports: list[int]) -> bool:
        """True when every published host port accepts a connection (a running container whose port
        forwarder died is running but unusable)."""
        import socket
        for port in ports:
            try:
                socket.create_connection(("127.0.0.1", port), timeout=2).close()
            except OSError:
                return False
        return True

    def recreate(self, con, name: str) -> None:
        self.remove(name, purge=False)
        self.up(con, name)

    def heal_backoffice(self, port: int = BACKOFFICE_PORT, force: bool = False) -> str | None:
        """The back-office is a compose service too: same failure mode (container up, port forwarder dead).
        `force`: recreate it anyway, on the environment of this process (a setting compose passes to it changed)."""
        if not (DATA / "backoffice.enabled").exists():
            return None
        if not force and self.reachable([port]):
            return "ok"
        ids = subprocess.run([engine(), "ps", "-aq", *project_filter("backoffice")], capture_output=True, text=True).stdout.split()
        if ids:
            subprocess.run([engine(), "rm", "-f", *ids], capture_output=True)
        p = self._compose("up", "-d", "backoffice")
        return "recreated" if p.returncode == 0 else "failed: " + (p.stderr or p.stdout).strip()[-200:]

    def _ids(self, name: str) -> list[str]:
        """The worker's container and its terminal's, if any: they live and die together."""
        return [i for svc in (f"worker-{name}", f"term-{name}")
                for i in subprocess.run([engine(), "ps", "-aq", *project_filter(svc)], capture_output=True, text=True).stdout.split()]

    def terminal_id(self, name: str, running: bool = True) -> str | None:
        ids = subprocess.run([engine(), "ps", "-q", *([] if running else ["-a"]), *project_filter(f"term-{name}")],
                             capture_output=True, text=True).stdout.split()
        return ids[0] if ids else None

    def terminals(self) -> list[str]:
        """Names of the workers that have a terminal container (stray ones included), this instance only."""
        out = subprocess.run([engine(), "ps", "-a", "--filter", f"label=com.docker.compose.project={PROJECT}",
                              "--format", label_format("com.docker.compose.service")], capture_output=True, text=True).stdout
        return [s[len("term-"):] for s in out.split() if s.startswith("term-")]

    def _last_proxy_read(self, name: str) -> None:
        """The relay's counter goes with its container: read it before a stop or a removal, which it never prevents."""
        try:
            ids = subprocess.run([engine(), "ps", "-q", *project_filter(f"worker-{name}")],
                                 capture_output=True, text=True, timeout=5).stdout.split()
            if ids:   # the worker only, and running: its terminal also reaches /stats, direct traffic included
                count_proxy_use(engine(), ids[0], name)
        except Exception as exc:
            print(f"{name}: last proxy usage not counted ({type(exc).__name__})", flush=True)

    def stop(self, name: str) -> None:
        ids = self._ids(name)
        if ids:
            self._last_proxy_read(name)
            subprocess.run([engine(), "stop", *ids], capture_output=True)

    def remove(self, name: str, purge: bool) -> None:
        ids = self._ids(name)
        if ids:
            self._last_proxy_read(name)
            subprocess.run([engine(), "rm", "-f", *ids], capture_output=True)
        if purge:
            shutil.rmtree(PROFILES_DIR / name, ignore_errors=True)
            shutil.rmtree(relay_dir(name), ignore_errors=True)


DRIVERS: dict[str, Driver] = {"compose": ComposeDriver()}
