// The take-over page's translator (translate.py injects it, remote.py drives it), page side.
//
// It runs in an ISOLATED world of the task's tab (Page.addScriptToEvaluateOnNewDocument worldName): the site's own
// scripts see none of its variables, only the text it writes. While a human holds the tab it replaces the VISIBLE text
// by its translation into the human's language (translate.user_target), in place (node.nodeValue and a few attributes, never a node replaced or wrapped: that is
// what breaks React), and puts everything back when the take-over is over (restore()). The agent's reads (admin read,
// admin jev) therefore see the original text: the host restores before it gives the tab back, and this script restores
// by itself when the host stopped answering (WATCHDOG_MS), as a safety net.
//
// Never touched: what the user types (input, textarea, contenteditable: no value, no text), a button's value that the
// form submits (it has a name), an option's text when it is what the form submits (no value attribute), scripts.
// Translated: text nodes, placeholder and aria-label, the value of a nameless button.
(() => {
  if (self.jevTr && !self.jevTr.state().dead) return;   // injected already; a stopped instance is replaced

  // <pure>
  // Decisions without a DOM, tested under node (tests/test_translate.py runs this block).
  const SCRIPT_RX = [   // [language it implies, the script's letters]
    ["han", /\p{Script=Han}/gu], ["kana", /[\p{Script=Hiragana}\p{Script=Katakana}]/gu], ["ko", /\p{Script=Hangul}/gu],
    ["ru", /\p{Script=Cyrillic}/gu], ["ar", /\p{Script=Arabic}/gu], ["he", /\p{Script=Hebrew}/gu], ["th", /\p{Script=Thai}/gu],
    ["hi", /\p{Script=Devanagari}/gu], ["el", /\p{Script=Greek}/gu], ["bn", /\p{Script=Bengali}/gu], ["ta", /\p{Script=Tamil}/gu],
    ["ka", /\p{Script=Georgian}/gu], ["hy", /\p{Script=Armenian}/gu], ["km", /\p{Script=Khmer}/gu], ["my", /\p{Script=Myanmar}/gu],
  ];
  const NON_LATIN_SAME = {ru: ["ru", "uk", "bg", "sr", "be", "mk", "kk"], ar: ["ar", "fa", "ur", "ps"], hi: ["hi", "mr", "ne"]};
  // function words of each Latin-script language: enough to tell English or French from the others when the page has
  // no (or a wrong) lang attribute. Words shared by several languages (de, la, en, que, a, o...) are left out.
  const STOP = {
    en: "the and of to in is for that with on are this you your it by from be at or not have was we can will all",
    fr: "le la les des du un une et est pour dans que qui sur pas avec vous nous votre ce sont par au aux ou mais plus",
    de: "der die das und ist nicht mit für ein eine auf den dem von zu auch sie ich wir sich bei nach oder wie",
    es: "el los las una por para con del está como más pero también sus esta muy sin sobre todo tu su",
    it: "il gli che per una con della sono non più nel alla anche come dei delle questo suo loro",
    pt: "os uma não com para por dos das você são está mais também seu sua isso nos pelo",
    nl: "het een van niet voor met ook zijn dat deze maar naar wij uw bij kan worden",
  };
  const STOPSETS = Object.fromEntries(Object.entries(STOP).map(([k, v]) => [k, new Set(v.split(" "))]));
  const LATIN_NAMES = new Set(["de", "es", "it", "pt", "nl", "pl", "tr", "vi", "id", "sv", "da", "no", "nb", "fi", "cs", "ro", "hu", "ms", "hr", "sk", "sl", "lt", "lv", "et", "ca", "eu", "gl", "sq", "af", "sw", "tl"]);

  // what the human reads without help: their own language (put here by translate.script) and English
  const MINE = "__JEVTR_LANG__", KNOWN = new Set(["en", /^[a-z]{2,3}$/.test(MINE) ? MINE : "fr"]);

  const primary = a => String(a || "").toLowerCase().split(/[-_]/)[0];
  const count = (s, rx) => (s.match(rx) || []).length;

  // The language of a page from its visible text (the writing system first, the lang attribute only to tell Latin
  // languages apart: Chinese sites declare lang="en" or nothing). → {lang, foreign, letters}; lang "unknown" when there
  // is too little text to say, one of KNOWN when the page needs no translation.
  function detect(text, attr) {
    const letters = count(text, /\p{L}/gu);
    if (letters < 12) return {lang: "unknown", foreign: false, letters};
    const a = primary(attr);
    // han and kana are one writing family (Japanese mixes them: counted apart, a bilingual page would miss the threshold)
    const han = count(text, SCRIPT_RX[0][1]), kana = count(text, SCRIPT_RX[1][1]);
    let top = null;
    for (const [name, rx] of SCRIPT_RX.slice(2)) {
      const n = count(text, rx);
      if (n && (!top || n > top.n)) top = {name, n};
    }
    if (han + kana && (!top || han + kana > top.n)) top = {name: "cjk", n: han + kana};
    if (top && top.n / letters >= 0.25) {
      let lang = top.name;
      if (lang === "cjk") lang = kana / letters >= 0.04 || a === "ja" ? "ja" : "zh";
      else if (NON_LATIN_SAME[lang] && NON_LATIN_SAME[lang].includes(a)) lang = a;
      return {lang, foreign: !KNOWN.has(lang), letters};
    }
    const words = text.toLowerCase().match(/\p{L}+/gu) || [];
    let best = null;
    for (const [lang, set] of Object.entries(STOPSETS)) {
      const n = words.reduce((k, w) => k + (set.has(w) ? 1 : 0), 0);
      if (!best || n > best.n) best = {lang, n};
    }
    const rate = best.n / Math.max(words.length, 1);
    if (rate >= 0.1) return {lang: best.lang, foreign: !KNOWN.has(best.lang), letters};
    if (KNOWN.has(a)) return {lang: a, foreign: false, letters};
    if (a && a !== "x") return {lang: LATIN_NAMES.has(a) || a === "fr" ? a : "other", foreign: true, letters};
    return {lang: "unknown", foreign: false, letters};
  }

  // Whether a text node is worth sending, for a page whose language is `lang` ("any" forces any page): a page in a
  // non-Latin script only needs its nodes with letters of that script; a Latin-script page every node with words.
  const NON_LATIN = new Set(["zh", "ja", "ko", "ru", "uk", "bg", "sr", "be", "mk", "kk", "ar", "fa", "ur", "ps", "he", "th", "hi", "mr", "ne", "el", "bn", "ta", "ka", "hy", "km", "my"]);
  function eligible(text, lang) {
    const t = String(text || "").replace(/\s+/g, " ").trim();
    if (t.length < 1 || t.length > 1500 || !/\p{L}/u.test(t)) return false;
    if (NON_LATIN.has(lang)) return /[^\p{Script=Latin}\p{N}\p{P}\p{S}\p{Z}\p{M}\p{C}]/u.test(t);
    return t.length >= 2;
  }

  // "  登录 " → ["  ", "登录", " "]: the translation keeps the node's own spaces
  function splitWs(s) {
    const m = /^(\s*)([\s\S]*?)(\s*)$/.exec(String(s));
    return [m[1], m[2].replace(/\s+/g, " "), m[3]];
  }

  // What was written and what to put back: a node keeps its original text only while it still holds our translation.
  // If the site rewrote it meanwhile, its new text is the site's: restore leaves it alone.
  class Registry {
    constructor() { this.items = new Map(); }   // key → {get, set, orig, tr}
    apply(key, get, set, tr) {
      const cur = get(), prev = this.items.get(key);
      const [lead, core, trail] = splitWs(cur);
      if (prev && cur === prev.tr) return false;   // already ours
      const text = lead + tr + trail;
      if (text === cur) return false;
      this.items.set(key, {get, set, orig: cur, tr: text, core});
      set(text);
      return true;
    }
    owns(key, get) { const it = this.items.get(key); return !!it && get() === it.tr; }
    forget(key) { this.items.delete(key); }
    restoreAll() {
      let back = 0, left = 0;
      for (const [key, it] of this.items) {
        if (it.get() === it.tr) { it.set(it.orig); back++; } else left++;   // rewritten by the site: not ours any more
      }
      this.items.clear();
      return {back, left};
    }
    get size() { return this.items.size; }
  }
  // </pure>

  // ---- the page ----
  const WATCHDOG_MS = 15000;
  // text under these is never ours: code, scripts, a textarea's content, and every <option>: a select is a field, and what the
  // form (or the site's script: option.text) sends must stay as it is
  // and nothing of a captcha (2026-11-21, task 874: Taobao's slider got a French label too long for its track, over the captcha's own
  // noise): Alibaba's nc_ and baxia, geetest, any element named captcha; a captcha's own frame is left whole (CAPTCHA_DOC)
  const CAPTCHA = '[id^="nc_"],[class^="nc_"],[class*=" nc_"],[class^="nc-"],[class*=" nc-"],[id*="baxia"],[class*="baxia"],[id*="captcha" i],[class*="captcha" i],[class*="geetest"],[id*="geetest"],[class*="slider" i][class*="verify" i]';
  // told by the document's host and path, never its query string: task 874's login page carries « _____tmd_____ » in its redirect_url,
  // and was read as a captcha's frame whole: nothing translated, its language « unknown » (2026-11-22)
  const CAPTCHA_DOC = /_____tmd_____|\/punish|captcha|nocaptcha|geetest|recaptcha|hcaptcha|challenges?\b|\/verify/i.test(location.hostname + location.pathname);
  const SKIP = "script,style,noscript,textarea,template,code,pre,select,option,optgroup,[contenteditable]:not([contenteditable=false])";
  // a box that matches but holds a field to type in is the form a captcha sits in, not the captcha: Taobao's login box is
  // « login-content nc-outer-box » (task 874, 2026-11-22: none of the login's own labels were translated); the slider inside it
  // (nc_1_wrapper, nc-container, nc-lang-cnt) still matches on its own
  const FIELD = "input:not([type=hidden]):not([type=submit]):not([type=button]):not([type=reset]):not([type=image]):not([type=checkbox]):not([type=radio]):not([type=range]),textarea,select";
  // a box that matches the captcha selector but holds a field that is not the captcha's own answer (a phone number, an account, a list of
  // country codes) is the form a captcha sits in, not the captcha: Taobao's login box is « login-content nc-outer-box ». A box whose only
  // fields ask for a code (an image or text captcha: <img><input name=captcha_code>) is the captcha (review of 2026-11-22)
  const CODE = /captcha|code|验证|校验|verif/i;
  const formHost = el => [...el.querySelectorAll(FIELD)].some(f => !CODE.test([f.name, f.id, f.getAttribute("placeholder"), f.getAttribute("aria-label")].join(" ")));
  let capSeen = new WeakMap();   // element → whether it is a captcha, for one scan (a box can get a field later)
  const isCaptcha = el => { let v = capSeen.get(el); if (v === undefined) { v = el.matches(CAPTCHA) && !formHost(el); capSeen.set(el, v); } return v; };
  const inCaptcha = el => { for (let n = el; n && n.nodeType === 1; n = n.parentElement) if (isCaptcha(n)) return true; return false; };
  const ATTRS = ["placeholder", "aria-label"];
  const S = {
    mode: "auto", dead: false, last: Date.now(), reg: new Registry(), nodeKey: new WeakMap(), nextKey: 1,
    want: new Map(),     // text → [[key, get, set]...]: waiting for its translation
    sent: new Map(),     // text → when it was handed to the host (asked again after RETRY_MS if it never came back)
    failed: new Map(),   // text → until when it is left alone (the host could not translate it)
    cache: new Map(),    // text → translation, for text that comes back (the host sends it once)
    det: {lang: "unknown", foreign: false, letters: 0}, href: "", dirty: true, lastScan: 0, applied: 0, detAt: 0, handed: 0,
  };
  const RETRY_MS = 20000;
  const MAX_HANDED = 1500;   // texts handed to the host per document: a portal of thousands of nodes is not worth a minute and a dollar cent each time
  const key = o => { let k = S.nodeKey.get(o); if (!k) { k = ++S.nextKey; S.nodeKey.set(o, k); } return k; };

  // the node the user is typing in, or a field that is not a button: never ours
  const inEditable = el => !!el && (el.isContentEditable || (el.closest && !!el.closest(SKIP)) || inCaptcha(el));
  const shown = el => { const r = el.getClientRects(); return r.length > 0 && r[0].width + r[0].height > 0; };
  const inView = el => { const r = el.getBoundingClientRect(); return r.bottom > -40 && r.top < innerHeight + 40 && r.right > -40 && r.left < innerWidth + 40; };

  function* units(root) {   // every translatable thing under root: {id, text, get, set, el}
    if (CAPTCHA_DOC) return;
    capSeen = new WeakMap();
    const w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, {acceptNode: n => {
      const p = n.parentElement;
      if (!p || inEditable(p) || !n.nodeValue.trim()) return NodeFilter.FILTER_REJECT;
      return NodeFilter.FILTER_ACCEPT;
    }});
    while (w.nextNode()) {
      const n = w.currentNode;
      yield {id: "t" + key(n), text: n.nodeValue, get: () => n.nodeValue, set: v => { n.nodeValue = v; }, el: n.parentElement};
    }
    for (const el of root.querySelectorAll ? root.querySelectorAll("[placeholder],[aria-label],input[type=button],input[type=submit],input[type=reset]") : []) {
      if (inEditable(el)) continue;
      for (const a of ATTRS) {
        const v = el.getAttribute(a);
        if (v && v.trim()) yield {id: "a" + key(el) + a, text: v, get: () => el.getAttribute(a) || "", set: x => el.setAttribute(a, x), el};
      }
      if (el.tagName === "INPUT" && /^(button|submit|reset)$/i.test(el.type) && !el.hasAttribute("name") && el.hasAttribute("value")) {
        yield {id: "v" + key(el), text: el.getAttribute("value"), get: () => el.getAttribute("value") || "", set: x => el.setAttribute("value", x), el};
      }
    }
  }

  const sample = () => {   // the visible text, first 4000 characters, to tell the language: the ORIGINAL text of what is translated
    let out = "", n = 0;
    for (const u of units(document.body || document.documentElement)) {
      const mine = S.reg.items.get(u.id);
      const t = (mine && u.get() === mine.tr ? mine.orig : u.text).trim();
      if (!t || !shown(u.el)) continue;
      out += t + "\n"; if (out.length > 4000 || ++n > 800) break;
    }
    return out;
  };

  function scan(force) {
    const now = Date.now();
    if (!force && !S.dirty && now - S.lastScan < 2000) return;
    S.dirty = false; S.lastScan = now;
    const lang = S.mode === "on" ? "any" : S.det.lang;
    const fresh = [];
    for (const u of units(document.body || document.documentElement)) {
      if (S.reg.owns(u.id, u.get)) continue;                   // already translated
      if (S.reg.items.has(u.id)) S.reg.forget(u.id);           // the site rewrote it: its new text is a new text
      const t = splitWs(u.text)[1];
      if (!eligible(t, lang) || (S.failed.get(t) || 0) > now) continue;
      if (!shown(u.el)) continue;                              // hidden now: seen again at a later scan
      if (S.want.has(t) && S.want.get(t).some(x => x[0] === u.id)) continue;
      fresh.push([inView(u.el) ? 0 : 1, t, u]);
    }
    fresh.sort((x, y) => x[0] - y[0]);                         // what is on screen first
    for (const [, t, u] of fresh) {
      if (!S.want.has(t)) S.want.set(t, []);
      S.want.get(t).push([u.id, u.get, u.set]);
    }
  }

  function applyKnown(map) {   // write the translations we hold for the nodes waiting for them
    let n = 0;
    for (const [t, items] of S.want) {
      const tr = map[t] != null ? map[t] : S.cache.get(t);
      if (tr == null) continue;
      for (const [id, get, set] of items) if (splitWs(get())[1] === t && S.reg.apply(id, get, set, tr)) n++;
      S.want.delete(t); S.sent.delete(t);
    }
    S.applied += n;
    return n;
  }

  const obs = new MutationObserver(() => { S.dirty = true; });
  const attach = () => { try { obs.observe(document, {childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: ATTRS.concat(["value"])}); } catch (e) {} };

  function restore() {
    obs.disconnect();
    const r = S.reg.restoreAll();
    S.want.clear(); S.sent.clear(); S.applied = 0;
    return r;
  }

  function tick(mode, take) {
    if (S.dead) return {dead: true};
    S.last = Date.now();
    if (document.designMode === "on") return {top: window === window.top, lang: S.det.lang, foreign: false, on: false, applied: 0, pending: 0, url: location.href.slice(0, 200), texts: []};   // an editor: never
    if (location.href !== S.href) { S.href = location.href; S.det = {lang: "unknown", foreign: false, letters: 0}; S.dirty = true; S.handed = 0; }
    if (mode !== S.mode) { S.mode = mode; S.dirty = true; }
    // the language of the page is decided from its original text and kept for this address: once a page is known to be
    // foreign it stays so, whatever it shows (a translated page reads French: it must not be taken for a French page)
    if (!S.det.foreign && (S.det.lang === "unknown" || Date.now() - S.detAt > 3000)) {
      S.det = detect(sample(), document.documentElement.lang); S.detAt = Date.now();
    }
    const on = mode === "on" || (mode === "auto" && S.det.foreign);
    if (!on) {
      if (S.reg.size) restore();
      return {top: window === window.top, lang: S.det.lang, foreign: S.det.foreign, on: false, applied: 0, pending: 0, url: location.href.slice(0, 200), texts: []};
    }
    attach();
    scan(false);
    applyKnown({});
    const now = Date.now(), texts = [];
    for (const t of S.want.keys()) {
      if (take && texts.length >= take) break;
      if (S.sent.has(t) && now - S.sent.get(t) < RETRY_MS) continue;
      if (S.handed >= MAX_HANDED) { S.want.delete(t); continue; }   // over the budget: left as it is
      S.sent.set(t, now); S.handed++; texts.push(t);
    }
    return {top: window === window.top, lang: S.det.lang, foreign: S.det.foreign, on: true, applied: S.reg.size, pending: S.want.size, url: location.href.slice(0, 200), texts};
  }

  function put(map, failed) {   // the host's answer: {text: translation}, and the texts it gave up on
    if (S.dead || (S.mode === "off")) return 0;
    for (const [t, tr] of Object.entries(map || {})) S.cache.set(t, tr);
    for (const t of failed || []) { S.failed.set(t, Date.now() + 30000); S.sent.delete(t); S.want.delete(t); }
    const n = applyKnown(map || {});
    try { obs.takeRecords(); } catch (e) {}   // our own writes are not news
    return n;
  }

  function stop() {   // the take-over is over: the original text, for good (nothing a late answer could write again)
    S.dead = true;
    clearInterval(dog);
    return restore();
  }

  // the host stopped answering (reconciler restart, crash): give the original text back by ourselves
  const dog = setInterval(() => {
    if (!S.dead && S.reg.size && Date.now() - S.last > WATCHDOG_MS) stop();
  }, 3000);

  self.jevTr = {tick, put, restore: () => { S.mode = "off"; return restore(); }, stop, state: () => ({mode: S.mode, det: S.det, applied: S.reg.size, pending: S.want.size, dead: S.dead})};
})();
