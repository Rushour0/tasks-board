"""The board rings when something changed, a look with nothing new is a 204, and everything is still there after the board was dropped from
memory. Against an empty local board; it starts one more of its own, to look inside (rows read, times it woke).
Usage: BASE=http://localhost:8799 uv run --with playwright==1.58.0 python test/bell.py   (about 80 seconds)"""
import atexit, base64, hashlib, hmac, json, os, queue, re, shutil, signal, socket, subprocess, sys, tempfile, threading, time, urllib.error, urllib.parse, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
CONFIG = next(c for c in ("wrangler.local.jsonc", "wrangler.jsonc") if (ROOT / c).exists())
BASE, CONF = os.environ.get("BASE", "http://localhost:8799"), Path.home() / ".config/review-board"
PUB = (CONF / "publish.key").read_text().strip()
COOKIE = hmac.new((CONF / "view.key").read_text().strip().encode(), b"tasks-board-session-v1", hashlib.sha256).hexdigest()
MACHINE, PNG = "bellmachine1", b"\x89PNG\r\n\x1a\n" + bytes(400)
fails = 0


def check(name, ok, more=""):
    global fails
    fails += not ok
    print("ok  " if ok else "FAIL", name, "" if ok else more, flush=True)


class Stay(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a): return None


def http(base, method, path, body=None, headers=None):
    """(status, headers, bytes)"""
    q = urllib.request.Request(base + path, method=method, data=body, headers=headers or {})
    try:
        with urllib.request.build_opener(Stay).open(q, timeout=30) as r:
            return r.status, r.headers, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.headers, e.read()


def api(method, path, d=None, raw=None, base=BASE):
    status, _, body = http(base, method, "/api/" + path, raw if raw is not None else d and json.dumps(d).encode(), {"authorization": "Bearer " + PUB})
    assert status == 200, (path, status, body[:200])
    return json.loads(body)


def page(path, base=BASE, form=None):
    h = {"cookie": "board=" + COOKIE, **({"origin": base, "content-type": "application/x-www-form-urlencoded"} if form else {})}
    return http(base, "POST" if form else "GET", path, form and urllib.parse.urlencode(form).encode(), h)


def look(path, seen="", base=BASE):
    status, headers, body = page(path + ("?seen=" + urllib.parse.quote(seen) if seen else ""), base)
    return status, headers.get("x-seen"), body


def report(left, at=1, base=BASE, machine=MACHINE):
    api("POST", "sessions", {"machine": {"id": machine, "name": "Laptop"}, "sessions": [], "ended": [], "usage": [{"account": "Main", "at": at, "limits": [{"kind": "week", "left": left, "resets": 2e12}]}]}, base=base)


def upgrade(base, path, headers):
    """(status, socket, what came after the head), by hand: urllib cannot speak WebSocket."""
    u = urllib.parse.urlparse(base)
    s = socket.create_connection((u.hostname, u.port), timeout=10)
    key = base64.b64encode(os.urandom(16)).decode()
    head = {"Host": u.netloc, "Upgrade": "websocket", "Connection": "Upgrade", "Sec-WebSocket-Version": "13", "Sec-WebSocket-Key": key, **headers}
    s.sendall((f"GET {path} HTTP/1.1\r\n" + "".join(f"{k}: {v}\r\n" for k, v in head.items()) + "\r\n").encode())
    got = b""
    while b"\r\n\r\n" not in got and (more := s.recv(4096)): got += more
    first, _, rest = got.partition(b"\r\n\r\n")
    return int(first.split()[1]), s, rest


def send(s, text):
    mask = os.urandom(4)
    s.sendall(bytes([0x81, 0x80 | len(text)]) + mask + bytes(b ^ mask[n % 4] for n, b in enumerate(text)))


def hears(s, word, seconds=5):
    s.settimeout(.2)
    got, end = b"", time.time() + seconds
    while time.time() < end and word not in got:
        try: got += s.recv(4096) or b"-"
        except socket.timeout: pass
    return word in got


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


# A board of our own, with a counter around it (counted.js), a way to move its stored times back and a way to be out of Cloudflare's limit.
def own_board():
    folder = tempfile.mkdtemp(prefix="board-bell-")
    (Path(folder) / "own.js").write_text("""import counted, { Board as Counted } from %s;
export class Board extends Counted { age(ms) { this.sql.exec("UPDATE alive SET at = at - ?", ms); this.sql.exec("UPDATE machines SET at = at - ?", ms); } }
const full = () => new Proxy({}, { get: (_, k) => (k === "then" ? undefined : () => { throw new Error("Exceeded allowed rows read in Durable Objects free tier."); }) });
export default { async fetch(request, env, ctx) {
  const url = new URL(request.url);
  if (url.pathname === "/age") { await env.BOARD.get(env.BOARD.idFromName("main")).age(Number(url.searchParams.get("ms"))); return new Response("ok"); }
  if (request.headers.get("x-test-full")) return counted.fetch(request, { ...env, BOARD: { idFromName: () => 0, get: full } }, ctx);
  return counted.fetch(request, env, ctx);
} };
""" % json.dumps(str(ROOT / "test/counted.js")))
    port = free_port()
    with open(Path(folder) / "log", "w") as out:
        p = subprocess.Popen(["npx", "wrangler", "dev", str(Path(folder) / "own.js"), "-c", str(ROOT / CONFIG), "--port", str(port), "--inspector-port", str(free_port()),
                              "--persist-to", folder + "/data", "--var", "TIMEZONE:Europe/London"], cwd=ROOT, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT, start_new_session=True)

    def stop():
        for sig in (signal.SIGTERM, signal.SIGKILL):
            try: os.killpg(p.pid, sig)
            except (ProcessLookupError, PermissionError): break
            time.sleep(.7)
        shutil.rmtree(folder, ignore_errors=True)
    atexit.register(stop)
    base, end = f"http://localhost:{port}", time.time() + 60
    while True:
        try:
            http(base, "GET", "/")
            return base
        except OSError:
            if time.time() > end or p.poll() is not None: raise RuntimeError("the second board did not start")
            time.sleep(.3)


class Line:
    """A TCP line in front of a board that the test can cut."""
    def __init__(self, base):
        self.to, self.open = urllib.parse.urlparse(base).port, []
        self.server = socket.create_server(("127.0.0.1", 0))
        self.url = f"http://127.0.0.1:{self.server.getsockname()[1]}"
        threading.Thread(target=self.take, daemon=True).start()

    def take(self):
        while True:
            a, _ = self.server.accept()
            b = socket.create_connection(("localhost", self.to))
            self.open += [a, b]
            for x, y in ((a, b), (b, a)): threading.Thread(target=self.copy, args=(x, y), daemon=True).start()

    def copy(self, x, y):
        try:
            while data := x.recv(65536): y.sendall(data)
        except OSError: pass
        for s in (x, y):
            try: s.shutdown(socket.SHUT_RDWR)
            except OSError: pass

    def cut(self):
        for s in self.open:
            try: s.shutdown(socket.SHUT_RDWR)
            except OSError: pass
        self.open.clear()


def until(ok, seconds):
    end = time.time() + seconds
    while not ok() and time.time() < end: time.sleep(.05)
    return ok()


def python_bell(base):
    """bin/board.py's Bell, as the assistant and "review wait" use it."""
    line, errors = Line(base), []
    os.environ["REVIEW_BOARD_URL"] = line.url
    sys.path.insert(0, str(ROOT / "bin")); sys.dont_write_bytecode = True
    import board
    threading.excepthook = lambda a: errors.append(a.exc_type.__name__)
    api("PUT", "items/ring-1", {"state": "review", "title": "Ring", "project": "Garden"}, base=base)
    bell = board.Bell("wait")
    check("Python bell: it connects, and says to look", until(lambda: bell.on, 5) and bell.wait(1))
    check("Python bell: quiet while nothing happens", not bell.wait(1))
    page("/t/ring-1/answer", base, {"version": api("GET", "items/ring-1", base=base)["version"], "note": "Yes please", "choice": ""})
    check("Python bell: it rings for an answer", bell.wait(5))
    line.cut()
    check("Python bell: it notices a closed line", bell.wait(5) and until(lambda: not bell.on, 2), bell.on)
    check("Python bell: and connects again", until(lambda: bell.on, 12) and bell.wait(1))

    class No(BaseHTTPRequestHandler):
        hits = 0
        def log_message(self, *a): pass
        def do_GET(self):
            No.hits += 1
            self.send_response(404); self.send_header("Content-Length", "0"); self.end_headers()
    old = ThreadingHTTPServer(("127.0.0.1", 0), No)
    threading.Thread(target=old.serve_forever, daemon=True).start()
    board.BASE = f"http://127.0.0.1:{old.server_port}"
    deaf = board.Bell("wait")
    check("Python bell: a board without one leaves it off, with no error", until(lambda: No.hits, 5) and not deaf.wait(1) and not deaf.on and not errors, (No.hits, deaf.on, errors))
    old.shutdown(); line.cut()
    api("DELETE", "items/ring-1", base=base)  # its answer would turn visible to sessions halfway through the next checks


def hibernation(base):
    words = 'Ünïcode "quoted" \\ back नमस्ते दुनिया 漢字かな Привет مرحبا 👩‍👩‍👧 🎉\n'
    for n in range(30):
        api("PUT", f"items/big-{n}", {"state": ("review", "building", "queued", "done")[n % 4], "project": "Garden 🌱", "title": f"Big {n} {words[:40]}",
                                      "summary": words, "body": words * (76_000 // len(words.encode())), "options": ["हाँ", "いいえ"]}, base=base)
    for n in range(10): api("PUT", f"items/small-{n}", {"state": "queued", "project": "Garden", "title": f"Small {n}"}, base=base)
    for n in (1, 2): api("PUT", f"items/big-1/files/{n}.png", raw=PNG, base=base)
    report(50, base=base)
    page("/chat", base, {"text": "Where are we?", "cid": "cid-hibernate-1"})
    api("POST", "messages", {"text": "Nearly there 🎉", "upto": 0}, base=base)
    api("POST", "agent", {"busy": "Pruning the roses 🌹", "machine": MACHINE}, base=base)
    status, bell, _ = upgrade(base, "/bell", {"Origin": base, "Cookie": "board=" + COOKIE})
    size = lambda items: sum(len(i["body"].encode()) for i in items)
    state = lambda: (api("GET", "items", base=base), json.loads(page("/push/next", base)[2]))
    count = lambda: json.loads(http(base, "GET", "/count")[2])
    before = state()
    check("over 2 MB of text is on the board", size(before[0]) > 2_000_000, size(before[0]))
    check("before: files, an unread reply for the popup", next(i for i in before[0] if i["id"] == "big-1")["files"] == ["1.png", "2.png"] and any(p["tag"] == "chat" for p in before[1]["show"]))
    for turn, how in ((1, "read in full"), (2, "read from the copy")):
        was = count()
        time.sleep(13)
        after = state()
        now = count()
        check(f"sleep {turn}: the board was dropped from memory", now["wakes"] > was["wakes"], (was["wakes"], now["wakes"]))
        check(f"sleep {turn} ({how}): every task, its files and every byte of text are the same", json.dumps(after[0]) == json.dumps(before[0]),
              [i["id"] for i, j in zip(after[0], before[0]) if i != j][:5] or (len(after[0]), len(before[0])))
        check(f"sleep {turn}: the popup has the same questions, count and unread reply", after[1] == before[1], (after[1]["count"], before[1]["count"]))
    time.sleep(13)
    was = count(); api("GET", "items", base=base); now = count()
    check("waking reads a few rows, not one for each of 40 tasks", now["wakes"] > was["wakes"] and now["read"] - was["read"] < 30, now["read"] - was["read"])
    _, _, log = look("/chat/log", base=base)
    check("the busy text is the same", "Pruning the roses 🌹" in log.decode())
    check("the laptop is still online", "laptop is offline" not in log.decode())
    for path in ("/marks", "/chat/log"):
        _, seen, _ = look(path, base=base)
        was = count(); got = look(path, seen, base); now = count()
        check(f"{path} with nothing new: 204 from one call that reads at most 5 rows", got[0] == 204 and now["calls"] - was["calls"] == 1 and now["read"] - was["read"] <= 5, (got[0], now["calls"] - was["calls"], now["read"] - was["read"]))
    api("PUT", "items/small-0", {"summary": "after the sleep"}, base=base)
    check("a line opened before the sleep still rings after it", status == 101 and hears(bell, b"new"), status)
    bell.close()

    # A laptop's line: the stored times are moved back, as if 100 seconds had passed.
    status, line, _ = upgrade(base, "/api/bell?for=agent&machine=" + MACHINE, {"Authorization": "Bearer " + PUB})
    send(line, b"ping")
    check("the laptop's line opens and answers a ping", status == 101 and hears(line, b"pong"), status)
    http(base, "GET", "/age?ms=100000")
    _, seen, log = look("/chat/log", base=base)
    check("with its line open a quiet laptop stays online", "laptop is offline" not in log.decode())
    line.close(); time.sleep(.5)
    http(base, "GET", "/age?ms=100000")
    got = look("/chat/log", seen, base)
    check("line closed and no call for 100 seconds: Chat says offline", got[0] == 200 and "laptop is offline" in got[2].decode(), got[0])

    status, headers, body = http(base, "GET", "/", headers={"x-test-full": "1", "cookie": "board=" + COOKIE})
    midnight = int((time.time() // 86400 + 1) * 86400000)
    check("out of the limit: the board's own page says when it is back, on its time zone's clock today", status == 503 and headers.get("x-back") == str(midnight) and
          "paused until " + subprocess.run(["node", "-e", f"process.stdout.write(new Date({midnight}).toLocaleTimeString('en-GB',{{hour:'2-digit',minute:'2-digit',timeZone:'Europe/London'}}))"], capture_output=True, text=True).stdout in body.decode(),
          (status, headers.get("x-back"), re.findall(r"paused until [0-9:]+", body.decode())[:1]))


def aside():
    try:
        base = own_board()
        python_bell(base)
        hibernation(base)
    except Exception as e:
        check("the checks on the second board ran to the end", False, f"{type(e).__name__}: {e}")


def sign_in():
    cookie, key, here = {"Cookie": "board=" + COOKIE}, {"Authorization": "Bearer " + PUB}, {"Origin": BASE}
    for name, path, headers in (("no cookie", "/bell", here), ("a wrong Origin", "/bell", {**cookie, "Origin": "https://example.com"}), ("no Origin", "/bell", cookie),
                                ("the publish key on /bell", "/bell", {**key, **here}), ("the cookie on /api/bell", "/api/bell?for=wait", {**cookie, **here}), ("the cookie on the laptop's line", "/api/bell?for=agent&machine=" + MACHINE, cookie)):
        status, s, _ = upgrade(BASE, path, headers); s.close()
        check(f"{name}: no socket", status in (401, 403), status)
    for name, path, headers in (("a signed-in page", "/bell", {**cookie, **here}), ("a waiting session", "/api/bell?for=wait", key), ("the laptop", "/api/bell?for=agent&machine=" + MACHINE, key)):
        status, s, _ = upgrade(BASE, path, headers); s.close()
        check(f"{name} gets one (101)", status == 101, status)


def looks():
    report(80)
    api("PUT", "items/look-0", {"state": "queued", "title": "Look 0", "project": "Garden"})
    changes = (("a task saved", lambda: api("PUT", "items/look-1", {"state": "queued", "title": "Look 1", "project": "Garden"})),
               ("a file added", lambda: api("PUT", "items/look-1/files/a.png", raw=PNG)),
               ("a task removed", lambda: api("DELETE", "items/look-1")),
               ("a message", lambda: api("POST", "messages", {"text": "Look at this", "upto": 0})),
               ("the busy text changed", lambda: api("POST", "agent", {"busy": "Digging", "machine": MACHINE})),
               ("another usage number", lambda: report(79)))
    for path in ("/marks", "/chat/log"):
        status, seen, _ = look(path)
        got = look(path, seen)
        check(f"{path}: 200 with x-seen, then 204 with no body", status == 200 and seen and got[0] == 204 and got[2] == b"" and got[1] == seen, (status, got[0]))
        if path == "/chat/log": api("POST", "agent", {"busy": "", "machine": MACHINE}); report(80); seen = look(path)[1]
        for name, change in changes:
            change()
            status, new, _ = look(path, seen)
            again = look(path, new)[0]
            check(f"{path}: 200 again after {name}, then 204", status == 200 and new != seen and again == 204, (status, again))
            seen = new
        report(79, at=2)
        check(f"{path}: a usage reading with only a newer time is nothing new", look(path, seen)[0] == 204)


class Tab:
    """A signed-in page that knows its requests, its sockets and whether it is hidden."""
    def __init__(self, browser, path, socketless=False, clock=False):
        c = browser.new_context(viewport={"width": 390, "height": 760}, service_workers="block")
        c.add_cookies([{"name": "board", "value": COOKIE, "url": BASE}])
        c.add_init_script("""window.__hidden = false; Object.defineProperty(document, "visibilityState", { get: () => (window.__hidden ? "hidden" : "visible") });"""
                          + ("window.WebSocket = undefined;" if socketless else ""))
        self.g, self.requests, self.sockets, self.errors = c.new_page(), [], [], []
        self.g.on("request", lambda r: self.requests.append(urllib.parse.urlparse(r.url).path))
        self.g.on("websocket", lambda s: self.sockets.append(s))
        self.g.on("pageerror", lambda e: self.errors.append(str(e)))
        if clock: self.g.clock.install()
        self.g.goto(BASE + path)

    def hide(self, hidden=True):
        self.g.evaluate("h => { window.__hidden = h; document.dispatchEvent(new Event('visibilitychange')); }", hidden)

    def shows(self, text, ms):
        try: self.g.get_by_text(text).first.wait_for(timeout=ms); return True
        except Exception: return False


def browser():
    with sync_playwright() as p:
        exe = os.environ.get("CHROME_BIN")
        b = p.chromium.launch(**({"executable_path": exe} if exe else {"channel": "chromium-headless-shell"}))

        http(BASE, "POST", "/start", body=b"do=skip", headers={"cookie": "board=" + COOKIE, "origin": BASE})  # a new board asks what you are working on first
        # The empty home page, one left alone and one with half a message in its box.
        idle, typing = Tab(b, "/"), Tab(b, "/")
        typing.g.locator(".talk textarea").fill("Half a thought")
        for t in (idle, typing): t.g.evaluate("window.still = true")
        idle.g.wait_for_timeout(1500)
        api("PUT", "items/home-1", {"state": "review", "title": "Which soil for the new beds?", "project": "Garden", "options": ["Loam", "Sand"]})
        start = time.time()
        check("the empty home page shows a new question within 15 s, with no push", idle.shows("Which soil for the new beds?", 15000), time.time() - start)
        typing.g.wait_for_timeout(max(0, 14000 - (time.time() - start) * 1000))
        check("it does not reload while someone types, and the words stay", typing.g.evaluate("window.still === true") and typing.g.input_value(".talk textarea") == "Half a thought")
        typing.g.locator(".talk textarea").fill(""); typing.g.evaluate("document.activeElement.blur()")
        check("once the box is empty it shows the question", typing.shows("Which soil for the new beds?", 13000))
        typing.g.context.close()

        # The command that waits, and an answer tapped on the page.
        out = queue.Queue()
        waits = subprocess.Popen([sys.executable, str(ROOT / "bin/review"), "wait", "home-1", "--timeout", "60"], env={**os.environ, "REVIEW_BOARD_URL": BASE}, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        threading.Thread(target=lambda: out.put(waits.communicate()[0]), daemon=True).start()
        idle.g.wait_for_timeout(2000)
        start = time.time(); idle.g.get_by_role("button", name="Loam").click()
        try: said = out.get(timeout=20)
        except queue.Empty: said = ""; waits.kill()
        took = time.time() - start
        check("review wait prints an answer given on the page within 15 s", '"choice": "Loam"' in said and took <= 15, (round(took, 1), said[-200:]))
        idle.g.context.close()
        api("DELETE", "items/home-1")

        chat = Tab(b, "/chat")
        chat.g.wait_for_timeout(1500)
        n = len(chat.requests); chat.g.wait_for_timeout(3000)
        check("an open Chat with a bell asks nothing while nothing happens", len(chat.sockets) == 1 and len(chat.requests) == n, (len(chat.sockets), chat.requests[n:]))
        start = time.time(); api("POST", "messages", {"text": "The hose is mended", "upto": 0})
        check("a message shows in an open Chat within 2 s", chat.shows("The hose is mended", 2000), time.time() - start)
        page("/chat", form={"text": "And the gate?", "cid": "cid-bell-gate-1"})
        chat.g.wait_for_timeout(1000)
        api("POST", "agent", {"busy": "Looking at the gate", "machine": MACHINE})
        check("a changed busy text too", chat.shows("Looking at the gate", 2000))

        chat.g.context.close()
        look_s = 0
        for name, path, socketless in (("Chat", "/chat", False), ("Chat without WebSocket", "/chat", True), ("the home page", "/", False)):
            t = Tab(b, path, socketless, clock=True)
            t.g.wait_for_timeout(1200)
            look_s = int(t.g.evaluate("document.documentElement.dataset.look"))
            t.hide(); t.g.wait_for_timeout(500)
            n = len(t.requests)
            api("POST", "messages", {"text": f"While {name} was hidden", "upto": 0})
            t.g.clock.run_for(15 * 60_000); t.g.wait_for_timeout(1000)
            check(f"{name}, hidden for 15 minutes: no request and no socket", len(t.requests) == n and all(s.is_closed() for s in t.sockets), (t.requests[n:], [s.is_closed() for s in t.sockets]))
            t.g.evaluate("window.still = true")
            t.hide(False); t.g.wait_for_timeout(1500)
            if path == "/chat":
                check(f"{name}, shown again: it looks at once", "/chat/log" in t.requests[n:] and t.shows(f"While {name} was hidden", 1000), t.requests[n:])
            else:
                check(f"{name}, shown again: it looks at once", "/" in t.requests[n:] or "/marks" in t.requests[n:], t.requests[n:])
            check(f"{name}: no script errors", not t.errors, t.errors)
            t.g.context.close()

        plain = Tab(b, "/chat", socketless=True)
        plain.g.wait_for_timeout(1000)
        start = time.time(); api("POST", "messages", {"text": "Heard without a bell", "upto": 0})
        check(f"without WebSocket a message still arrives within data-look ({look_s} s) plus 3", plain.shows("Heard without a bell", (look_s + 3) * 1000) and not plain.sockets, time.time() - start)
        b.close()


thread = threading.Thread(target=aside, daemon=True)
thread.start()
sign_in()
browser()  # first, while the home page is still empty
looks()
thread.join(120)
check("the checks on the second board finished in time", not thread.is_alive())
print("FAILED" if fails else "ALL PASS", fails)
sys.exit(bool(fails))
