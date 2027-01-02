"""Back-office. Shows tasks and profiles, and manages PROFILES (create / start / stop / delete).
One interface (`/`).

What it can do, and what it cannot:
- it writes only the desired state of profiles into the DB; the reconciler (on the host) makes containers match.
  It has no access to the container engine and never starts a task or Claude itself.
- tasks are shown here and can be ADDED here; "Lancer avec Claude" only records the wish (`launch`), and the host's
  launcher (launcher.py, in the reconciler daemon) runs `claude -p` on the task (docs/policy.md, rule 2).
- every route needs the back-office password (HTTP Basic, BACKOFFICE_PASSWORD), unless BACKOFFICE_AUTH=off (an
  instance reached only over a private network such as a tailnet); mutations always need the
  `X-Requested-With: browsie` header, so another website cannot make your browser call them.
"""
import asyncio
import base64
import binascii
import hashlib
import hmac
import html
import json
import os
import re
import secrets
import time
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response, StreamingResponse
from starlette.background import BackgroundTask
from starlette.middleware.gzip import GZipMiddleware
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from pydantic import BaseModel, Field

from . import connected, db, egress, given, human, outputs, passwords, remote, schedule, service, signin
from .runtime import WORKSPACES

basic = HTTPBasic(realm="browsie", auto_error=False)


def auth_off() -> bool:
    """BACKOFFICE_AUTH=off: no password at all (the instance is reachable only over a private network, e.g. a tailnet
    where every device is yours). The CSRF header below still applies."""
    return os.environ.get("BACKOFFICE_AUTH", "").strip().lower() in ("off", "none", "0", "false", "no")


def auth(request: Request, creds: HTTPBasicCredentials | None = Depends(basic)):
    if not auth_off():
        expected = os.environ.get("BACKOFFICE_PASSWORD", "")
        if not expected:
            raise HTTPException(503, "BACKOFFICE_PASSWORD is not set")
        if creds is None or not secrets.compare_digest(creds.password.encode(), expected.encode()):
            raise HTTPException(401, "bad credentials", headers={"WWW-Authenticate": 'Basic realm="browsie"'})
    if request.method not in ("GET", "HEAD") and request.headers.get("x-requested-with") != "browsie":
        raise HTTPException(403, "missing X-Requested-With header")


app = FastAPI(title="browsie", docs_url=None, redoc_url=None, openapi_url=None, dependencies=[Depends(auth)])

REMEMBER_DAYS = 180


def remember_cookie() -> tuple[str, str]:
    """(name, value) of the « device remembered » cookie. The name carries the port: browsers share cookies between the
    ports of one host, and each instance (browsie, my-project...) has its own password. The value is an HMAC of
    the password: changing BACKOFFICE_PASSWORD signs every device out."""
    pw = "" if auth_off() else os.environ.get("BACKOFFICE_PASSWORD", "")
    name = f"browsie_remember_{os.environ.get('BACKOFFICE_PORT', '8090')}"
    return name, hmac.new(pw.encode(), b"browsie-remember-v1", hashlib.sha256).hexdigest() if pw else ""


def _remember(request: Request, response) -> None:
    name, value = remember_cookie()
    response.set_cookie(name, value, max_age=REMEMBER_DAYS * 86400, path="/", httponly=True, samesite="lax",
                        secure=request.headers.get("x-forwarded-proto", request.url.scheme) == "https")


@app.middleware("http")
async def remember_device(request: Request, call_next):
    """Chrome keeps Basic credentials in memory only: when Android closes the installed app on the phone, the next opening
    asks for the password again. After one good sign-in, a cookie (HttpOnly, 180 days) stands in for it. Writes still need
    the X-Requested-With header (CSRF), checked by `auth` as before."""
    name, value = remember_cookie()
    if request.url.path.startswith("/signin/"):   # the link `admin start` printed (signin.py); a used one: the app asks the password
        response = RedirectResponse("/", 303, headers={"Referrer-Policy": "no-referrer", "Cache-Control": "no-store"})
        if value and request.method == "GET" and signin.take(DATA, request.url.path.removeprefix("/signin/")):
            _remember(request, response)
        return response
    has = bool(value) and secrets.compare_digest(request.cookies.get(name, ""), value)
    sent = "authorization" in request.headers
    if has and not sent:
        token = base64.b64encode(f"jev:{os.environ['BACKOFFICE_PASSWORD']}".encode()).decode()
        request.scope["headers"] = [*request.scope["headers"], (b"authorization", f"Basic {token}".encode())]
    response = await call_next(request)
    if value and sent and not has and response.status_code < 400:
        _remember(request, response)
    return response

# /api/tasks is ~260 KB of JSON, read again on every change: ~4x smaller (60 KB) over the tailnet (phone). Starlette leaves
# text/event-stream (/api/stream) and images alone.
app.add_middleware(GZipMiddleware, minimum_size=1024, compresslevel=5)


def con():
    return db.connect()


def refused(fn, *a, **kw):
    c = con()
    try:
        return fn(c, *a, **kw)
    except service.Refused as exc:
        raise HTTPException(422, str(exc))
    finally:
        c.close()


# ---- tasks ------------------------------------------------------------------------

# `cd <host folder> && claude --resume <id>`: host paths, written on the host (this container sees neither ~/.claude nor them)
RESUME = re.compile(r"(?:cd \S+ && )?(?:claude --resume|agy --conversation) [0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")


_LAUNCH_ERR_RX = re.compile(r"\berror\s*\(code\s+\d+\)|\brun failed\b|\bstopped after\b|\bfailed\b|\busage limit\b", re.I)


def _is_launch_error_event(msg: str) -> bool:
    first = (msg or "").strip().splitlines()[0] if (msg or "").strip() else ""
    if re.match(r"^(?:Requested from|Started on|Follow-up retried)", first, re.I):
        return False
    return bool(_LAUNCH_ERR_RX.search(msg or ""))


def _launch_error_text(msg: str) -> str:
    """Extract a clean human-readable failure reason from a `launch` event message."""
    raw = (msg or "").strip()
    if not raw:
        return ""
    lines = [ln.strip() for ln in raw.splitlines() if ln.strip()]
    if len(lines) > 1:
        detail = " · ".join(lines[1:3])
        return detail[:280]
    first = re.sub(r"\s*·\s*resume in the terminal:.*$", "", lines[0]).strip()
    return first[:240]


def _step_preview(kind: str, msg: str) -> str:
    """Concise 1-line human preview of a task step for Inbox / live status bars."""
    raw = (msg or "").strip()
    if not raw:
        return ""
    if kind == "read":
        v = jev_event(raw)
        pages = v.get("pages") if isinstance(v.get("pages"), list) else []
        if pages:
            hosts = []
            for p in pages:
                u = (p.get("url") or "") if isinstance(p, dict) else ""
                m = re.match(r"https?://(?:www\.)?([^/]+)", u)
                if m and m.group(1) not in hosts:
                    hosts.append(m.group(1))
            n = len(pages)
            host_txt = f" on {', '.join(hosts[:2])}" if hosts else ""
            return f"Read {n} {'page' if n == 1 else 'pages'}{host_txt}"
        return "Read page"
    if kind == "jev":
        v = jev_event(raw)
        g = (v.get("goal") or v.get("url") or "").strip()
        return (f"Browser step: {g}" if g else "Browser step")[:160]
    if kind == "run":
        v = jev_event(raw)
        r = (v.get("reason") or v.get("status") or "").strip()
        return (f"Autopilot: {r}" if r else "Autopilot step")[:160]
    if kind == "note":
        if raw.startswith("Terminal:"):
            return "Ran command in task terminal"
        if raw.startswith("Internet exit"):
            return raw.split("\n", 1)[0][:140]
        return raw.split("\n", 1)[0][:160]
    if kind == "launch":
        first = re.sub(r"\s*·\s*resume in the terminal:.*$", "", raw.splitlines()[0]).strip()
        return first[:160]
    return ""


def _enrich_tasks(c, rows) -> list[dict]:
    idents = {i["name"]: i for i in c.execute("select * from identities")}
    out = []
    now = time.time()
    ais = connected.all_here(c, now)
    for t in rows:
        t = dict(t)
        kind, n = t.pop("output_kind", None), t.pop("output_n", None)
        t["output"] = {"kind": kind, "n": n} if kind else None
        unreadable = []
        t["given"] = given.of(t)   # shown under the person's words; `files` is what the task brought back
        t["files"] = sorted(outputs.attached(DATA, t["id"], unreadable) - {g["name"] for g in t["given"]})
        t["files_unreadable"] = sorted(unreadable)
        i = idents.get(t["identity"] if t["shared"] else t["worker"])
        live = bool(i) and t["status"] in service.ACTIVE and i["observed"] == "running"
        t["vnc_url"] = service.novnc_url(i["novnc_port"]) if live else None
        t["needs_human"] = t["status"] in db.NEEDS_HUMAN
        t["terminal"] = t["status"] not in db.DONE and human.terminal_drives(c, t)   # no AI is promised on it: the page's words say so
        t["human"] = remote.actions(t) if t["status"] in db.NEEDS_HUMAN or t["status"] == "a_verifier" else None
        t["result"] = passwords.hide(t["result"], t["goal"])
        t["goal"], t["followup"] = passwords.hide(t["goal"]), passwords.hide(t["followup"])
        for k in ("seal", "retype"):   # the host's own; `human.sign` is what the page shows
            t.pop(k, None)
        t["takeover_url"] = remote.link_of(t)   # whatever its browser does: the page starts one that is off
        t["watch_url"] = remote.watch_link(t) if live else None
        t["model_calls"] = 0
        t["last_shot"] = None
        t["session"] = None
        t["connected"] = None
        if who := connected.name_of(t["created_by"]):   # the person's own AI (MCP): `drives` while no AI of Browsie was asked on it
            t["connected"] = {"name": who, "drives": connected.drives(t), "here": str(t["id"]) in ais}
            if t["connected"]["drives"] and t["status"] in db.DONE:
                t["followup"] = ""   # words it never came back for
        t["can_resume"] = db.can_resume(t, now)
        wait_at = db.waiting_until(t, now)
        t["launch_waiting_until"] = db.waiting_text(wait_at) if wait_at else None
        t["launch_error"] = ""
        t["last_step"] = None
        t["pages_home"] = t["pages_proxy"] = 0   # pages opened with the account's browser, and undercover
        t["duration_s"] = round(max(0.0, (t["updated_at"] if t["status"] in db.DONE else now) - t["created_at"]))
        t["cost_usd"] = 0.0
        out.append(t)
    by_id = {t["id"]: t for t in out}
    if by_id:
        marks = ",".join("?" * len(by_id))
        for e in c.execute(f"select task_id, ts, kind, message from events where kind in ('jev','read','run','launch','note','status') "
                           f"and task_id in ({marks}) order by id", list(by_id)):
            t = by_id[e["task_id"]]
            if e["kind"] in ("jev", "read"):
                v = jev_event(e["message"])
                if e["kind"] == "jev":
                    t["model_calls"] += v.get("calls", 0)
                if v.get("side") in ("home", "proxy"):
                    t[f"pages_{v['side']}"] += len(v["pages"]) if isinstance(v.get("pages"), list) else 1
                if isinstance(v.get("shot"), str) and SHOT.match(v["shot"]):
                    t["last_shot"] = v["shot"]
                txt = _step_preview(e["kind"], e["message"])
                if txt:
                    t["last_step"] = {"kind": e["kind"], "text": txt, "ts": e["ts"]}
            elif e["kind"] == "status":
                if e["message"].split(" ", 1)[0] in db.DONE and t["status"] in db.DONE:
                    t["duration_s"] = round(max(0.0, e["ts"] - t["created_at"]))
            else:
                t["cost_usd"] = round(t["cost_usd"] + event_cost(e["kind"], e["message"]), 4)
                if e["kind"] == "launch" and t["launch"] == "erreur":
                    if _is_launch_error_event(e["message"]) or not t["launch_error"]:
                        t["launch_error"] = _launch_error_text(e["message"])
                txt = _step_preview(e["kind"], e["message"])
                if txt:
                    t["last_step"] = {"kind": e["kind"], "text": txt, "ts": e["ts"]}
        for t in out:   # a conversation that began with a sign-in is named after what was asked next
            if human.just_sign_in(t["goal"]):
                e = c.execute("select message from events where task_id=? and kind='consigne' order by id limit 1", (t["id"],)).fetchone()
                if e:
                    t["title"] = passwords.hide(e["message"].split("): ", 1)[-1])
        for r in c.execute(f"select task_id, count(*) n from events where kind='result' and message not like '(proposé par le pilote)%' "
                           f"and message not like '(proposed by the pilot)%' and task_id in ({marks}) group by task_id", list(by_id)):
            by_id[r["task_id"]]["results_n"] = r["n"]
        for e in c.execute(f"select task_id, message from events where kind in ('launch','session') and task_id in ({marks}) "
                           "and (message like '%claude --resume %' or message like '%agy --conversation %') order by id", list(by_id)):
            m = RESUME.search(e["message"])
            if m:
                by_id[e["task_id"]]["session"] = m.group(0)
    return out


_TASK_COLS = (
    "select *, iif(json_valid(output), json_extract(output, '$.kind'), null) as output_kind, "
    "iif(json_valid(output), json_array_length(output, '$.items'), null) as output_n from tasks "
)


@app.get("/api/tasks")
def tasks(
    limit: int = 100,
    identity: str = "",
    status: str = "",
    quiet: str = "",
    q: str = "",
    before_id: int | None = None,
    client: str | None = None,
    recent: bool = False,   # the last one touched first, as the list on the left shows them
):
    c = con()
    try:
        lim = max(1, min(limit, 500))
        filtered = any((identity, status, quiet != "", q, before_id is not None, client is not None, recent))
        if not filtered:
            sql = (_TASK_COLS +
                   "where id in (select id from tasks order by id desc limit ?) "
                   f"or status not in ({','.join(repr(s) for s in db.DONE)}) order by id desc")
            rows = c.execute(sql, (lim,)).fetchall()
        else:
            where, params = [], []
            if identity:
                where.append("identity = ?")
                params.append(service.now_called(c, identity.strip().lower()))
            if client is not None:   # every browser of that label
                mine = [r["name"] for r in c.execute("select * from identities where parent is null") if service.client_of(r).lower() == client.strip().lower()]
                where.append(f"identity in ({','.join('?' * len(mine))})")
                params.extend(mine)
            if status:
                st = status.strip().lower()
                if st == "active":
                    where.append(f"(status in ({','.join('?' * len(db.ACTIVE))}) or launch in ('demandee', 'en_cours') or followup != '')")
                    params.extend(db.ACTIVE)
                elif st == "needs":
                    need_set = (*db.NEEDS_HUMAN, "a_verifier")
                    where.append(f"status in ({','.join('?' * len(need_set))})")
                    params.extend(need_set)
                elif st == "done":
                    where.append(f"status in ({','.join('?' * len(db.DONE))})")
                    params.extend(db.DONE)
                elif st == "failed":
                    where.append("(status in ('echec', 'bloque') or (launch = 'erreur' and status not in ('termine', 'annulee')))")
                else:
                    where.append("status = ?")
                    params.append(st)
            if quiet != "":
                qnorm = quiet.strip().lower()
                if qnorm in ("0", "false"):
                    where.append("quiet = 0")
                elif qnorm in ("1", "true"):
                    where.append("quiet = 1")
                else:
                    raise HTTPException(422, f"invalid quiet filter: {quiet!r} (use 0 or 1)")
            if q and q.strip():
                esc_q = q.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
                like = f"%{esc_q}%"
                where.append("(goal like ? escape '\\' or detail like ? escape '\\' or result like ? escape '\\' or identity like ? escape '\\')")
                params.extend([like, like, like, like])
            if before_id is not None:
                if recent:
                    where.append("(updated_at, id) < (select updated_at, id from tasks where id=?)")
                else:
                    where.append("id < ?")
                params.append(int(before_id))
            clause = ("where " + " and ".join(where) + " ") if where else ""
            rows = c.execute(_TASK_COLS + clause + ("order by updated_at desc, id desc limit ?" if recent else "order by id desc limit ?"), (*params, lim)).fetchall()
        return _enrich_tasks(c, rows)
    finally:
        c.close()


@app.get("/api/tasks/{task_id}")
def get_task(task_id: int):
    c = con()
    try:
        rows = c.execute(_TASK_COLS + "where id = ?", (task_id,)).fetchall()
        if not rows:
            raise HTTPException(404, "unknown task")
        return _enrich_tasks(c, rows)[0]
    finally:
        c.close()


# ---- live updates: the page is told as soon as what it shows changes in the DB -------------------------

def marks(c) -> dict[str, str]:
    """A fingerprint of what the pages draw, per kind. Only what they show: the reconciler commits every pass
    (heartbeat, same `observed` written again), and that must not wake every open page."""
    def h(rows) -> str:
        return hashlib.blake2b(repr([tuple(r) for r in rows]).encode(), digest_size=8).hexdigest()
    return {
        "profiles": h(c.execute("select name, desired, observed, message, rename_to, notes, sites, accounts, watch, parent, avatar_at, tags, appearance "
                                "from identities order by name")),
        "tasks": h(c.execute("select (select count(*) from tasks), (select max(updated_at) from tasks), "
                             "(select max(launch_at) from tasks), (select count(*) from tasks where followup != ''), "
                             "(select max(id) from events)")),
        "schedules": h(c.execute("select id, enabled, next_run, last_run, message, cron, run_at, goal, engine from schedules")),
        "meta": h(c.execute("select key, value from meta where key in ('config', 'decision_default', 'engines', 'harnesses') order by key")),
    }


STREAM_EVERY = 0.5   # s between two looks at the DB (one small read): the page knows within half a second
STREAM_PING = 15     # s: a comment line, so a proxy never closes a quiet stream


@app.get("/api/stream")
async def stream(request: Request):
    """Server-sent events: `profiles` or `tasks` when that part changed; the page then reads it again."""
    def read():
        c = db.connect(readonly=True)
        try:
            return marks(c)
        finally:
            c.close()

    async def gen():
        last, quiet = None, 0.0
        yield "retry: 2000\n\n"
        while not await request.is_disconnected():
            try:
                now = await asyncio.to_thread(read)
            except Exception:   # a busy or missing DB: the next look will do
                now = last
            changed = [k for k in (now or {}) if last is not None and now[k] != last.get(k)]
            last = now
            for k in changed:
                yield f"event: {k}\ndata: {now[k]}\n\n"
            quiet = 0.0 if changed else quiet + STREAM_EVERY
            if quiet >= STREAM_PING:
                quiet = 0.0
                yield ": ping\n\n"
            await asyncio.sleep(STREAM_EVERY)

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


# what a run cost, as its events say it: a `run` JSON end (`cost_usd`), a Claude run's end written by the launcher
# (« … coût 0.12 $ » or « … cost $0.12 »), an image generated (« Image générée : x (model, 0.067 $, 16 s) » or
# « Image generated: x (model, $0.067, 16 s) »). Events written before the English UI stay French: both are read.
COST = re.compile(r"(?:(?:coût|cost)\s+|\(|,\s+)(?:\$\s*(\d+(?:[.,]\d+)?)|(\d+(?:[.,]\d+)?)\s*\$)")
IMAGE_NOTE = ("Image générée", "Image generated")


def event_cost(kind: str, message: str) -> float:
    if kind == "run":
        v = jev_event(message).get("cost_usd")
        return float(v) if isinstance(v, (int, float)) else 0.0
    if kind == "launch" or (kind == "note" and message.startswith(IMAGE_NOTE)):
        m = COST.search(message.split("\n", 1)[0])
        return float((m.group(1) or m.group(2)).replace(",", ".")) if m else 0.0
    return 0.0


def jev_event(message: str) -> dict:
    """jev events are JSON since the timeline; older ones were one text line."""
    try:
        v = json.loads(message)
        return v if isinstance(v, dict) else {}
    except ValueError:
        return {}


DATA = db.db_path().parent
SHOT = re.compile(r"^\d{10,16}\.jpg$")


@app.get("/api/shots/{task_id}/{name}")
def shot(task_id: int, name: str):
    """A screenshot taken at the end of a jev step. May show a logged-in page: behind the password like the rest."""
    path = DATA / "shots" / str(task_id) / name
    if not SHOT.match(name) or not path.is_file():
        raise HTTPException(404, "screenshot not found")
    return FileResponse(path, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=86400"})


@app.get("/api/tasks/{task_id}/output")
def task_output(task_id: int):
    """The typed data a task handed back (outputs.py), checked when it was stored; null when it has none."""
    c = con()
    try:
        r = c.execute("select output from tasks where id=?", (task_id,)).fetchone()
    finally:
        c.close()
    if not r:
        raise HTTPException(404, "unknown task")
    return json.loads(r["output"]) if r["output"] else None


@app.post("/api/uploads", status_code=201)
async def upload(request: Request, name: str):
    """One file, as it is (the body), before the request or the instruction it goes with: answers the id to send with it. Written as it
    comes, never held in memory. Nothing else happens here: a file nobody sends is removed after three days (given.sweep)."""
    try:
        uid, path = given.new_place(DATA, name)
    except given.Bad as exc:
        raise HTTPException(422, str(exc))
    part, size = path.with_name(".part"), 0
    try:
        with open(part, "xb") as f:
            async for chunk in request.stream():
                size += len(chunk)
                if size > given.MAX_BYTES:
                    raise HTTPException(413, f"{path.name} is too large: {given.MAX_BYTES // 1_000_000} MB at most")
                if size // 16_000_000 != (size - len(chunk)) // 16_000_000:
                    given.room(part.parent)
                f.write(chunk)
        if not size:
            raise HTTPException(422, f"{path.name} is empty")
        part.replace(path)
    except given.Bad as exc:
        given.drop(DATA, uid)
        raise HTTPException(507, str(exc))
    except BaseException:   # the person left in the middle too
        given.drop(DATA, uid)
        raise
    return {"id": uid, "name": path.name, "size": size}


@app.delete("/api/uploads/{uid}")
def drop_upload(uid: str):
    """Taken off the message before it was sent."""
    given.drop(DATA, uid)
    return {"id": uid}


@app.get("/api/files/{task_id}/{name}")
def task_file(task_id: int, name: str):
    """A file attached to a task's result (`admin task result N ... --attach`): a capture, a download."""
    path = outputs.files_dir(DATA, task_id) / name
    if not outputs.FILE.match(name) or not path.is_file():
        raise HTTPException(404, "file not found")
    # never rendered as a page of this origin (an attached .html or .svg would run behind the password)
    inline = path.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp", ".gif", ".avif")   # a PDF downloads: the sandbox blocks the viewer
    return FileResponse(path, filename=None if inline else name,
                        headers={"Cache-Control": "private, max-age=86400", "X-Content-Type-Options": "nosniff",
                                 "Content-Security-Policy": "sandbox"})


@app.get("/api/cooldowns")
def cooldowns():
    """Sites paused after a refusal, for every instance on this machine (the shared DB, mounted at /shared)."""
    c = db.shared(readonly=True)
    try:
        return [dict(r) for r in c.execute("select domain, until, reason from cooldowns where until > ? order by until",
                                           (time.time(),))]
    finally:
        c.close()


@app.get("/api/health")
def health():
    """Facts the reconciler writes for us (heartbeat, public IP, doctor) plus what the DB says about workers."""
    c = con()
    try:
        meta = db.get_meta(c)
        errors = [dict(r) for r in c.execute("select name, message from identities where observed='error'")]
        running = c.execute("select count(*) from identities where observed='running'").fetchone()[0]
        copies = c.execute("select count(*) from identities where observed='running' and parent != ''").fetchone()[0]
        total, quiet = c.execute("select count(*), coalesce(sum(quiet), 0) from tasks").fetchone()
        undercover = {"choice": egress.app_wish(c), "proxy": egress.proxy_configured(),   # what a new task gets when nobody chose
                      "provider": egress.provider_state(DATA)}
        pending = db.pending_wishes(c)   # wishes the host has not acted on for a minute: shown when the PC is silent
    finally:
        c.close()
    beat = (meta.get("reconciler_beat") or {}).get("value")
    return {"now": time.time(), "page": VERSION, "undercover": undercover, "reconciler_beat": beat, "public_ip": (meta.get("public_ip") or {}).get("value"),
            "doctor": meta.get("doctor"), "workers_running": running, "workers_copies": copies, "tasks_total": total, "tasks_quiet": quiet, "workers_error": errors, "pending": pending,
            "bypass": str((((meta.get("settings") or {}).get("value") or {}).get("BYPASS_APPROVALS") or {}).get("hint") or "").lower()
                      in ("1", "true", "on", "yes")}


DOCS = Path(os.environ.get("BROWSIE_DOCS") or Path(__file__).resolve().parents[2] / "docs" / "index.html")


@app.get("/docs")
def docs_address():
    return RedirectResponse("docs/")   # its pictures and fonts are written relative to docs/


@app.get("/docs/", response_class=HTMLResponse)
def docs():
    if not DOCS.is_file():
        raise HTTPException(404, "documentation missing from this container (docs/index.html)")
    hub = html.escape((os.environ.get("HUB_ORIGIN") or "").strip(), quote=True)   # as on the app's own page
    return DOCS.read_text().replace("{{HUB_ORIGIN}}", hub)


DOCS_ASSETS = {".png": "image/png", ".jpg": "image/jpeg", ".webp": "image/webp", ".woff2": "font/woff2"}


@app.get("/docs/assets/{path:path}")
def docs_asset(path: str):
    root = (DOCS.parent / "assets").resolve()
    try:
        f = (root / path).resolve()
        ok = f.is_relative_to(root) and f.is_file() and f.suffix in DOCS_ASSETS
    except (ValueError, OSError):   # a null byte, a name too long
        ok = False
    if not ok:
        raise HTTPException(404, "file not found")
    return FileResponse(f, media_type=DOCS_ASSETS[f.suffix], headers={"Cache-Control": "private, max-age=3600"})


@app.get("/api/tasks/{task_id}/events")
def events(task_id: int):
    c = con()
    try:
        goal = (c.execute("select goal from tasks where id=?", (task_id,)).fetchone() or [""])[0]
        return [{**dict(r), "message": passwords.hide(r["message"], goal) if r["message"][:1] != "{" else r["message"]}
                for r in c.execute("select id, ts, kind, message from events where task_id=? order by id", (task_id,))]
    finally:
        c.close()


class NewTask(BaseModel):
    identity: str
    goal: str
    sites: list[str] = []
    shared: bool = False
    launch: str = ""       # also ask the host to run Claude Code on it right away, with this engine (launcher.ENGINES)
    quiet: bool = False    # never notify the phone about it (a test)
    proxy: bool = False    # old spelling of egress="proxy"
    egress: str = ""       # Undercover (egress.py): never | if-blocked | auto | always; '' = the profile's choice, else Settings
    decision: str = ""     # the decision model of its jev steps (decision.DECISIONS), '' = the configured default
    depth: str = ""        # how far a launched run goes (depth.CHOICES), '' = normal
    autofinish: bool | None = None   # « Finish without asking »: it makes the final click itself; None = what Settings says
    files: list[str] = []   # what the person hands to it: ids given by POST /api/uploads
    created_by: str = ""   # who creates it (provenance.py): the page says `backoffice`, a script says who it is; '' = an API client that did not (`api`)


@app.post("/api/tasks", status_code=201)
def create_task(body: NewTask):
    """A task, en_attente: the back-office records it (and the wish to launch Claude on it), it never runs it."""
    if body.launch:   # refused before the task exists: a Qwen and a local decision model on the same GPU
        from .decision import conflict
        c = con()
        try:
            entry = service.engine_lookup(c, body.launch)   # a local model the host published counts here too
        finally:
            c.close()
        why = conflict(entry, body.decision)
        if why:
            raise HTTPException(422, why)
    tid = refused(service.add_task, body.identity, body.goal, body.sites, body.shared, body.quiet, body.proxy,
                  body.decision, body.egress, body.depth, body.created_by or "api", body.autofinish, body.files)
    if body.launch:
        refused(service.request_launch, tid, body.launch)
    given.used(DATA, body.files)
    return {"id": tid}


@app.post("/api/sample", status_code=201)
def create_sample():
    """The sample task (sample.py), created and asked for in one click; the one already going on when there is one."""
    from . import sample
    return refused(sample.ask)


class Launch(BaseModel):
    engine: str = ""
    decision: str | None = None   # also set the task's decision model (the row's « Décision » select)
    depth: str = ""               # also set how far this run goes (depth.CHOICES); '' = the task's own


@app.post("/api/tasks/{task_id}/launch", status_code=202)
def launch_task(task_id: int, body: Launch | None = None):
    """Ask the host to run Claude Code on an existing task (launcher.py picks it up within a few seconds)."""
    body = body or Launch()
    engine = body.engine
    if body.decision is not None:
        refused(service.set_decision, task_id, body.decision)
    refused(service.request_launch, task_id, engine, depth=body.depth)
    c = con()
    try:
        engine = c.execute("select launch_engine from tasks where id=?", (task_id,)).fetchone()[0]
    finally:
        c.close()
    return {"id": task_id, "launch": "demandee", "engine": engine}


class Autofinish(BaseModel):
    on: bool


@app.put("/api/tasks/{task_id}/autofinish")
def set_task_autofinish(task_id: int, body: Autofinish):
    """« Finish without asking » on a task, at any moment: its next command follows it."""
    return {"id": task_id, "autofinish": refused(service.set_autofinish, task_id, body.on)}


class Followup(BaseModel):
    text: str
    engine: str = ""   # '' = the engine of the task's last run
    files: list[str] = []   # handed with it (POST /api/uploads)
    seen: str = ""     # the fingerprint of the text to approve that is on the screen: « yes, post it » means that one


@app.post("/api/tasks/{task_id}/followup", status_code=202)
def followup_task(task_id: int, body: Followup):
    """Add instructions to a task, whatever its status: the host runs Claude on it again, in its own session when it
    has one (service.request_followup, launcher.py)."""
    engine = refused(service.request_followup, task_id, body.text, body.engine, "the back-office", body.files)
    given.used(DATA, body.files)
    return {"id": task_id, "engine": engine}


@app.post("/api/tasks/{task_id}/sendback")
def send_back_task(task_id: int, body: Followup):
    """« Renvoyer à l'IA » on a waiting task: the text goes to the IA as a consigne, the task is « en cours » again
    (human.send_back). A plain « yes, post it » to the text on the screen is no instruction: nothing is done here, the page
    goes on as if its button was pressed (`sure` false: it asks once more)."""
    from . import human, signing
    yes = body.seen and not body.files and signing.said_yes(body.text)
    if yes:
        return {"id": task_id, "approve": body.seen, "sure": yes == "yes"}
    said = refused(human.send_back, task_id, body.text, "the back-office", body.engine, files=body.files)
    given.used(DATA, body.files)
    return {"id": task_id, "message": said}


@app.post("/api/tasks/{task_id}/ignore")
def ignore_task(task_id: int):
    """The human will not do this login/captcha/2FA/blocked page: the task goes on without the site (human.ignore)."""
    from . import human
    return {"id": task_id, "message": refused(human.ignore, task_id, "the back-office")}


@app.post("/api/tasks/{task_id}/done")
def step_done(task_id: int):
    """« C'est fait »: the human did the login/captcha/2FA or got past the blocked page; Claude goes on (human.step_done)."""
    from . import human
    return {"id": task_id, "message": refused(human.step_done, task_id, "the back-office")}


@app.post("/api/tasks/{task_id}/finish", status_code=202)
def finish_task(task_id: int):
    """The final click done by hand (« J'ai cliqué « Submit » »), « Valider » on a result to check: the host ends it « terminé » (human.finish)."""
    from . import human
    return {"id": task_id, "message": refused(human.finish, task_id, "the back-office"), "wish": "termine"}


class Sign(BaseModel):
    seen: str          # the fingerprint of what was on the screen (human.sign.seen)
    text: str = ""     # /edit: the corrected text


@app.post("/api/tasks/{task_id}/sign", status_code=202)
def sign_task(task_id: int, body: Sign, request: Request):
    """« Approve »: the human read the text and approves the click. Only recorded here: the host reads the page again, then
    presses the button once (signing.py)."""
    from . import signing
    device = "phone" if "Mobi" in request.headers.get("user-agent", "") else "computer"
    return {"id": task_id, "message": refused(signing.request, task_id, body.seen, "the back-office", device)}


@app.post("/api/tasks/{task_id}/edit", status_code=202)
def edit_task(task_id: int, body: Sign):
    """The human corrected the prepared text: the host types it on the page, then shows it again to approve."""
    from . import signing
    return {"id": task_id, "message": refused(signing.request_edit, task_id, body.seen, body.text, "the back-office")}


@app.post("/api/tasks/{task_id}/refuse")
def refuse_task(task_id: int, body: Followup):
    """« Refuse » with a reason: nothing is sent, the AI gets the reason (human.send_back)."""
    from . import human
    return {"id": task_id, "message": refused(human.send_back, task_id, body.text, "the back-office", body.engine, cant=True)}


@app.delete("/api/cooldowns/{site}")
def clear_cooldown(site: str):
    """« Lever la pause »: the site may be tried again (machine-wide: every instance leaves through one IP)."""
    if not service.clear_cooldown(site):
        raise HTTPException(404, f"{site} is not paused")
    return {"site": site, "cleared": True}


@app.post("/api/tasks/{task_id}/stop", status_code=202)
def stop_task(task_id: int):
    """Ask the host to stop the task (launcher.wishes): its runs are killed, it ends « annulee »."""
    refused(service.request_stop, task_id)
    return {"id": task_id, "wish": "stop"}


@app.delete("/api/tasks/{task_id}", status_code=202)
def delete_task(task_id: int):
    """Ask the host to delete the task and what it left on disk (stopped first if it runs)."""
    refused(service.request_delete, task_id)
    return {"id": task_id, "wish": "delete"}


# ---- scheduled tasks (schedule.py): the back-office writes the schedule, the reconciler fires it ----------------

class NewSchedule(NewTask):
    cron: str = ""             # 5 fields, host local time (or @daily…); exactly one of cron / run_at
    run_at: float | None = None   # one date, epoch seconds (the browser converts its local time)


@app.get("/api/schedules")
def list_schedules():
    c = con()
    try:
        out = []
        for r in c.execute("select * from schedules order by enabled desc, coalesce(next_run, 9e18), id"):
            d = dict(r)
            d["goal"] = passwords.hide(d["goal"])
            d["sites"] = json.loads(d["sites"] or "[]")
            d["given"] = given.of(d)
            d["when"] = schedule.describe(d["cron"]) if d["cron"] else "once"
            d["by"] = connected.name_of(d["created_by"])   # the person's own AI made it
            out.append(d)
        return out
    finally:
        c.close()


@app.post("/api/schedules", status_code=201)
def create_schedule(body: NewSchedule):
    sid = refused(service.add_schedule, body.identity, body.goal, body.cron, body.run_at, body.launch, body.sites,
                  body.shared, body.quiet, body.egress, body.decision, body.depth, body.autofinish, body.files)
    given.used(DATA, body.files)
    return {"id": sid}


class SchedulePatch(BaseModel):
    enabled: bool | None = None
    cron: str | None = None
    run_at: float | None = None
    autofinish: bool | None = None


@app.patch("/api/schedules/{sid}")
def patch_schedule(sid: int, body: SchedulePatch):
    refused(service.update_schedule, sid, body.enabled, body.cron, body.run_at, body.autofinish)
    return {"id": sid}


@app.post("/api/schedules/{sid}/run", status_code=202)
def run_schedule_now(sid: int):
    """Fire it at the next pass of the reconciler, besides its own times."""
    refused(service.schedule_now, sid)
    return {"id": sid}


@app.delete("/api/schedules/{sid}")
def delete_schedule(sid: int):
    refused(service.delete_schedule, sid)
    return {"id": sid}


# ---- a task said in plain words (orchestrator.py): the page writes the words, the host reads them, the human creates ----

class NewAsk(BaseModel):
    text: str
    identity: str = ""     # what the form had chosen: used when the words say nothing
    launch: str = ""
    quiet: bool = False
    depth: str = ""        # the form's level when it is not the default: used when the words say nothing
    autofinish: bool | None = None   # the box's « Finish without asking »; never read from the words
    files: list[str] = []   # handed with it (POST /api/uploads)
    go: bool = False       # start it by itself when it is a plain request (orchestrator.plain)
    parent: int | None = None   # a correction of that ask
    cron: str = ""         # the time picked in the menu, for what the words ask
    run_at: float | None = None


@app.post("/api/asks", status_code=201)
def create_ask(body: NewAsk):
    from . import orchestrator
    defaults = None if body.parent and not (body.identity or body.launch) else \
        {"identity": body.identity, "launch": body.launch, "quiet": body.quiet, "depth": body.depth, "autofinish": body.autofinish, "files": body.files, "go": body.go, "cron": body.cron, "run_at": body.run_at}
    return {"id": refused(orchestrator.add, body.text, "the back-office", defaults, body.parent)}


@app.get("/api/asks/{aid}")
def get_ask(aid: int):
    from . import orchestrator
    return refused(orchestrator.get, aid)


@app.post("/api/asks/{aid}/create", status_code=201)
def create_from_ask(aid: int, now: bool = False):
    """« Créer » on what was understood: the tasks (launched when they name an engine) and schedules. now: a repeat starts today too."""
    from . import orchestrator
    created = refused(orchestrator.create, aid, "the back-office", now)
    return {"created": created, "message": orchestrator.created_fr(created)}


class PickAccount(BaseModel):
    item: int = 0
    identity: str


@app.post("/api/asks/{aid}/account")
def pick_ask_account(aid: int, body: PickAccount):
    """The person's answer to « which account? »: a request that could start by itself starts on this tap."""
    from . import orchestrator
    return refused(orchestrator.choose_account, aid, body.item, body.identity)


@app.get("/api/memory")
def get_memory():
    from . import memory
    return refused(memory.everything)


class Note(BaseModel):
    text: str
    client: str = ""   # "" = every task


@app.post("/api/memory", status_code=201)
def add_note(body: Note):
    from . import memory
    return {"id": refused(memory.add, body.text, body.client)}


@app.put("/api/memory/{mid}")
def change_note(mid: int, body: Note):
    from . import memory
    refused(memory.change, mid, body.text)
    return {"id": mid}


@app.delete("/api/memory/{mid}")
def erase_note(mid: int):
    from . import memory
    return {"erased": refused(memory.erase, mid)}


@app.delete("/api/memory")
def erase_memory():
    """The person's « Erase everything »: every note and everything kept of what was sent. The conversations stay."""
    from . import memory
    return {"erased": refused(memory.erase)}


@app.get("/api/accounts")
def accounts():
    from . import logins
    c = con()
    try:
        return logins.accounts(c)
    finally:
        c.close()


@app.delete("/api/accounts/{identity}/{site}")
def remove_account(identity: str, site: str):
    refused(service.forget_account, identity, site)
    return {"ok": True}


class NewAccount(BaseModel):
    site: str
    handle: str = ""
    client: str = ""


@app.post("/api/accounts", status_code=201)
def add_account(body: NewAccount):
    from . import logins
    return refused(logins.add, body.site, body.handle, body.client)


class ClientLabel(BaseModel):
    client: str


@app.put("/api/profiles/{name}/client")
def set_client(name: str, body: ClientLabel):
    return {"client": refused(service.set_client, name, body.client)}


class AccountName(BaseModel):
    handle: str


@app.put("/api/accounts/{identity}/{site}")
def name_account(identity: str, site: str, body: AccountName):
    """The @ of an account, written by the person: no page changes it afterwards. Empty: forgotten, a page may say it again."""
    from . import logins
    c = con()
    try:
        if not any(a["identity"] == identity and a["site"] == site for a in logins.accounts(c)):
            raise HTTPException(404, "unknown account")
        if not body.handle.strip():
            c.execute("delete from logins where identity=? and site=?", (identity, site))
        elif not logins.note(c, identity, site, body.handle, "human"):
            raise HTTPException(400, "write the name of the account, for example @lea")
        c.commit()
        return {"identity": identity, "site": site, "handle": logins.clean(body.handle)}
    finally:
        c.close()


@app.post("/api/asks/{aid}/as-written", status_code=201)
def start_ask_as_written(aid: int):
    """A request nobody could read: its own words become the task (orchestrator.start_as_written)."""
    from . import orchestrator
    created = refused(orchestrator.start_as_written, aid, "the back-office")
    return {"created": created, "message": orchestrator.created_fr(created)}


@app.post("/api/asks/{aid}/cancel")
def cancel_ask(aid: int):
    from . import orchestrator
    return {k: v for k, v in refused(orchestrator.cancel, aid).items() if k in ("id", "status", "created", "message")}


@app.get("/api/engines")
def engines():
    """The « Lancer avec » choices, in the order the select shows them.

    The live list comes from the host's reconciler (launcher.engines(): what llama-swap runs right now, so the
    menu names the model that will really answer): the container cannot see llama-swap itself. Fallback: this
    container's own offer (the fixed engines) when the host never published one yet.
    `harness` tells which runner drives it (claude = Anthropic, opencode = OpenRouter/Opencode, pi = local);
    `full` (« Mon Claude ») exists only for claude. DeepSeek/Luna stay as favorites; any other
    `openrouter/...` / `opencode/...` model is picked from /api/models/openrouter|opencode."""
    c = con()
    try:
        stored = (db.get_meta(c).get("engines") or {}).get("value")
    finally:
        c.close()
    from .launcher import engines as launch_engines
    offered = stored if isinstance(stored, dict) else launch_engines()
    return [{"key": k, "label": e["label"], "harness": e.get("harness", "claude"),
             "provider": e.get("provider", ""), "model": e.get("model", ""), "custom": bool(e.get("custom")),
             "full": bool(e.get("full")), "base": e.get("base", k), "default": bool(e.get("default"))}
            for k, e in offered.items()]


RAN = re.compile(r"\b(?:in|en) (\d+) s\b")   # « finished in 79 s »: what the launcher writes at the end of a run


@app.get("/api/usage")
def usage(days: int = 31):
    """What each AI did lately (tasks, time at work), and the gigabytes of proxy: the page « Plan and usage »."""
    since = time.time() - max(1, min(days, 366)) * 86400
    c = con()
    try:
        ais = {r["ai"]: {"ai": r["ai"], "tasks": r["n"], "seconds": 0} for r in c.execute(
            "select launch_engine ai, count(*) n from tasks where updated_at >= ? and launch_engine != 'sample' and "
            "(launch_engine != '' or status != 'en_attente') group by launch_engine", (since,))}
        for r in c.execute("select t.launch_engine ai, e.message from events e join tasks t on t.id = e.task_id "
                           "where e.kind = 'launch' and e.ts >= ? and t.updated_at >= ?", (since, since)):
            if r["ai"] in ais and (m := RAN.search(r["message"].split("\n", 1)[0])):
                ais[r["ai"]]["seconds"] += int(m.group(1))
    finally:
        c.close()
    proxied = egress.proxy_configured()
    return {"days": days, "ais": sorted(ais.values(), key=lambda a: -a["tasks"]),
            "proxy_gb": round(egress.proxy_bytes(days) / 1e9, 2) if proxied else None}


def plus_offer() -> dict:
    from . import plus
    return plus.OFFER


@app.get("/api/plus")
def get_plus():
    """The AI included (plus.py), as the host last said it: offered or not, what is left, a page to open, an error in words."""
    from . import plus
    c = con()
    try:
        said = (db.get_meta(c).get("plus") or {}).get("value") or {}
    finally:
        c.close()
    return {"offered": False, "account": None, "busy": "", "error": "", "link": None, **said, "offer": plus_offer(), "pending": (DATA / plus.WISH).exists()}


class PlusWish(BaseModel):
    action: str
    value: str = Field("", max_length=200)   # recover: the code of another computer, or the recovery key of the invoices


@app.put("/api/plus", status_code=202)
def put_plus(body: PlusWish):
    from . import plus
    try:
        plus.add_wish(DATA, body.action, body.value)
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    return {"pending": True}


@app.post("/api/plus/code")
def take_plus_code():
    """The code, for another computer: the host leaves it after the wish « code », and it is given once."""
    from . import plus
    return {"code": plus.take_code(DATA)}


@app.get("/api/harnesses")
def harnesses():
    """Structured harnesses -> providers -> models catalog published by the host for « Add an AI » in the settings."""
    c = con()
    try:
        stored = (db.get_meta(c).get("harnesses") or {}).get("value")
    finally:
        c.close()
    if isinstance(stored, list) and stored:
        return stored
    from .launcher import harness_catalog
    return harness_catalog(refresh=False)


def _catalog(key: str, live):
    """One opencode model catalog for the pickers (service.model_catalog, the same list the Telegram bot searches)."""
    c = con()
    try:
        return service.model_catalog(c, key, live)
    finally:
        c.close()


@app.get("/api/models/openrouter")
def models_openrouter():
    """Every OpenRouter model (`openrouter/<publisher>/<model>`), from the host-published catalog."""
    from .launcher import openrouter_models
    return _catalog("openrouter_models", openrouter_models)


@app.get("/api/models/opencode")
def models_opencode():
    """Every `opencode/...` model, from the host-published `opencode models` catalog."""
    from .launcher import opencode_models
    return _catalog("opencode_models", opencode_models)


@app.get("/api/decisions")
def decisions():
    """The « Who picks the clicks » choices (decision.available()), in the order the select shows them.
    `default`: what the '' choice asks, as the host published it ('' before it did).
    `openrouter`: whether an `openrouter/...` catalog model may decide too (never on a local-only instance)."""
    from .decision import available
    from .runtime import local_only
    c = db.connect()
    try:
        default = (db.get_meta(c).get("decision_default") or {}).get("value") or ""
    finally:
        c.close()
    return {"decisions": [{"key": k, "label": d["label"]} for k, d in available().items()], "default": default,
            "openrouter": not local_only()}


# ---- « Réglages »: keys and settings of this instance (settings.py) ------------------------------------------------

@app.get("/api/settings")
def get_settings():
    """The catalog and what the host says is set. Never a value of a secret: its last 4 characters at most."""
    from . import settings
    from .runtime import local_only
    c = con()
    try:
        meta = db.get_meta(c)
    finally:
        c.close()
    known = (meta.get("settings") or {}).get("value") or {}
    keys = set(settings.keys_for(local_only()))
    keys.discard("BROWSIE_PLUS_KEY")   # the card « AI included » has it
    from .orchestrator import HARNESSES
    harnesses = [h for h in HARNESSES if h == "pi" or not local_only()]
    # the reader of plain-words tasks: a list for its harness, suggestions for its model (any id stays allowed)
    on_off = [["", "Off"], ["1", "On"]]
    undercover = [["never", "Never"], ["if-blocked", "If blocked"], ["auto", "Auto"], ["always", "Always"]]
    extra = {"ORCHESTRATOR_HARNESS": {"choices": [["", "Default"]] + [[h, HARNESSES[h]] for h in harnesses]},
             "ORCHESTRATOR_MODEL": {"suggest": _model_suggestions(meta)},
             "BYPASS_APPROVALS": {"choices": on_off}, "UNDERCOVER": {"choices": undercover, "default": "auto"},
             "MCP_FINISH": {"choices": on_off}, "STEALTH": {"choices": on_off}, "SIGNUP": {"choices": on_off}}
    return {"groups": [{"key": g, "label": label, "help": settings.GROUP_HELP.get(g, ""), **({"cta": settings.GROUP_CTA[g]} if g in settings.GROUP_CTA else {})} for g, label in settings.GROUPS.items()],
            "items": [{"key": k, "group": g, "label": lab, "secret": sec, "help": hlp, **(known.get(k) or {"set": False, "from": "", "hint": ""}),
                       **extra.get(k, {})}
                      for k, g, lab, sec, hlp in settings.CATALOG if k in keys],
            "pending": settings.pending_keys(DATA), "applied": (meta.get("settings_applied") or {}).get("value"),
            "known": bool(known), "connect": (meta.get("mcp_ways") or {}).get("value") or []}


def _model_suggestions(meta: dict) -> list[list[str]]:
    """[id, label] the model field proposes: Claude Code's two, the local models the host runs, the OpenRouter catalog
    (bare ids, for the direct call; opencode takes them with « openrouter/ » in front) and the Opencode one."""
    from .runtime import local_only
    out = [] if local_only() else [["haiku", "Claude Code: Haiku 5.5"], ["sonnet", "Claude Code: Sonnet 5.5"]]
    eng = (meta.get("engines") or {}).get("value") or {}
    out += [[k, f"pi: {e.get('label', k)}"] for k, e in eng.items() if isinstance(e, dict) and e.get("harness") == "pi"]
    if not local_only():
        for key, fmt in (("openrouter_models", "{}"), ("opencode_models", "{}")):
            models = (meta.get(key) or {}).get("value") or {}
            out += [[fmt.format(mid), (info or {}).get("label", mid) if isinstance(info, dict) else mid]
                    for mid, info in models.items()]
    return out


class SettingsChange(BaseModel):
    values: dict[str, str | None]


@app.put("/api/settings", status_code=202)
def put_settings(body: SettingsChange):
    """A wish: the host's reconciler writes it into .env within seconds, then restarts on it."""
    from . import settings
    from .runtime import local_only
    allowed = set(settings.keys_for(local_only()))
    if any(k not in allowed for k in body.values):
        raise HTTPException(422, "unknown setting, or not offered here")
    try:
        return {"pending": settings.add_wish(DATA, body.values)}
    except settings.Invalid as exc:
        raise HTTPException(422, str(exc))


@app.post("/api/undercover/check", status_code=202)
def check_undercover():
    """Ask the proxy provider again whether it lets this login in: the host does it (the container has no login)."""
    egress.ask_check(DATA)
    return {"pending": True}


@app.get("/api/config")
def get_config():
    """Non-secret summary of config.toml ([use] defaults, custom [engines.*], hidden built-ins) published by the host."""
    from . import engines
    from .runtime import in_wsl
    from .launcher import ENGINES, LEGACY_ENGINES
    c = con()
    try:
        stored = (db.get_meta(c).get("config") or {}).get("value")
    finally:
        c.close()
    out = stored if isinstance(stored, dict) else {"path": "", "use": {}, "engines": {}, "hidden": [], "error": ""}
    hidden_keys = out.get("hidden") if isinstance(out.get("hidden"), list) else []
    hidden_details = []
    for k in hidden_keys:
        e = ENGINES.get(k) or LEGACY_ENGINES.get(k) or {}
        hidden_details.append({"key": k, "label": e.get("label", k), "harness": e.get("harness", "")})
    return {**out, "hidden": hidden_keys, "hidden_details": hidden_details, "pending": engines.wish_path(DATA).exists(),
            "wsl": in_wsl(),   # the container runs on the host's kernel: it says the same
            "mac": os.environ.get("BROWSIE_ON") == "mac"}


class ConfigChange(BaseModel):
    use: dict[str, str | None] | None = None
    add_engine: dict | None = None
    remove_engine: str | None = None
    hide_engine: str | None = None
    restore_engine: str | None = None


@app.put("/api/config", status_code=202)
def put_config(body: ConfigChange):
    """Queue an atomic edit to config.toml ([use] defaults, custom [engines.*], or hidden built-ins): applied by the host reconciler."""
    from . import engines
    try:
        return engines.add_wish(DATA, body.model_dump(exclude_unset=True))
    except engines.ConfigInvalid as exc:
        raise HTTPException(422, str(exc))


# ---- profiles ---------------------------------------------------------------------------------

class NewProfile(BaseModel):
    name: str
    notes: str = ""


@app.get("/api/profiles")
def profiles():
    c = con()
    try:
        home = (db.get_meta(c).get("host_home") or {}).get("value")   # the reconciler's: this container cannot know it
        out = service.list_profiles(c)
        for p in out:   # its Claude space (runtime.WORKSPACES), on the host
            p["workspace"] = f"{home}/{WORKSPACES.name}/{p['name']}" if home else None
        return out
    finally:
        c.close()


@app.post("/api/profiles", status_code=201)
def create_profile(body: NewProfile):
    return refused(service.create_profile, body.name, body.notes)


class Accounts(BaseModel):
    accounts: list[str]


@app.put("/api/profiles/{name}/accounts")
def put_accounts(name: str, body: Accounts):
    return {"accounts": refused(service.set_accounts, name, body.accounts)}


class Tags(BaseModel):
    tags: list[str]


@app.put("/api/profiles/{name}/tags")
def put_tags(name: str, body: Tags):
    return {"tags": refused(service.set_tags, name, body.tags)}


class Appearance(BaseModel):
    color: str | None = None
    mode: str | None = None
    mark: str | None = None
    text: str | None = None


@app.put("/api/profiles/{name}/appearance")
def put_appearance(name: str, body: Appearance):
    return {"appearance": refused(service.set_appearance, name, body.model_dump(exclude_unset=True))}


class Avatar(BaseModel):
    data: str | None = None   # a data URL (data:image/webp;base64,...) or bare base64; null removes the photo


@app.put("/api/profiles/{name}/avatar")
def put_avatar(name: str, body: Avatar):
    raw = None
    if body.data:
        b64 = body.data.partition(",")[2] if body.data.startswith("data:") else body.data
        if len(b64) > service.AVATAR_MAX * 4 // 3 + 8:
            raise HTTPException(422, f"image too large: {service.AVATAR_MAX // 1000} KB at most")
        try:
            raw = base64.b64decode(b64, validate=True)
        except (binascii.Error, ValueError):
            raise HTTPException(422, "unreadable image")
    return {"avatar_at": refused(service.set_avatar, name, raw)}


@app.get("/api/profiles/{name}/avatar")
def get_avatar(name: str):
    """The photo, behind the password like the rest. The page asks it with ?v=<avatar_at>: a new photo is a new URL,
    so this one can be kept by the browser."""
    c = con()
    try:
        got = service.get_avatar(c, name)
    finally:
        c.close()
    if not got:
        raise HTTPException(404, "no photo")
    return Response(got[0], media_type=got[1], headers={"Cache-Control": "private, max-age=31536000, immutable",
                                                         "X-Content-Type-Options": "nosniff"})


class Skills(BaseModel):
    skills: list[str]


@app.get("/api/skills")
def main_skills():
    """The main Claude's skills, as the reconciler last saw them on the host (this container cannot read them)."""
    c = con()
    try:
        return (db.get_meta(c).get("main_skills") or {}).get("value") or []
    finally:
        c.close()


@app.put("/api/profiles/{name}/skills")
def put_skills(name: str, body: Skills):
    return {"skills": refused(service.set_skills, name, body.skills)}


class Watch(BaseModel):
    site: str
    on: bool


@app.put("/api/profiles/{name}/watch")
def put_watch(name: str, body: Watch):
    """The bell on an account: a Telegram message with the browser's link when its login goes."""
    return {"watch": refused(service.set_watch, name, body.site, body.on)}


class Undercover(BaseModel):
    choice: str = ""   # never | if-blocked | auto | always; '' = follow Settings


@app.put("/api/profiles/{name}/undercover")
def put_undercover(name: str, body: Undercover):
    """When the tasks of this profile go undercover, unless the task says otherwise (egress.default_wish)."""
    return {"choice": refused(egress.set_profile_wish, name, body.choice)}


class Reconnect(BaseModel):
    site: str


@app.post("/api/profiles/{name}/reconnect", status_code=201)
def reconnect_profile(name: str, body: Reconnect):
    """« Se reconnecter » on an account of a profile: the same task the bell opens when a watched login goes
    (reconciler.reconnect_task), minus the tab, which this container cannot open (no CDP from here): the task waits
    « connexion requise » on the profile's own browser, and the reconciler ends it once the login is back
    (reconciler.close_reconnects, through the same `watch` event). One open reconnect task per profile and site."""
    c = con()
    try:
        return service.reconnect_profile(c, name, body.site, "the back-office")
    except service.Refused as exc:
        raise HTTPException(422, str(exc))
    finally:
        c.close()


@app.post("/api/profiles/{name}/start")
def start_profile(name: str):
    refused(service.start_profile, name)
    return {"ok": True}


@app.post("/api/profiles/{name}/stop")
def stop_profile(name: str):
    refused(service.stop_profile, name)
    return {"ok": True}


class Rename(BaseModel):
    to: str


@app.post("/api/profiles/{name}/rename", status_code=202)
def rename_profile(name: str, body: Rename):
    refused(service.rename_profile, name, body.to)
    return {"ok": True}


@app.delete("/api/profiles/{name}")
def delete_profile(name: str, purge: bool = True):
    refused(service.delete_profile, name, purge=purge)
    return {"ok": True}


# ---- profile export: asked here, built by the reconciler (it has no access to the profile folders) -------

EXPORTS = Path(os.environ.get("BROWSIE_DB") or "/data/state.db").parent / "exports"


@app.post("/api/profiles/{name}/export", status_code=202)
def export_profile(name: str):
    c = con()
    try:
        p = c.execute("select desired, observed, parent from identities where name=?", (name,)).fetchone()
        if not p or p["parent"]:
            raise HTTPException(404, "unknown profile")
        if p["desired"] != "stopped" or p["observed"] != "stopped":
            raise HTTPException(422, "stop the profile before exporting it (a running browser is still writing to it)")
        token = secrets.token_urlsafe(18)
        c.execute("insert into exports (token, name, created_at) values (?,?,?)", (token, name, time.time()))
        c.commit()
        return {"token": token}
    finally:
        c.close()


def _export(c, token: str):
    r = c.execute("select * from exports where token=?", (token,)).fetchone()
    if not r:
        raise HTTPException(404, "unknown or expired export")
    return r


@app.get("/api/exports/{token}")
def export_status(token: str):
    c = con()
    try:
        r = _export(c, token)
        return {"status": r["status"], "message": r["message"]}
    finally:
        c.close()


@app.get("/api/exports/{token}/file")
def export_file(token: str):
    """Single use: the archive holds live logins, so it is deleted as soon as it has been sent."""
    c = con()
    try:
        r = _export(c, token)
        if r["status"] != "ready":
            raise HTTPException(409, r["message"] or "archive not ready")
        path = EXPORTS / f"{token}.tar.gz"
        if not path.exists():
            raise HTTPException(404, "archive expired")
        c.execute("delete from exports where token=?", (token,))
        c.commit()
    finally:
        c.close()
    return FileResponse(path, media_type="application/gzip", filename=f"{r['name']}.profile.tar.gz",
                        background=BackgroundTask(lambda: path.unlink(missing_ok=True)))


# ---- the page, with static/ui.js and static/ui.css ----------------

HERE = Path(__file__).parent
STATIC = (HERE / "static").resolve()
TYPES = {".js": "text/javascript", ".css": "text/css", ".png": "image/png",
         ".jpg": "image/jpeg", ".webp": "image/webp", ".json": "application/json", ".woff2": "font/woff2",
         ".svg": "image/svg+xml"}


def _version() -> str:
    """Changes with any static file: pages ask for /static/...?v=VERSION, so a new build is never served from cache."""
    import hashlib
    h = hashlib.sha1()
    for f in sorted(STATIC.rglob("*")):
        if f.is_file():
            st = f.stat()
            h.update(f"{f.relative_to(STATIC)}:{st.st_size}:{st.st_mtime_ns}".encode())
    return h.hexdigest()[:10]


VERSION = _version()

# Each instance's tab: its own title, colour and pictogram, so several back-offices open side by side are told apart
GLYPHS = {   # Browsie living orb mascot on dark tile (32x32)
    "orb": "<defs><radialGradient id='o' cx='35%' cy='30%' r='70%'><stop offset='0%' stop-color='#ffb36b'/><stop offset='55%' stop-color='#f97316'/><stop offset='100%' stop-color='#c2410c'/></radialGradient></defs><circle cx='16' cy='16' r='11' fill='url(#o)'/><rect x='12.2' y='13.2' width='2.2' height='5' rx='1.1' fill='#1a1a1c'/><rect x='17.6' y='13.2' width='2.2' height='5' rx='1.1' fill='#1a1a1c'/>",
}
BRANDS = {"browsie": ("Browsie", "#161617", "orb")}


def brand(instance: str) -> tuple[str, str, str]:
    """(title, colour, glyph) of an instance; another one gets its name and a colour of its own (from its name)."""
    if instance in BRANDS:
        return BRANDS[instance]
    hue = int(hashlib.sha1(instance.encode()).hexdigest()[:4], 16) % 360
    return instance, f"hsl({hue},65%,42%)", "orb"


def icon(color: str, glyph: str) -> str:
    from urllib.parse import quote
    svg = (f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'><rect width='32' height='32' rx='8' "
           f"fill='{color}'/>{GLYPHS[glyph]}</svg>")
    return "data:image/svg+xml," + quote(svg, safe="/:=' ")


INSTANCE = (os.environ.get("BROWSIE_INSTANCE") or "browsie").lower()
TITLE, COLOR, GLYPH = brand(INSTANCE)


def _page(name: str, glyph: str) -> str:
    hub = html.escape((os.environ.get("HUB_ORIGIN") or "").strip(), quote=True)   # optional dashboard embedding this page
    return ((HERE / name).read_text().replace("{{V}}", VERSION).replace("{{TITLE}}", TITLE)
            .replace("{{ICON}}", icon(COLOR, glyph)).replace("{{COLOR}}", COLOR).replace("{{HUB_ORIGIN}}", hub))


PAGE = _page("page.html", GLYPH)


@app.get("/manifest.webmanifest")
def manifest():
    """« Install » in Chrome, Brave or Edge: the back-office in its own window. Behind the password like every route, so the
    pages link it with crossorigin=use-credentials. Icons are pre-rendered per instance (static/icons/); another one gets the default.
    `-maskable-` icons: the same square at 70 % on a full-bleed fill of its colour, so Android's round mask never cuts the glyph.
    theme_color is black like background_color (the phone's splash screen and status bar, dark first); once loaded, the
    page's own theme-color meta takes over (the instance colour with a mouse, the page's background on a touch screen)."""
    key = INSTANCE if INSTANCE in BRANDS else "browsie"
    icons = [{"src": f"/static/icons/{key}-{n}.png", "sizes": f"{n}x{n}", "type": "image/png", "purpose": "any"} for n in (192, 512)]
    icons += [{"src": f"/static/icons/{key}-maskable-{n}.png", "sizes": f"{n}x{n}", "type": "image/png", "purpose": "maskable"} for n in (192, 512)]
    return JSONResponse({"name": TITLE, "short_name": TITLE, "id": "/", "start_url": "/", "scope": "/", "display": "standalone",
                         "lang": "en", "background_color": "#000000", "theme_color": "#000000", "icons": icons},
                        media_type="application/manifest+json")


@app.get("/static/{path:path}")
def static(path: str, v: str = ""):
    """Behind the password like every route (a StaticFiles mount would skip the app's auth dependency)."""
    f = (STATIC / path).resolve()
    if not f.is_relative_to(STATIC) or not f.is_file() or f.suffix not in TYPES:
        raise HTTPException(404, "file not found")
    cache = "private, max-age=31536000, immutable" if v == VERSION else "no-cache"
    return FileResponse(f, media_type=TYPES[f.suffix], headers={"Cache-Control": cache})


@app.get("/", response_class=HTMLResponse)
def index():
    return PAGE


WAKE = (Path(__file__).parent / "wake.html").read_text()


@app.get("/wake/{name}", response_class=HTMLResponse)
@app.get("/reveil/{name}", response_class=HTMLResponse)   # the old address: links already sent to the phone, bookmarks
def wake_page(name: str):
    """« Ouvrir » on a sleeping profile (back-office, Telegram): this page asks for its start (the same wish as
    « Démarrer », POST /start), waits for its Neko to answer, then goes there. A profile the user stopped is started
    only on a second, explicit tap. The Neko link itself is dead while its container sleeps."""
    if not service.NAME_RX.match(name):
        raise HTTPException(404, "unknown profile")
    return WAKE.replace("{{NAME_JSON}}", json.dumps(name)).replace("{{NAME}}", name)

