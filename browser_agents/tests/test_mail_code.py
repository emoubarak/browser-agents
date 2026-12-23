"""Reading a code from the mailbox by the code, not by a model: the alias filter, the code shapes, the
"never read twice" rule, and the guard rails that stop a fleet of accounts from being created on one domain
in one day (the account helpers, opt-in)."""
import json
import os
import time
from pathlib import Path

import pytest

from browser_agents import accounts, db, mail


@pytest.fixture(autouse=True)
def signup_on(monkeypatch):
    """These tests exercise the opt-in account helpers: SIGNUP=1."""
    monkeypatch.setenv("SIGNUP", "1")


def test_account_creation_is_off_by_default(monkeypatch, tmp_path=None):
    monkeypatch.delenv("SIGNUP", raising=False)
    out = accounts.new_account("studio", "x.com", email="a@example.com")
    assert not out["ok"] and "SIGNUP=1" in out["why"]


def raw(uid: int, to: str, from_: str, subject: str, body: str) -> tuple[int, bytes]:
    return (uid, f"Message-ID: <code-{uid}@test>\r\nFrom: {from_}\r\nTo: {to}\r\nSubject: {subject}\r\nDate: Mon, 1 Dec 2026 09:00:00 +0000\r\n"
                f"Content-Type: text/plain; charset=utf-8\r\n\r\n{body}\r\n".encode())


TRASH = '"[Gmail]/Corbeille"'


ALL = '"[Gmail]/Tous les messages"'


def fake_imap(messages, trash=(), selected=None, archived=()):
    class Fake:
        def __init__(self, host, port=993):
            self.box = messages
        def login(self, user, password):
            return "OK", [b""]
        def list(self):
            return "OK", [b'(\\HasNoChildren) "/" "INBOX"', b'(\\HasNoChildren \\Trash) "/" "[Gmail]/Corbeille"',
                          b'(\\All \\HasNoChildren) "/" "[Gmail]/Tous les messages"']
        def select(self, mailbox, readonly=False):
            assert readonly
            if selected is not None:
                selected.append(mailbox)
            self.box = {TRASH: trash, ALL: archived}.get(mailbox, messages)
            return "OK", [b"1"]
        def search(self, *criteria):
            assert "To" not in criteria
            return "OK", [b" ".join(str(u).encode() for u, _ in self.box)]
        def fetch(self, numbers, spec):
            wanted = [int(n) for n in numbers.split("," if isinstance(numbers, str) else b",")]
            out = []
            for n in wanted:
                data = dict(self.box)[n]
                if spec == "(BODY.PEEK[HEADER])":
                    data = data.split(b"\r\n\r\n")[0] + b"\r\n\r\n"
                out += [(f"{n} (BODY[] {{{len(data)}}}".encode(), data), b")"]
            return "OK", out
        def close(self):
            pass
        def logout(self):
            pass
    return Fake


@pytest.fixture
def mailbox(monkeypatch):
    messages = [
        raw(1, "studio-1234@example.com", "support@x.com", "Confirm your account",
            "Your confirmation code is 4821. Ignore 1234567890."),
        raw(2, "you@example.com", "news@newsletter.com", "Weekly digest",
            "Read this week's articles"),
        raw(3, "verify-77@example.com", "no-reply@linkedin.com", "Verify your email",
            "Enter the code 993312 to finish."),
    ]
    monkeypatch.setattr(mail.imaplib, "IMAP4_SSL", fake_imap(messages))
    monkeypatch.setenv("MAIL_IMAP_USER", "me@example.com")
    monkeypatch.setenv("MAIL_IMAP_PASSWORD", "app-password")
    return messages


def test_the_code_is_read_from_the_alias_and_not_from_the_mailbox_owner(mailbox):
    got = mail.get_code("studio-1234@example.com", minutes=60, site="x.com")
    assert got["ok"] and got["code"] == "4821"
    assert got["from"] == "support@x.com"
    # the digest addressed to the mailbox's owner is never a code
    assert not mail.get_code("you@example.com", minutes=60)["ok"]


def test_a_code_is_never_read_twice(mailbox):
    first = mail.get_code("verify-77@example.com", minutes=60)
    assert first["ok"] and first["code"] == "993312"
    again = mail.get_code("verify-77@example.com", minutes=60)
    assert not again["ok"] and "no code" in again["why"]
    sh = db.shared(readonly=True)
    row = sh.execute("select code, used_by from mail_seen where subject = 'Verify your email'").fetchone()
    sh.close()
    assert row["code"] == "993312" and row["used_by"] == ""


def test_a_code_used_by_a_task_is_marked(mailbox):
    got = mail.get_code("studio-1234@example.com", minutes=60, site="x.com", task_id=42)
    sh = db.shared(readonly=True)
    row = sh.execute("select used_by from mail_seen where recipient = 'studio-1234@example.com'").fetchone()
    sh.close()
    assert row["used_by"] == "42" and got["ok"]


def test_each_site_keeps_its_own_code_shape():
    assert mail.extract_code("code 4821 attached", "x.com") == "4821"
    assert mail.extract_code("Your one-time passcode: 123456", "instagram.com") == "123456"
    assert mail.extract_code("Not a code: 2026-12-01, +33612345678", "x.com") is None
    assert mail.extract_code("http://site/verify?code=Ab12Cd34", "whatever") == "Ab12Cd34"
    assert mail.extract_code("code 42", "x.com", r"code (\d+)") == "code 42"


LINK = "https://site.test/confirm/verify-email?token=AbCdEf0012345678XyZ&callbackURL=%2F&region=eu"
ENCODED = LINK.replace("=", "&#x3D;").replace("&callback", "&amp;callback")
LINK_REGEX = r'https?://[^ "<>]*(uneed|confirm)[^ "<>]*'


def test_a_link_is_decoded_and_returned_whole():
    assert mail.extract_code(f"Open {ENCODED} now", custom=LINK_REGEX) == LINK
    # a plain-text link has bare "&name=" parameters: they are not entities
    assert mail.extract_code(f"Open {LINK} now", custom=LINK_REGEX) == LINK


def test_a_wrong_regex_does_not_use_up_the_mail(mailbox):
    mailbox.append(raw(4, "dir-1@example.com", "no-reply@site.test", "Confirm", f"Open {ENCODED} now"))
    assert not mail.get_code("dir-1@example.com", minutes=60, regex=r"nothing-\d+")["ok"]
    assert mail.get_code("dir-1@example.com", minutes=60, regex=LINK_REGEX)["code"] == LINK
    assert not mail.get_code("dir-1@example.com", minutes=60, regex=LINK_REGEX)["ok"]


def test_a_binned_code_is_found_in_the_trash(mailbox, monkeypatch):
    selected = []
    binned = [raw(1, "acme sales <sales@acme.com>", "no-reply@f6s.test", "Code", "Your code is 551177"),
              raw(2, "you@example.com", "bank@bank.test", "Code", "Your code is 888888")]
    monkeypatch.setattr(mail.imaplib, "IMAP4_SSL", fake_imap(mailbox, binned, selected))
    got = mail.get_code("sales@acme.com", minutes=60)
    assert got["ok"] and got["code"] == "551177"
    assert selected == ['"INBOX"', ALL, TRASH]
    assert [m["subject"] for m in mail.fetch(to="sales@acme.com")] == ["Code"]
    assert not mail.get_code("sales@acme.com", minutes=60)["ok"]


def test_an_archived_code_is_found(mailbox, monkeypatch):
    archived = [raw(1, "dir-2@example.com", "no-reply@site.test", "Code", "Your code is 314159")]
    monkeypatch.setattr(mail.imaplib, "IMAP4_SSL", fake_imap(mailbox, archived=archived))
    assert mail.get_code("dir-2@example.com", minutes=60)["code"] == "314159"


def test_a_forwarded_mail_is_matched_on_delivered_to(mailbox):
    uid, data = raw(4, "someone@else.test", "no-reply@site.test", "Code", "Your code is 662288")
    mailbox.append((uid, b"Delivered-To: fwd@example.com\r\n" + data))
    assert mail.get_code("fwd@example.com", minutes=60)["code"] == "662288"


def test_a_mail_in_both_folders_gives_its_code_once(mailbox, monkeypatch):
    monkeypatch.setattr(mail.imaplib, "IMAP4_SSL", fake_imap(mailbox, [mailbox[2]]))
    assert len(mail.fetch(to="verify-77@example.com")) == 1
    assert mail.get_code("verify-77@example.com", minutes=60)["ok"]
    assert not mail.get_code("verify-77@example.com", minutes=60)["ok"]


def test_a_mailbox_without_credentials_says_so(mailbox, monkeypatch):
    monkeypatch.setenv("MAIL_IMAP_USER", "")
    monkeypatch.setenv("MAIL_IMAP_PASSWORD", "")
    assert not mail.configured()
    assert "credentials" in mail.get_code("a@b.com")["why"]


def test_a_domain_a_site_flagged_is_not_used_again(tmpdb, monkeypatch):
    monkeypatch.setenv("MAIL_ALIAS_DOMAIN", "example.com")
    monkeypatch.setenv("ALIASES_PER_DAY", "5")
    mail.note("example.com", "x.com", False)
    out = accounts.new_account("studio", "x.com")
    assert not out["ok"] and "flagged" in out["why"]


def test_an_alias_is_invented_from_the_identity_and_the_password_is_not_in_the_db(tmpdb, monkeypatch, tmp_path):
    monkeypatch.setenv("MAIL_ALIAS_DOMAIN", "example.com")
    monkeypatch.setenv("BROWSER_AGENTS_CREDENTIALS", str(tmp_path / "credentials.json"))
    out = accounts.new_account("studio", "x.com", phone="+33612345678")
    assert out["ok"] and out["email"].startswith("studio-") and out["email"].endswith("@example.com")
    sh = db.shared(readonly=True)
    row = sh.execute("select * from accounts where site = 'x.com' and identity = 'studio'").fetchone()
    mailboxes = sh.execute("select address, domain from mailboxes").fetchall()
    sh.close()
    assert row["password_hash"] and "password" not in row.keys()
    assert len(row["password_hash"]) == 16
    assert (tmp_path / "credentials.json").read_text().count('"x.com|studio"') == 1
    assert (tmp_path / "credentials.json").stat().st_mode & 0o777 == 0o600
    assert mailboxes[0]["address"] == out["email"] and mailboxes[0]["domain"] == "example.com"


def test_one_identity_never_gets_a_second_account_on_a_site(tmpdb, monkeypatch):
    monkeypatch.setenv("MAIL_ALIAS_DOMAIN", "example.com")
    assert accounts.new_account("studio", "x.com")["ok"]
    second = accounts.new_account("studio", "x.com")
    assert not second["ok"] and "login, not a creation" in second["why"]
    assert accounts.new_account("cards", "x.com")["ok"]


def test_the_machine_creates_only_so_many_accounts_on_one_site_a_day(tmpdb, monkeypatch):
    monkeypatch.setenv("MAIL_ALIAS_DOMAIN", "example.com")
    monkeypatch.setenv("ACCOUNTS_PER_DAY", "2")
    accounts.new_account("studio", "x.com")
    accounts.new_account("cards", "x.com")
    refused = accounts.new_account("acme", "x.com")
    assert not refused["ok"] and "farm" in refused["why"]
    # another site is not affected by this site's count
    assert accounts.new_account("acme", "instagram.com")["ok"]


def test_an_alias_domain_is_not_used_for_more_than_its_daily_quota(tmpdb, monkeypatch):
    monkeypatch.setenv("MAIL_ALIAS_DOMAIN", "example.com")
    monkeypatch.setenv("ALIASES_PER_DAY", "2")
    accounts.new_account("studio", "x.com")
    accounts.new_account("cards", "x.com")
    out = accounts.new_account("acme", "linkedin.com")
    assert not out["ok"] and "aliases created today" in out["why"]


def test_an_address_given_by_the_human_is_kept_as_is(tmpdb, monkeypatch):
    out = accounts.new_account("studio", "x.com", email="you+alias@example.com")
    assert out["ok"] and out["email"] == "you+alias@example.com"


def test_otp_reads_the_code_of_the_account_it_was_created_for(mailbox, tmpdb, monkeypatch):
    monkeypatch.setenv("MAIL_ALIAS_DOMAIN", "example.com")
    accounts.new_account("studio", "x.com", email="studio-1234@example.com")
    got = accounts.otp("x.com", "studio", minutes=60)
    assert got["ok"] and got["code"] == "4821"
    sh = db.shared(readonly=True)
    rep = sh.execute("select ok, flagged from mail_rep where domain = 'example.com' and site = 'x.com'").fetchone()
    sh.close()
    assert rep["ok"] == 1


def test_the_cli_records_the_account_and_reads_its_code(tmpdb, mailbox, monkeypatch, capsys, tmp_path):
    from types import SimpleNamespace
    from browser_agents import cli
    monkeypatch.setenv("MAIL_ALIAS_DOMAIN", "example.com")
    monkeypatch.setenv("BROWSER_AGENTS_CREDENTIALS", str(tmp_path / "creds.json"))
    now = time.time()
    tmpdb.execute("insert into identities (name, cdp_port, novnc_port, created_at) values ('studio', 9301, 9401, ?)", (now,))
    tmpdb.commit()
    cli.cmd_account(SimpleNamespace(action="new", identity="studio", site="x.com", email="studio-1234@example.com",
                                   phone="", note="", task="create the account on x.com", quiet=True))
    created = json.loads(capsys.readouterr().out)
    assert created["ok"] and created["email"] == "studio-1234@example.com" and created["task"]
    cli.cmd_account(SimpleNamespace(action="otp", site="x.com", identity="studio", minutes=60.0,
                                   regex="", sms=False, task=created["task"]))
    line = capsys.readouterr().out
    assert '"code": "4821"' in line
    cli.cmd_mail(SimpleNamespace(action="seen"))
    seen = capsys.readouterr().out
    assert "code=4821" in seen and str(created["task"]) in seen
    cli.cmd_mail(SimpleNamespace(action="domains"))
    assert "example.com" in capsys.readouterr().out

def test_the_sms_pipe_finds_a_code_and_counts_the_number_it_came_to(tmpdb, monkeypatch):
    import imaplib

    monkeypatch.setenv("MAIL_IMAP_USER", "you@example.com")
    monkeypatch.setenv("MAIL_IMAP_PASSWORD", "app-password")
    accounts.add_phone("06 00 00 00 00", kind="own", identity="owner", note="the phone")
    body = b"To: you@example.com\r\nSubject: SMS from 0600000000: your code\r\n\r\nYour Studio code is 7391\r\n"
    class FakeIMAP:
        def __init__(self, host, port): self.host, self.port = host, port
        def login(self, u, p): pass
        def select(self, mb, readonly=False): return ("OK", [b"1"])
        def search(self, *criteria): return ("OK", [b"1"])
        def fetch(self, *args): return ("OK", [(b"1", b"Content-Type: text/plain\r\n" + body)])
        def logout(self): pass
    monkeypatch.setattr(imaplib, "IMAP4_SSL", FakeIMAP)
    got = mail.sms_code(site="studio.com")
    assert got["ok"] and got["code"] == "7391"
    sh = db.shared(readonly=True)
    row = sh.execute("select number, sms_ok from phones").fetchone()
    assert row["number"] == "+33600000000" and row["sms_ok"] == 1
    sh.close()


def test_an_sms_without_a_code_is_not_marked_seen(tmpdb, monkeypatch):
    import imaplib
    monkeypatch.setenv("MAIL_IMAP_USER", "you@example.com")
    monkeypatch.setenv("MAIL_IMAP_PASSWORD", "app-password")
    body = b"To: you@example.com\r\nSubject: SMS from 0600000000: hello\r\n\r\nSee you tonight\r\n"
    class FakeIMAP:
        def __init__(self, host, port): pass
        def login(self, u, p): pass
        def select(self, mb, readonly=False): return ("OK", [b"1"])
        def search(self, *criteria): return ("OK", [b"1"])
        def fetch(self, *args): return ("OK", [(b"1", b"Content-Type: text/plain\r\n" + body)])
        def logout(self): pass
    monkeypatch.setattr(imaplib, "IMAP4_SSL", FakeIMAP)
    assert not mail.sms_code(site="x.com")["ok"]
    sh = db.shared(readonly=True)
    assert sh.execute("select count(*) from mail_seen").fetchone()[0] == 0
    sh.close()


def test_a_number_that_is_not_ours_is_not_counted(tmpdb, monkeypatch):
    import imaplib
    monkeypatch.setenv("MAIL_IMAP_USER", "you@example.com")
    monkeypatch.setenv("MAIL_IMAP_PASSWORD", "app-password")
    body = b"To: you@example.com\r\nSubject: SMS from +213690456789\r\n\r\nYour code is 7391\r\n"
    class FakeIMAP:
        def __init__(self, host, port): self.host, self.port = host, port
        def login(self, u, p): pass
        def select(self, mb, readonly=False): return ("OK", [b"1"])
        def search(self, *criteria): return ("OK", [b"1"])
        def fetch(self, *args): return ("OK", [(b"1", b"Content-Type: text/plain\r\n" + body)])
        def logout(self): pass
    monkeypatch.setattr(imaplib, "IMAP4_SSL", FakeIMAP)
    got = mail.sms_code(site="x.com")
    assert got["ok"]
    sh = db.shared(readonly=True)
    rows = sh.execute("select number, sms_ok from phones").fetchall()
    assert not rows   # a number that is not in the pool is not added to it
    sh.close()


def test_a_french_number_is_stored_the_way_a_site_types_it():
    assert accounts.normalize_number("06 00 00 00 00") == "+33600000000"
    assert accounts.normalize_number("+33628508830") == "+33628508830"


def test_seen_with_an_alias_lists_the_mailbox_without_recording_anything(tmpdb, monkeypatch, capsys):
    """`mail seen` alone lists what a code read recorded, so a mail nobody asked a code for is absent from it
    (a Farcaster mail forwarded by Cloudflare looked lost). With --to it lists the mailbox itself."""
    from types import SimpleNamespace
    from browser_agents import cli
    forwarded = (7, b"Message-ID: <fc-7@test>\r\nFrom: Farcaster <notifier@farcaster.xyz>\r\nTo: contact@coin.io\r\n"
                    b"Delivered-To: me@example.com\r\nX-Forwarded-To: me@example.com\r\n"
                    b"Subject: 754454 is your Farcaster verification code\r\nDate: Thu, 10 Dec 2026 03:02:23 +0000\r\n"
                    b"Content-Type: text/plain; charset=utf-8\r\n\r\nYour code is 754454\r\n")
    monkeypatch.setattr(mail.imaplib, "IMAP4_SSL", fake_imap([forwarded]))
    monkeypatch.setenv("MAIL_IMAP_USER", "me@example.com")
    monkeypatch.setenv("MAIL_IMAP_PASSWORD", "app-password")
    cli.cmd_mail(SimpleNamespace(action="seen", to="contact@coin.io", minutes=60.0, site="", regex=""))
    out = capsys.readouterr().out
    assert "Farcaster" in out and "code=yes" in out and "read=no" in out and "1 message(s)" in out
    assert not mail.already_seen(mail.fetch(minutes=60, to="contact@coin.io")[0]["uid"])
    cli.cmd_mail(SimpleNamespace(action="seen"))
    assert "Farcaster" not in capsys.readouterr().out
