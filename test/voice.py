"""Speaking a message: a pretend microphone in Chromium at phone size, against an empty local board.
Usage: BASE=http://localhost:8799 uv run --with playwright==1.58.0 python test/voice.py [screenshot folder]"""
import hashlib, hmac, json, os, sys, urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE, CONF = os.environ.get("BASE", "http://localhost:8799"), Path.home() / ".config/review-board"
PUB = (CONF / "publish.key").read_text().strip()
COOKIE = hmac.new((CONF / "view.key").read_text().strip().encode(), b"tasks-board-session-v1", hashlib.sha256).hexdigest()
OUT = sys.argv[1] if len(sys.argv) > 1 else None
fails = 0

# Stands in for the browser's recogniser. hear() speaks, fail() breaks it, quiet() ends a session as a long silence does.
MIC = """window.mics=[];window.SpeechRecognition=window.webkitSpeechRecognition=class{
constructor(){this.r=[];mics.push(this)}
start(){if(window.deaf)return setTimeout(()=>this.onstart?.(),5);this.on=true;setTimeout(()=>{if(window.refuse){this.on=false;this.onerror?.({error:window.refuse});this.onend?.()}else this.onstart?.()},5)}
stop(){if(!this.on)return;this.on=false;setTimeout(()=>{if(window.late){this.r.push([window.late,true,1]);this.tell()}this.onend?.()},window.slow||20)}
abort(){this.on=false}
tell(){this.onresult?.({resultIndex:0,results:this.r.map(([t,f,c])=>Object.assign([{transcript:t,confidence:c}],{isFinal:f}))})}
hear(t,f=true,c=1){if(!this.r.length||this.r.at(-1)[1])this.r.push([t,f,c]);else this.r[this.r.length-1]=[t,f,c];this.tell()}
fail(e){this.on=false;this.onerror?.({error:e});this.onend?.()}
quiet(){this.on=false;this.onend?.()}};
window.mic=()=>mics.at(-1);"""


def api(method, path, d=None):
    r = urllib.request.Request(BASE + "/api/" + path, method=method, data=d and json.dumps(d).encode(), headers={"authorization": "Bearer " + PUB})
    return json.loads(urllib.request.urlopen(r, timeout=20).read() or b"null")


def check(name, ok, more=""):
    global fails
    fails += not ok
    print("ok  " if ok else "FAIL", name, "" if ok else more)


def inbox():  # the board hands out 20 at a time
    out = []
    while more := api("GET", f"messages?after={out[-1]['id'] if out else 0}"): out += more
    return out


RAMBLE = "Add a dark mode to the recipe site, and also the budget app shows the wrong total for March, oh and remind me on Friday to book the van"
api("PUT", "items/done-1", {"state": "done", "project": "Recipe site", "title": "Search finds recipes by ingredient", "session": "Demo"})
api("PUT", "items/done-2", {"state": "done", "project": "Budget app", "title": "The March total skips refunds", "session": "Demo"})
try:
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chromium-headless-shell")

        def phone(w=390, h=760, dark=False, mic=MIC, android=True):
            c = b.new_context(viewport={"width": w, "height": h}, has_touch=True, is_mobile=True, device_scale_factor=2, color_scheme="dark" if dark else "light",
                              user_agent="Mozilla/5.0 (Linux; Android 15) Chrome/143 Mobile" if android else "Mozilla/5.0 (iPhone) Version/27 Safari")
            c.set_default_timeout(6000)
            c.add_cookies([{"name": "board", "value": COOKIE, "url": BASE}])
            c.add_init_script(mic)
            g = c.new_page()
            g.errs = []
            g.on("pageerror", lambda e: g.errs.append(str(e)))
            return g

        val = lambda g: g.input_value(".talk textarea")
        status = lambda g: g.locator(".talk .say").inner_text() if g.locator(".talk .say").is_visible() else ""
        def arrived(g, n):  # sending does not wait for the server, so the checks do
            for _ in range(100):
                if len(inbox()) > n: return
                g.wait_for_timeout(50)
        seen = lambda g, s: g.locator(s).is_visible()
        def send(g): n = len(inbox()); g.tap(".send"); arrived(g, n)
        def speak(g, path="/"):
            g.goto(BASE + path); unfold(g); g.tap(".mic"); g.wait_for_timeout(60)
        def unfold(g):  # on a question the box is folded away under the suggested answer
            if g.locator(".abar .alt:not([open])").count(): g.tap(".abar .alt>summary")
        def shot(g, name):
            if OUT: g.wait_for_timeout(150); g.screenshot(path=f"{OUT}/{name}.png")
        inside = lambda g, s: (lambda r: r and r["x"] >= 0 and r["x"] + r["width"] <= g.viewport_size["width"] and r["y"] >= 0 and r["y"] + r["height"] <= g.viewport_size["height"])(g.locator(s).bounding_box())

        # The whole way, at each size and colour
        for w, h in ((320, 568), (390, 760)):
            for dark in (False, True):
                k, g = f"{w}{' dark' if dark else ''}", phone(w, h, dark)
                name = f"{w}-{'dark' if dark else 'light'}"
                g.goto(BASE + "/"); g.evaluate("document.querySelector('.offer')?.remove()"); shot(g, f"{name}-1-home")
                m = g.locator(".mic").bounding_box()
                check(f"{k}: one mic, by the thumb, on the first screen", g.locator(".mic").count() == 1 and inside(g, ".mic") and m["y"] > h * .6 and m["x"] > w / 2 and min(m["width"], m["height"]) >= 44 and not seen(g, ".send"), m)
                g.tap(".mic"); g.wait_for_timeout(60)
                check(f"{k}: it says it is listening", "Listening" in g.get_attribute(".talk textarea", "placeholder") and g.inner_text(".mic") == "Stop" and not seen(g, ".send"))
                shot(g, f"{name}-2-listening")
                g.evaluate("mic().hear('Add a dark', false)")
                check(f"{k}: words show while speaking", val(g) == "Add a dark")
                g.evaluate("t => mic().hear(t, false)", RAMBLE); shot(g, f"{name}-3-words")
                check(f"{k}: Stop and Throw away stay on screen", inside(g, ".mic") and inside(g, ".toss"))
                g.evaluate("t => mic().hear(t)", RAMBLE)
                g.tap(".mic"); g.wait_for_timeout(60)
                check(f"{k}: after Stop the text can be edited and sent", val(g) == RAMBLE and seen(g, ".send") and not g.locator(".talk textarea").evaluate("t => t.readOnly") and inside(g, ".send") and inside(g, ".toss"))
                shot(g, f"{name}-4-check")
                check(f"{k}: nothing sticks out sideways", g.evaluate("document.documentElement.scrollWidth <= innerWidth"))
                n = len(inbox()); g.tap(".send"); g.wait_for_url("**/chat"); arrived(g, n); got = inbox()
                check(f"{k}: one tap sends it, marked as spoken", len(got) == n + 1 and got[-1]["text"] == RAMBLE and got[-1]["spoken"] is True)
                check(f"{k}: Chat shows it was spoken, the box is empty again", "Spoken" in g.locator(".msg.you").last.inner_text() and val(g) == "" and seen(g, ".mic") and not seen(g, ".toss"))
                shot(g, f"{name}-5-chat")
                check(f"{k}: no script errors", not g.errs, g.errs)
                g.context.close()

        g = phone()
        # Typing stays typing
        g.goto(BASE + "/chat"); g.fill(".talk textarea", "typed words")
        check("typed text hides the mic", not seen(g, ".mic") and seen(g, ".send") and not seen(g, ".toss"))
        n = len(inbox()); send(g)
        check("a typed message has no mark", len(inbox()) == n + 1 and inbox()[-1]["spoken"] is False)
        g.goto(BASE + "/"); g.fill(".talk textarea", "typed at home"); send(g); g.wait_for_url("**/chat")  # home opens Chat after it
        check("typing on the home page still sends", inbox()[-1]["text"] == "typed at home" and inbox()[-1]["spoken"] is False)

        # Throwing away
        speak(g, "/chat"); g.evaluate("mic().hear('Never mind this')"); n = len(inbox()); g.tap(".toss")
        check("one tap throws it away and stops listening", val(g) == "" and seen(g, ".mic") and not g.evaluate("mics.some(m => m.on)") and len(inbox()) == n)
        g.tap(".talk .say button")
        check("a wrong tap can be undone", val(g) == "Never mind this" and seen(g, ".send"))
        g.tap(".toss"); g.reload()
        check("thrown away stays away", val(g) == "")
        g.fill(".talk textarea", "now typed"); send(g)
        check("typing after that is not marked", inbox()[-1]["spoken"] is False)

        # Editing keeps the mark, emptying it by hand drops it
        speak(g, "/chat"); g.evaluate("mic().hear('Ask George')"); g.tap(".mic"); g.fill(".talk textarea", "Yes, deploy it"); send(g)
        check("an edited spoken message keeps its mark", inbox()[-1]["text"] == "Yes, deploy it" and inbox()[-1]["spoken"] is True)
        speak(g, "/chat"); g.evaluate("mic().hear('x')"); g.tap(".mic"); g.fill(".talk textarea", ""); g.fill(".talk textarea", "typed from nothing"); send(g)
        check("text typed from an empty box is typed", inbox()[-1]["spoken"] is False)

        # Long and rambling
        speak(g, "/chat"); g.evaluate("mic().hear('First task.')"); g.evaluate("mic().quiet()"); g.wait_for_timeout(400)
        g.evaluate("mic().hear('Second task.')")
        check("a pause does not end it", val(g) == "First task. Second task." and g.inner_text(".mic") == "Stop")
        g.tap(".mic"); g.wait_for_timeout(60); g.tap(".mic"); g.wait_for_timeout(60); g.evaluate("mic().hear('Third task.')"); g.tap(".mic")
        check("the mic adds more to a spoken message", val(g) == "First task. Second task. Third task.")
        g.tap(".toss")
        speak(g, "/chat"); g.evaluate("['add','add dark','add dark mode'].forEach(t => {mic().r.push([t,true,0]);mic().tell()})")
        check("a phone that repeats itself is written once", val(g) == "add dark mode", val(g))
        g.tap(".toss")
        speak(g, "/chat"); g.evaluate("window.late='and the end'; mic().hear('The start')"); g.tap(".mic"); g.wait_for_timeout(120)
        check("the last words arrive after Stop", val(g) == "The start and the end", val(g)); g.tap(".toss")
        speak(g, "/chat"); g.evaluate("window.late='TOO LATE'; window.slow=300; mic().hear('Mine')"); g.tap(".mic"); g.fill(".talk textarea", "Mine, edited"); g.wait_for_timeout(450)
        check("but never over my own edit", val(g) == "Mine, edited", val(g)); g.tap(".toss")
        speak(g, "/chat"); g.evaluate("mic().hear('word '.repeat(1950))"); g.wait_for_timeout(100)
        check("a message at its longest stops by itself, nothing cut", g.inner_text(".mic") != "Stop" and "long" in status(g) and len(val(g)) > 9500, status(g)); g.tap(".toss")

        # Things that go wrong
        for error, want in (("not-allowed", "blocked"), ("audio-capture", "microphone"), ("service-not-allowed", "keyboard")):
            g.goto(BASE + "/chat"); g.evaluate("e => window.refuse = e", error); g.tap(".mic"); g.wait_for_timeout(80)
            check(f"{error}: says what to do, and typing works", want in status(g) and seen(g, ".mic") and g.inner_text(".mic") != "Stop" and not g.locator(".talk textarea").evaluate("t => t.readOnly"), status(g))
            if error == "not-allowed": shot(g, "refused")
        speak(g, "/chat"); g.evaluate("mic().fail('no-speech')"); g.wait_for_timeout(400); g.evaluate("mic().fail('no-speech')"); g.wait_for_timeout(60)
        check("nothing heard: stops and says so", "didn't hear" in status(g) and g.inner_text(".mic") != "Stop", status(g)); shot(g, "silence")
        speak(g, "/chat"); g.evaluate("mic().hear('Keep these words', false)"); g.evaluate("mic().fail('network')")
        check("connection lost: the words stay", val(g) == "Keep these words" and "kept" in status(g) and seen(g, ".send"), status(g)); shot(g, "offline")
        g.reload(); check("and after the page is closed", val(g) == "Keep these words" and seen(g, ".toss") and "not sent" in status(g).lower(), status(g))
        g.goto(BASE + "/"); check("also on the home page", val(g) == "Keep these words")
        n = len(inbox()); send(g); g.wait_for_url("**/chat"); check("sent once, then forgotten", len(inbox()) == n + 1 and inbox()[-1]["spoken"] is True and val(g) == "")
        g.reload(); check("and does not come back", val(g) == "")
        speak(g, "/chat"); g.evaluate("mic().hear('Before the lock', false)")
        g.evaluate("Object.defineProperty(document,'visibilityState',{value:'hidden',configurable:true});document.dispatchEvent(new Event('visibilitychange'))")
        check("screen lock: stops listening, keeps the words", not g.evaluate("mics.some(m => m.on)") and val(g) == "Before the lock" and seen(g, ".send") and "kept" in status(g), status(g)); g.tap(".toss")
        g.clock.install(); g.goto(BASE + "/chat"); g.evaluate("window.deaf = true"); g.tap(".mic"); g.clock.run_for(16000)
        check("a microphone that never answers is noticed", g.inner_text(".mic") != "Stop" and "keyboard" in status(g), status(g))
        g.context.close()

        g = phone(); g.clock.install(); g.goto(BASE + "/"); g.tap(".mic"); g.clock.run_for(50); g.evaluate("window.here = 1")
        g.evaluate("setInterval(() => mic().hear('', false), 5000)"); g.clock.run_for(62000)
        check("the home page never reloads while listening", g.evaluate("window.here") == 1)
        g.context.close()
        g = phone(mic="delete window.SpeechRecognition; delete window.webkitSpeechRecognition"); g.goto(BASE + "/")
        check("no speech in this browser: no mic, the box works", not seen(g, ".mic") and seen(g, ".talk textarea") and not g.errs)
        g.context.close()

        # About one task: the same box, also marked
        g = phone(); speak(g, "/t/done-1"); g.evaluate("mic().hear('Make it faster')"); g.tap(".mic"); send(g)
        check("speaking about a task keeps the task and the mark", inbox()[-1]["about"]["id"] == "done-1" and inbox()[-1]["spoken"] is True)
        g.goto(BASE + "/all"); check("Everything has no mic", g.locator(".mic").count() == 0)
        check("no script errors", not g.errs, g.errs)
        g.context.close()

        # The box under a question's answers: the same mic, for your own words
        ask = lambda i, title: api("PUT", "items/" + i, {"state": "review", "silent": True, "project": "Recipe site", "title": title, "summary": "People pick a recipe faster when they see it.", "options": ["Show it", "Leave it out"], "pick": 0, "why": "4 of 5 popular recipe sites do.", "session": "Demo"})
        note = lambda g: g.input_value("textarea[name=note]")
        LONG = "Show it, but only on the big cards, and write minutes in full because the short form looks like meters, and leave it out on the printed page"
        for w, h in ((320, 568), (390, 760)):
            for dark in (False, True):
                k, name = f"question {w}{' dark' if dark else ''}", f"q-{w}-{'dark' if dark else 'light'}"
                ask("open-1", "Show cooking time on every recipe card?"); ask("open-2", "Second question")
                g = phone(w, h, dark); g.goto(BASE + "/"); g.evaluate("document.querySelector('.offer')?.remove()"); shot(g, f"{name}-1")
                colour = lambda s: g.locator(s).first.evaluate("e => getComputedStyle(e).backgroundColor")
                check(f"{k}: the suggested answer on the first screen", inside(g, ".opt.pick")); unfold(g)
                check(f"{k}: one tap shows the other answer and the mic on the same screen", g.locator(".mic").count() == 1 and inside(g, ".opt.pick") and inside(g, "form.answer .opt[name=choice]:not(.pick)") and inside(g, ".mic") and not seen(g, ".send"))
                check(f"{k}: the suggested answer stays the main button", colour(".mic") != colour(".opt.pick"))
                g.tap(".mic"); g.wait_for_timeout(60); g.evaluate("t => mic().hear(t, false)", LONG); shot(g, f"{name}-2")
                check(f"{k}: words show live, Stop and Throw away in view", note(g) == LONG and g.inner_text(".mic") == "Stop" and inside(g, ".mic") and inside(g, ".toss"))
                g.evaluate("t => mic().hear(t)", LONG); g.tap(".mic"); g.wait_for_timeout(60); shot(g, f"{name}-3")
                check(f"{k}: then it can be edited and sent, nothing went by itself", seen(g, ".send") and inside(g, ".send") and not g.locator("textarea[name=note]").evaluate("t => t.readOnly") and api("GET", "items/open-1")["state"] == "review")
                check(f"{k}: nothing sticks out sideways", g.evaluate("document.documentElement.scrollWidth <= innerWidth"))
                g.tap(".send"); g.wait_for_url("**/?sent=open-1*")
                check(f"{k}: Undo is there, the next question starts empty", seen(g, ".toast form button") and "Second question" in g.inner_text("h1") and note(g) == "" and not g.evaluate("Object.keys(localStorage).filter((k) => !k.startsWith('marks-'))"))
                g.goto(BASE + "/t/open-1"); check(f"{k}: the answer says it was spoken", "Spoken" in g.inner_text(".said") and LONG in g.inner_text(".said")); shot(g, f"{name}-4")
                g.goto(BASE + "/?sent=open-1"); g.tap(".toast form button"); g.wait_for_url("**/t/open-1")
                check(f"{k}: Undo brings the question back", seen(g, "form.answer") and api("GET", "items/open-1")["state"] == "review")
                check(f"{k}: no script errors", not g.errs, g.errs); g.context.close()
        g = phone(); speak(g, "/t/open-1"); g.evaluate("mic().hear('Half a thought', false)")
        x = g.context.new_cdp_session(g); y = g.locator("h1").bounding_box()["y"] + 10
        touch = lambda t, *a: x.send("Input.dispatchTouchEvent", {"type": t, "touchPoints": [{"x": a[0], "y": a[1]}] if a else []})
        touch("touchStart", 330, y); [(touch("touchMove", 330 - 25 * n, y), g.wait_for_timeout(20)) for n in range(1, 11)]; touch("touchEnd"); g.wait_for_url("**/t/open-2"); g.wait_for_timeout(100)
        check("a swipe while speaking: the next question is empty and silent", note(g) == "" and g.evaluate("mics.length") == 0 and g.inner_text(".mic") != "Stop")
        g.goto(BASE + "/t/open-1"); check("the words wait at their own question", note(g) == "Half a thought" and seen(g, ".toss") and api("GET", "items/open-1")["state"] == "review")
        g.tap(".toss"); g.fill("textarea[name=note]", "typed note"); check("typed words hide the mic", not seen(g, ".mic") and seen(g, ".send")); g.fill("textarea[name=note]", "")
        g.tap(".mic"); g.wait_for_timeout(60); g.evaluate("mic().hear('and keep it small')"); g.tap(".opt.pick"); g.wait_for_url("**/?sent=open-1*")
        check("an answer tapped with spoken words in the box carries both", "Sent: Show it. and keep it small" in g.inner_text(".toast"))
        g.tap(".toast form button"); g.wait_for_url("**/t/open-1")
        speak(g, "/t/open-1"); g.evaluate("mic().hear('Say this')"); g.tap(".mic"); g.wait_for_timeout(60); ask("open-1", "Changed meanwhile?"); g.tap(".send"); g.wait_for_url("**/answer")
        check("refused because the question changed: the words stay, still marked", note(g) == "Say this" and g.input_value(".answer [name=spoken]") == "1" and "changed" in g.inner_text(".error"))
        g.context.close()
        b.close()
finally:
    for i in ("done-1", "done-2", "open-1", "open-2"): api("DELETE", "items/" + i)
print("FAILED" if fails else "ALL PASS", fails)
sys.exit(bool(fails))
