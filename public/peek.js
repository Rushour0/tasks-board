// A tap on a row in Tasks opens the task in a sheet over the list, on a wide screen in a panel beside it. The row stays a link:
// without this file, with a long press or with cmd or ctrl held it opens the page.
import { wire } from "./box.js";

const list = document.querySelector(".calm"), main = document.querySelector("main");
const wide = matchMedia("(min-width:1200px)"), still = matchMedia("(prefers-reduced-motion:reduce)");
const ROW = ".lane:not(.rev) a.card[href^='/t/']"; // a review needs the whole page
let sheet = null, scrim = null, off = null, row = null, asked = 0;

function close() {
  asked++; // an answer still on its way is for nobody
  if (!sheet) return;
  off.abort();
  const gone = [sheet, scrim], back = sheet.contains(document.activeElement) || document.activeElement === document.body;
  sheet = scrim = null;
  gone.forEach((e) => { e.classList.remove("in"); e.inert = true; e.removeAttribute("id"); e.querySelectorAll("[id]").forEach((n) => n.removeAttribute("id")); });
  setTimeout(() => gone.forEach((e) => e.remove()), still.matches ? 0 : 220);
  main.inert = false;
  document.documentElement.classList.remove("peeking");
  row?.classList.remove("peeked");
  if (back) row?.focus({ preventScroll: true });
}
const leave = () => history.back(); // the phone's Back and every way of closing are the same step

function frame() {
  scrim = document.createElement("div");
  scrim.className = "scrim";
  scrim.addEventListener("click", leave);
  sheet = document.createElement("div");
  sheet.className = "peek";
  sheet.tabIndex = -1;
  sheet.setAttribute("role", "dialog");
  sheet.setAttribute("aria-labelledby", "pk-title");
  document.body.append(scrim, sheet);
  // A pull down on the handle or the head puts it away.
  let from = null, dy = 0;
  sheet.addEventListener("touchstart", (e) => { from = e.touches.length === 1 && !wide.matches && e.target.closest(".pk-grab, .pk-head") ? e.touches[0].clientY : null; dy = 0; }, { passive: true });
  sheet.addEventListener("touchmove", (e) => { if (from === null) return; dy = Math.max(0, e.touches[0].clientY - from); sheet.style.transition = "none"; sheet.style.translate = `0 ${dy}px`; }, { passive: true });
  sheet.addEventListener("touchend", () => { if (from === null) return; from = null; sheet.style.transition = sheet.style.translate = ""; if (dy > 80) leave(); });
}

async function show(link) {
  const turn = ++asked, href = link.getAttribute("href");
  const r = await fetch(href + "/peek", { cache: "no-store" }).catch(() => null), text = r?.ok ? await r.text().catch(() => null) : null;
  if (turn !== asked) return;
  if (text === null) return location.assign(href); // offline or signed out: the page says it better
  const fresh = !sheet;
  if (fresh) frame(); else off.abort();
  off = new AbortController();
  row?.classList.remove("peeked");
  (row = link).classList.add("peeked");
  sheet.innerHTML = `<div class="pk-grab" aria-hidden="true"></div>${text}`;
  const project = new URLSearchParams(location.search).get("project");
  for (const form of sheet.querySelectorAll("form[action^='/t/']")) {
    for (const [name, value] of [["from", "all"], ["project", project]]) if (value) form.append(Object.assign(document.createElement("input"), { type: "hidden", name, value }));
    form.addEventListener("submit", () => sessionStorage.setItem("peeked", scrollY), { signal: off.signal }); // the list comes back where it was
  }
  const box = sheet.querySelector("form.answer, form.talk");
  if (box) wire(box, { signal: off.signal });
  history[fresh ? "pushState" : "replaceState"]({ peek: href }, "");
  const at = link.getBoundingClientRect().top;
  modal();
  scrollBy(0, link.getBoundingClientRect().top - at); // a shorter row may take two lines: the one that was tapped stays under the pointer
  if (!fresh) return;
  sheet.getBoundingClientRect(); // so that it slides in from where it was put
  sheet.classList.add("in");
  scrim.classList.add("in");
  if (!wide.matches) sheet.focus({ preventScroll: true });
}
// On a phone it covers the list, so the rest is out of reach. Beside the list, both are in use.
function modal() {
  if (!sheet) return;
  main.inert = !wide.matches;
  sheet.setAttribute("aria-modal", String(!wide.matches));
  document.documentElement.classList.add("peeking");
}

if (list) {
  wide.addEventListener("change", modal);
  document.addEventListener("click", (e) => {
    const link = e.target.closest(ROW);
    if (!link || e.defaultPrevented || e.button || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
    e.preventDefault();
    show(link);
  });
  // Beside the list, the panel follows the arrows.
  list.addEventListener("focusin", (e) => { if (sheet && wide.matches && e.target !== row && e.target.matches(ROW)) show(e.target); });
  // On the document, so it has its turn before the page's own Esc (keys.js), which would leave the list.
  document.addEventListener("keydown", (e) => {
    if (e.key !== "Escape" || !sheet || e.defaultPrevented || e.target.matches("textarea, input") || document.querySelector("dialog[open], [aria-expanded=true]")) return;
    e.preventDefault();
    leave();
  });
  addEventListener("popstate", () => { if (!history.state?.peek) close(); });
  addEventListener("pageshow", (e) => { if (e.persisted && sheet) leave(); });
  if (history.state?.peek) history.back(); // came back to a sheet that is no longer drawn
  const was = sessionStorage.getItem("peeked");
  sessionStorage.removeItem("peeked");
  if (was && /[?&](sent|later|replied)=/.test(location.search)) scrollTo(0, Number(was));
}
