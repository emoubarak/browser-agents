"""The Telegram bot: the back-office's menu on the phone, and the buttons of a human-step notification.

/menu (or any button) shows one message that changes in place, like the page: the profiles (create, start, stop,
rename, accounts site by site and their bell, delete, give a task) and the tasks (status, duration, result, one
« Run (<remembered engine>) » plus « Other model… », take over a blocked page, « Done », « Skip »,
« Done » (human.actions), « Hand back to the AI » or « Instruction », « Stop », « Delete »). A new task is the page's form: profile or
Ephemeral, what to do, the engine or « Don't run », « When » (now, a date, a repeat: a schedule), the connection
(automatic, my connection, masked IP), who picks the clicks, allowed sites, « In the profile's own browser », « Test, no
notification »; the last engine and profile are remembered. The phone speaks English; typed words still accept the old
French ones (none/aucun, skip/passer, tomorrow/demain, /task and /tache...). The bot mirrors what the page lets you do, not all it
shows: tests/test_parity.py fails on a back-office action with no button here (or no written reason). Any text typed outside a question is a task said in plain
words (orchestrator.py): the PC reads it with the reader of « Settings », the menu shows what it understood (profile,
when, engine, goal) and one tap creates it, « Correct » reads it again with a correction, « Adjust » opens it in the
form; with no reader set up, the text is the goal of a new task, as before. Like the back-office, the bot writes only wishes through service.py and human.py (a profile's
desired state, a task, a launch request, a step done or skipped): the reconciler and launcher.py act on them, the bot
never runs a task or `claude` itself.

What protects a thumb: anything that stops, deletes, ignores or ends asks « Yes / No » first; « Cancel » goes back to
the screen the question came from; a typed text that is refused comes back in the error (a <code> block to copy) with
the question still open; every screen ends with « updated HH:MM » and the PC's health (the reconciler's heartbeat, `meta`
table); a tap or text older than STALE_S (left in Telegram while nobody read the bot) never runs one of those actions.

Raw Bot API (urllib, no library): a framework wants to own the polling loop, and a bot has one reader per machine.
The reader is a thread of the reconciler (start()) that holds a lock in the shared directory and long-polls
getUpdates, so a tap is answered within a second. A button names its instance (`m|<instance>|...`, `ign|<instance>|N`);
an update for another instance goes to shared.db, where that instance's thread takes it. Typed text goes to the
instance that asked the question, else to the reader's (one bot per instance on this machine today: no picker).
Only TELEGRAM_CHAT_ID counts; anything else is dropped silently. A button's data stays under Telegram's 64 bytes
whatever the profile's name (_ref: a long name travels as a short hash) or the number of accounts.
"""
import fcntl
import hashlib
import html
import json
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

from . import db, human, service
from .runtime import BACKOFFICE_PORT, INSTANCE, SHARED, load_env
from .service import Refused

HUMAN = ("login", "captcha", "2fa", "bloque")   # « Done » and « Skip » apply (human.HUMAN_STEPS)
SCHEMA = """
create table if not exists telegram_state (key text primary key, value text not null);
create table if not exists telegram_chats (chat_id text primary key, state text not null default '{}');
create table if not exists telegram_updates (id integer primary key autoincrement, instance text not null,
  payload text not null, at real not null, done integer not null default 0);
create table if not exists telegram_msgs (chat_id text not null, message_id integer not null, at real not null,
  primary key (chat_id, message_id));
create table if not exists ignored_sites (instance text not null, task_id integer not null, site text not null,
  at real not null, primary key (instance, task_id, site));
create table if not exists notified (key text primary key, at real not null);
"""
POLL_S = 3           # getUpdates long-poll: a tap returns at once; idle, the pinned menu is redrawn this often
PAGE = 8             # tasks per screen
STALE_S = 600        # a tap or text older than this (nobody read the bot meanwhile) never stops, deletes or ignores
# The words the phone shows for the stored values (the stored keys stay French: `rapide`, `a_valider`, ...).
DEPTH_NAME = {"rapide": "Quick", "normal": "Normal", "fond": "Thorough"}   # the page's words (ui.js DEPTHS)
DEPTH_FR = {"rapide": "quick (does what is asked, ~10 min)", "normal": "normal (~20 min)",
            "fond": "thorough (every page, real measurements, up to 60 min)"}
EGRESS_NEXT = {"": "home", "home": "backup", "backup": "auto", "auto": "proxy", "proxy": ""}   # what a tap on « Undercover » gives
CRON_PRESETS = [("0 9 * * *", "Every day at 9:00"), ("0 9 * * 1-5", "Monday to Friday at 9:00"), ("0 9 * * 1", "Every Monday at 9:00"),
                ("0 9 1 * *", "1st of every month at 9:00"), ("0 * * * *", "Every hour"), ("*/30 * * * *", "Every 30 minutes")]
RESULT_CUT = 1500    # characters of a result on the task screen; « Full result » sends the rest
NO_RUN = "don't run (waits for the terminal)"   # no engine chosen: the task waits for the terminal
ASK_STATUS = {"creee": "Created", "annulee": "Cancelled"}   # a request read by the PC (orchestrator.py), for the line it ends on
TOO_OLD = "That tap is too old (the PC was not reading the phone): do it again"
MSG_MAX = 4000       # one Telegram message (its limit is 4096)
# the command names stay (the phone's menu and old habits); only what the menu says about them is English. Typed by hand,
# the English names work too (COMMAND_ALIASES).
COMMANDS = [{"command": "menu", "description": "The menu: profiles and tasks"},
            {"command": "tache", "description": "New task"},
            {"command": "taches", "description": "Tasks"},
            {"command": "profils", "description": "Profiles"},
            {"command": "clear", "description": "Delete the other messages, keep the menu"}]
COMMAND_ALIASES = {"/task": "/tache", "/new": "/tache", "/nouvelle": "/tache", "/tasks": "/taches", "/profiles": "/profils"}
TASK_FR = {"en_attente": "waiting", "en_cours": "running", "login": "login needed", "captcha": "captcha",
           "2fa": "2FA code", "a_valider": "ready to send", "a_verifier": "result to check", "bloque": "site blocked",
           "termine": "done", "echec": "failed", "annulee": "cancelled"}   # human.py imports it: keep the name
PROF_FR = {"pending": "waiting", "starting": "starting…", "running": "running", "stopped": "stopped", "sleeping": "asleep",
           "error": "error"}
LAUNCH_FR = {"demandee": "requested", "en_cours": "running", "finie": "finished", "erreur": "failed"}
WISH_FR = {"stop": "Stopping…", "delete": "Deleting…", "termine": "Finishing…"}
ICON = {"en_attente": "⏳", "en_cours": "▶️", "login": "🔑", "captcha": "🧩", "2fa": "🔢", "a_valider": "✋",
        "a_verifier": "🔎", "bloque": "⛔", "termine": "✅", "echec": "❌", "annulee": "🚫",
        "running": "🟢", "starting": "🟡", "pending": "🟡", "stopped": "⚪", "sleeping": "💤", "error": "🔴"}
_STATUS_RX = re.compile(r"(?<![\w/.])(" + "|".join(sorted(TASK_FR, key=len, reverse=True)) + r")(?![\w/.])")
_PLAIN_WORDS = ("login",)   # also an ordinary English word ("the login page"): replaced only where a status stands alone
# taps that stop, delete, skip, end or launch something: refused when the update is older than STALE_S
DESTRUCTIVE = {"tSx", "tDx", "tix", "tVx", "tGx", "tL", "pdk", "pdx", "pp", "cdx", "sN", "sDx", "ac"}   # ee/eo on a task: _apply_engine
PROFILE_ACTIONS = {"p", "ps", "pp", "pd", "pdk", "pdx", "pr", "pa", "paa", "pax", "pw", "pu", "pX", "pR", "nt", "dp"}

# the update being handled: the chat's state (prefs, the list a task was opened from), the chat, its age
_ctx: dict = {"st": {}, "chat": "", "stale": False}


def _shared():
    con = db.shared()
    con.executescript(SCHEMA)
    have = {r[1] for r in con.execute("pragma table_info(telegram_msgs)")}
    for col, typ in (("instance", "text"), ("task_id", "integer"), ("status", "text")):   # a task's notification
        if col not in have:
            try:
                con.execute(f"alter table telegram_msgs add column {col} {typ}")
                con.commit()
            except Exception:   # another process added it between the check and the alter
                pass
    return con


def _api(method: str, body: dict, timeout: float = 10) -> dict:
    req = urllib.request.Request(f"https://api.telegram.org/bot{os.environ['TELEGRAM_BOT_TOKEN']}/{method}",
                                 json.dumps(body).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def _now() -> float:
    return time.time()


def _hm(ts: float) -> str:
    return time.strftime("%H:%M", time.localtime(ts))


MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
WEEKDAY_NAMES = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")


def _stamp(ts: float) -> str:
    """« Sat 21 Nov 14:30 »: English names whatever the machine's locale (strftime follows it), 24 h, as the plan the
    orchestrator reads (orchestrator.when_fr)."""
    t = time.localtime(ts)
    return f"{WEEKDAY_NAMES[t.tm_wday]} {t.tm_mday} {MONTHS[t.tm_mon - 1]} {t.tm_hour:02d}:{t.tm_min:02d}"


def _n(n: int, one: str, many: str | None = None) -> str:
    """« 1 task », « 3 tasks », « 0 tasks »: the number with its word, singular only for exactly one."""
    return f"{n} {one if n == 1 else many or one + 's'}"


def _dur(secs: float) -> str:
    s = max(0, int(secs))
    if s < 60:
        return f"{s} s"
    if s < 3600:
        return f"{s // 60} min"
    if s < 86400:
        h, m = divmod(s // 60, 60)
        return f"{h} h {m:02d}"
    d, h = divmod(s // 3600, 24)
    return f"{d} d {h} h"


def _esc(s) -> str:
    return html.escape(str(s or ""), quote=False)


MD_LINK = re.compile(r"\[([^\]\n]+)\]\((https?://[^\s)]+)\)")


def _rich(s) -> str:
    """A result for an HTML message: escaped, its Markdown links made clickable (`[name](url)` shows as « name »)."""
    return MD_LINK.sub(lambda m: f'<a href="{html.escape(html.unescape(m[2]))}">{m[1]}</a>', _esc(s))



_OLD_DETAIL = ((re.compile(r"^sur (\S+)"), r"on \1"), (re.compile(r"^connexion requise sur "), "login needed on "),
               (re.compile(r"^reprise après connexion \(sur "), "resumed after login (on "),
               (re.compile(r"^reprise après captcha \(sur "), "resumed after captcha (on "),
               (re.compile(r"^reprise après code 2FA \(sur "), "resumed after 2FA code (on "))


def _old_detail(text: str) -> str:
    """A detail written before the English wording (« sur https://… »): the few fixed French beginnings the engine wrote,
    in English; anything else (a model's or his own words) is shown as it is."""
    for rx, rep in _OLD_DETAIL:
        if rx.search(text or ""):
            return rx.sub(rep, text, count=1)
    return text

def fr(msg) -> str:
    """A service message for the phone: the raw stored statuses it quotes (« already termine ») as the words the page shows."""
    s = str(msg)

    def word(m):
        w = m.group(1)
        if w in _PLAIN_WORDS and not re.match(r"\s*(?:[:;,)\]]|$)", s[m.end():]):
            return w
        return TASK_FR[w]
    return _STATUS_RX.sub(word, s)


def _cap(s) -> str:
    """A refusal (written in the middle of a sentence by service.py) as the first line of a message."""
    s = str(s)
    return s[:1].upper() + s[1:]


def _site_error(exc) -> str:
    """autopilot.normalize_sites speaks English (the terminal's language) in its own words: the phone gets this phrasing."""
    s = str(exc)
    m = re.match(r"not a site: '([^']*)'", s)
    if m:
        return f"“{m.group(1)}” is not a site (e.g. example.com)"
    m = re.match(r"'([^']*)' is a public suffix.*amazon\.(\S+)\)", s)
    if m:
        return f"“{m.group(1)}” is a public suffix, not a site: give the site itself (e.g. amazon.{m.group(2)})"
    return "Invalid site (e.g. example.com)"


def _cb(*parts) -> str:
    data = "|".join(["m", INSTANCE, *map(str, parts)])
    if len(data.encode()) > 64:   # Telegram's limit: a truncated name would act on another profile
        raise ValueError(f"callback_data too long: {data}")
    return data


def _btn(text: str, *parts) -> dict:
    return {"text": text, "callback_data": _cb(*parts)}


def link_ok(url: str) -> bool:
    """Whether Telegram takes this URL on a button. It refuses a loopback address (the PC alone could open it anyway)
    and a host without a dot: `http://box` (a bare tailnet name, saved in « Settings » on 2026-11-02) got a 400
    « Wrong HTTP URL » on the menu and on every notification until PUBLIC_BASE had the full name."""
    host = urllib.parse.urlsplit(url or "").hostname or ""
    return bool(host) and "." in host and host != "127.0.0.1" and not host.endswith("localhost")


def _url(text: str, url: str) -> dict | None:
    """A link button, or None when Telegram would refuse it (link_ok)."""
    return {"text": text, "url": url} if link_ok(url) else None


def _key(s: str) -> str:
    return hashlib.blake2b(s.encode(), digest_size=3).hexdigest()


def _ref(name: str) -> str:
    """A profile in a button: its name when short, else `~` + a hash (a name never holds `~`): the data stays under
    64 bytes whatever the name (32 characters at most) and what follows it (a bell's index and site key)."""
    return name if len(name.encode()) <= 12 else "~" + _key(name)


def _deref(con, ref: str) -> str:
    if not ref.startswith("~"):
        return ref
    hits = [r[0] for r in con.execute("select name from identities where parent is null") if _key(r[0]) == ref[1:]]
    if len(hits) != 1:
        raise Refused("Profile not found")
    return hits[0]


def _rows(*rows) -> list[list[dict]]:
    return [[b for b in r if b] for r in rows if r and any(r)]


def ignore_button(tid: int) -> dict:
    data = f"ign|{INSTANCE}|{tid}"
    assert len(data.encode()) <= 64, data
    return {"text": "Skip", "callback_data": data}


from .human import ignored_sites  # noqa: E402,F401  (cli imports it from here)


def ignore(con, tid: int) -> str:
    """The human will not do this task's step: skip that site, go on (human.ignore). Returns the line for the phone."""
    from . import human
    try:
        return f"Task #{tid}: " + human.ignore(con, tid, "Telegram")
    except Refused as exc:
        s = fr(exc)
        return f"{s[0].upper()}{s[1:]}."


# ---- the chat's state: the question waiting for a text, the task being written, what to remember ----------------

def _chat(chat: str) -> dict:
    sh = _shared()
    try:
        r = sh.execute("select state from telegram_chats where chat_id=?", (chat,)).fetchone()
        return json.loads(r[0]) if r else {}
    finally:
        sh.close()


def _save(chat: str, st: dict) -> None:
    sh = _shared()
    try:
        sh.execute("insert or replace into telegram_chats (chat_id, state) values (?, ?)", (chat, json.dumps(st)))
        sh.commit()
    finally:
        sh.close()


# ---- screens: (text, keyboard) ----------------------------------------------------------------------------------

def _engines() -> dict:
    from .launcher import engines
    return engines()


def _label(key: str) -> str:
    """A readable engine name, favorites or catalog picks (`openrouter/...`, `opencode/...`)."""
    hit = _engines().get(key)
    if hit:
        return hit.get("label", key)
    from .launcher import engine_entry
    return (engine_entry(key) or {}).get("label", key or "Claude")


def _short(key: str) -> str:
    return _label(key).removeprefix("Claude ")


def _remembered_engine() -> str:
    """The engine of the « Lancer » button: the last one used from the phone, else the instance's default. « Mon
    Claude » is chosen task by task, never remembered."""
    from .launcher import engine_entry, resume_engine
    eng = _engines()
    k = (_ctx["st"].get("prefs") or {}).get("launch", "")
    if k and (k in eng or engine_entry(k)) and not (eng.get(k) or {}).get("full"):
        return k
    chosen = resume_engine()
    return chosen if chosen in eng else next(iter(eng), "")


def _backoffice() -> str:
    return f"{service.backoffice_base()}/"


def task_url(tid: int) -> str:
    """The task itself in the back-office (the page opens it from its hash)."""
    return f"{_backoffice()}#tasks/{tid}"


def _pname(n: str) -> str:
    return "Ephemeral" if n == service.EPHEMERAL else n


def _profiles(con) -> list[dict]:
    """The profiles a phone may act on: one being deleted is in no picker and no count."""
    return [p for p in service.list_profiles(con) if p["desired"] != "deleted"]


def _profile_row(con, name: str):
    r = con.execute("select * from identities where name=? and parent is null and name != ? and desired != 'deleted'",
                    (name, service.EPHEMERAL)).fetchone()
    if not r:
        raise Refused(f"Profile not found: {name}")
    return next(p for p in service.list_profiles(con) if p["name"] == name)


def _task_row(con, tid: int):
    t = con.execute("select * from tasks where id=?", (tid,)).fetchone()
    if not t:
        raise Refused(f"Task #{tid} not found")
    return t


TODO = (*db.NEEDS_HUMAN, "a_verifier")   # « À traiter », as the back-office counts it (ui.js toTreat)
SEGS = {"todo": ("Needs you", TODO), "open": ("Open", (*db.ACTIVE, "en_attente")),
        "done": ("Finished", tuple(db.DONE)), "all": ("All", None)}   # the back-office's tabs (ui.js SEGS)


def _show_quiet() -> bool:
    """« Hide tests », remembered like the page's switch: hidden by default."""
    return bool((_ctx["st"].get("prefs") or {}).get("show_quiet"))


def _waiting(con, name: str | None = None) -> int:
    q = f"select count(*) from tasks where status in ({','.join('?' * len(db.NEEDS_HUMAN))})"
    return con.execute(q + (" and identity=?" if name else ""), (*db.NEEDS_HUMAN, *([name] if name else []))).fetchone()[0]


def _cooldowns() -> list[dict]:
    """The sites paused after a refusal, machine-wide (shared DB), the longest left first."""
    sh = db.shared(readonly=True)
    try:
        rows = sh.execute("select domain, until, reason from cooldowns where until > ? order by until desc", (_now(),)).fetchall()
    finally:
        sh.close()
    return [dict(r) for r in rows]


def _footer(con) -> str:
    """« maj HH:MM · PC OK »: when this screen was drawn, and whether the PC acts on taps (the reconciler's heartbeat,
    the same source as the page's health banner)."""
    beat = (db.get_meta(con).get("reconciler_beat") or {}).get("value")
    age = _now() - beat if beat else None
    if age is None:
        pc = "⚠️ PC never seen: nothing will start (admin daemon install)"
    elif age > 60:
        pc = f"⚠️ PC silent for {_dur(age)}: nothing will start"
    elif age > 15:
        pc = "PC slow"
    else:
        pc = "PC OK"
    return f"<i>updated {_hm(_now())} · {pc}</i>"


def home(con) -> tuple[str, list]:
    _viewed("home")
    profs = _profiles(con)
    act = con.execute(f"select count(*) from tasks where status in ({','.join('?' * len(db.ACTIVE))})", db.ACTIVE).fetchone()[0]
    wait = con.execute(f"select count(*) from tasks where status in ({','.join('?' * len(TODO))})", TODO).fetchone()[0]
    paused = _cooldowns()
    sched = con.execute("select count(*) from schedules where enabled=1").fetchone()[0]
    text = (f"<b>{_esc(INSTANCE)}</b>\n"
            f"Profiles: {len(profs)} ({sum(p['observed'] == 'running' for p in profs)} running)\n"
            f"Tasks: {act} running" + (f" · <b>{wait} waiting for you</b>" if wait else "")
            + (f"\n⏸ {_n(len(paused), 'site')} paused" if paused else "")
            + f"\n{_footer(con)}")
    return text, _rows([_btn("➕ New task", "nt")],
                       [_btn("👤 Profiles", "pl"), _btn("📋 Tasks", "tl", "open", 0)],
                       [_btn(f"✋ Needs you ({wait})", "tl", "todo", 0)] if wait else None,
                       [_btn(f"🗓 Scheduled ({sched})", "sl")] if sched or con.execute("select 1 from schedules limit 1").fetchone() else None,
                       [_btn(f"⏸ Paused sites ({len(paused)})", "pz")] if paused else None,
                       [_btn("➕ New profile", "np"), _url("🖥 Back-office", _backoffice())])


def paused(con) -> tuple[str, list]:
    _viewed("paused")
    rows = _cooldowns()
    lines = ["<b>Paused sites</b>", "A site that turned us away gets no more steps until its pause ends (for every instance: they share one IP)."]
    kb = []
    for c in rows:
        lines.append(f"• {_esc(c['domain'])} · {_dur(c['until'] - _now())} left" + (f" · {_esc(c['reason'])}" if c["reason"] else ""))
        kb.append([_btn(f"Lift pause: {c['domain']}", "cdc", _key(c["domain"]))])
    if not rows:
        lines.append("None.")
    return "\n".join(lines + [_footer(con)]), kb + [[_btn("← Menu", "h")]]


def _schedule_row(con, sid: int):
    r = con.execute("select * from schedules where id=?", (sid,)).fetchone()
    if not r:
        raise Refused(f"Schedule #{sid} not found")
    return r


def _when_of(r) -> str:
    from .schedule import describe
    return describe(r["cron"]) if r["cron"] else "once, on " + _stamp(r["run_at"] or 0)


def schedules(con) -> tuple[str, list]:
    """The planned tasks, as the page lists them above the tasks: active first, the next one first."""
    _viewed("schedules")
    rows = con.execute("select * from schedules order by enabled desc, coalesce(next_run, 9e18), id").fetchall()
    lines = ["<b>Scheduled tasks</b>"] + ([] if rows else ["None yet. “When” in a new task creates one."])
    kb = [[_btn(f"{'🗓' if r['enabled'] else '⏸'} #{r['id']} {_pname(r['identity'])} · {' '.join(r['goal'].split())[:38]}", "s", r["id"])]
          for r in rows]
    return "\n".join(lines + [_footer(con)]), kb + [[_btn("➕ New task", "nt")], [_btn("← Menu", "h")]]


def schedule_view(con, sid: int) -> tuple[str, list]:
    _viewed("schedule", sid)
    r = _schedule_row(con, sid)
    state = ((f"next: {_stamp(r['next_run'])}" if r["next_run"] else "working it out…")
             if r["enabled"] else ("paused" if r["cron"] else "done"))
    lines = [f"<b>Schedule #{sid}</b> · {_esc(_pname(r['identity']))}", _esc(r["goal"][:600]),
             f"{_esc(_when_of(r))} · {state}",
             f"Run with: {_esc(_label(r['engine'])) if r['engine'] else 'waits for the terminal'}"]
    if r["last_task"]:
        lines.append(f"Last: task #{r['last_task']} · {_n(r['runs'], 'run')}")
    if r["message"]:
        lines.append(f"⚠️ {_esc(r['message'])}")
    lines.append(_footer(con))
    toggle = (_btn("⏸ Pause", "sP", sid) if r["enabled"] else _btn("▶️ Resume" if r["cron"] else "▶️ Turn back on", "sP", sid))
    return "\n".join(lines), _rows([_btn("▶️ Run now", "sN", sid), toggle],
                                   [_btn("📋 Last task", "t", r["last_task"]) if r["last_task"] else None,
                                    _btn("🗑 Delete", "sD", sid)],
                                   [_btn("← Scheduled", "sl"), _btn("🔄", "s", sid)])


def _cooldown_of(key: str) -> dict:
    c = next((c for c in _cooldowns() if _key(c["domain"]) == key), None)
    if not c:
        raise Refused("That pause is already lifted")
    return c


def profiles(con) -> tuple[str, list]:
    _viewed("profiles")
    profs = _profiles(con)
    lines = ["<b>Profiles</b>"] + ([] if profs else ["No profile yet: create the first one."])
    rows = []
    for p in profs:
        w = _waiting(con, p["name"])
        rows.append([_btn(f"{ICON.get(p['observed'], '')} {p['name']} · {PROF_FR.get(p['observed'], p['observed'])}"
                          + (f" · ✋{w}" if w else ""), "p", _ref(p["name"]))])
    return "\n".join(lines + [_footer(con)]), rows + [[_btn("➕ New profile", "np")], [_btn("← Menu", "h")]]


def profile(con, name: str) -> tuple[str, list]:
    _viewed("profile", name)
    p = _profile_row(con, name)
    ref = _ref(name)
    w = _waiting(con, name)
    state = PROF_FR.get(p["observed"], p["observed"]) + ((" → asleep" if p["desired"] == "sleeping" else " → stopped")
                                                         if p["desired"] != "running" and p["observed"] == "running" else "")
    accs = p["account_status"]
    tag = {"ok": "✓ ", "lost": "", "unchecked": "", "extra": "", "new": ""}
    suffix = {"ok": "", "lost": " (logged out?)", "unchecked": "", "extra": " (detected)", "new": " (not signed in yet)"}
    lines = [f"<b>{_esc(name)}</b> · {ICON.get(p['observed'], '')} {state}"]
    if p["notes"]:
        lines.append(_esc(p["notes"]))
    if p["rename_to"]:
        lines.append(f"⏳ Renaming to “{_esc(p['rename_to'])}” in progress…")
    lines.append(_n(p["tasks"], "task") + (f" · {p['active_tasks']} running" if p["active_tasks"] else "")
                 + (f" · <b>{w} waiting for you</b>" if w else ""))
    lines.append("Accounts: " + (", ".join(f"{tag[a['state']]}{_esc(a['site'])}{suffix[a['state']]}{' 🔔' if a.get('watch') else ''}"
                                           for a in accs) or "none known"))
    if p["message"]:
        lines.append(f"⚠️ {_esc(p['message'])}")
    lines.append(_footer(con))
    asleep = p["desired"] == "sleeping"   # en veille: the back-office's wake page starts it and opens its screen
    live = p["observed"] == "running" and not asleep
    stopped = p["observed"] == "stopped" and p["desired"] == "stopped"
    first = ([_url("🖥 Open browser", service.screen_link(name))] if live or asleep
             else [_btn("Starting…", "p", ref)] if p["desired"] == "running" else [_btn("▶️ Start", "ps", ref)])
    bells = [_btn(f"{'🔔' if a.get('watch') else '🔕'} {a['site']}", "pw", ref, i, _key(a["site"]))
             for i, a in enumerate(accs) if a["state"] not in ("unchecked", "extra")]
    # the page's « Déclarer » (a session seen, not declared) and « Se reconnecter » (a declared login gone)
    fixes = [_btn(f"+ Add {a['site']}", "pX", ref, i, _key(a["site"])) for i, a in enumerate(accs) if a["state"] == "extra"]
    fixes += [_btn(f"🔑 Log back in: {a['site']}", "pR", ref, i, _key(a["site"]))
              for i, a in enumerate(accs) if a["state"] == "lost" and (live or asleep)]
    return "\n".join(lines), _rows(first + [_btn("➕ New task", "nt", ref)],
                                   [_btn("📋 Tasks", "tl", "@" + ref, 0), _btn("✏️ Accounts", "pa", ref)],
                                   [None if p["proxy"] else _btn(f"🔀 Undercover: {_undercover(con, p | {'identity': name})}", "pu", ref, p["egress"] or "-")],
                                   *[bells[i:i + 2] for i in range(0, len(bells), 2)],
                                   *[[b] for b in fixes],
                                   [_btn("⏹ Stop", "pp", ref) if p["desired"] in ("running", "sleeping") else None,
                                    _btn("Rename", "pr", ref) if stopped and not p["rename_to"] else None,
                                    _btn("🗑 Delete", "pd", ref)],
                                   [_btn("← Profiles", "pl"), _btn("🔄", "p", ref)])


def accounts(con, name: str) -> tuple[str, list]:
    """The sites this profile has an account on: one button per site to remove it, « + Ajouter » for new ones."""
    _viewed("accounts", name)
    p = _profile_row(con, name)
    ref = _ref(name)
    lines = [f"<b>{_esc(name)}'s accounts</b>", "The sites where this profile has an account (the 🔔 alert is set on the profile card)."]
    lines.append(", ".join(_esc(s) for s in p["accounts"]) if p["accounts"] else "None yet.")
    live = p["observed"] == "running" or p["desired"] == "sleeping"   # a sleeping one wakes for the reconnection
    accs = p["account_status"]
    idx = {a["site"]: i for i, a in enumerate(accs)}
    kb = [[_btn(f"✖ {s}", "pax", ref, _key(s)),
           _btn("🔑 Log back in", "pR", ref, idx[s], _key(s)) if live and s in idx else None] for s in p["accounts"]]
    if p["accounts"] and not live:
        lines.append("<i>“Log back in”: start the profile's browser first.</i>")
    return "\n".join(lines + [_footer(con)]), _rows(*kb, [_btn("+ Add", "paa", ref)], [_btn("← Profile", "p", ref)])


def confirm(question: str, yes: tuple, no: tuple, yes_label: str = "Yes", no_label: str = "No") -> tuple[str, list]:
    """« Yes / No » before anything that stops, deletes, skips or ends: a thumb slips."""
    return question, _rows([_btn(yes_label, *yes), _btn(no_label, *no)])


def delete_confirm(con, name: str) -> tuple[str, list]:
    _profile_row(con, name)
    ref = _ref(name)
    return (f"Delete the profile “<b>{_esc(name)}</b>”?\nIts browser and its saved logins (cookies, accounts) "
            "will be erased.",
            _rows([_btn("Delete", "pdx", ref)],
                  [_btn("No, cancel", "p", ref)]))


def _split(flt: str) -> tuple[str, str]:
    """A list's filter: « seg » or « seg@profile-ref » (older buttons: wait, active, all, @ref)."""
    seg, _, ref = flt.partition("@")
    seg = {"wait": "todo", "active": "open", "": "all"}.get(seg, seg)
    return (seg if seg in SEGS else "all"), ref


def _filter(con, flt: str, quiet: bool | None = None) -> tuple[str, list, str]:
    seg, ref = _split(flt)
    where, args = ["1"], []
    statuses = SEGS[seg][1]
    if statuses:
        where.append(f"status in ({','.join('?' * len(statuses))})")
        args += statuses
    title = "Tasks"
    if ref:
        name = _deref(con, ref)
        where.append("identity=?")
        args.append(name)
        title = f"{_pname(name)}'s tasks"
    if not (_show_quiet() if quiet is None else quiet):
        # like the page: « Hide tests » hides the finished ones only, never a task that is running or waiting for you
        where.append(f"(quiet=0 or status not in ({','.join(repr(s) for s in db.DONE)}))")
    return " and ".join(where), args, title


def tasks(con, flt: str = "all", offset: int = 0) -> tuple[str, list]:
    _viewed("tasks", flt, offset)
    from . import remote
    where, args, title = _filter(con, flt)
    seg, ref = _split(flt)
    n = con.execute(f"select count(*) from tasks where {where}", args).fetchone()[0]
    count = lambda f: con.execute("select count(*) from tasks where {}".format(_filter(con, f)[0]), _filter(con, f)[1]).fetchone()[0]
    tabs = [_btn(f"{'• ' if k == seg else ''}{label} {count(k + ('@' + ref if ref else ''))}", "tl", k + ('@' + ref if ref else ''), 0)
            for k, (label, _) in SEGS.items()]
    hq = 0 if _show_quiet() else con.execute("select count(*) from tasks where {}".format(_filter(con, flt, True)[0]),
                                            _filter(con, flt, True)[1]).fetchone()[0] - n
    rows = con.execute(f"select id, identity, goal, status, launch from tasks where {where} order by id desc limit ? offset ?",
                       (*args, PAGE, offset)).fetchall()
    kb = []
    for t in rows:   # a task waiting for you: « Take over » right in the list, one tap
        row = [_btn(f"{ICON.get(t['status'], '')} #{t['id']} {_pname(t['identity'])} · {' '.join(t['goal'].split())[:40]}", "t", t["id"])]
        if t["status"] in db.NEEDS_HUMAN:
            row.append(_url("📱 Take over", remote.link(t["id"])))
        kb.append(row)
    nav = [_btn("← Newer", "tl", flt, max(0, offset - PAGE)) if offset else None,
           _btn("Older →", "tl", flt, offset + PAGE) if offset + PAGE < n else None]
    owner = _deref(con, ref) if ref else ""
    back = _btn("← Profile", "p", _ref(owner)) if owner and owner != service.EPHEMERAL else _btn("← Menu", "h")
    text = (f"<b>{_esc(title)}</b> · {SEGS[seg][0].lower()} · {n}" + ("" if n else "\nNone.")
            + (f"\n{offset + 1} to {offset + len(rows)} of {n}" if n > PAGE else "")
            + (f"\n<i>{_n(hq, 'test')} hidden</i>" if hq else "") + f"\n{_footer(con)}")
    quiet = _btn("🧪 Hide tests" if _show_quiet() else "🧪 Show tests", "tq", flt)
    return text, _rows(tabs[:2], tabs[2:], *kb, nav, [quiet], [_btn("➕ New task", "nt", _ref(owner) if owner else ""), back])


def _step_site(t) -> str:
    from .human import step_site
    return step_site(t)


def task(con, tid: int) -> tuple[str, list]:
    _viewed("task", tid)
    t = _task_row(con, tid)
    eng, now = _engines(), _now()
    lines = [f"<b>Task #{tid}</b> · {_esc(_pname(t['identity']))}",
             f"{ICON.get(t['status'], '')} {TASK_FR.get(t['status'], t['status'])}" + (f": {_esc(_old_detail(t['detail'])[:300])}" if t["detail"] else ""),
             _esc(t["goal"][:600])]
    end = t["updated_at"] if t["status"] in db.DONE else now
    lines.append(f"⏱ {_dur(end - t['created_at'])} · created {_hm(t['created_at'])} · last change {_hm(t['updated_at'])}")
    if t["launch"] in LAUNCH_FR:
        lines.append(f"Claude: {_label(t['launch_engine'])} {LAUNCH_FR[t['launch']]}")
    if t["followup"]:
        lines.append("💬 An instruction is waiting for its next turn.")
    cut = len(t["result"]) > RESULT_CUT
    if t["result"]:
        lines.append(f"\n<b>Result</b>\n{_rich(t['result'][:RESULT_CUT])}" + ("…" if cut else ""))
    if t["wish"]:
        lines.append("⏳ " + WISH_FR.get(t["wish"], "Request in progress…"))
    lines.append(_footer(con))
    rows = []
    if t["status"] in db.NEEDS_HUMAN:   # what waits for you comes first: one link, phone or PC (remote.py)
        from . import remote, signing
        rows.append([_url("📱 Take over", remote.link(tid))])
        if not t["wish"] and t["status"] in HUMAN:   # done by hand, or skipped (the task goes on without that site)
            rows.append([_btn("✅ Done", "tf", tid), _btn("Skip", "ti", tid)])
        if not t["wish"] and t["status"] == "a_valider":   # the site's own button when the IA named it (human.actions)
            seal = signing.shown(t)
            if seal and t["launch"] not in ("demandee", "en_cours"):
                rows.insert(0, [_btn("✍️ Read and sign", "tG", tid)])
            if signing.busy(t):
                lines.insert(-1, "⏳ Saving your text…" if t["signing"] == "retype" else "⏳ Pressing the button you signed…")
            else:
                rows.append([_btn(f"✅ {remote.actions(t)['done']}", "tV", tid), _btn("Skip", "ti", tid)])
        if not t["wish"]:
            rows.append([_btn(f"💬 {human.SEND_BACK}", "tc", tid)])   # the task « en cours » again, the IA takes it with the text
        if t["status"] == "bloque":
            site = _step_site(t)
            if site and any(c["domain"] == site for c in _cooldowns()):
                rows.append([_btn(f"Lift pause: {site}", "cdc", _key(site))])
    elif t["status"] == "a_verifier" and not t["wish"]:
        rows.append([_btn("✅ Done", "tV", tid)])
    orphan = db.can_resume(t)
    if orphan:
        lines.insert(2, f"⚠️ Nobody is driving this task: no activity for {_dur(now - t['updated_at'])}. “Resume” restarts the AI where it left off.")
    if (t["status"] in db.LAUNCHABLE or orphan) and t["launch"] not in ("demandee", "en_cours") and not t["wish"]:
        verb = "Run" if t["status"] == "en_attente" else "Verify" if t["status"] == "a_verifier" else "Resume"
        k = _remembered_engine()
        rows.append([_btn(f"▶️ {verb} ({_short(k)})", "tL", tid, k) if k else None, _btn("Other model…", "tE", tid)])
    if t["status"] not in db.NEEDS_HUMAN:
        i = con.execute("select name, observed from identities where name=?",
                        (t["identity"] if t["shared"] else t["worker"] or "",)).fetchone()
        if i and t["status"] in db.ACTIVE and i["observed"] == "running":
            from . import remote   # the agent at work (watch.py); not started yet: its screen, or the task for a copy
            rows.append([_url("🖥 Watch live", remote.watch_link(t) or (service.screen_link(i["name"]) if t["shared"] else task_url(tid)))])
    if not t["wish"]:
        rows.append([None if t["status"] in db.NEEDS_HUMAN else _btn("💬 Instruction", "tc", tid),
                     _btn("🗑 Delete", "tD", tid) if t["status"] in db.DONE else _btn("⏹ Stop", "tS", tid)])
    if cut:
        rows.append([_btn("📄 Full result", "tR", tid)])
    lst = _ctx["st"].get("list")
    if lst:
        back = _btn("← List", "tl", *lst)
    elif t["identity"] != service.EPHEMERAL:
        back = _btn("← Profile", "p", _ref(t["identity"]))
    else:
        back = _btn("← Tasks", "tl", "all", 0)
    return "\n".join(lines), _rows(*rows, [_btn("🔄 Refresh", "t", tid), back, _btn("Menu", "h")])


def engines(con, tid: int) -> tuple[str, list]:
    """« Other model… »: every model the page offers (engine_picker), a tap launches the task with it; and
    « Who picks the clicks », set before the launch."""
    t = _task_row(con, tid)
    verb = "Run" if t["status"] == "en_attente" else "Verify" if t["status"] == "a_verifier" else "Resume"
    _, kb = engine_picker(con, _ctx["st"], ["t", tid])
    text = f"<b>Task #{tid}</b>\n{verb} with which model?"
    label = _decision_label(t["decision_engine"])
    text += f"\nClicks picked by: <b>{_esc(label)}</b>"
    kb.insert(-1, [_btn(f"🖱 Who picks the clicks: {label}"[:60], "kP", tid)])
    return text, kb


HARNESS_FR = {"agy": "Antigravity", "claude": "Claude Code", "opencode": "opencode", "pi": "pi, local", "command": "your command"}
CATALOG = {"or": ("openrouter_models", "OpenRouter"), "oc": ("opencode_models", "Opencode")}
PICKS = 10   # catalog matches shown per search


def _eng_label(key: str) -> str:
    """An engine as the « Run with » list names it, with its harness (who drives it)."""
    from .launcher import engine_entry
    e = _engines().get(key) or engine_entry(key) or {}
    h = HARNESS_FR.get(e.get("harness", "claude"), e.get("harness", ""))
    return f"{e.get('label', key)} · {h}" if h else e.get("label", key)


def _catalogs(con) -> dict:
    """The catalogs this instance offers: none on a local-only one (the page hides its pickers too)."""
    if not any(e.get("harness") == "opencode" for e in _engines().values()):
        return {}
    return {k: v for k, v in CATALOG.items() if service.model_catalog(con, v[0])}


def engine_picker(con, st: dict, ctx: list) -> tuple[str, list]:
    """« Run with » as the page offers it, for a task (`t`, id), the new task's form (`d`) or an instruction (`f`, id):
    the favorites with their harness (« My Claude » included), then any OpenRouter or Opencode model by search."""
    st["pick_ctx"] = ctx
    cur = _ctx_engine(con, st, ctx)
    kb = [[_btn(f"{'✓ ' if k == cur else ''}{_eng_label(k)}", "ee", k)] for k in _engines()]
    if ctx[0] == "d":
        kb.append([_btn(f"{'✓ ' if not cur else ''}{NO_RUN.capitalize()}", "ee", "")])
    if cur and cur not in _engines():   # a catalog pick already chosen
        kb.insert(0, [_btn(f"✓ {_eng_label(cur)}"[:60], "ee", "=")])
    kb += [[_btn(f"🔎 Other {name} model…", "es", k)] for k, (_, name) in _catalogs(con).items()]
    title = {"t": f"Task #{ctx[-1]}: run with which model?", "d": "New task: run with which model?",
             "f": f"Task #{ctx[-1]}: send the instruction with which model?"}[ctx[0]]
    back = {"t": ("t", ctx[-1]), "d": ("dr",), "f": ("fA", ctx[-1])}[ctx[0]]
    return f"<b>{_esc(title)}</b>", kb + [[_btn("← Back", *back)]]


def _ctx_engine(con, st: dict, ctx: list) -> str:
    if ctx[0] == "d":
        return (st.get("draft") or {}).get("launch", "")
    if ctx[0] == "f":
        return (st.get("fu_engine") or {}).get(str(ctx[1])) or _task_row(con, int(ctx[1]))["launch_engine"] or ""
    return _task_row(con, int(ctx[1]))["launch_engine"] or ""


def _apply_engine(con, st: dict, key: str) -> tuple[str, list, str]:
    """A model picked in engine_picker: launch the task, fill the form, or set the consigne's model."""
    ctx = st.get("pick_ctx") or []
    if not ctx:
        raise Refused("This choice is no longer open")
    if key == "=":
        key = _ctx_engine(con, st, ctx)
    if key and not service.engine_lookup(con, key):
        raise Refused(f"Unknown model: {key}")
    _remember_model(st, key)
    if ctx[0] == "d":
        if "draft" not in st:
            raise Refused("This form is no longer open")
        st["draft"]["launch"] = key
        return (*_draft_next(con, st), "")
    tid = int(ctx[1])
    if ctx[0] == "f":
        st.setdefault("fu_engine", {})[str(tid)] = key
        return (*_ask_followup(con, st, tid), f"Model: {_label(key)}")
    if _ctx.get("stale"):
        raise Refused(TOO_OLD)
    service.request_launch(con, tid, key, source="Telegram")
    if not (_engines().get(key) or {}).get("full"):
        st.setdefault("prefs", {})["launch"] = key
    return (*task(con, tid), f"Requested: the PC runs {_short(key)}")


def _remember_model(st: dict, key: str) -> None:
    """The catalog models picked from the phone, the last first: offered again before any search (the page pins)."""
    if not key or key in _engines():
        return
    rec = [k for k in (st.setdefault("prefs", {}).get("models") or []) if k != key]
    st["prefs"]["models"] = [key] + rec[:5]


def _newest_first(label: str) -> tuple:
    """Higher version numbers first (« Gemini 4 » before « Gemini 2.5 »): the catalog has no release date."""
    nums = ([float(n) for n in re.findall(r"\d+(?:\.\d+)?", label)] + [0.0, 0.0, 0.0])[:3]
    return (*(-n for n in nums), label.lower())


def model_search(con, st: dict, cat: str, q: str, offset: int = 0) -> tuple[str, list]:
    """The catalog's models whose name or id holds every word typed (newest versions first, PICKS a page); the
    recent ones when nothing is typed."""
    models = service.model_catalog(con, CATALOG["or" if cat == "dec" else cat][0])
    words = q.lower().split()
    if words:
        hits = sorted((m for m in models if all(w in f"{m['label']} {m['id']}".lower() for w in words)),
                      key=lambda m: _newest_first(m["label"]))
    else:
        recent = (st.get("prefs") or {}).get("models") or []
        hits = [m for k in recent for m in models if m["id"] == k]
    st["picks"] = {"cat": cat, "ids": [m["id"] for m in hits], "q": q}
    page = hits[offset:offset + PICKS]
    name = "Opencode" if cat == "oc" else "OpenRouter"
    lines = [f"<b>{name} models</b>" + (f" · “{_esc(q)}”" if q else ""),
             (f"{len(hits)} found" + (f", showing {offset + 1} to {offset + len(page)}" if len(hits) > PICKS else "")) if words
             else ("Your last picks." if hits else "")]
    kb = [[_btn(m["label"][:60], "eo", offset + i)] for i, m in enumerate(page)]
    nav = [_btn("← Previous", "en", max(0, offset - PICKS)) if offset else None,
           _btn("Next →", "en", offset + PICKS) if offset + PICKS < len(hits) else None]
    back = ("kb",) if cat == "dec" else ("eb",)
    return "\n".join(l for l in lines if l), _rows(*kb, nav, [_btn("🔎 Search", "es", cat)], [_btn("← Back", *back)])


def decision_picker(con, st: dict, ctx: list) -> tuple[str, list]:
    """« Who picks the clicks », as the page offers it: the default, Jev, plus any OpenRouter model."""
    st["pick_ctx"] = ctx
    cur = ((st.get("draft") or {}).get("decision") if ctx[0] == "d" else _task_row(con, int(ctx[1]))["decision_engine"]) or ""
    decs = _decisions()
    kb = [[_btn(f"{'✓ ' if k == cur else ''}{v['label']}", "kk", k)] for k, v in decs.items()]
    if cur and cur not in decs:
        kb.insert(0, [_btn(f"✓ {cur.removeprefix('openrouter/')}"[:60], "kk", "=")])
    kb.insert(0, [_btn(f"{'' if cur else '✓ '}{_decision_label('')}"[:60], "kk", "-")])
    from .runtime import local_only
    if not local_only():
        kb.append([_btn("🔎 Other OpenRouter model…", "es", "dec")])
    back = ("dr",) if ctx[0] == "d" else ("tE", ctx[1])
    return "<b>Who picks jev's clicks?</b>", kb + [[_btn("← Back", *back)]]


def _apply_decision(con, st: dict, key: str) -> tuple[str, list, str]:
    ctx = st.get("pick_ctx") or []
    if not ctx:
        raise Refused("This choice is no longer open")
    if key == "=":
        return (*decision_picker(con, st, ctx), "")
    key = service.set_decision_check("" if key == "-" else key)
    label = _decision_label(key)
    if ctx[0] == "d":
        if "draft" not in st:
            raise Refused("This form is no longer open")
        st["draft"]["decision"] = key
        return (*_draft_next(con, st), f"Clicks: {label}")
    service.set_decision(con, int(ctx[1]), key)
    return (*engines(con, int(ctx[1])), f"Clicks: {label}")


def _ask_followup(con, st: dict, tid: int) -> tuple[str, list]:
    """The instruction's question (or « Hand back to the AI »'s), with the model it will go with and a way to change it."""
    t = _task_row(con, tid)
    text, kb = ask(st, "sendback" if t["status"] in db.NEEDS_HUMAN else "followup", tid)
    eng = _ctx_engine(con, st, ["f", tid])
    from .launcher import resume_engine
    text += f"\nWith: <b>{_esc(_eng_label(eng or resume_engine()))}</b>"
    return text, [[_btn("⚙️ Change model", "fE", tid)]] + kb


def _decision_label(key: str) -> str:
    """A task's choice in words; the default says what it will ask."""
    if not key:
        from .decision import default_label
        return f"Default: {default_label()}"
    return _decisions().get(key, {}).get("label", key.removeprefix("openrouter/"))


def _decisions() -> dict:
    """« Who picks the clicks »: what this instance offers (decision.available), Jev first."""
    from .decision import available
    try:
        return available()
    except Exception:   # a local model server that does not answer: Jev only
        from .decision import DECISIONS
        return {"jev": DECISIONS["jev"]}


def task_delete_confirm(con, tid: int) -> tuple[str, list]:
    t = _task_row(con, tid)
    return (f"Delete task #{tid}?\n{_esc(t['goal'][:200])}\n"
            "Its timeline, screenshots and files will be erased.",
            _rows([_btn("🗑 Yes, delete for good", "tDx", tid)], [_btn("No, cancel", "t", tid)]))


def task_stop_confirm(con, tid: int) -> tuple[str, list]:
    t = _task_row(con, tid)
    if t["status"] in db.DONE:
        raise Refused(f"Task #{tid} is already {TASK_FR[t['status']]}")
    return confirm(f"Stop task #{tid}?\n{_esc(t['goal'][:200])}\nIts Claude and its steps are killed, and it ends as “cancelled”.",
                   ("tSx", tid), ("t", tid), "⏹ Yes, stop")


def task_ignore_confirm(con, tid: int) -> tuple[str, list]:
    t = _task_row(con, tid)
    if t["status"] == "a_valider":   # the final click will not be made (human.ignore)
        from . import remote
        return confirm(f"Skip the click of task #{tid}?\n{_esc(remote.actions(t)['skip_confirm'])}",
                       ("tix", tid), ("t", tid), "Yes, skip")
    if t["status"] not in HUMAN:
        raise Refused(f"Task #{tid}: nothing to skip ({TASK_FR.get(t['status'], t['status'])})")
    site = _step_site(t)
    return confirm(f"Skip the “{TASK_FR[t['status']]}” step of task #{tid}?\n"
                   f"The task goes on without {('the site ' + _esc(site)) if site else 'this site'}: its pages are skipped.",
                   ("tix", tid), ("t", tid), "Yes, skip")


def task_finish_confirm(con, tid: int) -> tuple[str, list]:
    t = _task_row(con, tid)
    if t["status"] == "a_valider":
        from . import remote
        q = f"Task #{tid}: {_esc(remote.actions(t)['confirm'])}"
        yes = "✅ Yes, done"
    elif t["status"] == "a_verifier":
        q = f"Is the result of task #{tid} right?\nIt ends as “done” with no check by the AI."
        yes = "✅ Yes, done"
    else:
        raise Refused(f"Task #{tid}: nothing to approve ({TASK_FR.get(t['status'], t['status'])})")
    return confirm(q, ("tVx", tid), ("t", tid), yes)


AGAIN = "It was already pressed once and the site did not confirm it: signing sends it again. "


def task_sign_confirm(con, tid: int) -> tuple[str, list]:
    """The text as it will leave, then one tap to sign it: the fingerprint of what is written here goes with the tap."""
    from . import remote, signing
    t = _task_row(con, tid)
    seal = signing.shown(t)
    if not seal:
        raise Refused(f"Task #{tid}: nothing to sign ({TASK_FR.get(t['status'], t['status'])}), open its page")
    parts = [(f"<b>{_esc(x['name'])}</b>\n" if x["name"] else "") + _esc(x["text"]) for x in seal["texts"]]
    parts += [_esc(seal["around"])] if seal["around"] else []
    parts += ["\n".join(("☑ " if on else "☐ ") + _esc(name) for name, on in seal["boxes"])] if seal["boxes"] else []
    extra = [service.plural(seal[k], one) for k, one in (("images", "image"), ("videos", "video")) if seal[k]]
    if extra:
        parts.append(f"<i>With {_esc(' and '.join(extra))}</i>")
    body = "\n\n".join(parts)
    head = f"<b>{_esc(_pname(t['identity']))}</b> on {_esc(seal['site'])}, task #{tid}\n\n"
    foot = f"\n\nSign to press “{_esc(seal['button'])}”. " + ("Only the form is shown here: take over to see the whole page. " if seal["beyond"] else "") + (AGAIN if seal["again"] else "") + ("This may spend money or erase something." if seal["careful"] else "")
    back = _btn("No, go back", "t", tid)
    if len(head) + len(body) + len(foot) > MSG_MAX - 50 or seal["cut"]:   # never signed on half a text
        return (head + "This text is too long to show here: open the page to read it all.",
                _rows([_url("📱 Take over", remote.link(tid))], [back]))
    return head + body + foot, _rows([_btn(f"✍️ Sign “{seal['button'][:30]}”", "tGx", tid, seal["seen"])], [back])


def cooldown_confirm(key: str, back: tuple) -> tuple[str, list]:
    c = _cooldown_of(key)
    return confirm(f"Lift the pause on {_esc(c['domain'])}?\n{_dur(c['until'] - _now())} left"
                   + (f" ({_esc(c['reason'])})" if c["reason"] else "") + ". The site may turn us away again.",
                   ("cdx", key), back, "Yes, lift the pause")


def _undercover(con, d: dict) -> str:
    """The draft's Undercover choice as the app names it; not chosen: what its profile, then Settings say."""
    from . import egress as eg
    return eg.NAMES[d["egress"]] if d.get("egress") else f"{eg.NAMES[eg.default_wish(con, d.get('identity') or '')]} (default)"


def draft(con, st: dict) -> tuple[str, list]:
    d, eng = st["draft"], _engines()
    eph = d.get("identity") == service.EPHEMERAL
    who = "Ephemeral (no profile)" if eph else d.get("identity") or "to choose"
    launch = d.get("launch") if d.get("launch") and (d["launch"] in eng or service.engine_lookup(con, d["launch"])) else ""
    egress = d.get("egress") or ("proxy" if d.get("proxy") else "")
    level = d.get("depth") or "normal"
    dec_label = _decision_label(d.get("decision") or "")
    lines = ["<b>New task</b>", f"Profile: <b>{_esc(who)}</b>",
             "What to do: " + (f"{_esc(d['goal'][:600])}{'…' if len(d['goal']) > 600 else ''}" if d.get("goal") else "<i>to write</i>"),
             f"Allowed sites: {_esc(', '.join(d.get('sites') or [])) or 'no limit'}",
             f"Run with: {_esc(_eng_label(launch)) if launch else NO_RUN}",
             f"When: <b>{_esc(_when_fr(d))}</b>",
             f"Undercover: {_undercover(con, {**d, 'egress': egress})}",
             f"Level: {DEPTH_FR[level]}"]
    lines.append(f"Clicks picked by: {_esc(dec_label)}")
    chk = lambda on: "☑️" if on else "☐"
    planned = bool(d.get("cron") or d.get("run_at"))
    go = ("🗓 Schedule" if planned else f"▶️ Add and run ({_short(launch)})" if launch else "➕ Add task, don't run")
    from .runtime import local_only
    return "\n".join(lines), _rows([_btn("👤 Profile", "dP"), _btn("✏️ Goal", "dg"), _btn("🌐 Sites", "dS")],
                                   [_btn(f"⚙️ Model: {_eng_label(launch) if launch else NO_RUN.split(' (')[0]}"[:60], "dE")],
                                   [_btn(f"🕑 When: {_when_fr(d)}"[:60], "dW")],
                                   [_btn(f"🔀 Undercover: {_undercover(con, {**d, 'egress': egress})}", "dx"),
                                    _btn(f"🎚 Level: {DEPTH_NAME[level]}", "dd")],
                                   [_btn(f"🖱 Clicks: {dec_label}"[:60], "dK")],
                                   [None if eph else _btn(f"{chk(d.get('shared'))} In the profile's own browser", "ds"),
                                    _btn(f"{chk(d.get('quiet'))} Test, no notification", "dq")],
                                   [_btn(go, "dok")],
                                   [_btn("Cancel", "dc")])


def _when_fr(d: dict) -> str:
    if d.get("cron"):
        from .schedule import describe
        return describe(d["cron"])
    if d.get("run_at"):
        return "on " + _stamp(d["run_at"])
    return "now"


def draft_when(con, st: dict) -> tuple[str, list]:
    """« When » of the form: now, one date (typed), or a repeat (the page's presets, or a typed cron)."""
    d = st["draft"]
    cur = d.get("cron") or ("date" if d.get("run_at") else "")
    kb = [[_btn(f"{'✓ ' if not cur else ''}Now", "dw", "now")],
          [_btn(f"{'✓ ' if cur == 'date' else ''}On a date…", "dw", "date")]]
    kb += [[_btn(f"{'✓ ' if cur == c else ''}{label}", "dw", i)] for i, (c, label) in enumerate(CRON_PRESETS)]
    kb += [[_btn("Custom…", "dw", "cron")], [_btn("← Form", "dr")]]
    return "<b>New task</b>\nWhen should it run?", kb


WEEKDAYS = {"monday": 0, "mon": 0, "lundi": 0, "tuesday": 1, "tue": 1, "tues": 1, "mardi": 1, "wednesday": 2, "wed": 2,
            "mercredi": 2, "thursday": 3, "thu": 3, "thur": 3, "thurs": 3, "jeudi": 3, "friday": 4, "fri": 4, "vendredi": 4,
            "saturday": 5, "sat": 5, "samedi": 5, "sunday": 6, "sun": 6, "dimanche": 6}
_WHEN_RX = re.compile(r"(?:(?P<word>demain|tomorrow|aujourd'hui|today|" + "|".join(sorted(WEEKDAYS, key=len, reverse=True)) + r")\s+"
                      r"|(?P<day>\d{1,2})/(?P<month>\d{1,2})(?:/(?P<year>\d{2,4}))?\s+)?"
                      r"(?P<hh>\d{1,2})\s*(?:(?P<sep>h|:)\s*(?P<mm>\d{2})?)?\s*(?P<ampm>am|pm)?")


def parse_when(text: str, now: float | None = None) -> float:
    """« 21/11 9:00 », « 21/11/2026 09:30 », « tomorrow 14:00 », « monday 8:30 », « 9am », « 9:30 » (today, or tomorrow
    when it has passed): local time. The French forms still work (« 18/10 9h », « demain 14h », « lundi 8h30 »)."""
    import datetime as dt
    now_d = dt.datetime.fromtimestamp(now if now is not None else time.time())
    t = " ".join(text.lower().replace("’", "'").replace("à", " ").split())
    t = " ".join(re.sub(r"\bat\b", " ", t).split())
    m = _WHEN_RX.fullmatch(t)
    if not m or not (m["sep"] or m["ampm"]):   # a bare « 9 » is not a time
        raise Refused("Date not understood: write for example “21/11 9:00”, “21/11/2026 09:30”, “tomorrow 14:00” or “monday 8:30”")
    word, day, month, year, hh, mm = m["word"], m["day"], m["month"], m["year"], int(m["hh"]), int(m["mm"] or 0)
    if m["ampm"]:   # 12-hour clock: « 9am », « 2:30 pm »
        if not 1 <= hh <= 12:
            raise Refused("Invalid time")
        hh = hh % 12 + (12 if m["ampm"] == "pm" else 0)
    day_d = now_d.date()
    if word in ("demain", "tomorrow"):
        day_d += dt.timedelta(days=1)
    elif word in WEEKDAYS:
        day_d += dt.timedelta(days=(WEEKDAYS[word] - day_d.weekday()) % 7)
    elif day:
        y = int(year) + (2000 if year and len(year) == 2 else 0) if year else now_d.year
        try:
            day_d = dt.date(y, int(month), int(day))
        except ValueError:
            raise Refused("That date does not exist")
    try:
        when = dt.datetime.combine(day_d, dt.time(hh, mm))
    except ValueError:
        raise Refused("Invalid time")
    if (not word and not day or word in WEEKDAYS) and when <= now_d:   # « 9:00 » already passed today: tomorrow; « monday »: next week
        when += dt.timedelta(days=1 if not word else 7)
    if when <= now_d:
        raise Refused("That date has passed")
    return when.timestamp()


def pick_profile(con) -> tuple[str, list]:
    kb = [[_btn("Ephemeral (no profile)", "dp", service.EPHEMERAL)]] + [[_btn(p["name"], "dp", _ref(p["name"]))] for p in _profiles(con)]
    return "<b>New task</b>\nOn which profile?", kb + [[_btn("Cancel", "dc")]]


ASK = {"goal": "Write what to do (e.g. “Get the prices of the new items on example.com”).",
       "sites": "Write the allowed sites, separated by commas (e.g. example.com, shop.example.org), or “none”.",
       "when_date": "When should it run? Write for example “21/11 9:00”, “21/11/2026 09:30”, “tomorrow 14:00” or “monday 8:30” (PC time, day/month).",
       "when_cron": "The repeat as a cron expression, 5 fields: minute hour day month weekday (e.g. “0 9 * * 1-5” = Monday to Friday at 9:00).",
       "model_q": "Type part of the model name (e.g. gemini, qwen, glm 5).",
       "pname": "Name of the new profile: lowercase letters, digits and hyphens (e.g. work, personal-2).",
       "pnotes": "A note for this profile (what it is for), or “Skip”.",
       "rename": "New name for the profile “{arg}” (lowercase letters, digits and hyphens).",
       "accounts_add": "Sites to add to the accounts of “{arg}”, separated by commas (e.g. fiverr.com, upwork.com).",
       "correct": "What is wrong? (e.g. “on the work profile”, “every day at 7:00 instead”, “with haiku”)",
       "followup": "Your instruction for task #{arg}: the AI picks it up with it (at the end of its turn if it is running).",
       "sendback": "Task #{arg}: tell the AI what is wrong or what is left to do (e.g. “set the category to Home”, "
                   "“I published the first one, do the rest”). The task goes back to running and the AI picks the page up."}


def ask(st: dict, what: str, arg: str = "") -> tuple[str, list]:
    st["waiting"], st["arg"], st["instance"] = what, str(arg), INSTANCE
    kb = [[_btn("Skip", "skip")]] if what == "pnotes" else []
    return ASK[what].format(arg=_esc(arg)), kb + [[_btn("Cancel", "x")]]


def retry(st: dict, what: str | None, arg: str, why: str, text: str) -> tuple[str, list]:
    """A typed text was refused: it comes back (a <code> block copies in one tap) and the question stays open."""
    if what:
        st["waiting"], st["arg"], st["instance"] = what, arg, INSTANCE
    shown = text[:3000] + ("…" if len(text) > 3000 else "")
    q = ASK[what].format(arg=_esc(arg)) if what in ASK else ""
    return (f"⚠️ {_esc(_cap(why))}\n\nYour text, to correct and send again:\n<code>{_esc(shown)}</code>" + (f"\n\n{q}" if q else ""),
            [[_btn("Cancel", "x")]])


# ---- a task said in plain words (orchestrator.py): the host reads it, the plan is shown, one tap creates it ----

def _ask_defaults(st: dict) -> dict:
    prefs, eng = st.get("prefs") or {}, _engines()
    launch = prefs.get("launch", "")
    if eng.get(launch, {}).get("full"):   # « My Claude » is chosen task by task, never the default
        launch = eng[launch].get("base", "")
    return {"identity": prefs.get("profile", ""), "launch": launch, "quiet": False}


def new_ask(con, st: dict, text: str, parent: int | None = None) -> tuple[str, list]:
    """Typed words, outside a question: the host reads them (orchestrator.tick), this screen follows by itself."""
    from . import orchestrator
    aid = orchestrator.add(con, text, "Telegram", None if parent else _ask_defaults(st), parent)
    return ask_view(con, aid)


def _item_lines(it: dict, n: int | None = None, cut: int = 500) -> list[str]:
    from .egress import NAMES
    head = f"<b>{n}.</b> " if n else ""
    who = "Ephemeral (no profile)" if it["identity"] == service.EPHEMERAL else it["identity"] or "<i>to choose</i>"
    lines = [f"{head}Profile: <b>{_esc(who) if it['identity'] else who}</b> · When: <b>{_esc(it['when'])}</b>",
             f"Run with: {_esc(it['launch_label']) if it['launch'] else NO_RUN}",
             f"What to do: {_esc(it['goal'][:cut]) + ('…' if len(it['goal']) > cut else '') or '<i>to write</i>'}"]
    extra = ([f"sites: {', '.join(it['sites'])}"] if it["sites"] else []) + \
            ([f"undercover: {NAMES[it['egress']].lower()}"] if it["egress"] else []) + \
            ([f"level: {DEPTH_NAME[it.get('depth', 'normal')].lower()}"] if it.get("depth", "normal") != "normal" else []) + \
            (["in the profile's own browser"] if it["shared"] else []) + (["test, no notification"] if it["quiet"] else []) + \
            ([f"clicks: {it['decision']}"] if it["decision"] else [])
    if extra:
        lines.append(_esc(" · ".join(extra)))
    lines += [f"⚠️ {_esc(x)}" for x in it["notes"]]
    return lines


def ask_view(con, aid: int) -> tuple[str, list]:
    from . import orchestrator
    a = orchestrator.get(con, aid)
    _viewed("ask", aid)
    said = f"<i>“{_esc(a['text'][:600])}{'…' if len(a['text']) > 600 else ''}”</i>"
    if a["status"] in ("demandee", "en_cours"):
        return (f"⏳ <b>Reading your request…</b>\n{said}\n\n{_footer(con)}",
                _rows([_btn("Cancel", "aX", aid)]))
    if a["status"] == "erreur":
        return (f"⚠️ <b>Not understood</b>: {_esc(a['message'])}\n{said}\n\n{_footer(con)}",
                _rows([_btn("🔁 Retry", "aR", aid)], [_btn("📝 Make it a task as is", "aT", aid)],
                      [_btn("Cancel", "aX", aid)]))
    if a["status"] in ("creee", "annulee"):
        kb = [[_btn(f"{'Task' if c['kind'] == 'task' else 'Schedule'} #{c['id']}", "t" if c["kind"] == "task" else "s", c["id"])]
              for c in a["created"][:8]]
        return (f"{'✅' if a['status'] == 'creee' else '🚫'} {_esc(a['message'] or ASK_STATUS[a['status']])}\n{said}\n\n{_footer(con)}",
                kb + [[_btn("← Menu", "h")]])
    items, plan = a["plan"]["items"], a["plan"]
    cost = f", ${plan['cost']:.4f}" if isinstance(plan.get("cost"), (int, float)) else ""
    lines = [f"<b>I understood {'this task' if len(items) == 1 else f'{len(items)} tasks'}</b>",
             f"<i>read by {_esc(plan.get('engine', ''))} in {(plan.get('ms') or 0) / 1000:.1f} s{cost}</i>", ""]
    # every task must fit the one message (Telegram cuts at 4096): shorter goals when there are several
    cut = 500 if len(items) == 1 else max(80, 2400 // len(items))
    for i, it in enumerate(items, 1):
        lines += _item_lines(it, i if len(items) > 1 else None, cut) + [""]
    if plan.get("note"):
        lines.append(f"💬 {_esc(plan['note'])}")
    if a["message"]:
        lines.append(f"⚠️ {_esc(a['message'])}")
    lines.append(_footer(con))
    planned = all(it["cron"] or it["run_at"] for it in items)
    go = (f"✅ Create the {len(items)} tasks" if len(items) > 1 else "🗓 Schedule" if planned else
          f"▶️ Create and run ({_short(items[0]['launch'])})" if items[0]["launch"] else "➕ Create without running")
    complete = not any(it["missing"] for it in items)
    return "\n".join(lines), _rows([_btn(go, "ac", aid)] if complete else None,
                                    [_btn("📝 Adjust in the form" if complete else "📝 Complete in the form", "af", aid, 0)]
                                    if len(items) == 1 else None,
                                    [_btn("✏️ Correct", "aC", aid)],
                                    [_btn("Cancel", "aX", aid)])


def _draft_from(st: dict, it: dict) -> None:
    """One understood task into the new-task form, to adjust before « Add »."""
    _new_draft(st, it["identity"], it["goal"])
    st["draft"].update(sites=it["sites"], launch=it["launch"], shared=it["shared"], quiet=it["quiet"],
                       egress=it["egress"], depth=it.get("depth", "normal"), decision=it["decision"], cron=it["cron"], run_at=it["run_at"])


# ---- what a tap or a typed text does --------------------------------------------------------------------------

def _new_draft(st: dict, identity: str = "", goal: str = "") -> None:
    prefs = st.setdefault("prefs", {})
    eng = _engines()
    first = next((k for k, e in eng.items() if e.get("default")), next(iter(eng), ""))
    launch = prefs.get("launch", first)
    if eng.get(launch, {}).get("full"):   # « My Claude » is chosen task by task, never the default
        launch = first if not eng.get(first, {}).get("full") else ""
    st["draft"] = {"identity": identity or prefs.get("profile", ""), "goal": goal, "sites": [],
                   "launch": launch if launch in eng else "", "shared": False, "proxy": False, "quiet": False,
                   "egress": "", "depth": "normal", "decision": "", "cron": "", "run_at": None}
    st["waiting"], st["instance"] = None, INSTANCE


def _draft_next(con, st: dict) -> tuple[str, list]:
    """The form, or the question it still needs: a profile, then a goal."""
    d = st["draft"]
    if d.get("identity") and d["identity"] != service.EPHEMERAL:
        try:
            _profile_row(con, d["identity"])
        except Refused:
            d["identity"] = ""
    if not d.get("identity"):
        return pick_profile(con)
    if not d.get("goal"):
        return ask(st, "goal")
    return draft(con, st)


def _submit(con, st: dict) -> tuple[str, list, str]:
    d = st["draft"]
    egress = d.get("egress") or ("proxy" if d.get("proxy") else "")
    if d.get("launch"):   # refused before anything exists, like the page: a local engine and a local decision model on one GPU
        from .decision import conflict
        why = conflict(service.engine_lookup(con, d["launch"]), d.get("decision") or "")
        if why:
            raise Refused(why)
    if d.get("cron") or d.get("run_at"):   # « Quand » set: a schedule, which the reconciler fires (the page's « Planifier »)
        sid = service.add_schedule(con, d["identity"], d.get("goal", ""), d.get("cron") or "", d.get("run_at"),
                                   d.get("launch") or "", d.get("sites") or [], bool(d.get("shared")), bool(d.get("quiet")),
                                   egress, d.get("decision") or "", d.get("depth") or "")
        st.setdefault("prefs", {}).update(launch=d.get("launch", ""), profile=d["identity"])
        st.pop("draft", None)
        note = f"Schedule #{sid} added ({_when_fr(d)})"
        text, kb = schedule_view(con, sid)
        return f"✅ {_esc(note)}\n\n{text}", kb, note
    tid = service.add_task(con, d["identity"], d.get("goal", ""), d.get("sites") or [], bool(d.get("shared")),
                           bool(d.get("quiet")), decision=d.get("decision") or "", egress=egress,
                           depth=d.get("depth") or "", created_by="telegram")
    note = f"Task #{tid} added"
    if d.get("launch"):
        try:
            service.request_launch(con, tid, d["launch"], source="Telegram")
            note += f", {_label(d['launch'])} will run it"
        except Refused as exc:
            note += f" (not run: {fr(exc)})"
    st.setdefault("prefs", {}).update(launch=d.get("launch", ""), profile=d["identity"])
    st.pop("draft", None)
    text, kb = task(con, tid)
    return f"✅ {_esc(note)}\n\n{text}", kb, note


def _back(con, st: dict) -> tuple[str, list]:
    """« Cancel »: the screen the question or confirmation came from, else the menu."""
    view = st.pop("back", None)
    if view:
        try:
            return _render_view(con, view)
        except (Refused, KeyError, TypeError):
            pass
    return home(con)


def _chunks(text: str, n: int = MSG_MAX) -> list[str]:
    out = []
    while len(text) > n:
        cut = text.rfind("\n", 0, n)
        cut = cut if cut > n // 2 else n
        out.append(text[:cut])
        text = text[cut:].lstrip("\n")
    return out + ([text] if text else [])


def send_result(con, tid: int) -> int:
    """« Full result »: the whole result, as plain messages under Telegram's limit (tracked for /clear)."""
    t = _task_row(con, tid)
    chat = _ctx.get("chat") or os.environ.get("TELEGRAM_CHAT_ID", "")
    parts = _chunks(f"Task #{tid} · full result\n\n{t['result'] or '(no result)'}")
    for p in parts:
        r = _api("sendMessage", {"chat_id": chat, "text": _rich(p), "parse_mode": "HTML", "disable_web_page_preview": True})
        track(chat, (r.get("result") or {}).get("message_id"))
    return len(parts)


def on_tap(con, st: dict, action: str, args: list[str]) -> tuple[str, list, str]:
    """A menu button: (text, keyboard) of the screen to show, and a short toast. Raises Refused (shown as an alert)."""
    from . import human
    a0 = args[0] if args else ""
    if action != "skip":
        st["waiting"] = None
    if action in DESTRUCTIVE and _ctx.get("stale"):
        raise Refused(TOO_OLD)
    if action in PROFILE_ACTIONS and a0:
        a0 = _deref(con, a0)
    if action == "h":
        return (*home(con), "")
    if action == "pl":
        return (*profiles(con), "")
    if action == "pz":
        return (*paused(con), "")
    if action == "sl":
        return (*schedules(con), "")
    if action in ("s", "sN", "sP", "sD", "sDx") and a0.isdigit():   # a schedule: the page's « Run now », Pause, Delete
        sid = int(a0)
        if action == "sN":
            service.schedule_now(con, sid)
            return (*schedule_view(con, sid), "The task will be created on the PC's next check")
        if action == "sP":
            r = _schedule_row(con, sid)
            service.update_schedule(con, sid, enabled=not r["enabled"])
            return (*schedule_view(con, sid), "Paused" if r["enabled"] else "Resumed")
        if action == "sD":
            r = _schedule_row(con, sid)
            return (*confirm(f"Delete schedule #{sid}?\n{_esc(r['goal'][:200])}\nTasks already created stay.",
                             ("sDx", sid), ("s", sid), "🗑 Yes, delete"), "")
        if action == "sDx":
            service.delete_schedule(con, sid)
            return (*schedules(con), f"Schedule #{sid} deleted")
        return (*schedule_view(con, sid), "")
    if action == "p":
        return (*profile(con, a0), "")
    if action in ("ps", "pp", "pd", "pdk", "pdx", "pr", "pa", "paa", "pax"):
        _profile_row(con, a0)   # a stale button never brings back a profile being deleted
    if action == "ps":
        service.start_profile(con, a0)
        return (*profile(con, a0), "Start requested")
    if action == "pp":
        service.stop_profile(con, a0)
        return (*profile(con, a0), "Stop requested")
    if action == "pd":
        return (*delete_confirm(con, a0), "")
    if action == "pdk":   # an old « keep its logins » button: deleting now always erases them, so ask again
        return (*delete_confirm(con, a0), "")
    if action == "pdx":
        service.delete_profile(con, a0)
        return (*profiles(con), f"{a0}: deletion requested")
    if action == "pr":
        return (*ask(st, "rename", a0), "")
    if action == "pa":
        return (*accounts(con, a0), "")
    if action == "paa":
        return (*ask(st, "accounts_add", a0), "")
    if action == "pax":
        p = _profile_row(con, a0)
        site = next((s for s in p["accounts"] if _key(s) == args[1]), None)
        if not site:
            raise Refused("The accounts have changed: reopen the profile")
        service.set_accounts(con, a0, [s for s in p["accounts"] if s != site])
        return (*accounts(con, a0), f"Removed: {site}")
    if action == "pu":   # « Undercover » turns; Always only on a profile without an account (egress.set_profile_wish)
        from . import egress as eg
        p = _profile_row(con, a0)
        if args[1:] != [p["egress"] or "-"]:   # a stale button, or a second tap on a slow phone: the card as it is now
            return (*profile(con, a0), "")
        wish = EGRESS_NEXT[p["egress"] or ""]
        eg.set_profile_wish(con, a0, "" if wish == "proxy" and eg.profile_accounts(con, a0) else wish)
        return (*profile(con, a0), f"Undercover: {_undercover(con, _profile_row(con, a0) | {'identity': a0})}")
    if action == "pw":
        p = _profile_row(con, a0)
        accs = p["account_status"]
        i = int(args[1])
        if i >= len(accs) or _key(accs[i]["site"]) != args[2]:
            raise Refused("The accounts have changed: reopen the profile")
        acc = accs[i]
        service.set_watch(con, a0, acc["site"], not acc.get("watch"))
        return (*profile(con, a0), f"Alert {'off' if acc.get('watch') else 'on'}: {acc['site']}")
    if action in ("pX", "pR"):
        p = _profile_row(con, a0)
        accs = p["account_status"]
        i = int(args[1])
        if i >= len(accs) or _key(accs[i]["site"]) != args[2]:
            raise Refused("The accounts have changed: reopen the profile")
        site = accs[i]["site"]
        if action == "pX":
            service.set_accounts(con, a0, p["accounts"] + [site])
            return (*profile(con, a0), f"{site} added")
        r = service.reconnect_profile(con, a0, site, "Telegram")
        text, kb = task(con, r["id"])
        note = (f"Task #{r['id']} “Log back in to {site}” is already open: it is waiting for you" if r["existing"]
                else f"Task #{r['id']} created: sign in with “Take over”")
        return text, kb, note[:190]
    if action == "np":
        return (*ask(st, "pname"), "")
    if action == "skip" and st.get("waiting") == "pnotes":
        st["waiting"] = None
        service.create_profile(con, st.get("arg", ""))
        return (*profile(con, st.get("arg", "")), "Profile created")
    if action == "tl":
        flt, off = a0 or "all", int(args[1]) if len(args) > 1 else 0
        st["list"] = [flt, off]
        return (*tasks(con, flt, off), "")
    if action == "tq":   # « Hide tests »: remembered, like the page's switch
        prefs = st.setdefault("prefs", {})
        prefs["show_quiet"] = not prefs.get("show_quiet")
        lst = st.get("list") or [a0 or "open", 0]
        return (*tasks(con, a0 or lst[0], 0), "Tests shown" if prefs["show_quiet"] else "Tests hidden")
    if action == "cdc":
        prev = st.get("screen") or []
        back = ("t", prev[1][0]) if prev and prev[0] == "task" else ("pz",)
        return (*cooldown_confirm(a0, back), "")
    if action == "cdx":
        c = _cooldown_of(a0)
        service.clear_cooldown(c["domain"])
        return (*(paused(con) if _cooldowns() else home(con)), f"Pause lifted: {c['domain']}")
    if action in ("a", "ac", "af", "aC", "aR", "aX", "aT") and a0.isdigit():   # a task said in plain words
        from . import orchestrator
        aid = int(a0)
        if action == "ac":
            created = orchestrator.create(con, aid, "Telegram")
            a = orchestrator.get(con, aid)
            prefs = st.setdefault("prefs", {})
            first = a["plan"]["items"][0]
            prefs.update(profile=first["identity"] or prefs.get("profile", ""))
            if len(created) == 1:
                c = created[0]
                text, kb = task(con, c["id"]) if c["kind"] == "task" else schedule_view(con, c["id"])
                return f"✅ {_esc(a['message'])}\n\n{text}", kb, a["message"][:190]
            return (*ask_view(con, aid), a["message"][:190])
        if action == "af":
            a = orchestrator.get(con, aid)
            items = (a.get("plan") or {}).get("items") or []
            i = int(args[1]) if len(args) > 1 and args[1].isdigit() else 0
            if i >= len(items):
                raise Refused("That reading is gone: send your request again")
            _draft_from(st, items[i])
            return (*_draft_next(con, st), "")
        if action == "aC":
            return (*ask(st, "correct", aid), "")
        if action == "aR":   # a correction is retried as a correction (its text alone means nothing)
            a = orchestrator.get(con, aid)
            return (*new_ask(con, st, a["text"], a["parent"]), "")
        if action == "aT":   # the words as the goal, in the plain form (what typed text did before)
            a = orchestrator.get(con, aid)
            text = a["text"]
            while a.get("parent"):   # a correction: the first sentence is the goal
                try:
                    a = orchestrator.get(con, a["parent"])
                    text = a["text"]
                except Refused:
                    break
            orchestrator.cancel(con, aid)
            _new_draft(st, goal=text)
            return (*_draft_next(con, st), "")
        if action == "aX":
            orchestrator.cancel(con, aid)
            return (*home(con), "Request dropped")
        return (*ask_view(con, aid), "")
    if action == "nt":
        _new_draft(st, a0)
        return (*_draft_next(con, st), "")
    if action == "x":
        if "draft" in st:   # a question of the form: back to the form when it can be shown, else the form goes
            d = st["draft"]
            if d.get("identity") and d.get("goal"):
                return (*draft(con, st), "Cancelled")
            st.pop("draft", None)
        return (*_back(con, st), "Cancelled")
    if action == "ee":
        return _apply_engine(con, st, a0)
    if action == "eb":
        return (*engine_picker(con, st, st.get("pick_ctx") or ["d"]), "")
    if action == "es":
        st["pick_cat"] = a0
        text, kb = model_search(con, st, a0, "")
        q, qkb = ask(st, "model_q", a0)
        return f"{text}\n\n{q}", kb[:-2] + qkb, ""
    if action == "en":   # the next page of a model search
        picks = st.get("picks") or {}
        return (*model_search(con, st, picks.get("cat", "or"), picks.get("q", ""), int(a0 or 0)), "")
    if action == "eo":
        picks = st.get("picks") or {}
        ids = picks.get("ids") or []
        if not a0.isdigit() or int(a0) >= len(ids):
            raise Refused("That list is out of date: search again")
        key = ids[int(a0)]
        return _apply_decision(con, st, key) if picks.get("cat") == "dec" else _apply_engine(con, st, key)
    if action == "kk":
        return _apply_decision(con, st, a0)
    if action in ("kP", "fE", "fA") and a0.isdigit():   # a task's « Who picks the clicks », an instruction's model
        tid = int(a0)
        return (*(decision_picker(con, st, ["t", tid]) if action == "kP" else engine_picker(con, st, ["f", tid])
                  if action == "fE" else _ask_followup(con, st, tid)), "")
    if action == "kb":
        return (*decision_picker(con, st, st.get("pick_ctx") or ["d"]), "")
    if action.startswith("t") and a0.isdigit():
        tid = int(a0)
        if action == "t":
            return (*task(con, tid), "")
        if action == "tL":
            service.request_launch(con, tid, args[1], source="Telegram")
            st.setdefault("prefs", {})["launch"] = args[1]
            return (*task(con, tid), f"Requested: the PC runs {_short(args[1])}")
        if action == "tE":
            return (*engines(con, tid), "")
        if action == "tS":
            return (*task_stop_confirm(con, tid), "")
        if action == "tSx":
            service.request_stop(con, tid, source="Telegram")
            return (*task(con, tid), "Stop requested")
        if action == "tD":
            return (*task_delete_confirm(con, tid), "")
        if action == "tDx":
            service.request_delete(con, tid, source="Telegram")
            lst = st.get("list") or ["open", 0]
            return (*tasks(con, *lst), f"Task #{tid}: deletion requested")
        if action == "ti":
            return (*task_ignore_confirm(con, tid), "")
        if action == "tix":
            note = ignore(con, tid)
            return (*task(con, tid), note[:190])
        if action == "tf":
            note = human.step_done(con, tid, "Telegram")
            return (*task(con, tid), f"Task #{tid}: {note}"[:190])
        if action == "tG":
            return (*task_sign_confirm(con, tid), "")
        if action == "tGx":
            from . import signing
            note = signing.request(con, tid, args[1], "Telegram", "phone")
            return (*task(con, tid), note[:190])
        if action == "tV":
            return (*task_finish_confirm(con, tid), "")
        if action == "tVx":
            note = human.finish(con, tid, "Telegram")
            return (*task(con, tid), f"Task #{tid}: {note}"[:190])
        if action == "tc":
            st.setdefault("fu_engine", {}).pop(str(tid), None)
            return (*_ask_followup(con, st, tid), "")
        if action == "tR":
            n = send_result(con, tid)
            return (*task(con, tid), f"Result sent in {_n(n, 'message')}")
    # the new task's form
    if "draft" not in st:
        return (*home(con), "This form is no longer open")
    d = st["draft"]
    if action == "dc":
        st.pop("draft", None)
        return (*_back(con, st), "Task dropped")
    if action == "dP":
        return (*pick_profile(con), "")
    if action == "dp":
        d["identity"] = a0
        if a0 == service.EPHEMERAL:
            d["shared"] = False
        return (*_draft_next(con, st), "")
    if action == "dg":
        return (*ask(st, "goal"), "")
    if action == "dS":
        return (*ask(st, "sites"), "")
    if action == "dE":
        return (*engine_picker(con, st, ["d"]), "")
    elif action in ("ds", "dq"):
        key = {"ds": "shared", "dq": "quiet"}[action]
        d[key] = not d.get(key)
    elif action == "dx":   # « Undercover » turns: default → never → if blocked → auto → always
        cur = d.get("egress") or ("proxy" if d.get("proxy") else "")
        d["egress"], d["proxy"] = EGRESS_NEXT[cur], False
    elif action == "dd":   # « Level » turns: normal → thorough → quick
        d["depth"] = {"normal": "fond", "fond": "rapide", "rapide": "normal"}[d.get("depth") or "normal"]
    elif action == "dK":
        return (*decision_picker(con, st, ["d"]), "")
    elif action == "dW":
        return (*draft_when(con, st), "")
    elif action == "dw":
        if a0 == "now":
            d["cron"], d["run_at"] = "", None
        elif a0 == "date":
            return (*ask(st, "when_date"), "")
        elif a0 == "cron":
            return (*ask(st, "when_cron"), "")
        else:
            d["cron"], d["run_at"] = CRON_PRESETS[int(a0)][0], None
    elif action == "dok":
        return _submit(con, st)
    return (*_draft_next(con, st), "")


def on_text(con, st: dict, text: str) -> tuple[str, list]:
    """A typed message: a command, the answer to the question asked, or a new task's goal. A refused answer comes back
    with the question (retry), never lost."""
    text = text.strip()
    cmd = text.split()[0].split("@")[0].lower() if text.startswith("/") else ""
    if cmd:
        st["waiting"] = None
        st.pop("draft", None)
        cmd = COMMAND_ALIASES.get(cmd, cmd)   # /task, /new, /tasks, /profiles: the English names, as the French ones
        if cmd == "/tache":
            _new_draft(st, goal=text.split(None, 1)[1] if " " in text else "")
            return _draft_next(con, st)
        if cmd == "/taches":
            st["list"] = ["all", 0]
        return {"/taches": lambda: tasks(con), "/profils": lambda: profiles(con)}.get(cmd, lambda: home(con))()
    what, arg = st.get("waiting"), st.get("arg", "")
    st["waiting"] = None
    try:
        return _answer(con, st, what, arg, text)
    except ValueError as exc:   # autopilot.normalize_sites: its English message rephrased
        return retry(st, what, arg, _site_error(exc), text)
    except Refused as exc:
        return retry(st, what, arg, fr(exc), text)


def _answer(con, st: dict, what: str | None, arg: str, text: str) -> tuple[str, list]:
    none = text.lower() in ("aucun", "aucune", "rien", "-", "none", "nothing", "no limit")   # French and English
    if what == "goal" and "draft" in st:
        st["draft"]["goal"] = text
        return _draft_next(con, st)
    if what == "sites" and "draft" in st:
        from .autopilot import normalize_sites
        st["draft"]["sites"] = [] if none else normalize_sites([s for s in text.replace(",", " ").split() if s])
        return _draft_next(con, st)
    if what == "when_date" and "draft" in st:
        st["draft"]["run_at"], st["draft"]["cron"] = parse_when(text), ""
        return _draft_next(con, st)
    if what == "when_cron" and "draft" in st:
        from . import schedule
        try:
            schedule.check(text, None)
        except ValueError as exc:
            raise Refused(f"Expression not understood: {exc}")
        st["draft"]["cron"], st["draft"]["run_at"] = text.strip(), None
        return _draft_next(con, st)
    if what == "pname":
        name = text.lower()
        if not service.NAME_RX.match(name):
            raise Refused("Invalid name: lowercase letters, digits and hyphens (1 to 32 characters)")
        if con.execute("select 1 from identities where name=?", (name,)).fetchone():
            raise Refused(f"The profile “{name}” already exists")
        return ask(st, "pnotes", name)
    if what == "pnotes":
        service.create_profile(con, arg, "" if text.lower() in ("passer", "skip") else text)   # « Skip » (or the French « passer »)
        t, kb = profile(con, arg)
        return f"✅ Profile created, its browser is starting.\n\n{t}", kb
    if what == "rename":
        service.rename_profile(con, arg, text)
        t, kb = profile(con, arg)
        return f"✅ Renaming to “{_esc(text.lower())}” requested.\n\n{t}", kb
    if what == "accounts_add":
        p = _profile_row(con, arg)
        service.set_accounts(con, arg, p["accounts"] + ([] if none else text.replace(",", " ").split()))
        return accounts(con, arg)
    if what == "model_q":
        return model_search(con, st, arg, text)
    if what == "followup":
        tid = int(arg)
        engine = service.request_followup(con, tid, text, (st.get("fu_engine") or {}).pop(arg, ""), source="Telegram")
        t, kb = task(con, tid)
        return f"✅ Instruction sent: {_esc(_label(engine))} picks the task up with it.\n\n{t}", kb
    if what == "sendback":   # a waiting task: running again, the IA takes it with the text (human.send_back)
        from . import human
        tid = int(arg)
        said = human.send_back(con, tid, text, "Telegram", (st.get("fu_engine") or {}).pop(arg, ""))
        t, kb = task(con, tid)
        return f"✅ {_esc(said)}\n\n{t}", kb
    if what == "correct":   # a correction of a plan read: read again, the first plan and the correction together
        return new_ask(con, st, text, int(arg))
    from . import orchestrator
    try:   # no question asked: a task said in plain words, read on the PC (orchestrator.py)
        orchestrator.config()
    except Refused:   # no reader on this instance: what was typed is the goal of a new task, as before
        _new_draft(st, goal=text)
        return _draft_next(con, st)
    return new_ask(con, st, text)


# ---- talking to Telegram ----------------------------------------------------------------------------------------

def track(chat: str, message_id, task: int | None = None, status: str = "") -> None:
    """A message in the chat besides the menu (a notification, an answer, a typed text): what /clear deletes.
    `task` + `status`: a task's notification, which sweep() deletes once the task is no longer in that status."""
    if not message_id:
        return
    sh = _shared()
    try:
        sh.execute("insert or ignore into telegram_msgs (chat_id, message_id, at, instance, task_id, status) values (?, ?, ?, ?, ?, ?)",
                   (str(chat), int(message_id), time.time(), INSTANCE if task else None, task, status or None))
        sh.commit()
    finally:
        sh.close()


def retire(task: int, keep_status: str = "", sweep_all: bool = False) -> int:
    """Delete this instance's notifications of a task, but those announcing `keep_status` (the task's current one).
    A message past Telegram's 48 h is forgotten by the bot: the row goes anyway."""
    sh = _shared()
    try:
        rows = sh.execute("select chat_id, message_id from telegram_msgs where instance=? and task_id=? and coalesce(status,'')!=?",
                          (INSTANCE, task, keep_status)).fetchall()
        sh.execute("delete from telegram_msgs where instance=? and task_id=? and coalesce(status,'')!=?",
                   (INSTANCE, task, keep_status))
        sh.commit()
    finally:
        sh.close()
    for chat, mid in rows:
        _safe("deleteMessage", {"chat_id": chat, "message_id": mid})
    return len(rows)


def sweep() -> int:
    """Handled means gone: a task's notification (login, captcha, 2FA, click to approve, result to check...) is
    deleted as soon as its task left that status (done by hand, skipped, approved, resumed, deleted), so the chat
    keeps what is still current. A « done » / « failed » stays until its task is deleted."""
    sh = _shared()
    try:
        tasks = [r[0] for r in sh.execute("select distinct task_id from telegram_msgs where instance=? and task_id is not null", (INSTANCE,))]
    finally:
        sh.close()
    if not tasks:
        return 0
    con = db.connect(readonly=True)
    try:
        now = {t: (con.execute("select status from tasks where id=?", (t,)).fetchone() or [None])[0] for t in tasks}
    finally:
        con.close()
    return sum(retire(t, st or "\0") for t, st in now.items())


def clear(chat: str, keep: int | None) -> int:
    """Delete every message of the chat the bot knows of, but the menu. Telegram lets a bot delete one only within
    48 h: older ones are forgotten (they stay on the phone). Returns how many went."""
    sh = _shared()
    try:
        ids = [r[0] for r in sh.execute("select message_id from telegram_msgs where chat_id=? and at > ? and message_id != ?",
                                         (chat, time.time() - 47 * 3600, keep or 0))]
        sh.execute("delete from telegram_msgs where chat_id=? and message_id != ?", (chat, keep or 0))
        sh.commit()
    finally:
        sh.close()
    for i in range(0, len(ids), 100):
        _safe("deleteMessages", {"chat_id": chat, "message_ids": ids[i:i + 100]})
    return len(ids)


def _show(chat: str, st: dict, text: str, kb: list) -> None:
    """Draw on the chat's one menu message (pinned), in place. A new one is sent and pinned only when it is gone."""
    if len(text) > MSG_MAX:   # cut on a line: never inside a tag or an entity
        text = text[:MSG_MAX].rsplit("\n", 1)[0] + "\n…"
    body = {"chat_id": chat, "text": text, "parse_mode": "HTML", "disable_web_page_preview": True,
            "reply_markup": {"inline_keyboard": kb}}
    st["shown"] = _key(text + json.dumps(kb))
    if st.get("menu"):
        try:
            _api("editMessageText", {**body, "message_id": st["menu"]})
            return
        except urllib.error.HTTPError as exc:
            if "not modified" in exc.read().decode(errors="replace"):
                return   # « Actualiser » with nothing new
    r = _api("sendMessage", body)
    old, st["menu"] = st.get("menu"), (r.get("result") or {}).get("message_id")
    if old:
        _safe("deleteMessage", {"chat_id": chat, "message_id": old})
    _safe("pinChatMessage", {"chat_id": chat, "message_id": st["menu"], "disable_notification": True})


# The screens that follow the DB by themselves (refresh()): a form, a question or a confirmation never moves under
# the thumb.
VIEWS = {"home", "profiles", "profile", "accounts", "tasks", "task", "paused", "schedules", "schedule", "ask"}
_view: list = []   # the last view drawn by this thread: (name, args)


def _viewed(name: str, *args) -> None:
    _view[:] = [name, list(args)]


def _render_view(con, view: list) -> tuple[str, list]:
    name, args = view
    return {"home": home, "profiles": profiles, "profile": profile, "accounts": accounts, "tasks": tasks, "task": task,
            "paused": paused, "schedules": schedules, "schedule": schedule_view, "ask": ask_view}[name](con, *args)


def _notification_row(con, tid: int) -> list:
    """The buttons of a human-step notification: the take-over link and « Ignorer »."""
    from . import remote
    t = con.execute("select * from tasks where id=?", (tid,)).fetchone()
    link = remote.link_of(t) if t else None
    return [b for b in (_url("Open to log in", link or ""), ignore_button(tid)) if b]


def _notification_tap(con, parts: list[str], src: dict, chat_id: str, cb: dict, stale: bool) -> None:
    """« Skip » on a notification: asked « Yes / No » first; done, the message keeps a line « Skipped » and a link
    to the task."""
    kind, tid, mid = parts[0], int(parts[2]), src.get("message_id")
    edit = {"chat_id": chat_id, "message_id": mid}
    if kind == "ign":
        row = [{"text": "Yes, skip this step", "callback_data": f"igy|{INSTANCE}|{tid}"},
               {"text": "No", "callback_data": f"ign0|{INSTANCE}|{tid}"}]
        _safe("answerCallbackQuery", {"callback_query_id": cb["id"], "text": "The task will go on without this site. Sure?"})
        _safe("editMessageReplyMarkup", {**edit, "reply_markup": {"inline_keyboard": [row]}})
        return
    if kind == "ign0" or stale:
        note = "Too old (the PC was not reading the phone): do it again" if stale else "Nothing skipped"
        _safe("answerCallbackQuery", {"callback_query_id": cb["id"], "text": note, "show_alert": stale})
        _safe("editMessageReplyMarkup", {**edit, "reply_markup": {"inline_keyboard": _rows(_notification_row(con, tid))}})
        return
    note = ignore(con, tid)
    _safe("answerCallbackQuery", {"callback_query_id": cb["id"], "text": note[:190]})
    old = (src.get("text") or "").split("\n", 1)
    text = (f"<b>{_esc(old[0])}</b>" + (f"\n{_esc(old[1])}" if len(old) > 1 else "") if old[0] else "")
    text += f"\n<i>Skipped from the phone at {_hm(_now())}</i>"
    _safe("editMessageText", {**edit, "text": text, "parse_mode": "HTML", "disable_web_page_preview": True,
                              "reply_markup": {"inline_keyboard": _rows([_url("Open task", task_url(tid))])}})


def handle(update: dict, stale: bool = False) -> None:
    """One update for this instance. Never raises for a bad input: the phone is told instead. `stale`: it waited in
    Telegram while nobody read the bot (read_once): nothing destructive runs from it."""
    chat_id = str(os.environ.get("TELEGRAM_CHAT_ID", ""))
    cb, msg = update.get("callback_query"), update.get("message")
    src = (cb.get("message") if cb else msg) or {}
    if not chat_id or str((src.get("chat") or {}).get("id") or "") != chat_id:
        if cb:   # a stranger's tap: answered (its spinner stops), never acted on
            _safe("answerCallbackQuery", {"callback_query_id": cb["id"], "text": "Refused"})
        return
    stale = stale or bool(update.get("stale")) or bool(msg and msg.get("date") and _now() - msg["date"] > STALE_S)
    st = _chat(chat_id)
    con = db.connect()
    _view.clear()
    _ctx.update(st=st, chat=chat_id, stale=stale)
    prev = st.get("screen")
    try:
        if cb:
            parts = (cb.get("data") or "").split("|")
            if parts[0] in ("ign", "igy", "ign0") and len(parts) == 3 and parts[2].isdigit():   # a notification's button
                _notification_tap(con, parts, src, chat_id, cb, stale)
                return
            toast, alert = "", False
            try:
                text, kb, toast = on_tap(con, st, parts[2], parts[3:])
            except (Refused, ValueError, IndexError, KeyError) as exc:
                text, kb = None, None
                toast, alert = _cap(fr(exc))[:190] or "Action not possible", True
            except Exception as exc:
                text, kb = None, None
                toast, alert = "Error: see the PC service's log", True
                print(f"telegram: tap {parts}: {exc!r}", flush=True)
            _safe("answerCallbackQuery", {"callback_query_id": cb["id"], "text": toast, "show_alert": alert})
            if text is not None:
                if src.get("message_id") != st.get("menu"):   # a button of an old menu: it goes, the pinned one answers
                    _safe("deleteMessage", {"chat_id": chat_id, "message_id": src.get("message_id")})
                _show(chat_id, st, text, kb)
        elif msg.get("text"):
            # what was typed is read, then deleted: the chat holds the menu, not the conversation
            _safe("deleteMessage", {"chat_id": chat_id, "message_id": msg.get("message_id")})
            raw = msg["text"].strip()
            cmd = raw.split()[0].split("@")[0].lower() if raw.startswith("/") else ""
            if cmd == "/clear":
                clear(chat_id, st.get("menu"))
                st["waiting"] = None
                st.pop("draft", None)
                text, kb = home(con)
            elif stale and not cmd:   # typed while nobody read the bot: shown back, not acted on
                what = st.get("waiting")
                text, kb = retry(st, what, st.get("arg", ""),
                                 f"Message from {_hm(msg.get('date') or _now())}: too old, not processed. Send it again if it still applies", raw)
            else:
                if cmd == "/menu" and st.get("menu"):   # asked for by name: the menu comes back to the bottom of the chat
                    _safe("deleteMessage", {"chat_id": chat_id, "message_id": st["menu"]})
                    st["menu"] = None
                try:
                    text, kb = on_text(con, st, msg["text"])
                except (Refused, ValueError) as exc:
                    _view.clear()
                    text, kb = f"⚠️ {_esc(_cap(fr(exc)))}", [[_btn("← Back", "x")]]
            _show(chat_id, st, text, kb)
        st["screen"] = list(_view) if _view and _view[0] in VIEWS else None
        if _view:   # a plain screen: no question or confirmation pending
            st.pop("back", None)
        elif prev and not st.get("back"):   # a question or confirmation: « Annuler » returns to the screen it came from
            st["back"] = prev
    finally:
        con.close()
        _save(chat_id, st)


# Names the instances had before the 22/11/2026 rename: buttons and chat states written then still carry them.
OLD_NAMES = {"jev-administrator": "browsie", "browser-agents": "browsie"}


def _current(name: str | None) -> str | None:
    return OLD_NAMES.get(name, name) if name else name


def refresh() -> None:
    """The pinned menu follows the DB like the back-office page: its screen drawn again, edited when it changed."""
    chat = str(os.environ.get("TELEGRAM_CHAT_ID", ""))
    st = _chat(chat) if chat else {}
    if not (st.get("menu") and st.get("screen")) or st.get("waiting") or (_current(st.get("instance")) or INSTANCE) != INSTANCE:
        return
    _ctx.update(st=st, chat=chat, stale=False)
    con = db.connect(readonly=True)
    try:
        text, kb = _render_view(con, st["screen"])
    except Refused:   # the profile or task it showed is gone
        text, kb = home(con)
        st["screen"] = ["home", []]
    finally:
        con.close()
    if _key(text + json.dumps(kb)) != st.get("shown"):
        _show(chat, st, text, kb)
        _save(chat, st)


def _safe(method: str, body: dict) -> None:
    try:
        _api(method, body)
    except (OSError, ValueError):
        pass


# ---- the reader: one per bot on the machine, a thread of the reconciler --------------------------------------------

def _target(update: dict) -> str:
    cb = update.get("callback_query")
    if cb:
        parts = (cb.get("data") or "").split("|")
        return _current(parts[1]) if len(parts) > 2 and parts[0] in ("m", "ign", "igy", "ign0") else INSTANCE
    chat = str(((update.get("message") or {}).get("chat") or {}).get("id") or "")
    return _current(_chat(chat).get("instance")) or INSTANCE if chat else INSTANCE   # typed text: the instance that asked


def _state(sh, key: str) -> str | None:
    row = sh.execute("select value from telegram_state where key=?", (key,)).fetchone()
    return row[0] if row else None


def read_once(timeout: int = POLL_S) -> int:
    """One getUpdates (long poll): this instance's updates are handled here, the others queued in shared.db. Updates
    found after a gap in reading longer than STALE_S (the reconciler was down) are stale: a tap has no date of its own,
    the gap is the only clue, and such a tap never stops, deletes or ignores anything."""
    sh = _shared()
    try:
        offset = int(_state(sh, "offset") or 0)
        polled = float(_state(sh, "polled_at") or 0)
    finally:
        sh.close()
    got = _api("getUpdates", {"offset": offset, "timeout": timeout, "allowed_updates": ["callback_query", "message"]},
               timeout=timeout + 15)
    now = _now()
    stale = bool(polled) and now - polled > STALE_S
    ups = got.get("result") or []
    if not ups and now - polled < 30:
        return 0
    sh = _shared()
    try:   # the offset is saved before acting: an update is handled at most once (never a task created twice)
        sh.execute("insert or replace into telegram_state (key, value) values ('polled_at', ?)", (str(now),))
        if ups:
            sh.execute("insert or replace into telegram_state (key, value) values ('offset', ?)",
                       (str(max(u["update_id"] for u in ups) + 1),))
        for u in ups:
            if _target(u) != INSTANCE:
                sh.execute("insert into telegram_updates (instance, payload, at) values (?, ?, ?)",
                           (_target(u), json.dumps({**u, "stale": True} if stale else u), time.time()))
        sh.commit()
    finally:
        sh.close()
    for u in ups:
        if _target(u) == INSTANCE:
            _handle_logged(u, stale)
    return len(ups)


def drain() -> int:
    """Updates another instance's reader queued for this one."""
    sh = _shared()
    try:
        rows = sh.execute("select id, payload, at from telegram_updates where instance=? and done=0 order by id", (INSTANCE,)).fetchall()
        for r in rows:
            sh.execute("update telegram_updates set done=1 where id=?", (r[0],))
        sh.execute("delete from telegram_updates where done=1 and at < ?", (time.time() - 86400,))
        sh.commit()
    finally:
        sh.close()
    for r in rows:
        _handle_logged(json.loads(r[1]), _now() - r[2] > STALE_S)
    return len(rows)


def _handle_logged(u: dict, stale: bool = False) -> None:
    try:
        handle(u, stale)
    except Exception as exc:   # one bad update never stops the bot
        print(f"telegram: update {u.get('update_id')}: {exc!r}", flush=True)


def serve_forever() -> None:
    load_env()
    if not (os.environ.get("TELEGRAM_BOT_TOKEN") and os.environ.get("TELEGRAM_CHAT_ID")):
        return
    SHARED.mkdir(parents=True, exist_ok=True)
    lock = open(SHARED / "telegram.lock", "w")
    reader, fails = False, 0
    while True:
        try:
            if not reader:
                try:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    reader = True
                    _safe("setMyCommands", {"commands": COMMANDS})
                    print("telegram: menu bot reading", flush=True)
                except OSError:
                    pass   # another instance's reconciler reads the bot: take what it queued for us
            if reader:
                read_once()
            drain()
            refresh()
            sweep()
            if not reader:
                time.sleep(0.5)
            fails = 0
        except Exception as exc:
            fails += 1
            print(f"telegram: {exc!r}", flush=True)
            time.sleep(min(60, 2 ** fails))


_thread = None


def start() -> None:
    """The bot thread of this process (the reconciler); idempotent."""
    global _thread
    if _thread is None:
        _thread = threading.Thread(target=serve_forever, daemon=True, name=f"telegram-{INSTANCE}")
        _thread.start()
