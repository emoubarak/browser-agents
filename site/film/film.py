#!/usr/bin/env python3
"""The films of the pages by job, in one command: a real run of Browsie on a made-up site, filmed once for everything.

    site/film/film.py prices sell homes      # the jobs of site/film/jobs/*.toml, three at a time: run, cut, encode, contact sheet
    site/film/film.py --cut prices           # cuts again from the last take (30 s), after a change of the toml
    site/film/film.py --take prices          # films only

One run gives the day and the night, the computer and the phone: six cameras watch the same task, and what the night page sends is answered with
what the day page got. The demo site says when a page opens, when a box is filled in and when something is sent (/_ev), so no moment is looked for by
hand. Out: assets/<job>-{day,night}(-tall).mp4 and .webp, menu picture, films.json (where each chapter starts).
"""
import argparse, asyncio, base64, collections, glob, json, os, re, subprocess, sys, time, tomllib
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
STUDIO = Path(os.environ.get("BROWSIE_STUDIO", Path.home() / "scratch/browsie-film-2027"))   # the demo instance and the takes
ASSETS = HERE.parent / "public/assets"
APP = "http://127.0.0.1:8170"
LIGHTS = ("day", "night")
SIZE = {"pc": (1200, 700), "lv": (1200, 700), "ph": (390, 720)}


def job(name):
    return {"name": name, "files": [], "follow": "", "max": 240, **tomllib.loads((HERE / f"jobs/{name}.toml").read_text())}


# ---------------------------------------------------------------- the take
READ = """async ms=>{const w=t=>new Promise(k=>setTimeout(k,t)),vis=e=>e.offsetParent!==null;
const ans=[...document.querySelectorAll('.answer,.result,.md,.reply,[data-answer]')].filter(vis).pop()||document.querySelector('main');let s=ans;while(s&&!(s.scrollHeight>s.clientHeight+40&&/auto|scroll/.test(getComputedStyle(s).overflowY)))s=s.parentElement;s=s||document.scrollingElement;
const box=()=>Math.max(0,s.getBoundingClientRect().top),y=e=>s.scrollTop+e.getBoundingClientRect().top-box(),go=(to,d)=>new Promise(k=>{const a=s.scrollTop,t0=performance.now();to=Math.max(0,Math.min(to,s.scrollHeight-s.clientHeight));(function f(n){const u=Math.min(1,(n-t0)/d),e=u*u*u*(u*(6*u-15)+10);s.scrollTop=a+(to-a)*e;u<1?requestAnimationFrame(f):k()})(t0)});
const more=[...document.querySelectorAll('summary,button')].filter(e=>vis(e)&&/More details/.test(e.textContent)).pop();if(more)more.click();await w(300);
const who=[...document.querySelectorAll('b,strong,span')].filter(e=>vis(e)&&e.textContent.trim()==='Browsie'&&s.contains(e)).pop();s.scrollTop=Math.max(0,y(who||ans)-(who?70:90));await w(120);
const comp=[...document.querySelectorAll('.composer,form:has(textarea)')].filter(vis).pop(),floor=Math.min(innerHeight,comp?comp.getBoundingClientRect().top:1e9)-14,a=ans.getBoundingClientRect(),
ends=[...ans.querySelectorAll('li,tr,p,h2,h3')].filter(vis).map(e=>e.getBoundingClientRect().bottom).filter(b=>b<=floor),head={x:a.left,y:(who||ans).getBoundingClientRect().top,top:a.top,w:a.width,end:Math.max(a.top+80,...ends)};
await w(ms);const out=[...document.querySelectorAll('h1,h2,h3,h4,strong,b')].filter(e=>vis(e)&&/left out|not solid|excluded|skipped/i.test(e.textContent)).pop();if(out&&y(out)-s.scrollTop>s.clientHeight*.55){await go(y(out)-150,1500)}await w(ms*.6);return head}"""
EYE = """(()=>{const e=document.querySelector('.ball .b'),r=e&&e.getBoundingClientRect(),t=[...document.querySelectorAll('.tile,.cell')].filter(x=>!x.classList.contains('off'));
return [r?r.x+r.width/2:0,r?r.y+r.height/2:0,document.querySelector('#what')?.textContent||'',t.length&&t.every(x=>x.classList.contains('past'))?1:0,t.length]})()"""


class Take:
    def __init__(self, j):
        self.j, self.dir, self.ev, self.t0 = j, STUDIO / "takes" / j["name"], [], time.time()
        self.dir.mkdir(parents=True, exist_ok=True)
        for f in self.dir.glob("*.*"):
            f.unlink()
        self.track, self.answers, self.count = [], collections.defaultdict(asyncio.Queue), {}

    def now(self): return round(time.time() - self.t0, 3)

    def log(self, k, s="day", **a):
        self.ev.append({"t": self.now(), "k": k, "s": s, **a})
        (self.dir / "events.json").write_text(json.dumps({"t0": self.t0, "events": self.ev}))

    def at(self, k, s="day", n=0): return [e for e in self.ev if e["k"] == k and e["s"] == s][n]

    async def cast(self, page, name, w, h):
        c = await page.context.new_cdp_session(page)

        async def ack(i):
            try: await c.send("Page.screencastFrameAck", {"sessionId": i})
            except Exception: pass

        def got(e):
            (self.dir / f"{name}-{int(self.now() * 1000):07d}.jpg").write_bytes(base64.b64decode(e["data"]))
            self.count[name] = self.count.get(name, 0) + 1
            asyncio.ensure_future(ack(e["sessionId"]))
        c.on("Page.screencastFrame", got)
        await c.send("Page.startScreencast", {"format": "jpeg", "quality": 88, "maxWidth": w, "maxHeight": h, "everyNthFrame": 2})

    # the night page does what the day page does, but asks nothing: it is given the day page's answers
    async def heard(self, r):
        q = r.request
        if q.method in ("POST", "PUT", "DELETE", "PATCH") and "/api/" in q.url:
            try: body = await r.body()
            except Exception: body = b""
            await self.answers[q.method, q.url.split("?")[0]].put((r.status, r.headers, body))

    async def echo(self, route):
        q = route.request
        if q.method not in ("POST", "PUT", "DELETE", "PATCH") or "/api/uploads" in q.url:   # its own copy of the files, which no task uses
            return await route.continue_()
        code, heads, body = await asyncio.wait_for(self.answers[q.method, q.url.split("?")[0]].get(), 30)
        await route.fulfill(status=code, headers={"content-type": heads.get("content-type", "application/json")}, body=body)

    async def press(self, s, loc, what):
        b = await loc.bounding_box()
        x, y = b["x"] + b["width"] / 2, b["y"] + b["height"] / 2
        self.log("tap", s, x=x, y=y, what=what)
        await asyncio.sleep(.3)
        await self.pc[s].mouse.click(x, y)

    async def both(self, fn): return await asyncio.gather(*[fn(s, self.pc[s]) for s in LIGHTS])

    async def say(self, text):
        async def one(s, p):
            box = p.locator("textarea:visible").last
            await box.click()
            self.log("type", s)
            await box.type(text, delay=14)
            self.log("typed", s)
            await asyncio.sleep(.4)
            await self.press(s, p.locator('button[aria-label*="end" i]:visible, .composer button[type=submit]:visible, form:has(textarea) button[type=submit]:visible').last, "send")
        await self.both(one)

    async def eye(self):
        while True:
            try: self.track.append([self.now()] + await self.lv["day"].evaluate(EYE))
            except Exception: pass
            await asyncio.sleep(.07)

    async def watch(self, old=""):
        """Finds the live page of the running task and puts both full-size cameras on it."""
        a, end = self.pc["day"], time.time() + 70
        while time.time() < end:
            q = a.locator("iframe:visible").first
            src = await q.get_attribute("src") if await q.count() else None
            if src and src != old:
                break
            async def opened(s, p):
                if not await p.locator("iframe:visible").count() and await p.locator("a[data-live]:visible").count():
                    await p.locator("a[data-live]:visible").last.click()
            await self.both(opened)
            await asyncio.sleep(.25)
        else:
            raise TimeoutError("no live page")
        self.log("iframe", **await a.locator("iframe:visible").first.bounding_box())
        await asyncio.gather(*[self.lv[s].goto(src if src.startswith("http") else APP + src) for s in LIGHTS])
        self.log("watch")
        return src

    async def until(self, text, most):
        end = time.time() + most
        while time.time() < end:
            if await (self.pc["day"].locator(text) if text.startswith("[") else self.pc["day"].get_by_text(text)).count():
                return
            await asyncio.sleep(.4)
        raise TimeoutError(f"{text} not seen in {most} s")

    async def phones(self, url, n):
        await asyncio.gather(*[self.ph[s].goto(url.replace("/#", f"/?{n}#")) for s in LIGHTS])

    async def approve(self, url):
        await self.until("[data-sign]", self.j["max"])
        self.log("waits")
        await asyncio.gather(asyncio.sleep(2.2), self.phones(url, "w"))
        await asyncio.sleep(1.2)
        await asyncio.gather(*[self.ph[s].screenshot(path=self.dir / f"card-{s}.png") for s in LIGHTS])

        async def one(s, p):
            k = p.locator("[data-sign]:visible").first
            await k.evaluate("e=>e.scrollIntoView({behavior:'smooth',block:'center'})")
            await asyncio.sleep(1.7)
            self.log("card", s, **await k.bounding_box())
            await self.press(s, k, "approve")
            await asyncio.sleep(1)
            c = p.locator("dialog[open] .btn.pri, dialog[open] button:has-text('Approve')").last
            if await c.count():
                await self.press(s, c, "confirm")
            self.log("approved", s)
        await self.both(one)

    async def run(self):
        from playwright.async_api import async_playwright
        exe = sorted(glob.glob(os.path.expanduser("~/.cache/ms-playwright/chromium_headless_shell-*/*/*headless-shell")))[-1]
        j, ok = self.j, False
        async with async_playwright() as p:
            big, small = [await p.chromium.launch(executable_path=exe, args=[f"--force-device-scale-factor={k}"]) for k in (1.6, 2)]
            self.pc, self.ph, self.lv, eyes = {}, {}, {}, None
            for s in LIGHTS:
                look = {"color_scheme": "light" if s == "day" else "dark", "locale": "en-US"}
                c = await big.new_context(viewport={"width": 1200, "height": 700}, device_scale_factor=1.6, **look)
                m = await small.new_context(viewport={"width": 390, "height": 720}, is_mobile=True, has_touch=True, device_scale_factor=2, **look)
                await c.add_init_script("localStorage.setItem('browsie_sidebar_collapsed','1')")
                self.pc[s], self.lv[s], self.ph[s] = await c.new_page(), await c.new_page(), await m.new_page()
                await self.lv[s].set_viewport_size({"width": 1200, "height": 700})
            self.pc["day"].on("response", lambda r: asyncio.ensure_future(self.heard(r)))
            await self.pc["night"].route("**/api/**", self.echo)
            try:
                await self.both(lambda s, p: p.goto(APP + "/#new"))
                await asyncio.sleep(1.2)
                for s in LIGHTS:
                    await self.cast(self.pc[s], f"pc-{s}", 1920, 1120)
                    await self.cast(self.lv[s], f"lv-{s}", 1920, 1120)
                    await self.cast(self.ph[s], f"ph-{s}", 780, 1440)
                await asyncio.sleep(.5)
                if j["files"]:
                    async def add(s, p):
                        await self.press(s, p.locator("[data-plus]").first, "plus")
                        await asyncio.sleep(.8)
                        async with p.expect_file_chooser() as f:
                            await self.press(s, p.locator("[data-add-files]").first, "add")
                        await (await f.value).set_files([str(HERE / "demo" / x) for x in j["files"]])
                        self.log("files", s)
                        await asyncio.sleep(1.2)
                    await self.both(add)
                await self.say(j["goal"])
                await asyncio.gather(*[self.pc[s].wait_for_url("**/#tasks/*", timeout=25000) for s in LIGHTS])
                url = APP + "/" + self.pc["day"].url.split("/", 3)[3]
                self.task = re.search(r"tasks/(\d+)", url)[1]
                await self.phones(url, "a")
                self.log("task", url=url)
                src = await self.watch()
                eyes = asyncio.create_task(self.eye())
                if j.get("approve") and not j["follow"]:
                    await self.approve(url)
                await self.until("Done in", j["max"])
                self.log("done")
                await self.phones(url, "d")
                await asyncio.sleep(1.5)
                if j["follow"] or not j.get("approve"):
                    self.log("read")
                    heads = await asyncio.gather(*[q[s].evaluate(READ, 3000) for q in (self.pc, self.ph) for s in LIGHTS])
                    for h, (q, s) in zip(heads, [(q, s) for q in ("pc", "ph") for s in LIGHTS]):
                        self.log("answer", s, cam=q, **h)
                    self.log("read-end")
                    text = await self.pc["day"].evaluate("document.querySelector('main').innerText")
                    (self.dir / "answer.txt").write_text(text)
                    for r in j.get("must", []):
                        if not re.search(r, text, re.I | re.S):
                            raise ValueError(f"the answer lacks {r!r}")
                if j["follow"]:
                    await self.say(j["follow"])
                    await self.watch(src)
                    await self.approve(url)
                end = time.time() + 40
                while j.get("approve") and time.time() < end and not (self.track and self.track[-1][3] == "Done" and not self.track[-1][4]):
                    await asyncio.sleep(.2)
                await asyncio.sleep(1.2)
                ok = True
            except Exception as e:
                self.log("FAIL", why=repr(e)[:300])
                await asyncio.gather(*[self.pc[s].screenshot(path=self.dir / f"fail-{s}.png") for s in LIGHTS])
                print(j["name"], "FAIL", repr(e)[:200], flush=True)
            finally:
                if eyes: eyes.cancel()
                (self.dir / "track.json").write_text(json.dumps(self.track))
                self.log("end", n=self.count)
                await big.close(), await small.close()
        # what the demo site saw, on the same clock
        seen = []   # the site itself, and the pretend proxy for the pages read many at once
        for c in ("browsiefilm_site", "browsiefilm_exit"):
            out = subprocess.run(["podman", "logs", "--since", str(int(self.t0)), c], capture_output=True, text=True)
            seen += [json.loads(x) for x in re.findall(r"_ev (\{.*?\})", out.stdout + out.stderr) if "favicon" not in x]
        seen.sort(key=lambda e: e["t"])
        (self.dir / "site.json").write_text(json.dumps([{**e, "t": round(e["t"] - self.t0, 3)} for e in seen if re.search(j["site"], e["host"]) and e["t"] >= self.t0]))
        print(f"{j['name']}: {'filmed' if ok else 'FAILED'} in {self.now():.0f} s, frames {self.count}", flush=True)
        return ok


def take(name):
    for n in range(int(os.environ.get('TRIES', 3))):
        for h in job(name)["site"].split("|"):
            subprocess.run(["podman", "exec", "browsiefilm_site", "python3", "-c", f"import urllib.request as u; u.urlopen(u.Request('http://127.0.0.1/_reset',b'',{{'Host':'{h}.example'}}))"], capture_output=True)
        if asyncio.run(Take(job(name)).run()):
            return True
    return False


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("jobs", nargs="+")
    a.add_argument("--cut", action="store_true")
    a.add_argument("--take", action="store_true")
    a = a.parse_args()
    t = time.time()
    if not a.cut:
        with ProcessPoolExecutor(3) as ex:
            good = [n for n, ok in zip(a.jobs, ex.map(take, a.jobs)) if ok]
    else:
        good = a.jobs
    if good and not a.take:
        import cut
        cut.main([job(n) for n in good])
    print(f"{len(good)} of {len(a.jobs)} in {time.time() - t:.0f} s")
    sys.exit(len(good) != len(a.jobs))
