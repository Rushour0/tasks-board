"""From a fresh install to the first questions, end to end, with a pretend claude: two open sessions and one recent one, the first page,
a press, the tasks, one message to each session, four questions, the rules they make, and the one question a day after. Needs an empty
local board started with --var YES_MS:8000.
Usage: BASE=http://localhost:8799 uv run --with playwright==1.58.0 python test/first_start.py [screenshot folder]"""
import hashlib, hmac, json, os, shutil, subprocess, sys, tempfile, time, urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE, KEYS, ROOT = os.environ.get("BASE", "http://localhost:8799"), Path.home() / ".config/review-board", Path(__file__).resolve().parent.parent
assert "localhost" in BASE, "local board only"
OUT = sys.argv[1] if len(sys.argv) > 1 else None
KEY = (KEYS / "publish.key").read_text().strip()
COOKIE = hmac.new((KEYS / "view.key").read_text().strip().encode(), b"tasks-board-session-v1", hashlib.sha256).hexdigest()
fails = 0


def check(name, ok, more=""):
    global fails
    fails += not ok
    print("ok  " if ok else "FAIL", name, "" if ok else str(more)[-900:])


def api(method, path, d=None):
    q = urllib.request.Request(BASE + "/api/" + path, method=method, data=d and json.dumps(d).encode(), headers={"authorization": "Bearer " + KEY})
    return json.loads(urllib.request.urlopen(q, timeout=20).read() or b"null")


def until(ok, most=40):
    end = time.time() + most
    while not ok() and time.time() < end:
        time.sleep(.3)
    return ok()


# ---- a pretend laptop: home, claude, launchctl, and two open sessions and a recent one ----
home = Path(tempfile.mkdtemp(prefix="first-")).resolve()
conf, tools, copy = home / ".config/review-board", home / "tools", home / "board"
for d in (conf, tools, home / ".claude/sessions", home / ".claude/projects"):
    d.mkdir(parents=True)
for n in ("view.key", "publish.key", "vapid.json"):
    shutil.copy(KEYS / n, conf / n) if (KEYS / n).exists() else (conf / n).write_text("{}")
shutil.copytree(ROOT, copy, ignore=shutil.ignore_patterns(".git", "node_modules", ".wrangler", ".dev.vars", "test", "docs", "__pycache__", "wrangler.local.jsonc"))
(tools / "launchctl").write_text("#!/bin/sh\nexit 0\n"); (tools / "systemctl").write_text("#!/bin/sh\nexit 0\n")
prompts = home / "prompts"
(tools / "claude").write_text(f"""#!{sys.executable}
import json, sys
text = sys.stdin.read()
open({str(prompts)!r}, "a").write(json.dumps(text) + "\\n")
if text.startswith("[Start job") and "Import old recipes" in text and "UNREACHED" in open({str(home / "mode")!r}).read():
    reply = "unreached: start-" + {str("x")!r}
elif "what to make next" in text:
    reply = "What is it for?\\n[[buttons: A club | My shop]]"
elif "ask me how" in text:
    reply = "Done.\\n[[asked]]\\n[[buttons: Tables | Lists]]"
else:
    reply = "Done."
print(json.dumps({{"type": "result", "result": reply, "session_id": "s"}}), flush=True)
""")
(home / "mode").write_text("")
for f in tools.iterdir():
    f.chmod(0o755)
sleeper = subprocess.Popen(["sleep", "300"])


def session(sid, title, folder, ago, name=None):
    d = home / ".claude/projects" / folder.replace("/", "-"); d.mkdir(parents=True, exist_ok=True)
    f = d / f"{sid}.jsonl"
    f.write_text(json.dumps({"type": "user", "cwd": folder, "entrypoint": "cli"}) + "\n" + json.dumps({"type": "ai-title", "aiTitle": title}) + "\n")
    os.utime(f, (time.time() - ago, time.time() - ago))
    if name:
        (home / f".claude/sessions/{sid}.json").write_text(json.dumps({"pid": sleeper.pid, "sessionId": sid, "name": name, "cwd": folder}))


session("aaaa-1", "Sign-up page", "/home/sam/club-site", 600, "signup")
session("bbbb-2", "Import old recipes", "/home/sam/recipes", 1200, "recipes")
session("cccc-3", "Swipe between photos", "/home/sam/photo-app", 86400)

ENV = {k: v for k, v in os.environ.items() if k not in ("CLAUDE_CONFIG_DIR", "CLAUDE_CODE_ENTRYPOINT")} | {
    "HOME": str(home), "PATH": f"{tools}:{os.environ['PATH']}", "REVIEW_BOARD_URL": BASE, "AGENT_CLAUDE": str(tools / "claude"), "AGENT_EVERY": "0.5", "AGENT_LOOK": "1",
    "AGENT_USAGE": "0", "AGENT_STATE": str(conf / "agent.json"), "AGENT_SESSIONS": "2", "UPDATE_FIRST": "9999"}
r = subprocess.run([sys.executable, str(copy / "setup.py"), "--owner", "Sam", "--timezone", "UTC", "--no-deploy", BASE], env=ENV, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=120)
check("a fresh install, with Chat on because nobody was asked", r.returncode == 0 and json.loads((conf / "config.json").read_text())["chat"] is True, r.stdout + r.stderr)
assistant = subprocess.Popen([sys.executable, str(copy / "agent/agent.py")], env=ENV, stdout=open(home / "agent.log", "w"), stderr=subprocess.STDOUT)
said = lambda: [json.loads(x) for x in prompts.read_text().splitlines()] if prompts.exists() else []
log = lambda: (home / "agent.log").read_text()
rules = lambda: {r["rule"]: r["by"] for r in json.loads((conf / "learned.json").read_text())["rules"]} if (conf / "learned.json").exists() else {}

try:
    with sync_playwright() as p:
        b = p.chromium.launch()
        c = b.new_context(viewport={"width": 390, "height": 844}, color_scheme="dark", has_touch=True, is_mobile=True, device_scale_factor=2, service_workers="block")
        c.add_cookies([{"name": "board", "value": COOKIE, "url": BASE}])
        g = c.new_page()
        g.goto(BASE + "/")
        g.locator("label.found").nth(2).wait_for(timeout=40000)
        check("the page shows the two open sessions ticked and the recent one", g.locator("label.found b").all_inner_texts() == ["Sign-up page", "Import old recipes", "Swipe between photos"]
              and g.locator("input[name=pick]").evaluate_all("e => e.map(x => x.checked)") == [True, True, False], g.inner_text("main"))
        if OUT: g.screenshot(path=f"{OUT}/start-390-dark.png")
        g.locator("form.start .put").click(); g.wait_for_url(BASE + "/chat")

        def newest():
            g.goto(BASE + "/chat"); g.wait_for_timeout(200)
            return g.locator(".msg.agent").last.inner_text() if g.locator(".msg.agent").count() else ""

        def waits_for(text): return until(lambda: text in newest())
        def tap(label): g.get_by_role("button", name=label, exact=True).click(); g.wait_for_url(BASE + "/chat")

        ids = {i["title"]: i["id"] for i in api("GET", "items")}
        check("the two are tasks, being worked on", sorted(ids) == ["Import old recipes", "Sign-up page"] and all(i["state"] == "building" for i in api("GET", "items")), ids)
        check("then the first question, fixed words", waits_for("1 of 4. Both are on your board. What should go first?"), newest() + log())
        check("with the picks as buttons", g.locator(".taps button").all_inner_texts() == ["Sign-up page", "Import old recipes", "Only tell me where they stand"], g.locator(".taps button").all_inner_texts())
        if OUT: g.screenshot(path=f"{OUT}/chat-first-question-390-dark.png")
        small = b.new_context(viewport={"width": 320, "height": 568}, color_scheme="light", has_touch=True, is_mobile=True, device_scale_factor=2, service_workers="block")
        small.add_cookies([{"name": "board", "value": COOKIE, "url": BASE}])
        s = small.new_page(); s.goto(BASE + "/chat"); s.wait_for_timeout(400)
        check("on a small phone the buttons fit, each a finger high", s.evaluate("document.documentElement.scrollWidth <= innerWidth && [...document.querySelectorAll('.taps button')].every(e => e.getBoundingClientRect().height >= 44)"))
        s.wait_for_timeout(1500)
        check("320: no note lies over an answer", s.locator(".note").count() == 0 and s.locator(".taps .opt").count() > 1)
        if OUT: s.screenshot(path=f"{OUT}/chat-first-question-320-light.png")
        small.close()
        start = said()[0] if said() else ""
        check("one turn told the assistant to send each session one message", len(said()) == 1 and start.startswith("[Start job") and all(x in start for x in ("review rules", ids["Sign-up page"], ids["Import old recipes"], '"signup", id aaaa-1', '"recipes", id bbbb-2')) and "cccc" not in start, start)

        tap("Import old recipes")
        check("the next question", waits_for("2 of 4. How should I write to you?"), newest())
        check("it says what goes first", "Import old recipes goes first." in newest())
        told = said()[-1]
        item = api("GET", "items/" + ids["Import old recipes"])
        check("that one is marked first, and its session alone is told", item.get("first") and len(said()) == 2 and "Do this first" in told and "bbbb-2" in told and "aaaa-1" not in told, (item, told))
        check("with its buttons and Skip", g.locator(".taps button").all_inner_texts() == ["Very short", "Short, with the reason", "With all details", "Skip"])
        tap("Very short")
        check("the third", waits_for("3 of 4. When may I go ahead by myself?") and "Pushes, deploys, sent mail and deletes always need your typed yes." in newest(), newest())
        check("the answer is a rule, chosen at the start", rules() == {"Keep replies very short: the result and the next thing, nothing more.": "start"}, rules())
        tap("Ask before you start")
        check("the fourth", waits_for("4 of 4. What do you want to make next?"), newest())
        check("a second rule", "Ask me before you start on a piece of work." in rules() and len(rules()) == 2, rules())
        g.goto(BASE + "/learned")
        check("both are under Auto learning, to change or undo", "You chose it at the start" in g.content() and "Keep replies very short" in g.content() and "Ask me before you start" in g.content())
        newest(); n = len(said()); tap("A website")
        check("then the assistant takes over", waits_for("What is it for?") and len(said()) == n + 1 and 'tapped "A website"' in said()[-1] and "Start it" in said()[-1] and "[Tapped on a button" in said()[-1], (newest(), said()[n:]))
        check("with today's one question still free", "is still free" in said()[-1], said()[-1])

        g.fill("form.talk textarea", "ask me how I like lists"); g.click("form.talk .send")
        check("its question is shown without the mark", waits_for("Done.") and "asked" not in newest() and g.locator(".taps button").all_inner_texts() == ["Tables", "Lists"], newest())
        tap("Lists")
        check("and no second one that day", until(lambda: "is used up" in said()[-1]), said()[-1])
        check("no typed yes came of any of it", not any(i.get("typed") for i in api("GET", "items")))
        b.close()
finally:
    assistant.terminate(); assistant.wait(10)
    sleeper.terminate()

print("FAILED" if fails else "ALL PASS", fails)
sys.exit(bool(fails))
