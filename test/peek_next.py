"""An answer from the sheet over Tasks goes out in the background and the next task of the group takes its place. Needs an empty local board.
Usage: BASE=http://localhost:8799 uv run --with playwright==1.58.0 python test/peek_next.py   (OUT=<folder> keeps pictures)"""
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


def said(i):
    """What the person's own page shows. Sessions see an answer only after the time for Undo."""
    r = urllib.request.Request(f"{BASE}/t/{i}/peek", headers={"cookie": "board=" + COOKIE}); t = urllib.request.urlopen(r, timeout=20).read().decode()
    return None if 'class="opt pick"' in t or "<h2" not in t else t


def owed(i, who="Ana"):
    item(i, "queued", title=f"Mail {i}")
    api("PUT", "replies/" + i, {"who": who, "mine": False, "since": int(time.time() * 1000) - 5 * 86_400_000})


with sync_playwright() as p:
    b = p.chromium.launch(executable_path=exe)
    def page(w=390, h=844, js=True, scheme="dark"):
        c = b.new_context(viewport={"width": w, "height": h}, has_touch=w < 700, is_mobile=w < 700, java_script_enabled=js, color_scheme=scheme, service_workers="block")
        c.add_cookies([{"name": "board", "value": COOKIE, "url": BASE}, {"name": "layout", "value": "list", "url": BASE}]); g = c.new_page(); g.errs = []; g.loads = 0
        g.on("pageerror", lambda e: g.errs.append(str(e))); g.on("domcontentloaded", lambda _: setattr(g, "loads", g.loads + 1)); g.set_default_timeout(8000); return g
    def go(g, path="/all"): g.goto("about:blank"); g.goto(BASE + path); g.wait_for_timeout(300); g.loads = 0
    def open_(g, i): g.locator(f".lane a.card[href='/t/{i}']").first.click(); g.locator(".peek.in").wait_for(); g.wait_for_timeout(700)
    title = lambda g: g.locator(".peek #pk-title").inner_text() if g.locator(".peek").count() else None
    def turns(g, t):
        try: g.wait_for_function("t => document.querySelector('.peek #pk-title')?.textContent === t", arg=t)
        except Exception: print("FAIL the sheet did not turn to", t, "but shows", title(g), "error", g.locator(".peek .error").all_inner_texts(), "held", g.locator(".peek button:disabled").count(), "loads", g.loads, "url", g.url, g.errs); raise
    closed = lambda g: (g.wait_for_timeout(450), not g.locator(".peek").count())[1]
    tab = lambda g: g.evaluate("fetch('/all').then((r) => r.text()).then((t) => new DOMParser().parseFromString(t, 'text/html').querySelector(\".tabbar a[href='/all'] b\").textContent)")  # as a page loaded now has it
    order = lambda g, lane: g.locator(f".lane.{lane} a.card").evaluate_all("l => l.map((a) => a.getAttribute('href').slice(3))")
    count = lambda g, lane: g.locator(f".lane.{lane} h2 b").first.inner_text()
    try:
        [item(f"d{k}", "done") for k in range(30)]; item("w", "building", project="Kitchen")
        for w, h in ((390, 844), (360, 740), (320, 568), (1440, 900)):
            name, g = str(w), page(w, h)
            for i in ("q1", "q2", "q3"): item(i)
            for i in ("r1", "r2", "r3"): owed(i)
            go(g, "/all?project=Garden"); g.locator(".lane.done summary", has_text="more").click(); g.evaluate("scrollTo(0, 120)"); y = g.evaluate("scrollY")
            asks, a, start = order(g, "ask"), None, g.evaluate("history.length")
            open_(g, asks[0]); y = g.evaluate("scrollY"); a = g.locator(".peek .opt.pick").bounding_box()
            g.locator(".peek .opt.pick").dblclick(position={"x": 40, "y": 20}) if w > 700 else (g.locator(".peek .opt.pick").tap())
            turns(g, f"Task {asks[1]}")
            check(f"{name}: after an answer the next question is in the same sheet, no page was loaded", g.loads == 0 and g.locator(".peek").count() == 1 and "Blue" in (said(asks[0]) or ""), (g.loads, title(g)))
            if w < 700: g.touchscreen.tap(a["x"] + 40, a["y"] + 20); g.touchscreen.tap(a["x"] + 40, a["y"] + 20)
            g.wait_for_timeout(500)
            check(f"{name}: a second tap at once does nothing to the next one", title(g) == f"Task {asks[1]}" and said(asks[1]) is None, title(g))
            check(f"{name}: the answered one left the list, the count and the tab follow", order(g, "ask") == asks[1:] and count(g, "ask") == "2" and g.locator(".tabbar a[href='/all'] b").text_content() == tab(g), (order(g, "ask"), count(g, "ask"), g.locator(".tabbar b").all_inner_texts(), tab(g)))
            check(f"{name}: scroll, project filter and what was unfolded stay", abs(g.evaluate("scrollY") - y) <= 1 and "project=Garden" in g.url and g.locator(".only select").input_value() == "Garden" and g.locator(".only .picker").count() == 1 and g.locator(".lane.done details[open]").count() == 1, (g.evaluate("scrollY"), y, g.url))
            check(f"{name}: focus is on the new title, and the address bar's Back is still one step", g.evaluate("document.activeElement.id") == "pk-title" and g.evaluate("history.length") <= start + 1, g.evaluate("[document.activeElement.outerHTML.slice(0, 80), history.length]") + [start])
            t, s = g.locator(".toast").bounding_box(), g.locator(".peek").bounding_box()
            check(f"{name}: Undo is in view and lies on nothing of the next task", "Sent: Blue" in g.locator(".toast").inner_text() and g.locator(".toast form button").evaluate("e => { const r = e.getBoundingClientRect(); return document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2) === e }")
                  and (t["y"] + t["height"] <= s["y"] or t["x"] + t["width"] <= s["x"]) and t["x"] >= 0, (t, s))
            if w > 700: check(f"{name}: and not on the tabs", t["y"] > 100, t)
            if OUT: g.screenshot(path=f"{OUT}/next-{w}.png")
            g.locator(".peek .opt[name=choice]").last.click(); turns(g, f"Task {asks[2]}"); g.wait_for_timeout(700)
            check(f"{name}: one note at a time, for the task just finished", g.locator(".toast").count() == 1 and "Sent: Red" in g.locator(".toast").inner_text())
            g.go_back(); check(f"{name}: Back closes it in one step, after two tasks too", closed(g) and g.url == BASE + "/all?project=Garden", g.url)
            open_(g, asks[2]); g.locator(".peek .opt.pick").click(); g.wait_for_function("() => !document.querySelector('.peek')")
            check(f"{name}: at the end of the group it closes and says so, and goes to no other group", "All done here. Sent: Blue" in g.locator(".toast").inner_text() and g.loads == 0 and "Nothing needs you." in g.locator(".lane.ask").inner_text(), g.locator(".toast").inner_text())
            reps = order(g, "rep"); open_(g, reps[1]); g.locator(".peek button[value=got]").click(); turns(g, f"Mail {reps[2]}"); g.wait_for_timeout(700)
            g.locator(".peek button[value=later]").click(); turns(g, f"Mail {reps[0]}"); g.wait_for_timeout(700)
            check(f"{name}: replies go on too, down the list and then to the one passed over", g.loads == 0 and order(g, "rep") == [reps[0]], order(g, "rep"))
            g.locator(".peek button[value=got]").click(); g.wait_for_function("() => !document.querySelector('.peek')"); check(f"{name}: the emptied group is gone", not g.locator(".lane.rep").count())
            g.locator(".toast form button").click(); g.wait_for_url(f"**/t/{reps[0]}"); check(f"{name}: Undo still brings the last one back", api("GET", "items/" + reps[0])["reply"] is not None)
            check(f"{name}: no errors", not g.errs, g.errs); g.context.close()

        # Remind me later, the filter after a redraw, and Undo of an answer
        g = page(); item("q1"); item("q2", project="Kitchen"); go(g); asks = order(g, "ask"); open_(g, asks[0])
        g.locator(".peek summary", has_text="Remind me later").tap(); g.locator(".peek button[value=morning]").tap(); turns(g, f"Task {asks[1]}")
        check("Remind me later goes on as well", "Back " in g.locator(".toast").inner_text() and g.loads == 0); g.go_back(); closed(g)
        g.locator(".only [role=combobox]").tap(); g.locator(".only [role=option]", has_text="Kitchen").tap(); g.wait_for_url("**project=Kitchen"); check("the project filter works on the list that was drawn again", True)

        # It does not go
        for i in ("q1", "q2"): item(i)
        go(g); asks = order(g, "ask"); open_(g, asks[0]); g.locator(".peek textarea[name=note]").fill("my own words"); g.context.set_offline(True); g.locator(".peek .opt.pick").tap(); g.locator(".peek .error").wait_for()
        check("offline: it stays on the task with the words, and says so", title(g) == f"Task {asks[0]}" and g.locator(".peek textarea[name=note]").input_value() == "my own words" and "Not sent" in g.locator(".peek .error").inner_text() and g.locator(".peek .error").is_visible() and said(asks[0]) is None, title(g))
        if OUT: g.screenshot(path=f"{OUT}/next-offline.png")
        g.context.set_offline(False); g.locator(".peek .opt.pick").tap(); turns(g, f"Task {asks[1]}")
        check("and the same button sends it then, words and all", "my own words" in (said(asks[0]) or "") and not g.locator(".peek .error").count() and g.loads == 0)
        check("words that arrived are not kept any longer", g.evaluate("k => localStorage.getItem(k)", f"note:/t/{asks[0]}/answer") is None)
        g.wait_for_timeout(700); g.locator(".peek textarea[name=note]").fill("words to keep"); api("PUT", "items/" + asks[1], {"state": "review", "title": "Asked anew", "options": ["Green", "Grey"], "pick": 0, "silent": True}); g.locator(".peek .opt.pick").tap(); g.locator(".peek .error").wait_for()
        check("asked anew meanwhile: nothing goes, the sheet shows it as it is now, with the words", title(g) == "Asked anew" and "nothing was sent" in g.locator(".peek .error").inner_text() and g.locator(".peek textarea[name=note]").input_value() == "words to keep" and said(asks[1]) is None, (title(g), g.locator(".peek .error").all_inner_texts()))
        g.wait_for_timeout(700); g.route("**/answer", lambda r: r.fulfill(status=503, body="busy")); g.locator(".peek .opt.pick").tap(); g.wait_for_function("() => document.querySelector('.peek .error')?.textContent === 'Not sent. Try again.'")
        check("the board fails: it says so, once", g.locator(".peek .error").count() == 1); g.unroute("**/answer")
        g.context.clear_cookies(); g.locator(".peek .opt.pick").tap(); g.wait_for_selector("text=Sign in to Tasks"); check("signed out: the sign-in page, as before", True)
        check("no errors", not g.errs, g.errs); g.context.close()

        # Slow: closed, or another task picked, before the answer to it is back
        for i in ("q1", "q2", "q3"): item(i)
        g = page(1440, 900); go(g); asks = order(g, "ask"); held = []
        g.route("**/answer", lambda r: held.append(r)); open_(g, asks[0]); g.locator(".peek .opt.pick").click(); g.wait_for_timeout(200)
        check("while it is on its way no button takes another press", g.locator(".peek form button:not([disabled])").count() == 0)
        g.locator(f".lane.ask a.card[href='/t/{asks[2]}']").click(); turns(g, f"Task {asks[2]}"); held.pop().continue_(); g.locator(".toast").wait_for(); g.wait_for_timeout(500)
        check("another task picked meanwhile stays, and the list still follows", title(g) == f"Task {asks[2]}" and order(g, "ask") == asks[1:], (title(g), order(g, "ask")))
        g.locator(".peek .opt.pick").click(); g.wait_for_timeout(200); g.keyboard.press("Escape"); closed(g); held.pop().continue_(); g.wait_for_function("() => document.querySelectorAll('.lane.ask a.card').length === 1"); g.wait_for_timeout(500)
        check("closed meanwhile: it is not opened again", not g.locator(".peek").count()); g.unroute("**/answer")

        # Keyboard and files
        for i in ("q1", "q2"): item(i)
        go(g); asks = order(g, "ask"); open_(g, asks[0]); g.locator(".peek .opt.pick").focus(); g.keyboard.press("Enter"); turns(g, f"Task {asks[1]}"); g.wait_for_timeout(200)
        check("with the keyboard: the next one is there, not answered, its title has the focus", said(asks[1]) is None and g.evaluate("document.activeElement.id") == "pk-title")
        g.wait_for_timeout(700); g.locator(".peek input[type=file]").first.set_input_files({"name": "plan.txt", "mimeType": "text/plain", "buffer": b"three beds"}); g.wait_for_timeout(600); g.locator(".peek .opt.pick").click(); g.wait_for_function("() => !document.querySelector('.peek')")
        check("an answer with a file goes the same way", g.loads == 0 and "plan.txt" in (said(asks[1]) or ""), said(asks[1]))
        check("no errors here", not g.errs, g.errs); g.context.close()

        # Without scripts the page's own forms, as ever
        item("q1"); n = page(js=False); n.goto(BASE + "/t/q1"); n.locator(".opt.pick").click(); n.wait_for_url("**/?sent=q1*"); check("without scripts an answer goes as it always did", "Blue" in (said("q1") or ""))
    finally:
        for i in made: api("DELETE", "items/" + i)
        b.close()
print("FAILED" if fails else "ALL PASS", fails)
raise SystemExit(bool(fails))
