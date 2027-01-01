import { pieces, fold as folded } from "./find.js";
import { BAR, reportHtml } from "./report.js";
import DEFAULTS from "./defaults.json" with { type: "json" };
import { Marked } from "marked";
import { dateWords, dayKey, DAY } from "./days.js";
import { parseReview, applied, buttonWords, ticketNote, VERDICT } from "./review.js";
import { ASSISTANT, needsYes, askedList, askedLine, whyWaiting, sessionClosed } from "./asked.js";
import { view, screen, changed } from "./send.js";
import { links } from "./clean.js";
import STATS from "./stats.json" with { type: "json" };

const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

const VIDEO = /\.(mp4|m4v|mov|webm)$/i;
// "#t=0.1" makes iPhones draw the first frame.
const media = (id, file, label = "") => (VIDEO.test(file) ? `<video src="/f/${id}/${file}#t=0.1" preload="metadata" muted playsinline aria-label="${esc(label || "Video")}"></video>` : `<img src="/f/${id}/${file}" alt="${esc(label)}">`);

// Item text comes from agents, so raw HTML is shown as text, links must be https, and images must be the item's own.
function markdown(text, id) {
  return new Marked({
    renderer: {
      html: ({ text }) => esc(text),
      link({ href, tokens }) {
        const label = this.parser.parseInline(tokens);
        return /^https:\/\//.test(href) ? `<a href="${esc(href)}" rel="noopener noreferrer">${label}</a>` : label;
      },
      image: ({ href, text }) => (/^[A-Za-z0-9][A-Za-z0-9._-]*$/.test(href) ? `<a class="view" href="/t/${id}/see/${href}" data-label="${esc(text)}">${media(id, href, text)}</a>` : esc(text)),
    },
  }).parse(text ?? "").replaceAll("<table>", '<div class="scroll"><table>').replaceAll("</table>", "</table></div>");
}

const CSS = `
:root{--bg:#fbfcfb;--ink:#18211d;--muted:#5d6963;--line:#dfe6e2;--soft:#eef3f0;--go:#1c7350;--on-go:#fff;--warn:#8f4a00;color-scheme:light dark;
/* --go is for words and small marks. --do fills the one main action. --live is the tile with what is running. --ps, --pl and --pt colour a project. */
--do:var(--go);--on-do:var(--on-go);--live:var(--go);--on-live:var(--on-go);--live-title:var(--on-go);--now:var(--muted);--on-now:var(--bg);--ps:60%;--pl:36%;--pt:#fff;
/* Every corner is one of these. A box in a box with a gap takes the outer size minus the gap. A picture has none: its box cuts it. */
--r-xs:4px;--r-s:8px;--r-m:14px;--r-l:20px}
@media (prefers-color-scheme:dark){:root{--bg:#131514;--ink:#e6e9e7;--muted:#a0a8a4;--line:#313635;--soft:#1e2120;--go:#93c4ad;--on-go:#101c17;--warn:#dcb27c;--do:#2b6650;--on-do:#f1f6f3;--live:var(--soft);--on-live:var(--ink);--live-title:var(--go);--now:#3a403e;--on-now:var(--ink);--ps:26%;--pl:31%;--pt:#eef1ef}}
@view-transition{navigation:auto}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:17px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;overflow-wrap:anywhere;-webkit-text-size-adjust:100%}
/* One column on every page, always at the same place: 640px of content, from --left. The tabs, every heading, row, box and button start on that
   edge, and what stands at the right ends on the other one. A box keeps its words 16px in, border included. --left is where main starts. */
body{--left:max(0px,calc(50% - 340px))}
main{max-width:680px;min-height:100dvh;margin:0 0 0 var(--left);padding:max(14px,env(safe-area-inset-top)) 20px max(28px,env(safe-area-inset-bottom));display:flex;flex-direction:column}
/* An installed app draws under the clock. What scrolls goes behind this strip, never through the clock. */
body::before{content:"";position:fixed;z-index:4;inset:0 0 auto;height:env(safe-area-inset-top);background:var(--bg)}
a{color:inherit}p{margin:0 0 12px}[hidden]{display:none!important}
:focus-visible{outline:3px solid var(--go);outline-offset:2px}
nav{display:flex;justify-content:space-between;align-items:center;gap:12px;min-height:44px;color:var(--muted);font-size:15px}
nav a,nav button{display:inline-flex;align-items:center;min-height:44px;color:inherit;text-decoration:none;background:none;border:0;padding:0;font:inherit;cursor:pointer}
nav button{color:var(--go);font-weight:600}
/* The pill is drawn a little smaller than the area that takes the tap. */
nav a.back{position:relative;isolation:isolate;gap:2px;padding:0 16px 0 8px;color:var(--go);font-weight:600;font-size:16px}nav a.back::before{content:"";position:absolute;inset:4px 0;z-index:-1;border-radius:var(--r-l);background:var(--soft)}nav a.back:active::before{background:var(--line)}@media(hover:hover){nav a.back:hover::before{background:var(--line)}}
.offer{display:flex;align-items:center;justify-content:space-between;gap:12px;border:1.5px solid var(--go);border-radius:var(--r-m);padding:4px 14.5px;margin:6px 0;font-size:15px}.offer:not(:has(button:not([hidden]))){display:none}.offer button{min-height:44px;border:0;background:none;color:var(--go);font:600 15px system-ui;white-space:nowrap}
.say{background:var(--soft);border-radius:var(--r-m);padding:12px 14px;font-size:15px}
h1{font:650 29px/1.2 ui-rounded,"SF Pro Rounded",system-ui,sans-serif;letter-spacing:-.01em;margin:12px 0;text-wrap:balance}
.sum{color:var(--muted);font-size:18px;margin-bottom:20px}
.shots{display:flex;gap:10px;overflow-x:auto;scroll-snap-type:x proximity;margin:0 -20px 20px;padding:0 20px}
.shots a{flex:none;scroll-snap-align:center}.shots :is(img,video){display:block;height:min(300px,38dvh);width:auto;max-width:calc(100vw - 60px);object-fit:contain;object-position:top;border:1px solid var(--line);border-radius:var(--r-s);background:var(--soft)}
.pair{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin:0 0 20px}.pair.wide{grid-template-columns:1fr}
.shot{display:block;margin:0;border:3px solid var(--now);border-radius:var(--r-m);overflow:hidden;text-decoration:none;background:var(--soft)}
.shot b{display:block;padding:7px 13px;font-size:17px;font-weight:700;background:var(--now);color:var(--on-now)}
.shot.proposed{border-color:var(--do)}.shot.proposed b{background:var(--do);color:var(--on-do)}
.shot img,.shot video{display:block;width:100%;height:auto}.pair:not(.wide) .shot :is(img,video){max-height:46dvh;object-fit:cover;object-position:top}
.more{display:inline-flex;align-items:center;min-height:44px;margin:-14px 0 10px;color:var(--go);font-weight:600;text-decoration:none}
.see{margin-top:14px}.see :is(img,video){max-height:none!important}
.view{position:relative}.view:has(video)::after{content:"";position:absolute;left:50%;top:50%;width:56px;height:56px;margin:-28px;border-radius:50%;background:rgb(0 0 0/.65)}
.view:has(video)::before{content:"";position:absolute;z-index:1;left:50%;top:50%;margin:-11px 0 0 -7px;border:solid transparent;border-width:11px 0 11px 19px;border-left-color:#fff}
dialog{width:100vw;height:100dvh;max-width:none;max-height:none;margin:0;padding:0;border:0;background:#0b0f0d;color:#fff;overflow:hidden}dialog[open]{display:flex;flex-direction:column}
.bar{display:flex;align-items:center;gap:12px;padding:max(8px,env(safe-area-inset-top)) 8px 8px 16px;min-height:60px;background:#29312d}
.bar.proposed{background:#1c7350}.bar b{font-size:19px;flex:1}.bar span{font-size:15px}
.bar button{min-width:44px;min-height:44px;font:600 16px system-ui;color:#fff;background:none;border:0;cursor:pointer}
.track{flex:1;min-height:0;display:flex;overflow-x:auto;scroll-snap-type:x mandatory;scrollbar-width:none}.track.zoomed{overflow:hidden}
.slide{flex:0 0 100%;scroll-snap-align:center;scroll-snap-stop:always;overflow:auto;display:flex;touch-action:pan-x pan-y pinch-zoom}
.slide>*{margin:auto;max-width:100%;max-height:100%;object-fit:contain}.slide img{cursor:zoom-in}.zoomed .slide img{max-width:none;max-height:none;width:max(220vw,100%);cursor:zoom-out}
/* A question that opened by itself may land under a finger: for a moment its answers cannot be pressed. */
.hold{animation:hold .7s}@keyframes hold{0%,99%{pointer-events:none}}
.facts{display:grid;grid-template-columns:auto 1fr;gap:3px 14px;margin:-4px 0 16px;padding:9px 15px;border:1px solid var(--line);border-radius:var(--r-m);font-size:15px;line-height:1.35}.facts dt{color:var(--muted)}.facts dd{margin:0;min-width:0;font-weight:600}
.facts .good{color:var(--go)}.facts .risk{color:var(--warn)}.facts .none{color:var(--muted);font-weight:400}
form.answer{margin-top:auto;display:grid;gap:10px}
/* A plan: the short page and the full one are both there, and the pressed half of the switch says which shows. So a press changes nothing
   else: what was typed and where the focus is stay. */
.pl-f{display:none}main:has(.sw [value=full][aria-pressed=true]) .pl-f{display:block}main:has(.sw [value=full][aria-pressed=true]) .pl-s{display:none}
main:has(.sw [value=full][aria-pressed=true]) form.answer{margin-top:0}
.all:not([open])+.parts{display:none}main:has(.sw [value=full][aria-pressed=true]) .parts{display:block}.all[open]+.parts{padding-left:14px}main:has(.sw [value=full][aria-pressed=true]) .parts{padding-left:0}
.from:has(.sw){display:flex;align-items:center;gap:12px}.from .proj{min-width:0}
.sw{display:inline-flex;flex:none;margin-left:auto;position:relative;isolation:isolate;padding:0 3px}.sw::before{content:"";position:absolute;inset:1px 0;z-index:-1;border-radius:var(--r-l);background:var(--soft)}
.sw button{position:relative;isolation:isolate;min-width:44px;min-height:44px;padding:0 14px;border:0;background:none;color:var(--muted);font:600 14px system-ui;cursor:pointer}.sw [aria-pressed=true]{color:var(--ink)}.sw [aria-pressed=true]::before{content:"";position:absolute;inset:4px 0;z-index:-1;border-radius:var(--r-l);background:var(--bg)}
/* On the home page the switch takes no height of its own: it reaches into the room above and under the project's name. */
.sw.tight{margin-block:-7px}
h1+.pt{margin-top:-12px}.pt{padding-bottom:20px}.pt h2{font-size:15px;font-weight:600;color:var(--muted);margin:18px 0 4px}.pt p{margin:0;font-size:17px;line-height:1.45}.lines{white-space:pre-line}
.opt .pl small,.opt small.pl{line-height:1.4;opacity:.92}.opt small b{font-weight:600}
.opt{width:100%;min-height:56px;text-align:left;font-family:inherit;font-weight:600;font-size:17px;line-height:1.35;color:inherit;background:transparent;border:1.5px solid var(--line);border-radius:var(--r-m);padding:14px 14.5px;cursor:pointer}
.opt.pick{background:var(--do);border-color:var(--do);color:var(--on-do);font-size:20px;padding-block:18px}
.opt small{display:block;font-size:15px;font-weight:400;margin-top:4px}
.opt:active{transform:scale(.985)}
.start h2{font:600 14px system-ui;color:var(--muted);margin:16px 0 6px}.start .sum{font-size:16px;margin-bottom:14px}.start>.alone{margin-top:8px;color:var(--muted);font-size:15px}
.found{display:flex;align-items:center;gap:12px;min-height:58px;margin-bottom:8px;padding:8px 14px;border-radius:var(--r-l);background:var(--soft);cursor:pointer}.found span{flex:1;min-width:0}.found b{display:block;font:600 16px/1.3 system-ui}.found small{display:block;font-size:14px;color:var(--muted)}
.found input{appearance:none;flex:none;display:grid;place-content:center;width:24px;height:24px;margin:0;border:2px solid var(--line);border-radius:50%}.found input:checked{background:var(--go);border-color:var(--go)}.found input:checked::after{content:"";width:9px;height:5px;border:solid var(--on-go);border-width:0 0 2.5px 2.5px;transform:translateY(-1px) rotate(-45deg)}
.start .put{width:100%;min-height:52px;margin-top:12px;border:0;border-radius:var(--r-l);background:var(--go);color:var(--on-go);font:600 17px system-ui;cursor:pointer}.put:disabled{opacity:.45}.start .skip{display:block;min-width:88px;min-height:44px;margin:4px auto 0;border:0;background:none;color:var(--muted);font:15px system-ui;text-decoration:underline;cursor:pointer}
.again button{min-height:44px;padding:0;border:0;background:none;color:var(--muted);font:14px system-ui;text-decoration:underline;cursor:pointer}
.taps{display:grid;gap:10px}.taps .opt{min-height:44px}.taps .opt.pick{font-size:17px;padding-block:14px}
.own{display:flex;gap:8px;align-items:flex-end}
textarea,input[type=password]{flex:1;width:100%;min-height:52px;font:inherit;color:inherit;background:var(--soft);border:1.5px solid transparent;border-radius:var(--r-m);padding:12px 14.5px;field-sizing:content;max-height:40dvh;resize:none}
textarea::placeholder{color:var(--muted);opacity:1}
.send,.mic{min-height:52px;font-family:inherit;font-weight:600;font-size:16px;line-height:1;color:var(--on-do);background:var(--do);border:0;border-radius:var(--r-m);padding:0 18px;cursor:pointer;text-decoration:none;display:inline-flex;align-items:center;justify-content:center}
/* "Do this first" stands left of Send and shows when Send does. It takes its own 44px and no gap. */
.first{flex:none;display:inline-flex;align-items:center;justify-content:center;width:44px;min-height:52px;margin:0 -8px;padding:0;border:0;border-radius:var(--r-m);background:none;color:var(--go);cursor:pointer}
/* Speaking. An empty box has the mic where Send will be; a spoken message gets the full width with its buttons below. */
form:not(.with) .own:has(textarea:placeholder-shown) :is(.send,.first),.toss,.live .send,.live .first,.live .clip,.with .clip{display:none}.mic{gap:8px;min-width:52px;padding:0 14px}.mic b{font:inherit}.mic b:empty,.live .mic .i{display:none}
.own:not(.spoken):has(textarea:not(:placeholder-shown)) .mic{display:none}
.spoken{flex-wrap:wrap}.spoken textarea{flex:1 0 100%}.spoken .toss{display:inline-flex;align-items:center;min-height:52px;margin-right:auto;padding:0 8px 0 0;border:0;background:none;color:var(--muted);font:600 16px system-ui;cursor:pointer}
.spoken:not(.live) .mic{background:var(--soft);color:var(--go)}.live textarea{border-color:var(--go)}.live .mic{padding:0 22px}.live .mic::before{content:"";width:12px;height:12px;border-radius:var(--r-xs);background:currentColor;animation:live 1.2s ease-in-out infinite alternate}@keyframes live{to{opacity:.35}}
.answer .mic,.start .mic{background:var(--soft);color:var(--go)}.answer .live .mic,.start .live .mic{background:var(--do);color:var(--on-do)}.answer .spoken{scroll-margin-bottom:14px}.answer .spoken textarea{max-height:7.4em}
form .say{display:flex;align-items:center;justify-content:space-between;gap:12px;margin:0 0 10px}.answer .say{margin:0}form .say button{min-height:44px;margin:-10px 0;border:0;background:none;color:var(--go);font:600 15px system-ui;cursor:pointer}
.folds,.good{margin-top:18px}
.vline{display:inline-flex;align-items:center;gap:6px;min-height:44px;font:600 15px system-ui;color:var(--go);text-decoration:none;white-space:nowrap}.vline .i{width:18px;height:18px}nav a.vline{order:-2;color:var(--go)}.vline.quiet{align-self:flex-start;font-weight:400;color:var(--muted);border:0;background:none;padding:0;cursor:pointer}main>.vline{margin-top:18px}.vline.later-v{font-weight:600}
.vp ul{margin:8px 0;padding-left:20px}.vp .totals-on{margin-top:20px}.vp .opt{margin-top:14px}.vp .say{margin:14px 0 0}.vp .q{color:var(--muted);font-size:15px;margin:12px 0 0}.vp .vst{list-style:none;padding:0}.vst li{display:flex;gap:10px;align-items:center;min-height:40px}.vst .i{width:20px;height:20px;color:var(--go)}.vst .w,.vst .w .i{color:var(--muted)}
details{border-top:1px solid var(--line)}summary{min-height:50px;display:flex;align-items:center;justify-content:space-between;cursor:pointer;color:var(--muted);list-style:none}summary::-webkit-details-marker{display:none}
summary::after{content:"+";font-size:22px;font-weight:300}details[open]>summary::after{content:"−"}
.body{padding-bottom:16px;font-size:16px}.body h1,.body h2,.body h3{font-family:inherit;font-weight:650;font-size:17px;line-height:1.3;margin:20px 0 6px;letter-spacing:0}.body a{color:var(--go)}
.body .view{display:block}.body :is(img,video){max-width:100%;height:auto;border:1px solid var(--line);border-radius:var(--r-s)}.body ul,.body ol{padding-left:22px}
.scroll{overflow-x:auto}table{border-collapse:collapse;margin:0 0 12px}th,td{border:1px solid var(--line);padding:6px 10px;text-align:left;vertical-align:top;overflow-wrap:break-word}
code{font:14px ui-monospace,Menlo,monospace;background:var(--soft);padding:1px 5px;border-radius:var(--r-xs)}pre{background:var(--soft);padding:12px;border-radius:var(--r-s);overflow-x:auto;white-space:pre-wrap}pre code{padding:0}
.copy{margin:12px 0;border-radius:var(--r-m);background:var(--soft)}.pk-body .copy-top{top:0}.copy pre{margin:0;padding:0 14px 14px}.copy-top{position:sticky;top:env(safe-area-inset-top);display:flex;justify-content:flex-end;border-radius:var(--r-m);background:var(--soft)}.copy button{min-height:44px;padding:0 14px;border:0;background:none;color:var(--go);font:600 15px/1 system-ui;cursor:pointer}
/* It floats, so nothing on the page moves for it. A mouse, a finger or the keyboard on it stops its time; once it leaves (.away) nothing does. */
.toast{position:fixed;z-index:6;top:max(8px,env(safe-area-inset-top));left:50%;translate:-50%;display:flex;align-items:center;width:max-content;max-width:min(520px,calc(100vw - 24px));padding:0 4px;border:1px solid var(--line);border-radius:var(--r-l);background:var(--bg);box-shadow:0 4px 18px rgb(0 0 0/.25);font-size:15px;touch-action:none;user-select:none;-webkit-user-select:none;animation:drop .25s ease-out,leave .2s 9s ease-in forwards}
.toast:is(:focus-within,.held){animation-play-state:running,paused}@media(hover:hover){.toast:hover{animation-play-state:running,paused}}.toast.away{animation:leave .2s ease-in forwards;pointer-events:none}
.toast button{min-height:44px;padding:0 14px;font-family:inherit;font-weight:600;font-size:15px;line-height:1;white-space:nowrap;color:var(--go);background:none;border:0;cursor:pointer}.toast form{margin:0;flex:none}.toast span{min-width:0;padding-left:14px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.toast .hide{position:relative;flex:none;width:44px;padding:0}.toast .hide::before,.toast .hide::after{content:"";position:absolute;left:15px;top:21px;width:14px;height:2px;background:var(--muted);transform:rotate(45deg)}.toast .hide::after{transform:rotate(-45deg)}.toast .hide+span{padding:0 8px 0 0}
@keyframes drop{from{transform:translateY(calc(-100% - 60px))}}@keyframes leave{to{visibility:hidden;transform:translateY(calc(-100% - 60px))}}
.error{color:var(--warn);font-weight:600}.muted{color:var(--muted);font-size:15px}
.rest{margin:auto 0;text-align:center;padding:40px 0}.rest h1{margin:0 0 8px}
h2{font-family:inherit;font-weight:650;font-size:17px;line-height:1.3;margin:28px 0 4px}
.status.wait{white-space:normal}.replied{display:grid;gap:10px;margin:14px 0 20px}
/* The state line of an open task, with "Do this first" at its end. */
p.untaken{margin:0 0 12px;color:var(--warn);font-weight:600}.sline p.untaken{display:block;margin:0}.sline:has(.untaken){flex-wrap:wrap}.sline{display:flex;align-items:center;justify-content:space-between;gap:12px;margin:0 0 12px}.sline p{display:flex;margin:0;min-width:0}.sline form{flex:none;margin:-10px 0 -10px auto}.sline button{display:inline-flex;align-items:center;gap:8px;min-height:44px;padding:0;border:0;background:none;color:var(--go);font:600 15px system-ui;cursor:pointer}.sline .i{width:18px;height:18px}
.i{width:22px;height:22px;flex:none;fill:none;stroke:currentColor;stroke-width:2;stroke-linecap:round;stroke-linejoin:round}
.ans{display:flex;gap:6px;font-size:16px;font-weight:600;line-height:1.35}.ans .i{color:var(--go)}.ans>span{display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:2;overflow:hidden}
.status{display:inline-flex;align-items:center;gap:6px;font-size:15px;color:var(--muted);white-space:nowrap}.status .i{width:19px;height:19px}.status.building,.status.review,.status.answered{color:var(--go);font-weight:600}
.proj{display:inline-flex;align-items:center;gap:7px;font-size:14px;font-weight:600;color:hsl(var(--h) 60% 32%)}.proj i{flex:none;display:inline-grid;place-items:center;min-width:24px;height:24px;padding:0 4px;border-radius:var(--r-s);font:700 12px/1 system-ui;color:var(--pt);background:hsl(var(--h) var(--ps) var(--pl))}
main:has(.from){touch-action:pan-y pinch-zoom}
.from{margin:12px 0 0}.from+h1{margin-top:10px}.from .proj{font-size:17px}.from .proj i{min-width:30px;height:30px;font-size:14px;border-radius:var(--r-s)}
/* Auto learning: the line under a reply, and the page. */
.noted{display:flex;align-items:center;flex-wrap:wrap;column-gap:6px;margin:-6px 0 6px;font-size:14px;color:var(--muted)}.noted .i{width:16px;height:16px}.noted a,.noted span{display:inline-flex;align-items:center;gap:6px;min-height:44px;color:inherit;text-decoration:none}.noted form{margin:0}.noted button{min-width:44px;min-height:44px;border:0;background:none;color:var(--go);font:600 14px system-ui;padding:0 8px;cursor:pointer}
.rules .add{display:block;width:100%;min-height:48px;font:inherit;color:inherit;background:var(--soft);border:0;border-radius:var(--r-m);padding:10px 14px;margin:0 0 8px}.rules .add::placeholder{color:var(--muted)}
.rules h2 b{margin-left:8px;color:var(--muted)}.rules .r{border-top:1px solid var(--line);padding:11px 0}.rules .r p{margin:0;line-height:1.4}.rules .r small{display:block;margin-top:2px;font-size:14px;color:var(--muted)}.rules details.r{padding:0}
.rules .r summary{justify-content:start;min-height:48px;padding:11px 0;color:inherit}.rules .r summary::after{content:none}.rules .r summary>span{min-width:0}.rules .r[open]>summary:has(small){position:absolute;width:1px;height:1px;min-height:0;padding:0;overflow:hidden;clip-path:inset(50%)}.rules .r[open]>summary+*{padding:11px 0;margin:0}
.rules .mine:not([open]) summary p{display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:2;overflow:hidden}.rules textarea{display:block;width:100%}.rules .b{display:flex;gap:8px;margin-top:8px;align-items:center}.rules .b :is(button,a){display:inline-flex;align-items:center;min-height:44px;padding:0 16px;border:1.5px solid var(--line);border-radius:var(--r-m);background:none;color:inherit;font:600 15px system-ui;text-decoration:none;cursor:pointer}.rules .b .k{background:var(--do);border-color:var(--do);color:var(--on-do)}.rules .b .d{margin-left:auto;border:0;color:var(--muted)}.learn{margin-top:12px}.learn time{font-size:13px;color:var(--muted);white-space:nowrap}
@media (prefers-color-scheme:dark){.proj{color:hsl(var(--h) 24% 76%)}.asleep li{opacity:.8}}
.later{display:grid;grid-template-columns:1fr 1fr;gap:10px;padding:2px 0 16px}.later p{grid-column:1/-1;margin:14px 0 0}.later .opt{margin:0;min-height:52px;text-align:center;font-size:16px;padding:8px}.later label{display:grid;gap:4px;font-size:15px;color:var(--muted);min-width:0}.later input{min-height:48px;min-width:0;width:100%;font:16px system-ui;color:inherit;background:var(--soft);border:0;border-radius:var(--r-m);padding:0 10px}.later div{grid-column:1/-1;display:flex;align-items:end;gap:10px}.later div label{flex:1}.later div .opt{width:88px;min-height:48px}
/* Home, Tasks and Chat: at the bottom of a phone, a slim row at the top of anything wider. Their place hangs on the window and never on the
   page, and neither the marked one nor the count changes a width. --tb is the room the bar takes on a phone. */
nav.tabbed{flex-wrap:wrap;row-gap:0}.tabbed .right{order:1;margin-left:auto}nav.tabbed .left-line{order:-1;flex:0 1 auto;min-height:44px;align-content:center}@media (max-width:699px){nav.tabbed .left-line{flex-direction:column;flex-wrap:nowrap;align-items:flex-start;justify-content:center;gap:0;line-height:1.45}}.left-line i{font-style:normal}.left-line i+i::before{content:"· "}
html:has(.tabbar){scrollbar-gutter:stable}.tabbar{position:fixed;z-index:5;justify-content:start;gap:40px}.tabbar a{position:relative}.tabbar a[aria-current]{color:var(--go);font-weight:600}.tabbar .i{display:none}
.tabbar span[data-name]::after{content:attr(data-name)/"";display:block;height:0;overflow:hidden;visibility:hidden;font-weight:600}
/* Find sits beside the tabs, or beside the usage on a phone. */
/* Wider than a phone the top is two rows on every page: the tabs and Find, then the usage or Back. */
@media (min-width:700px){.tabbar{top:max(14px,env(safe-area-inset-top));left:calc(var(--left) + 20px)}body:not(.chat) .tabbar{position:absolute}.tabbar b{position:absolute;left:calc(100% + 6px)}
main>nav{position:relative;min-height:88px;padding-top:44px}main>nav .right{position:absolute;top:0;right:0}.chat main>nav .right{top:max(14px,env(safe-area-inset-top));right:20px}}
.tabbar b{display:inline-grid;place-items:center;min-width:18px;height:18px;padding:0 4px;border-radius:50%;background:var(--do);color:var(--on-do);font:700 11px/1 system-ui}
@property --tb{syntax:"<length>";inherits:true;initial-value:0px}
@media (max-width:699px){
body:has(.tabbar){--tb:calc(53px + env(safe-area-inset-bottom));padding-bottom:var(--tb)}
.tabbar{left:0;right:0;bottom:0;display:grid;grid-template-columns:repeat(3,1fr);gap:0;padding-bottom:env(safe-area-inset-bottom);border-top:1px solid var(--line);background:var(--bg)}
.tabbar a{display:grid;justify-items:center;align-content:center;gap:2px;height:52px;font-size:12px;line-height:1.2}.tabbar .i{display:block}.tabbar b{position:absolute;top:4px;left:calc(50% + 6px)}
body:has(.tabbar) main{min-height:calc(100dvh - var(--tb))}body[data-empty] main{height:calc(100dvh - var(--tb,0px));min-height:0}
:is(.chat,[data-empty]):has(.tabbar) main .talk{bottom:var(--tb);padding-bottom:10px}
/* While someone writes, the keyboard needs the room and the bar is away. It comes back a moment late, so a tap on Send does not move. */
.tabbar{transition:visibility 0s .25s}body:has(.tabbar){transition:--tb .01s .25s}
body:has(textarea:focus,.word:focus){--tb:0px;transition:none}body:has(textarea:focus,.word:focus) .tabbar{visibility:hidden;transition:none}
}
/* A code review (src/review.js): where it is from, what it does, the comments, and one button that stays above the tabs. */
.mk{width:15px;height:15px;flex:none;fill:currentColor;color:var(--muted)}.card small .mk{width:13px;height:13px;margin-right:4px;vertical-align:-2px}.lane.rev .card{height:60px}
.from.src{display:flex;flex-wrap:wrap;align-items:center;gap:0 16px;margin:4px 0 0;font-size:15px}.src a{display:inline-flex;align-items:center;gap:6px;min-width:36px;min-height:36px;font-weight:600;text-decoration:none}.from.src+h1{margin-top:2px}
.n{color:var(--muted);font-size:15px;font-weight:600;white-space:nowrap}.src .n{margin-left:auto}
.meta{margin:0;font-size:15px;color:var(--muted)}.does{margin:10px 0 0;color:var(--muted)}.verdict{display:flex;gap:9px;margin:14px 0 0;font-weight:600;line-height:1.4}.verdict .i{width:20px;height:20px;margin-top:2px;color:var(--go)}
.cms{margin-top:20px}.cm{border:1px solid var(--line);border-radius:var(--r-m);padding:12px 14px 6px;margin:0 0 10px}.cm form{margin:0}.cm .top{display:flex;align-items:center;gap:2px;margin:-6px -8px 0 0}.cm .top b{flex:1;font-size:13px;font-weight:600;color:var(--muted)}.cm.must .top b{color:var(--warn)}
.cm button{display:grid;place-items:center;min-width:36px;min-height:36px;padding:0;border:0;border-radius:var(--r-s);background:none;color:var(--muted);font:600 15px system-ui;cursor:pointer}.cm .i{width:18px;height:18px}
.cm>p{margin:0 0 6px;font-size:16px;line-height:1.42;white-space:pre-wrap}.cm details{border:0}.cm summary,.cm>p.at{min-height:36px;display:flex;align-items:center;justify-content:space-between;gap:8px;margin:0;font:13px/1.4 ui-monospace,Menlo,monospace;color:var(--muted)}.cm pre{margin:0 0 8px;padding:10px;font-size:12.5px;line-height:1.5}
.cm.out{display:flex;align-items:center;gap:8px;padding:4px 8px 4px 14px;color:var(--muted);border-style:dashed}.cm.out>p{flex:1;min-width:0;margin:0;font-size:15px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.cm.out button{padding:0 8px;color:var(--go)}
.cm .ed{display:flex;flex-wrap:wrap;justify-content:flex-end;gap:8px;padding-bottom:6px}.ed textarea{flex:1 0 100%;min-height:80px;font-size:16px}.cm .ed button{padding:0 12px;color:var(--go)}.cm .ed .cancel{color:var(--muted)}
.tnote{margin:0 0 10px}.tnote label{display:flex;align-items:center;gap:10px;min-height:44px;font-weight:600;cursor:pointer}.tnote label span{flex:1;min-width:0}.tnote p{margin:0;font-size:15px;color:var(--muted)}.tnote button{min-height:44px;padding:0;border:0;background:none;color:var(--go);font:600 15px system-ui}
.tnote input{appearance:none;flex:none;position:relative;width:46px;height:44px;margin:0;cursor:pointer}.tnote input::before{content:"";position:absolute;inset:8px 0;border-radius:var(--r-l);background:var(--line)}.tnote input::after{content:"";position:absolute;top:11px;left:3px;width:22px;height:22px;border-radius:50%;background:var(--muted);transition:translate .15s}.tnote input:checked::before{background:var(--do)}.tnote input:checked::after{translate:18px;background:var(--on-do)}
.rbar .also{margin-left:.4em;font-size:14px;font-weight:400}
.cms~.folds ul{margin:0 0 14px;padding-left:22px}
main:has(.rbar){padding-bottom:0}.rbar{position:sticky;bottom:var(--tb,0px);z-index:3;display:flex;flex-wrap:wrap;align-items:flex-end;gap:10px;max-height:80dvh;overflow-y:auto;margin:auto -20px 0;padding:10px 20px max(10px,env(safe-area-inset-bottom));background:var(--bg)}@media (max-width:699px){.rbar{padding-bottom:10px}}html:has(.rbar){scroll-padding-bottom:calc(var(--tb,0px) + 90px)}
.rbar details{min-width:0;border:0}.rbar .go{flex:1}.rbar details[open]{flex:1 0 100%}.rbar summary::after,.rbar details[open]>summary::after{content:none}
.rbar .go>summary{justify-content:center;min-height:52px;padding:10px 16px;font-size:17px;text-align:center}.rbar .w>summary{justify-content:center;width:52px;min-height:52px;margin-left:auto;border:1.5px solid var(--line);border-radius:var(--r-m);color:inherit}
.rbar .yes{margin:0}.rbar form.answer{margin:0}.rbar.js details[open]>summary,.rbar.js:has(.go[open]) .w,.rbar.js:has(.w[open]) .go{display:none}
/* A mail or message that waits (send.js): only it, white also in the dark, edge to edge on a phone and a sheet on anything wider. On Home the
   white starts at the mail: the tabs and what stands above it keep the board's own colors. */
main:has(>.mail):not(:has(>.tabbed)),.mailed{padding:0}main:has(>.mail):not(:has(>.tabbed)),.mail,.mtop{background:#fff;color:#1f2328;color-scheme:light}
main:has(>.mail):not(:has(>.tabbed)){--ink:#1f2328;--muted:#5f6368;--line:#e4e6e8;--soft:#eef3f0;--go:#1c7350;--warn:#8f4a00;padding-top:env(safe-area-inset-top)}main:has(>.mail):not(:has(>.tabbed))>nav{padding:0 20px}
main:has(>.tabbed):has(>.mail){padding-bottom:0}.tabbed~:is(.mtop.from,.mail){margin-inline:-20px}.tabbed~.mtop.from{--line:#e4e6e8;margin-top:8px;border-radius:var(--r-l) var(--r-l) 0 0}.tabbed~.mskip a{color:var(--go)}
.mail{flex:1;display:flex;flex-direction:column;--ink:#1f2328;--muted:#5f6368;--line:#e4e6e8;--soft:#eef3f0;--go:#1c7350;--warn:#8f4a00;color:var(--ink)}
.mtop.from{display:flex;align-items:center;justify-content:space-between;gap:12px;min-height:56px;margin:0;padding:0 20px}.mtop a{display:grid;place-items:center;width:44px;height:44px;margin-left:-14px;color:#5f6368}.mst{color:#5f6368;font-size:15px}
.mail h1{margin:6px 16px 12px;font:500 20px/1.35 system-ui,-apple-system,sans-serif;letter-spacing:0}
.mail h1.mc{margin:0;padding:10px 16px 12px;border-bottom:1px solid var(--line);font-size:17px;font-weight:700}
.mh{display:flex;gap:12px;margin:0 16px 14px;font-size:15px;line-height:1.35}.mh>div{flex:1;min-width:0;padding-top:1px}.mr{margin:1px 0 0;color:var(--muted);font-size:14px;overflow-wrap:anywhere}.ma{color:var(--muted);font-weight:400;font-size:13px}
.face{flex:none;display:grid;place-items:center;width:40px;height:40px;border-radius:50%;background:#1c7350;color:#fff;font:600 17px system-ui}.face.sq{border-radius:var(--r-s);background:#4a6fa5}
.mh.sl{margin-top:14px;margin-bottom:6px}.mh.sl:not(:has(.mr)){margin-bottom:-14px}.mh.gh-{margin:0;padding:10px 16px;background:#f6f8fa;border-bottom:1px solid #d1d9e0}.mh.gh- .face{width:24px;height:24px;font-size:11px}.mh.gh-+.mf-wrap{margin-top:14px}.jira .mh.gh-{background:#fff;border:0;padding-top:12px}
.mf-wrap{position:relative;margin:0 16px 12px}.mail.slack .mf-wrap{margin-left:68px}.mframe{display:block;width:100%;height:60vh;border:0;background:#fff;color-scheme:light}.mtap{position:absolute;inset:0;cursor:pointer}
.mf{display:inline;cursor:pointer;border-radius:var(--r-xs)}
.mbox{display:block;width:100%;min-height:44px;margin:0;font:16px/1.5 Arial,Helvetica,sans-serif;color:#24333e;background:#eef6f2;border:2px solid #1c7350;border-radius:var(--r-m);padding:8px 10px;max-height:none;resize:none;field-sizing:content}.mbox:focus-visible{outline:none}.mf-wrap>.mbox{position:absolute;z-index:2;left:-12px;width:calc(100% + 24px)}
.mail .was{color:#8b9298;text-decoration:line-through;margin-right:6px}.mail .now{background:#dff1e8;border-radius:var(--r-xs);box-shadow:0 0 0 3px #dff1e8}
.mban{display:flex;align-items:center;justify-content:space-between;gap:12px;margin:0 16px 10px;padding:4px 14px;min-height:48px;border-radius:var(--r-m);background:var(--soft);font-size:15px}.mban span{min-width:0;overflow-wrap:anywhere}.mban button{min-width:44px;min-height:44px;border:0;background:none;color:var(--go);font:700 15px system-ui;cursor:pointer}
.mw{margin:0 16px 10px;padding:8px 14px;border:1.5px solid var(--warn);border-radius:var(--r-m);color:var(--warn);font-size:14px;line-height:1.4;overflow-wrap:anywhere}.mw p{margin:0}.mw ul{margin:4px 0 0;padding-left:18px;color:var(--ink)}
.mfiles{display:flex;flex-wrap:wrap;gap:8px;padding:14px 16px;border-top:1px solid var(--line)}.mfiles p{flex:1 0 100%}
.mfile{display:flex;align-items:center;gap:10px;max-width:100%;min-height:50px;padding:8px 14px 8px 9px;border:1px solid #dadce0;border-radius:var(--r-m);color:inherit;text-decoration:none;font-size:13px;line-height:1.3}.mfile i{flex:none;display:grid;place-items:center;width:32px;height:32px;border-radius:var(--r-s);background:#e8453c;color:#fff;font:700 10px system-ui}.mfile span{min-width:0;overflow-wrap:anywhere}.mfile small{display:block;font-size:11px;color:var(--muted)}
/* The bar keeps the page's own colors, dark or light, and stays at the bottom. */
:root{--mb-bg:#fbfcfb;--mb-ink:#18211d;--mb-soft:#eef3f0;--mb-line:#dfe6e2;--mb-pop:#fbfcfb;--mb-go:#1c7350;--mb-do:#1c7350;--mb-on:#fff;--mb-off:#eef3f0;--mb-warn:#8f4a00}@media (prefers-color-scheme:dark){:root{--mb-bg:#131514;--mb-ink:#e6e9e7;--mb-soft:#1e2120;--mb-line:#313635;--mb-pop:#1e2120;--mb-go:#93c4ad;--mb-do:#2b6650;--mb-on:#f1f6f3;--mb-off:#313635;--mb-warn:#dcb27c}}
.mbar{position:sticky;bottom:calc(var(--tb,0px) + max(12px,env(safe-area-inset-bottom)));z-index:3;margin:auto 12px max(12px,env(safe-area-inset-bottom));padding:9px;border:1px solid var(--mb-line);border-radius:var(--r-l);background:var(--mb-bg);color:var(--mb-ink);box-shadow:0 6px 24px rgb(0 0 0/.25);color-scheme:light dark}
.mbar .own{display:flex;align-items:flex-end;gap:8px}.mbar textarea::placeholder{font-size:14.5px}.mbar textarea{flex:1;min-width:0;min-height:46px;padding:11px 14px;font:16px/1.4 system-ui;color:inherit;background:var(--mb-soft);max-height:30dvh}
.mbar .send{flex:none;min-width:80px;min-height:46px;padding:0 16px;color:var(--mb-on);background:var(--mb-do)}.mbar .send:disabled{opacity:1;cursor:default}.mbar .send.change{background:var(--mb-off);color:var(--mb-go)}
.mbar .toss{display:none!important}.mbar .spoken{flex-wrap:nowrap}.mbar .spoken textarea{flex:1}.mbar form.mail-say .own button.send{display:inline-flex}.mbar .pop .opt.mic{display:flex;background:none;color:inherit}.mbar .say{margin:0 0 8px;font-size:14px;background:none;padding:0 4px}.mbar>.error{margin:0 4px 8px;font-size:15px;color:var(--mb-warn)}
.mplus{flex:none;border:0}.mplus>summary{justify-content:center;width:40px;min-height:46px;color:var(--mb-go);font-size:24px}.mplus>summary::after,.mplus[open]>summary::after{content:none}
.pop{position:absolute;left:0;right:0;bottom:calc(100% + 8px);max-height:60dvh;overflow-y:auto;padding:14px 16px;border:1px solid var(--mb-line);border-radius:var(--r-l);background:var(--mb-pop);box-shadow:0 6px 24px rgb(0 0 0/.3);font-size:15px;overflow-wrap:anywhere}.pop .opt{display:flex;justify-content:center;gap:8px;margin-top:8px;min-height:48px;padding-block:10px;text-align:center}
.medit{display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:8px}.medit p{flex:1 0 100%;margin:0 4px;font-size:15px;overflow-wrap:anywhere}.medit button,.medit a{display:inline-flex;align-items:center;min-height:46px;padding:0 16px;border:0;border-radius:var(--r-m);background:none;color:var(--mb-go);font:600 16px system-ui;text-decoration:none;cursor:pointer}.medit .go{margin-left:auto;background:var(--mb-do);color:#f1f6f3}
.mskip{margin:0;padding:0 20px 8px;text-align:center}.mskip a{display:inline-block;padding:10px;color:#1c7350}
@media (min-width:700px){main:has(>.mail):not(:has(>.tabbed)),.tabbed~:is(.mtop,.mail){border-inline:1px solid var(--line)}.tabbed~.mtop{border-top:1px solid var(--line)}}
/* The sheet over the list (peek.js): from the bottom on a phone, a panel beside the list on a wide screen. */
html.peeking{overflow:hidden}.scrim{position:fixed;inset:0;z-index:10;background:rgb(0 0 0/.55);opacity:0;transition:opacity .22s ease-out}.scrim.in{opacity:1}
.peek{position:fixed;z-index:11;left:0;right:0;bottom:0;display:flex;flex-direction:column;max-width:680px;max-height:min(92dvh,calc(100dvh - 62px - env(safe-area-inset-top)));margin-inline:auto;border-radius:var(--r-l) var(--r-l) 0 0;background:var(--bg);box-shadow:0 -6px 30px rgb(0 0 0/.3);translate:0 100%;transition:translate .22s ease-out}.peek.in{translate:0 0}:is(.peek,#pk-title,.calm):focus{outline:0}.peek.busy form{opacity:.55}.pk-body .error{margin:0 0 12px}
/* The note with Undo stands above the sheet, which leaves room for it at the top. */
.peeking .toast{z-index:12}
.pk-grab{flex:none;height:20px;touch-action:none}.pk-grab::before{content:"";display:block;width:36px;height:5px;margin:8px auto 0;border-radius:var(--r-xs);background:var(--line)}
.pk-head{flex:none;display:flex;align-items:center;justify-content:space-between;gap:12px;min-height:44px;padding:0 20px;touch-action:none}.pk-head .proj{margin:0;padding:0}.pk-head a{display:flex;align-items:center;justify-content:flex-end;min-width:44px;min-height:44px;color:var(--go);font-weight:600;text-decoration:none}
.pk-body{flex:1 1 auto;min-height:0;overflow-y:auto;overscroll-behavior:contain;padding:0 20px 8px}.pk-body:last-child{padding-bottom:max(14px,env(safe-area-inset-bottom))}.pk-body form.answer{margin:0 0 14px}.pk-body h2{margin:4px 0 8px;font:650 23px/1.25 ui-rounded,"SF Pro Rounded",system-ui,sans-serif;text-wrap:balance}
.pk-foot{flex:none;max-height:70dvh;overflow-y:auto;overscroll-behavior:contain;padding:0 20px}.pk-foot form.talk{margin:0;padding:8px 0 max(14px,env(safe-area-inset-bottom))}.pk-foot>.words{font-weight:600}.pk-foot>.yes{margin:0 0 max(14px,env(safe-area-inset-bottom))}.pk-foot .yes .words{font-size:17px}.pk-more{flex:none;justify-content:center;min-height:44px}.pk-foot:has(+.pk-more)>.yes{margin-bottom:4px}.peek>.pk-more{margin-bottom:max(6px,env(safe-area-inset-bottom))}.peek .mbar{bottom:max(12px,env(safe-area-inset-bottom))}.pk-foot>a.opt{display:block;margin-bottom:max(14px,env(safe-area-inset-bottom));text-align:center;text-decoration:none}
/* The panel stands beside the column. Where the screen has no room for both, the list ends sooner; its left edge and the tabs stay. */
@media (min-width:1200px){.scrim{display:none}html.peeking{overflow:auto}.peeking main{max-width:min(680px,calc(100% - var(--left) - 540px))}.peeking .toast{top:auto;bottom:20px;left:calc((100% - 540px)/2);max-width:min(520px,calc(100% - 580px))}.peek{left:auto;top:16px;right:max(20px,calc(50% - 860px));bottom:16px;width:520px;max-width:none;max-height:none;margin:0;border:1px solid var(--line);border-radius:var(--r-l);box-shadow:none;overflow:hidden;translate:24px 0;opacity:0;transition:translate .22s ease-out,opacity .22s ease-out}.peek.in{translate:0 0;opacity:1}.pk-grab{display:none}.pk-head{padding-top:8px}.card.peeked{background:var(--soft)}}
@media (min-width:1200px) and (max-width:1719px){.peeking main>nav .left-line{flex-wrap:nowrap;overflow:hidden}}
@media (prefers-reduced-motion:reduce){.peek,.scrim{transition:none}}
/* Always in view at the bottom of the screen. It keeps its own room on the page, so it covers nothing, and opens upwards. */
.right{display:flex;gap:18px;white-space:nowrap}nav .go{gap:6px;color:var(--go);font-weight:600}.nextq{margin-top:12px;min-height:50px;text-decoration:none}
/* The list of tasks: one dense column, a mark for the state, few lines. The headings stay while their rows pass under them. */
.calm{padding-bottom:20px}.lane,.machines{margin-top:12px}.calm>:first-child{margin-top:0}
.gh{position:sticky;top:env(safe-area-inset-top);z-index:2;display:flex;align-items:center;justify-content:space-between;gap:10px;min-height:44px;background:var(--bg)}.gh h2{margin:0;font-size:13px;font-weight:600;color:var(--muted)}.gh h2 b,.older summary b{margin-left:6px;font-weight:500}
.calm .none{margin:0;padding:10px 0;font-size:15px;color:var(--muted)}.calm .yes{margin:4px 0 8px}
.card,.learn a,.machines li>*{display:flex;align-items:center;gap:12px;min-height:48px;margin:0 -10px;padding:0 10px;border-radius:var(--r-s);font-size:16px;text-decoration:none}
a.card:active,.learn a:active,.machines li>a:active{background:var(--soft)}@media(hover:hover){a.card:hover,.learn a:hover,.machines li>a:hover{background:var(--soft)}}
.card>.i,.learn .i,.machines li .i{flex:none;width:18px;height:18px;color:var(--muted)}.lane:is(.ask,.working) .card>.i,.machines .busy .i{color:var(--go)}.card.goes>.i,.card small.gf{color:var(--go)}.card small.gf{font-weight:600}
.calm .t{flex:1;min-width:0}.calm .t>*{display:block;overflow:hidden;white-space:nowrap;text-overflow:ellipsis}.card strong{font-weight:400}.card small,.machines li span span{font-size:13px;color:var(--muted)}.calm .t>small.untaken,.tile small.untaken,.asked .w span.untaken{white-space:normal;color:var(--warn)}
.lane.ask .card{align-items:flex-start;padding-block:13px}.lane.ask .card strong{font-weight:650;line-height:21px;white-space:normal;display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:2}.lane.ask .card>.i{margin-top:1.5px}.lane.ask .card :is(.tag,time){line-height:21px}
.card .tag{flex:none;min-width:22px;text-align:right;font-size:12px;font-weight:600;color:var(--muted)}.card .who{max-width:96px;overflow:hidden;white-space:nowrap;text-overflow:ellipsis;font-weight:400}.card time{flex:none;min-width:46px;text-align:right;font-size:13px;color:var(--muted);white-space:nowrap}
.older{border:0}.older summary{justify-content:flex-start;gap:8px}.older summary::after,.older[open]>summary::after{content:"";width:6px;height:6px;margin-top:-4px;border:solid currentColor;border-width:0 1.5px 1.5px 0;transform:rotate(45deg)}.older[open]>summary::after{margin-top:2px;transform:rotate(225deg)}.calm .older summary{min-height:48px;padding-left:28.5px;font-size:14px;color:var(--muted)}
.only{margin:0}.only select{min-height:44px;max-width:220px;border:0;background:none;color:var(--muted);font:500 13px system-ui}.only .picker{flex:none;max-width:220px}.only .picker>button{min-height:44px;justify-content:flex-end;gap:8px;padding:0 0 0 8px;background:none;color:var(--muted);font:500 13px system-ui}.only .picker>button::after{margin-right:1.5px}
.machines section.asleep li{opacity:.6}.machines h3{display:grid;margin:8px 0 2px;font-size:15px}.machines h3 small{font-size:13px;font-weight:400;color:var(--muted)}.machines ul{list-style:none;margin:0;padding:0}.machines li span span{line-height:1.4}.machines li>*{align-items:flex-start;padding-block:6px}.machines li .i{margin-top:3px}
/* "You asked for": its group in Tasks with the button beside the heading, and its tile on the home page. */
.lane.mine .card,.lane.next .card:has(small){min-height:56px}.lane.mine .card:is(.building,.done)>.i{color:var(--go)}.ups{margin:0}.ups button{min-width:44px;min-height:44px;padding:0;border:0;background:none;color:var(--go);font:600 15px system-ui;cursor:pointer}.ups button:disabled{color:var(--muted);cursor:default}.again{text-align:center}
.tile.asked{grid-column:1/-1;min-height:0;padding-bottom:4px}.asked .head{margin-bottom:8px}.asked h2{font-size:20px}.asked>p{margin:-4px 0 8px;font-size:14px;color:var(--muted)}.asked .more-of{justify-content:flex-end;min-width:44px;color:var(--go)}
.asked .r{display:flex;align-items:center;gap:12px;min-height:56px;border-top:1px solid var(--line)}.views .asked .r .i{flex:none;width:20px;height:20px;color:var(--muted)}.views .asked .r:is(.building,.done) .i{color:var(--go)}.asked .w{flex:1;min-width:0}.asked .w>*{display:block;overflow:hidden;white-space:nowrap;text-overflow:ellipsis}.asked .w strong{font-weight:500;font-size:16px}.asked .w span,.asked .r time{font-size:14px;color:var(--muted)}
/* A round mark has a little air inside its own box: its edge, not the box, is in line with the headings. */
:is(.card,.learn a,.machines li>*,.status,#log .ev:not(.rest-of))>.i:first-child{margin-left:-1.5px}
.views{flex:1;min-height:0;display:flex;overflow-x:auto;scroll-snap-type:x mandatory;overscroll-behavior:none;scrollbar-width:none;margin:0 -20px}
/* A view never scrolls up and down: app.js leaves out what does not fit, and then marks it. Without room for even that, it scrolls. */
.views>section{position:relative;container-type:size;flex:0 0 100%;min-width:0;scroll-snap-align:start;scroll-snap-stop:always;overflow:hidden auto;padding:10px 20px 12px}.views>.fits{overflow:hidden}.head{display:flex;align-items:center;justify-content:space-between;gap:10px}.more-of{flex:none;display:flex;align-items:center;min-height:44px;margin:-8px 0;font-size:15px;font-weight:600}.views a{text-decoration:none}.views h2{margin:0}
.views time{flex:none;font-size:15px;color:var(--muted);white-space:nowrap}.views .i{color:var(--go)}.one,.two{display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:1;overflow:hidden;min-width:0}.two{-webkit-line-clamp:2}
.grid{display:grid;grid-template-columns:1fr 1fr;gap:12px}.tile{display:flex;flex-direction:column;min-width:0;min-height:112px;border-radius:var(--r-l);padding:15px 16px;background:var(--soft);line-height:1.3}.tile b{font:650 34px/1 ui-rounded,"SF Pro Rounded",system-ui,sans-serif;margin-bottom:6px}.tile b.long{font-size:22px;line-height:1.15}.tile small{font-size:15px;color:var(--muted)}
.work{grid-column:1/-1;min-width:0;background:var(--live);color:var(--on-live);min-height:0}.work h2{color:var(--live-title);font:650 24px/1.2 ui-rounded,"SF Pro Rounded",system-ui,sans-serif}.work p{margin:4px 0 0}.work>a{display:flex;align-items:center;justify-content:space-between;gap:10px;min-height:44px;border-top:1px solid color-mix(in srgb,currentColor 25%,transparent)}.work .head{margin-bottom:10px}.work time{color:inherit}.work>a .one{flex:1}.work>a .i{flex:none;color:inherit;opacity:.6}.work>.new .one{font-weight:650}.work>.new .i{color:var(--live-title);opacity:1}
.day{display:block;margin-top:16px}.rail{display:block;position:relative;height:3px;margin:0 11px;border-radius:var(--r-xs);background:var(--line)}.rail i{position:absolute;top:50%;width:22px;height:22px;margin:-11px;border-radius:50%;background:var(--soft)}.rail .i{display:block;width:22px;height:22px}.rail .end path{stroke:var(--soft)}.day small{display:flex;justify-content:space-between;margin-top:13px;font-size:13px}
.fin,.set{grid-column:1/-1}.tile.set{flex-direction:row;align-items:center;gap:10px;min-height:48px;padding-block:8px}.set .one{flex:1}.set .i{flex:none;color:var(--muted)}
.set.owed{flex-wrap:wrap;row-gap:0}.set.owed .one{flex:1 0 auto;max-width:calc(100% - 32px)}.set.owed time{margin-left:auto}
.use{grid-column:1/-1;min-height:0;gap:8px;color:inherit;text-decoration:none}section.use{margin:0 0 12px;gap:14px}.use h2{margin:0;font-size:20px}.acc{display:grid;grid-template-columns:88px 1fr auto;align-items:center;gap:12px;font-size:16px}.tile .acc b{margin:0;min-width:74px;text-align:right;font:600 15px/1.3 system-ui,sans-serif}.gauge{display:block;height:8px;border-radius:var(--r-xs);background:var(--line);overflow:hidden}.gauge i{display:block;height:100%;border-radius:var(--r-xs);background:var(--go)}.gauge.low i{background:var(--warn)}.use b.low{color:var(--warn)}.use .limit{display:grid;gap:5px}.use .limit .acc{grid-template-columns:1fr auto;gap:6px 12px}.use .limit .gauge{grid-area:2/1/auto/-1}.acc>small{grid-column:2/-1;text-align:right}
nav:has(.left-line){flex-wrap:wrap;row-gap:0}nav .left-line{flex:0 0 100%;min-height:32px;flex-wrap:wrap;align-content:center;gap:0 14px;font-size:13px;white-space:nowrap;color:var(--muted)}.left-line b{color:inherit;font-weight:600}.left-line b.low{color:var(--warn)}
/* What waits for a typed yes. */
.yes{flex:none;border:2px solid var(--go);border-radius:var(--r-m);padding:12px 14px;margin:12px 0 10px}.yes p{margin:0}.yes>a.two{margin:0 0 4px;text-decoration:none;color:var(--muted);font-size:15px;line-height:1.35}.yes .words{margin:0;overflow-wrap:anywhere;font-size:20px;line-height:1.3;font-weight:650;user-select:none;-webkit-user-select:none}.yes-box{display:flex;gap:8px;margin:10px 0 0}.word{flex:1;min-width:0;min-height:44px;font:inherit;font-size:16px;color:inherit;background:var(--soft);border:1.5px solid transparent;border-radius:var(--r-m);padding:0 14px}.yes-go{min-height:44px;font-family:inherit;font-weight:600;font-size:16px;line-height:1;color:var(--on-do);background:var(--do);border:0;border-radius:var(--r-m);padding:0 18px;cursor:pointer}
#yes .yes{padding:8px 14.5px;margin:0 0 8px;border-width:1.5px}#yes .words{font-size:17px}#yes .words a{color:inherit;text-decoration:none}#yes .yes-box{margin-top:6px}#yes .ysee{display:flex;align-items:center;gap:12px;margin:-6px 0}.ysee span{flex:1;min-width:0;overflow:hidden;white-space:nowrap;text-overflow:ellipsis;font-size:15px;color:var(--muted)}.ysee .see{flex:none;display:flex;align-items:center;justify-content:flex-end;min-width:44px;min-height:44px;margin:0 0 0 auto;font-size:15px;font-weight:600;color:var(--go);text-decoration:none}
/* The keyboard is up on a small phone (app.js): the summary goes, and See task stands beside the words. */
.low #yes .yes{display:grid;grid-template-columns:1fr auto;column-gap:12px;align-items:center}.low #yes .words{max-height:3.9em;overflow:auto}.low #yes .ysee{grid-area:1/2}.low #yes .ysee span{display:none}.low #yes .yes-box{grid-column:1/-1}.yes-more{display:flex;align-items:center;min-height:36px;color:var(--go);font-size:15px;font-weight:600;text-decoration:none}
/* The other quiet marks (marks.js): the note above the box and the circles. */
.ev{display:flex;align-items:center;gap:10px;min-height:44px;text-decoration:none}.ev .i{flex:none;color:var(--go)}.ev .one{flex:1}.ev time{flex:none;font-size:14px;color:var(--muted)}#log .ev{min-height:32px;padding:0;color:var(--muted);font-size:15px}#log .ev+.ev{margin-top:-8px}#log .ev.rest-of{justify-content:center;gap:16px}.rest-of span{display:inline-flex;align-items:center;gap:5px}.rest-of .i{width:18px;height:18px}#log .ev .i{color:inherit}
nav>a{white-space:nowrap}
/* Find a task: at the right of the top line, then a box over the page (find.js) or, without scripts, a page. */
nav a.find{justify-content:flex-end;gap:7px;min-width:44px;color:var(--go);font-weight:600}.find>.i{width:22px;height:22px}@media (max-width:374px){nav a.find span{display:none}
/* Notify me and Install app keep Find on the top line: the usage goes under them. */
nav.tabbed:has(.right>button:not([hidden])) :is(.left-line,.vline){order:2;flex:0 0 100%}}
dialog.find{width:min(680px,100%);margin:0 0 0 var(--left);padding:max(14px,env(safe-area-inset-top)) 20px 0;background:var(--bg);color:var(--ink)}dialog.find::backdrop{background:var(--bg)}html:has(dialog.find[open]){overflow:hidden}
.fbar{flex:none;display:flex;align-items:center;gap:10px;min-height:52px;padding:0 4px 0 14px;border:1.5px solid transparent;border-radius:var(--r-m);background:var(--soft)}.fbar:focus-within{border-color:var(--go)}.fbar>.i{flex:none}.fbar input{flex:1;min-width:0;min-height:49px;padding:0;border:0;background:none;color:inherit;font:inherit;outline:0}.fbar button{flex:none;min-width:56px;min-height:44px;border:0;border-radius:var(--r-s);background:none;color:var(--muted);font:inherit;cursor:pointer}
.found{flex:1;min-height:0;overflow-y:auto;overscroll-behavior:contain;padding-bottom:max(14px,env(safe-area-inset-bottom))}.fn{margin:20px 0 4px;font-size:15px;font-weight:600;color:var(--muted)}
.fr{display:block;padding:12px 0;border-bottom:1px solid var(--line);color:inherit;text-decoration:none;line-height:1.35}.fr>*{display:block}.fr strong{font-weight:600}.fr span,.fr small{margin-top:4px;font-size:15px;color:var(--muted)}.fr small{overflow:hidden;white-space:nowrap;text-overflow:ellipsis;font-size:14px}.fr mark{background:none;color:var(--go);font-weight:700}.fr:focus-visible{outline-offset:-3px}
dialog.sheet{width:100%;max-width:680px;height:fit-content;max-height:80dvh;margin:auto auto 0;padding:8px 20px max(20px,env(safe-area-inset-bottom));border-radius:var(--r-l) var(--r-l) 0 0;background:var(--bg);color:var(--ink);overflow:auto;overscroll-behavior:contain}dialog.sheet::backdrop{background:rgb(0 0 0/.5)}.sheet h2{margin:12px 0 2px;font-size:15px;color:var(--muted)}.sheet button{align-self:flex-end;min-height:44px;padding:0 0 0 20px;border:0;background:none;color:var(--go);font:600 16px system-ui;cursor:pointer}
.talk{position:relative}.note{position:absolute;left:50%;bottom:calc(100% + 8px);transform:translateX(-50%);z-index:3;pointer-events:none;width:max-content;max-width:calc(100% - 40px);padding:0 18px 0 10px;border:1px solid var(--line);border-radius:var(--r-l);background:var(--bg);box-shadow:0 4px 18px rgb(0 0 0/.25);font-size:15px;animation:note 4s both}.note time{display:none}@keyframes note{0%,100%{opacity:0}8%,88%{opacity:1}}
.circles label{position:relative}.circles .dot{position:absolute;top:36px;right:0;display:flex;align-items:center;gap:1px;height:24px;padding:0 6px 0 2px;border-radius:var(--r-m);background:var(--bg);color:var(--go);font:700 13px/1 system-ui}.circles .dot .i{width:20px;height:20px}
.projects{display:flex;flex-direction:column;gap:10px}.projects>input{position:absolute;opacity:0;pointer-events:none}.circles{flex:none;display:flex;justify-content:flex-start;gap:9px;overflow:hidden;margin:0 -4px;padding:3px 4px 4px}.circles :is(label,a){flex:none;width:62px;display:grid;justify-items:center;align-content:start;gap:7px;font-size:13px;line-height:1.2;text-align:center;color:var(--muted);cursor:pointer;-webkit-tap-highlight-color:transparent}
.circles i{display:grid;place-items:center;width:58px;height:58px;border-radius:50%;font:700 20px/1 system-ui;color:var(--pt);background:hsl(var(--h) var(--ps) var(--pl));border:3px solid var(--bg);outline:3px solid var(--line)}.circles a i{color:var(--ink);background:var(--soft)}.circles .busy i{outline-color:var(--go)}
.panel{display:none;flex:none;min-width:0;--y:18px;--x:16px;border-radius:var(--r-l);overflow:hidden;padding:var(--y) var(--x);background:hsl(var(--h) 45% 50%/.12)}.panel .now+.now{margin-top:16px}.now .status{margin-bottom:6px}.now h2{font:650 25px/1.2 ui-rounded,"SF Pro Rounded",system-ui,sans-serif;-webkit-line-clamp:3}.now p{margin:4px 0 0;color:var(--muted)}.panel .look{position:relative;display:block;flex:none;height:clamp(110px,34cqh,260px);margin:8px calc(-1*var(--x)) calc(-1*var(--y))}.look img{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;object-position:top}
${Array.from({ length: 8 }, (_, n) => `.projects:has(#p${n}:checked) #panel${n}{display:flex;flex-direction:column}.projects:has(#p${n}:checked) [for=p${n}]{color:var(--ink);font-weight:650}.projects:has(#p${n}:focus-visible) [for=p${n}] i`).join("{outline-color:var(--ink)}\n")}{outline-color:var(--ink)}
.fact{display:flex;align-items:center;gap:10px;min-height:46px}.fact .one{flex:1}.panel .now~.fact{border-top:1px solid hsl(var(--h) 30% 50%/.3)}.panel .now+.fact{margin-top:16px}
.sessions .head h2{font:650 29px/1.2 ui-rounded,"SF Pro Rounded",system-ui,sans-serif;letter-spacing:-.01em}.sessions .head{align-items:flex-start;padding-top:2px;margin-bottom:10px}.sessions .more-of{margin:-12px 0}
/* Every view starts at the same line: words start at the top of their letters. */
.sessions .head h2,.projects>.muted{text-box:trim-start cap alphabetic}@supports not (text-box:trim-start cap alphabetic){.sessions .head h2,.projects>.muted{margin-top:-.23em}}.row{display:grid;grid-template-columns:34px 1fr;gap:12px;padding:9px 0}.row>i{display:grid;place-items:center;height:34px;margin-top:2px;border-radius:var(--r-s);font:700 14px/1 system-ui;color:var(--pt);background:hsl(var(--h) var(--ps) var(--pl))}.row>div{min-width:0}.row strong{font-weight:600;line-height:1.35}.row p{display:flex;justify-content:space-between;gap:12px;margin:1px 0 0;font-size:15px;line-height:1.4;color:var(--muted)}
@media (prefers-color-scheme:dark){.offer{border-color:var(--line)}.panel{background:var(--soft)}.panel .now~.fact{border-color:var(--line)}}
.hero{display:block;margin:10px 0 6px;border-radius:var(--r-l);overflow:hidden;background:var(--soft)}.hero img{display:block;width:100%;height:clamp(110px,28cqh,190px);object-fit:cover;object-position:top}.hero .fact{padding:4px 14px;font-weight:600}.sessions>.fact{padding-left:46px}.sessions>.fact>.i:first-child{margin:0 8px 0 -40px}.others{color:var(--go);font-weight:600}
@container (max-height:480px){.tile{min-height:78px}.tile:not(.pic){padding:11px 16px}.tile b{font-size:26px;margin-bottom:3px}.tile b.long{font-size:18px}.tile small.two,.pic .two,.row .two,.now p.two{-webkit-line-clamp:1}.work h2{font-size:21px}.work .head{margin-bottom:5px}.sessions .head h2{font-size:24px}.sessions .head{margin-bottom:4px}.panel{--y:12px;--x:16px}.now h2{font-size:21px;-webkit-line-clamp:2}.panel .now+.now{margin-top:8px}.panel .now+.fact{margin-top:8px}}
/* The bar at the bottom took height from the smallest phones: the tiles close up, and the day's line goes before anything is cut. */
@container (max-height:420px){.tile:not(.pic){min-height:0;padding:8px 16px}.grid{gap:8px}.day{margin-top:8px}.day small{margin-top:8px}.hero img{height:64px}.row{padding:5px 0}}
@container (max-height:360px){.day{display:none}}
@container (max-height:300px){.circles span{display:none}.circles :is(label,a){width:44px}.circles i{width:40px;height:40px;font-size:15px}.circles .dot{top:20px;height:20px;font-size:12px}.circles .dot .i{width:16px;height:16px}.now h2{-webkit-line-clamp:1}}
.dots{display:flex;justify-content:center;min-height:0}.dots a{display:grid;place-items:center;width:34px;min-height:36px}.dots a::before{content:"";width:8px;height:8px;border-radius:50%;background:var(--muted);opacity:.4}.dots a[aria-current]::before{background:var(--go);opacity:1}
/* News on Home: a card never gives way. On a low screen it closes up, more so under a typed yes. */
.news{flex:none;display:flex;flex-direction:column;gap:12px;margin-top:12px}.yes~.news{margin-top:0}.nc{position:relative;padding:14px 16px;border-radius:var(--r-l);background:var(--soft);line-height:1.35}.nc h2{display:flex;align-items:center;gap:9px;min-height:22px;margin:0;padding-right:30px;font:600 16px/1.35 system-ui}.nc h2 .i{flex:none;width:19px;height:19px;color:var(--go)}.nc.warn h2,.nc.warn h2 .i{color:var(--warn)}.nc h2 .two{-webkit-line-clamp:4}.nc p{margin:3px 0 0;font-size:15px;color:var(--muted)}
.nc .x{position:absolute;top:3px;right:3px;margin:0}.nc .x button{display:grid;place-items:center;width:44px;height:44px;padding:0;border:0;border-radius:var(--r-m);background:none;color:var(--muted);cursor:pointer}.nc .x .i{width:18px;height:18px}.nc .acts{margin-top:11px;align-items:center}.nc .acts :is(button,a):not(.go,.rest-n){background:var(--line)}.nc .acts .rest-n{margin-left:auto;min-width:44px;padding:0;background:none;color:var(--muted);font-weight:500}.nc [role=status]{display:flex;align-items:center;min-height:44px;font-weight:600;font-size:15px}
.views>.full>*{display:none!important}
@media (max-height:760px){.news{gap:8px}.nc{padding-block:9px}.nc .acts{margin-top:6px}.nc h2 .two,.nc p{-webkit-line-clamp:2}main:has(>.news)>.yes{margin-bottom:8px}}
@media (max-height:640px){.nc{padding-block:6px}.nc p{margin:0}.nc .acts{margin-top:2px}.news{gap:6px}main:has(>.news)>.yes{padding-block:8px;margin-bottom:4px}main:has(>.news)>.yes>a.two{-webkit-line-clamp:1}main:has(>.news)>.yes .words{font-size:17px}main:has(>.news)>.yes .yes-box{margin-top:6px}main:has(>.news)>.yes~.dots{display:none}main:has(>.yes)>.news:not(.open) .nc :is(h2 .two,p){-webkit-line-clamp:1}}
@media (max-width:374px){.nc .acts{gap:6px}.nc .acts :is(button,a){padding:0 9px;font-size:14px}}
/* The checks: a row of Tasks, and its page. */
.learn .warn :is(.i,time){color:var(--warn)}.learn .warn time{font-weight:600}.learn .t{flex:none}.learn time{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;text-align:right}.learn+.learn{margin-top:0}
.check summary{display:block;padding:14px 0;color:var(--ink)}details.check>summary::after{content:none}h1+.check:not(.bad){border-top:0}.check+.check.bad,.lost+.check{margin-top:14px}
.check .hd{display:flex;align-items:baseline;gap:10px}.check strong{flex:1;min-width:0;font-weight:600;font-size:17px;color:var(--ink)}.check time{flex:none;color:var(--muted);font-size:15px}
.check p{margin:2px 0 0;font-size:15px;color:var(--muted)}.check p.ink,.check[open] summary span.gist{color:var(--ink)}.check[open] summary{padding-bottom:0}.told>p.ink:first-child{margin-top:8px}.check .gist{display:block;margin:2px 0 0;font-size:15px;color:var(--muted)}.check a.gist{display:flex;align-items:center;min-height:44px;margin:0 0 -11px;color:var(--go);font-weight:600;text-decoration:none}
.check .told{padding-bottom:14px}.check ul{list-style:none;margin:10px 0 0;padding:0;font-size:15px}.check li{display:flex;gap:10px;padding:5px 0}.check li span{flex:1;min-width:0}
.check.bad{border:0;border-left:2px solid var(--warn);padding:2px 0 2px 14px;margin-bottom:18px}.check.bad .st{color:var(--warn);font-weight:600}
.acts{display:flex;gap:8px;margin-top:12px;flex-wrap:wrap}.acts form{margin:0}.acts :is(button,a){display:inline-flex;align-items:center;justify-content:center;min-height:44px;padding:0 18px;border:0;border-radius:var(--r-l);font:600 15px system-ui;background:var(--soft);color:var(--ink);text-decoration:none;cursor:pointer}.acts .go{background:var(--go);color:var(--on-go)}
/* Your numbers, and the notice on Home (tally.js). */
.nn{display:grid;grid-template-columns:1fr 1fr;gap:10px;margin-bottom:20px}.nn div{padding:16px;border-radius:var(--r-l);background:var(--soft)}.nn b{display:block;font:700 32px/1.2 ui-rounded,"SF Pro Rounded",system-ui,sans-serif;white-space:nowrap}.nn small{display:block;margin-top:4px;font-size:14px;line-height:1.35;color:var(--muted)}h1+.sum{margin-top:-8px}
.opt.share,.opt.every{margin-bottom:12px;text-align:center}.opt.every{display:block;text-decoration:none;font-weight:600}.every-board h2{font-size:17px;margin:24px 0 8px}.every-board p{color:var(--muted)}
.totals-on{display:flex;align-items:center;justify-content:space-between;gap:12px;min-height:56px;border-top:1px solid var(--line);padding:6px 0}.totals-on strong{display:block}.totals-on small{display:block;font-size:14px;color:var(--muted)}.totals-on form{flex:none;margin:0}
.tg{position:relative;display:block;width:56px;height:44px;padding:0;border:0;background:none;cursor:pointer}.tg::before{content:"";position:absolute;inset:7px 0;border-radius:var(--r-l);background:var(--line)}.tg::after{content:"";position:absolute;top:11px;left:4px;width:22px;height:22px;border-radius:50%;background:var(--muted)}.tg[aria-checked=true]::before{background:var(--do)}.tg[aria-checked=true]::after{left:30px;background:var(--on-do)}
.more-totals{border-bottom:1px solid var(--line)}.more-totals .opt{text-align:center}.sent pre{margin:0 0 14px;font-size:13px}
.notice{margin-top:12px;padding:16px;border-radius:var(--r-l);background:var(--soft)}.notice h2{margin:0 0 6px;font-size:20px}.notice p{margin:0 0 8px;font-size:16px;line-height:1.45}.notice .muted{font-size:15px}.notice form{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin-top:14px}.notice .opt{min-height:48px;padding:10px;text-align:center}.notice .opt.pick{font-size:17px}.notice>a{display:flex;align-items:center;justify-content:center;min-height:44px;margin:4px 0 -8px;color:var(--go);font-weight:600;text-decoration:none}
.ck-say{margin:14px 0 0;text-align:left}.check .ck-you,.ck-you{margin:14px 0 0 auto;width:fit-content;max-width:85%;background:var(--soft);color:var(--ink);border-radius:var(--r-l);padding:9px 14px;font-size:15px;overflow-wrap:anywhere}.check .ck-you+.ink,.ck-you+.ink{margin:10px 0 0;font-size:15px}.ck-add h2{margin:26px 0 0;font-size:15px;font-weight:600;color:var(--muted)}.ck-add .ck-say{margin-top:8px}
.check.unknown{opacity:.65}.lost{margin:16px 0 8px;color:var(--muted);font-size:15px}
.sr{position:absolute;width:1px;height:1px;margin:0;overflow:hidden;clip-path:inset(50%)}
form.talk{margin:4px 0 0}[data-empty] .talk{margin-top:auto}.rest .talk{margin-top:28px;text-align:left}
:is(.chat,[data-empty]) main{padding-bottom:0}[data-empty] main{height:100dvh}html:has([data-empty]){overscroll-behavior:none}#log{flex:1;display:flex;flex-direction:column;gap:12px;padding:16px 0}
/* Chat opens at the newest message, so its bar stays on the screen: the way back is always there. */
.chat main{padding-top:0}.chat main>nav{position:sticky;top:0;z-index:2;background:var(--bg);margin-inline:-20px;padding:max(14px,env(safe-area-inset-top)) 20px 0}@media (min-width:700px){.chat main>nav{padding-top:calc(max(14px,env(safe-area-inset-top)) + 44px)}}.chat .msg{scroll-margin-top:calc(68px + env(safe-area-inset-top))}@media (min-width:700px){.chat .msg{scroll-margin-top:112px}}
.msg{max-width:88%;border-radius:var(--r-l);padding:11px 16px;overflow-wrap:anywhere}.msg.you{align-self:flex-end;background:var(--do);color:var(--on-do)}.msg.agent{align-self:flex-start;background:var(--soft)}.msg.agent a{color:var(--go)}.msg>:last-child{margin-bottom:0}.msg ul,.msg ol{padding-left:20px;margin:0 0 12px}
/* A reply: the quote above the box and above the sent message. A pulled message shows an arrow on its left. */
.quote{display:flex;align-items:center;gap:8px;margin:0 0 8px;border-left:4px solid var(--go);border-radius:var(--r-xs);padding-left:12px;font-size:15px;line-height:1.35}.quote p{flex:1;min-width:0;margin:0}.quote b,.q b{display:block;color:var(--go)}.quote span,.q span{display:block;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.quote span{color:var(--muted)}.quote button{flex:none;width:44px;height:44px;margin-right:4px;border:0;background:none;color:var(--muted);font:300 26px/1 system-ui;cursor:pointer}
.msg .q{display:block;margin:2px 0 8px;border-left:3px solid currentColor;padding:1px 0 1px 10px;font-size:14px;line-height:1.4;color:inherit;text-decoration:none;opacity:.85}.msg .q b{color:inherit}
.msg{position:relative;touch-action:pan-y pinch-zoom}.pull::before{content:"";position:absolute;left:-40px;top:50%;width:22px;height:22px;margin-top:-11px;background:var(--go);opacity:var(--far,.4);clip-path:polygon(0 45%,42% 8%,42% 32%,72% 32%,100% 62%,100% 92%,84% 92%,84% 68%,66% 56%,42% 56%,42% 82%)}
.ref{display:block;font-size:14px;opacity:.85;margin-bottom:4px}.said .ref{margin:0 0 0 auto}span.ref{display:flex;align-items:center;gap:4px}.ref .i{width:16px;height:16px}.line{display:flex;align-items:center;gap:8px;color:var(--muted);font-size:15px;margin:0}.line.off,nav .off{color:var(--warn)}.line button{min-height:44px;margin:-9px 0;padding:0 8px;border:0;background:none;color:var(--go);font:600 15px system-ui;cursor:pointer}.line button:first-of-type{margin-left:auto}
:is(.chat,[data-empty]) .talk{position:sticky;bottom:0;background:var(--bg);margin-inline:-20px;padding:10px 20px max(14px,env(safe-area-inset-bottom))}
.said{background:var(--soft);border-left:5px solid var(--go);border-radius:var(--r-xs) var(--r-m) var(--r-m) var(--r-xs);padding:14px 18px;margin:4px 0 18px}.said p{display:flex;align-items:center;gap:8px;color:var(--go);font-weight:600;font-size:15px;margin:0 0 6px}.said strong{display:block;font-size:21px;line-height:1.35;font-weight:650}.said .long{font-size:17px;font-weight:500;line-height:1.5}.said div{margin-top:8px}
.steps{display:flex;list-style:none;margin:0 0 22px;padding:0;font-size:15px;color:var(--muted)}.steps li{flex:1;display:flex;flex-direction:column;align-items:center;gap:4px;position:relative}.steps .i{width:28px;height:28px;background:var(--bg);position:relative;z-index:1}
.steps li+li::before{content:"";position:absolute;top:13px;right:50%;width:100%;height:2px;background:var(--line)}.steps .past,.steps .here{color:var(--go)}.steps .here{font-weight:700}.steps li.past+li::before{background:var(--go)}
/* The list in place of a native select (pick.js). */
.picker{position:relative;flex:0 1 280px;min-width:0;max-width:280px}.picker>button{display:flex;align-items:center;justify-content:space-between;gap:10px;width:100%;min-height:46px;font:600 16px system-ui;text-align:left;color:inherit;background:var(--soft);border:0;border-radius:var(--r-m);padding:8px 14px;cursor:pointer}.picker>button::after{content:"";flex:none;width:7px;height:7px;margin-top:-4px;border:solid var(--muted);border-width:0 2px 2px 0;transform:rotate(45deg)}
.picker [role=listbox]{position:fixed;inset:auto;margin:0;color:inherit;z-index:4;width:max-content;max-width:calc(100vw - 40px);overflow-y:auto;overscroll-behavior:contain;padding:4px;background:var(--bg);border:1px solid var(--line);border-radius:var(--r-m);box-shadow:0 6px 24px rgb(0 0 0/.25)}
.picker [role=option]{display:flex;align-items:center;min-height:44px;padding:6px 12px;border-radius:var(--r-s);font-size:16px;cursor:pointer}.picker [role=option][aria-selected=true]{color:var(--go);font-weight:600}.picker [role=option].at{background:var(--soft)}@media(hover:hover){.picker [role=option]:hover{background:var(--soft)}}
/* The key of a button, over it in small quiet letters (keys.js): it takes no room, and it is away while someone writes or a list is open. */
[data-hint]{position:relative}[data-hint]::after{content:attr(data-hint);content:attr(data-hint)/"";position:absolute;right:12px;top:50%;translate:0 -50%;font:500 12px/1 ui-monospace,Menlo,monospace;color:var(--muted);pointer-events:none}
.opt.pick[data-hint]::after{color:inherit;opacity:.75}nav a.find[data-hint]::after,nav a.back[data-hint]::after{right:auto;left:calc(100% + 6px)}.tabbar a[data-hint]::after{right:auto;left:50%;top:calc(50% + 11px);translate:-50% 0;font-size:11px}
.clip[data-hint]::after,.mic[data-hint]::after{right:5px;top:auto;bottom:6px;translate:none;font-size:11px;color:inherit}.own[data-hint]::after{right:var(--key-at,12px)}
.live .mic[data-hint]::after,.own[data-hint]:has(textarea:not(:placeholder-shown))::after,body:has(:is(textarea,select,input:not([type=radio],[type=checkbox])):focus,dialog[open],[role=combobox][aria-expanded=true]) [data-hint]::after{content:none}
/* The list of keys (keys.js). */
.keys dl{display:grid;grid-template-columns:auto 1fr;align-items:center;gap:8px 20px;margin:8px 0 0}.keys dt{display:flex;gap:4px}.keys dd{margin:0}.keys kbd{min-width:28px;text-align:center;font:600 14px/1.6 ui-monospace,Menlo,monospace;background:var(--soft);border-radius:var(--r-xs);padding:1px 7px}
/* Focus that stays whole and can be seen: inside where a box cuts its edges, and in a colour that shows on green and black. */
.card:focus-visible,.learn a:focus-visible,.machines li>a:focus-visible,.older summary:focus-visible,.shots a:focus-visible,.panel .look:focus-visible,.circles a:focus-visible{outline-offset:-3px}
/* A focused row is scrolled clear of the heading that sticks to the top and the bar at the bottom. */
html:has(.calm){scroll-padding:48px 0 8px}@media (max-width:699px){html:has(.calm){scroll-padding-bottom:64px}}
.sheet button:focus-visible{border-radius:var(--r-s)}.work a:focus-visible{outline-color:var(--on-live)}.msg.you a:focus-visible{outline-color:var(--on-do)}dialog:not(.sheet,.find) :focus-visible{outline-color:#fff;outline-offset:-3px}
/* The switch between columns and list, on one row with the project filter. */
.vbar{display:flex;align-items:center;justify-content:space-between;gap:10px;min-height:44px}.vbar .only{margin-left:auto}
.vsw{display:flex;flex:none;border-radius:var(--r-l);background:var(--soft)}.vsw a{display:grid;place-items:center;width:52px;height:44px;border-radius:var(--r-l);color:var(--muted)}.vsw a[aria-current]{background:var(--line);color:var(--go)}.vsw .i{width:20px;height:20px;stroke-width:3}
/* Columns: one at a time under tabs on a narrow screen, four side by side from 1000px. Swipe between them; the page never goes sideways. */
.cols{flex:1;display:flex;flex-direction:column;padding-bottom:0}
.tabs{position:sticky;top:env(safe-area-inset-top);z-index:2;display:grid;grid-template-columns:repeat(4,1fr);align-items:stretch;gap:6px;min-height:0;margin:6px 0;padding:8px 0;background:var(--bg)}
.tabs a{display:grid;grid-template-columns:auto auto;justify-content:center;align-content:start;gap:0 6px;min-width:0;min-height:58px;padding-top:9px;border-radius:var(--r-m);font-size:14px;text-align:center;white-space:nowrap}.tabs .i{width:20px;height:20px}.tabs b{font-size:17px;line-height:20px;color:var(--ink)}.tabs span{grid-column:1/-1}.tabs a.on{background:var(--soft);color:var(--go);font-weight:600}
.lanes{flex:1;display:flex;align-items:flex-start;gap:14px;overflow-x:auto;scroll-snap-type:x mandatory;overscroll-behavior-x:contain;margin:0 -20px;padding:0 20px 20px;scroll-padding:20px;scrollbar-width:none}
.cols .lane{flex:0 0 100%;min-width:0;margin:0;scroll-snap-align:start;display:grid;grid-template-columns:minmax(0,1fr);align-content:start;gap:10px}.cols .set{display:grid;grid-template-columns:minmax(0,1fr);gap:10px}
.cols .lane h2{display:none;align-items:center;gap:10px;margin:8px 0 2px}.cols .lane h2 .i{width:20px;height:20px}.cols :is(.ask,.working) h2{color:var(--go)}
.cols .lane h3{display:flex;gap:8px;margin:10px 0 0;font-size:15px;font-weight:600}.cols h3 b,.cols .parked summary b{color:var(--muted);font-weight:400}.cols .lane h2+.set>h3{margin-top:0}
.cols .lane .card{position:relative;display:grid;grid-template-columns:minmax(0,1fr);align-content:start;align-items:start;gap:8px;margin:0;padding:14px 16px;border-radius:var(--r-m);background:var(--soft);font-size:16px}
.cols .lane .card strong{font-weight:600;line-height:1.35;white-space:normal;display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:3;overflow:hidden}
.cols .lane .card.review{background:none;border:2px solid var(--go)}.cols .card .ans{font-weight:500}.cols .card .ans>span{-webkit-line-clamp:1}.cols .card small:not(.gf) .i{width:15px;height:15px;margin-right:6px;vertical-align:-3px}
.cols .lane a.card:active,.cols .lane .card.peeked{background:var(--line)}@media(hover:hover){.cols .lane a.card:hover{background:var(--line)}}
.cols .card.review:focus-visible{outline-offset:-7px}
.cols .yes{margin:0}.cols .yes-box{flex-wrap:wrap}.cols .word{flex:1 1 100px}.cols .yes-go{margin-left:auto}.cols .older:not(.parked)[open],.cols .parked[open]{display:grid;grid-template-columns:minmax(0,1fr);gap:10px}.cols .older:not(.parked) summary{padding-left:2px}
.cols .parked{border-top:1px solid var(--line)}.cols .parked summary{justify-content:space-between;min-height:50px;padding:0;font-size:15px;font-weight:600;color:var(--ink)}.cols .parked summary b{margin-left:8px}.cols .parked summary::after,.cols .parked[open]>summary::after{content:"+";width:auto;height:auto;margin:0;border:0;transform:none;font-size:22px;font-weight:300;color:var(--muted)}.cols .parked[open]>summary::after{content:"−"}
.cols .learn{margin-top:8px}
.lh{display:flex;justify-content:flex-end;margin:-8px 0}@media (min-width:1000px){.lh{align-items:center;justify-content:space-between;gap:8px;margin:8px 0 2px}.cols .lh h2{margin:0}.lh .ups{margin:-11px 0}}
/* The sessions stay at the bottom of the screen, folded. They keep their own room on the page, so they cover nothing, and open upwards. */
main:has(details.machines){padding-bottom:0}details.machines{position:sticky;bottom:var(--tb,0px);z-index:3;margin:0 -20px;padding:0 20px;background:var(--bg)}
details.machines .list{max-height:60dvh;overflow-y:auto;overscroll-behavior:contain;margin:0 -20px;padding:0 20px 14px}details.machines[open]{box-shadow:0 -6px 24px rgb(0 0 0/.14)}details.machines .n{margin-left:auto;margin-right:10px;font-size:15px}
@media (min-width:700px){details.machines{padding-bottom:env(safe-area-inset-bottom)}}
/* A focused or linked card is scrolled clear of the tabs at the top and the sessions at the bottom. */
html:has(.cols){scroll-padding:84px 0 60px}@media (max-width:699px){html:has(.cols){scroll-padding-bottom:115px}}
@media (max-width:374px){.tabs{grid-template-columns:1.2fr 1fr 1fr 1fr;gap:2px}}
/* Four columns reach out past the page's column on both sides, up to 1280px. The tabs and Find stay where they are on every page. */
@media (min-width:1000px){.cols{--out:calc((min(1280px,100vw - 60px) - 640px)/2);margin-inline:calc(-1*var(--out))}.cols .lane{flex:1 1 0}.cols .lane h2{display:flex}.lanes{padding-top:6px}.tabs{display:none}html:has(.cols){scroll-padding-top:8px}}
/* Beside the panel the columns get narrower, and then move sideways in their own box. */
@media (min-width:1200px){html.peeking .cols{margin-right:0;width:calc(100vw - max(20px,50vw - 860px) - 555px - (50vw - 320px - var(--out)))}.peeking .cols .lane{flex:1 0 180px}}
/* A small phone: the words in the empty box stay on one line beside the buttons. */
@media (max-width:374px){.own{gap:4px}.own textarea{padding-left:10px;padding-right:10px}.own:not(.live) .mic{min-width:44px;padding:0 10px}.own .send{padding:0 10px}.own .clip{margin:0 -6px}.with .own textarea{padding-left:6px;padding-right:4px}.with .own .send{padding:0 6px}.own .first{margin:0 -4px}.own:has(textarea:not(:placeholder-shown)) .clip{display:none}}
/* Pictures and files (files.js): the button, the row above the box, and how a message shows them. */
.clip{flex:none;display:inline-flex;align-items:center;justify-content:center;width:44px;min-height:52px;padding:0;border:0;border-radius:var(--r-m);background:none;color:var(--muted);cursor:pointer}
.tray{display:flex;gap:12px;overflow-x:auto;padding:8px 8px 8px 0;scrollbar-width:none}.att,.plus{position:relative;flex:none;width:64px;height:64px;border-radius:var(--r-s);background:var(--soft)}
.att>:is(img,video){display:block;width:100%;height:100%;object-fit:cover;border-radius:var(--r-s)}.att>span{display:grid;justify-items:center;align-content:center;gap:3px;height:100%;padding:4px}.att>span b{max-width:100%;overflow:hidden;white-space:nowrap;text-overflow:ellipsis;font:600 11px/1.2 system-ui}
.att.wait{animation:live 1s ease-in-out infinite alternate}.play{position:absolute;left:50%;top:50%;margin:-8px 0 0 -5px;border:solid transparent;border-width:8px 0 8px 13px;border-left-color:#fff;filter:drop-shadow(0 0 3px #000)}
.shut{position:absolute;top:-8px;right:-8px;width:44px;height:44px;display:grid;place-items:center;padding:0;border:0;background:none;color:#fff;font:400 20px/1 system-ui;cursor:pointer;isolation:isolate}.shut::before{content:"";position:absolute;inset:6px;z-index:-1;border-radius:50%;background:rgb(0 0 0/.62)}
.plus{border:1.5px dashed var(--muted);background:none;cursor:pointer}.plus::before,.plus::after{content:"";position:absolute;left:50%;top:50%;width:18px;height:2px;margin:-1px 0 0 -9px;background:var(--muted)}.plus::after{transform:rotate(90deg)}
.drop{position:fixed;inset:0;z-index:20;display:grid;place-items:center;pointer-events:none;background:color-mix(in srgb,var(--bg) 82%,transparent)}.drop::before{content:"";position:absolute;inset:12px;border:2px dashed var(--go);border-radius:var(--r-l)}.drop b{position:relative;padding:8px 18px;border-radius:var(--r-l);background:var(--bg);color:var(--go);font-size:20px}
.files{display:flex;flex-direction:column;align-items:flex-start;gap:4px;margin:2px 0 8px}.files .view{display:block;max-width:100%}.files :is(img,video){display:block;max-width:100%;height:auto;object-fit:cover;border-radius:var(--r-m);background:var(--soft)}
.files.many{display:grid;grid-template-columns:repeat(2,minmax(0,108px))}.files.many :is(img,video){width:100%;aspect-ratio:1}.files.many>.doc{grid-column:1/-1}.files .view::after{pointer-events:none}
.msg>.files{margin:-5px -10px 8px}.msg>.files.alone{margin-bottom:-5px}.msg>.ref+.files,.msg>.q+.files{margin-top:2px}
.files a.doc{display:flex;align-items:center;gap:8px;min-height:44px;max-width:100%;padding:0 10px;color:inherit}.doc span{min-width:0;overflow:hidden;white-space:nowrap;text-overflow:ellipsis;text-decoration:underline}.doc.gone{padding:4px 10px;font-size:15px;opacity:.8}.said .files{margin:8px 0 0}.said .files a.doc{padding:0}.said div.files{margin-top:10px}
@media (min-width:700px){form.answer{margin-top:8px}}
@media (prefers-reduced-motion:reduce){@view-transition{navigation:none}.opt:active{transform:none}.live .mic::before,.att.wait{animation:none}.toast{animation:leave 0s 9s forwards}.toast.away{animation:leave 0s forwards}}
`;
const page = (title, body, { count = 0, empty = false, wide = false, chat = false, tab = null } = {}) => `<!doctype html><html lang="en" data-look="20"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover"><meta name="robots" content="noindex"><meta name="theme-color" content="#fbfcfb" media="(prefers-color-scheme:light)"><meta name="theme-color" content="#131514" media="(prefers-color-scheme:dark)"><meta name="apple-mobile-web-app-title" content="Tasks"><link rel="manifest" href="/manifest.webmanifest" crossorigin="use-credentials"><link rel="apple-touch-icon" href="/icon-180.png"><link rel="icon" href="/icon-192.png">${chat || empty ? '<link rel="modulepreload" href="/voice.js"><link rel="modulepreload" href="/outbox.js"><link rel="modulepreload" href="/reply.js"><link rel="modulepreload" href="/files.js"><link rel="modulepreload" href="/keys.js"><link rel="modulepreload" href="/pick.js"><link rel="modulepreload" href="/bell.js"><link rel="modulepreload" href="/toast.js"><link rel="modulepreload" href="/copy.js"><link rel="modulepreload" href="/find.js"><script src="/app.js" type="module" blocking="render"></script>' : ""}<title>${esc(title)}</title><style>${CSS}</style></head><body${chat ? "" : ` data-count="${count}"`}${wide ? ' class="wide"' : chat ? ' class="chat"' : ""}${empty ? ' data-empty="1"' : ""}>${tab ? tabBar(tab) : ""}<main>${body}</main>${chat || empty ? "" : '<script src="/app.js" type="module"></script>'}</body></html>`;

function ago(ms) {
  const m = Math.max(0, Math.round((Date.now() - ms) / 60000));
  if (m < 1) return "just now";
  if (m < 60) return `${m} min ago`;
  return m < 1440 ? `${Math.round(m / 60)} h ago` : `${Math.round(m / 1440)} d ago`;
}
const TAG = /\s*\((?:recommended|suggested)\)\s*$/i; // older asks marked the pick in the option's own text
const plain = (o) => String(o ?? "").replace(TAG, "");
const pickOf = (i) => (Number.isInteger(i.pick) ? i.pick : i.options.findIndex((o) => TAG.test(o)));
const said = (a) => [plain(a.choice), a.note].filter(Boolean).join(". ") || fileWord(a.files?.[0]);

// Files in a message or an answer. drawFiles() in files.js draws the same, so nothing moves when one takes the place of the other.
const seen = (f) => /^(image|video)\//.test(f.type);
const kindOf = (f) => (/^image\//.test(f.type) ? "Picture" : /^video\//.test(f.type) ? "Video" : "");
const fileWord = (f) => (f ? kindOf(f) || f.name : "");
function fileHtml(f) {
  if (f.gone) return `<span class="doc gone">${kindOf(f) || "File"} removed after 30 days</span>`;
  const href = "/chat/files/" + esc(f.id), name = esc(f.name);
  if (!seen(f)) return `<a class="doc" href="${href}" download="${name}">${icon("file")}<span>${name}</span></a>`;
  const w = f.w || 220, h = f.h || 165, k = Math.min(1, 220 / w, 260 / h), size = ` width="${Math.max(44, Math.round(w * k))}" height="${Math.max(44, Math.round(h * k))}"`;
  return `<a class="view" href="${href}">${kindOf(f) === "Video" ? `<video src="${href}#t=0.1" preload="metadata" muted playsinline aria-label="${name}"${size}></video>` : `<img src="${href}" loading="lazy" alt="${name}"${size}>`}</a>`;
}
const filesHtml = (files = [], alone = false) => (files.length ? `<div class="files${files.filter((f) => !f.gone && seen(f)).length > 1 ? " many" : ""}${alone ? " alone" : ""}">${files.map(fileHtml).join("")}</div>` : "");

// Every page offers the next setup step (install, then notifications) until it is done. Question pages say why in a line of their own.
// "machines" adds the line with what is left on the Claude accounts, on every page that does not show it already.
// The tabs are on all of them. page() draws them, outside of the page itself, so nothing on a page can move them. Home, Tasks and Chat
// have no "left"; a task, a question from the list and the pages behind the usage and the checks have Back there.
const TABS = [["home", "/", "Home"], ["list", "/all", "Tasks"], ["chat", "/chat", "Chat"]];
const needsMark = (n) => `<b id="needs"${n ? "" : " hidden"}>${n}<span class="sr"> need you</span></b>`;
const tabBar = ({ here, needs, inside = false }) => `<nav class="tabbar" aria-label="Pages">${TABS.map(([k, href, name]) => `<a href="${href}"${href === here ? ` aria-current="${inside ? "true" : "page"}"` : ""}>${icon(k)}<span data-name="${name}">${name}</span>${k === "list" ? needsMark(needs) : ""}</a>`).join("")}</nav>`;
const needsCount = (items) => items.filter((i) => needsYes(i) || (i.state === "review" && !i.back)).length;
const nav = (left, vapid, setup = false, machines = [], first = "") => {
  const buttons = `<button id="install" type="button" hidden>Install app</button><button id="bell" type="button" hidden data-key="${esc(vapid)}">${setup ? "Notify me" : "Turn on"}</button>`;
  const find = left ? "" : `<a class="find" href="/find" aria-label="Find a task">${icon("find")}<span>Find</span></a>`; // Home, Tasks and Chat
  return `<nav${left ? "" : ' class="tabbed"'}>${first}${left}<span class="right">${setup ? buttons : ""}${find}</span>${left ? "" : usageLine(machines, true)}</nav>${setup ? "" : `<div class="offer"><span>Get a popup when something needs you.</span>${buttons}</div>`}<p class="say" id="bell-help" role="status" hidden></p>`;
};
const undone = (i) => `<div class="toast" role="status"><span>${esc(i.due?.back ? `Back ${i.due.back}` : i.was.reply.mine ? "Marked as replied" : "Got a reply")}</span><form method="post" action="/t/${i.id}/reply"><button name="do" value="undo">Undo</button></form></div>`;
const toast = (i) => (i?.was && i.was.v === i.version ? undone(i) : i?.back ? `<div class="toast" role="status"><span>Back ${esc(i.back)}</span><form method="post" action="/t/${i.id}/later"><button name="in" value="now">Undo</button></form></div>` : i?.posting ? `<div class="toast" role="status"><span>Posting</span></div>` : i?.state === "answered" ? `<div class="toast" role="status"><span>Sent: ${esc(said(i.answer).slice(0, 80))}</span><form method="post" action="/t/${i.id}/undo"><button>Undo</button></form></div>` : "");
const ICONS = {
  find: '<circle cx="11" cy="11" r="6.5"/><path d="m16 16 4.5 4.5"/>',
  first: '<path d="M12 19V7M6.5 12.5 12 7l5.5 5.5M5 4h14"/>',
  up: '<path d="M12 19V6M6 11.5 12 5.5l6 6"/>',
  mic: '<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5.5 11.5a6.5 6.5 0 0 0 13 0M12 18v3"/>',
  back: '<path d="M15 5l-7 7 7 7"/>',
  home: '<path d="M4 11 12 4l8 7v9h-5v-6H9v6H4z"/>',
  columns: '<path d="M6 5v14M12 5v8M18 5v11"/>',
  lines: '<path d="M5 7h14M5 12h14M5 17h14"/>',
  list: '<path d="M9 6h11M9 12h11M9 18h11M4 6h.1M4 12h.1M4 18h.1"/>',
  run: '<circle cx="12" cy="12" r="9"/><path d="M10.2 8.6v6.8l5.4-3.4z" fill="currentColor"/>',
  chat: '<path d="M4 5h16v11H10l-4.5 4V16H4z"/>',
  ask: '<circle cx="12" cy="12" r="9"/><path d="M9.6 9.4a2.5 2.5 0 1 1 3.5 2.4c-.8.3-1.1.8-1.1 1.6"/><path d="M12 16.6v.1"/>',
  sent: '<path d="M20 4 10.5 13.5M20 4l-6 16-3.5-6.5L4 10z"/>',
  working: '<circle cx="12" cy="12" r="9"/><path d="M12 3a9 9 0 0 1 0 18z" fill="currentColor"/>',
  next: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3.2 2"/>',
  done: '<circle cx="12" cy="12" r="9" fill="currentColor"/><path d="m8 12.3 2.8 2.7L16 9.6" stroke="var(--bg)"/>',
  warn: '<path d="M12 4 2.8 20h18.4z"/><path d="M12 10v4.5M12 17.3v.1"/>',
  tick: '<path d="m5 12.5 4.5 4.5L19 7.5"/>',
  todo: '<circle cx="12" cy="12" r="9"/>',
  ok: '<circle cx="12" cy="12" r="9"/><path d="m8 12.5 2.8 2.8L16 9.5"/>',
  owe: '<path d="M18 6 7 17M7 8v9h9"/>',
  await: '<path d="M6 18 17 7M8 7h9v9"/>',
  eye: '<path d="M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12Z"/><circle cx="12" cy="12" r="2.8"/>',
  pen: '<path d="m5 19 1-4L16.5 4.5l3 3L9 18Z"/>',
  cross: '<path d="m7 7 10 10M17 7 7 17"/>',
  note: '<circle cx="12" cy="12" r="9"/><path d="M12 8v5M12 16.5v.1"/>',
  clip: '<path d="m20 11.5-7.8 7.8a5 5 0 0 1-7-7l8.3-8.4a3.3 3.3 0 0 1 4.7 4.7l-8.3 8.3a1.7 1.7 0 0 1-2.4-2.4l7.6-7.6"/>',
  file: '<path d="M6 3h8l4 4v14H6zM14 3v4h4M9 12h6M9 16h6"/>',
  bulb: '<path d="M9 18h6M10 21h4M8.5 15a6 6 0 1 1 7 0v3h-7Z"/>',
  chart: '<path d="M5 20v-8M12 20V4M19 20v-5"/>',
};
// One way back on every page: same place, same word, same look. app.js points it at the list the person came from.
const back = (href) => `<a href="${href}" class="back">${icon("back")}Back</a>`;
const icon = (name) => `<svg class="i" viewBox="0 0 24 24" aria-hidden="true">${ICONS[name]}</svg>`;
// Where a review comes from, filled marks.
const SOURCES = {
  github: "M12 2a10 10 0 0 0-3.2 19.5c.5.1.7-.2.7-.5v-1.7c-2.8.6-3.4-1.3-3.4-1.3-.4-1.2-1.1-1.5-1.1-1.5-.9-.6.1-.6.1-.6 1 .1 1.5 1 1.5 1 .9 1.5 2.4 1.1 2.9.8.1-.6.4-1.1.6-1.3-2.2-.3-4.6-1.1-4.6-5 0-1.1.4-2 1-2.7-.1-.3-.4-1.3.1-2.7 0 0 .8-.3 2.8 1a9.6 9.6 0 0 1 5 0c1.9-1.3 2.8-1 2.8-1 .5 1.4.2 2.4.1 2.7.6.7 1 1.6 1 2.7 0 3.9-2.4 4.7-4.6 5 .4.3.7.9.7 1.9V21c0 .3.2.6.7.5A10 10 0 0 0 12 2Z",
  linear: "M2.1 13.6 10.4 21.9A10 10 0 0 1 2.1 13.6ZM2 10.9 13.1 22a10 10 0 0 0 2.6-.7L2.7 8.3A10 10 0 0 0 2 10.9ZM3.6 6.6 17.4 20.4a10 10 0 0 0 1.7-1.4L5 4.9a10 10 0 0 0-1.4 1.7ZM6.3 3.8 20.2 17.7A10 10 0 0 0 6.3 3.8Z",
  ticket: "M3 6h18v4a2 2 0 0 0 0 4v4H3v-4a2 2 0 0 0 0-4Z",
  jira: "M21.5 11.3 12.7 2.5 12 1.8 5.3 8.5l-2.8 2.8a1 1 0 0 0 0 1.4l6.1 6.1L12 22.2l6.7-6.7 2.8-2.8a1 1 0 0 0 0-1.4ZM12 15.1 8.9 12 12 8.9l3.1 3.1Z",
};
const source = (name) => `<svg class="mk" viewBox="0 0 24 24" aria-hidden="true"><path d="${SOURCES[name]}"/></svg>`;
const host = (url) => { try { return new URL(url).hostname; } catch { return ""; } };
const trackerOf = (url) => (host(url).endsWith(".atlassian.net") ? "jira" : host(url) === "linear.app" ? "linear" : "ticket");
// Where an item stands, as an icon and one word.
const STATUS = { review: ["ask", "Needs you"], answered: ["sent", "Sent"], building: ["working", "Working"], queued: ["next", "Up next"], done: ["done", "Done"] };
// A typed yes nobody came for takes the place of the look of running work.
const untaken = (i) => `<p class="untaken">${esc(i.nobody.words)}${!i.nobody.chat ? " Tell the session yourself." : ""}</p>`;
const state = (i) => (i.nobody ? untaken(i) : `<p>${status(i)}</p>`);
const status = (i) => `<span class="status ${i.state}">${icon(STATUS[i.state][0])}${i.state === "queued" && i.wait ? (i.wait === "hold" ? "On hold" : `Waits for ${esc(i.wait)}`) : STATUS[i.state][1]}</span>`;

// Open tasks with somebody still to reply, the longest first. "due" is what the board works out about that reply.
export const replying = (items) => items.filter((i) => i.due && !needsYes(i) && i.state !== "done" && i.state !== "review").sort((a, b) => a.reply.since - b.reply.since);
const whom = (i) => (i.reply.mine ? `${i.reply.who} waits for you` : `You wait for ${i.reply.who}`);
const namesOf = (list) => [...new Set(list.map((i) => i.reply.who))];
const waiters = (names) => (names.length === 1 ? `${names[0]} waits for you` : `${names.length} people wait for you`);
// The words of the day's one popup, from the overdue ones, the longest first.
export function nudgeWords(list) {
  const mine = namesOf(list.filter((i) => i.reply.mine)), others = list.filter((i) => !i.reply.mine), top = others[0], longest = top && `${top.reply.who}, ${top.due.age}`;
  if (!mine.length) return { title: others.length === 1 ? `${top.reply.who} has not replied` : `You wait for ${others.length} replies`, body: `The longest is ${longest}.` };
  const said = mine.length > 3 ? `${mine.slice(0, 3).join(", ")} and ${mine.length - 3} more` : mine.length > 1 ? `${mine.slice(0, -1).join(", ")} and ${mine.at(-1)}` : mine[0];
  return { title: waiters(mine), body: `${said}.${top ? ` You wait for ${others.length} more, ${others.length > 1 ? "the longest is " : ""}${longest}.` : ""}` };
}
const replyLine = (i) => `<p><span class="status wait">${icon(i.reply.mine ? "owe" : "await")}${esc(whom(i))}, ${i.due.age}</span></p>`;
const replyForm = (i) => `<p class="muted">Since ${i.due.date}${i.due.off ? `. Off until ${i.due.off}` : ""}${i.due.back ? `. Back ${esc(i.due.back)}` : ""}</p><form class="replied" method="post" action="/t/${i.id}/reply"><button class="opt pick" name="do" value="got">${i.reply.mine ? "I replied" : "Got a reply"}</button><button class="opt" name="do" value="later">Remind me later</button></form>`;

// Tests, size, risk and undo, for a change to code or a live page. A plain question has none of them and no box.
function factsBox(facts = {}) {
  if (!Object.keys(facts).length) return "";
  const [, passed, all] = /^(\d+) of (\d+) pass$/.exec(facts.tests ?? "") ?? [];
  const tests = !all ? "" : passed === all ? "good" : "risk";
  const row = (name, text, look) => `<dt>${name}</dt><dd${text ? look && ` class="${look}"` : ' class="none"'}>${esc(text || "Not checked")}</dd>`;
  return `<dl class="facts">${row("Tests", facts.tests, tests)}${row("Size", facts.size, "")}${row("Risk", facts.risk, /^(nothing|none|low)\b/i.test(facts.risk) ? "" : "risk")}${row("Undo", facts.undo, "")}</dl>`;
}

const KIND = { now: "Now", proposed: "Proposed" };
const shot = (i, s) => `<a class="shot view ${s.kind}" href="/t/${i.id}/see/${s.file}" data-kind="${s.kind}" data-label="${KIND[s.kind]}"><b>${KIND[s.kind]}</b>${media(i.id, s.file, KIND[s.kind])}</a>`;
// The first "now" goes with the first "proposed", the second with the second, and so on.
function pairsOf(i) {
  const have = (i.shots ?? []).filter((s) => i.files.includes(s.file));
  const now = have.filter((s) => s.kind === "now"), proposed = have.filter((s) => s.kind === "proposed");
  return Array.from({ length: Math.max(now.length, proposed.length) }, (_, n) => [now[n], proposed[n]].filter(Boolean));
}
// One picture at full width, still labelled. Tapping it flips to the other one.
export function picturePage(i, file) {
  const pair = pairsOf(i).find((p) => p.some((s) => s.file === file)) ?? [];
  const me = pair.find((s) => s.file === file), other = pair.find((s) => s.file !== file);
  if (VIDEO.test(file)) return page(i.title || i.id, `<nav><a href="/t/${i.id}">Back to the question</a><a href="/f/${i.id}/${file}" download>Save</a></nav><div class="shot see ${me?.kind ?? ""}">${me ? `<b>${KIND[me.kind]}</b>` : ""}<video src="/f/${i.id}/${file}" controls playsinline></video></div>`);
  const img = media(i.id, file, me ? KIND[me.kind] : "");
  const flip = other ? `<a href="/t/${i.id}/see/${other.file}">Show ${KIND[other.kind].toLowerCase()}</a>` : "";
  return page(i.title || i.id, `<nav><a href="/t/${i.id}">Back to the question</a>${flip}<a href="/f/${i.id}/${file}" download>Save</a></nav><a class="shot see ${me?.kind ?? ""}" href="${other ? `/t/${i.id}/see/${other.file}` : `/t/${i.id}`}">${me ? `<b>${KIND[me.kind]}</b>` : ""}${img}</a>`);
}

export const loginPage = (next, bad) => page("Sign in", `<h1>Sign in to Tasks</h1><p class="sum">Open your sign-in link on this device once, or paste the key.</p>${bad ? '<p class="error">That key is wrong.</p>' : ""}
<form method="post" action="/login"><input type="hidden" name="next" value="${esc(next ?? "/")}"><label>Key<input type="password" name="key" autocomplete="current-password" required></label><p></p><button class="send">Sign in</button></form>`);

// Each project keeps one colour, picked from its name, and a badge with its first letters.
const hue = (name) => [...name].reduce((h, c) => (h * 31 + c.charCodeAt(0)) % 360, 7);
const initials = (name) => name.split(/\s+/).slice(0, 2).map((w) => w[0]).join("").toUpperCase();
const project = (name, more = "") => (name ? `<span class="proj" style="--h:${hue(name)}"><i aria-hidden="true">${esc(initials(name))}</i>${esc(name)}${more}</span>` : "");

export { needsYes };
const oldest = (items) => items.filter(needsYes).sort((a, b) => a.updated - b.updated);
// A small box takes the typed yes right where the words are. "form" is the id of a form elsewhere on the page: the box in Chat is one itself.
const yesBox = (i, form = "", more = {}) => `<${form ? "div" : 'form method="post" action="/yes"'} class="yes-box">${Object.entries({ id: i.id, words: i.yes, ...more }).map(([k, v]) => `<input type="hidden" name="${k}" value="${esc(v)}"${form}>`).join("")}<input class="word" name="word" required pattern="\\s*[Yy][Ee][Ss][.!]?\\s*" title="Type yes" placeholder="Type yes" aria-label="Type yes to: ${esc(i.yes)}" autocomplete="off" autocapitalize="none" spellcheck="false" enterkeyhint="send" maxlength="8"${form}><button class="yes-go"${form}>Send</button></${form ? "div" : "form"}>`;
const yesCard = (i, { title = true } = {}) => `<section class="yes" aria-label="Waiting for your typed yes">${title ? `<a class="two" href="/t/${i.id}">${esc(i.title || i.id)}</a>` : ""}<p class="words">${esc(i.yes)}</p>${yesBox(i)}</section>`;
// Above the box in Chat: the one that has waited longest. Always there, so that app.js can fill or empty it.
// See task opens it in the sheet (peek.js), which goes through "data-ids". A mail has no box here: nobody types yes to it without it in view.
export function yesBar(items) {
  const list = oldest(items).filter((i) => !reviewOf(i) && (!i.send || (i.state === "review" && !i.frozen))), i = list[0];
  if (!i) return `<div id="yes"></div>`;
  const word = !i.send ? "task" : i.send.kind === "mail" ? "mail" : "message", why = (i.send && i.why) || i.summary;
  const see = `<div class="ysee">${why ? `<span>${esc(why)}</span>` : ""}<a class="see" href="/t/${i.id}" aria-label="See ${word}: ${esc(i.title || i.id)}">See ${word}</a></div>`;
  return `<div id="yes" data-ids="${list.map((o) => o.id).join(" ")}"><div class="yes"><p class="words"><a href="/t/${i.id}">${esc(i.yes)}</a></p>${see}${i.send ? "" : yesBox(i, ' form="yes-form"')}</div>${list.length > 1 ? `<a class="yes-more" href="/all">${list.length - 1} more waiting for a typed yes</a>` : ""}</div>`;
}
const LISTED = 1000; // rows in one group
const SHOWN_ASKED = 5, SHOWN_DONE = 4, SHOWN_WAITING = 8, SHOWN_REPLIES = 6; // rows before the fold
// When a task was finished. One from before the board kept that time (finished) counts as today's only if it was also made today: its last
// change may be a later edit, and then nobody knows the day. "finishedBy" is its last change before such an edit.
const doneAt = (i) => i.finished ?? i.finishedBy ?? i.updated;
const doneToday = (i, midnight) => (i.finished ?? i.created) >= midnight;
const byDone = (a, b) => doneAt(b) - doneAt(a);
// A question that waits and whose body is a review. They have a group of their own, a page of their own and no typed-yes card elsewhere.
export const reviewOf = (i) => (i.state === "review" && !i.back && !i.send ? parseReview(i.body) : null);
const toReview = (items) => items.filter(reviewOf).sort((a, b) => a.created - b.created);
// Calendar days since the PR was opened ("since"), or how long ago the question was asked.
const opened = (i, r, midnight) => {
  const days = r.since ? Math.max(0, Math.round((midnight - Date.parse(r.since)) / 86400_000)) : NaN;
  return Number.isNaN(days) ? ago(i.created).replace(" ago", "") : days === 0 ? "today" : `${days} day${days > 1 ? "s" : ""}`;
};
const reviewRow = (i, midnight) => {
  const r = reviewOf(i);
  return `<a class="card" href="/t/${i.id}">${icon("eye")}<span class="sr">To review: </span><span class="t"><strong>${esc(i.title || i.id)}</strong><small>${source("github")}${r.ticket ? source(trackerOf(r.ticket.url)) : ""}${esc([r.ticket?.text ?? r.pr.text, r.by].filter(Boolean).join(" · "))}</small></span><time>${opened(i, r, midnight)}</time></a>`;
};
// Sent to be done first: on top of its group, the newest on top.
const goes = (i) => (i.state === "done" ? 0 : i.first ?? 0);
const onTop = (list) => list.toSorted((a, b) => goes(b) - goes(a));
// What each lane holds. Every open task is in exactly one. "work" is what running() says, so Working is the same here and on the home page.
// What the person asked for is in its own group of the list and in no other. The columns have no such group: there it leads the
// group it is in, the newest asked first.
function sort(all, running_, midnight, grouped = true) {
  const asked = grouped ? askedList(all) : [], theirs = new Set(asked.map((i) => i.id)), work = running_.filter((w) => !theirs.has(w.task?.id));
  const review = toReview(all), items = all.filter((i) => !theirs.has(i.id) && !review.some((r) => r.id === i.id));
  const open = items.filter((i) => !needsYes(i) || i.send).toSorted((a, b) => b.updated - a.updated), at = (state) => (i) => state.includes(i.state) && !work.some((w) => w.task?.id === i.id);
  const rank = new Map(grouped ? [] : askedList(all).map((i, n) => [i.id, n])), lead = (list) => list.toSorted((a, b) => (rank.get(a.id) ?? rank.size) - (rank.get(b.id) ?? rank.size));
  const done = items.filter((i) => i.state === "done").sort(byDone), replies = replying(open), due = replies.filter((i) => !i.due.back);
  return {
    asked,
    review,
    owes: onTop(due.filter((i) => i.reply.mine)),
    awaits: onTop(due.filter((i) => !i.reply.mine)),
    yes: onTop(oldest(items).filter((i) => !i.send)),
    ask: onTop(open.filter((i) => i.state === "review" && !i.back).sort((a, b) => a.created - b.created)),
    working: onTop(lead(work.map((w) => w.task ?? { id: "", href: w.href, state: "building", project: w.project, title: w.title }))),
    // The third entry folds a group and leaves it out of the count: nothing in it moves until someone else does, or the person says so.
    next: [["Started", open.filter((i) => !i.due && at(["answered", "building"])(i))], ["Next", open.filter((i) => !i.due && i.state === "queued" && !i.wait)], ["Waits for someone", open.filter((i) => !i.due && i.state === "queued" && i.wait && i.wait !== "hold"), true],
      ["On hold", open.filter((i) => !i.due && i.state === "queued" && i.wait === "hold"), true], ["Back later", open.filter((i) => i.state === "review" && i.back), true], ["Put off", replies.filter((i) => i.due.back), true]].map(([name, list, folded]) => [name, lead(list), folded]),
    done: [["Today", lead(done.filter((i) => doneToday(i, midnight)))], ["Earlier", lead(done.filter((i) => !doneToday(i, midnight)))]],
  };
}
// One row: a mark for where it stands (and a word for it, for a screen reader), the title, the project's two letters and how long ago.
const MARKS = { review: ["ask", "Needs you"], answered: ["sent", "Sent"], building: ["working", "Started"], queued: ["next", "Next"], done: ["done", "Done"] };
const card = (i, { word, why = "", reply = false, mark: own } = {}) => {
  const first = goes(i) > 0;
  const words = `<span class="t"><strong>${esc(i.title || i.id)}</strong>${i.nobody ? `<small class="untaken">${esc(i.nobody.words)}</small>` : first ? '<small class="gf">Goes first</small>' : why && `<small>${esc(why)}</small>`}</span>`;
  // The name stands where the project's letters are, and the days where the time is.
  if (reply) return `<a class="card${first ? " goes" : ""}" href="/t/${i.id}">${icon(first ? "first" : i.reply.mine ? "owe" : "await")}<span class="sr">${esc(whom(i))}: </span>${words}<span class="tag who" aria-hidden="true">${esc(i.reply.who)}</span><time>${i.due.age}</time></a>`;
  if (i.nobody) own = ASKED.answered[0], word = ASKED.answered[1];
  const state = i.nobody ? "answered" : i.back ? "queued" : i.state, [mark, name] = MARKS[state] ?? MARKS.queued;
  return `<a class="card ${state}${first ? " goes" : ""}" href="${esc(i.href ?? `/t/${i.id}`)}">${icon(first ? "first" : own ?? mark)}<span class="sr">${word ?? name}: </span>${words}<span class="tag">${i.project ? `<span aria-hidden="true">${esc(initials(i.project))}</span><span class="sr">${esc(i.project)}</span>` : ""}</span>${time(state === "done" ? doneAt(i) : i.updated) || "<time></time>"}</a>`;
};
const why = (i) => (i.due?.back ? `Back ${i.due.back}` : i.back ? `Back ${i.back}` : i.wait === "hold" ? "On hold" : i.wait ? `Waits for ${i.wait}` : "");
const heading = (name, n, extra = "") => `<div class="gh"><h2>${name}<b>${n}</b></h2>${extra}</div>`;
const fold = (words, inner) => `<details class="older"><summary>${words}</summary>${inner}</details>`;
// The mark and the word for a screen reader of a row that was asked for.
const ASKED = { answered: ["todo", "Not picked up"], building: ["run", "Started"], queued: ["next", "Next"], done: ["ok", "Done"] };
// The two ways to see the same groups, and the project filter beside the switch.
const viewBar = (view, only, filter) => `<div class="vbar"><div class="vsw" role="group" aria-label="View">${[["columns", "Columns", "columns"], ["list", "List", "lines"]].map(([v, name, mark]) => `<a href="/all?${esc(new URLSearchParams({ view: v, ...(only && { project: only }) }))}" aria-label="${name}"${v === view ? ' aria-current="true"' : ""}>${icon(mark)}</a>`).join("")}</div>${filter}</div>`;
// A card in a column: the project, the title, and what else there is to know about it.
const tile = (i, { word, why = "", reply = false, review = null } = {}) => {
  const state = review ? "review" : i.nobody ? "answered" : i.back ? "queued" : i.state, first = goes(i) > 0;
  const more = review ? `<small>${source("github")}${review.ticket ? source(trackerOf(review.ticket.url)) : ""}${esc([review.ticket?.text ?? review.pr.text, review.by, review.age].filter(Boolean).join(" · "))}</small>`
    : reply ? `<small>${icon(i.reply.mine ? "owe" : "await")}${esc(whom(i))}, ${i.due.age}${why && `. ${esc(why)}`}</small>` : why && `<small>${esc(why)}</small>`;
  if (i.nobody) [word, why] = [ASKED.answered[1], ""];
  return `<a class="card ${state}${review ? " pr" : ""}${first ? " goes" : ""}" href="${esc(i.href ?? `/t/${i.id}`)}"><span class="sr">${word ?? (MARKS[state] ?? MARKS.queued)[1]}: </span>${project(i.project)}<strong>${esc(i.title || i.id)}</strong>${first ? '<small class="gf">Goes first</small>' : ""}${i.answer && state !== "review" ? `<span class="ans">${icon("tick")}<span>${esc(said(i.answer))}</span></span>` : ""}${i.nobody ? `<small class="untaken">${esc(i.nobody.words)}</small>` : more}</a>`;
};
// Side by side: one column at a time under tabs on a narrow screen, all four on a wide one. The groups are the list's own (sort).
function columns(l, midnight, off, last, reason, button) {
  const none = (text) => `<p class="none">${text}</p>`;
  const some = (list, cap, more = () => ({})) => {
    const draw = (part) => part.map((i) => tile(i, more(i))).join("");
    return draw(list.slice(0, cap)) + (list.length > cap ? fold(`${list.length - cap} more`, draw(list.slice(cap, LISTED))) : "");
  };
  // "data-group" is where one task leads to the next in the sheet (peek.js).
  const group = (name, list, cards, data = "", id = "") => (list.length ? `<div class="set"${id}${data && ` data-group="${data}"`}>${name && `<h3>${name}<b>${list.length}</b></h3>`}${cards}</div>` : "");
  const parked = (name, list, cards) => (list.length ? `<details class="older parked"><summary><span>${name}<b>${list.length}</b></span></summary>${cards}</details>` : "");
  const replies = (name, list, id) => group(name, list, some(list, SHOWN_REPLIES, (i) => ({ reply: true, why: i.due.off ? `Off until ${i.due.off}` : "" })), name, id);
  const [[, today], [, earlier]] = l.done, unfolded = l.next.filter(([, , folded]) => !folded), waits = unfolded.reduce((n, [, list]) => n + list.length, 0);
  const cols = [
    ["ask", "Needs you", l.yes.length + l.ask.length + l.review.length + l.owes.length, l.yes.map((i) => yesCard(i)).join("") + group("", l.ask, some(l.ask, LISTED), "Needs you")
      + group("To review", l.review, l.review.map((i) => tile(i, { word: "To review", review: { ...reviewOf(i), age: opened(i, reviewOf(i), midnight) } })).join("")) + replies("Waiting for you", l.owes, ' id="replies"') || none("Nothing needs you.")],
    ["working", "Working", l.working.length, some(l.working, LISTED, () => ({ word: "Working" })) || none(off ? "Laptop offline." : "Nothing is being worked on.")],
    ["next", "Waiting", l.awaits.length + waits, replies("Waiting for others", l.awaits, l.owes.length ? "" : ' id="replies"')
      + unfolded.map(([name, list]) => group(name, list, some(onTop(list), SHOWN_WAITING, reason))).join("")
      + l.next.filter(([, , folded]) => folded).map(([name, list]) => parked(name, list, some(list, LISTED, (i) => ({ reply: Boolean(i.due), why: i.wait === "hold" && !i.due ? "" : why(i) })))).join("") || none("Nothing is waiting.")],
    ["done", "Done", today.length, group("Today", today, some(today, SHOWN_DONE)) + parked("Earlier", earlier, some(earlier, LISTED)) || none("Nothing is finished yet.")],
  ];
  // The button stands at the right of the Working heading. A narrow screen has no headings and no room beside the switch: the list has it.
  const head = (k, name) => { const h = `<h2>${icon(k)}${name}</h2>`; return k === "working" && button ? `<div class="lh">${h}${button}</div>` : h; };
  return `${last.top}<nav class="tabs" aria-label="Columns">${cols.map(([k, name, n], at) => `<a href="#lane${at}">${icon(k)}<b>${n}</b><span>${name}</span></a>`).join("")}</nav>
<div class="lanes">${cols.map(([k, name, , body], at) => `<section id="lane${at}" class="lane ${k}">${head(k, name)}${body}${at === 3 ? last.end : ""}</section>`).join("")}</div>`;
}
// What needs the person, what is being worked on, what waits and what is done. The ids are what links from elsewhere land on.
function taskList(all, work, only, midnight, machines, view, last, asking) {
  const off = isOff(machines);
  const count = {};
  for (const i of all) if (i.project && i.state !== "done") count[i.project] = (count[i.project] ?? 0) + 1;
  const names = [...new Set(all.map((i) => i.project).filter(Boolean))].sort((a, b) => (count[b] ?? 0) - (count[a] ?? 0) || a.localeCompare(b));
  const mine = (l) => (only ? l.filter((i) => i.project === only) : l);
  const filter = names.length > 1 ? `<form class="only" action="/all"><label><select name="project" aria-label="Project" data-pick><option value="">All projects</option>${names.map((n) => `<option${n === only ? " selected" : ""}>${esc(n)}</option>`).join("")}</select></label><noscript><button>Show</button></noscript></form>` : "";
  const l = sort(mine(all), mine(work), midnight, view !== "columns");
  const waits = (i) => ({ why: whyWaiting(i, all, machines) });
  // The button stands there only while somebody can be asked about something.
  const open = all.some((i) => ["answered", "building", "queued"].includes(i.state) && !i.wait && !i.reply && !needsYes(i));
  const button = open && machines.some((m) => m.online) ? `<form class="ups" method="post" action="/updates">${only ? `<input type="hidden" name="project" value="${esc(only)}">` : ""}<button${asking ? " disabled" : ""}>${asking ? "Asked" : "Ask for updates"}</button></form>` : "";
  if (view === "columns") return viewBar(view, only, filter) + columns(l, midnight, off, last, waits, button);
  const none = (text) => `<p class="none">${text}</p>`;
  const rows = (list, more = () => ({})) => list.slice(0, LISTED).map((i) => card(i, more(i))).join("") + (list.length > LISTED ? none(`Only the last ${LISTED} are listed.`) : "");
  const folded = (list, shown, more) => rows(list.slice(0, shown), more) + (list.length > shown ? fold(`${list.length - shown} more`, rows(list.slice(shown), more)) : "");
  const asked = l.asked.length ? `<section id="asked" class="lane mine">${heading("You asked for", l.asked.length, button)}${folded(l.asked, SHOWN_ASKED, (i) => ({ why: askedLine(i, all, machines), mark: ASKED[i.state]?.[0], word: ASKED[i.state]?.[1] }))}</section>` : "";
  // A folded group is left out of the count: nothing in it moves until someone else does, or the person says so.
  const waiting = onTop(l.next.filter(([, , folded]) => !folded).flatMap(([, list]) => list)), parked = l.next.filter(([, , folded]) => folded).flatMap(([, list]) => list);
  const [[, today], [, earlier]] = l.done;
  const replies = [["Waiting for you", l.owes], ["Waiting for others", l.awaits]].filter(([, list]) => list.length).map(([name, list], n) => {
    const show = (some) => rows(some, (i) => ({ reply: true, why: i.due.off && `Off until ${i.due.off}` }));
    return `<section${n ? "" : ' id="replies"'} class="lane rep">${heading(name, list.length)}${show(list.slice(0, SHOWN_REPLIES))}${list.length > SHOWN_REPLIES ? fold(`${list.length - SHOWN_REPLIES} more`, show(list.slice(SHOWN_REPLIES))) : ""}</section>`;
  }).join("");
  const reviews = l.review.length ? `<section class="lane rev">${heading("To review", l.review.length)}${l.review.map((i) => reviewRow(i, midnight)).join("")}</section>` : "";
  const parts = [
    ["ask", "Needs you", l.yes.length + l.ask.length, l.yes.map((i) => yesCard(i)).join("") + rows(l.ask) || none("Nothing needs you.")],
    ["working", "Working", l.working.length, rows(l.working, () => ({ word: "Working" })) || none(off ? "Laptop offline." : "Nothing is being worked on.")],
    ["next", "Waiting", waiting.length, folded(waiting, SHOWN_WAITING, waits) + (parked.length ? fold(`${parked.length} on hold${parked.some((i) => i.back || i.due) ? ", for later" : ""} or waiting for someone`, rows(parked, (i) => ({ why: i.back || i.due?.back ? why(i) : whyWaiting(i, all, machines), reply: Boolean(i.due) }))) : "") || none("Nothing is waiting.")],
    ["done", today.length ? "Done today" : "Done", today.length, rows(today.slice(0, SHOWN_DONE)) + (today.length > SHOWN_DONE ? fold(`${today.length - SHOWN_DONE} more`, rows(today.slice(SHOWN_DONE))) : "") + (earlier.length ? fold(`Earlier<b>${earlier.length}</b>`, rows(earlier)) : "") || none("Nothing is finished yet.")],
  ];
  return viewBar(view, only, filter) + parts.map(([k, name, n, body, extra], at) => `<section id="lane${at}" class="lane ${k}">${heading(name, n, extra)}${body}</section>${at ? "" : asked + reviews + replies}`).join("");
}
// The assistant starts for a message and leaves after its reply, so in a list of sessions it would come and go all day. It is there as long
// as a laptop is online: one steady row for the whole board (here), and never a session that started, works or ended.
export const steady = (m, answering = false, here = true) => ({ ...m, assistant: !here ? "" : !m.online ? "Laptop offline" : answering ? "Answering" : "Ready", sessions: m.sessions.filter((s) => s.name !== ASSISTANT), ended: m.ended.filter((s) => s.name !== ASSISTANT) });
// The open Claude sessions, machine by machine, at the end of the list. Under the columns they stay at the bottom of the screen, folded
// (docked). Only to look at.
function sessionRows(machines, items, docked) {
  if (!machines.length) return "";
  const task = (name) => items.find((i) => i.state === "building" && !i.nobody && i.session === name)?.title;
  const line = (mark, body, href, busy) => `<li${busy ? ' class="busy"' : ""}>${href ? `<a href="${href}">` : "<div>"}${icon(mark)}<span class="t">${body}</span>${href ? "</a>" : "</div>"}</li>`;
  const row = (s, m) => {
    const state = !m.online ? "" : s.busy ? "Busy" : s.waiting ? "Waiting" : "Idle", facts = [state, s.account].filter(Boolean).join(", "), busy = m.online && s.busy;
    return line(busy ? "working" : "todo", `<strong>${esc(s.name)}</strong>${busy && task(s.name) ? `<span>On: ${esc(task(s.name))}</span>` : ""}<span>${facts ? `${esc(facts[0].toUpperCase() + facts.slice(1))}. ` : ""}Opened ${ago(s.started)}</span>`, s.chat ? `https://claude.ai/code/${s.chat}` : "", busy);
  };
  const open = machines.filter((m) => m.online).reduce((n, m) => n + m.sessions.length + (m.assistant ? 1 : 0), 0);
  const all = machines.map((m) => `<section${m.online ? "" : ' class="asleep"'}><h3>${esc(m.name)}<small>${m.online ? `Online, updated ${ago(m.seen)}` : `Asleep or offline. This is from ${ago(m.seen)}.`}</small></h3>
<ul>${m.assistant ? line("chat", `<strong>${ASSISTANT}</strong><span>${m.assistant}</span>`, "/chat") : ""}${m.sessions.toSorted((a, b) => b.busy - a.busy || b.started - a.started).map((s) => row(s, m)).join("")}</ul>${m.assistant || m.sessions.length ? "" : `<p class="none">No open sessions.</p>`}${m.ended.length ? fold("Started from Chat, now closed", `<ul>${m.ended.map((s) => line("done", `<strong>${esc(s.name)}</strong><span>Closed ${ago(s.ended)}</span>`)).join("")}</ul>`) : ""}</section>`).join("");
  return docked ? `<details class="machines"><summary><span>Sessions</span><span class="n">${open} open</span></summary><div class="list">${all}</div></details>` : `<section class="machines">${heading("Sessions", `${open} open`)}${all}</section>`;
}
// The task in the sheet over the list or over Chat: what the page shows first, and the same forms. What waits for a typed yes has the box to
// type it in, with the version on the screen. A code review needs its page.
export function peekFragment(i, evening = true, mail = null) {
  if (i.send) return `<div class="pk-head">${project(i.project, needsYes(i) ? " asks" : "") || "<span></span>"}<a href="/t/${i.id}">Open</a></div>
<div class="pk-body mailed"><h2 id="pk-title" class="sr">${esc(i.title || i.id)}</h2>${mailView(i, mail)}</div>`;
  const asking = i.state === "review", deciding = asking || needsYes(i), awaited = replying([i]).length > 0;
  const foot = needsYes(i) ? (reviewOf(i) ? `<p class="words">${esc(i.yes)}</p><a class="opt" href="/t/${i.id}">Open</a>` : `<section class="yes" aria-label="Waiting for your typed yes"><p class="words">${esc(i.yes)}</p>${yesBox(i, "", { version: i.version, from: "sheet" })}</section>`) : asking || awaited ? "" : chatBox(i.state === "done" ? "Say something" : "Add something", i.id);
  return `<div class="pk-head">${project(i.project, asking ? " asks" : "") || "<span></span>"}<a href="/t/${i.id}">Open</a></div>
<div class="pk-body"><h2 id="pk-title">${esc(i.title || i.id)}</h2>${i.answer ? answerCard(i) : ""}${awaited ? replyLine(i) : i.answer || asking ? "" : state(i)}${i.summary ? `<p class="sum">${esc(i.summary)}</p>` : ""}${pictures(i, asking)}${deciding ? factsBox(i.facts) : ""}${needsYes(i) || !asking ? "" : i.back ? `<p class="muted">This comes back ${esc(i.back)}.</p>` : answerForm(i, { arrived: true, long: false }) + laterFold(i, evening)}${awaited ? replyForm(i) : ""}</div>${foot && `\n<div class="pk-foot">${foot}</div>`}`;
}
// Find a task: the same rows in the box over a page and on the page without scripts. Each word is coloured where it stands.
const marked = (text, words) => pieces(text, words).map(([t, hit]) => (hit ? `<mark>${esc(t)}</mark>` : esc(t))).join("");
const stateWords = (i) => (needsYes(i) ? "Needs you" : i.state === "done" ? `Done ${ago(i.finished ?? i.finishedBy ?? i.updated)}` : i.nobody ? ASKED.answered[1] : why(i) || STATUS[i.state][1]);
// A line of the text, only when a word shows in neither the title nor the project.
function around(i, words) {
  const shown = folded(`${i.title || i.id}\n${i.project}`), missing = words.filter((w) => !shown.includes(w));
  for (const text of missing.length ? [i.yes ?? "", i.summary, i.body] : []) {
    const plain = plainText(text), at = Math.min(...missing.map((w) => folded(plain).indexOf(w)).filter((n) => n >= 0));
    const start = at > 30 ? Math.min(plain.indexOf(" ", at - 30) + 1 || at, at) : 0; // a whole word first
    if (at < Infinity) return `<small>${start ? "…" : ""}${marked(plain.slice(start, at + 90), words)}</small>`;
  }
  return "";
}
export function findList({ words, total, list }) {
  if (!words.length) return "";
  if (!total) return `<p class="fn">No task has these words.</p>`;
  return `<p class="fn">${total} task${total === 1 ? "" : "s"}${total > list.length ? `, ${list.length} shown` : ""}</p>${list.map((i) => `<a class="fr" href="/t/${i.id}"><strong>${marked(i.title || i.id, words)}</strong><span>${esc(stateWords(i))}${i.project ? ` · ${marked(i.project, words)}` : ""}</span>${around(i, words)}</a>`).join("")}`;
}
export const findPage = (q, found, { vapid, items }) => page("Find a task", `${nav(back("/all"), vapid)}<h1 class="sr">Find a task</h1><form class="fbar" method="get" action="/find" role="search">${icon("find")}<input name="q" value="${esc(q)}" aria-label="Find a task" placeholder="Find a task" maxlength="200" autocomplete="off" autocapitalize="none" spellcheck="false" enterkeyhint="search"${q ? "" : " autofocus"}><button>Find</button></form>${findList(found)}`, { tab: { here: "/all", needs: needsCount(items), inside: true } });
export function allPage(items, vapid, only, machines = [], { midnight = 0, sent = null, learned = null, version = null, view = "columns", asking = false } = {}) {
  if (!items.some((i) => i.project === only)) only = "";
  // The sessions list is about machines, not one project, so a filter leaves it out.
  const docked = view === "columns", { row, bad } = checksRow(machines), learn = (learned ? learnedRow(learned) : "") + NUMBERS_ROW;
  // A check that stopped comes first: above the columns, so a phone shows it whichever column it is on. The rest ends the last column.
  const again = '<form class="again" method="post" action="/start"><button name="do" value="again">Find my work</button></form>';
  const last = only || !docked ? { top: "", end: "" } : { top: bad ? row : "", end: (bad ? "" : row) + again + learn };
  const rest = only ? "" : docked ? sessionRows(machines, items, true) : (bad ? row : "") + sessionRows(machines, items) + (bad ? "" : row) + again + learn;
  return page("Tasks", nav("", vapid, true, machines, outLine(version)) + toast(sent) + `<h1 class="sr">Tasks</h1><div class="calm${docked ? " cols" : ""}">${taskList(items, running(items, machines), only, midnight, machines, view, last, asking)}${rest}</div>`, { count: needsCount(items), wide: true, tab: { here: "/all", needs: needsCount(items) } });
}
// The way to what the assistant learned.
function learnedRow({ off, rules, own }) {
  const n = rules.length + own.length;
  return `<section class="learn"><a href="/learned">${icon("bulb")}<span class="t"><strong>Auto learning</strong></span><time>${off ? "Off" : n ? `${n} ${n === 1 ? "rule" : "rules"}` : ""}</time></a></section>`;
}
// The way to "Your numbers". It says nothing itself, so Tasks reads nothing for it.
const NUMBERS_ROW = `<section class="learn"><a href="/numbers">${icon("chart")}<span class="t"><strong>Your numbers</strong></span></a></section>`;
// ---- Your numbers, and what is sent of them (tally.js). Plain forms: only the picture to share needs a script (numbers.js).
const spanOf = (min) => (min === null ? "-" : min < 1 ? "under 1 min" : min < 120 ? `${min} min` : min < 2880 ? `${Math.round(min / 60)} h` : `${Math.round(min / 1440)} days`);
function sentBody(v) {
  const json = (body) => `<pre>${esc(JSON.stringify(body, null, 1))}</pre>`;
  return `<div class="sent">${v.off || v.byEnv ? '<p class="error">Sending is off, so none of this goes anywhere.</p>' : ""}<p class="muted">These are all the words and numbers in it. Every day:</p>${json(v.day)}${v.nothing ? '<p class="muted">That day has nothing so far. Such a day is not sent.</p>' : ""}<p class="muted">Once a week:</p>${json(v.week)}<p class="muted">Under ${STATS.few_answers} answers a day, only the two totals go. Under ${STATS.few_rules} rules, only their number. A week with no rules is not sent.</p><p class="muted">Like every web request it comes from an internet address, and on Cloudflare it also names your board's web domain. The other end writes down neither.</p></div>`;
}
export function numbersPage(v, { vapid = "", items = [], kept = false, deleted = false, all = false } = {}) {
  const t = v.numbers, tile = (n, words) => `<div><b>${esc(n)}</b><small>${words}</small></div>`;
  const tiles = `<div class="nn">${tile(t.answers, "questions answered")}${tile(spanOf(t.median_minutes), "half were answered faster")}${tile(t.answers ? `${Math.round((100 * t.suggested) / t.answers)}%` : "-", "took the suggestion")}${tile(t.done, "tasks finished")}</div>`;
  const when = v.byEnv ? "Off in your settings" : v.off ? "Off" : v.nextWords ? `Next: ${v.nextWords}` : "Starts a day after you saw the notice on Home";
  const sending = !v.receiver ? "" : `<div class="totals-on"><span><strong>Send totals</strong><small>${esc(when)}</small>${v.lastWords ? `<small>Last sent: ${esc(v.lastWords)}</small>` : ""}</span>${v.byEnv ? "" : `<form method="post" action="/numbers"><button class="tg" role="switch" aria-checked="${!v.off}" aria-label="Send totals" name="do" value="${v.off ? "on" : "off"}"></button></form>`}</div>
<div class="more-totals"><details><summary>What is sent, word for word</summary>${sentBody(v)}</details><details${kept ? " open" : ""}><summary>Delete what was sent</summary><div class="body">${kept ? '<p class="error" role="alert">The other end did not answer. Nothing was deleted. Try again.</p>' : ""}${v.tried ? `<p>The other end forgets everything it has from this board, and the board takes a new id.${v.off || v.byEnv ? "" : " Sending stays on."}</p><form method="post" action="/numbers"><button class="opt" name="do" value="delete">Delete it</button></form>` : "<p>Nothing has been sent from this board.</p>"}</div></details></div>`;
  return page("Your numbers", `${nav(back("/all"), vapid)}<h1>Your numbers</h1><p class="sum">Last 7 days</p>${deleted ? '<p class="say" role="status">Deleted. This board has a new id.</p>' : ""}${tiles}<button class="opt share" id="share" type="button" hidden>Share as a picture</button>${all ? `<a class="opt every" href="/numbers?all">All boards</a>` : ""}${sending}`, { count: needsCount(items), tab: { here: "/all", needs: needsCount(items), inside: true } });
}
export const reportPage = (r, { vapid = "", items = [] } = {}) => page("All boards", `${nav(back("/numbers"), vapid)}<style>${BAR}</style><div class="every-board">${r ? reportHtml(r) : '<h1>All boards</h1><p class="sum" role="status">The other end did not answer. Try again in a minute.</p>'}</div>`, { count: needsCount(items), tab: { here: "/all", needs: needsCount(items), inside: true } });
export const sentPage = (v, { vapid = "", items = [] } = {}) => page("What is sent", `${nav(back("/numbers"), vapid)}<h1>What is sent</h1>${sentBody(v)}`, { count: needsCount(items), tab: { here: "/all", needs: needsCount(items), inside: true } });
// The notice. It stands on Home until a button is pressed, and nothing is sent before a day after it was first there.
const totalsNotice = ({ first }) => `<section class="notice" id="totals"><h2>Totals for the developer</h2><p>Once a day this board sends its developer totals about your answers and finished tasks, and once a week which kinds of rules it learned.</p><p>Never names, your words or projects.</p><p class="muted">First time: ${esc(first)}.</p><form method="post" action="/numbers"><input type="hidden" name="from" value="home"><button class="opt pick" name="do" value="ok">OK</button><button class="opt" name="do" value="off">Turn it off</button></form><a href="/numbers?sent">See exactly what is sent</a></section>`;

// New versions that go in by themselves. On Home once, before the first time.
const AUTO_NOTICE = `<section class="notice" id="auto"><h2>Updates by themselves</h2><p>New versions go in at a quiet moment, a day after they come out.</p><p>If one does not start, the old one comes back.</p><form method="post" action="/version"><input type="hidden" name="from" value="home"><button class="opt pick" name="do" value="auto-ok">OK</button><button class="opt" name="do" value="auto-off">Turn it off</button></form></section>`;

const REFUSED = { long: "Not kept: one line, 120 characters at most.", content: "Not kept: a rule can hold no address, link, long number, key or brackets.",
  limit: "Not kept: rules about pushing, deploying, mail, deleting, permissions, keys or limits are not learned. Write that one in assistant.md on your laptop.",
  gone: "That rule has changed since. This is the list now.", off: "Auto learning is off." };
const ruleWhy = (r) => ({ start: "You chose it at the start", page: "You added it", changed: "You changed it", tidy: "Tidied", kept: "Spoken, you kept it", heard: "Spoken" })[r.by] ?? (r.from ? `You: "${r.from}"` : "You");
// What the assistant learned. Every button is a plain form, and a row opens in place without any script.
export function learnedPage({ off, switched = [], rules, heard, dropped, own }, { error = "", typed = null, zone = "UTC", vapid = "", items = [], version = "", open = false } = {}) {
  const newest = (list) => list.toSorted((a, b) => b.at - a.at), date = (at) => dateWords(at, zone).replace(/^\w+ /, "");
  const small = (r) => `<small>${esc(ruleWhy(r))}, ${date(r.at)}</small>`;
  const form = (id, inner) => `<form method="post" action="/learned"><input type="hidden" name="id" value="${esc(id)}">${inner}</form>`;
  const button = (what, name, kind = "") => `<button${kind && ` class="${kind}"`} name="do" value="${what}">${name}</button>`;
  const failed = (id) => error && typed?.get("do") === "save" && typed.get("id") === id;
  const rule = (r) => `<details class="r"${failed(r.id) ? " open" : ""}><summary><span><p>${esc(r.rule)}</p>${small(r)}</span></summary>${form(r.id, `<textarea name="rule" rows="2" maxlength="300" aria-label="The rule">${esc(failed(r.id) ? typed.get("rule") : r.rule)}</textarea><div class="b">${button("save", "Save", "k")}<a href="/learned">Cancel</a>${button("del", "Delete", "d")}</div>`)}</details>`;
  const group = (name, n, inner) => `<section class="gh"><h2>${name}<b>${n}</b></h2></section>${inner}`;
  const flip = (d, to, name) => `<button name="do" value="${to}" aria-pressed="${switched.includes(d.id) === (to === "off")}">${name}</button>`;
  const good = `<div class="good"><details${open ? " open" : ""}><summary>Good defaults</summary>${DEFAULTS.map((d) => `<div class="r"><p>${esc(d.rule)}</p>${form(d.id, `<div class="sw" role="group" aria-label="${esc(d.short)}">${flip(d, "off", "Off")}${flip(d, "on", "On")}</div>`)}</div>`).join("")}</details></div>`;
  const lists = off ? `<p class="sum">Auto learning is off. To turn it on, set "learn" to true in config.json on your laptop.</p>${good}` : `<form method="post" action="/learned"><input type="hidden" name="do" value="add"><input class="add" name="rule" required maxlength="300" enterkeyhint="done" placeholder="Add a rule" aria-label="Add a rule" value="${error && typed?.get("do") === "add" ? esc(typed.get("rule")) : ""}"></form>
${error ? `<p class="error" role="alert">${REFUSED[error] ?? REFUSED.gone}</p>` : ""}${heard.length ? group("Heard, not sure", heard.length, newest(heard).map((r) => `<div class="r"><p>${esc(r.rule)}</p><small>Spoken, ${date(r.at)}</small>${form(r.id, `<div class="b">${button("keep", "Keep", "k")}${button("no", "No")}</div>`)}</div>`).join("")) : ""}${
    rules.length ? group("Learned", rules.length, newest(rules).map(rule).join("")) : heard.length ? "" : `<p class="sum">Nothing yet. Correct me in Chat and I remember it.</p>`}${good}${
    own.length ? group("Written by you", own.length, own.map((r) => `<details class="r mine"><summary><span><p>${esc(r)}</p></span></summary><p class="muted">Change this one in assistant.md on your laptop.</p></details>`).join("")) : ""}${
    dropped.length ? `<div class="folds"><details><summary>Dropped, ${dropped.length}</summary>${newest(dropped).map((r) => `<div class="r"><p>${esc(r.rule)}</p>${form(r.id, `<div class="b">${button("back", "Put back")}</div>`)}</div>`).join("")}</details></div>` : ""}`;
  return page("Auto learning", `${nav(back("/all"), vapid)}<h1>Auto learning</h1><div class="rules">${lists}</div>${versionLine(version)}`, { count: needsCount(items), tab: { here: "/all", needs: needsCount(items), inside: true } });
}
// Versions. The quiet way to the page, and the one line on top of Tasks while a newer one is out and was not put away.
const versionLine = (v) => (v ? `<a class="vline quiet" href="/version">Version ${esc(v)}</a>` : "");
const outLine = (v) => (v?.offer && !v.hidden ? `<a class="vline" href="/version">${icon("up")}Version ${esc(v.offer.version)} is out</a>` : "");
const STEPS = (to) => [`Got version ${to}`, "Saved the way back", "Updating the board", "Restarting Chat", "Checking that all works"];
export function versionPage({ version, have, offer, state, pressed, blocked, off, checked, hidden, awake, auto, went }, { error = "", vapid = "", items = [] } = {}) {
  const post = (what, inner, more = "") => `<form method="post" action="/version">${more}<input type="hidden" name="do" value="${what}">${inner}</form>`;
  const which = offer ? `<input type="hidden" name="version" value="${esc(offer.version)}"><input type="hidden" name="commit" value="${esc(offer.commit)}">` : "";
  const fold = (words, inner) => `<div class="folds"><details><summary>${words}</summary><div class="body">${inner}</div></details></div>`;
  const list = (l) => `<ul>${l.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>`;
  const typed = (text) => `<div class="copy"><pre><code>${esc(text)}</code></pre></div>`;
  const ask = post("ask", `<button class="opt">Ask Claude to look at it</button>`);
  const going = state?.step ? state : pressed ? { to: pressed.version, step: 1 } : null;
  const can = offer && awake && !blocked;
  let title = `Version ${version}`, inner;
  if (going) {
    title = `Updating to ${going.to}`;
    inner = `<ul class="vst" data-going>${STEPS(going.to).map((words, k) => { const n = k + 1; return `<li${n > going.step ? ' class="w"' : ""}>${icon(n < going.step ? "tick" : n === going.step ? "working" : "todo")}${esc(words)}<span class="sr">, ${n < going.step ? "done" : n === going.step ? "now" : "to come"}</span></li>`; }).join("")}</ul>
<p class="q">You can close this page. A popup tells you when it is done.</p><noscript><meta http-equiv="refresh" content="5"></noscript>`;
  } else if (state?.stuck) {
    title = `Version ${state.to} did not work`;
    inner = `<p class="sum">Going back to ${esc(state.from)} did not work either. On your laptop, type these lines:</p>${typed(state.lines.join("\n"))}${ask}${fold("What went wrong", `<p>${esc(state.stuck)}</p>`)}`;
  } else if (state?.back) {
    title = `You are back on ${state.from}`;
    inner = `<p class="sum">Version ${esc(state.to)} did not start on your laptop. Nothing is lost.</p>${can ? post("update", `<button class="opt pick">Try again</button>`, which) : ""}${ask}${fold("What went wrong", `<p>${esc(state.back)}</p>`)}`;
  } else if (offer) {
    title = `Version ${offer.version} is out`;
    const why = blocked && (blocked.why === "changed" ? `Your copy has changes of its own${blocked.files.length ? `: ${blocked.files.join(", ")}` : ""}. So there is no button.` : blocked.why === "chat" ? "The Update button needs Chat, and Chat is off on your laptop." : "Chat on your laptop was not started by setup.py, so there is no button.");
    inner = `<p class="sum">You have ${esc(have)}.</p>${offer.notes.length ? list(offer.notes) : ""}${state?.refused && !error ? `<p class="error" role="alert">${esc(state.refused)}</p>` : ""}${
      why ? `<p class="say">${esc(why)} Type this on your laptop:</p>${typed(blocked.line)}` : !awake ? `<p class="say">Your laptop is offline, so there is no button yet. Open this again when it is awake.</p>`
        : `${post("update", `<button class="opt pick">Update<small>About 2 minutes. Chat pauses for that time.</small></button>`, which)}<p class="q">Your tasks, settings and rules stay as they are. If a check fails, ${esc(have)} comes back by itself.</p>`}${
      hidden ? "" : post("later", `<button class="vline quiet later-v">Not now</button>`, which)}${offer.changes.length ? fold("What changed in the code", list(offer.changes)) : ""}`;
  } else {
    inner = `<p class="sum">${off ? "Looking for new versions is off." : checked ? "This is the newest version." : "Your laptop has not looked for a newer one yet."}</p>`;
  }
  // The switch for new versions that go in by themselves, or why there is none.
  let by = "";
  if (auto?.mode === "on") {
    const words = !auto.on ? "Off. A new version waits for your press." : blocked && offer ? "On, but nothing goes in by itself while there is no button."
      : auto.waited ? "On. New versions go in at a quiet moment, a day after they come out. If one does not start, the old one comes back." : "On. Starts a day after you saw the notice on Home.";
    by = `<div class="totals-on"><span><strong>Update by itself</strong><small>${words}</small></span><form method="post" action="/version"><button class="tg" role="switch" aria-checked="${auto.on}" aria-label="Update by itself" name="do" value="${auto.on ? "auto-off" : "auto-on"}"></button></form></div>`;
  } else if (auto) by = `<p class="q">${auto.mode === "ask" ? "Update by itself: Off in the settings on your laptop." : "With Chat off, nothing goes in by itself."}</p>`;
  const came = went && !going ? `<p class="q">Version ${esc(went.version)} went in by itself.</p>${list(went.notes)}` : "";
  return page("Version", `${nav(back("/all"), vapid)}<h1>${esc(title)}</h1><div class="vp">${error ? `<p class="error" role="alert">${esc(error)}</p>` : ""}${inner}${came}${going ? "" : by}</div>`, { count: needsCount(items), tab: { here: "/all", needs: needsCount(items), inside: true } });
}
// The line under a reply that learned something.
function notedLine({ id, short, state }) {
  if (state === "no") return `<div class="noted"><span>${icon("bulb")}Not kept</span></div>`;
  return `<div class="noted"><a href="/learned">${icon("bulb")}${state === "heard" ? "Heard, not sure" : "Noted"}: ${esc(short)}</a>${state === "heard" ? "" : `<form method="post" action="/learned"><input type="hidden" name="id" value="${esc(id)}"><input type="hidden" name="from" value="chat"><button name="do" value="undo">Undo</button></form>`}</div>`;
}
const isOff = (machines) => machines.length > 0 && !machines.some((m) => m.online);
// What is running now: the busy sessions, each with its newest task. A task can say Working long after its session stopped, so the
// tasks alone are only used on a board that gets no sessions list.
function running(items, machines) {
  const tasks = items.filter((i) => i.state === "building" && !needsYes(i) && !i.nobody).sort((a, b) => b.updated - a.updated);
  const row = (t, s) => ({ task: t, project: t?.project || s?.project || "", title: t?.title || s?.name || t?.id, note: t ? t.summary : "No task on the board yet", at: t?.updated ?? 0, since: t ? t.begun ?? t.updated : s.started, fresh: t ? t.begun ?? 0 : s.started,
    href: t ? `/t/${t.id}` : s.chat ? `https://claude.ai/code/${s.chat}` : "/all" });
  if (!machines.length) return tasks.filter((t, n) => Date.now() - t.updated < 86400_000 && tasks.findIndex((o) => o.session === t.session) === n).map((t) => row(t));
  return machines.filter((m) => m.online).flatMap((m) => m.sessions).filter((s) => s.busy).map((s) => row(tasks.find((t) => t.session === s.name), s)).sort((a, b) => b.at - a.at);
}
const pictureOf = (i) => {
  const still = i.files.filter((f) => !VIDEO.test(f));
  return (i.shots ?? []).find((s) => s.kind === "proposed" && still.includes(s.file))?.file ?? still[0];
};
const time = (at) => (at ? `<time>${ago(at).replace(" ago", "")}</time>` : "");
const badge = (name) => `<i style="--h:${hue(name)}" aria-hidden="true">${esc(initials(name))}</i>`;
// "data-drop" is the order in which app.js leaves things out on a small screen, lowest first. 0 always stays.
const drop = (n) => (n ? ` data-drop="${n}"` : "");
const picture = (i, n = 0) => `<img src="/f/${i.id}/${pictureOf(i)}" alt="" loading="lazy"${drop(n)}>`;
// How many are not shown. app.js adds the ones it leaves out.
const moreOf = (list, shown) => { const n = Math.max(0, list.length - shown); return `<a class="more-of" href="/all" data-more="${n}"${n ? "" : " hidden"}>${n} more</a>`; };
const fact = (i, n = 0) => `<a class="fact" href="/t/${i.id}"${drop(n)}>${icon("done")}<span class="one">${esc(i.title || i.id)}</span>${time(doneAt(i))}</a>`;

// What started and what ended in the last day, newest first: tasks, and sessions that have no task. Every quiet mark is drawn from this.
export function marks(items, machines) {
  const now = Date.now(), sessions = machines.flatMap((m) => [...(m.sessions ?? []), ...(m.ended ?? [])]).filter((s) => !items.some((i) => i.session === s.name));
  const one = (kind, at, title, href, project = "") => ({ kind, at, title, href, project });
  return [...items.flatMap((i) => [one("start", i.begun, i.title || i.id, `/t/${i.id}`, i.project), one("end", i.state === "done" && i.finished, i.title || i.id, `/t/${i.id}`, i.project)]),
    ...sessions.flatMap((s) => [one("start", s.started, s.name, "/all"), one("end", s.ended, s.name, "/all")])].filter((m) => m.at && m.at <= now && now - m.at < 86400_000).sort((a, b) => b.at - a.at);
}
const markLine = (m) => `<a class="ev ${m.kind}" href="${esc(m.href)}" data-at="${m.at}" data-key="${esc(m.href === "/all" ? m.title : m.href)}" data-project="${esc(m.project)}">${icon(m.kind === "end" ? "done" : "run")}<span class="sr">${m.kind === "end" ? "Ended" : "Started"}: </span><span class="one">${esc(m.title)}</span>${time(m.at)}</a>`;
export const marksList = (list) => `<div id="marks">${list.slice(0, 100).map(markLine).join("")}</div>`;
// Today on one line, from the hour of the first mark to now. Marks that would touch become one: the newest of them.
function dayLine(list, midnight) {
  const day = list.filter((m) => m.at >= midnight);
  if (!day.length) return "";
  const hour = Math.floor((day.at(-1).at - midnight) / 3600_000), from = midnight + hour * 3600_000, long = Math.max(Date.now() - from, 1), spots = [];
  for (const m of day) { const x = ((m.at - from) / long) * 100; if (!spots.length || spots.at(-1).x - x >= 9) spots.push({ x, kind: m.kind }); }
  return `<span class="day" aria-hidden="true"${drop(5)}><span class="rail">${spots.map((m) => `<i class="${m.kind}" style="left:${m.x.toFixed(1)}%">${icon(m.kind === "end" ? "done" : "run")}</i>`).join("")}</span><small><span>${hour % 12 || 12} ${hour < 12 ? "AM" : "PM"}</span><span>Now</span></small></span>`;
}
// Only what runs now, newest first, so the number in the title is what the rows and "N more" add up to. What began in the last half hour is bold.
const NEW = 1800_000, ROWS = 4;
function liveList(work) {
  const now = work.toSorted((a, b) => b.since - a.since).slice(0, ROWS);
  return { shown: now.length, html: now.map((w, n) => `<a href="${esc(w.href)}"${Date.now() - w.fresh < NEW ? ' class="new"' : ""} data-row${drop(n ? 20 - n : 24)}>${icon("run")}<span class="sr">Working: </span><span class="one">${esc(w.title)}</span>${time(w.since)}</a>`).join("") };
}
// How much is left on each Claude account. Two machines can use the same account: the newest reading counts. A limit whose reset time has
// passed is left out, since nobody looked at it after that.
const accounts = (machines) => {
  const best = new Map();
  for (const u of machines.flatMap((m) => m.usage ?? [])) if (!(best.get(u.account)?.at > u.at)) best.set(u.account, u);
  return [...best.values()].map((u) => ({ ...u, name: u.account ? u.account[0].toUpperCase() + u.account.slice(1) : "Claude", limits: u.limits.filter((l) => l.resets > Date.now()) }));
};
const bar = (left) => `<span class="gauge${left <= 20 ? " low" : ""}" aria-hidden="true"><i style="width:${left}%"></i></span>`;
const limitName = (l) => (l.kind === "session" ? "5 hours" : "Week");
// One line at the top of every page, with the same limits Claude itself shows. Limits for a single model are on the usage page.
export function usageLine(machines, short = false) {
  const list = accounts(machines).map((u) => ({ ...u, limits: u.limits.filter((l) => !l.of).sort((a, b) => a.kind.localeCompare(b.kind)) })).filter((u) => u.limits.length).slice(0, 3);
  if (!list.length) return "";
  const at = Math.min(...list.map((u) => u.at));
  return `<a class="left-line" href="/usage"><span class="sr">Claude usage left</span>${list.map((u) => `<span>${short && list.length < 2 ? "" : `${esc(u.name)} `}${u.limits.map((l) => `<i>${l.kind === "session" ? "5h" : "wk"} <b${l.left <= 20 ? ' class="low"' : ""}>${l.left}%</b></i>`).join(" ")}</span>`).join("")}${Date.now() - at > 3600_000 ? `<span>${ago(at)}</span>` : ""}</a>`;
}
// A time in words on the person's own clock: the day, the time, and the time with its zone's name.
export function clockIn(zone) {
  const f = (o, l = "en-US") => new Intl.DateTimeFormat(l, { timeZone: zone, ...o }), date = (t) => f({ dateStyle: "short" }).format(t);
  const day = (at) => (date(at) === date(Date.now()) ? "today" : date(at) === date(Date.now() + 86400_000) ? "tomorrow" : date(at) === date(Date.now() - 86400_000) ? "yesterday" : f({ weekday: "short", day: "numeric", month: "short" }).format(at));
  const short = (at) => f({ hour: "numeric", minute: "2-digit" }).format(at);
  const time = (at) => `${short(at)} ${f({ timeZoneName: "short" }, zone === "Asia/Kolkata" ? "en-IN" : "en-US").formatToParts(at).find((p) => p.type === "timeZoneName").value}`;
  return { day, short, time, date: (at) => f({ day: "numeric", month: "short" }, "en-GB").format(at) };
}
export function usagePage(machines, zone, vapid, items = []) {
  const t = clockIn(zone), clock = (at) => `${t.day(at)}, ${t.time(at)}`;
  const list = accounts(machines);
  return page("Claude usage", `${nav(back("/"), vapid)}<h1>Claude usage left</h1>${list.map((u) => `<section class="tile use"><h2>${esc(u.name)}</h2>${u.limits.map((l) => `<div class="limit"><span class="acc"><span class="one">${limitName(l)}${l.of ? `, ${esc(l.of)} only` : ""}</span>${bar(l.left)}<b${l.left <= 20 ? ' class="low"' : ""}>${l.left}% left</b></span><small>Full again ${clock(l.resets)}</small></div>`).join("") || "<p>Not known yet. The limits were reset since the last look.</p>"}<small>Checked ${ago(u.at)}</small></section>`).join("") || '<p class="sum">Nothing here yet. Your laptop sends this every 2 minutes while the assistant runs.</p>'}`, { tab: { needs: needsCount(items) } });
}
// Whether a check can be believed. A machine that is off, or has not sent for 15 minutes (an unchanged list comes every 10), knows nothing.
export function checkState(c, machine, now = Date.now()) {
  if (!machine.online || now - machine.sent > 900_000) return "unknown";
  if (c.paused) return "paused";
  return c.problem ? "failed" : c.late > 0 && now > c.late && !c.running ? "late" : "ok";
}
const checksOf = (machines, now = Date.now()) => machines.flatMap((m) => (m.checks ?? []).map((c) => ({ c, m, state: checkState(c, m, now) })));
const stopped = (x) => x.state === "late" || x.state === "failed";
// One row of Tasks, a link to the page. It says that all is well, or what stopped.
export function checksRow(machines) {
  const all = checksOf(machines), late = all.filter(stopped), bad = late.length > 0;
  if (!all.length) return { row: "", bad };
  const words = late.length === 1 ? `${late[0].c.name} stopped` : bad ? `${late.length} stopped` : all.some((x) => x.state === "unknown") ? "Not known" : "All on time";
  return { row: `<section class="learn"><a href="/checks"${bad ? ' class="warn"' : ""}>${icon(bad ? "warn" : "done")}<span class="t"><strong>Checks</strong></span><time>${esc(words)}</time></a></section>`, bad };
}
const sentence = (s) => `${esc(String(s).replace(/[.\s]+$/, ""))}.`;
// What the block of a stopped check says and offers, here and on Home. "from" is where a press comes back to.
function checkWords(t, now, from = "") {
  const when = (x) => { const d = t.day(x); return d === "today" ? t.time(x) : /^(tomorrow|yesterday)$/.test(d) ? `${t.time(x)} ${d}` : `${t.time(x)} on ${d}`; };
  const back = from && `<input type="hidden" name="from" value="${from}">`;
  const press = ({ c, m }, act, words, go) => `<form method="post" action="/checks/act">${back}<input type="hidden" name="machine" value="${esc(m.id)}"><input type="hidden" name="name" value="${esc(c.name)}"><input type="hidden" name="act" value="${act}"><button${go ? ' class="go"' : ""}>${words}</button></form>`;
  const offered = (x, act, words, go) => (x.c.can?.includes(act) ? press(x, act, words, go) : "");
  const stuck = (x) => {
    const { c, state } = x, since = c.since || (c.late && c.late < now ? c.late : 0);
    const reason = state === "failed" ? sentence(c.problem) : c.why ? sentence(c.why) : "It has not run.";
    const open = c.chat && !/closed|not open/.test(c.problem);
    // The first that works is the main way forward. Beside "Fix it" stays the way to its session, which may do more than this check.
    const fix = offered(x, "fix", "Fix it", true), its = open ? `<a${fix ? "" : ' class="go"'} href="https://claude.ai/code/${esc(c.chat)}">Open its session</a>` : "";
    return { since, reason, main: fix + its || (offered(x, "run", "Run now", true) || '<a class="go" href="/chat">Ask Claude in Chat</a>') };
  };
  return { when, offered, stuck };
}
// News that comes to Home by itself: a stopped check, and a rule the assistant made on its own in the last day or only half heard.
// One card of each at most. What was put away is named by the rule, or by the check and the time it got stuck.
function newsCards({ machines = [], learned = null, away = [], zone = "UTC" }) {
  const now = Date.now(), t = clockIn(zone), { when, stuck } = checkWords(t, now, "home"), put = new Set(away);
  const card = (kind, mark, title, words, inner, key, list, href) => `<section class="nc ${kind}"><h2>${icon(mark)}<span class="two">${esc(title)}</span></h2><form class="x" method="post" action="/away"><input type="hidden" name="key" value="${esc(key)}"><button aria-label="Put away">${icon("cross")}</button></form><p class="two">${words}</p><div class="acts">${inner}${list.length > 1 ? `<a class="rest-n" href="${href}">${list.length - 1} more</a>` : ""}</div></section>`;
  // A check that was just pressed is still shown as it was, with the word that it is on its way.
  const bad = machines.flatMap((m) => (m.checks ?? []).map((c) => { const was = c.was ? { ...c, ...c.was } : c; return { m, c: was, going: !!c.was, state: checkState(was, m, now) }; }))
    .filter(stopped).map((x) => ({ ...x, key: JSON.stringify([x.m.id, x.c.name, x.c.since || x.c.ran || x.c.late]) })).filter((x) => !put.has(x.key));
  const rules = !learned || learned.off ? [] : [...learned.rules.filter((r) => r.by === "typed"), ...learned.heard].filter((r) => now - r.at < 86400_000 && !put.has("rule:" + r.id)).sort((a, b) => b.at - a.at);
  let out = "";
  if (bad.length) {
    const x = bad[0], { since, reason, main } = stuck(x);
    out += card("warn", "warn", `${x.c.name} is stuck`, `${since ? `Since ${when(since)}. ` : ""}${reason}`, x.going ? `<span role="status">Running now</span>` : main, x.key, bad, "/checks");
  }
  if (rules.length) {
    const r = rules[0], heard = learned.heard.includes(r);
    const button = (what, name, go) => `<form method="post" action="/learned"><input type="hidden" name="id" value="${esc(r.id)}"><input type="hidden" name="from" value="home"><button${go ? ' class="go"' : ""} name="do" value="${what}">${name}</button></form>`;
    out += card("rule", "bulb", `${heard ? "Heard" : "New rule"}: ${r.rule}`, esc(ruleWhy(r)), heard ? button("keep", "Keep", true) + button("no", "No") : button("del", "Undo"), "rule:" + r.id, rules, "/learned");
  }
  return out && `<div class="news">${out}</div>`;
}
// "tasks" holds the ids the board really has, so a link never leads nowhere. "at" is the row to show open, after a press on it.
// Every button is a plain form with an act and a check's name; checks.js sends it without leaving the page.
export function checksPage(machines, zone, vapid, tasks, items = [], version = "", { at = {}, error = "" } = {}) {
  const now = Date.now(), t = clockIn(zone), all = checksOf(machines, now), { when, offered, stuck } = checkWords(t, now);
  const short = (x) => (t.day(x) === "today" ? t.short(x) : t.day(x) === "yesterday" ? "Yesterday" : t.date(x));
  const key = ({ c, m }) => `data-key="${esc(`${m.id} ${c.name}`)}"`;
  const acts = (inner) => (inner ? `<div class="acts">${inner}</div>` : "");
  const oldTimer = (c) => (c.old ? `<p>Its old timer still runs in ${esc(c.old)}.</p>` : "");
  // What was written in a box, and what came of it. No answer yet: it is being worked out.
  const talked = (t, undo = "") => (t ? `<p class="ck-you">${esc(t.you)}</p><p class="ink" role="status">${esc(t.said) || "Working it out"}</p>${acts(undo)}` : "");
  const row = (x) => {
    const { c, state } = x, known = state !== "unknown", paused = state === "paused";
    const found = paused ? "Paused" : known && c.running ? "Running now" : c.ran ? c.found || "Finished" : "Not run yet";
    const today = c.ran && t.day(c.ran) === "today", coming = known && !paused && !c.running && c.next > now;
    const line = found + (coming && c.ran && !today ? `. Next at ${when(c.next)}` : "");
    const link = c.task && c.ran && !paused && tasks.has(c.task);
    const reads = c.reads && c.reads.replace(/^(?!Claude)[A-Z](?=[a-z]*\b)/, (l) => l.toLowerCase()), what = [reads && `Reads ${reads}`, c.often].filter(Boolean).join(" ");
    const said = [what && sentence(what[0].toUpperCase() + what.slice(1)), known && !paused && !c.running && c.next ? `${c.next > now ? "Next" : "Due"} at ${when(c.next)}.` : "", c.lives ? sentence(c.lives) : "", c.ran && !today ? `Last ran ${when(c.ran)}.` : ""].filter(Boolean).join(" ");
    const before = (c.last ?? []).filter((l) => l.at !== c.ran).slice(0, 4);
    const buttons = !known ? "" : (c.running ? "" : offered(x, "run", "Run now")) + offered(x, "pause", "Pause") + offered(x, "resume", "Resume");
    const open = (at.m === x.m.id && at.c === c.name) || (c.talk && now - c.talk.at < 90_000); // also just after its words were worked out
    const box = known && c.can?.includes("change") ? talked(c.talk, c.talk?.said ? offered(x, "undo", "Undo") : "") + checkBox(x.m.id, c.name, "change", "Change this check") : "";
    return `<details class="check${known ? "" : " unknown"}" ${key(x)}${open ? ' id="open" open' : ""}><summary><span class="hd"><strong>${esc(c.name)}</strong>${c.ran ? `<time>${short(c.ran)}</time>` : ""}</span>${link ? `<a class="gist" href="/t/${esc(c.task)}" aria-label="Open the task: ${esc(line)}">${esc(line)}</a>` : `<span class="gist">${esc(line)}</span>`}</summary><div class="told">${
      (c.lines ?? []).map((l) => `<p class="ink">${esc(l)}</p>`).join("")}${before.length ? `<ul>${before.map((l) => `<li><span>${esc(l.found || "Finished")}</span><time>${short(l.at)}</time></li>`).join("")}</ul>` : ""}${
      said ? `<p>${said}</p>` : ""}${known && c.why ? `<p>${sentence(c.why)}</p>` : ""}${known ? oldTimer(c) : ""}${known ? acts(buttons) : c.can?.length ? `<p>${x.m.online ? "No news from the laptop" : "Laptop is offline"}.</p>` : ""}${box}</div></details>`;
  };
  const block = (x) => {
    const { c } = x, { since, reason, main } = stuck(x);
    const none = c.ran ? ` ${/mail/i.test(c.reads) ? "No mail" : "Nothing"} read since ${when(c.ran)}.` : "";
    return `<section class="check bad" ${key(x)}><div class="hd"><strong>${esc(c.name)}</strong></div><p class="st">Stuck${since ? ` since ${when(since)}` : ""}</p><p>${reason}${none}</p>${oldTimer(c)}${acts(main + offered(x, "pause", "Pause"))}</section>`;
  };
  const lost = machines.map((m) => {
    const its = all.filter((x) => x.m === m && x.state === "unknown");
    return its.length ? `<p class="lost">${m.online ? `No news from ${esc(m.name)} since ${when(m.sent)}.` : `${esc(m.name)} is offline, so this is not known. Last heard ${when(m.seen)}.`}</p>${its.map(row).join("")}` : "";
  }).join("");
  const list = all.filter(stopped).map(block).join("") + ["ok", "paused"].map((state) => all.filter((x) => x.state === state).map(row).join("")).join("") + lost
    + machines.filter((m) => m.add && m.online && now - m.sent <= 900_000).map((m, n, all) => `<section class="ck-add"><h2>New check${all.length > 1 ? ` on ${esc(m.name)}` : ""}</h2>${talked(m.add.talk)}${checkBox(m.id, "", "new", "Every morning, look for…")}</section>`).join("");
  return page("Checks", `${nav(back("/all"), vapid)}<h1>Checks</h1><div id="checks">${error ? `<p class="error" role="alert">${esc(error)}</p>` : ""}${list || '<p class="sum">Nothing here yet.</p>'}</div>${versionLine(version)}`, { tab: { needs: needsCount(items) } });
}
// What the person asked for, the newest three. On a small screen the last rows go after everything else.
function askedTile({ asked, note, items, machines }) {
  const rows = asked.slice(0, 3).map((i, n) => `<a class="r ${i.nobody ? "answered" : i.state}" href="/t/${i.id}" data-row${drop(n && 26 - n)}>${icon(ASKED[i.nobody ? "answered" : i.state][0])}<span class="sr">${ASKED[i.nobody ? "answered" : i.state][1]}: </span><span class="w"><strong>${esc(i.title || i.id)}</strong><span${i.nobody ? ' class="untaken"' : ""}>${esc(askedLine(i, items, machines))}</span></span>${time(i.state === "done" ? doneAt(i) : i.updated)}</a>`).join("");
  return `<div class="tile asked"><div class="head"><h2>You asked for</h2><a class="more-of" href="/all#asked">All</a></div>${note ? `<p>Laptop offline. ${note}</p>` : ""}${rows}</div>`;
}
// The three ways to look at it. The tiles come first; the others are a swipe or a dot away.
function tilesView(about) {
  const { work, title, note, today, later, owed, machines, midnight, all, asked, cards } = about;
  const list = liveList(work);
  const first = asked.length ? askedTile(about) : `<div class="tile work"><div class="head"><h2>${title}</h2>${moreOf(work, list.shown)}</div>${note ? `<p>${note}</p>` : ""}${list.html}</div>`;
  return `<div class="grid">${first}<a class="tile fin" href="/all#lane3"${drop((asked.length || cards) && 21)}><b>${today}</b><small>finished today</small>${dayLine(marks(all, machines), midnight)}</a>${
    later ? `<a class="tile set" href="/t/${later.id}"${drop(22)}>${icon("next")}<span class="one">${esc(later.title || later.id)}</span><time>${esc(later.back.replace(/^at /, ""))}</time></a>` : ""}${
    owed.length ? `<a class="tile set owed" href="/all#replies"${drop(23)}>${icon("next")}<span class="one">${esc(waiters(namesOf(owed)))}</span><time>longest ${owed[0].due.age}</time></a>` : ""}</div>`;
}
function projectsView({ work, finished }) {
  const names = [...new Set([...work, ...finished].map((i) => i.project).filter(Boolean))].slice(0, 8);
  if (!names.length) return `<p class="muted">Your projects show up here.</p>`;
  return `${names.map((p, n) => `<input type="radio" name="project" id="p${n}" value="${esc(p)}"${n ? "" : " checked"}>`).join("")}<div class="circles">${names.map((p, n) => `<label for="p${n}"${drop(20 - n)}${work.some((w) => w.project === p) ? ' class="busy"' : ""}>${badge(p)}<span class="two">${esc(p)}</span></label>`).join("")}<a href="/all" hidden aria-label="All projects"><i>…</i><span>All</span></a></div>${names.map((p, n) => {
    const now = work.filter((w) => w.project === p), done = finished.filter((i) => i.project === p).slice(0, 3), pic = done.find(pictureOf);
    return `<div class="panel" id="panel${n}" style="--h:${hue(p)}">${now.slice(0, 3).map((w, k) => `<a class="now" href="${esc(w.href)}"${drop(k && 6 - k)}><span class="status building">${icon("working")}Working${w.at ? `, ${ago(w.at)}` : ""}</span><h2 class="two">${esc(w.title)}</h2>${w.note ? `<p class="two"${drop(9)}>${esc(w.note)}</p>` : ""}</a>`).join("") || `<div class="now"><h2>Nothing running</h2></div>`}${done.map((i, k) => fact(i, 7 - k * 3)).join("")}<a class="fact others" href="/all?project=${encodeURIComponent(p)}" data-drop="8">All of ${esc(p)}</a>${pic ? `<a class="look" href="/t/${pic.id}" aria-label="${esc(pic.title || pic.id)}" data-drop="6">${picture(pic)}</a>` : ""}</div>`;
  }).join("")}`;
}
function sessionsView({ work, title, note, finished, today, midnight, machines }) {
  const recent = finished.slice(0, 3), pic = recent.find(pictureOf), left = today - recent.filter((i) => doneToday(i, midnight)).length;
  return `<div class="head"><h2>${title}</h2>${moreOf(work, 12)}</div>${note ? `<p class="muted">${note}</p>` : ""}${work.slice(0, 12).map((w, n) => `<a class="row" href="${esc(w.href)}" data-row${drop(n && 40 - n)}>${badge(w.project || w.title)}<div><strong class="two">${esc(w.title)}</strong><p><span class="one">${esc(w.note)}</span>${w.at ? `<time>${ago(w.at)}</time>` : ""}</p></div></a>`).join("")}${machines[0]?.assistant ? `<a class="row" href="/chat"${drop(8)}>${badge(ASSISTANT)}<div><strong>${ASSISTANT}</strong><p><span class="one">${machines[0].assistant}</span></p></div></a>` : ""}${
    pic ? `<a class="hero" href="/t/${pic.id}">${picture(pic, 4)}<div class="fact">${icon("done")}<span class="one">${esc(pic.title || pic.id)}</span>${time(doneAt(pic))}</div></a>` : ""}${recent.filter((i) => i !== pic).map((i, n) => fact(i, pic || n ? 3 - n : 0)).join("")}${left > 0 ? `<a class="fact others" href="/all#lane3" data-drop="1">${left} more finished today</a>` : ""}`;
}
// Shown when no question is open. "midnight" is when today began on the person's clock.
export function homePage(items, { sent, vapid, machines = [], midnight = 0, done = items, news = {}, gone = "", error = "", totals = null, auto = null }) {
  const work = running(items, machines), finished = items.filter((i) => i.state === "done").sort(byDone);
  const off = isOff(machines), waits = oldest(items);
  const cards = newsCards(news);
  const about = { cards, work, finished, machines, items, asked: askedList(items), owed: replying(items).filter((i) => i.reply.mine && !i.due.back), all: [...items.filter((i) => i.state !== "done"), ...done.filter((i) => i.state === "done")], midnight, today: done.filter((i) => i.state === "done" && doneToday(i, midnight)).length, later: items.filter((i) => i.state === "review" && i.back).sort((a, b) => a.later - b.later)[0],
    title: off ? "Laptop offline" : work.length ? `${work.length} ${work.length === 1 ? "session" : "sessions"} working` : "Nothing running", note: off ? `Last seen ${ago(machines[0].seen)}` : "" };
  // A notice takes the views' room, so that all of it is in view on the smallest phone. A typed yes comes first, and there is never more
  // than one notice: the totals, then the one about new versions.
  const notice = totals ? totalsNotice(totals) : auto ? AUTO_NOTICE : "";
  if (notice && !waits.length) return page("Tasks", `${nav("", vapid, true, machines)}${toast(sent)}<h1 class="sr">Nothing needs you</h1>${error ? `<p class="error" role="alert">${esc(error)}</p>` : ""}${notice}`, { empty: true, tab: { here: "/", needs: 0 } });
  const views = [["tiles", "Overview", tilesView], ["projects", "Projects", projectsView], ["sessions", "Sessions", sessionsView]];
  return page("Tasks", `${nav("", vapid, true, machines)}${gone ? `<div class="toast" role="status"><span>Rule removed</span><form method="post" action="/learned"><input type="hidden" name="id" value="${esc(gone)}"><input type="hidden" name="from" value="home"><button name="do" value="back">Put back</button></form></div>` : toast(sent)}<h1 class="sr">${waits.length ? "Waiting for a typed yes" : "Nothing needs you"}</h1>${waits.length ? `${yesCard(waits[0])}${waits.length > 1 ? `<a class="yes-more" href="/all">${waits.length - 1} more waiting for a typed yes</a>` : ""}` : ""}${error ? `<p class="error" role="alert">${esc(error)}</p>` : ""}${cards}<div class="views">${views.map(([k, name, view]) => `<section class="${k}" id="${k}" aria-label="${name}">${view(about)}</section>`).join("")}</div><nav class="dots" aria-label="Views">${views.map(([k, name], n) => `<a href="#${k}" aria-label="${name}"${n ? "" : ' aria-current="true"'}></a>`).join("")}</nav>${chatBox("Ask for something")}`, { empty: true, count: waits.length, tab: { here: "/", needs: waits.length } });
}

// The start of a message as plain text, for a quote.
const plainText = (text) => text.replace(/^[ \t]*\|?[ \t]*:?-{3,}[-|: \t]*$/gm, "").replace(/\]\([^)]*\)|^\s*[-#>]+ |[*_`#[]/gm, "").replace(/\|/g, " ").replace(/\s+/g, " ").trim();
const snippet = (text) => plainText(text).slice(0, 160);
// The marks between two messages, on one line: what it was, or how many.
export const needsBadge = (items) => needsMark(needsCount(items));
const between = (list) => {
  if (list.length < 2) return list.map(markLine).join("");
  const n = (kind, word) => { const c = list.filter((m) => m.kind === kind).length; return c ? `<span>${icon(kind === "end" ? "done" : "run")}${c} ${word}</span>` : ""; };
  return `<a class="ev rest-of" href="/all">${n("start", "started")}${n("end", "ended")}</a>`;
};
// The first page: what was found on the laptop, the open ones ticked, and a box for something new. Every part works without scripts.
const SHOWN_FOUND = 8;
const daysAgo = (at, zone) => { const n = Math.round((Date.parse(dayKey(Date.now(), zone)) - Date.parse(dayKey(at, zone))) / DAY); return n < 1 ? "today" : n === 1 ? "yesterday" : `${n} days ago`; };
export function startPage({ found, waited, wait = 60_000, zone = "UTC" }, { vapid = "", machines = [] } = {}) {
  const list = found?.list ?? [], rows = [...list.filter((r) => r.open), ...list.filter((r) => !r.open)];
  const row = (r) => `<label class="found"><span><b>${esc(r.title)}</b><small>${esc(r.project)}${r.project ? ", " : ""}${r.open ? "open now" : daysAgo(r.at, zone)}</small></span><input type="checkbox" name="pick" value="${r.id}"${r.open ? " checked" : ""}></label>`;
  const seen = !found ? `<p class="sum" role="status">${waited < wait ? "Looking for your work..." : "Your laptop has not answered yet."}</p><noscript><a class="more" href="/start">Check again</a></noscript>`
    : !rows.length ? "" : `<p class="sum">Found in Claude on this laptop. Tap to add or leave out.</p>${rows.slice(0, SHOWN_FOUND).map(row).join("")}${rows.length > SHOWN_FOUND ? fold(`${rows.length - SHOWN_FOUND} more`, rows.slice(SHOWN_FOUND).map(row).join("")) : ""}<h2>Something new</h2>`;
  return page("Tasks", `${nav("", vapid, true, machines)}<form class="start" method="post" action="/start" data-wait="${wait}"><h1>What are you working on?</h1><div id="found"${found ? "" : ' data-looking="1"'}>${seen}</div><input type="hidden" name="spoken"><p class="say" role="status" hidden></p><div class="own"><textarea name="note" rows="1" maxlength="5000" aria-label="What do you want to make?" placeholder="What do you want to make?"></textarea><button class="toss" type="button">Throw away</button><button class="mic" type="button" aria-label="Speak" hidden>${icon("mic")}<b></b></button></div><button class="put" name="do" value="put">Put them on my board</button><button class="skip" name="do" value="skip">Skip</button>${found?.chat === false ? '<p class="alone">Chat is off, so tell each open session yourself: use my task board</p>' : ""}</form>`, { tab: { here: "/", needs: 0 } });
}
export function chatLog({ list, about, waiting, busy, awake, marks = [] }) {
  const old = marks.toReversed(), until = (at, from) => between(old.filter((m) => m.at >= from && m.at < at));
  return `<div id="log" data-waiting="${waiting ? 1 : ""}">${list.length ? "" : `<div class="rest"><h1>What do you need?</h1><p class="sum">Ask anything, or describe some work and I'll start a session for it.</p></div>`}${list.map((m, n) => `${n ? until(m.at, list[n - 1].at) : ""}<div class="msg ${m.who}" id="m${m.id}" data-id="${m.id}" data-text="${esc(snippet(m.text) || fileWord(m.files?.[0]))}"${m.cid ? ` data-cid="${m.cid}"` : ""}>${m.about && m.who === "you" ? `<a class="ref" href="/t/${m.about}">${esc(about[m.about])}</a>` : ""}${m.quote ? `<a class="q" href="#m${m.quote.id}"><b>${m.quote.who === "agent" ? "Claude" : "You"}</b><span>${esc(snippet(m.quote.text) || fileWord(m.quote.files?.[0]))}</span></a>` : ""}${m.first && m.who === "you" ? `<span class="ref">${icon("first")}First</span>` : ""}${m.spoken ? `<span class="ref">${icon("mic")}Spoken</span>` : ""}${filesHtml(m.files, !m.text)}${m.who === "you" ? esc(m.text).replaceAll("\n", "<br>") : m.text ? markdown(m.text, "none") : ""}</div>${m.noted ? notedLine(m.noted) : ""}${m.buttons ? taps(m) : ""}`).join("")}${list.length ? until(Infinity, list.at(-1).at) : ""}${
    !awake ? `<p class="line off">${icon("next")}Your laptop is offline. ${waiting ? "It will answer when it's back." : "Messages wait until it's back."}</p>` : waiting ? `<p class="line">${icon("working")}${esc(busy || "Got it")}</p>` : ""}</div>`;
}
// The choices under the newest message, the first one the suggested one. They work without scripts.
const taps = (m) => `<form class="taps" method="post" action="/chat"><input type="hidden" name="tap" value="${m.id}">${m.buttons.map((b, n) => `<button class="opt${n ? "" : " pick"}" name="n" value="${n}">${esc(b)}</button>`).join("")}</form>`;
// A text box you can also speak into (voice.js).
const speakBox = (textarea, send = "") => `<input type="hidden" name="spoken"><p class="say" role="status" hidden></p><div class="tray" hidden></div><template class="file-icon">${icon("file")}</template><div class="own">${textarea}<button class="toss" type="button">Throw away</button><button class="clip" type="button" aria-label="Add a picture or file" hidden>${icon("clip")}</button><input class="pick-file" type="file" multiple accept="image/*,video/*,application/pdf,text/plain,.md,.csv,.log,.json" hidden><button class="mic" type="button" aria-label="Speak" hidden>${icon("mic")}<b></b></button><button class="first" name="first" value="1" aria-label="Do this first" title="Do this first">${icon("first")}</button><button class="send"${send}>Send</button></div>`;
const chatBox = (placeholder, about = "", more = "", say = "") => `<form class="talk" method="post" action="/chat">${more}${about ? `<input type="hidden" name="about" value="${about}">` : ""}${speakBox(`<textarea name="text" rows="1" maxlength="10000" required aria-label="${placeholder}" placeholder="${placeholder}">${say && `\n${esc(say)}`}</textarea>`)}</form>`;
export const chatPage = (chat, vapid, say = "") => page("Chat", `${nav("", vapid, false, chat.machines)}${chatLog(chat)}<template class="going">${icon("sent")}</template>${chatBox("Message Claude", "", yesBar(chat.yes ?? []) + '<div class="quote" role="status" hidden><p><b></b><span></span></p><button type="button" aria-label="Remove the quote">×</button></div>', say)}<form id="yes-form" method="post" action="/yes"></form>`, { chat: true, tab: { here: "/chat", needs: needsCount(chat.yes ?? []) } });

// The pictures of a task: Now and Proposed in pairs, else what was attached to a question.
// Now and Proposed side by side. The first pair is on the page, the others are behind "More pictures", so the answers stay near.
function pictures(i, asking) {
  const pairs = pairsOf(i);
  return pairs.length ? `<div class="pair${pairs[0].some((s) => s.wide) ? " wide" : ""}">${pairs[0].map((s) => shot(i, s)).join("")}</div>${pairs.length > 1 ? `<a class="more" href="/t/${i.id}/see/${pairs[1][0].file}">More pictures</a><template id="rest">${pairs.slice(1).flat().map((s) => shot(i, s)).join("")}</template>` : ""}` : i.files.length && asking ? `<div class="shots">${i.files.map((f) => `<a class="view" href="/t/${i.id}/see/${f}">${media(i.id, f, f.replace(/\.\w+$/, "").replaceAll("-", " "))}</a>`).join("")}</div>` : "";
}
// The ways to put a question off, folded under the answers.
const laterFold = (i, evening) => {
  const b = (value, name) => `<button class="opt" name="in" value="${value}">${name}</button>`;
  return `<details><summary>Remind me later</summary><form class="later" method="post" action="/t/${i.id}/later">${b("1h", "In 1 hour")}${b("8h", "In 8 hours")}${evening ? b("tonight", "Tonight at 20:00") : ""}${b("morning", "Tomorrow at 09:00")}<div><label>Another time<input type="datetime-local" name="at"></label>${b("", "Set")}</div></form></details>`;
};
// A small box for words about a check. The text is named like a message, "about" keeps the drafts of two boxes apart (voice.js).
const checkBox = (machine, name, act, hint) => `<form class="ck-say" method="post" action="/checks/act" data-box="${esc(`${machine} ${name}`)}"><input type="hidden" name="machine" value="${esc(machine)}"><input type="hidden" name="name" value="${esc(name)}"><input type="hidden" name="act" value="${act}"><input type="hidden" name="about" value="check ${esc(`${machine} ${name}`)}"><input type="hidden" name="spoken"><p class="say" role="status" hidden></p><div class="own"><textarea name="text" rows="1" maxlength="500" required aria-label="${hint}" placeholder="${hint}"></textarea><button class="toss" type="button">Throw away</button><button class="mic" type="button" aria-label="Speak" hidden>${icon("mic")}<b></b></button><button class="send">Send</button></div></form>`;
const answerBox = (i, note, hint = i.plan ? "Ask, or say something else" : i.options.length ? "Say something else" : "Your answer") => speakBox(`<textarea name="note" rows="1" maxlength="5000" aria-label="Your own answer or a note" placeholder="${hint}">${esc(note)}</textarea>`, ' name="choice" value=""');
const answerStart = (i, arrived) => `<form class="answer${arrived ? " hold" : ""}" method="post" action="/t/${i.id}/answer"><input type="hidden" name="version" value="${i.version}">`;
// Every answer in view, the suggested one first with its reason, and the box for own words right under them. In the order of the keys 1 to 6.
function answerForm(i, { arrived, note = "", long = true }) {
  const pick = pickOf(i), order = i.options.map((_, n) => n).sort((a, b) => (b === pick) - (a === pick));
  const under = (n) => (i.plan?.ways[n].gain ? wayLines(i, i.plan.ways[n], n === pick, long) : n === pick ? `<small>${esc(i.why ? `Suggested: ${i.why}` : "Suggested")}</small>` : "");
  return `${answerStart(i, arrived)}${order.map((n) => `<button class="opt${n === pick ? " pick" : ""}" name="choice" value="${n}">${esc(plain(i.options[n]))}${under(n)}</button>`).join("")}\n${answerBox(i, note)}</form>`;
}
// A plan is read two ways. Short: one line under each answer, what it gives and what it costs. Full: the problem first, then each answer
// with its gain, its cost and when to take it. The cost is in both.
const stop = (s) => (/[.!?]$/.test(s) ? esc(s) : `${esc(s)}.`);
const wayLines = (i, way, picked, long) => {
  const why = picked && i.why ? stop(i.why) : "", line = (name, text) => `<small><b>${name}</b> ${text}</small>`;
  return `<small class="pl pl-s">${picked ? (why ? `Suggested: ${why} ` : "Suggested. ") : ""}${stop(way.gain)} ${stop(way.cost)}</small>${long ? `<span class="pl pl-f">${
    picked ? (why ? line("Suggested:", why) : "<small><b>Suggested</b></small>") : ""}${line("You get:", stop(way.gain))}${line("It costs:", stop(way.cost))}${line("Pick it when", stop(way.when))}</span>` : ""}`;
};
const COUNTS = ["no", "one", "two", "three", "four", "five", "six"];
const waysOf = (p) => p.ways.filter((w) => w.gain).length; // "Change something" is an answer, but no way
const planWords = (p) => `<h2>The problem</h2><p>${stop(p.problem)} ${stop(p.example)}</p><h2>What gets built</h2><p>${stop(p.builds)}</p><h2>Why ${COUNTS[waysOf(p)]} ${waysOf(p) === 1 ? "way" : "ways"}</h2><p>${stop(p.difference)}</p>`;
// Once it is answered there is no switch, so the whole plan is under Details.
const planKept = (i) => `${planWords(i.plan)}${i.plan.ways.map((w, n) => !w.gain ? "" : `<h3>${esc(plain(i.options[n]))}</h3><p>You get: ${stop(w.gain)} It costs: ${stop(w.cost)} Pick it when ${stop(w.when)}</p>`).join("")}${i.plan.more.map((m) => `<h3>${esc(m.title)}</h3><p class="lines">${esc(m.text)}</p>`).join("")}`;
// Short or full, remembered for every page. A plain form; app.js presses it without loading anything.
const lengthSwitch = (i, home) => `<form class="sw${home ? " tight" : ""}" method="post" action="/t/${i.id}/view" role="group" aria-label="How much to read">${home ? '<input type="hidden" name="home" value="1">' : ""}${
  [["short", "Short"], ["full", "Full"]].map(([v, name]) => `<button name="view" value="${v}" aria-pressed="${(v === "full") === Boolean(i.full)}">${name}</button>`).join("")}</form>`;

// Your answer, then how far it has got.
function answerCard(i) {
  const at = { answered: 0, queued: 1, building: 1, done: 2 }[i.state] ?? 0;
  const steps = [["sent", "Sent"], i.state === "queued" ? ["next", "Up next"] : ["working", "Working"], ["done", "Done"]];
  const choice = plain(i.answer.choice), note = i.answer.note;
  return `<div class="said"><p>${icon("tick")}You said, ${ago(i.answer.at)}${i.answer.spoken ? `<span class="ref">${icon("mic")}Spoken</span>` : ""}</p>${choice || note ? `<strong${(choice || note).length > 110 ? ' class="long"' : ""}>${esc(choice || note).replaceAll("\n", "<br>")}</strong>` : ""}${choice && note ? `<div>${esc(note).replaceAll("\n", "<br>")}</div>` : ""}${filesHtml(i.answer.files)}</div>
<ol class="steps">${steps.map(([name, word], n) => `<li class="${n < at || at === 2 ? "past" : n === at ? "here" : ""}"${n === at ? ' aria-current="step"' : ""}>${icon(n > at ? "todo" : n < at ? "done" : name)}${word}</li>`).join("")}</ol>`;
}

// A short mark of what the page was drawn from: review.js loads the page again when it differs, instead of swapping parts.
const stamp = (i) => [...`${i.title}\n${i.body}`].reduce((h, c) => (h * 31 + c.charCodeAt(0)) >>> 0, 7);
const LEVEL = { must: "Must fix", should: "Should fix", small: "Small" };
const ext = (l, mark) => (l ? `<a href="${esc(l.url)}" target="_blank" rel="noopener">${source(mark)}${esc(l.text)}</a>` : "");
function commentCard(i, c, place) {
  const out = i.edits?.out?.includes(c.n), text = i.edits?.text?.[c.n] ?? c.text, where = [c.file, c.line && `line ${c.line}`].filter(Boolean).join(", ");
  const form = (inner, cls = "") => `<form${cls} method="post" action="/t/${i.id}/review">${Object.entries({ n: c.n, ...place }).map(([k, v]) => `<input type="hidden" name="${k}" value="${v}">`).join("")}${inner}</form>`;
  if (out) return `<div class="cm out" data-n="${c.n}"><p>${esc(text)}</p>${form(`<button name="do" value="back">Put back</button>`)}</div>`;
  return `<div class="cm ${c.level}" data-n="${c.n}"><div class="top"><b>${LEVEL[c.level]}</b><button type="button" class="pen" aria-label="Change" hidden>${icon("pen")}</button>${form(`<button name="do" value="out" aria-label="Leave out">${icon("cross")}</button>`)}</div><p>${esc(text)}</p>
${form(`<input type="hidden" name="do" value="edit"><textarea name="text" rows="3" maxlength="4000" required aria-label="Comment">\n${esc(text)}</textarea><button>Save</button><button type="button" class="cancel">Cancel</button>`, ' class="ed" hidden')}${c.code ? `<details><summary>${esc(where || "Code")}</summary><pre>\n${esc(c.code)}</pre></details>` : where ? `<p class="at">${esc(where)}</p>` : ""}</div>`;
}
// "Also note it on SHOP-118", right after the comments, with the words the ticket would get.
function ticketRow(i, r, place) {
  if (!r.ticket) return "";
  const on = Boolean(i.edits?.note);
  return `<form class="tnote" method="post" action="/t/${i.id}/review">${Object.entries(place).map(([k, v]) => `<input type="hidden" name="${k}" value="${v}">`).join("")}<label>${source(trackerOf(r.ticket.url))}<span>Also note it on ${esc(r.ticket.text)}</span><input type="checkbox" role="switch"${on ? " checked" : ""}></label>
<p>${esc(ticketNote(r, i.edits))}</p><noscript><button name="do" value="ticket-${on ? "off" : "on"}">Turn it ${on ? "off" : "on"}</button></noscript></form>`;
}
function reviewPage(i, r, { home, arrived, evening, open, all, midnight, sent, vapid, machines, error, note, near, place, from, past }) {
  const n = applied(r, i.edits).length, round = `<span class="n">${place.at} of ${place.of}</span>`;
  const list = (name, lines) => (lines.length ? `<h2>${name}</h2><ul>${lines.map((l) => `<li>${esc(l)}</li>`).join("")}</ul>` : "");
  const skip = home && open.length > 1 ? `<nav><a href="/?after=${i.id}">Skip for now, ${open.length - 1} more</a></nav>` : "";
  const details = list("Checked", r.checked) + list("Not checked", r.unchecked) + factsBox(i.facts) + (i.research ? `<h2>What was checked</h2>${markdown(i.research, i.id)}` : "") + (past ? `<h2>Earlier answers</h2>${past}` : "") + from + laterFold(i, evening);
  return page(i.title || i.id, `${home ? nav("", vapid, false, machines) : nav(back("/all") + round, vapid)}${toast(sent)}
<div class="from src" data-id="${i.id}"${near}>${ext(r.pr, "github")}${r.ticket ? ext(r.ticket, trackerOf(r.ticket.url)) : ""}${home ? round : ""}</div><h1>${esc(i.title || i.id)}</h1>
<p class="meta">${esc([r.by, `${opened(i, r, midnight)}${opened(i, r, midnight) === "today" ? "" : " ago"}`].filter(Boolean).join(", "))}.${r.size ? ` ${sentence(r.size)}` : ""}</p>${error ? `<p class="error" role="alert">${esc(error)}</p>` : ""}
<p class="verdict">${icon(r.verdict === "approve" ? "tick" : "note")}<span>${VERDICT[r.verdict]}.${r.why ? ` ${esc(r.why)}` : ""}</span></p>${r.does ? `<p class="does">${esc(r.does)}</p>` : ""}
<div class="cms" data-stamp="${stamp(i)}">${heading("Comments", n)}${r.comments.map((c) => commentCard(i, c, place)).join("")}${ticketRow(i, r, place)}</div>
<div class="folds"><details><summary>Details</summary><div class="body">${details}</div></details>${skip}</div>
<div class="rbar"><details class="go"><summary class="opt pick">${buttonWords(r, i.edits)}${r.ticket && i.edits?.note ? `<span class="also" hidden>+ ${esc(r.ticket.text)}</span>` : ""}</summary><section class="yes" aria-label="Waiting for your typed yes"><p class="words">${esc(i.yes)}</p>${yesBox(i, "", { seen: i.version, ...place })}</section></details>
<details class="w"${error && note ? " open" : ""}><summary aria-label="Write to the session">${icon("chat")}</summary>${answerStart(i, arrived)}${answerBox(i, note, "Write to the session")}</form></details></div><script src="/review.js" type="module"></script>`, { count: open.length, tab: { here: home ? "/" : "/all", needs: needsCount(all), inside: !home } });
}

// ---- a mail or message that waits for a typed yes (send.js) ----
// Only the message, white also in the dark, and one line at the bottom. The same on its own page and in the sheet over the list.
const sizeOf = (n) => (n < 1000 ? `${n} B` : n < 999_500 ? `${Math.round(n / 1000)} KB` : `${(n / 1e6).toFixed(1)} MB`);
const mailState = (i) => i.sentAt ?? (i.nobody ? ASKED.answered[1] : i.frozen ? (i.state === "done" ? "Sent" : "Sending") : i.state === "done" ? "Not sent" : "Not sent yet");
const WHAT_WENT = (list) => `<p class="mw">Taken out, so it will not be sent: ${esc(list.join(", "))}.</p>`;
function mailView(i, at, { note = "", error = "", past = "", from = "", evening = true } = {}) {
  const live = i.state === "review" && !i.frozen, message = i.frozen ?? changed(i.send, i.edits);
  const before = i.frozen ? null : i.sendBefore ?? (i.edits?.length ? i.send : null);
  const made = view(message, before), mail = message.kind === "mail", word = mail ? "mail" : "message", old = made.fields;
  const tap = (field, html) => (live && mail && field ? `<span class="mf" data-f="${field}" data-t="${esc([message[field]].flat().join(", "))}">${html}</span>` : html);
  const marked = (k, html) => (k in old ? `${old[k] ? `<span class="was">${esc(old[k])}</span>` : ""}<span class="now">${html}</span>` : html);
  const line = (k, label, field) => (message[k]?.length || k in old ? `<p class="mr">${label} ${tap(field, marked(k, esc([message[k]].flat().join(", "))))}</p>` : "");
  const named = /^(.*?)\s*<([^<>]+)>$/.exec(message.from), name = named?.[1].replace(/^"(.*)"$/, "$1") || (named ? named[2] : message.from);
  const who = `<b>${marked("from", esc(name))}</b>${named?.[1] ? ` <span class="ma">${esc(named[2])}</span>` : ""}`;
  const face = (cls) => `<i class="face ${cls}" aria-hidden="true">${esc(name[0]?.toUpperCase() ?? "?")}</i>`;
  const lines = line("to", "to", "to") + line("cc", "cc", "cc") + line("bcc", "bcc") + line("thread", mail ? "in the thread" : "reply in the thread");
  const place = marked("where", esc(message.where));
  const head = mail ? `<h1 class="ms">${tap("subject", marked("subject", esc(message.subject)))}</h1><div class="mh">${face("")}<div>${who}${lines}${message.where ? `<p class="mr">${place}</p>` : ""}</div></div>`
    : message.kind === "slack" ? `<h1 class="mc"># ${place}</h1><div class="mh sl">${face("sq")}<div>${who} <span class="ma">now</span>${lines}</div></div>`
    : `<h1 class="mc">${"where" in old ? place : esc(message.where).replace(/(#\d+)$/, '<span class="ma">$1</span>')}</h1><div class="mh gh-">${face("")}<div>${who} <span class="ma">will comment</span>${lines}</div></div>`;
  const frame = `<div class="mf-wrap"><iframe class="mframe" sandbox="allow-same-origin" title="The ${word}" srcdoc="${esc(screen(made, message, { origin: at.origin, path: `/t/${i.id}` }))}"></iframe></div>`;
  const file = (f, cls = "") => `<a class="mfile${cls}" href="/t/${i.id}/mail/${f.sha}" target="_blank" rel="noopener"><i aria-hidden="true">${esc((/\.([A-Za-z0-9]{1,4})$/.exec(f.name)?.[1] ?? "file").toUpperCase())}</i><span>${esc(f.name)}<small>${sizeOf(f.size)}</small></span></a>`;
  const had = new Set((before?.attachments ?? []).map((f) => f.sha + f.name));
  const gone = "attachments" in old ? `<p class="mr">Before: <span class="was">${esc(old.attachments || "no files")}</span></p>` : "";
  const files = message.attachments.length || gone ? `<div class="mfiles">${message.attachments.map((f) => file(f, gone && !had.has(f.sha + f.name) ? " now" : "")).join("")}${gone}</div>` : "";
  const banner = made.changes && live ? `<form class="mban" method="post" action="/t/${i.id}/edit"><input type="hidden" name="version" value="${i.version}"><span>${made.changes} change${made.changes > 1 ? "s" : ""}, marked below</span><button name="do" value="undo">Undo</button></form>` : "";
  const warn = [
    made.hidden.length ? `<div class="mw"><p>This ${word} has text you cannot see:</p><ul>${made.hidden.map((t) => `<li>${esc(t)}</li>`).join("")}</ul></div>` : "",
    ...made.odd.map((l) => `<p class="mw">A link says <b>${esc(l.words)}</b> but goes to <b>${esc(l.href)}</b></p>`),
    ...made.newLinks.map((h) => `<p class="mw">A link now goes to <b>${esc(h)}</b></p>`),
    made.look ? `<p class="mw">The look changed, not the words.</p>` : "",
    i.removed?.length && !i.frozen ? WHAT_WENT(i.removed) : "",
  ].join("");
  const said = i.answer && !i.frozen ? `<form class="mban" method="post" action="/t/${i.id}/undo"><span>You asked: ${esc([plain(i.answer.choice), i.answer.note].filter(Boolean).join(". ") || "see the file")}</span>${i.state === "answered" ? "<button>Undo</button>" : ""}</form>` : "";
  const addresses = [...new Set(links(made.tree).map((l) => l.href))];
  const details = (i.summary ? `<p>${esc(i.summary)}</p>` : "") + (i.why ? `<p>${esc(i.why)}</p>` : "");
  const more = (i.body ? markdown(i.body, i.id) : "") + (i.research ? `<h2>What was checked</h2>${markdown(i.research, i.id)}` : "") + (addresses.length ? `<h2>Where the links go</h2><ul>${addresses.map((a) => `<li>${esc(a)}</li>`).join("")}</ul>` : "") + past + from;
  const options = i.options.map((o, n) => `<button class="opt" name="choice" value="${n}" formaction="/t/${i.id}/answer" formnovalidate>${esc(plain(o))}</button>`).join("");
  const bar = !live ? "" : `<div class="mbar">${error ? `<p class="error" role="alert">${esc(error)}</p>` : ""}<form class="mail-say" method="post" action="/t/${i.id}/mail">
<input type="hidden" name="version" value="${i.version}"><input type="hidden" name="hash" value="${at.hash}"><input type="hidden" name="spoken"><p class="say" role="status" hidden></p><div class="tray" hidden></div>
<div class="own"><details class="mplus"><summary aria-label="Why it goes out, details, don't send">+</summary><div class="pop">${details}${more ? `<details><summary>Details</summary><div class="body">${more}</div></details>` : ""}<button class="opt mic" type="button" hidden>${icon("mic")}<span>Say it</span><b></b></button>${options}</div></details>
<textarea name="note" rows="1" maxlength="5000" required aria-label="yes, or what to change" placeholder="yes, or a change" autocapitalize="none">${esc(note)}</textarea><button class="toss" type="button">Throw away</button><button class="send">Send</button></div></form>
<div class="medit" hidden></div></div>`;
  return `<div class="mail ${message.kind}" data-id="${i.id}" data-version="${i.version}">${said}${banner}${warn}${live ? "" : error ? `<p class="mw" role="alert">${esc(error)}</p>` : ""}${i.nobody ? untaken(i) : ""}${head}${frame}${files}${bar}</div>`;
}
function mailPage(i, at, { home, open, all, sent, vapid, machines, error, note, past, from, evening }) {
  const top = `<div class="mtop from" data-id="${i.id}">${home ? "<span></span>" : `<a class="back" href="${needsYes(i) || i.state === "review" ? "/all" : "/"}" aria-label="Back">${icon("back")}</a>`}<span class="mst">${esc(mailState(i))}</span></div>`;
  const skip = home && open.length > 1 ? `<p class="mskip"><a href="/?after=${i.id}">Skip for now, ${open.length - 1} more</a></p>` : "";
  return page(i.title || i.id, `${home ? nav("", vapid, false, machines) : ""}${toast(sent?.posting ? null : sent)}${top}${mailView(i, at, { note, error, past, from, evening })}${skip}`, { count: open.length, tab: home ? { here: "/", needs: needsCount(all) } : null });
}

export function itemPage(i, { mail = null, place = null, home = false, arrived = false, evening = true, open = [], all = [], machines = [], midnight = 0, sent = null, vapid = "", error = "", note = "" } = {}) {
  const asking = i.state === "review", deciding = asking || needsYes(i);
  // A swipe moves to the neighbour in the same lane, in the order the lane shows.
  const { asked, review, yes, ask, working, owes, awaits, next: waiting, done } = sort(all, running(all, machines), midnight), awaited = replying([i]).length > 0;
  const lane = [review, [...yes, ...ask], asked, working.filter((o) => o.id), owes, awaits, onTop(waiting.flatMap(([, l]) => l)), done.flatMap(([, l]) => l)].find((l) => l.some((o) => o.id === i.id)) ?? [];
  const here = lane.findIndex((o) => o.id === i.id);
  const near = [["prev", lane[here - 1]], ["next", lane[here + 1]]].map(([k, o]) => (o && here >= 0 ? ` data-${k}="/t/${o.id}"` : "")).join("");
  const form = asking ? answerForm(i, { arrived, note }) : "";
  const skip = asking && open.length > 1 ? `<a href="/?after=${i.id}">Skip for now, ${open.length - 1} more</a>` : "";
  const later = !asking ? "" : i.back ? `<form class="later" method="post" action="/t/${i.id}/later"><p>This comes back ${esc(i.back)}.</p><button class="opt" name="in" value="now">Bring it back now</button></form>`
    : laterFold(i, evening);
  // "Do this first" at the end of the state line, for any open task that is not a question.
  const ahead = asking || i.state === "done" || (i.nobody && !i.nobody.chat) ? "" : `<form method="post" action="/t/${i.id}/first"><button name="do" value="${i.first ? "off" : "on"}" aria-pressed="${Boolean(i.first)}">${icon("first")}${i.first ? "Goes first" : "Do this first"}</button></form>`;
  const line = (words) => (ahead ? `<div class="sline">${words}${ahead}</div>` : words);
  const answered = i.answer && !i.nobody ? answerCard(i) : asking || awaited ? "" : line(state(i));
  const talk = asking ? "" : chatBox(i.state === "done" ? "Say something" : "Add something", i.id);
  const next = !asking && open.length ? `<a class="opt nextq" href="/">Next question</a>` : "";
  // Only fills the box in Chat: nothing is sent until the person presses Send.
  const again = !needsYes(i) && sessionClosed(i, machines) ? `<a class="opt nextq again" href="/chat?say=${encodeURIComponent(`Start a new session for: ${i.title || i.id} (${i.id})`.slice(0, 500).toWellFormed())}">Start it again</a>` : "";
  const shots = pictures(i, asking);
  const chat = /^https:\/\/claude\.ai\/code\/session_[A-Za-z0-9]+$/.test(i.chat) ? ` <a href="${esc(i.chat)}">Chat with it</a>` : "";
  const fold = (name, body, isOpen) => (body ? `<details${isOpen ? " open" : ""}><summary>${name}</summary><div class="body">${body}</div></details>` : "");
  const from = `<p class="muted">From ${esc(i.session || i.project || "a session")}, ${ago(i.updated)}.${chat}</p>`;
  const past = i.history.map((a) => `<p>${esc(said(a))} <span class="muted">${ago(a.at)}</span></p>`).join("");
  if (i.send) return mailPage(i, mail, { home, open, all, sent, vapid, machines, error, note, past: past ? `<h2>Earlier answers</h2>${past}` : "", from, evening });
  const r = reviewOf(i), planned = asking && i.plan;
  const checked = i.research ? markdown(i.research, i.id) : "", earlier = past ? `<h2>Earlier answers</h2>${past}` : "";
  // With a plan each part has its own name, and what was checked comes last. The first one is open, so there is something to read at once. On the short page one row stands for all of them.
  const about = planned
    ? `<details class="all pl-s"><summary>Tell me more</summary></details><div class="parts">` + [...i.plan.more.map((m) => [esc(m.title), `<p class="lines">${esc(m.text)}</p>`]), ["Pictures and more", i.body ? markdown(i.body, i.id) : ""], ["What was checked", checked + earlier + from]].filter(([, body]) => body).map(([name, body], n) => fold(name, body, !n)).join("") + "</div>"
    : fold(asking ? "Tell me more" : "Details", (deciding ? "" : factsBox(i.facts)) + (i.plan ? planKept(i) : "") + (i.body ? markdown(i.body, i.id) : "") + (checked ? `<h2>What was checked</h2>${checked}` : "") + earlier + from);
  const top = `<div class="from" data-id="${i.id}"${near}>${project(i.project, asking ? " asks" : "")}${planned ? lengthSwitch(i, home) : ""}</div>`;
  const summary = i.summary ? `<p class="sum${planned ? " pl-s" : ""}">${esc(i.summary)}</p>` : "";
  if (r) return reviewPage(i, r, { home, arrived, evening, open, all, midnight, sent, vapid, machines, error, note, near, from, past, place: place ?? { at: Math.max(0, here) + 1, of: Math.max(1, lane.length) } });
  return page(i.title || i.id, `${home ? nav("", vapid, false, machines) : nav(back(asking ? "/all" : "/"), vapid)}${toast(sent)}
${top}<h1>${esc(i.title || i.id)}</h1>${i.answer ? (i.nobody ? answerCard(i) + answered : answered + (awaited ? "" : line(""))) : ""}${awaited ? line(replyLine(i)) : ""}${planned ? `<div class="pt pl-f">${planWords(i.plan)}</div>` : ""}${summary}${shots}${deciding ? factsBox(i.facts) : ""}${error ? `<p class="error" role="alert">${esc(error)}</p>` : ""}${i.answer ? "" : answered}${needsYes(i) ? yesCard(i, { title: false }) : ""}${awaited ? replyForm(i) : ""}${again}${talk}${next}${form}
<div class="folds">${about}${later}${skip ? `<nav>${skip}</nav>` : ""}</div>`, { count: open.length, tab: { here: home ? "/" : "/all", needs: needsCount(all), inside: !home } });
}

export const downPage = (answering, note, at) => page("Board is paused", `<h1>The board is paused until ${at}</h1>
${answering ? '<p class="error">Your answer was not saved. Your words are kept on this device.</p>' : ""}
<p>A daily Cloudflare limit is used up. It resets at ${at}. Your tasks and earlier answers are still stored.</p>
<p>Until then, send your answer in the Claude chat you got this link from.</p>
${note ? `<p>Your note, so you can copy it:</p><pre>${esc(note)}</pre>` : ""}`);
