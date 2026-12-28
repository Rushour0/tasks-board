"""How much is left on each Claude account: reading Claude Code's own words, and showing it. Needs an empty local board.
Usage: BASE=http://localhost:8799 python3.14 test/usage.py [screenshot folder]"""
import datetime, hashlib, hmac, json, os, sys, tempfile, time, urllib.request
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
def report(*usage, sessions=(), machine="aaaaaaaaaaaa"): api("POST", "sessions", {"machine": {"id": machine, "name": "Laptop"}, "sessions": list(sessions), "ended": [], "usage": list(usage)})
def account(name, *limits, ago=0): return {"account": name, "at": ms(-ago), "limits": [{"kind": k, "of": o, "left": n, "resets": ms(h)} for k, o, n, h in limits]}


if api("GET", "items"): sys.exit("This board has tasks in it. Use an empty one.")
busy = [{"id": f"s{n}", "name": f"Session number {n} with a long name", "busy": True, "started": ms(-1)} for n in range(6)]
with sync_playwright() as p:
    b = p.chromium.launch()
    def phone(w=390, h=844, scheme="dark"):
        c = b.new_context(viewport={"width": w, "height": h}, has_touch=True, is_mobile=True, device_scale_factor=2, color_scheme=scheme, service_workers="block")
        c.add_cookies([{"name": "board", "value": COOKIE, "url": BASE}]); g = c.new_page(); g.errs = []; g.on("pageerror", lambda e: g.errs.append(str(e))); return g
    g = phone(); g.goto(BASE + "/"); check("no reading: no tile", not g.locator(".use").count())
    g.goto(BASE + "/usage"); check("and the page says why", "Nothing here yet" in g.locator("main").inner_text())
    personal, work = account("personal", ("session", "", 94, 4), ("week", "", 51, 27)), account("work", ("week", "", 12, 160), ("week", "Fable", 3, 160))
    report(personal, work, sessions=busy[:2]); g.goto(BASE + "/"); g.wait_for_timeout(300); rows = g.locator(".tile.use .acc")
    check("the home page shows both accounts, the tightest limit for all models", [" ".join(t.split()) for t in rows.all_inner_texts()] == ["Personal Week 51% left", "Work Week 12% left"], rows.all_inner_texts())
    g_ = [(x["width"], x["height"]) for x in g.locator(".tile.use .gauge, .tile.use .gauge i").evaluate_all("l => l.map(e => ({ width: e.getBoundingClientRect().width, height: e.getBoundingClientRect().height }))")]
    check("the bars are thin and as long as the numbers", all(abs(h - 8) < .5 for _, h in g_) and abs(g_[1][0] / g_[0][0] - .51) < .02 and abs(g_[3][0] / g_[2][0] - .12) < .02, g_)
    check("little left is marked, the other is not", g.locator(".tile.use b.low").all_inner_texts() == ["12% left"]); OUT and g.screenshot(path=f"{OUT}/usage-home.png")
    g.locator(".tile.use").tap(); g.wait_for_url("**/usage"); text = g.locator("main").inner_text()
    check("a tap shows every limit and when it is full again", all(t in text for t in ("5 hours", "94% left", "51% left", "Week, Fable only", "3% left", "49% used. Full again tomorrow", "Checked")), text); OUT and g.screenshot(path=f"{OUT}/usage-page.png")
    api("PUT", "items/q", {"project": "Recipe site", "title": "Which colour?", "state": "review", "options": ["Blue", "Red"], "pick": 0, "why": "w", "silent": True})
    for where in ("/", "/t/q", "/chat", "/all"):
        g.goto(BASE + where); g.wait_for_timeout(200); line = g.locator(".left-line"); check(f"{where} with a question open: the numbers are at the top, one tap from the details", " ".join(line.inner_text().split()) == "Claude left Personal 51% Work 12%" and line.get_attribute("href") == "/usage" and line.bounding_box()["y"] < 100, line.all_inner_texts()); OUT and g.screenshot(path=f"{OUT}/line{where.replace('/', '-')}.png")
    api("DELETE", "items/q"); g.goto(BASE + "/"); check("the home page has them once", not g.locator(".left-line").count() and g.locator(".tile.use").count() == 1)
    report(account("personal", ("week", "", 40, 27), ago=1), machine="bbbbbbbbbbbb"); g.goto(BASE + "/"); check("two laptops, one account: the newest reading counts", "51% left" in rows.first.inner_text())
    report(account("personal", ("session", "", 0, -1), ("week", "", 51, 27), ago=3), account("<b>x</b>", ("week", "", 70, 27)), machine="bbbbbbbbbbbb"); report()
    g.goto(BASE + "/"); text = g.locator(".tile.use").inner_text(); check("a limit that was reset since does not count, an old reading says so, html stays text", "51% left" in text and "From 3 h" in text and "<b>x</b>" in text, text)
    report(account("personal", ("week", "", 0, -1), ago=3), machine="bbbbbbbbbbbb"); g.goto(BASE + "/"); check("nothing current: it says so, no number", "Not known yet" in g.locator(".tile.use").inner_text())
    report(personal, work, sessions=busy); report(machine="bbbbbbbbbbbb")
    for w, h, s in ((320, 568, "light"), (390, 844, "light"), (390, 664, "dark"), (1280, 800, "dark")):
        f = phone(w, h, s); f.goto(BASE + "/"); f.wait_for_timeout(400); m = f.evaluate("({ wide: document.documentElement.scrollWidth - innerWidth, tall: document.documentElement.scrollHeight - innerHeight })"); use = f.locator("#tiles .use")
        check(f"{w} by {h}: the home page fits, with the usage on it", m["wide"] <= 0 and m["tall"] <= 1 and use.is_visible() and use.bounding_box()["height"] >= 44 and not f.errs, (m, use.is_visible(), f.errs)); OUT and f.screenshot(path=f"{OUT}/usage-{w}-{h}.png")
        f.goto(BASE + "/usage"); check(f"{w}: the usage page fits the width", f.evaluate("document.documentElement.scrollWidth <= innerWidth")); f.context.close()
    c = b.new_context(); r = c.request.get(BASE + "/usage"); check("signed out: nothing to see", "% left" not in r.text())
    check("no script errors", not g.errs, g.errs); b.close()
report(); report(machine="bbbbbbbbbbbb")
print("FAILED" if fails else "ALL PASS", fails); sys.exit(bool(fails))
