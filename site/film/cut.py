"""Cuts a take of film.py: four films (computer or phone, day or night), the close-ups, the menu picture, one contact sheet to look at.
Waits are cut and the camera moves closer; nothing on the screen is redrawn, except the soft ring where the person clicks."""
import json
import os
import re
import subprocess
import time
from bisect import bisect_right
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import cv2
import numpy as np

from film import ASSETS, HERE, LIGHTS, SIZE, STUDIO

FPS = 30
SHAPE = {"wide": (1680, 980), "tall": (780, 1040)}
PHOTO, WORDS = [26, 84, 610], [640, 84, 532]   # where a page of the demo sites (.one) has its photo and its words, in the live view
ease = lambda u: (lambda v: v * v * v * (v * (6 * v - 15) + 10))(min(1, max(0, u)))


class Reel:
    def __init__(self, j, light):
        self.j, self.s, self.dir = j, light, STUDIO / "takes" / j["name"]
        d = json.loads((self.dir / "events.json").read_text())
        self.ev = d["events"]
        self.site = json.loads((self.dir / "site.json").read_text())
        self.track = json.loads((self.dir / "track.json").read_text())
        self.tt = [x[0] for x in self.track]
        self.cams = {}
        for n in SIZE:
            fs = sorted(self.dir.glob(f"{n}-{light}-*.jpg"))
            self.cams[n] = ([int(f.stem.rsplit("-", 1)[1]) / 1000 for f in fs], fs)
        self.cache = {}

    def at(self, k, n=0, **w):
        L = [e for e in self.ev if e["k"] == k and (e["s"] == self.s or not any(x["k"] == k and x["s"] == self.s for x in self.ev)) and all(e.get(a) == b for a, b in w.items())]
        return L[n]

    def t(self, k, n=0, **w): return self.at(k, n, **w)["t"]

    # the live page: when a page of the site is really lit on the screen, for how long
    def state(self, t): return self.track[max(0, bisect_right(self.tt, t) - 1)]

    def moment(self, name, n=0, after=0):
        L = [e for e in self.site if re.fullmatch(name, e["k"]) and e["t"] > after]
        if not L: raise SystemExit(f"{self.j['name']}: the demo site never said {name!r}. It said: {[e['k'] for e in self.site]}")
        return L[n]["t"]

    def lit(self, t, need=.9, late=.55):
        """First time after t when the live page is lit, and how long it stays so without another page opening."""
        t += late
        end = self.tt[-1]
        while t < end and self.state(t)[4]: t += .07
        b = t
        nxt = min([e["t"] + .35 for e in self.site if e["k"].startswith("open") and e["t"] + .35 > t + .1], default=end)
        while b < min(end, nxt) and not self.state(b)[4]: b += .07
        return t, max(need, b - t)

    def frame(self, cam, t):
        T, F = self.cams[cam]
        f = F[max(0, bisect_right(T, t) - 1)]
        if f not in self.cache:
            if len(self.cache) > 6: self.cache.pop(next(iter(self.cache)))
            self.cache[f] = cv2.imread(str(f))
        return self.cache[f]

    def crop(self, cam, t, x, y, w, size):
        """A window of a camera, in its css px, at the shape asked."""
        W, H = size
        im = self.frame(cam, t)
        k = im.shape[1] / SIZE[cam][0]
        m = np.float32([[W / (w * k), 0, -x * W / w], [0, W / (w * k), -y * W / w]])
        if w * k > W * 1.02:   # smaller than filmed: average the pixels, then place
            r = W / (w * k)
            im = cv2.resize(im, None, fx=r, fy=r, interpolation=cv2.INTER_AREA)
            m = np.float32([[1, 0, -x * W / w], [0, 1, -y * W / w]])
        out = cv2.warpAffine(im, m, (W, H), flags=cv2.INTER_LINEAR if w * k > W * 1.02 else cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
        if cam == "pc":
            for e in self.ev:
                u = (t - e["t"] - .08) / .62
                if e["k"] == "tap" and e["s"] == self.s and 0 <= u < 1:
                    self.ring(out, (e["x"] - x) * W / w, (e["y"] - y) * W / w, u, W / w)
        return out

    def ring(self, im, x, y, u, z):
        ink = (240, 246, 251) if self.s == "night" else (17, 22, 29)
        a, over, c, r = .58 * (1 - ease(max(0, (u - .35) / .65))), im.copy(), (int(x * 8), int(y * 8)), int((9 + 15 * ease(u)) * z * 8)
        cv2.circle(over, c, r, ink, -1, cv2.LINE_AA, 3)
        cv2.addWeighted(over, a * .55, im, 1 - a * .55, 0, im)
        cv2.circle(over := im.copy(), c, r, ink, max(1, int(2.2 * z)), cv2.LINE_AA, 3)
        cv2.addWeighted(over, a, im, 1 - a, 0, im)


# ---------------------------------------------------------------- the scenes: each gives its shots, [camera, from, to, seconds, options]
def scenes(r, kind):
    """The story of the toml, as shots. A scene with « * » opens a chapter."""
    wide, out, last = kind == "wide", [], 0
    files = bool(r.j["files"])
    stack = {"stack": r.j.get("stack", [PHOTO, WORDS])}
    for name in r.j["story"]:
        new = name.startswith("*")
        name, _, arg = name.lstrip("*").partition(":")
        shots = []
        if name == "ask":
            a, b, c = r.t("type"), r.t("typed"), r.t("tap", what="send")
            if wide:
                y = 118 if files else 130
                if files: shots.append(["pc", r.t("files") - .1, r.t("files") + .9, 1, {"rect": [242, y, 760]}])
                shots += [["pc", a + .05, b + .1, 2.6, {"rect": [242, y, 760], "fade": .1}], ["pc", c - .3, c + .1, .6, {"rect": [242, y, 760], "fade": .1}]]
            else:
                t = max(r.t("task") + .8, r.t("watch") - 6)   # once it works: before that, it only says it starts
                shots.append(["ph", t, t + 1.8, 2.1, {"rect": [0, 40 if files else 0, 390]}])
        elif name == "open":      # from the app into the page it is on, until this page of the site is lit
            t, d = r.lit(r.moment(arg, after=r.t("watch") - 8))
            end = t + d - .08
            t = max(t, r.t("watch") + 1.6)
            d = end - t
            if d < 1.2: t, d = end + .1, .4     # lit for a moment only: its last instants, slowed down (the picture comes and dims half a second after the page says so)
            if wide: m = t + min(d / 2, .6); shots += [["pc", t + .1, m, 1.1, {"zoom": 1, "fade": .3}], ["lv", m, t + min(d, 2), 1.5, {}]]   # never before the page is there: an empty pane tells nothing
            else: shots.append(["lv", t, t + min(d, 1.6), 1.7, {"fade": .3, "follow": 1}])
            last = t
        elif name == "pages":     # some of the pages it opens, one after the other. pages:5, or pages:6:open /item/.*
            n, _, which = arg.partition(":")
            L = []
            for e in r.site:
                if re.fullmatch(which or "open /.+/.+", e["k"]) and e["k"] not in [x[1] for x in L] and e["t"] > last and e["t"] < r.t("done" if r.j["follow"] else "end"): L.append((e["t"], e["k"]))
            for t, _ in L[:int(n)]:
                t, d = r.lit(t)
                shots.append(["lv", t, t + min(d, 1), 1.05, {"fade": .16, **({} if wide else stack)}])
            last = L[min(len(L), int(n)) - 1][0] if L else last
        elif name == "swarm":     # many pages read at once
            S = [x[0] for x in r.track if x[3].endswith("pages at once")]
            a, b = S[0] + .7, S[-1] - .1
            shots.append(["lv", a, b, min(4.2, max(2.6, b - a)), {"fade": .3, "rect": [60, 0, 1080]} if wide else {"fade": .2, "parts": [[88, 4, 680, 556, 14, 170, 752], [420, 572, 360, 44, 164, 815, 452]]}])
        elif name == "live":      # one moment of the page: live:typed, live:open /item/d05. The camera goes to the words
            t, d = r.lit(r.moment(arg, after=last if arg.startswith("open") else r.t("type", -1)), late=.3)
            o = {"rect": [0, 0, 1200], "to": r.j.get("close", [560, 20, 640])}
            shots.append(["lv", t, t + min(d, 2.4), 2.7, {"fade": .3, **(o if wide else stack)}])
            last = t
        elif name == "form":      # a form fills in: from its first box to the last, then a look at it
            arg, _, h = arg.partition(":")   # form:6, or form:6:threadly when several sites have one; form:6:tallybook#2 for its second form
            h, _, k = h.partition("#")
            L = [e for e in r.site if h in e["host"] and e["t"] > r.t("watch")]
            if k: cuts = [0] + [e["t"] for e in L if e["k"].startswith("sent")] + [1e9]; L = [e for e in L if cuts[int(k) - 1] < e["t"] < cuts[int(k)]]
            L = [e["t"] for e in L if re.match("typed|photos", e["k"])]
            a, b = L[0] - .5, L[-1] + .7
            shots += [["lv", a, b, float(arg or 6), {"fade": .3, **({} if wide else stack)}], ["lv", b, b + .6, 2.1, {"rect": [0, 0, 1200], "to": r.j.get("close", [520, 20, 680])} if wide else stack]]
        elif name == "answer":
            a = r.at("answer", cam="pc" if wide else "ph")
            t = r.t("read") + .8
            if wide: shots.append(["pc", t, t + 3.6, 3.8, {"rect": [a["x"] - 34, max(0, a["y"] - 16), 860], "fade": .35}])
            else: shots.append(["ph", t, t + 4, 4, {"rect": [0, max(0, a["y"] - 60), 390], "fade": .35}])
        elif name == "foot":      # the end of the answer: its last lines and the table it can be taken away in, as the page shows it before it is read from the top
            t = r.t("read") - .5
            shots.append(["pc", t, t + .6, 3, {"rect": [230, 96, 820] if wide else [252, 62, 430], "fade": .35}])
        elif name == "follow":
            a, b, c = r.t("type", -1), r.t("typed", -1), [e for e in r.ev if e["k"] == "tap" and e["what"] == "send" and e["s"] == r.s][-1]["t"]
            if wide: shots.append(["pc", a + .1, c + .25, 2.6, {"rect": [215, 222, 820], "fade": .2}])
        elif name == "approve":
            c, a, k = r.at("card"), r.t("tap", what="approve"), r.t("tap", what="confirm")
            if wide: shots += [["pc", a - 1.5, a + .3, 1.9, {"rect": [56, max(0, min(700 - 373, c["y"] - 285)), 640], "fade": .35}], ["pc", k - .6, k + .4, 1.2, {"rect": [300, 125, 800], "fade": .2}]]
            else: shots.append(["pc", a - 1.5, a + .3, 2, {"rect": [56, max(0, min(700 - 677, c["y"] - 560)), 508], "fade": .35}])
        elif name == "sent":      # the page once it is done, and Browsie says so
            t = next((x[0] for x in r.track if x[0] > r.t("approved") and x[3] == "Done" and not x[4]), None) or r.tt[-1]
            shots.append(["lv", t + .2, t + .5, 2.8, {"fade": .4, **({"rect": [60, 0, 1090], "to": r.j.get("close", [560, 20, 640])} if wide else stack)}])
        else: raise SystemExit(f"unknown scene {name}")
        for i, s in enumerate(shots): out.append((s, new and i == 0, name))
    return out


def picture(r, kind, cam, t, u, o, hold):
    W, H = SHAPE[kind]
    w = SIZE[cam][0]
    if "stack" in o:      # a phone's film: the photo of the page above its words, both straight from the same picture
        a, b = o["stack"]
        top = o.get("top", 560)
        return np.vstack([r.crop(cam, t, *a, (W, top)), r.crop(cam, t, *b, (W, H - top))])
    if "parts" in o:      # pieces of the same picture laid out again on its own ground
        im = r.frame(cam, t)
        k = im.shape[1] / w
        out = np.full((H, W, 3), im[int(560 * k), int(20 * k)], np.uint8)
        for x, y, z, h, X, Y, Z in o["parts"]:
            p = r.crop(cam, t, x, y, z, (Z, round(h * Z / z)))
            out[Y:Y + p.shape[0], X:X + Z] = p[:, :W - X]
        return out
    if "zoom" in o:       # from the whole app to its live page, which ends up filling the frame
        f, e = r.at("iframe"), ease(u)
        z = 1 + (SIZE["lv"][0] / f["width"] - 1) * e
        v = 1200 / z
        x, y = 600 + (f["x"] + f["width"] / 2 - 600) * e - v / 2, 350 + (f["y"] + f["height"] / 2 - 350) * e - v * H / W / 2
        return r.crop("pc", t, min(1200 - v, max(0, x)), min(700 - v * H / W, max(0, y)), v, (W, H))
    if "follow" in o:     # the phone's frame stays around the ball
        z = SIZE[cam][1] * W / H
        want = r.state(t)[1] or w / 2
        hold["x"] = hold.get("x", want) + (want - hold.get("x", want)) * .055
        return r.crop(cam, t, min(w - z, max(0, hold["x"] - z / 2)), 0, z, (W, H))
    a = o.get("rect", [0, 0, w])
    b, e = o.get("to", a), ease(u)
    return r.crop(cam, t, *[p + (q - p) * e for p, q in zip(a, b)], (W, H))


def film(j, light, kind):
    cv2.setNumThreads(2)
    r, (W, H), last, n, marks, hold, looks = Reel(j, light), SHAPE[kind], None, 0, [], {}, []
    name = f"{j['name']}-{light}{'-tall' if kind == 'tall' else ''}"
    out = ASSETS / f"{name}.mp4"
    x = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "slow",
                          "-tune", "animation", "-crf", "29", "-threads", "4", "-pix_fmt", "yuv420p", "-movflags", "+faststart", "-an", str(out)], stdin=subprocess.PIPE)
    poster = None
    for (cam, a, b, secs, o), new, what in scenes(r, kind):
        N, F, prev = max(2, round(secs * FPS)), int(o.get("fade", .25) * FPS) if last is not None else 0, last
        if new: marks.append(round(n / FPS, 2))
        for i in range(N):
            u = i / (N - 1)
            im = picture(r, kind, cam, a + (b - a) * u, u, o, hold)
            if i < F: im = cv2.addWeighted(prev, 1 - ease((i + 1) / F), im, ease((i + 1) / F), 0)
            x.stdin.write(im.tobytes())
            last = im
            n += 1
            if i == N * 3 // 4: looks.append((what, n / FPS, cv2.resize(im, (round(260 * W / H), 260), interpolation=cv2.INTER_AREA)))
        if poster is None and what == j.get("poster", "ask"): poster = last
    for _ in range(int(1.3 * FPS)):
        x.stdin.write(last.tobytes())
        n += 1
    x.stdin.close()
    if x.wait(): raise SystemExit(f"ffmpeg failed on {name}")
    cv2.imwrite(str(out.with_suffix(".webp")), poster if poster is not None else last, [cv2.IMWRITE_WEBP_QUALITY, 82])
    return name, marks, round(n / FPS, 1), out.stat().st_size // 1024, looks


def menu(j):
    """The picture of the « Use cases » menu: a piece of the first page it opens, or of the moment menu_at says. menu = [x, y, width] in the toml."""
    r = Reel(j, "day")
    t, d = r.lit(r.moment(j.get("menu_at", "open /"), after=r.t("watch") - 8))
    im = r.crop("lv", t + min(d, 1.2), *j.get("menu", [300, 60, 600]), (480, 300))
    cv2.imwrite(str(ASSETS / f"menu-{j['name']}.webp"), im, [cv2.IMWRITE_WEBP_QUALITY, 82])
    return [("menu", im)]


def sheet(j, films, shots):
    """Everything to look at, in one picture: a frame of each scene in the four films, then the picture of the menu."""
    rows = []
    for name, marks, secs, kb, looks in films:
        tiles = []
        for what, t, im in looks:
            im = cv2.copyMakeBorder(im, 20, 0, 0, 4, cv2.BORDER_CONSTANT, value=(210, 130, 120))
            cv2.putText(im, f"{what} {t:.1f}", (3, 14), cv2.FONT_HERSHEY_SIMPLEX, .42, (255, 255, 255), 1, cv2.LINE_AA)
            tiles.append(im)
        rows.append(np.hstack(tiles))
    line = []
    for name, im in shots:
        im = cv2.resize(im, (round(im.shape[1] * 260 / im.shape[0]), 260), interpolation=cv2.INTER_AREA)
        im = cv2.copyMakeBorder(im, 20, 0, 0, 4, cv2.BORDER_CONSTANT, value=(210, 130, 120))
        cv2.putText(im, name, (3, 14), cv2.FONT_HERSHEY_SIMPLEX, .42, (255, 255, 255), 1, cv2.LINE_AA)
        line.append(im)
    rows += [np.hstack(line[i:i + 6]) for i in range(0, len(line), 6)]
    w = max(x.shape[1] for x in rows)
    f = STUDIO / f"takes/{j['name']}.png"
    cv2.imwrite(str(f), np.vstack([cv2.copyMakeBorder(x, 0, 4, 0, w - x.shape[1], cv2.BORDER_CONSTANT, value=(210, 130, 120)) for x in rows]))
    return f


def main(jobs):
    t = time.time()
    book = HERE / "films.json"
    data = json.loads(book.read_text()) if book.exists() else {}
    with ProcessPoolExecutor(6) as ex:
        films = {j["name"]: [ex.submit(film, j, s, k) for s in LIGHTS for k in SHAPE] for j in jobs}
        shots = {j["name"]: [ex.submit(menu, j)] for j in jobs}
        for j in jobs:
            F = [f.result() for f in films[j["name"]]]
            by = {f[0]: f for f in F}
            n = j["name"]
            data[n] = {"wide": by[f"{n}-day"][1], "tall": by[f"{n}-day-tall"][1], "seconds": round(by[f"{n}-day"][2])}
            for a, b in ((f"{n}-day", f"{n}-night"), (f"{n}-day-tall", f"{n}-night-tall")):
                if abs(by[a][2] - by[b][2]) > .15: print(f"  {n}: day and night differ, {by[a][2]} s and {by[b][2]} s")
            print(f"{n}: " + ", ".join(f"{f[0][len(n) + 1:]} {f[2]} s {f[3]} KB" for f in F), "chapters", data[n]["wide"], data[n]["tall"])
            print("  look:", sheet(j, F, [x for f in shots[n] for x in f.result()]))
    book.write_text(json.dumps(data, indent=1) + "\n")
    print(f"cut in {time.time() - t:.0f} s")
