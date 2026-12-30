"""Enter sends an answer, and a message can be sent to be done first. Needs an empty local board. OUT=<folder> keeps pictures.
Usage: BASE=http://localhost:8799 uv run --with playwright==1.58.0 python test/first.py"""
import hashlib, hmac, json, os, subprocess, sys, time, urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE, CONF = os.environ.get("BASE", "http://localhost:8799"), Path.home() / ".config/review-board"
assert "localhost" in BASE, "local board only"
PUB = (CONF / "publish.key").read_text().strip()
COOKIE = hmac.new((CONF / "view.key").read_text().strip().encode(), b"tasks-board-session-v1", hashlib.sha256).hexdigest()
fails, made, OUT = 0, [], os.environ.get("OUT")


def api(method, path, d=None):
    r = urllib.request.Request(BASE + "/api/" + path, method=method, data=d and json.dumps(d).encode(), headers={"authorization": "Bearer " + PUB})
    return json.loads(urllib.request.urlopen(r, timeout=20).read() or b"null")


def check(name, ok, more=""):
    global fails
    fails += not ok
    print("ok  " if ok else "FAIL", name, "" if ok else str(more)[:600], flush=True)


def inbox():
    out = []
    while more := api("GET", f"messages?after={out[-1]['id'] if out else 0}"): out += more
    return out


def item(i, state, **k):
    made.append(i); api("PUT", "items/" + i, {"state": state, "project": "Garden", "title": "Task " + i, "summary": "s", "silent": True, **k}); time.sleep(.01)


def question(i): api("DELETE", "items/" + i); item(i, "review", options=["Red", "Blue"], pick=0, why="w")


def gone():
    for i in dict.fromkeys(made): api("DELETE", "items/" + i)


# The answer as stored, seen or not by a session (the undo time hides it from one).
def stored(g, i):
    g.wait_for_timeout(400)
    return g.request.get(BASE + "/t/" + i).text()


try:
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chromium-headless-shell")

        def screen(w=1280, h=800, dark=False, touch=False, js=True):
            c = b.new_context(viewport={"width": w, "height": h}, has_touch=touch, is_mobile=touch, device_scale_factor=2, color_scheme="dark" if dark else "light", service_workers="block", java_script_enabled=js)
            c.set_default_timeout(8000)
            c.add_cookies([{"name": "board", "value": COOKIE, "url": BASE}, {"name": "layout", "value": "list", "url": BASE}])
            g = c.new_page(); g.errs, g.posts = [], []
            g.on("pageerror", lambda e: g.errs.append(str(e)))
            g.on("request", lambda r: r.method == "POST" and "/answer" in r.url and g.posts.append(r.post_data or ""))
            return g

        def go(g, path): g.goto(BASE + path); g.wait_for_timeout(900 if path.startswith("/?") else 300)
        sent = lambda g: "You said" in stored(g, "q1")
        note = "textarea[name=note]"

        # ---- Enter in the answer box ----
        for where, path in (("page", "/t/q1"), ("home", "/")):
            question("q1"); g = screen(); go(g, path)
            g.click(note); g.keyboard.press("Enter"); g.wait_for_timeout(300)
            check(f"{where}: Enter in an empty answer box sends nothing and adds no line", not g.posts and g.input_value(note) == "", (g.posts, g.input_value(note)))
            g.keyboard.type("   "); g.keyboard.press("Enter"); g.wait_for_timeout(300)
            check(f"{where}: nor with only spaces", not g.posts, g.posts)
            g.fill(note, "one"); g.keyboard.press("Shift+Enter"); g.keyboard.type("two")
            check(f"{where}: Shift+Enter is a new line", g.input_value(note) == "one\ntwo" and not g.posts, g.input_value(note))
            g.evaluate("document.querySelector('textarea[name=note]').dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', isComposing: true, bubbles: true, cancelable: true }))")
            g.evaluate("document.querySelector('textarea[name=note]').dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', repeat: true, bubbles: true, cancelable: true }))")
            g.wait_for_timeout(300); check(f"{where}: Enter while composing, or held, does nothing", not g.posts, g.posts)
            g.keyboard.down("Enter"); g.keyboard.down("Enter"); g.keyboard.up("Enter"); g.wait_for_timeout(1000)
            text = stored(g, "q1")
            check(f"{where}: Enter sends the words, once, with no suggested answer", len(g.posts) == 1 and "choice=&" in g.posts[0] + "&" and "You said" in text and "<strong>one\r<br>two</strong>" in text, (g.posts, g.url))
            check(f"{where}: no script errors", not g.errs, g.errs); g.context.close()

        question("q1"); question("q2"); g = screen(); go(g, "/all")
        g.locator(".lane .card[href='/t/q1']").click(); g.locator(".peek.in").wait_for(); g.wait_for_timeout(700)
        g.click(".peek " + note); g.keyboard.type("from the panel"); g.keyboard.press("Enter")
        g.locator("#pk-title", has_text="Task q2").wait_for()
        check("panel: Enter sends and goes on to the next task", len(g.posts) == 1 and "from the panel" in stored(g, "q1"), g.posts)
        g.context.close()

        question("q1"); g = screen(390, 844, touch=True); go(g, "/t/q1")
        g.tap(note); g.keyboard.type("one"); g.keyboard.press("Enter"); g.keyboard.type("two"); g.wait_for_timeout(300)
        check("phone: Enter is a new line", g.input_value(note) == "one\ntwo" and not g.posts, (g.input_value(note), g.posts))
        g.set_viewport_size({"width": 390, "height": 420}); g.evaluate("document.activeElement.scrollIntoView({ block: 'nearest' })"); g.wait_for_timeout(300)
        r = g.locator("form.answer .send").bounding_box()
        check("phone: with the keyboard open Send is in reach", r and r["y"] >= 0 and r["y"] + r["height"] <= 421 and r["height"] >= 44, r)
        g.context.close()

        item("y1", "building", yes="Put the gate live"); g = screen(); go(g, "/t/y1")
        g.fill("main>.yes .word", "no"); g.press("main>.yes .word", "Enter"); g.wait_for_timeout(400)
        check("a typed-yes box is as before", not api("GET", "items/y1").get("typed"))
        g.context.close()
        # ---- the button ----
        VOICE = ("window.SpeechRecognition = window.webkitSpeechRecognition = class { start() { setTimeout(() => { this.onstart?.(); setTimeout(() => this.onresult?.({ results: [Object.assign([{ transcript: 'said out loud' }], { isFinal: true })] }), 50); }); }"
                 " stop() { setTimeout(() => this.onend?.()); } abort() { this.stop(); } };")
        item("t1", "building", session="Demo"); question("q1")
        def measure(g, form):
            return g.evaluate("""(form) => { const f = document.querySelector(form), box = (s) => { const e = f.querySelector(s); if (!e.checkVisibility()) return null; const r = e.getBoundingClientRect(); return [r.left, r.right, r.top, r.width, r.height]; };
              const t = f.querySelector('textarea'), s = getComputedStyle(t);
              return { first: box('.first'), send: box('.send'), text: t.clientWidth - parseFloat(s.paddingLeft) - parseFloat(s.paddingRight), wide: document.documentElement.scrollWidth - innerWidth }; }""", form)
        def right(name, g, form):
            m = measure(g, form); f, s = m["first"], m["send"]
            check(f"{name}: with text the button stands directly left of Send, 44 wide", f and s and abs(f[3] - 44) < 1 and f[4] >= 44 and -1 <= s[0] - f[1] <= 9 and abs(f[2] - s[2]) < 2, m)
            check(f"{name}: the text keeps its room and nothing scrolls sideways", m["text"] >= 120 and m["wide"] <= 0, m)
        def empty(name, g, form):
            m = measure(g, form); check(f"{name}: an empty box has no button", m["first"] is None and m["send"] is None, m)
        def shot(g, name):
            if OUT: g.wait_for_timeout(200); g.screenshot(path=f"{OUT}/{name}.png")
        for w, h, touch in ((320, 568, True), (390, 844, True), (1440, 900, False)):
            for dark in (False, True):
                k = f"{w}{' dark' if dark else ''}"; g = screen(w, h, dark, touch); g.context.add_init_script(VOICE)
                for where, path, form in (("Chat", "/chat", "form.talk"), ("Home", "/", "form.talk"), ("task", "/t/t1", "form.talk"), ("answer", "/t/q1", "form.answer")):
                    go(g, path); g.evaluate("document.querySelector('.offer')?.remove()")
                    if path != "/" or not g.locator("form.answer").count():
                        empty(f"{k} {where}", g, form)
                    else: form = "form.answer"  # home shows the open question
                    g.fill(form + " textarea", "Is the shop page still down?"); right(f"{k} {where}", g, form)
                    g.fill(form + " textarea", ""); empty(f"{k} {where}, emptied", g, form)
                    g.locator(form + " .pick-file").set_input_files({"name": "note.txt", "mimeType": "text/plain", "buffer": b"words"}); g.locator(form + " .att .shut").wait_for()
                    right(f"{k} {where}, with a file", g, form); g.locator(form + " .att .shut").click()
                    g.locator(form + " .mic").click(); g.wait_for_timeout(200)
                    check(f"{k} {where}: not while it listens", measure(g, form)["first"] is None)
                    g.locator(form + " .mic").click(); g.wait_for_timeout(300); right(f"{k} {where}, a recording", g, form)
                    g.locator(form + " .toss").click()
                    g.evaluate("localStorage.clear()"); g.evaluate("sessionStorage.clear()")
                check(f"{k}: no script errors", not g.errs, g.errs); g.context.close()
        g = screen(); go(g, "/all"); g.locator(".lane .card[href='/t/t1']").click(); g.locator(".peek.in").wait_for(); g.wait_for_timeout(700)
        empty("panel", g, ".peek form.talk"); g.fill(".peek textarea", "from the panel"); right("panel", g, ".peek form.talk")
        check("its label and tooltip", g.locator(".peek .first").get_attribute("aria-label") == g.locator(".peek .first").get_attribute("title") == "Do this first")
        g.context.close()

        # ---- sending ----
        newest = lambda: inbox()[-1]
        def until(g, ok, most=10000):
            for _ in range(most // 100):
                if ok(): return True
                g.wait_for_timeout(100)
            return False
        marks = lambda g: g.locator(".msg.you").evaluate_all("l => l.map(e => [e.lastChild.textContent, !!e.querySelector('.ref') && e.querySelector('.ref').textContent])")
        answer_all = lambda: api("POST", "messages", {"text": "Done.", "upto": newest()["id"]})
        g = screen(390, 844, True, True); go(g, "/chat")
        g.fill(".talk textarea", "ordinary"); g.tap(".talk .send"); until(g, lambda: inbox() and newest()["text"] == "ordinary")
        check("Send stays as it was", "first" not in newest(), newest())
        g.fill(".talk textarea", "the urgent one"); g.tap(".talk .first"); until(g, lambda: newest()["text"] == "the urgent one")
        check("the button sends it first", newest().get("first") is True, newest())
        check("with a First mark at the message", marks(g)[-2:] == [["ordinary", False], ["the urgent one", "First"]], marks(g))
        go(g, "/chat"); check("also after a reload", marks(g)[-1] == ["the urgent one", "First"], marks(g))
        shot(g, "phone-dark-chat-sent")
        low, urgent = inbox()[-2]["id"], newest()["id"]
        api("POST", "messages", {"text": "Did the urgent one.", "upto": low - 1, "ahead": [urgent]}); go(g, "/chat")
        check("answered ahead of an older one: the mark goes, the older one still waits", marks(g)[-1] == ["the urgent one", False] and g.locator("#log .line").count() == 1 and g.get_attribute("#log", "data-waiting") == "1", (marks(g), g.locator("#log").inner_text()[-200:]))
        api("POST", "messages", {"text": "And the other.", "upto": urgent}); go(g, "/chat")
        check("then nothing waits", not g.locator("#log .line:not(.off)").count() and g.get_attribute("#log", "data-waiting") == "")
        # a bad line
        down = [True]; g.context.route("**/chat", lambda r: r.abort() if r.request.method == "POST" and down[0] else r.continue_())
        g.fill(".talk textarea", "after the bad line"); g.tap(".talk .first"); g.locator("#log .line button", has_text="Try again").wait_for(timeout=15000)
        check("a failed one keeps its mark", marks(g)[-1] == ["after the bad line", "First"], marks(g))
        down[0] = False; g.tap("text=Try again"); until(g, lambda: newest()["text"] == "after the bad line")
        check("and is still first when it arrives", newest().get("first") is True, newest()); answer_all()
        for path, words in (("/", "from home"), ("/t/t1", "from a task")):
            go(g, path)
            if path == "/" and g.locator("form.answer").count(): continue
            g.fill(".talk textarea", words); g.tap(".talk .first"); g.wait_for_url("**/chat"); until(g, lambda: newest()["text"] == words)
            check(f"{words}: first too", newest().get("first") is True, newest()); answer_all()
        g.context.close()

        # the keys
        for platform, label in (("MacIntel", "⌘⇧Enter"), ("Linux x86_64", "Ctrl+Shift+Enter")):
            g = screen(); g.context.add_init_script(f"Object.defineProperty(navigator, 'platform', {{ get: () => '{platform}' }})"); go(g, "/chat")
            g.keyboard.press("?"); text = g.locator(".keys").inner_text()
            check(f"{platform}: ? names the shortcut its way", label in text and "do this first" in text, text); g.keyboard.press("Escape")
            for combo in ("Meta+Shift+Enter", "Control+Shift+Enter"):
                words = f"{platform} {combo}"; g.fill(".talk textarea", words); g.press(".talk textarea", combo); until(g, lambda: newest()["text"] == words)
                check(f"{words}: sends it first", newest().get("first") is True and g.input_value(".talk textarea") == "", newest())
            g.fill(".talk textarea", "a"); g.press(".talk textarea", "Shift+Enter"); g.keyboard.type("b")
            check(f"{platform}: Shift+Enter is still a new line", g.input_value(".talk textarea") == "a\nb")
            g.press(".talk textarea", "Enter"); until(g, lambda: newest()["text"] == "a\nb")
            check(f"{platform}: Enter still sends the usual way", "first" not in newest(), newest())
            g.context.close()
        answer_all()
        for key, path in (("t", "/all"), ("e", "/all")):
            g = screen(); go(g, "/chat"); g.keyboard.press(key); g.wait_for_url("**" + path)
            check(f"{key.upper()} opens Tasks", g.url == BASE + path, g.url); g.context.close()

        # ---- answers ----
        question("q1"); g = screen(); go(g, "/t/q1")
        g.fill(note, "do it now"); g.press(note, "Control+Shift+Enter"); g.wait_for_url("**/?sent=q1**")
        q = api("GET", "items/q1")
        check("an answer sent first marks the task, with no suggested answer picked", len(g.posts) == 1 and "first=1" in g.posts[0] and "choice" not in g.posts[0], g.posts)
        g.context.close()
        question("q2"); g = screen(390, 844, False, True); go(g, "/t/q2")
        g.fill(note, "with a file"); g.locator("form.answer .pick-file").set_input_files({"name": "note.txt", "mimeType": "text/plain", "buffer": b"words"}); g.locator("form.answer .att .shut").wait_for()
        g.tap("form.answer .first"); g.wait_for_url("**/?sent=q2**"); g.context.close()
        time.sleep(9)  # past the undo time
        due = api("GET", "answers")
        check("both come to the assistant as first", [d.get("first") for d in due if d["id"] in ("q1", "q2")] == [True, True], due)
        question("q3"); api("PUT", "items/q3", {"options": ["Red", "Blue"]})
        env = {**os.environ, "REVIEW_BOARD_URL": BASE}
        out = subprocess.run([sys.executable, str(Path(__file__).resolve().parent.parent / "bin/review"), "wait", "q3", "q1", "--timeout", "30"], env=env, capture_output=True, text=True, timeout=60).stdout
        check('review wait prints "first": true', '"first": true' in out and '"id": "q1"' in out, out)

        # ---- an open task sent earlier ----
        gone(); made.clear()
        for i, state in (("old", "queued"), ("new", "queued"), ("busy", "building"), ("fin", "done")): item(i, state, session="Demo")
        answer_all(); n = len(inbox())
        g = screen(390, 844, True, True); go(g, "/t/old")
        press = lambda: g.tap(".sline button")
        check("a task: Do this first at the end of the state line", g.locator(".sline button").inner_text() == "Do this first" and g.evaluate("(() => { const [a, b] = [document.querySelector('.sline'), document.querySelector('.sline button')].map((e) => e.getBoundingClientRect()); return Math.abs(a.right - b.right) < 1 && b.height >= 44; })()"))
        shot(g, "phone-dark-task")
        press(); g.wait_for_load_state(); g.locator(".sline button[aria-pressed=true]").wait_for()
        check("pressed: it says Goes first", g.locator(".sline button").inner_text() == "Goes first" and api("GET", "items/old").get("first"))
        m = inbox()[n:]
        check("and the assistant gets one message about it, marked first", len(m) == 1 and m[0].get("first") and m[0]["about"]["id"] == "old", m)
        go(g, "/all")
        top = g.locator("section.next a.card").first
        check("the list has it on top of its group, with Goes first", top.get_attribute("href") == "/t/old" and "Goes first" in top.inner_text(), top.inner_text())
        shot(g, "phone-dark-list")
        go(g, "/t/old"); press(); g.locator(".sline button[aria-pressed=false]").wait_for()
        check("pressed again: the mark goes and no message is sent", not api("GET", "items/old").get("first") and len(inbox()) == n + 1)
        go(g, "/all"); check("and it is back in its place", g.locator("section.next a.card").first.get_attribute("href") == "/t/new" and not g.locator(".card.goes").count())
        for i, change in (("old", {"summary": "started"}), ("busy", {"state": "done"})):
            go(g, "/t/" + i); press(); g.locator(".sline button[aria-pressed=true]").wait_for()
            api("PUT", "items/" + i, change); check(f"until the session changes it ({list(change)[0]})", not api("GET", "items/" + i).get("first"))
        go(g, "/t/fin"); check("a finished task has no button", not g.locator(".sline").count())
        g.fill(".talk textarea", "look again"); g.tap(".talk .first"); g.wait_for_url("**/chat")
        check("nor does a note on it mark it", until(g, lambda: newest()["text"] == "look again") and not api("GET", "items/fin").get("first"))
        go(g, "/t/new"); g.fill(".talk textarea", "a note"); g.tap(".talk .first"); g.wait_for_url("**/chat"); until(g, lambda: newest()["text"] == "a note")
        check("a note on an open task sent first marks the task", api("GET", "items/new").get("first"))
        g.context.close(); answer_all()
        question("ask"); g = screen(); go(g, "/t/ask"); check("a question has no such line", not g.locator(".sline").count()); g.context.close()

        # ---- a long queue ----
        head = {"Origin": BASE}; g = screen(); start = newest()["id"]
        for k in range(22): g.context.request.post(BASE + "/chat", form={"text": f"queued {k}"}, headers=head, max_redirects=0)
        g.context.request.post(BASE + "/chat", form={"text": "jump the queue", "first": "1"}, headers=head, max_redirects=0)
        got = api("GET", f"messages?after={start}&first=1")
        check("one sent first is handed over at once, also behind a long queue", len(got) == 21 and got[-1]["text"] == "jump the queue" and got[-1]["beyond"] and got[-1]["first"], [m["text"] for m in got[-3:]])
        check("an older assistant still gets them in order, none skipped", len(api("GET", f"messages?after={start}")) == 20)
        answer_all(); g.context.close()

        # ---- without scripts ----
        question("ns"); item("t2", "building"); g = screen(390, 844, False, True, js=False)
        g.goto(BASE + "/chat"); g.fill(".talk textarea", "no scripts"); g.tap(".talk .first"); g.wait_for_load_state("load")
        until(g, lambda: newest()["text"] == "no scripts"); check("without scripts: the Chat button", newest().get("first") is True and ["no scripts", "First"] in marks(g), (newest(), marks(g)[-2:]))
        g.goto(BASE + "/t/ns"); g.fill(note, "no scripts either"); g.tap("form.answer .first"); g.wait_for_url("**/?sent=ns**")
        time.sleep(9)
        check("without scripts: the answer box", api("GET", "items/ns").get("first") and api("GET", "items/ns")["answer"]["note"] == "no scripts either", api("GET", "items/ns"))
        g.goto(BASE + "/t/t2"); g.tap(".sline button"); g.locator(".sline button[aria-pressed=true]").wait_for()
        check("without scripts: Do this first", api("GET", "items/t2").get("first"))
        answer_all(); g.context.close()
        b.close()
finally:
    gone()
print("FAILED" if fails else "ALL PASS", fails)
sys.exit(bool(fails))
