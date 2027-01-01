"""Browsie's own pages are no place for its browsers: an AI that opens the app there could tap « Approve » or « Finish without
asking » itself, and read every task. Said twice: to the commands of an agent, which then explain why, and to Chrome (a managed
policy), which a link, a redirect or a frame does not get around."""
import json
from urllib.parse import urlsplit

from . import runtime, service

REFUSED = "refused: this is Browsie itself. Its pages are the user's (approvals, settings, other tasks): an AI never opens them"

def _own() -> tuple[set[int], str, int | None]:
    """(the ports of the app and of its take-over page, the app's own name, the port of that name)"""
    u = urlsplit(service.backoffice_base())
    port = u.port or (443 if u.scheme == "https" else 80)
    return {runtime.BACKOFFICE_PORT, runtime.REMOTE_PORT}, (u.hostname or "").lower(), port


def is_own(url: str) -> bool:
    try:
        u = urlsplit((url or "").strip())
        port = u.port or (443 if u.scheme == "https" else 80)
    except ValueError:
        return False
    ports, host, own = _own()
    return u.scheme in ("http", "https") and (port in ports or ((u.hostname or "").lower().rstrip("."), port) == (host, own))


def policy() -> str:
    """Chrome's URLBlocklist: any name of this computer on these ports, and the app's own name."""
    ports, host, own = _own()
    block = [f"*:{p}" for p in sorted(ports)]
    if own not in ports:
        block.append(f".{host}:{own}")   # a leading dot: this name only, not the ones under it
    return json.dumps({"URLBlocklist": block}, indent=1)


def write_policy():
    """The file every worker mounts. Same content: untouched, so no browser is made again for it."""
    f = runtime.DATA / "worker-policy.json"
    text = policy()
    if not f.exists() or f.read_text() != text:
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text)   # in place: a mounted file replaced by another one would stay the old one in the container
    f.chmod(0o644)
    return f
