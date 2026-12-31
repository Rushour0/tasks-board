"""The receiver of the totals: what it takes and refuses, one row per day, delete, the limits, its private page, and that it keeps no address
and no header. Starts its own local receiver on PORT (8190) and stops it again. All numbers are made up.
Usage: python3 stats/test.py      or, also saving a picture of the page: uv run --with playwright==1.58.0 python stats/test.py FOLDER"""
import base64, glob, json, os, shutil, signal, sqlite3, subprocess, sys, tempfile, time, urllib.error, urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT, PORT, OUT = Path(__file__).resolve().parent.parent, int(os.environ.get("PORT", 8190)), sys.argv[1] if len(sys.argv) > 1 else None
BASE, KEY = f"http://localhost:{PORT}", "key-for-this-test-only"
S = json.loads((ROOT / "src/stats.json").read_text())
fails = 0


def check(name, ok, more=""):
    global fails
    fails += not ok
    print("ok  " if ok else "FAIL", name, "" if ok else str(more)[:900])


def ask(method, path, body=None, key=None, headers={}):
    h = dict(headers)
    if key: h["authorization"] = "Basic " + base64.b64encode(f"me:{key}".encode()).decode()
    q = urllib.request.Request(BASE + path, method=method, data=body, headers=h)
    try:
        with urllib.request.urlopen(q, timeout=20) as r: return r.status, r.headers, r.read().decode()
    except urllib.error.HTTPError as e: return e.code, e.headers, e.read().decode()


def send(body, **k): return ask("POST", "/v1", json.dumps(body).encode(), **k)[0]
now = datetime.now(timezone.utc).date()
ago = lambda n: (now - timedelta(days=n)).isoformat()
week = lambda n=7: (now - timedelta(days=n)).strftime("%G-W%V")
ident = lambda n: f"madeupboard{n:05d}".replace("0", "a").replace("1", "b").replace("8", "h").replace("9", "i")


def day(n, back, answers=31, **k):
    full = {"suggested": answers // 2, "own_words": 2, "changed": 1, "done": 4, "median_minutes": 3 + n % 5, "risk_low": 2, "risk_higher": 1} if answers >= 5 else {"done": 1}
    return {"kind": "day", "id": ident(n), "version": "1.4.0", "day": ago(back), "answers": answers, **full, **k}


def teach(n, **topics):
    return {"kind": "week", "id": ident(n), "version": "1.4.0", "week": week(), "rules": 6, "rules_undone": 1, "rules_twice": 0, "topics": topics}


def start(data, *more):
    log = open(Path(data) / "server.log", "a")
    p = subprocess.Popen(["npx", "wrangler", "dev", "-c", "stats/wrangler.jsonc", "--port", str(PORT), "--inspector-port", str(PORT + 1000), "--persist-to", data,
                          "--var", "KEY:" + KEY, "--var", "MINE:" + ident(90), "--var", "TEST:" + ident(91), *more], cwd=ROOT, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
    for _ in range(200):
        try: ask("GET", "/nothing"); return p
        except OSError: time.sleep(.3)
    stop(p)
    sys.exit("the receiver did not start, see " + log.name)


def stop(p):
    for sig in (signal.SIGTERM, signal.SIGKILL):
        try: os.killpg(p.pid, sig)
        except (ProcessLookupError, PermissionError): break
        time.sleep(.7)
    p.wait()


def stored(data):
    """Every row the receiver has, straight from its database files."""
    out = []
    for f in Path(data).rglob("*.sqlite"):
        if f.name == "metadata.sqlite": continue
        with sqlite3.connect(f) as c:
            names = [n for (n,) in c.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE '\\_%' ESCAPE '\\'")]
            out += [(n, row) for n in names if n in ("boards", "totals") for row in c.execute(f"SELECT * FROM {n}")]
    return out


try:
    ask("GET", "/")
    sys.exit(f"port {PORT} is already in use")
except OSError:
    pass
data = tempfile.mkdtemp(prefix="board-stats-")
server = start(data)
try:
    good = day(1, 1)
    check("a good day and a good week are taken", send(good) == 200 and send(teach(1, shorter=2)) == 200)
    bad = {"an extra field": {**good, "name": "Sam"}, "a word for a number": {**good, "answers": "many"}, "a fraction": {**good, "done": 1.5}, "a negative number": {**good, "done": -1}, "too big": {**good, "done": 100001},
           "a bad id": {**good, "id": "Sam's board"}, "a bad version": {**good, "version": "new"}, "a day that is none": {**good, "day": "2027-02-31"}, "a day long ago": {**good, "day": ago(400)}, "a day to come": {**good, "day": ago(-30)},
           "another kind": {**good, "kind": "month"}, "an unknown topic": teach(1, garden=1), "a list": [good]}
    for name, body in bad.items():
        check(f"refused: {name}", send(body) == 400, send(body))
    check("refused: what is no JSON", ask("POST", "/v1", b"hello")[0] == 400)
    check("refused: more than 2 KB", ask("POST", "/v1", json.dumps({**good, "x": "a" * 2100}).encode())[0] == 413 and ask("POST", "/v1", b" " * 3000)[0] == 413)
    check("only these paths and methods", ask("GET", "/v1")[0] == 404 and ask("POST", "/", b"{}")[0] == 404 and ask("DELETE", "/v1/../x")[0] == 404)
    send(day(1, 1, answers=40))
    rows = [r for t, r in stored(data) if t == "totals" and r[0] == ident(1) and r[1] == "day"]
    check("a second one for the same day replaces the first", len(rows) == 1 and json.loads(rows[0][3])["answers"] == 40, rows)
    codes = [send(day(2, 1)) for _ in range(22)]
    check("20 posts a day for one id, then no more; others go on", codes == [200] * 20 + [429] * 2 and send(day(3, 1)) == 200, codes)
    extra = {"user-agent": "Mozilla/5.0 Sam", "x-forwarded-for": "203.0.113.9", "cf-connecting-ip": "203.0.113.9", "cf-worker": "board.example.com", "cookie": "secret=1", "referer": "https://board.example.com/"}
    check("a post with an address and headers is taken", send(day(4, 1), headers=extra) == 200)
    kept = json.dumps(stored(data), default=str)
    check("and none of them is kept anywhere", not any(x in kept for x in ("203.0.113.9", "board.example.com", "Mozilla", "secret=1")), kept[:600])
    check("delete forgets every row with the id", ask("DELETE", "/v1/" + ident(4))[0] == 200 and not [r for _, r in stored(data) if r[0] == ident(4)] and ask("DELETE", "/v1/" + ident(4))[0] == 200)
    for n in (1, 2, 3): ask("DELETE", "/v1/" + ident(n))

    # --- the private page, with made-up boards: 14 this week, 11 old enough for a week 4, 6 of them still answering then
    for n in range(1, 15):
        for back in (1, 3): send(day(n, back, answers=10 + n))
    for n in range(1, 12):
        send(day(n, 35, answers=9))
        if n <= 6: send(day(n, 35 - 23, answers=7))
    for n in range(1, 15):
        send(teach(n, **({"shorter": 3} if n <= 9 else {}), **({"plainer": 1} if n <= 6 else {}), **({"pictures": 1} if n <= 5 else {}), **({"order": 1} if n <= 4 else {}), other=0))
    send(day(90, 1, answers=500)); send(day(91, 1, answers=900))
    status, headers, _ = ask("GET", "/")
    check("the page asks for the key", status == 401 and "Basic" in headers["www-authenticate"] and ask("GET", "/", key="wrong")[0] == 401)
    status, headers, page = ask("GET", "/", key=KEY)
    tiles = [(a.split("</b>")[0], a.split("<small>")[1].split("</small>")[0]) for a in page.split("<b>")[1:]]
    check("boards active, the middle board's answers, week 4 as x of y, median minutes", status == 200 and tiles == [("14", "boards active this week"), ("35", "answers a week, the middle board"), ("6 of 11", "still answer in week 4"), ("5 min", "question to answer, middle board")], tiles)
    check("a topic shows only when 5 boards have it", all(x in page for x in ("Shorter answers</span>", "9 of 14", "Plainer words", "Pictures first")) and "Order of work" not in page and ">Other<" not in page, page[-1500:])
    check("yours and test ids are counted apart", "Yours: 1 board, 500 answers" in page and "Test: 1 board, 900 answers" in page)
    check("versions, and that numbers can be made up", "1.4.0: 14 of 14" in page and "made-up numbers" in page and "noindex" in headers["x-robots-tag"])
    if OUT:
        from playwright.sync_api import sync_playwright
        exe = os.environ.get("CHROME_BIN") or next((f for f in glob.glob(os.path.expanduser("~/Library/Caches/ms-playwright/chromium_headless_shell-1208/*/*")) if f.endswith(("chrome-headless-shell", "headless_shell"))), None)
        with sync_playwright() as p:
            b = p.chromium.launch(executable_path=exe)
            for name, w, h in (("receiver-page-1440", 1440, 900), ("receiver-page-320", 320, 568)):
                c = b.new_context(viewport={"width": w, "height": h}, color_scheme="dark", http_credentials={"username": "me", "password": KEY})
                g = c.new_page(); g.goto(BASE + "/")
                check(f"{w}: nothing sideways", g.evaluate("document.documentElement.scrollWidth - innerWidth") <= 0)
                g.screenshot(path=f"{OUT}/{name}.png", full_page=True); c.close()
            b.close()
    log = (Path(data) / "server.log").read_text()
    check("its own output names no address and no header", "203.0.113.9" not in log and "board.example.com" not in log)
    stop(server)
    server = start(data, "--var", "PER_MINUTE:5")
    codes = [send(day(20 + n, 1)) for n in range(9)]
    check("a limit per minute for everybody together", codes.count(429) >= 3 and codes[0] == 200, codes)
finally:
    stop(server)
    shutil.rmtree(data, ignore_errors=True)
print("FAILED" if fails else "ALL PASS", fails)
sys.exit(bool(fails))
