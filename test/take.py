"""Copy on the text blocks of a task, and Save on its pictures and videos. Needs an empty local board.
Usage: BASE=http://localhost:8799 uv run --with playwright==1.58.0 python test/take.py   (OUT=<folder> keeps pictures)"""
import base64, glob, hashlib, hmac, json, os, urllib.request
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


TEXT = "First line with <b>marks</b> & signs\n\n  two spaces, a blank line above\nüñ 👋 **not bold**\n" + "\n".join(f"Line {n} of a long text that is much too long for one line on a phone" for n in range(40))
PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==")
SHARE = "window.shared = []; navigator.canShare = () => true; navigator.share = async (d) => { if (window.refuse) { window.refuse = false; throw new DOMException('x', 'NotAllowedError'); } shared.push([d.files[0].name, d.files[0].type, d.files[0].size]); };"
with sync_playwright() as p:
    b = p.chromium.launch(executable_path=exe)
    def page(w=390, h=844, touch=True, scheme="dark", script="", **more):
        c = b.new_context(viewport={"width": w, "height": h}, has_touch=touch, is_mobile=touch, color_scheme=scheme, service_workers="block", **more)
        if script: c.add_init_script(script)
        c.add_cookies([{"name": "board", "value": COOKIE, "url": BASE}]); g = c.new_page(); g.errs = []; g.on("pageerror", lambda e: g.errs.append(str(e))); return g
    clip = lambda g: g.evaluate("navigator.clipboard.readText()")
    def start(g): g.goto(BASE + "/t/q"); g.locator(".folds summary").first.click(); g.wait_for_timeout(200)
    try:
        api("PUT", "items/q", {"state": "review", "project": "Garden", "title": "Post this?", "summary": "s", "options": ["Yes", "No"], "pick": 0, "why": "w", "silent": True, "body": f"The post:\n\n```\n{TEXT}\n```\n\nA word `in line`.\n\n![Plan](plan.png)", "research": "Checked:\n\n```js\nlet a = 1;\n```"})
        for f in ("plan.png", "clip.mp4"):
            urllib.request.urlopen(urllib.request.Request(f"{BASE}/api/items/q/files/{f}", method="PUT", data=PNG, headers={"authorization": "Bearer " + PUB}), timeout=20)
        both = ["clipboard-read", "clipboard-write"]
        for w, h, touch, scheme in ((390, 844, True, "dark"), (320, 568, True, "light"), (1280, 800, False, "light")):
            g = page(w, h, touch, scheme, permissions=both); name = f"{w} {scheme}"; start(g)
            check(f"{name}: each block has one button, words in a line have none", g.locator(".copy button").count() == 2 and g.locator("pre").count() == 2)
            g.locator(".copy button").first.click(); g.wait_for_timeout(150)
            check(f"{name}: the exact text, line breaks and all", clip(g) == TEXT, repr(clip(g))[:200])
            check(f"{name}: it says so, also to a screen reader", g.locator(".copy button").first.inner_text() == "Copied" and g.locator("p.sr[role=status]").last.text_content() == "Copied")
            check(f"{name}: nothing was answered", api("GET", "items/q")["state"] == "review" and g.url == BASE + "/t/q")
            r = g.evaluate("(() => { const b = document.querySelector('.copy button').getBoundingClientRect(), t = document.querySelector('.copy code').getBoundingClientRect(); return [b.width, b.height, t.top - b.bottom, innerWidth - b.right, document.documentElement.scrollWidth - innerWidth]; })()")
            check(f"{name}: big enough, on the screen, on no text", r[0] >= 44 and r[1] >= 44 and r[2] >= 0 and r[3] >= 0 and r[4] <= 0, r)
            g.evaluate("(() => { const c = document.querySelector('.copy').getBoundingClientRect(); scrollTo(0, c.top + scrollY + 400); })()"); g.wait_for_timeout(150); y = g.locator(".copy button").first.bounding_box()["y"]
            check(f"{name}: it stays in view on a long text", 0 <= y < 60, y)
            if OUT: g.screenshot(path=f"{OUT}/take-{w}-{scheme}.png")
            g.wait_for_timeout(1900); check(f"{name}: then it is Copy again", g.locator(".copy button").first.inner_text() == "Copy")
            g.locator(".copy button").last.click(); g.wait_for_timeout(100); check(f"{name}: the other block has its own text", clip(g) == "let a = 1;", clip(g)); check(f"{name}: no errors", not g.errs, g.errs); g.context.close()
        g = page(script="Object.defineProperty(navigator, 'clipboard', { value: { writeText: async () => { throw new Error('no'); } } });"); start(g); g.locator(".copy button").first.tap(); g.wait_for_timeout(100)
        check("refused: the text is selected to copy by hand", g.evaluate("getSelection().toString()").startswith("First line with <b>marks</b>") and "by hand" in g.locator(".copy button").first.inner_text())
        g.context.close(); n = page(java_script_enabled=False); n.goto(BASE + "/t/q"); check("no scripts: no button that would do nothing", not n.locator(".copy button").count()); n.goto(BASE + "/t/q/see/plan.png"); check("but a picture can be saved", n.locator("a[download]").get_attribute("href") == "/f/q/plan.png"); n.context.close()

        def look(g, file): g.goto(BASE + "/t/q"); g.locator(f"a.view[href='/t/q/see/{file}']").first.evaluate("(a) => a.click()"); g.wait_for_selector("dialog[open] .slide"); g.wait_for_timeout(200)
        g = page(script=SHARE); look(g, "plan.png"); g.locator(".save").tap(); g.wait_for_timeout(500)
        check("a phone: Save opens the share sheet with the file", g.evaluate("shared") == [["plan.png", "image/png", len(PNG)]], g.evaluate("shared"))
        look(g, "clip.mp4"); g.locator(".save").tap(); g.wait_for_timeout(500); check("a video too", g.evaluate("shared")[-1][:2] == ["clip.mp4", "video/mp4"], g.evaluate("shared"))
        g.evaluate("window.refuse = true"); g.locator(".save").tap(); g.wait_for_timeout(400); check("when the phone wants a new tap it asks for one", g.locator(".save").inner_text() == "Tap to save", g.locator(".save").inner_text())
        g.locator(".save").tap(); g.wait_for_timeout(300); check("which opens the sheet at once", len(g.evaluate("shared")) == 2 and g.locator(".save").inner_text() == "Save", g.evaluate("shared"))
        g.route("**/f/q/clip.mp4", lambda r: r.abort()); g.locator(".save").tap(); g.wait_for_timeout(400); check("a lost connection says try again", g.locator(".save").inner_text() == "Try again" and g.locator(".save").is_enabled(), g.locator(".save").inner_text())
        check("nothing was answered, and the picture is still open", api("GET", "items/q")["state"] == "review" and g.locator("dialog[open]").count() == 1); check("no errors on the phone", not g.errs, g.errs)
        g = page(1280, 800, False); look(g, "plan.png")
        with g.expect_download(timeout=5000) as d: g.locator(".save").click()
        check("a computer downloads it under its name", d.value.suggested_filename == "plan.png", d.value.suggested_filename)
    finally:
        api("DELETE", "items/q"); b.close()
print("FAILED" if fails else "ALL PASS", fails)
raise SystemExit(bool(fails))
