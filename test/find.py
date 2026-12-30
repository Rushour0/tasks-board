"""Find a task: the link at the top right, the box over the page, what it finds, the page without scripts, and how long a search takes with
1,000 long tasks. Needs an empty local board.
Usage: BASE=http://localhost:8799 uv run --with playwright==1.58.0 python test/find.py [screenshot folder]"""
import hashlib, hmac, json, os, sys, time, urllib.parse, urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE, CONF, OUT = os.environ.get("BASE", "http://localhost:8799"), Path.home() / ".config/review-board", sys.argv[1] if len(sys.argv) > 1 else os.environ.get("OUT")
assert "localhost" in BASE, "local board only"
PUB = (CONF / "publish.key").read_text().strip()
COOKIE = hmac.new((CONF / "view.key").read_text().strip().encode(), b"tasks-board-session-v1", hashlib.sha256).hexdigest()
ODD = 'Show <b>"bold"</b> & \'quoted\' titles'
fails, made = 0, set()


def api(method, path, d=None):
    r = urllib.request.Request(BASE + "/api/" + path, method=method, data=d and json.dumps(d).encode(), headers={"authorization": "Bearer " + PUB})
    return json.loads(urllib.request.urlopen(r, timeout=60).read() or b"null")


def web(path):
    r = urllib.request.Request(BASE + path, headers={"cookie": "board=" + COOKIE})
    return urllib.request.urlopen(r, timeout=30).read().decode()


def check(name, ok, more=""):
    global fails
    fails += not ok
    print("ok  " if ok else "FAIL", name, "" if ok else str(more)[:600])


def task(i, title, state="building", **k):
    made.add(i)
    api("PUT", "items/" + i, {"state": state, "project": "Recipe site", "title": title, "silent": True, **({"options": ["Yes", "No"], "pick": 0, "why": "It is ready."} if state == "review" else {}), **k})
    time.sleep(.01)


part = lambda q: web("/find?part=1&q=" + urllib.parse.quote(q))
titles = lambda q: [t.split("<strong>")[1].split("</strong>")[0].replace("<mark>", "").replace("</mark>", "") for t in part(q).split('<a class="fr"')[1:]]

if api("GET", "items"): sys.exit("This board has tasks in it. Use an empty one.")
try:
    task("done1", "Search finds recipes by ingredient", "done", summary="Type two ingredients to see what you can cook.")
    task("cook", "Show cooking time on every recipe card?", "review", summary="Readers ask for it most.")
    task("cafe", "Menu for the Café Zoë", project="Photo app", body="## Notes\nThe crème brûlée photo is **blurry**, Mia says. Take it again on Friday.")
    task("week", "Print a week plan", "queued", wait="Leo", summary="Seven days on one page.")
    task("odd", ODD)
    task("done2", "Fix the wrong total in March", "done", project="Budget app", summary="The total now skips refunds.")

    # What it finds
    check("words in any order, capitals and accents ignored", titles("ZOE cafe") == ["Menu for the Café Zoë"] and titles("zoë CAFÉ menu") == titles("menu cafe zoe"), titles("ZOE cafe"))
    check("in the text and the summary and the project too", titles("brulee blurry") == ["Menu for the Café Zoë"] and titles("refunds") == ["Fix the wrong total in March"] and titles("budget") == ["Fix the wrong total in March"], (titles("brulee blurry"), titles("budget")))
    check("every word has to be there", titles("recipe zebra") == [] and "No task has these words." in part("recipe zebra"), part("recipe zebra"))
    check("open ones first, then the newest, finished ones too", titles("recipe") == [ODD.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;").replace("'", "&#39;"), "Print a week plan", "Show cooking time on every recipe card?", "Search finds recipes by ingredient"], titles("recipe"))
    check("nothing for an empty field", part("") == "" and part("   ") == "")
    text = part("recipe")
    check("each says its state in words and its project, the match coloured", "4 tasks" in text and "Needs you · <mark>Recipe</mark> site" in text and "Waits for Leo · " in text and "Done just now · " in text and "Working · " in text and "<mark>recipe</mark> card" in text, text)
    task("words", "Lamp", yes="Put the zebra lamp live", body="| Shade | Price |\n|---|---|\n| yellow ostrich | 12 |\n\nSome longer words come before the flamingo here.")
    check("the words for a typed yes are found, and shown", "Put the <mark>zebra</mark> lamp live" in part("zebra"), part("zebra"))
    check("the line has no table signs and starts with a whole word", "|" not in part("ostrich") and "--" not in part("ostrich") and "<small>…" in part("flamingo") and part("flamingo").split("<small>…")[1].split()[0] in "Some longer words come before the ostrich yellow 12 Shade Price".split(), (part("ostrich"), part("flamingo")))
    api("DELETE", "items/words"); made.discard("words")
    check("a word that is only in the text shows its line, coloured with its accents", "<small>" in part("brulee") and "<mark>brûlée</mark>" in part("brulee") and "**" not in part("brulee"), part("brulee"))
    odd = part('<b>"bold"</b>')
    check("a title with tags and quotes stays text, also with them as the words", "<b>" not in odd and "&lt;b&gt;" in odd and "&quot;bold&quot;" in odd and "1 task<" in odd, odd)
    check("a word that looks like an escape does not break one", "<mark>amp</mark>;" not in part("amp") and "&<mark>" not in part("quot"), part("quot"))
    for k in range(60): task(f"many{k}", f"Sweep the garden path {k}", project="Garden")
    check("at most 50 shown, with the full number", part("sweep").count('class="fr"') == 50 and "60 tasks, 50 shown" in part("sweep"), part("sweep")[:200])

    # Without scripts, and signed out
    page_ = web("/find?q=recipe")
    check("the page: a form that asks with q, and the same rows", '<form class="fbar" method="get" action="/find"' in page_ and 'name="q" value="recipe"' in page_ and part("recipe") in page_)
    q = urllib.request.Request(BASE + "/find?part=1&q=recipe")
    try: urllib.request.urlopen(q, timeout=20); code = 200
    except urllib.error.HTTPError as e: code, body = e.code, e.read().decode()
    check("signed out: nothing is found", code == 401 and "cooking" not in body, code)

    with sync_playwright() as p:
        b = p.chromium.launch()
        def page(w=390, h=844, scheme="dark", js=True):
            c = b.new_context(viewport={"width": w, "height": h}, has_touch=w < 700, is_mobile=w < 700, device_scale_factor=2, color_scheme=scheme, java_script_enabled=js, service_workers="block")
            c.add_cookies([{"name": "board", "value": COOKIE, "url": BASE}, {"name": "layout", "value": "list", "url": BASE}]); g = c.new_page(); g.errs = []; g.on("pageerror", lambda e: g.errs.append(str(e))); g.set_default_timeout(8000); return g
        shot = lambda g, n: OUT and (g.wait_for_timeout(300), g.screenshot(path=f"{OUT}/{n}.png"))
        def go(g, path): g.goto("about:blank"); g.goto(BASE + path); g.wait_for_timeout(400)
        link = lambda g: g.locator("main>nav a.find")
        box = lambda g: g.locator("dialog.find")
        focus = lambda g: g.evaluate("document.activeElement.name || document.activeElement.getAttribute('href') || document.activeElement.className")
        def write(g, text): box(g).locator("input").fill(text); g.wait_for_timeout(600)
        closed = lambda g: (g.wait_for_timeout(300), not box(g).is_visible())[1]
        fine = "document.documentElement.scrollWidth <= innerWidth"
        OVER = """() => { const a = [...document.querySelectorAll('main>nav .left-line, main>nav .checks-line, main>nav button, main>nav a, .tabbar a')].filter((e) => e.checkVisibility()).map((e) => [e.textContent.trim().slice(0, 20), e.getBoundingClientRect()]); const out = [];
          a.forEach(([n, r], i) => a.slice(i + 1).forEach(([m, s]) => r.x < s.right - .5 && s.x < r.right - .5 && r.y < s.bottom - .5 && s.y < r.bottom - .5 && out.push([n, m]))); return out; }"""
        api("POST", "sessions", {"machine": {"id": "testmachine1", "name": "Laptop"}, "ended": [], "sessions": [], "usage": [{"account": a, "at": int(time.time() * 1000), "limits": [{"kind": k, "of": "", "left": 46, "resets": int(time.time() * 1000) + 9_000_000} for k in ("session", "week")]} for a in ("personal", "work")]})

        for w, h, scheme in ((320, 568, "light"), (390, 844, "dark"), (1440, 900, "dark"), (320, 568, "dark"), (1440, 900, "light")):
            g = page(w, h, scheme); name = f"{w} {scheme}"; places = []
            for path in ("/all", "/chat", "/"):
                go(g, path); a = link(g); r = a.bounding_box(); n = g.locator("main>nav").first.evaluate("n => { const b = n.getBoundingClientRect(), s = getComputedStyle(n); return { x: b.x + parseFloat(s.paddingLeft), width: b.width - parseFloat(s.paddingLeft) - parseFloat(s.paddingRight) }; }"); places.append((round(r["x"] + r["width"]), round(r["y"] + r["height"] / 2)))
                check(f"{name} {path}: Find at the right of the top line", a.get_attribute("aria-label") == "Find a task" and r["height"] >= 44 and r["width"] >= 44 and abs(r["x"] + r["width"] - (n["x"] + n["width"])) <= 1, (r, n))
                check(f"{name} {path}: the word {'is left out' if w < 375 else 'is there'}", a.locator("span").is_visible() == (w >= 375))
                check(f"{name} {path}: nothing overlaps or goes sideways", not g.evaluate(OVER) and g.evaluate(fine), g.evaluate(OVER))
                if path == "/all": shot(g, f"{w}-{scheme}-tasks")
            check(f"{name}: at the same place on Home, Tasks and Chat", max(x for x, _ in places) - min(x for x, _ in places) <= 1 and max(y for _, y in places) - min(y for _, y in places) <= 2, places)

            go(g, "/all"); g.evaluate("scrollTo(0, 300)"); at = g.evaluate("scrollY")
            link(g).evaluate("a => a.click()"); g.wait_for_timeout(200)
            check(f"{name}: a press opens the box with the field focused", box(g).is_visible() and focus(g) == "q" and g.url == BASE + "/all", (g.url, focus(g)))
            check(f"{name}: nothing while the field is empty", box(g).locator(".found").inner_text() == "")
            write(g, "recipe")
            rows = box(g).locator(".fr"); first = box(g).locator(".fr mark").first
            check(f"{name}: results while typing", rows.count() == 4 and "4 tasks" in box(g).locator(".fn").inner_text() and box(g).locator("[role=status]").inner_text() == "4 tasks", box(g).inner_text())
            check(f"{name}: the match is coloured", first.evaluate("e => getComputedStyle(e).color === getComputedStyle(document.querySelector('.fbar')).borderTopColor"), first.evaluate("e => getComputedStyle(e).color"))
            check(f"{name}: rows are big enough and nothing goes sideways", min(rows.nth(k).bounding_box()["height"] for k in range(4)) >= 44 and box(g).locator(".found").evaluate("e => e.scrollWidth <= e.clientWidth") and box(g).locator("button").bounding_box()["height"] >= 44)
            shot(g, f"{w}-{scheme}-found")
            write(g, "zebra"); check(f"{name}: nothing found says so", box(g).locator(".found").inner_text() == "No task has these words.", box(g).inner_text()); shot(g, f"{w}-{scheme}-nothing")
            write(g, ""); check(f"{name}: emptied, nothing", box(g).locator(".found").inner_text() == "")
            g.go_back(); check(f"{name}: the phone's Back closes it", closed(g) and g.url == BASE + "/all", g.url)
            check(f"{name}: focus and the scroll place come back", focus(g) == "/find" and g.evaluate("scrollY") == at, (focus(g), at, g.evaluate("scrollY")))
            link(g).evaluate("a => a.click()"); g.keyboard.press("Escape"); check(f"{name}: Esc closes it", closed(g) and g.url == BASE + "/all")
            link(g).evaluate("a => a.click()"); check(f"{name}: opened again it is empty", box(g).locator("input").input_value() == "")
            box(g).locator("button", has_text="Close").click(); check(f"{name}: Close closes it", closed(g) and focus(g) == "/find")
            g.go_back(); g.wait_for_timeout(300); check(f"{name}: and leaves nothing behind in the history", g.url == "about:blank", g.url)
            check(f"{name}: no errors", not g.errs, g.errs); g.context.close()

        # A tap opens the task, and Back from it leads to the page it was opened from
        g = page(); go(g, "/chat"); g.fill(".talk textarea", "half a thought"); g.evaluate("document.activeElement.blur()"); link(g).tap(); write(g, "week plan"); box(g).locator(".fr").tap(); g.wait_for_url("**/t/week")
        check("a tap on a result opens the task", g.locator("h1").inner_text() == "Print a week plan")
        g.go_back(); g.wait_for_url("**/chat"); g.wait_for_timeout(500); check("Back from it is the page, the box closed, the draft kept", not box(g).is_visible() and g.input_value(".talk textarea") == "half a thought")
        g.context.close()

        # The keyboard
        g = page(1440, 900); go(g, "/all"); g.keyboard.press("?"); keys = g.locator(".keys dd").all_inner_texts()
        check("the list of keys has it", "Find a task" in keys and g.locator(".keys dt").all_inner_texts()[keys.index("Find a task")] == "f", keys); g.keyboard.press("Escape")
        g.keyboard.press("f"); g.wait_for_timeout(200); check("f opens it, and types nothing", box(g).is_visible() and focus(g) == "q" and box(g).locator("input").input_value() == "")
        g.keyboard.type("recipe"); g.wait_for_timeout(600)
        g.keyboard.press("ArrowDown"); one = focus(g); g.keyboard.press("ArrowDown"); two = focus(g); g.keyboard.press("ArrowUp"); g.keyboard.press("ArrowUp")
        check("the arrows go through the results and back to the field", one == "/t/odd" and two == "/t/week" and focus(g) == "q", (one, two, focus(g)))
        g.keyboard.press("ArrowDown"); g.keyboard.press("ArrowDown"); g.keyboard.press("Enter"); g.wait_for_url("**/t/week"); check("Enter opens the one that has focus", True)
        go(g, "/all"); g.keyboard.press("f"); g.keyboard.type("cooking time"); g.keyboard.press("Enter"); g.wait_for_url("**/t/cook"); check("Enter in the field opens the first, also before its reply is drawn", True)
        go(g, "/chat"); g.locator(".talk textarea").focus(); g.keyboard.press("f"); check("in a box f is a letter", not box(g).is_visible() and g.input_value(".talk textarea") == "f")
        check("no errors", not g.errs, g.errs); g.context.close()

        # A slow network: an older reply never replaces a newer one. No network: a plain line.
        g = page(); go(g, "/all"); held = []
        g.route("**/find?*", lambda r: held.append(r) if "q=recipe" in r.request.url else r.continue_())
        link(g).tap(); box(g).locator("input").fill("recipe"); g.wait_for_timeout(400); write(g, "refunds")
        check("the newer words are shown", "wrong total" in box(g).inner_text(), box(g).inner_text())
        check("and the older ones were asked for", len(held) == 1); held[0].continue_(); g.wait_for_timeout(600)
        check("the late reply to the older words is dropped", "wrong total" in box(g).inner_text() and "cooking" not in box(g).inner_text(), box(g).inner_text())
        asks = []; g.on("request", lambda r: asks.append(r.url) if "/find?" in r.url else None)
        box(g).locator("input").fill(""); box(g).locator("input").press_sequentially("garden", delay=30); g.wait_for_timeout(600)
        check("it waits a moment before it asks, not once a letter", len(asks) <= 2, asks)
        g.unroute("**/find?*"); g.context.set_offline(True); write(g, "week"); g.wait_for_timeout(300); check("not reached: a plain line", box(g).locator(".found").inner_text() == "The board is not reached.", box(g).inner_text()); g.context.set_offline(False)
        write(g, "week plan"); check("and it works again", box(g).locator(".fr").count() == 1); g.context.close()

        # Notify me and Install app stay left of it, on the smallest phone too
        for w in (320, 390):
            g = page(w, 700); go(g, "/all"); g.evaluate("document.querySelector('#bell').hidden = false; document.querySelector('#install').hidden = true")
            bell, f = g.locator("#bell").bounding_box(), link(g).bounding_box()
            check(f"{w}: Notify me stays left of Find, nothing overlaps or wraps", bell["x"] + bell["width"] <= f["x"] and abs(bell["y"] - f["y"]) <= 1 and not g.evaluate(OVER) and g.evaluate(fine), (bell, f, g.evaluate(OVER)))
            shot(g, f"{w}-dark-notify"); g.context.close()

        # Home with a question on it has it too
        g = page(); go(g, "/"); check("home with a question: Find is there", link(g).count() == 1 and g.locator("form.answer").count() == 1); g.context.close()

        # Without scripts
        g = page(js=False); g.goto(BASE + "/all"); link(g).click(); g.wait_for_url("**/find"); g.wait_for_timeout(600); g.fill("input[name=q]", "recipe"); g.locator(".fbar button").click(); g.wait_for_url("**/find?q=recipe")
        check("without scripts: a page with a form, and the same rows", g.locator(".fr").count() == 4 and g.locator("input[name=q]").input_value() == "recipe"); shot(g, "390-dark-noscript")
        g.wait_for_timeout(600); g.locator(".fr").first.click(); g.wait_for_url("**/t/odd"); check("and they open the task", True); g.context.close()
        b.close()

    # 1,000 tasks with long texts. The board's clock stands still while it works, so the time is taken from here, less that of an empty search.
    words = "apple bread carrot dough egg flour garlic honey lentil mango noodle olive pepper quince rice salt thyme".split()
    for k in range(1000):
        body = " ".join(words[(k * 7 + n * 3) % len(words)] for n in range(900)) + (" saffron" if k % 97 == 0 else "")
        made.add(f"long{k}"); api("PUT", f"items/long{k}", {"state": "done" if k % 3 else "building", "project": "Cook book", "title": f"Recipe number {k}", "summary": "A long one.", "body": body, "silent": True})
    def timed(q, n=15):
        out = []
        for _ in range(n):
            t = time.perf_counter(); part(q); out.append((time.perf_counter() - t) * 1000)
        return sorted(out)[n // 2]
    t = time.perf_counter(); part("saffron"); cold = (time.perf_counter() - t) * 1000
    empty = timed("")
    took = {q: round(timed(q) - empty) for q in ("saffron", "nothingatall", "apple rice", "a")}
    print(f"     1,000 tasks of about 5,500 letters: first search {cold:.0f} ms, empty request {empty:.0f} ms, then over that {took}")
    check("a search takes under 50 ms on the board", max(took["saffron"], took["nothingatall"]) < 50, took)
    check("and finds in the long texts", "11 tasks" in part("saffron"), part("saffron")[:100])
finally:
    for i in made: api("DELETE", "items/" + i)
print("FAILED" if fails else "ALL PASS", fails)
