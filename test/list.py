"""Tasks is one dense list: what needs you, what is worked on, what waits, what is done, then the sessions. Needs an empty local board.
Usage: BASE=http://localhost:8799 uv run --with playwright==1.58.0 python test/list.py   (OUT=<folder> keeps pictures)"""
import glob, hashlib, hmac, json, os, time, urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE, CONF, OUT = os.environ.get("BASE", "http://localhost:8799"), Path.home() / ".config/review-board", os.environ.get("OUT")
PUB = (CONF / "publish.key").read_text().strip()
COOKIE = hmac.new((CONF / "view.key").read_text().strip().encode(), b"tasks-board-session-v1", hashlib.sha256).hexdigest()
exe = [f for f in glob.glob(os.path.expanduser("~/Library/Caches/ms-playwright/chromium_headless_shell-1208/*/*")) if os.path.basename(f) in ("chrome-headless-shell", "headless_shell")][0]
fails, made = 0, []


def api(method, path, d=None):
    r = urllib.request.Request(BASE + "/api/" + path, method=method, data=d and json.dumps(d).encode(), headers={"authorization": "Bearer " + PUB})
    return json.loads(urllib.request.urlopen(r, timeout=20).read() or b"null")


def check(name, ok, more=""):
    global fails
    fails += not ok
    print("ok  " if ok else "FAIL", name, "" if ok else str(more)[:500])


def item(i, state, project="Garden", title=None, **k): made.append(i); api("PUT", "items/" + i, {"state": state, "project": project, "title": title or "Task " + i, "summary": "s", "silent": True, **k})


with sync_playwright() as p:
    b = p.chromium.launch(executable_path=exe)
    def page(w=390, h=844, scheme="dark", js=True):
        c = b.new_context(viewport={"width": w, "height": h}, has_touch=w < 700, is_mobile=w < 700, color_scheme=scheme, service_workers="block", java_script_enabled=js)
        c.add_cookies([{"name": "board", "value": COOKIE, "url": BASE}, {"name": "layout", "value": "list", "url": BASE}]); g = c.new_page(); g.errs = []; g.on("pageerror", lambda e: g.errs.append(str(e))); return g
    def go(g, path="/all"): g.goto("about:blank"); g.goto(BASE + path); g.wait_for_timeout(300)
    heads = lambda g: g.locator(".gh h2").evaluate_all("l => l.map((h) => [h.firstChild.textContent, h.querySelector('b').textContent])")
    try:
        item("q1", "review", options=["Yes", "No"], title="Round the amounts to whole numbers on every monthly page?"); item("y", "building", yes="Put it live")
        item("w1", "building", "Photo app", session="A"); item("s1", "building"); item("n1", "queued"); item("h1", "queued", wait="hold"); item("s2", "queued", wait="Sam"); item("s3", "queued", wait="Kim", reply=None)  # s3: a wait from before replies
        for k in range(300): item(f"d{k}", "done", "Photo app" if k % 2 else "Garden")
        api("POST", "sessions", {"machine": {"id": "testmachine1", "name": "Laptop"}, "ended": [{"name": "Old one", "started": 1, "ended": int(time.time() * 1000) - 60_000}],
            "sessions": [{"name": "A", "project": "Photo app", "busy": True, "account": "work", "started": int(time.time() * 1000) - 60_000, "chat": "session_01A"}]})
        for w, h, scheme in ((320, 568, "light"), (390, 844, "dark"), (1280, 800, "light"), (1280, 800, "dark")):
            g = page(w, h, scheme); go(g); name = f"{w} {scheme}"
            check(f"{name}: the groups in order, with their numbers", heads(g) == [["Needs you", "2"], ["Waiting for others", "1"], ["Working", "1"], ["Waiting", "2"], ["Done today", "300"], ["Sessions", "2 open"]], heads(g))
            check(f"{name}: one column, nothing goes sideways", g.evaluate("document.documentElement.scrollWidth <= innerWidth && new Set([...document.querySelectorAll('.lane')].map((l) => Math.round(l.getBoundingClientRect().left))).size === 1"))
            rows = g.evaluate("[...document.querySelectorAll('.lane .card')].filter((c) => c.checkVisibility()).map((c) => [c.getAttribute('href').slice(3), c.getBoundingClientRect().height])")
            check(f"{name}: of the finished ones only four are drawn", [r[0] for r in rows] == ["q1", "s2", "w1", "s1", "n1", "d299", "d298", "d297", "d296"], [r[0] for r in rows])
            check(f"{name}: rows are 48 high, a question may take two lines", all(47.5 <= t <= (70 if i == "q1" else 49) for i, t in rows), rows)
            yes = g.locator(".lane.ask .yes").bounding_box(); check(f"{name}: the typed yes is on top, with its box", yes["y"] < g.locator(".card[href='/t/q1']").bounding_box()["y"] and g.locator(".lane.ask .yes .word").is_visible())
            r = g.locator(".card[href='/t/w1']"); check(f"{name}: a row says state and project to a screen reader", r.get_attribute("href") == "/t/w1" and "Working: " in r.text_content() and "Photo app" in r.text_content() and r.locator(".tag [aria-hidden]").inner_text() == "PA", r.inner_text())
            check(f"{name}: no boxes or lines around rows", g.evaluate("[...document.querySelectorAll('.lane .card')].every((c) => { const s = getComputedStyle(c); return s.borderTopWidth === '0px' && s.backgroundColor === 'rgba(0, 0, 0, 0)'; })") if w < 700 else True)
            if OUT: g.screenshot(path=f"{OUT}/list-{w}-{scheme}.png")
            g.evaluate("scrollTo(0, document.querySelector('#lane0').getBoundingClientRect().top + scrollY + 30)"); g.wait_for_timeout(100); top = g.evaluate("[...document.querySelectorAll('.gh')].map((h) => Math.round(h.getBoundingClientRect().top))")
            check(f"{name}: a heading stays at the top while its rows pass", 0 in top, top)
            small = g.evaluate("[...document.querySelectorAll('.calm a, .calm summary, .calm button, .calm input')].filter((e) => e.checkVisibility() && !e.matches('.yes>a, [type=hidden]')).map((e) => [e.textContent.trim().slice(0, 20), e.getBoundingClientRect().height]).filter(([, h]) => h < 44)")
            check(f"{name}: everything to tap is at least 44 high", w > 700 or not small, small)
            check(f"{name}: no errors", not g.errs, g.errs); g.context.close()
        g = page(); go(g)
        g.locator(".lane.next summary").tap(); check("on hold and waiting for someone unfold, each row says why", "On hold" in g.locator(".card[href='/t/h1']").inner_text() and "Waits for Kim" in g.locator(".card[href='/t/s3']").inner_text() and g.locator(".card[href='/t/s3']").is_visible())
        g.locator(".lane.done summary", has_text="more").tap(); check("the rest of today unfolds", g.locator(".lane.done .card:visible").count() == 300)
        for k in range(12): item(f"more{k}", "queued")
        go(g); check("a long Waiting list shows eight rows and counts all", heads(g)[3] == ["Waiting", "14"] and g.locator(".lane.next .card:visible").count() == 8, (heads(g), g.locator(".lane.next .card:visible").count()))
        g.locator(".lane.next summary", has_text="6 more").tap(); check("one tap shows the rest", g.locator(".lane.next .card:visible").count() == 14)
        for k in range(12): api("DELETE", f"items/more{k}")
        m = page(); go(m, "/all?project=Garden")
        check("one project: its numbers, and no sessions", heads(m) == [["Needs you", "2"], ["Waiting for others", "1"], ["Working", "0"], ["Waiting", "2"], ["Done today", "150"]], heads(m))
        for n, what in ((1, "Working"), (2, "Waiting"), (3, "Done")):
            go(m, f"/all#lane{n}"); top = m.locator(f"#lane{n}").bounding_box()["y"]
            check(f"a link to {what} lands on it", 0 <= top < 844 - 60, top)
        n = page(js=False); n.goto(BASE + "/all"); n.locator(".lane.next summary").click(); check("no scripts: the folds open and rows lead on", n.locator(".card[href='/t/h1']").is_visible()); n.locator(".card[href='/t/q1']").click(); n.wait_for_url("**/t/q1")
        k = page(1280, 800); go(k)
        box = k.locator(".calm").bounding_box(); check("laptop: the one column, in the middle", box["width"] == 640 and abs(box["x"] * 2 + 640 - k.evaluate("document.documentElement.clientWidth")) <= 2, box)
        k.keyboard.press("ArrowDown"); k.keyboard.press("ArrowDown"); check("laptop: the arrows move through the rows", k.evaluate("document.activeElement.matches('.card, .yes a')"), k.evaluate("document.activeElement.outerHTML.slice(0, 90)"))
        e = page(); [api("DELETE", "items/" + i) for i in made]; api("POST", "sessions", {"machine": {"id": "testmachine1", "name": "Laptop"}, "ended": [], "sessions": []}); go(e)
        check("an empty board says so under each heading", all(t in e.locator(".calm").inner_text() for t in ("Nothing needs you.", "Nothing is being worked on.", "Nothing is waiting.", "Nothing is finished yet.")), e.locator(".calm").inner_text())
    finally:
        for i in made: api("DELETE", "items/" + i)
        b.close()
print("FAILED" if fails else "ALL PASS", fails)
raise SystemExit(bool(fails))
