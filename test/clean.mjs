// The cleaner and the message model, without a board. Run by test/real_look.py, or: node test/clean.mjs
import { clean, write, textOf, hidden, links, leadsElsewhere, safeLink, color } from "../src/clean.js";
import { readSend, view, screen, change, changed, copyOf, markOf, mrkdwn, NOT_THIS_LINE } from "../src/send.js";

let fails = 0;
const check = (name, ok, more = "") => { if (!ok) fails++; console.log(ok ? "ok  " : "FAIL", name, ok ? "" : String(JSON.stringify(more)).slice(0, 700)); };
const out = (html, cids) => write(clean(html, cids).tree);

// Whatever goes in, only these can come out. This reads the result letter by letter, with no help from the cleaner.
const TAGS = new Set("a b strong i em u s strike del ins br hr p div span h1 h2 h3 h4 h5 h6 ul ol li table thead tbody tfoot tr td th caption colgroup col img blockquote pre code center font small big sub sup figure figcaption".split(" "));
const ATTRS = new Set("style href src alt width height align valign bgcolor colspan rowspan cellpadding cellspacing border span color size face start type".split(" "));
function broken(html) {
  const tag = /<(\/?)([a-z0-9]+)((?: [a-z]+="[^"<>]*")*)>/g;
  if (/[<>]/.test(html.replace(tag, ""))) return "a < or > outside a tag";
  for (const [all, closing, name, attrs] of html.matchAll(tag)) {
    if (!TAGS.has(name)) return "tag " + name;
    if (closing && attrs) return "attributes on an end tag";
    for (const [, k, v] of attrs.matchAll(/ ([a-z]+)="([^"]*)"/g)) {
      const plain = v.replace(/&quot;/g, '"').replace(/&#39;/g, "'").replace(/&amp;/g, "&");
      if (!ATTRS.has(k)) return "attribute " + k;
      if (k === "href" && !/^(https?:|mailto:)/.test(plain)) return "href " + plain;
      if (k === "src" && !/^(cid:|data:image\/(png|jpeg|gif|webp);base64,)/.test(plain)) return "src " + plain;
      if (k === "style" && /url|expression|@|\\|\/\*|position|javascript|behavior|binding|import/i.test(plain)) return "style " + plain;
    }
  }
  return "";
}
const HOSTILE = [
  "<script>alert(1)</script>", "<SCRIPT SRC=//evil.example/x.js></SCRIPT>", "<img src=x onerror=alert(1)>", "<img/src=x/onerror=alert(1)>", "<svg onload=alert(1)>", "<svg><script>alert(1)</script></svg>",
  "<svg><style><img src=x onerror=alert(1)></style></svg>", "<math><mtext><table><mglyph><style><img src=x onerror=alert(1)>", "<math><annotation-xml encoding='text/html'><script>alert(1)</script></annotation-xml></math>",
  '<a href="javascript:alert(1)">x</a>', '<a href="JaVaScRiPt:alert(1)">x</a>', '<a href="&#106;avascript:alert(1)">x</a>', '<a href="java\tscript:alert(1)">x</a>', '<a href="java&#x09;script:alert(1)">x</a>', '<a href=" \u0001javascript:alert(1)">x</a>',
  '<a href="data:text/html,<script>alert(1)</script>">x</a>', '<a href="vbscript:x">x</a>', '<a href="file:///etc/hosts">x</a>', '<a href="/yes?id=a">x</a>', '<a href="//evil.example">x</a>',
  '<a href="https://ok.example/\"><script>alert(1)</script>">x</a>', "<a href='https://ok.example/\"onmouseover=\"alert(1)'>x</a>", '<p title="<script>alert(1)</script>">x</p>',
  "<iframe src=https://evil.example></iframe>", "<iframe srcdoc='<script>alert(1)</script>'></iframe>", "<frameset><frame src=x></frameset>", "<object data=x.swf></object>", "<embed src=x>",
  "<form action=/yes method=post><input name=word value=yes><button>Go</button></form>", "<button formaction=/yes>go</button>", "<input autofocus onfocus=alert(1)>", "<textarea></textarea><script>alert(1)</script>",
  '<meta http-equiv="refresh" content="0;url=https://evil.example">', '<base href="https://evil.example/">', '<link rel="stylesheet" href="https://evil.example/x.css">',
  "<style>@import url(https://evil.example/x.css);</style>", "<style>body{background:url(https://evil.example/x.png)}</style>", '<p style="background:url(https://evil.example/x.png)">x</p>',
  '<p style="background-image:url(data:image/png;base64,AAAA)">x</p>', '<p style="position:fixed;top:0">x</p>', '<p style="width:expression(alert(1))">x</p>', '<p style="behavior:url(x.htc)">x</p>',
  '<p style="color:red;po\\sition:fixed">x</p>', '<p style="color:u\\72l(//evil.example)">x</p>', '<p style="font-family:\'a\';@import \'x\'">x</p>', '<p style="color:var(--x)">x</p>',
  '<img src="https://evil.example/track.gif">', '<img src="//evil.example/t.gif">', '<img src="/yes?id=a&word=yes">', '<img src="data:image/svg+xml;base64,PHN2Zz4=">', '<img src="data:text/html;base64,AAAA">',
  '<img srcset="https://evil.example/x.png 1x">', '<table background="https://evil.example/x.png"><tr><td background=x>x</td></tr></table>', '<video poster=x><source src=x></video>', "<audio src=x autoplay></audio>",
  "<body onload=alert(1)>x", "<details open ontoggle=alert(1)>x</details>", "<marquee onstart=alert(1)>x</marquee>", "<isindex action=javascript:alert(1)>", "<keygen autofocus onfocus=alert(1)>",
  "<noscript><p title='</noscript><img src=x onerror=alert(1)>'></noscript>", "<noembed><img title='</noembed><img src=x onerror=alert(1)>'></noembed>", "<xmp><p title='</xmp><img src=x onerror=alert(1)>'></xmp>",
  "<title><a title='</title><script>alert(1)</script>'></title>", "<plaintext><script>alert(1)</script>", "<template><img src=x onerror=alert(1)></template>",
  "<!--><img src=x onerror=alert(1)>-->", "<!-- --!><script>alert(1)</script>", "<![CDATA[<script>alert(1)</script>]]>", "<?xml <script>alert(1)</script>?>", "<!DOCTYPE <script>>",
  "</p <script>alert(1)</script>>", "<p<script>alert(1)</script>>", "<<script>script>alert(1)<</script>/script>", "<scr<script>ipt>alert(1)</script>", "<p \"onclick=alert(1)>x", "<p a='\" onclick=alert(1)' >x",
  "<p =x onclick=alert(1)>y</p>", "<img src=\"cid:a\" onload=alert(1)>", "<a href=https://ok.example onclick=alert(1) target=_top ping=//evil.example>x</a>", "<a xlink:href=javascript:alert(1)>x</a>",
  "&lt;script&gt;alert(1)&lt;/script&gt;", "&#60;img src=x onerror=alert(1)&#62;", "<p>&#x3C;script&#x3E;</p>", "<p __proto__=1 constructor=2 toString=3>x</p>", "<constructor><__proto__>x", "<p style='__proto__:x;constructor:y'>x</p>",
  "\u0000<scr\u0000ipt>alert(1)</script>", "<p>a<p>b<li>c<table><td>d<a><a>e", "<div".repeat(50), "<div>".repeat(5000) + "x",
];
const bad = HOSTILE.map((h) => [h, broken(out(h, new Set(["a"])))]).filter(([, why]) => why);
check(`${HOSTILE.length} hostile inputs: only allowed tags, attributes, links, pictures and styles come out`, !bad.length, bad);
const still = HOSTILE.filter((h) => { const a = out(h, new Set(["a"])); return out(a, new Set(["a"])) !== a; });
check("cleaning twice changes nothing", !still.length, still.map((h) => [h, out(h), out(out(h))]));
// The same parts in any order, thousands of times.
const BITS = ["<", ">", "/", "=", '"', "'", " ", "script", "img", "a", "p", "table", "td", "svg", "style", "!--", "-->", "onerror", "src", "href", "javascript:", "https://x.test", "&", "#", ";", "lt", "x", "(", ")", ":", "url", "position", "\n", "\t", "\u0000", "\u202e", "?", "![CDATA[", "textarea", "noscript", "math"];
let seed = 7;
const random = (n) => (seed = (seed * 48271) % 2147483647) % n;
const fuzz = [];
for (let n = 0; n < 6000; n++) {
  const h = Array.from({ length: 1 + random(40) }, () => BITS[random(BITS.length)]).join(""), a = out(h);
  if (broken(a) || out(a) !== a) fuzz.push([h, a, broken(a)]);
}
check("6000 jumbles: the same holds", !fuzz.length, fuzz.slice(0, 3));
const slow = [" ".repeat(90000), "<a" + " ".repeat(90000) + "<", "<a " + "=".repeat(90000), "<a" + " x".repeat(40000), "<!--".repeat(20000), "<img ".repeat(15000), "&a".repeat(40000), "<p style='" + "a:(".repeat(20000) + "'>", "<a href=https://x.test>" + "a".repeat(90000) + "</a>",
  "<a href=https://x.test>" + "a.".repeat(40000) + "</a>", "<p>" + "a ".repeat(45000), "<b>x</b><br>".repeat(8000)];
let at = Date.now();
for (const h of slow) { const r = clean(h); hidden(r.tree); links(r.tree); view({ kind: "mail", html: write(r.tree), inline: [], to: [], cc: [], bcc: [], attachments: [] }); }
check("huge and odd inputs are done quickly", Date.now() - at < 4000, Date.now() - at);
at = Date.now();
for (const text of ["*a".repeat(20000), "<".repeat(40000), "[".repeat(40000), "```".repeat(10000), "http://".repeat(5000), "\n" + " ".repeat(39000)]) mrkdwn(text);
check("and in Slack's marks", Date.now() - at < 3000, Date.now() - at);

// What was taken out is said.
const said = (h) => clean(h).removed.join(", ");
check("what goes is named", said("<script>1</script>") === "a script" && said("<p onclick=x>a</p>") === "a script" && said('<img src="https://x.test/a.gif">') === "a picture from outside" && said("<style>p{}</style>") === "a style block" &&
  said('<p style="position:fixed">a</p>') === "a fixed position" && said('<a href="javascript:x">a</a>') === "a link that is not a web or mail address" && said('<meta http-equiv=refresh content=0>') === "a page reload" && said("<form>a</form>") === "a form",
  [said("<p onclick=x>a</p>"), said('<p style="position:fixed">a</p>')]);
check("an ordinary mail loses nothing", said('<html><head><meta charset="utf-8"><title>t</title></head><body class="x" id="y"><!-- c --><p style="color:#333;margin:0 0 8px">Hi <b>Mia</b>, <a href="https://example.org/a?b=1&amp;c=2" title="t">see</a></p><ul><li>one</li></ul></body></html>') === "");
check("words and signs stay as written", out("<p>Tom &amp; Jerry: 1 < 2 &gt; 0, &euro;5&nbsp;&#8211;&#x2014; &unknown; \"q\"</p>") === '<p>Tom &amp; Jerry: 1 &lt; 2 &gt; 0, €5&nbsp;–— &amp;unknown; "q"</p>', out("<p>Tom &amp; Jerry: 1 < 2 &gt; 0, &euro;5&nbsp;&#8211;&#x2014; &unknown; \"q\"</p>"));
check("direction marks that turn words round are taken out and named", out("<p>pay \u202egro.elpmaxe</p>") === "<p>pay gro.elpmaxe</p>" && said("<p>\u202e</p>") === "characters nobody can see");

// Text that hides.
const hid = (h) => hidden(clean(h).tree);
for (const [name, h] of [["display none", '<p style="display:none">secret words</p>'], ["invisible", '<div style="visibility:hidden"><p>secret words</p></div>'], ["clear", '<p style="opacity:0">secret words</p>'],
  ["tiny", '<p style="font-size:1px">secret words</p>'], ["no size", '<span style="font-size:0">secret words</span>'], ["white on white", '<p style="color:#fff">secret words</p>'],
  ["nearly white", '<p style="color:rgb(253, 253, 253)">secret words</p>'], ["same as its box", '<table><tr><td bgcolor="#000000"><font color="black">secret words</font></td></tr></table>'], ["see-through ink", '<p style="color:rgba(0,0,0,0)">secret words</p>'],
  ["transparent", '<p style="color:transparent">secret words</p>'], ["many smalls", "<small><small><small><small><small><small>secret words"], ["no line height", '<p style="line-height:0">secret words</p>']]) check("hidden text is listed: " + name, hid(h)[0] === "secret words", hid(h));
check("white words on a dark button are seen", !hid('<a href="https://x.test" style="background-color:#c2410c;color:#fff;padding:8px">Open</a>').length && !hid('<div style="background:#000"><p style="color:white">x</p></div>').length && !hid("<p>plain</p><h1>big</h1><small>small</small>").length);
check("colors are read", JSON.stringify(color("#abc")) === "[170,187,204,1]" && color("hsl(0, 0%, 100%)")[0] > 254 && color("url(x)") === null && color("constructor") === null);

// Links that name one place and lead to another.
for (const [words, href, odd] of [["example.org/find", "https://evil.example/find", true], ["https://example.org", "https://example.org.evil.test/", true], ["www.example.org", "https://example.org/a", false], ["example.org", "https://docs.example.org/", false],
  ["docs.example.org", "https://example.org/", true], ["Open the page", "https://x.test/", false], ["mia@example.org", "mailto:leo@example.org", true], ["mia@example.org", "mailto:mia@example.org", false],
  ["mia@example.org", "https://evil.test/", true], ["Week plan.pdf", "https://x.test/1", false], ["exаmple.org", "https://example.org", true], ["see example\u200b.org now", "https://evil.test", true], ["bank.example", "https://xn--bnk-sdd.example/", true]])
  check(`link "${words}" to ${href}: ${odd ? "marked" : "fine"}`, leadsElsewhere(words, href) === odd);
check("an address is shown as it will be opened", safeLink("HTTPS://Exаmple.org/a b") === "https://xn--exmple-4nf.org/a%20b" && safeLink("javascript:1") === null && safeLink("https://") === null);

// What may be sent.
const file = (more) => ({ name: "a.png", type: "image/png", size: 10, sha: "0".repeat(64), ...more });
const mail = (more) => ({ kind: "mail", from: "Sam Hill <sam@example.org>", to: ["mia@example.org"], subject: "Hello", html: "<p>Hi</p>", ...more });
check("a plain mail passes", !readSend(mail()).error && readSend(mail()).message.html === "<p>Hi</p>", readSend(mail()));
for (const [name, x, has] of [["no one to get it", mail({ to: [] }), "someone"], ["a bad address", mail({ cc: ["leo"] }), "cc: leo"], ["a name that looks like an address", mail({ to: ["boss@example.org <x@evil.test>"] }), "not an address"],
  ["two addresses in one", mail({ to: ["a@example.org, b@evil.test"] }), "not an address"], ["a second header in the subject", mail({ subject: "a\nBcc: x@evil.test" }), "subject"], ["a turned subject", mail({ subject: "a\u202eb" }), "subject"],
  ["a field nobody shows", mail({ reply_to: "x@evil.test" }), "unknown field"], ["html and text", mail({ text: "x" }), "one of the two"], ["a missing cid", mail({ html: '<img src="cid:logo">' }), "cid:logo"],
  ["a cid not shown", mail({ inline: [file({ cid: "logo" })] }), "not shown"], ["a hidden cid", mail({ html: '<!-- <img src="cid:logo"> -->x', inline: [file({ cid: "logo" })] }), "not shown"],
  ["a file path for a name", mail({ attachments: [file({ name: "../x" })] }), "not complete"], ["too much", mail({ attachments: [file({ size: 30_000_000 })] }), "25 MB"], ["subject in Slack", { kind: "slack", from: "Sam", where: "recipes", subject: "x", text: "a" }, "for mail"],
  ["html in Slack", { kind: "slack", from: "Sam", where: "recipes", html: "<p>" }, "only a mail"], ["no place", { kind: "github", from: "sam", text: "a" }, "where"], ["another kind", { kind: "sms", text: "a" }, "kind"]])
  check("refused: " + name, readSend(x).error?.includes(has), readSend(x));
const inl = readSend(mail({ html: '<p>Hi</p><img src="cid:logo" alt="Logo">', inline: [file({ cid: "logo" })] }));
check("an inline picture stays cid: in what is sent", inl.message?.html === '<p>Hi</p><img src="cid:logo" alt="Logo">', inl);

// Changes by hand.
const base = readSend(mail({ html: '<p>Hi Mia,</p><p>The page is live, <a href="https://example.org/p">read the old report</a> <b>today</b>.<br>Thanks</p><h2><b>Find by ingredient</b></h2><ul><li>one</li></ul>' })).message;
const edit = (text, block = 1) => change(base, { block, text });
const line = "The page is live, read the old report today.\nThanks";
const made = (from, to) => edit(line.replace(from, to)).message?.html.split("</p>")[1] ?? edit(line.replace(from, to)).error;
check("a word outside: link, bold and break stay", made("live", "ready") === '<p>The page is ready, <a href="https://example.org/p">read the old report</a> <b>today</b>.<br>Thanks', made("live", "ready"));
check("a word inside the link: the link stays on it", made("old report", "new report").includes('<a href="https://example.org/p">read the new report</a>'), made("old report", "new report"));
check("the bold word changed: the new word is bold", made("today", "Monday").includes("<b>Monday</b>"), made("today", "Monday"));
check("a new line typed stays a new line", made("Thanks", "Thanks\nSam").endsWith("<br>Thanks<br>Sam"), made("Thanks", "Thanks\nSam"));
check("a link whose words are gone cannot stay", edit("The page is live today.\nThanks").error === NOT_THIS_LINE, edit("The page is live today.\nThanks"));
check("nor one whose words are all new", made("read the old report", "call me") === NOT_THIS_LINE, made("read the old report", "call me"));
check("a change across the edge of a link cannot either", made("live, read ", "") === NOT_THIS_LINE, made("live, read ", ""));
check("a heading that is all bold stays bold", change(base, { block: 2, text: "Search by ingredient" }).message.html.includes("<h2><b>Search by ingredient</b></h2>"));
check("markup typed by hand is only letters", change(base, { block: 0, text: '<img src=x onerror=alert(1)>' }).message.html.startsWith("<p>&lt;img src=x onerror=alert(1)&gt;</p>"));
check("the subject, to and cc", change(base, { field: "subject", text: "Bye" }).message.subject === "Bye" && JSON.stringify(change(base, { field: "cc", text: "leo@example.org, sam@example.org" }).message.cc) === '["leo@example.org","sam@example.org"]' &&
  change(base, { field: "to", text: "leo" }).error && change(base, { field: "to", text: "" }).error && change(base, { field: "from", text: "x@example.org" }).error && change(base, { field: "subject", text: "a\nb" }).error);
const pic = change(inl.message, { block: 0, text: "Hello" });
check("a change keeps the pictures", pic.message.html === '<p>Hello</p><img src="cid:logo" alt="Logo">', pic);
const slack = readSend({ kind: "slack", from: "Sam", where: "recipes", text: "Hi @Mia\n\n```\na\n\nb\n```\n\nBye" }).message;
check("text: a part is a paragraph, code stays whole, the rest is untouched", change(slack, { block: 1, text: "c" }).message.text === "Hi @Mia\n\nc\n\nBye" && change(slack, { block: 2, text: "See you" }).message.text === "Hi @Mia\n\n```\na\n\nb\n```\n\nSee you", change(slack, { block: 1, text: "c" }));
const copy = copyOf(base, [{ block: 0, text: "Hello Mia," }]);
check("the copy to send is what was shown, with the changes and no marks", copy.html.startsWith("<p>Hello Mia,</p>") && !/was|now|data-/.test(copy.html) && (await markOf(copy)).length === 64 && (await markOf(copy)) !== (await markOf(copyOf(base))), copy);

// What is marked, and the document on the screen.
const after = changed(base, [{ block: 0, text: "Hello Mia," }, { field: "subject", text: "News" }]);
const seen = view(after, base), doc = screen(seen, after, { origin: "https://b.test", path: "/t/a" });
check("two changes, each marked: old line struck, new one marked", seen.changes === 2 && seen.fields.subject === "Hello" && doc.includes('<span class="was">Hi Mia,</span><span class="now">Hello Mia,</span>'), [seen.changes, doc]);
check("nothing changed, nothing marked", view(base, base).changes === 0 && view(base).changes === 0);
check("a removed and an added part", view({ ...base, html: "<p>Hi Mia,</p>" }, base).changes === 1 && view(base, { ...base, html: "<p>Hi Mia,</p>" }).changes === 1);
check("only a color changed: still said", view({ ...base, html: base.html.replace("<p>", '<p style="margin:0">') }, base).look === true);
check("a link that goes elsewhere now is named", view({ ...base, html: base.html.replace("example.org/p", "example.org/q") }, base).newLinks[0] === "https://example.org/q");
const linked = screen(view(base), base, { origin: "https://b.test", path: "/t/a" });
check("on the screen a link cannot be followed by itself", !/<a [^>]*\shref=/.test(linked) && linked.includes('data-href="https://example.org/p"'));
check("and the document may load nothing from outside", linked.startsWith('<!doctype html><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="default-src &#39;none&#39;; img-src data: https://b.test/t/a/mail/; style-src'), linked.slice(0, 200));
check("the picture's address is on this board", screen(view(inl.message), inl.message, { origin: "https://b.test", path: "/t/a" }).includes('src="https://b.test/t/a/mail/' + "0".repeat(64)));

// How Slack and GitHub draw.
check("mrkdwn", mrkdwn("*bold* _it_ ~no~ `a<b` <https://example.org/x|here> <@U1|Mia> <!here> snake_case_name 2*3*4 &amp; <b>") ===
  '<b>bold</b> <i>it</i> <s>no</s> <code>a&lt;b</code> <a href="https://example.org/x">here</a> <span style="color:#1264a3;background-color:#e8f5fa">@Mia</span> <span style="color:#1264a3;background-color:#e8f5fa">@here</span> snake_case_name 2*3*4 &amp; &lt;b&gt;', mrkdwn("*bold* _it_ ~no~ `a<b` <https://example.org/x|here> <@U1|Mia> <!here> snake_case_name 2*3*4 &amp; <b>"));
check("mrkdwn: a quote", mrkdwn("> one\n> two\nthree") === "<blockquote>one<br>two</blockquote>three", mrkdwn("> one\n> two\nthree"));
const git = readSend({ kind: "github", from: "samhill", where: "Search #42", text: 'Fix `find()`.\n\n<img src=x onerror=alert(1)> <!-- quiet -->\n\n[a](https://example.org "tip") ![cat](https://example.org/c.png) [b](javascript:alert(1))\n\n[//]: # (nobody sees this)' }).message;
const g = view(git), gd = write(g.tree);
check("Markdown: raw html is letters, pictures from outside stay outside", !/<img|<!--|href="javascript/.test(gd) && gd.includes("&lt;img src=x onerror=alert(1)&gt;") && gd.includes("&lt;!-- quiet --&gt;") && gd.includes('href="https://example.org/c.png"') && gd.includes("<code>find()</code>"), gd);
check("Markdown: what GitHub would not show is listed", g.hidden.some((t) => t.includes("nobody sees this")) && g.hidden.includes("Link title: tip"), g.hidden);
process.exit(fails ? 1 : 0);
