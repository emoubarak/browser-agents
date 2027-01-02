(function () {
  "use strict";
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };
  var root = document.documentElement;
  var still = matchMedia("(prefers-reduced-motion: reduce)").matches;

  // ---- light or dark. A film of the app has one cut per theme (`data-day`: the light one): it goes on from where it was
  // `data-tall`: the same film has an upright cut for phones, same names with « -tall » before the dot
  function cut(v, src) { return v.hasAttribute("data-tall") && innerWidth < 761 ? src.replace(/\.(\w+)$/, "-tall.$1") : src; }
  function dress(v) {
    var day = root.dataset.theme === "light", src = cut(v, day ? v.dataset.day : v.dataset.src), at = v.currentTime, on = !v.paused;
    v.poster = cut(v, day ? v.dataset.dayPoster : v.dataset.nightPoster);
    if (!v.getAttribute("src") || v.getAttribute("src") === src) return;
    v.src = src; v.currentTime = at; if (on) v.play().catch(function () {});
  }
  $$('[data-do="theme"]').forEach(function (b) {
    b.addEventListener("click", function () {
      var t = root.dataset.theme === "dark" ? "light" : "dark";
      root.dataset.theme = t; $$("video[data-day]").forEach(dress);
      try { localStorage.setItem("theme", t); } catch (e) {}
    });
  });

  // ---- the menu, or a note behind its « i », closes on a click elsewhere, on Escape, and once a link is chosen
  $$(".menu,.about").forEach(function (m) {
    document.addEventListener("click", function (e) { if (m.open && (!m.contains(e.target) || e.target.closest("a"))) m.open = false; });
    document.addEventListener("keydown", function (e) { if (e.key === "Escape" && m.open) { m.open = false; $("summary", m).focus(); } });
    m.addEventListener("focusout", function (e) { if (e.relatedTarget && !m.contains(e.relatedTarget)) m.open = false; });
  });

  // ---- copy
  function copied(b, text) {
    navigator.clipboard.writeText(text).then(function () {
      var use = $("use", b.querySelector(".i:last-child") || b);
      b.classList.add("did"); use.setAttribute("href", "#i-ok");
      setTimeout(function () { b.classList.remove("did"); use.setAttribute("href", "#i-copy"); }, 1600);
    }, function () {});
  }
  $$("[data-copy]").forEach(function (b) { b.addEventListener("click", function () { copied(b, $("#" + b.dataset.copy).textContent); }); });
  $$(".copy").forEach(function (b) { b.addEventListener("click", function () { copied(b, $("code", b.parentNode).textContent); }); });

  // ---- films: loaded and played only on screen
  $$("video[data-src]").forEach(function (v) {
    var reel = v.closest(".reel"), b = reel ? $(".hush", reel) : v.nextElementSibling, held = still; if (v.dataset.day) dress(v);
    function show() { b.classList.toggle("off", v.paused); b.setAttribute("aria-label", v.paused ? "Play the film" : "Pause the film"); }
    function play() { if (!v.src) v.src = cut(v, v.dataset.day && root.dataset.theme === "light" ? v.dataset.day : v.dataset.src); v.play().catch(function () {}); }
    v.addEventListener("play", show); v.addEventListener("pause", show); show();
    b.addEventListener("click", function () { held = !v.paused; if (held) v.pause(); else play(); });
    new IntersectionObserver(function (e) { if (!e[0].isIntersecting) v.pause(); else if (!held) play(); }, { rootMargin: "120px" }).observe(v);
  });

  // ---- « You left »: the request, the pages that add up, then the answer. Once, when it is on screen; without motion it is all there
  $$(".left .in").forEach(function (box) {
    if (still) return;
    var nums = $$("[data-to]", box);
    function put(k) { nums.forEach(function (n) { n.textContent = Math.round(n.dataset.to * k); }); }
    function step(n, ms) { setTimeout(function () { box.dataset.step = n; if (n === 2) read(); }, ms); }
    function read() {
      var from = performance.now();
      requestAnimationFrame(function go(now) { var k = Math.min(1, Math.max(0, (now - from) / 4200)); put(k); if (k < 1) requestAnimationFrame(go); else step(3, 500); });
    }
    box.dataset.step = 0; put(0);
    new IntersectionObserver(function (e, o) { if (e[0].isIntersecting) { o.disconnect(); step(1, 300); step(2, 1500); } }, { threshold: .45 }).observe(box);
  });

  // ---- a film and its moments: the line of each one fills as it plays, a click goes there
  $$(".reel").forEach(function (r) {
    var v = $("video", r), all = $$("[data-at]", r), at = function () { return all.map(function (b) { return +(innerWidth < 761 && b.dataset.tallAt || b.dataset.at); }); };
    function tell() {
      var t = v.currentTime, s = at(), k = 0; s.forEach(function (x, i) { if (t >= x - .05) k = i; });
      all.forEach(function (b, i) {
        var end = s[i + 1] || v.duration || s[i] + 1; b.style.setProperty("--p", i < k ? 1 : i > k ? 0 : Math.min(1, (t - s[i]) / (end - s[i])).toFixed(3));
        if (i === k) b.setAttribute("aria-current", "true"); else b.removeAttribute("aria-current");
      });
      if (!v.paused) requestAnimationFrame(tell);
    }
    all.forEach(function (b, i) { b.addEventListener("click", function () {
      if (!v.src) dress(v), v.src = v.src || cut(v, root.dataset.theme === "light" ? v.dataset.day : v.dataset.src);
      var go = function () { v.currentTime = at()[i]; v.play().catch(function () {}); tell(); }; if (v.readyState) go(); else { v.addEventListener("loadedmetadata", go, { once: true }); v.load(); }
    }); });
    v.addEventListener("play", tell); v.addEventListener("seeked", tell); tell();
  });

  // ---- the computer of the visitor
  var tabs = $$('[role="tab"]');
  function open(t, focus) {
    $$('[role="tab"]', t.parentNode).forEach(function (x) { var on = x === t; x.setAttribute("aria-selected", on); x.tabIndex = on ? 0 : -1; $("#" + x.getAttribute("aria-controls")).hidden = !on; });
    var st = $(".stage", $("#" + t.getAttribute("aria-controls"))); if (st) st.dispatchEvent(new Event("shown"));
    if (focus) t.focus();
  }
  tabs.forEach(function (t) {
    t.addEventListener("click", function () { open(t); });
    t.addEventListener("keydown", function (e) {
      var d = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
      if (d) { e.preventDefault(); var l = $$('[role="tab"]', t.parentNode); open(l[(l.indexOf(t) + d + l.length) % l.length], true); }
    });
  });
  if ($("#t-win")) {
    var ua = navigator.userAgent, phone = /Android|iPhone|iPad|Mobile/.test(ua) || (/Macintosh/.test(ua) && navigator.maxTouchPoints > 1);
    var os = phone ? null : /Windows/.test(ua) ? ["win", "Windows"] : /Macintosh/.test(ua) ? ["mac", "Mac"] : /Linux|X11/.test(ua) ? ["lin", "Linux"] : null;
    if (os) { open($("#t-" + os[0])); var get = $("[data-os] span"); if (get) get.textContent = "Get it for " + os[1]; }
  }

  // ---- the demo: three scenes, one ball in each
  var wait = function (ms) { return new Promise(function (ok) { setTimeout(ok, ms); }); };
  function small() { return .86; }
  // a ball that moves over the pages of one scene. to(element, x, y, size): x and y in shares of its box, size against its size at rest
  function rider(view) {
    var m = $(".mover", view), spot = null;
    function to(el, x, y, size, ms) {
      spot = [el, x, y, size]; ms = still ? 0 : ms || 0;
      var a = view.getBoundingClientRect(), b = el.getBoundingClientRect();
      if (!a.width) return Promise.resolve();
      m.style.setProperty("--t", ms + "ms");
      m.style.transform = "translate(" + (b.left - a.left + b.width * x) + "px," + (b.top - a.top + b.height * y) + "px) scale(" + size * (innerWidth < 761 ? .78 : 1) + ")";
      return wait(ms);
    }
    // pictures arrive, windows change: the ball stays on what it was doing
    new ResizeObserver(function () { if (spot) to(spot[0], spot[1], spot[2], spot[3], 0); }).observe(view);
    return { to: to, again: function () { if (spot) to(spot[0], spot[1], spot[2], spot[3], 0); }, glad: function (on) { $(".orb", m).classList.toggle("glad", on); } };
  }
  // starts a scene the first time it is on screen, tab open
  function first(stage, begin) {
    if (still) return begin();
    var seen = new IntersectionObserver(function (e) { if (e[0].isIntersecting) { seen.disconnect(); begin(); } }, { threshold: .35 });
    (document.fonts ? document.fonts.ready : Promise.resolve()).then(function () { seen.observe(stage); });
  }
  function firstButton(stage) { var c = $(".card:not([hidden]) button, .card:not([hidden]) .btn", stage) || $(".who", stage); c.focus({ preventScroll: true }); }

  // another tab is open: the scene waits for its turn
  async function onScreen(stage) { while (!stage.offsetParent) await wait(250); }

  // on a phone the cards come under the page: the scene keeps the room of its tallest moment, so that nothing below it moves
  function reserve(stage) {
    var cards = $$(".card", stage), fields = $$("[data-t]", stage), step = stage.dataset.step, tall = 0;
    function measure() {
      stage.style.minHeight = ""; if (!stage.offsetParent || innerWidth > 1100) return;
      var was = cards.map(function (c) { return c.hidden; }), now = fields.map(function (e) { return e.textContent; }); step = stage.dataset.step; tall = 0;
      fields.forEach(function (e, i) { e.textContent = full[i]; });
      cards.forEach(function (one) {
        cards.forEach(function (c) { c.hidden = c !== one; }); stage.dataset.step = one.dataset.card || "work"; tall = Math.max(tall, stage.offsetHeight);
      });
      cards.forEach(function (c, i) { c.hidden = was[i]; }); fields.forEach(function (e, i) { e.textContent = now[i]; }); stage.dataset.step = step;
      stage.style.minHeight = tall + "px";
    }
    var full = fields.map(function (e) { return e.textContent; }), width = innerWidth;
    measure(); document.fonts.ready.then(measure); stage.addEventListener("shown", measure);
    addEventListener("resize", function () { if (innerWidth !== width) { width = innerWidth; measure(); } });
  }

  // the person: adds the photos if any, writes the sentence, sends it
  function composer(stage) {
    var asked = $("[data-prompt]", stage), sentence = asked.textContent, photos = $$(".thumbs img", stage), hand = $(".hand", stage), send = $(".send", stage);
    var box = hand.parentNode, spot = null, away = [box, .8, 1, 0, 18];   // at rest under the box: never on the words
    // the tip of the arrow on a spot of an element, where the layout puts it: a picture on its way or a pressed button does not count
    function point(el, x, y, dx, dy, ms) {
      spot = [el, x, y, dx, dy]; var l = el === box ? 0 : el.offsetLeft, t = el === box ? 0 : el.offsetTop;
      hand.style.transitionDuration = (ms || 0) + "ms";
      hand.style.translate = (l + el.offsetWidth * x + (dx || 0) - 5.4) + "px " + (t + el.offsetHeight * y + (dy || 0) - 3.3) + "px";   // 5.4, 3.3: the tip in its drawing
      return wait(ms || 0);
    }
    function rest(ms) { return point(away[0], away[1], away[2], away[3], away[4], ms); }
    // the box grows with the sentence: the hand stays on what it was doing
    new ResizeObserver(function () { if (spot && box.offsetWidth && stage.dataset.step === "compose") point(spot[0], spot[1], spot[2], spot[3], spot[4], 0); }).observe(box);
    // a photo comes from under the box, held by the hand
    function carry(p) {
      var x = box.offsetWidth * away[1] - p.offsetLeft - p.offsetWidth / 2, y = box.offsetHeight + away[4] - p.offsetTop - p.offsetHeight / 2;
      p.style.transition = "none"; p.style.transform = "translate(" + x + "px," + y + "px) scale(.8)"; p.offsetWidth; p.style.transition = ""; p.style.transform = "";
      p.classList.add("in"); return point(p, .5, .5, 0, 0, 520);
    }
    return {
      blank: function () { asked.textContent = ""; photos.forEach(function (p) { p.classList.remove("in"); }); rest(0); },
      full: function () { asked.textContent = sentence; },
      write: async function (alive) {
        await wait(500);
        for (var i = 0; i < photos.length; i++) {
          await onScreen(stage); if (!alive()) return; await carry(photos[i]); if (!alive()) return;
          await wait(120); if (!alive()) return; await rest(i < photos.length - 1 ? 300 : 420); if (!alive()) return;
        }
        for (var n = 1; n <= sentence.length && alive(); n++) { await onScreen(stage); asked.textContent = sentence.slice(0, n); await wait(30); }
        if (!alive()) return; await point(send, .55, .6, 0, 0, 480); await wait(80); if (!alive()) return; send.classList.add("down"); await wait(220); send.classList.remove("down");
      }
    };
  }

  var sell = $('[data-scene="sell"]');
  if (sell) (function (stage) {
    var win = $(".win", stage), ball = rider($(".view", stage)), doing = $("[data-doing]", stage), live = $("[data-live]"), shop = $(".shop", stage), run = 0;
    var full = {}; $$("[data-t]", stage).forEach(function (e) { full[e.dataset.t] = e.textContent; });
    var t = function (n) { return $('[data-t="' + n + '"]', stage); }, f = function (n) { return $('[data-f="' + n + '"]', stage); };
    var say = { wait: "Ready to send. Approve or refuse.", sure: "Approve and publish? Confirm.", live: "Approved. The listing is online.", no: "Refused. Nothing was sent." };
    function step(s) {
      var busy = s === "ask" || s === "work" || s === "compose"; stage.dataset.step = s;
      $$("[data-card]", stage).forEach(function (c) { c.hidden = c.dataset.card !== s; }); $(".calm", stage).hidden = !busy;
      ball.glad(s === "live");
      doing.textContent = busy ? "Working" : s === "live" ? "Done" : s === "no" ? "Waiting for your change" : "Ready to send";
      live.textContent = say[s] || "";
    }
    function texts(on) { Object.keys(full).forEach(function (k) { t(k).textContent = on ? full[k] : ""; t(k).classList.remove("caret"); }); }
    function rest(ms) { return ball.to(win, .93, .92, 1, ms); }   // out of the way, in a corner of the page
    async function fill(name, ms, me) {
      await onScreen(stage);
      if (!f(name).offsetParent) { t(name).textContent = full[name]; return; }   // not shown on a phone
      await ball.to(f(name), .92, .62, small(), 700); if (me !== run) return;
      var e = t(name); f(name).classList.add("on"); e.classList.add("caret");
      for (var i = 1; i <= full[name].length && me === run; i++) { await onScreen(stage); e.textContent = full[name].slice(0, i); await wait(ms); }
      e.classList.remove("caret"); f(name).classList.remove("on");
    }
    async function play() {
      var me = ++run; shop.style.minHeight = ""; texts(false); rest(0);
      step("compose"); ask.blank(); await ask.write(function () { return me === run; }); if (me !== run) return;
      step("ask"); await wait(700); if (me !== run) return;
      await ball.to($(".pics", stage), .5, .3, small(), 900); if (me !== run) return;
      step("work"); await wait(480);
      await fill("title", 20, me); if (me !== run) return;
      await fill("price", 110, me); if (me !== run) return;
      await fill("text", 13, me); if (me !== run) return;
      await onScreen(stage); await ball.to(f("pub"), .93, .5, small(), 760); if (me !== run) return;
      await wait(260); step("wait");   // and it stays there: the visitor has the last click
    }
    var ask = composer(stage);
    function end() { run++; texts(true); ask.full(); }
    function ready() { end(); step("wait"); ball.to(f("pub"), .93, .5, small()); }
    async function yes() {
      end(); var me = run; f("pub").classList.add("down"); await wait(200); f("pub").classList.remove("down"); await wait(160);
      if (me !== run) return;
      shop.style.minHeight = shop.offsetHeight + "px";   // the published page is shorter: nothing jumps
      step("live"); rest(1100);
    }
    stage.addEventListener("click", function (e) {
      var b = e.target.closest("[data-do]"); if (!b) return; var d = b.dataset.do;
      if (d === "yes") { end(); step("sure"); }   // money on the page: the app asks twice
      if (d === "sure") yes().then(function () { firstButton(stage); });
      if (d === "back") step("wait");
      if (d === "no") { end(); step("no"); rest(1100); }
      if (d === "again") { if (still) ready(); else play(); }
      if (d !== "sure") firstButton(stage);
    });
    reserve(stage);
    stage.addEventListener("shown", function () { if (still) ready(); else play(); });
    if (!still) { texts(false); step("compose"); ask.blank(); rest(0); }
    first(stage, still ? ready : play);
  })(sell);

  var find = $('[data-scene="find"]');
  if (find) (function (stage) {
    var ball = rider($(".view", stage)), doing = $("[data-doing]", stage), all = $$(".it", stage), run = 0, ask = composer(stage);
    function step(s) { stage.dataset.step = s; $("[data-card]", stage).hidden = s !== "done"; $(".calm", stage).hidden = s === "done"; doing.textContent = s === "done" ? "Done" : "Working"; ball.glad(s === "done"); }
    function rest(ms) { return ball.to($(".win", stage), .93, .93, 1, ms); }
    async function play() {
      var me = ++run; all.forEach(function (x) { x.classList.remove("seen"); }); step("compose"); ask.blank(); rest(0);
      await ask.write(function () { return me === run; }); if (me !== run) return; step("read"); await wait(1100);
      for (var i = 0; i < all.length; i++) {
        await onScreen(stage); if (me !== run) return;
        await ball.to(all[i], .84, .3, small(), 420); if (me !== run) return;
        all[i].classList.add("seen"); await wait(150);
      }
      if (me !== run) return; rest(800); await wait(300); if (me === run) step("done");
    }
    stage.addEventListener("click", function (e) { if (e.target.closest('[data-do="again"]')) { if (!still) play(); $(".who", stage).focus({ preventScroll: true }); } });
    reserve(stage);
    stage.addEventListener("shown", function () { if (still) rest(0); else play(); });
    if (!still) { step("compose"); ask.blank(); } else rest(0);
    first(stage, still ? function () { rest(0); } : play);
  })(find);

  var acc = $('[data-scene="acc"]');
  if (acc) (function (stage) {
    var ball = rider($(".view", stage)), left = $("[data-left]", stage), head = $(".who b", stage), again = $('[data-do="again"]', stage), order = ["nora", "paul"], ask = composer(stage), run = 0;
    var words = function (k) { return $("p", page(k)); }, card = function (k) { return $('[data-ask="' + k + '"]', stage); }, said = {};
    var page = function (k) { return $('[data-w="' + k + '"]', stage); }, button = function (k) { return $('[data-f="' + k + '"]', stage); };
    function idle(ms) { var k = order.filter(function (x) { return !page(x).classList.contains("posted"); })[0]; ball.glad(!k); return k ? ball.to(button(k), .9, .5, small(), ms) : ball.to(page("paul"), .88, .12, 1, ms); }
    order.forEach(function (k) { said[k] = words(k).textContent; });
    function step(s) { stage.dataset.step = s; if (s !== "wait") { head.textContent = "Browsie"; left.textContent = "Working"; } else count(); }
    // one request, then each post is written in the browser of its account, and its card comes
    async function play() {
      again.hidden = true; var me = ++run, alive = function () { return me === run; };
      order.forEach(function (k) { words(k).textContent = ""; card(k).hidden = true; }); step("compose"); ask.blank(); ball.glad(false);
      await ask.write(alive); if (!alive()) return; step("work"); await wait(1200);
      for (var k of order) {
        await onScreen(stage); if (!alive()) return; await ball.to(words(k), .5, .5, small(), 800);
        words(k).classList.add("caret");
        for (var i = 1; i <= said[k].length && alive(); i++) { words(k).textContent = said[k].slice(0, i); await wait(22); }
        words(k).classList.remove("caret"); if (!alive()) return; await wait(200); card(k).hidden = false;
      }
      await wait(300); if (!alive()) return; step("wait"); idle(800);
    }
    stage.addEventListener("click", async function (e) {
      var b = e.target.closest("[data-post]"); if (!b) return; var k = b.dataset.post, card = b.closest(".card");
      b.disabled = true; var at = run; await ball.to(button(k), .9, .5, small(), 600); if (at !== run) return;
      button(k).classList.add("down"); await wait(200); button(k).classList.remove("down"); page(k).classList.add("posted");
      $(".state", card).textContent = "Posted"; $(".state", card).classList.add("good"); b.hidden = true; count();
      await wait(500); idle(800); var n = $(".card .btn:not([hidden])", stage); (n || again).focus({ preventScroll: true });
    });
    function reset() {
      run++; order.forEach(function (k) {
        var c = card(k), s = $(".state", c);
        page(k).classList.remove("posted"); words(k).textContent = said[k]; words(k).classList.remove("caret"); c.hidden = false;
        s.textContent = "Ready to send"; s.classList.remove("good"); $(".btn", c).hidden = false; $(".btn", c).disabled = false;
      });
    }
    function restart() { reset(); if (still) { count(); idle(0); } else play(); }
    again.addEventListener("click", function () { restart(); $(".who", stage).focus({ preventScroll: true }); });
    function count() { var n = order.filter(function (x) { return !page(x).classList.contains("posted"); }).length; head.textContent = n ? "Waiting for you" : "All done"; left.textContent = n ? n + (n > 1 ? " posts" : " post") : "2 posts sent"; again.hidden = n > 0; }
    stage.addEventListener("shown", restart);
    if (!still) { order.forEach(function (k) { words(k).textContent = ""; card(k).hidden = true; }); step("compose"); ask.blank(); }
    first(stage, still ? function () { idle(0); } : play);
  })(acc);

  // ---- next to the others, on a phone: one at a time
  $$("button[data-vs]").forEach(function (b) {
    b.addEventListener("click", function () { $$("button[data-vs]").forEach(function (x) { x.setAttribute("aria-pressed", x === b); }); $(".scroll[data-vs]").dataset.vs = b.dataset.vs; });
  });

  // ---- the ball at the top looks at the pointer
  var face = $(".mascot g");
  if (face && !still) addEventListener("pointermove", function (e) {
    var b = $(".mascot .orb").getBoundingClientRect(), x = e.clientX - b.left - b.width / 2, y = e.clientY - b.top - b.height / 2, d = Math.hypot(x, y) || 1, k = Math.min(1, d / 260);
    face.style.transform = "translate(" + (x / d * 3.6 * k).toFixed(2) + "px," + (y / d * 2.6 * k).toFixed(2) + "px)";
  }, { passive: true });

  // ---- the request for a setup
  var form = $("#ask");
  if (form) {
    var job = form.elements.job, mail = form.elements.email, fail = $("[data-fail]", form), btn = $('button[type="submit"]', form);
    function check(el, id, ok) { el.setAttribute("aria-invalid", !ok); $(id).hidden = ok; return ok; }
    function bad(t) { fail.textContent = t; fail.hidden = false; }
    var okJob = function () { return check(job, "#e-job", job.value.trim().length >= 10); };
    var okMail = function () { return check(mail, "#e-mail", /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(mail.value.trim())); };
    job.addEventListener("input", function () { if (job.getAttribute("aria-invalid") === "true") okJob(); });
    mail.addEventListener("input", function () { if (mail.getAttribute("aria-invalid") === "true") okMail(); });
    form.addEventListener("submit", async function (e) {
      e.preventDefault(); fail.hidden = true;
      var a = okJob(), b = okMail();
      if (!a || !b) { (a ? mail : job).focus(); return; }
      btn.disabled = true; btn.textContent = "Sending";
      try {
        var r = await fetch(form.action, { method: "POST", headers: { "content-type": "application/json", accept: "application/json" }, body: JSON.stringify(Object.fromEntries(new FormData(form))) });
        var d = await r.json(); if (!r.ok || !d.ok) throw new Error(d.error);
        var box = document.createElement("div"); box.className = "form sent"; box.tabIndex = -1; box.id = "ask";
        box.innerHTML = "<h3>Got it.</h3><p>I read it myself and answer by email. Nothing to pay before you accept a quote.</p>";
        form.replaceWith(box); box.focus();
      } catch (x) {
        btn.disabled = false; btn.textContent = "Ask for a quote"; btn.focus({ preventScroll: true });
        bad("It did not go through. Your text is still here: try again in a moment, or write to elmahdi@moubarak.dev.");
      }
    });
  }
})();
