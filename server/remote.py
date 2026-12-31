"""The laptop half of a board that runs on a small server, and moving a board between two places."""
import atexit, http.client, io, json, re, shlex, shutil, subprocess, sys, tarfile, tempfile, time, urllib.error, urllib.parse, urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
PATHS = ["src", "public", "server", "wrangler.jsonc", "package.json", "package-lock.json"]
TABLES = ("items", "files", "parts", "messages", "firsts", "spoken", "buttons", "tapped", "sent", "quotes", "seen", "machines", "reminded", "uploads", "attached", "noted", "subs", "pushlog", "stats")


class Server:
    """One ssh connection for every call, so a passphrase is asked at most once."""
    def __init__(self, host, key=None):
        self.host, self.tty = host, sys.stdin.isatty()
        folder = tempfile.mkdtemp(prefix="tb-", dir="/tmp")  # a socket path must be short
        self.opts = ["-o", f"ControlPath={folder}/c", *(["-i", key] if key else []), *([] if self.tty else ["-o", "BatchMode=yes"])]
        if host.startswith("-") or subprocess.run(["ssh", "-M", "-N", "-f", *self.opts, host]).returncode:
            shutil.rmtree(folder)
            raise RuntimeError(f"Could not sign in with ssh. Check that `ssh {shlex.quote(host)}` works, then run this again.")
        atexit.register(lambda: (subprocess.run(["ssh", *self.opts, "-O", "exit", host], capture_output=True), shutil.rmtree(folder, ignore_errors=True)))

    def run(self, command, data=None, person=False, check=True):
        """person: the person sees the output and can type (sudo password, sign-in address)."""
        if person:
            r = subprocess.run(["ssh", *self.opts, *(["-t"] if self.tty else []), self.host, command])
        else:
            r = subprocess.run(["ssh", *self.opts, self.host, command], input=data, stdin=None if data is not None else subprocess.DEVNULL, capture_output=True)
        if check and r.returncode:
            raise RuntimeError("The server said no; the reason is above." if person else r.stderr.decode(errors="replace").strip() or "The ssh command failed.")
        return r


def archive(settings=None):
    """The board's code as a tar, without local keys or generated files. Settings, with the keys, go inside it."""
    git = shutil.which("git")
    if git and (HERE / ".git").exists():
        run = lambda *a, **kw: subprocess.run([git, *a], cwd=HERE, capture_output=True, check=True, **kw).stdout
        if run("status", "--short", "--", *PATHS):
            print("Warning: changes you have not committed are not sent. The last commit is.")
        commit = run("rev-parse", "HEAD").decode().strip()
        body = io.BytesIO(run("archive", "--format=tar", "HEAD", *PATHS))
    else:
        body, commit = io.BytesIO(), "local-" + str(int(time.time()))
        with tarfile.open(fileobj=body, mode="w") as t:
            for name in PATHS:
                t.add(HERE / name, arcname=name, filter=lambda i: None if "__pycache__" in i.name else i)
    if settings:
        data = json.dumps(settings).encode()
        body.seek(0)
        with tarfile.open(fileobj=body, mode="a") as t:
            info = tarfile.TarInfo("settings.json"); info.size, info.mode = len(data), 0o600
            t.addfile(info, io.BytesIO(data))
    return body.getvalue(), commit


def private(server, fill, data):
    """A file or folder only this ssh user can read, filled from stdin; gone again when filling fails."""
    path = server.run(f"umask 077; {fill}", data).stdout.decode().strip()
    if not re.fullmatch(r"/[\w./-]+", path): raise RuntimeError("The server gave no private folder.")
    return path


def send(server, settings=None):
    body, commit = archive(settings)
    return private(server, 'd=$(mktemp -d) || exit 1; tar -x -C "$d" && printf %s "$d" || { rm -rf "$d"; exit 1; }', body), commit


def install(server, timezone, domain, address, keys, look, stats=True):
    stage, commit = send(server, {"keys": keys, "timezone": timezone, "host": domain, "address": address, "look": look, "stats": stats})
    try:
        if server.run(f"sudo bash {stage}/server/install.sh {commit} {stage}", person=True, check=False).returncode:
            raise RuntimeError("The server setup did not finish; the reason is above. Nothing on this laptop's Claude settings was changed.")
        url = server.run(f"cat {stage}/url").stdout.decode().strip()
    finally:
        server.run(f"rm -rf {stage}", check=False)
    if not re.fullmatch(r"https://[A-Za-z0-9.-]+", url): raise RuntimeError("The server did not say its address.")
    return url


def request(url, key, method, path, data=None, tries=5):
    """(status, answer). 409 is an answer; network errors and 5xx are tried again."""
    q = urllib.request.Request(url.rstrip("/") + path, data=None if data is None else json.dumps(data).encode(), method=method,
                               headers={"Authorization": "Bearer " + key, "Content-Type": "application/json", "User-Agent": "tasks-board-setup"})
    for n in range(1, tries + 1):
        try:
            with urllib.request.urlopen(q, timeout=60) as r:
                return r.status, json.load(r)
        except urllib.error.HTTPError as e:
            body = e.read()
            if e.code == 409: return 409, json.loads(body)
            if e.code == 503 and b"limit" in body.lower():
                raise RuntimeError(f"The board at {url} cannot be read: its daily Cloudflare limit is used up. It resets at 00:00 UTC; run this again then.")
            why, again = f"answered {e.code}", e.code >= 500
        except (OSError, http.client.HTTPException, ValueError) as e:
            why, again = str(e), True
        if not again or n == tries: raise RuntimeError(f"{url} {why} for {path.split('?')[0]}")
        time.sleep(n * 2)


def wait_for(url, key, seconds=300):
    """A new address takes a few minutes to answer everywhere."""
    end, said = time.time() + seconds, False
    while True:
        try: return request(url, key, "GET", "/move/info", tries=1)
        except RuntimeError as e:
            if time.time() > end or "answered 401" in str(e) or "daily" in str(e): raise
        if not said: print("Waiting for the new address to answer...", flush=True); said = True
        time.sleep(5)


def move(old_url, old_key, new_url, new_key, replace=False):
    """Copy rows exactly as the board's move API returns them."""
    wait_for(new_url, new_key)
    def ok(url, key, method, path, data=None):
        status, out = request(url, key, method, path, data)
        if status != 200: raise RuntimeError(f"{url} answered {status} for {path}")
        return out
    before = ok(old_url, old_key, "GET", "/move/info")
    status, has = request(new_url, new_key, "POST", "/move/start", {"wipe": replace})
    if status == 409:
        found = f"The new board has {has.get('items', 0)} tasks and {has.get('messages', 0)} messages."
        if not sys.stdin.isatty(): raise RuntimeError(found + " Run again with --replace to replace them.")
        if input(found + " Replace them? yes or no: ").strip().lower() != "yes": raise RuntimeError(found + " They were kept.")
        ok(new_url, new_key, "POST", "/move/start", {"wipe": True})
    for table in TABLES:
        after = ""
        while after is not None:
            page = ok(old_url, old_key, "GET", f"/move/out?table={table}&after={urllib.parse.quote(str(after))}")
            if page["rows"]: ok(new_url, new_key, "POST", "/move/in", {"table": table, "rows": page["rows"]})
            after = page.get("next")
    # 409 here can mean an earlier try got through and its answer was lost; the counts below decide.
    request(new_url, new_key, "POST", "/move/end", {"subs": old_url.rstrip("/") == new_url.rstrip("/")})
    now = ok(new_url, new_key, "GET", "/move/info")
    if any(before.get(k) != now.get(k) for k in ("items", "messages", "files", "bytes")):
        raise RuntimeError("The copied counts do not match the old board's.")
    return before
