"""The small letters over the buttons that say their key: which are there, that nothing moves for them, that they cover no words, and when
they are away. Needs an empty local board.
Usage: python3 test/all.py hints      or: BASE=http://localhost:8799 uv run --with playwright==1.58.0 python test/hints.py"""
import glob, hashlib, hmac, json, os, re, subprocess, sys, tempfile, urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE, CONF, OUT = os.environ.get("BASE", "http://localhost:8799"), Path.home() / ".config/review-board", os.environ.get("OUT")
PUB = (CONF / "publish.key").read_text().strip()
COOKIE = hmac.new((CONF / "view.key").read_text().strip().encode(), b"tasks-board-session-v1", hashlib.sha256).hexdigest()
exe = [f for f in glob.glob(os.path.expanduser("~/Library/Caches/ms-playwright/chromium_headless_shell-1208/*/*")) if os.path.basename(f) in ("chrome-headless-shell", "headless_shell")][0]
fails = 0


def api(method, path, d=None):
    r = urllib.request.Request(BASE + "/api/" + path, method=method, data=d and json.dumps(d).encode(), headers={"authorization": "Bearer " + PUB})
    return json.loads(urllib.request.urlopen(r, timeout=20).read() or b"null")


def check(name, ok, more=""):
    global fails
    fails += not ok
    print("ok  " if ok else "FAIL", name, "" if ok else str(more)[:500])


def item(i, state, **k): api("PUT", "items/" + i, {"state": state, "project": "Garden", "title": "Task " + i, "summary": "s", "silent": True, **k})


LONG = "Both, and I water them myself tomorrow morning before the sun is out, so that nothing dries up over the weekend"
# The letters as they show: the element's own words or class, and the letter.
SEEN = """() => Object.fromEntries([...document.querySelectorAll('[data-hint]')].filter((e) => e.checkVisibility() && getComputedStyle(e, '::after').content !== 'none')
  .map((e) => [e.matches('.own, .clip, .mic') ? e.classList[0] : e.querySelector('[data-name]')?.dataset.name ?? e.firstChild.textContent.trim().slice(0, 9), getComputedStyle(e, '::after').content.match(/"(.*?)"/)[1]]))"""
SIZES = "() => [...document.querySelectorAll('body *')].filter((e) => e.checkVisibility()).map((e) => { const r = e.getBoundingClientRect(); return [r.x, r.y, r.width, r.height].join(); }).join('|')"
# Words of an answer that reach under its number.
UNDER = """() => [...document.querySelectorAll('.opt[data-hint]')].filter((b) => {
  const o = b.getBoundingClientRect(), y = (o.top + o.bottom) / 2, w = document.createTreeWalker(b, NodeFilter.SHOW_TEXT), r = document.createRange();
  while (w.nextNode()) { r.selectNodeContents(w.currentNode); if ([...r.getClientRects()].some((t) => t.right > o.right - 20 && t.bottom > y - 6 && t.top < y + 6)) return true; }
}).length"""
with sync_playwright() as p:
    b = p.chromium.launch(executable_path=exe)
    def page(w=1280, h=900, scheme="dark", touch=False):
        c = b.new_context(viewport={"width": w, "height": h}, has_touch=touch, is_mobile=touch, color_scheme=scheme, service_workers="block")
        c.add_cookies([{"name": "board", "value": COOKIE, "url": BASE}, {"name": "layout", "value": "list", "url": BASE}]); g = c.new_page(); g.errs = []; g.on("pageerror", lambda e: g.errs.append(str(e))); return g
    def go(g, path): g.goto(BASE + path); g.wait_for_timeout(400)
    try:
        item("a", "review", options=["The herbs", "The roses", LONG], pick=0, why="w"); item("b", "review", options=["Yes", "No"], pick=0, why="w"); item("t1", "building")
        g = page(); go(g, "/t/a"); s = g.evaluate(SEEN)
        check("a question: every key that works has its letter", sorted(s.values()) == sorted(["h", "t", "c", "esc", "1", "2", "3", "/", "u", "v"]), s)
        g.keyboard.press("ArrowRight"); g.wait_for_timeout(700); s = g.evaluate(SEEN); check("the next question has its own", "/t/b" in g.url and [v for v in s.values() if v.isdigit()] == ["1", "2"], s)
        for w in (1280, 760):
            for scheme in ("dark", "light"):
                g = page(w, 900, scheme); name = f"{w} {scheme}"
                for path in ("/", "/t/a", "/t/t1", "/all", "/chat"):
                    go(g, path); there = g.evaluate(SIZES); had = len(g.evaluate(SEEN))
                    g.evaluate("document.querySelectorAll('[data-hint]').forEach((e) => { e.removeAttribute('data-hint'); e.style.removeProperty('--key-at'); })")
                    check(f"{name}: {path} has letters, and nothing moves by a hair for them", had >= 4 and there == g.evaluate(SIZES), had)
                    check(f"{name}: {path} does not scroll sideways", g.evaluate("document.documentElement.scrollWidth <= innerWidth"))
                check(f"{name}: no errors", not g.errs, g.errs); g.context.close()
        g = page()
        for w in range(720, 1300, 20):
            g.set_viewport_size({"width": w, "height": 900})
            if w == 720: go(g, "/t/a")
            g.wait_for_timeout(60)
            if g.evaluate(UNDER): check(f"{w}: no words under a number", False)
        check("at every width no words lie under a number", not g.evaluate(UNDER))
        g.set_viewport_size({"width": 1280, "height": 900}); go(g, "/t/a")
        g.keyboard.press("/"); check("they are away while someone writes", g.evaluate(SEEN) == {}, g.evaluate(SEEN))
        g.keyboard.type("Two"); g.evaluate("document.activeElement.blur()"); s = g.evaluate(SEEN); check("back after it, and never over what was written", "h" in s.values() and "/" not in s.values(), s)
        g.fill("textarea[name=note]", ""); g.evaluate("document.activeElement.blur()"); g.keyboard.press("?"); check("away while the list of keys is open", g.evaluate(SEEN) == {}); g.keyboard.press("Escape"); check("and back", len(g.evaluate(SEEN)) == 10, g.evaluate(SEEN))
        go(g, "/all"); g.locator(".lane a.card[href='/t/a']").first.click(); g.locator(".peek.in").wait_for(); g.wait_for_timeout(500); s = g.evaluate(SEEN)
        check("a task opened beside the list has them too", all(x in s.values() for x in ("1", "2", "/", "u")), s)
        g.locator(".peek .opt", has_text="The roses").click(); g.wait_for_timeout(1500); s = g.evaluate(SEEN); check("and the next one in the same place", "1" in s.values() and not g.locator(".peek", has_text="Which").count(), s)
        check("the button for popups still has its own key", len(g.evaluate("document.querySelector('#bell')?.dataset.key ?? ''")) > 40)
        api("DELETE", "items/a"); api("DELETE", "items/b"); item("y", "building", yes="Put the gate live"); go(g, "/t/y")
        check("a typed yes has no letter", g.locator(".yes-box").count() and not g.locator(".yes-box [data-hint]").count())
        check("a screen reader does not hear them twice", "Home" == g.get_by_role("link", name="Home", exact=True).inner_text().strip())
        m = page(390, 844, touch=True)
        for path in ("/", "/t/t1", "/all", "/chat"): go(m, path); check(f"a phone has none: {path}", not m.locator("[data-hint]").count())
        check("no errors on the way", not (g.errs + m.errs), g.errs + m.errs)
    finally:
        for i in ("a", "b", "t1", "y"): api("DELETE", "items/" + i)
        b.close()

print("FAILED" if fails else "ALL PASS", fails)
raise SystemExit(bool(fails))
