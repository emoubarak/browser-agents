"""The device a phone gives the tab it holds (remote.py, issue #80): the screen of the phone, AND the browser of a phone when the page in
the tab is built for one.

The size alone (what the take-over page did until 2026-11-21) is not enough on a page made for phones: its sliders listen to touchmove,
it asks the User-Agent. While the phone holds such a tab it claims to be an Android Chrome of the worker's own major version, in every
place a site can look, all on the CDP connection of the phone's page (what lives there goes when the connection closes, measured on
Chrome 158: a connection cut without any reset leaves nothing behind, UA, touch, cores and size included; hidden scrollbars are the
exception, measured in the review of 2026-11-22: they stay until clear() shows them again):

  signal                 desktop worker (measured)           phone take-over
  navigator.userAgent    X11; Linux x86_64 ... Chrome/158    Linux; Android 10; K ... Chrome/158 Mobile Safari (the reduced
                                                              form a real Android Chrome sends, with the worker's major)
  Sec-CH-UA-Mobile/Platform   ?0, Linux                      ?1, "Android"
  userAgentData          mobile false, Linux, Desktop        mobile true, Android, model Pixel 8 Pro, formFactors Mobile
  navigator.platform     Linux x86_64                        Linux armv81
  maxTouchPoints         0                                   5 (touch emulation: pointer coarse, hover none, touch events)
  hardwareConcurrency    16                                  8
  screen / innerWidth    1920 x 1080                         the phone's, orientation portrait-primary (it said landscape)
  what stays desktop     WebGL renderer (the worker's AMD GPU), deviceMemory: not falsified, nothing here can honestly.

A page built for a desktop (no viewport that follows the device, or wider than the phone's screen) keeps the desktop browser it was
loaded with, laid out at the width it needs, and the take-over page shows it whole, scaled down to the phone, with a local zoom: what a
phone's browser does with a desktop page. Until 2026-11-22 such a page was loaded again with the phone's User-Agent (the site's mobile
version), when nothing seemed typed and the step was a login: guesses that failed on task 874 (« something is being typed », « no
page », a decision kept in memory and lost at each restart), and a page laid out at the phone's width that was cut on both sides
(Taobao's 1688 login is 762 px wide, centred with a negative margin: at 448 px it started at x = -157, its captcha out of reach).
Nothing is loaded again now: the page in the tab decides, measured each time (`fits`, `overflow`, `wider`), so a new session or a
restarted service decides the same.

The values of the real Pixel 8 Pro were not read from the phone (screen off, DevTools silent): `model`, the Android
version (adb: ro.build.version.release = 17) and the Chrome version family come from adb and the worker, architecture and
bitness (empty on Android Chrome) and the platform string are what an Android Chrome reports, estimated.
"""
import json
import re
import urllib.request

MODEL = "Pixel 8 Pro"
ANDROID = "17.0.0"
PLATFORM = "Linux armv81"
TOUCH_POINTS = 5
CORES = 8
BRANDS_JS = """(async () => { try { const u = navigator.userAgentData; if (!u) return null;
  const h = await u.getHighEntropyValues(['fullVersionList']); return {brands: u.brands, full: h.fullVersionList}; } catch (e) { return null; } })()"""


# ---- pure decisions (tests/test_phone.py) ----

def chrome_major(version: str) -> str:
    """'Chrome/158.0.8127.36' or '158.0.8127.36' → '158'."""
    m = re.search(r"(\d+)\.\d+\.\d+\.\d+", version or "") or re.search(r"Chrome/(\d+)", version or "")
    if not m:
        raise ValueError(f"no Chrome version in {version!r}")
    return m.group(1)


def user_agent(major: str) -> str:
    """What a real Android Chrome sends since the UA reduction: the OS and model frozen (Android 10; K), the minor versions 0."""
    return f"Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/{major}.0.0.0 Mobile Safari/537.36"


def profile(brands: list[dict], full: list[dict], major: str) -> dict:
    """The arguments of Emulation.setUserAgentOverride. The brands (with the browser's own GREASE entry and order) and the
    full versions are the worker's own: an Android Chrome of the same build."""
    return {
        "userAgent": user_agent(major), "platform": PLATFORM,
        "userAgentMetadata": {"brands": brands, "fullVersionList": full, "platform": "Android", "platformVersion": ANDROID,
                              "architecture": "", "model": MODEL, "mobile": True, "bitness": "", "wow64": False,
                              "formFactors": ["Mobile"]},
    }


def brands_of(version: str) -> tuple[list[dict], list[dict]]:
    """When the tab cannot say (an insecure page has no userAgentData): the brand list Chrome 158 sends, from the full version."""
    major = chrome_major(version)
    full = re.search(r"(\d+\.\d+\.\d+\.\d+)", version).group(1) if re.search(r"(\d+\.\d+\.\d+\.\d+)", version) else f"{major}.0.0.0"
    return ([{"brand": "Chromium", "version": major}, {"brand": "Not.A/Brand", "version": "24"}, {"brand": "Google Chrome", "version": major}],
            [{"brand": "Chromium", "version": full}, {"brand": "Not.A/Brand", "version": "24.0.0.0"}, {"brand": "Google Chrome", "version": full}])


WIDE_MAX = 1600     # the widest a page is laid out for a phone (a desktop site's own width is 1000-1400 px)


def overflow(m: dict) -> int:
    """How many CSS pixels of the page the screen cuts, from controls.js layout(): past the right edge (scrollWidth over the viewport's
    clientWidth) and left of the left edge (the leftmost visible box: a layout centred with a negative margin starts there, and no scroll
    reaches a negative x)."""
    return max(0, int(m.get("sw", 0)) - int(m.get("cw", 0))) + max(0, -int(m.get("left", 0)))


def fits(m: dict) -> bool:
    """Whether the page is one built for the phone: a viewport that follows the device, and nothing cut at the phone's width."""
    return bool(m.get("resp")) and overflow(m) <= 2


def wider(width: int, m: dict | int, before: tuple[int, int] | None = None) -> int:
    """The next width to lay the page out at: as much wider as the screen cuts, at most WIDE_MAX; `width` itself when nothing is cut.
    `before` is the (width, cut) of the step before: a part that moves with the screen (a box centred at left 50%, with something wider
    than it on one side) gives back only part of each pixel added, so the step is the cut divided by what the last step gave back (a
    secant: two steps instead of a cut that halves forever, measured on the demo page of 2026-11-22). `m` is a measure or the cut itself."""
    over = m if isinstance(m, int) else overflow(m)
    if over <= 0:
        return width
    step = over
    if before and width > before[0]:
        gave = (before[1] - over) / (width - before[0])   # pixels of cut gone per pixel of width added
        if 0.2 <= gave < 1:
            step = -(-over // gave)
    return min(WIDE_MAX, width + int(step))


def scale_for(base_w: int, width: int, dpr: float) -> float:
    """The device scale of a page laid out wider than the phone's screen: about 1.25 of the phone's pixels across (the capture is shown
    scaled down, and zoomed in locally), at most the phone's own, at least 1."""
    if width <= base_w:
        return dpr
    return round(max(1.0, min(dpr, 1.25 * base_w * dpr / width)), 2)


# ---- on the tab ----

def evaluate(c, expression: str, await_promise: bool = False):
    r = c.call("Runtime.evaluate", expression=expression, returnByValue=True, awaitPromise=await_promise)
    if r.get("exceptionDetails"):
        return None
    return (r.get("result") or {}).get("value")


def ua_profile(c, port: int) -> dict:
    """The mobile identity for this worker's Chrome: brands and versions read from the tab, else computed from the browser."""
    got = evaluate(c, BRANDS_JS, await_promise=True)
    version = json.load(urllib.request.urlopen(f"http://127.0.0.1:{port}/json/version", timeout=5)).get("Browser", "")
    if got and got.get("brands") and got.get("full"):
        return profile(got["brands"], got["full"], chrome_major(version))
    return profile(*brands_of(version), chrome_major(version))


def apply(c, w: int, h: int, dpr: float, ident: dict | None = None) -> None:
    """The phone's screen (portrait or landscape as the page is), and with `ident` its browser: User-Agent, touch, cores."""
    portrait = h >= w
    c.call("Emulation.setDeviceMetricsOverride", width=w, height=h, deviceScaleFactor=dpr, mobile=True,
           screenOrientation={"type": "portraitPrimary" if portrait else "landscapePrimary", "angle": 0 if portrait else 90})
    if ident:
        identity(c, ident)


def identity(c, ident: dict) -> None:
    """The phone's browser: User-Agent and Client Hints, touch, cores (stealth mode only)."""
    c.call("Emulation.setUserAgentOverride", **ident)
    c.call("Emulation.setTouchEmulationEnabled", enabled=True, maxTouchPoints=TOUCH_POINTS)
    c.call("Emulation.setHardwareConcurrencyOverride", hardwareConcurrency=CORES)


def touch(c) -> None:
    """Touch input only, without claiming to be a phone: what a take-over of a mobile page gets when stealth is off."""
    c.call("Emulation.setTouchEmulationEnabled", enabled=True, maxTouchPoints=TOUCH_POINTS)


def desktop_size(c, w: int, h: int, dpr: float, hide_bars: bool) -> None:
    """The desktop browser at a size (no viewport rule, no touch): a page built for a desktop laid out at the width it needs. Its
    scrollbars are hidden when the capture is shown scaled down on a phone (they would take 15 px of the width and draw a PC's
    bars on a phone's screen). Before the size: Chrome applies a scrollbar change at the next size change only (measured in the review
    of 2026-11-22: hidden after the size, the bars of the first layout stayed)."""
    bars(c, hide_bars)
    c.call("Emulation.setDeviceMetricsOverride", width=w, height=h, deviceScaleFactor=dpr, mobile=False)


def plain(c) -> None:
    """The desktop browser again, the size kept: no phone User-Agent, no touch (a page first measured as a phone page that turned out to be
    a desktop one)."""
    c.call("Emulation.setTouchEmulationEnabled", enabled=False)
    c.call("Emulation.setUserAgentOverride", userAgent="")


def bars(c, hidden: bool) -> None:
    try:
        c.call("Emulation.setScrollbarsHidden", hidden=hidden)
    except OSError:
        pass   # a Chrome without it: the bars stay, the width takes them into account (clientWidth)


def clear(c) -> None:
    """Everything back to the worker's own (an explicit reset: a clear alone left a size set by a connection that died, 2026-10-10;
    the scrollbars shown again; the cores go with the connection, there is no value that resets them)."""
    c.call("Emulation.setTouchEmulationEnabled", enabled=False)
    c.call("Emulation.setUserAgentOverride", userAgent="")
    bars(c, False)
    c.call("Emulation.setDeviceMetricsOverride", width=0, height=0, deviceScaleFactor=0, mobile=False)
    c.call("Emulation.clearDeviceMetricsOverride")
