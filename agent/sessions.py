"""The Claude sessions open on this machine, for the quiet list under Everything. Names and states only: never message text or paths."""
import hashlib, json, os, re, shutil, sys, time, uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "bin"))
sys.dont_write_bytecode = True
from board import ACCOUNTS, CONF, H, account_for

OPENED = CONF / "opened.json"  # sessions the Chat assistant started: kept for a while after they end
KEEP = 7 * 86400


def read(path, other):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return other


def write(path, data):
    tmp = path.with_name(f"{path.name}.{os.getpid()}")
    tmp.write_text(json.dumps(data, indent=1))
    tmp.replace(path)


def machine():
    """This machine's id, made once, and a name the person can change with `review machine NAME`."""
    f = CONF / "machine.json"
    m = read(f, None)
    if not m or not m.get("id"):
        m = {"id": uuid.uuid4().hex[:12], "name": "Laptop"}  # not the computer's own name: that often holds a person's
        write(f, m)
    return {"id": m["id"], "name": m.get("name") or "Laptop"}


def alive(pid):
    try:
        os.kill(int(pid), 0)
        return True
    except (ProcessLookupError, TypeError, ValueError):
        return False
    except PermissionError:
        return True


def remember(sid, name):
    """Called by new-session: this one was started from Chat."""
    o = read(OPENED, {})
    o[sid] = {"name": name, "started": int(time.time() * 1000)}
    write(OPENED, o)


def homes():
    """The folder of each Claude account on this machine, and what to call it."""
    return [(H / ".claude", "personal" if ACCOUNTS else "")] + [(a, a.name.split("-", 1)[-1].strip(".")) for a in dict.fromkeys(ACCOUNTS.values())]


def carry(folder, session):
    """The assistant's Claude account, as the environment it needs. Its conversation and its notes are per account, so after a change of
    account the newest copy comes along. The other account keeps its own, which is also the way back."""
    mine = account_for(folder) or H / ".claude"
    for home, _ in homes():
        if home == mine:
            continue
        for d in (folder, *folder.parents):  # the notes are kept under the project, a folder further up
            if H not in d.parents:
                break
            name = "projects/" + re.sub(r"[^A-Za-z0-9]", "-", str(d))
            here = d == folder and session
            for f in [*(home / name / "memory").rglob("*"), *([home / name / f"{session}.jsonl", *(home / name / session).rglob("*")] if here else [])]:
                to = mine / f.relative_to(home)
                if not f.is_file() or f.is_symlink() or (to.exists() and to.stat().st_mtime >= f.stat().st_mtime):
                    continue
                to.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
                tmp = to.with_name(f"{to.name}.{os.getpid()}")
                shutil.copy2(f, tmp)  # with its time, so nothing is copied twice
                tmp.replace(to)
            if (d / ".git").exists():
                break
    return {"CLAUDE_CONFIG_DIR": str(mine)} if account_for(folder) else {}


def working():
    """Is a session on this machine doing something? One whose state cannot be told counts. A script's run does not."""
    for home, _ in homes():
        for f in (home / "sessions").glob("*.json"):
            s = read(f, None)
            if not isinstance(s, dict):
                return True
            if alive(s.get("pid")) and not str(s.get("entrypoint", "")).startswith("sdk") and s.get("status") not in ("idle", "waiting"):
                return True
    return False


def scan():
    """What the board gets: {sessions, ended}."""
    known, opened, out, live = read(CONF / "projects.json", {}), read(OPENED, {}), [], set()
    for home, account in homes():
        for f in (home / "sessions").glob("*.json"):
            s = read(f, {})
            if not alive(s.get("pid")) or str(s.get("entrypoint", "")).startswith("sdk"):
                continue  # gone, or a script's run
            sid, name = str(s.get("sessionId") or f.stem), str(s.get("name") or "No name yet")[:80]
            live.add(sid)
            link = str(s.get("bridgeSessionId") or "")
            out.append({"id": hashlib.sha256(sid.encode()).hexdigest()[:12], "name": name, "project": known.get(name) or Path(s.get("cwd") or "").name[:40],
                        "account": account, "background": s.get("kind") == "bg", "busy": s.get("status") == "busy", "waiting": s.get("status") == "waiting",
                        "started": s.get("startedAt") or 0, "chat": link if link.startswith("session_") else "", "ours": sid in opened})
    changed = False
    for sid, o in list(opened.items()):
        if sid in live:
            changed |= bool(o.pop("ended", None))  # opened again
        elif not o.get("ended"):
            o["ended"] = int(time.time() * 1000); changed = True
        elif time.time() - o["ended"] / 1000 > KEEP:
            del opened[sid]; changed = True
    if changed:
        write(OPENED, opened)
    ended = sorted((o for o in opened.values() if o.get("ended")), key=lambda o: -o["ended"])[:10]
    return {"sessions": sorted(out, key=lambda s: s["id"])[:60], "ended": [{k: o.get(k) for k in ("name", "started", "ended")} for o in ended]}


class Reporter:
    """Sends the list when it changed. Busy and idle flip all day, so those alone wait a minute; an unchanged list goes every ten."""
    def __init__(self, call, usage=None, checks=None):
        self.call, self.usage, self.checks, self.last, self.shape, self.at = call, usage, checks, None, None, 0
        self.now = {}  # what the last look saw, sent or not
        self.due, self.going = False, []

    def soon(self):
        """The next look sends, whatever changed: a press on the page waits for it."""
        self.due = True

    def look(self):
        force, self.due = self.due, False
        now = {**scan(), **({"usage": self.usage.look()} if self.usage else {})}
        if self.checks:
            now["checks"] = self.checks.look()  # after usage: one of the checks is about its readings
            now["add"] = self.checks.add()
        self.now = now
        going = [c.get("name") for c in now.get("checks", []) if c.get("running")]
        force, self.going = force or going != self.going, going  # a check that began or ended is news
        shape = json.dumps([[{k: v for k, v in s.items() if k not in ("busy", "waiting")} for s in now["sessions"]], now["ended"]])
        age = time.time() - self.at
        if force or shape != self.shape or (now != self.last and age > 60) or age > 600:
            self.call("POST", "/api/sessions", {"machine": machine(), **now})
            self.last, self.shape, self.at = now, shape, time.time()
