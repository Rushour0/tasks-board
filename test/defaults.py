"""Good defaults and the mail check: what is on, what a switch changes, where the words go, and the Learned page. Needs an empty local board.
Usage: BASE=http://localhost:8799 uv run --with playwright==1.58.0 python test/defaults.py [screenshot folder]"""
import hashlib, hmac, json, os, shutil, subprocess, sys, tempfile, urllib.error, urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE, KEYS, ROOT = os.environ.get("BASE", "http://localhost:8799"), Path.home() / ".config/review-board", Path(__file__).resolve().parent.parent
assert "localhost" in BASE, "local board only"
OUT = sys.argv[1] if len(sys.argv) > 1 else None
KEY = (KEYS / "publish.key").read_text().strip()
COOKIE = hmac.new((KEYS / "view.key").read_text().strip().encode(), b"tasks-board-session-v1", hashlib.sha256).hexdigest()
home = Path(tempfile.mkdtemp(prefix="defaults-")).resolve()
conf = home / ".config/review-board"; conf.mkdir(parents=True)
(conf / "publish.key").write_text(KEY); (conf / "view.key").write_text((KEYS / "view.key").read_text())
sys.path.insert(0, str(ROOT / "agent")); sys.dont_write_bytecode = True
import learn
fails = 0


def check(name, ok, more=""):
    global fails
    fails += not ok
    print("ok  " if ok else "FAIL", name, "" if ok else str(more)[-900:])


DEFS = json.loads((ROOT / "src/defaults.json").read_text())
ids = [d["id"] for d in DEFS]
check("ten defaults, each short, for someone", len(ids) == len(set(ids)) == 10 and all(len(d["rule"]) <= 120 and len(d["short"].split()) <= 4 and d["for"] in ("assistant", "sessions", "both") for d in DEFS), [len(d["rule"]) for d in DEFS])
check("none is about a yes or what goes out", not [d["id"] for d in DEFS if any(w in d["rule"].lower() for w in ("yes", "push", "delete", "deploy", "permission"))])
template = (ROOT / "agent/CLAUDE.template.md").read_text()
check("the template says none of them a second time", not [x for x in ("150 words", "Next:", "Start with the result", "is no proof", "whole thread", "stays decided") if x in template])
check("and is at most 120 words longer than it was", len(template.split()) <= 1579 + 120, len(template.split()))

r = learn.Rules(conf)
whole = r.compose(template, "Sam")
check("the assistant has them before what was learned, and the person wins", "## Defaults\nWhat Sam taught you wins over these." in whole and DEFS[7]["rule"] in whole and whole.index("## Defaults") < whole.index("## Limits\nThese"), whole)
(conf / "config.json").write_text(json.dumps({"owner": "Sam", "url": BASE, "bin": str(ROOT / "bin")}))
md = home / "CLAUDE.md"
block = lambda: learn.with_defaults("<!-- tasks-board:start -->\n## Task board\n\n- A line.\n\n### Save usage\n\n- Slow timers.\n<!-- tasks-board:end -->\n", "Sam", r.load()["off"])
md.write_text("# Mine\n\n" + block())
(conf / "rules.json").write_text(json.dumps({"text": learn.with_defaults("## Task board\n\n- A line.", "Sam", []), "at": 1, "file": str(md)}))
check("sessions get theirs in the block, without the assistant's own", DEFS[0]["rule"] in md.read_text() and DEFS[7]["rule"] not in md.read_text() and md.read_text().index("### Defaults") < md.read_text().index("### Save usage"), md.read_text())
r.taps([{"n": 1, "do": "off", "id": "pages"}])
kept = json.loads((conf / "rules.json").read_text())
check("switched off: gone from the assistant, the block and what open sessions are told", DEFS[2]["rule"] not in r.compose(template, "Sam") and DEFS[2]["rule"] not in md.read_text()
      and DEFS[2]["rule"] not in kept["text"] and kept["at"] > 1 and md.read_text().startswith("# Mine") and md.read_text().count("### Defaults") == 1 and "Slow timers." in md.read_text(), md.read_text())
r.taps([{"n": 2, "do": "on", "id": "pages"}, {"n": 3, "do": "off", "id": "no-such"}])
check("and on again, once; an unknown one is nothing", r.load()["off"] == [] and md.read_text() == "# Mine\n\n" + block() and md.read_text().count(DEFS[2]["rule"]) == 1, md.read_text())
for n, i in enumerate(ids, 4): r.taps([{"n": n, "do": "off", "id": i}])
check("all off: no empty headings", "### Defaults" not in md.read_text() and "## Defaults" not in r.compose(template, "Sam"), md.read_text())
r.taps([{"n": 30, "do": "on", "id": "mail"}])
check("and back where it was", md.read_text().index("### Defaults") < md.read_text().index("### Save usage"), md.read_text())
quiet = learn.Rules(conf, False)
quiet.taps([{"n": 31, "do": "on", "id": "live"}, {"n": 32, "do": "add", "id": "p1", "rule": "Use big letters."}])
check("with Auto learning off the switches still work, and nothing is learned", "live" not in quiet.load()["off"] and not quiet.load()["rules"] and quiet.view().get("switched", []) == quiet.load()["off"])

# ---- the mail check ----
(conf / "learned.json").unlink()
HOOK = ROOT / "hooks/mail-style.py"
good = "Hi Mia,\n\nThe new version is on the demo. Could you look at the Reviews page by Tuesday?\n\nBest regards,\nSam"
bad = "Hey Mia, I'll shout when it's done \u2014 super easy"


def hook(text, key="body", tool="create_draft", raw=None):
    p = subprocess.run([sys.executable, str(HOOK)], env=os.environ | {"HOME": str(home)}, capture_output=True, text=True,
                       input=raw if raw is not None else json.dumps({"tool_name": "mcp__claude_ai_Gmail__" + tool, "tool_input": {key: text}}))
    assert p.returncode == 0 and not p.stderr, p.stderr
    return p.stdout


check("a good draft passes, plain and html", not hook(good) and not hook("<p>Hi Mia,</p>\n<p>It is on the demo.</p><p>Best regards,<br>Sam</p>", "htmlBody"))
why = hook(bad)
check("a chatty one is sent back, with what to change and the own name", all(x in why for x in ("deny", "greeting", "then Sam", "long dashes", "too chatty")), why)
check("an update too", bool(hook(bad, tool="update_draft")))
check("quoted history is not looked at", not hook(good + "\n\nOn Tue, 29 Dec 2026 Leo wrote:\n> hey \u2014 yeah"))
check("too long, and sounding made", "words" in hook(good.replace("The new", "word " * 220 + "The new")) and "machine-written" in hook(good.replace("The new", "I hope this email finds you well. The new")))
check("a send and a reply are left alone", not hook(bad, tool="send_message") and not hook(bad, tool="reply"))
check("what it cannot read passes", not hook("", raw="{") and not hook("x", "subject"))
other = "Bonjour Mia, la nouvelle version est en ligne. Peux-tu regarder la page des avis avant mardi ? Merci, Sam"
check("not English: only dashes and length", not hook(other) and "long dashes" in hook(other + " \u2014 merci") and "greeting" not in hook(other + " \u2014 merci"))
(conf / "config.json").write_text(json.dumps({"owner": "Sam", "url": BASE, "mail": {"tone": "friendly", "words": 10}}))
check("friendly lets chatty words be, and the length is the person's", "too chatty" not in hook(bad) and "bring it to 10" in hook(good))
(conf / "config.json").write_text(json.dumps({"owner": "Sam", "url": BASE, "mail": {"check": False}}))
check("switched off in the settings", not hook(bad))
(conf / "config.json").write_text(json.dumps({"owner": "Sam", "url": BASE}))


def review(text):
    f = home / "mail.json"
    f.write_text(json.dumps({"kind": "mail", "from": "sam@example.org", "to": ["mia@example.org"], "subject": "Demo", "text": text}))
    p = subprocess.run([sys.executable, str(ROOT / "bin/review"), "ask", "mail-1", "--title", "Mail to Mia", "--summary", "About the demo", "--project", "Garden", "--yes", "Send the mail to Mia", "--send-file", str(f)],
                       env=os.environ | {"HOME": str(home), "REVIEW_BOARD_URL": BASE}, capture_output=True, text=True, timeout=30)
    return p.returncode, p.stdout + p.stderr


code, out = review(bad)
check("the same check for a mail put on the board", code != 0 and "too chatty" in out, out)
code, out = review(good)
check("a good one goes up", code == 0, out)
(conf / "learned.json").write_text(json.dumps({"off": ["mail"]}))
check("the default switched off switches the check off, in both", not hook(bad) and review(bad)[0] == 0)


# ---- the page ----
def api(method, path, d=None):
    q = urllib.request.Request(BASE + "/api/" + path, method=method, data=d and json.dumps(d).encode(), headers={"authorization": "Bearer " + KEY})
    return json.loads(urllib.request.urlopen(q, timeout=20).read() or b"null")


view = {"off": False, "done": 0, "switched": [], "rules": [], "heard": [], "dropped": [], "own": []}
api("PUT", "learned", view)
with sync_playwright() as p:
    b = p.chromium.launch()
    for js in (True, False):
        c = b.new_context(viewport={"width": 390, "height": 844}, color_scheme="dark", has_touch=True, is_mobile=True, device_scale_factor=2, java_script_enabled=js, service_workers="block")
        c.add_cookies([{"name": "board", "value": COOKIE, "url": BASE}])
        g = c.new_page(); g.goto(BASE + "/learned"); g.wait_for_timeout(300)
        row = g.locator(".good .r").nth(2)
        check(f"js {js}: the defaults are there, closed", g.locator(".good summary").inner_text() == "Good defaults" and not row.is_visible())
        g.locator(".good summary").click()
        on = lambda: row.locator("button[aria-pressed=true]").inner_text()
        small = g.evaluate("[...document.querySelectorAll('.good button, .good summary')].map(e => e.getBoundingClientRect().height).filter(h => h < 44)")
        check(f"js {js}: each with its switch, big enough, nothing sideways", g.locator(".good .r").count() == 10 and on() == "On" and not small and g.evaluate("document.documentElement.scrollWidth <= innerWidth"), small)
        row.get_by_role("button", name="Off").click(); g.wait_for_timeout(600)
        check(f"js {js}: a press switches it off, the group stays open", row.is_visible() and on() == "Off", g.url)
        if OUT and js: g.screenshot(path=f"{OUT}/learned-defaults-390-dark.png")
        got = api("GET", "messages?after=0&machine=testmachine1&learn=1")
        check(f"js {js}: the laptop gets the press", [(t["do"], t["id"]) for t in got["taps"]][-1] == ("off", "pages"), got)
        row.get_by_role("button", name="On").click(); g.wait_for_timeout(600)
        check(f"js {js}: and on again", on() == "On")
    api("PUT", "learned", view | {"off": True})
    g.goto(BASE + "/learned?defaults")
    g.locator(".good .r").first.get_by_role("button", name="Off").click(); g.wait_for_timeout(600)
    check("with Auto learning off they can still be switched", g.locator(".good .r").first.locator("button[aria-pressed=true]").inner_text() == "Off" and "Auto learning is off" in g.inner_text("main"))
    b.close()

print("FAILED" if fails else "ALL PASS", fails)
sys.exit(bool(fails))
