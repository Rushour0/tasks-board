"""A question shows every answer, the suggested one first with its reason, and the box right under them, on the page and in the quick look. Needs an empty local board.
Usage: BASE=http://localhost:8799 uv run --with playwright==1.58.0 python test/answers.py   (OUT=<folder> keeps pictures)"""
import glob, hashlib, hmac, json, os, urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE, CONF, OUT = os.environ.get("BASE", "http://localhost:8799"), Path.home() / ".config/review-board", os.environ.get("OUT")
PUB = (CONF / "publish.key").read_text().strip()
COOKIE = hmac.new((CONF / "view.key").read_text().strip().encode(), b"tasks-board-session-v1", hashlib.sha256).hexdigest()
exe = [f for f in glob.glob(os.path.expanduser("~/Library/Caches/ms-playwright/chromium_headless_shell-1208/*/*")) if os.path.basename(f) in ("chrome-headless-shell", "headless_shell")][0]
fails = 0
LONG = "Keep both of them for now, and show me the difference on a real phone before anything is changed for good"


def api(method, path, d=None):
    r = urllib.request.Request(BASE + "/api/" + path, method=method, data=d and json.dumps(d).encode(), headers={"authorization": "Bearer " + PUB})
    return json.loads(urllib.request.urlopen(r, timeout=20).read() or b"null")


def check(name, ok, more=""):
    global fails
    fails += not ok
    print("ok  " if ok else "FAIL", name, "" if ok else str(more)[:500])


def ask(i, options=("Show it", "Not yet", "Ask again"), **k):
    api("DELETE", "items/" + i)
    api("PUT", "items/" + i, {"state": "review", "silent": True, "project": "Recipe site", "title": "Show cooking time?", "summary": "People pick faster.", "options": list(options),
        "pick": 0 if options else None, "why": "4 of 5 recipe sites do.", "facts": {"tests": "128 of 128 pass", "size": "Small", "risk": "Low", "undo": "One step back"}, **k})


def answered(g, i): g.wait_for_url("**/?sent=" + i + "**"); return g.request.get(BASE + "/t/" + i).text()


with sync_playwright() as p:
    b = p.chromium.launch(executable_path=exe)
    def page(w=390, h=844, scheme="dark", js=True):
        c = b.new_context(viewport={"width": w, "height": h}, has_touch=w < 700, is_mobile=w < 700, color_scheme=scheme, service_workers="block", java_script_enabled=js)
        c.add_cookies([{"name": "board", "value": COOKIE, "url": BASE}]); g = c.new_page(); g.errs = []; g.on("pageerror", lambda e: g.errs.append(str(e))); return g
    def go(g, path="/t/a"): g.goto("about:blank"); g.goto(BASE + path); g.wait_for_timeout(200)
    def inside(g, sel):
        r = g.locator(sel).first.bounding_box()
        return bool(r) and r["y"] >= 0 and r["y"] + r["height"] <= g.viewport_size["height"] + 1
    texts = lambda g, at: g.locator(at + " form.answer .opt[name=choice]:visible").evaluate_all("l => l.map((e) => e.firstChild.textContent)")
    # Every answer, then the box with its file and voice buttons, then Remind me later. Nothing to unfold before them.
    order = """(at) => { const root = document.querySelector(at), y = (s) => [...root.querySelectorAll(s)].filter((e) => e.checkVisibility()).map((e) => e.getBoundingClientRect()), o = y('form.answer .opt[name=choice]'), t = y('textarea[name=note]')[0], later = [...root.querySelectorAll('summary')].find((s) => s.textContent === 'Remind me later')?.getBoundingClientRect();
      return { gaps: o.slice(1).map((r, n) => Math.round(r.top - o[n].bottom)), box: t && o.length ? Math.round(t.top - o.at(-1).bottom) : 0, later: !!later && later.top >= t.bottom, folded: !!root.querySelector('form.answer details'), same: new Set(o.map((r) => Math.round(r.width))).size <= 1 }; }"""
    try:
        for w, h, scheme in ((320, 568, "light"), (390, 844, "dark"), (1280, 800, "dark"), (1440, 900, "light")):
            g = page(w, h, scheme); ask("a")
            for where, at in (("page", "main"), ("quick look", ".peek")):
                name = f"{w} {scheme}, {where}"; go(g, "/t/a" if at == "main" else "/all")
                if at != "main": g.locator(".card[href='/t/a']").click(); g.locator(".peek.in").wait_for(); g.wait_for_timeout(300)
                check(f"{name}: every answer is in view, the suggested one first", texts(g, at) == ["Show it", "Not yet", "Ask again"] and g.locator(at + " .opt.pick").count() == 1, texts(g, at))
                check(f"{name}: it is marked, with its reason", g.locator(at + " .opt.pick small").inner_text() == "Suggested: 4 of 5 recipe sites do.")
                m = g.evaluate(order, at); check(f"{name}: the box is right under them, Remind me later after it, nothing folded", m["gaps"] == [10, 10] and m["box"] == 10 and m["later"] and not m["folded"] and m["same"], m)
                check(f"{name}: with its file and voice buttons, no word of Other answers", g.locator(at + " .own .clip").is_visible() and g.locator(at + " .own .mic").count() == 1 and "Other answers" not in g.locator(at).inner_text())
                if w >= 390: check(f"{name}: without a picture all of it is on the first screen", inside(g, at + " textarea[name=note]"), g.locator(at + " textarea[name=note]").bounding_box())
                small = g.locator(at + " form.answer :is(.opt, textarea, .clip, .mic)").evaluate_all("l => l.filter((e) => e.checkVisibility()).map((e) => e.getBoundingClientRect().height).filter((h) => h < 44)"); check(f"{name}: all big enough to tap", not small, small)
                check(f"{name}: nothing goes sideways", g.evaluate("document.documentElement.scrollWidth <= innerWidth"))
                if OUT: g.screenshot(path=f"{OUT}/answers-{w}-{scheme}-{where.replace(' ', '-')}.png")
            check(f"{w} {scheme}: no errors", not g.errs, g.errs); g.context.close()

        g = page(); ask("a"); go(g); g.locator(".opt", has_text="Not yet").tap(); check("one tap on any answer sends it, with Undo", "Not yet</strong>" in answered(g, "a") and g.locator(".toast button", has_text="Undo").count() == 1)
        ask("a"); go(g); g.fill("textarea[name=note]", "with care"); go(g, "/"); go(g); check("a draft comes back", g.input_value("textarea[name=note]") == "with care")
        g.locator(".opt.pick").tap(); check("and goes along with the answer", "<div>with care</div>" in answered(g, "a"))
        ask("a"); go(g); g.fill("textarea[name=note]", "my own words"); g.locator("form.answer .send").tap(); check("own words are an answer", "my own words</strong>" in answered(g, "a"))
        ask("a"); go(g); g.locator("summary", has_text="Remind me later").tap(); g.locator(".later .opt", has_text="In 1 hour").tap(); g.wait_for_url("**/?later=a"); check("Remind me later works", api("GET", "items/a")["back"])

        # no suggestion, none, six, very long
        ask("a", pick=None); go(g); check("no suggestion: all three, none green", len(texts(g, "main")) == 3 and not g.locator(".opt.pick").count())
        ask("a", ()); go(g); check("no answers: the box", inside(g, "textarea[name=note]") and not texts(g, "main"))
        ask("a", ("One", "Two", "Three", "Four", "Five", "Six")); go(g); check("six answers are all there", len(texts(g, "main")) == 6)
        for w, h in ((320, 568), (390, 844)):
            f = page(w, h, "light"); ask("a", (LONG, LONG + " too"), why=LONG); go(f); f.locator(".opt").last.scroll_into_view_if_needed()
            check(f"{w}: very long answers can be read and pressed", inside(f, "form.answer .opt[name=choice]:not(.pick)") and f.evaluate("document.documentElement.scrollWidth <= innerWidth")); f.context.close()

        # keys, on the laptop
        k = page(1280, 800); ask("a"); go(k); k.keyboard.press("/"); check("/ goes into the box", k.evaluate("document.activeElement.name") == "note"); k.evaluate("document.activeElement.blur()"); k.wait_for_timeout(400)
        with k.expect_file_chooser(timeout=4000): k.keyboard.press("u")
        check("u picks a file", True); ask("a"); go(k); k.wait_for_timeout(750); k.keyboard.press("4"); k.wait_for_timeout(400)
        check("a digit past the last answer presses nothing, not Remind me later", api("GET", "items/a")["state"] == "review" and not api("GET", "items/a")["back"] and k.url == BASE + "/t/a", k.url)
        k.keyboard.press("3"); check("3 answers the third", "Ask again</strong>" in answered(k, "a"))
        ask("a", ("Not now",), yes="Send the mail"); go(g); check("a typed yes: its box above the answers, no quick button", g.locator("main>.yes .word").count() == 1 and texts(g, "main") == ["Not now"] and not g.locator(".opt", has_text="Send the mail").count())

        # without scripts
        n = page(js=False); ask("a"); go(n); check("no scripts: everything is there", len(texts(n, "main")) == 3 and n.locator("textarea[name=note]").is_visible())
        n.locator(".opt", has_text="Not yet").click(); check("no scripts: an answer is sent", "Not yet</strong>" in answered(n, "a"))
        ask("a"); go(n); n.locator("summary", has_text="Remind me later").click(); n.locator(".later .opt", has_text="In 8 hours").click(); n.wait_for_url("**/?later=a"); check("no scripts: and put off", api("GET", "items/a")["back"])
        check("no errors on the way", not (g.errs + k.errs), g.errs + k.errs)
    finally:
        api("DELETE", "items/a"); b.close()
print("FAILED" if fails else "ALL PASS", fails)
raise SystemExit(bool(fails))
