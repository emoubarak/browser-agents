"""Réglages: the instance's keys and settings, edited from the back-office (onglet « Réglages »).

The secrets live in the instance's .env on the host (runtime.ENV_FILE, chmod 600); the back-office container never sees
it. So the page writes a wish (`settings.wish.json` next to state.db, chmod 600, values in it only until applied), and the
host's reconciler applies it to .env (atomic, comments and order kept), publishes what is set (meta `settings`: set or
not, a secret's last 4 characters, never its value), then restarts what read the old values: the back-office container
for the keys compose passes to it, itself for the rest (systemd starts it again, the Telegram bot with it). Moving the
instance to another machine: clone, `admin serve`, then paste the keys in « Réglages » instead of copying .env by hand.

Never here: Claude credentials (docs/policy.md, rule 2), nor what instance.env defines (ports, names: the instance).
"""
from __future__ import annotations

import fcntl
import json
import os
import re
import tempfile
import time
from pathlib import Path

# (key, group, label, secret, hint). Labels and hints are shown as is: English (UI labels in English).
CATALOG = [
    # core: what a new user needs first
    ("OPENROUTER_API_KEY", "ai", "OpenRouter key", True,
     "Get one at openrouter.ai/settings/keys. It gives access to most AI models, and to image creation."),
    ("BROWSIE_PLUS_KEY", "ai", "Browsie code", True,
     "The code of the AI included, kept by its own card (plus.py)."),
    ("TYPESAFE_API_KEY", "ai", "TypeSafe key (Jev)", True, "Runs Jev with your own account. Not needed with the AI included."),
    ("BRAIN_MODELS", "ai", "Autopilot models", False,
     "model@provider[:off|low] or NAME@engine, in the order they are tried. Empty: what config.toml says (docs/engines.md)."),
    ("TEXT_MODEL_API_KEY", "ai", "Key of the model that types the text", True, "Usually the same OpenRouter key."),
    ("TEXT_MODEL", "ai", "Model that types the text", False, "E.g. a cheap vision model. Empty: what config.toml says (docs/engines.md); none is built in."),
    ("TEXT_MODEL_BASE_URL", "ai", "Address of this model", False, "E.g. https://openrouter.ai/api/v1."),
    ("TEXT_MODEL_REASONING", "ai", "Reasoning level of this model", False, "none, low, medium or high."),
    ("TELEGRAM_BOT_TOKEN", "phone", "Telegram bot token", True, "Given by @BotFather (/newbot)."),
    ("TELEGRAM_CHAT_ID", "phone", "Telegram chat ID", False,
     "Send /start to the bot, then open https://api.telegram.org/bot<token>/getUpdates: the number after \"chat\":{\"id\"."),
    ("NTFY_URL", "phone", "ntfy address (optional)", True, "https://ntfy.sh/<secret topic>, in addition to or instead of Telegram."),
    ("PUBLIC_BASE", "links", "This machine's address for links", False,
     "The address your phone opens for links (live browser view, back-office). E.g. http://192.168.1.20 or "
     "https://host.example.com (no port). Leave 127.0.0.1 if everything stays on this PC."),
    ("NEKO_NAT1TO1", "links", "This machine's address for the browser screens", False,
     "The IP or host name your browser reaches this PC on for the live view (e.g. its LAN or VPN IP). "
     "Picked up by each browser at its next start."),
    ("VNC_PASSWORD", "links", "Password of the browser screens (optional)", True,
     "Empty: each browser gets its own random password, and the app logs you in. With one here, each screen asks for it. Picked up by each browser at its next start."),
    ("BROWSER_LANG", "links", "Your language", False,
     "The language of the browsers, and the one pages are translated into when you take over. E.g. en-US, fr-FR or de-DE. "
     "An agent keeps the language it started with. Empty: this machine's language (French on an install older than this setting)."),
    ("CLAUDE_MAX_PARALLEL", "launch", "Most runs at the same time", False, "Empty: 3."),
    ("CLAUDE_MAX_MINUTES", "launch", "Longest run (minutes)", False, "Empty: 60."),
    ("ORCHESTRATOR_HARNESS", "orch", "Tool that reads typed requests", False,
     "api: one direct OpenRouter call (the fastest). claude: Claude Code. opencode: opencode. pi: a local model. "
     "Empty: api (pi on a local-only instance)."),
    ("ORCHESTRATOR_MODEL", "orch", "Model that reads typed requests", False,
     "Direct call: an OpenRouter model[@provider][:off|low], or a local one (local-model@local:off); several separated by "
     "commas are tried in order. Claude Code: haiku or sonnet; opencode: openrouter/… or opencode/…; pi: a local model. "
     "Empty: what config.toml says (docs/engines.md); no model is built in."),
    ("LOCAL_MODEL_URL", "local", "Local model server (llama-swap)", False, "E.g. http://localhost:8089. Empty: no local model."),
    ("LOCAL_MODEL", "local", "Default local model", False, "Its name in llama-swap."),
    ("DECISION_LOCAL_URL", "local", "Local decision model (optional)", False, "A local server for a decision model. Empty: Jev (TypeSafe), OpenRouter or your engine (config.toml)."),
    ("UNDERCOVER", "proxy", "When to go undercover", False,
     "Never: only your own internet address. If blocked: undercover when a public page refuses your address. Auto: also when "
     "no account is needed, and to read many pages at the same time (faster). Always: never your address, never your accounts. "
     "An agent or a task can have its own choice."),
    ("PROXY_HOST", "proxy", "Proxy server", False, "Server of your proxy provider, without the port. It must give one address per port, from 10000 to 19999: docs/proxy.md."),
    ("PROXY_USER", "proxy", "Proxy username", True, "From your proxy provider's dashboard."),
    ("PROXY_PASS", "proxy", "Proxy password", True,
     "Same dashboard. Browsers already open on the proxy keep the old one until they restart."),
    ("PROXY_BUDGET_GB", "proxy", "Gigabytes of proxy allowed in a month", False,
     "Your provider bills by the gigabyte. When the limit is reached, tasks go on with your own address, except those set to "
     "Always, which stop. Empty: no limit."),
    ("PROXY_PARAMS", "proxy", "Provider parameters carried in the proxy username", False,
     "Depends on your provider: extra parameters appended to the username. Empty: none."),
    ("RELAY_BLOCK_HOSTS", "proxy", "Hosts never sent through the billed proxy", False,
     "Empty: the default (Chrome's own background traffic: gvt1.com, gstatic.com, update.googleapis.com, the "
     "Google sign-in hosts)."),
    ("BYPASS_APPROVALS", "approvals", "Finish without asking", False,
     "What a new task starts with. Off: it stops before the final click and waits for you. On: it publishes, sends, buys "
     "and deletes what you asked for, without asking. Each task keeps its own choice: change it from the + of the request box, or "
     "in the task. It still stops when it cannot go on alone (login, captcha, 2FA)."),
    ("MCP_FINISH", "mcp", "Let it finish without asking", False,
     "Off: the AI you connected prepares, and you approve the last click in Browsie. On: it may publish, send and buy by itself, on the tasks where you "
     "tell it to."),
    ("MCP_FOLDERS", "mcp", "Folders it may take files from", False,
     "For photos or documents to add to a page. Empty: Downloads, Pictures, Videos and Desktop. Several: separated by commas."),
    ("STEALTH", "stealth", "Stealth mode (human-like automation)", False,
     "1 or empty, off by default. On: human-like gestures and pacing, a screen and core count per profile, the exit IP's "
     "time zone, phone browser emulation in the take-over page, and IP rotation on refused pages. Turn on only where "
     "you are allowed to."),
    ("WORKER_TZ", "stealth", "Time zone of the browsers (stealth)", False,
     "Empty: this PC's time zone. With stealth on, empty follows the exit IP's time zone. Picked up when a browser is created."),
    ("PROXY_TZ", "stealth", "Time zone of the browsers on the proxy (stealth)", False,
     "Empty: this PC's time zone. With stealth on: the zone of the country picked in Undercover (PROXY_PARAMS), Europe/Paris "
     "when none is picked. Picked up when a browser is created."),
    ("ACTION_DAILY_MAX", "stealth", "Most actions one identity takes on a watched site in a day (stealth)", False,
     "Empty: 60. Past that, every action on that site waits 12 to 25 s."),
    ("WATCHED_SITES", "stealth", "Extra sites whose behaviour is read by the site itself (stealth)", False,
     "Empty: x.com, twitter.com, instagram.com, facebook.com, tiktok.com, reddit.com, linkedin.com. Comma separated."),
    ("WORKER_SCREEN", "stealth", "Screen every browser is laid out on (stealth)", False,
     "Empty: 1920x1080 (with stealth on, a screen chosen by the profile's name). E.g. 1920x1080. Picked up when a browser is created."),
    ("SIGNUP", "mail", "Account creation helpers", False,
     "1 or empty, off by default. On: `admin account new` may invent an alias address and store a generated password. "
     "The final “Create account” click stays with a human unless the task finishes without asking."),
    ("MAIL_IMAP_HOST", "mail", "Mailbox server", False, "imap.gmail.com for a Gmail mailbox. Empty: that default."),
    ("MAIL_IMAP_USER", "mail", "Mailbox address", False, "The mailbox the aliases reach, e.g. you@gmail.com."),
    ("MAIL_IMAP_PASSWORD", "mail", "Mailbox app password", True,
     "An app password from your mail provider (e.g. myaccount.google.com/apppasswords), not the account password. "
     "Read only: the harness never sends mail from it."),
    ("MAIL_IMAP_MAILBOX", "mail", "Mailbox folder to read", False, "Empty: INBOX."),
    ("SMS_MAILBOX", "mail", "Mailbox folder holding the forwarded SMS", False,
     "A label/filter the relay's mail is filed under, e.g. sms. Empty: read the inbox and pick the messages whose subject starts with 'SMS from'."),
    ("SMS_RELAY_URL", "mail", "Where the phone posts its SMS", False,
     "The sms relay on this machine, e.g. http://127.0.0.1:8470. Empty: that default."),
    ("MAIL_ALIAS_DOMAIN", "mail", "Domain the aliases are invented on", False,
     "A domain of yours whose e-mail catch-all reaches the mailbox. Empty: no invented address."),
    ("ACCOUNTS_PER_DAY", "mail", "Most accounts created on one site in a day", False, "Empty: 3."),
    ("ALIASES_PER_DAY", "mail", "Most aliases invented on one domain in a day", False, "Empty: 5."),
]
GROUPS = {"ai": "AI models and keys", "phone": "Phone notifications", "links": "Links and access",
          "approvals": "Approvals", "mcp": "Your own AI", "launch": "Runs from the back-office", "local": "Local models (optional)",
          "orch": "One-sentence tasks (optional)", "proxy": "Undercover (optional)", "stealth": "Stealth (optional)",
          "mail": "Account creation (optional)"}
GROUP_HELP = {
    "ai": "At least one model provider drives tasks: Jev (TypeSafe) or the model you name picks the clicks, OpenRouter runs the autopilot and the other models.",
    "phone": "Optional. Get a notification on Telegram or ntfy when a task needs you (login, captcha, final click).",
    "links": "Addresses your phone opens (links in notifications, the live browser view).",
    "approvals": "Who makes the final click: you, or the agent.",
    "mcp": "For an AI you connected to Browsie (MCP), such as Claude Desktop.",
    "launch": "How many runs and how long they may last when started from the back-office.",
    "local": "Optional. A local model server such as llama-swap; nothing leaves the machine.",
    "orch": "The tool that reads a task typed as one sentence (new-task form or Telegram).",
    "proxy": "Pages open from another internet address, in a blank browser without your accounts. Your own address is not blocked, and many pages are read at once.",
    "stealth": "Off by default. Makes sessions look less automated (gestures, pacing, per-profile screen/cores/time zone, phone emulation). Turn on only where you are allowed to.",
    "mail": "Off by default. Helpers to create accounts: a mailbox and an alias domain; nothing is sent automatically and the final click stays with you unless the task finishes without asking.",
}
# The proxy partner of the page « Undercover ». The account, its bill and its use are the person's own. The program asks that the
# commission is said clearly and before the link (dataimpulse.com/terms-of-services, 13.9), and only their own published prices.
GROUP_CTA = {
    "proxy": {"name": "DataImpulse", "label": "Open a DataImpulse account", "host": "gw.dataimpulse.com",
              "url": "https://dataimpulse.com/?aff=018a90aa-687f-45b1-ae8c-bf3431feb22b&utm_source=browsie-app",
              "account": "https://app.dataimpulse.com/",   # someone who has an account already: no affiliate tag
              "note": "Affiliate link: Browsie earns a commission if you sign up with it. Your price is the same.",
              "price": "$5 for the first 5 GB, without a subscription. After that, they sell 50 GB or more at a time, for $50."},
}
KEYS = {k for k, *_ in CATALOG}
SECRET = {k for k, _, _, s, _ in CATALOG if s}
# what compose hands the back-office container at `up` (compose.yaml): a change means recreating it
BACKOFFICE_KEYS = {"PUBLIC_BASE", "DECISION_LOCAL_URL", "PROXY_HOST"}
# never offered on a local-only instance (LAUNCH_ENGINES=local): nothing there may reach OpenRouter
REMOTE_ONLY = {"OPENROUTER_API_KEY", "BROWSIE_PLUS_KEY", "BRAIN_MODELS", "TEXT_MODEL_API_KEY", "TEXT_MODEL", "TEXT_MODEL_BASE_URL",
               "TEXT_MODEL_REASONING"}
WISH = "settings.wish.json"
MAX_LEN = 4000
# a value the runtime would choke on is refused at the save, not found broken at the next launch
_INT = (r"[1-9][0-9]{0,3}", "a whole number, e.g. 3")
_URL = (r"https?://\S+", "an address starting with http:// or https://")
_TZ = (r"[A-Za-z][A-Za-z0-9_+-]*(/[A-Za-z0-9_+-]+){0,2}", "a time zone name, e.g. Europe/Paris or America/New_York")
CHECK = {"BROWSIE_PLUS_KEY": (r"brw_[A-Za-z0-9]{32}", "a code that starts with brw_"), "CLAUDE_MAX_PARALLEL": _INT, "CLAUDE_MAX_MINUTES": _INT,
         "ACCOUNTS_PER_DAY": _INT, "ALIASES_PER_DAY": _INT,
         "MAIL_IMAP_HOST": (r"[A-Za-z0-9.-]+", "a host name, e.g. imap.gmail.com"),
         "TEXT_MODEL_REASONING": (r"none|low|medium|high", "none, low, medium or high"),
         # a host with a dot: Telegram refuses a link to a bare name such as http://box (telegram.link_ok)
         "PUBLIC_BASE": (r"https?://(localhost|[^\s/:]+\.[^\s/:]+)",
                         "the machine's full name, e.g. http://machine.tailnet.ts.net, without port or path"),
         "NEKO_NAT1TO1": (r"[0-9a-fA-F.:]+", "an IP address, e.g. 100.101.102.103"),
         "TELEGRAM_CHAT_ID": (r"-?[0-9]+", "a number (negative for a group)"),
         "TELEGRAM_BOT_TOKEN": (r"[0-9]+:[A-Za-z0-9_-]+", "the 123456:ABC… format given by @BotFather"),
         "ORCHESTRATOR_HARNESS": (r"api|agy|claude|opencode|pi", "api, agy, claude, opencode or pi"),
         "BYPASS_APPROVALS": (r"[01]", "1 for on, 0 for off"),
         "MCP_FINISH": (r"[01]", "1 for on, 0 for off"),
         "STEALTH": (r"[01]", "1 for on, 0 for off"), "SIGNUP": (r"[01]", "1 for on, 0 for off"),
         "ORCHESTRATOR_MODEL": (r"[\w.\-/:@~]+(,[\w.\-/:@~]+)*", "a model identifier, or several separated by commas, without spaces"),
         "NTFY_URL": _URL, "TEXT_MODEL_BASE_URL": _URL, "LOCAL_MODEL_URL": _URL, "DECISION_LOCAL_URL": _URL,
         "UNDERCOVER": (r"never|if-blocked|auto|always", "never, if-blocked, auto or always"),
         "PROXY_BUDGET_GB": (r"[0-9]{1,5}([.][0-9]+)?", "a number of gigabytes, e.g. 5"),
         "PROXY_HOST": (r"[A-Za-z0-9.-]+", "a server name, e.g. proxy.example.com"),
         "BROWSER_LANG": (r"[a-z]{2,3}(-[A-Z]{2})?", "a language, e.g. en-US or fr-FR"),
         "WORKER_TZ": _TZ, "PROXY_TZ": _TZ}


class Invalid(ValueError):
    pass


def keys_for(local_only: bool) -> list[str]:
    return [k for k in (c[0] for c in CATALOG) if not (local_only and k in REMOTE_ONLY)]


def clean(changes: dict) -> dict[str, str | None]:
    """A wish's values, checked: a known key, one line, no NUL; "" or None erases it."""
    out: dict[str, str | None] = {}
    for k, v in (changes or {}).items():
        if k not in KEYS:
            raise Invalid(f"unknown setting: {k}")
        if v is None or str(v).strip() == "":
            out[k] = None
            continue
        v = str(v).strip()
        if "\n" in v or "\r" in v or "\0" in v or len(v) > MAX_LEN:
            raise Invalid(f"{k}: one line only, no special characters")
        if k == "PROXY_HOST":   # copied with its scheme or its port: the relay picks the port, one per browser
            v = re.sub(r":[0-9]+/?$", "", re.sub(r"^[a-z0-9]+://", "", v))
        if k in CHECK and not re.fullmatch(CHECK[k][0], v):
            label = next(c[2] for c in CATALOG if c[0] == k)
            raise Invalid(f"{label}: expected {CHECK[k][1]}")
        out[k] = v
    return out


def _write_private(path: Path, text: str) -> None:
    """Atomic, chmod 600 from the start: a secret never sits in a readable file, even for a moment."""
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    try:
        with os.fdopen(fd, "w") as f:
            f.write(text)
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


# ---- the back-office side: the wish ---------------------------------------------------

def wish_path(data: Path) -> Path:
    return data / WISH


def add_wish(data: Path, changes: dict) -> list[str]:
    """Merge with a wish not applied yet (two saves in a row lose nothing). Returns the keys waiting."""
    changes = clean(changes)
    path = wish_path(data)
    with open(data / f".{WISH}.lock", "w") as lock:   # two saves at once (the API's thread pool) both land
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            pending = json.loads(path.read_text()).get("changes", {})
        except (OSError, ValueError):
            pending = {}
        pending.update(changes)
        _write_private(path, json.dumps({"changes": pending, "at": time.time()}))
    return sorted(pending)


def pending_keys(data: Path) -> list[str]:
    keys = set()
    for path in (wish_path(data), data / f"{WISH}.applying"):
        try:
            keys |= set(json.loads(path.read_text()).get("changes", {}))
        except (OSError, ValueError):
            pass
    return sorted(keys)


# ---- the host side: .env --------------------------------------------------------------

def _real(path: Path) -> Path:
    """A symlinked .env (kept in a secrets folder) is written through, never replaced by a plain file."""
    return path.resolve() if path.is_symlink() else path


_LINE = re.compile(r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=(.*)$")


def read_env(path: Path) -> dict[str, str]:
    out = {}
    try:
        for line in path.read_text().splitlines():
            m = _LINE.match(line)
            if m and not line.lstrip().startswith("#"):
                out[m.group(1)] = m.group(2).strip()
    except OSError:
        pass
    return out


def write_env(path: Path, changes: dict[str, str | None]) -> list[str]:
    """Set or erase keys in .env, keeping its comments and order; a new key goes after its commented example
    (`# KEY=`) if there is one, else at the end. Returns the keys whose value really changed."""
    path = _real(path)
    try:
        lines = path.read_text().splitlines()
    except FileNotFoundError:
        lines = []
    before = read_env(path)
    changed = [k for k, v in changes.items() if before.get(k) != v and not (v is None and k not in before)]
    for k in changed:
        v = changes[k]
        idx = [i for i, l in enumerate(lines) if (m := _LINE.match(l)) and m.group(1) == k and not l.lstrip().startswith("#")]
        if v is None:
            lines = [l for i, l in enumerate(lines) if i not in idx]
            continue
        if idx:
            for i in idx[:-1]:   # a key written twice: the last one won, keep one line
                lines[i] = None
            lines[idx[-1]] = f"{k}={v}"
            lines = [l for l in lines if l is not None]
            continue
        example = next((i for i, l in enumerate(lines) if re.match(rf"^\s*#\s*{k}\s*=", l)), None)
        if example is None:
            lines.append(f"{k}={v}")
        else:
            lines.insert(example + 1, f"{k}={v}")
    if changed:
        path.parent.mkdir(parents=True, exist_ok=True)
        _write_private(path, "\n".join(lines) + "\n")
    return changed


def _bashrc() -> dict[str, str]:
    rc = Path.home() / ".bashrc"
    out = {}
    try:
        for m in re.finditer(r"^\s*export\s+([A-Z_][A-Z0-9_]*)=[\"']?([^\"'\s]*)", rc.read_text(), re.M):
            if m.group(1) in KEYS:
                out[m.group(1)] = m.group(2)
    except OSError:
        pass
    return out


def hint(key: str, value: str) -> str:
    if key not in SECRET:
        return re.sub(r"(://)[^/@\s]+@", r"\1…@", value)   # a URL's user:password never shows
    return f"…{value[-4:]}" if len(value) >= 16 else "set"


def summary(env_file: Path, instance_env: Path | None = None) -> dict:
    """What the page may know: per key, set or not, where from, and a hint (a secret's last 4 characters only).
    A key in instance.env wins over .env (runtime loads it first): shown as such, the page does not offer to change it."""
    env, rc = read_env(env_file), _bashrc()
    inst = read_env(instance_env) if instance_env else {}
    out = {}
    for k in KEYS:
        if inst.get(k):
            out[k] = {"set": True, "from": "instance.env", "hint": hint(k, inst[k])}
        elif env.get(k):
            out[k] = {"set": True, "from": ".env", "hint": hint(k, env[k])}
        elif rc.get(k):   # read too by brain.py and bin/browser-attach: a key from the shell still counts
            out[k] = {"set": True, "from": "~/.bashrc", "hint": hint(k, rc[k])}
        else:
            out[k] = {"set": False, "from": "", "hint": ""}
    return out


def apply_pending(data: Path, env_file: Path) -> list[str]:
    """The reconciler's step: the wish into .env, then the wish file goes. Returns the keys that changed."""
    path, claimed = wish_path(data), data / f"{WISH}.applying"
    if path.exists() and not claimed.exists():
        with open(data / f".{WISH}.lock", "w") as lock:   # claimed under the page's lock: a save landing now waits
            fcntl.flock(lock, fcntl.LOCK_EX)
            os.replace(path, claimed)
    if not claimed.exists():
        return []
    try:
        changes = clean(json.loads(claimed.read_text()).get("changes", {}))
    except ValueError as exc:   # unreadable: kept aside for a look, never retried every pass
        print(f"settings: wish set aside ({exc})", flush=True)
        os.replace(claimed, data / f"{WISH}.failed")
        return []
    changed = write_env(env_file, changes)   # raises on a .env it cannot write: the wish stays claimed, retried
    claimed.unlink(missing_ok=True)
    for k in changed:   # this process acts on them right away (compose up below reads its environment)
        if changes[k] is None:
            os.environ.pop(k, None)
        else:
            os.environ[k] = changes[k]
    return changed
