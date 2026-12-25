self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (e) => e.waitUntil(self.clients.claim()));

// Pages always come from the network. Without one, say so instead of showing the browser's error.
const OFFLINE = `<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Tasks</title>
<style>:root{color-scheme:light dark}body{font:18px/1.5 system-ui;display:grid;place-content:center;min-height:90dvh;padding:24px;text-align:center}a{color:#1c7350;font-weight:600;padding:12px}@media (prefers-color-scheme:dark){a{color:#74d6aa}}</style>
<h1>You're offline</h1><p>Your tasks are safe. Try again when you have a connection.</p><a href="">Try again</a>`;
self.addEventListener("fetch", (event) => {
  if (event.request.mode !== "navigate" || event.request.method !== "GET") return;
  event.respondWith(fetch(event.request).catch(() => new Response(OFFLINE, { status: 503, headers: { "content-type": "text/html; charset=utf-8" } })));
});

self.addEventListener("push", (event) => event.waitUntil((async () => {
  let n = { title: "Something needs you", body: "Open to answer.", url: "/", count: 0 };
  try {
    const r = await fetch("/push/next", { credentials: "same-origin", cache: "no-store" });
    if (r.ok) n = await r.json();
  } catch {}
  if (n.count && self.navigator.setAppBadge) await self.navigator.setAppBadge(n.count).catch(() => {});
  await self.registration.showNotification(n.title, { body: n.body, tag: "board", renotify: true, icon: "/icon-192.png", data: { url: n.url } });
})()));

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const url = new URL(event.notification.data?.url ?? "/", self.location.origin).href;
  event.waitUntil((async () => {
    const [open] = await self.clients.matchAll({ type: "window", includeUncontrolled: true });
    if (!open) return self.clients.openWindow(url);
    await open.focus();
    return open.navigate(url).catch(() => self.clients.openWindow(url));
  })());
});
