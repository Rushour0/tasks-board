"""What the laptop says is being worked on: names only, open ones first, the last two weeks, fast. A pretend home folder. Also: a board that
was in use before never shows the first page by itself. Needs an empty local board.
Usage: python3 test/found.py"""
import hashlib, hmac, json, os, stat, sys, tempfile, time, urllib.request
from pathlib import Path

BASE, KEYS = os.environ.get("BASE", "http://localhost:8799"), Path.home() / ".config/review-board"
assert "localhost" in BASE, "local board only"
VIEW, PUB = ((KEYS / n).read_text().strip() for n in ("view.key", "publish.key"))
home = Path(tempfile.mkdtemp(prefix="found-")).resolve(); os.environ["HOME"] = str(home)
os.environ.pop("CLAUDE_CONFIG_DIR", None)
conf = home / ".config/review-board"; conf.mkdir(parents=True)
(conf / "config.json").write_text(json.dumps({"owner": "Sam", "accounts": {str(home / "work"): str(home / ".claude-work")}}))
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "agent")); sys.dont_write_bytecode = True
import found

fails, now, DAY = 0, time.time(), 86400


def check(name, ok, more=""):
    global fails
    fails += not ok
    print("ok  " if ok else "FAIL", name, "" if ok else str(more)[:600])


def session(sid, title=None, ai=None, folder="/home/sam/club-site", ago=1, entry="cli", account=".claude", name=None, more=()):
    """A record as Claude Code writes it, and the file of an open session when "name" is given."""
    d = home / account / "projects" / folder.replace("/", "-"); d.mkdir(parents=True, exist_ok=True)
    lines = [{"type": "user", "cwd": folder, "entrypoint": entry, "sessionId": sid, "message": {"content": "SECRET FIRST PROMPT /private/path"}}, *more]
    if ai: lines.append({"type": "ai-title", "aiTitle": ai, "sessionId": sid})
    if title: lines.append({"type": "custom-title", "customTitle": title, "sessionId": sid})
    f = d / f"{sid}.jsonl"; f.write_text("".join(json.dumps(x, separators=(",", ":")) + "\n" for x in lines))
    os.utime(f, (now - ago * DAY, now - ago * DAY))
    if name is not None:
        s = home / account / "sessions"; s.mkdir(parents=True, exist_ok=True)
        (s / f"{sid}.json").write_text(json.dumps({"pid": os.getpid(), "sessionId": sid, "name": name, "cwd": folder, "entrypoint": entry}))
    return f


session("open-1", title="Sign-up page", ai="An older guess", name="signup", ago=.01)
session("open-2", ai="Import old recipes", folder="/home/sam/recipes", name="No name yet", ago=.2, account=".claude-work")
session("past-1", ai="Swipe between photos", folder="/home/sam/photo-app", ago=1)
session("past-2", folder="/home/sam/garden", ago=3)
session("twice", ai="Swipe between photos", folder="/home/sam/photo-app", ago=2)
session("old", title="Too old", ago=15)
session("script", title="A script", entry="sdk-cli", ago=1)
session("mine", title="The assistant", folder=str(ROOT / "agent"), ago=1)
session("chat", title="The assistant too", name="Tasks chat", ago=1)
session("helper", title="A helper", more=[{"type": "user", "isSidechain": True}], ago=1)
session("agent-abc", title="A helper's own file", ago=1)
deep = home / ".claude/projects/-home-sam-club-site/open-1/subagents"; deep.mkdir(parents=True)
(deep / "agent-1.jsonl").write_text(json.dumps({"type": "user", "cwd": "/x/y"}) + "\n")
session("words", folder="/home/sam/garden-2", ago=4, more=[{"type": "user", "message": {"content": '"type":"custom-title","customTitle":"From a message"'}}])

got = found.look()
names = [r["title"] for r in got]
check("open ones first, then the newest, one for each title and folder", names == ["Sign-up page", "Import old recipes", "Swipe between photos", "garden", "garden-2"], names)
check("open ones say so and carry their session's name", [(r["open"], r["name"]) for r in got[:3]] == [(True, "signup"), (True, "No name yet"), (False, "")], got[:3])
check("the folder's name only, and the last change", got[0]["project"] == "club-site" and abs(got[2]["at"] - (now - DAY) * 1000) < 5000, got)
sent = json.dumps(got)
check("no path, message text or session id goes to the board", not any(x in sent for x in (str(home), "/home/sam", "SECRET", "open-1", "past-1")) and set(got[0]) == {"id", "title", "project", "at", "open", "name"}, sent)
kept = json.loads(found.FILE.read_text())
check("which is which stays here, for the person only", kept[got[0]["id"]] == {"sessionId": "open-1", "folder": "/home/sam/club-site"} and stat.S_IMODE(found.FILE.stat().st_mode) == 0o600, kept)

session("long", title="x" * 300, ago=.5)
check("a title is cut to 80", max(len(r["title"]) for r in found.look()) == 80)
for n in range(30):
    session(f"many-{n}", title=f"Task {n}", ago=5 + n / 100)
check("24 at most", len(found.look()) == 24)

big = home / ".claude/projects/-home-sam-big"; big.mkdir()
line = json.dumps({"type": "assistant", "message": {"content": "y" * 3000}}) + "\n"
for n in range(2000):
    f = big / f"b{n}.jsonl"
    f.write_text(json.dumps({"type": "user", "cwd": "/home/sam/big", "entrypoint": "cli"}) + "\n" + line * 30 + json.dumps({"type": "ai-title", "aiTitle": f"Big {n % 10}"}) + "\n")
started = time.time()
rows = found.look()
check("2,000 files in under 2 seconds", time.time() - started < 2 and len(rows) == 24, f"{time.time() - started:.2f} s, {len(rows)} rows")

# ---- a board that already has a task ----
def ask(method, path, data=None, cookie=False):
    head = {"cookie": "board=" + hmac.new(VIEW.encode(), b"tasks-board-session-v1", hashlib.sha256).hexdigest()} if cookie else {"authorization": "Bearer " + PUB}
    return urllib.request.urlopen(urllib.request.Request(BASE + path, method=method, data=data and json.dumps(data).encode(), headers=head), timeout=20).read().decode()


ask("PUT", "/api/items/from-before", {"state": "done", "title": "From before"})
check("a board that was in use before shows its home page", "What are you working on?" not in ask("GET", "/", cookie=True))
ask("DELETE", "/api/items/from-before")
check("also once its tasks are gone", "What are you working on?" not in ask("GET", "/", cookie=True))
check("and nothing found is kept for it", json.loads(ask("POST", "/api/found", {"list": []}))["wanted"] is False)

print("FAILED" if fails else "ALL PASS", fails)
sys.exit(bool(fails))
