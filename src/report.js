// What all boards together say, for the receiver's own page and for the developer's board. Only names from this file, numbers and version
// numbers are put into it, whatever comes in.
const NAMES = { shorter: "Shorter answers", plainer: "Plainer words", pictures: "Pictures first", questions: "Fewer questions", order: "Order of work", other: "Other" };
const num = (n) => Math.round(Number(n) || 0), ver = (v) => String(v).replace(/[^\d.]/g, "").slice(0, 20);
export const BAR = `.tbar{display:grid;grid-template-columns:9.5em 1fr 4.5em;align-items:center;gap:10px;min-height:34px;font-size:15px}.tbar i{display:block;height:10px;border-radius:5px;background:var(--do)}.tbar span:last-child{text-align:right;color:var(--muted)}`;
export function reportHtml(r) {
  const tile = (n, words) => `<div><b>${n}</b><small>${words}</small></div>`, or = (n, unit = "") => (n === null ? "-" : `${num(n)}${unit}`), most = Math.max(1, ...r.topics.map(([, n]) => num(n)));
  return `<h1>All boards</h1><p>Anyone can send made-up numbers, so read these as a hint.</p>
<div class="nn">${tile(num(r.active), "boards active this week")}${tile(or(r.answers), "answers a week, the middle board")}${tile(r.of ? `${num(r.fourth)} of ${num(r.of)}` : "-", "still answer in week 4")}${tile(or(r.minutes, " min"), "question to answer, middle board")}</div>
<h2>What people teach it</h2>${r.topics.map(([t, n]) => `<div class="tbar"><span>${NAMES[t] ?? "Other"}</span><span><i style="width:${Math.round((100 * num(n)) / most)}%"></i></span><span>${num(n)} of ${num(r.told)}</span></div>`).join("")}<p>A topic shows once 5 boards have it.</p>
<h2>Versions</h2>${r.versions.map(([v, n]) => `<p>${ver(v)}: ${num(n)} of ${num(r.active)}</p>`).join("") || "<p>None yet.</p>"}${
    r.marked.length ? `<h2>Counted apart</h2>${r.marked.map(([m, n, answers]) => `<p>${m === "MINE" ? "Yours" : "Test"}: ${num(n)} ${n === 1 ? "board" : "boards"}, ${num(answers)} answers this week</p>`).join("")}` : ""}`;
}
