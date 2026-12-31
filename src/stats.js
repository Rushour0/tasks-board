// User stats: what is counted and what may leave the board. stats.json is the whole list of fields. Nothing here touches storage, so the
// tests run it with node, and the receiver in stats/ checks what arrives with the same refusal().
import S from "./stats.json" with { type: "json" };
import { DAY, dayKey, wall, fromWall } from "./days.js";
export { S };

// How an answer went, against the suggested one: took it, picked another ("changed"), wrote own words, or there was no suggestion.
const TAG = /\s*\((?:recommended|suggested)\)\s*$/i;
export function kindOf({ options = [], pick }, choice) {
  if (!choice) return "own";
  const at = Number.isInteger(pick) ? pick : options.findIndex((o) => TAG.test(o));
  return at < 0 ? "other" : options[at] === choice ? "suggested" : "changed";
}
export const riskOf = (facts) => (facts?.risk ? (/^(nothing|none|low)\b/i.test(facts.risk) ? "low" : "higher") : "");
// Minutes from the question to the answer, without the time it was put away. null when the board does not know when it was asked.
export function minutesOf(timing, later, now) {
  if (!Number.isFinite(timing?.from)) return null;
  const parked = (timing.parked ?? 0) + (timing.parkedAt ? Math.max(0, Math.min(now, later ?? now) - timing.parkedAt) : 0);
  return Math.max(0, Math.round((now - timing.from - parked) / 60_000));
}
const whole = (n) => Math.min(S.most, Math.max(0, Math.round(Number(n) || 0)));
export function median(list) {
  const a = list.filter((n) => n !== null && Number.isFinite(n)).sort((x, y) => x - y), m = a.length >> 1;
  return a.length ? (a.length % 2 ? a[m] : (a[m - 1] + a[m]) / 2) : null;
}
// "days" are tallies { a: [[at, kind, minutes, risk]], done }.
export function totals(days) {
  const a = days.flatMap((d) => d?.a ?? []), count = (k) => a.filter((x) => x[1] === k).length, risk = (k) => a.filter((x) => x[3] === k).length, mid = median(a.map((x) => x[2]));
  return { answers: a.length, suggested: count("suggested"), own_words: count("own"), changed: count("changed"), done: days.reduce((n, d) => n + (d?.done ?? 0), 0), median_minutes: mid === null ? null : Math.round(mid), risk_low: risk("low"), risk_higher: risk("higher") };
}

const fields = (names, from) => Object.fromEntries(names.filter((k) => from[k] !== null && from[k] !== undefined).map((k) => [k, whole(from[k])]));
// The body for one day, or null when there was nothing: no answer and nothing finished.
export function dayBody(id, version, day, tally) {
  const t = totals([tally]);
  if (!t.answers && !t.done) return null;
  return { kind: "day", id, version, day, ...fields(t.answers < S.few_answers ? S.day_few : S.day, t) };
}
// "learned" is what the laptop counted: { rules, topics, weeks: { "2027-W01": [undone, twice] } }.
export function weekBody(id, version, week, learned) {
  const rules = whole(learned?.rules), [undone, twice] = learned?.weeks?.[week] ?? [0, 0];
  if (!rules && !undone && !twice) return null;
  const head = { kind: "week", id, version, week, rules };
  if (rules < S.few_rules) return head;
  return { ...head, rules_undone: whole(undone), rules_twice: whole(twice), topics: fields(S.topics.filter((k) => learned.topics?.[k]), learned.topics ?? {}) };
}

// "" when a body holds only what stats.json names, else why not. A number is a whole one from 0 to "most".
const num = (v) => Number.isInteger(v) && v >= 0 && v <= S.most;
export function refusal(b) {
  if (!b || typeof b !== "object" || Array.isArray(b) || !["day", "week"].includes(b.kind)) return "kind";
  const names = ["kind", "id", "version", b.kind], numbers = S[b.kind];
  for (const k of names) if (typeof b[k] !== "string" || !new RegExp(S.strings[k]).test(b[k])) return k;
  for (const [k, v] of Object.entries(b)) {
    if (names.includes(k)) continue;
    if (!numbers.includes(k)) return "field";
    if (k !== "topics") { if (!num(v)) return k; continue; }
    if (!v || typeof v !== "object" || Array.isArray(v) || !Object.entries(v).every(([t, n]) => S.topics.includes(t) && num(n))) return k;
  }
  return S[b.kind + "_few"].every((k) => k in b) ? "" : "missing";
}

// Days and weeks are names, "2027-01-08" and "2027-W01", on the board's clock.
export const before = (day, n = 1) => new Date(Date.parse(day) - n * DAY).toISOString().slice(0, 10);
export function weekOf(day) {
  const d = new Date(Date.parse(day));
  d.setUTCDate(d.getUTCDate() + 4 - (d.getUTCDay() || 7)); // the Thursday of its week names the year
  return `${d.getUTCFullYear()}-W${String(Math.ceil(((d - Date.UTC(d.getUTCFullYear(), 0, 1)) / DAY + 1) / 7)).padStart(2, "0")}`;
}
// The first moment at or after "at" when totals go out: the hour in stats.json, on the board's clock.
export function sendAt(at, zone) {
  const w = wall(at, zone), today = fromWall(w.year, w.month, w.day, S.hour, 0, zone);
  return today >= at ? today : fromWall(w.year, w.month, w.day + 1, S.hour, 0, zone);
}
export const dateLong = (at, zone) => new Intl.DateTimeFormat("en-GB", { timeZone: zone, weekday: "long", day: "numeric", month: "long" }).format(at).replace(",", "");
export { dayKey, DAY };

// The id of a board: made by chance, tied to nothing.
export const newId = () => [...crypto.getRandomValues(new Uint8Array(16))].map((n) => "abcdefghijklmnopqrstuvwxyz234567"[n & 31]).join("");
