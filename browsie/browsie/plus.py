"""Browsie Plus: the AI included, for someone who has none (docs/engines.md). The app stays complete without it.

The server holds the key of the AI. This computer holds a code (BROWSIE_PLUS_KEY) that says who still has some of it left. Nothing
here leaves this computer before someone presses its button, and an empty BROWSIE_PLUS_URL takes the button away. The back-office writes a wish; the host asks the server and says what it answered."""
import contextlib
import hashlib
import json
import os
import platform
import re
import tarfile
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

from .runtime import DATA

KEY = "plus"                       # the « Run with » entry
SERVER = "https://plus.browsie.dev"   # BROWSIE_PLUS_URL names another one, or none when it is empty
VAR = "BROWSIE_PLUS_KEY"
CODE_RX = re.compile(r"brw_[A-Za-z0-9]{32}")
RECOVERY_RX = re.compile(r"(?i)BROWSIE(-[0-9A-F]{5}){4}")   # written on every invoice
WISH = "plus.wish.json"
SHOWN = "plus.code"                # the code on its way to the page that asked to see it: read once, then gone
ACTIONS = ("trial", "plus", "topup", "refresh", "recover", "code", "look")   # look: the host's own, after a run or every EVERY
EVERY = 300                        # s between two looks at what is left
# What the page says of it before anything is asked from the server: once there is a code, the server's own words replace this.
OFFER = {"prices": {"plus": "€12 a month", "topup": "€5"}, "tasks": {"trial": 20, "plus": 300, "topup": 120}}
ENTRY = {"label": "AI included", "harness": "opencode", "opencode": "browsie/browsie", "provider": "browsie",
         "model": "browsie", "plus": True}
# The program that runs the AI's work, for a computer that has none: one version, checked before it is opened.
OPENCODE = "2.7.0"
OPENCODE_SHA = {
    "opencode-linux-x64.tar.gz": "da3079ad0a80fa2c4c751ac5a14e1d6f7877f2529cbc417a039fe563e7171c60",
    "opencode-linux-arm64.tar.gz": "15ed34ebf68256a86b808ccbd99d32e9ab654186487c06d8199acb662edb498a",
}


def url() -> str:
    from .runtime import load_env, local_only
    load_env()
    return "" if local_only() else os.environ.get("BROWSIE_PLUS_URL", SERVER).strip().rstrip("/")


def code() -> str:
    return os.environ.get(VAR, "").strip() if url() else ""


def entry() -> dict | None:
    """The « Run with » entry, once this computer has a code."""
    return dict(ENTRY) if code() else None


def table() -> dict:
    """The same AI as an OpenAI-compatible one (engines.py): reading a request, typing a text. Its clicks are Jev's (decision.py)."""
    return {"type": "openai", "base_url": f"{url()}/v1", "model": "browsie", "api_key_env": VAR} if code() else {}


def opencode_env(env: dict) -> dict:
    """opencode's inline config with this AI in it, merged with what is there, and an empty folder in place of the owner's own
    settings: theirs may allow only some providers, and a rule given inline does not win over it (measured on 2.7.0)."""
    try:
        conf = json.loads(env.get("OPENCODE_CONFIG_CONTENT") or "{}")
    except ValueError:
        conf = {}
    if not isinstance(conf, dict):
        conf = {}
    conf["providers"] = {**(conf.get("providers") or {}), "browsie": {
        "name": "Browsie", "package": "@opencode/ai/providers/openai-compatible",
        "settings": {"baseURL": f"{url()}/v1", "apiKey": f"{{env:{VAR}}}"},
        "models": {"browsie": {"name": "AI included", "limit": {"context": 130000, "output": 8000},
                               "capabilities": {"tools": True, "input": ["text"], "output": ["text"]}}}}}
    own = DATA / "plus"
    own.mkdir(parents=True, exist_ok=True)
    return {"OPENCODE_CONFIG_CONTENT": json.dumps(conf, ensure_ascii=False), "OPENCODE_CONFIG_DIR": str(own)}


def why(output: str) -> str:
    """The server's own words when it stopped a run: opencode prints them last, after everything the run did."""
    said = re.findall(r"^Error: (.+)$", re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", output), re.M)
    return said[-1].strip()[:300] if said else ""


# ---- the page's side: a wish ------------------------------------------------------------------------------------------

def _private(path: Path, text: str) -> None:
    tmp = path.with_name(f".{path.name}.{os.getpid()}.{threading.get_ident()}")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(text)
    os.replace(tmp, path)


def add_wish(data: Path, action: str, value: str = "") -> None:
    if action not in ACTIONS:
        raise ValueError("unknown action")
    if action == "look" and (data / WISH).exists():   # never in place of what the person asked
        return
    value = re.sub(r"\s+", "", value)   # an invoice breaks the recovery key over two lines
    if action == "recover" and not (CODE_RX.fullmatch(value) or RECOVERY_RX.fullmatch(value)):
        raise ValueError("Paste the whole code or key.")
    _private(data / WISH, json.dumps({"action": action, "value": value, "at": time.time()}))


def take_code(data: Path) -> str:
    """The code the host left for the page, once."""
    try:
        return (data / SHOWN).read_text()
    except OSError:
        return ""
    finally:
        (data / SHOWN).unlink(missing_ok=True)


# ---- the host's side --------------------------------------------------------------------------------------------------

class Refused(RuntimeError):
    """What the server said, in words for the page."""


def ask(method: str, path: str, body: dict | None = None, timeout: float = 15, key: str = "") -> dict:
    headers = {"Content-Type": "application/json", "User-Agent": "browsie"}
    if key := key or code():
        headers["Authorization"] = f"Bearer {key}"
    req = urllib.request.Request(url() + path, json.dumps(body or {}).encode() if method != "GET" else None, headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.load(r)
    except urllib.error.HTTPError as exc:
        try:
            said = json.loads(exc.read(4000))["error"]["message"]
        except (ValueError, KeyError, TypeError):
            said = f"Browsie's server answered {exc.code}. Try again in a moment."
        raise Refused(str(said)[:300]) from None
    except (OSError, ValueError):
        raise Refused("Browsie's server does not answer. Try again in a moment.") from None


def _asset() -> str:
    return f"opencode-linux-{'arm64' if platform.machine() in ('aarch64', 'arm64') else 'x64'}.tar.gz"


def ensure_opencode() -> bool:
    """OpenCode where launcher.opencode_bin() looks for it. One already on this computer is kept. True when it was put there."""
    from .launcher import opencode_bin
    target = Path(opencode_bin())
    if target.exists():
        return False
    target = Path.home() / ".opencode" / "bin" / "opencode"
    name = _asset()
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        archive, digest = Path(tmp) / name, hashlib.sha256()
        try:
            with urllib.request.urlopen(f"https://github.com/sst/opencode/releases/download/v{OPENCODE}/{name}", timeout=60) as r, \
                    archive.open("wb") as f:
                while chunk := r.read(1 << 20):
                    digest.update(chunk)
                    f.write(chunk)
        except OSError:
            raise Refused("The download stopped. Check the connection, then try again.") from None
        if digest.hexdigest() != OPENCODE_SHA[name]:
            raise Refused("The downloaded program is not the expected one: it was thrown away.")
        with tarfile.open(archive) as t:
            member = next((m for m in t.getmembers() if m.isfile() and Path(m.name).name == "opencode"), None)
            if not member:
                raise Refused("The downloaded program is not the expected one: it was thrown away.")
            out = Path(tmp) / "opencode"
            with t.extractfile(member) as src, out.open("wb") as dst:
                while chunk := src.read(1 << 20):
                    dst.write(chunk)
        out.chmod(0o755)
        os.replace(out, target)
    return True


_worker: threading.Thread | None = None
_last = float("-inf")


def _say(**changes) -> None:
    from . import db
    con = db.connect()
    try:
        now = (db.get_meta(con).get("plus") or {}).get("value") or {}
        new = {**now, **changes}
        if new != now:
            db.set_meta(con, "plus", new)
    finally:
        con.close()


def work(action: str, data: Path = DATA, value: str = "") -> None:
    """One wish, or a look at what is left. What the page reads is the meta row « plus »: never the code."""
    from . import engines, settings
    shown = {"offered": True, "busy": "", "error": "", "purchases": f"{url()}/purchases"}
    try:
        if action in ("trial", "recover"):
            _say(offered=True, busy="Getting the AI ready...", error="", link=None)
            ensure_opencode()
            if action == "recover" or not code():
                if action == "trial":
                    got = ask("POST", "/v1/trial")
                elif CODE_RX.fullmatch(value):   # the code of another computer: both share what is left
                    got = {**ask("GET", "/v1/me", key=value), "key": value}
                else:                            # the recovery key of the invoices: a new code, and the old one stops
                    got = ask("POST", "/v1/recover", {"key": value})
                if not CODE_RX.fullmatch(str(got.get("key"))):
                    raise Refused("Browsie's server gave no code. Try again in a moment.")
                shown["account"] = {k: v for k, v in got.items() if k != "key"}
                _say(**shown)   # before the code is written: this process then starts again on it
                settings.add_wish(data, {VAR: got["key"]})   # into .env, like any other key
            engines.add_wish(data, {"use": {"run": KEY}})
        elif action == "code":
            _private(data / SHOWN, code())
        elif action in ("plus", "topup") and not code():
            # Straight to paying: this computer gets its code first, starts again on it, then opens the page. Never the other way
            # round: what is paid must already have its code here. Free tries all taken: a code with nothing on it, still good to pay.
            _say(offered=True, busy="Getting the AI ready...", error="", link=None)
            ensure_opencode()
            got = ask("POST", "/v1/trial", {"buy": True})
            if not CODE_RX.fullmatch(str(got.get("key"))):
                raise Refused("Browsie's server gave no code. Try again in a moment.")
            shown["account"] = {k: v for k, v in got.items() if k != "key"}
            add_wish(data, action)   # before « busy » goes: the page waits for the one or the other
            settings.add_wish(data, {VAR: got["key"]})
        elif action in ("plus", "topup"):
            _say(offered=True, busy="Opening the page...", error="", link=None)
            got = ask("POST", "/v1/checkout", {"product": action})
            if not str(got.get("url", "")).startswith("https://"):
                raise Refused("The page did not open. Try again in a moment.")
            shown["link"] = {"url": got["url"], "at": time.time()}
        elif code():
            shown["account"] = ask("GET", "/v1/me?fresh=1" if action == "refresh" else "/v1/me")
            if action == "refresh":   # back from the payment page
                shown["link"] = None
        else:
            shown["account"] = None
    except (Refused, engines.ConfigInvalid, settings.Invalid) as exc:
        shown["error"] = str(exc)
    except OSError as exc:
        shown["error"] = f"This computer could not finish it ({type(exc).__name__})."
    _say(**shown)


def tick(data: Path = DATA) -> None:
    """A pass of the background service: never waits for the network itself."""
    global _worker, _last
    if not url():
        _say(offered=False, account=None, busy="", error="", link=None)
        return
    if _worker and _worker.is_alive():
        return
    action, value, wish = "", "", data / WISH
    with contextlib.suppress(OSError, ValueError):
        asked = json.loads(wish.read_text())
        action, value = asked.get("action", ""), str(asked.get("value") or "")
    if action in ("plus", "topup") and not code():
        from . import settings
        if VAR in settings.pending_keys(data):   # the code is on its way into .env: the wish waits for it
            return
    if action in ACTIONS and action != "look":
        _say(offered=True, busy="One moment...")   # before the wish goes: the page waits for the one or the other
    wish.unlink(missing_ok=True)
    if action not in ACTIONS:
        if time.monotonic() - _last < EVERY:
            return
        action = "look"
    if _last == float("-inf") and action == "look":
        _say(offered=True, busy="")   # a restart in the middle of something: the page does not wait for it forever
    _last = time.monotonic()
    _worker = threading.Thread(target=work, args=(action, data, value), daemon=True)
    _worker.start()
