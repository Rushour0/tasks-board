// A code review written in the body of a question: what parses here gets a page of its own, and the typed yes posts exactly what that page
// shows. No storage and no page here, so node can test it.
const VERDICTS = { "ask for changes": "changes", approve: "approve", "comment only": "comment" };
export const VERDICT = { changes: "Ask for changes", approve: "Approve", comment: "Comment only" };
const MOST_WORDS = 150; // what stands before Details
const LEVELS = { "must fix": "must", "should fix": "should", small: "small" };
const RANK = { must: 0, should: 1, small: 2 };
const LINK = /^\[([^\]]+)\]\((https:\/\/[^\s()]*(?:\([^\s()]*\)[^\s()]*)*)\)$/; // https only
const link = (s) => { const m = LINK.exec(s ?? ""); return m ? { text: m[1].trim(), url: m[2] } : null; };
const FENCE = /^\s*(`{3,}|~{3,})/;

// The lines, with each closed code fence as one entry, so that nothing inside it is read as structure. A fence nobody closed is plain text.
function blocks(body) {
  const lines = String(body ?? "").split(/\r?\n/), out = [];
  for (let n = 0; n < lines.length; n++) {
    const open = FENCE.exec(lines[n])?.[1];
    const end = open ? lines.findIndex((l, k) => k > n && l.trim().startsWith(open) && !l.trim().replaceAll(open[0], "")) : -1;
    if (end < 0) out.push(lines[n]);
    else { out.push({ code: lines.slice(n + 1, end).join("\n") }); n = end; }
  }
  return out;
}

export function parseReview(body) {
  const head = {}, does = [], why = [], checked = [], unchecked = [], comments = [];
  let part = "", verdict = "", comment = null;
  for (const line of blocks(body)) {
    if (typeof line !== "string") { if (part === "comments" && comment) comment.code.push(line.code); continue; }
    const h = /^##\s+(.+?)\s*$/.exec(line)?.[1].toLowerCase();
    if (h && (Object.hasOwn(VERDICTS, h) || ["comments", "checked", "not checked"].includes(h))) {
      part = h; comment = null;
      if (Object.hasOwn(VERDICTS, h)) { part = verdict ? "" : "why"; verdict ||= VERDICTS[h]; }
      continue;
    }
    if (part === "comments") {
      const c = /^###\s+(.*?)\s*$/.exec(line)?.[1];
      if (c !== undefined) {
        const known = /^(must fix|should fix|small)\s*(?::\s*(.*))?$/i.exec(c);
        const where = known ? known[2] ?? "" : c, at = /^(.*?),?\s*\blines?\s+(\d+)$/i.exec(where);
        comments.push(comment = { level: known ? LEVELS[known[1].toLowerCase()] : "small", file: at ? at[1] : where, line: at ? Number(at[2]) : null, text: [], code: [] });
      } else comment?.text.push(line);
      continue;
    }
    if (h) { part = "other"; continue; }
    const words = line.trim();
    if (!words) continue;
    if (!part) {
      const field = /^(PR|Ticket|By|Since|Size):\s*(.*)$/.exec(words);
      if (field) head[field[1]] ??= field[2].trim(); else does.push(words);
    } else if (part === "why") why.push(words);
    else if (part === "checked" || part === "not checked") (part === "checked" ? checked : unchecked).push(words.replace(/^[-*]\s+/, ""));
  }
  const pr = link(head.PR);
  if (!pr || !verdict) return null;
  const review = {
    pr, ticket: link(head.Ticket), by: head.By ?? "", since: /^\d{4}-\d\d-\d\d$/.test(head.Since) ? head.Since : "", size: head.Size ?? "", does: does.join(" "), verdict, why: why.join(" "),
    comments: comments.map((c) => ({ ...c, text: c.text.join("\n").trim(), code: c.code.join("\n\n") })).filter((c) => c.text).map((c, n) => ({ ...c, n })).sort((a, b) => RANK[a.level] - RANK[b.level]),
    checked, unchecked,
  };
  const read = [VERDICT[verdict], review.why, review.does, ...review.comments.map((c) => c.text)].join(" ").split(/\s+/).filter(Boolean).length;
  return { ...review, long: read > MOST_WORDS };
}

// The comments that will be posted, as the person left them.
export const applied = (review, edits) => review.comments.filter((c) => !edits?.out?.includes(c.n)).map((c) => ({ ...c, text: edits?.text?.[c.n] ?? c.text }));
const count = (review, edits) => { const n = applied(review, edits).length; return n ? `${n} comment${n > 1 ? "s" : ""}` : "no comments"; };
const VERBS = { changes: ["Ask for changes", " on "], approve: ["Approve", " "], comment: ["Comment", " on "] };
// The ticket that also gets a note, when the switch is on.
const noted = (review, edits) => (edits?.note && review.ticket) || null;
// What has to be typed yes to, 80 characters at most (120 with the ticket), and the same without the PR for the button. A PR name that
// does not fit gives way to "PR" and its number; the count and the ticket are never cut.
export function wordsOf(review, edits) {
  const [verb, on] = VERBS[review.verdict], ticket = noted(review, edits), end = `, ${count(review, edits)}${ticket ? `, and note it on ${ticket.text}` : ""}`;
  const room = Math.max(0, (ticket ? 120 : 80) - verb.length - on.length - end.length), { text, url } = review.pr, number = /\/pull\/(\d+)/.exec(url)?.[1];
  return `${verb}${on}${text.length <= room ? text : number ? `PR ${number}` : text.slice(0, room).trim()}${end}`;
}
// What the session writes on the ticket.
export function ticketNote(review, edits) {
  const some = applied(review, edits).length ? count(review, edits) : "";
  const what = { changes: ["changes asked", some], approve: ["approved", some], comment: [some || "no comments"] }[review.verdict];
  return `Review of ${review.pr.text}: ${what.filter(Boolean).join(", ")}.`;
}
export const buttonWords = (review, edits) => `${VERBS[review.verdict][0]}, ${count(review, edits)}`;
