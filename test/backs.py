"""One way back on every page that has it: same words, same place, same look. Tasks and Chat have the bar with Home instead. Use a local board only.
Usage: BASE=http://localhost:8799 python3.14 test/backs.py [screenshot folder]"""
import hashlib, hmac, json, os, sys, time, urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE, CONF = os.environ.get("BASE", "http://localhost:8799"), Path.home() / ".config/review-board"
assert "localhost" in BASE, "local board only"
PUB = (CONF / "publish.key").read_text().strip()
COOKIE = hmac.new((CONF / "view.key").read_text().strip().encode(), b"tasks-board-session-v1", hashlib.sha256).hexdigest()
OUT = sys.argv[1] if len(sys.argv) > 1 else ""
fails = 0


def api(method, path, d=None):
    r = urllib.request.Request(BASE + "/api/items" + path, method=method, data=d and json.dumps(d).encode(), headers={"authorization": "Bearer " + PUB})
    return json.loads(urllib.request.urlopen(r, timeout=20).read() or b"null")


def check(name, ok, more=""):
    global fails
    fails += not ok
    print("ok  " if ok else "FAIL", name, "" if ok else more)


ids = [f"backs-{os.getpid()}-{n}" for n in "abc"]
base = {"summary": "S", "project": "Back test", "session": "t"}
for i in ids[:2]:
    api("PUT", "/" + i, {**base, "state": "review", "title": "Question " + i[-1], "options": ["Yes", "No"], "pick": 0, "why": "w"})
api("PUT", "/" + ids[2], {**base, "state": "building", "title": "Being built"})
def report(usage): urllib.request.urlopen(urllib.request.Request(BASE + "/api/sessions", method="POST", data=json.dumps({"machine": {"id": "aaaaaaaaaaaa", "name": "Laptop"}, "sessions": [], "ended": [], "usage": usage}).encode(), headers={"authorization": "Bearer " + PUB}), timeout=20)
NOW = int(time.time() * 1000); report([{"account": "personal", "at": NOW, "limits": [{"kind": "week", "of": "", "left": 60, "resets": NOW + 86400_000}]}])
PAGES = {"question": ("/t/" + ids[0], "/all"), "task": ("/t/" + ids[2], "/"), "usage": ("/usage", "/")}
HOME = "() => [document.querySelectorAll('nav .back').length, [...document.querySelectorAll('.tabbar a[href=\"/\"]')].filter((a) => a.checkVisibility() && a.getBoundingClientRect().height >= 44).length]"
LOOK = """() => { const l = document.querySelectorAll('nav .back'), a = l[0]; if (l.length !== 1) return { n: l.length };
  const r = a.getBoundingClientRect(), s = getComputedStyle(a), i = a.querySelector('svg').getBoundingClientRect();
  return { text: a.innerText.replace(/\s*Esc$/, '').trim(), href: a.getAttribute('href'), x: Math.round(r.left), h: Math.round(r.height), mid: Math.round(r.top + r.height / 2 + scrollY),
    look: [getComputedStyle(a, '::before').backgroundColor, s.color, s.fontSize, s.fontWeight, Math.round(i.width)].join(' '), wide: document.documentElement.scrollWidth - innerWidth }; }"""
try:
    with sync_playwright() as p:
        b = p.chromium.launch()
        for name, (w, h), scheme in (("phone", (390, 844), "dark"), ("small phone", (320, 568), "light"), ("laptop", (1280, 800), "light")):
            c = b.new_context(viewport={"width": w, "height": h}, color_scheme=scheme, device_scale_factor=2, has_touch=w < 700, is_mobile=w < 700, service_workers="block")
            c.add_cookies([{"name": "board", "value": COOKIE, "url": BASE}])
            g, seen = c.new_page(), {}
            for k, (path, to) in PAGES.items():
                g.goto(BASE + path, wait_until="domcontentloaded"); g.evaluate("sessionStorage.clear()"); g.reload()
                g.evaluate("scrollTo(0, 0)")
                r = seen[k] = g.evaluate(LOOK)
                check(f"{name}, {k}: one Back, to the right page, easy to tap", r.get("text") == "Back" and r["href"] == to and r["h"] >= 44 and r["wide"] <= 0, r)
                if OUT:
                    g.screenshot(path=f"{OUT}/back-{name.replace(' ', '-')}-{k}.png")
            for k in ("/all", "/chat"):
                g.goto(BASE + k, wait_until="domcontentloaded"); r = g.evaluate(HOME)
                check(f"{name}, {k}: no Back, one Home to tap", r == [0, 1], r)
            g.evaluate("sessionStorage.clear()")  # or a question would go back to Chat, seen last
            check(f"{name}: the same look on every page", len({r.get("look") for r in seen.values()}) == 1, seen)
            check(f"{name}: the same height on every page", max(r["mid"] for r in seen.values()) - min(r["mid"] for r in seen.values()) <= 2, {k: r["mid"] for k, r in seen.items()})
            narrow = {k: r["x"] for k, r in seen.items()}
            check(f"{name}: the same edge on every page", len(set(narrow.values())) == 1, narrow)
            g.goto(BASE + PAGES["question"][0]); g.click("nav .back"); g.wait_for_url(BASE + "/all")
            check(f"{name}: Back from a question opens the list", True)
            go = lambda path: (g.goto(BASE + path), g.wait_for_timeout(250))
            to = lambda: g.locator("nav .back").get_attribute("href")
            for start in ("/chat", "/all", "/all?project=Back%20test"):
                go(start); go(PAGES["task"][0]); check(f"{name}: a task opened from {start} goes back there", to() == start, to())
                go(PAGES["question"][0]); check(f"{name}: a question too", to() == start, to())
            g.click("nav .back"); g.wait_for_url("**/all?project=Back%20test"); g.click(".tabbar a[href='/']"); g.wait_for_url(BASE + "/"); check(f"{name}: and from the list Home goes home", True)
            go("/"); go(PAGES["question"][0]); check(f"{name}: from home, a question goes to the list, not to itself", to() == "/all", to())
            go("/all"); g.locator("nav .left-line").click(); g.wait_for_url("**/usage"); check(f"{name}: usage goes back to the list it was opened from", to() == "/all", to())
            g.click("nav .back"); g.wait_for_url(BASE + "/all"); r = g.evaluate(HOME); check(f"{name}: and the list leads home, no loop", r == [0, 1], r)
            c.close()
        b.close()
finally:
    report([])
    for i in ids:
        api("DELETE", "/" + i)
print("FAILED" if fails else "ALL PASS", fails)
sys.exit(bool(fails))
