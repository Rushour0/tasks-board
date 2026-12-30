// Find a task: words in any order, capitals and accents ignored. Used by the board (index.js) and to colour what was found (pages.js).
export const fold = (s) => (/[^\x00-\x7f]/.test(s) ? s.normalize("NFD").replace(/[\u0300-\u036f]/g, "") : s).toLowerCase().replaceAll("ς", "σ");
export const queryWords = (q) => [...new Set(fold(String(q ?? "").slice(0, 200)).split(/\s+/).filter(Boolean))].slice(0, 10);

// The text as it is, cut into [piece, found] pairs. It is matched folded, and cut where the letters stand in the original.
export function pieces(text, words) {
  let low = "", i = 0;
  const at = [], hit = [];
  for (const ch of text) { const f = fold(ch); for (let k = 0; k < f.length; k++) at.push(i); low += f; i += ch.length; }
  at.push(i);
  for (const w of words) for (let n = low.indexOf(w); n >= 0; n = low.indexOf(w, n + 1)) hit.push([at[n], at[n + w.length]]);
  const out = [];
  let done = 0;
  for (const [from, to] of hit.sort((a, b) => a[0] - b[0])) {
    if (to <= done) continue;
    if (from > done || !out.length) out.push([text.slice(done, from), false], [text.slice(from, to), true]);
    else out.at(-1)[0] += text.slice(done, to);
    done = to;
  }
  out.push([text.slice(done), false]);
  return out.filter(([t]) => t);
}
