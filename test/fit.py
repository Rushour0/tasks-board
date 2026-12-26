"""The home page fits the screen: it never scrolls up and down, and nothing is cut in half. Needs an empty local board.
Usage: BASE=http://localhost:8799 uv run --with playwright==1.58.0 python test/fit.py [screenshot folder]"""
import hashlib, hmac, json, os, struct, sys, urllib.request, zlib
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE, CONF = os.environ.get("BASE", "http://localhost:8799"), Path.home() / ".config/review-board"
PUB = (CONF / "publish.key").read_text().strip()
COOKIE = hmac.new((CONF / "view.key").read_text().strip().encode(), b"tasks-board-session-v1", hashlib.sha256).hexdigest()
OUT = sys.argv[1] if len(sys.argv) > 1 else None
LONG = "Make the weekly shopping list group everything by shop and aisle, merge the same ingredient from different recipes, and keep what is ticked"
PROJECTS = ["Recipe site", "Budget app", "Trail maps", "Photo app", "Garden diary", "Language cards", "Neighbourhood tool library"]
BANNER = "Popups are blocked for this page. Allow notifications for this site in the browser settings, then tap Notify me again."
fails = 0


def api(method, path, d=None, raw=None):
    r = urllib.request.Request(BASE + "/api/" + path, method=method, data=raw or (d and json.dumps(d).encode()), headers={"authorization": "Bearer " + PUB})
    return json.loads(urllib.request.urlopen(r, timeout=20).read() or b"null")


def check(name, ok, more=""):
    global fails
    fails += not ok
    print("ok  " if ok else "FAIL", name, "" if ok else more)


def png(w=60, h=130):
    part = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
    return b"\x89PNG\r\n\x1a\n" + part(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + part(b"IDAT", zlib.compress((b"\0" + bytes((160, 200, 150)) * w) * h)) + part(b"IEND", b"")


def fill(state):
    n, title = (2, lambda k: f"Short task {k}") if state == "normal" else (7, lambda k: f"Show cooking time on card {k}") if state == "busy" else (7, lambda k: f"{k} {LONG}")
    note = LONG if state == "long" else "Checking the cards"
    for i in api("GET", "items"): api("DELETE", "items/" + i["id"])
    for k in range(n * 2):
        api("PUT", f"items/d{k}", {"state": "done", "project": PROJECTS[k % n], "title": title(k), "summary": note})
        api("PUT", f"items/d{k}/files/a.png", raw=png())
    for k in range(n): api("PUT", f"items/w{k}", {"state": "building", "project": PROJECTS[k // 2], "title": title(k), "summary": note, "session": f"S{k}"})
    api("POST", "sessions", {"machine": {"id": "testmachine1", "name": "Laptop"}, "ended": [], "sessions": [{"name": f"S{k}", "project": "p", "busy": True, "started": 1, "chat": ""} for k in range(n)]})
    api("PUT", "items/later", {"state": "review", "silent": True, "project": "Garden diary", "title": title(9) + "?", "summary": "s", "options": ["Yes", "No"], "pick": 0, "why": "w"})
    r = urllib.request.Request(BASE + "/t/later/later", data=b"in=morning", headers={"cookie": "board=" + COOKIE, "origin": BASE}); urllib.request.urlopen(r)


# What can move up and down, what is cut off, and whether the box is on the screen. Only looks at the view on screen.
LOOK = """() => {
  const main = document.querySelector('main'), v = document.querySelector('.views'), root = document.documentElement, box = document.querySelector('.talk').getBoundingClientRect();
  const all = [root, document.body, ...main.querySelectorAll('*')], moves = all.filter((e) => e.scrollHeight > e.clientHeight + 1 && (e === root || /auto|scroll/.test(getComputedStyle(e).overflowY)) && e.tagName !== 'TEXTAREA').map((e) => e.className || e.tagName);
  const side = all.filter((e) => e !== v && e.scrollWidth > e.clientWidth + 1 && (e === root || /auto|scroll/.test(getComputedStyle(e).overflowX))).map((e) => e.className || e.tagName);
  const at = v ? v.children[Math.round(v.scrollLeft / v.clientWidth)] : main, end = v ? v.getBoundingClientRect().bottom : innerHeight;
  const cut = [...at.querySelectorAll('h2,strong,b,small,time,span,p,a,img,label')].filter((e) => e.checkVisibility() && e.getClientRects().length).filter((e) => {
    const r = e.getBoundingClientRect(); let p = e.parentElement, low = end; for (; p && p !== main; p = p.parentElement) if (getComputedStyle(p).overflowY !== 'visible') low = Math.min(low, p.getBoundingClientRect().bottom);
    return r.bottom > low + 1.5 && !e.closest('.one,.two')?.contains(e.parentElement); }).map((e) => (e.className || e.tagName) + ':' + e.textContent.slice(0, 30));
  return { moves, side, cut, box: box.bottom <= innerHeight + 1 && box.top > 0, everything: !!document.querySelector('nav a[href="/all"]') }; }"""
fine = lambda m: not m["moves"] and not m["side"] and not m["cut"] and m["box"] and m["everything"]
try:
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chromium-headless-shell")
        for state in ("normal", "busy", "long"):
            fill(state)
            for w, h in ((320, 568), (360, 640), (390, 844), (412, 915)):
                for scheme in ("light", "dark"):
                    c = b.new_context(viewport={"width": w, "height": h}, has_touch=True, is_mobile=True, device_scale_factor=2 if OUT else 1, color_scheme=scheme); c.add_cookies([{"name": "board", "value": COOKIE, "url": BASE}])
                    g = c.new_page(); errs = []; g.on("pageerror", lambda e: errs.append(str(e))); t = c.new_cdp_session(g)
                    g.goto(BASE + "/"); g.wait_for_timeout(100); name = f"{state} {w}x{h} {scheme}"
                    views = g.locator(".views > section").count() or 1; bad = {}
                    for n in range(views):
                        go = lambda: g.evaluate("n => { const v = document.querySelector('.views'); v && v.scrollTo({ left: n * v.clientWidth, behavior: 'instant' }); }", n)
                        go(); g.wait_for_timeout(40)
                        def look(what):
                            m = g.evaluate(LOOK)
                            if not fine(m): bad[f"view {n} {what}"] = m
                        look("as it is")
                        if OUT: g.screenshot(path=f"{OUT}/fit-{state}-{w}-{scheme}-{n}.png")
                        g.set_viewport_size({"width": w, "height": h - 56}); g.wait_for_timeout(60); go(); look("with the address bar")
                        g.evaluate("t => { const e = document.querySelector('#bell-help'); e.textContent = t; e.hidden = false; }", BANNER); g.wait_for_timeout(60); look("with the address bar and the banner")
                        if OUT and scheme == "light": g.screenshot(path=f"{OUT}/fit-{state}-{w}-banner-{n}.png")
                        g.evaluate("document.querySelector('#bell-help').hidden = true"); g.set_viewport_size({"width": w, "height": h}); g.wait_for_timeout(60); go(); look("with the address bar gone again")
                        if scheme == "light":  # a real finger, down and up
                            was = g.evaluate("[scrollY, ...[...document.querySelectorAll('main *')].map(e => e.scrollTop)].join()")
                            for dy in (-200, 200): t.send("Input.synthesizeScrollGesture", {"x": w / 2, "y": h * .45, "xDistance": 0, "yDistance": dy, "speed": 3000, "gestureSourceType": "touch"})
                            if g.evaluate("[scrollY, ...[...document.querySelectorAll('main *')].map(e => e.scrollTop)].join()") != was: bad[f"view {n}"] = "a finger moved it"
                    g.fill(".talk textarea", LONG + " " + LONG); g.wait_for_timeout(80); m = g.evaluate(LOOK)
                    if not fine(m): bad["with a long message in the box"] = m
                    check(f"{name}: fits, and nothing is cut", not bad and not errs, json.dumps({k: bad[k] for k in list(bad)[:3]} or errs)[:700])
                    c.close()
        c = b.new_context(viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True); c.add_cookies([{"name": "board", "value": COOKIE, "url": BASE}]); g = c.new_page()
        g.goto(BASE + "/"); g.wait_for_timeout(200)
        check("no bounce at the ends", g.evaluate("[document.documentElement, document.querySelector('.views')].every(e => e && getComputedStyle(e).overscrollBehaviorY === 'none')"))
        # What was left out is counted, and one tap away.
        counts = "() => [...document.querySelectorAll('.work .row, .sessions .row')].filter(e => e.offsetParent).length + '|' + [...document.querySelectorAll('.more-of')].filter(e => e.offsetParent).map(e => parseInt(e.textContent) + e.getAttribute('href')).join('|')"
        if g.locator(".views").count():
            for h in (844, 568):
                g.set_viewport_size({"width": 390, "height": h}); g.wait_for_timeout(100)
                for view in ("tiles", "sessions"):
                    rows = g.locator(f".{view} [data-row]:visible").count(); more = g.locator(f".{view} .more-of:visible").inner_text()
                    check(f"{h} high, {view}: what is left out is counted", rows > 0 and int(more.split()[0]) + rows == 7 and g.locator(f".{view} .more-of").get_attribute("href") == "/all", (rows, more))
            g.set_viewport_size({"width": 200, "height": 240}); g.wait_for_timeout(100)
            m = g.evaluate("[...document.querySelectorAll('.views>section')].map(e => [e.scrollHeight > e.clientHeight + 1, getComputedStyle(e).overflowY])")
            check("very large text scrolls inside its view instead of being cut", all(o != "hidden" for over, o in m if over) and any(over for over, _ in m), m)
        c.close(); b.close()
finally:
    for i in api("GET", "items"): api("DELETE", "items/" + i["id"])
print("FAILED" if fails else "ALL PASS", fails)
sys.exit(bool(fails))
