"""The link `admin start` prints: it opens the app signed in, once, within a quarter of an hour, so that nobody types the
generated password on their first minute. Only the token's hash is on disk (data/signin.json): the host writes it, the
back-office container reads and deletes it."""
import hashlib
import hmac
import json
import os
import secrets
import time
from pathlib import Path

MINUTES = 15


def _path(data: Path) -> Path:
    return data / "signin.json"


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def make(data: Path) -> str:
    """A new token; the previous one stops working."""
    token = secrets.token_urlsafe(24)
    data.mkdir(parents=True, exist_ok=True)
    tmp = data / f".signin.{os.getpid()}"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump({"sha256": _hash(token), "until": time.time() + MINUTES * 60}, f)
    os.replace(tmp, _path(data))
    return token


def take(data: Path, token: str) -> bool:
    """Whether this token opens the app; it never does twice."""
    path = _path(data)
    try:
        kept = json.loads(path.read_text())
        good = hmac.compare_digest(str(kept["sha256"]), _hash(token)) and time.time() < float(kept["until"])
    except (OSError, ValueError, KeyError, TypeError):
        return False
    if not good:   # a wrong token leaves the right one alone
        return False
    try:
        path.unlink()   # of two requests with the same link, one deletes it
    except FileNotFoundError:
        return False
    return True
