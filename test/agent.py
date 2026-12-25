"""The Chat assistant stays in touch: during a long silent turn, and through a run of dropped connections.
Usage: python3 test/agent.py   (about 40 seconds; starts its own pretend board and pretend Claude)"""
import json, os, socket, struct, subprocess, sys, tempfile, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
seen, replies, drops, opened, fails = [], [], [0], [0], 0


class Board(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def setup(self):
        opened[0] += 1
        super().setup()
    def log_message(self, *a): pass
    def answer(self, d):
        b = json.dumps(d).encode()
        self.send_response(200); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def dropped(self):
        if drops[0] <= 0: return False
        drops[0] -= 1
        self.connection.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))  # a reset, as on a bad route
        self.connection.close(); self.close_connection = True
        return True
    def do_GET(self):
        if self.dropped(): return
        seen.append((time.time(), "poll"))
        self.answer([{"id": 1, "text": "hi", "about": None}] if ask[0] and self.path.endswith("after=0") else [])
    def do_POST(self):
        d = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.dropped(): return
        seen.append((time.time(), d.get("busy") or "reply"))
        if self.path == "/api/messages": replies.append(d["text"])
        self.answer({"ok": True})


def check(name, ok, more=""):
    global fails
    fails += not ok
    print("ok  " if ok else "FAIL", name, more)


def gap(a, b):
    t = [a] + [x for x, _ in seen if a <= x <= b] + [b]
    return max(y - x for x, y in zip(t, t[1:]))


ask = [False]
home = Path(tempfile.mkdtemp())
conf = home / ".config/review-board"; conf.mkdir(parents=True); (conf / "publish.key").write_text("k")
claude = home / "claude"
claude.write_text(f"""#!{sys.executable}
import json, sys, time
sys.stdin.read()
print(json.dumps({{"type": "assistant", "session_id": "s", "message": {{"content": [{{"type": "tool_use", "input": {{"description": "One long command"}}}}]}}}}), flush=True)
time.sleep(12)
print(json.dumps({{"type": "result", "result": "Done", "session_id": "s"}}), flush=True)
"""); claude.chmod(0o755)
web = ThreadingHTTPServer(("127.0.0.1", 0), Board); web.daemon_threads = True
threading.Thread(target=web.serve_forever, daemon=True).start()
env = {**os.environ, "HOME": str(home), "REVIEW_BOARD_URL": f"http://127.0.0.1:{web.server_port}", "AGENT_CLAUDE": str(claude), "AGENT_EVERY": "1", "AGENT_BEAT": "3"}
src = (HERE / "agent/agent.py").read_text()
check("real gaps are far under the page's 90 seconds", '"AGENT_BEAT", 20), 15, 12' in src.replace(")), 15", "), 15") and "90_000" in (HERE / "src/index.js").read_text())
p = subprocess.Popen([sys.executable, str(HERE / "agent/agent.py")], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
try:
    time.sleep(5)
    check("one connection serves many polls", len(seen) >= 4 and opened[0] == 1, f"({len(seen)} polls, {opened[0]} connection)")
    ask[0], start = True, time.time()
    while not replies and time.time() - start < 25: time.sleep(.2)
    end = time.time()
    check("a long silent turn keeps in touch", replies == ["Done"] and end - start > 11 and gap(start, end) < 4.5, f"(longest gap {gap(start, end):.1f} s of {end - start:.0f})")
    check("the page sees what it is doing", any(w == "One long command" for _, w in seen))
    check("nothing arrives after the reply but polls", all(w == "poll" for t, w in seen if t > next(t for t, w in seen if w == "reply")))
    drops[0], start = 7, time.time()
    while drops[0] and time.time() - start < 40: time.sleep(.2)
    time.sleep(8)
    check("it comes back after a run of dropped connections", seen[-1][0] > time.time() - 2 and p.poll() is None, f"(longest gap {gap(start, time.time()):.1f} s)")
finally:
    p.terminate()
print(p.communicate()[0])
print("FAILED" if fails else "ALL PASS", fails)
sys.exit(bool(fails))
