"""User stats on the pages: the notice on Home, "Your numbers", what is sent, delete, the picture to share, and the row on Tasks.
Needs an empty local board started with --var STATS_TEST:1 --var TIMEZONE:Asia/Kolkata. Nothing is sent: no receiver is reached.
Usage: python3 test/all.py stats_page      or: BASE=http://localhost:8799 uv run --with playwright==1.58.0 python test/stats_page.py [screenshot folder]"""
import base64, glob, hashlib, hmac, json, os, re, sys, threading, urllib.error, urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
from datetime import datetime, timedelta, timezone
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE, CONF, OUT = os.environ.get("BASE", "http://localhost:8799"), Path.home() / ".config/review-board", sys.argv[1] if len(sys.argv) > 1 else os.environ.get("SHOTS")
assert "localhost" in BASE, "local board only"
PUB = (CONF / "publish.key").read_text().strip()
COOKIE = hmac.new((CONF / "view.key").read_text().strip().encode(), b"tasks-board-session-v1", hashlib.sha256).hexdigest()
exe = os.environ.get("CHROME_BIN") or next((f for f in glob.glob(os.path.expanduser("~/Library/Caches/ms-playwright/chromium_headless_shell-1208/*/*")) if f.endswith(("chrome-headless-shell", "headless_shell"))), None)
NOWHERE = "http://127.0.0.1:9"  # an address the notice needs, where nothing listens
IST = timezone(timedelta(hours=5, minutes=30))
fails = 0


def check(name, ok, more=""):
    global fails
    fails += not ok
    print("ok  " if ok else "FAIL", name, "" if ok else str(more)[:900])


def http(path, method="GET", body=None, **headers):
    q = urllib.request.Request(BASE + path, method=method, data=body, headers=headers)
    try:
        with urllib.request.urlopen(q, timeout=20) as r: return r.status, r.read().decode()
    except urllib.error.HTTPError as e: return e.code, e.read().decode()


def api(method, path, d=None):
    status, body = http("/api/" + path, method, d if d is None else json.dumps(d).encode(), authorization="Bearer " + PUB)
    return json.loads(body) if status == 200 else status


def board(**d): return api("POST", "stats-test", d)
def rows(): return board()["rows"]
def page(path, **headers): return http(path, cookie="board=" + COOKIE, **headers)[1]


# Last week's counts, made up: 42 answers, 31 with the suggestion, half within 4 minutes, 57 finished.
def made_up():
    today = datetime.now(IST).date()
    answers = [[n, "suggested" if n < 31 else "own" if n < 37 else "changed", 2 + n % 5, "low"] for n in range(42)]
    return {f"d:{today - timedelta(days=k)}": {"a": answers[k::7], "done": 9 if k == 0 else 8} for k in range(7)}


def learned():
    week = datetime.now(IST).strftime("%G-W%V")
    api("PUT", "learned", {"rules": [], "totals": {"rules": 9, "topics": {"shorter": 4, "pictures": 3, "other": 2}, "weeks": {week: [1, 2]}}})


api("PUT", "items/a", {"state": "queued", "title": "A task", "project": "Garden"})  # a board that had work before
html, sent = page("/numbers"), page("/numbers?sent")
check("with no address: Your numbers works, and says nothing about sending", "<h1>Your numbers</h1>" in html and "questions answered" in html and not any(x in html for x in ("Send totals", "What is sent", "Delete what was sent", "developer")) and "<h1>What is sent</h1>" not in sent)
check("and Home has no notice", "Totals for the developer" not in page("/") and "shown" not in rows())
check("and Tasks has the way there", 'href="/numbers"' in page("/all"))

board(set={"STATS_URL": NOWHERE}, rows=made_up())
learned()
html = page("/", **{"sec-purpose": "prefetch;prerender"})
check("a page the browser loads ahead shows the notice and does not count as shown", "Totals for the developer" in html and "shown" not in rows())
html = page("/numbers")
check("the pages besides Home do not count as shown either", "Starts a day after you saw the notice on Home" in html and "shown" not in rows())
check("the numbers of the last 7 days", all(x in html for x in ("<b>42</b><small>questions answered", "<b>4 min</b><small>half were answered faster", "<b>74%</b><small>took the suggestion", "<b>57</b><small>tasks finished")), re.findall(r"<b>[^<]*</b><small>[^<]*", html))

# --- the developer's own board: what all boards together say. It never shows more than names from the code, numbers and versions.
odd = True
class Other(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        ok = self.headers.get("authorization") == "Basic " + base64.b64encode(b"board:a-made-up-key").decode() and self.headers.get("accept") == "application/json"
        b = json.dumps({"active": 14, "answers": 35, "fourth": 6, "of": 11, "minutes": 5, "told": 14, "topics": [["shorter", 9], ["plainer", 6], ["pictures", 5], *([["<b>x", "<i>7"]] if odd else [])], "versions": [["1.5.0<script>" if odd else "1.5.0", 14]], "marked": [["MINE", 1, 42]]}).encode()
        self.send_response(200 if ok else 401); self.send_header("content-length", str(len(b) if ok else 0)); self.end_headers()
        if ok: self.wfile.write(b)
other = HTTPServer(("127.0.0.1", 0), Other); threading.Thread(target=other.serve_forever, daemon=True).start()
check("All boards: when the other end is down the page says so", "The other end did not answer" in page("/numbers?all"))
board(set={"STATS_URL": f"http://127.0.0.1:{other.server_port}"})
html = page("/numbers?all")
check("All boards: the numbers are there", 'href="/numbers?all"' in page("/numbers") and all(x in html for x in ("<b>14</b><small>boards active this week", "<b>6 of 11</b>", "Shorter answers</span>", "9 of 14", "Yours: 1 board, 42 answers")), html[-1500:])
check("and nothing else that comes in", not any(x in html for x in ("<b>x", "<i>7", "<script>\"", "1.5.0<script")), html[-1500:])
check("nobody sees it without signing in", http("/numbers?all")[0] == 401)

with sync_playwright() as p:
    b = p.chromium.launch(executable_path=exe)
    def phone(w=390, h=844, scheme="dark", js=True):
        c = b.new_context(reduced_motion="reduce", viewport={"width": w, "height": h}, has_touch=w < 700, is_mobile=w < 700, color_scheme=scheme, java_script_enabled=js, service_workers="block", accept_downloads=True)
        c.add_cookies([{"name": "board", "value": COOKIE, "url": BASE}, {"name": "layout", "value": "list", "url": BASE}]); g = c.new_page(); g.errs = []; g.on("pageerror", lambda e: g.errs.append(str(e))); return g
    def shot(g, name):
        if OUT: g.screenshot(path=f"{OUT}/{name}.png")
    WIDE = "document.documentElement.scrollWidth - innerWidth"
    SMALL = "[...document.querySelectorAll('main :is(button, a, summary), .learn a')].filter((e) => e.checkVisibility() && !e.closest('details:not([open]) > :not(summary)')).map((e) => [e.textContent.trim().slice(0, 20), e.getBoundingClientRect()]).filter(([, r]) => r.height < 43.5 || r.width < 43.5).map(([t, r]) => [t, r.width, r.height])"
    odd = False
    for w, h, scheme in ((320, 568, "light"), (390, 844, "dark"), (390, 844, "light"), (1440, 900, "dark")):
        g = phone(w, h, scheme); g.goto(BASE + "/numbers"); g.get_by_text("All boards").click(); g.wait_for_url("**/numbers?all")
        check(f"{w} {scheme}, All boards: opens from Your numbers, nothing sideways, everything can be tapped", g.evaluate(WIDE) <= 0 and not g.evaluate(SMALL) and not g.errs, (g.evaluate(WIDE), g.evaluate(SMALL), g.errs))
        bars = g.evaluate("[...document.querySelectorAll('.tbar i')].map((e) => e.getBoundingClientRect()).map((r) => [Math.round(r.width), Math.round(r.height)])")
        check(f"{w} {scheme}, All boards: three bars, the longest first", len(bars) == 3 and bars[0][0] > bars[1][0] > bars[2][0] > 10 and all(h == 10 for _, h in bars), bars)
        shot(g, f"all-{w}-{scheme}"); g.context.close()
    board(set={"STATS_URL": NOWHERE})
    for w, h in ((320, 568), (390, 844), (1440, 900)):
        for scheme in ("dark", "light"):
            g = phone(w, h, scheme); at = f"{w} {scheme}"
            g.goto(BASE + "/"); g.wait_for_timeout(300)
            card = g.locator("#totals"); box = card.bounding_box(); bar = g.locator(".tabbar").bounding_box()
            bottom = bar["y"] if w < 700 else h
            check(f"{at}, notice: all of it in view, nothing sideways", box["y"] >= 0 and box["y"] + box["height"] <= bottom and g.evaluate(WIDE) <= 0 and g.evaluate("scrollY") == 0 and g.evaluate("document.documentElement.scrollHeight - innerHeight") <= 0 and not g.evaluate(SMALL) and not g.errs, (box, bottom, g.evaluate(SMALL), g.errs))
            shot(g, f"notice-home-{w}" if scheme == ("dark" if w == 390 else "light") else f"notice-home-{w}-{scheme}")
            g.goto(BASE + "/numbers"); g.wait_for_timeout(300)
            check(f"{at}, Your numbers: nothing sideways, everything can be tapped", g.evaluate(WIDE) <= 0 and not g.evaluate(SMALL) and not g.errs, (g.evaluate(WIDE), g.evaluate(SMALL), g.errs))
            shot(g, f"numbers-{w}-{scheme}")
            g.locator(".more-totals summary").nth(0).click(); g.locator(".more-totals summary").nth(1).click()
            check(f"{at}, both parts open: nothing sideways, everything can be tapped", g.evaluate(WIDE) <= 0 and not g.evaluate(SMALL), (g.evaluate(WIDE), g.evaluate(SMALL)))
            g.goto(BASE + "/numbers?sent"); g.wait_for_timeout(200)
            check(f"{at}, What is sent: nothing sideways", g.evaluate(WIDE) <= 0 and g.locator("pre").count() == 2)
            shot(g, f"sent-{w}-{scheme}")
            g.goto(BASE + "/all"); g.wait_for_timeout(200)
            row = g.locator(".learn a[href='/numbers']")
            check(f"{at}, Tasks: the row under Auto learning", row.inner_text().strip() == "Your numbers" and g.evaluate("[...document.querySelectorAll('.learn a')].map((e) => e.getAttribute('href'))") == ["/learned", "/numbers"] and g.evaluate(WIDE) <= 0)
            g.context.close()

    shown = rows()["shown"]
    for js in (True, False):
        board(set={"STATS_URL": NOWHERE}, rows={"ok": False}); kind = "with scripts" if js else "without scripts"
        g = phone(js=js); g.goto(BASE + "/")
        words = g.locator("#totals").inner_text()
        date = re.search(r"First time: (\w+ \d+ \w+)\.", words)
        first = datetime.fromtimestamp(rows()["next"] / 1000, IST)
        check(f"{kind}: the notice says what goes, what never does and the first day", "Once a day this board sends its developer totals" in words and "Never names, your words or projects." in words and date and date[1] == first.strftime("%A %-d %B") and first.timestamp() * 1000 - shown >= 86_400_000, words)
        g.get_by_text("See exactly what is sent").click(); g.wait_for_url("**/numbers?sent")
        bodies = [json.loads(x) for x in g.locator("pre").all_inner_texts()]
        check(f"{kind}: the link shows the two bodies themselves", [x["kind"] for x in bodies] == ["day", "week"] and bodies[0]["id"] == rows()["id"] and bodies[1]["rules"] == 9 and bodies[1]["topics"] == {"shorter": 4, "pictures": 3, "other": 2}, bodies)
        g.go_back(); g.get_by_role("button", name="OK").click(); g.wait_for_timeout(400)
        check(f"{kind}: OK puts the notice away, for good", g.url == BASE + "/" and not g.locator("#totals").count() and g.locator(".views").count() == 1 and rows()["shown"] == shown)
        g.goto(BASE + "/numbers"); switch = g.get_by_role("switch", name="Send totals")
        check(f"{kind}: the switch is on and says when", switch.get_attribute("aria-checked") == "true" and "Next: " in g.locator(".totals-on").inner_text(), g.locator(".totals-on").inner_text())
        switch.click(); g.wait_for_timeout(400)
        check(f"{kind}: off", switch.get_attribute("aria-checked") == "false" and rows()["off"] and "Off" in g.locator(".totals-on").inner_text())
        switch.click(); g.wait_for_timeout(400)
        check(f"{kind}: on again, and the notice comes back to Home first", switch.get_attribute("aria-checked") == "true" and "off" not in rows() and "shown" not in rows())
        g.goto(BASE + "/"); g.get_by_role("button", name="Turn it off").click(); g.wait_for_timeout(400)
        check(f"{kind}: Turn it off on the notice", g.url == BASE + "/" and not g.locator("#totals").count() and rows()["off"] and "shown" not in rows())
        g.goto(BASE + "/numbers"); g.get_by_role("switch").click(); g.goto(BASE + "/"); g.wait_for_timeout(300); shown = rows()["shown"]
        g.goto(BASE + "/numbers"); g.get_by_text("Delete what was sent").click()
        check(f"{kind}: nothing to delete before anything was sent", g.get_by_text("Nothing has been sent from this board.").is_visible() and not g.get_by_role("button", name="Delete it").count())
        board(rows={"tried": True}); old = rows()["id"]; g.reload(); g.get_by_text("Delete what was sent").click(); g.get_by_role("button", name="Delete it").click(); g.wait_for_url("**/numbers?kept=1")
        check(f"{kind}: the other end is not there: it says nothing was deleted", "Nothing was deleted" in g.inner_text("main") and rows()["id"] == old)
        board(rows={"tried": False})
        g.goto(BASE + "/numbers"); share = g.locator("#share")
        if js:
            g.evaluate("navigator.canShare = () => true; navigator.share = async (d) => { window.shared = d.files.map((f) => [f.name, f.type]); }; 0")
            share.click(); g.wait_for_function("() => window.shared")
            check("where there is a share sheet the picture goes there", g.evaluate("shared") == [["my-numbers.png", "image/png"]], g.evaluate("shared"))
            g.evaluate("navigator.canShare = () => false; 0")
            with g.expect_download() as got: share.click()
            data = Path(got.value.path()).read_bytes()
            check("Share as a picture downloads a PNG of 1080 by 1080", got.value.suggested_filename == "my-numbers.png" and data[:8] == b"\x89PNG\r\n\x1a\n" and int.from_bytes(data[16:20], "big") == 1080 and len(data) > 10_000 and not g.errs, (len(data), g.errs))
            if OUT: (Path(OUT) / "share-picture.png").write_bytes(data)
        else:
            check("without scripts there is no button that would do nothing", not share.is_visible())
        g.context.close()
    api("PUT", "items/q", {"state": "review", "title": "Which bed first?", "project": "Garden", "options": ["The north one", "The south one"]})
    board(rows={"ok": False})
    check("a question that waits comes before the notice", "Totals for the developer" not in page("/") and "Which bed first?" in page("/"))
    board(set={"STATS": "off"})
    html = page("/numbers")
    check('"stats": false: no switch, and it says why', "Off in your settings" in html and 'role="switch"' not in html)
    b.close()

print("FAILED" if fails else "ALL PASS", fails)
sys.exit(bool(fails))
