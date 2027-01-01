"""The boxes on the Checks page: change a check in your own words, and New check. The laptop is played by this test. Needs an empty local board.
Usage: BASE=http://localhost:8799 python3.14 test/checks_say.py [screenshot folder]"""
import hashlib, hmac, json, os, subprocess, sys, time, urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
BASE, CONF, OUT = os.environ.get("BASE", "http://localhost:8799"), Path.home() / ".config/review-board", sys.argv[1] if len(sys.argv) > 1 else None
assert "localhost" in BASE, "local board only"
KEY = (CONF / "publish.key").read_text().strip()
COOKIE = hmac.new((CONF / "view.key").read_text().strip().encode(), b"tasks-board-session-v1", hashlib.sha256).hexdigest()
fails = 0
def check(name, ok, more=""):
    global fails
    fails += not ok
    print("ok  " if ok else "FAIL", name, "" if ok else str(more)[:600])


def api(method, path, body=None):
    q = urllib.request.Request(BASE + "/api/" + path, method=method, data=body and json.dumps(body).encode(), headers={"authorization": "Bearer " + KEY})
    return json.loads(urllib.request.urlopen(q, timeout=20).read() or b"null")


now = lambda: int(time.time() * 1000)
M = lambda minutes: now() + minutes * 60_000
def one(name, ran=-20, every=60, **k):
    at = M(ran) if ran else 0
    return {"name": name, "reads": "Mail", "often": "every hour", "lives": "", "ran": at, "next": at + every * 60_000 if at else 0, "late": at + (every + 30) * 60_000 if at else 0,
            "found": "Nothing new" if ran else "", "problem": "", "running": 0, "why": "", "chat": "", "task": "", **k}
def report(*checks, machine="aaaaaaaaaaaa", name="Laptop", usage=()): api("POST", "sessions", {"machine": {"id": machine, "name": name}, "sessions": [], "ended": [], "usage": list(usage), "checks": list(checks)})



if api("GET", "items"): sys.exit("This board has tasks in it. Use an empty one.")
VOICE = """window.SpeechRecognition = window.webkitSpeechRecognition = class { start() { window.ear = this; setTimeout(() => this.onstart?.()); } stop() { setTimeout(() => this.onend?.()); } abort() {} };
window.hear = (t) => { const r = [{transcript: t, confidence: 1}]; r.isFinal = true; ear.onresult({ results: [r] }); };"""
CAN = ["run", "pause", "change"]
MAIL = lambda **k: one("Club mail", reads="work mail", can=CAN, **k)
def say(*checks, add=True, talk=None, machine="aaaaaaaaaaaa", name="Laptop"):
    api("POST", "sessions", {"machine": {"id": machine, "name": name}, "sessions": [], "ended": [], "usage": [], "checks": list(checks), **({"add": {"talk": talk}} if add else {})})
def take():
    got = api("GET", "messages?after=999999&machine=aaaaaaaaaaaa&checks=1")
    return got.get("orders", []) if isinstance(got, dict) else []
with sync_playwright() as p:
    b = p.chromium.launch()
    def page(w=390, h=844, scheme="dark", js=True, touch=True):
        c = b.new_context(viewport={"width": w, "height": h}, color_scheme=scheme, has_touch=touch, is_mobile=touch, java_script_enabled=js, service_workers="block")
        c.add_init_script(VOICE); c.add_cookies([{"name": "board", "value": COOKIE, "url": BASE}]); g = c.new_page(); g.errs = []; g.on("pageerror", lambda e: g.errs.append(str(e))); return g
    shot = lambda g, n: OUT and g.screenshot(path=f"{OUT}/{n}.png", full_page=True)
    try:
        say(MAIL(), one("Job log", can=["run"])); take()
        for js in (True, False):
            how = "with scripts" if js else "without scripts"; say(MAIL(), one("Job log", can=["run"]))
            g = page(js=js); g.goto(BASE + "/checks"); row = g.locator("details.check", has_text="Club mail"); new = g.locator(".ck-add")
            check(f"{how}: one box at the bottom, the other one is folded away", g.locator(".ck-say:visible").count() == 1 and new.locator("h2").inner_text() == "New check")
            row.locator("summary strong").tap(); g.wait_for_timeout(300); check(f"{how}: an open row has its box, a check of another kind has none", row.locator("textarea").is_visible() and not g.locator("details.check", has_text="Job log").locator("textarea").count())
            send = row.locator(".send"); check(f"{how}: Send shows only with words", not send.is_visible()); row.locator("textarea").fill("Only tell me about Mia"); check(f"{how}: Send is big enough", send.bounding_box()["height"] >= 44, send.bounding_box())
            if js: send.tap(); g.locator(".ck-you").wait_for()
            else:
                with g.expect_navigation(): send.tap()
            t = row.locator(".told").inner_text(); check(f"{how}: the words show at once, with what is going on", "Only tell me about Mia" in t and "Working it out" in t and row.get_attribute("open") is not None and row.locator("textarea").input_value() == "", t)
            got = take(); check(f"{how}: the laptop gets the words once", got == [{"name": "Club mail", "act": "change", "words": "Only tell me about Mia"}] and not take(), got)
            say({**MAIL(), "can": [*CAN, "undo"], "talk": {"you": "Only tell me about Mia", "said": "Done. Only Mia's mails.", "at": now()}}, one("Job log", can=["run"]))
            if js: row.get_by_role("button", name="Undo").wait_for(timeout=8000)
            else: g.goto(BASE + "/checks")
            check(f"{how}: the answer comes by itself, the row is open, with Undo", "Done. Only Mia's mails." in row.inner_text() and row.locator("textarea").is_visible(), row.inner_text()); shot(g, f"changed-{js}")
            undo = row.get_by_role("button", name="Undo")
            if js: undo.tap(); undo.wait_for(state="detached")
            else:
                with g.expect_navigation(): undo.tap()
            check(f"{how}: Undo goes to the laptop, and the talk is gone", take() == [{"name": "Club mail", "act": "undo"}] and not g.locator(".ck-you").count())
            say(MAIL(), one("Job log", can=["run"])); g.goto(BASE + "/checks"); new.locator("textarea").fill("Every morning, rose news")
            if js: new.locator(".send").tap(); new.locator(".ck-you").wait_for()
            else:
                with g.expect_navigation(): new.locator(".send").tap()
            check(f"{how}: a new one: the words stand at its box", "Every morning, rose news" in new.inner_text() and "Working it out" in new.inner_text(), new.inner_text())
            got = take(); check(f"{how}: and go to the laptop without a name", got == [{"name": "", "act": "new", "words": "Every morning, rose news"}], got)
            say(MAIL(), talk={"you": "Buy soil", "said": "A check only reads.", "at": now()}); g.goto(BASE + "/checks"); check(f"{how}: a no is said there, without Undo", "A check only reads." in new.inner_text() and not new.get_by_role("button", name="Undo").count())
            check(f"{how}: no errors", not g.errs, g.errs); g.context.close()

        # A redraw takes nothing away from who writes or speaks
        say(MAIL()); g = page(1280, 800, touch=False); g.goto(BASE + "/checks"); new = g.locator(".ck-add"); box = new.locator("textarea"); box.click(); g.keyboard.type("Every mor"); g.keyboard.press("ArrowLeft")
        say(MAIL(found="9 new mails")); g.locator("#checks", has_text="9 new mails").wait_for(timeout=8000); g.keyboard.type("X")
        check("news comes in while someone writes: words, focus and place stay", box.input_value() == "Every moXr", box.input_value())
        box.fill("one"); g.keyboard.press("Shift+Enter"); check("Shift and Enter is a new line", box.input_value() == "one\n" and not take()); box.fill("Look for rain"); g.keyboard.press("Enter"); new.locator(".ck-you").wait_for(); check("Enter sends", take() == [{"name": "", "act": "new", "words": "Look for rain"}])
        say(MAIL()); g.goto(BASE + "/checks"); g.locator("details.check summary strong").click(); mic = g.locator("details.check .mic"); mic.click(); g.wait_for_timeout(100); g.evaluate("hear('only from Mia')")
        say(MAIL(found="8 new mails")); g.locator("#checks", has_text="8 new mails").wait_for(timeout=8000); check("nor from who speaks", g.locator("details.check .own.live").count() == 1); g.evaluate("hear('only from Mia please')"); mic.click(); g.wait_for_timeout(200)
        check("the spoken words stand in the box, and wait for Send", g.locator("details.check textarea").input_value() == "only from Mia please" and not take())
        g.reload(); g.locator("details.check summary strong").click(); check("unsent spoken words come back in their own box only", g.locator("details.check textarea").input_value() == "only from Mia please" and g.locator(".ck-add textarea").input_value() == "")
        g.locator("details.check .send").click(); g.locator(".ck-you").wait_for(); take(); say(MAIL()); g.goto(BASE + "/checks"); check("sent, they do not", g.locator("details.check textarea").input_value() == ""); g.context.close()

        # Side by side, refused, nothing to offer
        g = page(); g.goto(BASE + "/checks"); post = lambda **f: g.request.post(BASE + "/checks/act", form={"machine": "aaaaaaaaaaaa", "name": "Club mail", **f}, headers={"origin": BASE}, max_redirects=0).status
        check("words and a press wait side by side", post(act="change", text="a") < 400 and post(act="run") < 400 and [o["act"] for o in take()] == ["change", "run"])
        say(MAIL()); check("newer words take the place of older ones", post(act="change", text="a") < 400 and post(act="change", text="b") < 400 and [o["words"] for o in take()] == ["b"])
        say(MAIL()); check("too long is cut", post(act="change", text="x" * 900) < 400 and len(take()[0]["words"]) == 500)
        say(MAIL(), one("Job log", can=["run"])); check("refused: no words, a check of another kind, a name on a new one, another laptop", [post(act="change", text=" "), post(act="change", text="x", name="Job log"), post(act="new", text="x"), post(act="new", text="x", name="", machine="cccccccccccc"), post(act="undo")] == [409] * 5 and not take())
        say(MAIL(), add=False); g.goto(BASE + "/checks"); check("an older assistant: no box for a new one", not g.locator(".ck-add").count())
        say(); g.goto(BASE + "/checks"); check("no checks at all: the box is there", g.locator(".ck-add textarea").is_visible())
        say({**MAIL(), "talk": {"you": "<b>x</b>", "said": "<i>y</i>", "at": now()}}); g.goto(BASE + "/checks"); check("html stays text", "<b>x</b>" in g.locator("#checks").inner_text() and not g.locator("#checks :is(b:not(.mic b), i)").count())
        say({**MAIL(), "talk": {"you": "old", "said": "done", "at": M(-20)}}); g.goto(BASE + "/checks"); check("an older talk does not open its row", not g.locator("details.check[open]").count()); g.context.close()

        long = {"you": "Only tell me about mails from Mia and from the garden club, and leave everything else out please", "said": "Done. It reads every hour and only speaks up for mail from Mia or the garden club.", "at": now()}
        say({**MAIL(found="Nothing new from Mia"), "can": [*CAN, "undo"], "talk": long}, one("Claude usage", found="Both accounts read", ran=-1))
        for w, h in ((320, 568), (390, 844), (1280, 800)):
            for scheme in ("dark", "light"):
                g = page(w, h, scheme, touch=w < 700); g.goto(BASE + "/checks"); g.wait_for_timeout(300); shot(g, f"say-{w}-{scheme}")
                check(f"{w} {scheme}: nothing sideways, every button 44 high, letters of 16", g.evaluate("document.documentElement.scrollWidth <= innerWidth && [...document.querySelectorAll('#checks button')].filter((e) => e.checkVisibility()).every((e) => e.getBoundingClientRect().height >= 44) && [...document.querySelectorAll('#checks textarea')].every((e) => parseFloat(getComputedStyle(e).fontSize) >= 16)") and not g.errs, g.errs); g.context.close()
    finally:
        say(add=False); b.close()
print("FAILED" if fails else "ALL PASS", fails)
sys.exit(bool(fails))
