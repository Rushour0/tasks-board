// A list in the page's own style in place of a native select: every select[data-pick]. The select stays in the form, hidden, holds the
// value and gets the same "change" event. Without this file it is used as it is.
// Everything is found from the page at the moment of the event, so a redrawn or copied list still works.
let made = 0, typed = "", last = 0;
const buttonOf = (pick) => pick.querySelector("[role=combobox]"), listOf = (pick) => pick.querySelector("[role=listbox]");
const selectOf = (pick) => pick.previousElementSibling.matches("select") ? pick.previousElementSibling : pick.previousElementSibling.querySelector("select");
const openPick = () => document.querySelector("[role=combobox][aria-expanded=true]")?.parentElement;
const options = (pick) => [...listOf(pick).children];
const active = (pick) => options(pick).findIndex((o) => o.id === buttonOf(pick).getAttribute("aria-activedescendant"));

function show(pick) { // the button and the marks say what the select holds
  const select = selectOf(pick);
  buttonOf(pick).textContent = select.options[select.selectedIndex]?.text ?? "";
  options(pick).forEach((o, n) => o.setAttribute("aria-selected", n === select.selectedIndex));
}
export function upgrade(root = document) {
  for (const select of root.querySelectorAll("select[data-pick]")) {
    const outer = select.closest("label") ?? select; // a tap inside a label would go to the select
    if (outer.nextElementSibling?.matches(".picker")) continue;
    const id = "pick-" + ++made, name = select.getAttribute("aria-label") ?? "";
    const pick = document.createElement("div"), button = document.createElement("button"), list = document.createElement("div");
    pick.className = "picker";
    button.type = "button";
    for (const [k, v] of Object.entries({ role: "combobox", "aria-haspopup": "listbox", "aria-expanded": "false", "aria-controls": id, "aria-label": name })) button.setAttribute(k, v);
    list.id = id; list.hidden = true;
    list.setAttribute("role", "listbox"); list.setAttribute("aria-label", name); list.tabIndex = -1; list.popover = "manual";
    list.append(...[...select.options].map((o, n) => {
      const item = document.createElement("div");
      item.id = `${id}-${n}`; item.setAttribute("role", "option"); item.textContent = o.text;
      return item;
    }));
    pick.append(button, list);
    outer.after(pick);
    outer.hidden = true;
    show(pick);
  }
}
function point(pick, n) {
  const all = options(pick), item = all[Math.max(0, Math.min(all.length - 1, n))];
  all.forEach((o) => o.classList.toggle("at", o === item));
  buttonOf(pick).setAttribute("aria-activedescendant", item.id);
  const list = item.parentElement; // only the list scrolls, never the page under it
  list.scrollTop = Math.min(item.offsetTop, Math.max(list.scrollTop, item.offsetTop + item.offsetHeight - list.clientHeight));
}
// Under the button, or over it where there is more room, and never past an edge of the screen. The open list is in the browser's top layer,
// so nothing on the page can lie over it or cut it off; its place is given in pixels of the screen, and it moves along with the button.
function place(pick) {
  const list = listOf(pick), r = buttonOf(pick).getBoundingClientRect();
  const bar = document.querySelector(".tabbar"), covered = bar && getComputedStyle(bar).position === "fixed" ? bar.offsetHeight : 0; // the bar at the bottom of a phone
  const height = (window.visualViewport?.height ?? innerHeight) - covered, width = document.documentElement.clientWidth;
  list.style.maxHeight = "";
  list.style.minWidth = r.width + "px";
  const below = height - r.bottom - 12, above = r.top - 12, up = list.scrollHeight > below && above > below;
  list.classList.toggle("up", up);
  list.style.maxHeight = Math.max(52, up ? above : below) + "px";
  const own = pick.closest(".only") ? r.right - list.offsetWidth : r.left; // the filter stands at the right edge of the column
  list.style.left = Math.max(8, Math.min(own, width - 8 - list.offsetWidth)) + "px";
  list.style.top = (up ? r.top - 4 - list.offsetHeight : r.bottom + 4) + "px";
}
function open(pick) {
  const button = buttonOf(pick);
  button.scrollIntoView({ block: "nearest" });
  listOf(pick).hidden = false;
  listOf(pick).showPopover?.();
  button.setAttribute("aria-expanded", "true");
  typed = "";
  place(pick);
  point(pick, selectOf(pick).selectedIndex);
}
function close(pick) {
  if (!listOf(pick).hidden) listOf(pick).hidePopover?.();
  listOf(pick).hidden = true;
  buttonOf(pick).setAttribute("aria-expanded", "false");
  buttonOf(pick).removeAttribute("aria-activedescendant");
}
function choose(pick, n) {
  const select = selectOf(pick), changed = n >= 0 && n !== select.selectedIndex;
  close(pick);
  buttonOf(pick).focus();
  if (!changed) return;
  select.selectedIndex = n;
  show(pick);
  select.dispatchEvent(new Event("change", { bubbles: true }));
}
// Type the start of a name. One letter again and again goes through the names that start with it.
function seek(pick, letter) {
  if (Date.now() - last > 700) typed = "";
  last = Date.now();
  typed += letter.toLowerCase();
  const same = [...typed].every((c) => c === typed[0]), want = same ? typed[0] : typed, from = active(pick) + (same ? 1 : 0);
  const all = options(pick), found = all.map((_, k) => (from + k) % all.length).find((n) => all[n].textContent.toLowerCase().startsWith(want));
  if (found !== undefined) point(pick, found);
}
document.addEventListener("keydown", (e) => {
  if (e.defaultPrevented || e.isComposing || e.ctrlKey || e.metaKey || e.altKey) return;
  const shown = openPick();
  if (shown && e.key === "Escape") { e.preventDefault(); close(shown); return buttonOf(shown).focus(); }
  const pick = e.target.matches?.(".picker>[role=combobox]") ? e.target.parentElement : null;
  if (!pick) return;
  if (pick !== shown) { // closed: single letters stay the page's own keys
    if (["Enter", " ", "ArrowDown", "ArrowUp", "Home", "End"].includes(e.key)) {
      e.preventDefault();
      if (e.repeat) return;
      open(pick);
      if (e.key === "Home") point(pick, 0);
      if (e.key === "End") point(pick, Infinity);
    }
    return;
  }
  if (e.key === "Tab") return close(pick);
  const to = { ArrowDown: active(pick) + 1, ArrowUp: active(pick) - 1, Home: 0, End: Infinity }[e.key];
  if (to !== undefined) { e.preventDefault(); return point(pick, to); }
  if (e.key === "Enter" || (e.key === " " && !(typed && Date.now() - last <= 700))) { e.preventDefault(); if (!e.repeat) choose(pick, active(pick)); return; }
  if (e.key.length === 1) { e.preventDefault(); seek(pick, e.key); }
});
document.addEventListener("keyup", (e) => { if (e.key === " " && e.target.matches?.(".picker>[role=combobox]")) e.preventDefault(); }); // no second press
// A tap: on the button it opens or closes, on a name it chooses, anywhere else it only closes.
document.addEventListener("click", (e) => {
  const shown = openPick(), button = e.target.closest?.(".picker>[role=combobox]"), item = e.target.closest?.(".picker [role=option]");
  if (shown && !shown.contains(e.target)) { e.preventDefault(); e.stopPropagation(); return close(shown); }
  if (button) return shown ? close(shown) : (button.focus(), open(button.parentElement));
  const pick = item?.closest(".picker");
  if (pick) choose(pick, options(pick).indexOf(item));
}, true);
document.addEventListener("mousedown", (e) => { if (e.target.closest?.(".picker [role=listbox]")) e.preventDefault(); }); // focus stays on the button
for (const what of ["resize", "scroll"]) addEventListener(what, () => { const shown = openPick(); if (shown) place(shown); }, { passive: true });
// The page came back from history: show what it was drawn with, not what was picked on the way out.
addEventListener("pageshow", () => {
  for (const pick of document.querySelectorAll(".picker")) {
    const select = selectOf(pick), drawn = [...select.options].findIndex((o) => o.defaultSelected);
    select.selectedIndex = Math.max(0, drawn);
    close(pick);
    show(pick);
  }
});
upgrade();
