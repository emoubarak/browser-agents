"""Native controls on the take-over page (issue #84): what opens outside the page, and the choices of its sheet.

A <select>, the picker of a date, a time or a color, a datalist's suggestions and a file chooser are drawn by Chrome in widgets
of their own, which the phone's screenshots never contain (measured 2026-11-21 on Taobao's mobile login: a touch on the
« +86 ⇕ » selector reached a native <select> of 169 options, `document.activeElement` was that select, and the page showed
nothing). So the take-over page asks the tab what is under a touch before it sends it (controls.js, in an isolated world made with
Page.createIsolatedWorld: no Runtime.enable); for such a control no touch is sent, the native widget never opens, and the
phone shows a sheet of its own (remote.html) whose choice is applied back through the native setter and the events `input`
and `change` (React and Vue see it) and read again.

Not intercepted: a <select multiple> or with a size (the page draws it inline, a touch works), a control of a frame of another site
(not reachable from here). A file chooser is blocked, not offered: the worker's files are not the phone's.

The same script also maps the text fields on screen and says which one has the focus (fields(), field(): box, kind, autocomplete,
inputmode, the page's own Enter label): the take-over page opens the phone's keyboard in the touch itself and gives its relay the field's
kind (2026-11-21). It carries the hash of its own source (VERSION): the world of a given name is shared by every connection, so the script
an older service left in a tab is replaced.

This module: the script, and the translation of a sheet's labels (the page is translated, its options are not: they never are in the
tab, see translate.js). The labels go through the same model, batches and cache as the page's text.
"""
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import translate

WORLD = "jevctl"      # the isolated world's name (controls.js runs there)
LABELS_MAX = 400      # options translated per request (the page sends them by groups)

_SCRIPT: str | None = None
_SOURCE = (Path(__file__).parent / "controls.js").read_text()
VERSION = hashlib.sha1(_SOURCE.encode()).hexdigest()[:10]   # the script in a tab is this one, not one an older service left there


def script() -> str:
    global _SCRIPT
    if _SCRIPT is None:
        _SCRIPT = _SOURCE.replace("__JEVCTL_VERSION__", VERSION)
    return _SCRIPT


def call(expression: str) -> str:
    """The expression that runs one jevCtl function and gives its result as JSON text, or None when the script is not in the world yet
    (or an older version of it is: the caller then puts this one in)."""
    return f"self.jevCtl && jevCtl.v === {json.dumps(VERSION)} ? JSON.stringify(jevCtl.{expression}) : null"


def translate_labels(texts: list[str], lang: str, key: str, asker=translate.ask, cancelled=lambda: False) -> tuple[dict[str, str], dict]:
    """The French of a sheet's option labels → ({label: French}, stats). Asked of the model in parallel batches like a page's text;
    labels with a digit (« +33 法国 ») are never kept on disk (translate.Cache.label), so a long list is asked again each time."""
    uniq = [t for t in dict.fromkeys(texts) if t.strip()][:LABELS_MAX]
    cache = translate.cache()
    out = {t: cache.get(t) for t in uniq if cache.get(t)}
    stats = {"texts": 0, "calls": 0, "ms": 0, "cost": 0.0, "error": ""}
    todo = [t for t in uniq if t not in out]
    if todo and key:
        source = translate.language_fr(lang) if lang not in ("unknown", "other") else "a language other than French or English"
        stats["texts"] = len(todo)
        with ThreadPoolExecutor(translate.PARALLEL) as pool:
            for done, failed, meta in pool.map(lambda part: translate.batch(part, source, key, asker, cancelled), translate.chunks(todo)):
                out.update(done)
                cache.put(done)
                stats["calls"] += meta["calls"]
                stats["ms"] += meta["ms"]
                stats["cost"] += meta["cost"]
                stats["error"] = meta["error"] if failed else stats["error"]
    return out, stats
