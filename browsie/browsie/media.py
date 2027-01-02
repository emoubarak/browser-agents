"""What a task hands to the page it prepared (`admin jev --keep`): an image generated through OpenRouter (`admin image`,
the key stays on this machine: never in the task's terminal, where a page could talk the agent into sending it away), a
file put into a file input (`admin upload`, the native file dialog never opens), an exact text typed into a field
(`admin type`, no model: jev cannot type into a rich editor).

A task copy's files live in its relay folder (runtime.relay_dir(worker) / "files"): /files in its browser and in its
terminal. They are also attached to the task (DATA/files/<id>/), so the back-office shows them."""
import base64
import importlib.machinery
import importlib.util
import json
import os
import re
import stat
import time
import urllib.request
from pathlib import Path

from .final_words import FINAL, WORDS_JS, _DRAFT_STEP, bypass, control_words, is_final, says_final   # noqa: F401  (re-exported: FINAL, is_final)
from .runtime import CODE, relay_dir

# No model is built in: --model, else [use] image (engines.py). GPT Image models use the images endpoint (with
# `quality`), chat-style image models (google/gemini-*) go through chat/completions.
API_BASE = "https://openrouter.ai/api/v1"   # where a bare model id is asked; an [engines.NAME] brings its own base_url
QUALITY = "low"
QUALITIES = ("low", "medium", "high")
ASPECTS = ("1:1", "4:5", "16:9", "9:16", "3:2", "2:3")
NAME = re.compile(r"^[\w][\w.-]{0,80}\.(png|jpe?g|webp|gif|pdf|mp4|txt|csv|json|jsonl|zip|srt|"
                  r"avif|heic|heif|svg|bmp|tiff?|psd|ai|mov|m4v|webm|mkv|avi|mp3|wav|m4a|ogg|flac|docx?|xlsx?|pptx?|odt|ods|odp|rtf|"
                  r"md|tsv|xml|html?|ya?ml|log|eml|ics|vcf|epub|7z|rar|gz)$", re.I)  # zip: a digital product's file; srt: YouTube subtitles


class MediaError(Exception):
    """A refused or failed media step. The messages are English (some reach the task's timeline), except the final-click
    refusals (they contain "clic final"): they mirror final_words.py's French ones and cli.cmd_click matches that phrase."""


_HAND = None


def humanize():
    """bin/humanize.py: the mouse path, the keystrokes, the pace of actions — the same file bin/browser-attach and
    bin/upstream_check.py use, so a worker's hand is one hand. None when the engine's bin/ is not next to this
    package (another project's instance pointing at a missing checkout)."""
    global _HAND
    if _HAND is None:
        path = CODE / "bin" / "humanize.py"
        if path.exists():
            spec = importlib.util.spec_from_file_location("browsie_humanize", path)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            _HAND = mod
        else:
            _HAND = False
    return _HAND or None


def _pace(c, identity: str | None = None) -> float:
    """Pause before an action on a site that scores behaviour (bin/humanize.py): the same bookkeeping as the pace
    between page loads, booked per site and per exit IP in the shared DB. Returns the seconds waited (0 on a site
    that does not watch, or when the hand is off)."""
    h = humanize()
    if not h or not h.enabled():
        return 0.0
    try:
        url = ((c.call("Runtime.evaluate", expression="location.href", returnByValue=True).get("result") or {}).get("value")) or ""
    except Exception:
        url = ""
    return h.pace_action(url, identity or os.environ.get("BROWSIE_IDENTITY", ""), os.environ.get("BROWSIE_EGRESS", ""))


def _post(key: str, url: str, body: dict) -> dict:
    req = urllib.request.Request(url, data=json.dumps(body).encode(),
                                 headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    try:
        r = json.load(urllib.request.urlopen(req, timeout=400))
    except OSError as exc:
        raise MediaError(f"OpenRouter : {exc}") from None
    if r.get("error"):
        raise MediaError(f"OpenRouter : {str(r['error'])[:300]}")
    return r


def _ref_url(p: Path) -> str:
    mime = "image/png" if p.suffix.lower() == ".png" else "image/jpeg"
    return f"data:{mime};base64,{base64.b64encode(read_nofollow(p)).decode()}"


def image_engine(wanted: str = "") -> tuple[str, str, str]:
    """(model, base URL or '', key or '') for an image: `wanted` (--model), else [use] image. A name that is an
    [engines.NAME] of type openai brings its model, address and key; anything else is a model id asked at API_BASE."""
    from . import engines
    wanted = wanted or engines.use("image")
    if not wanted:
        raise MediaError("image generation is " + engines.missing("image"))
    own = engines.entries().get(wanted)
    if not own or own["type"] != "openai":
        return wanted, "", ""
    return own["model"], own["base_url"].rstrip("/"), os.environ.get(own.get("api_key_env") or "", "")


def generate_image(key: str, prompt: str, model: str, aspect: str = "1:1",
                   refs: list[Path] | None = None, quality: str = QUALITY, base: str = API_BASE) -> tuple[bytes, str, float | None]:
    """(image bytes, extension, cost in $ as OpenRouter bills it). One image, one call; refs: reference images.
    GPT Image models use OpenRouter's images endpoint (with `quality`), the others chat/completions."""
    if "gpt-image" in model:
        body = {"model": model, "prompt": prompt, "quality": quality, "aspect_ratio": aspect, "n": 1}
        if refs:
            body["input_references"] = [{"type": "image_url", "image_url": {"url": _ref_url(p)}} for p in refs]
        r = _post(key, f"{base}/images", body)
        data = r.get("data") or []
        cost = (r.get("usage") or {}).get("cost")
        if not data or not data[0].get("b64_json"):
            raise MediaError(f"no image (cost {cost}): {json.dumps(r)[:300]}")
        img = base64.b64decode(data[0]["b64_json"])
        return img, "jpg" if img[:3] == b"\xff\xd8\xff" else "webp" if img[8:12] == b"WEBP" else "png", cost
    content = [{"type": "text", "text": prompt}]
    for p in refs or []:
        content.append({"type": "image_url", "image_url": {"url": _ref_url(p)}})
    r = _post(key, f"{base}/chat/completions",
              {"model": model, "modalities": ["image", "text"], "image_config": {"aspect_ratio": aspect},
               "messages": [{"role": "user", "content": content}], "usage": {"include": True}})
    choice = (r.get("choices") or [{}])[0]
    cost = (r.get("usage") or {}).get("cost")
    images = (choice.get("message") or {}).get("images") or []
    if not images:
        raise MediaError(f"no image (finish_reason {choice.get('finish_reason')}, cost {cost}): "
                         + str((choice.get("message") or {}).get("content") or "")[:300])
    url = images[0]["image_url"]["url"]
    m = re.match(r"^data:image/(\w+);base64,", url)
    if not m:
        raise MediaError("the image is not in the response")
    ext = {"jpeg": "jpg"}.get(m.group(1), m.group(1))
    return base64.b64decode(url[m.end():]), ext, cost


def files_dir(worker: str) -> Path:
    """The copy's /files on this machine. The terminal mounts /relay read-write: it could rename files/ and put a link
    to a folder of this machine in its place, so a host-side read or write there would land in that folder."""
    d = relay_dir(worker) / "files"
    if d.is_symlink():
        raise MediaError(f"{d} is a link (put there from the task's terminal?): refused")
    return d


def _regular(p: Path) -> bool:
    """A real file, not a symlink: the terminal writes /files with the host user's uid, so a link it plants there
    (`ln -s ~/.ssh/id_ed25519 /files/a.png`) would make a host-side read or write follow it."""
    try:
        return stat.S_ISREG(os.lstat(p).st_mode)
    except OSError:
        return False


def check_name(name: str) -> None:
    if not NAME.match(name):
        raise MediaError(f"file name refused: {name!r} (letters, digits, . _ -, a known extension)")


def own_file(worker: str, name: str) -> Path:
    """A real file of the worker's /files, by name (for `task result --attach` from a launched run)."""
    check_name(name)
    p = files_dir(worker) / name
    if not worker or not _regular(p):
        raise MediaError(f"no file {name!r} in the task's /files (a name, not a path)")
    return p


def read_nofollow(p: Path) -> bytes:
    """Read a file of /files; a link put there in the meantime is refused (ELOOP), never followed."""
    try:
        fd = os.open(p, os.O_RDONLY | os.O_NOFOLLOW)
    except OSError:
        raise MediaError(f"{p.name}: not a regular file") from None
    with os.fdopen(fd, "rb") as f:
        return f.read()


def write_new(dst: Path, data: bytes) -> None:
    """Write a file of /files without following a link planted in its place."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    if os.path.lexists(dst) and not _regular(dst):
        os.unlink(dst)
    # O_NONBLOCK: a fifo planted in between fails at once instead of holding the caller (and its lock) forever
    fd = os.open(dst, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW | os.O_NONBLOCK, 0o644)
    with os.fdopen(fd, "wb") as f:
        f.write(data)


def share_files(worker: str, browsers: list[str]) -> None:
    """A task with two browsers (egress.py) has one /files per browser: what is only in the other's is copied into this one's
    (real files with a plain name, never a link, never over a file already there)."""
    dst = files_dir(worker)
    for other in browsers:
        src = files_dir(other) if other != worker else None
        for p in sorted(src.iterdir()) if src and src.is_dir() else []:
            if NAME.match(p.name) and _regular(p) and not os.path.lexists(dst / p.name):
                write_new(dst / p.name, read_nofollow(p))


DOWNLOADS = "Downloads"   # /files/Downloads: where the browser of a task's copy saves a file (worker/entrypoint.sh)
MAX_DOWNLOAD = 200_000_000


def take_downloads(worker: str, task_files: Path, wait: float = 0, finish: float = 0) -> list[str]:
    """What the browser saved since the last look, moved out of /files/Downloads: kept with the task (`task_files`, what the
    conversation shows) and put in /files, where the task's terminal reads it. Returns the names. `wait`: seconds left to a
    download that has not started; `finish`: to one under way. The terminal can write there: the folder and each file are opened without
    following a link, as everywhere in /files, and a file it renames in the meantime is simply not there."""
    began, names = time.monotonic(), []
    while True:
        try:
            top = os.open(files_dir(worker), os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        except OSError:
            return names   # no /files: a profile's own browser, or a copy already gone
        try:
            try:
                d = os.open(DOWNLOADS, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=top)
            except OSError:
                found, d = [], None   # nothing was ever downloaded there, or a link put in its place
            else:
                found = sorted(os.listdir(d))
            partial = [n for n in found if n.endswith(".crdownload") or n.startswith(".")]   # Chrome starts with a hidden name
            moving = any(_moved(d, n) for n in partial)   # one Chrome holds back (a program it wants confirmed) stays for ever: not waited for
            for n in found if d is not None else []:
                if n in partial or n + ".crdownload" in partial:
                    continue
                name = _take(top, d, n, worker, task_files)
                if name and name not in names:
                    names.append(name)
        finally:
            if d is not None:
                os.close(d)
            os.close(top)
        if time.monotonic() - began >= (max(wait, finish) if moving else 0 if names else wait):
            return names
        time.sleep(0.3)


def _moved(d: int, n: str) -> bool:
    try:
        return time.time() - os.stat(n, dir_fd=d, follow_symlinks=False).st_mtime < 10
    except OSError:
        return False


def _take(top: int, d: int, n: str, worker: str, task_files: Path) -> str | None:
    try:
        fd = os.open(n, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=d)
    except OSError:
        return None
    with os.fdopen(fd, "rb") as f:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1 or not st.st_size:
            return None   # empty: the place Chrome keeps for the one under way
        if st.st_size > MAX_DOWNLOAD:   # said, not silent: the task's terminal still has it, as long as the browser lives
            os.rename(n, n, src_dir_fd=d, dst_dir_fd=top)
            return f"{n} (over {MAX_DOWNLOAD // 1_000_000} MB: only in /files, not kept with the task)"
        data = f.read()
    name = keep_file(n, data, worker, task_files)
    if name:
        try:
            os.unlink(n, dir_fd=d)
        except OSError:
            pass
    return name


def keep_file(n: str, data: bytes, worker: str, task_files: Path) -> str | None:
    """A file kept with the task and put in the worker's /files, under a plain name no other file has."""
    from . import outputs
    stem, dot, ext = re.sub(r"[^\w.-]+", "-", n).strip("-.").rpartition(".")
    stem, ext = (stem or ext or "file")[:70], ext if dot and re.fullmatch(r"[A-Za-z0-9]{1,8}", ext) else "bin"
    name, k = f"{stem}.{ext}", 1
    while (task_files / name).exists() and (task_files / name).read_bytes() != data:   # another file of the same name
        k += 1
        name = f"{stem}-{k}.{ext}"
    if not outputs.FILE.match(name):
        return None
    if not (task_files / name).exists():
        task_files.mkdir(parents=True, exist_ok=True)
        (task_files / name).write_bytes(data)
    write_new(files_dir(worker) / name, data)
    return name


def place(worker: str, name: str, task_files: Path) -> Path:
    """The file `name` in the worker's /files (a real file, never a link), copied there from the task's attachments
    if it is only there, or newer there (the user handed one of that name after the terminal made its own)."""
    check_name(name)
    dst = files_dir(worker) / name
    src = task_files / name
    if _regular(dst) and not (_regular(src) and os.lstat(src).st_mtime > os.lstat(dst).st_mtime):
        return dst
    if not _regular(src):
        raise MediaError(f"no file {name!r} in the task's files nor in /files")
    write_new(dst, read_nofollow(src))
    return dst


# Finds the page's file inputs, open shadow roots included (sites build their pickers as web components): the last
# one of the open dialog (X's modal composer over the home composer), else of the page. Among them, the last one whose
# `accept` takes the files' type wins over one that refuses it (Upwork's project gallery has an image, a video and a
# PDF input on one page: the last one is the PDF's, task 1135 on 2026-11-24). With `say`, the inputs that take the
# files are described instead, in the same order (the last one is the one filled): each by its own label, else by the
# words of the nearest block around it that has some and holds no other file input (#53: Odoo's product picture and its
# « Attach files » panel).
_INPUTS = """((names, say) => { const out = []; const walk = (root) => { root.querySelectorAll('*').forEach((el) => {
  if (el.tagName === 'INPUT' && el.type === 'file') out.push(el); if (el.shadowRoot) walk(el.shadowRoot); }); };
  walk(document); const dialogs = [...document.querySelectorAll('[role=dialog], dialog[open], [aria-modal=true]')]
  .filter((d) => d.getBoundingClientRect().width > 0); const mine = out.filter((e) => dialogs.some((d) => d.contains(e)));
  const pool = mine.length ? mine : out; const mime = {png: 'image/png', jpg: 'image/jpeg', jpeg: 'image/jpeg',
  gif: 'image/gif', webp: 'image/webp', mp4: 'video/mp4', mov: 'video/quicktime', webm: 'video/webm', m4v: 'video/x-m4v', avif: 'image/avif', heic: 'image/heic', heif: 'image/heif', svg: 'image/svg+xml', mp3: 'audio/mpeg', wav: 'audio/wav', m4a: 'audio/mp4', pdf:
  'application/pdf'}; const takes = (el, n) => { const acc = (el.accept || '').toLowerCase().split(',').map((a) =>
  a.trim()).filter(Boolean); if (!acc.length) return true; const ext = (n.split('.').pop() || '').toLowerCase();
  const m = mime[ext] || ''; return acc.some((a) => a === '.' + ext || a === m || (a.endsWith('/*') && m.startsWith(
  a.slice(0, -1)))); }; const ok = pool.filter((el) => (names || []).every((n) => takes(el, n)));
  if (!say) return (ok.length ? ok : pool).pop() || null;
  const up = (e) => e.parentElement || (e.getRootNode && e.getRootNode().host) || null;
  const holds = (box, e) => { for (; e; e = up(e)) if (e === box) return true; return false; };
  const q = 'button, [role=button], a, label, [aria-label], [title], img[alt]';
  const words = (els) => [...new Set(els.flatMap((e) => [e.getAttribute('aria-label'), e.getAttribute('title'),
  e.getAttribute('alt'), e.innerText]).map((v) => (v || '').replace(/\\s+/g, ' ').trim().slice(0, 60)).filter(Boolean))]
  .slice(0, 4); const said = (el) => { let w = words([el, ...(el.labels || [])]);
  for (let b = up(el); !w.length && b && b !== document.body && !out.some((o) => o !== el && holds(b, o)); b = up(b))
  w = words([b, ...b.querySelectorAll(q), ...(b.shadowRoot ? b.shadowRoot.querySelectorAll(q) : [])]);
  const id = el.name || el.id; return (w.join(' / ') || 'nothing written next to it') + (id ? ` (${id})` : ''); };
  return ok.map(said); })"""

# A visible control whose text, aria-label, title, id or name contains the label (case-insensitive), in the open
# dialog first (a composer over a feed full of « Photo » buttons); the exact label wins. Several candidates and no
# `nth`: refused with their number (issue #15: « Modifier » x3 on YouTube Studio, the file went to the watermark's
# field); `nth` picks the Nth in page order. Returned, not clicked: its own
# words are checked against FINAL first. No such control: an element without a role whose own text is exactly the
# label (TikTok Studio's « Afficher plus » is a bare div, issue #12), or an input whose value is (its schedule time
# « 00:50 » opens the time picker), the innermost one; when it names a switch or a
# checkbox (the only one in its row, up to 4 parents up: « Contenu généré par IA »), that switch.
_CONTROL = """((label, nth, strict) => { label = label.toLowerCase(); const seen = []; const walk = (root) => { root.querySelectorAll(
  'button, [role=button], a, label, input[type=file], [aria-label], [title]').forEach((el) => {
  const t = [el.innerText, el.getAttribute('aria-label'), el.getAttribute('title'), el.id, el.name].join(' ').toLowerCase();
  const r = el.getBoundingClientRect(); if (t.includes(label) && (r.width > 0 || el.type === 'file')) seen.push(el);
  }); root.querySelectorAll('*').forEach((el) => el.shadowRoot && walk(el.shadowRoot)); }; walk(document);
  if (!seen.length) { const bare = [...document.querySelectorAll('body *')].filter((el) => el.childElementCount <= 2 &&
  ((el.innerText || '').trim().toLowerCase() === label || (el.tagName === 'INPUT' && (el.value || '').trim()
  .toLowerCase() === label)) && el.getBoundingClientRect().width > 0); const el = bare.pop();
  if (el) { let box = el, sw = null; for (let k = 0; k < 4 && !sw && box; k++) { box = box.parentElement; const s = box
  && box.querySelectorAll('[role=switch], input[type=checkbox]'); if (s && s.length === 1) sw = s[0]; }
  if (sw && sw.tagName === 'INPUT' && sw.getBoundingClientRect().width < 2) sw = sw.parentElement; seen.push(sw || el); } }
  const dialogs = [...document.querySelectorAll('[role=dialog], dialog[open], [aria-modal=true]')].filter((d) =>
  d.getBoundingClientRect().width > 0); const inDialog = seen.filter((e) => dialogs.some((d) => d.contains(e)));
  const pool = inDialog.length ? inDialog : seen; const exact = pool.filter((e) => [e.innerText, e.getAttribute(
  'aria-label')].some((v) => (v || '').trim().toLowerCase() === label)); const cands = exact.length ? exact : pool;
  if (nth) return cands[nth - 1] || null; if (strict && cands.length > 1) return "AMBIGUOUS:" + cands.length;
  return cands[cands.length - 1] || null; })"""
# The words of the control and of the button or link around it (final_words.WORDS_JS, shared with `admin read --click`).
_WORDS = WORDS_JS
_PRESS = "function () { this.scrollIntoView({block: 'center', inline: 'center', behavior: 'instant'}); this.click(); }"
# Move the control to the middle of the view in one go, without animating the scroll: a long dropdown that scrolls
# with an animation has not finished when its box is read in the same call, so the point read there is the one from
# before the scroll (ticket #35, task 454, 2026-11-17: `admin click 454 "Anglais"` in YouTube Studio's language list
# pressed « Kinyarwanda », twice in a row). The position is read after the pause, in _HIT. `inline` too: a control at
# the right edge of a table wider than the window (TikTok Studio's rows at 1120 px, task 1434) is brought to the
# middle of the scroll container's width, not left flush against the edge.
_CENTER = "function () { this.scrollIntoView({block: 'center', inline: 'center', behavior: 'instant'}); return true; }"
SETTLE_S = 0.5

# Where a real mouse click at the control's centre lands, the page having settled: the control itself or something
# inside it, else whatever covers it would get the click (review of 2026-11-16: `--css '#backdrop'` under a « Send »
# button sent; ticket #35: a list that is still scrolling leaves the point on the row next to the one wanted). It
# descends into shadow roots and climbs back through their hosts, as _CONTROL and _NEAR search them. A centre still
# outside the window after the scroll (a container that cannot scroll that far) is `offscreen`: never a mouse click
# into the void. `near` finds the innermost text of a button: the button's own layer painted over that text (YouTube
# Studio « Upload », 2026-12-19) is still the control, so the check is made against the nearest button or link. A centre covered by something small
# (Facebook's « Partagez une idée » bubble over a Page's profile picture, 2026-12-19) leaves the rest of the control
# clickable: other points of it are tried, each one checked the same way and never on another button nested in it.
_HIT = """function () { const r = this.getBoundingClientRect();
  if (!(r.width > 0 && r.height > 0)) return null; const x = r.left + r.width / 2, y = r.top + r.height / 2;
  if (x < 0 || y < 0 || x >= innerWidth || y >= innerHeight) return {x, y, offscreen: true};
  const CONTROL = 'button, [role=button], a';
  const self = (this.closest && this.closest('button, [role=button], a')) || this;
  const at = (px, py) => { let hit = document.elementFromPoint(px, py);
    while (hit && hit.shadowRoot) { const inner = hit.shadowRoot.elementFromPoint(px, py); if (!inner || inner === hit) break; hit = inner; }
    return hit; };
  const within = (root, n) => { for (; n; n = n.parentNode || n.host || null) if (n === root) return true; return false; };
  const hit = at(x, y), kin = !!hit && !!self.parentElement && within(self.parentElement, hit);
  if (hit && within(self, hit)) return {x, y, inside: true, kin};
  for (const fy of [0.5, 0.75, 0.25, 0.9, 0.1]) for (const fx of [0.5, 0.75, 0.25, 0.9, 0.1]) {
    const px = r.left + r.width * fx, py = r.top + r.height * fy;
    if (px < 0 || py < 0 || px >= innerWidth || py >= innerHeight) continue;
    const other = at(px, py), owner = other && other.closest && other.closest(CONTROL);
    if (other && within(self, other) && (!owner || owner === self || !within(self, owner)))
      return {x: px, y: py, inside: true, kin}; }
  return {x, y, inside: false, kin: kin}; }"""


def _settle(c, oid: str) -> dict | None:
    """Scroll the control into view, wait for the page to stop moving, then read where its centre is and what sits
    at that point (None: the control has no box on screen)."""
    c.call("Runtime.callFunctionOn", objectId=oid, functionDeclaration=_CENTER, returnByValue=True)
    time.sleep(SETTLE_S)
    return (c.call("Runtime.callFunctionOn", objectId=oid, functionDeclaration=_HIT, returnByValue=True)
            .get("result") or {}).get("value")


def _mouse_at(c, x: float, y: float) -> None:
    h = humanize()
    if h and h.enabled():
        # the cursor walks to the control instead of appearing on it (bin/humanize.py)
        h.move_cursor(lambda method, session_id=None, **p: c.call(method, **p), None, x, y)
    else:
        c.call("Input.dispatchMouseEvent", type="mouseMoved", x=x, y=y, button="none", clickCount=0)
    for kind in ("mousePressed", "mouseReleased"):
        c.call("Input.dispatchMouseEvent", type=kind, x=x, y=y, button="left", clickCount=1)


def _mouse_click(c, oid: str, what: str = "the control") -> None:
    """Click at the control's centre with the mouse (X's « + » and other React controls ignore a script's .click():
    task 114, 2026-10-10). A control without a box, or whose centre stays outside the window, gets the script click.
    When the point no longer lands on it, the page moved or something covers it: nothing is clicked and the command
    says so (#35)."""
    hit = _settle(c, oid)
    if not hit or hit.get("offscreen"):
        c.call("Runtime.callFunctionOn", objectId=oid, functionDeclaration=_PRESS, userGesture=True)
        return
    if not hit.get("inside"):
        # a radio, checkbox or switch drawn over its own hidden input (TikTok Studio « Maintenant », « Contenu généré
        # par IA »): the point lands on its sibling in the same parent, as in the click by selector below (2026-12-06,
        # tasks 1764-1765: refused since #123)
        box = (c.call("Runtime.callFunctionOn", objectId=oid, functionDeclaration=_IS_BOX, returnByValue=True)
               .get("result") or {}).get("value")
        if not (box and hit.get("kin")):
            raise MediaError(f"{what} is covered where the click would land: nothing clicked")
    _mouse_at(c, hit["x"], hit["y"])

# Several controls with the same label (« Use » on every row of TikTok's sound list, « Modifier » x3 on YouTube Studio,
# issue #15): with `near`, the one whose smallest ancestor holding the text `near` is the smallest (its own row).
# Spaces are compared collapsed (\s covers U+00A0 and U+202F): a French phone keyboard puts a no-break space before
# », ?, ! and :, while the caller's text has a plain one (2026-11-20: « C\u00a0»était… » never matched, 3 sends refused).
# If the ancestor retained for the best candidate still contains several candidates, `near` does not isolate a row.
_NEAR = """((label, near) => { const flat = (v) => (v || '').replace(/\\s+/g, ' ').trim().toLowerCase(); label = flat(label);
  near = flat(near); const seen = []; const walk = (root) => {
  root.querySelectorAll('button, [role=button], a, [aria-label], [title], div, span').forEach((el) => { const own = [
  el.innerText, el.getAttribute('aria-label'), el.getAttribute('title')].map(flat);
  if (own.includes(label) && el.getBoundingClientRect().width > 0 && ![...el.children].some((k) => flat(k.innerText)
  === label)) seen.push(el); }); root.querySelectorAll('*').forEach((el) => el.shadowRoot &&
  walk(el.shadowRoot)); }; walk(document); let best = null, bestBox = null, size = Infinity; for (const el of seen) { let box = el;
  while (box && !flat(box.innerText).includes(near)) box = box.parentElement; if (!box) continue;
  const n = (box.innerText || '').length; if (n < size) { size = n; best = el; bestBox = box; } }
  if (bestBox) { const count = seen.filter((other) => { let box = other;
    while (box && box !== bestBox) box = box.parentElement || (box.getRootNode && box.getRootNode().host) || null;
    return box === bestBox; }).length; if (count > 1) return null; } return best; })"""


def _not_found(label: str, near: str | None) -> "MediaError":
    """The label matched no control. Some sites paint an icon button's name only as a tooltip, shown on hover: it is in no
    attribute of the page, so no label finds it (TikTok Studio's row actions, task 1434): say so and name the way out."""
    return MediaError(f"no visible button “{label}”" + (f" near “{near}”" if near else "") + " in the page (the label is looked for "
                      "in a control's text, aria-label, title, id and name: an icon whose name shows only as a tooltip has none; "
                      "`admin page N`, then --css 'selector' [--near \"text of its row\"] for that control)")


# A table that scrolls sideways may draw a cell only once it is in view (a virtualized grid): the button at the end of a
# row is then not in the page to be found (#57). `step` K shows the K-th screenful of every such box (true while one had
# more to show); null puts each back where it was.
_SIDEWAYS = """((step) => { const T = 'table, [role=table], [role=grid], [role=treegrid]'; let moved = false;
  const walk = (root) => root.querySelectorAll('*').forEach((e) => { if (e.shadowRoot) walk(e.shadowRoot);
  const max = e.scrollWidth - e.clientWidth, style = max > 1 && getComputedStyle(e);
  if (!style || !(e === document.scrollingElement || /auto|scroll/.test(style.overflowX)) ||
  !(e.closest(T) || e.querySelector(T))) return; const side = style.direction === 'rtl' ? -1 : 1;
  const go = (left) => e.scrollTo({left, behavior: 'instant'});
  if (step === null) { if (e.__browsieLeft !== undefined) go(e.__browsieLeft); delete e.__browsieLeft; return; }
  if (e.__browsieLeft === undefined) e.__browsieLeft = e.scrollLeft; const stride = Math.max(e.clientWidth * .8, 1);
  if (step === 0 || (step - 1) * stride < max) { go(side * Math.min(step * stride, max)); moved = true; } });
  walk(document); return moved; })"""
SIDEWAYS_STEPS = 20


def _look_sideways(c, find) -> "str | None":
    """The objectId `find()` gives; when the page holds no such control, looked for again as its sideways tables are
    scrolled across (#57). Nothing found: they go back where they were."""
    def show(step):
        return (c.call("Runtime.evaluate", expression=f"{_SIDEWAYS}({json.dumps(step)})", returnByValue=True)
                .get("result") or {}).get("value")
    oid = find()
    if oid:
        return oid
    for step in range(SIDEWAYS_STEPS):
        if show(step) is not True:
            break
        time.sleep(SETTLE_S)
        oid = find()
        if oid:
            return oid
    show(None)
    return None


def _labelled(c, label: str, near: str | None = None, nth: int | None = None, strict: bool = True) -> "str | None":
    """The control labelled `label` (with `near`: the one in the row holding that text), sideways tables included."""
    def find():
        if near:
            expr = f"{_NEAR}({json.dumps(label)}, {json.dumps(near)})"
            return (c.call("Runtime.evaluate", expression=expr).get("result") or {}).get("objectId")
        return _control_oid(c, label, nth, strict)
    return _look_sideways(c, find)


def _control_oid(c, label: str, nth: int | None = None, strict: bool = True) -> "str | None":
    """The objectId of the control labelled `label` (#15): `nth` picks the Nth in page order; several candidates and no
    `nth`: nothing chosen, the command says how many there are and how to aim (`--near`, `--nth`). `strict: False` (the
    `--final` click) keeps the old behaviour: the last one is taken."""
    res = (c.call("Runtime.evaluate", expression=f"{_CONTROL}({json.dumps(label)}, {json.dumps(nth)}, "
                                     f"{json.dumps(strict)})").get("result") or {})
    val = res.get("value")
    if isinstance(val, str) and val.startswith("AMBIGUOUS:"):
        n = val.split(":", 1)[1]
        raise MediaError(f"{n} controls “{label}” on the page: give --near “text of the section” or --nth N "
                         "(the Nth in page order)")
    return res.get("objectId")


def _guard_bypassed(c, words: str) -> None:
    """Approvals are bypassed and this control sends something: not an approval, but never the « Post » button that replaced
    an X « Edit post » (#176). Judged on the control's own words, whatever label or selector found it."""
    if bypass() and says_final(words):
        why = x_edit_refusal((c.call("Runtime.evaluate", expression=_X_STATE, returnByValue=True).get("result") or {}).get("value"))
        if why:
            raise MediaError(why)


def _press(c, label: str, near: str | None = None, nth: int | None = None) -> None:
    """Find the control labelled `label` (with `near`: the one in the row holding that text), refuse it if it or its
    label is a final click, else click it as a user."""
    if is_final(label):
        raise MediaError(f"« {label} » est le clic final de l'utilisateur : passe la tâche en a_valider")
    oid = _labelled(c, label, near, nth)
    if not oid:
        raise _not_found(label, near)
    words = (c.call("Runtime.callFunctionOn", objectId=oid, functionDeclaration=_WORDS, returnByValue=True)
             .get("result") or {}).get("value") or ""
    words = control_words(words)   # « tweetButton » says « tweet »
    if is_final(words):
        raise MediaError(f"« {label} » désigne « {' '.join(words.split())[:60]} », un clic final de l'utilisateur : "
                         "passe la tâche en a_valider")
    _guard_bypassed(c, words)
    _mouse_click(c, oid, f"“{label}”")


# Where a field is on the screen, for « Watch live »: towards its right end, off the words. A file input is often hidden: the first
# block around it that shows stands for it.
_SEAT = """function () { let e = this, r = e.getBoundingClientRect();
  while (r.width < 8 || r.height < 8) { e = e.parentElement || (e.getRootNode().host ?? null); if (!e) return null; r = e.getBoundingClientRect(); }
  return [r.left + r.width * .8, r.top + r.height / 2]; }"""


def _show_hand(c, oid: str) -> None:
    """« Watch live »: a field filled, a list set or a file dropped without a mouse press says where it is too, or the ball stays
    where the last click left it. Best effort: a page that does not answer changes nothing to the gesture."""
    from . import cdp
    if not cdp.FEED:
        return
    try:
        at = (c.call("Runtime.callFunctionOn", objectId=oid, functionDeclaration=_SEAT, returnByValue=True).get("result") or {}).get("value")
    except OSError:
        return
    if at:
        cdp.FEED.say("at", c.target, x=at[0], y=at[1])


def upload(port: int, target: str, paths: list[str], click: str | None = None, shot: Path | None = None,
           near: str | None = None, nth: int | None = None) -> dict:
    """Put files (paths as the BROWSER sees them: /files/...) into the page `target`. With `click`, click the control
    with that label and fill the file chooser it opens (intercepted: no dialog on the Neko screen; with `near` or
    `nth`, one control among several with that label, #15); else fill the page's last file input that accepts the
    files' type, and when several accept it, name the one used (`input`) and the others (`other_inputs`, #53). Returns
    what was done; a screenshot of the page after, if `shot`."""
    from .cdp import CDP
    c = CDP(port, timeout=20, target=target)
    try:
        _pace(c)   # dropping files on a site that counts actions is an action
        c.call("Page.enable")
        c.call("DOM.enable")
        several = {}
        if click:
            c.watch.add("Page.fileChooserOpened")
            c.call("Page.setInterceptFileChooserDialog", enabled=True)
            _press(c, click, near, nth)
            opened = c.wait("Page.fileChooserOpened", 10)
            c.call("DOM.setFileInputFiles", files=paths, backendNodeId=opened["backendNodeId"])
            how = f"file chooser opened by “{click}”" + (f" near “{near}”" if near else "") + (f" number {nth}" if nth else "")
        else:
            names = json.dumps([p.rsplit('/', 1)[-1] for p in paths])
            r = c.call("Runtime.evaluate", expression=f"{_INPUTS}({names})")
            oid = (r.get("result") or {}).get("objectId")
            if not oid:
                raise MediaError("no file input in the page: give --click with the label of the button that adds a file")
            # read before the files go in: the page may redraw its pickers once it has them
            said = (c.call("Runtime.evaluate", expression=f"{_INPUTS}({names}, true)", returnByValue=True)
                    .get("result") or {}).get("value")
            _show_hand(c, oid)
            c.call("DOM.setFileInputFiles", files=paths, objectId=oid)
            how = "the page's file input"
            if isinstance(said, list) and len(said) > 1:
                how += f", the last of {len(said)} that take these files"
                several = {"input": said[-1], "other_inputs": said[:-1],
                           "choose": "meant for one of other_inputs? upload again with --click and the words of its button"}
        time.sleep(1.5)   # the site reads the file and draws its preview
        out = {"files": paths, "how": how, **several,
               "url": (c.call("Runtime.evaluate", expression="location.href", returnByValue=True).get("result") or {}).get("value")}
        if shot:
            shot.parent.mkdir(parents=True, exist_ok=True)
            data = c.call("Page.captureScreenshot", format="jpeg", quality=70)["data"]
            shot.write_bytes(base64.b64decode(data))
            out["shot"] = str(shot)
        return out
    finally:
        if click:
            try:
                c.call("Page.setInterceptFileChooserDialog", enabled=False)
            except OSError:
                pass
        c.close()


# The field to type into, in the open dialog first (X's /compose/post is a modal composer over the home page's own
# composer, same « Post text » label: task 114 typed and uploaded into the one behind, the user saw an empty modal).
# With a label: a visible editable element whose aria-label, placeholder, title or data-placeholder (its own or a
# child's: rich editors put it on their first paragraph) or text contains it. Without: the focused editable element
# (if in the dialog when one is open), else the best one: a rich editor or a textarea before a one-line input, the
# last of a kind.
# The fields of a page, one list shared by `admin type`, `admin select` and `admin page --fields` so that `#N` means the same
# everywhere: every visible editable element and every native <select>, in document order, open shadow roots included.
# `every` is that numbered list, `all` the editable ones only (a <select> is never what `admin type` picks by label).
# Open shadow roots (OVHcloud's ODS components, 2026-12: `ods-select` wrapping a tom-select <select>, `ods-combobox`): the walk
# enters them, a control climbs back out through its hosts (`up`), a hidden tom-select <select> is as visible as its wrapper,
# and an `ods-combobox` is a list like a <select> (its `ods-combobox-item` children are its options).
_HELP = """const up = (e) => e.parentElement || (e.getRootNode && e.getRootNode().host) || null;
  const isCombo = (el) => el.localName === 'ods-combobox'; const isSel = (el) => el.tagName === 'SELECT' || isCombo(el);
  const optionsOf = (e) => e.tagName === 'SELECT' ? [...e.options] : [...e.querySelectorAll('ods-combobox-item')];
  const text = (o) => (o.label || o.text || (o.textContent || '').replace(/\\s+/g, ' ') || '').trim();
  const selLabel = (e) => { if (isCombo(e)) { const v = String(e.value == null ? '' : e.value);
  const o = optionsOf(e).find((x) => x.getAttribute('value') === v); if (o) return text(o);
  const i = e.shadowRoot && e.shadowRoot.querySelector('input'); return i ? i.value : ''; }
  const o = e.options[e.selectedIndex]; return o ? text(o) : ''; };
  const within = (d, e) => { for (let x = e; x; x = up(x)) if (x === d) return true; return false; };
  const hostWords = (e) => { const w = []; for (let h = e.getRootNode && e.getRootNode().host; h; h = h.getRootNode().host) w.push(
  h.getAttribute('aria-label'), h.getAttribute('label'), h.getAttribute('name'), h.getAttribute('placeholder'), h.title); return w; };"""
_LIST = _HELP + """ const ok = (el) => { let r = el.getBoundingClientRect(); if (!(r.width > 0 && r.height > 0) && el.tomselect && el.tomselect.wrapper)
  r = el.tomselect.wrapper.getBoundingClientRect(); return r.width > 0 && r.height > 0 && !el.disabled && !el.readOnly &&
  !(el.tagName === 'SELECT' && el.matches(':disabled')); }; const editable = (el) => el.isContentEditable ||
  el.tagName === 'TEXTAREA' || (el.tagName === 'INPUT' && !['file', 'checkbox', 'radio', 'button', 'submit', 'hidden',
  'image', 'reset', 'range', 'color'].includes(el.type));
  const every = []; const walk = (root) => { root.querySelectorAll('*').forEach((el) => { const h = el.getRootNode().host;
  const inner = editable(el) && ((h && isCombo(h)) || (el.closest && el.closest('.ts-wrapper')));
  if (((editable(el) && !inner) || isSel(el)) && ok(el) && !(el.parentElement && el.parentElement.isContentEditable)) every.push(el);
  if (el.shadowRoot) walk(el.shadowRoot); }); }; walk(document); const all = every.filter((e) => !isSel(e));"""
_FIELD = ("((label, nth) => { label = (label || '').toLowerCase(); " + _LIST + """
  const words = (e) => [e.getAttribute('aria-label'), e.placeholder, e.title, e.getAttribute('data-placeholder'),
  e.getAttribute('aria-placeholder'), ...[...e.querySelectorAll('[data-placeholder], [aria-placeholder]')].map((c) =>
  c.getAttribute('data-placeholder') || c.getAttribute('aria-placeholder')), e.innerText, ...[...(e.labels || [])].map((l) =>
  l.innerText), e.name, e.id].join(' ').toLowerCase();
  const rank = (e) => e.isContentEditable || e.getAttribute('role') === 'textbox' ? 2 : e.tagName === 'TEXTAREA' ? 1 : 0;
  const dialogs = [...document.querySelectorAll('[role=dialog], dialog[open], [aria-modal=true]')].filter(ok);
  const inDialog = (e) => dialogs.some((d) => d.contains(e)); const scope = dialogs.length ? all.filter(inDialog) : all;
  const pool = scope.length ? scope : all;
  let el = null; const pos = /^#(\\d+)$/.exec(label); if (pos) { el = every[+pos[1] - 1] || null; } else if (label && nth) { el = (pool.filter((e) => words(e).includes(label)).length ? pool : all).filter((e) =>
  words(e).includes(label))[nth - 1] || null; } else if (label) { el = pool.filter((e) => words(e).includes(label)).pop() || all.filter((e) =>
  words(e).includes(label)).pop(); } else {
  const f = document.activeElement; if (f && editable(f) && ok(f) && (!scope.length || inDialog(f))) el = f; else {
  const best = Math.max(-1, ...pool.map(rank)); el = pool.filter((e) => rank(e) === best).pop(); } }
  if (el) el.scrollIntoView({block: 'center'}); return el || null; })""")
_CARET_END = """function () { this.click(); if (this.isContentEditable) { const s = getSelection(); s.selectAllChildren(this);
  s.collapseToEnd(); } else if (this.setSelectionRange) { this.setSelectionRange(this.value.length, this.value.length); } }"""
# --replace: select what the field holds; the Backspace that follows clears it as a person would (TikTok Studio puts
# the video's file name in its description, task 270).
_SELECT_ALL = """function () { this.click(); if (this.isContentEditable) { getSelection().selectAllChildren(this); }
  else if (this.select) { this.select(); } }"""
_BACKSPACE = {"key": "Backspace", "code": "Backspace", "windowsVirtualKeyCode": 8, "nativeVirtualKeyCode": 8}
# A new line where the caret is: the Enter key itself, as a person presses it. execCommand('insertParagraph') is not
# enough: Reddit's composer (Lexical, in a shadow root) ignores it and glued every line together (task 109).
_ENTER = {"key": "Enter", "code": "Enter", "windowsVirtualKeyCode": 13, "nativeVirtualKeyCode": 13}
# Shift is modifier 8 in CDP (Input.dispatchKeyEvent).
_ENTER_SHIFT = dict(_ENTER, modifiers=8)
# A chat box where Enter SENDS (TikTok's DM « Envoyer un message… », Messenger, #26): a contenteditable whose placeholder
# or aria-label says « message »/« envoyer »/« send »…, or a role=textbox inside a form holding a send button. There a
# plain Enter sends the message without any click, so its line breaks are typed with Shift+Enter instead.
_ENTER_SEND = """function () {
  if (!this.isContentEditable && !/^(INPUT|TEXTAREA)$/.test(this.tagName)) return false;
  const words = [this.getAttribute('placeholder'), this.getAttribute('aria-label'), this.getAttribute('data-placeholder'),
    this.title].join(' ').toLowerCase();
  if (this.tagName === 'INPUT' && (this.type === 'search' || /search|recherch|filter|filtr/.test(words))) return false;
  if (/message|envoyer|send|reply|r[eé]pondre|chat|discussion|\\bdm\\b/.test(words)) return true;
  const form = this.closest('form');
  if (form && this.getAttribute('role') === 'textbox') {
    return [...form.querySelectorAll('button, [role=button], input[type=submit]')].some((b) =>
      /^(send|envoyer|post|publier|reply|r[eé]pondre|message|chat)/i.test(((b.innerText || '').trim() ||
      b.getAttribute('aria-label') || '').trim()));
  }
  return false;
}"""


# Enter in a one-line field presses the first submit button of its form: the words of that button (WORDS_JS), for the same rule as a
# click on it. null: no form, a search, or a form that only asks for a page (GET). A POST form with no button: `post`.
_ENTER_FORM = "function () { const wordsOf = " + WORDS_JS + """;
  const form = this.form || this.closest('form'); if (!form || this.tagName === 'TEXTAREA') return null;
  const how = (form.getAttribute('method') || '').toLowerCase();
  if (this.type === 'search' || /search|recherch/i.test([form.getAttribute('action'), form.getAttribute('role'), this.getAttribute('role')].join(' ')) ||
    form.closest('search, [role=search]') || how === 'get') return null;
  const b = [...form.elements, ...form.querySelectorAll('input[type=image]')].find((e) => /^(submit|image)$/.test(e.type));
  return {words: b ? wordsOf.call(b) : '', label: b ? (b.innerText || b.value || b.getAttribute('aria-label') || '').trim().slice(0, 40) : '',
    post: how === 'post'}; }"""


# Does the field (or a descendant) hold the focus? If not and the focus sits in a dialog that does not contain the field
# (X's « Heads up » modal over « Edit post »: activeElement = its « Read more » link, task 1866, #176), say which dialog:
# its visible text and its buttons, so the caller can close it with `admin click`. Also leaves a marker in the tab when
# X's « Edit post » header is on screen (see _X_STATE).
_FOCUS_CHECK = """function () { let a = document.activeElement; while (a && a.shadowRoot && a.shadowRoot.activeElement) a = a.shadowRoot.activeElement;
  if (a && (this === a || this.contains(a))) return {ok: true};
  const vis = (e) => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
  const d = a && a.closest ? a.closest('[role=dialog], dialog[open], [aria-modal=true], [data-testid=sheetDialog]') : null;
  if (!d || d.contains(this) || !vis(d)) return {ok: false, dialog: null};
  const buttons = [...d.querySelectorAll('button, [role=button], a[role=button]')].filter(vis).map((b) =>
  (b.innerText || b.getAttribute('aria-label') || '').trim()).filter(Boolean);
  return {ok: false, dialog: (d.innerText || '').trim().replace(/\\s+/g, ' ').slice(0, 300), buttons: [...new Set(buttons)].slice(0, 8)}; }"""


def _focus_refusal(info: dict) -> str | None:
    """The refusal for a field that does not hold the focus because a dialog above it does (None: nothing to refuse)."""
    if not info or info.get("ok") or not info.get("dialog"):
        return None
    btns = ", ".join(f"“{b}”" for b in info.get("buttons") or []) or "none"
    return (f"a dialog layered above the field holds the focus, so the keys would never reach it: “{info['dialog']}” "
            f"(buttons: {btns}). Close it with `admin click` on the right button (never press Escape: on X it also closes "
            "the edit), then type again")


# X's edit flow (#176). While the « Edit post » header is on screen the tab is marked (sessionStorage survives the
# fall back to a fresh composer); `_X_STATE` reads the header, the send button's words and that marker.
_X_MARK = """(() => { try { const d = [...document.querySelectorAll('[role=dialog]')].filter((e) => e.getBoundingClientRect().width > 0);
  if (d.some((e) => /^\\s*edit post\\b/i.test(e.innerText || ''))) sessionStorage.setItem('browsie_x_edit', '1'); } catch (e) {} })()"""
_X_STATE = """(() => { const b = [...document.querySelectorAll('[data-testid=tweetButton], [data-testid=tweetButtonInline]')].filter((e) =>
  e.getBoundingClientRect().width > 0).pop(); if (!b) return null; const d = [...document.querySelectorAll('[role=dialog]')].filter((e) =>
  e.getBoundingClientRect().width > 0); let marked = false; try { marked = sessionStorage.getItem('browsie_x_edit') === '1'; } catch (e) {}
  return {button: (b.innerText || '').trim(), edit: d.some((e) => /^\\s*edit post\\b/i.test(e.innerText || '')), marked}; })()"""


def x_edit_refusal(state: dict | None) -> str | None:
    """The refusal for a final click on X's composer opened as « Edit post » whose button now says « Post » instead of
    « Update »: the dialog fell back to a fresh composer and the click would publish a NEW post (#176)."""
    if not state or not (state.get("edit") or state.get("marked")):
        return None
    if (state.get("button") or "").strip().lower() == "post":
        return ("this X page was opened as « Edit post » but the send button now says « Post » (not « Update »): a fresh "
                "composer replaced the edit and the click would publish a NEW post. Nothing clicked: reopen « Edit post »")
    return None


def type_text(port: int, target: str, text: str, label: str | None = None, shot: Path | None = None,
              replace: bool = False, nth: int | None = None, enter: bool = False, keys: bool = False, hold: bool = False) -> dict:
    """Type `text` exactly (no model) into a field of the page `target`, at the end of what it holds (or in its place
    with `replace`): up to TYPE_CHARS_MAX characters typed key by key (bin/humanize.py), the rest pasted, one
    insertText per line. `keys`: every character as a real key press whatever the humanize setting, for fields that
    ignore inserted text (the hour and minute boxes of Meta Business Suite's scheduler). `hold`: the last click is the
    user's, so `enter` is refused, before anything is typed, in a message box where that key sends."""
    from .cdp import CDP
    c = CDP(port, timeout=20, target=target)
    try:
        waited = _pace(c)   # a person does not start writing on X right after opening the composer
        oid = (c.call("Runtime.evaluate", expression=f"{_FIELD}({json.dumps(label)}, {json.dumps(nth)})",
                      userGesture=True).get("result") or {}).get("objectId")
        if not oid:
            raise MediaError(f"no editable field{f' “{label}”' if label else ''}{f' number {nth}' if nth else ''} in the page")
        tag = (c.call("Runtime.callFunctionOn", objectId=oid, functionDeclaration="function () { return this.tagName; }",
                      returnByValue=True).get("result") or {}).get("value")
        if tag == "SELECT":   # `#N` counts lists too (page --fields): typing into one would do nothing
            raise MediaError(f"the field{f' “{label}”' if label else ''} is a list (<select>): choose its option with "
                             "`admin select N \"<field>\" \"<option label>\"`")
        try:
            c.call("DOM.focus", objectId=oid)   # el.focus() from a script leaves the body focused in a background tab
        except OSError:
            raise MediaError("the field found does not take focus: give --field with its label or its placeholder text") from None
        info = (c.call("Runtime.callFunctionOn", objectId=oid, functionDeclaration=_FOCUS_CHECK, returnByValue=True)
                .get("result") or {}).get("value")
        c.call("Runtime.evaluate", expression=_X_MARK)   # before the refusal: the modal case is the edit's
        why = _focus_refusal(info)
        if why:
            raise MediaError(why)
        if tag == "INPUT" and "\n" in text:   # Enter in a one-line field submits its form
            raise MediaError(f"the field{f' “{label}”' if label else ''} is a single line: use a text without line breaks")
        enter_key = _ENTER
        if "\n" in text or (enter and hold):   # a chat box where Enter sends (#26): its line breaks go as Shift+Enter, never as a send
            if (c.call("Runtime.callFunctionOn", objectId=oid, functionDeclaration=_ENTER_SEND,
                       returnByValue=True).get("result") or {}).get("value"):
                if enter and hold:
                    raise MediaError("Enter sends in this box, and sending is the user's final click: type without --enter, then `a_valider`")
                enter_key = _ENTER_SHIFT
        if enter and hold:
            form = (c.call("Runtime.callFunctionOn", objectId=oid, functionDeclaration=_ENTER_FORM, returnByValue=True).get("result") or {}).get("value")
            if form and (is_final(control_words(form["words"])) or (form["post"] and not form["words"])):
                raise MediaError(f"Enter sends this form{f' (“{form["label"]}”)' if form['label'] else ''}, and sending is the user's final click: "
                                 "type without --enter, then `a_valider`")
        _show_hand(c, oid)
        if replace:
            c.call("Runtime.callFunctionOn", objectId=oid, functionDeclaration=_SELECT_ALL, userGesture=True)
            c.call("Input.dispatchKeyEvent", type="keyDown", **_BACKSPACE)
            c.call("Input.dispatchKeyEvent", type="keyUp", **_BACKSPACE)
            time.sleep(0.3)
            # A search input whose click opens a suggestion list loses the selection (Upwork's city field kept
            # « Argenteuil » and got « ArgenteuilParis », 2026-11-24): erase what is left key by key from the end.
            left = len((c.call("Runtime.callFunctionOn", objectId=oid, functionDeclaration=_FIELD_TEXT,
                                returnByValue=True).get("result") or {}).get("value") or "")
            if left:
                c.call("Runtime.callFunctionOn", objectId=oid, functionDeclaration=_CARET_END, userGesture=True)
                for _ in range(min(left, 2000)):
                    c.call("Input.dispatchKeyEvent", type="keyDown", **_BACKSPACE)
                    c.call("Input.dispatchKeyEvent", type="keyUp", **_BACKSPACE)
                time.sleep(0.3)
            rest = (c.call("Runtime.callFunctionOn", objectId=oid, functionDeclaration=_FIELD_TEXT,
                           returnByValue=True).get("result") or {}).get("value") or ""
            if left and rest.strip():   # still not empty: a layer holds the keys, typing would append (#176)
                raise MediaError("--replace could not empty the field (it still holds text): nothing typed, the text would "
                                 "have been appended. Check that no dialog or overlay holds the keyboard (`admin page N`)")
        c.call("Runtime.callFunctionOn", objectId=oid, functionDeclaration=_CARET_END, userGesture=True)
        h = humanize()
        typed = lambda method, session_id=None, **p: c.call(method, **p)
        for i, line in enumerate(text.split("\n")):
            if i:
                c.call("Input.dispatchKeyEvent", type="keyDown", text="\r", unmodifiedText="\r", **enter_key)
                c.call("Input.dispatchKeyEvent", type="keyUp", **enter_key)
            if line:
                if keys and not h:
                    raise MediaError("--keys needs bin/humanize.py (the key press helper), not found")
                if h and (keys or h.enabled()) and 0 < len(line) <= h.TYPE_CHARS_MAX:
                    # a post, a comment: typed key by key at a typing speed, not pasted in one call
                    for ch, ms in h.keystrokes(line):
                        h.key(typed, None, ch)
                        time.sleep(ms)
                else:
                    c.call("Input.insertText", text=line)
        if enter:   # commits a tag or a search the site only takes on Enter (Upwork's free search tags)
            time.sleep(0.4)
            c.call("Input.dispatchKeyEvent", type="keyDown", text="\r", unmodifiedText="\r", **_ENTER)
            c.call("Input.dispatchKeyEvent", type="keyUp", **_ENTER)
        time.sleep(0.5)
        out = {"chars": len(text), "field": label or "active field"}
        if waited:
            out["waited_ms"] = round(waited * 1000)
        if shot:
            shot.parent.mkdir(parents=True, exist_ok=True)
            shot.write_bytes(base64.b64decode(c.call("Page.captureScreenshot", format="jpeg", quality=70)["data"]))
            out["shot"] = str(shot)
        return out
    finally:
        c.close()


# A radio option whose label is exactly `label` (case-insensitive): an input[type=radio] or [role=radio], named by its
# own aria-label, its <label>, or the text of its row (the smallest parent holding no other radio). Only radios are
# returned, never a button: choosing an option publishes nothing, so `admin click --option` may pick « Programmer »
# under TikTok Studio's « Quand publier » while its final button « Programmer » stays the human's. A hidden input
# (custom radio drawn by CSS) gives its visible row instead.
_RADIO = """((label) => { label = label.toLowerCase(); const radios = []; const walk = (root) => { root.querySelectorAll(
  'input[type=radio], [role=radio]').forEach((el) => radios.push(el)); root.querySelectorAll('*').forEach((el) =>
  el.shadowRoot && walk(el.shadowRoot)); }; walk(document); const names = (el) => { const out = [el.getAttribute(
  'aria-label')]; (el.labels ? [...el.labels] : []).forEach((l) => out.push(l.innerText)); let row = el;
  for (let k = 0; k < 4 && row.parentElement; k++) { const up = row.parentElement; if (up.querySelectorAll(
  'input[type=radio], [role=radio]').length > 1) break; row = up; } out.push(row.innerText); return [out, row]; };
  for (const el of radios) { const [out, row] = names(el); if (out.some((v) => (v || '').trim().toLowerCase() === label)) {
  const r = el.getBoundingClientRect(); return r.width >= 2 && r.height >= 2 ? el : row; } } return null; })"""


def choose(port: int, target: str, label: str, shot: Path | None = None) -> dict:
    """Pick the radio option labelled exactly `label` in the page `target` (« Programmer » under « Quand publier »).
    Only a radio is ever pressed (_RADIO returns nothing else): the final button with the same words stays refused."""
    from .cdp import CDP
    c = CDP(port, timeout=20, target=target)
    try:
        oid = (c.call("Runtime.evaluate", expression=f"{_RADIO}({json.dumps(label)})").get("result") or {}).get("objectId")
        if not oid:
            raise MediaError(f"no option (radio button) “{label}” in the page")
        _pace(c)   # a radio on TikTok Studio is still an action on a site that counts them
        _mouse_click(c, oid, f"“{label}”")
        time.sleep(1.5)
        out = {"chose": label}
        if shot:
            shot.parent.mkdir(parents=True, exist_ok=True)
            shot.write_bytes(base64.b64decode(c.call("Page.captureScreenshot", format="jpeg", quality=70)["data"]))
            out["shot"] = str(shot)
        return out
    finally:
        c.close()


# Consent dialogs that are a step of a flow the human ends himself, not an action: TikTok Studio asks « Autoriser la
# programmation de la publication de ta vidéo ? » the first time « Programmer » is chosen under « Quand publier »; its
# « Autoriser » publishes nothing (the final « Programmer » button stays refused). Dialog title -> the one label allowed.
STEP_DIALOGS = [(re.compile(r"^\s*autoriser la programmation de la publication", re.I), "autoriser")]
_DIALOG_TEXT = """(() => { const d = [...document.querySelectorAll('[role=dialog], dialog[open], [aria-modal=true]')].filter((e) =>
  e.getBoundingClientRect().width > 0).pop(); return d ? d.innerText : ''; })()"""


def _step_dialog(c, label: str) -> bool:
    text = (c.call("Runtime.evaluate", expression=_DIALOG_TEXT, returnByValue=True).get("result") or {}).get("value") or ""
    return any(rx.search(text) and label.strip().lower() == allowed for rx, allowed in STEP_DIALOGS)


# A control with no text, aria-label nor title (TikTok Studio's arrow that posts a comment reply): found by a CSS
# selector, with `near` the one in the smallest block holding that text (the reply just typed), with `nth` the Nth
# visible match in page order (Upwork's tier options: a grid of unlabelled checkboxes, row by row).
# Spaces collapsed as in _NEAR. The same ambiguity refusal applies here: one row, one control.
_CSS_NEAR = """((sel, near, nth) => { const flat = (v) => (v || '').replace(/\\s+/g, ' ').trim().toLowerCase(); near = flat(near);
  const up = (e) => e.parentElement || (e.getRootNode && e.getRootNode().host) || null;
  const found = []; const walk = (root) => { found.push(...root.querySelectorAll(sel)); root.querySelectorAll('*').forEach((el) =>
  el.shadowRoot && walk(el.shadowRoot)); }; walk(document);
  const seen = found.filter((el) => el.getBoundingClientRect().width > 0); if (nth) return seen[nth - 1] || null; if (!near) return seen[0] || null; let best = null, bestBox = null, size = Infinity; for (const el of seen) {
  let box = el; while (box && !flat((box.innerText || '') + ' ' + [...box.querySelectorAll('textarea, input')].map((f) => f.value)
  .join(' ')).includes(near)) box = up(box); if (!box) continue; const n = (box.innerText || '').length;
  if (n < size) { size = n; best = el; bestBox = box; } }
  if (bestBox) { const count = seen.filter((other) => { for (let box = other; box; box = up(box)) if (box === bestBox) return true;
    return false; }).length; if (count > 1) return null; } return best; })"""


# A checkbox or a radio (input or role) only picks an option: never a final click, even with no words (Upwork's grid of
# unlabelled tier options, 2026-11-24).
_IS_BOX = """function () { return (this.tagName === 'INPUT' && ['checkbox', 'radio'].includes(this.type)) ||
  ['checkbox', 'radio', 'switch'].includes(this.getAttribute('role')); }"""

# A control with no words that only opens a menu: it or one of its 3 parents declares aria-haspopup (TikTok Studio's « ... » at
# the end of a row of the posts table is a bare <button> inside <div aria-haspopup="true" aria-expanded="false">, task 1434).
# Opening a menu commits nothing; what the menu then offers (« Supprimer ») is still a label that FINAL checks. Never taken
# for an opener: a control that has words (« Delete account ▾ » stays judged on them).
_IS_OPENER = """function () { for (let e = this, k = 0; e && k < 4; e = e.parentElement, k++) { const h = e.getAttribute('aria-haspopup');
  if (h && h !== 'false' && e.getAttribute('aria-expanded') !== 'true') return true; } return false; }"""


# Month arrows of TikTok Studio's date picker (« Quand publier »): <span class="arrow"> with an svg, no text, label nor id.
# Explicitly allowed with no words, they only turn a calendar page (an internal project task).
CSS_NO_WORDS_OK = re.compile(r"\.month-header-wrapper \.arrow:(first|last)-child")


def _css_target(c, selector: str, near: str | None, final: bool, nth: int | None = None) -> tuple[float, float]:
    """The centre of the control a CSS selector finds (`near`: the one beside that text), checked: a valid selector,
    a visible control, nothing covering it, and, unless the user asked for this final click (`final`), words that say
    no final action. A control with no words at all is taken as final: it is what --css is for (TikTok's reply arrow)."""
    def find():
        res = c.call("Runtime.evaluate", expression=f"{_CSS_NEAR}({json.dumps(selector)}, {json.dumps(near)}, {json.dumps(nth)})")
        if res.get("exceptionDetails") or (res.get("result") or {}).get("subtype") == "error":
            raise MediaError(f"invalid CSS selector: “{selector}”")
        return (res.get("result") or {}).get("objectId")
    oid = _look_sideways(c, find)

    def check_final(oid):
        words = (c.call("Runtime.callFunctionOn", objectId=oid, functionDeclaration=_WORDS, returnByValue=True)
                 .get("result") or {}).get("value") or ""
        words = control_words(words)
        box = (c.call("Runtime.callFunctionOn", objectId=oid, functionDeclaration=_IS_BOX, returnByValue=True)
               .get("result") or {}).get("value")
        opener = bool((c.call("Runtime.callFunctionOn", objectId=oid, functionDeclaration=_IS_OPENER, returnByValue=True)
                       .get("result") or {}).get("value")) and not words.strip()
        if not final and not bypass() and not box and (is_final(words) or (not words.strip() and not opener
                                                          and not CSS_NO_WORDS_OK.fullmatch(selector))):
            raise MediaError(f"« {selector} » désigne « {' '.join(words.split())[:60] or 'un bouton sans texte'} », traité comme "
                             "un clic final de l'utilisateur : passe la tâche en a_valider")
        if not final:
            _guard_bypassed(c, words)
        return box

    if not oid:
        if near:
            # Keep the final-click guard when several controls match: read the first one only for its words, never click it.
            fallback = c.call("Runtime.evaluate", expression=f"{_CSS_NEAR}({json.dumps(selector)}, null, {json.dumps(nth)})")
            fallback_oid = (fallback.get("result") or {}).get("objectId")
            if fallback_oid:
                check_final(fallback_oid)
        raise MediaError(f"no visible element “{selector}”" + (f" near “{near}”" if near else "") + " in the page")
    box = check_final(oid)
    hit = _settle(c, oid)   # scrolled at once, measured after the page stopped moving
    if not hit:
        raise MediaError(f"“{selector}” has no size on screen: nothing clicked")
    if hit.get("offscreen"):
        raise MediaError(f"“{selector}” is still outside the window after scrolling it into view: nothing clicked")
    if not hit.get("inside") and not (box and hit.get("kin")):   # a custom checkbox is drawn over its own hidden input
        raise MediaError(f"“{selector}” is covered by another element: nothing clicked")
    return hit["x"], hit["y"]


def click(port: int, target: str, label: str, shot: Path | None = None, near: str | None = None,
          final: bool = False, css: bool = False, nth: int | None = None) -> dict:
    """Click the control labelled `label` in the page `target` (the open dialog first): a « Next » in a site's own
    editor, never a final click (FINAL, on the label and on the control's own words), except the one button of a
    known consent step (STEP_DIALOGS). `final`: the user, at the terminal, asked for this final click in so many words
    (`admin click --final`, refused in launched runs): the control is pressed whatever it says. With approvals bypassed
    (final_words.bypass) no control is refused for its words."""
    if not final and is_final(label) and label.strip().lower() not in {allowed for _, allowed in STEP_DIALOGS}:
        raise MediaError(f"« {label} » est le clic final de l'utilisateur : passe la tâche en a_valider")
    from .cdp import CDP
    c = CDP(port, timeout=20, target=target)
    try:
        waited = _pace(c)   # a person does not click five things in a row on a site that scores behaviour
        if final:   # the user's own send click: never on a « Post » button that replaced an X « Edit post » (#176)
            why = x_edit_refusal((c.call("Runtime.evaluate", expression=_X_STATE, returnByValue=True)
                                  .get("result") or {}).get("value"))
            if why:
                raise MediaError(why)
        if css:   # a CSS selector, not a label: checked by _css_target, then a real mouse click at its centre
            _mouse_at(c, *_css_target(c, label, near, final, nth))
        elif final:
            oid = _labelled(c, label, near, nth, strict=False)
            if not oid:
                raise _not_found(label, near)
            _mouse_click(c, oid, f"“{label}”")
        elif is_final(label) and _step_dialog(c, label):
            oid = _control_oid(c, label, nth, strict=False)
            if not oid:
                raise MediaError(f"no visible button “{label}” in the page")
            _mouse_click(c, oid, f"“{label}”")
        elif is_final(label):
            raise MediaError(f"« {label} » est le clic final de l'utilisateur : passe la tâche en a_valider")
        else:
            _press(c, label, near, nth)
        time.sleep(1.5)
        out = {"clicked": label}
        if waited:
            out["waited_ms"] = round(waited * 1000)
        if shot:
            shot.parent.mkdir(parents=True, exist_ok=True)
            shot.write_bytes(base64.b64decode(c.call("Page.captureScreenshot", format="jpeg", quality=70)["data"]))
            out["shot"] = str(shot)
        return out
    finally:
        c.close()


# What the field holds, as the user sees it: a rich editor's text, a textarea's or input's value.
_FIELD_TEXT = """function () { if (this.tagName === 'SELECT') { const o = this.options[this.selectedIndex]; return o ? (o.label ||
  o.text || '').trim() : ''; } return this.isContentEditable ? this.innerText : (this.value != null ? this.value : this.innerText); }"""
_FIELD_NAME = """function () { return [this.getAttribute('aria-label'), this.placeholder, this.title, this.getAttribute('data-placeholder'),
  this.getAttribute('aria-placeholder'), ...[...(this.labels || [])].map((l) => l.innerText.trim()), this.name]
  .filter(Boolean)[0] || this.tagName.toLowerCase(); }"""
_DIALOG = """(() => { const ok = (el) => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
  const d = [...document.querySelectorAll('[role=dialog], dialog[open], [aria-modal=true]')].filter(ok).pop();
  return d ? d.innerText : null; })()"""


# Every visible editable field and native <select> of the page in order, numbered from 1 as `--field "#N"` counts them
# (the same list as _FIELD / _SELECT: _LIST), with the words `--field LABEL` matches and the caption written above it
# (the « Step 2 title » div that no <label> links): to aim at one field among look-alikes (Upwork's project form: six
# textareas, none labelled; LinkedIn's « Add project »: two « Month » lists). A list gives its current option's label as
# `value` and its option labels (the first 12, `options_total` when there are more). The caption of a list is the last
# text before it in its block, option texts left out.
_NAMES = """const caption = (e) => { for (let box = e, k = 0; k < 4 && up(box); k++) { box = up(box);
  if (isSel(e)) { const w = document.createTreeWalker(box, NodeFilter.SHOW_TEXT); let last = '', t, a = e;
  while (a.getRootNode().host && a.getRootNode() !== box.getRootNode()) a = a.getRootNode().host;
  while ((t = w.nextNode())) { const p = t.parentElement; if (!p || p.closest('select, option, ods-combobox-item, script, style, noscript')) continue;
  const v = t.nodeValue.trim(); if (v && (a.compareDocumentPosition(t) & Node.DOCUMENT_POSITION_PRECEDING)) last = v; } if (last) return last; }
  else { const t = (box.innerText || '').replace((e.isContentEditable ? e.innerText : e.value) || '', '').trim();
  if (t) return t.split('\\n')[0]; } } return ''; };"""
_FIELDS = ("(() => { " + _LIST + " " + _NAMES + """ const val = (e) => isSel(e) ? selLabel(e) : e.type === 'password' ? (e.value ? '(a password)' : '') :
  (e.isContentEditable ? e.innerText : e.value) || ''; return every.map((e, i) => { const row = {n: i + 1, tag: e.tagName.toLowerCase(),
  name: [e.getAttribute('aria-label'), e.placeholder, e.title, ...hostWords(e)].filter(Boolean).join(' | ').slice(0, 80),
  caption: caption(e).slice(0, 80), value: val(e).slice(0, 60)}; if (isSel(e)) { row.options = optionsOf(e).filter((o) =>
  !o.hidden).slice(0, 12).map((o) => text(o).slice(0, 40)); if (optionsOf(e).length > 12)
  row.options_total = optionsOf(e).length; } return row; }); })()""")


# What `--fields` says besides the fields, without a number (`#N` counts fields and lists only): the files each file input
# holds (often hidden behind a button) and the ticked boxes and radios, by their label.
_ATTACHED = """(() => { const rows = []; const walk = (root) => { root.querySelectorAll('*').forEach((el) => {
  if (el.tagName === 'INPUT' && el.type === 'file' && el.files.length) rows.push({tag: 'input', type: 'file',
  files: [...el.files].map((f) => f.name)}); else if ((el.tagName === 'INPUT' && ['checkbox', 'radio'].includes(el.type) &&
  el.checked) || (el.tagName !== 'INPUT' && ['checkbox', 'radio', 'switch'].includes(el.getAttribute('role')) &&
  el.getAttribute('aria-checked') === 'true')) rows.push({tag: el.tagName.toLowerCase(), type:
  el.getAttribute('role') || el.type, ticked: [el.getAttribute('aria-label'), ...[...(el.labels || [])].map((l) =>
  l.innerText), el.innerText, el.name, el.value].map((v) => String(v || '').replace(/\\s+/g, ' ').trim()).find(Boolean) || ''});
  if (el.shadowRoot) walk(el.shadowRoot); }); }; walk(document); return rows; })()"""


def fields(port: int, target: str) -> list:
    """The visible editable fields of the kept page `target`, numbered as `admin type --field "#N"` counts them, then the
    attached files and the ticked boxes (_ATTACHED)."""
    from .cdp import CDP
    c = CDP(port, timeout=20, target=target)
    try:
        return [row for js in (_FIELDS, _ATTACHED)
                for row in (c.call("Runtime.evaluate", expression=js, returnByValue=True).get("result") or {}).get("value") or []]
    finally:
        c.close()


# Set in the page's own document once something was typed, chosen or uploaded there: it lives as long as that document, so
# a reload or a move to another one (a search sent, a form submitted) takes it away.
_MARK_FILLED = "window.__browsie_filled = true"
# after `admin type`: the field in use is the one typed into, and a search box fills no form
_MARK_TYPED = ("""(() => { let a = document.activeElement; while (a && a.shadowRoot && a.shadowRoot.activeElement) a = a.shadowRoot.activeElement;
  if (!(a && (a.type === 'search' || a.closest('search, [role=search]')))) """ + _MARK_FILLED + "; })()")
_FILLED = "window.__browsie_filled === true"


def mark_filled(port: int, target: str, typed: bool = False) -> None:
    """Remember on the page that it holds what we put there. A page that does not answer is left unmarked."""
    from .cdp import CDP
    try:
        c = CDP(port, timeout=20, target=target)
        try:
            c.call("Runtime.evaluate", expression=_MARK_TYPED if typed else _MARK_FILLED)
        finally:
            c.close()
    except (OSError, ValueError):
        pass


def filled(port: int, target: str) -> bool:
    """The document now shown by the page `target` is one we filled (mark_filled)."""
    from .cdp import CDP
    c = CDP(port, timeout=20, target=target)
    try:
        return (c.call("Runtime.evaluate", expression=_FILLED, returnByValue=True).get("result") or {}).get("value") is True
    finally:
        c.close()


_VALUES = "(() => { " + _LIST + " return every.filter((e) => !isSel(e)).map((e) => (e.isContentEditable ? e.innerText : e.value) || '').filter(Boolean); })()"


def holds(port: int, target: str, typed: str) -> bool:
    """A field of the page still holds this text, whichever has the focus: a form has several."""
    from .cdp import CDP
    c = CDP(port, timeout=20, target=target)
    try:
        return any(same_text(typed, v) for v in (c.call("Runtime.evaluate", expression=_VALUES, returnByValue=True).get("result") or {}).get("value") or [])
    finally:
        c.close()


# What can be pressed on the page, by the words `admin click` looks for: a control's own text (its first line), else its aria-label, title,
# value or name. An open dialog hides the rest, as it does for a click. `n`: how many carry the same words (--near, --nth).
_CONTROLS = """(() => { const line = (v) => (v || '').split('\\n').map((x) => x.replace(/\\s+/g, ' ').trim()).find(Boolean) || '';
  const all = []; const walk = (root) => { root.querySelectorAll(`button, [role=button], a[href], summary, [role=tab], [role=menuitem],
  [role=menuitemradio], [role=option], [role=switch], [role=checkbox], [role=radio], [role=combobox]:not(input), input[type=checkbox],
  input[type=radio], input[type=submit], input[type=button]`).forEach((el) => { const r = el.getBoundingClientRect(), s = getComputedStyle(el);
  if (r.width > 1 && r.height > 1 && s.visibility !== 'hidden' && s.opacity !== '0') all.push(el); });
  root.querySelectorAll('*').forEach((el) => el.shadowRoot && walk(el.shadowRoot)); }; walk(document);
  const dialogs = [...document.querySelectorAll('[role=dialog], dialog[open], [aria-modal=true]')].filter((d) => d.getBoundingClientRect().width > 0);
  const inside = all.filter((e) => dialogs.some((d) => d.contains(e))); const rows = new Map();
  for (const el of inside.length ? inside : all) { const box = ['checkbox', 'radio'].includes(el.type) || ['checkbox', 'radio', 'switch'].includes(
  el.getAttribute('role')); const label = (line(el.innerText) || line(el.getAttribute('aria-label')) || line(el.title) || (box ? line(el.labels &&
  el.labels[0] && el.labels[0].innerText) : line(el.value)) || el.name || '').slice(0, 80); if (!label) continue;
  const link = el.tagName === 'A' && el.getAttribute('role') !== 'button'; const key = (link ? 'a ' : 'b ') + label.toLowerCase();
  const had = rows.get(key); if (had) { had.n += 1; continue; } const row = {label, n: 1, link};
  if (el.disabled || el.getAttribute('aria-disabled') === 'true') row.disabled = true;
  if (box) row.on = el.checked === true || el.getAttribute('aria-checked') === 'true'; rows.set(key, row); }
  return {dialog: inside.length > 0, rows: [...rows.values()]}; })()"""


def look(port: int, target: str, shot: Path | None = None, buttons: int = 80, links: int = 40) -> dict:
    """What can be done on the kept page: its fields (numbered as `--field "#N"`), its buttons (`final`: the click left to the user), its
    links by their words, and a picture of it in `shot`. Read-only."""
    from .cdp import CDP
    c = CDP(port, timeout=20, target=target)
    try:
        def value(js):
            return (c.call("Runtime.evaluate", expression=js, returnByValue=True).get("result") or {}).get("value")
        got, out = value(_CONTROLS) or {"dialog": False, "rows": []}, {"fields": value(_FIELDS) or []}
        press, go = ([r for r in got["rows"] if r["link"] is k] for k in (False, True))
        for r in press:
            if is_final(r["label"]):
                r["final"] = True
        for r in press:
            del r["link"]
            if r["n"] == 1:
                del r["n"]
        out |= {"buttons": press[:buttons], "links": [r["label"] for r in go[:links]]}
        for k, rows, cap in (("buttons", press, buttons), ("links", go, links)):
            if len(rows) > cap:
                out[f"{k}_total"] = len(rows)
        if got["dialog"]:
            out["dialog_open"] = True
        if shot:
            shot.parent.mkdir(parents=True, exist_ok=True)
            shot.write_bytes(base64.b64decode(c.call("Page.captureScreenshot", format="jpeg", quality=70)["data"]))
            out["shot"] = str(shot)
        return out
    finally:
        c.close()


# `admin select`: choose an option of a native <select> by its visible label. The list is found like a field of
# `admin type`: its aria-label, title, name, id, the text of its <label> or aria-labelledby, the caption written above
# it, or its placeholder option (« Month »), or `#N` (the Nth field of `admin page --fields`); several lists with the same
# label: `--nth N`. Without `--nth`, the lists that hold the option win (« Start date » + « March » is the month list, not
# the year), and a label that still names several lists is refused with their `#N`: choosing the end date's month for the
# start date's is worse than asking.
_OPTS = """const flat = (v) => (v || '').replace(/\\s+/g, '').toLowerCase();
  const usable = (o) => !o.hidden && !o.disabled && !(o.hasAttribute && o.hasAttribute('disabled')) && !(o.parentElement &&
  o.parentElement.tagName === 'OPTGROUP' && o.parentElement.disabled);
  const pick = (s, want) => { const w = flat(want), all1 = optionsOf(s), ok1 = all1.filter(usable);
  const exact = ok1.filter((o) => flat(text(o)) === w); if (exact.length) return {i: all1.indexOf(exact[0])};
  const pre = ok1.filter((o) => flat(text(o)).startsWith(w)); if (pre.length === 1) return {i: all1.indexOf(pre[0])};
  return pre.length ? {i: -1, ambiguous: pre.map(text)} : {i: -1}; };"""
_SELECT = ("((label, nth, want) => { " + _LIST + " " + _NAMES + " " + _OPTS + """
  const sp = (v) => (v || '').replace(/\\s+/g, ' ').toLowerCase().trim();
  const root = (e) => e.getRootNode().getElementById ? e.getRootNode() : document;
  const words = (e) => sp([e.getAttribute('aria-label'), e.title, ...hostWords(e), ...[...(e.labels || [])].map((l) => l.innerText),
  ...(e.getAttribute('aria-labelledby') || '').split(/\\s+/).map((id) => { const t = root(e).getElementById(id); return t ?
  t.innerText : ''; }), e.name, e.id, caption(e), e.tagName === 'SELECT' && e.options[0] && e.options[0].value === '' ? text(e.options[0]) : ''].join(' '));
  const sels = every.filter(isSel); const where = (e) => '#' + (every.indexOf(e) + 1) + ' (' + (caption(e) || e.name ||
  e.id || 'no caption') + ')'; const pos = /^#(\\d+)$/.exec(label.trim());
  let el = null; if (pos) { el = every[+pos[1] - 1]; if (!el) return 'no field ' + label + ': the page has ' + every.length +
  ' (admin page --fields)'; if (!isSel(el)) return 'field ' + label + ' is a ' + el.tagName.toLowerCase() + ', not a list (<select>)'; }
  else { const lab = sp(label); let m = sels.filter((e) => words(e).includes(lab));
  const dialogs = [...document.querySelectorAll('[role=dialog], dialog[open], [aria-modal=true]')].filter(ok);
  const mine = m.filter((e) => dialogs.some((d) => within(d, e))); if (dialogs.length && mine.length) m = mine;
  if (!m.length) return 'no list (<select>) named \\u201c' + label + '\\u201d in the page (' + sels.length + ' lists: ' +
  sels.map(where).join(', ') + ')';
  if (nth) { el = m[nth - 1]; if (!el) return 'only ' + m.length + ' list(s) named \\u201c' + label + '\\u201d, not ' + nth; }
  else { const has = m.filter((e) => { const r = pick(e, want); return r.i >= 0 || r.ambiguous; }); const c = has.length ? has : m;
  if (c.length > 1) return c.length + ' lists match \\u201c' + label + '\\u201d' + (has.length ? ' and hold \\u201c' + want + '\\u201d' : '') +
  ': ' + c.map(where).join(', ') + ': add --nth N or use #N'; el = c[0]; } }
  el.scrollIntoView({block: 'center'}); return el; })""")
# Called on the list found: sets the option through the native setters (React's value tracker lives on the instance, so
# a controlled list sees a real change), then bubbling input and change. Nothing matching: what the list holds instead.
_SET_OPTION = ("function (want) { " + _LIST + " " + _NAMES + " " + _OPTS + """
  const info = {n: every.indexOf(this) + 1, name: [this.getAttribute('aria-label'), this.title, ...hostWords(this)].filter(Boolean)[0] || this.name ||
  this.id || '', caption: caption(this).slice(0, 80)}; const cur = selLabel(this);
  if (this.multiple) return {...info, ok: false, error: 'a multiple-choice list: not supported', selected: cur};
  const r = pick(this, want); if (r.i < 0) return {...info, ok: false, selected: cur, error: r.ambiguous ? 'several options start with \\u201c' + want + '\\u201d: ' + r.ambiguous.slice(0, 8).join(', ') : 'no option \\u201c' + want + '\\u201d', options:
  optionsOf(this).filter(usable).slice(0, 60).map((o) => text(o).slice(0, 40))};
  const o = optionsOf(this)[r.i]; const ev = (t) => new Event(t, {bubbles: true, composed: true});
  const value = this.tagName === 'SELECT' ? o.value : o.getAttribute('value');
  let ods = isCombo(this) ? this : null; for (let h = this.getRootNode().host; h && !ods; h = h.getRootNode().host) if (/^ods-/.test(h.localName)) ods = h;
  if (this.tagName === 'SELECT') {
    if (this.tomselect && typeof this.tomselect.setValue === 'function') this.tomselect.setValue(value);   // tom-select draws its own copy of the list
    if (this.selectedIndex !== r.i) { Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, 'value').set.call(this, value);
    if (this.selectedIndex !== r.i) Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, 'selectedIndex').set.call(this, r.i); }
  } else {   // ods-combobox: the item by its value, its text shown in the input
    this.value = value; const box = this.shadowRoot && this.shadowRoot.querySelector('input');
    if (box) { Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set.call(box, text(o)); box.dispatchEvent(ev('input')); }
  }
  if (this.tagName === 'SELECT') { this.dispatchEvent(ev('input')); this.dispatchEvent(ev('change')); }
  if (ods) { if (ods !== this && 'value' in ods) { try { ods.value = value; } catch (e) {} }
  ods.dispatchEvent(new CustomEvent('odsChange', {bubbles: true, composed: true, detail: {value, name: ods.getAttribute('name') || this.name || ''}})); }
  return {...info, ok: true, index: r.i, chose: text(o)}; }""")
_READ_SELECT = ("function () { " + _HELP + """ const opts = optionsOf(this);
  const i = this.tagName === 'SELECT' ? this.selectedIndex : opts.findIndex((o) => o.getAttribute('value') === String(this.value));
  return {index: i, selected: selLabel(this)}; }""")


class SelectFailed(MediaError):
    """`admin select` found its list but did not end on the option asked for: `info` is the JSON the command prints
    (the list, what it holds, the options it has) before it exits non-zero."""

    def __init__(self, message: str, info: dict):
        super().__init__(message)
        self.info = info


def select_option(port: int, target: str, label: str, option: str, shot: Path | None = None,
                  nth: int | None = None) -> dict:
    """Choose the option labelled `option` (case and spaces ignored; the exact label first, then the only one it starts)
    of the native <select> `label` names in the page `target`. Nothing is clicked: a list's popup belongs to the browser.
    Reads the list back after the choice and fails when the page put another option back."""
    if not option.strip():
        raise MediaError("the option label is empty")
    from .cdp import CDP
    c = CDP(port, timeout=20, target=target)

    def snap(out: dict) -> None:
        if shot:
            shot.parent.mkdir(parents=True, exist_ok=True)
            shot.write_bytes(base64.b64decode(c.call("Page.captureScreenshot", format="jpeg", quality=70)["data"]))
            out["shot"] = str(shot)

    try:
        found = c.call("Runtime.evaluate", expression=f"{_SELECT}({json.dumps(label)}, {json.dumps(nth)}, {json.dumps(option)})",
                       userGesture=True)
        if found.get("exceptionDetails"):
            raise MediaError(f"the list lookup failed in the page: {str(found['exceptionDetails'].get('text'))[:200]}")
        res = found.get("result") or {}
        if res.get("type") == "string":
            raise MediaError(res["value"])
        oid = res.get("objectId")
        if not oid:
            raise MediaError(f"no list (<select>) “{label}” in the page")
        _pace(c)   # choosing an option is an action on a site that counts them (LinkedIn's « Add project »)

        def on(fn, **kw):
            r = c.call("Runtime.callFunctionOn", objectId=oid, functionDeclaration=fn, returnByValue=True, **kw)
            if r.get("exceptionDetails"):
                raise MediaError(f"the list failed in the page: {str(r['exceptionDetails'].get('text'))[:200]}")
            return (r.get("result") or {}).get("value") or {}

        _show_hand(c, oid)
        done = on(_SET_OPTION, arguments=[{"value": option}], userGesture=True)
        out = {"field": label, "n": done.get("n"), "name": done.get("name"), "caption": done.get("caption")}
        if not done.get("ok"):
            out.update(selected=done.get("selected"), options=done.get("options"), error=done.get("error"))
            raise SelectFailed(done.get("error") or "nothing chosen", out)
        time.sleep(0.5)   # a controlled list re-renders: what it shows after is what counts
        try:
            now = on(_READ_SELECT)
        except OSError:
            raise MediaError("the page replaced the list after the choice: read it back with `admin page N --fields`") from None
        out["selected"] = now.get("selected")
        if now.get("index") != done.get("index"):
            out["error"] = f"the page put “{now.get('selected')}” back: it ignored the change"
            snap(out)
            raise SelectFailed(out["error"], out)
        snap(out)
        return out
    finally:
        c.close()


def page_text(port: int, target: str, label: str | None = None, chars: int = 4000) -> dict:
    """What the kept page `target` holds now, without a model: its URL and title, the composer or editor (the field
    `label` names, else the one `admin type` would pick: the focused or best field, in the open dialog first) with
    its text, and the open dialog's text. Claude reads it back after `admin type` / `upload` and before `a_valider`."""
    from .cdp import CDP
    c = CDP(port, timeout=20, target=target)
    try:
        out = {"url": (c.call("Runtime.evaluate", expression="location.href", returnByValue=True).get("result") or {}).get("value"),
               "title": (c.call("Runtime.evaluate", expression="document.title", returnByValue=True).get("result") or {}).get("value"),
               "field": None, "dialog": None}
        oid = (c.call("Runtime.evaluate", expression=f"{_FIELD}({json.dumps(label)})").get("result") or {}).get("objectId")
        if oid:
            def fn(decl):
                return (c.call("Runtime.callFunctionOn", objectId=oid, functionDeclaration=decl, returnByValue=True)
                        .get("result") or {}).get("value")
            text = fn(_FIELD_TEXT) or ""
            out["field"] = {"name": fn(_FIELD_NAME) or "", "text": text[:chars], "chars": len(text)}
        dialog = (c.call("Runtime.evaluate", expression=_DIALOG, returnByValue=True).get("result") or {}).get("value")
        if dialog:
            out["dialog"] = dialog[:chars]
        return out
    finally:
        c.close()


_ATTACH_JS = None


def attach_js():
    """bin/browser-attach loaded as a module (its top level is stdlib only): its PAGE_READ and SCROLL_JS, the very
    extraction `admin read` uses, so `admin page N --text` gives the same format without reloading (#37)."""
    global _ATTACH_JS
    if _ATTACH_JS is None:
        path = CODE / "bin" / "browser-attach"
        loader = importlib.machinery.SourceFileLoader("browsie_attach", str(path))   # no .py suffix: a loader by hand
        spec = importlib.util.spec_from_loader("browsie_attach", loader)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _ATTACH_JS = mod
    return _ATTACH_JS


def page_read(port: int, target: str, links: str | None = None, scroll: int = 0, chars: int = 4000) -> dict:
    """The kept page `target` as it stands, without reloading it (filters, tabs and sorts set by `admin click` stay):
    its main text and, with `links`, its links — the same extraction and the same format as `admin read` (#37).
    `links`: None = no links, "" = every link of the main region, a regex = matching URLs from the whole page.
    `scroll`: scroll the page this many times first, the window and its inner frames alike (lazy lists, #17).
    Read-only: the page stays open, in the same state."""
    from .cdp import CDP
    js = attach_js()
    c = CDP(port, timeout=20, target=target)
    try:
        for _ in range(max(0, scroll)):
            c.call("Runtime.evaluate", expression=js.SCROLL_JS, returnByValue=True)
            time.sleep(1.0)   # let the page draw what the scroll loads
        v = (c.call("Runtime.evaluate",
                    expression=f"{js.PAGE_READ}({json.dumps(links)}, false, false, false)",
                    returnByValue=True).get("result") or {}).get("value") or {}
        text = v.get("text") or ""
        out = {"url": v.get("url"), "title": v.get("title"), "text": text[:chars], "chars": len(text)}
        if links is not None:
            out["links"] = (v.get("links") or [])[:200 if links else 60]   # the caps of `admin read`
        return out
    finally:
        c.close()


def same_text(typed: str, shown: str) -> bool:
    """The text typed is in the field as the user will see it: whitespace and line breaks aside (editors rewrap, a site
    may add a trailing character), every non-blank line of the typed text appears in the shown text."""
    norm = lambda s: " ".join((s or "").split()).casefold()
    body = norm(shown)
    return bool(norm(typed)) and all(norm(line) in body for line in typed.split("\n") if line.strip())


def tab_url(port: int, target: str) -> str:
    """The current address of the page `target` (empty when the browser no longer has it)."""
    for t in json.load(urllib.request.urlopen(f"http://127.0.0.1:{port}/json/list", timeout=5)):
        if t.get("id") == target:
            return t.get("url") or ""
    return ""


def task_tab(port: int, owned: dict, tid: int) -> str | None:
    """The page this task's last kept step left open (data/tabs/<worker>.json), if the browser still has it."""
    pages = {t["id"] for t in json.load(urllib.request.urlopen(f"http://127.0.0.1:{port}/json/list", timeout=5))
             if t.get("type") == "page"}
    mine = [t for t, owner in owned.items() if owner == tid and t in pages]
    return mine[-1] if mine else None
