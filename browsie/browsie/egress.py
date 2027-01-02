"""Which way a page leaves: "home" (this PC's IP, on a copy of the profile with its accounts) or "proxy", called Undercover
in the app (a residential proxy, on a BLANK browser: nothing of the identity in it). Decided page by page, by a fixed
rule, no model: a task has up to two browsers, one per side, the second made only when a page needs it. `tasks.worker` is
the one in use, `tasks.spare` the other, `tasks.egress_used` the side of the one in use (activate).

The user's choice (`tasks.egress`; the most precise wins: the task, else its profile, else Settings: default_wish):
  home    « Never »: this PC's IP only.
  backup  « If blocked »: this PC's IP; a public page the site refuses there is read again undercover.
  auto    « Auto »: the rule below.
  proxy   « Always »: undercover only, never this PC's IP: no proxy, a failing one or a spent budget stops the task.
The rule of « Auto », for the pages of one site in one command (decide):
  1. an action (--keep, --mode act) or a goal about the profile's own account there (ACCOUNT_GOAL): home;
  2. a site that asks to log in on a blank browser (`login_sites`, learned once for every instance): home;
  3. a site that refuses one side (`exit_rep`, learned page by page; a pause after a block): the other one;
  4. a site the profile has an account on: home, except BATCH public pages or more at once, or `--public`: undercover,
     where the first page is read alone (a scout) before the others go in parallel;
  5. any other site: undercover.
What a page answers moves its site to the other side once per task (`tasks.site_sides`): a login page undercover goes home; a
public page refused on one side is tried on the other; refused on both, the task stops for the human.
The month's budget (PROXY_BUDGET_GB) spent, or the provider refusing the account: auto and backup read at home.
Whatever the choice: the cookies of a profile never reach the proxy, and nothing done in an account changes side.
A `--proxy` profile (`admin profile add NAME --proxy residential`) is on the proxy whatever the rule would say (an
account goal, a login site, PROXY_AUTO=0, --shared): its record says so. Only `--egress home` on a task takes a copy of
it out, as a BLANK browser on this PC's IP (the identity's cookies never cross to an IP its profile never shows).
What is written on a task is then checked against what really happens: the worker's own way out (`check_worker`) and
the exit IP its browser is measured with (`note_measured`, from bin/browser-attach).
"""
import json
import os
import re
import sqlite3
import time

from . import db
from .runtime import load_env
from .service import Refused, has_site, site_of

NO_PROXY = ("a proxy was asked for but none is configured (PROXY_* missing from this instance's .env): the task does not run "
            "on this PC's IP")

NO_PROXY_PROFILE = ("profile \"{name}\" always goes out through the residential proxy (--proxy profile) but no proxy is "
                    "configured (PROXY_* missing from this instance's .env): the task does not run on this PC's IP; "
                    "to run it from here, choose \"My connection\" (--egress home) on the task")

CHOICES = ("auto", "home", "backup", "proxy")   # as stored on a task, a schedule and a profile
NAMES = {"home": "Never", "backup": "If blocked", "auto": "Auto", "proxy": "Always"}   # as the app shows them
ALIASES = {"never": "home", "if-blocked": "backup", "if blocked": "backup", "always": "proxy"}   # also typed or sent this way
SETTING = "UNDERCOVER"   # the choice for the whole app (Settings, .env): never | if-blocked | auto | always
BATCH = 5   # public pages of one site asked at once from which a site the profile has an account on is read undercover
SCOUTED = "Scout: "   # the timeline note of a site of the profile's accounts read fine on the blank proxied browser

# A goal about the profile's own account (its ads, messages, orders) or an action in its name (post, publish, send,
# reply, contact), not a search anyone could read: it stays home.
# Replayed 2026-10-17 on the 13 tasks a profile account would have sent home: it keeps #128, #149, #150 (« l'annonce
# de mon compte leboncoin », « de mon leboncoin ») and the login checks (#147 « Vinted connecté ? »), and lets the
# searches (#35, #36, #73, #157, #215) scout the proxy.
ACCOUNT_GOAL = re.compile(r"\b(?:mon|ma|mes)\s+(?:propre\s+)?(?:compte|profil|annonces?|messages?|messagerie|"
                          r"conversations?|favoris|commandes?|achats?|ventes?|alertes?|abonnements?|panier|"
                          r"leboncoin|vinted|facebook|linkedin|reddit|twitter|x)\b"
                          r"|\bconnect[ée]e?s?\s*\?|\b(?:est|suis|es|bien|toujours|reste)\s+connect[ée]"
                          r"|(?<!\bun )(?<!\ble )(?<!\bdu )(?<!\bau )\bposte\b(?!\s+(?:fixe|de travail|informatique|gamer))"
                          r"|\b(?:poste[rz]|publie[rz]?|republie[rz]?|envoie[rz]?(?!-)|envoyer|commente[rz]?|"
                          r"réponds(?!\s+en\b)|répondre|contacte[rz]?)\b"
                          # the same in English: only first-person account phrases and login checks (a bare "post" or "send" is too common)
                          r"|\bmy\s+(?:own\s+)?(?:account|profile|ads?|listings?|messages?|inbox|conversations?|favou?rites?|orders?|"
                          r"purchases?|sales?|alerts?|subscriptions?|cart|basket|leboncoin|vinted|facebook|linkedin|reddit|twitter|x)\b"
                          r"|\b(?:am|are|is|still|remain)\s+(?:(?:i|you|we|it|he|she|they)\s+)?(?:still\s+)?logged[ -]?in\b|\blogged[ -]?in\s*\?", re.I)
PENDING = "attente"   # egress_used while a task has run only commands without a URL (admin exec, image): decided at its first URL

# What Chrome, the relay or the provider say when the proxy itself fails (task 113: net::ERR_PROXY_AUTH_UNSUPPORTED on
# every page). A page refused by a site is not this: that is a captcha or a block, handled by browser-attach (IP swap).
PROXY_ERROR = re.compile(r"(net::ERR_(?:PROXY|TUNNEL|SOCKS)[A-Z_]*|\b407\b[^,;)]*|Proxy Authentication Required"
                         r"|USER_RATE_LIMIT_EXCEEDED|NOT_ENOUGH_TRAFFIC|PROXY_[A-Z_]+_REFUSED|proxy (?:refus|indisponible|refused|unavailable)[^,;)]*)", re.I)


def proxy_error(text: str | None) -> str:
    """The proxy failure named in an error text ("" when it is not one)."""
    m = PROXY_ERROR.search(text or "")
    return m.group(1).strip() if m else ""


def site_side(what: str) -> bool:
    """A tunnel failure: the proxy could not reach the site (a dead or unknown host gives it too, checked 2026-10-10 on a
    .invalid address). The task still goes home for that page, but the provider is not marked failing for every task."""
    return "TUNNEL" in (what or "").upper()


def note_proxy_failure(what: str) -> None:
    """A page failed on the proxy itself: the next auto decisions (any task, PROBE_TTL) stay home without probing."""
    from .runtime import DATA
    try:
        DATA.mkdir(parents=True, exist_ok=True)
        (DATA / "proxy-probe.json").write_text(json.dumps({"at": time.time(), "refused": what}))
    except OSError:
        pass


def proxy_configured() -> bool:
    """PROXY_CONFIGURED=1: the back-office container, which gets that flag from compose.yaml but never the credentials."""
    load_env()
    return os.environ.get("PROXY_CONFIGURED") == "1" or all(os.environ.get(k) for k in ("PROXY_HOST", "PROXY_USER", "PROXY_PASS"))


PROBE_TTL = 300   # seconds a provider answer is trusted (one probe per task start at most every 5 min)


def _ask_provider() -> tuple[int, str]:
    """A CONNECT closed on the status line, so no billed byte, with the login, the country and a port the browsers really
    use: a country without an address or a plan without fixed ports shows here too. (code, the provider's words);
    (0, "") = no answer, or not one of a proxy."""
    import base64
    import socket
    from .runtime import proxy_port
    user = os.environ["PROXY_USER"] + os.environ.get("PROXY_PARAMS", "")
    auth = base64.b64encode(f"{user}:{os.environ['PROXY_PASS']}".encode()).decode()
    try:
        with socket.create_connection((os.environ["PROXY_HOST"], proxy_port(int(os.environ.get("CDP_BASE") or 9301))), timeout=8) as s:
            s.sendall(f"CONNECT example.com:443 HTTP/1.1\r\nHost: example.com:443\r\nProxy-Authorization: Basic {auth}\r\n\r\n".encode())
            line = s.recv(256).split(b"\r\n")[0].decode(errors="replace")
    except (OSError, UnicodeError):   # UnicodeError: a host name no address can have
        return 0, ""
    m = re.match(r"HTTP/1\.\d (\d{3})\s*(.*)", line)
    return (int(m.group(1)), m.group(2).strip()) if m else (0, "")


def _said(code: int, words: str, now: float) -> dict:
    """What is kept of an answer. `refused`: the account itself (407), tasks stay home. `odd`: any other no, for the page
    only (a country without an address fails page by page, and each goes home then). `silent`: no verdict, `at` 0 so that
    provider_refuses never takes it for one."""
    if not code:
        return {"at": 0, "refused": "", "silent": True, "asked": now}
    if code == 407:
        return {"at": now, "refused": words or "407"}
    return {"at": now, "refused": ""} | ({} if 200 <= code < 300 else {"odd": f"{code} {words}".strip()})


def _keep_probe(said: dict) -> None:
    from .runtime import DATA
    try:
        DATA.mkdir(parents=True, exist_ok=True)
        (DATA / "proxy-probe.json").write_text(json.dumps(said))
    except OSError:
        pass


def provider_refuses() -> str:
    """The provider's refusal ("" when it lets us in or cannot be reached). A refused account (407: used-up traffic, rate
    limit, wrong password) would only break the task (Chrome shows ERR_PROXY_AUTH_UNSUPPORTED). Cached in DATA for
    PROBE_TTL, shared by every call."""
    from .runtime import DATA
    try:
        c = json.loads((DATA / "proxy-probe.json").read_text())
        if time.time() - c["at"] < PROBE_TTL:
            return c["refused"]
    except (OSError, ValueError, KeyError):
        pass
    said = _said(*_ask_provider(), time.time())
    if not said.get("silent"):   # unreachable: not a verdict, the relay fails closed anyway
        _keep_probe(said)
    return said["refused"]


# ---- what the page « Undercover » says of the provider ------------------------------------------
CHECK_FLAG = "proxy.check"   # in DATA: the login was just saved, or the person asks again; the host looks on its next pass
RECHECK_S = 600              # a refusal is asked again this often: a top-up is seen without anyone coming back here
# The provider's words (docs.dataimpulse.com/errors, and the ones met) -> ours, and what puts it right
SAYS = (("NO_USER", "Login or password not recognized", "login"), ("USER_BLOCKED", "Blocked by your provider", "provider"),
        ("TRAFFIC_EXHAUSTED", "No gigabytes left", "topup"), ("NOT_ENOUGH_TRAFFIC", "No gigabytes left", "topup"),
        ("USER_RATE_LIMIT_EXCEEDED", "The limit set at your provider is reached", "provider"),
        ("PORT_NOT_ALLOWED", "This plan does not fit Browsie", "provider"), ("NO_RAY", "No address in this country right now", "country"),
        ("ERR_PROXY_CONNECTION", "Your provider does not answer", "wait"))


def ask_check(data) -> None:
    (data / CHECK_FLAG).touch()


def check_provider(data, now: float | None = None) -> bool:
    """The host's step, each pass: ask the provider when somebody waits for the answer, or when it refused a while ago."""
    now, flag, probe = now or time.time(), data / CHECK_FLAG, data / "proxy-probe.json"
    try:
        last = json.loads(probe.read_text())
    except (OSError, ValueError):
        last = {}
    asked, bad = flag.exists(), last.get("refused") or last.get("silent") or last.get("odd")
    if bad and not asked:
        load_env()
        choice = os.environ.get(SETTING) or ""
        bad = ALIASES.get(choice, choice) != "home"   # Never: nothing is asked of it by itself
    if not asked and not (bad and now - (last.get("asked") or last.get("at") or 0) >= RECHECK_S):
        return False
    if not proxy_configured():
        probe.unlink(missing_ok=True)
    else:
        _keep_probe(_said(*_ask_provider(), now))
    flag.unlink(missing_ok=True)
    return True


def provider_state(data) -> dict:
    """For the page: {"checking", "ok": True | False | None (never asked), "text", "fix": login | country | topup | provider | wait}."""
    try:
        c = json.loads((data / "proxy-probe.json").read_text())
    except (OSError, ValueError):
        c = {}
    out = {"checking": (data / CHECK_FLAG).exists(), "ok": None, "text": "", "fix": ""}
    if not c:
        return out
    if c.get("silent"):
        return {**out, "ok": False, "text": "Your provider does not answer", "fix": "wait"}
    no = c.get("refused") or c.get("odd")
    if not no:
        return {**out, "ok": True, "text": "Connected"}
    text, fix = next(((t, f) for word, t, f in SAYS if word in no), ("Refused by your provider", "provider") if c.get("refused") else ("Your provider answers with an error", "wait"))
    return {**out, "ok": False, "text": text, "fix": fix}


def login_sites() -> set[str]:
    sh = db.shared()   # writable: creates the table on a shared DB made by an older version
    try:
        return {r["domain"] for r in sh.execute("select domain from login_sites")}
    finally:
        sh.close()


REFUSAL_WINDOW = 10   # how many pages of one site on one exit decide what that exit is good for on that site


def note_exit(domain: str, side: str, ok: bool = False, refused: bool = False) -> None:
    """What one site answered on one way out (bin/browser-attach calls it for every page it reads): a page that came
    back with text is `ok`, a captcha, a block page or an Akamai « Access Denied » is a refusal. A page that shows a
    challenge and still has text counts as a refusal. Shared by every instance, so the harness stops guessing which
    exit a site likes."""
    if not domain or side not in ("home", "proxy"):
        return
    sh = db.shared()
    try:
        now = time.time()
        sh.execute("insert or ignore into exit_rep (domain, side, ok, refused, last_refused, last_ok) values (?, ?, 0, 0, 0, 0)",
                   (domain, side))
        if refused:   # a challenge page that shows text is still a refusal: a captcha says nothing good about this IP
            sh.execute("update exit_rep set refused = refused + 1, last_refused = ? where domain = ? and side = ?",
                       (now, domain, side))
        else:
            sh.execute("update exit_rep set ok = ok + 1, last_ok = ? where domain = ? and side = ?", (now, domain, side))
        sh.commit()
    finally:
        sh.close()


def exit_rep(domain: str) -> dict:
    """{"home": {ok, refused, refused_recent}, "proxy": {…}}: `refused_recent` is true when at least half of the last
    REFUSAL_WINDOW pages of this site on that exit were refused, and the last refusal is less than a day old."""
    sh = db.shared(readonly=True)
    try:
        out, now = {}, time.time()
        for side in ("home", "proxy"):
            r = sh.execute("select ok, refused, last_refused, last_ok from exit_rep where domain=? and side=?",
                           (domain, side)).fetchone()
            out[side] = {"ok": (r[0] if r else 0), "refused": (r[1] if r else 0),
                        "refused_recent": bool(r and r[1] >= REFUSAL_WINDOW // 2 and now - r[2] < 86400)}
        return out
    except sqlite3.Error:
        return {"home": {"ok": 0, "refused": 0, "refused_recent": False},
               "proxy": {"ok": 0, "refused": 0, "refused_recent": False}}
    finally:
        sh.close()


def proxy_bytes(days: int = 31) -> int:
    """Billed bytes through the residential proxy over the last `days` days (the relays' own counters, read by the
    reconciler into the shared DB)."""
    try:
        sh = db.shared(readonly=True)
        try:
            since = time.strftime("%Y-%m-%d", time.localtime(time.time() - days * 86400))
            return sum(r[0] for r in sh.execute("select bytes from proxy_usage_day where day >= ?", (since,)))
        finally:
            sh.close()
    except sqlite3.Error:
        return 0


def proxy_budget_left() -> float | None:
    """GB still allowed this month (PROXY_BUDGET_GB in .env), None when no budget is set."""
    load_env()
    try:
        cap = float(os.environ.get("PROXY_BUDGET_GB", "") or 0)
    except ValueError:
        return None
    return None if cap <= 0 else cap - proxy_bytes(31) / 1e9


def learn_login(url: str, why: str) -> None:
    """A page of this site asked to log in on a blank browser: its content needs an account, read it at home from now on.
    A page that belongs to no site (data:, about:...) teaches none (#75)."""
    if not has_site(url):
        return
    sh = db.shared()
    try:
        sh.execute("insert or replace into login_sites (domain, seen_at, why) values (?,?,?)", (site_of(url), time.time(), why))
        sh.commit()
    finally:
        sh.close()


def forget_login(site: str) -> bool:
    sh = db.shared()
    try:
        n = sh.execute("delete from login_sites where domain=?", (site_of(site if "//" in site else "https://" + site),)).rowcount
        sh.commit()
        return bool(n)
    finally:
        sh.close()


def task_sites(task, urls: list[str] | None = None) -> list[str]:
    """The sites a task is known to touch: those saved on it (--sites), the domains written in its goal («  sur
    x.com »), and those of the URLs of the call. The one place the launcher (one task per site at a time) and the
    egress rule read them from."""
    from .autopilot import sites_in_goal
    sites = json.loads(task["sites"] or "[]")
    for s in sites_in_goal(task["goal"] if "goal" in task.keys() else ""):
        if s not in sites:
            sites.append(s)
    for u in urls or []:
        if not u.startswith(("http://", "https://")):   # data: and about: pages are no site
            continue
        s = site_of(u)
        if s and s not in sites:
            sites.append(s)
    return sites


TERMINAL_SITES = "jev-terminal-sites.json"   # in a task copy's profile folder: what its terminal may reach (#2)


def limited_sites(task) -> list[str] | None:
    """« Sites précis » or « recherche libre », the user's choice when he writes the task (issues #1, #2): a task given
    sites (« Sites autorisés », --sites) reaches those only, with the domains its goal names; a task given none
    searches freely (None). A launched run never widens it (cli.agent_sites), only a human follow-up does."""
    if not json.loads(task["sites"] or "[]"):
        return None
    return task_sites(task)


def profile_accounts(con, name: str) -> set[str]:
    r = con.execute("select accounts, sites from identities where name=?", (name,)).fetchone()
    if not r:
        return set()
    return set(json.loads(r["accounts"] or "[]")) | set(json.loads(r["sites"] or "[]"))


def check_wish(value: str | None) -> str:
    """A choice as stored (CHOICES), from its stored or its shown name; "" stays "" (not chosen here). Refused otherwise."""
    v = (value or "").strip().lower()
    v = ALIASES.get(v, v)
    if v and v not in CHOICES:
        raise Refused(f"unknown internet exit: {value!r} (never, if-blocked, auto or always)")
    return v


def app_wish(con) -> str:
    """The choice made in Settings. The host reads its .env; the back-office container has no .env and reads what the
    reconciler says is set (meta `settings`: never a secret, this one is not). Unreadable or absent: auto."""
    load_env()
    raw = os.environ.get(SETTING) or ((((db.get_meta(con).get("settings") or {}).get("value") or {}).get(SETTING) or {}).get("hint"))
    try:
        return check_wish(raw) or "auto"
    except Refused:
        return "auto"


def default_wish(con, identity: str) -> str:
    """What a task gets when nobody chose on it: its profile's choice, else the one of Settings. A --proxy profile follows
    neither: only a choice made on the task itself takes it to this PC's IP."""
    if profile_proxy(con, identity):
        return "auto"
    r = con.execute("select egress from identities where name=?", (identity,)).fetchone()
    return (r["egress"] if r else "") or app_wish(con)


def set_profile_wish(con, name: str, value: str | None) -> str:
    """A profile's own choice ("" = follow Settings). « Always » is refused on a profile that has accounts: undercover is a
    blank browser, so its accounts would never be used."""
    wish = check_wish(value)
    r = con.execute("select parent from identities where name=? and desired != 'deleted'", (name,)).fetchone()
    if not r or r["parent"]:
        raise Refused(f"unknown profile: {name!r}")
    if wish and profile_proxy(con, name):
        raise Refused(f"{name} was created on the proxy (--proxy profile): it always goes out through it")
    if wish == "proxy" and (sites := profile_accounts(con, name)):
        raise Refused(f"“Always” is not possible for {name}: it has accounts ({', '.join(sorted(sites))}), and undercover never uses "
                      "an account. Choose Auto, or Always on a task")
    con.execute("update identities set egress=? where name=?", (wish, name))
    con.commit()
    return wish


def profile_proxy(con, name: str) -> bool:
    """A --proxy profile (`admin profile add NAME --proxy residential`): its own browser leaves through the proxy, and so
    does every copy a task makes of it, unless the user takes that copy out with `--egress home` (#67)."""
    r = con.execute("select proxy from identities where name=?", (name,)).fetchone()
    return bool(r and r["proxy"])


def _blank_by_design(con, name: str) -> bool:
    """« Éphémère » (no identity to act as) or a --proxy profile (never this PC's IP): an action stays on its way."""
    from .service import EPHEMERAL
    return name == EPHEMERAL or profile_proxy(con, name)


def _budget_spent() -> bool:
    left = proxy_budget_left()
    return left is not None and left <= 0


BUDGET = "the month's proxy budget (PROXY_BUDGET_GB) is spent"


def _proxy_off() -> str:
    """Why nothing may use the proxy now ("" when it may): the month's limit, or the provider refusing the account."""
    if _budget_spent():
        return f"{BUDGET}: pages are read through this PC's IP"
    refused = provider_refuses()
    return f"proxy refused by the provider ({refused}: credit used up or account limit at the proxy provider), reading on this PC's IP" if refused else ""


def _paused(site: str) -> bool:
    """This PC's IP is paused on this site after a block (service.start_cooldown)."""
    from .service import cooldown_left
    return cooldown_left(None, f"https://{site}/")[0] > 0


def sides(task) -> dict:
    """{site: {"side": home|proxy, "why": act|login|refused|human, "needs"}}: the sites this task already settled on a side."""
    try:
        got = json.loads(task["site_sides"] or "{}")
    except (KeyError, IndexError, ValueError):
        return {}
    return got if isinstance(got, dict) else {}


def pin(con, task_id: int, sites, side: str, why: str, needs: str = "") -> None:
    """These sites stay on this side for the rest of the task."""
    got = sides(con.execute("select site_sides from tasks where id=?", (task_id,)).fetchone())
    for site in sites:
        got[site] = {"side": side, "why": why, **({"needs": needs} if needs else {})}
    con.execute("update tasks set site_sides=? where id=?", (json.dumps(got), task_id))
    con.commit()


def web_sites(urls) -> list[str]:
    """The sites of these addresses, in order (data: and about: pages are none)."""
    return list(dict.fromkeys(site_of(u) for u in urls or [] if has_site(u)))


def about_account(con, task, sites) -> bool:
    """The goal is about the profile's own account (or an action in its name) on one of these sites."""
    goal = task["goal"] if "goal" in task.keys() else ""
    return bool(profile_accounts(con, task["identity"]) & set(sites) and ACCOUNT_GOAL.search(goal or ""))


def decide(con, task, urls: list[str] | None = None, mode: str = "read", public: bool | None = None) -> tuple[str, str]:
    """(home|proxy, the reason in English, shown in the task's timeline) for these pages, meant to be of one site (`plan`
    sorts them). No URL: for the sites the task names. `public`: what the agent says of them, True = anyone can read them
    (`--public`), False = they need the account (`--account`), None = not said."""
    wish = task["egress"] or "auto"
    by_proxy = profile_proxy(con, task["identity"])
    if task["shared"]:
        if by_proxy:   # the profile's own browser is the one on the proxy (#67: this used to say home)
            if not proxy_configured():
                raise Refused(NO_PROXY_PROFILE.format(name=task["identity"]))
            return "proxy", "task on the profile's own browser (--shared), which always goes out through the residential proxy (--proxy profile)"
        return "home", "task on the profile's own browser (--shared)"
    if wish == "proxy" and not proxy_configured():
        raise Refused(NO_PROXY)   # asked for the proxy: never silently leave through this PC's IP
    if by_proxy and wish != "home":   # whatever the rule below would say: the profile never shows this PC's IP (#67)
        if not proxy_configured():
            raise Refused(NO_PROXY_PROFILE.format(name=task["identity"]))
        return "proxy", "the profile always goes out through the residential proxy (--proxy profile)"
    if not proxy_configured():
        return "home", "no proxy configured (no PROXY_* in .env)"
    if wish == "home":
        if by_proxy:
            return "home", ("chosen on the task (--egress home): blank browser on this PC's IP, nothing of the --proxy profile "
                            "leaves its proxy")
        return "home", "Undercover is set to Never"
    if wish == "proxy":
        if _budget_spent():
            raise Refused(f"{BUDGET} and this task is always undercover: it does not go on through this PC's IP. Raise the limit in "
                          "Settings, or change Undercover on the task")
        return "proxy", "Undercover is set to Always"
    if os.environ.get("PROXY_AUTO", "1") == "0":
        return "home", "automatic choice turned off (PROXY_AUTO=0)"
    if mode == "act" and not _blank_by_design(con, task["identity"]):
        return "home", "action to prepare (--mode act, jev --keep): it is done in the profile's name"
    sites = web_sites(urls) or task_sites(task, urls)
    if not sites:
        return PENDING, "no site known for the task"   # a command without a URL: decided at the first one
    accounts = profile_accounts(con, task["identity"]) & set(sites)   # first of all: what is the account's never changes side
    if public is False and not _blank_by_design(con, task["identity"]):
        return "home", f"pages that need the profile's account on {', '.join(sites)} (--account)"
    if accounts and public is None and about_account(con, task, sites):
        return "home", (f"the goal is about the profile's own account or an action in its name (\"{ACCOUNT_GOAL.search(task['goal']).group(0)}\")"
                        f" and the profile has an account on {', '.join(sorted(accounts))}")
    settled = [p for p in (sides(task).get(x) for x in sites) if p]
    for p in settled:
        if p["why"] == "act" and public:   # public pages of a site where the task also acts: a blank browser reads them too
            continue
        if p["side"] == "proxy" and (off := _proxy_off()):
            return "home", off
        return p["side"], f"{', '.join(sites)}: this task already goes on there on this side"
    need = login_sites() & set(sites)
    if need:
        return "home", f"login needed on {', '.join(sorted(need))} (seen on a blank browser)"
    # What these sites already answered on each exit (exit_rep, learned page by page by bin/browser-attach): the
    # evidence beats the prior. A site that refuses both is read by a human browser, not by a worker.
    dead, side = [], None
    for site in sites:
        rep = exit_rep(site)
        home_refused = rep["home"]["refused_recent"] or _paused(site)
        if home_refused and rep["proxy"]["refused_recent"]:
            dead.append(site)
        elif home_refused:
            side = side or "proxy"
        elif rep["proxy"]["refused_recent"] and rep["home"]["ok"]:
            side = "home"
    if dead:
        raise Refused(f"{', '.join(sorted(dead))} refused both this PC's IP and a residential IP (more than half of the "
                      "last 10 pages on each): the workers should not load it again. Read it with a browser you control (on the machine the dashboard is on)")
    if side == "home":
        return "home", "these sites refused the residential IPs and answered on this PC's IP (learned page by page)"
    if side != "proxy" and wish == "backup":
        return "home", "Undercover is set to If blocked, and nothing is blocked here"
    if side != "proxy" and accounts and not public and len(urls or []) < BATCH and not _blank_by_design(con, task["identity"]):
        return "home", f"the profile has an account on {', '.join(sorted(accounts))}"
    if off := _proxy_off():
        return "home", off
    if side == "proxy":
        return "proxy", f"{', '.join(sites)} refused this PC's IP: read without an account on a residential IP"
    if accounts:
        return "proxy", (f"public pages of {', '.join(sorted(accounts))}, read in parallel without the account; the first one alone, and if "
                         "it asks to log in the task reads them with the account")
    return "proxy", f"reading without an account on {', '.join(sites)}: blank browser, separate residential IP"


def plan(con, task, urls: list[str], mode: str = "read", public: bool | None = None) -> tuple[list, dict]:
    """The pages of one command sorted by the side they are read on: ([(side, why, urls)], {url: why nobody reads it}).
    Undercover first: it is the fast side, and what it could not read joins the pages read at home."""
    by_site: dict[str, list[str]] = {}
    for u in urls:
        by_site.setdefault(site_of(u) if has_site(u) else "", []).append(u)
    groups, dead = {}, {}
    for site, some in by_site.items():
        try:
            side, why = decide(con, task, some, mode, public)
        except Refused as exc:
            if (task["egress"] or "auto") == "proxy" or profile_proxy(con, task["identity"]) or len(by_site) == 1:
                raise   # not one site's fault, or the only one: the command stops with the reason
            dead.update({u: str(exc) for u in some})
            continue
        g = groups.setdefault("home" if side == PENDING else side, (why, []))
        g[1].extend(some)
    order = {u: i for i, u in enumerate(urls)}
    return [(side, groups[side][0], sorted(groups[side][1], key=order.get)) for side in ("proxy", "home") if side in groups], dead


def _row(con, task_id: int):
    return con.execute("select * from tasks where id=?", (task_id,)).fetchone()


def _is_proxied(con, name: str | None) -> bool | None:
    """The side a browser of the task is on; None when it has none (or its row is gone)."""
    r = con.execute("select proxy from identities where name=? and desired != 'deleted'", (name or "",)).fetchone()
    return bool(r["proxy"]) if r else None


def activate(con, task, side: str, why: str, tail: str = ""):
    """The task goes on on this side: its browser there becomes the one in use, the other one waits (`spare`), both kept with
    what they hold (a form, a login, a terminal). None on that side yet: `worker` is empty and service.ensure_worker makes it.
    One line in the timeline per change. Returns the task row."""
    have = {_is_proxied(con, n): n for n in browsers_of(con, task)}
    worker, spare = have.get(side == "proxy"), have.get(side != "proxy")
    con.execute("update tasks set egress_used=?, worker=?, spare=? where id=?", (side, worker, spare or "", task["id"]))
    db.add_event(con, task["id"], "note", f"Internet exit: {WAY_FR[side]} ({why}){tail}")
    con.commit()
    return _row(con, task["id"])


def ensure_decided(con, task, urls: list[str] | None = None, mode: str = "read", chosen: tuple[str, str] | None = None):
    """The task row, on the side these pages are read on (written in its timeline when it changes). `chosen`: the side and its
    reason, when the caller sorted the pages already (plan)."""
    used = task["egress_used"]
    if not used and task["worker"]:   # started before this rule existed: it runs on what it already has
        used = "proxy" if _is_proxied(con, task["worker"]) else "home"
        con.execute("update tasks set egress_used=? where id=?", (used, task["id"]))
        con.commit()
        task = _row(con, task["id"])
    choice, why = chosen or decide(con, task, urls, mode)
    if mode == "act" and choice == "home" and (task["egress"] or "auto") in ("auto", "backup") and web_sites(urls):
        # what the action leaves there (a form, a basket) is in this browser: the next pages of the site are read in it
        pin(con, task["id"], [x for x in web_sites(urls) if sides(task).get(x, {}).get("side") != "home"], "home", "act")
        task = _row(con, task["id"])
    if choice == used:
        return task
    if choice == PENDING:   # no URL yet (admin exec, image...): a provisional copy of the profile, nothing read on it
        if not used:
            con.execute("update tasks set egress_used=? where id=?", (PENDING, task["id"]))
            db.add_event(con, task["id"], "note", f"Internet exit: not decided yet ({why}): provisional copy of the profile until the first URL")
            con.commit()
        return _row(con, task["id"])   # already on a side: a command without a URL changes nothing
    return activate(con, task, choice, why)


WAY_FR = {"home": "this PC's IP", "proxy": "undercover, residential proxy"}   # displayed names (the name is historical)
VIA = {"home": "this PC's IP", "proxy": "the residential proxy"}   # the same after « through »
MEASURED = "Internet exit measured: "   # the timeline note of the exit IP a browser was seen with (bin/browser-attach), as opposed to « Internet exit: » (the decision)


def check_worker(con, task, ident):
    """The way out the task's worker REALLY has (`ident["proxy"]`: what its container is given) against the one written on
    the task (#67: `--egress home` on a --proxy profile wrote "this PC's IP" on a worker that left through the proxy).
    A task that asked for a side (--egress home|proxy) and runs on the other is refused, nothing is read; an automatic one
    gets its record corrected, with a note. Returns the task row."""
    used = task["egress_used"]
    if used not in WAY_FR:
        return task   # not decided yet, or waiting for its first URL
    real = "proxy" if ident["proxy"] else "home"
    if real == used:
        return task
    asked = task["egress"] or "auto"
    if asked in ("home", "proxy"):
        raise Refused(f"task #{task['id']} asked for \"{asked}\" ({WAY_FR[asked]}) but its browser {ident['name']} goes out through "
                      f"{VIA[real]}: refused, nothing is read. Recreate the task (admin task add ... --egress {asked})")
    con.execute("update tasks set egress_used=? where id=?", (real, task["id"]))
    db.add_event(con, task["id"], "note", f"Internet exit corrected: browser {ident['name']} goes out through {VIA[real]}, not through "
                 f"{VIA[used]} as noted: the timeline says what really happens")
    con.commit()
    return con.execute("select * from tasks where id=?", (task["id"],)).fetchone()


def note_measured(con, tid: int, ident, ip: str | None, is_home: bool) -> None:
    """The exit IP a task's browser was seen with (bin/browser-attach loads a page that shows it, through the browser itself):
    one timeline line, again only when it changes. What the browser is set to (`ident["proxy"]`) and what was measured
    disagree only when something is wrong (a proxy that is not applied, a line that is not this machine's): said as such."""
    if not ip:
        return
    if ident["proxy"]:
        text = f"{MEASURED}{ip} (residential proxy)" if not is_home else \
            f"{MEASURED}{ip}: WARNING, the browser is set to the residential proxy but goes out through this PC's IP"
    else:
        text = f"{MEASURED}{ip} (this PC's IP)" if is_home else \
            f"{MEASURED}{ip}: WARNING, this is not this PC's IP although this browser has no proxy (VPN or another way out?)"
    last = con.execute("select message from events where task_id=? and kind='note' and message like ? order by id desc limit 1",
                       (tid, MEASURED + "%")).fetchone()
    if last and last[0] == text:
        return
    db.add_event(con, tid, "note", text)
    con.commit()


def switch_home(con, task, why: str):
    """What is read next is read on this PC's IP, on a copy of the profile; the undercover browser waits. Never a task that is
    always undercover: every caller already fails it instead, this is the last lock."""
    wish = task["egress"] or "auto"
    if wish == "proxy" or (wish != "home" and profile_proxy(con, task["identity"])):   # a --proxy profile too (#67)
        raise Refused(f"task #{task['id']} must go out through the residential proxy (Undercover set to Always, or a --proxy profile): it never runs "
                      f"on this PC's IP ({why})")
    return task if task["egress_used"] == "home" else activate(con, task, "home", why)


def can_rescue(con, task, url: str, needs: str | None) -> str:
    """A page refused on this PC's IP (a captcha, a block) may be read undercover: the reason to show, or "" when it may not.
    Only a public page, once per site and per task; never on a test task (a protected site is touched once per test)."""
    site = site_of(url) if has_site(url) else ""
    if needs not in ("captcha", "blocked") or not site or task["shared"] or task["quiet"] \
            or (task["egress"] or "auto") not in ("auto", "backup") or os.environ.get("PROXY_AUTO", "1") == "0" \
            or profile_proxy(con, task["identity"]) or not proxy_configured() or site in sides(task) \
            or about_account(con, task, [site]) or site in login_sites() or exit_rep(site)["proxy"]["refused_recent"] \
            or _proxy_off():
        return ""
    return f"{site} refused this PC's IP ({'captcha' if needs == 'captcha' else 'blocked'}): read again without an account on a residential IP"


def browsers_of(con, task) -> list[str]:
    """The task's own browsers, the one in use first (a --shared task has none)."""
    return [] if task["shared"] else [n for n in (task["worker"], task["spare"]) if n]


def _drop_copy(con, task, only: list[str] | None = None) -> None:
    """The task's copies go (deleted with their folders by the reconciler), or `only` these, and the one left is the one in use:
    the next read makes the one it asks for. Never a profile (a --shared task has no copy)."""
    from .lanes import names_of
    left = [n for n in browsers_of(con, task) if only is not None and n not in only]
    for worker in browsers_of(con, task):
        if worker not in left:
            for name in (worker, *names_of(con, worker)):
                con.execute("update identities set desired='deleted', purge=1 where parent is not null and name=?", (name,))
    used = {True: "proxy", False: "home"}.get(_is_proxied(con, left[0]), "") if left else ""
    con.execute("update tasks set worker=?, spare='', egress_used=?, site_sides='{}' where id=?", (left[0] if left else None, used, task["id"]))


def rewish(con, task, wish: str):
    """The user changes a task's way out (`admin task egress N never|if-blocked|auto|always`, « utilise le proxy » in a consigne).
    never / always: a browser on the other side is dropped, nothing of the task goes out that way again. auto / if-blocked:
    both stay, and the next pages are decided again. The caller holds the worker's lock (no command drives it). Returns
    the task row."""
    wish = check_wish(wish) or default_wish(con, task["identity"])
    if task["shared"]:
        raise Refused(f"task #{task['id']} runs on the profile's own browser (--shared): always "
                      + ("the residential proxy (--proxy profile)" if profile_proxy(con, task["identity"]) else "this PC's IP"))
    if wish == "proxy" and not proxy_configured():
        raise Refused(NO_PROXY)
    if os.environ.get("BROWSIE_AGENT") == "1":   # a « Lancer avec » run reads untrusted pages
        if os.environ.get("BROWSIE_LAUNCHED") != str(task["id"]):
            raise Refused(f"a launched run only changes the exit of its own task, not that of task #{task['id']}")
        if (task["egress"] or "auto") == "proxy" or wish == "home":
            raise Refused("a launched run never takes a task off the proxy: only the user can "
                          "(Undercover, Always or Never, is chosen on the task)")
        if task["egress"] == "home" and not con.execute("select 1 from events where task_id=? and kind='consigne'", (task["id"],)).fetchone():
            raise Refused("Undercover is set to Never on this task, and the user has not written since: a launched run does not change it")
    con.execute("update tasks set egress=?, site_sides='{}' where id=?", (wish, task["id"]))
    task = _row(con, task["id"])
    names = browsers_of(con, task)
    wrong = [n for n in names if wish in ("home", "proxy") and _is_proxied(con, n) not in (None, wish == "proxy")]
    if wrong:
        if wish == "proxy":
            from .service import sync_cookies_back
            try:
                sync_cookies_back(con, task["id"], ending=True)   # a login done by hand in that copy reaches the profile first
            except OSError:
                pass
        _drop_copy(con, task, wrong)
        db.add_event(con, task["id"], "note", f"Undercover set to {NAMES[wish]}: its browser through "
                     f"{VIA['home' if wish == 'proxy' else 'proxy']} is dropped, the next pages go through {VIA[wish]}")
    else:
        db.add_event(con, task["id"], "note", f"Undercover set to {NAMES[wish]}")
    con.commit()
    return _row(con, task["id"])


def reopen(con, task_id: int) -> None:
    """A consigne on an ended task (its copy was released): its next run decides its way out again, as a new task would.
    Task 215: ended at home, a consigne « utilise le proxy pour paralléliser » ran at home again, one page every 6-11 s.
    A task kept on one side (never, always) keeps it."""
    t = con.execute("select * from tasks where id=?", (task_id,)).fetchone()
    if not t or t["status"] not in db.DONE or t["shared"] or (t["egress"] or "auto") in ("home", "proxy") or not t["egress_used"]:
        return
    _drop_copy(con, t)
