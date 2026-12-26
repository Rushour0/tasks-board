"""All views of the home page start at the same line, right under the bar, and spare room is at the bottom. Any local board will do.
Usage: BASE=http://localhost:8799 uv run --with playwright==1.58.0 python test/top.py [screenshot folder]"""
import base64, hashlib, hmac, json, os, subprocess, sys, time
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE, ROOT = os.environ.get("BASE", "http://localhost:8799"), Path(__file__).resolve().parent.parent
COOKIE = hmac.new((Path.home() / ".config/review-board/view.key").read_text().strip().encode(), b"tasks-board-session-v1", hashlib.sha256).hexdigest()
OUT = sys.argv[1] if len(sys.argv) > 1 else None
LONG = "Make the weekly shopping list group everything by shop and aisle, merge the same ingredient from different recipes"
now, fails = time.time() * 1000, 0


def check(name, ok, more=""):
    global fails
    fails += not ok
    print("ok  " if ok else "FAIL", name, "" if ok else more)


def render(items, machines):
    code = "import {homePage} from './src/pages.js'; let s='';for await(const c of process.stdin)s+=c; const a=JSON.parse(s); console.log(homePage(a.items,{vapid:'',machines:a.machines,midnight:a.midnight}))"
    return subprocess.run(["node", "--input-type=module", "-e", code], input=json.dumps({"items": items, "machines": machines, "midnight": now - 36e5}), capture_output=True, text=True, cwd=ROOT, check=True).stdout


names = ["Recipe site", "Budget app", "Trail maps", "Photo app", "Garden diary", "Bike log", "Tea timer"]
def item(k, state, title, files=(), **more):
    return {"id": f"{state}{k}", "state": state, "title": f"{title} {k}", "project": names[k % 7], "session": f"S{k}", "summary": title, "files": list(files), "options": [], "history": [], "updated": now - k * 6e4, "created": now, "back": "", **more}
def laptop(n, online=True): return [{"name": "Laptop", "seen": now - 72e5, "online": online, "ended": [], "sessions": [{"name": f"S{k}", "project": "p", "busy": True, "chat": "", "started": 1} for k in range(n)]}]
work = lambda n, t="Show cooking time": [item(k, "building", t) for k in range(n)]
done = lambda n, *f: [item(k, "done", "Search by ingredient", f) for k in range(n)]
STATES = {"an empty board": ([], []), "nothing running": (done(2), laptop(0)), "nothing running, a picture": (done(3, "a.png"), laptop(0)), "laptop offline": (done(1), laptop(1, False)),
          "one running": (work(1) + done(1), laptop(1)), "one running, a picture": (work(1) + done(3, "a.png"), laptop(1)), "many": (work(7) + done(7, "a.png"), laptop(7)), "many, long titles": (work(7, LONG) + done(7), laptop(7))}
PIC = b'<svg xmlns="http://www.w3.org/2000/svg" width="40" height="80"><rect width="40" height="80" fill="#a0c896"/></svg>'
# The first line of the picture, between the bar and the dots, that is not background: what the eye sees, whatever the boxes say.
FIRST = """async ([shot, top, end, scale]) => { const i = new Image(); i.src = 'data:image/png;base64,' + shot; await i.decode(); const c = document.createElement('canvas'); c.width = i.width; c.height = i.height; const x = c.getContext('2d'); x.drawImage(i, 0, 0);
  const d = x.getImageData(0, 0, i.width, i.height).data, at = (px, y) => (y * i.width + px) * 4, y0 = Math.ceil(top * scale), bg = [...d.slice(at(2, y0), at(2, y0) + 3)];
  for (let y = y0; y < end * scale; y++) for (let px = 0; px < i.width; px++) { const p = at(px, y); if (Math.abs(d[p] - bg[0]) + Math.abs(d[p + 1] - bg[1]) + Math.abs(d[p + 2] - bg[2]) > 24) return y / scale - top; } return null; }"""
SPARE = """n => { const s = document.querySelector('.views').children[n], p = [...s.querySelectorAll('.panel')].find((e) => e.offsetParent); if (!p) return 0; const l = [...p.children].filter((e) => e.offsetParent).pop();
  return p.getBoundingClientRect().bottom - l.getBoundingClientRect().bottom; }"""

pages = {name: render(*a) for name, a in STATES.items()}
with sync_playwright() as p:
    b = p.chromium.launch(channel="chromium-headless-shell"); tool = b.new_page()
    for w, h in ((320, 568), (360, 640), (390, 844), (412, 915), (1280, 800)):
        c = b.new_context(viewport={"width": w, "height": h}, has_touch=w < 1000, is_mobile=w < 1000, device_scale_factor=2, service_workers="block", color_scheme="light" if w == 360 else "dark"); c.add_cookies([{"name": "board", "value": COOKIE, "url": BASE}]); g = c.new_page()
        shown = {}
        g.route(BASE + "/", lambda r: r.fulfill(content_type="text/html", body=shown["html"])); g.route("**/f/**", lambda r: r.fulfill(content_type="image/svg+xml", body=PIC))
        for name, html in pages.items():
            shown["html"] = html
            g.goto(BASE + "/"); starts, spare = [], []
            if "running" in name or "many" in name: assert g.locator(".panel").count(), "the made-up tasks are not on the page"
            top, end = g.evaluate("[document.querySelector('main>nav').getBoundingClientRect().bottom, document.querySelector('.dots').getBoundingClientRect().top]")
            for n in range(3):
                g.evaluate("n => { const v = document.querySelector('.views'); v.scrollTo({ left: n * v.clientWidth, behavior: 'instant' }); }", n); g.wait_for_timeout(60)
                shot = g.screenshot(path=f"{OUT}/top-{name.replace(' ', '-').replace(',', '')}-{w}-{n}.png" if OUT else None)
                starts.append(tool.evaluate(FIRST, [base64.b64encode(shot).decode(), top, end, 2])); spare.append(g.evaluate(SPARE, n))
            check(f"{w}x{h}, {name}: every view starts at the same line under the bar", None not in starts and max(starts) - min(starts) <= 1 and max(starts) <= 14, starts)
            check(f"{w}x{h}, {name}: no box is stretched over spare room", max(spare) <= 21, spare)
        c.close()
    b.close()
print("FAILED" if fails else "ALL PASS", fails)
sys.exit(bool(fails))
