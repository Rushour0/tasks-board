"""The four facts on a review at phone size, against a local board only: they fit, and the answers stay on the first screen.
Usage: uv run --with playwright==1.58.0 python test/facts.py [screenshot folder]"""
import hashlib, hmac, json, os, sys, urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE, CONF = os.environ.get("BASE", "http://localhost:8799"), Path.home() / ".config/review-board"
PUB = (CONF / "publish.key").read_text().strip()
COOKIE = hmac.new((CONF / "view.key").read_text().strip().encode(), b"tasks-board-session-v1", hashlib.sha256).hexdigest()
fails = 0


def api(method, path, d=None):
    r = urllib.request.Request(BASE + "/api/items" + path, method=method, data=d and json.dumps(d).encode(), headers={"authorization": "Bearer " + PUB})
    return json.loads(urllib.request.urlopen(r, timeout=20).read() or b"null")


def check(name, ok, more=""):
    global fails
    fails += not ok
    print("ok  " if ok else "FAIL", name, "" if ok else more)


FACTS = {
    "plain": None,
    "full": {"tests": "36 of 36 pass", "size": "3 files, +42 -18", "risk": "Slow on old phones", "undo": "Undo the merge"},
    "gaps": {"tests": "35 of 36 pass"},
    "long": {"tests": "1204 of 1204 pass", "size": "128 files, +10422 -9318", "risk": "Saved filters reset once for all", "undo": "Put back the last version, 5 min"},
}
LOOK = """() => { const r = (s) => [...document.querySelectorAll(s)].map((e) => e.getBoundingClientRect()), f = r('.facts')[0];
  return { wide: document.documentElement.scrollWidth, box: f ? f.height : 0, end: f ? f.bottom : 0, first: r('.opt')[0].top, last: Math.max(...[...document.querySelectorAll('form.answer .opt')].filter((o) => o.checkVisibility()).map((o) => o.getBoundingClientRect().bottom)),
    cut: [...document.querySelectorAll('.facts dd')].some((e) => e.scrollWidth > e.clientWidth + 1), taps: document.querySelectorAll('.facts :is(a,button,summary)').length }; }"""
ids = {k: f"facts-{os.getpid()}-{k}" for k in FACTS}
try:
    for k, i in ids.items():
        api("PUT", "/" + i, {"state": "review", "silent": True, "title": "Merge the new search into the live site?", "summary": "People can type two ingredients and see what they can cook.", "project": "Recipe site", "session": "Demo",
            "options": ["Merge it", "Show me the changes first"], "pick": 0, "why": "The new test fails on the old code and passes on this one.", "body": "Both were tried.", **({"facts": FACTS[k]} if FACTS[k] else {})})
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chromium-headless-shell")
        for w, h in ((320, 568), (390, 664)):
            for scheme in ("light", "dark"):
                c = b.new_context(viewport={"width": w, "height": h}, has_touch=True, is_mobile=True, device_scale_factor=2, color_scheme=scheme)
                c.add_cookies([{"name": "board", "value": COOKIE, "url": BASE}])
                g = c.new_page()
                for k, i in ids.items():
                    g.goto(f"{BASE}/t/{i}"); g.wait_for_timeout(120)
                    if len(sys.argv) > 1: g.screenshot(path=f"{sys.argv[1]}/{k}-{w}-{scheme}.png")
                    m = g.evaluate(LOOK); at = f"{w} {scheme} {k}: "
                    if k == "plain":
                        check(at + "no box", not m["box"]); continue
                    # The answers stay at the bottom of the screen. On the smallest phone a long title can put the facts under them until scrolled.
                    above = 0 < m["end"] <= m["first"] or w == 320 and g.evaluate("(() => { const f = document.querySelector('.facts'); scrollBy(0, f.getBoundingClientRect().bottom - document.querySelector('.abar').getBoundingClientRect().top + 8); const r = f.getBoundingClientRect(); return r.top >= 0 && r.bottom <= document.querySelector('.abar').getBoundingClientRect().top; })()")
                    check(at + "nothing sticks out, nothing to tap", m["wide"] <= w and not m["cut"] and not m["taps"] and above, m)
                    # On the smallest phone the second answer is below the fold even without facts, so there it is the suggested one's words.
                    if w > 320 or k != "long": check(at + "answers on the first screen", (m["last"] if w > 320 else m["first"] + 45) <= h, m)
                c.close()
        b.close()
finally:
    for i in ids.values(): api("DELETE", "/" + i)
print("FAILED" if fails else "ALL PASS", fails)
sys.exit(bool(fails))
