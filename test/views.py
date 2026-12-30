"""Tasks has two views of the same groups, columns and list, with a switch. Columns is the start; a cookie keeps the choice.
Usage: BASE=http://localhost:8799 uv run --with playwright==1.58.0 python test/views.py   (OUT=<folder> keeps pictures)
Needs an empty local board."""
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
    print("ok  " if ok else "FAIL", name, "" if ok else str(more)[:600])


def web(path, cookie=""):
    r = urllib.request.urlopen(urllib.request.Request(BASE + path, headers={"cookie": "board=" + COOKIE + cookie}), timeout=20)
    return r.read().decode(), r.headers.get("set-cookie") or ""


def item(i, state, project="Garden", title=None, **k):
    made.add(i); api("PUT", "items/" + i, {"state": state, "project": project, "title": title or "Task " + i, "summary": "s", "silent": True, **({"options": ["Yes", "No"]} if state == "review" else {}), **k})


def fill():
    now = int(time.time() * 1000)
    item("q1", "review", "Recipes", "Use the bigger photos in the list?"); item("q2", "review", title="Which day for the reminder?"); item("y", "building", yes="Put it live")
    item("w1", "building", "Photo app", "Swipe between photos", session="A")
    item("n1", "queued", "Recipes", "Units in grams"); item("n2", "queued", "Photo app", "Share an album"); item("h1", "queued", wait="hold")
    item("r1", "queued", reply={"who": "Sam", "mine": True, "since": now - 6 * 86400_000}); item("r2", "queued", reply={"who": "Leo", "mine": False, "since": now - 6 * 86400_000})
    for k in range(6): item(f"d{k}", "done", ["Photo app", "Garden", "Recipes"][k % 3])
    api("POST", "sessions", {"machine": {"id": "testmachine1", "name": "Laptop"}, "ended": [], "sessions": [{"name": "A", "project": "Photo app", "busy": True, "account": "work", "started": now - 60_000, "chat": "session_01A"}]})


LIST = "[...document.querySelectorAll('.calm .gh h2')].map((h) => [h.firstChild.textContent, h.querySelector('b').textContent])"
TABS = "[...document.querySelectorAll('.tabs a')].map((a) => [a.querySelector('span').textContent, a.querySelector('b').textContent])"
SUBS = "[...document.querySelectorAll('.cols .lane h3')].map((h) => [h.firstChild.textContent, h.querySelector('b').textContent])"
SIDEWAYS = "document.documentElement.scrollWidth <= innerWidth"
# The column on show: the one that starts nearest the left edge of the columns.
ON = "(() => { const l = document.querySelector('.lanes'); return [...l.children].findIndex((c) => Math.abs(c.getBoundingClientRect().left - l.getBoundingClientRect().left - 20) < 5); })()"


def numbers(name, path):
    q = "&" + path if path else ""
    with_ = lambda v: web(f"/all?view={v}{q}")[0]
    g = blank; g.set_content(with_("list")); lst = dict(g.evaluate(LIST))
    g.set_content(with_("columns")); tabs, subs = dict(g.evaluate(TABS)), dict(g.evaluate(SUBS))
    n = lambda *k: str(sum(int(lst.get(x, 0)) for x in k))
    check(f"{name}: each column's number is what the list says", tabs == {"Needs you": n("Needs you", "To review", "Waiting for you"), "Working": n("Working"), "Waiting": n("Waiting for others", "Waiting"), "Done": n("Done today", "Done")}, (tabs, lst))
    check(f"{name}: and so is each group inside one", all(subs.get(k) == lst[k] for k in ("Waiting for you", "Waiting for others") if k in lst) and subs.get("Today", "0") == n("Done today", "Done"), (subs, lst))


with sync_playwright() as p:
    b = p.chromium.launch(executable_path=exe)
    def page(w=390, h=844, scheme="dark", js=True, view=""):
        c = b.new_context(viewport={"width": w, "height": h}, has_touch=w < 700, is_mobile=w < 700, color_scheme=scheme, service_workers="block", java_script_enabled=js)
        c.add_cookies([{"name": "board", "value": COOKIE, "url": BASE}, *([{"name": "layout", "value": view, "url": BASE}] if view else [])])
        g = c.new_page(); g.errs = []; g.on("pageerror", lambda e: g.errs.append(str(e))); g.set_default_timeout(8000); return g
    def go(g, path="/all"): g.goto("about:blank"); g.goto(BASE + path); g.wait_for_timeout(350)
    def seen(g, sel):  # on the screen, whole across and at least its top part down
        return g.locator(sel).first.evaluate("e => { const r = e.getBoundingClientRect(); return e.checkVisibility() && r.left >= 0 && r.right <= innerWidth + 1 && r.top >= 0 && r.top < innerHeight - 100; }")
    post = lambda g, i, what, form: g.request.post(f"{BASE}/t/{i}/{what}", form={**form, "version": str(api("GET", "items/" + i)["version"])}, headers={"origin": BASE}, max_redirects=0)
    def tab(g, n): g.locator(".tabs a").nth(n).click(); g.wait_for_timeout(700)
    def open_(g, i): g.locator(f".lane a.card[href='/t/{i}']").click(); g.locator(".peek.in").wait_for(); g.wait_for_timeout(700)
    def turns(g, t): g.wait_for_function("t => document.querySelector('.peek #pk-title')?.textContent === t", arg=t); g.wait_for_timeout(700)
    closed = lambda g: (g.wait_for_timeout(450), not g.locator(".peek").count())[1]
    switch = lambda g: g.locator(".vsw a").evaluate_all("l => l.map((a) => [a.getAttribute('aria-label'), a.getAttribute('aria-current'), Math.round(a.getBoundingClientRect().height)])")
    blank = b.new_page(java_script_enabled=False)
    try:
        fill()
        # The cookie
        text, cookie = web("/all"); check("no cookie: columns, and none is set", 'class="calm cols"' in text and not cookie, cookie)
        text, cookie = web("/all?view=list"); check("?view=list is the list, and a cookie keeps it for a year", 'class="calm"' in text and cookie.startswith("layout=list;") and "Max-Age=31536000" in cookie and "Path=/" in cookie, cookie)
        check("with the cookie, plain /all is the list", 'class="calm"' in web("/all", "; layout=list")[0])
        text, cookie = web("/all?view=columns", "; layout=list"); check("?view=columns goes back", 'class="calm cols"' in text and cookie.startswith("layout=columns;"), cookie)
        text, cookie = web("/all?view=rows", "; layout=list"); check("any other word changes nothing", 'class="calm"' in text and not cookie, cookie)

        numbers("all projects", ""); numbers("one project", "project=Garden")

        for w, h, scheme in ((320, 568, "light"), (390, 844, "dark"), (390, 844, "light"), (900, 800, "dark"), (1440, 900, "dark"), (1440, 900, "light")):
            name = f"{w} {scheme}"
            for view in ("columns", "list"):
                g = page(w, h, scheme, view=view); go(g)
                check(f"{name} {view}: the page does not go sideways", g.evaluate(SIDEWAYS), g.evaluate("document.documentElement.scrollWidth"))
                on = view.title() if view == "list" else "Columns"
                check(f"{name} {view}: the switch is there, 44 high, and says which is on", switch(g) == [["Columns", "true" if on == "Columns" else None, 44], ["List", "true" if on == "List" else None, 44]], switch(g))
                s, f = g.locator(".vsw").bounding_box(), g.locator(".only").bounding_box()
                check(f"{name} {view}: left of the project filter, on its row", s["x"] < f["x"] and abs(s["y"] + s["height"] / 2 - f["y"] - f["height"] / 2) < 3, (s, f))
                check(f"{name} {view}: Find stays at the top right", g.locator("nav a.find").bounding_box()["y"] < s["y"])
                if view == "columns":
                    boxes = g.locator(".lane").evaluate_all("l => l.map((e) => { const r = e.getBoundingClientRect(); return [Math.round(r.left), Math.round(r.right), Math.round(r.top)]; })")
                    if w >= 1000:
                        check(f"{name}: four side by side, no tabs", all(r <= w for _, r, _ in boxes) and len({t for _, _, t in boxes}) == 1 and boxes[0][1] < boxes[1][0] and g.locator(".tabs").is_hidden() and g.locator(".lane h2:visible").count() == 4, boxes)
                    else:
                        check(f"{name}: one column at a time, under tabs with counts", sum(l >= 0 and r <= w for l, r, _ in boxes) == 1 and g.locator(".tabs a").count() == 4 and g.locator(".lane h2:visible").count() == 0, boxes)
                        fit = g.locator(".tabs a").evaluate_all("l => l.map((a) => { const s = a.querySelector('span'), r = a.getBoundingClientRect(), t = s.getBoundingClientRect(); return [s.textContent, t.height < 30 && s.scrollWidth <= r.width && r.height >= 44 && r.right <= innerWidth - 19]; })")
                        check(f"{name}: each tab has room for its word", all(ok for _, ok in fit), fit)
                        for n in (1, 3, 0):
                            tab(g, n); check(f"{name}: tab {n} shows its column and is marked", g.evaluate(ON) == n and g.locator(".tabs a.on").count() == 1 and g.locator(".tabs a").nth(n).get_attribute("class") == "on" and g.evaluate(SIDEWAYS), g.evaluate(ON))
                        g.locator(".lanes").evaluate("l => l.scrollTo({ left: l.children[2].offsetLeft - l.children[0].offsetLeft })"); g.wait_for_timeout(300)
                        check(f"{name}: a swipe marks the tab", g.locator(".tabs a").nth(2).get_attribute("class") == "on")
                        tab(g, 0)
                    d, bar = g.locator("details.machines").bounding_box(), g.evaluate("innerWidth < 700 ? document.querySelector('.tabbar').getBoundingClientRect().top : innerHeight")
                    check(f"{name}: sessions stay at the bottom", abs(d["y"] + d["height"] - bar) <= 1 and "2 open" in g.locator("details.machines summary").inner_text(), (d, bar))
                    check(f"{name}: the typed yes and who waits for you are under Needs you", g.locator("#lane0 .yes .word").count() == 1 and g.locator("#lane0 #replies a[href='/t/r1']").count() == 1 and g.locator("#lane2 a[href='/t/r2']").count() == 1)
                    check(f"{name}: a long list folds as in the list", g.locator("#lane3 .card:visible").count() == 4 and g.locator("#lane3 summary", has_text="2 more").count() == 1)
                small = g.evaluate("[...document.querySelectorAll('.calm a, .calm summary, .calm button, .calm input')].filter((e) => e.checkVisibility() && !e.matches('.yes>a, [type=hidden]')).map((e) => [e.textContent.trim().slice(0, 20), e.getBoundingClientRect().height]).filter(([, h]) => h < 44)")
                check(f"{name} {view}: everything to tap is at least 44 high", w > 700 or not small, small)
                if OUT: g.screenshot(path=f"{OUT}/views-{view}-{w}-{scheme}.png")
                check(f"{name} {view}: no errors", not g.errs, g.errs); g.context.close()

        # A code review needs the person: it stands in that column, and a tap opens its page, not the sheet
        review = "PR: [PR 7](https://github.com/x/y/pull/7)\nBy: Sam\nSize: 2 files\n\nMia can invite people by number.\n\n## Approve\nIt does what it says.\n\n## Comments\n"
        item("rv", "review", title="Invites by number", body=review, yes="Approve it")
        numbers("with a review", "")
        g = page(); go(g); card = g.locator("#lane0 a.card[href='/t/rv']")
        check("a review is under Needs you, with who wrote it", "To review" in g.locator("#lane0").inner_text() and "Sam" in card.inner_text() and not g.locator("#lane0 .yes a[href='/t/rv']").count() and dict(g.evaluate(TABS))["Needs you"] == "5", (g.evaluate(TABS), card.inner_text()))
        card.click(); g.wait_for_url("**/t/rv"); check("and a tap opens its page", not g.locator(".peek").count()); g.context.close(); api("DELETE", "items/rv")

        # The switch, and links that land
        g = page(); go(g, "/all?project=Garden"); g.locator(".vsw a[aria-label=List]").tap(); g.wait_for_url("**view=list**"); g.wait_for_timeout(300)
        check("the switch keeps the project", "project=Garden" in g.url and g.locator(".only select").input_value() == "Garden" and not g.locator(".lanes").count(), g.url)
        go(g); check("and the list is what /all shows from then on", g.locator(".lane .gh").count() and not g.locator(".lanes").count())
        g.locator(".vsw a[aria-label=Columns]").tap(); g.wait_for_url("**view=columns"); go(g); check("and back", g.locator(".lanes").count() == 1)
        g.locator(".only [role=combobox]").tap(); g.locator(".only [role=option]", has_text="Recipes").tap(); g.wait_for_url("**project=Recipes"); g.wait_for_timeout(300)
        check("the project filter works in columns too", g.locator(".lanes").count() == 1 and dict(g.evaluate(TABS))["Needs you"] == "1" and not g.locator("details.machines").count(), g.evaluate(TABS))
        g.context.close()
        for view in ("columns", "list"):
            for w, h in ((390, 844), (320, 568), (1440, 900)):
                g = page(w, h, view=view); name = f"{view} {w}"
                for n, what in enumerate(("q1", "w1", "n1", "d0")):
                    go(g, f"/all#lane{n}"); first = f"#lane{n} a.card"
                    check(f"{name}: /all#lane{n} lands there", seen(g, first), g.locator(first).first.bounding_box())
                go(g, "/all#replies"); check(f"{name}: /all#replies lands on who waits for you", seen(g, "a.card[href='/t/r1']"), g.locator("a.card[href='/t/r1']").bounding_box())
                go(g, "/all?project=Recipes#lane2"); check(f"{name}: a project and a column together", seen(g, "a.card[href='/t/n1']") and not g.locator("a.card[href='/t/n2']").count())
                for q, words in (("sent=a1", "Sent: Yes"), ("later=a2", "Back "), ("replied=a3", "Marked as replied")):
                    i = q[-2:]
                    if i == "a1": item(i, "review"); post(g, i, "answer", {"choice": "0"})
                    if i == "a2": item(i, "review"); post(g, i, "later", {"in": "morning"})
                    if i == "a3": item(i, "queued", reply={"who": "Kim", "mine": True, "since": int(time.time() * 1000)}); post(g, i, "reply", {"do": "got"})
                    go(g, "/all?" + q); check(f"{name}: ?{q.split('=')[0]} says so", words in g.locator(".toast").inner_text() and g.locator(".calm").count() == 1, g.locator("body").inner_text()[:200])
                    api("DELETE", "items/" + i)
                check(f"{name}: no errors", not g.errs, g.errs); g.context.close()
        g = page(); item("only", "queued", "Solo"); [api("DELETE", "items/" + i) for i in ("q1", "q2", "y", "r1")]; go(g)
        check("nothing needs you: columns open on the first that holds something", g.evaluate(ON) == 1 and g.locator(".tabs a.on span").inner_text() == "Working", g.evaluate(ON))
        go(g, "/all#lane0"); check("but a link to one column stays there", g.evaluate(ON) == 0); g.context.close(); api("DELETE", "items/only"); fill()

        # The sheet over a card
        for w, h in ((390, 844), (320, 568), (1440, 900)):
            item("q1", "review", "Recipes", "Use the bigger photos in the list?"); item("q2", "review", title="Which day for the reminder?")
            g = page(w, h); go(g); name = f"sheet {w}"
            ids = g.locator("#lane0 [data-group='Needs you'] a.card").evaluate_all("l => l.map((a) => a.getAttribute('href').slice(3))")
            open_(g, ids[0]); check(f"{name}: a card opens it, the page stays", g.url == BASE + "/all" and g.evaluate(SIDEWAYS), g.url)
            if w >= 1200:
                s, m = g.locator(".peek").bounding_box(), g.locator("main").bounding_box()
                check(f"{name}: the panel stands beside the columns", m["x"] + m["width"] <= s["x"] + 1, (m, s))
            if OUT: g.screenshot(path=f"{OUT}/views-sheet-{w}.png")
            g.locator(".peek .opt[name=choice]").first.click(); turns(g, api("GET", "items/" + ids[1])["title"])
            check(f"{name}: after an answer the next one is there", g.locator(".peek").count() == 1 and g.locator(".toast").count() == 1 and g.evaluate("document.querySelector('.lanes') !== null"))
            g.go_back(); check(f"{name}: Back closes it", closed(g) and g.url == BASE + "/all", g.url)
            if w < 1000:
                check(f"{name}: to the same column, its tab marked", g.evaluate(ON) == 0 and g.locator(".tabs a").first.get_attribute("class") == "on", g.evaluate(ON))
                tab(g, 2); check(f"{name}: the tabs still work on the columns drawn again", g.evaluate(ON) == 2)
                open_(g, "n1"); g.keyboard.press("Escape"); check(f"{name}: a card further on closes to its own column", closed(g) and g.evaluate(ON) == 2 and g.evaluate("document.activeElement.getAttribute('href')") == "/t/n1", g.evaluate(ON))
            check(f"{name}: no errors", not g.errs, g.errs); g.context.close()

        # The tabs and Find stand in one place on every page, and the columns spread out around them, never under the panel
        SPOTS = "[...document.querySelectorAll('.tabbar a, main>nav .right')].map((e) => { const r = e.getBoundingClientRect(); return [Math.round(e.matches('a') ? r.left : r.right), Math.round(r.top)]; })"
        for w in (1000, 1200, 1440, 1920, 2560):
            g = page(w, 900); spots = []
            for path in ("/", "/all?view=list", "/all?view=columns"): go(g, path); spots.append(g.evaluate(SPOTS))
            check(f"{w}: Home, Tasks, Chat and Find do not move between the pages and the two views", len(spots[0]) == 4 and spots[0] == spots[1] == spots[2], spots)
            l = g.locator(".cols").bounding_box(); check(f"{w}: the columns stand in the middle and use the width", abs(l["x"] - (g.evaluate("document.documentElement.clientWidth") - l["x"] - l["width"])) <= 2 and l["width"] >= min(1280, w - 80) and g.evaluate(SIDEWAYS), l)
            if w >= 1200:
                g.locator(".lane a.card[href^='/t/']").first.click(); g.locator(".peek.in").wait_for(); g.wait_for_timeout(700)
                r, k = g.locator(".peek").bounding_box(), g.locator(".cols").bounding_box()
                check(f"{w}: with the panel open the columns end before it and start where they did", k["x"] + k["width"] <= r["x"] and abs(k["x"] - l["x"]) <= 1 and k["width"] >= 540 and g.evaluate(SIDEWAYS), (k, r)); OUT and g.screenshot(path=f"{OUT}/{w}-panel.png")
            check(f"{w}: no errors", not g.errs, g.errs); g.context.close()

        # Sessions, keys and no scripts
        g = page(); go(g); g.locator("details.machines summary").tap(); check("sessions unfold", g.locator("details.machines li a").first.is_visible())
        g.keyboard.press("Escape"); check("Esc folds them", not g.locator("details.machines[open]").count()); g.context.close()
        k = page(1440, 900); go(k); k.keyboard.press("ArrowDown"); k.keyboard.press("ArrowDown"); check("the arrows move through cards", k.evaluate("document.activeElement.matches('.card, .yes a')"), k.evaluate("document.activeElement.outerHTML.slice(0, 90)")); k.context.close()
        for w, h in ((390, 844), (1440, 900)):
            n = page(w, h, js=False); n.goto(BASE + "/all")
            n.locator(".vsw a[aria-label=List]").click(); n.wait_for_url("**view=list"); n.goto(BASE + "/all"); check(f"no scripts {w}: the switch is kept", not n.locator(".lanes").count())
            n.locator(".vsw a[aria-label=Columns]").click(); n.wait_for_url("**view=columns"); n.goto(BASE + "/all#lane2"); check(f"no scripts {w}: a column link lands", seen(n, "#lane2 a.card"))
            check(f"no scripts {w}: nothing goes sideways", n.evaluate(SIDEWAYS)); n.locator("a.card[href='/t/n1']").click(); n.wait_for_url("**/t/n1"); check(f"no scripts {w}: a card leads to its task", True); n.context.close()
    finally:
        for i in made: api("DELETE", "items/" + i)
        api("POST", "sessions", {"machine": {"id": "testmachine1", "name": "Laptop"}, "ended": [], "sessions": []})
        b.close()
print("FAILED" if fails else "ALL PASS", fails)
raise SystemExit(bool(fails))
