"""When Cloudflare's free limit is used up, or the board does not answer, a page says so and nothing typed is lost. Against an empty local
board, through a small proxy that can stand in for those failures.
Usage: BASE=http://localhost:8799 uv run --with playwright==1.58.0 python test/paused.py   (about 30 seconds)"""
import hashlib, hmac, http.client, json, os, sys, threading, urllib.parse, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE, CONF = os.environ.get("BASE", "http://localhost:8799"), Path.home() / ".config/review-board"
PUB = (CONF / "publish.key").read_text().strip()
COOKIE = hmac.new((CONF / "view.key").read_text().strip().encode(), b"tasks-board-session-v1", hashlib.sha256).hexdigest()
TO, mode, fails = urllib.parse.urlparse(BASE).port, ["pass"], 0
# What answers instead of the board: (status, headers, page)
STAND_INS = {
    "cloudflare": (429, {}, "<title>Error 1027</title><h1>This website has been temporarily rate limited</h1><p>error code: 1027</p>"),
    "board": (503, {"x-back": "4102444800000", "x-robots-tag": "noindex, nofollow"}, "<title>Board is paused</title><h1>The board's own limit page</h1>"),
    "tunnel": (502, {}, "<title>502</title><h1>Bad gateway</h1>"),
}


def check(name, ok, more=""):
    global fails
    fails += not ok
    print("ok  " if ok else "FAIL", name, "" if ok else more, flush=True)


def api(method, path, d=None):
    q = urllib.request.Request(BASE + "/api/" + path, method=method, data=d and json.dumps(d).encode(), headers={"authorization": "Bearer " + PUB})
    return json.loads(urllib.request.urlopen(q, timeout=20).read() or b"null")


class Front(BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def reply(self, status, headers, body):
        self.send_response(status)
        for k, v in headers: self.send_header(k, v)
        self.send_header("Content-Length", str(len(body))); self.end_headers()
        if self.command != "HEAD": self.wfile.write(body)

    def handle_one(self):
        sent = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        if mode[0] != "pass":
            status, headers, body = STAND_INS[mode[0]]
            return self.reply(status, [("Content-Type", "text/html; charset=utf-8"), *headers.items()], body.encode())
        if self.headers.get("Upgrade"): return self.reply(404, [], b"")  # no bell through here: the page asks now and then instead
        c = http.client.HTTPConnection("localhost", TO, timeout=30)
        c.request(self.command, self.path, sent, {k: v for k, v in self.headers.items() if k.lower() not in ("connection", "accept-encoding")})
        r = c.getresponse()
        self.reply(r.status, [(k, v) for k, v in r.getheaders() if k.lower() not in ("content-length", "transfer-encoding", "connection", "date", "server")], r.read())
        c.close()

    do_GET = do_POST = do_PUT = do_HEAD = handle_one


front = ThreadingHTTPServer(("127.0.0.1", 0), Front)
threading.Thread(target=front.serve_forever, daemon=True).start()
SITE = f"http://localhost:{front.server_port}"  # service workers need localhost or https

api("PUT", "items/ask", {"state": "review", "project": "Garden", "title": "Which soil?", "options": ["Loam", "Sand"]})
api("PUT", "items/other", {"state": "review", "project": "Garden", "title": "Which seeds?", "options": ["Basil", "Dill"]})
words = "Loam, but only for the two beds by the shed"


def until(g, ok, ms=6000):
    for _ in range(ms // 100):
        if ok(): return True
        g.wait_for_timeout(100)
    return False


with sync_playwright() as p:
    exe = os.environ.get("CHROME_BIN")
    b = p.chromium.launch(**({"executable_path": exe} if exe else {"channel": "chromium-headless-shell"}))

    def device(zone):
        c = b.new_context(viewport={"width": 390, "height": 760}, timezone_id=zone, locale="en-GB")
        c.set_default_timeout(8000)
        c.add_cookies([{"name": "board", "value": COOKIE, "url": SITE}])
        g = c.new_page(); g.errors = []
        g.on("pageerror", lambda e: g.errors.append(str(e)))
        mode[0] = "pass"
        g.goto(SITE + "/all")
        assert until(g, lambda: g.evaluate("!!navigator.serviceWorker.controller")), "no service worker"
        return g

    g = device("Asia/Kolkata")
    h1 = lambda: g.locator("h1").first.inner_text()
    text = lambda: g.locator("body").inner_text()
    kept = lambda: g.evaluate("localStorage.getItem('note:/t/ask/answer')")

    # With the board there, the service worker stays out of the way.
    r = g.goto(SITE + "/t/ask")
    check("a normal page comes through the service worker as it is", r.from_service_worker and r.status == 200 and h1() == "Which soil?" and "noindex" in r.headers.get("x-robots-tag", ""), (r.from_service_worker, r.status))
    g.context.clear_cookies()
    r = g.goto(SITE + "/t/ask")
    check("so does the sign-in page", r.from_service_worker and r.status == 401 and h1() == "Sign in to Tasks", (r.status, h1()))
    g.context.add_cookies([{"name": "board", "value": COOKIE, "url": SITE}])
    g.goto(SITE + "/t/other"); g.get_by_role("button", name="Dill").click(); g.wait_for_url("**/?sent=other*")
    check("and the redirect after an answer", "Sent: Dill" in text(), g.url)

    # An answer typed and sent while the board is paused.
    g.goto(SITE + "/t/ask")
    g.locator(".alt>summary").click(); g.locator("textarea[name=note]").fill(words)
    mode[0] = "cloudflare"
    g.locator("form.answer button.send").click(); g.wait_for_load_state()
    check("sent while paused: the page says until when, on this device's clock", h1() == "The board is paused until 05:30", h1())
    check("and that the words are kept", "not sent" in text() and "kept on this device" in text() and kept() is not None, text())
    mode[0] = "pass"
    g.get_by_text("Try again").click(); g.wait_for_url("**/t/ask")
    check("when the board is back they are in their box", g.locator("textarea[name=note]").input_value() == words, g.locator("textarea[name=note]").input_value())
    mode[0] = "board"
    g.locator("form.answer button.send").click(); g.wait_for_load_state()
    check("the board's own limit page is shown as it is", h1() == "The board's own limit page" and kept() == words, (h1(), kept()))
    mode[0] = "pass"
    g.goto(SITE + "/t/ask")
    check("the words are still in the box after that", g.locator("textarea[name=note]").input_value() == words)
    g.locator("form.answer button.send").click(); g.wait_for_url("**/?sent=ask*")
    check("sent: gone from the device", until(g, lambda: kept() is None), kept())
    g.goto(SITE + "/t/ask")
    check("and the board has them", words in g.locator(".said").inner_text())

    # Just opening pages.
    mode[0] = "cloudflare"
    r = g.goto(SITE + "/all")
    check("a page opened while paused says until when", r.from_service_worker and h1() == "The board is paused until 05:30" and "Your tasks are safe" in text(), h1())
    mode[0] = "tunnel"
    g.goto(SITE + "/all")
    check("a 502 from a tunnel: the board does not answer", h1() == "The board does not answer" and g.get_by_text("Try again").count() == 1, h1())
    mode[0] = "pass"
    g.get_by_text("Try again").click(); g.wait_for_load_state()
    check("Try again brings the page back", until(g, lambda: g.locator("a.card").count() > 0 and "does not answer" not in text()), text()[:120])

    # A chat message.
    for stand_in, said in (("cloudflare", "Water the tomatoes"), ("board", "And mend the hose")):
        g.goto(SITE + "/chat")
        line = lambda: g.locator("#log .line").last.inner_text() if g.locator("#log .line").count() else ""
        on_board = lambda: [m["text"] for m in api("GET", "messages?after=0")].count(said)
        mode[0] = stand_in
        g.locator(".talk textarea").fill(said); g.locator(".talk .send").click()
        check(f"Chat, {stand_in} limit: it says until when", until(g, lambda: "The board is paused until 05:30. Your message is kept on this device." in line()), line())
        check(f"Chat, {stand_in} limit: the message stays on the device", said in g.evaluate("localStorage.getItem('outbox') || ''") and not on_board())
        mode[0] = "pass"
        g.wait_for_timeout(1500)
        check(f"Chat, {stand_in} limit: back again, it waits for a tap", not on_board() and "Try again" in line(), line())
        g.get_by_role("button", name="Try again").click()
        check(f"Chat, {stand_in} limit: one tap sends it", until(g, lambda: on_board() == 1 and g.evaluate("localStorage.getItem('outbox')") is None), (on_board(), line()))
        g.reload(); g.wait_for_timeout(1500)
        check(f"Chat, {stand_in} limit: once only", on_board() == 1 and g.locator(".msg.you", has_text=said).count() == 1, on_board())
    # The browser's own note when a page with a page-change animation leads to one without (the stand-ins here) is not a script error.
    errors = [e for e in g.errors if "ViewTransition opt-in disabled" not in e]
    check("no script errors", not errors, errors)
    g.context.close()

    g = device("America/New_York")
    mode[0] = "cloudflare"
    g.goto(SITE + "/")
    want = g.evaluate("new Date(new Date().setUTCHours(24,0,0,0)).toLocaleTimeString([], {hour:'2-digit', minute:'2-digit'})")
    check("in another time zone it is that zone's time", want in ("19:00", "20:00") and g.locator("h1").inner_text() == f"The board is paused until {want}", (want, g.locator("h1").inner_text()))
    b.close()
front.shutdown()
print("FAILED" if fails else "ALL PASS", fails)
sys.exit(bool(fails))
