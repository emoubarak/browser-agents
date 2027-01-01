"""The made-up sites of the films, one file each in sites/: HOSTS, get(host, path, query), post(host, path, form). Every page that opens, every box filled
in and every form sent is told on the output (« _ev {json} »), where film.py reads it.
serve.py PORT [--tls DIR]      serve.py 80 --proxy   (the pretend proxy of the studio, for the pages read many at once)"""
import base64
import http.server
import importlib
import json
import random
import re
import sys
import threading
import time
from pathlib import Path
from urllib.parse import parse_qs, urlparse

R = Path(__file__).resolve().parent
sys.path[:0] = [str(R), str(R / "sites")]
SITES = [importlib.import_module(f.stem) for f in sorted((R / "sites").glob("*.py"))]
_B = {}


def inside(page, small=False):
    """Pages read many at once are opened without their pictures: these carry them inside."""
    def b(m):
        k = m[1] + str(small)
        if k not in _B:
            f = R / m[1].lstrip("/")
            f = R / "small" / f.name if small and (R / "small" / f.name).exists() else f
            _B[k] = f"data:{'font/woff2' if f.suffix == '.woff2' else 'image/webp'};base64," + base64.b64encode(f.read_bytes()).decode() if f.exists() else m[1]
        return _B[k]
    return re.sub(r"(?<=[\"(])(/(?:web/[\w-]+\.webp|geist\.woff2))(?=[\")])", b, page)


class H(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a): pass

    def host(self): return (self.headers.get("Host") or "").split(":")[0].removeprefix("www.")

    def say(self, k): sys.stdout.write("_ev " + json.dumps({"t": time.time(), "host": self.host(), "k": k}) + "\n"); sys.stdout.flush()

    def out(self, body, kind="text/html; charset=utf-8", code=200, **h):
        b = body if isinstance(body, bytes) else body.encode()
        self.send_response(code)
        for k, v in {"Content-Type": kind, "Content-Length": str(len(b)), **{k.replace("_", "-"): v for k, v in h.items()}}.items(): self.send_header(k, v)
        self.end_headers()
        self.wfile.write(b)

    def site(self): return next((s for s in SITES if self.host() in s.HOSTS), None)

    def do_GET(self):
        if "ipify" in self.path:
            n = self.server.server_port
            return self.out(json.dumps({"ip": f"198.18.{n // 250}.{n % 250 + 1}"}), "application/json", Access_Control_Allow_Origin="*")
        if "--proxy" in sys.argv: time.sleep(random.uniform(.8, 2.4))   # what a residential line takes
        u = urlparse(self.path)
        f = (R / u.path[1:]).resolve()
        if u.path.endswith((".webp", ".woff2")) and f.is_relative_to(R) and f.is_file():
            return self.out(f.read_bytes(), "image/webp" if f.suffix == ".webp" else "font/woff2")
        s, p = self.site(), u.path.rstrip("/") or "/"
        page = s and s.get(self.host(), p, {k: v[0] for k, v in parse_qs(u.query).items()})
        if not page: return self.out("<h1>Page not found</h1>", code=404)
        self.say("open " + p)
        self.out(inside(page, 'class="grid"' in page))

    def do_POST(self):
        b = self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode(errors="replace")
        p = urlparse(self.path).path
        if p == "/_reset":   # before each take: a site keeps nothing of the one before
            s = self.site()
            getattr(s, "reset", lambda: None)()
            return self.out("", code=204)
        if p == "/_ev":
            self.say(b[:80])
            return self.out("", code=204)
        s = self.site()
        r = s and s.post(self.host(), p, json.loads(b) if b.startswith("{") else {k: v[0] for k, v in parse_qs(b).items()})
        if not r: return self.out("no", code=404)
        self.say("sent " + p)
        self.out(inside(r) if r.startswith("<") else r, **({} if r.startswith("<") else {"kind": "text/plain"}))

    def do_CONNECT(self):   # the pretend proxy's tunnel, to the studio's own sites only
        import select
        import socket
        h = self.path.split(":")[0]
        self.close_connection = True
        if "--proxy" not in sys.argv or not h.endswith(".example"): return self.out("", code=502)
        time.sleep(random.uniform(.8, 2.4))
        s = socket.create_connection((h, 443), 8)
        self.wfile.write(b"HTTP/1.1 200 OK\r\n\r\n")
        self.wfile.flush()
        q, ends = select.poll(), {self.connection.fileno(): (self.connection, s), s.fileno(): (s, self.connection)}
        for n in ends: q.register(n, select.POLLIN)
        with s:
            while True:
                r = q.poll(60000)
                if not r: return
                for n, _ in r:
                    b = ends[n][0].recv(65536)
                    if not b: return
                    ends[n][1].sendall(b)


if "--proxy" in sys.argv:
    import selectors
    import socket
    import types
    sel = selectors.DefaultSelector()
    for port in range(10000, 20000):
        k = socket.create_server(("0.0.0.0", port), backlog=64)
        sel.register(k, selectors.EVENT_READ, types.SimpleNamespace(server_port=port, server_name="demo"))
    print("ready", flush=True)

    def serve(c, a, srv):
        try: H(c, a, srv)
        except OSError: pass
        finally: c.close()
    while True:
        for key, _ in sel.select():
            c, a = key.fileobj.accept()
            threading.Thread(target=serve, args=(c, a, key.data), daemon=True).start()
if "--tls" in sys.argv:
    import ssl
    d = Path(sys.argv[sys.argv.index("--tls") + 1])
    t = http.server.ThreadingHTTPServer(("0.0.0.0", 443), H)
    c = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    c.load_cert_chain(d / "site.pem", d / "site.key")
    t.socket = c.wrap_socket(t.socket, server_side=True, do_handshake_on_connect=False)
    threading.Thread(target=t.serve_forever, daemon=True).start()
http.server.ThreadingHTTPServer(("0.0.0.0" if "--tls" in sys.argv else "127.0.0.1", int(sys.argv[1])), H).serve_forever()
