"""What a machine tells the board about its Claude sessions. Usage: python3 test/sessions.py"""
import json, os, subprocess, sys, tempfile, time
from pathlib import Path

home = Path(tempfile.mkdtemp()); os.environ["HOME"] = str(home)
conf = home / ".config/review-board"; conf.mkdir(parents=True)
(conf / "config.json").write_text(json.dumps({"accounts": {"~/work": "~/.claude-work"}}))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "agent")); sys.dont_write_bytecode = True
import sessions as S

fails = 0
def check(name, ok, more=""):
    global fails
    fails += not ok
    print("ok  " if ok else "FAIL", name, "" if ok else more)


def put(folder, sid, pid, **k):
    d = home / folder / "sessions"; d.mkdir(parents=True, exist_ok=True)
    (d / f"{pid}.json").write_text(json.dumps({"sessionId": sid, "pid": pid, "kind": "interactive", "entrypoint": "cli", "status": "idle", "startedAt": 5, "cwd": str(home / "code/recipes"), **k}))


gone = subprocess.Popen(["true"]); gone.wait()
helper = subprocess.Popen(["sleep", "60"])
put(".claude", "s1", os.getpid(), name="Fix search", status="busy", bridgeSessionId="session_01A")
put(".claude-work", "s2", helper.pid, name="Colours", kind="bg")
put(".claude", "s3", gone.pid, name="Ended")
put(".claude", "s4", os.getppid(), name="Script", entrypoint="sdk-cli")
d = S.scan(); by = {s["name"]: s for s in d["sessions"]}
check("open sessions of both accounts, not ended ones or scripts", set(by) == {"Fix search", "Colours"}, by)
check("with account, kind and state", (by["Colours"]["account"], by["Colours"]["background"], by["Fix search"]["account"], by["Fix search"]["busy"]) == ("work", True, "personal", True))
check("the folder's name only, never a path or a session id", by["Colours"]["project"] == "recipes" and str(home) not in json.dumps(d) and '"s1"' not in json.dumps(d))
m = S.machine(); check("the machine keeps its id and has a neutral name", m == S.machine() and m["name"] == "Laptop" and len(m["id"]) == 12)
S.write(S.CONF / "machine.json", {**m, "name": "Desk"}); check("a new name keeps the id", S.machine() == {"id": m["id"], "name": "Desk"})
S.remember("s2", "Colours"); check("one started from Chat is marked", {s["name"]: s["ours"] for s in S.scan()["sessions"]} == {"Fix search": False, "Colours": True})
sent = []; r = S.Reporter(lambda *a: sent.append(a)); r.look(); r.look()
check("sent once while nothing changes", len(sent) == 1)
put(".claude", "s1", os.getpid(), name="Fix search", status="idle", bridgeSessionId="session_01A"); r.look()
check("busy to idle waits a minute", len(sent) == 1); r.at -= 61; r.look(); check("and is then sent", len(sent) == 2)
helper.kill(); helper.wait(); r.look()
check("a session that ends is sent at once and stays in the log", len(sent) == 3 and [e["name"] for e in sent[-1][2]["ended"]] == ["Colours"] and sent[-1][2]["ended"][0]["ended"] > time.time() * 1000 - 5000)
r.at -= 601; r.look(); check("an unchanged list still goes every ten minutes", len(sent) == 4)
def broken(*a): raise OSError
r.call = broken; r.at -= 601
try: r.look()
except OSError: pass
r.call = lambda *a: sent.append(a); r.look(); check("a failed send is tried again", len(sent) == 5)
print("FAILED" if fails else "ALL PASS", fails); sys.exit(bool(fails))
