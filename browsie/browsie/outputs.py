"""What a task hands back. Two parts, both optional:

- `tasks.result`: a Markdown text (a one-line answer, or a whole report with headings, lists, tables, links). The
  back-office renders it as Markdown; an older plain-text result reads the same.
- `tasks.output`: typed data the back-office draws by kind (JSON, checked here before it is stored):

  value    one answer: {"value": 12.5, "unit": "€", "label": "price of the first book", "url": "..."}
  list     rows of the same shape: {"items": [{"title": "...", "price": 12, "url": "...", "image": "..."}], "columns": [...]}
  record   one item in detail: {"fields": {"title": "...", "year": 2011}, "url": "...", "image": "..."}
  files    images or documents: {"items": [{"url" or "file": "...", "name": "...", "source": "...", "note": "..."}]}
  action   something done online: {"done": "listing published", "url": "...", "ref": "...", "file": "capture.png"}
           `url` of an action = a page that opens by itself with a plain GET (a permalink, a confirmation page), never
           the endpoint a form was POSTed to (it answers 405). Leave it out when there is none: `file` is the proof.
  verdict  a judgement: {"answer": "probable scam", "confidence": "high", "reasons": ["...", "..."]}

  Every kind also takes "sources" (URLs read) and "missing" (what was not done, and why): a partial result says so.
  A file is either a public URL or the name of a file attached to the task (`admin task result N ... --attach PATH`,
  kept in DATA/files/<task>/ and served behind the back-office password).
"""
import json
import math
import os
import re
import shutil
import sys
from pathlib import Path

KINDS = ("value", "list", "record", "files", "action", "verdict")
LABELS = {"value": "value", "list": "list", "record": "record", "files": "files", "action": "action",
          "verdict": "verdict"}
FILE = re.compile(r"^[\w][\w .()+-]{0,120}\.[A-Za-z0-9]{1,8}$")   # an attached file's name: no path, no dot first
MAX_ROWS = 2000
MAX_BYTES = 1_000_000   # the JSON as stored: one task row, read on every refresh of the list


class Invalid(ValueError):
    pass


def _url(v, where):
    if v in (None, ""):
        return None
    if not isinstance(v, str) or not re.fullmatch(r"https?://\S+", v):
        raise Invalid(f"{where}: an http(s) URL is expected, got {v!r}")
    return v


def _file(v, where, attached):
    if v in (None, ""):
        return None
    if not isinstance(v, str) or not FILE.match(v):
        raise Invalid(f"{where}: a file name without a path is expected, got {v!r}")
    if attached is not None and v not in attached:
        raise Invalid(f"{where}: {v!r} is not attached to the task (--attach PATH)")
    return v


def _scalar(v, where):
    if isinstance(v, float) and not math.isfinite(v):
        raise Invalid(f"{where}: a finite number is expected, got {v}")
    if v is None or isinstance(v, (str, int, float, bool)):
        return v
    raise Invalid(f"{where}: a text, a number or a boolean is expected, got {type(v).__name__}")


POSTED = re.compile(r"""(?:\baction=|\bPOST\s+)["']?(https?://[^\s"'<>]+)""", re.I)


def posted_urls(texts) -> set[str]:
    """Addresses a run saw as a form `action=` or a `POST` target: opening one in a browser is a GET that fails."""
    return {m.rstrip(".,;)") for t in texts for m in POSTED.findall(t or "")}


def check(out, attached=None, posted=()) -> dict:
    """The output, normalised, or Invalid with what is wrong. `attached`: names of the task's files (None: unchecked).
    `posted`: addresses known as POST targets; an action's `url` equal to one is dropped (not a page to open)."""
    if not isinstance(out, dict):
        raise Invalid("the output is a JSON object with a \"kind\"")
    kind = out.get("kind")
    if kind not in KINDS:
        raise Invalid(f"\"kind\" must be one of {', '.join(KINDS)}")
    o = {"kind": kind}
    if kind == "value":
        if "value" not in out:
            raise Invalid("value: \"value\" is required")
        o["value"] = _scalar(out["value"], "value")
        for k in ("unit", "label"):
            if out.get(k):
                o[k] = str(out[k])[:200]
        o["url"] = _url(out.get("url"), "url")
    elif kind == "list":
        items = out.get("items")
        if not isinstance(items, list) or not all(isinstance(i, dict) for i in items):
            raise Invalid("list: \"items\" is a list of objects (one per row)")
        if len(items) > MAX_ROWS:
            raise Invalid(f"list: at most {MAX_ROWS} rows")
        rows = []
        for n, i in enumerate(items):
            row = {str(k): _scalar(v, f"items[{n}].{k}") for k, v in i.items()}
            for k in ("url", "image"):
                if k in row:
                    row[k] = _url(row[k], f"items[{n}].{k}")
            rows.append(row)
        cols = out.get("columns")
        if cols is not None and (not isinstance(cols, list) or not all(isinstance(c, str) for c in cols)):
            raise Invalid("list: \"columns\" is a list of field names")
        seen = []   # every field in order of first appearance: no row is cut short
        for r in rows:
            seen += [k for k in r if k not in seen]
        o["columns"] = (cols or []) + [c for c in seen if c not in (cols or []) and c not in ("url", "image")]
        o["items"] = rows
    elif kind == "record":
        f = out.get("fields")
        if not isinstance(f, dict) or not f:
            raise Invalid("record: \"fields\" is an object {name: value}")
        o["fields"] = {str(k): _scalar(v, f"fields.{k}") for k, v in f.items()}
        o["url"] = _url(out.get("url"), "url")
        o["image"] = _url(out.get("image"), "image")
    elif kind == "files":
        items = out.get("items")
        if not isinstance(items, list) or not items:
            raise Invalid("files: \"items\" is a non-empty list of {url or file, name, source, note}")
        o["items"] = []
        for n, i in enumerate(items):
            if not isinstance(i, dict):
                raise Invalid(f"files: items[{n}] is an object")
            url, f = _url(i.get("url"), f"items[{n}].url"), _file(i.get("file"), f"items[{n}].file", attached)
            if bool(url) == bool(f):
                raise Invalid(f"files: items[{n}] needs exactly one of \"url\" and \"file\"")
            it = {"url": url} if url else {"file": f}
            it["source"] = _url(i.get("source"), f"items[{n}].source")
            for k in ("name", "note"):
                if i.get(k):
                    it[k] = str(i[k])[:300]
            o["items"].append(it)
    elif kind == "action":
        if not out.get("done"):
            raise Invalid("action: \"done\" says what was done (\"listing published\")")
        o["done"] = str(out["done"])[:300]
        o["url"] = _url(out.get("url"), "url")
        if o["url"] and o["url"].rstrip("/") in {u.rstrip("/") for u in posted}:
            o["url"] = None
        o["file"] = _file(out.get("file"), "file", attached)
        if out.get("ref"):
            o["ref"] = str(out["ref"])[:200]
    elif kind == "verdict":
        if not out.get("answer"):
            raise Invalid("verdict: \"answer\" is required")
        o["answer"] = str(out["answer"])[:300]
        if out.get("confidence"):
            o["confidence"] = str(out["confidence"])[:40]
        r = out.get("reasons") or []
        if not isinstance(r, list):
            raise Invalid("verdict: \"reasons\" is a list of texts")
        o["reasons"] = [str(x)[:500] for x in r]
    src = out.get("sources") or []
    if not isinstance(src, list):
        raise Invalid("\"sources\" is a list of URLs")
    o["sources"] = [_url(u, f"sources[{n}]") for n, u in enumerate(src)]
    if out.get("missing"):
        gaps = out["missing"]   # one sentence, or a list of them (never shown as Python writes a list)
        o["missing"] = ("; ".join(str(g) for g in gaps) if isinstance(gaps, list) else str(gaps))[:1000]
    keep = {"value", "items", "columns"}   # an empty list is an answer (nothing found), not a missing field
    o = {k: v for k, v in o.items() if v not in (None, [], "") or k in keep}
    if len(json.dumps(o, ensure_ascii=False).encode()) > MAX_BYTES:
        raise Invalid(f"the output is over {MAX_BYTES // 1000} kB: keep the rows that answer the task")
    return o


def files_dir(data: Path, tid: int) -> Path:
    return data / "files" / str(tid)


def stored_name(p: Path) -> str:
    name = re.sub(r"[^\w .()+-]", "_", p.name).lstrip(".") or "file"
    if not FILE.match(name):
        raise Invalid(f"unsupported file name: {p.name}")
    return name


def plan_attach(paths) -> dict[str, Path]:
    """{stored name: local path}, checked before anything is copied (two files may not share a name)."""
    plan = {}
    for p in map(Path, paths):
        if not p.is_file():
            raise Invalid(f"no such file: {p}")
        name = stored_name(p)
        if name in plan:
            raise Invalid(f"two files would be stored as {name!r}: rename one")
        plan[name] = p
    return plan


def attach(data: Path, tid: int, plan: dict[str, Path]) -> list[str]:
    """Copy the planned files next to the task (DATA/files/<id>/); returns their stored names."""
    d = files_dir(data, tid)
    for name, p in plan.items():
        d.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(p, d / name)
    return list(plan)


_logged = set()   # one line in the journal per unreadable file, not one per refresh of the task list (#24)


def _journal(path: Path, why: str) -> None:
    key = str(path)
    if key not in _logged:
        _logged.add(key)
        print(f"[files] {key}: {why}", file=sys.stderr)


def _readable(p: Path) -> tuple[bool, str | None]:
    """(can read it, what to say if not). Ticket #24: a hard link made outside keeps the SELinux label of its
    source (user_home_t): the name and the size show, the read itself is refused. A folder sitting in the task's
    files is not an attachment at all: nothing to say, the list simply leaves it out."""
    try:
        if p.is_dir():
            return False, None
        if not p.is_file() or not os.access(p, os.R_OK):
            return False, "this container cannot read it"
        return True, None
    except OSError as exc:
        return False, str(exc)


def attached(data: Path, tid: int, blocked: list[str] | None = None) -> set[str]:
    """The names of the task's files this container can read (DATA/files/<id>/). With `blocked`, the entries it
    cannot read go in that list instead of taking the whole task list down (#24): one unreadable file used to
    make /api/tasks answer 500 and the page show nothing at all."""
    d = files_dir(data, tid)
    names = set()
    if not d.is_dir():                 # most tasks have no files folder: nothing to say
        return names
    try:
        entries = list(d.iterdir())
    except OSError as exc:          # the folder itself cannot be read: the task shows no file, the journal says why
        _journal(d, str(exc))
        return names
    for f in entries:
        ok, why = _readable(f)
        if ok:
            names.add(f.name)
        elif why:
            _journal(f, why)
            if blocked is not None:
                blocked.append(f.name)
    return names
