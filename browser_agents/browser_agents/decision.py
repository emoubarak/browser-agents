"""Which decision model a task's jev steps use: the « Décision » select of the back-office (tasks.decision_engine).

A jev step asks a decision model (System One API, `POST /v1/systemone`) which operation and which control come next.
`jev`: TypeSafe's hosted Jev (TYPESAFE_API_KEY), the default. `openrouter/...`: any OpenRouter chat model
(DECISION_PROVIDER=openrouter, OPENROUTER_API_KEY), picked from the same catalog as the « Lancer avec » OpenRouter
models. bin/browser-attach runs the official jev-ultrafast with bin/upstream_check.py applied, which reads
DECISION_PROVIDER and TYPESAFE_MODEL (= the OpenRouter model id). The local Clef-Flash and WebJev decision models were
removed on 2026-12-23 (decisions go through Jev or OpenRouter); old task keys fall back to Jev.
"""
import os

from .launcher import OPENROUTER_RX

DEFAULT = "jev"
DECISIONS = {
    "jev": {"label": "Jev (TypeSafe)"},
}
ALIASES = {}   # keys of removed local decision models are refused for new choices; old stored tasks fall back to Jev in env()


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


def env(key: str) -> dict:
    """What a browser-attach child needs for jev's two models (click decision and text typing), on top of the current
    environment. `key` is the task's choice; '' or the default name: what the configuration says. Raises NotConfigured."""
    from . import engines
    out = dict(os.environ)
    explicit = key == DEFAULT   # « Jev » picked on the task
    # a task's own choice is Jev or an OpenRouter model; any other stored key (a removed local model) says nothing
    chosen = key if is_openrouter_key(key) else "" if explicit else engines.use("click")
    if is_openrouter_key(chosen):
        # any OpenRouter chat model answers the operation/target choice as JSON (bin/upstream_check.py);
        # OPENROUTER_API_KEY is required: the step fails loudly without it.
        out.update({"DECISION_PROVIDER": "openrouter", "TYPESAFE_MODEL": chosen[len("openrouter/"):], "DECISION_TIMEOUT": "60"})
    elif explicit or chosen == DEFAULT or out.get("DECISION_PROVIDER"):
        pass   # TypeSafe's Jev, or a provider set in the environment
    else:
        own = engines.entries().get(chosen) if chosen else engines.openai_for("click")
        if not own or own.get("type") != "openai":
            raise NotConfigured("the model that picks the clicks is " + engines.missing("click"))
        out.update({"DECISION_PROVIDER": "openrouter", "TYPESAFE_MODEL": own["model"], "DECISION_TIMEOUT": "60",
                    "DECISION_OPENROUTER_BASE_URL": own["base_url"],
                    "OPENROUTER_API_KEY": os.environ.get(own.get("api_key_env") or "", "") or "local"})
    text = engines.openai_for("type")
    if text:   # TEXT_MODEL* set by the user win, one by one
        out.setdefault("TEXT_MODEL", text["model"])
        out.setdefault("TEXT_MODEL_BASE_URL", text["base_url"])
        key_of = os.environ.get(text.get("api_key_env") or "", "")
        out.setdefault("TEXT_MODEL_API_KEY", key_of or "local")
    elif not (out.get("TEXT_MODEL") and out.get("TEXT_MODEL_BASE_URL")):
        out.pop("TEXT_MODEL_API_KEY", None)   # jev's own built-in model is never used: typing says what is missing
    return out
