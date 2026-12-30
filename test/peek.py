"""A tap on a row in Tasks opens a sheet over the list, and it answers as the page does. Needs an empty local board.
Usage: BASE=http://localhost:8799 uv run --with playwright==1.58.0 python test/peek.py   (OUT=<folder> keeps pictures)"""
import glob, hashlib, hmac, json, os, time, urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE, CONF, OUT = os.environ.get("BASE", "http://localhost:8799"), Path.home() / ".config/review-board", os.environ.get("OUT")
PUB = (CONF / "publish.key").read_text().strip()
COOKIE = hmac.new((CONF / "view.key").read_text().strip().encode(), b"tasks-board-session-v1", hashlib.sha256).hexdigest()
exe = [f for f in glob.glob(os.path.expanduser("~/Library/Caches/ms-playwright/chromium_headless_shell-1208/*/*")) if os.path.basename(f) in ("chrome-headless-shell", "headless_shell")][0]
fails, made = 0, set()


def api(method, path, d=None):
    r = urllib.request.Request(BASE + "/api/" + path, method=method, data=d and json.dumps(d).encode(), headers={"authorization": "Bearer " + PUB})
    return json.loads(urllib.request.urlopen(r, timeout=20).read() or b"null")


def check(name, ok, more=""):
    global fails
    fails += not ok
    print("ok  " if ok else "FAIL", name, "" if ok else str(more)[:500])


def item(i, state="review", **k):
    made.add(i); api("DELETE", "items/" + i)
    api("PUT", "items/" + i, {"state": state, "project": "Garden", "title": "Task " + i, "summary": "Summary of " + i, "silent": True, **({"options": ["Blue", "Red"], "pick": 0, "why": "It is calm."} if state == "review" else {}), **k})


with sync_playwright() as p:
    b = p.chromium.launch(executable_path=exe)
    def page(w=390, h=844, js=True, motion="no-preference", scheme="dark"):
        c = b.new_context(viewport={"width": w, "height": h}, has_touch=w < 700, is_mobile=w < 700, java_script_enabled=js, reduced_motion=motion, color_scheme=scheme, service_workers="block")
        c.add_cookies([{"name": "board", "value": COOKIE, "url": BASE}, {"name": "layout", "value": "list", "url": BASE}]); g = c.new_page(); g.errs = []; g.on("pageerror", lambda e: g.errs.append(str(e))); g.set_default_timeout(8000); return g
    def go(g, path="/all"): g.goto("about:blank"); g.goto(BASE + path); g.wait_for_timeout(300)
    def row(g, i): return g.locator(f".lane a.card[href='/t/{i}']")
    def open_(g, i):
        row(g, i).click(); g.locator(".peek.in").wait_for(); g.wait_for_timeout(700)  # and the short hold on the answers is over
    closed = lambda g: (g.wait_for_timeout(450), not g.locator(".peek").count())[1]
    try:
        item("q", body="More words.", facts={"tests": "3 of 3 pass", "risk": "Low", "size": "1 file", "undo": "Undo it"})
        item("t", "building"); item("y", yes="Put it live"); [item(f"d{k}", "done") for k in range(30)]
        for w, h in ((320, 568), (390, 844)):
            g = page(w, h); go(g); name = f"{w}"
            open_(g, "q"); s = g.locator(".peek")
            check(f"{name}: a tap on a row opens the sheet and stays on the list", g.url == BASE + "/all" and "Task q" in s.locator("h2").inner_text() and "Summary of q" in s.inner_text() and "3 of 3 pass" in s.inner_text(), (g.url, s.inner_text()))
            check(f"{name}: the suggested answer and Open are there", s.locator(".opt.pick").is_visible() and s.locator(".pk-head a").get_attribute("href") == "/t/q")
            box = s.bounding_box(); check(f"{name}: it comes from the bottom and fits", abs(box["y"] + box["height"] - h) <= 1 and box["y"] >= 0 and g.evaluate("document.documentElement.scrollWidth <= innerWidth"), box)
            check(f"{name}: focus is inside and the rest is out of reach", g.evaluate("document.querySelector('.peek').contains(document.activeElement) && document.querySelector('main').inert && document.querySelector('.peek').getAttribute('aria-modal') === 'true'"))
            small = s.locator("a, button, summary, textarea").evaluate_all("l => l.filter((e) => e.checkVisibility()).map((e) => [e.textContent.trim().slice(0, 20), e.getBoundingClientRect().height]).filter(([, h]) => h < 44)")
            check(f"{name}: everything to tap is at least 44 high", not small, small)
            if OUT: g.screenshot(path=f"{OUT}/peek-{w}.png")
            long = "A long line about what changes and why it matters to the people who use it. " * 3
            item("long", summary=long, title="Show the cooking time on every recipe card?", why="Most popular sites do.", project="Neighbourhood garden newsletter"); go(g); open_(g, "long")
            i = g.locator(".peek .proj i").evaluate("e => [e.offsetWidth, e.offsetHeight, e.scrollHeight]"); check(f"{name}: a long project name leaves its two letters on one line", i[0] >= 24 and i[2] <= i[1] + 1, i)
            g.locator(".peek textarea[name=note]").evaluate("e => e.scrollIntoView({ block: 'center' })"); f = g.locator(".peek textarea[name=note]").bounding_box(); check(f"{name}: with a long text every answer and the box can be scrolled to", f["y"] + f["height"] <= h and g.locator(".peek .opt[name=choice]").last.is_visible() and g.evaluate("document.querySelector('.pk-body').scrollWidth <= innerWidth"), f)
            api("DELETE", "items/long"); go(g); open_(g, "q")
            g.keyboard.press("Escape"); check(f"{name}: Esc closes it", closed(g))
            check(f"{name}: focus is back on the row", g.evaluate("document.activeElement.getAttribute('href')") == "/t/q" and not g.evaluate("document.querySelector('main').inert"))
            open_(g, "q"); g.go_back(); check(f"{name}: the phone's Back closes it and stays on the list", closed(g) and g.url == BASE + "/all", g.url)
            open_(g, "q"); g.touchscreen.tap(w / 2, 5); check(f"{name}: a tap on the dimmed list closes it", closed(g) and g.url == BASE + "/all", g.url)
            open_(g, "q"); r = g.locator(".pk-head").bounding_box(); cdp = g.context.new_cdp_session(g)
            for kind, y in (("touchStart", r["y"] + 20), ("touchMove", r["y"] + 80), ("touchMove", r["y"] + 180)): cdp.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": [{"x": 100, "y": y}]})
            cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []}); check(f"{name}: so does a pull down on its head", closed(g))
            open_(g, "t"); check(f"{name}: a task has the message box, no answers", g.locator(".peek form.talk textarea").is_visible() and not g.locator(".peek .opt").count()); g.go_back(); closed(g)
            check(f"{name}: no errors", not g.errs, g.errs); g.context.close()

        g = page(); go(g); open_(g, "y") if row(g, "y").count() else None
        check("what waits for a typed yes has no row, its box stays on the list", not row(g, "y").count() and g.locator(".lane.ask .yes .word").count() == 1)
        part = g.evaluate("fetch('/t/y/peek').then((r) => r.text())")
        check("and its sheet has Open and the box to type yes in, never a way to approve with a tap", ">Open</a>" in part and "Put it live" in part and part.count("<button") == 1 and 'class="yes-go">Send</button>' in part and 'name="word" required pattern=' in part and 'name="choice"' not in part, part)

        # Answering: the same way as the page
        before = g.evaluate("scrollTo(0, 200), scrollY"); g.locator(".lane.done summary", has_text="more").click(); g.evaluate("scrollTo(0, 500)")
        open_(g, "q"); g.locator(".peek .opt.pick").tap(); g.locator(".toast").wait_for(); closed(g)
        check("an answer from the sheet comes back to the list, with Undo", g.locator(".toast").is_visible() and "Sent: Blue" in g.locator(".toast").inner_text() and not g.locator(".peek").count() and g.url == BASE + "/all", g.url)
        check("the board has it", api("GET", "items/q")["state"] in ("answered", "review"))
        if OUT: g.screenshot(path=f"{OUT}/peek-sent.png")
        g.locator(".toast button:not(.hide)").tap(); g.wait_for_url("**/t/q"); check("Undo brings the question back", g.locator(".opt.pick").count() == 1)
        item("q"); go(g); open_(g, "q"); g.locator(".peek textarea").fill("half typed"); g.go_back(); closed(g)
        open_(g, "q"); check("a half typed note is kept, in view", g.locator(".peek textarea").input_value() == "half typed" and g.locator(".peek textarea").is_visible())
        g.locator(".peek .opt.pick").tap(); g.locator(".toast").wait_for(); a = api("GET", "items/q")
        check("the note goes with the answer", g.locator(".toast").count() == 1 and "half typed" in g.locator(".toast").inner_text(), g.locator(".toast").all_inner_texts())
        item("q"); go(g, "/all?project=Garden"); open_(g, "q"); g.locator(".peek summary", has_text="Remind me later").tap(); g.locator(".peek button[value=morning]").tap(); g.locator(".toast").wait_for(); closed(g)
        check("Remind me later comes back to the same project's list", g.url == BASE + "/all?project=Garden" and "Back " in g.locator(".toast").inner_text(), g.url)
        item("q"); go(g); open_(g, "q"); api("PUT", "items/q", {"state": "review", "title": "Asked anew", "options": ["Green"], "silent": True}); g.locator(".peek .opt.pick").tap(); g.wait_for_timeout(1200)
        check("changed or answered elsewhere: nothing is sent, the page says so", "nothing was sent" in g.inner_text("body") and api("GET", "items/q")["answer"] is None, g.inner_text("body"))
        item("q"); go(g); open_(g, "q"); g.context.set_offline(True); g.locator(".peek .opt.pick").tap(); g.wait_for_timeout(1500); g.context.set_offline(False)
        check("offline the answer is not lost in silence", api("GET", "items/q")["answer"] is None and not g.errs, g.errs)
        go(g); g.context.set_offline(True); row(g, "q").tap(); g.wait_for_timeout(1200); g.context.set_offline(False); check("offline a tap leaves it to the browser, no empty sheet", not g.locator(".peek").count())

        n = page(js=False); n.goto(BASE + "/all"); row(n, "q").click(); n.wait_for_url("**/t/q"); check("without scripts the row opens the page", True)
        m = page(1280, 800); go(m); row(m, "q").click(modifiers=["Meta"]); m.wait_for_timeout(700); check("with cmd held the link is left to the browser", not m.locator(".peek").count() and m.url == BASE + "/all")
        r = page(motion="reduce"); go(r); row(r, "q").tap(); r.locator(".peek").wait_for(); r.wait_for_timeout(100)
        check("reduced motion: nothing slides", r.evaluate("getComputedStyle(document.querySelector('.peek')).transitionDuration") == "0s")

        for w in (1280, 1200):
            k = page(w, 800, scheme="light"); go(k); open_(k, "q"); s = k.locator(".peek").bounding_box(); l = k.locator(".calm").bounding_box()
            check(f"{w}: a panel beside the list, both in use", s["x"] >= l["x"] + l["width"] and s["x"] + s["width"] <= w and s["width"] >= 340 and not k.evaluate("document.querySelector('main').inert") and not k.locator(".scrim").is_visible(), (s, l))
            if OUT: k.screenshot(path=f"{OUT}/peek-{w}.png")
            row(k, "q").focus(); k.keyboard.press("ArrowDown"); k.wait_for_timeout(600)
            check(f"{w}: the panel follows the arrows", k.locator(".peek h2").inner_text() == "Task t" and k.evaluate("document.activeElement.getAttribute('href')") == "/t/t", k.locator(".peek h2").inner_text())
            k.keyboard.press("ArrowUp"); k.wait_for_timeout(600); check(f"{w}: and back", k.locator(".peek h2").inner_text() == "Task q")
            k.keyboard.press("Escape"); check(f"{w}: Esc closes the panel and stays", closed(k) and k.url == BASE + "/all", k.url)
            check(f"{w}: no errors", not k.errs, k.errs)
        check("no errors on the way", not (g.errs + r.errs), g.errs + r.errs)
    finally:
        for i in made: api("DELETE", "items/" + i)
        b.close()
print("FAILED" if fails else "ALL PASS", fails)
raise SystemExit(bool(fails))
