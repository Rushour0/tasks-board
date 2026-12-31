// User stats, the board's side: counting per day, the consent, and the sending, done by the board's alarm. Counting goes on also when
// nothing is sent, for the page "Your numbers". Nothing leaves before the notice was on Home for 24 hours (STATS_URL and the other test
// values are for tests, and only a board started with STATS_TEST takes them over the API).
import { S, DAY, dayKey, before, weekOf, sendAt, dayBody, weekBody, refusal, totals, kindOf, riskOf, minutesOf, newId, dateLong } from "./stats.js";
import { wall, fromWall } from "./days.js";

const KEPT = 15; // days of counts: more than "last 7 days" and a week to send need
const TIMEOUT = 5000;

export class Stats {
  constructor(board, sql, version) { this.board = board; this.sql = sql; this.version = version; }
  // Every row, read once per wake and then kept in memory.
  all() { return (this.cache ??= new Map(this.sql.exec("SELECT k, v FROM stats").toArray().map((r) => [r.k, JSON.parse(r.v)]))); }
  get(k) { return this.all().get(k); }
  set(k, v) { if (JSON.stringify(this.get(k)) === JSON.stringify(v)) return; this.all().set(k, v); this.sql.exec("INSERT INTO stats (k, v) VALUES (?, ?) ON CONFLICT(k) DO UPDATE SET v = excluded.v", k, JSON.stringify(v)); }
  del(...keys) { for (const k of keys) if (this.all().delete(k)) this.sql.exec("DELETE FROM stats WHERE k = ?", k); }
  forget() { this.cache = null; }
  get env() { const env = this.board.env; return env.STATS_TEST ? { ...env, ...this.get("test") } : env; }
  get zone() { return this.board.env.TIMEZONE || "UTC"; }
  now() { return Date.now() + (this.board.env.STATS_TEST ? Number(this.get("test")?.ahead) || 0 : 0); }
  day(at = this.now()) { return dayKey(at, this.zone); }
  // "" means there is nowhere to send, so nothing about sending is shown either.
  receiver() { return String(this.env.STATS_URL ?? S.receiver).replace(/\/+$/, ""); }
  // Off from outside the page: "stats": false in the settings, DO_NOT_TRACK=1, or a board that has moved away.
  byEnv() { const e = this.env; return e.STATS === "off" || String(e.DO_NOT_TRACK) === "1" || Boolean(e.MOVED_TO); }
  on() { return Boolean(this.receiver()) && !this.byEnv() && !this.get("off"); }
  id() { const id = this.get("id") ?? newId(); this.set("id", id); return id; }

  // ---- counting. Answers carry their time here only so that Undo can take one back; no body is made from it.
  change(at, how) {
    const k = "d:" + this.day(at), fresh = !this.get(k), tally = { a: [], done: 0, ...this.get(k) };
    this.set(k, how({ a: [...tally.a], done: tally.done }));
    if (fresh) for (const old of [...this.all().keys()]) if (old.startsWith("d:") && old.slice(2) < before(this.day(), KEPT)) this.del(old);
  }
  // "item" is the question as it was before the answer; choice null is a typed yes.
  answered(item, choice, at) {
    const kind = choice === null ? "yes" : kindOf(item, choice);
    this.change(at + this.now() - Date.now(), (t) => ({ ...t, a: [...t.a, [at, kind, minutesOf(item.timing, item.later, at), riskOf(item.facts)]].slice(-500) }));
  }
  unanswered(at) {
    const day = at + this.now() - Date.now();
    if (this.get("d:" + this.day(day))?.a.some((x) => x[0] === at)) this.change(day, (t) => ({ ...t, a: t.a.filter((x) => x[0] !== at) }));
  }
  finished(at, n) {
    const day = at + this.now() - Date.now();
    if (n > 0 || this.get("d:" + this.day(day))?.done) this.change(day, (t) => ({ ...t, done: Math.max(0, t.done + n) }));
  }

  // ---- consent
  // Turned off from outside: what was agreed to is forgotten, so turning it on again starts with the notice.
  check() { if (this.byEnv() && (this.get("shown") || this.get("ok"))) this.del("shown", "next", "ok", "retry"); }
  // The notice for Home, or null. "first" is the day the first totals would go out.
  card() {
    if (!this.receiver()) return null;
    this.check();
    if (!this.on() || this.get("ok")) return null;
    return { first: dateLong(this.get("first") ?? sendAt(this.now() + DAY, this.zone), this.zone), seen: Boolean(this.get("shown")) };
  }
  shown() {
    if (!this.on() || this.get("shown")) return false;
    const now = this.now(), first = sendAt(now + DAY, this.zone);
    this.id(); this.set("shown", now); this.set("next", first); this.set("first", first);
    return true;
  }
  press(what) {
    if (what === "ok") this.set("ok", true);
    if (what === "off") { this.set("off", true); this.del("shown", "next", "first", "ok", "retry"); }
    if (what === "on") this.del("off"); // the notice comes back to Home, and the day starts again from there
  }

  // ---- sending
  ready() { const shown = this.on() && this.get("shown"); return Boolean(shown) && this.now() >= shown + DAY; }
  // When the alarm should ring next, on the real clock.
  alarmAt() {
    if (!this.receiver() || !this.on() || !this.get("shown")) return 0;
    return Math.max(this.get("next") ?? 0, this.get("shown") + DAY) - (this.now() - Date.now());
  }
  learned() { return this.board.learnedView().totals; }
  // What is to go now. The next time is set before anything is sent, so a failure can never make the board try in a loop.
  due() {
    if (!this.receiver()) return [];
    this.check();
    const now = this.now();
    if (!this.ready() || now < (this.get("next") ?? 0)) return [];
    const w = wall(now, this.zone);
    this.set("next", fromWall(w.year, w.month, w.day + 1, S.hour, 0, this.zone));
    const jobs = (this.get("retry") ?? []).map((body) => ({ body, again: true }));
    this.del("retry");
    const today = this.day(), day = before(today);
    if (day > (this.get("sent_day") ?? "")) {
      this.set("sent_day", day);
      const body = dayBody(this.id(), this.version, day, this.get("d:" + day));
      if (body) jobs.push({ body });
    }
    const week = weekOf(before(today, 7));
    if (week > (this.get("sent_week") ?? "") && week >= weekOf(this.day(this.get("shown")))) {
      this.set("sent_week", week);
      const body = weekBody(this.id(), this.version, week, this.learned());
      if (body) jobs.push({ body });
    }
    return jobs;
  }
  async call(path, init) {
    try {
      const r = await fetch(this.receiver() + S.path + path, { ...init, redirect: "manual", signal: AbortSignal.timeout(TIMEOUT) });
      await r.body?.cancel();
      return r.ok;
    } catch { return false; }
  }
  send(jobs) {
    return (this.sending = (async () => {
      for (const { body, again } of jobs) {
        const text = JSON.stringify(body);
        if (!this.on() || body.id !== this.get("id") || refusal(body) || text.length > S.max_bytes) continue; // turned off or deleted meanwhile
        this.set("tried", true);
        if (await this.call("", { method: "POST", headers: { "content-type": "application/json" }, body: text })) this.set("last", this.now());
        else if (!again && this.on() && body.id === this.get("id")) this.set("retry", [...(this.get("retry") ?? []), body]); // once more, tomorrow
      }
    })());
  }
  // "Delete what was sent": the other end forgets every row with this id, then the board takes a new one. Returns why not, or "".
  async remove() {
    await this.sending;
    if (this.get("tried") && !(await this.call("/" + this.id(), { method: "DELETE" }))) return "The other end did not answer. Nothing was deleted. Try again.";
    this.set("id", newId());
    this.del("retry", "tried", "last");
    return "";
  }

  // ---- the page
  view() {
    const today = this.day(), days = Array.from({ length: 7 }, (_, n) => this.get("d:" + before(today, n)));
    const out = { numbers: totals(days), receiver: Boolean(this.receiver()), address: this.receiver() };
    if (!out.receiver) return out;
    this.check();
    const id = this.id(), shown = this.get("shown"), next = shown && this.on() ? this.get("next") : 0;
    // The bodies as they would leave next: the day and the week before that moment, with what is counted so far.
    const day = next ? before(this.day(next)) : today, week = weekOf(today), counted = this.learned(), body = dayBody(id, this.version, day, this.get("d:" + day));
    return { ...out, off: Boolean(this.get("off")), byEnv: this.byEnv(), next: next ?? 0, last: this.get("last") ?? 0, tried: Boolean(this.get("tried")),
      day: body ?? { kind: "day", id, version: this.version, day, answers: 0, done: 0 }, nothing: !body,
      week: weekBody(id, this.version, week, counted) ?? { kind: "week", id, version: this.version, week, rules: 0 } };
  }
}
