// HTML from a session is not trusted. It is read here into a small tree and written out again from scratch: only the tags, attributes
// and styles named below can come out, and every word and value is escaped. So what a browser makes of the result holds nothing else.
// No DOM and no storage here, so node can test it.
const TAGS = new Set("a b strong i em u s strike del ins br hr p div span h1 h2 h3 h4 h5 h6 ul ol li table thead tbody tfoot tr td th caption colgroup col img blockquote pre code center font small big sub sup figure figcaption".split(" "));
const VOID = new Set("br hr img col input meta link base area embed source track param keygen frame wbr".split(" "));
const RAW = new Set("script style textarea title xmp iframe noembed noframes noscript plaintext".split(" ")); // their inside is not HTML
const WHOLE = new Set("svg math template object applet video audio canvas select button".split(" ")); // dropped with all that is in them
export const BLOCK = new Set("p div h1 h2 h3 h4 h5 h6 ul ol li table thead tbody tfoot tr td th caption colgroup col blockquote pre center hr figure figcaption".split(" "));
const WORDS = { script: "a script", style: "a style block", iframe: "a frame", frame: "a frame", svg: "a drawing (svg)", math: "a formula", template: "a hidden part",
  object: "an embedded object", embed: "an embedded object", applet: "an embedded object", video: "a video", audio: "a sound", canvas: "a drawing", form: "a form",
  input: "a form field", select: "a form field", button: "a button", textarea: "a form field", noscript: "a part for no scripts", base: "a base address", link: "an outside file" };
// Direction marks and "tag" letters: they change how words read, or nobody can see them.
export const UNSEEN = /[\u0000-\u0008\u000b\u000c\u000e-\u001f\u007f-\u009f\u202a-\u202e\u2066-\u2069]|\udb40[\udc00-\udc7f]/g;

const NAMED = Object.fromEntries(("amp & lt < gt > quot \" apos ' nbsp \u00a0 copy © reg ® trade ™ hellip … mdash — ndash – lsquo ‘ rsquo ’ ldquo “ rdquo ” sbquo ‚ bdquo „ laquo « raquo » bull • middot · " +
  "euro € pound £ yen ¥ cent ¢ deg ° plusmn ± times × divide ÷ frac12 ½ frac14 ¼ frac34 ¾ sect § para ¶ larr ← rarr → uarr ↑ darr ↓ check ✓ star ☆ hearts ♥ shy \u00ad zwj \u200d zwnj \u200c ensp \u2002 emsp \u2003 thinsp \u2009 " +
  "agrave à aacute á acirc â atilde ã auml ä aring å aelig æ ccedil ç egrave è eacute é ecirc ê euml ë igrave ì iacute í icirc î iuml ï ntilde ñ ograve ò oacute ó ocirc ô otilde õ ouml ö oslash ø ugrave ù uacute ú ucirc û uuml ü yacute ý szlig ß " +
  "Agrave À Aacute Á Auml Ä Aring Å Ccedil Ç Egrave È Eacute É Ntilde Ñ Ouml Ö Oslash Ø Uuml Ü iexcl ¡ iquest ¿").split(" ").reduce((all, x, n, list) => (n % 2 ? all : [...all, [x, list[n + 1]]]), []));
const C1 = "€\u0081‚ƒ„…†‡ˆ‰Š‹Œ\u008dŽ\u008f\u0090‘’“”•–—˜™š›œ\u009džŸ";
const decode = (s) => s.replace(/&(?:#[xX]([0-9a-fA-F]+);?|#(\d+);?|([a-zA-Z][a-zA-Z0-9]*);)/g, (all, hex, dec, name) => {
  if (name) return Object.hasOwn(NAMED, name) ? NAMED[name] : all;
  const n = hex ? parseInt(hex, 16) : Number(dec);
  return n >= 128 && n < 160 ? C1[n - 128] : !n || n > 0x10ffff || (n >= 0xd800 && n < 0xe000) ? "\ufffd" : String.fromCodePoint(n);
});
export const escText = (s) => s.replace(/[&<>\u00a0]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", "\u00a0": "&nbsp;" })[c]);
export const escAttr = (s) => String(s).replace(/[&<>"'\u00a0]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;", "\u00a0": "&nbsp;" })[c]);

// ---- styles ----
const NAMES = { black: "000000", white: "ffffff", red: "ff0000", green: "008000", blue: "0000ff", yellow: "ffff00", orange: "ffa500", purple: "800080", gray: "808080", grey: "808080", silver: "c0c0c0",
  maroon: "800000", olive: "808000", lime: "00ff00", aqua: "00ffff", teal: "008080", navy: "000080", fuchsia: "ff00ff", pink: "ffc0cb", brown: "a52a2a", gold: "ffd700", beige: "f5f5dc", ivory: "fffff0",
  snow: "fffafa", whitesmoke: "f5f5f5", lightgray: "d3d3d3", lightgrey: "d3d3d3", darkgray: "a9a9a9", darkgrey: "a9a9a9", dimgray: "696969" };
// [red, green, blue, how solid], or null for anything that is no plain color.
export function color(v) {
  let s = String(v ?? "").trim().toLowerCase();
  if (s === "transparent") return [0, 0, 0, 0];
  if (Object.hasOwn(NAMES, s)) s = "#" + NAMES[s];
  const hex = /^#?([0-9a-f]{3,8})$/.exec(s)?.[1];
  if (hex && [3, 4, 6, 8].includes(hex.length)) {
    const long = hex.length < 6 ? [...hex].map((c) => c + c).join("") : hex;
    const [r, g, b, a = 255] = long.match(/../g).map((x) => parseInt(x, 16));
    return [r, g, b, a / 255];
  }
  const fn = /^(rgb|hsl)a?\(([\d.%,\s/]+)\)$/.exec(s);
  if (!fn) return null;
  const n = fn[2].split(/[\s,/]+/).filter(Boolean), solid = n[3] === undefined ? 1 : parseFloat(n[3]) / (n[3].endsWith("%") ? 100 : 1);
  if (n.length < 3) return null;
  if (fn[1] === "rgb") return [...n.slice(0, 3).map((x) => parseFloat(x) * (x.endsWith("%") ? 2.55 : 1)), solid];
  const [h, sat, light] = n.map(parseFloat), a = (sat / 100) * Math.min(light / 100, 1 - light / 100);
  return [...[0, 8, 4].map((k) => { const x = (k + h / 30) % 12; return 255 * (light / 100 - a * Math.max(-1, Math.min(x - 3, 9 - x, 1))); }), solid];
}
const PROPS = new Set(("color background-color background font font-family font-size font-style font-weight font-variant text-align text-decoration text-transform line-height letter-spacing word-spacing " +
  "margin margin-top margin-right margin-bottom margin-left padding padding-top padding-right padding-bottom padding-left border border-top border-right border-bottom border-left border-color border-style border-width border-radius " +
  "border-collapse border-spacing width height max-width min-width max-height display vertical-align white-space list-style list-style-type visibility opacity table-layout word-break overflow-wrap").split(" "));
const DISPLAY = new Set("block inline inline-block table table-row table-cell list-item none".split(" "));
function declarations(text) {
  const out = [];
  let at = 0, quote = "";
  for (let n = 0; n <= text.length; n++) {
    const c = text[n];
    if (quote) { if (c === quote) quote = ""; if (c !== undefined) continue; }
    if (c === '"' || c === "'") quote = c;
    else if (c === ";" || c === undefined) { out.push(text.slice(at, n)); at = n + 1; }
  }
  return out;
}
export const styleOf = (text) => Object.fromEntries(declarations(text ?? "").map((d) => [d.slice(0, d.indexOf(":")).trim().toLowerCase(), d.slice(d.indexOf(":") + 1).trim()]).filter(([k]) => k));
function cleanStyle(text, gone) {
  const out = [];
  for (const d of declarations(text)) {
    const colon = d.indexOf(":"), prop = d.slice(0, colon).trim().toLowerCase(), value = d.slice(colon + 1).replace(/!\s*important\s*$/i, "").trim().replace(/\s+/g, " ");
    if (colon < 0 || !value) continue;
    // No backslashes, no comments, no functions but colors (so no url() or expression()), no negative numbers, nothing huge.
    let ok = PROPS.has(prop) && /^[\w #%.,'"()+-]{1,200}$/.test(value) && [...value.matchAll(/([\w-]*)\(/g)].every((m) => /^(rgb|rgba|hsl|hsla)$/i.test(m[1])) &&
      !/(^|[\s,(])-[\d.]/.test(value) && !(value.match(/\d+(\.\d+)?/g) ?? []).some((x) => Number(x) > 1200 && !/color|background|border|font-weight/.test(prop)) && (value.match(/["']/g) ?? []).length % 2 === 0;
    if (prop === "display") ok &&= DISPLAY.has(value.toLowerCase());
    if (prop === "background") ok &&= color(value) !== null;
    if (ok) out.push(`${prop}:${value}`);
    else gone.add(prop === "position" ? "a fixed position" : /url\(/i.test(value) ? "a picture from outside" : "some styling");
  }
  return out.join(";");
}

// ---- links and pictures ----
export function safeLink(href) {
  const s = String(href).trim();
  if (!/^(https?:\/\/|mailto:)/i.test(s)) return null;
  try { const u = new URL(s); return ["http:", "https:", "mailto:"].includes(u.protocol) ? u.href : null; } catch { return null; }
}
const DATA = /^data:image\/(png|jpeg|gif|webp);base64,[A-Za-z0-9+/=\s]+$/i;
const size = (v) => (/^\d{1,4}%?$/.test(v) && parseInt(v, 10) <= 1200 ? v : null);
const oneOf = (...list) => (v) => (list.includes(v.toLowerCase()) ? v.toLowerCase() : null);
const tint = (v) => (color(v) ? v : null);
const cell = { width: size, height: size, align: oneOf("left", "center", "right", "justify"), valign: oneOf("top", "middle", "bottom", "baseline"), bgcolor: tint, colspan: size, rowspan: size };
const ATTRS = {
  a: { href: safeLink },
  img: { src: (v, cids) => (DATA.test(v) ? v.replace(/\s/g, "") : /^cid:/i.test(v) && cids.has(v.slice(4)) ? "cid:" + v.slice(4) : null), alt: (v) => v.slice(0, 200), width: size, height: size },
  table: { ...cell, cellpadding: size, cellspacing: size, border: size }, td: cell, th: cell, tr: cell, tbody: cell, thead: cell, tfoot: cell, col: { width: size, span: size },
  font: { color: tint, size: (v) => (/^[+-]?[1-7]$/.test(v) ? v : null), face: (v) => (/^[\w ,'-]{1,80}$/.test(v) ? v : null) },
  ol: { start: size, type: (v) => (/^[1aAiI]$/.test(v) ? v : null) }, div: { align: cell.align }, p: { align: cell.align }, h1: { align: cell.align }, h2: { align: cell.align }, h3: { align: cell.align },
};
const SILENT = /^(class|id|role|lang|dir|title|name|target|rel|xmlns|xml:.*|data-.*|aria-.*|hspace|vspace|nowrap|bordercolor|text|link|vlink|alink|leftmargin|topmargin|marginwidth|marginheight|loading|decoding|x-.*|v:.*|o:.*)$/;

// ---- reading ----
// One step at a time, so that no input can make this slow: what comes next in a tag is a name, a value, or its end.
const NAME = /<\/?([a-zA-Z][^\s/>]*)/y, GAP = /[\s/]*/y, ATTR = /([^\s/>][^\s/>=]*)(\s*=\s*)?/y, VALUE = /"([^"]*)"|'([^']*)'|([^\s>"'][^\s>]*)/y;
function tag(html, from) {
  const at = (re, n) => { re.lastIndex = n; return re.exec(html); };
  const head = at(NAME, from), attrs = {};
  let n = from + head[0].length;
  for (;;) {
    n += at(GAP, n)[0].length;
    if (html[n] === ">") return { name: head[1].toLowerCase(), attrs, end: n + 1 };
    const a = at(ATTR, n);
    if (!a) return null;
    n += a[0].length;
    let value = "";
    if (a[2]) {
      const v = at(VALUE, n);
      if (v) { value = v[1] ?? v[2] ?? v[3]; n += v[0].length; } else if (html[n] !== ">") return null;
    }
    const k = a[1].toLowerCase();
    if (!Object.hasOwn(attrs, k)) Object.defineProperty(attrs, k, { value: decode(value), enumerable: true });
  }
}
function* tokens(html, gone) {
  let at = 0, text = 0;
  while (at < html.length) {
    const lt = html.indexOf("<", at);
    if (lt < 0) break;
    const next = html[lt + 1] ?? "";
    const comment = html.startsWith("<!--", lt), odd = comment || next === "!" || next === "?" || (next === "/" && !/[a-zA-Z]/.test(html[lt + 2] ?? ""));
    if (!odd && !/[a-zA-Z/]/.test(next)) { at = lt + 1; continue; } // a "<" that is only a sign
    if (lt > text) yield { text: html.slice(text, lt) };
    if (odd) {
      const end = comment ? html.indexOf("-->", lt + 4) : html.indexOf(">", lt + 2);
      at = text = end < 0 ? html.length : end + (comment ? 3 : 1);
      continue;
    }
    const m = tag(html, lt);
    if (!m) { gone.add("a broken tag and what followed it"); return; }
    at = text = m.end;
    const { name, attrs } = m;
    if (next === "/") { yield { end: name }; continue; }
    yield { start: name, attrs };
    if (!RAW.has(name)) continue;
    const close = new RegExp(`</${name}(?=[\\s/>])`, "ig");
    close.lastIndex = at;
    const found = name === "plaintext" ? null : close.exec(html);
    at = text = found ? found.index : html.length;
  }
  if (text < html.length) yield { text: html.slice(text) };
}

// Gives back the tree and what was taken out, in words. "cids" are the pictures that travel with the mail.
export function clean(source, cids = new Set()) {
  const gone = new Set(), root = { tag: "", kids: [] }, stack = [root], used = new Set(), asked = new Set();
  let skip = "", deep = 0;
  const top = () => stack.at(-1);
  // Close what a browser would close by itself, so that it builds the same tree from what comes out.
  const shut = (which, until) => { for (let n = stack.length - 1; n > 0; n--) { if (which.includes(stack[n].tag)) return void (stack.length = n); if (until.includes(stack[n].tag)) return; } };
  for (const t of tokens(String(source).replace(/\r\n?/g, "\n"), gone)) {
    if (skip) {
      if (t.start === skip) deep++;
      if (t.end === skip && !--deep) skip = "";
      continue;
    }
    if (t.text !== undefined) {
      let words = decode(t.text);
      if (words.search(UNSEEN) >= 0) { gone.add("characters nobody can see"); words = words.replace(UNSEEN, ""); }
      if (words) top().kids.push({ t: words });
      continue;
    }
    if (t.end !== undefined) {
      const n = stack.findLastIndex((x) => x.tag === (t.end === "body" ? "div" : t.end));
      if (t.end === "br") top().kids.push({ tag: "br", attrs: {}, kids: [] });
      else if (n > 0 && t.end !== "body") stack.length = n;
      continue;
    }
    let name = t.start;
    if (RAW.has(name) || WHOLE.has(name)) {
      if (name !== "title") gone.add(WORDS[name] ?? "a part that could not be shown");
      if (WHOLE.has(name)) { skip = name; deep = 1; }
      continue;
    }
    if (name === "meta" && /refresh/i.test(t.attrs["http-equiv"] ?? "")) gone.add("a page reload");
    if (name === "body") name = "div"; // its colors stay
    if (!TAGS.has(name)) { if (Object.hasOwn(WORDS, name)) gone.add(WORDS[name]); continue; }
    if (BLOCK.has(name)) shut(["p"], ["td", "th", "table", "div", "li", "blockquote"]);
    if (name === "li") shut(["li"], ["ul", "ol"]);
    if (name === "tr") shut(["tr"], ["table"]);
    if (name === "td" || name === "th") shut(["td", "th"], ["tr", "table"]);
    if (["thead", "tbody", "tfoot"].includes(name)) shut(["thead", "tbody", "tfoot"], ["table"]);
    if (/^h\d$/.test(name)) shut(["h1", "h2", "h3", "h4", "h5", "h6"], ["div", "td"]);
    if (name === "a") shut(["a"], []);
    const attrs = {}, rules = ATTRS[name] ?? {};
    if (name === "img" && /^cid:/i.test(t.attrs.src ?? "")) asked.add(t.attrs.src.slice(4));
    for (const [k, v] of Object.entries(t.attrs)) {
      if (k === "style") { const s = cleanStyle(v, gone); if (s) attrs.style = s; continue; }
      if (k === "bgcolor" && name === "div") { if (color(v)) attrs.style = [`background-color:${v}`, attrs.style].filter(Boolean).join(";"); continue; }
      const kept = Object.hasOwn(rules, k) ? rules[k](v, cids) : undefined;
      if (kept !== null && kept !== undefined) attrs[k] = kept;
      else if (k.startsWith("on")) gone.add("a script");
      else if (k === "href") gone.add("a link that is not a web or mail address");
      else if (k === "src") gone.add(/^(https?:)?\/\//i.test(v) ? "a picture from outside" : /^cid:/i.test(v) ? "a picture that is not attached" : "a picture");
      else if (!SILENT.test(k) && !(k === "align" || k === "valign")) gone.add("some styling");
    }
    if (name === "img") { if (!attrs.src) continue; if (attrs.src.startsWith("cid:")) used.add(attrs.src.slice(4)); }
    const node = { tag: name, attrs, kids: [] };
    if (!VOID.has(name) && stack.length >= 60) continue; // deeper than any mail: the words stay, the box goes
    top().kids.push(node);
    if (!VOID.has(name)) stack.push(node);
  }
  if (skip) gone.add("everything after " + (WORDS[skip] ?? "an open tag"));
  return { tree: root, removed: [...gone], used, asked };
}

// Back to HTML. A node may carry "extra" attributes and "raw" markup, both made by this board for the screen only, never sent.
export function write(n) {
  if (n.t !== undefined) return escText(n.t);
  if (n.raw !== undefined) return n.raw;
  const inner = (n.kids ?? []).map(write).join("");
  if (!n.tag) return inner;
  const attrs = Object.entries({ ...n.attrs, ...n.extra }).map(([k, v]) => ` ${k}="${escAttr(v)}"`).join("");
  return VOID.has(n.tag) ? `<${n.tag}${attrs}>` : `<${n.tag}${attrs}>${n.tag === "pre" && inner.startsWith("\n") ? "\n" : ""}${inner}</${n.tag}>`;
}
export const textOf = (n) => n.t ?? (n.tag === "br" ? "\n" : n.tag === "img" ? n.attrs.alt ?? "" : (n.kids ?? []).map(textOf).join(BLOCK.has(n.tag) ? " " : ""));

// ---- what a person cannot see ----
const SIZES = { "xx-small": 9, "x-small": 10, small: 13, medium: 16, large: 18, "x-large": 24, "xx-large": 32 };
const FONT = [10, 10, 13, 16, 18, 24, 32, 48];
const GROWS = { h1: 2, h2: 1.5, h3: 1.17, small: .83, sub: .83, sup: .83, big: 1.2 };
function sized(v, now) {
  const m = /^([\d.]+)(px|pt|em|rem|%)?$/.exec(v.toLowerCase());
  if (!m) return Object.hasOwn(SIZES, v) ? SIZES[v] : v === "smaller" ? now * .83 : now;
  const n = Number(m[1]);
  return m[2] === "pt" ? n * 1.33 : m[2] === "em" ? n * now : m[2] === "%" ? (n / 100) * now : m[2] === "rem" ? n * 16 : n;
}
const over = ([r, g, b, a], under) => [r, g, b].map((x, n) => x * a + under[n] * (1 - a));
const light = (c) => c.map((x) => { x /= 255; return x <= .03928 ? x / 12.92 : ((x + .055) / 1.055) ** 2.4; }).reduce((sum, x, n) => sum + x * [.2126, .7152, .0722][n], 0);
export const faint = (ink, paper) => { const [a, b] = [light(over(ink, paper)), light(paper)].sort((x, y) => y - x); return (a + .05) / (b + .05) < 1.25; };
export function hidden(tree) {
  const found = [];
  const walk = (n, at) => {
    if (n.t !== undefined) {
      if (n.t.trim() && (at.gone || at.unseen || at.size < 6 || at.opacity < .15 || faint(at.ink, at.paper))) found.push(n.t.trim().replace(/\s+/g, " "));
      return;
    }
    const s = styleOf(n.attrs?.style), next = { ...at };
    if (GROWS[n.tag]) next.size *= GROWS[n.tag];
    if (n.tag === "font") { if (n.attrs.size) next.size = FONT[Math.max(1, Math.min(7, /^[+-]/.test(n.attrs.size) ? 3 + Number(n.attrs.size) : Number(n.attrs.size)))]; if (color(n.attrs.color)) next.ink = color(n.attrs.color); }
    if (s.font) { const px = /(?:^|\s)([\d.]+(?:px|pt|em|%))(?:\/|\s|$)/.exec(s.font)?.[1]; if (px) next.size = sized(px, next.size); }
    if (s["font-size"]) next.size = sized(s["font-size"], next.size);
    if (s["line-height"] && /^0(\.0+)?([a-z%]*)$/.test(s["line-height"])) next.size = 0;
    if (s.display === "none") next.gone = true;
    if (s.visibility) next.unseen = s.visibility !== "visible";
    if (s.opacity) next.opacity *= s.opacity.endsWith("%") ? parseFloat(s.opacity) / 100 : Number(s.opacity);
    const paper = color(s["background-color"]) ?? color(s.background) ?? color(n.attrs?.bgcolor);
    if (paper) next.paper = over(paper, next.paper);
    next.ink = color(s.color) ?? next.ink;
    for (const k of n.kids ?? []) walk(k, next);
  };
  walk(tree, { size: 16, ink: [0, 0, 0, 1], paper: [255, 255, 255], opacity: 1, gone: false, unseen: false });
  return found.slice(0, 20).map((t) => (t.length > 200 ? t.slice(0, 200) + "…" : t));
}

// ---- links whose words name one place and lead to another ----
const FILES = /\.(pdf|docx?|xlsx?|pptx?|txt|md|csv|json|png|jpe?g|gif|webp|svg|mp4|mov|zip|js|ts|py|html?|css|yml|yaml|sh)$/i;
const NAMED_PLACE = /(?:https?:\/\/)?(?:[\p{L}\p{N}._%+-]+@)?(?:[\p{L}\p{N}-]+\.)+\p{L}{2,}/giu;
const hostOf = (s) => { try { return new URL(/^https?:/i.test(s) ? s : "http://" + s).hostname.replace(/^www\./, ""); } catch { return ""; } };
export function leadsElsewhere(words, href) {
  const mail = href.startsWith("mailto:"), to = mail ? href.slice(7).split("?")[0].replace(/%40/gi, "@").toLowerCase() : hostOf(href);
  // Word by word, and a very long one only at its start, so that this stays quick.
  const said = String(words).replace(/[\u00ad\u200b-\u200d\u2060]/g, "").split(/\s+/).flatMap((w) => w.slice(0, 300).match(NAMED_PLACE) ?? []);
  return said.some((said) => {
    if (FILES.test(said) && !/^https?:/i.test(said)) return false;
    const at = said.includes("@") && !/^https?:/i.test(said);
    if (at) return mail ? said.toLowerCase() !== to : hostOf(said.split("@")[1]) !== to;
    const host = hostOf(said), here = mail ? to.split("@")[1] ?? "" : to;
    return !(here === host || here.endsWith("." + host));
  });
}
export function links(tree) {
  const found = [];
  const walk = (n) => {
    if (n.tag === "a" && n.attrs.href) { const words = textOf(n).trim(); found.push({ node: n, words, href: n.attrs.href, odd: leadsElsewhere(words, n.attrs.href) }); }
    for (const k of n.kids ?? []) walk(k);
  };
  walk(tree);
  return found;
}
