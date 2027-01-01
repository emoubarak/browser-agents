"""bin/browser-attach without a browser: per-site pacing (real SQLite, real processes), our-tab bookkeeping against a stub
of Chrome's /json endpoints, and the hand-off detection."""
import json
import multiprocessing
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest


# ---- pacing ---------------------------------------------------------------------------------------------------------

def test_first_visit_does_not_wait(attach):
    assert attach.pace("https://www.leboncoin.fr/a", (0.3, 0.4)) == 0.0


def test_second_visit_on_same_site_waits_other_site_does_not(attach):
    t0 = time.monotonic()   # before the first visit: the gap runs from it, and a slow machine spends part of it between the two
    attach.pace("https://www.leboncoin.fr/a", (0.3, 0.4))
    waited = attach.pace("https://m.leboncoin.fr/b", (0.3, 0.4))           # same site, another host
    assert 0 < waited <= 0.4 and time.monotonic() - t0 >= 0.29
    t0 = time.monotonic()
    attach.pace("https://books.toscrape.com/", (0.3, 0.4))         # another site: no wait
    assert time.monotonic() - t0 < 0.1


def test_no_site_no_pacing(attach):
    assert attach.pace("data:text/html,x", (5, 6)) == 0.0


def test_mark_visit_pushes_the_next_slot(attach):
    attach.pace("https://www.leboncoin.fr/a", (0.2, 0.2))
    time.sleep(0.5)                       # a long jev step on the site...
    t0 = time.time()                      # before mark_visit: its SQLite close can take a while on a busy disk
    attach.mark_visit("https://www.leboncoin.fr/z")   # ...ends now
    attach.pace("https://www.leboncoin.fr/b", (0.2, 0.2))
    assert time.time() - t0 >= 0.19       # the next load comes a full gap after the step's end, however slow the DB


def _book(db, n, q):
    os.environ["BROWSIE_SHARED_DB"] = db
    import importlib.machinery, importlib.util
    from pathlib import Path
    loader = importlib.machinery.SourceFileLoader("ja", str(Path(__file__).resolve().parents[2] / "bin" / "browser-attach"))
    spec = importlib.util.spec_from_loader("ja", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    for _ in range(n):
        mod.pace("https://www.leboncoin.fr/x", (0.25, 0.25))
        q.put(time.time())


def test_parallel_processes_share_one_rhythm(tmp_path):
    """Two workers on one site (two processes): their loads are spaced as if one person did them all."""
    db = str(tmp_path / "pacing.db")
    q = multiprocessing.Queue()
    ps = [multiprocessing.Process(target=_book, args=(db, 3, q)) for _ in range(2)]
    [p.start() for p in ps]
    [p.join(20) for p in ps]
    stamps = sorted(q.get() for _ in range(6))
    gaps = [b - a for a, b in zip(stamps, stamps[1:])]
    # a turn is stamped after the process wakes up: a slow machine wakes one up late, which shortens the next gap and not the whole
    assert min(gaps) >= 0.1 and stamps[-1] - stamps[0] >= 1.1, gaps   # two rhythms would give gaps near 0, and 0.5 s in all


# ---- our tabs -------------------------------------------------------------------------------------------------------

class Chrome:
    """A stub of Chrome's /json and /json/close/<id>."""

    def __init__(self, tabs):
        self.tabs = dict(tabs)   # id -> url
        self.closed = []
        outer = self

        class H(BaseHTTPRequestHandler):
            def do_GET(self):
                if self.path == "/json":
                    body = json.dumps([{"id": i, "type": "page", "url": u} for i, u in outer.tabs.items()]).encode()
                elif self.path.startswith("/json/close/"):
                    tid = self.path.rsplit("/", 1)[1]
                    outer.tabs.pop(tid, None)
                    outer.closed.append(tid)
                    body = b"Target is closing"
                else:
                    self.send_response(404); self.end_headers(); return
                self.send_response(200); self.end_headers(); self.wfile.write(body)

            def log_message(self, *a):
                pass
        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.srv.server_port}"

    def stop(self):
        self.srv.shutdown()


@pytest.fixture
def chrome():
    made = []

    def make(tabs):
        c = Chrome(tabs)
        made.append(c)
        return c
    yield make
    for c in made:
        c.stop()


def record(attach, name, owned):
    attach.TABS_DIR.mkdir(parents=True, exist_ok=True)
    (attach.TABS_DIR / f"{name}.json").write_text(json.dumps(owned))


def test_leftovers_closed_but_waiting_hand_off_and_human_tabs_kept(attach, chrome):
    c = chrome({"init": "about:blank", "human": "https://mail.example/", "blank16": "about:blank",
                "handoff16": "https://x.com/login", "handoff17": "https://x.com/login", "old12": "https://site.fr/x",
                "legacy": "https://site.fr/y"})
    record(attach, "w", {"blank16": 16, "handoff16": 16, "handoff17": 17, "old12": 12, "legacy": None, "gone": 16})
    attach.close_leftover_tabs(c.base, "w", task=16, live={16, 17})
    assert set(c.tabs) == {"init", "human", "handoff17"}   # 17 still waits for the human; "human" was never ours
    assert json.loads((attach.TABS_DIR / "w.json").read_text()) == {"handoff17": 17}


def test_the_page_a_step_continues_on_is_spared_even_when_it_is_this_tasks_own(attach, chrome):
    """`admin jev N - "goal"` goes on in the page the last --keep step left open: the leftover sweep that starts every run
    closes this task's own pages, and must not close that one (task 1892, 2026-12-09)."""
    c = chrome({"init": "about:blank", "kept": "https://manager.example/form", "blank": "about:blank"})
    record(attach, "w", {"kept": 16, "blank": 16})
    attach.close_leftover_tabs(c.base, "w", task=16, live={16}, spare="kept")
    assert set(c.tabs) == {"init", "kept"} and json.loads((attach.TABS_DIR / "w.json").read_text()) == {"kept": 16}


def test_a_continued_browser_attaches_without_opening_or_navigating_and_never_closes_the_page(attach, monkeypatch):
    import types
    calls = []
    helpers = types.ModuleType("browser_harness.helpers")
    helpers.cdp = lambda method, **kw: calls.append((method, kw)) or {"sessionId": "S"}
    admin = types.ModuleType("browser_harness.admin")
    admin.ensure_daemon = lambda: calls.append(("ensure_daemon", {}))
    pkg = types.ModuleType("browser_harness")
    monkeypatch.setitem(sys.modules, "browser_harness", pkg)
    monkeypatch.setitem(sys.modules, "browser_harness.helpers", helpers)
    monkeypatch.setitem(sys.modules, "browser_harness.admin", admin)

    class Base:   # the jev Browser: only its call() matters here
        def call(self, method, **kw):
            calls.append((method, kw))
            return {}

        def close(self):
            calls.append(("closeTarget", {}))

    b = attach.attached_browser(Base, "kept")("https://manager.example/form")
    assert (b.target, b.session) == ("kept", "S")
    methods = [m for m, _ in calls]
    assert "Target.createTarget" not in methods and "Page.navigate" not in methods
    b.close()
    assert "closeTarget" not in [m for m, _ in calls] and b.target is None


def test_never_closes_the_last_tab(attach, chrome):
    c = chrome({"only": "https://x.com/login"})
    record(attach, "w", {"only": 16})
    attach.close_leftover_tabs(c.base, "w", task=16, live={16})
    assert c.tabs == {"only": "https://x.com/login"} and not c.closed


def test_first_format_list_is_read(attach, chrome):
    c = chrome({"init": "about:blank", "a": "about:blank"})
    record(attach, "w", ["a"])
    attach.close_leftover_tabs(c.base, "w", task=1, live={1})
    assert "a" in c.closed


def test_stray_blanks_closed_daemon_tab_ours_and_human_new_tab_kept(attach, chrome):
    """The browser's start tab and older daemons' tabs piled up as about:blank on the Neko screen."""
    c = chrome({"start": "about:blank", "olddaemon": "about:blank", "daemon": "about:blank", "ours": "about:blank",
                "newtab": "chrome://newtab/", "page": "https://www.lacentrale.fr/x"})
    record(attach, "w", {"ours": 2})
    attach.close_stray_blanks(c.base, "w", keep="daemon")
    assert set(c.closed) == {"start", "olddaemon"}


def test_stray_blanks_never_the_last_tab(attach, chrome):
    c = chrome({"start": "about:blank", "other": "about:blank"})
    attach.close_stray_blanks(c.base, "w", keep="daemon")
    assert len(c.tabs) == 1


def test_unreachable_browser_is_harmless(attach):
    record(attach, "w", {"a": 1})
    attach.close_leftover_tabs("http://127.0.0.1:9", "w", task=1, live={1})
    assert json.loads((attach.TABS_DIR / "w.json").read_text()) == {"a": 1}


def test_concurrent_records_do_not_lose_tabs(attach):
    def add(i):
        attach.own("w", f"t{i}", i)
    ts = [threading.Thread(target=add, args=(i,)) for i in range(30)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert len(json.loads((attach.TABS_DIR / "w.json").read_text())) == 30


# ---- hand-off detection -------------------------------------------------------------------------------------------

@pytest.mark.parametrize("text,dom,want", [
    ("", {"bannedFrame": True, "captchaFrame": True}, "blocked"),
    ("", {"captchaFrame": True}, "captcha"),
    ("", {"password": True}, "login"),
    ("", {"path": "/challenge"}, "captcha"),
    ("", {"path": "/login", "password": False}, None),     # a login URL without a password field: not a hand-off
    ("", {"path": "/ws/eBayISAPI.dll", "host": "signin.ebay.de", "password": False}, "login"),   # e-mail first, own host
    ("", {"path": "/", "host": "www.ebay.de", "password": False}, None),
    # #50: a public shop keeps hidden login/register forms in a side panel; the probe says no password field is shown
    ("", {"path": "/pc-portable/notebook/", "host": "www.infinytech-reunion.re", "password": False}, None),
    ("", {"path": "/pc-portable/notebook/", "host": "www.infinytech-reunion.re", "password": True}, "login"),
    ("", {"path": "/connexion", "host": "shop.example", "password": True}, "login"),
    ("", {"path": "/i/jf/onboarding/web", "host": "x.com", "password": False}, "login"),   # X: username first
    ("", {"path": "/i/flow/login", "host": "x.com", "password": False}, "login"),
    ("Prove your humanity We're committed to safety and security. But not for bots.", {}, "captcha"),   # Reddit, 2026-11-16
    ("Accès temporairement restreint", {}, "blocked"),
    ("", {"path": "/sorry/index"}, "blocked"),               # Google's refused-IP page
    ("Nos systèmes ont détecté un trafic exceptionnel sur votre réseau", {}, "blocked"),
    # X throttles or freezes an account in its own words (2026-12-01, browsie): a click on a rate-limited
    # page is more requests, and more requests is a deeper block. "Something went wrong" alone is not one.
    ("Rate limit exceeded. Try again later.", {}, "blocked"),
    ("Too many requests", {}, "blocked"),
    ("Your account is suspended", {}, "blocked"),
    ("Something went wrong. Try again later.", {}, None),
    ("Enter the verification code", {}, "2fa"),
    ("Golf 6 · 3 000 €", {"path": "/ad/1"}, None),
])
def test_detect_needs(attach, text, dom, want):
    assert attach.detect_needs(text, dom) == want


# ---- the DOM probe itself, in a real Chrome (#50, #51) ----------------------------------------------------------------
# detect_needs only sees the probe's booleans; the decision of what counts as a password field "shown" is JavaScript, so it
# runs here, the exact DOM_PROBE string, in headless Chrome at the worker's 1280x720: one page, one iframe per case (an
# iframe is a window of its own, so `fixed`, innerWidth and elementFromPoint behave as on a page). The tests are skipped,
# never failed, when no Chrome can run in this environment (a fresh copy under unshare must not block an update on it).

FIELD = '<input type="password" style="width:300px;height:40px">'
# the one panel of infinytech-reunion.re's CSS: .logup {position:fixed; top:-1500px}, and a register form folded by
# max-height:0 + opacity:0 inside an open popup
PROBE_CASES = {
    # name: (page body, a password field is shown?)
    "plain_login": (f'<form><p>Connexion</p><input type="email">{FIELD}<button>Go</button></form>', True),
    "floating_label": (f'<div style="position:relative;width:300px">{FIELD}<label style="position:absolute;inset:0;'
                       f'background:rgba(0,0,0,.02)">Mot de passe</label></div>', True),
    "show_password_button": (f'<div style="position:relative;width:300px">{FIELD}<button type="button" style="position:'
                             f'absolute;right:0;top:0;width:60px;height:40px">Voir</button></div>', True),
    "half_off_the_window": (f'<div style="height:700px"></div>{FIELD}', True),   # 700..740 px: its own centre is outside
    "toast_over_the_centre": (f'<form>{FIELD}</form><div style="position:fixed;left:130px;top:0;width:80px;'
                              f'height:200px;background:#333">cookies</div>', True),   # a small thing over part of it
    "label_outside_its_wrapper": (f'<div><div><div>{FIELD}</div></div></div><label for="p" style="position:absolute;'
                                  f'left:0;top:0;width:300px;height:40px;background:rgba(0,0,0,.02)">Mot de passe</label>'
                                  .replace('<input ', '<input id="p" '), True),
    "open_modal": (f'<div style="position:fixed;inset:0;background:rgba(0,0,0,.6)"><div style="margin:80px auto;width:'
                   f'400px;background:#fff;padding:20px"><form>{FIELD}</form></div></div>', True),
    "wrapping_label": (f'<label>Mot de passe {FIELD}</label>', True),
    "panel_above_the_window": (f'<p>Boutique</p><div style="position:fixed;top:-1500px;left:5%;width:90%;background:#fff">'
                               f'<form>{FIELD}</form></div>', False),
    "drawer_translated_away": (f'<p>Boutique</p><aside style="position:fixed;top:0;right:0;width:400px;height:100%;'
                               f'transform:translateX(100%)"><form>{FIELD}</form></aside>', False),
    "left_of_the_window": (f'<p>Boutique</p><div style="position:absolute;left:-2000px;top:0">{FIELD}</div>', False),
    # #51: a form laid in the page counts wherever the window is: below the fold, scrolled out by --scroll, in an inner
    # scroller, behind a consent banner that stayed up
    "below_the_fold": (f'<div style="height:2000px"></div>{FIELD}', True),
    "folded_register_form": (f'<div style="max-height:0;opacity:0;overflow:hidden;transition:0s">{FIELD}</div>', False),
    "folded_without_opacity": (f'<div style="max-height:0;overflow:hidden"><form>{FIELD}</form></div>'
                               f'<main style="height:600px"><p>Produits</p></main>', False),
    "transparent": (f'<div style="opacity:0"><form>{FIELD}</form></div>', False),
    "covered_by_an_overlay": (f'<form>{FIELD}</form><div style="position:fixed;inset:0;background:#fff;z-index:9"></div>',
                              False),
    "visibility_hidden": (f'<div style="visibility:hidden">{FIELD}</div>', False),
    "display_none": (f'<div style="display:none">{FIELD}</div>', False),
    "no_password_field": ('<form><input type="email"><input type="text"></form>', False),
    # the hidden forms AND a real one on the same page: the real one decides
    "hidden_panel_and_shown_form": (f'<div style="position:fixed;top:-1500px">{FIELD}</div><form>{FIELD}</form>', True),
    # ---- #51: a field outside the window, a person can scroll to it ------------------------------------------------
    "static_form_scrolled_past": (f'<form><p>Connexion</p>{FIELD}</form><div style="height:4000px"></div>'
                                  f'<script>scrollTo(0,2500)</script>', True),   # what --scroll leaves after a few rounds
    "form_at_the_bottom_of_a_long_page": (f'<div style="height:9000px"></div><form>{FIELD}</form>', True),
    "form_below_the_fold_in_a_locked_page": (f'<style>html,body{{height:100%;overflow:hidden}}</style><div style="height:2000px">'
                                             f'</div><form>{FIELD}</form>', True),   # a banner locks the scroll this way
    "inner_scroller_form_below": (f'<main style="height:400px;overflow:auto"><div style="height:1500px"></div>'
                                  f'<form>{FIELD}</form></main>', True),
    "inner_scroller_scrolled_past": (f'<main id="m" style="height:400px;overflow:auto"><div style="height:500px"></div>'
                                     f'<form>{FIELD}</form><div style="height:2000px"></div></main>'
                                     f'<script>m.scrollTop=1800</script>', True),
    "fixed_app_shell_with_a_scroller": (f'<div style="position:fixed;inset:0;overflow:auto;background:#fff"><div style="height:1500px">'
                                        f'</div><form>{FIELD}</form></div>', True),
    "absolute_field_outside_a_static_clip": (f'<div style="overflow:hidden;height:50px"><input type="password" style="'
                                             f'position:absolute;top:900px;left:0;width:300px;height:40px"></div>', True),
    # ---- #51: what is parked, folded, transparent or covered stays out, off the window too -------------------------
    "hidden_panel_after_scroll": (f'<p>Boutique</p><div style="position:fixed;top:-1500px;left:5%;width:90%;background:#fff">'
                                  f'<form>{FIELD}</form></div><div style="height:4000px"></div>'
                                  f'<script>scrollTo(0,3000)</script>', False),   # infinytech's panel on a scrolled page
    "fixed_panel_below_the_window": (f'<p>Boutique</p><div style="position:fixed;top:3000px;left:0">{FIELD}</div>', False),
    "folded_form_below_the_fold": (f'<div style="height:2000px"></div><div style="max-height:0;overflow:hidden">'
                                   f'<form>{FIELD}</form></div><div style="height:500px"></div>', False),
    "folded_form_with_opacity_below": (f'<div style="height:2000px"></div><div style="max-height:0;opacity:0;'
                                       f'overflow:hidden"><form>{FIELD}</form></div>', False),
    "transparent_below_the_fold": (f'<div style="height:2000px"></div><div style="opacity:0"><form>{FIELD}</form></div>',
                                   False),
    "hidden_below_the_fold": (f'<div style="height:2000px"></div><div style="visibility:hidden">{FIELD}</div>', False),
    "decoy_field_below_the_fold": (f'<div style="height:2000px"></div><input type="password" style="width:1px;'
                                   f'height:1px">', False),
    "parked_above_the_page": (f'<p>Boutique</p><div style="position:absolute;top:-9999px;left:0">{FIELD}</div>', False),
    "parked_to_the_right": (f'<p>Boutique</p><div style="position:absolute;top:2000px;left:3000px">{FIELD}</div>', False),
    "absolute_drawer_translated_away": (f'<p>Boutique</p><aside style="position:absolute;top:900px;right:0;width:400px;'
                                        f'transform:translateX(100%)"><form>{FIELD}</form></aside>', False),
    "clipped_below_the_fold": (f'<div style="height:2000px"></div><div style="overflow:hidden;height:50px">'
                               f'<div style="height:300px"></div>{FIELD}</div>', False),
    "absolute_field_inside_a_clipping_block": (f'<div style="position:relative;overflow:hidden;height:50px"><input '
                                               f'type="password" style="position:absolute;top:900px;left:0;width:300px;'
                                               f'height:40px"></div>', False),
    "absolute_field_before_a_scroller_starts": (f'<main style="position:relative;height:400px;overflow:auto"><input '
                                                f'type="password" style="position:absolute;top:-900px;left:0;width:300px;'
                                                f'height:40px"><div style="height:1500px"></div></main>', False),
    "collapsed_scroller_below_the_fold": (f'<div style="height:2000px"></div><div style="height:0;overflow:auto">'
                                          f'<form>{FIELD}</form></div>', False),
    "covered_below_the_fold": (f'<div style="height:2000px"></div><form>{FIELD}</form><div style="position:fixed;inset:0;'
                               f'background:#fff;z-index:9"></div>', False),
    "invisible_layer_over_a_form_below_the_fold": (f'<div style="height:2000px"></div><form>{FIELD}</form><div style="'
                                                   f'position:fixed;inset:0;opacity:0;background:#fff;z-index:9"></div>', True),
    "unpainted_layer_over_a_form_below_the_fold": (f'<div style="height:2000px"></div><form>{FIELD}</form><div style="'
                                                   f'position:fixed;inset:0;z-index:9"></div>', True),   # a click-catcher
    # ---- #51: a consent banner that stayed up does not hide the form under it ---------------------------------------
    "consent_banner_over_a_form": (f'<form>{FIELD}</form><div id="didomi-popup" style="position:fixed;inset:0;background:'
                                   f'rgba(0,0,0,.5);z-index:9"><p>Nous utilisons des cookies</p><button>Accepter</button>'
                                   f'</div>', True),
    "consent_banner_by_its_class": (f'<form>{FIELD}</form><div class="cookie-wall" style="position:fixed;inset:0;'
                                    f'background:#fff;z-index:9"><div><p>Vos choix</p></div></div>', True),
    "consent_iframe_by_its_id": (f'<form>{FIELD}</form><iframe id="sp_message_iframe_1" src="about:blank" style="position:'
                                 f'fixed;inset:0;width:100%;height:100%;border:0;z-index:9"></iframe>', True),
    "consent_iframe_by_its_url": (f'<form>{FIELD}</form><iframe src="about:blank#privacy-mgmt" style="position:fixed;'
                                  f'inset:0;width:100%;height:100%;border:0;z-index:9"></iframe>', True),
    "consent_banner_over_a_form_below_the_fold": (f'<div style="height:2000px"></div><form>{FIELD}</form><div id='
                                                  f'"onetrust-banner-sdk" style="position:fixed;inset:0;background:#fff;'
                                                  f'z-index:9"></div>', True),
    "consent_banner_over_a_locked_page": (f'<style>html,body{{height:100%;overflow:hidden}}</style><div style="height:2000px"></div>'
                                          f'<form>{FIELD}</form><div id="usercentrics-root" style="position:fixed;inset:0;'
                                          f'background:#fff;z-index:9"></div>', True),
    "consent_banner_over_a_parked_panel": (f'<div style="position:fixed;top:-1500px">{FIELD}</div><div id="didomi-popup" '
                                           f'style="position:fixed;inset:0;background:#fff;z-index:9"></div>', False),
    # the overlay sits in a wrapper named like a consent layer that holds the form (three levels up: the probe lets
    # whatever is inside the field's parent or grandparent count as the field)
    "overlay_inside_a_consent_named_wrapper": (f'<div class="has-cookie-bar"><div><div><form>{FIELD}</form></div></div>'
                                               f'<div style="position:fixed;inset:0;background:#fff;z-index:9"></div></div>',
                                               False),
    "overlay_over_a_form_below_the_fold_in_a_consent_named_wrapper": (
        f'<div class="has-cookie-bar"><div style="height:2000px"></div><form>{FIELD}</form><div style="position:fixed;'
        f'inset:0;background:#fff;z-index:9"></div></div>', False),
    # ---- #51 review: names that also mean something else, modals, partial clips, a locked body --------------------------
    "promo_banner_over_a_form": (f'<form>{FIELD}</form><div class="promo-banner" style="position:fixed;inset:0;'
                                 f'background:#fff;z-index:9"><p>Contenu</p></div>', False),
    "cmp_component_over_a_form": (f'<form>{FIELD}</form><div class="cmp-modal" style="position:fixed;inset:0;'
                                  f'background:#fff;z-index:9"><p>Contenu</p></div>', False),   # AEM calls components cmp-*
    "modal_over_a_form_below_the_fold": (f'<div style="height:2000px"></div><form>{FIELD}</form><div style="position:fixed;'
                                         f'inset:0;background:rgba(0,0,0,.5);z-index:9"></div><div style="position:fixed;'
                                         f'left:400px;top:200px;width:480px;height:300px;background:#fff;z-index:10">'
                                         f'<p>Newsletter</p></div>', False),
    "bootstrap_modal_over_a_form_below_the_fold": (f'<div style="height:2000px"></div><form>{FIELD}</form><div style="'
                                                   f'position:fixed;inset:0;background:rgba(0,0,0,.5);z-index:9"></div>'
                                                   f'<div style="position:fixed;inset:0;z-index:10"><div style="margin:100px '
                                                   f'auto;width:480px;height:200px;background:#fff">Newsletter</div></div>',
                                                   False),
    "modal_dialog_over_a_form_below_the_fold": (f'<div style="height:2000px"></div><form>{FIELD}</form><dialog id="d">'
                                                f'<p>Newsletter</p></dialog><script>d.showModal()</script>', False),
    "consent_modal_dialog_over_a_form_below_the_fold": (f'<div style="height:2000px"></div><form>{FIELD}</form><dialog '
                                                        f'id="d" class="cookie-dialog"><p>Cookies</p></dialog>'
                                                        f'<script>d.showModal()</script>', True),
    "sr_only_wrapper_below_the_fold": (f'<div style="height:2000px"></div><div style="position:absolute;width:1px;'
                                       f'height:1px;padding:0;margin:-1px;overflow:hidden;clip:rect(0,0,0,0);border:0">'
                                       f'<form>{FIELD}</form></div>', False),
    "contain_paint_clip_below_the_fold": (f'<div style="height:2000px"></div><div style="contain:paint;height:1px">'
                                          f'<form>{FIELD}</form></div>', False),
    "closed_fixed_drawer_with_a_scroller": (f'<aside style="position:fixed;top:0;left:0;width:300px;height:100%;'
                                            f'overflow-y:auto;transform:translateX(-100%)"><div style="height:1500px"></div>'
                                            f'<form>{FIELD}</form></aside>', False),   # the field spills 8 px into the window
    "short_scroller_below_the_fold": (f'<div style="height:2000px"></div><div style="height:30px;overflow:auto"><div style='
                                      f'"height:500px"></div><form>{FIELD}</form></div>', False),
    "flat_decoy_below_the_fold": (f'<div style="height:2000px"></div><input type="password" style="width:300px;'
                                  f'height:1px;padding:0;border:0">', False),
    "half_clipped_field_below_the_fold": (f'<div style="height:2000px"></div><div style="overflow:hidden;height:20px">'
                                          f'<form>{FIELD}</form></div>', True),   # 20 of its 40 px show: a person sees it
    "body_fixed_scroll_lock": (f'<style>body{{position:fixed;top:0;width:100%}}</style><div style="height:2000px"></div>'
                               f'<form>{FIELD}</form>', True),   # iOS-style lock a banner sets
    "body_fixed_scroll_lock_scrolled": (f'<style>body{{position:fixed;top:-1500px;width:100%}}</style><form>{FIELD}</form>'
                                        f'<div style="height:3000px"></div>', True),   # locked after the page was scrolled
    "fixed_backdrop_behind_the_page_below_the_fold": (f'<div style="position:fixed;inset:0;background:#fff;z-index:-1">'
                                                      f'</div><div style="height:2000px"></div><form>{FIELD}</form>', True),
    "plain_overlay_over_a_consent_banner": (f'<form>{FIELD}</form><div id="didomi-popup" style="position:fixed;inset:0;'
                                            f'background:#fff;z-index:9"></div><div style="position:fixed;inset:0;'
                                            f'background:#fff;z-index:10"></div>', False),
    # ---- #59: a field in the window too can be folded, tiny or cut by a small scroller; parked far below; rare layouts -----
    # the ticket's four pages, as written there
    "folded_form_with_the_content_moving_up": ('<main><div style="max-height:0;overflow:hidden"><input type=password></div>'
                                               '<p style="height:600px">Produits</p></main>', False),
    "tiny_field_in_the_window": ('<p>Boutique</p><input type=password style="width:1px;height:1px">', False),
    "parked_far_below_the_page": ('<p>Boutique</p><div style="position:absolute;top:9999px;left:0"><input type=password '
                                  'style="width:300px;height:40px"></div>', False),
    "inner_scroller_form_below_in_the_window": ('<main style="height:300px;overflow:auto"><div style="height:600px"></div>'
                                                '<form><input type=password></form></main><footer style="height:900px">'
                                                'pied</footer>', True),
    # folded or cut, in the window: what is left of the field once its ancestors have clipped it decides
    "folded_grid_row_with_the_content_moving_up": (f'<main><div style="display:grid;grid-template-rows:0fr"><div style="'
                                                   f'overflow:hidden;min-height:0"><form>{FIELD}</form></div></div>'
                                                   f'<p style="height:600px">Produits</p></main>', False),
    "wrapper_with_overflow_hidden_around_a_form": (f'<div style="overflow:hidden"><form>{FIELD}</form></div>', True),
    "short_overflow_x_hidden_wrapper": ('<div style="overflow-x:hidden;height:30px"><input type=password style="width:300px;'
                                        'height:24px"></div>', True),   # overflow-y computes to auto: a 30 px box, field inside
    "display_contents_wrapper_with_an_overflow": (f'<div style="display:contents;overflow:hidden"><form>{FIELD}</form></div>',
                                                  True),   # no box, so nothing clipped
    "inline_wrapper_with_an_overflow": (f'<p>Connexion</p><span style="overflow:hidden"><div>{FIELD}</div></span>', True),
    "short_overflow_x_hidden_wrapper_below_the_fold": ('<div style="height:2000px"></div><div style="overflow-x:hidden;'
                                                       'height:30px"><input type=password style="width:300px;height:24px">'
                                                       '</div>', True),
    "partly_clipped_field_in_the_window": (f'<div style="overflow:hidden;height:20px">{FIELD}</div><main style="height:600px">'
                                           f'<p>Produits</p></main>', True),   # 20 of its 40 px show
    # a field too small to be one, in the window
    "tiny_wrapper_in_the_window": (f'<p>Boutique</p><div style="width:1px;height:1px;overflow:hidden"><form>{FIELD}</form>'
                                   f'</div>', False),
    "sr_only_wrapper_in_the_window": (f'<p>Boutique</p><div style="position:absolute;width:1px;height:1px;padding:0;'
                                      f'margin:-1px;overflow:hidden;clip:rect(0,0,0,0);border:0"><form>{FIELD}</form></div>',
                                      False),
    "compact_field_in_the_window": ('<input type=password style="width:120px;height:24px">', True),
    "flat_decoy_in_the_window": ('<p>Boutique</p><input type=password style="width:300px;height:1px;padding:0;border:0">',
                                 False),
    # an absolute field is laid out where the page leads to it, not parked far past its content
    "absolute_form_on_a_short_page": (f'<p>Boutique</p><div style="position:absolute;top:1200px;left:0"><form>{FIELD}</form>'
                                      f'</div>', True),
    "absolute_form_inside_a_long_page": (f'<div style="height:3000px"></div><div style="position:absolute;top:2500px;left:0">'
                                         f'<form>{FIELD}</form></div>', True),
    "parked_far_below_a_long_page": (f'<div style="height:3000px"></div><div style="position:absolute;top:9999px;left:0">'
                                     f'<form>{FIELD}</form></div>', False),
    "parked_far_below_in_a_positioned_wrapper": (f'<p>Boutique</p><div style="position:relative"><div style="position:absolute;'
                                                 f'top:9999px;left:0"><form>{FIELD}</form></div></div>', False),
    "absolute_form_in_a_positioned_wrapper_on_a_short_page": (f'<p>Boutique</p><div style="position:relative"><div style="'
                                                              f'position:absolute;top:1000px;left:0"><form>{FIELD}</form>'
                                                              f'</div></div>', True),
    # a consent dialog whose id and class say nothing (Facebook's login page): a dialog that talks about cookies is one
    "cookie_dialog_with_obfuscated_names_over_a_form": (
        f'<form>{FIELD}</form><div style="position:fixed;inset:0;z-index:9;background:rgba(0,0,0,.5)"><div class="x1n2onr6" '
        f'role="dialog" aria-modal="true" style="margin:100px auto;width:400px;background:#fff"><p>Autoriser les cookies de '
        f'ce navigateur ?</p><button>Refuser</button></div></div>', True),
    "cookie_dialog_with_a_sibling_backdrop_over_a_form": (   # Facebook: the backdrop is next to the dialog's layer, not above
        f'<form>{FIELD}</form><div><div style="position:fixed;inset:0;z-index:9;background:rgba(0,0,0,.5)"></div><div style="'
        f'position:fixed;inset:0;z-index:10"><div role="dialog" aria-modal="true" style="margin:100px auto;width:400px;'
        f'background:#fff"><p>Autoriser les cookies de ce navigateur ?</p></div></div></div>', True),
    "other_dialog_with_a_sibling_backdrop_over_a_form": (
        f'<form>{FIELD}</form><div><div style="position:fixed;inset:0;z-index:9;background:rgba(0,0,0,.5)"></div><div style="'
        f'position:fixed;inset:0;z-index:10"><div role="dialog" aria-modal="true" style="margin:100px auto;width:400px;'
        f'background:#fff"><p>Abonnez-vous a la newsletter</p></div></div></div>', False),
    "cookie_dialog_and_an_unrelated_cover_over_a_form": (   # the cover is not in the dialog's branch: it still covers
        f'<form>{FIELD}</form><div style="position:fixed;inset:0;z-index:9;background:#fff"></div><div role="dialog" '
        f'aria-modal="true" style="position:fixed;left:100px;top:100px;width:400px;z-index:10;background:#fff"><p>Nous '
        f'utilisons des cookies</p></div>', False),
    "cookie_dialog_over_a_form_below_the_fold": (
        f'<div style="height:2000px"></div><form>{FIELD}</form><div style="position:fixed;inset:0;z-index:9;background:'
        f'rgba(0,0,0,.5)"><div class="x1n2onr6" role="dialog" aria-modal="true" style="margin:100px auto;width:400px;'
        f'background:#fff"><p>Autoriser les cookies de ce navigateur ?</p></div></div>', True),
    "other_dialog_over_a_form": (
        f'<form>{FIELD}</form><div style="position:fixed;inset:0;z-index:9;background:rgba(0,0,0,.5)"><div class="x1n2onr6" '
        f'role="dialog" aria-modal="true" style="margin:100px auto;width:400px;background:#fff"><p>Abonnez-vous a la '
        f'newsletter</p></div></div>', False),
    "other_dialog_over_a_form_below_the_fold": (
        f'<div style="height:2000px"></div><form>{FIELD}</form><div style="position:fixed;inset:0;z-index:9;background:'
        f'rgba(0,0,0,.5)"><div class="x1n2onr6" role="dialog" aria-modal="true" style="margin:100px auto;width:400px;'
        f'background:#fff"><p>Abonnez-vous a la newsletter</p></div></div>', False),
    "cookie_text_without_a_dialog_over_a_form": (   # text alone is not enough: a layer with no name and no dialog role stays one
        f'<form>{FIELD}</form><div style="position:fixed;inset:0;z-index:9;background:#fff"><p>Nous utilisons des cookies'
        f'</p></div>', False),
    "cookie_dialog_that_holds_the_form_under_its_own_overlay": (
        f'<div role="dialog" aria-modal="true" style="position:fixed;inset:0;z-index:9;background:#fff"><p>Connexion (cookies '
        f'obligatoires)</p><div><div><form>{FIELD}</form></div></div><div style="position:fixed;inset:0;background:#fff;'
        f'z-index:10"></div></div>', False),   # the overlay is not in the field's parent or grandparent
    "layer_holding_a_closed_cookie_dialog_over_a_form": (
        f'<form>{FIELD}</form><div style="position:fixed;inset:0;background:#fff;z-index:9"><dialog>Cookies</dialog></div>',
        False),
    "dialog_that_holds_the_form_and_talks_about_cookies": (
        f'<div role="dialog" aria-modal="true" style="position:fixed;inset:0;z-index:9;background:#fff"><p>Connexion (cookies '
        f'obligatoires)</p><form>{FIELD}</form></div>', True),
    # ---- #59 review: what the first version got wrong ----------------------------------------------------------------
    # the whole page in an absolute wrapper at top:0: the field is far down it, in the flow of the wrapper
    "page_in_an_absolute_wrapper": (f'<div style="position:absolute;top:0;left:0;width:100%"><div style="height:1500px">x</div>'
                                    f'<form>{FIELD}</form></div>', True),
    "page_in_a_positioned_wrapper_with_a_parked_field": (f'<div style="position:absolute;top:0;left:0;width:100%"><div style="'
                                                         f'height:1500px">x</div><div style="position:absolute;top:9999px">'
                                                         f'<form>{FIELD}</form></div></div>', False),
    # a modal dialog or an open popover is in the top layer: a transformed, clipping ancestor does not reach it
    "modal_dialog_in_a_clipping_transformed_header": (f'<header style="transform:translateZ(0);overflow:hidden;height:60px">x'
                                                      f'<dialog id="d" style="width:400px"><form>{FIELD}</form></dialog></header>'
                                                      f'<p style="height:2000px"></p><script>d.showModal()</script>', True),
    "open_popover_in_a_clipping_transformed_header": (f'<header style="transform:translateZ(0);overflow:hidden;height:60px">x'
                                                      f'<div id="p" popover="manual" style="width:400px;margin:100px auto">'
                                                      f'<form>{FIELD}</form></div></header><p style="height:2000px"></p>'
                                                      f'<script>p.showPopover()</script>', True),
    # a drawer translated away whose field is a sliver of 15 px inside the window, under the scrollbar of a tall page
    "drawer_translated_away_under_the_scrollbar": (f'<div style="height:3000px"></div><aside style="position:fixed;top:0;right:0;'
                                                   f'width:400px;height:100%;padding:8px;box-sizing:border-box;transform:'
                                                   f'translateX(100%)"><form><input type="password" style="width:100%;height:40px">'
                                                   f'</form></aside>', False),
    # overflow does not apply to an inline box: a float it holds is not clipped by it
    "inline_wrapper_around_a_float": (f'<span style="overflow:hidden"><form style="float:left">{FIELD}</form></span>', True),
    # an inline box holds the place of an absolute one (position:relative) without clipping it: the clip is further up
    "absolute_field_in_a_relative_label_in_a_folded_block": (f'<div style="height:2000px"></div><div style="max-height:0;'
                                                             f'overflow:hidden"><label style="position:relative"><input '
                                                             f'type="password" style="position:absolute;top:0;left:0;width:300px;'
                                                             f'height:40px"></label></div><p style="height:600px">x</p>', False),
    # a box placed in an absolute wrapper is measured against that wrapper's flow, not the page's
    "absolute_box_in_an_absolute_page_wrapper": (f'<div style="position:absolute;top:0;left:0;width:100%"><div style="height:'
                                                 f'3000px"></div><div style="position:absolute;top:3100px"><form>{FIELD}</form>'
                                                 f'</div></div>', True),
    "absolute_box_in_a_relative_section": (f'<section style="position:relative"><div style="height:3000px"></div><div style="'
                                           f'position:absolute;top:3100px"><form>{FIELD}</form></div></section>', True),
    "parked_box_in_a_relative_section": (f'<section style="position:relative"><div style="height:3000px"></div><div style="'
                                         f'position:absolute;top:9999px"><form>{FIELD}</form></div></section>', False),
    # a cover that shares a container with the cookie dialog is not its backdrop: it has a newsletter, a picture in it
    "newsletter_cover_next_to_a_cookie_dialog": (
        f'<form>{FIELD}</form><div><div style="position:fixed;inset:0;background:rgba(255,255,255,.6);z-index:10">'
        f'Newsletter</div><div '
        f'role="dialog" aria-modal="true" style="position:fixed;bottom:0;width:300px;height:80px;background:#eee;z-index:11">'
        f'Cookies</div></div>', False),
    "picture_cover_next_to_a_cookie_dialog": (
        f'<form>{FIELD}</form><div style="position:fixed;inset:0;background:rgba(0,0,0,.6);z-index:9"><div style="width:50px;'
        f'height:50px;background:red"></div></div><div role="dialog" aria-modal="true" style="position:fixed;left:100px;top:'
        f'100px;width:400px;background:#fff;z-index:10"><p>Nous utilisons des cookies</p></div>', False),
    "image_cover_next_to_a_cookie_dialog": (
        f'<form>{FIELD}</form><img src="data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7" '
        f'style="position:fixed;inset:0;width:100%;height:100%;z-index:9"><div role="dialog" aria-modal="true" style="position:'
        f'fixed;left:100px;top:100px;width:400px;background:#fff;z-index:10"><p>Nous utilisons des cookies</p></div>', False),
    # what is not a dimming backdrop: nearly opaque, a picture or a gradient, or the backdrop of some other modal
    "nearly_opaque_cover_next_to_a_cookie_dialog": (
        f'<form>{FIELD}</form><div style="position:fixed;inset:0;background:rgba(255,255,255,.97);z-index:9"></div><div '
        f'role="dialog" aria-modal="true" style="position:fixed;left:100px;top:100px;width:400px;background:#fff;z-index:10">'
        f'<p>Nous utilisons des cookies</p></div>', False),
    "gradient_cover_next_to_a_cookie_dialog": (
        f'<form>{FIELD}</form><div style="position:fixed;inset:0;background:linear-gradient(#fff,#eee);z-index:9"></div><div '
        f'role="dialog" aria-modal="true" style="position:fixed;left:100px;top:100px;width:400px;background:#fff;z-index:10">'
        f'<p>Nous utilisons des cookies</p></div>', False),
    "other_modals_backdrop_far_from_a_cookie_dialog": (
        f'<form>{FIELD}</form><div id="pays"><div style="position:fixed;inset:0;background:rgba(0,0,0,.5);z-index:50"></div>'
        f'</div><p>Contenu</p><div id="cookies"><div role="dialog" aria-modal="true" style="position:fixed;bottom:0;left:0;'
        f'width:100%;height:60px;background:#fff;z-index:60"><p>Cookies</p></div></div>', False),
    # Tailwind 4 and friends: the backdrop's colour computes to oklab(0 0 0 / 0.5), not rgba()
    "oklab_backdrop_next_to_a_cookie_dialog": (
        f'<form>{FIELD}</form><div style="position:fixed;inset:0;background:color-mix(in oklab,black 50%,transparent);'
        f'z-index:9"></div><div role="dialog" aria-modal="true" style="position:fixed;left:100px;top:100px;width:400px;'
        f'background:#fff;z-index:10"><p>Nous utilisons des cookies</p></div>', True),
    # Bootstrap: a black backdrop dimmed by opacity, its modal (role=dialog, transparent, full window) before it
    "opacity_backdrop_next_to_a_cookie_dialog": (
        f'<form>{FIELD}</form><div role="dialog" aria-modal="true" style="position:fixed;inset:0;z-index:1055"><div style="'
        f'width:500px;margin:300px auto;background:#fff;padding:20px"><p>Nous utilisons des cookies</p></div></div><div '
        f'style="position:fixed;inset:0;z-index:1050;background:#000;opacity:.5"></div>', True),
    # the dimmed, empty backdrop and the dialog as plain children of body
    "cookie_dialog_with_a_backdrop_in_body": (
        f'<form>{FIELD}</form><div style="position:fixed;inset:0;background:rgba(0,0,0,.6);z-index:9"></div><div role="dialog" '
        f'aria-modal="true" style="position:fixed;left:100px;top:100px;width:400px;background:#fff;z-index:10"><p>Nous utilisons '
        f'des cookies</p></div>', True),
    # a dialog that says it in French (Quebec: "témoins")
    "cookie_dialog_in_french_quebec": (
        f'<form>{FIELD}</form><div style="position:fixed;inset:0;z-index:9;background:rgba(0,0,0,.5)"><div class="x1n2onr6" '
        f'role="dialog" aria-modal="true" style="margin:100px auto;width:400px;background:#fff"><p>Nous utilisons des '
        f'témoins de navigation</p></div></div>', True),
    # a small inner scroller: the field in the window but under the fold of its box is one a person scrolls to
    "inner_scroller_scrolled_past_in_the_window": (f'<main id="m" style="height:300px;overflow:auto"><div style="height:100px">'
                                                   f'</div><form>{FIELD}</form><div style="height:1000px"></div></main>'
                                                   f'<footer style="height:900px">pied</footer><script>m.scrollTop=400</script>',
                                                   True),
    "form_half_shown_at_the_edge_of_a_small_scroller": (f'<main style="height:300px;overflow:auto"><div style="height:288px">'
                                                        f'</div><form>{FIELD}</form><div style="height:600px"></div></main>'
                                                        f'<footer style="height:900px">pied</footer>', True),
    "small_fixed_modal_with_a_scroller": (f'<p>Boutique</p><div style="position:fixed;left:0;top:0;width:500px;height:300px;'
                                          f'overflow:auto;background:#fff"><div style="height:600px"></div><form>{FIELD}'
                                          f'</form></div>', True),
    "short_scroller_form_in_the_window": (f'<div style="height:30px;overflow:auto"><div style="height:100px"></div><form>'
                                          f'{FIELD}</form></div><footer style="height:900px">pied</footer>', False),
    "small_scroller_form_in_the_window_covered": (f'<main style="height:300px;overflow:auto"><div style="height:600px"></div>'
                                                  f'<form>{FIELD}</form></main><footer style="height:900px">pied</footer>'
                                                  f'<div style="position:fixed;inset:0;background:#fff;z-index:9"></div>',
                                                  False),
    # ---- #59: rare layouts ---------------------------------------------------------------------------------------------
    # the body is the page's scroller (html does not scroll): scrollY stays 0, body.scrollTop moves
    "body_scrolls_by_itself_field_scrolled_past": ('<style>html{height:100%;overflow:hidden}body{height:100%;overflow:auto;'
                                                   f'margin:0}}</style><div style="height:100px"></div><form>{FIELD}</form>'
                                                   '<div style="height:4000px"></div><script>document.body.scrollTop=2000'
                                                   '</script>', True),
    "body_scrolls_by_itself_field_below": ('<style>html{height:100%;overflow:hidden}body{height:100%;overflow:auto;'
                                           f'margin:0}}</style><div style="height:2000px"></div><form>{FIELD}</form>', True),
    "body_scrolls_by_itself_panel_parked": ('<style>html{height:100%;overflow:hidden}body{height:100%;overflow:auto;'
                                            f'margin:0}}</style><p>Boutique</p><div style="position:fixed;top:-1500px">'
                                            f'{FIELD}</div>', False),
    # a right-to-left scroller starts at its right edge and scrolls to the left (negative scrollLeft)
    "rtl_scroller_field_off_to_the_left": (f'<div dir="rtl" style="width:400px;overflow-x:auto;white-space:nowrap"><div style="'
                                           f'display:inline-block;width:1200px;height:50px"></div><form style="display:'
                                           f'inline-block">{FIELD}</form></div>', True),
    "rtl_scroller_field_before_the_start": (f'<div dir="rtl" style="width:400px;position:relative;overflow-x:auto"><div style="'
                                            f'height:50px"></div><input type="password" style="position:absolute;right:-2000px;'
                                            f'top:0;width:300px;height:40px"></div>', False),   # past the start: no scrolling there
    # a fixed box inside a transformed ancestor is laid out in that ancestor and scrolls with the page
    "fixed_field_in_a_transformed_wrapper_below_the_fold": (f'<div style="transform:translateZ(0)"><div style="height:2000px">'
                                                            f'</div><form style="position:fixed;top:2100px;left:0">{FIELD}'
                                                            f'</form></div>', True),
    "fixed_field_in_a_translate_wrapper_below_the_fold": (f'<div style="translate:0 0"><div style="height:2000px"></div>'
                                                          f'<form style="position:fixed;top:2100px;left:0">{FIELD}</form>'
                                                          f'</div>', True),
    "fixed_field_in_a_will_change_wrapper_below_the_fold": (f'<div style="will-change:transform"><div style="height:2000px">'
                                                            f'</div><form style="position:fixed;top:2100px;left:0">{FIELD}'
                                                            f'</form></div>', True),
    "fixed_field_in_a_transformed_wrapper_escapes_a_relative_clip": (
        f'<div style="transform:translateZ(0)"><div style="position:relative;overflow:hidden;height:50px"><form style="'
        f'position:fixed;top:2100px;left:0">{FIELD}</form></div><div style="height:2000px"></div></div>', True),
    "fixed_panel_parked_in_a_transformed_wrapper": (f'<div style="transform:translateZ(0)"><p>Boutique</p><div style="'
                                                    f'position:fixed;top:-1500px;left:5%;width:90%;background:#fff"><form>'
                                                    f'{FIELD}</form></div></div>', False),
}
# every kind of box that makes its own containing block for a fixed field: the field is laid out in it, below the fold
for _css in ("rotate:0deg", "scale:1", "filter:blur(0px)", "backdrop-filter:blur(1px)", "perspective:1000px", "contain:layout"):
    PROBE_CASES["fixed_field_in_a_" + _css.split(":")[0].replace("-", "_") + "_wrapper_below_the_fold"] = (
        f'<div style="{_css}"><div style="height:2000px"></div><form style="position:fixed;top:2100px;left:0">{FIELD}</form>'
        f'</div>', True)
# the probe reads, it never moves the page: where each scrolled case ends up
PROBE_SCROLLED = {"below_the_fold": 0, "static_form_scrolled_past": 2500, "hidden_panel_after_scroll": 3000,
                  "form_at_the_bottom_of_a_long_page": 0}
CAPTCHA_CASES = {   # the probe's other signals keep their rule (`vis`)
    "captcha_frame_shown": ('<iframe src="about:blank#recaptcha-anchor" width="300" height="80"></iframe>', True),
    "captcha_frame_invisible": ('<iframe src="about:blank#recaptcha?size=invisible" width="300" height="80"></iframe>',
                                False),
    "captcha_frame_display_none": ('<iframe src="about:blank#recaptcha-anchor" style="display:none"></iframe>', False),
}


def _chrome():
    import shutil
    for name in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "chrome"):
        if path := shutil.which(name):
            return path


@pytest.fixture(scope="module")
def probed(tmp_path_factory):
    """DOM_PROBE evaluated, by Chrome, in every case: {name: probe result}. Skips when Chrome cannot run here."""
    import html
    import importlib.machinery
    import importlib.util
    import re
    import signal
    import subprocess
    from pathlib import Path
    chrome = _chrome()
    if not chrome:
        pytest.skip("no Chrome or Chromium on this machine")
    loader = importlib.machinery.SourceFileLoader("browser_attach_probe", str(Path(__file__).resolve().parents[2] / "bin" / "browser-attach"))
    spec = importlib.util.spec_from_loader("browser_attach_probe", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    cases = {**PROBE_CASES, **CAPTCHA_CASES}
    frames = "".join(f'<iframe id="{n}" width="1280" height="720" srcdoc="{html.escape("<!doctype html><body style=margin:0>" + body, quote=True)}"></iframe>'
                     for n, (body, _) in cases.items())
    script = ("const src = " + json.dumps(mod.DOM_PROBE).replace("</", "<\\/") + ";\nconst out = {sanity: 6 * 7};\n"
              "addEventListener('load', () => {\n"
              "  for (const f of document.querySelectorAll('iframe')) {\n"
              "    try { out[f.id] = f.contentWindow.eval(src); } catch (e) { out[f.id] = {error: String(e)}; }\n"
              "    out['y:' + f.id] = f.contentWindow.scrollY;\n"
              "  }\n  document.getElementById('out').textContent = JSON.stringify(out);\n});")
    d = tmp_path_factory.mktemp("probe")
    page = d / "page.html"
    page.write_text(f'<!doctype html><meta charset="utf-8"><body>{frames}<pre id="out"></pre><script>{script}</script>')
    proc = subprocess.Popen([chrome, "--headless=new", "--no-sandbox", "--disable-gpu", "--disable-dev-shm-usage",
                             "--no-first-run", "--no-default-browser-check", f"--user-data-dir={d / 'profile'}",
                             "--window-size=1300,800", "--virtual-time-budget=15000", "--dump-dom", page.as_uri()],
                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, start_new_session=True, text=True)
    try:
        dom, _ = proc.communicate(timeout=90)
    except subprocess.TimeoutExpired:
        os.killpg(proc.pid, signal.SIGKILL)   # its own session: Chrome and its helpers, never ours
        proc.communicate()
        pytest.skip("Chrome did not answer in 90 s")
    m = re.search(r'<pre id="out">(.*?)</pre>', dom or "", re.S)
    try:
        out = json.loads(html.unescape(m.group(1)))
    except Exception:
        out = {}
    if out.get("sanity") != 42:
        pytest.skip("headless Chrome did not run the page here")
    return out


@pytest.mark.parametrize("name", list(PROBE_CASES))
def test_probe_password_field_shown_only_when_usable(probed, name):
    want = PROBE_CASES[name][1]
    got = probed[name]
    assert "error" not in got, got
    assert got["password"] is want, f"{name}: expected a shown password field = {want}, probe said {got}"


@pytest.mark.parametrize("name", list(PROBE_SCROLLED))
def test_probe_never_scrolls_the_page(probed, name):
    assert probed["y:" + name] == PROBE_SCROLLED[name], probed


@pytest.mark.parametrize("name", list(CAPTCHA_CASES))
def test_probe_captcha_frames_keep_their_rule(probed, name):
    got = probed[name]
    assert "error" not in got, got
    assert got["captchaFrame"] is CAPTCHA_CASES[name][1], got


CHECK, CLEAN = {"captchaFrame": True, "path": "/cote"}, {"captchaFrame": False, "path": "/cote"}


def _scripted(attach, monkeypatch, probes):
    """The page as a scripted sequence of DOM probes (the last one repeats); no browser."""
    seq = iter(probes)
    last = [probes[-1]]
    def probe(session):
        last[0] = next(seq, last[0])
        return last[0]
    monkeypatch.setattr(attach, "probe", probe)
    monkeypatch.setattr(attach, "visible_text", lambda session: "")
    monkeypatch.setattr(attach, "settle", lambda session, timeout, origin=None: None)


def test_a_self_clearing_check_is_not_a_captcha(attach, monkeypatch):
    """DataDome's « Vérification de l'appareil »: its frame, then no answer while the page reloads, then the page."""
    _scripted(attach, monkeypatch, [CHECK, CHECK, {}, CLEAN, CLEAN])
    assert attach.clear_challenge(None, timeout=2, step=0.01) is None


def test_a_captcha_that_stays_is_handed_off_at_the_timeout(attach, monkeypatch):
    _scripted(attach, monkeypatch, [CHECK])
    t0 = time.monotonic()
    assert attach.clear_challenge(None, timeout=0.2, step=0.01) == "captcha"
    assert 0.15 <= time.monotonic() - t0 < 1


def test_no_answer_alone_never_clears_the_check(attach, monkeypatch):
    """An empty probe (the document is being replaced) must not count as « the check is gone »."""
    _scripted(attach, monkeypatch, [CHECK, {}])
    assert attach.clear_challenge(None, timeout=0.2, step=0.01) == "captcha"


def test_a_check_that_turns_into_a_ban_is_blocked(attach, monkeypatch):
    _scripted(attach, monkeypatch, [CHECK, {"bannedFrame": True, "captchaFrame": True}])
    t0 = time.monotonic()
    assert attach.clear_challenge(None, timeout=5, step=0.01) == "blocked"
    assert time.monotonic() - t0 < 1


def test_pause_floor(attach):
    import argparse
    assert attach.pause_range("6-11") == (6.0, 11.0) and attach.pause_range("4") == (4.0, 4.0)
    for bad in ("2-5", "9-6", "x"):
        with pytest.raises(argparse.ArgumentTypeError):
            attach.pause_range(bad)


def test_daemon_files_never_mix_instances(attach):
    names = ["bu-browsie-pro.sock", "bu-browsie-pro.pid", "bu-browsie-guitar-fr-t3.log", "bu-browsie_my-project_pro.sock",
             "bu-browsie_my-project_pro.pid", "bu-jev-global.sock", "bu-bench-jev.pid", "bu-browsie_other_x.sock"]
    assert attach.daemon_files(names, "browsie-") == {"pro": ["bu-browsie-pro.sock", "bu-browsie-pro.pid"],
                                                       "guitar-fr-t3": ["bu-browsie-guitar-fr-t3.log"]}
    assert attach.daemon_files(names, "browsie_my-project_") == {"pro": ["bu-browsie_my-project_pro.sock", "bu-browsie_my-project_pro.pid"]}


def test_pacing_is_machine_wide(attach, tmp_path, monkeypatch):
    """Two instances (two homes) pace one site together: the pacing DB is the shared one, not an instance's."""
    assert attach.DB_PATH == tmp_path / "shared.db"


def test_traced_choose_records_the_chosen_label(attach):
    trace = []
    page = {"actions": [{"id": "e1", "label": "Affiner le prix de revente"}, {"id": "e2", "label": "button"}]}
    choose = attach.traced(lambda p, g, h: {"choice": "e2", "operation": "CLICK"}, trace)
    assert choose(page, "goal", [])["choice"] == "e2"
    choose = attach.traced(lambda p, g, h: {"choice": "DONE", "operation": "DONE"}, trace)
    choose(page, "goal", [])
    assert trace == [{"op": "CLICK", "target": "button"}, {"op": "DONE", "target": "DONE"}]



# ---- cookie banners: refused, never accepted ---------------------------------------------------------------------------

@pytest.mark.parametrize("text,refuse", [
    ("Tout refuser", True), ("Continuer sans accepter →", True), ("Doorgaan zonder te accepteren", True),
    ("Alles weigeren", True), ("Reject all", True), ("Accepter", False), ("Accepteren", False), ("Refusé", False),
])
def test_consent_buttons(attach, text, refuse):
    import re
    assert bool(re.search(attach.CONSENT_REFUSE, text, re.I)) is refuse


def test_consent_refused_in_a_providers_iframe_only(attach, monkeypatch):
    """Marktplaats: the banner is a Sourcepoint iframe. The page has no button; the provider's frame does."""
    calls = []

    def cdp(method, **kw):
        calls.append(method)
        if method == "Target.getTargets":
            return {"targetInfos": [
                {"type": "iframe", "targetId": "ad", "url": "https://ads.example/frame"},
                {"type": "iframe", "targetId": "sp", "url": "https://cdn.privacy-mgmt.com/index.html?message_id=1"}]}
        if method == "Target.attachToTarget":
            return {"sessionId": "s-" + kw["targetId"]}
        return {}
    seen = []
    monkeypatch.setattr(attach, "evaluate", lambda session, expr: seen.append(session) or
                        ("Doorgaan zonder te accepteren" if session == "s-sp" else None))
    monkeypatch.setattr(attach, "settle", lambda session, timeout, origin=None: None)
    assert attach.refuse_consent("page", cdp=cdp) == "Doorgaan zonder te accepteren"
    assert seen == ["page", "s-sp"]                       # the page first; the ad frame is never touched
    assert calls.count("Target.detachFromTarget") == 1


def test_no_banner_no_click(attach, monkeypatch):
    monkeypatch.setattr(attach, "evaluate", lambda session, expr: None)
    assert attach.refuse_consent("page", cdp=lambda method, **kw: {"targetInfos": []}) is None



def test_consent_refused_in_a_same_site_frame(attach, monkeypatch):
    """A consent frame on a subdomain of the site stays in the page's process: no target of its own, an isolated world."""
    def cdp(method, **kw):
        if method == "Page.getFrameTree":
            return {"frameTree": {"frame": {"id": "main"}, "childFrames": [
                {"frame": {"id": "ad", "url": "https://ads.example/x"}},
                {"frame": {"id": "cmp", "url": "https://cmp.marktplaats.nl/index.html?message_id=1"}}]}}
        if method == "Page.createIsolatedWorld":
            assert kw["frameId"] == "cmp"
            return {"executionContextId": 7}
        if method == "Runtime.evaluate":
            assert kw["contextId"] == 7
            return {"result": {"value": "Doorgaan zonder te accepteren"}}
        raise AssertionError(method)
    monkeypatch.setattr(attach, "evaluate", lambda session, expr: None)
    monkeypatch.setattr(attach, "settle", lambda session, timeout, origin=None: None)
    assert attach.refuse_consent("page", cdp=cdp) == "Doorgaan zonder te accepteren"



def test_a_repeated_action_is_a_loop(attach):
    h = lambda label, kind="click": {"action": label, "kind": kind}
    assert attach.looping([h("Kilométrage", "fill")] + [h("Affiner le prix de revente")] * 4)
    assert not attach.looping([h("Affiner le prix de revente")] * 3)
    assert not attach.looping([h("A"), h("B"), h("A"), h("B")])
    assert not attach.looping([h("Scroll down", "scroll")] * 5)       # scrolling down a long page is progress


def test_read_page_asks_for_the_photos_only_when_told(attach, monkeypatch):
    seen = []

    def evaluate(session, expression, **kw):
        seen.append(expression)
        return {"url": "https://x.nl/ad", "title": "ad", "text": "t", "links": None,
                "images": [f"https://img.x.nl/{i}.jpg" for i in range(30)] if expression.endswith("true, false)") else None}
    monkeypatch.setattr(attach, "evaluate", evaluate)
    assert attach.read_page("s", None, 100)["images"] is None and seen[-1].endswith("false, false, false)")
    page = attach.read_page("s", None, 100, images=True)
    assert seen[-1].endswith("false, true, false)") and len(page["images"]) == 20   # a gallery, capped


def test_expand_clicks_only_the_labels_shown(attach, monkeypatch):
    calls = []
    monkeypatch.setattr(attach, "press_label", lambda s, label: calls.append(label) or {"ok": label == "Voir plus"})
    monkeypatch.setattr(attach.time, "sleep", lambda s: None)
    assert attach.expand("s", ["Voir plus", "Lees meer"]) == ["Voir plus"] and calls == ["Voir plus", "Lees meer"]
    monkeypatch.setattr(attach, "press_label", lambda s, label: {"ok": False})
    assert attach.expand("s", ["Voir plus"]) == [] and attach.expand("s", None) == []


def test_expand_says_why_a_label_clicked_nothing(attach, monkeypatch):
    """#56: `clicked: []` alone told nothing; each label that was not pressed now comes with what the page held."""
    why = {"FICHE TECHNIQUE": {"ok": False, "why": "no control says exactly that; close: [\"fiche technique complète\"]"},
           "Voir plus": {"ok": True, "tag": "span"}}

    def press(session, label):
        if label == "Lees meer":
            raise RuntimeError("Execution context was destroyed")
        return why[label]
    monkeypatch.setattr(attach, "press_label", press)
    monkeypatch.setattr(attach.time, "sleep", lambda s: None)
    missed = {}
    assert attach.expand("s", ["FICHE TECHNIQUE", "Voir plus", "Lees meer"], missed) == ["Voir plus"]
    assert missed["FICHE TECHNIQUE"].startswith("no control says exactly that")
    assert missed["Lees meer"].startswith("could not look: RuntimeError") and "Voir plus" not in missed


class Page:
    """The page behind `cdp_send`: the control that EXPAND finds (or none) and the words it carries; what was pressed."""
    def __init__(self, attach, words="Voir plus", found=True):
        self.attach, self.words, self.found, self.pressed, self.calls, self.mouse = attach, words, found, [], [], []

    def __call__(self, method, session, **p):
        self.calls.append(method)
        if method == "Runtime.evaluate":
            assert p["returnByValue"] is False   # the element itself, not a copy of it
            return {"result": {"subtype": "node", "objectId": "el1"}} if self.found else {"result": {"subtype": "null"}}
        if method == "Runtime.callFunctionOn":
            assert p["objectId"] == "el1"   # the words are read on the element that is then pressed
            if p["functionDeclaration"] == self.attach.final_words().WORDS_JS:
                return {"result": {"value": self.words}}
            if p["functionDeclaration"] == self.attach.CLICK_THIS:
                self.pressed.append(p["objectId"])
                return {"result": {"value": "button"}}
        return {}


def test_a_click_is_pressed_on_the_element_whose_words_were_read(attach, monkeypatch):
    page = Page(attach, "Voir plus")
    monkeypatch.setattr(attach, "cdp_send", page)
    assert attach.press_label("s", "Voir plus") == {"ok": True, "tag": "button"}
    assert page.pressed == ["el1"] and page.calls[-1] == "Runtime.releaseObjectGroup"


@pytest.mark.parametrize("words", ["Voir plus buy-now", "Voir plus Ajouter au panier", "Voir plus submitOrder", "Voir plus Supprimer"])
def test_a_control_with_a_final_word_that_the_label_does_not_say_is_not_pressed(attach, monkeypatch, words):
    """#60: « Voir plus » on a button whose data-testid, aria-label or id says buy / cart / submit / delete."""
    page = Page(attach, words)
    monkeypatch.setattr(attach, "cdp_send", page)
    r = attach.press_label("s", "Voir plus")
    assert r["ok"] is False and "clic final" in r["why"] and "a_valider" in r["why"] and "rien cliqué" in r["why"]
    assert page.pressed == [] and page.calls[-1] == "Runtime.releaseObjectGroup"


class BarePage(Page):
    """A page where only the second look (EXPAND_BARE: a <div> that paints a pointer) finds the control (#121)."""
    def __init__(self, attach, words="Spectateurs", hit=True):
        super().__init__(attach, words)
        self.hit, self.mouse, self.evaluated = hit, [], []

    def __call__(self, method, session, **p):
        if method == "Runtime.evaluate":
            self.calls.append(method)
            self.evaluated.append(p["expression"])
            found = p["expression"].startswith(self.attach.EXPAND_BARE)
            return {"result": {"subtype": "node", "objectId": "el1"}} if found else {"result": {"subtype": "null"}}
        if method == "Runtime.callFunctionOn" and p["functionDeclaration"] == self.attach.POINT_OF:
            return {"result": {"value": {"x": 10, "y": 20, "hit": self.hit}}}
        if method == "Input.dispatchMouseEvent":
            self.mouse.append((p["type"], p["x"], p["y"]))
            return {}
        return super().__call__(method, session, **p)


def test_a_div_tab_with_a_pointer_cursor_is_pressed_with_a_real_mouse_click(attach, monkeypatch):
    """#121: TikTok Studio's « Spectateurs » is a <div>: no button, link, role or disclosure, but the page paints a pointer.
    The cursor path that precedes the press comes from bin/humanize.py (tested in test_human_hand.py); here the stand-in
    browser replaces cdp_send, so the press arrives as it is dispatched."""
    page = BarePage(attach)
    monkeypatch.setattr(attach, "cdp_send", page)
    r = attach.press_label("s", "Spectateurs")
    assert r["ok"] is True and r["bare"] is True and page.pressed == []   # no script click()
    assert page.mouse == [("mousePressed", 10, 20), ("mouseReleased", 10, 20)]
    assert page.evaluated[0].startswith(attach.EXPAND) and page.evaluated[1].startswith(attach.EXPAND_BARE)


class ReachablePage(Page):
    """A control in view, nothing covering its centre: the mouse can land on it."""
    def __call__(self, method, session, **p):
        if method == "Runtime.callFunctionOn" and p["functionDeclaration"] == self.attach.POINT_OF:
            self.calls.append(method)
            return {"result": {"value": {"x": 30, "y": 40, "hit": True}}}
        if method == "Input.dispatchMouseEvent":
            self.mouse.append((p["type"], p["x"], p["y"]))
            return {}
        return super().__call__(method, session, **p)


def test_a_button_in_view_is_pressed_with_a_real_mouse_not_a_script_click(attach, monkeypatch):
    """A page that scores behaviour reads a `el.click()` as no gesture at all: every control the cursor can reach
    is pressed with a mouse, not by a script (2026-12-01)."""
    page = ReachablePage(attach, "Voir plus")
    monkeypatch.setattr(attach, "cdp_send", page)
    r = attach.press_label("s", "Voir plus")
    assert r["ok"] is True and r["tag"] == "mouse" and page.pressed == []
    assert page.mouse == [("mousePressed", 30, 40), ("mouseReleased", 30, 40)]


def test_a_control_the_cursor_cannot_reach_is_still_pressed_by_the_script(attach, monkeypatch):
    page = Page(attach, "Voir plus")          # POINT_OF answers nothing: the stand-in page is covered, off screen
    monkeypatch.setattr(attach, "cdp_send", page)
    r = attach.press_label("s", "Voir plus")
    assert r["ok"] is True and r["tag"] == "button" and page.pressed == ["el1"] and page.mouse == []


def test_a_covered_bare_element_falls_back_to_the_script_click(attach, monkeypatch):
    page = BarePage(attach, hit=False)
    monkeypatch.setattr(attach, "cdp_send", page)
    r = attach.press_label("s", "Spectateurs")
    assert r["ok"] is True and page.mouse == [] and page.pressed == ["el1"]


@pytest.mark.parametrize("words", ["Spectateurs buy-now", "Spectateurs Supprimer", "Spectateurs submitOrder"])
def test_the_final_click_rule_also_covers_a_bare_element(attach, monkeypatch, words):
    page = BarePage(attach, words)
    monkeypatch.setattr(attach, "cdp_send", page)
    r = attach.press_label("s", "Spectateurs")
    assert r["ok"] is False and "clic final" in r["why"] and page.mouse == [] and page.pressed == []


def test_the_bare_look_wants_pressable_visible_exact_text(attach):
    for part in ("cursor === 'pointer'", "[role=tab],[role=button]", "onclick", "shown(e)", "=== want"):
        assert part in attach.EXPAND_BARE


def test_a_press_on_a_bare_element_waits_for_the_text_to_change(attach, monkeypatch):
    texts = iter(["old", "old", "new", "new", "new", "new"])
    monkeypatch.setattr(attach, "body_text", lambda s: next(texts))
    monkeypatch.setattr(attach.time, "sleep", lambda s: None)
    assert attach.wait_text_change("s", "old") is True
    monkeypatch.setattr(attach, "body_text", lambda s: "old")
    clock = iter(range(0, 100, 2))
    monkeypatch.setattr(attach.time, "monotonic", lambda: next(clock))
    assert attach.wait_text_change("s", "old", timeout=5) is False


def test_expand_waits_after_a_bare_press_only(attach, monkeypatch):
    waited = []
    monkeypatch.setattr(attach, "body_text", lambda s: "before")
    monkeypatch.setattr(attach, "wait_text_change", lambda s, before: waited.append(before))
    monkeypatch.setattr(attach.time, "sleep", lambda s: None)
    monkeypatch.setattr(attach, "press_label", lambda s, label: {"ok": True, "bare": label == "Spectateurs"})
    assert attach.expand("s", ["Voir plus", "Spectateurs"]) == ["Voir plus", "Spectateurs"] and waited == ["before"]


def test_a_comments_tab_is_pressed(attach, monkeypatch):
    page = Page(attach, "Commentaires tab-comments")
    monkeypatch.setattr(attach, "cdp_send", page)
    assert attach.press_label("s", "Commentaires")["ok"] is True and page.pressed == ["el1"]


def test_a_final_label_never_reaches_the_page(attach, monkeypatch):
    page = Page(attach, "Acheter")
    monkeypatch.setattr(attach, "cdp_send", page)
    monkeypatch.setattr(attach, "evaluate", lambda *a, **k: pytest.fail("the page was looked at"))
    r = attach.press_label("s", "Acheter")
    assert r["ok"] is False and "clic final" in r["why"] and page.calls == []


def test_a_label_that_matches_nothing_says_what_the_page_held(attach, monkeypatch):
    page = Page(attach, found=False)
    seen = []
    monkeypatch.setattr(attach, "cdp_send", page)
    monkeypatch.setattr(attach, "evaluate", lambda s, expr, **kw: seen.append(expr) or {"ok": False, "why": "no element with that text in the page"})
    assert attach.press_label("s", "Lees meer") == {"ok": False, "why": "no element with that text in the page"}
    assert seen and seen[0].endswith('("Lees meer")') and page.pressed == []


def test_a_read_with_a_final_click_label_stops_before_any_browser(attach, monkeypatch, capsys):
    """`bin/browser-attach --read URL --click Acheter` (a caller other than `admin read`): refused at once, nothing opened."""
    monkeypatch.setattr(sys, "argv", ["browser-attach", "--cdp", "http://127.0.0.1:1", "--name", "x", "--task", "1",
                                      "--read", "data:text/html,x", "--click", "Voir plus", "--click", "Acheter"])
    monkeypatch.setattr(attach, "egress_of", lambda name, cdp: "")
    monkeypatch.setattr(attach, "EGRESS", "")
    monkeypatch.setattr(attach.signal, "signal", lambda *a: None)
    monkeypatch.setattr(attach, "start_daemon", lambda a: pytest.fail("a browser was started for a refused click"))
    with pytest.raises(SystemExit) as stop:
        attach.main()
    assert stop.value.code == 2
    end = json.loads(capsys.readouterr().out.strip().splitlines()[-1])["end"]
    assert end["pages"] == 0 and "« Acheter » est le clic final" in end["error"]


def test_the_attach_script_reads_the_same_rule_as_admin_click(attach):
    from browsie import final_words, media
    assert attach.final_words() is final_words and media.FINAL is final_words.FINAL   # one module, not a copy of its list


def test_the_rule_loads_in_the_scripts_own_environment(tmp_path):
    """bin/browser-attach runs as a `uv run --script` with jev-ultrafast only: no browsie installed, no fastapi. The shared
    rule must load there from this checkout (standard library only, no media.py, no runtime.py)."""
    import subprocess
    from pathlib import Path
    script = Path(__file__).resolve().parents[2] / "bin" / "browser-attach"
    code = ("import importlib.machinery as m, importlib.util as u, sys\n"
            "l = m.SourceFileLoader('ja', sys.argv[1]); s = u.spec_from_loader('ja', l); mod = u.module_from_spec(s); l.exec_module(mod)\n"
            "fw = mod.final_words(); print(sorted(k for k in sys.modules if k.startswith('browsie')), bool(fw.label_refusal('Acheter')),\n"
            "      fw.label_refusal('Commentaires'))")
    r = subprocess.run([sys.executable, "-I", "-S", "-c", code, str(script)], capture_output=True, text=True,
                       env={"HOME": str(tmp_path), "PATH": os.environ["PATH"]})
    assert r.returncode == 0, r.stderr
    assert r.stdout.strip() == "['browsie', 'browsie.final_words'] True None"   # nothing else of the package came along


def test_expand_looks_at_tabs_and_disclosures_not_only_buttons_and_links(attach):
    """#56: LDLC's « Fiche technique » is <span role="tab">, which `button,a,[role=button],summary` never saw. The in-page
    script has no offline harness (no DOM here): this guards the selector, the real page is the proof (see the ticket)."""
    for sel in ("button", "a", "[role=button]", "[role=tab]", "summary", "[aria-expanded]", "[aria-controls]", "[data-toggle]"):
        assert sel in attach.EXPAND
    assert "offsetParent" not in attach.EXPAND   # null for a position:fixed control, which a person can still press


def test_a_read_reports_the_labels_it_could_not_click(attach, monkeypatch):
    """The page record carries `clicked` and, when some label was not pressed, `click_missed` (the summary line of
    `admin read --out` keeps both)."""
    monkeypatch.setattr(attach, "pace", lambda url, gap, egress=None: 0)
    monkeypatch.setattr(attach, "load", lambda session, url, timeout=15.0: None)
    monkeypatch.setattr(attach, "visible_text", lambda s: "")
    monkeypatch.setattr(attach, "probe", lambda s: {})
    monkeypatch.setattr(attach, "refuse_consent", lambda s: None)
    monkeypatch.setattr(attach, "mark_visit", lambda *a, **k: None)
    monkeypatch.setattr(attach, "keep_page", lambda *a, **k: None)
    monkeypatch.setattr(attach, "read_page", lambda *a, **k: {"url": "https://x.fr/", "title": "t", "text": "page", "links": None, "images": None})
    monkeypatch.setattr(attach, "expand", lambda s, labels, missed=None: missed.update({"Fiche": "no element with that text in the page"}) or [])
    a = type("A", (), {"pause": (0, 0), "click": ["Fiche"], "links": None, "text_chars": 100, "link_cards": False, "images": False,
                       "scroll": 0, "page_data": False, "task": 1})()
    rec, needs = attach.read_at(a, "s", "https://x.fr/", 1)
    assert rec["clicked"] == [] and rec["click_missed"] == {"Fiche": "no element with that text in the page"} and needs is None


def test_page_data_is_a_string_or_nothing(attach, monkeypatch):
    monkeypatch.setattr(attach, "evaluate", lambda s, expr, **kw: '{"props": {}}')
    assert attach.page_data("s") == '{"props": {}}'
    monkeypatch.setattr(attach, "evaluate", lambda s, expr, **kw: None)
    assert attach.page_data("s") is None
    def boom(*a, **kw):
        raise RuntimeError("closed")
    monkeypatch.setattr(attach, "evaluate", boom)
    assert attach.page_data("s") is None


# ---- what a proxied read does not fetch -----------------------------------------------------------------------------

def _blocked(patterns, url):
    """Chrome's Network.setBlockedURLs matching: '*' is any run of characters, the rest literal, the whole URL."""
    import fnmatch
    return any(fnmatch.fnmatchcase(url, p.replace("[", "[[]")) for p in patterns)


def test_proxied_reads_block_fonts_not_photos_nor_pages(attach):
    blocked = attach.AD_HOSTS + attach.READ_ONLY
    for url in ["https://ovi.rdw.nl/media/material-symbols-rounded-HFC5LLTN.woff2",
                "https://fonts.gstatic.com/s/roboto/v30/KFOmCnqEu92Fr1Mu4mxK.woff2?v=2",
                "https://www.googletagmanager.com/gtm.js?id=GTM-X"]:
        assert _blocked(blocked, url), url
    # photos are answered by PhotoStub instead (blocked, Marktplaats drops its cards' photos); pages always load
    for url in ["https://images.marktplaats.com/api/v1/hz-mp-pro-listing/images/9e1a?rule=ecg_mp_eps$_85",
                "https://books.toscrape.com/media/cache/5d/72/5d72.jpg",
                "https://ovi.rdw.nl/?kenteken=HDN31S", "https://shop.gift/woff-guide", "https://x.nl/fonts.html"]:
        assert not _blocked(blocked, url), url


def test_a_page_that_only_says_it_is_loading_is_not_settled(attach):
    import re
    rx = re.compile(attach.LOADING, re.I | re.M)
    assert rx.search("Aan het laden... een moment geduld a.u.b.\n\nOnze websites werken niet met Internet Explorer 11")
    assert rx.search("Loading…")
    assert not rx.search("PEUGEOT\n208\nVul hier uw kenteken in\nVoertuiggegevens met kenteken gevonden")
    assert not rx.search("Downloading your invoices is free")


# ---- a PDF is read, or says it was not (#57) -------------------------------------------------------------------------

def _tiny_pdf(text="Conditions generales de vente"):
    """A one-page PDF with a text layer, written by hand (no library): header, objects, xref, trailer."""
    stream = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode()
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
            b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    out, offsets = b"%PDF-1.4\n", []
    for i, body in enumerate(objs, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % i + body + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1) + b"".join(b"%010d 00000 n \n" % o for o in offsets)
    return out + b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, xref)


def test_a_pdf_is_read_through_pdftotext_and_says_so(attach, monkeypatch):
    import shutil
    if not shutil.which("pdftotext"):
        pytest.skip("pdftotext (poppler-utils) is not installed on this machine")
    monkeypatch.setattr(attach, "pdf_bytes", lambda session: (_tiny_pdf(), None))
    got = attach.read_pdf("s", 10_000)
    assert got["text"] == "Conditions generales de vente"
    assert got["pdf"]["extracted"] is True and got["pdf"]["pages"] == 1 and got["pdf"]["chars"] == 29
    assert got["pdf"]["bytes"] == len(_tiny_pdf()) and "error" not in got["pdf"] and "truncated" not in got["pdf"]
    cut = attach.read_pdf("s", 10)
    assert cut["text"] == "Conditions" and cut["pdf"]["truncated"] is True and cut["pdf"]["chars"] == 29


def test_a_pdf_that_is_only_shown_is_saved_when_asked(attach, monkeypatch, tmp_path):
    tmp_path = tmp_path / "save"
    tmp_path.mkdir()
    monkeypatch.setattr(attach, "pdf_bytes", lambda s: (b"%PDF-1", None))
    monkeypatch.setattr(attach, "pdf_text", lambda d: ("Total 12", 1, None))
    monkeypatch.setattr(attach, "evaluate", lambda s, js, **k: "https://a.test/x/Invoice%202026-12.pdf?t=1")
    attach.read_pdf("s", 100)
    assert not list(tmp_path.iterdir())
    monkeypatch.setenv("BROWSIE_SAVE_DIR", str(tmp_path))
    attach.read_pdf("s", 100)
    assert [p.name for p in tmp_path.iterdir()] == ["Invoice-2026-12.pdf"]


def test_a_pdf_that_cannot_be_read_never_looks_like_an_empty_page(attach, monkeypatch):
    """#57: `chars: 0, needs: null` said nothing. Whatever stops the reading is written in `pdf.error`."""
    monkeypatch.setattr(attach, "pdf_bytes", lambda session: (b"%PDF-1.4 whatever", None))
    monkeypatch.setattr("shutil.which", lambda name: None)
    no_tool = attach.read_pdf("s", 100)
    assert no_tool["text"] == "" and no_tool["pdf"]["extracted"] is False and no_tool["pdf"]["bytes"] == 17
    assert "pdftotext is not installed" in no_tool["pdf"]["error"]
    monkeypatch.setattr(attach, "pdf_bytes", lambda session: (None, "PDF too large to read here (50 MB, the limit is 40 MB)"))
    big = attach.read_pdf("s", 100)
    assert big == {"text": "", "pdf": {"extracted": False, "error": "PDF too large to read here (50 MB, the limit is 40 MB)"}}


def test_a_scanned_pdf_says_it_has_no_text_layer(attach, monkeypatch):
    import subprocess
    monkeypatch.setattr(attach, "pdf_bytes", lambda session: (b"%PDF-1.4 scan", None))
    monkeypatch.setattr("shutil.which", lambda name: "/usr/bin/pdftotext")
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 0, stdout=b"\f\f\f", stderr=b""))
    got = attach.read_pdf("s", 100)
    assert got["text"] == "" and got["pdf"]["extracted"] is False and got["pdf"]["pages"] == 3
    assert "no text layer" in got["pdf"]["error"]


def test_a_read_of_a_pdf_tab_carries_its_text_and_the_pdf_status(attach, monkeypatch):
    monkeypatch.setattr(attach, "pace", lambda url, gap, egress=None: 0)
    monkeypatch.setattr(attach, "load", lambda session, url, timeout=15.0: None)
    monkeypatch.setattr(attach, "visible_text", lambda s: "")
    monkeypatch.setattr(attach, "probe", lambda s: {})
    monkeypatch.setattr(attach, "refuse_consent", lambda s: None)
    monkeypatch.setattr(attach, "mark_visit", lambda *a, **k: None)
    kept = []
    monkeypatch.setattr(attach, "keep_page", lambda *a, **k: kept.append(a))
    monkeypatch.setattr(attach, "is_pdf", lambda s: True)
    monkeypatch.setattr(attach, "read_pdf", lambda s, n: {"text": "Article 1", "pdf": {"extracted": True, "pages": 4, "chars": 9, "bytes": 99}})
    monkeypatch.setattr(attach, "read_page", lambda *a, **k: {"url": "https://x.fr/cgv.pdf", "title": "", "text": "", "links": None, "images": None})
    scrolled = []
    monkeypatch.setattr(attach, "evaluate", lambda s, expr, **kw: scrolled.append(expr))
    a = type("A", (), {"pause": (0, 0), "click": None, "links": None, "text_chars": 100, "link_cards": False, "images": False,
                       "scroll": 3, "page_data": False, "task": 7})()
    rec, needs = attach.read_at(a, "s", "https://x.fr/cgv", 1)
    assert needs is None and rec["needs"] is None and rec["text"] == "Article 1"
    assert rec["pdf"] == {"extracted": True, "pages": 4, "chars": 9, "bytes": 99} and rec["final_url"] == "https://x.fr/cgv.pdf"
    assert "scroll_end" not in rec and not scrolled   # nothing to scroll in the viewer
    assert kept and kept[0][4] == "Article 1"        # `--cached` serves the text later


def test_a_page_that_is_not_a_pdf_is_left_alone(attach, monkeypatch):
    monkeypatch.setattr(attach, "evaluate", lambda s, expr, **kw: "text/html")
    assert attach.is_pdf("s") is False
    monkeypatch.setattr(attach, "evaluate", lambda s, expr, **kw: "application/pdf")
    assert attach.is_pdf("s") is True
    monkeypatch.setattr(attach, "evaluate", lambda s, expr, **kw: (_ for _ in ()).throw(RuntimeError("gone")))
    assert attach.is_pdf("s") is False


# ---- jev going round in circles (#58) ---------------------------------------------------------------------------------

# What task 720 recorded on amazon.fr (events 12247 and 12298, 2026-11-20): jev opens the « Livrer à » window, closes it
# unused, opens it again, 30 times over, until upstream's 60-action budget. The same link is read with a line break and
# a zero-width mark inside from one look to the next.
OPEN = "Votre adresse de livraison: 97400‌"
OPEN_AGAIN = "Votre adresse de livraison: \n                 97400‌"


def _hist(*steps):
    return [{"action": a, "kind": k, "text": t} for a, k, t in (s if len(s) == 3 else (*s, None) for s in steps)]


def test_a_two_action_cycle_is_a_loop_after_three_rounds(attach):
    row = [(OPEN, "click"), ("Close", "click")]
    assert not attach.looping(_hist(*row * 2))                       # two rounds: still a person's hesitation
    assert attach.looping(_hist(*row * 3))                           # three rounds: it was 55 s and 60 actions
    assert attach.looping(_hist((OPEN_AGAIN, "click"), ("Close", "click"), (OPEN, "click"), ("Close", "click"),
                                (OPEN_AGAIN, "click"), ("Close", "click")))   # the same link, spaced differently
    assert attach.looping(_hist(("Next", "click"), ("A", "click"), ("B", "click")) * 3)   # a cycle of three


def test_progress_is_not_a_cycle(attach):
    add = [("Ajouter", "click"), ("Nom", "fill")]
    assert not attach.looping(_hist(("Ajouter", "click", None), ("Nom", "fill", "Ann"), ("Ajouter", "click", None),
                                    ("Nom", "fill", "Bob"), ("Ajouter", "click", None), ("Nom", "fill", "Cléo")))
    assert attach.looping(_hist(*[("Ajouter", "click"), ("Nom", "fill", "Ann")] * 3))   # the same words again and again
    assert not attach.looping(_hist(("Scroll down", "scroll"), ("Scroll up", "scroll")) * 3)   # nothing to click
    assert not attach.looping(_hist(("A", "click"), ("B", "click"), ("C", "click"), ("A", "click"), ("B", "click")))
    assert not attach.looping(_hist(*add * 2)) and attach.cycle_of([]) == []
