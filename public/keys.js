// The keyboard: single keys for what a tap does, and focus that stays on its row when the board redraws. Pages work without this file.
// It listens on the window, so every other key handler on the page has had its turn: one that used a key says so (defaultPrevented).
const $ = (s) => document.querySelector(s), $$ = (s) => [...document.querySelectorAll(s)];
const PAGES = { h: ["/", "Home"], e: ["/all", "Tasks"], c: ["/chat", "Chat"] };
const MOVES = { ArrowDown: 1, j: 1, ArrowUp: -1, k: -1 }, SIDES = { ArrowRight: 1, ArrowLeft: -1 };

const CHOICE = "input[type=radio], input[type=checkbox]"; // takes arrows, never letters
const typing = (e) => !!e?.closest?.(`input:not(${CHOICE.replaceAll("input", "")}), textarea, select`) || !!e?.isContentEditable;
const shown = (e) => {
  if (!e.checkVisibility({ visibilityProperty: true })) return false;
  const r = e.getBoundingClientRect(), middle = r.left + r.width / 2; // a view or a list that is swiped away is not on show
  return r.width > 0 && middle > 0 && middle < innerWidth;
};
// What the up and down arrows move through.
const rows = () => $$(".views a[href], main>.yes>a[href], main>a.yes-more, .lane .card, .lane .yes>a, .lane summary, .machines li>a, .machines summary, .check>summary, .check.bad a[href]").filter((e) => shown(e) && !e.closest("[inert]")); // the list under an open sheet does not move
// Only the answers of a question: never the box for a typed yes, and never its Send button.
const answers = () => $$("form.answer button.opt[name=choice]").slice(0, 6);
// The box to write in, with its voice and file buttons: a message, or the person's own answer. Nothing here sends it.
const own = (what) => $("form.talk .own, form.answer .own")?.querySelector(what);
// The box can be folded away (the answer bar). A key that needs it unfolds it first.
const voice = () => { const b = own(".mic"); return b && !b.hidden && getComputedStyle(b).display !== "none" ? b : null; };
const unfold = (e) => { for (let d = e.closest("details"); d; d = d.parentElement.closest("details")) d.open = true; };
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
  if (voice()) add(["v"], "Speak, and stop");
  if (upload()) add(["u"], "Add a picture or file");
  for (const [key, [path, name]] of Object.entries(PAGES)) if (here !== path) add([key], name);
  if ($("nav a.back") || up()) add(["Esc"], "Close, or go back"); else if ($(".toast")) add(["Esc"], "Close");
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
    return box ? (unfold(box), box.focus()) : location.assign("/chat");
  }
  if (key === "v" || key === "u") { const on = key === "v" ? voice() : upload(); if (on) { e.preventDefault(); unfold(own("textarea")); on.click(); } return; }
  if (PAGES[key]) { if (location.pathname !== PAGES[key][0]) location.assign(PAGES[key][0]); return; }
  if (/^[1-6]$/.test(key)) {
    const button = answers()[key - 1];
    // A question that opened by itself holds its answers for a moment (see .hold in pages.js). A key waits like a finger.
    if (performance.now() - opened < 700) return; // a digit pressed twice may not answer the next question, which nobody has read yet
    if (!button || getComputedStyle(button).pointerEvents === "none") return;
    e.preventDefault();
    if (button.checkVisibility()) button.click(); else unfold(button); // never an answer that is not on show: the first press only opens them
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

// ---- the keys, in small boxes on what they press ----
// Only with a mouse: a phone gets none of this, and no room is kept for it. A screen reader hears aria-keyshortcuts instead of the box.
function boxes() {
  const box = (k) => { const n = document.createElement("kbd"); n.className = "key"; n.textContent = k; n.setAttribute("aria-hidden", "true"); return n; };
  const put = (on, key, name = key) => { if (!on) return; on.setAttribute("aria-keyshortcuts", name); on.append(box(key)); };
  const press = (key, go) => { const b = document.createElement("button"); b.type = "button"; b.className = "step"; b.tabIndex = -1; b.setAttribute("aria-hidden", "true"); b.append(box(key)); b.onclick = go; return b; };
  answers().forEach((b, n) => put(b, String(n + 1)));
  put($(".tabbar a[href='/']"), "h", "H");
  put($("nav a[href='/all']:not(.back)"), "e", "E");
  put($(".tabbar a[href='/chat']"), "c", "C");
  put($("nav a.go"), "c", "C");
  put($("nav a.back"), "Esc", "Escape");
  const write = own("textarea"), dots = $(".dots"), place = $(".from"), right = $("nav .right");
  if (write) { write.setAttribute("aria-keyshortcuts", "/"); write.after(box("/")); }
  put(own(".mic"), "v", "V"); put(own(".clip"), "u", "U");
  const side = (by) => () => dispatchEvent(new KeyboardEvent("keydown", { key: by, cancelable: true }));
  if (dots) { dots.prepend(press("←", side("ArrowLeft"))); dots.append(press("→", side("ArrowRight"))); }
  if (place && (place.dataset.prev || place.dataset.next)) {
    const both = document.createElement("span"); both.className = "sides";
    for (const [to, key, by] of [["prev", "←", "ArrowLeft"], ["next", "→", "ArrowRight"]]) if (place.dataset[to]) both.append(press(key, side(by)));
    place.append(both);
  }
  if (right && !$("form[action='/login']")) {
    const b = document.createElement("button");
    b.type = "button"; b.className = "all-keys"; b.setAttribute("aria-keyshortcuts", "?"); b.append(box("?"), "Keys"); b.onclick = openList;
    right.append(b);
  }
}
if (matchMedia("(hover: hover) and (pointer: fine)").matches) boxes();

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
