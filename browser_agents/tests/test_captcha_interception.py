"""#102: Alibaba's « Captcha Interception » page read as a normal page.

Task #902 (profile `recherche`, egress proxy): 32 pages of 178 characters kept in the task's archive with
`needs: null`, their <title> saying « Captcha Interception » — nothing in the visible text matched the wording
regexes (« Désolé, nous avons détecté du trafic inhabituel depuis votre réseau »), so no IP was ever swapped
(`rotations_max` absent) and a batch of reads mixed refusals with real pages without saying it.

The DOM probe now carries the document title, and the wording fallback reads it. On the proxy the refused page is
loaded again on a new exit IP (`--rotations N`) before being counted as refused; off the proxy it is simply said.
"""
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace
from urllib.request import urlopen

import pytest

# the page as Alibaba served it on 2026-11-22 (the wording of the interception, in the visitor's language)
CAPTCHA_HTML = (
    "<!doctype html><html><head><title>Captcha Interception</title></head><body>"
    "<p>Désolé, nous avons détecté du trafic inhabituel depuis votre réseau. "
    "Veuillez vérifier votre connexion et essayer à nouveau.</p>"
    "<a href=\"/_____tmd_____/page/feedback?searchid=1\">Feedback</a></body></html>"
).encode()

ALIBABA = "https://www.alibaba.com/search/page?SearchText=topcon+solar+panel+580w"


@pytest.fixture
def alibaba_page():
    """A local server that answers like the interception page, counting every load."""
    hits = []

    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            hits.append(self.path)
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(CAPTCHA_HTML)))
            self.end_headers()
            self.wfile.write(CAPTCHA_HTML)

        def log_message(self, *a):
            pass

    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}/search/page", hits
    srv.shutdown()


def _read(attach, monkeypatch, url, rotations=None, rotate=True):
    """read_at on a stand-in browser that really fetches the page, its probe built from the served HTML (the
    same three keys the real DOM_PROBE gives: title, path, host). IP swaps are counted."""
    page = {"html": ""}

    def load(session, u, timeout=15.0):
        page["html"] = urlopen(u, timeout=5).read().decode()

    swaps = []
    monkeypatch.setattr(attach, "pace", lambda u, gap, egress=None: 0)
    monkeypatch.setattr(attach, "load", load)
    monkeypatch.setattr(attach, "visible_text", lambda s: re.sub(r"<[^>]+>", " ", page["html"]))
    monkeypatch.setattr(attach, "probe", lambda s: {
        "title": re.search(r"<title>(.*?)</title>", page["html"]).group(1),
        "path": "/search/page", "host": "www.alibaba.com",
    })
    monkeypatch.setattr(attach, "clear_challenge", lambda s: "captcha")   # the drag slider never clears by itself
    monkeypatch.setattr(attach, "refuse_consent", lambda s: None)
    monkeypatch.setattr(attach, "is_pdf", lambda s: False)
    monkeypatch.setattr(attach, "mark_visit", lambda *a, **k: None)
    monkeypatch.setattr(attach, "keep_page", lambda *a, **k: None)
    monkeypatch.setattr(attach, "read_page", lambda *a, **k: {
        "url": url, "title": "", "text": page["html"], "links": None, "images": None})
    a = SimpleNamespace(pause=(0, 0), click=None, links=None, text_chars=3000, link_cards=False, images=False,
                        scroll=0, page_data=False, task=902)
    if rotations is not None:
        a.rotations = rotations
    rec, needs = attach.read_at(a, "s", url, 1,
                                rotate=(lambda: swaps.append("203.0.113.9") or "203.0.113.9") if rotate else None)
    return rec, needs, len(swaps)


def test_the_interception_page_is_a_captcha(attach, monkeypatch, alibaba_page):
    """The title is the only signal: the sentence alone says nothing the old regexes knew."""
    url, hits = alibaba_page
    rec, needs, swaps = _read(attach, monkeypatch, url, rotations=2)
    assert needs == "captcha" and rec["needs"] == "captcha"
    assert len(hits) == 3 and swaps == 2          # loaded again on a new IP twice before being counted as refused
    assert rec["rotations_max"] == 2 and rec["ip"] == "203.0.113.9"


def test_without_rotations_the_captcha_is_said_once(attach, monkeypatch, alibaba_page):
    url, hits = alibaba_page
    rec, needs, swaps = _read(attach, monkeypatch, url, rotations=0)
    assert needs == "captcha" and len(hits) == 1 and swaps == 0 and rec["rotations_max"] == 0


def test_off_the_proxy_a_captcha_page_is_refused_without_a_swap(attach, monkeypatch, alibaba_page):
    url, hits = alibaba_page
    rec, needs, swaps = _read(attach, monkeypatch, url, rotate=False)
    assert needs == "captcha" and len(hits) == 1 and "rotations_max" not in rec


@pytest.mark.parametrize("text,dom,want", [
    ("Désolé, nous avons détecté du trafic inhabituel depuis votre réseau",
     {"title": "Captcha Interception", "path": "/search/page", "host": "www.alibaba.com"}, "captcha"),
    ("Sorry, we have detected unusual traffic from your network",
     {"title": "Captcha Interception", "path": "/search/page"}, "captcha"),      # the drag slider, in English
    ("Please drag to verify that you are human", {"title": "Alibaba.com", "path": "/search/page"}, "captcha"),
    ("", {"title": "Manufacturers, Suppliers, Exporters", "path": "/_____tmd_____/punish"}, "captcha"),
    ("Veuillez vérifier votre connexion", {"title": "Access Denied", "path": "/search/page"}, "blocked"),
    ("Golf 6 · 3 000 €", {"title": "Used Golf 6 for sale", "path": "/ad/1"}, None),   # a good page keeps needs null
])
def test_detect_needs_reads_the_title_and_the_drag_words(attach, text, dom, want):
    assert attach.detect_needs(text, dom) == want


def test_the_probe_carries_the_title(attach):
    assert "title: document.title" in attach.DOM_PROBE
