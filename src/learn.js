// Auto learning, the board's side: the same checks as agent/learn.py, from the same patterns, and what a tap does to the board's copy of the
// list until the laptop has taken it. The laptop checks everything again: only its file counts.
import P from "./learn.json" with { type: "json" };
import S from "./stats.json" with { type: "json" };

const CONTENT = new RegExp(P.content, "i"), SECRET = new RegExp(P.secret, "i"), LIMIT = new RegExp(P.limit, "i");
// "" when a rule may be kept, else why not: "long", "content" or "limit".
export function check(rule) {
  const text = String(rule).normalize("NFKC");
  if (!text.trim() || [...text].length > P.max) return "long";
  if (CONTENT.test(text) || SECRET.test(text) || /\p{Cf}/u.test(text)) return "content";
  return LIMIT.test(text) ? "limit" : "";
}

export const EMPTY = { off: false, switched: [], rules: [], heard: [], dropped: [], own: [] };
export const SWITCH = ["off", "on"]; // a good default switched; "switched" holds the ones that are off
// A tap: {n, do, id, rule}. "n" is its number and its time.
export function apply(list, t) {
  const out = { ...list, rules: [...list.rules], heard: [...list.heard], dropped: [...list.dropped] };
  const take = (from, id = t.id) => { const at = out[from].findIndex((r) => r.id === id); return at < 0 ? null : out[from].splice(at, 1)[0]; };
  if (SWITCH.includes(t.do)) out.switched = [...(out.switched ?? []).filter((id) => id !== t.id), ...(t.do === "off" ? [t.id] : [])];
  if (t.do === "add") out.rules.push({ id: t.id, rule: t.rule, from: "", at: t.n, by: "page" });
  if (t.do === "save") { const old = take("rules"); if (old) out.rules.push({ ...old, rule: t.rule, at: t.n, by: "changed" }); }
  if (["del", "undo", "no"].includes(t.do)) { const old = take("rules") ?? take("heard"); if (old) out.dropped.push(old); }
  if (t.do === "keep") {
    const old = take("heard");
    if (old) { const gone = old.replaces && take("rules", old.replaces); if (gone) out.dropped.push(gone); out.rules.push({ ...old, at: t.n, by: "kept" }); }
  }
  if (t.do === "back") { const old = take("dropped"); if (old) out.rules.push({ ...old, at: t.n }); }
  return out;
}

// What the laptop sent, cut to what the page shows.
export function clean(input) {
  const text = (v, n) => String(v ?? "").slice(0, n), list = (v, n) => (Array.isArray(v) ? v : []).slice(-n);
  const rule = (r) => ({ id: text(r?.id, 20), rule: text(r?.rule, 200), from: text(r?.from, 100), short: text(r?.short, 60), at: Number(r?.at) || 0, by: text(r?.by, 10), ...(r?.replaces && { replaces: text(r.replaces, 20) }) });
  // The laptop's counts for the weekly totals (stats.js): numbers only, under names the board knows.
  const n = (v) => Math.min(S.most, Math.max(0, Math.round(Number(v) || 0))), t = input?.totals;
  const totals = t && { rules: n(t.rules), topics: Object.fromEntries(S.topics.filter((k) => n(t.topics?.[k])).map((k) => [k, n(t.topics[k])])), weeks: Object.fromEntries(Object.entries(t.weeks ?? {}).filter(([k]) => new RegExp(S.strings.week).test(k)).slice(-12).map(([k, v]) => [k, [n(v?.[0]), n(v?.[1])]])) };
  return { ...(totals && { totals }), off: input?.off === true, switched: list(input?.switched, 40).map((v) => text(v, 20)), rules: list(input?.rules, 40).map(rule), heard: list(input?.heard, 40).map(rule), dropped: list(input?.dropped, 40).map(rule), own: list(input?.own, 100).map((v) => text(v, 2000)) };
}
