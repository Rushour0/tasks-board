"""The way home stays on the screen in a long chat, and it leads home. Use a local board only: it writes messages.
Usage: BASE=http://localhost:8799 python3.14 test/chatbar.py [screenshot folder]"""
import hashlib, hmac, os, sys, urllib.parse
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE = os.environ.get("BASE", "http://localhost:8799")
assert "localhost" in BASE, "local board only"
COOKIE = hmac.new((Path.home() / ".config/review-board/view.key").read_text().strip().encode(), b"tasks-board-session-v1", hashlib.sha256).hexdigest()
fails = 0


def check(name, ok, more=""):
    global fails
    fails += not ok
    print("ok  " if ok else "FAIL", name, "" if ok else more)


with sync_playwright() as p:
    b = p.chromium.launch()
    for name, size, scheme in [("phone", (390, 844), "dark"), ("small phone", (320, 568), "light"), ("laptop", (1280, 800), "light")]:
        c = b.new_context(viewport={"width": size[0], "height": size[1]}, color_scheme=scheme, device_scale_factor=2, service_workers="block")
        c.add_cookies([{"name": "board", "value": COOKIE, "url": BASE}])
        g = c.new_page()
        if name == "phone":
            for k in range(24):
                c.request.post(BASE + "/chat", form={"text": f"Message {k}: plan the shopping list by shop, then by aisle, and join the same things."}, headers={"Origin": BASE}, max_redirects=0)
        g.goto(BASE + "/chat", wait_until="domcontentloaded")
        g.wait_for_timeout(500)
        for where, y in [("newest message", "document.body.scrollHeight"), ("middle", "document.body.scrollHeight / 2"), ("start", "0")]:
            g.evaluate(f"scrollTo(0, {y})")
            g.wait_for_timeout(150)
            r = g.evaluate("""() => { const a = document.querySelector('.tabbar a[href="/"]'), r = a.getBoundingClientRect(), hit = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
              return { tall: innerHeight, top: r.top, bottom: r.bottom, h: r.height, hit: a.contains(hit), y: scrollY, wide: document.documentElement.scrollWidth - innerWidth }; }""")
            low = size[0] < 700
            check(f"{name}, {where}: Home is on the screen and can be tapped", 0 <= r["top"] and (r["tall"] - 2 <= r["bottom"] <= r["tall"] + 1 if low else r["bottom"] < 80) and r["h"] >= 44 and r["hit"] and r["wide"] <= 0 and (y == "0" or r["y"] > 100), r)
            if len(sys.argv) > 1 and where != "start":
                g.screenshot(path=f"{sys.argv[1]}/chat-{name.replace(' ', '-')}-{where.split()[0]}.png")
        g.evaluate("scrollTo(0, document.body.scrollHeight)")
        g.click(".tabbar a[href='/']")
        g.wait_for_url(BASE + "/")
        check(f"{name}: Home in the bar opens the home page", urllib.parse.urlparse(g.url).path == "/")
        c.close()
    b.close()
sys.exit(1 if fails else 0)
