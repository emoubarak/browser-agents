/* Neko screen watchdog (issue #164). Loaded by Neko's own page (the Containerfile adds it to /var/www/index.html), so it
 * runs wherever the screen is opened: straight from the back-office link, a Telegram link, or the take-over page's iframe.
 *
 * Why: when the media connection dies while the browser stays up (the viewer's `tailscaled` restarted, a Wi-Fi change),
 * Neko's client only logs « ICE connection state changed: disconnected » and keeps the last frame on screen: no message and
 * no reconnection. Its websocket `onclose` handler is a bound function that is never called, so a dead socket is silent too.
 *
 * What it does: it watches the page's WebRTC peer connection and Neko's websocket. Media lost for more than GRACE ms (or the
 * websocket closed) -> a banner says « Video connection lost », then the page reloads as soon as the host answers again (a
 * reload logs back in with the link's own credentials/cookie and starts a new media session). After MAX_TRIES reloads that
 * never brought the video back, it stops and leaves the banner with a « Reload » button. Neko's own « kicked » / logout
 * messages are respected (no reload fighting an administrator).
 *
 * Plain script, no dependency, English text. Tunables are on `window.__nekoWatchdog` for the tests. */
(() => {
  "use strict";
  if (window.__nekoWatchdog) return;
  const HREF = location.href;   // the link as it was opened: Neko then takes its credentials off the address, and forgets the session when it gives up
  const W = window.__nekoWatchdog = {
    GRACE: 2000,        // ms the media may stay down before acting (ICE « disconnected » often heals by itself in a second or two)
    TICK: 500,          // ms between two checks
    PROBE: 1500,        // ms between two « does the host answer ? » probes while it does not
    PROBE_TIMEOUT: 2500,
    RETRY_WAIT: 6000,   // ms a page opened by a recovery reload gets to show a live stream before the next reload: once, then twice, up to
                        // four times as long, because a slow computer needs more than 6 s to connect and would be cut off every time
    MAX_TRIES: 20,      // reloads in a row that did not bring a connected stream back
    STABLE: 10000,      // ms connected before the retry counter goes back to zero
    reload: () => { if (HREF === location.href) location.reload(); else location.replace(HREF); },
    state: "starting",  // starting | live | lost | stopped
    log: [],
  };
  const KEY = "nekoWatchdog";
  const note = (m) => { W.log.push(Math.round(performance.now()) + " " + m); if (W.log.length > 50) W.log.shift(); };
  const ok = (s) => s === "connected" || s === "completed";

  // ---- what to watch: every RTCPeerConnection and Neko's websocket the page opens ----
  const peers = [];
  const sockets = [];
  let kicked = false;        // Neko told us to leave on purpose: never fight it
  let wsClosedAt = 0;
  const NativePC = window.RTCPeerConnection;
  if (NativePC) {
    window.RTCPeerConnection = new Proxy(NativePC, {
      construct(target, args, newTarget) {
        const pc = Reflect.construct(target, args, newTarget);
        peers.push(pc); note("peer created");
        return pc;
      },
    });
  }
  const NativeWS = window.WebSocket;
  window.WebSocket = new Proxy(NativeWS, {
    construct(target, args, newTarget) {
      const ws = Reflect.construct(target, args, newTarget);
      let path = "";
      try { path = new URL(String(args[0]), location.href).pathname; } catch (e) { /* not a URL: not ours */ }
      if (/\/ws$/.test(path)) {   // Neko's signalling socket (…/ws?password=…)
        sockets.push(ws); wsClosedAt = 0; kicked = false; note("ws created");
        ws.addEventListener("message", (e) => {
          try { const m = JSON.parse(e.data); if (m && m.event === "system/disconnect") { kicked = true; note("system/disconnect: " + m.message); } } catch (err) { /* binary or not JSON */ }
        });
        ws.addEventListener("close", () => { if (sockets[sockets.length - 1] === ws) { wsClosedAt = Date.now(); note("ws closed"); } });
      }
      return ws;
    },
  });

  // ---- banner ----
  let box = null, msg = null, btn = null;
  const banner = (text, withButton) => {
    if (!box) {
      box = document.createElement("div");
      box.setAttribute("role", "alert");
      box.style.cssText = "position:fixed;top:12px;left:50%;transform:translateX(-50%);z-index:2147483647;max-width:calc(100vw - 24px);" +
        "display:flex;gap:12px;align-items:center;padding:10px 14px;border-radius:12px;background:rgba(20,20,22,.92);color:#fff;" +
        "font:600 14px/1.3 -apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;box-shadow:0 6px 24px rgba(0,0,0,.4)";
      msg = document.createElement("span");
      btn = document.createElement("button");
      btn.textContent = "Reload";
      btn.style.cssText = "border:0;border-radius:8px;padding:7px 12px;font:inherit;background:#0a84ff;color:#fff;cursor:pointer";
      btn.onclick = () => { try { sessionStorage.removeItem(KEY); } catch (e) { /* private mode */ } W.reload(); };
      box.append(msg, btn);
    }
    msg.textContent = text;
    btn.hidden = !withButton;
    if (!box.isConnected) (document.body || document.documentElement).append(box);
  };
  const unbanner = () => { if (box && box.isConnected) box.remove(); };

  // ---- retry counter, kept across reloads ----
  const tries = () => { try { return JSON.parse(sessionStorage.getItem(KEY) || "{}").n | 0; } catch (e) { return 0; } };
  const setTries = (n) => { try { n ? sessionStorage.setItem(KEY, JSON.stringify({ n })) : sessionStorage.removeItem(KEY); } catch (e) { /* private mode */ } };

  // ---- state machine ----
  const pageStart = Date.now();
  let seenLive = false, lostSince = 0, liveSince = 0, probing = false, lastProbe = 0;
  const current = () => peers[peers.length - 1];
  const mediaUp = () => { const p = current(); return !!p && ok(p.iceConnectionState) && p.connectionState !== "failed" && p.connectionState !== "closed"; };
  const hostAnswers = async () => {
    const c = new AbortController(), t = setTimeout(() => c.abort(), W.PROBE_TIMEOUT);
    try {
      const r = await fetch("favicon-16x16.png?wd=" + Date.now(), { cache: "no-store", signal: c.signal });
      return r.ok;
    } catch (e) { return false; } finally { clearTimeout(t); }
  };
  const recover = async () => {
    if (probing || Date.now() - lastProbe < W.PROBE) return;
    probing = true; lastProbe = Date.now();
    try {
      if (await hostAnswers() && W.state === "lost") {
        const n = tries() + 1;
        if (n > W.MAX_TRIES) { W.state = "stopped"; banner("The video connection could not be restored.", true); note("gave up"); return; }
        setTries(n); note("reload " + n); W.reload();
      }
    } finally { probing = false; }
  };
  const tick = () => {
    if (W.state === "stopped") return;
    const now = Date.now();
    if (mediaUp()) {
      if (!seenLive) { seenLive = true; note("live"); }
      if (!liveSince) liveSince = now;
      if (W.state === "lost") { lostSince = 0; note("recovered by itself"); }
      unbanner();
      W.state = "live";
      if (now - liveSince > W.STABLE && tries()) setTries(0);
      return;
    }
    liveSince = 0;
    if (!seenLive) {
      // A page we reloaded ourselves that still has no stream (media down while the host answers): keep trying, otherwise it stays black.
      // So does a first connection that did not work out (a computer too busy to answer in time): Neko's client gives up after 15 s,
      // closes its socket and goes back to its sign-in form, black, for good. A refusal (wrong password) says so first: `kicked`.
      const p = current(), failed = !!wsClosedAt || (!!p && ["failed", "closed"].includes(p.connectionState));
      if ((tries() || failed) && !kicked) {
        banner(tries() ? "Video connection lost. Reconnecting…" : "The video did not connect. Trying again…", true);
        if (failed || now - pageStart > W.RETRY_WAIT * Math.min(tries(), 4)) { W.state = "lost"; recover(); }
      }
      return;
    }
    if (kicked) { W.state = "stopped"; return; }
    const socketDead = !!wsClosedAt;   // the signalling socket is gone as well: no point waiting for the grace period
    if (W.state === "live") { W.state = "lost"; lostSince = now; note("media lost"); }
    if (!lostSince) lostSince = now;
    if (now - lostSince >= W.GRACE || socketDead) {
      banner("Video connection lost. Reconnecting…", true);
      recover();
    }
  };
  setInterval(tick, W.TICK);
})();
