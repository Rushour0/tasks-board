"""What a phone pops up, with the real service worker in Chromium against an empty local board.
Usage: uv run --with playwright==1.58.0 python test/popups.py [screenshot folder]"""
import glob, hashlib, hmac, json, os, sys, urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE, CONF = "http://localhost:8799", Path.home() / ".config/review-board"
PUB = (CONF / "publish.key").read_text().strip()
COOKIE = hmac.new((CONF / "view.key").read_text().strip().encode(), b"tasks-board-session-v1", hashlib.sha256).hexdigest()
fails = 0


def api(method, path, d=None):
    r = urllib.request.Request(BASE + "/api/" + path, method=method, data=d and json.dumps(d).encode(), headers={"authorization": "Bearer " + PUB})
    return json.loads(urllib.request.urlopen(r, timeout=20).read() or b"null")


def ask(i): api("PUT", "items/" + i, {"state": "review", "project": "Photo app", "title": "Question " + i, "summary": "S", "session": "t", "options": ["Yes", "No"], "pick": 0, "why": "w"})
def check(name, ok, more=""):
    global fails
    fails += not ok
    print("ok  " if ok else "FAIL", name, "" if ok else more)


used = ["one", "two", "three", "four", "five", "six", "seven"]
try:
    with sync_playwright() as p:
        exe = os.environ.get("CHROME_BIN") or next(iter(sorted(glob.glob(os.path.expanduser("~/Library/Caches/ms-playwright/chromium-*/chrome-mac*/*.app/Contents/MacOS/*")), reverse=True)), None)  # needs a full browser, not the headless shell
        b = p.chromium.launch(executable_path=exe, headless=False, args=["--headless=new"])
        ck = {"name": "board", "value": COOKIE, "url": BASE}
        c = b.new_context(viewport={"width": 390, "height": 844}, permissions=["notifications"], user_agent="Mozilla/5.0 (Linux; Android 15) Chrome/140 Mobile"); c.add_cookies([ck])
        g = c.new_page(); g.goto(BASE + "/all"); g.evaluate("navigator.serviceWorker.register('/sw.js').then(()=>navigator.serviceWorker.ready)")
        s = c.new_cdp_session(g); s.send("ServiceWorker.enable"); regs = []
        s.on("ServiceWorker.workerRegistrationUpdated", lambda e: regs.extend(e["registrations"])); s.send("ServiceWorker.disable"); s.send("ServiceWorker.enable"); g.wait_for_timeout(500)
        def push():
            s.send("ServiceWorker.deliverPushMessage", {"origin": BASE, "registrationId": regs[-1]["registrationId"], "data": ""}); g.wait_for_timeout(900)
            return g.evaluate("navigator.serviceWorker.ready.then(r=>r.getNotifications()).then(l=>l.map(n=>[n.tag,n.title,n.data.url]))")
        clear = lambda: g.evaluate("navigator.serviceWorker.ready.then(r=>r.getNotifications()).then(l=>l.forEach(n=>n.close()))")
        ask("one"); n = push()
        check("a question pops up by its own title and opens itself", n == [["q-one", "Photo app: Question one", "/t/one"]], n)
        api("POST", "messages", {"text": "Hello"}); n = push()
        check("a chat reply does not replace it", sorted(t for t, *_ in n) == ["chat", "q-one"], n)
        ask("two"); ask("three"); n = push(); m = push()
        check("two at once both show, nothing doubles", sorted(t for t, *_ in n) == ["chat", "q-one", "q-three", "q-two"] == sorted(t for t, *_ in m), (n, m))
        st = api("GET", "push")
        check("the board knows what the phone showed", any(d["titles"] for d in st["shown"].values()), st)
        clear()
        for i in used[3:]: ask(i)
        n = push()
        check("a burst becomes one popup", ["many", "7 questions need you", "/"] in n, n)
        d = b.new_context(viewport={"width": 390, "height": 844}); d.add_cookies([ck]); q = d.new_page()
        q.add_init_script("Object.defineProperty(Notification,'permission',{get:()=>'default'})")
        q.goto(BASE + "/t/one"); q.wait_for_timeout(600)
        check("a question page offers to turn popups on", q.locator(".offer #bell").is_visible())
        if len(sys.argv) > 1: q.screenshot(path=sys.argv[1] + "/offer.png")
        g.goto(BASE + "/t/one"); g.wait_for_timeout(600)
        check("and stops offering when they are on", not g.locator(".offer").is_visible())
        b.close()
finally:
    for i in used: api("DELETE", "items/" + i)
print("FAILED" if fails else "ALL PASS", fails)
sys.exit(bool(fails))
