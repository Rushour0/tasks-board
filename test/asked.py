""""You asked for" in Tasks and on the home page, why a task waits, the button that asks for updates and "Start it again". Needs an empty local board.
Usage: BASE=http://localhost:8799 uv run --with playwright==1.58.0 python test/asked.py   (OUT=<folder> keeps pictures)"""
import glob, hashlib, hmac, json, os, re, subprocess, sys, tempfile, time, urllib.error, urllib.parse, urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
BASE, CONF, OUT = os.environ.get("BASE", "http://localhost:8799"), Path.home() / ".config/review-board", os.environ.get("OUT")
assert "localhost" in BASE, "local board only"
PUB = (CONF / "publish.key").read_text().strip()
COOKIE = hmac.new((CONF / "view.key").read_text().strip().encode(), b"tasks-board-session-v1", hashlib.sha256).hexdigest()
exe = [f for f in glob.glob(os.path.expanduser("~/Library/Caches/ms-playwright/chromium_headless_shell-1208/*/*")) if os.path.basename(f) in ("chrome-headless-shell", "headless_shell")][0]
fails, made, HOUR = 0, set(), 3600_000


def check(name, ok, more=""):
    global fails
    fails += not ok
    print("ok  " if ok else "FAIL", name, "" if ok else str(more)[:600])


# ---- the two rules on their own, without a board ----
PURE = """
import { askedList, askedLine, whyWaiting, sessionClosed } from "./src/asked.js";
const NOW = 1_800_000_000_000, H = 3600_000;
const row = (id, more = {}) => ({ id, state: "building", updated: NOW, session: "Builder", asked: NOW, summary: "", ...more });
const on = [{ online: true, sessions: [{ name: "Builder" }, { name: "Painter" }] }], off = [{ online: false, sessions: [] }];
const list = (items) => askedList(items, NOW).map((i) => i.id).join();
const why = (i, others = [], machines = on) => whyWaiting(i, [i, ...others], machines);
const line = (i) => askedLine(i, [i], on, NOW);
console.log(JSON.stringify([
  ["newest first", list([row("a", { asked: 1 }), row("b", { asked: 3 }), row("c", { asked: 2 })]), "b,c,a"],
  ["old rows: the time of the answer or of the yes", list([row("a", { asked: undefined, answer: { at: 5 } }), row("b", { asked: undefined, typed: 9 }), row("c", { asked: undefined })]), "b,a"],
  ["not what needs the person", list([row("a", { state: "review" }), row("b", { yes: "Put it live", yesAt: 1 })]), ""],
  ["not a row on hold or a reply", list([row("a", { state: "queued", wait: "hold" }), row("b", { state: "queued", wait: "Kim" }), row("c", { reply: { who: "Kim" } })]), ""],
  ["done stays until opened", list([row("a", { state: "done", finished: NOW - H }), row("b", { state: "done", finished: NOW - H, viewed: NOW - 1 })]), "a"],
  ["a day at most", list([row("a", { state: "done", finished: NOW - 23 * H }), row("b", { state: "done", finished: NOW - 25 * H })]), "a"],
  ["opened before it was finished again", list([row("a", { state: "done", finished: NOW - H, viewed: NOW - 2 * H })]), "a"],
  ["on hold comes first", why(row("a", { state: "queued", wait: "hold", session: "Gone" })), "On hold"],
  ["waiting for a person", why(row("a", { state: "queued", wait: "Kim" })), "On hold: Kim"],
  ["a closed session", why(row("a", { state: "queued", session: "Gone" }), [row("b", { session: "Gone" })]), "Its session is closed"],
  ["next in line", why(row("a", { state: "queued" }), [row("b")]), "Next in line at Builder"],
  ["not started", why(row("a", { state: "queued" })), "Builder has not started it"],
  ["a started one is not said to be unstarted", why(row("a")), ""],
  ["no machine online: nothing is known", why(row("a", { state: "queued" }), [], off), ""],
  ["the assistant is never closed", why(row("a", { state: "queued", session: "Tasks chat" })), "Tasks chat has not started it"],
  ["a done row has no closed session", String(sessionClosed(row("a", { state: "done", session: "Gone" }), on)), "false"],
  ["answered", line(row("a", { state: "answered" })), "Not picked up yet"],
  ["a short first sentence", line(row("a", { summary: "Half way there. The rest is tomorrow." })), "Half way there"],
  ["a long one is left out", line(row("a", { summary: "This sentence goes on and on far past what one line on a phone can hold." })), "Being done"],
  ["finished", line(row("a", { state: "done" })), "Done"],
  ["quiet for over an hour", line(row("a", { updated: NOW - 3.5 * H, summary: "Half way" })), "No news for 3 hours"],
  ["one hour", line(row("a", { updated: NOW - 1.5 * H })), "No news for 1 hour"],
  ["waiting says why", line(row("a", { state: "queued", summary: "Half way" })), "Builder has not started it"],
]));
"""
out = subprocess.run(["node", "--input-type=module", "-e", PURE], cwd=ROOT, capture_output=True, text=True)
check("the rules run on their own", out.returncode == 0, out.stderr)
for name, got, want in json.loads(out.stdout or "[]"):
    check(f"rule: {name}", got == want, (got, want))


class Stay(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a): return None


def api(method, path, d=None):
    r = urllib.request.Request(BASE + "/api/" + path, method=method, data=None if d is None else json.dumps(d).encode(), headers={"authorization": "Bearer " + PUB})
    try:
        with urllib.request.urlopen(r, timeout=20) as out:
            return json.loads(out.read() or b"null")
    except urllib.error.HTTPError as e:
        return {"code": e.code}


def web(path, form=None):
    r = urllib.request.Request(BASE + path, data=None if form is None else urllib.parse.urlencode(form).encode(), headers={"cookie": "board=" + COOKIE, "origin": BASE})
    try:
        with urllib.request.build_opener(Stay).open(r, timeout=20) as out:
            return out.status, out.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, e.headers.get("location", "")


def task(i, state="building", title=None, session="Builder", **k):
    made.add(i)
    return api("PUT", "items/" + i, {"state": state, "title": title or f"Task {i}", "project": "Garden", "session": session, "summary": "", "silent": True, **k})


def machine(*names):
    api("POST", "sessions", {"machine": {"id": "testmachine1", "name": "Laptop"}, "ended": [], "sessions": [{"name": n, "project": "Garden", "busy": n == "Builder", "started": time.time() * 1000 - 60_000} for n in names]})


home = tempfile.TemporaryDirectory()
(Path(home.name) / ".config/review-board").mkdir(parents=True)
(Path(home.name) / ".config/review-board/publish.key").symlink_to(CONF / "publish.key")


def cli(*a):
    return subprocess.run([sys.executable, str(ROOT / "bin/review"), "task", *a], capture_output=True, text=True, stdin=subprocess.DEVNULL, env={**os.environ, "HOME": home.name, "REVIEW_BOARD_URL": BASE, "REVIEW_SILENT": "1"})


if api("GET", "items"): sys.exit("This board has tasks in it. Use an empty one.")
try:
    # ---- the command and the board ----
    made.add("cli")
    cli("cli", "--title", "From Chat", "--state", "queued", "--project", "Garden", "--asked")
    first = api("GET", "items/cli").get("asked", 0)
    check("--asked sets the time", abs(first - time.time() * 1000) < 60_000, first)
    cli("cli", "--title", "From Chat", "--state", "building", "--project", "Garden")
    check("without the flag it stays", api("GET", "items/cli").get("asked") == first)
    when = time.strftime("%Y-%m-%d %H:%M", time.localtime(time.time() + 2 * 86400))
    r = cli("cli", "--title", "From Chat", "--state", "queued", "--project", "Garden", "--next", when)
    check("--next is kept", r.returncode == 0 and api("GET", "items/cli").get("next") == int(time.mktime(time.strptime(when, "%Y-%m-%d %H:%M"))) * 1000, r.stderr)
    cli("cli", "--title", "From Chat", "--state", "queued", "--project", "Garden")
    check("and gone with the next task without it", "next" not in api("GET", "items/cli"))
    for text, word in (("2020-01-01 10:00", "has passed"), ("tomorrow", "a day and a time")):
        r = cli("cli", "--title", "From Chat", "--state", "queued", "--project", "Garden", "--next", text)
        check(f"--next {text}: refused in plain words", r.returncode != 0 and word in r.stderr and not r.stdout, r.stderr)
    api("DELETE", "items/cli")

    task("ans", "review", "Which colour?", options=["Red", "Blue"], pick=0, why="w")
    web("/t/ans/answer", {"version": api("GET", "items/ans")["version"], "choice": "0"})
    time.sleep(8.5)
    check("an answer sets it", api("GET", "items/ans").get("asked", 0) > 0, api("GET", "items/ans"))
    task("yes", "queued", "Release it", yes="Put the list live")
    web("/chat", {"text": "Put the list live"})
    check("a typed yes sets it", api("GET", "items/yes").get("asked", 0) > 0, api("GET", "items/yes"))
    mail = task("mail", "review", "A note to Leo", yes="Send the note to Leo", send={"kind": "mail", "from": "mia@example.org", "to": ["leo@example.org"], "subject": "Seeds", "text": "The seeds came."})
    text = web("/t/mail")[1]
    check("a mail that waits was not asked for yet", "asked" not in api("GET", "items/mail"), (mail, api("GET", "items/mail")))
    hidden = lambda name: re.search(rf'name="{name}" value="([^"]*)"', text)[1]
    web("/t/mail/mail", {"note": "yes", "version": hidden("version"), "hash": hidden("hash")})
    check("a typed yes on a mail sets it", api("GET", "items/mail").get("asked", 0) > 0, api("GET", "items/mail"))
    api("DELETE", "items/ans"); api("DELETE", "items/yes"); api("DELETE", "items/mail")

    # ---- the pages ----
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=exe)

        def page(w=390, h=844, scheme="dark", js=True):
            c = b.new_context(viewport={"width": w, "height": h}, has_touch=w < 700, is_mobile=w < 700, color_scheme=scheme, service_workers="block", java_script_enabled=js, reduced_motion="reduce")
            c.add_cookies([{"name": "board", "value": COOKIE, "url": BASE}, {"name": "layout", "value": "list", "url": BASE}]); g = c.new_page(); g.errs = []; g.on("pageerror", lambda e: g.errs.append(str(e))); return g

        def go(g, path="/all"): g.goto("about:blank"); g.goto(BASE + path); g.wait_for_timeout(400)
        def shot(g, name):
            if OUT: g.screenshot(path=f"{OUT}/{name}.png")
        titles = lambda g, sel: g.locator(sel).evaluate_all("l => l.map((e) => e.textContent)")
        sideways = lambda g: g.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
        height = lambda g: g.evaluate("[document.documentElement.scrollHeight - innerHeight, ...[...document.querySelectorAll('.views>section:first-child')].map((e) => e.scrollHeight - e.clientHeight)]")

        machine("Builder", "Painter")
        for i in ("w1", "w2"): task(i, "building")
        g = page(); go(g)
        check("nothing was asked for: no group", not g.locator("#asked").count() and g.locator(".lane.working .card").count() >= 1)
        go(g, "/"); check("and the old tile stays", g.locator(".tile.work").count() == 1 and not g.locator(".tile.asked").count())

        for i, state, title, k in (("d", "done", "Side panel goes on to the next task", {"summary": "Done, live."}), ("s", "queued", "Voice goes on in another tab", {"session": "Painter"}),
                                   ("g", "queued", "Events page: two fixes", {"session": "Gone"}), ("h", "queued", "Voice sends by itself", {"wait": "hold"}),
                                   ("b", "building", "Clean up old sessions", {}), ("n", "queued", "User stats", {})):
            task(i, state, title, asked=True, **k); time.sleep(.02)
        task("new", "review", "Your newest tasks on top", options=["Yes", "No"]); web("/t/new/answer", {"version": api("GET", "items/new")["version"], "choice": "0"})
        task("p", "queued", "Plain waiting row"); task("q", "review", "A question", options=["Yes", "No"])
        time.sleep(8.5)
        go(g)
        check("the group is right under Needs you", g.evaluate("[...document.querySelectorAll('.calm>section')].slice(0, 2).map((s) => s.id || s.className)") == ["lane0", "asked"], g.evaluate("[...document.querySelectorAll('.calm>section')].map((s) => s.id)"))
        check("newest first, five rows", titles(g, "#asked>.card strong") == ["Your newest tasks on top", "User stats", "Clean up old sessions", "Events page: two fixes", "Voice goes on in another tab"], titles(g, "#asked>.card strong"))
        check("the rest behind N more, and on hold is not one", titles(g, "#asked details strong") == ["Side panel goes on to the next task"] and g.locator("#asked summary").inner_text() == "1 more" and g.locator("#asked h2 b").inner_text() == "6", titles(g, "#asked details strong"))
        everywhere = titles(g, ".calm .card strong")
        check("each row is on the page once", len(everywhere) == len(set(everywhere)), everywhere)
        check("the other numbers leave them out", g.locator(".lane.done h2 b").inner_text() == "0" and g.locator(".lane.working h2 b").inner_text() == str(g.locator(".lane.working .card").count()), everywhere)
        lines = dict(g.locator("#asked>.card").evaluate_all("l => l.map((e) => [e.querySelector('strong').textContent, e.querySelector('small')?.textContent])"))
        check("each has its line", lines == {"Your newest tasks on top": "Not picked up yet", "User stats": "Next in line at Builder", "Clean up old sessions": "Being done",
                                             "Events page: two fixes": "Its session is closed", "Voice goes on in another tab": "Painter has not started it"}, lines)
        waits = dict(g.locator(".lane.next .card").evaluate_all("l => l.map((e) => [e.querySelector('strong').textContent, e.querySelector('small')?.textContent ?? ''])"))
        check("each row of Waiting says why", waits.get("Plain waiting row") == "Next in line at Builder" and waits.get("Voice sends by itself") == "On hold", waits)

        task("o", "queued", "Other garden row", asked=True, project="Shed")
        go(g, "/all?project=Shed"); check("the project filter works on it", titles(g, "#asked .card strong") == ["Other garden row"], titles(g, "#asked .card strong"))
        api("DELETE", "items/o")
        api("DELETE", "items/q")  # an open question takes the place of the home page

        for w, h in ((320, 568), (360, 740), (390, 844), (1440, 900)):
            for scheme in ("dark", "light"):
                f = page(w, h, scheme); name = f"{w} {scheme}"
                go(f); shot(f, f"tasks-{w}-{scheme}")
                small = f.evaluate("[...document.querySelectorAll('#asked :is(a, button, summary)')].filter((e) => e.checkVisibility()).map((e) => e.getBoundingClientRect()).filter((r) => r.height < 44 || r.width < 44).length")
                check(f"{name}: Tasks has 44 px targets, nothing sideways, no errors", not small and sideways(f) <= 0 and not f.errs, (small, sideways(f), f.errs))
                go(f, "/"); f.evaluate("document.querySelector('.note')?.remove()"); shot(f, f"home-{w}-{scheme}")
                check(f"{name}: home does not scroll", all(x <= 1 for x in height(f)), height(f))
                check(f"{name}: home goes no further sideways", sideways(f) <= 0 and not f.errs, (sideways(f), f.errs))
                small = f.evaluate("[...document.querySelectorAll('.tile.asked a')].filter((e) => e.checkVisibility()).map((e) => e.getBoundingClientRect()).filter((r) => r.height < 44 || r.width < 44).length")
                check(f"{name}: the tile's targets are big enough", not small, small)
                f.context.close()
        # ---- columns: no group of its own, so what was asked for leads the group it is in ----
        for i, state, k in (("old", "queued", {}), ("ask1", "queued", {"asked": True}), ("ask2", "queued", {"asked": True}), ("late", "queued", {}),
                            ("fin1", "done", {"asked": True}), ("fin2", "done", {})):
            task(i, state, f"Column {i}", session="Painter", **k); time.sleep(.02)
        def lanes(w=1440, h=900, view="columns"):
            c = page(w, h); c.context.add_cookies([{"name": "layout", "value": view, "url": BASE}]); go(c); return c
        f, l = lanes(), lanes(view="list")
        order = f.evaluate("[...[...document.querySelectorAll('.lane.next .set')].find((s) => s.querySelector('h3').firstChild.textContent === 'Next').querySelectorAll('a.card strong')].map((e) => e.textContent)")
        mine = [t for t in order if t.startswith("Column")]
        check("columns: no extra group, and no button or row of it", not f.locator("#asked").count() and f.locator(".lane").count() == 4)
        check("columns: asked for first, newest first, the others in their order", mine == ["Column ask2", "Column ask1", "Column late", "Column old"] and order[:2] == ["Column ask2", "Column ask1"] and order.index("User stats") < order.index("Column late"), order)
        done = titles(f, ".lane.done .set>a.card strong")
        check("columns: in Done too", done.index("Column fin1") < done.index("Column fin2"), done)
        everywhere = titles(f, ".lanes .card strong")
        check("columns: no row twice", len(everywhere) == len(set(everywhere)), everywhere)
        check("columns: the same rows as the list", sorted(everywhere) == sorted(titles(l, ".calm .card strong")), (sorted(everywhere), sorted(titles(l, ".calm .card strong"))))
        counts = [int(x) for x in f.locator(".tabs b").all_inner_texts()]
        group = titles(l, "#asked .card")
        lane = lambda k: int(l.locator(f".lane.{k} h2 b").first.inner_text())
        mine = dict((s, sum(1 for i in api("GET", "items") if i["title"] in titles(l, "#asked .card strong") and i["state"] == s)) for s in ("building", "queued", "answered", "done"))
        check("the numbers are equal in both views, with what was asked for counted where it stands",
              counts == [lane("ask"), lane("working") + mine["building"], lane("next") + mine["queued"] + mine["answered"] + int(l.locator(".lane.rep h2 b").first.inner_text() if l.locator(".lane.rep").count() else 0), lane("done") + mine["done"]], (counts, mine, len(group)))
        why = dict(f.locator(".lane.next .set>a.card").evaluate_all("l => l.map((e) => [e.querySelector('strong').textContent, e.querySelector('small')?.textContent ?? ''])"))
        check("columns: each waiting card says why", why.get("Column ask1") == "Painter has not started it" and why.get("Plain waiting row") == "Next in line at Builder", why)
        ups = f.locator(".lane.working .lh .ups button")
        head, lane_box, button = f.locator(".lane.working h2").bounding_box(), f.locator(".lane.working").bounding_box(), ups.bounding_box()
        tops = f.evaluate("[...document.querySelectorAll('.cols .lane h2')].map((e) => Math.round(e.getBoundingClientRect().y))")
        check("wide columns: the button ends the Working heading, 44 px, and the headings stay in line", ups.is_visible() and button["height"] >= 44 and button["width"] >= 44 and abs(button["x"] + button["width"] - lane_box["x"] - lane_box["width"]) <= 1
              and abs(button["y"] + button["height"] / 2 - head["y"] - head["height"] / 2) <= 1 and len(set(tops)) == 1, (button, head, lane_box, tops))
        shot(f, "columns-1440")
        for w, h in ((320, 568), (390, 844)):
            n = lanes(w, h)
            n.locator(".tabs a").nth(1).click(); n.wait_for_timeout(700); u, c = n.locator(".ups button").bounding_box(), n.locator(".lane.working .card").first.bounding_box()
            check(f"{w} columns: the button stands over the Working cards, at their right end", n.locator(".ups button:visible").count() == 1 and u["height"] >= 44 and abs(u["x"] + u["width"] - c["x"] - c["width"]) <= 1 and u["y"] + u["height"] <= c["y"] + 1 and sideways(n) <= 0 and not n.errs, (u, c, sideways(n), n.errs))
            shot(n, f"columns-{w}"); n.context.close()
        f.context.close(); l.context.close()
        for i in ("old", "ask1", "ask2", "late", "fin1", "fin2"): api("DELETE", "items/" + i)

        go(g, "/")
        check("the tile takes the place of the sessions tile", g.locator(".tile.asked").count() == 1 and not g.locator(".tile.work").count())
        check("three rows, newest first, and All", titles(g, ".tile.asked .r strong") == ["Your newest tasks on top", "User stats", "Clean up old sessions"] and g.locator(".tile.asked .more-of").get_attribute("href") == "/all#asked", titles(g, ".tile.asked .r strong"))
        g.locator(".tile.asked .more-of").click(); g.wait_for_timeout(500); check("All goes to the group", g.url.endswith("/all#asked") and g.locator("#asked").is_visible(), g.url)

        before = api("GET", "items/d")
        go(g); g.locator("#asked summary").click(); g.locator("#asked a[href='/t/d']").click(); g.wait_for_selector(".peek.in"); g.wait_for_timeout(300)
        after = api("GET", "items/d")
        check("the side panel marks a finished one as opened", after.get("viewed", 0) > 0 and (after["version"], after["updated"]) == (before["version"], before["updated"]), after)
        go(g); check("so it goes to Done", not g.locator("#asked a[href='/t/d']").count() and g.locator(".lane.done a[href='/t/d']").count() == 1)
        task("d2", "done", "Second finished one", asked=True); go(g, "/t/d2"); go(g)
        check("so does its page", not g.locator("#asked a[href='/t/d2']").count() and g.locator(".lane.done a[href='/t/d2']").count() == 1)
        go(g, "/t/b"); check("an open one is left alone", "viewed" not in api("GET", "items/b"))

        go(g, "/t/g")
        again = g.get_by_role("link", name="Start it again")
        check("a task whose session is closed has one button", again.count() == 1 and again.bounding_box()["height"] >= 44, again.count())
        shot(g, "closed")
        sent = len([1 for _ in (api("GET", "messages?after=0") or [])])
        again.click(); g.wait_for_timeout(600)
        check("it opens Chat with the words filled in", g.url.startswith(BASE + "/chat?say=") and g.locator("form.talk textarea").input_value() == "Start a new session for: Events page: two fixes (g)", (g.url, g.locator("form.talk textarea").input_value()))
        check("and sends nothing", len(api("GET", "messages?after=0")) == sent)
        go(g, "/t/s"); check("no button when its session is open", not g.get_by_role("link", name="Start it again").count())
        go(g, "/chat?say=" + urllib.parse.quote("</textarea><b>x</b>" + "y" * 600))
        check("filled-in words are cut and stay words", g.locator("form.talk textarea").input_value() == ("</textarea><b>x</b>" + "y" * 600)[:500] and not g.locator("form.talk b:text-is('x')").count(), g.locator("form.talk textarea").input_value()[:60])
        f = page(js=False); go(f, "/chat?say=Hello"); check("without scripts too", f.locator("form.talk textarea").input_value() == "Hello"); f.context.close()

        asked = lambda: [m for m in api("GET", "messages?after=0") if m["text"] == "Ask all sessions for an update"]
        go(g); ups = g.locator("#asked .ups button")
        check("the button stands at the right of the heading", ups.inner_text() == "Ask for updates" and ups.bounding_box()["height"] >= 44 and abs(ups.bounding_box()["x"] + ups.bounding_box()["width"] - g.locator("#asked .card time").first.bounding_box()["x"] - g.locator("#asked .card time").first.bounding_box()["width"]) <= 1, ups.bounding_box())
        ups.click(); g.wait_for_timeout(600)
        check("one message in Chat, and it says Asked", len(asked()) == 1 and ups.inner_text() == "Asked" and ups.is_disabled() and g.url.endswith("/all"), (asked(), g.url))
        web("/updates", {}); check("a second press does nothing new", len(asked()) == 1)

        api("POST", "sessions", {"machine": {"id": "testmachine1", "name": "Laptop"}, "ended": [], "sessions": []})
        for i in list(made): task(i, "done") if i in ("new", "s", "g", "h", "b", "n", "p", "w1", "w2", "q") else None
        go(g); check("nothing open: no button", not g.locator(".ups").count())
        check("no script errors", not g.errs, g.errs)
        b.close()
finally:
    for i in made: api("DELETE", "items/" + i)
    home.cleanup()
print("FAILED" if fails else "ALL PASS", fails)
sys.exit(bool(fails))
