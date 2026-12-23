"""Is this machine online? A connection cut must never look like a site's answer.

A page that fails during an outage says nothing about the site: no hand-off, no « déconnecté », no site pause, no
proxy marked failing, no switch to this machine's IP. The error text alone cannot tell (measured 2026-10-15: no link
gives net::ERR_INTERNET_DISCONNECTED, but a box that stops answering gives `Page.navigate timed out after 15s`, the
same as a slow site), so an error only counts as an outage when the probe below fails too. The probe runs after a
failure, never per page (speed), and on every reconciler pass, which records the outages (DATA/net.json): the launcher
reads them to relaunch a run an outage broke.

Probe: a TCP connection to one of a few anycast addresses (NET_PROBE, `host:port,...`) and one DNS lookup
(NET_PROBE_DNS, '' to skip). A DNS failure alone is an outage too: no site can be reached by name.
"""
import json
import os
import re
import socket
import threading
import time

from . import runtime

PROBE_TTL = 5.0   # s a probe answer is reused (one per reconciler pass at most)
WAIT_S = float(os.environ.get("NET_WAIT_S") or 90)   # how long a command waits for the connection before giving up
KEEP = 20   # outages remembered in net.json

# what a page, a step or a model call says when the network failed under it (it may also be the site: the probe decides)
NET_ERROR = re.compile(
    r"net::ERR_(?:INTERNET_DISCONNECTED|NAME_NOT_RESOLVED|NAME_RESOLUTION_FAILED|NETWORK_CHANGED|ADDRESS_UNREACHABLE"
    r"|CONNECTION_TIMED_OUT|TIMED_OUT|CONNECTION_RESET|CONNECTION_REFUSED|CONNECTION_CLOSED|CONNECTION_FAILED"
    r"|NETWORK_IO_SUSPENDED|TUNNEL_CONNECTION_FAILED|EMPTY_RESPONSE|PROXY_CONNECTION_FAILED|SOCKS_CONNECTION_FAILED)"
    r"|Page\.navigate timed out|timed out after \d+s|Temporary failure in name resolution|Name or service not known"
    r"|Network is unreachable|No route to host|Connection (?:timed out|refused|reset)|getaddrinfo|APIConnectionError"
    r"|ConnectError|ConnectTimeout|RemoteDisconnected|URLError", re.I)

_cache = {"at": 0.0, "up": True}
_lock = threading.Lock()


def _targets() -> list[tuple[str, int]]:
    out = []
    for item in (os.environ.get("NET_PROBE") or "1.1.1.1:443,9.9.9.9:443,8.8.8.8:443").split(","):
        host, _, port = item.strip().rpartition(":")
        if host and port.isdigit():
            out.append((host.strip("[]"), int(port)))
    return out


def _tcp(host: str, port: int, timeout: float) -> bool:
    try:
        socket.create_connection((host, port), timeout=timeout).close()
        return True
    except OSError:
        return False


def _dns(name: str, timeout: float) -> bool:
    """getaddrinfo has no timeout of its own: in a thread, given up on after `timeout`."""
    ok = []

    def look():
        try:
            ok.append(bool(socket.getaddrinfo(name, 443)))
        except OSError:   # gaierror included: a failed lookup, not a traceback in the reconciler's journal
            ok.append(False)
    t = threading.Thread(target=look, daemon=True)
    t.start()
    t.join(timeout)
    return bool(ok and ok[0])


def probe(timeout: float = 1.5) -> bool:
    """Online now: one target answers a TCP connection, and the DNS lookup resolves."""
    if not any(_tcp(h, p, timeout) for h, p in _targets()):
        return False
    name = os.environ.get("NET_PROBE_DNS", "cloudflare.com")
    try:
        return not name or _dns(name, timeout)
    except OSError:
        return False


def _state_file():
    return runtime.DATA / "net.json"


def state() -> dict:
    """{'down_since': ts or None, 'outages': [[start, end], ...]} as the probes saw it."""
    try:
        s = json.loads(_state_file().read_text())
        return {"down_since": s.get("down_since"), "outages": s.get("outages") or []}
    except (OSError, ValueError):
        return {"down_since": None, "outages": []}


def _record(up: bool, now: float) -> None:
    """One transition into net.json, under a lock: the reconciler and a CLI command may record one at the same time."""
    import fcntl
    path = _state_file()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path.with_suffix(".lock"), "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            s = state()
            if up == (s["down_since"] is None):
                return   # no transition (or another process recorded it first)
            if up:
                s["outages"] = (s["outages"] + [[s["down_since"], now]])[-KEEP:]
                s["down_since"] = None
            else:
                s["down_since"] = now
            tmp = path.with_suffix(f".{os.getpid()}.tmp")
            tmp.write_text(json.dumps(s))
            tmp.replace(path)
    except OSError:
        pass


def online(max_age: float = PROBE_TTL) -> bool:
    """The probe's answer, at most `max_age` seconds old (0: a fresh probe). Each transition is recorded."""
    with _lock:
        now = time.time()
        if now - _cache["at"] <= max_age:
            return _cache["up"]
        up = probe()
        _cache.update(at=time.time(), up=up)
        _record(up, _cache["at"])
        return up


def outage(text: str | None) -> bool:
    """This error happened because the machine is offline: a network-shaped error AND a failing fresh probe."""
    return bool(text and NET_ERROR.search(text)) and not online(0)


def wait_online(max_s: float = WAIT_S, step: float = 5.0) -> float | None:
    """Wait for the connection to come back: the seconds waited, or None when it is still down after `max_s`."""
    start = time.monotonic()
    while True:
        if online(0):
            return time.monotonic() - start
        if time.monotonic() - start >= max_s:
            return None
        time.sleep(min(step, max(0.5, max_s - (time.monotonic() - start))))
        step = min(step * 1.5, 30)


def cut_during(since: float) -> bool:
    """The connection is down now, or was at some point since `since` (an outage the reconciler recorded meanwhile)."""
    return not online(0) or overlapped(since, time.time())


def overlapped(t0: float, t1: float) -> bool:
    """An outage (finished, or still going) touched the window [t0, t1]."""
    s = state()
    if s["down_since"] is not None and s["down_since"] <= t1:
        return True
    return any(a <= t1 and b >= t0 for a, b in s["outages"])


def down_since_fr() -> str:
    s = state()["down_since"]
    if not s:
        return ""
    return f"since {time.strftime('%H:%M', time.localtime(s))} ({max(1, round((time.time() - s) / 60))} min)"


# what `admin read|jev|run` say when the connection stays down: the agent stops there (browser-agents skill, launcher RULES)
EXIT_OFFLINE = 75   # EX_TEMPFAIL


def offline_message(tid: int | None, what: str = "") -> str:
    since = down_since_fr()
    return (f"INTERNET OUTAGE: this machine's connection is down{' ' + since if since else ''}{', ' + what if what else ''}. "
            f"Nothing is lost and it does not count as a refusal by the site. Stop your run here without changing the status of {f'task #{tid}' if tid else 'the task'} "
            "(not echec, not a_valider, not a human step): it restarts by itself when the connection is back.")
