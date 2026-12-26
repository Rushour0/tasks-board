"""Colours you can read, dark mode without big bright blocks, and one set of corners. Needs an empty local board.
Usage: BASE=http://localhost:8799 uv run --with playwright==1.58.0 python test/look.py [screenshot folder]"""
import hashlib, hmac, json, os, re, struct, sys, urllib.request, zlib
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE, CONF, ROOT = os.environ.get("BASE", "http://localhost:8799"), Path.home() / ".config/review-board", Path(__file__).resolve().parent.parent
PUB = (CONF / "publish.key").read_text().strip()
COOKIE = hmac.new((CONF / "view.key").read_text().strip().encode(), b"tasks-board-session-v1", hashlib.sha256).hexdigest()
OUT = sys.argv[1] if len(sys.argv) > 1 else None
fails = 0


def api(method, path, d=None, raw=None):
    r = urllib.request.Request(BASE + "/api/" + path, method=method, data=raw or (d and json.dumps(d).encode()), headers={"authorization": "Bearer " + PUB})
    return json.loads(urllib.request.urlopen(r, timeout=20).read() or b"null")


def check(name, ok, more=""):
    global fails
    fails += not ok
    print("ok  " if ok else "FAIL", name, "" if ok else str(more)[:900])


def png(w=60, h=130):
    part = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
    return b"\x89PNG\r\n\x1a\n" + part(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + part(b"IDAT", zlib.compress((b"\0" + bytes((160, 200, 150)) * w) * h)) + part(b"IEND", b"")


# Corners: four sizes with a name, a circle, or none. Nothing else.
css = (ROOT / "src/pages.js").read_text(); css = css[css.index("const CSS"):]; css = css[:css.index("\n`;")]
named = re.findall(r"--(r-\w+):(\d+)px", css)
check("four corner sizes, each named once", [n for n, _ in named] == ["r-xs", "r-s", "r-m", "r-l"], named)
part = r"(0|50%|var\(--r-(xs|s|m|l)\)|calc\(var\(--r-(xs|s|m|l)\) - \d+px\))"
odd = [v for v in re.findall(r"border(?:-\w+)*-radius:([^;}]*)", css) if not re.fullmatch(rf"{part}( {part})*", v)]
check("no corner size outside the set", not odd, odd)
SIZES = [0] + [int(v) for _, v in named]

# Every text on the page against what is really behind it, and what else the eye meets.
LOOK = """(sizes) => {
  const cv = document.createElement('canvas').getContext('2d', { willReadFrequently: true });
  const rgba = (c) => { cv.clearRect(0, 0, 1, 1); cv.fillStyle = '#000'; cv.fillStyle = c; cv.fillRect(0, 0, 1, 1); const d = cv.getImageData(0, 0, 1, 1).data; return [d[0], d[1], d[2], d[3] / 255]; };
  const over = (a, b) => [0, 1, 2].map((k) => a[k] * a[3] + b[k] * (1 - a[3])).concat(1);
  const lum = (c) => { const f = c.slice(0, 3).map((v) => ((v /= 255) <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4)); return .2126 * f[0] + .7152 * f[1] + .0722 * f[2]; };
  const behind = (e) => { const stack = []; for (; e; e = e.parentElement) { const b = rgba(getComputedStyle(e).backgroundColor); stack.push(b); if (b[3] === 1) break; } return stack.reverse().reduce((b, a) => over(a, b), rgba(getComputedStyle(document.body).backgroundColor)); };
  const seen = [...document.querySelectorAll('body *')].filter((e) => e.checkVisibility() && !e.closest('.sr,option,svg,script')), text = [], block = [], corner = [], loose = [];
  for (const e of seen) {
    const s = getComputedStyle(e), r = e.getBoundingClientRect(), bg = behind(e);
    const words = [...e.childNodes].some((n) => n.nodeType === 3 && n.data.trim());
    const say = (color, what) => { let o = 1; for (let p = e; p; p = p.parentElement) o *= getComputedStyle(p).opacity; const c = rgba(color); c[3] *= o; const a = lum(over(c, bg)), b = lum(bg), k = (Math.max(a, b) + .05) / (Math.min(a, b) + .05);
      if (k < 4.5) text.push(`${k.toFixed(2)} ${what} ${e.tagName}.${e.className}`); };
    if (words) say(s.color, e.textContent.trim().slice(0, 24));
    if (e.placeholder) say(getComputedStyle(e, '::placeholder').color, e.placeholder);
    if (rgba(s.backgroundColor)[3] && r.width * r.height > innerWidth * innerHeight * .05 && lum(bg) > .16) block.push(`${lum(bg).toFixed(2)} ${e.tagName}.${e.className}`);
    for (const k of ['TopLeft', 'TopRight', 'BottomLeft', 'BottomRight']) { const v = s[`border${k}Radius`]; if (v !== '50%' && !sizes.some((n) => Math.abs(parseFloat(v) - n) < .1)) corner.push(`${v} ${e.tagName}.${e.className}`); }
    if (e.tagName === 'IMG') { // a picture in a rounded box touches its edges and is cut by it
      const box = e.closest('.tile,.panel,.hero,.shot'); if (box) { const b = box.getBoundingClientRect(), w = parseFloat(getComputedStyle(box).borderLeftWidth); if (Math.abs(b.left + w - r.left) > 1 || Math.abs(b.right - w - r.right) > 1 || getComputedStyle(box).overflowX !== 'hidden' || s.borderTopLeftRadius !== '0px') loose.push(box.className); } }
  }
  return { text: [...new Set(text)], block: [...new Set(block)], corner: [...new Set(corner)], loose }; }"""
# Every project gets its colour from its name, so all of them have to be readable.
HUES = """() => { const out = []; const e = document.querySelector('.proj'), i = e.querySelector('i'); const cv = document.createElement('canvas').getContext('2d', { willReadFrequently: true });
  const rgb = (c) => { cv.fillStyle = c; cv.fillRect(0, 0, 1, 1); return [...cv.getImageData(0, 0, 1, 1).data].slice(0, 3); };
  const lum = (c) => { const f = c.map((v) => ((v /= 255) <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4)); return .2126 * f[0] + .7152 * f[1] + .0722 * f[2]; }, k = (a, b) => { a = lum(rgb(a)); b = lum(rgb(b)); return (Math.max(a, b) + .05) / (Math.min(a, b) + .05); };
  const root = getComputedStyle(document.documentElement);
  for (let h = 0; h < 360; h += 5) { e.style.setProperty('--h', h); const s = getComputedStyle(e), t = getComputedStyle(i); const m = Math.min(k(s.color, root.getPropertyValue('--soft')), k(s.color, root.getPropertyValue('--bg')), k(t.color, t.backgroundColor)); if (m < 4.5) out.push(h + ': ' + m.toFixed(2)); }
  return out; }"""

for i in api("GET", "items"): sys.exit("This board has tasks in it. Use an empty one.")
names = ["Recipe site", "Budget app", "Trail maps", "Photo app", "Garden diary"]
try:
    for k, n in enumerate(names):
        api("PUT", f"items/d{k}", {"state": "done", "project": n, "title": f"Finished task {k}", "summary": "What changed."}); api("PUT", f"items/d{k}/files/a.png", raw=png())
        api("PUT", f"items/w{k}", {"state": "building", "project": n, "title": f"Task being worked on {k}", "summary": "Checking it on a small phone", "session": f"S{k}"})
    api("PUT", "items/n0", {"state": "queued", "project": "Budget app", "title": "Export to a spreadsheet"})
    api("POST", "sessions", {"machine": {"id": "testmachine1", "name": "Laptop"}, "ended": [{"name": "Old one", "started": 1, "ended": 2}], "sessions": [{"name": f"S{k}", "project": "p", "busy": True, "started": 1, "chat": "session_01A"} for k in range(5)]})
    ask = {"state": "review", "silent": True, "project": "Recipe site", "title": "Merge the new search?", "summary": "People type two ingredients.", "options": ["Merge it", "Show me first"], "pick": 0, "why": "It passes.", "body": "See `search.js`.\n\n```\ncode\n```\n\n| a | b |\n|---|---|\n| 1 | 2 |\n\n![A picture](now.png)",
           "research": "Checked.", "facts": {"tests": "35 of 36 pass", "size": "3 files", "risk": "Slow on old phones"}, "shots": [{"file": "now.png", "kind": "now"}, {"file": "next.png", "kind": "proposed"}]}
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chromium-headless-shell")
        for scheme in ("dark", "light"):
            c = b.new_context(viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True, color_scheme=scheme); c.add_cookies([{"name": "board", "value": COOKIE, "url": BASE}]); g = c.new_page()
            def look(name):
                g.wait_for_timeout(150); m = g.evaluate(LOOK, SIZES)
                if OUT: g.screenshot(path=f"{OUT}/look-{name.replace(' ', '-')}-{scheme}.png")
                if scheme == "dark": check(f"dark, {name}: all text can be read", not m["text"], m["text"])
                check(f"{scheme}, {name}: corners from the set, pictures cut by their box", not m["corner"] and not m["loose"], (m["corner"], m["loose"]))
                if scheme == "dark": check(f"dark, {name}: no big bright block", not m["block"], m["block"])
            g.goto(BASE + "/")
            for n, v in enumerate(("tiles", "projects", "sessions")):
                g.evaluate("n => { const v = document.querySelector('.views'); v.scrollTo({ left: n * v.clientWidth, behavior: 'instant' }); }", n); look(v)
            g.goto(BASE + "/all"); scheme == "dark" and check("dark: every project colour can be read", not g.evaluate(HUES), g.evaluate(HUES)); g.reload(); g.evaluate("document.querySelector('.machines').open = true"); look("everything")
            api("PUT", "items/ask", ask); [api("PUT", f"items/ask/files/{f}.png", raw=png()) for f in ("now", "next")]
            g.goto(BASE + "/t/ask"); g.evaluate("document.querySelectorAll('details').forEach(d => d.open = true)"); look("question")
            g.locator(".opt.pick").tap(); g.wait_for_url("**/?sent=*"); g.goto(BASE + "/t/ask"); look("answered question"); api("DELETE", "items/ask")
            if scheme == "dark":
                g.goto(BASE + "/chat"); g.fill(".talk textarea", "Add a print button"); g.tap(".send"); g.wait_for_timeout(500)
                m = api("GET", "messages?after=0")[-1]["id"]; api("POST", "messages", {"text": "Started **Print button**. See [the page](https://example.com) and `print.css`.", "upto": m})
            g.goto(BASE + "/chat"); g.fill(".talk textarea", "Looks good"); look("chat")
            c.close()
        b.close()
finally:
    for i in api("GET", "items"): api("DELETE", "items/" + i["id"])
print("FAILED" if fails else "ALL PASS", fails)
sys.exit(bool(fails))
