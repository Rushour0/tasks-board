"""The things on this machine that pull information on a loop, and whether each one really ran. Settings are private, in checks.json.
Only words from those settings leave the machine, and digits: never a line of a log, a file or a session."""
import datetime, glob, json, os, re, shutil, subprocess, sys, time
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "bin"))
sys.dont_write_bytecode = True
import sessions
from board import BASE, CONF, SET

SETTINGS, SEEN = CONF / "checks.json", CONF / "checks-seen.json"  # SEEN: which session each check last used
TAIL, MOST, HOUR, DAY = 2_000_000, 20, 3600_000, 86400_000
UNREADABLE, NEVER = "Could not read its record", "No record of it running"
CLOSED, ERRED, UNFINISHED = "Its session was closed, so it stopped", "Claude gave an error, so nothing was checked", "It started but did not finish"
ROWS = (b'"CronCreate"', b'"CronDelete"', b"nextFireAt", b"scheduled_task_fire")  # read at any time
IN_RUN = (b"turn_duration", b"isApiErrorMessage", b'"text"', b"Request interrupted")  # only while a run is going


def now_ms():
    return int(time.time() * 1000)


def tail(path):
    """The end of a file: logs grow without end."""
    with open(path, "rb") as f:
        f.seek(max(0, f.seek(0, 2) - TAIL))
        return f.read().decode(errors="replace")


def zone():
    try:
        return ZoneInfo(SET["timezone"]) if SET.get("timezone") else None
    except (KeyError, ValueError):
        return None


def clock(entry):
    h, m = (int(x) for x in entry["at"].split(":"))
    return datetime.time(h, m)


def often(entry):
    if "at" in entry:
        t = clock(entry)
        return f"daily at {t.hour % 12 or 12}:{t.minute:02d} {'PM' if t.hour >= 12 else 'AM'}"
    n = entry["every"]
    if not n > 0:
        raise ValueError("every")
    return "every minute" if n == 1 else "every hour" if n == 60 else f"every {n // 60} hours" if n % 60 == 0 else f"every {n} min"


def due_after(entry, at):
    """The first time it is due after "at", in milliseconds."""
    if "at" not in entry:
        return at + int(entry["every"] * 60_000)
    t, then = clock(entry), datetime.datetime.fromtimestamp(at / 1000, zone())
    day = then.replace(hour=t.hour, minute=t.minute, second=0, microsecond=0)
    if day <= then:
        day += datetime.timedelta(days=1)
    return int(day.timestamp() * 1000)


def grace(entry):
    return 30 * 60_000 if "at" in entry else int(min(30, max(5, entry["every"] * .5)) * 60_000)


def judge(entry, text, count=None):
    """(why it failed, what it found, whether that is nothing new). A failed rule is looked at first."""
    for pattern, reason in entry.get("failed") or []:
        if re.search(pattern, text):
            return str(reason), "", True
    for pattern, words, *quiet in entry.get("found") or []:
        m = re.search(pattern, text)
        if m:
            n = str(count) if count is not None else m.group(1) if m.groups() else ""
            n = n if re.fullmatch(r"[0-9]+", n or "") else ""
            return "", " ".join(words.replace("{n}", n).split()), bool(quiet and quiet[0])
    return "", "Finished", False


def from_log(source):
    ran, pattern = 0, re.compile(source["ran"])
    lines = tail(os.path.expanduser(source["path"])).split("\n")[:-1]  # what follows the last newline is half written
    last = before = -1
    for i, line in enumerate(lines):
        if pattern.search(line):
            try:
                at = int(time.mktime(time.strptime(line[:19], "%Y-%m-%d %H:%M:%S")) * 1000)
            except ValueError:
                continue
            ran, before, last = at, last, i
    text = "\n".join(lines[before + 1:last + 1])
    also = source.get("also") and Path(os.path.expanduser(source["also"]))
    if also and also.exists():
        text += "\n" + tail(also)
    return ran, text, None


def from_files(source):
    files = glob.glob(os.path.expanduser(source["glob"]))
    if not files:
        return 0, "", None
    newest = max(files, key=os.path.getmtime)
    ran, text = int(os.path.getmtime(newest) * 1000), tail(newest)
    if "count" not in source:
        return ran, text, None
    if source.get("between"):
        start, end = source["between"]
        text = text.partition(start)[2].partition(end)[0]
    count = sum(1 for _ in re.finditer(source["count"], text))
    return ran, str(count), count


class Transcript:
    """One session's record, as far as one check's timer goes. It grows to many MB, so only what is new is read."""
    def __init__(self, prompt):
        self.prompt = re.compile(prompt)
        self.reset()

    def reset(self):
        self.offset, self.pending, self.timers, self.run, self.last = 0, {}, {}, None, None
        self.removed = self.broke = self.erred = False
        self.clock = 0

    def read(self, path):
        with open(path, "rb") as f:
            if f.seek(0, 2) < self.offset:
                self.reset()
            f.seek(self.offset)
            for line in f:
                if not line.endswith(b"\n"):
                    break
                self.offset += len(line)
                if any(k in line for k in ROWS) or (self.run and any(k in line for k in IN_RUN)) or any(k.encode() in line for k in self.pending):
                    try:
                        self.row(json.loads(line))
                    except (ValueError, TypeError, KeyError, AttributeError):
                        pass  # one odd row is no reason to lose the rest

    def row(self, r):
        if r.get("isSidechain"):
            return
        if r.get("timestamp"):
            self.clock = int(datetime.datetime.fromisoformat(r["timestamp"].replace("Z", "+00:00")).timestamp() * 1000)
        kind, sub = r.get("type"), r.get("subtype")
        content = (r.get("message") or {}).get("content")
        blocks = [b for b in content if isinstance(b, dict)] if isinstance(content, list) else []
        if kind == "system" and sub == "scheduled_task_fire":
            if self.run:  # the one before never ended
                self.erred, self.broke = self.run["error"], not self.run["error"]
                self.run = None
            if self.prompt.search(r.get("prompt") or ""):
                self.run, self.removed = {"at": self.clock, "text": "", "error": False}, False
                self.timers.setdefault(r.get("taskId"), {"made": self.clock, "next": 0})
        elif kind == "system" and sub == "turn_duration" and self.run:
            if self.run["error"]:
                self.erred = True
            else:
                self.last, self.erred, self.broke = self.run, False, False
            self.run = None
        elif kind == "assistant":
            if self.run and r.get("isApiErrorMessage"):
                self.run["error"] = True
            for b in blocks:
                if b.get("type") == "tool_use" and b.get("name") == "CronCreate" and self.prompt.search(b["input"].get("prompt") or ""):
                    self.pending[b["id"]] = True
                elif b.get("type") == "tool_use" and b.get("name") == "CronDelete" and self.timers.pop(b["input"].get("id"), None):
                    self.removed = True
                elif b.get("type") == "text" and self.run and not r.get("isApiErrorMessage"):
                    self.run.update(text=b["text"], error=False)
        elif kind == "user":
            results = [b for b in blocks if b.get("type") == "tool_result"]
            for b in results:
                out = r.get("toolUseResult")
                if self.pending.pop(b.get("tool_use_id"), None) and isinstance(out, dict) and out.get("id"):
                    self.timers[out["id"]], self.removed = {"made": self.clock, "next": out.get("nextFireAt") or 0}, False
            said = content if isinstance(content, str) else " ".join(b.get("text", "") for b in blocks)
            if self.run and not results and said.startswith("[Request interrupted by user"):
                self.run, self.broke = None, True


def open_sessions():
    out = []
    for home, _ in sessions.homes():
        for f in (home / "sessions").glob("*.json"):
            s = sessions.read(f, {})
            if sessions.alive(s.get("pid")) and not str(s.get("entrypoint", "")).startswith("sdk"):
                out.append(s)
    return out


def record(sid):
    if not re.fullmatch(r"[A-Za-z0-9._-]+", sid):
        return None
    found = [p for home, _ in sessions.homes() for p in (home / "projects").glob(f"*/{sid}.jsonl")]
    return max(found, key=os.path.getmtime) if found else None


class Checks:
    def __init__(self, usage=None):
        self.usage, self.records, self.jobs, self.seen = usage, {}, {}, {}

    def look(self):
        if not SETTINGS.exists():
            return []
        entries = sessions.read(SETTINGS, None)
        if not isinstance(entries, list):
            return [self.unreadable({"name": "Checks settings"})]
        self.seen = sessions.read(SEEN, {})
        was, out = dict(self.seen), []
        for entry in entries[:MOST]:
            try:
                out.append(self.one(entry))
            except Exception:  # whatever is wrong with one, the others and the reporter go on
                out.append(self.unreadable(entry))
        if self.seen != was:
            try:
                sessions.write(SEEN, self.seen)
            except OSError:
                pass
        return out

    def unreadable(self, entry):
        entry = entry if isinstance(entry, dict) else {}
        return {"name": str(entry.get("name") or "A check")[:40], "reads": str(entry.get("reads") or "")[:60], "often": "", "lives": str(entry.get("lives") or "")[:120],
                "ran": 0, "next": 0, "late": 0, "found": "", "problem": UNREADABLE, "running": 0, "why": "", "chat": "", "task": ""}

    def one(self, entry):
        out = {**self.unreadable(entry), "name": str(entry["name"])[:40], "often": often(entry), "problem": ""}
        source, first, count, text, task = entry["from"], 0, None, "", ""
        kind = source["kind"]
        if kind == "log":
            out["ran"], text, count = from_log(source)
        elif kind == "files":
            out["ran"], text, count = from_files(source)
        elif kind == "usage":
            known = list(self.usage.known.values()) if self.usage else []
            if known:
                at = min(a["at"] for a in known)
                out["ran"], text = int(at if at > 1e11 else at * 1000), f"{len(known)} accounts"
        elif kind == "session":
            state, first = self.session(entry, out)
            if state and state.last:
                out["ran"], text = state.last["at"], state.last["text"]
        else:
            raise ValueError("kind")
        failed = ""
        if out["ran"]:
            failed, words, quiet = judge(entry, text, count)
            out["found"] = words[:60]
            link = not quiet and kind == "session" and re.search(re.escape(BASE.rstrip("/")) + r"/t/([a-z0-9][a-z0-9-]{0,79})", text)
            task = link.group(1) if link else ""
        off, ended = self.job(entry.get("job"))
        out["problem"] = (off or out["problem"] or failed or ended)[:80]
        out["task"] = task
        out["next"] = due_after(entry, out["ran"]) if out["ran"] else first
        out["late"] = out["next"] + grace(entry) if out["next"] else 0
        if not out["ran"] and not out["next"] and not out["problem"]:
            out["problem"] = NEVER
        return out

    def session(self, entry, out):
        """Picks the session, reads its record, and fills in what only a session has. Returns (its record, first due time)."""
        name, wanted, prompt = str(entry["name"]), entry["from"]["session"], entry["from"]["prompt"]
        live, kept = open_sessions(), self.seen.get(name)

        def read(sid):
            path = record(sid)
            state = self.records.get((sid, prompt)) or Transcript(prompt)
            if path:
                state.read(path)
                self.records[(sid, prompt)] = state
            return state if path else None

        chosen = next((s for s in live if s.get("sessionId") == kept), None)
        if not chosen or not (read(kept) or Transcript(prompt)).timers:  # the timer may have moved to another session
            named = sorted((s for s in live if s.get("name") == wanted), key=lambda s: -(s.get("startedAt") or 0))
            ours = next((s for s in named if (read(str(s.get("sessionId"))) or Transcript(prompt)).timers), None)
            chosen = ours or chosen or (named[0] if named and not (kept and record(kept)) else None)
        sid = str(chosen.get("sessionId")) if chosen else kept
        state = read(sid) if sid else None
        if chosen:
            self.seen[name] = sid
        elif not state:
            out["problem"] = "Its session is not open"
            return None, 0
        state = state or Transcript(prompt)  # open, and nothing written yet
        run, old = state.run, False
        if chosen:
            link = str(chosen.get("bridgeSessionId") or "")
            out["chat"] = link if re.fullmatch(r"session_[A-Za-z0-9]+", link) else ""
            if run and not run["error"]:
                out["running"], old = run["at"], now_ms() - run["at"] > HOUR
            if not out["running"] and chosen.get("status") == "busy":
                out["why"] = "Its session is busy with other work"
        if not chosen:
            out["problem"] = CLOSED
        elif not state.timers:
            out["problem"] = "Its timer was removed" if state.removed else "No timer found in its session"
        elif state.erred or (run and run["error"]):
            out["problem"] = ERRED
        elif state.broke or old:
            out["problem"] = UNFINISHED
        first = min((t["next"] or due_after(entry, t["made"]) for t in state.timers.values() if t["next"] or t["made"]), default=0)
        return state, first

    def job(self, label):
        """(switched off, ended badly) for a launchd job. Asked once a minute."""
        launchctl = label and shutil.which("launchctl")
        if not launchctl:
            return "", ""
        at, said = self.jobs.get(label, (0, None))
        if time.time() - at >= 60:
            try:
                r = subprocess.run([launchctl, "list", str(label)], capture_output=True, text=True, timeout=10)
            except (OSError, subprocess.SubprocessError):
                return "", ""
            status = re.search(r'"LastExitStatus"\s*=\s*(-?\d+)', r.stdout)
            said = ("It is switched off on the laptop", "") if r.returncode else ("", "Its last run ended with an error" if status and int(status[1]) else "")
            self.jobs[label] = (time.time(), said)
        return said
