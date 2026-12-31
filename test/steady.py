"""The assistant starts for a message and leaves after its reply. The board shows it as one steady row all the same. Needs an empty local board.
Usage: BASE=http://localhost:8799 python3 test/steady.py"""
import hashlib, hmac, json, os, re, subprocess, time, urllib.request
from pathlib import Path

BASE, CONF, ROOT = os.environ.get("BASE", "http://localhost:8799"), Path.home() / ".config/review-board", Path(__file__).resolve().parent.parent
PUB = (CONF / "publish.key").read_text().strip()
COOKIE = hmac.new((CONF / "view.key").read_text().strip().encode(), b"tasks-board-session-v1", hashlib.sha256).hexdigest()
fails, now = 0, int(time.time() * 1000)


def check(name, ok, more=""):
    global fails
    fails += not ok
    print("ok  " if ok else "FAIL", name, "" if ok else str(more)[:600])


# A new board asks what you are working on first. This test is about a board in use, so that page is skipped.
urllib.request.urlopen(urllib.request.Request(BASE + "/start", b"do=skip", {"cookie": "board=" + COOKIE, "origin": BASE}), timeout=20)


def send(path, d=None, method="POST"):
    r = urllib.request.Request(BASE + "/api/" + path, method=method, data=d and json.dumps(d).encode(), headers={"authorization": "Bearer " + PUB})
    return urllib.request.urlopen(r, timeout=20).read()


page = lambda path: urllib.request.urlopen(urllib.request.Request(BASE + path, headers={"cookie": "board=" + COOKIE}), timeout=20).read().decode()
session = lambda name, busy=True: {"name": name, "project": "p", "busy": busy, "started": now - 60_000, "chat": "session_01A", "ours": True}
def report(sessions, ended=()): send("sessions", {"machine": {"id": "testmachine1", "name": "Laptop"}, "sessions": sessions, "ended": [{"name": n, "started": now - 90_000, "ended": now - 5_000} for n in ended]})
def fold(): p = page("/all"); return p[p.index('class="machines"'):]
row = lambda: re.search(r"<strong>Tasks chat</strong><span>([^<]*)</span>", fold())


try:
    report([session("Garden helper"), session("Tasks chat")])
    check("while it runs: one row, one place in the count", fold().count("Tasks chat") == 1 and "2 open" in fold(), fold())
    check("it is not counted as a session at work", "1 session working" in page("/"))
    before = row()[1]
    report([session("Garden helper")], ended=["Tasks chat", "Old one"])
    check("after its reply nothing changed", row() and row()[1] == before == "Ready" and "2 open" in fold(), fold())
    check("no mark says it started or ended, and others still get theirs", "Tasks chat" not in page("/marks") and "Old one" in page("/marks"), page("/marks"))
    home = page("/")
    check("home: only the steady row", home.count("Tasks chat</strong>") == 1 and home.count("Tasks chat") == 1, home.count("Tasks chat"))
    send("agent", {"busy": "Reading files", "machine": "testmachine1"})
    check("with a message to answer it says so", row()[1] == "Answering", row())
    send("messages", {"text": "Done.", "upto": 1})
    check("and is ready again after the reply", row()[1] == "Ready", row())
    code = "import {steady, homePage, allPage} from './src/pages.js'; const m=[steady({name:'Laptop',seen:Date.now()-72e5,online:false,sessions:[{name:'Tasks chat',busy:true,started:1}],ended:[]}, true)]; console.log(allPage([],'x','',m)+homePage([],{vapid:'x',machines:m}))"
    off = subprocess.run(["node", "--input-type=module", "-e", code], capture_output=True, text=True, cwd=ROOT)
    check("with the laptop off it says that, on both pages", off.stdout.count("Tasks chat</strong><span>Laptop offline") == 1 and '<span class="one">Laptop offline' in off.stdout and "Closed" not in off.stdout and "0 open" in off.stdout, off.stderr or off.stdout[-900:])
finally:
    report([])
print("FAILED" if fails else "ALL PASS", fails)
raise SystemExit(bool(fails))
