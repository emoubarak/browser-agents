// Canonical status & provenance contracts (synced with db.py and provenance.py)
export const ACTIVE=["en_cours","login","captcha","2fa","a_valider","a_verifier","bloque"];
export const NEEDS_HUMAN=["login","captcha","2fa","a_valider","bloque"];
const TASK={en_attente:"Waiting",en_cours:"Running",login:"Login needed",captcha:"Captcha","2fa":"2FA code",a_valider:"Ready to send",a_verifier:"Result to check",bloque:"Site blocked",termine:"Done",echec:"Failed",annulee:"Cancelled"};
const ORDER=["login","captcha","2fa","a_valider","bloque","a_verifier","en_cours","en_attente","termine","echec","annulee"];
const TASK_GROUPS={"@active":["en_cours","login","captcha","2fa","a_valider","a_verifier","bloque"]};
const KIND={decision:"Decision",run:"Autopilot",read:"Page read",jev:"Click step",status:"Status",launch:"Run with",note:"Note"};
const BY_FAMILY={backoffice:"Back-office",telegram:"Telegram",schedule:"Schedule",unit:"Timer or service",routine:"Routine",run:"Launched run",session:"Claude session",api:"API client",watch:"Login watch",terminal:"Terminal"};
const APP_TITLE=((document.querySelector('meta[name="app-title"]')||{}).content||"browser-agents").trim();
const HUB_ORIGIN=((document.querySelector('meta[name="hub-origin"]')||{}).content||"").trim();

// Single calibrated Lucide SVG icon set (1.6px stroke, inherited currentColor)
// Zero Unicode glyphs or emoji anywhere in the chrome.

const PATHS = {
  "message-square": '<path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/>',
  "layout-grid": '<rect width="7" height="7" x="3" y="3" rx="1.5"/><rect width="7" height="7" x="14" y="3" rx="1.5"/><rect width="7" height="7" x="14" y="14" rx="1.5"/><rect width="7" height="7" x="3" y="14" rx="1.5"/>',
  "sliders": '<line x1="4" x2="4" y1="21" y2="14"/><line x1="4" x2="4" y1="10" y2="3"/><line x1="12" x2="12" y1="21" y2="12"/><line x1="12" x2="12" y1="8" y2="3"/><line x1="20" x2="20" y1="21" y2="16"/><line x1="20" x2="20" y1="12" y2="3"/><line x1="2" x2="6" y1="14" y2="14"/><line x1="10" x2="14" y1="8" y2="8"/><line x1="18" x2="22" y1="16" y2="16"/>',
  "moon": '<path d="M12 3a6 6 0 0 0 9 9 9 9 0 1 1-9-9Z"/>',
  "sun": '<circle cx="12" cy="12" r="4"/><path d="M12 2v2"/><path d="M12 20v2"/><path d="m4.93 4.93 1.41 1.41"/><path d="m17.66 17.66 1.41 1.41"/><path d="M2 12h2"/><path d="M20 12h2"/><path d="m6.34 17.66-1.41 1.41"/><path d="m19.07 4.93-1.41 1.41"/>',
  "plus": '<path d="M5 12h14"/><path d="M12 5v14"/>',
  "search": '<circle cx="11" cy="11" r="8"/><path d="m21 21-4.3-4.3"/>',
  "x": '<path d="M18 6 6 18"/><path d="m6 6 12 12"/>',
  "chevron-right": '<path d="m9 18 6-6-6-6"/>',
  "chevron-down": '<path d="m6 9 6 6 6-6"/>',
  "chevron-left": '<path d="m15 18-6-6 6-6"/>',
  "arrow-up": '<path d="m5 12 7-7 7 7"/><path d="M12 19V5"/>',
  "check": '<path d="M20 6 9 17l-5-5"/>',
  "clock": '<circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/>',
  "upload": '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="17 8 12 3 7 8"/><line x1="12" x2="12" y1="3" y2="15"/>',
  "download": '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" x2="12" y1="15" y2="3"/>',
  "copy": '<rect width="14" height="14" x="8" y="8" rx="2"/><path d="M4 16c-1.1 0-2-.9-2-2V4c0-1.1.9-2 2-2h10c1.1 0 2 .9 2 2"/>',
  "terminal": '<polyline points="4 17 10 11 4 5"/><line x1="12" x2="20" y1="19" y2="19"/>',
  "globe": '<circle cx="12" cy="12" r="10"/><path d="M12 2a14.5 14.5 0 0 0 0 20 14.5 14.5 0 0 0 0-20"/><path d="M2 12h20"/>',
  "file": '<path d="M15 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7Z"/><path d="M14 2v4a2 2 0 0 0 2 2h4"/>',
  "trash": '<path d="M3 6h18"/><path d="M19 6v14c0 1-1 2-2 2H7c-1 0-2-1-2-2V6"/><path d="M8 6V4c0-1 1-2 2-2h4c1 0 2 1 2 2v2"/>',
  "monitor": '<rect width="20" height="14" x="2" y="3" rx="2"/><line x1="8" x2="16" y1="21" y2="21"/><line x1="12" x2="12" y1="17" y2="21"/>',
  "cpu": '<rect width="16" height="16" x="4" y="4" rx="2"/><rect width="6" height="6" x="9" y="9" rx="1"/><path d="M15 2v2"/><path d="M15 20v2"/><path d="M2 15h2"/><path d="M2 9h2"/><path d="M20 15h2"/><path d="M20 9h2"/><path d="M9 2v2"/><path d="M9 20v2"/>',
  "inbox": '<polyline points="22 12 16 12 14 15 10 15 8 12 2 12"/><path d="M5.45 5.11 2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.45-6.89A2 2 0 0 0 16.76 4H7.24a2 2 0 0 0-1.79 1.11z"/>',
  "tune": '<path d="M20 7h-9"/><path d="M14 17H5"/><circle cx="17" cy="17" r="3"/><circle cx="7" cy="7" r="3"/>',
  "play": '<polygon points="6 4 20 12 6 20 6 4"/>',
  "square": '<rect width="14" height="14" x="5" y="5" rx="2"/>',
  "bell": '<path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9"/><path d="M10.3 21a1.94 1.94 0 0 0 3.4 0"/>',
  "bell-off": '<path d="M8.7 3A6 6 0 0 1 18 8a21.3 21.3 0 0 0 .6 5"/><path d="M17 17H3s3-2 3-9a4.67 4.67 0 0 1 .3-1.7"/><path d="M10.3 21a1.94 1.94 0 0 0 3.4 0"/><line x1="2" x2="22" y1="2" y2="22"/>',
  "external": '<path d="M15 3h6v6"/><path d="M10 14 21 3"/><path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"/>',
  "book": '<path d="M4 19.5v-15A2.5 2.5 0 0 1 6.5 2H20v20H6.5a2.5 2.5 0 0 1 0-5H20"/>',
  "send": '<path d="m22 2-7 20-4-9-9-4Z"/><path d="M22 2 11 13"/>',
  "refresh": '<path d="M21 12a9 9 0 0 0-9-9 9.75 9.75 0 0 0-6.74 2.74L3 8"/><path d="M3 3v5h5"/><path d="M3 12a9 9 0 0 0 9 9 9.75 9.75 0 0 0 6.74-2.74L21 16"/><path d="M16 16h5v5"/>',
};

function icon(name, cls = "") {
  const body = PATHS[name] || PATHS["globe"];
  return `<svg class="ic${cls ? " " + cls : ""}" viewBox="0 0 24 24" aria-hidden="true">${body}</svg>`;
}

// 12 crisp vector brand/role marks rendered in a high-contrast corner cutout medallion
const FLOCK_MARKS = [
  {
    id: "billing",
    label: "Billing / Finance",
    svg: '<path d="M15.5 8.5c0-1.6-1.5-2.5-3.6-2.5-2.2 0-3.7 1-3.7 2.5 0 1.7 1.7 2.2 3.8 2.7 2.4.5 4.2 1.3 4.2 3.4 0 2-1.8 3.4-4.3 3.4-2.6 0-4.4-1.2-4.6-3.2M12 4v2m0 12v2" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"/>',
  },
  {
    id: "social",
    label: "Social / LinkedIn",
    svg: '<path d="M7 10v8M7 6.5v.1M11 18v-5a3 3 0 0 1 6 0v5M11 10v8" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>',
  },
  {
    id: "reddit",
    label: "Research / Community",
    svg: '<circle cx="12" cy="13" r="6" fill="none" stroke="currentColor" stroke-width="2"/><circle cx="9.8" cy="12.5" r="1" fill="currentColor"/><circle cx="14.2" cy="12.5" r="1" fill="currentColor"/><path d="M12 7V4l3-1" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/>',
  },
  {
    id: "video",
    label: "Video / YouTube",
    svg: '<rect x="3" y="6" width="18" height="12" rx="3.5" fill="none" stroke="currentColor" stroke-width="2"/><polygon points="10 9.5 15.5 12 10 14.5" fill="currentColor"/>',
  },
  {
    id: "music",
    label: "Clips / TikTok",
    svg: '<path d="M10 16.5a2.5 2.5 0 1 1-2-2.45V6l9-2v9.5a2.5 2.5 0 1 1-2-2.45V8l-5 1.1" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>',
  },
  {
    id: "code",
    label: "Engineering / QA",
    svg: '<polyline points="8 9 4 12 8 15" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/><polyline points="16 9 20 12 16 15" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/><line x1="13.5" y1="6" x2="10.5" y2="18" stroke="currentColor" stroke-width="2" stroke-linecap="round"/>',
  },
  {
    id: "briefcase",
    label: "Agency / Leads",
    svg: '<rect x="3" y="8" width="18" height="11" rx="2.5" fill="none" stroke="currentColor" stroke-width="2"/><path d="M9 8V6a2 2 0 0 1 2-2h2a2 2 0 0 1 2 2v2" fill="none" stroke="currentColor" stroke-width="2"/>',
  },
  {
    id: "globe",
    label: "Web / Hosting",
    svg: '<circle cx="12" cy="12" r="8" fill="none" stroke="currentColor" stroke-width="2"/><ellipse cx="12" cy="12" rx="3.5" ry="8" fill="none" stroke="currentColor" stroke-width="1.8"/><line x1="4" y1="12" x2="20" y2="12" stroke="currentColor" stroke-width="1.8"/>',
  },
  {
    id: "chart",
    label: "SEO / Analytics",
    svg: '<polyline points="4 16 9 11 13 14 20 7" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/><polyline points="15 7 20 7 20 12" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>',
  },
  {
    id: "mail",
    label: "Mail / Newsletter",
    svg: '<rect x="3" y="6" width="18" height="12" rx="2.5" fill="none" stroke="currentColor" stroke-width="2"/><polyline points="4 7.5 12 13 20 7.5" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>',
  },
  {
    id: "bag",
    label: "Commerce / Market",
    svg: '<path d="M5 9h14l-1.2 10a2 2 0 0 1-2 1.8H8.2a2 2 0 0 1-2-1.8L5 9Z" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"/><path d="M9 9V6.5a3 3 0 0 1 6 0V9" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/>',
  },
  {
    id: "star",
    label: "Product / Showcase",
    svg: '<polygon points="12 3.5 14.6 8.8 20.4 9.6 16.2 13.7 17.2 19.5 12 16.7 6.8 19.5 7.8 13.7 3.6 9.6 9.4 8.8" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"/>',
  },
];

const FLOCK_MAP = Object.fromEntries(FLOCK_MARKS.map((m) => [m.id, m]));


const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const pname = (n) => (n === "ephemere" ? "Ephemeral" : String(n || ""));
const cleanLabel = (s) => String(s || "").replace(/\s*·\s*/g, " - ");

const ORBS = [
  { id: "tangerine", label: "Tangerine" },
  { id: "cobalt",    label: "Cobalt"    },
  { id: "mint",      label: "Mint"      },
  { id: "violet",    label: "Violet"    },
  { id: "coral",     label: "Coral"     },
  { id: "amber",     label: "Amber"     },
];

const TASK_LABELS = {
  en_attente: { label: "Waiting",         tone: "mut"  },
  en_cours:   { label: "Running",         tone: "run"  },
  login:      { label: "Login needed",    tone: "warn", needs: true },
  captcha:    { label: "Captcha",         tone: "warn", needs: true },
  "2fa":      { label: "2FA code",        tone: "warn", needs: true },
  a_valider:  { label: "Ready to send",   tone: "warn", needs: true },
  a_verifier: { label: "Result to check", tone: "warn", needs: true },
  bloque:     { label: "Site blocked",    tone: "bad",  needs: true },
  termine:    { label: "Done",            tone: "ok"   },
  echec:      { label: "Failed",          tone: "bad"  },
  annulee:    { label: "Cancelled",       tone: "mut"  },
};

const PROF_LABELS = {
  pending:  { label: "Waiting",  tone: "mut" },
  starting: { label: "Starting", tone: "run" },
  running:  { label: "Active",   tone: "ok"  },
  sleeping: { label: "Asleep",   tone: "mut" },
  stopped:  { label: "Stopped",  tone: "mut" },
  error:    { label: "Error",    tone: "bad" },
};

function initialTheme() {
  const saved = localStorage.getItem("theme") || localStorage.getItem("ba_v4_theme");
  if (saved === "light" || saved === "dark") return saved;
  return window.matchMedia?.("(prefers-color-scheme: light)").matches ? "light" : "dark";
}

function hashStr(s) {
  let h = 2166136261;
  for (let i = 0; i < s.length; i++) { h ^= s.charCodeAt(i); h = Math.imul(h, 16777619); }
  return h >>> 0;
}

const state = {
  loaded: false,
  online: true,
  screen: "inbox",            // "inbox" | "runs" | "room" | "agent" | "settings" | "day1"
  selectedAgent: null,
  agentTab: "activity",       // "activity" | "sites" | "customize"
  settingsTab: "general",     // "general" | "host"
  mobShowSidebar: false,
  search: "",
  skillSearch: "",
  settingsSearch: "",
  engineCatalogSearch: "",
  decisionCatalogSearch: "",
  collapsedGroups: new Set(),
  roomFilter: "all",
  theme: initialTheme(),
  revealIp: false,
  shotTick: 0,

  // Live backend state
  profiles: [],
  activeTasks: [],            // active + needs + en_attente globally (powers Inbox & live badges)
  inboxPreview: [],           // latest 5 non-quiet runs when Inbox is clear
  deepTask: null,             // single task fetched via GET /api/tasks/{id} for #tasks/N
  runs: [],                   // server-filtered Runs screen tasks
  runsHasMore: false,
  runsLoading: false,
  runsFilter: { q: "", status: "all", identity: "", quiet: false },
  agentTasks: [],             // server-filtered tasks for selectedAgent (fixes 8/15 empty profiles!)
  agentHasMore: false,
  agentLoading: false,
  agentShowQuiet: false,

  schedules: [],
  engines: [],
  decisions: [],
  decisionDefault: "",
  decisionOpenRouter: false,
  orModels: [],
  ocModels: [],
  configData: null,           // GET /api/config ({ path, use, engines, error, pending })
  cooldowns: [],
  skills: [],
  health: null,
  settingsData: null,

  // UI interactions
  expandedTasks: new Set(),
  taskDetails: new Map(),     // `${id}:${updated_at}` -> { events, output, loading }
  showAllSkills: false,
  showAllEngines: false,
  showAddEngine: false,
  newEngineKind: "openai",
  showAllSettingsGroups: false,
  settingsDirty: {},
  settingsErase: new Set(),
  activeAsk: null,
  composer: {
    engine: "",               // "" = queue for CLI, or engine key / openrouter/... / opencode/...
    repeat: "once",           // "once" | "daily" | "weekdays"
    egress: "auto",           // "auto" | "home" | "proxy"
    sites: "",
    quiet: false,
    shared: false,
    decision: "",             // "" = default, "jev", or "openrouter/..."
    target: "auto",           // "auto" or profile name
    text: "",
  },
  newComp: { color: "tangerine", mode: "auto", mark: "globe", text: "", img: "" },
  pendingRender: false,
};

// ---------- API HELPERS ----------
async function getJson(url) {
  const r = await fetch(url, { credentials: "same-origin" });
  if (!r.ok) {
    let msg = r.statusText;
    try { const j = await r.json(); if (j?.detail) msg = String(j.detail); } catch { /* noop */ }
    throw new Error(msg || `HTTP ${r.status}`);
  }
  return r.json();
}

async function apiCall(method, url, body = undefined) {
  const opts = {
    method,
    credentials: "same-origin",
    headers: { "X-Requested-With": "browser_agents" },
  };
  if (body !== undefined) {
    opts.headers["Content-Type"] = "application/json";
    opts.body = JSON.stringify(body);
  }
  const r = await fetch(url, opts);
  const txt = await r.text();
  let data = null;
  try { data = txt ? JSON.parse(txt) : null; } catch { data = txt; }
  if (!r.ok) {
    const msg = (data && typeof data === "object" && (data.detail || data.message)) || r.statusText || `HTTP ${r.status}`;
    throw new Error(String(msg));
  }
  return data;
}

// ---------- FORMATTERS ----------
function ago(ts) {
  if (!ts) return "never";
  const s = Math.max(0, Date.now() / 1000 - ts);
  if (s < 45) return "just now";
  if (s < 3600) return `${Math.floor(s / 60)}m ago`;
  if (s < 86400) return `${Math.floor(s / 3600)}h ago`;
  return `${Math.floor(s / 86400)}d ago`;
}

function dur(s) {
  s = Math.max(0, Math.round(s || 0));
  if (s < 60) return `${s}s`;
  if (s < 3600) return `${Math.floor(s / 60)}m`;
  return `${Math.floor(s / 3600)}h ${String(Math.floor((s % 3600) / 60)).padStart(2, "0")}m`;
}

function usd(v) {
  if (!v || v <= 0) return "";
  return `$${Number(v).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: v < 0.1 ? 3 : 2 })}`;
}

function byLabel(v) {
  if (!v) return "";
  const f = String(v).split(":")[0];
  const rest = String(v).slice(f.length + 1);
  const base = BY_FAMILY[f] || f;
  return rest ? `${base}: ${rest}` : base;
}

function shortEngineLabel(keyOrLabel) {
  if (!keyOrLabel) return "Queue for CLI";
  const found = state.engines.find((e) => e.key === keyOrLabel);
  const raw = found ? found.label : keyOrLabel;
  const cleaned = cleanLabel(raw).split("(")[0].split(":")[0].trim();
  return cleaned.length > 26 ? cleaned.slice(0, 25) + "..." : cleaned;
}

function shortDecisionLabel(key) {
  if (!key) return `Default (${cleanLabel(state.decisionDefault || "auto")})`;
  if (key === "jev") return "Jev (TypeSafe)";
  return key.replace(/^openrouter\//, "");
}

function mdInline(s) {
  const keep = [];
  const put = (h) => { keep.push(h); return `\u0000${keep.length - 1}\u0000`; };
  s = s.replace(/`([^`]+)`/g, (_, c) => put(`<code>${c}</code>`))
    .replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g, (_, t, u) => put(`<a href="${u}" target="_blank" rel="noopener">${t}</a>`))
    .replace(/(^|[\s(])(https?:\/\/[^\s<)]+[^\s<).,;:!?])/g, (_, b, u) => b + put(`<a href="${u}" target="_blank" rel="noopener">${u.replace(/^https?:\/\/(www\.)?/, "").slice(0, 56)}</a>`))
    .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
    .replace(/(^|[^\w*])\*([^*\s][^*]*)\*/g, "$1<em>$2</em>");
  return s.replace(/\u0000(\d+)\u0000/g, (_, i) => keep[Number(i)]);
}

function renderMarkdown(text) {
  if (!text) return "";
  const lines = esc(String(text).replace(/\r/g, "")).split("\n");
  const out = [];
  let i = 0;
  const cells = (l) => l.trim().replace(/^\||\|$/g, "").split("|").map((c) => c.trim());
  while (i < lines.length) {
    const l = lines[i];
    if (/^```/.test(l)) {
      const buf = []; i++;
      while (i < lines.length && !/^```/.test(lines[i])) buf.push(lines[i++]);
      i++;
      out.push(`<pre><code>${buf.join("\n")}</code></pre>`);
      continue;
    }
    if (/^#{1,4}\s/.test(l)) {
      const n = Math.min(5, l.match(/^#+/)[0].length + 2);
      out.push(`<h${n}>${mdInline(l.replace(/^#+\s*/, ""))}</h${n}>`);
      i++; continue;
    }
    if (/^\s*\|/.test(l) && i + 1 < lines.length && /^\s*\|?\s*:?-{2,}/.test(lines[i + 1])) {
      const h = cells(l); i += 2;
      const rows = [];
      while (i < lines.length && /^\s*\|/.test(lines[i])) rows.push(cells(lines[i++]));
      out.push(`<div class="out-table-wrap"><table class="out-table"><thead><tr>${h.map((c) => `<th>${mdInline(c)}</th>`).join("")}</tr></thead><tbody>${rows.map((r) => `<tr>${r.map((c) => `<td>${mdInline(c)}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`);
      continue;
    }
    if (/^\s*([-*+]|\d+[.)])\s/.test(l)) {
      const ol = /^\s*\d/.test(l);
      const items = [];
      while (i < lines.length && /^\s*([-*+]|\d+[.)])\s/.test(lines[i])) {
        items.push(`<li>${mdInline(lines[i++].replace(/^\s*([-*+]|\d+[.)])\s/, ""))}</li>`);
      }
      out.push(ol ? `<ol>${items.join("")}</ol>` : `<ul>${items.join("")}</ul>`);
      continue;
    }
    if (/^&gt;\s?/.test(l)) {
      const b = [];
      while (i < lines.length && /^&gt;\s?/.test(lines[i])) b.push(lines[i++].replace(/^&gt;\s?/, ""));
      out.push(`<blockquote>${mdInline(b.join("<br>"))}</blockquote>`);
      continue;
    }
    if (!l.trim()) { i++; continue; }
    const p = [];
    while (i < lines.length && lines[i].trim() && !/^(#{1,4}\s|```|\s*([-*+]|\d+[.)])\s|&gt;|\s*\|)/.test(lines[i])) p.push(lines[i++]);
    if (!p.length) p.push(lines[i++]);
    out.push(`<p>${mdInline(p.join("<br>"))}</p>`);
  }
  return `<div class="md">${out.join("")}</div>`;
}

// ---------- PHOTO-FIRST AVATARS + SERVER-PERSISTED LIVING ORBS ----------
function avatarUrl(p) {
  return p?.avatar_at ? `/api/profiles/${encodeURIComponent(p.name)}/avatar?v=${p.avatar_at}` : "";
}

function getProfileOrb(name) {
  const p = state.profiles.find((x) => x.name === name);
  const ap = (p && p.appearance && typeof p.appearance === "object") ? p.appearance : {};
  const defaultColor = ORBS[hashStr(name || "x") % ORBS.length].id;
  const img = avatarUrl(p);
  const mode = ap.mode || "auto";
  return {
    color: ap.color || defaultColor,
    mode,
    mark: ap.mark || (img ? "" : "globe"),
    text: ap.text || "",
    img,
  };
}

function stableDelay(seed) {
  return ((hashStr(seed) % 45) / 10).toFixed(1) + "s";
}

function isTaskWaiting(t) {
  return Boolean(t.needs_human || t.status === "a_verifier");
}

function needsTasks(profileName = null) {
  return state.activeTasks.filter((t) => isTaskWaiting(t) && (!profileName || t.identity === profileName));
}

function runningTasks(profileName = null) {
  return state.activeTasks.filter((t) => (t.status === "en_cours" || t.status === "en_attente") && (!profileName || t.identity === profileName));
}

function isProfileErrored(profileName) {
  const p = state.profiles.find((x) => x.name === profileName);
  if (!p) return false;
  return p.observed === "error" || state.activeTasks.some((t) => t.identity === profileName && t.status === "bloque");
}

function profileMood(profileName) {
  if (!profileName) return "idle";
  const p = state.profiles.find((x) => x.name === profileName);
  if (!p) return "idle";
  if (isProfileErrored(profileName)) return "error";
  if (needsTasks(profileName).length > 0) return "needs";
  const activeRun = state.activeTasks.some((t) => t.identity === profileName && t.status === "en_cours");
  if (activeRun || p.observed === "running" || p.active_tasks > 0) return "working";
  if (p.observed === "sleeping" || p.observed === "stopped" || p.desired === "sleeping") return "asleep";
  return "idle";
}

function renderOrb(cfg, size = 34, mood = "idle", seed = "orb") {
  const delay = stableDelay(seed);
  const rawMode = cfg.mode || "auto";
  const effMode = rawMode === "auto" ? (cfg.img ? "photo" : "corner") : rawMode;

  // Photo-first when profile has a real uploaded logo (clear recognition at 15+ profiles)
  if (effMode === "photo" && cfg.img) {
    return `
      <span class="orb" data-color="${esc(cfg.color)}" data-mood="${esc(mood)}" style="--orb-sz:${size}px;--orb-delay:-${delay}">
        <span class="orb-ring" aria-hidden="true"></span>
        <img class="orb-photo-fill" src="${esc(cfg.img)}" alt="">
        ${mood === "working" || mood === "needs" || mood === "error" ? `<span class="orb-mood-dot" aria-hidden="true"></span>` : ""}
      </span>
    `;
  }

  const eyesSvg = mood === "asleep"
    ? `<g class="orb-eyes-g"><path class="orb-eye-sleep" d="M 10 21 Q 14.5 25.5 19 21"/><path class="orb-eye-sleep" d="M 29 21 Q 33.5 25.5 38 21"/></g>`
    : `<g class="orb-eyes-g"><ellipse class="orb-eye orb-eye-l" cx="15" cy="21" rx="3.4" ry="5.6"/><ellipse class="orb-eye orb-eye-r" cx="33" cy="21" rx="3.4" ry="5.6"/></g>`;

  let badgeHtml = "";
  if (effMode !== "none") {
    if (cfg.text) badgeHtml = `<span class="orb-badge"><span class="orb-badge-txt">${esc(cfg.text)}</span></span>`;
    else if (cfg.mark && FLOCK_MAP[cfg.mark]) badgeHtml = `<span class="orb-badge"><svg viewBox="0 0 24 24" aria-hidden="true">${FLOCK_MAP[cfg.mark].svg}</svg></span>`;
    else if (cfg.img) badgeHtml = `<span class="orb-badge"><img src="${esc(cfg.img)}" alt=""></span>`;
  }

  return `
    <span class="orb" data-color="${esc(cfg.color)}" data-mood="${esc(mood)}" style="--orb-sz:${size}px;--orb-delay:-${delay}">
      <span class="orb-ring" aria-hidden="true"></span>
      <span class="orb-body"><svg class="orb-face" viewBox="0 0 48 48" aria-hidden="true">${eyesSvg}</svg></span>
      ${badgeHtml}
    </span>
  `;
}

async function resizeAvatarFile(file) {
  if (!file || !/^image\//.test(file.type)) throw new Error("Choose a PNG, JPEG, WebP, GIF, or SVG image");
  const url = URL.createObjectURL(file);
  try {
    const img = new Image();
    img.src = url;
    await img.decode();
    const sz = 256;
    const w = img.naturalWidth || sz;
    const h = img.naturalHeight || sz;
    const canvas = document.createElement("canvas");
    canvas.width = sz; canvas.height = sz;
    const ctx = canvas.getContext("2d");
    ctx.imageSmoothingQuality = "high";
    if (Math.max(w, h) / Math.min(w, h) <= 1.25) {
      const s = Math.min(w, h);
      ctx.drawImage(img, (w - s) / 2, (h - s) / 2, s, s, 0, 0, sz, sz);
    } else {
      const k = (sz * 0.84) / Math.max(w, h);
      const dw = w * k, dh = h * k;
      ctx.drawImage(img, (sz - dw) / 2, (sz - dh) / 2, dw, dh);
    }
    let blob = await new Promise((r) => canvas.toBlob(r, "image/webp", 0.9));
    if (!blob || blob.type !== "image/webp") blob = await new Promise((r) => canvas.toBlob(r, "image/png"));
    return await new Promise((ok, ko) => {
      const fr = new FileReader();
      fr.onload = () => ok(String(fr.result));
      fr.onerror = () => ko(new Error("Unreadable image"));
      fr.readAsDataURL(blob);
    });
  } finally {
    URL.revokeObjectURL(url);
  }
}

// ---------- TOAST & DIALOGS ----------
let toastTimer = null;
function hideToast() {
  const el = $("#toast");
  clearTimeout(toastTimer);
  el.classList.remove("show");
  try { if (el.matches(":popover-open")) el.hidePopover(); } catch { /* noop */ }
}

function toast(msg) {
  const el = $("#toast");
  el.textContent = msg;
  try {
    if (el.matches(":popover-open")) el.hidePopover();
    el.showPopover();
  } catch { /* fallback */ }
  el.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => {
    el.classList.remove("show");
    setTimeout(() => { try { if (el.matches(":popover-open")) el.hidePopover(); } catch { /* noop */ } }, 200);
  }, 2600);
}

function showModalClean(dlg) {
  hideToast();
  dlg.showModal();
}

function confirmAction(title, msg, onConfirm, okLabel = "Confirm") {
  $("#cf-title").textContent = title;
  $("#cf-msg").textContent = msg;
  const dlg = $("#modal-confirm");
  const okBtn = $("#cf-ok");
  const next = okBtn.cloneNode(true);
  next.textContent = okLabel;
  okBtn.replaceWith(next);
  next.addEventListener("click", () => { dlg.close(); onConfirm(); });
  showModalClean(dlg);
}

function syncThemeColor(dark) {
  const m = document.querySelector('meta[name="theme-color"]');
  if (!m || !m.dataset.dark) return;
  if (!m.dataset.brand) m.dataset.brand = m.content;
  m.content = matchMedia("(pointer: coarse)").matches ? (dark ? m.dataset.dark : m.dataset.light) : m.dataset.brand;
}
function applyTheme(persist = true) {
  document.documentElement.dataset.theme = state.theme;
  if (persist) {
    localStorage.setItem("theme", state.theme);
    localStorage.setItem("ba_v4_theme", state.theme);
  }
  syncThemeColor(state.theme === "dark");
  const ic = icon(state.theme === "dark" ? "sun" : "moon");
  const icSm = icon(state.theme === "dark" ? "sun" : "moon", "sm");
  const b1 = $("#btn-theme"); if (b1) b1.innerHTML = ic;
  const mobTheme = $("#btn-theme-mob");
  if (mobTheme) mobTheme.innerHTML = icSm;
  const setTheme = $("#btn-theme-set");
  if (setTheme) setTheme.innerHTML = icSm;
}

// ---------- SERVER-FILTERED LIVE DATA FETCHING ----------
async function refreshProfiles() {
  const raw = await getJson("/api/profiles");
  state.profiles = raw.filter((p) => !p.parent);
  if (state.screen === "agent" && state.selectedAgent && !state.profiles.some((p) => p.name === state.selectedAgent)) {
    state.screen = "inbox";
    state.selectedAgent = null;
  }
}

async function refreshInboxData() {
  const [active, waiting, preview] = await Promise.all([
    getJson("/api/tasks?status=active&limit=100"),
    getJson("/api/tasks?status=en_attente&limit=50"),
    getJson("/api/tasks?quiet=0&limit=5"),
  ]);
  const seen = new Set();
  state.activeTasks = [...active, ...waiting].filter((t) => {
    if (seen.has(t.id)) return false;
    seen.add(t.id);
    return true;
  });
  state.inboxPreview = preview.filter((t) => !seen.has(t.id)).slice(0, 5);
}

async function refreshRuns(append = false) {
  const f = state.runsFilter;
  const qs = new URLSearchParams({ limit: "30" });
  if (f.q.trim()) qs.set("q", f.q.trim());
  if (f.status !== "all") qs.set("status", f.status);
  if (f.identity) qs.set("identity", f.identity);
  if (!f.quiet) qs.set("quiet", "0");
  if (append && state.runs.length) qs.set("before_id", String(state.runs[state.runs.length - 1].id));
  state.runsLoading = true;
  try {
    const rows = await getJson(`/api/tasks?${qs.toString()}`);
    state.runs = append ? [...state.runs, ...rows] : rows;
    state.runsHasMore = rows.length === 30;
  } finally {
    state.runsLoading = false;
  }
}

async function refreshAgentTasks(name, append = false) {
  if (!name) return;
  const qs = new URLSearchParams({ identity: name, limit: "30" });
  if (!state.agentShowQuiet) qs.set("quiet", "0");
  if (append && state.agentTasks.length) qs.set("before_id", String(state.agentTasks[state.agentTasks.length - 1].id));
  state.agentLoading = true;
  try {
    const rows = await getJson(`/api/tasks?${qs.toString()}`);
    if (state.selectedAgent !== name) return;
    state.agentTasks = append ? [...state.agentTasks, ...rows] : rows;
    state.agentHasMore = rows.length === 30;
  } finally {
    state.agentLoading = false;
  }
}

async function refreshSchedules() {
  state.schedules = await getJson("/api/schedules");
}

async function refreshHealth() {
  state.health = await getJson("/api/health");
  state.cooldowns = await getJson("/api/cooldowns").catch(() => []);
}

async function refreshSettings() {
  state.settingsData = await getJson("/api/settings");
}

async function refreshConfig() {
  const [cfg, eng, decs] = await Promise.all([
    getJson("/api/config").catch(() => null),
    getJson("/api/engines").catch(() => []),
    getJson("/api/decisions").catch(() => ({ decisions: [], default: "", openrouter: false })),
  ]);
  if (cfg) state.configData = cfg;
  if (Array.isArray(eng)) state.engines = eng;
  state.decisions = Array.isArray(decs?.decisions) ? decs.decisions : [];
  state.decisionDefault = decs?.default || "";
  state.decisionOpenRouter = Boolean(decs?.openrouter);
}

async function loadInitial() {
  try {
    const [skills, orModels, ocModels] = await Promise.all([
      getJson("/api/skills").catch(() => []),
      getJson("/api/models/openrouter").catch(() => []),
      getJson("/api/models/opencode").catch(() => []),
      refreshProfiles(),
      refreshInboxData(),
      refreshSchedules(),
      refreshHealth(),
      refreshSettings().catch(() => {}),
      refreshConfig(),
    ]);
    state.skills = Array.isArray(skills) ? skills : [];
    state.orModels = Array.isArray(orModels) ? orModels : [];
    state.ocModels = Array.isArray(ocModels) ? ocModels : [];

    const def = state.engines.find((e) => e.default) || state.engines[0];
    const savedEng = localStorage.getItem("ba_live_engine");
    if (savedEng !== null && (savedEng === "" || state.engines.some((e) => e.key === savedEng) || savedEng.startsWith("openrouter/") || savedEng.startsWith("opencode/"))) {
      state.composer.engine = savedEng;
    } else if (def) {
      state.composer.engine = def.key;
    }

    state.loaded = true;
    state.online = true;
    await applyInitialHash();
    render();
  } catch (err) {
    state.loaded = true;
    state.online = false;
    render();
    toast(`Backend unreachable: ${err.message}`);
  }
}

function isUserEditingStage() {
  const a = document.activeElement;
  if (a && a.closest("#stage") && a.matches("input, textarea")) return true;
  if ($("#stage .picker.open")) return true;
  return false;
}

function scheduleRender() {
  updateSidebarChrome();
  if (isUserEditingStage()) {
    state.pendingRender = true;
    return;
  }
  state.pendingRender = false;
  render();
}

function connectStream() {
  if (!("EventSource" in window)) return;
  let es = null;
  let timer = null;
  const open = () => {
    if (es) return;
    es = new EventSource("/api/stream");
    es.onopen = () => { state.online = true; updateHostLed(); };
    es.addEventListener("profiles", () => { refreshProfiles().then(scheduleRender).catch(() => {}); });
    es.addEventListener("tasks", () => {
      const jobs = [refreshInboxData(), refreshHealth()];
      if (state.screen === "runs") jobs.push(refreshRuns(false));
      if (state.screen === "agent" && state.selectedAgent) jobs.push(refreshAgentTasks(state.selectedAgent, false));
      Promise.all(jobs).then(scheduleRender).catch(() => {});
    });
    es.addEventListener("schedules", () => { refreshSchedules().then(scheduleRender).catch(() => {}); });
    es.addEventListener("meta", () => {
      Promise.all([refreshConfig(), refreshEngines()]).then(scheduleRender).catch(() => {});
    });
    es.onerror = () => {
      state.online = false;
      updateHostLed();
      es?.close();
      es = null;
      clearTimeout(timer);
      timer = setTimeout(open, 3500);
    };
  };
  open();
  // Live heartbeat + screenshot refresh for running tasks
  setInterval(() => {
    if (document.visibilityState === "hidden") return;
    if (state.activeTasks.some((t) => t.status === "en_cours")) {
      state.shotTick += 1;
      if ((state.screen === "inbox" || state.screen === "agent") && !isUserEditingStage()) render();
    }
  }, 6000);
  setInterval(() => {
    if (document.visibilityState === "hidden") return;
    refreshHealth().then(() => {
      updateHostLed();
      if (state.screen === "settings" && state.settingsTab === "host" && !isUserEditingStage()) render();
    }).catch(() => { state.online = false; updateHostLed(); });
    if (state.screen === "settings" && state.settingsTab === "general" && !Object.keys(state.settingsDirty).length && !state.settingsErase.size) {
      Promise.all([refreshSettings(), refreshConfig()]).then(() => { if (!isUserEditingStage()) render(); }).catch(() => {});
    }
  }, 12000);
}

// ---------- NAVIGATION & HASH SYNC ----------
function syncHash() {
  let target = "#inbox";
  if (state.screen === "runs") target = "#runs";
  else if (state.screen === "room") target = "#profiles";
  else if (state.screen === "settings") target = "#settings";
  else if (state.screen === "agent" && state.selectedAgent) target = `#agent/${encodeURIComponent(state.selectedAgent)}`;
  else if (state.screen === "day1") target = "#day1";
  else if (state.screen === "inbox" && state.deepTask && location.hash.startsWith("#tasks/")) return;
  if (location.hash !== target) {
    try { history.replaceState(null, "", target); } catch { /* noop */ }
  }
}

async function applyInitialHash() {
  const h = (location.hash || "")
    .replace(/^#taches(?=$|\/)/, "#tasks")
    .replace(/^#profils$/, "#profiles")
    .replace(/^#reglages$/, "#settings");
  const taskMatch = h.match(/^#tasks\/(\d+)/);
  const agentMatch = h.match(/^#agents?\/([^/]+)/);
  if (taskMatch) {
    const tid = Number(taskMatch[1]);
    state.screen = "inbox";
    state.mobShowSidebar = false;
    state.expandedTasks.add(tid);
    try {
      const t = await getJson(`/api/tasks/${tid}`);
      state.deepTask = t;
      ensureTaskDetails(t);
    } catch {
      toast(`Task #${tid} not found`);
    }
  } else if (agentMatch) {
    const name = decodeURIComponent(agentMatch[1]);
    if (state.profiles.some((p) => p.name === name)) {
      const changed = state.selectedAgent !== name;
      state.screen = "agent";
      state.selectedAgent = name;
      state.mobShowSidebar = false;
      if (changed) state.agentTasks = [];
      await refreshAgentTasks(name, false);
    }
  } else if (h === "#runs" || h === "#tasks") {
    state.screen = "runs";
    state.mobShowSidebar = false;
    await refreshRuns(false);
  } else if (h === "#profiles") {
    state.screen = "room";
    state.mobShowSidebar = false;
  } else if (h === "#settings") {
    state.screen = "settings";
    state.mobShowSidebar = false;
    await Promise.all([refreshSettings(), refreshConfig(), refreshHealth()]).catch(() => {});
  } else if (h === "#inbox") {
    state.screen = "inbox";
    state.deepTask = null;
    state.mobShowSidebar = false;
  } else if (h === "#day1" || (!h && state.profiles.length === 0)) {
    state.screen = "day1";
  }
}

async function navigateTo(screen) {
  state.screen = screen;
  state.mobShowSidebar = false;
  if (screen !== "inbox") state.deepTask = null;
  syncHash();
  render();
  if (screen === "runs") {
    await refreshRuns(false);
    render();
  } else if (screen === "settings") {
    await Promise.all([refreshSettings(), refreshConfig(), refreshHealth()]).catch(() => {});
    render();
  }
}

async function openAgent(name, tab = "activity") {
  const changed = state.selectedAgent !== name;
  state.screen = "agent";
  state.selectedAgent = name;
  state.agentTab = tab;
  state.mobShowSidebar = false;
  if (changed) state.agentTasks = [];
  syncHash();
  render();
  if (tab === "activity") {
    await refreshAgentTasks(name, false);
    render();
  }
}

function updateHostLed() {
  const led = $("#host-led");
  if (!led) return;
  const h = state.health;
  const age = h?.reconciler_beat ? Math.max(0, (h.now || Date.now() / 1000) - h.reconciler_beat) : null;
  const hasErr = Boolean(h?.workers_error?.length);
  if (!state.online || age === null || age > 30) {
    led.className = "status-led bad";
    led.title = !state.online ? "Offline" : "Host worker silent";
  } else if (hasErr || (h?.doctor?.value?.fail || 0) > 0) {
    led.className = "status-led warn";
    led.title = "Host warning";
  } else {
    led.className = "status-led ok";
    led.title = `Host active (${Math.round(age)}s ago)`;
  }
}

function updateSidebarChrome() {
  const needsN = needsTasks().length;
  $("#nav-inbox-count").textContent = String(needsN);
  $("#nav-inbox-count").classList.toggle("warn", needsN > 0);
  $("#nav-room-count").textContent = String(state.profiles.length);
  $("#nav-runs-count").textContent = state.health?.tasks_total ? Number(state.health.tasks_total).toLocaleString("en-US") : "";
  $("#mob-inbox-dot").classList.toggle("hidden", needsN === 0);

  $("#nav-inbox").classList.toggle("active", state.screen === "inbox");
  $("#nav-runs").classList.toggle("active", state.screen === "runs");
  $("#nav-room").classList.toggle("active", state.screen === "room");
  $("#nav-settings").classList.toggle("active", state.screen === "settings" || state.screen === "day1");
  updateHostLed();

  $("#shell").classList.toggle("mob-show-sidebar", state.mobShowSidebar);
  $$("#mob-bar [data-mob]").forEach((b) => {
    const m = b.dataset.mob;
    const isAct = state.mobShowSidebar
      ? m === "agents"
      : (m === "inbox" && state.screen === "inbox") ||
        (m === "runs" && state.screen === "runs") ||
        (m === "agents" && (state.screen === "room" || state.screen === "agent")) ||
        (m === "settings" && (state.screen === "settings" || state.screen === "day1"));
    b.classList.toggle("active", isAct);
  });

  renderSidebarAgents();
}

function renderSidebarAgents() {
  const q = state.search.trim().toLowerCase();
  const filtered = state.profiles.filter((p) =>
    !q ||
    p.name.toLowerCase().includes(q) ||
    (p.notes || "").toLowerCase().includes(q) ||
    (p.tags || []).some((t) => t.toLowerCase().includes(q)) ||
    (p.account_status || []).some((a) => a.site.toLowerCase().includes(q))
  );

  const tagFreq = new Map();
  for (const p of state.profiles) {
    const g = (p.tags && p.tags[0]) || "Other";
    tagFreq.set(g, (tagFreq.get(g) || 0) + 1);
  }
  const groups = new Map();
  for (const p of filtered) {
    const g = (p.tags && p.tags[0]) || "Other";
    if (!groups.has(g)) groups.set(g, []);
    groups.get(g).push(p);
  }
  const sortedGroups = [...groups.entries()].sort(([a], [b]) => {
    if (a === "Other") return 1;
    if (b === "Other") return -1;
    return (tagFreq.get(b) || 0) - (tagFreq.get(a) || 0) || a.localeCompare(b);
  });

  let html = "";
  for (const [groupName, items] of sortedGroups) {
    const collapsed = state.collapsedGroups.has(groupName) && !q;
    html += `
      <button type="button" class="sb-group-head" data-toggle-group="${esc(groupName)}" aria-expanded="${!collapsed}">
        <span class="sb-group-left">${icon(collapsed ? "chevron-right" : "chevron-down", "sm")}<span>${esc(groupName)}</span></span>
        <span class="sb-group-cnt">${items.length}</span>
      </button>
    `;
    if (!collapsed) {
      for (const p of items) {
        const n = needsTasks(p.name).length;
        const err = isProfileErrored(p.name);
        const pl = PROF_LABELS[p.observed] || PROF_LABELS.stopped;
        const active = state.screen === "agent" && state.selectedAgent === p.name;
        const sites = (p.account_status || []).slice(0, 2).map((a) => a.site.replace(/\.(com|fr|org|ai|so|app|net|io)$/, "")).join(", ");
        const sub = err
          ? (p.message || "Error")
          : n > 0
            ? `${n} waiting on you`
            : sites || (p.notes ? p.notes.slice(0, 32) : pl.label);
        html += `
          <button type="button" class="comp-row${active ? " active" : ""}" data-open-agent="${esc(p.name)}">
            ${renderOrb(getProfileOrb(p.name), 32, profileMood(p.name), p.name)}
            <div class="comp-info">
              <div class="comp-name">${esc(pname(p.name))}</div>
              <div class="comp-sub">${esc(sub)}</div>
            </div>
            <div class="comp-end">
              ${n > 0 ? `<span class="need-count">${n}</span>` : `<span class="live-dot ${err ? "bad" : pl.tone}" title="${esc(pl.label)}"></span>`}
            </div>
          </button>
        `;
      }
    }
  }
  if (!state.loaded) {
    html = `<div class="calm-empty" style="margin-top:10px;padding:18px 12px"><p>Connecting...</p></div>`;
  } else if (!filtered.length) {
    html = `<div class="calm-empty" style="margin-top:10px;padding:18px 12px"><p>${state.search ? `No agent matches "${esc(state.search)}"` : "No browser agents yet"}</p></div>`;
  }

  const list = $("#sb-list");
  list.innerHTML = html;
  list.querySelectorAll("[data-toggle-group]").forEach((b) => {
    b.addEventListener("click", () => {
      const g = b.dataset.toggleGroup;
      if (state.collapsedGroups.has(g)) state.collapsedGroups.delete(g);
      else state.collapsedGroups.add(g);
      renderSidebarAgents();
    });
  });
  list.querySelectorAll("[data-open-agent]").forEach((b) => {
    b.addEventListener("click", () => openAgent(b.dataset.openAgent, "activity"));
  });
}

// ---------- TASK DETAILS (LAZY OUTPUT + TIMELINE) ----------
function taskDetailKey(t) {
  return `${t.id}:${t.updated_at}`;
}

function findTaskById(id) {
  return (
    state.activeTasks.find((t) => t.id === id) ||
    state.inboxPreview.find((t) => t.id === id) ||
    state.runs.find((t) => t.id === id) ||
    state.agentTasks.find((t) => t.id === id) ||
    (state.deepTask && state.deepTask.id === id ? state.deepTask : null)
  );
}

async function ensureTaskDetails(t) {
  const key = taskDetailKey(t);
  if (state.taskDetails.has(key)) return;
  state.taskDetails.set(key, { loading: true, events: [], output: null });
  try {
    const [events, output] = await Promise.all([
      getJson(`/api/tasks/${t.id}/events`).catch(() => []),
      t.output ? getJson(`/api/tasks/${t.id}/output`).catch(() => null) : Promise.resolve(null),
    ]);
    state.taskDetails.set(key, { loading: false, events, output });
  } catch {
    state.taskDetails.set(key, { loading: false, events: [], output: null });
  }
  if (state.expandedTasks.has(t.id) && !isUserEditingStage()) render();
}

function fmtOutVal(v) {
  if (v === null || v === undefined || v === "") return "";
  if (typeof v === "number") return v.toLocaleString("en-US");
  if (typeof v === "boolean") return v ? "yes" : "no";
  return String(v);
}

function exportCsv(taskId, o) {
  const items = o.items || [];
  const cols = [...(o.columns || []), ...(items.some((r) => r.url) ? ["url"] : [])];
  const cell = (x) => {
    let v = x == null ? "" : String(x);
    if (/^[=+\-@\t\r]/.test(v)) v = "'" + v;
    return /[,"\n\r]/.test(v) ? `"${v.replace(/"/g, '""')}"` : v;
  };
  const csv = [cols.map(cell).join(","), ...items.map((r) => cols.map((c) => cell(r[c])).join(","))].join("\r\n");
  const blob = new Blob([csv], { type: "text/csv" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = `task-${taskId}.csv`;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}

const IMG_RX = /\.(png|jpe?g|webp|gif|avif)(\?|#|$)/i;

function renderOutput(taskId, o) {
  if (!o || !o.kind) return "";
  const fUrl = (f) => `/api/files/${taskId}/${encodeURIComponent(f)}`;
  let body = "";
  if (o.kind === "verdict") {
    body = `
      <div class="out-answer">${esc(o.answer)}${o.confidence ? ` <span class="state-chip mut">${esc(o.confidence)}</span>` : ""}</div>
      ${(o.reasons || []).length ? `<ul class="out-list">${o.reasons.map((r) => `<li>${esc(r)}</li>`).join("")}</ul>` : ""}
    `;
  } else if (o.kind === "value") {
    body = `
      <div class="out-val-row"><span class="out-val">${esc(fmtOutVal(o.value))}</span>${o.unit ? `<span class="out-unit">${esc(o.unit)}</span>` : ""}</div>
      ${o.label ? `<div class="hc-detail">${esc(o.label)}</div>` : ""}
      ${o.url ? `<div class="hc-detail"><a href="${esc(o.url)}" target="_blank" rel="noopener">${esc(o.url)}</a></div>` : ""}
    `;
  } else if (o.kind === "record") {
    body = `<div class="out-kv">${Object.entries(o.fields || {}).map(([k, v]) => `<div class="out-k">${esc(k)}</div><div class="out-v">${esc(fmtOutVal(v))}</div>`).join("")}</div>`;
  } else if (o.kind === "list") {
    const items = o.items || [];
    const cols = o.columns || (items[0] ? Object.keys(items[0]).filter((k) => k !== "url" && k !== "image") : []);
    const hasUrl = items.some((r) => r.url);
    body = items.length ? `
      <div class="section-bar">
        <span class="section-meta">${items.length} rows</span>
        <button type="button" class="btn subtle sm" data-export-csv="${taskId}">${icon("download", "sm")} CSV</button>
      </div>
      <div class="out-table-wrap">
        <table class="out-table">
          <thead><tr>${cols.map((c) => `<th>${esc(c)}</th>`).join("")}${hasUrl ? "<th>Link</th>" : ""}</tr></thead>
          <tbody>
            ${items.slice(0, 50).map((r) => `
              <tr>
                ${cols.map((c) => `<td>${esc(fmtOutVal(r[c]))}</td>`).join("")}
                ${hasUrl ? `<td>${r.url ? `<a href="${esc(r.url)}" target="_blank" rel="noopener">Open</a>` : ""}</td>` : ""}
              </tr>
            `).join("")}
          </tbody>
        </table>
      </div>
    ` : `<div class="hc-detail">No rows found.</div>`;
  } else if (o.kind === "files") {
    const items = o.items || [];
    const imgs = items.filter((it) => IMG_RX.test(it.file || it.url || ""));
    const docs = items.filter((it) => !IMG_RX.test(it.file || it.url || ""));
    body = `
      ${imgs.length ? `<div class="out-gal">${imgs.map((it) => {
        const src = it.file ? fUrl(it.file) : it.url;
        return `<figure><a href="${esc(src)}" target="_blank" rel="noopener"><img loading="lazy" src="${esc(src)}" alt="${esc(it.name || "")}"></a><figcaption>${esc(it.name || it.file || "")}</figcaption></figure>`;
      }).join("")}</div>` : ""}
      ${docs.length ? `<div class="out-files">${docs.map((it) => {
        const src = it.file ? fUrl(it.file) : it.url;
        return `<a class="out-file" href="${esc(src)}" target="_blank" rel="noopener" ${it.file ? "download" : ""}><div class="out-file-left">${icon("file", "sm")}<span class="out-file-name">${esc(it.name || it.file || it.url)}</span></div>${icon("download", "sm")}</a>`;
      }).join("")}</div>` : ""}
    `;
  } else if (o.kind === "action") {
    body = `
      <div class="out-answer">${esc(o.done || "Action completed")}${o.ref ? ` (${esc(o.ref)})` : ""}</div>
      ${o.url ? `<div><a class="btn subtle sm" href="${esc(o.url)}" target="_blank" rel="noopener">${icon("external", "sm")} Open page</a></div>` : ""}
      ${o.file ? `<a href="${esc(fUrl(o.file))}" target="_blank" rel="noopener"><img class="trace-shot" src="${esc(fUrl(o.file))}" alt="Proof"></a>` : ""}
    `;
  }
  if (!body) return "";
  return `
    <div class="out-box">
      ${body}
      ${o.missing ? `<div class="hc-detail">Not done: ${esc(o.missing)}</div>` : ""}
      ${(o.sources || []).length ? `<div class="section-meta">${o.sources.length} source${o.sources.length > 1 ? "s" : ""} read</div>` : ""}
    </div>
  `;
}

function renderTaskDetailsPanel(t) {
  const det = state.taskDetails.get(taskDetailKey(t));
  if (!det || det.loading) {
    return `<div class="hc-trace"><div class="hc-detail">Loading result and timeline...</div></div>`;
  }
  const fUrl = (f) => `/api/files/${t.id}/${encodeURIComponent(f)}`;
  const usedFiles = new Set([det.output?.file, ...((det.output?.items || []).map((i) => i.file))].filter(Boolean));
  const extraFiles = (t.files || []).filter((f) => !usedFiles.has(f));
  const isWaiting = isTaskWaiting(t);
  const isEnded = t.status === "termine" || t.status === "echec" || t.status === "annulee";
  const canStop = !isEnded;
  const canLaunch = t.status === "en_attente" && !t.launch;

  return `
    <div class="hc-trace">
      ${t.result ? renderMarkdown(t.result) : ""}
      ${(t.results && t.results.length) ? `
        <details class="nc-appear-details">
          <summary>Previous results (${t.results.length})</summary>
          <div class="nc-appear-body">${t.results.map((r) => renderMarkdown(r)).join("")}</div>
        </details>
      ` : ""}
      ${det.output ? renderOutput(t.id, det.output) : ""}
      ${extraFiles.length ? `
        <div class="out-files">
          ${extraFiles.map((f) => `<a class="out-file" href="${esc(fUrl(f))}" target="_blank" rel="noopener" ${IMG_RX.test(f) ? "" : "download"}><div class="out-file-left">${icon("file", "sm")}<span class="out-file-name">${esc(f)}</span></div>${icon("download", "sm")}</a>`).join("")}
        </div>
      ` : ""}

      <form class="follow-form" data-follow-task="${t.id}" data-is-waiting="${isWaiting ? "1" : ""}">
        <textarea name="text" rows="2" placeholder="${isWaiting ? "Hand back to the AI with an instruction..." : "Send a follow-up instruction to resume this task..."}"></textarea>
        <div class="follow-bar">
          <span class="section-meta">Engine: ${esc(state.composer.engine === "" ? "Queue for CLI" : shortEngineLabel(state.composer.engine))}</span>
          <button type="submit" class="btn subtle sm">${icon("send", "sm")} ${isWaiting ? "Hand back to AI" : "Send follow-up"}</button>
        </div>
      </form>

      <div class="hc-acts">
        ${canLaunch ? `<button type="button" class="btn subtle sm" data-task-launch="${t.id}">${icon("play", "sm")} Run now</button>` : ""}
        ${canStop ? `<button type="button" class="btn subtle sm" data-task-stop="${t.id}">${icon("square", "sm")} Stop</button>` : ""}
        ${t.session ? `<button type="button" class="btn ghost sm" data-copy-cli="${esc(t.session)}">${icon("copy", "sm")} Copy session</button>` : ""}
        ${isEnded ? `<button type="button" class="btn ghost sm" data-task-delete="${t.id}">${icon("trash", "sm")} Delete</button>` : ""}
      </div>

      ${det.events.length ? `
        <div class="trace-list">
          ${det.events.slice(-20).map((e) => {
            const ts = new Date(e.ts * 1000).toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit", second: "2-digit" });
            let msg = e.message || "";
            let shot = "";
            if (e.kind === "status") {
              const [tok, ...rest] = String(msg).trim().split(/\s+/);
              if (TASK_LABELS[tok]) {
                msg = rest.length ? `${TASK_LABELS[tok].label}: ${rest.join(" ")}` : TASK_LABELS[tok].label;
              }
            } else if (e.kind === "jev" || e.kind === "read" || e.kind === "run") {
              try {
                const j = JSON.parse(msg);
                if (j && typeof j === "object") {
                  if (j.shot) shot = `/api/shots/${t.id}/${encodeURIComponent(j.shot)}`;
                  msg = j.goal || j.url || j.reason || j.status || msg;
                }
              } catch { /* raw text */ }
            }
            return `
              <div class="trace-row">
                <span class="trace-ts">${esc(ts)}</span>
                <div class="trace-msg">
                  <span>${esc(String(msg).slice(0, 260))}</span>
                  ${shot ? `<a href="${esc(shot)}" target="_blank" rel="noopener"><img class="trace-shot" loading="lazy" src="${esc(shot)}" alt="Step screenshot"></a>` : ""}
                </div>
              </div>
            `;
          }).join("")}
        </div>
      ` : ""}
    </div>
  `;
}

function renderTaskCard(t, showAgent = true) {
  const tl = TASK_LABELS[t.status] || { label: t.status, tone: "mut" };
  const isOpen = state.expandedTasks.has(t.id);
  const isActive = t.status === "en_cours" || isTaskWaiting(t);
  const mood = t.status === "bloque" ? "error" : isTaskWaiting(t) ? "needs" : t.status === "en_cours" ? "working" : "idle";
  const shotBase = t.last_shot ? `/api/shots/${t.id}/${encodeURIComponent(t.last_shot)}` : "";
  const shotUrl = shotBase ? (t.status === "en_cours" ? `${shotBase}?t=${state.shotTick}` : shotBase) : "";
  const liveHref = t.takeover_url || t.vnc_url || `/wake/${encodeURIComponent(t.identity)}`;

  const metaParts = [ago(t.updated_at || t.created_at), `#${t.id}`];
  if (t.duration_s) metaParts.push(dur(t.duration_s));
  if (t.cost_usd > 0) metaParts.push(usd(t.cost_usd));
  if (t.created_by) metaParts.push(byLabel(t.created_by));

  const finishLabel = t.status === "a_verifier"
    ? "Approve result"
    : t.final_click
      ? `I clicked "${t.final_click}"`
      : "Mark finished";

  return `
    <article class="hcard" data-task-id="${t.id}">
      <div class="hc-top">
        <div class="hc-who">
          ${showAgent ? renderOrb(getProfileOrb(t.identity), 34, mood, `${t.identity}-${t.id}`) : ""}
          ${showAgent ? `<button type="button" class="hc-who-btn" data-jump-agent="${esc(t.identity)}">${esc(pname(t.identity))}</button>` : ""}
          <span class="state-chip ${tl.tone}"><span class="live-dot ${tl.tone}"></span>${esc(tl.label)}</span>
          ${t.quiet ? `<span class="state-chip mut">Quiet</span>` : ""}
        </div>
        <div class="hc-meta">${metaParts.map((m) => `<span>${esc(m)}</span>`).join("")}</div>
      </div>

      <div class="hc-body">
        <div class="hc-goal">${esc(t.goal)}</div>
        ${t.detail ? `<div class="hc-detail">${esc(t.detail)}</div>` : ""}
        ${!isOpen && t.result ? `<div class="hc-detail">${esc(String(t.result).split("\n").find((l) => l.trim())?.slice(0, 180) || "")}</div>` : ""}
      </div>

      ${shotUrl ? `
        <figure class="shot-frame">
          <div class="shot-bar">
            <span class="shot-url">${isActive ? `${esc(pname(t.identity))} live capture` : `${esc(pname(t.identity))} capture`}</span>
            ${isActive
              ? `<a class="shot-cta" href="${esc(liveHref)}" target="_blank" rel="noopener">Open live browser</a>`
              : `<a class="shot-cta" href="${esc(shotBase)}" target="_blank" rel="noopener">View full capture</a>`
            }
          </div>
          <a href="${esc(isActive ? liveHref : shotBase)}" target="_blank" rel="noopener">
            <img loading="lazy" src="${esc(shotUrl)}" alt="Browser capture for task ${t.id}">
          </a>
        </figure>
      ` : ""}

      <div class="hc-foot">
        <div class="hc-acts">
          ${t.needs_human ? `<a class="btn pri sm" href="${esc(liveHref)}" target="_blank" rel="noopener">${icon("external", "sm")} Take over</a>` : ""}
          ${(t.status === "a_verifier" || t.status === "a_valider")
            ? `<button type="button" class="btn ${t.status === "a_verifier" ? "pri" : "subtle"} sm" data-task-act="finish" data-id="${t.id}">${esc(finishLabel)}</button>`
            : t.needs_human
              ? `<button type="button" class="btn subtle sm" data-task-act="done" data-id="${t.id}">Mark done</button>`
              : ""
          }
          ${t.needs_human ? `<button type="button" class="btn ghost sm" data-task-act="ignore" data-id="${t.id}">Skip</button>` : ""}
        </div>
        <button type="button" class="btn ghost sm" data-toggle-trace="${t.id}">
          ${icon(isOpen ? "chevron-down" : "chevron-right", "sm")} Details
        </button>
      </div>

      ${isOpen ? renderTaskDetailsPanel(t) : ""}
    </article>
  `;
}

function renderTaskRowList(list, showAgent = true) {
  if (!list.length) return `<p class="hc-detail">No matching runs.</p>`;
  return `
    <div class="hist-list">
      ${list.map((t) => {
        const tl = TASK_LABELS[t.status] || { label: t.status, tone: "mut" };
        const isOpen = state.expandedTasks.has(t.id);
        return `
          <div class="hist-item">
            <button type="button" class="hist-row" data-toggle-trace="${t.id}">
              <span class="live-dot ${tl.tone}" title="${esc(tl.label)}"></span>
              <div class="hist-main">
                <div class="hist-goal">${esc(t.goal)}</div>
                <div class="hist-sub">
                  ${showAgent ? `<span>${esc(pname(t.identity))}</span>` : ""}
                  <span>${esc(tl.label)}</span>
                  <span>${esc(ago(t.updated_at || t.created_at))}</span>
                  <span>#${t.id}</span>
                  ${t.cost_usd > 0 ? `<span>${esc(usd(t.cost_usd))}</span>` : ""}
                  ${t.quiet ? `<span>Quiet</span>` : ""}
                </div>
              </div>
              ${icon(isOpen ? "chevron-down" : "chevron-right", "sm")}
            </button>
            ${isOpen ? `<div class="hist-detail">${renderTaskDetailsPanel(t)}</div>` : ""}
          </div>
        `;
      }).join("")}
    </div>
  `;
}

// ---------- COMPOSER (ZERO RUN DEPTH, CLICK MODEL + OPENROUTER PICKERS, NO SILENT OPTION DROPS) ----------
function renderAskCard() {
  const a = state.activeAsk;
  if (!a) return "";
  const items = a.plan?.items || [];
  return `
    <div class="ask-card">
      <div class="section-bar">
        <strong>${a.status === "prete" ? "Planned by router" : a.status === "erreur" ? "Could not route request" : "Routing your sentence..."}</strong>
        <button type="button" class="icon-btn" id="btn-ask-close" aria-label="Dismiss">${icon("x", "sm")}</button>
      </div>
      ${a.status === "demandee" || a.status === "en_cours" ? `<div class="hc-detail">"${esc(a.text)}"</div>` : ""}
      ${a.status === "erreur" ? `<div class="hc-detail">${esc(a.message || "Select a specific agent instead of Auto-route.")}</div>` : ""}
      ${a.status === "prete" ? `
        ${items.map((it) => `
          <div class="ask-item">
            <strong>${esc(pname(it.identity || it.profile || ""))}</strong>
            <span>${esc(it.goal || "")}</span>
            ${it.cron ? `<span class="section-meta">Schedule: ${esc(it.cron)}</span>` : ""}
          </div>
        `).join("")}
        ${a.plan?.note ? `<div class="hc-detail">${esc(a.plan.note)}</div>` : ""}
        <div class="hc-acts">
          <button type="button" class="btn pri sm" id="btn-ask-confirm">Create ${items.length > 1 ? `${items.length} tasks` : "task"}</button>
          <button type="button" class="btn ghost sm" id="btn-ask-cancel">Cancel</button>
        </div>
      ` : ""}
    </div>
  `;
}

function renderComposerInner(targetProfileName) {
  const isAuto = !targetProfileName && state.composer.target === "auto";
  const engLabel = shortEngineLabel(state.composer.engine);
  const targetLabel = isAuto ? "Auto-route" : pname(targetProfileName || state.composer.target);
  const placeholder = targetProfileName
    ? `Ask ${pname(targetProfileName)} to run a task`
    : isAuto
      ? "Ask any agent to run a task"
      : `Ask ${pname(state.composer.target)} to run a task`;

  const engQ = state.engineCatalogSearch.trim().toLowerCase();
  const filteredOr = engQ
    ? state.orModels.filter((m) => (m.id || "").toLowerCase().includes(engQ) || (m.label || "").toLowerCase().includes(engQ)).slice(0, 12)
    : [];
  const decQ = state.decisionCatalogSearch.trim().toLowerCase();
  const filteredDecOr = decQ
    ? state.orModels.filter((m) => (m.id || "").toLowerCase().includes(decQ) || (m.label || "").toLowerCase().includes(decQ)).slice(0, 8)
    : [];

  const activeChips = [];
  if (!isAuto && state.composer.decision) activeChips.push({ key: "decision", label: `Clicks: ${shortDecisionLabel(state.composer.decision)}` });
  if (!isAuto && state.composer.repeat !== "once") activeChips.push({ key: "repeat", label: state.composer.repeat === "daily" ? "Daily" : "Weekdays" });
  if (!isAuto && state.composer.egress !== "auto") activeChips.push({ key: "egress", label: state.composer.egress === "proxy" ? "Proxy" : "Direct IP" });
  if (!isAuto && state.composer.sites.trim()) activeChips.push({ key: "sites", label: `Sites: ${state.composer.sites.trim().slice(0, 24)}` });
  if (state.composer.quiet) activeChips.push({ key: "quiet", label: "Quiet" });
  if (!isAuto && state.composer.shared) activeChips.push({ key: "shared", label: "Shared" });

  return `
    ${renderAskCard()}
    <form class="composer" id="composer-form">
      <textarea id="comp-input" rows="1" placeholder="${esc(placeholder)}">${esc(state.composer.text)}</textarea>
      <div class="comp-bar">
        <div class="comp-opts">
          ${!targetProfileName ? `
            <div class="picker" id="picker-target">
              <button type="button" class="picker-btn" data-picker-toggle="picker-target" aria-haspopup="listbox" aria-expanded="false">
                ${icon("globe", "sm")}<span>${esc(targetLabel)}</span>${icon("chevron-down", "sm")}
              </button>
              <div class="picker-menu" role="listbox">
                <button type="button" class="picker-opt${state.composer.target === "auto" ? " active" : ""}" role="option" data-pick-target="auto">
                  <span>Auto-route by sentence</span><span class="picker-hint">AI router</span>
                </button>
                <div class="picker-sep"></div>
                ${state.profiles.map((p) => `
                  <button type="button" class="picker-opt${state.composer.target === p.name ? " active" : ""}" role="option" data-pick-target="${esc(p.name)}">
                    <span>${esc(pname(p.name))}</span><span class="picker-hint">${esc((p.tags && p.tags[0]) || "Other")}</span>
                  </button>
                `).join("")}
              </div>
            </div>
          ` : ""}

          <div class="picker" id="picker-engine">
            <button type="button" class="picker-btn" data-picker-toggle="picker-engine" aria-haspopup="listbox" aria-expanded="false" title="Run with">
              ${icon("cpu", "sm")}<span>${esc(engLabel)}</span>${icon("chevron-down", "sm")}
            </button>
            <div class="picker-menu" role="listbox" data-keep-open>
              ${state.orModels.length ? `<input class="picker-search" id="in-eng-cat-search" value="${esc(state.engineCatalogSearch)}" placeholder="Search ${state.orModels.length} OpenRouter models...">` : ""}
              ${filteredOr.length ? `
                ${filteredOr.map((m) => `
                  <button type="button" class="picker-opt${state.composer.engine === m.id ? " active" : ""}" role="option" data-pick-engine="${esc(m.id)}">
                    <span>${esc(cleanLabel(m.label || m.id))}</span><span class="picker-hint">OpenRouter</span>
                  </button>
                `).join("")}
                <div class="picker-sep"></div>
              ` : ""}
              ${state.engines.filter((e) => !e.full).map((e) => `
                <button type="button" class="picker-opt${e.key === state.composer.engine ? " active" : ""}" role="option" data-pick-engine="${esc(e.key)}">
                  <span>${esc(cleanLabel(e.label))}</span><span class="picker-hint">${esc(e.harness)}</span>
                </button>
              `).join("")}
              <div class="picker-sep"></div>
              <button type="button" class="picker-opt${state.composer.engine === "" ? " active" : ""}" role="option" data-pick-engine="">
                <span>Don't run (queue for CLI)</span><span class="picker-hint">bin/admin</span>
              </button>
            </div>
          </div>

          <div class="picker" id="picker-options">
            <button type="button" class="picker-btn" data-picker-toggle="picker-options" aria-haspopup="dialog" aria-expanded="false">
              ${icon("tune", "sm")}<span>Options</span>
            </button>
            <div class="picker-menu opts-panel" data-keep-open>
              ${isAuto ? `
                <div class="opt-block">
                  <span class="opt-lbl">Auto-route mode</span>
                  <span class="opt-note">Pick a specific agent instead of Auto-route to set click decision model, schedule, proxy exit, or allowed sites.</span>
                </div>
                <div class="opt-block">
                  <span class="opt-lbl">Flags</span>
                  <div class="hc-acts">
                    <button type="button" class="skill-chip${state.composer.quiet ? " active" : ""}" data-toggle-quiet-flag>Quiet (no phone alert)</button>
                  </div>
                </div>
              ` : `
                <div class="opt-block">
                  <span class="opt-lbl">Click decision model</span>
                  <div class="seg-group" role="radiogroup" aria-label="Click decision model">
                    <button type="button" class="seg-btn${state.composer.decision === "" ? " active" : ""}" data-pick-decision="">Default (${esc(shortDecisionLabel(state.config?.use?.click || state.decisionDefault || "jev"))})</button>
                    <button type="button" class="seg-btn${state.composer.decision === "jev" ? " active" : ""}" data-pick-decision="jev">Jev</button>
                    ${state.composer.decision.startsWith("openrouter/") ? `<button type="button" class="seg-btn active" data-pick-decision="${esc(state.composer.decision)}">${esc(shortDecisionLabel(state.composer.decision))}</button>` : ""}
                  </div>
                  ${state.decisionOpenRouter && state.orModels.length ? `
                    <input class="picker-search" id="in-dec-cat-search" value="${esc(state.decisionCatalogSearch)}" placeholder="Or search OpenRouter click model...">
                    ${filteredDecOr.map((m) => `
                      <button type="button" class="picker-opt${state.composer.decision === m.id ? " active" : ""}" data-pick-decision="${esc(m.id)}">
                        <span>${esc(cleanLabel(m.label || m.id))}</span><span class="picker-hint">OpenRouter</span>
                      </button>
                    `).join("")}
                  ` : ""}
                </div>
                <div class="opt-block">
                  <span class="opt-lbl">Schedule</span>
                  <div class="seg-group" role="radiogroup" aria-label="Schedule">
                    ${[["once", "Once"], ["daily", "Daily 09:00"], ["weekdays", "Weekdays"]].map(([id, lbl]) => `
                      <button type="button" class="seg-btn${state.composer.repeat === id ? " active" : ""}" data-pick-repeat="${id}">${lbl}</button>
                    `).join("")}
                  </div>
                </div>
                <div class="opt-block">
                  <span class="opt-lbl">Network exit</span>
                  <div class="seg-group" role="radiogroup" aria-label="Network exit">
                    ${[["auto", "Auto"], ["home", "Direct IP"], ["proxy", "Proxy"]].map(([id, lbl]) => `
                      <button type="button" class="seg-btn${state.composer.egress === id ? " active" : ""}" data-pick-egress="${id}">${lbl}</button>
                    `).join("")}
                  </div>
                </div>
                <div class="opt-block">
                  <span class="opt-lbl">Allowed sites (optional)</span>
                  <input class="set-input mono" id="comp-sites" value="${esc(state.composer.sites)}" placeholder="example.com, docs.site">
                </div>
                <div class="opt-block">
                  <span class="opt-lbl">Flags</span>
                  <div class="hc-acts">
                    <button type="button" class="skill-chip${state.composer.quiet ? " active" : ""}" data-toggle-quiet-flag>Quiet (no phone alert)</button>
                    <button type="button" class="skill-chip${state.composer.shared ? " active" : ""}" data-toggle-shared-flag>Shared browser</button>
                  </div>
                </div>
              `}
            </div>
          </div>

          ${activeChips.map((c) => `
            <button type="button" class="opt-chip" data-clear-opt="${c.key}" title="Reset ${esc(c.label)}">
              <span>${esc(c.label)}</span>${icon("x", "sm")}
            </button>
          `).join("")}
        </div>
        <button type="submit" class="send-btn" aria-label="Send task">${icon("arrow-up", "sm")}</button>
      </div>
    </form>
  `;
}

function renderComposerDock(targetProfileName) {
  const label = targetProfileName ? `New task for ${pname(targetProfileName)}` : "New task";
  return `
    <div class="composer-wrap">${renderComposerInner(targetProfileName)}</div>
    <div class="mob-fab-wrap">
      <button type="button" class="btn subtle mob-fab-btn" id="btn-open-mob-composer">${icon("plus", "sm")} ${esc(label)}</button>
    </div>
  `;
}

// ---------- SCREEN 1: PURE INBOX (TRIAGE + CALM ZERO STATE) ----------
function renderInboxScreen() {
  const needs = needsTasks();
  const running = runningTasks();
  const activeCount = state.profiles.filter((p) => p.observed === "running").length;
  const asleepCount = state.profiles.length - activeCount;

  return `
    <header class="view-head flat">
      <div class="vh-row">
        <div class="vh-left">
          <div>
            <h1 class="vh-title">Inbox</h1>
            <div class="vh-sub">${needs.length ? `${needs.length} waiting on your action` : running.length ? `${running.length} active right now` : "Nothing waiting on you"}</div>
          </div>
        </div>
      </div>
    </header>

    <div class="feed-scroll">
      <div class="feed-inner">
        ${state.deepTask ? `
          <div class="section-bar">
            <span class="section-title">Linked task #${state.deepTask.id}</span>
            <button type="button" class="btn ghost sm" id="btn-clear-deep">Dismiss</button>
          </div>
          ${renderTaskCard(state.deepTask, true)}
        ` : ""}

        ${!state.loaded ? `<div class="calm-strip"><span>Connecting to host...</span></div>`
          : needs.length
            ? needs.map((t) => renderTaskCard(t, true)).join("")
            : !running.length
              ? `<div class="calm-strip">
                   <div class="calm-strip-left">
                     <span class="live-dot ok"></span>
                     <strong>All clear</strong>
                     <span>${state.profiles.length} agents (${activeCount} active, ${asleepCount} asleep)</span>
                   </div>
                   <button type="button" class="btn ghost sm" id="btn-jump-runs">All runs</button>
                 </div>`
              : ""
        }

        ${running.length ? `
          <div class="section-bar"><span class="section-title">Running and queued</span><span class="section-meta">${running.length} active</span></div>
          ${running.map((t) => renderTaskCard(t, true)).join("")}
        ` : ""}

        ${!needs.length && state.inboxPreview.length ? `
          <div class="section-bar">
            <span class="section-title">Latest finished runs</span>
            <button type="button" class="btn ghost sm" id="btn-jump-runs-2">All ${state.health?.tasks_total ? Number(state.health.tasks_total).toLocaleString("en-US") : ""} runs</button>
          </div>
          ${renderTaskRowList(state.inboxPreview, true)}
        ` : ""}
      </div>
    </div>

    ${renderComposerDock(null)}
  `;
}

// ---------- SCREEN 2: DEDICATED RUNS / HISTORY (SERVER-FILTERED OVER ALL 2,364 TASKS) ----------
function renderRunsScreen() {
  const f = state.runsFilter;
  const agLabel = f.identity ? pname(f.identity) : "All agents";

  return `
    <header class="view-head flat">
      <div class="vh-row">
        <div class="vh-left">
          <div>
            <h1 class="vh-title">Runs</h1>
            <div class="vh-sub">${state.health?.tasks_total ? `${Number(state.health.tasks_total).toLocaleString("en-US")} recorded runs across ${state.profiles.length} agents` : "Search and inspect task history"}</div>
          </div>
        </div>
      </div>
    </header>

    <div class="feed-scroll">
      <div class="feed-inner">
        <div class="runs-toolbar">
          <input type="search" class="set-input runs-search" id="in-runs-search" value="${esc(f.q)}" placeholder="Search runs...">
          <div class="picker" id="picker-runs-agent">
            <button type="button" class="picker-btn" data-picker-toggle="picker-runs-agent" aria-haspopup="listbox" aria-expanded="false">
              ${icon("globe", "sm")}<span>${esc(agLabel)}</span>${icon("chevron-down", "sm")}
            </button>
            <div class="picker-menu down" role="listbox">
              <button type="button" class="picker-opt${f.identity === "" ? " active" : ""}" data-runs-agent=""><span>All agents</span></button>
              ${state.profiles.map((p) => `
                <button type="button" class="picker-opt${f.identity === p.name ? " active" : ""}" data-runs-agent="${esc(p.name)}">
                  <span>${esc(pname(p.name))}</span><span class="picker-hint">${p.tasks || 0}</span>
                </button>
              `).join("")}
            </div>
          </div>
        </div>

        <div class="section-bar">
          <div class="seg-group" role="radiogroup" aria-label="Filter runs by status">
            ${[["all", "All"], ["needs", "Needs you"], ["active", "Running"], ["failed", "Failed"], ["done", "Finished"]].map(([id, lbl]) => `
              <button type="button" class="seg-btn${f.status === id ? " active" : ""}" data-runs-status="${id}">${lbl}</button>
            `).join("")}
          </div>
          <button type="button" class="skill-chip${f.quiet ? " active" : ""}" id="btn-runs-quiet">Include quiet tests</button>
        </div>

        ${state.runsLoading && !state.runs.length
          ? `<div class="calm-strip"><span>Searching runs...</span></div>`
          : renderTaskRowList(state.runs, true)
        }

        ${state.runsHasMore ? `<div><button type="button" class="btn subtle sm" id="btn-runs-more">${state.runsLoading ? "Loading..." : "Load 30 more"}</button></div>` : ""}
      </div>
    </div>
  `;
}

// ---------- SCREEN 3: ALL AGENTS (SORTED BY RECENT ACTIVITY) ----------
function renderRoomScreen() {
  const attentionCount = state.profiles.filter((p) => needsTasks(p.name).length > 0 || isProfileErrored(p.name)).length;
  const items = [...state.profiles]
    .filter((p) => {
      if (state.roomFilter === "needs") return needsTasks(p.name).length > 0 || isProfileErrored(p.name);
      if (state.roomFilter === "running") return p.observed === "running" || p.active_tasks > 0;
      if (state.roomFilter === "sleeping") return p.observed === "sleeping" || p.observed === "stopped";
      return true;
    })
    .sort((a, b) => {
      const aAct = a.observed === "running" ? 0 : 1;
      const bAct = b.observed === "running" ? 0 : 1;
      return aAct - bAct || (b.last_activity || 0) - (a.last_activity || 0) || a.name.localeCompare(b.name);
    });

  return `
    <header class="view-head flat">
      <div class="vh-row">
        <div class="vh-left">
          <button type="button" class="icon-btn vh-back" id="btn-mob-back" aria-label="Back to agents">${icon("chevron-left")}</button>
          <div>
            <h1 class="vh-title">All agents</h1>
            <div class="vh-sub">${state.profiles.length} browser agents, sorted by recent activity</div>
          </div>
        </div>
        <div class="vh-right">
          <div class="seg-group" role="radiogroup" aria-label="Filter agents">
            ${[["all", "All"], ["needs", `Needs you (${attentionCount})`], ["running", "Active"], ["sleeping", "Asleep"]].map(([id, lbl]) => `
              <button type="button" class="seg-btn${state.roomFilter === id ? " active" : ""}" data-room-filter="${id}">${lbl}</button>
            `).join("")}
          </div>
          <button type="button" class="btn pri sm" id="btn-room-new">${icon("plus", "sm")} New agent</button>
        </div>
      </div>
    </header>

    <div class="feed-scroll">
      <div class="feed-inner wide">
        ${items.length ? `
          <div class="room-grid">
            ${items.map((p) => {
              const n = needsTasks(p.name).length;
              const err = isProfileErrored(p.name);
              const pl = PROF_LABELS[p.observed] || PROF_LABELS.stopped;
              const runsN = p.tasks || 0;
              return `
                <button type="button" class="room-card" data-jump-agent="${esc(p.name)}">
                  <div class="rc-top">
                    ${renderOrb(getProfileOrb(p.name), 50, profileMood(p.name), `room-${p.name}`)}
                    ${err
                      ? `<span class="state-chip bad"><span class="live-dot bad"></span>Blocked</span>`
                      : n > 0
                        ? `<span class="state-chip warn"><span class="live-dot warn"></span>${n} waiting</span>`
                        : `<span class="state-chip ${pl.tone}"><span class="live-dot ${pl.tone}"></span>${esc(pl.label)}</span>`
                    }
                  </div>
                  <div>
                    <div class="rc-name">${esc(pname(p.name))}</div>
                    <div class="rc-sub">${esc(p.notes || (p.account_status || []).map((a) => a.site).join(", ") || "Persistent Chromium profile")}</div>
                  </div>
                  <div class="rc-foot">
                    <span>${esc((p.tags && p.tags[0]) || "Other")}</span>
                    <span>${runsN} ${runsN === 1 ? "run" : "runs"}</span>
                  </div>
                </button>
              `;
            }).join("")}
          </div>
        ` : `<div class="calm-empty"><h3>No agents in this filter</h3><p>Switch to All to see every browser profile.</p></div>`}
      </div>
    </div>
  `;
}

// ---------- SCREEN 4: SINGLE AGENT (SERVER-FILTERED ACTIVITY + FLAT SITES + SERVER-SAVED CUSTOMIZE) ----------
function renderAgentScreen(profile) {
  const pl = PROF_LABELS[profile.observed] || PROF_LABELS.stopped;
  const cfg = getProfileOrb(profile.name);
  const needs = needsTasks(profile.name);
  const running = runningTasks(profile.name);
  const activeIds = new Set([...needs, ...running].map((t) => t.id));
  const historyRows = state.agentTasks.filter((t) => !activeIds.has(t.id));
  const topRecent = historyRows.slice(0, 2);
  const olderRows = historyRows.slice(2);
  const accs = profile.account_status || [];
  const lostAccts = accs.filter((a) => a.state === "lost");
  const routines = state.schedules.filter((s) => s.identity === profile.name);

  const isRunning = profile.observed === "running" && profile.desired !== "sleeping";
  const isAsleep = profile.observed === "sleeping" || profile.desired === "sleeping";
  const isStarting = profile.desired === "running" && profile.observed !== "running";
  // Only show Stop when browser is genuinely running or starting (never when already Asleep or Stopped!)
  const canStop = profile.observed === "running" || profile.desired === "running";

  const openScreenBtn = isRunning && profile.vnc_url
    ? `<a class="btn subtle sm" href="${esc(profile.vnc_url)}" target="_blank" rel="noopener">${icon("monitor", "sm")} Open screen</a>`
    : isAsleep
      ? `<a class="btn subtle sm" href="/wake/${encodeURIComponent(profile.name)}" target="_blank" rel="noopener">${icon("monitor", "sm")} Wake screen</a>`
      : isStarting
        ? `<button type="button" class="btn subtle sm" disabled>Starting...</button>`
        : `<button type="button" class="btn subtle sm" id="btn-ag-start">${icon("play", "sm")} Start browser</button>`;

  let bodyHtml = "";
  if (state.agentTab === "activity") {
    bodyHtml = `
      <div class="feed-scroll">
        <div class="feed-inner">
          ${lostAccts.length ? `
            <div class="run-row">
              <div class="run-top">
                <span class="live-dot warn"></span>
                <div class="run-info">
                  <div class="run-goal">Session expired on ${esc(lostAccts.map((a) => a.site).join(", "))}</div>
                  <div class="run-sub">Open a reconnect task to sign back in and keep routines running.</div>
                </div>
                <div class="acct-acts">
                  ${lostAccts.slice(0, 3).map((a) => `
                    <button type="button" class="btn ${a === lostAccts[0] ? "pri" : "subtle"} sm" data-reconnect-site="${esc(a.site)}">${lostAccts.length > 1 ? `Log in: ${esc(a.site)}` : "Log back in"}</button>
                  `).join("")}
                </div>
              </div>
            </div>
          ` : ""}

          ${needs.map((t) => renderTaskCard(t, false)).join("")}
          ${running.map((t) => renderTaskCard(t, false)).join("")}
          ${topRecent.map((t) => renderTaskCard(t, false)).join("")}

          ${state.agentLoading && !historyRows.length ? `<div class="calm-strip"><span>Loading runs for ${esc(pname(profile.name))}...</span></div>` : ""}

          ${!state.agentLoading && !needs.length && !running.length && !historyRows.length ? `
            <div class="calm-empty">
              ${renderOrb(cfg, 56, "idle", `empty-${profile.name}`)}
              <h3>${esc(pname(profile.name))} is ready</h3>
              <p>${profile.tasks && !state.agentShowQuiet ? `All ${profile.tasks} runs on this profile are quiet background runs.` : "Send a task below or open its browser screen to sign in."}</p>
            </div>
          ` : ""}

          <div class="section-bar">
            <span class="section-title">Run history (${profile.tasks || 0} total)</span>
            <button type="button" class="skill-chip${state.agentShowQuiet ? " active" : ""}" id="btn-ag-quiet">Include quiet tests</button>
          </div>

          ${olderRows.length ? renderTaskRowList(olderRows, false) : ""}
          ${state.agentHasMore ? `<div><button type="button" class="btn subtle sm" id="btn-ag-more">${state.agentLoading ? "Loading..." : "Load 30 more"}</button></div>` : ""}
        </div>
      </div>
      ${renderComposerDock(profile.name)}
    `;
  } else if (state.agentTab === "sites") {
    const declared = new Set(profile.accounts || []);
    bodyHtml = `
      <div class="feed-scroll">
        <div class="feed-inner">
          <section class="set-card">
            <div class="set-card-head">
              <div><h2>Linked sites (${accs.length})</h2><p>Toggle login alerts per site or open a reconnect task when a session expires.</p></div>
            </div>
            ${accs.length ? `<div class="flat-list">${accs.map((a) => {
              const stLabel = a.state === "ok" ? "Signed in" : a.state === "lost" ? "Expired" : a.state === "extra" ? "Detected" : "Unchecked";
              const stTone = a.state === "ok" ? "ok" : a.state === "lost" ? "warn" : "mut";
              return `
                <div class="flat-row">
                  <span class="acct-site">${esc(a.site)}</span>
                  <div class="acct-acts">
                    <span class="state-chip ${stTone}">${esc(stLabel)}</span>
                    <button type="button" class="icon-btn${a.watch ? " active" : ""}" data-watch-site="${esc(a.site)}" data-watch-on="${a.watch ? "1" : "0"}" title="${a.watch ? "Watching login" : "Watch this login"}" aria-label="Toggle watch for ${esc(a.site)}">${icon(a.watch ? "bell" : "bell-off", "sm")}</button>
                    <button type="button" class="btn subtle sm" data-reconnect-site="${esc(a.site)}">Log back in</button>
                    ${declared.has(a.site) ? `<button type="button" class="icon-btn" data-rm-site="${esc(a.site)}" title="Remove declared site" aria-label="Remove ${esc(a.site)}">${icon("x", "sm")}</button>` : ""}
                  </div>
                </div>
              `;
            }).join("")}</div>` : `<p class="hc-detail">No accounts detected or declared on this profile yet.</p>`}

            <form class="inline-add-form" id="form-add-site">
              <input class="set-input mono" id="in-add-site" placeholder="Add site domain (e.g. github.com)">
              <button type="submit" class="btn subtle sm">${icon("plus", "sm")} Add site</button>
            </form>
          </section>

          <section class="set-card">
            <div class="set-card-head"><div><h2>Scheduled routines (${routines.length})</h2><p>Recurring tasks fired automatically by the host.</p></div></div>
            ${routines.length ? `<div class="flat-list">${routines.map((r) => `
              <div class="flat-row">
                <div class="flat-row-info">
                  <div class="set-row-lbl">${esc(r.goal)}</div>
                  <div class="hc-detail">${esc(r.when)}${r.engine ? `, ${esc(shortEngineLabel(r.engine))}` : ""}${r.runs ? `, ${r.runs} ${r.runs === 1 ? "run" : "runs"}` : ""}</div>
                </div>
                <div class="acct-acts">
                  <button type="button" class="btn subtle sm" data-run-sched="${r.id}">Run now</button>
                  <button type="button" class="btn subtle sm" data-toggle-sched="${r.id}" data-sched-en="${r.enabled ? "1" : "0"}">${r.enabled ? "Pause" : "Resume"}</button>
                  <button type="button" class="icon-btn" data-del-sched="${r.id}" title="Delete schedule" aria-label="Delete schedule">${icon("trash", "sm")}</button>
                </div>
              </div>
            `).join("")}</div>` : `<p class="hc-detail">No scheduled routines yet. Set Schedule inside composer Options to add one.</p>`}
          </section>

          <section class="set-card">
            <div class="set-card-head"><div><h2>Terminal and CLI access</h2><p>Drive this profile directly from any terminal or coding agent.</p></div></div>
            <div class="cli-row">
              <code>bin/admin task add ${esc(profile.name)} "your task"</code>
              <button type="button" class="btn ghost sm" data-copy-cli="bin/admin task add ${esc(profile.name)} &quot;your task&quot;">${icon("copy", "sm")}</button>
            </div>
            ${profile.workspace ? `
              <div class="cli-row">
                <code>cd ${esc(profile.workspace)}</code>
                <button type="button" class="btn ghost sm" data-copy-cli="cd ${esc(profile.workspace)}">${icon("copy", "sm")}</button>
              </div>
            ` : ""}
          </section>
        </div>
      </div>
    `;
  } else {
    const mode = cfg.mode || "auto";
    const effMode = mode === "auto" ? (cfg.img ? "photo" : "corner") : mode;
    const hideColor = effMode === "photo" && Boolean(cfg.img);
    const allTags = [...new Set(state.profiles.flatMap((p) => p.tags || []))].sort();
    const skillQ = state.skillSearch.trim().toLowerCase();
    const filteredSkills = state.skills.filter((s) => !skillQ || s.name.toLowerCase().includes(skillQ) || (s.description || "").toLowerCase().includes(skillQ));
    const shownSkills = state.showAllSkills || skillQ ? filteredSkills : filteredSkills.slice(0, 12);

    bodyHtml = `
      <div class="feed-scroll">
        <div class="feed-inner">
          <section class="set-card">
            <div class="nc-preview-row">
              <div id="ag-live-orb">${renderOrb(cfg, 62, profileMood(profile.name), `cust-${profile.name}`)}</div>
              <div class="nc-preview-meta">
                <div class="nc-preview-name">${esc(pname(profile.name))}</div>
                <div class="nc-preview-sub">${esc(profile.notes || "Persistent Chromium profile")}</div>
              </div>
            </div>

            <div class="field">
              <div class="section-bar">
                <label>Avatar style (synced across devices)</label>
                <div class="seg-group" role="radiogroup" aria-label="Avatar style">
                  ${[["auto", "Auto"], ["photo", "Photo"], ["corner", "Orb + badge"], ["none", "Orb only"]].map(([m, lbl]) => `
                    <button type="button" class="seg-btn${mode === m ? " active" : ""}" data-ag-mode="${m}">${lbl}</button>
                  `).join("")}
                </div>
              </div>
              <p class="opt-note">${mode === "auto" ? "Auto shows your uploaded logo when present, or an animated browser orb otherwise." : ""}</p>
            </div>

            ${!hideColor ? `
              <div class="field">
                <label>Orb color</label>
                <div class="orb-picker-row">
                  ${ORBS.map((o) => `
                    <button type="button" class="orb-pick${cfg.color === o.id ? " active" : ""}" data-ag-orb="${o.id}" title="${o.label}">
                      ${renderOrb({ color: o.id, mode: "none" }, 30, "idle", `ag-o-${o.id}`)}
                    </button>
                  `).join("")}
                </div>
              </div>
            ` : ""}

            ${effMode === "corner" ? `
              <div class="field">
                <label>Corner logo mark</label>
                <div class="mark-grid">
                  ${FLOCK_MARKS.map((m) => `
                    <button type="button" class="mark-pick${!cfg.text && cfg.mark === m.id ? " active" : ""}" data-ag-mark="${m.id}" title="${esc(m.label)}">
                      <svg viewBox="0 0 24 24" aria-hidden="true">${m.svg}</svg>
                    </button>
                  `).join("")}
                </div>
                <div class="flock-extra-row">
                  <input id="ag-flock-text" maxlength="2" value="${esc(cfg.text || "")}" placeholder="1-2 letters (S, IN)">
                  <label class="btn subtle sm upload-btn">
                    ${icon("upload", "sm")} ${cfg.img ? "Replace photo" : "Upload photo"}
                    <input type="file" id="ag-flock-file" accept="image/*" hidden>
                  </label>
                  ${cfg.img && (cfg.mark || cfg.text) ? `<button type="button" class="btn ghost sm" id="ag-use-photo">Use uploaded photo</button>` : ""}
                </div>
              </div>
            ` : effMode === "photo" ? `
              <div class="flock-extra-row">
                <label class="btn subtle sm upload-btn">
                  ${icon("upload", "sm")} ${cfg.img ? "Replace photo" : "Upload photo"}
                  <input type="file" id="ag-flock-file" accept="image/*" hidden>
                </label>
                ${cfg.img ? `<button type="button" class="btn ghost sm" id="ag-remove-photo">Remove photo</button>` : ""}
              </div>
            ` : ``}
          </section>

          <section class="set-card">
            <div class="set-card-head"><div><h2>Folder tags and identity</h2><p>Group this profile in the sidebar or rename it while stopped.</p></div></div>
            <div class="skill-tags">
              ${(profile.tags || []).map((t) => `<button type="button" class="skill-chip active" data-rm-tag="${esc(t)}">${esc(t)} ${icon("x", "sm")}</button>`).join("")}
              ${allTags.filter((t) => !(profile.tags || []).includes(t)).map((t) => `<button type="button" class="skill-chip" data-add-tag="${esc(t)}">+ ${esc(t)}</button>`).join("")}
            </div>
            <form class="inline-add-form" id="form-add-tag">
              <input class="set-input" id="in-add-tag" placeholder="New tag (e.g. Agency, Research)">
              <button type="submit" class="btn subtle sm">Add tag</button>
            </form>
            <form class="inline-add-form" id="form-rename-prof">
              <input class="set-input mono" id="in-rename-prof" value="${esc(profile.name)}" placeholder="New profile name">
              <button type="submit" class="btn subtle sm">Rename</button>
            </form>
          </section>

          <section class="set-card">
            <div class="section-bar">
              <div><h2 style="font-size:15px;font-weight:500">Agent skills (${(profile.skills || []).length} of ${state.skills.length})</h2></div>
              ${filteredSkills.length > 12 && !skillQ ? `<button type="button" class="btn ghost sm" id="ag-toggle-skills">${state.showAllSkills ? "Show fewer" : `Show all ${filteredSkills.length}`}</button>` : ""}
            </div>
            <input class="set-input" id="in-skill-filter" value="${esc(state.skillSearch)}" placeholder="Filter skills">
            <div class="skill-tags">
              ${shownSkills.map((sk) => `
                <button type="button" class="skill-chip${(profile.skills || []).includes(sk.name) ? " active" : ""}" data-ag-skill="${esc(sk.name)}" title="${esc(sk.description || "")}">${esc(sk.name)}</button>
              `).join("")}
            </div>
          </section>

          <div class="section-bar">
            <button type="button" class="btn subtle sm" id="ag-export">${icon("download", "sm")} Export profile archive</button>
            <button type="button" class="btn danger sm" id="ag-delete">${icon("trash", "sm")} Delete agent</button>
          </div>
        </div>
      </div>
    `;
  }

  return `
    <header class="view-head">
      <div class="vh-row">
        <div class="vh-left">
          <button type="button" class="icon-btn vh-back" id="btn-mob-back" aria-label="Back to agents">${icon("chevron-left")}</button>
          ${renderOrb(cfg, 38, profileMood(profile.name), `head-${profile.name}`)}
          <div style="min-width:0">
            <h1 class="vh-title">${esc(pname(profile.name))}</h1>
            <div class="vh-sub">${esc(pl.label)}${profile.notes ? `, ${esc(profile.notes)}` : ""}</div>
          </div>
        </div>
        <div class="vh-right">
          ${openScreenBtn}
          ${canStop ? `<button type="button" class="btn ghost sm" id="btn-ag-stop">${icon("square", "sm")} Stop</button>` : ""}
        </div>
      </div>

      <div class="tab-strip" role="tablist" aria-label="Agent sections">
        <button type="button" class="tab-btn${state.agentTab === "activity" ? " active" : ""}" role="tab" data-agent-tab="activity">Activity</button>
        <button type="button" class="tab-btn${state.agentTab === "sites" ? " active" : ""}" role="tab" data-agent-tab="sites">Sites and routines</button>
        <button type="button" class="tab-btn${state.agentTab === "customize" ? " active" : ""}" role="tab" data-agent-tab="customize">Customize</button>
      </div>
    </header>
    ${bodyHtml}
  `;
}

// ---------- SCREEN 5: SETTINGS (EDITABLE CONFIG.TOML + CLICK MODEL + FLAT .ENV + CLEAN HOST) ----------
function settingPreValue(it) {
  const own = it.set && it.from === ".env";
  return !it.secret && own && it.hint && !it.hint.includes("…") ? it.hint : "";
}

function settingStateChip(it, pending) {
  if (pending.includes(it.key)) return `<span class="state-chip warn">Saving...</span>`;
  if (!it.set) return `<span class="state-chip mut">Empty</span>`;
  const from = it.from && it.from !== ".env" ? ` (${it.from})` : "";
  if (it.secret) {
    const suffix = /^…/.test(it.hint || "") ? ` ${it.hint}` : "";
    return `<span class="state-chip ok">Set${esc(suffix)}${esc(from)}</span>`;
  }
  if (from) return `<span class="state-chip ok">Set${esc(from)}</span>`;
  return "";
}

function renderSettingControl(item) {
  const pre = settingPreValue(item);
  const curVal = item.key in state.settingsDirty ? state.settingsDirty[item.key] : pre;
  const locked = item.from === "instance.env";
  const isErase = state.settingsErase.has(item.key);
  const canClear = item.set && item.from === ".env";

  let ctrl = "";
  if (item.choices && item.choices.length <= 3) {
    ctrl = `
      <div class="seg-group" role="radiogroup" aria-label="${esc(item.label)}">
        ${item.choices.map(([val, lbl]) => `
          <button type="button" class="seg-btn${curVal === val ? " active" : ""}" data-set-seg="${esc(item.key)}" data-val="${esc(val)}" ${locked ? "disabled" : ""}>${esc(lbl)}</button>
        `).join("")}
      </div>
    `;
  } else if (item.choices && item.choices.length > 3) {
    const pid = `picker-${item.key}`;
    const curLbl = (item.choices.find(([v]) => v === curVal) || item.choices[0])[1];
    ctrl = `
      <div class="picker" id="${pid}">
        <button type="button" class="picker-btn" data-picker-toggle="${pid}" aria-haspopup="listbox" aria-expanded="false" ${locked ? "disabled" : ""}>
          <span>${esc(curLbl)}</span>${icon("chevron-down", "sm")}
        </button>
        <div class="picker-menu down" role="listbox">
          ${item.choices.map(([val, lbl]) => `
            <button type="button" class="picker-opt${curVal === val ? " active" : ""}" role="option" data-set-pick="${esc(item.key)}" data-val="${esc(val)}">
              <span>${esc(lbl)}</span>${curVal === val ? icon("check", "sm") : ""}
            </button>
          `).join("")}
        </div>
      </div>
    `;
  } else {
    const ph = locked
      ? "Set in instance.env"
      : item.secret
        ? (item.set ? "Leave empty to keep current key" : "Paste secret value")
        : "Empty";
    const listId = item.suggest?.length ? `sg-${item.key}` : "";
    ctrl = `
      <input type="text" class="set-input mono${item.secret ? " secret" : ""}"
        autocomplete="off" data-1p-ignore data-lpignore="true" spellcheck="false"
        ${listId ? `list="${listId}"` : ""}
        placeholder="${esc(ph)}"
        value="${esc(item.secret ? (state.settingsDirty[item.key] || "") : (curVal ?? ""))}"
        data-set-key="${esc(item.key)}" data-orig="${esc(pre)}" data-secret="${item.secret ? "1" : ""}"
        ${locked ? "disabled" : ""}>
      ${listId ? `<datalist id="${listId}">${item.suggest.slice(0, 120).map(([v, l]) => `<option value="${esc(v)}">${esc(l)}</option>`).join("")}</datalist>` : ""}
    `;
  }

  return `${ctrl}${canClear ? `<button type="button" class="btn ghost sm" data-set-erase="${esc(item.key)}">${isErase ? "Undo" : "Clear"}</button>` : ""}`;
}

function renderSettingsScreen() {
  const sd = state.settingsData;
  const cfg = state.configData || { use: {}, engines: {}, pending: false };
  const h = state.health;
  const dirtyCount = Object.keys(state.settingsDirty).length + state.settingsErase.size;

  const body = state.settingsTab === "host" ? (() => {
    const age = h?.reconciler_beat ? Math.max(0, Math.round((h.now || Date.now() / 1000) - h.reconciler_beat)) : null;
    const doc = h?.doctor?.value || null;
    const docItems = doc?.items || [];
    const notifPerm = ("Notification" in window) ? Notification.permission : "unsupported";
    return `
      <div class="feed-scroll">
        <div class="feed-inner">
          <section class="set-card">
            <div class="set-card-head">
              <div><h2>Host status</h2><p>Live telemetry reported by the background host worker.</p></div>
              <span class="state-chip ${age !== null && age <= 20 ? "ok" : "bad"}">${age !== null && age <= 20 ? "Active" : "Silent"}</span>
            </div>
            <div class="out-kv">
              <div class="out-k">Host worker</div><div class="out-v">${age !== null ? `Heartbeat ${age}s ago` : "Unknown"}</div>
              <div class="out-k">Open browsers</div><div class="out-v">${h ? `${h.workers_running} running (${h.workers_copies} task copies)` : "..."}</div>
              <div class="out-k">Public IP</div>
              <div class="out-v">
                ${h?.public_ip
                  ? (state.revealIp ? `<span>${esc(h.public_ip)}</span><button type="button" class="btn ghost sm" id="btn-toggle-ip">Hide</button>` : `<span>Hidden</span><button type="button" class="btn subtle sm" id="btn-toggle-ip">Reveal IP</button>`)
                  : "Not reported"}
              </div>
              <div class="out-k">Total history</div><div class="out-v">${h ? Number(h.tasks_total).toLocaleString("en-US") : "..."} runs</div>
              <div class="out-k">Pending updates</div><div class="out-v">${h?.pending?.count || 0}</div>
            </div>
          </section>

          <section class="set-card">
            <div class="set-card-head">
              <div>
                <h2>System checks (doctor)</h2>
                <p>${doc ? `${doc.checks} checks run, ${doc.fail} failed, ${doc.warn} warnings` : "Waiting for doctor report"}</p>
              </div>
              <span class="state-chip ${!doc ? "mut" : doc.fail > 0 ? "bad" : doc.warn > 0 ? "warn" : "ok"}">${!doc ? "Pending" : doc.fail > 0 ? `${doc.fail} failed` : doc.warn > 0 ? `${doc.warn} warn` : "All ok"}</span>
            </div>
            ${docItems.length ? `<div class="flat-list">${docItems.map((it) => `
              <div class="flat-row">
                <div class="flat-row-info">
                  <div class="set-row-lbl">${esc(it.what)}</div>
                  ${it.hint ? `<div class="hc-detail">${esc(it.hint)}</div>` : ""}
                </div>
                <span class="state-chip ${it.level === "FAIL" ? "bad" : "warn"}">${esc(it.level)}</span>
              </div>
            `).join("")}</div>` : `<p class="hc-detail">No warnings or failures reported.</p>`}
            <div class="cli-row">
              <code>bin/admin doctor</code>
              <button type="button" class="btn ghost sm" data-copy-cli="bin/admin doctor">${icon("copy", "sm")}</button>
            </div>
          </section>

          <section class="set-card">
            <div class="set-card-head"><div><h2>Docs and desktop alerts</h2><p>Architecture reference and local browser push notifications.</p></div></div>
            <div class="hc-acts">
              <a class="btn subtle sm" href="/docs" target="_blank" rel="noopener">${icon("book", "sm")} Open visual docs</a>
              ${notifPerm === "default" ? `<button type="button" class="btn subtle sm" id="btn-enable-notif">${icon("bell", "sm")} Enable browser alerts</button>` : `<span class="state-chip ${notifPerm === "granted" ? "ok" : "mut"}">Browser alerts: ${esc(notifPerm)}</span>`}
            </div>
          </section>
        </div>
      </div>
    `;
  })() : (() => {
    const groups = sd?.groups || [];
    const items = sd?.items || [];
    const pending = sd?.pending || [];
    const q = state.settingsSearch.trim().toLowerCase();
    const coreIds = new Set(["ai", "phone", "links", "launch", "local", "orch"]);
    const visibleGroups = groups.filter((g) => {
      const gItems = items.filter((i) => i.group === g.key && (!q || i.label.toLowerCase().includes(q) || i.key.toLowerCase().includes(q) || (i.help || "").toLowerCase().includes(q)));
      if (!gItems.length) return false;
      return Boolean(q) || state.showAllSettingsGroups || coreIds.has(g.key);
    });
    const optionalCount = groups.filter((g) => !coreIds.has(g.key)).reduce((acc, g) => acc + items.filter((i) => i.group === g.key).length, 0);

    const clickUse = cfg.use?.click || "";
    const runUse = cfg.use?.run || (state.engines.find((e) => e.default)?.key || "");
    const customEngines = Object.entries(cfg.engines || {});
    const openaiCustomNames = customEngines.filter(([, e]) => e.type === "openai").map(([n]) => n);
    const displayedEngines = state.showAllEngines
      ? state.engines.filter((e) => !e.full)
      : state.engines.filter((e) => !e.full).sort((a, b) => (b.default ? 1 : 0) - (a.default ? 1 : 0)).slice(0, 3);

    const hasAi = items.some((i) => ["OPENROUTER_API_KEY", "LOCAL_MODEL_URL", "TYPESAFE_API_KEY"].includes(i.key) && i.set);
    const hasAlert = items.some((i) => ["TELEGRAM_BOT_TOKEN", "NTFY_URL"].includes(i.key) && i.set);
    const hasProxy = items.some((i) => i.key === "PROXY_HOST" && i.set);

    return `
      <div class="feed-scroll">
        <div class="feed-inner padded-bottom">
          <section class="set-card">
            <div class="set-card-head">
              <div>
                <h2>AI engines and click decision model</h2>
                <p>Choose which model clicks inside pages and which engine runs tasks by default. Saved to config.toml.</p>
              </div>
              <button type="button" class="btn subtle sm" id="btn-toggle-add-eng">${icon("plus", "sm")} Add engine</button>
            </div>

            <div class="status-strip">
              <span class="status-strip-item"><span class="live-dot ${hasAi ? "ok" : "warn"}"></span>AI provider: ${hasAi ? "ready" : "not set"}</span>
              <span class="status-strip-item"><span class="live-dot ${state.decisionDefault && state.decisionDefault !== "not configured" ? "ok" : "warn"}"></span>Click picker: ${esc(cleanLabel(state.decisionDefault || "not set"))}</span>
              <span class="status-strip-item"><span class="live-dot ${hasAlert ? "ok" : "mut"}"></span>Phone alerts: ${hasAlert ? "on" : "off"}</span>
              <span class="status-strip-item"><span class="live-dot ${hasProxy ? "ok" : "mut"}"></span>Proxy: ${hasProxy ? "configured" : "direct IP"}</span>
              ${cfg.pending ? `<span class="state-chip warn">Applying config...</span>` : ""}
            </div>

            <!-- Editable Click Decision Model ([use] click) -->
            <div class="set-row">
              <div class="set-row-info">
                <div class="set-row-lbl">Default click decision model <span class="set-key-code">[use] click</span></div>
                <div class="set-row-help">Pick TypeSafe Jev, any OpenRouter model (openrouter/provider/model), or a local OpenAI-compatible engine below.</div>
              </div>
              <div class="set-row-ctrl">
                <input type="text" class="set-input mono" id="in-click-model" list="click-model-list" value="${esc(clickUse)}" placeholder="jev or openrouter/google/gemini-2.5-flash">
                <datalist id="click-model-list">
                  <option value="jev">Jev (TypeSafe)</option>
                  ${openaiCustomNames.map((n) => `<option value="${esc(n)}">${esc(n)} (custom OpenAI engine)</option>`).join("")}
                  ${state.orModels.slice(0, 150).map((m) => `<option value="${esc(m.id)}">${esc(cleanLabel(m.label || m.id))}</option>`).join("")}
                </datalist>
                <button type="button" class="btn subtle sm" id="btn-save-click-model">Apply</button>
              </div>
            </div>

            ${state.showAddEngine ? `
              <form class="add-eng-form" id="form-add-engine">
                <div class="section-bar">
                  <span class="opt-lbl">Add custom engine to config.toml</span>
                  <div class="seg-group" role="radiogroup" aria-label="Engine type">
                    <button type="button" class="seg-btn${state.newEngineKind === "openai" ? " active" : ""}" data-new-eng-kind="openai">OpenAI-compatible API</button>
                    <button type="button" class="seg-btn${state.newEngineKind === "command" ? " active" : ""}" data-new-eng-kind="command">CLI command</button>
                  </div>
                </div>
                <div class="add-eng-grid">
                  <input class="set-input mono" id="ne-name" placeholder="id (e.g. ollama-vl or codex)" required>
                  ${state.newEngineKind === "openai"
                    ? `<input class="set-input mono" id="ne-model" placeholder="Model ID (e.g. qwen3-vl:8b)" required>
                       <input class="set-input mono" id="ne-url" placeholder="Base URL (http://127.0.0.1:11434/v1)" required>
                       <input class="set-input mono" id="ne-env" placeholder="API key env var (optional)">`
                    : `<input class="set-input mono" id="ne-cmd" placeholder="Command (e.g. codex exec {prompt})" required>`
                  }
                </div>
                ${state.newEngineKind === "command" ? `
                  <label class="unguarded-check">
                    <input type="checkbox" id="ne-unguarded">
                    <span>Allow under "Run with" without browser-agents tool guards (only enable for commands with their own sandbox).</span>
                  </label>
                ` : ""}
                <div class="hc-acts" style="justify-content:flex-end">
                  <button type="button" class="btn ghost sm" id="btn-cancel-add-eng">Cancel</button>
                  <button type="submit" class="btn pri sm">Save engine</button>
                </div>
              </form>
            ` : ""}

            <div class="flat-list">
              ${displayedEngines.map((e) => {
                const isDef = runUse ? e.key === runUse : Boolean(e.default);
                return `
                  <div class="flat-row">
                    <div class="flat-row-info">
                      <div class="set-row-lbl">${esc(cleanLabel(e.label))} <span class="state-chip mut">${esc(e.harness)}</span></div>
                      <div class="eng-meta">${esc(e.key)}</div>
                    </div>
                    <div class="acct-acts">
                      ${isDef ? `<span class="state-chip ok">Default</span>` : `<button type="button" class="btn subtle sm" data-set-run-default="${esc(e.key)}">Set default</button>`}
                    </div>
                  </div>
                `;
              }).join("")}
              ${customEngines.map(([name, tbl]) => `
                <div class="flat-row">
                  <div class="flat-row-info">
                    <div class="set-row-lbl">${esc(name)} <span class="state-chip mut">${esc(tbl.type)}</span></div>
                    <div class="eng-meta">${esc(tbl.type === "openai" ? `${tbl.base_url} (${tbl.model})` : (tbl.command || []).join(" "))}</div>
                  </div>
                  <div class="acct-acts">
                    ${tbl.type === "openai" ? `<button type="button" class="btn ghost sm" data-use-click-eng="${esc(name)}">Use for clicks</button>` : ""}
                    ${tbl.removable !== false ? `<button type="button" class="btn ghost sm" data-rm-custom-eng="${esc(name)}">Remove</button>` : ""}
                  </div>
                </div>
              `).join("")}
            </div>

            ${state.engines.filter((e) => !e.full).length > 3 ? `
              <div><button type="button" class="btn ghost sm" id="btn-toggle-engines">${state.showAllEngines ? "Show fewer engines" : `Show all ${state.engines.filter((e) => !e.full).length} engines`}</button></div>
            ` : ""}
          </section>

          ${state.cooldowns.length ? `
            <section class="set-card">
              <div class="set-card-head"><div><h2>Active site cooldowns (${state.cooldowns.length})</h2><p>Sites paused after a refusal on this machine IP.</p></div></div>
              <div class="flat-list">
                ${state.cooldowns.map((c) => `
                  <div class="flat-row">
                    <div class="flat-row-info">
                      <div class="acct-site">${esc(c.domain)}</div>
                      <div class="hc-detail">${esc(c.reason || "Paused")}</div>
                    </div>
                    <button type="button" class="btn subtle sm" data-clear-cool="${esc(c.domain)}">Lift pause</button>
                  </div>
                `).join("")}
              </div>
            </section>
          ` : ""}

          <div class="section-bar">
            <input class="set-input" id="in-set-filter" value="${esc(state.settingsSearch)}" placeholder="Filter ${items.length} .env settings">
            <span class="section-meta">${pending.length ? `Applying ${pending.length} change...` : sd?.applied?.error ? `Error: ${sd.applied.error}` : sd?.applied?.at ? `Applied ${ago(sd.applied.at)}` : ".env synced"}</span>
          </div>

          ${visibleGroups.map((g) => {
            const gItems = items.filter((i) => i.group === g.key && (!q || i.label.toLowerCase().includes(q) || i.key.toLowerCase().includes(q) || (i.help || "").toLowerCase().includes(q)));
            return `
              <section class="set-card">
                <div class="set-card-head">
                  <div>
                    <h2>${esc(g.label)}</h2>
                    ${g.help ? `<p>${esc(g.help)}</p>` : ""}
                  </div>
                  ${g.cta ? `<a class="btn subtle sm" href="${esc(g.cta.url)}" target="_blank" rel="noopener sponsored">${icon("external", "sm")} Provider</a>` : ""}
                </div>
                ${gItems.map((item) => {
                  const isDirty = item.key in state.settingsDirty || state.settingsErase.has(item.key);
                  const isErase = state.settingsErase.has(item.key);
                  return `
                    <div class="set-row${isDirty ? " dirty" : ""}${isErase ? " erase" : ""}" data-srow="${esc(item.key)}">
                      <div class="set-row-info">
                        <div class="set-row-lbl">${esc(item.label)} ${settingStateChip(item, pending)}</div>
                        <div class="set-row-help">${esc(item.help)} <span class="set-key-code">${esc(item.key)}</span></div>
                      </div>
                      <div class="set-row-ctrl">${renderSettingControl(item)}</div>
                    </div>
                  `;
                }).join("")}
              </section>
            `;
          }).join("")}

          ${!q && optionalCount > 0 ? `
            <button type="button" class="adv-toggle" id="btn-toggle-opt-groups" aria-expanded="${state.showAllSettingsGroups}">
              <span>${state.showAllSettingsGroups ? "Hide optional modules" : `Show optional modules: Proxy, Stealth, Account creation (${optionalCount} keys)`}</span>
              ${icon(state.showAllSettingsGroups ? "chevron-down" : "chevron-right", "sm")}
            </button>
          ` : ""}

          <div class="sticky-save${dirtyCount > 0 ? " show" : ""}" id="sticky-save">
            <span id="sticky-save-txt">${dirtyCount} unsaved change${dirtyCount > 1 ? "s" : ""} for .env</span>
            <div class="hc-acts">
              <button type="button" class="btn ghost sm" id="btn-discard-set">Discard</button>
              <button type="button" class="btn pri sm" id="btn-save-set">Save to .env</button>
            </div>
          </div>
        </div>
      </div>
    `;
  })();

  return `
    <header class="view-head">
      <div class="vh-row">
        <div class="vh-left"><div><h1 class="vh-title">Settings</h1><div class="vh-sub">AI engines, click decision model, .env keys, and host status</div></div></div>
        <div class="vh-right">
          <button type="button" class="icon-btn" id="btn-theme-set" title="Switch light or dark theme" aria-label="Switch theme">${icon(state.theme === "dark" ? "sun" : "moon", "sm")}</button>
        </div>
      </div>
      <div class="tab-strip" role="tablist" aria-label="Settings sections">
        <button type="button" class="tab-btn${state.settingsTab === "general" ? " active" : ""}" role="tab" data-settings-tab="general">General</button>
        <button type="button" class="tab-btn${state.settingsTab === "host" ? " active" : ""}" role="tab" data-settings-tab="host">Host and CLI</button>
      </div>
    </header>
    ${body}
  `;
}

// ---------- SCREEN 6: DAY-1 ONBOARDING (AUTO WHEN 0 PROFILES) ----------
function renderDay1Screen() {
  return `
    <div class="day1-wrap">
      <div class="day1-card">
        <div class="day1-orbs">
          ${renderOrb({ color: "tangerine", mode: "corner", mark: "billing" }, 48, "needs", "d1-a")}
          ${renderOrb({ color: "cobalt", mode: "corner", mark: "social" }, 48, "working", "d1-b")}
          ${renderOrb({ color: "mint", mode: "corner", mark: "code" }, 48, "idle", "d1-c")}
        </div>
        <div>
          <h1>Persistent browsers for any AI agent</h1>
          <p>Give each workflow its own logged-in browser. Sign in once; drive it from this app or from any CLI harness (Codex, Claude Code, OpenCode, Ollama, or your own script).</p>
        </div>
        <div class="day1-steps">
          <div class="day1-step"><span class="day1-num">1</span><span>Create a browser agent and name the sites it uses.</span></div>
          <div class="day1-step"><span class="day1-num">2</span><span>Sign in once. Cookies stay saved inside that isolated profile.</span></div>
          <div class="day1-step"><span class="day1-num">3</span><span>Pick your AI engine and click decision model in Settings, then step in whenever 2FA, captcha, or final send waits on you.</span></div>
        </div>
        <div class="day1-acts">
          <button type="button" class="btn pri" id="btn-day1-create">Create your first agent</button>
          <button type="button" class="btn subtle" id="btn-day1-settings">Open Settings</button>
        </div>
      </div>
    </div>
  `;
}

// ---------- NEW AGENT MODAL ----------
function renderNewCompModal() {
  const nc = state.newComp;
  const effMode = nc.mode === "auto" ? (nc.img ? "photo" : "corner") : nc.mode;
  const hideColor = effMode === "photo" && Boolean(nc.img);
  $("#nc-live-orb").innerHTML = renderOrb(nc, 54, "working", "nc-preview");
  $("#nc-preview-name").textContent = ($("#nc-name").value || "work").trim();
  $$("#nc-badge-mode [data-nc-mode]").forEach((b) => b.classList.toggle("active", b.dataset.ncMode === nc.mode));
  $("#nc-color-field").hidden = hideColor;

  $("#nc-orb-grid").innerHTML = ORBS.map((o) => `
    <button type="button" class="orb-pick${nc.color === o.id ? " active" : ""}" data-nc-orb="${o.id}" title="${o.label}">
      ${renderOrb({ color: o.id, mode: "none" }, 30, "idle", `nc-o-${o.id}`)}
    </button>
  `).join("");

  const markGrid = $("#nc-mark-grid");
  const extraRow = $("#nc-extra-row");
  const flockInput = $("#nc-flock");
  const uploadTxt = $("#nc-upload-txt");
  const clearBtn = $("#nc-clear-img");
  const hint = $("#nc-badge-hint");

  if (effMode === "corner") {
    markGrid.hidden = false;
    extraRow.hidden = false;
    flockInput.hidden = false;
    uploadTxt.textContent = nc.img ? "Replace photo" : "Upload photo";
    clearBtn.hidden = !(nc.img || nc.text || nc.mark);
    hint.hidden = true;
    markGrid.innerHTML = FLOCK_MARKS.map((m) => `
      <button type="button" class="mark-pick${!nc.img && !nc.text && nc.mark === m.id ? " active" : ""}" data-nc-mark="${m.id}" title="${esc(m.label)}">
        <svg viewBox="0 0 24 24" aria-hidden="true">${m.svg}</svg>
      </button>
    `).join("");
  } else if (effMode === "photo") {
    markGrid.hidden = true;
    extraRow.hidden = false;
    flockInput.hidden = true;
    uploadTxt.textContent = nc.img ? "Replace photo" : "Upload photo";
    clearBtn.hidden = !nc.img;
    hint.hidden = false;
    hint.textContent = nc.img ? "Photo ready (saved to backend when created)." : "Upload any square PNG, JPG, WebP, or SVG.";
  } else {
    markGrid.hidden = true;
    extraRow.hidden = true;
    hint.hidden = false;
    hint.textContent = "Clean animated orb with no corner badge.";
  }

  const allTags = [...new Set(state.profiles.flatMap((p) => p.tags || []))].sort();
  $("#folder-list").innerHTML = allTags.map((t) => `<option value="${esc(t)}">`).join("");

  $$("#nc-orb-grid [data-nc-orb]").forEach((b) => b.addEventListener("click", () => { nc.color = b.dataset.ncOrb; renderNewCompModal(); }));
  $$("#nc-mark-grid [data-nc-mark]").forEach((b) => {
    b.addEventListener("click", () => {
      nc.mark = b.dataset.ncMark; nc.text = ""; nc.img = "";
      if (nc.mode === "none" || nc.mode === "photo") nc.mode = "corner";
      $("#nc-flock").value = "";
      renderNewCompModal();
    });
  });
}

function openNewCompModal() {
  state.newComp = { color: "tangerine", mode: "auto", mark: "globe", text: "", img: "" };
  $("#nc-name").value = ""; $("#nc-sites").value = ""; $("#nc-notes").value = ""; $("#nc-flock").value = ""; $("#nc-folder").value = "";
  $("#nc-appear-details").open = false;
  renderNewCompModal();
  showModalClean($("#modal-new-comp"));
  $("#nc-name").focus();
}

// ---------- MOBILE COMPOSER SHEET ----------
function openMobileComposer(targetProfileName) {
  $("#mc-title").textContent = targetProfileName ? `New task for ${pname(targetProfileName)}` : "New task";
  const body = $("#mc-body");
  body.innerHTML = renderComposerInner(targetProfileName);
  bindComposerEvents(body, targetProfileName, true);
  showModalClean($("#modal-composer"));
  $("#comp-input", body)?.focus();
}

// ---------- ASKS POLLING ----------
async function pollAsk(aid) {
  for (let i = 0; i < 60; i++) {
    if (!state.activeAsk || state.activeAsk.id !== aid) return;
    try {
      const a = await getJson(`/api/asks/${aid}`);
      if (!state.activeAsk || state.activeAsk.id !== aid) return;
      state.activeAsk = { ...state.activeAsk, ...a };
      render();
      if ($("#modal-composer").open) {
        const target = state.screen === "agent" ? state.selectedAgent : null;
        $("#mc-body").innerHTML = renderComposerInner(target);
        bindComposerEvents($("#mc-body"), target, true);
      }
      if (a.status === "prete" || a.status === "erreur" || a.status === "creee" || a.status === "annulee") return;
    } catch { return; }
    await new Promise((r) => setTimeout(r, 900));
  }
}

// ---------- PICKERS & COMPOSER BINDING ----------
function closeAllPickers() {
  $$(".picker.open").forEach((el) => {
    el.classList.remove("open");
    el.querySelector(".picker-btn")?.setAttribute("aria-expanded", "false");
  });
  if (state.pendingRender && !isUserEditingStage()) {
    state.pendingRender = false;
    render();
  }
}

function bindComposerEvents(root, targetProfileName, inModal = false) {
  const redraw = (reopenId = null) => {
    if (inModal) {
      root.innerHTML = renderComposerInner(targetProfileName);
      bindComposerEvents(root, targetProfileName, true);
    } else {
      render();
    }
    if (reopenId) {
      const p = $(`#${reopenId}`, inModal ? root : $("#stage"));
      p?.classList.add("open");
      p?.querySelector(".picker-btn")?.setAttribute("aria-expanded", "true");
    }
  };

  root.querySelectorAll("[data-picker-toggle]").forEach((b) => {
    b.addEventListener("click", (ev) => {
      ev.stopPropagation();
      const wrap = $(`#${b.dataset.pickerToggle}`, root);
      const wasOpen = wrap?.classList.contains("open");
      closeAllPickers();
      if (wrap && !wasOpen) { wrap.classList.add("open"); b.setAttribute("aria-expanded", "true"); }
    });
  });
  root.querySelectorAll("[data-keep-open]").forEach((el) => el.addEventListener("click", (ev) => ev.stopPropagation()));
  root.querySelectorAll("[data-pick-target]").forEach((b) => b.addEventListener("click", () => {
    if (state.composer.target !== b.dataset.pickTarget) state.composer.sites = "";
    state.composer.target = b.dataset.pickTarget;
    closeAllPickers();
    redraw();
  }));
  root.querySelectorAll("[data-pick-engine]").forEach((b) => {
    b.addEventListener("click", () => {
      state.composer.engine = b.dataset.pickEngine;
      localStorage.setItem("ba_live_engine", state.composer.engine);
      state.engineCatalogSearch = "";
      closeAllPickers();
      redraw();
    });
  });
  const engSearch = $("#in-eng-cat-search", root);
  engSearch?.addEventListener("input", () => {
    state.engineCatalogSearch = engSearch.value;
    const pos = engSearch.selectionStart;
    redraw("picker-engine");
    const next = $("#in-eng-cat-search", inModal ? root : $("#stage"));
    if (next) { next.focus(); next.setSelectionRange(pos, pos); }
  });
  const decSearch = $("#in-dec-cat-search", root);
  decSearch?.addEventListener("input", () => {
    state.decisionCatalogSearch = decSearch.value;
    const pos = decSearch.selectionStart;
    redraw("picker-options");
    const next = $("#in-dec-cat-search", inModal ? root : $("#stage"));
    if (next) { next.focus(); next.setSelectionRange(pos, pos); }
  });
  root.querySelectorAll("[data-pick-decision]").forEach((b) => b.addEventListener("click", () => {
    state.composer.decision = b.dataset.pickDecision;
    state.decisionCatalogSearch = "";
    redraw("picker-options");
  }));
  root.querySelectorAll("[data-pick-repeat]").forEach((b) => b.addEventListener("click", () => { state.composer.repeat = b.dataset.pickRepeat; redraw("picker-options"); }));
  root.querySelectorAll("[data-pick-egress]").forEach((b) => b.addEventListener("click", () => { state.composer.egress = b.dataset.pickEgress; redraw("picker-options"); }));
  $("#comp-sites", root)?.addEventListener("input", (e) => { state.composer.sites = e.target.value; });
  $("[data-toggle-quiet-flag]", root)?.addEventListener("click", () => { state.composer.quiet = !state.composer.quiet; redraw("picker-options"); });
  $("[data-toggle-shared-flag]", root)?.addEventListener("click", () => { state.composer.shared = !state.composer.shared; redraw("picker-options"); });
  root.querySelectorAll("[data-clear-opt]").forEach((b) => {
    b.addEventListener("click", () => {
      const k = b.dataset.clearOpt;
      if (k === "repeat") state.composer.repeat = "once";
      if (k === "egress") state.composer.egress = "auto";
      if (k === "decision") state.composer.decision = "";
      if (k === "sites") state.composer.sites = "";
      if (k === "quiet") state.composer.quiet = false;
      if (k === "shared") state.composer.shared = false;
      redraw();
    });
  });

  $("#btn-ask-close", root)?.addEventListener("click", () => { state.activeAsk = null; redraw(); });
  $("#btn-ask-cancel", root)?.addEventListener("click", async () => {
    const aid = state.activeAsk?.id;
    state.activeAsk = null;
    redraw();
    if (aid) apiCall("POST", `/api/asks/${aid}/cancel`).catch(() => {});
  });
  $("#btn-ask-confirm", root)?.addEventListener("click", async () => {
    const aid = state.activeAsk?.id;
    if (!aid) return;
    try {
      const res = await apiCall("POST", `/api/asks/${aid}/create`);
      state.activeAsk = null;
      if (inModal) $("#modal-composer").close();
      await Promise.all([refreshInboxData(), refreshSchedules()]);
      render();
      toast(res?.message || "Created from plan");
    } catch (err) { toast(err.message); }
  });

  const compForm = $("#composer-form", root);
  const compIn = $("#comp-input", root);
  compIn?.addEventListener("input", () => {
    state.composer.text = compIn.value;
    compIn.style.height = "auto";
    compIn.style.height = `${Math.min(120, compIn.scrollHeight)}px`;
  });
  compIn?.addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); compForm?.requestSubmit(); } });
  compForm?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const goal = state.composer.text.trim();
    if (!goal) return;
    const isAuto = !targetProfileName && state.composer.target === "auto";
    try {
      if (isAuto) {
        const res = await apiCall("POST", "/api/asks", {
          text: goal,
          identity: "",
          launch: state.composer.engine,
          quiet: state.composer.quiet,
        });
        state.composer.text = "";
        state.activeAsk = { id: res.id, status: "demandee", text: goal, plan: null };
        redraw();
        pollAsk(res.id);
        return;
      }
      const identity = targetProfileName || state.composer.target;
      const body = {
        created_by:"backoffice",
        identity,
        goal,
        sites: state.composer.sites.split(/[,\s]+/).filter(Boolean),
        shared: state.composer.shared,
        launch: state.composer.engine,
        quiet: state.composer.quiet,
        egress: state.composer.egress,
        decision: state.composer.decision,
      };
      if (state.composer.repeat !== "once") {
        body.cron = state.composer.repeat === "daily" ? "0 9 * * *" : "0 9 * * 1-5";
        const r = await apiCall("POST", "/api/schedules", body);
        state.composer.text = "";
        state.composer.repeat = "once";
        if (inModal) $("#modal-composer").close();
        await refreshSchedules();
        render();
        toast(`Schedule #${r.id} created`);
      } else {
        const r = await apiCall("POST", "/api/tasks", body);
        state.composer.text = "";
        if (inModal) $("#modal-composer").close();
        await refreshInboxData();
        if (state.screen === "agent" && state.selectedAgent) await refreshAgentTasks(state.selectedAgent, false);
        render();
        toast(`Task #${r.id} added to ${pname(identity)}`);
      }
    } catch (err) {
      toast(err.message);
    }
  });
}

// ---------- STAGE EVENTS ----------
let runsDebounce = null;

function bindStageEvents() {
  const stage = $("#stage");
  const curProfile = state.screen === "agent" ? state.profiles.find((p) => p.name === state.selectedAgent) : null;

  $("#btn-mob-back", stage)?.addEventListener("click", () => { state.mobShowSidebar = true; updateSidebarChrome(); });
  $("#btn-room-new", stage)?.addEventListener("click", openNewCompModal);
  $("#btn-day1-create", stage)?.addEventListener("click", openNewCompModal);
  $("#btn-day1-settings", stage)?.addEventListener("click", () => navigateTo("settings"));
  $("#btn-jump-runs", stage)?.addEventListener("click", () => navigateTo("runs"));
  $("#btn-jump-runs-2", stage)?.addEventListener("click", () => navigateTo("runs"));
  $("#btn-clear-deep", stage)?.addEventListener("click", () => { state.deepTask = null; syncHash(); render(); });
  $("#btn-theme-set", stage)?.addEventListener("click", () => { state.theme = state.theme === "dark" ? "light" : "dark"; applyTheme(); });
  $("#btn-open-mob-composer", stage)?.addEventListener("click", () => openMobileComposer(curProfile ? curProfile.name : null));

  stage.querySelectorAll("[data-jump-agent]").forEach((b) => b.addEventListener("click", () => openAgent(b.dataset.jumpAgent, "activity")));
  stage.querySelectorAll("[data-agent-tab]").forEach((b) => b.addEventListener("click", () => openAgent(state.selectedAgent, b.dataset.agentTab)));
  stage.querySelectorAll("[data-settings-tab]").forEach((b) => b.addEventListener("click", () => { state.settingsTab = b.dataset.settingsTab; render(); }));

  // Runs screen events
  const runsSearch = $("#in-runs-search", stage);
  runsSearch?.addEventListener("input", () => {
    state.runsFilter.q = runsSearch.value;
    clearTimeout(runsDebounce);
    runsDebounce = setTimeout(async () => {
      const pos = runsSearch.selectionStart;
      await refreshRuns(false);
      render();
      const next = $("#in-runs-search", $("#stage"));
      if (next) { next.focus(); next.setSelectionRange(pos, pos); }
    }, 220);
  });
  stage.querySelectorAll("[data-runs-status]").forEach((b) => b.addEventListener("click", async () => {
    state.runsFilter.status = b.dataset.runsStatus;
    await refreshRuns(false); render();
  }));
  stage.querySelectorAll("[data-runs-agent]").forEach((b) => b.addEventListener("click", async () => {
    state.runsFilter.identity = b.dataset.runsAgent;
    closeAllPickers();
    await refreshRuns(false); render();
  }));
  $("#btn-runs-quiet", stage)?.addEventListener("click", async () => {
    state.runsFilter.quiet = !state.runsFilter.quiet;
    await refreshRuns(false); render();
  });
  $("#btn-runs-more", stage)?.addEventListener("click", async () => {
    await refreshRuns(true); render();
  });

  // Task details toggle
  stage.querySelectorAll("[data-toggle-trace]").forEach((b) => {
    b.addEventListener("click", () => {
      const id = Number(b.dataset.toggleTrace);
      if (state.expandedTasks.has(id)) {
        state.expandedTasks.delete(id);
        render();
      } else {
        state.expandedTasks.add(id);
        const t = findTaskById(id);
        render();
        if (t) ensureTaskDetails(t);
      }
    });
  });

  // Task actions
  const reloadCurrentTasks = async () => {
    const jobs = [refreshInboxData()];
    if (state.screen === "runs") jobs.push(refreshRuns(false));
    if (state.screen === "agent" && state.selectedAgent) jobs.push(refreshAgentTasks(state.selectedAgent, false));
    await Promise.all(jobs);
    render();
  };

  stage.querySelectorAll("[data-task-act]").forEach((b) => {
    b.addEventListener("click", async () => {
      const id = Number(b.dataset.id), act = b.dataset.taskAct;
      b.disabled = true;
      try {
        const res = await apiCall("POST", `/api/tasks/${id}/${act}`);
        toast(res?.message || `Task #${id} updated`);
        await reloadCurrentTasks();
      } catch (err) { b.disabled = false; toast(err.message); }
    });
  });
  stage.querySelectorAll("[data-task-launch]").forEach((b) => {
    b.addEventListener("click", async () => {
      const id = Number(b.dataset.taskLaunch);
      try { await apiCall("POST", `/api/tasks/${id}/launch`, { engine: state.composer.engine }); toast(`Launch requested for #${id}`); await reloadCurrentTasks(); }
      catch (err) { toast(err.message); }
    });
  });
  stage.querySelectorAll("[data-task-stop]").forEach((b) => {
    b.addEventListener("click", async () => {
      const id = Number(b.dataset.taskStop);
      try { await apiCall("POST", `/api/tasks/${id}/stop`); toast(`Stop requested for #${id}`); await reloadCurrentTasks(); }
      catch (err) { toast(err.message); }
    });
  });
  stage.querySelectorAll("[data-task-delete]").forEach((b) => {
    b.addEventListener("click", () => {
      const id = Number(b.dataset.taskDelete);
      confirmAction(`Delete task #${id}`, "Deletes this task and its saved files.", async () => {
        try {
          await apiCall("DELETE", `/api/tasks/${id}`);
          state.expandedTasks.delete(id);
          if (state.deepTask?.id === id) state.deepTask = null;
          toast(`Delete requested for #${id}`);
          await reloadCurrentTasks();
        } catch (err) { toast(err.message); }
      }, "Delete");
    });
  });
  stage.querySelectorAll("[data-export-csv]").forEach((b) => {
    b.addEventListener("click", () => {
      const id = Number(b.dataset.exportCsv);
      const t = findTaskById(id);
      const det = t && state.taskDetails.get(taskDetailKey(t));
      if (det?.output) exportCsv(id, det.output);
    });
  });
  stage.querySelectorAll("[data-follow-task]").forEach((f) => {
    f.addEventListener("submit", async (e) => {
      e.preventDefault();
      const id = Number(f.dataset.followTask);
      const ta = $("textarea", f);
      const text = ta.value.trim();
      if (!text) return;
      const endpoint = f.dataset.isWaiting ? "sendback" : "followup";
      try {
        const res = await apiCall("POST", `/api/tasks/${id}/${endpoint}`, { text, engine: state.composer.engine });
        ta.value = "";
        toast(res?.message || `Instruction sent to #${id}`);
        await reloadCurrentTasks();
      } catch (err) { toast(err.message); }
    });
  });

  // Agent screen events
  if (curProfile) {
    const pName = curProfile.name;
    const saveAppearance = async (patch) => {
      const cur = getProfileOrb(pName);
      const payload = {
        color: patch.color !== undefined ? patch.color : cur.color,
        mode: patch.mode !== undefined ? patch.mode : cur.mode,
        mark: patch.mark !== undefined ? patch.mark : cur.mark,
        text: patch.text !== undefined ? patch.text : cur.text,
      };
      try {
        const res = await apiCall("PUT", `/api/profiles/${encodeURIComponent(pName)}/appearance`, payload);
        curProfile.appearance = res.appearance || payload;
        render();
      } catch (err) { toast(err.message); }
    };

    $("#btn-ag-quiet", stage)?.addEventListener("click", async () => {
      state.agentShowQuiet = !state.agentShowQuiet;
      await refreshAgentTasks(pName, false); render();
    });
    $("#btn-ag-more", stage)?.addEventListener("click", async () => {
      await refreshAgentTasks(pName, true); render();
    });
    $("#btn-ag-start", stage)?.addEventListener("click", async () => {
      try { await apiCall("POST", `/api/profiles/${encodeURIComponent(pName)}/start`); toast(`Starting ${pname(pName)}`); await refreshProfiles(); render(); }
      catch (err) { toast(err.message); }
    });
    $("#btn-ag-stop", stage)?.addEventListener("click", async () => {
      try { await apiCall("POST", `/api/profiles/${encodeURIComponent(pName)}/stop`); toast(`Stopping ${pname(pName)}`); await refreshProfiles(); render(); }
      catch (err) { toast(err.message); }
    });

    stage.querySelectorAll("[data-watch-site]").forEach((b) => {
      b.addEventListener("click", async () => {
        const site = b.dataset.watchSite, nextOn = b.dataset.watchOn !== "1";
        try { await apiCall("PUT", `/api/profiles/${encodeURIComponent(pName)}/watch`, { site, on: nextOn }); toast(nextOn ? `Watching ${site}` : `Muted ${site}`); await refreshProfiles(); render(); }
        catch (err) { toast(err.message); }
      });
    });
    stage.querySelectorAll("[data-reconnect-site]").forEach((b) => {
      b.addEventListener("click", async () => {
        const site = b.dataset.reconnectSite;
        try {
          const r = await apiCall("POST", `/api/profiles/${encodeURIComponent(pName)}/reconnect`, { site });
          toast(r.existing ? `Reconnect task #${r.id} already open` : `Reconnect task #${r.id} opened for ${r.site}`);
          await refreshInboxData(); await openAgent(pName, "activity");
        } catch (err) { toast(err.message); }
      });
    });
    stage.querySelectorAll("[data-rm-site]").forEach((b) => {
      b.addEventListener("click", async () => {
        const next = (curProfile.accounts || []).filter((s) => s !== b.dataset.rmSite);
        try { await apiCall("PUT", `/api/profiles/${encodeURIComponent(pName)}/accounts`, { accounts: next }); toast(`Removed ${b.dataset.rmSite}`); await refreshProfiles(); render(); }
        catch (err) { toast(err.message); }
      });
    });
    $("#form-add-site", stage)?.addEventListener("submit", async (e) => {
      e.preventDefault();
      const val = $("#in-add-site", stage).value.trim();
      if (!val) return;
      const next = [...new Set([...(curProfile.accounts || []), val])];
      try { await apiCall("PUT", `/api/profiles/${encodeURIComponent(pName)}/accounts`, { accounts: next }); toast(`Added ${val}`); await refreshProfiles(); render(); }
      catch (err) { toast(err.message); }
    });

    stage.querySelectorAll("[data-run-sched]").forEach((b) => {
      b.addEventListener("click", async () => {
        try { await apiCall("POST", `/api/schedules/${b.dataset.runSched}/run`); toast("Schedule triggered"); await refreshSchedules(); render(); }
        catch (err) { toast(err.message); }
      });
    });
    stage.querySelectorAll("[data-toggle-sched]").forEach((b) => {
      b.addEventListener("click", async () => {
        const nextEn = b.dataset.schedEn !== "1";
        try { await apiCall("PATCH", `/api/schedules/${b.dataset.toggleSched}`, { enabled: nextEn }); toast(nextEn ? "Routine resumed" : "Routine paused"); await refreshSchedules(); render(); }
        catch (err) { toast(err.message); }
      });
    });
    stage.querySelectorAll("[data-del-sched]").forEach((b) => {
      b.addEventListener("click", () => {
        const sid = b.dataset.delSched;
        confirmAction(`Delete schedule #${sid}`, "Existing tasks stay in history.", async () => {
          try { await apiCall("DELETE", `/api/schedules/${sid}`); toast("Schedule deleted"); await refreshSchedules(); render(); }
          catch (err) { toast(err.message); }
        }, "Delete");
      });
    });

    stage.querySelectorAll("[data-ag-orb]").forEach((b) => b.addEventListener("click", () => saveAppearance({ color: b.dataset.agOrb })));
    stage.querySelectorAll("[data-ag-mode]").forEach((b) => b.addEventListener("click", () => saveAppearance({ mode: b.dataset.agMode })));
    stage.querySelectorAll("[data-ag-mark]").forEach((b) => b.addEventListener("click", () => saveAppearance({ mark: b.dataset.agMark, text: "", mode: "corner" })));
    $("#ag-use-photo", stage)?.addEventListener("click", () => saveAppearance({ mark: "", text: "", mode: "corner" }));
    let txtTimer = null;
    const txtIn = $("#ag-flock-text", stage);
    txtIn?.addEventListener("input", () => {
      const val = txtIn.value.trim().toUpperCase();
      clearTimeout(txtTimer);
      txtTimer = setTimeout(() => saveAppearance({ text: val, mark: val ? "" : getProfileOrb(pName).mark, mode: "corner" }), 350);
    });
    const fileIn = $("#ag-flock-file", stage);
    fileIn?.addEventListener("change", async () => {
      const f = fileIn.files?.[0];
      if (!f) return;
      try {
        const dataUrl = await resizeAvatarFile(f);
        await apiCall("PUT", `/api/profiles/${encodeURIComponent(pName)}/avatar`, { data: dataUrl });
        await refreshProfiles(); render(); toast("Photo saved");
      } catch (err) { toast(err.message); }
    });
    $("#ag-remove-photo", stage)?.addEventListener("click", async () => {
      try { await apiCall("PUT", `/api/profiles/${encodeURIComponent(pName)}/avatar`, { data: null }); await refreshProfiles(); render(); toast("Photo removed"); }
      catch (err) { toast(err.message); }
    });

    stage.querySelectorAll("[data-rm-tag]").forEach((b) => {
      b.addEventListener("click", async () => {
        const next = (curProfile.tags || []).filter((t) => t !== b.dataset.rmTag);
        try { await apiCall("PUT", `/api/profiles/${encodeURIComponent(pName)}/tags`, { tags: next }); await refreshProfiles(); render(); }
        catch (err) { toast(err.message); }
      });
    });
    stage.querySelectorAll("[data-add-tag]").forEach((b) => {
      b.addEventListener("click", async () => {
        const next = [...new Set([...(curProfile.tags || []), b.dataset.addTag])];
        try { await apiCall("PUT", `/api/profiles/${encodeURIComponent(pName)}/tags`, { tags: next }); await refreshProfiles(); render(); }
        catch (err) { toast(err.message); }
      });
    });
    $("#form-add-tag", stage)?.addEventListener("submit", async (e) => {
      e.preventDefault();
      const val = $("#in-add-tag", stage).value.trim();
      if (!val) return;
      const next = [...new Set([...(curProfile.tags || []), val])];
      try { await apiCall("PUT", `/api/profiles/${encodeURIComponent(pName)}/tags`, { tags: next }); await refreshProfiles(); render(); toast(`Added tag ${val}`); }
      catch (err) { toast(err.message); }
    });
    $("#form-rename-prof", stage)?.addEventListener("submit", async (e) => {
      e.preventDefault();
      const to = $("#in-rename-prof", stage).value.trim().toLowerCase();
      if (!to || to === pName) return;
      try { await apiCall("POST", `/api/profiles/${encodeURIComponent(pName)}/rename`, { to }); toast(`Rename to ${to} queued`); await refreshProfiles(); render(); }
      catch (err) { toast(err.message); }
    });

    const skIn = $("#in-skill-filter", stage);
    skIn?.addEventListener("input", () => {
      state.skillSearch = skIn.value;
      const pos = skIn.selectionStart;
      render();
      const next = $("#in-skill-filter", $("#stage"));
      if (next) { next.focus(); next.setSelectionRange(pos, pos); }
    });
    $("#ag-toggle-skills", stage)?.addEventListener("click", () => { state.showAllSkills = !state.showAllSkills; render(); });
    stage.querySelectorAll("[data-ag-skill]").forEach((b) => {
      b.addEventListener("click", async () => {
        const sk = b.dataset.agSkill;
        const cur = curProfile.skills || [];
        const next = cur.includes(sk) ? cur.filter((x) => x !== sk) : [...cur, sk];
        try { await apiCall("PUT", `/api/profiles/${encodeURIComponent(pName)}/skills`, { skills: next }); await refreshProfiles(); render(); }
        catch (err) { toast(err.message); }
      });
    });

    $("#ag-export", stage)?.addEventListener("click", async () => {
      try {
        const { token } = await apiCall("POST", `/api/profiles/${encodeURIComponent(pName)}/export`);
        toast("Building profile archive...");
        for (let i = 0; i < 120; i++) {
          await new Promise((r) => setTimeout(r, 1200));
          const st = await getJson(`/api/exports/${encodeURIComponent(token)}`);
          if (st.status === "ready") { location.href = `/api/exports/${encodeURIComponent(token)}/file`; toast("Archive ready"); return; }
          if (st.status === "error") throw new Error(st.message || "Export failed");
        }
        throw new Error("Export timed out");
      } catch (err) { toast(err.message); }
    });
    $("#ag-delete", stage)?.addEventListener("click", () => {
      confirmAction(`Delete ${pname(pName)}`, "Deletes this browser profile and all its saved logins.", async () => {
        try {
          await apiCall("DELETE", `/api/profiles/${encodeURIComponent(pName)}?purge=true`);
          state.screen = "inbox"; state.selectedAgent = null;
          await refreshProfiles(); render();
          toast(`Delete requested for ${pname(pName)}`);
        } catch (err) { toast(err.message); }
      }, "Delete");
    });
  }

  stage.querySelectorAll("[data-copy-cli]").forEach((b) => {
    b.addEventListener("click", () => { navigator.clipboard?.writeText(b.dataset.copyCli).catch(() => {}); toast("Copied to clipboard"); });
  });

  // Bind desktop composer inside stage
  const compWrap = $(".composer-wrap", stage);
  if (compWrap) {
    bindComposerEvents(compWrap, curProfile ? curProfile.name : null, false);
  } else {
    // Still bind non-composer pickers (Runs agent filter, Settings choice pickers)
    stage.querySelectorAll("[data-picker-toggle]").forEach((b) => {
      b.addEventListener("click", (ev) => {
        ev.stopPropagation();
        const wrap = $(`#${b.dataset.pickerToggle}`, stage);
        const wasOpen = wrap?.classList.contains("open");
        closeAllPickers();
        if (wrap && !wasOpen) { wrap.classList.add("open"); b.setAttribute("aria-expanded", "true"); }
      });
    });
  }

  stage.querySelectorAll("[data-room-filter]").forEach((b) => b.addEventListener("click", () => { state.roomFilter = b.dataset.roomFilter; render(); }));

  // Settings: config.toml live editing (click model, default engine, custom engines)
  $("#btn-toggle-ip", stage)?.addEventListener("click", () => { state.revealIp = !state.revealIp; render(); });
  $("#btn-toggle-engines", stage)?.addEventListener("click", () => { state.showAllEngines = !state.showAllEngines; render(); });
  $("#btn-toggle-add-eng", stage)?.addEventListener("click", () => { state.showAddEngine = !state.showAddEngine; render(); });
  $("#btn-cancel-add-eng", stage)?.addEventListener("click", () => { state.showAddEngine = false; render(); });
  stage.querySelectorAll("[data-new-eng-kind]").forEach((b) => b.addEventListener("click", () => { state.newEngineKind = b.dataset.newEngKind; render(); }));

  const refreshConfigFallback = () => {
    setTimeout(() => Promise.all([refreshConfig(), refreshEngines()]).then(() => { if (!isUserEditingStage()) render(); }).catch(() => {}), 3500);
  };
  $("#btn-save-click-model", stage)?.addEventListener("click", async () => {
    const val = $("#in-click-model", stage).value.trim();
    try {
      await apiCall("PUT", "/api/config", { use: { click: val || null } });
      toast("Click decision model queued for config.toml");
      refreshConfigFallback();
    } catch (err) { toast(err.message); }
  });
  stage.querySelectorAll("[data-use-click-eng]").forEach((b) => {
    b.addEventListener("click", async () => {
      try {
        await apiCall("PUT", "/api/config", { use: { click: b.dataset.useClickEng } });
        toast(`Click model set to ${b.dataset.useClickEng}`);
        refreshConfigFallback();
      } catch (err) { toast(err.message); }
    });
  });
  stage.querySelectorAll("[data-set-run-default]").forEach((b) => {
    b.addEventListener("click", async () => {
      try {
        await apiCall("PUT", "/api/config", { use: { run: b.dataset.setRunDefault } });
        toast(`Default engine set to ${b.dataset.setRunDefault}`);
        refreshConfigFallback();
      } catch (err) { toast(err.message); }
    });
  });
  stage.querySelectorAll("[data-rm-custom-eng]").forEach((b) => {
    b.addEventListener("click", () => {
      const name = b.dataset.rmCustomEng;
      confirmAction(`Remove engine "${name}"?`, "Removes this custom entry from config.toml.", async () => {
        try {
          await apiCall("PUT", "/api/config", { remove_engine: name });
          toast(`Removed ${name} from config.toml`);
          refreshConfigFallback();
        } catch (err) { toast(err.message); }
      }, "Remove");
    });
  });
  $("#form-add-engine", stage)?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const name = $("#ne-name", stage).value.trim().toLowerCase();
    const payload = state.newEngineKind === "openai"
      ? {
          name,
          type: "openai",
          model: $("#ne-model", stage).value.trim(),
          base_url: $("#ne-url", stage).value.trim(),
          api_key_env: $("#ne-env", stage)?.value.trim() || "",
        }
      : {
          name,
          type: "command",
          command: $("#ne-cmd", stage).value.trim(),
          unguarded: Boolean($("#ne-unguarded", stage)?.checked),
        };
    try {
      await apiCall("PUT", "/api/config", { add_engine: payload });
      state.showAddEngine = false;
      toast(`Added ${name} to config.toml`);
      refreshConfigFallback();
    } catch (err) { toast(err.message); }
  });

  // Settings: .env editing
  const setFilter = $("#in-set-filter", stage);
  setFilter?.addEventListener("input", () => {
    state.settingsSearch = setFilter.value;
    const pos = setFilter.selectionStart;
    render();
    const next = $("#in-set-filter", $("#stage"));
    if (next) { next.focus(); next.setSelectionRange(pos, pos); }
  });
  $("#btn-toggle-opt-groups", stage)?.addEventListener("click", () => { state.showAllSettingsGroups = !state.showAllSettingsGroups; render(); });
  $("#btn-enable-notif", stage)?.addEventListener("click", async () => {
    if (!("Notification" in window)) return;
    const perm = await Notification.requestPermission();
    render();
    toast(perm === "granted" ? "Browser alerts enabled" : `Notification permission: ${perm}`);
  });
  stage.querySelectorAll("[data-clear-cool]").forEach((b) => {
    b.addEventListener("click", async () => {
      try { await apiCall("DELETE", `/api/cooldowns/${encodeURIComponent(b.dataset.clearCool)}`); await refreshHealth(); render(); toast(`Pause lifted for ${b.dataset.clearCool}`); }
      catch (err) { toast(err.message); }
    });
  });

  const syncStickySave = () => {
    const cnt = Object.keys(state.settingsDirty).length + state.settingsErase.size;
    const bar = $("#sticky-save", stage);
    if (bar) {
      bar.classList.toggle("show", cnt > 0);
      $("#sticky-save-txt", bar).textContent = `${cnt} unsaved change${cnt > 1 ? "s" : ""} for .env`;
    }
  };
  stage.querySelectorAll("[data-set-key]").forEach((inp) => {
    inp.addEventListener("input", () => {
      const k = inp.dataset.setKey, isSec = inp.dataset.secret === "1", orig = inp.dataset.orig || "";
      state.settingsErase.delete(k);
      if ((isSec && inp.value.trim() === "") || (!isSec && inp.value.trim() === orig)) delete state.settingsDirty[k];
      else state.settingsDirty[k] = inp.value.trim();
      const row = inp.closest(".set-row");
      row?.classList.remove("erase");
      row?.classList.toggle("dirty", k in state.settingsDirty);
      syncStickySave();
    });
  });
  stage.querySelectorAll("[data-set-seg]").forEach((b) => {
    b.addEventListener("click", () => {
      const k = b.dataset.setSeg, v = b.dataset.val;
      const item = (state.settingsData?.items || []).find((i) => i.key === k);
      state.settingsErase.delete(k);
      if (item && v === settingPreValue(item)) delete state.settingsDirty[k];
      else state.settingsDirty[k] = v;
      render();
    });
  });
  stage.querySelectorAll("[data-set-pick]").forEach((b) => {
    b.addEventListener("click", () => {
      const k = b.dataset.setPick, v = b.dataset.val;
      const item = (state.settingsData?.items || []).find((i) => i.key === k);
      state.settingsErase.delete(k);
      if (item && v === settingPreValue(item)) delete state.settingsDirty[k];
      else state.settingsDirty[k] = v;
      closeAllPickers();
      render();
    });
  });
  stage.querySelectorAll("[data-set-erase]").forEach((b) => {
    b.addEventListener("click", () => {
      const k = b.dataset.setErase;
      if (state.settingsErase.has(k)) state.settingsErase.delete(k);
      else { state.settingsErase.add(k); delete state.settingsDirty[k]; }
      render();
    });
  });
  $("#btn-discard-set", stage)?.addEventListener("click", () => {
    state.settingsDirty = {}; state.settingsErase.clear(); render(); toast("Changes discarded");
  });
  $("#btn-save-set", stage)?.addEventListener("click", async () => {
    const payload = {};
    for (const [k, v] of Object.entries(state.settingsDirty)) payload[k] = v === "" ? null : v;
    for (const k of state.settingsErase) payload[k] = null;
    const keys = Object.keys(payload);
    if (!keys.length) return;
    const doSave = async () => {
      try {
        await apiCall("PUT", "/api/settings", { values: payload });
        state.settingsDirty = {};
        state.settingsErase.clear();
        await refreshSettings();
        render();
        toast("Saved: host applies to .env within seconds");
      } catch (err) { toast(err.message); }
    };
    const erased = keys.filter((k) => payload[k] === null);
    if (erased.length) confirmAction("Clear settings from .env?", `Will clear: ${erased.join(", ")}`, doSave, "Clear and save");
    else await doSave();
  });
}

function render() {
  updateSidebarChrome();
  const stage = $("#stage");
  if (state.screen === "inbox") stage.innerHTML = renderInboxScreen();
  else if (state.screen === "runs") stage.innerHTML = renderRunsScreen();
  else if (state.screen === "room") stage.innerHTML = renderRoomScreen();
  else if (state.screen === "agent") {
    const p = state.profiles.find((x) => x.name === state.selectedAgent) || state.profiles[0];
    stage.innerHTML = p ? renderAgentScreen(p) : renderInboxScreen();
  } else if (state.screen === "settings") stage.innerHTML = renderSettingsScreen();
  else stage.innerHTML = renderDay1Screen();
  bindStageEvents();
}

function init() {
  const inHub = window.self !== window.top || new URLSearchParams(location.search).has("hub");
  if (inHub) {
    document.documentElement.classList.add("in-hub");
    document.body.classList.add("in-hub");
  }
  if (window.top !== window && HUB_ORIGIN) {
    window.addEventListener("message", (e) => {
      if (e.origin !== HUB_ORIGIN || !e.data || e.data.hub !== "theme") return;
      state.theme = (e.data.theme === "light" || e.data.theme === "dark")
        ? e.data.theme
        : (matchMedia("(prefers-color-scheme: light)").matches ? "light" : "dark");
      applyTheme(false);
    });
    parent.postMessage({ hub: "ready" }, HUB_ORIGIN);
  } else {
    window.addEventListener("message", (e) => {
      if (e.data && e.data.hub === "theme" && (e.data.theme === "light" || e.data.theme === "dark")) {
        state.theme = e.data.theme;
        applyTheme(false);
      }
    });
  }

  $("#brand-orb").innerHTML = renderOrb({ color: "tangerine", mode: "none" }, 26, "idle", "brand-mark");
  applyTheme();

  $$("[data-nav]").forEach((b) => b.addEventListener("click", () => navigateTo(b.dataset.nav)));
  $("#btn-new-agent").addEventListener("click", openNewCompModal);
  $("#btn-mob-grid").addEventListener("click", () => navigateTo("room"));
  $("#sb-search-input").addEventListener("input", (e) => {
    state.search = e.target.value;
    renderSidebarAgents();
  });

  $$("#mob-bar [data-mob]").forEach((b) => {
    b.addEventListener("click", () => {
      const m = b.dataset.mob;
      if (m === "agents") { state.mobShowSidebar = true; updateSidebarChrome(); return; }
      navigateTo(m);
    });
  });

  const flipTheme = () => { state.theme = state.theme === "dark" ? "light" : "dark"; applyTheme(); };
  $("#btn-theme").addEventListener("click", flipTheme);
  $("#btn-theme-mob").addEventListener("click", flipTheme);

  $$("[data-close-dialog]").forEach((b) => b.addEventListener("click", () => b.closest("dialog")?.close()));
  $$("dialog").forEach((d) => d.addEventListener("click", (e) => { if (e.target === d) d.close(); }));

  // New Agent modal live inputs
  $("#nc-name").addEventListener("input", () => { $("#nc-preview-name").textContent = ($("#nc-name").value || "work").trim(); });
  $$("#nc-badge-mode [data-nc-mode]").forEach((b) => b.addEventListener("click", () => { state.newComp.mode = b.dataset.ncMode; renderNewCompModal(); }));
  $("#nc-flock").addEventListener("input", () => {
    state.newComp.text = $("#nc-flock").value.trim().toUpperCase();
    if (state.newComp.text) { state.newComp.mark = ""; state.newComp.img = ""; if (state.newComp.mode !== "corner") state.newComp.mode = "corner"; }
    $("#nc-live-orb").innerHTML = renderOrb(state.newComp, 54, "working", "nc-preview");
  });
  $("#nc-upload").addEventListener("change", async (e) => {
    const f = e.target.files?.[0];
    if (!f) return;
    try {
      state.newComp.img = await resizeAvatarFile(f);
      state.newComp.mark = ""; state.newComp.text = "";
      if (state.newComp.mode === "none") state.newComp.mode = "auto";
      $("#nc-flock").value = "";
      renderNewCompModal();
    } catch (err) { toast(err.message); }
  });
  $("#nc-clear-img").addEventListener("click", () => {
    state.newComp.img = ""; state.newComp.text = ""; state.newComp.mark = "";
    $("#nc-flock").value = "";
    renderNewCompModal();
  });
  $("#form-new-comp").addEventListener("submit", async (e) => {
    e.preventDefault();
    const raw = $("#nc-name").value.trim().toLowerCase().replace(/[^a-z0-9_-]/g, "-").replace(/^-+|-+$/g, "");
    if (!raw || !/^[a-z0-9][a-z0-9_-]{0,31}$/.test(raw)) {
      toast("Use letters or digits for the agent name (e.g. work, research)");
      $("#nc-name").focus();
      return;
    }
    if (state.profiles.some((p) => p.name === raw)) {
      toast(`Agent "${raw}" already exists`);
      $("#nc-name").focus();
      return;
    }
    const sites = $("#nc-sites").value.split(/[,\s]+/).map((s) => s.trim()).filter(Boolean);
    const notes = $("#nc-notes").value.trim();
    const folder = $("#nc-folder").value.trim();
    const btn = $("#nc-submit");
    btn.disabled = true;
    try {
      await apiCall("POST", "/api/profiles", { name: raw, notes });
      if (sites.length) await apiCall("PUT", `/api/profiles/${encodeURIComponent(raw)}/accounts`, { accounts: sites });
      if (folder) await apiCall("PUT", `/api/profiles/${encodeURIComponent(raw)}/tags`, { tags: [folder] });
      if (state.newComp.img) await apiCall("PUT", `/api/profiles/${encodeURIComponent(raw)}/avatar`, { data: state.newComp.img });
      await apiCall("PUT", `/api/profiles/${encodeURIComponent(raw)}/appearance`, {
        color: state.newComp.color, mode: state.newComp.mode, mark: state.newComp.mark, text: state.newComp.text,
      });
      $("#modal-new-comp").close();
      await refreshProfiles();
      await openAgent(raw, "activity");
      toast(`Created ${raw}`);
    } catch (err) {
      toast(err.message);
    } finally {
      btn.disabled = false;
    }
  });

  document.addEventListener("click", closeAllPickers);
  document.addEventListener("focusout", () => {
    setTimeout(() => {
      if (state.pendingRender && !isUserEditingStage()) {
        state.pendingRender = false;
        render();
      }
    }, 80);
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") closeAllPickers();
    if (document.activeElement?.matches("input, textarea") || $("dialog[open]")) return;
    if (e.key === "1") navigateTo("inbox");
    if (e.key === "2") navigateTo("runs");
    if (e.key === "3") navigateTo("room");
    if (e.key === "4") navigateTo("settings");
    if (e.key === "/") { e.preventDefault(); $("#sb-search-input")?.focus(); }
  });

  window.addEventListener("hashchange", async () => {
    await applyInitialHash();
    render();
  });

  render();
  loadInitial();
  connectStream();
}

init();
