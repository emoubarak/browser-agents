"""The phone take-over page (remote.py) against a stand-in for the blocked tab's CDP connection: the token guards it,
a tap is a click at the right place in the emulated phone screen, typing goes to the page, "Done" and
"Skip" (human.actions' words: the tests read them from there, never hard-code them) put the task back to en_cours, and the
emulated size goes when the page is done with. Then the audit of 2026-10-10 (R1-R9): the page says what to do, one device drives
at a time, an ended task shows an English page, errors are English, a draft is never dragged, a lone tap waits for a possible double
tap (the JS run in node)."""
import html as htmllib
import io
import base64
import json
import re
import shutil
import subprocess
import threading
import time
from types import SimpleNamespace
import urllib.error
import urllib.request

import pytest

from browsie import human, phone, remote, service

IDENT = phone.profile(*phone.brands_of('Chrome/158.0.8127.36'), '158')


@pytest.fixture(autouse=True)
def stealth_on(monkeypatch):
    """The phone take-over claims an Android browser only in stealth mode (opt-in)."""
    monkeypatch.setenv("STEALTH", "1")


class FakeCDP:
    def __init__(self, *a, **k):
        self.calls, self.closed = [], False
        self.sock, self._timeout = SimpleNamespace(settimeout=lambda t: None), 20
        self.watch, self.events = set(), []
        self.ctl = {}   # a piece of a jevCtl call → the JSON text it answers ("null": no control); an unlisted call answers "null"

    def wait(self, method, timeout=10):
        raise OSError(f"no {method} within {timeout:g} s")

    def call(self, method, **params):
        self.calls.append((method, params))
        if method == "Page.captureScreenshot":
            return {"data": "/9j/"}   # a JPEG's first bytes, base64
        if method == "Page.getFrameTree":
            return {"frameTree": {"frame": {"id": "F"}}}
        if method == "Page.createIsolatedWorld":
            return {"executionContextId": 5}
        if method == "Runtime.evaluate" and params.get("contextId") == 5:
            expr = params["expression"]
            if "self.jevCtl = {" in expr:
                return {}   # the script itself, put in the world
            for key, answer in self.ctl.items():
                if key in expr:
                    return {"result": {"value": answer(expr) if callable(answer) else answer}}
            return {"result": {"value": "null"}}
        return {}

    def close(self):
        self.closed = True


REAL_SCREEN = remote.screen


@pytest.fixture
def page(tmpdb, tmp_path, monkeypatch):
    monkeypatch.setattr(remote, "TOKENS", tmp_path / "handoff")
    fake = FakeCDP()
    monkeypatch.setattr(remote, "CDP", lambda *a, **k: fake)
    monkeypatch.setattr(remote, "blocked_tab", lambda con, t, revive=True: (9301, "T1"))
    monkeypatch.setattr(remote, "screen", lambda t: "http://127.0.0.1:1/?embed=1")   # nor its Neko
    monkeypatch.setattr(phone, "ua_profile", lambda c, port: IDENT)   # the worker's Chrome is not there: a fixed Android identity
    remote.SESSIONS.clear()
    remote.TR_MODE.clear()
    remote.HOLDERS.clear()   # task ids repeat from one test to the next: a device of an earlier test never holds this one
    service._insert(tmpdb, "pro")
    tmpdb.commit()
    tid = service.add_task(tmpdb, "pro", "prix sur ebay", ["ebay.de"])
    tmpdb.execute("update tasks set status='login', detail='sur https://signin.ebay.de/x' where id=?", (tid,))
    tmpdb.commit()
    srv = remote.ThreadingHTTPServer(("127.0.0.1", 0), remote.Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}/h/{tid}/{remote.token(tid)}"
    yield tid, base, fake
    srv.shutdown()
    remote.SESSIONS.clear()


def esc(text):
    """A text as remote.py puts it in the page's HTML."""
    return htmllib.escape(text, quote=True)


def acts(tmpdb, tid):
    """What human.actions says for the task as it is now: the page's sentence and button words come from there (human.py is not this
    file's: no word of it is hard-coded in these tests)."""
    return remote.actions(tmpdb.execute("select * from tasks where id=?", (tid,)).fetchone())


def call(url, body=None):
    req = urllib.request.Request(url, json.dumps(body).encode() if body is not None else None,
                                 {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def test_a_wrong_token_sees_nothing(page):
    tid, base, _ = page
    assert call(base.rsplit("/", 1)[0] + "/wrongtoken")[0] == 404
    status, html = call(base)
    assert status == 200 and 'id="done"' in html.decode() and "Skip this step" in html.decode() and 'lang="en"' in html.decode()


def test_the_tab_gets_the_phone_size_and_a_tap_clicks_there(page):
    tid, base, fake = page
    status, img = call(base + "/shot?w=400&h=800&dpr=3")
    assert status == 200 and img.startswith(b"\xff\xd8")
    size = [p for m, p in fake.calls if m == "Emulation.setDeviceMetricsOverride"][0]
    assert size == {"width": 400, "height": 800, "deviceScaleFactor": 2.0, "mobile": True,   # dpr capped, a portrait screen
                    "screenOrientation": {"type": "portraitPrimary", "angle": 0}}
    # and the browser of a phone (issue #80): an Android User-Agent with its hints, touch, cores
    assert ("Emulation.setUserAgentOverride", IDENT) in fake.calls
    assert ("Emulation.setTouchEmulationEnabled", {"enabled": True, "maxTouchPoints": 5}) in fake.calls
    assert ("Emulation.setHardwareConcurrencyOverride", {"hardwareConcurrency": 8}) in fake.calls
    call(base + "/tap", {"x": 0.5, "y": 0.25})   # a finger: touchstart then touchend at the same place (no mouse)
    touches = [p for m, p in fake.calls if m == "Input.dispatchTouchEvent"]
    assert touches == [{"type": "touchStart", "touchPoints": [{"x": 200.0, "y": 200.0}]}, {"type": "touchEnd", "touchPoints": []}]
    assert not [1 for m, p in fake.calls if m == "Input.dispatchMouseEvent" and p["type"] == "mousePressed"]
    call(base + "/type", {"text": "moi@exemple.fr"})
    call(base + "/key", {"key": "Enter"})
    assert ("Input.insertText", {"text": "moi@exemple.fr"}) in fake.calls
    assert any(m == "Input.dispatchKeyEvent" and p.get("key") == "Enter" for m, p in fake.calls)


def test_done_resumes_the_task_and_gives_the_desktop_back(page, tmpdb):
    tid, base, fake = page
    call(base + "/shot?w=390&h=700&dpr=2")
    status, body = call(base + "/done", {})
    assert status == 200 and json.loads(body)["ok"]
    t = tmpdb.execute("select status, detail from tasks where id=?", (tid,)).fetchone()
    assert t["status"] == "en_cours" and t["detail"] and t["detail"] != "sur https://signin.ebay.de/x"   # says what was done by hand
    assert ("Emulation.clearDeviceMetricsOverride", {}) in fake.calls and fake.closed
    assert call(base + "/shot?w=390&h=700&dpr=2")[0] == 409   # nothing to do any more


def test_ignore_goes_on_without_the_site(page, tmpdb, tmp_path, monkeypatch):
    from browsie import telegram
    monkeypatch.setattr(telegram, "SHARED", tmp_path)
    tid, base, _ = page
    assert call(base + "/ignore", {})[0] == 200
    assert tmpdb.execute("select status from tasks where id=?", (tid,)).fetchone()[0] == "en_cours"
    assert telegram.ignored_sites(tid) == {"ebay.de"}


def test_a_valider_waits_here_too_and_done_ends_it(page, tmpdb):
    tid, base, fake = page
    tmpdb.execute("update tasks set status='a_valider', detail='post prêt' where id=?", (tid,))
    tmpdb.commit()
    status, html = call(base)
    assert status == 200 and 'SKIP = "1"' in html.decode()   # « Ignorer »: the click will not be made
    assert json.loads(call(base + "/state")[1])["waiting"]
    status, body = call(base + "/done", {})
    assert status == 200 and json.loads(body)["message"]
    assert tmpdb.execute("select wish from tasks where id=?", (tid,)).fetchone()[0] == "termine"   # the host ends it


def test_a_valider_names_the_sites_own_button_never_posted(page, tmpdb):
    """A form, a listing or a cart is not a post: the button says « Done », the sentence and the question name the click the IA left (`--click`)."""
    tid, base, _ = page
    set_status(tmpdb, tid, "a_valider", "Formulaire rempli. Reste : cocher I AGREE, puis Submit.")
    html = call(base)[1].decode()
    assert "posté" not in html.lower() and "posted" not in html.lower() and "publie-le" not in html
    plain = acts(tmpdb, tid)
    assert f">{esc(plain['done'])}</button>" in html and esc(plain["todo"]) in html and "Add my Site" not in plain["todo"]
    assert "Reste : cocher I AGREE, puis Submit." in html   # the IA's list of what is left, in full
    tmpdb.execute("update tasks set final_click='Add my Site' where id=?", (tid,))
    tmpdb.commit()
    html = call(base)[1].decode()
    named = acts(tmpdb, tid)
    assert named["done"] == "Done" and "Add my Site" in named["todo"] and "Add my Site" in named["confirm"]   # the site's own label
    assert f">{esc(named['done'])}</button>" in html and esc(named["todo"]) in html
    status, body = call(base + "/done", {})
    assert status == 200 and "add my site" in json.loads(body)["message"].lower()
    assert tmpdb.execute("select result from tasks where id=?", (tid,)).fetchone()[0]   # a result that says what the human did


def test_send_back_gives_the_page_to_the_ia_with_the_text(page, tmpdb):
    """"Hand back to the AI": an instruction, the task en_cours again (no "Done" left while the AI reworks it)."""
    tid, base, _ = page
    set_status(tmpdb, tid, "a_valider", "annonce prête")
    html = call(base)[1].decode()
    assert 'BACK = "1"' in html and html.count("Can't do it</button>") == 3   # beside « Done » (thumb, bar) and in the details
    assert call(base + "/back", {"text": "  "})[0] == 409   # an empty text is refused, nothing changes
    assert tmpdb.execute("select status from tasks where id=?", (tid,)).fetchone()[0] == "a_valider"
    status, body = call(base + "/back", {"text": "mets la catégorie Maison"})
    assert status == 200 and json.loads(body)["message"]
    t = tmpdb.execute("select status, detail, followup, launch from tasks where id=?", (tid,)).fetchone()
    assert t[0] == "en_cours" and "mets la catégorie Maison" in t[1] and t[2] == "mets la catégorie Maison" and t[3] == "demandee"
    assert call(base + "/done", {})[0] == 409   # nothing to finish any more: the IA has it


def test_cant_do_it_tells_the_ai_why_and_not_to_ask_again(page, tmpdb):
    tid, base, _ = page
    html = call(base)[1].decode()
    reasons = json.loads(re.search(r"const REASONS = (\[.*?\]);", html).group(1))
    assert "I don't have the password" in reasons
    room = int(re.search(r'id="backtext" maxlength="(\d+)"', html).group(1))
    assert room + max(len(human._cannot({"status": s, "detail": "on https://signin.ebay.de/x", "final_click": "x" * 80, "sites": "[]", "identity": "pro"}, ""))
                      for s in ("login", "a_valider")) <= service.FOLLOWUP_MAX   # the longest text still goes
    assert call(base + "/back", {"text": " ", "cant": 1})[0] == 409
    assert call(base + "/back", {"text": reasons[0], "cant": 1})[0] == 200
    t = tmpdb.execute("select status, detail, followup from tasks where id=?", (tid,)).fetchone()
    assert t[0] == "en_cours" and t[1] == "not done by you (login): I don't have the password"
    assert "could not do this step (login on ebay.de). Their words: I don't have the password. " in t[2] and "Do not ask for the same step again" in t[2]


def test_cant_do_it_on_a_final_click_never_claims_it_was_not_made(page, tmpdb):
    tid, base, _ = page
    set_status(tmpdb, tid, "a_valider", "annonce prête")
    tmpdb.execute("update tasks set final_click='Post' where id=?", (tid,))
    tmpdb.commit()
    assert "<span>Check it, press “Post”, then tap Done</span>" in call(base)[1].decode()
    assert call(base + "/back", {"text": "I don't want to send this", "cant": 1})[0] == 200
    said = tmpdb.execute("select followup from tasks where id=?", (tid,)).fetchone()[0]
    assert "stopped at the final click (“Post”)" in said and "I don't want to send this." in said
    assert "may have been made all the same" in said and "nothing was sent" not in said   # it can be pressed, then « Can't do it »


def test_the_full_browser_opens_once_neko_answers_with_the_password_of_now(page, tmpdb, tmp_path, monkeypatch):
    """Neko comes up a second after the browser, and an older agent's first restart gives its screen a new password."""
    import http.server
    import threading
    from browsie import runtime
    monkeypatch.setattr(remote, "screen", REAL_SCREEN)
    monkeypatch.setattr(runtime, "DATA", tmp_path)
    tid, base, _ = page
    sock = http.server.HTTPServer(("127.0.0.1", 0), type("H", (http.server.BaseHTTPRequestHandler,), {
        "do_GET": lambda s: (s.send_response(200), s.end_headers()), "log_message": lambda *a: None}))
    port = sock.server_address[1]
    sock.server_close()
    t = tmpdb.execute("select * from tasks where id=?", (tid,)).fetchone()
    tmpdb.execute("update identities set novnc_port=? where name=?", (port, remote.worker_of(t)))
    tmpdb.commit()
    assert remote.screen(t, wait=0.3) == ""          # nothing answers: not opened on a dead address
    seen = []
    th = threading.Thread(target=lambda: seen.append(remote.screen(t, wait=5)))
    th.start()
    time.sleep(0.4)
    folder = tmp_path / "neko"
    folder.mkdir()
    (folder / str(port)).write_text("fresh-one")
    srv = http.server.HTTPServer(("127.0.0.1", port), sock.RequestHandlerClass)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        th.join(6)
        assert "pwd=fresh-one&" in seen[0]
        assert "pwd=fresh-one&" in json.loads(call(base + "/neko")[1])["url"]
    finally:
        srv.shutdown()


def test_send_back_forgets_the_click_and_refuses_while_ending(page, tmpdb):
    tid, base, _ = page
    set_status(tmpdb, tid, "a_valider", "annonce prête")
    tmpdb.execute("update tasks set final_click='Post', wish='termine' where id=?", (tid,))
    tmpdb.commit()
    status, body = call(base + "/back", {"text": "refais"})
    err = json.loads(body)["error"]
    assert status == 409 and err.endswith(".") and not err.endswith("..") and err[0].isupper()   # the refusal's text, one full stop
    assert tmpdb.execute("select status from tasks where id=?", (tid,)).fetchone()[0] == "a_valider"   # nothing changed
    tmpdb.execute("update tasks set wish='' where id=?", (tid,))
    tmpdb.commit()
    assert call(base + "/back", {"text": "refais"})[0] == 200
    assert tmpdb.execute("select final_click from tasks where id=?", (tid,)).fetchone()[0] == ""   # the next a_valider names its own

def test_the_pc_brings_the_tab_to_the_front_and_clears_the_phone_size(page):
    tid, base, fake = page
    call(base + "/shot?w=390&h=700&dpr=2")   # a phone had the page: the tab is phone-sized
    status, body = call(base + "/neko")
    assert status == 200 and json.loads(body)["ok"]
    names = [m for m, _ in fake.calls]
    assert names.index("Emulation.clearDeviceMetricsOverride") > names.index("Emulation.setDeviceMetricsOverride")
    assert names[-3:] == ["Emulation.setDeviceMetricsOverride", "Emulation.clearDeviceMetricsOverride", "Page.bringToFront"]
    assert fake.calls[-3][1]["width"] == 0 and fake.closed   # a "no override" first: a size left by a dead connection goes too
    assert not remote.SESSIONS   # the phone's session is gone: the agent (and Neko) see the desktop size


def test_a_draft_keeps_its_desktop_size_on_the_phone(page, tmpdb):
    tid, base, fake = page
    tmpdb.execute("update tasks set status='a_valider' where id=?", (tid,))
    tmpdb.commit()
    assert call(base + "/shot?w=390&h=700&dpr=2")[0] == 200
    assert not any(m == "Emulation.setDeviceMetricsOverride" for m, _ in fake.calls)   # X drops its drafts on a relayout
    call(base + "/done", {})
    assert not any(m == "Emulation.setDeviceMetricsOverride" for m, _ in fake.calls)


def test_a_touch_on_a_draft_is_mapped_by_the_capture_not_the_page(page, tmpdb, monkeypatch):
    """A jev step leaves the page laid out at 1120 x 780 inside a 1440 x 813 window and the capture is the whole window: mapped by the
    page's size, a touch landed up to a quarter of the screen away (2026-12-30)."""
    tid, base, fake = page
    tmpdb.execute("update tasks set status='a_valider' where id=?", (tid,))
    tmpdb.commit()
    jpeg = b"\xff\xd8\xff\xc0\x00\x0b\x08" + (813).to_bytes(2, "big") + (1440).to_bytes(2, "big") + b"\x01\x01\x11\x00"
    plain = fake.call

    def small_page(method, **params):
        if method == "Page.captureScreenshot":
            return {"data": base64.b64encode(jpeg).decode()}
        if method == "Runtime.evaluate" and params.get("expression") == "[innerWidth, innerHeight]":
            return {"result": {"value": [1120, 780]}}
        return plain(method, **params)

    monkeypatch.setattr(fake, "call", small_page)
    assert call(base + "/shot?w=390&h=700&dpr=2")[0] == 200
    assert call(base + "/tap", {"x": 0.5, "y": 0.5})[0] == 200
    pressed = [p for m, p in fake.calls if m == "Input.dispatchMouseEvent" and p["type"] == "mousePressed"]
    assert [(p["x"], p["y"]) for p in pressed] == [(720.0, 406.5)]


# ---- the audit of 2026-10-10 --------------------------------------------------------------------------------------

def set_status(tmpdb, tid, status, detail=""):
    tmpdb.execute("update tasks set status=?, detail=? where id=?", (status, detail, tid))
    tmpdb.commit()


def test_the_page_says_what_to_do_and_where(page, tmpdb):
    tid, base, _ = page
    html = call(base)[1].decode()
    login = acts(tmpdb, tid)
    assert esc(login["todo"]) in html and "ebay.de" in login["todo"] and 'id="statusfr">Login needed</span>' in html   # R3
    assert "sur https://signin.ebay.de/x" in html                        # the detail, never shown before
    assert "password manager" in html and 'id="todo"' in html and '<div id="pwhelp"><h3>Passwords</h3>' in html   # R7: the login hint, in the task details sheet
    assert 'autocomplete="on" inputmode="text"' in html
    # the bar of 2026-11-21: the site and the state in one word; one line of instruction that stays; the rest in the details
    assert '<strong id="site">ebay.de</strong><span id="state">Login</span>' in html
    assert 'title="Task details"><span>Sign in, then tap I&#x27;m signed in</span></button>' in html   # above the page, for as long as it is open
    assert "interactive-widget=resizes-content" in html   # the keyboard shrinks the page: the sheets stay above it
    set_status(tmpdb, tid, "2fa", "code 2FA demandé sur https://www.ebay.de/2fa")
    html = call(base)[1].decode()
    assert 'autocomplete="one-time-code" inputmode="numeric"' in html and esc(acts(tmpdb, tid)["todo"]) in html   # R7
    assert 'id="statusfr">2FA code</span>' in html
    set_status(tmpdb, tid, "a_valider", "post prêt")
    tmpdb.execute("update tasks set sites='[\"x.com\"]' where id=?", (tid,))
    tmpdb.commit()
    html = call(base)[1].decode()
    assert esc(acts(tmpdb, tid)["todo"]) in html and 'id="statusfr">Ready to send</span>' in html
    set_status(tmpdb, tid, "bloque", "site bloqué sur https://www.leboncoin.fr/x")
    html = call(base)[1].decode()
    blocked = acts(tmpdb, tid)
    assert esc(blocked["todo"]) in html and "leboncoin.fr" in blocked["todo"].lower() and 'id="statusfr">Site blocked</span>' in html


def test_bloque_can_be_ignored_too(page, tmpdb, tmp_path, monkeypatch):   # R8
    from browsie import telegram
    monkeypatch.setattr(telegram, "SHARED", tmp_path)
    tid, base, _ = page
    set_status(tmpdb, tid, "bloque", "site bloqué sur https://www.leboncoin.fr/x")
    assert 'SKIP = "1"' in call(base)[1].decode()
    status, body = call(base + "/ignore", {})
    assert status == 200 and json.loads(body)["message"]
    assert tmpdb.execute("select status from tasks where id=?", (tid,)).fetchone()[0] == "en_cours"
    assert telegram.ignored_sites(tid) == {"leboncoin.fr"}


def test_done_tells_where_to_follow_the_task(page, monkeypatch):   # R4
    from browsie import remote as r
    monkeypatch.setattr(r, "BACKOFFICE_PORT", 8090)
    monkeypatch.setenv("PUBLIC_BASE", "https://box.tail.ts.net")
    tid, base, _ = page
    html = call(base)[1].decode()
    assert "Tap again to finish" in html and "if (KEEP) confirmable(" in html and "Skip? Tap again" in html and 'id="ignore"' in html   # a confirmation, "Skip" a discreet link
    j = json.loads(call(base + "/done", {})[1])
    assert j["ok"] and j["office"] == f"https://box.tail.ts.net:8090/#tasks/{tid}"
    assert "no longer needs anything from you" in call(base)[1].decode()   # reloaded: the task went on, the page says so


def test_one_device_drives_at_a_time(page, tmpdb):   # R5
    tid, base, fake = page
    assert call(base + "/shot?w=390&h=700&dpr=2&c=phoneA")[0] == 200
    status, body = call(base + "/shot?w=1000&h=700&dpr=1&c=phoneB")
    assert status == 423 and json.loads(body)["held"]
    assert call(base + "/tap", {"x": 0.5, "y": 0.5, "c": "phoneB"})[0] == 423
    assert json.loads(call(base + "/state?c=phoneB")[1])["held"]
    assert call(base + "/neko?c=pc")[0] == 423                      # the PC no longer resets the phone's size
    assert len([p for m, p in fake.calls if m == "Emulation.setDeviceMetricsOverride"]) == 1   # B's size never applied
    assert call(base + "/shot?w=1000&h=700&dpr=1&c=phoneB&take=1")[0] == 200   # « Prendre la main ici »
    assert call(base + "/shot?w=390&h=700&dpr=2&c=phoneA")[0] == 423
    assert call(base + "/tap", {"x": 0.5, "y": 0.5, "c": "phoneB"})[0] == 200
    remote.HOLDERS[tid] = ("phoneB", 0)   # B gone for a while: A gets the page back without taking it
    assert call(base + "/shot?w=390&h=700&dpr=2&c=phoneA")[0] == 200
    assert call(base + "/done", {"c": "phoneB"})[0] == 200   # « C'est fait » works from any device
    assert tid not in remote.SESSIONS


def test_a_closing_page_lets_the_next_device_take_over_at_once(page):
    """Audit of 2026-11-22: after the phone's page closed, the PC fell on « Page already open on another device ». The closing page
    lets go (pagehide → /leave); only the device that holds the page can, and the timeout stays for a page that could not say."""
    tid, base, fake = page
    assert call(base + "/shot?w=390&h=700&dpr=2&c=phoneA")[0] == 200
    assert call(base + "/shot?w=1000&h=700&dpr=1&c=pcB")[0] == 423
    assert not json.loads(call(base + "/leave", {"c": "pcB"})[1])["ok"]   # another device cannot free it
    assert call(base + "/shot?w=1000&h=700&dpr=1&c=pcB")[0] == 423
    assert json.loads(call(base + "/leave", {"c": "phoneA"})[1])["ok"]
    assert call(base + "/shot?w=1000&h=700&dpr=1&c=pcB")[0] == 200
    html = call(base)[1].decode()
    assert 'addEventListener("pagehide"' in html and '"/leave"' in html


def test_the_main_button_stays_where_the_thumb_or_the_mouse_is_in_every_view(page):
    """Audit of 2026-11-22: « Done » was at the bottom in the phone view and in the bar in « PC version » on the same phone. Its place
    follows the input (a touch screen: the thumb), not the view."""
    tid, base, fake = page
    html = call(base)[1].decode()
    assert 'B.classList.toggle("thumb", matchMedia("(pointer:coarse)").matches)' in html   # the device's pointer, never the view
    assert "body:not(.thumb) #foot{display:none}" in html and "body:not(.thumb) #donetop,body:not(.thumb) #canttop:not([hidden]){display:inline-flex}" in html
    assert "body.pc #foot" not in html and "body.pc #donetop" not in html


def test_a_link_to_an_ended_or_deleted_task_is_an_english_page(page, tmpdb):   # R6
    tid, base, _ = page
    set_status(tmpdb, tid, "termine", "prix relevés")
    remote.forget(tid)
    status, body = call(base)
    assert status == 200 and "This task is finished" in body.decode() and f"#tasks/{tid}" in body.decode() and 'lang="en"' in body.decode()
    assert f"Task #{tid} (Done): nothing left to do here." in body.decode()   # the status as the page words it, never the stored value
    status, body = call(base + "/shot?w=390&h=700&dpr=2")
    assert status == 410 and json.loads(body)["gone"]
    assert call(base + "/done", {})[0] == 410
    assert call(base.rsplit("/", 1)[0] + "/other")[0] == 404   # a guessed token never shows a task, ended or not
    tmpdb.execute("delete from tasks where id=?", (tid,))
    tmpdb.commit()
    status, body = call(base)
    assert status == 410 and "This task has been deleted" in body.decode()
    assert json.loads(call(base + "/state")[1])["status"] == "supprimee"
    assert call(base + "/neko")[0] == 410 and call(base + "/tap", {"x": 0, "y": 0})[0] == 410


def test_a_wrong_token_on_a_waiting_task_still_says_nothing(page):
    tid, base, _ = page
    status, body = call(base.rsplit("/", 1)[0] + "/wrongtoken")
    assert status == 404 and body == b"not found"


def served_words(page_html: str) -> list[str]:
    """Everything a person can read on the served page: text nodes, title/aria-label/placeholder/alt attributes, the CSS `content:` texts
    and the string literals of the script (comments left out)."""
    from html.parser import HTMLParser

    class V(HTMLParser):
        def __init__(self):
            super().__init__()
            self.out, self.skip, self.script = [], 0, []

        def handle_starttag(self, tag, attrs):
            if tag in ("script", "style"):
                self.skip += 1
            self.out += [v for k, v in attrs if k in ("title", "aria-label", "placeholder", "alt") and v]

        def handle_endtag(self, tag):
            if tag in ("script", "style"):
                self.skip -= 1

        def handle_data(self, data):
            if self.skip:
                self.script.append(data)
            elif data.strip():
                self.out.append(data)

    v = V()
    v.feed(page_html)
    code = "\n".join(v.script)
    code = re.sub(r"/\*.*?\*/", "", code, flags=re.S)
    code = "\n".join(re.sub(r"(^|\s)//.*$", "", line) for line in code.splitlines())
    literals = re.findall(r'"((?:[^"\\\n]|\\.)*)"|\'((?:[^\'\\\n]|\\.)*)\'|`([^`]*)`', code)
    css = re.findall(r'content:"([^"]*)"', "\n".join(v.script))
    return v.out + css + [x for lit in literals for x in lit if x]


FRENCH_WORDS = {"le", "la", "les", "des", "une", "pour", "avec", "dans", "sur", "aucun", "tâche", "annuler", "traduire", "ignorer", "renvoyer",
                "réessayer", "erreur", "connexion", "chargement", "choisir", "fermer", "rechercher", "valider", "copier", "texte",
                "touche", "clavier", "ouvrir", "ouverture", "gestes", "copie", "colle", "choisi", "prévenu", "noté", "fait", "reprise"}


def test_the_served_page_is_english(page, tmpdb, monkeypatch):
    """Every text, attribute, CSS content and script string of the take-over page (with human.actions stubbed: its words are human.py's)."""
    tid, base, _ = page
    monkeypatch.setattr(remote, "actions", lambda t, site="": {"todo": "Sign in, then tap Done.", "done": "Done", "confirm": "", "skip": True,
                        "back": True, "skip_confirm": "The task goes on without this site.", "back_hint": "What is wrong", "nopage": False})
    tmpdb.execute("update tasks set goal='Prices on eBay', detail='on https://signin.ebay.de/x' where id=?", (tid,))
    tmpdb.commit()
    html = call(base)[1].decode()
    words = served_words(html)
    assert any("Can't do it" in w for w in words) and any("Tap to click" in w for w in words)   # the scan does read the page
    assert any("Tap again to finish" in w for w in words) and any("No text in the task" in w for w in words)   # ...its script strings and CSS texts too
    assert any(w == "Open the keyboard" for w in words) and any(w == "More actions" for w in words)   # ...and the bar's aria-labels and titles
    assert any("Pasted into the page" in w for w in words) and any("Translate into " in w for w in words)
    text = "\n".join(words)
    assert not re.search(r"[éèêàçùûôîœÉÀ«»]", text), re.findall(r".*[éèêàçùûôîœÉÀ«»].*", text)
    tokens = set(re.findall(r"[a-zà-ÿ_]+", text.lower()))   # a_valider, en_cours... are stored values, one token
    assert not (tokens & FRENCH_WORDS), tokens & FRENCH_WORDS
    assert '<html lang="en">' in html and "{{" not in html


def test_the_page_carries_the_status_words_for_the_statuses_it_hears_later(page):
    """`stop("Nothing left to do here: " + label(j.status))`: the stored value (termine, en_cours) never reaches the screen."""
    tid, base, _ = page
    html = call(base)[1].decode()
    m = re.search(r"const LABELS = (\{.*?\});", html)
    assert m and json.loads(m.group(1)) == remote.STATUS_FR
    assert remote.STATUS_FR["termine"] == "Done" and remote.STATUS_FR["a_valider"] == "Ready to send"


def test_the_bar_and_the_instruction_speak_english_for_every_human_step(page, tmpdb, monkeypatch):
    """The state word of the bar and the line above the page come from remote.py (STATE_WORD, HINT): English for each step the page serves."""
    tid, base, _ = page
    monkeypatch.setattr(remote, "actions", lambda t, site="": {"todo": "Do it.", "done": "Done", "confirm": "", "skip": True, "back": True,
                        "skip_confirm": "The task goes on without this site.", "back_hint": "What is wrong", "nopage": False})
    for status in ("login", "captcha", "2fa", "bloque", "a_valider"):
        set_status(tmpdb, tid, status, "on https://signin.ebay.de/x")
        html = call(base)[1].decode()
        assert f'<span id="state">{remote.STATE_WORD[status]}</span>' in html and f'<span>{esc(remote.HINT[status])}</span></button>' in html
        assert re.search(r"Done|Tap|Sign in|Solve|Enter the code|Get through|Check it", remote.HINT[status])
    for word in list(remote.STATE_WORD.values()) + list(remote.HINT.values()) + list(remote.STATUS_FR.values()):
        assert not re.search(r"[éèêàçùûôîœÉÀ«»]", word) and not (set(re.findall(r"[a-z]+", word.lower())) & FRENCH_WORDS), word


def test_the_journal_line_of_the_device_is_english_in_every_branch():
    assert remote.device_line({}) == "device: unknown browser"
    line = remote.device_line({"chrome": 130, "kb": 0, "vk": False})
    assert line == "device: Chrome 130, keyboard: the page did not shrink, no virtual keyboard API"
    assert remote.device_line({"kb": 300, "typed": 1, "relay_late": 2}) == "device: unknown browser, keyboard open, page shrunk by 300 px, phone keyboard used once, keyboard requested after the server's reply 2 times"


def test_errors_are_english_with_the_raw_text_aside(page):   # R9
    tid, base, fake = page
    def boom(method, **p):
        if method == "Page.captureScreenshot":
            raise OSError("CDP refused the WebSocket")
        return {}
    fake.call = boom
    status, body = call(base + "/shot?w=390&h=700&dpr=2")
    j = json.loads(body)
    assert status == 503 and j["error"] == "The task's browser is not responding." and j["raw"] == "CDP refused the WebSocket"
    assert remote.fr_error(OSError("no Page.captureScreenshot within 20 s")).startswith("The task's browser is taking too long")
    assert remote.fr_error(LookupError("the blocked page is no longer open")) == "the blocked page is no longer open"
    assert remote.fr_error(RuntimeError("weird")) == "The task's page is not responding."
    assert remote._error(LookupError("the blocked page is no longer open"))["error"] == "The blocked page is no longer open."   # the page adds "Retrying…"
    assert remote._error(LookupError("the blocked page is no longer open")).get("fatal") and not remote._error(OSError("CDP refused")).get("fatal")
    assert remote._error(OSError("CDP refused"))["error"] == "The task's browser is not responding."   # one full stop, never two
    assert call(base + "/tap", {"x": "abc"})[0] == 400 and "incomplete request" in call(base + "/tap", {})[1].decode()


def test_a_draft_is_never_dragged(page, tmpdb):   # R2, server side
    tid, base, fake = page
    set_status(tmpdb, tid, "a_valider", "post prêt")
    status, body = call(base + "/drag", {"points": [[0.1, 0.5], [0.9, 0.5]]})
    assert status == 409 and "draft" in json.loads(body)["error"]
    assert not any(m == "Input.dispatchMouseEvent" for m, _ in fake.calls)


def test_a_phone_left_alone_frees_the_tab_sooner():
    assert remote.IDLE_S == 120


def gestures_js() -> str:
    html = (remote.Path(remote.__file__).parent / "remote.html").read_text()
    m = re.search(r"// <gestures>(.*?)// </gestures>", html, re.S)
    assert m, "the gesture decisions are kept in a marked block"
    return m.group(1)


def test_gestures_in_the_page_are_the_ones_tested():
    js = gestures_js()
    html = (remote.Path(remote.__file__).parent / "remote.html").read_text()
    assert "TAP_MS = 280" in js
    assert "tapAt(p);" not in html.split("pointerup")[1]                                        # no click outside tapped() (R1)
    assert "tapped(p, zoom, tapAt, KEEP || shrunk() ? TAP_MS : 0)" in html   # a draft or a page shown scaled down waits, a phone page does not
    assert "const shrunk = () => FIELDS.z < 0.95 || shown() < 0.9;" in html          # scaled down: by the page's own zoom or by this screen
    assert "g.mode = gestureMode(dx, dy, Z.z, KEEP, !!FIELDS.cap, onCaptcha(g.pts[0]))" in html   # the draft (R2), a captcha, a finger on it


@pytest.mark.skipif(not shutil.which("node"), reason="node absent")
def test_a_small_move_between_press_and_release_is_still_a_click(tmp_path):   # #177, the JS itself
    script = gestures_js() + """
const g = (d, keep, cap) => mouseGesture(d, keep, cap);
console.log(JSON.stringify([
  g(0, true, false), g(8, true, false), g(30, true, false), g(31, true, false),   // a draft: a click up to 30 px, never a drag
  g(0, false, false), g(6, false, false), g(10, false, false), g(11, false, false),   // a page: a touchpad's drift is a click, a clear move a drag
  g(6, false, true), g(4, false, true),   // a captcha: a slider starts with a small move
]));
"""
    f = tmp_path / "m.js"
    f.write_text(script)
    out = subprocess.run(["node", str(f)], capture_output=True, text=True, timeout=20)
    assert out.returncode == 0, out.stderr
    assert json.loads(out.stdout) == ["click", "click", "click", "none", "click", "click", "click", "drag", "drag", "click"]


def test_the_pc_click_goes_where_the_button_went_down_and_is_always_shown():   # #177
    html = (remote.Path(remote.__file__).parent / "remote.html").read_text()
    assert "mouseGesture(Math.hypot(e.clientX - M.x, e.clientY - M.y), KEEP, onCaptcha(M.pts[0])) === \"drag\"" in html   # not a bare 5 px
    assert "const q = m.p;" in html and "tapAt(q, n);" in html          # the press point, with the marker, for a double click too
    assert "function refresh(ms)" in html and "if (busy) later = true;" in html and "if (later) { later = false; shot(); }" in html   # a click answered while a capture is out gets a capture after it
    assert 'refresh(action === "tap" ? 30 : 120)' in html                                         # a click's frame is asked for at once
    assert "const lost = !(\"sent\" in res);" in html and "clicks were not sent" in html       # a refused or lost click is said, not swallowed


def test_a_mouse_button_goes_down_with_buttons_1_like_a_real_mouse(page, tmpdb):   # #177, cause 4
    tid, base, fake = page
    call(base + "/shot?v=pc&w=1000&h=800&dpr=1")
    call(base + "/tap", {"x": 0.5, "y": 0.5, "v": "pc"})
    events = [p for m, p in fake.calls if m == "Input.dispatchMouseEvent" and p["type"] in ("mousePressed", "mouseReleased")]
    assert [(e["type"], e["buttons"]) for e in events] == [("mousePressed", 1), ("mouseReleased", 0)]


@pytest.mark.skipif(not shutil.which("node"), reason="node absent")
def test_a_lone_tap_waits_on_a_draft_and_goes_at_once_elsewhere(tmp_path):   # R1 and R2, the JS itself
    script = gestures_js() + """
const log = [];
const zoom = p => log.push("zoom"), click = p => log.push("click");
// R2: a sideways move drags a slider on a login/captcha page, pans on a draft; zoomed in it always pans
log.push(gestureMode(40, 5, 1, false), gestureMode(40, 5, 1, true), gestureMode(5, 40, 1, true), gestureMode(40, 5, 2.5, false));
// on a captcha a crooked sideways finger is still a drag; a clearly vertical one scrolls
log.push(gestureMode(20, 25, 1, false, true), gestureMode(20, 25, 1, false, false), gestureMode(10, 30, 1, false, true));
// zoomed in (a desktop page scaled down, then pinched): a finger that begins on the captcha and goes sideways drags its slider, a vertical
// one or one elsewhere moves the image; never on a draft
log.push(gestureMode(40, 8, 2.5, false, true, true), gestureMode(8, 40, 2.5, false, true, true), gestureMode(40, 8, 2.5, false, true, false), gestureMode(40, 8, 2.5, true, true, true));
// a phone page (wait 0): the tap goes at once, two taps are two clicks, as on a phone
log.push(tapped([0, 0, 1, 1], zoom, click, 0), tapped([0, 0, 1, 1], zoom, click, 0));
// R1, a draft kept at its desktop size (wait TAP_MS): two taps within TAP_MS are a zoom, never a click
log.push(tapped([0, 0, 1, 1], zoom, click, TAP_MS));
setTimeout(() => { log.push(tapped([0, 0, 1, 1], zoom, click, TAP_MS)); }, 100);
setTimeout(() => { log.push("after-double:" + log.filter(x => x === "click").length); }, 450);
// a lone tap on the draft: the click comes, after TAP_MS and not before
setTimeout(() => { tapped([0, 0, 2, 2], zoom, click, TAP_MS); }, 500);
setTimeout(() => { log.push("at+200:" + log.filter(x => x === "click").length); }, 700);
setTimeout(() => { log.push("at+400:" + log.filter(x => x === "click").length); console.log(JSON.stringify(log)); }, 900);
"""
    f = tmp_path / "g.js"
    f.write_text(script)
    out = subprocess.run(["node", str(f)], capture_output=True, text=True, timeout=20)
    assert out.returncode == 0, out.stderr
    log = json.loads(out.stdout)
    assert log[:4] == ["drag", "pan", "scroll", "pan"]
    assert log[4:7] == ["drag", "scroll", "scroll"]
    assert log[7:11] == ["drag", "pan", "pan", "pan"]
    log[4:11] = []
    assert log[4:8] == ["click", "click", "click", "click"]                    # the phone page: each tap clicked at once
    assert log[8:11] == ["wait", "zoom", "zoom"] and "after-double:4" in log   # the draft: the first half never clicked
    assert "at+200:4" in log and log[-1] == "at+400:5"


def test_a_reconnect_task_without_a_tab_gets_one_on_the_site(tmpdb, tmp_path, monkeypatch):   # B20
    """« Se reconnecter » from the back-office (no CDP there): the page opens the tab itself and records it."""
    from browsie import reconciler, service as svc
    monkeypatch.setattr(svc, "TABS_DIR", tmp_path / "tabs")
    monkeypatch.setattr(remote, "DATA", tmp_path)
    created = []

    class TabCDP(FakeCDP):
        def call(self, method, **params):
            self.calls.append((method, params))
            if method == "Target.createTarget":
                created.append(params["url"])
                return {"targetId": "NEW1"}
            return {}
    monkeypatch.setattr(remote, "CDP", lambda *a, **k: TabCDP())
    import io
    monkeypatch.setattr(urllib.request, "urlopen", lambda *a, **k: io.BytesIO(b'[{"id": "OTHER", "type": "page", "url": "about:blank"}]'))
    svc._insert(tmpdb, "pro")
    tmpdb.commit()
    tid = svc.add_task(tmpdb, "pro", "Se reconnecter à ebay.de", ["ebay.de"], shared=True)
    tmpdb.execute("update tasks set status='login', detail='connexion requise sur https://ebay.de/ : reconnexion demandée depuis le back-office' where id=?", (tid,))
    tmpdb.commit()
    t = tmpdb.execute("select * from tasks where id=?", (tid,)).fetchone()
    from browsie import reconciler
    reconciler._cookie_first.clear()
    monkeypatch.setattr(reconciler, "logged_in_sites", lambda port: ["ebay.de"])
    port, target = remote.blocked_tab(tmpdb, t)
    assert reconciler._cookie_first == {tid: True}   # read before the human signs in: a quick login still counts as new
    reconciler._cookie_first.clear()
    assert target == "NEW1" and created == ["https://ebay.de/"]
    assert json.loads((tmp_path / "tabs" / "pro.json").read_text()) == {"NEW1": tid}   # recorded as the task's tab
    # no URL in the detail: the site's root; any other step gets its page back too, except a prepared draft
    tmpdb.execute("update tasks set detail='connexion requise' where id=?", (tid,))
    tmpdb.commit()
    (tmp_path / "tabs" / "pro.json").unlink()
    assert remote.blocked_tab(tmpdb, tmpdb.execute("select * from tasks where id=?", (tid,)).fetchone())[1] == "NEW1" and created[-1] == "https://ebay.de/"
    tmpdb.execute("update tasks set status='captcha' where id=?", (tid,))
    tmpdb.commit()
    (tmp_path / "tabs" / "pro.json").unlink()
    row = lambda: tmpdb.execute("select * from tasks where id=?", (tid,)).fetchone()
    with pytest.raises(LookupError):
        remote.blocked_tab(tmpdb, row(), revive=False)   # the reconciler's own start never opens a page
    assert remote.blocked_tab(tmpdb, row())[1] == "NEW1"
    tmpdb.execute("update tasks set status='a_valider', detail='draft on https://ebay.de/sell' where id=?", (tid,))
    tmpdb.commit()
    (tmp_path / "tabs" / "pro.json").unlink()
    n = len(created)
    with pytest.raises(remote.DraftGone) as err:
        remote.blocked_tab(tmpdb, row())
    said = remote._error(err.value)
    assert said["fatal"] and said["draft"] and not said["nobrowser"] and len(created) == n
    remote.reopen(tid)   # the human asked for it
    assert created[-1] == "https://ebay.de/sell"


def test_a_browser_that_is_off_is_started_by_the_page(tmpdb, monkeypatch):
    """Take over on a sleeping agent: the page asks for its start and says it, instead of an empty browser."""
    def off(*a, **k):
        raise urllib.error.URLError(ConnectionRefusedError(111, "refused"))
    monkeypatch.setattr(urllib.request, "urlopen", off)
    remote._starting.clear()
    service._insert(tmpdb, "pro")
    tid = service.add_task(tmpdb, "pro", "Log back in to ebay.de", ["ebay.de"], shared=True)
    tmpdb.execute("update tasks set status='login' where id=?", (tid,))
    tmpdb.execute("update identities set desired='sleeping', observed='sleeping' where name='pro'")
    tmpdb.commit()
    row = tmpdb.execute("select * from tasks where id=?", (tid,)).fetchone()
    desired = lambda: tmpdb.execute("select desired from identities where name='pro'").fetchone()[0]
    with pytest.raises(OSError):
        remote.blocked_tab(tmpdb, row, revive=False)
    assert desired() == "sleeping"
    with pytest.raises(remote.Starting) as err:
        remote.blocked_tab(tmpdb, row)
    assert desired() == "running"
    said = remote._error(err.value)
    assert said["starting"] and "fatal" not in said and said["error"].startswith("Starting the browser.")
    remote._starting["pro"] = (time.time() - remote.START_MAX_S - 1, time.time())   # it never came: no endless promise
    with pytest.raises(OSError):
        remote.blocked_tab(tmpdb, row)
    remote._starting["pro"] = (time.time() - 9999, time.time() - 9000)   # an older start nobody waited for says nothing of this one
    with pytest.raises(remote.Starting):
        remote.blocked_tab(tmpdb, row)
    tmpdb.execute("update identities set desired='sleeping'")
    tmpdb.execute("update tasks set shared=0 where id=?", (tid,))   # its copy is gone: the profile's own browser is not its page's
    tmpdb.commit()
    with pytest.raises(LookupError):
        remote.blocked_tab(tmpdb, tmpdb.execute("select * from tasks where id=?", (tid,)).fetchone())
    assert desired() == "sleeping"
    tmpdb.execute("update identities set desired='deleted'")
    tmpdb.commit()
    with pytest.raises(LookupError) as gone:
        remote.blocked_tab(tmpdb, row)
    assert remote._error(gone.value)["nobrowser"]


def test_a_valider_with_no_page_shows_the_text_to_copy(page, tmpdb):
    """--no-page: nothing in the browser, so no screenshot loop: the result to copy and the "Done" button."""
    tid, base, _ = page
    from browsie import human
    set_status(tmpdb, tid, "a_valider", human.NO_PAGE + ", text to copy: the comment")   # the marker cli.py writes for --no-page
    tmpdb.execute("update tasks set result='Super config <b>!</b>' where id=?", (tid,))
    tmpdb.commit()
    html = call(base)[1].decode()
    assert 'NOPAGE = "1"' in html and "Super config &lt;b&gt;!&lt;/b&gt;" in html and "Copy the text" in html
    assert f">{esc(acts(tmpdb, tid)['done'])}</button>" in html


def test_ignore_a_final_click_sends_nothing_and_the_ia_goes_on(page, tmpdb):
    """"Skip" on a_valider: the task is en_cours again, the AI told not to make or ask for that click."""
    tid, base, _ = page
    set_status(tmpdb, tid, "a_valider", "annuaire 3 prêt")
    tmpdb.execute("update tasks set final_click='Submit' where id=?", (tid,))
    tmpdb.commit()
    status, body = call(base + "/ignore", {})
    assert status == 200 and "Submit" in json.loads(body)["message"]   # names the click that will not be made
    t = tmpdb.execute("select status, final_click, launch, wish from tasks where id=?", (tid,)).fetchone()
    assert (t[0], t[1], t[2], t[3]) == ("en_cours", "", "demandee", "")


def test_a_malformed_request_is_logged_without_a_traceback(capsys):
    """A scanner or TLS on the plain port: parse_request fails before path/command/headers exist (2026-11-02)."""
    h = remote.Handler.__new__(remote.Handler)
    h.log_message("code %d, message %s", 400, "Bad request version")
    assert "take-over: ?" in capsys.readouterr().out


# ---- the phone's browser and the translation (issue #80) ----

class FakeTranslator:
    """The tab's translator as the take-over page sees it: what it was started with, the mode it was told, when it was stopped."""
    made = []

    def __init__(self, port, target, mode="auto", asker=None):
        self.mode, self.stopped_when, self.info = mode, None, {"lang": "zh", "foreign": True, "on": True, "applied": 3, "pending": 0, "busy": False, "error": ""}
        self.key, self.asker, self.stopping = "k", asker or (lambda texts, source, key, mdl, timeout=0: (["FR " + t for t in texts], {"ms": 5, "cost": 0.0001, "in": 1, "out": 1})), threading.Event()
        self.stats = {"texts": 0, "calls": 0, "ms": 0, "cost": 0.0}
        FakeTranslator.made.append(self)

    def start(self):
        return self

    def set_mode(self, mode):
        self.mode = mode

    def snapshot(self):
        return {**self.info, "mode": self.mode, "model": "m"}

    def stop(self):
        from browsie import db
        con = db.connect()
        try:   # the agent is not back on the task yet: it is still waiting for the human
            self.stopped_when = con.execute("select status from tasks where id=1").fetchone()[0]
        finally:
            con.close()
        return {"texts": 74, "calls": 4, "ms": 9400, "cost": 0.0006, "pages": 1, "first": 2400, "error": "", "model": "deepseek/deepseek-v4.1-flash", "left": 0}


@pytest.fixture
def translated(page, monkeypatch):
    monkeypatch.setattr(remote, "translating", lambda: True)
    monkeypatch.setattr(remote.translate, "PageTranslator", FakeTranslator)
    FakeTranslator.made = []
    return page


def header_tr(url):
    req = urllib.request.Request(url)
    with urllib.request.urlopen(req, timeout=5) as r:
        return json.loads(r.headers["X-Tr"])


def test_each_frame_says_whether_the_page_is_translated(translated):
    tid, base, _ = translated
    tr = header_tr(base + "/shot?w=390&h=700&dpr=2")
    assert tr["lang"] == "zh" and tr["lang_name"] == "Chinese" and tr["on"] and tr["mode"] == "auto"   # what the bar says
    assert tr["into"] == "French"
    assert len(FakeTranslator.made) == 1                       # one translator for the tab, started after the mobile version loaded


def test_the_humans_choice_is_kept_and_reaches_the_translator(translated):
    tid, base, _ = translated
    call(base + "/shot?w=390&h=700&dpr=2")
    status, body = call(base + "/translate", {"mode": "off"})
    assert status == 200 and json.loads(body)["tr"]["mode"] == "off"
    assert FakeTranslator.made[0].mode == "off" and remote.TR_MODE[tid] == "off"
    assert call(base + "/translate", {"mode": "nonsense"})[0] == 400
    remote.drop(tid)
    call(base + "/shot?w=390&h=700&dpr=2")                     # the page is opened again (a second device): the choice holds
    assert FakeTranslator.made[1].mode == "off"


def test_done_gives_the_original_text_back_before_the_task_goes_on(translated, tmpdb):
    tid, base, _ = translated
    call(base + "/shot?w=390&h=700&dpr=2")
    assert call(base + "/done", {})[0] == 200
    assert FakeTranslator.made[0].stopped_when == "login"      # restored while the task still waits: the agent never reads translated text
    assert tmpdb.execute("select status from tasks where id=?", (tid,)).fetchone()[0] == "en_cours"
    note = [r[0] for r in tmpdb.execute("select message from events where task_id=? and kind='note'", (tid,))]
    assert any(m.startswith("Take-over on phone: ") and "translated from Chinese into French" in m and "74 texts" in m for m in note)   # reported on the task


def test_a_draft_to_validate_is_neither_mobile_nor_translated(translated, tmpdb):
    tid, base, fake = translated
    tmpdb.execute("update tasks set status='a_valider', detail='post prêt' where id=?", (tid,))
    tmpdb.commit()
    assert call(base + "/shot?w=390&h=700&dpr=2")[0] == 200
    assert not FakeTranslator.made                             # a draft is the user's own text
    assert not [m for m, _ in fake.calls if m in ("Emulation.setUserAgentOverride", "Emulation.setTouchEmulationEnabled", "Emulation.setDeviceMetricsOverride")]
    call(base + "/tap", {"x": 0.5, "y": 0.5})                  # desktop and mouse, as before
    assert any(m == "Input.dispatchMouseEvent" and p["type"] == "mousePressed" for m, p in fake.calls)
    assert not any(m == "Input.dispatchTouchEvent" for m, _ in fake.calls)


def test_a_slider_is_dragged_with_a_finger_on_the_phone(page):
    tid, base, fake = page
    phone_frame(fake, base, "w=400&h=800&dpr=2")
    status, _ = call(base + "/drag", {"points": [[0.1, 0.5], [0.3, 0.5], [0.6, 0.5], [0.9, 0.5]]})
    assert status == 200
    kinds = [p["type"] for m, p in fake.calls if m == "Input.dispatchTouchEvent"]
    assert kinds == ["touchStart", "touchMove", "touchMove", "touchMove", "touchEnd"]   # the touchmove a mobile slider listens to
    assert not any(m == "Input.dispatchMouseEvent" and p["type"] == "mousePressed" for m, p in fake.calls)


def test_a_browser_that_cannot_be_made_a_phone_still_shows_the_page_with_the_size_alone(page, monkeypatch):
    tid, base, fake = page

    def boom(c, port):
        raise OSError("no /json/version")

    monkeypatch.setattr(remote.phone, "ua_profile", boom)
    assert call(base + "/shot?w=400&h=800&dpr=2")[0] == 200
    call(base + "/tap", {"x": 0.5, "y": 0.5})
    assert any(m == "Input.dispatchMouseEvent" and p["type"] == "mousePressed" for m, p in fake.calls)   # as before: size + mouse
    assert not any(m == "Input.dispatchTouchEvent" for m, _ in fake.calls)


def test_neko_translates_the_tab_too_and_a_phone_takes_it_over(translated):
    tid, base, fake = translated
    assert json.loads(call(base + "/neko")[1])["ok"]
    s = remote.SESSIONS[tid]
    assert s.view == "neko" and s.cdp is None and FakeTranslator.made[0] is s.tr   # no emulation: only the translator is held
    assert header_tr(base + "/shot?w=390&h=700&dpr=2")["on"]                      # the phone page opened later
    assert FakeTranslator.made[0].stopped_when == "login" and remote.SESSIONS[tid].view == "phone"   # the PC's was stopped first
    assert len(FakeTranslator.made) == 2


def test_nothing_is_translated_when_translation_is_unavailable(page):
    tid, base, _ = page                                         # conftest: translate.available() says no (a local-only instance, no key)
    assert header_tr(base + "/shot?w=390&h=700&dpr=2") is None   # the page then shows no bar and no button
    assert json.loads(call(base + "/neko")[1])["ok"] and not remote.SESSIONS   # Neko as before: no session kept for nothing


def test_closing_during_the_first_layout_leaves_no_translator_behind(translated, monkeypatch):
    """Review of 2026-11-21: « C'est fait » (or the sweep) during the first frame. The session is closed under the lock the first layout
    holds, the translator that frame was about to start is never started: nothing translates the tab the agent has just got back."""
    tid, base, fake = translated
    inside, go = threading.Event(), threading.Event()

    def slow_identity(c, port):
        inside.set()
        go.wait(5)
        return IDENT

    monkeypatch.setattr(remote.phone, "ua_profile", slow_identity)
    shot = threading.Thread(target=lambda: call(base + "/shot?w=390&h=700&dpr=2"))
    shot.start()
    assert inside.wait(3)
    closer = threading.Thread(target=lambda: remote.drop(tid))
    closer.start()
    time.sleep(0.2)
    assert closer.is_alive()                                   # waiting for the lock the layout holds, not tearing the connection under it
    go.set()
    shot.join(5)
    closer.join(5)
    assert not FakeTranslator.made and tid not in remote.SESSIONS
    assert fake.closed and ("Emulation.clearDeviceMetricsOverride", {}) in fake.calls   # the tab got its own screen and browser back


def phone_frame(fake, base, size="w=448&h=800&dpr=2"):
    """The first frame of a phone page (it records the document then in the tab, doc0), then a page loaded after the phone's browser was
    put on (a link tapped during the take-over): its slider expects a finger."""
    fake.ctl["doc()"] = "1.0"
    call(base + "/shot?" + size)
    fake.ctl["doc()"] = "2.0"


def wide_page(fake, width=762, viewport=True):
    """The tab holds Taobao's 1688 login as measured on task 903 (2026-11-22): a layout `width` px wide, absolutely positioned and centred
    (left 50%, a negative margin), so a narrower screen cuts it on both sides; at its width or more, nothing is cut. controls.js layout()
    answers from the size the tab was last given."""
    def layout(expr):
        given = sizes(fake)
        w = given[-1]["width"] if given else 1920
        cut = max(0, width - w) / 2
        return json.dumps({"t0": 1.0, "href": "https://login.taobao.com/?redirect_url=x", "sw": w + cut, "cw": w, "iw": w, "left": -cut,
                           "resp": viewport})
    fake.ctl["layout()"] = layout


def sizes(fake):
    return [p for m, p in fake.calls if m == "Emulation.setDeviceMetricsOverride"]


def test_a_desktop_page_is_laid_out_at_its_own_width_with_the_desktop_browser(page, tmpdb):
    """Task 874 (2026-11-22, « la page taobao est cropped sur tel et pc, impossible de glisser dessus »): the 1688 login, 762 px, was laid
    out at the phone's 448 px and cut on both sides, its captcha at x = -117. A page built for a desktop now keeps the desktop browser
    it was loaded with (no User-Agent, no touch: its slider was set up for a mouse), is laid out at the width it needs, as tall as the
    phone's screen is for that width, scrollbars hidden, and every point lands in that layout."""
    tid, base, fake = page
    wide_page(fake)
    assert call(base + "/shot?w=448&h=874&dpr=3")[0] == 200
    last = sizes(fake)[-1]
    assert last == {"width": 762, "height": round(874 * 762 / 448), "deviceScaleFactor": phone.scale_for(448, 762, 2.0), "mobile": False}
    assert sizes(fake)[0]["mobile"] is True and sizes(fake)[0]["width"] == 448   # measured first on the phone's own screen
    names = [m for m, _ in fake.calls]
    assert "Emulation.setUserAgentOverride" not in names and "Emulation.setTouchEmulationEnabled" not in names
    assert ("Emulation.setScrollbarsHidden", {"hidden": True}) in fake.calls
    assert "Page.reload" not in names and "Page.navigate" not in names
    s = remote.SESSIONS[tid]
    assert s.desktop and not s.touch and s.size[:2] == (762, last["height"])
    fake.calls.clear()
    call(base + "/tap", {"x": 0.5, "y": 0.25})                 # a click in the 762 px layout, where the page is
    mouse = [(p["type"], p["x"], p["y"]) for m, p in fake.calls if m == "Input.dispatchMouseEvent"]
    assert mouse[1] == ("mousePressed", 381.0, last["height"] * 0.25) and touches(fake) == []
    fake.calls.clear()
    call(base + "/press", {"x": 0.05, "y": 0.5})                # a slider's handle near the left edge: a mouse drag
    call(base + "/move", {"pts": [[0.3, 0.5, 16], [0.6, 0.5, 16]]})
    call(base + "/release", {"x": 0.6, "y": 0.5})
    kinds = [p["type"] for m, p in fake.calls if m == "Input.dispatchMouseEvent"]
    assert kinds == ["mouseMoved", "mousePressed", "mouseMoved", "mouseMoved", "mouseReleased"] and touches(fake) == []
    remote.drop(tid)
    notes = [r[0] for r in tmpdb.execute("select message from events where task_id=? and kind='note'", (tid,))]
    assert any("desktop page laid out 762 px wide to show it whole on a 448 px screen" in n for n in notes)
    assert ("Emulation.setScrollbarsHidden", {"hidden": False}) in fake.calls and fake.closed   # everything given back


def test_the_pc_version_on_a_phone_lays_the_page_out_at_its_width_and_fills_the_screen(page):
    """« Version PC » on the phone (2026-11-22): the floor of 640 px cut the same login at x = -28, and the capture filled half the
    screen (640 wide, the screen's height). Now the page's own width, the height in the screen's proportions."""
    tid, base, fake = page
    wide_page(fake)
    call(base + "/shot?v=pc&w=448&h=826&dpr=3")
    assert sizes(fake)[0] == {"width": 448, "height": 826, "deviceScaleFactor": 2.0, "mobile": False}   # no floor any more
    assert sizes(fake)[-1]["width"] == 762 and sizes(fake)[-1]["height"] == round(826 * 762 / 448)
    assert ("Emulation.setScrollbarsHidden", {"hidden": True}) in fake.calls


def test_a_wide_pc_window_keeps_its_own_size_and_scrollbars(page):
    tid, base, fake = page
    wide_page(fake)
    for w in (800, 1440):
        remote.drop(tid)
        fake.calls.clear()
        call(base + f"/shot?v=pc&w={w}&h=850&dpr=1")
        assert sizes(fake) == [{"width": w, "height": 850, "deviceScaleFactor": 1.0, "mobile": False}]
        assert ("Emulation.setScrollbarsHidden", {"hidden": True}) not in fake.calls


def test_a_page_built_for_the_phone_gets_the_phones_browser_at_its_width(page):
    tid, base, fake = page
    fake.ctl["layout()"] = json.dumps({"href": "https://m.example/login", "sw": 448, "cw": 448, "iw": 448, "left": 0, "resp": True})
    call(base + "/shot?w=448&h=874&dpr=3")
    assert sizes(fake) == [{"width": 448, "height": 874, "deviceScaleFactor": 2.0, "mobile": True, "screenOrientation": {"type": "portraitPrimary", "angle": 0}}]
    assert ("Emulation.setUserAgentOverride", IDENT) in fake.calls and remote.SESSIONS[tid].touch
    fake.ctl["layout()"] = json.dumps({"href": "https://m.example/login", "sw": 448, "cw": 448, "iw": 448, "left": 0, "resp": False})
    remote.drop(tid)
    fake.calls.clear()
    call(base + "/shot?w=448&h=874&dpr=3")                     # no viewport that follows the device: a desktop page, even when it fits


def test_without_stealth_the_take_over_keeps_touch_but_no_phone_identity(page, monkeypatch):
    """Stealth is opt-in: off, a mobile take-over page gets touch input and the phone's screen, never a fake Android Chrome."""
    monkeypatch.delenv("STEALTH", raising=False)
    tid, base, fake = page
    fake.ctl["layout()"] = json.dumps({"href": "https://m.example/login", "sw": 448, "cw": 448, "iw": 448, "left": 0, "resp": True})
    call(base + "/shot?w=448&h=874&dpr=3")
    names = [m for m, _ in fake.calls]
    assert "Emulation.setUserAgentOverride" not in names and "Emulation.setHardwareConcurrencyOverride" not in names
    assert ("Emulation.setTouchEmulationEnabled", {"enabled": True, "maxTouchPoints": 5}) in fake.calls
    assert remote.SESSIONS[tid].touch


def test_a_desktop_page_on_a_phone_keeps_the_desktop_browser(page):
    tid, base, fake = page
    fake.ctl["layout()"] = json.dumps({"href": "https://m.example/login", "sw": 448, "cw": 448, "iw": 448, "left": 0, "resp": False})
    remote.drop(tid)
    fake.calls.clear()
    call(base + "/shot?w=448&h=874&dpr=3")                     # no viewport that follows the device: a desktop page, even when it fits
    assert remote.SESSIONS[tid].desktop and "Emulation.setUserAgentOverride" not in [m for m, _ in fake.calls]


def test_no_take_over_ever_loads_the_page_again(page, tmpdb):
    """The invariant of the mobile reload (never on a 2FA, a captcha or a blocked page) holds for every step now: nothing is loaded again
    (a reload lost what was typed: the +33 the user chose on task 874 came back as +86)."""
    tid, base, fake = page
    wide_page(fake)
    for status in remote.HUMAN:
        set_status(tmpdb, tid, status, "sur https://login.taobao.com/x")
        remote.drop(tid)
        call(base + "/shot?w=448&h=874&dpr=3")
        call(base + "/shot?v=pc&w=448&h=874&dpr=3")
    assert not [m for m, _ in fake.calls if m in ("Page.reload", "Page.navigate")]


def test_the_choice_is_made_again_from_the_tab_after_a_restart(page):
    """« Version mobile ou ordinateur » was kept in memory (MOBILE), lost at each restart of the service, then refused by the guesses. Now
    the page in the tab decides each time: a new session after a restart (sessions gone, connection cut) decides the same."""
    tid, base, fake = page
    wide_page(fake)
    call(base + "/shot?w=448&h=874&dpr=3")
    first = (remote.SESSIONS[tid].desktop, remote.SESSIONS[tid].size)
    remote.SESSIONS.clear()   # the reconciler restarted: nothing of the session is left
    remote.HOLDERS.clear()
    fake.calls.clear()
    call(base + "/shot?w=448&h=874&dpr=3")
    assert (remote.SESSIONS[tid].desktop, remote.SESSIONS[tid].size) == first and first[0] is True


def test_another_address_is_laid_out_again_and_nothing_moves_during_a_drag(page, monkeypatch):
    tid, base, fake = page
    wide_page(fake)
    monkeypatch.setattr(remote, "LAYOUT_S", 0)
    call(base + "/shot?w=448&h=874&dpr=3")
    assert remote.SESSIONS[tid].wide == 762
    call(base + "/press", {"x": 0.1, "y": 0.5})                 # a finger down on a slider: the page is never resized under it
    fake.ctl["layout()"] = json.dumps({"t0": 2.0, "href": "https://www.1688.com/", "sw": 448, "cw": 448, "iw": 448, "left": 0, "resp": True})
    fake.calls.clear()
    call(base + "/shot?w=448&h=874&dpr=3")
    assert sizes(fake) == []
    call(base + "/release", {"x": 0.9, "y": 0.5})
    call(base + "/shot?w=448&h=874&dpr=3")                     # the next page fits the phone's width: back to it
    assert sizes(fake)[-1]["width"] == 448 and remote.SESSIONS[tid].wide == 448


def test_a_taller_or_shorter_screen_keeps_the_width_the_page_has(page):
    """The phone's keyboard or the bar changes the screen's height: the page keeps its 762 px, never narrowed to 448 and widened again."""
    tid, base, fake = page
    wide_page(fake)
    call(base + "/shot?w=448&h=874&dpr=3")
    fake.calls.clear()
    call(base + "/shot?w=448&h=700&dpr=3")
    assert [p["width"] for p in sizes(fake)] == [762] and sizes(fake)[0]["height"] == round(700 * 762 / 448)


def test_a_page_whose_overflow_follows_the_screen_is_not_widened_for_nothing(page):
    tid, base, fake = page
    fake.ctl["layout()"] = lambda expr: json.dumps({"href": "x", "sw": sizes(fake)[-1]["width"] + 30, "cw": sizes(fake)[-1]["width"],
                                                    "iw": sizes(fake)[-1]["width"], "left": 0, "resp": True})
    call(base + "/shot?w=448&h=874&dpr=3")
    assert remote.SESSIONS[tid].wide == 448 and sizes(fake)[-1]["width"] == 448   # widening did not help: back to the best width


def test_tapping_c_est_fait_from_telegram_gives_the_tab_back_before_the_pilot(translated, tmpdb):
    """The other places (Telegram, back-office) call human.step_done, not the page's own handler: the hold goes first there too."""
    from browsie import human
    tid, base, _ = translated
    call(base + "/shot?w=390&h=700&dpr=2")
    assert FakeTranslator.made[0].stopped_when is None
    human.step_done(tmpdb, tid, "Telegram")
    assert FakeTranslator.made[0].stopped_when == "login"      # stopped while the task still waited: the agent never reads translated text
    assert tid not in remote.SESSIONS


def test_a_pc_journal_line_says_pc(translated, tmpdb):
    tid, base, _ = translated
    call(base + "/neko")
    remote.drop(tid)
    notes = [r[0] for r in tmpdb.execute("select message from events where task_id=? and kind='note'", (tid,))]
    assert any(m.startswith("Take-over on PC: ") for m in notes) and not any(m.startswith("Take-over on phone") for m in notes)


# ---- native controls (issue #84) ----

SELECT = {"id": 7, "kind": "select", "label": "", "current": 0,
          "options": [{"i": 0, "t": "+86 中国大陆", "g": "", "d": False}, {"i": 1, "t": "+33 法国", "g": "", "d": False}]}
INFO_SELECT = json.dumps({"id": 7, "kind": "select"})
INFO_LIST = json.dumps({"id": 8, "kind": "list"})
INFO_DATE = json.dumps({"id": 9, "kind": "date"})


def touches(fake):
    return [p["type"] for m, p in fake.calls if m == "Input.dispatchTouchEvent"]


def keys(fake):
    return [p["key"] for m, p in fake.calls if m == "Input.dispatchKeyEvent"]


def evals(fake, piece):
    return [p["expression"] for m, p in fake.calls if m == "Runtime.evaluate" and piece in p.get("expression", "")]


def test_a_touch_on_a_native_select_opens_the_sheet_and_is_not_sent_to_the_page(page):
    tid, base, fake = page
    call(base + "/shot?w=448&h=800&dpr=2")
    fake.ctl["hit("] = json.dumps(SELECT)
    status, body = call(base + "/tap", {"x": 0.07, "y": 0.22})
    assert status == 200 and json.loads(body)["control"] == SELECT
    assert touches(fake) == []                                  # the native list never opens: nobody could see it
    assert "hit(31.4, 176.0)" in evals(fake, "jevCtl.hit(")[0]  # the point of the touch, in the tab's own pixels
    names = [m for m, _ in fake.calls]
    assert "Page.createIsolatedWorld" in names and "Runtime.enable" not in names


def test_a_touch_on_a_file_field_is_not_sent_either(page):
    tid, base, fake = page
    call(base + "/shot?w=448&h=800&dpr=2")
    fake.ctl["hit("] = json.dumps({"id": 3, "kind": "file", "label": ""})
    assert json.loads(call(base + "/tap", {"x": 0.5, "y": 0.5})[1])["control"]["kind"] == "file"
    assert touches(fake) == []                                  # a chooser nobody can see freezes the worker's window


def test_a_touch_elsewhere_goes_to_the_page_and_a_control_that_takes_the_focus_opens_its_sheet(page):
    tid, base, fake = page
    call(base + "/shot?w=448&h=800&dpr=2")
    assert json.loads(call(base + "/tap", {"x": 0.5, "y": 0.5})[1]) == {"ok": True, "field": None}   # no text field: the keyboard closes
    assert touches(fake) == ["touchStart", "touchEnd"]          # nothing special under the finger: the touch as always
    fake.calls.clear()
    fake.ctl["activeId("] = "0"                                 # the site's own layer, on top of the select, focuses it
    fake.ctl["activeInfo("] = INFO_SELECT
    fake.ctl["active("] = json.dumps(SELECT)
    j = json.loads(call(base + "/tap", {"x": 0.5, "y": 0.5})[1])
    assert j["control"] == SELECT and touches(fake) == ["touchStart", "touchEnd"]   # the touch went, then the sheet opens
    fake.ctl["activeId("] = "7"                                 # already the focused one: no sheet again on every touch
    assert "control" not in json.loads(call(base + "/tap", {"x": 0.5, "y": 0.5})[1])


def test_a_field_with_suggestions_keeps_its_touch_and_offers_a_button(page):
    """Review of 2026-11-21: the touch on a datalist field used to be swallowed, so the phone's typing went to the previous field."""
    tid, base, fake = page
    call(base + "/shot?w=448&h=800&dpr=2")
    fake.ctl["activeId("] = "0"
    fake.ctl["activeInfo("] = INFO_LIST
    j = json.loads(call(base + "/tap", {"x": 0.5, "y": 0.5})[1])
    assert j == {"ok": True, "suggest": {"id": 8}, "field": None} and touches(fake) == ["touchStart", "touchEnd"]   # focused, so the keyboard types in it
    assert keys(fake) == []
    fake.ctl["describeId("] = json.dumps({"id": 8, "kind": "list", "value": "Par", "options": [{"v": "Paris", "t": "Paris, France"}]})
    j = json.loads(call(base + "/describe", {"id": 8})[1])
    assert j["ok"] and j["control"]["value"] == "Par"           # the button's sheet: the options and what is typed so far
    j = json.loads(call(base + "/key", {"key": "Tab"})[1])
    assert j.get("suggest") == {"id": 8}                        # Tab into it: the button too


def test_enter_opens_the_sheet_on_a_select_only_and_tab_into_a_select_opens_it(page):
    tid, base, fake = page
    call(base + "/shot?w=448&h=800&dpr=2")
    fake.ctl["activeInfo("] = INFO_SELECT
    fake.ctl["active("] = json.dumps(SELECT)
    j = json.loads(call(base + "/key", {"key": "Enter"})[1])
    assert j["control"] == SELECT and "Enter" not in keys(fake)  # Enter would open the invisible list
    fake.calls.clear()
    fake.ctl["activeInfo("] = INFO_DATE                         # on a date field Enter submits the form: sent as always
    assert "control" not in json.loads(call(base + "/key", {"key": "Enter"})[1]) and "Enter" in keys(fake)
    fake.calls.clear()
    fake.ctl["activeInfo("] = INFO_LIST
    assert "control" not in json.loads(call(base + "/key", {"key": "Enter"})[1]) and "Enter" in keys(fake)
    fake.calls.clear()
    fake.ctl["activeInfo("] = INFO_SELECT                       # Tab that brings the focus onto a select
    fake.ctl["activeId("] = "0"
    j = json.loads(call(base + "/key", {"key": "Tab"})[1])
    assert j["control"] == SELECT and keys(fake) == ["Tab", "Tab"]
    fake.calls.clear()
    fake.ctl["activeInfo("] = "null"
    assert "control" not in json.loads(call(base + "/key", {"key": "Enter"})[1]) and "Enter" in keys(fake)   # no control focused: as always


def test_the_choice_is_applied_in_the_tab_and_read_again(page):
    tid, base, fake = page
    call(base + "/shot?w=448&h=800&dpr=2")
    fake.ctl["apply("] = json.dumps({"ok": True, "index": 1, "text": "+33 法国", "value": "{}"})
    fake.ctl["read("] = json.dumps({"ok": True, "index": 1, "text": "+33 法国", "value": "{}"})
    j = json.loads(call(base + "/control", {"id": 7, "index": 1})[1])
    assert j == {"ok": True, "accepted": True, "kept": True, "text": "+33 法国", "value": "{}"}
    assert "apply(7, {\"index\": 1})" in evals(fake, "jevCtl.apply(")[0]
    fake.ctl["read("] = json.dumps({"ok": True, "index": 0, "text": "+86 中国大陆", "value": "{}"})   # the site put its old choice back
    j = json.loads(call(base + "/control", {"id": 7, "index": 1})[1])
    assert j["ok"] and j["accepted"] and j["kept"] is False and j["text"] == "+86 中国大陆"
    fake.ctl["apply("] = json.dumps({"ok": False, "error": "gone"})
    assert json.loads(call(base + "/control", {"id": 7, "index": 1})[1])["ok"] is False
    assert call(base + "/control", {"index": 1})[0] == 400                                          # no control named: refused


def test_what_the_browser_refuses_or_normalises_is_told_apart_from_what_the_site_reverts(page):
    tid, base, fake = page
    call(base + "/shot?w=448&h=800&dpr=2")
    fake.ctl["apply("] = json.dumps({"ok": True, "value": ""})   # a date the browser refused: its value stays empty
    fake.ctl["read("] = json.dumps({"ok": True, "value": ""})
    j = json.loads(call(base + "/control", {"id": 9, "value": "garbage"})[1])
    assert j["ok"] and j["accepted"] is False and j["kept"] is False
    fake.ctl["apply("] = json.dumps({"ok": True, "value": "#1e88e5"})   # a colour it took in lower case
    fake.ctl["read("] = json.dumps({"ok": True, "value": "#1e88e5"})
    j = json.loads(call(base + "/control", {"id": 9, "value": "#1E88E5"})[1])
    assert j["accepted"] and j["kept"]


def test_a_stale_context_is_never_injected_into_and_a_timeout_is_not_retried(page):
    """Review: context ids restart in each new renderer process, a cached one can be the SITE's own world, where the script must never go."""
    import socket
    tid, base, fake = page
    call(base + "/shot?w=448&h=800&dpr=2")
    s = remote.SESSIONS[tid]
    injected = []
    real = fake.call

    def call_(method, **p):
        if method == "Runtime.evaluate" and "self.jevCtl = {" in p.get("expression", ""):
            injected.append(p["contextId"])
        return real(method, **p)

    fake.call = call_
    s.ctl_ctx = 99                                              # cached from before a navigation
    seen = []
    fake.ctl["hit("] = lambda expr: None                        # the answer of a world where the script is missing (no value at all)
    s.ctl("hit(1, 1)")
    assert injected == [5] and s.ctl_ctx == 5                   # the world was made again first; the script went there, never into 99
    assert 99 not in injected
    def slow(expr):
        raise socket.timeout("timed out")
    fake.ctl["hit("] = slow
    n = len([1 for m, _ in fake.calls if m == "Runtime.evaluate"])
    status, _ = call(base + "/tap", {"x": 0.5, "y": 0.5})
    assert status == 503                                        # a timeout is the existing drop path, not two more tries of 20 s each
    assert len([1 for m, _ in fake.calls if m == "Runtime.evaluate"]) - n == 1


def test_a_control_that_cannot_be_asked_changes_nothing(page):
    """No answer or a stale context in the tab: the touch goes to the page as it always did."""
    tid, base, fake = page

    def gone(expr):
        raise OSError("Cannot find context with specified id")

    call(base + "/shot?w=448&h=800&dpr=2")
    fake.ctl["hit("] = gone
    status, body = call(base + "/tap", {"x": 0.5, "y": 0.5})
    assert status == 200 and "control" not in json.loads(body)
    assert touches(fake) == ["touchStart", "touchEnd"]


def test_escape_closes_a_native_list_left_open_only_while_it_is_open(page):
    """Task 874: the user's touch opened Chrome's invisible list; it kept the next touches. But Escape sent to a site closes its own modal:
    only a control that says it is open (`:open`) gets it, and nothing blurs it (blur fires the site's handlers)."""
    tid, base, fake = page
    fake.ctl["openActive("] = "true"
    call(base + "/shot?w=448&h=800&dpr=2")
    assert [(p["type"], p["key"]) for m, p in fake.calls if m == "Input.dispatchKeyEvent"] == [("keyDown", "Escape"), ("keyUp", "Escape")]
    assert not evals(fake, ".blur(")
    remote.drop(tid)
    fake.calls.clear()
    fake.ctl["openActive("] = "false"                           # a control focused in a modal, nothing open: the site hears nothing
    call(base + "/shot?w=448&h=800&dpr=2")
    assert keys(fake) == []


def test_a_draft_to_validate_gets_the_sheet_too(page, tmpdb):
    tid, base, fake = page
    tmpdb.execute("update tasks set status='a_valider', detail='post prêt' where id=?", (tid,))
    tmpdb.commit()
    call(base + "/shot?w=448&h=800&dpr=2")
    fake.ctl["hit("] = json.dumps(SELECT)
    assert json.loads(call(base + "/tap", {"x": 0.5, "y": 0.5})[1])["control"] == SELECT
    assert not any(m in ("Input.dispatchMouseEvent", "Input.dispatchTouchEvent") for m, _ in fake.calls)


def test_the_sheets_labels_come_back_in_french_only_while_the_page_is_translated(translated):
    tid, base, _ = translated
    call(base + "/shot?w=448&h=800&dpr=2")
    status, body = call(base + "/labels", {"texts": ["+86 中国大陆", "+33 法国", "+86 中国大陆", ""]})
    j = json.loads(body)
    assert status == 200 and j["labels"] == {"+86 中国大陆": "FR +86 中国大陆", "+33 法国": "FR +33 法国"}
    tr = FakeTranslator.made[0]
    assert tr.stats["texts"] == 2 and tr.stats["calls"] >= 1 and tr.stats["cost"] > 0   # counted in the journal line of the take-over
    tr.info["on"] = False                                       # « Voir l'original »: nothing leaves the machine
    assert json.loads(call(base + "/labels", {"texts": ["+33 法国"]})[1]) == {"labels": {}}


def test_no_labels_without_a_translator(page):
    tid, base, _ = page                                         # translation unavailable: the sheet shows the page's own words
    call(base + "/shot?w=448&h=800&dpr=2")
    assert json.loads(call(base + "/labels", {"texts": ["+33 法国"]})[1]) == {"labels": {}}


def test_another_device_cannot_choose_or_ask_labels(page):
    tid, base, fake = page
    assert call(base + "/shot?w=448&h=800&dpr=2&c=phoneA")[0] == 200
    assert call(base + "/control", {"id": 7, "index": 1, "c": "phoneB"})[0] == 423
    assert call(base + "/labels", {"texts": ["a"], "c": "phoneB"})[0] == 423
    assert call(base + "/describe", {"id": 7, "c": "phoneB"})[0] == 423
    assert not evals(fake, "jevCtl.apply(")


# ---- 2026-11-21: one page for the phone and the PC, the phone's own keyboard, the field map, what the phone measured ----

def key_events(fake):
    return [(p["type"], p["key"], p.get("modifiers", 0), p.get("text"), tuple(p.get("commands") or ())) for m, p in fake.calls if m == "Input.dispatchKeyEvent"]


def test_the_keyboard_goes_to_the_page_in_order(page):
    """The relay of the phone's keyboard and the PC's keys share one request: text as text (a capital, an accent, a word Gboard
    composed), Backspace as many times as asked, Enter as Enter."""
    tid, base, fake = page
    call(base + "/shot?w=448&h=800&dpr=2")
    fake.calls.clear()
    status, body = call(base + "/input", {"ops": [{"t": "Été"}, {"k": "Backspace", "n": 2}, {"t": "é"}, {"k": "Enter"}]})
    assert status == 200 and json.loads(body) == {"ok": True}
    seq = [(m, p.get("text") if m == "Input.insertText" else (p["type"], p["key"])) for m, p in fake.calls
           if m in ("Input.insertText", "Input.dispatchKeyEvent")]
    assert seq == [("Input.insertText", "Été"), ("Input.dispatchKeyEvent", ("keyDown", "Backspace")), ("Input.dispatchKeyEvent", ("keyUp", "Backspace")),
                   ("Input.dispatchKeyEvent", ("keyDown", "Backspace")), ("Input.dispatchKeyEvent", ("keyUp", "Backspace")),
                   ("Input.insertText", "é"), ("Input.dispatchKeyEvent", ("keyDown", "Enter")), ("Input.dispatchKeyEvent", ("keyUp", "Enter"))]
    assert key_events(fake)[-2][3] == "\r"                      # Enter types its line break (a form submits, a text area goes to the line)
    assert call(base + "/input", {"ops": [{"k": "F13"}]})[0] == 400   # an unknown key is refused, nothing sent


def test_a_password_manager_that_fills_the_relay_replaces_the_field_and_ctrl_c_copies_out(page):
    tid, base, fake = page
    call(base + "/shot?v=pc&w=1440&h=850&dpr=1")
    fake.calls.clear()
    call(base + "/input", {"v": "pc", "ops": [{"r": "s3cret"}]})
    assert key_events(fake)[0] == ("keyDown", "a", 2, None, ("selectAll",))   # the field's whole value first, then the text
    assert ("Input.insertText", {"text": "s3cret"}) in fake.calls
    fake.ctl["selection("] = json.dumps("612345678")
    j = json.loads(call(base + "/input", {"v": "pc", "ops": [{"k": "c", "m": 2}]})[1])
    assert j["copied"] == "612345678" and key_events(fake)[-2][4] == ("copy",)   # the worker's selection goes to the PC's clipboard


def test_enter_on_a_select_through_the_keyboard_opens_its_sheet_and_tab_reports_the_next_field(page):
    tid, base, fake = page
    call(base + "/shot?w=448&h=800&dpr=2")
    fake.ctl["activeInfo("] = INFO_SELECT
    fake.ctl["active("] = json.dumps(SELECT)
    fake.calls.clear()
    j = json.loads(call(base + "/input", {"ops": [{"k": "Enter"}]})[1])
    assert j["control"] == SELECT and keys(fake) == []          # Enter would open the invisible native list: the sheet instead
    del fake.ctl["activeInfo("], fake.ctl["active("]
    fake.ctl["field("] = json.dumps({"id": 3, "kind": "password", "ac": "current-password", "numeric": False, "rect": [0, 300, 200, 40]})
    j = json.loads(call(base + "/input", {"ops": [{"k": "Tab"}]})[1])
    assert j["field"]["kind"] == "password"                     # the relay becomes a password field: Gboard learns nothing, the manager can offer


def test_each_frame_says_where_the_text_fields_are_when_asked(page):
    tid, base, fake = page
    fake.ctl["fields("] = json.dumps({"f": [[61, 202, 325, 50, "t", "tel", "tel", 0, ""]], "a": None, "w": 448, "h": 760})
    with urllib.request.urlopen(base + "/shot?w=448&h=760&dpr=2&f=1", timeout=5) as r:
        got = json.loads(r.headers["X-Fields"])
    assert got["f"][0][4:7] == ["t", "tel", "tel"] and got["w"] == 448   # the phone opens its keyboard in the touch itself, without a round trip
    with urllib.request.urlopen(base + "/shot?w=448&h=760&dpr=2", timeout=5) as r:
        assert r.headers.get("X-Fields") is None                # not asked: not read


def test_a_pc_gets_the_same_page_at_its_window_size_with_the_mouse(page):
    """The same link on a PC: the tab at the window's size with the desktop browser (no User-Agent, no touch, no reload), the mouse
    clicks there, a double click counts 2, the wheel scrolls where the pointer is. Neko stays behind the menu."""
    tid, base, fake = page
    assert call(base + "/shot?v=pc&w=1440&h=850&dpr=1")[0] == 200
    names = [m for m, _ in fake.calls]
    sized = [p for m, p in fake.calls if m == "Emulation.setDeviceMetricsOverride"]
    assert sized == [{"width": 1440, "height": 850, "deviceScaleFactor": 1.0, "mobile": False}]
    assert "Emulation.setUserAgentOverride" not in names and "Emulation.setTouchEmulationEnabled" not in names and "Page.reload" not in names
    fake.calls.clear()
    call(base + "/tap", {"v": "pc", "x": 0.5, "y": 0.5})
    mouse = [(p["type"], p.get("clickCount"), p["x"], p["y"]) for m, p in fake.calls if m == "Input.dispatchMouseEvent"]
    assert mouse == [("mouseMoved", None, 720, 425), ("mousePressed", 1, 720, 425), ("mouseReleased", 1, 720, 425)] and touches(fake) == []
    fake.calls.clear()
    call(base + "/tap", {"v": "pc", "x": 0.5, "y": 0.5, "n": 2})   # the second click of a double click
    assert [(p["type"], p.get("clickCount")) for m, p in fake.calls if m == "Input.dispatchMouseEvent"] == [("mouseMoved", None), ("mousePressed", 2), ("mouseReleased", 2)]
    fake.calls.clear()
    call(base + "/wheel", {"v": "pc", "x": 0.25, "y": 0.5, "dy": 240})
    call(base + "/hover", {"v": "pc", "x": 0.1, "y": 0.1})
    assert [(p["type"], p["x"], p["y"], p.get("deltaY")) for m, p in fake.calls if m == "Input.dispatchMouseEvent"] == [
        ("mouseWheel", 360, 425, 240), ("mouseMoved", 144, 85, None)]
    call(base + "/shot?w=448&h=800&dpr=2")                     # the phone takes it: the PC's size goes first, then the phone's
    assert remote.SESSIONS[tid].view == "phone" and fake.calls[-1][0] == "Page.captureScreenshot"


def test_the_journal_says_what_the_phone_measured(page, tmpdb):
    """The real Pixel is not reachable from here: its own Chrome reports its version and its keyboard, and the line goes in the journal."""
    tid, base, fake = page
    call(base + "/shot?w=448&h=800&dpr=2")
    call(base + "/beacon", {"chrome": 157, "kb": 393, "vk": True, "evil": "x" * 9})
    call(base + "/done", {"device": {"typed": 3, "relay_late": 1}})
    line = [m for (m,) in tmpdb.execute("select message from events where task_id=? and kind='note'", (tid,))][-1]
    assert "device: Chrome 157, keyboard open, page shrunk by 393 px, virtual keyboard API available, phone keyboard used 3 times" in line
    assert "keyboard requested after the server's reply once" in line and "evil" not in line


def test_the_log_keeps_the_chrome_version_of_a_long_user_agent(capsys):
    h = remote.Handler.__new__(remote.Handler)
    h.path, h.command = "/h/5/secret-token/tap", "POST"
    h.headers = {"User-Agent": "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/157.0.0.0 Mobile Safari/537.36"}
    h.log_message('"%s" %s %s', "POST", "200", "-")
    out = capsys.readouterr().out
    assert "Chrome/157" in out and "secret-token" not in out   # the phone's Chrome said, never the token


def test_space_is_a_key_and_shortcuts_keep_their_count(page):
    tid, base, fake = page
    call(base + "/shot?v=pc&w=1440&h=850&dpr=1")
    fake.calls.clear()
    call(base + "/input", {"v": "pc", "ops": [{"k": " "}]})
    assert key_events(fake)[0] == ("keyDown", " ", 0, " ", ())   # a space types in a field and presses a focused button
    assert [p["code"] for m, p in fake.calls if m == "Input.dispatchKeyEvent"][0] == "Space"
    fake.calls.clear()
    fake.ctl["selection("] = json.dumps("coupé")
    j = json.loads(call(base + "/input", {"v": "pc", "ops": [{"k": "x", "m": 2}, {"k": "z", "m": 2, "n": 2}]})[1])
    assert j["copied"] == "coupé"                               # Ctrl+X: what is cut reaches the PC's clipboard too
    downs = [e[4] for e in key_events(fake) if e[0] == "keyDown"]
    assert downs == [("cut",), ("undo",), ("undo",)]            # Ctrl+Z twice undoes twice


# ---- the page's own JavaScript in a real Chrome (review of 2026-11-21: nothing ran it) ----

CHROME = shutil.which("google-chrome") or shutil.which("chromium")


@pytest.fixture(scope="module")
def chrome(tmp_path_factory):
    if not CHROME:
        pytest.skip("no Chrome")
    import socket
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    proc = subprocess.Popen([CHROME, "--headless=new", "--no-sandbox", "--disable-gpu", f"--remote-debugging-port={port}",
                             f"--user-data-dir={tmp_path_factory.mktemp('chrome')}", "about:blank"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(60):
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/json/version", timeout=1)
            break
        except OSError:
            time.sleep(0.25)
    else:
        proc.terminate()
        pytest.skip("Chrome did not start")
    yield port
    proc.terminate()
    proc.wait(5)


def open_page(port, url, phone_like=True):
    from browsie.cdp import CDP
    b = CDP(port)
    target = b.call("Target.createTarget", url="about:blank")["targetId"]
    b.close()
    c = CDP(port, timeout=20, target=target)
    c.call("Page.enable")
    if phone_like:
        c.call("Emulation.setDeviceMetricsOverride", width=448, height=800, deviceScaleFactor=2, mobile=True)
        c.call("Emulation.setTouchEmulationEnabled", enabled=True, maxTouchPoints=5)
    else:
        c.call("Emulation.setDeviceMetricsOverride", width=1440, height=850, deviceScaleFactor=1, mobile=False)
    c.target_id = target
    c.call("Page.navigate", url=url)
    for _ in range(50):
        if js(c, "typeof send === 'function' && document.readyState === 'complete'"):
            break
        time.sleep(0.1)
    return c


def close_page(port, c):
    from browsie.cdp import CDP
    c.close()
    b = CDP(port)
    try:
        b.call("Target.closeTarget", targetId=c.target_id)   # a page left open keeps polling and holding its task
    finally:
        b.close()


def js(c, expr):
    r = c.call("Runtime.evaluate", expression=expr, returnByValue=True, awaitPromise=True)
    assert not r.get("exceptionDetails"), r
    return (r.get("result") or {}).get("value")


def settle(fake, method, test, timeout=3.0):
    """Wait until the fake tab saw a call that passes `test` (the page's requests are asynchronous)."""
    end = time.time() + timeout
    while time.time() < end:
        if any(m == method and test(p) for m, p in list(fake.calls)):
            return True
        time.sleep(0.05)
    return False


def typed(fake):
    return [p["text"] for m, p in list(fake.calls) if m == "Input.insertText"]


def test_the_relay_types_what_the_phone_types_whatever_the_field(page, chrome):
    """An email field: its relay stays a text field (an email input strips the padding Backspace needs); a word Gboard composed arrives
    as typed, never as « replace the whole field »; Backspace reaches the site; a switch to a password field while focused erases nothing."""
    tid, base, fake = page
    c = open_page(chrome, base)
    try:
        js(c, "relayOpen({kind: 'email', ac: 'email'})")
        assert js(c, "[relay.type, relay.getAttribute('inputmode'), document.activeElement === relay]") == ["text", "email", True]
        c.call("Input.insertText", text="john")
        c.call("Input.imeSetComposition", text="doe", selectionStart=3, selectionEnd=3)
        c.call("Input.insertText", text="doe")   # the composition committed
        assert settle(fake, "Input.insertText", lambda p: True)
        time.sleep(0.6)
        assert "".join(typed(fake)) == "johndoe"
        assert not [p for m, p in fake.calls if m == "Input.dispatchKeyEvent" and (p.get("commands") or p["key"] == "ArrowLeft")]   # no select-all, no caret move
        for kind in ("rawKeyDown", "keyUp"):
            c.call("Input.dispatchKeyEvent", type=kind, key="Backspace", code="Backspace", windowsVirtualKeyCode=8)
        assert settle(fake, "Input.dispatchKeyEvent", lambda p: p["key"] == "Backspace")
        fake.calls.clear()
        js(c, "fieldNow({kind: 'password', ac: 'current-password'})")
        assert js(c, "[relay.type, relay.getAttribute('autocomplete')]") == ["password", "current-password"]
        c.call("Input.insertText", text="a")
        assert settle(fake, "Input.insertText", lambda p: p["text"] == "a")
        time.sleep(0.3)
        assert not [p for m, p in fake.calls if m == "Input.dispatchKeyEvent"]   # the switch erased nothing on the site
    finally:
        close_page(chrome, c)


def test_a_touch_waits_for_the_letters_typed_before_it(page, chrome):
    tid, base, fake = page
    c = open_page(chrome, base)
    try:
        js(c, "send('input', {ops: [{t: 'motdepasse'}]}); send('tap', {x: 0.5, y: 0.5}); true")
        touched = lambda p: p.get("type") in ("touchStart", "mousePressed")
        assert settle(fake, "Input.dispatchTouchEvent", touched) or settle(fake, "Input.dispatchMouseEvent", touched)
        order = [m for m, p in fake.calls if m == "Input.insertText" or (m in ("Input.dispatchTouchEvent", "Input.dispatchMouseEvent") and touched(p))]
        assert order[0] == "Input.insertText"                  # the whole password before « Se connecter »
        js(c, "qBusy = true; send('input', {ops: [{t: 'zz'}]}); setHeld(true); qBusy = false")
        assert js(c, "Q.length") == 0                          # read-only now: what was typed meanwhile never goes later
    finally:
        close_page(chrome, c)


def test_a_sheet_row_ignores_the_touch_that_was_already_on_its_way(page, chrome):
    """Task 874: the finger was already down when the sheet opened under it; lifting it must choose nothing. A touch that begins on
    a row once the sheet is there chooses."""
    tid, base, fake = page
    fake.ctl["apply("] = json.dumps({"ok": True, "index": 1})
    fake.ctl["read("] = json.dumps({"ok": True, "index": 1, "text": "+33 法国"})
    c = open_page(chrome, base)
    try:
        js(c, f"openControl({json.dumps(SELECT)}); true")
        time.sleep(0.5)                                             # the sheet has risen into place: where its second row is
        x, y = js(c, "(() => { const r = sheetlist.querySelectorAll('li[role=option]')[1].getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; })()")
        js(c, "sheet.close(); true")
        c.call("Input.dispatchTouchEvent", type="touchStart", touchPoints=[{"x": x, "y": y}])
        js(c, f"openControl({json.dumps(SELECT)}); true")           # the sheet opens under the finger
        time.sleep(0.45)                                            # risen into place: the finger is now on that row
        c.call("Input.dispatchTouchEvent", type="touchEnd", touchPoints=[])
        time.sleep(0.6)
        assert not evals(fake, "apply(")                          # nothing chosen
        for kind, pts in (("touchStart", [{"x": x, "y": y}]), ("touchEnd", [])):
            c.call("Input.dispatchTouchEvent", type=kind, touchPoints=pts)
            time.sleep(0.05)
        assert settle(fake, "Runtime.evaluate", lambda p: "apply(" in p.get("expression", ""))   # a deliberate touch chooses
        assert '"index": 1' in evals(fake, "apply(")[0]
    finally:
        close_page(chrome, c)


def test_the_pc_keyboard_types_presses_and_undoes(page, chrome):
    tid, base, fake = page
    c = open_page(chrome, base + "?mode=pc", phone_like=False)
    try:
        assert js(c, "document.body.classList.contains('pc') && (view.focus(), document.activeElement === view)")
        for key, code, vk, text in (("é", "Digit2", 50, "é"), (" ", "Space", 32, " ")):
            c.call("Input.dispatchKeyEvent", type="keyDown", key=key, code=code, windowsVirtualKeyCode=vk, text=text)
            c.call("Input.dispatchKeyEvent", type="keyUp", key=key, code=code, windowsVirtualKeyCode=vk)
        for _ in range(2):
            c.call("Input.dispatchKeyEvent", type="rawKeyDown", key="z", code="KeyZ", windowsVirtualKeyCode=90, modifiers=2)
            c.call("Input.dispatchKeyEvent", type="keyUp", key="z", code="KeyZ", windowsVirtualKeyCode=90, modifiers=2)
        assert settle(fake, "Input.dispatchKeyEvent", lambda p: p.get("commands") == ["undo"])
        time.sleep(0.6)
        assert typed(fake) == ["é"]                               # an accent typed as it is (AZERTY's 2 key)
        assert [p["key"] for m, p in fake.calls if m == "Input.dispatchKeyEvent" and p["type"] == "keyDown"] == [" ", "z", "z"]
    finally:
        close_page(chrome, c)


def test_a_point_never_lands_on_a_session_no_frame_has_sized(page):
    """Second review of 2026-11-21: after an error the next queued tap ran on a fresh session at a made-up 390x700 size."""
    tid, base, fake = page
    status, body = call(base + "/tap", {"x": 0.5, "y": 0.5})
    assert status == 503 and "tap again" in json.loads(body)["error"]
    assert call(base + "/drag", {"points": [[0.1, 0.5], [0.9, 0.5]]})[0] == 503
    assert not [m for m, _ in fake.calls if m.startswith("Input.")]
    call(base + "/shot?w=448&h=800&dpr=2")
    assert call(base + "/tap", {"x": 0.5, "y": 0.5})[0] == 200


def test_a_lost_request_empties_the_queue_and_says_to_retype(page, chrome):
    tid, base, fake = page
    real = fake.call

    def failing(method, **params):
        if method == "Input.insertText" and params.get("text") == "mot":
            raise OSError("connection closed")
        return real(method, **params)
    fake.call = failing
    c = open_page(chrome, base)
    try:
        js(c, "send('input', {ops: [{t: 'mot'}]}); send('input', {ops: [{t: 'depasse'}]}); send('tap', {x: 0.5, y: 0.5}); true")
        time.sleep(1.2)
        assert js(c, "Q.length") == 0 and "Typing interrupted" in js(c, "document.getElementById('toast').textContent")
        assert "depasse" not in typed(fake)                    # never half a password: what followed the lost part is dropped
        assert not [p for m, p in fake.calls if m in ("Input.dispatchTouchEvent", "Input.dispatchMouseEvent")]
        js(c, "window.__d = false; qBusy = true; drained(3000).then(() => { window.__d = true; }); true")
        time.sleep(0.3)
        assert js(c, "window.__d") is False                    # « C'est fait » waits for what is still on its way to the page
        js(c, "qBusy = false; true")
        time.sleep(0.2)
        assert js(c, "window.__d") is True
    finally:
        close_page(chrome, c)


def test_the_keyboard_opens_only_on_the_field_the_touch_landed_in(page, chrome):
    """the user's Pixel, 2026-11-21 20:40: « au premier click ça ouvre un clavier alors que c'est pas un champ ». Taobao's « +86 » select sits
    inside the box of the phone field and comes before it in the page: the field, the last box under the finger, opened the keyboard on a
    touch on the select. And a field the site keeps focused while the touch went elsewhere is no reason to open it either."""
    tid, base, fake = page
    c = open_page(chrome, base)
    try:
        js(c, "FIELDS.f = [[68, 207, 65, 45, 'c', 'select', '', 0, ''], [62, 202, 325, 50, 't', 'tel', 'tel', 0, '']]; FIELDS.w = 448; FIELDS.h = 760; true")
        assert js(c, "fieldAt([100 / 448, 230 / 760]).t") == "c"           # on the select: the select, no keyboard
        assert js(c, "fieldAt([300 / 448, 227 / 760]).kind") == "tel"     # on the field beside it: the field
        js(c, "lastTap = [224, 600]; fieldNow({kind: 'tel', ac: 'tel', rect: [62, 202, 325, 50]}); true")
        assert js(c, "document.activeElement === relay") is False         # the site kept its field focused, the touch was elsewhere
        assert js(c, "!document.getElementById('kbd').hidden")             # the bar's keyboard button is there for it
        js(c, "lastTap = [300, 227]; fieldNow({kind: 'tel', ac: 'tel', rect: [62, 202, 325, 50]}); true")
        assert js(c, "document.activeElement === relay") is True          # the touch landed in the field: the keyboard opens
    finally:
        close_page(chrome, c)


def test_a_fix_of_the_page_alone_is_served_without_a_restart(tmp_path, monkeypatch):
    """#95: the page is read again when its file changes, so it never takes a restart (which cuts a take-over) to serve it."""
    f = tmp_path / "remote.html"
    f.write_text("v1 {{TID}}")
    monkeypatch.setattr(remote, "PAGE_FILE", f)
    monkeypatch.setattr(remote, "_PAGE", (0.0, ""))
    assert remote.page_html() == "v1 {{TID}}"
    f.write_text("v2 {{TID}}")
    import os
    os.utime(f, (time.time() + 5, time.time() + 5))
    assert remote.page_html() == "v2 {{TID}}"


def test_new_code_waits_for_the_take_over_in_use(page, monkeypatch):
    """#95: a task a human is taking over is reported busy (the reconciler does not restart under it); a session left alone is not."""
    from browsie import reconciler
    tid, base, fake = page
    assert reconciler.taking_over() == []
    call(base + "/shot?w=448&h=800&dpr=2")
    assert reconciler.taking_over() == [tid]
    remote.SESSIONS[tid].used -= remote.IDLE_S + 1           # left alone: swept, the restart can go
    assert reconciler.taking_over() == [] and tid not in remote.SESSIONS
    assert reconciler.RESTART_WAIT_S == 1800


def test_a_slider_is_dragged_live_with_the_fingers_own_timing(page):
    """the user on a Taobao captcha, 2026-11-21: « les glisser ne marchent pas bien ». The path used to be replayed in one block after the
    finger came up, evenly spaced: a slider that must be released at the right moment could not be done. Now the finger goes down at once,
    each move follows with the time it really took, it comes up with the finger."""
    tid, base, fake = page
    phone_frame(fake, base)
    fake.calls.clear()
    assert call(base + "/press", {"x": 0.2, "y": 0.5})[0] == 200
    assert touches(fake) == ["touchStart"]                    # down at once: the site reacts while the finger moves
    t0 = time.monotonic()
    call(base + "/move", {"pts": [[0.3, 0.5, 30], [0.45, 0.51, 50], [0.5, 0.5, 400]]})
    took = time.monotonic() - t0
    assert touches(fake) == ["touchStart", "touchMove", "touchMove", "touchMove"]
    assert 0.12 < took < 0.6                                  # 30 + 50 ms as they came, the 400 ms pause cut to DRAG_GAP_MS
    assert [round(p["touchPoints"][0]["x"]) for m, p in fake.calls if m == "Input.dispatchTouchEvent" and p["type"] == "touchMove"] == [134, 202, 224]
    call(base + "/release", {"x": 0.5, "y": 0.5})
    assert touches(fake)[-1] == "touchEnd" and remote.SESSIONS[tid].drag is None
    assert call(base + "/move", {"pts": [[0.6, 0.5, 10]]})[0] == 409   # no drag in progress: nothing sent


def test_a_finger_left_down_is_lifted(page):
    tid, base, fake = page
    phone_frame(fake, base)
    call(base + "/press", {"x": 0.2, "y": 0.5})
    remote.SESSIONS[tid].drag["at"] -= remote.DRAG_LEFT_S + 1   # the phone went away mid-drag
    remote.sweep()
    assert touches(fake)[-1] == "touchEnd" and remote.SESSIONS[tid].drag is None
    call(base + "/press", {"x": 0.2, "y": 0.5})
    remote.drop(tid)                                           # and closing lifts it too, before the tab is given back
    assert touches(fake)[-1] == "touchEnd"


def test_a_captcha_on_screen_gets_sharper_frames(page):
    tid, base, fake = page
    fake.ctl["fields("] = json.dumps({"f": [], "a": None, "w": 448, "h": 800, "z": 1, "cap": True})
    call(base + "/shot?w=448&h=800&dpr=2&f=1")
    call(base + "/shot?w=448&h=800&dpr=2&f=1")
    q = [p["quality"] for m, p in fake.calls if m == "Page.captureScreenshot"]
    assert q[-1] == 90 and remote.SESSIONS[tid].captcha     # the captcha's own noise, not the compression's on top


def test_chrome_pushes_the_frames_while_the_page_moves(chrome):
    """#93: a captured screenshot takes ~130 ms, so polling stays near 4 frames a second; Chrome's own screencast pushes a frame each time
    the page changes. Measured on a page that moves: several frames a second, and stop() ends the reader."""
    from browsie.cdp import CDP
    b = CDP(chrome)
    target = b.call("Target.createTarget", url="about:blank")["targetId"]
    b.close()
    c = CDP(chrome, timeout=20, target=target)
    try:
        c.call("Emulation.setDeviceMetricsOverride", width=448, height=800, deviceScaleFactor=1, mobile=True)
        c.call("Runtime.evaluate", expression="document.body.innerHTML = '<div id=d style=\"width:200px;height:200px\"></div>'; "
                                              "let k = 0; setInterval(() => { d.style.background = 'hsl(' + (k += 30) + ',80%,50%)'; }, 40); true")
        cast = remote.ScreenCast(chrome, target, 448, 800, 80)
        seq, frame = 0, None
        end = time.time() + 1.2
        while time.time() < end:
            seq, frame = cast.next(seq, 1.0)
        assert seq >= 6 and frame[:2] == b"\xff\xd8"           # JPEG frames, pushed while the page moves
        cast.stop()
        assert cast.stopped
    finally:
        c.close()
        b = CDP(chrome)
        b.call("Target.closeTarget", targetId=target)
        b.close()


def test_the_stream_sends_the_pushed_frames(page, monkeypatch):
    tid, base, fake = page

    class Cast:
        stopped, n = False, 0

        def next(self, seq, timeout):
            Cast.n += 1
            if Cast.n > 3:
                self.stopped = True
            return seq + 1, b"\xff\xd8frame" + str(seq).encode()

        def stop(self):
            self.stopped = True
    monkeypatch.setattr(remote.Session, "screencast", lambda self: self.cast or setattr(self, "cast", Cast()) or self.cast)
    assert json.loads(call(base + "/stream")[1])["error"]      # no session yet: nothing to stream
    call(base + "/shot?w=448&h=800&dpr=2")
    with urllib.request.urlopen(base + "/stream", timeout=5) as r:
        assert r.headers["Content-Type"].startswith("multipart/x-mixed-replace")
        body = r.read()
    assert body.count(b"--jevframe") == 3 and b"Content-Type: image/jpeg" in body and b"\xff\xd8frame0" in body


# ---- the independent review of 2026-11-22 ----

def decoration(fake, resp, width=None):
    """A page with a decoration 40 px past its left edge at any width (a ribbon, a shadow box); with `width`, also a box that wide
    centred on the screen (left 50%)."""
    def layout(expr):
        given = sizes(fake)
        w = given[-1]["width"] if given else 1920
        cut = max(0, (width or 0) - w) / 2
        return json.dumps({"t0": 1.0, "href": "https://x/", "sw": w + cut, "cw": w, "iw": w, "left": -max(40, cut), "resp": resp})
    fake.ctl["layout()"] = layout


def test_a_cut_widening_cannot_remove_is_not_widened_for_again_and_again(page, monkeypatch):
    """Review finding 1: on a page whose cut stays at any width, each check widened then reverted (448 → 488 → 448 every 1.5 s), a
    slider started over each time. What is left cut is remembered for the document."""
    tid, base, fake = page
    decoration(fake, resp=False)
    monkeypatch.setattr(remote, "LAYOUT_S", 0)
    call(base + "/shot?w=448&h=874&dpr=3")
    assert remote.SESSIONS[tid].wide == 448 and remote.SESSIONS[tid].rest == 40
    fake.calls.clear()
    for _ in range(3):
        call(base + "/shot?w=448&h=874&dpr=3")
    assert sizes(fake) == []


def test_a_phone_page_with_something_past_its_edge_stays_a_phone_page(page, monkeypatch):
    """Review finding 2: a responsive page with a decoration past its edge was taken for a desktop page (no touch, no phone browser).
    Its cut does not shrink when the screen is wider: it is a phone page."""
    tid, base, fake = page
    decoration(fake, resp=True)
    monkeypatch.setattr(remote, "LAYOUT_S", 0)
    call(base + "/shot?w=448&h=874&dpr=3")
    s = remote.SESSIONS[tid]
    assert not s.desktop and s.touch and ("Emulation.setUserAgentOverride", IDENT) in fake.calls and s.size[0] == 448
    fake.calls.clear()
    call(base + "/shot?w=448&h=874&dpr=3")
    assert sizes(fake) == []
    decoration(fake, resp=True, width=762)   # but a 762 px page with a viewport is a desktop page: its cut shrinks
    remote.drop(tid)
    call(base + "/shot?w=448&h=874&dpr=3")
    assert remote.SESSIONS[tid].desktop and remote.SESSIONS[tid].wide >= 762


def test_a_page_not_measurable_at_first_is_decided_at_the_first_measure(page, monkeypatch):
    """Review finding 4: a page that could not be measured on the first frame got the phone's browser for good."""
    tid, base, fake = page
    monkeypatch.setattr(remote, "LAYOUT_S", 0)
    call(base + "/shot?w=448&h=874&dpr=3")                    # nothing measured: the phone's browser for now, as before
    assert remote.SESSIONS[tid].touch and not remote.SESSIONS[tid].decided
    wide_page(fake)                                            # (the fake reads the width last given from the calls: kept)
    call(base + "/shot?w=448&h=874&dpr=3")
    s = remote.SESSIONS[tid]
    assert s.decided and s.desktop and not s.touch and s.wide == 762
    assert ("Emulation.setUserAgentOverride", {"userAgent": ""}) in fake.calls and ("Emulation.setTouchEmulationEnabled", {"enabled": False}) in fake.calls


def test_an_address_changed_without_a_new_document_is_the_same_page(page, monkeypatch):
    """Review finding 5: a replaceState that adds a parameter (spm=…) narrowed the page to 448 and widened it again in one frame."""
    tid, base, fake = page
    wide_page(fake)
    monkeypatch.setattr(remote, "LAYOUT_S", 0)
    call(base + "/shot?w=448&h=874&dpr=3")
    real = fake.ctl["layout()"]
    fake.ctl["layout()"] = lambda expr: real(expr).replace("redirect_url=x", "redirect_url=x&spm=a1z0d")
    fake.calls.clear()
    call(base + "/shot?w=448&h=874&dpr=3")
    assert sizes(fake) == []


def test_a_point_from_a_frame_of_another_layout_is_refused(page):
    """Review finding 9: a tap sent from a frame laid out at another width would land elsewhere."""
    tid, base, fake = page
    wide_page(fake)
    with urllib.request.urlopen(base + "/shot?w=448&h=874&dpr=3", timeout=5) as r:
        g = r.headers["X-Layout"]
    status, body = call(base + "/tap", {"x": 0.5, "y": 0.5, "g": str(int(g) - 1)})
    assert status == 503 and "tap again" in json.loads(body)["error"]
    assert call(base + "/tap", {"x": 0.5, "y": 0.5, "g": g})[0] == 200
    assert call(base + "/tap", {"x": 0.5, "y": 0.5})[0] == 200   # a page opened before this version sends none: as before


def test_a_drag_on_the_page_the_worker_loaded_is_the_mouse_even_with_the_phones_browser(page):
    """Review finding 3: a touch drag sends no mousemove, and the page the desktop worker loaded set its slider up for the mouse. A tap
    stays a touch (it brings the mouse events and the click with it)."""
    tid, base, fake = page
    fake.ctl["doc()"] = "1.0"
    call(base + "/shot?w=448&h=800&dpr=2")                    # a page that fits: the phone's browser, the same document
    assert remote.SESSIONS[tid].touch
    fake.calls.clear()
    call(base + "/press", {"x": 0.2, "y": 0.5})
    call(base + "/move", {"pts": [[0.6, 0.5, 16]]})
    call(base + "/release", {"x": 0.6, "y": 0.5})
    assert touches(fake) == [] and [p["type"] for m, p in fake.calls if m == "Input.dispatchMouseEvent"] == [
        "mouseMoved", "mousePressed", "mouseMoved", "mouseReleased"]
    call(base + "/tap", {"x": 0.5, "y": 0.5})
    assert touches(fake) == ["touchStart", "touchEnd"]


def test_a_pc_window_does_not_scale_a_page_down_for_its_own_scrollbar(page):
    """Review nit: at the window's width with its bars shown, a 100vw box passes under the bar by its width (15 px): not a reason to lay
    the page out 15 px wider and blur it at 99 %."""
    tid, base, fake = page
    fake.ctl["layout()"] = json.dumps({"t0": 1.0, "href": "x", "sw": 1440, "cw": 1425, "iw": 1440, "left": 0, "resp": True})
    call(base + "/shot?v=pc&w=1440&h=850&dpr=1")
    assert [p["width"] for p in sizes(fake)] == [1440]


@pytest.mark.skipif(not shutil.which("node"), reason="node absent")
def test_a_waiting_tap_goes_before_what_is_typed(tmp_path):
    """Review of 2026-11-22: on a page shown scaled down the keyboard opens at once and the tap waits TAP_MS; letters typed meanwhile
    reached the site before its field was focused. The page's send() runs flushTap() before any typing: the tap goes first."""
    html = (remote.Path(remote.__file__).parent / "remote.html").read_text()
    assert 'if (action === "input") flushTap();' in html
    script = gestures_js() + """
const log = [];
tapped([0, 0, 1, 1], () => log.push("zoom"), () => log.push("click"), TAP_MS);
flushTap(); log.push("typed");
flushTap();                                   // nothing waiting: nothing happens
setTimeout(() => console.log(JSON.stringify(log)), TAP_MS + 100);   // and the timer it replaced never clicks a second time
"""
    f = tmp_path / "t.js"
    f.write_text(script)
    out = subprocess.run(["node", str(f)], capture_output=True, text=True, timeout=20)
    assert out.returncode == 0, out.stderr
    assert json.loads(out.stdout) == ["click", "typed"]


def test_the_page_font_is_served_without_a_token_and_nothing_else_is():
    """remote.html names Geist at /static/...: this server, not the back-office, answers it (it was a 404)."""
    import http.client
    import threading
    from http.server import ThreadingHTTPServer
    srv = ThreadingHTTPServer(("127.0.0.1", 0), remote.Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        def get(path):
            c = http.client.HTTPConnection("127.0.0.1", srv.server_port, timeout=5)
            c.request("GET", path)
            r = c.getresponse()
            return r.status, r.getheader("Content-Type"), r.read()
        for path in re.findall(r'url\("(/static/[^"]+)"\)', remote.page_html()):
            st, ctype, body = get(path)
            assert (st, ctype, body[:4]) == (200, "font/woff2", b"wOF2")
        assert get("/static/ui.js")[0] == 404
        assert get("/static/vendor/fonts/../../../remote.py")[0] == 404
    finally:
        srv.shutdown()


def test_the_links_follow_the_one_address_only_when_it_leads_here(page, monkeypatch):
    """/h on the back-office's own address routed to this page: the links use it. The check asks for a word only this process knows."""
    tid, base, _ = page
    here = base.split("/h/")[0]
    monkeypatch.setenv("PUBLIC_BASE", "http://127.0.0.1")
    own = f"http://127.0.0.1:{remote.REMOTE_PORT}/h/{tid}/"
    assert remote.link(tid).startswith(own)
    monkeypatch.setenv("BACKOFFICE_URL", here)
    assert remote.check_base() == here and remote.link(tid).startswith(f"{here}/h/{tid}/")
    monkeypatch.setattr(remote, "PROBE", "another-process")
    monkeypatch.setattr(remote.Handler, "do_GET", lambda self: self._send(404, b"not found"))   # /h is no longer routed here
    assert remote.check_base() == "" and remote.link(tid).startswith(own)
    (remote.TOKENS / "base").write_text(here)
    monkeypatch.setenv("BACKOFFICE_URL", "http://127.0.0.1:9")   # another address, and it does not answer
    assert remote.check_base() == ""
    (remote.TOKENS / "base").write_text("http://127.0.0.1:9")   # the network is down for a moment: nothing changes
    assert remote.check_base() == "http://127.0.0.1:9"


def test_the_one_address_is_refused_when_neko_would_not_show_there(page, monkeypatch):
    monkeypatch.setenv("BACKOFFICE_URL", "https://app.example.net")
    monkeypatch.setattr(urllib.request, "urlopen", lambda url, timeout=0: io.BytesIO(remote.PROBE.encode()))
    monkeypatch.setenv("PUBLIC_BASE", "http://100.1.2.3")
    assert remote.check_base() == ""
    monkeypatch.setenv("PUBLIC_BASE", "https://pc.example.net")
    assert remote.check_base() == "https://app.example.net"


def test_an_address_that_does_not_speak_http_never_raises(page, monkeypatch):
    import http.client
    monkeypatch.setenv("BACKOFFICE_URL", "http://127.0.0.1:9")

    def broken(url, timeout=0):
        raise http.client.BadStatusLine("SSH-2.0")
    monkeypatch.setattr(urllib.request, "urlopen", broken)
    assert remote.check_base() == ""


def test_an_ended_task_closes_the_panel_and_the_font_needs_no_password(page, tmpdb):
    tid, base, _ = page
    here = base.split("/h/")[0]
    assert urllib.request.urlopen(f"{here}/h/geist.woff2").headers["Content-Type"] == "font/woff2"
    assert '"/h/geist.woff2"' in remote.page_html() and "/static/" not in remote.page_html()
    gone = remote.gone_page(tid, tmpdb.execute("select * from tasks where id=?", (tid,)).fetchone()).decode()
    assert "browsie: 'over'" in gone and "{browsie" in gone


def test_the_probe_word_opens_nothing_else(page):
    _, base, _ = page
    here = base.split("/h/")[0]
    assert urllib.request.urlopen(f"{here}/h/0/{remote.PROBE}").read().decode() == remote.PROBE
    for path in ("/h/0/wrong", f"/h/0/{remote.PROBE}/shot"):
        with pytest.raises(urllib.error.HTTPError) as err:
            urllib.request.urlopen(here + path)
        assert err.value.code == 404


def test_the_page_knows_when_the_app_shows_it():
    html = remote.page_html()
    assert 'tell("ready")' in html and 'tell("over", msg)' in html and 'tell("close")' in html
    assert "postMessage({browsie: what, text: text || \"\"}, EMBED)" in html   # only to the page that asked, never "*"
    assert 'location.search = "?mode=' not in html and 'href="?mode=neko\\"' not in html   # a view switch keeps the panel and its theme


def test_a_capture_lost_to_a_change_of_page_is_taken_again_at_once(page, monkeypatch):
    """The page changes under a capture: Chrome never answers it. The phone gets its frame from a new connection, and what was waiting
    for the lost one (« Done », a tap) is let go."""
    tid, base, _ = page
    made, waits = [], []

    class Lost(FakeCDP):
        def __init__(self, *a, **k):
            super().__init__()
            self.sock = SimpleNamespace(settimeout=waits.append)
            made.append(self)

        def call(self, method, **params):
            if method == "Page.captureScreenshot" and self is made[0]:
                raise TimeoutError("timed out")
            return super().call(method, **params)

    monkeypatch.setattr(remote, "CDP", Lost)
    remote.LOST.clear()
    assert call(base + "/shot?w=390&h=700&dpr=2")[0] == 200
    assert len(made) == 2 and made[0].closed and not made[1].closed
    assert waits[0] == remote.SHOT_S and remote.SHOT_S not in waits[1:]   # lost once just now: a page really this slow gets the full time
    assert tid not in remote.LOST   # the new one answered at once: the page was changing, not slow, so the next loss is told as fast (#24)
    old = remote.SESSIONS[tid]
    remote.drop(tid, SimpleNamespace())   # one that was replaced never closes the one that took its place
    assert remote.SESSIONS[tid] is old


def test_one_silence_of_a_slow_browser_does_not_reload_the_full_browser(page, chrome, monkeypatch):
    """A macOS machine, 2026-12-31: Chrome took over 2 s to say who it is now and then, the page took it for a browser gone off and opened
    the screen again, every 10 seconds: it never had the time to show a picture. Gone for good, or restarted, still opens it again."""
    tid, base, fake = page
    says, asked, opened = ["one"], [], []
    monkeypatch.setattr(remote, "browser_run", lambda t: asked.append(1) or says[0])
    monkeypatch.setattr(remote, "to_front", lambda t: opened.append(1) or {})
    monkeypatch.setattr(remote, "screen", lambda t, wait=6: "about:blank#screen")

    def polls(n):
        end, limit = len(asked) + n, time.monotonic() + 15
        while len(asked) < end and time.monotonic() < limit:
            time.sleep(0.02)
        time.sleep(0.3)
    c = open_page(chrome, base + "?mode=neko")
    try:
        polls(2)
        assert len(opened) == 1
        says[0] = ""
        polls(1)
        says[0] = "one"
        polls(2)
        assert len(opened) == 1    # one silence: the screen stays
        says[0] = "two"
        polls(1)
        assert len(opened) == 2    # another browser: at once
        polls(1)
        says[0] = ""
        polls(3)
        assert len(opened) == 3    # silent for good
    finally:
        close_page(chrome, c)


def test_a_point_on_the_picture_of_a_page_that_went_is_refused(page):
    """Karim, 31/12/2026: « Log in » pressed, the picture stayed on it, pressed again: the click fell on the next page's « Post »."""
    tid, base, fake = page
    fake.ctl["doc()"] = "1000.5"
    assert call(base + "/shot?w=390&h=700&dpr=2")[0] == 200

    def told(now):
        fake.ctl["fields()"] = json.dumps({"f": [], "pg": 7, "d": now})
        with urllib.request.urlopen(base + "/shot?w=390&h=700&dpr=2&f=1", timeout=5) as r:
            return json.loads(r.headers["X-Fields"])["d"]
    assert [told(500.5), told(1000.5), told(1000.5)] == [500.5, 1000.5, 1000.5]   # changed under the capture: photographed again, so it shows the new one
    assert call(base + "/tap", {"x": 0.5, "y": 0.5, "d": 1000.5})[0] == 200
    fake.ctl["doc()"] = "2000.5"
    fake.calls.clear()
    status, body = call(base + "/tap", {"x": 0.5, "y": 0.5, "d": 1000.5})
    assert status == 503 and "look, then tap again" in json.loads(body)["error"]
    assert not [m for m, _ in fake.calls if m.startswith("Input.")]


def test_the_capture_right_after_a_click_is_given_up_sooner(page):
    tid, base, fake = page
    waits = []
    fake.sock = SimpleNamespace(settimeout=waits.append)
    remote.LOST.clear()
    call(base + "/shot?w=390&h=700&dpr=2")
    assert waits[0] == remote.SHOT_S
    assert call(base + "/tap", {"x": 0.5, "y": 0.5})[0] == 200
    waits.clear()
    call(base + "/shot?w=390&h=700&dpr=2")
    assert waits[0] == remote.QUICK_S


def test_a_tab_the_page_opens_is_followed_and_left_again(page, tmpdb, tmp_path, monkeypatch):
    """« Connexion » on lws.fr opened a new tab that stayed hidden: the button looked dead (2027-01-02)."""
    tid, base, _ = page
    tabs = {"T1": None}   # tab -> the one that opened it
    said, closed = [], []

    class Tab(FakeCDP):
        def __init__(self, port, timeout=20, target=None):
            super().__init__()
            self.target = target

        def call(self, method, **params):
            said.append((self.target, method))
            if method == "Target.getTargets":
                return {"targetInfos": [{"targetId": k, "type": "page", **({"openerId": o} if o else {})} for k, o in tabs.items()]}
            if method == "Target.closeTarget":
                closed.append(params["targetId"])
                tabs.pop(params["targetId"])
            return super().call(method, **params)
    monkeypatch.setattr(remote, "CDP", Tab)
    monkeypatch.setattr(remote, "blocked_tab", lambda con, t, revive=True: (9301, (remote.FOLLOW.get(t["id"]) or ["T1"])[-1]))
    monkeypatch.setattr(service, "TABS_DIR", tmp_path / "tabs")
    remote.FOLLOW.clear()
    shot = base + "/shot?w=400&h=800&dpr=2"
    tab = lambda: urllib.request.urlopen(shot, timeout=5).headers.get("X-Tab")   # noqa: E731
    tabs["OLD"] = "T1"   # opened before the human came: not theirs
    assert tab() is None and ("T1", "Emulation.setFocusEmulationEnabled") in said   # two take-overs on one browser: none is frozen
    tabs["ADS"] = "T1"   # no gesture: a page that opens tabs by itself takes nobody along
    assert tab() is None
    tabs.pop("ADS")
    assert call(base + "/tap", {"x": 0.5, "y": 0.5})[0] == 200
    tabs["NEW"] = "T1"
    assert tab() == "NEW" and remote.SESSIONS[tid].target == "NEW"
    assert json.loads((tmp_path / "tabs" / "pro.json").read_text())["NEW"] == tid   # the task's: closed when it ends
    assert tab() == "NEW"
    assert json.loads(call(base + "/prevtab", {})[1]) == {"ok": True} and closed == ["NEW"]
    assert tab() is None and remote.SESSIONS[tid].target == "T1"
    assert json.loads(call(base + "/prevtab", {})[1]) == {"ok": False}   # the first page is never closed
    remote.FOLLOW.clear()


@pytest.mark.parametrize("status", ["login", "a_valider"])
def test_the_first_picture_of_a_new_page_can_be_tapped(page, tmpdb, status):
    """OVH, 2027-01-02: after a click that changed the page, the first picture of the new one still carried the old document, so a tap
    on it was refused (« The page changed »), twice in a row. It is photographed again and carries the new one; an old one is still refused."""
    tid, base, fake = page
    tmpdb.execute("update tasks set status=? where id=?", (status, tid))
    tmpdb.commit()
    doc = {"now": 1}
    fake.ctl = {"fields()": lambda e: json.dumps({"f": [], "a": None, "w": 390, "h": 700, "z": 1, "cap": False, "caps": [], "d": doc["now"]}),
                "doc()": lambda e: json.dumps(doc["now"])}

    def shot():
        with urllib.request.urlopen(base + "/shot?w=390&h=700&dpr=2&f=1", timeout=5) as r:
            return json.loads(r.headers["X-Fields"])["d"]
    assert shot() == 1
    doc["now"] = 2
    assert call(base + "/tap", {"x": 0.5, "y": 0.5, "d": 1})[0] == 503
    before = sum(m == "Page.captureScreenshot" for m, _ in fake.calls)
    assert shot() == 2 and sum(m == "Page.captureScreenshot" for m, _ in fake.calls) == before + 2
    assert call(base + "/tap", {"x": 0.5, "y": 0.5, "d": 2})[0] == 200
    assert shot() == 2 and sum(m == "Page.captureScreenshot" for m, _ in fake.calls) == before + 3   # one picture when nothing changed
