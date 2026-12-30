// A mail or message that waits for a typed yes: what may be in it, the person's changes by hand, what is marked as changed, and the
// document the screen shows. What is shown is what is sent: the copy to send is made from the same cleaned words. No storage here.
import { Marked } from "marked";
import { clean, write, textOf, hidden, links, escText, escAttr, safeLink, BLOCK, UNSEEN } from "./clean.js";

export const KINDS = { mail: "Mail", slack: "Slack", github: "GitHub", jira: "Jira" };
export const NOT_THIS_LINE = "Claude has to change this line.";
const HTML_MOST = 100_000, TEXT_MOST = 40_000, FILES_MOST = 25_000_000;
const ADDRESS = /^[A-Za-z0-9._%+'-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$/;
const NAMED = /^([^<>@]{0,80}?)\s*<([^<>\s]+)>$/;
export const address = (s) => { const m = NAMED.exec(s); return ADDRESS.test(m ? m[2] : s); };
const seen = (s) => s.search(UNSEEN) < 0;
const oneLine = (v, most) => (typeof v === "string" && v.trim().length <= most && !/[\r\n\t]/.test(v) && seen(v) ? v.trim() : null);
const FIELDS = ["kind", "from", "to", "cc", "bcc", "subject", "html", "text", "inline", "attachments", "where", "thread"];
const TYPES = /^(image\/(png|jpeg|gif|webp)|application\/pdf|application\/octet-stream|text\/plain|video\/(mp4|quicktime|webm))$/;
export const fileName = (s) => typeof s === "string" && s.length <= 150 && /^[^./\\\n\r\t][^/\\\n\r\t]*$/.test(s) && seen(s);

// What a session sent, checked and cleaned: { message, removed } or { error }. Every field is shown on the page, so no other is taken.
export function readSend(input) {
  if (!input || typeof input !== "object" || Array.isArray(input)) return { error: "send is an object" };
  const unknown = Object.keys(input).filter((k) => !FIELDS.includes(k));
  if (unknown.length) return { error: `unknown field: ${unknown.join(", ").slice(0, 100)}` };
  const { kind } = input, mail = kind === "mail";
  if (!Object.hasOwn(KINDS, kind)) return { error: "kind is mail, slack, github or jira" };
  const message = { kind, from: oneLine(input.from ?? "", 200), to: [], cc: [], bcc: [], subject: oneLine(input.subject ?? "", 200), inline: [], attachments: [], where: oneLine(input.where ?? "", 120), thread: oneLine(input.thread ?? "", 200) };
  for (const k of ["from", "subject", "where", "thread"]) if (message[k] === null) return { error: `${k} is one line of plain text, and not that long` };
  for (const k of ["to", "cc", "bcc"]) {
    const list = input[k] ?? [];
    if (!Array.isArray(list) || list.length > 50) return { error: `${k} is a list, 50 at most` };
    message[k] = list.map((a) => oneLine(a, 200));
    const bad = list[message[k].findIndex((a) => !a || !address(a))];
    if (bad !== undefined) return { error: `not an address in ${k}: ${String(bad).slice(0, 80)}` };
  }
  if (!message.from || (mail && !address(message.from))) return { error: mail ? "from is an address, or Name <address>" : "from is the name it is sent under" };
  if (mail && !(message.to.length + message.cc.length + message.bcc.length)) return { error: "a mail needs someone in to, cc or bcc" };
  if (mail && !message.subject) return { error: "a mail needs a subject" };
  if (!mail && (message.subject || message.to.length + message.cc.length + message.bcc.length)) return { error: "subject, to, cc and bcc are for mail: put the place in where" };
  if (!mail && !message.where) return { error: "where is needed: the channel, the issue or the ticket" };
  const html = typeof input.html === "string" && input.html.trim() ? input.html : "", text = typeof input.text === "string" && input.text.trim() ? input.text : "";
  if (Boolean(html) === Boolean(text)) return { error: "give html or text, one of the two" };
  if (html && !mail) return { error: "only a mail can be html" };
  if (html.length > HTML_MOST || text.length > TEXT_MOST) return { error: `too long: html ${HTML_MOST}, text ${TEXT_MOST} characters at most` };
  let total = 0;
  for (const k of ["inline", "attachments"]) {
    const list = input[k] ?? [];
    if (!Array.isArray(list) || list.length > 20) return { error: `${k} is a list, 20 at most` };
    for (const f of list) {
      if (!(f && fileName(f.name) && /^[0-9a-f]{64}$/.test(f.sha) && Number.isInteger(f.size) && f.size > 0 && TYPES.test(f.type))) return { error: `a file in ${k} is not complete` };
      if (k === "inline" && !(/^[A-Za-z0-9._@-]{1,100}$/.test(f.cid) && f.type.startsWith("image/"))) return { error: "an inline file is a png, jpg, gif or webp with a cid" };
      total += f.size;
      message[k].push({ ...(k === "inline" && { cid: f.cid }), name: f.name, type: f.type, size: f.size, sha: f.sha });
    }
  }
  if (total > FILES_MOST) return { error: "files over 25 MB together" };
  const cids = new Set(message.inline.map((f) => f.cid));
  if (cids.size !== message.inline.length) return { error: "two inline files have the same cid" };
  if (cids.size && !html) return { error: "inline files go with html" };
  let removed = [];
  if (html) {
    const got = clean(html, cids), missing = [...got.asked].find((c) => !cids.has(c));
    if (missing !== undefined) return { error: `the html shows cid:${missing.slice(0, 80)}, which is not in inline` };
    const unused = [...cids].filter((c) => !got.used.has(c));
    if (unused.length) return { error: `the inline file ${unused[0]} is not shown in the html` };
    message.html = write(got.tree);
    removed = got.removed;
    if (!textOf(got.tree).trim() && !got.used.size) return { error: "nothing is left of the html after cleaning" };
  } else {
    message.text = text.replace(/\r\n?/g, "\n");
    if (!seen(message.text)) { removed = ["characters nobody can see"]; message.text = message.text.replace(UNSEEN, ""); }
  }
  return { message, removed };
}
export const filesOf = (m) => (m ? [...m.inline, ...m.attachments] : []);

// ---- blocks of an html mail: each run of words between two block edges ----
const box = (n) => Boolean(n.tag) && (BLOCK.has(n.tag) || n.kids.some(box));
const worded = (n) => n.tag === "img" || Boolean(n.t?.trim()) || (n.kids ?? []).some(worded);
function runs(node, out = [], pre = false) {
  pre ||= node.tag === "pre" || /white-space:pre/.test(node.attrs?.style ?? "");
  let from = 0;
  const end = (to) => { if (node.kids.slice(from, to).some(worded)) out.push({ parent: node, from, to, pre }); };
  node.kids.forEach((k, n) => { if (box(k)) { end(n); runs(k, out, pre); from = n + 1; } });
  end(node.kids.length);
  return out;
}
const nodesOf = (r) => r.parent.kids.slice(r.from, r.to);
// The words of a run as one string, as a browser shows them: a line break is a new line, a picture is one sign. "spans" are the bold
// words, links and so on, each with the part of the string it covers.
function flat(nodes, pre) {
  let text = "";
  const spans = [], pictures = [], last = () => text[text.length - 1];
  const walk = (n) => {
    if (n.t !== undefined) {
      for (const c of n.t) {
        if (pre || !/[ \t\n\f]/.test(c)) text += c;
        else if (text && last() !== " " && last() !== "\n") text += " ";
      }
    } else if (n.tag === "br") text = (!pre && last() === " " ? text.slice(0, -1) : text) + "\n";
    else if (n.tag === "img") { text += "\ufffc"; pictures.push(n); }
    else { const span = { node: n, s: text.length, e: 0 }; spans.push(span); n.kids.forEach(walk); span.e = text.length; }
  };
  nodes.forEach(walk);
  if (!pre && last() === " ") text = text.slice(0, -1);
  for (const s of spans) { s.s = Math.min(s.s, text.length); s.e = Math.min(s.e, text.length); }
  return { text, spans: spans.filter((s) => s.e > s.s), pictures };
}
const shownText = (text) => text.replaceAll("\ufffc", "[picture]");

// The parts of two lists that differ, as [from, to, newFrom, newTo]. "worth" says how much a match counts.
export function hunks(a, b, worth = () => 1) {
  let head = 0, tail = 0;
  while (head < a.length && head < b.length && a[head] === b[head]) head++;
  while (tail < a.length - head && tail < b.length - head && a[a.length - 1 - tail] === b[b.length - 1 - tail]) tail++;
  const x = a.slice(head, a.length - tail), y = b.slice(head, b.length - tail);
  if (!x.length && !y.length) return [];
  if (x.length * y.length > 4e6) return [[head, a.length - tail, head, b.length - tail]];
  const best = Array.from({ length: x.length + 1 }, () => new Float64Array(y.length + 1));
  for (let i = x.length - 1; i >= 0; i--) for (let j = y.length - 1; j >= 0; j--) best[i][j] = Math.max(best[i + 1][j], best[i][j + 1], x[i] === y[j] ? best[i + 1][j + 1] + worth(x[i]) : 0);
  const out = [];
  let i = 0, j = 0, from = null;
  const close = () => { if (from) out.push([from[0] + head, i + head, from[1] + head, j + head]); from = null; };
  while (i < x.length || j < y.length) {
    if (i < x.length && j < y.length && x[i] === y[j] && best[i][j] === best[i + 1][j + 1] + worth(x[i])) { close(); i++; j++; }
    else { from ??= [i, j]; if (j >= y.length || (i < x.length && best[i + 1][j] >= best[i][j + 1])) i++; else j++; }
  }
  close();
  return out;
}
const words = (s) => s.match(/\s+|[\p{L}\p{N}]+|[^\s\p{L}\p{N}]/gu) ?? [];
// New words in a run: bold words, links and breaks stay where their words stay. null when they cannot.
export function retype(nodes, pre, typed) {
  const old = flat(nodes, pre);
  const text = (pre ? typed : typed.replace(/[ \t]+/g, " ").replace(/ ?\n ?/g, "\n").trim()).replaceAll("[picture]", "\ufffc");
  if (!text.trim() || text.split("\ufffc").length - 1 !== old.pictures.length) return null;
  const a = words(old.text), b = words(text), at = (list) => list.reduce((sum, w) => [...sum, sum.at(-1) + w.length], [0]), ai = at(a), bi = at(b);
  const changed = hunks(a, b, (w) => (/^\s/.test(w) ? .01 : w.length)).map(([i, j, k, l]) => [ai[i], ai[j], bi[k], bi[l]]);
  const spans = [], len = old.text.length;
  for (const { node, s, e } of old.spans) {
    let before = 0, inside = 0;
    for (const [from, to, newFrom, newTo] of changed) {
      const grows = newTo - newFrom - (to - from);
      if (from >= s && to <= e && (from < to || ((from > s || s === 0) && (from < e || e === len)))) inside += grows;
      else if (to <= s) before += grows;
      else if (from < e) return null; // the change crosses an edge of it
    }
    // A link stays only while one of its own words does: else it would lead from words it was never on.
    if (node.tag === "a") {
      let kept = old.text.slice(s, e);
      for (const [from, to] of [...changed].reverse()) if (from < e && to > s) kept = kept.slice(0, Math.max(0, from - s)) + " " + kept.slice(Math.max(0, to - s));
      if (!/[\p{L}\p{N}\ufffc]/u.test(kept)) return null;
    }
    const start = s + before, stop = start + e - s + inside;
    if (stop <= start) return null;
    spans.push({ node, s: start, e: stop });
  }
  let picture = 0;
  const plain = (s) => s.split(/([\n\ufffc])/).filter(Boolean).map((p) => (p === "\n" ? { tag: "br", attrs: {}, kids: [] } : p === "\ufffc" ? old.pictures[picture++] : { t: p }));
  let next = 0;
  const build = (from, to) => {
    const out = [];
    let here = from;
    while (next < spans.length && spans[next].s >= from && spans[next].e <= to) {
      const span = spans[next++];
      if (span.s < here) return out;
      out.push(...plain(text.slice(here, span.s)), { ...span.node, kids: build(span.s, span.e) });
      here = span.e;
    }
    out.push(...plain(text.slice(here, to)));
    return out;
  };
  const made = build(0, text.length);
  return next === spans.length ? made : null;
}

// ---- a text message: its paragraphs, each kept with what stood before it ----
function paragraphs(text) {
  const parts = text.split(/(\n[ \t]*\n\s*)/), out = [];
  let open = false;
  for (let n = 0; n < parts.length; n += 2) {
    if (open) out.at(-1).body += parts[n - 1] + parts[n];
    else out.push({ gap: parts[n - 1] ?? "", body: parts[n] });
    for (const line of parts[n].split("\n")) if (/^\s*(```|~~~)/.test(line)) open = !open;
  }
  return out;
}
const joined = (list) => list.map((p) => p.gap + p.body).join("");

// ---- the person's changes, one after the other, on a copy of what the session sent ----
// A change is { block, text } or { field: "subject" | "to" | "cc", text }. Gives the message, or { error }.
export function change(message, edit) {
  const m = structuredClone(message), text = String(edit.text ?? "").replace(/\r\n?/g, "\n").replace(UNSEEN, "").trim();
  if (edit.field) {
    if (m.kind !== "mail" || !["subject", "to", "cc"].includes(edit.field)) return { error: "That change was not understood." };
    if (edit.field === "subject") {
      if (!text || text.length > 200 || text.includes("\n")) return { error: "A subject is one line, 200 characters at most." };
      return { message: { ...m, subject: text }, was: m.subject };
    }
    const list = text.split(/[,;\n]+/).map((a) => a.trim()).filter(Boolean), bad = list.find((a) => !address(a) || a.length > 200);
    if (bad) return { error: `Not an address: ${bad.slice(0, 80)}` };
    const made = { ...m, [edit.field]: list };
    if (list.length > 50 || !(made.to.length + made.cc.length + made.bcc.length)) return { error: "Someone has to get it." };
    return { message: made, was: m[edit.field].join(", ") };
  }
  if (!text || text.length > 4000) return { error: "A part takes 1 to 4000 characters." };
  if (m.text !== undefined) {
    const list = paragraphs(m.text), p = list[edit.block];
    if (!p) return { error: "That part is not there." };
    const was = p.body;
    p.body = text;
    return { message: { ...m, text: joined(list) }, was };
  }
  const tree = clean(m.html, new Set(m.inline.map((f) => f.cid))).tree, run = runs(tree)[edit.block];
  if (!run) return { error: "That part is not there." };
  const was = shownText(flat(nodesOf(run), run.pre).text), made = retype(nodesOf(run), run.pre, text);
  if (!made) return { error: NOT_THIS_LINE };
  run.parent.kids.splice(run.from, run.to - run.from, ...made);
  return { message: { ...m, html: write(tree) }, was };
}
export const changed = (message, edits = []) => edits.reduce((m, e) => change(m, e).message ?? m, message);
// The copy to send, always with its fields in this order, so that one message has one mark.
export function copyOf(message, edits) {
  const m = changed(message, edits);
  return Object.fromEntries(FIELDS.filter((k) => m[k] !== undefined).map((k) => [k, m[k]]));
}
export async function markOf(copy) {
  const sum = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(JSON.stringify(copy)));
  return [...new Uint8Array(sum)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

// ---- how each kind draws its words ----
const link = (url, label = url) => `<a href="${escAttr(url)}">${label}</a>`;
const DEFINITION = /^ {0,3}\[[^\]\n]{1,200}\]:[ \t]*\S.*$/gm;
// GitHub and Jira take Markdown. Raw HTML is shown as the letters it is, and a picture from outside as its address.
function markdown(source, all, unseen) {
  const md = new Marked({ gfm: true, breaks: true, renderer: {
    html: ({ text }) => escText(text),
    checkbox: ({ checked }) => (checked ? "☑ " : "☐ "),
    link({ href, title, tokens, raw }) {
      if (title) unseen.add(`Link title: ${title}`);
      return safeLink(href) ? link(href, this.parser.parseInline(tokens)) : escText(raw);
    },
    image: ({ href, text }) => (safeLink(href) ? `[picture: ${escText(text)} ${link(href, escText(href))}]` : escText(`![${text}](${href})`)),
  } });
  for (const info of source.matchAll(/^\s*(?:```|~~~)[ \t]*\S+[ \t]+(.+)$/gm)) unseen.add(info[1]);
  const defined = (all.match(DEFINITION) ?? []).join("\n");
  return md.parse(source + (defined && "\n\n" + defined));
}
// Slack's own marks: *bold*, _italic_, ~struck~, `code`, > quote, <address|words>, <@name>.
export function mrkdwn(source) {
  const kept = [], keep = (html) => `\u0000${kept.push(html) - 1}\u0000`;
  const esc = (s) => escText(s.replace(/&(amp|lt|gt);/g, (_, n) => ({ amp: "&", lt: "<", gt: ">" })[n]));
  const at = (name) => keep(`<span style="color:#1264a3;background-color:#e8f5fa">${esc(name)}</span>`);
  let s = source.replaceAll("\u0000", "")
    .replace(/```\n?([\s\S]*?)\n?```/g, (_, code) => keep(`<pre>${esc(code)}</pre>`))
    .replace(/`([^`\n]+)`/g, (_, code) => keep(`<code>${esc(code)}</code>`))
    .replace(/<([^<>\n]+)>/g, (all, inner) => {
      const bar = inner.indexOf("|"), to = bar < 0 ? inner : inner.slice(0, bar), name = bar < 0 ? "" : inner.slice(bar + 1);
      if (safeLink(to)) return keep(link(to, esc(name || to)));
      if (/^[@#]/.test(to)) return at(to[0] + (name || to.slice(1)).replace(/^[@#]/, ""));
      if (/^!(here|channel|everyone)$/.test(to)) return at("@" + to.slice(1));
      return keep(esc(all));
    })
    .replace(/https?:\/\/[^\s<>\u0000]+[^\s<>\u0000.,:;!?)'"*_~]/g, (url) => keep(link(url, esc(url))))
    .replace(/(^|[\s(])(@[\p{L}\p{N}][\p{L}\p{N}._-]*[\p{L}\p{N}])/gmu, (_, before, name) => before + at(name));
  const quoted = s.split("\n").map((l) => /^(?:&gt;|>) ?(.*)$/.exec(l));
  s = esc(s);
  for (const [mark, tag] of [["\\*", "b"], ["_", "i"], ["~", "s"]]) s = s.replace(new RegExp(`(^|[^\\p{L}\\p{N}])${mark}(?=\\S)([^\\n]{0,400}?\\S)${mark}(?![\\p{L}\\p{N}])`, "gmu"), `$1<${tag}>$2</${tag}>`);
  const lines = s.split("\n").map((l, n) => (quoted[n] ? `<blockquote>${l.replace(/^&gt; ?/, "")}</blockquote>` : l));
  s = lines.join("\n").replace(/<\/blockquote>\n<blockquote>/g, "<br>").replace(/<\/blockquote>\n/g, "</blockquote>").replace(/\n/g, "<br>");
  for (let n = 0; n < 3; n++) s = s.replace(/\u0000(\d+)\u0000/g, (_, k) => kept[k]);
  return s;
}
const plainMail = (s) => `<p>${escText(s).replace(/https?:\/\/[^\s<>]+[^\s<>.,:;!?)'"]/g, (u) => link(u.replaceAll("&amp;", "&"), u)).replace(/\n/g, "<br>")}</p>`;

// The message as a tree with its blocks: [{ sig, text, plain, el }]. "el" holds what is drawn for the block, "sig" says if it changed.
function drawn(m, unseen = new Set()) {
  if (m.text === undefined) {
    const cids = new Set(m.inline.map((f) => f.cid)), tree = clean(m.html, cids).tree, pictures = new Map(m.inline.map((f) => [f.cid, f.sha]));
    const blocks = runs(tree).map((run) => {
      const nodes = nodesOf(run), got = flat(nodes, run.pre);
      return { run, nodes, sig: write({ tag: "", kids: nodes }).replace(/cid:([A-Za-z0-9._@-]+)/g, (_, c) => pictures.get(c)), text: /[^\s\ufffc]/.test(got.text) ? shownText(got.text) : "", plain: shownText(got.text) };
    });
    // From the last to the first, so that the places of those before stay right.
    for (const b of [...blocks].reverse()) {
      const { parent, from, to } = b.run;
      if (parent.tag && from === 0 && to === parent.kids.length) b.el = parent;
      else parent.kids.splice(from, to - from, (b.el = { tag: "span", attrs: {}, kids: b.nodes }));
    }
    return { tree, blocks, all: write({ tag: "", kids: tree.kids }) };
  }
  const tree = { tag: "", kids: [] }, list = paragraphs(m.text);
  const blocks = list.map(({ body }) => {
    const html = m.kind === "mail" ? plainMail(body) : m.kind === "slack" ? mrkdwn(body) : markdown(body, m.text, unseen);
    const el = { tag: "div", attrs: {}, kids: clean(html).tree.kids };
    tree.kids.push(el);
    return { sig: body, text: body, plain: textOf(el).trim() || body, el };
  });
  if (m.kind === "github" || m.kind === "jira") for (const d of m.text.match(DEFINITION) ?? []) unseen.add(d.trim());
  return { tree, blocks, all: m.text };
}

const mark = (tag, cls, kids) => ({ tag, attrs: {}, extra: { class: cls }, kids });
const listed = (v) => (Array.isArray(v) ? v.map((x) => x.name ?? x).join(", ") : v);
// Everything the screen needs. "before" is what the person saw last, or nothing when nothing has changed since.
export function view(message, before) {
  const unseen = new Set(), now = drawn(message, unseen), was = before && drawn(before);
  const made = { kind: message.kind, fields: {}, changes: 0, look: false, newLinks: [], hidden: [], odd: [], tree: now.tree, blocks: now.blocks };
  made.hidden = message.text === undefined ? hidden(now.tree) : [...unseen].map((t) => t.slice(0, 200)).slice(0, 20);
  for (const l of links(now.tree)) if (l.odd) { l.node.extra = { class: "odd" }; made.odd.push({ words: l.words.slice(0, 200), href: l.href }); }
  now.blocks.forEach((b, n) => (b.el.extra = { ...b.el.extra, "data-b": n, ...(b.text && { "data-t": b.text }) }));
  if (!was) return made;
  for (const k of ["from", "to", "cc", "bcc", "subject", "where", "thread", "attachments"]) {
    const key = (v) => JSON.stringify(k === "attachments" ? v.map((f) => [f.name, f.sha]) : v);
    if (key(message[k]) !== key(before[k])) { made.fields[k] = listed(before[k]); made.changes++; }
  }
  const parts = hunks(was.blocks.map((b) => b.sig), now.blocks.map((b) => b.sig));
  for (const [from, to, newFrom, newTo] of parts) {
    made.changes++;
    const old = was.blocks.slice(from, to).map((b) => b.plain).join("\n");
    const struck = old ? [mark("span", "was", [{ raw: escText(old).replace(/\n/g, "<br>") }])] : [];
    for (const b of now.blocks.slice(newFrom, newTo)) b.el.kids = [mark("span", "now", b.el.kids)];
    const near = now.blocks[newFrom] ?? now.blocks[newFrom - 1];
    if (!near) now.tree.kids.push(...struck);
    else if (newFrom < now.blocks.length) near.el.kids.unshift(...struck);
    else near.el.kids.push(...struck);
  }
  const old = new Set(links(was.tree).map((l) => l.href));
  made.newLinks = [...new Set(links(now.tree).map((l) => l.href))].filter((h) => !old.has(h));
  // Something differs that no line shows: colors or spacing around the words.
  if (!made.changes && was.all !== now.all) { made.look = true; made.changes = 1; }
  return made;
}

// The document inside the frame. It may load nothing but its own pictures and runs nothing: the frame has no scripts either.
const BASE = "html{background:#fff;color-scheme:light}body{margin:0;font:15px/1.6 Arial,Helvetica,sans-serif;color:#24333e;overflow-wrap:break-word}" +
  "#m{display:flow-root;padding:2px 0}#m>:first-child{margin-top:0}p{margin:0 0 16px}img{max-width:100%;height:auto}table{max-width:100%}pre{white-space:pre-wrap;background:#f6f8fa;padding:10px 12px;border-radius:6px;font-size:13px}code{font:13px ui-monospace,Menlo,monospace}" +
  "a,a[data-href]{color:#0b57d0;text-decoration:underline;cursor:pointer}a.odd{outline:2px solid #b3261e;outline-offset:2px;border-radius:3px}" +
  "span.was{display:block;color:#8b9298;text-decoration:line-through}span.now{background:#dff1e8;box-shadow:0 0 0 4px #dff1e8;border-radius:4px;-webkit-box-decoration-break:clone;box-decoration-break:clone}";
const LOOK = {
  mail: "", slack: "body{font:15px/1.47 system-ui,-apple-system,sans-serif;color:#1d1c1d}#m>div{margin:0 0 8px}#m :is(div,p):first-child{margin-top:0}#m p:last-child{margin-bottom:0}a[data-href]{color:#1264a3;text-decoration:none}code{color:#c01343;background:#f4f4f4;border:1px solid #ddd;border-radius:3px;padding:1px 4px}pre code{color:inherit}blockquote{margin:0;padding-left:12px;border-left:4px solid #ddd}",
  github: "body{font:14px/1.5 -apple-system,system-ui,sans-serif;color:#1f2328}p,ul,ol,pre,blockquote,table{margin:0 0 14px}code{background:#eff1f3;border-radius:6px;padding:2px 5px}pre code{background:none;padding:0}a[data-href]{color:#0969da}blockquote{padding:0 14px;color:#59636e;border-left:4px solid #d1d9e0}ul,ol{padding-left:24px}h1,h2,h3{margin:8px 0 12px;line-height:1.25}td,th{border:1px solid #d1d9e0;padding:5px 10px}table{border-collapse:collapse}",
};
LOOK.jira = LOOK.github.replace("#1f2328", "#172b4d").replace("#0969da", "#0c66e4");
export function screen(made, message, at) {
  const files = new Map(message.inline.map((f) => [f.cid, f.sha]));
  const shown = (n) => {
    if (!n.tag && n.tag !== "") return n;
    const out = { ...n, attrs: { ...n.attrs }, kids: n.kids.map(shown) };
    if (n.tag === "a" && n.attrs.href) { out.attrs["data-href"] = n.attrs.href; delete out.attrs.href; }
    if (n.tag === "img" && n.attrs.src.startsWith("cid:")) out.attrs.src = `${at.origin}${at.path}/mail/${files.get(n.attrs.src.slice(4))}`;
    return out;
  };
  const csp = `default-src 'none'; img-src data: ${at.origin}${at.path}/mail/; style-src 'unsafe-inline'`;
  return `<!doctype html><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="${escAttr(csp)}"><style>${BASE}${LOOK[message.kind]}</style><div id="m">${write(shown(made.tree))}</div>`;
}
