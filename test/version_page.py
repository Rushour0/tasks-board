"""Versions on the board: the line on Tasks, the Version page and its states, the press that waits for the laptop, and what is refused.
Needs an empty local board started with --var PRESS_MS:4000 --var AWAY_MS:5000 (test/all.py does).
Usage: BASE=http://localhost:8799 uv run --with playwright==1.58.0 python test/version_page.py [screenshot folder]"""
import glob, hashlib, hmac, json, os, sys, time, urllib.error, urllib.parse, urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE, CONF, OUT = os.environ.get("BASE", "http://localhost:8799"), Path.home() / ".config/review-board", sys.argv[1] if len(sys.argv) > 1 else os.environ.get("SHOTS")
assert "localhost" in BASE, "local board only"
PUB = (CONF / "publish.key").read_text().strip()
COOKIE = hmac.new((CONF / "view.key").read_text().strip().encode(), b"tasks-board-session-v1", hashlib.sha256).hexdigest()
exe = os.environ.get("CHROME_BIN") or next((f for f in glob.glob(os.path.expanduser("~/Library/Caches/ms-playwright/chromium_headless_shell-1208/*/*")) if f.endswith(("chrome-headless-shell", "headless_shell"))), None)
HAVE = json.loads((Path(__file__).resolve().parent.parent / "package.json").read_text())["version"]
NEXT, COMMIT, ME = "9.10.0", "a" * 40, "abcdef123456"
XSS = "<img src=x onerror=alert(1)>"  # in what is new, in what changed, in a file name and in a reason
fails = 0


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
    return http("/version", "POST", urllib.parse.urlencode(form).encode(), cookie="board=" + cookie, origin=origin, **{"content-type": "application/x-www-form-urlencoded"})


page = lambda path="/version": http(path, cookie="board=" + COOKIE + "; layout=list")[2]
body = lambda path="/version": page(path).split("<main>", 1)[1].split("</main>")[0]
poll = lambda extra="&update=1": api("GET", f"messages?after=999999&machine={ME}&learn=1{extra}")
pressed = lambda: (lambda got: got.get("update") if isinstance(got, dict) else None)(poll())
NEW = {"version": NEXT, "commit": COMMIT, "notes": ["Pages come short or full.", XSS], "changes": ["Add the thing", XSS]}
PRESS = {"do": "update", "version": NEXT, "commit": COMMIT}


def say(**d):
    """What the laptop says, and it is there."""
    poll()
    return api("PUT", "version", d)


def offer(**more):
    return say(**{"have": HAVE, "off": False, "new": NEW, "blocked": None, "state": None, **more})


def fresh(version):
    """A version nobody has put away yet."""
    global NEXT, NEW, PRESS
    NEXT = version
    NEW, PRESS = {**NEW, "version": version}, {**PRESS, "version": version}


def state(**s):
    return say(state={"to": NEXT, "from": HAVE, **s})


# --- not signed in, another site, the keys
check("not signed in: no page and no press", http("/version")[0] == 401 and "Sign in" in http("/version")[2] and post(PRESS, cookie="nobody")[0] == 401)
check("signing in comes back to it", 'value="/version"' in http("/version")[2])
check("the laptop's word is for the publish key only", api("PUT", "version", {"have": "1.0.0"}, "wrong") == 401 and api("GET", "version", key="wrong") == 401)
check("before any laptop spoke: the board's own number", f"<h1>Version {HAVE}</h1>" in page() and "Your laptop has not looked for a newer one yet." in page() and api("GET", "version") == {"board": HAVE, "have": "", "ago": None})
check("bad input is refused", http("/api/version", "PUT", b"[", authorization="Bearer " + PUB)[0] == 400 and api("PUT", "version", {"x": "y" * 30000}) == 413 and api("POST", "version", {}) == 405)
offer()
got = api("GET", "version")
check("the board says what it has and when the laptop last checked in", got["board"] == HAVE and got["have"] == HAVE and 0 <= got["ago"] < 5000, got)
check("another site is refused", post(PRESS, origin="https://evil.example")[0] == 403 and post(PRESS, origin="null")[0] == 403 and not pressed())

# --- the offer
html = body()
check("the offer: what you have, what is new, Update, Not now, what changed", all(x in html for x in (f"<h1>Version {NEXT} is out</h1>", f"You have {HAVE}.", "Pages come short or full.", "About 2 minutes. Chat pauses for that time.", f"{HAVE} comes back by itself", "Not now", "What changed in the code", "Add the thing")), html)
check("html from the tag stays text", "<img" not in html and html.count("&lt;img src=x onerror=alert(1)&gt;") == 2, html)
offer(new={**NEW, "notes": ["n" * 500] * 20})
check("what is new is cut to 6 lines of 160 characters", body().count("<li>" + "n" * 160 + "</li>") == 6)
for bad in ({**NEW, "version": "9.9"}, {**NEW, "commit": "HEAD"}, {**NEW, "version": HAVE}, {**NEW, "version": "0.9.0"}):
    offer(new=bad)
    check(f"no offer for {bad['version']} {bad['commit'][:6]}", "This is the newest version." in body() and "vline\" href=\"/version\"><svg" not in page("/all"))
offer(new={**NEW, "version": "1.10.0"}, have="1.9.0")
check("newer by number, not by text", "Version 1.10.0 is out" in body())
offer()
line = f'href="/version">'
check("Tasks says so in its top row", f"Version {NEXT} is out</a>" in page("/all") and page("/all").index("is out") < page("/all").index('class="calm"'))
check("the quiet way there at the end of Checks and of Auto learning", all(f'<a class="vline quiet" href="/version">Version {HAVE}</a>' in body(p) for p in ("/checks", "/learned")))
check("no new row in Tasks", "quiet" not in body("/all") and body("/all").count('<section class="learn">') == 2 and 'href="/numbers"' in body("/all"))  # Auto learning and Your numbers

# --- blocked, offline
for why, files, words in (("changed", ["a.py", XSS], "Your copy has changes of its own: a.py, &lt;img"), ("setup", [], "not started by setup.py"), ("chat", [], "The Update button needs Chat, and Chat is off")):
    offer(blocked={"why": why, "files": files, "line": "cd ~/tasks-board && git pull && python3 setup.py"})
    html = body()
    check(f"{why}: the reason and the line to type instead of the button", words in html and "cd ~/tasks-board &amp;&amp; git pull &amp;&amp; python3 setup.py" in html and 'value="update"' not in html and "<img" not in html, html)
    check(f"{why}: and a press is refused", post(PRESS)[0] == 409 and not pressed())
offer()
time.sleep(5.5)
html = body()
check("laptop offline: the page says so and has no button", "Your laptop is offline" in html and 'value="update"' not in html and "Not now" in html, html)
check("and a press is refused", post(PRESS)[0] == 409 and not pressed())

# --- the press
offer()
for bad in ({**PRESS, "version": "9.9.9"}, {**PRESS, "commit": "b" * 40}, {"do": "update"}):
    status, _, html = post(bad)
    check(f"a press that names something else is refused: {bad.get('version')} {bad.get('commit', '')[:4]}", status == 409 and "Nothing was done." in html and not pressed(), (status, pressed()))
check("an unknown action is refused", post({"do": "wipe"})[0] == 404)
status, headers, _ = post(PRESS)
got = pressed()
check("Update is kept for the laptop", status == 303 and headers["location"] == "/version" and got["version"] == NEXT and got["commit"] == COMMIT and 0 <= got["age"] < 4000, (status, got))
check("and only for a poll that asks for it", isinstance(poll(""), list) and poll()["messages"] == [] and poll()["taps"] == [] and poll()["update"]["id"] == got["id"])
check("the page shows the steps at once, and no second button", f"Updating to {NEXT}" in body() and 'value="update"' not in body() and post(PRESS)[0] == 303 and pressed()["id"] == got["id"])
time.sleep(4.5)
check("a press older than its time is dropped", not pressed() and f"Version {NEXT} is out" in body(), body())

# --- not now
offer()
status, headers, _ = post({"do": "later", "version": NEXT})
check("Not now hides the line, for this version", status == 303 and headers["location"] == "/all" and "is out" not in page("/all") and f"Version {NEXT} is out" in body() and "Not now" not in body() and 'value="update"' in body())
offer(new={**NEW, "version": "9.11.0"})
check("a later version shows again", "Version 9.11.0 is out</a>" in page("/all"))
offer()

# --- the steps, the failed pages
say(state={"to": NEXT, "from": HAVE, "step": 3, "of": 5})
html = body()
check("the steps: two done, one running, two to come", html.count(", done</span>") == 2 and html.count(", now</span>") == 1 and html.count(", to come</span>") == 2 and "You can close this page. A popup tells you when it is done." in html, html)
state(refused="This version was changed on GitHub since you looked. Nothing was done.")
check("refused by the laptop: the offer with its reason", "changed on GitHub since you looked. Nothing was done." in body() and f"Version {NEXT} is out" in body())
state(back="Updating the board: " + XSS)
html = body()
check("back: the page, Try again, Ask Claude, what went wrong", all(x in html for x in (f"<h1>You are back on {HAVE}</h1>", f"Version {NEXT} did not start on your laptop. Nothing is lost.", "Try again", "Ask Claude to look at it", "What went wrong", "Updating the board: &lt;img")) and "<img" not in html, html)
status, headers, _ = post({"do": "ask"})
mine = poll()["messages"] if isinstance(poll(), dict) else []
chat = api("GET", f"messages?after=0&machine={ME}")
check("Ask Claude puts the person's message in Chat, with the reason", status == 303 and headers["location"] == "/chat" and chat[-1]["text"].startswith(f"Version {NEXT} did not install. Look at why and tell me.") and "Updating the board: <img" in chat[-1]["text"] and not chat[-1]["spoken"], (status, chat))
say(have=HAVE)
check("back stays when the old assistant checks in again", "You are back on" in body())
offer(new={**NEW, "version": "9.10.1"}, state={"to": NEXT, "from": HAVE, "back": "It did not answer."})
check("a newer version takes the place of the failed page", "Version 9.10.1 is out" in body() and "You are back on" not in body(), body())
offer(); state(back="It did not answer.")
say(have=NEXT, new=None)
check("put in by hand: the failed page goes", "did not start" not in body())
offer(); state(stuck="Restarting Chat: <b>no</b>", lines=["cd ~/tasks-board", "git reset --keep abc123", "python3 setup.py"])
html = body()
check("stuck: the exact lines to type", "cd ~/tasks-board\ngit reset --keep abc123\npython3 setup.py" in html and f"Version {NEXT} did not work" in html and "&lt;b&gt;no" in html and 'value="update"' not in html, html)
offer()
check("asking with nothing failed sends nothing", post({"do": "ask"})[0] == 303 and len(api("GET", f"messages?after=0&machine={ME}")) == len(chat))
offer(off=True, new=None)
check("looking turned off is said", "Looking for new versions is off." in body())

# --- in a browser
fresh("9.20.0")
api("PUT", "items/a", {"state": "building", "title": "A task", "project": "Garden"})
SMALL = "[...document.querySelectorAll('.vp :is(button, a, summary), a.vline, nav:not(.tabbar) a, .tabbar a')].filter((e) => e.checkVisibility()).map((e) => [e.textContent.trim().slice(0, 30), e.getBoundingClientRect()]).filter(([, r]) => r.height < 43.5 || r.width < 33).map(([t, r]) => [t, r.width, r.height])"
with sync_playwright() as p:
    b = p.chromium.launch(executable_path=exe)
    def phone(w=390, h=844, scheme="dark", js=True):
        c = b.new_context(reduced_motion="reduce", viewport={"width": w, "height": h}, has_touch=w < 700, is_mobile=w < 700, color_scheme=scheme, java_script_enabled=js, service_workers="block")
        c.add_cookies([{"name": "board", "value": COOKIE, "url": BASE}, {"name": "layout", "value": "list", "url": BASE}]); g = c.new_page(); g.errs = []; g.on("pageerror", lambda e: g.errs.append(str(e))); g.on("dialog", lambda d: (g.errs.append("dialog: " + d.message), d.dismiss())); return g
    def fine(g, what, name):
        g.wait_for_timeout(200)
        wide, small = g.evaluate("document.documentElement.scrollWidth - innerWidth"), g.evaluate(SMALL)
        check(f"{what}: nothing goes sideways, everything can be tapped, no script errors", wide <= 0 and not small and not g.errs, (wide, small, g.errs))
        if OUT: g.screenshot(path=f"{OUT}/{name}.png")
    PAGES = (("line", "/all", lambda: offer()), ("offer", "/version", lambda: offer()), ("changed", "/version", lambda: offer(blocked={"why": "changed", "files": ["src/a-very-long-file-name-that-has-to-wrap-somewhere.js"], "line": "cd ~/tasks-board && git pull && bin/server update && python3 setup.py"})),
             ("steps", "/version", lambda: (offer(), state(step=3))), ("back", "/version", lambda: (offer(), state(back="Updating the board: it did not answer."))),
             ("stuck", "/version", lambda: (offer(), state(stuck="It did not answer.", lines=["cd ~/tasks-board", "git reset --keep 0123456789ab", "bin/server update", "python3 setup.py"]))),
             ("newest", "/version", lambda: offer(new=None)), ("checks", "/checks", lambda: None), ("learned", "/learned", lambda: None))
    for w, h in ((320, 568), (390, 844), (1440, 900)):
        for scheme in ("dark", "light"):
            g = phone(w, h, scheme)
            for name, path, ready in PAGES:
                ready(); poll(); g.goto(BASE + path)
                for fold in g.locator(".vp .folds summary").all(): fold.click()
                fine(g, f"{w} {scheme}, {name}", f"{w}-{scheme}-{name}")
            g.context.close()
    for js in (True, False):
        kind = "with scripts" if js else "without scripts"
        fresh("9.30.0" if js else "9.31.0"); offer()
        g = phone(js=js); g.goto(BASE + "/all"); g.get_by_text(f"Version {NEXT} is out").click(); g.wait_for_url("**/version")
        check(f"{kind}: the line leads to the page, and Back to Tasks", g.locator("h1").inner_text() == f"Version {NEXT} is out" and g.locator("nav .back").get_attribute("href") == "/all")
        poll(); g.get_by_text("Not now").click(); g.wait_for_url("**/all")
        check(f"{kind}: Not now", not g.get_by_text(f"Version {NEXT} is out").count())
        poll(); g.goto(BASE + "/version"); g.get_by_role("button", name="Update").click(); g.wait_for_url("**/version")
        check(f"{kind}: a press shows the steps", g.locator("h1").inner_text() == f"Updating to {NEXT}" and pressed()["commit"] == COMMIT)
        state(step=4)
        g.get_by_text("Restarting Chat, now").wait_for(timeout=15000)
        check(f"{kind}: the steps move on by themselves", g.locator(".vst li.w").count() == 1)
        state(back="It did not answer.")
        g.get_by_text("Try again").wait_for(timeout=15000)
        g.get_by_text("What went wrong").click()
        check(f"{kind}: then the failed page", g.get_by_text("It did not answer.").is_visible())
        poll(); g.get_by_text("Try again").click(); g.wait_for_url("**/version")
        check(f"{kind}: Try again presses again", g.locator("h1").inner_text() == f"Updating to {NEXT}" and pressed()["version"] == NEXT)
        offer(); state(back="It did not answer.")
        g.goto(BASE + "/version"); g.get_by_text("Ask Claude to look at it").click(); g.wait_for_url("**/chat")
        check(f"{kind}: Ask Claude goes to Chat", f"Version {NEXT} did not install." in g.locator("#log").inner_text())
        offer(); g.goto(BASE + "/learned"); g.get_by_text(f"Version {HAVE}").click(); g.wait_for_url("**/version")
        check(f"{kind}: the quiet line leads there", g.locator("h1").inner_text() == f"Version {NEXT} is out")
        check(f"{kind}: no script errors", not g.errs, g.errs); g.context.close()
    b.close()

api("DELETE", "items/a")
print("FAILED" if fails else "ALL PASS", fails)
sys.exit(bool(fails))
