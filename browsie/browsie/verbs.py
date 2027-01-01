"""The verbs a standalone tool shares with others: install, uninstall, config, status (`doctor` is doctor.py).

`install` writes the config file only when there is none and the reconciler's unit only when there is none or it is
one it wrote; it enables nothing without --enable. `daemon install` stays: it writes the unit and starts it."""
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from . import engines
from .runtime import CODE, HOME, INSTANCE, RECONCILER_UNIT

MARK = "# written by `admin install`, sha256="
TEMPLATE = """# browsie configuration (docs/engines.md). Every table is optional; nothing calls a model until one is here
# or BRAIN_MODELS is set.

# The autopilot's model (`admin run`): any OpenAI-compatible endpoint...
# [engine]
# type = "openai"
# base_url = "http://127.0.0.1:8080/v1"
# model = "my-model"
# api_key_env = "MY_API_KEY"

# ...or any command line program that answers on stdout and has no tool (it reads untrusted page text).
# [engine]
# type = "command"
# command = ["llm"]

# An agent under « Run with ». No guard of this project wraps it: only one with its own sandbox.
# Per use (each falls back to [engine] where that makes sense; docs/engines.md)
# [use]
# autopilot = "my-model@local"
# read = "my-model@local"
# translate = "my-model@local"
# click = "jev"                 # or "openrouter/<model>"
# type = "my-typing-engine"     # an [engines.NAME] of type "openai"
# image = "<image model id>"
# run = "haiku"                 # a "Run with" key; a small, fast model is enough (docs/engines.md)

# [engines.my-agent]
# type = "command"
# command = ["my-agent", "--sandboxed"]
# unguarded = true
"""


def _unit_path() -> Path:
    return Path.home() / ".config" / "systemd" / "user" / RECONCILER_UNIT


def _ours(path: Path, current: str) -> bool:
    """A unit this command may overwrite or remove: written by `install` and not edited since, or word for word what
    `daemon install` writes."""
    if path.is_symlink() or not path.is_file():
        return False
    text = path.read_text(encoding="utf-8")
    first, _, rest = text.partition("\n")
    if first.startswith(MARK):
        return first[len(MARK):].strip() == hashlib.sha256(rest.encode()).hexdigest()
    return text == current


def _systemctl(*arguments: str):
    """`systemctl --user`, or None without a systemctl or a user manager."""
    if not shutil.which("systemctl"):
        return None
    done = subprocess.run(["systemctl", "--user", *arguments], capture_output=True, text=True)
    return None if "Failed to connect to" in done.stderr else done


def install(unit_text: str, enable: bool) -> int:
    path = engines.config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with open(path, "x", encoding="utf-8") as f:
            f.write(TEMPLATE)
        print(f"config written: {path}")
    except FileExistsError:
        print(f"config kept: {path}")
    unit = _unit_path()
    if (unit.exists() or unit.is_symlink()) and not _ours(unit, unit_text):
        print(f"unit kept (edited or not written by `admin install`): {unit}")
    else:
        unit.parent.mkdir(parents=True, exist_ok=True)
        unit.write_text(MARK + hashlib.sha256(unit_text.encode()).hexdigest() + "\n" + unit_text, encoding="utf-8")
        print(f"unit written: {unit}")
    if _systemctl("daemon-reload") is None:
        print("No systemd user manager here: nothing was scheduled. `admin daemon run` runs the reconciler by hand.")
        return 1 if enable else 0
    if not enable:
        print("Not enabled. To start the reconciler: admin install --enable")
        return 0
    done = _systemctl("enable", "--now", RECONCILER_UNIT)
    if done is None or done.returncode != 0:
        print(f"enable failed: {done.stderr.strip() if done else 'no answer'}", file=sys.stderr)
        return 1
    return 0


def uninstall(unit_text: str, purge: bool) -> int:
    unit = _unit_path()
    if _ours(unit, unit_text):
        _systemctl("disable", "--now", RECONCILER_UNIT)
        unit.unlink()
        _systemctl("daemon-reload")
        print(f"unit removed: {unit.name}")
    elif unit.exists():
        print(f"unit kept (edited or not written by this tool): {unit}")
    path = engines.config_path()
    if purge and path.is_file():
        path.unlink()
        print(f"config removed: {path}")
    elif path.is_file():
        print(f"config kept: {path} (--purge removes it)")
    print("Profiles, tasks and secrets are kept.")
    return 0


def effective_config() -> dict:
    """What is in force, without any secret value: the engines name the variable holding their key, never the key."""
    cfg = engines.load()
    return {"instance": INSTANCE, "home": str(HOME), "engine_code": str(CODE), "config": str(engines.config_path()),
            "uses": {name: engines.resolved(name) for name in engines.USES},
            "engines": {name: {k: e[k] for k in ("type", "base_url", "model", "api_key_env", "unguarded", "label") if k in e}
                        | ({"program": e["command"][0]} if e["type"] == "command" else {})
                        for name, e in engines.entries().items()},
            "config_tables": sorted(cfg)}


def config(path_only: bool) -> int:
    if path_only:
        print(engines.config_path())
        return 0
    from .runtime import load_env
    load_env()
    try:
        print(json.dumps(effective_config(), indent=2))
    except ValueError as exc:
        print(f"browsie: {exc}", file=sys.stderr)
        return 2
    return 0


def status(as_json: bool) -> int:
    active, enabled = _systemctl("is-active", RECONCILER_UNIT), _systemctl("is-enabled", RECONCILER_UNIT)
    row = {"unit": RECONCILER_UNIT, "enabled": enabled.stdout.strip() if enabled else "unknown",
           "active": active.stdout.strip() if active else "unknown"}
    data = {"tool": "browsie", "config": str(engines.config_path()), "units": [row]}
    if as_json:
        print(json.dumps(data))
    else:
        print(f"config: {data['config']}\n{row['unit']}: {row['enabled']}, {row['active']}")
    return 0
