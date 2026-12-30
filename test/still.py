"""Home, Tasks and Chat stay where they are: the same place and size on every page, whatever is marked, counted, open or scrolled.
Needs an empty local board. Usage: BASE=http://localhost:8799 uv run --with playwright==1.58.0 python test/still.py   (OUT=<folder> keeps pictures)"""
import glob, hashlib, hmac, json, os, time, urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE, CONF, OUT = os.environ.get("BASE", "http://localhost:8799"), Path.home() / ".config/review-board", os.environ.get("OUT")
PUB = (CONF / "publish.key").read_text().strip()
COOKIE = hmac.new((CONF / "view.key").read_text().strip().encode(), b"tasks-board-session-v1", hashlib.sha256).hexdigest()
exe = [f for f in glob.glob(os.path.expanduser("~/Library/Caches/ms-playwright/chromium_headless_shell-1208/*/*")) if os.path.basename(f) in ("chrome-headless-shell", "headless_shell")][0]
fails = 0
PLACE = """() => [...document.querySelectorAll('.tabbar a')].map((a) => { const n = a.querySelector('span'), r = a.getBoundingClientRect(), t = document.createRange(); t.selectNodeContents(n.firstChild); const w = t.getBoundingClientRect(), i = a.querySelector('.i').getBoundingClientRect();
  return { name: n.firstChild.data, box: [r.x, r.y, r.width, r.height], text: [w.y, w.height], mid: w.x + w.width / 2, icon: [i.x, i.y, i.width] }; })"""
OVER = """() => { const t = [...document.querySelectorAll('.tabbar a')].map((e) => e.getBoundingClientRect()), hits = [];
  for (const e of document.querySelectorAll('main>nav a, main>nav button, main>nav .left-line')) { if (!e.checkVisibility()) continue; const r = e.getBoundingClientRect(); for (const x of t) if (r.width && r.x < x.right + 8 && x.x < r.right + 8 && r.y < x.bottom - 1 && x.y < r.bottom - 1) hits.push(e.textContent.trim().slice(0, 40)); } return hits; }"""


def api(method, path, d=None):
    r = urllib.request.Request(BASE + "/api/" + path, method=method, data=d and json.dumps(d).encode(), headers={"authorization": "Bearer " + PUB})
    return json.loads(urllib.request.urlopen(r, timeout=20).read() or b"null")


def check(name, ok, more=""):
    global fails
    fails += not ok
    print("ok  " if ok else "FAIL", name, "" if ok else str(more)[:600])


def item(i, state, **k): api("PUT", "items/" + i, {"state": state, "project": "Garden", "title": "Task " + i, "summary": "s", "silent": True, **k})


def same(a, b):  # the marked name is bold, so its letters may differ: its middle may not on a phone, its start may not on a laptop
    flat = lambda t: [t["name"], *t["box"], *t["text"], *t["icon"]]
    return len(a) == len(b) == 3 and all(x == y if isinstance(x, str) else abs(x - y) < .6 for p, q in zip(a, b) for x, y in zip(flat(p), flat(q)))


with sync_playwright() as p:
    b = p.chromium.launch(executable_path=exe, ignore_default_args=["--hide-scrollbars"])  # a mouse and its scrollbars, as on a laptop that shows them
    limits = lambda: [{"kind": k, "of": "", "left": 46, "resets": int(time.time() * 1000) + 9e6} for k in ("session", "week")]
    usage = lambda: api("POST", "sessions", {"machine": {"id": "testmachine1", "name": "Laptop"}, "ended": [], "sessions": [], "usage": [{"account": a, "at": int(time.time() * 1000), "limits": limits()} for a in ("personal", "work")]})
    waiting = lambda n: [item(f"y{k}", "building", yes="Put it live") if k < n else api("DELETE", f"items/y{k}") for k in range(12)]
    try:
        [item(f"d{k}", "done") for k in range(40)]; item("t", "building", title="A task"); usage()
        for w, h, scheme in ((320, 568, "light"), (390, 844, "dark"), (699, 900, "dark"), (700, 900, "light"), (820, 1000, "dark"), (1024, 768, "light"), (1280, 800, "dark"), (1440, 900, "light"), (1920, 1080, "dark")):
            phone = w < 500; name = f"{w} {scheme}"
            c = b.new_context(viewport={"width": w, "height": h}, has_touch=phone, is_mobile=phone, color_scheme=scheme, service_workers="block")
            c.add_cookies([{"name": "board", "value": COOKIE, "url": BASE}, {"name": "layout", "value": "list", "url": BASE}]); g = c.new_page(); g.errs = []; g.on("pageerror", lambda e: g.errs.append(str(e))); first = None
            def look(what, shot=False):
                global fails
                m = g.evaluate(PLACE); hits = g.evaluate(OVER)
                check(f"{name}: {what}: the tabs are where they were", first is None or same(first, m), (first, m))
                check(f"{name}: {what}: nothing touches them", not hits and g.evaluate("document.documentElement.scrollWidth <= innerWidth"), hits)
                if OUT and shot: g.screenshot(path=f"{OUT}/still-{w}-{what.split(',')[0].replace(' ', '-').lower()}.png")
                return m
            for n in (0, 1, 12):
                waiting(n)
                for page, path in (("Home", "/"), ("Tasks", "/all"), ("Chat", "/chat")):
                    g.goto("about:blank"); g.goto(BASE + path); g.wait_for_timeout(350); m = look(f"{page}, {n} waiting", n == 1); first = first or m
                    check(f"{name}: {page}, {n} waiting: it is the marked one", g.locator(".tabbar [aria-current=page]").count() == 1 and g.locator(".tabbar [aria-current=page] span").first.inner_text().strip() == page)
            check(f"{name}: in this order, big enough", [t["name"] for t in first] == ["Home", "Tasks", "Chat"] and all(t["box"][3] >= 44 for t in first), first)
            item("q", "review", options=["Yes", "No"], pick=0, why="w", title="A question", body="long\n\n" * 60)
            for what, path, mark, backs in (("Home with a question", "/", "Home", 0), ("A question", "/t/q", "Tasks", 1), ("A task", "/t/t", "Tasks", 1), ("Usage", "/usage", None, 1), ("Checks", "/checks", None, 1)):
                g.goto("about:blank"); g.goto(BASE + path); g.wait_for_timeout(350); look(what, True)
                marked = g.locator(".tabbar [aria-current] span[data-name]").evaluate_all("(l) => l.map((e) => e.dataset.name)"); check(f"{name}: {what}: marks {mark}, {backs} Back", marked == ([mark] if mark else []) and g.locator("nav .back").count() == backs, marked)
                if w < 700: g.evaluate("scrollTo(0, document.documentElement.scrollHeight)"); g.wait_for_timeout(100); look(what + ", at its end"); low = g.evaluate("(() => { const bar = document.querySelector('.tabbar').getBoundingClientRect().top; return [...document.querySelectorAll('main a, main button, main summary, main textarea')].filter((e) => e.checkVisibility() && e.getBoundingClientRect().bottom > bar + 1).map((e) => e.outerHTML.slice(0, 90)); })()"); check(f"{name}: {what}: the bar covers nothing at the end", not low, low)
            api("DELETE", "items/q")
            g.goto(BASE + "/chat"); g.wait_for_timeout(300); waiting(0); g.evaluate("document.dispatchEvent(new Event('visibilitychange'))"); g.wait_for_timeout(1200)
            check(f"{name}: the count in an open Chat is gone", not g.locator("#needs").is_visible()); look("Chat, when the count goes")
            g.locator(".talk textarea").focus(); g.wait_for_timeout(150); m = g.evaluate(PLACE); check(f"{name}: writing in Chat moves no tab", same(first, m), (first, m))
            if w < 700: check(f"{name}: the bar is away while writing", not g.locator(".tabbar").is_visible())
            g.keyboard.type("Hello\nthere"); g.wait_for_timeout(100); m = g.evaluate(PLACE); check(f"{name}: nor does a longer text", same(first, m), (first, m))
            g.locator(".talk textarea").fill(""); g.evaluate("document.activeElement.blur()"); g.wait_for_timeout(450); look("Chat, after writing"); check(f"{name}: the tabs are back", g.locator(".tabbar").is_visible())
            g.goto(BASE + "/all"); g.wait_for_timeout(300)
            if w < 700: g.evaluate("scrollTo(0, 400)"); g.wait_for_timeout(100); look("Tasks, further down"); g.evaluate("scrollTo(0, 0)")
            g.locator(".lane .card[href='/t/t']").first.click(); g.locator(".peek.in").wait_for(); g.wait_for_timeout(300); m = g.evaluate(PLACE); check(f"{name}: the quick look moves no tab", same(first, m), (first, m))
            check(f"{name}: no errors", not g.errs, g.errs); c.close()
        c = b.new_context(viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True, service_workers="block"); c.add_cookies([{"name": "board", "value": COOKIE, "url": BASE}, {"name": "layout", "value": "list", "url": BASE}]); g = c.new_page()
        c.new_cdp_session(g).send("Emulation.setSafeAreaInsetsOverride", {"insets": {"top": 59, "bottom": 34}}); first = None
        for path in ("/", "/all", "/chat", "/t/t", "/usage"):
            g.goto("about:blank"); g.goto(BASE + path); g.wait_for_timeout(350); m = g.evaluate(PLACE); first = first or m
            check(f"installed, {path}: the same place, above the line of the phone", same(first, m) and m[0]["box"][1] + m[0]["box"][3] <= 844 - 34 + .5, m)
        c.close()
    finally:
        for i in ["t", "q", *[f"y{k}" for k in range(12)], *[f"d{k}" for k in range(40)]]: api("DELETE", "items/" + i)
        b.close()
print("FAILED" if fails else "ALL PASS", fails)
raise SystemExit(bool(fails))
