"""The Telegram bot: what needs a quick answer, and nothing else. The app has the rest.

One living message. A notification says who needs what in a line or two, with the buttons that answer it; tapped, it becomes the
screen itself, in place. /menu says what is going on (who needs you, who is at work, what got done today) and opens a task: its
card, « Read and approve », « Take over », « Done », « Skip », « Reply », « Stop », « Run ». Any text is a new task said in plain words
(orchestrator.py): the PC reads it, the bot says what it understood, one tap starts it; with no reader set up the text is the goal
as it is, and the bot asks which agent. A text sent as Telegram's own reply to a task's message goes to that task. Profiles, accounts,
schedules, paused sites, models and settings are the app's: tests/test_parity.py holds, for each action of the page, the button here
or the reason why the phone does without.

Like the back-office, the bot writes only wishes through service.py, signing.py and human.py: the reconciler and launcher.py act on
them, the bot never runs a task or `claude` itself.

What protects a thumb: anything that stops, skips or ends asks first; the text to sign is shown whole and never redrawn under the
finger, and the tap carries its fingerprint; « Cancel » goes back to the screen the question came from; a typed text that is refused
comes back in the error with the question still open; a tap or text older than STALE_S (left in Telegram while nobody read the bot)
never runs one of those actions; a PC that is silent says so.

Raw Bot API (urllib, no library): a framework wants to own the polling loop, and a bot has one reader per machine.
The reader is a thread of the reconciler (start()) that holds a lock in the shared directory and long-polls
getUpdates, so a tap is answered within a second. A button names its instance (`m|<instance>|...`);
an update for another instance goes to shared.db, where that instance's thread takes it. Typed text goes to the
instance that asked the question, else to the reader's (one bot per instance on this machine today: no picker).
Only TELEGRAM_CHAT_ID counts; anything else is dropped silently. A button's data stays under Telegram's 64 bytes
whatever the profile's name (_ref: a long name travels as a short hash).
"""
import contextlib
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

from . import db, service
from .human import HUMAN_STEPS, ignored_sites  # noqa: F401  (cli imports ignored_sites from here)
from .passwords import hide
from .runtime import INSTANCE, SHARED, load_env
from .service import Refused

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
POLL_S = 3           # getUpdates long-poll: a tap returns at once; idle, the screen is redrawn this often
PAGE = 8             # tasks per screen
HOME_MAX = 5         # tasks waiting for you on the first screen
STALE_S = 600        # a tap or text older than this (nobody read the bot meanwhile) never stops, skips, signs or starts
RESULT_CUT = 700     # characters of a result on the task's card; « Full result » sends the rest
MSG_MAX = 4000       # one Telegram message (its limit is 4096)
TOO_OLD = "That tap is too old (the PC was not reading the phone): do it again"
CONFETTI = "5046509860389126442"   # Telegram's own 🎉 effect, on what you approved once it went through
COMMANDS = [{"command": "menu", "description": "What is going on"},
            {"command": "task", "description": "New task"},
            {"command": "tasks", "description": "All tasks"},
            {"command": "clear", "description": "Clean up this chat"}]
COMMAND_ALIASES = {"/new": "/task", "/tache": "/task", "/taches": "/tasks"}
DEPTH_NAME = {"rapide": "Quick", "normal": "Normal", "fond": "Thorough"}   # the page's words (ui.js DEPTHS)
TASK_FR = {"en_attente": "waiting", "en_cours": "running", "login": "login needed", "captcha": "captcha",
           "2fa": "2FA code", "a_valider": "ready to send", "a_verifier": "result to check", "bloque": "site blocked",
           "termine": "done", "echec": "failed", "annulee": "cancelled"}   # the stored statuses a service message quotes (fr)
ICON = {"en_attente": "⏳", "en_cours": "⚙️", "login": "🔑", "captcha": "🧩", "2fa": "🔢", "a_valider": "✍️",
        "a_verifier": "👀", "bloque": "🚧", "termine": "🎉", "echec": "💥", "annulee": "🚫"}
# a task in one line, on its card and in its notification: {a} is the agent, then the site when there is one
SAY = {"en_attente": ("{a} is waiting to start", ""), "en_cours": ("{a} is on it", ""), "login": ("{a} needs you to log in", "to"),
       "captcha": ("{a} is stuck on a captcha", "on"), "2fa": ("{a} needs a code", "for"), "a_valider": ("{a} needs your last click", "on"),
       "a_verifier": ("{a} wants you to check this", ""), "bloque": ("{a} is blocked", "by"), "termine": ("{a} did it", ""),
       "echec": ("{a} did not make it", ""), "annulee": ("{a} was stopped", "")}
TAKE = {"login": "📱 Log in", "captcha": "📱 Solve it", "2fa": "📱 Enter the code", "bloque": "📱 Take a look"}   # else « Take over »
WISH_FR = {"stop": "Stopping…", "delete": "Deleting…", "termine": "Finishing…"}
_STATUS_RX = re.compile(r"(?<![\w/.])(" + "|".join(sorted(TASK_FR, key=len, reverse=True)) + r")(?![\w/.])")
_PLAIN_WORDS = ("login",)   # also an ordinary English word ("the login page"): replaced only where a status stands alone
# taps that stop, skip, sign, end or launch something: refused when the update is older than STALE_S
DESTRUCTIVE = {"tSx", "tix", "tf", "tVx", "tGx", "tL", "ac", "aR", "aX", "aP", "dok"}

# the update being handled: the chat's state (the list a task was opened from), the chat, its age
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


def _lead(text: str, whole: bool = False) -> str:
    """What answers, without the detail a heading opens after it: cut where the app folds it (ui.js `renderAnswer`)."""
    text = text.strip()
    m = None if whole or "```" in text else re.search(r"^#{1,4}\s", text, re.M)
    lead = text[:m.start()].strip() if m else ""
    if len(lead.split()) < 8 or lead.endswith(":") or len(text[m.start():].split()) < 40:
        return text
    return lead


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
    if "[use]" in s:   # engines.py names a line of config.toml and its path: nothing to do about it from a phone
        return "No AI is set up yet: pick one in the app, under Settings."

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


def _cb(*parts) -> str:
    data = "|".join(["m", INSTANCE, *map(str, parts)])
    if len(data.encode()) > 64:   # Telegram's limit: a truncated name would act on another profile
        raise ValueError(f"callback_data too long: {data}")
    return data


def _btn(text: str, *parts, style: str = "") -> dict:
    """`style`: success (green), danger (red) or primary (blue); an older Telegram shows its plain button."""
    return {"text": text, "callback_data": _cb(*parts), **({"style": style} if style else {})}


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


def ignore(con, tid: int) -> str:
    """The human will not do this task's step: skip that site, go on (human.ignore). Returns the line for the phone."""
    from . import human
    try:
        return _cap(human.ignore(con, tid, "Telegram"))
    except Refused as exc:
        return f"{_cap(fr(exc))}."


# ---- the chat's state: the question waiting for a text, the task being written ----------------------------------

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

def _label(key: str) -> str:
    """A readable engine name, favorites or catalog picks (`openrouter/...`, `opencode/...`)."""
    from .launcher import engine_entry, engines
    hit = engines().get(key) or engine_entry(key) or {}
    return hit.get("label", key or "Claude").removeprefix("Claude ")


def _engine(t=None) -> str:
    """What « Run » starts: the task's own AI, else the default of « Settings ». Never « My Claude », chosen task by task in the app."""
    from .launcher import engines, resume_engine
    own = t["launch_engine"] if t is not None else ""
    return own if own and not (engines().get(own) or {}).get("full") else resume_engine()


def task_url(tid: int) -> str:
    """The task itself in the back-office (the page opens it from its hash)."""
    return f"{service.backoffice_base()}/#tasks/{tid}"


def _app(tid: int | None = None) -> dict | None:
    return _url("🖥 Open app", task_url(tid) if tid else f"{service.backoffice_base()}/")


def _pname(n: str) -> str:
    fixed = {service.DEFAULT: "Browsie", service.EPHEMERAL: "A fresh browser"}.get(n)
    if fixed or not n:
        return fixed or ""
    with contextlib.closing(db.connect()) as con:
        return service.shown_name(con, n)


def _profiles(con) -> list[str]:
    """The agents a phone may give a task to: one being deleted is not offered."""
    return [r[0] for r in con.execute("select name from identities where parent is null and name!=? and desired!='deleted' order by name",
                                      (service.EPHEMERAL,))]


def _task_row(con, tid: int):
    t = con.execute("select * from tasks where id=?", (tid,)).fetchone()
    if not t:
        raise Refused(f"Task #{tid} not found")
    return t


TODO = (*db.NEEDS_HUMAN, "a_verifier")   # « Needs you », as the back-office counts it (ui.js toTreat)
SEGS = {"todo": ("👋 You", TODO), "open": ("⚙️ Going", ("en_cours", "en_attente")), "done": ("🏁 Done", tuple(db.DONE))}


def _in(statuses) -> str:
    return f"status in ({','.join(repr(s) for s in statuses)})"


def _pc(con) -> str:
    """Said only when the PC does not act on taps (the reconciler's heartbeat, as the page's health banner)."""
    beat = (db.get_meta(con).get("reconciler_beat") or {}).get("value")
    if beat and _now() - beat <= 60:
        return ""
    return "\n\n⚠️ Your PC " + (f"has been silent for {_dur(_now() - beat)}" if beat else "has not started Browsie yet") + ": nothing moves until it is back."


def _site(t, seal: dict | None = None) -> str:
    from .human import step_site
    return (seal["site"] if seal else step_site(t) if t["status"] in db.NEEDS_HUMAN else "").removeprefix("www.")


def no_link(s: str) -> str:
    """A site or an account as plain words: Telegram makes a link of it, to the site on the phone (not in the agent's browser) or to
    a stranger of that name on Telegram."""
    return re.sub(r"(?<=\w)\.(?=\w)|(?<=@)(?=\w)", lambda m: "\u2060" + m[0], s)


def headline(t, rich: bool = True) -> str:
    """The task in one line: « ✍️ pro needs your approval on x.com ». `rich`: for an HTML message."""
    from . import signing
    seal, st = signing.shown(t), t["status"]
    icon, (say, on) = ICON.get(st, "•"), SAY.get(st, ("{a}: " + st, ""))
    if signing.busy(t):
        icon, say, on = "⏳", "{a} is " + ("saving your text" if t["signing"] == "retype" else "pressing the button you approved"), ""
    elif seal:
        say = "{a} needs your approval"
    elif st == "a_valider":
        icon = "👆"
    elif db.can_resume(t):
        icon, say = "😴", "{a} stopped moving " + _dur(_now() - t["updated_at"]) + " ago"
    elif st in ("en_attente", "en_cours") and t["launch"] == "demandee":
        say = "{a} is starting"
    elif st == "en_cours":
        say += " · " + _dur(_now() - t["created_at"])
    site = _site(t, seal)
    esc = _esc if rich else str
    name = f"<b>{esc(_pname(t['identity']))}</b>" if rich else _pname(t["identity"])
    return f"{icon} {say.format(a=name)}" + (f" {on} {no_link(esc(site)) if rich else site}" if on and site else "")


# a detail that only repeats the status and its address: the headline has said it
_BARE = re.compile(r"(?:(?:login|2FA code|captcha|connexion|site|final|last)\b[\w ]{0,24} )?(?:on |sur )?https?://\S+|click “[^”]*”", re.I)


def said(t) -> str:
    """What the task says of its state beyond the headline, '' when it adds nothing."""
    d = " ".join(_old_detail(t["detail"] or "").split())
    return "" if _BARE.fullmatch(d) or t["status"] in db.DONE and t["result"] else d


def home(con) -> tuple[str, list]:
    _viewed("home")
    count = lambda where: con.execute(f"select count(*) from tasks where {where}").fetchone()[0]
    you, going = count(_in(TODO)), count("status='en_cours'")
    midnight = time.mktime((*time.localtime(_now())[:3], 0, 0, 0, 0, 0, -1))
    done = count(f"status='termine' and quiet=0 and updated_at>={midnight}")
    text = (f"👋 <b>{_n(you, 'task needs', 'tasks need')} you</b>" if you else "⚙️ <b>All good, I'm on it</b>" if going else "😴 <b>All quiet</b>")
    facts = ([f"⚙️ {going} at work"] if going else []) + ([f"🎉 {done} done today"] if done else [])
    text += ("\n" + " · ".join(facts) if facts else "") + "\n\n<i>Tell me what you need, in your own words.</i>" + _pc(con)
    rows = con.execute(f"select * from tasks where {_in(TODO)} order by updated_at desc limit ?", (HOME_MAX,)).fetchall()
    return text, _rows(*[[_task_btn(t)] for t in rows],
                       [_btn(f"👋 All {you}", "tl", "todo", 0) if you > HOME_MAX else None, _btn("📋 Tasks", "tl", "open" if going else "done", 0), _app()])


def _task_btn(t) -> dict:
    from . import signing
    seal = signing.shown(t)
    return _btn(f"{'👆' if t['status'] == 'a_valider' and not seal else ICON.get(t['status'], '•')} {_pname(t['identity'])} · {' '.join(hide(t['goal']).split())[:40]}",
                "tG" if seal else "t", t["id"])


def tasks(con, seg: str = "open", offset: int = 0) -> tuple[str, list]:
    seg = seg if seg in SEGS else "open"
    _viewed("tasks", seg, offset)
    where = _in(SEGS[seg][1]) + (" and quiet=0" if seg == "done" else "")   # an ended test is the app's business
    n = con.execute(f"select count(*) from tasks where {where}").fetchone()[0]
    rows = con.execute(f"select * from tasks where {where} order by {'id' if seg == 'open' else 'updated_at'} desc limit ? offset ?", (PAGE, offset)).fetchall()
    tabs = [_btn(("• " if k == seg else "") + label, "tl", k, 0) for k, (label, _) in SEGS.items()]
    empty = {"todo": "Nobody needs you. Enjoy.", "open": "Nobody is working right now.", "done": "Nothing finished yet."}[seg]
    text = f"<b>{SEGS[seg][0]}</b>" + (f" · {n}" if n else f"\n{empty}") + _pc(con)
    return text, _rows(tabs, *[[_task_btn(t)] for t in rows],
                       [_btn("← Newer", "tl", seg, max(0, offset - PAGE)) if offset else None,
                        _btn("Older →", "tl", seg, offset + PAGE) if offset + PAGE < n else None],
                       [_btn("← Menu", "h")])


def _back_btn() -> dict:
    lst = _ctx["st"].get("list")
    return _btn("← Back", "tl", *lst) if lst else _btn("← Menu", "h")


def _goal(t, n: int = 160) -> str:
    from .cli import brief
    return f"<i>{_esc(brief(t['goal'], n))}</i>"


def task(con, tid: int) -> tuple[str, list]:
    """A task's card: who, what, and what you can do about it."""
    from . import remote, signing
    from .cli import _domains, brief
    _viewed("task", tid)
    t = _task_row(con, tid)
    status, wish = t["status"], t["wish"]
    lines = [headline(t), _goal(t)]
    note = said(t)
    if note:
        lines.append(_esc(brief(_domains(note), 280)))
    answer = _lead(t["result"] or "", t["depth"] == "fond")
    cut = len(answer) > RESULT_CUT or len(answer) < len((t["result"] or "").strip())
    if t["result"]:
        lines.append(f"\n<blockquote>{_rich(answer[:RESULT_CUT].rstrip())}{'…' if len(answer) > RESULT_CUT else ''}</blockquote>")
    if t["followup"]:
        lines.append("💬 Your note is waiting for its next turn.")
    if wish:
        lines.append("⏳ " + WISH_FR.get(wish, "One moment…"))
    rows, busy = [], signing.busy(t)
    launching = t["launch"] in ("demandee", "en_cours")
    orphan = db.can_resume(t)
    if status in db.NEEDS_HUMAN and not busy:
        if signing.shown(t) and not launching:
            rows.append([_btn("✅ Read and approve", "tG", tid, style="success")])
        rows.append([_url(TAKE.get(status, "📱 Take over"), remote.link(tid))])
        if not wish:
            rows.append([_btn("✅ Done", "tV" if status == "a_valider" else "tf", tid), _btn("Skip", "ti", tid)])
    elif status == "a_verifier" and not wish:
        rows.append([_btn("👍 Looks good", "tV", tid, style="success")])
    elif status in db.ACTIVE and not busy:   # the agent at work (watch.py)
        rows.append([_url("👀 Watch", remote.watch_link(t) or "")])
    if (status == "en_attente" or orphan) and not launching and not wish:
        engine = _engine(t)
        rows.append([_btn(f"▶️ {'Wake it up' if orphan else 'Start'} ({_label(engine)})", "tL", tid, engine, style="success") if engine else None])
    if not wish and not busy:
        rows.append([_btn("💬 Reply", "tc", tid), None if status in db.DONE else _btn("⏹ Stop", "tS", tid)])
    if cut:
        rows.append([_btn("📄 Full result", "tR", tid)])
    return "\n".join(lines) + _pc(con), _rows(*rows, [_app(tid), _back_btn()])


def confirm(question: str, yes: tuple, no: tuple, yes_label: str = "Yes", style: str = "") -> tuple[str, list]:
    """Asked before anything that stops, skips or ends: a thumb slips."""
    return question, _rows([_btn(yes_label, *yes, style=style), _btn("No", *no)])


def task_stop_confirm(con, tid: int) -> tuple[str, list]:
    t = _task_row(con, tid)
    if t["status"] in db.DONE:
        raise Refused(f"Task #{tid} is already {TASK_FR[t['status']]}")
    return confirm(f"⏹ Stop <b>{_esc(_pname(t['identity']))}</b>?\n{_goal(t)}", ("tSx", tid), ("t", tid), "Yes, stop", "danger")


def task_ignore_confirm(con, tid: int) -> tuple[str, list]:
    t = _task_row(con, tid)
    if t["status"] == "a_valider":   # the final click will not be made (human.ignore)
        from .human import actions, terminal_drives
        row = {**dict(t), "terminal": terminal_drives(con, t)}
        return confirm(f"Skip this one?\n{_esc(actions(row)['skip_confirm'])}", ("tix", tid), ("t", tid), "Yes, skip")
    if t["status"] not in HUMAN_STEPS:
        raise Refused(f"Task #{tid}: nothing to skip ({TASK_FR.get(t['status'], t['status'])})")
    return confirm(f"Go on without {_esc(_site(t) or 'this site')}?\n{_goal(t)}", ("tix", tid), ("t", tid), "Yes, skip")


def task_finish_confirm(con, tid: int) -> tuple[str, list]:
    t = _task_row(con, tid)
    if t["status"] not in ("a_valider", "a_verifier"):
        raise Refused(f"Task #{tid}: nothing to approve ({TASK_FR.get(t['status'], t['status'])})")
    from .human import actions
    q = _esc(actions(t)["confirm"]) if t["status"] == "a_valider" else "👍 Close it as done?"
    return confirm(f"{q}\n{_goal(t)}", ("tVx", tid), ("t", tid), "✅ Yes, done", "success")


def task_sign_confirm(con, tid: int) -> tuple[str, list]:
    """The text as it will leave, then one tap to sign it: the fingerprint of what is written here goes with the tap."""
    from . import remote, signing
    t = _task_row(con, tid)
    seal = signing.shown(t)
    if not seal:
        raise Refused(f"Task #{tid}: nothing to approve ({TASK_FR.get(t['status'], t['status'])}), open its page")
    quote = lambda x: f"<blockquote>{_esc(x)}</blockquote>"
    named = len(seal["texts"]) > 1
    parts = [(f"<b>{_esc(x['name'])}</b>\n" if x["name"] and (named or not x["long"]) else "") + quote(x["text"]) for x in seal["texts"]]
    if len(seal["button"]) > signing.LABEL_MAX:   # a button cuts its own label: said whole here
        parts.append(f"The button says: <b>{_esc(seal['button'])}</b>")
    parts += [_esc(seal["around"])] if seal["around"] else []
    parts += [f"<blockquote expandable>{_esc(seal['prose'])}</blockquote>"] if seal.get("prose") else []
    parts += ["\n".join(("☑ " if on else "☐ ") + _esc(name) for name, on in seal["boxes"])] if seal["boxes"] else []
    extra = [service.plural(seal[k], one) for k, one in (("images", "image"), ("videos", "video")) if seal[k]]
    if extra:
        parts.append(f"🖼 With {' and '.join(extra)}")
    warn = [w for on, w in ((seal["again"], "⚠️ Already pressed once, and the site did not confirm it. Approving sends it again."),
                            (seal["careful"], "⚠️ This may spend money or erase something."),
                            (seal["beyond"], "<i>Only the form is shown here. Take over to see the whole page.</i>")) if on]
    head = f"✍️ <b>{_esc(_pname(t['identity']))}</b> on {no_link(_esc(_site(t, seal)))}" + (f", as <b>{no_link(_esc(seal['who']))}</b>" if seal.get("who") else "")
    text = "\n\n".join([head, *parts, *warn])
    more = [_url("📱 Take over", remote.link(tid)), _btn("💬 Change it", "tc", tid)]
    last = [_btn("Skip", "ti", tid), _back_btn()]
    if len(text) > MSG_MAX - 50 or seal["cut"]:   # never signed on half a text
        return head + "\n\nThere is too much to read here. Open the page, then approve it there.", _rows(more, last)
    return text, _rows([_btn(f"✅ {seal['approve']}", "tGx", tid, seal["seen"], style="success")], more, last)


def read_to_sign(con, st: dict, tid: int) -> tuple[str, list]:
    """The same screen, and which text it showed: a « yes » typed after it approves that text and no other."""
    from . import signing
    out = task_sign_confirm(con, tid)
    whole = any(str(b.get("callback_data", "")).split("|")[2:3] == ["tGx"] for row in out[1] for b in row if b)
    st["read"] = [tid, signing.shown(_task_row(con, tid))["seen"]] if whole else None
    return out


def draft(con, st: dict) -> tuple[str, list]:
    """A task about to start: who does what. What the sentence said of its sites, level or connection is kept, and told."""
    d = st["draft"]
    who = _pname(d["identity"])
    engine = d["launch"]
    text = f"📝 <b>{_esc(who)}</b> · {_esc(_when(d))}" + (f" · {_esc(_label(engine))}" if engine else "") + f"\n{_esc(hide(d['goal'])[:1500])}{'…' if len(d['goal']) > 1500 else ''}"
    if d.get("autofinish") is None:   # said on the card, and kept as it was said
        d["autofinish"] = service.autofinish_default(con)
    extra = _extras(d)
    go = "🗓 Plan it" if d["cron"] or d["run_at"] else "▶️ Go" if engine else "➕ Add it"
    extra = "\n".join(x for x in (extra, "" if engine else "No AI is set up yet: it waits until you start it in the app.") if x)
    return text + (f"\n<i>{_esc(extra)}</i>" if extra else ""), _rows([_btn(go, "dok", style="success"), _btn("👤 Account", "dP")], [_btn("Cancel", "dc")])


def _when(d: dict) -> str:
    from .orchestrator import when_fr
    return when_fr(d.get("cron") or "", d.get("run_at"))


def _extras(it: dict) -> str:
    from .egress import NAMES
    depth = it.get("depth") or "normal"
    return " · ".join(([", ".join(it["sites"])] if it["sites"] else []) + ([f"undercover: {NAMES[it['egress']].lower()}"] if it["egress"] else [])
                      + ([DEPTH_NAME[depth].lower()] if depth != "normal" else []) + (["in its own browser"] if it["shared"] else [])
                      + (["finishes without asking"] if it.get("autofinish") else []) + (["test, no notification"] if it["quiet"] else []) + ([f"clicks: {it['decision']}"] if it["decision"] else []))


def pick_profile(con, goal: str = "") -> tuple[str, list]:
    from .logins import told_apart
    kb = [_btn(told_apart(con, n), "dp", _ref(n)) for n in _profiles(con)]
    return "👤 <b>Who should do it?</b>" + (f"\n<i>{_esc(goal[:300])}</i>" if goal else ""), _rows(*[kb[i:i + 2] for i in range(0, len(kb), 2)], [_btn("A fresh browser", "dp", service.EPHEMERAL)],
                                               [_btn("Cancel", "dc")])


ASK = {"goal": "✏️ What should I do? (e.g. “Get the prices of the new items on example.com”)",
       "correct": "✏️ What should I change? (e.g. “on the work profile”, “every day at 7:00”)",
       "followup": "💬 Your note for task #{arg}?",
       "sendback": "💬 What should change in task #{arg}? (e.g. “shorter”, “I did the first one, do the rest”)"}


def ask(st: dict, what: str, arg: str = "") -> tuple[str, list]:
    st["waiting"], st["arg"], st["instance"] = what, str(arg), INSTANCE
    return ASK[what].format(arg=_esc(arg)), [[_btn("Cancel", "x")]]


def retry(st: dict, what: str | None, arg: str, why: str, text: str) -> tuple[str, list]:
    """A typed text was refused: it comes back (a <code> block copies in one tap) and the question stays open."""
    if what:
        st["waiting"], st["arg"], st["instance"] = what, arg, INSTANCE
    shown = text[:3000] + ("…" if len(text) > 3000 else "")
    q = ASK[what].format(arg=_esc(arg)) if what in ASK else ""
    return (f"⚠️ {_esc(_cap(why))}\n\nYour text, to correct and send again:\n<code>{_esc(shown)}</code>" + (f"\n\n{q}" if q else ""),
            [[_btn("Cancel", "x")]])


# ---- a task said in plain words (orchestrator.py): the host reads it, the plan is shown, one tap creates it ----

def new_ask(con, st: dict, text: str, parent: int | None = None) -> tuple[str, list]:
    """Typed words, outside a question: the host reads them (orchestrator.tick), this screen follows by itself."""
    from . import orchestrator
    defaults = {"identity": (st.get("prefs") or {}).get("profile", ""), "launch": _engine(), "quiet": False}
    return ask_view(con, orchestrator.add(con, text, "Telegram", None if parent else defaults, parent))


def _item_lines(it: dict, n: int | None = None, cut: int = 500) -> list[str]:
    lines = [(f"{n}. " if n else "") + f"<b>{_esc(_pname(it['identity']))}</b>" + f" · {_esc(it['when'])}"
             + (f" · {_esc(it['launch_label'].removeprefix('Claude '))}" if it["launch"] else " · not started"),
             _esc((goal := hide(it["goal"]))[:cut]) + ("…" if len(goal) > cut else "") or "<i>What should it do?</i>"]
    extra = _extras(it)
    return lines + ([f"<i>{_esc(extra)}</i>"] if extra else []) + [f"⚠️ {_esc(_cap(x))}" for x in it["notes"]]


def ask_view(con, aid: int) -> tuple[str, list]:
    from . import orchestrator
    a = orchestrator.get(con, aid)
    _viewed("ask", aid)
    words = f"<i>“{_esc(a['text'][:300])}{'…' if len(a['text']) > 300 else ''}”</i>"
    drop = _btn("Cancel", "aX", aid)
    if a["status"] in ("demandee", "en_cours"):
        return f"👀 <b>Reading you…</b>\n{words}{_pc(con)}", [[drop]]
    if a["status"] == "erreur":
        return f"🤔 <b>I did not get it</b>\n{_esc(a['message'])}\n{words}{_pc(con)}", _rows([_btn("🔁 Try again", "aR", aid), _btn("📝 Use it as is", "aT", aid)], [drop])
    if a["status"] in ("creee", "annulee"):
        opens = [_btn(f"Task #{c['id']}", "t", c["id"]) for c in a["created"][:8] if c["kind"] == "task"]
        head = "🚫 Dropped" if a["status"] == "annulee" else "🚀 <b>On its way</b>" if opens else "🗓 <b>Planned</b>"
        if a["status"] == "creee" and len((a["plan"] or {}).get("items", [])) == 1:
            head += "\n" + "\n".join(_item_lines(a["plan"]["items"][0], None, 300))
        if "Stopped:" in a["message"] or any(c.get("warning") for c in a["created"]):
            head += f"\n⚠️ {_esc(a['message'])}"
        return head + _pc(con), _rows(*[opens[i:i + 2] for i in range(0, len(opens), 2)], [_app(), _btn("← Menu", "h")])
    items, plan = a["plan"]["items"], a["plan"]
    lines = ["👌 <b>Got it</b>" if len(items) == 1 else f"👌 <b>Got it: {len(items)} tasks</b>"]
    # every task must fit the one message (Telegram cuts at 4096): shorter goals when there are several
    cut = 500 if len(items) == 1 else max(80, 2400 // len(items))
    for i, it in enumerate(items, 1):
        lines += _item_lines(it, i if len(items) > 1 else None, cut) + ([""] if i < len(items) else [])
    lines += [f"💬 {_esc(plan['note'])}"] if plan.get("note") else []
    lines += [f"⚠️ {_esc(a['message'])}"] if a["message"] else []
    planned = all(it["cron"] or it["run_at"] for it in items)
    go = "🗓 Plan it" if planned else "▶️ Go" if any(it["launch"] for it in items) else "➕ Add it"
    complete = not any(it["missing"] for it in items)
    i, it = next(((i, it) for i, it in enumerate(items) if it.get("choices")), (0, {}))
    if it:   # one question at a time, each account is a button
        lines.append("👤 <b>Which account?</b>")
        return "\n".join(lines) + _pc(con), _rows(*[[_btn(_cap(c["handle"] or c["client"] or _pname(c["identity"])) + f" · {c['site']}", "aP", aid, i, n)]
                                                    for n, c in enumerate(it["choices"][:8])], [_btn("✏️ Change", "aC", aid), drop])
    first = _btn(go, "ac", aid, style="success") if complete else None
    who = _btn("👤 Account", "af", aid) if complete and len(items) == 1 else None
    today = _btn("▶️ Plan it and do it now", "ac", aid, "now") if complete and all(it["cron"] for it in items) else None
    return "\n".join(lines) + _pc(con), _rows([first, who, _btn("✏️ Change", "aC", aid)], [today], [drop])


# ---- what a tap or a typed text does --------------------------------------------------------------------------

def _new_draft(st: dict, goal: str, **said) -> None:
    st["draft"] = {"identity": (st.get("prefs") or {}).get("profile", ""), "goal": goal, "sites": [], "launch": _engine(), "shared": False,
                   "quiet": False, "egress": "", "depth": "normal", "decision": "", "cron": "", "run_at": None, **said}
    st["waiting"], st["instance"] = None, INSTANCE


def _draft_next(con, st: dict) -> tuple[str, list]:
    """The task about to start, or the question it still needs: what. Nobody named: the default agent, « Agent » changes it."""
    d = st["draft"]
    if not d["goal"]:
        return ask(st, "goal")
    if d["identity"] != service.EPHEMERAL and d["identity"] not in _profiles(con):
        d["identity"] = service.DEFAULT
    return draft(con, st)


def _submit(con, st: dict) -> tuple[str, list, str]:
    from .orchestrator import create_item
    d = st["draft"]
    made = create_item(con, d, "Telegram")
    st.setdefault("prefs", {})["profile"] = d["identity"]
    st.pop("draft", None)
    if made["kind"] == "task":
        return (*task(con, made["id"]), _cap(made.get("warning") or ("🚀 On its way" if d["launch"] else "Added"))[:190])
    return f"🗓 <b>Planned</b>: {_esc(_when(d))}\n<b>{_esc(d['identity'])}</b> · {_esc(hide(d['goal'])[:300])}", _rows([_app(), _btn("← Menu", "h")]), "Planned"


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
    parts = _chunks(t["result"] or "(no result)")
    for p in parts:
        r = _api("sendMessage", {"chat_id": chat, "text": _rich(p), "parse_mode": "HTML", "disable_web_page_preview": True})
        track(chat, (r.get("result") or {}).get("message_id"))
    return len(parts)


def _reply(con, st: dict, tid: int) -> tuple[str, list]:
    return ask(st, "sendback" if _task_row(con, tid)["status"] in db.NEEDS_HUMAN else "followup", tid)


def on_tap(con, st: dict, action: str, args: list[str]) -> tuple[str, list, str]:
    """A button: (text, keyboard) of the screen to show, and a short toast. Raises Refused (shown as an alert)."""
    from . import human, orchestrator, signing
    a0 = args[0] if args else ""
    st["waiting"] = None
    if action in DESTRUCTIVE and _ctx.get("stale"):
        raise Refused(TOO_OLD)
    if action == "h":
        st.pop("list", None)
        return (*home(con), "")
    if action == "tl":
        st["list"] = [a0 if a0 in SEGS else "open", int(args[1]) if len(args) > 1 else 0]
        return (*tasks(con, *st["list"]), "")
    if action == "x":
        st.pop("draft", None)
        return (*_back(con, st), "Cancelled")
    if action[:1] == "a" and a0.isdigit():   # a task said in plain words
        aid = int(a0)
        if action == "ac":
            created = orchestrator.create(con, aid, "Telegram", now=args[1:] == ["now"])
            a = orchestrator.get(con, aid)
            st.setdefault("prefs", {})["profile"] = a["plan"]["items"][0]["identity"]
            one = created[0]["kind"] == "task" and (len(created) == 1 or args[1:] == ["now"])
            return (*(task(con, created[0]["id"]) if one else ask_view(con, aid)), _cap(next((c["warning"] for c in created if c.get("warning")), "🚀 On its way"))[:190])
        if action == "aP":   # « Which account? »
            i, n = int(args[1]), int(args[2])
            try:
                who = orchestrator.get(con, aid)["plan"]["items"][i]["choices"][n]["identity"]
            except (IndexError, KeyError, TypeError):
                raise Refused("this question is already answered") from None
            a = orchestrator.choose_account(con, aid, i, who, "Telegram")
            made = [c for c in a["created"] or [] if c["kind"] == "task"]
            return (*(task(con, made[0]["id"]) if made else ask_view(con, aid)), "🚀 On its way" if made else "")
        if action == "af":
            it = orchestrator.get(con, aid)["plan"]["items"][0]
            _new_draft(st, it["goal"], **{k: it[k] for k in ("identity", "sites", "launch", "shared", "quiet", "egress", "decision", "cron", "run_at")},
                       depth=it.get("depth", "normal"))
            return (*pick_profile(con, it["goal"]), "")
        if action == "aC":
            return (*ask(st, "correct", aid), "")
        if action == "aR":   # a correction is retried as a correction (its text alone means nothing)
            a = orchestrator.get(con, aid)
            return (*new_ask(con, st, a["text"], a["parent"]), "")
        if action == "aT":   # the words as the goal; of a correction, the first sentence
            a = orchestrator.get(con, aid)
            while a.get("parent"):
                try:
                    a = orchestrator.get(con, a["parent"])
                except Refused:
                    break
            orchestrator.cancel(con, aid)
            _new_draft(st, a["text"])
            return (*_draft_next(con, st), "")
        if action == "aX":
            orchestrator.cancel(con, aid)
            return (*home(con), "Dropped")
        return (*ask_view(con, aid), "")
    if action[:1] == "t" and a0.isdigit():
        tid = int(a0)
        if action == "tL":
            service.request_launch(con, tid, args[1], source="Telegram")
            return (*task(con, tid), "🚀 On its way")
        if action == "tS":
            return (*task_stop_confirm(con, tid), "")
        if action == "tSx":
            service.request_stop(con, tid, source="Telegram")
            return (*task(con, tid), "Stopping")
        if action == "ti":
            return (*task_ignore_confirm(con, tid), "")
        if action == "tix":
            note = ignore(con, tid)
            return (*task(con, tid), note[:190])
        if action == "tf":
            note = human.step_done(con, tid, "Telegram")
            return (*task(con, tid), _cap(note)[:190])
        if action == "tG":
            return (*read_to_sign(con, st, tid), "")
        if action == "tGx":
            note = signing.request(con, tid, args[1], "Telegram", "phone")
            st["cheer"] = tid
            return (*task(con, tid), note[:190])
        if action == "tV":
            return (*task_finish_confirm(con, tid), "")
        if action == "tVx":
            note = human.finish(con, tid, "Telegram")
            return (*task(con, tid), _cap(note)[:190])
        if action == "tc":
            return (*_reply(con, st, tid), "")
        if action == "tR":
            send_result(con, tid)
            return (*task(con, tid), "")
        return (*task(con, tid), "")
    if action in ("dP", "dp", "dc", "dok") and "draft" in st:   # the task about to start
        if action == "dP":
            return (*pick_profile(con, st["draft"]["goal"]), "")
        if action == "dp":
            st["draft"]["identity"] = _deref(con, a0)
            if a0 == service.EPHEMERAL:
                st["draft"]["shared"] = False
        if action == "dc":
            st.pop("draft", None)
            return (*_back(con, st), "Dropped")
        if action == "dok":
            return _submit(con, st)
        return (*_draft_next(con, st), "")
    return (*home(con), "That button is gone. Here is what is going on.")


def on_text(con, st: dict, text: str) -> tuple[str, list]:
    """A typed message: a command, the answer to the question asked, or a new task. A refused answer comes back
    with the question (retry), never lost."""
    text = text.strip()
    if text.startswith("/"):
        cmd, _, rest = text.partition(" ")
        cmd = COMMAND_ALIASES.get(cmd.split("@")[0].lower(), cmd.split("@")[0].lower())
        st["waiting"] = None
        st.pop("draft", None)
        st.pop("list", None)
        if cmd == "/tasks":
            st["list"] = ["open", 0]
            return tasks(con)
        if cmd != "/task":
            return home(con)
        if not rest.strip():
            return ask(st, "goal")
        text = rest.strip()
    what, arg = st.get("waiting"), st.get("arg", "")
    st["waiting"] = None
    try:
        return _answer(con, st, what, arg, text)
    except (Refused, ValueError) as exc:
        return retry(st, what, arg, fr(exc), text)


def _answer(con, st: dict, what: str | None, arg: str, text: str) -> tuple[str, list]:
    from . import human, orchestrator, signing
    if what == "followup":
        service.request_followup(con, int(arg), text, source="Telegram")
        return task(con, int(arg))
    if what == "sendback" and (yes := signing.said_yes(text)) and (seal := signing.shown(_task_row(con, int(arg)))):
        if st.get("read") == [int(arg), seal["seen"]] and yes == "yes" and signing.plain(seal):   # « yes, post it », under the text itself
            signing.request(con, int(arg), seal["seen"], "Telegram", "phone")
            st["cheer"] = int(arg)
            return task(con, int(arg))
        return read_to_sign(con, st, int(arg))   # not read yet, or worth a second look: the text, and its button
    if what == "sendback":   # a waiting task: running again, the AI takes it with the text (human.send_back)
        human.send_back(con, int(arg), text, "Telegram")
        return task(con, int(arg))
    if what == "correct":   # a correction of a plan read: read again, the first plan and the correction together
        return new_ask(con, st, text, int(arg))
    try:   # a task said in plain words, read on the PC (orchestrator.py)
        orchestrator.config()
    except Refused:   # no reader on this instance: what was typed is the goal
        _new_draft(st, text)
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


def _about(chat: str, message_id) -> int | None:
    """The task a message of the chat speaks of: a text sent as a reply to it is for that task."""
    sh = _shared()
    try:
        r = sh.execute("select task_id from telegram_msgs where chat_id=? and message_id=? and instance=?", (chat, message_id or 0, INSTANCE)).fetchone()
        return r[0] if r else None
    finally:
        sh.close()


def _buried(chat: str, menu: int) -> bool:
    """Something came after the menu: an answer drawn on it would be off the screen."""
    sh = _shared()
    try:
        return bool(sh.execute("select 1 from telegram_msgs where chat_id=? and message_id>? limit 1", (chat, menu)).fetchone())
    finally:
        sh.close()


def _untrack(chat: str, message_id) -> None:
    sh = _shared()
    try:
        sh.execute("delete from telegram_msgs where chat_id=? and message_id=?", (chat, message_id))
        sh.commit()
    finally:
        sh.close()


def _fit(text: str) -> str:
    """At most one message: Telegram counts the characters read, not the tags. Cut outside a tag or an entity, what was open is closed."""
    if len(html.unescape(re.sub(r"<[^>]*>", "", text))) <= MSG_MAX:
        return text
    text = re.sub(r"(?:&[^;\s]{0,9}|<[^>]*)$", "", text[:MSG_MAX])
    still: list[str] = []
    for end, name in re.findall(r"<(/?)(\w+)[^>]*>", text):
        still.pop() if end else still.append(name)
    return text + "…" + "".join(f"</{name}>" for name in reversed(still))


def _show(chat: str, st: dict, text: str, kb: list, effect: str = "") -> None:
    """Draw on the chat's one living message, in place. A new one is sent only when it is gone."""
    text = _fit(text)
    body = {"chat_id": chat, "text": text, "parse_mode": "HTML", "disable_web_page_preview": True,
            "reply_markup": {"inline_keyboard": kb}}
    st["shown"] = _key(text + json.dumps(kb))
    if st.get("menu"):
        try:
            _api("editMessageText", {**body, "message_id": st["menu"]})
            return
        except urllib.error.HTTPError as exc:
            if "not modified" in exc.read().decode(errors="replace"):
                return
    old = st.get("menu")
    try:
        r = _api("sendMessage", {**body, "message_effect_id": effect, "disable_notification": True} if effect else body)
    except urllib.error.HTTPError:
        if not effect:
            raise
        r = _api("sendMessage", body)   # an effect this Telegram does not know
    st["menu"] = (r.get("result") or {}).get("message_id")
    if old:
        _safe("deleteMessage", {"chat_id": chat, "message_id": old})


# The screens that follow the DB by themselves (refresh()): a text to sign, a question or a confirmation never moves under
# the thumb.
VIEWS = {"home", "tasks", "task", "ask"}
_view: list = []   # the last view drawn by this thread: (name, args)


def _viewed(name: str, *args) -> None:
    _view[:] = [name, list(args)]


def _render_view(con, view: list) -> tuple[str, list]:
    name, args = view
    return {"home": home, "tasks": tasks, "task": task, "ask": ask_view}[name](con, *args)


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
            toast, alert = "", False
            try:
                text, kb, toast = on_tap(con, st, parts[2] if len(parts) > 2 else "", parts[3:])
            except (Refused, ValueError, IndexError, KeyError) as exc:
                text, kb = None, None
                toast, alert = _cap(fr(exc))[:190] or "Not possible", True
            except Exception as exc:
                text, kb = None, None
                toast, alert = "Something broke on the PC (see its log)", True
                print(f"telegram: tap {parts}: {exc!r}", flush=True)
            _safe("answerCallbackQuery", {"callback_query_id": cb["id"], "text": toast, "show_alert": alert})
            if text is not None:
                here, old = src.get("message_id"), st.get("menu")
                if here != old:   # a notification tapped: it becomes the living message, right under the thumb
                    st["menu"] = here
                    _untrack(chat_id, here)
                    if old:
                        _safe("deleteMessage", {"chat_id": chat_id, "message_id": old})
                _show(chat_id, st, text, kb)
        elif msg.get("text"):
            # what was typed is read, then deleted: the chat holds what is current, not the conversation
            _safe("deleteMessage", {"chat_id": chat_id, "message_id": msg.get("message_id")})
            raw = msg["text"].strip()
            cmd = raw.split()[0].split("@")[0].lower() if raw.startswith("/") else ""
            to = (msg.get("reply_to_message") or {}).get("message_id")
            tid = None if cmd or not to else (prev[1][0] if to == st.get("menu") and prev and prev[0] == "task" else st.get("on") if to == st.get("menu") and not prev else _about(chat_id, to))
            if tid:
                try:
                    _reply(con, st, tid)   # the text answers that question, whatever else was open
                except Refused:   # that task is gone: an ordinary text
                    pass
            if cmd == "/clear":
                clear(chat_id, st.get("menu"))
                for k in ("waiting", "draft", "list"):
                    st.pop(k, None)
                text, kb = home(con)
            elif stale and not cmd:   # typed while nobody read the bot: shown back, not acted on
                text, kb = retry(st, st.get("waiting"), st.get("arg", ""),
                                 f"Message from {_hm(msg.get('date') or _now())}: too old, nothing done. Send it again if it still applies", raw)
            else:
                try:
                    text, kb = on_text(con, st, msg["text"])
                except (Refused, ValueError) as exc:
                    _view.clear()
                    text, kb = f"⚠️ {_esc(_cap(fr(exc)))}", [[_btn("← Back", "x")]]
            if st.get("menu") and (cmd == "/menu" or _buried(chat_id, st["menu"])):   # the answer comes at the bottom of the chat
                _safe("deleteMessage", {"chat_id": chat_id, "message_id": st["menu"]})
                st["menu"] = None
            _show(chat_id, st, text, kb)
        st["screen"] = list(_view) if _view and _view[0] in VIEWS else None
        if text is not None:   # the task a question or a text to sign speaks of: a reply to it goes there
            st["on"] = (_view[1][0] if _view and _view[0] == "task" else int(st["arg"]) if st.get("waiting") in ("followup", "sendback")
                        else int(parts[3]) if cb and parts[2][:1] == "t" and parts[3:] and parts[3].isdigit() else None)
        if _view:   # a plain screen: no question or confirmation pending
            st.pop("back", None)
        elif prev and not st.get("back"):   # a question or confirmation: « Cancel » returns to the screen it came from
            st["back"] = prev
    finally:
        con.close()
        _save(chat_id, st)


# Names the instances had before the 22/11/2026 rename: buttons and chat states written then still carry them.
OLD_NAMES = {"jev-administrator": "browsie", "browser-agents": "browsie"}


def _current(name: str | None) -> str | None:
    return OLD_NAMES.get(name, name) if name else name


def refresh() -> None:
    """The living message follows the DB like the back-office page: its screen drawn again, edited when it changed. What you signed
    comes back as a new message, with confetti, once it went through."""
    chat = str(os.environ.get("TELEGRAM_CHAT_ID", ""))
    st = _chat(chat) if chat else {}
    if not (st.get("menu") and st.get("screen")) or st.get("waiting") or (_current(st.get("instance")) or INSTANCE) != INSTANCE:
        return
    _ctx.update(st=st, chat=chat, stale=False)
    con, effect = db.connect(readonly=True), ""
    try:
        try:
            text, kb = _render_view(con, st["screen"])
        except (Refused, KeyError, TypeError):   # the task it showed is gone, or a screen of an older version
            text, kb = home(con)
            st["screen"] = ["home", []]
        if st.get("cheer"):
            t = con.execute("select status, signing from tasks where id=?", (st["cheer"],)).fetchone()
            if not t or t["status"] != "a_valider" or t["signing"] in ("", "unsure"):
                effect = CONFETTI if t and t["status"] == "termine" and st["screen"] == ["task", [st["cheer"]]] else ""
                st.pop("cheer")
    finally:
        con.close()
    if effect:
        _safe("deleteMessage", {"chat_id": chat, "message_id": st["menu"]})
        st["menu"] = None
    if _key(text + json.dumps(kb)) != st.get("shown") or effect:
        _show(chat, st, text, kb, effect)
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
        return _current(parts[1]) if len(parts) > 2 and parts[0] == "m" else INSTANCE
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
