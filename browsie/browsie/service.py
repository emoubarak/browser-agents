"""Business operations shared by the CLI and the back-office API.

They only change the DESIRED state in the DB (and read the observed one). Making the world match is the
reconciler's job (reconciler.py), which is the only thing allowed to touch containers.
"""
import hashlib
import json
import os
import re
import shutil
import sqlite3
import time
from contextlib import contextmanager

from . import db, given, provenance
from .runtime import DATA, PROFILES_DIR

NAME_RX = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,30}[a-z0-9])?$")
CDP_BASE = int(os.environ.get("CDP_BASE") or 9301)     # each instance its own range (instance.env): 100 ports
NOVNC_BASE = int(os.environ.get("NOVNC_BASE") or 6301)  # each, so 9301+ and 9401+ never overlap
PORT_SPAN = 100
ACTIVE = db.ACTIVE


class Refused(Exception):
    """A request the user should read (bad name, duplicate, in use...)."""


# Where a request came from, as the timeline says it. Callers outside this module may still pass the French names they
# always did ("le back-office", "la page de reprise", "le terminal"): said in English whatever they pass.
SOURCES = {"le back-office": "the back-office", "la page de reprise": "the take-over page", "le terminal": "the terminal"}


def source_label(source: str) -> str:
    source = (source or "").strip()
    if source.startswith("la planification #"):
        return "schedule #" + source.rsplit("#", 1)[1]
    return SOURCES.get(source, source)


def plural(n: int, one: str, many: str | None = None) -> str:
    """The count with its noun in the right number: 1 task, 3 tasks."""
    return f"{n} {one if n == 1 else many or one + 's'}"


# Second-level labels under a two-letter country code that are public suffixes, not sites (amazon.co.uk, x.com.au,
# service.gouv.fr): there the site is three labels, else every .co.uk host would share one allowlist entry, cooldown
# and pacing slot. Same rule in autopilot.py (imports this) and bin/browser-attach (a copy: keep them identical).
PUBLIC_SLD = {"co", "com", "net", "org", "gov", "gouv", "ac", "edu", "ne", "or", "asso", "nom", "ltd", "plc", "sch", "mil"}


def site_of(url: str) -> str:
    """The site a URL belongs to (cooldowns, pacing, the autopilot's allowlist): its registrable name, the last two
    host labels (leboncoin.fr), or three under a country's public second level (amazon.co.uk)."""
    from urllib.parse import urlparse
    labels = (urlparse(url if "//" in url else "//" + url).hostname or "").lower().split(".")
    if len(labels) >= 3 and len(labels[-1]) == 2 and labels[-2] in PUBLIC_SLD:
        return ".".join(labels[-3:])
    return ".".join(labels[-2:])


_SCHEME = re.compile(r"([a-z][a-z0-9+.-]*):(?!\d)", re.I)   # `host:8080` has digits right after the colon: no scheme


def has_site(url: str) -> bool:
    """Whether this address belongs to a site: an http(s) page with a host, or a bare `host/path`. A data:, about:,
    file:, blob:, chrome: or javascript: page belongs to none: what is read there (a refusal, a login wall) says nothing
    about a site, so no machine-wide fact (a pause, a learned login) may be recorded under the name `site_of` makes up
    for it (`data`, `about:blank` -> `about`, #75)."""
    u = (url or "").strip()
    scheme = _SCHEME.match(u)
    if scheme and scheme.group(1).lower() not in ("http", "https"):
        return False
    return bool(site_of(u))


def is_public_suffix(site: str) -> bool:
    labels = site.split(".")
    return len(labels) == 2 and len(labels[-1]) == 2 and labels[0] in PUBLIC_SLD


def cooldown_left(con, url: str) -> tuple[float, str]:
    """Seconds left of the pause of this URL's site, machine-wide (`con` is unused: kept for callers). A page that
    belongs to no site is never paused, whatever a row left by an older version says (#75)."""
    if not has_site(url):
        return 0.0, ""
    sh = db.shared()
    try:
        r = sh.execute("select until, reason from cooldowns where domain=?", (site_of(url),)).fetchone()
    finally:
        sh.close()
    return (max(0.0, r["until"] - time.time()), r["reason"]) if r else (0.0, "")


def start_cooldown(con, url: str, reason: str, minutes: float) -> None:
    """Pause this URL's site for every instance on this machine: they share its IP, so a refusal concerns all. A page
    that belongs to no site (data:, about:, file:...) pauses nothing: the refusal stays on the task (#75)."""
    if not has_site(url):
        return
    from .runtime import INSTANCE, local_only
    # the reason is read by every instance's back-office: a local-only instance (the private one) stays unnamed
    sh = db.shared()
    try:
        sh.execute("insert or replace into cooldowns (domain, until, reason) values (?,?,?)",
                   (site_of(url), time.time() + minutes * 60, "another instance" if local_only() else f"{reason} ({INSTANCE})"))
        sh.commit()
    finally:
        sh.close()


def clear_cooldown(site: str) -> bool:
    """Lift the pause of a site (machine-wide, shared DB): the human decided to try again. True if one was lifted."""
    site = site_of(site if "://" in site else f"https://{site}")
    sh = db.shared()
    try:
        n = sh.execute("delete from cooldowns where domain=?", (site,)).rowcount
        sh.commit()
        return bool(n)
    finally:
        sh.close()


def public_base() -> str:
    return os.environ.get("PUBLIC_BASE", "http://127.0.0.1").rstrip("/")


def backoffice_base() -> str:
    """Adresse du back-office dans les liens (Telegram, notifications) : BACKOFFICE_URL, son propre nom Tailscale
    (https://browsie.<tailnet>.ts.net, 23/11/2026 : Android confond les PWA d'un même nom d'hôte, port ignoré),
    sinon PUBLIC_BASE:BACKOFFICE_PORT."""
    from .runtime import BACKOFFICE_PORT
    return (os.environ.get("BACKOFFICE_URL") or f"{public_base()}:{BACKOFFICE_PORT}").rstrip("/")


def novnc_url(port: int) -> str:
    # `port` = the worker's Neko web UI. The link logs in by itself with the browser's own random password (runtime.screen_env),
    # so it is only shown inside the back-office, the take-over page and « Watch live » (same token), never in a message or the terminal (screen_link);
    # with the user's own VNC_PASSWORD, Neko asks for it. No note: a browser created before those passwords ("jev").
    # embed=1: the browser alone, without Neko's own bars (chat, members, locks); the back-office's panel shows even less (cast=1).
    from .runtime import DATA
    try:
        pwd = (DATA / "neko" / str(port)).read_text().strip()
    except OSError:
        pwd = "" if os.environ.get("VNC_PASSWORD") else "jev"
    return f"{public_base()}:{port}/{f'?usr=jev&pwd={pwd}&embed=1' if pwd else '?embed=1'}"


def screen_link(name: str) -> str:
    """The link to an agent's screen for a message (Telegram): the back-office's own page, which wakes the browser and then opens
    it. The password never leaves this machine's pages."""
    return f"{backoffice_base()}/wake/{name}"


# A task tied to no profile (« Éphémère » in the back-office): it runs on a blank copy of this identity, which has no
# folder, no account and is never started itself. Hidden from the profile list.
EPHEMERAL = "ephemere"


def _ensure_ephemeral(con) -> None:
    if not con.execute("select 1 from identities where name=?", (EPHEMERAL,)).fetchone():
        _insert(con, EPHEMERAL, "tasks without a profile")
        con.execute("update identities set desired='stopped' where name=?", (EPHEMERAL,))   # its copies run, never it
        con.commit()


# The agent that is there from the install: what a task runs on when nobody named one, so nothing has to be created before the
# first request. A real one (its sign-ins stay), asleep until a task or the person needs its browser.
DEFAULT = "browsie"


def ensure_default(con) -> None:
    """The default agent exists: the host at its start, and whoever gives it a task before that."""
    if con.execute("select 1 from identities where name=?", (DEFAULT,)).fetchone():
        return
    try:
        _insert(con, DEFAULT)
        con.execute("update identities set desired='sleeping', observed='sleeping' where name=?", (DEFAULT,))
        db.set_meta(con, "default_agent", DEFAULT)   # commits
    except sqlite3.IntegrityError:   # the host and the back-office at the same moment: one of them made it
        con.rollback()


def now_called(con, name: str) -> str:
    """The browser an old name leads to: scripts and notes keep the name they knew after a rename, or once its accounts moved to another
    browser (meta `renamed`: {old: new}). A browser that really has this name always wins."""
    if not name or con.execute("select 1 from identities where name=?", (name,)).fetchone():
        return name
    return ((db.get_meta(con).get("renamed") or {}).get("value") or {}).get(name, name)


def note_renamed(con, old: str, new: str) -> None:
    """`old` leads to `new` from now on, and so does every name that led to `old`. Commits."""
    names = (db.get_meta(con).get("renamed") or {}).get("value") or {}
    db.set_meta(con, "renamed", {k: v for k, v in {**{k: new if v == old else v for k, v in names.items()}, old: new}.items() if k != v})


def is_builtin(con, name: str) -> bool:
    """The default agent we made: it keeps its name and stays. An agent someone called `browsie` before there was one is theirs."""
    return name == DEFAULT and bool(con.execute("select 1 from meta where key='default_agent'").fetchone())


def client_of(row) -> str:
    """Who a browser is for, as shown: the label the person gave it. An agent made before accounts existed has its own name for label."""
    if row["name"] in (DEFAULT, EPHEMERAL):
        return row["client"] or ""
    return row["name"] if row["client"] is None else row["client"]


def shown_name(con, name: str) -> str:
    """What the person reads for a browser: they know Browsie and their clients, never the browser Browsie opened for a second account."""
    if name == EPHEMERAL:
        return "A fresh browser"
    r = con.execute("select name, client from identities where name=?", (name,)).fetchone()
    return (client_of(r) if r else "") or "Browsie"


def set_client(con, name: str, client: str) -> str:
    client = re.sub(r"\s+", " ", client or "").strip()[:40]
    before = con.execute("select name, client from identities where name=?", (name,)).fetchone()
    if not con.execute("update identities set client=? where name=? and parent is null", (client, name)).rowcount:
        raise Refused(f"unknown profile: {name!r}")
    from . import memory
    memory.renamed(con, client_of(before), client)
    con.commit()
    return client


def list_profiles(con) -> list[dict]:
    out, learned = [], learned_login_cookies()
    learned_at = login_cookies_learned_at()   # a sleeping profile read before that says nothing about the site: not « logged out »
    for r in con.execute("select * from identities where parent is null and name != ? order by name", (EPHEMERAL,)):
        p = dict(r)
        t = con.execute(f"select count(*) n, coalesce(sum(quiet), 0) q, sum(status in ({','.join('?' * len(ACTIVE))})) a, "
                        "max(updated_at) last from tasks where identity=?", (*ACTIVE, r["name"])).fetchone()
        p.update(tasks=t["n"], tasks_quiet=t["q"], active_tasks=t["a"] or 0, last_activity=t["last"], vnc_url=novnc_url(r["novnc_port"]))
        def _list(v):
            try:
                x = json.loads(v or "[]")
                return x if isinstance(x, list) else []
            except ValueError:
                return []
        p["sites"], p["accounts"], p["watch"] = _list(p.get("sites")), _list(p.get("accounts")), _list(p.get("watch"))
        p["skills"], p["tags"] = _list(p.get("skills")), _list(p.get("tags"))
        try:
            app_obj = json.loads(p.get("appearance") or "{}")
            p["appearance"] = app_obj if isinstance(app_obj, dict) else {}
        except ValueError:
            p["appearance"] = {}
        p.pop("avatar", None)   # bytes: served alone by /api/profiles/{name}/avatar, `avatar_at` says there is one
        read_at = p.pop("sites_at", None) or 0
        stale = {s for s, at in learned_at.items() if at >= read_at}
        p["builtin"] = is_builtin(con, r["name"])
        p["client"] = client_of(r)
        p["account_status"] = account_status(p["accounts"], p["sites"], {s: n for s, n in learned.items() if s not in stale})
        gone = [s for s in _list(p.pop("forget", None)) if s != WAS_STOPPED]   # listed until its browser is really signed out
        p["account_status"] = [a for a in p["account_status"] if a["site"] not in gone] + [{"site": s, "state": "leaving"} for s in gone]
        signed = p.pop("signed", None)
        for a in p["account_status"]:
            a["watch"] = a["site"] in p["watch"]
            if signed is not None and a["state"] in ("lost", "unchecked") and a["site"] not in _list(signed):
                a["state"] = "new"   # nobody signed in there yet: nothing was lost
            elif a["state"] == "unchecked" and SAID + a["site"] in _list(signed):
                a["state"] = "said"   # no cookie we know shows it: their word, until a page of the site asks again
        out.append(p)
    return out


# The cookie that exists ONLY while logged in, per site. Broad guesses on cookie names ("token", "session"...) are
# wrong: sites set csrftoken / msToken / analytics_session_id for anonymous visitors too. A site missing here is still
# found by GENERIC_LOGIN or by a cookie learned at a login hand-off (learn_login_cookies); it can always be declared.
LOGIN_COOKIES = {
    "x.com": {"auth_token"}, "twitter.com": {"auth_token"},
    "instagram.com": {"sessionid"}, "facebook.com": {"c_user"}, "threads.net": {"sessionid"},
    "linkedin.com": {"li_at"}, "tiktok.com": {"sessionid", "sessionid_ss"},
    "google.com": {"SID", "__Secure-1PSID"}, "youtube.com": {"LOGIN_INFO"},
    "reddit.com": {"reddit_session"}, "github.com": {"user_session"},
    "fiverr.com": {"hodor_creds"}, "malt.fr": {"remember-me"},
    "amazon.fr": {"at-main"}, "amazon.com": {"at-main"}, "pinterest.com": {"_auth"},
    "lacentrale.fr": {"refresh-token"},   # 45 days; its access-token lasts a day and is renewed from it
    "leboncoin.fr": {"__Secure-Login"},   # on auth.leboncoin.fr, 13 months
}
# Sites outside LOGIN_COOKIES and not learned: these exact names (any case, after a __Secure-/__Host- prefix, with an
# optional -lax suffix) mean a signed-in user. Measured 2026-10-09 on the 74 sites of two real profiles: leboncoin found,
# no false positive, where a substring match also caught analytics_session_id, axeptio_authorized_vendors...
GENERIC_LOGIN = re.compile(r"^(?:__(?:secure|host)-)?(?:login|remember[-_]?me|refresh[-_]?token|auth[-_]?token"
                           r"|user[-_]?session)(?:[-_]lax)?$", re.I)
# Never a login cookie, even when it first appears right after one: anti-bot clearances and load-balancer stickiness.
NOT_LOGIN = re.compile(r"^(?:cf_clearance|__cf_bm|_cfuvid|datadome|_abck|bm_\w+|ak_bmsc|_px\w*|incap_ses_\w+"
                       r"|visid_incap_\w+|awsalb\w*|__cflb)$", re.I)
LEARN_MIN_S = 86400   # a learned login cookie outlives a day: shorter ones are access tokens renewed from the real one


def learned_login_cookies() -> dict[str, set[str]]:
    """{site: cookie names} learned at login hand-offs, machine-wide (the shared DB). Empty if it cannot be read."""
    import sqlite3
    try:
        sh = db.shared(readonly=True)
    except sqlite3.Error:
        return {}
    try:
        out: dict[str, set[str]] = {}
        for r in sh.execute("select domain, name from session_cookies"):
            out.setdefault(r["domain"], set()).add(r["name"])
        return out
    except sqlite3.Error:   # a shared DB made before this table: nothing learned yet
        return {}
    finally:
        sh.close()


def login_cookies_learned_at() -> dict[str, float]:
    """{site: when its last login cookie was learned}. Empty if it cannot be read."""
    import sqlite3
    try:
        sh = db.shared(readonly=True)
    except sqlite3.Error:
        return {}
    try:
        return {r[0]: r[1] or 0 for r in sh.execute("select domain, max(learned_at) from session_cookies group by domain")}
    except sqlite3.Error:
        return {}
    finally:
        sh.close()


def is_login_cookie(site: str, name: str, learned: dict[str, set[str]]) -> bool:
    known = LOGIN_COOKIES.get(site, set()) | learned.get(site, set())
    return name in known if known else bool(GENERIC_LOGIN.match(name))


def _site_cookies(port: int) -> list[dict]:
    from .cdp import CDP
    c = CDP(port)
    try:
        return c.call("Storage.getCookies")["cookies"]
    finally:
        c.close()


def _set_cookies(port: int, cookies: list[dict]) -> None:
    """Storage.setCookies on the profile's browser. A cookie Chrome refuses fails the whole batch: then one by one, the
    others kept."""
    from .cdp import CDP
    c = CDP(port)
    try:
        try:
            c.call("Storage.setCookies", cookies=cookies)
        except OSError:
            for ck in cookies:
                try:
                    c.call("Storage.setCookies", cookies=[ck])
                except OSError:
                    pass
    finally:
        c.close()


def _is_session(ck: dict) -> bool:
    return bool(ck.get("session")) or ck.get("expires", 0) <= 0


def session_only_sites(cookies: list[dict], learned: dict[str, set[str]]) -> set[str]:
    """Sites whose login cookie is a session cookie (no expiry): the browser forgets it when it restarts, the login with it."""
    return {cookie_site(c) for c in cookies if _is_session(c) and is_login_cookie(cookie_site(c), c["name"], learned)}


# A login that only a session cookie holds (#45): `recherche` on 20/11, Reddit and X, planted by Storage.setCookies without
# `expires`. Chrome keeps no session cookie across a restart, so any stop, sleep or recreation of the container (a new
# image, a new timezone: #66) logged it out. The profile folder is already the persistent volume: giving these cookies an
# expiry is what makes Chrome write them into it. Chrome's own cap on a cookie's life is 400 days; the site still decides
# when its session ends, so the horizon is long (a short one would log out by itself).
KEEP_SESSION_DAYS = 365


def session_cookies_to_keep(cookies: list[dict], learned: dict[str, set[str]], now: float) -> list[dict]:
    """The session cookies of the sites logged in by a session cookie only, ready for Storage.setCookies with an expiry.
    Every session cookie of such a site, not just the login one (X and Reddit may need their companions). A site whose
    login cookie already expires is left alone: it survives a restart as it is."""
    sites = session_only_sites(cookies, learned)
    return [{k: c[k] for k in _COOKIE_KEYS if k in c} | {"expires": now + KEEP_SESSION_DAYS * 86400}
            for c in cookies if cookie_site(c) in sites and _is_session(c)]


def keep_session_logins(port: int, now: float | None = None) -> list[str]:
    """Make the session-cookie logins of a running profile survive a restart of its browser (see KEEP_SESSION_DAYS): the
    sites it did it for. Nothing is read or written for a profile with no such login; never a value leaves this function."""
    keep = session_cookies_to_keep(_site_cookies(port), learned_login_cookies(), time.time() if now is None else now)
    if not keep:
        return []
    _set_cookies(port, keep)
    return sorted({cookie_site(c) for c in keep})


def cookie_site(ck: dict) -> str:
    return site_of("https://" + ck["domain"].lstrip("."))


def snapshot_login(con, task_id: int, port: int, urls: list[str]) -> None:
    """A task waits for a human login: note the cookie names its sites hold now, so the one that appears after the
    login can be learned (learn_login_cookies). Sites already recognised are skipped. Never fails the hand-off."""
    learned = learned_login_cookies()
    sites = {site_of(u) for u in urls if u} - set(LOGIN_COOKIES) - set(learned)
    if not sites:
        return
    try:
        cookies = _site_cookies(port)
    except OSError:
        return
    for site in sites:
        names = sorted({c["name"] for c in cookies if cookie_site(c) == site})
        con.execute("insert or replace into login_snapshots (task_id, site, names) values (?,?,?)",
                    (task_id, site, json.dumps(names)))
    con.commit()


def learn_login_cookies(con, task_id: int) -> str | None:
    """After a login hand-off: the cookies of the site that were not there at the hand-off, httpOnly and kept over a
    day, are its login cookies (saved machine-wide). Looks in the task's copy and in the profile: the human may sign in
    on either. A snapshot that finds nothing stays for the next try; set_status drops it when the task ends."""
    snaps = con.execute("select site, names from login_snapshots where task_id=?", (task_id,)).fetchall()
    t = con.execute("select worker, spare, identity from tasks where id=?", (task_id,)).fetchone()
    if not snaps or not t:
        return None
    ports = [r["cdp_port"] for r in con.execute("select cdp_port from identities where name in (?,?,?) and observed='running'",
                                                (t["worker"] or "", t["spare"], t["identity"]))]
    cookies = []
    for port in ports:
        try:
            cookies += _site_cookies(port)
        except OSError:
            pass
    now, said, learned_n = time.time(), [], 0
    for snap in snaps:
        before = set(json.loads(snap["names"]))
        new = sorted({c["name"] for c in cookies if cookie_site(c) == snap["site"] and c["name"] not in before
                      and c.get("httpOnly") and not c.get("session") and c.get("expires", 0) - now > LEARN_MIN_S
                      and not NOT_LOGIN.match(c["name"])})
        if not new:
            continue
        sh = db.shared()
        try:
            sh.executemany("insert or replace into session_cookies (domain, name, learned_at, why) values (?,?,?,?)",
                           [(snap["site"], n, now, f"task #{task_id}") for n in new])
            sh.commit()
        finally:
            sh.close()
        con.execute("delete from login_snapshots where task_id=? and site=?", (task_id, snap["site"]))
        said.append(f"{snap['site']}: {', '.join(new)}")
        learned_n += len(new)
    con.commit()
    return f"{'login cookie' if learned_n == 1 else 'login cookies'} learned: " + "; ".join(said) if said else None


SITE_RX = re.compile(r"^[a-z0-9-]+(\.[a-z0-9-]+)+$")


def set_accounts(con, name: str, accounts: list[str]) -> list[str]:
    """The sites the user says this profile has an account on. Normalised to a site name (leboncoin.fr)."""
    _get(con, name)
    clean = []
    for raw in accounts or []:
        a = (raw or "").strip().lower()
        if not a:
            continue
        site = site_of(a if "://" in a else "https://" + a)
        if not SITE_RX.match(site):
            raise Refused(f"invalid site: “{raw}” (e.g. fiverr.com)")
        if site not in clean:
            clean.append(site)
    if len(clean) > 40:
        raise Refused("40 sites at most")
    if clean and _get(con, name)["egress"] == "proxy":
        raise Refused(f"{name} is always undercover, where no account is ever used: set its Undercover to Auto first")
    con.execute("update identities set accounts=? where name=?", (json.dumps(clean), name))
    con.commit()
    return clean


def add_account(con, name: str, site: str) -> None:
    """A site the human just signed in to for this agent joins its sites: they see it there, can remove it, and a page of that site
    is read with the account. Not on an agent always undercover, nor on the fresh browser, which keeps nothing."""
    r = con.execute("select accounts, egress from identities where name=?", (name,)).fetchone()
    if not r or name == EPHEMERAL or r["egress"] == "proxy" or not SITE_RX.match(site):
        return
    known = json.loads(r["accounts"] or "[]")
    if site not in known and len(known) < 40:
        con.execute("update identities set accounts=? where name=?", (json.dumps([*known, site]), name))   # the caller commits


WAS_STOPPED = "#stopped"   # in `forget`: the person had stopped this browser, it stops again once signed out


def forget_account(con, name: str, site: str) -> None:
    """« Remove » on an account: its browser signs out of this site alone (sign_out, by the reconciler: the browser must be up). The only
    account of a browser Browsie opened for it by itself: that browser goes, the sign-in with it. An agent the person made, or one with
    planned tasks, is never deleted by this."""
    r = _get(con, name)
    others = {a["site"] for p in list_profiles(con) if p["name"] == name for a in p["account_status"]} - {site}
    active = con.execute(f"select count(*) from tasks where identity=? and status in ({','.join('?' * len(ACTIVE))})", (name, *ACTIVE)).fetchone()[0]
    if active:   # its copies would bring the sign-in back when they end
        raise Refused("a task is using this account: stop it or let it end, then remove the account")
    planned = con.execute("select 1 from schedules where identity=?", (name,)).fetchone()
    if not others and r["client"] is not None and not planned and not is_builtin(con, name):
        delete_profile(con, name)
        return
    drop = lambda col: json.dumps([s for s in json.loads(r[col] or "[]") if s != site])
    con.execute("update identities set accounts=?, watch=?, forget=?, desired='running', used_at=? where name=?",
                (drop("accounts"), drop("watch"), json.dumps(sorted({*json.loads(r["forget"]), site, *([WAS_STOPPED] if r["desired"] == "stopped" else [])})), time.time(), name))
    con.execute("delete from logins where identity=? and site=?", (name, site))
    con.commit()


def sign_out(con, name: str, port: int) -> None:
    """The removed sites leave the browser: cookies, then what their pages stored."""
    r = _get(con, name)
    wish = set(json.loads(r["forget"]))
    gone = wish - {WAS_STOPPED}
    if not gone:
        return
    from .cdp import CDP
    try:
        c = CDP(port)
    except OSError:   # its container is up, Chrome not yet: asked again at the next pass
        return
    try:
        for ck in c.call("Storage.getCookies")["cookies"]:
            if cookie_site(ck) in gone:
                c.call("Storage.setCookies", cookies=[{k: ck[k] for k in _COOKIE_KEYS if k in ck} | {"expires": 1}])
        left = {cookie_site(ck) for ck in c.call("Storage.getCookies")["cookies"]} & gone
        tab = c.call("Target.createTarget", url="about:blank", background=True)["targetId"]   # Chrome clears an origin from a page only
        page = CDP(port, target=tab)
        try:
            for host in (h for site in gone for h in (site, f"www.{site}")):
                page.call("Storage.clearDataForOrigin", origin=f"https://{host}", storageTypes="local_storage,indexeddb,service_workers,cache_storage")
        finally:
            page.close()
            c.call("Target.closeTarget", targetId=tab)
    finally:
        c.close()
    if left:
        raise OSError(f"still signed in to {', '.join(sorted(left))}")
    keep = lambda col: json.dumps([s for s in json.loads(r[col] or "[]") if s.removeprefix(SAID) not in gone])
    con.execute("update identities set forget='[]', sites=?, signed=case when signed is null then null else ? end where name=?",
                (keep("sites"), keep("signed"), name))
    if WAS_STOPPED in wish and not con.execute(f"select 1 from tasks where identity=? and status in ({','.join('?' * len(ACTIVE))})", (name, *ACTIVE)).fetchone():
        con.execute("update identities set desired='stopped' where name=?", (name,))


TAG_RX = re.compile(r"^[^\x00-\x1f<>\"]{1,24}$")


def set_tags(con, name: str, tags: list[str]) -> list[str]:
    """The categories the user files this profile under (Content, Agency...): the back-office groups and filters by
    them. Spaces squeezed, first letter upper case, the spelling of a tag another profile already has wins (content =
    Content), 5 at most."""
    _get(con, name)
    known = {}
    for (v,) in con.execute("select tags from identities where parent is null and name != ?", (name,)):
        try:
            for t in json.loads(v or "[]"):
                known.setdefault(str(t).lower(), str(t))
        except ValueError:
            pass
    clean = []
    for raw in tags or []:
        t = " ".join(str(raw or "").split())
        if not t:
            continue
        if not TAG_RX.match(t):
            raise Refused(f"invalid tag: “{raw}” (24 characters at most, e.g. Content)")
        t = known.get(t.lower()) or t[0].upper() + t[1:]
        if t.lower() not in (c.lower() for c in clean):
            clean.append(t)
    if len(clean) > 5:
        raise Refused("5 tags at most")
    con.execute("update identities set tags=? where name=?", (json.dumps(clean), name))
    con.commit()
    return clean


ORB_COLORS = {"tangerine", "cobalt", "mint", "violet", "coral", "amber"}
BADGE_MODES = {"auto", "photo", "corner", "none"}
MARK_RX = re.compile(r"^[a-z0-9_-]{0,24}$")


def set_appearance(con, name: str, data: dict) -> dict:
    """Visual identity of a profile in the UI (orb color, badge mode, vector mark or 1-2 initials).
    Partial payloads merge into existing fields; an empty dict resets all fields."""
    row = _get(con, name)
    if not isinstance(data, dict):
        raise Refused("invalid appearance payload")
    if not data:
        out = {}
    else:
        try:
            existing = json.loads(row["appearance"] or "{}") if "appearance" in row.keys() else {}
            if not isinstance(existing, dict):
                existing = {}
        except (TypeError, ValueError):
            existing = {}
        out = dict(existing)
        if "color" in data:
            color = str(data.get("color") or "").strip().lower()
            if color:
                if color not in ORB_COLORS:
                    raise Refused(f"unknown color: {color}")
                out["color"] = color
            else:
                out.pop("color", None)
        if "mode" in data:
            mode = str(data.get("mode") or "").strip().lower()
            if mode:
                if mode not in BADGE_MODES:
                    raise Refused(f"unknown badge mode: {mode}")
                out["mode"] = mode
            else:
                out.pop("mode", None)
        if "mark" in data:
            mark = str(data.get("mark") or "").strip().lower()
            if mark:
                if not MARK_RX.match(mark):
                    raise Refused(f"invalid mark: {mark}")
                out["mark"] = mark
            else:
                out.pop("mark", None)
        if "text" in data:
            text = str(data.get("text") or "").strip()[:2].upper()
            if text:
                out["text"] = text
            else:
                out.pop("text", None)
    con.execute("update identities set appearance=? where name=?", (json.dumps(out), name))
    con.commit()
    return out


SKILL_RX = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,80}$")


def set_skills(con, name: str, skills: list[str]) -> list[str]:
    """The main Claude's skills this profile's Claude space borrows: a wish, the reconciler links them on the host."""
    _get(con, name)
    clean = []
    for raw in skills or []:
        s = (raw or "").strip()
        if not SKILL_RX.match(s):
            raise Refused(f"invalid skill name: “{raw}”")
        if s not in clean:
            clean.append(s)
    con.execute("update identities set skills=? where name=?", (json.dumps(sorted(clean)), name))
    con.commit()
    return sorted(clean)


AVATAR_MAX = 300_000   # bytes. The back-office sends a 256 px square (WebP, 10 to 40 KB); this only stops a raw upload


def avatar_type(data: bytes) -> str | None:
    """The image type from its first bytes, never from a name or a header: PNG, JPEG or WebP only (no SVG: it can
    carry script, and the photo is served from the back-office's own origin)."""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def set_avatar(con, name: str, data: bytes | None) -> float | None:
    """The profile's photo (None removes it), shown on its card, its row, and its « Modifier ». Kept in
    its row: a rename takes it along and a delete drops it, with nothing on disk to follow."""
    p = _get(con, name)
    if p["parent"] or name == EPHEMERAL:
        raise Refused(f"no photo for “{name}”")
    if data is not None:
        if len(data) > AVATAR_MAX:
            raise Refused(f"image too large: {len(data) // 1000} kB, {AVATAR_MAX // 1000} kB at most")
        if not avatar_type(data):
            raise Refused("format not accepted: PNG, JPEG or WebP")
    at = time.time() if data is not None else None
    con.execute("update identities set avatar=?, avatar_at=? where name=?", (data, at, name))
    con.commit()
    return at


def get_avatar(con, name: str) -> tuple[bytes, str] | None:
    r = con.execute("select avatar from identities where name=?", (name,)).fetchone()
    if not r or not r["avatar"]:
        return None
    data = bytes(r["avatar"])
    return data, avatar_type(data) or "application/octet-stream"


def set_watch(con, name: str, site: str, on: bool) -> list[str]:
    """Ping the phone when this profile loses its login on `site` (or stop). The reconciler does the watching."""
    p = _get(con, name)
    site = site_of("https://" + (site or "").strip().lower())
    if not SITE_RX.match(site):
        raise Refused(f"invalid site: “{site}”")
    watch = [s for s in json.loads(p["watch"] or "[]") if s != site] + ([site] if on else [])
    con.execute("update identities set watch=? where name=?", (json.dumps(sorted(watch)), name))
    con.commit()
    return sorted(watch)


def visited_unknown(con, name: str, port: int) -> list[str]:
    """The declared sites whose login no cookie we know can show, once this browser has been there: « not signed in » could then be
    wrong (signed in from its screen), so they go back to « unchecked »."""
    p = next((p for p in list_profiles(con) if p["name"] == name), None)
    known = learned_login_cookies()
    left = {a["site"] for a in (p or {}).get("account_status", []) if a["state"] == "new"} - set(LOGIN_COOKIES) - set(known)
    if not left:
        return []
    try:
        return sorted(left & {cookie_site(ck) for ck in _site_cookies(port)})
    except Exception:
        return []   # a busy browser: the next read


SAID = "said:"   # in `signed`, before a site: the person said they signed in there (« I'm signed in »)


def asks_again(con, name: str, site: str) -> None:
    """A page of this site asked to log in on this account's browser: what the person had said is over. The caller commits."""
    r = con.execute("select signed from identities where name=?", (name,)).fetchone()
    if r and r["signed"] and SAID + site in (known := json.loads(r["signed"])):
        con.execute("update identities set signed=? where name=?", (json.dumps([s for s in known if s != SAID + site]), name))


def note_signed(con, name: str, sites: list[str]) -> None:
    """Remember that this profile was signed in to these sites (seen by their cookie, or said by the human). The caller commits."""
    r = con.execute("select signed from identities where name=?", (name,)).fetchone()
    if not r or r["signed"] is None:
        return
    known = set(json.loads(r["signed"]))
    if set(sites) - known:
        con.execute("update identities set signed=? where name=?", (json.dumps(sorted(known | set(sites))), name))


def account_status(accounts: list[str], seen: list[str], learned: dict[str, set[str]] | None = None) -> list[dict]:
    """One line per site: declared by the user and/or seen logged in. state: ok | lost (known site, no session cookie)
    | unchecked (site neither in LOGIN_COOKIES nor learned) | extra (seen logged in, not declared)."""
    out = []
    for site in accounts:
        state = "ok" if site in seen else "lost" if site in LOGIN_COOKIES or site in (learned or {}) else "unchecked"
        out.append({"site": site, "state": state})
    out += [{"site": site, "state": "extra"} for site in seen if site not in accounts]
    return out


def create_profile(con, name: str, notes: str = "", proxy: str = "") -> dict:
    name = (name or "").strip().lower()
    if not NAME_RX.match(name):
        raise Refused("invalid name: lowercase letters, digits and hyphens (1 to 32 characters)")
    if con.execute("select 1 from identities where name=?", (name,)).fetchone():
        raise Refused(f"profile “{name}” already exists")
    _insert(con, name, (notes or "").strip()[:200], proxy=proxy)   # in the same insert: never started without it
    con.commit()
    return {"name": name}


def _port_busy(port: int) -> bool:
    import socket
    try:
        socket.create_connection(("127.0.0.1", port), timeout=0.3).close()
        return True
    except OSError:
        return False


def _slot_free(cdp: int) -> bool:
    return not any(_port_busy(q) for q in (cdp, NOVNC_BASE + (cdp - CDP_BASE), NOVNC_BASE + (cdp - CDP_BASE) + 1000))


def _free_slot(con, exclude: str | None = None) -> int:
    """The first CDP port of this instance's range that its DB does not use and the host does not answer on (another
    instance, or anything else, may hold it). The Neko and media ports follow from it."""
    used_c = {r[0] for r in con.execute("select cdp_port from identities where name != ?", (exclude or "",))}
    cdp = next((p for p in range(CDP_BASE, CDP_BASE + PORT_SPAN) if p not in used_c and _slot_free(p)), None)
    if cdp is None:
        raise Refused(f"no free port left in this instance's range {CDP_BASE}-{CDP_BASE + PORT_SPAN - 1}")
    return cdp


def _insert(con, name: str, notes: str = "", parent: str | None = None, proxy: str = "") -> None:
    """A new identity takes the first free slot of this instance's port range. Chosen and written under one write
    lock: tasks started together (parallel reads) each create their copy at the same moment and would pick the same
    slot (2026-10-08: four copies, two ports). The caller commits."""
    if not con.in_transaction:
        con.execute("begin immediate")
    cdp = _free_slot(con)
    con.execute("insert into identities (name, cdp_port, novnc_port, notes, created_at, parent, proxy, signed) values (?,?,?,?,?,?,?,'[]')",
                (name, cdp, NOVNC_BASE + (cdp - CDP_BASE), notes, time.time(), parent, proxy))


def ensure_ports(con, name: str) -> str | None:
    """Before a worker starts (host side: the reconciler): its ports must be in this instance's range and free on the
    host. Otherwise move it to a free slot and say so. Covers a row written where the host cannot be seen (the
    back-office runs in a container) and a port taken since by another instance or program."""
    r = con.execute("select cdp_port, novnc_port from identities where name=?", (name,)).fetchone()
    in_range = CDP_BASE <= r["cdp_port"] < CDP_BASE + PORT_SPAN and r["novnc_port"] == NOVNC_BASE + (r["cdp_port"] - CDP_BASE)
    if in_range and _slot_free(r["cdp_port"]):
        return None
    cdp = _free_slot(con, exclude=name)
    con.execute("update identities set cdp_port=?, novnc_port=? where name=?", (cdp, NOVNC_BASE + (cdp - CDP_BASE), name))
    con.commit()
    why = "outside this instance's range" if not in_range else "already in use on the machine"
    return f"ports {r['cdp_port']}/{r['novnc_port']} {why}: moved to {cdp}/{NOVNC_BASE + (cdp - CDP_BASE)}"



def _depth(value) -> str:
    from . import depth
    try:
        return depth.check(value)
    except depth.BadDepth as exc:
        raise Refused(str(exc))


def set_depth(con, task_id: int, value: str) -> str:
    """Change how far the task's next run goes (depth.CHOICES). A run in progress keeps the level it started with."""
    from . import depth
    value = _depth(value)
    if not con.execute("update tasks set depth=? where id=?", (value, task_id)).rowcount:
        raise Refused(f"unknown task: {task_id}")
    db.add_event(con, task_id, "note", f"Level: {depth.LABELS[value].lower()}", touch=False)
    con.commit()
    return value


def autofinish_default(con) -> bool:
    """What « Finish without asking » says in Settings: the choice of a new task when nobody made one. The host reads its
    .env; the back-office container cannot, it reads what the host published."""
    from .runtime import ENV_FILE, bypass_enabled
    if ENV_FILE.is_file():
        return bypass_enabled()
    said = ((db.get_meta(con).get("settings") or {}).get("value") or {}).get("BYPASS_APPROVALS") or {}
    return str(said.get("hint") or "").lower() in ("1", "true", "on", "yes") or bypass_enabled()


def set_autofinish(con, task_id: int, on: bool, source: str = "the back-office") -> bool:
    """Change a task's « Finish without asking ». Read at each of its commands: a run in progress follows it too."""
    row = con.execute("select autofinish from tasks where id=?", (task_id,)).fetchone()
    if not row:
        raise Refused(f"unknown task: {task_id}")
    if row["autofinish"] is None or bool(row["autofinish"]) != bool(on):
        con.execute("update tasks set autofinish=? where id=?", (1 if on else 0, task_id))
        db.add_event(con, task_id, "note", f"Finish without asking: {'on' if on else 'off'} ({source_label(source)})", touch=False)
        con.commit()
    return bool(on)


def add_task(con, identity: str, goal: str, sites: list[str] | None = None, shared: bool = False,
             quiet: bool = False, proxy: bool = False, decision: str = "", egress: str = "", depth: str = "",
             created_by: str = "", autofinish: bool | None = None, files: list | None = None) -> int:
    """A task, waiting for the terminal (the back-office and the CLI both write it; neither ever runs it).
    created_by: who creates it (provenance.py), written down with the task; every caller says it (a test fails on one that does not).
    quiet: never notify the phone about it (a test). Raises Refused for an unknown profile, an empty goal or a bad site:
    the caller shows the message. identity EPHEMERAL: tied to no profile (a blank browser). egress: which way it leaves
    (egress.CHOICES, or as shown: never, if-blocked, auto, always); "" = what its profile says, else Settings. proxy=True is
    the old spelling of always. depth: how far a launched run goes (depth.CHOICES), '' = normal. autofinish: it makes the
    final click itself (« Finish without asking »), None = what Settings says now. files: what the person hands to it (given.resolve)."""
    from .autopilot import normalize_sites
    from . import egress as eg
    depth = _depth(depth)
    identity = now_called(con, (identity or "").strip().lower())
    egress = "proxy" if proxy else eg.check_wish(egress) or eg.default_wish(con, identity)
    proxy = egress == "proxy"
    if identity == EPHEMERAL:
        if shared:
            raise Refused("an ephemeral task has no profile browser: untick “In the profile's own browser”")
        _ensure_ephemeral(con)
    elif identity == DEFAULT:
        ensure_default(con)
    row = con.execute("select desired from identities where name=?", (identity,)).fetchone()
    if not row or row["desired"] == "deleted":
        raise Refused(f"unknown profile: {identity!r}")
    goal = (goal or "").strip()
    if not goal:
        raise Refused("the goal is empty")
    try:
        sites = normalize_sites(sites or [])
    except ValueError as exc:
        raise Refused(f"sites: {exc}")   # the CLI says --sites; the user reads this in the back-office
    now = time.time()
    try:
        created_by = provenance.normalize(created_by) if created_by else ""
    except provenance.BadValue as exc:
        raise Refused(str(exc))
    decision = set_decision_check(decision)
    handed = _handed(files, shared)
    on_proxy = bool(con.execute("select proxy from identities where name=?", (identity,)).fetchone()["proxy"])
    if proxy and shared and not on_proxy:
        raise Refused("the profile's browser leaves through this machine's IP: pick another internet exit, or untick “In the profile's own browser”")
    if egress == "home" and shared and on_proxy:
        raise Refused("the profile's browser leaves through the residential proxy: untick “In the profile's own "
                      "browser” for a copy on this machine's IP, or pick another internet exit")
    if proxy and not eg.proxy_configured():
        raise Refused(eg.NO_PROXY)
    cur = con.execute("insert into tasks (identity, goal, created_at, updated_at, shared, sites, quiet, egress, "
                      "decision_engine, depth, created_by, autofinish) values (?,?,?,?,?,?,?,?,?,?,?,?)",
                      (identity, goal, now, now, 1 if shared else 0, json.dumps(sites), 1 if quiet else 0,
                       egress, decision, depth, created_by,
                       1 if (autofinish_default(con) if autofinish is None else autofinish) else 0))
    db.add_event(con, cur.lastrowid, "status", "en_attente")
    given.to_task(con, db.db_path().parent, cur.lastrowid, handed)
    con.commit()
    return cur.lastrowid


def _handed(files, shared) -> list:
    """The files of a new task, a schedule or an instruction, checked. A profile's own open browser has no folder for them."""
    try:
        paths = given.resolve(db.db_path().parent, files)
    except given.Bad as exc:
        raise Refused(str(exc))
    if paths and shared:
        raise Refused("files cannot go to the browser that is already open: turn off “In its open browser”, or remove the files")
    return paths


def _schedule_row(con, sid: int):
    row = con.execute("select * from schedules where id=?", (sid,)).fetchone()
    if not row:
        raise Refused(f"unknown schedule: {sid}")
    return row


def model_catalog(con, key: str, live=None) -> list[dict]:
    """A model catalog of the « Lancer avec » pickers, `openrouter_models` or `opencode_models`: what the host
    published (meta), else a live read (OpenRouter is public; `opencode models` exists only on the host). Each
    [{id, label}], the id being the engine key (`openrouter/<publisher>/<model>`, `opencode/<model>`), by label."""
    from . import launcher
    stored = (db.get_meta(con).get(key) or {}).get("value")
    if isinstance(stored, dict) and stored:
        models = stored
    else:
        try:
            models = (live or (launcher.openrouter_models if key == "openrouter_models" else launcher.opencode_models))()
        except Exception:
            models = {}
    if models and key in ("openrouter_models", "opencode_models"):
        cat = "openrouter" if key == "openrouter_models" else "opencode"
        launcher._catalog_cache[cat] = (time.time(), models)
    prefix = "openrouter/" if key == "openrouter_models" else ""
    out = [{"id": f"{prefix}{mid}", "label": ((info or {}).get("label") if isinstance(info, dict) else None) or mid}
           for mid, info in (models or {}).items()]
    return sorted(out, key=lambda e: e["label"].lower())


def reconnect_profile(con, name: str, site: str, source: str = "the back-office") -> dict:
    """« Se reconnecter » on an account of a profile: the same task the bell opens when a watched login goes
    (reconciler.reconnect_task), minus the tab, which the back-office container cannot open (no CDP from there): the
    task waits « connexion requise » on the profile's own browser, and the reconciler ends it once the login is back
    (reconciler.close_reconnects, through the same `watch` event). One open reconnect task per profile and site.
    Returns {id, site, existing}; Refused for a bad site or profile."""
    from . import reconciler
    site = site_of(site if "://" in site else f"https://{site}")
    if not SITE_RX.match(site):
        raise Refused(f"invalid site: “{site}”")
    open_ = reconciler.open_reconnect(con, name, site)
    if open_:
        return {"id": open_["id"], "site": site, "existing": True}
    first = any(p["name"] == name and any(a["site"] == site and a["state"] == "new" for a in p["account_status"]) for p in list_profiles(con))
    tid = add_task(con, name, f"{'Sign in' if first else 'Log back in'} to {site}", sites=[site], shared=True,
                   egress="" if (con.execute("select proxy from identities where name=?", (name,)).fetchone() or {"proxy": ""})["proxy"]
                   else "home",   # the person signs in on the profile's own browser, whatever Undercover says for its tasks
                   created_by=provenance.of_source(source))
    wake(con, name)   # a sleeping profile: the human signs in on its own browser, the reconciler starts it
    db.add_event(con, tid, "watch", site)
    detail = f"login needed on https://{site}/"
    con.execute("update tasks set status='login', detail=?, updated_at=? where id=?", (detail, time.time(), tid))
    db.add_event(con, tid, "status", f"login {detail}")
    con.commit()
    return {"id": tid, "site": site, "existing": False}


def leave_sign_in(con, task_id: int) -> bool:
    """« Sign in to SITE » is done on the agent's own browser; the real request often comes next, in the same conversation (two
    beginners out of four, 31/12/2026). From there it is a task like any other: its own copy of the browser, signed in too, where
    files and downloads are kept, and the login watch no longer ends it."""
    if not con.execute("select 1 from tasks t join events e on e.task_id=t.id and e.kind='watch' where t.id=? and t.shared=1", (task_id,)).fetchone():
        return False
    con.execute("update tasks set shared=0, worker='', egress='auto', egress_used='', site_sides='{}' where id=?", (task_id,))
    con.execute("update events set kind='note', message='Sign-in: ' || message where task_id=? and kind='watch'", (task_id,))
    con.commit()
    return True


def add_schedule(con, identity: str, goal: str, cron: str = "", run_at: float | None = None, engine: str = "",
                 sites: list[str] | None = None, shared: bool = False, quiet: bool = False, egress: str = "",
                 decision: str = "", depth: str = "", autofinish: bool | None = None, files: list | None = None,
                 created_by: str = "") -> int:
    """A task to create on a cron expression or on one date (schedule.py); the reconciler creates it, and launches it
    with `engine` when given. The task's own settings are checked now, as add_task would: a mistake shows here, not at 3 am."""
    from . import schedule
    from .autopilot import normalize_sites
    from . import egress as eg
    identity = now_called(con, (identity or "").strip().lower())
    goal = (goal or "").strip()
    cron = (cron or "").strip()
    if identity == DEFAULT:
        ensure_default(con)
    row = con.execute("select desired from identities where name=?", (identity,)).fetchone()
    if identity != EPHEMERAL and (not row or row["desired"] == "deleted"):
        raise Refused(f"unknown profile: {identity!r}")
    if not goal:
        raise Refused("the goal is empty")
    if engine and not engine_lookup(con, engine):
        raise Refused(f"unknown engine: {engine!r}")
    depth = _depth(depth)
    egress = eg.check_wish(egress)   # "" = decided when each task is created: its profile's choice, else Settings
    if identity == EPHEMERAL and shared:
        raise Refused("an ephemeral task has no profile browser")
    try:
        sites = normalize_sites(sites or [])
        schedule.check(cron, run_at)
    except (ValueError, schedule.BadCron) as exc:   # BadCron is a ValueError
        raise Refused(str(exc))
    decision = set_decision_check(decision)
    handed = _handed(files, shared)
    cur = con.execute("insert into schedules (identity, goal, sites, shared, quiet, egress, decision, depth, engine, cron, "
                      "run_at, created_at, created_by, autofinish) values (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                      (identity, goal, json.dumps(sites), 1 if shared else 0, 1 if quiet else 0, egress, decision, depth,
                       engine, cron, run_at or None, time.time(), created_by,
                       1 if (autofinish_default(con) if autofinish is None else autofinish) else 0))
    given.to_schedule(con, db.db_path().parent, cur.lastrowid, handed)
    con.commit()
    return cur.lastrowid


def update_schedule(con, sid: int, enabled: bool | None = None, cron: str | None = None, run_at: float | None = None,
                    autofinish: bool | None = None) -> None:
    """Pause or resume, or change the time or « Finish without asking » (for its next tasks). Resuming recomputes the next time (a pause never makes up missed runs)."""
    from . import schedule
    row = _schedule_row(con, sid)
    new_cron = row["cron"] if cron is None else cron.strip()
    new_at = row["run_at"] if run_at is None else run_at
    if cron is not None and run_at is None:
        new_at = None
    if run_at is not None and cron is None:
        new_cron = ""
    if cron is not None or run_at is not None:
        try:
            schedule.check(new_cron, new_at)
        except schedule.BadCron as exc:
            raise Refused(str(exc))
    on = row["enabled"] if enabled is None else int(enabled)
    if (enabled, cron, run_at) != (None, None, None) and on and not new_cron and (new_at or 0) < time.time() - 60:
        raise Refused("this date has passed: pick another one")
    if (enabled, cron, run_at) != (None, None, None):   # the choice alone never moves the next time
        con.execute("update schedules set cron=?, run_at=?, enabled=?, next_run=NULL, message='' where id=?", (new_cron, new_at, on, sid))
    if autofinish is not None:
        con.execute("update schedules set autofinish=? where id=?", (1 if autofinish else 0, sid))
    con.commit()


def schedule_now(con, sid: int) -> None:
    row = _schedule_row(con, sid)
    con.execute("update schedules set next_run=?, enabled=1 where id=?", (time.time() - 1, sid))   # due at the next pass
    con.commit()


def delete_schedule(con, sid: int) -> None:
    _schedule_row(con, sid)
    con.execute("delete from schedules where id=?", (sid,))
    shutil.rmtree(given.schedule_dir(db.db_path().parent, sid), ignore_errors=True)
    con.execute("update tasks set schedule=NULL where schedule=?", (sid,))
    con.commit()


def set_decision_check(decision: str) -> str:
    """'' (the default: what the configuration says), a key this instance offers (decision.available()), or an `openrouter/...`
    catalog pick (never on a local-only instance); Refused otherwise."""
    from . import decision as dec
    from .runtime import local_only
    decision = dec.ALIASES.get((decision or "").strip(), (decision or "").strip())
    if decision and decision not in dec.available():
        if not dec.is_openrouter_key(decision):
            raise Refused(f"the model that picks the clicks is unknown or not available on this instance: {decision!r}")
        if local_only():
            raise Refused(f"the model that picks the clicks ({decision!r}): this instance is local-only (never OpenRouter)")
    return decision


def set_decision(con, task_id: int, decision: str) -> None:
    """The decision model of this task's next jev steps (the « Décision » select); a step already running keeps its own."""
    decision = set_decision_check(decision)
    if not con.execute("update tasks set decision_engine=? where id=?", (decision, task_id)).rowcount:
        raise Refused(f"unknown task: {task_id}")
    con.commit()


def engine_lookup(con, key: str) -> dict | None:
    """One « Lancer avec » engine by its key, as this process can see it.

    The live offer first (`launcher.engine_entry`: the fixed engines, a catalog pick, a legacy key, and, on the
    host, the Qwen llama-swap is running). The back-office container cannot see llama-swap itself, so it falls
    back to the offer the host published (reconciler.workspaces writes it to meta `engines`). Without that
    fallback a local model picked in the select would be refused as unknown here, although the host runs it fine."""
    from .launcher import LOCAL, engine_entry, engines, local_key
    stored = (db.get_meta(con).get("engines") or {}).get("value")
    stored = stored if isinstance(stored, dict) else {}
    key = local_key(key)
    if key == LOCAL:   # the live entry (host), else the host's published one (container: its label and GPU), else legacy
        return engines().get(LOCAL) or stored.get(LOCAL) or engine_entry(LOCAL)
    entry = engine_entry(key)
    if entry:
        return entry
    return stored.get(key)


def _run_default(con, use_name: str = "run") -> str:
    """The agent used when none is named: [use] of the host's config.toml, or what the host published (the back-office
    container cannot read the file). Raises Refused when nothing says."""
    from .engines import missing, use
    from .launcher import default_engine
    stored = (db.get_meta(con).get("engines") or {}).get("value") or {}
    chosen = (use(use_name) or default_engine()
              or next((k for k, e in stored.items() if isinstance(e, dict) and e.get("default")), "")
              or (((db.get_meta(con).get("config") or {}).get("value") or {}).get("use") or {}).get(use_name, ""))
    if not chosen:
        raise Refused("no agent was named: pick one, or the one used by default is " + missing("run"))
    return chosen


WISH_WORDS = {"stop": "stop", "delete": "deletion", "termine": "finishing"}


def wish_word(wish: str) -> str:
    """What a pending wish is called in a sentence the user reads (never the stored key)."""
    return WISH_WORDS.get(wish, wish)


def request_launch(con, task_id: int, engine: str = "", source: str = "the back-office", depth: str = "") -> None:
    """Ask the host to run this task with `engine` (launcher.ENGINES), at `depth` when given (else the task's own).
    Only a wish: the back-office never runs it. Raises Refused for an unknown engine, an unknown or ended task, or one already asked for or running."""
    from . import decision as dec
    from .launcher import local_key
    if con.execute("select 1 from tasks where id=? and launch_engine='sample'", (task_id,)).fetchone():
        engine = "sample"   # a script (sample.py), whichever AI the button named
    engine = local_key(engine or _run_default(con))   # any name of the local model is recorded as `local`: resolved at launch, never pinned
    entry = engine_lookup(con, engine)
    if not entry:
        raise Refused(f"unknown engine: {engine!r}")
    if entry.get("full") and entry.get("harness", "claude") != "claude":
        raise Refused("“My Claude” only exists for Anthropic models (Claude Code)")
    if depth:
        depth = _depth(depth)
    t = con.execute("select id, status, launch, launch_at, decision_engine, updated_at, followup, wish, signing from tasks where id=?",
                    (task_id,)).fetchone()
    if not t:
        raise Refused(f"unknown task: {task_id}")
    if t["wish"]:
        raise Refused(f"task #{task_id}: {wish_word(t['wish'])} in progress")
    from .human import _not_signing
    _not_signing(t)
    why = dec.conflict(entry, t["decision_engine"])
    if why:
        raise Refused(why)
    has_failed_followup = bool((t["followup"] or "").strip()) and t["launch"] == "erreur"
    if t["status"] in db.DONE and not has_failed_followup:
        raise Refused(f"task #{task_id} ({db.status_label(t['status'])}): create a new task")
    if t["status"] not in db.LAUNCHABLE and not db.can_resume(t) and not has_failed_followup:   # en_cours: only once its pilot is gone (db.RESUME_AFTER)
        raise Refused(f"task #{task_id} ({db.status_label(t['status'])}): someone is already driving it, wait for it to stop"
                      + (f" ({db.RESUME_AFTER} s without activity)" if t["status"] == "en_cours" else ""))
    # a run asked for after Claude's usage limit resets (launch_at in the future) is not « already requested »: a manual
    # Run starts it now, with the engine chosen here
    wait = db.waiting_until(t)
    if t["launch"] in ("demandee", "en_cours") and not wait:
        raise Refused(f"A run is already {'requested' if t['launch'] == 'demandee' else 'running'} on task #{task_id}")
    now = time.time()
    if not con.execute("update tasks set launch='demandee', launch_engine=?, launch_at=? where id=? "
                       "and (launch not in ('demandee','en_cours') or (launch='demandee' and launch_at > ?))",
                       (engine, now, task_id, now)).rowcount:   # a double click: the first one won
        raise Refused(f"A run is already requested on task #{task_id}")
    if depth:
        con.execute("update tasks set depth=? where id=?", (depth, task_id))
    db.add_event(con, task_id, "launch", f"Requested from {source_label(source)}: {entry['label']}")
    con.commit()


FOLLOWUP_MAX = 4000   # characters of instructions waiting on one task


def request_followup(con, task_id: int, text: str, engine: str = "", source: str = "the back-office", files: list | None = None) -> str:
    """Add instructions to a task, whatever its status: the host runs its harness on it again, in the task's own session
    when it has one (launcher.py, Claude only). A run in progress gets them when it ends; an ended task is reopened. Only a wish.
    A task the person's own AI drives (connected.py) keeps them for it while it is there, or when Browsie has no AI of its own.
    Returns the engine (`mcp:<client>` for a connected AI). Raises Refused for an empty text, an unknown task or engine, a stop or delete asked."""
    from .launcher import resume_engine
    text = (text or "").strip()
    if not text:
        raise Refused("the instruction is empty")
    t = con.execute("select id, status, launch, launch_engine, decision_engine, wish, followup, signing, shared, created_by from tasks where id=?",
                    (task_id,)).fetchone()
    if not t:
        raise Refused(f"unknown task: {task_id}")
    if t["wish"]:
        raise Refused(f"task #{task_id}: {wish_word(t['wish'])} in progress")
    from .human import _not_signing
    _not_signing(t)
    if t["launch_engine"] == "sample":
        raise Refused("the sample follows a fixed script and cannot answer: connect your AI, then give it a task of your own")
    from . import connected
    if connected.drives(t) and t["status"] not in db.DONE and (connected.here(con, task_id) or not _has_ai(con, engine)):
        return _for_connected(con, t, text, source, files)
    from .launcher import local_key
    engine = local_key(engine or t["launch_engine"] or _run_default(con, "resume"))   # a legacy local id: the `local` entry
    entry = engine_lookup(con, engine)
    if not entry:
        raise Refused(f"unknown engine: {engine!r}")
    if entry.get("full") and entry.get("harness", "claude") != "claude":
        raise Refused("“My Claude” only exists for Anthropic models (Claude Code)")
    running = local_key(t["launch_engine"] or resume_engine() or engine)
    if t["launch"] == "en_cours" and engine != running:   # the per-model caps count the running engine
        raise Refused(f"A run is going with {(engine_lookup(con, running) or {}).get('label', running)}: "
                      "the instruction will go with that model, or wait for this turn to end to change it")
    from . import decision as dec
    why = dec.conflict(entry, t["decision_engine"])
    if why:
        raise Refused(why)
    signing_in = t["shared"] and con.execute("select 1 from events where task_id=? and kind='watch'", (task_id,)).fetchone()
    handed = _handed(files, t["shared"] and not signing_in)   # a sign-in gets its own copy first (leave_sign_in)
    pending = f"{t['followup']}\n\n{text}" if t["followup"] else text
    if len(pending) > FOLLOWUP_MAX:
        raise Refused(f"instruction too long ({len(pending)} characters waiting, {FOLLOWUP_MAX} at most)")
    con.execute("update tasks set followup=?, launch_engine=? where id=?", (pending, engine, task_id))
    from .autopilot import sites_in_goal
    sites = json.loads(con.execute("select sites from tasks where id=?", (task_id,)).fetchone()["sites"] or "[]")
    added = [x for x in sites_in_goal(text) if x not in sites]
    if sites and added:   # « regarde aussi sur autoscout24.de » on a task with given sites: the human widens them (#1);
        # a free search stays free (no sites written)
        con.execute("update tasks set sites=? where id=?", (json.dumps(sites + added), task_id))
    from . import egress
    egress.reopen(con, task_id)   # an ended task decides its way out again (proxy scout), as a new task would
    # a run in progress (or already asked) takes it at its end (launcher.tick); otherwise it is asked now
    # (a launch waiting for Claude's usage limit to reset starts now: the human's instruction is worth the try)
    now = time.time()
    con.execute("update tasks set launch='demandee', launch_at=? where id=? and "
                "(launch not in ('demandee','en_cours') or (launch='demandee' and launch_at > ?))", (now, task_id, now))
    db.add_event(con, task_id, "consigne", f"From {source_label(source)} ({entry['label']}): {text}")
    if handed:
        given.to_task(con, db.db_path().parent, task_id, handed,
                      con.execute("select max(id) from events where task_id=? and kind='consigne'", (task_id,)).fetchone()[0])
    con.commit()
    return engine


def _has_ai(con, engine: str) -> bool:
    try:
        return bool(engine_lookup(con, engine or _run_default(con, "resume")))
    except Refused:
        return False


def _for_connected(con, t, text: str, source: str, files: list | None) -> str:
    """An instruction for the person's own AI (connected.py): its next tool call gives it. Nothing is launched."""
    from . import connected
    handed = _handed(files, t["shared"])
    if len(t["followup"]) + len(text) > FOLLOWUP_MAX:
        raise Refused(f"instruction too long ({len(t['followup']) + len(text)} characters waiting, {FOLLOWUP_MAX} at most)")
    db.add_event(con, t["id"], "consigne", f"From {source_label(source)} ({connected.name_of(t['created_by'])}): {text}", touch=False)
    if handed:
        new = given.to_task(con, db.db_path().parent, t["id"], handed,
                            con.execute("select max(id) from events where task_id=? and kind='consigne'", (t["id"],)).fetchone()[0])
        text += f"\n(Files added to the task: {', '.join(f['name'] for f in new)})"
    connected.leave_note(con, t, f"The user wrote in Browsie: {text}")
    con.commit()
    return t["created_by"]


def keep_for_terminal(con, t, text: str, source: str, files: list | None) -> None:
    """A reply on a task a terminal drives (human.terminal_drives): kept in its journal, where `admin task show` gives it
    whole. Nothing is launched."""
    text = (text or "").strip()
    if not text:
        raise Refused("the instruction is empty")
    if len(text) > FOLLOWUP_MAX:
        raise Refused(f"instruction too long ({len(text)} characters, {FOLLOWUP_MAX} at most)")
    handed = _handed(files, t["shared"])
    db.add_event(con, t["id"], "consigne", f"From {source_label(source)} (your terminal): {text}")
    if handed:
        given.to_task(con, db.db_path().parent, t["id"], handed,
                      con.execute("select max(id) from events where task_id=? and kind='consigne'", (t["id"],)).fetchone()[0])
    db.add_event(con, t["id"], "note", f"No AI started: this task is driven from a terminal ({source_label(source)})")
    con.commit()


def request_stop(con, task_id: int, source: str = "the back-office") -> None:
    """Ask the host to stop this task: its Claude run and its jev steps are killed, then it ends « annulee » (its browser
    copy goes with it). Only a wish: the host does it within a few seconds (launcher.wishes)."""
    t = con.execute("select status, wish from tasks where id=?", (task_id,)).fetchone()
    if not t:
        raise Refused(f"unknown task: {task_id}")
    if t["status"] in db.DONE:
        raise Refused(f"task #{task_id} is already {db.status_label(t['status'])}")
    if t["wish"]:
        raise Refused(f"task #{task_id}: {wish_word(t['wish'])} already requested")
    con.execute("update tasks set wish='stop', updated_at=? where id=?", (time.time(), task_id))
    db.add_event(con, task_id, "note", f"Stop requested from {source_label(source)}")
    con.commit()


def request_delete(con, task_id: int, source: str = "the back-office") -> None:
    """Ask the host to delete an ended task for good: its rows, screenshots, files, kept pages and Claude log are removed
    (launcher.wishes). A task still going is stopped first (« Arrêter »), never deleted from under its run."""
    t = con.execute("select status, wish from tasks where id=?", (task_id,)).fetchone()
    if not t:
        raise Refused(f"unknown task: {task_id}")
    if t["status"] not in db.DONE:
        raise Refused(f"task #{task_id} ({db.status_label(t['status'])}): stop it first, only an ended task can be deleted")
    if t["wish"] == "delete":
        raise Refused(f"task #{task_id}: deletion already requested")
    con.execute("update tasks set wish='delete', updated_at=? where id=?", (time.time(), task_id))
    db.add_event(con, task_id, "note", f"Deletion requested from {source_label(source)}")
    con.commit()


# --- one throw-away worker per task ----------------------------------------------------------
# A task runs on a COPY of its profile (own browser, own Neko screen), so tasks on the same profile run in
# parallel without sharing tabs or a screen. The profile itself is only for setting up logins; whatever a task
# does inside its copy (including a login done during a hand-off) is discarded with it.

_COPY_SKIP = shutil.ignore_patterns("Singleton*", "Cache", "Code Cache", "GPUCache", "GrShaderCache",
                                     "ShaderCache", "Crashpad", "BrowserMetrics*", "CacheStorage", "*.lock",
                                     "jev-terminal-sites.json",   # egress.TERMINAL_SITES: each task writes its own
                                     # Chrome's half-written files: renamed to the real name, or gone, within milliseconds
                                     ".com.google.Chrome.*", ".org.chromium.Chromium.*")


def _copy_profile(src, dst, tries: int = 3) -> None:
    """Copy a profile its own browser may be using (it wakes for a few seconds to take back a task's cookies). Chrome
    deletes files between the moment a folder is listed and the moment they are copied, and copytree then fails as a
    whole (task 2148, 14/12/2026: no Farcaster post). Such a copy is made again, so that files that go together (LevelDB)
    come from the same moment; the last one is kept without the files Chrome removed. Any other error is raised."""
    for left in reversed(range(tries)):
        shutil.rmtree(dst, ignore_errors=True)
        try:
            shutil.copytree(src, dst, ignore=_COPY_SKIP, symlinks=True)
            return
        except shutil.Error as exc:
            # « vanished » = errno 2 on the SOURCE; on the destination, something removes the copy under us (#55)
            if any(not (why.startswith("[Errno 2]") and why.endswith(repr(str(name)))) for name, _, why in exc.args[0]):
                raise
            if left:
                time.sleep(0.2)


@contextmanager
def preparing(task_id: int, timeout: float = 300.0):
    """One command at a time decides a task's way out and makes its worker (#55). `admin read N a & admin read N b` on a
    task with no worker yet both copied the profile into the same folder (FileExistsError for one, shutil.Error for the
    other: its peer's rmtree had removed the files it was copying), and wrote the way out twice. The one that waits
    re-reads the task under the lock, finds the worker the first made and goes on; the usual « already driven » rule
    then says which of them drives it. Its own file, never `<worker>.lock` (that one means « driven »): `task-N.lock`,
    swept with the other small lock files once the task has been quiet for an hour (reconciler.sweep_leaks).
    Refused after `timeout` s: a copy that long is stuck, and the message says where."""
    import fcntl
    folder = DATA / "locks"
    folder.mkdir(parents=True, exist_ok=True)
    with open(folder / f"task-{task_id}.lock", "w") as lock:
        end = time.monotonic() + timeout
        while True:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                if time.monotonic() >= end:
                    raise Refused(f"task #{task_id} is still being prepared by another command "
                                  f"(profile copy, more than {timeout:.0f} s): try again when it has finished") from None
                time.sleep(0.1)
        yield


def ensure_worker(con, task) -> "sqlite3.Row":
    """The identity row a task runs on: the profile itself (--shared) or its own copy, created on first use. Under
    `preparing(task id)` when several commands may start together (cli._prepare): the row passed in is read before the
    lock, so the caller re-reads the task once it holds it."""
    if task["shared"]:   # the profile's own browser: a use, and a wake when it sleeps (the caller waits for it)
        wake(con, task["identity"])
        return _get(con, task["identity"])
    have = con.execute("select * from identities where name=? and desired!='deleted'", (task["worker"] or "",)).fetchone()
    if have and have["parent"] and have["desired"] == "stopped":   # stopped by the reaper after hours idle (orphans.py)
        con.execute("update identities set desired='running' where name=?", (have["name"],))
        # a sign of life: without it the reaper sees a copy asked for, still idle for hours, and stops it again
        # while the command waits up to 90 s for it to be ready (relecture 17/11)
        db.add_event(con, task["id"], "note", "Browser copy woken up for a command")
        con.commit()
        return _get(con, have["name"])
    if have:
        return have
    parent = _get(con, task["identity"])
    # on the residential proxy (egress.py): a BLANK browser, never the identity's cookies on a foreign IP. The way out is
    # the one the task decided (egress_used): a --proxy profile's copy leaves through the proxy unless the task chose home
    # (#67: the profile's own proxy used to win over `--egress home`). Not decided yet (an older row): the profile's.
    used = task["egress_used"] if "egress_used" in task.keys() else ""
    wish = (task["egress"] if "egress" in task.keys() else "") or "auto"
    # A --proxy profile's copy is on the proxy unless the TASK chose home: a row written by the code before #67 says
    # egress_used=home for an automatic task of such a profile, and its copy, made again after a purge, must not leave from here.
    proxied = used == "proxy" or (bool(parent["proxy"]) and wish != "home")
    # one name per side, so that a task can have both: `<profile>-t<N>`, and `-u` (undercover) when it is not the profile's own way
    # out. bin/humanize.py gives `-u` a screen of its own: it does not look like the profile's other browsers.
    name = f"{parent['name']}-t{task['id']}" + ("-u" if proxied and not parent["proxy"] else "")
    if name == (task["spare"] if "spare" in task.keys() else ""):   # taken by its browser on the other side (made before the names
        name += "-u" if proxied else "-h"                           # had a side, or a --proxy profile's blank one at home)
    src, dst = PROFILES_DIR / parent["name"], PROFILES_DIR / name
    if con.execute("select 1 from identities where name=?", (name,)).fetchone():
        raise Refused(f"worker “{name}” already exists (being deleted?): try again in a few seconds")
    if src.exists() and not proxied and not parent["proxy"]:   # a --proxy profile's cookies stay behind its proxy, at home too
        _copy_profile(src, dst)
    else:
        shutil.rmtree(dst, ignore_errors=True)
        dst.mkdir(parents=True)
    _insert(con, name, f"task #{task['id']}", parent["name"], proxy="residential" if proxied else "")
    con.execute("update tasks set worker=? where id=?", (name, task["id"]))
    con.commit()
    return _get(con, name)


_COOKIE_KEYS = ("name", "value", "domain", "path", "secure", "httpOnly", "sameSite", "priority", "sourceScheme",
                "sourcePort", "partitionKey")


IGNORED_RX = re.compile(r"\bskipped(?: on \S+)?: the task (?:goes on|ends)|\bskipped by you\b|\bignorée\b")   # what a status event says when « Skip » was chosen (English now, French in older rows)
DONE_BY_HAND_RX = re.compile(r"done by hand|faite à la main", re.I)   # what « C'est fait » writes in the status event (English now, French in older rows)


def had_handoff(con, task_id: int) -> bool:
    """A login, 2FA or captcha hand-off the human DID: the task went on (`en_cours`) after it, not by « Ignorer »
    (its status event says « … skipped », or « … ignorée » in an older row). Only then may the copy's cookies go back to the profile (eBay cookies
    were brought back after an ignored login, tasks 75 and 76)."""
    rows = con.execute("select message from events where task_id=? and kind='status' order by id", (task_id,)).fetchall()
    waiting = False
    for (msg,) in rows:
        if msg.startswith(("login", "2fa", "captcha")):
            waiting = True
        elif waiting and msg.startswith("en_cours"):
            if not IGNORED_RX.search(msg):
                return True
            waiting = False
        elif waiting:
            waiting = False   # ended or another state without going on: nothing was done
    return False


def copy_holds_login(con, task_id: int) -> bool:
    """The task's copy holds a login cookie (a known site's, a learned one, or a generic name): the login it made is real."""
    pair = _task_browsers(con, task_id)
    copy = pair[0] if pair else None
    if not copy or copy["observed"] != "running":
        return False
    try:
        cookies = _site_cookies(copy["cdp_port"])
    except OSError:
        return False
    learned = learned_login_cookies()
    return any(not NOT_LOGIN.match(c["name"]) and is_login_cookie(cookie_site(c), c["name"], learned) for c in cookies)


def handoff_login_done(con, task_id: int) -> bool:
    """A hand-off whose login was really done, so the copy's cookies may go back to the profile (#146): « C'est fait »
    (« done by hand » / « faite à la main » in the status event), or, on an automatic resume alone (a new command sent to a
    task waiting for a login: the resume proves nothing), a login cookie in the copy. `had_handoff` says a hand-off
    happened and the task went on; it cannot tell an automatic resume from a login done without « C'est fait » (task #1223:
    three resumes on a Facebook login wall, then four logged-out cookies copied back to the profile)."""
    if not had_handoff(con, task_id):
        return False
    if any(DONE_BY_HAND_RX.search(m) for (m,) in
           con.execute("select message from events where task_id=? and kind='status'", (task_id,))):
        return True
    return read_past_the_wall(con, task_id) or copy_holds_login(con, task_id)


WALL_RX = re.compile(r"^login (?:login needed )?on (https?://\S+)")


def read_past_the_wall(con, task_id: int) -> bool:
    """The very page that asked to log in was read afterwards without asking: someone signed in, the person without « I'm signed
    in » or the AI with the credentials of the request (trial of 31/12/2026: asked again at each run, the sign-in was never kept)."""
    page, walls = lambda u: u.split("#")[0].split("?")[0].split("://")[-1].rstrip("/"), set()
    for kind, msg in con.execute("select kind, message from events where task_id=? and kind in ('status','read') order by id", (task_id,)):
        if kind == "status":
            m = WALL_RX.match(msg)
            if m:
                walls.add(page(m[1]))
            continue
        try:
            pages = json.loads(msg).get("pages") or []
        except (ValueError, AttributeError):
            continue
        if any(page(p.get("url") or "") in walls and not (p.get("needs") or p.get("error") or p.get("refused")) for p in pages):
            return True
    return False


def fresh_cookies(src: list[dict], dst: list[dict], sessions: bool) -> list[dict]:
    """The cookies of `src` that `dst` lacks or holds with an earlier expiry, ready for Storage.setCookies. Add/extend
    only: never deletes. `sessions`: also session cookies whose value differs (they die with the receiving browser)."""
    have = {(c["name"], c["domain"], c["path"]): c for c in dst}
    fresh = []
    for c in src:
        old = have.get((c["name"], c["domain"], c["path"]))
        expires = c.get("expires", -1)
        if c.get("session") or expires <= 0:
            if sessions and (old is None or old.get("value") != c["value"]):
                fresh.append({k: c[k] for k in _COOKIE_KEYS if k in c})
            continue
        if old is None or (old.get("expires", -1) > 0 and expires > old["expires"]) or old.get("session"):
            fresh.append({k: c[k] for k in _COOKIE_KEYS if k in c} | {"expires": expires})
    return fresh


def _copy_cookies(src_port: int, dst_port: int, sessions: bool) -> int:
    from .cdp import CDP
    a = b = None
    try:
        a, b = CDP(src_port), CDP(dst_port)
        fresh = fresh_cookies(a.call("Storage.getCookies")["cookies"], b.call("Storage.getCookies")["cookies"], sessions)
        if fresh:
            b.call("Storage.setCookies", cookies=fresh)
        return len(fresh)
    finally:
        for x in (a, b):
            if x:
                x.close()


def home_copy(con, t) -> str | None:
    """The task's copy of its profile, the one with its accounts, in use or waiting (egress.activate). Never its undercover
    browser: a blank one, whose cookies never go to the profile nor come from it."""
    if t["shared"]:
        return None
    for name in (t["worker"], t["spare"]):
        r = con.execute("select proxy from identities where name=?", (name,)).fetchone() if name else None
        if name and not (r and r["proxy"]):
            return name
    return None


def _task_browsers(con, task_id: int):
    """(copy, profile) identity rows of a task that has a copy of its profile (home_copy), else None."""
    t = con.execute("select * from tasks where id=?", (task_id,)).fetchone()
    name = home_copy(con, t) if t else None
    if not name:
        return None
    if (con.execute("select proxy from identities where name=?", (t["identity"],)).fetchone() or {"proxy": ""})["proxy"]:
        return None   # a blank copy of a --proxy profile taken home (--egress home): nothing of it goes to the profile (#67)
    return (con.execute("select cdp_port, observed from identities where name=?", (name,)).fetchone(),
            con.execute("select cdp_port, observed, desired, used_at, name from identities where name=?", (t["identity"],)).fetchone())


def _asleep(row) -> bool:
    """Asleep, or on its way back (woken, its browser not up yet): not stopped by the user, so wait for it."""
    if not row or "desired" not in row.keys():
        return False
    return row["desired"] == "sleeping" or (row["desired"] == "running" and row["observed"] != "running")


def sync_cookies_back(con, task_id: int, ending: bool = False) -> str:
    """Copy into the profile the cookies its task copy has that the profile lacks or holds with an earlier expiry
    (e.g. a login done by hand during a hand-off). Cookies only, add/extend only: never deletes, so a parallel
    task or a logout in a copy cannot wipe the profile. Session cookies die with the copy's browser: not kept.
    Sites that keep the session in localStorage need a login on the profile itself. `ending`: called at the task's
    end, before its copy is released: the advice then never asks to run it again on a copy that is about to go."""
    pair = _task_browsers(con, task_id)
    if not pair:
        return "nothing to copy back (the task has no copy)"
    copy, profile = pair
    if not copy or copy["observed"] != "running":
        return "the task's copy no longer exists: nothing to copy back (log in on the profile itself)"
    if _asleep(profile):   # asleep or waking, not stopped by the user: a login made in the copy is not lost
        profile = awake(con, profile["name"], WAKE_SYNC_S)
    if not profile or profile["observed"] != "running":
        return ("profile stopped: the copy's cookies were not copied back and go with the task; log in on the profile itself"
                if ending else "profile stopped: start it (admin profile start), then run `admin task sync` again before the task ends")
    try:
        return f"{plural(_copy_cookies(copy['cdp_port'], profile['cdp_port'], sessions=False), 'cookie')} copied back to profile {profile['name']}"
    except OSError as exc:
        return f"copy back failed: {exc}"


# --- cookies renewed during a task (#145) ----------------------------------------------------------------
# A site renews its session cookies while it is used (a new `xs`, `fr`, `wd`...), in the task's copy. Written back only
# after a hand-off, they were lost with the copy and the profile kept the old values, which the site stopped accepting:
# the Facebook session of `content-management` died about every day (#145). A profile set to `write_back = always`
# (`admin profile write-back NAME always`) takes them at the end of every task, by the rules of merge_back.
WRITE_BACK = ("handoff", "always")
# Measured on Facebook 26/11 (task #1260): the page rewrites `wd` and `dpr` (window and pixel size of the copy's screen, not
# the profile's) at every load and `alsfid` lives a minute. Not a session: never carried back.
SCREEN_COOKIES = re.compile(r"^(?:wd|dpr|alsfid)$")
MIN_RENEWED_LIFE_S = 3600


def cookie_key(c: dict) -> str:
    return f"{c['domain']}|{c['path']}|{c['name']}"


def cookie_print(c: dict) -> list:
    """What identifies a cookie's state without keeping its value: a prefix of the value's hash and the expiry (seconds)."""
    return [hashlib.sha256(str(c.get("value", "")).encode()).hexdigest()[:16], int(c.get("expires", -1))]


def cookie_base(cookies: list[dict]) -> dict[str, list]:
    return {cookie_key(c): cookie_print(c) for c in cookies if not _is_session(c)}


def merge_back(base: dict, copy: list[dict], profile: list[dict], learned: dict[str, set[str]], now: float) -> tuple[list[dict], list[str]]:
    """The cookies a task's copy changed since `base` (its state at the copy's first command) that go into the profile,
    and what to say about them (names only, per site). Add/extend/renew only, never a deletion. Rules:
    - only persistent cookies that live over an hour (a session cookie dies with the copy), not the anti-bot ones
      (NOT_LOGIN) nor the screen-size ones (SCREEN_COOKIES);
    - only a site whose login cookie the copy still holds: a copy that landed on a login wall (logged out) writes nothing;
    - a cookie the copy did not touch since `base` is left alone;
    - the profile still holds the base value (or has no such cookie and never had one): the copy wins, even for a new
      value with the same expiry (a rotated `xs`); the profile changed meanwhile (a parallel task, a login on the profile
      itself): the later expiry wins, the Set-Cookie that came last having the later expiry; equal: the profile stays;
    - a cookie the profile dropped since `base` (a logout) is not brought back."""
    sites = {cookie_site(c) for c in copy if not _is_session(c) and c.get("expires", 0) > now
             and is_login_cookie(cookie_site(c), c["name"], learned)}
    have = {cookie_key(c): c for c in profile}
    out, said = [], {}
    for c in copy:
        if (_is_session(c) or c.get("expires", 0) - now < MIN_RENEWED_LIFE_S or NOT_LOGIN.match(c["name"])
                or SCREEN_COOKIES.match(c["name"]) or cookie_site(c) not in sites):
            continue
        k, fp = cookie_key(c), cookie_print(c)
        b = base.get(k)
        if b == fp:
            continue
        p = have.get(k)
        if p is None:
            if b is not None:
                continue
            what = "new"
        else:
            if not _is_session(p) and cookie_print(p) == fp:
                continue
            if _is_session(p) or (b is not None and cookie_print(p) == b) or c["expires"] > p.get("expires", -1):
                what = "value changed" if cookie_print(p)[0] != fp[0] else "extended"
            else:
                continue
        out.append({k2: c[k2] for k2 in _COOKIE_KEYS if k2 in c} | {"expires": c["expires"]})
        said.setdefault(cookie_site(c), []).append(f"{c['name']} {what}")
    return out, [f"{site}: {', '.join(sorted(v))}" for site, v in sorted(said.items())]


def write_back_mode(con, name: str) -> str:
    r = con.execute("select write_back from identities where name=? and parent is null", (name,)).fetchone()
    return (r["write_back"] if r and r["write_back"] in WRITE_BACK else "handoff")


def set_write_back(con, name: str, mode: str) -> str:
    if mode not in WRITE_BACK:
        raise Refused(f"write-back is one of: {', '.join(WRITE_BACK)}")
    _get(con, name)
    con.execute("update identities set write_back=? where name=? and parent is null", (mode, name))
    con.commit()
    return mode


def take_cookie_base(con, task_id: int, port: int) -> None:
    """At the first command on a task's copy of a profile: its persistent cookies' state, hashed (never a
    value). Once per task; a browser that does not answer leaves it for the next command."""
    if con.execute("select 1 from cookie_bases where task_id=?", (task_id,)).fetchone():
        return
    try:
        base = cookie_base(_site_cookies(port))
    except OSError:
        return
    con.execute("insert or ignore into cookie_bases (task_id, taken_at, data) values (?,?,?)", (task_id, time.time(), json.dumps(base)))
    con.commit()


def skipped_handoff(con, task_id: int) -> bool:
    """A login/2FA/captcha hand-off of this task was skipped (« Skip »): its copy's cookies never go back (#145)."""
    return any(IGNORED_RX.search(m) for (m,) in con.execute("select message from events where task_id=? and kind='status'", (task_id,)))


def sync_renewals(con, task_id: int, now: float | None = None) -> str | None:
    """At the end of a task on a copy of a profile set to `always`: the cookies the copy renewed go into the profile
    (merge_back). None when the profile is not set to `always` or the task has no copy. A copy that changed nothing
    never wakes a sleeping profile. Cookie names only in the message, never a value."""
    t = con.execute("select identity from tasks where id=?", (task_id,)).fetchone()
    if not t or write_back_mode(con, t["identity"]) != "always":
        return None
    pair = _task_browsers(con, task_id)
    if not pair:
        return None
    if skipped_handoff(con, task_id):
        return "renewed cookies not copied back: a login, 2FA or captcha hand-off was skipped"
    copy, profile = pair
    if not copy or copy["observed"] != "running":
        return "the task's copy no longer exists: no renewed cookie to copy back"
    row = con.execute("select data from cookie_bases where task_id=?", (task_id,)).fetchone()
    if not row:
        return "renewed cookies not copied back: the copy's first state was not recorded"
    base, now = json.loads(row["data"]), time.time() if now is None else now
    try:
        mine = _site_cookies(copy["cdp_port"])
        if all(base.get(cookie_key(c)) == cookie_print(c) for c in mine if not _is_session(c)):
            return "no cookie renewed in the copy"
        if _asleep(profile):
            profile = awake(con, profile["name"], WAKE_SYNC_S)
        if not profile or profile["observed"] != "running":
            return "profile stopped: the cookies renewed in the copy were not copied back (log in on the profile itself)"
        write, said = merge_back(base, mine, _site_cookies(profile["cdp_port"]), learned_login_cookies(), now)
        if write:
            _set_cookies(profile["cdp_port"], write)
    except OSError as exc:
        return f"renewed cookies not copied back: {exc}"
    return (f"{plural(len(write), 'renewed cookie')} copied back to profile {profile['name']} ({'; '.join(said)})" if write
            else f"cookies changed in the copy, none taken: the profile {profile['name']} holds newer ones or the copy is logged out")


def sync_renewed_sessions(con, task_id: int) -> str | None:
    """At the end of a task, for a profile NOT set to `always`: the session cookies the copy holds with a LATER expiry
    than the profile's, on sites the profile is logged into, go back before the copy dies (#16: TikTok renewed its
    session while a profile edit was confirmed in the copy; the copy died with the new session, the profile kept the
    revoked one and fell onto the login page). No hand-off needed, no value in the message. Nothing after a skipped
    hand-off (tasks 75 and 76); a profile set to `always` goes through sync_renewals instead."""
    t = con.execute("select identity from tasks where id=?", (task_id,)).fetchone()
    if not t or write_back_mode(con, t["identity"]) == "always":
        return None
    pair = _task_browsers(con, task_id)
    if not pair:
        return None
    if skipped_handoff(con, task_id):
        return "renewed sessions not copied back: a login, 2FA or captcha hand-off was skipped"
    copy, profile = pair
    if not copy or copy["observed"] != "running":
        return "the task's copy no longer exists: no renewed session to copy back"
    now, learned = time.time(), learned_login_cookies()
    try:
        mine = _site_cookies(copy["cdp_port"])
        if _asleep(profile):   # its browser is off (it sleeps between two tasks): woken only for a session the copy renewed
            row = con.execute("select data from cookie_bases where task_id=?", (task_id,)).fetchone()
            base = json.loads(row["data"]) if row else {}
            held = {cookie_site(c) for c in mine if not _is_session(c) and is_login_cookie(cookie_site(c), c["name"], learned)}
            if not any(cookie_site(c) in held and base.get(cookie_key(c)) != cookie_print(c) and not NOT_LOGIN.match(c["name"])
                       and not SCREEN_COOKIES.match(c["name"]) for c in mine if not _is_session(c)):
                return None
            profile = awake(con, profile["name"], WAKE_SYNC_S)
        if not profile or profile["observed"] != "running":
            return "profile stopped: the renewed sessions were not copied back (log in on the profile itself)"
        theirs = _site_cookies(profile["cdp_port"])
    except OSError as exc:
        return f"renewed sessions not copied back: {exc}"

    def login_sites(jar):
        return {cookie_site(c) for c in jar if not _is_session(c) and c.get("expires", 0) > now
                and is_login_cookie(cookie_site(c), c["name"], learned)}

    sites = login_sites(theirs) & login_sites(mine)   # logged in on both sides: a copy on a login wall writes nothing
    have = {cookie_key(c): c for c in theirs}
    out, said = [], {}
    for c in mine:
        if (_is_session(c) or c.get("expires", 0) - now < MIN_RENEWED_LIFE_S or NOT_LOGIN.match(c["name"])
                or SCREEN_COOKIES.match(c["name"]) or cookie_site(c) not in sites):
            continue
        p = have.get(cookie_key(c))
        if p is None or (not _is_session(p) and c["expires"] <= p.get("expires", -1)):
            continue   # the profile dropped it, or already holds a later expiry: the copy's is older
        out.append({k: c[k] for k in _COOKIE_KEYS if k in c} | {"expires": c["expires"]})
        said.setdefault(cookie_site(c), []).append(f"{c['name']} renewed")
    if not out:
        return None
    try:
        _set_cookies(profile["cdp_port"], out)
    except OSError as exc:
        return f"renewed sessions not copied back: {exc}"
    said_lines = [f"{site}: " + ", ".join(sorted(v)) for site, v in sorted(said.items())]
    return (f"{plural(len(out), 'renewed session cookie')} copied back to profile {profile['name']} "
            f"({'; '.join(said_lines)})")


def is_running(con, name: str) -> bool:
    return bool(con.execute("select 1 from identities where name=? and desired='running' and observed='running'", (name,)).fetchone())


def sync_cookies_forward(con, task_id: int) -> str | None:
    """The other way: a login the human did on the PROFILE (its Neko link, as the hand-off asks) after the task's copy
    was made reaches the copy, session cookies included. Add/extend only. None when there is nothing to do."""
    pair = _task_browsers(con, task_id)
    woke = False
    if pair and pair[0] and _asleep(pair[1]):
        # asleep: woken only when it was used (its screen open, a command on it) after the task's last hand-off AND after
        # the last pull of its cookies into this copy, i.e. a login may have been made there since; else nothing new can
        # be in it and the command does not wait for a start. The wake for a pull bumps used_at itself: the pull's event,
        # written after it, is what the next command compares with (every command used to wake it again)
        since = con.execute("select max(ts) from events where task_id=? and ((kind='status' and (message like 'login%' "
                            "or message like '2fa%' or message like 'captcha%')) or (kind='sync' and (message like ? or message like ?)))",
                            (task_id, f"%{PULLED}%", f"%{PULLED_FR}%")).fetchone()[0] or 0
        if (pair[1]["used_at"] or 0) <= since:
            return None
        pair, woke = (pair[0], awake(con, pair[1]["name"], WAKE_SYNC_S)), True
    if not pair or not pair[0] or not pair[1] or pair[1]["observed"] != "running":
        return None
    copy, profile = pair
    try:
        n = _copy_cookies(profile["cdp_port"], copy["cdp_port"], sessions=True)
    except OSError as exc:
        return f"profile cookies not pulled: {exc}"
    # said even for 0 when it was woken for it: the event dates this pull (see above)
    return f"{plural(n, 'cookie')} from profile {profile['name']} {PULLED}" if n or woke else None


PULLED = "pulled into the copy"
PULLED_FR = "repris dans la copie"   # the same event in a row written before the English wording


TABS_DIR = DATA / "tabs"   # per worker, the tabs our agents opened: {target id: task id} (bin/browser-attach)


def live_tasks_on(con, task_id: int) -> list[int]:
    """The OTHER tasks still running or waiting on the browser this task uses (only a --shared profile browser is
    shared): their pages, a hand-off waiting for the human among them, must stay open."""
    t = con.execute("select * from tasks where id=?", (task_id,)).fetchone()
    if not t or not t["shared"]:
        return []
    marks = ",".join("?" * len(ACTIVE))
    return [r[0] for r in con.execute(f"select id from tasks where shared=1 and identity=? and id!=? and status in ({marks})",
                                      (t["identity"], task_id, *ACTIVE))]


def close_task_tabs(con, task_id: int) -> int:
    """At a task's end, close the pages its agents left on a browser that outlives it (a --shared task on its profile's
    browser: a hand-off page, a killed run). A task's own copy needs nothing: the whole browser goes. Only tabs
    recorded for this task; never the browser's last tab (Chrome would quit with it)."""
    import fcntl
    import urllib.request
    t = con.execute("select * from tasks where id=?", (task_id,)).fetchone()
    if not t or not t["shared"]:
        return 0
    ident = con.execute("select cdp_port, observed from identities where name=?", (t["identity"],)).fetchone()
    if not ident or ident["observed"] != "running":
        return 0
    base, closed = f"http://127.0.0.1:{ident['cdp_port']}", 0
    TABS_DIR.mkdir(parents=True, exist_ok=True)
    with open(TABS_DIR / ".lock", "w") as lock:   # the same lock as bin/browser-attach
        fcntl.flock(lock, fcntl.LOCK_EX)
        path = TABS_DIR / f"{t['identity']}.json"
        try:
            owned = json.loads(path.read_text())
            pages = {p["id"] for p in json.load(urllib.request.urlopen(f"{base}/json", timeout=5)) if p.get("type") == "page"}
        except (OSError, ValueError):
            return 0
        if not isinstance(owned, dict):
            return 0
        for tid in [k for k, v in owned.items() if v == task_id]:
            if tid in pages and len(pages) > 1:
                try:
                    urllib.request.urlopen(f"{base}/json/close/{tid}", timeout=5).read()
                    pages.discard(tid)
                    closed += 1
                except OSError:
                    continue
            if tid not in pages:
                del owned[tid]
        path.write_text(json.dumps(owned))
    return closed


def release_worker(con, task_id: int) -> None:
    """The task is over: schedule its copies for deletion (folders included). Profiles are never touched."""
    from .lanes import names_of   # its parallel lanes on the proxy (an older version's) go with it
    t = con.execute("select worker, spare from tasks where id=?", (task_id,)).fetchone()
    for worker in (t["worker"], t["spare"]) if t else ():
        for name in (worker, *names_of(con, worker)) if worker else ():
            con.execute("update identities set desired='deleted', purge=1 where parent is not null and name=?", (name,))
    con.commit()


def wait_ready(port: int, timeout: float = 90) -> bool:
    """True once the browser answers CDP (its forwarder accepts TCP earlier, before Chromium is up). Polled finely: a
    fresh worker answers in about 1.5 s, and every poll interval of slack is paid by the task's first step."""
    import urllib.request
    end = time.time() + timeout
    while time.time() < end:
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/json/version", timeout=3).read()
            return True
        except OSError:
            time.sleep(0.2)
    return False


# --- sleep when idle (orphans.sleep_idle), wake on demand ----------------------------------------
# A profile nobody uses goes to sleep (desired='sleeping': its container stops, its folder keeps every login). Any use
# of its own browser wakes it: a command on a --shared task, a sync of logins with a task's copy, its screen opened
# from the back-office or the phone (« Ouvrir » goes through /reveil, which starts it and waits). A profile the user
# stopped (desired='stopped') is never woken by any of these.
WAKE_SYNC_S = 45   # s a login sync waits for a sleeping profile: set_status may run in the reconciler's own loop


def wake(con, name: str) -> bool:
    """A use of the profile's own browser: its last use is now, and a sleeping profile is asked to run again (the
    reconciler starts it). True when it was asleep. A stopped or deleted profile stays as it is."""
    asleep = bool(con.execute("select 1 from identities where name=? and parent is null and desired='sleeping'",
                              (name,)).fetchone())
    con.execute("update identities set used_at=?, desired=iif(desired='sleeping', 'running', desired) "
                "where name=? and parent is null and desired in ('running', 'sleeping')", (time.time(), name))
    con.commit()
    return asleep


def awake(con, name: str, timeout: float = 90):
    """wake(), then wait for its browser: the identity row once its CDP answers (or as it is after `timeout`)."""
    from . import reconciler
    wake(con, name)
    row = _get(con, name)
    if row["desired"] == "running" and row["observed"] != "running":
        reconciler.reconcile_once()
        row = _get(con, name)
        wait_ready(row["cdp_port"], timeout)
    return _get(con, name)


def _get(con, name: str):
    r = con.execute("select * from identities where name=?", (name,)).fetchone()
    if not r:
        raise Refused(f"unknown profile: {name}")
    return r


def start_profile(con, name: str) -> None:
    """Start a stopped profile, or wake a sleeping one (« Ouvrir » on a sleeping profile, the wake page /reveil)."""
    if _get(con, name)["desired"] == "deleted":
        raise Refused(f"profile “{name}” is being deleted")
    con.execute("update identities set desired='running', message='', used_at=? where name=?", (time.time(), name))
    con.commit()


def _busy_profile(active: int) -> str:
    return (f"{active} task is running on this profile: finish or cancel it first" if active == 1
            else f"{active} tasks are running on this profile: finish or cancel them first")


def stop_profile(con, name: str) -> dict:
    """Ask for the profile's stop. Its logins that only a session cookie holds are put on disk first (keep_session_logins:
    the reconciler does it every minute, this is the last look before the browser goes). Returns {"kept": sites, "error":
    why it could not tell}: a browser that does not answer never holds the stop back."""
    p = _get(con, name)
    active = con.execute(f"select count(*) from tasks where identity=? and status in ({','.join('?' * len(ACTIVE))})",
                         (name, *ACTIVE)).fetchone()[0]
    if active:
        raise Refused(_busy_profile(active))
    out = {"kept": [], "error": None}
    if p["observed"] == "running" and not p["parent"]:
        try:
            out["kept"] = keep_session_logins(p["cdp_port"])
        except Exception as exc:
            out["error"] = f"{type(exc).__name__}: {exc}"[:160]
    con.execute("update identities set desired='stopped' where name=?", (name,))
    con.commit()
    return out


def rename_profile(con, name: str, new: str) -> None:
    """Only the wish: the reconciler moves the folder and every reference (a stopped profile has no container to break)."""
    new = (new or "").strip().lower()
    p = _get(con, name)
    if p["parent"] or name == EPHEMERAL:
        raise Refused(f"unknown profile: {name}")
    if is_builtin(con, name):
        raise Refused("this agent comes with Browsie and keeps its name: create another one to choose the name")
    if not NAME_RX.match(new):
        raise Refused("invalid name: lowercase letters, digits and hyphens (1 to 32 characters)")
    if new == name:
        raise Refused("that is already its name")
    if con.execute("select 1 from identities where name=?", (new,)).fetchone():
        raise Refused(f"profile “{new}” already exists")
    if p["desired"] != "stopped" or p["observed"] != "stopped":
        raise Refused("stop the profile before renaming it (its browser is using its folder)")
    busy = con.execute(f"select count(*) from tasks where identity=? and status in ({','.join('?' * len(ACTIVE))})",
                       (name, *ACTIVE)).fetchone()[0]
    if busy or con.execute("select 1 from identities where parent=?", (name,)).fetchone():
        raise Refused("tasks are still using this profile: finish or cancel them first")
    con.execute("update identities set rename_to=? where name=?", (new, name))
    con.commit()


def delete_profile(con, name: str, purge: bool = True) -> None:
    """Deleting a profile erases its folder (its logins) too: a folder left behind is an orphan the doctor flags."""
    _get(con, name)
    if is_builtin(con, name):
        raise Refused("this browser comes with Browsie and cannot be deleted: tasks that need no account run on it")
    active = con.execute(f"select count(*) from tasks where identity=? and status in ({','.join('?' * len(ACTIVE))})",
                         (name, *ACTIVE)).fetchone()[0]
    if active:
        raise Refused(_busy_profile(active))
    con.execute("update identities set desired='deleted', purge=? where name=?", (1 if purge else 0, name))
    con.commit()
