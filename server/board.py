#!/usr/bin/env python3
"""Copies, restores and changes a board server. Runs there through sudo; the daily copy runs as the service user."""
import argparse, contextlib, http.client, os, pwd, re, shutil, sqlite3, subprocess, sys, tempfile, time, urllib.request
from pathlib import Path

ROOT = Path("/opt/tasks-board")
DATA = Path("/var/lib/tasks-board")
COPIES = Path("/var/backups/tasks-board")
BEFORE = COPIES / "before"  # safety copies, kept apart so they never push out the daily ones
ENV = Path("/etc/tasks-board/env")
CURRENT, PREVIOUS, RELEASES = ROOT / "current", ROOT / "previous", ROOT / "releases"
USER = "tasks-board"
CODE = ("src", "public", "server", "wrangler.jsonc", "package.json", "package-lock.json")


@contextlib.contextmanager
def as_user():
    """Files in the service user's folders are made as that user, so it owns them and root follows none of its links."""
    if os.geteuid(): yield; return
    u = pwd.getpwnam(USER); os.setegid(u.pw_gid); os.seteuid(u.pw_uid)
    try: yield
    finally: os.seteuid(0); os.setegid(0)


def database():
    found = [p for p in DATA.glob("v3/do/*/*.sqlite") if p.name != "metadata.sqlite"]
    if len(found) > 1: sys.exit("tasks-board: more than one database was found")
    return found[0] if found else None


def sound(path):
    try:
        with contextlib.closing(sqlite3.connect(path)) as c:
            return c.execute("PRAGMA integrity_check").fetchone()[0] == "ok" and bool(c.execute("SELECT 1 FROM sqlite_master WHERE name = 'items'").fetchone())
    except sqlite3.DatabaseError: return False


def copy_to(folder=COPIES, keep=7):
    source = database()
    if not source:
        print("No database yet: nobody has opened the board, so there is nothing to copy."); return None
    with as_user():
        stamp = time.strftime("%Y-%m-%d-%H%M%S"); out = folder / f"{stamp}.sqlite"; n = 1
        while out.exists(): n += 1; out = folder / f"{stamp}_{n}.sqlite"
        part = out.with_suffix(".part"); part.touch(mode=0o600)
        with contextlib.closing(sqlite3.connect(source)) as a, contextlib.closing(sqlite3.connect(part)) as b:
            a.backup(b); b.execute("PRAGMA journal_mode=DELETE")  # one file, with nothing beside it
        if not sound(part): part.unlink(); sys.exit("tasks-board: the copy failed the integrity check")
        os.replace(part, out)
        for old in sorted(folder.glob("*.sqlite"), reverse=True)[keep:]: old.unlink()
    print("copied to", out)
    return out


def service(action): subprocess.run(["systemctl", action, "tasks-board.service"], check=True)


def setting(name):
    return next((line.split("=", 1)[1] for line in ENV.read_text().splitlines() if line.startswith(name + "=")), "")


def healthy():
    """Waits up to a minute for the sign-in page (or the redirect of a moved board)."""
    want, end = 302 if setting("MOVED_TO") else 401, time.time() + 60
    while time.time() < end:
        try:
            c = http.client.HTTPConnection("127.0.0.1", 8799, timeout=5); c.request("GET", "/")
            if c.getresponse().status == want: return True
        except (OSError, http.client.HTTPException): pass
        time.sleep(1)
    subprocess.run(["journalctl", "-u", "tasks-board.service", "-n", "20", "--no-pager"])
    return False


def find(which):
    if which == "latest":
        found = sorted(COPIES.glob("*.sqlite")) or sorted(BEFORE.glob("*.sqlite"))
        return found[-1] if found else sys.exit("tasks-board: there is no copy yet")
    if which.startswith("/"): found = [Path(which)]
    else: found = [f / which for f in (COPIES, BEFORE)] if re.fullmatch(r"\w[\w.-]*", which) else []
    return next((p for p in found if p.is_file() and not p.is_symlink()), None) or sys.exit("tasks-board: no such copy")


def wake():
    """The database appears with the first request that carries a key, so make one."""
    key = re.search(r"^VIEW_KEY='(.*)'$", Path("/etc/tasks-board/keys").read_text(), re.M).group(1)
    urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:8799/move/info", headers={"Authorization": "Bearer " + key}), timeout=30).close()
    return database()


def put(data, target):
    service("stop")
    safety = copy_to(BEFORE, 3)
    with as_user():
        for extra in ("-wal", "-shm"): Path(str(target) + extra).unlink(missing_ok=True)
        os.replace(data, target)
    service("start")
    return safety


def restore(which):
    source = find(which)
    body = source.read_bytes()  # read first: the safety copy may push this one out
    staged = DATA / "restore.sqlite"
    with as_user():
        staged.unlink(missing_ok=True); staged.touch(mode=0o600); staged.write_bytes(body)
        if not sound(staged): staged.unlink(); sys.exit(f"tasks-board: {source.name} is not a sound board database. Nothing was changed.")
    target = database() or wake()
    safety = put(staged, target)
    if not healthy():
        with as_user(): staged.write_bytes(safety.read_bytes()); os.chmod(staged, 0o600)
        put(staged, target); healthy()
        sys.exit("tasks-board: the board did not start with that copy, so the one from before is back")
    print("Restored", source.name)


def npm_ci(release):
    """npm runs as the service user in a folder it owns; the result then goes to root."""
    build = Path(tempfile.mkdtemp(prefix="build-", dir=ROOT))
    try:
        for name in ("package.json", "package-lock.json"): shutil.copy(release / name, build / name)
        subprocess.run(["chown", "-R", f"{USER}:{USER}", str(build)], check=True)
        subprocess.run(["runuser", "-u", USER, "--", "env", f"HOME={build}", f"PATH={ROOT}/node/bin:/usr/bin:/bin",
                        "npm", "ci", "--silent", "--ignore-scripts", "--no-audit", "--no-fund"], cwd=build, check=True)
        subprocess.run(["chown", "-R", "root:root", str(build / "node_modules")], check=True)
        os.rename(build / "node_modules", release / "node_modules")
    finally: shutil.rmtree(build, ignore_errors=True)


def prepare(commit, source):
    """releases/COMMIT appears complete or not at all."""
    new, part = RELEASES / commit, RELEASES / (commit + ".part")
    if CURRENT.exists() and CURRENT.resolve() == new: return
    shutil.rmtree(part, ignore_errors=True); part.mkdir()
    for name in CODE:
        p = Path(source) / name
        if p.is_dir(): shutil.copytree(p, part / name, ignore=shutil.ignore_patterns("__pycache__"))
        else: shutil.copy(p, part / name)
    lock = CURRENT / "package-lock.json"
    if lock.exists() and lock.read_bytes() == (part / "package-lock.json").read_bytes():
        shutil.copytree(CURRENT / "node_modules", part / "node_modules", symlinks=True)
    else: npm_ci(part)
    (part / ".wrangler").mkdir(exist_ok=True)  # the unit mounts a writable folder here
    subprocess.run(["chmod", "-R", "u=rwX,go=rX", str(part)], check=True)
    shutil.rmtree(new, ignore_errors=True); os.rename(part, new)


def link(release):
    tmp = ROOT / "current.new"; tmp.unlink(missing_ok=True); tmp.symlink_to(release); os.replace(tmp, CURRENT)


def previous():
    name = PREVIOUS.read_text().strip() if PREVIOUS.exists() else ""
    return RELEASES / name if name and (RELEASES / name).is_dir() else None


def switch(commit):
    new = RELEASES / commit
    if not new.is_dir(): sys.exit("tasks-board: release was not unpacked")
    old = CURRENT.resolve() if CURRENT.exists() else None
    link(new); service("restart")
    if healthy():
        if old and old != new: PREVIOUS.write_text(old.name + "\n")
        os.utime(new); trim()
        return
    if not old or old == new: sys.exit("tasks-board: the board did not answer. The log is above.")
    link(old); service("restart"); healthy()
    if new != previous(): shutil.rmtree(new)
    sys.exit(f"tasks-board: the new version did not start, so the board went back to {old.name}")


def trim():
    """Keeps the newest 3 releases, and always the current and the previous one."""
    keep = {CURRENT.resolve(), previous()} - {None}
    for p in sorted((p for p in RELEASES.iterdir() if p not in keep), key=lambda p: p.stat().st_mtime, reverse=True):
        if len(keep) < 3: keep.add(p)
        else: shutil.rmtree(p)


def update(commit, source):
    if CURRENT.resolve().name == commit: print("Already on this version"); return
    if source: prepare(commit, source)
    copy_to(BEFORE, 3); switch(commit)
    print("Now on version", commit)


def back():
    old = previous()
    if not old or old == CURRENT.resolve(): sys.exit("tasks-board: there is no earlier release")
    copy_to(BEFORE, 3); switch(old.name)
    print("Now on version", old.name)


def moved(url):
    if not re.fullmatch(r"(https://[A-Za-z0-9.-]+(:\d+)?)?", url): sys.exit("tasks-board: that is not an address")
    lines = [line for line in ENV.read_text().splitlines() if not line.startswith("MOVED_TO=")]
    ENV.write_text("\n".join(lines + ([f"MOVED_TO={url}"] if url else [])) + "\n")
    service("restart")
    if not healthy(): sys.exit("tasks-board: the board did not answer. The log is above.")
    print("This board now sends people to", url) if url else print("This board answers again")


def shown(unit, prop):
    return subprocess.run(["systemctl", "show", "-p", prop, "--value", unit], capture_output=True, text=True).stdout.strip()


def status():
    memory = shown("tasks-board.service", "MemoryCurrent")
    last = max(COPIES.glob("*.sqlite"), default=None)
    print("running  ", shown("tasks-board.service", "ActiveState"))
    print("version  ", CURRENT.resolve().name)
    print("memory   ", f"{int(memory) / 2**20:.0f} MB" if memory.isdigit() else "unknown")
    print("disk free", f"{shutil.disk_usage(DATA).free / 1e9:.1f} GB")
    print("last copy", last.name if last else "none")
    print("restarts ", shown("tasks-board.service", "NRestarts"))


def main():
    p = argparse.ArgumentParser(); s = p.add_subparsers(dest="cmd", required=True)
    s.add_parser("backup").add_argument("--give", help="also leave the copy in this folder, for the person who ran sudo")
    s.add_parser("restore").add_argument("file")
    u = s.add_parser("update"); u.add_argument("commit"); u.add_argument("--from", dest="source")
    r = s.add_parser("prepare"); r.add_argument("commit"); r.add_argument("source")
    s.add_parser("switch").add_argument("commit"); s.add_parser("moved").add_argument("url")
    for name in ("back", "status", "copies"): s.add_parser(name)
    a = p.parse_args()
    if getattr(a, "commit", None) and not re.fullmatch(r"\w[\w-]*", a.commit): sys.exit("tasks-board: bad version name")
    if a.cmd == "backup":
        out = copy_to()
        if out and a.give:
            folder, owner = Path(a.give), (int(os.environ["SUDO_UID"]), int(os.environ["SUDO_GID"]))
            shutil.copyfile(out, folder / "copy.sqlite"); (folder / "name").write_text(out.name)
            for f in (folder / "copy.sqlite", folder / "name"): os.chown(f, *owner); os.chmod(f, 0o600)
    elif a.cmd == "restore": restore(a.file)
    elif a.cmd == "update": update(a.commit, a.source)
    elif a.cmd == "prepare": prepare(a.commit, a.source)
    elif a.cmd == "switch": switch(a.commit)
    elif a.cmd == "moved": moved(a.url)
    elif a.cmd == "back": back()
    elif a.cmd == "status": status()
    else:
        for folder, note in ((COPIES, ""), (BEFORE, "   (made before an update or restore)")):
            for f in sorted(folder.glob("*.sqlite"), reverse=True): print(f.name + note)


if __name__ == "__main__":
    main()
