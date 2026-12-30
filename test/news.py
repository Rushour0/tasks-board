"""News on Home: a card for a stuck check and one for a new rule, with their buttons. Needs an empty local board.
Usage: BASE=http://localhost:8799 uv run --with playwright==1.58.0 python test/news.py [screenshot folder]"""
import glob, hashlib, hmac, json, os, sys, time, urllib.error, urllib.parse, urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE, CONF, OUT = os.environ.get("BASE", "http://localhost:8799"), Path.home() / ".config/review-board", sys.argv[1] if len(sys.argv) > 1 else None
assert "localhost" in BASE, "local board only"
PUB = (CONF / "publish.key").read_text().strip()
COOKIE = hmac.new((CONF / "view.key").read_text().strip().encode(), b"tasks-board-session-v1", hashlib.sha256).hexdigest()
exe = os.environ.get("CHROME_BIN") or next((f for f in glob.glob(os.path.expanduser("~/Library/Caches/ms-playwright/chromium_headless_shell-1208/*/*")) if f.endswith(("chrome-headless-shell", "headless_shell"))), None)
fails = 0


def check(name, ok, more=""):
    global fails
    fails += not ok
    print("ok  " if ok else "FAIL", name, "" if ok else str(more)[:700])


def api(method, path, d=None):
    q = urllib.request.Request(BASE + "/api/" + path, method=method, data=d and json.dumps(d).encode(), headers={"authorization": "Bearer " + PUB})
    return json.loads(urllib.request.urlopen(q, timeout=20).read() or b"null")


class Stay(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a): return None


def post(path, form, origin=BASE, cookie=COOKIE):
    q = urllib.request.Request(BASE + path, data=urllib.parse.urlencode(form).encode(), headers={"cookie": "board=" + cookie, "origin": origin})
    try:
        with urllib.request.build_opener(Stay).open(q, timeout=20) as r: return r.status, r.headers.get("location"), r.read().decode()
    except urllib.error.HTTPError as e: return e.code, e.headers.get("location"), e.read().decode()


now = lambda: int(time.time() * 1000)
M = lambda minutes: now() + minutes * 60_000
def one(name, ran=-200, **k):
    return {"name": name, "reads": "Mail", "often": "every hour", "lives": "", "ran": M(ran), "next": M(ran + 60), "late": M(ran + 90), "found": "Nothing new",
            "problem": "", "running": 0, "why": "", "chat": "", "task": "", "since": 0, "can": [], **k}
FINE = lambda: one("Recipe feed", ran=-1)
STUCK = lambda name="Club mail", since=-40, **k: one(name, problem="Its session waits for an OK", since=M(since), chat="session_01B", can=["fix", "pause"], **k)
def report(*checks): api("POST", "sessions", {"machine": {"id": "aaaaaaaaaaaa", "name": "Laptop"}, "sessions": [], "ended": [], "usage": [], "checks": list(checks)})
def rule(i, text, hours=1, by="typed", source=""): return {"id": i, "rule": text, "from": source, "short": "", "at": now() - int(hours * 3600_000), "by": by}
done = [0]
def learn(*rules, heard=(), off=False):
    done[0] = max(done[0], now() + 60_000)  # every tap made so far is in this list
    api("PUT", "learned", {"off": off, "done": done[0], "rules": list(rules), "heard": list(heard), "dropped": [], "own": []})
    done[0] = 0
def taps(): got = api("GET", "messages?after=999999&learn=1"); return got["taps"] if isinstance(got, dict) else []
def orders():
    got = api("GET", "messages?after=999999&machine=aaaaaaaaaaaa&checks=1")
    return got.get("orders", []) if isinstance(got, dict) else []


if api("GET", "items"): sys.exit("This board has tasks in it. Use an empty one.")
with sync_playwright() as p:
    b = p.chromium.launch(executable_path=exe)

    def page(w=390, h=844, scheme="dark", js=True):
        c = b.new_context(viewport={"width": w, "height": h}, has_touch=w < 700, is_mobile=w < 700, color_scheme=scheme, service_workers="block", java_script_enabled=js, reduced_motion="reduce")
        c.add_cookies([{"name": "board", "value": COOKIE, "url": BASE}]); g = c.new_page(); g.errs = []; g.on("pageerror", lambda e: g.errs.append(str(e))); return g

    def go(g, path="/"): g.goto("about:blank"); g.goto(BASE + path); g.wait_for_timeout(350)
    def shot(g, name):
        if OUT: g.screenshot(path=f"{OUT}/{name}.png")
    words = lambda l: " ".join(l.inner_text().split())
    cards = lambda g: g.locator(".nc h2").all_inner_texts()
    def press(g, name):
        with g.expect_navigation(): g.locator(".nc button, .toast button").filter(has_text=name).first.click()
        g.wait_for_load_state(); g.wait_for_timeout(350)
    def away(g, n=0):
        with g.expect_navigation(): g.locator(".nc .x button").nth(n).click()
        g.wait_for_load_state(); g.wait_for_timeout(350)

    for n, title in enumerate(("Print a recipe on one page", "Swipe between photos", "Shopping list from a recipe")):
        api("PUT", f"items/d{n}", {"state": "done" if not n else "building", "title": title, "summary": "Two ways compared", "project": "Recipe site", "asked": True})

    g = page()
    report(FINE()); learn(rule("old", "Keep it short.", 25), rule("add", "Added by hand.", 1, "page"), rule("chg", "Changed by hand.", 1, "changed"), rule("tid", "Tidied up.", 1, "tidy"), rule("kep", "Spoken and kept.", 1, "kept"))
    go(g); check("a quiet day: nothing at all, also with old, added, changed, tidied and kept rules", not g.locator(".news, .nc").count() and g.locator(".tile.asked").count() == 1, cards(g))
    shot(g, "quiet-390-dark")
    quiet_box = g.locator("form.talk").bounding_box()
    needs = g.locator("#needs").inner_text() if g.locator("#needs:visible").count() else ""

    learn(rule("r1", "Mails under five lines.", 23, source="too long"))
    go(g); check("a rule of 23 hours is news, with why and Undo", cards(g) == ["New rule: Mails under five lines."] and 'You: "too long"' in words(g.locator(".nc")) and g.locator(".nc .acts button").all_inner_texts() == ["Undo"], words(g.locator("main")))
    learn(rule("r1", "Mails under five lines.", 24.1)); go(g); check("after 24 hours it is not", not g.locator(".nc").count())
    learn(rule("r1", "Mails under five lines."), off=True); go(g); check("learning off: no card", not g.locator(".nc").count())

    learn(rule("r1", "Older rule.", 3), rule("r2", "Newer rule.", 1))
    report(FINE(), STUCK()); go(g)
    check("the stuck check first, then the newest rule, and one quiet line for the rest", cards(g) == ["Club mail is stuck", "New rule: Newer rule."] and g.locator(".rest-n").all_inner_texts() == ["1 more"] and g.locator(".rest-n").get_attribute("href") == "/learned", (cards(g), g.locator(".rest-n").all_inner_texts()))
    stuck = words(g.locator(".nc.warn"))
    check("stuck: since when and why, as on the Checks page", "Since " in stuck and " IST. Its session waits for an OK." in stuck or "Its session waits for an OK." in stuck and "Since " in stuck, stuck)
    check("stuck: Fix it and Open its session", g.locator(".nc.warn .acts :is(button, a)").all_text_contents() == ["Fix it", "Open its session"] and g.locator(".nc.warn .acts a").get_attribute("href") == "https://claude.ai/code/session_01B")
    check("Needs you does not change", (g.locator("#needs").inner_text() if g.locator("#needs:visible").count() else "") == needs and g.evaluate("document.body.dataset.count") == "0")
    g.locator(".nc .acts a").first.focus(); g.keyboard.press("ArrowDown")
    check("the arrows move through the cards", g.evaluate("!!document.activeElement.closest('.nc')"))
    shot(g, "cards-390-dark")

    report(STUCK("Club mail"), STUCK("Garden mail")); go(g)
    check("two stuck checks: one card and 1 more to /checks", cards(g)[0] == "Club mail is stuck" and g.locator(".nc.warn .rest-n").get_attribute("href") == "/checks")
    report(one("Allotment rota", problem="Its session was closed, so it stopped")); go(g)
    check("no fix and no session: what the Checks page offers", g.locator(".nc.warn .acts :is(button, a)").all_text_contents() == ["Ask Claude in Chat"], g.locator(".nc.warn .acts").inner_text())
    report(one("Job log", can=["run", "pause"])); go(g)
    check("a late one can be run", g.locator(".nc.warn .acts :is(button, a)").all_text_contents() == ["Run now"] and "It has not run." in words(g.locator(".nc.warn")))

    for js in (True, False):
        how = "with scripts" if js else "without scripts"
        g = page(js=js)
        report(FINE(), STUCK()); learn(rule("r1", "Mails under five lines.")); orders(); go(g)
        press(g, "Fix it")
        check(f"{how}: Fix it stays on Home and says it runs", g.url == BASE + "/" and "Running now" in words(g.locator(".nc.warn")) and not g.locator(".nc.warn .acts button").count(), (g.url, words(g.locator("main"))))
        check(f"{how}: the laptop gets the order once", orders() == [{"name": "Club mail", "act": "fix"}] and orders() == [])
        go(g); check(f"{how}: taken, it still says so", "Running now" in words(g.locator(".nc.warn")))
        report(FINE()); go(g); check(f"{how}: fixed, the card is gone", cards(g) == ["New rule: Mails under five lines."], cards(g))

        press(g, "Undo")
        check(f"{how}: Undo takes the rule away, with a note", not g.locator(".nc").count() and words(g.locator(".toast span")) == "Rule removed" and [(t["do"], t["id"]) for t in taps()] == [("del", "r1")], (words(g.locator("main")), taps()))
        press(g, "Put back")
        check(f"{how}: Put back brings it", [t["do"] for t in taps()] == ["del", "back"] and cards(g) == ["New rule: Mails under five lines."] and g.url == BASE + "/", (taps(), cards(g)))

        learn(heard=[rule("h1", "Garden news first.", by="heard")]); go(g)
        check(f"{how}: heard: Keep and No", cards(g) == ["Heard: Garden news first."] and g.locator(".nc .acts button").all_inner_texts() == ["Keep", "No"] and "Spoken" in words(g.locator(".nc")))
        press(g, "Keep"); check(f"{how}: Keep keeps it, and the card goes", not g.locator(".nc").count() and taps()[-1]["do"] == "keep", taps())
        learn(heard=[rule("h2", "Use big letters.", by="heard")]); go(g)
        press(g, "No"); check(f"{how}: No drops it", not g.locator(".nc").count() and taps()[-1]["do"] == "no" and g.locator(".toast").count() == 1, taps())

        learn(rule(f"p{int(js)}", "Put me away.")); report(STUCK(since=-50 if js else -60)); go(g)
        x = g.locator(".nc .x button").first
        check(f"{how}: the x says what it does and is 44 px", x.get_attribute("aria-label") == "Put away" and min(x.bounding_box()["width"], x.bounding_box()["height"]) >= 44, x.bounding_box())
        away(g); check(f"{how}: the check is put away", cards(g) == ["New rule: Put me away."], cards(g))
        away(g); check(f"{how}: and the rule", not g.locator(".nc").count() and g.url == BASE + "/", cards(g))
        other = page(1440, 900); go(other); check(f"{how}: on every device", not other.locator(".nc").count()); other.context.close()
        check(f"{how}: no errors", not g.errs, g.errs); g.context.close()

    g = page()
    learn()
    report(STUCK(since=-50)); go(g); check("the same stuck time stays away", not g.locator(".nc").count() or "Club mail" in cards(g)[0], cards(g))
    at = M(-30); report({**STUCK(), "since": at}); go(g); away(g)
    report({**STUCK(), "since": at}); go(g); check("put away, the same report does not bring it back", not g.locator(".nc").count())
    report(FINE()); report(STUCK(since=-2)); go(g); check("stuck again later, it is back", cards(g) == ["Club mail is stuck"], cards(g))

    status, _, body = post("/checks/act", {"machine": "aaaaaaaaaaaa", "name": "Club mail", "act": "run", "from": "home"})
    check("a press that is not offered says so on Home", status == 409 and "Nothing was done." in body and 'class="news"' in body, status)
    check("another site cannot put away", post("/away", {"key": "x"}, origin="https://evil.example")[0] == 403)
    check("nor somebody not signed in", post("/away", {"key": "x"}, cookie="nobody")[0] == 401)
    for n in range(45): post("/away", {"key": f"k{n}"})
    go(g); check("only the last 40 are kept: the check is back after 40 more", cards(g) == ["Club mail is stuck"], cards(g))

    XSS = "<img src=x onerror=alert(1)>"
    report(one(XSS[:40], problem="<s>broke</s>", can=["run"])); learn(rule("x1", "<script>alert(1)</script> " + XSS, source='"><b>hi</b>'))
    go(g)
    check("hostile words stay words", "<s>broke</s>" in words(g.locator(".nc.warn")) and "<script>alert(1)</script>" in words(g.locator(".nc.rule")) and not g.locator(".nc :is(img, s, b, script)").count() and not g.errs, words(g.locator(".news")))

    # An offline machine knows nothing: the page's own function, since a running board cannot be made to forget one in a test.
    import subprocess
    code = "import { homePage } from './src/pages.js'; const m = JSON.parse(require); " 
    code = "import { homePage } from './src/pages.js'; let s = ''; for await (const c of process.stdin) s += c; const m = JSON.parse(s); process.stdout.write(homePage([], { news: { machines: m, zone: 'UTC' } }));"
    for online, sent, want, name in ((True, 0, True, "online"), (False, 30, False, "offline"), (True, 16, False, "no news for 16 minutes")):
        m = [{"id": "a", "name": "Laptop", "online": online, "sent": M(-sent), "seen": M(-sent), "checks": [STUCK()]}]
        r = subprocess.run(["node", "--input-type=module", "-e", code], input=json.dumps(m), capture_output=True, text=True, cwd=Path(__file__).resolve().parent.parent)
        check(f"{name}: {'a card' if want else 'no card'}", r.returncode == 0 and ('class="news"' in r.stdout) == want, r.stderr)

    # Heights: two cards, more of each kind, and something waiting for a typed yes.
    LOOK = """() => {
      const root = document.documentElement, box = (s) => document.querySelector(s)?.getBoundingClientRect(), talk = box('form.talk'), news = box('.news'), bar = box('.tabbar');
      const cut = [...document.querySelectorAll('.nc, .nc *')].filter((e) => e.checkVisibility() && !e.matches('.two, .two *, svg, svg *') && (e.scrollWidth > e.clientWidth + 1 && e.clientWidth)).map((e) => e.className);
      return { down: root.scrollHeight - innerHeight, side: root.scrollWidth - innerWidth, talk: [talk.top, talk.bottom], under: news.bottom - talk.top, cut,
        views: [...document.querySelectorAll('.views>section:first-child')].map((e) => e.scrollHeight - e.clientHeight),
        small: [...document.querySelectorAll('.nc :is(a, button)')].map((e) => e.getBoundingClientRect()).filter((r) => r.height < 43.5 || r.width < 43.5).length, bar: bar && innerWidth < 700 ? talk.bottom - bar.top : 0 }; }"""
    for yes in (False, True):
        if yes: api("PUT", "items/yes", {"state": "queued", "title": "Release the recipe site", "yes": "Put the new list live", "project": "Recipe site"})
        for w, h in ((320, 568), (360, 740), (390, 844), (1440, 900)):
            for scheme in ("dark", "light"):
                f = page(w, h, scheme); name = f"{w}x{h} {scheme}{' with a typed yes' if yes else ''}"
                report(FINE()); learn(); go(f); was = f.locator("form.talk").bounding_box()
                for more in (False, True):
                    report(STUCK(since=-7 - len(scheme) - w % 97 - 100 * yes - more), *([STUCK("Garden mail")] if more else []))
                    learn(rule(f"a{w}{scheme}{yes}{more}", "Mails under five lines.", source="you made two mails shorter today"), *([rule("z", "Older one.", 5)] if more else []))
                    go(f); m = f.evaluate(LOOK); tag = name + (", more of each" if more else "")
                    check(f"{tag}: two cards, no scrolling, the box stays", f.locator(".nc").count() == 2 and m["down"] <= 0 and m["side"] <= 0 and m["under"] <= 1 and abs(m["talk"][0] - was["y"]) <= 1 and m["bar"] <= 1 and all(v <= 1 for v in m["views"]), (m, was))
                    check(f"{tag}: nothing cut, 44 px, no errors", not m["cut"] and not m["small"] and not f.errs, (m, f.errs))
                    shot(f, f"cards-{w}-{scheme}{'-yes' if yes else ''}{'-more' if more else ''}")
                f.context.close()
    # The longest words there can be. The words of the typed yes are never cut.
    api("PUT", "items/yes", {"state": "queued", "title": "Release the recipe site with the long shopping list that groups by shop and aisle", "yes": "Put the new shopping list with every shop and aisle live for everybody right now", "project": "Recipe site"})
    long = STUCK("The weekly look through all old recipes"); long["problem"] = "Its session is waiting for an answer that only you can give, so nothing is read"
    for js in (True, False):
        for w, h in ((320, 568), (360, 740)):
            f = page(w, h, "light", js); report(long, STUCK("Garden mail"))
            learn(rule(f"long{w}{int(js)}", ("Mails to the club stay under five short lines and " * 3)[:120], source=("please keep these much shorter " * 3)[:80]), rule("z2", "Older one.", 5))
            go(f); m = f.evaluate(LOOK) if js else None
            if js:
                whole = f.evaluate("(() => { const e = document.querySelector('.yes .words'); return e.scrollHeight - e.clientHeight; })()")
                check(f"{w}x{h} longest words: no scrolling, nothing under the box, the yes words whole", f.locator(".nc").count() == 2 and m["down"] <= 0 and m["side"] <= 0 and m["under"] <= 1 and m["bar"] <= 1 and whole <= 1 and not m["small"], m)
            else:
                over = f.evaluate("(() => { const m = document.querySelector('main'); return [m.scrollHeight - m.clientHeight, document.querySelector('.news').getBoundingClientRect().bottom - document.querySelector('form.talk').getBoundingClientRect().top]; })()")
                check(f"{w}x{h} longest words without scripts: fits", over[0] <= 1 and over[1] <= 1, over)
            shot(f, f"long-{w}-{'js' if js else 'nojs'}"); f.context.close()
    learn(); report(FINE())
    b.close()
sys.exit(1 if fails else 0)
