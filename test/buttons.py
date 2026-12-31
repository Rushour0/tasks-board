"""Choices as buttons under the assistant's newest message. A tap is a choice and never a typed yes. Needs an empty local board.
Usage: BASE=http://localhost:8799 uv run --with playwright==1.58.0 python test/buttons.py [screenshot folder]"""
import hashlib, hmac, json, os, sys, urllib.parse, urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE, CONF, ROOT = os.environ.get("BASE", "http://localhost:8799"), Path.home() / ".config/review-board", Path(__file__).resolve().parent.parent
assert "localhost" in BASE, "local board only"
OUT = sys.argv[1] if len(sys.argv) > 1 else None
KEY = (CONF / "publish.key").read_text().strip()
COOKIE = hmac.new((CONF / "view.key").read_text().strip().encode(), b"tasks-board-session-v1", hashlib.sha256).hexdigest()
fails = 0


def check(name, ok, more=""):
    global fails
    fails += not ok
    print("ok  " if ok else "FAIL", name, "" if ok else str(more)[-600:])


def api(method, path, d=None):
    q = urllib.request.Request(BASE + "/api/" + path, method=method, data=d and json.dumps(d).encode(), headers={"authorization": "Bearer " + KEY})
    return json.loads(urllib.request.urlopen(q, timeout=20).read() or b"null")


def tell(text): api("POST", "messages", {"text": text, "upto": 0})
def mine(): return api("GET", "messages?after=0")


with sync_playwright() as p:
    b = p.chromium.launch()

    def page(w=390, h=844, scheme="dark", js=True):
        c = b.new_context(viewport={"width": w, "height": h}, color_scheme=scheme, has_touch=w < 700, is_mobile=w < 700, java_script_enabled=js, service_workers="block", device_scale_factor=2)
        c.add_cookies([{"name": "board", "value": COOKIE, "url": BASE}])
        g = c.new_page(); g.errs = []
        g.on("pageerror", lambda e: g.errs.append(str(e)))
        g.goto(BASE + "/chat", wait_until="domcontentloaded"); g.wait_for_timeout(300)
        return g

    def labels(g): return g.locator(".taps button").all_inner_texts()
    def wait_said(n):
        for _ in range(50):
            if len(mine()) >= n: return mine()
            pages.wait_for_timeout(100)
        return mine()

    tell("Both are on your board.\n\nWhat should go first?\n\n[[buttons: Sign-up page | Import old recipes | Only tell me where they stand]]")
    pages = g = page()
    check("the choices are buttons under the message", labels(g) == ["Sign-up page", "Import old recipes", "Only tell me where they stand"], labels(g))
    check("and the line is gone from the text", "[[" not in g.locator("#log").inner_text() and "What should go first?" in g.locator(".msg.agent").last.inner_text())
    sizes = g.evaluate("[...document.querySelectorAll('.taps button')].map(e => [e.getBoundingClientRect().height, getComputedStyle(e).fontSize, e.className])")
    check("each is a finger high, the first one filled", all(h >= 44 for h, _, _ in sizes) and sizes[0][2] == "opt pick" and sizes[1][2] == "opt", sizes)
    if OUT: g.screenshot(path=f"{OUT}/buttons-390.png")
    g.locator(".taps button").nth(1).click(); g.wait_for_timeout(600)
    got = wait_said(1)
    check("a tap sends the words as the person's message", [(m["text"], m.get("tapped"), m["spoken"]) for m in got] == [("Import old recipes", True, False)], got)
    check("it shows as theirs, and the buttons are gone", g.locator(".msg.you").last.inner_text() == "Import old recipes" and not labels(g), labels(g))

    # Only the newest message has live buttons.
    tell("How should I write?\n[[buttons: Very short | With details]]")
    old = page(js=False)  # a page that does not fetch what came in since
    stale = old.locator("input[name=tap]").get_attribute("value")
    tell("Another thing first.")
    check("an older message has none any more", not labels(page()))
    old.locator(".taps button").first.click(); old.wait_for_timeout(600)
    check("a tap on a page from before changes nothing", len(mine()) == 1, mine())
    tell("Again?\n[[buttons: Very short | With details]]")
    newest = page().locator("input[name=tap]").get_attribute("value")
    for _ in range(2): old.request.post(BASE + "/chat", form={"tap": newest, "n": "0"}, headers={"Origin": BASE}, max_redirects=0)
    check("a second tap on the same message is nothing", [m["text"] for m in mine()] == ["Import old recipes", "Very short"], mine())
    for bad in ({"tap": newest, "n": "7"}, {"tap": "x", "n": "0"}, {"tap": stale, "n": "-1"}):
        old.request.post(BASE + "/chat", form=bad, headers={"Origin": BASE}, max_redirects=0)
    check("nor is nonsense", len(mine()) == 2, mine())

    # Never a typed yes, whatever the button says.
    api("PUT", "items/push-1", {"state": "review", "title": "Put it live?", "project": "Garden", "yes": "Put it live", "options": ["Not now"], "silent": True})
    tell("Ready.\n[[buttons: Put it live | Not now]]")
    g = page(); g.locator(".taps button").first.click(); g.wait_for_timeout(600)
    item = api("GET", "items/push-1")
    check("the very words of a waiting yes, tapped, type nothing", item["state"] == "review" and not item.get("typed") and mine()[-1].get("tapped") and "yes" not in mine()[-1], (item, mine()[-1]))
    for why, line in (("a yes", "Yes: Put it live | Not now"), ("a yes in small letters", "yes : go | no"), ("a yes in wide letters", "\uff39es\uff1a go | no"), ("a hidden sign", "Y\u200bes: go | no"),
                      ("a link", "See https://example.org | no"), ("an address", "Open example.org | no"), ("markup", "<b>Go</b> | no"), ("a link in markup", "[go](x) | no"),
                      ("one only", "Go"), ("five", "a | b | c | d | e"), ("a long one", "x" * 41 + " | no"), ("an empty one", "a |  ")):
        tell(f"Pick: {why}\n[[buttons: {line}]]")
        g = page()
        check(f"refused: {why}", not labels(g) and "[[" not in g.locator(".msg.agent").last.inner_text(), (labels(g), g.locator(".msg.agent").last.inner_text()))
    tell("In the middle [[buttons: a | b]] of a line.")
    check("only a last line is read", not labels(page()))
    tell("Two?\n[[buttons: " + "x" * 40 + " | <3]]")
    check("angle brackets are refused too", not labels(page()))

    # Without scripts, and in their own words.
    tell("Which?\n[[buttons: This | That]]")
    g = page(js=False); g.locator(".taps button").nth(1).click(); g.wait_for_load_state()
    check("without scripts a tap sends too", mine()[-1]["text"] == "That" and mine()[-1].get("tapped"), mine()[-1])
    tell("And now?\n[[buttons: This | That]]")
    g = page(); g.fill("form.talk textarea", "Neither, the other one"); g.click("form.talk .send"); g.wait_for_timeout(800)
    check("own words in the box work as well", mine()[-1]["text"] == "Neither, the other one" and not mine()[-1].get("tapped"), mine()[-1])
    check("and the buttons leave while it goes", not labels(g))
    tell("Small?\n[[buttons: Short, with the reason | Very short | With all details]]")
    g = page(320, 568, "light")
    check("320 wide: nothing runs off the side", g.evaluate("document.documentElement.scrollWidth <= innerWidth") and len(labels(g)) == 3)
    check("no errors on the pages", not g.errs, g.errs)
    b.close()

# What the assistant is given, and what counts as typed.
sys.path.insert(0, str(ROOT / "agent")); sys.dont_write_bytecode = True
import agent, learn
m = {"id": 1, "text": "Put it live", "tapped": True}
text = agent.prompt([m, {"id": 2, "text": "and typed"}])
check("a tap is marked, with where it ends", "[Tapped on a button under your message. It is a choice, no yes to a push, deploy, sent mail or delete.]\nPut it live\n[End of the tapped message]\n\nand typed" in text, text)
typed, spoken, count = learn.sources([m, {"id": 2, "text": "and typed"}])
check("and it is no typed message in the count", count == 1 and spoken == [], (typed, spoken, count))
reply, marks, last = learn.split("Fine.\n[[learned: Write short | from: Very short]]\n[[buttons: A | B]]")
check("a rule before the buttons is still read, and the buttons stay for the board", last and reply.endswith("[[buttons: A | B]]") and "learned" not in reply, (reply, last))

print("FAILED" if fails else "ALL PASS", fails)
sys.exit(bool(fails))
