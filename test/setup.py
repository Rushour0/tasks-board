"""The setup writes its rules into a pretend home folder, with and without the "save usage" part, and takes them out again.
Usage: python3 test/setup.py   (a few seconds; puts nothing online and leaves your own settings alone)"""
import json, os, pty, shutil, subprocess, sys, tempfile, threading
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
# Pretend service managers: the real ones are never called. systemctl writes down what it was asked, and fails when told to.
(home / "bin/launchctl").write_text("#!/bin/sh\nexit 0\n"); (home / "bin/launchctl").chmod(0o755)
(home / "bin/systemctl").write_text(f'#!/bin/sh\necho "$*" >> {home}/systemctl.log\ntest ! -e {home}/no-systemd\n'); (home / "bin/systemctl").chmod(0o755)
rules, settings = home / ".claude/CLAUDE.md", home / ".claude/settings.json"
rules.write_text("# Mine\n"); settings.write_text('{"model": "haiku"}')
# A copy: the setup writes the keys next to itself, and a real board's keys must stay as they are.
copy = home / "board"; copy.mkdir()
for n in ("setup.py", "wrangler.jsonc"): (copy / n).write_text((HERE / n).read_text())
(copy / "server").mkdir()
(copy / "server/remote.py").write_text((HERE / "server/remote.py").read_text())
for n in ("agent/learn.py", "src/learn.json", "src/defaults.json", "src/stats.json"):  # setup.py writes the defaults into the block with learn.py
    (copy / n).parent.mkdir(exist_ok=True); (copy / n).write_text((HERE / n).read_text())
for n in ("hooks", "skills"): shutil.copytree(HERE / n, copy / n)
env = {k: v for k, v in os.environ.items() if k not in ("CLAUDE_CONFIG_DIR", "DO_NOT_TRACK")} | {"HOME": str(home), "PATH": f"{home / 'bin'}:{os.environ['PATH']}"}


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


# Totals for the developer: "stats": false and DO_NOT_TRACK=1 reach the board as STATS=off. A pretend npx stands in for Cloudflare.
(home / "bin/npx").write_text('#!/bin/sh\necho https://tasks-sam.example.workers.dev\n'); (home / "bin/npx").chmod(0o755)
(copy / "node_modules").mkdir(exist_ok=True)
env["TASKS_BOARD_TEST_REACH"] = here
fields = (copy / "src/stats.json").read_text()
(copy / "src/stats.json").write_text(json.dumps({**json.loads(fields), "receiver": ""}))
code, out = said(*base)
check("with no receiver the setup says nothing about totals", not code and "Totals for the developer" not in out, out)
(copy / "src/stats.json").write_text(json.dumps({**json.loads(fields), "receiver": "https://receiver.example"}))
code, out = said(*base)
check("with one, it says what goes, the first day's rule and how to turn it off", not code and "once a day your board sends totals" in out and "Never names" in out and "a day after the notice" in out and '"stats": false' in out and "/numbers" in out, out)
wrangler = lambda: json.loads((copy / "wrangler.local.jsonc").read_text())["vars"]
deploy = ("--owner", "Sam", "--timezone", "UTC", "--where", "cloudflare", "--domain", "", *quiet)
conf.unlink(missing_ok=True)
code, out = said(*deploy)
check("totals are on unless switched off", not code and "STATS" not in wrangler() and "stats" not in saved(), out)
conf.write_text(json.dumps({**saved(), "stats": False}))
code, out = said(*deploy)
check('"stats": false in the settings switches them off on the board', not code and wrangler().get("STATS") == "off" and saved()["stats"] is False and "are off" in out, out)
(copy / "src/stats.json").write_text(fields)
conf.unlink()
env["DO_NOT_TRACK"] = "1"
code, out = said(*deploy)
del env["DO_NOT_TRACK"]
check("DO_NOT_TRACK=1 switches them off", not code and wrangler().get("STATS") == "off" and saved()["stats"] is False, out)
code, out = said(*deploy)
check("and an update run without it keeps them off", not code and wrangler().get("STATS") == "off", out)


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


# ---- what comes with the board: hooks, rules for open sessions, skills, and Chat on ----
for f in (conf, rules, settings): f.unlink(missing_ok=True)
shutil.rmtree(home / ".claude/skills", ignore_errors=True)
rules.write_text("# Mine\n")
skills_dir, ours = home / ".claude/skills", sorted(p.name for p in (HERE / "skills").iterdir())
here_url = ("--owner", "Sam", "--no-deploy", here, "--save-usage", "no")
record = home / ".config/review-board/rules.json"
told = lambda: json.loads(record.read_text())
commands = lambda event: [h["command"] for g in json.loads(settings.read_text()).get("hooks", {}).get(event, []) for h in g["hooks"]]
own_hooks = {"Stop": [{"hooks": [{"type": "command", "command": "say done"}]}], "UserPromptSubmit": [{"matcher": "x", "hooks": [{"type": "command", "command": "note.sh"}]}]}
settings.write_text(json.dumps({"model": "haiku", "hooks": own_hooks}))
(skills_dir / "plain-words").mkdir(parents=True); (skills_dir / "plain-words/SKILL.md").write_text("my own")
(skills_dir / "gone").symlink_to(copy.resolve() / "skills/not-there-any-more"); (skills_dir / "elsewhere").symlink_to(home / "nowhere")
code, out = said(*here_url)
SENTENCE = "Chat lets your phone start work on this laptop. Whoever has your sign-in link can do that too. Turn it off with: python3 setup.py --chat no"
check("a first install with nobody to ask has Chat on", saved()["chat"] is True and SENTENCE in out, out)
check("the person's own hooks stay, ours are beside them", commands("Stop")[0] == "say done" and commands("UserPromptSubmit")[0] == "note.sh"
      and len(commands("Stop")) == 2 and "hooks/review-link.py" in commands("Stop")[1] and len(commands("UserPromptSubmit")) == 2 and "hooks/brief.py" in commands("UserPromptSubmit")[1], settings.read_text())
check("the rules are kept for open sessions, without the marks of the block", "## Task board" in told()["text"] and "tasks-board:" not in told()["text"] and told()["at"] > 0)
drafts = [g for g in json.loads(settings.read_text())["hooks"]["PreToolUse"] if "mail-style.py" in g["hooks"][0]["command"]]
check("the mail check looks at Gmail drafts only", len(drafts) == 1 and drafts[0]["matcher"].endswith("(create|update)_draft") and "Bash" not in drafts[0]["matcher"], settings.read_text())
check("its settings are there to change, and the good defaults are in the block", saved()["mail"] == {"check": True, "words": 200, "tone": "professional"}
      and "### Defaults" in rules.read_text() and "Say \"live\"" in rules.read_text() and "A task each" not in told()["text"] and "### Defaults" in told()["text"], rules.read_text())
(conf.parent / "learned.json").write_text(json.dumps({"off": ["live"]}))
said(*here_url)
check("a default switched off stays off when the setup runs again", "Say \"live\"" not in rules.read_text() and "### Defaults" in rules.read_text(), rules.read_text())
(conf.parent / "learned.json").unlink()
said(*here_url)
at = told()["at"]
said(*here_url)
check("the same rules keep their time", told()["at"] == at and len(commands("UserPromptSubmit")) == 2)
said(*here_url, "--save-usage", "yes")
check("changed rules get a new one", told()["at"] > at and "Save usage" in told()["text"])
linked = {p.name for p in skills_dir.iterdir() if p.is_symlink() and p.resolve().parent == copy.resolve() / "skills"}
check("each skill is linked, but not over one of the person's own", linked == set(ours) - {"plain-words"} and (skills_dir / "plain-words/SKILL.md").read_text() == "my own", linked)
check("and the taken name is said", "plain-words" in said(*here_url)[1])
check("a link of ours that leads nowhere goes, another's stays", not (skills_dir / "gone").is_symlink() and (skills_dir / "elsewhere").is_symlink())
check("the block says which skill for which moment", all(f"`{n}`" in rules.read_text() for n in ours))
code, out = said(*here_url, "--chat", "no")
check("Chat off stays off", saved()["chat"] is False and said(*here_url)[0] == 0 and saved()["chat"] is False)
said("--uninstall")
check("the uninstall takes out our hooks, links and rules, and nothing else", json.loads(settings.read_text()) == {"model": "haiku", "hooks": own_hooks} and not record.exists()
      and sorted(p.name for p in skills_dir.iterdir()) == ["elsewhere", "plain-words"], (settings.read_text(), list(skills_dir.iterdir())))
rules.write_text("# Mine\nUse bin/review for the board.\n")
said(*here_url)
check("who explains the board themselves gets no rules for open sessions", not record.exists() and not any("brief.py" in c for c in commands("UserPromptSubmit")) and any("review-link.py" in c for c in commands("Stop")))

theirs_hook = {"PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": "python3 /opt/mine/mail-style.py"}]}]}
settings.write_text(json.dumps({"hooks": theirs_hook}))
code, out = said(*here_url)
check("a mail check of the person's own stays the only one", commands("PreToolUse") == ["python3 /opt/mine/mail-style.py"] and "mail-style hook" in out, out)

# ---- an update from the last release ----
said("--uninstall"); shutil.rmtree(skills_dir); conf.unlink()
rules.write_text("# Mine\n\nKeep this.\n"); settings.write_text(json.dumps({"hooks": own_hooks}))
new_setup = (copy / "setup.py").read_text()
(copy / "setup.py").write_text(subprocess.run(["git", "show", "v1.2.0:setup.py"], cwd=HERE, capture_output=True, text=True, check=True).stdout)
said(*here_url, "--chat", "no")
(skills_dir / "mine").mkdir(parents=True); (skills_dir / "mine/SKILL.md").write_bytes(b"mine \xc3\xa9\r\n")
rules.write_text(rules.read_text() + "\nAfter the block.\n")
(copy / "setup.py").write_text(new_setup)
before = rules.read_text()
code, out = said("--no-deploy", here)
after = rules.read_text()
outside = lambda t: t.split("<!-- tasks-board:start -->")[0] + t.split("<!-- tasks-board:end -->")[1]
check("1.2.0: the old block is out, the new one is in", "Skills from the board" in after and "Skills from the board" not in before and after.count("tasks-board:start") == 1, after)
check("the person's own words are byte for byte the same", outside(after).split() == outside(before).split() and "# Mine\n\nKeep this.\n" in after and "After the block." in after, (before, after))
check("their hooks and skills too", commands("Stop")[0] == "say done" and commands("UserPromptSubmit")[0] == "note.sh" and (skills_dir / "mine/SKILL.md").read_bytes() == b"mine \xc3\xa9\r\n" and len(commands("UserPromptSubmit")) == 2)
check("and Chat stays off", saved()["chat"] is False)


# ---- Linux: the assistant is a service of the person's own ----
unit, log = home / ".config/systemd/user/tasks-board-agent.service", home / "systemctl.log"


def linux(*more):
    code = f"import runpy, sys; sys.platform = 'linux'; sys.argv = {[str(copy / 'setup.py'), *more]!r}; runpy.run_path(sys.argv[0], run_name='__main__')"
    r = subprocess.run([sys.executable, "-c", code], env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=90)
    return r.returncode, r.stdout + r.stderr


log.unlink(missing_ok=True)
code, out = linux(*here_url, "--chat", "yes")
text = unit.read_text() if unit.exists() else ""
check("Linux: a service that starts again by itself", code == 0 and "agent/agent.py" in text and "Restart=always" in text and "WantedBy=default.target" in text, out + text)
asked = log.read_text() if log.exists() else ""
check("it is read, turned on and started", all(x in asked for x in ("--user daemon-reload", "--user enable tasks-board-agent.service", "--user restart tasks-board-agent.service")), asked)
sys.path.insert(0, str(HERE / "agent")); sys.dont_write_bytecode = True
import updates
updates.UNIT, updates.PLIST = unit, home / "no.plist"
check("an update knows that setup started it", updates.started(copy.resolve()) and not updates.started(home / "other"))
log.write_text("")
linux(*here_url, "--chat", "no")
check("off: stopped and taken away", not unit.exists() and "--user disable --now tasks-board-agent.service" in log.read_text(), log.read_text())
(home / "no-systemd").write_text("")
code, out = linux(*here_url, "--chat", "yes")
check("without a working systemctl: the line to run it", code == 0 and not unit.exists() and "keep this running: python3 agent/agent.py" in out, out)
(home / "no-systemd").unlink()

# New versions that go in by themselves: said to new and old installs, with how to turn it off.
def told(value=None, chat="yes"):
    conf.write_text(json.dumps({k: v for k, v in saved().items() if k != "updates"} | ({} if value is None else {"updates": value})))
    return said(*base[:2], "--chat", chat, "--save-usage", "no", "--no-deploy", here)[1]


conf.unlink(); out = said("--owner", "Sam", "--chat", "yes", "--save-usage", "no", "--no-deploy", here)[1]
for name, out in (("a new install", out), ("an old one", told())):
    check(f"{name}: versions go in by themselves, when, and how to turn it off", all(x in out for x in ("New versions go in by themselves", "a day after", "notice", "/version", '"updates": "ask"')), out)
out = told("ask")
check('"ask": it says it is off in the settings, and keeps it', "go in by themselves: off" in out and saved()["updates"] == "ask", out)
out = told(False)
check("false: it says nothing is looked for", "not looked for" in out and saved()["updates"] is False, out)
check("Chat off: nothing goes in by itself", "With Chat off, nothing goes in by itself" in told(chat="no"))
sys.exit(bool(fails))
