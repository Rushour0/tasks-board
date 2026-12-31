"""A question with a plan: what "review ask" refuses, the short and the full page, the switch and what is remembered. Needs an empty local board.
Usage: BASE=http://localhost:8799 uv run --with playwright==1.58.0 python test/plan.py   (OUT=<folder> keeps pictures)"""
import glob, hashlib, hmac, json, os, subprocess, sys, tempfile, urllib.error, urllib.parse, urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
BASE, CONF, OUT = os.environ.get("BASE", "http://localhost:8799"), Path.home() / ".config/review-board", os.environ.get("OUT")
assert "localhost" in BASE, "local board only"
PUB = (CONF / "publish.key").read_text().strip()
COOKIE = hmac.new((CONF / "view.key").read_text().strip().encode(), b"tasks-board-session-v1", hashlib.sha256).hexdigest()
exe = [f for f in glob.glob(os.path.expanduser("~/Library/Caches/ms-playwright/chromium_headless_shell-1208/*/*")) if os.path.basename(f) in ("chrome-headless-shell", "headless_shell")][0]
fails, made = 0, set()


def check(name, ok, more=""):
    global fails
    fails += not ok
    print("ok  " if ok else "FAIL", name, "" if ok else str(more)[:600])


def api(method, path, d=None):
    r = urllib.request.Request(BASE + "/api/" + path, method=method, data=None if d is None else json.dumps(d).encode(), headers={"authorization": "Bearer " + PUB})
    try:
        with urllib.request.urlopen(r, timeout=20) as out:
            return json.loads(out.read() or b"null")
    except urllib.error.HTTPError as e:
        return {"code": e.code}


def web(path):
    with urllib.request.urlopen(urllib.request.Request(BASE + path, headers={"cookie": "board=" + COOKIE}), timeout=20) as out:
        return out.read().decode()


PLAN = {"problem": "Two recipes can need the same thing.", "example": "The soup needs 2 onions and the curry needs 3. Today the list shows onions twice, and people buy only the first.",
        "builds": "When you add a recipe, the list looks for things it already has and treats them your way.",
        "ways": [{"gain": "One onion line, 5 in all.", "cost": "You no longer see which recipe needs how many.", "when": "you shop for the whole week at once."},
                 {"gain": "Each recipe stays whole.", "cost": "Onions show up twice, so you may buy too few.", "when": "you shop for one dinner at a time."}],
        "difference": "One list is quicker in the shop. Separate lists are easier when you cook.",
        "more": [{"title": "How it works, step by step", "text": "You add a recipe.\nThe list looks for doubles."}, {"title": "If it goes wrong", "text": "Press Undo and the list is as it was."}]}
ASK = {"state": "review", "project": "Recipe site", "title": "How should the shopping list handle doubles?", "summary": "Two recipes can both need onions. Merge them, or keep them apart?",
       "options": ["Merge into one line", "Keep apart, per recipe"], "pick": 0, "why": "most people here shop once a week", "body": "Units differ.", "research": "212 recipes read.", "silent": True}


def item(i, **k):
    made.add(i); api("DELETE", "items/" + i)
    return api("PUT", "items/" + i, {**ASK, "plan": PLAN, **k})


# ---- the command: its own home, so nothing of the person's own is written, with only the key linked in ----
home = tempfile.TemporaryDirectory()
(Path(home.name) / ".config/review-board").mkdir(parents=True)
(Path(home.name) / ".config/review-board/publish.key").symlink_to(CONF / "publish.key")
research = Path(home.name) / "r.md"; research.write_text("Read the recipes and tried both ways by hand. " * 10)
planfile = Path(home.name) / "p.json"


def ask(*more, options=("Merge into one line", "Keep apart, per recipe"), plan=None, i="cli", pick=True):
    made.add(i)
    if plan is not None:
        planfile.write_text(plan if isinstance(plan, str) else json.dumps(plan))
    a = ["ask", i, "--title", "Doubles?", "--summary", "Merge or keep apart.", "--project", "Recipe site", "--why", "Fewer lines.", "--research-file", str(research),
         *[x for o in options for x in ("--option", o)], *(["--pick", "1"] if pick else []), *(["--plan-file", str(planfile)] if plan is not None else []), *more]
    return subprocess.run([sys.executable, str(ROOT / "bin/review"), *a], capture_output=True, text=True, stdin=subprocess.DEVNULL, env={**os.environ, "HOME": home.name, "REVIEW_BOARD_URL": BASE, "REVIEW_SILENT": "1"})


words = lambda n: " ".join(["word"] * n)
with_ = lambda **k: {**PLAN, **k}
way = lambda **k: [{**PLAN["ways"][0], **k}, PLAN["ways"][1]]


def refused(name, needle, **k):
    r = ask(**k)
    check(f"refused: {name}", r.returncode != 0 and needle in r.stderr and not r.stdout, r.stderr or r.stdout)


if api("GET", "items"): sys.exit("This board has tasks in it. Use an empty one.")
try:
    refused("two ways and no plan, with both ways out of it named", "--plan-file F.json, see review --help) so")
    check("and it says --small", "--small" in ask().stderr)
    check("--small sends it without one", ask("--small").returncode == 0 and "plan" not in api("GET", "items/cli"))
    check("a way out is no second way", ask(options=("Merge into one line", "Not now")).returncode == 0)
    r = ask("--plan", options=("Merge into one line", "Not now"))
    check("refused: --plan asks for one anyway", r.returncode != 0 and "add the plan" in r.stderr, r.stderr)
    check("a release needs none", ask("--yes", "Put the list live", options=("Not now", "Change something"), pick=False).returncode == 0)
    said = lambda yes: "--send-file" in ask("--yes", yes, options=("Not now", "Change something"), pick=False).stderr
    check("a yes for a mail or message without --send-file: the command says how to show it", said("Send the mail to Mia") and said("Post the comment on 42") and not said("Put the list live"))
    body = Path(home.name) / "review.md"; body.write_text("PR: [PR 4](https://example.com/pull/4)\n\nSmall change.\n\n## Approve\nFine.\n\n## Comments\n")
    check("a code review needs none", ask("--body-file", str(body), options=("Post it", "Change it")).returncode == 0)
    r = ask(plan=PLAN)
    sent = api("GET", "items/cli")
    check("with a plan it is sent, and kept whole", r.returncode == 0 and sent.get("plan") == PLAN, (r.stderr, sent.get("plan")))
    check("asking again without one takes it away", ask("--small").returncode == 0 and "plan" not in api("GET", "items/cli"))
    refused("not JSON", "cannot be read as JSON", plan="{nope")
    for field in ("problem", "example", "builds", "difference"):
        refused(f"no {field}", f"plan: {field} is missing", plan={k: v for k, v in PLAN.items() if k != field})
    refused("no ways", "plan: ways has 0, it needs one per --option (2)", plan={k: v for k, v in PLAN.items() if k != "ways"})
    refused("one way for two answers", "plan: ways has 1", plan=with_(ways=PLAN["ways"][:1]))
    for k in ("gain", "cost", "when"):
        refused(f"a way without {k}", f"plan: way 1 {k} is missing", plan=with_(ways=way(**{k: " "})))
        refused(f"a long {k}", f"plan: way 1 {k} is 21 words, 20 at most", plan=with_(ways=way(**{k: words(21)})))
    refused("problem and example too long", "plan: problem and example are 61 words together, 60 at most", plan=with_(problem=words(30), example=words(31)))
    refused("builds too long", "plan: builds is 41 words, 40 at most", plan=with_(builds=words(41)))
    refused("difference too long", "plan: difference is 31 words, 30 at most", plan=with_(difference=words(31)))
    refused("a long part", "plan: more 1 text is 121 words, 120 at most", plan=with_(more=[{"title": "Long", "text": words(121)}]))
    refused("a part without a title", "plan: more 1 title is missing", plan=with_(more=[{"text": "Text."}]))
    refused("five parts", "plan: more has 5 parts, 4 at most", plan=with_(more=[{"title": "T", "text": "x"}] * 5))
    r = ask(plan=with_(ways=[PLAN["ways"][0], {}]), options=("Merge into one line", "Change something")); kept = api("GET", "items/cli").get("plan") or {}
    check("an answer that is no way needs no gain or cost", r.returncode == 0 and "gain" in kept["ways"][0] and not any(kept["ways"][1].values()), (r.stderr, kept))
    page = web("/t/cli"); check("and has no empty lines under it", page.count('class="pl pl-s"') == 1 and "Why one way" in page)
    r = ask(plan={"builds": words(41), "ways": [{}, {}]}, pick=False)
    check("every fault at once", all(n in r.stderr for n in ("problem is missing", "example is missing", "builds is 41", "difference is missing", "way 1 gain is missing", "way 2 when is missing", "--pick is needed")), r.stderr)
    at = with_(problem=words(30), example=words(30), builds=words(40), difference=words(30), ways=way(gain=words(20)), more=[{"title": "T", "text": words(120)}] * 4)
    check("at the limits it goes", ask(plan=at).returncode == 0)
    check("no --more is fine", ask(plan={k: v for k, v in PLAN.items() if k != "more"}).returncode == 0)
    shown = subprocess.run([sys.executable, str(ROOT / "bin/review"), "--help"], capture_output=True, text=True).stdout
    check("the help says what to do with a question back", "question back" in shown and "same ID" in shown and "--plan-file" in shown)
    api("DELETE", "items/cli")

    # ---- the API: still takes an ask without a plan, and old rows look as before ----
    item("old", plan=None)
    page = web("/t/old")
    check("without a plan the page is as it was", 'class="sw' not in page and "<summary>Tell me more</summary>" in page and '"pl ' not in page and 'placeholder="Say something else"' in page and "What was checked</h2>" in page)
    item("half", plan={**PLAN, "ways": PLAN["ways"][:1]})
    check("a plan that does not fit the answers is no plan", "plan" not in api("GET", "items/half") and 'class="sw' not in web("/t/half"))
    item("again"); api("PUT", "items/again", {"state": "review", "options": ["Yes", "No"], "silent": True})
    check("new answers without a plan drop the old one", "plan" not in api("GET", "items/again"))
    for i in ("old", "half", "again"): api("DELETE", "items/" + i)

    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=exe)
        def screen(w=390, h=844, scheme="dark", js=True):
            c = b.new_context(viewport={"width": w, "height": h}, has_touch=w < 700, is_mobile=w < 700, java_script_enabled=js, color_scheme=scheme, service_workers="block", reduced_motion="reduce")
            c.add_cookies([{"name": "board", "value": COOKIE, "url": BASE}]); g = c.new_page(); g.errs, g.loads = [], 0
            g.on("pageerror", lambda e: g.errs.append(str(e))); g.on("domcontentloaded", lambda _: setattr(g, "loads", g.loads + 1)); g.set_default_timeout(8000); return g
        def go(g, path): g.goto(BASE + path); g.wait_for_timeout(250); g.loads = 0
        press = lambda g, v: (g.locator(f".sw button[value={v}]").tap() if g.viewport_size["width"] < 700 else g.locator(f".sw button[value={v}]").click(), g.wait_for_timeout(250))
        seen = lambda g: g.locator("main").inner_text()
        folds = lambda g: g.locator("main .folds summary").evaluate_all("l => l.filter((e) => e.checkVisibility()).map((e) => e.textContent)")
        wide = lambda g: g.evaluate("document.documentElement.scrollWidth - innerWidth")
        pressed = lambda g: g.locator(".sw button[aria-pressed=true]").all_inner_texts()
        NAMED = ["How it works, step by step", "If it goes wrong", "Pictures and more", "What was checked"]
        costs = [w["cost"] for w in PLAN["ways"]]
        item("plan", facts={"risk": "Old lists change"})
        for scheme in ("dark", "light"):
            for w, h in ((320, 568), (390, 844), (1440, 900)):
                g, n = screen(w, h, scheme), f"{w} {scheme}"
                api("PUT", "items/other", {**ASK, "plan": None}); made.add("other")
                go(g, "/t/plan"); press(g, "short") if pressed(g) != ["Short"] else None
                t = seen(g)
                check(f"{n}: Short has the summary, gain and cost under each answer, and the risk", "Two recipes can both need onions" in t and "Suggested: most people here shop once a week. One onion line, 5 in all. You no longer see" in t and all(c in t for c in costs) and "Old lists change" in t and "The problem" not in t and "Pick it when" not in t, t)
                check(f"{n}: Short has one row for more", folds(g) == ["Tell me more", "Remind me later"], folds(g))
                check(f"{n}: nothing of the parts shows before that", not g.locator(".parts .body").evaluate_all("l => l.filter((e) => e.checkVisibility()).length"))
                top = g.evaluate("scrollY + document.querySelector('.all').getBoundingClientRect().top"); g.locator(".all summary").click(); was = g.evaluate("scrollY")
                check(f"{n}: it opens the named parts, what was checked last", folds(g) == ["Tell me more", *NAMED, "Remind me later"], folds(g))
                reads = lambda: g.locator(".parts details").evaluate_all("l => l.map((d) => d.open && d.querySelector('.body').checkVisibility())")
                check(f"{n}: only the first of them is open", reads() == [True] + [False] * (len(NAMED) - 1), reads())
                g.wait_for_timeout(250); check(f"{n}: the row stays where it was", abs(g.evaluate("scrollY + document.querySelector('.all').getBoundingClientRect().top") - top) < 1 and g.evaluate("scrollY") == was)
                if OUT: g.locator(".all").scroll_into_view_if_needed(); g.evaluate("document.querySelector('.all').scrollIntoView()"); g.screenshot(path=f"{OUT}/more-{w}-{scheme}.png")
                g.locator(".parts summary").first.click(); check(f"{n}: it can be closed", not any(reads()), reads()); g.locator(".parts summary").first.click()
                g.locator(".all summary").click()
                boxes = [g.locator(f".sw button[value={v}]").bounding_box() for v in ("short", "full")]
                check(f"{n}: a group of two buttons, 44 px high", g.locator(".sw[role=group] button[aria-pressed]").count() == 2 and all(x["height"] >= 44 and x["width"] >= 44 for x in boxes), boxes)
                check(f"{n}: the box asks for a question too", g.locator("textarea[name=note]").get_attribute("placeholder") == "Ask, or say something else")
                check(f"{n}: Short fits the width", wide(g) <= 0, wide(g))
                if OUT: g.screenshot(path=f"{OUT}/short-{w}-{scheme}.png")
                g.locator("textarea[name=note]").fill("what is a double?")
                g.locator(".sw button[value=full]").focus(); g.keyboard.press("Enter"); g.wait_for_timeout(250)
                t = seen(g)
                check(f"{n}: Full has the problem, what gets built and why two ways", all(x in t for x in ("The problem", "The soup needs 2 onions", "What gets built", "Why two ways", "Suggested: most people", "You get: One onion line", "Pick it when you shop for one dinner")) and "Two recipes can both need onions" not in t, t)
                gap = g.evaluate("(() => { const b = (s) => document.querySelector(s).getBoundingClientRect(); return [b('.facts').top - b('.pt p:last-child').bottom, b('form.answer').top - b('.facts').bottom]; })()")
                check(f"{n}: Full has room between the words, the facts and the answers", all(12 <= x <= 28 for x in gap), gap)
                check(f"{n}: Full has the parts in view", folds(g) == [*NAMED, "Remind me later"], folds(g))
                check(f"{n}: the risk and each cost are in Full too", "Old lists change" in t and all(c in t for c in costs), t)
                check(f"{n}: no page was loaded, focus and typed words stay", g.loads == 0 and pressed(g) == ["Full"] and g.evaluate("document.activeElement.value") == "full" and g.locator("textarea[name=note]").input_value() == "what is a double?", (g.loads, pressed(g)))
                check(f"{n}: Full fits the width", wide(g) <= 0, wide(g))
                if OUT: g.screenshot(path=f"{OUT}/full-{w}-{scheme}.png", full_page=True)
                if OUT: g.screenshot(path=f"{OUT}/full-view-{w}-{scheme}.png")
                g.reload(); g.wait_for_timeout(250); check(f"{n}: still Full after a reload", pressed(g) == ["Full"] and "The problem" in seen(g))
                item("second"); go(g, "/t/second"); check(f"{n}: and on every other page with a plan", pressed(g) == ["Full"] and "Why two ways" in seen(g))
                go(g, "/t/other"); check(f"{n}: none on a page without one", not g.locator(".sw").count())
                go(g, "/t/plan"); press(g, "short"); go(g, "/t/second"); check(f"{n}: back to Short, for all", pressed(g) == ["Short"] and "The problem" not in seen(g))
                api("DELETE", "items/second"); api("DELETE", "items/other")
                check(f"{n}: no script errors", not g.errs, g.errs); g.context.close()

        # Home: the question that needs an answer, with the switch and no added height
        g = screen(); go(g, "/")
        row = lambda: (g.locator("main .from").bounding_box()["height"], g.locator("main h1").bounding_box()["y"])
        with_switch = row()
        item("plan", plan=None); go(g, "/"); without = row(); item("plan", facts={"risk": "Old lists change"}); go(g, "/")
        check("Home: the switch takes no height of its own", g.locator(".sw").count() == 1 and abs(with_switch[0] - without[0]) <= 0.5 and abs(with_switch[1] - without[1]) <= 0.5, (with_switch, without))
        press(g, "full"); check("Home: it works there too", g.loads == 0 and "The problem" in seen(g))
        if OUT: g.screenshot(path=f"{OUT}/home-full-390.png")
        press(g, "short"); g.context.close()

        # The sheet over the list shows Short and leads to the page for Full, whatever is remembered
        for w, h in ((320, 568), (1440, 900)):
            api("DELETE", "items/plan"); item("plan"); g = screen(w, h); go(g, "/t/plan"); press(g, "full"); go(g, "/all")
            g.locator(".lane.ask a.card[href='/t/plan']").click(); g.locator(".peek.in").wait_for(); g.wait_for_timeout(400)
            t = g.locator(".peek").inner_text()
            check(f"{w}: the sheet is Short, with Open for the rest", not g.locator(".peek .sw").count() and "One onion line" in t and costs[1] in t and "The problem" not in t and "Pick it when" not in t and g.locator(".peek .pk-head a").get_attribute("href") == "/t/plan", t)
            check(f"{w}: and fits", wide(g) <= 0 and g.locator(".peek .pk-body").evaluate("e => e.scrollWidth - e.clientWidth") <= 0)
            if OUT: g.screenshot(path=f"{OUT}/sheet-{w}.png")
            g.locator(".peek .opt.pick").click(); g.wait_for_function("() => !document.querySelector('.peek')")
            check(f"{w}: an answer from the sheet goes as ever", g.loads == 0 and "You said" in web("/t/plan"), g.loads)
            go(g, "/t/plan"); t = seen(g)
            check(f"{w}: once answered there is no switch, and the plan is under Details", not g.locator(".sw").count() and folds(g)[0] == "Details" and "The problem" in g.locator("main details .body").first.text_content() and "If it goes wrong" in g.locator("main details .body").first.text_content(), folds(g))
            g.context.close()

        # A question back is an answer without a choice
        item("plan"); g = screen(); go(g, "/t/plan"); g.locator("textarea[name=note]").fill("What is a double?"); g.locator(".answer .send").tap(); g.wait_for_url("**/?sent=plan*")
        check("a question typed in the box is an answer without a choice", "What is a double?" in web("/t/plan")); g.context.close()

        # Without scripts
        item("plan"); n = screen(js=False); go(n, "/t/plan"); press(n, "short") if pressed(n) != ["Short"] else None
        press(n, "full"); n.wait_for_load_state(); check("without scripts: Full, on the same page", n.url == BASE + "/t/plan" and pressed(n) == ["Full"] and "The problem" in seen(n), (n.url, pressed(n)))
        go(n, "/t/plan"); check("without scripts: remembered", pressed(n) == ["Full"])
        go(n, "/"); press(n, "short"); n.wait_for_load_state(); check("without scripts: from Home it comes back Home", n.url == BASE + "/" and pressed(n) == ["Short"] and "One onion line" in seen(n), n.url)
        item("newer", title="A newer one"); go(n, "/?at=1"); title = n.locator("h1").inner_text(); press(n, "full"); n.wait_for_load_state()
        check("without scripts: and to the same question", n.locator("h1").inner_text() == title, (title, n.locator("h1").inner_text(), n.url)); press(n, "short")
        r = n.request.post(BASE + "/t/plan/view", form={"view": "full"}, headers={"origin": "https://example.com"}, max_redirects=0)
        check("another site cannot press it", r.status == 403); n.context.close()

        # Everything in a plan is text
        bad = '<img src=x onerror="window.pwned=1">'
        item("plan", plan={**PLAN, **{k: bad + k for k in ("problem", "example", "builds", "difference")}, "ways": [{k: bad + k for k in ("gain", "cost", "when")}] * 2, "more": [{"title": bad + "title", "text": bad + "text"}]}, why=bad)
        g = screen(); go(g, "/t/plan")
        for v in ("full", "short"):
            press(g, v)
            check(f"{v}: html in a plan stays text", not g.locator("main img").count() and not g.evaluate("window.pwned") and "<img src=x" in seen(g))
        t = web("/t/plan/peek") + web("/t/plan") + web("/all") + web("/")
        check("nowhere as markup", bad not in t, t[max(0, t.find(bad) - 200):][:300])
        g.context.close()
        b.close()
finally:
    for i in made: api("DELETE", "items/" + i)
    home.cleanup()
print("FAILED" if fails else "ALL PASS", fails)
raise SystemExit(bool(fails))
