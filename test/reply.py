"""Replying to one message in Chat: by finger, mouse and keyboard, at phone size, against an empty local board.
Usage: BASE=http://localhost:8799 uv run --with playwright==1.58.0 python test/reply.py [screenshot folder]"""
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


say = lambda text: api("POST", "messages", {"text": text, "upto": (inbox() or [{"id": 0}])[-1]["id"]})
MIC = "window.mics=[];window.SpeechRecognition=class{constructor(){mics.push(this)}start(){setTimeout(()=>this.onstart?.(),5)}stop(){this.onend?.()}abort(){}hear(t){this.onresult?.({results:[Object.assign([{transcript:t,confidence:1}],{isFinal:true})]})}}"
ASK = "The dark mode for the **recipe site** is ready.\n\n- Tests: 36 of 36 pass\n- To put it live, type: Yes, deploy dark mode"
api("PUT", "items/reply-1", {"state": "done", "project": "Recipe site", "title": "Search finds recipes by ingredient", "session": "Demo"})
try:
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chromium-headless-shell")

        def phone(w=390, h=760, dark=False, touch=True):
            c = b.new_context(viewport={"width": w, "height": h}, has_touch=touch, is_mobile=touch, device_scale_factor=2, color_scheme="dark" if dark else "light", service_workers="block")
            c.set_default_timeout(6000)
            c.add_cookies([{"name": "board", "value": COOKIE, "url": BASE}]); c.add_init_script(MIC)
            g = c.new_page(); g.errs, g.off = [], [False]
            g.on("pageerror", lambda e: g.errs.append(str(e)))
            c.route("**/chat", lambda r: r.abort() if g.off[0] and r.request.method == "POST" else r.continue_())
            g.x = c.new_cdp_session(g)
            return g

        def until(g, ok, most=8000):
            for n in range(most // 50):
                if ok(): return True
                if n % 10 == 5: g.evaluate("document.dispatchEvent(new Event('visibilitychange'))")  # a quiet Chat looks only every 20 seconds
                g.wait_for_timeout(50)
            return False
        def swipe(g, at, dx, dy=0, start=None, hold=None):
            at.evaluate("e => e.scrollIntoView({block: 'center'})"); r = at.bounding_box(); x0, y0 = start or r["x"] + min(60, r["width"] / 2), r["y"] + min(20, r["height"] / 2)
            t = lambda kind, *a: g.x.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": [{"x": a[0], "y": a[1]}] if a else []})
            t("touchStart", x0, y0)
            for n in range(1, 9): t("touchMove", x0 + dx * n / 8, y0 + dy * n / 8); g.wait_for_timeout(16)
            if hold: hold()
            t("touchEnd"); g.wait_for_timeout(260)
        bar = lambda g: g.locator(".talk .quote").inner_text() if g.locator(".talk .quote").is_visible() else ""
        val = lambda g: g.input_value(".talk textarea")
        claude, me = (lambda g: g.locator(".msg.agent").last), (lambda g: g.locator(".msg.you").last)
        def send(g, text=None):
            n = len(inbox())
            if text: g.fill(".talk textarea", text)
            g.tap(".send") if g.viewport_size["width"] < 1000 else g.click(".send")
            until(g, lambda: len(inbox()) > n); return inbox()[-1]
        def shot(g, name):
            if OUT: g.wait_for_timeout(150); g.screenshot(path=f"{OUT}/{name}.png")

        for w, h in ((320, 568), (390, 760)):
            for dark in (False, True):
                k, g = f"{w}{' dark' if dark else ''}", phone(w, h, dark)
                name = f"reply-{w}-{'dark' if dark else 'light'}"
                g.goto(BASE + "/chat"); g.evaluate("document.querySelector('.offer')?.remove()")
                send(g, "Add a dark mode to the recipe site"); say(ASK); send(g, "And what is left for the budget app?"); say("Two things: the export, and the March total."); until(g, lambda: "Two things" in g.inner_text("#log")); g.wait_for_timeout(200)
                asked = g.locator(".msg.agent", has_text="To put it live").last
                check(f"{k}: no button on the messages", g.locator(".msg button").count() == 0)
                y = g.evaluate("scrollY")
                swipe(g, asked, 110, hold=lambda: shot(g, f"{name}-1"))
                check(f"{k}: a swipe to the right quotes it above the box", "Claude" in bar(g) and "The dark mode for the recipe site is ready" in bar(g) and "**" not in bar(g), bar(g))
                check(f"{k}: the message is back in its place, ready to type", asked.evaluate("e => getComputedStyle(e).transform") in ("none", "matrix(1, 0, 0, 1, 0, 0)") and g.evaluate("document.activeElement.matches('.talk textarea')"))
                q = g.locator(".talk .quote"); r, x = q.bounding_box(), q.locator("button").bounding_box()
                check(f"{k}: one line or two, with a big enough way to remove it", r["height"] < 76 and min(x["width"], x["height"]) >= 44 and x["x"] + x["width"] <= w, (r, x))
                g.fill(".talk textarea", "Yes, deploy dark mode"); shot(g, f"{name}-2")
                got = send(g)
                check(f"{k}: the assistant gets the words and the quote apart", got["text"] == "Yes, deploy dark mode" and got["quote"]["who"] == "agent" and got["quote"]["text"] == ASK and got["spoken"] is False, got)
                until(g, lambda: "Got it" in g.inner_text("#log"))
                check(f"{k}: the sent message carries the quote, the box is clean", "Claude" in me(g).inner_text() and "The dark mode for the recipe site" in me(g).inner_text() and me(g).inner_text().endswith("Yes, deploy dark mode") and bar(g) == "", me(g).inner_text()); shot(g, f"{name}-3")
                g.evaluate("scrollTo(0, document.body.scrollHeight)"); me(g).locator(".q").tap(); g.wait_for_timeout(700)
                r = asked.bounding_box(); check(f"{k}: tapping the quote goes to the message", r["y"] >= 0 and r["y"] < g.locator(".talk").bounding_box()["y"] and g.url.endswith("/chat"), r)
                check(f"{k}: nothing sticks out, no script errors", g.evaluate("document.documentElement.scrollWidth <= innerWidth") and not g.errs, g.errs)
                g.context.close()

        g = phone(); g.goto(BASE + "/chat"); g.wait_for_timeout(200)
        swipe(g, claude(g), 110); g.tap(".talk .quote button"); check("one tap removes the quote", bar(g) == ""); check("and then nothing is quoted", send(g, "No quote")["quote"] is None)
        until(g, lambda: "Got it" in g.inner_text("#log"))
        swipe(g, me(g), 110); check("my own messages too", "You" in bar(g) and "No quote" in bar(g), bar(g))
        swipe(g, claude(g), 110); check("another swipe changes the quote", "Claude" in bar(g)); g.tap(".talk .quote button")
        swipe(g, claude(g), 30); check("a small nudge does nothing", bar(g) == "")
        swipe(g, claude(g), -120); check("nor a swipe to the left", bar(g) == "" and g.url.endswith("/chat"))
        swipe(g, claude(g), 40, 160); check("nor scrolling", bar(g) == "")
        swipe(g, claude(g), 120, start=8); check("the edge is left to the phone's Back", bar(g) == "" and g.url.endswith("/chat"))
        say("| " + " | ".join("column" + str(n) for n in range(12)) + " |\n|" + "---|" * 12 + "\n| " + " | ".join("valuevalue" for _ in range(12)) + " |"); until(g, lambda: g.locator(".msg table").count() > 0); g.wait_for_timeout(200)
        g.locator(".msg .scroll").last.evaluate("e => e.scrollLeft = 200"); swipe(g, g.locator(".msg .scroll").last, 110); check("a wide table scrolls instead", bar(g) == "" and g.locator(".msg .scroll").last.evaluate("e => e.scrollLeft") < 200)
        # Spoken, failed, reloaded
        say("Shall I send the invoice mail? Type: Yes, send it"); until(g, lambda: "invoice" in g.inner_text("#log")); swipe(g, claude(g), 110)
        g.tap(".mic"); g.wait_for_timeout(60); g.evaluate("mics.at(-1).hear('yes send it')"); g.tap(".mic"); got = send(g)
        check("a spoken reply keeps both marks", got["spoken"] is True and "invoice" in got["quote"]["text"] and "Spoken" in me(g).inner_text())
        until(g, lambda: "Got it" in g.inner_text("#log"))
        swipe(g, claude(g), 110); g.off[0] = True; n = len(inbox()); g.fill(".talk textarea", "Not now"); g.tap(".send"); check("the quote shows while sending", "invoice" in me(g).inner_text() and bar(g) == "")
        until(g, lambda: "Not sent" in g.inner_text("#log")); g.tap("text=Edit"); check("Edit brings the quote back too", val(g) == "Not now" and "invoice" in bar(g))
        g.tap(".send"); until(g, lambda: "Not sent" in g.inner_text("#log")); g.off[0] = False; g.tap("text=Try again"); until(g, lambda: len(inbox()) > n); check("Try again keeps it", "invoice" in inbox()[-1]["quote"]["text"])
        until(g, lambda: "Got it" in g.inner_text("#log")); swipe(g, claude(g), 110); g.reload(); check("a reload keeps the quote", "invoice" in bar(g)); g.tap(".talk .quote button"); g.reload(); check("a removed one stays away", bar(g) == "")
        g.goto(BASE + "/t/reply-1"); g.fill(".talk textarea", "Make it faster"); n = len(inbox()); g.tap(".send"); g.wait_for_url("**/chat"); until(g, lambda: len(inbox()) > n)
        check("a message about a task works as before", inbox()[-1]["about"]["id"] == "reply-1" and inbox()[-1]["quote"] is None)
        until(g, lambda: "Got it" in g.inner_text("#log")); g.wait_for_timeout(400); swipe(g, me(g), 110); got = send(g, "And smaller"); check("and can itself be quoted", got["quote"]["text"] == "Make it faster" and got["about"] is None)
        for n in range(62): say(f"Filler {n}")
        g.reload(); g.evaluate("localStorage.outbox = JSON.stringify([{cid: 'old-quote-1', text: 'About the first', about: '', title: '', spoken: false, at: Date.now(), quote: {id: " + str(inbox()[0]["id"]) + ", who: 'you', text: 'Add a dark mode'}}])"); g.reload()
        until(g, lambda: "Got it" in g.inner_text("#log")); me(g).locator(".q").tap(); g.wait_for_timeout(200)
        check("a quote of something no longer on the page says so", "older" in g.locator(".talk .say").inner_text())
        check("no script errors", not g.errs, g.errs); g.context.close()

        # A computer
        g = phone(1200, 800, touch=False); g.goto(BASE + "/chat"); say("Pick a colour for the header"); say("Second thing"); until(g, lambda: "Second thing" in g.inner_text("#log"))
        claude(g).dblclick(); check("a double click quotes", "Second thing" in bar(g) and g.evaluate("getSelection().isCollapsed")); g.keyboard.press("Escape"); check("Escape removes it", bar(g) == "")
        g.focus(".talk textarea"); g.keyboard.press("ArrowUp"); check("the up arrow in an empty box quotes the last message", "Second thing" in bar(g))
        g.keyboard.press("ArrowUp"); check("again: the one before", "Pick a colour" in bar(g)); g.keyboard.press("ArrowDown"); check("down goes back", "Second thing" in bar(g)); g.keyboard.press("ArrowUp")
        n = len(inbox()); g.keyboard.type("Green"); g.keyboard.press("ArrowUp"); check("with text in the box the arrows move in the text", "Pick a colour" in bar(g)); g.keyboard.press("Enter"); until(g, lambda: len(inbox()) > n)
        check("Enter sends it with the quote", inbox()[-1]["text"] == "Green" and "Pick a colour" in inbox()[-1]["quote"]["text"]); check("no script errors on a computer", not g.errs, g.errs)
        b.close()
finally:
    api("DELETE", "items/reply-1")
print("FAILED" if fails else "ALL PASS", fails)
sys.exit(bool(fails))
