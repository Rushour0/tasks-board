// Quiet marks for what started and what ended: a count in the bar with its list, a short note above the box, and the projects' circles.
// None of them asks for anything. This device remembers when you last opened the list.
import { watch } from "./bell.js";
const bar = document.querySelector("main>nav .right"), SEEN = "marks-seen", NOTED = "marks-noted";
const load = (k, or) => { try { return Number(localStorage.getItem(k)) || or; } catch { return or; } };
const save = (k, v) => { try { localStorage.setItem(k, v); } catch {} };
const make = (tag, className, ...inside) => { const n = document.createElement(tag); n.className = className; n.append(...inside); return n; };
const at = (n) => Number(n.dataset.at), icon = (n) => n.querySelector(".i").cloneNode(true);
let all = [];
// Since then, newest first. A task that started and ended in that time is only listed as ended.
const after = (since) => all.filter((n) => at(n) > since).filter((n, k, list) => !(n.classList.contains("start") && list.some((o) => o.classList.contains("end") && o.dataset.key === n.dataset.key && at(o) >= at(n))));
const fresh = () => after(load(SEEN, Date.now() - 3600_000));
const of = (list, kind) => list.filter((n) => n.classList.contains(kind));

const button = make("button", "count"), sheet = make("dialog", "sheet");
button.type = "button"; button.hidden = true;
sheet.setAttribute("aria-label", "Started and ended");
function draw() {
  const news = fresh(), started = of(news, "start"), ended = of(news, "end");
  button.hidden = !news.length;
  button.replaceChildren(...[started, ended].filter((l) => l.length).map((l) => make("span", "", icon(l[0]), String(l.length))));
  button.setAttribute("aria-label", `${started.length} started, ${ended.length} ended since you last looked`);
  for (const label of document.querySelectorAll(".circles label")) {
    const mine = news.filter((n) => n.dataset.project === label.control.value);
    label.querySelector(".dot")?.remove();
    if (mine.length) label.append(make("b", "dot", icon(mine[0]), String(mine.length)));
  }
}
button.addEventListener("click", () => {
  const news = fresh(), part = (name, list) => (list.length ? [make("h2", "", name), ...list.map((n) => n.cloneNode(true))] : []);
  const close = make("button", "", "Close");
  close.type = "button"; close.addEventListener("click", () => sheet.close());
  sheet.replaceChildren(close, ...part("Started", of(news, "start")), ...part("Ended", of(news, "end")));
  sheet.showModal();
  if (all.length) save(SEEN, at(all[0]));
});
sheet.addEventListener("click", (e) => e.target === sheet && sheet.close()); // a tap beside the list
sheet.addEventListener("close", draw);

// Said once, for four seconds, and only where a message box is at the bottom. It never takes a tap.
function note() {
  if (document.querySelector(".toast")) return; // one note at a time: this one comes at the next look
  const talk = document.querySelector("form.talk"), since = Math.max(load(NOTED, 0), Date.now() - 120_000), news = after(since);
  if (!news.length || sheet.open) return;
  save(NOTED, at(news[0]));
  if (!talk || !document.body.matches(".chat, [data-empty]")) return;
  const n = make("div", "note ev", ...[...news[0].cloneNode(true).childNodes]);
  if (news.length > 1) n.append(make("b", "", `+${news.length - 1}`));
  n.setAttribute("role", "status");
  document.querySelector(".note")?.remove();
  talk.append(n);
  setTimeout(() => n.remove(), 4000);
}
let seen = "";
async function look(full) {
  const r = await fetch("/marks" + (seen && !full ? "?seen=" + encodeURIComponent(seen) : ""), { cache: "no-store" }).catch(() => null);
  const list = r?.status === 200 && !r.redirected && new DOMParser().parseFromString(await r.text(), "text/html").querySelector("#marks");
  if (list) {
    const now = r.headers.get("x-seen") ?? "", before = seen || document.body.dataset.seen, news = before && before !== now;
    seen = now; all = [...list.children]; if (!sheet.open) draw(); note();
    if (news) dispatchEvent(new Event("news")); // the home page draws itself again (app.js)
  }
}
if (bar) {
  bar.prepend(button);
  document.body.append(sheet);
  watch(look);
}
