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


# every use of a model: its config key under [use], the environment setting that wins over it, what to write
USES = {
    "autopilot": ("BRAIN_MODELS", '[use] autopilot, [engine] or BRAIN_MODELS'),
    "read": ("ORCHESTRATOR_MODEL", '[use] read, [engine] or ORCHESTRATOR_MODEL'),
    "translate": ("TRANSLATE_MODELS", '[use] translate, [engine] or TRANSLATE_MODELS'),
    "click": ("DECISION_PROVIDER", '[use] click = "jev" or "openrouter/<model>", or an [engine] of type "openai"'),
    "type": ("TEXT_MODEL", '[use] type = "NAME" of an [engines.NAME] of type "openai", such an [engine], or TEXT_MODEL'),
    "image": ("", '[use] image = a model id (OpenRouter) or the NAME of an [engines.NAME] of type "openai", or --model'),
    "run": ("", '[use] run = the key of a « Run with » entry (claude, opencode, pi or your own)'),
}


def use(name: str) -> str:
    """[use] NAME of the config file, '' when unset (or the file cannot be read: `admin doctor` says why)."""
    try:
        return str((load().get("use") or {}).get(name) or "")
    except ValueError:
        return ""


def missing(name: str) -> str:
    """What to tell someone whose use has nothing configured."""
    return f"not configured: set {USES[name][1]} ({config_path()}, docs/engines.md)"


def openai_for(name: str) -> dict:
    """The OpenAI-compatible table serving this use: the one [use] NAME names, else [engine]; {} when there is none."""
    try:
        tables, wanted = entries(), use(name)
    except ValueError:
        return {}
    entry = tables.get(wanted or DEFAULT_NAME) or {}
    return entry if entry.get("type") == "openai" else {}


def resolved(name: str) -> str:
    """What a use would ask now, for `doctor` and `config`: a spec or key, never a secret; '' when nothing."""
    env = USES[name][0]
    wins = name == "click" and use(name).startswith("openrouter/")   # decision.env: it beats DECISION_PROVIDER
    if env and os.environ.get(env) and not wins:
        return f"{env} (environment or .env)"
    if use(name):
        return use(name)
    if name in ("autopilot", "read", "translate"):
        return default_models()
    if name in ("click", "type") and openai_for(name):
        return f"{DEFAULT_NAME}@engine"
    return ""


def default_models() -> str:
    """What the autopilot asks when BRAIN_MODELS is unset: `models` of the file, else its [engine]; '' without either."""
    cfg = load()
    if cfg.get("models"):
        return str(cfg["models"])
    return f"{DEFAULT_NAME}@engine" if cfg.get("engine") else ""
