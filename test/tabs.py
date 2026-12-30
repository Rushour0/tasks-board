"""Home, Tasks and Chat: a bar at the bottom of a phone, a row at the top of a laptop, on a question and a task too. Needs an empty local board.
Usage: BASE=http://localhost:8799 uv run --with playwright==1.58.0 python test/tabs.py   (OUT=<folder> keeps pictures)"""
import glob, hashlib, hmac, json, os, time, urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE, CONF, OUT = os.environ.get("BASE", "http://localhost:8799"), Path.home() / ".config/review-board", os.environ.get("OUT")
PUB = (CONF / "publish.key").read_text().strip()
COOKIE = hmac.new((CONF / "view.key").read_text().strip().encode(), b"tasks-board-session-v1", hashlib.sha256).hexdigest()
exe = [f for f in glob.glob(os.path.expanduser("~/Library/Caches/ms-playwright/chromium_headless_shell-1208/*/*")) if os.path.basename(f) in ("chrome-headless-shell", "headless_shell")][0]
fails = 0


def api(method, path, d=None):
    r = urllib.request.Request(BASE + "/api/" + path, method=method, data=d and json.dumps(d).encode(), headers={"authorization": "Bearer " + PUB})
    return json.loads(urllib.request.urlopen(r, timeout=20).read() or b"null")


def check(name, ok, more=""):
    global fails
    fails += not ok
    print("ok  " if ok else "FAIL", name, "" if ok else str(more)[:500])


def item(i, state, **k): api("PUT", "items/" + i, {"state": state, "project": "Garden", "title": "Task " + i, "summary": "s", "silent": True, **k})


with sync_playwright() as p:
    b = p.chromium.launch(executable_path=exe)
    def page(w=390, h=844, scheme="dark", js=True):
        c = b.new_context(viewport={"width": w, "height": h}, has_touch=w < 700, is_mobile=w < 700, color_scheme=scheme, service_workers="block", java_script_enabled=js)
        c.add_cookies([{"name": "board", "value": COOKIE, "url": BASE}]); g = c.new_page(); g.errs = []; g.on("pageerror", lambda e: g.errs.append(str(e))); return g
    def go(g, path): g.goto("about:blank"); g.goto(BASE + path); g.wait_for_timeout(250)
    tabs = lambda g: g.locator(".tabbar a")
    names = lambda g: [t.split()[0] for t in tabs(g).all_inner_texts()]
    badge = lambda g: g.locator("#needs").inner_text().split()[0] if g.locator("#needs").is_visible() else ""
    try:
        item("q", "review", options=["Yes", "No"], pick=0, why="w", title="A question"); item("y", "building", yes="Put it live")
        item("t", "building"); [item(f"d{k}", "done") for k in range(30)]
        api("POST", "sessions", {"machine": {"id": "testmachine1", "name": "Laptop"}, "ended": [], "sessions": [], "usage": [{"account": "personal", "at": int(time.time() * 1000), "limits": [{"kind": "week", "of": "", "left": 46, "resets": int(time.time() * 1000) + 86400_000}]}]})
        for w, h, scheme in ((320, 568, "light"), (390, 844, "dark")):
            g = page(w, h, scheme); name = f"{w} {scheme}"
            for path, here in (("/all", "Tasks"), ("/chat", "Chat")):
                go(g, path); boxes = [t.bounding_box() for t in tabs(g).all()]
                check(f"{name} {path}: three places at the bottom, big enough", names(g) == ["Home", "Tasks", "Chat"] and all(r["height"] >= 44 and r["width"] >= 44 and r["y"] + r["height"] <= h + 1 and r["y"] > h - 70 for r in boxes), (names(g), boxes))
                check(f"{name} {path}: the current one is marked", g.locator(".tabbar [aria-current=page] span").first.inner_text() == here)
                check(f"{name} {path}: the count on Tasks is what needs you", badge(g) == "2", badge(g))
                check(f"{name} {path}: no Back, Everything or Chat link at the top", not g.locator("nav .back, nav .go").count() and g.locator("nav a[href='/all']").count() == 1)
                top = g.locator("nav .left-line").bounding_box(); check(f"{name} {path}: the usage text is at the top left", top["x"] <= 24 and top["y"] < 80, top)
                check(f"{name} {path}: nothing goes sideways", g.evaluate("document.documentElement.scrollWidth <= innerWidth"))
                g.evaluate("scrollTo(0, document.documentElement.scrollHeight)"); g.wait_for_timeout(100)
                low = g.evaluate("(() => { const bar = document.querySelector('.tabbar').getBoundingClientRect().top; return [...document.querySelectorAll('main a, main button, main summary, main textarea')].filter((e) => e.checkVisibility() && !e.closest('.tabbar')).map((e) => e.getBoundingClientRect().bottom - bar).filter((n) => n > 1 && n < 200); })()")
                check(f"{name} {path}: nothing is under the bar at the end", not low, low)
                if OUT: g.screenshot(path=f"{OUT}/tabs-{w}{path.replace('/', '-')}.png")
            go(g, "/chat"); g.locator(".talk textarea").tap(); g.wait_for_timeout(100)
            r = g.locator(".talk textarea").bounding_box(); check(f"{name}: while writing the bar is away and the box is at the bottom", not g.locator(".tabbar").is_visible() and r["y"] + r["height"] > h - 30, r)
            g.evaluate("document.activeElement.blur()"); g.wait_for_timeout(500); r = g.locator(".talk .own").bounding_box()
            check(f"{name}: after that it is back, with the box just above it", g.locator(".tabbar").is_visible() and r["y"] + r["height"] <= g.locator(".tabbar").bounding_box()["y"], r)
            for path in ("/t/q", "/t/t"):
                go(g, path)
                check(f"{name} {path}: Back and the counts at the top, the bar at the bottom with Tasks marked", names(g) == ["Home", "Tasks", "Chat"] and g.locator(".tabbar [aria-current=true] span").first.inner_text() == "Tasks" and not g.locator("nav .go, nav .left-line").count() and g.locator("nav .back").count() == 1)
                check(f"{name} {path}: the offer of popups keeps its place", g.locator(".offer #bell").count() == 1 and g.locator("#bell-help").count() == 1)
            check(f"{name}: no errors", not g.errs, g.errs); g.context.close()
        api("DELETE", "items/q"); g = page(); go(g, "/")
        check("home: the bar, the box above it, and nothing scrolls", names(g) == ["Home", "Tasks", "Chat"] and g.locator(".talk .own").bounding_box()["y"] + 52 <= g.locator(".tabbar").bounding_box()["y"] and g.evaluate("document.documentElement.scrollHeight <= innerHeight + 1") and badge(g) == "1")
        if OUT: g.screenshot(path=f"{OUT}/tabs-home.png")
        tabs(g).nth(1).tap(); g.wait_for_url("**/all"); tabs(g).nth(2).tap(); g.wait_for_url("**/chat"); tabs(g).nth(0).tap(); g.wait_for_url(BASE + "/"); check("the three lead to their pages", True)
        go(g, "/chat"); api("PUT", "items/q2", {"state": "review", "title": "New one", "options": ["Yes"], "silent": True}); g.evaluate("document.dispatchEvent(new Event('visibilitychange'))"); g.wait_for_timeout(1200)
        check("the count in an open Chat keeps up", badge(g) == "2", badge(g))
        n = page(js=False); n.goto(BASE + "/all"); tabs(n).nth(2).click(); n.wait_for_url("**/chat"); check("no scripts: the bar still leads there", True)
        k = page(1280, 800); go(k, "/all")
        r = [t.bounding_box() for t in tabs(k).all()]
        check("laptop: a row at the top, no bottom bar", all(x["y"] < 60 and x["height"] >= 44 for x in r) and not k.locator(".tabbar .i").first.is_visible(), r)
        check("laptop: only their names, the keys are for a screen reader", [t.inner_text().strip() for t in tabs(k).all()] and not k.locator("kbd:visible").count() and [t.get_attribute("aria-keyshortcuts") for t in tabs(k).all()] == ["H", "T E", "C"])
        if OUT: k.screenshot(path=f"{OUT}/tabs-laptop.png")
        k.keyboard.press("Escape"); k.wait_for_url(BASE + "/"); check("laptop: Esc on Tasks goes home", True)
        go(k, "/chat"); k.keyboard.press("Escape"); k.wait_for_url(BASE + "/"); check("laptop: and on Chat", True)
        check("no errors on the way", not (g.errs + k.errs), g.errs + k.errs)
    finally:
        for i in ["q", "q2", "y", "t", *[f"d{k}" for k in range(30)]]: api("DELETE", "items/" + i)
        b.close()
print("FAILED" if fails else "ALL PASS", fails)
raise SystemExit(bool(fails))
