#!/usr/bin/env python3
"""Versions and updates. The assistant looks once a day for a newer tag (Looker). With Chat off there is no assistant: then the use of Claude
starts the look, once a day (look_daily in bin/board.py): updates.py --look. The install is a program of its own, a copy of this
file in the settings folder, because it restarts the assistant: updates.py --install VERSION COMMIT, run in the folder of the code.
It never installs by itself and sends nothing about you or your board to GitHub. It imports nothing of the assistant.
Nothing a command prints is shown or logged: one filtered line of it goes to your board when a step fails."""
import fcntl, json, os, plistlib, re, shlex, shutil, signal, subprocess, sys, time, urllib.request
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


class Refused(Exception):
    """Nothing was touched."""


class Failed(Exception):
    pass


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
    urllib.request.urlopen(urllib.request.Request(url + "/api/version", json.dumps({"have": have, "off": off, **found}).encode(), method="PUT", headers={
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


def start(root, version, commit):
    """In a session of its own, so that the restart of the assistant does not take it along."""
    CONF.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(Path(root) / "agent/updates.py", CONF / "updates.py")
    # A systemd service takes all its processes with it when it restarts, so the install gets a scope of its own.
    apart = ["systemd-run", "--user", "--scope", "--quiet", "--collect"] if UNIT.exists() and os.environ.get("INVOCATION_ID") and shutil.which("systemd-run") else []
    p = subprocess.Popen([*apart, sys.executable, "-I", "-B", str(CONF / "updates.py"), "--install", version, commit], cwd=root, stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    end = time.time() + 10
    while not busy() and p.poll() is None and time.time() < end:
        time.sleep(.05)
    return p


class Looker:
    """The assistant's part. tick() looks once a day and tells the board when what it has to say changed."""

    def __init__(self, root, on=True):
        self.root, self.on, self.due, self.found, self.sent = Path(root), on, time.time() + FIRST, {}, None
        try:
            self.have = version_of(root)  # as it was at the start: after a move forward this program is still the old one
        except (OSError, ValueError, KeyError, TypeError):
            self.have = None

    def again(self):
        self.due = 0

    def tick(self, call):
        if not self.have:
            return
        if self.on and time.time() >= self.due and not busy():
            self.due = time.time() + DAY
            found = look(self.root)
            if found is not None:
                self.found = found
                if found["new"]:  # an install takes only what was offered here
                    put(CONF / "update-offer.json", json.dumps({k: found["new"][k] for k in ("version", "commit")}).encode())
        say = {"have": self.have, "off": not self.on, **(self.found if self.on else {"new": None, "blocked": None})}
        back = None if busy() else read(CONF / "update-back.json")
        if back:  # an install was cut off halfway, say by a restart of the laptop
            say["state"] = {"stuck": "The update was cut off before it was done.", "lines": lines(self.root, back["old"]), "to": back["to"], "from": back["from"]}
        if say != self.sent:
            call("PUT", "/api/version", say)
            self.sent = say
            if back:  # said once: the lines on the page are all that is needed from here
                (CONF / "update-back.json").unlink(missing_ok=True)


def lines(root, old):
    server = (read(CONF / "config.json", {}) or {}).get("where") == "server"
    return [f"cd {folder(root)}", f"git reset --keep {old[:12]}", *(["bin/server update"] if server else []), "python3 setup.py"]


class Install:
    def __init__(self, root, version, commit):
        self.root, self.to, self.commit = Path(root), version, commit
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
        offer = read(CONF / "update-offer.json", {}) or {}
        if (offer.get("version"), offer.get("commit")) != (self.to, self.commit) or num(self.to) <= num(self.have):
            raise Refused("This is not the version this laptop offered. Nothing was done.")
        try:
            found = tags(self.root)
        except Failed:
            raise Refused("GitHub could not be reached. Nothing was done.")
        if found.get(self.to, (None, None))[1] != self.commit:
            raise Refused("This version was changed on GitHub since you looked. Nothing was done.")
        fetch(self.root, self.to)
        why = blocked(self.root, self.commit)
        if why:
            raise Refused(("Your copy has changes of its own." if why["why"] == "changed" else "Chat on this laptop was not started by setup.py.") + " Nothing was done.")
        if self.server:  # bin/server update asks for the sudo password, and here nobody can type it
            host, key = str(self.conf.get("ssh", "")), self.conf.get("ssh_key")
            if not host or host.startswith("-") or run(["ssh", "-o", "BatchMode=yes", *(["-i", key] if key else []), host, "sudo -n true"], self.root, 60)[0]:
                raise Refused(f"Your server asks for a password, so this cannot run by itself. Nothing was done. Type: {by_hand(self.root)}")

    def save_way_back(self):
        old = git(self.root, "rev-parse", "HEAD")
        self.branch = git(self.root, "rev-parse", "--abbrev-ref", "HEAD")
        self.saved = CONF / "update-back"
        self.saved.mkdir(mode=0o700, exist_ok=True)
        self.service = service()
        for path in (CONF / "config.json", self.service):
            put(self.saved / path.name, path.read_bytes())
        put(CONF / "update-back.json", json.dumps({"old": old, "to": self.to, "from": self.have}).encode())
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
            self.step(1)
            self.checks()
        except (Refused, Failed, OSError, ValueError, KeyError) as e:
            why = str(e) if isinstance(e, Refused) else f"Getting the version: {self.clean(e)} Nothing was done."
            return self.report({"refused": why[:300]}, tries=8, **(look(self.root) or {}))
        try:
            self.forward()
        except Exception as e:  # whatever it was, go back
            why = str(e) if isinstance(e, Failed) else f"Something broke: {type(e).__name__}."
            said = (f"Version {self.to} did not work, you are back on {self.have}." if self.back(why)
                    else f"Version {self.to} did not work, and going back failed too. The Version page says what to type.")
        else:
            self.report(None, tries=8, have=self.to, new=None, blocked=None)
            said = f"Version {self.to} is running."
        (CONF / "update-back.json").unlink(missing_ok=True)
        shutil.rmtree(CONF / "update-back", ignore_errors=True)
        self.send("POST", "/api/messages", {"text": said, "upto": 0}, tries=8)


def install(version, commit):
    if not VERSION.fullmatch(version) or not COMMIT.fullmatch(commit):
        sys.exit("Usage: updates.py --install VERSION COMMIT")
    with open(CONF / "update.lock", "a") as lock:  # one at a time
        for n in range(20):  # busy() holds it for a blink
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                if n == 19:
                    sys.exit("An update is running already.")
                time.sleep(.1)
        Install(Path.cwd().resolve(), version, commit).all()


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "--install":
        install(sys.argv[2], sys.argv[3])
    elif sys.argv[1:] == ["--look"]:
        try:
            once(Path(__file__).resolve().parent.parent)
        except (OSError, ValueError, KeyError):
            pass  # tomorrow again
    else:
        sys.exit("Usage: updates.py --look, or updates.py --install VERSION COMMIT")
