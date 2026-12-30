"""Now and Proposed stand side by side, on the page and in the quick look, and open full screen. Needs an empty local board.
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


LOOK = """(at) => { const p = document.querySelector(at + ' .pair'), r = (e) => e.getBoundingClientRect().toJSON(), s = [...p.querySelectorAll('.shot')];
  return { pair: r(p), shots: s.map(r), names: s.map((e) => e.querySelector('b').textContent), labels: s.map((e) => r(e.querySelector('b'))), pics: s.map((e) => r(e.querySelector('img'))), wide: document.documentElement.scrollWidth - innerWidth, answers: document.querySelector(at + ' form.answer').getBoundingClientRect().top }; }"""

with sync_playwright() as p:
    b = p.chromium.launch(executable_path=exe)
    def page(w=390, h=844, scheme="dark", js=True):
        c = b.new_context(viewport={"width": w, "height": h}, has_touch=w < 700, is_mobile=w < 700, color_scheme=scheme, java_script_enabled=js, service_workers="block")
        c.add_cookies([{"name": "board", "value": COOKIE, "url": BASE}, {"name": "layout", "value": "list", "url": BASE}]); g = c.new_page(); g.errs = []; g.on("pageerror", lambda e: g.errs.append(str(e))); g.set_default_timeout(8000); return g
    def go(g, path): g.goto("about:blank"); g.goto(BASE + path); g.wait_for_timeout(400)
    near = lambda a, c: abs(a - c) <= 1
    try:
        question("p1", 1)
        for w, h, scheme in ((320, 568, "light"), (390, 844, "dark"), (1280, 800, "dark"), (1440, 900, "light")):
            g = page(w, h, scheme)
            for where, at in (("page", "main"), ("quick look", ".peek")):
                name = f"{w} {scheme}, {where}"; go(g, "/t/p1" if at == "main" else "/all")
                if at != "main": g.locator(".lane .card[href='/t/p1']").click(); g.locator(".peek.in").wait_for(); g.wait_for_timeout(300)
                m = g.evaluate(LOOK, at); a, c = m["shots"]
                check(f"{name}: Now left, Proposed right, each with its name on top", m["names"] == ["Now", "Proposed"] and a["right"] < c["x"] and all(l["bottom"] <= q["y"] + 1 for l, q in zip(m["labels"], m["pics"])), m)
                check(f"{name}: the same size, in line, on the two edges of the page", near(a["width"], c["width"]) and near(a["height"], c["height"]) and near(a["y"], c["y"]) and near(a["x"], m["pair"]["x"]) and near(c["right"], m["pair"]["right"]) and near(c["x"] - a["right"], 12), m)
                check(f"{name}: nothing lies on a picture", not g.locator(at + " .swap").count() and m["wide"] <= 0 and m["answers"] >= m["pair"]["bottom"], m)
                if w == 390 or w == 1280: check(f"{name}: the answers begin on the first screen", m["answers"] < h - 40, m["answers"])
                if OUT: g.screenshot(path=f"{OUT}/pair-{w}-{scheme}-{where.replace(' ', '-')}.png")
            go(g, "/t/p1"); g.locator(".shot.proposed").click(); g.locator("dialog[open] .slide").first.wait_for(); g.wait_for_timeout(300)
            check(f"{w} {scheme}: a tap opens it full screen, at that one", g.locator("dialog[open] .bar b").inner_text() == "Proposed" and "2 of 2" in g.locator("dialog[open] .bar").inner_text(), g.locator("dialog[open] .bar").inner_text())
            g.keyboard.press("Escape"); g.wait_for_timeout(300); check(f"{w} {scheme}: no errors", not g.errs, g.errs); g.context.close()
        g = page(); question("p2", 2); go(g, "/t/p2")
        check("the second pair is behind More pictures, so the answers stay near", g.locator(".pair").count() == 1 and g.locator("a.more").inner_text() == "More pictures")
        g.locator("a.more").tap(); g.locator("dialog[open] .slide").first.wait_for(); g.wait_for_timeout(300)
        check("the viewer holds all four and opens at the third", "3 of 4" in g.locator("dialog[open] .bar").inner_text(), g.locator("dialog[open] .bar").inner_text())
        go(g, "/all"); g.locator(".lane .card[href='/t/p2']").tap(); g.locator(".peek.in").wait_for(); g.wait_for_timeout(300); g.locator(".peek a.more").tap(); g.locator("dialog[open] .slide").first.wait_for(); g.wait_for_timeout(300)
        check("so does the quick look", "3 of 4" in g.locator("dialog[open] .bar").inner_text(), g.locator("dialog[open] .bar").inner_text())
        question("pw", 1, wide=True, size=(1600, 1000))
        for w, h in ((390, 844), (1280, 800)):
            k = page(w, h); go(k, "/t/pw"); a, c = k.evaluate(LOOK, "main")["shots"]; pics = k.evaluate(LOOK, "main")["pics"]
            check(f"{w}: wide pictures go one under the other and keep their shape", a["bottom"] < c["y"] and all(abs(q["width"] / q["height"] - 1.6) < .05 for q in pics), pics)
        n = page(js=False); go(n, "/t/p1"); check("without scripts: side by side too", n.locator(".shot.now").bounding_box()["y"] == n.locator(".shot.proposed").bounding_box()["y"])
    finally:
        for i in ("p1", "p2", "p3", "pw"): api("DELETE", "items/" + i)
        b.close()
print("FAILED" if fails else "ALL PASS", fails)
raise SystemExit(bool(fails))
