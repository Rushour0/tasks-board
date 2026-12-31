"""The first page of a new board: every state, at three sizes, without scripts too, and what a press makes. Needs an empty local board
started with --var FOUND_MS:4000 (test/all.py does).
Usage: BASE=http://localhost:8799 uv run --with playwright==1.58.0 python test/start.py [screenshot folder]"""
import hashlib, hmac, json, os, sys, time, urllib.error, urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE, CONF = os.environ.get("BASE", "http://localhost:8799"), Path.home() / ".config/review-board"
assert "localhost" in BASE, "local board only"
OUT = sys.argv[1] if len(sys.argv) > 1 else None
KEY = (CONF / "publish.key").read_text().strip()
COOKIE = hmac.new((CONF / "view.key").read_text().strip().encode(), b"tasks-board-session-v1", hashlib.sha256).hexdigest()
fails, DAY = 0, 86400_000


def check(name, ok, more=""):
    global fails
    fails += not ok
    print("ok  " if ok else "FAIL", name, "" if ok else str(more)[-700:])


def api(method, path, d=None):
    q = urllib.request.Request(BASE + "/api/" + path, method=method, data=d and json.dumps(d).encode(), headers={"authorization": "Bearer " + KEY})
    try:
        return json.loads(urllib.request.urlopen(q, timeout=20).read() or b"null")
    except urllib.error.HTTPError as e:
        return e.code


def items(): return {i["id"]: i for i in api("GET", "items")}
def r(n, title, project, open=False, days=0, name=""): return {"id": f"{n:012x}", "title": title, "project": project, "open": open, "at": int(time.time() * 1000) - days * DAY, "name": name}


BAD = '<img src=x onerror="window.pwned=1">"><script>window.pwned=1</script> ' + "w" * 60
THREE = [r(1, "Sign-up page", "Club site", True, name="signup"), r(2, "Import old recipes", "Recipes", True, name="recipes"), r(3, "Swipe between photos", "Photo app", days=1)]
FOUND = [*THREE, r(4, "Seeds list by month", "Garden", days=3)]

with sync_playwright() as p:
    b = p.chromium.launch()

    def page(w=390, h=844, scheme="dark", js=True, to="/"):
        c = b.new_context(viewport={"width": w, "height": h}, color_scheme=scheme, has_touch=w < 700, is_mobile=w < 700, java_script_enabled=js, service_workers="block", device_scale_factor=2 if w < 700 else 1)
        c.add_cookies([{"name": "board", "value": COOKIE, "url": BASE}])
        g = c.new_page(); g.errs = []
        g.on("pageerror", lambda e: g.errs.append(str(e)))
        g.goto(BASE + to, wait_until="domcontentloaded"); g.wait_for_timeout(400)
        return g

    def shot(g, name):
        if OUT: g.screenshot(path=f"{OUT}/start-{name}.png")

    put = lambda g: g.locator("form.start .put")
    wide = lambda g: g.evaluate("document.documentElement.scrollWidth - innerWidth")
    ticks = lambda g: g.locator("form.start input[name=pick]").evaluate_all("e => e.map(x => x.checked)")

    g = page()
    check("a new board asks what you are working on", g.locator("h1").inner_text() == "What are you working on?" and g.locator(".tabbar a[aria-current]").inner_text().strip() == "Home")
    check("while the laptop has not reported: looking, and the box", "Looking for your work..." in g.inner_text("main") and g.locator("textarea[name=note]").is_visible() and put(g).is_disabled() and g.locator("form.start .skip").is_visible())
    shot(g, "looking-390")
    g.wait_for_timeout(5500)
    check("later it says the laptop has not answered, and the box still works", "Your laptop has not answered yet" in g.inner_text("main"), g.inner_text("main"))
    g.fill("textarea[name=note]", "A page for the seed swap")
    check("with only the box filled: Start", put(g).inner_text() == "Start" and put(g).is_enabled())

    api("POST", "found", {"list": FOUND})
    g.locator("label.found").first.wait_for(timeout=15000)
    check("what the laptop finds appears by itself, the words kept", g.locator("label.found b").all_inner_texts() == [x["title"] for x in FOUND] and g.input_value("textarea[name=note]") == "A page for the seed swap")
    check("open ones are ticked, the others not", ticks(g) == [True, True, False, False], ticks(g))
    check("each says where and when", g.locator("label.found small").all_inner_texts() == ["Club site, open now", "Recipes, open now", "Photo app, yesterday", "Garden, 3 days ago"], g.locator("label.found small").all_inner_texts())
    check("the button counts, with the new one", put(g).inner_text() == "Put 3 on my board", put(g).inner_text())
    g.fill("textarea[name=note]", "")
    check("and without", put(g).inner_text() == "Put 2 on my board")
    for box in g.locator("label.found").all()[:2]: box.click()
    check("nothing ticked and an empty box: off", put(g).is_disabled())
    for box in g.locator("label.found").all()[:2]: box.click()
    for w, h, scheme, name in ((390, 844, "dark", "390-dark"), (320, 568, "light", "320-light"), (1440, 900, "dark", "1440-dark")):
        s = page(w, h, scheme)
        small = s.evaluate("[...document.querySelectorAll('label.found, form.start .put, form.start .skip, textarea')].map(e => e.getBoundingClientRect().height).filter(h => h < 44)")
        check(f"{name}: nothing runs off the side, and each thing is a finger high", wide(s) <= 0 and not small and not s.errs, (wide(s), small, s.errs))
        shot(s, "page-" + name)

    api("POST", "found", {"list": [r(n, f"Task {n}", "Club site", days=1) for n in range(1, 13)] + [r(20, BAD, "<b>x</b>", True)]})
    s = page(320, 568, "light")
    check("8 shown, the others behind More", s.locator("label.found:visible").count() == 8 and s.locator("form.start summary").inner_text() == "5 more", s.locator("label.found:visible").count())
    s.locator("form.start summary").click()
    check("which opens them", s.locator("label.found:visible").count() == 13)
    check("a hostile title is only words", not s.evaluate("window.pwned") and s.locator("#found img, #found script").count() == 0 and "<img src=x" in s.locator("label.found b").first.inner_text() and wide(s) <= 0, wide(s))
    api("POST", "found", {"list": []})
    s = page()
    check("nothing found: only the box", s.locator("label.found").count() == 0 and "Found in Claude" not in s.inner_text("main") and "Looking" not in s.inner_text("main") and s.locator("textarea[name=note]").is_visible() and put(s).inner_text() == "Start")
    shot(s, "nothing-390")
    api("POST", "found", {"chat": False, "list": THREE})
    check("with Chat off it says what to do yourself", "Chat is off, so tell each open session yourself: use my task board" in page().inner_text("main"))

    # ---- a press ----
    api("POST", "found", {"list": FOUND})
    g = page()
    other = page()  # the same page, left open
    g.fill("textarea[name=note]", "A page for the seed swap\nwith a map " + "z" * 100)
    g.locator("label.found").nth(2).click()
    check("three ticked and something new", put(g).inner_text() == "Put 4 on my board", put(g).inner_text())
    put(g).click(); g.wait_for_url(BASE + "/chat")
    got = items()
    one, past = got.get("start-000000000001", {}), got.get("start-000000000003", {})
    new = [i for k, i in got.items() if k.startswith("new-")]
    check("one task for each pick", len(got) == 4 and "start-000000000004" not in got, list(got))
    check("an open one is being worked on, with its session", (one.get("state"), one.get("session"), one.get("project"), one.get("summary"), bool(one.get("asked"))) == ("building", "signup", "Club site", "Open on your laptop. It was asked where it stands.", True), one)
    check("a recent one waits and says when", (past.get("state"), past.get("session")) == ("queued", "") and past.get("summary", "").startswith("Last worked on ") and past["summary"].endswith(". Not open now."), past)
    check("something new waits, short as a title and whole inside", len(new) == 1 and new[0]["state"] == "queued" and len(new[0]["title"]) <= 80 and new[0]["title"].startswith("A page for the seed swap with a map") and new[0]["body"].endswith("z" * 100), new)
    put(other).click(); other.wait_for_timeout(800)
    check("a second press makes nothing twice", len(items()) == 4 and items()["start-000000000001"]["version"] == one["version"], list(items()))
    job = api("POST", "start-job", {"by": "laptop-one"})
    check("the laptop takes the picks once", [(x["task"], x["name"], x["open"]) for x in job["picks"][:2]] == [("start-000000000001", "signup", True), ("start-000000000002", "recipes", True)] and api("POST", "start-job", {"by": "laptop-two"}) == 409, job)
    check("and may ask again until it is done", api("POST", "start-job", {"by": "laptop-one"}) == job and api("POST", "start-job", {"done": True}) == {"ok": True} and api("POST", "start-job", {"by": "laptop-one"}) == 409)
    check("the page is over", g.goto(BASE + "/") and g.locator("form.start").count() == 0 and api("POST", "found", {"list": FOUND})["wanted"] is False)
    check("and /start leads home", g.goto(BASE + "/start") and g.url == BASE + "/", g.url)

    # ---- again, from the bottom of Tasks, and without scripts ----
    s = page(js=False, to="/all")
    s.get_by_role("button", name="Find my work").click(); s.wait_for_url(BASE + "/start")
    api("POST", "found", {"list": [*FOUND, r(5, "Bike repairs", "Shed", True, name="bike")]})
    s.goto(BASE + "/start")
    check("Find my work opens it again, without what is on the board already", s.locator("label.found b").all_inner_texts() == ["Seeds list by month", "Bike repairs"] or s.locator("label.found b").all_inner_texts() == ["Bike repairs", "Seeds list by month"], s.locator("label.found b").all_inner_texts())
    check("without scripts: real boxes to tick, and one button", s.locator("input[type=checkbox][name=pick]").count() == 2 and put(s).inner_text() == "Put them on my board" and put(s).is_enabled())
    check("the home page is as ever while it is open again", s.goto(BASE + "/") and s.locator("form.start").count() == 0)
    s.goto(BASE + "/start"); put(s).click(); s.wait_for_url(BASE + "/chat")
    check("and a press works", items()["start-000000000005"]["state"] == "building" and "start-000000000004" not in items(), list(items()))

    s = page(to="/all")
    s.locator("form.again button").first.wait_for(state="attached")
    g = page(to="/all?view=list")
    g.get_by_role("button", name="Find my work").click(); g.wait_for_url(BASE + "/start")
    g.locator("form.start .skip").click(); g.wait_for_url(BASE + "/")
    check("Skip puts nothing on the board and closes the page", len(items()) == 5 and api("POST", "found", {"list": FOUND})["wanted"] is False, list(items()))
    b.close()

print("FAILED" if fails else "ALL PASS", fails)
sys.exit(bool(fails))
