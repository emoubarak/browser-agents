#!/usr/bin/env python3
"""Local relay for a worker that leaves through a residential proxy (a profile added with `--proxy`).

Chrome cannot authenticate to a proxy on its own, so it is pointed (managed policy, see entrypoint.sh) at this relay on
127.0.0.1:3128, which adds the credentials and forwards everything to the provider's sticky port: one port = one exit
IP for the life of the worker. Nothing is ever sent direct: if the provider fails, Chrome gets a 502 (fails closed).

`GET http://127.0.0.1:3128/stats` (inside the container) gives the bytes sent and received per host since start: what
the provider bills. A summary is also logged every minute (supervisord log).

Parallel reads (bin/browser-attach --contexts): POOL more listeners, 127.0.0.1:3200+k, one per browser context, each on its
own sticky port, so one Chrome reads through as many exit IPs. A slot has no port until `GET /slot?k=K&port=P` gives it
one (until then it answers 502: never direct); giving a new port closes the slot's open tunnels (a new IP at once).
`port=0` takes it back at the end of a read (its port goes back to the machine's pool, maybe to another context).

The task's terminal (`admin exec`, a container with no network at all) reaches the main listener through a Unix socket
(RELAY_SOCK, a folder shared by both containers): same sticky port, so the same exit IP as the browser. It may not
pick slots or rotate the IP: the browser owns those.

Direct mode (no PROXY_PORT: a worker on this machine's IP): only that socket, for the terminal of an ordinary task. It
connects straight out, to PUBLIC addresses only, checked after resolution (no loopback, LAN, tailnet 100.64/10,
link-local): the tailnet reaches every browser's CDP port and the back-offices.

A task given precise sites (« Sites autorisés », issue #2): its terminal reaches those sites only, in both modes. The
host writes them at each `admin exec` into TERMINAL_SITES (in the profile folder: the terminal mounts /relay and
/files read-write, never /profile), read here on every connection; no file is a free search, an unreadable one
refuses everything. `GET /terminal-sites` on the terminal socket says what is enforced (admin exec checks it, so an
older relay without this check is refused instead of trusted).
"""
import asyncio
import base64
import ipaddress
import json
import os
import re
import socket
import time

DIRECT = not os.environ.get("PROXY_PORT")
TERMINAL_SITES = os.environ.get("TERMINAL_SITES") or "/profile/jev-terminal-sites.json"


def terminal_sites():
    """None: the task searches freely; else the only sites its terminal may reach ([] when the file is unreadable)."""
    try:
        with open(TERMINAL_SITES) as f:
            sites = json.load(f).get("sites")
    except FileNotFoundError:
        return None
    except (OSError, ValueError, AttributeError):
        return []
    return [str(x).lower() for x in sites] if isinstance(sites, list) else []


def site_allowed(host: str, sites) -> bool:
    host = (host or "").strip("[]").rstrip(".").lower()
    return sites is None or any(host == s or host.endswith("." + s) for s in sites)


CONNECT_RX = re.compile(rb"([A-Za-z0-9.-]+):([0-9]{1,5})")
ABSOLUTE_RX = re.compile(rb"http://([A-Za-z0-9.-]+)(?::[0-9]{1,5})?(?:[/?][^\s@\\]*)?")


def target_host(method: bytes, target: bytes) -> str:
    """The host a terminal's proxy request goes to, read strictly: `host:port` of a CONNECT, the host of an absolute
    http:// URL; "" for anything else (a userinfo `@`, a backslash, odd characters: a provider could read such a line
    otherwise than this relay, review of #2), which is then refused."""
    m = (CONNECT_RX if method == b"CONNECT" else ABSOLUTE_RX).fullmatch(target)
    return m.group(1).decode().lower() if m else ""
if DIRECT:
    UP, AUTH = [None, None], b""
else:
    UP = [os.environ["PROXY_HOST"], int(os.environ["PROXY_PORT"])]   # [host, sticky port]: `/rotate` swaps the port
    # country and session length ride in the username (the proxy provider): French IPs, the same IP for up to 120 min
    USER = os.environ["PROXY_USER"] + os.environ.get("PROXY_PARAMS", "__cr.fr;sessttl.120")
    AUTH = b"Proxy-Authorization: Basic " + base64.b64encode(f"{USER}:{os.environ['PROXY_PASS']}".encode()) + b"\r\n"
DROP = (b"proxy-authorization:", b"proxy-connection:", b"connection:", b"keep-alive:")
# Chrome's own background traffic, through a billed residential IP: its on-device models (gvt1), its components and
# Safe Browsing updates, the sign-in pings. Measured 2026-12-01 on a proxied worker: 1,04 MB from one gvt1 host and
# 433 kB from www.gstatic.com for three pages read (45 % of what the worker billed that run). A page of a task never
# needs these; Chrome survives a 502. RELAY_BLOCK_HOSTS overrides the list (comma separated, matched as a suffix).
DEFAULT_BLOCK_HOSTS = "gvt1.com,gstatic.com,update.googleapis.com,clients1.google.com,clients2.google.com,"
"accounts.google.com,optimizationhints-pa.googleapis.com"
# accounts.google.com and the Safe Browsing hints: Chrome asks, a proxied page never needs them, and the provider bills
# the answer. RELAY_BLOCK_HOSTS (empty means the default: the compose file passes it empty when unset) overrides it.
BLOCK_HOSTS = tuple(h.strip().lower() for h in (os.environ.get("RELAY_BLOCK_HOSTS") or DEFAULT_BLOCK_HOSTS).split(",") if h.strip())
BLOCKED: dict[str, int] = {}   # host -> times refused through this relay


def blocked(host: str) -> bool:
    """A host this relay never sends through the billed residential IP (Chrome's own traffic). Direct mode (a worker
    on this machine's IP) blocks nothing: there the terminal goes straight out and a refused host would only fail."""
    return bool(BLOCK_HOSTS) and not DIRECT and host.lower().endswith(BLOCK_HOSTS)
STATS: dict[str, list[int]] = {}   # host -> [bytes up, bytes down]
STARTED = time.time()
LIVE: set = set()   # open client sockets: closed on /rotate so Chrome reconnects (a kept-alive tunnel keeps the old IP)
PORTS = (10000, 19999)   # the provider's sticky ports: each one is its own exit IP
POOL_BASE, POOL = int(os.environ.get("PROXY_POOL_BASE") or 3200), int(os.environ.get("PROXY_POOL") or 256)   # parallel-read slots: 127.0.0.1:3200+k
SLOTS: dict[int, int] = {}   # slot -> its sticky port
SLOT_LIVE: dict[int, set] = {}


def count(host: str, up: int = 0, down: int = 0) -> None:
    s = STATS.setdefault(host, [0, 0])
    s[0] += up
    s[1] += down


async def pipe(reader, writer, host: str, up: bool) -> None:
    try:
        while data := await reader.read(65536):
            count(host, *((len(data), 0) if up else (0, len(data))))
            writer.write(data)
            await writer.drain()
    except (OSError, asyncio.CancelledError):   # resets, timeouts: both sides get closed below
        pass
    finally:
        try:
            writer.close()
        except Exception:
            pass


def stats() -> dict:
    total = [sum(v[0] for v in STATS.values()), sum(v[1] for v in STATS.values())]
    hosts = sorted(STATS.items(), key=lambda kv: -(kv[1][0] + kv[1][1]))
    return {"since": STARTED, "up": total[0], "down": total[1], "blocked": BLOCKED,
           "hosts": {h: {"up": u, "down": d} for h, (u, d) in hosts}}


def _reply(cw, body: dict, status: bytes = b"200 OK") -> None:
    data = json.dumps(body).encode()
    cw.write(b"HTTP/1.1 " + status + b"\r\nContent-Type: application/json\r\nContent-Length: %d\r\nConnection: close\r\n\r\n"
             % len(data) + data)


async def public_addr(host: str, port: int) -> str:
    """The first IPv4 address of host, if every one is public; else OSError (never this machine, its LAN, the tailnet)."""
    infos = await asyncio.get_running_loop().getaddrinfo(host, port, family=socket.AF_INET, type=socket.SOCK_STREAM)
    ips = [i[4][0] for i in infos]
    if not ips or not all(ipaddress.ip_address(ip).is_global for ip in ips):
        raise OSError(f"{host}: not a public address")
    return ips[0]


async def direct(cr, cw, method: bytes, target: bytes, lines: list[bytes], version: bytes) -> None:
    """Direct mode: the terminal's request goes out from this machine, to a public address only."""
    from urllib.parse import urlsplit
    try:
        if method == b"CONNECT":
            host, _, port = target.decode().rpartition(":")
            port, first = int(port), None
        else:
            u = urlsplit(target.decode())
            if u.scheme != "http" or not u.hostname:
                raise OSError("absolute http:// URL expected")
            host, port = u.hostname, u.port or 80
            first = b" ".join([method, (u.path or "/").encode() + (b"?" + u.query.encode() if u.query else b""), version])
        if port not in (80, 443):   # the web only: this machine's IP is no relay for mail, SSH or a port scan
            raise OSError(f"port {port} refused (80 and 443 only)")
        ur, uw = await asyncio.open_connection(await public_addr(host.strip("[]"), port), port)
    except (OSError, ValueError, UnicodeError, OverflowError) as exc:
        _reply(cw, {"error": str(exc)[:200]}, b"403 Forbidden")
        await cw.drain()
        cw.close()
        return
    if first is None:
        cw.write(b"HTTP/1.1 200 Connection established\r\n\r\n")
        await cw.drain()
    else:
        out = [first, *[l for l in lines if not l.lower().startswith(DROP)], b"Connection: close"]
        data = b"\r\n".join(out) + b"\r\n\r\n"
        count(host, up=len(data))
        uw.write(data)
        await uw.drain()
    await asyncio.gather(pipe(cr, uw, host, True), pipe(ur, cw, host, False))


async def handle(cr, cw, slot: int | None = None, terminal: bool = False) -> None:
    try:
        head = await cr.readuntil(b"\r\n\r\n")
    except (asyncio.IncompleteReadError, asyncio.LimitOverrunError, ConnectionError):
        cw.close()
        return
    first, *lines = head[:-4].split(b"\r\n")
    method, target, version = (first.split(b" ", 2) + [b"", b""])[:3]
    if terminal and method == b"GET" and target.startswith(b"/terminal-sites"):
        _reply(cw, {"sites": terminal_sites()})
        await cw.drain()
        cw.close()
        return
    sites = terminal_sites() if terminal else None
    if sites is not None and method == b"GET" and target.startswith(b"/") and target.split(b"?")[0] != b"/stats":
        # a relative GET would go on to the provider as it is (proxy mode), its Host header choosing the site
        _reply(cw, {"error": "requête relative refusée au terminal d'une tâche à sites précis"}, b"403 Forbidden")
        await cw.drain()
        cw.close()
        return
    if sites is not None and not (method == b"GET" and target.startswith(b"/")):   # a request to go somewhere
        host = target_host(method, target)
        if not host or not site_allowed(host, sites):
            _reply(cw, {"error": f"{host or target.decode(errors='replace')[:80]} : hors des sites de la tâche ({', '.join(sites) or 'aucun'}), terminal refusé"},
                   b"403 Forbidden")
            await cw.drain()
            cw.close()
            return
    if terminal and method == b"GET" and target.startswith((b"/slot", b"/rotate")):
        _reply(cw, {"error": "the terminal may not change the browser's IP"}, b"403 Forbidden")
        await cw.drain()
        cw.close()
        return
    if DIRECT and not (method == b"GET" and target.startswith(b"/stats")):
        return await direct(cr, cw, method, target, lines, version)
    if method == b"GET" and target.startswith(b"/stats"):
        body = json.dumps(stats()).encode()
        cw.write(b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: %d\r\nConnection: close\r\n\r\n"
                 % len(body) + body)
        await cw.drain()
        cw.close()
        return
    if slot is None and method == b"GET" and target.startswith(b"/slot"):
        from urllib.parse import parse_qs, urlsplit
        q = parse_qs(urlsplit(target.decode()).query)
        try:
            k, port = int(q["k"][0]), int(q["port"][0])
            assert 0 <= k < POOL and (port == 0 or PORTS[0] <= port <= PORTS[1])
        except (KeyError, ValueError, AssertionError):
            _reply(cw, {"error": "k (0..POOL-1) and port (a sticky port, or 0 to free the slot) expected"}, b"400 Bad Request")
        else:
            if port:
                SLOTS[k] = port
            else:
                SLOTS.pop(k, None)   # freed: the slot answers 502 until it gets a port again
            for w in list(SLOT_LIVE.get(k, ())):
                w.close()
            _reply(cw, {"k": k, "port": port, "listen": POOL_BASE + k})
        await cw.drain()
        cw.close()
        return
    if method == b"GET" and target.startswith(b"/rotate"):
        # a site refused this IP: take another sticky port (another residential IP) and drop every open tunnel
        import random
        UP[1] = random.choice([p for p in range(PORTS[0], PORTS[1] + 1) if p != UP[1]])
        for w in list(LIVE):
            if w is not cw:
                w.close()
        body = json.dumps({"port": UP[1]}).encode()
        cw.write(b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: %d\r\nConnection: close\r\n\r\n"
                 % len(body) + body)
        await cw.drain()
        cw.close()
        return
    if method == b"CONNECT":
        host = target.decode(errors="replace").rsplit(":", 1)[0]
        out = [first, *[l for l in lines if not l.lower().startswith(DROP[:1])]]
    else:   # plain http: one request per connection, so every request carries the credentials
        host = (target.split(b"//", 1)[-1].split(b"/", 1)[0]).decode(errors="replace").rsplit(":", 1)[0]
        out = [first, *[l for l in lines if not l.lower().startswith(DROP)], b"Connection: close"]
    if blocked(host):   # Chrome's own traffic: never billed, never asked for
        BLOCKED[host] = BLOCKED.get(host, 0) + 1
        cw.write(b"HTTP/1.1 502 Bad Gateway\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
        await cw.drain()
        cw.close()
        return
    up = UP if slot is None else ([UP[0], SLOTS[slot]] if slot in SLOTS else None)
    live = LIVE if slot is None else SLOT_LIVE.setdefault(slot, set())
    try:
        if up is None:
            raise OSError("slot without a port")
        ur, uw = await asyncio.open_connection(*up)
        live.add(cw)
    except OSError:
        cw.write(b"HTTP/1.1 502 Bad Gateway\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
        await cw.drain()
        cw.close()
        return
    data = b"\r\n".join(out[:1]) + b"\r\n" + AUTH + b"".join(l + b"\r\n" for l in out[1:]) + b"\r\n"
    count(host, up=len(data))
    uw.write(data)
    await uw.drain()
    try:
        await asyncio.gather(pipe(cr, uw, host, True), pipe(ur, cw, host, False))
    finally:
        live.discard(cw)


async def report() -> None:
    while True:
        await asyncio.sleep(60)
        s = stats()
        print(json.dumps({"ts": round(time.time()), "up": s["up"], "down": s["down"],
                          "top": dict(list(s["hosts"].items())[:5])}), flush=True)


async def main() -> None:
    server = None if DIRECT else await asyncio.start_server(handle, "127.0.0.1", 3128, limit=1 << 16)
    for k in range(0 if DIRECT else POOL):
        await asyncio.start_server(lambda r, w, k=k: handle(r, w, k), "127.0.0.1", POOL_BASE + k, limit=1 << 16)
    if sock := os.environ.get("RELAY_SOCK"):
        if os.path.isdir(os.path.dirname(sock)):
            if os.path.exists(sock):
                os.unlink(sock)   # left by an earlier run of the relay
            await asyncio.start_unix_server(lambda r, w: handle(r, w, terminal=True), sock, limit=1 << 16)
            print(f"terminal socket {sock}", flush=True)
    asyncio.create_task(report())
    if DIRECT:
        print("direct mode: the terminal's socket only, public addresses only", flush=True)
        await asyncio.Event().wait()
    print(f"relay 127.0.0.1:3128 -> {UP[0]}:{UP[1]}; {POOL} parallel-read slots on {POOL_BASE}+", flush=True)
    async with server:
        await server.serve_forever()


if __name__ == "__main__":
    asyncio.run(main())
