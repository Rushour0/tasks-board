"""One column on every page: the tabs, headings, rows, boxes and buttons share its two edges, words in a box start 16px in, the content starts at
one height, and nothing lies on anything else. Needs an empty local board.
Usage: BASE=http://localhost:8799 uv run --with playwright==1.58.0 python test/column.py   (OUT=<folder> keeps pictures)"""
import base64, glob, hashlib, hmac, json, os, time, urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE, CONF, OUT = os.environ.get("BASE", "http://localhost:8799"), Path.home() / ".config/review-board", os.environ.get("OUT")
PUB = (CONF / "publish.key").read_text().strip()
COOKIE = hmac.new((CONF / "view.key").read_text().strip().encode(), b"tasks-board-session-v1", hashlib.sha256).hexdigest()
exe = [f for f in glob.glob(os.path.expanduser("~/Library/Caches/ms-playwright/chromium_headless_shell-1208/*/*")) if os.path.basename(f) in ("chrome-headless-shell", "headless_shell")][0]
PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==")
fails, now = 0, lambda: int(time.time() * 1000)
LONG = "Should the newsletter about the spring planting weekend go out with the long list of plants, or with a short one and a link to the rest of it?"
# What has to touch an edge. "words" are measured at their letters, the rest at the box. A row is wider than the column by its hover ground.
MEASURE = """(root) => {
  const seen = (e) => e.checkVisibility({ visibilityProperty: true }), all = (s) => [...document.querySelectorAll(s)].filter(seen);
  const words = (e) => { const w = document.createTreeWalker(e, 4); let n; while ((n = w.nextNode()) && !n.textContent.trim()); const r = document.createRange(); r.selectNodeContents(n); return r.getClientRects()[0]; };
  const name = (e) => (e.className && String(e.className).split(' ').join('.') || e.tagName) + ' ' + e.textContent.trim().slice(0, 24), out = { left: [], right: [], inner: [], over: [], tops: {} };
  const L = (s) => all(s).forEach((e) => out.left.push([name(e), e.getBoundingClientRect().left])), R = (s) => all(s).forEach((e) => out.right.push([name(e), e.getBoundingClientRect().right]));
  const at = (s) => s.split(',').map((x) => root + ' ' + x.trim()).join(',');
  if (root === 'main') { if (innerWidth >= 700) { L('.tabbar a:first-child'); } L('main>nav .back, main>nav .left-line'); R('main>nav .right'); if (innerWidth >= 700) R('main>nav .checks-line'); }
  const box = 'h1:not(.sr), h2#pk-title, .sum, .pair, .facts, .answer>.opt, .replied>.opt, .own, .folds details, .nextq, .yes, .tile.work, .tile.fin, .tile.use, .check';
  L(at(box + ', .from .proj, .gh h2, form.later>.opt:first-of-type')); R(at(box.replace('h1:not(.sr), h2#pk-title, .sum, ', '') + ', .card time, .only'));
  all(at('.msg.agent')).forEach((e) => out.left.push([name(e), e.getBoundingClientRect().left])); all(at('.msg.you')).forEach((e) => out.right.push([name(e), e.getBoundingClientRect().right]));
  for (const e of all(at('.opt:not(.later *), .facts dt:first-child, .yes .words, .shot b, .tile h2, .tile>b, .msg'))) out.inner.push([name(e), words(e).left - (e.closest('.opt, .facts, .yes, .shot, .tile, .msg').getBoundingClientRect().left)]);
  for (const e of all(at('.own textarea'))) { const c = getComputedStyle(e); out.inner.push([innerWidth < 375 ? 'small box' : 'box', (innerWidth < 375 ? 4.5 : 0) + parseFloat(c.paddingLeft) + parseFloat(c.borderLeftWidth)]); }
  // Blocks of the page, one after the other: none may start before the last one ended.
  const flow = all('main>*, .folds>*, .calm>*').filter((e) => !['fixed', 'sticky', 'absolute'].includes(getComputedStyle(e).position) && !e.matches('.sr, script, template, .toast') && e.getBoundingClientRect().height);
  for (const e of flow) { const n = flow.find((x) => x.parentElement === e.parentElement && e.compareDocumentPosition(x) & 4); if (n && n.getBoundingClientRect().top < e.getBoundingClientRect().bottom - 1) out.over.push([name(e), name(n), n.getBoundingClientRect().top - e.getBoundingClientRect().bottom]); }
  const first = flow.find((e) => !e.matches('nav, .offer, .say')); out.top = first ? (first.matches('.calm') ? first.querySelector('.vsw .i').getBoundingClientRect() : first.matches('.views, #log') ? null : first.getBoundingClientRect())?.top : null;
  const icon = all(at('.card>.i')).map((e) => { const i = e.getBoundingClientRect(), w = words(e.parentElement.querySelector('strong')); return (i.top + i.bottom) / 2 - (w.top + w.bottom) / 2; }); out.icons = icon;
  out.wide = document.documentElement.scrollWidth - innerWidth; return out; }"""


def api(method, path, d=None, raw=None, kind="application/json"):
    r = urllib.request.Request(BASE + "/api/" + path, method=method, data=raw or (d and json.dumps(d).encode()), headers={"authorization": "Bearer " + PUB, "content-type": kind})
    return json.loads(urllib.request.urlopen(r, timeout=20).read() or b"null")


def check(name, ok, more=""):
    global fails
    fails += not ok
    print("ok  " if ok else "FAIL", name, "" if ok else str(more)[:700])


def item(i, state, **k): api("PUT", "items/" + i, {"state": state, "project": "Garden", "title": "Task " + i, "summary": "One line about it.", "silent": True, **k})


FACTS = {"tests": "12 of 12 pass", "size": "Small", "risk": "Low", "undo": "One step"}
ASK = {"options": ["Send the short one", "Send the long list", "Ask first"], "pick": 0, "why": "It takes one tap."}
made = ["r1", "r2"]
with sync_playwright() as p:
    b = p.chromium.launch(executable_path=exe)
    try:
        item("w", "building", title="A task", body="Words."); item("y", "building", title="Put it live?", yes="Put it live", facts=FACTS); [item(f"d{k}", "done") for k in range(4)]; made += ["w", "y", "d0", "d1", "d2", "d3"]
        api("POST", "sessions", {"machine": {"id": "testmachine1", "name": "Laptop"}, "ended": [], "sessions": [{"id": "s1", "name": "Helper", "project": "demo", "busy": True, "started": now() - 9e6, "note": "Reading"}],
            "usage": [{"account": a, "at": now(), "limits": [{"kind": k, "of": "", "left": 46, "resets": now() + 9e6} for k in ("session", "week")]} for a in ("personal", "work")],
            "checks": [{"id": "c1", "name": "Backup", "problem": "It stopped.", "late": 0, "at": now(), "times": "Every night", "last": now()}]})
        def ask(on):
            if not on: [api("DELETE", "items/" + i) for i in ("q", "l")]; return
            item("q", "review", title="Show the time on every card?", facts=FACTS, shots=[{"file": "a-now.png", "kind": "now"}, {"file": "a-new.png", "kind": "proposed"}], **ASK); [api("PUT", "items/q/files/" + f, raw=PNG, kind="image/png") for f in ("a-now.png", "a-new.png")]
            item("l", "review", title=LONG, project="Neighbourhood garden newsletter", summary=LONG, **{**ASK, "options": [LONG, "Send the long list"]})
        for w, h, scheme in ((320, 568, "light"), (390, 844, "dark"), (760, 1000, "dark"), (1024, 768, "light"), (1280, 800, "dark"), (1440, 900, "light"), (1920, 1080, "dark"), (2560, 1300, "dark")):
            phone = w < 700; c = b.new_context(viewport={"width": w, "height": h}, has_touch=phone, is_mobile=phone, color_scheme=scheme, service_workers="block")
            c.add_cookies([{"name": "board", "value": COOKIE, "url": BASE}, {"name": "layout", "value": "list", "url": BASE}]); g = c.new_page(); g.errs = []; g.on("pageerror", lambda e: g.errs.append(str(e))); tops = {}
            left = 20 if w < 720 else w / 2 - 320; right = w - 20 if w < 720 else w / 2 + 320
            def look(what, root="main", l=left, r=right):
                g.evaluate("document.querySelectorAll('.offer, #bell').forEach((e) => e.remove())"); m = g.evaluate(MEASURE, root); name = f"{w}, {what}"
                off = [x for x in m["left"] if abs(x[1] - l) > 1]; check(f"{name}: {len(m['left'])} things start on the left edge", m["left"] and not off, (l, off))
                off = [x for x in m["right"] if abs(x[1] - r) > 1.6]; check(f"{name}: {len(m['right'])} things end on the right edge", not off, (r, off))
                off = [x for x in m["inner"] if abs(x[1] - 16) > 1]; check(f"{name}: words in a box start 16px in", not off, off)
                check(f"{name}: marks are in line with their words", all(abs(i) <= 1.5 for i in m["icons"]), m["icons"])
                check(f"{name}: nothing lies on anything, nothing goes sideways", not m["over"] and m["wide"] <= 0, m["over"])
                if root == "main" and m["top"] is not None: tops[what] = round(m["top"])
                if OUT: g.screenshot(path=f"{OUT}/column-{w}-{what.replace(' ', '-')}.png")
            def go(path): g.goto("about:blank"); g.goto(BASE + path); g.wait_for_timeout(300)
            ask(False)
            for what, path in (("home", "/"), ("task", "/t/w"), ("typed yes", "/t/y"), ("finished", "/t/d1"), ("chat", "/chat"), ("usage", "/usage"), ("checks", "/checks")): go(path); look(what)
            ask(True)
            for what, path in (("home with a question", "/"), ("tasks", "/all"), ("question with pictures", "/t/q"), ("long question", "/t/l")): go(path); look(what)
            go("/t/q"); g.evaluate("document.querySelectorAll('.folds details').forEach((d) => (d.open = true))"); look("question, unfolded")
            t = {k: v for k, v in tops.items() if k != "tasks"}; check(f"{w}: every page starts at one height", len(set(t.values())) == 1 and (phone or abs(tops["tasks"] - min(t.values())) <= 6), tops)
            for k, who, mine in (("r1", "Leo", True), ("r2", "Neighbourhood garden committee", False)): item(k, "queued", title=LONG, reply={"who": who, "mine": mine, "since": now() - 3 * 86400_000})
            go("/all"); check(f"{w}: the two reply lists are there", g.locator(".lane.rep").count() == 2); look("tasks with replies"); go("/t/r1"); look("a task with a reply")
            [api("DELETE", "items/" + k) for k in ("r1", "r2")]
            go("/all"); before = g.evaluate("[...document.querySelectorAll('.tabbar a')].map((e) => e.getBoundingClientRect().left)"); row = g.locator(".lane .card[href='/t/q']"); y = row.bounding_box()["y"]; row.click(); g.locator(".peek.in").wait_for(); g.wait_for_timeout(350)
            r = g.locator(".peek").bounding_box(); border = 1 if w >= 1200 else 0; look("quick look", ".peek", r["x"] + 20 + border, r["x"] + r["width"] - 20 - border)
            check(f"{w}: the tabs stay when it opens", before == g.evaluate("[...document.querySelectorAll('.tabbar a')].map((e) => e.getBoundingClientRect().left)"))
            if w >= 1200:
                e = g.locator(".gh .only, .card time").evaluate_all("(l) => Math.max(...l.map((e) => e.getBoundingClientRect().right))"); check(f"{w}: the list ends before the panel, and its rows stay", e <= r["x"] - 9 and abs(row.bounding_box()["y"] - y) <= 1 and abs(g.locator(".gh h2").first.bounding_box()["x"] - left) <= 1, (e, r, y, row.bounding_box()))
            check(f"{w}: no errors", not g.errs, g.errs); c.close()
    finally:
        ask(False); [api("DELETE", "items/" + i) for i in made]; b.close()
print("FAILED" if fails else "ALL PASS", fails)
raise SystemExit(bool(fails))
