import { voice } from "./voice.js";
import * as outbox from "./outbox.js";
import { replies } from "./reply.js";
import "./marks.js";
import "./pick.js";
import { keep, leave, restore } from "./keys.js";

// Answering works without this file. It adds notifications, the app badge and a refresh when the list is empty.
const bell = document.querySelector("#bell");
const help = document.querySelector("#bell-help");
const say = (t) => { help.textContent = t; help.hidden = !t; };
const count = Number(document.body.dataset.count ?? 0);
if (navigator.setAppBadge && "count" in document.body.dataset) (count ? navigator.setAppBadge(count) : navigator.clearAppBadge()).catch(() => {});

// Back on a task, the usage page or the checks page goes to the list the person came from. Without this file it goes to the page it was drawn with.
try {
  const link = document.querySelector("nav .back"), task = document.querySelector(".from"), usage = /^\/(usage|checks)$/.test(location.pathname);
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
  const typing = () => [...document.querySelectorAll("textarea")].some((t) => t.value || t.readOnly || t === document.activeElement);
  const idle = () => document.visibilityState === "visible" && !typing();
  // The home page shows the first open question, if there is one. "sent" keeps the Undo of the last answer.
  const fresh = () => {
    const sent = document.querySelector(".toast") && new URLSearchParams(location.search).get("sent");
    if (!idle()) return;
    leave(); // the same row gets the focus again on the new page
    location.replace("/?arrived=1" + (sent ? "&sent=" + encodeURIComponent(sent) : ""));
  };
  setInterval(fresh, 60_000); // for a push that never came
  document.addEventListener("visibilitychange", fresh);
  navigator.serviceWorker?.addEventListener("message", (e) => {
    if (e.data === "idle?") e.ports[0].postMessage(idle());
    if (e.data === "question") fresh();
  });
}
// The held answers (see .hold) also ignore a press that began before they could be pressed, however late the finger lifts.
const held = document.querySelector("form.answer.hold");
if (held) {
  let began = false;
  held.addEventListener("pointerdown", () => (began = true), true);
  held.addEventListener("click", (e) => { if (e.detail && !began) { e.preventDefault(); e.stopPropagation(); } }, true);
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

const talk = document.querySelector("form.talk");
const own = talk ?? document.querySelector("form.answer");
const answered = new URLSearchParams(location.search).get("sent");
if (answered) try { localStorage.removeItem(`spoken:/t/${answered}/answer`); } catch {} // it arrived, so its draft can go
const speech = own && voice(own);
if (own && !talk) own.addEventListener("submit", () => speech.begin()); // the words stay on this device until the next page says they arrived
// Takes the message out of the box. It is stored before the box is emptied.
function take(quote) {
  const { text, about, spoken } = talk.elements;
  speech.begin();
  if (!text.value.trim()) return null;
  const stored = outbox.add({ text: text.value.trim(), about: about?.value ?? "", title: about ? document.querySelector("h1").textContent : "", spoken: spoken.value === "1", quote: quote?.() ?? null });
  text.value = "";
  speech.sent();
  return { stored };
}
const chatting = document.body.classList.contains("chat");
if (talk && !chatting) talk.addEventListener("submit", async (e) => {
  e.preventDefault();
  const first = !outbox.list().length, took = take();
  if (!took) return;
  if (first || !took.stored) { const trip = outbox.post(outbox.list()[0]); if (!took.stored) await trip; } // a head start; Chat tries again with the same id
  location.assign("/chat");
});
// A message that did not get through is not forgotten on the other pages.
if (!chatting && outbox.stale()) { const link = document.querySelector("nav .go"); if (link) { link.lastChild.textContent = "Not sent"; link.classList.add("off"); } }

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
    if (m.spoken) n.append(make("span", "ref", clone(".mic .i"), "Spoken"));
    m.text.split("\n").forEach((t, k) => n.append(...(k ? [document.createElement("br")] : []), t));
    return n;
  }
  const button = (text, what) => { const b = make("button", "", text); b.type = "button"; b.dataset.do = what; return b; };
  function draw() {
    if (reply.touched()) return setTimeout(draw, 300);
    const there = new Set(known.map((n) => n.dataset?.cid).filter(Boolean));
    outbox.drop((m) => there.has(m.cid));
    const own = outbox.list(), stuck = own.some((m) => !m.sent) && out.problem;
    const want = own.length ? [...known.filter((n) => !n.matches(".rest, .line")), ...own.map(bubble),
      stuck ? make("p", "line off", make("span", "", stuck), button("Edit", "edit"), button("Try again", "retry")) : make("p", "line", clone(".going").content.firstElementChild, "Sending")] : known;
    const atEnd = innerHeight + scrollY > document.body.scrollHeight - 80;
    let moved = false;
    keep(() => {
      want.forEach((n, k) => { const old = log.children[k]; if (old?.isEqualNode(n)) return; moved = true; old ? old.replaceWith(n.cloneNode(true)) : log.append(n.cloneNode(true)); });
      while (log.children.length > want.length) { log.lastElementChild.remove(); moved = true; }
    });
    log.dataset.waiting = own.length || waiting ? 1 : "";
    if (moved && atEnd) down();
  }
  const load = async () => {
    const done = new Set(outbox.list().filter((m) => m.sent).map((m) => m.cid)); // the board had these before it was asked
    const r = await fetch("/chat/log", { cache: "no-store" }).catch(() => null);
    if (!r?.ok) return;
    const doc = new DOMParser().parseFromString(await r.text(), "text/html"), fresh = doc.querySelector("#log");
    if (!fresh) return;
    const yes = document.querySelector("#yes"), now = doc.querySelector("#yes"); // what waits for typed words
    if (yes && now && !yes.isEqualNode(now)) keep(() => yes.replaceWith(now));
    const left = document.querySelector(".left-line"), read = doc.querySelector(".left-line"); // the numbers at the top
    if (!read) left?.remove(); else if (!left) document.querySelector("main>nav").append(read); else if (!left.isEqualNode(read)) keep(() => left.replaceWith(read));
    known = [...fresh.children]; waiting = fresh.dataset.waiting;
    outbox.drop((m) => done.has(m.cid));
    draw();
  };
  let timer;
  const loop = async () => {
    clearTimeout(timer);
    if (document.visibilityState !== "visible") return;
    await load();
    clearTimeout(timer);
    timer = setTimeout(loop, log.dataset.waiting ? 3000 : 20000);
  };
  const out = outbox.sender((arrived) => { draw(); if (arrived) loop(); });
  document.addEventListener("visibilitychange", loop);
  addEventListener("online", () => !outbox.stale() && outbox.list().length && out.go());
  talk.addEventListener("submit", (e) => {
    e.preventDefault();
    const typed = !talk.elements.spoken.value;
    if (!take(reply.take)) return;
    out.go(true);
    draw();
    down();
    if (typed) box.focus();
  });
  log.addEventListener("click", (e) => {
    const what = e.target.dataset.do;
    if (what === "retry") out.go(true);
    if (what === "edit") {
      const last = outbox.list().filter((m) => !m.sent).at(-1);
      outbox.drop((m) => m.cid === last?.cid);
      if (last) { speech.back(last.text, last.spoken); if (last.quote) reply.set(last.quote); }
      draw();
    }
  });
  if (outbox.list().length) out.go();
  draw();
  down();
  loop();
}
// A computer keyboard sends with Enter; a phone's Enter makes a new line.
document.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey && !e.isComposing && e.target.matches(".talk textarea") && matchMedia("(pointer:fine)").matches) { e.preventDefault(); e.target.form.requestSubmit(); }
});

document.querySelector(".only select")?.addEventListener("change", (e) => e.target.form.submit());

// The sessions row: a tap anywhere else closes it, and does nothing more.
const sessions = document.querySelector(".machines");
if (sessions) {
  document.addEventListener("click", (e) => { if (sessions.open && !sessions.contains(e.target)) { e.preventDefault(); e.stopPropagation(); sessions.open = false; } }, true);
  document.addEventListener("keydown", (e) => {
    if (e.key !== "Escape" || !sessions.open || document.querySelector("dialog[open]")) return;
    e.preventDefault(); // used up: it does not also go back
    const inside = sessions.contains(document.activeElement);
    sessions.open = false;
    if (inside) sessions.querySelector("summary").focus();
  });
}

// The lanes' tabs follow the swipe.
const lanes = document.querySelector(".lanes");
if (lanes) {
  const tabs = [...document.querySelectorAll(".tabs a")], all = [...lanes.children];
  const mark = () => {
    const end = lanes.scrollLeft + lanes.clientWidth > lanes.scrollWidth - 4;
    const n = end && lanes.scrollLeft > 4 ? all.length - 1 : all.findIndex((l) => l.offsetLeft + l.offsetWidth / 2 > lanes.scrollLeft + lanes.offsetLeft);
    tabs.forEach((t, k) => t.classList.toggle("on", k === n));
  };
  lanes.addEventListener("scroll", mark, { passive: true });
  tabs.forEach((t, n) => t.addEventListener("click", (e) => { e.preventDefault(); lanes.scrollTo({ left: all[n].offsetLeft - all[0].offsetLeft, behavior: "smooth" }); scrollTo({ top: 0 }); }));
  // Nothing in the first list: open on the first one that holds something. A link to one list, or a place the browser put back, stays.
  const full = tabs.findIndex((t) => t.querySelector("b").textContent !== "0");
  if (full > 0 && !location.hash && !lanes.scrollLeft) lanes.scrollTo({ left: all[full].offsetLeft - all[0].offsetLeft, behavior: "instant" });
  mark();
}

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
  const fit = () => {
    for (const view of views.children) {
      const drops = [...view.querySelectorAll("[data-drop]")].filter((d) => !d.closest(".circles")).sort((a, b) => a.dataset.drop - b.dataset.drop);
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

// Leaving with a half-typed note would lose it.
const note = document.querySelector("textarea[name=note], .talk:has([name=about]) textarea");
if (note) {
  const key = "note:" + (note.form.elements.about?.value ?? note.form.action);
  note.value ||= sessionStorage.getItem(key) ?? "";
  note.addEventListener("input", () => note.form.elements.spoken?.value || sessionStorage.setItem(key, note.value)); // spoken words are kept by voice.js
  note.form.addEventListener("submit", () => sessionStorage.removeItem(key));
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
    if (e.touches.length > 1 || t.clientX < 24 || t.clientX > innerWidth - 24 || visualViewport.scale > 1.01 || !getSelection().isCollapsed || e.target.closest(".own, select, video") || scrollsSideways(e.target)) return;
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
const links = [...document.querySelectorAll("a.view"), ...(document.querySelector("#rest")?.content.querySelectorAll("a.view") ?? [])]
  .sort((a, b) => !!b.dataset.kind - !!a.dataset.kind) // labelled ones first, so their copies under Details are the ones dropped
  .filter((a, n, all) => all.findIndex((b) => b.getAttribute("href") === a.getAttribute("href")) === n);
let viewer;
function build() {
  viewer = document.createElement("dialog");
  viewer.setAttribute("aria-label", "Pictures");
  viewer.innerHTML = '<div class="bar"><b></b><span></span><button type="button" autofocus>Close</button></div><div class="track"></div>';
  const [bar, track] = viewer.children;
  for (const a of links) {
    const slide = document.createElement("div");
    slide.className = "slide";
    const m = a.querySelector("img,video").cloneNode();
    if (m.tagName === "VIDEO") m.controls = true;
    slide.append(m);
    track.append(slide);
  }
  const at = () => Math.round(track.scrollLeft / track.clientWidth);
  const label = () => {
    const n = at(), a = links[n];
    bar.className = "bar " + (a.dataset.kind ?? "");
    bar.children[0].textContent = a.dataset.label ?? "";
    bar.children[1].textContent = links.length > 1 ? `${n + 1} of ${links.length}` : "";
    [...track.children].forEach((s, k) => k !== n && s.querySelector("video")?.pause());
  };
  const to = (n, smooth) => { track.classList.remove("zoomed"); track.scrollTo({ left: n * track.clientWidth, behavior: smooth ? "smooth" : "instant" }); };
  track.addEventListener("scroll", label);
  track.addEventListener("click", (e) => {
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
  bar.lastElementChild.onclick = () => history.back();
  viewer.addEventListener("cancel", (e) => { e.preventDefault(); history.back(); });
  addEventListener("popstate", () => { if (viewer.open) { viewer.close(); viewer.querySelectorAll("video").forEach((v) => v.pause()); } });
  addEventListener("resize", () => viewer.open && to(at()));
  viewer.show_ = (n) => { viewer.showModal(); to(n); label(); };
  document.body.append(viewer);
}
document.addEventListener("click", (e) => {
  const a = e.target.closest("a.view, a.more");
  if (!a || e.metaKey || e.ctrlKey || e.shiftKey) return;
  const n = links.findIndex((l) => l.getAttribute("href") === a.getAttribute("href"));
  if (n < 0) return;
  e.preventDefault();
  if (!viewer) build();
  history.pushState({ viewer: true }, "");
  viewer.show_(n);
  if (links[n].querySelector("video")) viewer.querySelectorAll(".slide")[n].firstChild.play().catch(() => {});
});

const supported = "serviceWorker" in navigator && "PushManager" in window && "Notification" in window;
const iphone = /iPhone|iPad|iPod/.test(navigator.userAgent) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
const post = (path, data) => fetch(path, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(data) });

async function subscribe() {
  const reg = await navigator.serviceWorker.ready;
  const key = Uint8Array.from(atob(bell.dataset.key.replaceAll("-", "+").replaceAll("_", "/")), (c) => c.charCodeAt(0));
  const sub = (await reg.pushManager.getSubscription()) ?? (await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: key }));
  const r = await post("/push/subscribe", { endpoint: sub.endpoint });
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
  await navigator.serviceWorker.register("/sw.js");
  if (Notification.permission === "granted") return subscribe(); // also repairs a lost subscription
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
