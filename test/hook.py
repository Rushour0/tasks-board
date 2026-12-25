"""The Stop hook: what it sends back and what it lets through. Usage: python3 test/hook.py [path of the hook to test]"""
import json, os, subprocess, sys, tempfile, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HOOK = sys.argv[1] if len(sys.argv) > 1 else str(Path(__file__).resolve().parent.parent / "hooks/review-link.py")
STATE, said, fails = {"open-one": "review", "closed-one": "building"}, [], 0


class Board(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def reply(self, code, d):
        self.send_response(code); self.end_headers(); self.wfile.write(json.dumps(d).encode())
    def do_GET(self):
        s = STATE.get(self.path.rsplit("/", 1)[-1])
        self.reply(200 if s else 404, {"state": s})
    def do_POST(self):
        said.append(json.loads(self.rfile.read(int(self.headers["Content-Length"])))["text"]); self.reply(200, {"ok": True})


web = ThreadingHTTPServer(("127.0.0.1", 0), Board); threading.Thread(target=web.serve_forever, daemon=True).start()
URL = f"http://127.0.0.1:{web.server_port}"
home = Path(tempfile.mkdtemp()); conf = home / ".config/review-board"; conf.mkdir(parents=True)
(conf / "publish.key").write_text("k")
setup = lambda url: (conf / "config.json").write_text(json.dumps({"owner": "Robin", "url": url}))
setup(URL)
turn = lambda *commands: "\n".join(json.dumps(x) for x in [
    {"type": "assistant", "message": {"content": [{"type": "tool_use", "input": {"command": "bin/review say 'from the turn before'"}}]}},
    {"type": "user", "message": {"content": "do it"}},
    *({"type": "assistant", "message": {"content": [{"type": "tool_use", "input": {"command": c}}]}} for c in commands),
    {"type": "user", "message": {"content": [{"type": "tool_result", "content": "ok"}]}}])


def stop(msg, again=False, commands=(), entry="cli", cwd="/x"):
    t = home / "t.jsonl"; t.write_text(turn(*commands))
    r = subprocess.run([sys.executable, HOOK], input=json.dumps({"cwd": cwd, "last_assistant_message": msg, "stop_hook_active": again, "transcript_path": str(t)}),
                       capture_output=True, text=True, env={**os.environ, "HOME": str(home), "CLAUDE_CODE_ENTRYPOINT": entry, "REVIEW_BOARD_URL": ""})
    if r.stderr: print("     ", r.stderr.strip()[-300:])
    return json.loads(r.stdout)["reason"] if r.stdout else ""


def check(name, ok):
    global fails
    fails += not ok
    print("ok  " if ok else "FAIL", name)


for m in ("Migration 12 runs on the demo only after your yes in chat.", "You've answered both, and each still needs your typed yes here:", 'Type "yes both" in this session and I\'ll do both.',
          "Your yes has to be typed in this session itself.", "Should I push the branch?", "The build is done. Still waiting on Robin.", "It needs your yes.", "Which one do you want?"):
    check(f"sent back: {m}", "no link" in stop(m))
for m in ("All done, 40 tests pass.", "Nothing needs you now.", "Nothing here is waiting on you today.", 'A line says "2 more need you", with a Show button.', "When tasks elsewhere need you, a line says so.",
          "It is not live yet.", "The fix goes out after the review.", "I found two bugs that are live on the demo.", "```\nShould I run it?\n```\nThat is the prompt text.", "| Waiting on you | 3 |\n\nThat is the count."):
    check(f"let through: {m[:60]!r}", not stop(m))
check("a link to an open question is enough", not stop(f"Should I push it? {URL}/t/open-one"))
check("a link to a closed item is not", "closed-one (building)" in stop(f"Should I push it? {URL}/t/closed-one"))
check("a link to a missing item is not", "gone (missing)" in stop(f"It needs your yes: {URL}/t/gone"))
check("one open link among several is enough", not stop(f"It needs your yes. {URL}/t/closed-one {URL}/t/open-one"))
check("a second pass gets through", not stop("Should I push the branch?", again=True))
check("and the question lands in Chat", len(said) == 1 and "Should I push the branch?" in said[0])
stop("Should I push the branch?", again=True)
check("only once", len(said) == 1)
new = "The search page is live on the demo (abc1234)."
check("release news must reach the board", "review say" in stop(new))
check("told in this turn is enough", not stop(new, commands=["~/bin/review say 'Search is live'"]))
check("closing its item is enough", not stop(new, commands=["~/bin/review task x --title T --state done"]))
check("news is asked for once per stop", not stop(new, again=True))
(conf / "said.jsonl").write_text(json.dumps({"at": time.time(), "text": "Search page is live, see it at abc1234"}) + "\n")
check("news another session already told is let through", not stop(new))
check("scripted runs are left alone", not stop("Should I?", entry="sdk-cli"))
setup("http://127.0.0.1:9")
check("a board that is down lets a linked message through", not stop("Should I push it? http://127.0.0.1:9/t/any"))
print("FAILED" if fails else "ALL PASS", fails)
sys.exit(bool(fails))
