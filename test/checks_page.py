"""Checks: the one line on the home page and Everything, and the page behind it. Needs an empty local board.
Usage: BASE=http://localhost:8799 python3.14 test/checks_page.py [screenshot folder]"""
import hashlib, hmac, json, os, subprocess, sys, time, urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
BASE, CONF, OUT = os.environ.get("BASE", "http://localhost:8799"), Path.home() / ".config/review-board", sys.argv[1] if len(sys.argv) > 1 else None
assert "localhost" in BASE, "local board only"
KEY = (CONF / "publish.key").read_text().strip()
COOKIE = hmac.new((CONF / "view.key").read_text().strip().encode(), b"tasks-board-session-v1", hashlib.sha256).hexdigest()
fails = 0
def check(name, ok, more=""):
    global fails
    fails += not ok
    print("ok  " if ok else "FAIL", name, "" if ok else str(more)[:600])


def api(method, path, body=None):
    q = urllib.request.Request(BASE + "/api/" + path, method=method, data=body and json.dumps(body).encode(), headers={"authorization": "Bearer " + KEY})
    return json.loads(urllib.request.urlopen(q, timeout=20).read() or b"null")


now = lambda: int(time.time() * 1000)
M = lambda minutes: now() + minutes * 60_000
def one(name, ran=-20, every=60, **k):
    at = M(ran) if ran else 0
    return {"name": name, "reads": "Mail", "often": "every hour", "lives": "", "ran": at, "next": at + every * 60_000 if at else 0, "late": at + (every + 30) * 60_000 if at else 0,
            "found": "Nothing new" if ran else "", "problem": "", "running": 0, "why": "", "chat": "", "task": "", **k}
def report(*checks, machine="aaaaaaaaaaaa", name="Laptop", usage=()): api("POST", "sessions", {"machine": {"id": machine, "name": name}, "sessions": [], "ended": [], "usage": list(usage), "checks": list(checks)})


# States a running board cannot be put in: an old report. Straight from the page's own functions.
def render(machines):
    code = "import {checksPage, checksLine, checkState} from './src/pages.js'; let s='';for await(const c of process.stdin)s+=c; const m=JSON.parse(s); console.log(JSON.stringify({page:checksPage(m,'Asia/Kolkata','x',new Set()),line:checksLine(m),states:m.flatMap(x=>x.checks.map(c=>checkState(c,x,Date.now())))}))"
    r = subprocess.run(["node", "--input-type=module", "-e", code], input=json.dumps(machines), capture_output=True, text=True, cwd=ROOT)
    return json.loads(r.stdout) if r.returncode == 0 else {"page": r.stderr, "line": r.stderr, "states": []}
machine = lambda *c, online=True, sent=0, name="Laptop": {"name": name, "online": online, "seen": M(-sent), "sent": M(-sent), "checks": list(c)}
late, bad = one("Late one", ran=-200), one("Bad one", problem="Its timer was removed")
r = render([machine(one("A"), late, bad, one("Going", ran=-200, running=M(-1)))])
check("state: ok, late, failed, and a running one is not late", r["states"] == ["ok", "late", "failed", "ok"], r)
r = render([machine(one("A"), late, bad, online=False, sent=30)])
check("state: a machine that is off knows nothing", r["states"] == ["unknown"] * 3, r)
check("offline: said once, and never late or on time", "Laptop is offline, so this is not known. Last heard " in r["page"] and "has not run" not in r["page"] and "on time" not in r["line"] + r["page"] and "Its timer" not in r["page"], r["page"][-1500:])
check("offline: the line says unknown", "Checks unknown" in r["line"] and "need" not in r["line"], r["line"])
r = render([machine(late, sent=16)])
check("a report older than 15 minutes is unknown too", r["states"] == ["unknown"] and "No news from Laptop since " in r["page"], r["page"][-1500:])
check("10 minutes old is still known", render([machine(late, sent=11)])["states"] == ["late"])
r = render([machine(one("A")), machine(one("B"), online=False, sent=60, name="Desk")])
check("one machine unknown: not claimed as all on time", "Checks unknown" in r["line"] and "on time" not in r["line"], r["line"])
check("one machine unknown and one stopped: the stopped one is said", "1 check needs a look" in " ".join(__import__("re").sub("<[^>]+>", "", render([machine(late), machine(one("B"), online=False, name="Desk")])["line"]).split()))
check("no checks: no line", render([machine()])["line"] == "")

if api("GET", "items"): sys.exit("This board has tasks in it. Use an empty one.")
CHECKS = lambda: [one("Shop mail", found="3 new orders", task="ship-the-cake", lives="In the morning session"), one("Recipe feed", every=2, ran=-1, reads="Recipes", often="every 2 min", found="12 new"),
                  one("Menu digest", ran=-60 * 30, every=60 * 48, often="daily at 7:00 PM", found="Nothing new", task="no-such-task"), one("Price log", ran=0, next=M(40), late=M(70)),
                  one("Tool loans", running=M(-2), found="Finished")]
LATE = one("Garden mail", ran=-200, why="Its session is busy with other work", chat="session_01A")
FAILED = one("Allotment rota", problem="Its session was closed, so it stopped", ran=-90)
usage = [{"account": "personal", "at": now(), "limits": [{"kind": "session", "of": "", "left": 94, "resets": M(200)}, {"kind": "week", "of": "", "left": 51, "resets": M(2000)}]},
         {"account": "work", "at": now(), "limits": [{"kind": "week", "of": "", "left": 12, "resets": M(2000)}]}]
words = lambda l: " ".join(l.inner_text().split())
try:
    with sync_playwright() as p:
        b = p.chromium.launch()
        def phone(w=390, h=844, scheme="dark"):
            c = b.new_context(viewport={"width": w, "height": h}, has_touch=w < 1000, is_mobile=w < 1000, device_scale_factor=2, color_scheme=scheme, service_workers="block")
            c.add_cookies([{"name": "board", "value": COOKIE, "url": BASE}]); g = c.new_page(); g.errs = []; g.on("pageerror", lambda e: g.errs.append(str(e))); return g
        def shot(g, name): OUT and g.screenshot(path=f"{OUT}/{name}.png")
        api("PUT", "items/ship-the-cake", {"project": "Recipe site", "title": "Ship the cake page", "state": "done", "silent": True})
        report(usage=usage)
        g = phone(); line = g.locator(".checks-line:visible")
        for where in ("/", "/all"):
            g.goto(BASE + where); check(f"{where}: no checks, no line", not line.count())
        g.goto(BASE + "/checks"); check("and the page says why", "Nothing here yet." in g.locator("main").inner_text() and g.locator("h1").inner_text() == "Checks" and g.title() == "Checks")
        SIZE = "[document.querySelector('.views').clientHeight, document.querySelector('.dots').getBoundingClientRect().top]"
        g.goto(BASE + "/"); g.wait_for_timeout(300); before = g.evaluate(SIZE)

        report(*CHECKS(), usage=usage)
        g.goto(BASE + "/"); g.wait_for_timeout(300)
        check("home: all on time, in words", line.count() == 1 and words(line) == "5 on time" and line.get_attribute("aria-label") == "5 checks on time" and line.get_attribute("href") == "/checks", line.all_inner_texts())
        check("home: it adds no height", g.evaluate(SIZE) == before, (before, g.evaluate(SIZE)))
        g.goto(BASE + "/all"); check("Everything: all on time", words(line) == "5 checks on time", line.all_inner_texts()); shot(g, "all-ok-390")
        for where in ("/chat", "/usage", "/t/ship-the-cake"):
            g.goto(BASE + where); check(f"{where}: no line", not line.count())
        report(CHECKS()[0], usage=usage); g.goto(BASE + "/all"); check("one is one", words(line) == "1 check on time", line.all_inner_texts())
        report(*CHECKS(), usage=usage)
        g.goto(BASE + "/all"); line.tap(); g.wait_for_url("**/checks")
        rows = g.locator("details.check")
        check("a tap opens the page: one closed row for each", rows.count() == 5 and not g.locator("details.check[open]").count() and not g.locator(".check.bad").count())
        hs = [rows.nth(n).locator("summary").bounding_box()["height"] for n in range(5)]
        check("one line each, big enough to tap", all(44 <= h < 60 for h in hs), hs)
        g.keyboard.press("ArrowDown"); g.keyboard.press("ArrowDown"); g.keyboard.press("Enter"); g.wait_for_timeout(100)
        check("the arrows move through the rows and Enter opens one", rows.nth(1).get_attribute("open") is not None and g.locator("details.check[open]").count() == 1)
        g.keyboard.press("Enter"); g.wait_for_timeout(100); check("and closes it", not g.locator("details.check[open]").count())
        text = [words(rows.nth(n).locator("summary")) for n in range(5)]
        check("name, what it found, when", text[0].startswith("Shop mail 3 new orders ") and text[0].endswith("M") and "Running now" in text[4] and text[3] == "Price log Not run yet", text)
        check("yesterday and older are said short", text[2].endswith("Yesterday") or text[2].split()[-1] in "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(), text[2])
        check("a task link only where the board has the task", g.locator(".check a[href='/t/ship-the-cake']").count() == 1 and g.locator("a[href='/t/no-such-task']").count() == 0 and g.locator(".check a[href^='/t/']").count() == 1)
        link = g.locator(".check a[href='/t/ship-the-cake']")
        check("the link is big enough to tap", link.bounding_box()["height"] >= 44, link.bounding_box())
        rows.nth(0).locator("summary strong").tap(); more = words(rows.nth(0).locator(".told"))
        check("folded: how often, next, where it lives, last run", more.startswith("Mail, every hour. Next about ") and " IST" in more and "In the morning session. Last ran " in more, more)
        a_, z_ = (rows.nth(0).locator(".told p").nth(n).bounding_box() for n in (0, 1))
        check("folded: one line under the other", z_["y"] >= a_["y"] + a_["height"] - 1 and abs(z_["x"] - a_["x"]) < 1, (a_, z_)); shot(g, "checks-open-390")
        rows.nth(0).locator("summary strong").tap(); check("and folds again", not g.locator("details.check[open]").count())
        link.tap(); g.wait_for_url("**/t/ship-the-cake"); check("the link goes to the task", True)

        report(*CHECKS(), LATE, FAILED, usage=usage)
        g.goto(BASE + "/"); g.wait_for_timeout(300)
        check("home: two need a look", line.get_attribute("aria-label") == "2 checks need a look" and words(line) == "2 need a look" and "warn" in line.get_attribute("class"), (line.all_inner_texts(), line.get_attribute("aria-label")))
        g.goto(BASE + "/all"); check("Everything: the same", words(line) == "2 checks need a look" and line.locator("svg").count() == 1, line.all_inner_texts())
        g.goto(BASE + "/checks"); blocks = g.locator(".check.bad")
        first = g.locator(".check").first
        check("late and failed come first, shown open", blocks.count() == 2 and "bad" in first.get_attribute("class") and blocks.nth(0).evaluate("e => e.tagName") == "SECTION", blocks.all_inner_texts())
        a, z = words(blocks.nth(0)), words(blocks.nth(1))
        check("late: when it was due and why", "Garden mail Due " in a and "IST and it has not run. Its session is busy with other work." in a.replace("IST yesterday", "IST"), a)  # yesterday: just after midnight
        check("late: open its session", blocks.nth(0).locator("a").get_attribute("href") == "https://claude.ai/code/session_01A" and "Open its session" in a)
        check("failed: the reason and the last run", "Allotment rota Its session was closed, so it stopped. Last ran " in z and blocks.nth(1).locator("a").get_attribute("href") == "/chat" and "Ask Claude in Chat" in z, z)
        report(one("<b>x</b>", found="<i>y</i>", lives="<script>alert(1)</script>"), one("Bad <u>", problem="<s>broke</s>"), usage=usage)
        g.goto(BASE + "/checks"); g.evaluate("document.querySelectorAll('details').forEach(d => d.open = true)")
        t = g.locator("main").inner_text(); check("html from the settings stays text", all(x in t for x in ("<b>x</b>", "<i>y</i>", "<script>alert(1)</script>", "Bad <u>", "<s>broke</s>")) and not g.locator("main :is(b,i,u,s,script)").count(), t)
        report(usage=usage); report(CHECKS()[0], machine="bbbbbbbbbbbb", name="Desk")
        g.goto(BASE + "/checks"); check("two machines: the lists are joined", g.locator("details.check").count() == 1)
        report(machine="bbbbbbbbbbbb", name="Desk")

        NAMES = [one("A long name for the shop mail check", found="Twelve new orders came in since the last look", task="ship-the-cake"), *CHECKS(), LATE, FAILED]
        report(*NAMES, usage=usage)
        for w, h, s in ((320, 568, "light"), (320, 568, "dark"), (390, 844, "light"), (390, 844, "dark"), (1280, 800, "dark"), (1280, 800, "light")):
            g = phone(w, h, s); name = f"{w} {s}"
            g.goto(BASE + "/"); g.wait_for_timeout(400)
            m = g.evaluate("""(() => { const d = document.querySelector('.dots').getBoundingClientRect(), a = [...document.querySelectorAll('.dots a')], l = [...document.querySelectorAll('.checks-line')].find((e) => e.checkVisibility()), r = l.getBoundingClientRect(), main = document.querySelector('main').getBoundingClientRect();
              return { wide: document.documentElement.scrollWidth - innerWidth, tall: document.documentElement.scrollHeight - innerHeight, middle: (a[0].getBoundingClientRect().left + a[2].getBoundingClientRect().right) / 2 - (main.left + main.width / 2), gap: r.left - a[2].getBoundingClientRect().right,
                right: main.right - 20 - r.right, off: (r.top + r.height / 2) - ((k) => k.top + k.height / 2)(innerWidth < 700 ? d : document.querySelector('.left-line').getBoundingClientRect()), cut: l.scrollWidth - l.clientWidth, high: r.height,
                touch: document.elementFromPoint(r.left + r.width / 2, r.top - 5) === l || l.contains(document.elementFromPoint(r.left + r.width / 2, r.top - 5)) }; })()""")
            check(f"home {name}: fits, dots in the middle, the line at the right of {'them' if w < 700 else 'the usage'}", m["wide"] <= 0 and m["tall"] <= 1 and abs(m["middle"]) <= 1 and (w >= 700 or m["gap"] >= 0) and abs(m["right"]) <= 1 and abs(m["off"]) <= 1.5 and m["cut"] <= 0 and m["high"] >= 32 and not g.errs, (m, g.errs))
            check(f"home {name}: a taller touch area", m["touch"], m); shot(g, f"home-{w}-{s}")
            g.locator(".dots a").nth(2).click(); g.wait_for_timeout(700); check(f"home {name}: the dots still work", g.locator(".dots a[aria-current]").get_attribute("aria-label") == "Sessions")
            g.goto(BASE + "/all"); g.wait_for_timeout(300)
            u, l = g.locator(".left-line").bounding_box(), g.locator(".checks-line").bounding_box()
            placed = abs((u["y"] + u["height"] / 2) - (l["y"] + l["height"] / 2)) <= 2 and l["x"] > u["x"] + u["width"] - 1 if w >= 1000 else l["y"] >= u["y"] + u["height"] - 1
            check(f"Everything {name}: {'beside' if w >= 1000 else 'under'} the usage line", placed and l["x"] + l["width"] <= w and g.evaluate("document.documentElement.scrollWidth <= innerWidth"), (u, l)); shot(g, f"all-{w}-{s}")
            check(f"Everything {name}: the buttons at the top keep their place", abs(g.evaluate("document.querySelector('main>nav').getBoundingClientRect().right - document.querySelector('main>nav .right').getBoundingClientRect().right")) <= 1)
            g.goto(BASE + "/checks"); g.wait_for_timeout(300)
            over = g.evaluate("[...document.querySelectorAll('main, main .check, main .check summary, main .check strong')].filter(e => e.scrollWidth > e.clientWidth + 1 && e.clientWidth).map(e => e.tagName + ' ' + e.textContent.slice(0, 30))")
            check(f"checks {name}: nothing runs over or is cut", not over and g.evaluate("document.documentElement.scrollWidth <= innerWidth") and not g.errs, (over, g.errs)); shot(g, f"checks-{w}-{s}")
            g.evaluate("document.querySelectorAll('details').forEach(d => d.open = true)"); check(f"checks {name}: nor when unfolded", g.evaluate("document.documentElement.scrollWidth <= innerWidth")); shot(g, f"checks-unfolded-{w}-{s}")
            g.context.close()
        for w in (320, 390):
            report(*CHECKS(), usage=usage); g = phone(w, 568, "dark"); g.goto(BASE + "/"); g.wait_for_timeout(300)
            m = g.evaluate("(() => { const a = document.querySelectorAll('.dots a'), l = [...document.querySelectorAll('.checks-line')].find((e) => e.checkVisibility()); return [l.getBoundingClientRect().left - a[2].getBoundingClientRect().right, l.scrollWidth - l.clientWidth]; })()")
            check(f"home {w}: the on time words fit beside the dots", m[0] >= 0 and m[1] <= 0, m); shot(g, f"home-ok-{w}"); g.context.close()
        report(*CHECKS(), usage=usage); g = phone(320, 568); g.goto(BASE + "/"); g.locator(".note").wait_for()
        check("on a small screen the short note lies over the line", g.evaluate("(() => { const n = document.querySelector('.note'), l = [...document.querySelectorAll('.checks-line')].find((e) => e.checkVisibility()).getBoundingClientRect(), a = n.getBoundingClientRect(); n.style.pointerEvents = 'auto'; return a.right > l.left && n.contains(document.elementFromPoint((Math.max(a.left, l.left) + Math.min(a.right, l.right)) / 2, (Math.max(a.top, l.top) + Math.min(a.bottom, l.bottom)) / 2)); })()"))
        g.locator(".note").wait_for(state="detached"); shot(g, "home-calm-320"); g.context.close()
        g = phone(390, 844); g.goto(BASE + "/"); g.locator(".note").wait_for(); n, l = g.locator(".note").bounding_box(), g.locator(".checks-line:visible").bounding_box()
        check("on a tall one it stays clear of the line", n["y"] + n["height"] <= l["y"], (n, l)); shot(g, "home-note-390"); g.context.close()
        g = phone(); g.goto(BASE + "/all"); g.locator(".checks-line").tap(); g.wait_for_url("**/checks"); g.locator("nav .back").tap(); g.wait_for_url("**/all"); check("Back goes to the list it was opened from", True)
        c = b.new_context(); r = c.request.get(BASE + "/checks"); check("signed out: nothing to see", r.status == 401 and "Garden mail" not in r.text())
        b.close()
finally:
    report(); report(machine="bbbbbbbbbbbb", name="Desk")
    for i in api("GET", "items"): api("DELETE", "items/" + i["id"])
print("FAILED" if fails else "ALL PASS", fails); sys.exit(bool(fails))
