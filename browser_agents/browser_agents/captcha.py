"""Homemade captcha solving on the page a task left open: detect what is on screen and, for the one kind a person
drags by hand (a slider), drag it. No model, no API key, no cost.

The frame traversal is the same pattern as translate.py: a slider's markup lives in an iframe of another origin,
which a plain Runtime.evaluate on the main document never reaches. Each frame is evaluated in its own isolated world
(Page.createIsolatedWorld, world name "jevc"), the top frame first.

Anything that is not a slider (an image to click, a reCAPTCHA, a Turnstile, DataDome...) is detected and reported:
the human (or, later, the paid solver) takes it from there. Never guessed, never bypassed.
"""
import json
import time

from .media import MediaError

WORLD = "jevc"          # the isolated world's name (one per connection, like translate.js's "jevtr")
DRAG_STEPS = 14

# What the captcha is, in this frame's own document: a slider to drag, an image to click, a text field to fill, or
# nothing. The slider's own class names vary (geetest "nc-", baxia, captcha-delivery "tmd"): match on the generic
# words, not on one site's prefix.
_DETECT = """(() => {
  if (document.querySelector('[role="slider"], [class*="slider" i], [class*="track" i], [class*="drag" i]')) return {kind: 'slider'};
  if (document.querySelector('img[src*="captcha" i], img[src*="challenge" i], img[src*="_____tmd_____" i], iframe[src*="captcha" i], iframe[src*="_____tmd_____" i], iframe[src*="recaptcha" i], iframe[src*="hcaptcha" i], iframe[src*="geetest" i]')) return {kind: 'image'};
  if (document.querySelector('input[name*="captcha" i], input[id*="captcha" i]')) return {kind: 'text'};
  if (/captcha|challenge|verify you are|are you a robot|faites glisser/i.test((document.body && document.body.innerText || '').slice(0, 3000))) return {kind: 'text'};
  return {kind: 'none'}; })()"""

# Where the slider is: its track's box and the handle's centre, in viewport coordinates. The handle is the one
# draggable element of the track: its class says so, else its first child (the circle).
_SLIDER = """(() => {
  const track = document.querySelector('[role="slider"], [class*="slider" i], [class*="track" i], [class*="drag" i]');
  if (!track) return null;
  track.scrollIntoView({block: 'center', inline: 'center'});
  const r = track.getBoundingClientRect();
  if (!(r.width > 0 && r.height > 0)) return null;
  const handle = track.querySelector('[class*="handle" i], [class*="thumb" i], [class*="knob" i], [class*="btn" i], [role="slider"]') || track.firstElementChild;
  const hr = handle ? handle.getBoundingClientRect() : null;
  return {x: r.left, y: r.top, w: r.width, h: r.height,
          hx: hr ? hr.left + hr.width / 2 : null, hy: hr ? hr.top + hr.height / 2 : null,
          hw: hr ? hr.width : 0}; })()"""


def _worlds(c, limit: int = 30) -> dict:
    """{executionContextId: frameId} for the frames this connection can reach (Page.createIsolatedWorld, the same name
    gives the same world back): no Runtime.enable. A frame of another site running in its own process is not reachable
    from here and is skipped."""

    def walk(node):
        out = [node["frame"]["id"]]
        for child in node.get("childFrames") or []:
            out.extend(walk(child))
        return out

    out = {}
    for fid in walk(c.call("Page.getFrameTree")["frameTree"])[:limit]:
        try:
            out[c.call("Page.createIsolatedWorld", frameId=fid, worldName=WORLD)["executionContextId"]] = fid
        except OSError as exc:
            if "closed" in str(exc):
                raise
    return out


def _eval(c, ctx, expression: str):
    return (c.call("Runtime.evaluate", expression=expression, contextId=ctx, returnByValue=True).get("result") or {}).get("value")


def detect(port: int, target: str) -> dict:
    """What the kept page is asking for: {"kind": "slider"|"image"|"text"|"none", "frame": <frame id>}. "none" means no captcha
    signal at all (a page that is simply open). The slider is the only kind `solve` handles."""
    from .cdp import CDP
    c = CDP(port, timeout=20, target=target)
    try:
        for ctx, fid in _worlds(c).items():
            res = _eval(c, ctx, _DETECT)
            if isinstance(res, dict) and res.get("kind") != "none":
                return {"kind": res["kind"], "frame": fid}
        return {"kind": "none", "frame": None}
    finally:
        c.close()


def _drag(c, x1: float, y: float, x2: float, steps: int = DRAG_STEPS) -> None:
    c.call("Input.dispatchMouseEvent", type="mouseMoved", x=x1, y=y, button="none")
    c.call("Input.dispatchMouseEvent", type="mousePressed", x=x1, y=y, button="left", clickCount=1)
    for i in range(1, steps + 1):
        x = x1 + (x2 - x1) * i / steps
        c.call("Input.dispatchMouseEvent", type="mouseMoved", x=x, y=y, button="left")
    c.call("Input.dispatchMouseEvent", type="mouseReleased", x=x2, y=y, button="left", clickCount=1)


def solve(port: int, target: str) -> dict:
    """Drag a slider captcha on the kept page, if there is one. Returns {"solved": true, "how": "slider"} when the
    slider is gone after the drag (or the page moved); raises MediaError otherwise — including when the captcha is
    not a slider, with the detected kind in the message."""
    from .cdp import CDP
    c = CDP(port, timeout=20, target=target)
    try:
        for ctx, fid in _worlds(c).items():
            box = _eval(c, ctx, _SLIDER)
            if not isinstance(box, dict) or box.get("hx") is None:
                continue
            r_x, r_y, r_w, r_h = box["x"], box["y"], box["w"], box["h"]
            hx, hy = box["hx"], box["hy"]
            if not (r_w > 0 and r_h > 0):
                continue
            # Drag the handle to the end of the track (the captcha's own target is the right edge).
            x2 = r_x + r_w - max(box["hw"] / 2, 8)
            _drag(c, hx, hy, x2)
            time.sleep(1.5)
            after = _eval(c, ctx, _SLIDER)
            gone = not isinstance(after, dict) or after.get("hx") is None
            if gone or (_eval(c, ctx, _DETECT) or {}).get("kind") == "none":
                return {"solved": True, "how": "slider"}
            # The slider is still there: give the drag a second chance, then refuse honestly.
            x2 = r_x + r_w - 8
            _drag(c, hx, hy, x2)
            time.sleep(1.5)
            if not isinstance(_eval(c, ctx, _SLIDER), dict) or (_eval(c, ctx, _DETECT) or {}).get("kind") == "none":
                return {"solved": True, "how": "slider"}
            raise MediaError("slider still on screen after two drags: the captcha is not a simple slider, "
                             "or the track is not the slider's target")
        raise MediaError("no slider captcha on the page (detect first: an image, a reCAPTCHA or a text field is not "
                         "solvable by hand — the human or the paid solver takes it)")
    finally:
        c.close()
