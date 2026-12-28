"""The home page's list of what runs and what just ended. Needs no board for the list itself; with BASE set to an empty local board it also checks the kept start time.
Usage: [BASE=http://localhost:8799] python3.14 test/live.py [screenshot folder]"""
import json, os, re, subprocess, sys, time, urllib.request
from pathlib import Path

ROOT, OUT, BASE = Path(__file__).resolve().parent.parent, sys.argv[1] if len(sys.argv) > 1 else None, os.environ.get("BASE")
now, MIN, fails = time.time() * 1000, 60_000, 0


def check(name, ok, more=""):
    global fails
    fails += not ok
    print("ok  " if ok else "FAIL", name, "" if ok else more)


def render(items, machines):
    code = "import {homePage} from './src/pages.js'; let s='';for await(const c of process.stdin)s+=c; const a=JSON.parse(s); console.log(homePage(a.items,{vapid:'',machines:a.machines,midnight:a.midnight}))"
    return subprocess.run(["node", "--input-type=module", "-e", code], input=json.dumps({"items": items, "machines": machines, "midnight": now - 600 * MIN}), capture_output=True, text=True, cwd=ROOT, check=True).stdout


def item(title, state, session="", **t):
    ago = {k: now - v * MIN for k, v in t.items()}
    return {"id": title.replace(" ", "-").lower(), "state": state, "title": title, "project": "Recipe site", "session": session, "summary": "", "files": [], "options": [], "history": [], "updated": now, "created": now - 900 * MIN, "back": "", **ago}


def laptop(*busy, ended=(), online=True):
    return [{"name": "Laptop", "seen": now, "online": online, "ended": [{"name": n, "started": now - 500 * MIN, "ended": now - m * MIN} for n, m in ended],
             "sessions": [{"name": n, "project": "p", "busy": True, "chat": "", "started": now - m * MIN} for n, m in busy]}]


# (kind, title, time) for each line, top to bottom
def rows(page):
    tile = page[page.index('<div class="tile work">'):page.index('<section class="projects"')]
    return [(k or "", re.sub(r"&#39;", "'", t), a) for k, t, a in re.findall(r'<a href="[^"]*"(?: class="(\w+)")?[^>]*><svg.*?</svg><span class="sr">[^<]*</span><span class="one">([^<]*)</span>(?:<time>([^<]*)</time>)?', tile)]


DAY = [item("Show cooking time", "building", "A", begun=4), item("Export a month", "building", "B", begun=95), item("Save a trail", "done", "C", finished=12), item("Old search", "done", "C", finished=75)]
page = render(DAY, laptop(("A", 300), ("B", 300), ("Tidy photos", 20), ended=[("Garden helper", 40), ("Last week", 90), ("C", 11)]))
want = [("new", "Show cooking time", "4 min"), ("ended", "Save a trail", "12 min"), ("new", "Tidy photos", "20 min"), ("ended", "Garden helper", "40 min"), ("", "Export a month", "2 h")]
check("one list, newest first: new ones, running ones and what ended in the last hour", rows(page) == want, rows(page))
check("a closed session is not listed next to its own task", "C" not in [t for _, t, _ in rows(page)])
check("the title still counts only what runs", "3 sessions working" in page)
r = rows(render([item("No start kept", "building", "A")], laptop(("A", 300))))
check("a task without a kept start is not called new", r == [("", "No start kept", "just now")], r)
busy = [item(f"Task {n}", "building", f"S{n}", begun=40 + n) for n in range(9)] + [item(f"Ended {n}", "done", "", finished=5 + n) for n in range(6)]
page = render(busy, laptop(*[(f"S{n}", 300) for n in range(9)])); r = rows(page)
check("at most seven lines, three of them ended", (len(r), sum(k == "ended" for k, _, _ in r)) == (7, 3), r)
check("the running ones left out are counted", 'data-more="5">5 more' in page)
page = render([DAY[2]], laptop()); check("nothing running still shows what just ended", "Nothing running" in page and len(rows(page)) == 1, rows(page))
page = render(DAY, laptop(("A", 300), online=False)); check("a laptop that is off shows nothing as running", "Laptop offline" in page and [k for k, _, _ in rows(page)] == ["ended"], rows(page))
page = render([item("<b>bold</b>", "building", "A", begun=1)], laptop(("A", 9), ended=[("<i>x</i>", 3)])); check("html stays text", "<b>bold" not in page and "<i>x" not in page)

if BASE:
    assert "localhost" in BASE, "local board only"
    KEY = (Path.home() / ".config/review-board/publish.key").read_text().strip()
    def api(method, d=None):
        q = urllib.request.Request(BASE + "/api/items/begun-check", method=method, data=d and json.dumps(d).encode(), headers={"authorization": "Bearer " + KEY})
        out = json.loads(urllib.request.urlopen(q, timeout=20).read() or b"null"); time.sleep(.02); return (out or {}).get("item", out)
    try:
        api("PUT", {"state": "queued", "title": "t", "project": "p"}); a = api("GET"); api("PUT", {"state": "building"}); b = api("GET"); api("PUT", {"summary": "later"}); c = api("GET"); api("PUT", {"state": "done"}); d = api("GET"); api("PUT", {"state": "building"}); e = api("GET")
        check("the start is kept from the moment work begins, and an edit does not move it", "begun" not in a and b.get("begun") and c["begun"] == b["begun"] and c["updated"] > b["updated"], (a, b, c))
        check("a finished task keeps its start, and one opened again gets a new one", d["begun"] == b["begun"] and e["begun"] > b["begun"], (d, e))
    finally: api("DELETE")

if OUT:
    from playwright.sync_api import sync_playwright
    html = render(DAY, laptop(("A", 300), ("B", 300), ("Tidy photos", 20), ended=[("Garden helper", 40)]))
    with sync_playwright() as p:
        b = p.chromium.launch()
        for scheme in ("dark", "light"):
            g = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, color_scheme=scheme, service_workers="block").new_page()
            g.route("**/*", lambda r: r.fulfill(content_type="text/html", body=html) if r.request.url.endswith("test/") else r.abort())
            g.goto("http://live.test/"); g.screenshot(path=f"{OUT}/live-{scheme}.png")
        b.close()
print("FAILED" if fails else "ALL PASS", fails)
sys.exit(bool(fails))
