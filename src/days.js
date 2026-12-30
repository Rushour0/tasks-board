// Times and working days on the person's own clock. Nothing here touches storage, so the tests run it with node.
// "cal" is { zone, off: [{from, to}], hour, opens, until, always }: a day works from Monday to Friday and outside the days off.
// "hour" is when a reminder is meant to come, "until" the last hour it may still come. "opens" is only set by tests.
export const DAY = 86400_000;

const formats = new Map();
export function wall(at, zone) {
  let f = formats.get(zone);
  if (!f) formats.set(zone, f = new Intl.DateTimeFormat("en-GB", { timeZone: zone, hourCycle: "h23", year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit" }));
  return Object.fromEntries(f.formatToParts(at).map((p) => [p.type, Number(p.value)]));
}
export function fromWall(y, mo, d, h, mi, zone) {
  const want = Date.UTC(y, mo - 1, d, h, mi);
  let at = want;
  for (let n = 0; n < 2; n++) { const w = wall(at, zone); at += want - Date.UTC(w.year, w.month - 1, w.day, w.hour, w.minute); }
  return at;
}
// The hour of the day that is n days after the one "at" falls in.
const hourOf = (at, n, hour, zone) => { const w = wall(at, zone); return fromWall(w.year, w.month, w.day + n, hour, 0, zone); };
const noon = (at, zone) => { const w = wall(at, zone); return Date.UTC(w.year, w.month - 1, w.day, 12); };
export const dayKey = (at, zone) => new Date(noon(at, zone)).toISOString().slice(0, 10);

export function works(at, cal) {
  const key = dayKey(at, cal.zone), day = new Date(key).getUTCDay();
  return (cal.always || (day > 0 && day < 6)) && !cal.off.some((r) => r.from <= key && key <= r.to);
}
// A full working day has passed: 24 hours from "since", counting only hours of working days.
export function overdueAt(since, cal) {
  for (let at = since, left = DAY; ; ) {
    const end = hourOf(at, 1, 0, cal.zone);
    if (works(at, cal)) {
      if (end - at >= left) return at + left;
      left -= end - at;
    }
    at = end;
  }
}
// The reminder that is the first to name a reply: the next one after it became overdue, so nothing rings in the middle of a day.
export function dueAt(since, later, cal) {
  const ready = Math.max(overdueAt(since, cal), later ?? 0);
  for (let t = ready; ; t = hourOf(t, 1, 0, cal.zone)) {
    const at = hourOf(t, 0, cal.hour, cal.zone);
    if (works(t, cal) && at >= t) return cal.opens === undefined ? at : ready;
  }
}
// Days off stay for two months after they are over: a reply from before them must not count them as working days.
export const keepOff = (list, today) => list.filter((r) => Date.parse(r.to) >= Date.parse(today) - 60 * DAY);
// The next time the day's reminder goes out: at its hour of a working day, and not on the day "done" that had one. A reply found later
// in the day waits for the next one. With "opens", in tests, it goes out at once.
export function slot(at, cal, done = "") {
  for (let t = at; ; t = hourOf(t, 1, 0, cal.zone)) {
    if (!works(t, cal) || dayKey(t, cal.zone) === done) continue;
    if (cal.opens !== undefined) return t;
    const at = hourOf(t, 0, cal.hour, cal.zone);
    if (t <= at) return at;
  }
}
// One that should have gone out already, because the board was down, still may on the same day until late.
export const stillGood = (at, now, cal) => at > 0 && at <= now && dayKey(at, cal.zone) === dayKey(now, cal.zone) && works(now, cal) && now < hourOf(now, 0, cal.until, cal.zone);
// Somebody away from one day to another, both without work: the day they are back, or null when they are not away now.
export function backFrom(away, now, zone) {
  const today = dayKey(now, zone);
  if (!away || today < away.from || today > away.to) return null;
  for (let t = Date.parse(away.to) + DAY; ; t += DAY) if (new Date(t).getUTCDay() % 6) return new Date(t).toISOString().slice(0, 10);
}
export const morningOf = (day, cal) => { const [y, m, d] = day.split("-").map(Number); return fromWall(y, m, d, cal.hour, 0, cal.zone); };
// "Remind me later": the reminder hour of the next working day.
export function nextMorning(now, cal) {
  for (let n = 1; ; n++) {
    const t = hourOf(now, n, cal.hour, cal.zone);
    if (works(t, cal)) return t;
  }
}
// Calendar days, as a row says it.
export function age(since, now, zone) {
  const n = Math.round((noon(now, zone) - noon(since, zone)) / DAY);
  return n < 1 ? "today" : n === 1 ? "1 day" : `${n} days`;
}
export function dateWords(at, zone) {
  const d = new Date(noon(at, zone));
  return `${"Sun Mon Tue Wed Thu Fri Sat".split(" ")[d.getUTCDay()]} ${d.getUTCDate()} ${"Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(" ")[d.getUTCMonth()]}`;
}
