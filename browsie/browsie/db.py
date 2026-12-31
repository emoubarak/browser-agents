"""One SQLite file is the whole state: identities, tasks, and an event log per task.

Written by the CLI (from the terminal session that drives jev), read by the back-office. The back-office writes
only wishes: a profile's desired state, a new task, a request to launch Claude on a task (the host does the rest).
"""
import datetime as dt
import os
import re
import sqlite3
import tempfile
import time
from pathlib import Path

# The lifecycle a human sees. NEEDS_HUMAN states are the ones with a browser link to act on. `a_verifier`: the autopilot
# (`admin run`) proposed a result that Claude (or you) must check before `termine`. Every list of statuses derives from here.
STATUSES = ("en_attente", "en_cours", "login", "captcha", "2fa", "a_valider", "a_verifier", "bloque", "termine", "echec", "annulee")
NEEDS_HUMAN = ("login", "captcha", "2fa", "a_valider", "bloque")
ACTIVE = ("en_cours", "login", "captcha", "2fa", "a_valider", "a_verifier", "bloque")   # the task still holds its worker
DONE = ("termine", "echec", "annulee")
# What a status is called when a sentence says it (never the stored key): the same words as the page.
STATUS_LABELS = {"en_attente": "waiting", "en_cours": "running", "login": "login needed", "captcha": "captcha",
                 "2fa": "2FA code", "a_valider": "ready to send", "a_verifier": "result to check", "bloque": "site blocked",
                 "termine": "done", "echec": "failed", "annulee": "cancelled"}


def status_label(status: str) -> str:
    return STATUS_LABELS.get(status, status)


# Claude can be launched from the back-office only when nobody drives the task: waiting, a human step done by the user
# (Claude resumes), or a result to check. `en_cours` only through can_resume(): its pilot is gone (nothing touched the
# task for RESUME_AFTER seconds), else two pilots would share one browser.
LAUNCHABLE = ("en_attente", "login", "captcha", "2fa", "a_verifier")
RESUME_AFTER = 120   # s without a change on an en_cours task: its pilot (Claude, the autopilot, a terminal) is gone


def waiting_until(t, now: float | None = None) -> float | None:
    """When a launch asked for later starts (epoch), or None: a run that Claude's usage limit stopped waits for the
    reset with launch='demandee' and a future launch_at (launcher._wait_for_limit)."""
    now = now if now is not None else time.time()
    at = (t["launch_at"] or 0) if "launch_at" in t.keys() else 0
    return at if t["launch"] == "demandee" and at > now else None


def waiting_text(at: float) -> str:
    """« 21:55 » the same day, else « Nov 25, 00:05 » (as limite-claude says it)."""
    d, n = dt.datetime.fromtimestamp(at), dt.datetime.now()
    return d.strftime("%H:%M") if d.date() == n.date() else f"{d.strftime('%b')} {d.day}, {d:%H:%M}"


def can_resume(t, now: float | None = None) -> bool:
    """An `en_cours` task nobody drives any more: no Claude asked or running on it, no stop/delete/end wish waiting on
    the host, and either its last harness run already exited (`erreur` / `finie`) or nothing was written on it for
    RESUME_AFTER seconds (add_event bumps updated_at: every step, read, decision and note counts). The one rule for
    « Reprendre » / Retry on such a task; a pending wish is not activity, so asking to stop never makes it resumable."""
    wish = t["wish"] if "wish" in t.keys() else ""
    if t["status"] != "en_cours" or t["launch"] in ("demandee", "en_cours") or wish:
        return False
    if t["launch"] in ("erreur", "finie"):
        return True
    return (now if now is not None else time.time()) - (t["updated_at"] or 0) >= RESUME_AFTER


def pending_wishes(con, now: float | None = None, age: float = 60) -> dict:
    """What the host should have acted on by now and has not: wishes (stop, delete, termine) and launches asked
    (`launch='demandee'`) older than `age` seconds. Only a live reconciler consumes them: a count above zero with an old
    heartbeat means nothing will happen (the back-office shows it, /api/health)."""
    now = now if now is not None else time.time()
    wishes = con.execute("select count(*), min(updated_at) from tasks where wish != '' and updated_at < ?", (now - age,)).fetchone()
    launches = con.execute("select count(*), min(launch_at) from tasks where launch='demandee' and launch_at < ?", (now - age,)).fetchone()
    signs = con.execute("select count(*), min(updated_at) from tasks where signing in ('sign','retype') and updated_at < ?", (now - age,)).fetchone()
    oldest = min([x for x in (wishes[1], launches[1], signs[1]) if x], default=None)
    return {"wishes": wishes[0] + signs[0], "launches": launches[0], "count": wishes[0] + launches[0] + signs[0],
            "oldest_s": round(now - oldest) if oldest else 0}

SCHEMA = """
create table if not exists identities (
  name text primary key, cdp_port integer not null, novnc_port integer not null,
  notes text not null default '', created_at real not null,
  driver text not null default 'compose',      -- which runtime driver runs the worker (see runtime.py)
  desired text not null default 'running',     -- what the UI/CLI asked for: running | stopped | deleted; sleeping = put
                                               -- to sleep when idle (orphans.sleep_idle), woken by the next use (service.wake)
  observed text not null default 'pending',    -- what the reconciler saw: pending | starting | running | stopped | sleeping | error
  message text not null default '',            -- last error, shown in the UI
  purge integer not null default 0,            -- with desired=deleted: also erase the profile folder (the logins)
  parent text,                                 -- NULL = a profile you set up; else the throw-away copy of that profile made for one task
  sites text not null default '[]',            -- JSON: known sites whose session cookie the reconciler saw in this profile
  accounts text not null default '[]',         -- JSON: sites the user says this profile has an account on (the truth)
  watch text not null default '[]',            -- JSON: logged-in sites whose logout pings the phone (reconciler.refresh_sites)
  proxy text not null default '',              -- '' = this machine's IP; 'residential' = a provider's sticky port (copies inherit)
  rename_to text not null default '',         -- a rename the user asked for; the reconciler moves the folder and the references, then clears it
  avatar blob,                                 -- the profile's photo (PNG, JPEG or WebP, ~256 px square), NULL = its initials
  avatar_at real,                              -- when it was set: the back-office's ?v= (a new photo is a new URL)
  used_at real,                                -- last use of its own browser (a wake, a command on it, a viewer, a start)
  sites_at real,                               -- when `sites` was last read from its browser (never while it sleeps)
  lang text not null default '');              -- its browser's language, fr-FR (runtime.identity_lang), kept for its life
create table if not exists logins (          -- the @ of an account: one per browser and site (logins.py)
  identity text not null, site text not null, handle text not null, source text not null default 'page',   -- page | said | human
  updated_at real not null, primary key (identity, site));
create table if not exists tasks (
  id integer primary key autoincrement, identity text not null references identities(name),
  goal text not null, status text not null default 'en_attente', detail text not null default '',
  result text not null default '', created_at real not null, updated_at real not null,
  worker text,                                 -- identity name of this task's own worker (a copy of `identity`), once created
  shared integer not null default 0,           -- 1 = run on the profile's own browser instead of a copy
  sites text not null default '[]',            -- JSON: the only sites the autopilot may visit for this task (admin run --sites)
  spare text not null default '',              -- its browser on the other side (home / undercover), waiting (egress.activate); '' = none
  site_sides text not null default '{}',       -- JSON: the sites this task settled on one side (egress.pin)
  egress text not null default 'auto',         -- the user's wish: auto | home (never) | backup (if blocked) | proxy (always) (egress.py)
  egress_used text not null default '',       -- the side of its browser in use: home | proxy ('attente' = waits for its first URL, on a provisional copy)
  launch text not null default '',            -- a run asked from the back-office (launcher.py): '' | demandee | en_cours | finie | erreur
  launch_at real,                             -- when `launch` last changed
  launch_engine text not null default '',     -- which model it runs with: sonnet | haiku | sonnet-moi | haiku-moi (« mon Claude », Anthropic only) | deepseek | luna (favorites, opencode) | openrouter/… | opencode/… (catalog picks, opencode) | local… (pi)
  decision_engine text not null default '',   -- which decision model its jev steps ask (decision.DECISIONS): '' = configured default | jev | openrouter/...
  quiet integer not null default 0,           -- 1 = never notify the phone (tests: the user's tasks must not drown)
  depth text not null default 'normal',       -- how far a launched run goes: rapide | normal | fond (depth.py)
  output text not null default '',            -- JSON: typed data handed back (outputs.py); `result` is its Markdown text
  wish text not null default '',              -- asked from the back-office or Telegram, done by the host (launcher.wishes): '' | stop | delete | termine
  followup text not null default '',          -- instructions added to a task, waiting for its next harness run (launcher.py)
  typed text not null default '',             -- the text of the last `admin type` on its kept page: a_valider checks it is still there
  seal text not null default '',              -- JSON: what « Sign » would approve on its kept page, and its fingerprint (signing.py)
  signing text not null default '',           -- '' | sign | retype (asked by the human) | pressing | unsure (signing.py)
  retype text not null default '',            -- the text the human corrected, until the host has typed it
  final_click text not null default '',       -- the site's own label of the click left to the human (« Submit », « Post all »): a_valider's button says it
  schedule integer,                            -- the schedule (schedules.id) that created it, NULL = made by hand
  created_by text not null default '');        -- who created it (provenance.py): backoffice | telegram | schedule:N | unit:NAME | routine:ID | session:XXXXXXXX | watch | terminal; '' = not known
create table if not exists schedules (        -- a task created on a cron expression or on one date (schedule.py, fired by the reconciler)
  id integer primary key autoincrement, identity text not null, goal text not null,
  sites text not null default '[]', shared integer not null default 0, quiet integer not null default 0,
  egress text not null default 'auto', decision text not null default '', depth text not null default 'normal',
  engine text not null default '',            -- launcher.ENGINES key to launch with, '' = the task waits for the terminal
  cron text not null default '',              -- 5-field expression, in the host's local time; or '' with run_at
  run_at real,                                -- one date (epoch); the schedule is disabled once it has fired
  enabled integer not null default 1, next_run real,   -- next_run is filled by the reconciler (host time zone)
  last_run real, last_task integer, runs integer not null default 0,
  message text not null default '',           -- why the last pass skipped, refused or did not launch
  created_at real not null);
create table if not exists asks (              -- a task said in plain words (orchestrator.py): the host reads it, the human creates
  id integer primary key autoincrement, text text not null,
  source text not null default '',            -- le back-office | Telegram | le terminal
  status text not null default 'demandee',    -- demandee | en_cours | prete | creee | annulee | erreur
  defaults text not null default '{}',        -- JSON: what the form had chosen (profile, engine, quiet): used when the text says nothing
  parent integer,                             -- a correction of that ask: its plan goes with the text
  plan text not null default '',              -- JSON: the tasks understood, checked by the code (orchestrator.normalize)
  message text not null default '',           -- why it failed, or what was created
  created text not null default '[]',         -- JSON: [{kind: task|schedule, id}]
  engine text not null default '',            -- which harness and model read it
  ms integer, cost real, created_at real not null, updated_at real not null);
create table if not exists cooldowns (        -- legacy: cooldowns now live in the shared DB (see shared()); rows
  domain text primary key, until real not null, reason text not null default '');   -- found here are moved there
create table if not exists exports (          -- a profile archive asked from the back-office, built by the reconciler
  token text primary key, name text not null, status text not null default 'pending',   -- pending | ready | error
  message text not null default '', created_at real not null);
create table if not exists meta (             -- small host facts the back-office cannot see itself, written by the reconciler
  key text primary key, value text not null, updated real not null);
create table if not exists login_snapshots (  -- at a login hand-off, the cookie names a site already had (service.learn_login_cookies)
  task_id integer not null, site text not null, names text not null, primary key (task_id, site));
create table if not exists cookie_bases (    -- a task copy's persistent cookies as they were at its first command: {key: [sha256 prefix, expiry]},
  task_id integer primary key, taken_at real not null, data text not null);   -- never a value (service.sync_renewals, #145)
create table if not exists signatures (      -- each « Sign » the human tapped (signing.py): what was shown, from where, what came of it
  id integer primary key autoincrement, task_id integer not null, digest text not null, button text not null, preview text not null,
  source text not null, device text not null default '', asked_at real not null, done_at real,
  outcome text not null default '',            -- '' = asked | done | unsure | changed | gone | covered | refused | busy | error | dropped
  url text not null default '');               -- the page after the click
create table if not exists events (
  id integer primary key autoincrement, task_id integer not null references tasks(id),
  ts real not null, kind text not null, message text not null);
"""


# Columns added after v1 of the schema: applied to an existing state.db.
MIGRATIONS = {
    "identities": {"driver": "text not null default 'compose'", "desired": "text not null default 'running'",
                   "observed": "text not null default 'pending'", "message": "text not null default ''",
                   "purge": "integer not null default 0", "parent": "text",
                   "sites": "text not null default '[]'", "accounts": "text not null default '[]'",
                   "proxy": "text not null default ''", "rename_to": "text not null default ''",
                   "watch": "text not null default '[]'", "skills": "text not null default '[]'",
                   "tags": "text not null default '[]'",   # JSON: the categories the user filed this profile under (Content, Agency...)
                   "avatar": "blob", "avatar_at": "real", "used_at": "real", "sites_at": "real",
                   "lang": "text not null default ''",
                   "signed": "text",   # JSON: the sites this profile was ever signed in to; null on a profile older than 2026-12-30: not known
                   "appearance": "text not null default '{}'",
                   "client": "text",   # the label of who it is for (service.client_of): null = an agent made before accounts, '' = nobody
                   "forget": "text not null default '[]'",   # JSON: the sites the person removed, to sign out of on its browser (service.forget_account)
                   "egress": "text not null default ''",   # the way out of its tasks (egress.CHOICES); '' = what Settings says
                   "write_back": "text not null default 'handoff'"},   # handoff | always: when a task's copy renews the profile's cookies (#145)
    "tasks": {"worker": "text", "shared": "integer not null default 0", "sites": "text not null default '[]'",
              "egress": "text not null default 'auto'", "egress_used": "text not null default ''",
              "spare": "text not null default ''", "site_sides": "text not null default '{}'",
              "launch": "text not null default ''", "launch_at": "real",
              "launch_engine": "text not null default ''", "decision_engine": "text not null default ''", "quiet": "integer not null default 0",
              "output": "text not null default ''", "wish": "text not null default ''",
              "seal": "text not null default ''", "signing": "text not null default ''", "retype": "text not null default ''",
              "followup": "text not null default ''", "typed": "text not null default ''", "schedule": "integer",
              "final_click": "text not null default ''", "depth": "text not null default 'normal'",
              "created_by": "text not null default ''"},
    "schedules": {"depth": "text not null default 'normal'"},
}


LANG_KEPT = "lang"                  # meta key: the language of an instance older than BROWSER_LANG
ENGINES_CHOSEN = "engines_chosen"   # meta key: this instance never relied, or no longer relies, on built-in models


def migrate(con) -> None:
    followers = False
    for table, cols in MIGRATIONS.items():
        have = {r[1] for r in con.execute(f"pragma table_info({table})")}
        for col, ddl in cols.items():
            if col not in have:
                spoke_french = (table, col) == ("identities", "lang") and con.execute("select 1 from identities limit 1").fetchone()
                if spoke_french:   # said before the column is there: stopped in between, it is still known
                    set_meta(con, LANG_KEPT, "fr-FR")
                    con.commit()
                try:
                    con.execute(f"alter table {table} add column {col} {ddl}")
                except sqlite3.OperationalError as exc:
                    # the page and the reconciler open the database of an older version at the same moment: the other added it
                    if "duplicate column name" not in str(exc):
                        raise
                    continue
                if (table, col) == ("identities", "egress"):
                    # until now a schedule said `auto` when nobody had chosen: it follows its profile, then Settings
                    followers = True
                if spoke_french:
                    # 2026-12-30: until now every browser spoke French. Accounts are signed in on them: they keep it, and
                    # so does the instance until BROWSER_LANG says otherwise
                    con.execute("update identities set lang='fr-FR'")
    if followers:
        con.execute("update schedules set egress='' where egress='auto'")
    # 2026-11-22 (#109): a task a schedule made names it, the one provenance every older row can be given for sure
    con.execute("update tasks set created_by='schedule:' || schedule where created_by='' and schedule is not null")
    # 2026-11-19: one local engine, `local` (launcher.local_chat_model); the keys tasks recorded before mean it
    con.execute("update tasks set launch_engine='local' where launch_engine in ('local-rtx','local-igpu') "
                "or launch_engine glob 'qwen*'")
    con.commit()


def db_path() -> Path:
    from .runtime import DATA
    return Path(os.environ.get("BROWSIE_DB") or DATA / "state.db")


# Machine-wide state, shared by every instance of the engine on this machine (they all leave through one IP):
# a site that refused one instance is paused for all, and page loads on a site are paced across all of them.
SHARED_SCHEMA = """
create table if not exists cooldowns (        -- a site that blocked us: no more agent steps on it until `until`
  domain text primary key, until real not null, reason text not null default '');
create table if not exists site_visits (      -- per site, the last page load of any worker of any instance: the next
  domain text primary key, last_at real not null);   -- one waits a human gap after it (bin/browser-attach pace)
create table if not exists login_sites (      -- sites whose pages asked to log in on a blank proxied browser: read at
  domain text primary key, seen_at real not null, why text not null default '');   -- home from then on (egress.py)
create table if not exists session_cookies (  -- a site's login cookie learned from a hand-off: the cookie that appeared
  domain text not null, name text not null, learned_at real not null,   -- after the human signed in (service.py)
  why text not null default '', primary key (domain, name));
create table if not exists exit_rep (         -- what each way out has seen on this site (egress.py, bin/browser-attach):
  domain text not null, side text not null,   -- "home" = this PC's IP, "proxy" = a residential IP
  ok integer not null default 0, refused integer not null default 0,   -- pages read fine / pages the site refused
  last_refused real not null default 0, last_ok real not null default 0,
  primary key (domain, side));
create table if not exists proxy_usage (      -- billed bytes per proxied worker, read from its relay by the reconciler
  worker text primary key, up integer not null default 0, down integer not null default 0,
  since real not null default 0, updated real not null default 0);
create table if not exists proxy_usage_day (  -- the same by day: what the month costs (PROXY_BUDGET_GB, egress.py)
  day text not null, worker text not null, bytes integer not null default 0,
  primary key (day, worker));
create table if not exists mailboxes (        -- an address an identity signs up with (accounts.py, mail.py): the
  identity text not null, address text primary key, domain text not null,   -- alias of a Cloudflare catch-all domain
  created_at real not null, retired_at real);   -- retired = the account behind it is gone, the address is dead
create table if not exists mail_seen (        -- every message the code read: one code is never read twice
  uid integer primary key, recipient text not null, from_ text not null, subject text not null, code text not null default '',
  received_at real not null, source text not null default 'mail',   -- mail | sms | api
  used_by text not null default '');           -- the task that used the code, '' = read but not used
create table if not exists mail_rep (         -- what each alias domain got through on each site (like exit_rep
  domain text not null, site text not null,   -- for the exits): a domain a site flagged is not used again
  ok integer not null default 0, flagged integer not null default 0,
  last_ok real not null default 0, last_flag real not null default 0,
  primary key (domain, site));
create table if not exists accounts (         -- an account one identity has on a site, created by the harness
  site text not null, identity text not null, email text not null default '', phone text not null default '',
  password_hash text not null default '', created_at real not null, verified_at real,
  worker text not null default '', screenshot text not null default '', notes text not null default '',
  primary key (site, identity));
create table if not exists phones (           -- the numbers the fleet may use for an SMS code (accounts.py)
  number text primary key, country text not null default 'fr', kind text not null default 'own',   -- own | second | disposable
  identity text not null default '', site text not null default '', added_at real not null,
  expires_at real, cost_eur real not null default 0, sms_ok integer not null default 0, sms_fail integer not null default 0);
create table if not exists identity_profile (  -- what an identity says about itself when a form asks (accounts.py)
  identity text primary key, display_name text not null default '', birth_date text not null default '',
  country text not null default 'fr', public_bits text not null default '');
"""


def shared_path() -> Path:
    from .runtime import SHARED
    return Path(os.environ.get("BROWSIE_SHARED_DB") or SHARED / "shared.db")


def _create(path: Path, fill) -> None:
    """A new database appears complete or not at all. The page, the reconciler and a command all open it at the same moment
    on a first start: switching a file to WAL while another process creates its tables fails with « database is locked »,
    and the app greeted a newcomer with an error."""
    if path.exists():
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    os.close(fd)
    try:
        os.chmod(tmp, 0o666 & ~_umask())   # mkstemp makes it 0600; shared.db is read by the other users' instances too
        con = sqlite3.connect(tmp)
        con.execute("pragma journal_mode=wal")
        fill(con)
        con.commit()
        con.close()   # the last connection folds the WAL back into the file
        try:
            os.link(tmp, path)
        except FileExistsError:   # another process was faster: its database is the one
            pass
    finally:
        os.unlink(tmp)


def _umask() -> int:
    mask = os.umask(0o022)
    os.umask(mask)
    return mask


def shared(readonly: bool = False) -> sqlite3.Connection:
    path = shared_path()
    if readonly and not path.exists():   # nothing paused yet: an empty, schema-only view
        con = sqlite3.connect(":memory:")
        con.executescript(SHARED_SCHEMA)
    elif readonly:
        con = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=10)
    else:
        _create(path, lambda new: new.executescript(SHARED_SCHEMA))
        con = sqlite3.connect(path, timeout=10)
        con.execute("pragma journal_mode=wal")
        con.executescript(SHARED_SCHEMA)
    con.row_factory = sqlite3.Row
    return con


def _move_cooldowns(con) -> None:
    """Cooldowns written by an older version into this instance's DB: move them to the shared DB (longest wins)."""
    rows = con.execute("select domain, until, reason from cooldowns").fetchall()
    if not rows:
        return
    sh = shared()
    try:
        for domain, until, reason in rows:
            sh.execute("insert into cooldowns (domain, until, reason) values (?,?,?) on conflict(domain) do update "
                       "set until = max(until, excluded.until), reason = excluded.reason", (domain, until, reason))
        sh.commit()
    finally:
        sh.close()
    con.execute("delete from cooldowns")
    con.commit()


def _fill(con) -> None:
    con.executescript(SCHEMA)
    set_meta(con, ENGINES_CHOSEN, True)   # nothing to keep from a version with built-in models (migrate_engines.at_start)
    migrate(con)


def connect(readonly: bool = False) -> sqlite3.Connection:
    path = db_path()
    if readonly:
        con = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=10)
    else:
        _create(path, _fill)
        con = sqlite3.connect(path, timeout=10)
        con.execute("pragma journal_mode=wal")
        con.executescript(SCHEMA)
        migrate(con)
        _move_cooldowns(con)
    con.row_factory = sqlite3.Row
    return con


# A password written in a request (« my password is … », « mot de passe : … »): once the sign-in it was for is
# done, it has no business staying in clear in the task's history (#30: another run read it in a task's request
# and signed in with it). The word stays, its value goes.
_PASSWORD = re.compile(
    r"(?i)(?<![\w-])(password|passwd|pwd|mot\s+de\s+passe|mdp)(?!\w)"
    r"(\s*(?:is|est)\s+|\s*[:=]\s*|\s+)(\"[^\"]+\"|'[^']+'|\S+)")
_PASSWORD_WORDS = {"is", "est", "required", "needed", "requis", "reset", "forgotten", "oublié", "changed",
                   "field", "champ", "policy", "manager", "the", "a", "an", "for", "sur", "in", "on"}


def redact_passwords(text: str) -> str:
    """A text with every « password is X » value replaced by « ••• » (« change my password » untouched)."""

    def repl(m: re.Match) -> str:
        token = m.group(3)
        tail = ""
        if token[:1] not in "\"'":
            while token and token[-1] in ".,;:!?)":
                tail, token = token[-1] + tail, token[:-1]
        if token.strip("\"'").lower() in _PASSWORD_WORDS:
            return m.group(0)
        return f"{m.group(1)}{m.group(2)}•••{tail}"

    return _PASSWORD.sub(repl, text or "")


def scrub_passwords(con, task_id: int) -> None:
    """Forget, in a task's request and history (goal, detail, result, events), the passwords written there.
    The caller commits, like add_event. Pending instructions (followup) and the last text typed on a page
    are not history: they are left alone."""
    row = con.execute("select goal, detail, result from tasks where id=?", (task_id,)).fetchone()
    if not row:
        return
    for col in ("goal", "detail", "result"):
        new = redact_passwords(row[col] or "")
        if new != row[col]:
            con.execute(f"update tasks set {col}=? where id=?", (new, task_id))
    for eid, message in con.execute("select id, message from events where task_id=?", (task_id,)).fetchall():
        new = redact_passwords(message or "")
        if new != message:
            con.execute("update events set message=? where id=?", (new, eid))


def add_event(con, task_id: int, kind: str, message: str, touch: bool = True) -> None:
    now = time.time()
    con.execute("insert into events (task_id, ts, kind, message) values (?,?,?,?)", (task_id, now, kind, message))
    if touch:   # every step, read, decision or note is a sign of life: can_resume() must never call a driven task orphan.
        # A settings change or a wish request is not activity (touch=False): it must not turn a paused task back to running.
        con.execute("update tasks set updated_at=max(updated_at, ?) where id=?", (now, task_id))


def set_meta(con, key: str, value) -> None:
    import json
    con.execute("insert or replace into meta (key, value, updated) values (?,?,?)", (key, json.dumps(value), time.time()))
    con.commit()


def get_meta(con) -> dict:
    """{key: {"value": ..., "updated": ts}}; empty on a DB the reconciler never wrote to."""
    import json
    try:
        return {r["key"]: {"value": json.loads(r["value"]), "updated": r["updated"]}
                for r in con.execute("select key, value, updated from meta")}
    except Exception:
        return {}
