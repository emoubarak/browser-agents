"""Once, for an instance made before the autopilot lost its built-in models: keep asking the same ones.

    uv run --project browser_agents python -m browser_agents.migrate_engines    (BROWSER_AGENTS_HOME names another instance)

Writes `models = ...` to the instance's config.toml. Nothing is written when BRAIN_MODELS, `models` or [engine] already
answers, on a local-only instance, or into a config.toml you edited (the line to add is printed instead)."""
import sys

from . import engines, verbs
from .runtime import load_env, local_only

# what the code asked before 2026-12-24 when BRAIN_MODELS was unset
FORMER_MODELS = "deepseek/deepseek-v4.1-flash@together:off,openai/gpt-oss-120b@cerebras:low"


def main() -> int:
    import os
    load_env()
    if os.environ.get("BRAIN_MODELS") or engines.default_models():
        print("Nothing to do: the autopilot's models are already set.")
        return 0
    if local_only():
        print("Nothing to do: a local-only instance never had those models.")
        return 0
    path = engines.config_path()
    line = f'models = "{FORMER_MODELS}"\n'
    if path.is_file() and path.read_text(encoding="utf-8") != verbs.TEMPLATE:
        print(f"{path} is yours and was not touched. Add this line before its first table:\n{line}", end="")
        return 1
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(line + verbs.TEMPLATE, encoding="utf-8")
    print(f"written: {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
