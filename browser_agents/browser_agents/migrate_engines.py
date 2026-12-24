"""Once, for an instance made before the code lost its built-in models: keep asking the same ones.

    uv run --project browser_agents python -m browser_agents.migrate_engines    (BROWSER_AGENTS_HOME names another instance)

For each use that no setting of the instance already answers, writes to its config.toml what the code asked before
2026-12-24. Variables set in .env or the shell keep winning and are left alone. A config.toml you edited is not
touched: the block to add is printed instead. A local-only instance only gets local values."""
import argparse
import json
import os
import sys

from . import db, engines, verbs
from .runtime import load_env, local_only

# what the code asked before, when nothing was set: the only place these names are written down as a choice
BRAIN = "deepseek/deepseek-v4.1-flash@together:off,openai/gpt-oss-120b@cerebras:low"
READ = {"api": "deepseek/deepseek-v4.1-flash@together:off", "claude": "haiku",
        "opencode": "openrouter/deepseek/deepseek-v4.1-flash"}
LOCAL_TRANSLATE = "local-model@local:off"
TRANSLATE = "deepseek/deepseek-v4.1-flash"
TRANSLATE_FALLBACK = "qwen/qwen3.7-flash"
TYPE_MODEL = "deepseek-chat"                 # jev-ultrafast's own defaults
TYPE_URL = "https://api.deepseek.com/v1"
CLICK = "jev"
IMAGE = "openai/gpt-image-2.6-sunburst"
RUN = "sonnet"                               # the back-office's and Telegram's preselection
RESUME = "agy-carbon"                        # a follow-up on a task that never ran


def former() -> tuple[dict, dict]:
    """([use] values, [engines.NAME] tables) this instance needs to behave as before."""
    env, local = os.environ.get, local_only()
    use, tables = {}, {}
    if not env("BRAIN_MODELS") and not local:
        use["autopilot"] = BRAIN
    harness = (env("ORCHESTRATOR_HARNESS") or "").strip() or ("pi" if local else "api")
    if not env("ORCHESTRATOR_MODEL") and harness in READ and not local:
        use["read"] = READ[harness]
    if not env("TRANSLATE_MODELS"):
        chain = [LOCAL_TRANSLATE] if local else [LOCAL_TRANSLATE, env("TRANSLATE_MODEL") or TRANSLATE, TRANSLATE_FALLBACK]
        use["translate"] = ",".join(chain)
    if not env("DECISION_PROVIDER"):
        use["click"] = CLICK
    if not (env("TEXT_MODEL") and env("TEXT_MODEL_BASE_URL")) and env("TEXT_MODEL_API_KEY"):
        use["type"] = "jev-type"
        tables["jev-type"] = {"type": "openai", "base_url": env("TEXT_MODEL_BASE_URL") or TYPE_URL,
                              "model": env("TEXT_MODEL") or TYPE_MODEL, "api_key_env": "TEXT_MODEL_API_KEY"}
    if not local:
        use["image"] = IMAGE
    use["run"] = "local" if local else RUN
    use["resume"] = "local" if local else RESUME
    return use, tables


def block(use: dict, tables: dict) -> str:
    """TOML for them (json's strings are TOML's)."""
    out = ["[use]", *(f"{k} = {json.dumps(v)}" for k, v in use.items())]
    for name, table in tables.items():
        out += ["", f"[engines.{name}]", *(f"{k} = {json.dumps(v)}" for k, v in table.items())]
    return "\n".join(out) + "\n"


def at_start() -> None:
    """Called when the reconciler starts: an instance made before 2026-12-24 is migrated once, by itself, so that an
    engine update never leaves it without a model. A new instance is marked at creation and gets no model."""
    con = db.connect()
    try:
        if db.ENGINES_CHOSEN in db.get_meta(con):
            return
        print("engines: instance made by an older version, keeping the models it used", flush=True)
        main([])
        db.set_meta(con, db.ENGINES_CHOSEN, True)
    except (OSError, ValueError) as exc:   # unreadable or read-only config: say it, try again at the next start
        print(f"engines: not migrated ({exc}); see docs/engines.md", flush=True)
    finally:
        con.close()


def main(argv: list[str] | None = None) -> int:
    argparse.ArgumentParser(prog="python -m browser_agents.migrate_engines", description=__doc__,
                            formatter_class=argparse.RawDescriptionHelpFormatter).parse_args(argv)
    load_env()
    path = engines.config_path()
    text = path.read_text(encoding="utf-8") if path.is_file() else None
    cfg = engines.load()
    if cfg.get("use"):
        print(f"Nothing to do: {path} already has a [use] table.")
        return 0
    use, tables = former()
    if cfg.get("models") or cfg.get("engine"):
        use.pop("autopilot", None)
    body = block(use, tables)
    if text is not None and text != verbs.TEMPLATE:
        print(f"{path} is yours and was not touched. Add this to it:\n{body}", end="")
        return 1
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(verbs.TEMPLATE + "\n" + body, encoding="utf-8")
    print(f"written: {path} ({', '.join(use)})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
