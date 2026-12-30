"""A question sent again after a lost connection must not wipe the answer that came in between. Needs a local board.
Usage: BASE=http://localhost:8799 python3 test/repeat.py"""
import hashlib, hmac, http.server, json, os, subprocess, tempfile, threading, urllib.error, urllib.parse, urllib.request
from pathlib import Path

BASE, CONF = os.environ.get("BASE", "http://localhost:8799"), Path.home() / ".config/review-board"
PUB = (CONF / "publish.key").read_text().strip()
COOKIE = hmac.new((CONF / "view.key").read_text().strip().encode(), b"tasks-board-session-v1", hashlib.sha256).hexdigest()
CLI, ID = str(Path(__file__).resolve().parent.parent / "bin/review"), "repeat-check"
fails, puts = 0, []


def check(name, ok, more=""):
    global fails
    fails += not ok
    print("ok  " if ok else "FAIL", name, "" if ok else more)


def send(method, path, body=None, **h):
    r = urllib.request.Request(BASE + path, method=method, data=body, headers={"authorization": "Bearer " + PUB, **h})
    return urllib.request.urlopen(r, timeout=20).read()


item = lambda: json.loads(send("GET", f"/api/items/{ID}"))


def answer():
    try:
        send("POST", f"/t/{ID}/answer", urllib.parse.urlencode({"version": item()["version"], "choice": "0", "note": "go"}).encode(), cookie="board=" + COOKIE, origin=BASE)
    except urllib.error.HTTPError as e:  # the page after the redirect is not signed in; the answer is saved
        if e.code != 401: raise


class Bad(http.server.BaseHTTPRequestHandler):
    """Passes a PUT on. The first time the person answers at once, and the reply never reaches the session."""
    def do_PUT(self):
        body = self.rfile.read(int(self.headers["content-length"]))
        puts.append(json.loads(body))
        out = send("PUT", self.path, body)
        if len(puts) == 1:
            answer()
            return self.connection.close()
        self.send_response(200); self.end_headers(); self.wfile.write(out)
    def log_message(self, *a): pass


bad = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Bad)
threading.Thread(target=bad.serve_forever, daemon=True).start()
research = Path(tempfile.mkdtemp()) / "r.md"
research.write_text("Evidence line. " * 30)


def ask(url):
    return subprocess.run([CLI, "ask", ID, "--small", "--title", "Keep the colour?", "--summary", "S", "--project", "Board test", "--option", "Yes", "--option", "No", "--pick", "1", "--why", "W",
        "--research-file", str(research)], capture_output=True, text=True, env={**os.environ, "REVIEW_BOARD_URL": url, "REVIEW_SILENT": "1"})


try:
    r = ask(f"http://127.0.0.1:{bad.server_port}")
    check("the session sent it twice and thinks all is well", len(puts) == 2 and r.returncode == 0, (len(puts), r.stderr))
    page = urllib.request.urlopen(urllib.request.Request(f"{BASE}/t/{ID}", headers={"cookie": "board=" + COOKIE}), timeout=20).read().decode()
    check("the answer is still there", "You said" in page and item()["history"] == [], item())
    r = ask(BASE)
    check("asking again on purpose still asks again", r.returncode == 0 and item()["state"] == "review" and [a["choice"] for a in item()["history"]] == ["Yes"], item())
finally:
    send("DELETE", f"/api/items/{ID}")
print("FAILED" if fails else "ALL PASS", fails)
raise SystemExit(bool(fails))
