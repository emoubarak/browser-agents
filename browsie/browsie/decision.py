"""Which decision model a task's jev steps use: the « Décision » select of the back-office (tasks.decision_engine).

A jev step asks a decision model (System One API, `POST /v1/systemone`) which operation and which control come next.
`''`: the default, what the configuration says (`default_label` names it). `jev`: TypeSafe's hosted Jev, with the
person's own key (TYPESAFE_API_KEY), or through the AI included (plus.py) when it does the tasks or there is no such key. `openrouter/...`: any OpenRouter chat model
(DECISION_PROVIDER=openrouter, OPENROUTER_API_KEY), picked from the same catalog as the « Lancer avec » OpenRouter
models. bin/browser-attach runs the official jev-ultrafast with bin/upstream_check.py applied, which reads
DECISION_PROVIDER and TYPESAFE_MODEL (= the OpenRouter model id). The local Clef-Flash and WebJev decision models were
removed on 2026-12-23; old task keys fall back to the default.
"""
import os
import re
from pathlib import Path

from . import plus
from .launcher import OPENROUTER_RX

DEFAULT = "jev"
DECISIONS = {
    "jev": {"label": "Jev (TypeSafe)"},
}
INCLUDED = "Jev, included"   # with the AI included: no key of the person's own
ALIASES = {}   # keys of removed local decision models are refused for new choices; old stored tasks fall back to the default in env()


def available() -> dict:
    """The choices this instance offers, in the order the select shows them: Jev only (OpenRouter models are
    offered separately by the back-office when not local-only)."""
    return {k: d for k, d in DECISIONS.items() if not d.get("local")}


def is_openrouter_key(key: str) -> bool:
    """An `openrouter/...` decision model picked from the catalog (or typed by hand): any OpenRouter chat
    model, never gated by the catalog (OpenRouter refuses an unknown one itself). Purely syntactic, no I/O."""
    return bool(key) and bool(OPENROUTER_RX.match(key))


def resolve(key: str) -> str:
    return ALIASES.get(key or "", key or DEFAULT)


def conflict(engine: dict | None, key: str) -> str:
    """Why a « Lancer avec » engine (launcher.ENGINES entry) cannot run with this decision model, or ''."""
    d = DECISIONS.get(resolve(key), {})
    if engine and engine.get("gpu") and d.get("gpu") == engine["gpu"]:
        other = "iGPU" if engine["gpu"] == "rtx" else "RTX"
        return (f"{engine['label']} and {d['label']} cannot share the same GPU: "
                f"put one of the two on the {other}")
    return ""


class NotConfigured(Exception):
    """Nothing says which model decides the clicks."""


def own_key() -> bool:
    """The person has a TypeSafe key of their own, where browser-attach looks for it: the environment, else ~/.bashrc."""
    rc = Path.home() / ".bashrc"
    return bool(os.environ.get("TYPESAFE_API_KEY") or rc.exists() and re.search(r"^\s*export\s+TYPESAFE_API_KEY=", rc.read_text(), re.M))


def _jev() -> tuple:
    """With the AI included at work, Jev comes with it: everything or your own setup, never a mix to guess."""
    from . import engines
    return ("plus",) if plus.code() and (engines.use("run") == plus.KEY or not own_key()) else ("jev",)


def _asked(key: str) -> tuple:
    """Who picks the clicks of a task whose choice is `key`: ("jev",), ("plus",) (Jev too, with the AI included),
    ("openrouter", model), ("provider", name), ("engine", table name, table) or ("none",). The one rule behind env() and the labels."""
    from . import engines
    if key == DEFAULT:   # « Jev » picked on the task
        return _jev()
    # a task's own choice is Jev or an OpenRouter model; any other stored key (a removed local model) says nothing
    chosen = key if is_openrouter_key(key) else engines.use("click")
    if is_openrouter_key(chosen):
        return ("openrouter", chosen[len("openrouter/"):])
    if os.environ.get("DECISION_PROVIDER"):   # a provider set in the environment
        return ("provider", os.environ["DECISION_PROVIDER"])
    if chosen == DEFAULT:
        return _jev()
    own = engines.entries().get(chosen) if chosen else engines.openai_for("click")
    if not own and not chosen and engines.use("run") == plus.KEY and plus.code():   # the AI included picks them with Jev
        return _jev()
    if not own or own.get("type") != "openai":
        return ("none",)
    return ("engine", chosen or engines.DEFAULT_NAME, own)


def default_label() -> str:
    """What a task left on the default will ask, in words (never a secret): for every surface that offers the choice."""
    from . import engines
    try:
        kind, *rest = _asked("")
    except ValueError:   # an unreadable config.toml
        return "not configured"
    if kind == "jev":
        return DECISIONS[DEFAULT]["label"]
    if kind == "plus":
        return INCLUDED
    if kind == "openrouter":
        return f"{rest[0]} (OpenRouter)"
    if kind == "provider":
        model = os.environ.get("TYPESAFE_MODEL")
        return f"{model + ', ' if model else ''}DECISION_PROVIDER={rest[0]}"
    if kind == "engine":
        name, own = rest
        return f"{own['model']} ([{'engine' if name == engines.DEFAULT_NAME else 'engines.' + name}])"
    return "not configured"


def env(key: str) -> dict:
    """What a browser-attach child needs for jev's two models (click decision and text typing), on top of the current
    environment. `key` is the task's choice; '': what the configuration says. Raises NotConfigured."""
    from . import engines
    out = dict(os.environ)
    kind, *rest = _asked(key)
    if kind == "openrouter":
        # any OpenRouter chat model answers the operation/target choice as JSON (bin/upstream_check.py);
        # OPENROUTER_API_KEY is required: the step fails loudly without it.
        out.update({"DECISION_PROVIDER": "openrouter", "TYPESAFE_MODEL": rest[0], "DECISION_TIMEOUT": "60"})
    elif kind == "jev" and key == DEFAULT:   # picked on the task: TypeSafe, even over a provider of the environment
        if out.pop("DECISION_PROVIDER", None):
            out.pop("TYPESAFE_MODEL", None)
    elif kind == "plus":   # its code is in the environment already (BROWSIE_PLUS_KEY)
        out.update({"DECISION_PROVIDER": "plus", "DECISION_PLUS_URL": f"{plus.url()}/v1"})
        out.pop("TYPESAFE_MODEL", None)
    elif kind == "engine":
        own = rest[1]
        out.update({"DECISION_PROVIDER": "openrouter", "TYPESAFE_MODEL": own["model"], "DECISION_TIMEOUT": "60",
                    "DECISION_OPENROUTER_BASE_URL": own["base_url"],
                    "OPENROUTER_API_KEY": os.environ.get(own.get("api_key_env") or "", "") or "local"})
    elif kind == "none":
        raise NotConfigured("the model that picks the clicks is " + engines.missing("click"))
    text = engines.openai_for("type")
    if text:   # TEXT_MODEL* set by the user win, one by one
        out.setdefault("TEXT_MODEL", text["model"])
        out.setdefault("TEXT_MODEL_BASE_URL", text["base_url"])
        key_of = os.environ.get(text.get("api_key_env") or "", "")
        out.setdefault("TEXT_MODEL_API_KEY", key_of or "local")
    elif not (out.get("TEXT_MODEL") and out.get("TEXT_MODEL_BASE_URL")):
        out.pop("TEXT_MODEL_API_KEY", None)   # jev's own built-in model is never used: typing says what is missing
    return out
