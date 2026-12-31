"""What is being worked on here, for the board's first page: the open sessions and those of the last two weeks, by name only.
The board gets a title, a folder's name and a time. Which session is which stays on this machine, in found.json: never a path, a message
or a first prompt leaves it."""
import hashlib, json, os, re, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "bin"))
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import sessions
from board import CONF

OURS = Path(__file__).resolve().parent  # the assistant works in this folder
FILE, NAME = CONF / "found.json", "Tasks chat"
DAYS, MOST, HEAD, TAIL, LINE = 14, 24, 16_000, 64_000, 4_000
KINDS = re.compile(rb'"type"\s*:\s*"(custom-title|ai-title)"')
ENTRY, CWD = re.compile(rb'"entrypoint"\s*:\s*"([^"\\]*)"'), re.compile(rb'"cwd"\s*:\s*("(?:[^"\\]|\\.)*")')


def peek(path):
    """(title or "", entrypoint, folder or "", a helper's own file?) from the start and the end of a session's record."""
    try:
        with open(path, "rb") as f:
            head = f.read(HEAD)
            f.seek(max(0, f.seek(0, 2) - TAIL))
            tail = f.read()
    except OSError:
        return "", "", "", True
    names = {}
    for line in [*head.split(b"\n"), *tail.split(b"\n")]:
        if len(line) < LINE and KINDS.search(line):
            try:
                e = json.loads(line)
                names[e["type"]] = " ".join(str(e.get({"custom-title": "customTitle", "ai-title": "aiTitle"}[e["type"]]) or "").split()) or names.get(e["type"], "")
            except (ValueError, KeyError, TypeError):
                pass
    entry, cwd = ENTRY.search(head) or ENTRY.search(tail), CWD.search(head) or CWD.search(tail)
    try:
        folder = json.loads(cwd[1]) if cwd else ""
    except ValueError:
        folder = ""
    return names.get("custom-title") or names.get("ai-title") or "", entry[1].decode(errors="ignore") if entry else "", folder, b'"isSidechain":true' in head[:2000]


def row(sid, title, folder, at, name=None):
    return {"id": hashlib.sha256(sid.encode()).hexdigest()[:12], "title": title[:80], "project": Path(folder).name[:40], "at": int(at * 1000),
            "open": name is not None, "name": (name or "")[:80], "sid": sid, "folder": folder}


def scan(now=None):
    """Open ones first, then the newest; one for each title and folder; 24 at most."""
    now = now or time.time()
    known, open_, live = sessions.read(CONF / "projects.json", {}), [], set()
    homes = [home for home, _ in sessions.homes()]
    records = {}  # session id -> (last change, record)
    for home in homes:
        for f in (home / "projects").glob("*/*.jsonl"):
            try:
                at = f.stat().st_mtime
            except OSError:
                continue
            if at > records.get(f.stem, (0, None))[0]:
                records[f.stem] = (at, f)
    for home in homes:
        for f in (home / "sessions").glob("*.json"):
            s = sessions.read(f, {})
            sid, name = str(s.get("sessionId") or f.stem), str(s.get("name") or "No name yet")
            if not sessions.alive(s.get("pid")):
                continue
            live.add(sid)
            if str(s.get("entrypoint", "")).startswith("sdk") or name == NAME or Path(s.get("cwd") or "/") == OURS:
                continue
            at, record = records.get(sid, ((s.get("updatedAt") or s.get("startedAt") or now * 1000) / 1000, None))
            title, _, folder, _ = peek(record) if record else ("", "", "", False)
            folder = str(s.get("cwd") or folder)
            r = row(sid, title or (name if name != "No name yet" else "") or Path(folder).name or name, folder, at, name)
            r["project"] = str(known.get(name) or r["project"])[:40]
            open_.append(r)
    out, seen = [], set()

    def add(r):
        key = (r["title"].casefold(), r["folder"])
        if key not in seen and len(out) < MOST:
            seen.add(key)
            out.append(r)

    for r in sorted(open_, key=lambda r: -r["at"]):
        add(r)
    for sid, (at, record) in sorted(records.items(), key=lambda x: -x[1][0]):
        if len(out) >= MOST or at < now - DAYS * 86400:
            break
        if sid in live or sid.startswith("agent-"):
            continue
        title, entry, folder, helper = peek(record)
        if helper or entry.startswith("sdk") or not folder or Path(folder) == OURS:
            continue
        add(row(sid, title or Path(folder).name, folder, at))
    return out


def look():
    """What the board gets. Keeps which session each one is, for when it is picked."""
    rows = scan()
    kept = sessions.read(FILE, {})
    kept = {**(kept if isinstance(kept, dict) else {}), **{r["id"]: {"sessionId": r["sid"], "folder": r["folder"]} for r in rows}}
    CONF.mkdir(parents=True, exist_ok=True)
    tmp = FILE.with_name(f"{FILE.name}.{os.getpid()}")
    tmp.unlink(missing_ok=True)
    with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
        json.dump(dict(list(kept.items())[-100:]), f)
    os.replace(tmp, FILE)
    return [{k: r[k] for k in ("id", "title", "project", "at", "open", "name")} for r in rows]
