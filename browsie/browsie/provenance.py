"""Who created a task (#109): `tasks.created_by`, one short stored key, translated to words only where it is shown.

    backoffice          the page (POST /api/tasks without anything else said)
    telegram            the bot's menu or a text sent to it
    schedule:<id>       a schedule fired it (schedule.py)
    watch               a watched login went (reconciler.reconnect_task)
    unit:<name>         a systemd service of this machine: a timer, a routine (`unit:ia-contenu-stats-jour`, `unit:perf-prod`)
    routine:<id>        a caller that names itself (BROWSIE_CREATED_BY=routine:<id>, or `admin task add --by`)
    run:<task id>       a « Lancer avec » run on that task (BROWSIE_LAUNCHED): the reconciler's unit started it, it is not a timer
    api                 an API client that did not say who it is (the page says `backoffice`; the dashboard should say `dashboard`)
    session:<8 hex>     a Claude session at a terminal (CLAUDE_CODE_SESSION_ID)
    mcp:<client>        an AI of the user's own connected through MCP (mcp_server.py): `mcp:claude-ai` is Claude Desktop
    terminal            anything else typed or run in a shell
    ''                  not known: every task made before this column existed, except those a schedule or one old timer
                        recorded in their own words

`admin task add --by X` wins; then the variable BROWSIE_CREATED_BY (a caller that cannot change its command line,
Routines for one); then a launched run; then the systemd service the process runs in (/proc/self/cgroup: no caller has to
cooperate, no unit name is written here); then a Claude session; then `terminal`. `deduce()` is a pure function of its inputs: a test
passes the environment and the cgroup text, never this machine's.
"""
import os
import re
from pathlib import Path

ENV = "BROWSIE_CREATED_BY"
MAX = 64
# families the back-office offers as a filter (the part before ':'): the value after it is the detail
FAMILIES = ("backoffice", "telegram", "schedule", "unit", "routine", "run", "session", "api", "watch", "mcp", "terminal")
SESSION_RX = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")
UNIT_RX = re.compile(r"([^/]+)\.service$")
SESSION_MANAGER_RX = re.compile(r"^(user@\d+|user-runtime-dir@\d+|session-\w+|init)$")   # the user's own manager, not a unit


class BadValue(ValueError):
    pass


def normalize(value: str) -> str:
    """A stored key from whatever a caller wrote: trimmed, lower case, only letters, digits and `. _ - : @ /`.
    BadValue when nothing is left (a caller that names itself with punctuation only)."""
    v = re.sub(r"[^a-z0-9._:@/-]+", "-", (value or "").strip().lower()).strip("-")[:MAX].strip("-")
    if not v:
        raise BadValue(f"not a valid source: {value!r} (letters, digits and . _ - : @ /, e.g. routine:ia-stats)")
    return v


def family(value: str) -> str:
    """`unit:ia-stats` -> `unit`; `terminal` -> `terminal`; '' -> ''."""
    return (value or "").split(":", 1)[0]


def detail(value: str) -> str:
    return (value or "").split(":", 1)[1] if ":" in (value or "") else ""


def unit_of(cgroup: str) -> str:
    """The systemd service a process runs in, from the text of /proc/self/cgroup, '' when it is not in one (a terminal's
    scope, a tmux or an app scope). Only the deepest part counts: a service started inside the user manager ends in
    `<name>.service`, a shell in `<name>.scope`."""
    for line in (cgroup or "").splitlines():
        path = line.split(":", 2)[-1].strip()   # cgroup v2: "0::/user.slice/…"
        last = path.rstrip("/").rsplit("/", 1)[-1]
        m = UNIT_RX.search(last)
        if m and not SESSION_MANAGER_RX.match(m.group(1)):
            return m.group(1)
    return ""


def deduce(env: dict, cgroup: str = "") -> str:
    """The source of a task a command line creates, when it did not say (`--by`)."""
    named = (env.get(ENV) or "").strip()
    if named:
        try:
            return normalize(named)
        except BadValue:
            pass   # a variable that is only punctuation says nothing: go on to what can be seen
    run = (env.get("BROWSIE_LAUNCHED") or "").strip()
    if run.isdigit():   # before the unit: the reconciler's service started this run, it is not what made the task
        return f"run:{int(run)}"
    unit = unit_of(cgroup)
    if unit:
        return normalize(f"unit:{unit}")
    sid = (env.get("CLAUDE_CODE_SESSION_ID")
           or env.get("ANTIGRAVITY_ROOT_CONVERSATION_ID")
           or env.get("ANTIGRAVITY_CONVERSATION_ID")
           or "")
    if SESSION_RX.fullmatch(sid):
        return f"session:{sid[:8]}"
    return "terminal"


def from_environment() -> str:
    """deduce() on this process (the CLI's way)."""
    try:
        cgroup = Path("/proc/self/cgroup").read_text()
    except OSError:
        cgroup = ""
    return deduce(os.environ, cgroup)


def sql_filter(by: str) -> tuple[str, list]:
    """`select … where <clause>` for « tasks from this source »: a family (`unit`), one key (`unit:ia-stats`) or `unknown`."""
    by = (by or "").strip().lower()
    if by in ("unknown", "none", "-"):
        return "created_by = ''", []
    if ":" in by:
        return "created_by = ?", [by]
    return "(created_by = ? or created_by like ?)", [by, by + ":%"]


def of_source(source: str) -> str:
    """A task made from a request in plain words or a schedule's run: the words the callers use for where the click
    was ('the back-office', 'Telegram', 'the terminal', and the French names older callers still pass)."""
    s = (source or "").strip().lower()
    if s in ("the back-office", "le back-office", "backoffice", "the take-over page", "la page de reprise"):
        return "backoffice"
    if s == "telegram":
        return "telegram"
    return from_environment()
