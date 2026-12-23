"""The mailbox, read by the code and never by a model.

An account is created with an address the harness invented (a Cloudflare catch-all alias on a domain it owns), and
the site sends a code to it. Reading that code needs three things, all of them boring:

- IMAP with an app password (`MAIL_IMAP_USER`, `MAIL_IMAP_PASSWORD`), stdlib only, no OAuth;
- a regex per site for what its code looks like — the body is never printed, never sent to a model, only the code,
  the sender and the subject;
- `mail_seen` in the shared DB, so one code is never read twice and a code that has not arrived is a retry, not a
  failure.

Two things the mailbox must never do: send mail (the harness reads, it does not write), and mix the SMS mailbox with
the account addresses (SMS comes to its own address, `SMS_MAILBOX`, so a search for a code never crosses them).
"""
from __future__ import annotations

import email
import hashlib
import html
import imaplib
import os
import re
import time
from email import policy
from email.utils import getaddresses, parsedate_to_datetime

from .db import shared

# What each site's code looks like. A site without its own pattern uses CODE_DEFAULT: a run of 4 to 6 digits
# standing alone (a date, a phone number or an order number is cleaned out before the search).
CODE_RULES = {
    "x.com": r"\b\d{4}\b",
    "twitter.com": r"\b\d{4}\b",
    "instagram.com": r"\b\d{4,6}\b",
    "tiktok.com": r"\b\d{4,6}\b",
    "facebook.com": r"\b\d{4,6}\b",
    "linkedin.com": r"\b\d{4,6}\b",
    "reddit.com": r"\b\d{4,6}\b",
    "gmail.com": r"\b\d{6}\b",
    "outlook.com": r"\b\d{6}\b",
}
CODE_DEFAULT = r"\b\d{4,6}\b"
# A code in a link: the site mailed a URL whose token is the code.
LINK_CODE = r"[?&](?:code|verify|token)=([A-Za-z0-9]{6,12})"
# How far back the headers are read, per folder, to find an alias: the day's newest messages.
HEADER_SCAN = 200


def normalize_number(number: str) -> str:
    """A number the way a site and the pool store it: 06 00 00 00 00 becomes +33600000000."""
    digits = "".join(c for c in number if c.isdigit() or c == "+")
    if digits.startswith("+33"):
        return digits
    if digits.startswith("0"):
        return "+33" + digits[1:]
    return digits


def host() -> str:
    return os.environ.get("MAIL_IMAP_HOST", "imap.gmail.com")


def port() -> str:
    return os.environ.get("MAIL_IMAP_PORT", "993")


def user() -> str:
    return os.environ.get("MAIL_IMAP_USER", "")


def password() -> str:
    return os.environ.get("MAIL_IMAP_PASSWORD", "")


def main_mailbox() -> str:
    return os.environ.get("MAIL_IMAP_MAILBOX", "INBOX")


def sms_mailbox() -> str:
    """A Gmail label the forwarded SMS are filed under. Empty: read the inbox and pick the subjects
    starting with "SMS from" - that is how the relay's mail is told apart from a site's mail."""
    return os.environ.get("SMS_MAILBOX", "")


def relay_url() -> str:
    """The sms-relais on this machine: the phone posts every SMS there, it mails them to this mailbox."""
    return (os.environ.get("SMS_RELAY_URL", "").strip() or "http://127.0.0.1:8470").rstrip("/")


def configured() -> bool:
    return bool(user() and password())


def _decode(part: bytes) -> str:
    try:
        return part.decode("utf-8", "replace")
    except Exception:
        return ""


def _body(msg) -> str:
    if msg.get_content_type() == "text/plain":
        return _decode(msg.get_payload(decode=True) or b"")
    if msg.get_content_type() == "text/html":
        text = _decode(msg.get_payload(decode=True) or b"")
        return re.sub(r"<[^>]+>", " ", text)
    text = ""
    for part in msg.walk():
        if part.get_content_type() in ("text/plain", "text/html"):
            text += _decode(part.get_payload(decode=True) or b"")
    return text


def _headers(msg) -> dict:
    return {
        "from": (msg.get("from") or "").strip(),
        "to": (msg.get("to") or "").strip().lower(),
        "subject": (msg.get("subject") or "").strip(),
        "date": msg.get("date") or "",
        "message_id": (msg.get("message-id") or "").strip(),
    }


def _wanted_to(msg, alias: str) -> bool:
    """The message must have been addressed to this alias, not to the mailbox's owner. Read from the parsed
    addresses ("Name <alias>" counts), including the one a forwarded message was delivered to."""
    if not alias:
        return True
    values = [str(v) for name in ("to", "delivered-to", "x-original-to") for v in msg.get_all(name, [])]
    return alias.lower() in {address.lower() for _, address in getaddresses(values)}


def _clean_noise(text: str) -> str:
    """Dates and phone numbers go away first: a code is a run of digits standing alone, and "2026-12-01"
    or "+33612345678" would otherwise be read as one."""
    text = re.sub(r"\d{1,4}[-/.]\d{1,4}[-/.]\d{1,4}", " ", text)
    text = re.sub(r"(?:\+|00)\d[\d\s.-]{7,}", " ", text)
    return text


def code_regex(site: str = "", custom: str = "") -> str:
    """A caller's pattern as given (its whole match is the answer); a site's pattern with one group, the code."""
    if custom:
        return custom
    key = (site or "").lower().replace("www.", "")
    pat = CODE_RULES.get(key, CODE_DEFAULT)
    return pat if "(" in pat else f"({pat})"


def extract_code(text: str, site: str = "", custom: str = "") -> str | None:
    """The code only: a run of digits of the right length, or the token of a verification link.
    With `custom`, the whole match of that pattern or nothing."""
    # Only entities closed by ";": a bare "&region=" in a plain-text link is not "(R)ion=".
    text = re.sub(r"&#?\w+;", lambda e: html.unescape(e.group(0)), text)
    if custom:
        # No noise cleaning (it would cut digits out of a link) and no fallback: another value would use up the mail.
        m = re.search(code_regex(site, custom), text)
        return (m.group(0) or None) if m else None
    m = re.search(code_regex(site), _clean_noise(text))
    if m:
        return m.group(1)
    m = re.search(LINK_CODE, text)
    return m.group(1) if m else None


def _quoted(mailbox: str) -> str:
    """imaplib sends a mailbox name as it is: one with spaces or brackets has to be quoted."""
    if mailbox.startswith('"'):
        return mailbox
    return '"' + mailbox.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _other_folders(con) -> list[str]:
    """The folders mail can leave the inbox for (archive, spam, trash), found by the flag LIST gives them
    whatever the account's language calls them."""
    ok, lines = con.list()
    found = {}
    for line in lines if ok == "OK" else []:
        m = re.match(rb'\(([^)]*)\) (?:"(?:\\.|[^"])*"|NIL) (.+)$', line if isinstance(line, bytes) else b"")
        for flag in m.group(1).lower().split() if m else []:
            found[flag] = m.group(2).decode("ascii", "replace")
    return [found[flag] for flag in (rb"\all", rb"\junk", rb"\trash") if flag in found]


def _addressed(con, numbers: list[bytes], alias: str) -> list[bytes]:
    """Those of `numbers` addressed to `alias`, judged on the headers alone: nobody else's body is downloaded."""
    if not numbers:
        return []
    ok, fetched = con.fetch(b",".join(numbers).decode(), "(BODY.PEEK[HEADER])")
    if ok != "OK":
        return []
    return [item[0].split()[0] for item in fetched or []
            if isinstance(item, tuple) and _wanted_to(email.message_from_bytes(item[1], policy=policy.default), alias)]


def fetch(mailbox: str | None = None, minutes: float = 10, to: str = "",
          limit: int = 20, source: str = "mail", subject: str = "") -> list[dict]:
    """The last `minutes` minutes of a mailbox, as {uid, to, from, subject, body}. Raw bodies stay in memory.

    With `to`, the archive, spam and trash folders are searched too (mail for an alias gets filed or binned
    before its code is read) and only the messages addressed to that alias come back: the user's own mail is
    never returned.

    `subject` narrows the search to messages whose subject contains that phrase (the SMS relay puts
    "SMS from" in front of every forwarded text, so the SMS codes do not have to live in a second mailbox)."""
    mailbox = mailbox or main_mailbox()
    con = imaplib.IMAP4_SSL(host(), int(port()))
    try:
        con.login(user(), password())
        folders = [mailbox]
        if to:
            folders += _other_folders(con)
        since = time.strftime("%d-%b-%Y", time.localtime(time.time() - max(minutes, 1) * 60))
        # imaplib wants the charset first. The address is not searched by the server: its HEADER To misses
        # some "Name <alias>" recipients.
        criteria = ["SINCE", since]
        if subject:
            criteria += ["HEADER", "Subject", f'"{subject}"']
        out: dict[int, dict] = {}
        for folder in folders:
            # readonly: nothing is marked read, and close() expunges nothing
            ok, _ = con.select(_quoted(folder), readonly=True)
            if ok != "OK":
                continue
            ok, data = con.search("UTF-8", *criteria)
            if ok != "OK" or not data or not data[0]:
                continue
            numbers = data[0].split()
            if to:
                numbers = _addressed(con, numbers[-HEADER_SCAN:], to)
            for number in numbers[-limit:]:
                ok, fetched = con.fetch(number, "(BODY.PEEK[])")
                if ok != "OK" or not fetched or not fetched[0]:
                    continue
                msg = email.message_from_bytes(fetched[0][1], policy=policy.default)
                if not _wanted_to(msg, to):
                    continue
                head = _headers(msg)
                key = head["message_id"] or f"{head['from']}\n{head['subject']}\n{head['date']}"
                uid = int(hashlib.blake2b(key.encode(), digest_size=7).hexdigest(), 16)
                out[uid] = {"uid": uid, "mailbox": folder, "source": source,
                            "to": head["to"], "from": head["from"], "subject": head["subject"],
                            "date": head["date"], "body": _body(msg)}
        return list(out.values())
    finally:
        try:
            con.close()
        except Exception:
            pass
        con.logout()


def _sent_at(message: dict) -> float:
    try:
        return parsedate_to_datetime(message["date"]).timestamp()
    except (TypeError, ValueError):
        return 0.0


def seen(uid: int, message: dict, code: str | None) -> bool:
    """Record a message; False if it was already seen (a code never used twice)."""
    sh = shared()
    try:
        cur = sh.execute(
            "insert into mail_seen (uid, recipient, from_, subject, code, received_at, source, used_by) "
            "values (?,?,?,?,?,?,?, '')",
            (uid, message["to"], message["from"], message["subject"], code or "",
             time.time(), message.get("source", "mail")))
        sh.commit()
        return cur.rowcount > 0
    finally:
        sh.close()


def already_seen(uid: int) -> bool:
    sh = shared(readonly=True)
    try:
        return sh.execute("select 1 from mail_seen where uid = ?", (uid,)).fetchone() is not None
    finally:
        sh.close()


def use(uid: int, task_id: int | None) -> None:
    if task_id is None:
        return
    sh = shared()
    try:
        sh.execute("update mail_seen set used_by = ? where uid = ? and used_by = ''", (str(task_id), uid))
        sh.commit()
    finally:
        sh.close()


def get_code(alias: str = "", minutes: float = 10, mailbox: str | None = None,
             site: str = "", regex: str = "", task_id: int | None = None,
             skip_seen: bool = True) -> dict:
    """The code that arrived for `alias`, or a dict saying what is missing. Never raises on an empty mailbox."""
    if not configured():
        return {"ok": False, "why": "no mailbox credentials (MAIL_IMAP_USER, MAIL_IMAP_PASSWORD)"}
    try:
        messages = fetch(mailbox=mailbox, minutes=minutes, to=alias)
    except imaplib.IMAP4.error as exc:
        return {"ok": False, "why": f"IMAP refused: {exc}"}
    except OSError as exc:
        return {"ok": False, "why": f"cannot reach {host()}: {exc}"}
    # newest first: an older code left in another folder must not win over the one just sent
    for msg in sorted(messages, key=_sent_at, reverse=True):
        code = extract_code(msg["body"], site, regex)
        if not code:   # not recorded: a later read with another pattern can still find it
            continue
        if skip_seen and already_seen(msg["uid"]):
            continue
        if seen(msg["uid"], msg, code):
            use(msg["uid"], task_id)
            return {"ok": True, "code": code, "from": msg["from"], "subject": msg["subject"],
                    "to": msg["to"], "uid": msg["uid"], "at": time.time()}
    return {"ok": False, "why": "no code in the messages of the last "
                                f"{int(minutes)} minutes for {alias or mailbox}", "checked": len(messages)}


def note(domain: str, site: str, ok: bool) -> None:
    """What a domain got through on a site (mail_rep), the same shape as exit_rep for the exits."""
    sh = shared()
    try:
        sh.execute("insert into mail_rep (domain, site, ok, flagged, last_ok, last_flag) values (?,?,?,?,?,?) "
                   "on conflict(domain, site) do update set ok = ok + excluded.ok, flagged = flagged + excluded.flagged, "
                   "last_ok = max(last_ok, excluded.last_ok), last_flag = max(last_flag, excluded.last_flag)",
                   (domain, site, 1 if ok else 0, 0 if ok else 1,
                    time.time() if ok else 0, 0 if ok else time.time()))
        sh.commit()
    finally:
        sh.close()


def domain_is_fine(domain: str, site: str = "") -> bool:
    """A domain this site flagged is not used for a new account."""
    sh = shared(readonly=True)
    try:
        row = sh.execute("select ok, flagged from mail_rep where domain = ? and site = ?", (domain, site)).fetchone()
        if row is None:
            return True
        return row["flagged"] == 0 or row["ok"] >= row["flagged"]
    finally:
        sh.close()


def sms_code(site: str = "", minutes: float = 15.0) -> dict:
    """The newest forwarded SMS: the digits it contains and the number it came from.

    SMS Forwarder on the phone posts every SMS to sms-relais, which mails it here with the subject
    "SMS from <number>: <text>". The number found is put in `phones` only if it is one of the numbers
    the fleet already owns: a code is tied to the number it arrived on.
    """
    try:
        messages = fetch(minutes=minutes, source="sms", subject="SMS from")
    except (imaplib.IMAP4.error, OSError) as exc:
        return {"ok": False, "why": f"cannot read the mailbox: {exc}"}
    sh = shared()
    now = time.time()
    try:
        owned = {r[0] for r in sh.execute("select number from phones")}
        for msg in messages:
            code = extract_code(msg["subject"] + "\n" + msg["body"], site or "sms")
            if not code:
                continue   # no code extracted: leave it unseen so a later call with another regex can read it
            if already_seen(msg["uid"]):
                continue
            if not seen(msg["uid"], msg, code):
                continue
            for number in re.findall(r"\+?\d{9,15}", msg["subject"] + " " + msg["body"]):
                number = normalize_number(number)
                if number in owned:
                    sh.execute("update phones set sms_ok = sms_ok + 1, site = ? where number = ?",
                               (site, number))
            sh.commit()
            return {"ok": True, "code": code, "from": msg["from"], "subject": msg["subject"],
                    "uid": msg["uid"]}
    finally:
        sh.close()
    return {"ok": False, "why": f"no forwarded SMS with a code in the last {int(minutes)} minutes",
            "checked": len(messages)}
