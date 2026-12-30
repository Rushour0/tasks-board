// A tap on a row in Tasks opens the task in a sheet over the list, on a wide screen in a panel beside it. The row stays a link:
// without this file, with a long press or with cmd or ctrl held it opens the page.
// An answer goes out from the sheet in the background. The list is drawn again in place, and the next task of the group takes the sheet.
// Chat opens the same sheet from the box for a typed yes (#yes), and it goes on through what else waits for one.
import { wire } from "./box.js";
import { upgrade } from "./pick.js";
import { wear } from "./toast.js";
import * as files from "./files.js";
import { wireMail } from "./mail.js";

const list = document.querySelector(".calm"), main = document.querySelector("main");
const wide = matchMedia("(min-width:1200px)"), still = matchMedia("(prefers-reduced-motion:reduce)");
const ROW = ".lane:not(.rev) a.card:not(.pr)[href^='/t/']"; // a review needs the whole page
const SEE = "#yes a[href^='/t/'], #yes a.yes-more";
const GROUP = list?.matches(".cols") ? "[data-group]" : ".lane.ask, .lane.rep"; // where one task leads to the next: questions, and replies that are awaited
const named = (group) => group.dataset.group ?? group.querySelector("h2").firstChild.data;
const HOLD = 600; // milliseconds in which a tap still belongs to the task before
let sheet = null, scrim = null, off = null, row = null, asked = 0, busy = false, since = -HOLD, pressed = 0;
let opener = null; // in Chat: what was pressed to open it
const released = new Set(); // in Chat: answered in this sheet, whether or not the box has been drawn again
const waiting = () => (document.querySelector("#yes")?.dataset.ids ?? "").split(" ").filter((id) => id && !released.has(id));
const linkTo = (id) => Object.assign(document.createElement("a"), { href: "/t/" + id });
// The one after this one, round to the first again.
const after = (ids, own) => ids.slice(ids.indexOf(own) + 1).concat(ids).find((id) => id !== own);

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
  const home = list ? (row?.isConnected ? row : list) : opener?.isConnected ? opener : document.querySelector("#yes .see") ?? main;
  if (back) home.focus({ preventScroll: true });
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
  // A second tap, or one that began on the task before, does nothing to this one.
  sheet.addEventListener("pointerdown", () => (pressed = performance.now()), true);
  sheet.addEventListener("click", (e) => { if (e.detail && pressed < since + HOLD) { e.preventDefault(); e.stopPropagation(); } }, true);
  sheet.addEventListener("mousedown", (e) => { if (pressed < since + HOLD) e.preventDefault(); }); // nor does it take the focus off its title
  sheet.addEventListener("click", (e) => { const more = e.target.closest(".pk-more"); if (more) { e.preventDefault(); show(linkTo(more.dataset.id), true); } });
  // A pull down on the handle or the head puts it away.
  let from = null, dy = 0;
  sheet.addEventListener("touchstart", (e) => { from = e.touches.length === 1 && !wide.matches && e.target.closest(".pk-grab, .pk-head") ? e.touches[0].clientY : null; dy = 0; }, { passive: true });
  sheet.addEventListener("touchmove", (e) => { if (from === null) return; dy = Math.max(0, e.touches[0].clientY - from); sheet.style.transition = "none"; sheet.style.translate = `0 ${dy}px`; }, { passive: true });
  sheet.addEventListener("touchend", () => { if (from === null) return; from = null; sheet.style.transition = sheet.style.translate = ""; if (dy > 80) leave(); });
}

async function show(link, next = false) {
  const turn = ++asked, href = link.getAttribute("href");
  const r = await fetch(href + "/peek", { cache: "no-store" }).catch(() => null), text = r?.ok ? await r.text().catch(() => null) : null;
  if (turn !== asked) return;
  if (text === null) return next ? leave() : location.assign(href); // offline or signed out: the page says it better
  const fresh = !sheet;
  if (fresh) frame(); else off.abort();
  off = new AbortController();
  row?.classList.remove("peeked");
  (row = link).classList.add("peeked");
  sheet.innerHTML = `<div class="pk-grab" aria-hidden="true"></div>${text}`;
  const project = new URLSearchParams(location.search).get("project");
  for (const form of sheet.querySelectorAll("form[action^='/t/']")) {
    for (const [name, value] of [["from", "all"], ["project", project]]) if (value) form.append(Object.assign(document.createElement("input"), { type: "hidden", name, value }));
  }
  const own = href.slice(3), more = list ? 0 : waiting().filter((id) => id !== own).length;
  if (more) {
    const a = Object.assign(linkTo(after(waiting(), own)), { className: "yes-more pk-more", textContent: `${more} more waiting for a typed yes` });
    a.dataset.id = a.getAttribute("href").slice(3);
    sheet.append(a);
  }
  // A mail: drawn and written on as on its own page. A change by hand draws it again in the sheet.
  wireMail(sheet, { signal: off.signal, again: () => show(row), from: "all" });
  const box = sheet.querySelector("form.answer, form.talk");
  if (box) wire(box, { signal: off.signal, send: () => send(box) });
  // After the box's own turn: with files it holds the form back until they have arrived.
  for (const form of sheet.querySelectorAll("form[action^='/t/']:not([action$='/edit'])")) form.addEventListener("submit", (e) => { if (!e.defaultPrevented) { e.preventDefault(); send(form, e.submitter); } }, { signal: off.signal });
  for (const form of sheet.querySelectorAll("form.yes-box")) form.addEventListener("submit", (e) => { e.preventDefault(); release(form); }, { signal: off.signal });
  history[fresh ? "pushState" : "replaceState"]({ peek: href }, "");
  const at = link.getBoundingClientRect().top;
  modal();
  scrollBy(0, link.getBoundingClientRect().top - at); // a shorter row may take two lines: the one that was tapped stays under the pointer
  if (wide.matches && link.closest(".lanes")) link.scrollIntoView({ block: "nearest", inline: "nearest" }); // the columns got narrower
  if (next) {
    since = performance.now();
    const title = sheet.querySelector("#pk-title");
    title.tabIndex = -1;
    title.focus({ preventScroll: true });
    if (document.querySelector(".toast")) sheet.removeAttribute("aria-modal"); // Undo is outside the sheet, and in reach
  }
  if (!fresh) return;
  sheet.getBoundingClientRect(); // so that it slides in from where it was put
  sheet.classList.add("in");
  scrim.classList.add("in");
  if (!list || !wide.matches) sheet.focus({ preventScroll: true });
}
// What the person hears when it did not go. The words are still in the box.
function trouble(form, text) {
  sheet.querySelector(".error")?.remove();
  const line = Object.assign(document.createElement("p"), { className: "error", textContent: text });
  line.setAttribute("role", "alert");
  form.before(line);
  line.scrollIntoView({ block: "nearest" });
}
// What goes out, one at a time, with every button held until the board has answered.
async function post(url, body) {
  const buttons = [...sheet.querySelectorAll("form button")];
  busy = true;
  buttons.forEach((b) => (b.disabled = true));
  sheet.classList.add("busy");
  const r = await fetch(url, { method: "POST", body, cache: "no-store", signal: AbortSignal.timeout(20_000) }).catch(() => null);
  const text = await r?.text().catch(() => null);
  busy = false;
  buttons.forEach((b) => (b.disabled = false));
  sheet?.classList.remove("busy");
  return [r, text];
}
const parse = (text) => new DOMParser().parseFromString(text, "text/html");
// The typed yes. The board checks the word, the words above it and the version they came from.
async function release(form) {
  if (busy) return;
  const turn = asked, from = row, own = pathOf(from), ids = list ? [] : waiting();
  const [r, text] = await post("/yes", new URLSearchParams(new FormData(form)));
  const mine = turn === asked && sheet;
  if (r?.status === 401) return location.assign(own);
  if (!r?.ok) {
    if (!mine) return location.assign(own); // it did not go, and the sheet that would say so is gone
    let why = "Not sent. Try again.";
    try { why = JSON.parse(text).error; } catch {}
    if (r?.status === 409) await show(from); // it has changed: as it is now
    const at = sheet?.querySelector("form");
    if (at) trouble(at, why);
    return;
  }
  dispatchEvent(new Event("said")); // Chat shows it (app.js)
  if (list) {
    const page = await fetch("/all" + location.search, { cache: "no-store" }).then((a) => a.text()).then(parse).catch(() => null), fresh = page?.querySelector(".calm");
    if (fresh) redraw(page, fresh);
    if (turn === asked && sheet) leave();
    return;
  }
  released.add(own.slice(3));
  if (!mine) return;
  const next = after(ids, own.slice(3));
  if (next && !released.has(next)) show(linkTo(next), true); else leave();
}
const groupOf = (link) => { const group = link.closest(GROUP); return group && named(group); };
const linksIn = (name) => [...list.querySelectorAll(GROUP)].filter((group) => named(group) === name).flatMap((l) => [...l.querySelectorAll("a.card")]).filter((a) => a.matches(ROW));
const pathOf = (link) => link.getAttribute("href");

async function send(form, by) {
  if (busy) return;
  const turn = asked, from = row, own = pathOf(from), group = groupOf(from), before = group ? linksIn(group).map(pathOf) : [], ids = list ? [] : waiting();
  const mine = () => turn === asked && sheet; // nobody closed it or went to another task meanwhile
  const [r, text] = await post(by?.getAttribute("formaction") ?? form.getAttribute("action"), new URLSearchParams(new FormData(form, by)));
  if (r?.status === 401) return location.assign(own);
  const doc = text ? parse(text) : null, fresh = r?.ok && doc.querySelector(".calm");
  if (!fresh) {
    const why = doc?.querySelector("main .error")?.textContent;
    if (!mine()) return location.assign(own); // it did not go, and the sheet that would say so is gone
    if (r?.status === 409) await show(from); // it has changed: as it is now, with the words that were typed
    const at = sheet?.querySelector("form");
    if (at) trouble(form.isConnected ? form : at, why ?? "Not sent. Try again.");
    return;
  }
  // It arrived, so what was kept of it on this device can go.
  if (form.matches(".answer")) {
    const key = new URL(form.action).pathname;
    try { localStorage.removeItem(`spoken:${key}`); localStorage.removeItem(`note:${key}`); } catch {}
    files.clear(key).catch(() => {});
  }
  if (list) redraw(doc, fresh); else { released.add(own.slice(3)); dispatchEvent(new Event("said")); }
  const left = group ? linksIn(group) : [], below = before.slice(before.indexOf(own) + 1);
  const on = list ? null : after(ids, own.slice(3));
  const next = !list ? on && !released.has(on) ? linkTo(on) : null
    : left.find((a) => below.includes(pathOf(a))) ?? left.find((a) => pathOf(a) !== own); // the ones below it, then the ones that were passed over
  const note = doc.querySelector(".toast");
  if (note && (list || note.querySelector("form"))) { // in Chat only the one with Undo: what was sent shows there anyway
    if (group && !next) note.querySelector("span").prepend("All done here. ");
    document.querySelector(".toast")?.remove();
    document.body.append(note);
    wear(note);
  }
  if (!mine()) return;
  if (next) show(next, true); else leave();
}
// The list as the board has it now. What was unfolded stays so, and nothing scrolls. The columns keep their place too.
function redraw(doc, fresh) {
  if (fresh.className !== list.className) return location.reload(); // the other view was chosen meanwhile, in another tab
  const at = scrollY, across = list.querySelector(".lanes")?.scrollLeft, name = (d) => `${d.closest("section")?.querySelector("h2")?.textContent} ${d.querySelector("summary").textContent}`.replace(/\d+/g, "");
  const open = new Set([...list.querySelectorAll("details[open]")].map(name)), lit = row && pathOf(row);
  const typed = new Map([...list.querySelectorAll("form[action] input:not([type=hidden])")].map((e) => [e.form.getAttribute("action") + e.name, e.value]));
  list.replaceChildren(...fresh.childNodes);
  for (const d of list.querySelectorAll("details")) if (open.has(name(d))) d.open = true;
  const lanes = list.querySelector(".lanes");
  if (lanes) { lanes.scrollLeft = across; lanes.dispatchEvent(new Event("scroll")); } // the tabs are new too (app.js)
  for (const e of list.querySelectorAll("form[action] input:not([type=hidden])")) e.value = typed.get(e.form.getAttribute("action") + e.name) || e.value;
  upgrade(list);
  if (sheet && lit && (row = [...list.querySelectorAll("a.card")].find((a) => pathOf(a) === lit) ?? row)) row.classList.add("peeked");
  const mark = document.querySelector(".tabbar a[href='/all']"), now = doc.querySelector(".tabbar a[href='/all']");
  if (mark && now) mark.replaceChildren(...now.childNodes);
  document.title = doc.title;
  const count = Number(document.body.dataset.count = doc.body.dataset.count ?? 0);
  if (navigator.setAppBadge) (count ? navigator.setAppBadge(count) : navigator.clearAppBadge()).catch(() => {});
  scrollTo(0, at);
}
// On a phone it covers the list, so the rest is out of reach. Beside the list, both are in use.
function modal() {
  if (!sheet) return;
  main.inert = !wide.matches;
  sheet.setAttribute("aria-modal", String(!wide.matches));
  document.documentElement.classList.add("peeking");
}

if (list || document.querySelector("#yes")) {
  const home = list ?? main;
  home.tabIndex = -1;
  wide.addEventListener("change", modal);
  document.addEventListener("click", (e) => {
    const link = e.target.closest(list ? ROW : SEE);
    if (!link || e.defaultPrevented || e.button || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
    e.preventDefault();
    if (list) return show(link);
    opener = link;
    if (!sheet) released.clear();
    const more = link.matches(".yes-more");
    show(more ? linkTo(waiting()[1]) : link);
  });
  // Beside the list, the panel follows the arrows.
  list?.addEventListener("focusin", (e) => { if (sheet && wide.matches && e.target !== row && e.target.matches(ROW)) show(e.target); });
  // On the document, so it has its turn before the page's own Esc (keys.js), which would leave the list.
  document.addEventListener("keydown", (e) => {
    if (e.key !== "Escape" || !sheet || e.defaultPrevented || e.target.matches("textarea, input") || document.querySelector("dialog[open], [aria-expanded=true]")) return;
    e.preventDefault();
    leave();
  });
  addEventListener("popstate", () => { if (!history.state?.peek) close(); });
  addEventListener("pageshow", (e) => { if (e.persisted && sheet) leave(); });
  if (history.state?.peek) history.back(); // came back to a sheet that is no longer drawn
}
