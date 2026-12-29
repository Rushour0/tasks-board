"""The quiet marks: the count in the bar with its list, the note above the box, the lines in Chat, the day line and the circles. Needs an empty local board.
Usage: BASE=http://localhost:8799 python3.14 test/marks.py [screenshot folder]"""
import hashlib, hmac, json, os, sys, time, urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE, CONF, OUT = os.environ.get("BASE", "http://localhost:8799"), Path.home() / ".config/review-board", sys.argv[1] if len(sys.argv) > 1 else None
assert "localhost" in BASE, "local board only"
KEY = (CONF / "publish.key").read_text().strip()
COOKIE = hmac.new((CONF / "view.key").read_text().strip().encode(), b"tasks-board-session-v1", hashlib.sha256).hexdigest()
fails, MIN = 0, 60_000


def check(name, ok, more=""):
    global fails
    fails += not ok
    print("ok  " if ok else "FAIL", name, "" if ok else more)


def api(method, path, d=None):
    q = urllib.request.Request(BASE + "/api/" + path, method=method, data=d and json.dumps(d).encode(), headers={"authorization": "Bearer " + KEY})
    return json.loads(urllib.request.urlopen(q, timeout=20).read() or b"null")


made = []
def task(i, state, title, project="Recipe site", session="", **k): made.append(i); api("PUT", "items/" + i, {"state": state, "title": title, "project": project, "session": session, **k})
def sessions(*busy, ended=()):
    now = time.time() * 1000
    api("POST", "sessions", {"machine": {"id": "testmachine1", "name": "Laptop"}, "ended": [{"name": n, "started": now - 3000 * MIN, "ended": now - m * MIN} for n, m in ended], "sessions": [{"name": n, "project": "p", "busy": True, "chat": "", "started": now - m * MIN} for n, m in busy]})


if api("GET", "items"): sys.exit("This board has tasks in it. Use an empty one.")
try:
    with sync_playwright() as p:
        b = p.chromium.launch()
        def phone(w=390, h=844, scheme="dark"):
            c = b.new_context(viewport={"width": w, "height": h}, has_touch=True, is_mobile=True, device_scale_factor=2, color_scheme=scheme, service_workers="block")
            c.add_cookies([{"name": "board", "value": COOKIE, "url": BASE}]); g = c.new_page(); g.errs = []; g.on("pageerror", lambda e: g.errs.append(str(e))); return g
        def shot(g, name):
            if OUT: g.screenshot(path=f"{OUT}/{name}.png")
        g = phone(); g.goto(BASE + "/"); g.wait_for_timeout(500)
        check("nothing happened: no count, no note, no day line", not g.locator("nav .count").is_visible() and not g.locator(".note").count() and not g.locator(".day").count())
        g.request.post(BASE + "/chat", form={"text": "Start the recipe work"}, headers={"Origin": BASE}, max_redirects=0)
        time.sleep(.05)
        task("a", "building", "Show <b>cooking</b> time", session="A"); task("b", "building", "Export a month", "Budget app", "B"); task("b", "done", "Export a month", "Budget app", "B")
        sessions(("A", 300), ("Tidy photos", 100), ended=[("Garden helper", 200), ("Long gone", 2000)])
        g.goto(BASE + "/"); g.wait_for_selector(".note"); note = g.locator(".note")
        check("a note names the newest, once", "Export a month" in note.inner_text() and "+1" in note.inner_text() and note.evaluate("e => { const o = e.querySelector('.one'); return o.scrollWidth <= o.clientWidth + 1; }"), note.inner_text())
        box, talk = note.bounding_box(), g.locator(".talk .own").bounding_box()
        check("it is above the box, on the screen, and lets taps through", box["y"] + box["height"] <= talk["y"] + 1 and box["x"] >= 0 and box["x"] + box["width"] <= 390 and note.evaluate("e => getComputedStyle(e).pointerEvents") == "none", (box, talk))
        g.wait_for_timeout(600); shot(g, "note"); g.wait_for_timeout(4000)
        check("it goes away by itself", not g.locator(".note").count())
        g.reload(); g.wait_for_timeout(700); check("and does not come back", not g.locator(".note").count())
        n = g.locator("nav .count")
        check("the count: one started, one ended in the last hour, and one that did both counts once", n.get_attribute("aria-label") == "1 started, 1 ended since you last looked" and n.inner_text().split() == ["1", "1"], (n.get_attribute("aria-label"), n.inner_text()))
        r = n.bounding_box(); check("it is big enough to tap and the page is not wider", r["height"] >= 44 and r["width"] >= 44 and g.evaluate("document.documentElement.scrollWidth - innerWidth") <= 0, r)
        check("the day line is there, inside the screen", g.locator(".day .rail i").count() >= 1 and g.locator(".day").is_visible())
        dim = lambda: g.evaluate("""() => { const rgb = (c) => { const x = Object.assign(document.createElement('canvas'), { width: 1, height: 1 }).getContext('2d'); x.fillStyle = c; x.fillRect(0, 0, 1, 1); return [...x.getImageData(0, 0, 1, 1).data].slice(0, 3); };
            const light = (c) => rgb(c).map((v) => v / 255).map((v) => v <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4).reduce((s, v, n) => s + v * [.2126, .7152, .0722][n], 0);
            const [a, b] = [getComputedStyle(document.querySelector('.day small')).color, getComputedStyle(document.querySelector('.fin')).backgroundColor].map(light).sort((x, y) => y - x); return (a + .05) / (b + .05); }""")
        for scheme in ("dark", "light"):
            g.emulate_media(color_scheme=scheme); check(f"{scheme}: its hours can be read", dim() >= 4.5, dim())
        g.emulate_media(color_scheme="dark")
        check("what started keeps its whole arrow", g.evaluate("[...document.querySelectorAll('.day i:not(.end) path')].every(p => getComputedStyle(p).stroke !== getComputedStyle(document.querySelector('.fin')).backgroundColor)"))
        marks = g.evaluate("[...document.querySelectorAll('.rail i')].map(e => e.getBoundingClientRect()).map(r => [r.left, r.right]).sort((a, b) => a[0] - b[0])")
        check("its marks do not touch and stay in the tile", all(x[1] <= y[0] + 1 for x, y in zip(marks, marks[1:])) and marks[0][0] >= 20 and marks[-1][1] <= 370, marks)
        shot(g, "home"); g.locator(".dots a").nth(1).tap(); g.wait_for_timeout(700)
        dots = g.evaluate("[...document.querySelectorAll('.circles label')].map(l => [l.control.value, l.querySelector('.dot')?.textContent ?? ''])")
        check("the circles say which project moved", dict(dots) == {"Recipe site": "1", "p": "", "Budget app": "1"}, dots); shot(g, "circles")
        n.tap(); s = g.locator("dialog.sheet"); text = s.inner_text()
        check("the list has both parts, and html stays text", "Started" in text and "Ended" in text and "Show <b>cooking</b> time" in text and "Garden helper" not in text, text); g.wait_for_timeout(200); shot(g, "list")
        r = s.bounding_box(); check("it sits at the bottom of the screen", abs(r["y"] + r["height"] - 844) <= 1 and r["height"] < 300 and r["width"] == 390, r)
        g.touchscreen.tap(200, 40); g.wait_for_timeout(200)
        check("a tap beside it closes it, and the count is gone", not s.is_visible() and not n.is_visible() and not g.locator(".circles .dot").count())
        g.reload(); g.wait_for_timeout(600); check("also after a reload", not n.is_visible())
        g.goto(BASE + "/chat"); g.wait_for_timeout(700)
        lines = g.locator("#log .ev").all_inner_texts()
        check("Chat has one line with how many, after the message they followed", [" ".join(l.split()) for l in lines] == ["2 started 1 ended"] and g.evaluate("document.querySelector('#log .msg').compareDocumentPosition(document.querySelector('#log .ev')) & 4") == 4, lines); shot(g, "chat")
        for k in range(5): task(f"m{k}", "done", f"Small job {k}")
        g.wait_for_timeout(100); g.reload(); g.wait_for_timeout(600); lines = g.locator("#log .ev").all_inner_texts()
        check("a busy stretch is one line with how many", [" ".join(l.split()) for l in lines] == ["2 started 6 ended"], lines)
        check("new ones count again", n.get_attribute("aria-label") == "0 started, 5 ended since you last looked", n.get_attribute("aria-label"))
        task("q", "review", "Which colour?", options=["Red", "Blue"], pick=0, why="w")
        for w, h in ((320, 568), (390, 844)):
            for path in ("/", "/all", "/chat", "/t/a"):
                f = phone(w, h, "light"); f.goto(BASE + path); f.wait_for_timeout(500)
                m = f.evaluate("({ wide: document.documentElement.scrollWidth - innerWidth, nav: [...document.querySelectorAll('main>nav a, main>nav button')].filter(e => e.checkVisibility()).map(e => e.getBoundingClientRect()).map(r => [r.left, r.right, r.top, r.height]) })")
                over = [1 for i, x in enumerate(m["nav"][:9]) for y in m["nav"][i + 1:9] if x[2] == y[2] and x[0] < y[1] - .5 and y[0] < x[1] - .5]
                check(f"{w}, {path}: the bar has room for the count", m["wide"] <= 0 and not over and f.locator("nav .count").is_visible() and f.locator("nav .count").bounding_box()["x"] + f.locator("nav .count").bounding_box()["width"] <= w and not f.errs, (m, f.errs))
                check(f"{w}, {path}: the bar is one line", f.locator("main>nav").first.bounding_box()["height"] <= 60, f.locator("main>nav").first.bounding_box())
                check(f"{w}, {path}: no note over a question", path != "/" or not f.locator(".note").count())
                f.context.close()
        api("DELETE", "items/q"); made.remove("q"); f = phone(320, 568); f.goto(BASE + "/"); f.wait_for_timeout(500)
        r = f.evaluate("(() => { const n = document.querySelector('main>nav'), l = n.querySelector('.left-line, .back')?.getBoundingClientRect() ?? { right: 0, height: 0 }, k = n.querySelector('.right').getBoundingClientRect(); return [n.getBoundingClientRect().height, l.right, k.left, k.right, l.height] })()")
        check("320, home with Notify me: one line, nothing touches", r[0] <= 56 and r[4] <= 46 and r[1] <= r[2] and r[3] <= 320, r); shot(f, "home-320"); f.context.close()
        check("the list is only for the signed-in", urllib.request.build_opener(type("N", (urllib.request.HTTPErrorProcessor,), {"http_response": lambda s, q, r: r})).open(BASE + "/marks").status == 401)
        check("no script errors", not g.errs, g.errs)
        b.close()
finally:
    for i in dict.fromkeys(made): api("DELETE", "items/" + i)
print("FAILED" if fails else "ALL PASS", fails)
sys.exit(bool(fails))
