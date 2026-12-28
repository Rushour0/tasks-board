"""The setup writes its rules into a pretend home folder, with and without the "save usage" part, and takes them out again.
Usage: python3 test/setup.py   (a few seconds; puts nothing online and leaves your own settings alone)"""
import json, os, subprocess, sys, tempfile, threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
fails = 0


class Board(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self): self.send_response(401); self.end_headers()


def check(name, ok, more=""):
    global fails
    fails += not ok
    print("ok  " if ok else "FAIL", name, more)


web = HTTPServer(("127.0.0.1", 0), Board)
threading.Thread(target=web.serve_forever, daemon=True).start()
home = Path(tempfile.mkdtemp()); (home / ".claude").mkdir(); (home / "bin").mkdir()
(home / "bin/claude").write_text("#!/bin/sh\n"); (home / "bin/claude").chmod(0o755)
rules, settings = home / ".claude/CLAUDE.md", home / ".claude/settings.json"
rules.write_text("# Mine\n"); settings.write_text('{"model": "haiku"}')
# A copy: the setup writes the keys next to itself, and a real board's keys must stay as they are.
copy = home / "board"; copy.mkdir()
for n in ("setup.py", "wrangler.jsonc"): (copy / n).write_text((HERE / n).read_text())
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
check("the uninstall leaves only your own text", setup("--uninstall").strip() == "# Mine")
sys.exit(bool(fails))
