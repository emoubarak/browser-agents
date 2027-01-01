"""The pages a task read, with their text: written by bin/browser-attach (keep_page), one gzip member per page in
data/pages/<task>.jsonl.gz next to state.db. A resumed autopilot gets back what it read (texts and links seen), and a
read result is checked against the text the autopilot saw (`admin read --cached MIN`) without loading the site again.
"""
import gzip
import json
import time
import zlib
from pathlib import Path

from . import db


def path(tid: int) -> Path:
    return db.db_path().parent / "pages" / f"{tid}.jsonl.gz"


def shown(text: str, cap: int) -> dict:
    """What is given of a kept text, and what is left of it: bin/browser-attach, shown(), says the same of a page just read."""
    return {"text": text[:cap], **({"cut": f"{len(text) - cap} more characters: read it again with --cached 30 --text-chars {len(text)}"}
                                   if len(text) > cap else {})}


def load(tid: int) -> list[dict]:
    """Every page kept for the task, oldest first. A damaged tail (a write cut by a crash) ends the list."""
    p = path(tid)
    if not p.exists():
        return []
    out = []
    try:
        with gzip.open(p, "rt", encoding="utf-8") as f:
            for line in f:
                try:
                    out.append(json.loads(line))
                except ValueError:
                    continue
    except (OSError, EOFError, zlib.error):
        pass
    return out


def recent(tid: int, url: str, minutes: float) -> dict | None:
    """The latest kept read of this URL (asked or landed on) not older than `minutes`, else None."""
    from .autopilot import canon
    want, since = canon(url), time.time() - minutes * 60
    for rec in reversed(load(tid)):
        if rec.get("at", 0) < since:
            break
        if want in (canon(rec.get("url") or ""), canon(rec.get("final_url") or "")):
            return rec
    return None
