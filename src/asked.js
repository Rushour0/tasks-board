// What "You asked for" holds and why a task waits. No page and no storage, so a test can call these.
const HOUR = 3600_000, DAY = 24 * HOUR;
export const ASK = "Ask all sessions for an update"; // agent/asker.py knows these exact words
export const ASSISTANT = "Tasks chat";
const OPEN = ["answered", "building", "queued"];

// What waits for words typed in Chat: a release, a mail, a delete. A tap never counts for those, so the page says what to type and where.
// A tapped answer given since then is another way out ("Not now"), so it ends the wait.
export const needsYes = (i) => Boolean(i.yes) && !i.typed && i.state !== "done" && !i.back && !(i.answer?.at > i.yesAt);
// When the person asked for it. Tasks from before the board kept that have the time of the answer or of the typed yes.
export const askedAt = (i) => i.asked || Math.max(i.answer?.at ?? 0, i.typed ?? 0);
const doneAt = (i) => i.finished ?? i.finishedBy ?? i.updated;
export const openedSinceDone = (i) => i.viewed >= doneAt(i);

// Newest first. A finished one stays until it was opened, a day at most.
export const askedList = (items, now = Date.now()) => items.filter((i) => askedAt(i) && i.state !== "review" && !needsYes(i) && !i.wait && !i.reply
  && (i.state !== "done" || (now - doneAt(i) < DAY && !openedSinceDone(i)))).sort((a, b) => askedAt(b) - askedAt(a));

// A session that no machine which is online lists. With none online, nothing is known.
export function sessionClosed(item, machines) {
  const online = machines.filter((m) => m.online);
  return Boolean(online.length && item.session && item.session !== ASSISTANT && OPEN.includes(item.state) && !online.some((m) => m.sessions.some((s) => s.name === item.session)));
}
// One line for a row that waits. The first that is true.
export function whyWaiting(item, items, machines) {
  if (item.wait) return item.wait === "hold" ? "On hold" : `On hold: ${item.wait}`;
  if (!item.session || !machines.some((m) => m.online)) return "";
  if (sessionClosed(item, machines)) return "Its session is closed";
  if (items.some((o) => o.id !== item.id && o.state === "building" && o.session === item.session)) return `Next in line at ${item.session}`;
  return item.state === "building" ? "" : `${item.session} has not started it`;
}
const firstShort = (text) => {
  const first = String(text ?? "").trim().split(/(?<=[.!?])\s|\n/)[0].replace(/[.\s]+$/, "");
  return first.length <= 40 ? first : "";
};
// The line under a title in "You asked for".
export function askedLine(item, items, machines, now = Date.now()) {
  if (item.nobody) return item.nobody.words;
  if (item.state === "answered") return "Not picked up yet";
  const hours = Math.floor((now - item.updated) / HOUR);
  if (item.state === "building" && now - item.updated > HOUR) return `No news for ${hours} ${hours === 1 ? "hour" : "hours"}`;
  if (item.state === "queued") return whyWaiting(item, items, machines) || firstShort(item.summary) || "Waiting";
  return firstShort(item.summary) || (item.state === "done" ? "Done" : "Being done");
}
