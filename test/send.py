"""Chat shows a message the moment it is sent, once, whatever the connection does. Against an empty local board.
Usage: BASE=http://localhost:8799 uv run --with playwright==1.58.0 python test/send.py [screenshot folder]"""
import hashlib, hmac, json, os, sys, urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE, CONF = os.environ.get("BASE", "http://localhost:8799"), Path.home() / ".config/review-board"
PUB = (CONF / "publish.key").read_text().strip()
COOKIE = hmac.new((CONF / "view.key").read_text().strip().encode(), b"tasks-board-session-v1", hashlib.sha256).hexdigest()
OUT = sys.argv[1] if len(sys.argv) > 1 else None
fails = 0


def api(method, path, d=None):
    r = urllib.request.Request(BASE + "/api/" + path, method=method, data=d and json.dumps(d).encode(), headers={"authorization": "Bearer " + PUB})
    return json.loads(urllib.request.urlopen(r, timeout=20).read() or b"null")


def inbox():
    out = []
    while more := api("GET", f"messages?after={out[-1]['id'] if out else 0}"): out += more
    return out


def check(name, ok, more=""):
    global fails
    fails += not ok
    print("ok  " if ok else "FAIL", name, "" if ok else more)


api("PUT", "items/send-1", {"state": "done", "project": "Recipe site", "title": "Search finds recipes by ingredient", "session": "Demo"})
try:
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chromium-headless-shell")

        def phone(w=390, h=760, dark=False):
            c = b.new_context(viewport={"width": w, "height": h}, has_touch=True, is_mobile=True, device_scale_factor=2, color_scheme="dark" if dark else "light", service_workers="block")
            c.set_default_timeout(6000)
            c.add_cookies([{"name": "board", "value": COOKIE, "url": BASE}])
            g = c.new_page(); g.errs, g.held, g.mode = [], [], ["pass"]
            g.on("pageerror", lambda e: g.errs.append(str(e)))
            def post(r):
                if r.request.method != "POST" or g.mode[0] == "pass": return r.continue_()
                if g.mode[0] == "hold": return g.held.append(r)
                if g.mode[0] == "lost reply": r.fetch()  # it arrives, but the phone never hears so
                r.abort()
            c.route("**/chat", post)
            return g

        def let(g):
            g.mode[0] = "pass"
            while g.held: g.held.pop(0).continue_()
        def until(g, ok, most=8000):
            for _ in range(most // 50):
                if ok(): return True
                g.wait_for_timeout(50)
            return False
        val = lambda g: g.input_value(".talk textarea")
        mine = lambda g: g.locator(".msg.you").evaluate_all("l => l.map(e => e.innerText.trim())")
        line = lambda g: g.locator("#log .line").inner_text() if g.locator("#log .line").count() else ""
        texts = lambda: [m["text"] for m in inbox()]
        def write(g, t): g.fill(".talk textarea", t); g.tap(".send")
        def shot(g, name):
            if OUT: g.wait_for_timeout(150); g.screenshot(path=f"{OUT}/{name}.png")

        for w, h in ((320, 568), (390, 760)):
            for dark in (False, True):
                k, g = f"{w}{' dark' if dark else ''}", phone(w, h, dark)
                name = f"send-{w}-{'dark' if dark else 'light'}"
                g.goto(BASE + "/chat"); g.evaluate("document.querySelector('.offer')?.remove()")
                n, g.mode[0] = len(inbox()), "hold"
                write(g, "Add a dark mode to the recipe site")
                check(f"{k}: it shows at once, the box is free", mine(g)[-1:] == ["Add a dark mode to the recipe site"] and val(g) == "" and g.locator(".talk textarea").is_enabled() and len(inbox()) == n)
                check(f"{k}: with a quiet Sending line", "Sending" in line(g), line(g))
                write(g, "And a print button"); shot(g, f"{name}-1")
                check(f"{k}: the next one lines up behind it", mine(g)[-2:] == ["Add a dark mode to the recipe site", "And a print button"])
                spot = lambda: g.locator(".msg.you").last.bounding_box()
                g.wait_for_timeout(100); before = spot(); g.evaluate("window.first = document.querySelector('.msg.you')")
                let(g); until(g, lambda: len(inbox()) == n + 2 and "Sending" not in line(g)); g.wait_for_timeout(100)
                check(f"{k}: both arrive once, in order", texts()[n:] == ["Add a dark mode to the recipe site", "And a print button"], texts()[n:])
                check(f"{k}: nothing jumps or doubles when it is confirmed", spot() == before and mine(g)[-2:] == ["Add a dark mode to the recipe site", "And a print button"] and len(mine(g)) == n + 2, (before, spot(), mine(g)))
                check(f"{k}: then the usual line", "Got it" in line(g), line(g))
                check(f"{k}: nothing sticks out, no script errors", g.evaluate("document.documentElement.scrollWidth <= innerWidth") and not g.errs, g.errs)
                g.mode[0] = "fail"; write(g, "Book the van for Friday"); until(g, lambda: "Not sent" in line(g))
                check(f"{k}: a failed one stays, with one tap to try again", mine(g)[-1] == "Book the van for Friday" and "Try again" in line(g) and val(g) == "", line(g)); shot(g, f"{name}-2")
                box = g.locator("#log .line button").last.bounding_box(); check(f"{k}: that button is big enough and in view", box["height"] >= 44 and box["y"] + box["height"] < g.locator(".talk").bounding_box()["y"] + 1, box)
                g.mode[0] = "pass"; g.tap("text=Try again"); until(g, lambda: "Got it" in line(g))
                check(f"{k}: and then it is there once", texts()[n:].count("Book the van for Friday") == 1 and mine(g).count("Book the van for Friday") == texts().count("Book the van for Friday"))
                g.context.close()

        g = phone(); g.goto(BASE + "/chat"); n = len(inbox())
        # The first try arrives, its reply does not
        g.mode[0] = "lost reply"; write(g, "Only once"); until(g, lambda: "Sending" not in line(g))
        g.wait_for_timeout(400); check("a try that arrived without a reply is not sent or shown twice", texts()[n:] == ["Only once"] and mine(g).count("Only once") == 1 and "Not sent" not in line(g), (texts()[n:], line(g)))
        # Order holds while the first one fails
        g.mode[0] = "fail"; write(g, "one"); write(g, "two"); until(g, lambda: "Not sent" in line(g)); g.mode[0] = "pass"; write(g, "three"); until(g, lambda: "Got it" in line(g))
        check("a later message never overtakes a failed one", texts()[n + 1:] == ["one", "two", "three"], texts()[n + 1:])
        # Taking it back
        g.mode[0] = "fail"; write(g, "Wrong wrods"); until(g, lambda: "Not sent" in line(g)); g.tap("text=Edit")
        check("Edit puts a failed one back in the box", val(g) == "Wrong wrods" and "Wrong wrods" not in mine(g) and "Not sent" not in line(g)); g.fill(".talk textarea", "")
        # Closing the page
        write(g, "Survives closing"); g.wait_for_timeout(100); g.mode[0] = "pass"; n = len(inbox()); g.reload(); until(g, lambda: len(inbox()) > n); g.wait_for_timeout(300)
        check("closed while sending: it goes out when the page is back", texts()[n:] == ["Survives closing"] and mine(g).count("Survives closing") == 1, texts()[n:])
        g.mode[0] = "fail"; write(g, "Yes, deploy it"); until(g, lambda: "Not sent" in line(g)); n = len(inbox())
        g.evaluate("localStorage.outbox = JSON.stringify(JSON.parse(localStorage.outbox).map(m => ({...m, at: m.at - 3600000})))"); g.mode[0] = "pass"
        g.goto(BASE + "/all"); check("other pages say that one is waiting", "Not sent" in g.inner_text(".tabbar a[href='/chat']"), g.inner_text(".tabbar"))
        g.goto(BASE + "/chat"); g.wait_for_timeout(700)
        check("an hour later it waits for my tap instead of going out by itself", "Not sent" in line(g) and mine(g)[-1] == "Yes, deploy it" and len(inbox()) == n)
        g.tap("text=Try again"); until(g, lambda: "Got it" in line(g)); check("one tap sends it", texts()[n:] == ["Yes, deploy it"])
        # From the home page and from a task
        g.goto(BASE + "/"); g.mode[0] = "hold"; n = len(inbox()); write(g, "From home"); g.wait_for_url("**/chat")
        check("from the home page: Chat opens with the message in it", mine(g)[-1] == "From home" and "Sending" in line(g), (mine(g)[-1:], line(g)))
        let(g); until(g, lambda: "Got it" in line(g)); check("sent once, though both pages tried", texts()[n:] == ["From home"], texts()[n:])
        g.goto(BASE + "/t/send-1"); g.mode[0] = "hold"; write(g, "Make it faster"); g.wait_for_url("**/chat")
        check("from a task: its title is on the message at once", mine(g)[-1].startswith("Search finds recipes by ingredient") and "Make it faster" in mine(g)[-1], mine(g)[-1:])
        let(g); until(g, lambda: "Got it" in line(g)); check("and the assistant knows the task", inbox()[-1]["about"]["id"] == "send-1")
        # Refreshing
        g.goto(BASE + "/chat"); g.wait_for_timeout(300); g.evaluate("window.was = [...document.querySelectorAll('.msg')]")
        api("POST", "messages", {"text": "On it.", "upto": inbox()[-1]["id"]}); until(g, lambda: g.locator(".msg.agent").count() > 0)
        check("a reply is added without rebuilding the rest", g.evaluate("was.every(e => e.isConnected)"))
        # A spoken one that fails and goes back to the box
        g.evaluate("localStorage.outbox = JSON.stringify([{cid: 'spoken-test-1', text: 'said out loud', about: '', title: '', spoken: true, at: 1}])"); g.reload()
        check("a waiting spoken message shows its mark", "Spoken" in mine(g)[-1]); g.tap("text=Edit")
        check("and keeps it in the box", g.input_value(".talk [name=spoken]") == "1" and val(g) == "said out loud"); n = len(inbox()); g.tap(".send"); until(g, lambda: len(inbox()) > n)
        check("and when sent", inbox()[-1]["spoken"] is True)
        # Two tabs
        t = g.context.new_page(); g.mode[0] = "hold"; n = len(inbox()); write(g, "Two tabs"); t.goto(BASE + "/chat"); let(g); until(g, lambda: "Got it" in line(g)); g.wait_for_timeout(500)
        check("two open tabs send it once", texts()[n:] == ["Two tabs"], texts()[n:])
        until(g, lambda: g.evaluate("localStorage.getItem('outbox')") is None)
        check("nothing is left behind", g.evaluate("Object.keys(localStorage).filter(k => !k.startsWith('marks-')).length") == 0 and not g.errs, (g.evaluate("JSON.stringify(localStorage)"), g.errs))
        b.close()
finally:
    api("DELETE", "items/send-1")
print("FAILED" if fails else "ALL PASS", fails)
sys.exit(bool(fails))
