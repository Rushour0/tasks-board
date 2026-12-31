// The receiver of the totals. It takes only the fields of src/stats.json, keeps one row for each id and day or week, and keeps no
// address and no header: of a request it reads the path, the body and, for its own page, the key. It writes nothing to any log.
import { DurableObject } from "cloudflare:workers";
import { S, refusal, before, weekOf, median } from "../src/stats.js";

const DAILY = 20; // posts a day for one id
const PER_MINUTE = 300; // requests a minute in all
const today = () => new Date().toISOString().slice(0, 10);
const real = (day) => !Number.isNaN(Date.parse(day)) && new Date(day).toISOString().slice(0, 10) === day;
// Only days and weeks that a board could send now: what a board tried again, and clocks ahead of this one.
const recent = (b) => (b.kind === "day" ? real(b.day) && b.day >= before(today(), 40) && b.day <= before(today(), -2) : b.week >= weekOf(before(today(), 40)) && b.week <= weekOf(before(today(), -2)));

export class Store extends DurableObject {
  constructor(ctx, env) {
    super(ctx, env);
    this.sql = ctx.storage.sql;
    this.sql.exec(`CREATE TABLE IF NOT EXISTS boards (id TEXT PRIMARY KEY, version TEXT NOT NULL, on_day TEXT NOT NULL, posts INTEGER NOT NULL);
      CREATE TABLE IF NOT EXISTS totals (id TEXT NOT NULL, kind TEXT NOT NULL, of TEXT NOT NULL, data TEXT NOT NULL, PRIMARY KEY (id, kind, of));`);
  }
  // Counted in memory: nothing about who asked is kept.
  busy() {
    const minute = Math.floor(Date.now() / 60_000);
    if (minute !== this.minute) { this.minute = minute; this.asked = 0; }
    return ++this.asked > (Number(this.env.PER_MINUTE) || PER_MINUTE);
  }
  take({ kind, id, version, ...rest }) {
    if (this.busy()) return 429;
    const old = this.sql.exec("SELECT on_day, posts FROM boards WHERE id = ?", id).toArray()[0], posts = old?.on_day === today() ? old.posts : 0;
    if (posts >= DAILY) return 429;
    const { [kind]: of, ...data } = rest;
    this.sql.exec("INSERT OR REPLACE INTO boards (id, version, on_day, posts) VALUES (?, ?, ?, ?)", id, version, today(), posts + 1);
    this.sql.exec("INSERT OR REPLACE INTO totals (id, kind, of, data) VALUES (?, ?, ?, ?)", id, kind, of, JSON.stringify(data));
    return 200;
  }
  forget(id) {
    if (this.busy()) return 429;
    for (const t of ["boards", "totals"]) this.sql.exec(`DELETE FROM ${t} WHERE id = ?`, id);
    return 200;
  }
  report() {
    const marks = new Map(["TEST", "MINE"].flatMap((m) => String(this.env[m] ?? "").split(",").map((id) => [id.trim(), m])));
    const week = before(today(), 7);
    const boards = this.sql.exec("SELECT id, version FROM boards").toArray().map((b) => ({ ...b, mark: marks.get(b.id), days: [], weeks: [] }));
    const by = new Map(boards.map((b) => [b.id, b]));
    for (const r of this.sql.exec("SELECT * FROM totals ORDER BY of").toArray()) by.get(r.id)?.[r.kind + "s"].push({ of: r.of, ...JSON.parse(r.data) });
    for (const b of boards) b.now = b.days.filter((d) => d.of >= week);
    const sum = (list, k) => list.reduce((n, d) => n + (d[k] ?? 0), 0), others = boards.filter((b) => !b.mark), active = others.filter((b) => b.now.length);
    // Week 4 is days 22 to 28 from the first day a board sent. Only boards for which that week is over are in the "of".
    const old = others.filter((b) => b.days.length && before(b.days[0].of, -28) <= today());
    const fourth = old.filter((b) => b.days.some((d) => d.of >= before(b.days[0].of, -21) && d.of < before(b.days[0].of, -28) && d.answers > 0));
    const told = others.map((b) => b.weeks.filter((w) => w.of >= weekOf(before(today(), 28)) && w.topics).at(-1)).filter(Boolean);
    const versions = {};
    for (const b of active) versions[b.version] = (versions[b.version] ?? 0) + 1;
    return {
      active: active.length,
      answers: median(active.map((b) => sum(b.now, "answers"))),
      fourth: fourth.length, of: old.length,
      minutes: median(active.map((b) => median(b.now.map((d) => d.median_minutes ?? null)))),
      told: told.length,
      topics: S.topics.map((t) => [t, told.filter((w) => w.topics[t]).length]).filter(([, n]) => n >= 5).sort((a, b) => b[1] - a[1]),
      versions: Object.entries(versions).sort((a, b) => b[1] - a[1]),
      marked: ["MINE", "TEST"].map((m) => [m, boards.filter((b) => b.mark === m)]).filter(([, l]) => l.length).map(([m, l]) => [m, l.length, sum(l.flatMap((b) => b.now), "answers")]),
    };
  }
}

const HEADERS = { "content-security-policy": "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'", "referrer-policy": "no-referrer", "x-content-type-options": "nosniff", "x-robots-tag": "noindex, nofollow", "cache-control": "no-store" };
const say = (status, more = {}) => new Response(null, { status, headers: { ...HEADERS, ...more } });
const sha = (s) => crypto.subtle.digest("SHA-256", new TextEncoder().encode(s));
async function keyed(request, env) {
  let given = "";
  try { given = atob((request.headers.get("authorization") ?? "").replace(/^Basic /, "")).split(":").slice(1).join(":"); } catch {}
  return Boolean(env.KEY && given) && crypto.subtle.timingSafeEqual(await sha(given), await sha(env.KEY));
}

// The body, or null when it is longer than it may be. Read piece by piece, so that a long one is never held whole.
async function text(request) {
  const parts = [];
  let size = 0;
  for await (const part of request.body ?? []) {
    if ((size += part.byteLength) > S.max_bytes) return null;
    parts.push(part);
  }
  return new Blob(parts).text();
}

const NAMES = { shorter: "Shorter answers", plainer: "Plainer words", pictures: "Pictures first", questions: "Fewer questions", order: "Order of work", other: "Other" };
function page(r) {
  const tile = (n, words) => `<div><b>${n}</b><small>${words}</small></div>`, or = (n, unit = "") => (n === null ? "-" : `${Math.round(n)}${unit}`), most = Math.max(1, ...r.topics.map(([, n]) => n));
  // Only names from stats.json and checked version numbers are ever put into this page.
  return `<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta name="robots" content="noindex"><title>All boards</title><style>
:root{--bg:#fbfcfb;--ink:#18211d;--muted:#5d6963;--soft:#eef3f0;--do:#1c7350;color-scheme:light dark}@media (prefers-color-scheme:dark){:root{--bg:#131514;--ink:#e6e9e7;--muted:#a0a8a4;--soft:#1e2120;--do:#2b6650}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:17px/1.5 system-ui,sans-serif;overflow-wrap:anywhere}main{max-width:680px;margin:0 auto;padding:14px 20px 28px}
h1{font:650 29px/1.2 ui-rounded,"SF Pro Rounded",system-ui,sans-serif;margin:12px 0}h2{font-size:17px;margin:24px 0 8px}p{margin:0 0 12px;color:var(--muted)}
.nn{display:grid;grid-template-columns:1fr 1fr;gap:10px;margin-top:20px}.nn div{padding:16px;border-radius:20px;background:var(--soft)}.nn b{display:block;font:700 32px/1.2 ui-rounded,"SF Pro Rounded",system-ui,sans-serif}.nn small{display:block;font-size:14px;line-height:1.35;color:var(--muted)}
.bar{display:grid;grid-template-columns:9.5em 1fr 4.5em;align-items:center;gap:10px;min-height:34px;font-size:15px}.bar i{display:block;height:10px;border-radius:5px;background:var(--do)}.bar span:last-child{text-align:right;color:var(--muted)}</style></head><body><main>
<h1>All boards</h1><p>Anyone can send made-up numbers, so read these as a hint.</p>
<div class="nn">${tile(r.active, "boards active this week")}${tile(or(r.answers), "answers a week, the middle board")}${tile(r.of ? `${r.fourth} of ${r.of}` : "-", "still answer in week 4")}${tile(or(r.minutes, " min"), "question to answer, middle board")}</div>
<h2>What people teach it</h2>${r.topics.map(([t, n]) => `<div class="bar"><span>${NAMES[t]}</span><span><i style="width:${Math.round((100 * n) / most)}%"></i></span><span>${n} of ${r.told}</span></div>`).join("")}<p>A topic shows once 5 boards have it.</p>
<h2>Versions</h2>${r.versions.map(([v, n]) => `<p>${v}: ${n} of ${r.active}</p>`).join("") || "<p>None yet.</p>"}${
    r.marked.length ? `<h2>Counted apart</h2>${r.marked.map(([m, n, answers]) => `<p>${m === "MINE" ? "Yours" : "Test"}: ${n} ${n === 1 ? "board" : "boards"}, ${answers} answers this week</p>`).join("")}` : ""}
</main></body></html>`;
}

export default {
  async fetch(request, env) {
    const { pathname } = new URL(request.url), store = env.STORE.get(env.STORE.idFromName("main"));
    if (pathname === S.path && request.method === "POST") {
      const got = await text(request);
      if (got === null) return say(413);
      let body;
      try { body = JSON.parse(got); } catch { return say(400); }
      return say(refusal(body) || !recent(body) ? 400 : await store.take(body));
    }
    if (pathname.startsWith(S.path + "/") && request.method === "DELETE") {
      const id = pathname.slice(S.path.length + 1);
      return say(new RegExp(S.strings.id).test(id) ? await store.forget(id) : 404);
    }
    if (pathname === "/" && request.method === "GET") {
      if (!(await keyed(request, env))) return (await store.busy()) ? say(429) : say(401, { "www-authenticate": 'Basic realm="All boards"' });
      return new Response(page(await store.report()), { headers: { ...HEADERS, "content-type": "text/html; charset=utf-8" } });
    }
    return say(404);
  },
};
