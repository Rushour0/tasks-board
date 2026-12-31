"""The setup writes its rules into a pretend home folder, with and without the "save usage" part, and takes them out again.
Usage: python3 test/setup.py   (a few seconds; puts nothing online and leaves your own settings alone)"""
import json, os, pty, subprocess, sys, tempfile, threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

HERE = Path(__file__).resolve().parent.parent
fails = 0


class Board(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self): self.send_response(401); self.end_headers()


def check(name, ok, more=""):
    global fails
    fails += not ok
    print("ok  " if ok else "FAIL", name, "" if ok else more)


web = HTTPServer(("127.0.0.1", 0), Board)
threading.Thread(target=web.serve_forever, daemon=True).start()
home = Path(tempfile.mkdtemp()); (home / ".claude").mkdir(); (home / "bin").mkdir()
(home / "bin/claude").write_text("#!/bin/sh\n"); (home / "bin/claude").chmod(0o755)
rules, settings = home / ".claude/CLAUDE.md", home / ".claude/settings.json"
rules.write_text("# Mine\n"); settings.write_text('{"model": "haiku"}')
# A copy: the setup writes the keys next to itself, and a real board's keys must stay as they are.
copy = home / "board"; copy.mkdir()
for n in ("setup.py", "wrangler.jsonc"): (copy / n).write_text((HERE / n).read_text())
(copy / "server").mkdir()
(copy / "server/remote.py").write_text((HERE / "server/remote.py").read_text())
env = {k: v for k, v in os.environ.items() if k != "CLAUDE_CONFIG_DIR"} | {"HOME": str(home), "PATH": f"{home / 'bin'}:{os.environ['PATH']}"}


def setup(*more):
    r = subprocess.run([sys.executable, str(copy / "setup.py"), *more], env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=90)
    if r.returncode: print(r.stdout, r.stderr)
    return rules.read_text()


base = ("--owner", "Sam", "--chat", "no", "--no-deploy", f"http://127.0.0.1:{web.server_port}")
t = setup(*base)
check("without an answer it adds the board's rules only", "## Task board" in t and "Save usage" not in t and t.startswith("# Mine"))
t = setup(*base, "--save-usage", "yes")
check("yes adds the usage rules once, with the name filled in", t.count("### Save usage") == 1 and t.count("## Task board") == 1 and "when Sam says so" in t and "{" not in t)
check("they are inside the part the uninstall removes", t.index("tasks-board:start") < t.index("### Save usage") < t.index("tasks-board:end"))
check("the answer is kept for the next run", "### Save usage" in setup(*base))
check("no takes them out", "Save usage" not in setup(*base, "--save-usage", "no") and "Save usage" not in setup(*base))
check("your own model setting stays", json.loads(settings.read_text())["model"] == "haiku")
setup(*base, "--save-usage", "yes")
rules.write_text("# Mine\nI like bin/review.\n\n" + rules.read_text().split("# Mine\n", 1)[1].replace("Task board (every session)", "Task board (old words)")); t = setup(*base)
check("our block gets new words also when your own text names the board", "old words" not in t and t.count("## Task board") == 1 and t.startswith("# Mine\nI like bin/review.\n"), t[:300])
rules.write_text("# Mine\nI use bin/review.\n"); check("without a block, your own words about the board are enough", setup(*base) == "# Mine\nI use bin/review.\n")
rules.write_text("# Mine\n"); setup(*base)
check("the uninstall leaves only your own text", setup("--uninstall").strip() == "# Mine")


conf = home / ".config/review-board/config.json"
here = f"http://127.0.0.1:{web.server_port}"
quiet = ("--chat", "no", "--save-usage", "no")
saved = lambda: json.loads(conf.read_text())


def said(*more):
    r = subprocess.run([sys.executable, str(copy / "setup.py"), *more], env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=90)
    return r.returncode, r.stdout + r.stderr


def on_a_terminal(*more):
    """Presses Enter at the question about where to run."""
    pid, fd = pty.fork()
    if not pid: os.execvpe(sys.executable, [sys.executable, str(copy / "setup.py"), *more], env)
    out, pressed = b"", False
    while True:
        try: data = os.read(fd, 4096)
        except OSError: break
        if not data: break
        out += data
        if not pressed and b"1 or 2 [1]:" in out: pressed = True; os.write(fd, b"\n")
    os.waitpid(pid, 0)
    return out.decode().replace("\r\n", "\n")


conf.unlink()
shown = on_a_terminal("--owner", "Sam", "--timezone", "UTC", "--domain", "", *quiet, "--no-deploy", here)
question = "Where should it run?\n  1. Cloudflare   free, nothing to look after\n  2. Your own server   a small Linux machine you can reach with ssh\n  1 or 2 [1]:"
check("the question is asked once, in these words", shown.count(question) == 1 and shown.count("Where should it run?") == 1, shown[:600])
check("Enter means Cloudflare", saved()["where"] == "cloudflare" and saved()["look"] == 15)
conf.write_text(json.dumps({"owner": "Sam", "url": here, "worker": "tasks-sam", "timezone": "UTC"}))
shown = on_a_terminal("--owner", "Sam", "--timezone", "UTC", *quiet, "--no-deploy", here)
check("a setup from before the question is not asked", "Where should it run?" not in shown and saved()["where"] == "cloudflare", shown[:600])

# A pretend ssh that only writes down what it was asked to run.
calls = home / "ssh.log"
(home / "bin/ssh").write_text(f'#!/bin/sh\nfor last; do :; done\necho "$last" >> {calls}\n'); (home / "bin/ssh").chmod(0o755)
conf.unlink()
code, out = said("--owner", "Sam", "--where", "server", *quiet, "--no-deploy", here)
check("a server with no ssh host: it says it makes none and where to read", code and "does not create a server" in out and '"Your own server"' in out, out)
code, out = said("--owner", "Sam", "--where", "server", "--ssh", "sam@example.com", "--ssh-key", str(home / "a-key"), *quiet, "--no-deploy", here)
c = saved()
check("--where server writes its settings", (c["where"], c["ssh"], c["address"], c["look"], c["ssh_key"].endswith("a-key")) == ("server", "sam@example.com", "tailscale", 4, True), c)
keys = [(conf.parent / n).read_text().strip() for n in ("view.key", "publish.key")] + [json.loads((conf.parent / "vapid.json").read_text())["d"]]
check("no key is printed or given to ssh", not any(k in out + calls.read_text() for k in keys), out)
code, out = said("--uninstall")
check("the uninstall says how to remove it from the server", "ssh -t" in out and "uninstall.sh" in out and "sam@example.com" in out, out)


class Stand(BaseHTTPRequestHandler):
    """A board that only knows how to be moved."""
    def log_message(self, *a): pass

    def answer(self, out, code=200):
        body = json.dumps(out).encode()
        self.send_response(code); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)

    def info(self):
        t = self.server.tables
        return {"items": len(t.get("items", [])), "messages": len(t.get("messages", [])), "files": len(t.get("files", [])), "bytes": 0}

    def do_GET(self):
        u = urlparse(self.path)
        if u.path == "/": return self.answer({}, 401)
        if self.server.trouble.get("out"): return self.answer({"error": "A daily Cloudflare limit is used up."}, self.server.trouble["out"])
        if u.path == "/move/info": return self.answer(self.info())
        q = parse_qs(u.query, keep_blank_values=True)
        rows = self.server.tables.get(q["table"][0], [])
        n = int(q["after"][0] or 0)  # one row at a time, to make the copy follow "next"
        self.answer({"rows": rows[n:n + 1], "next": n + 1 if n + 1 < len(rows) else None})

    def do_POST(self):
        x = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if "tasks-board-setup" not in self.headers["User-Agent"]: return self.answer({}, 403)
        if self.path == "/move/start":
            if x["wipe"]: self.server.tables.clear()
            elif self.info()["items"]: return self.answer(self.info(), 409)
        if self.path == "/move/in":
            if self.server.trouble.get("in"): return self.answer({}, self.server.trouble.pop("in"))
            self.server.tables.setdefault(x["table"], []).extend(x["rows"])
        self.answer({"ok": True})


def stand(tables):
    s = HTTPServer(("127.0.0.1", 0), Stand); s.tables, s.trouble = tables, {}
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s, f"http://127.0.0.1:{s.server_port}"


names = "items files parts messages spoken sent quotes seen machines reminded uploads attached subs pushlog".split()
full = {t: [{"row": f"{t}-1"}, {"row": f"{t}-2"}] for t in names}
(old, old_url), (new, new_url) = stand(json.loads(json.dumps(full))), stand({})
start = {"owner": "Sam", "url": old_url, "worker": "tasks-sam", "timezone": "UTC", "where": "cloudflare", "look": 15}
conf.write_text(json.dumps(start))
move = ("--where", "server", "--ssh", "sam@example.com", *quiet, "--no-deploy", new_url)

new.trouble["in"] = 400
code, out = said(*move)
check("a move that fails leaves the laptop on the old board", code and "was not moved" in out and saved() == start, out)
new.tables.clear(); old.trouble["out"] = 503
code, out = said(*move)
check("an old board over its daily limit is said plainly", code and "daily Cloudflare limit is used up" in out and saved() == start, out)
old.trouble.clear(); new.tables["items"] = [{"row": "mine"}]
code, out = said(*move)
check("a new board with tasks needs --replace", code and "1 tasks" in out and "--replace" in out and new.tables == {"items": [{"row": "mine"}]} and saved() == start, out)
new.trouble["in"] = 502  # once: it is tried again
code, out = said(*move, "--replace")
check("a move copies every table", code == 0 and new.tables == full, out)
check("and then points the laptop at the new board, looking more often", (saved()["url"], saved()["where"], saved()["look"]) == (new_url, "server", 4), saved())
check("it prints how to tell and how to delete the old board", "--var" in out and f"MOVED_TO:{new_url}" in out and "wrangler delete" in out, out)

calls.write_text(""); old.tables.clear()
conf.write_text(json.dumps({**saved(), "look": 9}))
code, out = said("--where", "cloudflare", *quiet, "--no-deploy", old_url)
check("moving back copies everything and tells the server", code == 0 and old.tables == full and f"board.py moved {old_url}" in calls.read_text(), out + calls.read_text())
check("a look the person chose is kept", saved()["look"] == 9 and saved()["where"] == "cloudflare", saved())
sys.exit(bool(fails))
