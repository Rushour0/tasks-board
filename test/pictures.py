"""Now and Proposed: one big picture with the other small in its corner, swapped by a tap. Needs an empty local board.
Usage: BASE=http://localhost:8799 uv run --with playwright==1.58.0 python test/pictures.py   (OUT=<folder> keeps pictures)"""
import glob, hashlib, hmac, json, os, struct, urllib.request, zlib
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE, CONF, OUT = os.environ.get("BASE", "http://localhost:8799"), Path.home() / ".config/review-board", os.environ.get("OUT")
PUB = (CONF / "publish.key").read_text().strip()
COOKIE = hmac.new((CONF / "view.key").read_text().strip().encode(), b"tasks-board-session-v1", hashlib.sha256).hexdigest()
exe = [f for f in glob.glob(os.path.expanduser("~/Library/Caches/ms-playwright/chromium_headless_shell-1208/*/*")) if os.path.basename(f) in ("chrome-headless-shell", "headless_shell")][0]
fails = 0


def api(method, path, d=None, raw=None):
    r = urllib.request.Request(BASE + "/api/" + path, method=method, data=raw if raw is not None else d and json.dumps(d).encode(), headers={"authorization": "Bearer " + PUB})
    return json.loads(urllib.request.urlopen(r, timeout=20).read() or b"null")


def check(name, ok, more=""):
    global fails
    fails += not ok
    print("ok  " if ok else "FAIL", name, "" if ok else str(more)[:500])


def png(w, h, colour):
    part = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
    return b"\x89PNG\r\n\x1a\n" + part(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + part(b"IDAT", zlib.compress((b"\0" + bytes(colour) * w) * h)) + part(b"IEND", b"")


def question(i, pairs, wide=False, size=(390, 844), **k):
    api("DELETE", "items/" + i)
    shots = [{"file": f"{kind}{n}.png", "kind": kind, "wide": wide} for n in range(pairs) for kind in ("now", "proposed")]
    api("PUT", "items/" + i, {"state": "review", "project": "Recipe site", "title": "Show cooking time on every card?", "summary": "People pick faster.", "options": ["Show it", "Keep it"], "pick": 0, "why": "Most sites do.", "shots": shots, "silent": True, **k})
    for n in range(pairs):
        for kind, colour in (("now", (210, 190, 160)), ("proposed", (140, 190, 165))): api("PUT", f"items/{i}/files/{kind}{n}.png", raw=png(*size, colour))


LOOK = """(at) => { const p = document.querySelectorAll('.pair')[at], r = (e) => e.getBoundingClientRect().toJSON(), vis = (k) => p.querySelector('.shot.' + k);
  return { pair: r(p), now: r(vis('now')), proposed: r(vis('proposed')), button: p.querySelector('.swap') && r(p.querySelector('.swap')), name: p.querySelector('.swap')?.getAttribute('aria-label'),
    said: p.querySelector('[aria-live]')?.textContent, labels: [...p.querySelectorAll('.shot b')].map((b) => [b.textContent, r(b)]), wide: document.documentElement.scrollWidth - innerWidth,
    bar: document.querySelector('main>.abar')?.getBoundingClientRect().top }; }"""

with sync_playwright() as p:
    b = p.chromium.launch(executable_path=exe)
    def page(w=390, h=844, scheme="dark", js=True, motion="no-preference"):
        c = b.new_context(viewport={"width": w, "height": h}, has_touch=w < 700, is_mobile=w < 700, color_scheme=scheme, java_script_enabled=js, reduced_motion=motion, service_workers="block")
        c.add_cookies([{"name": "board", "value": COOKIE, "url": BASE}]); g = c.new_page(); g.errs = []; g.on("pageerror", lambda e: g.errs.append(str(e))); g.set_default_timeout(8000); return g
    def go(g, path): g.goto("about:blank"); g.goto(BASE + path); g.wait_for_timeout(400)
    inside = lambda a, b_: a["x"] >= b_["x"] - 1 and a["y"] >= b_["y"] - 1 and a["right"] <= b_["right"] + 1 and a["bottom"] <= b_["bottom"] + 1
    try:
        question("p1", 1)
        for w, h, scheme in ((320, 568, "light"), (390, 844, "dark"), (1280, 800, "dark"), (1280, 800, "light")):
            g = page(w, h, scheme); go(g, "/t/p1"); m = g.evaluate(LOOK, 0); name = f"{w} {scheme}"
            big, small = m["proposed"], m["now"]
            check(f"{name}: Proposed is big, at full width", abs(big["width"] - m["pair"]["width"]) <= 1 and m["wide"] <= 0, m)
            check(f"{name}: Now is small in the bottom right corner", inside(small, big) and small["width"] <= big["width"] / 3 and small["x"] > big["x"] + big["width"] / 2 and small["y"] > big["y"] + big["height"] * .3, (small, big))
            check(f"{name}: each with its label, Proposed bottom left", [t for t, _ in m["labels"]] == ["Now", "Proposed"] and m["labels"][1][1]["x"] - big["x"] < 20 and inside(m["labels"][0][1], small), m["labels"])
            check(f"{name}: a named button over the small one, 44 or more", m["name"] == "Show Now big" and min(m["button"]["width"], m["button"]["height"]) >= 44 and abs(m["button"]["x"] - small["x"]) <= 1 and abs(m["button"]["y"] - small["y"]) <= 1, (m["name"], m["button"]))
            if w == 320:
                seen = min(big["bottom"], m["bar"]) - big["y"]
                check(f"{name}: the small one covers no more than a third of what shows", small["width"] * small["height"] <= big["width"] * seen / 3, (small, seen))
            else:
                check(f"{name}: the whole picture is above the answer bar", big["bottom"] <= m["bar"] + 1, (big, m["bar"]))
            if w > 700: check(f"{name}: a tall picture is at most 420 wide and 64 of 100 high", big["width"] <= 421 and big["height"] <= .64 * h + 1, big)
            if OUT: g.screenshot(path=f"{OUT}/pair-{w}-{scheme}.png")
            g.locator(".swap").click(); g.wait_for_timeout(300); m = g.evaluate(LOOK, 0)
            check(f"{name}: a tap on it swaps the two, labels and all, and says so", inside(m["proposed"], m["now"]) and abs(m["now"]["width"] - m["pair"]["width"]) <= 1 and m["name"] == "Show Proposed big" and m["said"] == "Now is big" and inside(m["labels"][1][1], m["proposed"]), m)
            check(f"{name}: no full screen for that", not g.locator("dialog[open]").count())
            g.locator(".swap").focus(); g.keyboard.press("Enter"); g.wait_for_timeout(300); check(f"{name}: by keyboard it swaps back", g.evaluate(LOOK, 0)["name"] == "Show Now big")
            g.mouse.click(big["x"] + 30, big["y"] + 30); g.locator("dialog[open] .slide").first.wait_for(); g.wait_for_timeout(300)
            check(f"{name}: a tap on the big one opens it full screen, at that one", g.locator("dialog[open] .bar b").inner_text() == "Proposed" and g.locator("dialog[open] .save").is_visible(), g.locator("dialog[open] .bar").inner_text())
            g.keyboard.press("Escape"); g.wait_for_timeout(300); check(f"{name}: no errors", not g.errs, g.errs); g.context.close()

        g = page(); question("p2", 2); go(g, "/t/p2")
        check("two pairs are two blocks, the first in view", g.locator(".pair.two").count() == 2 and g.locator(".pair").first.bounding_box()["y"] < 700)
        g.locator(".pair").nth(1).locator(".swap").tap(); g.wait_for_timeout(300)
        check("each swaps on its own", g.evaluate("[...document.querySelectorAll('.pair')].map((p) => p.classList.contains('flip'))") == [False, True])
        g.locator(".pair").nth(1).locator(".shot.now").click(position={"x": 30, "y": 30}); g.locator("dialog[open] .slide").first.wait_for(); g.wait_for_timeout(300)
        check("the viewer holds all four and opens at the tapped one", "3 of 4" in g.locator("dialog[open] .bar").inner_text(), g.locator("dialog[open] .bar").inner_text())

        question("pw", 1, wide=True, size=(1600, 1000))
        for w, h in ((390, 844), (1280, 800)):
            k = page(w, h); go(k, "/t/pw"); m = k.evaluate(LOOK, 0); big, small = m["proposed"], m["now"]
            check(f"{w}: a wide picture keeps its shape, the small one with it", abs(big["width"] / big["height"] - 1.6) < .05 and abs(small["width"] / small["height"] - 1.6) < .15 and small["width"] <= big["width"] / 3 + 3 and inside(small, big) and min(small["width"], small["height"]) >= 44, (big, small))
            if OUT: k.screenshot(path=f"{OUT}/pair-wide-{w}.png")

        r = page(motion="reduce"); question("p1", 1); go(r, "/t/p1"); r.locator(".swap").tap()
        check("reduced motion: no fade", r.evaluate("document.getAnimations().length") == 0 and r.evaluate(LOOK, 0)["said"] == "Now is big")
        n = page(js=False); go(n, "/t/p1"); a, c = n.locator(".shot.now").bounding_box(), n.locator(".shot.proposed").bounding_box()
        check("without scripts: one under the other, both full width, both labelled", a["y"] + a["height"] <= c["y"] and abs(a["width"] - c["width"]) < 1 and not n.locator(".swap").is_visible() and n.locator(".shot b").all_inner_texts() == ["Now", "Proposed"], (a, c))
        s = page(); go(s, "/t/p1"); question("p3", 1); go(s, "/t/p1"); t = s.context.new_cdp_session(s); box = s.locator(".pair").bounding_box(); url = s.url
        swipes = s.locator(".from").get_attribute("data-next") or s.locator(".from").get_attribute("data-prev")
        way = -1 if s.locator(".from").get_attribute("data-next") else 1; y = box["y"] + 60; x = 320 if way < 0 else 60
        t.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [{"x": x, "y": y}]})
        for k_ in range(1, 9): t.send("Input.dispatchTouchEvent", {"type": "touchMove", "touchPoints": [{"x": x + way * 30 * k_, "y": y}]}); s.wait_for_timeout(16)
        t.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []}); s.wait_for_timeout(800)
        check("a sideways swipe on the picture still moves between tasks", swipes and s.url == BASE + swipes, (s.url, swipes))
        l = page(); go(l, "/all"); l.locator(".lane .card[href='/t/p1']").tap(); l.locator(".peek.in").wait_for(); l.wait_for_timeout(700)
        check("the sheet shows the same block, and it swaps there too", l.locator(".peek .pair.two").count() == 1 and l.locator(".peek .swap").is_visible())
        l.locator(".peek .swap").tap(); l.wait_for_timeout(300); check("swapped in the sheet", l.locator(".peek .swap").get_attribute("aria-label") == "Show Proposed big")
        if OUT: l.screenshot(path=f"{OUT}/pair-peek.png")
    finally:
        for i in ("p1", "p2", "p3", "pw"): api("DELETE", "items/" + i)
        b.close()
print("FAILED" if fails else "ALL PASS", fails)
raise SystemExit(bool(fails))
