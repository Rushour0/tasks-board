// Messages on their way to the board. Each one is kept on this device, with an id of its own, until the board shows it. The board
// keeps one message per id, so trying again is always safe.
import { get } from "./files.js";

const KEY = "outbox", FRESH = 120_000; // older than this, a message waits for a tap: a late "yes" must not go out by itself
const PAUSES = [1000, 3000];
let memory = []; // for a browser that stores nothing

export const list = () => { try { return JSON.parse(localStorage.getItem(KEY)) ?? memory; } catch { return memory; } };
function write(all) {
  memory = all;
  try { all.length ? localStorage.setItem(KEY, JSON.stringify(all)) : localStorage.removeItem(KEY); return true; } catch { return false; }
}
const change = (cid, more) => write(list().map((m) => (m.cid === cid ? { ...m, ...more } : m)));
export const drop = (gone) => { const all = list(), left = all.filter((m) => !gone(m)); if (left.length < all.length) write(left); };
// True when it is safely stored, so the page may be left at once.
export const add = (m) => write([...list(), { ...m, cid: crypto.randomUUID(), at: Date.now() }]);
export const stale = () => { const first = list().find((m) => !m.sent); return !!first && Date.now() - first.at > FRESH; };

// One file to the board. A big one on a slow line gets the time it needs.
export async function upload(file) {
  const q = new URLSearchParams({ name: file.name, w: file.w || 0, h: file.h || 0 });
  const r = await fetch(`/chat/files/${file.id}?${q}`, { method: "PUT", body: file.body, headers: { "content-type": "application/octet-stream" }, signal: AbortSignal.timeout(30_000 + Math.ceil(file.size / 50_000) * 1000) }).catch(() => null);
  return r?.ok ? "sent" : r?.status === 401 ? "signed out" : r?.status === 413 || r?.status === 415 ? "refused" : "failed";
}
// The files go first, then the words that name them. "step" says which file is on its way.
export async function post({ text, about, spoken, cid, quote, first, files = [], up = [] }, step) {
  for (const [n, f] of files.entries()) {
    if (up.includes(f.id)) continue;
    const file = await get(f.id);
    if (!file) return "lost";
    step?.(`Sending file ${n + 1} of ${files.length}`);
    const alive = setInterval(() => change(cid, { at: Date.now() }), 20_000); // a slow upload does not make the message an old one
    const got = await upload(file);
    clearInterval(alive);
    if (got !== "sent") return got;
    up = [...up, f.id];
    change(cid, { up, at: Date.now() });
  }
  step?.("");
  const body = new URLSearchParams({ text, about, spoken: spoken ? "1" : "", cid, quote: quote?.id ?? "", ...(first && { first: "1" }), ...(files.length && { files: files.map((f) => f.id).join(",") }) }).toString();
  // "keepalive" lets it finish when the page is closed. Browsers allow that up to 64 KB.
  const r = await fetch("/chat", { method: "POST", body, headers: { "content-type": "application/x-www-form-urlencoded" }, keepalive: body.length < 60_000, signal: AbortSignal.timeout(15_000) }).catch(() => null);
  if (r?.status === 409) change(cid, { up: [] }); // the board no longer has a file: send them again
  return r?.ok ? "sent" : r?.status === 401 ? "signed out" : r?.status === 429 || r?.headers.has("x-back") ? "paused" : "failed";
}
// Cloudflare's free limits start again at 00:00 UTC.
const back = () => new Date(new Date().setUTCHours(24, 0, 0, 0)).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
// Trying again can't help with these two.
const FINAL = { lost: "Not sent: a file is no longer on this device.", refused: "Not sent: that file can't be sent." };

// Sends one after the other, oldest first. "changed" is told about every step; "problem" is empty while all is well.
export function sender(changed) {
  const me = { busy: false, problem: "", step: "", final: false };
  me.go = async (tapped = false) => {
    if (tapped) write(list().map((m) => ({ ...m, at: m.sent ? m.at : Date.now() })));
    if (me.busy) return;
    me.final = false;
    if (stale()) { me.problem = "Not sent."; return changed(); }
    me.busy = true; me.problem = "";
    changed();
    for (let m, tries = 0; (m = list().find((x) => !x.sent)); ) {
      const got = await post(m, (step) => { me.step = step; changed(); });
      me.step = "";
      if (got === "sent") {
        tries = 0;
        change(m.cid, { sent: true });
        if (m.files?.length) write(list().map((x) => (x.sent ? x : { ...x, at: Date.now() }))); // those behind a big one did not grow old
        changed(true);
        continue;
      }
      if (!list().some((x) => x.cid === m.cid)) { tries = 0; continue; } // it had arrived after all, or was taken back
      if (FINAL[got]) { me.problem = FINAL[got]; me.final = true; break; }
      if (got === "signed out" || got === "paused" || tries >= PAUSES.length || stale()) { me.problem = got === "signed out" ? "Not sent: sign in again first." : got === "paused" ? `The board is paused until ${back()}. Your message is kept on this device.` : "Not sent."; break; }
      await new Promise((done) => setTimeout(done, PAUSES[tries++]));
    }
    me.busy = false;
    changed();
  };
  return me;
}
