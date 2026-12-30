"""Which Chrome the worker image holds, against Google's current stable (`admin doctor`, #54).

A site reads the browser's version in every request (user-agent, `sec-ch-ua`): the image kept the Chrome of its pinned Neko
base, 151 when the stable was 158 (2026-11-20), and `admin build` is the only thing that brings it up to date. This module
only tells; it never builds (a build recreates nothing, but it is the user's call while tasks run).

Both values are cached in SHARED, because the doctor runs every 5 minutes inside the reconciler and the image is one for
every instance of the machine: the stable version once a day (a 6 KB file of Google's apt source, the same one the build
installs from), the image's version once per image id (one throw-away container, no network). Unknown is never an alarm.
"""
import json
import os
import re
import subprocess
import tempfile
import time

from .runtime import SHARED, WORKER_IMAGE, engine, image_id, on_arm

PACKAGES_URL = "https://dl.google.com/linux/chrome/deb/dists/stable/main/binary-%s/Packages" % ("arm64" if on_arm() else "amd64")
STABLE_FILE = SHARED / "chrome-stable.json"   # {version, at, tried_at}
IMAGE_FILE = SHARED / "worker-chrome.json"    # {id: the current image's id, version, tried_at}
STABLE_TTL = 24 * 3600
RETRY_AFTER = 30 * 60   # seconds before asking again after a failure
MAX_BEHIND = 2          # major versions: a major comes out every 2 to 4 weeks, two is about a month


def major(version: str | None) -> int | None:
    m = re.match(r"(\d+)\.", version or "")
    return int(m.group(1)) if m else None


def majors_behind(have: str | None, stable: str | None) -> int | None:
    a, b = major(have), major(stable)
    return None if a is None or b is None else max(0, b - a)


def parse_stable(packages: str) -> str | None:
    """The google-chrome-stable stanza's version of an apt `Packages` file, without its package revision."""
    for stanza in packages.split("\n\n"):
        if re.search(r"^Package: google-chrome-stable$", stanza, re.M):
            m = re.search(r"^Version: (\d+(?:\.\d+)+)", stanza, re.M)
            return m.group(1) if m else None
    return None


def _read(path) -> dict:
    try:
        data = json.loads(path.read_text())
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _write(path, data: dict) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")   # atomic: several instances share the file
        with os.fdopen(fd, "w") as f:
            json.dump(data, f)
        os.chmod(tmp, 0o644)   # mkstemp makes it 0600: shared.db next to it is readable by the other users' instances too
        os.replace(tmp, path)
    except OSError:
        pass   # a read-only SHARED only costs a new lookup next time


def _fetch_packages() -> str:
    import urllib.request
    with urllib.request.urlopen(urllib.request.Request(PACKAGES_URL, headers={"User-Agent": "browsie"}), timeout=8) as r:
        return r.read(200_000).decode("utf-8", "replace")


def stable_version(fetch=None, now: float | None = None) -> str | None:
    """Google's current stable Chrome (cached a day; the last known value when Google cannot be reached), or None."""
    now = time.time() if now is None else now
    state = _read(STABLE_FILE)
    if state.get("version") and now - state.get("at", 0) < STABLE_TTL:
        return state["version"]
    if state.get("tried_at") and now - state["tried_at"] < RETRY_AFTER:
        return state.get("version")
    try:
        version = parse_stable((fetch or _fetch_packages)())
    except Exception:
        version = None
    if version:
        _write(STABLE_FILE, {"version": version, "at": now, "tried_at": now})
        return version
    _write(STABLE_FILE, {**state, "tried_at": now})
    return state.get("version")


def _run_version(image: str) -> str | None:
    p = subprocess.run([engine(), "run", "--rm", "--pull=never", "--network", "none", "--entrypoint", "google-chrome", image,
                        "--version"], capture_output=True, text=True, timeout=90)
    m = re.search(r"(\d+(?:\.\d+)+)", p.stdout) if p.returncode == 0 else None
    return m.group(1) if m else None


def image_version(image: str = WORKER_IMAGE, run=None, now: float | None = None) -> str | None:
    """The Chrome inside the worker image, from the cache of its image id, else from one `google-chrome --version`
    (a failed read is not retried for RETRY_AFTER: the doctor runs every 5 minutes)."""
    now = time.time() if now is None else now
    iid = image_id(image)
    if not iid:
        return None
    seen = _read(IMAGE_FILE)
    if seen.get("id") == iid:
        if seen.get("version"):
            return seen["version"]
        if seen.get("tried_at") and now - seen["tried_at"] < RETRY_AFTER:
            return None
    try:
        version = (run or _run_version)(image)
    except (OSError, subprocess.SubprocessError):
        version = None
    _write(IMAGE_FILE, {"id": iid, "version": version, "tried_at": now})   # only the current image: replaced ones are pruned
    return version
