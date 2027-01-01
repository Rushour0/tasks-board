import { DurableObject } from "cloudflare:workers";
import { loginPage, homePage, allPage, itemPage, picturePage, chatPage, chatLog, downPage, marks, marksList, needsYes, yesBar, usageLine, usagePage, clockIn, steady, checksPage, needsBadge, peekFragment, findList, findPage, replying, nudgeWords, reviewOf, learnedPage, versionPage, startPage, numbersPage, sentPage, reportPage } from "./pages.js";
import { buttons } from "./buttons.js";
import { parseReview, applied, wordsOf, ticketNote } from "./review.js";
import { readSend, change, copyOf, markOf, filesOf, NOT_THIS_LINE } from "./send.js";
import { wall as wallIn, fromWall as fromWallIn, age, dateWords, dayKey, dueAt, keepOff, stillGood, backFrom, morningOf, slot, nextMorning } from "./days.js";
import { ASK, askedAt, openedSinceDone } from "./asked.js";
import { fold, queryWords } from "./find.js";
import { notify, publicKey, validEndpoint } from "./push.js";
import { check as checkRule, apply as applyTap, clean as cleanRules, EMPTY, SWITCH } from "./learn.js";
import DEFAULTS from "./defaults.json" with { type: "json" };
import pkg from "../package.json"; // the one place the version is written
import { Stats } from "./tally.js";

const VERSION = pkg.version;
const PRESS = 600_000; // an older press of Update is dropped, here and on the laptop
const ORDER_KEPT = 2400_000, ACTS = ["run", "pause", "resume", "fix", "change", "undo"]; // presses on the Checks page
const MODES = ["on", "ask", "chat"]; // does a new version go in by itself there: yes, no by its settings, no because Chat is off
const newer = (a, b) => { const [x, y] = [a, b].map((v) => v.split(".").map(Number)); return x.reduce((d, n, k) => d || n - y[k], 0) > 0; };
// What the laptop says about versions, cut to size: nothing else is kept.
const NUMBER = /^\d{1,6}\.\d{1,6}\.\d{1,6}$/;
const number = (v) => (NUMBER.test(v) ? v : "");
const line = (v, n) => String(v ?? "").slice(0, n);
const linesOf = (v, n, long = 160) => (Array.isArray(v) ? v : []).slice(0, n).map((x) => line(x, long));
const offered = (o) => (number(o?.version) && /^[0-9a-f]{40,64}$/.test(o.commit) ? { version: o.version, commit: o.commit, notes: linesOf(o.notes, 6), changes: linesOf(o.changes, 20) } : null);
const blockedBy = (b) => (["changed", "setup", "chat"].includes(b?.why) ? { why: b.why, files: linesOf(b.files, 5, 200), line: line(b.line, 300) } : null);
function stateOf(x) {
  if (!x || !number(x.to) || !number(x.from)) return null;
  const at = { to: x.to, from: x.from };
  if (Number.isInteger(x.step) && x.step > 0 && x.step < 10) return { ...at, step: x.step };
  if (x.stuck) return { ...at, stuck: line(x.stuck, 200), lines: linesOf(x.lines, 8, 300) };
  if (x.back) return { ...at, back: line(x.back, 200) };
  return x.refused ? { ...at, refused: line(x.refused, 300) } : null;
}
const device = (agent) => (/iPhone|iPad/.test(agent) ? "iPhone" : /Android/.test(agent) ? "Android" : "computer");
const waitingIn = (list) => list.filter((i) => i.state === "review" && !(i.later > Date.now())).sort((a, b) => a.created - b.created);
const ID = /^[a-z0-9][a-z0-9-]{0,79}$/;
const MACHINE = /^[a-z0-9]{6,32}$/;
const FILE = /^[A-Za-z0-9][A-Za-z0-9._-]{0,99}$/;
const STATES = ["review", "answered", "building", "queued", "done"];
const TYPES = { png: "image/png", jpg: "image/jpeg", jpeg: "image/jpeg", webp: "image/webp", gif: "image/gif",
  mp4: "video/mp4", m4v: "video/mp4", mov: "video/quicktime", webm: "video/webm" };
const PART = 1_900_000; // Durable Object rows stop at 2 MB, so a longer file is kept in parts
const MAX_FILE = 25_000_000;
const SHA = /^[0-9a-f]{64}$/;
const mailBox = (id) => "mail:" + id; // where the files of a mail that waits are kept: no item can have this name
const everyFile = (i) => [i?.send, i?.sendBefore, i?.frozen].flatMap(filesOf);
const CHANGED_MAIL = "This changed while you had it open. Read it again, then type yes.";
const YEAR = 31536000;
const UNDO_MS = 8000; // sessions see an answer only after this, so a wrong tap can be taken back
const DAY = 86400_000;
const HOUR = 60 * 60_000;
const FID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/; // a file sent with a message, named by the browser
const KEEP_DAYS = 30, KEEP_BYTES = 250e6; // a server that copies the whole database every day holds these bytes many times
const COPY_PART = 450_000; // letters of up to 3 bytes: a row stops at 2 MB
const MOVE_TABLES = {
  items: ["id", "state", "data", "version", "updated"], files: ["item", "name", "type", "body"], parts: ["item", "name", "n", "body"],
  messages: ["id", "who", "text", "about", "at"], firsts: ["message", "done"], spoken: ["message"], buttons: ["message", "labels"], tapped: ["message"], sent: ["message", "cid"], quotes: ["message", "quoted"], seen: ["one", "message"],
  machines: ["id", "at", "data"], reminded: ["item", "round", "at"], uploads: ["id", "name", "type", "size", "w", "h", "at", "used", "gone", "body"],
  attached: ["message", "upload", "n"], noted: ["message", "rule", "short", "heard"], subs: ["endpoint"], pushlog: ["kind", "data"], stats: ["k", "v"],
};

// What a file is, from its bytes alone: [type, the extensions that fit it]. Anything that reads as text is plain text, so SVG and HTML never run.
const HARMLESS = "txt md csv tsv json log yaml yml toml ini".split(" ");
const STILL = ["heic", "heix", "heim", "heis", "hevc", "hevx", "hevm", "hevs", "mif1", "msf1", "avif", "avis"];
function sniff(b) {
  const at = (from, text) => [...text].every((c, n) => b[from + n] === c.charCodeAt(0));
  if (at(0, "\x89PNG\r\n\x1a\n")) return ["image/png", ["png"]];
  if (at(0, "\xff\xd8\xff")) return ["image/jpeg", ["jpg", "jpeg"]];
  if (at(0, "GIF87a") || at(0, "GIF89a")) return ["image/gif", ["gif"]];
  if (at(0, "RIFF") && at(8, "WEBP")) return ["image/webp", ["webp"]];
  if (at(4, "ftyp")) {
    const brand = String.fromCharCode(...b.subarray(8, 12));
    return STILL.includes(brand) ? null : brand === "qt  " ? ["video/quicktime", ["mov"]] : ["video/mp4", ["mp4", "m4v"]];
  }
  if (at(0, "\x1a\x45\xdf\xa3")) return ["video/webm", ["webm"]];
  if (at(0, "%PDF-")) return ["application/pdf", ["pdf"]];
  return ["text/plain", HARMLESS]; // if every byte of it reads as text: see takeUpload()
}
// A name that is safe in a header and on a disk, ending the way its content says.
function cleanName(name, [type, fits]) {
  const safe = String(name).replace(/[^A-Za-z0-9._-]/g, "-").replace(/^[.-]+/, ""), dot = safe.lastIndexOf(".");
  const old = dot > 0 ? safe.slice(dot + 1).toLowerCase() : "", ext = fits.includes(old) ? old : type === "text/plain" ? "txt" : fits[0];
  return `${(dot > 0 ? safe.slice(0, dot) : safe).slice(0, 59 - ext.length) || "file"}.${ext}`;
}
const meta = (u) => ({ id: u.id, name: u.name, type: u.type, size: u.size, w: u.w, h: u.h, gone: u.gone === 1 });
const fids = (form) => [...new Set(String(form.get("files") ?? "").split(",").filter(Boolean))].slice(0, 10);

// Times on the person's own clock.
const zone = (env) => env.TIMEZONE || "UTC";
const wall = (at, env) => wallIn(at, zone(env));
const fromWall = (y, mo, d, h, mi, env) => fromWallIn(y, mo, d, h, mi, zone(env));
const dayAt = (days, hour, env) => { const w = wall(Date.now(), env); return fromWall(w.year, w.month, w.day + days, hour, 0, env); };
function clock(at, env) {
  const w = wall(at, env), n = wall(Date.now(), env), days = Math.round((Date.UTC(w.year, w.month - 1, w.day) - Date.UTC(n.year, n.month - 1, n.day)) / DAY);
  const time = `${String(w.hour).padStart(2, "0")}:${String(w.minute).padStart(2, "0")}`;
  return days === 0 ? `at ${time}` : days === 1 ? `tomorrow at ${time}` : `on ${w.day} ${"Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(" ")[w.month - 1]} at ${time}`;
}
// Who is still to reply. The same person in the same direction keeps since when, and a "remind me later".
const realDay = (d) => (/^\d{4}-\d\d-\d\d$/.test(d) && new Date(d).getUTCDate() === Number(d.slice(8)) ? Date.parse(d) : NaN);
const goodRange = (r) => { const long = realDay(r?.to) - realDay(r?.from); return long >= 0 && long <= 365 * DAY; };
const goodReply = (r) => (r?.away == null || goodRange(r.away)) && typeof r?.who === "string" && typeof r.mine === "boolean" && r.who.trim().length > 0 && r.who.trim().length <= 40;
function replyOf({ who, mine, since, away }, old) {
  const now = Date.now(), name = String(who).trim().slice(0, 40), same = old?.who === name && old.mine === mine;
  return { who: name, mine, since: since === undefined ? (same ? old.since : now) : Number.isFinite(since) && since <= now ? since : now, ...(same && old.later && { later: old.later }), ...(away ? { away: { from: away.from, to: away.to } } : away === undefined && same && old.away ? { away: old.away } : {}) };
}
// What get() works out is never stored.
const bare = ({ id, state, version, updated, files, back, due, full, sentAt, nobody, ...data }) => data;
// A plan for the short and the full page, cut to shape: every part there, and one way for each answer, left empty for an answer that only
// leaves things as they are. Anything else is no plan.
function planOf(p, options) {
  const text = (v) => (typeof v === "string" ? v.trim().slice(0, 1200) : "");
  if (!p || !Array.isArray(p.ways) || !options.length || p.ways.length !== options.length) return null;
  const plan = { problem: text(p.problem), example: text(p.example), builds: text(p.builds), difference: text(p.difference),
    ways: p.ways.map((w) => ({ gain: text(w?.gain), cost: text(w?.cost), when: text(w?.when) })),
    more: (Array.isArray(p.more) ? p.more : []).slice(0, 4).map((m) => ({ title: text(m?.title), text: text(m?.text) })).filter((m) => m.title && m.text) };
  const parts = plan.ways.map((w) => Object.values(w).filter(Boolean).length);
  return [plan.problem, plan.example, plan.builds, plan.difference, parts.includes(3), parts.every((n) => n === 3 || !n)].every(Boolean) ? plan : null;
}
// Reminders nobody picked a time for wait from 22:00 until 08:00.
function awake(at, env) {
  const w = wall(at, env);
  return w.hour >= 8 && w.hour < 22 ? at : fromWall(w.year, w.month, w.day + (w.hour >= 22 ? 1 : 0), 8, 0, env);
}
function laterFrom(form, env) {
  const pick = String(form.get("in") ?? ""), own = /^(\d{4})-(\d\d)-(\d\d)T(\d\d):(\d\d)/.exec(String(form.get("at") ?? ""));
  if (pick === "now") return 0;
  if (pick === "1h") return Date.now() + (Number(env.REMIND_MS) || HOUR);
  if (pick === "8h") return Date.now() + 8 * HOUR;
  if (pick === "tonight") return dayAt(0, 20, env);
  if (pick === "morning") return dayAt(wall(Date.now(), env).hour < 5 ? 0 : 1, 9, env);
  return own ? fromWall(...own.slice(1).map(Number), env) : NaN;
}

// Only in tests (--var COUNT_READS:1): how many rows were read. Cloudflare's free plan stops the board for the day at 5 million.
function counted(sql, board) {
  board.reads = 0;
  return { exec(...q) { const c = sql.exec(...q), rows = c.toArray(); board.reads += c.rowsRead; return { toArray: () => rows, one: () => rows[0] }; } };
}

export class Board extends DurableObject {
  constructor(ctx, env) {
    super(ctx, env);
    this.sql = env.COUNT_READS ? counted(ctx.storage.sql, this) : ctx.storage.sql;
    this.sql.exec(`CREATE TABLE IF NOT EXISTS items (id TEXT PRIMARY KEY, state TEXT NOT NULL, data TEXT NOT NULL, version INTEGER NOT NULL, updated INTEGER NOT NULL);
      CREATE INDEX IF NOT EXISTS items_state ON items (state);
      CREATE TABLE IF NOT EXISTS files (item TEXT NOT NULL, name TEXT NOT NULL, type TEXT NOT NULL, body BLOB NOT NULL, PRIMARY KEY (item, name));
      CREATE TABLE IF NOT EXISTS parts (item TEXT NOT NULL, name TEXT NOT NULL, n INTEGER NOT NULL, body BLOB NOT NULL, PRIMARY KEY (item, name, n));
      CREATE TABLE IF NOT EXISTS messages (id INTEGER PRIMARY KEY AUTOINCREMENT, who TEXT NOT NULL, text TEXT NOT NULL, about TEXT, at INTEGER NOT NULL);
      CREATE TABLE IF NOT EXISTS spoken (message INTEGER PRIMARY KEY);
      CREATE TABLE IF NOT EXISTS buttons (message INTEGER PRIMARY KEY, labels TEXT NOT NULL);
      CREATE TABLE IF NOT EXISTS tapped (message INTEGER PRIMARY KEY);
      CREATE TABLE IF NOT EXISTS firsts (message INTEGER PRIMARY KEY, done INTEGER NOT NULL DEFAULT 0);
      CREATE TABLE IF NOT EXISTS sent (message INTEGER PRIMARY KEY, cid TEXT NOT NULL UNIQUE);
      CREATE TABLE IF NOT EXISTS quotes (message INTEGER PRIMARY KEY, quoted INTEGER NOT NULL);
      CREATE TABLE IF NOT EXISTS noted (message INTEGER PRIMARY KEY, rule TEXT NOT NULL, short TEXT NOT NULL, heard INTEGER NOT NULL);
      CREATE TABLE IF NOT EXISTS seen (one INTEGER PRIMARY KEY CHECK (one = 1), message INTEGER NOT NULL);
      CREATE TABLE IF NOT EXISTS subs (endpoint TEXT PRIMARY KEY);
      CREATE TABLE IF NOT EXISTS machines (id TEXT PRIMARY KEY, at INTEGER NOT NULL, data TEXT NOT NULL);
      CREATE TABLE IF NOT EXISTS reminded (item TEXT PRIMARY KEY, round INTEGER NOT NULL, at INTEGER NOT NULL);
      CREATE TABLE IF NOT EXISTS pushlog (kind TEXT PRIMARY KEY, data TEXT NOT NULL);
      CREATE TABLE IF NOT EXISTS tickets (id TEXT PRIMARY KEY, expires INTEGER NOT NULL);
      CREATE TABLE IF NOT EXISTS uploads (id TEXT PRIMARY KEY, name TEXT NOT NULL, type TEXT NOT NULL, size INTEGER NOT NULL, w INTEGER NOT NULL, h INTEGER NOT NULL, at INTEGER NOT NULL, used INTEGER NOT NULL DEFAULT 0, gone INTEGER NOT NULL DEFAULT 0, body TEXT NOT NULL);
      CREATE TABLE IF NOT EXISTS arriving (body TEXT PRIMARY KEY, at INTEGER NOT NULL);
      CREATE TABLE IF NOT EXISTS attached (message INTEGER NOT NULL, upload TEXT NOT NULL, n INTEGER NOT NULL, PRIMARY KEY (message, upload));
      CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v) WITHOUT ROWID;
      CREATE TABLE IF NOT EXISTS copy (n INTEGER PRIMARY KEY, body TEXT);
      CREATE TABLE IF NOT EXISTS stats (k TEXT PRIMARY KEY, v TEXT NOT NULL);
      CREATE TABLE IF NOT EXISTS alive (machine TEXT PRIMARY KEY, at INTEGER NOT NULL, busy TEXT NOT NULL) WITHOUT ROWID;
      CREATE INDEX IF NOT EXISTS uploads_kept ON uploads (at, size, id, body) WHERE gone = 0;
      CREATE INDEX IF NOT EXISTS uploads_unsent ON uploads (at, id, body) WHERE used = 0;
      ${["items", "files"].flatMap((t) => ["INSERT", "UPDATE", "DELETE"].map((on) => `CREATE TRIGGER IF NOT EXISTS copy_${t}_${on.toLowerCase()} AFTER ${on} ON ${t} BEGIN UPDATE meta SET v = '0' WHERE k = 'copy' AND v = '1'; END;`)).join("\n")}`);
    // The triggers say that the copy in rows() is out of date, also when an older version of this file does the writing after a step back.
    this.ctx.setWebSocketAutoResponse(new WebSocketRequestResponsePair("ping", "pong"));
    this.stats = new Stats(this, this.sql, VERSION);
  }
  // User stats (tally.js).
  statsView() {
    const v = this.stats.view(), at = (t) => (t ? clock(t - (this.stats.now() - Date.now()), this.env).replace(/^on /, "").replace(/^at /, "today at ") : "");
    return { ...v, nextWords: at(v.next), lastWords: at(v.last) };
  }
  statsCard() { return this.stats.card(); }
  async statsShown() { if (this.stats.shown()) await this.plan(); }
  async statsPress(what) { this.stats.press(what); this.ring("page"); await this.plan(); }
  async statsDelete() { const why = await this.stats.remove(); this.ring("page"); return why; }
  // Tests only (STATS_TEST): their own receiver, settings and clock, and the alarm at once.
  async statsTest({ set, rows, show, run, plan }) {
    if (set) this.stats.set("test", { ...this.stats.get("test"), ...set });
    for (const [k, v] of Object.entries(rows ?? {})) this.stats.set(k, v); // made-up counts for the pictures
    if (show) await this.statsShown();
    if (plan) await this.plan();
    if (run) await this.alarm();
    this.stats.forget();
    return { now: this.stats.now(), alarm: await this.ctx.storage.getAlarm(), rows: Object.fromEntries(this.stats.all()) };
  }
  readsNow() { return this.reads; }
  // Several questions in one call: Cloudflare counts each call as a request.
  many(list) { return list.map(([name, ...args]) => typeof this[name] === "function" && name !== "many" ? this[name](...args) : null); }
  meta(k, or = "") { return this.sql.exec("SELECT v FROM meta WHERE k = ?", k).toArray()[0]?.v ?? or; }
  // Short or full pages, for a question with a plan. Kept until the person presses the other one.
  fullPages() { return (this.full ??= this.meta("view") === "full"); }
  setFullPages(full) { this.full = full; this.setMeta("view", full ? "full" : "short"); }
  // The number of the last change. A page that has seen it gets a short "nothing new".
  revise() { this.sql.exec("INSERT INTO meta (k, v) VALUES ('rev', 1) ON CONFLICT(k) DO UPDATE SET v = v + 1"); }
  ring(...tags) {
    if (tags.includes("page")) this.revise();
    for (const tag of new Set(tags)) for (const socket of this.ctx.getWebSockets(tag)) try { socket.send("new"); } catch {}
  }
  socketAt(machine) {
    let at = 0; // when the laptop was last heard on an open line, which needs no storage
    for (const s of this.ctx.getWebSockets("agent")) {
      const a = s.deserializeAttachment?.();
      if (!machine || a?.machine === machine) at = Math.max(at, this.ctx.getWebSocketAutoResponseTimestamp(s) || a?.at || 0);
    }
    return at;
  }
  aliveAt(machine, busy = "") {
    if (!machine) return;
    const old = this.sql.exec("SELECT * FROM alive WHERE machine = ?", machine).toArray()[0], now = Date.now();
    if (!old || old.busy !== busy || now - old.at > (Number(this.env.AWAY_MS) || 90_000) / 2) this.sql.exec("INSERT OR REPLACE INTO alive (machine, at, busy) VALUES (?, ?, ?)", machine, now, busy);
  }
  // Is a laptop there? A new board gives the first one a moment to call.
  awake() {
    let { at } = this.sql.exec("SELECT max(at) AS at FROM alive").one();
    if (at == null && !(at = Number(this.meta("since", 0)))) this.sql.exec("INSERT INTO meta (k, v) VALUES ('since', ?)", at = Date.now());
    return Date.now() - Math.max(at, this.socketAt()) < (Number(this.env.AWAY_MS) || 90_000); // shorter only in tests
  }
  busyNow() { return (this.busy ??= this.sql.exec("SELECT busy FROM alive ORDER BY at DESC LIMIT 1").toArray()[0]?.busy ?? ""); }
  // Every task as it is in storage, read once and then kept in memory. Open pages ask for the whole list every few seconds, and the
  // free plan counts each row that is read. Whatever writes a task or its files calls stored() after it.
  rows() {
    if (this.kept) return this.kept;
    if (this.meta("copy") === "1") {
      try { return this.kept = new Map(JSON.parse(this.sql.exec("SELECT body FROM copy ORDER BY n").toArray().map((r) => r.body).join(""))); } catch {}
    }
    const files = {};
    for (const f of this.sql.exec("SELECT item, name FROM files ORDER BY item, name").toArray()) (files[f.item] ??= []).push(f.name);
    const rows = this.kept = new Map(this.sql.exec("SELECT * FROM items").toArray().map((r) => [r.id, { ...r, files: files[r.id] ?? [] }]));
    // Cloudflare drops an idle board from memory after 10 seconds. The copy brings every task back in a row or two, and not in one for each.
    const text = JSON.stringify([...rows]), pieces = [];
    for (let at = 0, end; at < text.length; at = end) {
      end = Math.min(text.length, at + COPY_PART);
      if (/[\ud800-\udbff]/.test(text[end - 1])) end--; // never through the middle of an emoji
      pieces.push(text.slice(at, end));
    }
    this.ctx.storage.transactionSync(() => { this.sql.exec("DELETE FROM copy"); pieces.forEach((body, n) => this.sql.exec("INSERT INTO copy (n, body) VALUES (?, ?)", n, body)); this.sql.exec("INSERT INTO meta (k, v) VALUES ('copy', '1') ON CONFLICT(k) DO UPDATE SET v = '1'"); });
    return rows;
  }
  stored(id) {
    const all = this.rows(), row = this.sql.exec("SELECT * FROM items WHERE id = ?", id).toArray()[0];
    if (!row) return all.delete(id);
    all.set(id, { ...row, files: this.sql.exec("SELECT name FROM files WHERE item = ? ORDER BY name", id).toArray().map((f) => f.name) });
  }
  newest(which) { return [...this.rows().values()].filter(which).sort((a, b) => b.updated - a.updated); }
  // A fresh copy each time, so a caller can change it.
  get(id) {
    const row = this.rows().get(id);
    if (!row) return null;
    const data = JSON.parse(row.data);
    const r = data.reply, home = r && backFrom(r.away, Date.now(), zone(this.env)), due = r && { off: home ? dateWords(morningOf(home, { zone: zone(this.env), hour: 12 }), zone(this.env)) : "", age: age(r.since, Date.now(), zone(this.env)), date: dateWords(r.since, zone(this.env)), back: r.later > Date.now() ? clock(r.later, this.env) : "" };
    return { ...data, id, state: row.state, version: row.version, updated: row.updated, files: [...row.files], back: data.later > Date.now() ? clock(data.later, this.env) : "", ...(data.yesOpen && ["building", "queued"].includes(row.state) && Date.now() - data.typed >= this.lapse() && { nobody: this.nobody(data.typed) }), ...(data.send && data.frozen && row.state === "done" && { sentAt: `Sent ${clock(data.finished ?? data.finishedBy ?? row.updated, this.env)}` }), ...(due && { due }), ...(data.plan && { full: this.fullPages() }) };
  }
  // A typed yes that no session claimed or wrote about since ("yesOpen"): after a while the pages say so.
  lapse() { return Number(this.env.YES_MS) || 3 * 60_000; } // shorter only in tests
  nobody(typed) {
    const t = clockIn(zone(this.env)), day = t.day(typed);
    const chat = (this.sql.exec("SELECT max(at) AS at FROM alive").one().at ?? 0) > Date.now() - 7 * DAY; // an assistant was here lately
    return { words: `You typed yes ${day === "today" ? "" : `${day} `}at ${t.short(typed)}. No session has picked it up yet.`, chat };
  }
  // Every open task, however old, and the finished ones that changed last.
  list(done = 300) {
    return [...this.newest((r) => r.state !== "done"), ...this.newest((r) => r.state === "done").slice(0, done)].sort((a, b) => b.updated - a.updated).map((r) => this.get(r.id));
  }
  // All finished tasks, with only what a count and a card need.
  finished() {
    return this.newest((r) => r.state === "done").map((r) => {
      const { title, project, session, summary, created, begun, finished, finishedBy, answer, asked, typed, viewed, wait, reply } = r.parsed ??= JSON.parse(r.data);
      return { id: r.id, updated: r.updated, title, project, session, summary, created, begun, finished, finishedBy, answer, asked, typed, viewed, wait, reply, state: "done", back: "" };
    });
  }
  waiting() {
    return waitingIn(this.list(0));
  }
  // Find a task: every word somewhere in the title, the words for a yes, the summary, the text or the project, finished ones too. Open ones first, then the
  // newest. The folded text is kept with the row in memory, so the next letter reads nothing and folds nothing again.
  find(q) {
    const words = queryWords(q);
    if (!words.length) return { words, total: 0, list: [] };
    const hits = [...this.rows().values()].filter((r) => {
      const d = r.parsed ??= JSON.parse(r.data), text = r.text ??= fold([d.title || r.id, d.yes, d.summary, d.body, d.project].join("\n"));
      return words.every((w) => text.includes(w));
    }).sort((a, b) => (a.state === "done") - (b.state === "done") || b.updated - a.updated);
    return { words, total: hits.length, list: hits.slice(0, 50).map((r) => this.get(r.id)) };
  }
  // Chat with the always-on assistant. who is "you" (only the signed-in page) or "agent".
  // "spoken" marks words a phone turned from speech into text: names can be wrong, and they are never a typed yes.
  // "cid" is the phone's own id for a message: a second try with the same one changes nothing.
  // "quote" is the id of the message this one replies to. "files" are ids of uploads; one that is not here saves nothing.
  // "first": to be done before other work. It also marks the open task it is about. "ahead" (a reply): messages answered before older ones.
  say(who, text, about = null, { tapped = false, spoken = false, first = false, cid = "", quote = 0, files = [], learned = null, ahead = [], yes = [] } = {}) {
    if (who === "you" && about && !this.rows().has(about)) about = null;
    if (cid && this.sql.exec("SELECT 1 FROM sent WHERE cid = ?", cid).toArray().length) return;
    const missing = files.filter((f) => !this.upload(f));
    if (missing.length) return { missing };
    let message, labels = null;
    if (who === "agent") ({ text, labels } = buttons(text));
    this.ctx.storage.transactionSync(() => {
      const { id } = this.sql.exec("INSERT INTO messages (who, text, about, at) VALUES (?, ?, ?, ?) RETURNING id", who, text, about, Date.now()).one();
      message = id;
      if (spoken) this.sql.exec("INSERT INTO spoken (message) VALUES (?)", id);
      if (labels) this.sql.exec("INSERT INTO buttons (message, labels) VALUES (?, ?)", id, JSON.stringify(labels));
      if (tapped) this.sql.exec("INSERT INTO tapped (message) VALUES (?)", id);
      if (first) this.sql.exec("INSERT INTO firsts (message) VALUES (?)", id);
      for (const done of ahead) this.sql.exec("UPDATE firsts SET done = 1 WHERE message = ?", done);
      if (learned?.id) this.sql.exec("INSERT INTO noted (message, rule, short, heard) VALUES (?, ?, ?, ?)", id, String(learned.id).slice(0, 20), String(learned.short ?? "").slice(0, 60), learned.heard ? 1 : 0);
      if (cid) this.sql.exec("INSERT INTO sent (cid, message) VALUES (?, ?)", cid, id);
      if (quote && this.message(quote)) this.sql.exec("INSERT INTO quotes (message, quoted) VALUES (?, ?)", id, quote);
      files.forEach((f, n) => { this.sql.exec("INSERT INTO attached (message, upload, n) VALUES (?, ?, ?)", id, f, n); this.sql.exec("UPDATE uploads SET used = 1 WHERE id = ?", f); });
    });
    if (who === "agent") { this.busy = ""; this.sql.exec("UPDATE alive SET busy = '' WHERE busy != ''"); }
    const said = who === "you" && !spoken && !tapped ? [...yes, ...(text ? this.typedYes(text) : [])] : [];
    if (said.length) this.setMeta("said", JSON.stringify([...this.saidYes(), [message, said]].slice(-30)));
    if (who === "you" && first && about) this.mark(about, true);
    this.ring("page", ...(who === "you" ? ["agent"] : []), ...(said.length ? ["wait"] : []));
  }
  // A button under the newest message. On an older one, or pressed twice, there is nothing to take.
  tap(message, n) {
    const last = this.sql.exec("SELECT id, (SELECT labels FROM buttons WHERE message = messages.id) AS labels FROM messages ORDER BY id DESC LIMIT 1").toArray()[0];
    const label = last?.id === message && last.labels ? JSON.parse(last.labels)[n] : "";
    if (label) this.say("you", label, null, { tapped: true });
  }
  // "Goes first" on an open task, until the session changes it, it is done, or the person takes it off. The task keeps its place in time.
  mark(id, on) {
    const old = this.get(id);
    if (!old || old.state === "done" || Boolean(old.first) === on) return false;
    const data = bare(old);
    if (on) data.first = Date.now(); else delete data.first;
    this.save(id, old.state, data, old.updated);
    return true;
  }
  // "Do this first" for a task that was sent earlier: one message about it. Pressed again, only the mark goes.
  doFirst(id, on) {
    if (this.get(id)?.state === "review") return false;
    if (!this.mark(id, on)) return false;
    if (on) this.say("you", "Do this task first.", id, { first: true });
    return true;
  }
  // Only the typed words themselves count, whatever the capitals, the quote marks or the full stop. The assistant still reads the message
  // and does the work; this takes the request off the list, so that nobody types it twice.
  typedYes(text) {
    const plain = (t) => t.toLowerCase().replace(/["'“”‘’*.!]/g, "").replace(/\s+/g, " ").trim();
    return this.markTyped((i) => !i.send && plain(i.yes) === plain(text)); // a mail takes its yes only where the mail is on the screen
  }
  // "yes" typed in the box of a card. It counts for the words that card showed and for nothing else: if they changed since, nothing happens.
  // The assistant gets it with those words.
  // "seen" is the version a review page was drawn from: edited text leaves the words as they were, so the words alone are not enough.
  yes(id, words, word, seen = null) {
    const i = this.get(id);
    if (i && seen !== null && Number(seen) !== i.version) return "changed";
    if (!/^\s*yes[.!]?\s*$/i.test(word) || !i || i.send || !needsYes(i) || i.yes !== words) return false;
    this.say("you", `Yes: ${words}`, id, { yes: this.markTyped((o) => o.id === id) });
    return true;
  }
  saidYes() { return JSON.parse(this.meta("said", "[]")); }
  // An assistant from before a yes was claimed acts on the message it reads. While one is at work no session is woken for a yes.
  oldAgent() { return (this.oldAt ??= Number(this.meta("old_agent", 0))); }
  claimsNow() { return Date.now() - this.oldAgent() > 7 * DAY; }
  heard(machine, claims) {
    if (!machine) return;
    const old = this.oldAgent();
    if (claims ? old : Date.now() - old > HOUR) this.setMeta("old_agent", (this.oldAt = claims ? 0 : Date.now()));
  }
  markTyped(which) {
    const marked = this.list(0).filter((i) => needsYes(i) && which(i)), open = this.claimsNow();
    for (const i of marked) {
      const { id, state } = i, data = bare(i);
      if (reviewOf(i)) data.frozen = { ...this.reviewOut(id), typed: Date.now() }; // what was on the screen, whatever is sent later
      delete data.yesBy;
      if (state === "review") this.stats.answered(i, null, Date.now());
      this.save(id, state === "review" ? "building" : state, { ...data, typed: Date.now(), yesOpen: open, asked: Date.now(), ...(state === "building" ? {} : { begun: Date.now() }) });
    }
    if (marked.length) this.plan(); // the alarm that says nobody came
    return marked.map(({ id, title }) => ({ id, title }));
  }
  // The typed yes on a mail or message. It counts for the version and the very words that were on the screen.
  async yesSend(id, version, hash) {
    const i = this.get(id);
    if (!i?.send || i.state !== "review" || i.typed) return false;
    const copy = copyOf(i.send, i.edits);
    if (Number(version) !== i.version || hash !== (await markOf(copy)) || this.get(id)?.version !== i.version) return "changed";
    if (filesOf(copy).some((f) => !this.fileInfo(mailBox(id), f.sha))) return "missing";
    const data = bare(i), now = Date.now();
    delete data.claimed; delete data.taker; delete data.sendBefore; delete data.later;
    this.stats.answered(i, null, now);
    this.save(id, "building", { ...data, frozen: { ...copy, typed: now }, typed: now, yesOpen: this.claimsNow(), begun: now, asked: now });
    this.say("you", `Yes: ${i.yes}`, id, { yes: [{ id, title: i.title }] });
    this.plan();
    return true;
  }
  // A change by hand, { block, text } or { field, text }, or "undo": the last one by hand, then what the session changed. Returns why not, or "".
  editSend(id, version, edit) {
    const old = this.get(id);
    if (!old?.send || old.state !== "review" || old.typed) return "This can no longer be changed.";
    if (Number(version) !== old.version) return "This changed while you had it open. Nothing was saved.";
    const data = bare(old), edits = [...(old.edits ?? [])];
    if (edit !== "undo") {
      const now = copyOf(old.send, edits), made = change(now, edit);
      if (made.error) return made.error;
      if (JSON.stringify(copyOf(made.message)) === JSON.stringify(now)) return "";
      edits.push({ ...edit, was: made.was });
    } else if (edits.length) edits.pop();
    else if (old.sendBefore) { data.send = old.sendBefore; delete data.sendBefore; delete data.removed; }
    else return "There is nothing to undo.";
    this.save(id, "review", { ...data, edits }, old.updated);
    return "";
  }
  putMailFile(id, sha, type, body) { this.store(mailBox(id), sha, type, body); }
  // Every file a message names has to be here. Its type and size are what the board saw, not what the session said.
  mailFiles(id, message) {
    for (const f of filesOf(message)) {
      const got = this.fileInfo(mailBox(id), f.sha);
      if (!got || got.size !== f.size) return { error: `the file ${f.name} has not arrived` };
      f.type = got.type;
    }
    const odd = message.inline.find((f) => !f.type.startsWith("image/"));
    return odd ? { error: `${odd.name} is not a picture: it cannot be inline` } : { message };
  }
  // What a review posts, with the person's changes, or the copy of a mail to send. After the typed yes it is the copy made then.
  reviewOut(id) {
    const i = this.get(id), review = i && !i.frozen && !i.send && parseReview(i.body);
    if (i?.frozen) return i.frozen;
    if (i?.send) return { ...copyOf(i.send, i.edits), typed: 0 };
    if (!review) return null;
    const ticket = review.ticket && { key: review.ticket.text, url: review.ticket.url, note: i.edits?.note ? ticketNote(review, i.edits) : null };
    return { pr: review.pr, ticket, verdict: review.verdict, words: wordsOf(review, i.edits), typed: 0, comments: applied(review, i.edits).map(({ level, file, line, text }) => ({ level, file, line: line ?? 0, text })) };
  }
  // The switch "Also note it on <ticket>" starts as the person last left it, and a review keeps what it was first shown with.
  showReview(id) {
    const old = this.get(id), review = old && reviewOf(old);
    if (review?.ticket && old.edits?.note === undefined) this.changeReview(old, review, { ...old.edits, note: this.meta("note_ticket") === "1" });
  }
  changeReview(old, review, edits) {
    const yes = wordsOf(review, edits);
    this.save(old.id, old.state, { ...bare(old), edits, yes, ...(yes !== old.yes && { yesAt: Date.now() }) }, old.updated);
  }
  // The cross, "Put back", the pen and the ticket switch on a review. The item keeps its place in the lists.
  editReview(id, n, how, text) {
    const old = this.get(id), review = old?.state === "review" && !old.typed && parseReview(old.body);
    if (!review || !(how.startsWith("ticket-") ? review.ticket : review.comments.some((c) => c.n === n))) return false;
    const edits = { ...old.edits, text: { ...old.edits?.text }, out: (old.edits?.out ?? []).filter((x) => x !== n) };
    if (how === "out") edits.out.push(n);
    if (how === "edit") edits.text[n] = text;
    if (how.startsWith("ticket-")) this.setMeta("note_ticket", (edits.note = how === "ticket-on") ? "1" : "0");
    this.changeReview(old, review, edits);
    return true;
  }
  message(id) { return this.sql.exec("SELECT id, who, text, id IN (SELECT message FROM spoken) AS spoken FROM messages WHERE id = ?", id).toArray()[0]; }
  quoteOf(id, files = (of) => this.filesOf(of)) {
    const row = this.sql.exec("SELECT quoted FROM quotes WHERE message = ?", id).toArray()[0], m = row && this.message(row.quoted);
    return m ? { ...m, files: files(m.id) } : null;
  }
  // Files sent with messages and answers. The body sits in "files" and "parts" under an item "up:..." of its own.
  upload(id) {
    const u = this.sql.exec("SELECT * FROM uploads WHERE id = ?", id).toArray()[0];
    return u ? meta(u) : null;
  }
  filesOf(message) { return this.sql.exec("SELECT u.* FROM attached a CROSS JOIN uploads u ON u.id = a.upload WHERE a.message = ? ORDER BY a.n", message).toArray().map(meta); }
  // The files of every message from this one on, in one read of "attached". CROSS JOIN keeps it from ever walking "uploads".
  filesFrom(first) {
    const by = new Map();
    for (const r of this.sql.exec("SELECT a.message, u.* FROM attached a CROSS JOIN uploads u ON u.id = a.upload WHERE a.message >= ? ORDER BY a.message, a.n", first).toArray()) by.set(r.message, [...(by.get(r.message) ?? []), meta(r)]);
    return by;
  }
  // A file arrives in parts, so that a big one never sits in memory whole. Each try has a place of its own ("body"); only a finished one
  // gets a row in "uploads", and of two tries for the same id the first to finish stays.
  putPart(body, n, bytes) {
    if (n) return void this.sql.exec("INSERT INTO parts (item, name, n, body) VALUES (?, 'file', ?, ?)", body, n, bytes);
    this.sql.exec("INSERT INTO arriving (body, at) VALUES (?, ?)", body, Date.now());
    this.sql.exec("INSERT INTO files (item, name, type, body) VALUES (?, 'file', '', ?)", body, bytes);
  }
  dropBody(body) { for (const t of ["files", "parts"]) this.sql.exec(`DELETE FROM ${t} WHERE item = ?`, body); this.sql.exec("DELETE FROM arriving WHERE body = ?", body); }
  putUpload(id, body, { name, type, size, w, h }) {
    this.ctx.storage.transactionSync(() => {
      if (this.upload(id)) return this.dropBody(body);
      this.sql.exec("UPDATE files SET type = ? WHERE item = ? AND name = 'file'", type, body);
      this.sql.exec("INSERT INTO uploads (id, name, type, size, w, h, at, body) VALUES (?, ?, ?, ?, ?, ?, ?, ?)", id, name, type, size, w, h, Date.now(), body);
      this.sql.exec("DELETE FROM arriving WHERE body = ?", body);
    });
    this.prune();
  }
  bodyOf(id) { return this.sql.exec("SELECT body FROM uploads WHERE id = ? AND gone = 0", id).toArray()[0]?.body ?? ""; }
  // Files are kept for a month and up to 250 MB in all, the oldest going first. The row stays, so the message can say the file is gone.
  // One that was never sent goes after a day, row and all.
  prune() {
    const test = this.env.FILE_DAYS || this.env.FILE_TOTAL, now = Date.now(), pruned = Number(this.meta("pruned", 0));
    if (!test && now - pruned < HOUR) return;
    this.sql.exec("INSERT INTO meta (k, v) VALUES ('pruned', ?) ON CONFLICT(k) DO UPDATE SET v = excluded.v", now);
    this.ctx.storage.transactionSync(() => {
      for (const { body } of this.sql.exec("SELECT body FROM arriving WHERE at < ?", now - DAY).toArray()) this.dropBody(body); // cut off halfway
      for (const { id, body } of this.sql.exec("SELECT id, body FROM uploads WHERE used = 0 AND at < ?", now - DAY).toArray()) { this.dropBody(body); this.sql.exec("DELETE FROM uploads WHERE id = ?", id); }
      const oldest = now - (Number(this.env.FILE_DAYS) || KEEP_DAYS) * DAY;
      let over = this.sql.exec("SELECT coalesce(sum(size), 0) AS n FROM uploads WHERE gone = 0").one().n - (Number(this.env.FILE_TOTAL) || KEEP_BYTES);
      for (const u of this.sql.exec("SELECT id, size, at, body FROM uploads WHERE gone = 0 ORDER BY at, rowid").toArray()) {
        if (u.at >= oldest && over <= 0) break;
        this.dropBody(u.body); this.sql.exec("UPDATE uploads SET gone = 1 WHERE id = ?", u.id); over -= u.size;
      }
    });
  }
  // Versions. The laptop says what it has, what is newer and how an install goes; a press of Update waits here for its next poll.
  version() { return (this.ver ??= JSON.parse(this.meta("version", "{}"))); }
  setVersion(v) { this.ver = JSON.parse(JSON.stringify(v)); this.setMeta("version", JSON.stringify(v)); }
  putVersion(input) {
    const old = this.version(), v = { ...old };
    if ("have" in input) Object.assign(v, { have: number(input.have), checked: Date.now() });
    if ("off" in input) v.off = input.off === true;
    if ("mode" in input) v.mode = MODES.includes(input.mode) ? input.mode : "";
    if ("went" in input) v.went = number(input.went?.version) ? { version: input.went.version, notes: linesOf(input.went.notes, 6) } : null;
    if ("new" in input) v.new = offered(input.new);
    if ("blocked" in input) v.blocked = blockedBy(input.blocked);
    if ("state" in input) { const s = stateOf(input.state); v.state = s && { ...s, at: Date.now() }; delete v.press; }
    if (v.state && !v.state.step && v.state.to === input.have) delete v.state; // put in by hand meanwhile
    this.setVersion(v);
    if (JSON.stringify({ ...old, checked: 0 }) !== JSON.stringify({ ...v, checked: 0 })) this.ring("page");
  }
  versionAsk() { return { ...this.versionGet(), now: this.stats.now(), auto: this.autoMay() }; }
  versionGet() { const v = this.version(); return { board: VERSION, have: v.have ?? "", ago: v.checked ? Date.now() - v.checked : null }; }
  // New versions that go in by themselves. What the person chose is kept in the stats table, so that it moves with the board; the times
  // are on the same clock as the totals, which only a test can move.
  auto() { return this.stats.get("auto") ?? {}; }
  setAuto(a) { this.stats.set("auto", a); this.ring("page"); }
  // May the laptop put one in now? Only a clear yes counts there: switched on, and the notice was on Home a day ago or more.
  autoMay() {
    const v = this.version(), a = this.auto();
    return v.mode === "on" && !v.off && !a.off && !this.env.MOVED_TO && Boolean(a.shown) && this.stats.now() - a.shown >= DAY;
  }
  autoCard() {
    const v = this.version();
    if (v.mode !== "on" || v.off) return null; // nothing more is read for a board where this does not apply
    const a = this.auto();
    return !a.off && !a.ok ? { seen: Boolean(a.shown) } : null;
  }
  autoShown() { if (!this.auto().shown) this.setAuto({ ...this.auto(), shown: this.stats.now() }); }
  // "auto-ok" and "auto-off" are the notice and the switch, "auto-on" the switch. Turning it on never stands in for the notice.
  autoPress(what) {
    const { off, ...a } = this.auto();
    if (what === "auto-off") this.setAuto({ ...a, off: true });
    else this.setAuto({ ...a, ...(off && what !== "auto-on" && { off }), ...((what === "auto-ok" || a.shown) && { ok: true }) });
  }
  pressed() {
    const p = this.version().press, age = p && Date.now() - p.at;
    return p && age < (Number(this.env.PRESS_MS) || PRESS) ? { id: p.at, age, version: p.version, commit: p.commit } : null;
  }
  versionView() {
    const v = this.version(), now = Date.now(), have = v.have || VERSION, s = v.state;
    const offer = v.new && newer(v.new.version, have) ? v.new : null;
    // An install that stops reporting is not shown as running for ever: one step takes 15 minutes at most.
    // A failed one gives way to a version that is newer still.
    const state = s && now - s.at < (s.step ? 20 * 60_000 : 7 * DAY) && !(s.back && offer && offer.version !== s.to) ? s : null;
    const { off: stopped, shown } = v.mode ? this.auto() : {}, auto = v.mode && !v.off ? { mode: v.mode, on: !stopped, waited: Boolean(shown) && this.stats.now() - shown >= DAY } : null;
    return { version: VERSION, have, offer, state, pressed: this.pressed(), blocked: v.blocked, off: v.off === true, checked: "new" in v, hidden: v.hidden === offer?.version, awake: offer ? this.awake() : false, auto, went: v.went?.version === have ? v.went : null };
  }
  // "Update", with the version and commit the page showed. Returns why it was not taken, or "".
  pressVersion(version, commit) {
    const view = this.versionView();
    if (view.pressed || view.state?.step) return ""; // a double tap
    if (view.offer?.version !== version || view.offer.commit !== commit || view.blocked) return "This changed while you had it open. Nothing was done.";
    if (!view.awake) return "Your laptop is offline. Nothing was done.";
    this.setVersion({ ...this.version(), press: { version, commit, at: Date.now() }, state: null });
    this.ring("page", "agent");
    return "";
  }
  notNow(version) { if (number(version)) { this.setVersion({ ...this.version(), hidden: version }); this.ring("page"); } }
  askClaude() {
    const s = this.versionView().state, why = s?.back ?? s?.stuck;
    if (why) this.say("you", `Version ${s.to} did not install. Look at why and tell me.\nThe reason given: ${why}`);
  }
  // The laptop asks this every few seconds, which also tells us it is awake. Kept in memory: no storage used.
  inbox(after, machine, learn = false, update = false, first = false) {
    this.here = machine || this.here;
    this.aliveAt(machine, this.busyNow());
    this.prune();
    const cols = "id, text, about, id IN (SELECT message FROM spoken) AS spoken, id IN (SELECT message FROM firsts) AS first, id IN (SELECT message FROM tapped) AS tapped";
    const rows = this.sql.exec(`SELECT ${cols} FROM messages WHERE id > ? AND who = 'you' ORDER BY id LIMIT 20`, after).toArray();
    // One sent first is not held back behind a long queue. "beyond": there are older ones that are not in this answer.
    if (first && rows.length === 20) rows.push(...this.sql.exec(`SELECT ${cols}, 1 AS beyond FROM messages WHERE id IN (SELECT message FROM firsts WHERE done = 0 AND message > ?) ORDER BY id LIMIT 20`, rows[19].id).toArray());
    const said = new Map(rows.length ? this.saidYes() : []); // which tasks a message typed the yes of
    const messages = rows
      .map((m) => ({ ...m, q: this.quoteOf(m.id), files: this.filesOf(m.id) }))
      .map((m) => ({ id: m.id, text: m.text, spoken: m.spoken === 1, ...(m.tapped === 1 && { tapped: true }), ...(m.first === 1 && { first: true }), ...(m.beyond && { beyond: true }), ...(said.has(m.id) && { yes: said.get(m.id) }), files: m.files, quote: m.q && { who: m.q.who, text: m.q.text.slice(0, 6000), spoken: m.q.spoken === 1, files: m.q.files }, about: m.about ? (({ id, title, state, session }) => ({ id, title, state, session }))(this.get(m.about) ?? { id: m.about, title: m.about, state: "removed", session: "" }) : null }));
    const taps = learn ? this.taps() : [], press = update ? this.pressed() : null; // in the same answer, so neither costs a request of its own
    return taps.length || press ? { messages, taps, ...(press && { update: press }) } : messages;
  }
  // What the laptop has to do for the first page, in the same answer as the messages: look for work, or take what was picked.
  startNews() { const s = this.startState(); return s ? { want: true, ...(s === "new" && { new: true }), ...(!this.found() && { none: true }) } : this.startJob() ? { job: true } : null; }
  // Presses on the Checks page. Each is handed to its laptop once; one nobody took for 10 minutes is dropped. A taken one stays until
  // that laptop has reported, so that the page does not fall back to the old state in between.
  orders() { return (this.ords ??= JSON.parse(this.meta("orders", "[]"))).filter((o) => Date.now() - o.at < ORDER_KEPT); }
  setOrders(list) { this.ords = list; this.setMeta("orders", JSON.stringify(list)); }
  takeOrders(machine) {
    if (!machine) return [];
    const all = this.orders(), mine = all.filter((o) => o.machine === machine && !o.taken);
    if (mine.length) this.setOrders(all.map((o) => (mine.includes(o) ? { ...o, taken: true } : o)));
    return mine.map(({ name, act, words }) => ({ name, act, ...(words && { words }) }));
  }
  // Only an act the laptop offers, for a check it has. Returns why it was not taken, or "". "change" and "new" carry the person's words; "new" has no name.
  orderCheck(machine, name, act, words = "") {
    const m = this.pressedOn(this.machines()).find((x) => x.id === machine), check = m?.checks?.find((c) => c.name === name);
    const worded = act === "change" || act === "new";
    if (act === "new" ? name || !m?.add : !check?.can?.includes(act)) return "This changed while you had it open. Nothing was done.";
    if (worded && !words) return "Write what to look for first.";
    if (!m.online) return "Laptop is offline. Nothing was done.";
    this.setOrders([...this.orders().filter((o) => o.machine !== machine || o.name !== name || Boolean(o.words) !== worded), { machine, name, act, at: Date.now(), ...(worded && { words }) }].slice(-40)); // words wait beside a press
    this.ring("page", "agent");
    return "";
  }
  // News on Home that was put away, for every device. The last 40.
  away() { return JSON.parse(this.meta("away", "[]")); }
  putAway(key) { this.setMeta("away", JSON.stringify([...this.away().filter((k) => k !== key), key].slice(-40))); this.ring("page"); }
  // The first page. Wanted on a board with no task and no message of the person, until it is answered or skipped, and again after
  // "Find my work". A board that was in use before has one or the other, so it never shows it by itself.
  startState() {
    const kept = (this.began ??= this.meta("start"));
    if (kept) return kept === "done" ? "" : kept;
    if (!this.rows().size && !this.sql.exec("SELECT 1 FROM messages WHERE who = 'you' LIMIT 1").toArray().length) return "new";
    this.setStart("done");
    return "";
  }
  setStart(v) { this.began = v; this.setMeta("start", v); }
  found() { return JSON.parse(this.meta("found", "null")); }
  // The page was opened: the laptop is asked to look, and "not answered yet" counts from the first time.
  startShown() {
    let since = Number(this.meta("start_at", 0));
    if (!since) this.setMeta("start_at", since = Date.now());
    const found = this.found();
    if (!found) this.ring("agent");
    return { found: found && { ...found, list: found.list.filter((r) => !this.onBoard(r)) }, waited: Date.now() - since };
  }
  // Picked before and not finished: it is on the board already.
  onBoard(r) { const i = this.get("start-" + r.id); return Boolean(i) && i.state !== "done"; }
  putFound({ chat, list }) {
    if (!this.startState()) return false;
    const text = (v, n) => String(v ?? "").slice(0, n);
    const found = { chat: chat !== false, list: (Array.isArray(list) ? list : []).filter((r) => /^[0-9a-f]{12}$/.test(r?.id) && text(r.title, 80).trim()).slice(0, 24)
      .map((r) => ({ id: r.id, title: text(r.title, 80), project: text(r.project, 40), at: Number(r.at) || 0, open: r.open === true, name: text(r.name, 80) })) };
    const now = JSON.stringify(found);
    if (now !== this.meta("found")) { this.setMeta("found", now); this.ring("page"); }
    return true;
  }
  // What was picked becomes tasks, once: a second press finds the page answered.
  startPress(ids, words) {
    if (!this.startState()) return false;
    const found = this.found(), chat = found?.chat !== false, picks = [];
    for (const r of found?.list ?? []) {
      const task = "start-" + r.id;
      if (!ids.includes(r.id) || this.onBoard(r)) continue;
      this.put(task, { state: r.open ? "building" : "queued", title: r.title, project: r.project, session: r.open ? r.name : "", asked: true,
        summary: r.open ? `Open on your laptop.${chat ? " It was asked where it stands." : ""}` : `Last worked on ${dateWords(r.at, zone(this.env))}. Not open now.` });
      picks.push({ id: r.id, task, title: r.title, name: r.name, open: r.open, at: r.at });
    }
    if (words) {
      const task = "new-" + Date.now().toString(36), title = words.replace(/\s+/g, " ").slice(0, 80).trim();
      this.put(task, { state: "queued", title, body: words, asked: true, summary: "You asked for this." });
      picks.push({ task, title, open: false });
    }
    this.setStart("done");
    this.setMeta("found", "null");
    if (chat && picks.length) this.setMeta("startjob", JSON.stringify({ at: Date.now(), picks }));
    this.ring("page", "agent");
    return true;
  }
  findAgain() {
    this.setStart("again");
    this.setMeta("found", "null");
    this.setMeta("start_at", 0);
    this.ring("agent");
  }
  // The job of one press goes to one laptop. It may ask again (a lost reply), until it says it is done.
  startJob() { return JSON.parse(this.meta("startjob", "null")); }
  takeStart(by) {
    const job = this.startJob();
    if (!job || (job.by && job.by !== by)) return null;
    this.setMeta("startjob", JSON.stringify({ ...job, by }));
    return { ...job, by };
  }
  endStart() { this.setMeta("startjob", "null"); }
  // Auto learning. The laptop's file is the master; this is its last copy, with what was tapped since on top.
  learnedView() { return JSON.parse(this.meta("taps", "[]")).reduce(applyTap, JSON.parse(this.meta("learned", "null")) ?? EMPTY); }
  taps() { return JSON.parse(this.meta("taps", "[]")); }
  putLearned(input) {
    const text = JSON.stringify(cleanRules(input)), old = this.meta("learned"), taps = this.taps(), left = taps.filter((t) => t.n > (Number(input?.done) || 0) && (input?.off !== true || SWITCH.includes(t.do)));
    if (left.length !== taps.length) this.setMeta("taps", JSON.stringify(left));
    if (text !== old) this.setMeta("learned", text);
    if (text !== old || left.length !== taps.length) this.ring("page");
  }
  // A tap on the page, kept until the laptop has taken it. Returns why it was refused, or "".
  tapRule(what, id, rule) {
    const view = this.learnedView(), has = (list) => view[list].some((r) => r.id === id);
    const flip = SWITCH.includes(what);
    if (view.off && !flip) return "off";
    if (flip && !DEFAULTS.some((d) => d.id === id)) return "gone";
    if (what === "add" || what === "save") { const why = checkRule(rule); if (why) return why; }
    if (what !== "add" && !flip && !{ save: ["rules"], del: ["rules", "heard"], undo: ["rules", "heard"], keep: ["heard"], no: ["heard"], back: ["dropped"] }[what]?.some(has)) return "gone";
    const taps = this.taps(), n = Math.max(Date.now(), Number(this.meta("tap_n", 0)) + 1);
    this.setMeta("tap_n", n);
    this.setMeta("taps", JSON.stringify([...taps, { n, do: what, id: what === "add" ? "p" + n.toString(36) : id, ...((what === "add" || what === "save") && { rule }) }].slice(-100)));
    this.ring("page", "agent");
    return "";
  }
  // Sent during a long turn, when nothing else calls. It has to keep the machine online too, or the page says "Laptop offline" while it works.
  setBusy(text, machine = this.here) {
    const changed = text !== this.busyNow();
    this.busy = text; this.aliveAt(machine, text);
    if (changed) this.ring("page");
  }
  chat(read) {
    const rows = this.sql.exec("SELECT *, id IN (SELECT message FROM spoken) AS spoken, (SELECT cid FROM sent WHERE message = messages.id) AS cid, (SELECT done FROM firsts WHERE message = messages.id) AS done, (SELECT labels FROM buttons WHERE message = messages.id) AS labels FROM messages ORDER BY id DESC LIMIT 60").toArray().reverse();
    const first = rows[0]?.id ?? 0, files = rows.length ? this.filesFrom(first) : new Map();
    const quoted = (of) => (of >= first ? files.get(of) ?? [] : this.filesOf(of)); // only an older quoted message costs another look
    const notes = new Map(this.sql.exec("SELECT * FROM noted WHERE message >= ?", first).toArray().map((r) => [r.message, r])), rules = notes.size ? this.learnedView() : EMPTY;
    const noted = (n) => { const has = (list) => rules[list].some((r) => r.id === n.rule); return { id: n.rule, short: n.short, state: has("heard") ? "heard" : has("dropped") ? "no" : has("rules") || !n.heard ? "yes" : "heard" }; };
    const list = rows.map((m) => ({ ...m, quote: m.who === "you" ? this.quoteOf(m.id, quoted) : null, files: files.get(m.id) ?? [], noted: notes.has(m.id) ? noted(notes.get(m.id)) : null }));
    const last = list.at(-1);
    for (const m of list) m.buttons = m === last && m.who === "agent" && m.labels ? JSON.parse(m.labels) : null;
    if (read && last && last.id > this.lastSeen()) this.sql.exec("INSERT OR REPLACE INTO seen (one, message) VALUES (1, ?)", last.id);
    const about = Object.fromEntries(list.filter((m) => m.about && m.who === "you").map((m) => [m.about, this.get(m.about)?.title ?? m.about]));
    // A reply's "about" is the last message it had read, so a message sent meanwhile still counts as waiting.
    const read_ = Math.max(0, ...list.filter((m) => m.who === "agent").map((m) => Number(m.about) || 0));
    for (const m of list) m.first = m.done === 0 && m.id > read_; // the "First" mark, until it is answered
    const waiting = list.some((m) => m.who === "you" && m.id > read_ && m.done !== 1);
    return { list, about, waiting, busy: this.busyNow(), awake: this.awake() };
  }
  lastSeen() { return this.sql.exec("SELECT message FROM seen").toArray()[0]?.message ?? 0; }
  unread() { return this.sql.exec("SELECT id, text, at FROM messages WHERE id > ? AND who = 'agent' ORDER BY id DESC LIMIT 1", this.lastSeen()).toArray()[0] ?? null; }
  subscriptions() { return this.sql.exec("SELECT endpoint FROM subs").toArray().map((r) => r.endpoint); }
  subscribe(endpoint) {
    this.sql.exec("INSERT OR IGNORE INTO subs (endpoint) VALUES (?)", endpoint);
    this.sql.exec("DELETE FROM subs WHERE rowid NOT IN (SELECT rowid FROM subs ORDER BY rowid DESC LIMIT 10)");
  }
  unsubscribe(endpoint) { this.sql.exec("DELETE FROM subs WHERE endpoint = ?", endpoint); }
  // The Claude sessions open on each machine. One row per machine, so one never overwrites another's list.
  putMachine({ machine, sessions, ended, usage, checks, add }) {
    const text = (v, n) => String(v ?? "").slice(0, n), time = (v) => (Number.isFinite(v) ? v : 0), list = (v, n) => (Array.isArray(v) ? v : []).slice(0, n);
    const talk = (t) => (t && typeof t === "object" ? { you: text(t.you, 500), said: text(t.said, 140), at: time(t.at) } : null); // what was written in a check's box, and the answer
    const data = {
      name: text(machine.name, 30) || "Laptop",
      sessions: list(sessions, 60).map((s) => ({ name: text(s.name, 80), project: text(s.project, 40), account: text(s.account, 20), background: s.background === true, busy: s.busy === true,
        waiting: s.waiting === true, started: time(s.started), chat: /^session_[A-Za-z0-9]+$/.test(s.chat ?? "") ? s.chat : "", ours: s.ours === true })),
      ended: list(ended, 10).map((s) => ({ name: text(s.name, 80), started: time(s.started), ended: time(s.ended) })),
      usage: list(usage, 5).map((u) => ({ account: text(u.account, 20), at: time(u.at), limits: list(u.limits, 6).map((l) => ({ kind: l.kind === "session" ? "session" : "week", of: text(l.of, 30), left: Math.min(100, Math.max(0, Math.round(time(l.left)))), resets: time(l.resets) })) })),
      checks: list(checks, 20).map((c) => ({ name: text(c.name, 40), reads: text(c.reads, 60), often: text(c.often, 40), lives: text(c.lives, 120), ran: time(c.ran), next: time(c.next), late: time(c.late), found: text(c.found, 60),
        problem: text(c.problem, 80), running: time(c.running), why: text(c.why, 80), chat: /^session_[A-Za-z0-9]+$/.test(c.chat ?? "") ? c.chat : "", task: ID.test(c.task || "-") ? c.task : "",
        since: time(c.since), last: list(c.last, 5).map((l) => ({ at: time(l.at), found: text(l.found, 60), new: l.new === true })), lines: list(c.lines, 3).map((l) => text(l, 140)),
        paused: c.paused === true, can: list(c.can, 6).filter((a) => ACTS.includes(a)), old: text(c.old, 60), talk: talk(c.talk) })),
      add: add && typeof add === "object" ? { talk: talk(add.talk) } : null,
    };
    const old = this.sql.exec("SELECT data FROM machines WHERE id = ?", machine.id).toArray()[0]?.data, wasOnline = Date.now() - (this.sql.exec("SELECT at FROM alive WHERE machine = ?", machine.id).toArray()[0]?.at ?? 0) < 90_000;
    const visible = (text) => {
      const v = JSON.parse(text || "{}");
      for (const s of v.sessions ?? []) { delete s.busy; delete s.waiting; }
      for (const u of v.usage ?? []) delete u.at;
      return JSON.stringify(v);
    };
    this.sql.exec("INSERT OR REPLACE INTO machines (id, at, data) VALUES (?, ?, ?)", machine.id, Date.now(), JSON.stringify(data));
    const orders = this.orders(), open = orders.filter((o) => o.machine !== machine.id || !o.taken);
    if (open.length < orders.length) { this.setOrders(open); this.ring("page"); } // the report says it itself now
    this.aliveAt(machine.id, this.busyNow());
    this.sql.exec("DELETE FROM machines WHERE at < ?", Date.now() - 30 * DAY);
    // Sessions turn busy and idle all day. That waits for the page's next look and rings no bell.
    if (!wasOnline || visible(old) !== visible(JSON.stringify(data))) this.ring("page"); else if (JSON.stringify(JSON.parse(old).sessions) !== JSON.stringify(data.sessions)) this.revise();
  }
  machines() {
    return this.sql.exec("SELECT * FROM machines ORDER BY id").toArray().map((r) => {
      const seen = Math.max(r.at, this.sql.exec("SELECT at FROM alive WHERE machine = ?", r.id).toArray()[0]?.at ?? 0, this.socketAt(r.id));
      const online = Date.now() - seen < 90_000;
      return { ...JSON.parse(r.data), id: r.id, sent: r.at, seen, online };
    }).sort((a, b) => b.online - a.online || b.seen - a.seen).map((m, n) => steady(m, Boolean(this.busyNow()), !n));
  }
  // What a phone should pop up now: questions first, then a chat reply. It asks after every push, so nothing is lost when two
  // arrive together; the service worker skips what it already showed.
  popups() {
    const since = Date.now() - 15 * 60_000;
    const rounds = Object.fromEntries(this.sql.exec("SELECT * FROM reminded").toArray().map((r) => [r.item, r]));
    const all = this.list(0).filter((i) => i.state === "review").map((i) => ({ ...i, reminded: rounds[i.id]?.round === i.history.length ? rounds[i.id].at : 0 }));
    const open = waitingIn(all);
    const reply = this.unread();
    return { all, open, fresh: open.filter((i) => Math.max(i.updated, i.reminded, i.later ?? 0) > since), reply: reply && reply.at > since ? reply : null };
  }
  log(kind, data) { this.sql.exec("INSERT OR REPLACE INTO pushlog (kind, data) VALUES (?, ?)", kind, JSON.stringify(data)); }
  pushed(origin, results) {
    this.log("sent", { at: Date.now(), results });
    this.log("origin", origin);
  }
  shown(agent, titles) { this.log("shown " + device(agent), { at: Date.now(), titles }); }
  opened(agent) { this.log("opened " + device(agent), { at: Date.now() }); }
  pushStatus() {
    const by = {};
    for (const e of this.subscriptions()) { const h = new URL(e).hostname; const k = h.includes("apple") ? "Apple" : h.includes("google") ? "Chrome or Android" : h.includes("mozilla") ? "Firefox" : "Windows"; by[k] = (by[k] ?? 0) + 1; }
    const log = Object.fromEntries(this.sql.exec("SELECT * FROM pushlog").toArray().map((r) => [r.kind, JSON.parse(r.data)]));
    const named = (p) => Object.fromEntries(Object.entries(log).filter(([k]) => k.startsWith(p)).map(([k, v]) => [k.slice(p.length), v]));
    return { devices: by, sent: log.sent ?? null, shown: named("shown "), opened: named("opened ") };
  }
  // "Remind me later": the question leaves "Needs you" until then. It stays unanswered, so whoever waits for it keeps waiting.
  async snooze(id, until) {
    const old = this.get(id);
    if (old?.state !== "review") return false;
    // Hours a question was put away are not counted in how fast it was answered.
    const t = old.timing, now = Date.now(), timing = t && { from: t.from, parked: (t.parked ?? 0) + (t.parkedAt ? Math.max(0, Math.min(now, old.later ?? now) - t.parkedAt) : 0), ...(until && { parkedAt: now }) };
    this.save(id, "review", { ...bare(old), later: until, ...(timing && { timing }) }, old.updated);
    await this.plan();
    return true;
  }
  // The next moment something has to happen: a question coming back, the one reminder for a question open for an hour, or the day's one for replies.
  async plan() {
    const wait = Number(this.env.REMIND_MS) || HOUR; // shorter only in tests
    const times = [];
    for (const i of this.popups().all) {
      if (i.later > Date.now()) times.push(i.later); // the person picked this time, so it also holds at night
      else if (i.later > (this.lastReturn())) times.push(Date.now());
      else if (!i.reminded) times.push(awake(Math.max(i.updated, i.later ?? 0) + wait, this.env));
    }
    const cal = this.cal(), ready = this.replyTimes(cal).map(([, at]) => at);
    let next = Number(this.meta("replies_next", 0));
    if (!stillGood(next, Date.now(), cal)) { next = ready.length ? slot(Math.max(Math.min(...ready), Date.now()), cal, this.meta("replies_day")) : 0; this.setMeta("replies_next", next); }
    if (next) times.push(next);
    for (const i of this.list(0)) if (i.yesOpen && i.typed + this.lapse() > Date.now()) times.push(i.typed + this.lapse());
    const send = this.stats.alarmAt();
    if (send) times.push(send);
    if (times.length) await this.ctx.storage.setAlarm(Math.max(Math.min(...times), Date.now() + 200));
    else await this.ctx.storage.deleteAlarm();
  }
  lastReturn() { return JSON.parse(this.sql.exec("SELECT data FROM pushlog WHERE kind = 'returned'").toArray()[0]?.data ?? "0"); }
  async alarm() {
    const wait = Number(this.env.REMIND_MS) || HOUR, now = Date.now(), since = this.lastReturn();
    const totals = this.stats.due(); // sets the next time before plan() reads it
    const { all } = this.popups();
    const back = all.filter((i) => i.later && i.later <= now && i.later > since);
    const due = awake(now, this.env) > now ? [] : all.filter((i) => !i.reminded && !(i.later > now) && !back.includes(i) && Math.max(i.updated, i.later ?? 0) + wait <= now);
    for (const i of due) this.sql.exec("INSERT OR REPLACE INTO reminded (item, round, at) VALUES (?, ?, ?)", i.id, i.history.length, now);
    if (back.length) this.log("returned", now);
    const cal = this.cal(), nudge = stillGood(Number(this.meta("replies_next", 0)), now, cal) && this.overdue(now, cal).length > 0;
    if (Number(this.meta("replies_next", 0)) <= now) this.setMeta("replies_next", 0);
    if (nudge) { this.setMeta("replies_day", dayKey(now, cal.zone)); this.setMeta("replies_at", now); }
    // Open pages hear that nobody came for a yes.
    const lapsed = this.list(0).some((i) => i.nobody && i.typed + this.lapse() > Number(this.meta("lapsed", 0)));
    if (lapsed) this.setMeta("lapsed", now);
    if (back.length || due.length || nudge || lapsed) this.ring("page");
    await this.plan();
    const origin = this.sql.exec("SELECT data FROM pushlog WHERE kind = 'origin'").toArray()[0];
    if ((due.length || back.length || nudge) && origin) await notify(this.env, this, JSON.parse(origin.data));
    await this.stats.send(totals); // last: a receiver that is slow holds nothing up
  }
  // A ticket signs in once. The iPhone home-screen app starts without Safari's cookies, so it opens with one.
  ticket() {
    const id = crypto.randomUUID() + crypto.randomUUID();
    this.sql.exec("DELETE FROM tickets WHERE expires < ?", Date.now());
    this.sql.exec("INSERT INTO tickets (id, expires) VALUES (?, ?)", id, Date.now() + DAY);
    return id;
  }
  useTicket(id) {
    return this.sql.exec("DELETE FROM tickets WHERE id = ? AND expires > ? RETURNING id", id, Date.now()).toArray().length === 1;
  }
  save(id, state, data, at = Date.now()) {
    const was = this.rows().get(id);
    if (state === "done" && was?.state !== "done") this.stats.finished(data.finished ?? Date.now(), 1);
    if (state !== "done" && was?.state === "done") { const { finished } = JSON.parse(was.data); if (finished) this.stats.finished(finished, -1); } // opened again, or Undo
    this.sql.exec(`INSERT INTO items (id, state, data, version, updated) VALUES (?, ?, ?, 1, ?)
      ON CONFLICT(id) DO UPDATE SET state = excluded.state, data = excluded.data, version = version + 1, updated = excluded.updated`,
      id, state, JSON.stringify(data), at);
    this.stored(id);
    this.ring("page");
    return this.get(id);
  }
  // Fields the caller leaves out keep their old value. Answers can only come from answer().
  put(id, input) {
    const old = this.get(id);
    // Sent again after a lost connection: it was already saved, and an answer may have come in since. Changing nothing keeps that answer.
    const once = /^[A-Za-z0-9-]{8,64}$/.exec(input.try ?? "")?.[0];
    if (once && old?.tries?.includes(once)) return { item: old, asked: false };
    const data = { history: old?.history ?? [], answer: old?.answer ?? null, created: old?.created ?? Date.now() };
    for (const k of ["title", "summary", "body", "project", "session", "chat", "why", "research"]) data[k] = String(input[k] ?? old?.[k] ?? "");
    data.tries = [...(old?.tries ?? []), ...(once ? [once] : [])].slice(-10);
    // When the person asked for it, and whether the finished task was opened since.
    if (input.asked === true) data.asked = Date.now();
    else if (old?.asked) data.asked = old.asked;
    if (old?.viewed) data.viewed = old.viewed;
    // The next run of repeating work. A later put without it takes it away.
    if (Number.isFinite(input.next) && input.next > 0) data.next = input.next;
    data.options = (input.options ?? old?.options ?? []).map(String).slice(0, 6);
    const pick = input.pick === undefined && !input.options ? old?.pick : input.pick;
    data.pick = Number.isInteger(pick) && pick >= 0 && pick < data.options.length ? pick : null;
    // New answers without a plan take the old one away: its lines belong to the answers it was written for.
    const plan = planOf(input.plan === undefined && !input.options ? old?.plan : input.plan, data.options);
    if (plan) data.plan = plan;
    if (input.state === "review" && data.answer) {
      data.history = [...data.history, data.answer];
      data.answer = null;
    }
    // Pictures of a change: which one is today's and which is the proposal.
    data.shots = (Array.isArray(input.shots) ? input.shots : old?.shots ?? []).slice(0, 12)
      .filter((s) => FILE.test(s?.file ?? "") && ["now", "proposed"].includes(s.kind)).map((s) => ({ file: s.file, kind: s.kind, wide: s.wide === true }));
    // The exact words that have to be typed in Chat before this goes on (a release, a mail, a delete). "typed" is when they were.
    const used = input.state === "review" && old?.typed && !old.send && input.yes === undefined; // asked again: the yes it had is gone with its words
    data.yes = input.state === "done" || used ? "" : String(input.yes ?? old?.yes ?? "").trim().slice(0, 80);
    if (data.yes) data.yesAt = input.yes === undefined ? old.yesAt : Date.now();
    if (data.yes && old?.typed && input.yes === undefined) data.typed = old.typed;
    const state = input.state ?? old?.state ?? "review";
    // A mail or message that waits for its yes. A new question without one takes the old one away.
    const sending = input.send ?? (input.options && state === "review" ? null : old?.send);
    const fresh = Boolean(input.send) && JSON.stringify(input.send) !== JSON.stringify(old?.send);
    if (sending) {
      data.send = sending;
      if (input.send) data.removed = input.removed;
      if (fresh) {
        delete data.typed;
        if (old?.send && !old.frozen) data.sendBefore = copyOf(old.send, old.edits); // what the person saw last, so the change is marked
      } else {
        for (const k of ["sendBefore", "edits", ...(input.send ? [] : ["removed"])]) if (old?.[k]) data[k] = old[k];
        if (old?.frozen && input.yes === undefined) Object.assign(data, { frozen: old.frozen }, old.claimed && { claimed: old.claimed }, old.taker && { taker: old.taker });
      }
    }
    // A review that waits: the words come from its body and the person's changes, whatever was sent, and a new body drops the changes.
    if (!sending && !old?.send && old?.edits && old.body === data.body) data.edits = old.edits;
    const review = !sending && state === "review" && parseReview(data.body);
    if (review) {
      data.yes = wordsOf(review, data.edits);
      data.yesAt = old?.yes === data.yes && old.yesAt ? old.yesAt : Date.now();
      delete data.typed;
    } else if (!sending) {
      if (old?.frozen && !old.send) data.frozen = old.frozen;
      if (input.yes === undefined && old?.state === "review" && parseReview(old.body)) data.yes = ""; // no longer a review: its words go with it
    }
    // What a reviewer checks first. An empty set takes the box away; a set with gaps shows them as "Not checked".
    const facts = input.facts ?? old?.facts ?? {};
    data.facts = Object.fromEntries(["tests", "size", "risk", "undo"].filter((k) => facts[k]).map((k) => [k, String(facts[k]).slice(0, 80)]));
    // Not started, and not next either: "hold" when the person put it off, or the name of whoever it waits for. A new state ends it.
    if (state === "queued") data.wait = String(input.wait ?? (old?.state === "queued" ? old.wait ?? "" : "")).trim().slice(0, 40);
    // A task that waits for a person has that person's reply to come, and loses it with the wait. Asked or finished, it waits for nobody.
    const had = old?.reply, tied = had && !had.mine && old.state === "queued" && old.wait === had.who;
    let reply = input.reply !== undefined ? input.reply : tied && (state !== "queued" || data.wait !== old.wait) ? null : had;
    if (input.reply === undefined && state === "queued" && input.wait !== undefined && data.wait && data.wait !== "hold") reply = { who: data.wait, mine: false };
    if (reply && state !== "done" && state !== "review") data.reply = replyOf(reply, had);
    // The moment it was finished stays through later edits. Opened again, it gets a new one. A task finished before the board kept this
    // has none: then "finishedBy" is its last change before the first edit.
    if (state === "done") {
      if (old?.state !== "done") data.finished = Date.now();
      else if (old.finished) data.finished = old.finished;
      else data.finishedBy = old.finishedBy ?? old.updated;
    }
    // When it was asked, for how long an answer takes (stats). A new question starts again.
    const timing = state === "review" && old?.state !== "review" ? { from: Date.now() } : old?.timing;
    if (timing) data.timing = timing;
    // The moment work on it began, kept through later edits and when it is finished. Tasks from before the board kept it have none.
    if (state === "building" && old?.state !== "building") data.begun = Date.now();
    else if (old?.begun) data.begun = old.begun;
    if (state === "review" && old?.state === "review" && old.later) data.later = old.later; // a changed text does not bring it back early
    if (input.first === true) data.first = Date.now(); // "do this first", said in Chat: until the session changes the task
    // "quiet" is for relabelling: the item keeps its place in the lists.
    const item = this.save(id, state, data, input.quiet === true && old ? old.updated : undefined);
    if (fresh || (old?.send && !sending)) this.dropMailFiles(id, everyFile(data));
    return { item, asked: state === "review" && old?.state !== "review", replied: Boolean(had || data.reply) };
  }
  // A finished task that was asked for leaves "You asked for" once its page or its sheet was shown. Its place and version stay.
  sawDone(id) {
    const old = this.get(id);
    if (old?.state !== "done" || !askedAt(old) || openedSinceDone(old)) return;
    this.sql.exec("UPDATE items SET data = ? WHERE id = ?", JSON.stringify({ ...bare(old), viewed: Date.now() }), id);
    this.stored(id);
    this.revise();
  }
  // "Ask for updates": one message in Chat, at most once in 5 minutes.
  updatesAsked() { return Date.now() - Number(this.meta("asked_updates", 0)) < 5 * 60_000; }
  askUpdates() {
    if (this.updatesAsked()) return;
    this.setMeta("asked_updates", Date.now());
    this.say("you", ASK);
  }
  // PUT /api/replies: an open task gets only who is to reply, and keeps its place. A missing or finished one is opened as "queued".
  setReply(id, input) {
    const old = this.get(id), { who, mine, since, away, title, summary, project, session } = input;
    if (old?.state === "review") return { error: "this is a question that waits for an answer", status: 409 };
    if (old && old.state !== "done") {
      const data = bare(old); delete data.was; delete data.first; delete data.yesOpen;
      return { item: this.save(id, old.state, { ...data, reply: replyOf(input, old.reply) }, old.updated) };
    }
    if (!String(title ?? "").trim()) return { error: "a new task needs a title", status: 400 };
    return this.put(id, { state: "queued", title, summary, project, session, reply: { who, mine, since, away } });
  }
  // "Got a reply" and "Remind me later". "was" is what Undo puts back, good only while nothing else has changed the task.
  settle(id, how) {
    const old = this.get(id);
    if (!old) return null;
    const fresh = old.was?.v === old.version; // a second tap
    if (!old.reply) return fresh;
    if (how === "later" && fresh && old.due.back) return true;
    const data = bare(old);
    data.was = { reply: old.reply, state: old.state, wait: old.wait, updated: old.updated, v: old.version + 1 };
    let state = old.state, at = old.updated;
    if (how === "later") data.reply = { ...old.reply, later: nextMorning(Date.now(), this.cal()) };
    else {
      delete data.reply; at = Date.now();
      if (state === "queued" && old.wait === old.reply.who) data.wait = ""; // it can start now
      else if (state === "queued") { state = "done"; data.finished = at; }
    }
    this.save(id, state, data, at);
    return true;
  }
  unsettle(id) {
    const old = this.get(id);
    if (!old?.was || old.was.v !== old.version) return false;
    const data = bare(old), { reply, state, wait, updated } = data.was;
    delete data.was;
    if (state !== "done") delete data.finished;
    this.save(id, state, { ...data, reply, wait }, updated);
    return true;
  }
  // Every reply still to come, the longest first.
  awaited() { return this.list(0).filter((i) => i.reply && i.state !== "done" && i.state !== "review").sort((a, b) => a.reply.since - b.reply.since); }
  setMeta(k, v) { this.sql.exec("INSERT INTO meta (k, v) VALUES (?, ?) ON CONFLICT(k) DO UPDATE SET v = excluded.v", k, v); }
  daysOff() { return JSON.parse(this.meta("off", "[]")); }
  // Those a calendar gave are kept apart: each look at it replaces them, and only the person's own are cleared by hand.
  calendarOff() { return JSON.parse(this.meta("off_calendar", "[]")); }
  setCalendarOff(list) {
    const today = dayKey(Date.now(), zone(this.env));
    this.setMeta("off_calendar", JSON.stringify([...keepOff(this.calendarOff(), today).filter((r) => r.to < today), ...list.map(({ from, to }) => ({ from, to }))].slice(-40)));
  }
  offList() { const today = dayKey(Date.now(), zone(this.env)); return [...this.daysOff(), ...this.calendarOff().map((r) => ({ ...r, calendar: true }))].filter((r) => r.to >= today).sort((a, b) => a.from.localeCompare(b.from)); }
  addOff(from, to) {
    const today = dayKey(Date.now(), zone(this.env)), others = this.daysOff().filter((r) => r.from !== from || r.to !== to);
    this.setMeta("off", JSON.stringify(keepOff([...others, { from, to }], today).slice(-20)));
  }
  clearOff() { this.setMeta("off", "[]"); }
  // What working days are and when the reply reminder goes out. REPLIES_ALWAYS is for tests only: every day works, all day.
  cal() {
    const hour = Number(this.env.REPLIES_AT ?? 10), always = Boolean(this.env.REPLIES_ALWAYS);
    return { zone: zone(this.env), off: [...this.daysOff(), ...this.calendarOff()], hour: Number.isInteger(hour) && hour >= 0 && hour < 22 ? hour : 10, until: always ? 24 : 22, always, ...(always && { opens: 0 }) };
  }
  // When each reply is first reminded of: the morning after a working day without it, or later if it was put off, or the other one is away.
  replyTimes(cal) {
    return replying(this.list(0)).map((i) => {
      const home = !i.reply.mine && backFrom(i.reply.away, Date.now(), cal.zone);
      return [i, dueAt(i.reply.since, Math.max(i.reply.later ?? 0, home ? morningOf(home, cal) : 0), cal)];
    });
  }
  overdue(now, cal) { return this.replyTimes(cal).filter(([, at]) => at <= now).map(([i]) => i); }
  // The one popup for all overdue replies, for 15 minutes after the reminder.
  nudge() {
    const at = Number(this.meta("replies_at", 0)), now = Date.now();
    if (at <= now - 15 * 60_000) return null;
    const cal = this.cal(), due = this.overdue(now, cal);
    return due.length ? { key: "replies:" + dayKey(at, cal.zone), tag: "replies", ...nudgeWords(due), url: "/all#replies" } : null;
  }
  answer(id, version, choice, note, spoken = false, files = [], first = false) {
    const old = this.get(id);
    if (!old) return { error: 404 };
    if (old.version !== version || old.state !== "review") return { error: 409 };
    const data = bare(old);
    delete data.later;
    delete data.first;
    if (first) data.first = Date.now();
    const sent = files.map((f) => this.upload(f));
    if (sent.includes(null)) return { error: "missing" };
    data.asked = Date.now();
    data.answer = { choice, note, at: Date.now(), ...(spoken && note ? { spoken: true } : {}), ...(first ? { first: true } : {}), ...(sent.length ? { files: sent.map(({ gone: _g, ...f }) => f) } : {}) };
    for (const f of files) this.sql.exec("UPDATE uploads SET used = 1 WHERE id = ?", f);
    this.stats.answered(old, choice, data.answer.at);
    const item = this.save(id, "answered", data); this.ring("agent", "wait"); return { item };
  }
  // Answers nobody has taken yet, past the undo time. Asked every few seconds, so it parses only the answered ones.
  untaken() {
    return this.newest((r) => r.state === "answered").map((r) => ({ id: r.id, ...JSON.parse(r.data) }))
      .filter((i) => i.answer && Date.now() - i.answer.at >= UNDO_MS).sort((a, b) => Boolean(b.answer.first) - Boolean(a.answer.first)).slice(0, 20)
      .map((i) => ({ id: i.id, session: i.session, age: Date.now() - i.answer.at, ...(i.answer.first && { first: true }) }));
  }
  // One taker per answer. The same taker may ask again (a lost reply, a restart) and gets the same answer.
  claim(id, by) {
    const old = this.get(id);
    // The typed yes on a mail is taken once, like an answer, so that it is sent once.
    if (old?.send && old.frozen && old.state === "building") return old.claimed && old.claimed !== by ? null : old.claimed ? old : this.save(id, "building", { ...bare(old), claimed: by, yesOpen: false });
    // So is any other typed yes. A change by a session drops "yesOpen" and "yesBy": from then on there is nothing to take.
    if (old?.typed && !old.send && (old.yesOpen || old.yesBy === by) && ["building", "queued"].includes(old.state)) return old.yesBy === by ? old : this.save(id, "building", { ...bare(old), yesBy: by, yesOpen: false });
    if (!old?.answer) return null;
    if (old.state === "building" && old.claimed === by) return old;
    if (old.state !== "answered" || Date.now() - old.answer.at < UNDO_MS) return null;
    return this.save(id, "building", { ...bare(old), claimed: by });
  }
  undo(id) {
    const old = this.get(id);
    if (old?.state !== "answered") return false;
    const data = bare(old);
    delete data.first;
    this.stats.unanswered(old.answer.at);
    this.save(id, "review", { ...data, answer: null }); this.ring("wait");
    return true;
  }
  // The copy to send goes to one session only, so that nothing is sent twice. Asking again is fine. Gives the copy, or who has it.
  takeSend(id, by) {
    const i = this.get(id);
    if (i.taker && i.taker !== by) return { taker: i.taker };
    if (!i.taker) this.save(id, i.state, { ...bare(i), taker: by, yesOpen: false }, i.updated);
    return { copy: i.frozen };
  }
  dropMailFiles(id, keep = []) {
    const kept = new Set(keep.map((f) => f.sha));
    for (const { name } of this.sql.exec("SELECT name FROM files WHERE item = ?", mailBox(id)).toArray()) {
      if (kept.has(name)) continue;
      for (const t of ["files", "parts"]) this.sql.exec(`DELETE FROM ${t} WHERE item = ? AND name = ?`, mailBox(id), name);
    }
  }
  remove(id) {
    this.dropMailFiles(id);
    this.sql.exec("DELETE FROM files WHERE item = ?", id);
    this.sql.exec("DELETE FROM parts WHERE item = ?", id);
    this.sql.exec("DELETE FROM items WHERE id = ?", id);
    this.sql.exec("DELETE FROM reminded WHERE item = ?", id);
    this.stored(id);
    this.ring("page");
  }
  // A file's row holds its first part; the rest are in "parts".
  putFile(item, name, type, body) {
    if (!this.get(item)) return false;
    this.store(item, name, type, body);
    this.stored(item);
    this.ring("page");
    return true;
  }
  store(item, name, type, body) {
    this.ctx.storage.transactionSync(() => {
      this.sql.exec("DELETE FROM parts WHERE item = ? AND name = ?", item, name);
      this.sql.exec("INSERT OR REPLACE INTO files (item, name, type, body) VALUES (?, ?, ?, ?)", item, name, type, body.slice(0, PART));
      for (let n = 1; n * PART < body.byteLength; n++) this.sql.exec("INSERT INTO parts (item, name, n, body) VALUES (?, ?, ?, ?)", item, name, n, body.slice(n * PART, (n + 1) * PART));
    });
  }
  fileInfo(item, name) {
    return this.sql.exec(`SELECT type, length(body) + coalesce((SELECT sum(length(body)) FROM parts WHERE item = files.item AND name = files.name), 0) AS size
      FROM files WHERE item = ? AND name = ?`, item, name).toArray()[0] ?? null;
  }
  filePart(item, name, n) {
    const q = n ? this.sql.exec("SELECT body FROM parts WHERE item = ? AND name = ? AND n = ?", item, name, n) : this.sql.exec("SELECT body FROM files WHERE item = ? AND name = ?", item, name);
    return q.toArray()[0]?.body ?? null;
  }
  // x-seen is a header, which holds plain letters only, so the busy text is encoded.
  watch(kind) {
    const unread = this.sql.exec("SELECT id FROM messages WHERE id > coalesce((SELECT message FROM seen WHERE one = 1), 0) AND who = 'agent' ORDER BY id DESC LIMIT 1").toArray()[0]?.id ?? 0;
    return `${this.meta("rev", 0)}:${this.awake() ? 1 : 0}:${kind === "chat" ? `${unread}:${encodeURIComponent(this.busyNow().toWellFormed())}` : ""}`;
  }
  marksLook(seen = "") {
    const now = this.watch("marks");
    if (seen === now) return { same: true, seen: now };
    const open = this.list(0), machines = this.machines();
    return { seen: this.watch("marks"), open, done: this.finished(), machines };
  }
  chatLook(seen = "") {
    const now = this.watch("chat");
    if (seen === now) return { same: true, seen: now };
    const open = this.list(0), machines = this.machines(), chat = this.chat(true);
    return { seen: this.watch("chat"), chat, open, done: this.finished(), machines };
  }
  // What was just pressed shows at once, before the laptop has said so.
  pressedOn(machines) {
    const orders = this.orders(), ofBox = (m, name) => { const o = orders.find((x) => x.machine === m.id && x.name === name && x.words); return o && { you: o.words, said: "", at: o.at }; };
    const pressed = (m, c0) => {
      const o = orders.find((x) => x.machine === m.id && x.name === c0.name && !x.words), said = ofBox(m, c0.name), c = said ? { ...c0, talk: said } : c0;
      if (!o) return c;
      if (o.act === "undo") return { ...c, talk: said ?? null, can: c.can.filter((a) => a !== "undo") };
      // "was" lets the card on Home stay and say that the press is on its way.
      if (o.act !== "pause" && o.act !== "resume") return { ...c, running: o.at, problem: "", late: 0, why: "", was: { running: c.running, problem: c.problem, late: c.late, why: c.why } };
      const [from, to] = o.act === "pause" ? ["pause", "resume"] : ["resume", "pause"];
      return { ...c, paused: o.act === "pause", running: 0, problem: "", late: 0, can: c.can?.map((a) => (a === from ? to : a)) };
    };
    return machines.map((m) => ({ ...m, checks: (m.checks ?? []).map((c) => pressed(m, c)), ...(m.add && { add: { talk: ofBox(m, "") ?? m.add.talk } }) }));
  }
  checksData() {
    const machines = this.pressedOn(this.machines()), tasks = new Set();
    for (const id of new Set(machines.flatMap((m) => m.checks).map((c) => c.task).filter(Boolean))) if (this.get(id)) tasks.add(id);
    return { machines, tasks: [...tasks] };
  }
  moveInfo() {
    const count = (table) => this.sql.exec(`SELECT count(*) AS n FROM ${table}`).one().n;
    return { items: count("items"), messages: count("messages"), files: count("files") + count("parts") + count("uploads"), bytes: this.sql.exec("SELECT coalesce(sum(length(body)), 0) AS n FROM files").one().n + this.sql.exec("SELECT coalesce(sum(length(body)), 0) AS n FROM parts").one().n, rev: Number(this.meta("rev", 0)) };
  }
  // Some rows of one table, and where to go on. Read one by one: all files together do not fit in memory.
  moveOut(table, after = 0) {
    const cols = MOVE_TABLES[table], rows = [];
    if (!cols) return { rows, next: null };
    const b64 = (v) => { const a = new Uint8Array(v); let s = ""; for (let n = 0; n < a.length; n += 0x8000) s += String.fromCharCode(...a.subarray(n, n + 0x8000)); return btoa(s); };
    let last = Number(after) || 0, size = 0;
    for (const row of this.sql.exec(`SELECT rowid AS at_, ${cols.join(", ")} FROM ${table} WHERE rowid > ? ORDER BY rowid LIMIT 1001`, last)) {
      if (rows.length === 1000 || size > 4_000_000) return { rows, next: last };
      rows.push(Object.fromEntries(cols.map((k) => [k, row[k] instanceof ArrayBuffer ? { $b64: b64(row[k]) } : row[k]])));
      for (const k of cols) size += row[k]?.byteLength ?? String(row[k] ?? "").length;
      last = row.at_;
    }
    return { rows, next: null };
  }
  // What is kept in memory, and the copy of it, are old after rows were put in from outside.
  forget() { this.kept = null; this.stats.forget(); this.sql.exec("UPDATE meta SET v = '0' WHERE k = 'copy'"); }
  moveStart(wipe) {
    const info = this.moveInfo();
    if ((info.items || info.messages) && !wipe) return { error: "not empty", ...info };
    this.ctx.storage.transactionSync(() => Object.keys(MOVE_TABLES).forEach((t) => this.sql.exec(`DELETE FROM ${t}`)));
    this.sql.exec("INSERT INTO meta (k, v) VALUES ('move', ?) ON CONFLICT(k) DO UPDATE SET v = excluded.v", Date.now() + HOUR);
    this.forget();
    return { ok: true };
  }
  moveIn(table, rows) {
    const cols = MOVE_TABLES[table];
    if (!cols || Number(this.meta("move", 0)) < Date.now() || !Array.isArray(rows)) return false;
    const plain = (v) => (v?.$b64 === undefined ? v ?? null : Uint8Array.from(atob(v.$b64), (c) => c.charCodeAt(0)).buffer);
    this.ctx.storage.transactionSync(() => rows.forEach((row) => this.sql.exec(`INSERT OR REPLACE INTO ${table} (${cols.join(", ")}) VALUES (${cols.map(() => "?").join(", ")})`, ...cols.map((k) => plain(row[k])))));
    this.forget();
    return true;
  }
  async moveEnd(subs) {
    if (Number(this.meta("move", 0)) < Date.now()) return false;
    this.sql.exec("DELETE FROM meta WHERE k = 'move'");
    if (!subs) this.sql.exec("DELETE FROM subs; DELETE FROM pushlog");
    this.forget();
    this.ring("page");
    await this.plan();
    return true;
  }
  async fetch(request) {
    if (request.headers.get("x-board-bell") !== "1" || request.headers.get("upgrade")?.toLowerCase() !== "websocket") return new Response("Not found", { status: 404 });
    const tag = request.headers.get("x-board-bell-tag");
    if (!/^(page|agent|wait)$/.test(tag ?? "")) return new Response("Blocked", { status: 403 });
    const pair = new WebSocketPair(), server = pair[1], attachment = { machine: request.headers.get("x-board-machine") || "", at: Date.now() };
    const sockets = this.ctx.getWebSockets();
    if (sockets.length >= 50) {
      const old = sockets.sort((a, b) => (a.deserializeAttachment?.()?.at ?? 0) - (b.deserializeAttachment?.()?.at ?? 0))[0];
      old?.close(1001, "too many");
    }
    server.serializeAttachment(attachment); this.ctx.acceptWebSocket(server, [tag]);
    if (tag === "agent") { this.aliveAt(attachment.machine, this.busyNow()); this.ring("page"); }
    return new Response(null, { status: 101, webSocket: pair[0] });
  }
  webSocketMessage() {} // "ping" is answered without waking the board, and nothing else is listened to
  webSocketClose(socket) { try { socket.close(); } catch {} if (socket.deserializeAttachment()?.machine) this.ring("page"); }
  webSocketError(socket) { this.webSocketClose(socket); }
}

const enc = new TextEncoder();
const sha = (s) => crypto.subtle.digest("SHA-256", enc.encode(s));
async function same(a, b) {
  if (!a || !b) return false;
  return crypto.subtle.timingSafeEqual(await sha(a), await sha(b));
}
async function cookieValue(env) {
  const key = await crypto.subtle.importKey("raw", enc.encode(env.VIEW_KEY), { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  const sig = await crypto.subtle.sign("HMAC", key, enc.encode("tasks-board-session-v1"));
  return [...new Uint8Array(sig)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

const SECURE = {
  "content-security-policy": "default-src 'none'; script-src 'self'; connect-src 'self'; worker-src 'self'; manifest-src 'self'; style-src 'unsafe-inline'; img-src 'self' blob: data:; media-src 'self' blob:; form-action 'self'; base-uri 'none'; frame-ancestors 'none'",
  "referrer-policy": "same-origin", "x-content-type-options": "nosniff", "x-robots-tag": "noindex, nofollow", "cache-control": "no-store, no-transform",
};
const html = (body, status = 200, extra = {}) => new Response(body, { status, headers: { "content-type": "text/html; charset=utf-8", ...SECURE, ...extra } });
const json = (body, status = 200) => Response.json(body, { status, headers: SECURE });
const go = (to, extra = {}) => new Response(null, { status: 303, headers: { location: to, ...SECURE, ...extra } });
// Where a review stands in its round, "2 of 3": small whole numbers or nothing.
const placeOf = (params) => {
  const [at, of] = ["at", "of"].map((k) => (/^[1-9]\d{0,2}$/.test(params.get(k) ?? "") ? Number(params.get(k)) : 0));
  return at && at <= of ? { at, of } : null;
};
const query = (more) => { const q = String(new URLSearchParams(more)); return q && "?" + q; };
const safeNext = (p) => (/^\/(all|chat|find|learned|numbers|version|start|t\/[a-z0-9-]+)?$/.test(p ?? "") ? p : "/");

// iPhones play a video only if the server answers byte ranges.
async function sendFile(request, board, item, name, more = {}) {
  const info = await board.fileInfo(item, name);
  if (!info) return html("Not found", 404);
  const headers = { ...SECURE, "content-type": info.type, "accept-ranges": "bytes", "cache-control": "private, max-age=300, no-transform", ...more };
  const range = /^bytes=(\d*)-(\d*)$/.exec(request.headers.get("range") ?? "");
  const partial = !!range && !!(range[1] || range[2]);
  let from = 0, to = info.size - 1;
  if (partial) {
    from = range[1] ? Number(range[1]) : Math.max(0, info.size - Number(range[2]));
    if (range[1] && range[2]) to = Math.min(to, Number(range[2]));
    if (from > to) return new Response(null, { status: 416, headers: { ...headers, "content-range": `bytes */${info.size}` } });
  }
  let at = from;
  const body = new ReadableStream({ async pull(c) {
    if (at > to) return c.close();
    const n = Math.floor(at / PART), end = Math.min(to + 1, (n + 1) * PART);
    const part = await board.filePart(item, name, n);
    if (!part) return c.error(new Error("file changed"));
    c.enqueue(new Uint8Array(part, at - n * PART, end - at));
    at = end;
  } });
  if (partial) headers["content-range"] = `bytes ${from}-${to}/${info.size}`;
  return new Response(body.pipeThrough(new FixedLengthStream(to - from + 1)), { status: partial ? 206 : 200, headers });
}

// Reads a file part by part and saves each one at once: a small server has no room for a few big files in memory.
async function takeUpload(request, board, id, q) {
  if (await board.upload(id)) { await request.body?.cancel(); return json({ ok: true }); }
  const body = "up:" + crypto.randomUUID(), text = new TextDecoder("utf-8", { fatal: true });
  let part = new Uint8Array(PART), full = 0, n = 0, size = 0, kind;
  const no = async (error, status) => { if (n) await board.dropBody(body); return json({ error }, status); };
  const save = async () => {
    const bytes = part.subarray(0, full);
    kind ??= sniff(bytes);
    if (kind?.[0] === "text/plain") { if (bytes.includes(0)) kind = null; else try { text.decode(bytes, { stream: true }); } catch { kind = null; } }
    if (!kind) return false;
    await board.putPart(body, n++, bytes.slice().buffer);
    full = 0;
    return true;
  };
  const wrong = "that kind of file can't be sent";
  try {
    for await (const chunk of request.body ?? []) {
      size += chunk.byteLength;
      if (size > MAX_FILE) return await no("file over 25 MB", 413);
      for (let at = 0; at < chunk.byteLength; ) {
        const some = chunk.subarray(at, at + PART - full);
        part.set(some, full); full += some.byteLength; at += some.byteLength;
        if (full === PART && !(await save())) return await no(wrong, 415);
      }
    }
  } catch (e) { await no("", 400); throw e; } // the line was cut
  if (!size) return json({ error: "empty file" }, 400);
  if (full && !(await save())) return await no(wrong, 415);
  if (kind[0] === "text/plain") try { text.decode(); } catch { return await no(wrong, 415); }
  const said = request.headers.get("content-length");
  if (said && Number(said) !== size) return await no("only part of the file arrived", 400);
  const side = (k) => Math.min(100_000, Math.max(0, Math.round(Number(q.get(k)) || 0)));
  await board.putUpload(id, body, { name: cleanName(q.get("name") ?? "", kind), type: kind[0], size, w: side("w"), h: side("h") });
  return json({ ok: true });
}

// A file sent with a message. It is never cached, and only pictures and videos open in the page.
async function sendUpload(request, board, id) {
  const u = FID.test(id ?? "") ? await board.upload(id) : null;
  if (!u || u.gone) return html("Not found", 404);
  const shown = /^(image|video)\//.test(u.type);
  return sendFile(request, board, await board.bodyOf(id), "file", { "cache-control": SECURE["cache-control"], "content-disposition": `${shown ? "inline" : "attachment"}; filename="${u.name}"`,
    ...(u.type === "text/plain" ? { "content-type": "text/plain; charset=utf-8" } : {}) });
}

// A file of a mail that waits, by what is in it. Only pictures and PDFs open in the browser; everything else is saved.
async function sendMailFile(request, board, id, sha) {
  const i = await board.get(id), f = i && everyFile(i).find((x) => x.sha === sha);
  if (!f) return html("Not found", 404);
  const shown = /^image\/|^application\/pdf$/.test(f.type), name = f.name.replace(/[^ A-Za-z0-9._()-]/g, "-");
  return sendFile(request, board, mailBox(id), sha, { "content-disposition": `${shown ? "inline" : "attachment"}; filename="${name}"; filename*=UTF-8''${encodeURIComponent(f.name.toWellFormed())}`, ...(!shown && { "content-type": "application/octet-stream" }) });
}
async function takeMailFile(request, board, id, sha) {
  if (!SHA.test(sha ?? "")) return json({ error: "the name of a mail's file is its sha256" }, 400);
  if (Number(request.headers.get("content-length") ?? 0) > MAX_FILE) return json({ error: "file over 25 MB" }, 413);
  const body = await request.arrayBuffer();
  if (body.byteLength > MAX_FILE) return json({ error: "file over 25 MB" }, 413);
  const sum = [...new Uint8Array(await crypto.subtle.digest("SHA-256", body))].map((b) => b.toString(16).padStart(2, "0")).join("");
  if (!body.byteLength || sum !== sha) return json({ error: "the file is not the one that was named" }, 400);
  const [type] = sniff(new Uint8Array(body, 0, Math.min(16, body.byteLength))) ?? ["application/octet-stream"];
  await board.putMailFile(id, sha, type === "text/plain" ? "application/octet-stream" : type, body);
  return json({ ok: true });
}

async function signIn(env, key, next) {
  if (!(await same(key, env.VIEW_KEY))) return html(loginPage(next, true), 401);
  return welcome(env, next);
}
async function welcome(env, next) {
  return go(safeNext(next), { "set-cookie": `board=${await cookieValue(env)}; Path=/; Max-Age=${YEAR}; HttpOnly; Secure; SameSite=Lax` });
}

// A review on its way to the screen: what it is shown with is stored first (showReview).
async function shownNow(board, i) {
  const review = i && reviewOf(i);
  if (!review?.ticket || i.edits?.note !== undefined) return i;
  await board.showReview(i.id);
  return board.get(i.id);
}

// What a mail's page needs besides the item: where this board is, and the mark of the very message that is drawn.
const onScreen = async (i, url) => (i?.send ? { origin: url.origin, hash: await markOf(copyOf(i.send, i.edits)) } : null);

// Until the undo time is over, a session still sees the question as open.
const held = (i) => (i.state === "answered" && Date.now() - i.answer.at < UNDO_MS ? { ...i, state: "review", answer: null, first: undefined } : i);

// The first page, at "/" on a new board and at "/start" when it was asked for again.
async function startView(env, board, vapid, machines) {
  const seen = await board.startShown();
  return html(startPage({ ...seen, wait: Number(env.FOUND_MS) || 60_000, zone: env.TIMEZONE || "UTC" }, { vapid, machines }));
}

// The first open question, else the home page. "error" is why a press on one of its cards was not taken.
async function home(env, board, url, vapid, error = "", request = null) {
  const sentId = ID.test(url.searchParams.get("sent") ?? "") ? url.searchParams.get("sent") : "";
  const gone = url.searchParams.get("gone");
  const [seen, sent, all, machines, done, checks, learned, away, begin, totals, auto] = await board.many([["watch", "marks"], ["get", sentId], ["list"], ["machines"], ["finished"], ["checksData"], ["learnedView"], ["away"], ["startState"], ["statsCard"], ["autoCard"]]), open = waitingIn(all);
  if (begin === "new") return startView(env, board, vapid, machines);
  const put = ID.test(url.searchParams.get("later") ?? "") ? all.find((i) => i.id === url.searchParams.get("later") && i.back) : null;
  const after = open.findIndex((i) => i.id === url.searchParams.get("after"));
  const at = after < 0 ? Number(url.searchParams.get("at")) || 0 : after + 1; // "at" is where the answered one stood
  const item = await shownNow(board, open[at % open.length]), midnight = dayAt(0, 0, env);
  const news = { machines: checks.machines, learned, away, zone: env.TIMEZONE || "UTC" };
  if (item) return html(itemPage(item, { home: true, mail: await onScreen(item, url), open, all, machines, midnight, sent: sent ?? put, vapid, evening: wall(Date.now(), env).hour < 20, arrived: url.searchParams.has("arrived") }), error ? 409 : 200);
  const out = homePage(all, { sent: sent ?? put, vapid, machines, midnight, done, news, error, gone: learned.dropped.some((r) => r.id === gone) ? gone : "", totals, auto }).replace('data-empty="1"', `data-empty="1" data-seen="${seen}"`);
  // The day before the first send starts when the notice is really on a page a person asked for: not one a browser loads ahead of time.
  // The same for the day before a first version goes in by itself.
  const asked = request?.method === "GET" && !/prefetch|prerender/.test(`${request.headers.get("sec-purpose")} ${request.headers.get("purpose")}`);
  if (totals && !totals.seen && out.includes('id="totals"') && asked) await board.statsShown();
  if (auto && !auto.seen && out.includes('id="auto"') && asked) await board.autoShown();
  return html(out, error ? 409 : 200);
}
async function api(request, env, ctx, board, parts) {
  const bearer = (request.headers.get("authorization") ?? "").replace(/^Bearer /, "");
  if (!(await same(bearer, env.PUBLISH_KEY))) return json({ error: "bad key" }, 401);
  const [, , id, sub, name] = parts;
  const query = new URL(request.url).searchParams;
  if (parts[1] === "messages" && request.method === "GET") {
    // Presses on the Checks page come in the same answer as the messages, so they cost no request of their own.
    const machine = MACHINE.exec(query.get("machine") ?? "")?.[0];
    const [got, orders, , start] = await board.many([["inbox", Number(query.get("after")) || 0, machine, query.get("learn") === "1", query.get("update") === "1", query.get("first") === "1"], ["takeOrders", query.get("checks") === "1" ? machine : ""], ["heard", machine, query.get("yes") === "1"], ...(query.get("start") === "1" ? [["startNews"]] : [])]);
    const more = { ...(orders.length && { orders }), ...(start && { start }) };
    return json(Object.keys(more).length ? { ...(Array.isArray(got) ? { messages: got, taps: [] } : got), ...more } : got);
  }
  if (parts[1] === "version" && parts.length === 2) {
    // "?auto=1": the assistant also asks whether a version may go in by itself, and what time the board has.
    if (request.method === "GET") return json(query.has("auto") ? await board.versionAsk() : await board.versionGet());
    if (request.method !== "PUT") return json({ error: "method" }, 405);
    const text = await request.text();
    if (text.length > 20_000) return json({ error: "too long" }, 413);
    let input;
    try { input = JSON.parse(text); } catch {}
    if (!input || typeof input !== "object") return json({ error: "bad json" }, 400);
    await board.putVersion(input);
    return json({ ok: true });
  }
  if (parts[1] === "learned") {
    if (request.method !== "PUT") return json({ error: "method" }, 405);
    const text = await request.text();
    if (text.length > 400_000) return json({ error: "too long" }, 413);
    let input;
    try { input = JSON.parse(text); } catch { return json({ error: "bad json" }, 400); }
    await board.putLearned(input);
    return json({ ok: true });
  }
  if (parts[1] === "found" && request.method === "POST") {
    const text = await request.text();
    if (text.length > 40_000) return json({ error: "too long" }, 413);
    let input;
    try { input = JSON.parse(text); } catch {}
    return input && typeof input === "object" ? json({ ok: true, wanted: await board.putFound(input) }) : json({ error: "bad json" }, 400);
  }
  if (parts[1] === "start-job" && request.method === "POST") {
    const { by, done } = await request.json().catch(() => ({}));
    if (done === true) { await board.endStart(); return json({ ok: true }); }
    const job = by ? await board.takeStart(String(by).slice(0, 80)) : null;
    return job ? json(job) : json({ error: "taken, or nothing to do" }, 409);
  }
  if (parts[1] === "reads" && env.COUNT_READS) return json(await board.readsNow());
  if (parts[1] === "stats-test" && env.STATS_TEST && request.method === "POST") return json(await board.statsTest(await request.json()));
  if (parts[1] === "answers" && request.method === "GET") return json(await board.untaken());
  if (parts[1] === "uploads" && parts.length === 3 && request.method === "GET") return sendUpload(request, board, parts[2]);
  if (parts[1] === "sessions" && request.method === "POST") {
    const input = await request.json().catch(() => ({}));
    if (!MACHINE.test(input.machine?.id ?? "")) return json({ error: "machine id needed" }, 400);
    await board.putMachine(input);
    return json({ ok: true });
  }
  if (parts[1] === "claim" && request.method === "POST") {
    const { id: want, by } = await request.json().catch(() => ({}));
    const item = ID.test(want ?? "") && by ? await board.claim(want, String(by).slice(0, 80)) : null;
    return item ? json(item) : json({ error: "taken, or not answered" }, 409);
  }
  if (parts[1] === "push" && request.method === "GET") return json(await board.pushStatus());
  if ((parts[1] === "messages" || parts[1] === "agent") && request.method === "POST") {
    const input = await request.json().catch(() => ({}));
    if (parts[1] === "agent") { await board.setBusy(String(input.busy ?? "").slice(0, 120), MACHINE.exec(input.machine ?? "")?.[0]); return json({ ok: true }); }
    const text = String(input.text ?? "").trim().slice(0, 20000);
    if (!text) return json({ error: "empty" }, 400);
    const ahead = (Array.isArray(input.ahead) ? input.ahead : []).map(Number).filter(Number.isInteger).slice(0, 100);
    await board.say("agent", text, String(Number(input.upto) || 0), { learned: input.learned, ahead });
    ctx.waitUntil(notify(env, board, new URL(request.url).origin));
    return json({ ok: true });
  }
  if (parts[1] === "off") {
    if (request.method === "GET") return json(await board.offList());
    if (request.method === "DELETE") await board.clearOff();
    else if (request.method === "PUT") {
      const input = (await request.json().catch(() => null)) ?? {}, list = input.calendar;
      if (!(list === undefined ? goodRange(input) : Array.isArray(list) && list.length <= 40 && list.every(goodRange))) return json({ error: "from and to are dates like 2030-01-31, to not before from, 366 days at most" }, 400);
      if (list) await board.setCalendarOff(list); else await board.addOff(input.from, input.to);
    } else return json({ error: "method" }, 405);
    ctx.waitUntil(board.plan());
    return json(await board.offList());
  }
  if (parts[1] === "replies") {
    if (!id) return request.method === "GET" ? json((await board.awaited()).map(({ id, title, project, session, reply }) => ({ id, title, project, session, who: reply.who, mine: reply.mine, since: reply.since, later: reply.later ?? 0, away: reply.away ?? null }))) : json({ error: "method" }, 405);
    if (!ID.test(id) || sub) return json({ error: "id must be lowercase letters, digits and dashes" }, 400);
    if (request.method === "DELETE") {
      if ((await board.settle(id, "got")) === null) return json({ error: "no such item" }, 404);
    } else if (request.method === "PUT") {
      const text = await request.text();
      if (text.length > 400_000) return json({ error: "too long" }, 413);
      let input;
      try { input = JSON.parse(text); } catch { return json({ error: "bad json" }, 400); }
      if (!goodReply(input)) return json({ error: "who (1 to 40 characters) and mine (true or false) are needed" }, 400);
      const res = await board.setReply(id, input);
      if (res.error) return json({ error: res.error }, res.status);
    } else return json({ error: "method" }, 405);
    ctx.waitUntil(board.plan());
    return json({ ok: true });
  }
  if (parts[1] !== "items") return json({ error: "not found" }, 404);
  if (!id) return request.method === "GET" ? json((await board.list()).map(held)) : json({ error: "method" }, 405);
  if (!ID.test(id)) return json({ error: "id must be lowercase letters, digits and dashes" }, 400);
  if (sub === "files" && request.method === "PUT") {
    const type = TYPES[(name ?? "").split(".").pop().toLowerCase()];
    if (!FILE.test(name ?? "") || !type) return json({ error: "png, jpg, webp, gif, mp4, mov or webm only" }, 400);
    if (Number(request.headers.get("content-length") ?? 0) > MAX_FILE) return json({ error: "file over 25 MB" }, 413);
    const body = await request.arrayBuffer();
    if (body.byteLength > MAX_FILE) return json({ error: "file over 25 MB" }, 413);
    return (await board.putFile(id, name, type, body)) ? json({ ok: true }) : json({ error: "no such item" }, 404);
  }
  if (sub === "mail" && request.method === "PUT") return takeMailFile(request, board, id, name);
  if (sub === "mail" && request.method === "GET" && SHA.test(name ?? "")) return sendMailFile(request, board, id, name);
  if (sub === "review" && !name && request.method === "GET") {
    const item = await board.get(id), out = item && !item.send && (await board.reviewOut(id));
    return out ? json(out) : json({ error: "no such review" }, 404);
  }
  if (sub === "send" && !name && request.method === "GET") {
    const item = await board.get(id);
    if (!item?.send) return json({ error: "no mail or message here" }, 404);
    if (!item.frozen || !["building", "queued"].includes(item.state)) return json({ error: item.state === "done" ? "closed: nothing is left to send" : "no typed yes yet for what is on the board" }, 409);
    const by = String(query.get("by") ?? "").trim().slice(0, 80);
    if (!by) return json({ error: "say who takes it" }, 400);
    const { copy, taker } = await board.takeSend(id, by);
    return copy ? json(copy) : json({ error: `${taker} has it and sends it. Send nothing.` }, 409);
  }
  if (sub) return json({ error: "not found" }, 404);
  if (request.method === "GET") {
    const item = await board.get(id);
    return item ? json(held(item)) : json({ error: "no such item" }, 404);
  }
  if (request.method === "DELETE") { await board.remove(id); ctx.waitUntil(board.plan()); return json({ ok: true }); }
  if (request.method !== "PUT") return json({ error: "method" }, 405);
  const text = await request.text();
  if (text.length > 400_000) return json({ error: "too long" }, 413);
  let input;
  try { input = JSON.parse(text); } catch { return json({ error: "bad json" }, 400); }
  if (input.state && (!STATES.includes(input.state) || input.state === "answered")) return json({ error: "bad state" }, 400);
  if (input.options && !Array.isArray(input.options)) return json({ error: "options must be a list" }, 400);
  if (input.reply !== undefined && input.reply !== null && !goodReply(input.reply)) return json({ error: "reply needs who (1 to 40 characters) and mine (true or false), or null" }, 400);
  delete input.removed;
  if (input.send !== undefined) {
    if (input.state !== "review" || !String(input.yes ?? "").trim()) return json({ error: "a mail or message is asked with state review and the words for the typed yes" }, 400);
    const read = readSend(input.send), got = read.error ? read : await board.mailFiles(id, read.message);
    if (got.error) return json({ error: got.error }, 400);
    input.send = got.message;
    input.removed = read.removed;
  }
  const { item, asked, replied } = await board.put(id, input);
  const loud = asked && input.silent !== true;
  if (loud) ctx.waitUntil(notify(env, board, new URL(request.url).origin));
  if (loud || replied) ctx.waitUntil(board.plan());
  return json({ ...item, ...(reviewOf(item)?.long && { long: true }) }); // "review ask" warns
}

async function move(request, env, board, parts) {
  const bearer = (request.headers.get("authorization") ?? "").replace(/^Bearer /, "");
  if (!(await same(bearer, env.VIEW_KEY))) return json({ error: "bad key" }, 401);
  if (parts[1] === "info" && request.method === "GET") return json(await board.moveInfo());
  if (parts[1] === "out" && request.method === "GET") return json(await board.moveOut(new URL(request.url).searchParams.get("table"), new URL(request.url).searchParams.get("after")));
  const input = await request.json().catch(() => ({}));
  if (parts[1] === "start" && request.method === "POST") { const out = await board.moveStart(input.wipe === true); return json(out, out.error ? 409 : 200); }
  if (parts[1] === "in" && request.method === "POST") return (await board.moveIn(input.table, input.rows)) ? json({ ok: true }) : json({ error: "not moving" }, 409);
  if (parts[1] === "end" && request.method === "POST") {
    return (await board.moveEnd(input.subs === true)) ? json({ ok: true }) : json({ error: "not moving" }, 409);
  }
  return json({ error: "not found" }, 404);
}

// When Cloudflare's daily limit resets (00:00 UTC), on the person's own clock.
const nextReset = () => new Date().setUTCHours(24, 0, 0, 0);
const resetAt = (env) => new Date(nextReset()).toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit", timeZone: env.TIMEZONE || "UTC" });
const LIMIT = /free tier|exceeded allowed/i; // Cloudflare's daily limits, shared by every Worker on the account

export default {
  async fetch(request, env, ctx) {
    const note = request.method === "POST" ? request.clone().formData().then((f) => String(f.get("note") ?? ""), () => "") : "";
    try {
      const out = await handle(request, env, ctx);
      if (!out.headers.get("content-type")?.startsWith("text/html") || !out.headers.get("x-robots-tag")) return out;
      return new Response((await out.text()).replace('data-look="20"', `data-look="${Math.max(2, Number(env.LOOK) || 20)}"`), { status: out.status, headers: out.headers });
    } catch (e) {
      if (!LIMIT.test(String(e?.message))) throw e;
      if (new URL(request.url).pathname.startsWith("/api")) {
        await scheduler.wait(8000); // slows the waiting sessions down, so they do not use up the daily requests too
        return json({ error: `A daily Cloudflare limit is used up. The board is back at ${resetAt(env)} (${env.TIMEZONE || "UTC"}). Nothing was saved.` }, 503);
      }
      return html(downPage(request.method === "POST", (await note).slice(0, 5000), resetAt(env)), 503, { "x-back": String(nextReset()) });
    }
  },
};

async function handle(request, env, ctx) {
    const url = new URL(request.url);
    const parts = url.pathname.slice(1).split("/");
    const board = env.BOARD.get(env.BOARD.idFromName("main"));
    if (parts[0] === "move") return move(request, env, board, parts);
    if (env.MOVED_TO && /^https:\/\//.test(env.MOVED_TO)) {
      if (parts[0] === "api") return json({ error: `This board moved to ${env.MOVED_TO}` }, 410);
      return new Response(null, { status: 302, headers: { location: env.MOVED_TO.replace(/\/$/, "") + url.pathname + url.search, ...SECURE } });
    }
    if (parts[0] === "api" && parts[1] === "bell") {
      const bearer = (request.headers.get("authorization") ?? "").replace(/^Bearer /, ""), kind = url.searchParams.get("for"), machine = url.searchParams.get("machine") ?? "";
      if (!(await same(bearer, env.PUBLISH_KEY)) || !["agent", "wait"].includes(kind) || (kind === "agent" && !MACHINE.test(machine))) return json({ error: "bad key" }, 401);
      const h = new Headers(request.headers); h.set("x-board-bell", "1"); h.set("x-board-bell-tag", kind); h.set("x-board-machine", machine);
      return board.fetch(new Request(request, { headers: h }));
    }
    if (parts[0] === "api") return api(request, env, ctx, board, parts);
    if (parts[0] === "login") {
      if (request.method === "POST") {
        const form = await request.formData();
        return signIn(env, String(form.get("key") ?? "").trim(), String(form.get("next") ?? "/"));
      }
      return parts[1] ? signIn(env, parts[1], url.searchParams.get("next")) : html(loginPage("/"));
    }
    const cookie = /(?:^|;\s*)board=([^;]+)/.exec(request.headers.get("cookie") ?? "")?.[1];
    const signedIn = await same(cookie, await cookieValue(env));
    if (parts[0] === "start" && parts[1]) return signedIn || !(await board.useTicket(parts[1])) ? go("/") : welcome(env, "/");
    if (!signedIn) return html(loginPage(safeNext(url.pathname)), 401);
    if (!["GET", "HEAD"].includes(request.method) && request.headers.get("origin") !== url.origin) return html("Blocked", 403);
    if (parts[0] === "bell") {
      if (request.headers.get("origin") !== url.origin) return html("Blocked", 403);
      const h = new Headers(request.headers); h.set("x-board-bell", "1"); h.set("x-board-bell-tag", "page"); h.delete("x-board-machine");
      return board.fetch(new Request(request, { headers: h }));
    }

    const vapid = publicKey(env);
    if (url.pathname === "/manifest.webmanifest") {
      const ua = request.headers.get("user-agent") ?? "";
      const iphone = /iPhone|iPad|Macintosh/.test(ua) && !/Chrome|Firefox/.test(ua); // an iPad calls itself a Mac
      return Response.json({
        id: "/", name: "Tasks", short_name: "Tasks", scope: "/", display: "standalone", background_color: "#fbfcfb", theme_color: "#fbfcfb",
        start_url: iphone ? `/start/${await board.ticket()}` : "/",
        description: "Questions from your Claude sessions, and a chat to start new work.",
        icons: ["any", "maskable"].flatMap((purpose) => [192, 512].map((n) => ({ src: `/icon-${n}.png`, sizes: `${n}x${n}`, type: "image/png", purpose }))),
        shortcuts: [{ name: "Chat", url: "/chat" }, { name: "Tasks", url: "/all" }].map((s) => ({ ...s, icons: [{ src: "/icon-192.png", sizes: "192x192" }] })),
      }, { headers: { ...SECURE, "content-type": "application/manifest+json" } });
    }
    if (parts[0] === "push") {
      if (parts[1] === "next") {
        const [{ open, fresh, reply }, nudge] = await board.many([["popups"], ["nudge"]]);
        const name = (i) => (i.project ? i.project + ": " : "") + (i.title || i.id);
        const one = (i) => ({ key: `${i.id}:${i.history.length}${i.later ? ":" + i.later : ""}${i.reminded ? "r" : ""}`, tag: "q-" + i.id, title: (i.later && i.later >= i.reminded ? "You asked for this now: " : i.reminded ? "Still waiting: " : "") + name(i), body: i.summary || "Open to answer.", url: "/t/" + i.id });
        const show = fresh.length > 3
          ? [{ key: fresh.map((i) => one(i).key).join(), tag: "many", title: `${open.length} questions need you`, body: fresh.slice(0, 3).map((i) => i.title).join("\n"), url: "/" }]
          : fresh.map(one);
        if (reply) show.push({ key: "chat:" + reply.id, tag: "chat", title: "Claude replied", body: reply.text.replace(/[*_`#]|\]\([^)]*\)|\[/g, "").slice(0, 160), url: "/chat" });
        if (nudge) show.push(nudge);
        // A browser insists on a popup for every push, so there is always one to fall back on. An older worker reads only this one.
        const top = open.toSorted((a, b) => b.updated - a.updated)[0];
        const last = show[0] ?? (top ? one(top) : { tag: "board", title: "Notifications work", body: "Nothing needs you right now.", url: "/" });
        return json({ ...last, show, count: open.length });
      }
      if (request.method !== "POST") return html("Not found", 404);
      if (parts[1] === "test") return json({ sent: await notify(env, board, new URL(request.url).origin) });
      if (parts[1] === "shown") {
        const { titles } = await request.json().catch(() => ({}));
        await board.shown(String(request.headers.get("user-agent") ?? ""), (Array.isArray(titles) ? titles : []).slice(0, 5).map((t) => String(t).slice(0, 100)));
        return json({ ok: true });
      }
      const { endpoint, old } = await request.json().catch(() => ({}));
      if (parts[1] !== "subscribe" || !validEndpoint(endpoint)) return json({ error: "bad subscription" }, 400);
      if (validEndpoint(old) && old !== endpoint) await board.unsubscribe(old);
      await board.subscribe(endpoint);
      await board.opened(String(request.headers.get("user-agent") ?? ""));
      return json({ ok: true });
    }
    if (parts[0] === "yes" && request.method === "POST") {
      const form = await request.formData(), f = (k) => String(form.get(k) ?? "");
      if (!ID.test(f("id"))) return html("Not found", 404);
      // From the sheet: it counts for the words and the version that were on the screen, and says why not when it does not.
      if (f("from") === "sheet") {
        const res = await board.yes(f("id"), f("words"), f("word"), f("version"));
        return res === true ? json({ ok: true }) : json({ error: res === "changed" ? CHANGED_MAIL : "Not sent. This is no longer waiting for that yes." }, 409);
      }
      if (!form.has("seen")) return go((await board.yes(f("id"), f("words"), f("word"))) === true ? "/chat" : `/t/${f("id")}`); // not taken: the task shows what it says now
      // From a review page: on to the next one that waits, in the order of the list. A posted review cannot be taken back, so no Undo.
      const queue = (await board.waiting()).filter(reviewOf), res = await board.yes(f("id"), f("words"), f("word"), f("seen")), place = placeOf(form);
      if (res !== true) return go(`/t/${f("id")}${query({ ...place, ...(res === "changed" && { changed: 1 }) })}`);
      const next = queue[queue.findIndex((i) => i.id === f("id")) + 1];
      return go(next ? `/t/${next.id}${query({ ...(place && place.at < place.of && { at: place.at + 1, of: place.of }), posting: 1 })}` : "/all?posting=1");
    }
    if (parts[0] === "chat" && parts[1] === "files" && parts.length === 3) {
      if (request.method === "GET" || request.method === "HEAD") return sendUpload(request, board, parts[2]);
      if (request.method !== "PUT" || !FID.test(parts[2])) return html("Not found", 404);
      if (Number(request.headers.get("content-length") ?? 0) > MAX_FILE) return json({ error: "file over 25 MB" }, 413);
      return takeUpload(request, board, parts[2], url.searchParams);
    }
    if (parts[0] === "chat") {
      if (request.method === "POST") {
        const form = await request.formData();
        if (form.has("tap")) { await board.tap(Number(form.get("tap")), Number(form.get("n") ?? NaN)); return go("/chat"); }
        const text = String(form.get("text") ?? "").trim().slice(0, 10000);
        const about = String(form.get("about") ?? ""), cid = /^[A-Za-z0-9-]{8,64}$/.exec(String(form.get("cid") ?? ""))?.[0];
        const files = fids(form);
        const res = text || files.length ? await board.say("you", text, ID.test(about) ? about : null, { spoken: form.get("spoken") === "1", first: form.get("first") === "1", cid, quote: Number(form.get("quote")) || 0, files }) : null;
        if (res?.missing) return json({ missing: res.missing }, 409);
        return cid ? json({ ok: true }) : go("/chat");
      }
      if (parts[1] === "log") {
        const out = await board.chatLook(url.searchParams.get("seen") ?? "");
        if (out.same) return new Response(null, { status: 204, headers: { ...SECURE, "x-seen": out.seen } });
        const chat = { ...out.chat, yes: out.open, machines: out.machines, marks: marks([...out.open, ...out.done], out.machines) };
        return html(chatLog(chat) + yesBar(out.open) + usageLine(out.machines, true) + needsBadge(out.open), 200, { "x-seen": out.seen });
      }
      const [open, done, machines, got] = await board.many([["list", 0], ["finished"], ["machines"], ["chat", true]]);
      // "say" fills the box in: the person reads it and sends it, or not.
      const say = (url.searchParams.get("say") ?? "").slice(0, 500).toWellFormed();
      return html(chatPage({ ...got, yes: open, machines, marks: marks([...open, ...done], machines) }, vapid, say));
    }
    if (url.pathname === "/updates" && request.method === "POST") {
      const project = String((await request.formData()).get("project") ?? "");
      await board.askUpdates();
      return go("/all" + query(project ? { project } : {}));
    }
    // Find a task. "part" is the list alone, for the box over a page (find.js). Without scripts it is a page of its own.
    if (url.pathname === "/find") {
      const q = (url.searchParams.get("q") ?? "").slice(0, 200);
      if (url.searchParams.has("part")) return html(findList(await board.find(q)));
      const [found, all] = await board.many([["find", q], ["list"]]);
      return html(findPage(q, found, { vapid, items: all }));
    }
    if (url.pathname === "/version") {
      let error = "";
      if (request.method === "POST") {
        const form = await request.formData(), what = String(form.get("do") ?? "");
        if (what === "update") error = await board.pressVersion(String(form.get("version") ?? ""), String(form.get("commit") ?? ""));
        else if (what === "later") await board.notNow(String(form.get("version") ?? ""));
        else if (what === "ask") await board.askClaude();
        else if (["auto-ok", "auto-off", "auto-on"].includes(what)) await board.autoPress(what);
        else return html("Not found", 404);
        if (!error) return go(form.get("from") === "home" ? "/" : what === "later" ? "/all" : what === "ask" ? "/chat" : "/version");
      }
      const [view, all] = await board.many([["versionView"], ["list"]]);
      return html(versionPage(view, { error, vapid, items: all }), error ? 409 : 200);
    }
    if (url.pathname === "/learned") {
      let error = "", form = null;
      if (request.method === "POST") {
        form = await request.formData();
        const what = String(form.get("do") ?? "add"), rule = String(form.get("rule") ?? "").trim();
        if (!["add", "save", "del", "keep", "no", "back", "undo", ...SWITCH].includes(what)) return html("Not found", 404);
        error = await board.tapRule(what, String(form.get("id") ?? "").slice(0, 20), rule.slice(0, 1000));
        if (form.get("from") === "home") return go(!error && ["del", "no"].includes(what) ? "/?gone=" + encodeURIComponent(String(form.get("id"))) : "/"); // refused: the card shows how it is now
        if (!error) return go(form.get("from") === "chat" ? "/chat" : SWITCH.includes(what) ? "/learned?defaults" : "/learned");
      }
      const [view, all] = await board.many([["learnedView"], ["list"]]);
      return html(learnedPage(view, { error, typed: form, zone: env.TIMEZONE || "UTC", vapid, items: all, version: VERSION, open: url.searchParams.has("defaults") }), error ? 400 : 200);
    }
    // User stats: the switch, OK on the notice, and delete. Plain forms.
    if (url.pathname === "/numbers" && request.method === "POST") {
      const form = await request.formData(), what = String(form.get("do") ?? "");
      if (what === "delete") return go("/numbers" + ((await board.statsDelete()) ? "?kept=1" : "?deleted=1"));
      if (!["ok", "on", "off"].includes(what)) return html("Not found", 404);
      await board.statsPress(what);
      return go(form.get("from") === "home" ? "/" : "/numbers");
    }
    if (url.pathname === "/numbers") {
      const [view, all] = await board.many([["statsView"], ["list"]]), q = url.searchParams;
      // The developer's own board, where STATS_KEY is set: what all boards together say, without a second sign-in.
      if (q.has("all")) {
        if (!env.STATS_KEY || !view.receiver) return go("/numbers");
        const got = await fetch(view.address + "/", { headers: { accept: "application/json", authorization: "Basic " + btoa("board:" + env.STATS_KEY) }, redirect: "manual", signal: AbortSignal.timeout(5000) }).then((x) => (x.ok ? x.json() : null)).catch(() => null);
        return html(reportPage(got, { vapid, items: all }));
      }
      if (q.has("sent")) return view.receiver ? html(sentPage(view, { vapid, items: all })) : go("/numbers");
      return html(numbersPage(view, { vapid, items: all, all: Boolean(env.STATS_KEY && view.receiver), kept: q.has("kept"), deleted: q.has("deleted") }));
    }
    if (url.pathname === "/away" && request.method === "POST") {
      await board.putAway(String((await request.formData()).get("key") ?? "").slice(0, 200));
      return go("/");
    }
    if (url.pathname === "/usage") {
      const [machines, all] = await board.many([["machines"], ["list"]]);
      return html(usagePage(machines, env.TIMEZONE || "UTC", vapid, all));
    }
    // A press on a check: an act and a check by name, nothing else. The page comes back with that row open.
    if (url.pathname === "/checks" || url.pathname === "/checks/act") {
      let error = "", at = { m: url.searchParams.get("m") ?? "", c: url.searchParams.get("c") ?? "" };
      if (url.pathname === "/checks/act") {
        if (request.method !== "POST") return go("/checks");
        const form = await request.formData();
        at = { m: String(form.get("machine") ?? "").slice(0, 40), c: String(form.get("name") ?? "").slice(0, 80) };
        error = await board.orderCheck(at.m, at.c, String(form.get("act") ?? ""), String(form.get("text") ?? "").trim().slice(0, 500));
        if (form.get("from") === "home") return error ? home(env, board, new URL("/", url), vapid, error) : go("/");
        if (!error) return go(`/checks${query(at)}#open`);
      }
      const [{ machines, tasks }, all] = await board.many([["checksData"], ["list"]]);
      return html(checksPage(machines, env.TIMEZONE || "UTC", vapid, new Set(tasks), all, VERSION, { at, error }), error ? 409 : 200);
    }
    if (url.pathname === "/marks") {
      const out = await board.marksLook(url.searchParams.get("seen") ?? "");
      if (out.same) return new Response(null, { status: 204, headers: { ...SECURE, "x-seen": out.seen } });
      return html(marksList(marks([...out.open, ...out.done], out.machines)), 200, { "x-seen": out.seen });
    }
    if (url.pathname === "/all") {
      const sentId = ID.test(url.searchParams.get("sent") ?? "") ? url.searchParams.get("sent") : "", later = url.searchParams.get("later"); // answered or put off from the sheet
      const replied = ID.test(url.searchParams.get("replied") ?? "") ? url.searchParams.get("replied") : "";
      const [open, done, machines, sent, got, learned, version, asking] = await board.many([["list", 0], ["finished"], ["machines"], ["get", sentId], ["get", replied], ["learnedView"], ["versionView"], ["updatesAsked"]]), put = ID.test(later ?? "") ? open.find((i) => i.id === later && i.back) : null;
      // Columns or list: ?view= says it and is remembered on this device, else what was said last time, else columns.
      const asked = url.searchParams.get("view"), chosen = asked === "columns" || asked === "list" ? asked : "";
      const view = chosen || (/(?:^|;\s*)layout=list(?:;|$)/.test(request.headers.get("cookie") ?? "") ? "list" : "columns");
      return html(allPage([...open, ...done], vapid, url.searchParams.get("project"), machines, { midnight: dayAt(0, 0, env), sent: sent ?? put ?? got ?? (url.searchParams.has("posting") ? { posting: true } : null), learned, version, view, asking }), 200,
        chosen ? { "set-cookie": `layout=${chosen}; Path=/; Max-Age=${YEAR}; HttpOnly; Secure; SameSite=Lax` } : {});
    }
    if (url.pathname === "/") return home(env, board, url, vapid, "", request);
    if (url.pathname === "/start") {
      if (request.method === "POST") {
        const form = await request.formData(), how = String(form.get("do") ?? "");
        if (how === "again") { await board.findAgain(); return go("/start"); }
        const ids = how === "skip" ? [] : form.getAll("pick").map(String), words = how === "skip" ? "" : String(form.get("note") ?? "").trim().slice(0, 5000);
        if (how !== "skip" && !ids.length && !words) return go("/start");
        const chat = (await board.found())?.chat !== false;
        const first = await board.startPress(ids, words);
        return go(how === "skip" ? "/" : chat || !first ? "/chat" : "/all"); // with Chat off nothing answers there
      }
      const [state, machines] = await board.many([["startState"], ["machines"]]);
      return state ? startView(env, board, vapid, machines) : go("/");
    }
    if (parts[0] === "f" && parts.length === 3 && ID.test(parts[1])) {
      return sendFile(request, board, parts[1], parts[2]);
    }
    if (parts[0] === "t" && ID.test(parts[1] ?? "")) {
      const [item] = await board.many([["get", parts[1]]]);
      if (!item) return html("No such item", 404);
      const show = async (more, status) => {
        await shownNow(board, item);
        const [now, all, machines] = await board.many([["get", item.id], ["list"], ["machines"]]);
        return html(itemPage(now, { open: waitingIn(all), all, machines, midnight: dayAt(0, 0, env), vapid, evening: wall(Date.now(), env).hour < 20, mail: await onScreen(now, url), ...more }), status);
      };
      // A form sent from the sheet over the list comes back to the list, to the same project.
      const toList = (form, what) => go("/all?" + new URLSearchParams({ ...(form.get("project") && { project: String(form.get("project")) }), [what]: item.id }));
      if (request.method === "GET" && (parts.length === 2 || parts[2] === "peek")) await board.sawDone(item.id);
      if (parts[2] === "peek" && request.method === "GET") return html(peekFragment(item, wall(Date.now(), env).hour < 20, await onScreen(item, url)));
      if (parts[2] === "mail" && parts.length === 4 && ["GET", "HEAD"].includes(request.method)) return sendMailFile(request, board, item.id, parts[3]);
      // The box under a mail. Only the typed word yes sends it: anything else, and every spoken word, goes to the session as a change asked for.
      if (parts[2] === "mail" && parts.length === 3 && request.method === "POST") {
        const form = await request.formData(), note = String(form.get("note") ?? "").trim().slice(0, 5000), spoken = form.get("spoken") === "1", files = fids(form);
        if (!item.send) return show({ error: "There is no mail here." }, 409);
        if (!note && !files.length) return show({ error: "Type yes, or what to change." }, 400);
        const done = (what) => (form.get("from") === "all" ? toList(form, what) : go(`/t/${item.id}`));
        if (/^yes[.!]?$/i.test(note) && !files.length) {
          if (spoken) return show({ error: "A spoken yes sends nothing. Type yes." }, 400);
          const res = await board.yesSend(item.id, Number(form.get("version")), String(form.get("hash") ?? ""));
          if (res === "changed") return form.get("from") === "all" ? show({ error: CHANGED_MAIL }, 409) : go(`/t/${item.id}?changed=1`);
          if (res !== true) return show({ error: res === "missing" ? "A file has not arrived. Nothing is sent." : "This is no longer waiting for a yes." }, 409);
          return done("posting");
        }
        const res = await board.answer(item.id, Number(form.get("version")), "", note, spoken, files, false);
        if (res.error) return show({ error: res.error === "missing" ? "A file did not arrive, so nothing was sent. Add it again." : "This changed while you had it open, so nothing was sent. Read it again.", note }, 409);
        return done("sent");
      }
      if (parts[2] === "edit" && request.method === "POST") {
        const form = await request.formData(), block = String(form.get("block") ?? ""), field = String(form.get("field") ?? ""), text = String(form.get("text") ?? "").slice(0, 4001);
        const edit = form.get("do") === "undo" ? "undo" : field ? { field, text } : /^\d{1,4}$/.test(block) ? { block: Number(block), text } : null;
        const why = edit ? await board.editSend(item.id, Number(form.get("version")), edit) : "That change was not understood.";
        return why ? show({ error: why }, why === NOT_THIS_LINE ? 422 : 409) : go(`/t/${item.id}`);
      }
      if (parts[2] === "view" && request.method === "POST") {
        const form = await request.formData();
        await board.setFullPages(form.get("view") === "full");
        if (!form.has("home")) return go(`/t/${item.id}`);
        const at = Math.max(0, (await board.waiting()).findIndex((i) => i.id === item.id)); // back to the question that was on the home page
        return go(at ? `/?at=${at}` : "/");
      }
      if (parts[2] === "undo" && request.method === "POST") {
        return (await board.undo(item.id)) ? go("/t/" + item.id) : show({ error: "Too late to undo: the session already has this answer. Tell it in its chat." }, 409);
      }
      if (parts[2] === "first" && request.method === "POST") {
        await board.doFirst(item.id, (await request.formData()).get("do") === "on");
        return go("/t/" + item.id);
      }
      if (parts[2] === "later" && request.method === "POST") {
        const form = await request.formData(), until = laterFrom(form, env);
        if (until !== 0 && !(until > Date.now() && until < Date.now() + 366 * DAY)) return show({ error: "Pick a time that is still to come." }, 400);
        if (!(await board.snooze(item.id, until))) return show({ error: "This is no longer a question." }, 409);
        return !until ? go("/t/" + item.id) : form.get("from") === "all" ? toList(form, "later") : go("/?later=" + item.id);
      }
      if (parts[2] === "reply" && request.method === "POST") {
        const form = await request.formData(), how = String(form.get("do") ?? "");
        if (!["got", "later", "undo"].includes(how)) return html("Not found", 404);
        const ok = how === "undo" ? await board.unsettle(item.id) : await board.settle(item.id, how);
        if (!ok) return show({ error: how === "undo" ? "Too late to undo: this has changed since." : "No reply is awaited here any more." }, 409);
        await board.plan();
        return how === "undo" ? go("/t/" + item.id) : form.get("from") === "all" ? toList(form, "replied") : go(`/t/${item.id}?replied=1`);
      }
      if (parts[2] === "review" && request.method === "POST") {
        const form = await request.formData(), how = String(form.get("do") ?? ""), n = String(form.get("n") ?? ""), place = placeOf(form);
        const text = String(form.get("text") ?? "").replace(/\r\n/g, "\n").trim();
        if (!["ticket-on", "ticket-off"].includes(how) && !(["out", "back", "edit"].includes(how) && /^\d{1,4}$/.test(n))) return show({ error: "That change was not understood.", place }, 400);
        if (how === "edit" && (!text || text.length > 4000)) return show({ error: "A comment takes 1 to 4000 characters.", place }, 400);
        if (!(await board.editReview(item.id, Number(n), how, text))) return show({ error: "This review can no longer be changed.", place }, 409);
        return go(`/t/${item.id}${query(place ?? {})}`);
      }
      if (parts[2] === "answer" && request.method === "POST") {
        const form = await request.formData();
        const pick = String(form.get("choice") ?? "");
        const choice = pick === "" ? "" : item.options[Number(pick)];
        const note = String(form.get("note") ?? "").trim().slice(0, 5000), files = fids(form), first = form.get("first") === "1";
        if (choice === undefined || (!choice && !note && !files.length)) return show({ error: "Pick an answer or write one first." }, 400);
        const at = Math.max(0, (await board.waiting()).findIndex((i) => i.id === item.id));
        const done = form.get("from") === "all" ? toList(form, "sent") : go(`/?sent=${item.id}&at=${at}`);
        if (item.answer && item.answer.choice === choice && item.answer.note === note && Boolean(item.answer.first) === first && String((item.answer.files ?? []).map((f) => f.id)) === String(files)) return done; // a double tap
        const res = await board.answer(item.id, Number(form.get("version")), choice, note, form.get("spoken") === "1", files, first);
        if (res.error === "missing") return show({ error: "A file did not arrive, so nothing was sent. Add it again.", note }, 409);
        if (res.error) return show({ error: "This changed while you had it open, so nothing was sent. Read it again, then answer.", note }, 409);
        return done;
      }
      if (parts.length === 2) return show({ place: placeOf(url.searchParams), ...(url.searchParams.has("replied") && { sent: item }), ...(url.searchParams.has("posting") && { sent: { posting: true } }),
        ...(url.searchParams.has("changed") && { error: CHANGED_MAIL }) });
      if (parts[2] === "see" && parts.length === 4 && item.files.includes(parts[3])) return html(picturePage(item, parts[3]));
    }
    return html("Not found", 404);
}
