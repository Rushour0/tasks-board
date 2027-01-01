import * as outbox from "./outbox.js";
import { replies } from "./reply.js";
import * as files from "./files.js";
import { wire } from "./box.js";
import "./peek.js";
import "./find.js";
import "./mail.js";
import "./marks.js";
import { watch } from "./bell.js";
import "./pick.js";
import "./toast.js";
import "./checks.js";
import "./numbers.js";
import "./start.js";
import { save } from "./copy.js";
import { keep, leave, restore } from "./keys.js";

// Answering works without this file. It adds notifications, the app badge and a refresh when the list is empty.
const bell = document.querySelector("#bell");
const help = document.querySelector("#bell-help");
const say = (t) => { help.textContent = t; help.hidden = !t; };
const count = Number(document.body.dataset.count ?? 0);
if (navigator.setAppBadge && "count" in document.body.dataset) (count ? navigator.setAppBadge(count) : navigator.clearAppBadge()).catch(() => {});

// Back on a task, the usage page or the checks page goes to the list the person came from. Without this file it goes to the page it was drawn with.
try {
  const link = document.querySelector("nav .back"), task = document.querySelector(".from"), usage = /^\/(usage|checks|learned|numbers|version)$/.test(location.pathname);
  if (location.pathname === "/" || (!task && !usage)) sessionStorage.setItem("list", location.pathname + (new URLSearchParams(location.search).get("project") ? location.search : ""));
  else if (link) {
    const last = document.referrer && new URL(document.referrer), list = sessionStorage.getItem("list");
    if (usage && last?.origin === location.origin && last.pathname.startsWith("/t/")) link.href = last.pathname;
    else if (list && !(list === "/" && document.querySelector("form.answer"))) link.href = list; // home would show the same question again
  }
} catch {}

// A tapped popup leaves its page here (sw.js). Whichever page comes to the front goes there, once.
async function follow() {
  if (document.visibilityState !== "visible" || !window.caches) return;
  const box = await caches.open("popups");
  const go = await (await box.match("/go"))?.json();
  if (!go || !(await box.delete("/go")) || Date.now() - go.at > 60_000) return; // only one page gets to delete it
  if (new URL(go.url).origin === location.origin && go.url !== location.href) location.assign(go.url);
}
const tapped = () => follow().catch(() => {});
navigator.serviceWorker?.addEventListener("message", (e) => e.data === "go" && tapped());
document.addEventListener("visibilitychange", tapped);
addEventListener("pageshow", tapped);

if (document.body.dataset.empty) {
  const typing = () => !!document.querySelector("form.with, dialog.find[open]") || [...document.querySelectorAll("textarea")].some((t) => t.value || t.readOnly || t === document.activeElement); // "with": files are on the box
  const idle = () => document.visibilityState === "visible" && !typing();
  // The home page shows the first open question, if there is one. "sent" keeps the Undo of the last answer.
  let going = false; // coming back to the page asks twice (shown, and something new): one reload is enough
  const fresh = () => {
    const query = new URLSearchParams(location.search), kept = document.querySelector(".toast") && ["sent", "gone"].find((k) => query.get(k));
    if (going || !idle()) return;
    going = true;
    leave(); // the same row gets the focus again on the new page
    location.replace("/?arrived=1" + (kept ? `&${kept}=${encodeURIComponent(query.get(kept))}` : ""));
  };
  // For a push that never came. Not at once after the last time: a busy hour must not make the page flicker.
  let due;
  const redraw = () => { due = idle() ? null : setTimeout(redraw, 10_000); if (!due) fresh(); }; // while someone types, it waits
  addEventListener("news", () => (due ??= setTimeout(redraw, Math.max(0, 10_000 - performance.now()))));
  setInterval(fresh, 600_000);
  document.addEventListener("visibilitychange", fresh);
  navigator.serviceWorker?.addEventListener("message", (e) => {
    if (e.data === "idle?") e.ports[0].postMessage(idle());
    if (e.data === "question") fresh();
  });
}
// A question on screen needs no popup.
const onScreen = document.querySelector("form.answer") && document.querySelector(".from")?.dataset.id;
if (onScreen) {
  const clear = async () => {
    if (document.visibilityState !== "visible") return;
    const reg = await navigator.serviceWorker?.getRegistration();
    for (const n of (await reg?.getNotifications({ tag: "q-" + onScreen })) ?? []) n.close();
  };
  const soon = () => clear().catch(() => {});
  soon();
  document.addEventListener("visibilitychange", soon);
}

const chatting = document.body.classList.contains("chat");
const talk = document.querySelector("form.talk"), own = talk ?? document.querySelector("form.answer");
const answered = new URLSearchParams(location.search).get("sent");
if (answered) try { localStorage.removeItem(`spoken:/t/${answered}/answer`); localStorage.removeItem(`note:/t/${answered}/answer`); } catch {} // it arrived, so its drafts can go
const arrived = answered ? files.clear(`/t/${answered}/answer`) : null;
const { speech, tray, take, ready } = own ? wire(own, { after: arrived, chatting }) : {};
// A message that did not get through is not forgotten on the other pages.
if (!chatting && outbox.stale()) {
  const link = document.querySelector("nav .go, .tabbar a[href='/chat']");
  if (link) { (link.querySelector("span") ?? link.childNodes[1]).textContent = "Not sent"; link.classList.add("off"); }
  else { say("A message was not sent. "); const a = Object.assign(document.createElement("a"), { href: "/chat", textContent: "Open Chat" }); help.append(a); }
}

// Chat: what the board knows, then what is still on its way. New messages are fetched while someone is looking.
if (chatting) {
  const down = () => scrollTo(0, document.body.scrollHeight);
  const box = talk.elements.text, log = document.querySelector("#log");
  let known = [...log.children].map((n) => n.cloneNode(true)), waiting = log.dataset.waiting;
  const make = (tag, className, ...inside) => { const n = document.createElement(tag); n.className = className; n.append(...inside); return n; };
  const reply = replies(log, talk, speech.say);
  const clone = (from) => document.querySelector(from).cloneNode(true);
  function bubble(m) { // the same as chatLog() draws it, so nothing moves when the board's own takes its place
    const n = make("div", "msg you");
    n.dataset.cid = m.cid;
    if (m.about) { const a = make("a", "ref", m.title); a.setAttribute("href", "/t/" + m.about); n.append(a); }
    if (m.quote) n.append(reply.draw(m.quote));
    if (m.first) n.append(make("span", "ref", clone(".first .i"), "First"));
    if (m.spoken) n.append(make("span", "ref", clone(".mic .i"), "Spoken"));
    if (m.files) n.append(files.drawFiles(m.files, !m.text));
    m.text.split("\n").forEach((t, k) => n.append(...(k ? [document.createElement("br")] : []), ...(t ? [t] : [])));
    return n;
  }
  const button = (text, what) => { const b = make("button", "", text); b.type = "button"; b.dataset.do = what; return b; };
  // A message the board has leaves the chat's list at once, and the outbox only after its files are off this device: leaving the
  // page in between must not turn them back into a draft.
  const left = new Set(), pending = () => outbox.list().filter((m) => !left.has(m.cid));
  function arrivedAll(which) {
    const going = pending().filter(which);
    going.forEach((m) => left.add(m.cid));
    const used = new Set(pending().flatMap((m) => m.files ?? []).map((f) => f.id));
    const ids = going.flatMap((m) => m.files ?? []).map((f) => f.id).filter((id) => !used.has(id) && !tray.keeps(id));
    const off = () => outbox.drop((m) => left.has(m.cid));
    if (ids.length) files.forget(ids).then(off); else off();
  }
  function draw() {
    if (reply.touched()) return setTimeout(draw, 300);
    const there = new Set(known.map((n) => n.dataset?.cid).filter(Boolean));
    arrivedAll((m) => there.has(m.cid));
    const own = pending(), cold = own.flatMap((m) => m.files ?? []).map((f) => f.id).filter((id) => files.src(id) === undefined);
    if (cold.length) files.warm(cold).then(draw);
    const stuck = own.some((m) => !m.sent) && out.problem;
    const want = own.length ? [...known.filter((n) => !n.matches(".rest, .line, .taps")), ...own.map(bubble),
      stuck ? make("p", "line off", make("span", "", stuck), button("Edit", "edit"), ...(out.final ? [] : [button("Try again", "retry")])) : make("p", "line", clone(".going").content.firstElementChild, out.step || "Sending")] : known;
    const atEnd = innerHeight + scrollY > document.body.scrollHeight - 80;
    let moved = false;
    keep(() => {
      want.forEach((n, k) => { const old = log.children[k]; if (old?.isEqualNode(n)) return; moved = true; old ? old.replaceWith(n.cloneNode(true)) : log.append(n.cloneNode(true)); });
      while (log.children.length > want.length) { log.lastElementChild.remove(); moved = true; }
    });
    log.dataset.waiting = own.length || waiting ? 1 : "";
    if (moved && atEnd) down();
  }
  let seen = "";
  const load = async (full) => {
    const done = new Set(outbox.list().filter((m) => m.sent).map((m) => m.cid)); // the board had these before it was asked
    const r = await fetch("/chat/log" + (seen && !full ? "?seen=" + encodeURIComponent(seen) : ""), { cache: "no-store" }).catch(() => null);
    if (r?.status !== 200) return; // 204: nothing new
    const doc = new DOMParser().parseFromString(await r.text(), "text/html"), fresh = doc.querySelector("#log");
    if (!fresh) return;
    seen = r.headers.get("x-seen") ?? "";
    const yes = document.querySelector("#yes"), now = doc.querySelector("#yes"); // what waits for typed words
    if (yes && now && !yes.isEqualNode(now)) keep(() => yes.replaceWith(now));
    const left = document.querySelector(".left-line"), read = doc.querySelector(".left-line"); // the numbers at the top
    if (!read) left?.remove(); else if (!left) document.querySelector("main>nav").append(read); else if (!left.isEqualNode(read)) keep(() => left.replaceWith(read));
    const needs = doc.querySelector("#needs"); // the count on Tasks
    if (needs) document.querySelector("#needs")?.replaceWith(needs);
    known = [...fresh.children]; waiting = fresh.dataset.waiting;
    arrivedAll((m) => done.has(m.cid));
    draw();
  };
  const out = outbox.sender((arrived) => { draw(); if (arrived) load(); });
  addEventListener("online", () => !outbox.stale() && outbox.list().length && out.go());
  talk.addEventListener("submit", async (e) => {
    e.preventDefault();
    const typed = !talk.elements.spoken.value;
    if (tray.busy && !(await ready())) return;
    if (!take(reply.take, e.submitter?.name === "first")) return;
    out.go(true);
    draw();
    down();
    if (typed) box.focus();
  });
  log.addEventListener("click", (e) => {
    const what = e.target.dataset.do;
    if (what === "retry") out.go(true);
    if (what === "edit") {
      const waiting = pending().filter((m) => !m.sent), last = out.final ? waiting[0] : waiting.at(-1); // the one that can never go, else the newest
      outbox.drop((m) => m.cid === last?.cid);
      if (last) { speech.back(last.text, last.spoken); if (last.files) tray.restore(last.files); if (last.quote) reply.set(last.quote); }
      out.problem = ""; out.final = false;
      draw();
    }
  });
  addEventListener("said", () => load()); // a yes or an answer from the sheet (peek.js)
  // The keyboard takes half of a small phone: the yes box gets lower, so that the box to write in stays on the screen.
  const low = () => document.documentElement.classList.toggle("low", visualViewport.height < 420);
  visualViewport.addEventListener("resize", low);
  low();
  if (outbox.list().length) out.go();
  draw();
  down();
  watch(load, () => log.dataset.waiting);
}
// An update on its way: the steps move on by themselves. While the board restarts it does not answer, so this asks again.
if (document.querySelector("[data-going]")) {
  const again = async () => {
    const r = await fetch("/version", { cache: "no-store" }).catch(() => null);
    const next = r?.ok ? new DOMParser().parseFromString(await r.text(), "text/html").querySelector("main") : null;
    if (next && !next.querySelector("[data-going]")) return location.reload();
    if (next) document.querySelector("main").replaceWith(next);
    setTimeout(again, 3000);
  };
  setTimeout(again, 3000);
}
// A computer keyboard sends with Enter, in a message box and in an answer box; a phone's Enter makes a new line.
// Cmd or Ctrl with Shift and Enter sends it to be done first.
document.addEventListener("keydown", (e) => {
  const box = e.target;
  if (e.key !== "Enter" || e.isComposing || !box.matches(".talk textarea, .answer textarea, .ck-say textarea")) return;
  const first = e.shiftKey && (e.metaKey || e.ctrlKey);
  if (!first && (e.shiftKey || !matchMedia("(pointer:fine)").matches)) return;
  e.preventDefault();
  // Once for a held key, and never an empty box. The box's own Send button is the one pressed: never a suggested answer.
  const send = box.form.querySelector(first ? ".first" : ".send");
  if (send && !e.repeat && !box.readOnly && !send.disabled && (box.value.trim() || box.form.matches(".with"))) box.form.requestSubmit(send);
});

// Short or full: both are on the page already, so a press only marks which one shows and tells the board for next time.
document.addEventListener("submit", (e) => {
  if (!e.target.matches("form.sw") || !e.submitter) return;
  e.preventDefault();
  for (const b of e.target.querySelectorAll("button")) b.setAttribute("aria-pressed", b === e.submitter);
  fetch(e.target.action, { method: "POST", body: new URLSearchParams({ view: e.submitter.value }), redirect: "manual", keepalive: true }).catch(() => {});
});
document.addEventListener("change", (e) => e.target.matches(".only select") && e.target.form.submit()); // on the document: the list may be drawn again (peek.js)

// The columns on Tasks: the tabs follow the swipe. All of it on the document, because the columns may be drawn again (peek.js).
const lanes = () => document.querySelector(".lanes");
const columnAt = (l, n) => l.children[n].offsetLeft - l.children[0].offsetLeft;
function markTab() {
  const l = lanes();
  if (!l) return;
  const n = [...l.children].findIndex((c) => c.offsetLeft + c.offsetWidth / 2 > l.scrollLeft + l.offsetLeft);
  document.querySelectorAll(".tabs a").forEach((t, k) => t.classList.toggle("on", k === n));
}
document.addEventListener("scroll", (e) => e.target === lanes() && markTab(), { capture: true, passive: true });
addEventListener("resize", markTab);
document.addEventListener("click", (e) => {
  const tab = e.target.closest(".tabs a"), view = e.target.closest(".vsw a");
  if (e.defaultPrevented || e.button || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
  if (view) { e.preventDefault(); return location.replace(view.href); } // the other view takes this one's place: Back leaves Tasks
  if (!tab) return;
  e.preventDefault();
  lanes().scrollTo({ left: columnAt(lanes(), [...tab.parentElement.children].indexOf(tab)), behavior: matchMedia("(prefers-reduced-motion:reduce)").matches ? "instant" : "smooth" });
  scrollTo({ top: 0 });
});
if (lanes()) {
  // Nothing in the first column: open on the first one that holds something. A link to one column, or a place the browser put back, stays.
  const full = [...document.querySelectorAll(".tabs b")].findIndex((b) => b.textContent !== "0");
  if (full > 0 && !location.hash && !lanes().scrollLeft) lanes().scrollTo({ left: columnAt(lanes(), full), behavior: "instant" });
  markTab();
}
// The sessions unfold over the page: a tap anywhere else closes them and does nothing more, and so does Esc.
const sessions = () => document.querySelector("details.machines[open]");
document.addEventListener("click", (e) => { const open = sessions(); if (open && !open.contains(e.target) && !e.target.closest("dialog, .toast")) { e.preventDefault(); e.stopPropagation(); open.open = false; } }, true);
document.addEventListener("keydown", (e) => {
  const open = sessions();
  if (e.key !== "Escape" || e.defaultPrevented || !open || e.target.matches("textarea, input") || document.querySelector("dialog[open]")) return;
  e.preventDefault();
  if (open.contains(document.activeElement)) open.querySelector("summary").focus();
  open.open = false;
});

// The home page's views: the dots follow the swipe. The page refreshes itself, so this tab remembers the view and the project.
const views = document.querySelector(".views");
if (views) {
  const dots = [...document.querySelectorAll(".dots a")], picks = [...document.querySelectorAll(".projects>input")];
  const keep = JSON.parse(sessionStorage.getItem("home") ?? "{}");
  const to = (n, behavior) => views.scrollTo({ left: n * views.clientWidth, behavior });
  const save = () => sessionStorage.setItem("home", JSON.stringify(keep));
  const mark = () => {
    const n = Math.round(views.scrollLeft / views.clientWidth);
    dots.forEach((d, k) => (k === n ? d.setAttribute("aria-current", "true") : d.removeAttribute("aria-current")));
    if (n !== keep.view) { keep.view = n; save(); }
  };
  // Whatever does not fit is left out whole, the least needed first, and counted in "N more".
  const roomy = (e) => e.scrollHeight <= e.clientHeight + 1;
  const count = (view) => view.querySelectorAll("[data-more]").forEach((m) => {
    const n = Number(m.dataset.more) + view.querySelectorAll("[data-row][hidden]").length;
    m.textContent = `${n} more`; m.hidden = !n;
  });
  // Under a typed yes on a low screen the cards say one line each. Where the page still has room, they open to two.
  const news = document.querySelector(".news"), main = document.querySelector("main");
  const fit = () => {
    news?.classList.add("open");
    if (news && main.scrollHeight > main.clientHeight + 1) news.classList.remove("open");
    for (const view of views.children) {
      const drops = [...view.querySelectorAll("[data-drop]")].filter((d) => !d.closest(".circles")).sort((a, b) => a.dataset.drop - b.dataset.drop);
      view.classList.remove("full");
      drops.forEach((d) => (d.hidden = false));
      count(view);
      for (const d of drops) {
        if (roomy(view)) break;
        if (!d.offsetParent) continue; // in a project that is not on show
        d.hidden = true; count(view);
      }
      for (const d of drops.reverse()) { // dropping a big one can make room for a small one again
        if (!d.hidden) continue;
        d.hidden = false; count(view);
        if (!roomy(view)) { d.hidden = true; count(view); }
      }
      // Under the news cards there may be no room for even the least: then the view shows nothing, and the page still does not scroll.
      if (!roomy(view) && news) view.classList.add("full");
      view.classList.toggle("fits", roomy(view));
    }
  };
  // The circles stay on one line. The project on show keeps its circle.
  const circles = document.querySelector(".circles");
  const line = () => {
    if (!circles) return;
    const all = [...circles.querySelectorAll("label")], rest = circles.lastElementChild;
    all.forEach((l) => (l.hidden = false)); rest.hidden = true;
    for (const l of all.reverse()) {
      if (circles.scrollWidth <= circles.clientWidth) break;
      if (l.control.checked) continue;
      l.hidden = true; rest.hidden = false;
    }
  };
  const arrange = () => { line(); fit(); };
  const pick = picks.find((p) => p.value === keep.project);
  if (pick) pick.checked = true;
  picks.forEach((p) => p.addEventListener("change", () => { keep.project = p.value; save(); fit(); }));
  arrange();
  if (keep.view) to(keep.view, "instant");
  dots.forEach((d, n) => d.addEventListener("click", (e) => { e.preventDefault(); to(n, matchMedia("(prefers-reduced-motion:reduce)").matches ? "instant" : "smooth"); }));
  views.addEventListener("scroll", mark, { passive: true });
  let width = views.clientWidth;
  new ResizeObserver(() => { arrange(); if (views.clientWidth !== width) { width = views.clientWidth; to(keep.view ?? 0, "instant"); } }).observe(views);
  mark();
}

// Swipe left for the next task in the same list, right for the one before. It only moves; it never answers.
const place = document.querySelector(".from");
if (place) {
  const main = document.querySelector("main"), calm = matchMedia("(prefers-reduced-motion:reduce)").matches;
  const scrollsSideways = (e) => { for (; e && e !== main; e = e.parentElement) if (e.scrollWidth > e.clientWidth + 1 && /auto|scroll/.test(getComputedStyle(e).overflowX)) return true; };
  let from = null, dx = 0;
  const settle = () => { from = null; dx = 0; main.style.transition = calm ? "" : "transform .18s"; main.style.transform = ""; };
  main.addEventListener("touchstart", (e) => {
    if (from) return settle(); // a second finger
    const t = e.touches[0];
    // The screen edges belong to the phone's own Back swipe.
    if (e.touches.length > 1 || t.clientX < 24 || t.clientX > innerWidth - 24 || visualViewport.scale > 1.01 || !getSelection().isCollapsed || e.target.closest(".own, .tray, .ed, .rbar, select, video[controls]") || scrollsSideways(e.target)) return;
    from = { x: t.clientX, y: t.clientY, at: e.timeStamp, side: false };
  }, { passive: true });
  main.addEventListener("touchmove", (e) => {
    if (!from) return;
    const x = e.touches[0].clientX - from.x, y = e.touches[0].clientY - from.y;
    if (!from.side) {
      if (Math.hypot(x, y) < 10) return;
      if (Math.abs(x) < Math.abs(y) * 1.5 || !getSelection().isCollapsed) { from = null; return; }
      from.side = true;
      main.style.transition = "";
    }
    dx = x;
    const free = x < 0 ? place.dataset.next : place.dataset.prev;
    if (!calm) main.style.transform = `translateX(${free ? x : x / 5}px)`; // the end of the list pulls back
  }, { passive: true });
  main.addEventListener("touchend", (e) => {
    if (!from?.side) { from = null; return; }
    e.preventDefault(); // never let the finger's last spot count as a tap on an answer
    const url = dx < 0 ? place.dataset.next : place.dataset.prev;
    const far = Math.abs(dx) > innerWidth / 4 || (Math.abs(dx) > 50 && e.timeStamp - from.at < 250);
    if (!url || !far) return settle();
    from = null;
    if (!calm) { main.style.transition = "transform .15s"; main.style.transform = `translateX(${dx < 0 ? "-" : ""}100%)`; }
    location.replace(url); // Back still leads to where the first task was opened from
  });
  main.addEventListener("touchcancel", settle);
  addEventListener("pageshow", (e) => e.persisted && settle());
}

// Pictures and videos open over the page: swipe or use the arrow keys to move, tap a picture to zoom.
// Gathered at each opening: Chat gets new pictures while it is open.
const gather = () => [...document.querySelectorAll("a.view"), ...(document.querySelector("#rest")?.content.querySelectorAll("a.view") ?? [])]
  .sort((a, b) => !!b.dataset.kind - !!a.dataset.kind) // labelled ones first, so their copies under Details are the ones dropped
  .filter((a, n, all) => all.findIndex((b) => b.getAttribute("href") === a.getAttribute("href")) === n);
let links = [], opened = 0;
let viewer;
function build() {
  viewer = document.createElement("dialog");
  viewer.setAttribute("aria-label", "Pictures");
  viewer.innerHTML = '<div class="bar"><b></b><span></span><button type="button" class="save">Save</button><button type="button" autofocus>Close</button></div><div class="track"></div>';
  const [bar, track] = viewer.children;
  let drawn = "";
  const fill = () => {
    const now = links.map((a) => a.querySelector("img,video").getAttribute("src")).join(" ");
    if (now === drawn) return;
    drawn = now;
    track.replaceChildren(...links.map((a) => {
      const slide = document.createElement("div");
      slide.className = "slide";
      const m = a.querySelector("img,video").cloneNode();
      if (a.closest(".files")) ["width", "height", "muted"].forEach((k) => m.removeAttribute(k)); // a message's: full size, with sound
      if (m.tagName === "VIDEO") m.controls = true;
      slide.append(m);
      return slide;
    }));
  };
  const at = () => Math.round(track.scrollLeft / track.clientWidth);
  const label = () => {
    const n = at(), a = links[n];
    bar.className = "bar " + (a.dataset.kind ?? "");
    if (!keepIt.disabled) keepIt.textContent = "Save";
    bar.children[0].textContent = a.dataset.label ?? "";
    bar.children[1].textContent = links.length > 1 ? `${n + 1} of ${links.length}` : "";
    [...track.children].forEach((s, k) => k !== n && s.querySelector("video")?.pause());
  };
  const to = (n, smooth) => { track.classList.remove("zoomed"); track.scrollTo({ left: n * track.clientWidth, behavior: smooth ? "smooth" : "instant" }); };
  track.addEventListener("scroll", label);
  track.addEventListener("click", (e) => {
    if (e.detail > 1 && Date.now() - opened < 500) return; // the second click of the double-click that opened it
    if (e.target.tagName !== "IMG") return e.target.tagName === "VIDEO" || history.back();
    const n = at(), slide = track.children[n], box = e.target.getBoundingClientRect();
    const x = (e.clientX - box.left) / box.width, y = (e.clientY - box.top) / box.height;
    track.classList.toggle("zoomed");
    track.scrollTo({ left: n * track.clientWidth, behavior: "instant" });
    slide.scrollTo(x * slide.scrollWidth - slide.clientWidth / 2, y * slide.scrollHeight - slide.clientHeight / 2);
  });
  viewer.addEventListener("keydown", (e) => {
    const step = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
    if (step && e.target.tagName !== "VIDEO") { e.preventDefault(); to(Math.min(links.length - 1, Math.max(0, at() + step)), true); }
  });
  const keepIt = bar.querySelector(".save");
  keepIt.onclick = () => { const url = links[at()].querySelector("img,video").getAttribute("src").split("#")[0]; save(keepIt, url, links[at()].querySelector("img,video").getAttribute("alt")?.match(/^[\w. -]+\.\w{2,5}$/)?.[0] ?? decodeURIComponent(url.split("/").pop())); };
  bar.lastElementChild.onclick = () => history.back();
  viewer.addEventListener("cancel", (e) => { e.preventDefault(); history.back(); });
  addEventListener("popstate", () => { if (viewer.open) { viewer.close(); viewer.querySelectorAll("video").forEach((v) => v.pause()); } });
  addEventListener("resize", () => viewer.open && to(at()));
  viewer.show_ = (n) => { fill(); opened = Date.now(); viewer.showModal(); to(n); label(); };
  document.body.append(viewer);
}
document.addEventListener("click", (e) => {
  const a = e.target.closest("a.view, a.more");
  if (!a || e.metaKey || e.ctrlKey || e.shiftKey) return;
  links = gather();
  const n = links.findIndex((l) => l.getAttribute("href") === a.getAttribute("href"));
  if (n < 0) return;
  e.preventDefault();
  if (!viewer) build();
  history.pushState({ viewer: true }, "");
  viewer.show_(n);
  if (links[n].querySelector("video")) viewer.querySelectorAll(".slide")[n].firstChild.play().catch(() => {});
});

// An answer's picture that the board no longer keeps says so.
for (const m of document.querySelectorAll(".said .files :is(img,video)")) {
  const gone = () => { const n = document.createElement("span"); n.className = "doc gone"; n.textContent = `${m.tagName === "IMG" ? "Picture" : "Video"} removed after 30 days`; m.closest("a").replaceWith(n); };
  m.addEventListener("error", gone);
  if (m.tagName === "IMG" && m.complete && !m.naturalWidth) gone();
}

const supported = "serviceWorker" in navigator && "PushManager" in window && "Notification" in window;
const iphone = /iPhone|iPad|iPod/.test(navigator.userAgent) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
const post = (path, data) => fetch(path, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(data) });

async function subscribe() {
  const reg = await navigator.serviceWorker.ready;
  const key = Uint8Array.from(atob(bell.dataset.key.replaceAll("-", "+").replaceAll("_", "/")), (c) => c.charCodeAt(0));
  let sub = await reg.pushManager.getSubscription(), old;
  // A sign-up belongs to the key it was made with. After the board gets a new key, Google and Apple refuse every popup to the old one.
  const made = sub?.options?.applicationServerKey;
  if (made && String(new Uint8Array(made)) !== String(key)) { old = sub.endpoint; await sub.unsubscribe(); sub = null; }
  sub ??= await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: key });
  const r = await post("/push/subscribe", { endpoint: sub.endpoint, old });
  if (!r.ok) throw new Error("save " + r.status);
}

// One setup step at a time: install first, then notifications.
const install = document.querySelector("#install");
const installed = matchMedia("(display-mode: standalone)").matches || navigator.standalone === true;
if (install && !installed) {
  const offer = (act) => { install.hidden = false; bell.hidden = true; install.onclick = act; };
  if (iphone) offer(() => say("Tap the Share button, then Add to Home Screen. Open Tasks from there to turn on notifications."));
  addEventListener("beforeinstallprompt", (e) => {
    e.preventDefault();
    offer(async () => {
      e.prompt();
      if ((await e.userChoice).outcome === "accepted") say("Installed. Open Tasks from your home screen.");
      install.hidden = true;
      bell.hidden = !supported || Notification.permission === "granted";
    });
  });
}

async function start() {
  if (!bell) return;
  if (iphone && !installed) return;
  if (!supported) {
    bell.hidden = false;
    bell.onclick = () => say("This browser can't show notifications. Try Chrome or Safari.");
    return;
  }
  const reg = await navigator.serviceWorker.register("/sw.js");
  if (Notification.permission === "granted") {
    try { return await subscribe(); } // also repairs a lost subscription
    catch { if (await reg.pushManager.getSubscription()) return; } // no sign-up left: a tap may be needed, so the button shows
  }
  bell.hidden = install?.hidden === false;
  bell.onclick = async () => {
    const answer = await Notification.requestPermission();
    if (answer !== "granted") return say("Notifications are blocked. Allow them for this site in your browser settings.");
    try {
      await subscribe();
      bell.hidden = true;
      say("Notifications are on. A test one is on its way.");
      await post("/push/test", {});
    } catch { say("Couldn't turn notifications on. Tap to try again."); }
  };
}
start().catch(() => {});

restore(); // last: the views are laid out by now
