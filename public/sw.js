self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (e) => e.waitUntil(self.clients.claim()));

// Pages always come from the network. Without one, say so instead of showing the browser's error.
const plain = (words, again = "") => new Response(`<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Tasks</title>
<style>:root{color-scheme:light dark}body{font:18px/1.5 system-ui;display:grid;place-content:center;min-height:90dvh;padding:24px;text-align:center}a{color:#1c7350;font-weight:600;padding:12px}@media (prefers-color-scheme:dark){a{color:#93c4ad}}</style>
${words}<a href="${again}">Try again</a>`, { status: 503, headers: { "content-type": "text/html; charset=utf-8" } });
self.addEventListener("fetch", (event) => {
  const { request } = event, answer = /^(\/t\/[a-z0-9-]+)\/answer$/.exec(new URL(request.url).pathname)?.[1];
  if (request.mode !== "navigate" || !(request.method === "GET" || (request.method === "POST" && answer))) return;
  const kept = answer ? "<p>Your answer was not sent. What you typed is kept on this device.</p>" : "<p>Your tasks are safe.</p>";
  event.respondWith(fetch(request).then(async (r) => {
    if (!(r.status === 429 || r.status >= 500) || r.headers.has("x-robots-tag")) return r; // the board's own pages carry that header
    if (!(await r.clone().text()).includes("1027")) return plain(`<h1>The board does not answer</h1>${kept}`, answer);
    const back = new Date(new Date().setUTCHours(24, 0, 0, 0)).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
    return plain(`<h1>The board is paused until ${back}</h1><p>Cloudflare's free limit for today is used up.</p>${kept}`, answer);
  }, () => plain(`<h1>You're offline</h1>${kept}`, answer)));
});

// What was already popped up on this device, so two pushes close together do not repeat or lose a question.
const SHOWN = "/shown-popups";
async function remember(keys) {
  const box = await caches.open("popups");
  const old = await (await box.match(SHOWN))?.json() ?? [];
  if (keys) await box.put(SHOWN, new Response(JSON.stringify([...old, ...keys].slice(-100))));
  return old;
}

async function idlePage() {
  for (const page of await self.clients.matchAll({ type: "window", includeUncontrolled: true })) {
    if (page.visibilityState !== "visible") continue;
    const idle = await new Promise((done) => {
      const { port1, port2 } = new MessageChannel();
      port1.onmessage = (e) => done(e.data === true);
      setTimeout(done, 500, false); // every page but the empty home stays silent
      page.postMessage("idle?", [port2]);
    });
    if (idle) return page;
  }
  return null;
}

self.addEventListener("push", (event) => event.waitUntil((async () => {
  let n = { title: "Something needs you", body: "Open to answer.", url: "/", count: 0, tag: "board", show: [] };
  try {
    const r = await fetch("/push/next", { credentials: "same-origin", cache: "no-store" });
    if (r.ok) n = await r.json();
  } catch {}
  const old = await remember().catch(() => []);
  const list = n.show.filter((p) => !old.includes(p.key));
  // Someone looking at an empty home page gets the question itself, and the popup makes no sound.
  const home = list.some((p) => p.tag !== "chat" && p.tag !== "replies") ? await idlePage() : null;
  const pop = (p, loud) => self.registration.showNotification(p.title, { body: p.body, tag: p.tag, renotify: loud && !home, silent: !!home, icon: "/icon-192.png", data: { url: p.url } });
  if (list.length) for (const p of list) await pop(p, true);
  else await pop(n, n.show.length === 0); // everything was shown already: refresh the last one quietly
  await remember(list.map((p) => p.key)).catch(() => {});
  home?.postMessage("question");
  if (n.count && self.navigator.setAppBadge) await self.navigator.setAppBadge(n.count).catch(() => {});
  await fetch("/push/shown", { method: "POST", credentials: "same-origin", headers: { "content-type": "application/json" }, body: JSON.stringify({ titles: (list.length ? list : [n]).map((p) => p.title) }) }).catch(() => {});
})()));

// A tap must end on its own page. A phone allows one window action per tap and may refuse any of them, so the target is also
// left where the page itself looks as soon as it is on screen (app.js).
self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const url = new URL(event.notification.data?.url ?? "/", self.location.origin).href;
  event.waitUntil((async () => {
    await caches.open("popups").then((box) => box.put("/go", new Response(JSON.stringify({ url, at: Date.now() })))).catch(() => {});
    const pages = await self.clients.matchAll({ type: "window", includeUncontrolled: true });
    const tell = () => pages.forEach((p) => p.postMessage("go"));
    const seen = pages.find((p) => p.visibilityState === "visible");
    if (seen) { tell(); return seen.focus().catch(() => {}); }
    try { await self.clients.openWindow(url); } catch { tell(); await pages[0]?.focus().catch(() => {}); }
  })());
});
