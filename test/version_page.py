"""Versions on the board: the line on Tasks, the Version page and its states, the press that waits for the laptop, and what is refused.
Needs an empty local board started with --var PRESS_MS:4000 --var AWAY_MS:5000 --var STATS_TEST:1 (test/all.py does).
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

# ---------------------------------------------------------------------------------------------------------------------------------------
# New versions that go in by themselves: the notice on Home, the switch, and what the board answers the laptop.
# The board's test clock (STATS_TEST) stands in for a day going by.
def clock(hours=0, rows=None, **set_):
    api("POST", "stats-test", {"set": {"ahead": hours * 3600_000, **set_}, **({"rows": rows} if rows is not None else {})})


def reset(**set_):
    clock(0, {"auto": {}}, **set_)


ask_board = lambda: http("/api/version?auto=1", authorization="Bearer " + PUB)[2]
may = lambda: json.loads(ask_board())["auto"]
home = lambda **headers: http("/", cookie="board=" + COOKIE, **headers)[2].split("<main>", 1)[1].split("</main>")[0]
NOTICE = 'id="auto"'
laptop = lambda mode="on", **more: say(**{"have": HAVE, "off": False, "new": None, "blocked": None, "state": None, "mode": mode, **more})
press = lambda what, **more: post({"do": what, **more})

api("DELETE", "items/a")
reset()
say(have=HAVE, off=False, new=None, blocked=None)
check("a laptop that does not say it installs by itself (an older one): no notice, no switch, no yes", NOTICE not in home() and 'aria-label="Update by itself"' not in body() and may() is False)
laptop()
got = json.loads(ask_board())
check("the answer carries the board's own clock", abs(got["now"] / 1000 - time.time()) < 60 and got["board"] == HAVE and got["auto"] is False, got)
check("the laptop's question is for the publish key only", http("/api/version?auto=1", authorization="Bearer wrong")[0] == 401)

# --- a day after the notice was on Home
home(**{"sec-purpose": "prefetch"}); clock(25)
check("a page loaded ahead of time does not count", may() is False)
clock(0)
html = home()
check("the notice says it, with OK and Turn it off", all(x in html for x in (NOTICE, "<h2>Updates by themselves</h2>", "New versions go in at a quiet moment, a day after they come out.", "If one does not start, the old one comes back.", ">OK</button>", ">Turn it off</button>")), html)
check("just shown: not yet", may() is False)
clock(23); check("23 hours later: not yet", may() is False)
clock(25); check("a day later: yes", may() is True)
check("it stays until a button is pressed", NOTICE in home())
status, headers, _ = press("auto-ok", **{"from": "home"})
check("OK puts it away and goes back Home", status == 303 and headers["location"] == "/" and NOTICE not in home() and may() is True, (status, headers["location"]))
reset(); home(); press("auto-ok", **{"from": "home"})
check("OK does not shorten the day", may() is False)
reset(); home(); clock(25); press("auto-off", **{"from": "home"})
check("Turn it off: no notice, and never a yes", NOTICE not in home() and may() is False)
clock(2500); check("also much later", may() is False)

# --- the switch on the Version page
html = body()
check("the switch shows that it is off", 'role="switch" aria-checked="false" aria-label="Update by itself"' in html and 'value="auto-on"' in html and "waits for your press" in html, html)
check("not signed in, or from another site: the switch does not move", post({"do": "auto-on"}, cookie="nobody")[0] == 401 and post({"do": "auto-on"}, origin="https://evil.example")[0] == 403 and may() is False)
status, headers, _ = press("auto-on")
html = body()
check("on again from there", status == 303 and headers["location"] == "/version" and 'aria-checked="true"' in html and 'value="auto-off"' in html and may() is True, (status, html))
check("and no second notice after the one that was seen", NOTICE not in home())
reset()
check("never seen the notice: the switch says when it starts", "Starts a day after you saw the notice on Home." in body() and may() is False, body())
press("auto-off"); press("auto-on")
check("flipping the switch does not stand in for the notice", may() is False and NOTICE in home())

# --- questions first, then the totals, then this one
reset()
api("PUT", "items/q", {"state": "review", "title": "A question", "options": ["Yes", "No"], "pick": 0, "why": "w"})
html = home(); clock(25)
check("an open question comes before it, and it does not count as shown", NOTICE not in html and may() is False)
api("DELETE", "items/q"); reset()
api("PUT", "items/y", {"state": "review", "title": "Push", "yes": "Put it on GitHub", "options": ["Not now"]})
pages_ = home(); check("so does a typed yes", NOTICE not in pages_, pages_)
api("DELETE", "items/y"); reset(STATS_URL="https://receiver.example")
api("POST", "stats-test", {"rows": {"off": False, "ok": False}})
html = home(); clock(25, STATS_URL="https://receiver.example")
check("the totals notice comes first, alone", 'id="totals"' in html and NOTICE not in html and may() is False, html)
clock(0, STATS_URL="https://receiver.example")
http("/numbers", "POST", b"from=home&do=ok", cookie="board=" + COOKIE, origin=BASE, **{"content-type": "application/x-www-form-urlencoded"})
html = home()
check("after it, this one", NOTICE in html and 'id="totals"' not in html, html)
reset(STATS_URL="")

# --- what the laptop's settings say
for mode, more, words in (("ask", {}, "Off in the settings on your laptop."), ("chat", {}, "With Chat off, nothing goes in by itself.")):
    reset(); laptop(); home(); clock(25); laptop(mode)
    check(f'"{mode}": no yes, no notice', may() is False and NOTICE not in home())
    check(f'"{mode}": the page says so, with no switch', words in body() and 'aria-label="Update by itself"' not in body(), body())
reset(); laptop(); home(); clock(25); laptop(off=True)
check("looking turned off: no yes, no notice, no switch", may() is False and NOTICE not in home() and 'aria-label="Update by itself"' not in body())
reset(); laptop(new=NEW, blocked={"why": "changed", "files": ["a.py"], "line": "x"}); home(); clock(25)
check("a changed copy: the switch says that nothing goes in", "nothing goes in by itself" in body(), body())

# --- after it
reset(); laptop(went={"version": HAVE, "notes": ["Pages come short or full.", XSS]})
html = body()
check("See all: the Version page lists what came by itself", f"Version {HAVE} went in by itself." in html and "<li>Pages come short or full.</li>" in html and "<img" not in html and "&lt;img" in html, html)
laptop(went={"version": "0.1.0", "notes": ["Old news."]})
check("only for the version that is here", "Old news." not in body())

SMALL2 = SMALL.replace(".vp :is(button, a, summary)", ".vp :is(button, a, summary), .notice :is(button, a)")
with sync_playwright() as p:
    b = p.chromium.launch(executable_path=exe)
    def phone(w=390, h=844, scheme="dark", js=True):
        c = b.new_context(reduced_motion="reduce", viewport={"width": w, "height": h}, has_touch=w < 700, is_mobile=w < 700, color_scheme=scheme, java_script_enabled=js, service_workers="block", device_scale_factor=2)
        c.add_cookies([{"name": "board", "value": COOKIE, "url": BASE}]); g = c.new_page(); g.errs = []; g.on("pageerror", lambda e: g.errs.append(str(e))); return g
    def fine(g, what, name):
        g.wait_for_timeout(300)
        wide, small = g.evaluate("Math.max(...[document.documentElement, ...document.querySelectorAll('.notice')].map((e) => e.scrollWidth - e.clientWidth))"), g.evaluate(SMALL2)
        check(f"{what}: nothing goes sideways, everything can be tapped, no script errors", wide <= 0 and not small and not g.errs, (wide, small, g.errs))
        if OUT: g.screenshot(path=f"{OUT}/{name}.png")
    for w, h in ((320, 568), (390, 844), (1440, 900)):
        for scheme in ("dark", "light"):
            g = phone(w, h, scheme)
            reset(); laptop(); g.goto(BASE + "/")
            box = g.locator(".notice form").bounding_box()
            check(f"{w} {scheme}: the notice and its two buttons are on the screen", g.locator("#auto").is_visible() and box["y"] + box["height"] <= h, box)
            fine(g, f"{w} {scheme}, notice", f"auto-notice-{w}-{scheme}")
            laptop(); g.goto(BASE + "/version")
            fine(g, f"{w} {scheme}, switch", f"auto-switch-{w}-{scheme}")
            g.context.close()
    for js in (True, False):
        kind = "with scripts" if js else "without scripts"
        reset(); laptop()
        g = phone(js=js); g.goto(BASE + "/"); g.get_by_role("button", name="OK", exact=True).click(); g.wait_for_timeout(700)
        check(f"{kind}: OK", not g.locator("#auto").count() and g.url == BASE + "/", g.url)
        reset(); laptop(); g.goto(BASE + "/"); g.get_by_role("button", name="Turn it off").click(); g.wait_for_timeout(700)
        check(f"{kind}: Turn it off", not g.locator("#auto").count() and may() is False)
        g.goto(BASE + "/version"); switch = g.get_by_role("switch", name="Update by itself")
        check(f"{kind}: the switch is off", switch.get_attribute("aria-checked") == "false")
        switch.click(); g.wait_for_timeout(700)
        check(f"{kind}: a tap turns it on", g.get_by_role("switch", name="Update by itself").get_attribute("aria-checked") == "true" and g.url == BASE + "/version")
        g.get_by_role("switch", name="Update by itself").click(); g.wait_for_timeout(700)
        check(f"{kind}: and off", g.get_by_role("switch", name="Update by itself").get_attribute("aria-checked") == "false")
        check(f"{kind}: no script errors", not g.errs, g.errs); g.context.close()
    # The note in Chat, as the laptop writes it.
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "agent")); sys.dont_write_bytecode = True
    import updates
    api("POST", "messages", {"text": updates.went_note("9.40.0", ["Pages come short or full.", "Find a task from any page."], "https://tasks.example.com"), "upto": 999999})
    g = phone(); g.goto(BASE + "/chat"); g.wait_for_timeout(500)
    note = g.locator(".msg.agent").last
    check("the Chat note, with See all going to the Version page", "went in by itself. New: Pages come short or full." in note.inner_text() and note.locator("a").get_attribute("href") == "https://tasks.example.com/version", note.inner_text())
    fine(g, "390, the Chat note", "auto-chat-390-dark")
    g.context.close(); b.close()
reset(); laptop("")

print("FAILED" if fails else "ALL PASS", fails)
sys.exit(bool(fails))
