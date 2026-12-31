"""The two hooks: the rules for a session that was open before them, and the task for work the Chat assistant hands on. A pretend
home folder; the assistant runs with a pretend claude. Usage: python3 test/brief.py"""
import json, os, subprocess, sys, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
home = Path(tempfile.mkdtemp(prefix="brief-")).resolve()
conf = home / ".config/review-board"; conf.mkdir(parents=True)
(conf / "publish.key").write_text("made-up-publish-key\n")
ENV = {k: v for k, v in os.environ.items() if k not in ("CLAUDE_CONFIG_DIR", "CLAUDE_CODE_ENTRYPOINT", "TASKS_BOARD_CONF")} | {"HOME": str(home)}
fails = 0


def check(name, ok, more=""):
    global fails
    fails += not ok
    print("ok  " if ok else "FAIL", name, "" if ok else str(more)[-600:])


def hook(name, data, **env):
    r = subprocess.run([sys.executable, str(ROOT / "hooks" / name)], input=data if isinstance(data, str) else json.dumps(data), env={**ENV, **env}, capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    return r.stdout


def record(name, started=None, *lines):
    f = home / f"{name}.jsonl"
    first = [] if started is None else [{"type": "user", "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(started)), "message": {"content": "hello"}}]
    f.write_text("".join(json.dumps(x) + "\n" for x in [{"type": "summary"}, *first, *lines]))
    return str(f)


def briefed(sid, path, **env):
    return hook("brief.py", {"session_id": sid, "transcript_path": path}, **env)


# ---- brief.py ----
now = time.time()
old = record("old", now - 3600)
check("no rules.json: nothing, and no error", briefed("a", old) == "")
rules = lambda text, at: (conf / "rules.json").write_text(json.dumps({"text": text, "at": at}))
rules("## Task board\nAsk on the board.", now - 60)
said = briefed("a", old)
check("a session that was open before the rules gets them", "Ask on the board." in said and "after this session started" in said, said)
check("once", briefed("a", old) == "")
check("another one too", "Ask on the board." in briefed("b", old))
rules("## Task board\nNew words.", now - 30)
check("changed rules are given again", "New words." in briefed("a", old))
check("a session started after them has read them", briefed("c", record("new", now)) == "")
check("one with no record yet is at its first message", briefed("d", str(home / "none.jsonl")) == "")
check("a scripted run is left alone", briefed("e", old, CLAUDE_CODE_ENTRYPOINT="sdk-cli") == "")
check("nonsense lets the message through", hook("brief.py", "{") == "")

# ---- passed-on.py ----
user = lambda text: {"type": "user", "message": {"content": text}}
used = lambda name, **given: {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": name, "input": given}]}}
send, task = used("SendMessage", to="Builder", message="hi"), used("Bash", command="/opt/board/bin/review task row-1 --state building")
started = used("Bash", command='/opt/board/bin/new-session "Site" /x --task-file t')


def sent_back(*lines, **more):
    out = hook("passed-on.py", {"transcript_path": record("turn", None, *lines), **more})
    return bool(out) and json.loads(out)["decision"] == "block"


check("a message to a session with no task goes back", sent_back(user("do it"), send))
check("so does a new session", sent_back(user("do it"), started))
check("with a task written it goes through", not sent_back(user("do it"), send, task) and not sent_back(user("do it"), task, started))
check("asking for a command's help hands nothing on", not sent_back(user("do it"), used("Bash", command="/x/new-session --help")))
check("asking for news needs no new task", not sent_back(user("[Asking for updates. This is no message from Sam.]"), send))
check("nor does passing on a typed yes", not sent_back(user('[About the board item "x" (id a)]\nYes: Put it live'), send))
check("nor does an answer tapped on the board, which has its task", not sent_back(user("[An answer tapped on the board. Sam did not type this.]\nItem \"x\" (id a)"), send))
check("only this turn counts", not sent_back(user("do it"), send, user("thanks")))
check("never twice", not sent_back(user("do it"), send, stop_hook_active=True))
check("nonsense lets the reply through", hook("passed-on.py", "{") == "")

# ---- the assistant turns the second one on for its own turns ----
claude = home / "claude"
claude.write_text(f"#!{sys.executable}\nimport json, sys\nopen({str(home / 'argv')!r}, 'w').write(json.dumps(sys.argv[1:]))\nsys.stdin.read()\nprint(json.dumps({{'type': 'result', 'result': 'ok', 'session_id': 's'}}))\n")
claude.chmod(0o755)
code = f"import sys; sys.path.insert(0, {str(ROOT / 'agent')!r}); import agent; print(agent.run('hi', None)[0])"
r = subprocess.run([sys.executable, "-B", "-c", code], env={**ENV, "AGENT_CLAUDE": str(claude), "REVIEW_BOARD_URL": os.environ.get("BASE", "http://127.0.0.1:9")}, capture_output=True, text=True, timeout=60)
argv = json.loads((home / "argv").read_text()) if (home / "argv").exists() else []
given = json.loads(argv[argv.index("--settings") + 1]) if "--settings" in argv else {}
command = given.get("hooks", {}).get("Stop", [{}])[0].get("hooks", [{}])[0].get("command", "")
check("its turns run with the hook for work handed on", "hooks/passed-on.py" in command and Path(command.split('"')[1]).exists(), (argv, r.stderr))

print("FAILED" if fails else "ALL PASS", fails)
sys.exit(bool(fails))
