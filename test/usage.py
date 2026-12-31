"""How much is left on each Claude account: reading Claude Code's own words, and showing it. Needs an empty local board.
Usage: BASE=http://localhost:8799 python3.14 test/usage.py [screenshot folder]"""
import datetime, hashlib, hmac, json, os, re, sys, tempfile, time, urllib.request
from pathlib import Path
from zoneinfo import ZoneInfo
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "agent")); sys.dont_write_bytecode = True
import usage as U

BASE, CONF, OUT = os.environ.get("BASE", "http://localhost:8799"), Path.home() / ".config/review-board", sys.argv[1] if len(sys.argv) > 1 else None
assert "localhost" in BASE, "local board only"
KEY = (CONF / "publish.key").read_text().strip()
COOKIE = hmac.new((CONF / "view.key").read_text().strip().encode(), b"tasks-board-session-v1", hashlib.sha256).hexdigest()
fails = 0
def check(name, ok, more=""):
    global fails
    fails += not ok
    print("ok  " if ok else "FAIL", name, "" if ok else more)


zone = ZoneInfo("Asia/Calcutta"); at = lambda *a: int(datetime.datetime(*a, tzinfo=zone).timestamp() * 1000); now = at(2026, 12, 28, 15, 0) / 1000
SAID = """You are currently using your subscription to power your Claude Code usage

Current session: 4% used · 5m of 5h · resets Dec 28 at 7:20pm (Asia/Calcutta)
Current week (all models): 49% used · day 6 of 7 · resets Jan 4, 2027 at 12am (Asia/Calcutta)
Current week (Fable): 100% used · resets Jan 3 at 11:30am (Asia/Calcutta)

Last 24h · 534 requests
  78%  Start fresh when you switch tasks"""
r = U.parse(SAID, now)
check("reads each limit, and nothing else", [(l["kind"], l["of"], l["left"]) for l in r] == [("session", "", 96), ("week", "", 51), ("week", "Fable", 0)], r)
check("and when it is full again, also next year", [l["resets"] for l in r] == [at(2026, 12, 28, 19, 20), at(2027, 1, 4, 0, 0), at(2027, 1, 3, 11, 30)], r)
check("a time alone is the next one", U.parse("Current session: 9% used · resets 2am (Asia/Calcutta)", now)[0]["resets"] == at(2026, 12, 29, 2, 0))
check("other words give nothing", U.parse("You are using an API key", now) == [])
d = Path(tempfile.mkdtemp()); fake = d / "claude"; log = d / "log"
fake.write_text(f'#!/bin/sh\necho "${{CLAUDE_CONFIG_DIR:-main}} $*" >> {log}\n[ -e {d}/broken ] && exit 1\necho "Current week (all models): 10% used · resets Jan 4, 2099 at 1pm (Asia/Calcutta)"\n'); fake.chmod(0o755)
u = U.Usage(str(fake), [(d / ".claude", "personal"), (d / ".claude-work", "work")], {"PATH": os.environ["PATH"]}, 600); first = u.look(); u.look()
said = log.read_text().splitlines()
check("each account is asked once in ten minutes, with its own folder", len(said) == 2 and said[0].startswith("main ") and said[1].startswith(str(d / ".claude-work")) and [(a["account"], a["limits"][0]["left"]) for a in first] == [("personal", 90), ("work", 90)], said)
check("by the usage command only, nothing is saved", all(s.endswith("/usage") and "--no-session-persistence" in s for s in said), said)
(d / "broken").touch(); u.at = 0; check("a failed look keeps the last reading and its time", u.look() == first)
u.every = u.at = 0; n = len(log.read_text().splitlines()); u.look(); check("it can be switched off", len(log.read_text().splitlines()) == n)


def api(method, path, body=None):
    q = urllib.request.Request(BASE + "/api/" + path, method=method, data=body and json.dumps(body).encode(), headers={"authorization": "Bearer " + KEY})
    return json.loads(urllib.request.urlopen(q, timeout=20).read() or b"null")


ms = lambda hours: int((time.time() + hours * 3600) * 1000)
# A new board asks what you are working on first. This test is about a board in use, so that page is skipped.
urllib.request.urlopen(urllib.request.Request(BASE + "/start", b"do=skip", {"cookie": "board=" + COOKIE, "origin": BASE}), timeout=20)


def report(*usage, sessions=(), machine="aaaaaaaaaaaa"): api("POST", "sessions", {"machine": {"id": machine, "name": "Laptop"}, "sessions": list(sessions), "ended": [], "usage": list(usage)})
def account(name, *limits, ago=0): return {"account": name, "at": ms(-ago), "limits": [{"kind": k, "of": o, "left": n, "resets": ms(h)} for k, o, n, h in limits]}


if api("GET", "items"): sys.exit("This board has tasks in it. Use an empty one.")
busy = [{"id": f"s{n}", "name": f"Session number {n} with a long name", "busy": True, "started": ms(-1)} for n in range(6)]
with sync_playwright() as p:
    b = p.chromium.launch()
    def phone(w=390, h=844, scheme="dark"):
        c = b.new_context(viewport={"width": w, "height": h}, has_touch=True, is_mobile=True, device_scale_factor=2, color_scheme=scheme, service_workers="block")
        c.add_cookies([{"name": "board", "value": COOKIE, "url": BASE}]); g = c.new_page(); g.errs = []; g.on("pageerror", lambda e: g.errs.append(str(e))); return g
    g = phone(); g.goto(BASE + "/"); check("no reading: no line", not g.locator(".left-line").count())
    g.goto(BASE + "/usage"); check("and the page says why", "Nothing here yet" in g.locator("main").inner_text())
    personal, work = account("personal", ("session", "", 94, 4), ("week", "", 51, 27)), account("work", ("week", "", 12, 160), ("week", "Fable", 3, 160))
    line = g.locator(".left-line"); words = lambda: " ".join(line.inner_text().split()).removeprefix("Claude usage left "); ALL = "Personal 5h 94% wk 51% Work wk 12%"
    report(personal, work, sessions=busy[:2]); g.goto(BASE + "/"); check("the home page shows both limits of both accounts, as Claude counts them", words() == ALL, words())
    check("two accounts and the counters share one row", (lambda l, r: l["height"] <= 46 and r["y"] < l["y"] + l["height"])(line.bounding_box(), g.locator("nav .right").bounding_box()), (line.bounding_box(), g.locator("nav .right").bounding_box()))
    check("little left is marked, the rest is not", g.locator(".left-line b.low").all_inner_texts() == ["12%"])
    for n in range(3):
        g.locator(".dots a").nth(n).tap(); g.wait_for_timeout(700); box = line.bounding_box(); check(f"home view {n + 1}: the line stays at the top", box["x"] >= 0 and box["y"] < 100 and box["height"] >= 32, box); OUT and g.screenshot(path=f"{OUT}/view-{n + 1}.png")
    line.tap(); g.wait_for_url("**/usage"); text = g.locator("main").inner_text()
    check("a tap shows every limit and when it is full again", all(t in text for t in ("5 hours", "94% left", "51% left", "Week, Fable only", "3% left", "Full again tomorrow", "Checked")), text); OUT and g.screenshot(path=f"{OUT}/usage-page.png")
    g_ = [x for x in g.locator(".use .gauge, .use .gauge i").evaluate_all("l => l.map(e => e.getBoundingClientRect().width)")]
    check("the bars there are as long as the numbers", abs(g_[1] / g_[0] - .94) < .02 and abs(g_[3] / g_[2] - .51) < .02, g_)
    api("PUT", "items/q", {"project": "Recipe site", "title": "Which colour?", "state": "review", "options": ["Blue", "Red"], "pick": 0, "why": "w", "silent": True})
    api("PUT", "items/d", {"project": "Recipe site", "title": "Finished thing", "state": "done", "silent": True})
    for where in ("/t/q", "/t/d"):  # a question and a task keep only Back and the counts at the top
        g.goto(BASE + where); g.wait_for_timeout(200); check(f"{where}: no usage line on a question or a task", line.count() == 0, line.all_inner_texts())
    for where in ("/", "/chat", "/all", "/all?project=Recipe%20site"):
        g.goto(BASE + where); g.wait_for_timeout(200); check(f"{where}: the numbers are at the top, one tap from the details", line.count() == 1 and words() == ALL and line.get_attribute("href") == "/usage" and line.bounding_box()["y"] < 100, line.all_inner_texts()); OUT and g.screenshot(path=f"{OUT}/line{re.sub('[^a-z]+', '-', where)}.png")
    report(); g.goto(BASE + "/chat"); g.wait_for_timeout(300); check("Chat opened before the first reading: no line", not line.count())
    again = lambda: (g.evaluate("document.dispatchEvent(new Event('visibilitychange'))"), g.wait_for_timeout(900))
    report(personal, work); again(); check("it appears in an open Chat by itself", line.count() == 1 and words() == ALL, line.all_inner_texts())
    report(account("personal", ("session", "", 90, 4), ("week", "", 50, 27)), work); again(); check("and follows the newest numbers", line.count() == 1 and "5h 90% wk 50%" in words(), line.all_inner_texts()); report(personal, work, sessions=busy[:2])
    api("DELETE", "items/q"); api("PUT", "items/y", {"project": "Recipe site", "title": "Put the menu live?", "state": "building", "yes": "Put the menu live", "silent": True})
    for w, h in ((390, 844), (390, 664), (320, 568)):
        f = phone(w, h); f.goto(BASE + "/"); f.wait_for_timeout(400); l = f.locator(".left-line"); check(f"{w} by {h}: a waiting yes does not push the numbers away", f.locator(".yes").count() > 0 and l.count() == 1 and l.is_visible() and l.bounding_box()["y"] < 100); OUT and f.screenshot(path=f"{OUT}/yes-{w}-{h}.png"); f.context.close()
    api("DELETE", "items/y"); api("DELETE", "items/d")
    report(account("personal", ("week", "", 40, 27), ago=1), machine="bbbbbbbbbbbb"); g.goto(BASE + "/"); check("two laptops, one account: the newest reading counts", words() == ALL, words())
    report(account("personal", ("session", "", 0, -1), ("week", "", 51, 27), ago=3), account("<b>x</b>", ("week", "", 70, 27)), machine="bbbbbbbbbbbb"); report()
    g.goto(BASE + "/"); check("a limit that was reset since does not count, an old reading says so, html stays text", "0%" not in words().split() and "51%" in words() and "3 h ago" in words() and "<b>x</b>" in words(), words())
    report(account("personal", ("week", "", 0, -1), ago=3), machine="bbbbbbbbbbbb"); g.goto(BASE + "/"); check("nothing current: no number", not line.count())
    report(personal, work, sessions=busy); report(machine="bbbbbbbbbbbb")
    for w, h, s in ((320, 568, "light"), (390, 844, "light"), (390, 664, "dark"), (1280, 800, "dark")):
        f = phone(w, h, s); f.goto(BASE + "/"); f.wait_for_timeout(400); m = f.evaluate("({ wide: document.documentElement.scrollWidth - innerWidth, tall: document.documentElement.scrollHeight - innerHeight, cut: (e => e ? e.scrollWidth - e.clientWidth : 999)(document.querySelector('.left-line')) })")
        check(f"{w} by {h}: the home page fits, and the line is not cut off", m["wide"] <= 0 and m["tall"] <= 1 and m["cut"] <= 0 and not f.errs, (m, f.errs)); OUT and f.screenshot(path=f"{OUT}/usage-{w}-{h}.png")
        f.goto(BASE + "/usage"); check(f"{w}: the usage page fits the width", f.evaluate("document.documentElement.scrollWidth <= innerWidth")); f.context.close()
    c = b.new_context(); r = c.request.get(BASE + "/usage"); check("signed out: nothing to see", "% left" not in r.text())
    check("no script errors", not g.errs, g.errs); b.close()
report(); report(machine="bbbbbbbbbbbb")
print("FAILED" if fails else "ALL PASS", fails); sys.exit(bool(fails))
