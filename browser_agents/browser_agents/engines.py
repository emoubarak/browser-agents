"""The owner's own engines, from the instance's config.toml (docs/engines.md). Data only: nothing here calls a model.

    [engine]                    # the autopilot's model when BRAIN_MODELS is unset
    type = "openai"             # base_url, model, api_key_env (the variable's name, never the key)
                                # or type = "command": command = [...], the prompt on stdin or as "{prompt}"
    [engines.NAME]              # named ones: « NAME@engine » in BRAIN_MODELS; a command with unguarded = true is also
                                # offered under « Run with »
    models = "a@engine,b@engine"   # (top level) a fallback list, read when BRAIN_MODELS is unset
"""
import os
import re
import tomllib
from pathlib import Path

DEFAULT_NAME = "default"   # the name of the [engine] table
NAME_RX = re.compile(r"^[a-z0-9][a-z0-9_.-]*$")


def config_path() -> Path:
    """BROWSER_AGENTS_CONFIG; else <instance>/config.toml for another instance, or when the engine's own folder has
    one; else ~/.config/browser-agents/config.toml. The same answer whether BROWSER_AGENTS_HOME names the engine's own
    folder (the reconciler and its runs set it) or is unset (a terminal)."""
    from .runtime import HOME, MAIN
    if os.environ.get("BROWSER_AGENTS_CONFIG"):
        return Path(os.environ["BROWSER_AGENTS_CONFIG"]).expanduser()
    if not MAIN or (HOME / "config.toml").is_file():
        return HOME / "config.toml"
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "browser-agents" / "config.toml"


def load() -> dict:
    """The config file, {} when there is none. Raises ValueError when it cannot be read."""
    path = config_path()
    if not path.is_file():
        return {}
    try:
        return tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise ValueError(f"cannot read {path}: {exc}") from None


def entries() -> dict:
    """Name -> engine table: every [engines.NAME], and [engine] as `default`. A table that is not usable is left out."""
    cfg = load()
    tables = dict(cfg.get("engines") or {})
    if cfg.get("engine"):
        tables.setdefault(DEFAULT_NAME, cfg["engine"])
    return {name: e for name, e in tables.items() if NAME_RX.match(name) and isinstance(e, dict) and problem(e) == ""}


def problem(entry: dict) -> str:
    """Why this table cannot be used, or ''."""
    kind = entry.get("type")
    if kind == "command":
        argv = entry.get("command")
        ok = isinstance(argv, list) and argv and all(isinstance(a, str) for a in argv)
        return "" if ok else "command must be a list of words"
    if kind == "openai":
        return "" if entry.get("base_url") and entry.get("model") else "needs base_url and model"
    return 'type must be "command" or "openai"'


def default_models() -> str:
    """What the autopilot asks when BRAIN_MODELS is unset: `models` of the file, else its [engine]; '' without either."""
    cfg = load()
    if cfg.get("models"):
        return str(cfg["models"])
    return f"{DEFAULT_NAME}@engine" if cfg.get("engine") else ""
