"""What waits for words typed in Chat: shown on the home page, the task, Everything and Chat, and gone once they are typed. Needs an empty local board.
Usage: BASE=http://localhost:8799 python3.14 test/yes.py [screenshot folder]"""
import hashlib, hmac, json, os, subprocess, sys, tempfile, time, urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE, CONF, ROOT, OUT = os.environ.get("BASE", "http://localhost:8799"), Path.home() / ".config/review-board", Path(__file__).resolve().parent.parent, sys.argv[1] if len(sys.argv) > 1 else None
assert "localhost" in BASE, "local board only"
KEY = (CONF / "publish.key").read_text().strip()
COOKIE = hmac.new((CONF / "view.key").read_text().strip().encode(), b"tasks-board-session-v1", hashlib.sha256).hexdigest()
WORDS, fails = "Put the <b>search</b> live", 0


def check(name, ok, more=""):
    global fails
    fails += not ok
    print("ok  " if ok else "FAIL", name, "" if ok else more)


def api(method, path, d=None):
    q = urllib.request.Request(BASE + "/api/" + path, method=method, data=d and json.dumps(d).encode(), headers={"authorization": "Bearer " + KEY})
    out = json.loads(urllib.request.urlopen(q, timeout=20).read() or b"null"); return out.get("item", out) if isinstance(out, dict) else out


made = []
def task(i, **k): made.append(i); api("PUT", "items/" + i, {"project": "Recipe site", "silent": True, **k})
def cli(*a): return subprocess.run([str(ROOT / "bin/review"), *a], capture_output=True, text=True, env={**os.environ, "REVIEW_BOARD_URL": BASE, "REVIEW_SILENT": "1"})


if api("GET", "items"): sys.exit("This board has tasks in it. Use an empty one.")
try:
    with sync_playwright() as p:
        b = p.chromium.launch()
        def phone(w=390, h=844, scheme="dark"):
            c = b.new_context(viewport={"width": w, "height": h}, has_touch=True, is_mobile=True, device_scale_factor=2, color_scheme=scheme, service_workers="block")
            c.add_cookies([{"name": "board", "value": COOKIE, "url": BASE}]); g = c.new_page(); g.errs = []; g.on("pageerror", lambda e: g.errs.append(str(e))); return g
        shot = lambda g, n: OUT and g.screenshot(path=f"{OUT}/{n}.png")
        g = phone(); say = lambda text, **k: g.request.post(BASE + "/chat", form={"text": text, **k}, headers={"Origin": BASE}, max_redirects=0)
        g.goto(BASE + "/"); check("nothing waits: no card on the home page", not g.locator(".yes").count())
        g.goto(BASE + "/chat"); check("and none in Chat", not g.locator("#yes .yes").count() and g.locator("#yes").count() == 1)
        task("a", state="building", title="Search by ingredient", summary="Ready to go out.", yes=WORDS)
        g.goto(BASE + "/"); g.wait_for_timeout(300); card = g.locator("main>.yes")
        check("the home page says what to type, html stays text", WORDS in card.inner_text() and "To say yes, type this in Chat" in card.inner_text() and "Search by ingredient" in card.inner_text(), card.all_inner_texts())
        check("the page still does not scroll and the box is there", g.evaluate("document.documentElement.scrollHeight - innerHeight") <= 1 and g.locator(".talk textarea").is_visible()); shot(g, "yes-home")
        check("its button opens Chat", card.locator(".send").get_attribute("href") == "/chat" and card.locator(".send").bounding_box()["height"] >= 44)
        g.goto(BASE + "/all"); lane = g.locator(".lane.ask").inner_text()
        check("Everything has it under Needs you, once", WORDS in lane and g.locator(".tabs a b").first.inner_text() == "1" and g.locator(".lane .card[href='/t/a']").count() == 0, lane); shot(g, "yes-everything")
        g.goto(BASE + "/t/a"); check("its own page too", WORDS in g.locator("main>.yes").inner_text()); shot(g, "yes-task")
        g.goto(BASE + "/chat"); g.wait_for_timeout(200); bar = g.locator("#yes")
        check("Chat shows it right above the box", WORDS in bar.inner_text() and bar.bounding_box()["y"] + bar.bounding_box()["height"] <= g.locator(".talk .own").bounding_box()["y"] + 1); shot(g, "yes-chat")
        say(WORDS, spoken="1"); check("spoken words do not count", not api("GET", "items/a").get("typed"))
        say("Do not put the search live"); say("yes"); check("other words do not count", not api("GET", "items/a").get("typed"))
        g.fill(".talk textarea", '"put the <b>Search</b> live."'); g.locator(".talk .send").tap(); g.locator("#yes .yes").wait_for(state="detached", timeout=8000)
        a = api("GET", "items/a"); check("typed, with other capitals and a full stop: it leaves Chat by itself", a.get("typed") and a["state"] == "building", a)
        check("the message reached the assistant as it was typed", api("GET", "messages?after=0")[-1]["text"] == '"put the <b>Search</b> live."')
        g.goto(BASE + "/"); check("and the home page", not g.locator("main>.yes").count())
        api("PUT", "items/a", {"summary": "On its way."}); check("a later edit does not bring it back", api("GET", "items/a").get("typed"))
        api("PUT", "items/a", {"yes": "Put the search live again"}); check("new words are a new request", not api("GET", "items/a").get("typed"))
        api("PUT", "items/a", {"state": "done"}); check("a finished task waits for nothing", api("GET", "items/a")["yes"] == "")
        # A question with pictures and other ways out
        r = Path(tempfile.mkdtemp()) / "r.md"; r.write_text("Checked. " * 50); made.append("q")
        ask = lambda *o, yes="Send the invoice mail": cli("ask", "q", "--project", "Budget app", "--title", "Send the invoice mail now?", "--summary", "It is ready.", *[x for k in o for x in ("--option", k)], "--why", "It is ready.", "--research-file", str(r), "--yes", yes)
        check("the command takes the words, with other ways out only", ask("Yes, send it").returncode != 0 and ask("Not now", yes="yes").returncode != 0 and ask("Not now", "Change something").returncode == 0, ask("Not now", "Change something").stderr)
        g.goto(BASE + "/"); text = g.locator("main").inner_text()
        check("the question shows the words before the other answers", "Send the invoice mail" in g.locator("main>.yes .words").inner_text() and text.index("To say yes, type this in Chat") < text.index("Not now") and not g.locator(".opt.pick").count(), text); shot(g, "yes-question")
        g.locator(".opt", has_text="Not now").tap(); g.wait_for_timeout(500); g.goto(BASE + "/chat"); check("Not now ends the wait", not g.locator("#yes .yes").count())
        api("PUT", "items/q", {"state": "review", "yes": "Send the invoice mail", "options": ["Not now"], "why": "w"}); say("Send the invoice mail")
        q = api("GET", "items/q"); check("typing the words closes the question", q["state"] == "building" and q.get("typed"), q)
        for k in range(4): task(f"m{k}", state="building", title=f"Release number {k} of the shopping list with a long name that goes on", yes=f"Put release {k} of the list live")
        for w, h in ((320, 568), (390, 844)):
            for path in ("/", "/all", "/chat", "/t/m0"):
                f = phone(w, h, "light"); f.goto(BASE + path); f.wait_for_timeout(250)
                m = f.evaluate("({ wide: document.documentElement.scrollWidth - innerWidth, tall: document.documentElement.scrollHeight - innerHeight, box: document.querySelector('.talk')?.getBoundingClientRect().bottom - innerHeight })")
                check(f"{w}, {path}, four waiting: fits the width" + (", the box is on the screen" if path in ("/", "/chat") else ""), m["wide"] <= 0 and (path not in ("/", "/chat") or m["box"] <= 1) and (path != "/" or m["tall"] <= 1) and not f.errs, (m, f.errs))
                if path in ("/", "/chat"): check(f"{w}, {path}: says how many more", ("3 more" if path == "/" else "2 more") in f.locator("main").inner_text())
                if w == 320 and path in ("/", "/chat"): shot(f, "yes-small-" + (path.strip("/") or "home"))
                f.context.close()
        check("no script errors", not g.errs, g.errs); b.close()
finally:
    for i in dict.fromkeys(made): api("DELETE", "items/" + i)
print("FAILED" if fails else "ALL PASS", fails)
sys.exit(bool(fails))
