#!/usr/bin/env python3
"""Versions and updates. The assistant looks once a day for a newer tag (Looker). With Chat off there is no assistant: then the use of Claude
starts the look, once a day (look_daily in bin/board.py): updates.py --look. The install is a program of its own, a copy of this
file in the settings folder, because it restarts the assistant: updates.py --install VERSION COMMIT, run in the folder of the code.
A version goes in by itself at a quiet moment, a day after this laptop first saw it, and only when the board says yes (fitting, ripe, Quiet).
"updates" in config.json: "ask" keeps the button only, false looks nowhere. Nothing about you or your board is sent to GitHub.
It imports nothing of the assistant.
Nothing a command prints is shown or logged: one filtered line of it goes to your board when a step fails."""
import fcntl, http.client, json, os, plistlib, re, shlex, shutil, signal, subprocess, sys, threading, time, urllib.request
from pathlib import Path

H = Path.home()
CONF = H / ".config/review-board"
PLIST = H / "Library/LaunchAgents/com.tasks-board.agent.plist"
UNIT = H / ".config/systemd/user/tasks-board-agent.service"  # the same on Linux


def service():
    """The file setup.py starts the assistant with on this machine."""
    return UNIT if UNIT.exists() and not PLIST.exists() else PLIST
FIRST, DAY = float(os.environ.get("UPDATE_FIRST", 300)), 86400  # the first look, a few minutes after the start
STEP, CHECK = float(os.environ.get("UPDATE_STEP", 900)), float(os.environ.get("UPDATE_CHECK", 180))  # seconds for one command; for the last check
AGAIN = 26 * 3600  # seconds until the next look without the assistant; bin/board.py has the same
PRESS = 600_000  # ms: an older press of Update is dropped
VERSION = re.compile(r"\d{1,6}\.\d{1,6}\.\d{1,6}")
COMMIT = re.compile(r"[0-9a-f]{40}([0-9a-f]{24})?")
TAG = re.compile(rf"refs/tags/v({VERSION.pattern})(\^\{{\}})?")
STOPS = re.compile(r"(?im)^[ \t]*stops:(.*)$")
QUIET, GAP = float(os.environ.get("UPDATE_QUIET", 600)), 180  # seconds with nothing running; a longer pause between two looks proves nothing
RETRY, AGAIN_NO = 3600, 600  # seconds until the next try by itself, after a start and after a "no"


class Refused(Exception):
    """Nothing was touched."""


class Failed(Exception):
    pass


class Password(Refused):
    """The server wants a password for sudo."""


def num(version):
    return tuple(map(int, version.split(".")))


def read(path, other=None):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return other


def put(path, data):
    tmp = path.with_name(path.name + ".new")
    tmp.touch(mode=0o600)
    tmp.write_bytes(data)
    os.replace(tmp, path.resolve())  # a settings file can be a link


def run(cmd, cwd, limit, env=None):
    """(exit code, stdout, stderr). Past the limit it, and what it started, are stopped."""
    p = subprocess.Popen(cmd, cwd=cwd, env={**os.environ, "GIT_TERMINAL_PROMPT": "0", **(env or {})}, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                         stderr=subprocess.PIPE, text=True, errors="replace", start_new_session=True)
    try:
        out, err = p.communicate(timeout=limit)
    except subprocess.TimeoutExpired:
        os.killpg(p.pid, signal.SIGKILL)
        p.communicate()
        return -1, "", "It took too long and was stopped."
    return p.returncode, out, err


def git(root, *args, ok=(0,), limit=60):
    code, out, err = run(["git", "--no-optional-locks", *args], root, limit)
    if code not in ok:
        raise Failed((err or out).strip() or "git failed")
    return out.strip() if ok == (0,) else code


def inside(root, commit, of):
    """Is "commit" part of the history of "of"?"""
    return git(root, "merge-base", "--is-ancestor", commit, of, ok=(0, 1)) == 0


def version_of(root):
    v = json.loads((Path(root) / "package.json").read_text())["version"]
    if not VERSION.fullmatch(v):
        raise ValueError("no version")
    return v


def tags(root):
    """{version: (the tag's object, its commit)} of the tags named exactly vN.N.N on origin."""
    found = {}
    for line in git(root, "ls-remote", "--tags", "origin", limit=30).splitlines():
        sha, _, ref = line.partition("\t")
        m = TAG.fullmatch(ref)
        if m:
            found.setdefault(m[1], {})["commit" if m[2] else "object"] = sha
    return {v: (x["object"], x.get("commit", x["object"])) for v, x in found.items() if "object" in x}


def fetch(root, version):
    """The tag's objects only: no checkout, no local tag."""
    git(root, "fetch", "--quiet", "--no-tags", "origin", f"refs/tags/v{version}", limit=300)


def folder(root):
    s, home = str(root), str(H)
    return "~/" + shlex.quote(s[len(home) + 1:]) if s.startswith(home + "/") else shlex.quote(s)


def by_hand(root):
    server = (read(CONF / "config.json", {}) or {}).get("where") == "server"
    return f"cd {folder(root)} && git pull{' && bin/server update' if server else ''} && python3 setup.py"


def started(root):
    """Did setup.py start this laptop's assistant, from this folder?"""
    program = str(Path(root) / "agent/agent.py")
    try:
        if service() == UNIT:
            return f'"{program.replace("%", "%%").replace("$", "$$")}"' in UNIT.read_text()
        return program in plistlib.loads(PLIST.read_bytes())["ProgramArguments"]
    except (OSError, ValueError, KeyError, plistlib.InvalidFileException):
        return False


def blocked(root, commit):
    """Why there is no button, or None."""
    files = git(root, "diff", "--name-only", "HEAD").splitlines()
    ahead = not inside(root, "HEAD", commit)
    if files or ahead:
        files = files or git(root, "diff", "--name-only", f"{commit}...HEAD").splitlines()
        return {"why": "changed", "files": files[:5], "line": by_hand(root)}
    return None if started(root) else {"why": "setup", "line": by_hand(root)}


def notes(root, obj):
    kind = git(root, "cat-file", "-t", obj)
    message = git(root, "cat-file", kind, obj).partition("\n\n")[2]
    return [line[2:].strip()[:160] for line in message.splitlines() if line.startswith("- ")][:6]


# ---- going in by itself
def sightings(found, board_now=None):
    """When this laptop first saw each tag at its commit, by its own clock and by the board's: {version: {"commit", "at", "board"}}.
    Never the date inside a tag. A moved tag or a time in the future starts again, and a tag that is gone is forgotten."""
    was, now, seen = read(CONF / "update-seen.json", {}) or {}, time.time(), {}
    for version, (obj, commit) in found.items():
        if obj == commit:  # a lightweight tag never goes in by itself
            continue
        x = was.get(version) or {}
        if x.get("commit") != commit or not isinstance(x.get("at"), (int, float)) or x["at"] > now:
            x = {"commit": commit, "at": now, "board": None}
        if board_now and (not isinstance(x.get("board"), (int, float)) or x["board"] > board_now):
            x = {**x, "board": board_now}
        seen[version] = x
    if seen != was:
        put(CONF / "update-seen.json", json.dumps(seen).encode())
    return seen


def fitting(root, board_now=None):
    """[(version, commit)], highest first, of what may go in by itself once it is a day old: an annotated tag higher than what is here,
    on origin's main, stopped by no newer tag, and not tried here before without success. Takes note of what it sees."""
    have, found = num(version_of(root)), tags(root)
    sightings(found, board_now)
    newer = sorted((v for v, (obj, commit) in found.items() if num(v) > have and obj != commit), key=num, reverse=True)
    if not newer:
        return []
    git(root, "fetch", "--quiet", "--no-tags", "origin", "refs/heads/main", limit=300)  # its objects only: no branch, no checkout
    main = git(root, "rev-parse", "FETCH_HEAD")
    git(root, "fetch", "--quiet", "--no-tags", "origin", *[f"refs/tags/v{v}" for v in newer], limit=300)
    failed, stopped, fit = read(CONF / "update-tried.json", []) or [], set(), []
    for version in newer:  # from the highest down, so a tag is stopped only by a newer one
        obj, commit = found[version]
        on_main = git(root, "merge-base", "--is-ancestor", commit, main, ok=(0, 1, 128)) == 0  # 128: not even fetched with main
        if on_main and num(version) not in stopped and [version, commit] not in failed:
            fit.append((version, commit))
        for line in STOPS.findall(git(root, "cat-file", "tag", obj).partition("\n\n")[2]):
            stopped.update(num(v) for v in VERSION.findall(line))
    return fit


def ripe(fit, board_now=None):
    """The first of "fit" that was first seen a day ago or more: by this laptop's clock, and by the board's when that is given."""
    seen, now = read(CONF / "update-seen.json", {}) or {}, time.time()
    for version, commit in fit:
        x = seen.get(version) or {}
        if x.get("commit") != commit or now - x.get("at", now) < DAY:
            continue
        if board_now is None or board_now - (x.get("board") or board_now) >= DAY:
            return version, commit
    return None


def may(answer):
    """The board's clock in seconds when its answer is a clear yes, else None."""
    if isinstance(answer, dict) and answer.get("auto") is True and isinstance(answer.get("now"), (int, float)):
        return answer["now"] / 1000
    return None


def tried(version, commit):
    """It did not work here: it is not tried again by itself."""
    put(CONF / "update-tried.json", json.dumps([*(read(CONF / "update-tried.json", []) or [])[-50:], [version, commit]]).encode())


def went_note(version, news, url):
    """The line in Chat after a version went in by itself: 200 characters at most, as they show."""
    said = f"Version {version} went in by itself."
    news = " ".join(" ".join(re.sub(r"https?://\S+|www\.\S+|[\[\]()`*]", "", x) for x in news).split())
    link = url.startswith("https://")  # Chat shows no other link
    room = 200 - (len(" See all") if link else 0)
    if news:
        said = f"{said} New: {news}"
        said = said if len(said) <= room else said[:room - 3].rstrip() + "..."
    return said + (f" [See all]({url}/version)" if link else "")


class Quiet:
    """QUIET seconds in a row with nothing running, told by whoever looks. A long pause between two looks starts them again."""

    def __init__(self, clock=time.time):
        self.clock, self.since, self.seen = clock, None, None

    def stir(self):
        self.since = None

    def tick(self, running):
        now = self.clock()
        if running or self.seen is None or not 0 <= now - self.seen <= GAP:
            self.since = None
        self.seen = now
        if running:
            return False
        if self.since is None:
            self.since = now
        return now - self.since >= QUIET


def look(root):
    """{"new", "blocked"}, or None when it cannot be told: not a git copy, no origin, no network."""
    try:
        if not (Path(root) / ".git").exists():
            return None
        have, found, none = version_of(root), tags(root), {"new": None, "blocked": None}
        high = max(found, key=num, default=None)
        if not high or num(high) <= num(have):
            return none
        obj, commit = found[high]
        fetch(root, high)
        if inside(root, commit, "HEAD"):  # your own copy is ahead of the tag
            return none
        changes = git(root, "log", "--format=%s", "--max-count=20", f"HEAD..{commit}").splitlines()
        return {"new": {"version": high, "commit": commit, "notes": notes(root, obj), "changes": [c[:160] for c in changes]}, "blocked": blocked(root, commit)}
    except (OSError, ValueError, KeyError, Failed):
        return None


def once(root):
    """The look without the assistant. Says what it found to your board; without a network it is tried again in an hour."""
    conf, have = read(CONF / "config.json", {}) or {}, version_of(root)
    off = conf.get("updates") is False
    found = {"new": None, "blocked": None} if off else look(root)
    if found is None:
        late = time.time() - AGAIN + 3600
        os.utime(CONF / "update-look", (late, late))
        found = {}
    elif found["new"] and (found["blocked"] or {}).get("why") != "changed":
        found["blocked"] = {"why": "chat", "line": by_hand(root)}
    url, key = os.environ.get("REVIEW_BOARD_URL") or conf["url"], (CONF / "publish.key").read_text().strip()
    mode = {"mode": "chat"} if "new" in found and not off else {}  # nothing goes in by itself without the assistant
    urllib.request.urlopen(urllib.request.Request(url + "/api/version", json.dumps({"have": have, "off": off, **found, **mode}).encode(), method="PUT", headers={
        "Authorization": "Bearer " + key, "Content-Type": "application/json", "User-Agent": "tasks-board-updates"}), timeout=12).read()


def busy():
    """Is an install running?"""
    try:
        with open(CONF / "update.lock") as f:
            fcntl.flock(f, fcntl.LOCK_SH | fcntl.LOCK_NB)
        return False
    except FileNotFoundError:
        return False
    except OSError:
        return True


def wanted(press, done):
    """A press to act on: not the one already taken, not older than ten minutes, and nothing strange in it."""
    return bool(press) and press.get("id") != done and 0 <= press.get("age", PRESS) < PRESS and bool(
        VERSION.fullmatch(str(press.get("version"))) and COMMIT.fullmatch(str(press.get("commit"))))


def start(root, version, commit, auto=False):
    """In a session of its own, so that the restart of the assistant does not take it along."""
    CONF.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(Path(root) / "agent/updates.py", CONF / "updates.py")
    # A systemd service takes all its processes with it when it restarts, so the install gets a scope of its own.
    apart = ["systemd-run", "--user", "--scope", "--quiet", "--collect"] if UNIT.exists() and os.environ.get("INVOCATION_ID") and shutil.which("systemd-run") else []
    p = subprocess.Popen([*apart, sys.executable, "-I", "-B", str(CONF / "updates.py"), "--install", version, commit, *(["--auto"] if auto else [])], cwd=root, stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    end = time.time() + 10
    while not busy() and p.poll() is None and time.time() < end:
        time.sleep(.05)
    return p


class Looker:
    """The assistant's part. tick() looks once a day and tells the board when what it has to say changed.
    "auto": "on" when new versions go in by themselves, "ask" when the settings say not to. pick() is for a quiet moment."""

    def __init__(self, root, on=True, auto=None):
        self.root, self.on, self.due, self.found, self.sent = Path(root), on, time.time() + FIRST, {}, None
        # An assistant that setup.py did not start can never install, so nothing is promised there: no notice and no switch.
        self.auto, self.fit, self.wait, self.picked, self.lock = auto if started(root) else None, [], 0, None, threading.Lock()
        try:
            self.have = version_of(root)  # as it was at the start: after a move forward this program is still the old one
        except (OSError, ValueError, KeyError, TypeError):
            self.have = None

    def again(self):
        self.due = 0

    def tick(self, call):
        if not self.have:
            return
        back = None if busy() else read(CONF / "update-back.json")  # an install was cut off halfway, say by a restart of the laptop
        if back and back.get("commit"):
            tried(back["to"], back["commit"])  # before any look, so that it is not picked again
        if self.on and time.time() >= self.due and not busy():
            self.due = time.time() + DAY
            found = look(self.root)
            if found is not None:
                self.found = found
                if found["new"]:
                    self.offer()
                if self.auto == "on":
                    self.fit = self.fitting(call)
        say = {"have": self.have, "off": not self.on, **(self.found if self.on else {"new": None, "blocked": None}), **({"mode": self.auto} if self.auto and self.on else {})}
        if back:
            say["state"] = {"stuck": "The update was cut off before it was done.", "lines": lines(self.root, back["old"]), "to": back["to"], "from": back["from"]}
        if say != self.sent:
            call("PUT", "/api/version", say)
            self.sent = say
            if back:  # said once: the lines on the page are all that is needed from here
                (CONF / "update-back.json").unlink(missing_ok=True)

    def offer(self):
        """An install takes only what was offered here: the newest, for the button, and the one picked to go in by itself."""
        new = (self.found or {}).get("new")
        with self.lock:
            kept = read(CONF / "update-offer.json", {}) or {}
            data = {k: (new or kept)[k] for k in ("version", "commit") if k in (new or kept)}
            if self.picked:
                data["auto"] = dict(zip(("version", "commit"), self.picked))
            put(CONF / "update-offer.json", json.dumps(data).encode())

    def fitting(self, call):
        try:
            now = call("GET", "/api/version?auto=1")["now"] / 1000
        except (OSError, ValueError, KeyError, TypeError, http.client.HTTPException):
            now = None  # the board's clock is taken note of at a later look
        try:
            return fitting(self.root, now)
        except (OSError, ValueError, KeyError, Failed):
            return self.fit  # what was known stays; the install looks at all of it again

    def ripe(self):
        """Cheap, from what is known already: is something a day old, and no try just made?"""
        return self.auto == "on" and self.on and time.time() >= self.wait and bool(ripe(self.fit))

    def pick(self, call):
        """(version, commit) to start now, or None. The board is asked, and the install looks at all of it again."""
        self.wait = time.time() + AGAIN_NO
        try:
            now = may(call("GET", "/api/version?auto=1"))
            if not now:
                return None
            sightings(tags(self.root), now)
            target = ripe(self.fit, now)
            if not target or blocked(self.root, target[1]):
                return None
        except (OSError, ValueError, KeyError, Failed, http.client.HTTPException):
            return None
        # A server that asks for a password is said once; after that it is enough to look once a day.
        self.wait, self.picked = time.time() + (DAY if (CONF / "update-password").exists() else RETRY), target
        self.offer()
        return target


def lines(root, old):
    server = (read(CONF / "config.json", {}) or {}).get("where") == "server"
    return [f"cd {folder(root)}", f"git reset --keep {old[:12]}", *(["bin/server update"] if server else []), "python3 setup.py"]


class Install:
    def __init__(self, root, version, commit, auto=False):
        self.root, self.to, self.commit, self.auto, self.news = Path(root), version, commit, auto, []
        self.conf = read(CONF / "config.json", {}) or {}
        self.base = (os.environ.get("REVIEW_BOARD_URL") or self.conf.get("url") or "").rstrip("/")
        self.key = (CONF / "publish.key").read_text().strip()
        self.server, self.have = self.conf.get("where") == "server", version_of(root)
        # The filter of the board, and what follows a hit: it knows a key by its start. Read before the code moves.
        self.secret = re.compile("(?:" + json.loads((self.root / "src/learn.json").read_text())["secret"] + r")\S*", re.I)
        keys = [(CONF / n).read_text().strip() for n in ("view.key", "publish.key") if (CONF / n).exists()]
        self.hidden = [k for k in [*keys, (read(CONF / "vapid.json", {}) or {}).get("d", "")] if k]
        self.old = self.branch = ""
        self.touched, self.lock_changed = False, False

    def api(self, method, path, data=None):
        q = urllib.request.Request(self.base + path, None if data is None else json.dumps(data).encode(), method=method,
                                   headers={"Authorization": "Bearer " + self.key, "Content-Type": "application/json", "User-Agent": "tasks-agent"})
        with urllib.request.urlopen(q, timeout=20) as r:
            return json.loads(r.read() or b"null")

    def send(self, method, path, data, tries=3):
        for n in range(tries):
            try:
                return self.api(method, path, data)
            except (OSError, ValueError):
                time.sleep(min(30, 2 ** n) if n < tries - 1 else 0)

    def report(self, state, tries=3, **more):
        self.send("PUT", "/api/version", {"state": state and {**state, "to": self.to, "from": self.have}, **more}, tries)

    def step(self, n):
        self.report({"step": n, "of": 5})

    def clean(self, text):
        """The last line of what a command said, with keys hidden, at most 200 characters."""
        text = re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", str(text))
        for key in self.hidden:  # before cutting into lines: nothing of a key may remain
            text = text.replace(key, "[hidden]")
        last = next((x.strip() for x in reversed(text.splitlines()) if x.strip()), "It did not say why.")
        last = self.secret.sub("[hidden]", last)
        last = re.sub(r"(/login/|/start/)\S+", r"\1[hidden]", last).replace(str(H), "~")
        return last[:200]

    def do(self, what, cmd):
        code, out, err = run(cmd, self.root, STEP)
        if code:
            raise Failed(f"{what}: {self.clean(out + chr(10) + err)}")

    def checks(self):
        """Everything is looked at again, before anything is touched."""
        if self.auto:  # the settings as they are now, not as the assistant read them at its start
            if self.conf.get("chat") is False or self.conf.get("updates", True) is not True or (CONF / "update-back.json").exists():
                raise Refused("The settings on this laptop do not let it. Nothing was done.")
        offer = read(CONF / "update-offer.json", {}) or {}
        offered = [offer.get("auto") or {}] if self.auto else [offer, offer.get("auto") or {}]
        if (self.to, self.commit) not in [(x.get("version"), x.get("commit")) for x in offered] or num(self.to) <= num(self.have):
            raise Refused("This is not the version this laptop offered. Nothing was done.")
        try:
            found = tags(self.root)
        except Failed:
            raise Refused("GitHub could not be reached. Nothing was done.")
        if found.get(self.to, (None, None))[1] != self.commit:
            raise Refused("This version was changed on GitHub since you looked. Nothing was done.")
        fetch(self.root, self.to)
        if self.auto:
            now = self.yes()
            if ripe(fitting(self.root, now), now) != (self.to, self.commit):
                raise Refused("This version may not go in by itself now. Nothing was done.")
            self.news = notes(self.root, found[self.to][0])
        why = blocked(self.root, self.commit)
        if why:
            raise Refused(("Your copy has changes of its own." if why["why"] == "changed" else "Chat on this laptop was not started by setup.py.") + " Nothing was done.")
        if self.server:  # bin/server update asks for the sudo password, and here nobody can type it
            host, key = str(self.conf.get("ssh", "")), self.conf.get("ssh_key")
            if not host or host.startswith("-") or run(["ssh", "-o", "BatchMode=yes", *(["-i", key] if key else []), host, "sudo -n true"], self.root, 60)[0]:
                raise Password(f"Your server asks for a password, so this cannot run by itself. Nothing was done. Type: {by_hand(self.root)}")
            (CONF / "update-password").unlink(missing_ok=True)
        if self.auto:
            self.yes()  # asked again last: the switch may have been pressed meanwhile

    def yes(self):
        now = may(self.api("GET", "/api/version?auto=1"))
        if not now:
            raise Refused("The board did not say yes. Nothing was done.")
        return now

    def save_way_back(self):
        old = git(self.root, "rev-parse", "HEAD")
        self.branch = git(self.root, "rev-parse", "--abbrev-ref", "HEAD")
        self.saved = CONF / "update-back"
        self.saved.mkdir(mode=0o700, exist_ok=True)
        self.service = service()
        for path in (CONF / "config.json", self.service):
            put(self.saved / path.name, path.read_bytes())
        put(CONF / "update-back.json", json.dumps({"old": old, "to": self.to, "from": self.have, "commit": self.commit}).encode())
        self.old = old  # from here on there is a way back

    def board(self):
        if self.lock_changed and not self.server:  # setup.py installs only when nothing is there
            self.do("Installing what the board needs", ["npm", "ci", "--silent"])
        if self.server:
            self.do("Updating the board", [sys.executable, "bin/server", "update"])
        else:
            self.do("Updating the board", [sys.executable, "setup.py"])

    def chat(self):
        self.do("Restarting Chat", [sys.executable, "setup.py", "--no-deploy", self.conf["url"]])

    def check(self, since):
        end, got = time.time() + CHECK, {}
        while True:
            try:
                asked = time.time()  # before the request, so that a slow answer never makes an old check-in look new
                got = self.api("GET", "/api/version")
                if got["board"] == self.to and got["have"] == self.to and got["ago"] is not None and got["ago"] / 1000 <= asked - since:
                    return
            except (OSError, ValueError, KeyError, TypeError):
                got = {}
            if time.time() >= end:
                break
            time.sleep(min(3, CHECK / 10))
        raise Failed("The board did not answer with the new version." if got.get("board") != self.to else "Chat did not start again with the new version.")

    def forward(self):
        self.step(2)
        self.save_way_back()
        self.step(3)
        self.lock_changed = git(self.root, "diff", "--quiet", self.old, self.commit, "--", "package-lock.json", ok=(0, 1)) == 1
        try:
            git(self.root, *(["checkout", "--quiet", "--detach"] if self.branch == "HEAD" else ["merge", "--quiet", "--ff-only"]), self.commit, limit=STEP)
            if version_of(self.root) != self.to:
                raise Failed("package.json does not say this version.")
        except Failed as e:
            raise Failed(f"Moving your copy forward: {self.clean(e)}")
        self.touched = True
        self.board()
        self.step(4)
        since = time.time()
        self.chat()
        self.step(5)
        self.check(since)

    def restore(self):
        put(CONF / "config.json", (self.saved / "config.json").read_bytes())

    def back(self, why):
        """True when everything is as it was."""
        try:
            tried(self.to, self.commit)
        except OSError:
            pass
        try:
            if self.old:
                git(self.root, "reset", "--quiet", "--keep", self.old, limit=STEP)  # never --hard
                self.restore()
                if self.touched:
                    try:
                        self.board()
                        self.chat()
                    finally:
                        self.restore()
        except (OSError, ValueError, KeyError, Failed) as e:
            try:
                if not self.service.exists():
                    put(self.service, (self.saved / self.service.name).read_bytes())
            except OSError:
                pass
            self.report({"stuck": why[:200], "lines": lines(self.root, self.old or "HEAD")}, tries=8)
            return False
        self.report({"back": why[:200]}, tries=8)
        return True

    def all(self):
        try:
            if not self.auto:  # nobody pressed anything for one that goes by itself: the page hears of it when it starts
                self.step(1)
            self.checks()
        except (Refused, Failed, OSError, ValueError, KeyError, http.client.HTTPException) as e:
            why = str(e) if isinstance(e, Refused) else f"Getting the version: {self.clean(e)} Nothing was done."
            if not self.auto:
                return self.report({"refused": why[:300]}, tries=8, **(look(self.root) or {}))
            if isinstance(e, Password) and not (CONF / "update-password").exists():  # said once, then it waits for a press
                put(CONF / "update-password", b"")
                self.report({"refused": why[:300]}, tries=8)
                self.send("POST", "/api/messages", {"text": f"Version {self.to} did not go in by itself. {why}", "upto": 0}, tries=8)
            return
        try:
            if self.auto:
                self.step(1)
            self.forward()
        except Exception as e:  # whatever it was, go back
            why = str(e) if isinstance(e, Failed) else f"Something broke: {type(e).__name__}."
            again = " It is not tried again by itself." if self.auto else ""
            said = (f"Version {self.to} did not work, you are back on {self.have}.{again}" if self.back(why)
                    else f"Version {self.to} did not work, and going back failed too. The Version page says what to type.")
        else:
            self.report(None, tries=8, have=self.to, new=None, blocked=None, **({"went": {"version": self.to, "notes": self.news}} if self.auto else {}))
            said = went_note(self.to, self.news, self.base) if self.auto else f"Version {self.to} is running."
        (CONF / "update-back.json").unlink(missing_ok=True)
        shutil.rmtree(CONF / "update-back", ignore_errors=True)
        self.send("POST", "/api/messages", {"text": said, "upto": 0}, tries=8)


def install(version, commit, auto=False):
    if not VERSION.fullmatch(version) or not COMMIT.fullmatch(commit):
        sys.exit("Usage: updates.py --install VERSION COMMIT [--auto]")
    with open(CONF / "update.lock", "a") as lock:  # one at a time
        for n in range(20):  # busy() holds it for a blink
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                if n == 19:
                    sys.exit("An update is running already.")
                time.sleep(.1)
        Install(Path.cwd().resolve(), version, commit, auto).all()


if __name__ == "__main__":
    if sys.argv[1:2] == ["--install"] and (len(sys.argv) == 4 or sys.argv[4:] == ["--auto"]):
        install(sys.argv[2], sys.argv[3], len(sys.argv) == 5)
    elif sys.argv[1:] == ["--look"]:
        try:
            once(Path(__file__).resolve().parent.parent)
        except (OSError, ValueError, KeyError):
            pass  # tomorrow again
    else:
        sys.exit("Usage: updates.py --look, or updates.py --install VERSION COMMIT [--auto]")
