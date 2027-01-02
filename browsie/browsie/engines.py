"""The owner's own engines, from the instance's config.toml (docs/engines.md). Data only: nothing here calls a model.

    [engine]                    # the autopilot's model when BRAIN_MODELS is unset
    type = "openai"             # base_url, model, api_key_env (the variable's name, never the key)
                                # or type = "command": command = [...], the prompt on stdin or as "{prompt}"
    [engines.NAME]              # named ones: « NAME@engine » in BRAIN_MODELS; a command with unguarded = true is also
                                # offered under « Run with »
    models = "a@engine,b@engine"   # (top level) a fallback list, read when BRAIN_MODELS is unset
"""
import fcntl
import json
import os
import re
import tempfile
import time
import tomllib
from pathlib import Path

DEFAULT_NAME = "default"   # the name of the [engine] table
NAME_RX = re.compile(r"^[a-z0-9][a-z0-9_.-]*$")
HARNESSES = ("opencode", "claude", "agy", "pi")
EFFORTS = ("", "low", "medium", "high")
MODEL_ID_RX = re.compile(r"^[\w./:@+\-]+$")
PROVIDER_ID_RX = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9._-]*$")


def config_path() -> Path:
    """BROWSIE_CONFIG; else <instance>/config.toml for another instance, or when the engine's own folder has
    one; else ~/.config/browsie/config.toml. The same answer whether BROWSIE_HOME names the engine's own
    folder (the reconciler and its runs set it) or is unset (a terminal)."""
    from .runtime import HOME, MAIN
    if os.environ.get("BROWSIE_CONFIG"):
        return Path(os.environ["BROWSIE_CONFIG"]).expanduser()
    if not MAIN or (HOME / "config.toml").is_file():
        return HOME / "config.toml"
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "browsie" / "config.toml"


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


def hidden_engines() -> set[str]:
    """Built-in engine keys hidden by the owner in config.toml (`hidden_engines = [...]`)."""
    try:
        raw = load().get("hidden_engines")
    except ValueError:
        return set()
    if not isinstance(raw, list):
        return set()
    return {str(k).strip().lower() for k in raw if isinstance(k, str) and NAME_RX.match(k.strip().lower())}


def problem(entry: dict) -> str:
    """Why this table cannot be used, or ''."""
    kind = entry.get("type")
    if kind == "command":
        argv = entry.get("command")
        ok = isinstance(argv, list) and argv and all(isinstance(a, str) for a in argv)
        return "" if ok else "command must be a list of words"
    if kind == "openai":
        return "" if entry.get("base_url") and entry.get("model") else "needs base_url and model"
    if kind == "harness":
        h = str(entry.get("harness") or "").strip().lower()
        model = str(entry.get("model") or "").strip()
        provider = str(entry.get("provider") or "").strip()
        effort = str(entry.get("effort") or "").strip().lower()
        if h not in HARNESSES:
            return f"harness must be one of {', '.join(HARNESSES)}"
        if not model or not MODEL_ID_RX.match(model):
            return "needs a valid model id"
        if provider and not PROVIDER_ID_RX.match(provider):
            return "invalid provider id"
        if h in ("opencode", "pi") and not provider and "/" not in model:
            return f"{h} harness needs a provider (e.g. opencode-go, openrouter, llama-swap)"
        if effort not in EFFORTS:
            return "effort must be low, medium, or high"
        return ""
    return 'type must be "harness", "command" or "openai"'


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
    from . import plus
    try:
        tables, wanted = entries(), use(name)
    except ValueError:
        return {}
    entry = tables.get(wanted or DEFAULT_NAME) or {}
    if not entry and not wanted and use("run") == plus.KEY and name not in ("image", "click"):   # the AI included does the small jobs too; its clicks: decision.py
        entry = plus.table()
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
    if name == "click":
        from . import decision
        if decision.default_label() == decision.INCLUDED:
            return decision.INCLUDED
    return ""


def default_models() -> str:
    """What the autopilot asks when BRAIN_MODELS is unset: `models` of the file, else its [engine]; '' without either."""
    cfg = load()
    if cfg.get("models"):
        return str(cfg["models"])
    return f"{DEFAULT_NAME}@engine" if cfg.get("engine") else ""


# ---- UI config edits (config.wish.json -> config.toml, same wish pattern as settings.py) ----

CONFIG_WISH = "config.wish.json"
ENV_NAME_RX = re.compile(r"^[A-Z_][A-Z0-9_]*$")
EDITABLE_USES = set(USES) | {"resume"}


class ConfigInvalid(ValueError):
    pass


def wish_path(data: Path) -> Path:
    return data / CONFIG_WISH


def summary() -> dict:
    """Non-secret summary of config.toml for the back-office: `[use]` and `[engines.*]` tables."""
    try:
        cfg = load()
    except ValueError as exc:
        return {"path": str(config_path()), "use": {}, "engines": {}, "hidden": [], "error": str(exc)}
    raw_use = cfg.get("use") if isinstance(cfg.get("use"), dict) else {}
    use_out = {str(k): str(v) for k, v in raw_use.items() if isinstance(v, (str, int, float, bool))}
    raw_hidden = cfg.get("hidden_engines") if isinstance(cfg.get("hidden_engines"), list) else []
    hidden_out = sorted({str(k).strip().lower() for k in raw_hidden if isinstance(k, str) and NAME_RX.match(k.strip().lower())})
    eng_out = {}
    for name, tbl in entries().items():
        if tbl.get("type") == "harness":
            eng_out[name] = {
                "type": "harness",
                "harness": str(tbl.get("harness") or "").strip().lower(),
                "provider": str(tbl.get("provider") or ""),
                "model": str(tbl.get("model") or ""),
                "label": str(tbl.get("label") or ""),
                "effort": str(tbl.get("effort") or ""),
                "removable": name != DEFAULT_NAME,
            }
        elif tbl.get("type") == "openai":
            eng_out[name] = {
                "type": "openai",
                "base_url": str(tbl.get("base_url") or ""),
                "model": str(tbl.get("model") or ""),
                "api_key_env": str(tbl.get("api_key_env") or ""),
                "label": str(tbl.get("label") or ""),
                "removable": name != DEFAULT_NAME,
            }
        elif tbl.get("type") == "command":
            eng_out[name] = {
                "type": "command",
                "command": list(tbl.get("command") or []),
                "unguarded": bool(tbl.get("unguarded")),
                "label": str(tbl.get("label") or ""),
                "removable": name != DEFAULT_NAME,
            }
    return {"path": str(config_path()), "use": use_out, "engines": eng_out, "hidden": hidden_out, "error": ""}


def _clean_line(val: str, label: str) -> str:
    v = str(val or "").strip()
    if "\n" in v or "\r" in v or "\0" in v or len(v) > 500:
        raise ConfigInvalid(f"{label}: one clean line only")
    return v


def _reserved_builtin_keys() -> tuple[set[str], set[str]]:
    """Return (all_reserved_keys, hideable_builtin_keys) from launcher without circular top-level imports."""
    from .launcher import ENGINES, LOCAL
    hideable = {k for k, e in ENGINES.items() if not e.get("full")} | {LOCAL}
    reserved = set(ENGINES) | {LOCAL}
    return reserved, hideable


def clean_wish(body: dict) -> dict:
    """Validate a config.toml edit wish (never stores raw secrets)."""
    if not isinstance(body, dict):
        raise ConfigInvalid("invalid config payload")
    reserved_builtins, hideable_builtins = _reserved_builtin_keys()
    out: dict = {}
    if "use" in body and body["use"] is not None:
        if not isinstance(body["use"], dict):
            raise ConfigInvalid("use must be a mapping")
        use_clean = {}
        for k, v in body["use"].items():
            if k not in EDITABLE_USES:
                raise ConfigInvalid(f"unknown [use] key: {k}")
            if v is None or str(v).strip() == "":
                use_clean[k] = None
            else:
                use_clean[k] = _clean_line(str(v), k)
        if use_clean:
            out["use"] = use_clean
    if "add_engine" in body and body["add_engine"] is not None:
        ae = body["add_engine"]
        if not isinstance(ae, dict):
            raise ConfigInvalid("add_engine must be a mapping")
        name = str(ae.get("name") or "").strip().lower()
        if not NAME_RX.match(name) or name == DEFAULT_NAME:
            raise ConfigInvalid(f"invalid engine name: {name!r} (lowercase letters, digits, -, _)")
        if name in reserved_builtins:
            raise ConfigInvalid(f"{name!r} is a reserved built-in engine ID; pick another name")
        kind = str(ae.get("type") or "").strip().lower()
        label = _clean_line(ae.get("label") or "", "label")
        if kind == "harness":
            h = _clean_line(ae.get("harness") or "", "harness").lower()
            provider = _clean_line(ae.get("provider") or "", "provider")
            model = _clean_line(ae.get("model") or "", "model")
            effort = _clean_line(ae.get("effort") or "", "effort").lower()
            if h not in HARNESSES:
                raise ConfigInvalid(f"harness must be one of {', '.join(HARNESSES)}")
            if not provider and h in ("opencode", "pi") and "/" in model:
                provider, model = model.split("/", 1)
            if h in ("opencode", "pi") and not provider:
                raise ConfigInvalid(f"{h} requires a provider (e.g. opencode-go, openrouter, llama-swap)")
            if provider and not PROVIDER_ID_RX.match(provider):
                raise ConfigInvalid(f"invalid provider: {provider!r}")
            if not model or not MODEL_ID_RX.match(model):
                raise ConfigInvalid("model is required (letters, digits, /, ., -, _, :)")
            if effort not in EFFORTS:
                raise ConfigInvalid("effort must be low, medium, or high")
            entry = {"type": "harness", "harness": h, "model": model}
            if provider:
                entry["provider"] = provider
            if label:
                entry["label"] = label
            if effort:
                entry["effort"] = effort
        elif kind == "openai":
            base_url = _clean_line(ae.get("base_url") or "", "base_url")
            model = _clean_line(ae.get("model") or "", "model")
            api_key_env = _clean_line(ae.get("api_key_env") or "", "api_key_env")
            if not re.match(r"^https?://\S+$", base_url):
                raise ConfigInvalid("base_url must start with http:// or https://")
            if not model:
                raise ConfigInvalid("model is required")
            if api_key_env and not ENV_NAME_RX.match(api_key_env):
                raise ConfigInvalid("api_key_env must be an environment variable name (e.g. MY_API_KEY)")
            entry = {"type": "openai", "base_url": base_url, "model": model}
            if api_key_env:
                entry["api_key_env"] = api_key_env
            if label:
                entry["label"] = label
        elif kind == "command":
            raw_cmd = ae.get("command")
            if isinstance(raw_cmd, str):
                import shlex
                try:
                    argv = shlex.split(raw_cmd)
                except ValueError as exc:
                    raise ConfigInvalid(f"command syntax error: {exc}") from None
            elif isinstance(raw_cmd, list):
                argv = [_clean_line(str(a), "command") for a in raw_cmd if str(a).strip()]
            else:
                argv = []
            if not argv:
                raise ConfigInvalid("command cannot be empty")
            entry = {"type": "command", "command": argv}
            if ae.get("unguarded"):
                entry["unguarded"] = True
            if label:
                entry["label"] = label
        else:
            raise ConfigInvalid('engine type must be "harness", "openai" or "command"')
        out["add_engine"] = {"name": name, "entry": entry}
    if "remove_engine" in body and body["remove_engine"] is not None:
        rname = str(body["remove_engine"]).strip().lower()
        if not NAME_RX.match(rname) or rname == DEFAULT_NAME:
            raise ConfigInvalid(f"cannot remove engine: {rname!r}")
        out["remove_engine"] = rname
    if "hide_engine" in body and body["hide_engine"] is not None:
        hname = str(body["hide_engine"]).strip().lower()
        if not NAME_RX.match(hname) or hname == DEFAULT_NAME or hname not in hideable_builtins:
            raise ConfigInvalid(f"not a built-in engine: {hname!r}")
        out["hide_engine"] = hname
    if "restore_engine" in body and body["restore_engine"] is not None:
        rname = str(body["restore_engine"]).strip().lower()
        if rname != "*" and (not NAME_RX.match(rname) or rname == DEFAULT_NAME):
            raise ConfigInvalid(f"cannot restore engine: {rname!r}")
        out["restore_engine"] = rname
    if not out:
        raise ConfigInvalid("no config change provided")
    return out


def add_wish(data: Path, body: dict) -> dict:
    clean = clean_wish(body)
    path = wish_path(data)
    with open(data / f".{CONFIG_WISH}.lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            queue = json.loads(path.read_text()).get("ops", [])
            if not isinstance(queue, list):
                queue = []
        except (OSError, ValueError):
            queue = []
        queue.append(clean)
        fd, tmp = tempfile.mkstemp(dir=data, prefix=f".{CONFIG_WISH}.")
        try:
            with os.fdopen(fd, "w") as f:
                f.write(json.dumps({"ops": queue, "at": time.time()}))
            os.chmod(tmp, 0o600)
            os.replace(tmp, path)
        except BaseException:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise
    return {"queued": len(queue)}


def _toml_val(v) -> str:
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return str(v)
    if isinstance(v, list):
        return "[" + ", ".join(_toml_val(x) for x in v) + "]"
    return json.dumps(str(v), ensure_ascii=False)


_HEADER_RX = re.compile(r"^\s*\[{1,2}([^\[\]]+)\]{1,2}\s*(?:#.*)?$")


def _split_toml_comment(line: str) -> tuple[str, str]:
    """Split a TOML line into (code, comment_with_leading_space), ignoring `#` inside single/double quotes."""
    in_dq = in_sq = False
    esc_next = False
    for i, ch in enumerate(line):
        if esc_next:
            esc_next = False
            continue
        if in_dq:
            if ch == "\\":
                esc_next = True
            elif ch == '"':
                in_dq = False
        elif in_sq:
            if ch == "'":
                in_sq = False
        else:
            if ch == '"':
                in_dq = True
            elif ch == "'":
                in_sq = True
            elif ch == "#":
                j = i
                while j > 0 and line[j - 1] in (" ", "\t"):
                    j -= 1
                return line[:j], line[j:]
    return line, ""


def _bracket_delta(code: str) -> int:
    """Net `[` minus `]` count in a TOML code fragment, ignoring brackets inside strings."""
    in_dq = in_sq = False
    esc_next = False
    delta = 0
    for ch in code:
        if esc_next:
            esc_next = False
            continue
        if in_dq:
            if ch == "\\":
                esc_next = True
            elif ch == '"':
                in_dq = False
        elif in_sq:
            if ch == "'":
                in_sq = False
        else:
            if ch == '"':
                in_dq = True
            elif ch == "'":
                in_sq = True
            elif ch == "[":
                delta += 1
            elif ch == "]":
                delta -= 1
    return delta


def _norm_table(header: str) -> str:
    parts = [p.strip().strip('"').strip("'") for p in header.split(".")]
    return ".".join(parts)


def _engine_header(name: str) -> str:
    return f'[engines."{name}"]' if "." in name else f"[engines.{name}]"


def _patch_toml(existing_text: str, ops: list[dict]) -> tuple[str, bool]:
    """Patch [use] and [engines.*] in place while preserving comments, blank lines, and all other tables."""
    raw_lines = existing_text.splitlines() if existing_text else ["# browsie configuration (docs/engines.md)"]
    sections: list[tuple[str | None, list[str]]] = []
    cur_name: str | None = None
    cur_lines: list[str] = []
    for line in raw_lines:
        m = _HEADER_RX.match(line)
        if m:
            sections.append((cur_name, cur_lines))
            cur_name = _norm_table(m.group(1))
            cur_lines = [line]
        else:
            cur_lines.append(line)
    sections.append((cur_name, cur_lines))

    changed = False
    existing_cfg = tomllib.loads(existing_text) if existing_text.strip() else {}
    raw_hid = existing_cfg.get("hidden_engines") if isinstance(existing_cfg.get("hidden_engines"), list) else []
    hidden_set = {str(k).strip().lower() for k in raw_hid if isinstance(k, str) and NAME_RX.match(k.strip().lower())}

    def _find_sec(target: str) -> int | None:
        for i, (sname, _) in enumerate(sections):
            if sname == target:
                return i
        return None

    def _write_hidden() -> None:
        nonlocal changed
        top = sections[0][1]
        key_rx = re.compile(r"^\s*hidden_engines\s*=")
        start = next((j for j, ln in enumerate(top) if key_rx.match(ln)), None)
        end = start
        trailing_comment = ""
        if start is not None:
            code0, comment0 = _split_toml_comment(top[start])
            val0 = code0.split("=", 1)[1]
            depth = _bracket_delta(val0)
            if depth > 0:
                k = start + 1
                while k < len(top) and depth > 0:
                    ck, _ = _split_toml_comment(top[k])
                    depth += _bracket_delta(ck)
                    end = k
                    k += 1
            else:
                trailing_comment = comment0
        new_sorted = sorted(hidden_set)
        if not new_sorted:
            if start is not None:
                del top[start:end + 1]
                changed = True
            return
        new_line = f"hidden_engines = {_toml_val(new_sorted)}{trailing_comment}"
        if start is not None:
            if end == start and top[start].strip() == new_line.strip():
                return
            top[start:end + 1] = [new_line]
            changed = True
        else:
            ins = len(top)
            while ins > 0 and not top[ins - 1].strip():
                ins -= 1
            top.insert(ins, new_line)
            changed = True

    def _clear_use_refs(targets: set[str], exact_keys: tuple[str, ...], list_keys: tuple[str, ...] = ()) -> None:
        nonlocal changed
        idx = _find_sec("use")
        if idx is None:
            return
        sec_lines = sections[idx][1]
        for k in exact_keys:
            key_rx = re.compile(rf"^\s*{re.escape(k)}\s*=")
            hit = next((j for j in range(1, len(sec_lines)) if key_rx.match(sec_lines[j])), None)
            if hit is None:
                continue
            try:
                val = tomllib.loads(sec_lines[hit]).get(k)
            except tomllib.TOMLDecodeError:
                continue
            if isinstance(val, str) and val.strip() in targets:
                sec_lines.pop(hit)
                changed = True
        for k in list_keys:
            key_rx = re.compile(rf"^\s*{re.escape(k)}\s*=")
            hit = next((j for j in range(1, len(sec_lines)) if key_rx.match(sec_lines[j])), None)
            if hit is None:
                continue
            try:
                val = tomllib.loads(sec_lines[hit]).get(k)
            except tomllib.TOMLDecodeError:
                continue
            if not isinstance(val, str):
                continue
            items = [it.strip() for it in val.split(",") if it.strip()]
            kept = [it for it in items if not any(it == f"{t}@engine" or it.startswith(f"{t}@engine:") for t in targets)]
            if len(kept) == len(items):
                continue
            _, comment = _split_toml_comment(sec_lines[hit])
            if kept:
                sec_lines[hit] = f"{k} = {_toml_val(','.join(kept))}{comment}"
            else:
                sec_lines.pop(hit)
            changed = True

    for op in ops:
        if "use" in op:
            idx = _find_sec("use")
            for k, v in op["use"].items():
                key_rx = re.compile(rf"^(\s*){re.escape(k)}\s*=")
                if idx is None:
                    if v is None:
                        continue
                    if sections and sections[-1][1] and sections[-1][1][-1].strip():
                        sections[-1][1].append("")
                    sections.append(("use", ["[use]", f"{k} = {_toml_val(v)}"]))
                    idx = len(sections) - 1
                    changed = True
                    continue
                sec_lines = sections[idx][1]
                hit = next((j for j in range(1, len(sec_lines)) if key_rx.match(sec_lines[j])), None)
                if v is None:
                    if hit is not None:
                        sec_lines.pop(hit)
                        changed = True
                else:
                    new_line = f"{k} = {_toml_val(v)}"
                    if hit is not None:
                        if sec_lines[hit].strip() != new_line:
                            sec_lines[hit] = new_line
                            changed = True
                    else:
                        # Insert before trailing blank lines of the [use] section
                        ins = len(sec_lines)
                        while ins > 1 and not sec_lines[ins - 1].strip():
                            ins -= 1
                        sec_lines.insert(ins, new_line)
                        changed = True
        if "add_engine" in op:
            name = op["add_engine"]["name"]
            entry = op["add_engine"]["entry"]
            target = f"engines.{name}"
            block = [_engine_header(name)] + [f"{k} = {_toml_val(v)}" for k, v in entry.items()]
            idx = _find_sec(target)
            if idx is not None:
                # Preserve trailing blank line if section had one
                trail = [""] if (len(sections[idx][1]) > 1 and not sections[idx][1][-1].strip()) else []
                if sections[idx][1] != block + trail:
                    sections[idx] = (target, block + trail)
                    changed = True
            else:
                if sections and sections[-1][1] and sections[-1][1][-1].strip():
                    sections[-1][1].append("")
                sections.append((target, block))
                changed = True
        if "remove_engine" in op:
            rname = op["remove_engine"]
            target = f"engines.{rname}"
            idx = _find_sec(target)
            if idx is not None:
                sections.pop(idx)
                changed = True
            _clear_use_refs({rname}, ("run", "resume", "click", "type", "image"), ("autopilot", "read", "translate"))
        if "hide_engine" in op:
            hname = op["hide_engine"]
            if hname not in hidden_set:
                hidden_set.add(hname)
                _write_hidden()
            _clear_use_refs({hname, f"{hname}-moi"}, ("run", "resume"))
        if "restore_engine" in op:
            rname = op["restore_engine"]
            if rname == "*":
                if hidden_set:
                    hidden_set.clear()
                    _write_hidden()
            elif rname in hidden_set:
                hidden_set.discard(rname)
                _write_hidden()

    out_lines: list[str] = []
    for _, slines in sections:
        out_lines.extend(slines)
    text = "\n".join(out_lines).rstrip() + "\n"
    tomllib.loads(text)   # verify valid TOML before touching disk
    return text, changed


def apply_pending(data: Path) -> bool:
    """Apply pending config.wish.json edits atomically to config.toml. Returns True if config changed."""
    path, claimed = wish_path(data), data / f"{CONFIG_WISH}.applying"
    if path.exists() and not claimed.exists():
        with open(data / f".{CONFIG_WISH}.lock", "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            os.replace(path, claimed)
    if not claimed.exists():
        return False
    try:
        try:
            ops = json.loads(claimed.read_text()).get("ops", [])
        except (OSError, ValueError):
            return False
        cfg_file = config_path()
        if cfg_file.is_file():
            try:
                existing_text = cfg_file.read_text(encoding="utf-8")
                tomllib.loads(existing_text)
            except (OSError, tomllib.TOMLDecodeError):
                return False
        else:
            existing_text = ""
        text, changed = _patch_toml(existing_text, ops)
        if changed:
            cfg_file.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp = tempfile.mkstemp(dir=cfg_file.parent, prefix=".config.toml.")
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as f:
                    f.write(text)
                os.chmod(tmp, 0o600)
                os.replace(tmp, cfg_file)
            except BaseException:
                try:
                    os.unlink(tmp)
                except OSError:
                    pass
                raise
        return changed
    finally:
        claimed.unlink(missing_ok=True)
