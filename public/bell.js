// The board rings when something changed, so a page does not have to keep asking. A ring says nothing itself: the page then asks in the
// usual way. Without the bell (an old browser, a strict network) the page asks every few seconds, as often as the board allows.
const LOOK = Math.max(2, Number(document.documentElement.dataset.look) || 20) * 1000, SAFE = 60_000, FULL = 600_000, PING = 45_000;
const looks = new Set(), visible = () => document.visibilityState === "visible";
let bell = null, on = false, ping, dead, retry, soon, pause = 2000;

const rang = () => { clearTimeout(soon); soon = setTimeout(() => looks.forEach((f) => f()), 200); }; // several at once are one look
function hangUp() {
  const old = bell;
  bell = null; on = false;
  clearInterval(ping); clearTimeout(dead); clearTimeout(retry);
  old?.close();
}
function again() { hangUp(); if (visible()) { retry = setTimeout(listen, pause); pause = Math.min(60_000, pause * 2); } }
function listen() {
  if (bell || !visible() || !window.WebSocket) return;
  let mine;
  try { mine = bell = new WebSocket(new URL("/bell", location.href).href.replace(/^http/, "ws")); } catch { return; }
  const now = (what) => () => bell === mine && what(); // an old one that closes late must not touch the new one
  mine.onopen = now(() => {
    on = true; pause = 2000;
    ping = setInterval(() => { mine.send("ping"); clearTimeout(dead); dead = setTimeout(again, 15_000); }, PING);
    rang(); // for what happened before it was open
  });
  mine.onmessage = (e) => { if (bell !== mine) return; clearTimeout(dead); if (e.data === "new") rang(); };
  mine.onclose = mine.onerror = now(again);
}

// Calls look(full) on every ring, when the page comes to the front, and now and then to be safe. "full" asks for everything even when
// nothing is new, so that "5 minutes ago" moves on. waiting() is true while someone waits for a reply.
export function watch(look, waiting = () => false) {
  let timer, busy = false, more = false, full = 0, since = 0;
  const run = async () => {
    clearTimeout(timer);
    if (!visible()) return;
    if (busy) { more = true; return; }
    busy = true;
    const all = Date.now() - full > FULL;
    if (all) full = Date.now();
    try { await look(all); } catch {}
    busy = false;
    if (more) { more = false; return run(); }
    since = waiting() ? since || Date.now() : 0;
    clearTimeout(timer);
    timer = setTimeout(run, on ? SAFE : since && Date.now() - since < 120_000 ? 2000 : LOOK);
  };
  looks.add(run);
  document.addEventListener("visibilitychange", run);
  run();
}
document.addEventListener("visibilitychange", () => (visible() ? listen() : hangUp()));
addEventListener("pagehide", hangUp); // an open line would keep the page out of the browser's Back
addEventListener("pageshow", (e) => { if (e.persisted) { listen(); rang(); } });
listen();
