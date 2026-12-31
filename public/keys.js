// The keyboard: single keys for what a tap does, and focus that stays on its row when the board redraws. Pages work without this file.
// It listens on the window, so every other key handler on the page has had its turn: one that used a key says so (defaultPrevented).
const $ = (s) => document.querySelector(s), $$ = (s) => [...document.querySelectorAll(s)];
const PAGES = [[["h"], "/", "Home"], [["t", "e"], "/all", "Tasks"], [["c"], "/chat", "Chat"]];
const MOVES = { ArrowDown: 1, j: 1, ArrowUp: -1, k: -1 }, SIDES = { ArrowRight: 1, ArrowLeft: -1 };

const CHOICE = "input[type=radio], input[type=checkbox]"; // takes arrows, never letters
const typing = (e) => !!e?.closest?.(`input:not(${CHOICE.replaceAll("input", "")}), textarea, select`) || !!e?.isContentEditable;
const shown = (e) => {
  if (!e.checkVisibility({ visibilityProperty: true })) return false;
  const r = e.getBoundingClientRect(), middle = r.left + r.width / 2; // a view or a list that is swiped away is not on show
  return r.width > 0 && middle > 0 && middle < innerWidth;
};
// What the up and down arrows move through. Unfolded sessions lie over the page, so then it is that list.
const rows = () => $$($("details.machines[open]") ? "details.machines summary, details.machines li>a" : ".news a[href], .news button, .views a[href], main>.yes>a[href], main>a.yes-more, .lane .card, .lane .yes>a, .lane summary, .machines li>a, .machines summary, .learn>a, .check>summary, .check.bad a[href], .check.bad button").filter((e) => shown(e) && !e.closest("[inert]")); // the list under an open sheet does not move
// Only the answers of a question: never the box for a typed yes, and never its Send button.
const answers = () => $$("form.answer button.opt[name=choice]").slice(0, 6);
// The box to write in, with its voice and file buttons: a message, or the person's own answer. Nothing here sends it.
const own = (what) => $("form.talk .own, form.answer .own, form.mail-say .own")?.querySelector(what);
const voice = () => { const b = own(".mic"); return b?.checkVisibility() ? b : null; };
const upload = () => (own(".clip:not([hidden])") ? own(".pick-file") : null);
const scrollsSideways = (e) => { for (; e && e !== document.body; e = e.parentElement) if (e.scrollWidth > e.clientWidth + 1 && /auto|scroll/.test(getComputedStyle(e).overflowX) && !e.matches(".views, .lanes")) return true; return false; };

// Tasks and Chat have no Back: there Esc goes home.
const up = () => location.pathname !== "/" && !!$(".tabbar");

// ---- the list of keys ----
let sheet;
function keyList() {
  const here = location.pathname, out = [], n = answers().length, place = $(".from");
  const add = (keys, what) => out.push([keys, what]);
  if (n) add([n > 1 ? `1 to ${n}` : "1"], "Answer");
  if (place && (place.dataset.prev || place.dataset.next)) add(["←", "→"], `Previous or next ${$("form.answer") ? "question" : "task"}`);
  if ($(".views")) add(["←", "→"], "Change view");
  if (rows().length) { add(["↑", "↓", "k", "j"], "Move"); add(["Enter"], "Open"); }
  add(["/"], $("form.talk textarea") ? "Write a message" : own("textarea") ? "Write your own answer" : "Go to Chat");
  if ($("nav a.find")) add(["f"], "Find a task");
  if (voice()) add(["v"], "Speak, and stop");
  if (upload()) add(["u"], "Add a picture or file");
  if (own("textarea")) add([/Mac|iPhone|iPad/.test(navigator.platform) ? "⌘⇧Enter" : "Ctrl+Shift+Enter"], "Send, do this first");
  for (const [keys, path, name] of PAGES) if (here !== path) add(keys, name);
  if ($("nav a.back") || up()) add(["Esc"], "Close, or go back"); else if ($("details.machines, .toast")) add(["Esc"], "Close");
  add(["?"], "This list");
  return out;
}
function openList() {
  const from = document.activeElement, make = (tag, text) => { const n = document.createElement(tag); if (text) n.textContent = text; return n; };
  sheet = make("dialog"); sheet.className = "sheet keys"; sheet.setAttribute("aria-label", "Keys");
  const close = make("button", "Close"), list = make("dl");
  close.type = "button"; close.onclick = () => sheet.close();
  for (const [keys, what] of keyList()) { const dt = make("dt"); dt.append(...keys.map((k) => make("kbd", k))); list.append(dt, make("dd", what)); }
  sheet.append(close, make("h2", "Keys"), list);
  sheet.addEventListener("click", (e) => { // a tap beside the list
    const r = sheet.getBoundingClientRect();
    if (e.target === sheet && (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom)) sheet.close();
  });
  sheet.addEventListener("close", () => { sheet.remove(); if (from?.isConnected && from !== document.body) from.focus({ preventScroll: true }); });
  document.body.append(sheet);
  sheet.showModal();
}

// ---- the keys ----
const opened = performance.now();
let going = null; // the home view a key is on its way to
function press(e) {
  if (e.defaultPrevented || e.isComposing || e.ctrlKey || e.metaKey || e.altKey || $("form[action='/login']")) return;
  const key = !e.shiftKey && e.key.length === 1 ? e.key.toLowerCase() : e.key;
  if (e.shiftKey && (key.length > 1 || /[a-z]/i.test(key))) return; // some keyboards need Shift for / ? and digits
  if (e.repeat && !(key in MOVES)) return;
  const at = document.activeElement;
  if (typing(at) || typing(e.target)) {
    if (key === "Escape" && !$("dialog[open]")) at.blur(); // out of the box, so the keys work again; the next one goes back
    return;
  }
  if (at?.matches(CHOICE) && key.startsWith("Arrow")) return;
  if (key === "?" && sheet?.open) { e.preventDefault(); return sheet.close(); }
  // Whatever is open takes Esc itself; every other key waits until it is closed.
  if ($("dialog[open], [role=combobox][aria-expanded=true]")) return;

  if (key === "?") { e.preventDefault(); return openList(); }
  if (key === "Escape") { const back = $("nav a.back"); if (back) { e.preventDefault(); back.click(); } else if (up()) location.assign("/"); return; }
  if (key === "/") {
    const box = own("textarea");
    e.preventDefault();
    return box ? box.focus() : location.assign("/chat");
  }
  if (key === "f") { const find = $("nav a.find"); if (find) { e.preventDefault(); find.click(); } return; }
  if (key === "v" || key === "u") { const on = key === "v" ? voice() : upload(); if (on) { e.preventDefault(); on.click(); } return; }
  const to = PAGES.find(([keys]) => keys.includes(key))?.[1];
  if (to) { if (location.pathname !== to) location.assign(to); return; }
  if (/^[1-6]$/.test(key)) {
    const button = answers()[key - 1];
    // A question that opened by itself holds its answers for a moment (see .hold in pages.js). A key waits like a finger.
    if (performance.now() - opened < 700) return; // a digit pressed twice may not answer the next question, which nobody has read yet
    if (!button || getComputedStyle(button).pointerEvents === "none") return;
    e.preventDefault();
    button.click();
    return;
  }
  if (key in SIDES) {
    if (at?.closest("video") || scrollsSideways(at)) return;
    const views = $(".views"), place = $(".from");
    if (views) {
      const dots = $$(".dots a");
      const n = (going && performance.now() - going.at < 600 ? going.n : dots.findIndex((d) => d.hasAttribute("aria-current"))) + SIDES[key];
      e.preventDefault();
      if (!dots[n]) return;
      going = { n, at: performance.now() };
      if (views.contains(at)) at.blur(); // Enter must not open a row that left the screen
      dots[n].click();
    } else if (place) {
      const url = key === "ArrowRight" ? place.dataset.next : place.dataset.prev;
      if (url) { e.preventDefault(); location.replace(url); } // like a swipe: Back still leads to the list
    }
    return;
  }
  if (key in MOVES) {
    // With nothing focused the arrows start at the first row in view: a link may have opened the page halfway down the list.
    const list = rows(), i = list.indexOf(at), row = i < 0 ? (scrollY && list.find((r) => r.getBoundingClientRect().top >= 40)) || list[0] : list[i + MOVES[key]];
    if (!row) return; // past the end the arrow scrolls the page, as usual
    e.preventDefault();
    row.focus({ preventScroll: true, focusVisible: true });
    row.scrollIntoView({ block: "nearest", inline: "nearest" });
  }
}
addEventListener("keydown", press);

// ---- the keys on the buttons ----
// Where there is a mouse, each button says its key: to a screen reader, and in small quiet letters (pages.js, [data-hint]). The letter is
// drawn over the button, so nothing moves or changes its size, and it is left out where the button's own words need the room. While you
// write, or a list is open, the letters are away: the keys do nothing then. ? opens the whole list. A phone gets none of this.
const ROOM = 26; // px a letter needs at the right edge of an answer
function fits(b) {
  const r = document.createRange(), box = b.getBoundingClientRect(), middle = (box.top + box.bottom) / 2, words = document.createTreeWalker(b, NodeFilter.SHOW_TEXT), lines = [];
  while (words.nextNode()) { r.selectNodeContents(words.currentNode); lines.push(...r.getClientRects()); }
  return lines.every((t) => t.right <= box.right - ROOM || t.bottom < middle - 7 || t.top > middle + 7);
}
function tell() {
  const on = (e, name, letter) => {
    if (!e) return;
    if (e.getAttribute("aria-keyshortcuts") !== name) e.setAttribute("aria-keyshortcuts", name);
    if (!letter) e.removeAttribute("data-hint"); else if (e.dataset.hint !== letter) e.dataset.hint = letter;
  };
  answers().forEach((b, n) => on(b, String(n + 1), fits(b) ? String(n + 1) : ""));
  on($(".tabbar a[href='/']"), "H", "h");
  on($("nav a[href='/all']:not(.back)"), "T E", "t");
  on($(".tabbar a[href='/chat']"), "C", "c");
  on($("nav a.go"), "C");
  on($("nav a.find"), "F", "f");
  on($("nav a.back"), "Escape", "esc");
  const box = own("textarea"), place = box?.closest(".own");
  on(box, "/"); on(own(".mic"), "V", "v"); on(own(".clip"), "U", "u"); on(own(".first"), "Meta+Shift+Enter Control+Shift+Enter");
  if (!place) return;
  place.dataset.hint = "/"; // a box to write in can draw nothing over itself
  place.style.setProperty("--key-at", `${Math.round(place.getBoundingClientRect().right - box.getBoundingClientRect().right + 12)}px`);
}
if (matchMedia("(hover: hover) and (pointer: fine)").matches) {
  tell();
  let due = 0;
  const soon = () => { due ||= requestAnimationFrame(() => { due = 0; tell(); }); };
  new MutationObserver(soon).observe(document.body, { childList: true, subtree: true, attributeFilter: ["hidden"] });
  addEventListener("resize", soon);
}

// ---- focus stays put ----
// A thing is known by its link, else its id, else its name. Buttons are never given focus: one press could send something.
function markOf(e) {
  if (!e || e === document.body || e.matches("button")) return null;
  if (e.matches("a[href]")) return { by: "href", value: e.getAttribute("href") };
  if (e.matches("summary")) return { by: "summary", value: e.parentElement.className };
  return e.id ? { by: "id", value: e.id } : e.name ? { by: "name", value: e.name } : null;
}
const alike = (m) => $$("a[href], summary, input, textarea, select").filter((e) => { const o = markOf(e); return o?.by === m.by && o.value === m.value; });
function find(m, nth) {
  const list = alike(m), e = list[nth] ?? list[0];
  e?.focus({ preventScroll: true });
}
// Around a change to a part of the page.
export function keep(change) {
  const at = document.activeElement, m = markOf(at), nth = m ? alike(m).indexOf(at) : 0;
  change();
  if (m && !at.isConnected) find(m, nth);
}
// Around a reload the board does by itself: leave() before it, restore() once the new page is laid out. Only keyboard focus is kept.
export function leave() {
  const at = document.activeElement, m = markOf(at);
  if (m && at.matches(":focus-visible")) try { sessionStorage.setItem("focus", JSON.stringify({ ...m, nth: alike(m).indexOf(at), path: location.pathname, at: Date.now() })); } catch {}
}
export function restore() {
  let m;
  try { m = JSON.parse(sessionStorage.getItem("focus")); sessionStorage.removeItem("focus"); } catch {}
  if (m && m.path === location.pathname && Date.now() - m.at < 10_000) find(m, m.nth);
}
