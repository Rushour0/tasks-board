// The page of a mail or message that waits: the frame as high as its words, a tap on a link or a line, a change by hand, and the one
// box at the bottom. The frame runs no scripts, so all of this is done from outside it: a clear sheet on top takes the taps and asks
// the frame what stands there. Without this file the box still sends, and the board decides what was typed.
import { voice } from "./voice.js";

const YES = /^\s*yes[.!]?\s*$/i;
const NOT_THIS_LINE = 422;
const el = (tag, props = {}, ...inside) => { const n = Object.assign(document.createElement(tag), props); n.append(...inside); return n; };

export function wireMail(root, { signal, again = null, from = "" } = {}) {
  const mail = root.querySelector(".mail");
  if (!mail) return;
  // Everything listened to outside the mail goes with it, when it is drawn again or the sheet closes.
  const life = new AbortController(), at = { signal: life.signal };
  signal?.addEventListener("abort", () => life.abort());
  const frame = mail.querySelector("iframe"), wrap = frame.parentElement, bar = mail.querySelector(".mbar");
  const form = bar?.querySelector("form.mail-say"), box = form?.elements.note, main = form?.querySelector(".send"), edits = bar?.querySelector(".medit");
  let open = null; // the box over a line, while a change is typed

  // ---- as high as what is in it, and nothing sideways: a wide table is drawn smaller ----
  const doc = () => frame.contentDocument?.getElementById("m")?.ownerDocument;
  function fit() {
    const d = doc(), m = d?.getElementById("m");
    if (!m || !frame.clientWidth) return;
    d.documentElement.style.overflow = d.body.style.overflow = "hidden";
    m.style.width = m.style.transform = "";
    const width = frame.clientWidth, need = m.scrollWidth;
    if (need > width + 1) Object.assign(m.style, { width: need + "px", transform: `scale(${width / need})`, transformOrigin: "0 0" });
    frame.style.height = Math.ceil(m.getBoundingClientRect().height) + "px";
  }
  const sheet = el("div", { className: "mtap" });
  wrap.append(sheet);
  const ready = () => { fit(); for (const img of doc()?.images ?? []) if (!img.complete) setTimeout(fit, 400); };
  frame.addEventListener("load", ready, at);
  ready();
  addEventListener("resize", fit, at);
  for (const ms of [60, 400, 1500]) setTimeout(fit, ms); // fonts and pictures arrive when they arrive

  // ---- the bar, for a change or a link ----
  const button = (text, onclick, className = "") => el("button", { type: "button", textContent: text, onclick, className });
  function panel(...inside) {
    edits.replaceChildren(...inside);
    edits.hidden = !inside.length;
    form.hidden = Boolean(inside.length);
  }
  function shut() {
    if (!open) return panel();
    open.box.remove();
    if (open.room) { open.room.style.cssText = open.style; fit(); }
    if (open.field) open.field.hidden = false;
    open = null;
    panel();
  }
  async function save() {
    const { box: typed, what } = open, text = typed.value;
    const r = await fetch(`/t/${mail.dataset.id}/edit`, { method: "POST", body: new URLSearchParams({ do: "edit", version: mail.dataset.version, ...what, text }) }).catch(() => null);
    if (r?.ok) return redraw(r);
    const why = r && new DOMParser().parseFromString(await r.text().catch(() => ""), "text/html").querySelector(".error, .mw[role=alert]")?.textContent;
    if (r?.status === NOT_THIS_LINE) {
      shut();
      box.value = `Change "${typed.defaultValue}" to "${text}"`;
      box.dispatchEvent(new Event("input"));
      told(why);
      return box.focus();
    }
    edits.querySelector("p")?.remove();
    edits.prepend(el("p", { role: "alert", textContent: why ?? "Not saved. Try again." }));
  }
  function told(words) {
    bar.querySelector(":scope>.error")?.remove();
    bar.prepend(el("p", { className: "error", role: "alert", textContent: words }));
  }
  function edit(what, text, place) {
    shut();
    const typed = el("textarea", { className: "mbox", value: text, defaultValue: text, maxLength: 4000, ariaLabel: "Change these words", rows: 1 });
    open = { box: typed, what, was: text, field: what.field ? place : null };
    if (what.field) { place.hidden = true; place.after(typed); }
    else {
      const r = place.getBoundingClientRect(), style = place.style.cssText;
      Object.assign(typed.style, { top: Math.max(0, r.top - 10) + "px", minHeight: r.height + 20 + "px" });
      wrap.append(typed);
      // The words under it move down, so that the box hides none of them.
      const room = () => { Object.assign(place.style, { display: "block", boxSizing: "border-box", minHeight: typed.offsetHeight - 14 + "px" }); fit(); };
      Object.assign(open, { room: place, style });
      typed.addEventListener("input", room);
      room();
    }
    panel(button("Cancel", shut), button("Save", save, "go"));
    typed.focus({ preventScroll: true });
    typed.setSelectionRange(text.length, text.length);
    typed.scrollIntoView({ block: "nearest" });
  }
  // The answer is the whole page: only the mail on it is taken, so the page does not move.
  async function redraw(r) {
    if (again) return again();
    const fresh = new DOMParser().parseFromString(await r.text(), "text/html").querySelector(".mail");
    if (!fresh) return location.reload();
    const y = scrollY;
    life.abort();
    mail.replaceWith(fresh);
    wireMail(document, { signal, from });
    scrollTo(0, y);
  }

  // ---- a tap on the message ----
  sheet.addEventListener("click", (e) => {
    const r = frame.getBoundingClientRect(), d = doc(), hit = d?.elementFromPoint(e.clientX - r.left, e.clientY - r.top);
    const link = hit?.closest("a[data-href]"), block = hit?.closest("[data-t]");
    const change = block && edits ? () => edit({ block: block.dataset.b }, block.dataset.t, block) : null;
    if (link) return show(link, change);
    if (open) return;
    if (change) change();
  });
  // A link says where it goes before it goes there.
  function show(link, change) {
    const href = link.dataset.href, go = el("a", { href, target: "_blank", rel: "noopener noreferrer", textContent: "Open", className: "go" });
    let box = edits;
    if (!box) { wrap.parentElement.querySelector(".mlink")?.remove(); box = el("div", { className: "mbar mlink" }, el("div", { className: "medit" })); mail.append(box); box = box.firstChild; }
    const close = () => (edits ? panel() : box.parentElement.remove());
    const inside = [el("p", { textContent: href }), button("Close", close), ...(change ? [button("Change words", change)] : []), go];
    if (edits) { shut(); panel(...inside); } else box.replaceChildren(...inside);
  }
  for (const field of edits ? mail.querySelectorAll(".mf") : []) {
    Object.assign(field, { tabIndex: 0, role: "button" });
    const go = () => edit({ field: field.dataset.f }, field.dataset.t, field);
    field.addEventListener("click", go, at);
    field.addEventListener("keydown", (e) => (e.key === "Enter" || e.key === " ") && (e.preventDefault(), go()), at);
  }
  mail.querySelector("form.mban[action$='/edit']")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const r = await fetch(e.target.action, { method: "POST", body: new URLSearchParams({ do: "undo", version: mail.dataset.version }) }).catch(() => null);
    if (r?.ok) return redraw(r);
    told("Not undone. Load the page again.");
  }, at);
  if (!form) return;

  // ---- the one box ----
  if (from) form.append(el("input", { type: "hidden", name: "from", value: from }));
  const speech = voice(form, life.signal), plus = form.querySelector(".mplus"), mic = form.querySelector(".mic"), row = box.parentElement;
  const key = "note:" + form.getAttribute("action");
  try { box.value ||= sessionStorage.getItem(key) ?? ""; } catch {}
  function label() {
    const live = row.classList.contains("live"), text = box.value.trim(), send = YES.test(text) && !form.elements.spoken.value;
    main.textContent = live ? "Stop" : !text || send ? "Send" : "Change";
    main.disabled = !live && !text;
    main.classList.toggle("change", live || Boolean(text && !send));
  }
  box.addEventListener("input", () => { try { sessionStorage.setItem(key, box.value); } catch {} bar.querySelector(":scope>.error")?.remove(); label(); }, at);
  box.addEventListener("put", label, at);
  new MutationObserver(label).observe(row, { attributes: true, attributeFilter: ["class"] });
  main.addEventListener("click", (e) => { if (row.classList.contains("live")) { e.preventDefault(); mic.click(); } }, at);
  mic.addEventListener("click", () => (plus.open = false), at);
  form.addEventListener("submit", (e) => {
    if (e.submitter === main && !box.value.trim()) return e.preventDefault();
    speech.begin();
    try { sessionStorage.removeItem(key); } catch {}
  }, at);
  // A keyboard sends with Enter, as in every other box here. The board still takes only the typed yes.
  box.addEventListener("keydown", (e) => {
    if (e.key !== "Enter" || e.shiftKey || e.isComposing || !matchMedia("(pointer:fine)").matches) return;
    e.preventDefault();
    if (!e.repeat && box.value.trim()) form.requestSubmit(main);
  }, at);
  document.addEventListener("click", (e) => { if (plus.open && e.target.isConnected && !plus.contains(e.target)) plus.open = false; }, at);
  document.addEventListener("keydown", (e) => { if (e.key !== "Escape") return; if (open || !edits.hidden) { e.preventDefault(); e.stopPropagation(); shut(); } else if (plus.open) { e.preventDefault(); plus.open = false; } }, { capture: true, signal: life.signal });
  label();
}

// On the message's own page. peek.js calls wireMail() for the one in the sheet.
if (document.querySelector("main>.mail")) wireMail(document);
