"""Minimal CDP client over a stdlib WebSocket (no dependency): cookies between two browsers, and the phone take-over
(remote.py) on one page."""
import base64
import json
import os
import socket
import struct
import urllib.request


FEED = None   # a livefeed.Feed: the process drives the page for the agent, its gestures are shown in « Watch live »


class CDP:
    def __init__(self, port: int, timeout: float = 15, target: str | None = None):
        """The browser, or with `target` one page of it (its own connection: what it sets, such as an emulated screen
        size, lasts while this connection is open and goes when it closes)."""
        if target:
            path = f"/devtools/page/{target}"
        else:
            ws_url = json.load(urllib.request.urlopen(f"http://127.0.0.1:{port}/json/version", timeout=5))["webSocketDebuggerUrl"]
            path = "/" + ws_url.split("/", 3)[3]
        self.sock = socket.create_connection(("127.0.0.1", port), timeout=timeout)
        self._timeout = timeout
        key = base64.b64encode(os.urandom(16)).decode()
        self.sock.sendall((f"GET {path} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nUpgrade: websocket\r\n"
                           f"Connection: Upgrade\r\nSec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n").encode())
        head = b""
        while b"\r\n\r\n" not in head:
            chunk = self.sock.recv(1)
            if not chunk:
                raise OSError("CDP handshake failed")
            head += chunk
        if b" 101 " not in head.split(b"\r\n")[0]:
            raise OSError("CDP refused the WebSocket")
        self._id, self.target = 0, target
        self.events: list[dict] = []   # received events whose method is in `watch` (others are dropped: a screencast
        self.watch: set[str] = set()   # would pile up), for wait()

    def _read(self, n: int) -> bytes:
        buf = b""
        while len(buf) < n:
            chunk = self.sock.recv(n - len(buf))
            if not chunk:
                raise OSError("CDP connection closed")
            buf += chunk
        return buf

    def _frame(self) -> tuple[int, bytes]:
        b1, b2 = self._read(2)
        n = b2 & 0x7F
        if n == 126:
            n = struct.unpack(">H", self._read(2))[0]
        elif n == 127:
            n = struct.unpack(">Q", self._read(8))[0]
        return b1, self._read(n)

    def call(self, method: str, **params) -> dict:
        if FEED and self.target:
            FEED.saw(method, params, self.target)
        self._id += 1
        payload = json.dumps({"id": self._id, "method": method, "params": params}).encode()
        mask, n = os.urandom(4), len(payload)
        head = bytes([0x81]) + (bytes([0x80 | n]) if n < 126 else bytes([0x80 | 126]) + struct.pack(">H", n)
                                if n < 65536 else bytes([0x80 | 127]) + struct.pack(">Q", n))
        self.sock.sendall(head + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(payload)))
        while True:
            msg = b""
            while True:                      # reassemble fragmented messages
                b1, data = self._frame()
                msg += data
                if b1 & 0x80:
                    break
            if b1 & 0x0F not in (1, 0):      # ignore ping/pong/close noise
                continue
            r = json.loads(msg)
            if r.get("method") in self.watch:
                self.events.append(r)
            if r.get("id") == self._id:
                if "error" in r:
                    raise OSError(f"{method}: {r['error'].get('message')}")
                return r.get("result", {})

    def wait(self, method: str, timeout: float = 10) -> dict:
        """The params of the next `method` event (put it in `watch` before the call that triggers it: one already
        received counts); OSError after `timeout` seconds."""
        import time
        end = time.monotonic() + timeout
        while True:
            for i, e in enumerate(self.events):
                if e["method"] == method:
                    return self.events.pop(i).get("params", {})
            left = end - time.monotonic()
            if left <= 0:
                raise OSError(f"no {method} within {timeout:g} s")
            self.sock.settimeout(left)
            try:
                b1, data = self._frame()
            except socket.timeout:
                continue
            finally:
                self.sock.settimeout(self._timeout)
            if b1 & 0x0F == 1:
                r = json.loads(data)
                if r.get("method") in self.watch:
                    self.events.append(r)

    def close(self) -> None:
        self.sock.close()
