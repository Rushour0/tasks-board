"""The project list that takes the place of the native select: keyboard, tap, never cut off, and the select without scripts. Needs an empty local board.
Usage: BASE=http://localhost:8799 uv run --with playwright==1.58.0 python test/pick.py [screenshot folder]"""
import hashlib, hmac, json, os, sys, time, urllib.parse, urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE, CONF, OUT = os.environ.get("BASE", "http://localhost:8799"), Path.home() / ".config/review-board", sys.argv[1] if len(sys.argv) > 1 else None
assert "localhost" in BASE, "local board only"
KEY = (CONF / "publish.key").read_text().strip()
COOKIE = hmac.new((CONF / "view.key").read_text().strip().encode(), b"tasks-board-session-v1", hashlib.sha256).hexdigest()
fails = 0


def check(name, ok, more=""):
    global fails
    fails += not ok
    print("ok  " if ok else "FAIL", name, "" if ok else more, flush=True)


def api(method, path, d=None):
    q = urllib.request.Request(BASE + "/api/" + path, method=method, data=d and json.dumps(d).encode(), headers={"authorization": "Bearer " + KEY})
    return json.loads(urllib.request.urlopen(q, timeout=20).read() or b"null")


if api("GET", "items"): sys.exit("This board has tasks in it. Use an empty one.")
LONG = "A project with a very long name that does not fit on one line of a small phone"
NAMES = ["Atlas", "Budget app", "Garden diary", "Garage door", "Photo app", "Recipe site", "Reading list", "Trail maps", "Weather", "Wiki", "Shop", "Bike log", LONG]
made = [f"p{k}" for k in range(len(NAMES))]
try:
    for i, name in zip(made, NAMES): api("PUT", "items/" + i, {"state": "queued", "project": name, "title": "Task for " + name[:20], "silent": True})
    with sync_playwright() as p:
        b = p.chromium.launch()

        def screen(w, h, js=True):
            c = b.new_context(viewport={"width": w, "height": h}, has_touch=w < 700, is_mobile=w < 700, service_workers="block", java_script_enabled=js)
            c.add_cookies([{"name": "board", "value": COOKIE, "url": BASE}]); c.set_default_timeout(8000)
            g = c.new_page(); g.errs = []; g.on("pageerror", lambda e: g.errs.append(str(e))); return g

        for w, h in ((390, 844), (320, 568), (1280, 800)):
            g = screen(w, h)
            tap = lambda loc: loc.tap() if w < 700 else loc.click()
            def go(path="/all"): g.goto("about:blank"); g.goto(BASE + path); g.wait_for_timeout(200)
            def press(*keys, wait=80):
                for k in keys: g.keyboard.press(k)
                g.wait_for_timeout(wait)
            box, lst, opt = g.locator(".picker [role=combobox]"), g.locator(".picker [role=listbox]"), g.locator(".picker [role=option]")
            opened = lambda: box.get_attribute("aria-expanded") == "true" and lst.is_visible()
            at = lambda: g.evaluate("(id => id && document.getElementById(id).textContent)(document.querySelector('[role=combobox]').getAttribute('aria-activedescendant'))")
            focused = lambda: g.evaluate("document.activeElement.getAttribute('role')")
            shown = lambda: urllib.parse.parse_qs(urllib.parse.urlsplit(g.url).query).get("project", [""])[0]
            def whole(where):
                r = lst.bounding_box()
                tall = opt.evaluate_all("l => Math.min(...l.map(o => o.getBoundingClientRect().height))")
                check(f"{w}, {where}: the list is all on the screen, names at least 44 high", r["x"] >= 0 and r["y"] >= 0 and r["x"] + r["width"] <= w and r["y"] + r["height"] <= h and tall >= 44
                      and g.evaluate("document.documentElement.scrollWidth <= innerWidth"), (r, tall))
            go()
            check(f"{w}: the select is hidden and still in the form", not g.locator(".only select").is_visible() and g.locator(".only select[name=project]").count() == 1)
            roles = (box.get_attribute("aria-haspopup"), box.get_attribute("aria-expanded"), box.get_attribute("aria-controls") == lst.get_attribute("id"), box.get_attribute("aria-label"), lst.get_attribute("aria-label"), opt.count())
            check(f"{w}: a combobox that owns a listbox, named like the select", roles == ("listbox", "false", True, "Project", "Project", len(NAMES) + 1) and box.inner_text() == "All projects" and box.bounding_box()["height"] >= 44, roles)
            tap(box); g.wait_for_timeout(100)
            check(f"{w}: a tap opens it", opened() and opt.evaluate_all("l => l.filter(o => o.getAttribute('aria-selected') === 'true').map(o => o.textContent)") == ["All projects"])
            whole("opened"); OUT and g.screenshot(path=f"{OUT}/pick-{w}.png")
            if h < 700: check(f"{w}: it scrolls inside", lst.evaluate("l => l.scrollHeight > l.clientHeight"))
            url = g.url
            tab = g.locator(".lane .card").last.bounding_box() if w >= 1000 else None
            g.mouse.click(w - 6, h - 90) if w >= 700 else g.touchscreen.tap(w - 6, h - 90); g.wait_for_timeout(200)
            check(f"{w}: a tap outside closes it and does nothing more", not opened() and g.url == url, g.url)
            tap(box); tap(box); g.wait_for_timeout(100); check(f"{w}: a second tap on the button closes it", not opened())
            tap(box); opt.filter(has_text="Recipe site").scroll_into_view_if_needed(); tap(opt.filter(has_text="Recipe site")); g.wait_for_url("**project=*"); g.wait_for_timeout(200)
            cards = g.locator(".lane .card").all_inner_texts()
            check(f"{w}: a tapped name filters the list", shown() == "Recipe site" and box.inner_text() == "Recipe site" and len(cards) == 1 and "Recipe site" in cards[0], (g.url, cards))
            tap(box); check(f"{w}: the chosen one is marked", opt.filter(has_text="Recipe site").get_attribute("aria-selected") == "true" and at() == "Recipe site", at())

            go(); g.focus(".picker [role=combobox]"); press("Enter")
            check(f"{w}: Enter opens it on the chosen one, focus stays on the button", opened() and at() == "All projects" and focused() == "combobox", (at(), focused()))
            order = opt.all_inner_texts()
            press("ArrowDown", "ArrowDown"); two = at(); press("ArrowUp"); one = at(); press("End"); end = at()
            whole("at the last name"); inside = g.evaluate("(() => { const l = document.querySelector('[role=listbox]').getBoundingClientRect(), o = document.querySelector('[role=option].at').getBoundingClientRect(); return o.top >= l.top && o.bottom <= l.bottom; })()")
            press("Home"); check(f"{w}: up, down, Home and End move, and the list follows", (two, one, end, at()) == (order[2], order[1], order[-1], order[0]) and inside, (two, one, end, at(), inside))
            press("g"); first = at(); press("g"); second = at()
            check(f"{w}: a letter finds a name, again the next one", {first, second} == {"Garden diary", "Garage door"}, (first, second))
            g.wait_for_timeout(800); press("r", "e", "c"); check(f"{w}: typing finds the name", at() == "Recipe site", at())
            press("Escape"); check(f"{w}: Esc closes, focus stays, nothing changes", not opened() and focused() == "combobox" and box.inner_text() == "All projects" and g.url == BASE + "/all", g.url)
            press(" "); check(f"{w}: Space opens it", opened()); press("Tab"); check(f"{w}: Tab closes it and moves on", not opened() and focused() != "combobox" and box.inner_text() == "All projects")
            g.focus(".picker [role=combobox]"); press("ArrowDown", "Enter", wait=400); check(f"{w}: choosing what is chosen changes nothing", not opened() and g.url == BASE + "/all")
            press("ArrowDown"); g.wait_for_timeout(800); press("t", "r", "a"); press("Enter", wait=200); g.wait_for_url("**project=*"); g.wait_for_timeout(200)
            check(f"{w}: Enter chooses, and the filter filters", shown() == "Trail maps" and g.locator(".lane .card").count() == 1, g.url)
            g.focus(".picker [role=combobox]"); press("Enter", "Home"); press(" ", wait=200); g.wait_for_url(lambda u: u.endswith("/all?project=")); g.wait_for_timeout(200)
            check(f"{w}: Space chooses, and All projects shows all", box.inner_text() == "All projects" and g.locator(".lane .card").count() > 1, g.url)

            go(); g.go_back(); go(); tap(box); opt.filter(has_text="Atlas").first.click(); g.wait_for_url("**project=Atlas"); g.go_back(); g.wait_for_timeout(400)
            check(f"{w}: Back shows the list as the page was drawn", box.inner_text() == "All projects" and not opened(), box.inner_text())
            go(f"/all?project={urllib.parse.quote(LONG)}"); tap(box); g.wait_for_timeout(100); whole("a long name")

            go(); g.evaluate("h => { document.querySelector('.only').style.marginTop = h + 'px'; }", h - 260); g.evaluate("scrollTo(0, 0)"); tap(box); g.wait_for_timeout(100)
            r, bx = lst.bounding_box(), box.bounding_box()
            check(f"{w}: with little room below it opens up", lst.evaluate("l => l.classList.contains('up')") and r["y"] + r["height"] <= bx["y"] + 1, (r, bx)); whole("opened upwards")

            go(); n = g.evaluate("async () => { const m = await import('/pick.js'); m.upgrade(); m.upgrade(); return document.querySelectorAll('.picker').length; }")
            check(f"{w}: upgrading again adds nothing", n == 1, n)
            g.evaluate("(f => f.replaceWith(f.cloneNode(true)))(document.querySelector('.only'))"); g.evaluate("import('/pick.js').then(m => m.upgrade())"); g.wait_for_timeout(100)
            tap(box); g.wait_for_timeout(100); check(f"{w}: a redrawn copy of the list still works", g.locator(".picker").count() == 1 and opened())
            press("Escape"); check(f"{w}: no script errors", not g.errs, g.errs)
            g.context.close()

            g = screen(w, h, js=False); g.goto(BASE + "/all")
            select, show = g.locator(".only select"), g.locator(".only button", has_text="Show")
            check(f"{w}, no scripts: the native select and its Show button", select.is_visible() and show.is_visible() and not g.locator(".picker").count())
            select.select_option("Photo app"); show.click(); g.wait_for_url("**project=*")
            check(f"{w}, no scripts: it filters", g.locator(".lane .card").count() == 1 and "Photo app" in g.locator(".lane .card").inner_text(), g.url)
            g.context.close()
        # Nothing is drawn over the open list: what is really on top, at its corners, along its edges and in the middle.
        TOP = """() => { const l = document.querySelector('.picker [role=listbox]'), r = l.getBoundingClientRect(), bad = [];
          for (const x of [.04, .3, .5, .7, .96]) for (let y = 12; y < r.height - 6; y += 9) { const e = document.elementFromPoint(r.left + r.width * x, r.top + y); if (!l.contains(e)) bad.push(`${Math.round(x * 100)}% ${Math.round(y)}px: ${e?.className || e?.tagName} ${e?.textContent.slice(0, 20)}`); }
          return r.height < 60 ? ["no list"] : bad.slice(0, 4); }"""
        now = int(time.time() * 1000)
        for n in range(3):
            for who, mine in (("Leo", True), ("Sam", False)):
                i = f"r{n}{who.lower()}"; made.append(i); api("PUT", "replies/" + i, {"who": who, "mine": mine, "since": now - 3 * 86400_000, "title": f"A reply to come {n}", "project": "Garden diary"})
        for i, state in (("build", "building"), ("ask", "review"), ("away", "review"), ("fin", "done")): made.append(i); api("PUT", "items/" + i, {"state": state, "project": "Atlas", "title": "Task " + i, "options": ["Yes", "No"], "pick": 0, "why": "w", "silent": True})
        for kind in ("long", "short"):
            if kind == "short":
                for i in made[2:len(NAMES)]: api("DELETE", "items/" + i)
                for n in range(3):
                    for who in ("leo", "sam"): api("PUT", f"items/r{n}{who}", {"project": "Atlas", "title": f"A reply to come {n}", "state": "queued", "quiet": True})
            for w, h in ((390, 844), (320, 568), (1280, 800), (1440, 500)):
                g = screen(w, h); box, lst = g.locator(".picker [role=combobox]"), g.locator(".picker [role=listbox]"); tap = lambda loc: loc.tap() if w < 700 else loc.click()
                for path, scrolled in (("/all", 0), ("/all", 60), ("/all", 400), ("/all?later=away", 0)):
                    if "later" in path: g.goto(BASE + "/t/away"); g.evaluate("fetch('/t/away/later', {method: 'POST', body: new URLSearchParams({in: 'hour'})})"); g.wait_for_timeout(200)
                    g.goto("about:blank"); g.goto(BASE + path); g.wait_for_timeout(250); g.evaluate("y => scrollTo(0, y)", scrolled); g.wait_for_timeout(120)
                    where = f"{w}x{h}, {kind} list, {path}, scrolled {scrolled}"
                    if g.evaluate("(r => r.bottom < 10 || r.top > innerHeight - 60)(document.querySelector('.picker').getBoundingClientRect())"): continue
                    tap(box); g.wait_for_timeout(150); over = g.evaluate(TOP); r, bx = lst.bounding_box(), box.bounding_box()
                    check(f"{where}: nothing covers the list", not over, over)
                    check(f"{where}: it hangs on its button", r and min(abs(r["y"] - bx["y"] - bx["height"]), abs(r["y"] + r["height"] - bx["y"])) < 6 and bx["x"] < r["x"] + r["width"] and r["x"] < bx["x"] + bx["width"], (r, bx))
                    g.evaluate("scrollBy(0, 30)"); g.wait_for_timeout(120); r, bx = lst.bounding_box(), box.bounding_box()
                    check(f"{where}: and still does when the page moves under it", r is None or min(abs(r["y"] - bx["y"] - bx["height"]), abs(r["y"] + r["height"] - bx["y"])) < 6, (r, bx))
                    if OUT and (w, scrolled, path) == (390, 0, "/all"): g.screenshot(path=f"{OUT}/top-{kind}.png")
                check(f"{w}x{h}, {kind} list: no script errors", not g.errs, g.errs); g.context.close()
        b.close()
finally:
    for i in made: api("DELETE", "items/" + i)
print("FAILED" if fails else "ALL PASS", fails)
sys.exit(bool(fails))
