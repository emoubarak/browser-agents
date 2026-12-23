"""#147: a false « captcha » on a page that drew.

`admin read 1261 https://example.com/in/jane-doe/details/projects/` returned `needs: captcha` twice,
pausing the task, although the page is a plain projects listing whose body only says « When a site asks for a login,
a captcha or a 2FA code, the task stops … ». The wording regexes now read the document title always, and the body
only while it is a control page's few lines (#102 keeps its interception page); a long body is a page that drew."""
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace
from urllib.request import urlopen

import pytest

# a plain projects listing, as LinkedIn serves it: a long body whose paragraph names the checks a hand-off asks for
PROJECTS = (
    "<!doctype html><html><head><title>Projects | LinkedIn</title></head><body>"
    "<h1>Projects</h1>"
    "<p>When a site asks for a login, a captcha or a 2FA code, the task stops and the page is handed over.</p>"
    "<p>Jane Doe · Founder at browser-agents · Lyon, France</p>" * 6
    + "</body></html>"
).encode()


@pytest.fixture
def projects_page():
    """A local server that answers like the projects page, counting every load."""
    hits = []

    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            hits.append(self.path)
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(PROJECTS)))
            self.end_headers()
            self.wfile.write(PROJECTS)

        def log_message(self, *a):
            pass

    import threading
    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}/in/el-mahdi/details/projects/", hits
    srv.shutdown()


def test_a_projects_page_naming_a_captcha_is_read_not_paused(attach, projects_page, monkeypatch):
    """The reproduction of #147: a plain projects listing whose body names a login, a captcha and a 2FA code reads
    with `needs: null`, while a control page (#102) still says what it asks by its title."""
    url, hits = projects_page
    page = {"html": ""}

    def load(session, u, timeout=15.0):
        page["html"] = urlopen(u, timeout=5).read().decode()

    monkeypatch.setattr(attach, "pace", lambda u, gap, egress=None: 0)
    monkeypatch.setattr(attach, "load", load)
    monkeypatch.setattr(attach, "visible_text", lambda s: re.sub(r"<[^>]+>", " ", page["html"]))
    monkeypatch.setattr(attach, "probe", lambda s: {
        "title": re.search(r"<title>(.*?)</title>", page["html"]).group(1),
        "path": "/in/el-mahdi/details/projects/", "host": "www.linkedin.com"})
    monkeypatch.setattr(attach, "clear_challenge", lambda s: "captcha")
    monkeypatch.setattr(attach, "refuse_consent", lambda s: None)
    monkeypatch.setattr(attach, "is_pdf", lambda s: False)
    monkeypatch.setattr(attach, "mark_visit", lambda *a, **k: None)
    monkeypatch.setattr(attach, "keep_page", lambda *a, **k: None)
    monkeypatch.setattr(attach, "read_page", lambda *a, **k: {
        "url": url, "title": "Projects | LinkedIn", "text": page["html"], "links": None, "images": None})
    a = SimpleNamespace(pause=(0, 0), click=None, links=None, text_chars=3000, link_cards=False, images=False,
                       scroll=0, page_data=False, task=1261)
    rec, needs = attach.read_at(a, "s", url, 1)
    assert needs is None and rec["needs"] is None   # the listing is read, not paused (#147)
    assert len(hits) == 1 and not rec.get("challenge_ms")


@pytest.mark.parametrize("text,dom,want", [
    # the « blocked » family keeps reading the whole visible text, however long the page is: a refusal page that only
    # names the block in its body must still pause the site (#147 review)
    (("Menu Accueil Projets " * 30) + "Rate limit exceeded. Try again later.", {}, "blocked"),
    # « captcha » and « 2fa » read the title alone on a page that drew: the title names the check, the body may not
    ("Jane Doe · Founder at browser-agents · Lyon, France " * 10, {"title": "Captcha Interception"}, "captcha"),
    # a long body mentioning a check in a paragraph, with a neutral title, is a page that drew: nothing is paused
    (("Menu Accueil Projets " * 30) + "When a site asks for a login, a verification code or a 2FA code, the task stops.", {"title": "Projects | LinkedIn"}, None),
])
def test_detect_needs_on_a_long_page(attach, text, dom, want):
    """On a page that drew (> 400 characters of body), only « captcha » and « 2fa » read the title; « blocked » still
    reads all the visible text (#147 review)."""
    assert attach.detect_needs(text, dom) == want


# X's invitation to turn 2FA on, laid over x.com/compose/post (task #1963, 2026-12-10): a modal with a close button
X_2FA_PROMO = ("Boost your account security\nProtect your account with two-factor authentication. Once enrolled, "
               "you won’t be prompted to confirm your identity again. Learn more about two-factor authentication.\n"
               "Get started")


def test_an_invitation_to_turn_2fa_on_is_not_a_2fa_step(attach):
    """The promo names two-factor authentication without asking for a code: no hand-off. A real challenge still is one."""
    dom = {"path": "/compose/post", "host": "x.com", "title": "Home / X"}
    assert attach.detect_needs(X_2FA_PROMO, dom) is None
    assert attach.detect_needs("Enter your verification code\nWe sent a code to your phone.", dom) == "2fa"
    assert attach.detect_needs("Two-factor authentication\nEnter the 6-digit code from your authenticator app.", dom) == "2fa"
