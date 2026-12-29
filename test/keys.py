"""Every key on every page, what no key may do, focus across the board's own refresh, and what Esc closes first. Needs an empty local board.
Usage: BASE=http://localhost:8799 uv run --with playwright==1.58.0 python test/keys.py"""
import hashlib, hmac, json, os, re, struct, sys, time, urllib.request, zlib
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE, CONF = os.environ.get("BASE", "http://localhost:8799"), Path.home() / ".config/review-board"
assert "localhost" in BASE, "local board only"
KEY = (CONF / "publish.key").read_text().strip()
COOKIE = hmac.new((CONF / "view.key").read_text().strip().encode(), b"tasks-board-session-v1", hashlib.sha256).hexdigest()
fails = 0


def check(name, ok, more=""):
    global fails
    fails += not ok
    print("ok  " if ok else "FAIL", name, "" if ok else more, flush=True)


def api(method, path, d=None, raw=None):
    q = urllib.request.Request(BASE + "/api/" + path, method=method, data=raw or (d and json.dumps(d).encode()), headers={"authorization": "Bearer " + KEY})
    out = json.loads(urllib.request.urlopen(q, timeout=20).read() or b"null"); return out.get("item", out) if isinstance(out, dict) else out


def png(w=60, h=130):
    part = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
    return b"\x89PNG\r\n\x1a\n" + part(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + part(b"IDAT", zlib.compress((b"\0" + bytes((160, 200, 150)) * w) * h)) + part(b"IEND", b"")


made = []
def item(i, state, **k):
    made.append(i); api("PUT", "items/" + i, {"state": state, "project": "Recipe site", "title": "Task " + i, "summary": "s", "silent": True, **k}); time.sleep(.01)
def gone(*ids):
    for i in ids: api("DELETE", "items/" + i)
def question(i, options=("Blue", "Red", "Green"), **k): gone(i); item(i, "review", options=list(options), pick=1 if len(options) > 1 else 0, why="w", **k)
def report(usage=(), busy=()):
    api("POST", "sessions", {"machine": {"id": "testmachine1", "name": "Laptop"}, "ended": [], "usage": list(usage),
                             "sessions": [{"name": n, "project": "p", "busy": True, "started": 1, "chat": "session_01A" + n} for n in busy]})
def usage(left): now = int(time.time() * 1000); return [{"account": "personal", "at": now, "limits": [{"kind": "week", "of": "", "left": left, "resets": now + 86400_000}]}]
sent = lambda: len(api("GET", "messages?after=0"))

if api("GET", "items"): sys.exit("This board has tasks in it. Use an empty one.")
try:
    with sync_playwright() as p:
        b = p.chromium.launch()

        def screen(w=390, h=844):
            c = b.new_context(viewport={"width": w, "height": h}, has_touch=w < 700, is_mobile=w < 700, service_workers="block")
            c.add_cookies([{"name": "board", "value": COOKIE, "url": BASE}]); c.set_default_timeout(8000)
            g = c.new_page(); g.errs = []; g.on("pageerror", lambda e: g.errs.append(str(e))); return g

        g = screen()
        def until(js):  # wait_for_function needs eval, which the page's content security policy forbids
            for _ in range(80):
                if g.evaluate(js): return True
                g.wait_for_timeout(100)
            return False
        def go(path): g.goto("about:blank"); g.goto(BASE + path); g.wait_for_timeout(120)
        def press(*keys, wait=120):
            for k in keys: g.keyboard.press(k)
            g.wait_for_timeout(wait)
        here = lambda: g.url.removeprefix(BASE)
        focus = lambda: g.evaluate("(e => !e || e === document.body ? '' : e.getAttribute('href') ?? e.tagName + '.' + e.className)(document.activeElement)")
        listed = lambda: g.locator(".keys dt").evaluate_all("l => l.map(d => [...d.children].map(k => k.textContent).join(' ') + ': ' + d.nextElementSibling.textContent)")
        view = lambda: g.evaluate("[...document.querySelectorAll('.dots a')].findIndex(d => d.hasAttribute('aria-current'))")

        answers = lambda *k, wait=600: (g.wait_for_timeout(750), press(*k, wait=wait))  # a digit counts from a moment after the page opened

        # What was answered, as the task's page shows it (the API keeps it back while it can be undone): [choice or note, note], or None.
        def answered(i):
            m = re.search(r'<div class="said">.*?<strong[^>]*>(.*?)</strong>(?:<div>(.*?)</div>)?', g.request.get(f"{BASE}/t/{i}").text(), re.S)
            return m and [m[1], m[2]]
        answer = lambda i: (answered(i) or [None])[0]

        item("w1", "building", session="S1"); item("w2", "building", session="S2"); item("d1", "done")
        report(usage(60), ["S1", "S2"])
        api("POST", "messages", {"text": "Hello there"})

        # ---- home ----
        go("/")
        check("home: nothing has focus after it loads", focus() == "", focus())
        press("?")
        keys = listed()
        check("home: the list names the keys of this page only", keys == ["← →: Change view", "↑ ↓ k j: Move", "Enter: Open", "/: Write a message", "v: Speak, and stop", "u: Add a picture or file", "e: Tasks", "c: Chat", "?: This list"], keys)
        press("h", "e", "c")
        check("home: with the list open the other keys wait", here() == "/" and g.locator(".keys[open]").count() == 1, here())
        press("?"); check("? closes the list", not g.locator(".keys").count())
        press("ArrowDown"); first = focus()
        press("?", "Escape"); check("Esc closes it, and focus goes back where it was", not g.locator(".keys").count() and focus() == first and first.startswith("/t/"), (first, focus()))
        press("?"); g.touchscreen.tap(10, 10); g.wait_for_timeout(200)
        check("a tap beside it closes it, and nothing else happens", not g.locator(".keys").count() and here() == "/", here())
        press("?"); g.locator(".keys button").tap(); g.wait_for_timeout(100); check("so does Close", not g.locator(".keys").count())
        go("/"); press("j"); a = focus(); press("j"); second = focus(); press("k"); check("j and k move through the rows", a and second and a != second and focus() == a, (a, second, focus()))
        press("ArrowDown"); check("the arrows do the same", focus() == second, focus())
        ring = g.evaluate("(s => [s.outlineStyle, s.outlineColor, getComputedStyle(document.querySelector('.work')).backgroundColor])(getComputedStyle(document.activeElement))")
        check("the ring shows on the green box", ring[0] != "none" and ring[1] != ring[2], ring)
        press("k", "k", "k"); g.keyboard.down("ArrowDown"); g.keyboard.down("ArrowDown"); g.keyboard.up("ArrowDown"); g.wait_for_timeout(100)
        check("a held arrow keeps moving", focus() not in ("", a), focus())
        go("/"); press("ArrowRight", wait=700); one = view(); press("ArrowRight", wait=700); two = view(); press("ArrowRight", wait=500); end = view(); press("ArrowLeft", wait=700)
        check("left and right change the view, and stop at the end", (one, two, end, view()) == (1, 2, 2, 1), (one, two, end, view()))
        press("ArrowDown"); inview = g.evaluate("document.activeElement.closest('.views>section')?.id")
        check("the rows are those of the view on show", inview == "projects", (inview, focus()))
        go("/"); press("ArrowDown"); to = focus(); press("Enter", wait=500); check("Enter opens the row", here() == to, (here(), to))
        for key, path in (("h", "/"), ("e", "/all"), ("c", "/chat")):
            go("/"); press(key, wait=400); check(f"home: {key}", here() == path, here())
        go("/"); press("/"); check("home: / goes to the message box and types nothing", focus().startswith("TEXTAREA") and g.input_value(".talk textarea") == "", focus())
        press("h", "e", "c", "1", "?", "/", "j")
        check("in the box the letters are just letters", here() == "/" and g.input_value(".talk textarea") == "hec1?/j" and not g.locator(".keys").count(), here())
        g.fill(".talk textarea", ""); g.evaluate("document.activeElement.blur()")

        press("/", "a", "Escape"); check("Esc leaves the box, keeps the words and stays on the page", focus() == "" and here() == "/" and g.input_value(".talk textarea") == "a", (focus(), here()))
        g.fill(".talk textarea", ""); g.evaluate("document.activeElement.blur()")
        g.evaluate("(() => { const n = document.createElement('input'); n.type = 'radio'; n.id = 'x'; document.querySelector('main').prepend(n); n.focus(); })()"); was = view(); press("ArrowRight", wait=700)
        check("on a round choice the arrows are its own", focus() == "INPUT." and view() == was, (focus(), was, view()))
        press("e", wait=400); check("and the letters still work", here() == "/all", here()); go("/")

        # ---- guards ----
        press("Control+h", "Meta+e", "Alt+c", "Control+1", "Shift+H", "Shift+E", wait=300)
        check("with Ctrl, Cmd, Alt or Shift nothing happens", here() == "/", here())
        for more in ("repeat: true", "isComposing: true"):
            g.evaluate("for (const key of ['e', 'c', '?', '/']) document.body.dispatchEvent(new KeyboardEvent('keydown', { key, bubbles: true, cancelable: true, " + more + " }))"); g.wait_for_timeout(300)
            check(f"{more.split(':')[0]}: nothing happens", here() == "/" and focus() == "" and not g.locator(".keys").count(), (here(), focus()))
        g.evaluate("window.mine = (e) => e.preventDefault(); document.addEventListener('keydown', window.mine)"); press("e", "?", wait=300)
        check("a key that something else used is left alone", here() == "/" and not g.locator(".keys").count(), here())
        g.evaluate("document.removeEventListener('keydown', window.mine)")
        for tag in ("select", "div", "input"):
            g.evaluate("t => { const n = document.createElement(t); n.id = 'x'; if (t === 'div') { n.contentEditable = 'true'; n.textContent = 'a'; } if (t === 'select') n.append(new Option('one')); document.querySelector('main').prepend(n); n.focus(); }", tag)
            press("e", "c", "?", wait=250); check(f"focus in a {tag if tag != 'div' else 'contenteditable box'}: nothing happens", here() == "/" and not g.locator(".keys").count(), here())
            g.evaluate("document.querySelector('#x').remove()")

        # ---- the board's own refresh ----
        press("ArrowDown", "ArrowDown"); was = focus()
        item("w3", "building", session="S3"); report(usage(60), ["S1", "S2", "S3"])
        g.evaluate("document.dispatchEvent(new Event('visibilitychange'))"); g.wait_for_url("**/?arrived=1"); g.wait_for_timeout(300)
        check("after the board reloads home, the same row has focus", focus() == was and g.evaluate("document.activeElement.matches(':focus-visible')") and g.locator(".work a[href='/t/w3']").count() == 1, (was, focus()))
        go("/"); v = view(); press("ArrowRight" if v < 2 else "ArrowLeft", wait=700); v = view(); press("ArrowDown"); was = focus()
        g.evaluate("document.dispatchEvent(new Event('visibilitychange'))"); g.wait_for_timeout(900)
        check("also in another view", v > 0 and was and focus() == was and view() == v, (was, focus(), v, view()))
        g.evaluate("sessionStorage.clear()"); gone("w3")

        # ---- Chat ----
        go("/chat")
        check("chat: nothing has focus after it loads", focus() == "", focus())
        press("?"); keys = listed(); check("chat: its keys", keys == ["/: Write a message", "v: Speak, and stop", "u: Add a picture or file", "h: Home", "e: Tasks", "Esc: Close, or go back", "?: This list"], keys); press("Escape")
        press("/"); check("chat: / goes to the box", focus().startswith("TEXTAREA"), focus()); g.evaluate("document.activeElement.blur()")
        g.focus(".left-line"); report(usage(40), ["S1", "S2"]); g.evaluate("document.dispatchEvent(new Event('visibilitychange'))"); until("document.querySelector('.left-line').textContent.includes('40%')")
        check("chat: the numbers are redrawn and keep focus", focus() == "/usage", focus())
        item("y0", "building", title="Search", yes="Put search live"); go("/chat"); g.focus("#yes .word")
        api("PUT", "items/y0", {"yes": "Put search two live"}); g.evaluate("document.dispatchEvent(new Event('visibilitychange'))"); until("document.querySelector('#yes').textContent.includes('two')")
        check("chat: the redrawn yes box keeps focus, and stays empty", focus() == "INPUT.word" and g.input_value("#yes .word") == "", focus())
        press("h", "1", "Enter", wait=300); check("chat: keys in the yes box only type", g.input_value("#yes .word") == "h1" and here() == "/chat", here())
        n = sent(); g.fill("#yes .word", "yes"); g.evaluate("document.activeElement.blur()")
        press("1", "2", "Enter", "ArrowDown", "Enter", wait=300); check("chat: with the box filled, no key from outside sends it", sent() == n and not api("GET", "items/y0").get("typed"))
        for key, path in (("h", "/"), ("e", "/all")):
            go("/chat"); press(key, wait=400); check(f"chat: {key}", here() == path, here())
        go("/chat"); press("c", wait=200); check("chat: c stays", here() == "/chat", here())
        go("/"); go("/chat"); press("Escape", wait=500); check("chat: Esc goes back", here() == "/", here())

        # ---- the typed yes on home ----
        go("/")
        check("home with a waiting yes: nothing is focused by itself", focus() == "", focus())
        n = sent(); press("1", "2", "3", "4", "5", "6", "Enter", wait=300)
        check("digits and Enter neither fill nor send it", sent() == n and g.input_value("main>.yes .word") == "" and here() == "/", here())
        g.fill("main>.yes .word", "yes"); g.evaluate("document.activeElement.blur()")
        press("1", "Enter", wait=300); check("not even when it is filled", sent() == n and here() == "/")
        press("ArrowDown"); check("the first row is the task that waits", focus() == "/t/y0", focus())
        for key in ("e", "c"):
            go("/"); g.fill("main>.yes .word", "yes"); g.evaluate("document.activeElement.blur()"); press(key, wait=500)
        check("h, e and c only move, the yes is not sent", sent() == n and not api("GET", "items/y0").get("typed"))
        gone("y0", "w1", "w2")

        # ---- a question ----
        question("q1", body="![A picture](a.png)\n\n![Another](b.png)"); api("PUT", "items/q1/files/a.png", raw=png()); api("PUT", "items/q1/files/b.png", raw=png()); question("q2")
        go("/t/q1")
        check("question: nothing has focus, so Enter sends nothing", focus() == "", focus())
        press("?"); keys = listed()
        check("question: its keys", keys == ["1 to 3: Answer", "← →: Previous or next question", "/: Write your own answer", "v: Speak, and stop", "u: Add a picture or file", "h: Home", "e: Tasks", "c: Chat", "Esc: Close, or go back", "?: This list"], keys); press("Escape")
        check("Esc with the list open only closed the list", here() == "/t/q1", here())
        press("ArrowRight", wait=500); nxt = here(); press("ArrowRight", wait=300); last = here(); press("ArrowLeft", wait=500)
        check("right and left go through the questions, and stop at the end", (nxt, last, here()) == ("/t/q2", "/t/q2", "/t/q1"), (nxt, last, here()))
        answers("Enter", "4", "6", "7", "0", wait=400); check("Enter and a digit with no answer do nothing", answer("q1") is None and here() == "/t/q1", here())
        g.locator(".alt>summary").click(); g.focus("textarea[name=note]"); press("1", "2", "h", "ArrowLeft", "Escape", wait=300)
        check("in the note box a digit is a digit", answer("q1") is None and g.input_value("textarea[name=note]") == "12h" and here() == "/t/q1", here())
        check("Esc left the box, and did not go back", focus() == "", focus())
        g.fill("textarea[name=note]", ""); g.evaluate("document.activeElement.blur()")
        for tag in ("input[type=datetime-local]",):
            g.evaluate("document.querySelectorAll('details').forEach(d => d.open = true)"); g.focus(tag); press("1", "h", wait=300)
            check("in the time field a digit answers nothing", answer("q1") is None and here() == "/t/q1", here())

        # the picture viewer
        go("/t/q1"); g.locator(".shots a.view, .body a.view").first.evaluate("a => a.click()"); g.wait_for_selector("dialog[open] .slide")
        press("1", "h", "e", "c", "?", "/", "ArrowDown", wait=300)
        check("over an open picture only its own keys work", answer("q1") is None and here() == "/t/q1" and g.locator("dialog[open]").count() == 1, here())
        press("ArrowRight", wait=600); check("its arrows move the pictures, not the questions", here() == "/t/q1" and "2 of 2" in g.locator("dialog[open] .bar").inner_text(), here())
        press("Escape", wait=500); check("Esc closes the picture first", not g.locator("dialog[open]").count() and here() == "/t/q1", here())
        go("/all"); g.locator(".lane .card[href='/t/q1']").tap(); g.locator(".peek.in").wait_for(); g.wait_for_timeout(150); press("Escape", wait=600)
        check("over the list a row opens a sheet, and Esc closes only that", here() == "/all" and not g.locator(".peek").count(), here())
        g.locator(".lane .card[href='/t/q1']").tap(); g.locator(".peek.in").wait_for(); g.locator(".peek .pk-head a").tap(); g.wait_for_url("**/t/q1"); g.wait_for_timeout(150); press("Escape", wait=600)
        check("then Esc is Back", here() == "/all", here())

        # digits
        go("/t/q1"); answers("2"); check("a digit for an answer that is folded away only opens the answers", answer("q1") is None and g.locator(".alt[open]").count() == 1 and here() == "/t/q1", (answer("q1"), here()))
        press("2", wait=600)
        check("2 presses the second answer as it is drawn, the pick being first", answer("q1") == "Blue" and "sent=q1" in here(), (answer("q1"), here()))
        check("with the same Undo as a tap", g.locator(".toast form button").inner_text() == "Undo")
        question("q1"); go("/t/q1"); answers("1"); check("1 is the suggested one", answer("q1") == "Red", answer("q1"))
        for n, want in ((3, "C"), (4, "D"), (5, "E"), (6, "F")):
            question("q1", "BACDEF"); go("/t/q1"); answers(str(n), str(n))
            check(f"{n} presses answer {n}", answer("q1") == want, answer("q1"))
        question("q1"); go("/t/q1"); g.locator(".alt>summary").click(); g.fill("textarea[name=note]", "with care"); g.evaluate("document.activeElement.blur()"); answers("3")
        check("with a note in the box it goes along, as with a tap", answered("q1") == ["Green", "with care"], answered("q1"))
        g.evaluate("sessionStorage.clear()")

        # the same digit twice
        question("q1"); question("q2"); go("/t/q1"); g.wait_for_timeout(750)
        g.keyboard.press("1"); g.wait_for_url("**/?sent=q1**", wait_until="load"); g.keyboard.press("1"); g.wait_for_timeout(300)
        check("a digit pressed twice does not answer the next question", answer("q1") == "Red" and answer("q2") is None and "sent=q1" in here(), (answer("q1"), answer("q2"), here()))
        answers("1")
        check("a moment later the next one takes it", answer("q2") == "Red", answer("q2"))

        # the hold after a question opens by itself
        gone("q2"); question("q1")
        g.goto("about:blank"); g.goto(BASE + "/?arrived=1", wait_until="domcontentloaded")
        held = g.evaluate("getComputedStyle(document.querySelector('form.answer .opt')).pointerEvents")
        g.keyboard.press("1"); g.keyboard.press("2"); g.wait_for_timeout(100)
        check("a digit during the hold does nothing", held == "none" and answer("q1") is None and "arrived" in here(), (held, answer("q1"), here()))
        g.wait_for_timeout(900); press("1", wait=600); check("after it the digit works", answer("q1") == "Red", answer("q1"))

        # a question that also waits for a typed yes
        gone("q1"); question("qy", ("Not now",), yes="Send the mail")
        go("/t/qy"); g.fill("main>.yes .word", "yes"); g.evaluate("document.activeElement.blur()"); n = sent()
        press("2", "3", "4", "5", "6", "Enter", "j", "Enter", "ArrowDown", wait=400)
        check("its yes is not sent by digits or Enter", sent() == n and not api("GET", "items/qy").get("typed") and here() == "/t/qy", here())
        for key, path in (("h", "/"), ("e", "/all"), ("c", "/chat")):
            go("/t/qy"); g.fill("main>.yes .word", "yes"); g.evaluate("document.activeElement.blur()"); press(key, wait=500)
            check(f"nor by {key}, which only moves", sent() == n and not api("GET", "items/qy").get("typed") and (here() == path or key == "h"), here())
        go("/t/qy"); answers("1"); check("1 is Not now, never the yes", answer("qy") == "Not now" and not api("GET", "items/qy").get("typed"), answer("qy"))
        gone("qy"); g.evaluate("sessionStorage.clear()")

        # ---- a finished task and the usage page ----
        go("/t/d1"); press("?"); keys = listed(); check("a task: its keys", keys == ["/: Write a message", "v: Speak, and stop", "u: Add a picture or file", "h: Home", "e: Tasks", "c: Chat", "Esc: Close, or go back", "?: This list"], keys); press("Escape")
        press("/"); check("a task: / goes to its box", focus().startswith("TEXTAREA"), focus())
        go("/"); go("/usage"); press("?"); keys = listed(); check("usage: its keys", keys == ["/: Go to Chat", "h: Home", "e: Tasks", "c: Chat", "Esc: Close, or go back", "?: This list"], keys); press("Escape")
        for key, path in (("/", "/chat"), ("h", "/"), ("e", "/all"), ("c", "/chat"), ("Escape", "/")):
            go("/"); go("/usage"); press(key, wait=500); check(f"usage: {key}", here() == path, here())

        # ---- Everything: rows, the sessions fold, the order of Esc ----
        for k in range(8): item(f"r{k}", "building", title=f"Working task number {k}", session=f"S{k}")
        item("n1", "queued"); item("n2", "queued", project="Garden")
        report(usage(60), [f"S{k}" for k in range(8)])
        for w, h in ((390, 844), (320, 568), (1280, 800)):
            g.context.close(); g = screen(w, h); go("/all"); g.wait_for_timeout(300)
            cards = g.evaluate("[...document.querySelectorAll('.lane .card, .lane summary')].filter(c => c.checkVisibility() && (r => r.left >= 0 && r.right <= innerWidth)(c.getBoundingClientRect())).map(c => c.getAttribute('href') ?? 'SUMMARY.')")
            seen = []
            for k in range(len(cards)):
                press("ArrowDown", wait=30); seen.append(focus())
                over = g.evaluate("(a => { const r = a.getBoundingClientRect(); return [r.top + 6, r.bottom - 6].map(y => [y, document.elementFromPoint(r.left + r.width / 2, y)]).filter(([, e]) => !a.contains(e)).map(([y, e]) => `${Math.round(y)} ${e?.closest('.gh, .tabbar, nav')?.className} ${Math.round(r.top)}-${Math.round(r.bottom)} scroll ${Math.round(scrollY)}`); })(document.activeElement)")
                if over: seen.append(f"covered {over}")
            check(f"{w}: down goes through the cards on show, none covered", cards and seen == cards and g.evaluate("getComputedStyle(document.activeElement).outlineStyle") != "none", (cards, seen))
            check(f"{w}: the ring is inside the card", g.evaluate("parseFloat(getComputedStyle(document.activeElement).outlineOffset)") < 0)
        g.context.close(); g = screen()
        go("/all#lane2"); g.wait_for_timeout(300); press("ArrowDown"); check("another list on show: its cards", focus() in ("/t/n1", "/t/n2"), focus())
        go("/all"); press("?"); keys = listed()
        check("Everything: its keys", keys == ["↑ ↓ k j: Move", "Enter: Open", "/: Go to Chat", "h: Home", "c: Chat", "Esc: Close, or go back", "?: This list"], keys); press("Escape", wait=400)
        check("that Esc only closed the list", here() == "/all", here())
        g.focus(".machines li>a"); one = focus(); press("ArrowDown"); check("the sessions are the end of the list, and the arrows go through them", one == "/chat" and focus().startswith("https://claude.ai/code/"), (one, focus()))
        press("?"); press("Escape"); check("Esc closes the list of keys first", not g.locator(".keys").count() and here() == "/all")
        press("Escape", wait=500); check("then goes back", here() == "/", here())
        go("/all"); g.focus(".picker [role=combobox]"); press("Enter"); press("h", "e", "c", "1", "?")
        check("over the open project list the page keys wait", here() == "/all" and not g.locator(".keys").count() and g.locator("[aria-expanded=true]").count() == 1, here())
        press("Escape", wait=300); check("Esc closes it and keeps focus there", not g.locator("[aria-expanded=true]").count() and here() == "/all" and focus().startswith("BUTTON"), (here(), focus()))
        press("Escape", wait=500); check("the next Esc goes back", here() == "/", here())
        go("/all"); g.locator("nav .count").tap(); g.wait_for_selector("dialog.sheet[open]"); press("h", "c", "1")
        check("over the sheet of marks the keys wait", here() == "/all" and g.locator("dialog.sheet[open]").count() == 1, here())
        press("Escape", wait=300); check("Esc closes the sheet only", not g.locator("dialog[open]").count() and here() == "/all", here())
        for key, path in (("h", "/"), ("c", "/chat"), ("/", "/chat")):
            go("/all"); press(key, wait=500); check(f"Everything: {key}", here() == path, here())
        go("/all"); press("e", wait=200); check("Everything: e stays", here() == "/all", here())
        context = b.new_context(); o = context.new_page(); o.goto(BASE + "/"); o.keyboard.press("e"); o.wait_for_timeout(400)
        check("signed out: no key does anything", o.url == BASE + "/", o.url); context.close()
        check("no script errors", not g.errs, g.errs); b.close()
finally:
    report()
    for i in dict.fromkeys(made): api("DELETE", "items/" + i)
print("FAILED" if fails else "ALL PASS", fails)
sys.exit(bool(fails))
