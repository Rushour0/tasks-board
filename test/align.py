"""Edges, rows and gaps line up: the top of a page, marks and headings, the facts line, Chat, and an installed app with its clock and home bar. Needs an empty local board.
Usage: BASE=http://localhost:8799 uv run --with playwright==1.58.0 python test/align.py   (OUT=<folder> keeps pictures)"""
import glob, hashlib, hmac, json, os, time, urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE, CONF, OUT = os.environ.get("BASE", "http://localhost:8799"), Path.home() / ".config/review-board", os.environ.get("OUT")
PUB = (CONF / "publish.key").read_text().strip()
COOKIE = hmac.new((CONF / "view.key").read_text().strip().encode(), b"tasks-board-session-v1", hashlib.sha256).hexdigest()
exe = [f for f in glob.glob(os.path.expanduser("~/Library/Caches/ms-playwright/chromium_headless_shell-1208/*/*")) if os.path.basename(f) in ("chrome-headless-shell", "headless_shell")][0]
fails, made = 0, []


def api(method, path, d=None):
    r = urllib.request.Request(BASE + "/api/" + path, method=method, data=d and json.dumps(d).encode(), headers={"authorization": "Bearer " + PUB})
    return json.loads(urllib.request.urlopen(r, timeout=20).read() or b"null")


def check(name, ok, more=""):
    global fails
    fails += not ok
    print("ok  " if ok else "FAIL", name, "" if ok else str(more)[:500])


def item(i, state, project="Garden", title=None, **k): made.append(i); api("PUT", "items/" + i, {"state": state, "project": project, "title": title or "Task " + i, "summary": "s", "silent": True, **k})


LONG = "Should the newsletter about the spring planting weekend go out with the long list of plants, or with a short one and a link to the rest?"
BOX = """(s) => [...document.querySelectorAll(s)].filter((e) => e.checkVisibility()).map((e) => { const r = e.getBoundingClientRect(); return { x: r.left, r: r.right, y: r.top, b: r.bottom, m: (r.top + r.bottom) / 2 }; })"""
# Where the first and the last line of facts begin, which facts begin a line, and whether their dot can be seen.
FACTS = """() => { const l = document.querySelector('.facts.line'), edge = l.getBoundingClientRect().left + 14, d = [...l.querySelectorAll('dd')].map((e) => { const g = document.createRange(); g.selectNodeContents(e); const r = g.getClientRects()[0]; return [r.left - edge, r.top]; }); return { d, clip: getComputedStyle(l).clipPath, end: getComputedStyle(l.querySelector('dd'), '::after').content, main: edge - document.querySelector('main').getBoundingClientRect().left }; }"""
now = lambda: int(time.time() * 1000)

with sync_playwright() as p:
    b = p.chromium.launch(executable_path=exe)
    def page(w=390, h=844, scheme="dark", safe=False):
        c = b.new_context(viewport={"width": w, "height": h}, has_touch=w < 700, is_mobile=w < 700, color_scheme=scheme, service_workers="block")
        c.add_cookies([{"name": "board", "value": COOKIE, "url": BASE}]); g = c.new_page(); g.errs = []; g.on("pageerror", lambda e: g.errs.append(str(e)))
        if safe: c.new_cdp_session(g).send("Emulation.setSafeAreaInsetsOverride", {"insets": {"top": 59, "bottom": 34}})
        return g
    def go(g, path="/all"): g.goto("about:blank"); g.goto(BASE + path); g.wait_for_timeout(400)
    box = lambda g, s: g.evaluate(BOX, s)
    try:
        item("q", "review", title=LONG, options=["Yes", "No"], facts={"tests": "128 of 128 tests pass", "size": "Small", "risk": "One restart, before 11 PM", "undo": "Back in one step"})
        item("w", "building", session="A"); item("n", "queued"); item("h", "queued", wait="hold")
        for k in range(12): item(f"d{k}", "done"); item(f"m{k}", "queued")
        limits = lambda n: [{"kind": "session", "of": "", "left": n, "resets": now() + 3_600_000}, {"kind": "week", "of": "", "left": n, "resets": now() + 90_000_000}]
        api("POST", "sessions", {"machine": {"id": "testmachine1", "name": "Laptop"}, "ended": [], "sessions": [{"name": n, "project": "Garden", "busy": True, "account": "work", "started": now() - 60_000} for n in ("A", "B")],
            "usage": [{"account": "work", "at": now(), "limits": limits(79)}, {"account": "personal", "at": now(), "limits": limits(98)}],
            "checks": [{"id": "c1", "name": "Backup", "problem": "It stopped.", "late": 0, "at": now(), "times": "Every night", "last": now()}]})
        for w, h, scheme in ((320, 568, "dark"), (390, 844, "light"), (390, 844, "dark"), (1440, 900, "light"), (1440, 900, "dark")):
            g = page(w, h, scheme); go(g); name = f"{w} {scheme}"
            # The smallest phone has no room for Notify me beside two accounts: until it is on, the counts take their own row there.
            if w == 320: g.evaluate("document.querySelector('#bell').hidden = true")
            left, right, use, warn = (box(g, s)[0] for s in ("main>nav", "nav .count", "nav .left-line", "nav .checks-line")); L, R = left["x"], left["r"]
            tabs = box(g, "nav .tabbar")[0]
            check(f"{name}: the counts are in line with the {'usage' if w < 700 else 'tabs'}", abs(right["m"] - (use if w < 700 else tabs)["m"]) <= 1, (right, use, tabs))
            check(f"{name}: a check that needs a look is {'under' if w < 700 else 'beside'} the usage", warn["y"] >= use["b"] - 1 if w < 700 else abs(warn["m"] - use["m"]) <= 1, (use, warn))
            check(f"{name}: the top is two rows", left["b"] - left["y"] <= 90, left)
            check(f"{name}: names, rows and times keep the two edges", all(abs(e["x"] - L) <= .5 for e in box(g, ".gh h2")) and all(abs(e["r"] - R) <= .5 for e in box(g, ".card time")), (L, R))
            marks = box(g, ".card>.i, .machines li .i"); check(f"{name}: the marks are in one line, their edge on the edge of the headings", len(marks) > 5 and all(abs(e["x"] + 1.5 - L) <= .5 for e in marks), marks)
            words = {round(x, 1) for x in g.evaluate("[...document.querySelectorAll('.card strong, .older summary')].filter((e) => e.checkVisibility()).map((e) => { const r = document.createRange(); r.selectNodeContents(e); return r.getClientRects()[0].left; })")}; check(f"{name}: the words beside them too", max(words) - min(words) <= .5, words)
            off = g.evaluate("[...document.querySelectorAll('.machines li')].filter((l) => l.checkVisibility()).map((l) => { const i = l.querySelector('.i').getBoundingClientRect(), t = document.createTreeWalker(l, 4); let n; while ((n = t.nextNode()) && !n.textContent.trim()); const r = document.createRange(); r.selectNodeContents(n); const a = r.getClientRects()[0]; return (i.top + i.bottom - a.top - a.bottom) / 2; })")
            check(f"{name}: the mark of a session is beside its name", off and all(abs(o) <= 1.5 for o in off), off)
            if OUT: g.screenshot(path=f"{OUT}/align-{w}-{scheme}-tasks.png")
            go(g, "/t/q"); f = g.evaluate(FACTS); starts = [d for n, d in enumerate(f["d"]) if not n or d[1] > f["d"][n - 1][1] + 5]
            check(f"{name}: every line of facts starts on the edge, without a dot at its end or start", all(abs(d[0]) <= .5 for d in starts) and f["main"] == 20 and "14px" in f["clip"] and f["end"] in ("none", "normal"), f)
            check(f"{name}: the lines of facts are close", all(y - x <= 24 for x, y in zip(sorted({d[1] for d in f["d"]}), sorted({d[1] for d in f["d"]})[1:])), f)
            if OUT: g.screenshot(path=f"{OUT}/align-{w}-{scheme}-ask.png")
            check(f"{name}: nothing goes sideways, no errors", g.evaluate("document.documentElement.scrollWidth <= innerWidth") and not g.errs, g.errs); g.context.close()
        api("DELETE", "items/q"); made.remove("q"); g = page(); go(g, "/"); g.locator(".dots a").nth(2).click(); g.wait_for_timeout(700)
        rows, facts = g.evaluate("""[...document.querySelectorAll('.sessions .row strong')].map((e) => e.getBoundingClientRect().left)"""), g.evaluate("""[...document.querySelectorAll('.sessions>.fact')].filter((e) => e.checkVisibility()).map((e) => { const t = document.createTreeWalker(e, 4).nextNode(), r = document.createRange(); r.selectNodeContents(t); return [r.getClientRects()[0].left, e.querySelector('time')?.getBoundingClientRect().right ?? 370]; })""")
        check("home, sessions: what is finished lines up with the rows above, on both sides", rows and facts and all(abs(x - rows[0]) <= .5 and abs(r - 370) <= .5 for x, r in facts), (rows, facts))
        if OUT: g.screenshot(path=f"{OUT}/align-home-sessions.png")
        g.context.close(); g = page(safe=True); go(g); g.evaluate("scrollTo(0, 260)"); g.wait_for_timeout(200); tops = [round(e["y"]) for e in box(g, ".gh")]
        check("installed: a heading that stays is under the clock", 59 in tops and not [t for t in tops if 0 <= t < 59], tops)
        check("installed: nothing shows through the clock", g.evaluate("(() => { const s = getComputedStyle(document.body, '::before'); return s.position === 'fixed' && s.height === '59px' && s.backgroundColor === getComputedStyle(document.body).backgroundColor && +s.zIndex > 2; })()"))
        if OUT: g.screenshot(path=f"{OUT}/align-installed.png")
        bar = box(g, ".tabbar")[0]; a = box(g, ".tabbar a"); check("installed: the bar is centered and stays over the home line", bar["x"] == 0 and bar["r"] == 390 and abs(a[1]["x"] + a[1]["r"] - 390) <= 1 and all(e["b"] <= 844 - 34 + .5 for e in a), (bar, a))
        g.context.close()
    finally:
        for i in made:
            try: api("DELETE", "items/" + i)
            except Exception: pass
    b.close()
print("FAILED" if fails else "all good"); raise SystemExit(bool(fails))
