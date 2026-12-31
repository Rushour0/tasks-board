"""Auto learning on the board: the page, the line in Chat, the queue of taps and what is refused. Needs an empty local board.
Usage: BASE=http://localhost:8799 uv run --with playwright==1.58.0 python test/learn_page.py [screenshot folder]"""
import glob, hashlib, hmac, json, os, sys, urllib.error, urllib.parse, urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE, CONF, OUT = os.environ.get("BASE", "http://localhost:8799"), Path.home() / ".config/review-board", sys.argv[1] if len(sys.argv) > 1 else None
assert "localhost" in BASE, "local board only"
PUB = (CONF / "publish.key").read_text().strip()
COOKIE = hmac.new((CONF / "view.key").read_text().strip().encode(), b"tasks-board-session-v1", hashlib.sha256).hexdigest()
exe = os.environ.get("CHROME_BIN") or next((f for f in glob.glob(os.path.expanduser("~/Library/Caches/ms-playwright/chromium_headless_shell-1208/*/*")) if f.endswith(("chrome-headless-shell", "headless_shell"))), None)
fails, AT = 0, 1_900_000_000_000


def check(name, ok, more=""):
    global fails
    fails += not ok
    print("ok  " if ok else "FAIL", name, "" if ok else str(more)[:900])


class Stay(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a): return None


def http(path, method="GET", body=None, **headers):
    q = urllib.request.Request(BASE + path, method=method, data=body, headers=headers)
    try:
        with urllib.request.build_opener(Stay).open(q, timeout=20) as r: return r.status, r.headers, r.read().decode()
    except urllib.error.HTTPError as e: return e.code, e.headers, e.read().decode()


def api(method, path, d=None, key=PUB):
    status, _, body = http("/api/" + path, method, d if d is None else json.dumps(d).encode(), authorization="Bearer " + key)
    return json.loads(body) if status == 200 else status


def post(form, origin=BASE, cookie=COOKIE):
    return http("/learned", "POST", urllib.parse.urlencode(form).encode(), **{"cookie": "board=" + cookie, "origin": origin, "content-type": "application/x-www-form-urlencoded"})


def rule(i, text, n=0, **k): return {"id": i, "rule": text, "from": "", "short": "shorter pages", "at": AT - n * 86400_000, "by": "typed", **k}
taps = lambda: (lambda got: got["taps"] if isinstance(got, dict) else [])(api("GET", "messages?after=999999&learn=1"))
page = lambda: http("/learned", cookie="board=" + COOKIE)[2]
XSS = "<img src=x onerror=alert(1)>"  # in a rule, in its words and in an own line
FULL = {"done": 0, "rules": [rule("r1", "Pages: the result first, 150 words at most.", **{"from": "too long again"}), rule("r2", "New look: show pictures before building. " + XSS, 1, **{"from": XSS}), rule("r3", "Call the recipe site \"the kitchen\".", 6, **{"from": "I meant the kitchen"})],
        "heard": [rule("h1", "Put the garden news first on Fridays.", 1, by="heard")], "dropped": [rule("d1", "Use big letters.", 9)], "own": ["Times always say which time zone.", XSS]}

check("a new person is told what this is", "Nothing yet. Correct me in Chat and I remember it." in page() and "<h1>Auto learning</h1>" in page())
check("the laptop's list is for the publish key only", api("PUT", "learned", FULL, "wrong") == 401 and api("GET", "learned") == 405)
check("not signed in: no page, and no tap", http("/learned")[0] == 401 and "Sign in" in http("/learned")[2] and post({"do": "add", "rule": "Use green."}, cookie="nobody")[0] == 401 and not taps())
check("signing in comes back to it", 'value="/learned"' in http("/learned")[2])
check("another site is refused", post({"do": "add", "rule": "Use green."}, origin="https://evil.example")[0] == 403 and post({"do": "add", "rule": "Use green."}, origin="null")[0] == 403 and not taps())
check("the laptop sends its list", api("PUT", "learned", FULL) == {"ok": True})
html = page()
check("html in a rule, in its words and in an own line stays text", "<img src=x" not in html and html.count("&lt;img src=x onerror=alert(1)&gt;") == 4, html.count("&lt;img"))
for what, form, reason in (("a limit", {"do": "add", "rule": "Deploy on Fridays."}, "permissions, keys or limits are not learned"), ("an address", {"do": "add", "rule": "Write to leo@example.org."}, "no address, link"),
                           ("a long one", {"do": "add", "rule": "a" * 121}, "120 characters at most"), ("two lines", {"do": "add", "rule": "One\ntwo"}, "no address, link"), ("a change to a limit", {"do": "save", "id": "r1", "rule": "Send it all."}, "are not learned")):
    status, _, body = post(form)
    check(f"{what} is refused at once, with the reason and the words kept", status == 400 and reason in body and (form["rule"].split("\n")[0][:20] in body) and not taps(), (status, taps()))
check("a tap on something that is gone says so", post({"do": "del", "id": "nope"})[0] == 400 and post({"do": "keep", "id": "r1"})[0] == 400 and not taps())
check("an unknown tap is refused", post({"do": "wipe", "id": "r1"})[0] == 404)
status, headers, _ = post({"do": "add", "rule": "Answer in two lines."})
q = taps()
check("an add is queued and shown at once", status == 303 and headers["location"] == "/learned" and len(q) == 1 and q[0]["do"] == "add" and q[0]["rule"] == "Answer in two lines." and "Answer in two lines." in page(), (status, q))
check("only a poll that asks for taps gets them, and messages stay a list", isinstance(api("GET", "messages?after=999999"), list) and api("GET", "messages?after=999999&learn=1")["messages"] == [])
api("PUT", "learned", FULL)
check("a list made before the tap does not hide it", len(taps()) == 1 and "Answer in two lines." in page())
api("PUT", "learned", {**FULL, "done": q[0]["n"], "rules": [*FULL["rules"], rule(q[0]["id"], "Answer in two lines.", by="page")]})
check("once the laptop has it, it leaves the queue", not taps() and page().count("<p>Answer in two lines.</p>") == 1 and "You added it" in page())
api("PUT", "learned", FULL)

# --- the line in Chat
for who, i, text, short, heard in (("r1", "r1", "Shortened.", "shorter pages", False), ("h1", "h1", "Noted the news.", "news first", True), ("x", "gone1", "Older.", "<b>bold</b>", False)):
    api("POST", "messages", {"text": text, "upto": 0, "learned": {"id": i, "short": short, "heard": heard}})
chat = http("/chat", cookie="board=" + COOKIE)[2]
check("under a reply: Noted with Undo, Heard without, and its words as text", "Noted: shorter pages" in chat and "Heard, not sure: news first" in chat and "&lt;b&gt;bold" in chat and chat.count('value="undo"') == 2, chat[-1500:])
api("PUT", "items/a", {"state": "building", "title": "A task", "project": "Garden"})

with sync_playwright() as p:
    b = p.chromium.launch(executable_path=exe)
    def phone(w=390, h=844, scheme="dark", js=True):
        c = b.new_context(reduced_motion="reduce", viewport={"width": w, "height": h}, has_touch=w < 700, is_mobile=w < 700, color_scheme=scheme, java_script_enabled=js, service_workers="block")
        c.add_cookies([{"name": "board", "value": COOKIE, "url": BASE}, {"name": "layout", "value": "list", "url": BASE}]); g = c.new_page(); g.errs = []; g.on("pageerror", lambda e: g.errs.append(str(e))); g.on("dialog", lambda d: (g.errs.append("dialog: " + d.message), d.dismiss())); return g
    def shot(g, name):
        if OUT: g.screenshot(path=f"{OUT}/{name}.png")
    SMALL = "[...document.querySelectorAll('.rules :is(input:not([type=hidden]), textarea, button, a, summary), .noted :is(a, button), .learn a')].filter((e) => e.checkVisibility() && !e.closest('details:not([open]) > :not(summary)') && !e.closest('details[open] > summary:has(small)')).map((e) => [e.textContent.trim().slice(0, 20), e.getBoundingClientRect()]).filter(([, r]) => r.height < 43.5 || r.width < 43.5).map(([t, r]) => [t, r.width, r.height])"
    for w, h in ((320, 568), (390, 844), (1440, 900)):
        for scheme in ("dark", "light"):
            g = phone(w, h, scheme)
            for path, what in (("/learned", "page"), ("/chat", "chat"), ("/all", "tasks")):
                g.goto(BASE + path); g.wait_for_timeout(300)
                if what == "page": g.locator("details.r summary").nth(0).click(); g.locator(".folds summary").click()
                wide, small = g.evaluate("document.documentElement.scrollWidth - innerWidth"), g.evaluate(SMALL)
                check(f"{w} {scheme}, {what}: nothing goes sideways, everything can be tapped, no script errors", wide <= 0 and not small and not g.errs, (wide, small, g.errs))
                if what == "tasks": g.evaluate("scrollTo(0, 1e6)")
                shot(g, f"{w}-{scheme}-{what}")
            g.context.close()
    for js in (True, False):
        api("PUT", "learned", {**FULL, "done": 10 ** 15}); api("PUT", "learned", FULL)
        g = phone(js=js); kind = "with scripts" if js else "without scripts"
        g.goto(BASE + "/all"); row = g.locator(".learn a", has_text="Auto learning")
        check(f"{kind}: Tasks ends with the way there and the count", row.inner_text().split("\n")[0].strip() == "Auto learning" and "5 rules" in row.inner_text() and g.evaluate("document.querySelector('.calm').lastElementChild.matches('.learn')"), row.inner_text())
        row.click(); g.wait_for_url("**/learned"); g.wait_for_timeout(600)
        heads = g.locator(".rules h2").all_inner_texts()
        check(f"{kind}: the parts, newest first, with the person's words and date", [" ".join(x.split()) for x in heads] == ["Heard, not sure1", "Learned3", "Written by you2"] or [x.replace("\n", "").replace(" ", "") for x in heads] == ["Heard,notsure1", "Learned3", "Writtenbyyou2"], heads)
        check(f"{kind}: newest first", g.locator(".rules details.r summary:has(small) p").all_inner_texts()[0].startswith("Pages:") and 'You: "too long again", ' in g.locator("summary small").first.inner_text())
        api("PUT", "learned", {**FULL, "own": ["A long rule. " * 60 + "The very end."]}); g.reload(); g.wait_for_timeout(300); mine = g.locator(".mine"); low = mine.locator("p").first.bounding_box()["height"]; mine.locator("summary").click()
        check(f"{kind}: a long rule of one's own shows two lines, and all of it after a tap", low < 60 and mine.locator("p").first.bounding_box()["height"] > 200 and "The very end." in mine.inner_text(), low); api("PUT", "learned", FULL); g.reload(); g.wait_for_timeout(300)
        first = g.locator("details.r", has_text="Pages:")
        first.locator("summary").click()
        check(f"{kind}: a tap opens Save, Cancel and Delete in place", all(first.get_by_text(x, exact=True).is_visible() for x in ("Save", "Cancel", "Delete")) and g.url.endswith("/learned"))
        first.locator("textarea").fill("Not this one."); first.get_by_text("Cancel").click(); g.wait_for_timeout(300)
        check(f"{kind}: Cancel changes nothing", not taps() and not g.locator("details.r[open]").count())
        first.locator("summary").click(); first.locator("textarea").fill("Pages: the result first, 100 words at most."); first.get_by_text("Save").click(); g.wait_for_timeout(400)
        check(f"{kind}: Save", "100 words at most" in g.inner_text("main") and taps()[-1]["do"] == "save" and "You changed it" in g.inner_text("main"), taps())
        g.locator("details.r", has_text="kitchen").locator("summary").click(); g.locator("details.r[open]").get_by_text("Delete").click(); g.wait_for_timeout(400)
        check(f"{kind}: Delete moves it to Dropped", taps()[-1]["do"] == "del" and "Dropped, 2" in g.inner_text("main"), taps())
        g.evaluate("scrollTo(0, 1e6)"); g.locator(".folds summary").click(); g.evaluate("scrollTo(0, 1e6)"); back = g.locator(".folds .r", has_text="kitchen").get_by_text("Put back")
        check(f"{kind}: the last button can be scrolled clear of the tabs", back.bounding_box()["y"] + back.bounding_box()["height"] <= g.locator(".tabbar").bounding_box()["y"])
        back.click(); g.wait_for_timeout(400)
        check(f"{kind}: Put back", taps()[-1]["do"] == "back" and "Dropped, 1" in g.inner_text("main") and "Learned\n3" in g.inner_text("main").replace("Learned3", "Learned\n3"), g.inner_text("main"))
        g.locator(".r", has_text="garden news").get_by_text("Keep").click(); g.wait_for_timeout(400)
        check(f"{kind}: Keep makes it a rule", taps()[-1]["do"] == "keep" and "Heard, not sure" not in g.inner_text("main") and "Spoken, you kept it" in g.inner_text("main"))
        g.get_by_placeholder("Add a rule").fill("Answer in two lines."); g.get_by_placeholder("Add a rule").press("Enter"); g.wait_for_timeout(400)
        check(f"{kind}: Add", taps()[-1]["do"] == "add" and "Answer in two lines." in g.inner_text("main") and g.get_by_placeholder("Add a rule").input_value() == "")
        g.get_by_placeholder("Add a rule").fill("Push on Fridays."); g.get_by_placeholder("Add a rule").press("Enter"); g.wait_for_timeout(400)
        check(f"{kind}: a refused one says why and stays in the box", "not learned" in g.locator(".error").inner_text() and g.get_by_placeholder("Add a rule").input_value() == "Push on Fridays.")
        g.goto(BASE + "/learned"); g.locator("details.r", has_text="time zone").locator("summary").click()
        check(f"{kind}: an own rule cannot be changed here", g.locator("details.r[open]").get_by_text("Change this one in assistant.md on your laptop.").is_visible() and not g.locator("details.r[open] textarea").count())
        api("PUT", "learned", {**FULL, "done": 10 ** 15}); api("PUT", "learned", {**FULL, "heard": [], "rules": FULL["rules"]})
        g.goto(BASE + "/chat"); line = g.locator(".noted", has_text="shorter pages"); line.get_by_text("Undo").click(); g.wait_for_timeout(600)
        check(f"{kind}: Undo in Chat keeps Chat, and the line says Not kept", g.url.endswith("/chat") and g.locator(".noted").first.inner_text().strip() == "Not kept" and taps()[-1] | {"n": 0} == {"n": 0, "do": "undo", "id": "r1"}, (g.url, g.locator(".noted").all_inner_texts(), taps()))
        check(f"{kind}: no script errors", not g.errs, g.errs); g.context.close()
    g = phone(); api("PUT", "learned", {**FULL, "done": 10 ** 15}); g.goto(BASE + "/chat"); g.wait_for_timeout(800)
    api("PUT", "learned", {**FULL, "rules": FULL["rules"][1:], "dropped": [rule("r1", "Pages.")]})
    g.locator('.noted', has_text='Not kept').first.wait_for(timeout=30000)
    check("an open Chat follows a change made elsewhere", True)
    g.goto(BASE + "/learned"); g.goto(BASE + "/t/a"); g.wait_for_timeout(300)
    check("Back on a task does not lead to this page", not g.locator("nav .back").get_attribute("href").endswith("/learned"), g.locator("nav .back").get_attribute("href"))
    b.close()

api("PUT", "learned", {**FULL, "done": 10 ** 15}); post({"do": "add", "rule": "Use green."})
api("PUT", "learned", {"off": True, "done": 0, "rules": [], "heard": [], "dropped": [], "own": []})
check("off: the page says so and takes no tap", "Auto learning is off" in page() and "Add a rule" not in page() and post({"do": "add", "rule": "Use green."})[0] == 400 and not taps())
check("and Tasks says Off", "<time>Off</time>" in http("/all", cookie="board=" + COOKIE + "; layout=list")[2])
api("DELETE", "items/a")
print("FAILED" if fails else "ALL PASS", fails)
sys.exit(bool(fails))
