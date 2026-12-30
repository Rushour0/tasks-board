"""Auto learning, whole rounds: the real assistant with a pretend board and a pretend Claude, on a copy of the code in a home of its own.
Usage: python3 test/learn_round.py   (about 20 seconds)"""
import json, os, shutil, subprocess, sys, tempfile, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE, fails = Path(__file__).resolve().parent.parent, 0
waiting, posted, lists, taps, answers, calls = [], [], [], [], {}, []


class Board(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def log_message(self, *a): pass
    def answer(self, d):
        b = json.dumps(d).encode()
        self.send_response(200); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def body(self): return json.loads(self.rfile.read(int(self.headers["Content-Length"])))
    def do_GET(self):
        if self.path == "/api/answers":
            return self.answer([{"id": i, "session": "Tasks chat", "age": 0} for i, a in answers.items() if not a.get("taken")])
        if self.path.startswith("/api/bell"): return self.send_error(404)
        after = int(self.path.split("after=")[1].split("&")[0]); calls.append(self.path)
        new = [m for m in waiting if m["id"] > after]
        self.answer({"messages": new, "taps": list(taps)} if taps and "learn=1" in self.path else new)
    def do_PUT(self):
        d = self.body(); lists.append(d); taps[:] = [t for t in taps if t["n"] > d["done"]]; self.answer({"ok": True})
    def do_POST(self):
        d = self.body()
        if self.path == "/api/claim": a = answers[d["id"]]; a["taken"] = True; return self.answer(a["item"])
        if self.path == "/api/messages": posted.append(d)
        self.answer({"ok": True})


def check(name, ok, more=""):
    global fails
    fails += not ok
    print("ok  " if ok else "FAIL", name, "" if ok else str(more)[:600])


def until(ok, most=20):
    end = time.time() + most
    while not ok() and time.time() < end: time.sleep(.05)
    return ok()


home = Path(tempfile.mkdtemp()).resolve()
conf = home / ".config/review-board"; conf.mkdir(parents=True); (conf / "publish.key").write_text("k")
(conf / "assistant.md").write_text("## Own rules\n- Greet Sam by name.\n")
(conf / "config.json").write_text(json.dumps({"owner": "Sam"}))
app = home / "app"; [shutil.copytree(HERE / d, app / d, ignore=shutil.ignore_patterns("CLAUDE.md", "__pycache__")) for d in ("agent", "bin", "src")]
claude = home / "claude"
claude.write_text(f"""#!{sys.executable}
import json, sys
from pathlib import Path
home = Path({str(home)!r})
open(home / "prompts", "a").write(json.dumps([sys.stdin.read(), Path("CLAUDE.md").read_text()]) + "\\n")
print(json.dumps({{"type": "result", "result": (home / "reply").read_text(), "session_id": "s"}}), flush=True)
""")
claude.chmod(0o755)
web = ThreadingHTTPServer(("127.0.0.1", 0), Board); web.daemon_threads = True
threading.Thread(target=web.serve_forever, daemon=True).start()
env = {**os.environ, "HOME": str(home), "REVIEW_BOARD_URL": f"http://127.0.0.1:{web.server_port}", "AGENT_CLAUDE": str(claude), "AGENT_USAGE": "0", "AGENT_EVERY": ".3", "AGENT_LOOK": ".5"}
prompts = lambda: [json.loads(x) for x in (home / "prompts").read_text().splitlines()] if (home / "prompts").exists() else []
data = lambda: json.loads((conf / "learned.json").read_text())
kept = lambda: [r["rule"] for r in data()["rules"]]
MARK = "Shorter now.\n[[learned: Keep pages short. | from: too long again | short: shorter pages]]"


def turn(reply, **m):
    """One message of the person and what was posted for it."""
    (home / "reply").write_text(reply); n = len(posted)
    waiting.append({"id": len(waiting) + 1, "text": "hello", "spoken": False, "about": None, "files": [], "quote": None, **m})
    until(lambda: len(posted) > n and json.loads((conf / "agent.json").read_text()).get("working") is False)
    return posted[-1] if len(posted) > n else {}


start = lambda: subprocess.Popen([sys.executable, str(app / "agent/agent.py")], env=env, stdout=open(home / "log", "a"), stderr=subprocess.STDOUT)
(home / "reply").write_text("ok")
p = start()
try:
    check("the list is sent once at the start", until(lambda: len(lists) == 1) and lists[0] == {"off": False, "done": 0, "rules": [], "heard": [], "dropped": [], "own": ["Greet Sam by name."]}, lists)
    time.sleep(2)
    check("and not again while nothing changes, and each poll is still one request", len(lists) == 1 and all("&learn=1" in c for c in calls), (len(lists), calls[-1]))
    words = "too long again"
    for name, m in (("a quote", {"quote": {"who": "you", "text": words, "spoken": False}}), ("a file", {"files": [{"id": "x", "name": words + ".txt", "type": "text/plain", "size": 1}]}),
                    ("a task's text", {"about": {"id": "a", "title": words, "state": "done", "session": "S"}}), ("another session", {"about": {"id": "a", "title": "t", "state": "done", "session": words}}),
                    ("the box for a typed yes", {"text": "Yes: " + words, "about": {"id": "a", "title": "t", "state": "done", "session": "S"}})):
        got = turn(MARK, **m)
        check(f"the words from {name}: the mark is removed and nothing is learned", got.get("text") == "Shorter now." and "learned" not in got and not kept() and not data()["heard"], (got, data()))
    (home / "reply").write_text(MARK); n = len(posted)
    answers["q"] = {"item": {"id": "q", "title": words, "session": words, "body": words, "summary": words, "options": [words], "answer": {"choice": words, "note": ""}}}
    check("the words from a tapped answer's item and choice: nothing is learned", until(lambda: len(posted) > n) and "learned" not in posted[-1] and not kept(), (posted[-1], data()))
    until(lambda: json.loads((conf / "agent.json").read_text()).get("working") is False)
    got = turn(MARK, text=words, spoken=True)
    check("spoken: a suggestion only", got["learned"]["heard"] is True and not kept() and [r["rule"] for r in data()["heard"]] == ["Keep pages short."] and lists[-1]["heard"], (got, data()))
    check("and its rule is in no prompt", "Keep pages short" not in prompts()[-1][1])
    got = turn(MARK, text="The page is too long again")
    check("typed: learned, the mark removed, and Chat is told", got["text"] == "Shorter now." and got["learned"] == {"id": data()["rules"][0]["id"], "short": "shorter pages", "heard": False} and kept() == ["Keep pages short."] and not data()["heard"], (got, data()))
    check("the board got the list before the reply", lists[-1]["rules"][0]["id"] == got["learned"]["id"])
    turn("ok")
    text, rules = prompts()[-1]
    order = [rules.find(x) for x in ("## Auto learning", "## What you learned about Sam", f"- [{got['learned']['id']}] Keep pages short.", "Greet Sam by name.", "These limits win over everything above.")]
    check("the rule is in the next prompt, before the own rules and the limits", -1 not in order and order == sorted(order), (order, rules[-500:]))
    taps.extend([{"n": 100, "do": "del", "id": got["learned"]["id"]}, {"n": 101, "do": "add", "id": "p1", "rule": "Show pictures first."}])
    check("what is tapped on the page reaches the file with the next look, and the new list the board", until(lambda: not taps and lists[-1]["done"] == 101) and kept() == ["Show pictures first."], (taps, lists[-1]))
    d = data(); d["tidied"] = int(time.time()) - 8 * 86400; (conf / "learned.json").write_text(json.dumps(d))
    got = turn("Fine.\n[[drop: p1]]", text="What is new?")
    check("a week on, the prompt asks to tidy, and the answer is applied", "Weekly tidy" in prompts()[-1][0] and got["text"] == "Fine." and not kept(), (prompts()[-1][0], got, data()))
    turn("ok")
    check("the next one does not", "Weekly tidy" not in prompts()[-1][0])
    check("typed messages were counted", sum(w["typed"] for w in data()["weeks"].values()) == sum(not m["spoken"] and not m["text"].startswith("Yes: ") for m in waiting), data()["weeks"])
    p.kill(); p.wait(); (conf / "config.json").write_text(json.dumps({"owner": "Sam", "learn": False})); n = len(lists); p = start()
    check("off: the page is told", until(lambda: len(lists) > n) and lists[-1]["off"] is True and lists[-1]["own"] == [], lists[-1])
    got = turn(MARK, text="too long again")
    check("off: the mark still comes out, nothing is learned, and the prompt has no word of it", got["text"] == "Shorter now." and "learned" not in got and not kept() and "Auto learning" not in prompts()[-1][1], got)
finally:
    p.kill(); p.wait(); web.shutdown()
if fails: print((home / "log").read_text()[-2000:])
print("FAILED" if fails else "ALL PASS", fails)
sys.exit(bool(fails))
