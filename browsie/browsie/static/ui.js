// Canonical status & provenance contracts (synced with db.py and provenance.py)
export const ACTIVE=["en_cours","login","captcha","2fa","a_valider","a_verifier","bloque"];
export const NEEDS_HUMAN=["login","captcha","2fa","a_valider","bloque"];
const TASK={en_attente:"Waiting",en_cours:"Running",login:"Login needed",captcha:"Captcha","2fa":"2FA code",a_valider:"Ready to send",a_verifier:"Result to check",bloque:"Site blocked",termine:"Done",echec:"Failed",annulee:"Cancelled"};
const ORDER=["login","captcha","2fa","a_valider","bloque","a_verifier","en_cours","en_attente","termine","echec","annulee"];
const TASK_GROUPS={"@active":["en_cours","login","captcha","2fa","a_valider","a_verifier","bloque"]};
const KIND={decision:"Decision",run:"Autopilot",read:"Page read",jev:"Click step",status:"Status",launch:"Run with",note:"Note"};
const BY_FAMILY={backoffice:"Back-office",telegram:"Telegram",schedule:"Schedule",unit:"Timer or service",routine:"Routine",run:"Launched run",session:"Claude session",api:"API client",watch:"Login watch",terminal:"Terminal",mcp:"Connected AI"};
const APP_TITLE=((document.querySelector('meta[name="app-title"]')||{}).content||"Browsie").trim();
const HUB_ORIGIN=((document.querySelector('meta[name="hub-origin"]')||{}).content||"").trim();

// Single calibrated Lucide SVG icon set (1.6px stroke, inherited currentColor)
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
  "clip": '<path d="m21.44 11.05-9.19 9.19a6 6 0 0 1-8.49-8.49l8.57-8.57A4 4 0 1 1 18 8.84l-8.59 8.57a2 2 0 0 1-2.83-2.83l8.49-8.48"/>',
  "file": '<path d="M15 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7Z"/><path d="M14 2v4a2 2 0 0 0 2 2h4"/>',
  "trash": '<path d="M3 6h18"/><path d="M19 6v14c0 1-1 2-2 2H7c-1 0-2-1-2-2V6"/><path d="M8 6V4c0-1 1-2 2-2h4c1 0 2 1 2 2v2"/>',
  "monitor": '<rect width="20" height="14" x="2" y="3" rx="2"/><line x1="8" x2="16" y1="21" y2="21"/><line x1="12" x2="12" y1="17" y2="21"/>',
  "cpu": '<rect width="16" height="16" x="4" y="4" rx="2"/><rect width="6" height="6" x="9" y="9" rx="1"/><path d="M15 2v2"/><path d="M15 20v2"/><path d="M2 15h2"/><path d="M2 9h2"/><path d="M20 15h2"/><path d="M20 9h2"/><path d="M9 2v2"/><path d="M9 20v2"/>',
  "inbox": '<polyline points="22 12 16 12 14 15 10 15 8 12 2 12"/><path d="M5.45 5.11 2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.45-6.89A2 2 0 0 0 16.76 4H7.24a2 2 0 0 0-1.79 1.11z"/>',
  "user": '<circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/>',
  "edit": '<path d="M12 20h9"/><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4Z"/>',
  "tune": '<path d="M20 7h-9"/><path d="M14 17H5"/><circle cx="17" cy="17" r="3"/><circle cx="7" cy="7" r="3"/>',
  "play": '<polygon points="6 4 20 12 6 20 6 4"/>',
  "square": '<rect width="14" height="14" x="5" y="5" rx="2"/>',
  "dots": '<g fill="currentColor" stroke="none"><circle cx="12" cy="5" r="1.9"/><circle cx="12" cy="12" r="1.9"/><circle cx="12" cy="19" r="1.9"/></g>',
  "arrow-down": '<path d="M12 5v14"/><path d="m19 12-7 7-7-7"/>',
  "bell": '<path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9"/><path d="M10.3 21a1.94 1.94 0 0 0 3.4 0"/>',
  "bell-off": '<path d="M8.7 3A6 6 0 0 1 18 8a21.3 21.3 0 0 0 .6 5"/><path d="M17 17H3s3-2 3-9a4.67 4.67 0 0 1 .3-1.7"/><path d="M10.3 21a1.94 1.94 0 0 0 3.4 0"/><line x1="2" x2="22" y1="2" y2="22"/>',
  "cursor": '<path d="M5 3.2 19.4 11l-6.3 1.9-2.9 6.3z"/>',
  "gauge": '<path d="m12 14 4-4"/><path d="M3.34 19a10 10 0 1 1 17.32 0"/>',
  "plug": '<path d="M12 22v-5"/><path d="M9 8V2"/><path d="M15 8V2"/><path d="M18 8v5a4 4 0 0 1-4 4h-4a4 4 0 0 1-4-4V8Z"/>',
  "eye-off": '<path d="M9.88 9.88a3 3 0 1 0 4.24 4.24"/><path d="M10.73 5.08A10.43 10.43 0 0 1 12 5c7 0 10 7 10 7a13.16 13.16 0 0 1-1.67 2.68"/><path d="M6.61 6.61A13.53 13.53 0 0 0 2 12s3 7 10 7a9.74 9.74 0 0 0 5.39-1.61"/><path d="m2 2 20 20"/>',
  "window": '<rect width="20" height="16" x="2" y="4" rx="2"/><path d="M2 9h20"/><path d="M6 6.5h.01"/><path d="M9 6.5h.01"/>',
  "wrench": '<path d="M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.77-3.77a6 6 0 0 1-7.94 7.94l-6.91 6.91a2.12 2.12 0 0 1-3-3l6.91-6.91a6 6 0 0 1 7.94-7.94l-3.76 3.76z"/>',
  "external": '<path d="M15 3h6v6"/><path d="M10 14 21 3"/><path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"/>',
  "panel": '<rect width="18" height="18" x="3" y="3" rx="2"/><path d="M15 3v18"/>',
  "expand": '<path d="M15 3h6v6"/><path d="m21 3-7 7"/><path d="m3 21 7-7"/><path d="M9 21H3v-6"/>',
  "shrink": '<path d="M4 14h6v6"/><path d="M20 10h-6V4"/><path d="m14 10 7-7"/><path d="m3 21 7-7"/>',
  "bookmark": '<path d="m19 21-7-4-7 4V5a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2z"/>',
  "book": '<path d="M4 19.5v-15A2.5 2.5 0 0 1 6.5 2H20v20H6.5a2.5 2.5 0 0 1 0-5H20"/>',
  "send": '<path d="m22 2-7 20-4-9-9-4Z"/><path d="M22 2 11 13"/>',
  "refresh": '<path d="M21 12a9 9 0 0 0-9-9 9.75 9.75 0 0 0-6.74 2.74L3 8"/><path d="M3 3v5h5"/><path d="M3 12a9 9 0 0 0 9 9 9.75 9.75 0 0 0 6.74-2.74L21 16"/><path d="M16 16h5v5"/>',
};

function icon(name, cls = "") {
  const body = PATHS[name] || PATHS["globe"];
  return `<svg class="ic${cls ? " " + cls : ""}" viewBox="0 0 24 24" aria-hidden="true">${body}</svg>`;
}

const FLOCK_MARKS = [
  { id: "billing", label: "Billing / Finance", svg: '<path d="M15.5 8.5c0-1.6-1.5-2.5-3.6-2.5-2.2 0-3.7 1-3.7 2.5 0 1.7 1.7 2.2 3.8 2.7 2.4.5 4.2 1.3 4.2 3.4 0 2-1.8 3.4-4.3 3.4-2.6 0-4.4-1.2-4.6-3.2M12 4v2m0 12v2" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"/>' },
  { id: "social", label: "Social / LinkedIn", svg: '<path d="M7 10v8M7 6.5v.1M11 18v-5a3 3 0 0 1 6 0v5M11 10v8" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>' },
  { id: "reddit", label: "Research / Community", svg: '<circle cx="12" cy="13" r="6" fill="none" stroke="currentColor" stroke-width="2"/><circle cx="9.8" cy="12.5" r="1" fill="currentColor"/><circle cx="14.2" cy="12.5" r="1" fill="currentColor"/><path d="M12 7V4l3-1" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/>' },
  { id: "video", label: "Video / YouTube", svg: '<rect x="3" y="6" width="18" height="12" rx="3.5" fill="none" stroke="currentColor" stroke-width="2"/><polygon points="10 9.5 15.5 12 10 14.5" fill="currentColor"/>' },
  { id: "music", label: "Clips / TikTok", svg: '<path d="M10 16.5a2.5 2.5 0 1 1-2-2.45V6l9-2v9.5a2.5 2.5 0 1 1-2-2.45V8l-5 1.1" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>' },
  { id: "code", label: "Engineering / QA", svg: '<polyline points="8 9 4 12 8 15" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/><polyline points="16 9 20 12 16 15" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/><line x1="13.5" y1="6" x2="10.5" y2="18" stroke="currentColor" stroke-width="2" stroke-linecap="round"/>' },
  { id: "briefcase", label: "Agency / Leads", svg: '<rect x="3" y="8" width="18" height="11" rx="2.5" fill="none" stroke="currentColor" stroke-width="2"/><path d="M9 8V6a2 2 0 0 1 2-2h2a2 2 0 0 1 2 2v2" fill="none" stroke="currentColor" stroke-width="2"/>' },
  { id: "globe", label: "Web / Hosting", svg: '<circle cx="12" cy="12" r="8" fill="none" stroke="currentColor" stroke-width="2"/><ellipse cx="12" cy="12" rx="3.5" ry="8" fill="none" stroke="currentColor" stroke-width="1.8"/><line x1="4" y1="12" x2="20" y2="12" stroke="currentColor" stroke-width="1.8"/>' },
  { id: "chart", label: "SEO / Analytics", svg: '<polyline points="4 16 9 11 13 14 20 7" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/><polyline points="15 7 20 7 20 12" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>' },
  { id: "mail", label: "Mail / Newsletter", svg: '<rect x="3" y="6" width="18" height="12" rx="2.5" fill="none" stroke="currentColor" stroke-width="2"/><polyline points="4 7.5 12 13 20 7.5" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>' },
  { id: "bag", label: "Commerce / Market", svg: '<path d="M5 9h14l-1.2 10a2 2 0 0 1-2 1.8H8.2a2 2 0 0 1-2-1.8L5 9Z" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"/><path d="M9 9V6.5a3 3 0 0 1 6 0V9" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/>' },
  { id: "star", label: "Product / Showcase", svg: '<polygon points="12 3.5 14.6 8.8 20.4 9.6 16.2 13.7 17.2 19.5 12 16.7 6.8 19.5 7.8 13.7 3.6 9.6 9.4 8.8" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"/>' },
];
const FLOCK_MAP = Object.fromEntries(FLOCK_MARKS.map((m) => [m.id, m]));

const $ = (s, r = document) => r.querySelector(s);
const onPhone = () => Boolean(globalThis.matchMedia?.("(max-width: 820px)").matches);   // the same line as in ui.css
const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const DEFAULT_AGENT = "browsie";   // there from the install: what a request runs on when it names no agent (service.DEFAULT)
// what the person reads for a browser: Browsie, or the client it is for. The one Browsie opened for a second account is Browsie too.
const pname = (n) => {
  if (n === "ephemere") return "A fresh browser";
  const p = state.profiles.find((x) => x.name === n);
  return n === DEFAULT_AGENT ? "Browsie" : p?.client || (n ? "Browsie" : "");   // a browser that is gone: its past tasks are Browsie's
};
const taskAgent = (t) => (t.launch_engine === "sample" ? "Sample" : pname(t.identity));
const cleanLabel = (s) => String(s || "").replace(/\s*·\s*/g, " - ");
const slugify = (s) => String(s || "").toLowerCase().replace(/[^a-z0-9._-]+/g, "-").replace(/^[^a-z0-9]+|[-._]+$/g, "").slice(0, 48);

const ORBS = [
  { id: "tangerine", label: "Tangerine" },
  { id: "cobalt", label: "Cobalt" },
  { id: "mint", label: "Mint" },
  { id: "violet", label: "Violet" },
  { id: "coral", label: "Coral" },
  { id: "amber", label: "Amber" },
];

const TASK_LABELS = {
  en_attente: { label: "Waiting", tone: "mut" },
  en_cours: { label: "Running", tone: "run" },
  login: { label: "Login needed", tone: "warn", needs: true },
  captcha: { label: "Captcha", tone: "warn", needs: true },
  "2fa": { label: "2FA code", tone: "warn", needs: true },
  a_valider: { label: "Ready to send", tone: "warn", needs: true },
  a_verifier: { label: "Result to check", tone: "warn", needs: true },
  bloque: { label: "Site blocked", tone: "bad", needs: true },
  termine: { label: "Done", tone: "ok" },
  echec: { label: "Failed", tone: "bad" },
  annulee: { label: "Cancelled", tone: "mut" },
};

const PROF_LABELS = {
  pending: { label: "Waiting", tone: "mut" },
  starting: { label: "Starting", tone: "run" },
  running: { label: "Active", tone: "ok" },
  sleeping: { label: "Asleep", tone: "mut" },
  stopped: { label: "Stopped", tone: "mut" },
  error: { label: "Error", tone: "bad" },
};

function initialTheme() {
  const saved = localStorage.getItem("theme");
  if (saved === "light" || saved === "dark") return saved;
  return window.matchMedia?.("(prefers-color-scheme: light)").matches ? "light" : "dark";
}

function initialSidebarCollapsed() {
  try {
    return localStorage.getItem("browsie_sidebar_collapsed") === "1";
  } catch (_) {
    return false;
  }
}

function saveSidebarCollapsed() {
  try {
    localStorage.setItem("browsie_sidebar_collapsed", state.sidebarCollapsed ? "1" : "0");
  } catch (_) {}
}

function hashStr(s) {
  let h = 2166136261;
  for (let i = 0; i < s.length; i++) { h ^= s.charCodeAt(i); h = Math.imul(h, 16777619); }
  return h >>> 0;
}

const state = {
  loaded: false,
  listed: false,                // the list on the left has its first answer
  online: true,
  memory: { notes: [], sent: [], clients: [] },
  memoryDraft: { text: "", client: "" },
  screen: "new",                // "new" | "thread" | "plans" | "room" (accounts) | "agent" (one browser) | "settings"
  prevScreen: { screen: "new", agent: null },
  selectedAgent: null,
  selectedTaskId: null,
  threadTask: null,             // full task object for current Thread View
  threadEvents: [],
  threadOutput: null,
  threadLoading: false,
  threadScrollPin: true,        // auto-scroll thread to bottom on open / new turn
  replyFiles: [],               // the same, for the reply of the open conversation
  replyOf: null, drafts: {},    // whose reply is in the box; what was being written to the other tasks
  optimisticFollowup: null,     // { taskId, text, ts } shown immediately on send
  agentTab: "threads",          // "threads" | "sites" | "customize"
  setTrail: [],                 // the pages opened from the one above them: « back » goes back in the history for these
  settingsTab: "",              // one of SET_TABS; "" = none opened yet: General, or the list on a phone
  searching: false,             // phone: the list alone, under its search box (#search)
  reviewAll: false,             // phone: the texts ready to leave, one under the other, to approve them together
  replyOpen: false,             // phone: the reply box is being used, and shows the AI and its options
  homeTop: 0,                   // phone: where the home was, for the way back
  sidebarCollapsed: initialSidebarCollapsed(),
  skillSearch: "",
  settingsSearch: "",
  engineCatalogSearch: "",
  decisionCatalogSearch: "",
  clickModelSearch: "",
  theme: initialTheme(),
  revealIp: false,
  shotTick: 0,

  // Live backend state
  profiles: [],
  activeTasks: [],
  inboxPreview: [],
  runs: [],
  runsHasMore: false,
  runsLoading: false,
  runsFilter: { q: "", client: "" },
  agentTasks: [],
  agentHasMore: false,
  agentLoading: false,
  agentShowQuiet: false,
  agentSiteDraft: "",
  agentRenameDraft: "",

  accounts: [],
  schedules: [],
  engines: [],
  harnesses: [],                // GET /api/harnesses
  decisions: [],
  decisionDefault: "",
  decisionOpenRouter: false,
  orModels: [],
  ocModels: [],
  configData: null,
  cooldowns: [],
  skills: [],
  health: null,
  settingsData: null,

  // Settings UI state
  showAllSkills: false,
  showAddEngine: false,
  editingEngineName: "",
  showEnvSettings: false,
  usage: null,
  settingsDirty: {},
  settingsErase: new Set(),
  proxyForm: {},   // the login typed on the page Undercover, until it is saved
  proxyJoining: false,
  lastRenderKey: "",

  // Cascading Engine Builder state (Harness -> Provider -> Model)
  engBuilder: {
    harness: "opencode",
    provider: "opencode-go",
    customProvider: "",
    model: "",
    customModel: "",
    effort: "",
    label: "",
    name: "",
    labelTouched: false,
    nameTouched: false,
    baseUrl: "",
    apiKeyEnv: "",
    command: "",
    unguarded: false,
    setDefault: false,
    providerSearch: "",
    modelSearch: "",
  },

  activeAsk: null,
  plus: null,                   // the AI included (/api/plus): offered or not, what is left
  askAi: false,                 // a request was sent with no AI chosen: the note above the box asks for one
  composer: {
    engine: "",
    full: false,
    panel: "",                 // which page of the + menu: "" | account | when | more
    when: { kind: "now", at: "09:00", days: [], dom: 1, date: "" },
    egress: "",   // "" = the agent's choice, else the one of Settings (undercoverDefault)
    sites: "",
    quiet: false,
    files: [],          // handed with the request: { key, name, size, id, pct, error, url }
    autofinish: null,   // « Finish without asking »: null = what Settings says (autoOn)
    shared: false,
    decision: "",
    target: "auto",
    account: "",   // the site of the account picked: several accounts may live in one browser
    text: "",
  },
  threadReplyText: "",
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
    headers: { "X-Requested-With": "browsie" },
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
  if (s < 60) return "just now";
  if (s < 3600) return `${Math.floor(s / 60)}m ago`;
  if (s < 86400) return `${Math.floor(s / 3600)}h ago`;
  return `${Math.floor(s / 86400)}d ago`;
}

function dur(s) {
  s = Math.max(0, Math.round(s || 0));
  if (s < 60) return `${s}s`;
  if (s < 3600) {
    const m = Math.floor(s / 60), rem = s % 60;
    return rem ? `${m}m ${String(rem).padStart(2, "0")}s` : `${m}m`;
  }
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

function shlexQuote(a) {
  const s = String(a ?? "");
  if (!s) return "''";
  if (/^[A-Za-z0-9_@%+=:,./-]+$/.test(s)) return s;
  return `'${s.replace(/'/g, "'\"'\"'")}'`;
}

function allReservedBuiltInKeys() {
  const keys = new Set(state.engines.filter((e) => !e.custom).map((e) => e.key));
  for (const k of state.configData?.hidden || []) keys.add(k);
  return keys;
}

function compactEngineLabel(raw) {
  let s = cleanLabel(raw || "").trim();
  s = s.replace(/\s*\([^)]{10,}\)\s*/g, " ").replace(/:\s+[^:]{10,}$/, "").replace(/\s{2,}/g, " ").trim();
  return s;
}

function hasMyClaudeVariant(engineKey) {
  return Boolean(engineKey && state.engines.some((e) => e.full && e.key === `${engineKey}-moi`));
}

// nothing picked by the person: the AI of Settings, even when it was not known yet as the page opened
// « Finish without asking »: the task's own choice, else what Settings says (health.bypass)
const autoOn = (v) => v ?? Boolean(state.health?.bypass);
const asked = (v) => (v === null || v === undefined ? null : Boolean(v));   // the database says 1, 0 or nothing
const AUTO_ON = "Finishes without asking", AUTO_NOTE = "It makes the last click too: it posts, sends, buys or deletes what you asked for.";
const autoRow = (on, attr) => `
  <button type="button" class="picker-opt plus-opt" ${attr} aria-pressed="${on}">${icon("send", "sm")}<span class="picker-name">Finish without asking</span><span class="picker-hint">${on ? "on" : "off"}</span></button>
  ${on ? `<p class="opt-note plus-note">${AUTO_NOTE}</p>` : ""}`;
const composerEngine = () => state.composer.engine || (localStorage.getItem("browsie_engine") === null ? defaultEngine() : "");

function effectiveComposerEngine() {
  const base = composerEngine();
  if (state.composer.full && hasMyClaudeVariant(base)) return `${base}-moi`;
  return base;
}

function shortEngineLabel(keyOrLabel, maxLen = 30) {
  if (!keyOrLabel) return "Don't run yet";
  if (keyOrLabel === "sample") return "Sample script";
  // a model picked in an AI's own catalogue has a readable name there
  const found = state.engines.find((e) => e.key === keyOrLabel)
    || (String(keyOrLabel).startsWith("opencode/") && state.harnesses.find((h) => h.id === "opencode")?.providers?.find((p) => p.id === "opencode")?.models?.find((m) => `opencode/${m.id}` === keyOrLabel));
  let cleaned = found
    ? compactEngineLabel(found.label).split("(")[0].trim()
    : compactEngineLabel(String(keyOrLabel).replace(/^(openrouter|opencode-go|opencode)\//, "")).split("(")[0].trim();
  if (cleaned.length > maxLen) {
    cleaned = cleaned.replace(/\s+\d+[bBmM]\b.*$/, "").trim();
  }
  if (cleaned.length > maxLen) return cleaned.slice(0, maxLen - 1).trimEnd();
  return cleaned;
}

function plainPreview(md, max = 160) {
  const line = String(md || "").split("\n").map((l) => l.trim()).find((l) => l && !/^[-|:=]{3,}$/.test(l)) || "";
  return line
    .replace(/\[([^\]]+)\]\([^)]+\)/g, "$1")
    .replace(/[*_`#>~]+/g, "")
    .replace(/\s+/g, " ")
    .trim()
    .slice(0, max);
}

// « small ([engines.mine]) » or « qwen, DECISION_PROVIDER=ollama », without where it is written
const clickName = (d) => cleanLabel(d).replace(/ \(\[.*\]\)$| \(OpenRouter\)$/, "").replace(/,? ?DECISION_PROVIDER=(.+)$/, (m, p, at) => (at ? "" : p));
function shortDecisionLabel(key) {
  if (!key) return `Default (${clickName(state.decisionDefault || "auto")})`;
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

// ---------- AVATARS & LIVING ORBS ----------
function avatarUrl(p) {
  return p?.avatar_at ? `/api/profiles/${encodeURIComponent(p.name)}/avatar?v=${p.avatar_at}` : "";
}

function getProfileOrb(name) {
  const p = state.profiles.find((x) => x.name === name);
  const ap = (p && p.appearance && typeof p.appearance === "object") ? p.appearance : {};
  if ((name === DEFAULT_AGENT || (p && p.client === "")) && !ap.color && !ap.mode && !avatarUrl(p)) return { color: "tangerine", mode: "none", mark: "", text: "", img: "" };   // the ball of the logo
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

export function effectiveTaskState(t) {
  if (!t) return { key: "idle", label: "Idle", tone: "mut", mood: "idle", active: false, queued: false, running: false, failed: false, waiting: false, paused: false, ended: false };
  const tl = TASK_LABELS[t.status] || { label: t.status || "Idle", tone: "mut" };
  const isDone = t.status === "termine" || t.status === "echec" || t.status === "annulee";
  const hasFollowup = Boolean(t.followup && String(t.followup).trim());
  // 0. A pending wish (stop, delete, end) wins over every derived state: the host has not acted on it yet.
  if (t.wish && !isDone) {
    const key = t.wish === "delete" ? "deleting" : t.wish === "termine" ? "finishing" : "stopping";
    const label = t.wish === "delete" ? "Deleting..." : t.wish === "termine" ? "Finishing..." : "Stopping...";
    return { key, label, tone: "mut", mood: "idle", active: true, queued: false, running: false, failed: false, waiting: false, paused: false, ended: false, stopping: true };
  }

  // the human signed: the host presses the button (or types the corrected text), nothing else to do meanwhile
  if (t.status === "a_valider" && ["sign", "pressing", "retype"].includes(t.signing)) {
    return { key: "signing", label: t.signing === "retype" ? "Saving your text..." : `Approved, pressing “${t.human?.click || "the button"}”...`, tone: "run", mood: "working", active: true, queued: false, running: false, failed: false, waiting: false, paused: false, ended: false, stopping: true };
  }

  // 1. Actively running on host (even if status is still en_attente or a 2nd follow-up is queued!)
  if (t.launch === "en_cours" && !isDone) {
    return { key: "running", label: "Running", tone: "run", mood: "working", active: true, queued: false, running: true, failed: false, waiting: false, paused: false, ended: false };
  }
  // the person's own AI drives it (MCP): Browsie can hold what they say for it, not start it
  if (t.connected?.drives && ["en_attente", "en_cours"].includes(t.status)) {
    if (t.connected.here) return { key: "running", label: "Running", tone: "run", mood: "working", active: true, queued: false, running: true, failed: false, waiting: false, paused: false, ended: false };
    return { key: "paused", label: `Waiting for ${t.connected.name}`, tone: "mut", mood: "idle", active: false, queued: false, running: false, failed: false, waiting: false, paused: true, ended: false };
  }
  // 2. Launch queued or follow-up waiting to start (including while a previous termine turn winds down)
  if (t.launch === "demandee" || (hasFollowup && t.launch !== "erreur")) {
    if (t.launch_waiting_until) {
      return { key: "paused_limit", label: `Paused until ${t.launch_waiting_until}`, tone: "warn", mood: "needs", active: true, queued: true, running: false, failed: false, waiting: false, paused: true, ended: false };
    }
    return { key: "starting", label: "Starting...", tone: "run", mood: "working", active: true, queued: true, running: false, failed: false, waiting: false, paused: false, ended: false };
  }
  // 3. Waiting on human (login, captcha, 2FA, Ready to send, Result to check, Site blocked)
  if (isTaskWaiting(t)) {
    return { key: t.status, label: tl.label, tone: tl.tone, mood: t.status === "bloque" ? "error" : "needs", active: true, queued: false, running: false, failed: false, waiting: true, paused: false, ended: false };
  }
  // 4. Launch failed (crashed or refused) while task is open OR a follow-up failed before reopening status
  if (t.launch === "erreur" && (!isDone || hasFollowup)) {
    return { key: "launch_error", label: "Failed", tone: "bad", mood: "error", active: false, queued: false, running: false, failed: true, waiting: false, paused: false, ended: false };
  }
  // 5. Ended cleanly / failed / cancelled
  if (isDone) {
    return { key: t.status, label: tl.label, tone: tl.tone, mood: "idle", active: false, queued: false, running: false, failed: t.status === "echec", waiting: false, paused: false, ended: true };
  }
  // 6. Task still en_cours after harness exited (or terminal task stalled > 2 min)
  if (t.status === "en_cours") {
    if (t.launch === "finie" || t.can_resume) {
      return { key: "paused", label: "Paused", tone: "warn", mood: "idle", active: false, queued: false, running: false, failed: false, waiting: false, paused: true, ended: false };
    }
    return { key: "running", label: "Running", tone: "run", mood: "working", active: true, queued: false, running: true, failed: false, waiting: false, paused: false, ended: false };
  }
  // 7. Queued for CLI (en_attente, never launched)
  return { key: "waiting_cli", label: "Waiting", tone: "mut", mood: "idle", active: false, queued: true, running: false, failed: false, waiting: false, paused: false, ended: false };
}

// The first sentence of the instruction, short enough for one line: the whole of it opens the task's page.
// a conversation that began with « Sign in to SITE » takes the name of what was asked next (`title`, from the API)
const titleOf = (t) => taskTitle(t.title || t.goal);

export function taskTitle(goal, max = 72) {
  const raw = String(goal || "").trim();
  let t = raw.replace(/^(?:\[[^\]\n]{1,40}\]\s*)+/, "").split("\n")[0].trim() || raw.split("\n")[0];
  // the end of the first sentence: a mark, then a capital; "M. Dupont" or "approx. 50" is not one
  for (const m of t.matchAll(/[.!?…](?=\s+[A-ZÀ-Þ"«“(]|$)/g)) {
    const before = t.slice(0, m.index);
    if (m.index < 11 || (m[0] === "." && /(^|[\s(])(\p{L}|\p{L}\.\p{L}|mme|mlle|mr|mrs|ms|dr|st|ste|no|vs|cf|ex|env|approx|etc|min|max|inc|ltd)$/iu.test(before))) continue;
    t = m[0] === "." || m[0] === "…" ? before : before + m[0];
    break;
  }
  if (t.length > max) {
    const head = t.slice(0, max + 1);
    const closed = (x) => [["«", "»"], ["(", ")"], ["“", "”"]].every(([o, c]) => x.split(o).length === x.split(c).length);   // never cut inside a quote
    const cut = Math.max(-1, ...[...head.matchAll(/[:,;] | \(| - /g)].map((m) => m.index).filter((i) => closed(head.slice(0, i))));
    t = cut >= 28 ? head.slice(0, cut) : `${head.slice(0, Math.max(head.lastIndexOf(" "), 40)).trimEnd()}…`;
  }
  if (/^[a-zà-ÿ]+(?=[\s,]|:\s|$)/.test(t)) t = t[0].toUpperCase() + t.slice(1);   // not "iPhone", not an address
  return t || "Untitled task";
}

// What the AI added to the state, without the words that repeat it ("Ready to send: ...", "login on https://...")
function ownDetail(t, label = "") {
  const d = String(t.detail || "").trim();
  if (!d || d === "resumed: new instruction") return "";
  if (/^(login|captcha|2fa|code|blocked)\b[^:]{0,40}https?:\/\/\S+$/i.test(d)) return "";
  const rest = label && d.toLowerCase().startsWith(label.toLowerCase()) ? d.slice(label.length).replace(/^[\s:.,-]+/, "") : d;
  return rest ? rest[0].toUpperCase() + rest.slice(1) : "";
}

// a run with nothing to tell yet: its browser starts with it, then the first page loads
const startingLine = (t) => (t.status === "en_attente" ? "Opening its browser..." : t.status === "en_cours" ? "Loading the page..." : "Working...");

// The one sentence of a card: what you have to do, else what is going on
export function cardLine(t, eff) {
  if (eff.stopping) return eff.label;
  if (eff.failed) return t.launch_error || ownDetail(t, eff.label) || "It stopped with an error.";
  if (eff.key === "paused_limit") return `Usage limit reached. It resumes at ${t.launch_waiting_until}.`;
  if (eff.running) return t.last_step?.text || startingLine(t);
  if (eff.key === "starting") return "Starting...";
  if (eff.key === "waiting_cli") return "Not started yet.";
  if (eff.paused) return t.connected?.drives ? `${eff.label}.` : "Paused: no AI is working on it.";
  if (t.human?.sign) return signAsk(t);
  if (t.status === "a_verifier" && t.result) return `Check the result: ${plainPreview(cleanResultText(t.result), 150)}`;
  return t.human?.todo || ownDetail(t, eff.label) || eff.label;
}

// ---------- SIGN: read what is about to leave, tap once, the host presses the site's own button ----------
const signAsk = (t) => {
  const s = t.human.sign, d = ownDetail(t, "Ready to send");
  return `${d ? `${d.replace(/[.\s]+$/, "")}. ` : ""}Approve, and Browsie presses “${s.button}” on ${s.site}.`;
};
const signPlain = (s) => !s.careful && !s.cut && !s.again && !s.texts.some((x) => x.text.length > 1200);
const signRead = new Set();   // "id:seen" of the previews whose end was on the screen: « Approve all » wants them all

// the sites whose logo is in static/logos.svg; another one shows its first letter
const LOGOS = new Set("google.com tiktok.com x.com instagram.com facebook.com linkedin.com youtube.com reddit.com pinterest.com threads.net bsky.app mastodon.social discord.com telegram.org whatsapp.com snapchat.com twitch.tv github.com gitlab.com cloudflare.com stripe.com supabase.com resend.com ovhcloud.com proton.me ycombinator.com fiverr.com upwork.com malt.fr vinted.fr amazon.com ebay.com etsy.com airbnb.com shopify.com notion.so figma.com canva.com medium.com substack.com producthunt.com indeed.com glassdoor.com trello.com slack.com spotify.com netflix.com paypal.com openai.com claude.ai perplexity.ai gumroad.com wordpress.com vercel.com dropbox.com quora.com tumblr.com vk.com trustpilot.com tripadvisor.com booking.com uber.com apple.com hubspot.com mailchimp.com semrush.com crunchbase.com g2.com wellfound.com kickstarter.com patreon.com".split(" "));
const LOGO_OF = { "twitter.com": "x.com", "threads.com": "threads.net", "ovh.com": "ovhcloud.com", "chatgpt.com": "openai.com", "protonmail.com": "proton.me", "t.me": "telegram.org", "bsky.social": "bsky.app", "notion.com": "notion.so" };
const siteLogo = (site) => {
  const s = bareSite(site), base = s.split(".").slice(-2).join(".");
  const name = s.split(".").slice(-2)[0], kin = [s, base].map((x) => LOGO_OF[x] || x).find((x) => LOGOS.has(x)) || [...LOGOS].find((x) => name.length > 3 && x.split(".")[0] === name);
  return `<span class="site-logo" aria-hidden="true">${kin ? `<svg><use href="#logo-${kin}"/></svg>` : esc((name || s || "?").charAt(0).toUpperCase())}</span>`;
};
// drawn from the page itself, so a list that renders again never blinks
async function loadLogos() {
  const v = document.querySelector('script[src*="ui.js"]')?.src.split("?")[1];
  const r = await fetch(`/static/logos.svg${v ? `?${v}` : ""}`);
  if (!r.ok) return;
  const box = document.createElement("div");
  box.hidden = true;
  box.innerHTML = await r.text();
  document.body.append(box);
}
const bareSite = (x) => String(x || "").replace(/^www\./, "");
// the account a task works with: the only one of its browser, or the one of the site it is about
function taskAccount(t) {
  const mine = state.accounts.filter((a) => a.identity === t.identity && a.handle);
  const said = `${t.goal || ""} ${t.detail || ""} ${t.human?.url || ""} ${t.sites || ""}`.toLowerCase();
  return (mine.find((a) => said.includes(a.site)) || mine.find((a) => a.site.split(".")[0].length > 2 && said.includes(a.site.split(".")[0])))?.handle || "";
}
const accountOn = (identity, site) => state.accounts.find((a) => a.identity === identity && a.handle && (bareSite(site) === a.site || bareSite(site).endsWith(`.${a.site}`)))?.handle || "";

function renderSignBox(t) {
  const s = t.human.sign;
  const extra = [[s.images, "image"], [s.videos, "video"]].filter(([n]) => n).map(([n, w]) => `${n} ${w}${n > 1 ? "s" : ""}`);
  const part = (x, i) => {
    const long = x.text.length > 1200;
    return `
      <div class="sign-part">
        ${x.name && (s.texts.length > 1 || !x.long) ? `<div class="sign-name">${esc(x.name)}</div>` : ""}
        ${long ? `<details class="sign-more" data-det-key="sign-${t.id}-${i}"><summary>${esc(x.text.slice(0, 600).trimEnd())}… <span>Show all</span></summary></details><div class="sign-text sign-rest">${esc(x.text)}</div>`
          : `<div class="sign-text">${esc(x.text)}</div>`}
      </div>`;
  };
  return `
    <div class="sign-box" aria-label="What will be sent">
      ${s.who ? `<div class="sign-name">As <b>${esc(s.who)}</b> on ${esc(bareSite(s.site))}</div>` : accountOn(t.identity, s.site) ? `<div class="sign-name">On ${esc(bareSite(s.site))}. The page does not say which account; you named it <b>${esc(accountOn(t.identity, s.site))}</b></div>` : ""}
      ${s.texts.map(part).join("")}
      ${s.around ? `<div class="sign-part"><div class="sign-name">On the page</div><div class="sign-text dim">${esc(packLines(s.around))}</div></div>` : ""}
      ${s.prose ? `<details class="sign-part" data-det-key="sign-${t.id}-prose"><summary class="sign-name">Descriptions on the page</summary><div class="sign-text dim">${esc(s.prose)}</div></details>` : ""}
      ${s.boxes.length ? `<div class="sign-part">${s.boxes.map(([n, on]) => `<div class="sign-text dim">${on ? "☑" : "☐"} ${esc(n)}</div>`).join("")}</div>` : ""}
      ${extra.length ? `<div class="sign-name">With ${esc(extra.join(" and "))}</div>` : ""}
      ${s.cut ? `<div class="sign-warn">There is more on the page than shown here. Take over to read it all.</div>` : ""}
      ${s.beyond && !s.cut ? `<div class="sign-name">Only the form is shown here. The picture shows the rest of the page.</div>` : ""}
      ${s.again ? `<div class="sign-warn">Already pressed once, and the site did not confirm it. Approving sends it again.</div>` : ""}
      <i class="sign-end" data-sign-end="${t.id}:${esc(s.seen)}"></i>
    </div>`;
}

function renderSignActs(t, liveLink, inThread = false) {
  const s = t.human.sign;
  return `
    <button type="button" class="btn pri sm" data-sign="${t.id}" data-seen="${esc(s.seen)}">${icon("check", "sm")} ${esc(s.approve)}</button>
    ${s.edit ? `<button type="button" class="btn subtle sm" data-sign-edit="${t.id}">Edit</button>` : ""}
    <a class="btn subtle sm" ${liveLink}>${icon("panel", "sm")} Take over</a>
    <button type="button" class="btn ghost sm" data-sign-refuse="${t.id}">Refuse</button>
    ${inThread ? `<button type="button" class="btn ghost sm" data-task-act="finish" data-id="${t.id}" title="You pressed it yourself on the site">Done</button>` : ""}`;
}

// Words of one line each (a list of rights, of sizes) stand on one line: nothing is left out, and it can be read.
export function packLines(text) {
  const out = [];
  let run = false;
  for (const line of String(text || "").split("\n").map((x) => x.trim()).filter(Boolean)) {
    const short = line.length <= 22;
    if (short && run) out[out.length - 1] += `, ${line}`; else out.push(line);
    run = short;
  }
  return out.join("\n");
}

// On a phone the buttons stay under the thumb while the text scrolls above them. The first one takes you to the end of the
// text, and only then sends it: what leaves was on the screen.
function renderDock(t, liveLink, hasPage) {
  const s = t.human?.sign, first = (b) => `<div class="ph-dock-first">${b}</div>`;
  if (s) {
    const read = signRead.has(`${t.id}:${s.seen}`);
    return `<div class="ph-dock${read ? " read" : ""}" id="ph-dock" role="group" aria-label="Your answer">
      ${first(`<button type="button" class="btn subtle ph-read" data-sign-read>${icon("arrow-down", "sm")} Read it to the end</button>
      <button type="button" class="btn pri ph-sign" data-sign="${t.id}" data-seen="${esc(s.seen)}">${icon("check", "sm")} ${esc(s.approve)}</button>`)}
      <div class="ph-dock-more">
        ${s.edit ? `<button type="button" class="btn subtle sm" data-sign-edit="${t.id}">Edit</button>` : ""}
        <a class="btn subtle sm" ${liveLink}>Take over</a>
        <button type="button" class="btn subtle sm" data-sign-refuse="${t.id}">Refuse</button>
        <button type="button" class="btn subtle sm" data-task-act="finish" data-id="${t.id}" title="You pressed it yourself on the site">Done</button>
      </div></div>`;
  }
  const done = `data-task-act="${t.status === "a_verifier" || t.status === "a_valider" ? "finish" : "done"}" data-id="${t.id}"`, label = esc(t.human?.done || "Done");
  return `<div class="ph-dock" id="ph-dock" role="group" aria-label="Your answer">
    ${first(hasPage ? `<a class="btn pri" ${liveLink}>${icon("panel", "sm")} ${t.status === "login" ? "Sign in" : "Take over"}</a>` : `<button type="button" class="btn pri" ${done}>${label}</button>`)}
    ${hasPage || t.needs_human ? `<div class="ph-dock-more">
      ${hasPage ? `<button type="button" class="btn subtle sm" ${done}>${label}</button>` : ""}
      ${t.needs_human ? `<button type="button" class="btn subtle sm" data-task-act="ignore" data-id="${t.id}">Skip</button>` : ""}
    </div>` : ""}</div>`;
}

// Cards of one agent that can be signed stand together; two or more plain ones (no money, no deletion, whole text on
// screen) end on « Approve all ».
function renderNeeds(needs) {
  const out = [], done = new Set();
  for (const t of needs) {
    if (done.has(t.id)) continue;
    const group = t.human?.sign ? needs.filter((x) => x.human?.sign && x.identity === t.identity) : [t];
    group.forEach((x) => { done.add(x.id); out.push(renderInboxCard(x)); });
    const plain = group.filter((x) => x.human?.sign && signPlain(x.human.sign));
    if (plain.length > 1) out.push(`
      <div class="sign-all">
        <span>${esc(taskAgent(t))}: ${plain.length} ready to approve</span>
        <button type="button" class="btn subtle sm" data-sign-all="${esc(plain.map((x) => `${x.id}:${x.human.sign.seen}`).join(","))}">Approve all ${plain.length}</button>
      </div>`);
  }
  const key = needs.map((t) => `${t.id}:${t.human?.sign?.seen || ""}`).join(",");
  if (key !== signLayout.key) Object.assign(signLayout, { key, at: performance.now() });
  return out.join("");
}

// A card that arrives moves the others: a tap already on its way would sign another text than the one read.
const signLayout = { key: "", at: 0 };
let signShown = "";   // "id:seen" of the text the open task showed last
let dockTurned = 0;   // « Read it to the end » has just become « Approve » under the finger: a double tap sends nothing
const signJustMoved = () => {
  if (performance.now() - dockTurned < 700) return true;
  const moved = state.screen === "new" && performance.now() - signLayout.at < 700;
  if (moved) toast("The list just changed. Read it, then approve.");
  return moved;
};

function openSignText({ title, note, value, reasons = [], ok, tone = "pri", empty = false, onSend }) {
  const dlg = $("#modal-sign"), area = $("#sg-text"), chips = $("#sg-reasons");
  $("#sg-title").textContent = title;
  $("#sg-note").textContent = note;
  area.value = value;
  area.rows = value ? 9 : 3;
  chips.innerHTML = reasons.map((r) => `<button type="button" class="btn subtle sm">${esc(r)}</button>`).join("");
  chips.hidden = !reasons.length;
  const okBtn = $("#sg-ok"), next = okBtn.cloneNode(true);
  next.textContent = ok;
  next.className = `btn ${tone}`;
  next.disabled = false;
  okBtn.replaceWith(next);
  chips.querySelectorAll("button").forEach((b) => b.addEventListener("click", () => { area.value = b.textContent; area.focus(); }));
  next.addEventListener("click", async () => {
    const text = area.value.trim();
    if (!text && !empty) { area.focus(); return; }
    next.disabled = true;
    if (await onSend(text)) dlg.close(); else next.disabled = false;   // refused: what was written stays
  });
  showModalClean(dlg);
}

// « Approve », pressed or written in the conversation. `sure`: false when the words were only praise.
function signTask(id, seen, sure, reload, busy = () => {}) {
  const folded = $$(`details.sign-more[data-det-key^="sign-${id}-"]:not([open])`);
  if (folded.length) {   // nobody approves the half of a text
    folded.forEach((d) => { d.open = true; });
    signRead.delete(`${id}:${seen}`);
    $("#ph-dock")?.classList.remove("read");
    dockTurned = performance.now();   // the second tap of a double tap sends nothing
    folded[0].scrollIntoView({ block: "start" });
    toast("There is more to read. Read it to the end, then approve.");
    return;
  }
  const s = findTaskById(id)?.human?.sign;
  const send = async () => {
    busy();
    try { const r = await apiCall("POST", `/api/tasks/${id}/sign`, { seen }); toast(r?.message || "Done"); } catch (err) { toast(err.message); }
    await reload();
  };
  const mind = s && [s.careful && "This may spend money or erase something.", s.cut && "There is more on the page than shown here.",
    s.again && "It was already pressed once and the site did not confirm it: this sends it again."].filter(Boolean).join(" ");
  if (s && (mind || !sure)) confirmAction(`${s.approve}?`, `Browsie presses it on ${s.site}. ${mind}`.trim(), send, "Approve", "pri");
  else send();
}

let signEyes = null;
function bindSign(root, reload) {
  signEyes?.disconnect();
  signEyes = new IntersectionObserver((seen) => seen.forEach((e) => {
    if (!e.isIntersecting || $("details.sign-more:not([open])", e.target.closest(".sign-box"))) return;   // the end of a folded text is not its end
    signRead.add(e.target.dataset.signEnd);
    const dock = $("#ph-dock");
    if (!dock || dock.classList.contains("read")) return;
    dock.classList.add("read");
    dockTurned = performance.now();
  }), { root: $("#thread-scroll", root) });
  root.querySelectorAll("details.sign-more").forEach((d) => d.addEventListener("toggle", () => {   // opened: its end is looked for again
    const end = $("[data-sign-end]", d.closest(".sign-box"));
    signEyes.unobserve(end); signEyes.observe(end);
  }));
  $("[data-sign-read]", root)?.addEventListener("click", () => {
    root.querySelectorAll(".sign-box details:not([open])").forEach((d) => { d.open = true; });
    const sc = $("#thread-scroll"), end = $("[data-sign-end]", sc);
    if (!sc || !end) return;
    const left = end.getBoundingClientRect().bottom - sc.getBoundingClientRect().bottom + 24;
    sc.scrollBy({ top: Math.min(left, sc.clientHeight - 48), behavior: "smooth" });   // one screen at a time
  });
  root.querySelectorAll("[data-sign-end]").forEach((e) => signEyes.observe(e));
  const post = async (path, body) => {
    try { const r = await apiCall("POST", path, body); toast(r?.message || "Done"); return true; }
    catch (err) { toast(err.message); return false; }
  };
  root.querySelectorAll("[data-sign]").forEach((b) => b.addEventListener("click", () => {
    if (signJustMoved()) return;
    signTask(Number(b.dataset.sign), b.dataset.seen, true, reload, () => { b.disabled = true; });
  }));
  root.querySelectorAll("[data-sign-all]").forEach((b) => b.addEventListener("click", () => {
    if (signJustMoved()) return;
    const list = b.dataset.signAll.split(",").map((x) => x.split(":"));
    const unread = list.find((x) => !signRead.has(x.join(":")));
    if (unread) {
      toast("Read them all first.");
      $(`[data-sign-end="${unread.join(":")}"]`)?.scrollIntoView({ block: "center" });
      return;
    }
    const lines = list.map(([id]) => { const s = findTaskById(Number(id))?.human?.sign; return s ? `“${s.button}” on ${s.site}: ${(s.texts.find((x) => x.long) || s.texts[0])?.text.slice(0, 80) || s.around.slice(0, 80)}` : `#${id}`; });
    confirmAction(`Approve ${list.length} tasks?`, `Browsie presses these buttons one after the other.\n\n${lines.join("\n")}`, async () => {
      b.disabled = true;
      let ok = 0, why = "";
      for (const [id, seen] of list) {
        try { await apiCall("POST", `/api/tasks/${id}/sign`, { seen }); ok++; } catch (err) { why = err.message; }
      }
      toast(why ? `${ok} of ${list.length} approved. ${why}` : `${ok} approved`);
      await reload();
    }, "Approve all", "pri");
  }));
  root.querySelectorAll("[data-sign-edit]").forEach((b) => b.addEventListener("click", () => {
    const id = Number(b.dataset.signEdit), s = findTaskById(id)?.human?.sign;
    if (!s) return;
    openSignText({ title: "Edit the text", note: "Browsie writes it on the page, then shows it to you again. Nothing is sent yet.", value: s.text, ok: "Save",
      onSend: async (text) => { const ok = await post(`/api/tasks/${id}/edit`, { seen: s.seen, text }); if (ok) reload(); return ok; } });
  }));
  root.querySelectorAll("[data-sign-refuse]").forEach((b) => b.addEventListener("click", () => {
    const id = Number(b.dataset.signRefuse), t = findTaskById(id);
    openSignText({ title: "Refuse", note: `Nothing is sent. ${t?.terminal ? "Say why: it is kept for your terminal and no AI is started" : "Say why and the AI puts it right"}, or leave it empty to skip this step.`, value: "", reasons: t?.human?.reasons || [],
      ok: "Refuse", tone: "danger", empty: true,
      onSend: async (text) => { const ok = await (text ? post(`/api/tasks/${id}/refuse`, { text }) : post(`/api/tasks/${id}/ignore`)); if (ok) reload(); return ok; } });
  }));
}

function canLaunchTask(t, eff) {
  return !t.wish && ((!eff.running && !eff.queued && !eff.ended && (t.status === "en_attente" || t.can_resume || eff.failed || eff.paused)) || eff.key === "paused_limit" || (eff.key === "waiting_cli" && t.status === "en_attente"));
}

// quiet tests are hidden from every list, so the counts leave them out too, unless the list shows them
function runCount(withQuiet = false) {
  const h = state.health;
  return h ? Math.max(0, (h.tasks_total || 0) - (withQuiet ? 0 : (h.tasks_quiet || 0))) : 0;
}
const fmtCount = (n) => (n ? Number(n).toLocaleString("en-US") : "");

// accounts whose session expired, one line per site, minus those a waiting login task already shows
function lostSessions() {
  return state.profiles.flatMap((p) => (p.account_status || []).filter((a) => a.state === "lost").map((a) => ({ profile: p.name, site: a.site })))
    .filter((l) => !state.activeTasks.some((t) => t.identity === l.profile && `${t.goal || ""} ${t.detail || ""}`.includes(l.site) && effectiveTaskState(t).waiting));
}

async function openReconnect(profileName, site, back) {
  try {
    const r = await apiCall("POST", `/api/profiles/${encodeURIComponent(profileName)}/reconnect`, { site });
    toast(r.existing ? `Login task #${r.id} is already open` : `Login task #${r.id} opened for ${r.site}`);
    await refreshInboxData();
    await openThread(r.id, back);
    const t = findTaskById(r.id), l = t && taskLive(t);   // its page starts the agent's browser if it is off
    if (l?.takeover && panelFits() && frameable(l) && !modalOpen()) openLive(l);
  } catch (err) { toast(err.message); }
}

function needsTasks(profileName = null) {
  return state.activeTasks.filter((t) => {
    if (profileName && t.identity !== profileName) return false;
    const eff = effectiveTaskState(t);
    return eff.waiting || eff.failed;
  });
}

function runningTasks(profileName = null) {
  return state.activeTasks.filter((t) => {
    if (profileName && t.identity !== profileName) return false;
    const eff = effectiveTaskState(t);
    return !eff.waiting && !eff.failed && !eff.ended;
  });
}

function isProfileErrored(profileName) {
  const p = state.profiles.find((x) => x.name === profileName);
  if (!p) return false;
  return p.observed === "error" || state.activeTasks.some((t) => t.identity === profileName && (t.status === "bloque" || effectiveTaskState(t).failed));
}

function profileMood(profileName) {
  if (!profileName) return "idle";
  const p = state.profiles.find((x) => x.name === profileName);
  if (!p) return "idle";
  if (isProfileErrored(profileName)) return "error";
  if (needsTasks(profileName).length > 0) return "needs";
  const activeRun = state.activeTasks.some((t) => t.identity === profileName && (effectiveTaskState(t).running || effectiveTaskState(t).queued));
  if (activeRun || p.observed === "running") return "working";
  if (p.observed === "sleeping" || p.observed === "stopped" || p.desired === "sleeping") return "asleep";
  return "idle";
}

// the agent goes out through another internet address (the proxy): its ball turns black, as on the live page (watch.html)
const undercover = (t) => t?.egress_used === "proxy" && t.status === "en_cours";

function renderOrb(cfg, size = 34, mood = "idle", seed = "orb", away = false) {
  const delay = stableDelay(seed);
  const rawMode = cfg.mode || "auto";
  const effMode = rawMode === "auto" ? (cfg.img ? "shirt" : "corner") : rawMode;
  if (effMode === "photo" && cfg.img) {
    return `
      <span class="orb" data-color="${esc(cfg.color)}" data-mood="${esc(mood)}"${away ? " data-away" : ""} style="--orb-sz:${size}px;--orb-delay:-${delay}">
        <span class="orb-ring" aria-hidden="true"></span>
        <img class="orb-photo-fill" src="${esc(cfg.img)}" alt="">
        ${mood === "working" || mood === "needs" || mood === "error" ? `<span class="orb-mood-dot" aria-hidden="true"></span>` : ""}
      </span>
    `;
  }
  if (effMode === "shirt" && cfg.img && size >= 28) {
    const shirtEyesSvg = mood === "asleep"
      ? `<g class="orb-eyes-g"><path class="orb-eye-sleep" d="M 10 17 Q 14.5 22 19 17"/><path class="orb-eye-sleep" d="M 29 17 Q 33.5 22 38 17"/></g>`
      : `<g class="orb-eyes-g"><ellipse class="orb-eye orb-eye-l" cx="15" cy="17" rx="3.8" ry="6.2"/><ellipse class="orb-eye orb-eye-r" cx="33" cy="17" rx="3.8" ry="6.2"/></g>`;
    return `
      <span class="orb orb-tshirt" data-color="${esc(cfg.color)}" data-mood="${esc(mood)}"${away ? " data-away" : ""} style="--orb-sz:${size}px;--orb-delay:-${delay}">
        <span class="orb-ring" aria-hidden="true"></span>
        <span class="orb-body">
          <svg class="orb-face" viewBox="0 0 48 32" aria-hidden="true">${shirtEyesSvg}</svg>
          <span class="orb-shirt-layer" aria-hidden="true">
            <svg class="orb-shirt-svg" viewBox="0 0 100 58" preserveAspectRatio="none">
              <path d="M 0,10 Q 16,4 32,2 Q 50,15 68,2 Q 84,4 100,10 L 100,58 L 0,58 Z" fill="var(--orb-shirt-bg)"/>
              <path d="M 0,10 Q 16,4 32,2 Q 50,15 68,2 Q 84,4 100,10" fill="none" stroke="var(--orb-shirt-rim)" stroke-width="2.5"/>
            </svg>
            <span class="orb-shirt-logo"><img src="${esc(cfg.img)}" alt=""></span>
          </span>
        </span>
      </span>
    `;
  }
  const eyesSvg = mood === "asleep"
    ? `<g class="orb-eyes-g"><path class="orb-eye-sleep" d="M 10 21 Q 14.5 25.5 19 21"/><path class="orb-eye-sleep" d="M 29 21 Q 33.5 25.5 38 21"/></g>`
    : `<g class="orb-eyes-g"><ellipse class="orb-eye orb-eye-l" cx="15" cy="21" rx="3.4" ry="5.6"/><ellipse class="orb-eye orb-eye-r" cx="33" cy="21" rx="3.4" ry="5.6"/></g>`;
  let badgeHtml = "";
  if (effMode !== "none" && effMode !== "shirt") {
    if (cfg.text) badgeHtml = `<span class="orb-badge"><span class="orb-badge-txt">${esc(cfg.text)}</span></span>`;
    else if (cfg.mark && FLOCK_MAP[cfg.mark]) badgeHtml = `<span class="orb-badge"><svg viewBox="0 0 24 24" aria-hidden="true">${FLOCK_MAP[cfg.mark].svg}</svg></span>`;
    else if (cfg.img) badgeHtml = `<span class="orb-badge"><img src="${esc(cfg.img)}" alt=""></span>`;
  }
  return `
    <span class="orb" data-color="${esc(cfg.color)}" data-mood="${esc(mood)}"${away ? " data-away" : ""} style="--orb-sz:${size}px;--orb-delay:-${delay}">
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

function confirmAction(title, msg, onConfirm, okLabel = "Confirm", tone = "danger") {
  $("#cf-title").textContent = title;
  $("#cf-msg").textContent = msg;
  const dlg = $("#modal-confirm");
  const okBtn = $("#cf-ok");
  const next = okBtn.cloneNode(true);
  next.textContent = okLabel;
  next.className = `btn ${tone}`;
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
  if (persist) localStorage.setItem("theme", state.theme);
  syncThemeColor(state.theme === "dark");
  const ic = icon(state.theme === "dark" ? "sun" : "moon");
  const icSm = icon(state.theme === "dark" ? "sun" : "moon", "sm");
  const b1 = $("#btn-theme"); if (b1) b1.innerHTML = ic;
  const mobTheme = $("#btn-theme-mob"); if (mobTheme) mobTheme.innerHTML = icSm;
}

// ---------- LIVE DATA FETCHING ----------
// Last request wins: a read that left before a click (or before a newer stream event) must never overwrite the
// fresher snapshot with an older state.
let profilesSeq = 0, inboxSeq = 0, runsSeq = 0, agentSeq = 0, threadSeq = 0;

async function refreshProfiles() {
  const seq = ++profilesSeq;
  const [raw, accounts] = await Promise.all([getJson("/api/profiles"), getJson("/api/accounts")]);
  if (seq !== profilesSeq) return;
  state.accounts = accounts;
  state.profiles = raw.filter((p) => !p.parent);
  if (state.screen === "agent" && state.selectedAgent && !state.profiles.some((p) => p.name === state.selectedAgent)) {
    state.screen = "room";
    state.selectedAgent = null;
  }
}

async function refreshInboxData() {
  const seq = ++inboxSeq;
  const [active, waiting, preview] = await Promise.all([
    getJson("/api/tasks?status=active&limit=100"),
    getJson("/api/tasks?status=en_attente&limit=50"),
    getJson("/api/tasks?quiet=0&limit=5"),
  ]);
  if (seq !== inboxSeq) return;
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
  if (f.client) qs.set("client", f.client);
  qs.set("quiet", "0");
  qs.set("recent", "1");
  if (append && state.runs.length) qs.set("before_id", String(state.runs[state.runs.length - 1].id));
  const seq = ++runsSeq;
  state.runsLoading = true;
  try {
    const rows = await getJson(`/api/tasks?${qs.toString()}`);
    if (seq !== runsSeq) return;
    state.runs = append ? [...state.runs, ...rows] : rows;
    state.runsHasMore = rows.length === 30;
  } finally {
    if (seq === runsSeq) state.runsLoading = false;
  }
}

// what changed, without folding back the older ones the person had opened
async function refreshRunsHere() {
  const older = state.runs.slice(30), more = state.runsHasMore;
  await refreshRuns(false);
  if (!older.length) return;
  const top = new Set(state.runs.map((t) => t.id));
  state.runs = [...state.runs, ...older.filter((t) => !top.has(t.id))];
  state.runsHasMore = more;
}

async function refreshAgentTasks(name, append = false) {
  if (!name) return;
  const qs = new URLSearchParams({ identity: name, limit: "30" });
  if (!state.agentShowQuiet) qs.set("quiet", "0");
  if (append && state.agentTasks.length) qs.set("before_id", String(state.agentTasks[state.agentTasks.length - 1].id));
  const seq = ++agentSeq;
  state.agentLoading = true;
  try {
    const rows = await getJson(`/api/tasks?${qs.toString()}`);
    if (seq !== agentSeq || state.selectedAgent !== name) return;
    state.agentTasks = append ? [...state.agentTasks, ...rows] : rows;
    state.agentHasMore = rows.length === 30;
  } finally {
    if (seq === agentSeq) state.agentLoading = false;
  }
}

async function refreshThread(taskId, silent = false) {
  if (!taskId) return;
  const seq = ++threadSeq;
  if (!silent) state.threadLoading = true;
  try {
    const [task, events] = await Promise.all([
      getJson(`/api/tasks/${taskId}`),
      getJson(`/api/tasks/${taskId}/events`).catch(() => []),
    ]);
    if (seq !== threadSeq || state.selectedTaskId !== taskId) return;
    const output = task.output ? await getJson(`/api/tasks/${taskId}/output`).catch(() => null) : null;
    if (seq !== threadSeq || state.selectedTaskId !== taskId) return;
    state.threadTask = task;
    state.threadEvents = Array.isArray(events) ? events : [];
    state.threadOutput = output;
    if (state.optimisticFollowup && state.optimisticFollowup.taskId === taskId) {
      const consignes = state.threadEvents.filter((e) => e.kind === "consigne").length;
      if (consignes > state.optimisticFollowup.prevConsignes) state.optimisticFollowup = null;
    }
  } catch (err) {
    if (seq === threadSeq && !silent) toast(err.message || `Task #${taskId} not found`);
  } finally {
    if (seq === threadSeq) state.threadLoading = false;
  }
}

async function refreshSchedules() {
  state.schedules = await getJson("/api/schedules");
}

async function refreshHealth() {
  state.health = await getJson("/api/health");
  followVersion();
  state.cooldowns = await getJson("/api/cooldowns").catch(() => []);
}

// Browsie was updated while this page was open: the page starts again on the new one, as soon as nothing is being written
const PAGE_V = /[?&]v=(\w+)/.exec(document.querySelector('script[src*="/static/ui.js"]')?.src || "")?.[1] || "";
function followVersion() {
  const v = state.health?.page;
  if (!v || !PAGE_V || v === PAGE_V || sessionStorage.getItem("browsie_page") === v) return;   // once per version, never in a loop
  const writing = isUserEditingStage() || $("dialog[open]") || state.composer.text.trim() || state.composer.files?.length || state.threadReplyText || state.replyFiles?.length
    || Object.values(state.drafts).some((d) => d.text || d.files?.length) || Object.keys(state.settingsDirty).length || state.settingsErase.size || state.showAddEngine || plusBusy() || proxyBusy() || Boolean(state.proxyForm.user || state.proxyForm.pass);
  if (writing) return;
  sessionStorage.setItem("browsie_page", v);
  location.reload();
}

async function refreshUsage() {
  if (state.settingsTab !== "usage") return;
  try { state.usage = await getJson("/api/usage"); } catch { state.usage = state.usage || { failed: true }; }
}

async function refreshSettings() {
  const [all] = await Promise.all([getJson("/api/settings"), refreshUsage()]);
  state.settingsData = all;
}

// The AI a new task starts with: the one chosen, else one installed here, else none (the composer then says to connect one)
function defaultEngine() {
  const here = new Set(state.harnesses.filter((h) => h.installed).map((h) => h.id));
  return chosenAi() || state.engines.find((e) => !e.full && (here.has(e.harness) || e.custom))?.key || "";
}

async function refreshConfig(includeHarnesses = false) {
  const jobs = [
    getJson("/api/config").catch(() => null),
    getJson("/api/engines").catch(() => []),
    getJson("/api/decisions").catch(() => ({ decisions: [], default: "", openrouter: false })),
  ];
  jobs.push(getJson("/api/plus").then((p) => { state.plus = p; plusReopened(); }).catch(() => {}));
  const wantHar = includeHarnesses || !state.harnesses.length;
  if (wantHar) jobs.push(getJson("/api/harnesses").catch(() => []));
  const [cfg, eng, decs, , har] = await Promise.all(jobs);
  if (cfg) state.configData = cfg;
  if (Array.isArray(eng)) {
    state.engines = eng;
    const cur = state.composer.engine;
    const validDyn = cur && (cur.startsWith("openrouter/") || cur.startsWith("opencode/") || cur.startsWith("opencode-go/"));
    if (cur && eng.length && !validDyn && !state.engines.some((e) => e.key === cur)) {
      state.composer.engine = defaultEngine();
      localStorage.setItem("browsie_engine", state.composer.engine);
    }
    if (state.composer.full && !hasMyClaudeVariant(state.composer.engine)) state.composer.full = false;
  }
  state.decisions = Array.isArray(decs?.decisions) ? decs.decisions : [];
  state.decisionDefault = decs?.default || "";
  state.decisionOpenRouter = Boolean(decs?.openrouter);
  if (wantHar && Array.isArray(har) && har.length) {
    state.harnesses = har;
    if (!state.showAddEngine) syncEngBuilderDefaults();
  }
}

let configPollTimer = null;
function pollConfigUntilSynced() {
  clearTimeout(configPollTimer);
  if (state.configData) state.configData = { ...state.configData, pending: true };
  render();
  const delays = [450, 900, 1600, 2600];
  let step = 0;
  const tick = async () => {
    await refreshConfig(false).catch(() => {});
    if (!isUserEditingStage()) render();
    step += 1;
    if (state.configData?.pending && step < delays.length) {
      configPollTimer = setTimeout(tick, delays[step]);
    }
  };
  configPollTimer = setTimeout(tick, delays[0]);
}

async function loadInitial() {
  const list = Promise.all([refreshProfiles(), refreshInboxData(), refreshRuns(false)]).then(() => { state.listed = true; render(); });   // on screen before the slow ones (the models)
  try {
    const [skills, orModels, ocModels] = await Promise.all([
      getJson("/api/skills").catch(() => []),
      getJson("/api/models/openrouter").catch(() => []),
      getJson("/api/models/opencode").catch(() => []),
      list,
      refreshSchedules().then(updateSidebarChrome),
      refreshHealth(),
      refreshSettings().catch(() => {}),
      refreshConfig(true),
    ]);
    state.skills = Array.isArray(skills) ? skills : [];
    state.orModels = Array.isArray(orModels) ? orModels : [];
    state.ocModels = Array.isArray(ocModels) ? ocModels : [];

    const def = defaultEngine();
    // this device keeps its last pick, until the default AI changes: then it follows the new one
    if (def && localStorage.getItem("browsie_engine_default") !== def) {
      localStorage.setItem("browsie_engine_default", def);
      localStorage.removeItem("browsie_engine");
    }
    const savedEng = localStorage.getItem("browsie_engine");
    const validDynamic = savedEng && (savedEng.startsWith("openrouter/") || savedEng.startsWith("opencode/") || savedEng.startsWith("opencode-go/"));
    if (savedEng !== null && (savedEng === "" || state.engines.some((e) => !e.full && e.key === savedEng) || validDynamic)) {
      state.composer.engine = savedEng;
    } else {
      state.composer.engine = def;
    }

    state.loaded = true;
    state.online = true;
    await applyInitialHash(true);
    render();
  } catch (err) {
    state.loaded = state.listed = true;
    state.online = false;
    render();
    toast(`Backend unreachable: ${err.message}`);
  }
}

const liveShotSrc = new Map(); // shotBase -> last successfully preloaded ?t=N URL
let lastSidebarHtml = "";
let lastStageHtml = "";
let pointerDown = false;
let scrollBusyUntil = 0;
let scrollFlushTimer = null;

function isUserEditingStage() {
  const stage = $("#stage");
  const a = document.activeElement;
  if (a && stage && a.closest("#stage") && a.matches("input, textarea")) return true;
  if ($("#stage .picker.open")) return true;
  if (pointerDown) return true;
  if (Date.now() < scrollBusyUntil) return true;
  try {
    const sel = window.getSelection();
    if (sel && !sel.isCollapsed && sel.toString().trim() && stage && sel.anchorNode && stage.contains(sel.anchorNode)) return true;
  } catch { /* noop */ }
  return false;
}

function flushPendingRender() {
  if (state.pendingRender && !isUserEditingStage()) {
    state.pendingRender = false;
    render(false);
  }
}

function refreshLiveShotsInPlace() {
  const imgs = $$("img[data-live-shot]", $("#stage"));
  if (!imgs.length) return;
  state.shotTick += 1;
  const tick = state.shotTick;
  for (const img of imgs) {
    const base = img.dataset.liveShot;
    if (!base) continue;
    const nextUrl = `${base}?t=${tick}`;
    const probe = new Image();
    probe.onload = () => {
      liveShotSrc.set(base, nextUrl);
      if (img.isConnected && img.dataset.liveShot === base) img.src = nextUrl;
    };
    probe.src = nextUrl;
  }
}

function captureThreadScroll() {
  const sc = $("#thread-scroll");
  if (!sc) return null;
  const atBottom = sc.scrollHeight - sc.scrollTop - sc.clientHeight < 96;
  return { top: sc.scrollTop, atBottom };
}

function restoreThreadScroll(snap) {
  const sc = $("#thread-scroll");
  if (!sc) return;
  const sign = state.threadTask?.human?.sign, shown = sign ? `${state.selectedTaskId}:${sign.seen}` : "";
  const other = Boolean(shown && signShown && shown !== signShown && signShown.startsWith(`${state.selectedTaskId}:`));
  signShown = shown || signShown;
  if (other) { dockTurned = performance.now(); toast("The text just changed. Read it, then approve."); }   // never approved on the strength of the one before
  const card = other || (onPhone() && state.threadScrollPin) ? $(".takeover-card", sc) : null;
  if (card && card.offsetHeight > sc.clientHeight - 40) {   // what waits for you is read from its first line, not from its last
    sc.scrollTop += card.getBoundingClientRect().top - sc.getBoundingClientRect().top - 8;
    state.threadScrollPin = false;
  } else if (state.threadScrollPin || (snap && snap.atBottom)) {
    sc.scrollTop = sc.scrollHeight;
    state.threadScrollPin = false;
  } else if (snap) {
    sc.scrollTop = snap.top;
  }
}

function scheduleRender() {
  updateSidebarChrome();
  if (isUserEditingStage()) {
    state.pendingRender = true;
    return;
  }
  state.pendingRender = false;
  render(false);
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
      const jobs = [refreshInboxData(), refreshHealth(), refreshRunsHere()];
      if (state.screen === "agent" && state.selectedAgent) jobs.push(refreshAgentTasks(state.selectedAgent, false));
      if (state.screen === "thread" && state.selectedTaskId) jobs.push(refreshThread(state.selectedTaskId, true));
      Promise.all(jobs).then(scheduleRender).catch(() => {});
    });
    es.addEventListener("schedules", () => { refreshSchedules().then(scheduleRender).catch(() => {}); });
    es.addEventListener("meta", () => {
      refreshConfig(true).then(scheduleRender).catch(() => {});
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
  setInterval(() => {
    if (document.visibilityState === "hidden") return;
    const now = Date.now() / 1000;
    $$("[data-live-elapsed]", $("#stage")).forEach((el) => {
      const start = Number(el.dataset.liveElapsed || 0);
      if (start > 0) el.textContent = dur(Math.max(0, now - start));
    });
  }, 1000);
  setInterval(() => {
    if (document.visibilityState === "hidden") return;
    const liveActive = state.activeTasks.some((t) => effectiveTaskState(t).running) || effectiveTaskState(state.threadTask).running;
    if (liveActive && (state.screen === "new" || state.screen === "thread")) {
      refreshLiveShotsInPlace();
    }
  }, 6000);
  setInterval(() => {
    if (document.visibilityState === "hidden") return;
    refreshHealth().then(() => {
      updateHostLed();
      if (state.screen === "settings" && state.settingsTab === "computer" && !isUserEditingStage()) render(false);
    }).catch(() => { state.online = false; updateHostLed(); });
    if (state.screen === "settings" && !state.showAddEngine && !Object.keys(state.settingsDirty).length && !state.settingsErase.size) {
      Promise.all([refreshSettings(), refreshConfig(false)]).then(() => { if (!isUserEditingStage()) render(false); }).catch(() => {});
    }
  }, 15000);
}

let searchWait = 0;
let ready = null;   // the first load: a request sent before its end waits for it
let lastHistHash = location.hash;

// ---------- NAVIGATION & HASH SYNC ----------
const depth = () => history.state?.depth || 0;   // how many screens of the app are behind this one

// The arrow at the top does what the phone's own « back » does. Opened from an alert, nothing is behind: the home.
function goBack() {
  if (depth()) history.back();
  else openHome(false);
}

// The home of a phone: the request, then every task. No keyboard jumps up: it is opened to read as often as to write.
function openHome(push = true) {
  if (state.screen === "new" && !state.searching && !state.reviewAll && !state.activeAsk) { $("#shell").scrollTo({ top: 0, behavior: "smooth" }); return; }
  if (!push) state.homeTop = 0;
  if (state.activeAsk && !["demandee", "en_cours"].includes(state.activeAsk.status)) state.activeAsk = null;
  stopSearch();
  navigateTo("new", push);
}

function stopSearch() {
  state.searching = false;
  if (!state.runsFilter.q) return;
  state.runsFilter.q = $("#sb-search-input").value = "";
  refreshRuns(false).then(renderConversations).catch(() => {});
}

function syncHash(push = false) {
  let target = "#new";
  if (state.screen === "new" && state.reviewAll) target = "#approve";
  else if (state.screen === "new" && state.searching) target = "#search";
  else if (state.screen === "new") target = state.composer.target && state.composer.target !== "auto" ? `#new/${encodeURIComponent(state.composer.target)}${state.composer.account ? `/${encodeURIComponent(state.composer.account)}` : ""}` : "#new";
  else if (state.screen === "thread" && state.selectedTaskId) target = `#tasks/${state.selectedTaskId}`;
  else if (state.screen === "plans") target = "#scheduled";
  else if (state.screen === "memory") target = "#memory";
  else if (state.screen === "room") target = "#accounts";
  else if (state.screen === "settings") target = `#settings${state.settingsTab ? `/${state.settingsTab}` : ""}`;
  else if (state.screen === "agent" && state.selectedAgent) target = `#agent/${encodeURIComponent(state.selectedAgent)}`;
  lastHistHash = target;
  if (location.hash !== target) {
    try {
      if (push) history.pushState({ depth: depth() + 1 }, "", target);
      else history.replaceState(history.state, "", target);
    } catch { /* noop */ }
  }
}

// No request of one's own yet (the sample is not one): the first screen shows examples
function newHere() {
  return state.loaded && !state.schedules.length && ![...state.activeTasks, ...state.inboxPreview].some((t) => t.launch_engine !== "sample");
}

async function applyInitialHash(fromInitial = false) {
  const h = (location.hash || "")
    .replace(/^#taches(?=$|\/)/, "#tasks")
    .replace(/^#profils$/, "#profiles")
    .replace(/^#reglages$/, "#settings");
  const taskMatch = h.match(/^#tasks\/(\d+)/);
  state.reviewAll = h === "#approve" && onPhone();
  if (h !== "#search" && !taskMatch) stopSearch();   // a task opened from a search goes back to it
  const agentMatch = h.match(/^#agents?\/([^/]+)/);
  const newMatch = h.match(/^#new(?:\/([^/]+)(?:\/([^/]+))?)?$/);
  if (taskMatch) {
    const tid = Number(taskMatch[1]);
    state.screen = "thread";
    state.selectedTaskId = tid;
    state.threadScrollPin = true;
    openDraft(tid);
    await refreshThread(tid, false);
  } else if (newMatch) {
    state.screen = "new";
    if (newMatch[1]) {
      const name = decodeURIComponent(newMatch[1]);
      if (name === "ephemere" || state.profiles.some((p) => p.name === name)) { state.composer.target = name; state.composer.account = newMatch[2] ? decodeURIComponent(newMatch[2]) : ""; }
    }
  } else if (agentMatch) {
    const name = decodeURIComponent(agentMatch[1]);
    if (state.profiles.some((p) => p.name === name)) {
      const changed = state.selectedAgent !== name;
      state.screen = "agent";
      state.selectedAgent = name;
      if (changed) state.agentTasks = [];
      await refreshAgentTasks(name, false);
    }
  } else if (h === "#search") {
    state.screen = "new";
    state.searching = onPhone();
  } else if (h === "#scheduled") {
    state.screen = "plans";
  } else if (h === "#memory") {
    state.screen = "memory";
    await refreshMemory().catch(() => {});
  } else if (h === "#accounts" || h === "#profiles") {
    state.screen = "room";
  } else if (/^#settings(\/|$)/.test(h)) {
    state.screen = "settings";
    state.settingsTab = SET_TABS.find(([id]) => `#settings/${id}` === h)?.[0] || "";
    while (state.setTrail.length && state.setTrail.at(-1) !== state.settingsTab) state.setTrail.pop();
    await (fromInitial ? refreshUsage() : Promise.all([refreshSettings(), refreshConfig(false), refreshHealth()])).catch(() => {});
  } else {
    state.screen = "new";
  }
}

async function navigateTo(screen, push = state.screen !== screen) {
  if (screen !== "new") stopSearch();
  state.reviewAll = false;
  state.screen = screen;
  syncHash(push);
  render();
  if (screen === "memory") { await refreshMemory().catch(() => {}); render(); }
  if (screen === "settings") {
    await Promise.all([refreshSettings(), refreshConfig(false), refreshHealth()]).catch(() => {});
    render();
  }
}

function openNewTask(targetAgent = null) {
  if (targetAgent && (targetAgent === "ephemere" || state.profiles.some((p) => p.name === targetAgent))) {
    state.composer.target = targetAgent;
    state.composer.account = "";
  } else if (!targetAgent) {
    state.composer.target = "auto";
  }
  const push = state.screen !== "new";
  if (state.activeAsk && !["demandee", "en_cours"].includes(state.activeAsk.status)) state.activeAsk = null;   // an old question never hides the box
  state.screen = "new";
  stopSearch();
  if (onPhone()) state.homeTop = 0;
  syncHash(push);
  render();
  $("#comp-input", $("#stage"))?.focus();
}

// Each task keeps what was being written to it
function openDraft(taskId) {
  if (state.replyOf === taskId) return;
  if (state.replyOf) state.drafts[state.replyOf] = { text: state.threadReplyText, files: state.replyFiles };
  const d = state.drafts[taskId];
  state.replyOf = taskId;
  state.threadReplyText = d?.text || "";
  state.replyFiles = d?.files || [];
}

// A reply that did not leave goes back where it was written, before what was typed since
function giveBackReply(taskId, text, files) {
  const open = state.replyOf === taskId, d = open ? { text: state.threadReplyText, files: state.replyFiles } : state.drafts[taskId] || { text: "", files: [] };
  const back = { text: [text, d.text].filter(Boolean).join("\n"), files: [...files, ...d.files] };
  if (open) { state.threadReplyText = back.text; state.replyFiles = back.files; }
  else state.drafts[taskId] = back;
}

async function openThread(taskId, from = null) {
  openDraft(taskId);
  if (from) state.prevScreen = from;
  else if (state.screen !== "thread") state.prevScreen = { screen: state.screen, agent: state.selectedAgent };
  const changed = state.selectedTaskId !== taskId;
  const push = state.screen !== "thread" || changed;
  state.screen = "thread";
  state.selectedTaskId = taskId;
  state.threadScrollPin = true;
  if (changed) {
    state.threadTask = findTaskById(taskId);
    state.threadEvents = [];
    state.threadOutput = null;
    state.optimisticFollowup = null;
  }
  syncHash(push);
  render();
  await refreshThread(taskId, false);
  state.threadScrollPin = true;
  render();
}

async function openAgent(name, tab = "threads") {
  const changed = state.selectedAgent !== name;
  const push = state.screen !== "agent" || changed;
  state.screen = "agent";
  state.selectedAgent = name;
  state.agentTab = tab;
  if (changed) {
    state.agentTasks = [];
    state.agentSiteDraft = "";
    state.agentRenameDraft = "";
  }
  syncHash(push);
  render();
  if (tab === "threads") {
    await refreshAgentTasks(name, false);
    render();
  }
}

function findTaskById(id) {
  return (
    (state.threadTask && state.threadTask.id === id ? state.threadTask : null) ||
    state.activeTasks.find((t) => t.id === id) ||
    state.inboxPreview.find((t) => t.id === id) ||
    state.runs.find((t) => t.id === id) ||
    state.agentTasks.find((t) => t.id === id) ||
    null
  );
}

// ---------- SIDEBAR CHROME ----------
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

function toggleSidebarCollapsed() {
  state.sidebarCollapsed = !state.sidebarCollapsed;
  saveSidebarCollapsed();
  updateSidebarChrome();
}

function updateSidebarChrome() {
  $("#nav-room-count").textContent = fmtCount(state.accounts.length);
  $("#nav-plans-count").textContent = fmtCount(state.schedules.filter((x) => x.enabled).length);
  $("#mob-list-dot").classList.toggle("hidden", !needsTasks().length && !lostSessions().length);
  $("#nav-room").classList.toggle("active", state.screen === "room" || state.screen === "agent");
  $("#nav-plans").classList.toggle("active", state.screen === "plans");
  $("#nav-memory").classList.toggle("active", state.screen === "memory");
  $("#nav-settings").classList.toggle("active", state.screen === "settings");
  updateHostLed();

  const shell = $("#shell");
  // a phone shows one thing at a time: the home (the request, then the tasks), a search, or a conversation on the whole screen
  const chat = state.screen === "thread" || (state.screen === "new" && Boolean(state.activeAsk || state.reviewAll)), home = state.screen === "new" && !chat;
  if (shell.classList.contains("ph-home") && !(home && !state.searching)) { state.homeTop = shell.scrollTop; shell.scrollTop = 0; }
  if (state.screen !== "new" || !onPhone()) state.reviewAll = false;
  shell.classList.toggle("ph-home", home && !state.searching);
  shell.classList.toggle("ph-search", home && state.searching);
  shell.classList.toggle("ph-chat", chat);
  shell.classList.toggle("sidebar-collapsed", state.sidebarCollapsed);
  const toggle = $("#btn-sidebar-toggle");
  if (toggle) {
    const label = state.sidebarCollapsed ? "Expand sidebar" : "Collapse sidebar";
    toggle.setAttribute("aria-expanded", String(!state.sidebarCollapsed));
    toggle.setAttribute("aria-label", label);
    toggle.title = label;
    toggle.innerHTML = icon(state.sidebarCollapsed ? "chevron-right" : "chevron-left", "sm");
  }
  $$("#mob-bar [data-mob]").forEach((b) => {
    const m = b.dataset.mob;
    const isAct = m === "room" ? state.screen === "room" || state.screen === "agent" : m === "settings" ? state.screen === "settings" || state.screen === "memory" : m === state.screen;
    b.classList.toggle("active", isAct);
    if (isAct) b.setAttribute("aria-current", "page"); else b.removeAttribute("aria-current");
  });

  renderConversations();
}

const clientOf = (name) => state.profiles.find((p) => p.name === name)?.client || "";
const clientNames = () => [...new Map(state.profiles.filter((p) => p.desired !== "deleted").map((p) => p.client).filter(Boolean).map((c) => [c.toLowerCase(), c])).values()].sort((a, b) => a.localeCompare(b));

// one word for what the person has to do, at the end of the row
function rowHint(t, eff) {
  if (eff.failed) return "Failed";
  if (!eff.waiting) return eff.running ? "now" : eff.queued ? "next" : t.schedule ? "repeats" : "";
  return { login: "Sign in", captcha: "Check", "2fa": "Code", a_valider: t.human?.sign?.button || t.final_click ? `${t.human?.sign?.button || t.final_click}?` : "Last click", a_verifier: "Read" }[t.status] || "Look";
}

// the same thing in a few words, under the title: a phone has the room for it
function rowSay(t, eff) {
  if (eff.failed) return "It stopped with an error";
  if (eff.running) return t.last_step?.text || startingLine(t);
  if (!eff.waiting) return eff.paused || eff.key === "starting" || eff.stopping ? eff.label : "";
  const press = t.human?.sign?.button || t.final_click;
  return { login: "Sign in, then it goes on", captcha: "Pass the check, then it goes on", "2fa": "Enter the code, then it goes on", a_valider: press ? `Read it, then approve “${press}”` : "Ready: the last click is yours", a_verifier: "Done: read the result" }[t.status] || eff.label;
}

function dayOf(ts) {
  const d = new Date((ts || 0) * 1000), now = new Date();
  const days = Math.round((new Date(now.getFullYear(), now.getMonth(), now.getDate()) - new Date(d.getFullYear(), d.getMonth(), d.getDate())) / 86400000);
  return days <= 0 ? "Today" : days === 1 ? "Yesterday" : days < 7 ? "This week" : days < 31 ? "This month" : "Older";
}

const lostSay = (l) => `${accountOn(l.profile, l.site) || pname(l.profile)} is signed out of ${l.site}`;

function conversationGroups() {
  const q = state.runsFilter.q.trim().toLowerCase(), c = state.runsFilter.client;
  const found = (t) => !q || `${t.goal} ${t.detail || ""} ${t.result || ""} ${pname(t.identity)} ${clientOf(t.identity)}`.toLowerCase().includes(q);
  const mine = (t) => !c || clientOf(t.identity).toLowerCase() === c.toLowerCase();
  const waiting = needsTasks().filter(found);   // never hidden by a client: a signature waiting for another one would be missed
  const working = runningTasks().filter((t) => found(t) && mine(t));
  const top = new Set([...waiting, ...working].map((t) => t.id));
  const groups = [["Waiting for you", waiting], ["In progress", working]];
  const days = new Map();
  for (const t of state.runs) {
    if (top.has(t.id)) continue;
    const day = dayOf(t.updated_at || t.created_at);
    if (!days.has(day)) days.set(day, []);
    days.get(day).push(t);
  }
  return [...groups, ...days].filter(([, list]) => list.length);
}

function renderConversations() {
  const names = clientNames();
  const chips = names.length ? [["", "All"], ...names.map((n) => [n, n])].map(([v, l]) =>
    `<button type="button" class="client-chip${state.runsFilter.client.toLowerCase() === v.toLowerCase() ? " active" : ""}" data-client="${esc(v)}" aria-pressed="${state.runsFilter.client.toLowerCase() === v.toLowerCase()}">${esc(l)}</button>`).join("") : "";
  const box = $("#sb-clients");
  if (box.dataset.html !== chips) {
    const left = box.scrollLeft;
    box.innerHTML = chips; box.dataset.html = chips; box.scrollLeft = left;
  }
  box.hidden = !chips;

  const groups = conversationGroups(), q = state.runsFilter.q.trim(), lost = q ? [] : lostSessions();
  if (lost.length && groups[0]?.[0] !== "Waiting for you") groups.unshift(["Waiting for you", []]);
  let html = groups.map(([name, list]) => `
    <section class="conv-group" aria-label="${esc(name)}">
      <h2 class="conv-day">${esc(name)}</h2>
      ${name === "Waiting for you" ? lost.map((l) => `<button type="button" class="conv-row" data-lost="${esc(l.profile)}" data-site="${esc(l.site)}" title="${esc(lostSay(l))}">
          <span class="live-dot warn"></span><span class="conv-txt"><span class="conv-name">${esc(lostSay(l))}</span><small class="conv-sub warn">Sign in again</small></span><span class="conv-hint warn">Sign in</span>
        </button>`).join("") : ""}
      ${list.map((t) => {
        const eff = effectiveTaskState(t), hint = rowHint(t, eff), says = rowSay(t, eff), open = state.screen === "thread" && state.selectedTaskId === t.id;
        const tone = eff.failed ? "bad" : eff.waiting ? "warn" : eff.running || eff.queued ? "run" : "";
        const who = !state.runsFilter.client && clientOf(t.identity);
        return `<button type="button" class="conv-row${open ? " active" : ""}" data-conv="${t.id}"${open ? ` aria-current="page"` : ""} title="${esc(`${String(t.goal || "").slice(0, 300)}${who ? ` (${who})` : ""}`)}">
          <span class="live-dot ${tone}"${tone ? "" : " hidden"}></span>
          <span class="conv-txt"><span class="conv-name">${esc(titleOf(t))}</span>${says ? `<small class="conv-sub ${tone}">${esc(says)}</small>` : ""}</span>
          ${hint ? `<span class="conv-hint ${tone}">${esc(hint)}</span>` : ""}
        </button>`;
      }).join("")}
    </section>`).join("");
  if (!state.listed) html = `<p class="conv-empty">Connecting...</p>`;
  else if (!groups.length) html = `<p class="conv-empty">${q ? `Nothing matches “${esc(q)}”` : state.runsFilter.client ? `Nothing yet for ${esc(state.runsFilter.client)}` : "What you ask shows up here"}</p>`;
  else if (state.runsHasMore) html += `<button type="button" class="btn ghost sm conv-more" id="btn-conv-more">${state.runsLoading ? "Loading..." : "Show older ones"}</button>`;

  const list = $("#sb-list");
  if (html === lastSidebarHtml) return;
  const top = list.scrollTop, held = document.activeElement?.dataset?.conv;
  lastSidebarHtml = html;
  list.innerHTML = html;
  list.scrollTop = top;
  if (held) list.querySelector(`[data-conv="${held}"]`)?.focus({ preventScroll: true });
}

// ---------- STRUCTURED OUTPUTS & CSV ----------
function fmtOutVal(v, lang = "en-US") {
  if (v === null || v === undefined || v === "") return "";
  if (typeof v === "number") return v.toLocaleString(lang);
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

// What answers comes first and stays in sight; what a heading opens after it is detail, one tap away. A first line too short to
// answer (« Here is what I found. »), or that announces what follows, folds nothing. telegram.py `_lead` cuts at the same place.
function renderAnswer(text, key, whole = false) {
  const src = String(text || "").replace(/\r/g, "").trim(), at = whole || src.includes("```") ? -1 : src.search(/^#{1,4}\s/m);
  const lead = at > 0 ? src.slice(0, at).trim() : "", rest = at > 0 ? src.slice(at).trim() : "";
  const open = (lead || src).split("\n")[0], big = open.replace(/\]\([^)]*\)/g, "]").length <= 220 && !/^(#|[-*+|>]|\d+[.)]|```)/.test(open) ? " lead" : "";
  if (!lead || lead.split(/\s+/).length < 8 || lead.endsWith(":") || rest.split(/\s+/).length < 40) return `<div class="answer${big}">${renderMarkdown(src)}</div>`;
  return `<div class="answer${big}">${renderMarkdown(lead)}</div>
    <details class="more" data-det-key="${esc(key)}"><summary>${icon("chevron-right", "sm")}<span>More details</span></summary>${renderMarkdown(rest)}</details>`;
}

function renderSources(urls) {
  const by = new Map();
  for (const u of urls || []) { try { const h = new URL(u).hostname.replace(/^www\./, ""); if (/^https?:/.test(u) && !by.has(h)) by.set(h, u); } catch { /* not an address */ } }
  if (!by.size) return "";
  return `<div class="sources" aria-label="Sources">${[...by].slice(0, 6).map(([h, u]) => `<a class="source" href="${esc(u)}" target="_blank" rel="noopener">${siteLogo(h)}<span>${esc(h)}</span></a>`).join("")}${by.size > 6 ? `<span class="source-more">+${by.size - 6}</span>` : ""}</div>`;
}

// `said`: the words of the answer are above, so the data adds only what they do not hold. A short text (a date, a price, a name)
// counts as said when all its words are there, a sentence when most of them are.
const outWords = (v) => String(v).toLowerCase().match(/[\p{L}\p{N}]+/gu) || [];
function isTold(v, said) {
  const has = new Set(outWords(said)), w = outWords(v), hit = w.filter((x) => has.has(x)).length;
  return hit >= w.length * (w.length > 8 ? 0.6 : 1);
}
function renderOutput(taskId, o, said = "") {
  if (!o || !o.kind) return "";
  const told = (v) => Boolean(said) && isTold(fmtOutVal(v), said);
  const fUrl = (f) => `/api/files/${taskId}/${encodeURIComponent(f)}`;
  let body = "";
  if (said && o.kind === "value") body = o.label && !told(o.label) ? `<div class="hc-detail">${esc(o.label)}</div>` : "";   // its figure is above the words
  else if (o.kind === "record" && Object.values(o.fields || {}).every(told)) body = "";
  else if (o.kind === "verdict" && told(o.answer) && (o.reasons || []).every(told)) body = "";
  else if (o.kind === "verdict") {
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
    const linkCol = hasUrl
      ? (cols.find((c) => /^(title|listing|name|item|model|product|annonce|sujet)$/i.test(c))
         || cols.find((c) => items.some((r) => typeof r[c] === "string" && r[c].length > 6))
         || cols[0])
      : null;
    body = items.length ? `
      <div class="section-bar">
        <span class="section-meta">${items.length} rows</span>
        <button type="button" class="btn subtle sm" data-export-csv="${taskId}">${icon("download", "sm")} CSV</button>
      </div>
      <div class="out-table-wrap">
        <table class="out-table">
          <thead><tr>${cols.map((c) => `<th>${esc(String(c).charAt(0).toUpperCase() + String(c).slice(1).replace(/_/g, " "))}</th>`).join("")}${hasUrl ? "<th>Link</th>" : ""}</tr></thead>
          <tbody>
            ${items.slice(0, 50).map((r) => `
              <tr>
                ${cols.map((c) => {
                  const val = esc(fmtOutVal(r[c]));
                  if (c === linkCol && r.url && val) {
                    return `<td class="col-link"><a href="${esc(r.url)}" target="_blank" rel="noopener">${val}</a></td>`;
                  }
                  return `<td>${val}</td>`;
                }).join("")}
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
      ${said && told(`${o.done || ""} ${o.ref || ""}`) ? "" : `<div class="out-answer">${esc(o.done || "Action completed")}${o.ref ? ` (${esc(o.ref)})` : ""}</div>`}
      ${o.url ? `<div><a class="btn subtle sm" href="${esc(o.url)}" target="_blank" rel="noopener">${icon("external", "sm")} Open page</a></div>` : ""}
      ${o.file ? `<a href="${esc(fUrl(o.file))}" target="_blank" rel="noopener"><img class="trace-shot" src="${esc(fUrl(o.file))}" alt="Proof"></a>` : ""}
    `;
  }
  return `
    ${body.trim() ? `<div class="out-box">${body}</div>` : ""}
    ${o.missing ? `<div class="hc-detail">Missing: ${esc(o.missing)}</div>` : ""}
    ${renderSources([...(said && o.url && ["value", "record"].includes(o.kind) && !said.includes(o.url) ? [o.url] : []), ...(o.sources || [])])}
  `;
}

// ---------- LIVE PANEL: the task's page or an agent's browser, on the right of the app ----------
const live = { docked: false, frame: null, url: "", task: null, agent: "", takeover: false, ready: false, from: null, wait: 0, park: 0 };
const LIVE_PARK_MS = 60000;      // a hidden window lets a live screen go after this: it streams video even unseen
const LIVE_READY_MS = 9000;      // the take-over page says when it is there; past this, the panel says what to do

export function taskLive(t) {
  const takeover = Boolean(t.takeover_url) && !t.human?.nopage;
  return { url: takeover ? t.takeover_url : t.watch_url || t.vnc_url || `/wake/${encodeURIComponent(t.identity)}`, takeover, task: t.id, agent: t.identity };
}

function liveAttrs(l) {   // a real link: a middle click, or a page the panel cannot hold, opens a tab as before
  return `href="${esc(l.url)}" target="_blank" rel="noopener" data-live="${l.takeover ? "takeover" : "screen"}" data-live-agent="${esc(l.agent)}"${l.task ? ` data-live-task="${l.task}"` : ""}`;
}

const panelFits = () => innerWidth >= 900 && !matchMedia("(pointer: coarse)").matches;   // the take-over page draws the same line

// a browser shows a page inside another only under some conditions: no http inside https, and Neko's login cookie needs the
// same site (the same host, or two names under one domain). Anything else opens a tab.
export function canFrame(url, page) {
  const u = new URL(url, page), p = new URL(page);
  if (p.protocol === "https:" && u.protocol !== "https:") return false;
  const parent = (h) => (/^[\d.]+$|:/.test(h) ? h : h.split(".").slice(1).join("."));
  return u.hostname === p.hostname || (parent(u.hostname).includes(".") && parent(u.hostname) === parent(p.hostname) && !/^[\d.]+$/.test(u.hostname));
}

function frameable(l) {   // the wake page is ours, but it ends on the agent's own screen
  const last = new URL(l.url, location.href).pathname.startsWith("/wake/") ? state.profiles.find((p) => p.name === l.agent)?.vnc_url : "";
  return canFrame(last || l.url, location.href);
}

const watching = (url) => /^\/h\/\d+\/[^/]+\/watch$/.test(new URL(url, location.href).pathname);   // our own page of the agent at work

function lookOfLive(u, agent) {   // the page is on another address: it is told the theme and the agent's colour
  u.searchParams.set("theme", state.theme);
  u.searchParams.set("orb", getProfileOrb(agent || "").color);
}

function followLive(e) {
  const a = e.target.closest?.("a[data-live]");
  if (!a || e.button || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
  const l = { url: a.href, takeover: a.dataset.live === "takeover", task: Number(a.dataset.liveTask) || null, agent: a.dataset.liveAgent };
  if (panelFits() && frameable(l)) { e.preventDefault(); localStorage.setItem("live_side", "1"); openLive(l); return; }
  if ((l.takeover || watching(l.url)) && !panelFits()) {   // a phone: the page takes the whole screen of this tab, its arrow comes back here
    e.preventDefault();
    const u = new URL(l.url, location.href);
    u.searchParams.set("from", "app");
    if (!l.takeover) lookOfLive(u, l.agent);
    location.assign(u.href);
  }
}

function liveFrame() {
  const u = new URL(live.url, location.href);
  if (live.takeover) {
    u.searchParams.set("embed", location.origin);
    u.searchParams.set("theme", state.theme);
    if (!u.searchParams.has("mode")) u.searchParams.set("mode", "pc");
  } else if (watching(u.href)) {
    u.searchParams.set("embed", location.origin);
    lookOfLive(u, live.agent);
  } else if (!/Firefox/.test(navigator.userAgent)) {   // the browser alone, no Neko button (Firefox needs its clipboard one)
    if (u.pathname.startsWith("/wake/")) u.searchParams.set("bare", "1");
    else if (u.searchParams.has("embed")) { u.searchParams.delete("embed"); u.searchParams.set("cast", "1"); }
  }
  if (u.pathname.startsWith("/wake/")) u.searchParams.set("theme", state.theme);
  const f = document.createElement("iframe");
  f.title = live.takeover ? "The page this task is on" : "Live screen";
  f.allow = "clipboard-read *; clipboard-write *; autoplay *; fullscreen *";   // *: the wake page leads to another address
  f.src = u.href;
  f.addEventListener("load", () => { if (!live.takeover) $("#live-wait").hidden = true; f.focus(); });
  return f;
}

function mountLive() {
  live.frame?.remove();
  live.coming = false;
  live.ready = false;
  $("#live-wait").hidden = false;
  $("#live-wait").textContent = "Opening the page...";
  live.frame = liveFrame();
  $("#live-body").append(live.frame);
  clearTimeout(live.wait);
  if (live.takeover) live.wait = setTimeout(() => { if (!live.ready) $("#live-wait").textContent = "The page does not answer yet. Keep waiting, or open it in a new tab with the arrow above."; }, LIVE_READY_MS);
}

// a task on its own browser that is not up yet: what the link holds is the agent's browser, which stays empty the whole task
const notUpYet = (t) => Boolean(t && !t.shared && !t.takeover_url && !t.watch_url && !t.vnc_url);

function openLive(l) {
  const dlg = $("#live");
  Object.assign(live, l, { from: document.activeElement?.closest?.("[data-live]") ? { task: l.task, agent: l.agent } : null });
  setLiveWide(localStorage.getItem("live_wide") === "1");
  $("#live-tab").href = l.url;
  if (!l.takeover && notUpYet(findTaskById(l.task))) {   // watchedOff loads it as soon as it answers
    live.coming = true;
    $("#live-wait").hidden = false;
    $("#live-wait").textContent = "Its browser is opening. The page shows up here in a few seconds.";
    syncLive();
  } else {
    syncLive();
    mountLive();
  }
  live.docked = dockFits() && state.screen === "thread" && l.task === state.selectedTaskId;
  if (dlg.open && dlg.classList.contains("docked") !== live.docked) { dlg.classList.remove("docked"); live.swap = true; dlg.close(); }
  dlg.classList.toggle("docked", live.docked);
  $("#shell").classList.toggle("with-live", live.docked);
  if (!dlg.open) { if (live.docked) dlg.show(); else showModalClean(dlg); }
}

// ---- beside the conversation: a wide screen shows both, and the page of a task at work comes by itself ----
const dockFits = () => innerWidth >= 1200 && panelFits();
const modalOpen = () => $("dialog[open]:not(.docked)");

function dockLive() {   // after each drawing
  const t = state.screen === "thread" && state.threadTask?.id === state.selectedTaskId ? state.threadTask : null;
  if (live.docked && live.url && live.task !== (t?.id ?? state.selectedTaskId) || live.docked && state.screen !== "thread") closeLive();
  if (!t || live.url || !dockFits() || modalOpen() || localStorage.getItem("live_side") === "0" || !effectiveTaskState(t).running) return;
  const l = taskLive(t);
  if (l.takeover || !frameable(l)) return;   // taking over stays a choice: it stops the AI
  openLive(l);
}

function setLiveWide(on) {
  $("#live").classList.toggle("wide", on);
  const b = $("#live-wide");
  b.innerHTML = icon(on ? "shrink" : "expand", "sm");
  b.title = on ? "Back to the side" : "Full window";
  b.setAttribute("aria-label", b.title);
  b.setAttribute("aria-pressed", String(on));
}

// the header follows the task: what to do now, and "Take over" when the AI stops while its screen is being watched
function syncLive() {
  if (!live.url) return;
  const t = live.task ? findTaskById(live.task) : null;
  const eff = t ? effectiveTaskState(t) : null;
  $("#live-orb").innerHTML = renderOrb(getProfileOrb(live.agent), 28, eff ? eff.mood : profileMood(live.agent), `live-${live.agent}`, undercover(t));
  $("#live-title").textContent = t ? titleOf(t) : pname(live.agent);
  $("#live-say").textContent = live.takeover ? t?.human?.todo || "The page this task is on"
    : t ? (eff.waiting ? t.human?.todo || eff.label : eff.running ? "Watch it work, or stop the task to act yourself." : eff.label) : "Its whole browser, with its tabs and address bar";
  setTimeout(watchedOff, 0, t, eff);   // after this drawing: it may close the panel or load another page
  $("#live-take").hidden = live.takeover || !t || !eff.waiting || !taskLive(t).takeover;
}

function closeLive() { const d = $("#live"); if (d.open) d.close(); }

function liveClosed() {
  if (live.swap) { live.swap = false; return; }   // the same page, from beside the conversation to the front or back
  $("#shell").classList.remove("with-live");
  $("#live").classList.remove("docked");
  const from = live.from;
  live.frame?.remove();   // its page lets the tab go (pagehide): the AI, or another device, has it back at once
  clearTimeout(live.wait); clearTimeout(live.park);
  Object.assign(live, { docked: false, frame: null, coming: false, seen: false, url: "", task: null, agent: "", takeover: false, from: null });
  if (from && document.activeElement === document.body) $(`#stage a[data-live]${from.task ? `[data-live-task="${from.task}"]` : ""}`)?.focus();   // the browser gives the focus back itself, unless the list was drawn again meanwhile
}

function liveMessage(e) {   // what the take-over page says to the panel that shows it
  if (!live.frame || e.source !== live.frame.contentWindow || !e.data || !e.data.browsie) return;
  if (e.data.browsie === "ready") { live.ready = true; $("#live-wait").hidden = true; return; }
  if (e.data.browsie === "take") { if (!$("#live-take").hidden) $("#live-take").click(); return; }   // the page itself was pressed, not the button
  if (e.data.browsie === "leave") { $("#live [data-close-dialog]").focus(); return; }
  const id = live.task;
  if (e.data.browsie === "over" || e.data.browsie === "close") {
    closeLive();
    if (e.data.browsie === "over" && e.data.text) toast(String(e.data.text).slice(0, 200));
    if (id && !(state.screen === "new" && e.data.browsie === "over")) openThread(id);
    else refreshInboxData().then(scheduleRender).catch(() => {});
  }
}

const agentAwake = (name) => state.profiles.find((p) => p.name === name)?.observed === "running";

// the screen being watched went off: a task's own copy goes with the task; an agent's browser comes back through its wake page
function watchedOff(t, eff) {
  if (live.takeover || !live.frame && !live.coming) return;
  if (live.task && !t) {   // an ended task leaves the lists of the page: read it once
    const id = live.task;
    if (live.asked !== id) { live.asked = id; apiCall("GET", `/api/tasks/${id}`).then((x) => { if (live.task === id) watchedOff(x, effectiveTaskState(x)); }).catch(() => {}).finally(() => { live.asked = null; }); }
    return;
  }
  if (t && (!t.shared || watching(live.url))) {
    if (!eff.ended && !eff.failed) {
      const l = taskLive(t);
      if (live.coming && !l.takeover && !notUpYet(t)) { live.url = l.url; $("#live-tab").href = l.url; mountLive(); }
      return;
    }
    const id = t.id;
    closeLive();
    toast(`${eff.label}: ${titleOf(t)}`);
    if (state.screen !== "thread" || state.selectedTaskId !== id) openThread(id);
    return;
  }
  if (agentAwake(live.agent)) { live.seen = true; return; }
  if (live.seen) { live.seen = false; live.url = `/wake/${encodeURIComponent(live.agent)}`; mountLive(); }
}

function parkLive() {
  clearTimeout(live.park);
  if (!live.url || live.takeover) return;   // the take-over page stops by itself when hidden
  if (document.hidden) live.park = setTimeout(() => { live.frame?.remove(); live.frame = null; }, LIVE_PARK_MS);
  else if (!live.frame && !live.coming) {   // it may have gone to sleep meanwhile
    const t = live.task ? findTaskById(live.task) : null;
    if (!t || (t.shared && !watching(live.url))) live.url = `/wake/${encodeURIComponent(live.agent)}`;
    live.seen = false;
    mountLive();
  }
}

// ---------- SHARED LIST COMPONENTS (NO INLINE ACCORDIONS: EVERY CLICK OPENS A THREAD) ----------
function renderInboxCard(t) {
  const eff = effectiveTaskState(t);
  const sign = eff.waiting && t.human?.sign;
  const shotName = (sign && sign.shot) || t.last_shot;
  const shotBase = shotName ? `/api/shots/${t.id}/${encodeURIComponent(shotName)}` : "";
  const shotUrl = shotBase ? (liveShotSrc.get(shotBase) || shotBase) : "";
  const liveLink = liveAttrs(taskLive(t));
  const liveStart = (eff.running || eff.key === "starting") ? (t.launch_at || t.updated_at || t.created_at) : 0;
  const btn = sign
    ? renderSignActs(t, liveLink)
    : eff.waiting && t.human?.nopage
    ? `<button type="button" class="btn pri sm" data-open-thread="${t.id}">See the text</button>`
    : eff.waiting && t.needs_human
    ? `<a class="btn pri sm" ${liveLink}>${icon("panel", "sm")} ${t.status === "login" ? "Sign in" : "Take over"}</a>`
    : eff.waiting
      ? `<button type="button" class="btn pri sm" data-open-thread="${t.id}">See the result</button>`
      : eff.failed && plusUsedUp(t)
        ? plusWayOut()
      : canLaunchTask(t, eff)
        ? `<button type="button" class="btn ${eff.failed || eff.paused ? "pri" : "subtle"} sm" data-task-launch="${t.id}">${icon("play", "sm")} ${eff.failed ? "Retry" : eff.key === "paused" ? "Resume" : "Run now"}</button>`
        : eff.running
          ? `<a class="btn subtle sm" ${liveLink}>${icon("monitor", "sm")} Watch live</a>`
          : "";

  return `
    <article class="hcard" data-task-id="${t.id}">
      <div class="hc-top">
        <div class="hc-who">
          ${renderOrb(getProfileOrb(t.identity), 28, eff.mood, `${t.identity}-${t.id}`, undercover(t))}
          <button type="button" class="hc-who-btn" data-go-accounts title="Accounts">${esc([taskAgent(t), taskAccount(t)].filter(Boolean).join(", "))}</button>
          ${t.quiet ? `<span class="state-chip mut">Quiet</span>` : ""}
        </div>
        <div class="hc-meta">
          ${liveStart ? `<span data-live-elapsed="${Math.floor(liveStart)}">${esc(dur(Math.max(0, Date.now() / 1000 - liveStart)))}</span>` : `<span>${esc(ago(t.updated_at || t.created_at))}</span>`}
        </div>
      </div>

      <button type="button" class="hc-open-body" data-open-thread="${t.id}" title="Open this task">
        <span class="hc-goal">${esc(titleOf(t))}</span>
        <span class="hc-detail${eff.failed ? " bad" : ""}">${esc(cardLine(t, eff))}</span>
        ${shotUrl && (eff.running || eff.waiting) ? `
          <span class="shot-frame"><img loading="lazy" src="${esc(shotUrl)}" ${eff.running ? `data-live-shot="${esc(shotBase)}"` : ""} alt="Page this task is on"></span>
        ` : ""}
      </button>

      ${sign ? renderSignBox(t) : ""}
      ${btn ? `<div class="hc-acts">${btn}</div>` : ""}
    </article>
  `;
}

function renderThreadRowList(list, showAgent = true) {
  if (!list.length) return `<p class="hc-detail">No matching tasks.</p>`;
  return `
    <div class="hist-list">
      ${list.map((t) => {
        const eff = effectiveTaskState(t);
        const cleanDetail = ownDetail(t, eff.label);
        const preview = eff.failed && t.launch_error
          ? t.launch_error
          : (eff.running && t.last_step?.text)
            ? t.last_step.text
            : t.result ? plainPreview(cleanResultText(t.result), 110) : cleanDetail;
        return `
          <div class="hist-item">
            <button type="button" class="hist-row" data-open-thread="${t.id}">
              ${renderOrb(getProfileOrb(t.identity), 28, eff.mood, `${t.identity}-${t.id}`, undercover(t))}
              <div class="hist-main">
                <div class="hist-goal" title="${esc(String(t.goal || "").slice(0, 400))}">${esc(titleOf(t))}</div>
                <div class="hist-sub">
                  ${showAgent ? `<span class="hist-agent">${esc(taskAgent(t))}</span>` : ""}
                  <span class="hist-state"><span class="live-dot ${eff.tone}" title="${esc(eff.label)}"></span>${esc(eff.label)}</span>
                  <span>${esc(ago(t.updated_at || t.created_at))}</span>
                  <span>#${t.id}</span>
                  ${t.quiet ? `<span>Quiet</span>` : ""}
                </div>
                ${preview ? `<div class="hist-preview">${esc(preview)}</div>` : ""}
              </div>
              ${icon("chevron-right", "sm")}
            </button>
          </div>
        `;
      }).join("")}
    </div>
  `;
}

// ---------- UNIFIED COMPOSER (NEW TASK OR THREAD FOLLOW-UP) ----------
function composerSearchMatches(q) {
  if (!q) return [];
  const low = q.toLowerCase();
  const out = [];
  const seen = new Set();
  const ocHarness = state.harnesses.find((h) => h.id === "opencode");
  if (ocHarness) {
    for (const p of ocHarness.providers || []) {
      if (p.id !== "opencode-go" && p.id !== "opencode") continue;
      for (const m of p.models || []) {
        const id = `${p.id}/${m.id}`;
        if (seen.has(id)) continue;
        if (id.toLowerCase().includes(low) || (m.label || "").toLowerCase().includes(low)) {
          seen.add(id);
          out.push({ id, label: m.label || m.id, hint: p.label });
          if (out.length >= 8) break;
        }
      }
      if (out.length >= 8) break;
    }
  }
  for (const m of state.orModels) {
    if (seen.has(m.id)) continue;
    if ((m.id || "").toLowerCase().includes(low) || (m.label || "").toLowerCase().includes(low)) {
      seen.add(m.id);
      out.push({ id: m.id, label: cleanLabel(m.label || m.id), hint: "OpenRouter" });
      if (out.length >= 14) break;
    }
  }
  return out;
}

const stillMissing = (it) => (it.missing || []).filter((m) => m !== "which account");   // asked with its own buttons

function renderAskCard() {
  const a = state.activeAsk;
  if (!a) return "";
  const items = a.plan?.items || [];
  const missing = items.flatMap((it) => it.missing || []);
  const asksWho = items.some((it) => (it.choices || []).length);
  return `
    <div class="ask-card">
      <div class="section-bar">
        <strong>${a.status === "prete" ? (asksWho && items.length === 1 ? "Which account?" : "Is this right?") : "Browsie could not read your request"}</strong>
        <button type="button" class="icon-btn" id="btn-ask-close" aria-label="Cancel this request">${icon("x", "sm")}</button>
      </div>
      ${a.status === "erreur" ? `
        <div class="hc-detail">${esc(a.message || "The AI that reads it did not answer.")}</div>
        <div class="hc-acts">
          <button type="button" class="btn pri sm" id="btn-ask-as-written">Start it as I wrote it</button>
          <button type="button" class="btn subtle sm" data-ai-settings>Choose another AI</button>
          <button type="button" class="btn ghost sm" id="btn-ask-edit">Edit it</button>
        </div>` : ""}
      ${a.status === "prete" ? `
        ${items.map((it, i) => `
          <div class="ask-item">
            ${(it.choices || []).length ? "" : `<strong>${esc([pname(it.identity), taskAccount(it)].filter(Boolean).join(", "))}</strong>`}
            <span>${esc(it.shown ?? it.goal ?? "")}</span>
            ${it.cron || it.run_at ? `<span class="section-meta">${esc(it.when)}</span>` : ""}
            ${asked(it.autofinish) ? `<span class="section-meta auto-say">${AUTO_ON}</span>` : ""}
            ${(it.notes || []).map((n) => `<span class="hc-detail">${esc(n.charAt(0).toUpperCase() + n.slice(1))}</span>`).join("")}
            ${(it.choices || []).length ? `
              ${items.length > 1 ? `<strong class="ask-which">Which account?</strong>` : ""}
              <div class="ask-choices">${it.choices.map((c) => `
                <button type="button" class="ask-choice" data-ask-account="${esc(c.identity)}" data-item="${i}">${siteLogo(c.site)}<span>${esc(c.handle || pname(c.identity))}</span><small>${esc(c.site)}${c.handle && c.client ? `, ${esc(c.client)}` : ""}</small></button>`).join("")}
              </div>` : ""}
            ${stillMissing(it).length ? `<span class="hc-detail">Still missing: ${esc(stillMissing(it).join(", "))}</span>` : ""}
          </div>
        `).join("")}
        ${[a.plan?.note, a.message].filter(Boolean).map((x) => `<div class="hc-detail">${esc(x)}</div>`).join("")}
        <div class="hc-acts">
          ${asksWho ? "" : `<button type="button" class="btn pri sm" id="btn-ask-confirm" ${items.length && !missing.length ? "" : "disabled"}>${items.every((it) => it.cron || it.run_at) ? "Plan it" : items.length > 1 ? `Start ${items.length} tasks` : "Start"}</button>`}
          ${!asksWho && items.length && !missing.length && items.every((it) => it.cron) ? `<button type="button" class="btn subtle sm" id="btn-ask-now">Plan it and do it now</button>` : ""}
          <button type="button" class="btn ghost sm" id="btn-ask-edit">Edit it</button>
        </div>
      ` : ""}
    </div>
  `;
}

function renderEnginePicker(currentEngine, disabled = false, disabledTitle = "", openDown = false, quiet = false) {
  const engLabel = currentEngine || localStorage.getItem("browsie_engine") !== null ? shortEngineLabel(currentEngine) : state.loaded ? "Choose an AI" : "Connecting...";
  const engQ = state.engineCatalogSearch.trim();
  const matches = composerSearchMatches(engQ);
  const customFirst = state.engines.filter((e) => !e.full && e.custom);
  const builtIn = state.engines.filter((e) => !e.full && !e.custom);

  return `
    <div class="picker" id="picker-engine">
      <button type="button" class="picker-btn" data-picker-toggle="picker-engine" aria-haspopup="listbox" aria-expanded="false" title="${esc(disabledTitle || "Run with")}" ${disabled ? "disabled" : ""}>
        ${quiet ? "" : icon("cpu", "sm")}<span>${esc(engLabel)}</span>${icon("chevron-down", "sm")}
      </button>
      <div class="picker-menu${openDown ? " down" : ""}" role="listbox" data-keep-open>
        ${(state.orModels.length || state.harnesses.length) ? `<input class="picker-search" id="in-eng-cat-search" value="${esc(state.engineCatalogSearch)}" placeholder="Search models (OpenCode Go, OpenRouter)...">` : ""}
        ${matches.length ? `
          ${matches.map((m) => `
            <button type="button" class="picker-opt${currentEngine === m.id ? " active" : ""}" role="option" data-pick-engine="${esc(m.id)}">
              <span>${esc(m.label)}</span><span class="picker-hint">${esc(m.hint)}</span>
            </button>
          `).join("")}
          <div class="picker-sep"></div>
        ` : ""}
        ${customFirst.length ? `
          ${customFirst.map((e) => `
            <button type="button" class="picker-opt${e.key === currentEngine ? " active" : ""}" role="option" data-pick-engine="${esc(e.key)}" title="${esc(cleanLabel(e.label))}">
              <span>${esc(compactEngineLabel(e.label))}</span><span class="picker-hint">${esc(e.provider || e.harness)}</span>
            </button>
          `).join("")}
          <div class="picker-sep"></div>
        ` : ""}
        ${builtIn.map((e) => `
          <button type="button" class="picker-opt${e.key === currentEngine ? " active" : ""}" role="option" data-pick-engine="${esc(e.key)}" title="${esc(cleanLabel(e.label))}">
            <span>${esc(compactEngineLabel(e.label))}</span><span class="picker-hint">${esc(e.harness)}</span>
          </button>
        `).join("")}
        <div class="picker-sep"></div>
        <button type="button" class="picker-opt${currentEngine === "" ? " active" : ""}" role="option" data-pick-engine="">
          <span>Don't run it yet</span><span class="picker-hint">for the terminal</span>
        </button>
      </div>
    </div>
  `;
}

const sayAccount = (goal, a) => `${a.handle ? `As ${a.handle} on ${a.site}` : `With my ${a.site} account`}: ${goal}`;
const bySite = (a, b) => a.site.localeCompare(b.site) || (a.handle || "~").localeCompare(b.handle || "~");

// ---------- FILES HANDED TO A TASK ----------
// Sent as soon as they are added, so that nothing waits once the words are ready. Two lists: the new request, and the reply
const IMG_FILE = /\.(png|jpe?g|webp|gif|avif|bmp|svg)$/i, FILES_MAX = 20, FILE_MB = 200;
const fileSize = (n) => (n >= 1e6 ? `${(n / 1e6).toFixed(n >= 1e7 ? 0 : 1)} MB` : `${Math.max(1, Math.round(n / 1000))} KB`);
const filesOf = (where) => (where === "reply" ? state.replyFiles : state.composer.files);
const filesRow = `<button type="button" class="picker-opt plus-opt" data-add-files>${icon("clip", "sm")}<span class="picker-name">Add files</span><span class="picker-hint mouse-only">or drop them</span></button>`;

function renderFileChips(where) {
  const list = filesOf(where);
  return list.length ? `<div class="comp-files" aria-label="Files">${list.map((f) => `
    <div class="file-chip${f.error ? " bad" : ""}${f.id ? "" : " going"}" data-file="${f.key}" style="--sent:${f.pct / 100}" title="${esc(f.error || f.name)}">
      ${f.url ? `<img src="${esc(f.url)}" alt="">` : icon("file", "sm")}
      <span class="file-chip-txt"><span class="file-chip-name">${esc(f.name)}</span><span class="file-chip-size">${f.error ? "Not added" : fileSize(f.size)}</span></span>
      <button type="button" class="file-chip-x" data-drop-file="${f.key}" aria-label="Remove ${esc(f.name)}">${icon("x", "sm")}</button>
    </div>`).join("")}</div>` : "";
}

// Under the words they came with. `f.url`: still on this device (just sent); else the task's own file. An SVG of this device opens
// nowhere: opened as a page it would run its scripts here
function renderGiven(list, taskId) {
  return (list || []).length ? `<div class="turn-files">${list.map((f) => {
    const pic = IMG_FILE.test(f.name) && !/\.(svg|bmp)$/i.test(f.name);
    const href = f.url ? (pic ? f.url : "") : (taskId ? `/api/files/${taskId}/${encodeURIComponent(f.name)}` : "");
    const body = pic && href ? `<img src="${esc(href)}" alt="${esc(f.name)}" loading="lazy">` : `${icon("file", "sm")}<span class="file-chip-txt"><span class="file-chip-name">${esc(f.name)}</span><span class="file-chip-size">${fileSize(f.size)}</span></span>`;
    return href ? `<a class="turn-file${pic ? " pic" : ""}" href="${esc(href)}" target="_blank" rel="noopener" title="${esc(f.name)}">${body}</a>` : `<span class="turn-file">${body}</span>`;
  }).join("")}</div>` : "";
}

function drawFiles(where) {   // the list alone: the words being typed and the open menus stay as they are
  const form = $(where === "reply" ? "#thread-reply-form" : "#composer-form", $("#stage"));
  if (!form) return;
  $(".comp-files", form)?.remove();
  form.insertAdjacentHTML("afterbegin", renderFileChips(where));
  form.querySelectorAll("[data-drop-file]").forEach((b) => b.addEventListener("click", () => {
    const list = filesOf(where), i = list.findIndex((f) => f.key === b.dataset.dropFile);
    if (i < 0) return;
    const [f] = list.splice(i, 1);
    f.gone = true;   // taken off on purpose: nothing to say
    f.xhr?.abort();
    if (f.url) URL.revokeObjectURL(f.url);
    if (f.id) apiCall("DELETE", `/api/uploads/${f.id}`).catch(() => {});
    drawFiles(where);
    $("textarea", form)?.focus({ preventScroll: true });
  }));
}

function addFiles(where, picked) {
  const list = filesOf(where);
  for (const file of picked) {
    if (list.length >= FILES_MAX) { toast(`${FILES_MAX} files at most with one message`); break; }
    const f = { key: `f${Date.now().toString(36)}${Math.random().toString(36).slice(2, 7)}`, name: file.name || "image.png", size: file.size, pct: 0, id: "", error: "" };
    if (IMG_FILE.test(f.name)) f.url = URL.createObjectURL(file);
    if (file.size > FILE_MB * 1e6) toast(f.error = `${f.name} is too large: ${FILE_MB} MB at most`);
    else f.done = sendFile(where, f, file);
    list.push(f);
  }
  drawFiles(where);
}

function sendFile(where, f, file) {   // XMLHttpRequest: fetch cannot say how far it is
  return new Promise((end) => {
    const x = f.xhr = new XMLHttpRequest();
    x.open("POST", `/api/uploads?name=${encodeURIComponent(f.name)}`);
    x.setRequestHeader("X-Requested-With", "browsie");
    x.setRequestHeader("Content-Type", "application/octet-stream");
    x.upload.onprogress = (e) => {
      f.pct = e.total ? Math.round((e.loaded / e.total) * 100) : 0;
      document.querySelector(`[data-file="${f.key}"]`)?.style.setProperty("--sent", f.pct / 100);
    };
    x.onloadend = () => {
      let r = null;
      try { r = JSON.parse(x.responseText); } catch { /* not ours */ }
      if (x.status === 201 && r?.id) Object.assign(f, { id: r.id, name: r.name, size: r.size });
      else if (x.status || !f.gone) { f.error = (typeof r?.detail === "string" && r.detail) || `${f.name} was not sent. Remove it and try again`; toast(f.error); }
      f.xhr = null;
      drawFiles(where);
      end();
    };
    x.send(file);
  });
}

// Once all have arrived: their ids, or null when one did not (said on its chip)
async function filesReady(list) {
  const going = () => list.some((f) => !f.id && !f.error);
  if (going()) toast("Sending your files...");
  while (going()) await Promise.all(list.map((f) => f.done));   // one may be added meanwhile
  const bad = list.find((f) => f.error);
  if (bad) { toast(bad.error); return null; }
  return list.map((f) => f.id);
}

function pickFiles(where) {
  const box = document.createElement("input");
  box.type = "file";
  box.multiple = true;
  box.hidden = true;
  box.addEventListener("change", () => { addFiles(where, box.files); box.remove(); });
  box.addEventListener("cancel", () => box.remove());
  document.body.append(box);   // Safari forgets an input that is not in the page
  box.click();
}

function bindFiles(root, where) {
  const form = $(where === "reply" ? "#thread-reply-form" : "#composer-form", root);
  if (!form) return;
  $("[data-add-files]", form)?.addEventListener("click", () => { closeAllPickers(); pickFiles(where); });
  $("textarea", form)?.addEventListener("paste", (e) => {
    const got = [...(e.clipboardData?.files || [])];
    if (!got.length) return;
    e.preventDefault();
    addFiles(where, got);
  });
  if (filesOf(where).length) drawFiles(where);
}

// Dropped anywhere on the page: into the box that is there. Never opened in place of the app
const dropTarget = () => ($("#thread-reply-form") ? "reply" : $("#composer-form") ? "new" : "");
const hasFiles = (e) => [...(e.dataTransfer?.types || [])].includes("Files");
let dragEnd = 0;
window.addEventListener("dragover", (e) => {
  if (!hasFiles(e)) return;
  e.preventDefault();
  const where = dropTarget();
  e.dataTransfer.dropEffect = where ? "copy" : "none";
  $(where === "reply" ? "#thread-reply-form" : "#composer-form")?.classList.toggle("dropping", Boolean(where));
  clearTimeout(dragEnd);
  dragEnd = setTimeout(() => document.querySelector(".composer.dropping")?.classList.remove("dropping"), 180);
});
window.addEventListener("drop", (e) => {
  if (!hasFiles(e)) return;
  e.preventDefault();
  const where = dropTarget();
  if (where) addFiles(where, e.dataTransfer.files);
});

function renderNewTaskComposer(targetProfileName) {
  const isAuto = !targetProfileName && state.composer.target === "auto";
  const undercover = composerUndercover(targetProfileName);
  const others = state.profiles.map((p) => ({ name: p.name, client: p.client, accs: state.accounts.filter((a) => a.identity === p.name) })).filter((p) => p.name !== "ephemere" && (p.accs.length || p.client));
  // one line per account, sites together: the person picks an account, never the browser that holds it
  const picks = others.flatMap((p) => (p.accs.length ? p.accs : [{ identity: p.name, site: "", handle: "", client: p.client }])).sort(bySite);
  const chosen = picks.find((a) => a.identity === state.composer.target && a.site === state.composer.account);
  const targetLabel = isAuto ? "Account: auto" : chosen ? chosen.handle || chosen.site || chosen.client : pname(state.composer.target);
  const placeholder = targetProfileName
    ? `What should ${pname(targetProfileName)} do?`
    : isAuto
      ? picks.length ? globalThis.innerWidth < 700 ? "Ask anything, or type @" : "Ask anything, or type @ to pick an account" : "Say it in your own words"
      : `What should ${pname(state.composer.target)} do?`;

  const decQ = state.decisionCatalogSearch.trim().toLowerCase();
  const filteredDecOr = decQ
    ? state.orModels.filter((m) => (m.id || "").toLowerCase().includes(decQ) || (m.label || "").toLowerCase().includes(decQ)).slice(0, 8)
    : [];

  const c = state.composer, accountable = !targetProfileName && (others.length || !isAuto);
  const activeChips = [];
  if (!targetProfileName && !isAuto) activeChips.push({ key: "account", label: targetLabel, pic: c.target === "ephemere" ? icon("user", "sm") : siteLogo(chosen?.site || targetLabel) });
  if (c.when.kind !== "now") activeChips.push({ key: "when", label: whenSay(c.when), pic: icon("clock", "sm") });
  if (c.full && hasMyClaudeVariant(c.engine)) activeChips.push({ key: "full", label: "My Claude" });
  if (!isAuto && c.decision) activeChips.push({ key: "decision", label: `Clicks: ${shortDecisionLabel(c.decision)}` });
  if (!isAuto && c.egress) activeChips.push({ key: "egress", label: `Undercover: ${undercoverLabel(c.egress)}` });
  if (!isAuto && c.sites.trim()) activeChips.push({ key: "sites", label: `Only on ${c.sites.trim().slice(0, 24)}` });
  if (c.quiet) activeChips.push({ key: "quiet", label: "No phone alert", pic: icon("bell-off", "sm") });
  if (!isAuto && c.shared) activeChips.push({ key: "shared", label: "In its open browser" });

  const go = (panel, pic, label, hint) => `<button type="button" class="picker-opt plus-opt" data-plus-go="${panel}">${icon(pic, "sm")}<span class="picker-name">${label}</span><span class="picker-hint">${hint}</span>${icon("chevron-right", "sm")}</button>`;
  const back = (label) => `<button type="button" class="picker-opt plus-back" data-plus-go="">${icon("chevron-left", "sm")}<span>${label}</span></button>`;
  const mine = hasMyClaudeVariant(c.engine) ? `<button type="button" class="skill-chip${c.full ? " active" : ""}" data-toggle-full-flag>My Claude (full access to this computer)</button>` : "";
  const more = isAuto ? mine && `<div class="hc-acts">${mine}</div>` : `
    <div class="opt-block">
      <span class="opt-lbl">Only on these sites</span>
      <input class="set-input" id="comp-sites" value="${esc(c.sites)}" placeholder="example.com, docs.site">
    </div>
    <div class="opt-block">
      <span class="opt-lbl">Undercover</span>
      <div class="seg-group" role="radiogroup" aria-label="Undercover">
        ${UNDERCOVER.map(([id, lbl]) => `<button type="button" class="seg-btn${undercover === id ? " active" : ""}" role="radio" aria-checked="${undercover === id}" data-pick-egress="${id}">${lbl}</button>`).join("")}
      </div>
      <p class="opt-note">${esc(undercoverNote(undercover))}${undercoverSetup(undercover)}</p>
    </div>
    <div class="opt-block">
      <span class="opt-lbl">Model that picks the clicks</span>
      <div class="seg-group" role="radiogroup" aria-label="Model that picks the clicks">
        <button type="button" class="seg-btn${c.decision === "" ? " active" : ""}" data-pick-decision="">Default (${esc(shortDecisionLabel(state.configData?.use?.click || state.decisionDefault || "jev"))})</button>
        <button type="button" class="seg-btn${c.decision === "jev" ? " active" : ""}" data-pick-decision="jev">Jev</button>
        ${c.decision.startsWith("openrouter/") ? `<button type="button" class="seg-btn active" data-pick-decision="${esc(c.decision)}">${esc(shortDecisionLabel(c.decision))}</button>` : ""}
      </div>
      ${state.decisionOpenRouter && state.orModels.length ? `
        <input class="picker-search" id="in-dec-cat-search" value="${esc(state.decisionCatalogSearch)}" placeholder="Or search an OpenRouter model...">
        ${filteredDecOr.map((m) => `
          <button type="button" class="picker-opt${c.decision === m.id ? " active" : ""}" data-pick-decision="${esc(m.id)}">
            <span>${esc(cleanLabel(m.label || m.id))}</span><span class="picker-hint">OpenRouter</span>
          </button>`).join("")}` : ""}
    </div>
    <div class="hc-acts">
      <button type="button" class="skill-chip${c.shared ? " active" : ""}" data-toggle-shared-flag title="Work in the browser that is already open instead of a throwaway copy">In its open browser</button>
      ${mine}
    </div>`;

  return `
    <div class="composer-inline" data-composer-host>
      ${renderAiNote()}
      <form class="composer composer-home" id="composer-form">
        ${activeChips.length || autoOn(c.autofinish) ? `<div class="comp-chips">
          ${activeChips.map((x) => `<button type="button" class="opt-chip" data-clear-opt="${x.key}" title="Remove ${esc(x.label)}">${x.pic || ""}<span>${esc(x.label)}</span>${icon("x", "sm")}</button>`).join("")}
          ${autoOn(c.autofinish) ? `<button type="button" class="opt-chip warn" data-clear-opt="autofinish" title="${AUTO_NOTE} Tap to be asked first.">${icon("send", "sm")}<span>${AUTO_ON}</span>${icon("x", "sm")}</button>` : ""}
        </div>` : ""}
        <textarea id="comp-input" rows="1" placeholder="${esc(placeholder)}" aria-label="What should Browsie do?">${esc(c.text)}</textarea>
        <div class="picker" id="picker-options">
          <button type="button" class="plus-btn" data-picker-toggle="picker-options" data-plus aria-haspopup="menu" aria-expanded="false" title="Files, account, time and more" aria-label="Files, account, time and more">${icon("plus")}</button>
          <div class="picker-menu plus-menu down" data-keep-open data-panel="${c.panel}">
            <div data-sub="">
              ${filesRow}
              ${accountable ? go("account", "user", "Use an account", "or type @") : ""}
              ${go("when", "clock", "Pick a time", c.when.kind === "now" ? "now" : esc(whenSay(c.when)))}
              <button type="button" class="picker-opt plus-opt" data-toggle-quiet-flag aria-pressed="${!c.quiet}">${icon(c.quiet ? "bell-off" : "bell", "sm")}<span class="picker-name">Alert my phone</span><span class="picker-hint">${c.quiet ? "off" : "on"}</span></button>
              ${autoRow(autoOn(c.autofinish), "data-toggle-auto-flag")}
              ${more ? go("more", "tune", "More", "") : ""}
            </div>
            ${accountable ? `<div data-sub="account" role="listbox" aria-label="Use an account">
              ${back("Use an account")}
              ${picks.length > 6 ? `<input class="picker-search" id="comp-acc-search" placeholder="Search" aria-label="Search an account" autocomplete="off">` : ""}
              <button type="button" class="picker-opt${isAuto ? " active" : ""}" role="option" data-pick-target="auto"><span class="picker-name">Auto</span><span class="picker-hint">Browsie picks, and asks if unsure</span></button>
              <button type="button" class="picker-opt${c.target === "ephemere" ? " active" : ""}" role="option" data-pick-target="ephemere"><span class="picker-name">No account</span><span class="picker-hint">a fresh browser</span></button>
              ${picks.map((a) => accountOption(a, a === chosen)).join("")}
              <p class="opt-note plus-none" hidden>No account matches. Add one in Accounts.</p>
            </div>` : ""}
            <div data-sub="when">
              ${back("Pick a time")}
              <div class="plus-body">${renderWhen(c.when)}</div>
            </div>
            ${more ? `<div data-sub="more">${back("More")}<div class="plus-body">${more}</div></div>` : ""}
          </div>
        </div>
        <span class="comp-gap"></span>
        ${renderEnginePicker(composerEngine(), false, "", true, true)}
        <button type="submit" class="send-btn" aria-label="Send task">${icon("arrow-up", "sm")}</button>
        ${accountable ? `<div class="picker" id="picker-at"><div class="picker-menu down" role="listbox" aria-label="Your accounts"></div></div>` : ""}
      </form>
    </div>
  `;
}

const accountOption = (a, on = false) => `
  <button type="button" class="picker-opt${on ? " active" : ""}" role="option" data-pick-target="${esc(a.identity)}" data-pick-account="${esc(a.site)}" data-find="${esc(`${a.handle} ${a.site} ${a.client || ""}`.toLowerCase())}">
    ${siteLogo(a.site || a.client)}<span class="picker-name">${esc(a.handle || a.site || a.client)}</span><span class="picker-hint">${esc([a.handle && a.site, (a.handle || a.site) && a.client].filter(Boolean).join(", "))}</span>
  </button>`;

// One tap writes the first words: an empty box is the hardest part
const STARTERS = [
  ["edit", "Post something", "Post ", "account"],
  ["search", "Find a good deal", "Find the best price for ", ""],
  ["inbox", "Check my messages", "Read my new messages on ", ""],
  ["clock", "Every morning", "Tell me what is new on ", "morning"],
];
const renderStarters = () => `
  <div class="starters" role="group" aria-label="Start with">
    ${STARTERS.map(([pic, label], i) => `<button type="button" class="starter" data-starter="${i}">${icon(pic, "sm")}${label}</button>`).join("")}
  </div>`;

function renderThreadReplyComposer(t) {
  const eff = effectiveTaskState(t);
  const waiting = eff.waiting;
  const running = t.launch === "en_cours" && eff.running;
  const effectiveEngine = running ? (t.launch_engine || composerEngine()) : composerEngine();
  const placeholder = waiting
    ? (t.human?.sign ? "Yes, or a change..." : t.terminal && t.needs_human ? "A note for your terminal..." : "Tell it what to do...")
    : running
      ? "Say what comes next..."
      : eff.failed
        ? "What should it do differently?"
        : "Reply to continue...";

  return `
    <div class="composer-wrap thread-composer-wrap" data-composer-host>
      <form class="composer composer-compact${state.replyOpen || state.threadReplyText || state.replyFiles.length || autoOn(asked(t.autofinish)) ? "" : " calm"}" id="thread-reply-form">
        <textarea id="thread-reply-input" rows="1" placeholder="${esc(placeholder)}">${esc(state.threadReplyText)}</textarea>
        <div class="comp-bar">
          <div class="comp-opts">
            <div class="picker" id="picker-reply">
              <button type="button" class="plus-btn" data-picker-toggle="picker-reply" aria-haspopup="menu" aria-expanded="false" title="More" aria-label="More">${icon("plus")}</button>
              <div class="picker-menu">${filesRow}${autoRow(autoOn(asked(t.autofinish)), `data-task-auto="${t.id}"`)}</div>
            </div>
            ${autoOn(asked(t.autofinish)) ? `<button type="button" class="opt-chip warn" data-task-auto="${t.id}" title="${AUTO_NOTE} Tap to be asked first.">${icon("send", "sm")}<span>${AUTO_ON}</span>${icon("x", "sm")}</button>` : ""}
            ${renderEnginePicker(effectiveEngine, running, running ? "Engine locked to running turn" : "Run follow-up with", false, true)}
            ${!running && hasMyClaudeVariant(effectiveEngine) ? `
              <button type="button" class="skill-chip${state.composer.full ? " active" : ""}" data-toggle-full-flag aria-pressed="${state.composer.full ? "true" : "false"}" title="Use your own Claude settings, skills, MCP servers, and host files">
                ${state.composer.full ? icon("check", "sm") : ""}
                My Claude
              </button>
            ` : ""}
          </div>
          <button type="submit" class="send-btn" aria-label="${waiting ? t.terminal && t.needs_human ? "Keep for the terminal" : "Hand back to AI" : "Send follow-up"}">${icon("arrow-up", "sm")}</button>
        </div>
      </form>
    </div>
  `;
}

// ---------- SCREEN 2: THE REQUEST (WHAT THE APP OPENS ON) ----------
const EXAMPLES = [
  ["Find a second-hand road bike under 300 euros near Paris", "No account needed"],
  ["Every Monday at 9:00, list the new two-room flats to rent in Lyon", "It comes back by itself"],
  ["Download my latest electricity bill", "You sign in when it asks"],
  ["Prepare a LinkedIn post about my latest project", "You make the last click"],
];

// The AI that does the work, in plain words, only while nobody chose one
function renderAiNote() {
  if (!state.loaded || chosenAi()) return "";
  const found = foundAis(), link = ([name, url]) => `<a href="${url}" target="_blank" rel="noopener">${name}</a>`;
  if (!found.length && defaultEngine()) return "";
  const plus = state.plus?.offered, busy = Boolean(state.configData?.pending) || (plus && plusBusy());
  return `
    <div class="ai-note${state.askAi ? " asked" : ""}" role="status">
      <div>
        <strong>${found.length ? state.askAi ? "Which AI should do it?" : "Browsie works with an AI you already have" : state.askAi ? "Your request is kept. It needs an AI first" : "Browsie needs an AI to work"}</strong>
        <span>${found.length
          ? `Found on this computer: ${esc(found.map((f) => `${f.name} (${f.model})`).join(", "))}.`
          : plus ? `No AI found on this computer. Try the one included: free, no account, no card. ${PLUS_PRIVACY}`
          : `It uses one you already have, and found none on this computer. Install ${link(AI_LINKS.claude)} or ${link(AI_LINKS.opencode)} and sign in to it once: it shows up here.${state.configData?.wsl ? " On Windows, install it inside Linux: open Ubuntu from the Start menu." : state.configData?.mac ? " On a Mac, install it inside Browsie's own Linux: run ~/.browsie/linux in Terminal." : ""}`}</span>
        ${plus && (state.plus.busy || state.plus.error) ? `<span role="status">${esc(state.plus.busy || state.plus.error)}</span>` : found.length && plus ? `<span>The AI included is a free try. ${PLUS_PRIVACY}</span>` : plus ? "" : `<span>${SMALL_IS_ENOUGH}</span>`}
      </div>
      <div class="hc-acts">
        ${found.slice(0, 2).map((f, i) => `<button type="button" class="btn ${i ? "subtle" : "pri"} sm" data-use-ai="${esc(f.key)}"${busy ? " disabled" : ""}>Use ${esc(f.name)}</button>`).join("")}
        ${plus ? `<button type="button" class="btn ${found.length ? "subtle" : "pri"} sm" data-incl="trial"${busy ? " disabled" : ""}>Use the AI included</button>` : ""}
        <button type="button" class="btn ghost sm" data-ai-settings>Other choices</button>
      </div>
    </div>
  `;
}

// The request as it was sent, while it is read: the same place and look as the conversation it opens
function renderAskThread(a) {
  const wait = a.status !== "erreur" && !(a.status === "prete" && !(a.plan?.go && !a.message));
  return `
    <header class="view-head flat">
      <div class="vh-row"><div class="vh-left">
        <button type="button" class="icon-btn thread-back" id="btn-ask-close" aria-label="Cancel this request">${icon("chevron-left")}</button>
        <div><h1 class="vh-title">New task</h1></div>
      </div></div>
    </header>
    <div class="thread-body" data-composer-host>
      <div class="thread-scroll"><div class="thread-inner">
        <div class="turn-user">${renderGiven(a.given)}<div class="turn-user-bubble">${esc(a.shown ?? a.text)}</div></div>
        ${wait ? `
          <div class="working-row" role="status" aria-live="polite">
            ${renderOrb({ color: "tangerine", mode: "none" }, 24, "working", "ask-wk")}
            <div class="working-row-main"><span class="working-row-txt">Reading your request...</span></div>
          </div>` : renderAskCard()}
      </div></div>
    </div>
  `;
}

// Phone: the texts of one browser that are ready to leave, one under the other, then one button for all
function togetherTasks() {
  const plain = needsTasks().filter((t) => t.launch_engine !== "sample" && t.human?.sign && signPlain(t.human.sign));
  return plain.filter((t) => plain.some((x) => x !== t && x.identity === t.identity));
}

function renderReviewAll() {
  const list = togetherTasks();
  return `
    <header class="view-head flat thread-head"><div class="vh-row"><div class="vh-left">
      <button type="button" class="icon-btn thread-back" id="btn-thread-back" aria-label="Back">${icon("chevron-left")}</button>
      <div class="thread-head-info"><h1 class="thread-title">Read, then approve</h1></div>
    </div></div></header>
    <div class="thread-scroll" id="thread-scroll"><div class="thread-inner new-needs">
      ${list.length ? renderNeeds(list) : `<div class="calm-empty"><h3>Nothing left to approve together</h3><p>Your tasks say how it went.</p></div>`}
    </div></div>`;
}

function renderNewThreadScreen() {
  if (state.activeAsk) return renderAskThread(state.activeAsk);
  if (state.reviewAll) return renderReviewAll();
  const isEph = state.composer.target === "ephemere";
  const target = state.composer.target !== "auto" && !isEph ? state.profiles.find((p) => p.name === state.composer.target) : null;
  const orb = target ? getProfileOrb(target.name) : { color: isEph ? "cobalt" : "tangerine", mode: "none" };
  const mood = target && profileMood(target.name) !== "asleep" ? profileMood(target.name) : "idle";   // it listens, even while its browser sleeps
  const examples = newHere() && !target && !isEph;
  const lost = lostSessions().filter((l) => !target || l.profile === target.name);
  const needs = needsTasks().filter((t) => t.launch_engine !== "sample" && (!target || t.identity === target.name));
  // on a phone the list just below says what waits; approving several texts together is a screen of its own
  const together = onPhone() ? togetherTasks() : [], cards = onPhone() ? [] : needs, out = onPhone() ? [] : lost;
  const sample = sampleTask(), going = sample && !effectiveTaskState(sample).ended && !effectiveTaskState(sample).failed;

  return `
    <div class="new-wrap">
      <div class="new-hero${examples || target || isEph ? "" : " known"}">
        <button type="button" class="icon-btn ph-find" data-ph-search aria-label="Search your tasks">${icon("search")}</button>
        ${renderOrb(orb, onPhone() && !examples ? 44 : 64, mood, target ? `new-${target.name}` : isEph ? "new-eph" : "new-auto")}
        <h1>${target?.client ? `Ask ${esc(pname(target.name))}` : isEph ? "Use a throwaway browser" : "What should Browsie do?"}</h1>
        <p>${target && target.notes ? esc(target.notes) : isEph ? "It starts with no saved login and is deleted once the task is done." : `It uses websites for you, in its own browser. You can watch it, and ${autoOn(state.composer.autofinish) ? "it goes all the way by itself" : "you make the last click"}.`}</p>
        ${renderNewTaskComposer(null)}
        ${examples ? `
          <div class="examples" aria-label="Examples">
            ${EXAMPLES.map(([text, hint]) => `<button type="button" class="example" data-example="${esc(text)}"><span>${esc(text)}</span><small>${esc(hint)}</small></button>`).join("")}
          </div>
          <div class="new-sample">
            <span>Just curious? Watch it fill in an order on a demo shop. No AI, no account, nothing is bought.</span>
            <button type="button" class="btn subtle sm" data-sample${state.sampleBusy ? " disabled" : ""}>${going ? "Continue the demo" : "Watch the demo"}</button>
          </div>
        ` : isEph ? "" : renderStarters()}
        ${together.length ? `<button type="button" class="btn subtle sm" data-review-all>${icon("check", "sm")} Read and approve ${together.length} together</button>` : ""}
        ${cards.length || out.length ? `<section class="new-needs" aria-label="Waiting for you">
          <h2 class="section-title">Waiting for you</h2>
          ${out.length ? `<div class="flat-list">${out.map((l) => `<div class="flat-row"><span>${esc(lostSay(l))}</span><button type="button" class="btn subtle sm" data-sign-in="${esc(l.profile)}" data-site="${esc(l.site)}">Sign in</button></div>`).join("")}</div>` : ""}
          ${renderNeeds(cards)}
        </section>` : ""}
      </div>
    </div>
  `;
}

// ---------- SCREEN 3: THREAD VIEW (CHRONOLOGICAL TOP -> BOTTOM CONVERSATION) ----------
const CONSIGNE_HEAD_RX = /^(?:From|De|Depuis)\s+(the back-office|le back-office|backoffice|the take-over page|la page de reprise|Telegram|the terminal|le terminal|schedule|routine|API)\s*/i;

export function parseConsigne(raw) {
  const s = String(raw || "");
  const head = s.match(CONSIGNE_HEAD_RX);
  if (!head) return { text: s, source: "", engine: "" };
  const source = head[1].trim();
  let i = head[0].length;
  let engine = "";
  if (s[i] === "(") {
    let depth = 0;
    const start = i + 1;
    while (i < s.length) {
      if (s[i] === "(") depth += 1;
      else if (s[i] === ")") {
        depth -= 1;
        if (depth === 0) { engine = s.slice(start, i); i += 1; break; }
      }
      i += 1;
    }
  }
  while (i < s.length && /\s/.test(s[i])) i += 1;
  if (s[i] === ":") {
    return { text: s.slice(i + 1).trim(), source, engine: engine.trim() ? shortEngineLabel(engine.trim(), 34) : "" };
  }
  return { text: s, source: "", engine: "" };
}

export function cleanResultText(raw) {
  return String(raw || "")
    .replace(/^\[(?:list|liste|table|tableau|value|valeur|verdict|record|fiche|files|fichiers|action)\]\s*/i, "")
    .replace(/^\d+\s+(?:file\(s\)\s+attached|fichier\(s\)\s+joint\(s\))\s*·\s*/i, "")
    .replace(/^\((?:proposed by the pilot|proposé par le pilote)\)\s*/i, "")
    .trim();
}

const LAUNCH_ERR_RX = /\berror\s*\(code\s+\d+\)|\brun failed\b|\bstopped after\b|\bfailed\b|\busage limit\b/i;

function isLaunchErrorEvent(msg) {
  const first = String(msg || "").trim().split("\n")[0] || "";
  if (/^(?:Requested from|Started on|Follow-up retried)/i.test(first)) return false;
  return LAUNCH_ERR_RX.test(String(msg || ""));
}

function extractLaunchError(events, fallback = "") {
  if (fallback) return fallback;
  let lastAny = "";
  for (let i = (events || []).length - 1; i >= 0; i--) {
    const e = events[i];
    if (e.kind !== "launch") continue;
    const raw = String(e.message || "").trim();
    const lines = raw.split("\n").map((l) => l.trim()).filter(Boolean);
    const cleaned = lines.length > 1
      ? lines.slice(1, 3).join(" · ").slice(0, 280)
      : (lines[0] || "").replace(/\s*·\s*resume in the terminal:.*$/, "").slice(0, 240);
    if (!lastAny) lastAny = cleaned;
    if (isLaunchErrorEvent(raw)) return cleaned;
  }
  return lastAny;
}

// When a task goes undercover (egress.py): the stored values and the words shown for them
const UNDERCOVER = [["home", "Never"], ["backup", "If blocked"], ["auto", "Auto"], ["proxy", "Always"]];
const undercoverLabel = (id) => (UNDERCOVER.find(([k]) => k === id) || ["", "Auto"])[1];
const undercoverDefault = (name) => state.profiles.find((p) => p.name === name)?.egress || state.health?.undercover?.choice || "auto";
const composerUndercover = (agent) => state.composer.egress || undercoverDefault(agent || state.composer.target);

function undercoverNote(id) {
  const has = state.health?.undercover?.proxy !== false;
  if (id === "proxy") return `Sites never see your own internet address, and no account is used.${has ? " If the proxy fails, the task stops." : " It needs a proxy first."}`;
  if (id === "home") return "Sites see your own internet address, and your accounts are signed in.";
  if (!has) return "No proxy yet: every page uses your own internet address, one at a time.";
  return id === "backup" ? "Your own address first. A public page that refuses it is opened undercover, without your accounts."
    : "Your accounts stay on your own address. Public pages are opened undercover, many at the same time, so the task is faster.";
}

const undercoverSetup = (id) => (id !== "home" && state.health?.undercover?.proxy === false ? ` <button type="button" class="link-btn" data-settings-tab="undercover">Set it up</button>` : "");

// « 3 pages with your account, 40 undercover »: nothing to say while no page went undercover
function pagesBySide(t) {
  const away = t.pages_proxy || 0, home = t.pages_home || 0;
  const n = (k) => `${k} ${k === 1 ? "page" : "pages"}`;
  if (!away) return "";
  if (!home) return `${n(away)} undercover`;
  return `${n(home)} ${t.identity === "ephemere" ? "on your own address" : "with your account"}, ${away} undercover`;
}

function formatStepEvent(e, taskId) {
  const ts = e.ts ? new Date(e.ts * 1000).toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit", second: "2-digit" }) : "";
  let msg = e.message || "";
  let shot = "";
  if (e.kind === "status") {
    const [tok, ...rest] = String(msg).trim().split(/\s+/);
    const tail = rest.join(" ");
    if (TASK_LABELS[tok]) msg = tail && tail !== "resumed: new instruction" ? `${TASK_LABELS[tok].label}: ${tail}` : TASK_LABELS[tok].label;
  } else if (e.kind === "read") {
    try {
      const j = JSON.parse(msg);
      if (j && typeof j === "object") {
        if (j.shot) shot = `/api/shots/${taskId}/${encodeURIComponent(j.shot)}`;
        const pages = Array.isArray(j.pages) ? j.pages : [];
        if (pages.length) {
          const hosts = [];
          for (const p of pages) {
            const u = String(p?.url || "");
            const hm = u.match(/^https?:\/\/(?:www\.)?([^/]+)/);
            if (hm && !hosts.includes(hm[1])) hosts.push(hm[1]);
          }
          const sec = j.ms ? ` (${(j.ms / 1000).toFixed(1)}s)` : "";
          msg = `Read ${pages.length} ${pages.length === 1 ? "page" : "pages"}${hosts.length ? ` on ${hosts.slice(0, 2).join(", ")}` : ""}${j.side === "proxy" ? ", undercover" : ""}${sec}`;
        } else {
          msg = j.url || j.error || "Read page";
        }
      }
    } catch { /* raw text */ }
  } else if (e.kind === "jev" || e.kind === "run") {
    try {
      const j = JSON.parse(msg);
      if (j && typeof j === "object") {
        if (j.shot) shot = `/api/shots/${taskId}/${encodeURIComponent(j.shot)}`;
        msg = j.held ? `Stopped before “${j.held}”: the last click is yours` : j.goal || j.url || j.reason || j.status || msg;
      }
    } catch { /* raw text */ }
  } else if (e.kind === "launch") {
    const lines = String(msg).split("\n").map((l) => l.trim()).filter(Boolean);
    let head = (lines[0] || "").replace(/\s*·\s*resume in the terminal:.*$/, "");
    const started = head.match(/^Started on the PC \(([^,)]+),\s*(.+)\)(.*)$/);
    if (started) head = `Started with ${shortEngineLabel(started[2].trim(), 24)}${started[3]}`;
    head = head.replace(/\s*\([^()]{18,}\)/g, "").replace(/:\s+coding,[^:)]+/g, "");
    if (/error \(code \d+\)/i.test(head) && lines[1]) msg = `${head}: ${lines[1]}`;
    else msg = head;
  } else if (e.kind === "note") {
    if (String(msg).startsWith("Terminal:")) msg = "Ran command in task terminal";
    else msg = String(msg).split("\n")[0];
  }
  return { ts, msg: String(msg).slice(0, 220), shot };
}

function buildThreadTurns(t, events) {
  const given = (id) => (t.given || []).filter((g) => (g.event || 0) === id);
  const turns = [{ userText: t.goal, given: given(0), userTs: t.created_at, engineLabel: "", isInitial: true, steps: [], results: [], hasShot: false }];
  let cur = turns[0];
  for (const e of events || []) {
    if (e.kind === "consigne") {
      const parsed = parseConsigne(e.message || "");
      cur = { userText: parsed.text, given: given(e.id), userTs: e.ts || 0, engineLabel: parsed.engine, isInitial: false, steps: [], results: [], hasShot: false };
      turns.push(cur);
    } else if (e.kind === "result") {
      const cleaned = cleanResultText(e.message || "");
      if (cleaned) cur.results.push({ text: cleaned, ts: e.ts || 0 });
    } else if (e.kind !== "session" && e.kind !== "sync") {
      cur.steps.push(e);
      if ((e.kind === "jev" || e.kind === "read") && String(e.message || "").includes('"shot"')) cur.hasShot = true;
    }
  }
  const cleanFinal = cleanResultText(t.result || "");
  if (cleanFinal) {
    // Only inject t.result if NO turn produced a result yet, OR replace truncated last result event with full t.result
    let lastResIdx = -1;
    for (let i = turns.length - 1; i >= 0; i--) {
      if (turns[i].results.length) { lastResIdx = i; break; }
    }
    if (lastResIdx === -1) {
      turns[0].results.push({ text: cleanFinal, ts: t.updated_at || 0 });
    } else {
      const target = turns[lastResIdx];
      const latest = target.results[target.results.length - 1];
      if (latest.text !== cleanFinal) {
        const prefix = latest.text.slice(0, 80);
        if (prefix && cleanFinal.startsWith(prefix)) latest.text = cleanFinal;
        else if (turns.length === 1) target.results.push({ text: cleanFinal, ts: t.updated_at || 0 });
      }
    }
  }
  if (state.optimisticFollowup && state.optimisticFollowup.taskId === t.id) {
    turns.push({ userText: state.optimisticFollowup.text, given: state.optimisticFollowup.given, userTs: state.optimisticFollowup.ts, engineLabel: "", isInitial: false, steps: [], results: [], hasShot: false, pending: true });
  }
  return turns;
}

function renderThreadScreen() {
  const t = state.threadTask;
  if (!t) {
    return `
      <header class="view-head flat thread-head">
        <div class="vh-row">
          <div class="vh-left">
            <button type="button" class="icon-btn thread-back" id="btn-thread-back" aria-label="Back">${icon("chevron-left")}</button>
            <div><h1 class="vh-title">Task #${state.selectedTaskId || ""}</h1></div>
          </div>
        </div>
      </header>
      <div class="thread-scroll"><div class="thread-inner"><div class="calm-strip"><span>${state.threadLoading ? "Loading..." : "Task not found."}</span></div></div></div>
    `;
  }

  const eff = effectiveTaskState(t);
  const waiting = eff.waiting;
  const isEnded = eff.ended;
  const isActive = eff.running || eff.queued || waiting;
  const liveLink = liveAttrs(taskLive(t));
  const shotBase = t.last_shot ? `/api/shots/${t.id}/${encodeURIComponent(t.last_shot)}` : "";
  const shotUrl = shotBase ? (liveShotSrc.get(shotBase) || shotBase) : "";
  const canLaunch = canLaunchTask(t, eff);
  const turns = buildThreadTurns(t, state.threadEvents);
  let lastResultTurnIdx = -1;
  for (let i = turns.length - 1; i >= 0; i--) {
    if (turns[i].results.length) { lastResultTurnIdx = i; break; }
  }
  const outputTurnIdx = lastResultTurnIdx >= 0 ? lastResultTurnIdx : turns.length - 1;

  const fUrl = (f) => `/api/files/${t.id}/${encodeURIComponent(f)}`;
  const usedFiles = new Set([state.threadOutput?.file, ...((state.threadOutput?.items || []).map((i) => i.file))].filter(Boolean));
  const extraFiles = (t.files || []).filter((f) => !usedFiles.has(f));

  // a finished task ends on its receipt: result, proof, files, time and cost in one place
  const receiptIdx = eff.ended && t.status === "termine" && outputTurnIdx === turns.length - 1 ? outputTurnIdx : -1;
  const pagesLine = pagesBySide(t);
  const spent = [t.duration_s ? dur(t.duration_s) : "", t.cost_usd > 0 ? usd(t.cost_usd) : ""].filter(Boolean);
  const inCard = waiting || eff.failed || eff.paused || eff.key === "paused_limit";   // the card below holds the buttons
  const hasPage = t.needs_human && !t.human?.nopage;   // a task set with --no-page has only a text to use
  const phone = onPhone();
  const headMeta = [`#${t.id}`];
  if (!isEnded && t.cost_usd > 0) headMeta.push(usd(t.cost_usd));

  const initOpts = [];
  if (Array.isArray(t.sites) && t.sites.length) initOpts.push(`Sites: ${t.sites.join(", ")}`);
  if (t.egress && t.egress !== "auto") initOpts.push(`Undercover: ${undercoverLabel(t.egress)}`);
  if (t.decision_engine) initOpts.push(`Clicks: ${shortDecisionLabel(t.decision_engine)}`);
  if (t.quiet) initOpts.push("Quiet");

  const lastTurn = turns[turns.length - 1];
  const lastTurnStepRows = lastTurn ? lastTurn.steps.map((e) => formatStepEvent(e, t.id)) : [];
  const runStart = Math.max(t.launch_at || 0, lastTurn?.userTs || 0) || t.updated_at || t.created_at;
  const errReason = eff.failed ? extractLaunchError(state.threadEvents, t.launch_error) : "";
  const lastSaid = lastTurnStepRows.filter((r) => !/^Internet exit/.test(r.msg)).pop();   // which way it goes out is a detail: it stays in the steps
  const liveStepLine = lastSaid
    ? lastSaid.msg
    : (lastTurn && !lastTurn.isInitial ? (t.terminal ? "Your note is kept for your terminal." : "Your instruction is waiting for the AI...") : (t.last_step?.text || (eff.running ? startingLine(t) : "")));
  const workingTitle = eff.queued
    ? (t.launch_waiting_until ? `Paused until ${t.launch_waiting_until}` : "Starting...")
    : "Working...";

  return `
    <header class="view-head flat thread-head">
      <div class="vh-row">
        <div class="vh-left">
          <button type="button" class="icon-btn thread-back" id="btn-thread-back" aria-label="Back">${icon("chevron-left")}</button>
          ${renderOrb(getProfileOrb(t.identity), 22, eff.mood, `th-${t.identity}-${t.id}`, undercover(t))}
          <div class="thread-head-info">
            <h1 class="thread-title" title="${esc(String(t.goal || "").slice(0, 400))}">${esc(titleOf(t))}</h1>
            <div class="thread-head-who">
              ${receiptIdx < 0 ? `<span class="state-chip ${eff.tone}"><span class="live-dot ${eff.tone}"></span>${esc(eff.label)}</span>` : ""}
              ${phone ? `<span class="hc-who-btn">${esc([taskAgent(t), taskAccount(t)].filter(Boolean).join(", "))}</span>` : `<button type="button" class="hc-who-btn" data-go-accounts title="Accounts">${esc([taskAgent(t), taskAccount(t)].filter(Boolean).join(", "))}</button>`}
              <span class="thread-head-meta">${esc(headMeta.join(" · "))}</span>
            </div>
          </div>
        </div>
        ${phone ? `<div class="vh-right">
          ${eff.running || t.status === "a_verifier" ? `<a class="btn subtle sm" ${liveLink}>${icon("monitor", "sm")} Watch</a>` : ""}
          ${canLaunch && !inCard ? `<button type="button" class="btn pri sm" data-task-launch="${t.id}">${icon("play", "sm")} Run now</button>` : ""}
          <div class="picker" id="picker-task">
            <button type="button" class="icon-btn" data-picker-toggle="picker-task" aria-haspopup="menu" aria-expanded="false" aria-label="More about this task">${icon("dots")}</button>
            <div class="picker-menu down">
              <p class="ph-menu-note">${[`Task ${headMeta.join(", ")}`, t.created_by && byLabel(t.created_by) !== "Back-office" ? t.connected?.name || byLabel(t.created_by) : "", ...initOpts].filter(Boolean).map(esc).join("<br>")}</p>
              ${!isEnded && !t.wish ? `<button type="button" class="picker-opt plus-opt" data-task-stop="${t.id}">${icon("square", "sm")}<span class="picker-name">Stop this task</span></button>` : ""}
              ${t.session ? `<button type="button" class="picker-opt plus-opt" data-copy-cli="${esc(t.session)}">${icon("copy", "sm")}<span class="picker-name">Copy the terminal command</span></button>` : ""}
              ${isEnded && t.wish !== "delete" ? `<button type="button" class="picker-opt plus-opt bad" data-task-delete="${t.id}">${icon("trash", "sm")}<span class="picker-name">Delete this task</span></button>` : ""}
            </div>
          </div>
        </div>` : `<div class="vh-right">
          ${eff.running || t.status === "a_verifier" ? `<a class="btn subtle sm watch-btn" ${liveLink} aria-label="Watch live">${icon("monitor", "sm")} <span class="btn-lbl">Watch live</span></a>` : ""}
          ${canLaunch && !inCard ? `<button type="button" class="btn pri sm" data-task-launch="${t.id}">${icon("play", "sm")} Run now</button>` : ""}
          ${!isEnded && !t.wish && (waiting || !inCard) ? `<button type="button" class="btn ghost sm" data-task-stop="${t.id}" aria-label="Stop">${icon("square", "sm")} <span class="btn-lbl">Stop</span></button>` : ""}
          ${t.session ? `<button type="button" class="icon-btn" data-copy-cli="${esc(t.session)}" title="Copy the command that reopens this session in a terminal" aria-label="Copy session command">${icon("copy", "sm")}</button>` : ""}
          ${isEnded && t.wish !== "delete" ? `<button type="button" class="icon-btn" data-task-delete="${t.id}" title="Delete task" aria-label="Delete task">${icon("trash", "sm")}</button>` : ""}
        </div>`}
      </div>
    </header>

    <div class="thread-body">
    <div class="thread-scroll" id="thread-scroll">
      <div class="thread-inner">
        ${turns.map((turn, idx) => {
          const isLast = idx === turns.length - 1;
          const isOutTurn = idx === outputTurnIdx;
          const stepRows = turn.steps.map((e) => formatStepEvent(e, t.id));
          const lastStepMsg = stepRows.filter((r) => !/^Internet exit/.test(r.msg)).pop()?.msg || "";
          const isReceipt = idx === receiptIdx;
          const showShotHere = isLast && shotUrl && (turn.hasShot || turn.isInitial) && (eff.running || waiting || isReceipt || (!turn.results.length && !eff.failed));
          const cleanDetail = isLast && !turn.results.length && t.detail && t.detail !== "resumed: new instruction" && !waiting && !eff.failed && !eff.running && !eff.queued && !isEnded ? t.detail : "";
          const showAgentBlock = turn.steps.length > 0 || turn.results.length > 0 || showShotHere || (isOutTurn && (state.threadOutput || extraFiles.length)) || Boolean(cleanDetail) || isReceipt;
          const last = turn.results[turn.results.length - 1], out = isOutTurn ? state.threadOutput : null;
          const foot = [isReceipt ? `Done${spent.length ? ` in ${spent.join(" · ")}` : ""}` : "", stepRows.length ? `${stepRows.length} ${stepRows.length === 1 ? "step" : "steps"}${turn.results.length || isReceipt || !lastStepMsg || (isLast && waiting) ? "" : `, last: ${lastStepMsg}`}` : ""].filter(Boolean).join(" · ");
          const sideLine = pagesLine && isLast ? `<div class="hc-detail">${esc(pagesLine)}</div>` : "";
          // how it went: above while it works, under the answer once there is one
          const steps = !foot ? sideLine : !stepRows.length ? `<div class="run-foot">${isReceipt ? icon("check", "sm") : ""}<span>${esc(foot)}</span></div>` : `
            <details class="steps-disclosure${turn.results.length || isReceipt ? " run-foot" : ""}" data-det-key="steps-${t.id}-${idx}">
              <summary>${isReceipt ? icon("check", "sm") : ""}<span>${esc(foot)}</span>${icon("chevron-right", "sm")}</summary>
              <div class="steps-disclosure-body">
                ${sideLine}
                <div class="trace-list">
                  ${stepRows.slice(-40).map((s) => `
                    <div class="trace-row">
                      <span class="trace-ts">${esc(s.ts)}</span>
                      <div class="trace-msg">
                        <span>${esc(s.msg)}</span>
                        ${s.shot ? `<a href="${esc(s.shot)}" target="_blank" rel="noopener"><img class="trace-shot" loading="lazy" src="${esc(s.shot)}" alt="Step screenshot"></a>` : ""}
                      </div>
                    </div>
                  `).join("")}
                </div>
              </div>
            </details>`;
          const stepsLast = turn.results.length > 0 || isReceipt;
          const agentEngine = turn.engineLabel || (isLast && t.launch_engine ? shortEngineLabel(t.launch_engine) : t.connected?.drives ? t.connected.name : "");

          return `
            <div class="turn-user">
              ${renderGiven(turn.given, t.id)}
              <div class="turn-user-bubble">${esc(turn.userText)}</div>
              <div class="turn-user-meta">
                <span>${turn.pending ? "Sending..." : ago(turn.userTs)}</span>
                ${turn.isInitial && t.created_by && byLabel(t.created_by) !== "Back-office" ? `<span>${esc(t.connected?.name || byLabel(t.created_by))}</span>` : ""}
                ${turn.isInitial && initOpts.length ? `<span>${esc(initOpts.join(", "))}</span>` : ""}
              </div>
            </div>

            ${showAgentBlock ? `
              <div class="turn-agent">
                <div class="turn-agent-head">
                  ${renderOrb(getProfileOrb(t.identity), 26, isLast ? eff.mood : "idle", `ta-${t.id}-${idx}`)}
                  <span class="turn-agent-name">${esc(taskAgent(t))}</span>
                  ${agentEngine ? `<span class="turn-agent-meta">${esc(agentEngine)}</span>` : ""}
                  ${turn.results.length && turn.results[turn.results.length - 1].ts ? `<span class="turn-agent-meta">${esc(ago(turn.results[turn.results.length - 1].ts))}</span>` : ""}
                </div>
                <div class="turn-agent-body">
                  ${stepsLast ? "" : steps}
                  ${turn.results.length > 1 ? `
                    <details class="steps-disclosure" data-det-key="prev-${t.id}-${idx}">
                      <summary>${icon("chevron-right", "sm")}<span>Previous results (${turn.results.length - 1})</span></summary>
                      <div class="steps-disclosure-body">${turn.results.slice(0, -1).map((r) => renderMarkdown(r.text)).join("")}</div>
                    </details>
                  ` : ""}
                  ${isReceipt ? `
                    <section class="receipt" aria-label="Receipt">
                  ` : ""}
                  ${out?.kind === "value" && last ? `<div class="out-val-row"><span class="out-val">${esc(fmtOutVal(out.value, /\d,\d{1,2}(?!\d)/.test(last.text) ? "fr-FR" : "en-US"))}</span>${out.unit ? `<span class="out-unit">${esc(out.unit)}</span>` : ""}</div>` : ""}
                  ${last ? renderAnswer(last.text, `more-${t.id}-${idx}`, t.depth === "fond") : isReceipt ? `<div class="hc-detail">No written result.</div>` : ""}
                  ${cleanDetail ? `<div class="hc-detail">${esc(cleanDetail)}</div>` : ""}
                  ${out ? renderOutput(t.id, out, last?.text || "") : ""}
                  ${isOutTurn && extraFiles.length ? `
                    <div class="out-files">
                      ${isReceipt ? `<div class="section-title">Files</div>` : ""}
                      ${extraFiles.map((f) => `<a class="out-file" href="${esc(fUrl(f))}" target="_blank" rel="noopener" ${IMG_RX.test(f) ? "" : "download"}><div class="out-file-left">${icon("file", "sm")}<span class="out-file-name">${esc(f)}</span></div>${icon("download", "sm")}</a>`).join("")}
                    </div>
                  ` : ""}
                  ${showShotHere ? `
                    <figure class="shot-frame${isReceipt ? ` proof${t.final_click || out?.kind === "action" ? "" : " small"}` : ""}">
                      <a ${eff.running || waiting ? liveLink : `href="${esc(shotBase)}" target="_blank" rel="noopener"`} aria-label="${isReceipt ? "Open the last screenshot" : "Open the page"}">
                        <img loading="lazy" src="${esc(shotUrl)}" ${eff.running ? `data-live-shot="${esc(shotBase)}"` : ""} alt="${isReceipt ? "Page at the end of the task" : "Page this task is on"}">
                      </a>
                      ${isReceipt ? `<figcaption>Page at the end of the task</figcaption>` : ""}
                    </figure>
                  ` : ""}
                  ${isReceipt ? `</section>` : ""}
                  ${stepsLast ? steps : ""}
                </div>
              </div>
            ` : ""}
          `;
        }).join("")}

        ${eff.stopping ? `
          <div class="takeover-card">
            <div class="takeover-head">
              <span class="live-dot mut"></span>
              <span>${esc(eff.label)}</span>
            </div>
            <div class="hc-detail">Waiting for the host to finish this request.</div>
          </div>
        ` : waiting ? `
          <div class="takeover-card">
            <p class="takeover-say">${esc(t.human?.sign ? signAsk(t) : t.status === "a_verifier" ? "Read the result, then tap Done." : t.human?.todo || eff.label)}</p>
            ${t.human?.sign ? `${t.human.sign.shot ? `<div class="shot-frame"><img src="/api/shots/${t.id}/${encodeURIComponent(t.human.sign.shot)}" alt="The page that will be sent"></div>` : ""}${renderSignBox(t)}` : ownDetail(t, eff.label) && ownDetail(t, eff.label) !== t.human?.todo ? `<div class="hc-detail">${esc(ownDetail(t, eff.label))}</div>` : ""}
            ${phone ? "" : `<div class="hc-acts">
              ${t.human?.sign ? renderSignActs(t, liveLink, true) : `${hasPage ? `<a class="btn pri sm" ${liveLink}>${icon("panel", "sm")} ${t.status === "login" ? "Sign in" : "Take over"}</a>` : ""}
              <button type="button" class="btn ${hasPage ? "subtle" : "pri"} sm" data-task-act="${t.status === "a_verifier" || t.status === "a_valider" ? "finish" : "done"}" data-id="${t.id}">${esc(t.human?.done || "Done")}</button>
              ${t.needs_human ? `<button type="button" class="btn ghost sm" data-task-act="ignore" data-id="${t.id}">Skip</button>` : ""}`}
            </div>`}
            ${t.status === "bloque" && state.health?.undercover?.proxy === false ? `<div class="takeover-note">Public pages can also open from another internet address, without your accounts. <button type="button" class="link-btn" data-settings-tab="undercover">Set it up</button></div>` : ""}
            ${t.launch_engine === "sample" ? "" : `<div class="takeover-note">${t.terminal && t.needs_human ? "No AI is started: go on from your terminal. What you write below is kept for it." : t.status === "login" ? t.connected?.drives && !t.connected.here ? `Then go back to ${esc(t.connected.name)} and tell it to continue.` : `${t.connected?.drives ? esc(t.connected.name) : "The AI"} is stopped while you type. After that it goes on with your request by itself.` : "Something to change? Write it below."}</div>`}
          </div>
        ` : eff.failed && !isEnded ? `
          <div class="takeover-card error-card">
            <p class="takeover-say">It stopped with an error.</p>
            ${errReason ? `<div class="error-reason">${esc(errReason)}</div>` : `<div class="hc-detail">The steps above show how far it went.</div>`}
            <div class="hc-acts">
              ${plusUsedUp(t) ? plusWayOut() : ""}
              <button type="button" class="btn ${plusUsedUp(t) ? "subtle" : "pri"} sm" data-task-launch="${t.id}">${icon("play", "sm")} Retry</button>
              <button type="button" class="btn ghost sm" data-task-stop="${t.id}">${icon("square", "sm")} Close task</button>
            </div>
            ${t.launch_engine === "sample" ? "" : `<div class="takeover-note">You can pick another AI below before you retry, or write a new instruction.</div>`}
          </div>
        ` : eff.key === "paused_limit" ? `
          <div class="takeover-card">
            <p class="takeover-say">Usage limit reached. It resumes by itself at ${esc(t.launch_waiting_until || "the next reset")}.</p>
            <div class="hc-detail">To go on now, pick another AI below and tap Run now.</div>
            <div class="hc-acts">
              <button type="button" class="btn pri sm" data-task-launch="${t.id}">${icon("play", "sm")} Run now</button>
              <button type="button" class="btn ghost sm" data-task-stop="${t.id}">${icon("square", "sm")} Stop</button>
            </div>
          </div>
        ` : eff.running || (eff.queued && eff.key !== "waiting_cli") ? `
          <div class="working-row" role="status" aria-live="polite">
            ${renderOrb({ color: getProfileOrb(t.identity).color, mode: "none" }, 24, "working", `wk-${t.id}`, undercover(t))}
            <div class="working-row-main">
              <span class="working-row-txt">${esc(workingTitle)}</span>
              ${liveStepLine ? `<span class="working-row-sub">${esc(liveStepLine)}</span>` : ""}
            </div>
            <span class="working-row-time" data-live-elapsed="${Math.floor(runStart)}">${esc(dur(Math.max(0, Date.now() / 1000 - runStart)))}</span>
          </div>
        ` : eff.paused ? `
          <div class="takeover-card">
            <p class="takeover-say">${t.connected?.drives ? `${esc(t.connected.name)} started this task. Go back to it and tell it to continue.` : "No AI is working on this task. Resume it, or write below what to do next."}</p>
            <div class="hc-acts">
              ${t.connected?.drives && !state.engines.length ? "" : `<button type="button" class="btn ${t.connected?.drives ? "subtle" : "pri"} sm" data-task-launch="${t.id}">${icon("play", "sm")} ${t.connected?.drives ? "Let Browsie finish it" : "Resume"}</button>`}
              <button type="button" class="btn ghost sm" data-task-stop="${t.id}">${icon("square", "sm")} Close task</button>
            </div>
          </div>
        ` : eff.key === "waiting_cli" ? `
          <div class="done-row">
            <span class="live-dot mut"></span>
            <span>Not started yet. Tap Run now.</span>
          </div>
        ` : t.status === "termine" ? (receiptIdx >= 0 ? "" : `
          <div class="done-row">
            <span class="live-dot ok"></span>
            <span>Done${spent.length ? ` · ${esc(spent.join(" · "))}` : ""}</span>
          </div>
        `) : t.status === "echec" ? `
          <div class="done-row bad">
            <span class="live-dot bad"></span>
            <span>${esc([ownDetail(t, "Failed") || "It stopped with an error.", ...spent].join(" · "))}</span>
          </div>
        ` : t.status === "annulee" ? `
          <div class="done-row">
            <span class="live-dot mut"></span>
            <span>${esc([ownDetail(t, "Cancelled") || "You cancelled this task.", ...spent].join(" · "))}</span>
          </div>
        ` : ""}
        ${t.launch_engine === "sample" && isEnded ? `
          <div class="takeover-card">
            <p class="takeover-say">${t.status === "termine" ? "That was a script. Your own tasks are done by your AI, the same way." : t.status === "annulee" ? "You stopped before the last click, so no order was placed." : "The sample did not get to the end."}</p>
            <div class="hc-acts">
              <button type="button" class="btn ${t.status === "termine" ? "pri" : "subtle"} sm" data-go-new>Ask for something of your own</button>
              <button type="button" class="btn ${t.status === "termine" ? "ghost" : "pri"} sm" data-sample>Try again</button>
            </div>
          </div>
        ` : ""}
      </div>
    </div>

    ${phone && waiting && !eff.stopping ? renderDock(t, liveLink, hasPage) : ""}
    ${t.launch_engine === "sample" ? "" : renderThreadReplyComposer(t)}
    </div>
  `;
}

// ---------- SCREEN: ACCOUNTS ----------
const ACCOUNT_STATES = { ok: ["Signed in", "ok"], extra: ["Signed in", "ok"], said: ["Signed in", "ok"], lost: ["Signed out", "warn"], new: ["Not signed in", "mut"], unchecked: ["Not checked", "mut"], leaving: ["Signing out", "mut"] };

const byName = (a, b) => (a.handle || a.site || "~").replace(/^(@|u\/)/, "").localeCompare((b.handle || b.site || "~").replace(/^(@|u\/)/, "")) || bySite(a, b);
const TO_SIGN_IN = ["lost", "new", "unchecked"];   // in that order, then the accounts that work
const stateRank = (a) => { const i = TO_SIGN_IN.indexOf(a.state); return i < 0 ? TO_SIGN_IN.length : i; };
const ACCOUNT_SORTS = { site: ["Site", bySite], name: ["Name", byName], signin: ["To sign in first", (a, b) => stateRank(a) - stateRank(b) || bySite(a, b)] };
const accountSort = () => { const k = localStorage.getItem("accounts_sort"); return Object.hasOwn(ACCOUNT_SORTS, k || "") ? k : "site"; };

function renderRoomScreen() {
  const sort = accountSort();
  const groups = new Map(clientNames().map((n) => [n.toLowerCase(), { name: n, rows: [] }]));
  const mine = { name: "", rows: [] };
  for (const p of state.profiles) {
    if (p.desired === "deleted") continue;
    const g = p.client ? groups.get(p.client.toLowerCase()) : mine;
    const accs = state.accounts.filter((a) => a.identity === p.name);
    g.rows.push(...(accs.length ? accs : p.builtin ? [] : [{ identity: p.name, site: "", handle: "", state: "" }]));
  }
  const n = state.accounts.length;
  return `
    <header class="view-head flat">
      <div class="vh-row">
        <div class="vh-left"><div>
          <h1 class="vh-title">Accounts</h1>
          <div class="vh-sub">${n ? "Two accounts of one site never mix." : "Where Browsie can go signed in"}</div>
        </div></div>
        <div class="vh-right"><button type="button" class="btn pri sm" id="btn-add-account">${icon("plus", "sm")} ${onPhone() ? "Add" : "Add an account"}</button></div>
      </div>
    </header>
    <div class="feed-scroll"><div class="feed-inner">
      ${!n ? `<div class="calm-empty"><h3>No account yet</h3><p>You do not have to add one first. Ask for something, and Browsie opens the sign-in page when a site needs it.</p></div>` : ""}
      ${n > 1 ? `
        <div class="acct-sort"><div class="picker" id="picker-sort">
          <button type="button" class="picker-btn" data-picker-toggle="picker-sort" aria-haspopup="listbox" aria-expanded="false"><span>Sort: ${ACCOUNT_SORTS[sort][0]}</span>${icon("chevron-down", "sm")}</button>
          <div class="picker-menu down" role="listbox" aria-label="Sort the accounts">${Object.entries(ACCOUNT_SORTS).map(([k, [label]]) => `
            <button type="button" class="picker-opt ${k === sort ? "active" : ""}" role="option" aria-selected="${k === sort}" data-sort-accounts="${k}"><span>${label}</span></button>`).join("")}
          </div>
        </div></div>` : ""}
      ${[mine, ...groups.values()].filter((g) => g.rows.length).map((g) => (g.rows.sort(ACCOUNT_SORTS[sort][1]), `
        <section class="set-card">
          ${g.name || groups.size ? `<div class="set-card-head"><h2>${esc(g.name || "Yours")}</h2></div>` : ""}
          <div class="flat-list">${g.rows.map((a) => {
            const [label, tone] = ACCOUNT_STATES[a.state] || ["", ""];
            return `
            <div class="flat-row acct-row">
              ${siteLogo(a.site || pname(a.identity))}
              <div class="flat-row-info">
                <div class="set-row-lbl">${esc(a.handle || a.site || pname(a.identity))}</div>
                <div class="hc-detail">${a.site ? (a.state === "leaving" ? "Done once its browser is up" : a.handle ? `${esc(a.site)}${label ? `<span class="ph acct-say ${tone}">${label}</span>` : ""}` : `<button type="button" class="link-btn" data-name-account="${esc(`${a.identity} ${a.site}`)}">Say which account this is</button>${label ? `<span class="ph acct-say ${tone}">${label}</span>` : ""}`) : "No account yet"}</div>
              </div>
              <div class="acct-acts">
                ${label ? `<span class="state-chip ${tone}">${label}</span>` : ""}
                ${a.site && !["ok", "extra", "said", "leaving"].includes(a.state) ? `<button type="button" class="btn subtle sm" data-sign-in="${esc(a.identity)}" data-site="${esc(a.site)}">${a.state === "lost" ? "Log back in" : "Sign in"}</button>` : ""}
                ${a.site ? `<button type="button" class="icon-btn" data-name-account="${esc(`${a.identity} ${a.site}`)}" title="This account" aria-label="Open ${esc(a.handle || a.site)}">${icon(onPhone() ? "chevron-right" : "tune", "sm")}</button>`
                  : `<button type="button" class="icon-btn" data-jump-agent="${esc(a.identity)}" title="Its settings" aria-label="The settings of ${esc(pname(a.identity))}">${icon(onPhone() ? "chevron-right" : "tune", "sm")}</button>`}
              </div>
            </div>`;
          }).join("")}</div>
        </section>`)).join("")}
    </div></div>`;
}

let accountEdited = null;
const browserUrl = (p) => (!p ? "" : p.observed === "running" && p.desired !== "sleeping" && p.vnc_url ? p.vnc_url : `/wake/${encodeURIComponent(p.name)}`);   // the wake page starts it, then opens its screen
const drawWatch = (on) => { $("#ac-watch").classList.toggle("active", on); $("#ac-watch").setAttribute("aria-pressed", on); };
function openAccount(a = null) {
  accountEdited = a;
  $("#ac-title").textContent = a ? a.handle || a.site : "Add an account";
  $("#ac-site").value = a?.site || "";
  $("#ac-site").disabled = Boolean(a);
  $("#ac-handle").value = a?.handle || "";
  $("#ac-client").value = a?.client || "";   // never guessed from the list being looked at: a wrong label puts two clients in one browser
  $("#ac-clients").innerHTML = clientNames().map((n) => `<option value="${esc(n)}"></option>`).join("");
  const others = a ? state.accounts.filter((x) => x.identity === a.identity && x.site !== a.site).map((x) => x.site) : [];
  $("#ac-note").textContent = others.length ? `The client also applies to ${others.length > 4 ? `${others.slice(0, 3).join(", ")} and ${others.length - 3} more` : others.join(", ")}: they share a browser.` : "A label to find its tasks. Two clients never share a browser.";
  $("#ac-remove").hidden = !a;
  $("#ac-more").hidden = !a;
  if (a) {
    const url = browserUrl(state.profiles.find((p) => p.name === a.identity)), link = $("#ac-screen");
    link.hidden = !url;
    Object.assign(link, { href: url, target: "_blank", rel: "noopener" });
    Object.assign(link.dataset, { live: "screen", liveAgent: a.identity });   // followLive opens it beside the list
    drawWatch(a.watch);
  }
  $("#ac-submit").textContent = a ? "Save" : "Add and sign in";
  showModalClean($("#modal-account"));
  if (!a || !onPhone()) $(a ? "#ac-handle" : "#ac-site").focus();   // an account is opened to look at it: no keyboard over half of it
}

function removeAccount() {
  const a = accountEdited;
  $("#modal-account").close();
  confirmAction(`Remove ${a.handle || a.site}?`, `Browsie signs out of ${a.site} and forgets this account. The account itself stays on the site, and its past tasks stay in the list.`, async () => {
    try {
      await apiCall("DELETE", `/api/accounts/${encodeURIComponent(a.identity)}/${encodeURIComponent(a.site)}`);
      await refreshProfiles();
      render();
      toast(`${a.handle || a.site} is removed`);
    } catch (err) { toast(err.message); }
  }, "Remove");
}

async function saveAccount(e) {
  e.preventDefault();
  const a = accountEdited, handle = $("#ac-handle").value.trim(), client = $("#ac-client").value.trim(), btn = $("#ac-submit");
  btn.disabled = true;
  try {
    if (a) {
      if (handle !== a.handle) await apiCall("PUT", `/api/accounts/${encodeURIComponent(a.identity)}/${encodeURIComponent(a.site)}`, { handle });
      if (client !== a.client) await apiCall("PUT", `/api/profiles/${encodeURIComponent(a.identity)}/client`, { client });
      $("#modal-account").close();
      await refreshProfiles();
      render();
      toast("Saved");
    } else {
      const r = await apiCall("POST", "/api/accounts", { site: $("#ac-site").value.trim(), handle, client });
      $("#modal-account").close();
      await Promise.all([refreshProfiles(), refreshInboxData()]);
      await openThread(r.id, { screen: "room" });
      const t = findTaskById(r.id), l = t && taskLive(t);
      if (l?.takeover && panelFits() && frameable(l)) openLive(l);
    }
  } catch (err) { toast(err.message); } finally { btn.disabled = false; }
}

// ---------- WHEN: ONE CHOICE OF TIME, IN THE REQUEST AND ON A SCHEDULED TASK ----------
const WEEK = [["1", "Mon"], ["2", "Tue"], ["3", "Wed"], ["4", "Thu"], ["5", "Fri"], ["6", "Sat"], ["0", "Sun"]];
const DAY_NAMES = { 0: "Sunday", 1: "Monday", 2: "Tuesday", 3: "Wednesday", 4: "Thursday", 5: "Friday", 6: "Saturday" };
const pad2 = (n) => String(n).padStart(2, "0");
const isoDay = (d) => `${d.getFullYear()}-${pad2(d.getMonth() + 1)}-${pad2(d.getDate())}`;
const whenNew = () => ({ kind: "now", at: "09:00", days: [], dom: 1, date: "" });

function whenOf(r) {
  const w = whenNew();
  if (!r.cron) { const d = new Date(r.run_at * 1000); return { ...w, kind: "once", at: `${pad2(d.getHours())}:${pad2(d.getMinutes())}`, date: isoDay(d) }; }
  const [mi, h, dom, mo, dow] = r.cron.split(/\s+/);
  if (!/^\d+$/.test(mi) || !/^\d+$/.test(h || "") || mo !== "*") return { ...w, kind: "other" };
  w.at = `${pad2(h)}:${pad2(mi)}`;
  if (dom === "*" && dow === "*") return { ...w, kind: "daily" };
  if (dow === "*" && /^\d+$/.test(dom)) return { ...w, kind: "monthly", dom: Number(dom) };
  const days = dow.split(",").flatMap((x) => { const m = x.match(/^(\d)(?:-(\d))?$/); return m ? Array.from({ length: Number(m[2] ?? m[1]) - Number(m[1]) + 1 }, (_, i) => String((Number(m[1]) + i) % 7)) : ["?"]; });
  return dom === "*" && !days.includes("?") ? { ...w, kind: "weekly", days: [...new Set(days)] } : { ...w, kind: "other" };
}

const whenDays = (w) => WEEK.filter(([d]) => w.days.includes(d)).map(([d]) => d);
function whenSay(w) {
  if (w.kind === "daily") return `Every day at ${w.at}`;
  if (w.kind === "weekly") { const d = whenDays(w); return `${d.length === 7 ? "Every day" : d.join() === "1,2,3,4,5" ? "Monday to Friday" : d.map((x) => DAY_NAMES[x].slice(0, 3)).join(", ")} at ${w.at}`; }
  if (w.kind === "monthly") return `Day ${w.dom} of every month at ${w.at}`;
  if (w.kind === "once") return `${new Date(`${w.date}T12:00`).toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short" })} at ${w.at}`;
  return "Now";
}
function whenBody(w) {
  const [h, m] = w.at.split(":").map(Number);
  if (w.kind === "once") return { cron: "", run_at: new Date(`${w.date}T${w.at}`).getTime() / 1000 };
  return { cron: `${m} ${h} ${w.kind === "monthly" ? w.dom : "*"} * ${w.kind === "weekly" ? whenDays(w).join(",") : "*"}` };
}
function whenWrong(w) {
  if (w.kind === "other") return "Pick when first.";
  if (!/^\d\d:\d\d$/.test(w.at)) return "Pick a time.";
  if (w.kind === "weekly" && !w.days.length) return "Pick at least one day.";
  if (w.kind === "once" && !(new Date(`${w.date}T${w.at}`).getTime() > Date.now())) return "This time has passed. Pick a later one.";
  return "";
}

function renderWhen(w, now = true) {
  const kinds = [...(now ? [["now", "Now"]] : []), ["once", "Once"], ["daily", "Daily"], ["weekly", "Weekly"], ["monthly", "Monthly"]];
  return `
    <div class="when" data-when>
      <div class="seg-group" role="radiogroup" aria-label="When">
        ${kinds.map(([id, lbl]) => `<button type="button" class="seg-btn${w.kind === id ? " active" : ""}" role="radio" aria-checked="${w.kind === id}" data-when-kind="${id}">${lbl}</button>`).join("")}
      </div>
      ${w.kind === "weekly" ? `<div class="when-days" role="group" aria-label="Days">${WEEK.map(([d, lbl]) => `<button type="button" class="skill-chip${w.days.includes(d) ? " active" : ""}" aria-pressed="${w.days.includes(d)}" data-when-day="${d}">${lbl}</button>`).join("")}</div>` : ""}
      ${["now", "other"].includes(w.kind) ? "" : `
        <div class="when-at">
          ${w.kind === "once" ? `<label>On <input type="date" class="set-input" data-when-date value="${esc(w.date)}" min="${isoDay(new Date())}"></label>` : ""}
          ${w.kind === "monthly" ? `<label>On day <input type="number" class="set-input" data-when-dom value="${w.dom}" min="1" max="31" inputmode="numeric"></label>` : ""}
          <label>At <input type="time" class="set-input" data-when-at value="${esc(w.at)}"></label>
        </div>
        ${w.kind === "monthly" && w.dom > 28 ? `<p class="opt-note">Months without a day ${w.dom} are skipped.</p>` : ""}`}
    </div>`;
}

function bindWhen(root, w, redraw, typed = () => {}) {
  const box = $("[data-when]", root);
  if (!box) return;
  box.querySelectorAll("[data-when-kind]").forEach((b) => b.addEventListener("click", () => {
    w.kind = b.dataset.whenKind;
    if (w.kind === "once" && !w.date) {   // the next time that hour comes
      const today = isoDay(new Date());
      w.date = new Date(`${today}T${w.at}`).getTime() > Date.now() ? today : isoDay(new Date(Date.now() + 864e5));
    }
    if (w.kind === "weekly" && !w.days.length) w.days = [String(new Date().getDay())];
    redraw();
  }));
  box.querySelectorAll("[data-when-day]").forEach((b) => b.addEventListener("click", () => {
    const d = b.dataset.whenDay;
    w.days = w.days.includes(d) ? w.days.filter((x) => x !== d) : [...w.days, d];
    redraw();
  }));
  const on = (sel, put) => $(sel, box)?.addEventListener("input", (e) => { put(e.target.value); typed(); });   // no redraw: the field keeps its cursor
  on("[data-when-at]", (v) => { w.at = v; });
  on("[data-when-date]", (v) => { w.date = v; });
  on("[data-when-dom]", (v) => { w.dom = Math.min(31, Math.max(1, Math.round(Number(v)) || 1)); });
}

function openWhen(r) {
  const dlg = $("#modal-when"), body = $("#wh-body"), ok = $("#wh-ok"), w = whenOf(r);
  $("#wh-goal").textContent = taskTitle(r.goal);
  $("#wh-note").textContent = w.kind === "other" ? `Today: ${r.when}.` : "";
  const draw = () => { body.innerHTML = renderWhen(w, false); bindWhen(body, w, draw); };
  draw();
  ok.onclick = async () => {
    const wrong = whenWrong(w);
    if (wrong) { toast(wrong); return; }
    ok.disabled = true;
    try {
      await apiCall("PATCH", `/api/schedules/${r.id}`, whenBody(w));
      dlg.close();
      await refreshSchedules();
      render();
      toast(`${whenSay(w)}${r.enabled ? "" : ", still paused"}`);
    } catch (err) { toast(err.message); } finally { ok.disabled = false; }
  };
  showModalClean(dlg);
}

// ---------- SCREEN: WHAT BROWSIE REMEMBERS ----------
async function refreshMemory() { state.memory = await getJson("/api/memory"); }

function renderMemoryScreen() {
  const m = state.memory, q = state.memoryDraft;
  const names = [...new Set([...m.clients, ...m.notes.map((n) => n.client), ...m.sent.map((s) => s.client)].filter(Boolean))].sort((a, b) => a.localeCompare(b));
  const has = m.notes.length || m.sent.length;
  const eraseAll = `<button type="button" class="btn ghost danger sm" id="btn-mem-all">Erase everything</button>`;   // on a phone it is at the end, far from the thumb
  const day = (ts) => new Date(ts * 1000).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
  const erase = (r) => `<button type="button" class="icon-btn" data-mem-erase="${r.id}" title="Erase" aria-label="Erase “${esc(r.text.slice(0, 60))}”">${icon("trash", "sm")}</button>`;
  const group = (name) => {
    const notes = m.notes.filter((n) => n.client === name), sent = m.sent.filter((s) => s.client === name);
    if (!notes.length && !sent.length) return "";
    return `
      <section class="set-card">
        ${names.length ? `<div class="set-card-head"><h2>${esc(name || "Every task")}</h2></div>` : ""}
        ${notes.length ? `<div class="flat-list">${notes.map((n) => `
          <div class="flat-row"><div class="flat-row-info"><div class="mem-text">${esc(n.text)}</div></div>
            <div class="acct-acts"><button type="button" class="btn subtle sm" data-mem-edit="${n.id}">Edit</button>${erase(n)}</div></div>`).join("")}</div>` : ""}
        ${sent.length ? `<details class="mem-sent" data-det-key="mem-${esc(name)}"${notes.length ? "" : " open"}><summary>${icon("chevron-right", "sm")}<span>Already sent (${sent.length})</span></summary>
          <div class="flat-list">${sent.slice(0, 100).map((s) => `
          <div class="flat-row"><div class="flat-row-info"><div class="mem-text">${esc(s.text)}</div><div class="hc-detail">${day(s.at)}</div></div>
            <div class="acct-acts"><button type="button" class="btn ghost sm" data-open-thread="${s.task_id}">Open</button>${erase(s)}</div></div>`).join("")}</div></details>` : ""}
      </section>`;
  };
  return `
    <header class="view-head flat"><div class="vh-row"><div class="vh-left">
      <button type="button" class="icon-btn vh-back" data-mem-back aria-label="Settings">${icon("chevron-left")}</button><div>
      <h1 class="vh-title">Memory</h1>
      <div class="vh-sub">What Browsie keeps in mind for every new task.</div>
    </div></div>${has && !onPhone() ? `<div class="vh-right">${eraseAll}</div>` : ""}</div></header>
    <div class="feed-scroll"><div class="feed-inner">
      <form class="mem-add" id="form-memory">
        <input class="set-input" id="mem-text" maxlength="400" value="${esc(q.text)}" placeholder="Never use an emoji in a post" aria-label="Something to remember" autocomplete="off">
        ${names.length ? `<div class="picker" id="picker-mem">
          <button type="button" class="picker-btn" data-picker-toggle="picker-mem" aria-haspopup="listbox" aria-expanded="false"><span>${q.client ? `For ${esc(q.client)}` : "For every task"}</span>${icon("chevron-down", "sm")}</button>
          <div class="picker-menu down" role="listbox" aria-label="For which client">${["", ...names].map((n) => `
            <button type="button" class="picker-opt ${n === q.client ? "active" : ""}" role="option" aria-selected="${n === q.client}" data-mem-client="${esc(n)}"><span>${n ? `For ${esc(n)}` : "For every task"}</span></button>`).join("")}</div>
        </div>` : ""}
        <button type="submit" class="btn pri">Remember</button>
      </form>
      ${has ? ["", ...names].map(group).join("")
        : `<div class="calm-empty"><h3>Nothing yet</h3><p>Write a habit above. What you approve and send is added here by itself, so that nothing goes out twice.</p></div>`}
      ${has && onPhone() ? `<div class="hc-acts">${eraseAll}</div>` : ""}
    </div></div>`;
}

function bindMemory(stage) {
  const act = async (fn, said) => { try { await fn(); await refreshMemory(); render(); toast(said); return true; } catch (err) { toast(err.message); return false; } };
  $("#mem-text", stage)?.addEventListener("input", (e) => { state.memoryDraft.text = e.target.value; });
  stage.querySelectorAll("[data-mem-client]").forEach((b) => b.addEventListener("click", () => { state.memoryDraft.client = b.dataset.memClient; closeAllPickers(); render(); $("#mem-text", $("#stage"))?.focus(); }));
  $("#form-memory", stage)?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const text = state.memoryDraft.text.trim(), client = state.memoryDraft.client;
    if (!text) { $("#mem-text", stage).focus(); return; }
    state.memoryDraft.text = "";
    if (!await act(() => apiCall("POST", "/api/memory", { text, client }), "Remembered")) { state.memoryDraft.text = text; render(); }
  });
  stage.querySelectorAll("[data-mem-edit]").forEach((b) => b.addEventListener("click", () => {
    const n = state.memory.notes.find((x) => x.id === Number(b.dataset.memEdit));
    if (n) openSignText({ title: "Edit the note", note: n.client ? `For ${n.client}` : "For every task", value: n.text, ok: "Save", onSend: (text) => act(() => apiCall("PUT", `/api/memory/${n.id}`, { text }), "Saved") });
  }));
  stage.querySelectorAll("[data-mem-erase]").forEach((b) => b.addEventListener("click", () => act(() => apiCall("DELETE", `/api/memory/${b.dataset.memErase}`), "Erased")));
  $("#btn-mem-all", stage)?.addEventListener("click", () => {
    const n = state.memory.notes.length, s = state.memory.sent.length;
    confirmAction("Erase everything?", `${n} ${n === 1 ? "note" : "notes"} and ${s} ${s === 1 ? "line" : "lines"} of what was sent. Your tasks and accounts stay.`, () => act(() => apiCall("DELETE", "/api/memory"), "Memory erased"), "Erase everything");
  });
}

// ---------- SCREEN: WHAT COMES BACK BY ITSELF ----------
function renderPlanRow(r) {
  return `
    <div class="flat-row">
      <div class="flat-row-info">
        <div class="set-row-lbl" title="${esc(r.goal)}">${esc(taskTitle(r.goal))}</div>
        <div class="hc-detail">${esc(r.cron ? r.when : r.run_at ? whenSay(whenOf(r)) : r.when)}${r.runs ? `, ran ${r.runs} ${r.runs === 1 ? "time" : "times"}` : ""}${(r.given || []).length ? `, with ${r.given.length === 1 ? esc(r.given[0].name) : `${r.given.length} files`}` : ""}${r.by ? `, asked from ${esc(r.by)}` : ""}${r.enabled ? "" : ", paused"}</div>
        <button type="button" class="opt-chip plan-auto${autoOn(asked(r.autofinish)) ? " warn" : ""}" data-auto-sched="${r.id}" aria-pressed="${autoOn(asked(r.autofinish))}" title="${autoOn(asked(r.autofinish)) ? `${AUTO_NOTE} Tap to be asked first.` : "Tap to let it finish without asking."}">${autoOn(asked(r.autofinish)) ? AUTO_ON : "Asks before the last click"}</button>
      </div>
      <div class="acct-acts">
        ${r.last_task ? `<button type="button" class="btn ghost sm" data-open-thread="${r.last_task}">Last one</button>` : ""}
        <button type="button" class="btn subtle sm" data-time-sched="${r.id}">Change time</button>
        <button type="button" class="btn subtle sm" data-run-sched="${r.id}">Run now</button>
        <button type="button" class="btn subtle sm" data-toggle-sched="${r.id}" data-sched-en="${r.enabled ? "1" : "0"}">${r.enabled ? "Pause" : "Resume"}</button>
        <button type="button" class="icon-btn" data-del-sched="${r.id}" title="Delete" aria-label="Delete “${esc(taskTitle(r.goal))}”">${icon("trash", "sm")}</button>
      </div>
    </div>`;
}

function renderPlansScreen() {
  return `
    <header class="view-head flat"><div class="vh-row"><div class="vh-left"><div>
      <h1 class="vh-title">Scheduled</h1>
      <div class="vh-sub">They start by themselves while this computer is on.</div>
    </div></div></div></header>
    <div class="feed-scroll"><div class="feed-inner">
      ${state.schedules.length ? `<div class="flat-list">${state.schedules.map(renderPlanRow).join("")}</div>`
        : `<div class="calm-empty"><h3>Nothing scheduled</h3><p>Say when in your request, for example “every Monday at 9:00”.</p><button type="button" class="btn subtle sm" data-go-new>New task</button></div>`}
    </div></div>`;
}

// ---------- SCREEN: ONE BROWSER ----------
function renderAgentScreen(profile) {
  const pl = PROF_LABELS[profile.observed] || PROF_LABELS.stopped;
  const cfg = getProfileOrb(profile.name);
  const needs = needsTasks(profile.name);
  const running = runningTasks(profile.name);
  const activeIds = new Set([...needs, ...running].map((t) => t.id));
  const historyRows = state.agentTasks.filter((t) => !activeIds.has(t.id));
  const accs = (profile.account_status || []).map((a) => ({ ...a, handle: accountOn(profile.name, a.site) }));
  const lostAccts = accs.filter((a) => a.state === "lost");
  const newAccts = accs.filter((a) => a.state === "new" && !state.activeTasks.some((t) => t.identity === profile.name && t.goal === `Sign in to ${a.site}`));
  const routines = state.schedules.filter((s) => s.identity === profile.name);

  const isRunning = profile.observed === "running" && profile.desired !== "sleeping";
  const isAsleep = profile.observed === "sleeping" || profile.desired === "sleeping";
  const isStarting = profile.desired === "running" && profile.observed !== "running";
  const canStop = profile.observed === "running" || profile.desired === "running";

  const screenOf = (url) => liveAttrs({ url, takeover: false, task: null, agent: profile.name });
  const openScreenBtn = isRunning && profile.vnc_url
    ? `<a class="btn subtle sm" ${screenOf(profile.vnc_url)}>${icon("monitor", "sm")} Open screen</a>`
    : isAsleep
      ? `<a class="btn subtle sm" ${screenOf(`/wake/${encodeURIComponent(profile.name)}`)}>${icon("monitor", "sm")} Wake screen</a>`
      : isStarting
        ? `<button type="button" class="btn subtle sm" disabled>Starting...</button>`
        : `<button type="button" class="btn subtle sm" id="btn-ag-start">${icon("play", "sm")} Start browser</button>`;

  let bodyHtml = "";
  if (state.agentTab === "threads") {
    const activeList = [...needs, ...running];
    bodyHtml = `
      <div class="feed-scroll">
        <div class="feed-inner">
          <div class="section-bar">
            <div class="site-strip" aria-label="Connected sites">
              ${accs.length ? [...lostAccts, ...accs.filter((a) => a.state !== "lost")].slice(0, 6).map((a) => `
                <span class="site-chip"><span class="live-dot ${["ok", "said"].includes(a.state) ? "ok" : a.state === "lost" ? "warn" : "mut"}"></span>${esc(a.site)}${a.state === "lost" ? " (signed out)" : a.state === "new" ? " (not signed in)" : ""}</span>
              `).join("") + (accs.length > 6 ? `<span class="site-chip">+${accs.length - 6}</span>` : "") : `<span class="hc-detail">The sites you sign in to show up here. Nothing to do now: it asks when a task needs one.</span>`}
            </div>
            <button type="button" class="btn ghost sm" data-agent-tab="sites">Manage sites</button>
          </div>

          ${lostAccts.length ? `
            <div class="hc-acts">
              ${lostAccts.slice(0, 3).map((a) => `
                <button type="button" class="btn ${a === lostAccts[0] ? "pri" : "subtle"} sm" data-reconnect-site="${esc(a.site)}">Log back in to ${esc(a.site)}</button>
              `).join("")}
            </div>
          ` : ""}

          ${!lostAccts.length && newAccts.length ? `
            <div class="takeover-card">
              <p class="takeover-say">Sign in once to ${esc(newAccts.map((a) => a.site).slice(0, 3).join(", "))}. ${esc(pname(profile.name))} stays signed in for its tasks.</p>
              <div class="hc-acts">
                ${newAccts.slice(0, 3).map((a, i) => `<button type="button" class="btn ${i ? "subtle" : "pri"} sm" data-reconnect-site="${esc(a.site)}">Sign in to ${esc(a.site)}</button>`).join("")}
              </div>
            </div>
          ` : ""}

          ${renderNewTaskComposer(profile.name)}

          ${activeList.length ? `
            <div class="section-bar"><span class="section-title">In progress</span><span class="section-meta">${activeList.length}</span></div>
            ${renderThreadRowList(activeList, false)}
          ` : ""}

          <div class="section-bar">
            <span class="section-title">Past tasks (${Math.max(0, (profile.tasks || 0) - (state.agentShowQuiet ? 0 : (profile.tasks_quiet || 0)) - activeList.filter((t) => state.agentShowQuiet || !t.quiet).length)})</span>
            <button type="button" class="skill-chip${state.agentShowQuiet ? " active" : ""}" id="btn-ag-quiet">Include quiet tests</button>
          </div>

          ${state.agentLoading && !historyRows.length ? `<div class="calm-strip"><span>Loading...</span></div>`
            : historyRows.length ? renderThreadRowList(historyRows, false)
            : !activeList.length ? `
              <div class="calm-empty">
                ${renderOrb(cfg, 56, "idle", `empty-${profile.name}`)}
                <h3>${esc(pname(profile.name))} is ready</h3>
                <p>${profile.tasks && !state.agentShowQuiet ? `Its ${profile.tasks} past tasks are all quiet tests.` : "Give it a task above, or open its screen to sign in."}</p>
              </div>
            ` : ""
          }
          ${state.agentHasMore ? `<div><button type="button" class="btn subtle sm" id="btn-ag-more">${state.agentLoading ? "Loading..." : "Load 30 more"}</button></div>` : ""}
        </div>
      </div>
    `;
  } else if (state.agentTab === "sites") {
    const declared = new Set(profile.accounts || []);
    bodyHtml = `
      <div class="feed-scroll">
        <div class="feed-inner">
          <section class="set-card">
            <div class="set-card-head">
              <div><h2>Linked sites (${accs.length})</h2><p>The bell warns you when a login expires.</p></div>
            </div>
            ${accs.length ? `<div class="flat-list">${accs.map((a) => {
              const stLabel = ["ok", "said"].includes(a.state) ? "Signed in" : a.state === "lost" ? "Expired" : a.state === "extra" ? "Detected" : a.state === "new" ? "Not signed in" : "Unchecked";
              const stTone = ["ok", "said"].includes(a.state) ? "ok" : a.state === "lost" ? "warn" : "mut";
              return `
                <div class="flat-row">
                  <span class="acct-site">${esc(a.site)}${a.handle ? ` <span class="hc-detail">${esc(a.handle)}</span>` : ""}</span>
                  <div class="acct-acts">
                    <span class="state-chip ${stTone}">${esc(stLabel)}</span>
                    <button type="button" class="icon-btn${a.watch ? " active" : ""}" data-watch-site="${esc(a.site)}" data-watch-on="${a.watch ? "1" : "0"}" title="${a.watch ? "Watching login" : "Watch this login"}" aria-label="Toggle watch for ${esc(a.site)}">${icon(a.watch ? "bell" : "bell-off", "sm")}</button>
                    <button type="button" class="btn subtle sm" data-reconnect-site="${esc(a.site)}">${a.state === "new" ? "Sign in" : "Log back in"}</button>
                    ${declared.has(a.site) ? `<button type="button" class="icon-btn" data-rm-site="${esc(a.site)}" title="Remove declared site" aria-label="Remove ${esc(a.site)}">${icon("x", "sm")}</button>` : ""}
                  </div>
                </div>
              `;
            }).join("")}</div>` : `<p class="hc-detail">No site yet. The ones you sign in to show up here.</p>`}

            <form class="inline-add-form" id="form-add-site">
              <input class="set-input mono" id="in-add-site" value="${esc(state.agentSiteDraft)}" placeholder="Add site domain (e.g. github.com)">
              <button type="submit" class="btn subtle sm">${icon("plus", "sm")} Add site</button>
            </form>
          </section>

          <section class="set-card">
            <div class="set-card-head"><div><h2>Scheduled tasks (${routines.length})</h2><p>They start by themselves while this computer is on.</p></div></div>
            ${routines.length ? `<div class="flat-list">${routines.map(renderPlanRow).join("")}</div>` : `<p class="hc-detail">No scheduled task yet. Set a schedule in the Options of a new task.</p>`}
          </section>

          <section class="set-card">
            <div class="set-card-head"><div><h2>Terminal and CLI access</h2><p>Give it a task from a terminal or a coding agent.</p></div></div>
            <div class="cli-row">
              <code>browsie task add ${esc(profile.name)} "your task"</code>
              <button type="button" class="btn ghost sm" data-copy-cli="browsie task add ${esc(profile.name)} &quot;your task&quot;">${icon("copy", "sm")}</button>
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
    const effMode = mode === "auto" ? (cfg.img ? "shirt" : "corner") : mode;
    const hideColor = effMode === "photo" && Boolean(cfg.img);
    const skillQ = state.skillSearch.trim().toLowerCase();
    const filteredSkills = state.skills.filter((s) => !skillQ || s.name.toLowerCase().includes(skillQ) || (s.description || "").toLowerCase().includes(skillQ));
    const shownSkills = state.showAllSkills || skillQ ? filteredSkills : filteredSkills.slice(0, 12);

    bodyHtml = `
      <div class="feed-scroll">
        <div class="feed-inner">
          ${profile.builtin ? "" : `<section class="set-card">
            <div class="set-card-head"><div><h2>Client</h2><p>Its tasks and accounts are found under this name. Leave it empty if they are yours.</p></div></div>
            <form class="inline-add-form" id="form-client">
              <input class="set-input" id="in-client" maxlength="40" value="${esc(profile.client)}" placeholder="Paul Bakery" aria-label="Client">
              <button type="submit" class="btn subtle sm">Save</button>
            </form>
          </section>
          <section class="set-card">
            <div class="set-card-head"><div><h2>Name in the terminal</h2><p>For <code>browsie task add</code>. Renaming needs the browser stopped.</p></div></div>
            <form class="inline-add-form" id="form-rename-prof">
              <input class="set-input mono" id="in-rename-prof" value="${esc(state.agentRenameDraft || profile.name)}" placeholder="New profile name">
              <button type="submit" class="btn subtle sm">Rename</button>
            </form>
          </section>`}

          <section class="set-card">
            <div class="set-card-head"><div><h2>Undercover</h2><p>When its tasks use another internet address than yours. A task can have its own choice.</p></div></div>
            ${profile.proxy ? `<p class="hc-detail">It was created on the proxy: it always goes through it.</p>` : `
            <div class="seg-group seg-fit" role="radiogroup" aria-label="Undercover">
              ${[["", `Default (${undercoverLabel(state.health?.undercover?.choice)})`], ...UNDERCOVER].map(([id, lbl]) => {
                const no = id === "proxy" && accs.length > 0 && profile.egress !== "proxy";
                return `<button type="button" class="seg-btn${(profile.egress || "") === id ? " active" : ""}" role="radio" aria-checked="${(profile.egress || "") === id}" data-ag-undercover="${id}" ${no ? "disabled" : ""}>${esc(lbl)}</button>`;
              }).join("")}
            </div>
            <p class="opt-note">${esc(undercoverNote(profile.egress || state.health?.undercover?.choice || "auto"))}${accs.length ? " Always is for a browser without an account, because undercover never uses one." : ""}${undercoverSetup(profile.egress || state.health?.undercover?.choice || "auto")}</p>`}
          </section>

          <section class="set-card">
            <div class="section-bar">
              <div><h2 style="font-size:15px;font-weight:500">Skills (${(profile.skills || []).length} of ${state.skills.length})</h2></div>
              ${filteredSkills.length > 12 && !skillQ ? `<button type="button" class="btn ghost sm" id="ag-toggle-skills">${state.showAllSkills ? "Show fewer" : `Show all ${filteredSkills.length}`}</button>` : ""}
            </div>
            <input class="set-input" id="in-skill-filter" value="${esc(state.skillSearch)}" placeholder="Filter skills">
            <div class="skill-tags">
              ${shownSkills.map((sk) => `
                <button type="button" class="skill-chip${(profile.skills || []).includes(sk.name) ? " active" : ""}" data-ag-skill="${esc(sk.name)}" title="${esc(sk.description || "")}">${esc(sk.name)}</button>
              `).join("")}
            </div>
          </section>

          <details class="set-card look-details" data-det-key="ag-look">
            <summary>${icon("chevron-right", "sm")}<span>Appearance</span></summary>
            <div class="look-body">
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
              <p class="opt-note">${mode === "auto" ? "Auto puts your uploaded logo on the animated orb's shirt, or shows a corner badge otherwise." : ""}</p>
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
            ` : (effMode === "photo" || effMode === "shirt") ? `
              <div class="flock-extra-row">
                <label class="btn subtle sm upload-btn">
                  ${icon("upload", "sm")} ${cfg.img ? "Replace photo" : "Upload photo"}
                  <input type="file" id="ag-flock-file" accept="image/*" hidden>
                </label>
                ${cfg.img ? `<button type="button" class="btn ghost sm" id="ag-remove-photo">Remove photo</button>` : ""}
              </div>
            ` : ``}
            </div>
          </details>

          <div class="section-bar">
            <button type="button" class="btn subtle sm" id="ag-export">${icon("download", "sm")} Export this browser</button>
            ${profile.builtin ? "" : `<button type="button" class="btn danger sm" id="ag-delete">${icon("trash", "sm")} Delete this browser</button>`}
          </div>
        </div>
      </div>
    `;
  }

  return `
    <header class="view-head">
      <div class="vh-row">
        <div class="vh-left">
          <button type="button" class="icon-btn vh-back" id="btn-mob-back" aria-label="Back to accounts">${icon("chevron-left")}</button>
          ${renderOrb(cfg, 38, profileMood(profile.name), `head-${profile.name}`)}
          <div style="min-width:0">
            <h1 class="vh-title">${esc(accs.filter((a) => a.handle).map((a) => a.handle).slice(0, 2).join(", ") || pname(profile.name))}</h1>
            <div class="vh-sub">${esc(needs.length ? `${needs.length} waiting on you` : profile.active_tasks > 0 ? `${profile.active_tasks} running` : pl.label)}${profile.notes ? `, ${esc(profile.notes)}` : ""}</div>
          </div>
        </div>
        <div class="vh-right">
          ${openScreenBtn}
          ${canStop ? `<button type="button" class="btn ghost sm" id="btn-ag-stop">${icon("square", "sm")} Stop</button>` : ""}
        </div>
      </div>

      <div class="tab-strip" role="tablist" aria-label="Sections">
        <button type="button" class="tab-btn${state.agentTab === "threads" ? " active" : ""}" role="tab" data-agent-tab="threads">Tasks</button>
        <button type="button" class="tab-btn${state.agentTab === "sites" ? " active" : ""}" role="tab" data-agent-tab="sites">Sites and schedules</button>
        <button type="button" class="tab-btn${state.agentTab === "customize" ? " active" : ""}" role="tab" data-agent-tab="customize">Settings</button>
      </div>
    </header>
    ${bodyHtml}
  `;
}

// ---------- ENGINE BUILDER HELPERS (HARNESS -> PROVIDER -> MODEL CASCADING SELECTS) ----------
function currentHarnessObj() {
  return state.harnesses.find((h) => h.id === state.engBuilder.harness) || state.harnesses[0] || null;
}

function currentProviderObj() {
  const h = currentHarnessObj();
  if (!h) return null;
  if (state.engBuilder.provider === "__custom__") return null;
  return (h.providers || []).find((p) => p.id === state.engBuilder.provider) || (h.providers || [])[0] || null;
}

function syncEngBuilderDefaults(resetModel = false) {
  const eb = state.engBuilder;
  const h = state.harnesses.find((x) => x.id === eb.harness) || state.harnesses[0];
  if (!h) return;
  eb.harness = h.id;
  const provs = h.providers || [];
  if (eb.provider !== "__custom__" && !provs.some((p) => p.id === eb.provider)) {
    eb.provider = provs[0]?.id || "__custom__";
  }
  const prov = provs.find((p) => p.id === eb.provider);
  if (h.kind === "openai" && prov) {
    if (resetModel || !eb.baseUrl) eb.baseUrl = prov.base_url || "";
    if (resetModel || !eb.apiKeyEnv) eb.apiKeyEnv = prov.api_key_env || "";
  }
  if (h.kind === "command" && prov) {
    if (resetModel || !eb.command) eb.command = prov.command || "";
  }
  const models = prov?.models || [];
  if (resetModel || (eb.model !== "__custom__" && models.length && !models.some((m) => m.id === eb.model))) {
    eb.model = models[0]?.id || "__custom__";
  } else if (!models.length) {
    eb.model = "__custom__";
  }
  autoFillEngNames();
}

function autoFillEngNames() {
  const eb = state.engBuilder;
  const h = currentHarnessObj();
  const prov = currentProviderObj();
  const mid = eb.model === "__custom__" ? eb.customModel.trim() : eb.model;
  const mObj = (prov?.models || []).find((m) => m.id === mid);
  const autoLabel = mObj?.label || (mid ? mid.split("/").pop() : prov?.label || h?.label || "");
  let autoId = slugify(mid ? mid.split("/").pop() : prov?.id || h?.id || "");
  const reserved = allReservedBuiltInKeys();
  if (!state.editingEngineName && autoId && reserved.has(autoId)) {
    autoId = slugify(`${h?.id || "custom"}-${autoId}`);
  }
  if (!eb.labelTouched) eb.label = autoLabel;
  if (!eb.nameTouched) eb.name = autoId;
}

function ebPreviewText() {
  const eb = state.engBuilder;
  const h = currentHarnessObj();
  const prov = currentProviderObj();
  const effProvId = eb.provider === "__custom__" ? eb.customProvider.trim() : (prov?.id || "");
  const effModelId = eb.model === "__custom__" ? eb.customModel.trim() : eb.model;
  if (!h) return "";
  if (h.kind === "harness") {
    return `${h.id} · ${effProvId && (h.id === "opencode" || h.id === "pi") ? `${effProvId}/` : ""}${effModelId || "<model>"}${h.id === "claude" && eb.effort ? ` (${eb.effort} effort)` : ""}`;
  }
  if (h.kind === "openai") return `openai · ${eb.baseUrl || "<base_url>"} (${effModelId || "<model>"})`;
  return `command · ${eb.command || "<command>"}`;
}

function openEditEngine(name, tbl) {
  const eb = state.engBuilder;
  state.editingEngineName = name;
  state.showAddEngine = true;
  eb.modelSearch = "";
  eb.labelTouched = true;
  eb.nameTouched = true;
  eb.label = tbl.label || name;
  eb.name = name;
  eb.setDefault = state.configData?.use?.run === name;
  if (tbl.type === "harness") {
    eb.harness = tbl.harness || "opencode";
    const h = state.harnesses.find((x) => x.id === eb.harness);
    const provs = h?.providers || [];
    const wantProv = tbl.provider || provs[0]?.id || "__custom__";
    if (provs.some((p) => p.id === wantProv)) {
      eb.provider = wantProv;
      eb.customProvider = "";
    } else {
      eb.provider = "__custom__";
      eb.customProvider = wantProv;
    }
    const prov = provs.find((p) => p.id === eb.provider);
    const models = prov?.models || [];
    if (models.some((m) => m.id === tbl.model)) {
      eb.model = tbl.model;
      eb.customModel = "";
    } else {
      eb.model = "__custom__";
      eb.customModel = tbl.model || "";
    }
    eb.effort = tbl.effort || "";
  } else if (tbl.type === "openai") {
    eb.harness = "openai";
    eb.provider = "custom-openai";
    eb.customProvider = "";
    eb.model = "__custom__";
    eb.customModel = tbl.model || "";
    eb.baseUrl = tbl.base_url || "";
    eb.apiKeyEnv = tbl.api_key_env || "";
  } else {
    eb.harness = "command";
    eb.provider = "custom-cmd";
    eb.customProvider = "";
    eb.command = Array.isArray(tbl.command) ? tbl.command.map(shlexQuote).join(" ") : String(tbl.command || "");
    eb.unguarded = Boolean(tbl.unguarded);
  }
  render();
  $("#form-add-engine", $("#stage"))?.scrollIntoView({ behavior: "smooth", block: "nearest" });
}

function renderAddEngineBuilder() {
  const eb = state.engBuilder;
  const harnesses = state.harnesses;
  const h = currentHarnessObj();
  const provs = h?.providers || [];
  const prov = currentProviderObj();
  const models = prov?.models || [];
  const editing = Boolean(state.editingEngineName);

  const selectedModelObj = models.find((m) => m.id === eb.model);

  const mq = eb.modelSearch.trim().toLowerCase();
  const filteredModels = mq
    ? models.filter((m) => (m.id || "").toLowerCase().includes(mq) || (m.label || "").toLowerCase().includes(mq)).slice(0, 60)
    : models.slice(0, 60);

  const previewSpec = ebPreviewText();

  return `
    <form class="add-eng-form" id="form-add-engine">
      <div class="section-bar">
        <span class="opt-lbl">${editing ? `Edit engine "${esc(state.editingEngineName)}"` : "Add engine to config.toml"}</span>
        ${h?.hint ? `<span class="section-meta">${esc(h.hint)}</span>` : ""}
      </div>

      <div class="eng-select-row">
        <!-- 1. HARNESS SELECT -->
        <div class="sel-field">
          <span class="sel-lbl">1. Harness</span>
          <div class="picker sel-picker" id="picker-eb-harness">
            <button type="button" class="picker-btn sel-btn" data-picker-toggle="picker-eb-harness" aria-haspopup="listbox" aria-expanded="false">
              <span class="sel-btn-txt">${esc(h?.label || "Choose harness")}</span>
              ${icon("chevron-down", "sm")}
            </button>
            <div class="picker-menu down sel-menu" role="listbox">
              ${harnesses.map((item) => `
                <button type="button" class="picker-opt${item.id === eb.harness ? " active" : ""}" role="option" data-eb-harness="${esc(item.id)}">
                  <span>${esc(item.label)}</span>
                  <span class="picker-hint">${item.kind === "harness" ? (item.installed ? `${(item.providers || []).length} prov.` : "not installed") : item.kind}</span>
                </button>
              `).join("")}
            </div>
          </div>
        </div>

        <!-- 2. PROVIDER SELECT -->
        <div class="sel-field">
          <span class="sel-lbl">2. Provider</span>
          <div class="picker sel-picker" id="picker-eb-provider">
            <button type="button" class="picker-btn sel-btn" data-picker-toggle="picker-eb-provider" aria-haspopup="listbox" aria-expanded="false">
              <span class="sel-btn-txt">${esc(eb.provider === "__custom__" ? (eb.customProvider || "Custom provider") : (prov?.label || "Choose provider"))}</span>
              ${icon("chevron-down", "sm")}
            </button>
            <div class="picker-menu down sel-menu" role="listbox">
              ${provs.map((p) => `
                <button type="button" class="picker-opt${p.id === eb.provider ? " active" : ""}" role="option" data-eb-provider="${esc(p.id)}">
                  <span>${esc(p.label)}</span>
                  ${p.models?.length ? `<span class="picker-hint">${p.models.length}</span>` : ""}
                </button>
              `).join("")}
              ${h?.kind === "harness" && (h.id === "opencode" || h.id === "pi") ? `
                <div class="picker-sep"></div>
                <button type="button" class="picker-opt${eb.provider === "__custom__" ? " active" : ""}" role="option" data-eb-provider="__custom__">
                  <span>Custom provider...</span>
                </button>
              ` : ""}
            </div>
          </div>
        </div>

        <!-- 3. MODEL SELECT (for harness & openai; command shows preset) -->
        ${h?.kind !== "command" ? `
          <div class="sel-field">
            <span class="sel-lbl">3. Model</span>
            ${models.length ? `
              <div class="picker sel-picker" id="picker-eb-model">
                <button type="button" class="picker-btn sel-btn" data-picker-toggle="picker-eb-model" aria-haspopup="listbox" aria-expanded="false">
                  <span class="sel-btn-txt">${esc(eb.model === "__custom__" ? (eb.customModel || "Custom model") : (selectedModelObj?.label || eb.model || "Choose model"))}</span>
                  ${icon("chevron-down", "sm")}
                </button>
                <div class="picker-menu down sel-menu" role="listbox" data-keep-open>
                  ${models.length > 8 ? `<input class="picker-search" id="in-eb-model-search" value="${esc(eb.modelSearch)}" placeholder="Search ${models.length} models...">` : ""}
                  ${filteredModels.map((m) => `
                    <button type="button" class="picker-opt${m.id === eb.model ? " active" : ""}" role="option" data-eb-model="${esc(m.id)}">
                      <span>${esc(m.label || m.id)}</span>
                      <span class="picker-hint">${esc(m.id.length > 22 ? m.id.slice(0, 21) + "..." : m.id)}</span>
                    </button>
                  `).join("")}
                  ${!filteredModels.length ? `<div class="opt-note" style="padding:6px 8px">No matching model in catalog.</div>` : ""}
                  ${!mq && models.length > 60 ? `<div class="opt-note" style="padding:4px 8px">Showing 60 of ${models.length}. Type above to search.</div>` : ""}
                  <div class="picker-sep"></div>
                  <button type="button" class="picker-opt${eb.model === "__custom__" ? " active" : ""}" role="option" data-eb-model="__custom__">
                    <span>Custom model ID...</span>
                  </button>
                </div>
              </div>
            ` : `
              <input class="set-input mono" id="eb-custom-model" value="${esc(eb.customModel)}" placeholder="Model ID (e.g. qwen3-vl:8b)" required>
            `}
          </div>
        ` : `
          <div class="sel-field">
            <span class="sel-lbl">3. Command</span>
            <input class="set-input mono" id="eb-command" value="${esc(eb.command)}" placeholder="codex exec {prompt}" required>
          </div>
        `}
      </div>

      <!-- Conditional custom inputs -->
      ${(eb.provider === "__custom__" || (models.length && eb.model === "__custom__")) ? `
        <div class="add-eng-grid">
          ${eb.provider === "__custom__" ? `<input class="set-input mono" id="eb-custom-provider" value="${esc(eb.customProvider)}" placeholder="Provider ID (e.g. opencode-go, anthropic)" required>` : ""}
          ${(models.length && eb.model === "__custom__") ? `<input class="set-input mono" id="eb-custom-model" value="${esc(eb.customModel)}" placeholder="Model ID (e.g. muse-ember-1.1)" required>` : ""}
        </div>
      ` : ""}

      ${h?.supports_effort ? `
        <div class="section-bar">
          <span class="sel-lbl">Reasoning effort</span>
          <div class="seg-group" role="radiogroup" aria-label="Claude effort">
            ${[["", "Default"], ["low", "Low"], ["medium", "Medium"], ["high", "High"]].map(([v, l]) => `
              <button type="button" class="seg-btn${eb.effort === v ? " active" : ""}" data-eb-effort="${v}">${l}</button>
            `).join("")}
          </div>
        </div>
      ` : ""}

      ${h?.kind === "openai" ? `
        <div class="add-eng-grid">
          <div class="sel-field">
            <span class="sel-lbl">Base URL</span>
            <input class="set-input mono" id="eb-base-url" value="${esc(eb.baseUrl)}" placeholder="http://127.0.0.1:11434/v1" required>
          </div>
          <div class="sel-field">
            <span class="sel-lbl">API key env var (optional)</span>
            <input class="set-input mono" id="eb-api-env" value="${esc(eb.apiKeyEnv)}" placeholder="OPENROUTER_API_KEY">
          </div>
        </div>
      ` : ""}

      ${h?.kind === "command" ? `
        <div class="set-row-ctrl">
          <button type="button" class="skill-chip ${eb.unguarded ? "active" : ""}" id="eb-unguarded" aria-pressed="${eb.unguarded ? "true" : "false"}">
            ${eb.unguarded ? icon("check", "sm") : ""}
            Allow under "Run with" without Browsie tool guards
          </button>
        </div>
      ` : ""}

      <div class="add-eng-grid">
        <div class="sel-field">
          <span class="sel-lbl">Display name</span>
          <input class="set-input" id="eb-label" value="${esc(eb.label)}" placeholder="Muse Ember 1.1">
        </div>
        <div class="sel-field">
          <span class="sel-lbl">Config ID</span>
          <input class="set-input mono" id="eb-name" value="${esc(eb.name)}" placeholder="muse-ember-1-1" ${editing ? "readonly" : ""} required>
        </div>
      </div>

      <div class="eng-preview-bar">
        <code id="eb-preview-code">${esc(previewSpec)}</code>
        ${(h?.kind === "harness" || (h?.kind === "command" && eb.unguarded)) ? `
          <button type="button" class="skill-chip ${eb.setDefault ? "active" : ""}" id="eb-set-default" aria-pressed="${eb.setDefault ? "true" : "false"}">
            ${eb.setDefault ? icon("check", "sm") : ""}
            Set as default engine
          </button>
        ` : ""}
      </div>

      <div class="hc-acts" style="justify-content:flex-end">
        <button type="button" class="btn ghost sm" id="btn-cancel-add-eng">Cancel</button>
        <button type="submit" class="btn pri sm">${editing ? "Update engine" : "Save engine"}</button>
      </div>
    </form>
  `;
}

// ---------- SCREEN 7: SETTINGS ----------
function settingPreValue(it) {
  const own = it.set && it.from === ".env";
  return !it.secret && own && it.hint && !it.hint.includes("…") ? it.hint : it.default || "";
}

function settingStateChip(it, pending) {
  if (pending.includes(it.key)) return `<span class="state-chip warn">Saving...</span>`;
  if (!it.set) return "";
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
  if (item.choices && item.choices.length <= 4) {
    ctrl = `
      <div class="seg-group" role="radiogroup" aria-label="${esc(item.label)}">
        ${item.choices.map(([val, lbl]) => `
          <button type="button" class="seg-btn${curVal === val ? " active" : ""}" data-set-seg="${esc(item.key)}" data-val="${esc(val)}" ${locked ? "disabled" : ""}>${esc(lbl)}</button>
        `).join("")}
      </div>
    `;
  } else if (item.choices && item.choices.length > 4) {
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
    const ph = locked ? "Set in instance.env" : item.secret ? (item.set ? "Leave empty to keep the current one" : "Paste it here") : "Not set";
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

// a proxy without a monthly limit: the bill has none either, so one is proposed (it is saved with the rest)
function renderProxyCap(items) {
  const has = (k) => (items.find((i) => i.key === k)?.set && !state.settingsErase.has(k)) || Boolean(state.settingsDirty[k]);
  if (!has("PROXY_HOST") || has("PROXY_BUDGET_GB")) return "";
  return `
    <div class="calm-strip" id="proxy-cap">
      <span>No monthly limit on the proxy yet. 5 GB is plenty for daily use.</span>
      <button type="button" class="btn subtle sm" id="btn-proxy-cap">Limit to 5 GB</button>
    </div>
  `;
}

const UNDERCOVER_SAYS = { never: "Pages always open from your own internet address.", "if-blocked": "When a public page refuses your address.", auto: "When a page refuses your address, when no account is needed, and to read many pages at once.",
  always: "Never your own address, and never your accounts." };
function renderSettingRow(item, pending) {
  const isErase = state.settingsErase.has(item.key);
  const isDirty = item.key in state.settingsDirty || isErase;
  const says = item.key === "UNDERCOVER" && !state.settingsSearch.trim() && UNDERCOVER_SAYS[state.settingsDirty[item.key] ?? settingPreValue(item)];   // the choice made, not the four
  return `
    <div class="set-row${isDirty ? " dirty" : ""}${isErase ? " erase" : ""}" data-srow="${esc(item.key)}">
      <div class="set-row-info">
        <div class="set-row-lbl">${esc(item.label)} ${settingStateChip(item, pending)}</div>
        <div class="set-row-help">${esc(says || item.help)}${state.settingsTab === "advanced" || state.settingsSearch.trim() ? ` <span class="set-key-code">${esc(item.key)}</span>` : ""}</div>
      </div>
      <div class="set-row-ctrl">${renderSettingControl(item)}</div>
    </div>
  `;
}

// The person's own AI as the pilot (MCP): what to paste in it, said by the host (mcp_clients.ways)
function renderConnectCard(ways, items, pending) {
  if (!ways.length) return "";
  const w = ways.find((x) => x.id === state.connectWay) || ways[0];
  return `
    <section class="set-card" id="connect-ai">
      <div class="set-card-head"><div><h3>Use Browsie from your AI</h3><p>Ask your usual AI, and it does the task in Browsie. You still approve the last click here.</p></div></div>
      <div class="connect-ways seg-group" role="radiogroup" aria-label="Your AI">
        ${ways.map((x) => `<button type="button" class="seg-btn${x.id === w.id ? " active" : ""}" role="radio" aria-checked="${x.id === w.id}" data-connect-way="${esc(x.id)}">${esc(x.name)}</button>`).join("")}
      </div>
      <p class="connect-how">${esc(w.how)}</p>
      <div class="connect-code"><pre tabindex="0">${esc(w.text)}</pre><button type="button" class="btn subtle sm" data-copy-cli="${esc(w.text)}">${icon("copy", "sm")} Copy</button></div>
      ${items.map((i) => renderSettingRow(i, pending)).join("")}
    </section>`;
}

// One page per subject, listed on the left. On a phone the list comes first. Address: #settings/<id>
// The last words: what the search also finds there, beside the names of the settings
const SET_TABS = [["general", "General", "tune", "appearance theme dark light look help docs documentation"],
  ["usage", "Plan and usage", "gauge", "setup subscription subscribe price billing payment card invoice cancel refund top up quota limit left free try code recovery key tasks time"],
  ["ai", "AI", "cpu", "default ai model engine claude opencode provider"], ["clicks", "Clicks", "cursor", "jev typesafe model"], ["alerts", "Notifications", "bell", "phone alerts browser desktop"],
  ["connect", "Connections", "plug", "mcp claude desktop code cursor codex"], ["undercover", "Undercover", "eye-off", "pause paused sites blocked ip address"],
  ["browsers", "Browsers", "window", "profiles accounts skills export delete"], ["computer", "This computer", "monitor", "status service checks doctor public ip updates"], ["advanced", "Advanced", "wrench", ""]];
const SET_UNDER = { ai: "usage", clicks: "usage", undercover: "usage" };   // what Browsie works with: opened from « Plan and usage », not in the list
const SET_OF_GROUP = { phone: "alerts", mcp: "connect", proxy: "undercover", approvals: "general" };
const setItems = () => state.settingsData?.items || [];
// The key of the first block of the page « AI »; without it (a local-only instance), the local server
const mainAiKey = () => (setItems().some((i) => i.key === "OPENROUTER_API_KEY") ? "OPENROUTER_API_KEY" : "LOCAL_MODEL_URL");
const setTabOf = (i) => (i.key === mainAiKey() ? "ai" : i.key === "TYPESAFE_API_KEY" ? "clicks" : i.key === "BROWSER_LANG" ? "general" : SET_OF_GROUP[i.group] || "advanced");
const setRows = (keep) => setItems().filter(keep).map((i) => renderSettingRow(i, state.settingsData?.pending || []) + (i.key === "PROXY_BUDGET_GB" ? renderProxyCap(setItems()) : "")).join("");
const hostAge = () => { const h = state.health; return h?.reconciler_beat ? Math.max(0, Math.round((h.now || Date.now() / 1000) - h.reconciler_beat)) : null; };
const PROXY_KEYS = ["PROXY_HOST", "PROXY_USER", "PROXY_PASS"];   // egress.proxy_configured wants the three
const proxyLacks = () => PROXY_KEYS.filter((k) => !isSet(k)).length;
const isSet = (...keys) => setItems().some((i) => keys.includes(i.key) && i.set);

// Under each name in the list of a phone: how it stands now. The second word: something there needs a look.
function setTabSays(id) {
  const a = state.plus?.account, doc = state.health?.doctor?.value, run = chosenAi();
  if (id === "usage") return run === "plus" && a ? [`AI included. ${plusLeft(a)}`, a.plan === "unpaid" || (!a.left_percent && !a.extra)]
    : run ? [`Your own setup, with ${shortEngineLabel(run)}`, a?.plan === "unpaid"] : ["No AI chosen yet", state.loaded && !state.engines.length];
  if (id === "alerts") return [isSet("TELEGRAM_BOT_TOKEN", "NTFY_URL") ? "On your phone" : "Off"];
  if (id === "connect") return ["Claude, Cursor and other apps"];
  if (id === "computer") { const age = hostAge(); return age !== null && age > 20 ? ["Not answering", true] : doc?.fail ? [`${doc.fail} to fix`, true] : [doc ? "All good" : ""]; }
  return [{ general: "Appearance, language, last click", browsers: "One per group of accounts", advanced: "Everything else" }[id] || ""];
}

async function openSettings(tab = "") {
  const here = state.screen === "settings", push = here && !tab ? false : !here || state.settingsTab !== tab;
  state.setTrail = tab && here && (SET_UNDER[tab] || "") === state.settingsTab ? [...state.setTrail, tab] : [];
  state.settingsTab = tab;
  state.settingsSearch = "";
  await navigateTo("settings", push);
}

const setPage = (title, intro, body) => `<div class="set-title">${SET_UNDER[state.settingsTab] && !state.settingsSearch.trim() ? `<button type="button" class="btn ghost sm set-up" data-set-back>${icon("chevron-left", "sm")} Plan and usage</button>` : ""}<h2>${title}</h2>${intro ? `<p>${intro}</p>` : ""}</div>${body}`;
const setRow = (label, help, ctrl, cls = "") => `<div class="set-row${cls}"><div class="set-row-info"><div class="set-row-lbl">${label}</div>${help ? `<div class="set-row-help">${help}</div>` : ""}</div><div class="set-row-ctrl">${ctrl}</div></div>`;

const SET_PAGES = {
  general: () => setPage("General", "", `
    <section class="set-card plain">
      ${setRow("Appearance", "", `<div class="seg-group" role="radiogroup" aria-label="Appearance">${["light", "dark"].map((t) => `<button type="button" class="seg-btn${state.theme === t ? " active" : ""}" role="radio" aria-checked="${state.theme === t}" data-theme-pick="${t}">${t === "dark" ? "Dark" : "Light"}</button>`).join("")}</div>`, " theme-row")}
      ${setRows((i) => setTabOf(i) === "general" && i.group !== "approvals")}
      ${setRows((i) => i.group === "approvals")}
      ${setRow("Help", "How Browsie works, in English and in French.", `<a class="btn subtle sm" href="/docs/" target="_blank" rel="noopener">${icon("book", "sm")} Open docs</a>`)}
    </section>`),

  usage: renderUsagePage,

  ai: () => {
    const runUse = chosenAi(), runnable = state.engines.filter((e) => !e.full);
    return setPage("AI", `It reads your request and does the task. ${SMALL_IS_ENOUGH}`, `
    <section class="set-card plain">
      ${runnable.length ? setRow("Your AI", "For every new task. You can still pick another one in a task.", `
            <div class="picker click-picker" id="picker-run-default">
              <button type="button" class="picker-btn sel-btn" data-picker-toggle="picker-run-default" aria-haspopup="listbox" aria-expanded="false">
                <span class="sel-btn-txt">${esc(runUse ? shortEngineLabel(runUse) : "Choose")}</span>${icon("chevron-down", "sm")}
              </button>
              <div class="picker-menu down sel-menu" role="listbox">
                ${runnable.map((e) => `
                  <button type="button" class="picker-opt${e.key === runUse ? " active" : ""}" role="option" aria-selected="${e.key === runUse}" data-set-run-default="${esc(e.key)}"><span>${esc(compactEngineLabel(e.label))}</span></button>
                `).join("")}
              </div>
            </div>`) : ""}
      ${setRows((i) => i.key === mainAiKey())}
    </section>
    ${renderEnginesCard(runUse)}`);
  },

  clicks: () => setPage("Clicks", "A second, very fast model looks at each page and picks what to press.", `
    <section class="set-card plain">
      ${renderClickRow()}
      ${setRows((i) => setTabOf(i) === "clicks")}
    </section>`),

  alerts: () => {
    const on = isSet("TELEGRAM_BOT_TOKEN", "NTFY_URL"), perm = ("Notification" in window) ? Notification.permission : "unsupported";
    return setPage("Notifications", "Know when a task needs you, or is done.", `
    <section class="set-card">
      <div class="set-card-head"><div><h3>On your phone</h3><p>A message on Telegram or ntfy.</p></div><span class="state-chip ${on ? "ok" : "mut"}">${on ? "On" : "Off"}</span></div>
      ${setRows((i) => i.group === "phone")}
    </section>
    <section class="set-card">
      <div class="set-card-head">
        <div><h3>On this screen</h3><p>${perm === "denied" ? "Your browser blocks them for this page. Allow them in its own settings." : "While Browsie is open in a tab."}</p></div>
        ${perm === "default" ? `<button type="button" class="btn subtle sm" id="btn-enable-notif">${icon("bell", "sm")} Turn on</button>` : `<span class="state-chip ${perm === "granted" ? "ok" : "mut"}">${perm === "granted" ? "On" : perm === "denied" ? "Blocked" : "Not available here"}</span>`}
      </div>
    </section>`);
  },

  connect: () => setPage("Connections", "", renderConnectCard(state.settingsData?.connect || [], setItems().filter((i) => i.group === "mcp"), state.settingsData?.pending || [])
    || `<section class="set-card plain"><p class="hc-detail">What to paste in your AI shows here once the background service has started.</p>${setRows((i) => i.group === "mcp")}</section>`),

  undercover: () => {
    const g = (state.settingsData?.groups || []).find((x) => x.key === "proxy"), cta = g?.cta;
    const of = (...keys) => setRows((i) => i.group === "proxy" && keys.includes(i.key)), on = proxyLacks() === 0;
    const host = proxyValue("PROXY_HOST"), other = Boolean(host) && !isPartner(host), known = [...PROXY_KEYS, "UNDERCOVER", "PROXY_BUDGET_GB"];
    const says = state.health?.undercover?.provider || {}, bad = on && says.ok === false && !proxyBusy();
    const rest = `${of(...PROXY_KEYS)}${on ? "" : of("PROXY_BUDGET_GB")}${setRows((i) => i.group === "proxy" && !known.includes(i.key))}`;
    const fold = (id, label, body, open = false) => `<details class="steps-disclosure" data-det-key="${id}"${open ? " open" : ""}><summary>${icon("chevron-right", "sm")}<span>${label}</span></summary><div class="steps-disclosure-body">${body}</div></details>`;
    const yours = `The account is yours: ${cta && !other ? esc(cta.name) : "your provider"} bills you, and you are responsible for what you do through it.`;
    const choice = `<section class="set-card plain">${of("UNDERCOVER")}${on ? of("PROXY_BUDGET_GB") : ""}</section>`;
    const chip = proxyBusy() ? `<span class="state-chip mut" role="status">Checking...</span>` : says.ok === true ? `<span class="state-chip ok">Connected</span>` : bad ? `<span class="state-chip warn" role="alert">${esc(says.text)}</span>` : "";
    return setPage("Undercover", esc(g?.help || ""), `
    ${on ? choice : ""}
    ${on ? `
    <section class="set-card">
      <div class="set-card-head"><div><h3>Your provider: ${esc(isPartner(host) && cta ? cta.name : host)}</h3></div>${chip}</div><p class="prox-yours">${yours}</p>
      ${bad ? `<div class="hc-acts prox-fix">${cta && isPartner(host) && !["wait", "country"].includes(says.fix) ? `<a class="btn ${says.fix === "login" ? "subtle" : "pri"} sm" href="${esc(cta.account)}" target="_blank" rel="noopener">${says.fix === "topup" ? "Top up at" : "Open"} ${esc(cta.name)}</a>` : ""}<button type="button" class="btn subtle sm" data-prox-check>Check again</button></div>` : ""}
      ${cta && !other ? fold("proxy-login", "Change the login or the country", renderProxyForm(cta, true), bad && ["login", "country"].includes(says.fix)) : ""}
      ${fold("proxy-more", cta && !other ? "Another provider, and rare settings" : "Change it", rest)}
    </section>` : `
    <section class="set-card prox" id="proxy-setup">
      <div class="prox-top">
        <span class="part-ball">${renderOrb({ color: "tangerine", mode: "none" }, 52, "idle", "prox", true)}</span>
        <div><h3>Give it another internet address</h3><p>Optional. ${cta ? `${esc(cta.name)} rents it by the gigabyte, on an account of your own.` : "A provider rents it by the gigabyte."}</p></div>
      </div>
      ${cta ? `
      <ol class="prox-steps">
        <li><h4>Open your account</h4><p>${esc(cta.note)}</p><p>${esc(cta.price)}</p>
          <div class="hc-acts"><a class="btn ${state.proxyForm.user || state.proxyForm.pass ? "subtle" : "pri"} sm" id="prox-open" href="${esc(cta.url)}" target="_blank" rel="noopener sponsored">${esc(cta.label)}</a><a class="btn ghost sm" href="${esc(cta.account)}" target="_blank" rel="noopener">I have one already</a></div></li>
        <li><h4>Copy your login here</h4><p>Take the plan “Residential Proxy”. Its login and password are under “Proxy Access”.</p>${renderProxyForm(cta, false)}</li>
      </ol>
      <p class="prox-yours">${yours} Your login is kept on this computer.</p>` : ""}
      ${fold("proxy-more", cta ? "I have another provider" : "Set it up", rest, other || !cta)}
    </section>`}
    ${state.cooldowns.length ? `
    <section class="set-card">
      <div class="set-card-head"><div><h3>Paused sites (${state.cooldowns.length})</h3><p>They refused a page: Browsie leaves them alone for a while.</p></div></div>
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
    </section>` : ""}
    ${on ? "" : `<section class="set-card plain">${of("UNDERCOVER")}</section>`}`);
  },

  browsers: () => setPage("Browsers", "Accounts that never mix are in separate browsers. Each has its own Undercover, skills and look.", `
    <section class="set-card plain">
      <div class="flat-list">${state.profiles.filter((p) => p.desired !== "deleted").map((p) => {
        const by = new Map();   // the same name on three sites is said once: « @paul (instagram.com, x.com) »
        for (const a of state.accounts) if (a.identity === p.name) by.set(a.handle || a.site, [...(by.get(a.handle || a.site) || []), a.site]);
        const few = (m) => { const n = [...m.keys()]; return n.length > 4 ? `${n.slice(0, 3).join(", ")} and ${n.length - 3} more` : n.join(", "); };   // twenty names are not a title
        const on = [...by].map(([who, sites]) => (sites.length > 1 ? `${who} (${sites.join(", ")})` : who));
        return `
        <div class="flat-row">
          <div class="flat-row-info">
            <div class="set-row-lbl" title="${esc(on.join(", "))}">${esc(few(by) || pname(p.name))}</div>
            <div class="hc-detail">${esc([p.client, (PROF_LABELS[p.observed] || PROF_LABELS.stopped).label].filter(Boolean).join(", "))}</div>
          </div>
          <button type="button" class="btn subtle sm" data-browser-settings="${esc(p.name)}" aria-label="The settings of the browser of ${esc(on.join(", ") || pname(p.name))}">Settings</button>
        </div>`;
      }).join("")}</div>
    </section>`),

  computer: () => {
    const h = state.health, age = hostAge(), doc = h?.doctor?.value || null, docItems = doc?.items || [];
    return setPage("This computer", "", `
    <section class="set-card">
      <div class="set-card-head">
        <div><h3>Status</h3><p>The background service that opens the browsers.</p></div>
        <span class="state-chip ${age !== null && age <= 20 ? "ok" : "bad"}">${age !== null && age <= 20 ? "Active" : "Silent"}</span>
      </div>
      <div class="out-kv">
        <div class="out-k">Service</div><div class="out-v">${age !== null ? `Heartbeat ${age}s ago` : "Unknown"}</div>
        <div class="out-k">Open browsers</div><div class="out-v">${h ? `${h.workers_running} running (${h.workers_copies} task copies)` : "..."}</div>
        <div class="out-k">Public IP</div>
        <div class="out-v">
          ${h?.public_ip
            ? (state.revealIp ? `<span>${esc(h.public_ip)}</span><button type="button" class="btn ghost sm" id="btn-toggle-ip">Hide</button>` : `<span>Hidden</span><button type="button" class="btn subtle sm" id="btn-toggle-ip">Reveal IP</button>`)
            : "Not reported"}
        </div>
        <div class="out-k">All tasks</div><div class="out-v">${h ? `${runCount().toLocaleString("en-US")} tasks${h.tasks_quiet ? `, plus ${Number(h.tasks_quiet).toLocaleString("en-US")} quiet tests` : ""}` : "..."}</div>
        <div class="out-k">Pending updates</div><div class="out-v">${h?.pending?.count || 0}</div>
      </div>
    </section>

    <section class="set-card">
      <div class="set-card-head">
        <div>
          <h3>System checks</h3>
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
        <code>browsie doctor</code>
        <button type="button" class="btn ghost sm" data-copy-cli="browsie doctor">${icon("copy", "sm")}</button>
      </div>
    </section>`);
  },

  advanced: () => setPage("Advanced", "You can leave all of this as it is.", renderSetGroups((i) => setTabOf(i) === "advanced")),
};

function renderSetGroups(keep) {
  return (state.settingsData?.groups || []).filter((g) => setItems().some((i) => i.group === g.key && keep(i))).map((g) => `
    <section class="set-card">
      <div class="set-card-head"><div><h3>${esc(g.label)}</h3>${g.help ? `<p>${esc(g.help)}</p>` : ""}</div></div>
      ${setRows((i) => i.group === g.key && keep(i))}
    </section>`).join("");
}

function renderSetFound(q) {
  const found = renderSetGroups((i) => [i.label, i.key, i.help || ""].some((t) => t.toLowerCase().includes(q)));
  const pages = SET_TABS.filter(([, label, , words]) => label.toLowerCase().includes(q) || ` ${words}`.includes(` ${q}`));
  return setPage("Search", "", `${pages.length ? `<div class="set-found">${pages.map(([id, label, ic]) => `<button type="button" class="btn subtle sm" data-settings-tab="${id}">${icon(ic, "sm")} ${label}</button>`).join("")}</div>` : ""}
    ${found || (pages.length ? "" : `<p class="hc-detail">No setting matches “${esc(state.settingsSearch)}”.</p>`)}`);
}

// The model that picks the clicks ([use] click)
function renderClickRow() {
  const cfg = state.configData || {}, clickUse = cfg.use?.click || "";
  const openaiCustomNames = Object.entries(cfg.engines || {}).filter(([, e]) => e.type === "openai").map(([n]) => n);
  const cmQ = state.clickModelSearch.trim().toLowerCase();
  const filteredClickOr = cmQ
    ? state.orModels.filter((m) => (m.id || "").toLowerCase().includes(cmQ) || (m.label || "").toLowerCase().includes(cmQ)).slice(0, 20)
    : state.orModels.slice(0, 12);
  return setRow("Model that picks the clicks", clicksIncluded() ? "It comes with the AI included: nothing to do here." : "Jev is the one Browsie is made for.", `
          <div class="picker click-picker" id="picker-click-model">
            <button type="button" class="picker-btn sel-btn" data-picker-toggle="picker-click-model" aria-haspopup="listbox" aria-expanded="false">
              <span class="sel-btn-txt">${esc(shortDecisionLabel(clickUse))}</span>
              ${icon("chevron-down", "sm")}
            </button>
            <div class="picker-menu down sel-menu" role="listbox" data-keep-open>
              ${state.orModels.length ? `<input class="picker-search" id="in-click-cat-search" value="${esc(state.clickModelSearch)}" placeholder="Search ${state.orModels.length} OpenRouter models...">` : ""}
              <button type="button" class="picker-opt${clickUse === "jev" ? " active" : ""}" role="option" data-set-click-model="jev">
                <span>Jev (TypeSafe)</span><span class="picker-hint">built-in</span>
              </button>
              ${openaiCustomNames.map((n) => `
                <button type="button" class="picker-opt${clickUse === n ? " active" : ""}" role="option" data-set-click-model="${esc(n)}">
                  <span>${esc(n)}</span><span class="picker-hint">custom API</span>
                </button>
              `).join("")}
              ${filteredClickOr.length ? `
                <div class="picker-sep"></div>
                ${filteredClickOr.map((m) => `
                  <button type="button" class="picker-opt${clickUse === m.id ? " active" : ""}" role="option" data-set-click-model="${esc(m.id)}">
                    <span>${esc(cleanLabel(m.label || m.id))}</span><span class="picker-hint">OpenRouter</span>
                  </button>
                `).join("")}
              ` : ""}
            </div>
          </div>`);
}

// Every AI that can do a task, one by one: what most people never open
function renderEnginesCard(runUse) {
  const cfg = state.configData || { use: {}, engines: {}, pending: false };
  const customEngines = Object.entries(cfg.engines || {});
  const customNames = new Set(customEngines.map(([n]) => n));
  const builtInEngines = [...state.engines.filter((e) => !e.full && !customNames.has(e.key))]
    .sort((a, b) => (b.default ? 1 : 0) - (a.default ? 1 : 0));
  const hiddenDetails = Array.isArray(cfg.hidden_details) ? cfg.hidden_details : [];
  return `
    <details class="steps-disclosure" data-det-key="all-ais"${state.showAddEngine ? " open" : ""}>
      <summary>${icon("chevron-right", "sm")}<span>All the AIs (${customEngines.length + builtInEngines.length})</span></summary>
      <div class="steps-disclosure-body all-ais">
      <div class="set-card-head">
        <p class="hc-detail">Add one, change it, or take it off the list. They are kept in config.toml.</p>
        ${cfg.pending ? `<span class="state-chip warn">Saving...</span>` : ""}
        <button type="button" class="btn subtle sm" id="btn-toggle-add-eng">${icon("plus", "sm")} Add an AI</button>
      </div>

      ${state.showAddEngine ? renderAddEngineBuilder() : ""}

      <div class="flat-list">
        ${customEngines.map(([name, tbl]) => {
          const isDef = runUse === name;
          const canRun = tbl.type === "harness" || (tbl.type === "command" && tbl.unguarded);
          const badge = tbl.type === "harness" ? tbl.harness : tbl.type;
          const meta = tbl.type === "harness"
            ? `${tbl.provider ? `${tbl.provider}/` : ""}${tbl.model}${tbl.effort ? ` (${tbl.effort})` : ""}`
            : tbl.type === "openai"
              ? `${tbl.base_url} (${tbl.model})`
              : (tbl.command || []).join(" ");
          return `
            <div class="flat-row">
              <div class="flat-row-info">
                <div class="set-row-lbl">${esc(tbl.label || name)} <span class="state-chip mut">${esc(badge)}</span></div>
                <div class="eng-meta">${esc(name)} · ${esc(meta)}</div>
              </div>
              <div class="acct-acts">
                ${canRun ? (isDef ? `<span class="state-chip ok">Default</span>` : `<button type="button" class="btn subtle sm" data-set-run-default="${esc(name)}">Set default</button>`) : ""}
                ${tbl.type === "openai" ? `<button type="button" class="btn ghost sm" data-use-click-eng="${esc(name)}">Use for clicks</button>` : ""}
                ${tbl.removable !== false ? `<button type="button" class="btn ghost sm" data-edit-custom-eng="${esc(name)}">Edit</button>` : ""}
                ${tbl.removable !== false ? `<button type="button" class="btn ghost sm" data-rm-custom-eng="${esc(name)}">Remove</button>` : ""}
              </div>
            </div>
          `;
        }).join("")}
        ${builtInEngines.map((e) => {
          const isDef = runUse ? e.key === runUse : Boolean(e.default);
          const shortLbl = compactEngineLabel(e.label);
          const extraMeta = cleanLabel(e.label) !== shortLbl ? `${e.key} · ${cleanLabel(e.label)}` : e.key;
          return `
            <div class="flat-row">
              <div class="flat-row-info">
                <div class="set-row-lbl" title="${esc(cleanLabel(e.label))}">${esc(shortLbl)} <span class="state-chip mut">${esc(e.harness)}</span></div>
                <div class="eng-meta">${esc(extraMeta)}</div>
              </div>
              <div class="acct-acts">
                ${isDef ? `<span class="state-chip ok">Default</span>` : `<button type="button" class="btn subtle sm" data-set-run-default="${esc(e.key)}">Set default</button>`}
                <button type="button" class="btn ghost sm" data-hide-builtin-eng="${esc(e.key)}" data-eng-lbl="${esc(shortLbl)}">Remove</button>
              </div>
            </div>
          `;
        }).join("")}
        ${!customEngines.length && !builtInEngines.length ? `<p class="hc-detail">No active engines. Add one above or restore a built-in below.</p>` : ""}
      </div>

      ${hiddenDetails.length ? `
        <details class="steps-disclosure" data-det-key="hidden-engs">
          <summary>
            ${icon("chevron-right", "sm")}
            <span>Hidden built-in engines (${hiddenDetails.length})</span>
          </summary>
          <div class="steps-disclosure-body">
            <div class="flat-list">
              ${hiddenDetails.map((he) => `
                <div class="flat-row">
                  <div class="flat-row-info">
                    <div class="set-row-lbl">${esc(compactEngineLabel(he.label))} ${he.harness ? `<span class="state-chip mut">${esc(he.harness)}</span>` : ""}</div>
                    <div class="eng-meta">${esc(he.key)}</div>
                  </div>
                  <button type="button" class="btn subtle sm" data-restore-eng="${esc(he.key)}">Restore</button>
                </div>
              `).join("")}
            </div>
            ${hiddenDetails.length > 1 ? `<div style="margin-top:8px"><button type="button" class="btn ghost sm" id="btn-restore-all-eng">Restore all built-ins</button></div>` : ""}
          </div>
        </details>
      ` : ""}
      </div>
    </details>`;
}

function renderSettingsScreen() {
  const sd = state.settingsData, q = state.settingsSearch.trim().toLowerCase();
  const root = !state.settingsTab, tab = state.settingsTab || "general", title = SET_TABS.find(([id]) => id === tab)[1];
  const dirtyCount = Object.keys(state.settingsDirty).length + state.settingsErase.size;
  const note = sd?.pending?.length ? "Saving..." : sd?.applied?.error ? `Not saved: ${sd.applied.error}` : "";
  return `
    <header class="view-head flat set-head">
      <div class="vh-row">
        <div class="vh-left">
          ${root ? "" : `<button type="button" class="icon-btn vh-back" data-set-back aria-label="${SET_UNDER[tab] ? "Plan and usage" : "All settings"}">${icon("chevron-left", "sm")}</button>`}
          <h1 class="vh-title">Settings${root ? "" : `<span class="set-here">${title}</span>`}</h1>
        </div>
        ${note ? `<div class="vh-right"><span class="section-meta" role="status">${esc(note)}</span></div>` : ""}
      </div>
    </header>
    <div class="set-layout${q ? " searching" : root ? " at-root" : ""}">
      <nav class="set-nav" aria-label="Settings">
        <label class="set-search">${icon("search", "sm")}<input id="in-set-filter" value="${esc(state.settingsSearch)}" placeholder="Search" aria-label="Search the settings" autocomplete="off" spellcheck="false"></label>
        <div class="set-nav-list">
          ${SET_TABS.filter(([id]) => !SET_UNDER[id]).map(([id, label, ic]) => {
            const [says, look] = setTabSays(id), here = id === (SET_UNDER[tab] || tab) && !q;
            return `<button type="button" class="set-nav-row${here ? " active" : ""}" data-settings-tab="${id}"${here && !root ? ` aria-current="page"` : ""}>${icon(ic, "sm")}<span class="set-nav-txt"><span>${label}</span>${says ? `<small>${esc(says)}</small>` : ""}</span>${look ? `<i class="set-nav-dot" role="img" aria-label="Needs a look"></i>` : ""}${icon("chevron-right", "sm set-nav-go")}</button>`;
          }).join("")}
          <button type="button" class="set-nav-row ph" data-go-memory>${icon("bookmark", "sm")}<span class="set-nav-txt"><span>Memory</span><small>Your habits, and what was already sent</small></span>${icon("chevron-right", "sm set-nav-go")}</button>
        </div>
      </nav>
      <div class="feed-scroll set-body">
        <div class="feed-inner padded-bottom">
          ${q ? renderSetFound(q) : SET_PAGES[tab]()}
          <div class="sticky-save${dirtyCount > 0 ? " show" : ""}" id="sticky-save">
            <span id="sticky-save-txt">${dirtyCount} unsaved change${dirtyCount > 1 ? "s" : ""}</span>
            <div class="hc-acts">
              <button type="button" class="btn ghost sm" id="btn-discard-set">Discard</button>
              <button type="button" class="btn pri sm" id="btn-save-set">Save</button>
            </div>
          </div>
        </div>
      </div>
    </div>
  `;
}

// ---------- THE AI AND THE SAMPLE ----------
const SMALL_IS_ENOUGH = "A small, fast model is enough, such as Claude Haiku at low effort.";
const AI_LINKS = { claude: ["Claude Code", "https://claude.com/claude-code"], opencode: ["OpenCode", "https://opencode.ai"] };

function chosenAi() {
  return state.configData?.use?.run || state.engines.find((e) => !e.full && e.default)?.key || "";
}

// One ready-made choice per AI found on this computer, named with its model; the rest is in Settings
function foundAis() {
  const here = (id) => state.harnesses.some((h) => h.id === id && h.kind === "harness" && h.installed);
  const pick = (id) => state.engines.find((e) => !e.full && !e.custom && e.harness === id);
  const out = [];
  const claude = state.engines.find((e) => e.key === "haiku") || pick("claude");   // small and fast is enough (docs/engines.md)
  if (here("claude") && claude) out.push({ key: claude.key, name: "Claude Code", model: shortEngineLabel(claude.key) });
  if (here("agy") && pick("agy")) out.push({ key: pick("agy").key, name: "Antigravity", model: shortEngineLabel(pick("agy").key).replace(/^Antigravity\W+/, "") });
  if (here("opencode")) {
    const paid = (state.settingsData?.items || []).some((i) => i.key === "OPENROUTER_API_KEY" && i.set) && pick("opencode");
    const own = (state.harnesses.find((h) => h.id === "opencode").providers || []).find((p) => p.id === "opencode")?.models || [];
    const m = own.find((x) => /free/i.test(x.id)) || own[0];
    if (paid) out.push({ key: paid.key, name: "OpenCode", model: shortEngineLabel(paid.key) });
    else if (m) out.push({ key: `opencode/${m.id}`, name: "OpenCode", model: m.label });
  }
  if (here("pi") && pick("pi")) out.push({ key: pick("pi").key, name: "Pi", model: "local model" });
  return out;
}

// The host writes the choice: a request sent before that would be read by nobody
async function chooseAi(key) {
  if (key === "plus") keepOwnAi();
  await apiCall("PUT", "/api/config", { use: { run: key } });
  state.composer.engine = key;
  localStorage.setItem("browsie_engine", key);
  state.configData = { ...(state.configData || {}), pending: true };
  render();
  for (let i = 0; i < 20 && state.configData?.pending; i++) {
    await new Promise((r) => setTimeout(r, 400));
    await refreshConfig(false).catch(() => {});
  }
}

// ---------- THE AI INCLUDED (plus.py) ----------
const PLUS_PRIVACY = "Your task and the pages it reads go through Browsie's server to the AI. Neither keeps them.";
const plusBusy = () => Boolean(state.plus?.pending || state.plus?.busy);

// The host asks the server: wait for its word. A page to open gets its tab at the click, or the browser blocks it.
async function plusDo(action, value = "") {
  const age = hostAge();
  if (age !== null && age > 60) {
    state.plus = { ...(state.plus || {}), error: "Browsie's background service does not answer. Start it again, then try." };
    render();
    return false;
  }
  const pays = action === "plus" || action === "topup", tab = pays ? window.open("about:blank", "_blank") : null;
  const asked = Date.now() / 1000;
  if (tab) {
    tab.document.title = "Payment";
    Object.assign(tab.document.body.style, { font: "16px system-ui, sans-serif", margin: "40vh auto 0", textAlign: "center", colorScheme: "light dark" });
    tab.document.documentElement.style.colorScheme = "light dark";
    tab.document.body.textContent = "Opening the payment page...";
  }
  state.plus = { ...(state.plus || {}), pending: true, error: "" };
  render();
  try {
    await apiCall("PUT", "/api/plus", { action, value });
    for (let i = 0; i < 600 && plusBusy(); i++) {
      await new Promise((r) => setTimeout(r, 500));
      const was = state.plus?.busy;
      state.plus = await getJson("/api/plus").catch(() => state.plus);
      if (state.plus?.busy !== was) render();
    }
  } catch (err) { state.plus = { ...(state.plus || {}), pending: false, error: err.message }; }
  const link = state.plus?.link;
  if (pays && link && link.at > asked - 60 && !state.plus.error) {
    plusAway();
    if (tab) { tab.opener = null; tab.location = link.url; }
  } else {
    tab?.close();
    if (pays && !state.plus.error) state.plus = { ...state.plus, pending: false, error: "The payment page did not open. Try again in a moment." };
  }
  render();
  return !state.plus?.error;
}

// Gone to the payment company: each time this page is back in front, look again, until something changed or an hour has passed.
const plusHas = () => { const a = state.plus?.account || {}; return [a.plan, a.extra, a.ends_at].join(); };
function plusAway() { state.plusPaying = { until: Date.now() + 3600e3, had: plusHas() }; }
async function plusLook() {
  const p = state.plusPaying;
  if (!p || plusBusy()) return;
  if (Date.now() > p.until) { state.plusPaying = null; return; }
  await plusDo("refresh").catch(() => {});
  if (plusHas() === p.had) return;
  state.plusPaying = null;
  const a = state.plus?.account;   // just paid: it does the tasks from now on
  if (a && (a.plan === "plus" || a.extra) && !a.ends_at && chosenAi() !== "plus") {
    keepOwnAi();
    await chooseAi("plus").then(() => toast("Thank you. The AI included does your tasks from now on.")).catch(() => {});
  }
}
window.addEventListener("focus", plusLook);
// Browsie was closed while they paid (a phone, the same tab): opened again, it looks by itself. Once a page: later, the tab that opens needs the link.
function plusReopened() {
  const link = state.plusSeen ? null : state.plus?.link;
  state.plusSeen = true;
  if (link && Date.now() / 1000 - link.at < 3600) { plusAway(); plusLook(); }
}

// The host writes the code and starts again on it
async function plusReady(chosen = false) {
  for (let i = 0; i < 40 && !((!chosen || state.configData?.use?.run === "plus") && state.engines.some((e) => e.key === "plus")); i++) {
    await new Promise((r) => setTimeout(r, 500));
    await refreshConfig(false).catch(() => {});
  }
  render();
}

// The AI they had: « Plan and usage » gives it back in one click
const keepOwnAi = () => { const own = chosenAi(); if (own && own !== "plus") localStorage.setItem("browsie_own_ai", own); };

async function startPlus(action = "trial", value = "") {
  keepOwnAi();
  if (!await plusDo(action, value)) return false;
  await plusReady(true);
  state.composer.engine = "plus";
  localStorage.setItem("browsie_engine", "plus");
  render();
  return true;
}

// A task stopped because nothing is left of the AI included: the way out is in Settings, not in « Retry »
// (a long page can be refused with a few percent left: then the words of the error say it)
const plusUsedUp = (t) => {
  const a = state.plus?.account;
  return Boolean(t.launch_engine === "plus" && a && !a.extra && (!a.left_percent || (a.left_percent < 10 && /AI included is (used up|stopped)/.test(t.launch_error || ""))));
};
const plusWayOut = () => `<button type="button" class="btn pri sm" data-incl-open>${{ plus: "Top up", unpaid: "Fix the payment" }[state.plus.account.plan] || "Subscribe or top up"}</button>`;

const plusDay = (d) => new Date(d).toLocaleDateString("en-GB", { day: "numeric", month: "long" });
function plusLeft(a) {
  if (a.plan === "unpaid") return `Your last payment did not go through.${a.extra ? " You are using your top-up." : ""}`;
  if (a.plan === "ended" || (!a.left_percent && a.plan === "trial")) return a.extra ? "You are using your top-up." : "Nothing left.";
  const left = a.left_percent ? `${a.left_percent}% left` : a.extra ? "You are using your top-up" : "Nothing left";
  if (a.plan === "trial") return `Free try: ${left}.`;
  return `${left} this month. ${a.ends_at ? `It stops on ${plusDay(a.ends_at)}.` : `Full again on ${plusDay(a.renews_at)}.`}`;
}

// The same subscription on another computer, or found again after this one was lost
function renderPlusMore(a, off) {
  const p = state.plus, open = state.plusMore, mine = a && (a.plan === "plus" || a.plan === "unpaid" || a.extra);
  const buys = p.purchases ? `<a href="${esc(p.purchases)}" target="_blank" rel="noopener">the invoices page</a>` : "the invoices page";
  const line = (title, help, ctrl) => `<div class="set-row"><div class="set-row-info"><div class="set-row-lbl">${title}</div><div class="set-row-help">${help}</div></div><div class="set-row-ctrl">${ctrl}</div></div>`;
  const ask = (what, label) => `<button type="button" class="btn ghost sm" data-incl-more="${what}"${off}>${label}</button>`;
  return `<section class="plus-more">${open === "share" && state.plusCode
    ? line("Your code", "Paste it in Browsie on your other computer, on this same page. Both share what is left. Keep it to yourself: whoever has it can use it, and can see the email you paid with.",
      `<input class="set-input" id="plus-code" readonly value="${esc(state.plusCode)}" aria-label="Your code"><button type="button" class="btn subtle sm" data-incl-copy>Copy</button>`)
    : open === "have"
      ? line("Your code, or your recovery key", `The code is in Browsie on your other computer. Lost it? The recovery key is on every invoice you got by email, and on ${buys}. It gives you a new code, and the old one stops.`,
        `<input class="set-input" id="plus-value" autocomplete="off" spellcheck="false" maxlength="200" aria-label="Your code, or your recovery key" value="${esc(state.plusValue || "")}"><button type="button" class="btn pri sm" data-incl-use${off}>Use it</button>`)
      : ""}
    <div class="plus-acts">${mine && open !== "share" ? ask("share", "Use it on another computer") : ""}${open !== "have" ? ask("have", mine ? "Use another code" : "Already subscribed?") : ""}${open ? ask("", "Close") : ""}</div></section>`;
}

// ---------- THE PROXY ACCOUNT (the page Undercover) ----------
// The account is the person's own, at the partner's (settings.GROUP_CTA) or anywhere else. The country rides in PROXY_PARAMS, as the partner wants it
const COUNTRIES = "AD AE AF AG AI AL AM AO AR AS AT AU AW AZ BA BB BD BE BF BG BH BI BJ BM BN BO BR BS BT BW BY BZ CA CD CF CG CH CI CL CM CN CO CR CU CV CW CY CZ DE DJ DK DM DO DZ EC EE EG ER ES ET FI FJ FM FO FR GA GB GD GE GF GH GI GL GM GN GP GQ GR GT GU GW GY HK HN HR HT HU ID IE IL IM IN IQ IR IS IT JE JM JO JP KE KG KH KI KM KN KR KW KY KZ LA LB LC LI LK LR LS LT LU LV LY MA MC MD ME MG MH MK ML MM MN MO MQ MR MS MT MU MV MW MX MY MZ NA NC NE NG NI NL NO NP NR NZ OM PA PE PF PG PH PK PL PR PS PT PW PY QA RE RO RS RU RW SA SB SC SD SE SG SI SK SL SM SN SO SR SS ST SV SX SY SZ TC TD TG TH TJ TL TM TN TO TR TT TV TW TZ UA UG US UY UZ VA VC VE VG VI VN VU WS YE YT ZA ZM ZW".split(" ");
const countryNames = new Intl.DisplayNames(["en"], { type: "region" });
const COUNTRY_AKA = { uk: "gb", england: "gb", usa: "us", "united states of america": "us", turkey: "tr", holland: "nl", "czech republic": "cz" };
const countryCode = (name) => { const t = String(name || "").trim().toLowerCase(), n = COUNTRY_AKA[t] || t; return n ? COUNTRIES.find((c) => c.toLowerCase() === n || countryNames.of(c).toLowerCase() === n) || null : ""; };
function countryHere() {   // from the clock of this screen: the language of a browser says less (many read in English)
  const tz = Intl.DateTimeFormat().resolvedOptions().timeZone;
  return COUNTRIES.find((c) => { try { const l = new Intl.Locale(`und-${c}`); return (l.getTimeZones?.() || l.timeZones || []).includes(tz); } catch { return false; } }) || "";
}
const proxyValue = (key) => settingPreValue(setItems().find((i) => i.key === key) || {});
const isPartner = (host) => /(^|\.)dataimpulse\.com(:\d+)?$/i.test(host || "");   // (a port kept by an older version: saving again drops it)
const proxyCountry = (params) => (/(?:^|__|;)cr\.([a-z]{2})/i.exec(params || "") || ["", ""])[1].toUpperCase();
function proxyParams(params, country) {   // "__cr.fr;sessttl.120": what else was in it stays
  const rest = String(params || "").replace(/^__/, "").split(";").filter((x) => x && !/^cr\./i.test(x));
  if (!rest.some((x) => /^sessttl\./i.test(x))) rest.push("sessttl.120");   // one address for a whole read, two hours at most
  return `__${[country && `cr.${country.toLowerCase()}`, ...rest].filter(Boolean).join(";")}`;
}
// A whole line pasted in one box (login:password@server:823, server:823:login:password, a curl example): each part goes in its own.
// The login alone, copied with its country (login__cr.de), is split too: the country has its own box
function proxyLine(text) {
  const t = String(text || "").trim().replace(/\b(https?|socks5h?):\/\//gi, ""), server = "((?:[a-z0-9-]+\\.)+[a-z]{2,}|\\d{1,3}(?:\\.\\d{1,3}){3})(?::(\\d{2,5}))?";
  if (/\s/.test(t) && !/^curl\s/i.test(t)) return null;
  const is = (re) => new RegExp(re, "i").exec(t);
  let got = null, m = is(`^${server}[:@]([^\\s:@]+):(\\S+)$`);
  if (m && m[2]) got = { user: m[3], pass: m[4], host: m[1] };
  if (!got && (m = is(`(?:^|[\\s"'])([^\\s:@/"']+):([^\\s"']+)@${server}(?=$|[\\s"'/])`))) got = { user: m[1], pass: m[2], host: m[3] };
  if (!got && (m = is(`^([^\\s:]+):([^\\s:]+):${server}$`)) && m[4]) got = { user: m[1], pass: m[2], host: m[3] };
  if (!got && /^[^\s:@]+__[a-z]+\.\S+$/i.test(t)) got = { user: t, pass: "", host: "" };
  if (!got) return null;
  const [user, ...params] = got.user.split("__");
  return { ...got, host: got.host.toLowerCase(), user, country: proxyCountry(`__${params.join("__")}`) };
}
const proxyBusy = () => Boolean(state.proxyJoining || state.health?.undercover?.provider?.checking);

function renderProxyForm(cta, on) {
  const f = state.proxyForm, off = proxyBusy() ? " disabled" : "", keep = on ? "Unchanged" : "";
  const now = proxyValue("PROXY_PARAMS"), code = on || now ? proxyCountry(now) : countryHere(), country = f.country ?? (code ? countryNames.of(code) : "");
  const box = (id, label, value, more = "", cls = "") => `<label class="prox-in"><span>${label}</span><input type="text" class="set-input${cls}" id="${id}" autocomplete="off" data-1p-ignore data-lpignore="true" spellcheck="false" maxlength="400" value="${esc(value)}"${more}${off}></label>`;
  return `<form class="prox-form" id="proxy-form">
    ${box("prox-user", "Login", f.user || "", ` placeholder="${esc(keep)}"`)}
    ${box("prox-pass", "Password", f.pass || "", ` placeholder="${esc(keep)}"`, " secret")}
    ${box("prox-country", "Pages open from", country, ` list="prox-countries" placeholder="Any country"`)}
    <datalist id="prox-countries">${COUNTRIES.map((c) => countryNames.of(c)).sort().map((n) => `<option value="${esc(n)}"></option>`).join("")}</datalist>
    <button type="submit" class="btn ${on || f.user && f.pass ? "pri" : "subtle"} sm" id="prox-go"${off}>${proxyBusy() ? "Checking..." : on ? "Save" : "Connect"}</button>
    ${f.error ? `<p class="bad" role="alert">${esc(f.error)}</p>` : ""}
  </form>`;
}

// Saved, then tried by the host: the page waits for its answer (it restarts on the new login, and so may this page's server)
async function joinProxy(values) {
  state.proxyJoining = true;
  state.proxyForm.error = "";
  render();
  try {
    if (values) await apiCall("PUT", "/api/settings", { values });
    await apiCall("POST", "/api/undercover/check", {});
    if (values) state.proxyForm = {};
    for (let i = 0; i < 90; i++) {
      await new Promise((r) => setTimeout(r, 1000));
      const fresh = await Promise.all([refreshSettings(), refreshHealth()]).then(() => true).catch(() => false);
      if (fresh && !state.settingsData?.pending?.length && !state.health?.undercover?.provider?.checking) break;
    }
  } catch (err) { state.proxyForm.error = err.message; }
  state.proxyJoining = false;
  const ok = !state.proxyForm.error && state.health?.undercover?.provider?.ok && !proxyLacks();
  if (ok) $('details[data-det-key="proxy-login"]')?.removeAttribute("open");   // done: folded again
  render();
  if (ok) toast("Connected. Browsie can go undercover.");
}
function bindProxyForm(stage) {
  const form = $("#proxy-form", stage), f = state.proxyForm;
  stage.querySelectorAll("[data-prox-check]").forEach((b) => b.addEventListener("click", () => joinProxy(null)));
  if (!form) return;
  const user = $("#prox-user", form), pass = $("#prox-pass", form), country = $("#prox-country", form);
  const typed = () => {
    Object.assign(f, { user: user.value, pass: pass.value, error: "" });
    if (proxyLacks()) {   // the one button that stands out is the next thing to do
      const ready = Boolean(f.user && f.pass), look = (b, pri) => { b?.classList.toggle("pri", pri); b?.classList.toggle("subtle", !pri); };
      look($("#prox-go", form), ready); look($("#prox-open", stage), !f.user && !f.pass);
    }
  };
  for (const box of [user, pass]) {
    box.addEventListener("input", typed);
    box.addEventListener("paste", (e) => {
      const got = proxyLine(e.clipboardData?.getData("text"));
      if (!got || (!got.host && box === pass)) return;
      e.preventDefault();
      if (got.host && !isPartner(got.host)) {   // never sent to a server the page does not show
        Object.assign(f, { user: user.value, pass: pass.value, error: `This login is for ${got.host}. To use it, open “${proxyLacks() ? "I have another provider" : "Another provider, and rare settings"}” below.` });
        render();
        return;
      }
      user.value = got.user; pass.value = got.pass || pass.value; if (got.host) f.host = got.host;
      if (got.country) country.value = f.country = countryNames.of(got.country);
      typed();
      if (got.pass) toast("Login and password filled in");
    });
  }
  country.addEventListener("input", () => { f.country = country.value; });
  form.addEventListener("submit", (e) => {
    e.preventDefault();
    const code = countryCode(country.value), had = proxyValue("PROXY_HOST"), host = f.host || (isPartner(had) && had) || (state.settingsData?.groups || []).find((g) => g.key === "proxy")?.cta?.host;
    const lacks = (v, key) => !v.trim() && !isSet(key), values = { PROXY_HOST: host };
    f.error = lacks(user.value, "PROXY_USER") || lacks(pass.value, "PROXY_PASS") ? "Both the login and the password are needed." : code === null ? "Pick a country from the list, or leave it empty." : "";
    if (f.error) { f.country = country.value; render(); return; }
    if (user.value.trim()) values.PROXY_USER = user.value.trim().split("__")[0];   // its country is in the box beside
    if (pass.value.trim()) values.PROXY_PASS = pass.value.trim();
    const params = isPartner(had) ? proxyValue("PROXY_PARAMS") : "";   // another provider's own words mean nothing here
    if (!isPartner(had) || code !== proxyCountry(params)) values.PROXY_PARAMS = proxyParams(params, code);   // same country: left as it was written
    joinProxy(values);
  });
}

// The two ways to make Browsie work, side by side: what each costs, and which one works now
function renderPlans() {
  const p = state.plus;
  if (!p?.offered) return "";
  const a = p.account, busy = plusBusy() || Boolean(state.configData?.pending), run = chosenAi(), off = busy ? " disabled" : "";
  const { prices = {}, tasks = {} } = a || p.offer || {}, free = p.offer?.tasks?.trial;
  const paid = a?.plan === "plus", unpaid = a?.plan === "unpaid", empty = a && !a.left_percent && !a.extra, used = run === "plus", mine = run && !used;
  const back = used && state.engines.find((e) => e.key === localStorage.getItem("browsie_own_ai") && !e.full);
  const btn = (act, label, kind = "subtle") => `<button type="button" class="btn ${kind} sm" data-incl="${act}"${off}>${label}</button>`;
  const inUse = `<span class="state-chip ok">In use</span>`, warn = unpaid ? "Payment failed" : empty ? "Used up" : "";
  const use = a && !used && !empty ? `<button type="button" class="btn pri sm" data-use-ai="plus"${off}>Use it for my tasks</button>` : "";
  return `
    <section class="plans" id="ai-included">
      <div class="plan${used ? " on" : ""}">
        <div class="plan-head"><h3>AI included</h3>${warn ? `<span class="state-chip warn">${warn}</span>` : used ? inUse : paid ? `<span class="state-chip mut">Subscribed</span>` : ""}</div>
        <div class="plan-price">${esc(prices.plus || "")}</div>
        ${a ? `<div class="plan-left"><div class="plus-bar${a.left_percent < 10 ? " low" : ""}" role="img" aria-label="${a.left_percent}% left"><i style="width:${a.left_percent}%"></i></div><p>${esc(plusLeft(a))}</p></div>`
          : `<p>Everything is ready: the AI and the clicks. No key, nothing to install. Only going undercover, which is optional, needs an account of yours.</p>`}
        <p>About ${tasks.plus} tasks a month. Long ones count for more.</p>
        ${p.busy || p.pending ? `<p role="status">${esc(p.busy || "One moment...")}</p>` : ""}
        ${p.error ? `<p class="bad" role="alert">${esc(p.error)}</p>` : ""}
        ${state.plusPaying && p.link && !busy && Date.now() / 1000 - p.link.at < 900 ? `<p>The page did not open? <a href="${esc(p.link.url)}" target="_blank" rel="noopener">Open it here</a>.</p>` : ""}
        <div class="plus-acts">
          ${a ? "" : btn("trial", "Try it free", "pri")}
          ${unpaid && p.purchases ? `<a class="btn pri sm" href="${esc(p.purchases)}" target="_blank" rel="noopener" data-incl-away>Fix the payment</a>` : use}
          ${paid || unpaid ? "" : btn("plus", "Subscribe", a && !use ? "pri" : "subtle")}
          ${a ? btn("topup", `Top up, ${esc(prices.topup || "")}`) : ""}
          ${(paid || a?.plan === "ended") && p.purchases ? `<a class="btn ghost sm" href="${esc(p.purchases)}" target="_blank" rel="noopener" data-incl-away>Manage subscription</a>` : ""}
        </div>
        <small>${a ? tasks.topup ? `A top-up adds about ${tasks.topup} tasks, kept until you use them.` : "" : `The free try is about ${free} tasks, with no account and no card.`}</small>
      </div>
      <div class="plan${mine ? " on" : ""}">
        <div class="plan-head"><h3>Your own setup</h3>${mine ? inUse : ""}</div>
        <div class="plan-price">Free</div>
        <p>Your AI, your keys, your providers. Browsie takes nothing.</p>
        ${run ? "" : `<p>Claude Code, OpenCode, an OpenRouter key, or a model on this computer.</p>`}
        ${mine ? "" : `<div class="plus-acts">${back ? `<button type="button" class="btn subtle sm" data-use-ai="${esc(back.key)}"${off}>Use ${esc(shortEngineLabel(back.key))}</button>` : `<button type="button" class="btn subtle sm" data-settings-tab="ai">Choose my AI</button>`}</div>`}
      </div>
    </section>`;
}

// What Browsie works with now, in three: each has its page, where it is changed
const clicksIncluded = () => /included$/.test(state.decisionDefault);   // decision.INCLUDED
function renderParts() {
  const run = chosenAi(), clicks = state.decisionDefault, u = state.usage, n = state.cooldowns.length;
  const val = (k) => settingPreValue(setItems().find((i) => i.key === k) || {}), cap = Number(val("PROXY_BUDGET_GB")) || 0, lacks = proxyLacks(), away = !lacks;
  const when = { never: "Never", "if-blocked": "If a site blocks you", auto: "When it helps", always: "Always" }[val("UNDERCOVER") || "auto"];
  const by = state.harnesses.find((h) => h.id === state.engines.find((e) => e.key === run)?.harness)?.label;
  const over = away && cap && u?.proxy_gb >= cap, half = lacks > 0 && lacks < 3, says = away && state.health?.undercover?.provider, bad = says && says.ok === false;
  const gb = over ? `Limit reached: ${cap} GB in ${u.days} days` : away && u?.proxy_gb != null ? `${u.proxy_gb} GB ${cap ? `of ${cap} ` : ""}used in ${u.days} days` : "";
  const clicking = Boolean(clicks) && clicks !== "not configured", jev = /^Jev/.test(clicks || "");
  const noKey = jev && !clicksIncluded() && !isSet("TYPESAFE_API_KEY");
  const clickBy = clicksIncluded() ? "Nothing to set up" : jev ? noKey ? "No key in the settings" : "With your own key" : /OpenRouter/.test(clicks || "") ? "With your OpenRouter key" : /DECISION_PROVIDER=/.test(clicks || "") ? "Set outside the app" : clicking ? "Your own model" : "It needs a key";
  const part = (id, name, value, help, label, look = false) => `
      <button type="button" class="part" data-part="${id}" data-settings-tab="${id}">
        <span class="part-ball">${renderOrb({ color: "tangerine", mode: "none" }, 52, "idle", `part-${id}`, id === "undercover")}${id === "clicks" ? `<svg class="part-hand" viewBox="0 0 24 24" aria-hidden="true">${PATHS.cursor}</svg>` : ""}</span>
        <span class="part-txt"><span class="part-name">${name}</span><strong>${esc(value)}</strong><small${look ? ` class="look"` : ""}>${esc(help)}</small></span>
        <span class="part-go">${label}${icon("chevron-right", "sm")}</span>
      </button>`;
  return `<section class="parts" aria-label="What Browsie works with">
      ${part("ai", "Thinks with", run === "plus" ? "AI included" : run ? shortEngineLabel(run) : "No AI yet", run === "plus" ? "Nothing to set up" : run ? by ? `Through ${by}` : "Your own" : "Browsie needs one to work", run ? "Change" : "Choose", !run && state.loaded)}
      ${part("clicks", "Clicks with", jev ? "Jev" : clicking ? clickName(clicks) : "Nothing yet", clickBy, clicking && !noKey ? "Change" : "Set up", (!clicking || noKey) && state.loaded)}
      ${part("undercover", "Goes undercover", away ? when : half ? "Not finished" : "Off", half ? "Your provider's login is missing something" : bad ? says.text : over ? gb : n ? `${n} ${n === 1 ? "site" : "sites"} paused` : away ? gb || "With your provider" : "Optional, with an account of yours", away ? "Change" : "Set up", over || half || bad)}
    </section>`;
}

// The two ways, what it works with, then what each AI did lately
const workTime = (s) => (s < 60 ? `${s} s` : s < 3600 ? `${Math.round(s / 60)} min` : `${Math.floor(s / 3600)} h ${Math.round((s % 3600) / 60)} min`);
function renderUsagePage() {
  const p = state.plus, a = p?.offered ? p.account : null, u = state.usage;
  const rows = u?.ais || [], gone = state.configData?.hidden_details || [],   // an AI taken off the list keeps its name
    name = (k) => (k === "plus" ? "AI included" : k ? shortEngineLabel(gone.find((h) => h.key === k)?.label || k) : "Asked from a terminal or another app");
  return setPage("Plan and usage", p?.offered ? "Two ways to use Browsie: with the AI included, or with your own setup. Switch whenever you like." : "", `
    ${renderPlans()}
    ${renderParts()}
    <section class="set-card">
      <div class="set-card-head"><div><h3>The last ${u?.days || 31} days</h3></div></div>
      ${rows.length ? `<table class="use-table"><thead><tr><th scope="col">AI</th><th scope="col">Tasks</th><th scope="col">Time at work</th></tr></thead><tbody>
        ${rows.map((r) => `<tr><th scope="row">${esc(name(r.ai))}</th><td>${r.tasks.toLocaleString("en-US")}</td><td>${r.seconds ? workTime(r.seconds) : ""}</td></tr>`).join("")}</tbody></table>`
        : `<p class="hc-detail">${u?.failed ? "Browsie could not count them. Open this page again in a moment." : u ? "No task yet." : "Counting..."}</p>`}
    </section>
    ${p?.offered ? `${renderPlusMore(a, plusBusy() ? " disabled" : "")}
    <p class="plans-note">With the AI included, your task and the pages it reads go through Browsie's server to the AI. Neither keeps them. <a href="https://browsie.dev/terms" target="_blank" rel="noopener">Terms</a> <a href="https://browsie.dev/legal" target="_blank" rel="noopener">Privacy</a></p>` : ""}`);
}

function sampleTask() {
  return [...state.activeTasks, ...state.inboxPreview].find((t) => t.launch_engine === "sample") || null;
}

async function startSample() {
  if (state.sampleBusy) return;
  const t = sampleTask(), eff = t && effectiveTaskState(t);
  if (t && !eff.ended && !eff.failed) { await openThread(t.id, { screen: "new", agent: null }); return; }
  state.sampleBusy = true;
  render();
  try {
    const r = await apiCall("POST", "/api/sample");
    await refreshInboxData();
    await openThread(r.id, { screen: "new", agent: null });
  } catch (err) { toast(err.message); } finally { state.sampleBusy = false; }
}

// ---------- ASKS POLLING ----------
// What a request became: its task opens in place, a planned one shows on its agent
async function openCreated(aid, res) {
  if (state.activeAsk?.id !== aid) return;
  const items = state.activeAsk.plan?.items || [];
  await Promise.all([refreshInboxData(), refreshSchedules()]);
  if (state.activeAsk?.id !== aid) return;
  const here = state.screen === "new" || state.screen === "agent";   // the person went elsewhere meanwhile: they stay there
  state.activeAsk = null;
  const made = Array.isArray(res?.created) ? res.created : [];
  const task = made.find((c) => c.kind === "task");
  if (!here) { render(); toast(res?.message || "Started"); return; }
  if (task) await openThread(task.id, { screen: "new", agent: null });
  else {
    await navigateTo("plans");
    toast(`Planned${items[0]?.when ? `: ${items[0].when}` : ""}`);
  }
  const warn = made.find((c) => c.warning);
  if (warn) toast(warn.warning);
}

async function pollAsk(aid) {
  let lost = 0;   // answers missed in a row: the app restarting, a phone changing network
  for (let i = 0; i < 240; i++) {
    if (!state.activeAsk || state.activeAsk.id !== aid) return;
    try {
      const a = await getJson(`/api/asks/${aid}`);
      if (!state.activeAsk || state.activeAsk.id !== aid) return;
      lost = 0;
      if (a.status === "creee") {   // `created` is written a moment after the status
        if (a.created?.length || a.message) { await openCreated(aid, a); return; }
        await new Promise((r) => setTimeout(r, 150));
        continue;
      }
      state.activeAsk = { ...state.activeAsk, ...a };
      render();
      if (a.status === "prete" && a.plan?.go && !a.message) { await new Promise((r) => setTimeout(r, 250)); continue; }   // it starts by itself
      if (a.status === "prete" || a.status === "erreur" || a.status === "annulee") return;
    } catch { if (++lost > 40) break; }
    await new Promise((r) => setTimeout(r, 500));
  }
  if (state.activeAsk?.id === aid) { state.activeAsk = { ...state.activeAsk, status: "erreur", message: "It is taking too long. Is Browsie running on the computer?" }; render(); }
}

// ---------- PICKERS & COMPOSER BINDING ----------
function closeAllPickers() {
  $$(".picker.open").forEach((el) => {
    el.classList.remove("open");
    el.querySelector("[data-picker-toggle]")?.setAttribute("aria-expanded", "false");
  });
  // after the click, not during it: drawing the page here removes the form before the browser submits it, and « Send » is lost
  setTimeout(flushPendingRender, 0);
}

// A menu keeps inside the page: past its edge it gave the page a scroll bar, which moved everything. It opens on the side with room.
function fitPicker(wrap) {
  const m = $(".picker-menu", wrap);
  if (!m) return;
  m.classList.remove("up");
  m.style.maxHeight = "";
  const view = (onPhone() && wrap.closest(".new-wrap") ? $("#shell") : wrap.closest(".new-wrap, .feed-scroll") || $("#stage")).getBoundingClientRect(), box = m.offsetParent.getBoundingClientRect();
  const below = Math.min(view.bottom, innerHeight) - box.bottom - 18, above = box.top - Math.max(view.top, 0) - 18, tall = m.offsetHeight;
  const up = !m.classList.contains("down") || (tall > below && below < 170 && above > below);
  if (m.classList.contains("down")) m.classList.toggle("up", up);
  const room = up ? above : below;
  if (tall > room) m.style.maxHeight = `${Math.max(140, Math.floor(room))}px`;
}

function reopenPickerById(id) {
  if (!id) return;
  const p = $(`#${id}`, $("#stage"));
  if (!p) return;
  p.classList.add("open");
  p.querySelector("[data-picker-toggle]")?.setAttribute("aria-expanded", "true");
  fitPicker(p);
}

function bindPickerToggles(root) {
  root.querySelectorAll("[data-picker-toggle]").forEach((b) => {
    b.addEventListener("click", (ev) => {
      ev.stopPropagation();
      const wrap = $(`#${b.dataset.pickerToggle}`, root);
      const wasOpen = wrap?.classList.contains("open");
      closeAllPickers();
      if (wrap && !wasOpen) {
        wrap.classList.add("open");
        b.setAttribute("aria-expanded", "true");
        fitPicker(wrap);
        wrap.querySelector(".picker-search")?.focus();
      }
    });
  });
  root.querySelectorAll("[data-keep-open]").forEach((el) => el.addEventListener("click", (ev) => ev.stopPropagation()));
}

function bindSharedEnginePicker(root) {
  root.querySelectorAll("[data-pick-engine]").forEach((b) => {
    b.addEventListener("click", () => {
      state.composer.engine = b.dataset.pickEngine;
      if (!hasMyClaudeVariant(state.composer.engine)) state.composer.full = false;
      localStorage.setItem("browsie_engine", state.composer.engine);
      state.engineCatalogSearch = "";
      closeAllPickers();
      render();
    });
  });
  const engSearch = $("#in-eng-cat-search", root);
  engSearch?.addEventListener("input", () => {
    state.engineCatalogSearch = engSearch.value;
    const pos = engSearch.selectionStart;
    render();
    reopenPickerById("picker-engine");
    const next = $("#in-eng-cat-search", $("#stage"));
    if (next) { next.focus(); next.setSelectionRange(pos, pos); }
  });
}

// The ball reads along: its eyes go down to the words and follow them
function watchBall(box) {
  const hero = box.closest(".new-hero");
  if (!hero) return;
  hero.toggleAttribute("data-typing", Boolean(box.value));
  hero.style.setProperty("--look", `${((box.value.length % 56) / 56) * 8 - 4}px`);
}

// « @le » in the words lists the accounts that match; the one picked becomes a chip, and the word goes.
// None is picked beforehand: Enter sends, so « follow @lea » never turns the person followed into the account used.
const AT_WORD = /(^|\s)@([\w.-]{0,30})$/;
function suggestAccounts(root, box) {
  const wrap = $("#picker-at", root);
  if (!wrap) return;
  const end = box.selectionStart, m = end === box.selectionEnd ? box.value.slice(0, end).match(AT_WORD) : null, q = m ? m[2].toLowerCase() : "";
  const fits = (x) => [x, ...x.split(/[@.\-_/\s]+/)].some((w) => w.toLowerCase().startsWith(q));
  const found = m ? [...state.accounts].sort(bySite).filter((a) => [a.handle || "", a.site, a.client || ""].some(fits)) : [];
  if (found.length && $(".picker.open:not(#picker-at)", root)) closeAllPickers();
  wrap.classList.toggle("open", Boolean(found.length));
  if (!found.length) return;
  const menu = $(".picker-menu", wrap), was = box.value, start = end - m[2].length - 1, stop = end + was.slice(end).match(/^[\w.-]*/)[0].length;   // the whole word goes, even from its middle
  menu.innerHTML = found.map((a) => accountOption(a)).join("");
  menu.scrollTop = 0;
  menu.querySelectorAll("[data-pick-target]").forEach((b) => b.addEventListener("click", () => {
    wrap.classList.remove("open");
    if (state.composer.target !== b.dataset.pickTarget) { state.composer.sites = ""; state.composer.shared = false; }
    Object.assign(state.composer, { target: b.dataset.pickTarget, account: b.dataset.pickAccount, text: was.slice(0, start) + was.slice(stop).replace(/^ /, "") });
    if (state.screen === "new") syncHash();
    render();
    const next = $("#comp-input", $("#stage"));
    next.focus();
    next.setSelectionRange(start, start);
    watchBall(next);
  }));
  fitPicker(wrap);
}

const growBox = (box) => { box.style.height = "auto"; box.style.height = `${Math.min(120, box.scrollHeight)}px`; };
const byStarter = () => { const w = state.composer.when; return Boolean(w.starter) && w.kind === "daily" && w.at === "08:00"; };   // an hour the person never chose

// Draw again with the + menu open, the keyboard where it was
function redrawPlus() {
  const f = document.activeElement, at = f?.closest?.("#picker-options") && [...f.attributes].find((x) => x.name.startsWith("data-"));
  const sel = at && `#picker-options [${at.name}="${CSS.escape(at.value)}"]`;
  render();
  reopenPickerById("picker-options");
  if (sel) $(sel, $("#stage"))?.focus({ preventScroll: true });
}

function bindNewTaskComposerEvents(root, targetProfileName) {
  bindSharedEnginePicker(root);
  bindFiles(root, "new");
  root.querySelectorAll("[data-pick-target]").forEach((b) => b.addEventListener("click", () => {
    if (state.composer.target !== b.dataset.pickTarget) { state.composer.sites = ""; state.composer.shared = false; }
    state.composer.target = b.dataset.pickTarget;
    state.composer.account = b.dataset.pickAccount || "";
    closeAllPickers();
    state.composer.panel = "";
    if (state.screen === "new") syncHash();
    render();
    const box = $("#comp-input", $("#stage"));
    box?.focus();
    box?.setSelectionRange(box.value.length, box.value.length);
  }));
  // the + menu: its pages are all there, a tap shows one
  const plus = $(".plus-menu", root), turn = (panel) => { state.composer.panel = panel; if (plus) { plus.dataset.panel = panel; plus.scrollTop = 0; } };
  $("[data-plus]", root)?.addEventListener("click", () => { turn(""); const w = $("#picker-options", root); if (w.classList.contains("open")) fitPicker(w); });
  root.querySelectorAll("[data-plus-go]").forEach((b) => b.addEventListener("click", () => {
    turn(b.dataset.plusGo);
    fitPicker($("#picker-options", root));
    const sub = $(`[data-sub="${b.dataset.plusGo}"]`, plus), fine = matchMedia("(pointer: fine)").matches;
    ((fine && $("#comp-acc-search", sub)) || $("button", sub))?.focus({ preventScroll: true });
  }));
  plus?.addEventListener("keydown", (e) => {
    const typing = e.target.matches("input"), search = e.target.matches(".picker-search");
    if (e.key === "Enter" && typing && !search) { e.preventDefault(); closeAllPickers(); $("[data-plus]", root)?.focus(); return; }   // it ends the setting, it does not send
    if (!["ArrowDown", "ArrowUp"].includes(e.key) || (typing && !search)) return;
    e.preventDefault();
    const list = [...plus.querySelectorAll("button, input")].filter((x) => x.offsetParent && !x.disabled);
    list[(list.indexOf(e.target) + (e.key === "ArrowDown" ? 1 : -1) + list.length) % list.length]?.focus();
  });
  $("#comp-acc-search", root)?.addEventListener("input", (e) => {
    const q = e.target.value.trim().toLowerCase();
    plus.querySelectorAll('[data-sub="account"] [data-pick-target]').forEach((o) => { o.hidden = Boolean(q) && !(o.dataset.find || "").includes(q); });
    $(".plus-none", plus).hidden = Boolean($('[data-sub="account"] [data-pick-target]:not([hidden])', plus));
  });
  $("#comp-acc-search", root)?.addEventListener("keydown", (e) => {
    if (e.key !== "Enter") return;
    e.preventDefault();
    plus.querySelector('[data-sub="account"] [data-pick-target]:not([hidden])')?.click();
  });
  const decSearch = $("#in-dec-cat-search", root);
  decSearch?.addEventListener("input", () => {
    state.decisionCatalogSearch = decSearch.value;
    const pos = decSearch.selectionStart;
    render();
    reopenPickerById("picker-options");
    const next = $("#in-dec-cat-search", $("#stage"));
    if (next) { next.focus(); next.setSelectionRange(pos, pos); }
  });
  root.querySelectorAll("[data-pick-decision]").forEach((b) => b.addEventListener("click", () => {
    state.composer.decision = b.dataset.pickDecision;
    state.decisionCatalogSearch = "";
    redrawPlus();
  }));
  bindWhen(root, state.composer.when, () => { redrawPlus(); }, () => { const c = $('[data-clear-opt="when"] span', root); if (c) c.textContent = whenSay(state.composer.when); });
  root.querySelectorAll("[data-settings-tab]").forEach((b) => b.addEventListener("click", () => openSettings(b.dataset.settingsTab)));
  root.querySelectorAll("[data-pick-egress]").forEach((b) => b.addEventListener("click", () => { const id = b.dataset.pickEgress; state.composer.egress = id === undercoverDefault(targetProfileName || state.composer.target) ? "" : id; redrawPlus(); }));
  $("#comp-sites", root)?.addEventListener("input", (e) => { state.composer.sites = e.target.value; });
  $("[data-toggle-quiet-flag]", root)?.addEventListener("click", () => { state.composer.quiet = !state.composer.quiet; redrawPlus(); });
  $("[data-toggle-auto-flag]", root)?.addEventListener("click", () => { state.composer.autofinish = !autoOn(state.composer.autofinish); redrawPlus(); });
  $("[data-toggle-shared-flag]", root)?.addEventListener("click", () => { state.composer.shared = !state.composer.shared; redrawPlus(); });
  $("[data-toggle-full-flag]", root)?.addEventListener("click", () => { state.composer.full = !state.composer.full; redrawPlus(); });
  root.querySelectorAll("[data-clear-opt]").forEach((b) => {
    b.addEventListener("click", () => {
      const k = b.dataset.clearOpt;
      if (k === "account") { state.composer.target = "auto"; Object.assign(state.composer, { account: "", sites: "", shared: false, egress: "", decision: "" }); if (state.screen === "new") syncHash(); }
      if (k === "full") state.composer.full = false;
      if (k === "when") state.composer.when = whenNew();
      if (k === "egress") state.composer.egress = "";
      if (k === "decision") state.composer.decision = "";
      if (k === "sites") state.composer.sites = "";
      if (k === "quiet") state.composer.quiet = false;
      if (k === "autofinish") state.composer.autofinish = false;
      if (k === "shared") state.composer.shared = false;
      render();
    });
  });

  const dropAsk = (keepText) => {   // closing it cancels it: a request on its way would start by itself
    const a = state.activeAsk;
    state.activeAsk = null;
    if (keepText && a) { state.composer.text = a.text; state.composer.autofinish = a.defaults?.autofinish ?? a.autofinish ?? null; state.composer.files = a.given || []; }
    render();
    if (a?.id) apiCall("POST", `/api/asks/${a.id}/cancel`).then(async (r) => {
      const task = r?.status === "creee" && (r.created || []).find((c) => c.kind === "task");
      if (!task || state.screen !== "new") return;
      if (keepText && state.composer.text === a.text) state.composer.text = "";
      await openThread(task.id, { screen: "new", agent: null });
      toast("It had just started. Stop it here, or tell it what to change.");
    }).catch(() => {});
    if (keepText) $("#comp-input", $("#stage"))?.focus();
  };
  $("#btn-ask-close", root)?.addEventListener("click", () => dropAsk(false));
  root.querySelectorAll("#btn-ask-edit").forEach((b) => b.addEventListener("click", () => dropAsk(true)));
  $("#btn-ask-as-written", root)?.addEventListener("click", async () => {
    const aid = state.activeAsk?.id;
    if (!aid) return;
    try { await openCreated(aid, await apiCall("POST", `/api/asks/${aid}/as-written`)); } catch (err) { toast(err.message); }
  });
  root.querySelectorAll("[data-ask-account]").forEach((b) => b.addEventListener("click", async () => {
    const aid = state.activeAsk?.id;
    if (!aid) return;
    root.querySelectorAll("[data-ask-account]").forEach((x) => { x.disabled = true; });
    try {
      const a = await apiCall("POST", `/api/asks/${aid}/account`, { item: Number(b.dataset.item), identity: b.dataset.askAccount });
      if (state.activeAsk?.id !== aid) return;
      state.activeAsk = { ...state.activeAsk, ...a };
      if (a.status === "creee") await openCreated(aid, a);
      else render();
    } catch (err) { toast(err.message); render(); }
  }));
  for (const [id, now] of [["#btn-ask-confirm", ""], ["#btn-ask-now", "?now=1"]]) $(id, root)?.addEventListener("click", async () => {
    const aid = state.activeAsk?.id;
    if (!aid) return;
    try {
      const res = await apiCall("POST", `/api/asks/${aid}/create${now}`);
      await openCreated(aid, res);
    } catch (err) { toast(err.message); }
  });

  const compForm = $("#composer-form", root);
  const compIn = $("#comp-input", root);
  compIn?.addEventListener("input", () => {
    state.composer.text = compIn.value;
    if (!compIn.value && byStarter()) { state.composer.when = whenNew(); render(); $("#comp-input", $("#stage"))?.focus(); return; }   // the starter goes with its words
    growBox(compIn);
    watchBall(compIn);
    suggestAccounts(root, compIn);
  });
  if (compIn?.value) growBox(compIn);
  // the caret moved: the list follows the word it is on, or closes
  compIn?.addEventListener("keyup", (e) => { if (["ArrowLeft", "ArrowRight", "Home", "End"].includes(e.key)) suggestAccounts(root, compIn); });
  compIn?.addEventListener("click", (e) => { if ($("#picker-at.open", root)) { e.stopPropagation(); suggestAccounts(root, compIn); } });
  compIn?.addEventListener("keydown", (e) => {
    const at = $("#picker-at.open", root), opts = at ? [...at.querySelectorAll("[data-pick-target]")] : [];
    if (!opts.length || !["ArrowDown", "ArrowUp", "Enter", "Tab", "Escape"].includes(e.key) || e.shiftKey) return;
    if (e.key === "Enter" && !opts.some((o) => o.classList.contains("active"))) { at.classList.remove("open"); return; }   // nothing picked: it sends
    e.preventDefault();
    e.stopImmediatePropagation();
    const i = opts.findIndex((o) => o.classList.contains("active"));
    if (e.key === "Escape") at.classList.remove("open");
    else if (e.key === "Enter" || e.key === "Tab") opts[Math.max(0, i)].click();
    else { const n = i < 0 ? (e.key === "ArrowDown" ? 0 : opts.length - 1) : (i + (e.key === "ArrowDown" ? 1 : -1) + opts.length) % opts.length; opts.forEach((o, k) => o.classList.toggle("active", k === n)); opts[n].scrollIntoView({ block: "nearest" }); }
  });
  compIn?.addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); compForm?.requestSubmit(); } });
  compForm?.addEventListener("submit", async (e) => {
    e.preventDefault();
    let goal = state.composer.text.trim();
    if (!goal && state.composer.files.length) { toast("Say what to do with it"); compIn?.focus(); return; }
    if (!goal || state.sending) return;   // a double Enter: one request, one task
    let planned = state.composer.when.kind === "now" ? null : state.composer.when;
    if (planned && whenWrong(planned)) { toast(whenWrong(planned)); return; }
    let isAuto = !targetProfileName && state.composer.target === "auto";
    if (!state.loaded) {
      state.sending = true;
      toast("One moment, Browsie is starting");
      await ready;
      state.sending = false;
    }
    if (state.composer.files.length) {   // what is in the box once they have arrived is what leaves
      const from = state.screen;
      state.sending = true;
      const ok = await filesReady(state.composer.files).finally(() => { state.sending = false; });
      if (!ok) return;
      if (state.screen !== from || state.activeAsk) { toast("Not sent: you left while your files were going. Your request is still in New task"); return; }
      goal = state.composer.text.trim();
      if (!goal) return;
      planned = state.composer.when.kind === "now" ? null : state.composer.when;
      isAuto = !targetProfileName && state.composer.target === "auto";
    }
    if (!chosenAi() && (foundAis().length || !defaultEngine())) { state.askAi = true; render(); return; }   // the words stay in the box
    state.sending = true;
    try {
      const given = state.composer.files, files = given.map((f) => f.id);
      if (isAuto) {
        const res = await apiCall("POST", "/api/asks", {
          text: goal,
          ...(planned ? whenBody(planned) : {}),
          identity: "",
          launch: effectiveComposerEngine(),
          quiet: state.composer.quiet,
          autofinish: autoOn(state.composer.autofinish),
          files,
          go: true,
        });
        state.activeAsk = { id: res.id, status: "demandee", text: goal, plan: null, autofinish: state.composer.autofinish, given };
        state.composer.text = "";
        state.composer.files = [];
        state.composer.autofinish = null;   // chosen for one request, never kept for the next
        state.composer.when = whenNew();
        render();
        pollAsk(res.id);
        return;
      }
      const identity = targetProfileName || state.composer.target;
      // a browser may hold several accounts: the one picked is said in the request itself, where the AI and the person both read it
      const picked = targetProfileName ? null : state.accounts.find((a) => a.identity === identity && a.site === state.composer.account);
      const body = {
        created_by:"backoffice",
        identity,
        goal: picked ? sayAccount(goal, picked) : goal,
        sites: state.composer.sites.split(/[,\s]+/).filter(Boolean),
        shared: state.composer.shared,
        launch: effectiveComposerEngine(),
        quiet: state.composer.quiet,
        autofinish: autoOn(state.composer.autofinish),
        files,
        egress: state.composer.egress,
        decision: state.composer.decision,
      };
      if (planned) {
        Object.assign(body, whenBody(planned));
        const r = await apiCall("POST", "/api/schedules", body);
        state.composer.text = "";
        state.composer.files = [];
        state.composer.autofinish = null;
        state.composer.when = whenNew();
        await refreshSchedules();
        await navigateTo("plans");
        toast("Planned");
      } else {
        const r = await apiCall("POST", "/api/tasks", body);
        state.composer.text = "";
        state.composer.files = [];
        state.composer.autofinish = null;
        await refreshInboxData();
        // Immediately open the newly created thread so the prompt sits right above the composer
        await openThread(r.id, targetProfileName ? { screen: "agent", agent: identity } : { screen: "new", agent: null });
      }
    } catch (err) {
      toast(err.message);
    } finally {
      state.sending = false;
    }
  });
}

function bindThreadReplyEvents(root, t) {
  root.querySelectorAll("[data-task-auto]").forEach((b) => b.addEventListener("click", async () => {
    const on = !autoOn(asked(t.autofinish));
    closeAllPickers();
    try { await apiCall("PUT", `/api/tasks/${t.id}/autofinish`, { on }); await refreshThread(t.id, true); render(); toast(on ? AUTO_ON : "It asks you before the last click"); }
    catch (err) { toast(err.message); }
  }));
  bindSharedEnginePicker(root);
  bindFiles(root, "reply");
  $("[data-toggle-full-flag]", root)?.addEventListener("click", () => {
    state.composer.full = !state.composer.full;
    render();
  });
  const form = $("#thread-reply-form", root);
  const ta = $("#thread-reply-input", root);
  // phone: one line until it is used; the AI and the options come with the keyboard
  form?.addEventListener("focusin", (e) => { if (e.target === ta) { state.replyOpen = true; form.classList.remove("calm"); } });
  ta?.addEventListener("input", () => {
    state.threadReplyText = ta.value;
    ta.style.height = "auto";
    ta.style.height = `${Math.min(120, ta.scrollHeight)}px`;
  });
  ta?.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); form?.requestSubmit(); }
  });
  form?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const text = state.threadReplyText.trim() || state.replyFiles.map((f) => f.name).join(", ");   // files alone: their names, in no language
    if (!text) return;
    const given = state.replyFiles;
    const waiting = isTaskWaiting(t);
    const endpoint = waiting ? "sendback" : "followup";
    const seen = root.querySelector(`[data-sign="${t.id}"]`)?.dataset.seen || $(`[data-sign="${t.id}"]`)?.dataset.seen || "";
    const engine = t.launch === "en_cours" ? (t.launch_engine || "") : effectiveComposerEngine();
    const prevConsignes = state.threadEvents.filter((ev) => ev.kind === "consigne").length;
    state.threadReplyText = "";
    state.replyFiles = [];
    state.optimisticFollowup = { taskId: t.id, text, given, ts: Date.now() / 1000, prevConsignes };
    state.threadScrollPin = true;
    render();
    try {
      const files = await filesReady(given);   // it leaves for this task, whatever is on the screen by then
      if (!files) { state.optimisticFollowup = null; giveBackReply(t.id, text, given); render(); return; }
      const res = await apiCall("POST", `/api/tasks/${t.id}/${endpoint}`, { text, engine, files, seen: waiting ? seen : "" });
      if (res?.approve) {   // « yes, post it »: the same thing as the button, for the text that is on the screen
        state.optimisticFollowup = null;
        const now = findTaskById(t.id)?.human?.sign;
        if (now?.seen !== res.approve) { state.threadReplyText = text; render(); toast("The text just changed. Read it, then approve."); return; }
        render();
        signTask(t.id, res.approve, res.sure, () => Promise.all([refreshInboxData(), refreshThread(t.id, true)]).then(() => render()));
        return;
      }
      await Promise.all([refreshInboxData(), refreshThread(t.id, true)]);
      state.threadScrollPin = true;
      render();
      toast(res?.message || (waiting ? "Handed back to AI" : "Follow-up sent"));
    } catch (err) {
      state.optimisticFollowup = null;
      giveBackReply(t.id, text, given);
      render();
      toast(err.message);
    }
  });
}

// ---------- STAGE EVENTS ----------
function bindStageEvents() {
  const stage = $("#stage");
  const curProfile = state.screen === "agent" ? state.profiles.find((p) => p.name === state.selectedAgent) : null;

  bindPickerToggles(stage);

  $("#btn-mob-back", stage)?.addEventListener("click", () => (depth() ? history.back() : navigateTo("room")));
  $("[data-mem-back]", stage)?.addEventListener("click", () => (depth() ? history.back() : openSettings()));
  $("[data-go-memory]", stage)?.addEventListener("click", () => navigateTo("memory"));
  $("[data-ph-search]", stage)?.addEventListener("click", () => {
    state.searching = true;
    syncHash(true);
    render();
    $("#sb-search-input").focus();
  });
  $("[data-review-all]", stage)?.addEventListener("click", () => { state.reviewAll = true; syncHash(true); render(); });
  $("#btn-thread-back", stage)?.addEventListener("click", () => {
    if (onPhone()) { goBack(); return; }
    const p = state.prevScreen || { screen: "new", agent: null };
    if (p.screen === "agent" && p.agent) openAgent(p.agent, "threads");
    else navigateTo(p.screen && p.screen !== "thread" ? p.screen : "new");
  });
  $("#btn-add-account", stage)?.addEventListener("click", () => openAccount());
  if (onPhone()) stage.querySelectorAll(".acct-row").forEach((row) => row.addEventListener("click", (e) => {   // the whole line opens it, not one small button
    if (!e.target.closest("button, a")) $(".icon-btn", row)?.click();
  }));
  stage.querySelectorAll("[data-name-account]").forEach((b) => b.addEventListener("click", () => openAccount(state.accounts.find((a) => `${a.identity} ${a.site}` === b.dataset.nameAccount))));
  stage.querySelectorAll("[data-sort-accounts]").forEach((b) => b.addEventListener("click", () => {
    localStorage.setItem("accounts_sort", b.dataset.sortAccounts);
    render();
    $('[data-picker-toggle="picker-sort"]')?.focus();
  }));
  stage.querySelectorAll("[data-sign-in]").forEach((b) => b.addEventListener("click", () => openReconnect(b.dataset.signIn, b.dataset.site, { screen: state.screen, agent: null })));
  stage.querySelectorAll("[data-sample]").forEach((b) => b.addEventListener("click", startSample));
  stage.querySelectorAll("[data-go-new]").forEach((b) => b.addEventListener("click", () => openNewTask()));
  stage.querySelectorAll("[data-incl-more]").forEach((b) => b.addEventListener("click", async () => {
    state.plusMore = b.dataset.inclMore;
    state.plusCode = state.plusValue = "";
    if (state.plusMore === "share" && await plusDo("code")) state.plusCode = (await apiCall("POST", "/api/plus/code", {}).catch(() => ({}))).code || "";
    render();
    $(state.plusMore === "share" ? "#plus-code" : "#plus-value")?.focus();
  }));
  stage.querySelector("#plus-value")?.addEventListener("input", (e) => { state.plusValue = e.target.value; });
  stage.querySelector("#plus-value")?.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); $("[data-incl-use]")?.click(); } });
  stage.querySelector("[data-incl-use]")?.addEventListener("click", async () => {
    if (!await startPlus("recover", state.plusValue || "")) return;
    state.plusMore = state.plusValue = "";
    render();
    toast("This computer uses your subscription");
  });
  stage.querySelector("[data-incl-copy]")?.addEventListener("click", () => { navigator.clipboard?.writeText(state.plusCode).catch(() => {}); $("#plus-code")?.select(); toast("Copied to clipboard"); });
  stage.querySelector("[data-incl-away]")?.addEventListener("click", plusAway);
  stage.querySelectorAll("[data-incl-open]").forEach((b) => b.addEventListener("click", async () => {
    await openSettings("usage");
  }));
  stage.querySelectorAll("[data-ai-settings]").forEach((b) => b.addEventListener("click", () => openSettings(state.plus?.offered ? "usage" : "ai")));
  stage.querySelectorAll("[data-use-ai]").forEach((b) => b.addEventListener("click", async () => {
    const send = state.askAi && state.composer.text.trim();
    try {
      await chooseAi(b.dataset.useAi);
      state.askAi = false;
      render();
      if (send) $("#composer-form", $("#stage"))?.requestSubmit();
    } catch (err) { toast(err.message); }
  }));
  stage.querySelectorAll("[data-incl]").forEach((b) => b.addEventListener("click", async () => {
    if (b.dataset.incl !== "trial") {
      const had = Boolean(state.plus?.account);
      if (await plusDo(b.dataset.incl) && !had) await plusReady();
      return;
    }
    const send = state.askAi && state.composer.text.trim();
    if (!await startPlus()) return;
    state.askAi = false;
    render();
    if (send) $("#composer-form", $("#stage"))?.requestSubmit();
  }));
  stage.querySelectorAll("[data-starter]").forEach((b) => b.addEventListener("click", (ev) => {
    ev.stopPropagation();   // the page closes every menu on a click, and this one opens one
    const [, , text, then] = STARTERS[Number(b.dataset.starter)];
    state.composer.text = text;
    if (then === "morning") state.composer.when = { ...whenNew(), kind: "daily", at: "08:00", starter: true };
    else if (byStarter()) state.composer.when = whenNew();
    render();
    const box = $("#comp-input", $("#stage"));
    box.focus();
    box.setSelectionRange(text.length, text.length);
    watchBall(box);
    if (then === "account" && state.composer.target === "auto" && $("#picker-at", $("#stage"))) { state.composer.panel = "account"; $(".plus-menu", $("#stage")).dataset.panel = "account"; reopenPickerById("picker-options"); }
  }));
  stage.querySelectorAll("[data-example]").forEach((b) => b.addEventListener("click", () => {   // in the box, to change and send: a click never starts a task
    state.composer.text = b.dataset.example;
    render();
    const box = $("#comp-input", $("#stage"));
    if (box) { box.style.height = "auto"; box.style.height = `${Math.min(120, box.scrollHeight)}px`; box.focus(); box.setSelectionRange(box.value.length, box.value.length); }
  }));
  stage.querySelectorAll("[data-theme-pick]").forEach((b) => b.addEventListener("click", () => { state.theme = b.dataset.themePick; applyTheme(); render(); }));

  stage.querySelectorAll("[data-browser-settings]").forEach((b) => b.addEventListener("click", () => openAgent(b.dataset.browserSettings, "customize")));
  stage.querySelectorAll("[data-jump-agent]").forEach((b) => b.addEventListener("click", () => openAgent(b.dataset.jumpAgent, "threads")));
  stage.querySelectorAll("[data-go-accounts]").forEach((b) => b.addEventListener("click", () => $("#nav-room")?.click()));
  stage.querySelectorAll("[data-agent-tab]").forEach((b) => b.addEventListener("click", () => openAgent(state.selectedAgent, b.dataset.agentTab)));
  stage.querySelectorAll("[data-connect-way]").forEach((b) => b.addEventListener("click", () => { state.connectWay = b.dataset.connectWay; render(); }));
  stage.querySelectorAll("[data-settings-tab]").forEach((b) => b.addEventListener("click", () => openSettings(b.dataset.settingsTab)));
  stage.querySelectorAll("[data-set-back]").forEach((b) => b.addEventListener("click", () => (state.setTrail.at(-1) === state.settingsTab ? history.back() : openSettings(SET_UNDER[state.settingsTab]))));   // the phone's own « back » then leaves the settings
  stage.querySelectorAll("[data-open-thread]").forEach((b) => b.addEventListener("click", () => openThread(Number(b.dataset.openThread))));

  // Task actions
  const reloadCurrentTasks = async () => {
    const jobs = [refreshInboxData(), refreshRunsHere()];
    if (state.screen === "agent" && state.selectedAgent) jobs.push(refreshAgentTasks(state.selectedAgent, false));
    if (state.screen === "thread" && state.selectedTaskId) jobs.push(refreshThread(state.selectedTaskId, true));
    await Promise.all(jobs);
    render();
  };

  bindSign(stage, reloadCurrentTasks);
  stage.querySelectorAll("[data-task-act]").forEach((b) => {
    b.addEventListener("click", async () => {
      const id = Number(b.dataset.id), act = b.dataset.taskAct;
      const send = async () => {
        b.disabled = true;
        try {
          const res = await apiCall("POST", `/api/tasks/${id}/${act}`);
          toast(res?.message || `Task #${id} updated`);
          await reloadCurrentTasks();
        } catch (err) { b.disabled = false; toast(err.message); }
      };
      const task = state.threadTask?.id === id ? state.threadTask : null;
      if (act === "finish" && task?.status === "a_valider") confirmAction("Done on the site?", task.human?.confirm || "The task ends. This button sends nothing.", send, "Done", "pri");
      else await send();
    });
  });
  stage.querySelectorAll("[data-close-pickers]").forEach((b) => b.addEventListener("click", () => closeAllPickers()));

  stage.querySelectorAll("[data-task-launch]").forEach((b) => {
    b.addEventListener("click", async () => {
      const id = Number(b.dataset.taskLaunch);
      b.disabled = true;
      const task = state.threadTask?.id === id ? state.threadTask : state.activeTasks.find((x) => x.id === id);
      const eng = (task?.launch_engine === "sample" && "sample") || effectiveComposerEngine() || task?.launch_engine || state.engines.find((e) => !e.full && e.default)?.key || state.engines.find((e) => !e.full)?.key || "";
      try { await apiCall("POST", `/api/tasks/${id}/launch`, { engine: eng }); toast(`Started #${id} with ${shortEngineLabel(eng, 24)}`); await reloadCurrentTasks(); }
      catch (err) { b.disabled = false; toast(err.message); }
    });
  });
  stage.querySelectorAll("[data-task-stop]").forEach((b) => {
    b.addEventListener("click", async () => {
      const id = Number(b.dataset.taskStop);
      b.disabled = true;
      try { await apiCall("POST", `/api/tasks/${id}/stop`); toast(`Stop requested for #${id}`); await reloadCurrentTasks(); }
      catch (err) { b.disabled = false; toast(err.message); }
    });
  });
  stage.querySelectorAll("[data-task-delete]").forEach((b) => {
    b.addEventListener("click", () => {
      const id = Number(b.dataset.taskDelete);
      confirmAction(`Delete task #${id}`, "Deletes this task and its saved files.", async () => {
        try {
          await apiCall("DELETE", `/api/tasks/${id}`);
          toast(`Delete requested for #${id}`);
          if (state.screen === "thread" && state.selectedTaskId === id) {
            state.selectedTaskId = null;
            state.threadTask = null;
            const p = state.prevScreen || { screen: "new", agent: null };
            if (p.screen === "agent" && p.agent) await openAgent(p.agent, "threads");
            else if (onPhone() && depth()) history.back();   // the list it was opened from
            else await navigateTo("new", !onPhone());   // « back » must not open what is gone
          } else {
            await reloadCurrentTasks();
          }
        } catch (err) { toast(err.message); }
      }, "Delete");
    });
  });
  stage.querySelectorAll("[data-export-csv]").forEach((b) => {
    b.addEventListener("click", () => {
      const id = Number(b.dataset.exportCsv);
      if (state.threadOutput) exportCsv(id, state.threadOutput);
    });
  });

  // Schedules: their own screen, and the one of a browser
  stage.querySelectorAll("[data-run-sched]").forEach((b) => {
    b.addEventListener("click", async () => {
      const id = Number(b.dataset.runSched), from = state.screen, last = () => state.schedules.find((s) => s.id === id)?.last_task;
      try {
        await refreshSchedules();
        const before = last();
        await apiCall("POST", `/api/schedules/${id}/run`);
        toast("Starting...");
        for (let i = 0; i < 20 && last() === before; i++) { await new Promise((r) => setTimeout(r, 500)); await refreshSchedules(); }
        if (state.screen !== from) return;   // gone elsewhere meanwhile
        if (last() !== before) await openThread(last());   // what it does is what they pressed the button to see
        else { toast("It starts as soon as it can"); render(); }
      }
      catch (err) { toast(err.message); }
    });
  });
  bindMemory(stage);
  stage.querySelectorAll("[data-time-sched]").forEach((b) => b.addEventListener("click", () => {
    const r = state.schedules.find((x) => x.id === Number(b.dataset.timeSched));
    if (r) openWhen(r);
  }));
  stage.querySelectorAll("[data-auto-sched]").forEach((b) => b.addEventListener("click", async () => {
    const on = b.getAttribute("aria-pressed") !== "true";
    try { await apiCall("PATCH", `/api/schedules/${b.dataset.autoSched}`, { autofinish: on }); await refreshSchedules(); render(); toast(on ? AUTO_ON : "It asks you before the last click"); }
    catch (err) { toast(err.message); }
  }));
  stage.querySelectorAll("[data-toggle-sched]").forEach((b) => {
    b.addEventListener("click", async () => {
      const nextEn = b.dataset.schedEn !== "1";
      try { await apiCall("PATCH", `/api/schedules/${b.dataset.toggleSched}`, { enabled: nextEn }); toast(nextEn ? "Schedule resumed" : "Schedule paused"); await refreshSchedules(); render(); }
      catch (err) { toast(err.message); }
    });
  });
  stage.querySelectorAll("[data-del-sched]").forEach((b) => {
    b.addEventListener("click", () => {
      const sid = b.dataset.delSched;
      confirmAction(`Delete schedule #${sid}`, "Its past tasks stay in the history.", async () => {
        try { await apiCall("DELETE", `/api/schedules/${sid}`); toast("Schedule deleted"); await refreshSchedules(); render(); }
        catch (err) { toast(err.message); }
      }, "Delete");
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

    stage.querySelectorAll("[data-ag-undercover]").forEach((b) => {
      b.addEventListener("click", async () => {
        try { await apiCall("PUT", `/api/profiles/${encodeURIComponent(pName)}/undercover`, { choice: b.dataset.agUndercover }); await refreshProfiles(); render(); toast("Saved. It applies to its next tasks."); }
        catch (err) { toast(err.message); }
      });
    });
    stage.querySelectorAll("[data-watch-site]").forEach((b) => {
      b.addEventListener("click", async () => {
        const site = b.dataset.watchSite, nextOn = b.dataset.watchOn !== "1";
        try { await apiCall("PUT", `/api/profiles/${encodeURIComponent(pName)}/watch`, { site, on: nextOn }); toast(nextOn ? `Watching ${site}` : `Muted ${site}`); await refreshProfiles(); render(); }
        catch (err) { toast(err.message); }
      });
    });
    stage.querySelectorAll("[data-reconnect-site]").forEach((b) => {
      b.addEventListener("click", () => openReconnect(pName, b.dataset.reconnectSite, { screen: "agent", agent: pName }));
    });
    stage.querySelectorAll("[data-rm-site]").forEach((b) => {
      b.addEventListener("click", async () => {
        const next = (curProfile.accounts || []).filter((s) => s !== b.dataset.rmSite);
        try { await apiCall("PUT", `/api/profiles/${encodeURIComponent(pName)}/accounts`, { accounts: next }); toast(`Removed ${b.dataset.rmSite}`); await refreshProfiles(); render(); }
        catch (err) { toast(err.message); }
      });
    });
    $("#in-add-site", stage)?.addEventListener("input", (e) => { state.agentSiteDraft = e.target.value; });
    $("#form-add-site", stage)?.addEventListener("submit", async (e) => {
      e.preventDefault();
      const val = $("#in-add-site", stage).value.trim();
      if (!val) return;
      const next = [...new Set([...(curProfile.accounts || []), val])];
      try { await apiCall("PUT", `/api/profiles/${encodeURIComponent(pName)}/accounts`, { accounts: next }); state.agentSiteDraft = ""; toast(`Added ${val}`); await refreshProfiles(); render(); }
      catch (err) { toast(err.message); }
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

    $("#form-client", stage)?.addEventListener("submit", async (e) => {
      e.preventDefault();
      try { await apiCall("PUT", `/api/profiles/${encodeURIComponent(pName)}/client`, { client: $("#in-client", stage).value }); await refreshProfiles(); render(); toast("Saved"); }
      catch (err) { toast(err.message); }
    });
    $("#in-rename-prof", stage)?.addEventListener("input", (e) => { state.agentRenameDraft = e.target.value; });
    $("#form-rename-prof", stage)?.addEventListener("submit", async (e) => {
      e.preventDefault();
      const to = $("#in-rename-prof", stage).value.trim().toLowerCase();
      if (!to || to === pName) return;
      try { await apiCall("POST", `/api/profiles/${encodeURIComponent(pName)}/rename`, { to }); state.agentRenameDraft = ""; toast(`Rename to ${to} queued`); await refreshProfiles(); render(); }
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
          state.screen = "room"; state.selectedAgent = null;
          await refreshProfiles(); render();
          toast(`Delete requested for ${pname(pName)}`);
        } catch (err) { toast(err.message); }
      }, "Delete");
    });
  }

  stage.querySelectorAll("[data-copy-cli]").forEach((b) => {
    b.addEventListener("click", () => { navigator.clipboard?.writeText(b.dataset.copyCli).catch(() => {}); toast("Copied to clipboard"); });
  });

  // Bind composer depending on screen
  const compWrap = $("[data-composer-host]", stage);
  if (compWrap) {
    if (state.screen === "thread" && state.threadTask) bindThreadReplyEvents(compWrap, state.threadTask);
    else bindNewTaskComposerEvents(compWrap, curProfile ? curProfile.name : null);
  }



  // Settings: config.toml + cascading Engine Builder
  $("#btn-toggle-ip", stage)?.addEventListener("click", () => { state.revealIp = !state.revealIp; render(); });
  $("#btn-toggle-add-eng", stage)?.addEventListener("click", () => {
    if (state.showAddEngine && !state.editingEngineName) {
      state.showAddEngine = false;
    } else {
      state.editingEngineName = "";
      state.showAddEngine = true;
      state.engBuilder.labelTouched = false;
      state.engBuilder.nameTouched = false;
      state.engBuilder.modelSearch = "";
      state.engBuilder.setDefault = false;
      syncEngBuilderDefaults(false);
    }
    render();
  });
  $("#btn-cancel-add-eng", stage)?.addEventListener("click", () => { state.showAddEngine = false; state.editingEngineName = ""; render(); });

  // Click model themed select
  const clickSearch = $("#in-click-cat-search", stage);
  clickSearch?.addEventListener("input", () => {
    state.clickModelSearch = clickSearch.value;
    const pos = clickSearch.selectionStart;
    render();
    reopenPickerById("picker-click-model");
    const next = $("#in-click-cat-search", $("#stage"));
    if (next) { next.focus(); next.setSelectionRange(pos, pos); }
  });
  stage.querySelectorAll("[data-set-click-model]").forEach((b) => {
    b.addEventListener("click", async () => {
      const val = b.dataset.setClickModel;
      closeAllPickers();
      state.clickModelSearch = "";
      try {
        await apiCall("PUT", "/api/config", { use: { click: val || null } });
        toast(`Click model set to ${shortDecisionLabel(val)}`);
        pollConfigUntilSynced();
      } catch (err) { toast(err.message); }
    });
  });

  // Engine builder cascading selects
  const eb = state.engBuilder;
  const syncEbPreview = () => {
    const code = $("#eb-preview-code", stage);
    if (code) code.textContent = ebPreviewText();
  };
  stage.querySelectorAll("[data-eb-harness]").forEach((b) => {
    b.addEventListener("click", () => {
      eb.harness = b.dataset.ebHarness;
      eb.provider = "";
      eb.customProvider = "";
      eb.model = "";
      eb.customModel = "";
      eb.modelSearch = "";
      eb.effort = "";
      if (!state.editingEngineName) {
        eb.labelTouched = false;
        eb.nameTouched = false;
      }
      syncEngBuilderDefaults(true);
      closeAllPickers();
      render();
    });
  });
  stage.querySelectorAll("[data-eb-provider]").forEach((b) => {
    b.addEventListener("click", () => {
      eb.provider = b.dataset.ebProvider;
      eb.model = "";
      eb.customModel = "";
      eb.modelSearch = "";
      if (!state.editingEngineName) {
        eb.labelTouched = false;
        eb.nameTouched = false;
      }
      syncEngBuilderDefaults(true);
      closeAllPickers();
      render();
    });
  });
  stage.querySelectorAll("[data-eb-model]").forEach((b) => {
    b.addEventListener("click", () => {
      eb.model = b.dataset.ebModel;
      eb.modelSearch = "";
      if (!state.editingEngineName) {
        eb.labelTouched = false;
        eb.nameTouched = false;
      }
      autoFillEngNames();
      closeAllPickers();
      render();
    });
  });
  const ebModelSearch = $("#in-eb-model-search", stage);
  ebModelSearch?.addEventListener("input", () => {
    eb.modelSearch = ebModelSearch.value;
    const pos = ebModelSearch.selectionStart;
    render();
    reopenPickerById("picker-eb-model");
    const next = $("#in-eb-model-search", $("#stage"));
    if (next) { next.focus(); next.setSelectionRange(pos, pos); }
  });
  stage.querySelectorAll("[data-eb-effort]").forEach((b) => {
    b.addEventListener("click", () => { eb.effort = b.dataset.ebEffort; render(); });
  });
  $("#eb-custom-provider", stage)?.addEventListener("input", (e) => { eb.customProvider = e.target.value; syncEbPreview(); });
  $("#eb-custom-model", stage)?.addEventListener("input", (e) => {
    eb.customModel = e.target.value;
    autoFillEngNames();
    const lIn = $("#eb-label", stage); if (lIn && !eb.labelTouched) lIn.value = eb.label;
    const nIn = $("#eb-name", stage); if (nIn && !eb.nameTouched) nIn.value = eb.name;
    syncEbPreview();
  });
  $("#eb-base-url", stage)?.addEventListener("input", (e) => { eb.baseUrl = e.target.value; syncEbPreview(); });
  $("#eb-api-env", stage)?.addEventListener("input", (e) => { eb.apiKeyEnv = e.target.value; });
  $("#eb-command", stage)?.addEventListener("input", (e) => { eb.command = e.target.value; syncEbPreview(); });
  $("#eb-unguarded", stage)?.addEventListener("click", () => { eb.unguarded = !eb.unguarded; render(); });
  $("#eb-set-default", stage)?.addEventListener("click", () => { eb.setDefault = !eb.setDefault; render(); });
  $("#eb-label", stage)?.addEventListener("input", (e) => { eb.label = e.target.value; eb.labelTouched = true; });
  $("#eb-name", stage)?.addEventListener("input", (e) => { eb.name = e.target.value; eb.nameTouched = true; });

  $("#form-add-engine", stage)?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const h = currentHarnessObj();
    if (!h) return;
    const name = ($("#eb-name", stage)?.value || eb.name).trim().toLowerCase();
    const label = ($("#eb-label", stage)?.value || eb.label).trim();
    const prov = currentProviderObj();
    const effProv = eb.provider === "__custom__" ? ($("#eb-custom-provider", stage)?.value || eb.customProvider).trim() : (prov?.id || "");
    const effModel = (eb.model === "__custom__" || !(prov?.models?.length))
      ? ($("#eb-custom-model", stage)?.value || eb.customModel).trim()
      : eb.model;

    const reserved = allReservedBuiltInKeys();
    if (!state.editingEngineName && reserved.has(name)) {
      toast(`"${name}" is a reserved built-in engine ID. Pick another Config ID.`);
      $("#eb-name", stage)?.focus();
      return;
    }

    let payload;
    if (h.kind === "harness") {
      payload = { name, type: "harness", harness: h.id, provider: effProv, model: effModel, label };
      if (h.supports_effort && eb.effort) payload.effort = eb.effort;
    } else if (h.kind === "openai") {
      payload = {
        name,
        type: "openai",
        model: effModel,
        base_url: ($("#eb-base-url", stage)?.value || eb.baseUrl).trim(),
        api_key_env: ($("#eb-api-env", stage)?.value || eb.apiKeyEnv).trim(),
        label,
      };
    } else {
      payload = {
        name,
        type: "command",
        command: ($("#eb-command", stage)?.value || eb.command).trim(),
        unguarded: Boolean(eb.unguarded),
        label,
      };
    }

    const reqBody = { add_engine: payload };
    if (eb.setDefault && (h.kind === "harness" || (h.kind === "command" && payload.unguarded))) {
      reqBody.use = { run: name };
    }
    const wasEditing = Boolean(state.editingEngineName);
    try {
      await apiCall("PUT", "/api/config", reqBody);
      state.showAddEngine = false;
      state.editingEngineName = "";
      eb.setDefault = false;
      toast(wasEditing ? `Updated ${label || name} in config.toml` : `Added ${label || name} to config.toml`);
      pollConfigUntilSynced();
    } catch (err) { toast(err.message); }
  });

  stage.querySelectorAll("[data-use-click-eng]").forEach((b) => {
    b.addEventListener("click", async () => {
      try {
        await apiCall("PUT", "/api/config", { use: { click: b.dataset.useClickEng } });
        toast(`Click model set to ${b.dataset.useClickEng}`);
        pollConfigUntilSynced();
      } catch (err) { toast(err.message); }
    });
  });
  stage.querySelectorAll("[data-set-run-default]").forEach((b) => {
    b.addEventListener("click", async () => {
      try {
        await apiCall("PUT", "/api/config", { use: { run: b.dataset.setRunDefault } });
        toast(`${shortEngineLabel(b.dataset.setRunDefault)} now does your tasks`);
        pollConfigUntilSynced();
      } catch (err) { toast(err.message); }
    });
  });
  stage.querySelectorAll("[data-edit-custom-eng]").forEach((b) => {
    b.addEventListener("click", () => {
      const name = b.dataset.editCustomEng;
      const tbl = state.configData?.engines?.[name];
      if (tbl) openEditEngine(name, tbl);
    });
  });
  stage.querySelectorAll("[data-rm-custom-eng]").forEach((b) => {
    b.addEventListener("click", () => {
      const name = b.dataset.rmCustomEng;
      confirmAction(`Remove engine "${name}"?`, "Removes this custom entry from config.toml.", async () => {
        try {
          await apiCall("PUT", "/api/config", { remove_engine: name });
          if (state.editingEngineName === name) { state.showAddEngine = false; state.editingEngineName = ""; }
          toast(`Removed ${name} from config.toml`);
          pollConfigUntilSynced();
        } catch (err) { toast(err.message); }
      }, "Remove");
    });
  });
  stage.querySelectorAll("[data-hide-builtin-eng]").forEach((b) => {
    b.addEventListener("click", () => {
      const key = b.dataset.hideBuiltinEng;
      const lbl = b.dataset.engLbl || key;
      confirmAction(`Remove "${lbl}"?`, "Hides this built-in engine from Settings, the composer, and Telegram. You can restore it anytime under Hidden built-in engines.", async () => {
        try {
          await apiCall("PUT", "/api/config", { hide_engine: key });
          toast(`Removed ${lbl}`);
          pollConfigUntilSynced();
        } catch (err) { toast(err.message); }
      }, "Remove");
    });
  });
  stage.querySelectorAll("[data-restore-eng]").forEach((b) => {
    b.addEventListener("click", async () => {
      const key = b.dataset.restoreEng;
      try {
        await apiCall("PUT", "/api/config", { restore_engine: key });
        toast(`Restored ${key}`);
        pollConfigUntilSynced();
      } catch (err) { toast(err.message); }
    });
  });
  $("#btn-restore-all-eng", stage)?.addEventListener("click", async () => {
    try {
      await apiCall("PUT", "/api/config", { restore_engine: "*" });
      toast("Restored all built-in engines");
      pollConfigUntilSynced();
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
      $("#sticky-save-txt", bar).textContent = `${cnt} unsaved change${cnt > 1 ? "s" : ""}`;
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
  bindProxyForm(stage);
  $("#btn-proxy-cap", stage)?.addEventListener("click", () => {
    state.settingsErase.delete("PROXY_BUDGET_GB");
    state.settingsDirty.PROXY_BUDGET_GB = "5";
    render();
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
        toast("Saved. It applies within seconds.");
      } catch (err) { toast(err.message); }
    };
    const erased = keys.filter((k) => payload[k] === null);
    if (payload.BYPASS_APPROVALS === "1") confirmAction("Let every new task finish without asking?",
      "The AI will publish, send, buy and delete what you ask for, with your logged-in accounts, on every site. Some of it cannot be undone, and a web page may try to trick it." + (erased.length ? ` This also clears: ${erased.join(", ")}.` : ""),
      doSave, "Turn on");
    else if (erased.length) confirmAction("Clear these settings?", `Will clear: ${erased.join(", ")}`, doSave, "Clear and save");
    else await doSave();
  });
}

function currentRenderKey() {
  return `${state.screen}|${state.selectedAgent || ""}|${state.selectedTaskId || ""}|${state.agentTab}|${state.settingsTab}|${state.reviewAll}`;
}

function render(force = true) {
  const key = currentRenderKey();
  const sameView = key === state.lastRenderKey;
  const stage = $("#stage");
  const scrollSnap = state.screen === "thread" ? captureThreadScroll() : null;
  const scSel = state.screen === "new" && state.reviewAll ? "#thread-scroll" : ".feed-scroll, .new-wrap";
  const scEl = sameView ? $(scSel, stage) : null;
  const savedTop = scEl ? scEl.scrollTop : null;
  const navTop = state.screen === "settings" ? $(".set-nav", stage)?.scrollTop : 0;
  const navAt = document.activeElement?.closest?.(".set-nav-row")?.dataset.settingsTab;
  let inboxAnchor = null;
  if (sameView && state.screen === "new" && scEl && savedTop > 20) {
    const scRect = scEl.getBoundingClientRect();
    const card = $$(".hcard[data-task-id]", scEl).find((c) => c.getBoundingClientRect().bottom > scRect.top + 8);
    if (card) inboxAnchor = { id: card.dataset.taskId, relTop: card.getBoundingClientRect().top - scRect.top };
  }
  const openDetKeys = sameView ? new Set($$("details[open][data-det-key]", stage).map((d) => d.dataset.detKey)) : null;

  const wasHome = $("#shell").classList.contains("ph-home");
  updateSidebarChrome();
  const toHome = !wasHome && $("#shell").classList.contains("ph-home");
  syncLive();
  let nextHtml = "";
  if (state.screen === "new") nextHtml = renderNewThreadScreen();
  else if (state.screen === "thread") nextHtml = renderThreadScreen();
  else if (state.screen === "plans") nextHtml = renderPlansScreen();
  else if (state.screen === "memory") nextHtml = renderMemoryScreen();
  else if (state.screen === "room") nextHtml = renderRoomScreen();
  else if (state.screen === "agent") {
    const p = state.profiles.find((x) => x.name === state.selectedAgent) || state.profiles[0];
    nextHtml = p ? renderAgentScreen(p) : renderRoomScreen();
  } else if (state.screen === "settings") nextHtml = renderSettingsScreen();
  else nextHtml = renderDay1Screen();

  if (!force && sameView && nextHtml === lastStageHtml) return;
  state.lastRenderKey = key;
  lastStageHtml = nextHtml;
  stage.innerHTML = nextHtml;
  if (navTop) $(".set-nav", stage).scrollTop = navTop;
  if (navAt) $(`.set-nav-row[data-settings-tab="${navAt}"]`, stage)?.focus({ preventScroll: true });   // the list is drawn again: the keyboard stays where it was

  if (openDetKeys && openDetKeys.size) {
    $$("details[data-det-key]", stage).forEach((d) => {
      if (openDetKeys.has(d.dataset.detKey)) d.open = true;
    });
  }
  bindStageEvents();
  if (state.screen === "thread") {
    restoreThreadScroll(scrollSnap);
  } else if (savedTop !== null) {
    const nextSc = $(scSel, stage);
    if (nextSc) {
      nextSc.scrollTop = savedTop;
      if (inboxAnchor) {
        const nextCard = $(`.hcard[data-task-id="${inboxAnchor.id}"]`, nextSc);
        if (nextCard) {
          const delta = (nextCard.getBoundingClientRect().top - nextSc.getBoundingClientRect().top) - inboxAnchor.relTop;
          if (Math.abs(delta) > 1) nextSc.scrollTop += delta;
        }
      }
    }
  }
  if (toHome && onPhone()) $("#shell").scrollTop = state.homeTop;
  dockLive();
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

  $$("[data-nav]").forEach((b) => b.addEventListener("click", () => (b.dataset.nav === "settings" ? openSettings() : navigateTo(b.dataset.nav))));
  $("#btn-sidebar-toggle").addEventListener("click", toggleSidebarCollapsed);
  $("#btn-new-task").addEventListener("click", () => openNewTask(state.screen === "agent" ? state.selectedAgent : null));
  $("#sb-search-input").addEventListener("input", (e) => {
    state.runsFilter.q = e.target.value;
    renderConversations();
    clearTimeout(searchWait);
    searchWait = setTimeout(() => refreshRuns(false).then(renderConversations).catch(() => {}), 200);
  });
  const chips = $("#sb-clients"), more = () => chips.classList.toggle("more", chips.scrollLeft + chips.clientWidth < chips.scrollWidth - 16);
  chips.addEventListener("wheel", (e) => {   // a mouse has one wheel: it moves the labels sideways
    if (Math.abs(e.deltaY) <= Math.abs(e.deltaX) || chips.scrollWidth <= chips.clientWidth) return;
    e.preventDefault();
    chips.scrollLeft += e.deltaY;
  }, { passive: false });
  chips.addEventListener("scroll", more, { passive: true });
  new ResizeObserver(more).observe(chips);
  new MutationObserver(more).observe(chips, { childList: true });
  $("#sb-clients").addEventListener("click", (e) => {
    const b = e.target.closest("[data-client]");
    if (!b) return;
    state.runsFilter.client = b.dataset.client;
    renderConversations();
    refreshRuns(false).then(renderConversations).catch(() => {});
  });
  $("#sb-list").addEventListener("click", (e) => {
    const row = e.target.closest("[data-conv]");
    if (row) { openThread(Number(row.dataset.conv)); return; }
    const lost = e.target.closest("[data-lost]");
    if (lost) { openReconnect(lost.dataset.lost, lost.dataset.site, { screen: state.screen === "thread" ? "new" : state.screen, agent: state.selectedAgent }); return; }
    if (e.target.closest("#btn-conv-more")) refreshRuns(true).then(renderConversations).catch((err) => toast(err.message));
  });

  $$("#mob-bar [data-mob]").forEach((b) => {
    b.addEventListener("click", () => {
      const m = b.dataset.mob;
      if (m === "new") { openHome(); return; }
      if (m === "settings") openSettings(); else navigateTo(m);
    });
  });

  $("#sb-search-close").addEventListener("click", goBack);
  matchMedia("(max-width: 820px)").addEventListener("change", () => render());   // a tablet turned on its side

  const flipTheme = () => { state.theme = state.theme === "dark" ? "light" : "dark"; applyTheme(); };
  $("#btn-theme").addEventListener("click", flipTheme);

  $$("[data-close-dialog]").forEach((b) => b.addEventListener("click", () => b.closest("dialog")?.close()));
  document.addEventListener("click", followLive);
  document.addEventListener("click", (e) => {   // a browser saves the file in silence: a beginner clicked it eight times (31/12/2026)
    const f = e.target.closest?.("a.out-file[download]");
    if (f) toast(`${f.querySelector(".out-file-name").textContent} is saved to your computer's downloads`);
  });
  document.addEventListener("visibilitychange", parkLive);
  window.addEventListener("message", liveMessage);
  $("#live").addEventListener("close", liveClosed);
  $("#live [data-close-dialog]").addEventListener("click", () => { if (live.docked) localStorage.setItem("live_side", "0"); });   // closed by hand: it no longer comes by itself
  $("#live-wide").addEventListener("click", () => { const on = !$("#live").classList.contains("wide"); localStorage.setItem("live_wide", on ? "1" : "0"); setLiveWide(on); live.frame?.focus(); });
  $("#live-tab").addEventListener("click", () => setTimeout(closeLive, 0));   // one place drives the page at a time
  $("#live-take").addEventListener("click", () => { const t = findTaskById(live.task); if (t) openLive(taskLive(t)); });
  $$("dialog").forEach((d) => d.addEventListener("click", (e) => { if (e.target === d && !d.classList.contains("docked")) d.close(); }));

  $("#form-account").addEventListener("submit", saveAccount);
  $("#ac-remove").addEventListener("click", removeAccount);
  $("#ac-login").addEventListener("click", () => { const a = accountEdited; $("#modal-account").close(); openReconnect(a.identity, a.site, { screen: state.screen, agent: null }); });
  $("#ac-screen").addEventListener("click", () => $("#modal-account").close());
  $("#ac-watch").addEventListener("click", async () => {
    const a = accountEdited, on = !a.watch;
    try {
      await apiCall("PUT", `/api/profiles/${encodeURIComponent(a.identity)}/watch`, { site: a.site, on });
      a.watch = on;
      drawWatch(on);
      toast(on ? `You get a message if ${a.handle || a.site} gets signed out` : "No message any more");
      await refreshProfiles();
    } catch (err) { toast(err.message); }
  });

  document.addEventListener("click", closeAllPickers);
  document.addEventListener("click", (e) => {
    if (!state.replyOpen || e.target.closest("#thread-reply-form, dialog")) return;
    state.replyOpen = false;
    if (!state.threadReplyText && !state.replyFiles.length && !$("#thread-reply-form .opt-chip.warn")) $("#thread-reply-form")?.classList.add("calm");
  });
  document.addEventListener("pointerdown", () => { pointerDown = true; }, true);
  const endPointer = () => {
    if (!pointerDown) return;
    pointerDown = false;
    setTimeout(flushPendingRender, 80);
  };
  document.addEventListener("pointerup", endPointer, true);
  document.addEventListener("pointercancel", endPointer, true);
  const markScrolling = () => {
    scrollBusyUntil = Date.now() + 450;
    clearTimeout(scrollFlushTimer);
    scrollFlushTimer = setTimeout(flushPendingRender, 500);
  };
  document.addEventListener("scroll", markScrolling, true);
  document.addEventListener("wheel", markScrolling, { capture: true, passive: true });
  document.addEventListener("touchmove", markScrolling, { capture: true, passive: true });
  document.addEventListener("focusout", () => { setTimeout(flushPendingRender, 80); });
  document.addEventListener("keydown", (e) => {
    const open = $(".picker.open");
    if (e.key === "Escape" && open) { closeAllPickers(); if (open.contains(document.activeElement)) open.querySelector("[data-picker-toggle]")?.focus(); }
    if (open) return;   // a letter typed in a menu is not a shortcut
    if (document.activeElement?.matches("input, textarea") || modalOpen()) return;
    if (e.key === "1") openNewTask();
    if (e.key === "2") navigateTo("room");
    if (e.key === "3") navigateTo("plans");
    if (e.key === "4") navigateTo("memory");
    if (e.key === "5") openSettings();
    if (e.key === "n" || e.key === "N") { e.preventDefault(); openNewTask(state.screen === "agent" ? state.selectedAgent : null); }
    if (e.key === "/") { e.preventDefault(); $("#sb-search-input")?.focus(); }
  });

  const syncFromHistory = async () => {
    if (location.hash === lastHistHash) return;
    lastHistHash = location.hash;
    closeLive();
    $$("dialog[open]").forEach((d) => d.close());   // a question about the screen that was left
    await applyInitialHash(false);
    render();
  };
  window.addEventListener("popstate", syncFromHistory);
  window.addEventListener("hashchange", syncFromHistory);

  const first = location.hash.match(/^#(?:tasks|taches)\/(\d+)/);   // opened from an alert: its task, never the home for a blink
  if (first) { state.screen = "thread"; state.selectedTaskId = Number(first[1]); state.threadLoading = true; }
  render();
  loadLogos().catch(() => {});
  ready = loadInitial();
  connectStream();
}

init();
