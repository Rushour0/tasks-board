"""A mail or message that waits for the typed yes: the command, the cleaning, the page, changes by hand, the yes and the copy to send.
Needs an empty local board (test/all.py starts one).
Usage: BASE=http://localhost:8799 uv run --with playwright==1.58.0 python test/real_look.py   (OUT=<folder> keeps pictures)"""
import glob, hashlib, hmac, json, os, shutil, struct, subprocess, sys, tempfile, time, urllib.error, urllib.parse, urllib.request, zlib
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
BASE, CONF, OUT = os.environ.get("BASE", "http://localhost:8799"), Path.home() / ".config/review-board", os.environ.get("OUT")
assert "localhost" in BASE, "local board only"
PUB = (CONF / "publish.key").read_text().strip()
COOKIE = hmac.new((CONF / "view.key").read_text().strip().encode(), b"tasks-board-session-v1", hashlib.sha256).hexdigest()
exe = os.environ.get("CHROME_BIN") or [f for f in glob.glob(os.path.expanduser("~/Library/Caches/ms-playwright/chromium_headless_shell-1208/*/*")) if os.path.basename(f) in ("chrome-headless-shell", "headless_shell")][0]
fails, made = 0, set()


def check(name, ok, more=""):
    global fails
    fails += not ok
    print("ok  " if ok else "FAIL", name, "" if ok else str(more)[:700])


# The cleaner and the message model, without a board.
node = subprocess.run(["node", "test/clean.mjs"], cwd=ROOT, capture_output=True, text=True)
print(node.stdout, end="")
check("the node tests of the cleaner ran to the end", node.returncode == 0 or "FAIL" in node.stdout, node.stderr)


def api(method, path, d=None, raw=None):
    r = urllib.request.Request(BASE + "/api/" + path, method=method, data=raw if raw is not None else None if d is None else json.dumps(d).encode(), headers={"authorization": "Bearer " + PUB})
    try:
        with urllib.request.urlopen(r, timeout=30) as out:
            body = out.read()
            return body if "/mail/" in path and method == "GET" else json.loads(body or b"null")
    except urllib.error.HTTPError as e:
        return {"code": e.code, "error": e.read().decode()[:300]}


class Stay(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a): return None


def web(path, form=None, origin=BASE, signed=True):
    """The signed-in browser, without following redirects: status, where it leads, the page."""
    h = {**({"cookie": "board=" + COOKIE + "; layout=list"} if signed else {}), **({"origin": origin} if form is not None else {})}
    r = urllib.request.Request(BASE + path, data=None if form is None else urllib.parse.urlencode(form).encode(), headers=h)
    try:
        with urllib.request.build_opener(Stay).open(r, timeout=30) as out:
            return out.status, "", out.read().decode("utf-8", "replace"), out.headers
    except urllib.error.HTTPError as e:
        return e.code, e.headers.get("location") or "", e.read().decode(), e.headers


get = lambda i: api("GET", "items/" + i)


def later(i):
    """As a session sees it: an answer shows only once its undo time is over."""
    time.sleep(8.3)
    return get(i)
HOME = Path(tempfile.mkdtemp(prefix="board-home-"))
(HOME / ".config/review-board").mkdir(parents=True)
(HOME / ".config/review-board/publish.key").write_text(PUB)
(HOME / ".config/review-board/config.json").write_text(json.dumps({"mail": {"check": False}}))  # odd mails on purpose; the check is test/defaults.py's
CLI_ENV = {**os.environ, "HOME": str(HOME), "REVIEW_BOARD_URL": BASE, "REVIEW_SILENT": "1", "TMPDIR": str(HOME)}
command = lambda *a: subprocess.run([sys.executable, str(ROOT / "bin/review"), *a], capture_output=True, text=True, env=CLI_ENV, timeout=60)


def picture(w=520, h=300):
    """Three blocks and some lines, as a png."""
    px = [[(242, 247, 244)] * w for _ in range(h)]
    def fill(x0, y0, x1, y1, c):
        for y in range(y0, y1):
            px[y][x0:x1] = [c] * (x1 - x0)
    for n, c in enumerate([(232, 161, 90), (143, 192, 139), (217, 105, 95)]):
        fill(33 + n * 159, 33, 172 + n * 159, 136, c)
    for y, right in ((160, 486), (204, 331), (248, 411)):
        fill(33, y, right, y + 24, (209, 218, 213) if y == 160 else (223, 231, 227))
    raw = b"".join(b"\0" + bytes(v for p in row for v in p) for row in px)
    chunk = lambda kind, data: struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")


WORK = HOME / "mail"
WORK.mkdir()
(WORK / "week.png").write_bytes(picture())
PDF = b"%PDF-1.4\n" + b"made up " * 30000
(WORK / "Week plan.pdf").write_bytes(PDF)
HTML = """<p>Hi Mia,</p>
<p>The new recipe page is live. Please reload it first.</p>
<p><a href="https://example.org/find" style="display:inline-block;border:2px solid #c2500c;border-radius:8px;padding:12px 22px;color:#c2500c;font-weight:bold;text-decoration:none">Open the page</a></p>
<h3 style="border-bottom:2px solid #c2500c;padding:8px 0 12px;color:#14323c;font-size:18px">What to try</h3>
<p><img src="cid:week" alt="The new page" width="260"></p>
<p><b>Find by ingredient</b><br>Type two things you have at home. You see what you can cook.</p>
<p style="padding-top:12px">If you want changes, please send them by Friday.</p>
<p>Best regards,<br>Sam</p>"""
MAIL = {"kind": "mail", "from": "Sam Hill <sam@example.org>", "to": ["mia@example.org"], "cc": ["leo@example.org"], "subject": "Recipe site: what is new this week",
        "html": HTML, "inline": {"week": "week.png"}, "attachments": ["Week plan.pdf"]}


def send_file(name="mail.json", **changes):
    f = WORK / name
    f.write_text(json.dumps({k: v for k, v in {**MAIL, **changes}.items() if v is not None}))
    return str(f)


def ask(i, file=None, *more, title="Send the week mail to Mia?"):
    made.add(i)
    return command("ask", i, "--project", "Recipe site", "--title", title, "--summary", "The page is live and Mia tests it.", "--yes", "Send the mail to Mia",
                   "--send-file", file or send_file(), *more)


SLACK = {"kind": "slack", "from": "Sam Hill", "where": "recipe-site", "text": "<@U1|Mia Lind> the new recipe page is live.\n\nCan you try `two ingredients` in the search box and tell me what is odd? Friday is fine.\n\n<https://example.org/find|example.org/find>"}
GITHUB = {"kind": "github", "from": "samhill", "where": "Search by ingredient #42", "text": "Looks good. One thing before this goes in:\n\n`find()` returns nothing when a word ends with a space. Can you trim it first?\n\nThe rest is fine for me."}
JIRA = {"kind": "jira", "from": "Sam Hill", "where": "FOOD-12 Search by ingredient", "text": "**Done.** The search page is live.\n\n- two words work\n- [the page](https://example.org/find) loads fast\n\nOne thing is left: the empty result."}


def other(i, message):
    made.add(i)
    f = WORK / f"{i}.json"
    f.write_text(json.dumps(message))
    return command("ask", i, "--project", "Recipe site", "--title", f"Post this on {message['kind']}?", "--summary", "Mia waits for it.", "--yes", "Post it now", "--send-file", str(f))


if api("GET", "items"):
    sys.exit("This board has tasks in it. Use an empty one.")
try:
    # ---- the command ----
    for name, changes, has in [("a missing cid", {"inline": {}}, "cid:week"), ("a file that is not there", {"attachments": ["nope.pdf"]}, "no such file"), ("a bad address", {"cc": ["leo"]}, "not an address in cc"),
                               ("an unused picture", {"html": "<p>x</p>"}, "not shown"), ("nobody to get it", {"to": [], "cc": []}, "someone in to"), ("a field nobody sees", {"reply_to": "x@example.org"}, "unknown field")]:
        r = ask("bad", send_file("bad.json", **changes))
        check(f"command: {name} is refused and nothing is put up", r.returncode and has in r.stderr and get("bad").get("code") == 404, r.stderr)
    r = command("ask", "bad", "--project", "Recipe site", "--title", "t", "--summary", "s", "--send-file", send_file())
    check("command: without --yes nothing goes up", r.returncode and "--yes" in r.stderr, r.stderr)
    r = ask("m", send_file("dirty.json", html=HTML + '<script>x()</script><img src="https://example.net/t.gif"><style>p{}</style>'), "--why", "Mia asked for it.")
    check("command: it goes up, with a link, and says what was taken out", r.returncode == 0 and r.stdout.strip().endswith("/t/m") and "a script" in r.stderr and "a picture from outside" in r.stderr and "a style block" in r.stderr, (r.stdout, r.stderr))
    r = ask("m", None, "--why", "Mia asked for it.")
    i = get("m")
    check("command: --send-file alone is enough, and Don't send is there", r.returncode == 0 and i["state"] == "review" and i["yes"] == "Send the mail to Mia" and i["options"] == ["Don't send"] and i["pick"] is None, (r.stderr, i))
    check("kept cleaned, the files by what is in them", "<script" not in i["send"]["html"] and i["send"]["attachments"][0] == {"name": "Week plan.pdf", "type": "application/pdf", "size": len(PDF), "sha": hashlib.sha256(PDF).hexdigest()} and i["send"]["inline"][0]["type"] == "image/png", i["send"])
    r = command("ask", "alias", "--project", "Recipe site", "--title", "t", "--summary", "s", "--yes", "Send that one", "--mail-file", send_file()); made.add("alias")
    check("command: --mail-file is the same", r.returncode == 0 and get("alias")["send"]["subject"] == MAIL["subject"], r.stderr); api("DELETE", "items/alias")
    r = command("sent-copy", "m")
    check("no copy to send before the yes", r.returncode and "no typed yes" in r.stderr and api("GET", "items/m/send")["code"] == 409, r.stderr)
    check("and a mail is no review", api("GET", "items/m/review")["code"] == 404)
    sha = i["send"]["attachments"][0]["sha"]
    check("a file must be what its name says", api("PUT", "items/m/mail/" + "0" * 64, raw=b"other")["code"] == 400 and api("PUT", "items/m/mail/abc", raw=b"x")["code"] == 400)
    check("a mail that names a file the board does not have is refused", api("PUT", "items/x", {"state": "review", "title": "t", "yes": "Send it now", "send": {"kind": "mail", "from": "a@example.org", "to": ["b@example.org"], "subject": "s", "text": "t", "attachments": [{"name": "a.pdf", "type": "application/pdf", "size": 3, "sha": "1" * 64}]}})["code"] == 400)
    check("a send without the words for a yes is refused", api("PUT", "items/x", {"state": "review", "title": "t", "send": {**SLACK}})["code"] == 400 and api("PUT", "items/x", {"state": "building", "title": "t", "yes": "Send it now", "send": SLACK})["code"] == 400)
    got = web(f"/t/m/mail/{sha}")
    check("a file of a mail needs the sign-in, and opens by its real name", web(f"/t/m/mail/{sha}", signed=False)[0] == 401 and got[0] == 200 and got[3]["content-type"] == "application/pdf" and 'filename="Week plan.pdf"' in got[3]["content-disposition"] and web("/t/m/mail/" + "1" * 64)[0] == 404, got[3])
    # ---- nothing but the typed word on the mail's own page ----
    api("PUT", "items/m2", {"state": "building", "project": "Recipe site", "title": "Other", "yes": "Put it live"}); made.add("m2")
    home = web("/all")[2]
    check("no typed-yes box for a mail anywhere else", 'value="Send the mail to Mia"' not in home and 'value="Send the mail to Mia"' not in web("/chat")[2] and 'value="Put it live"' in home and 'href="/t/m"' in home, home.count("yes-box"))
    web("/yes", {"id": "m", "words": "Send the mail to Mia", "word": "yes"})
    web("/chat", {"text": "Send the mail to Mia"})
    check("the other yes routes and Chat do not take it", not get("m").get("typed") and get("m")["state"] == "review", get("m"))
    api("DELETE", "items/m2")

    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=exe)
        outside = []

        def screen(w=390, h=844, scheme="dark", js=True):
            c = b.new_context(viewport={"width": w, "height": h}, has_touch=w < 700, is_mobile=w < 700, color_scheme=scheme, service_workers="block", java_script_enabled=js, device_scale_factor=2 if OUT else 1)
            c.add_cookies([{"name": "board", "value": COOKIE, "url": BASE}, {"name": "layout", "value": "list", "url": BASE}])
            # Only what the browser really goes to fetch comes by here: what the rules block never does.
            c.route(lambda url: not url.startswith(BASE), lambda route: (outside.append(route.request.url), route.abort()))
            g = c.new_page(); g.errs = []; g.on("pageerror", lambda e: g.errs.append(str(e))); g.on("dialog", lambda d: (g.errs.append("dialog " + d.message), d.dismiss())); g.set_default_timeout(8000)
            return g

        def go(g, path="/t/m"):
            g.goto("about:blank"); g.goto(BASE + path); g.wait_for_timeout(700)

        shot = lambda g, n: OUT and g.screenshot(path=f"{OUT}/{n}.png")
        wide = "document.documentElement.scrollWidth - document.documentElement.clientWidth"
        inside = lambda g, js: g.evaluate("(js) => { const d = document.querySelector('.mframe').contentDocument; return new Function('d', js)(d); }", js)
        fits = lambda g: g.evaluate("(() => { const f = document.querySelector('.mframe'), d = f.contentDocument, m = d.getElementById('m'); return [f.getBoundingClientRect().height, m.getBoundingClientRect().height, m.getBoundingClientRect().right, f.clientWidth]; })()")

        def tap(g, words):
            """A finger on the words in the message, through the clear sheet over it."""
            x, y = inside(g, f"const e = [...d.querySelectorAll('[data-b], a, p, b')].filter((n) => n.textContent.includes({json.dumps(words)})).pop(), r = e.getBoundingClientRect(); return [r.x + Math.min(20, r.width / 2), r.y + r.height / 2]")
            g.locator(".mtap").scroll_into_view_if_needed()
            g.evaluate("([x, y]) => { const f = document.querySelector('.mframe').getBoundingClientRect(); scrollBy(0, f.y + y - innerHeight / 3); }", [x, y])
            f = g.locator(".mframe").bounding_box()
            g.mouse.click(f["x"] + x, f["y"] + y)
            g.wait_for_timeout(150)

        g = screen()
        go(g); shot(g, "390-dark-one-line")
        check("page: only the mail, not sent yet, white also in the dark", g.locator(".mst").inner_text() == "Not sent yet" and not g.locator(".tabbar").count() and g.evaluate("getComputedStyle(document.querySelector('main')).backgroundColor") == "rgb(255, 255, 255)" and g.locator("main h1").inner_text() == MAIL["subject"])
        head = g.locator(".mh").inner_text()
        check("page: from, to and cc are whole", all(a in head for a in ("Sam Hill", "sam@example.org", "to mia@example.org", "cc leo@example.org")), head)
        frame = g.locator(".mframe")
        check("frame: it may not run scripts, send forms or move the page", frame.get_attribute("sandbox") == "allow-same-origin", frame.get_attribute("sandbox"))
        check("frame: its own rules come first and allow nothing from outside", frame.get_attribute("srcdoc").startswith('<!doctype html><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="default-src &#39;none&#39;;'), frame.get_attribute("srcdoc")[:200])
        check("frame: the inline picture loads from this board", inside(g, "const i = d.images[0]; return i.complete && i.naturalWidth === 520 && i.src.startsWith(location.origin)") or inside(g, "return d.images[0].naturalWidth") == 520, inside(g, "return [d.images.length, d.images[0]?.src]"))
        h = fits(g)
        check("frame: as high as its words, nothing sideways", abs(h[0] - h[1]) <= 2 and h[2] <= h[3] + 1 and g.evaluate(wide) <= 0 and h[0] > 500, h)
        check("attachment: name and size, a tap opens it", "Week plan.pdf" in g.locator(".mfile").inner_text() and "240 KB" in g.locator(".mfile").inner_text() and g.locator(".mfile").get_attribute("href") == f"/t/m/mail/{sha}" and g.locator(".mfile").get_attribute("target") == "_blank", g.locator(".mfile").inner_text())
        box, main = g.locator(".mbar textarea"), g.locator(".mbar .send")
        check("bar: empty box, Send that cannot be pressed, in view", box.get_attribute("placeholder") == "yes, or a change" and main.inner_text() == "Send" and main.is_disabled() and main.is_visible() and main.bounding_box()["y"] + main.bounding_box()["height"] <= 844, main.bounding_box())
        labels = {}
        for word in ("yes", "Yes.", "YES!", "yes please", "yes, send", "no", "say Monday, not Friday", "y es", ""):
            box.fill(word); labels[word] = (main.inner_text(), main.is_disabled())
        check("bar: Send only for yes itself, else Change", labels == {"yes": ("Send", False), "Yes.": ("Send", False), "YES!": ("Send", False), "yes please": ("Change", False), "yes, send": ("Change", False), "no": ("Change", False), "say Monday, not Friday": ("Change", False), "y es": ("Change", False), "": ("Send", True)}, labels)
        box.fill("say Monday, not Friday"); shot(g, "390-dark-say-a-change"); box.fill("")
        g.locator(".mplus>summary").tap()
        pop = g.locator(".pop")
        check("plus: why, details and Don't send", "The page is live and Mia tests it." in pop.inner_text() and "Mia asked for it." in pop.inner_text() and "Details" in pop.inner_text() and pop.locator("button[name=choice]").inner_text() == "Don't send" and pop.bounding_box()["y"] >= 0, pop.inner_text())
        pop.locator("summary").tap(); check("plus: details say where the links go", "https://example.org/find" in pop.inner_text(), pop.inner_text()); shot(g, "390-dark-plus")
        g.locator("h1").tap(); check("plus: a tap elsewhere puts it away", not pop.is_visible())

        # ---- links ----
        tap(g, "Open the page")
        bar = g.locator(".medit")
        check("a tap on a link says where it goes, and goes nowhere", "https://example.org/find" in bar.inner_text() and bar.locator("a").get_attribute("href") == "https://example.org/find" and bar.locator("a").get_attribute("rel") == "noopener noreferrer" and g.url == BASE + "/t/m" and inside(g, "return d.querySelectorAll('a[href]').length") == 0, bar.inner_text())
        shot(g, "390-dark-link"); bar.locator("button", has_text="Close").tap()

        # ---- changing by hand ----
        tap(g, "please send them by Friday")
        area = g.locator(".mbox")
        check("a tap on a line opens a box over it, with Save and Cancel", area.input_value() == "If you want changes, please send them by Friday." and "Cancel" in bar.inner_text() and "Save" in bar.inner_text() and not g.locator(".mail-say").is_visible())
        over = inside(g, "const r = [...d.querySelectorAll('[data-b]')].find((n) => n.textContent.includes('Friday')).getBoundingClientRect(); return [r.y, r.height]")
        at, f = area.bounding_box(), g.locator(".mframe").bounding_box()
        check("the box covers that line", at["y"] <= f["y"] + over[0] + 1 and at["y"] + at["height"] >= f["y"] + over[0] + over[1] - 1, (at, f, over))
        area.fill("If you want changes, please send them by Monday."); shot(g, "390-dark-fix-it-yourself")
        bar.locator("button", has_text="Cancel").tap()
        check("Cancel changes nothing", not g.locator(".mbox").count() and g.locator(".mail-say").is_visible() and not get("m").get("edits"))
        tap(g, "please send them by Friday"); g.locator(".mbox").fill("If you want changes, please send them by Monday."); g.locator(".medit button", has_text="Save").tap()
        g.locator(".mban").wait_for(); g.wait_for_timeout(600)
        marks = inside(g, "return [d.querySelector('.was')?.textContent, d.querySelector('.now')?.textContent]")
        check("Save: one change, old line struck, new one marked", g.locator(".mban span").inner_text() == "1 change, marked below" and marks == ["If you want changes, please send them by Friday.", "If you want changes, please send them by Monday."], (g.locator(".mban").inner_text(), marks))
        check("the frame is still as high as its words", abs(fits(g)[0] - fits(g)[1]) <= 2, fits(g))
        g.evaluate("scrollTo(0, 0)"); shot(g, "390-dark-changed")
        e = get("m")
        check("the change is kept apart from what the session sent", "Friday" in e["send"]["html"] and e["edits"] == [{"block": e["edits"][0]["block"], "text": "If you want changes, please send them by Monday.", "was": "If you want changes, please send them by Friday."}], e.get("edits"))
        g.locator(".mban button").tap(); g.locator(".mban").wait_for(state="detached"); g.wait_for_timeout(500)
        check("Undo takes it back", get("m")["edits"] == [] and inside(g, "return d.querySelectorAll('.was, .now').length") == 0 and "Friday" in inside(g, "return d.body.textContent"))
        g.locator(".mf[data-f=subject]").tap(); g.locator(".mh, h1").first; g.locator(".mbox").fill("Recipe site: news"); g.locator(".medit button", has_text="Save").tap(); g.locator(".mban").wait_for(); g.wait_for_timeout(400)
        check("the subject changes by a tap", g.locator("h1 .now").inner_text() == "Recipe site: news" and g.locator("h1 .was").inner_text() == MAIL["subject"])
        g.locator(".mf[data-f=cc]").tap(); g.locator(".mbox").fill("leo@example.org, nope"); g.locator(".medit button", has_text="Save").tap(); g.wait_for_timeout(500)
        check("a bad address is not saved, and it says so", "Not an address: nope" in g.locator(".medit").inner_text() and get("m")["edits"][-1].get("field") == "subject", g.locator(".medit").inner_text())
        g.locator(".mbox").fill("leo@example.org, sam@example.org"); g.locator(".medit button", has_text="Save").tap(); g.wait_for_timeout(900)
        check("cc changes by a tap", "leo@example.org, sam@example.org" in g.locator(".mh").inner_text() and g.locator(".mban span").inner_text() == "2 changes, marked below", g.locator(".mh").inner_text())
        g.locator(".mban button").tap(); g.wait_for_timeout(900); g.locator(".mban button").tap(); g.wait_for_timeout(900)
        check("Undo goes back one at a time", get("m")["edits"] == [] and not g.locator(".mban").count())
        tap(g, "Open the page"); g.locator(".medit button", has_text="Change words").tap(); g.locator(".mbox").fill("Open our page"); g.locator(".medit button", has_text="Save").tap(); g.wait_for_timeout(900)
        check("a link keeps its address when its words stay", inside(g, "return [...d.querySelectorAll('a')].map((a) => [a.textContent.trim(), a.dataset.href])")[0][1] == "https://example.org/find" and "Open our page" in inside(g, "return d.body.textContent"))
        g.locator(".mban button").tap(); g.wait_for_timeout(900)
        tap(g, "Open the page"); g.locator(".medit button", has_text="Change words").tap(); g.locator(".mbox").fill("Read more"); g.locator(".medit button", has_text="Save").tap(); g.wait_for_timeout(900)
        check("when it cannot, the page says so and offers the box", "Claude has to change this line." in g.locator(".mbar").inner_text() and box.input_value() == 'Change "Open the page" to "Read more"' and main.inner_text() == "Change" and not get("m")["edits"], (g.locator(".mbar").inner_text(), box.input_value()))
        box.fill("")

        # ---- a yes counts only for what was on the screen ----
        seen = get("m")["version"]
        ask("m", send_file("v2.json", html=HTML.replace("Friday", "Tuesday")))
        box.fill("yes"); main.tap(); g.wait_for_timeout(1200)
        check("the text changed under the page: nothing is sent, the new one is shown, with the change marked", not get("m").get("typed") and "This changed while you had it open" in g.locator("main").inner_text() and "Tuesday" in inside(g, "return d.body.textContent") and inside(g, "return d.querySelector('.was')?.textContent") == "If you want changes, please send them by Friday.", (g.url, get("m").get("typed")))
        shot(g, "390-dark-changed-under")
        form = lambda **k: {"version": get("m")["version"], "hash": g.locator("input[name=hash]").get_attribute("value"), "note": "yes", "spoken": "", **k}
        go(g)
        web("/t/m/mail", form(version=seen))
        check("an old version is refused", not get("m").get("typed"))
        web("/t/m/mail", form(hash="0" * 64))
        check("a wrong mark of the message is refused, at the right version too", not get("m").get("typed"))
        r = web("/t/m/mail", form(spoken="1"))
        check("a spoken yes sends nothing", not get("m").get("typed") and get("m")["state"] == "review" and "A spoken yes sends nothing" in r[2], r[:2])
        web("/t/m/mail", form(), origin="https://example.net")
        check("another site cannot send it", not get("m").get("typed") and web("/t/m/mail", form(), signed=False)[0] == 401)
        api("DELETE", "items/m"); ask("m"); go(g)
        check("a new item under an old name starts clean", not get("m").get("edits") and g.locator(".mst").inner_text() == "Not sent yet")

        # ---- any other words are a change asked for ----
        box.fill("yes please, but say Monday"); check("the button says Change", main.inner_text() == "Change"); main.tap(); g.wait_for_timeout(900)
        check("Undo is there for a moment", g.locator(".mban button").inner_text() == "Undo" and "You asked: yes please, but say Monday" in g.locator(".mban").inner_text())
        a = later("m")
        check("they go to the session as a note, and are never a yes", a["state"] == "answered" and a["answer"]["note"] == "yes please, but say Monday" and a["answer"]["choice"] == "" and not a.get("typed"), a)
        r = command("wait", "m", "--timeout", "5")
        out = json.loads(r.stdout or "{}")
        check("the session's wait gets the note and is told nothing was said yes to", out.get("note") == "yes please, but say Monday" and "Nothing was said yes to" in out.get("next", "") and "yes" not in out, (r.stdout, r.stderr))
        ask("m", send_file("v3.json", html=HTML.replace("Friday", "Monday")))
        go(g)
        check("asked again: what changed is marked", g.locator(".mban span").inner_text() == "1 change, marked below" and inside(g, "return d.querySelector('.now')?.textContent") == "If you want changes, please send them by Monday.")
        g.locator(".mban button").tap(); g.wait_for_timeout(900)
        check("Undo takes back what the session changed", "Friday" in get("m")["send"]["html"] and not g.locator(".mban").count() and "Friday" in inside(g, "return d.body.textContent"))
        g.locator(".mplus>summary").tap(); g.locator(".pop button[name=choice]").tap(); g.wait_for_timeout(900)
        a = later("m")
        check("Don't send is a tap, and sends nothing", a["state"] == "answered" and a["answer"]["choice"] == "Don't send" and not a.get("typed") and api("GET", "items/m/send")["code"] == 409, a)

        # ---- the typed yes and the copy to send ----
        ask("m"); go(g)
        tap(g, "please send them by Friday"); g.locator(".mbox").fill("If you want changes, please send them by Monday."); g.locator(".medit button", has_text="Save").tap(); g.locator(".mban").wait_for(); g.wait_for_timeout(500)
        shown = inside(g, "const c = d.getElementById('m').cloneNode(true); c.querySelectorAll('.was').forEach((n) => n.remove()); return c.textContent.replace(/\\s+/g, ' ').trim()")
        box.fill(" Yes! "); main.tap(); g.wait_for_timeout(1200)
        a = get("m")
        check("the typed yes: Sending, no bar, no marks", a.get("typed") and a["state"] == "building" and g.locator(".mst").inner_text() == "Sending" and not g.locator(".mbar").count() and inside(g, "return d.querySelectorAll('.was, .now').length") == 0, (a.get("typed"), a["state"]))
        shot(g, "390-dark-sending")
        said = api("GET", "messages?after=0")[-1]
        check("Chat hears the yes with its words", said["text"] == "Yes: Send the mail to Mia" and said["about"]["id"] == "m", said)
        r = command("wait", "m", "--timeout", "5")
        out = json.loads(r.stdout or "{}")
        check("the session's wait wakes at the yes, and says what to do", out.get("yes") is True and "review sent-copy m" in out.get("next", ""), (r.stdout, r.stderr))
        check("once", command("wait", "m", "--timeout", "1").returncode == 3)
        r = command("sent-copy", "m", "--dir", str(HOME / "out"))
        copy = json.loads(r.stdout or "{}")
        who = urllib.parse.quote(get("m").get("taker", ""))
        refused = api("GET", "items/m/send?by=Another+session")
        check("one session only: another one gets no copy and hears who has it", who and refused["code"] == 409 and "html" not in str(refused), refused)
        check("no name, no copy; the same session may ask again", api("GET", "items/m/send")["code"] == 400 and command("sent-copy", "m", "--dir", str(HOME / "again")).returncode == 0)
        check("the copy to send: the changed words, no marks, nothing for the screen", "by Monday." in copy.get("html", "") and "Friday" not in copy["html"] and not any(x in copy["html"] for x in ("data-", "class=", "was", "<script")) and copy["subject"] == MAIL["subject"] and copy["cc"] == MAIL["cc"], (r.stderr, copy))
        sent_text = g.evaluate("(h) => new DOMParser().parseFromString(h, 'text/html').body.textContent.replace(/\\s+/g, ' ').trim()", copy["html"])
        check("shown is sent", sent_text == shown, (shown, sent_text))
        check("with its files", Path(copy["attachments"][0]).read_bytes() == PDF and Path(copy["attachments"][0]).name == "Week plan.pdf" and Path(copy["inline"]["week"]).read_bytes() == picture(), copy)
        check("after the yes nothing on it can change", web("/t/m/edit", {"do": "edit", "version": a["version"], "block": 0, "text": "x"})[0] == 409 and web("/t/m/edit", {"do": "undo", "version": a["version"]})[0] == 409)
        command("task", "m", "--title", "Send the week mail to Mia?", "--state", "building", "--project", "Recipe site")
        check("a note from the session on the row keeps the yes and the copy", "by Monday." in api("GET", "items/m/send?by=" + who).get("html", ""))
        command("done", "m"); go(g)
        check("closed: Sent at the time", g.locator(".mst").inner_text().startswith("Sent at ") and "Monday" in inside(g, "return d.body.textContent") and command("sent-copy", "m").returncode != 0, g.locator(".mst").inner_text())
        shot(g, "390-dark-sent")
        api("PUT", "items/m", {"state": "review", "title": "again", "options": ["Don't send"], "pick": -1})
        gone = api("GET", f"items/m/mail/{sha}")
        check("a new question on the row drops the mail and its files", "send" not in get("m") and isinstance(gone, dict) and gone["code"] == 404, gone if isinstance(gone, dict) else len(gone))
        # a new message after a yes takes the yes away
        ask("m"); go(g); box.fill("yes"); main.tap(); g.wait_for_timeout(900)
        ask("m", send_file("v4.json", subject="Another"))
        check("a new message after the yes needs a new yes", not get("m").get("typed") and api("GET", "items/m/send")["code"] == 409 and get("m")["state"] == "review")
        check("no errors on the page", not g.errs, g.errs)
        g.context.close()

        # ---- what a person cannot see, and where links lead ----
        api("DELETE", "items/m")
        ask("m", send_file("odd.json", html='<p style="display:none">secret offer</p><p style="color:#ffffff">white words</p><p>See <a href="https://example.net/x">example.org/find</a></p><table width="1100"><tr><td style="white-space:nowrap">' + "a very wide row " * 12 + '</td></tr></table><p>' + "a_very_long_word_" * 20 + '</p>', inline=None, attachments=None))
        for w, scheme in ((320, "light"), (390, "dark"), (1440, "dark"), (1440, "light")):
            g = screen(w, 900 if w > 700 else 700, scheme); go(g); name = f"{w} {scheme}"
            text = g.locator("main").inner_text()
            check(f"{name}: hidden text is listed and the odd link is said and marked", "This mail has text you cannot see" in text and "secret offer" in text and "white words" in text and "A link says example.org/find but goes to https://example.net/x" in text and inside(g, "return d.querySelectorAll('a.odd').length") == 1, text)
            h = fits(g)
            check(f"{name}: a wide table and a long word do not push the page sideways", g.evaluate(wide) <= 0 and h[2] <= h[3] + 1 and abs(h[0] - h[1]) <= 2, (g.evaluate(wide), h))
            shot(g, f"{w}-{scheme}-odd"); g.context.close()
        api("DELETE", "items/m"); ask("m")
        for w, h, scheme in ((320, 568, "light"), (390, 844, "light"), (1440, 900, "dark"), (1440, 900, "light")):
            g = screen(w, h, scheme); go(g); name = f"{w} {scheme}"
            sheet = g.locator("main").bounding_box()
            check(f"{name}: nothing sideways, the bar in view", g.evaluate(wide) <= 0 and g.locator(".mbar .send").bounding_box()["y"] + 40 <= h and fits(g)[2] <= fits(g)[3] + 1, (g.evaluate(wide), fits(g)))
            if w > 700:
                check(f"{name}: a 680 sheet in the middle", sheet["width"] == 680 and abs(sheet["x"] - (w - 680) / 2) <= 2, sheet)
            small = "[...document.querySelectorAll('main :is(a, button, summary, textarea, .mf)')].filter((e) => e.checkVisibility() && !e.matches('.mtap')).map((e) => [e.textContent.trim().slice(0, 20), Math.round(e.getBoundingClientRect().height)]).filter(([, h]) => h < 36)"
            check(f"{name}: the buttons are big enough", not g.evaluate("[...document.querySelectorAll('.mbar :is(button, summary, textarea), .mtop a, .mfile')].filter((e) => e.checkVisibility() && e.getBoundingClientRect().height < 40).length"))
            shot(g, f"{w}-{scheme}-one-line")
            check(f"{name}: no errors", not g.errs, g.errs); g.context.close()

        # ---- a hostile mail in a real browser ----
        api("DELETE", "items/m")
        evil = ('<p>Hello</p><script>parent.document.title="got"</script><img src=x onerror="parent.document.title=\'got\'"><svg onload="alert(1)"></svg><form action="/yes" method=post><input name=word value=yes></form>'
                '<meta http-equiv=refresh content="0;url=https://example.net/"><base href="https://example.net/"><style>@import url(https://example.net/a.css)</style><p style="background:url(https://example.net/b.png)">b</p>'
                '<iframe src="https://example.net/"></iframe><a href="javascript:alert(1)">j</a><link rel=stylesheet href="https://example.net/c.css"><video src="https://example.net/v.mp4"></video><object data="https://example.net/o"></object>')
        ask("m", send_file("evil.json", html=evil, inline=None, attachments=None))
        g = screen(); go(g); g.wait_for_timeout(500)
        tags = inside(g, "return [...d.getElementById('m').querySelectorAll('*')].map((n) => n.tagName.toLowerCase()).filter((t) => !['p','a','span','div','br'].includes(t))")
        check("hostile: nothing runs, nothing is loaded, only plain tags are left", not tags and g.title() == "Send the week mail to Mia?" and not g.errs and not outside and g.url == BASE + "/t/m", (tags, g.title(), g.errs, outside))
        check("and the page says something was taken out", "Taken out, so it will not be sent" in g.locator("main").inner_text() and "a script" in g.locator("main").inner_text())
        shot(g, "390-dark-taken-out")
        # Should the cleaner ever miss something, the frame still runs and loads nothing.
        g.evaluate("""() => { const f = document.querySelector('.mframe'), head = f.srcdoc.slice(0, f.srcdoc.indexOf('<div id="m">'));
            f.srcdoc = head + '<div id="m"><script>parent.document.title="ran"<\\/script><img src="x:" onerror="parent.document.title=\\'ran\\'"><img src="https://example.net/p.gif"><form action="/yes" method="post" id="f"><button>go</button></form></div>'; }""")
        g.wait_for_timeout(800)
        g.evaluate("document.querySelector('.mtap')?.remove()")
        try: g.frame_locator(".mframe").locator("button").click(timeout=2000)
        except Exception: pass
        g.wait_for_timeout(600)
        check("sandbox and policy alone also stop scripts, outside pictures and forms", g.title() == "Send the week mail to Mia?" and not outside and g.url == BASE + "/t/m" and not get("m").get("typed"), (g.title(), outside, g.url))
        g.context.close()

        # ---- the sheet over the list ----
        api("DELETE", "items/m"); ask("m")
        g = screen(); go(g, "/all"); g.locator(".card[href='/t/m']").tap(); g.locator(".peek.in").wait_for(); g.wait_for_timeout(1000)
        s = g.locator(".peek")
        check("sheet: the same mail and the same line", s.locator(".mframe").count() == 1 and s.locator(".mbar textarea").is_visible() and "to mia@example.org" in s.inner_text() and abs(fits(g)[0] - fits(g)[1]) <= 2 and fits(g)[0] > 400, fits(g))
        shot(g, "390-dark-sheet")
        tap_in = lambda words: (g.evaluate("(w) => { const f = document.querySelector('.mframe'), e = [...f.contentDocument.querySelectorAll('[data-b]')].find((n) => n.textContent.includes(w)); document.querySelector('.pk-body').scrollTop += f.getBoundingClientRect().y + e.getBoundingClientRect().y - innerHeight / 2; }", words), g.wait_for_timeout(150),
                                g.mouse.click(*g.evaluate("(w) => { const f = document.querySelector('.mframe'), r = [...f.contentDocument.querySelectorAll('[data-b]')].find((n) => n.textContent.includes(w)).getBoundingClientRect(), o = f.getBoundingClientRect(); return [o.x + r.x + 20, o.y + r.y + r.height / 2]; }", words)), g.wait_for_timeout(200))
        g.wait_for_timeout(600); tap_in("Friday"); s.locator(".mbox").fill("Send them by Monday."); s.locator(".medit button", has_text="Save").tap(); s.locator(".mban").wait_for(); g.wait_for_timeout(700)
        check("sheet: a change by hand stays in the sheet", s.locator(".mban span").inner_text() == "1 change, marked below" and g.url == BASE + "/all" and get("m")["edits"][0]["text"] == "Send them by Monday.")
        s.locator(".mbar textarea").fill("yes"); s.locator(".mbar .send").tap(); g.locator(".peek").wait_for(state="detached"); g.wait_for_timeout(300)
        check("sheet: the typed yes sends it", get("m").get("typed") and g.url == BASE + "/all" and not g.errs, (get("m").get("typed"), g.url, g.errs))
        g.context.close()
        api("DELETE", "items/m"); ask("m")
        g = screen(); go(g, "/all"); g.locator(".card[href='/t/m']").tap(); g.locator(".peek.in").wait_for(); g.wait_for_timeout(1000)
        g.locator(".peek .mbar textarea").fill("make it shorter"); g.locator(".peek .mbar .send").tap(); g.locator(".toast").wait_for()
        check("sheet: a change asked comes back to the list with Undo", "make it shorter" in g.locator(".toast").inner_text() and later("m")["answer"]["note"] == "make it shorter")
        api("DELETE", "items/m"); ask("m"); go(g, "/all"); g.locator(".card[href='/t/m']").tap(); g.locator(".peek.in").wait_for(); g.wait_for_timeout(1000)
        g.locator(".peek .mplus>summary").tap(); g.locator(".peek .pop button[name=choice]").tap(); g.locator(".toast").wait_for()
        a = later("m")
        check("sheet: Don't send there too", a["answer"] and a["answer"]["choice"] == "Don't send" and not a.get("typed"), a)
        g.context.close()

        # ---- on the home page ----
        api("DELETE", "items/m"); ask("m")
        g = screen(); go(g, "/")
        check("home: the mail with its line, above the tabs", g.locator(".mframe").count() == 1 and g.locator(".tabbar").count() == 1 and g.locator(".mbar").bounding_box()["y"] + g.locator(".mbar").bounding_box()["height"] <= 844 - 52, g.locator(".mbar").bounding_box())
        shot(g, "390-dark-home"); g.context.close()
        # What a person sees behind a spot: the first color up the tree that is no glass.
        BEHIND = "([x, y]) => { for (let e = document.elementFromPoint(x, y); e; e = e.parentElement) { const c = getComputedStyle(e).backgroundColor; if (!/, 0\\)$/.test(c)) return c; } return ''; }"
        for w, h, scheme in ((390, 844, "dark"), (1440, 900, "dark"), (1440, 900, "light")):
            g = screen(w, h, scheme); go(g, "/"); own = g.evaluate("getComputedStyle(document.body).backgroundColor"); name = f"home {w} {scheme}"
            f = g.locator("nav a.find").bounding_box(); m = g.locator(".mtop").bounding_box(); col = g.locator("main").bounding_box()
            spots = [[col["x"] + 6, 20], [f["x"] - 12, f["y"] + 20], [col["x"] + 6, m["y"] - 6]]
            check(f"{name}: the board's own color behind the tabs and Find, white from the mail on", all(g.evaluate(BEHIND, x) == own for x in spots) and g.evaluate(BEHIND, [m["x"] + 40, m["y"] + 30]) == "rgb(255, 255, 255)", [g.evaluate(BEHIND, x) for x in spots])
            check(f"{name}: Find ends where the column's text does", abs(f["x"] + f["width"] - (col["x"] + col["width"] - 20)) <= 1.5 and g.evaluate("document.documentElement.scrollWidth <= innerWidth"), (f, col))
            g.context.close()

        # ---- without scripts ----
        n = screen(js=False); n.goto(BASE + "/t/m"); n.wait_for_timeout(500)
        check("no scripts: the mail, the box and the button", n.locator(".mframe").is_visible() and n.locator(".mbar textarea").is_visible() and n.locator(".mbar .send").is_enabled() and n.locator(".mst").inner_text() == "Not sent yet")
        n.locator(".mbar textarea").fill("say hello first"); n.locator(".mbar .send").click(); n.wait_for_timeout(900)
        a = later("m")
        check("no scripts: other words are a change asked for", a["state"] == "answered" and a["answer"]["note"] == "say hello first" and not a.get("typed"), a)
        api("DELETE", "items/m"); ask("m"); n.goto("about:blank"); n.goto(BASE + "/t/m"); n.wait_for_timeout(500)
        n.locator(".mbar textarea").fill("yes"); n.locator(".mbar .send").click(); n.wait_for_timeout(900)
        check("no scripts: yes sends", get("m").get("typed") and n.locator(".mst").inner_text() == "Sending", get("m"))
        n.context.close()

        # ---- Slack, GitHub and Jira ----
        for i, message in (("slack", SLACK), ("github", GITHUB), ("jira", JIRA)):
            api("DELETE", "items/m")
            r = other(i, message)
            check(f"{i}: it goes up", r.returncode == 0, r.stderr)
            g = screen(390, 760); go(g, "/t/" + i); shot(g, f"390-dark-{i}")
            text = inside(g, "return d.body.textContent")
            if i == "slack":
                check("slack: the channel, the mention, the code and the link", g.locator("h1").inner_text() == "# recipe-site" and "@Mia Lind" in text and inside(g, "return [d.querySelector('code').textContent, d.querySelector('a').dataset.href]") == ["two ingredients", "https://example.org/find"] and "<" not in text, (text, g.locator("h1").inner_text()))
            elif i == "github":
                check("github: the issue, who comments, the code", g.locator("h1").inner_text() == "Search by ingredient #42" and "samhill will comment" in g.locator(".mh").inner_text() and inside(g, "return d.querySelector('code').textContent") == "find()")
            else:
                check("jira: the ticket, bold and the list", "FOOD-12" in g.locator("h1").inner_text() and inside(g, "return [d.querySelector('strong').textContent, d.querySelectorAll('li').length]") == ["Done.", 2])
            check(f"{i}: nothing sideways", g.evaluate(wide) <= 0 and abs(fits(g)[0] - fits(g)[1]) <= 2, fits(g))
            tap(g, "left" if i == "jira" else "rest" if i == "github" else "Friday")
            typed = g.locator(".mbox").input_value()
            g.locator(".mbox").fill(typed + " Thanks."); g.locator(".medit button", has_text="Save").tap(); g.locator(".mban").wait_for(); g.wait_for_timeout(500)
            g.locator(".mbar textarea").fill("yes"); g.locator(".mbar .send").tap(); g.wait_for_timeout(900)
            copy = api("GET", f"items/{i}/send?by=Me")
            check(f"{i}: a paragraph changed by hand is what gets sent, the rest letter for letter", copy.get("text") == message["text"].replace(typed, typed + " Thanks.") and copy["where"] == message["where"], copy)
            check(f"{i}: no errors", not g.errs, g.errs); g.context.close()
        check("nothing was ever asked of another server", not outside, outside)
        b.close()
finally:
    shutil.rmtree(HOME, ignore_errors=True)
    for i in made | {"x", "bad", "m2"}:
        api("DELETE", "items/" + i)
print("FAILED" if fails else "ALL PASS", fails)
raise SystemExit(bool(fails))
