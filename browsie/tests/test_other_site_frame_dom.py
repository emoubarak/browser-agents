"""A frame of another site (Cloudflare's Turnstile) on a take-over, in a real Chrome: whole at the density of a phone or of a PC, in the
picture too, a tap reaches it, and Cloudflare's own frame leaves the browser its identity (LWS, 2027-01-02)."""
import base64
import http.server
import shutil
import socket
import subprocess
import threading
import time
import urllib.request

import pytest

from browsie import phone, remote
from browsie.cdp import CDP

CHROME = shutil.which("google-chrome") or shutil.which("chromium") or shutil.which("chromium-browser")
WIDGET = """<!doctype html><body style="margin:0;background:#00f;height:65px"><script>window.seen = [];
for (const k of ["click", "touchstart"]) addEventListener(k, e => seen.push([k, Math.round(e.clientX || e.touches[0].clientX), e.isTrusted]));
window.sizes = 0; addEventListener("resize", () => sizes++);</script>"""
PAGE = """<!doctype html><meta name=viewport content="width=device-width,initial-scale=1"><body style="margin:0;height:3000px"><div id=c style="padding:40px 20px"></div>
<script>function add(h) { const f = document.createElement("iframe"); f.src = "http://" + h + ":%d/widget"; f.style = "width:300px;height:65px;border:0;display:block"; c.append(f); }
if (location.hash) add(location.hash.slice(1))</script>"""


@pytest.fixture(scope="module")
def chrome(tmp_path_factory):
    if not CHROME:
        pytest.skip("no Chrome")

    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            body = (WIDGET if self.path == "/widget" else PAGE % web).encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(body)
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    web = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    proc = subprocess.Popen([CHROME, "--headless=new", "--no-sandbox", "--disable-gpu", "--site-per-process", f"--remote-debugging-port={port}",
                             "--host-resolver-rules=MAP *.test 127.0.0.1",
                             f"--user-data-dir={tmp_path_factory.mktemp('chrome')}", "about:blank"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(60):
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{port}/json/version", timeout=1)
                break
            except OSError:
                time.sleep(0.25)
        else:
            pytest.skip("Chrome did not start")
        yield port, web
    finally:
        proc.terminate()
        proc.wait(10)
        srv.shutdown()


@pytest.fixture
def take(chrome, monkeypatch):
    """A take-over session on a page with a frame of `host` (none: added later), and what that frame says."""
    monkeypatch.setenv("STEALTH", "1")
    monkeypatch.setattr(remote, "translating", lambda: False)
    monkeypatch.setattr(remote, "mark_bars", lambda *a: None)
    monkeypatch.setattr(remote.Session, "journal", lambda *a: None)
    port, web = chrome
    opened = []

    def start(host="", view="phone"):
        b = CDP(port)
        target = b.call("Target.createTarget", url=f"http://a.test:{web}/{'#' + host if host else ''}")["targetId"]
        b.close()
        time.sleep(0.8)
        s = remote.Session(1, port, target, view=view)
        opened.append(s)

        def inside(js):
            b = CDP(port)
            found = [x for x in b.call("Target.getTargets")["targetInfos"] if x["type"] == "iframe" and x["parentId"] == target]
            b.close()
            f = CDP(port, target=found[0]["targetId"])
            try:
                return phone.evaluate(f, js)
            finally:
                f.close()
        return s, inside
    yield start
    for s in opened:
        s.close()


def blue(s):
    """The box of the frame in the picture, in CSS pixels of the page (the picture is read by Chrome itself)."""
    data = s.capture(quality=90)
    assert remote.jpeg_size(base64.b64decode(data)) == (round(s.size[0] * s.size[2]), round(s.size[1] * s.size[2]))
    box = phone.evaluate(s.cdp, """(async () => { const im = new Image(); im.src = "data:image/jpeg;base64,%s"; await im.decode();
      const k = new OffscreenCanvas(im.width, im.height).getContext("2d"); k.drawImage(im, 0, 0);
      const d = k.getImageData(0, 0, im.width, im.height).data; let x0 = 1e9, y0 = 1e9, x1 = 0, y1 = 0;
      for (let y = 0, i = 0; y < im.height; y++) for (let x = 0; x < im.width; x++, i += 4)
        if (d[i] < 100) { x0 = Math.min(x0, x); y0 = Math.min(y0, y); x1 = Math.max(x1, x + 1); y1 = Math.max(y1, y + 1); }
      return [x0, y0, x1, y1]; })()""" % data, await_promise=True)
    return [round(v / s.size[2]) for v in box]


@pytest.mark.parametrize("view", ["phone", "pc"])
def test_the_frame_of_another_site_is_whole(take, view):
    s, inside = take("b.test", view)
    s.fit(448, 745, 2)
    time.sleep(0.5)
    assert inside("[innerWidth, innerHeight]") == [300, 65]
    assert blue(s) == [20, 40, 320, 105]
    sizes = inside("sizes")
    s.cdp.call("Runtime.evaluate", expression="scrollTo(0, 30)")
    time.sleep(0.2)
    assert blue(s) == [20, 10, 320, 75]   # the picture is the screen, not the top of the page
    assert inside("sizes") == sizes       # taking it does not resize the frame


def test_a_frame_that_comes_later_is_whole_too(take):
    s, inside = take()
    s.fit(448, 745, 2)
    assert not s.flat and phone.evaluate(s.cdp, "devicePixelRatio") == 2
    s.cdp.call("Runtime.evaluate", expression="add('b.test')")
    time.sleep(0.8)
    s.checked = 0
    s.fit(448, 745, 2)
    time.sleep(0.4)
    assert inside("[innerWidth, innerHeight]") == [300, 65] and blue(s) == [20, 40, 320, 105]
    assert s.touch and phone.evaluate(s.cdp, "navigator.userAgent.includes('Android')")   # not a check of the browser: a phone, as before


@pytest.mark.parametrize("late", [False, True])
def test_cloudflare_sees_one_browser_and_the_tap(take, monkeypatch, late):
    monkeypatch.setattr(remote.Session, "CHECKS", ("check.test",))   # its real name only answers over https
    s, inside = take("" if late else "check.test")
    s.fit(448, 745, 2)
    if late:
        assert s.touch
        s.cdp.call("Runtime.evaluate", expression="add('check.test')")
        time.sleep(0.8)
        s.checked = 0
        s.fit(448, 745, 2)
    time.sleep(0.4)
    assert s.own and not s.touch
    assert phone.evaluate(s.cdp, "navigator.userAgent") == inside("navigator.userAgent")
    for kind, buttons in (("mousePressed", 1), ("mouseReleased", 0)):   # what /tap sends without touch
        s.cdp.call("Input.dispatchMouseEvent", type=kind, x=270, y=70, button="left", buttons=buttons, clickCount=1)
    time.sleep(0.2)
    assert inside("seen") == [["click", 250, True]]   # past the 150 px the frame was cut to


def test_a_picture_taken_once_the_document_changed_is_not_the_old_page(take):
    """What lets remote.py say the second picture is the new page's: Chrome may keep the old page's pixels until the new one paints."""
    s, _ = take()
    s.fit(448, 745, 2)
    color = """(async () => { const im = new Image(); im.src = "data:image/jpeg;base64,%s"; await im.decode();
      const k = new OffscreenCanvas(8, 8).getContext("2d"); k.drawImage(im, 0, 0, 8, 8); return [...k.getImageData(4, 4, 1, 1).data].slice(0, 3); })()"""
    for turn in range(12):
        s.cdp.call("Runtime.evaluate", expression="document.body.style.background = '#f00'")
        assert phone.evaluate(s.cdp, color % s.capture(quality=80), await_promise=True)[1] < 60   # red
        old = s.ctl("doc()")
        s.cdp.call("Runtime.evaluate", expression=f"location.href = '/next{turn}'")
        end = time.time() + 5
        while s.ctl("doc()") in (None, old) and time.time() < end:
            pass
        assert s.ctl("doc()") not in (None, old)
        data = s.capture(quality=80)
        time.sleep(0.15)
        assert phone.evaluate(s.cdp, color % data, await_promise=True)[1] > 200   # white: the new page, never the red one
