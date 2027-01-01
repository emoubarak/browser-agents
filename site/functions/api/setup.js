// Receives the "set it up for me" form. Cloudflare Pages Function, served at /api/setup.
// Needs: a KV namespace bound as REQUESTS, and the worker of site/mail bound as MAIL.
// It answers "received" only for a request that is stored, or whose alert went out.
const YEAR = 365 * 24 * 3600, HOUR = 3600, PER_HOUR = 5, MAX_BODY = 20000, MAX_JOB = 3000;
const PLACES = { server: "Their server", computer: "Their computer", unsure: "Not sure yet" };

const clean = (v) => (typeof v === "string" ? v.replace(/\r/g, "").trim() : "");

// Reads at most MAX_BODY characters, whatever the headers say. null: too long.
async function body(request) {
  const reader = request.body?.getReader(), parts = [];
  for (let size = 0; reader; ) {
    const { done, value } = await reader.read();
    if (done) break;
    size += value.length;
    if (size > MAX_BODY) { await reader.cancel(); return null; }
    parts.push(value);
  }
  return new Blob(parts).text();
}

function sameSite(request) {
  const origin = request.headers.get("origin");
  if (!origin) return true;
  try { return new URL(origin).host === new URL(request.url).host; } catch { return false; }
}

// A few requests an hour per address. The address is kept scrambled, for an hour. A store that fails never blocks a person.
async function tooMany(env, request) {
  const ip = request.headers.get("cf-connecting-ip");
  if (!ip || !env.REQUESTS) return false;
  try {
    const hash = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(`${new Date().toISOString().slice(0, 13)} ${ip}`));
    const key = `pace-${[...new Uint8Array(hash)].slice(0, 12).map((b) => b.toString(16).padStart(2, "0")).join("")}`;
    const n = Number(await env.REQUESTS.get(key)) || 0;
    if (n >= PER_HOUR) return true;
    await env.REQUESTS.put(key, String(n + 1), { expirationTtl: HOUR });
  } catch (e) { console.error("pace", e); }
  return false;
}

// By email, through the small worker of ../mail. Answering it writes to the person who asked.
async function alert(env, mail) {
  if (!env.MAIL) return false;
  for (let i = 0; i < 2; i++) {
    try {
      const r = await env.MAIL.fetch("https://mail/", { method: "POST", body: JSON.stringify(mail) });
      if (r.ok) return true;
      console.error("alert refused", r.status);
    } catch { console.error("alert failed"); }
  }
  return false;
}

export async function onRequestPost({ request, env }) {
  const json = (request.headers.get("accept") || "").includes("application/json");
  const say = (status, error) => json
    ? Response.json(error ? { ok: false, error } : { ok: true }, { status })
    : new Response(null, { status: 303, headers: { location: error ? "/notsent" : "/thanks" } });   // without JavaScript

  if (!sameSite(request)) return say(403, "origin");
  const raw = await body(request);
  if (raw === null) return say(413, "too long");

  let d;
  try { d = (request.headers.get("content-type") || "").includes("json") ? JSON.parse(raw) : Object.fromEntries(new URLSearchParams(raw)); } catch { d = null; }
  if (!d || typeof d !== "object") return say(400, "unreadable");

  const job = clean(d.job), email = clean(d.email), place = Object.hasOwn(PLACES, d.place) ? d.place : "unsure";
  if (job.length < 10) return say(422, "job");
  if (job.length > MAX_JOB) return say(422, "too long");
  if (email.length > 200 || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) return say(422, "email");
  if (await tooMany(env, request)) return say(429, "too many");

  // The hidden field is filled in: probably a robot, maybe a browser that fills in too much. Kept and marked, never dropped.
  const suspect = clean(d.ref_2) !== "";
  const at = new Date().toISOString();
  const told = await alert(env, {
    subject: `Browsie: someone wants a setup${suspect ? " (maybe a robot)" : ""}`,
    text: `${job}\n\nWhere: ${PLACES[place]}\nFrom: ${email}\n\nAnswer this email to write to them.`,
    replyTo: email,
  });
  let kept = false;
  if (env.REQUESTS) {
    try {
      await env.REQUESTS.put(`request-${at}-${crypto.randomUUID().slice(0, 8)}`, JSON.stringify({ at, email, place, job, suspect, told }), { expirationTtl: YEAR });
      kept = true;
    } catch (e) { console.error("store", e); }
  }
  if (!kept && !told) return say(502, "not received");
  return say(200);
}
