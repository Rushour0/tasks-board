"""A yes typed in the box reaches the session that asked, once, on a new install and on one that was updated. Needs an empty local board
started with --var YES_MS:8000 (test/all.py does). The setup, the command, the hook and the assistant run in a pretend home folder with
a pretend claude and a pretend launchctl.
Usage: BASE=http://localhost:8799 uv run --with playwright==1.58.0 python test/yes_claim.py [screenshot folder]"""
import hashlib, hmac, json, os, re, shutil, subprocess, sys, tempfile, threading, time, urllib.error, urllib.parse, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE, CONF, ROOT, OUT = os.environ.get("BASE", "http://localhost:8799"), Path.home() / ".config/review-board", Path(__file__).resolve().parent.parent, sys.argv[1] if len(sys.argv) > 1 else None
assert "localhost" in BASE, "local board only"
KEY = (CONF / "publish.key").read_text().strip()
COOKIE = hmac.new((CONF / "view.key").read_text().strip().encode(), b"tasks-board-session-v1", hashlib.sha256).hexdigest()
LAPSE, fails = 8, 0  # seconds: YES_MS above
NOBODY = re.compile(r"You typed yes at \d{1,2}:\d\d\s[AP]M\. No session has picked it up yet\.")


def check(name, ok, more=""):
    global fails
    fails += not ok
    print("ok  " if ok else "FAIL", name, "" if ok else str(more)[-700:])


def api(method, path, d=None):
    q = urllib.request.Request(BASE + "/api/" + path, method=method, data=d and json.dumps(d).encode(), headers={"authorization": "Bearer " + KEY})
    out = json.loads(urllib.request.urlopen(q, timeout=20).read() or b"null")
    return out.get("item", out) if isinstance(out, dict) else out


def until(ok, most=25):
    end = time.time() + most
    while not ok() and time.time() < end:
        time.sleep(.2)
    return ok()


# ---- a pretend laptop: home folder, claude, launchctl, and a copy of what the setup reads ----
home = Path(tempfile.mkdtemp(prefix="yes-")).resolve()
conf, copy, tools = home / ".config/review-board", home / "board", home / "tools"
for d in (conf, copy, tools, home / ".claude"):
    d.mkdir(parents=True, exist_ok=True)
for n in ("view.key", "publish.key", "vapid.json"):
    shutil.copy(CONF / n, conf / n) if (CONF / n).exists() else (conf / n).write_text("{}")
(tools / "launchctl").write_text("#!/bin/sh\nexit 0\n")
(tools / "claude").write_text(f"""#!{sys.executable}
import json, sys
open({str(home / "prompts")!r}, "a").write(json.dumps(sys.stdin.read()) + "\\n")
print(json.dumps({{"type": "result", "result": "Done", "session_id": "s"}}), flush=True)
""")
for f in tools.iterdir():
    f.chmod(0o755)
ENV = {k: v for k, v in os.environ.items() if k != "CLAUDE_CONFIG_DIR"} | {"HOME": str(home), "PATH": f"{tools}:{os.environ['PATH']}", "REVIEW_BOARD_URL": "", "REVIEW_SILENT": "1"}
rules, settings = home / ".claude/CLAUDE.md", home / ".claude/settings.json"


def install(rev=None, chat="no"):
    """The folder as of a release (or as it is here), then the setup from it. That is what Update does, with --no-deploy."""
    for n in ("setup.py", "wrangler.jsonc", "hooks/review-link.py", "bin/board.py", "bin/review", "server/remote.py", *(() if rev else ("agent/learn.py", "src/learn.json", "src/defaults.json", "src/stats.json"))):  # an older release has no more than the first ones
        text = subprocess.run(["git", "show", f"{rev}:{n}"], cwd=ROOT, capture_output=True, text=True, check=True).stdout if rev else (ROOT / n).read_text()
        (copy / n).parent.mkdir(exist_ok=True)
        (copy / n).write_text(text)
    r = subprocess.run([sys.executable, str(copy / "setup.py"), "--owner", "Sam", "--timezone", "UTC", "--chat", chat, "--save-usage", "no", "--no-deploy", BASE], env=ENV, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=90)
    assert r.returncode == 0, r.stdout + r.stderr
    return rules.read_text()


def hook_says():
    command = json.loads(settings.read_text())["hooks"]["Stop"][0]["hooks"][0]["command"]
    r = subprocess.run(command, shell=True, input=json.dumps({"cwd": str(home), "last_assistant_message": "Should I push the branch?"}), env={**ENV, "CLAUDE_CODE_ENTRYPOINT": "cli"}, capture_output=True, text=True, timeout=30)
    return json.loads(r.stdout)["reason"] if r.stdout else r.stderr


def cli(*a):
    return subprocess.run([sys.executable, str(ROOT / "bin/review"), *a], env=ENV, capture_output=True, text=True, timeout=90)


def waiter(i, seconds=25):
    return subprocess.Popen([sys.executable, str(ROOT / "bin/review"), "wait", i, "--timeout", str(seconds)], env=ENV, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)


def ended(p):
    out, _ = p.communicate(timeout=60)
    return p.returncode, json.loads(out) if out.strip() else None


research = home / "r.md"
research.write_text("Checked. " * 50)
made = []


def ask(i, words="Put it on GitHub", title="Put it on GitHub?"):
    made.append(i)
    r = cli("ask", i, "--project", "Recipe site", "--title", title, "--summary", "The search page is ready.", "--yes", words, "--option", "Not now", "--why", "Tests pass.", "--research-file", str(research))
    assert r.returncode == 0, r.stderr


if api("GET", "items"):
    sys.exit("This board has tasks in it. Use an empty one.")
started, proxy = [], None
try:
    # ---- what a fresh and an updated install tell Claude ----
    mine = "# Mine\n\nAlways use tabs.\n"
    rules.write_text(mine)
    old = install("v1.2.0")
    check("1.2.0 told sessions the yes belongs in chat", "need their yes in chat" in old)
    rules.write_text(old + "\nAfter the block, also mine.\n")
    new = install()
    block = new[new.index("<!-- tasks-board:start -->"):new.index("<!-- tasks-board:end -->")]
    check("setup again rewrites our block: ask with --yes, then wait", all(x in block for x in ('--yes "the exact words"', 'review ask push-1 --title "Put it on GitHub?" --yes "Put it on GitHub" --option "Not now"', "review wait push-1", '"yes": true')) and "yes in chat" not in new, block)
    outside = new[:new.index("<!-- tasks-board:start -->")] + new[new.index("<!-- tasks-board:end -->") + len("<!-- tasks-board:end -->"):]
    check("and leaves all other text", outside.split() == f"{mine} After the block, also mine.".split() and new.count("## Task board") == 1, outside)
    said = hook_says()
    check("the hook from the same folder says it too", '--yes "the exact words"' in said and "review wait push-1" in said and "yes in this chat" not in said, said)
    own = "# Mine\n\nUse bin/review for the board.\n"
    rules.write_text(own)
    check("an explanation of the board outside the marks is left alone", install() == own)
    rules.write_text(mine)
    fresh = install()
    check("a fresh install says it too", '--yes "the exact words"' in fresh and "yes in chat" not in fresh, fresh)

    with sync_playwright() as p:
        b = p.chromium.launch()

        def phone(path):
            c = b.new_context(viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True, device_scale_factor=2, color_scheme="dark", service_workers="block")
            c.add_cookies([{"name": "board", "value": COOKIE, "url": BASE}])
            g = c.new_page()
            g.errs = []
            g.on("pageerror", lambda e: g.errs.append(str(e)))
            g.goto(BASE + path)
            g.wait_for_timeout(250)
            return g

        def type_yes(i):
            g = phone("/t/" + i)
            g.locator(".yes .word").fill("yes")
            g.locator(".yes .yes-go").tap()
            g.wait_for_url("**/chat")
            g.context.close()

        def post(path, **form):
            g = phone("/all")
            g.request.post(BASE + path, form=form, headers={"Origin": BASE}, max_redirects=0)
            g.context.close()

        def text(path, shot=""):
            g = phone(path)
            out = g.locator("main").inner_text()
            if OUT and shot:
                g.screenshot(path=f"{OUT}/{shot}.png")
            check(f"{path}: no script errors", not g.errs, g.errs)
            g.context.close()
            return out

        # ---- Chat off ----
        ask("push-1")
        g = phone("/t/push-1")
        check("the box shows on the page with the words", "Put it on GitHub" in g.locator("main>.yes").inner_text() and g.locator(".yes .word").count() == 1)
        g.context.close()
        a, z = waiter("push-1"), waiter("push-1")
        time.sleep(1)
        post("/yes", id="push-1", words="Put it on GitHub", word="ok")
        post("/chat", text="Put it on GitHub", spoken="1")
        time.sleep(3)
        check("another word and spoken words are no yes", a.poll() is None and z.poll() is None and not api("GET", "items/push-1").get("typed"))
        type_yes("push-1")
        got = [ended(a), ended(z)]
        yes = [o for code, o in got if code == 0]
        check("two waiters: one gets it, the other goes on waiting", len(yes) == 1 and sorted(c for c, _ in got) == [0, 3], got)
        o = (yes or [{}])[0]
        check("with the exact words", (o.get("id"), o.get("title"), o.get("yes"), o.get("words")) == ("push-1", "Put it on GitHub?", True, "Put it on GitHub") and o.get("typed_at") and "review done push-1" in o.get("next", ""), o)
        check("once: a later wait gets nothing", ended(waiter("push-1", 3))[0] == 3)
        ask("tap")
        t = waiter("tap")
        post("/t/tap/answer", version=str(api("GET", "items/tap")["version"]), choice="0")
        code, o = ended(t)
        check("a tapped answer is an answer and no yes", code == 0 and o.get("choice") == "Not now" and "yes" not in o and "words" not in o, o)

        # ---- nobody takes it ----
        ask("push-2", "Put the search live", "Put the search live?")
        type_yes("push-2")
        check("at once the page shows work, with no word about nobody", not NOBODY.search(text("/t/push-2")))
        time.sleep(LAPSE + 1)
        page = text("/t/push-2", "item-nobody")
        check("after a while the page says nobody has it, and to tell the session", NOBODY.search(page) and "Tell the session yourself." in page and "Working" not in page and "Do this first" not in page, page)
        rows = text("/all", "list-nobody")
        check("so does its row, marked as not picked up", re.search(r"Not picked up:\s+RS\s+Recipe site\s+Put the search live\?\s+" + NOBODY.pattern, rows), rows)
        home_ = text("/")
        check("home does not show it as running", "Put the search live?" not in home_.split("You asked for")[0], home_)
        columns = text("/all?view=columns")
        check("also in columns", NOBODY.search(columns), columns)
        code, o = ended(waiter("push-2", 10))
        check("a wait that comes late still gets it", code == 0 and o.get("words") == "Put the search live", o)
        check("and the line goes", not NOBODY.search(text("/t/push-2")) and not NOBODY.search(text("/all")))

        ask("push-3", "Send the list out", "Send the list out?")
        type_yes("push-3")
        r = cli("task", "push-3", "--state", "building", "--title", "Send the list out", "--project", "Recipe site")
        time.sleep(LAPSE + 1)
        check("a change by a session ends both the line and the claim", r.returncode == 0 and not NOBODY.search(text("/t/push-3")) and ended(waiter("push-3", 3))[0] == 3, r.stderr)
        ask("push-3", "Send the list out", "Send the list out?")
        type_yes("push-3")
        check("asked again, it takes a new yes", ended(waiter("push-3", 10))[0] == 0)
        ask("push-4", "Put the photos live", "Put the photos live?")
        type_yes("push-4")
        api("PUT", "items/push-4", {"state": "review", "options": ["Not now"], "why": "w", "silent": True})
        check("asked again without words, the old yes is gone", not api("GET", "items/push-4").get("typed") and ended(waiter("push-4", 3))[0] == 3, api("GET", "items/push-4"))

        # ---- a mail: the same line, and wait says what it said before ----
        (home / "mail.json").write_text(json.dumps({"kind": "mail", "from": "Sam Hill <sam@example.org>", "to": ["mia@example.org"], "subject": "The list", "text": "Hi Mia,\n\nHere it is.\n\nBest regards,\nSam"}))
        made.append("mail-1")
        r = cli("ask", "mail-1", "--project", "Recipe site", "--title", "Send the list to Mia?", "--summary", "Mia asked for it.", "--yes", "Send the mail to Mia", "--send-file", str(home / "mail.json"))
        g = phone("/t/mail-1")
        g.locator(".mail-say textarea").fill("yes"); g.locator(".mail-say .send").tap(); g.wait_for_timeout(600)
        g.context.close()
        time.sleep(LAPSE + 1)
        page = text("/t/mail-1")
        check("a mail nobody took says so too", r.returncode == 0 and NOBODY.search(page) and "Sending" not in page, (r.stderr, page))
        code, o = ended(waiter("mail-1", 10))
        check("its wait prints what it did before, and the line goes", code == 0 and set(o) == {"id", "title", "yes", "next"} and "review sent-copy mail-1" in o["next"] and not NOBODY.search(text("/t/mail-1")), o)

        # ---- Chat on ----
        last = max([m["id"] for m in api("GET", "messages?after=0")] or [0])
        while len(more := api("GET", f"messages?after={last}")):
            last = max(m["id"] for m in more)
        install(chat="yes")
        settings_ = json.loads((conf / "config.json").read_text())
        (conf / "config.json").write_text(json.dumps({**settings_, "updates": False, "ask": False, "learn": False}))
        (conf / "agent.json").write_text(json.dumps({"last": last}))
        drop, claims = [0], []

        class Between(BaseHTTPRequestHandler):
            """The board as the assistant reaches it, with claims that can be made to fail."""
            def log_message(self, *a): pass

            def do_GET(self): self.on()
            def do_PUT(self): self.on()
            def do_POST(self): self.on()

            def on(self):
                body = self.rfile.read(int(self.headers.get("Content-Length") or 0)) or None
                if self.path == "/api/claim":
                    claims.append(time.time())
                    if drop[0]:
                        drop[0] -= 1
                        return self.send(500, b"{}")
                if self.path.startswith("/api/bell"):
                    return self.send(404, b"{}")
                q = urllib.request.Request(BASE + self.path, data=body, method=self.command, headers={k: self.headers[k] for k in ("Authorization", "Content-Type", "User-Agent") if self.headers[k]})
                try:
                    with urllib.request.urlopen(q, timeout=20) as r:
                        self.send(r.status, r.read())
                except urllib.error.HTTPError as e:
                    self.send(e.code, e.read())

            def send(self, code, data):
                self.send_response(code); self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)

        proxy = ThreadingHTTPServer(("127.0.0.1", 0), Between)
        proxy.daemon_threads = True
        threading.Thread(target=proxy.serve_forever, daemon=True).start()

        def assistant():
            env = {**ENV, "REVIEW_BOARD_URL": f"http://127.0.0.1:{proxy.server_port}", "AGENT_CLAUDE": str(tools / "claude"), "AGENT_USAGE": "0", "AGENT_EVERY": "1", "AGENT_LOOK": "1", "AGENT_YES_HEAD": "4"}
            started.append(subprocess.Popen([sys.executable, str(ROOT / "agent/agent.py")], env=env, stdout=(home / "agent.log").open("a"), stderr=subprocess.STDOUT))
            return started[-1]

        prompts = lambda: [json.loads(x) for x in (home / "prompts").read_text().splitlines()] if (home / "prompts").exists() else []
        about = lambda i: [t for t in prompts() if f"(id {i})" in t]
        mine_ = lambda i: f"(id {i}) is yours"
        not_mine = lambda i: f"already has the typed yes on" in "".join(about(i)) and mine_(i) not in "".join(about(i))
        log = lambda: (home / "agent.log").read_text()
        one = assistant()
        check("the assistant is up", until(lambda: "ready" in log()), log())

        ask("on-1")
        w = waiter("on-1")
        time.sleep(1)
        type_yes("on-1")
        code, o = ended(w)
        check("Chat on, the session waits: it gets the yes", code == 0 and o.get("words") == "Put it on GitHub", o)
        check("and the assistant is told not to act", until(lambda: about("on-1")) and not_mine("on-1") and len(about("on-1")) == 1, prompts())

        ask("on-2", "Put the search live")
        post("/chat", text="put the search live.")
        check("nobody waits, words typed in Chat: the yes is the assistant's", until(lambda: about("on-2")) and mine_("on-2") in about("on-2")[0], prompts()[-1:])
        check("and no session gets it after that", ended(waiter("on-2", 3))[0] == 3)
        time.sleep(LAPSE)
        check("a yes the assistant took is picked up", not NOBODY.search(text("/t/on-2")))

        ask("on-3", "Put the photos live")
        drop[0] = 7
        type_yes("on-3")
        check("a board that fails the claim: it tries again, and only then tells", until(lambda: about("on-3"), 60) and drop[0] == 0 and mine_("on-3") in about("on-3")[0] and len(about("on-3")) == 1, (drop, about("on-3"), log()))

        one.terminate(); one.wait(10)
        ask("on-4", "Put the list live")
        type_yes("on-4")
        time.sleep(LAPSE + 1)
        page = text("/t/on-4", "item-nobody-chat-on")
        check("Chat on and nobody there: the line, with Do this first", NOBODY.search(page) and "Do this first" in page and "Tell the session yourself." not in page, page)

        api("GET", "messages?after=999999&machine=oldlaptop000")  # an assistant from before this: it acts on what it reads
        ask("on-5", "Put the map live")
        type_yes("on-5")
        check("with an older assistant the yes is left to it alone", ended(waiter("on-5", 3))[0] == 3 and api("GET", "items/on-5").get("typed"))
        api("GET", "messages?after=999999&machine=newlaptop000&yes=1")
        ask("on-6", "Put the menu live")
        type_yes("on-6")
        check("once it is updated, a session gets it again", ended(waiter("on-6", 10))[0] == 0)
        b.close()
finally:
    for proc in started:
        proc.terminate(); proc.wait(10)
    if proxy:
        proxy.shutdown()
    for i in dict.fromkeys(made):
        api("DELETE", "items/" + i)
    shutil.rmtree(home, ignore_errors=True)
print("FAILED" if fails else "ALL PASS", fails)
sys.exit(bool(fails))
