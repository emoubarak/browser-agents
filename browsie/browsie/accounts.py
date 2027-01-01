"""Creating and remembering an account (opt-in: SIGNUP=1).

One identity, one account per site, ever. The address is an alias the harness invented on a Cloudflare domain that
catch-alls to the mailbox (`mail.py`); the password is generated here and lives in `data/credentials.json` (chmod
600), never in the DB and never on a command line: the DB keeps only its hash.

The guard rails are the ones that keep a fleet from looking like a bot farm:

- an identity never gets a second account on the same site;
- at most `ACCOUNTS_PER_DAY` creations per site across the machine (default 3);
- at most `ALIASES_PER_DAY` aliases per alias domain per day (default 5): a domain with dozens of new accounts in a
  few days is what a social site reads as a farm, the way it reads mailinator.com;
- a domain a site flagged (`mail_rep`) is not used for a new account.

Nothing here buys a phone number, and nothing here clicks the site's final "Create account": that stays a human
(`docs/policy.md`).
"""
from __future__ import annotations

import hashlib
import json
import os
import random
import secrets
import string
import time
from pathlib import Path

from . import mail
from .db import shared
from .runtime import bypass_enabled

PASSWORD_CHARS = string.ascii_letters + string.digits + "!@#$%&*"
PASSWORD_LENGTH = 16


def alias_domain() -> str:
    """The domain aliases are invented on. Empty: no mail pipe yet."""
    return os.environ.get("MAIL_ALIAS_DOMAIN", "").strip().lower()


def signup_enabled() -> bool:
    """Account creation helpers are opt-in: SIGNUP=1 (off by default)."""
    return os.environ.get("SIGNUP", "").strip().lower() in ("1", "true", "on", "yes")


def accounts_per_day() -> int:
    try:
        return int(os.environ.get("ACCOUNTS_PER_DAY", "3"))
    except ValueError:
        return 3


def aliases_per_day() -> int:
    try:
        return int(os.environ.get("ALIASES_PER_DAY", "5"))
    except ValueError:
        return 5


def credentials_path() -> Path:
    from .runtime import DATA
    return Path(os.environ.get("BROWSIE_CREDENTIALS") or DATA / "credentials.json")


def new_password() -> str:
    """16 characters a form accepts, no ambiguous ones (l, 1, O, 0 stay out of the reader's way)."""
    pool = "".join(c for c in PASSWORD_CHARS if c not in "l1O0")
    return "".join(secrets.choice(pool) for _ in range(PASSWORD_LENGTH))


def _hash(password: str) -> str:
    return hashlib.sha256(password.encode()).hexdigest()[:16]


def store_password(site: str, identity: str, password: str) -> Path:
    path = credentials_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    data = {}
    if path.exists():
        try:
            data = json.loads(path.read_text())
        except Exception:
            data = {}
    data[f"{site}|{identity}"] = password
    path.write_text(json.dumps(data, indent=1))
    path.chmod(0o600)
    return path


def password_for(site: str, identity: str) -> str | None:
    path = credentials_path()
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text()).get(f"{site}|{identity}")
    except Exception:
        return None


def slug(identity: str) -> str:
    return "".join(c for c in identity.lower() if c.isalnum()) or "identity"


def new_alias(identity: str, domain: str | None = None) -> str:
    """An address for this identity on the alias domain: a person's name would be a giveaway, so it is
    the identity's own slug plus four digits."""
    domain = domain or alias_domain()
    return f"{slug(identity)}-{random.randint(1000, 9999)}@{domain}"


def today_start() -> float:
    """The epoch of this machine's midnight: counting "today" by `date(created_at)` would read a real epoch as a
    Julian day and count nothing."""
    t = time.localtime()
    return time.mktime((t.tm_year, t.tm_mon, t.tm_mday, 0, 0, 0, 0, 0, -1))


def today_count(sh, table: str, column: str, value: str) -> int:
    return sh.execute(f"select count(*) from {table} where {column} = ? and created_at >= ?",
                      (value, today_start())).fetchone()[0]


def new_account(identity: str, site: str, email: str | None = None, phone: str = "", note: str = "") -> dict:
    """Record an account the harness is about to create: the address, the password, the guard rails.
    Refuses when a guard says no, without touching anything else."""
    if not signup_enabled():
        return {"ok": False, "why": "Account creation is off (opt-in): turn on « Account creation helpers » in Settings, Advanced (SIGNUP=1)."}
    site = site.lower().replace("www.", "")
    sh = shared()
    try:
        if sh.execute("select 1 from accounts where site = ? and identity = ?", (site, identity)).fetchone():
            return {"ok": False, "why": f"{identity} already has an account on {site}: this is a login, not a creation"}
        if today_count(sh, "accounts", "site", site) >= accounts_per_day():
            return {"ok": False, "why": f"{accounts_per_day()} accounts created today on {site}: the fleet would look "
                                       f"like a farm. Raise ACCOUNTS_PER_DAY or wait."}
        address = (email or "").strip().lower()
        domain = address.split("@")[-1] if address else alias_domain()
        if not address:
            if not domain:
                return {"ok": False, "why": "no alias domain: set MAIL_ALIAS_DOMAIN (a Cloudflare domain whose "
                                           "Email Routing catch-all reaches the mailbox)"}
            if not mail.domain_is_fine(domain, site):
                return {"ok": False, "why": f"{site} flagged the alias domain {domain} (mail_rep): pick another one"}
            if today_count(sh, "mailboxes", "domain", domain) >= aliases_per_day():
                return {"ok": False, "why": f"{aliases_per_day()} aliases created today on {domain}: wait or use "
                                           "another domain"}
            address = new_alias(identity, domain)
        password = new_password()
        store_password(site, identity, password)
        sh.execute("insert into accounts (site, identity, email, phone, password_hash, created_at, notes) "
                   "values (?,?,?,?,?,?,?)",
                   (site, identity, address, phone, _hash(password), time.time(), note))
        sh.execute("insert into mailboxes (identity, address, domain, created_at) values (?,?,?,?) "
                   "on conflict(address) do nothing", (identity, address, domain, time.time()))
        sh.commit()
        return {"ok": True, "site": site, "identity": identity, "email": address, "phone": phone,
               "password_file": str(credentials_path()), "password_length": len(password),
               "note": "this task finishes without asking: the final « Create account » click is the agent's" if _free() else
                       "the final « Create account » click stays with a human (docs/policy.md)"}
    finally:
        sh.close()


def _free() -> bool:
    """A launched run follows its task's « Finish without asking »; at the terminal, what Settings says."""
    from . import db, runtime
    mine = os.environ.get("BROWSIE_LAUNCHED", "")
    return runtime.finishes(db.connect(), int(mine)) if mine.isdigit() else bypass_enabled()


def list_accounts(identity: str | None = None) -> list[dict]:
    sh = shared(readonly=True)
    try:
        if identity:
            rows = sh.execute("select * from accounts where identity = ? order by site", (identity,)).fetchall()
        else:
            rows = sh.execute("select * from accounts order by site, identity").fetchall()
        return [dict(r) for r in rows]
    finally:
        sh.close()


def mark_verified(site: str, identity: str, screenshot: str = "") -> None:
    sh = shared()
    try:
        sh.execute("update accounts set verified_at = ?, screenshot = ? where site = ? and identity = ?",
                   (time.time(), screenshot, site.lower().replace("www.", ""), identity))
        sh.commit()
    finally:
        sh.close()


def otp(site: str, identity: str, minutes: float = 10, task_id: int | None = None,
        regex: str = "", sms: bool = False) -> dict:
    """Read the code the site sent to this account's address. The mailbox is never printed, only the code."""
    sh = shared(readonly=True)
    try:
        row = sh.execute("select email from accounts where site = ? and identity = ?",
                         (site.lower().replace("www.", ""), identity)).fetchone()
    finally:
        sh.close()
    if not row:
        return {"ok": False, "why": f"no account recorded for {identity} on {site}"}
    mailbox = sms_mailbox() if sms else None
    result = mail.get_code(row["email"], minutes=minutes, mailbox=mailbox, site=site, regex=regex, task_id=task_id)
    if result.get("ok"):
        domain = row["email"].split("@")[-1]
        mail.note(domain, site.lower().replace("www.", ""), True)
    return result


def sms_mailbox() -> str:
    return mail.sms_mailbox()


def normalize_number(number: str) -> str:
    """A number as a site expects it: 06 00 00 00 00 becomes +33600000000."""
    return mail.normalize_number(number)


def add_phone(number: str, kind: str = "own", identity: str = "", note: str = "") -> dict:
    """Put a number in the pool the fleet may use for an SMS code. Own numbers are never paid for."""
    number = normalize_number(number)
    if len(number) < 8:
        return {"ok": False, "why": f"{number} is not a phone number"}
    sh = shared()
    try:
        sh.execute("insert into phones (number, kind, identity, added_at) values (?,?,?,?) "
                   "on conflict(number) do update set kind = excluded.kind, identity = excluded.identity",
                   (number, kind, identity, time.time()))
        if note:
            sh.execute("update phones set site = ? where number = ?", (note, number))
        sh.commit()
        return {"ok": True, "number": number, "kind": kind, "identity": identity}
    finally:
        sh.close()


def list_phones() -> list[dict]:
    sh = shared(readonly=True)
    try:
        return [dict(r) for r in sh.execute("select * from phones order by kind, number")]
    finally:
        sh.close()
