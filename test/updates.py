"""Versions and updates on the laptop: agent/updates.py alone, against made-up git repositories in a temporary folder, with a pretend board
and pretend setup.py, bin/server, npm and ssh. Nothing real is run or reached.
Usage: python3 test/updates.py   (about a minute)"""
import json, os, plistlib, re, shutil, subprocess, sys, tempfile, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE, fails = Path(__file__).resolve().parent.parent, 0
TOP = Path(tempfile.mkdtemp(prefix="board-updates-")).resolve()
HOME, BIN = TOP / "home", TOP / "bin"
CONF = HOME / ".config/review-board"
PLIST = HOME / "Library/LaunchAgents/com.tasks-board.agent.plist"
for d in (CONF, PLIST.parent, BIN): d.mkdir(parents=True)
VIEW, PUB, VAPID, TOKEN = "view-key-made-up-0123456789", "publish-key-made-up-0123456789", "vapid-d-made-up-0123456789", "ghp_" + "a1" * 18
board = {"board": "1.2.0", "have": "", "at": 0, "puts": [], "said": [], "press": None, "busy": []}


class Board(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def answer(self, d):
        b = json.dumps(d).encode()
        self.send_response(200); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def body(self): return json.loads(self.rfile.read(int(self.headers["Content-Length"])))
    def do_GET(self):
        if self.path.startswith("/api/bell"): return self.send_error(404)
        if self.path == "/api/answers": return self.answer([])
        if self.path.startswith("/api/messages"):  # the assistant's poll; a press waits in the answer, as on the board
            p = board["press"] if "update=1" in self.path else None
            return self.answer({"messages": [], "taps": [], "update": p} if p else [])
        self.answer({"board": board["board"], "have": board["have"], "ago": int((time.time() - board["at"]) * 1000) if board["at"] else None})
    def do_PUT(self):
        d = self.body()
        if self.path == "/pretend": board["board"] = d["board"]
        else:
            board["puts"].append(d)
            if "have" in d: board.update(have=d["have"], at=time.time())
        self.answer({"ok": True})
    def do_POST(self):
        d = self.body()
        if self.path == "/api/messages": board["said"].append(d)
        if self.path == "/api/agent": board["busy"].append(d["busy"])
        self.answer({"ok": True})


web = ThreadingHTTPServer(("127.0.0.1", 0), Board)
threading.Thread(target=web.serve_forever, daemon=True).start()
URL = f"http://127.0.0.1:{web.server_port}"

# setup.py and bin/server of the made-up repository: they say what was called, and fail or hang when plan.json names them.
PRETEND = r'''import json, os, sys, time, urllib.request
from pathlib import Path
H = Path.home(); CONF = H / ".config/review-board"
v = json.loads(Path("package.json").read_text())["version"]
plan = json.loads((H / "plan.json").read_text())
what = "server" if sys.argv[0].endswith("server") else "chat" if "--no-deploy" in sys.argv else "setup"
with open(H / "calls", "a") as f: f.write(f"{what} {v} {os.getsid(0)}\n")
key = f"{what} {v}"
if key in plan.get("hang", []): time.sleep(60)
def put(path, data):
    urllib.request.urlopen(urllib.request.Request(os.environ["REVIEW_BOARD_URL"] + path, json.dumps(data).encode(), method="PUT"), timeout=5).read()
conf = json.loads((CONF / "config.json").read_text())
(CONF / "config.json").write_text(json.dumps({**conf, "touched_by": key}))
if key in plan.get("fail", []):
    print("Uploading...")
    print("upload refused for " + " ".join((CONF / n).read_text().strip() for n in ("publish.key", "view.key")) + " " + plan["token"] + " " + str(H), file=sys.stderr)
    sys.exit(1)
if what != "chat" and key not in plan.get("noboard", []): put("/pretend", {"board": v})
if what == "chat" and key not in plan.get("silent", []): put("/api/version", {"have": "1.2.0" if key in plan.get("stale", []) else v})
if what == "setup" and key in plan.get("early", []): put("/api/version", {"have": v})
'''

os.environ.update(HOME=str(HOME), REVIEW_BOARD_URL=URL, UPDATE_CHECK="2", UPDATE_STEP="8", PATH=f"{BIN}:{os.environ['PATH']}", GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1",
                  **{f"GIT_{who}_{what}": value for who in ("AUTHOR", "COMMITTER") for what, value in (("NAME", "Sam"), ("EMAIL", "sam@example.org"))})
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE / "agent"))
import updates

for name, body in (("npm", 'echo npm "$@" >> "$HOME/calls"; [ ! -e "$HOME/npm-fails" ] || { echo "npm could not install"; exit 1; }'), ("ssh", 'echo ssh "$@" >> "$HOME/calls"; [ ! -e "$HOME/sudo-asks" ]')):
    (BIN / name).write_text(f"#!/bin/sh\n{body}\n"); (BIN / name).chmod(0o755)


def check(name, ok, more=""):
    global fails
    fails += not ok
    print("ok  " if ok else "FAIL", name, "" if ok else str(more)[:900])


def git(where, *a):
    return subprocess.run(["git", *a], cwd=where, check=True, capture_output=True, text=True).stdout.strip()


def commit(where, version, subject, **files):
    files = {"package.json": json.dumps({"version": version}), **files}
    for name, text in files.items():
        path = where / name.replace("__", "/"); path.parent.mkdir(parents=True, exist_ok=True); path.write_text(text)
    git(where, "add", "-A"); git(where, "commit", "-q", "--allow-empty", "-m", subject)
    return git(where, "rev-parse", "HEAD")


n = 0


def world(*releases, started=True, where="cloudflare", detached=False, lock=False, bad=None, offer=True, assistant=False, **plan):
    """A bare "GitHub" with tags, a clone of it as this person has it (version 1.2.0), their settings and an assistant that setup.py started."""
    global n
    n += 1
    work, hub, copy = TOP / f"{n}/work", TOP / f"{n}/github", TOP / f"{n}/tasks-board"
    work.mkdir(parents=True)
    git(work, "init", "-q", "-b", "main")
    whole = {p.relative_to(HERE).as_posix().replace("/", "__"): p.read_text() for d in ("agent", "bin") for p in (HERE / d).iterdir() if p.is_file() and p.name != "CLAUDE.md"} if assistant else {}
    old = commit(work, "1.2.0", "Start", **{**whole, ".gitignore": "__pycache__/\nagent/CLAUDE.md\n", "setup.py": PRETEND, "bin__server": PRETEND, "src__learn.json": (HERE / "src/learn.json").read_text(),
                                             "agent__updates.py": (HERE / "agent/updates.py").read_text(), "package-lock.json": "one", "notes.txt": "a"})
    git(TOP, "init", "-q", "--bare", "-b", "main", str(hub))
    git(work, "remote", "add", "origin", str(hub)); git(work, "push", "-q", "origin", "main")
    git(TOP, "clone", "-q", str(hub), str(copy))
    new = {}
    for version in releases or ("1.3.0",):
        new[version] = commit(work, bad or version, f"Add the {version} thing", **{f"thing-{version}": "x"}, **({"package-lock.json": "two"} if lock else {}))
        git(work, "tag", "-a", f"v{version}", "-m", f"Version {version}\n\nNot a line of news.\n- Pages come short or full.\n- <b>Bold</b> & more.")
    git(work, "push", "-q", "origin", "main", "--tags")
    if detached: git(copy, "checkout", "-q", "--detach")
    (CONF / "config.json").write_text(json.dumps({"url": URL, "owner": "Sam", "where": where, "ssh": "pretend-host"}, indent=2) + "\n")
    (CONF / "view.key").write_text(VIEW + "\n"); (CONF / "publish.key").write_text(PUB + "\n"); (CONF / "vapid.json").write_text(json.dumps({"d": VAPID}))
    for f in ("calls", "npm-fails", "sudo-asks"): (HOME / f).unlink(missing_ok=True)
    for f in ("update-offer.json", "update-back.json", "update-back"):
        p = CONF / f; shutil.rmtree(p) if p.is_dir() else p.unlink(missing_ok=True)
    if started: PLIST.write_bytes(plistlib.dumps({"ProgramArguments": ["python3", str(copy / "agent/agent.py")]}))
    else: PLIST.unlink(missing_ok=True)
    (HOME / "plan.json").write_text(json.dumps({"token": TOKEN, **plan}))
    board.update(board="1.2.0", have="1.2.0", at=time.time() - 100, puts=[], said=[], press=None, busy=[])
    w = type("World", (), {})()
    w.work, w.hub, w.copy, w.old, w.new, w.to = work, hub, copy, old, new, list(new)[-1]
    if offer:
        updates.put(CONF / "update-offer.json", json.dumps({"version": w.to, "commit": new[w.to]}).encode())
    w.conf = (CONF / "config.json").read_bytes()
    return w


outputs = []


def install(w, version=None, sha=None):
    r = subprocess.run([sys.executable, "-I", "-B", str(w.copy / "agent/updates.py"), "--install", version or w.to, sha or w.new[w.to]], cwd=w.copy, capture_output=True, text=True, timeout=90)
    outputs.append(r.stdout + r.stderr)
    return r


head = lambda w: git(w.copy, "rev-parse", "HEAD")
calls = lambda: [" ".join(x.split()[:2]) for x in (HOME / "calls").read_text().splitlines()] if (HOME / "calls").exists() else []
states = lambda: [p["state"] for p in board["puts"] if "state" in p]
last = lambda: (states()[-1] if states() else None) or {}
said = lambda: [m["text"] for m in board["said"]]
clean = lambda w: git(w.copy, "status", "--porcelain", "--untracked-files=no") == ""
left = lambda: [p.name for p in (CONF / "update-back.json", CONF / "update-back") if p.exists() and (p.is_dir() or p.suffix)]

# --- looking
w = world("1.9.0", "1.10.0", offer=False)
for odd in ("v2.0", "v9.9.9-rc1", "9.9.9", "v10.0.0.1", "release-v99.0.0", "V50.0.0"): git(w.work, "tag", odd)
git(w.work, "push", "-q", "origin", "--tags")
found = updates.look(w.copy)
new = found["new"] or {}
check("the newest by number, not by text, and only tags named exactly vN.N.N", new.get("version") == "1.10.0" and new.get("commit") == w.new["1.10.0"] and found["blocked"] is None, found)
check("what is new comes from the lines of the tag that start with a dash", new["notes"] == ["Pages come short or full.", "<b>Bold</b> & more."], new)
check("and what changed in the code from the commits in between", new["changes"] == ["Add the 1.10.0 thing", "Add the 1.9.0 thing"], new)
check("looking checks nothing out and makes no tag here", head(w) == w.old and git(w.copy, "tag") == "" and json.loads((w.copy / "package.json").read_text())["version"] == "1.2.0")
git(w.work, "tag", "-a", "v1.11.0", "-m", "\n".join(f"- {k} " + "x" * 300 for k in range(9))); git(w.work, "push", "-q", "origin", "--tags")
notes = updates.look(w.copy)["new"]["notes"]
check("at most 6 lines, each cut at 160 characters", len(notes) == 6 and all(len(x) == 160 for x in notes), [len(x) for x in notes])
commit(w.work, "1.12.0", "Twelve\n\n- A line from the commit"); git(w.work, "tag", "v1.12.0"); git(w.work, "push", "-q", "origin", "main", "--tags")
check("a tag without a message of its own takes the commit's", updates.look(w.copy)["new"]["notes"] == ["A line from the commit"])
w = world("1.1.0", offer=False)
check("a lower number is not offered", updates.look(w.copy) == {"new": None, "blocked": None})
w = world(offer=False); git(w.copy, "pull", "-q"); (w.copy / "package.json").write_text('{"version": "1.2.0"}')
git(w.copy, "commit", "-qam", "still says 1.2.0")
check("a copy that is ahead of the tag is offered nothing", updates.look(w.copy) == {"new": None, "blocked": None})
w = world(offer=False)
for k in range(7): (w.copy / f"mine-{k}").write_text("x")
git(w.copy, "add", "-A")
b = updates.look(w.copy)["blocked"]
check("changed files: no button, at most 5 names and the line to type", b and b["why"] == "changed" and b["files"] == [f"mine-{k}" for k in range(5)] and b["line"].endswith("tasks-board && git pull && python3 setup.py"), b)
w = world(offer=False); (w.copy / "scratch").write_text("x")
check("a file git does not track is not a change", updates.look(w.copy)["blocked"] is None)
commit(w.copy, "1.2.0", "my own work", **{"mine.txt": "x"})
b = updates.look(w.copy)["blocked"]
check("commits of your own: no button either", b and b["why"] == "changed" and "mine.txt" in b["files"], b)
w = world(offer=False); git(w.copy, "commit", "-q", "--allow-empty", "-m", "empty")
check("also when your commit holds no file", (updates.look(w.copy)["blocked"] or {}).get("why") == "changed")
w = world(offer=False, started=False, where="server")
b = updates.look(w.copy)["blocked"]
check("not started by setup.py: no button, and an own server gets its command too", b["why"] == "setup" and b["line"].endswith("git pull && bin/server update && python3 setup.py"), b)
w = world(offer=False); PLIST.write_bytes(plistlib.dumps({"ProgramArguments": ["python3", "/somewhere/else/agent/agent.py"]}))
check("started from another folder counts as not", (updates.look(w.copy)["blocked"] or {}).get("why") == "setup")

# --- the assistant's part
w = world(offer=False)
told = []
call = lambda method, path, data: told.append((method, path, data))
looker = updates.Looker(w.copy)
looker.tick(call); looker.tick(call)
check("at the start only the version goes out, once, and the first look waits", told == [("PUT", "/api/version", {"have": "1.2.0", "off": False})] and looker.due - time.time() > 200 and not (CONF / "update-offer.json").exists(), told)
looker.due = 0; looker.tick(call)
check("then it looks and tells the board", len(told) == 2 and told[-1][2]["new"]["version"] == "1.3.0" and looker.due - time.time() > 80_000, told)
check("and remembers what it offered", json.loads((CONF / "update-offer.json").read_text()) == {"version": "1.3.0", "commit": w.new["1.3.0"]})
looker.due = 0; looker.tick(call)
check("nothing changed: nothing is sent", len(told) == 2, told)
(w.copy / "package.json").write_text('{"version": "1.3.0"}'); looker.tick(call)
check("it keeps saying the version it started with", looker.have == "1.2.0" and len(told) == 2)
git(w.copy, "checkout", "-q", "package.json"); git(w.copy, "remote", "set-url", "origin", str(TOP / "nowhere"))
looker.due = 0; looker.tick(call)
check("no network: silent, and what was found stays", updates.look(w.copy) is None and len(told) == 2, told)
git(w.copy, "remote", "remove", "origin")
check("no origin: silent", updates.look(w.copy) is None)
check("not a git copy: silent", updates.look(TOP) is None)
told.clear(); off = updates.Looker(w.copy, on=False); off.due = 0
looked, real = [], updates.look
updates.look = lambda root: looked.append(root)
off.tick(call); updates.look = real
check("\"updates\": false looks nowhere", not looked and told[-1][2] == {"have": "1.2.0", "off": True, "new": None, "blocked": None}, (looked, told))
updates.put(CONF / "update-back.json", json.dumps({"old": w.old, "to": "1.3.0", "from": "1.2.0"}).encode())
told.clear(); updates.Looker(w.copy).tick(call)
state = told[-1][2].get("state", {})
check("an install that was cut off is said, with the lines to type", state.get("stuck") and f"git reset --keep {w.old[:12]}" in state["lines"] and "python3 setup.py" in state["lines"], told)
told.clear(); updates.Looker(w.copy).tick(call)
check("and only once", "state" not in told[-1][2], told)

# --- with Chat off: the use of Claude starts the look
def used(w, command=("hooks/review-link.py",), chat=False, **more):
    """One use of the hook or the command from the person's copy, then what reached the board."""
    (CONF / "config.json").write_text(json.dumps({"url": URL, "owner": "Sam", "chat": chat, **more}))
    board["puts"].clear(); start = time.time()
    subprocess.run([sys.executable, str(w.copy / command[0]), *command[1:]], input="{}", capture_output=True, text=True)
    took, end = time.time() - start, time.time() + (6 if chat is False else 2)
    while not board["puts"] and time.time() < end: time.sleep(.05)
    return board["puts"][-1] if board["puts"] else None, took
mark, parts = CONF / "update-look", {"hooks__review-link.py": (HERE / "hooks/review-link.py").read_text(), "bin__board.py": (HERE / "bin/board.py").read_text(), "bin__review": (HERE / "bin/review").read_text()}
def fresh(**more):
    w = world(offer=False, started=False, **more); mark.unlink(missing_ok=True)
    for name, text in parts.items(): f = w.copy / name.replace("__", "/"); f.parent.mkdir(exist_ok=True); f.write_text(text)
    (w.copy / ".git/info/exclude").write_text("hooks/\nbin/board.py\nbin/review\n")
    return w
w = fresh()
got, took = used(w)
check("Chat off: one use of Claude, and the board knows the new version", got and got["have"] == "1.2.0" and got["new"]["version"] == "1.3.0" and got["blocked"] == {"why": "chat", "line": updates.by_hand(w.copy)}, got)
check("the hook does not wait for it", took < 1.5, took)
got, took = used(w)
got = got or used(w, ("bin/review", "rules"))[0]
check("a second use the same day looks nowhere", got is None, got)
os.utime(mark, (time.time() - 27 * 3600,) * 2)
check("the next day the command does it too", (used(w, ("bin/review", "rules"))[0] or {}).get("new", {}).get("version") == "1.3.0")
mark.unlink()
check("Chat on: the assistant looks, so this does not", used(w, chat=True)[0] is None and not mark.exists())
check("\"updates\": false asks no one but your own board", used(w, updates=False)[0] == {"have": "1.2.0", "off": True, "new": None, "blocked": None})
git(w.copy, "remote", "set-url", "origin", str(TOP / "nowhere")); mark.unlink()
got = used(w)[0]; time.sleep(.2)
check("no network: only the version here is said, and an hour later it is tried again", got == {"have": "1.2.0", "off": False} and 24.9 * 3600 < time.time() - mark.stat().st_mtime < 25.1 * 3600, got)
w = fresh(); (w.copy / "notes.txt").write_text("mine")
check("changes of your own are still named", (used(w)[0]["blocked"] or {}).get("why") == "changed")

# --- the press
good = {"id": 5, "age": 1000, "version": "1.3.0", "commit": "a" * 40}
check("a fresh press is taken once", updates.wanted(good, None) and not updates.wanted(good, 5) and not updates.wanted(None, None))
check("a press older than 10 minutes is dropped", not updates.wanted({**good, "age": 600_001}, None) and not updates.wanted({**good, "age": -1}, None))
check("nothing strange in a press", not any(updates.wanted({**good, **x}, None) for x in ({"version": "1.3"}, {"version": "1.3.0; rm"}, {"commit": "HEAD"}, {"commit": "--upload-pack=x"})))

# --- the install that works
for where, detached, lock in (("cloudflare", False, False), ("cloudflare", True, True), ("server", False, True)):
    w = world(where=where, detached=detached, lock=lock)
    kind = f"{where}{', detached' if detached else ''}"
    r = install(w)
    first = ["server 1.3.0", "chat 1.3.0"] if where == "server" else ["setup 1.3.0", "chat 1.3.0"]
    want = (["ssh -o"] if where == "server" else []) + (["npm ci"] if lock and where == "cloudflare" else []) + first
    check(f"{kind}: moved forward and the two commands ran", r.returncode == 0 and head(w) == w.new["1.3.0"] and calls() == want, (r.stderr, calls(), states()))
    check(f"{kind}: on the branch it was on", git(w.copy, "rev-parse", "--abbrev-ref", "HEAD") == ("HEAD" if detached else "main"))
    check(f"{kind}: five steps, then nothing", [s and s.get("step") for s in states()] == [1, 2, 3, 4, 5, None] and all(s["to"] == "1.3.0" and s["from"] == "1.2.0" and s["of"] == 5 for s in states()[:-1]), states())
    check(f"{kind}: one message in Chat, the offer is gone, and nothing is left behind", said() == ["Version 1.3.0 is running."] and board["puts"][-1]["new"] is None and board["puts"][-1]["have"] == "1.3.0" and not left(), (said(), board["puts"][-1], left()))
    check(f"{kind}: the settings are what setup.py wrote", json.loads((CONF / "config.json").read_text())["touched_by"] == "chat 1.3.0")

# --- refused: nothing is touched
def refused(name, w, words, **more):
    r = install(w, **more)
    check(f"{name}: refused with a plain reason, nothing touched", words in last().get("refused", "") and head(w) in (w.old, getattr(w, "mine", w.old)) and not [c for c in calls() if not c.startswith("ssh")]
          and not said() and (CONF / "config.json").read_bytes() == w.conf and not left(), (r.stderr, states(), calls(), said()))


w = world(); commit(w.work, "1.3.0", "moved"); git(w.work, "tag", "-f", "-a", "v1.3.0", "-m", "- other"); git(w.work, "push", "-q", "-f", "origin", "main", "--tags")
refused("the tag moved after the offer", w, "This version was changed on GitHub since you looked. Nothing was done.")
check("and the board is told what is there now", board["puts"][-1].get("new", {}).get("commit") not in (None, w.new["1.3.0"]), board["puts"][-1])
w = world(); refused("a commit that was not offered", w, "not the version this laptop offered", sha=w.old)
w = world(offer=False); refused("nothing was offered here", w, "not the version this laptop offered")
w = world("1.1.0"); refused("an older number", w, "not the version this laptop offered")
w = world(); (w.copy / "notes.txt").write_text("mine")
refused("a changed file", w, "Your copy has changes of its own.")
check("and the change is still there", (w.copy / "notes.txt").read_text() == "mine")
w = world(); w.mine = commit(w.copy, "1.2.0", "mine", **{"mine.txt": "x"})
refused("a commit of your own", w, "Your copy has changes of its own.")
w = world(started=False); refused("not started by setup.py", w, "not started by setup.py")
w = world(); git(w.copy, "remote", "set-url", "origin", str(TOP / "nowhere"))
refused("no network", w, "GitHub could not be reached.")
w = world(where="server"); (HOME / "sudo-asks").touch()
refused("a server that asks for a password", w, "Your server asks for a password")

# --- one at a time
w = world()
with open(CONF / "update.lock", "a") as held:
    updates.fcntl.flock(held, updates.fcntl.LOCK_EX)
    seen = updates.busy()
    r = install(w)
check("two at once: the second one leaves at once and does nothing", seen and not updates.busy() and r.returncode and "running already" in r.stderr and head(w) == w.old and not board["puts"] and not calls(), (seen, r.returncode, r.stderr, board["puts"]))

# --- started by the assistant
w = world()
p = updates.start(w.copy, "1.3.0", w.new["1.3.0"])
session = os.getsid(p.pid)
check("it runs from the settings folder, in a session of its own", (CONF / "updates.py").read_bytes() == (HERE / "agent/updates.py").read_bytes() and session == p.pid != os.getsid(0) and updates.busy(), (session, p.pid))
p.wait(60)
check("and finishes there", head(w) == w.new["1.3.0"] and said() == ["Version 1.3.0 is running."], (states(), said()))


# --- the assistant itself: it says its version, looks, takes a press from its poll, and pauses until the install is over
def until(ok, most=40):
    end = time.time() + most
    while not ok() and time.time() < end: time.sleep(.05)
    return ok()


w = world(offer=False, assistant=True)
board.update(have="", at=0)
(BIN / "claude").write_text("#!/bin/sh\ncat >/dev/null\n"); (BIN / "claude").chmod(0o755)
env = {**os.environ, "UPDATE_FIRST": "0", "AGENT_CLAUDE": str(BIN / "claude"), "AGENT_USAGE": "0", "AGENT_SESSIONS": ".5", "AGENT_EVERY": ".2", "AGENT_LOOK": ".3", "PYTHONDONTWRITEBYTECODE": "1"}
with open(TOP / "agent.log", "w") as out:
    a = subprocess.Popen([sys.executable, str(w.copy / "agent/agent.py")], env=env, stdout=out, stderr=out)
try:
    check("the assistant says its version and what is newer", until(lambda: any((p.get("new") or {}).get("version") == "1.3.0" for p in board["puts"])) and board["have"] == "1.2.0", (board["puts"], (TOP / "agent.log").read_text()))
    board["press"] = {"id": 1, "age": 700_000, "version": "1.3.0", "commit": w.new["1.3.0"]}
    time.sleep(1.5)
    check("a press older than 10 minutes does nothing", head(w) == w.old and not calls() and not states(), (calls(), states()))
    board["press"] = {"id": 2, "age": 100, "version": "1.3.0", "commit": w.new["1.3.0"]}
    done = until(lambda: said() and "Updating to a new version" in board["busy"] and board["busy"][-1] == "")
    check("a fresh one installs once, with Chat paused for that time", done and head(w) == w.new["1.3.0"] and said() == ["Version 1.3.0 is running."] and calls() == ["setup 1.3.0", "chat 1.3.0"], (said(), calls(), states(), board["busy"][-5:], (TOP / "agent.log").read_text()))
    time.sleep(1.5)
    check("the same press is not taken again", calls() == ["setup 1.3.0", "chat 1.3.0"] and said() == ["Version 1.3.0 is running."], (calls(), said()))
finally:
    a.kill(); a.wait()


# --- it fails, and goes back
def back(name, w, words, ran):
    r = install(w)
    why = last().get("back", "")
    check(f"{name}: back on the old commit with the old settings", head(w) == w.old and clean(w) and (CONF / "config.json").read_bytes() == w.conf and not left() and PLIST.exists(), (r.stderr, states(), head(w), left()))
    check(f"{name}: one sentence says what failed", words in why and len(why) <= 200 and "\n" not in why and last()["to"] == w.to and last()["from"] == "1.2.0", why or states())
    check(f"{name}: said once in Chat", said() == ["Version 1.3.0 did not work, you are back on 1.2.0."], said())
    check(f"{name}: the commands that ran", calls() == ran, calls())


w = world(); (CONF / "update-back").write_text("in the way")
back("saving the way back fails", w, "Something broke", []); (CONF / "update-back").unlink(missing_ok=True)
w = world(); (w.copy / "thing-1.3.0").write_text("in the way")
back("moving forward fails", w, "Moving your copy forward:", [])
w = world(bad="1.2.5")
back("the tag says another number than the code", w, "package.json does not say this version", [])
w = world(lock=True); (HOME / "npm-fails").touch()
r = install(w)
check("npm fails both ways: stuck, with the lines to type", last().get("stuck", "").startswith("Installing what the board needs: npm could not install") and head(w) == w.old and (CONF / "config.json").read_bytes() == w.conf, states())
w = world(fail=["setup 1.3.0"])
back("updating the board fails", w, "Updating the board: upload refused for [hidden] [hidden] [hidden] ~", ["setup 1.3.0", "setup 1.2.0", "chat 1.2.0"])
w = world(fail=["chat 1.3.0"])
back("restarting Chat fails", w, "Restarting Chat:", ["setup 1.3.0", "chat 1.3.0", "setup 1.2.0", "chat 1.2.0"])
w = world(silent=["chat 1.3.0"])
back("the assistant does not check in", w, "Chat did not start again with the new version.", ["setup 1.3.0", "chat 1.3.0", "setup 1.2.0", "chat 1.2.0"])
w = world(stale=["chat 1.3.0"])
back("the old assistant checks in", w, "Chat did not start again with the new version.", ["setup 1.3.0", "chat 1.3.0", "setup 1.2.0", "chat 1.2.0"])
w = world(early=["setup 1.3.0"], silent=["chat 1.3.0"])
back("a check-in from before the restart does not count", w, "Chat did not start again with the new version.", ["setup 1.3.0", "chat 1.3.0", "setup 1.2.0", "chat 1.2.0"])
w = world(noboard=["setup 1.3.0"])
back("the board does not answer with the new version", w, "The board did not answer with the new version.", ["setup 1.3.0", "chat 1.3.0", "setup 1.2.0", "chat 1.2.0"])
w = world(hang=["setup 1.3.0"])
back("a step takes too long", w, "Updating the board: It took too long and was stopped.", ["setup 1.3.0", "setup 1.2.0", "chat 1.2.0"])
w = world(detached=True, fail=["setup 1.3.0"])
back("detached and failing", w, "Updating the board:", ["setup 1.3.0", "setup 1.2.0", "chat 1.2.0"])
w = world(where="server", fail=["server 1.3.0"])
back("own server, the update fails", w, "Updating the board:", ["ssh -o", "server 1.3.0", "server 1.2.0", "chat 1.2.0"])

for name, plan, where in (("the board", ["setup 1.3.0", "setup 1.2.0"], "cloudflare"), ("Chat", ["chat 1.3.0", "chat 1.2.0"], "cloudflare"), ("the server", ["server 1.3.0", "server 1.2.0"], "server")):
    w = world(where=where, fail=plan)
    install(w)
    s = last()
    typed = ["cd " + updates.folder(w.copy), f"git reset --keep {w.old[:12]}", *(["bin/server update"] if where == "server" else []), "python3 setup.py"]
    check(f"going back fails at {name}: stuck, with the lines to type, the old code and the old settings", bool(s.get("stuck")) and s.get("lines") == typed and head(w) == w.old and (CONF / "config.json").read_bytes() == w.conf and PLIST.exists() and not left(), (s, head(w), left()))
    check(f"going back fails at {name}: said once in Chat", said() == ["Version 1.3.0 did not work, and going back failed too. The Version page says what to type."], said())

w = world(fail=["setup 1.3.0"]); (HOME / "plan.json").write_text(json.dumps({"token": TOKEN, "fail": ["setup 1.3.0"]}))
install(w)
everything = json.dumps([board["puts"], board["said"]]) + "".join(outputs)
check("no key and no token in anything that was sent or printed", not any(x in everything for x in (VIEW, PUB, VAPID, TOKEN, str(HOME))) and "[hidden]" in everything, [x for x in (VIEW, PUB, VAPID, TOKEN, str(HOME)) if x in everything])
i = updates.Install(w.copy, "1.3.0", w.new["1.3.0"])
check("a long reason is cut, a key inside it first", len(i.clean("x" * 500)) == 200 and i.clean("a" * 190 + " " + PUB + " tail").count("made") == 0 and i.clean("open https://example.org/login/abc now") == "open https://example.org/login/[hidden] now")

# --- the number
readme = (HERE / "README.md").read_text()
check("the README keeps no version notes: those are in the tags", "What's new" not in readme and not re.search(r"^#+ \d+\.\d+\.\d+", readme, re.M))

web.shutdown()
shutil.rmtree(TOP, ignore_errors=True)
print("FAILED" if fails else "ALL PASS", fails)
sys.exit(bool(fails))
