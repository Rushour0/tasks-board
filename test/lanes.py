"""Everything opens on a list with something in it. Needs an empty local board.
Usage: BASE=http://localhost:8799 uv run --with playwright==1.58.0 python test/lanes.py"""
import glob, hashlib, hmac, json, os, urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE, CONF = os.environ.get("BASE", "http://localhost:8799"), Path.home() / ".config/review-board"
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
    print("ok  " if ok else "FAIL", name, "" if ok else more)


item = lambda i, state, project: api("PUT", "items/" + i, {"state": state, "project": project, "title": i, "summary": "s", "options": ["Yes", "No"], "silent": True})
with sync_playwright() as p:
    b = p.chromium.launch(executable_path=exe)
    for w, h in ((390, 844), (320, 568)):
        c = b.new_context(viewport={"width": w, "height": h}, has_touch=True, is_mobile=True)
        c.add_cookies([{"name": "board", "value": COOKIE, "url": BASE}])
        g = c.new_page()
        def seen(path, reload=False):
            g.goto("about:blank"); g.goto(BASE + path); g.wait_for_timeout(300)
            inside = g.evaluate("[...document.querySelectorAll('.lane')].findIndex((l) => { const r = l.getBoundingClientRect(); return r.left >= 0 && r.left < innerWidth / 2; })")
            return inside, g.locator(".tabs a.on span").text_content()
        check(f"{w}: an empty board stays on the first list", seen("/all") == (0, "Needs you"), seen("/all"))
        item("later", "queued", "Garden")
        check(f"{w}: only waiting tasks: it opens there", seen("/all") == (2, "Waiting"), seen("/all"))
        item("work", "building", "Photo app")
        check(f"{w}: nothing needs you: it opens on Working", seen("/all") == (1, "Working"), seen("/all"))
        check(f"{w}: the same for one project", seen("/all?project=Garden") == (2, "Waiting"), seen("/all?project=Garden"))
        item("done", "done", "Garden")
        check(f"{w}: a link to one list wins", seen("/all#lane3") == (3, "Done"), seen("/all#lane3"))
        seen("/all"); g.locator(".tabs a").first.click(); g.wait_for_timeout(900)
        check(f"{w}: the empty list is still one tap away", g.locator(".tabs a.on span").text_content() == "Needs you")
        item("ask", "review", "Photo app")
        check(f"{w}: a question comes first", seen("/all") == (0, "Needs you"), seen("/all"))
        for i in ("later", "work", "done", "ask"): api("DELETE", "items/" + i)
        c.close()
    b.close()
print("FAILED" if fails else "ALL PASS", fails)
raise SystemExit(bool(fails))
