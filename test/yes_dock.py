"""The yes box in Chat opens its task in the sheet: see it, type yes there, go on to the next one that waits. Needs an empty local board.
Usage: BASE=http://localhost:8799 uv run --with playwright==1.58.0 python test/yes_dock.py [screenshot folder]"""
import base64, hashlib, hmac, json, os, sys, time, urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE, CONF, OUT = os.environ.get("BASE", "http://localhost:8799"), Path.home() / ".config/review-board", sys.argv[1] if len(sys.argv) > 1 else os.environ.get("OUT")
assert "localhost" in BASE, "local board only"
PUB = (CONF / "publish.key").read_text().strip()
COOKIE = hmac.new((CONF / "view.key").read_text().strip().encode(), b"tasks-board-session-v1", hashlib.sha256).hexdigest()
LONG = "Search by ingredient is ready and tested on the phone. Mia tried it with two ingredients and it found every recipe."
fails, made = 0, []


def api(method, path, d=None):
    q = urllib.request.Request(BASE + "/api/" + path, method=method, data=d and json.dumps(d).encode(), headers={"authorization": "Bearer " + PUB})
    try:
        out = json.loads(urllib.request.urlopen(q, timeout=20).read() or b"null")
    except urllib.error.HTTPError as e:
        return {"code": e.code}
    return out.get("item", out) if isinstance(out, dict) else out


def check(name, ok, more=""):
    global fails
    fails += not ok
    print("ok  " if ok else "FAIL", name, "" if ok else str(more)[:600])


def task(i, state="building", **k):
    made.append(i); api("DELETE", "items/" + i)
    r = api("PUT", "items/" + i, {"state": state, "project": "Recipe site", "title": "Task " + i, "summary": "Summary of " + i, "silent": True, **k})
    time.sleep(.02)  # the oldest waits first
    return r


typed = lambda i: bool(api("GET", "items/" + i).get("typed"))
said = lambda: [m["text"] for m in api("GET", "messages?after=0")]
MAIL = {"kind": "mail", "from": "Sam <sam@example.org>", "to": ["mia@example.org"], "subject": "Week plan", "text": "Here is the week plan."}
SLACK = {"kind": "slack", "from": "Sam", "where": "kitchen", "text": "The new cards are live."}
PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==")

if api("GET", "items"): sys.exit("This board has tasks in it. Use an empty one.")
try:
    with sync_playwright() as p:
        b = p.chromium.launch()
        def page(w=390, h=844, scheme="dark", js=True):
            c = b.new_context(viewport={"width": w, "height": h}, has_touch=w < 700, is_mobile=w < 700, device_scale_factor=2, color_scheme=scheme, java_script_enabled=js, service_workers="block")
            c.add_cookies([{"name": "board", "value": COOKIE, "url": BASE}]); g = c.new_page(); g.errs = []; g.on("pageerror", lambda e: g.errs.append(str(e))); g.set_default_timeout(8000); return g
        shot = lambda g, n: OUT and (g.wait_for_timeout(350), g.screenshot(path=f"{OUT}/{n}.png"))
        def chat(g): g.goto("about:blank"); g.goto(BASE + "/chat"); g.wait_for_timeout(500)
        def opened(g): g.locator(".peek.in").wait_for(); g.wait_for_timeout(700)
        closed = lambda g: (g.wait_for_timeout(450), not g.locator(".peek").count())[1]
        title = lambda g: g.locator(".peek #pk-title").inner_text()
        see = lambda g: g.locator("#yes .see")
        turned = lambda g, t: g.locator(".peek #pk-title", has_text=t).wait_for(state="attached")
        inside = "document.querySelector('.peek').contains(document.activeElement)"

        post = page(); post.goto(BASE + "/chat")
        for k in range(14): post.request.post(BASE + "/chat", form={"text": f"Note {k} about the recipe site"}, headers={"Origin": BASE}, max_redirects=0)
        post.context.close()
        task("a", title="Search by ingredient", summary=LONG, yes="Put the search live", facts={"tests": "3 of 3 pass", "risk": "Low"})
        task("b", title="Old pictures", summary="312 copies, all in the archive.", yes="Delete the old pictures")

        for w, h, scheme in ((390, 844, "dark"), (320, 568, "light"), (390, 844, "light"), (320, 568, "dark")):
            g = page(w, h, scheme); chat(g); name = f"{w} {scheme}"; bar = g.locator("#yes")
            line = bar.locator(".ysee span")
            check(f"{name}: the box has the words, one line of the summary and See task", "Put the search live" in bar.inner_text() and line.inner_text() == LONG and line.evaluate("e => e.offsetHeight < 2 * parseFloat(getComputedStyle(e).lineHeight) && e.scrollWidth > e.clientWidth && getComputedStyle(e).textOverflow === 'ellipsis'") and see(g).inner_text() == "See task", bar.inner_text())
            r = see(g).bounding_box(); check(f"{name}: See task is 44 high and named for its task", r["height"] >= 44 and r["width"] >= 44 and see(g).get_attribute("aria-label") == "See task: Search by ingredient" and see(g).get_attribute("href") == "/t/a", (r, see(g).get_attribute("aria-label")))
            t = line.bounding_box(); check(f"{name}: See task stands level with the line beside it", abs(t["y"] + t["height"] / 2 - r["y"] - r["height"] / 2) <= 1, (t, r))
            check(f"{name}: nothing goes sideways", g.evaluate("document.documentElement.scrollWidth <= innerWidth"))
            if scheme == "dark" or w == 320: shot(g, f"{w}-{scheme}-chat")
            g.fill(".talk textarea", "half a thought"); g.evaluate("scrollTo(0, 120)"); at = g.evaluate("scrollY")
            see(g).tap(); opened(g); s = g.locator(".peek")
            check(f"{name}: See task opens the sheet over Chat, from the bottom", g.url == BASE + "/chat" and title(g) == "Search by ingredient" and abs(s.bounding_box()["y"] + s.bounding_box()["height"] - h) <= 1, g.url)
            check(f"{name}: with the words, the box to type in and no other way", "Put the search live" in s.locator(".pk-foot").inner_text() and s.locator(".pk-foot .word").get_attribute("aria-label") == "Type yes to: Put the search live" and s.locator(".pk-foot button").all_inner_texts() == ["Send"], s.inner_text())
            check(f"{name}: a dialog with a name, focus inside, Chat out of reach", g.evaluate(inside + " && document.querySelector('main').inert && document.querySelector('.peek').getAttribute('aria-modal') === 'true' && document.querySelector('.peek').getAttribute('role') === 'dialog'"))
            check(f"{name}: and the way to the next one", s.locator(".pk-more").inner_text() == "1 more waiting for a typed yes")
            if scheme == "dark" or w == 320: shot(g, f"{w}-{scheme}-sheet")
            g.go_back(); check(f"{name}: the phone's Back closes it", closed(g) and g.url == BASE + "/chat", g.url)
            check(f"{name}: at the same place, the draft still there, focus back on See task", g.evaluate("scrollY") == at and g.input_value(".talk textarea") == "half a thought" and g.evaluate("document.activeElement.matches('#yes .see')"), (at, g.evaluate("scrollY")))
            check(f"{name}: no errors", not g.errs, g.errs); g.context.close()

        # A file and a quote stay
        g = page(); chat(g)
        g.locator(".talk .pick-file").set_input_files({"name": "plan.png", "mimeType": "image/png", "buffer": PNG}); g.locator(".talk .tray:not([hidden])").wait_for()
        g.locator(".msg.you").last.dblclick(); g.locator(".talk .quote:not([hidden])").wait_for()
        see(g).tap(); opened(g); g.locator(".peek .pk-head").wait_for(); g.go_back(); closed(g)
        check("the file and the quote are still on the box", g.locator(".talk .tray:not([hidden])").count() == 1 and g.locator(".talk .quote:not([hidden])").count() == 1)

        # Wrong words, a tap, and words that are spoken: nothing is released
        chat(g); see(g).tap(); opened(g); box = g.locator(".peek .word")
        g.locator(".peek .yes-go").tap(); box.fill("ok"); g.locator(".peek .yes-go").tap(); g.wait_for_timeout(600)
        check("a tap on Send with nothing or another word sends nothing", not typed("a") and g.locator(".peek").count() == 1)
        def yes(**f): return g.request.post(BASE + "/yes", form={"id": "a", "words": "Put the search live", "word": "yes", "from": "sheet", **f}, headers={"Origin": BASE}, max_redirects=0)
        now = api("GET", "items/a")["version"]
        codes = [yes(version=str(now), word="ok").status, yes(version=str(now - 1)).status, yes().status, yes(version=str(now), words="Put it live").status]
        check("the server takes only yes, for these words and this version", codes == [409] * 4 and not typed("a"), codes)

        # A new version while the sheet is open
        api("PUT", "items/a", {"summary": "Changed: it now also deletes the old search."}); box.fill("yes"); box.press("Enter"); g.locator(".peek .error").wait_for(); g.wait_for_timeout(300)
        check("changed under the sheet: the old yes releases nothing, the sheet shows the new text", not typed("a") and "changed" in g.locator(".peek .error").inner_text().lower() and "also deletes the old search" in g.locator(".peek").inner_text(), g.locator(".peek").inner_text())
        g.go_back(); closed(g); api("PUT", "items/b", {"summary": "312 copies, all kept in the archive."}); chat(g); see(g).tap(); opened(g)  # a change makes a task the newest: b again after a
        api("PUT", "items/a", {"yes": "Put search two live"}); g.locator(".peek .word").fill("yes"); g.locator(".peek .yes-go").tap(); g.locator(".peek .error").wait_for(); g.wait_for_timeout(300)
        check("new words under the sheet: the same", not typed("a") and "Put search two live" in g.locator(".peek .pk-foot").inner_text() and g.locator(".peek .word").input_value() == "", g.locator(".peek").inner_text())

        # The right word: on to the next one that waits, then closed
        n = len(said()); g.locator(".peek .word").fill("Yes."); g.locator(".peek .yes-go").tap(); turned(g, "Old pictures")
        check("typed yes releases that task and goes on to the next", typed("a") and not typed("b") and said()[n:] == ["Yes: Put search two live"], said()[n:])
        g.wait_for_timeout(700)
        check("with focus on its title and no more to count", g.evaluate("document.activeElement.id") == "pk-title" and not g.locator(".peek .pk-more").count())
        g.locator(".peek .word").fill("yes"); g.locator(".peek .word").press("Enter"); check("the last one closes the sheet", closed(g) and typed("b") and g.url == BASE + "/chat", g.url)
        g.wait_for_timeout(600); check("and Chat has nothing waiting", not g.locator("#yes .yes").count() and g.locator(".msg.you").last.inner_text().endswith("Yes: Delete the old pictures"), g.locator("#yes").inner_text())
        check("no errors", not g.errs, g.errs); g.context.close()

        # A mail and a message: no box in the bar, the same sheet with the mail's own box
        task("m", "review", title="Mail the week plan", summary="Mia waits for it.", why="Mia asked for it.", yes="Send the mail to Mia", send=MAIL, options=["Don't send"])
        task("s", "review", title="Post in the kitchen", summary="The cards are live.", yes="Post it now", send=SLACK)
        task("c", title="Bigger photos", summary="Ready.", yes="Put the photos live")
        g = page(); chat(g); bar = g.locator("#yes")
        check("a mail that waits: its words, one line why, See mail, and no yes box", "Send the mail to Mia" in bar.inner_text() and bar.locator(".ysee span").inner_text() == "Mia asked for it." and see(g).inner_text() == "See mail" and see(g).get_attribute("aria-label") == "See mail: Mail the week plan" and not bar.locator("input, button").count() and bar.locator(".yes-more").inner_text() == "2 more waiting for a typed yes", bar.inner_text())
        shot(g, "390-dark-chat-mail")
        bar.locator(".yes-more").tap(); opened(g)
        check("N more opens the next one in the sheet", g.url == BASE + "/chat" and title(g) == "Post in the kitchen" and g.locator(".peek .mbar textarea").count() == 1 and not g.locator(".peek .yes-go").count(), title(g))
        g.locator(".peek .pk-more").tap(); turned(g, "Bigger photos"); g.wait_for_timeout(700)
        g.locator(".peek .pk-more").tap(); turned(g, "Mail the week plan"); g.wait_for_timeout(700)
        check("and on round to the first, the mail on the screen", g.locator(".peek iframe.mframe").count() == 1 and g.evaluate(inside))
        shot(g, "390-dark-sheet-mail")
        g.locator(".peek .mbar textarea").fill("yes"); g.locator(".peek .mbar .send").tap(); turned(g, "Post in the kitchen")
        check("yes typed under the mail sends that one only and goes on", typed("m") and not typed("s") and not typed("c"))
        g.wait_for_timeout(700); api("PUT", "items/s", {"state": "review", "yes": "Post it now", "send": {**SLACK, "text": "The new cards are live, and the old ones are gone."}}); g.locator(".peek .mbar textarea").fill("yes"); g.locator(".peek .mbar .send").tap(); g.locator(".peek .error").first.wait_for(); g.wait_for_timeout(300)
        check("a message changed under the sheet is not posted", not typed("s") and "changed" in g.locator(".peek").inner_text().lower(), g.locator(".peek").inner_text())
        g.go_back(); closed(g); api("PUT", "items/c", {"summary": "Ready to go."}); chat(g)
        check("a message says See message", see(g).inner_text() == "See message" and not g.locator("#yes input").count(), g.locator("#yes").inner_text())
        check("no errors", not g.errs, g.errs); g.context.close()
        for i in ("m", "s"): api("DELETE", "items/" + i)

        # Without scripts
        g = page(js=False); g.goto(BASE + "/chat"); see(g).click(); g.wait_for_url("**/t/c")
        check("without scripts See task is a link to the page, with its box", g.locator("main>.yes .word").count() == 1); g.context.close()

        # The smallest phone with the keyboard up
        task("c", title="Bigger photos", summary=LONG, yes="Put the bigger photos live for everyone on Friday"); task("d", title="Second", yes="Delete the drafts")
        g = page(320, 568); chat(g); g.locator(".talk textarea").fill("on my way"); g.locator(".talk textarea").focus(); g.set_viewport_size({"width": 320, "height": 300}); g.wait_for_timeout(500)
        fit = g.evaluate("['.talk textarea', '.talk .send', '#yes .see', '#yes .word'].map((s) => { const r = document.querySelector(s).getBoundingClientRect(); return [s, r.top >= 0 && r.bottom <= innerHeight + .5 && r.width > 0]; })")
        check("keyboard up: the text box and Send stay on screen, See task and the yes box too", all(v for _, v in fit), fit)
        check("keyboard up: the summary line is left out first", not g.locator("#yes .ysee span").is_visible())
        shot(g, "320-dark-keyboard")
        g.set_viewport_size({"width": 320, "height": 568}); g.wait_for_timeout(500); check("and comes back with the room", g.locator("#yes .ysee span").is_visible()); g.context.close()

        # A laptop: a panel beside Chat
        for scheme in ("dark", "light"):
            g = page(1440, 900, scheme); chat(g); see(g).focus(); g.keyboard.press("Enter"); opened(g)
            s, m = g.locator(".peek").bounding_box(), g.locator("main").bounding_box()
            check(f"1440 {scheme}: a panel beside Chat, focus in it", s["x"] >= m["x"] + m["width"] and s["x"] + s["width"] <= 1440 and g.evaluate(inside) and not g.evaluate("document.querySelector('main').inert"), (s, m))
            if scheme == "dark": shot(g, "1440-dark-sheet")
            g.keyboard.press("Escape"); check(f"1440 {scheme}: Esc closes it, focus back on See task", closed(g) and g.url == BASE + "/chat" and g.evaluate("document.activeElement.matches('#yes .see')"), g.url)
            check(f"1440 {scheme}: no errors", not g.errs, g.errs)
            if scheme == "dark": shot(g, "1440-dark-chat")
            g.context.close()

        # A code review stays out of the box
        body = "```review\n" + json.dumps({"pr": {"url": "https://example.org/pr/1", "text": "shop#1"}, "verdict": "approve", "comments": []}) + "\n```"
        for i in ("c", "d"): api("DELETE", "items/" + i)
        r = task("r", "review", title="Review the cards", body=body)
        g = page(); chat(g); check("a code review is not in the box", not g.locator("#yes .yes").count(), (r, g.locator("#yes").inner_text())); g.context.close()
finally:
    for i in made: api("DELETE", "items/" + i)
print("FAILED" if fails else "ALL PASS", fails)
