"""Real finger swipes at phone size, against a local board only.
Usage: uv run --with playwright==1.58.0 python test/swipe.py [screenshot folder]"""
import glob, hashlib, hmac, json, os, sys, urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE, CONF = os.environ.get("BASE", "http://localhost:8799"), Path.home() / ".config/review-board"
PUB = (CONF / "publish.key").read_text().strip()
COOKIE = hmac.new((CONF / "view.key").read_text().strip().encode(), b"tasks-board-session-v1", hashlib.sha256).hexdigest()
exe = [f for f in glob.glob(os.path.expanduser("~/Library/Caches/ms-playwright/chromium_headless_shell-1208/*/*")) if os.path.basename(f) in ("chrome-headless-shell", "headless_shell")][0]
fails = 0


def api(method, path, d=None):
    r = urllib.request.Request(BASE + "/api/items" + path, method=method, data=d and json.dumps(d).encode(), headers={"authorization": "Bearer " + PUB})
    return json.loads(urllib.request.urlopen(r, timeout=20).read() or b"null")


def check(name, ok):
    global fails
    fails += not ok
    print("ok  " if ok else "FAIL", name)


ids = [f"swipe-{os.getpid()}-{n}" for n in "abc"]
wide = "| " + " | ".join("column" + str(n) for n in range(14)) + " |\n|" + "---|" * 14 + "\n| " + " | ".join("valuevalue" for _ in range(14)) + " |"
for i in ids:
    api("PUT", "/" + i, {"state": "review", "title": "Question " + i[-1], "summary": "S", "project": "Swipe test", "session": "t", "options": ["Yes", "No"], "pick": 0, "why": "w", "body": wide})
try:
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=exe)
        for w, h in ((360, 640), (390, 844), (430, 932)):
            c = b.new_context(viewport={"width": w, "height": h}, has_touch=True, is_mobile=True, device_scale_factor=2)
            c.set_default_timeout(8000)
            c.add_cookies([{"name": "board", "value": COOKIE, "url": BASE}])
            g, errs = c.new_page(), []
            g.on("pageerror", lambda e: errs.append(str(e)))
            x = c.new_cdp_session(g)

            def swipe(x0, y0, dx, dy=0, hold=None, up=True):
                touch = lambda t, *a: x.send("Input.dispatchTouchEvent", {"type": t, "touchPoints": [{"x": a[0], "y": a[1]}] if a else []})
                touch("touchStart", x0, y0)
                for n in range(1, 11):
                    touch("touchMove", x0 + dx * n / 10, y0 + dy * n / 10)
                    g.wait_for_timeout(30)
                if hold: g.screenshot(path=hold)
                if up: touch("touchEnd")
                g.wait_for_timeout(700)

            at = lambda: g.url.rsplit("/", 1)[-1]
            mid = lambda s: (lambda r: (r["x"] + r["width"] / 2, r["y"] + r["height"] / 2))(g.locator(s).first.bounding_box())
            go = lambda i: (g.goto(f"{BASE}/t/{i}"), g.wait_for_timeout(150))
            a, m, z = ids
            go("" + a); go(m)
            g.locator(".alt>summary").tap(); g.fill("textarea[name=note]", "half typed"); g.evaluate("document.activeElement.blur()")
            shot = f"{sys.argv[1]}/swipe-{w}.png" if len(sys.argv) > 1 else None
            _, y = mid(".opt.pick")
            swipe(w - 60, y, -(w * .6), hold=shot)
            check(f"{w}: left goes to the next one, starting on an answer button", at() == z)
            swipe(60, y, w * .6)
            check(f"{w}: right comes back", at() == m)
            check(f"{w}: the half-typed note is still there", g.input_value("textarea[name=note]") == "half typed")
            g.fill("textarea[name=note]", "")
            _, y1 = mid("h1")
            swipe(w - 60, y1, -40)
            check(f"{w}: a small nudge stays", at() == m and g.evaluate("getComputedStyle(document.querySelector('main')).transform") in ("none", "matrix(1, 0, 0, 1, 0, 0)"))
            swipe(w / 2, h * .7, -30, -200)
            check(f"{w}: scrolling up stays", at() == m)
            swipe(6, y1, w * .7)
            check(f"{w}: the edge is left to the phone", at() == m)
            swipe(w - 60, mid("textarea[name=note]")[1], -(w * .6))
            check(f"{w}: swiping in the text box stays", at() == m)
            g.evaluate("document.activeElement.blur()"); g.keyboard.press("Escape"); g.click("summary"); g.wait_for_timeout(200); g.locator(".body table").scroll_into_view_if_needed()
            bx = g.locator(".body table").evaluate("t=>{let e=t;while(e.scrollWidth<=e.clientWidth+1||!/auto|scroll/.test(getComputedStyle(e).overflowX))e=e.parentElement;window.S=e;const r=e.getBoundingClientRect();return [r.x+r.width-40,r.y+20]}")
            swipe(bx[0], bx[1], -(w * .5))
            check(f"{w}: a wide table scrolls instead", at() == m and g.evaluate("window.S.scrollLeft") > 20)
            go(z)
            last = g.locator(".from").get_attribute("data-next")
            if not last:
                swipe(w - 60, mid("h1")[1], -(w * .6))
                check(f"{w}: the last one stays put", at() == z)
            check(f"{w}: no script errors", not errs)
            c.close()
    check("no swipe answered anything", all(api("GET", "/" + i)["state"] == "review" and api("GET", "/" + i)["answer"] is None for i in ids))
finally:
    for i in ids: api("DELETE", "/" + i)
print("FAILED" if fails else "ALL PASS", fails)
sys.exit(bool(fails))
