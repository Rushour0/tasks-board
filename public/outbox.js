// Messages on their way to the board. Each one is kept on this device, with an id of its own, until the board shows it. The board
// keeps one message per id, so trying again is always safe.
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

export async function post({ text, about, spoken, cid, quote }) {
  const body = new URLSearchParams({ text, about, spoken: spoken ? "1" : "", cid, quote: quote?.id ?? "" }).toString();
  // "keepalive" lets it finish when the page is closed. Browsers allow that up to 64 KB.
  const r = await fetch("/chat", { method: "POST", body, headers: { "content-type": "application/x-www-form-urlencoded" }, keepalive: body.length < 60_000, signal: AbortSignal.timeout(15_000) }).catch(() => null);
  return r?.ok ? "sent" : r?.status === 401 ? "signed out" : "failed";
}

// Sends one after the other, oldest first. "changed" is told about every step; "problem" is empty while all is well.
export function sender(changed) {
  const me = { busy: false, problem: "" };
  me.go = async (tapped = false) => {
    if (tapped) write(list().map((m) => ({ ...m, at: m.sent ? m.at : Date.now() })));
    if (me.busy) return;
    if (stale()) { me.problem = "Not sent."; return changed(); }
    me.busy = true; me.problem = "";
    changed();
    for (let m, tries = 0; (m = list().find((x) => !x.sent)); ) {
      const got = await post(m);
      if (got === "sent") { tries = 0; change(m.cid, { sent: true }); changed(true); continue; }
      if (!list().some((x) => x.cid === m.cid)) { tries = 0; continue; } // it had arrived after all, or was taken back
      if (got === "signed out" || tries >= PAUSES.length || stale()) { me.problem = got === "signed out" ? "Not sent: sign in again first." : "Not sent."; break; }
      await new Promise((done) => setTimeout(done, PAUSES[tries++]));
    }
    me.busy = false;
    changed();
  };
  return me;
}
