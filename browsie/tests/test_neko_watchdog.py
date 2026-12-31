"""worker/neko-watchdog.js (issue #164): the Neko screen that used to stay frozen on its last frame when the media connection
died now says so and reloads itself once the host answers, and leaves Neko's own « kicked » alone. Run in a real headless Chrome
against a page that plays Neko's part (a fake peer connection and a fake signalling socket the test drives); the end-to-end
proof on a real Neko worker (media proxy cut, before and after) is in the issue's closing comment."""
import http.server
import json
import shutil
import socket
import subprocess
import threading
import time
import urllib.request
from pathlib import Path

import pytest

from browsie.cdp import CDP

CHROME = shutil.which("google-chrome") or shutil.which("chromium") or shutil.which("chromium-browser")
SCRIPT = Path(__file__).resolve().parents[2] / "worker" / "neko-watchdog.js"

PAGE = """<!doctype html><html><head><script>
class FakePC extends EventTarget { constructor() { super(); this.iceConnectionState = "new"; this.connectionState = "new"; }
  close() { this.iceConnectionState = this.connectionState = "closed"; } }
class FakeWS extends EventTarget { constructor(u) { super(); this.url = u; } }
window.RTCPeerConnection = FakePC; window.WebSocket = FakeWS;
window.__pcs = []; window.__reloads = 0;
</script><script src="/neko-watchdog.js"></script></head><body><script>
const W = window.__nekoWatchdog; W.realReload = W.reload; W.reload = () => { window.__reloads++; }; W.GRACE = 400; W.PROBE = 150; W.RETRY_WAIT = 800;
window.pc = location.search === "?refused" ? null : new RTCPeerConnection(); window.ws = new WebSocket("ws://" + location.host + "/ws?password=x");
const set = (s) => { pc.iceConnectionState = s; pc.connectionState = s === "disconnected" ? "disconnected" : s; };
window.set = set;
</script></body></html>"""


class Host(http.server.BaseHTTPRequestHandler):
    answering = True

    def log_message(self, *a):
        pass

    def do_GET(self):
        if self.path.startswith("/favicon-16x16.png"):
            self.send_response(200 if Host.answering else 503)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        body = PAGE.encode() if self.path.split("?")[0] == "/" else SCRIPT.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", "text/html" if self.path.split("?")[0] == "/" else "application/javascript")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


@pytest.fixture()
def tab(tmp_path):
    if not CHROME:
        pytest.skip("no Chrome")
    Host.answering = True
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Host)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    proc = subprocess.Popen([CHROME, "--headless=new", "--no-sandbox", "--disable-gpu", f"--remote-debugging-port={port}",
                             f"--user-data-dir={tmp_path}", "about:blank"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(60):
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{port}/json/version", timeout=1)
                break
            except OSError:
                time.sleep(0.25)
        else:
            pytest.skip("Chrome did not start")
        b = CDP(port)
        target = b.call("Target.createTarget", url="about:blank")["targetId"]
        b.close()
        c = CDP(port, timeout=20, target=target)
        c.call("Page.enable")
        c.call("Page.navigate", url=f"http://127.0.0.1:{srv.server_address[1]}/")
        time.sleep(0.8)
        yield c
        c.close()
    finally:
        proc.terminate()
        proc.wait(5)
        srv.shutdown()


def js(c, expr):
    r = c.call("Runtime.evaluate", expression=expr, returnByValue=True)
    assert not r.get("exceptionDetails"), r
    return r["result"].get("value")


def banner(c):
    return js(c, "(document.querySelector('[role=alert]') || {}).textContent || ''")


def wait_for(fn, timeout=5):
    end = time.time() + timeout
    while time.time() < end:
        v = fn()
        if v:
            return v
        time.sleep(0.1)
    return fn()


def test_lost_media_shows_a_message_then_reloads_once_the_host_answers(tab):
    js(tab, "set('connected')")
    assert wait_for(lambda: js(tab, "__nekoWatchdog.state") == "live") and banner(tab) == ""
    js(tab, "set('disconnected')")                              # the viewer's tailscaled restarted: ICE gives up, the last frame stays
    assert wait_for(lambda: "Video connection lost" in banner(tab))
    assert "Reload" in banner(tab)                              # the button for whoever does not want to wait
    assert wait_for(lambda: js(tab, "__reloads") >= 1)
    assert js(tab, "sessionStorage.getItem('nekoWatchdog')")    # the retry count survives the reload


def test_a_hiccup_that_heals_by_itself_is_left_alone(tab):
    js(tab, "set('connected')")
    time.sleep(0.8)
    js(tab, "set('disconnected')")
    time.sleep(0.2)                                             # shorter than the grace period
    js(tab, "set('connected')")
    time.sleep(1.2)
    assert js(tab, "__reloads") == 0 and banner(tab) == ""


def test_no_reload_while_the_host_does_not_answer(tab):
    js(tab, "set('connected')")
    time.sleep(0.8)
    Host.answering = False                                      # tailscale still down: a reload would land on an error page
    js(tab, "set('disconnected')")
    assert wait_for(lambda: "Video connection lost" in banner(tab))
    time.sleep(1.0)
    assert js(tab, "__reloads") == 0
    Host.answering = True
    assert wait_for(lambda: js(tab, "__reloads") >= 1)


def test_neko_kicking_us_is_respected(tab):
    js(tab, "set('connected')")
    time.sleep(0.8)
    js(tab, "ws.dispatchEvent(new MessageEvent('message', {data: JSON.stringify({event: 'system/disconnect', message: 'kicked'})}))")
    js(tab, "set('closed')")
    time.sleep(1.5)
    assert js(tab, "__reloads") == 0 and js(tab, "__nekoWatchdog.state") == "stopped"


def test_a_screen_neko_did_not_let_in_is_not_reloaded(tab):
    """Wrong password: Neko says so, then closes, without ever opening a peer (read on a real one). Its own screen tells."""
    tab.call("Page.navigate", url=js(tab, "location.origin") + "/?refused")
    time.sleep(0.8)
    js(tab, "ws.dispatchEvent(new MessageEvent('message', {data: JSON.stringify({event: 'system/disconnect', message: 'Unauthorized'})}));"
            "ws.dispatchEvent(new Event('close'))")
    time.sleep(1.5)
    assert js(tab, "pc") is None and js(tab, "__reloads") == 0 and banner(tab) == ""


@pytest.mark.parametrize("end", ["set('failed')", "ws.dispatchEvent(new Event('close')); set('closed')"])   # the browser gives up, or Neko does (15 s)
def test_a_first_connection_that_fails_is_tried_again(tab, end):
    """A computer too busy to answer in time: the screen stayed black for good (an Intel Mac, 2026-12-31)."""
    js(tab, "set('connecting')")
    time.sleep(1.2)
    assert js(tab, "__reloads") == 0 and banner(tab) == ""      # still at it: left alone
    js(tab, end)
    assert wait_for(lambda: js(tab, "__reloads") >= 1)


def test_a_reload_opens_the_link_with_its_credentials_again(tab):
    """Neko takes them off the address once read, and forgets the session when it gives up: a plain reload showed its sign-in form."""
    origin = js(tab, "location.origin")
    tab.call("Page.addScriptToEvaluateOnNewDocument", source="addEventListener('DOMContentLoaded', () => { window.__loaded = location.search; history.replaceState(null, '', '/'); })")
    tab.call("Page.navigate", url=origin + "/?usr=a&pwd=b")
    time.sleep(0.8)
    assert js(tab, "location.search") == ""
    js(tab, "window.__old = 1; __nekoWatchdog.realReload()")
    assert wait_for(lambda: js(tab, "window.__old === undefined && window.__loaded") == "?usr=a&pwd=b")


def test_each_reload_leaves_more_time_to_connect(tab):
    js(tab, "sessionStorage.setItem('nekoWatchdog', JSON.stringify({n: 4})); location.reload()")
    time.sleep(2.2)                                             # past one RETRY_WAIT (800 ms), short of four
    assert js(tab, "__reloads") == 0 and "Reconnecting" in banner(tab)
    assert wait_for(lambda: js(tab, "__reloads") >= 1)


def test_a_dead_signalling_socket_with_lost_media_does_not_wait_for_the_grace_period(tab):
    js(tab, "__nekoWatchdog.GRACE = 60000; set('connected')")
    time.sleep(0.8)
    js(tab, "set('disconnected'); ws.dispatchEvent(new Event('close'))")
    assert wait_for(lambda: js(tab, "__reloads") >= 1, timeout=3)


def test_it_gives_up_with_a_reload_button_after_too_many_tries(tab):
    js(tab, "sessionStorage.setItem('nekoWatchdog', JSON.stringify({n: __nekoWatchdog.MAX_TRIES})); set('connected')")
    time.sleep(0.8)
    js(tab, "set('disconnected')")
    assert wait_for(lambda: "could not be restored" in banner(tab))
    assert js(tab, "__nekoWatchdog.state") == "stopped" and js(tab, "__reloads") == 0
    assert js(tab, "document.querySelector('[role=alert] button').hidden") is False
