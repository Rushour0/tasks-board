"""The answer bar: the suggested answer stays in view, the rest is one tap away, and nothing that worked is lost. Needs an empty local board.
Usage: BASE=http://localhost:8799 uv run --with playwright==1.58.0 python test/bar.py   (OUT=<folder> keeps pictures)"""
import glob, hashlib, hmac, json, os, urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE, CONF, OUT = os.environ.get("BASE", "http://localhost:8799"), Path.home() / ".config/review-board", os.environ.get("OUT")
PUB = (CONF / "publish.key").read_text().strip()
COOKIE = hmac.new((CONF / "view.key").read_text().strip().encode(), b"tasks-board-session-v1", hashlib.sha256).hexdigest()
exe = [f for f in glob.glob(os.path.expanduser("~/Library/Caches/ms-playwright/chromium_headless_shell-1208/*/*")) if os.path.basename(f) in ("chrome-headless-shell", "headless_shell")][0]
fails = 0
LONG = "Keep both of them for now, and show me the difference on a real phone before anything is changed for good"


def api(method, path, d=None):
    r = urllib.request.Request(BASE + "/api/" + path, method=method, data=d and json.dumps(d).encode(), headers={"authorization": "Bearer " + PUB})
    return json.loads(urllib.request.urlopen(r, timeout=20).read() or b"null")


def check(name, ok, more=""):
    global fails
    fails += not ok
    print("ok  " if ok else "FAIL", name, "" if ok else str(more)[:500])


def ask(i, options=("Show it", "Not yet", "Ask again"), **k):
    api("DELETE", "items/" + i)
    api("PUT", "items/" + i, {"state": "review", "silent": True, "project": "Recipe site", "title": "Show cooking time?", "summary": "People pick faster.", "options": list(options),
        "pick": 0 if options else None, "why": "4 of 5 recipe sites do.", "facts": {"tests": "128 of 128 pass", "size": "Small", "risk": "Low", "undo": "One step back"}, **k})


def answered(g, i): g.wait_for_url("**/?sent=" + i + "**"); return g.request.get(BASE + "/t/" + i).text()


with sync_playwright() as p:
    b = p.chromium.launch(executable_path=exe)
    def page(w=390, h=844, scheme="dark", js=True):
        c = b.new_context(viewport={"width": w, "height": h}, has_touch=w < 700, is_mobile=w < 700, color_scheme=scheme, service_workers="block", java_script_enabled=js)
        c.add_cookies([{"name": "board", "value": COOKIE, "url": BASE}]); g = c.new_page(); g.errs = []; g.on("pageerror", lambda e: g.errs.append(str(e))); return g
    def go(g, path="/t/a"): g.goto("about:blank"); g.goto(BASE + path); g.wait_for_timeout(200)
    def inside(g, sel):
        r = g.locator(sel).first.bounding_box()
        return bool(r) and r["y"] >= 0 and r["y"] + r["height"] <= g.viewport_size["height"] + 1
    opened = lambda g: g.locator(".alt").get_attribute("open") is not None
    try:
        for w, h, scheme in ((320, 568, "light"), (390, 844, "dark"), (1280, 800, "dark")):
            g = page(w, h, scheme); name = f"{w} {scheme}"; ask("a", body="Long.\n\n" * 40); go(g)
            pick = g.locator(".abar .opt.pick")
            check(f"{name}: the suggested answer is on the first screen with its reason", inside(g, ".abar .opt.pick") and pick.inner_text().startswith("Show it") and "4 of 5" in g.locator(".abar").inner_text() and "Suggested" in g.locator(".abar").inner_text())
            r = pick.bounding_box(); check(f"{name}: it is compact and big enough to tap", r["height"] >= 48 and r["width"] < min(w, 600) * .8, r)
            check(f"{name}: the others are folded away", not opened(g) and not g.locator(".opt", has_text="Not yet").is_visible() and not g.locator("textarea[name=note]").is_visible())
            check(f"{name}: facts are one quiet line", " ".join(g.locator(".facts.line").inner_text().replace("\n", " ").split()).count("128 of 128 tests") == 1 and g.locator(".facts.line").bounding_box()["height"] < 70, g.locator(".facts.line").inner_text())
            if OUT: g.screenshot(path=f"{OUT}/bar-{w}-{scheme}.png")
            g.evaluate("scrollTo(0, document.documentElement.scrollHeight)"); g.wait_for_timeout(80)
            under = g.evaluate("(() => { const bar = document.querySelector('.abar').getBoundingClientRect(), f = document.querySelector('.folds').getBoundingClientRect(); return f.bottom - bar.top; })()")
            check(f"{name}: at the end of the page nothing is under the bar", under <= 1, under)
            g.locator(".alt>summary").click(); g.wait_for_timeout(100)
            check(f"{name}: Other answers holds the rest, the box and Remind me later", all(g.locator(s).is_visible() for s in (".alt .opt >> nth=0", "textarea[name=note]", ".remind>summary")) and g.locator(".alt .opt:visible").all_inner_texts()[:2] and g.evaluate("document.documentElement.scrollWidth <= innerWidth"))
            if OUT: g.screenshot(path=f"{OUT}/bar-open-{w}-{scheme}.png")
            g.keyboard.press("Escape"); g.wait_for_timeout(100); check(f"{name}: Esc closes it and stays", not opened(g) and g.url == BASE + "/t/a", g.url)
            g.locator(".alt>summary").click(); g.mouse.click(w - 4, 70) if w >= 700 else g.touchscreen.tap(w - 4, 70); g.wait_for_timeout(200)
            check(f"{name}: a tap beside it only closes it", not opened(g) and g.url == BASE + "/t/a", g.url)
            check(f"{name}: no errors", not g.errs, g.errs); g.context.close()

        g = page(); ask("a"); go(g); g.locator(".abar .opt.pick").tap(); t = answered(g, "a")
        check("one tap approves, with Undo", "Show it</strong>" in t and g.locator(".toast button", has_text="Undo").count() == 1)
        ask("a"); go(g); g.locator(".alt>summary").tap(); g.fill("textarea[name=note]", "with care"); g.locator(".alt>summary").tap()
        check("a note in the closed sheet is said to go along", "note goes with it" in g.locator(".alt>summary").inner_text())
        go(g, "/"); go(g); check("the draft comes back with the sheet open", opened(g) and g.input_value("textarea[name=note]") == "with care")
        g.locator(".abar .opt.pick").tap(); check("and goes along with the answer", "<div>with care</div>" in answered(g, "a"))
        ask("a"); go(g); g.locator(".alt>summary").tap(); g.locator(".remind>summary").tap(); g.locator(".later .opt", has_text="In 1 hour").tap(); g.wait_for_url("**/?later=a"); check("Remind me later works from the sheet", api("GET", "items/a")["back"])

        # no suggestion, one answer, none, six, very long
        ask("a", pick=None); go(g)
        check("no suggestion: the first two in the bar and none green", g.locator(".abar .opt:visible").all_inner_texts() == ["Show it", "Not yet"] and not g.locator(".opt.pick").count() and g.locator(".alt .opt:not([name=choice][value=''])").count() >= 1)
        ask("a", ("Fine",), pick=0); go(g); check("one answer: the button, and the box in the sheet", g.locator(".abar .opt.pick").count() == 1 and g.locator(".alt>summary").inner_text().startswith("Say something else"))
        ask("a", ()); go(g); check("no answers: the box is in the bar", inside(g, "textarea[name=note]") and g.locator("textarea[name=note]").is_visible() and not g.locator(".opt[value]:visible").count() == 99)
        ask("a", ("One", "Two", "Three", "Four", "Five", "Six")); go(g); g.locator(".alt>summary").tap(); check("six answers are all there", g.locator(".abar .opt[name=choice]").count() == 6)
        for w, h in ((320, 568), (390, 844)):
            f = page(w, h, "light"); ask("a", (LONG, LONG + " too"), why=LONG); go(f)
            check(f"{w}: a very long answer can be read and pressed", inside(f, ".abar .opt.pick") or f.locator(".abar").evaluate("e => e.scrollHeight > e.clientHeight && getComputedStyle(e).overflowY === 'auto'"))
            check(f"{w}: and nothing goes sideways", f.evaluate("document.documentElement.scrollWidth <= innerWidth"))
            if OUT: f.screenshot(path=f"{OUT}/bar-long-{w}.png")
            f.context.close()

        # keys, on the laptop
        k = page(1280, 800); ask("a"); go(k); k.keyboard.press("/"); k.wait_for_timeout(150)
        check("/ opens the sheet and goes into the box", opened(k) and k.evaluate("document.activeElement.name") == "note")
        k.evaluate("document.activeElement.blur()"); ask("a"); go(k)
        k.wait_for_timeout(400)
        with k.expect_file_chooser(timeout=4000): k.keyboard.press("u")
        check("u opens the sheet and picks a file", opened(k))
        ask("a"); go(k); k.wait_for_timeout(750); k.keyboard.press("4"); k.wait_for_timeout(400); check("a digit past the last answer presses nothing, not Remind me later", api("GET", "items/a")["state"] == "review" and not api("GET", "items/a")["back"] and k.url == BASE + "/t/a", k.url)
        k.keyboard.press("3"); k.wait_for_timeout(100); check("3 opens the answers first", opened(k) and api("GET", "items/a")["state"] == "review"); k.keyboard.press("3"); check("3 again answers the third", "Ask again</strong>" in answered(k, "a"))

        for risk, words, calm in (("None", "No risk", True), ("None of it was tested", "Risk: None of it was tested", False), ("Medium", "Medium risk", False), ("Low, looks only", "Low, looks only", True)):
            api("PUT", "items/a", {"state": "review", "title": "a", "facts": {"risk": risk}, "silent": True}); go(k); d = k.locator(".facts dd").nth(2)
            check(f"risk {risk}: {'calm' if calm else 'stands out'}", d.inner_text().rstrip(" ·") == words and ("risk" not in (d.get_attribute("class") or "")) == calm, (d.inner_text(), d.get_attribute("class")))

        # a typed yes keeps today's page
        ask("a", ("Not now",), yes="Send the mail"); go(g)
        check("a typed yes: its box, and no bar", g.locator("main>.yes .word").count() == 1 and not g.locator(".abar").count() and g.locator("form.answer .opt", has_text="Not now").is_visible())

        # without scripts
        n = page(js=False); ask("a"); go(n)
        n.locator(".alt>summary").click(); n.locator(".remind>summary").click()
        check("no scripts: everything can be reached", n.locator(".alt .opt", has_text="Not yet").is_visible() and n.locator("textarea[name=note]").is_visible() and n.locator(".later .opt", has_text="In 8 hours").is_visible())
        n.locator(".alt .opt", has_text="Not yet").click(); check("no scripts: an answer is sent", "Not yet</strong>" in answered(n, "a"))
        ask("a"); go(n); n.locator(".alt>summary").click(); n.locator(".remind>summary").click(); n.locator(".later .opt", has_text="In 8 hours").click(); n.wait_for_url("**/?later=a"); check("no scripts: and put off", api("GET", "items/a")["back"])
        check("no errors on the way", not (g.errs + k.errs), g.errs + k.errs)
    finally:
        api("DELETE", "items/a"); b.close()
print("FAILED" if fails else "ALL PASS", fails)
raise SystemExit(bool(fails))
