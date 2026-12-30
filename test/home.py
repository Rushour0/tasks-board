"""The home page when nothing needs an answer: tiles first, projects and sessions a swipe away. Needs an empty local board.
Usage: BASE=http://localhost:8799 uv run --with playwright==1.58.0 python test/home.py [screenshot folder]"""
import glob, hashlib, hmac, json, os, re, struct, subprocess, sys, time, urllib.request, zlib
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE, CONF, ROOT = os.environ.get("BASE", "http://localhost:8799"), Path.home() / ".config/review-board", Path(__file__).resolve().parent.parent
PUB = (CONF / "publish.key").read_text().strip()
COOKIE = hmac.new((CONF / "view.key").read_text().strip().encode(), b"tasks-board-session-v1", hashlib.sha256).hexdigest()
exe = [f for f in glob.glob(os.path.expanduser("~/Library/Caches/ms-playwright/chromium_headless_shell-1208/*/*")) if os.path.basename(f) in ("chrome-headless-shell", "headless_shell")][0]
OUT = sys.argv[1] if len(sys.argv) > 1 else None
LONG = "Make the weekly shopping list group everything by shop and aisle, merge the same ingredient from different recipes, and keep what is ticked"
fails = 0


def api(method, path, d=None, raw=None):
    r = urllib.request.Request(BASE + "/api/" + path, method=method, data=raw or (d and json.dumps(d).encode()), headers={"authorization": "Bearer " + PUB})
    return json.loads(urllib.request.urlopen(r, timeout=20).read() or b"null")


def check(name, ok, more=""):
    global fails
    fails += not ok
    print("ok  " if ok else "FAIL", name, "" if ok else more)


made = []
def item(i, state, project, title, session="", summary="", **k):
    made.append(i); api("PUT", "items/" + i, {"state": state, "project": project, "title": title, "summary": summary, "session": session, **k}); time.sleep(.01)
def sessions(*s): api("POST", "sessions", {"machine": {"id": "testmachine1", "name": "Laptop"}, "ended": [], "sessions": [{"name": n, "project": "folder", "busy": b, "started": 1, "chat": c} for n, b, c in s]})
def png(rgb, w=40, h=80):
    part = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
    return b"\x89PNG\r\n\x1a\n" + part(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + part(b"IDAT", zlib.compress((b"\0" + bytes(rgb) * w) * h)) + part(b"IEND", b"")


# States a running board cannot be put in quickly: straight from the page's own function.
def render(items, machines):
    code = "import {homePage} from './src/pages.js'; let s='';for await(const c of process.stdin)s+=c; const a=JSON.parse(s); console.log(homePage(a.items,{vapid:'x',machines:a.machines,midnight:a.midnight}))"
    r = subprocess.run(["node", "--input-type=module", "-e", code], input=json.dumps({"items": items, "machines": machines, "midnight": now - 3600_000}), capture_output=True, text=True, cwd=ROOT)
    return r.stdout or r.stderr
now = time.time() * 1000
fake = lambda i, state, updated, **k: {"id": i, "state": state, "title": i, "project": "Photo app", "session": "s", "summary": "", "files": [], "options": [], "history": [], "updated": updated, "created": updated, "back": "", **k}
machine = lambda online, *s: {"name": "Laptop", "seen": now - 7200_000, "online": online, "ended": [], "sessions": [{"name": n, "project": "p", "busy": True, "chat": "", "started": 1} for n in s]}
p_ = render([fake("Old", "done", now - 7200_000), fake("New", "done", now - 60_000)], [machine(True)])
check("only what finished since midnight is counted", "<b>1</b><small>finished today" in p_, p_[-900:])
check("no busy session says so", "Nothing running" in p_)
p_ = render([fake("Stuck", "building", now)], [machine(False, "s")])
check("a laptop that is off is not shown as working", "Laptop offline" in p_ and "2 h ago" in p_ and "1 session working" not in p_)
p_ = render([fake("First", "building", now - 9000), fake("Second", "building", now), fake("Forgotten", "building", now - 3 * 86400_000, session="t")], [])
check("without a sessions list, the newest task of each session from the last day counts", "1 session working" in p_ and "Second" in p_ and "First" not in p_ and "Forgotten" not in p_)
check("an empty board still has its box", 'class="talk"' in render([], []))

if api("GET", "items"): sys.exit("This board has tasks in it. Use an empty one.")
try:
    item("d3", "done", "Garden diary", "Watering list", summary="Only what needs water.")
    item("d2", "done", "Recipe site", "Search by ingredient"); api("PUT", "items/d2/files/a.png", raw=png((240, 200, 150)))
    item("d1", "done", "Trail maps", "Save a trail"); api("PUT", "items/d1/files/a.png", raw=png((160, 200, 150))); api("PUT", "items/d1/files/clip.mp4", raw=b"0" * 50)
    item("w0", "building", "Recipe site", "An older task of the same session", "Recipes")
    item("w9", "building", "Photo app", "A task whose session stopped", "Photos")
    item("w2", "building", "Budget app", "Export a month", "Budget", "Writing the file now")
    item("w1", "building", "Recipe site", "Show <b>cooking</b> time", "Recipes", "Checking the cards")
    sessions(("Recipes", True, ""), ("Budget", True, ""), ("Photos", False, ""), ("Side job", True, "session_01A"))
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=exe)
        for w, h in ((390, 844), (320, 640)):
            c = b.new_context(viewport={"width": w, "height": h}, has_touch=True, is_mobile=True, device_scale_factor=2); c.add_cookies([{"name": "board", "value": COOKIE, "url": BASE}, {"name": "layout", "value": "list", "url": BASE}])
            g = c.new_page(); errs = []; g.on("pageerror", lambda e: errs.append(str(e))); t = c.new_cdp_session(g)
            def swipe(dx, y=None):
                y = y or h * .6; x = w / 2 - dx / 2
                t.send("Input.synthesizeScrollGesture", {"x": x, "y": y, "xDistance": dx, "yDistance": 0, "speed": 1600, "gestureSourceType": "touch"}); g.wait_for_timeout(500)
            view = lambda: g.evaluate("(()=>{const v=document.querySelector('.views');return v.children[Math.round(v.scrollLeft/v.clientWidth)].id})()")
            on = lambda: g.evaluate("[...document.querySelectorAll('.dots a')].findIndex(a=>a.getAttribute('aria-current')==='true')")
            text = lambda s: g.locator(s).inner_text()
            g.goto(BASE + "/"); g.wait_for_timeout(300)
            check(f"{w}: opens on the tiles", (view(), on()) == ("tiles", 0), (view(), on()))
            work = text(".tiles .work")
            check(f"{w}: counts busy sessions, not tasks that say Working", "3 sessions working" in work and "stopped" not in work, work)
            check(f"{w}: a session shows its newest task, and html stays text", "Show <b>cooking</b> time" in work and "older task" not in work, work)
            check(f"{w}: a busy session without a task shows its name and opens its chat", "Side job" in work and g.locator(".tiles .work a", has_text="Side job").get_attribute("href") == "https://claude.ai/code/session_01A")
            check(f"{w}: what runs and what finished have a box each, and no pictures in them", g.locator(".tiles .work").count() == g.locator(".tiles .grid>.fin").count() == 1 and not g.locator(".tiles img").count())
            n = int(re.match(r"\d+", text(".tiles .work h2"))[0]); more = g.locator(".tiles .work .more-of"); check(f"{w}: the number in the title is the rows and the ones left out", n == g.locator(".tiles .work [data-row]:not([hidden])").count() + (int(more.inner_text().split()[0]) if more.is_visible() else 0), (n, text(".tiles .work")))
            check(f"{w}: the newest finished picture, never a video, is with the sessions", g.locator(".sessions .hero img").get_attribute("src") == "/f/d1/a.png" and g.locator(".sessions .hero").get_attribute("href") == "/t/d1")
            check(f"{w}: what finished today", "3\nfinished today" in text(".tiles .fin"), text(".tiles .fin"))
            if OUT: g.screenshot(path=f"{OUT}/home-tiles-{w}.png")
            swipe(-w * .7); check(f"{w}: a swipe goes to the projects", (view(), on()) == ("projects", 1), (view(), on()))
            shown = lambda: g.evaluate("[...document.querySelectorAll('.panel')].filter(e=>e.offsetParent).map(e=>e.innerText).join('|')")
            check(f"{w}: one project at a time, a working one first", "Show <b>cooking</b> time" in shown() and "Export" not in shown() and "|" not in shown(), shown())
            g.locator(".circles label", has_text="Budget app").tap(); check(f"{w}: a tap on a circle shows that project", "Export a month" in shown() and "cooking" not in shown() and g.url == BASE + "/", shown())
            if OUT: g.screenshot(path=f"{OUT}/home-projects-{w}.png")
            g.reload(); g.wait_for_timeout(300)
            check(f"{w}: the page's own refresh keeps the view and the project", (view(), on()) == ("projects", 1) and "Export a month" in shown(), (view(), shown()))
            swipe(-w * .7); check(f"{w}: another swipe goes to the sessions", (view(), on()) == ("sessions", 2), (view(), on()))
            rows = text(".sessions")
            check(f"{w}: each with its note", "Checking the cards" in rows and "Writing the file now" in rows and "No task on the board yet" in rows, rows)
            check(f"{w}: the picture is not listed twice", g.locator(".sessions a[href='/t/d1']").count() == 1 and g.locator(".sessions a[href='/t/d2']").count() == 1)
            if OUT: g.screenshot(path=f"{OUT}/home-sessions-{w}.png")
            swipe(w * .7); check(f"{w}: and back", view() == "projects", view())
            g.locator(".dots a").first.tap(); g.wait_for_timeout(700); check(f"{w}: a dot goes there too", (view(), on()) == ("tiles", 0), (view(), on()))
            n = c.new_page(); n.goto(BASE + "/"); n.wait_for_timeout(300)
            check(f"{w}: opened fresh, it starts on the tiles", n.evaluate("document.querySelector('.views').scrollLeft") == 0); n.close()
            g.locator(".tiles .fin").tap(); g.wait_for_timeout(700); check(f"{w}: what finished opens the Done list", g.url.endswith("/all#lane3") and g.locator("#lane3 h2").is_visible() and g.locator("#lane3 h2").bounding_box()["y"] < h - 60, (g.url, g.locator("#lane3 h2").bounding_box())); g.goto(BASE + "/"); g.wait_for_timeout(300)
            box = g.locator(".talk textarea").bounding_box(); check(f"{w}: the box is on the screen", box["y"] + box["height"] <= h, box)
            check(f"{w}: no script errors", not errs, errs)
            c.close()
        c = b.new_context(viewport={"width": 320, "height": 640}, has_touch=True, is_mobile=True); c.add_cookies([{"name": "board", "value": COOKIE, "url": BASE}, {"name": "layout", "value": "list", "url": BASE}]); g = c.new_page()
        for i in range(6): item(f"many{i}", "building", f"Project number {i}", f"{i} {LONG}", f"Many {i}", LONG)
        sessions(*[(f"Many {i}", True, "") for i in range(6)]); item("d0", "done", "Trail maps", LONG, summary=LONG)
        g.goto(BASE + "/"); g.wait_for_timeout(300)
        wide = g.evaluate("[document.documentElement,...document.querySelectorAll('.views>section')].map(e=>e.scrollWidth-e.clientWidth)")
        check("a busy day with long titles fits the width", max(wide) <= 0, wide)
        box = g.locator(".talk textarea").bounding_box(); check("and leaves the box on the screen", box["y"] + box["height"] <= 640, box)
        check("the rest of a long list is one line", "2 more" in g.locator(".tiles .work").inner_text(), g.locator(".tiles .work").inner_text())
        item("later", "review", "Garden diary", "Send reminders?", options=["Yes", "No"], pick=0, why="w")
        g.goto(BASE + "/"); check("an open question still takes the page", g.locator("h1").inner_text() == "Send reminders?" and not g.locator(".views").count())
        g.locator("summary", has_text="Remind me later").tap(); g.locator("button[value=morning]").tap(); g.wait_for_timeout(500); g.goto(BASE + "/")
        check("one set for later has a row of its own", "09:00" in g.locator(".tiles .set").inner_text() and g.locator(".tiles .set").get_attribute("href") == "/t/later")
        b.close()
finally:
    for i in made: api("DELETE", "items/" + i)
print("FAILED" if fails else "ALL PASS", fails)
sys.exit(bool(fails))
