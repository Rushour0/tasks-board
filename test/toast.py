"""The note with Undo floats at the top: nothing on the page moves for it, and it can be put away for good. Needs an empty local board.
Usage: BASE=http://localhost:8799 uv run --with playwright==1.58.0 python test/toast.py   (OUT=<folder> keeps pictures)"""
import glob, hashlib, hmac, json, os, urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE, CONF, OUT = os.environ.get("BASE", "http://localhost:8799"), Path.home() / ".config/review-board", os.environ.get("OUT")
PUB = (CONF / "publish.key").read_text().strip()
COOKIE = hmac.new((CONF / "view.key").read_text().strip().encode(), b"tasks-board-session-v1", hashlib.sha256).hexdigest()
exe = [f for f in glob.glob(os.path.expanduser("~/Library/Caches/ms-playwright/chromium_headless_shell-1208/*/*")) if os.path.basename(f) in ("chrome-headless-shell", "headless_shell")][0]
fails = 0


def api(method, path, d=None):
    r = urllib.request.Request(BASE + "/api/" + path, method=method, data=d and json.dumps(d).encode(), headers={"authorization": "Bearer " + PUB})
    return json.loads(urllib.request.urlopen(r, timeout=20).read() or b"null")


def check(name, ok, more=""):
    global fails
    fails += not ok
    print("ok  " if ok else "FAIL", name, "" if ok else str(more)[:500])


def ask(i): api("PUT", "items/" + i, {"state": "review", "project": "Garden", "title": f"Which colour for {i}?", "summary": "s", "options": ["Red, like the old one that everybody knew from before", "Blue"], "pick": 0, "why": "w"})


# Where everything but the note is, and how the page scrolls.
PLACES = """() => JSON.stringify([scrollY, document.documentElement.scrollHeight, ...[...document.querySelectorAll('main *')].filter((e) => !e.closest('.toast, .note, script, template, dialog, .count')).map((e) => { const r = e.getBoundingClientRect(); return [e.tagName, r.x, r.y, r.width, r.height].join(); })])"""
with sync_playwright() as p:
    b = p.chromium.launch(executable_path=exe)
    def page(w=390, h=844, scheme="dark", touch=True, **more):
        c = b.new_context(viewport={"width": w, "height": h}, has_touch=touch, is_mobile=touch, color_scheme=scheme, device_scale_factor=2 if touch else 1, service_workers="block", **more)
        c.add_cookies([{"name": "board", "value": COOKIE, "url": BASE}]); g = c.new_page(); g.errs = []; g.on("pageerror", lambda e: g.errs.append(str(e))); return g
    toast = lambda g: g.locator(".toast")
    shown = lambda g: toast(g).count() == 1 and toast(g).is_visible() and toast(g).bounding_box()["y"] >= 0
    def answer(g, i):
        ask(i); g.goto(BASE + "/t/" + i); g.wait_for_timeout(100); g.locator("form.answer .opt").first.click(); g.wait_for_url("**/?sent=*"); g.wait_for_timeout(500)
    def swipe(g, dy, on=".toast span", steps=6):
        r = g.locator(on).bounding_box(); x, y = r["x"] + r["width"] / 2, r["y"] + r["height"] / 2; t = g.context.new_cdp_session(g)
        send = lambda kind, y: t.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": [] if kind == "touchEnd" else [{"x": x, "y": y}]})
        send("touchStart", y)
        for n in range(1, steps + 1): send("touchMove", y + dy * n / steps); g.wait_for_timeout(16)
        send("touchEnd", y)

    try:
        for w, h, scheme, touch in ((390, 844, "dark", True), (320, 568, "light", True), (1280, 800, "dark", False), (1280, 800, "light", False)):
            name = f"{w} {scheme}"
            for next_ in (False, True):  # home, or the next question
                g = page(w, h, scheme, touch); where = "over a question" if next_ else "over home"
                if next_: ask("next")
                answer(g, "a"); during = g.evaluate(PLACES); r = toast(g).bounding_box()
                check(f"{name}, {where}: it is at the top, inside the screen", shown(g) and r["y"] <= 20 and r["x"] >= 8 and r["x"] + r["width"] <= w - 8 and r["height"] <= 56, r)
                undo, x = toast(g).get_by_role("button", name="Undo").bounding_box(), toast(g).get_by_role("button", name="Hide").bounding_box()
                check(f"{name}, {where}: Undo and X are big enough and far apart", min(undo["width"], undo["height"], x["width"], x["height"]) >= 44 and undo["x"] - (x["x"] + x["width"]) >= 60, (undo, x))
                if OUT: g.screenshot(path=f"{OUT}/toast-{w}-{scheme}-{'next' if next_ else 'home'}.png")
                g.evaluate("document.querySelector('.toast').getAnimations().forEach((a) => a.currentTime = 8900)"); g.wait_for_timeout(180); going = g.evaluate(PLACES)
                g.wait_for_timeout(700); after = g.evaluate(PLACES)
                check(f"{name}, {where}: nothing moves by a pixel while it is there, when it leaves, or after", during == going == after)
                check(f"{name}, {where}: it left by itself", not toast(g).count())
                g.goto(BASE + "/"); g.wait_for_timeout(500); check(f"{name}, {where}: the page is the same as one that never had it", g.evaluate(PLACES) == after and not g.errs, g.errs)
                g.context.close()
                if next_: api("DELETE", "items/next")

        # Put away
        g = page(); kept = lambda: "sent" not in g.url and not toast(g).count()
        def gone(how):
            g.wait_for_timeout(500); check(f"{how} puts it away", kept(), g.url)
            check(f"{how}: the answer stays sent", 'class="said"' in g.request.get(BASE + "/t/a").text())
            g.evaluate("document.dispatchEvent(new Event('visibilitychange'))"); g.wait_for_timeout(700); check(f"{how}: it is not back after the board refreshed itself", "arrived" in g.url and kept(), g.url)
            g.reload(); g.wait_for_timeout(400); check(f"{how}: nor after a reload", kept(), g.url)
        answer(g, "a"); toast(g).get_by_role("button", name="Hide").tap(); gone("X")
        answer(g, "a"); swipe(g, -60); gone("A swipe up")
        answer(g, "a"); swipe(g, -60, ".toast form button"); gone("A swipe up that starts on Undo")
        answer(g, "a"); swipe(g, -10); g.wait_for_timeout(400); check("a small slip does not, and it is back in its place", shown(g) and toast(g).bounding_box()["y"] == 8, toast(g).bounding_box())
        swipe(g, 60); g.wait_for_timeout(400); check("nor does a pull down", shown(g) and toast(g).bounding_box()["y"] == 8)
        toast(g).get_by_role("button", name="Undo").tap(); g.wait_for_url("**/t/a"); check("after that Undo still works", g.locator("form.answer .opt[name=choice]").count() == 2)
        r = page(); ask("next"); answer(r, "a"); box = toast(r).bounding_box()
        check("a tap beside it reaches the page", r.evaluate("([x, y]) => !document.elementFromPoint(x, y).closest('.toast')", [box["x"] - 4, box["y"] + 20]) and r.evaluate("([x, y]) => !document.elementFromPoint(x, y).closest('.toast')", [200, box["y"] + box["height"] + 3])); r.context.close()

        # Keys, on the laptop
        k = page(1280, 800, touch=False); answer(k, "a"); at = k.url
        k.keyboard.press("Escape"); k.wait_for_timeout(500); check("Esc puts it away, and does not go back too", not toast(k).count() and "/?" in k.url and "sent" not in k.url and k.locator("h1").inner_text() == "Which colour for next?", k.url)
        k.keyboard.press("Escape"); k.wait_for_timeout(500); check("the next Esc stays, home is the top", "Which colour for next?" == k.locator("h1").inner_text(), k.url)
        k.goto(BASE + "/t/next"); k.keyboard.press("Escape"); k.wait_for_url(lambda u: "/t/" not in u); check("on a question from the list Esc goes back", True)
        answer(k, "a"); k.locator("textarea").first.focus(); k.keyboard.press("Escape"); k.wait_for_timeout(300); check("in a text box Esc only leaves the box", shown(k))
        # Its time stands still
        late = "document.querySelector('.toast').getAnimations().find((a) => a.animationName === 'leave')"
        def stands(how, there): t = k.evaluate(late + ".currentTime"); k.wait_for_timeout(400); u = k.evaluate(late + ".currentTime"); check(how, (u == t) is there, (t, u))
        k.mouse.move(600, 600); stands("the time runs", False)
        r = toast(k).bounding_box(); k.mouse.move(r["x"] + r["width"] / 2, r["y"] + 20); stands("it stands still under the mouse", True)
        k.mouse.move(600, 600); stands("and goes on after", False)
        toast(k).get_by_role("button", name="Undo").focus(); stands("it stands still while a key can press it", True); k.evaluate("document.activeElement.blur()"); api("DELETE", "items/next")
        answer(g, "a"); r = g.locator(".toast span").bounding_box(); t = g.context.new_cdp_session(g); t.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [{"x": r["x"] + r["width"] / 2, "y": r["y"] + 9}]}); k2, k = k, g; g.wait_for_timeout(50)
        stands("it stands still under a finger", True); t.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []}); g.wait_for_timeout(50); stands("and goes on when the finger lifts", False); k = k2

        # The other notes
        ask("late"); g.goto(BASE + "/t/late"); g.evaluate("document.querySelectorAll('details').forEach((d) => d.open = true)"); g.locator("form.later .opt, .later .opt").first.click(); g.wait_for_url("**/?later=late"); g.wait_for_timeout(500)
        check("Back tonight is the same note", shown(g) and toast(g).inner_text().startswith("Back ") and toast(g).get_by_role("button", name="Undo").count() == 1, g.url)
        toast(g).get_by_role("button", name="Hide").tap(); g.wait_for_timeout(500); g.reload(); g.wait_for_timeout(300); check("and is put away for good too", not toast(g).count() and "later" not in g.url, g.url)
        answer(g, "a"); api("PUT", "items/new", {"state": "building", "title": "Just started", "project": "Garden"}); g.wait_for_timeout(5600)
        check("while it is there the note at the bottom waits", shown(g) and not g.locator(".note").count())
        toast(g).get_by_role("button", name="Hide").tap(); g.locator(".note").wait_for(timeout=7000); check("and comes after it", "Just started" in g.locator(".note").inner_text() or g.locator(".note").count() == 1)

        # Less motion, and no scripts
        m = page(reduced_motion="reduce"); answer(m, "a"); check("less motion: it does not slide", shown(m) and m.evaluate("document.querySelector('.toast').getAnimations().every((a) => a.animationName !== 'drop' && a.effect.getComputedTiming().duration === 0)"))
        toast(m).get_by_role("button", name="Hide").tap(); m.wait_for_timeout(300); check("less motion: X still works", not toast(m).count())
        n = page(java_script_enabled=False); n.goto(BASE + "/?sent=a"); n.wait_for_timeout(500)
        check("no scripts: it is there with Undo, and no X that would do nothing", shown(n) and toast(n).locator("button").all_inner_texts() == ["Undo"] and toast(n).get_attribute("role") == "status")
        n.wait_for_timeout(9200); check("no scripts: it leaves by itself", not toast(n).is_visible())
        check("no errors on the way", not (g.errs + k.errs + m.errs), g.errs + k.errs + m.errs)
    finally:
        for i in ("a", "next", "late", "new"): api("DELETE", "items/" + i)
        b.close()
print("FAILED" if fails else "ALL PASS", fails)
raise SystemExit(bool(fails))
