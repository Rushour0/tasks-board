"""The keys stand in small boxes on what they press, only with a mouse, and Waiting counts only what can move. Needs an empty local board.
Usage: BASE=http://localhost:8799 uv run --with playwright==1.58.0 python test/boxes.py   (OUT=<folder> keeps pictures)"""
import glob, hashlib, hmac, json, os, re, subprocess, sys, tempfile, urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE, CONF, OUT = os.environ.get("BASE", "http://localhost:8799"), Path.home() / ".config/review-board", os.environ.get("OUT")
PUB = (CONF / "publish.key").read_text().strip()
COOKIE = hmac.new((CONF / "view.key").read_text().strip().encode(), b"tasks-board-session-v1", hashlib.sha256).hexdigest()
exe = [f for f in glob.glob(os.path.expanduser("~/Library/Caches/ms-playwright/chromium_headless_shell-1208/*/*")) if os.path.basename(f) in ("chrome-headless-shell", "headless_shell")][0]
fails = 0


def api(method, path, d=None):
    r = urllib.request.Request(BASE + "/api/" + path, method=method, data=d and json.dumps(d).encode(), headers={"authorization": "Bearer " + PUB})
    return json.loads(urllib.request.urlopen(r, timeout=20).read() or b"null")


def check(name, ok, more=""):
    global fails
    fails += not ok
    print("ok  " if ok else "FAIL", name, "" if ok else str(more)[:500])


def item(i, state, **k): api("PUT", "items/" + i, {"state": state, "project": "Garden", "title": "Task " + i, "summary": "s", "silent": True, **k})


VOICE = "window.SpeechRecognition = window.webkitSpeechRecognition = class { start() { setTimeout(() => this.onstart?.()); } stop() { setTimeout(() => this.onend?.()); } abort() { this.stop(); } addEventListener() {} };"
with sync_playwright() as p:
    b = p.chromium.launch(executable_path=exe)
    def page(w=1280, h=800, scheme="dark", touch=False):
        c = b.new_context(viewport={"width": w, "height": h}, has_touch=touch, is_mobile=touch, color_scheme=scheme, service_workers="block"); c.add_init_script(VOICE)
        c.add_cookies([{"name": "board", "value": COOKIE, "url": BASE}]); g = c.new_page(); g.errs = []; g.on("pageerror", lambda e: g.errs.append(str(e))); return g
    keys = lambda g: g.locator(".key").evaluate_all("l => l.filter((k) => k.checkVisibility()).map((k) => k.textContent)")
    here = lambda g: g.url.removeprefix(BASE)
    try:
        for i in ("a", "b"): item(i, "review", options=["Red, a longer answer that has to go around its box when the page is narrow", "Blue"], pick=0, why="w")
        item("t1", "building"); item("t2", "building")
        for w, h, scheme in ((1280, 800, "dark"), (1280, 800, "light"), (760, 700, "dark")):
            g = page(w, h, scheme); name = f"{w} {scheme}"
            g.goto(BASE + "/t/a"); g.wait_for_timeout(300); g.locator(".alt>summary").click()
            check(f"{name}: a question shows its keys", sorted(keys(g)) == sorted(["Esc", "c", "?", "1", "2", "/", "u", "v", "→"]), keys(g))
            check(f"{name}: no box lies on the words beside it", g.evaluate("""[...document.querySelectorAll('.opt:has(>.key)')].every((o) => { const k = o.querySelector('.key').getBoundingClientRect(), r = document.createRange(); r.setStart(o, 0); r.setEndBefore(o.querySelector('.key'));
              return [...r.getClientRects()].every((t) => t.right <= k.left || t.bottom <= k.top || t.top >= k.bottom); })"""))
            check(f"{name}: a screen reader hears the key once, from the button", g.evaluate("[...document.querySelectorAll('.key')].every((k) => k.closest('[aria-hidden=true]')) && document.querySelector('.opt').getAttribute('aria-keyshortcuts') === '1'") and g.get_by_role("button", name="Blue", exact=True).count() == 1)
            low = g.evaluate("""() => { const lum = (c) => { const [r, g, b] = c.match(/[\\d.]+/g).map((v) => v / 255).map((v) => (v <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4)); return .2126 * r + .7152 * g + .0722 * b; };
              return [...document.querySelectorAll('.key')].filter((k) => k.checkVisibility()).map((k) => { let e = k, bg; do { bg = getComputedStyle(e).backgroundColor; e = e.parentElement; } while (bg === 'rgba(0, 0, 0, 0)' && e); const a = lum(getComputedStyle(k).color), c = lum(bg); return [k.textContent, (Math.max(a, c) + .05) / (Math.min(a, c) + .05)]; }).filter(([, n]) => n < 4.5); }""")
            check(f"{name}: every key can be read", not low, low)
            for path in ("/", "/t/a", "/t/t1", "/all", "/chat"):
                g.goto(BASE + path); g.wait_for_timeout(250); check(f"{name}: {path} does not scroll sideways", g.evaluate("document.documentElement.scrollWidth <= innerWidth"))
                if OUT: g.screenshot(path=f"{OUT}/boxes-{w}-{scheme}-{path.replace('/', '_')}.png")
            check(f"{name}: no errors", not g.errs, g.errs); g.context.close()

        # What they do
        g = page(); g.goto(BASE + "/t/a"); g.wait_for_timeout(300)
        g.locator(".sides .step").click(); g.wait_for_timeout(500); check("a click on the arrow goes there too", here(g) == "/t/b", here(g))
        g.keyboard.press("/"); check("/ goes into the answer box of a question", g.evaluate("document.activeElement.name") == "note" and here(g) == "/t/b", here(g))
        check("and its box is gone while writing", "/" not in keys(g), keys(g)); g.keyboard.type("uv1"); check("where u, v and 1 are letters", g.input_value("textarea[name=note]") == "uv1" and here(g) == "/t/b")
        g.fill("textarea[name=note]", ""); g.keyboard.press("Escape")
        with g.expect_file_chooser(timeout=4000) as f: g.keyboard.press("u")
        check("u picks a file", f.value.is_multiple())
        g.keyboard.press("v"); g.wait_for_timeout(300); check("v starts to listen", g.locator(".own.live").count() == 1); check("then only its own box is left", "u" not in keys(g) and "/" not in keys(g), keys(g))
        g.evaluate("document.activeElement.blur()"); g.keyboard.press("v"); g.wait_for_timeout(400); check("v again stops, and nothing is sent", not g.locator(".own.live").count() and here(g) == "/t/b" and api("GET", "items/b")["state"] == "review", here(g))
        g.keyboard.press("Escape"); g.locator(".all-keys").click(); text = g.locator(".keys").inner_text(); check("the Keys button opens the list, with the new ones", all(t in text for t in ("Write your own answer", "Speak, and stop", "Add a picture or file")), text); g.keyboard.press("Escape")
        api("DELETE", "items/a"); api("DELETE", "items/b"); item("y", "building", yes="Put the gate live")
        g.goto(BASE + "/"); g.wait_for_timeout(300); check("a typed yes has no key", not g.locator(".yes .key, .yes [aria-keyshortcuts]").count())
        for k in ("u", "v", "1"): g.keyboard.press(k) if k != "u" else None
        check("and none sends it", not api("GET", "items/y").get("typed")); api("DELETE", "items/y")
        g.goto(BASE + "/"); g.wait_for_timeout(300); g.locator(".dots .step").last.click(); g.wait_for_timeout(700); check("the arrows at the dots change the view", g.locator(".dots a").nth(1).get_attribute("aria-current") == "true")

        # A phone
        m = page(390, 844, touch=True)
        for path in ("/", "/t/t1", "/all", "/chat"):
            m.goto(BASE + path); m.wait_for_timeout(300); check(f"a phone has none of it: {path}", not m.locator(".key, .step, .all-keys, [aria-keyshortcuts]").count())

        # Waiting
        run = lambda *a: subprocess.run([sys.executable, str(Path(__file__).resolve().parent.parent / "bin/review"), "task", *a], capture_output=True, text=True, env={**os.environ, "REVIEW_BOARD_URL": BASE, "REVIEW_SILENT": "1"})
        cli = lambda i, *a: run(i, "--project", "Garden", "--title", "Task " + i, "--summary", "s", *a)
        r = [cli("n1", "--state", "queued"), cli("h1", "--state", "queued", "--hold"), cli("w1", "--state", "queued", "--for", "Sam")]
        check("the command marks a task", all(x.returncode == 0 for x in r) and [api("GET", "items/" + i).get("wait") for i in ("n1", "h1", "w1")] == ["", "hold", "Sam"], [x.stderr for x in r])
        check("not one that is being worked on", cli("t1", "--state", "building", "--hold").returncode != 0)
        def lane():
            m.goto(BASE + "/all#lane2"); m.wait_for_timeout(300)
            return m.locator(".tabs a").nth(2).locator("b").inner_text(), m.locator("#lane2>h3, #lane2>.parked>summary").evaluate_all("l => l.map((e) => e.textContent)")
        now = lane(); check("on hold and waiting for someone are folded and not counted", now == ("2", ["Started1", "Next1", "Waits for someone1", "On hold1"]), now)
        check("folded, and one tap opens them", not m.locator(".card[href='/t/h1']").is_visible()); m.locator(".parked summary").last.tap(); check("with the tasks in them", m.locator(".card[href='/t/h1']").is_visible())
        if OUT: m.screenshot(path=f"{OUT}/waiting.png")
        m.goto(BASE + "/t/w1"); check("the task says whom it waits for", "Waits for Sam" in m.locator(".status").inner_text(), m.locator(".status").inner_text()); m.goto(BASE + "/t/h1"); check("or that it is on hold", "On hold" in m.locator(".status").inner_text())
        cli("h1", "--state", "queued"); check("a new text keeps the mark", api("GET", "items/h1")["wait"] == "hold")
        cli("h1", "--state", "building"); cli("h1", "--state", "queued"); check("work on it ends it", api("GET", "items/h1").get("wait") == "")
        cli("w1", "--state", "queued", "--for", ""); check("and so does an empty name", api("GET", "items/w1").get("wait") == ""); check("then it counts again", lane()[0] == "4", lane())
        check("no errors on the way", not (g.errs + m.errs), g.errs + m.errs)
    finally:
        for i in ("a", "b", "t1", "t2", "y", "n1", "h1", "w1"): api("DELETE", "items/" + i)
        b.close()
print("FAILED" if fails else "ALL PASS", fails)
raise SystemExit(bool(fails))
