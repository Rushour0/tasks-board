"""What a phone pops up, with the real service worker in Chromium against an empty local board.
Usage: uv run --with playwright==1.58.0 python test/popups.py [screenshot folder]"""
import glob, hashlib, hmac, json, os, sys, urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE, CONF = os.environ.get("BASE", "http://localhost:8799"), Path.home() / ".config/review-board"
PUB = (CONF / "publish.key").read_text().strip()
COOKIE = hmac.new((CONF / "view.key").read_text().strip().encode(), b"tasks-board-session-v1", hashlib.sha256).hexdigest()
fails = 0


# A new board asks what you are working on first. This test is about a board in use, so that page is skipped.
urllib.request.urlopen(urllib.request.Request(BASE + "/start", b"do=skip", {"cookie": "board=" + COOKIE, "origin": BASE}), timeout=20)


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
        c = b.new_context(viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True, permissions=["notifications"], user_agent="Mozilla/5.0 (Linux; Android 15) Chrome/140 Mobile"); c.add_cookies([ck])
        g = c.new_page(); g.goto(BASE + "/all"); g.evaluate("navigator.serviceWorker.register('/sw.js').then(()=>navigator.serviceWorker.ready)")
        s = c.new_cdp_session(g); s.send("ServiceWorker.enable"); regs = []
        s.on("ServiceWorker.workerRegistrationUpdated", lambda e: regs.extend(e["registrations"])); s.send("ServiceWorker.disable"); s.send("ServiceWorker.enable"); g.wait_for_timeout(500)
        def push():
            last = lambda: max([d["at"] for d in api("GET", "push")["shown"].values()], default=0)
            before = last()
            s.send("ServiceWorker.deliverPushMessage", {"origin": BASE, "registrationId": regs[-1]["registrationId"], "data": ""})
            for _ in range(40):  # until the worker reports it
                if last() > before: break
                g.wait_for_timeout(200)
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
        # The empty home page opens a new question by itself.
        made = [0]
        def new():  # a name the phone has not seen, or its popup counts as a repeat
            made[0] += 1; i = f"new{made[0]}"; used.append(i); ask(i); return i
        def empty():
            for i in used: api("DELETE", "items/" + i)
            clear(); g.goto(BASE + "/"); g.wait_for_timeout(400)
        t = c.new_cdp_session(g); touch = lambda k, *at: t.send("Input.dispatchTouchEvent", {"type": k, "touchPoints": [{"x": at[0], "y": at[1]}] if at else []})
        title = lambda: g.locator("h1").inner_text()
        shown = lambda: g.evaluate("navigator.serviceWorker.ready.then(r=>r.getNotifications()).then(l=>l.map(n=>n.tag))")
        empty(); api("POST", "messages", {"text": "Hi"}); push(); g.wait_for_timeout(700)
        check("a chat reply does not move the home page", title() == "Nothing needs you", title())
        check("which was a real popup", "chat" in shown(), shown())
        empty(); g.fill(".talk textarea", "half a thou"); q = new(); push(); g.wait_for_timeout(700)
        check("the popup still comes", "q-" + q in shown(), shown())
        check("nor does a question while typing", title() == "Nothing needs you", title())
        empty(); g.evaluate("Object.defineProperty(document,'visibilityState',{get:()=>'hidden'})"); q = new(); push(); g.wait_for_timeout(700)
        check("nor when the page is hidden", title() == "Nothing needs you", title())
        for path in ("/all", "/chat"):
            empty(); g.goto(BASE + path); q = new(); push(); g.wait_for_timeout(700)
            check(f"{path} stays where it is", g.url == BASE + path, g.url)
        empty(); q = new(); q2 = new(); push(); g.wait_for_timeout(900)
        check("the idle home page opens the first of two", title() == "Question " + q, title())
        check("its own popup is cleared, the other stays", "q-" + q not in shown() and "q-" + q2 in shown(), shown())
        g.goto(BASE + "/t/" + q2); g.wait_for_timeout(300); new(); push(); g.wait_for_timeout(700)
        check("a question page never moves", g.url == BASE + "/t/" + q2, g.url)
        for held, after, say in ((40, 0, "a quick tap"), (900, 0, "a finger resting there and lifted later")):
            empty(); q = new(); g.goto(BASE + "/?arrived=1", wait_until="commit"); g.wait_for_selector(".opt.pick")
            r = g.locator(".opt.pick").bounding_box(); at = (r["x"] + 60, r["y"] + 20)
            touch("touchStart", *at); g.wait_for_timeout(held); touch("touchEnd"); g.wait_for_timeout(600)
            check(f"{say} does not answer it", api("GET", "items/" + q)["state"] == "review" and title() == "Question " + q)
        g.wait_for_timeout(300); touch("touchStart", *at); g.wait_for_timeout(40); touch("touchEnd"); g.wait_for_timeout(900)
        check("a tap after that does", title() != "Question " + q, title())
        for i in used: api("DELETE", "items/" + i)
        for i in used[:7]: ask(i)
        # Taps. A test cannot make a real one, so the worker gets the event and a pretend openWindow.
        w = c.service_workers[0]
        def tap(url, opens):
            w.evaluate("""async ([url, opens]) => { self.opened = []; self.clients.openWindow = async (u) => { if (!opens) throw new Error('refused'); self.opened.push(u); };
              await self.registration.showNotification('t', { tag: 'tap', data: { url } });
              const [n] = await self.registration.getNotifications({ tag: 'tap' });
              self.dispatchEvent(new NotificationEvent('notificationclick', { notification: n })); }""", [url, opens])
            g.wait_for_timeout(1200)
            return w.evaluate("self.opened")
        g.goto(BASE + "/all"); g.wait_for_timeout(300)
        tap("/t/two", True); check("a tap moves the page on screen to the task", g.url == BASE + "/t/two", g.url)
        g.goto(BASE + "/chat"); g.wait_for_timeout(300)
        tap("/t/three", False); check("also when the phone refuses a new window", g.url == BASE + "/t/three", g.url)
        hide = """() => { Object.defineProperty(document, 'visibilityState', { get: () => window.vis ?? 'hidden', configurable: true }); }"""
        g.goto(BASE + "/all"); g.evaluate(hide); g.wait_for_timeout(200)
        w.evaluate("async () => { const all = self.clients.matchAll.bind(self.clients); self.clients.matchAll = async (o) => (await all(o)).map((p) => ({ visibilityState: 'hidden', postMessage: (m) => p.postMessage(m), focus: async () => { throw new Error('refused'); } })); }")
        n = tap("/t/one", True); check("in the background, the tap opens the task", n == [BASE + "/t/one"] and g.url == BASE + "/all", (n, g.url))
        tap("/t/two", False); check("refused in the background, the page waits", g.url == BASE + "/all", g.url)
        g.evaluate("window.vis = 'visible'; document.dispatchEvent(new Event('visibilitychange'))"); g.wait_for_timeout(900)
        check("and goes there when it comes back on screen", g.url == BASE + "/t/two", g.url)
        g.goto(BASE + "/all"); g.wait_for_timeout(900)
        check("a tap is followed once, not again later", g.url == BASE + "/all", g.url)
        d = b.new_context(viewport={"width": 390, "height": 844}); d.add_cookies([ck]); q = d.new_page()
        q.add_init_script("Object.defineProperty(Notification,'permission',{get:()=>'default'})")
        q.goto(BASE + "/t/one"); q.wait_for_timeout(600)
        check("a question page offers to turn popups on", q.locator(".offer #bell").is_visible())
        if len(sys.argv) > 1: q.screenshot(path=sys.argv[1] + "/offer.png")
        # The test browser has no push service, so a pretend one keeps the sign-up. `made` is the key it was made with.
        def device(made, refuse=False):
            """What a device that allowed popups before does when it opens a page: (calls to the push service, what it told the board, offered)."""
            x = b.new_context(viewport={"width": 390, "height": 844}, permissions=["notifications"]); x.add_cookies([ck]); v = x.new_page(); told = []
            v.add_init_script("""(([made, refuse]) => {
              const bytes = (k) => Uint8Array.from(atob(k.replaceAll('-', '+').replaceAll('_', '/')), (c) => c.charCodeAt(0));
              const sign = (name, key) => ({ endpoint: 'https://fcm.googleapis.com/fcm/send/' + name, options: { applicationServerKey: key.buffer }, unsubscribe: async () => { calls.push('unsubscribe'); now = null; return true; } });
              const calls = window.calls = []; let now = null, first = true;
              PushManager.prototype.getSubscription = async () => { if (first && made) now = sign('old', made === 'same' ? bytes(document.querySelector('#bell').dataset.key) : new Uint8Array(65).fill(4)); first = false; return now; };
              PushManager.prototype.subscribe = async (o) => { calls.push('subscribe'); if (refuse) throw new Error('no'); return now = sign('new', o.applicationServerKey); };
            })(%s)""" % json.dumps([made, refuse]))
            v.route("**/push/subscribe", lambda r: (told.append(r.request.post_data_json), r.fulfill(json={"ok": True})))
            v.goto(BASE + "/t/one"); v.wait_for_timeout(900)
            out = v.evaluate("calls"), told, v.locator("#bell").is_visible()
            x.close(); return out
        at = "https://fcm.googleapis.com/fcm/send/"
        r = device("same"); check("a sign-up made with the board's key is kept", r == ([], [{"endpoint": at + "old"}], False), r)
        r = device("other"); check("one made with an older key is replaced without a tap", r == (["unsubscribe", "subscribe"], [{"endpoint": at + "new", "old": at + "old"}], False), r)
        r = device(None); check("a lost one is made again", r == (["subscribe"], [{"endpoint": at + "new"}], False), r)
        r = device("other", refuse=True); check("when the phone refuses, the button to turn popups on shows", r == (["unsubscribe", "subscribe"], [], True), r)
        def tell(**d):
            q = urllib.request.Request(BASE + "/push/subscribe", json.dumps(d).encode(), {"cookie": "board=" + COOKIE, "origin": BASE, "content-type": "application/json"})
            return urllib.request.urlopen(q, timeout=20).status, sum(api("GET", "push")["devices"].values())
        r = [tell(endpoint=at + "popups-old"), tell(endpoint=at + "popups-new", old=at + "popups-old"), tell(endpoint=at + "popups-new", old=at + "popups-new")]
        check("the board forgets the old address and keeps the new one", r == [(200, r[0][1])] * 3 and r[0][1] > 0, r)
        g.add_init_script("PushManager.prototype.getSubscription = async () => ({ endpoint: 'https://fcm.googleapis.com/fcm/send/kept' })"); g.route("**/push/subscribe", lambda r: r.fulfill(json={"ok": True}))
        g.goto(BASE + "/t/one"); g.wait_for_timeout(600)
        check("and stops offering when they are on", not g.locator(".offer").is_visible())
        b.close()
finally:
    for i in used: api("DELETE", "items/" + i)
print("FAILED" if fails else "ALL PASS", fails)
sys.exit(bool(fails))
