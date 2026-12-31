"""« Sign » (signing.py): the preview, the tap that is only recorded, and the host's one click, on a real DOM (headless Chrome,
the real CDP path) for everything that touches a page."""
import json
import shutil
import socket
import subprocess
import time
import urllib.request
from pathlib import Path

import pytest

from browsie import cli, db, human, launcher, media, service, signing
from browsie.cdp import CDP

CHROME = shutil.which("google-chrome") or shutil.which("chromium") or shutil.which("chromium-browser")
PAGE = (Path(__file__).parent / "pages" / "sign.html").as_uri()


# ---- without a browser: what a tap may do -------------------------------------------------------------------------------

def seal(digest="d" * 64, **kw):
    return json.dumps({"digest": digest, "button": "Post", "url": "https://x.com/compose", "site": "x.com",
                       "texts": [{"name": "Your post", "text": "Hello", "long": True}], "around": "", "boxes": [], "cut": False, "again": False, "beyond": False,
                       "images": 0, "videos": 0, "careful": False, "edit": 1, "shot": "", **kw})


@pytest.fixture
def world(tmp_path, monkeypatch):
    monkeypatch.setenv("BROWSIE_DB", str(tmp_path / "state.db"))
    con = db.connect()
    service.create_profile(con, "demo", "")
    told = []
    monkeypatch.setattr(cli, "_notify_status", lambda con, tid, status, detail: told.append((tid, status, detail)))
    yield con, told
    con.close()


def ready(con, **kw):
    tid = service.add_task(con, "demo", "Post hello", quiet=True)
    row = {"status": "a_valider", "final_click": "Post", "typed": "Hello", "seal": seal(), **kw}
    con.execute(f"update tasks set {', '.join(k + '=?' for k in row)} where id=?", (*row.values(), tid))
    con.commit()
    return tid


def row(con, tid):
    return con.execute("select * from tasks where id=?", (tid,)).fetchone()


def test_a_tap_is_only_recorded(world):
    con, _ = world
    tid = ready(con)
    signing.request(con, tid, "d" * 16, "the back-office", "phone")
    t = row(con, tid)
    assert (t["status"], t["signing"], t["wish"]) == ("a_valider", "sign", "")
    s = con.execute("select * from signatures").fetchone()
    assert (s["task_id"], s["digest"], s["button"], s["device"], s["outcome"]) == (tid, "d" * 64, "Post", "phone", "")
    assert json.loads(s["preview"])["texts"][0]["text"] == "Hello"


@pytest.mark.parametrize("change,seen", [({}, "e" * 16), ({}, ""), ({}, "ddd"), ({"seal": ""}, "d" * 16), ({"signing": "unsure"}, "d" * 16),
                                         ({"signing": "pressing"}, "d" * 16), ({"signing": "sign"}, "d" * 16), ({"wish": "stop"}, "d" * 16),
                                         ({"status": "en_cours"}, "d" * 16), ({"launch": "demandee"}, "d" * 16)])
def test_what_was_not_read_is_not_signed(world, change, seen):
    con, _ = world
    tid = ready(con, **change)
    for ask in (lambda: signing.request(con, tid, seen, "Telegram"), lambda: signing.request_edit(con, tid, seen, "Other", "Telegram")):
        with pytest.raises(service.Refused):
            ask()
    assert con.execute("select count(*) from signatures").fetchone()[0] == 0


def test_nothing_else_touches_a_signed_task(world):
    con, _ = world
    tid = ready(con)
    signing.request(con, tid, "d" * 16, "Telegram")
    for ask in (lambda: human.finish(con, tid, "Telegram"), lambda: human.ignore(con, tid, "Telegram"),
                lambda: human.send_back(con, tid, "no", "Telegram"), lambda: service.request_launch(con, tid, "sonnet"),
                lambda: service.request_followup(con, tid, "add a word")):
        with pytest.raises(service.Refused, match="approved"):
            ask()


def test_a_stop_waits_for_a_click_already_going(world, monkeypatch):
    con, _ = world
    tid = ready(con, signing="pressing")
    service.request_stop(con, tid)
    assert launcher.wishes(con) == [] and row(con, tid)["status"] == "a_valider"


def test_a_lost_process_is_never_pressed_again(world, monkeypatch):
    con, told = world
    tid = ready(con, signing="pressing", updated_at=time.time() - signing.STALE_S - 5)
    started = []
    monkeypatch.setattr(signing.subprocess, "Popen", lambda *a, **k: started.append(a))
    assert signing.tick(con) == [] and not started
    t = row(con, tid)
    assert (t["status"], t["signing"], t["seal"]) == ("a_valider", "unsure", "") and told
    assert signing.shown(t) is None and "did not confirm" in human.actions(t)["todo"]


def test_leaving_the_status_voids_the_signature(world, monkeypatch):
    con, _ = world
    tid = ready(con)
    signing.request(con, tid, "d" * 16, "Telegram")
    cli.set_status(con, tid, "en_cours", "taken back")
    assert row(con, tid)["signing"] == "" and con.execute("select outcome from signatures").fetchone()[0] == "dropped"
    assert "nothing to sign" in signing.run(tid)


def test_no_admin_command_signs():
    """An agent has `bin/admin` only: the tap must not be there."""
    src = Path(cli.__file__).read_text()
    assert "signing.request" not in src and "signing.run" not in src and "signing.tick" not in src


# ---- on a page -------------------------------------------------------------------------------------------------------------

@pytest.fixture(scope="module")
def chrome(tmp_path_factory):
    if not CHROME:
        pytest.skip("no Chrome")
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    proc = subprocess.Popen([CHROME, "--headless=new", "--no-sandbox", "--disable-gpu", f"--remote-debugging-port={port}",
                             f"--user-data-dir={tmp_path_factory.mktemp('chrome')}", "about:blank"],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(60):
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{port}/json/version", timeout=1)
                break
            except OSError:
                time.sleep(0.25)
        else:
            pytest.skip("Chrome did not start")
        yield port
    finally:
        proc.terminate()
        proc.wait(5)


@pytest.fixture
def page(chrome, world, monkeypatch, tmp_path):
    """open(mode, text) -> (task id, js): a task stopped before « Post » on the page, its preview taken by set_status."""
    con, told = world
    monkeypatch.setattr(service, "TABS_DIR", tmp_path / "tabs")
    (tmp_path / "tabs").mkdir()
    from browsie import runtime
    monkeypatch.setattr(runtime, "DATA", tmp_path)
    monkeypatch.setattr(cli, "note_gestures", lambda *a, **k: None)
    monkeypatch.setattr(cli.reconciler, "reconcile_once", lambda: None)
    monkeypatch.setattr(service, "close_task_tabs", lambda *a: None)   # the page stays, to be read after the end
    monkeypatch.setattr(signing, "AFTER_S", 6)
    monkeypatch.setattr(signing, "STAY_S", 3)
    monkeypatch.setattr(signing, "LOCK_WAIT_S", 0.5)
    con.execute("update identities set cdp_port=?, observed='running' where name='demo'", (chrome,))
    conns, owned = [], {}

    def open_(mode="ok", text="Hello world", label="Post"):
        b = CDP(chrome)
        target = b.call("Target.createTarget", url=f"{PAGE}?mode={mode}")["targetId"]
        b.close()
        c = CDP(chrome, timeout=20, target=target)
        conns.append(c)
        time.sleep(0.5)

        def js(expr):
            return c.call("Runtime.evaluate", expression=expr, returnByValue=True)["result"].get("value")
        js(f"document.getElementById('post').value = {json.dumps(text)}")
        tid = service.add_task(con, "demo", "Post hello", shared=True, quiet=True)
        owned[target] = tid
        (tmp_path / "tabs" / "demo.json").write_text(json.dumps(owned))
        con.execute("update tasks set final_click=?, typed=?, status='en_cours' where id=?", (label, text, tid))
        con.commit()
        cli.set_status(con, tid, "a_valider", "post ready")
        return tid, js
    yield open_
    for c in conns:
        c.close()


def sign(con, tid):
    signing.request(con, tid, signing.shown(row(con, tid))["seen"], "the back-office")
    return signing.run(tid)


def outcome(con):
    return con.execute("select outcome from signatures order by id desc limit 1").fetchone()[0]


def test_sign_presses_once_and_ends_the_task(world, page):
    con, _ = world
    tid, js = page()
    s = signing.shown(row(con, tid))
    assert s["button"] == "Post" and [x["text"] for x in s["texts"]] == ["Hello world"] and s["edit"] and not s["careful"]
    assert (db.db_path().parent / "shots" / str(tid) / s["shot"]).is_file()
    sign(con, tid)
    assert js("window.sent") == ["Hello world"]
    t = row(con, tid)
    assert t["status"] == "termine" and "approved by you" in t["result"] and t["signing"] == "" and outcome(con) == "done"


@pytest.mark.parametrize("change", ["document.getElementById('post').value = 'Hello w0rld'", "document.getElementById('ai').click()",
                                    "document.getElementById('send').textContent = 'Post and pay'"])
def test_a_changed_page_is_not_sent(world, page, change):
    con, told = world
    tid, js = page()
    old = signing.shown(row(con, tid))["seen"]
    signing.request(con, tid, old, "Telegram")
    js(change)
    signing.run(tid)
    t = row(con, tid)
    assert js("window.sent") == [] and t["status"] == "a_valider" and t["signing"] == "" and outcome(con) == "changed"
    assert "Nothing was sent" in t["detail"] and told[-1][0] == tid
    assert signing.shown(t)["seen"] != old   # the new page is shown, to be read again


def test_what_moves_by_itself_does_not_matter(world, page):
    con, _ = world
    tid, js = page()
    js("document.getElementById('feed').textContent = 'Somebody else wrote 1 min ago'")
    sign(con, tid)
    assert js("window.sent") == ["Hello world"]


@pytest.mark.parametrize("mode,why", [("stay", "still on the page"), ("error", "went wrong"), ("ask", "something else"),
                                      ("redraw", "still on the page"), ("plain", "went wrong"), ("sure", "something else"), ("flicker", "still on the page"),
                                      ("slow", "Not sent"), ("grey", "still on the page"), ("login", "log in"), ("groups", "something else")])
def test_a_click_without_proof_is_unsure_and_never_repeated(world, page, mode, why):
    con, _ = world
    tid, js = page(mode)
    sign(con, tid)
    t = row(con, tid)
    assert js("window.sent") == ["Hello world"] and outcome(con) == "unsure"
    assert (t["status"], t["signing"]) == ("a_valider", "unsure") and why in t["detail"]
    with pytest.raises(service.Refused):
        signing.request(con, tid, "d" * 16, "Telegram")
    assert "nothing to sign" in signing.run(tid) and js("window.sent") == ["Hello world"]


def test_an_emptied_composer_is_proof(world, page):
    con, _ = world
    tid, js = page("clear")
    sign(con, tid)
    assert row(con, tid)["status"] == "termine" and js("window.sent") == ["Hello world"]


def test_two_buttons_of_that_name_are_not_signed_from_the_list(world, page):
    con, _ = world
    tid, js = page()
    js("document.getElementById('composer').append(document.getElementById('send').cloneNode(true))")
    assert "2 buttons" in signing.prepare(con, tid)
    con.commit()
    assert signing.shown(row(con, tid)) is None


def test_a_covered_button_is_not_pressed(world, page):
    con, _ = world
    tid, js = page()
    js("document.body.insertAdjacentHTML('beforeend', '<div style=\"position:fixed;inset:0;background:#fff8\"></div>')")
    sign(con, tid)
    assert js("window.sent") == [] and outcome(con) == "covered" and row(con, tid)["signing"] == ""


def test_a_busy_browser_can_be_signed_again(world, page, tmp_path):
    import fcntl
    con, _ = world
    tid, js = page()
    (tmp_path / "locks").mkdir(exist_ok=True)
    with open(tmp_path / "locks" / "demo.lock", "w") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        sign(con, tid)
    assert js("window.sent") == [] and outcome(con) == "busy" and signing.shown(row(con, tid))
    sign(con, tid)
    assert js("window.sent") == ["Hello world"]


def test_a_closed_page_is_said(world, page, tmp_path):
    con, _ = world
    tid, _js = page()
    (tmp_path / "tabs" / "demo.json").write_text("{}")
    sign(con, tid)
    assert outcome(con) == "gone" and "no longer open" in row(con, tid)["detail"]


def test_edit_writes_on_the_page_and_asks_again(world, page):
    con, _ = world
    tid, js = page()
    old = signing.shown(row(con, tid))["seen"]
    signing.request_edit(con, tid, old, "Hello you\nsecond line", "the back-office")
    signing.run(tid)
    t = row(con, tid)
    assert js("document.getElementById('post').value") == "Hello you\nsecond line" and js("window.sent") == []
    s = signing.shown(t)
    assert t["status"] == "a_valider" and s["texts"][0]["text"] == "Hello you\nsecond line" and s["seen"] != old
    sign(con, tid)
    assert js("window.sent") == ["Hello you\nsecond line"]


def seen_page(**kw):
    return {"button": "Post", "url": "https://shop.example/", "fields": [], "boxes": [], "media": [], "text": "One backpack", **kw}


def field(value, name="Message", long=True):
    return {"n": 1, "name": name, "value": value, "list": False, "secret": False, "long": long}


def test_careful_buttons():
    careful = lambda **kw: signing.preview(seen_page(**kw))["careful"]
    assert not careful() and not careful(fields=[field("Our winter menu is online")])
    assert careful(button="Finish") and careful(button="Confirm") and careful(text="Total: $32.39")
    assert careful(text="Amount\nTo", fields=[field("500", "", False)]) and careful(text="You send 500 DH to Marc") and careful(text="MAD 1 200")
    assert careful(text="2 000 zł") and careful(text="₹500") and careful(text="Total: 45") and careful(text="12.50EUR")
    assert not careful(text="In 2026 we try 3 things for 40 people") and not careful(text="Posted by 12 all of them")
    assert careful(fields=[field("500.00", "Amount (EUR)", False)]) and careful(fields=[field("500 EUR", "To", False)])


def test_the_card_says_who_it_goes_to_and_what_is_ticked(world, page):
    con, _ = world
    tid, js = page()
    js("document.getElementById('where').textContent = 'x'; document.getElementById('composer').insertAdjacentHTML('afterbegin', "
       "'<p>Message to: Competitor Ltd</p><p>Audience: Everyone</p>'); document.getElementById('ai').checked = true")
    signing.prepare(con, tid)
    con.commit()
    s = signing.shown(row(con, tid))
    assert "Message to: Competitor Ltd\nAudience: Everyone" in s["around"] and "Hello world" not in s["around"]
    assert s["boxes"] == [["Made with AI", True]] and not s["cut"]


@pytest.mark.parametrize("mode", ["fold", "thanks", "mail", "others"])
def test_a_click_that_went_through_is_not_doubted(world, page, mode):
    con, _ = world
    tid, js = page(mode)
    sign(con, tid)
    assert con.execute("select outcome from signatures").fetchone()[0] == "done" and row(con, tid)["status"] == "termine"


@pytest.mark.parametrize("long", [False, True])
def test_who_it_goes_to_is_read_outside_the_form(world, page, long):
    con, _ = world
    tid, js = page()
    js("document.body.insertAdjacentHTML('afterbegin', '<header><h2 id=to>Message to: Marc</h2><p>online</p></header>"
       "<label><input type=checkbox checked> Share publicly</label>')")
    if long:
        js("document.getElementById('where').textContent = 'word '.repeat(900)")
    signing.prepare(con, tid)
    con.commit()
    s = signing.shown(row(con, tid))
    assert "Message to: Marc" in s["around"] and ["Share publicly", True] in s["boxes"] and s["beyond"] == long
    js("document.getElementById('to').textContent = 'Message to: Competitor Ltd'")
    sign(con, tid)
    assert js("window.sent") == [] and con.execute("select outcome from signatures").fetchone()[0] == "changed"


def test_a_tap_waits_for_the_run_to_end_its_turn(world, monkeypatch):
    con, _ = world
    tid = ready(con, launch="en_cours")
    started = []
    monkeypatch.setattr(signing.subprocess, "Popen", lambda *a, **k: started.append(a))
    signing.request(con, tid, "d" * 16, "Telegram")
    assert signing.tick(con) == [] and row(con, tid)["signing"] == "sign"
    con.execute("update tasks set updated_at=? where id=?", (time.time() - signing.TURN_S - 1, tid))
    signing.tick(con)
    assert row(con, tid)["signing"] == "" and "still working" in row(con, tid)["detail"] and signing.shown(row(con, tid)) and not started


def test_a_stop_during_a_click_that_was_not_made_goes_on(world):
    con, _ = world
    tid = ready(con, signing="pressing", wish="stop")
    signing._back(con, tid, "covered", "Nothing was sent: covered")
    t = row(con, tid)   # launcher.wishes leaves a `pressing` task alone, and only that
    assert (t["signing"], t["wish"], t["detail"] or "") == ("", "stop", "")


def test_a_page_not_shown_whole_says_so():
    long = signing.preview(seen_page(text="\n".join(f"line {i}" for i in range(900)) + "\ngoes to 4000 people"))
    assert long["cut"] and len(long["around"]) <= signing.AROUND_MAX
    assert signing.preview(seen_page(fields=[field("x" * (signing.TEXT_MAX + 1))]))["cut"] and not signing.preview(seen_page())["cut"]


def test_made_ready_again_after_an_unsure_click_says_it(world, page):
    con, _ = world
    tid, js = page("stay")
    sign(con, tid)
    cli.set_status(con, tid, "a_valider", "ready again")
    assert signing.shown(row(con, tid))["again"] and js("window.sent") == ["Hello world"]


def test_the_agent_cannot_undo_a_click_going(world):
    con, told = world
    tid = ready(con)
    signing.request(con, tid, "d" * 16, "Telegram")
    con.execute("update tasks set signing='pressing' where id=?", (tid,))
    con.commit()
    cli.set_status(con, tid, "a_valider", "again")
    assert row(con, tid)["signing"] == "pressing"
    cli.set_status(con, tid, "en_cours", "mine")
    assert row(con, tid)["signing"] == "pressing" and con.execute("select outcome from signatures").fetchone()[0] == ""
    with pytest.raises(SystemExit, match="being pressed"):
        from types import SimpleNamespace
        cli.cmd_task(SimpleNamespace(action="set", id=tid, status="en_cours", detail=""))


def test_a_task_stopped_meanwhile_keeps_its_own_words(world):
    con, told = world
    tid = ready(con, status="annulee", detail="stopped on request", signing="sign")
    told.clear()
    signing._back(con, tid, "busy", "Nothing was sent: its browser is busy", keep=True)
    signing._unsure(con, tid, "x")
    assert row(con, tid)["detail"] == "stopped on request" and not told and row(con, tid)["signing"] == ""


def test_why_nothing_was_sent_is_on_the_card(world):
    con, _ = world
    tid = ready(con, seal="", detail="Nothing was sent: the prepared page is no longer open.")
    assert human.actions(row(con, tid))["todo"].startswith("Nothing was sent")


def test_the_back_office_records_an_edit_a_signature_and_a_refusal(world):
    from types import SimpleNamespace
    from fastapi import HTTPException
    from browsie import app
    con, _ = world
    phone = SimpleNamespace(headers={"user-agent": "Mozilla/5.0 (Linux; Android 16) Mobile Safari"})
    a, b, d = ready(con), ready(con), ready(con)
    t = app.get_task(a)
    seen = t["human"]["sign"]["seen"]
    assert t["human"]["sign"]["texts"][0]["text"] == "Hello" and "seal" not in t and "retype" not in t

    def refused(fn, *args):
        with pytest.raises(HTTPException) as exc:
            fn(*args)
        assert exc.value.status_code == 422
    refused(app.sign_task, a, app.Sign(seen="0" * 16), phone)
    app.sign_task(a, app.Sign(seen=seen), phone)
    refused(app.sign_task, a, app.Sign(seen=seen), phone)   # a double tap
    assert [tuple(r) for r in con.execute("select task_id, device from signatures")] == [(a, "phone")]
    refused(app.edit_task, b, app.Sign(seen=seen, text=" "))
    app.edit_task(b, app.Sign(seen=seen, text="Hello you"))
    assert (row(con, b)["signing"], row(con, b)["retype"]) == ("retype", "Hello you")
    app.refuse_task(d, app.Followup(text="wrong day", engine="sonnet"))
    assert row(con, d)["status"] == "en_cours" and "wrong day" in row(con, d)["followup"]


def test_a_tab_behind_another_is_signed_without_waiting(world, page):
    """Chrome never answers a capture of a hidden tab (12 s lost, 2026-12-30)."""
    con, _ = world
    tid, js = page()
    page()   # a second page, now in front
    at = time.monotonic()
    signing.prepare(con, tid)
    con.commit()
    sign(con, tid)
    assert js("window.sent") == ["Hello world"] and row(con, tid)["status"] == "termine" and time.monotonic() - at < 8


# ---- the account, and only what counts around the button --------------------------------------------------------------------

ORDER = """<title>Swag Labs</title><style>.h{visibility:hidden}</style>
<div id=menu><button>Open Menu</button><a href=/cart class=cart><span>1</span></a></div><div class=logo>Swag Labs</div>
<main><h2>Checkout: Overview</h2><div>QTY</div><div>1</div><div><a href=/i/4>Sauce Labs Backpack</a></div>
<p>carry.allTheThings() with the sleek, streamlined Sly Pack that melds uncompromising style with unequaled laptop and tablet protection, a pocket and more.</p>
<div>$29.99</div><div>Payment:</div><div>Card #31</div><div>Total: $32.39</div><p>By placing this order you accept the general terms of sale of this shop, its delivery partners and its insurer, who take a fee of 12 dollars.</p>
<div>Reply to <a href=/marc>Marc Dupont</a></div><button>Everyone can reply</button>
<button>Cancel</button> <button>Finish</button><span class=h>secret words</span></main>"""


def shop(js, html):
    js(f"document.documentElement.innerHTML = {json.dumps(html)}")


def test_the_card_keeps_what_counts_and_the_fingerprint_keeps_all(page, world):
    con, _ = world
    tid, js = page(label="Finish")
    shop(js, ORDER)
    signing.prepare(con, tid)
    con.commit()
    s = signing.shown(row(con, tid))
    lines = s["around"].splitlines()
    i = lines.index("Checkout: Overview")
    assert "Open Menu" not in lines and "Cancel" not in lines and "secret words" not in s["around"] and "1 · Checkout: Overview" not in lines
    assert lines[i:i + 6] == ["Checkout: Overview", "QTY", "1 · Sauce Labs Backpack", "$29.99", "Payment: Card #31", "Total: $32.39"]
    assert lines[i + 6].endswith("12 dollars.") and lines[i + 7:] == ["Reply to Marc Dupont", "Everyone can reply"]   # a figure, an audience: in sight
    assert s["prose"].startswith("carry.allTheThings()") and s["prose"].endswith("a pocket and more.") and not s["cut"]   # folded, whole
    js("document.querySelector('p').append(' And a hidden change')")
    sign(con, tid)
    assert con.execute("select outcome from signatures").fetchone()[0] == "changed"


@pytest.mark.parametrize("marked,title,around,prose", [
    ("Marie Dupont\nHello", "Marie Dupont", "Marie Dupont\nHello", ""),                      # a chat's title is who it goes to
    ("To\n\x010612345678\x01", "", "To\n0612345678", ""), ("Blue mug\n\x0112\x01", "", "Blue mug\n12", ""),
    ("\x0112\x01\nBlue mug", "", "12\nBlue mug", ""), ("Deliver to\n\x01Home\x01", "", "Deliver to\nHome", ""),
    ("Blue mug\nBlue mug", "", "Blue mug\nBlue mug", ""), ("\x01Open menu\x01\n\x01Cancel\x01", "", "", ""),
    ("To " + ", ".join(f"{n}@corp.example" for n in ("alice", "bob", "carol", "dave", "press-list", "everyone")), "", None, ""),
    ("By going on you agree to our terms and that your subscription renews every month until you end it from the page of your account.", "", None, ""),
    ("A mug made by hand in a small workshop, in a clay that keeps its colour for years and goes well with every kitchen we know of.", "", "", None)])
def test_nothing_that_counts_leaves_the_card_in_silence(marked, title, around, prose):
    seen = {"fields": [], "boxes": [], "button": "Send", "title": title, "marked": marked}
    assert signing._around(seen) == (marked if around is None else around, marked if prose is None else prose)


X_BAR = "<header><nav><button data-testid='SideNav_AccountSwitcher_Button' aria-label='Account menu'><div data-testid='UserAvatar-Container-{}'></div>Head Coin</button></nav></header>"


@pytest.mark.parametrize("bar,who", [
    (X_BAR.format("headcoin"), "@headcoin"),
    ("<header><a aria-label='Google Account: Marc D (marc@example.com)' href=/a>M</a></header>", "marc@example.com"),
    ("<meta name=user-login content=marcd>", "@marcd"),
    ("<header><a aria-label='Google Account: M (marc@example.com)'>M</a><a aria-label='Google Account: O (o@example.com)'>O</a></header>", ""),   # two: nothing is claimed
    ("<header><a class=user-link href=/marie>@marie</a></header>", ""),                            # the one you write to
    ("<aside><button data-testid=UserCell><div data-testid=UserAvatar-Container-stranger></div>@stranger</button></aside>", ""),
    ("<nav><a class=account-tab href=/c/1>client@example.com</a></nav>", ""),
    ("<header><a href='mailto:sales@shop.com' class=account>sales@shop.com</a></header>", ""),
    ("<header>Write to help@shop.com</header>", ""), ("", ""),
    ("<article><a class=user href=/x>@somebody</a></article>", "")])
def test_the_account_is_said_only_when_the_site_says_it(page, world, bar, who):
    con, _ = world
    tid, js = page()
    js(f"document.body.insertAdjacentHTML('afterbegin', {json.dumps(bar)})")
    signing.prepare(con, tid)
    con.commit()
    assert signing.shown(row(con, tid))["who"] == who


def test_another_account_is_never_signed_for(page, world):
    con, _ = world
    tid, js = page()
    js(f"document.body.insertAdjacentHTML('afterbegin', {json.dumps(X_BAR.format('headcoin'))})")
    signing.prepare(con, tid)
    con.commit()
    js("document.querySelector('[data-testid^=UserAvatar]').dataset.testid = 'UserAvatar-Container-mehdi'")
    sign(con, tid)
    assert js("window.sent") == [] and con.execute("select outcome from signatures").fetchone()[0] == "changed"
    assert signing.shown(row(con, tid))["who"] == "@mehdi"   # shown again, with the account it has now


def test_the_wrong_account_is_never_signed_from_the_list(page, world, monkeypatch):
    from browsie import logins
    con, _ = world
    tid, js = page()
    js("document.body.insertAdjacentHTML('afterbegin', '<header><span>Signed in as @lea_cooks</span></header>')")
    monkeypatch.setattr(service, "site_of", lambda url: "clipfeed.test")
    logins.note(con, "demo", "clipfeed.test", "@lea_laughs", "said")
    why = signing.prepare(con, tid)
    con.commit()
    assert "signed in as @lea_cooks, not @lea_laughs" in why and not row(con, tid)["seal"]
    logins.note(con, "demo", "clipfeed.test", "@lea_cooks", "human")
    assert signing.prepare(con, tid) == "" and signing.shown(row(con, tid))["who"] == "@lea_cooks"


def test_a_text_that_left_the_page_is_never_signed_empty(world, page):
    """Karim, 31/12/2026: posted by hand on the page itself, then « Sign » twice: the second one sent an empty post."""
    con, _ = world
    tid, js = page()
    js("document.querySelectorAll('textarea').forEach((x) => { x.value = '' }); document.querySelectorAll('[contenteditable]').forEach((x) => { x.textContent = '' })")
    signing.request(con, tid, signing.shown(row(con, tid))["seen"], "Telegram")
    signing.run(tid)
    t = row(con, tid)
    assert js("window.sent") == [] and outcome(con) == "emptied" and "may already be sent" in t["detail"]
    assert signing.shown(t) is None   # nothing left to sign from the list


def test_the_button_says_what_it_does_in_plain_words():
    say = signing.approve_label
    assert say("Post") == "Approve and post" and say(" Buy ") == "Approve and buy"
    assert say("Publier") == "Approve and press “Publier”"   # the site's own word is quoted, never bent into a sentence
    assert say("Place the order and pay 1,250.00 EUR every month") == "Approve"
