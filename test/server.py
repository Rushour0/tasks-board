"""The server board for real, in a throwaway Ubuntu container with systemd and sshd: install, both ways of using it, and the laptop side.
Usage: python3 test/server.py   (about 7 minutes; needs Docker and the network;
TASKS_BOARD_TEST_KEEP=1 leaves the container behind, TASKS_BOARD_TEST_IMAGE=name keeps the prepared image for the next run)

NOT covered: Tailscale, and the real Cloudflare sign-in, tunnel and DNS. `cloudflared tunnel login/create/route` are stand-ins
(TASKS_BOARD_TEST_TUNNEL), and the tunnel service runs with no network. It downloads Node, cloudflared and npm packages.
"""
import base64, hashlib, json, os, pty, re, secrets, select, shutil, socket, subprocess, sys, tempfile, threading, time, urllib.error, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlparse

HERE = Path(__file__).resolve().parent.parent
if not shutil.which("docker") or subprocess.run(["docker", "info"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode:
    print("skipped: Docker is not running")
    sys.exit()
sys.path.insert(0, str(HERE / "server"))
sys.dont_write_bytecode = True
import remote

# The image is made with `docker run` and `docker commit`: it needs no builder, only the ubuntu:24.04 image.
PREPARE = r"""set -e
apt-get update -qq
DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends systemd systemd-sysv openssh-server sudo iproute2 >/dev/null
rm -rf /var/lib/apt/lists/*
# A privileged container shares the host's kernel: keep its systemd away from it.
systemctl mask systemd-udevd.service systemd-udevd-kernel.socket systemd-udevd-control.socket systemd-udev-trigger.service systemd-modules-load.service \
  systemd-sysctl.service systemd-binfmt.service proc-sys-fs-binfmt_misc.automount proc-sys-fs-binfmt_misc.mount sys-kernel-config.mount \
  sys-kernel-debug.mount sys-kernel-tracing.mount getty.target console-getty.service apt-daily.timer apt-daily-upgrade.timer
systemctl disable ssh.socket
systemctl enable ssh.service
mkdir -p /etc/systemd/system/tasks-board-tunnel.service.d
printf '[Service]\nPrivateNetwork=yes\n' > /etc/systemd/system/tasks-board-tunnel.service.d/test.conf
echo TASKS_BOARD_TEST_TUNNEL=taken >> /etc/environment
echo 'ubuntu ALL=(ALL) NOPASSWD: ALL' > /etc/sudoers.d/test
echo 'PasswordAuthentication no' > /etc/ssh/sshd_config.d/00-test.conf
"""
NAME = f"tasks-board-test-{os.getpid()}-{secrets.token_hex(3)}"
KEEP = bool(os.environ.get("TASKS_BOARD_TEST_KEEP"))
PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==")
fails = 0


def check(name, ok, more=""):
    global fails
    fails += not ok
    print("ok  " if ok else "FAIL", name, "" if ok else str(more)[-1500:], flush=True)
    return ok


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0)); return s.getsockname()[1]


def sh(*cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def inside(command, ok=True):
    r = sh("docker", "exec", NAME, "bash", "-c", command, timeout=600)
    if ok and r.returncode: raise SystemExit(f"FAIL in the container: {command}\n{r.stdout}{r.stderr}")
    return r.stdout.strip()


# ---- the laptop side: a temp home, a fake claude, an ssh that knows only this container, and a git copy of the board ----
tmp = Path(tempfile.mkdtemp(prefix="tasks-board-test-"))
home, bin_, board, conf = tmp / "home", tmp / "bin", tmp / "board", tmp / "home/.config/review-board"
for d in (home, bin_, board, conf): d.mkdir(parents=True)
for name in ("src", "public", "server", "bin", "hooks", "wrangler.jsonc", "package.json", "package-lock.json", "setup.py"):
    p = HERE / name
    if p.is_dir(): shutil.copytree(p, board / name, ignore=shutil.ignore_patterns("__pycache__"))
    else: shutil.copy2(p, board / name)
ssh_port, web_port = free_port(), free_port()
(bin_ / "claude").write_text("#!/bin/sh\n")
(bin_ / "ssh").write_text(f"#!/bin/sh\nexec /usr/bin/ssh -F {tmp}/ssh_config \"$@\"\n")
for p in bin_.iterdir(): p.chmod(0o755)
(tmp / "ssh_config").write_text(f"Host board-test\n HostName 127.0.0.1\n Port {ssh_port}\n User ubuntu\n IdentityFile {tmp}/key\n IdentitiesOnly yes\n"
                                f" UserKnownHostsFile {tmp}/known_hosts\n StrictHostKeyChecking accept-new\n LogLevel ERROR\n")
env = {k: v for k, v in os.environ.items() if k not in ("CLAUDE_CONFIG_DIR", "SSH_AUTH_SOCK")} | {
    "HOME": str(home), "PATH": f"{bin_}:{os.environ['PATH']}", "GIT_CONFIG_GLOBAL": "/dev/null", "PYTHONDONTWRITEBYTECODE": "1",
    "TASKS_BOARD_TEST_REACH": f"http://127.0.0.1:{web_port}/"}


def commit(message):
    git = lambda *a: subprocess.run(["git", "-c", "user.name=Sam", "-c", "user.email=sam@example.com", *a], cwd=board, env=env, check=True, capture_output=True, text=True).stdout.strip()
    if not (board / ".git").exists(): git("init", "-q")
    git("add", "-A"); git("commit", "-qm", message)
    return git("rev-parse", "HEAD")


def laptop(*cmd):
    r = sh(sys.executable, str(board / cmd[0]), *cmd[1:], env=env, stdin=subprocess.DEVNULL, timeout=600)
    outputs.append(r.stdout + r.stderr)
    return r.returncode, r.stdout + r.stderr


def server(*cmd):
    return laptop("bin/server", *cmd)


def typed(cmd, replies):
    """Runs on a pretend terminal and types an answer when a question shows up."""
    pid, fd = pty.fork()
    if not pid:
        os.chdir(board); os.execvpe(sys.executable, [sys.executable, str(board / cmd[0]), *cmd[1:]], env)
    out, seen, end = b"", 0, time.time() + 600
    while time.time() < end:
        if select.select([fd], [], [], 1)[0]:
            try: data = os.read(fd, 4096)
            except OSError: break
            if not data: break
            out += data
            for question, reply in replies:
                if question.encode() in out[seen:]:
                    seen = len(out); os.write(fd, reply.encode() + b"\n"); break
    else: os.kill(pid, 9)
    return os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1]), out.decode(errors="replace")


# ---- the board over a forwarded port ----
forward = None


def web(path, key=None, method="GET", data=None, headers=None, raw=None):
    global forward
    if not forward or forward.poll() is not None:
        forward = subprocess.Popen(["ssh", "-N", "-o", "ExitOnForwardFailure=yes", "-L", f"{web_port}:127.0.0.1:8799", "board-test"], env=env, executable=str(bin_ / "ssh"))
        for _ in range(50):
            try: socket.create_connection(("127.0.0.1", web_port), 1).close(); break
            except OSError: time.sleep(0.2)
    body = raw if raw is not None else None if data is None else json.dumps(data).encode()
    q = urllib.request.Request(f"http://127.0.0.1:{web_port}{path}", data=body, method=method, headers=headers or {})
    if key: q.add_header("Authorization", "Bearer " + key)

    class Stay(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *a): return None
    try:
        with urllib.request.build_opener(Stay).open(q, timeout=30) as r: return r.status, r.read(), r.headers
    except urllib.error.HTTPError as e: return e.code, e.read(), e.headers
    except OSError as e: return 0, str(e).encode(), {}


def up(want=401, seconds=90):
    end = time.time() + seconds
    while time.time() < end:
        if web("/")[0] == want: return True
        time.sleep(1)
    return False


# ---- a stand-in board for the move ----
class Stand(BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def answer(self, out, code=200):
        body = json.dumps(out).encode()
        self.send_response(code); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)

    def info(self):
        t = self.server.tables
        return {"items": len(t.get("items", [])), "messages": len(t.get("messages", [])), "files": sum(len(t.get(n, [])) for n in ("files", "parts", "uploads")),
                "bytes": sum(len(base64.b64decode(r["body"]["$b64"])) for n in ("files", "parts") for r in t.get(n, []))}

    def do_GET(self):
        u = urlparse(self.path)
        if u.path == "/move/info": return self.answer(self.info())
        self.answer({"rows": self.server.tables.get(parse_qs(u.query)["table"][0], []), "next": None})

    def do_POST(self):
        x = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.path == "/move/start":
            if x["wipe"]: self.server.tables.clear()
            elif self.info()["items"]: return self.answer(self.info(), 409)
        if self.path == "/move/in": self.server.tables.setdefault(x["table"], []).extend(x["rows"])
        self.answer({"ok": True})


outputs = []
stop_watch = threading.Event()
try:
    # keys made here, so that their absence from process lists can be watched from the first moment
    view, publish = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    js = "crypto.subtle.generateKey({name:'ECDSA',namedCurve:'P-256'},true,['sign']).then(k=>crypto.subtle.exportKey('jwk',k.privateKey)).then(({kty,crv,x,y,d})=>console.log(JSON.stringify({kty,crv,x,y,d})))"
    vapid = sh("node", "-e", js, check=True).stdout.strip()
    for name, text in (("view.key", view), ("publish.key", publish), ("vapid.json", vapid)): (conf / name).write_text(text + "\n")
    secret = [view, publish, json.loads(vapid)["d"]]
    first = commit("first")

    sh("ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(tmp / "key"), check=True)
    image = os.environ.get("TASKS_BOARD_TEST_IMAGE") or NAME  # set it to make the image once and use it again
    if sh("docker", "image", "inspect", image).returncode:
        r = sh("docker", "run", "--name", NAME + "-image", "ubuntu:24.04", "bash", "-c", PREPARE, timeout=900)
        if r.returncode: raise SystemExit(r.stdout + r.stderr)
        sh("docker", "commit", "--change", 'CMD ["/sbin/init"]', "--change", "STOPSIGNAL SIGRTMIN+3", NAME + "-image", image, check=True)
        sh("docker", "rm", "-v", NAME + "-image")
    r = sh("docker", "run", "-d", "--privileged", "--memory", "1g", "--tmpfs", "/run", "--tmpfs", "/run/lock", "--tmpfs", "/tmp", "--name", NAME, "-p", f"127.0.0.1:{ssh_port}:22", image)
    if r.returncode: raise SystemExit(r.stderr)
    inside("for i in $(seq 60); do systemctl is-active -q ssh && exit 0; sleep 1; done; exit 1")
    subprocess.run(["docker", "exec", "-i", NAME, "bash", "-c", "install -d -o ubuntu -g ubuntu -m 700 /home/ubuntu/.ssh && cat > /home/ubuntu/.ssh/authorized_keys && chown ubuntu /home/ubuntu/.ssh/authorized_keys"],
                   input=(tmp / "key.pub").read_text(), text=True, check=True)

    # watch every command line, on the server and on the laptop, while the keys travel
    subprocess.run(["docker", "exec", "-i", NAME, "bash", "-c", "cat > /root/patterns"], input="\n".join(secret) + "\n", text=True, check=True)
    inside("nohup sh -c 'while [ ! -e /root/enough ]; do grep -a -l -F -f /root/patterns /proc/[0-9]*/cmdline >> /root/seen 2>/dev/null; sleep 0.05; done' >/dev/null 2>&1 &")
    on_laptop = []

    def watch():
        while not stop_watch.wait(0.1):
            on_laptop.extend(line for line in sh("ps", "-axww", "-o", "command").stdout.splitlines() if any(s in line for s in secret))
    threading.Thread(target=watch, daemon=True).start()
    web("/")  # opens the forward, so setup's own last check finds the board

    setup = ("setup.py", "--owner", "Sam", "--where", "server", "--ssh", "board-test", "--domain", "tasks.example.com", "--chat", "no", "--save-usage", "no")
    began = time.time()
    code, out = laptop(*setup)
    check("a taken DNS name stops the setup and says which record to delete", code and "delete the record named tasks.example.com" in out, out)
    check("the sign-in address reaches the person", "Open this address to sign in: https://example.com/sign-in" in out, out)
    check("nothing was written on the laptop", not (conf / "config.json").exists())
    check("the certificate is gone from the server, the tunnel is kept, DNS is not marked done",
          inside("find / -xdev -name cert.pem -path '*cloudflared*'; find /tmp -name cert.pem; ls /etc/tasks-board") .split() == ["keys", "tunnel-name", "tunnel.json"], inside("ls /etc/tasks-board"))
    inside("sed -i 's/TUNNEL=taken/TUNNEL=1/' /etc/environment")
    code, out = laptop(*setup)
    if not check("the second run finishes the job", code == 0 and "Your board is ready." in out, out): raise SystemExit("cannot go on\n" + out)
    print(f"    two installs took {time.time() - began:.0f} s")
    config = json.loads((conf / "config.json").read_text())
    check("config.json", (config["where"], config["url"], config["look"], config["address"]) == ("server", "https://tasks.example.com", 4, "tunnel"), config)
    check("the forwarded board answered setup's last check", "does not answer yet" not in out, out)
    check("no key in anything the setup printed", not any(s in o for o in outputs for s in secret))
    check("the private folder on the server is removed", not inside("ls -d /tmp/tmp.* 2>/dev/null", ok=False))

    check("service active", inside("systemctl is-active tasks-board.service") == "active")
    check("401 without signing in", up())
    listening = inside("ss -Hltnup")
    outside = [line for line in listening.splitlines() if not line.split()[4].startswith(("127.", "[::1]", "[::ffff:127."))]
    check("nothing but sshd listens on other addresses", outside and all('"sshd"' in line for line in outside), listening)
    modes = inside("stat -c '%n %a %U %G' /etc/tasks-board /etc/tasks-board/keys /etc/tasks-board/tunnel.json /var/lib/tasks-board /var/backups/tasks-board /etc/tasks-board/url")
    check("modes and owners", modes.splitlines() == ["/etc/tasks-board 750 root tasks-board", "/etc/tasks-board/keys 600 tasks-board tasks-board",
          "/etc/tasks-board/tunnel.json 600 tasks-board tasks-board", "/var/lib/tasks-board 700 tasks-board tasks-board",
          "/var/backups/tasks-board 700 tasks-board tasks-board", "/etc/tasks-board/url 644 root root"], modes)
    check("runs as tasks-board", inside("ps -o user:20= -p $(systemctl show -p MainPID --value tasks-board)") == "tasks-board")
    check("the code is root's and the service cannot change it", inside("stat -c %U /opt/tasks-board/current/src /opt/tasks-board/current/node_modules | sort -u") == "root"
          and inside("runuser -u tasks-board -- test -w /opt/tasks-board/current/src/index.js && echo yes || echo no") == "no")
    cf = "cd /tmp; HOME=$(mktemp -d /tmp/cf.XXXX) timeout 8 unshare -n /opt/tasks-board/cloudflared tunnel --origincert /tmp/none"
    made = inside(f"{cf} create --credentials-file /tmp/none.json name 2>&1; {cf} route dns name tasks.example.com 2>&1; true")
    check("the real cloudflared takes the create and route commands", "Incorrect Usage" not in made and "flag provided" not in made and "cert" in made.lower(), made)
    login = inside("d=$(mktemp -d /tmp/cf.XXXX); HOME=$d timeout 8 unshare -n /opt/tasks-board/cloudflared tunnel --origincert $d/.cloudflared/cert.pem login 2>&1; true")
    check("the real cloudflared prints a sign-in address for login", "https://dash.cloudflare.com/argotunnel" in login, login)
    time.sleep(5)
    log = inside("journalctl -u tasks-board-tunnel.service -a --no-pager | tail -30")
    check("the tunnel reads its settings without the certificate and goes looking for Cloudflare (there is no network)", "argotunnel.com" in log and "origin cert" not in log, log)
    inside("rm -rf /tmp/cf.*")
    check("wrangler writes into the data folder", inside("ls /var/lib/tasks-board/wrangler") != "" and inside("ls -A /opt/tasks-board/current/.wrangler") == "")

    code, out = server("backup")
    check("backup before anybody opened the board says so", code == 0 and "No database yet" in out, out)

    def task(name, method="PUT", **more):
        return web(f"/api/items/{name}", publish, method, None if method != "PUT" else {"title": name, "state": "review", "options": ["yes", "no"], **more})[0]

    def tasks():
        return sorted(i["id"] for i in json.loads(web("/api/items", publish)[1]))
    check("a task can be added", task("keep-me") == 200)
    check("a picture can be added", web("/api/items/keep-me/files/dot.png", publish, "PUT", raw=PNG)[0] == 200)
    check("a message can be added", web("/api/messages", publish, "POST", {"text": "hello"})[0] == 200)
    cookie = web(f"/login/{view}")[2].get("set-cookie", "").split(";")[0]
    page = web("/", headers={"Cookie": cookie})
    jwk = json.loads(vapid)
    public = base64.urlsafe_b64encode(b"\x04" + b"".join(base64.urlsafe_b64decode(jwk[k] + "==") for k in "xy")).decode().rstrip("=")
    check("signed in, the page carries the right notification key", page[0] == 200 and f'data-key="{public}"' in page[1].decode(), page[1][:300])
    answered = web("/t/keep-me/answer", method="POST", raw=urlencode({"version": 1, "choice": 0}).encode(),
                   headers={"Cookie": cookie, "Origin": "https://tasks.example.com", "Content-Type": "application/x-www-form-urlencoded"})
    check("a form from the board's own address is accepted", answered[0] in (200, 302, 303), answered[:2])

    # second install, on a real terminal and with a sudo that wants a password
    inside("echo ubuntu:pw-for-test | chpasswd && echo 'ubuntu ALL=(ALL) ALL' > /etc/sudoers.d/test && rm -f /etc/sudoers.d/90-*")
    keys_before = inside("sha256sum /etc/tasks-board/keys /etc/tasks-board/tunnel.json")
    again = [a if a != "tasks.example.com" else "board.example.com" for a in setup]
    code, out = typed(again, [("Your time zone", ""), ("password for ubuntu:", "pw-for-test")])
    check("a second install on a terminal asks for the sudo password and finishes", code == 0 and "password for ubuntu:" in out and "Your board is ready." in out, out)
    check("it keeps data and keys", tasks() == ["keep-me"] and keys_before == inside("sha256sum /etc/tasks-board/keys /etc/tasks-board/tunnel.json"))
    check("the new host name is routed and served", inside("cat /etc/tasks-board/dns-done; grep hostname /etc/tasks-board/tunnel.yml") == "board.example.com\n  - hostname: board.example.com")
    code, out = typed(("bin/server", "status"), [("password for ubuntu:", "pw-for-test")])
    check("bin/server works with a sudo password", code == 0 and "running   active" in out, out)
    inside("echo 'ubuntu ALL=(ALL) NOPASSWD: ALL' > /etc/sudoers.d/test")

    inside("kill -9 $(systemctl show -p MainPID --value tasks-board)")
    time.sleep(1)
    check("back after kill -9", up() and inside("systemctl show -p NRestarts --value tasks-board") != "0")
    subprocess.run(["docker", "restart", NAME], check=True, capture_output=True)
    forward.kill(); forward.wait()
    inside("for i in $(seq 60); do systemctl is-active -q ssh && exit 0; sleep 1; done; exit 1")
    check("back after a container restart, with its data", up(seconds=120) and tasks() == ["keep-me"])

    code, out = server("status"); print("    " + out.strip().replace("\n", "\n    "))
    check("status", code == 0 and first in out, out)
    index = board / "src/index.js"
    good = index.read_text()
    index.write_text(good + "// second\n")
    second = commit("second")
    version = lambda: inside("basename $(readlink -f /opt/tasks-board/current)")
    code, out = server("update")
    check("update to a second commit", code == 0 and version() == second and up(), out)
    code, out = server("update")
    check("update again says it is already there", code == 0 and "Already on this version" in out, out)
    index.write_text(good + "}}}\n")
    third = commit("broken")
    began = time.time()
    code, out = server("update")
    check(f"a broken update goes back by itself ({time.time() - began:.0f} s)", code != 0 and "went back to " + second in out and version() == second and up() and tasks() == ["keep-me"], out)
    check("the broken release is not kept", third not in inside("ls /opt/tasks-board/releases"))
    code, out = server("back")
    check("back returns to the release before", code == 0 and version() == first and inside("cat /opt/tasks-board/previous") == second and up(), out)

    code, out = server("backup")
    local = sorted((conf / "backups").glob("*.sqlite"))
    check("backup, also on the laptop with mode 600", code == 0 and local and local[-1].stat().st_mode & 0o777 == 0o600, out)
    kept = local[-1]
    time.sleep(1.1)
    server("backup")
    check("two copies on one day are both kept", len(list((conf / "backups").glob("*.sqlite"))) == 2)
    inside("systemctl start tasks-board-backup.service")
    check("the daily copy unit works as the service user", inside("stat -c '%a %U' /var/backups/tasks-board/*.sqlite | sort -u") == "600 tasks-board")

    def lose():
        check("    a task is deleted", task("keep-me", "DELETE") == 200 and tasks() == [])
    lose(); code, out = server("restore", "latest", "--yes")
    check("restore latest brings the deleted task back", code == 0 and tasks() == ["keep-me"], out)
    lose(); code, out = server("restore", kept.name, "--yes")
    check("restore by the name `copies` lists", code == 0 and tasks() == ["keep-me"], out)
    lose(); code, out = server("restore", str(kept), "--yes")
    check("restore a file from the laptop", code == 0 and tasks() == ["keep-me"], out)
    check("its picture is back too", web("/move/info", view)[1] and json.loads(web("/move/info", view)[1])["files"] == 1)
    check("files belong to the service user again", inside("stat -c %U /var/lib/tasks-board/v3/do/*/* | sort -u") == "tasks-board" and not inside("ls /tmp/tmp.* 2>/dev/null", ok=False))
    (tmp / "junk.sqlite").write_text("not a database")
    code, out = server("restore", str(tmp / "junk.sqlite"), "--yes")
    check("a damaged file is refused and nothing changes", code != 0 and "not a sound" in out and tasks() == ["keep-me"], out)
    code, out = server("restore", "../../etc/passwd", "--yes")
    check("a name cannot lead outside the copies", code != 0 and tasks() == ["keep-me"], out)
    code, out = server("restore", "latest")
    check("restore without yes changes nothing", code != 0 and "Nothing was changed" in out, out)
    code, out = server("copies")
    check("copies", code == 0 and kept.name in out and "before an update or restore" in out, out)
    check("at most 3 safety copies", int(inside("ls /var/backups/tasks-board/before/*.sqlite | wc -l")) <= 3)

    # the move, against the real board's own endpoints
    stand = ThreadingHTTPServer(("127.0.0.1", 0), Stand); stand.tables = {}
    threading.Thread(target=stand.serve_forever, daemon=True).start()
    there, real = f"http://127.0.0.1:{stand.server_port}", f"http://127.0.0.1:{web_port}"
    moved = remote.move(real, view, there, "other")
    check("move away: every table is read from the real board", moved["items"] == 1 and moved["files"] == 1 and moved["messages"] >= 1, moved)
    task("only-here")
    try: remote.move(there, "other", real, view); refused = ""
    except RuntimeError as e: refused = str(e)
    check("a board with tasks is not replaced unasked", "--replace" in refused and "only-here" in tasks(), refused)
    remote.move(there, "other", real, view, replace=True)
    check("move back with --replace", tasks() == ["keep-me"] and web("/api/items/keep-me", publish)[0] == 200)
    stand.shutdown()

    inside("python3 -B /opt/tasks-board/current/server/board.py moved https://new.example.com")
    check("a moved board sends people on", web("/")[0] == 302 and web("/")[2].get("location") == "https://new.example.com/")
    inside("python3 -B /opt/tasks-board/current/server/board.py moved https://newer.example.com")
    check("MOVED_TO is in the settings once", inside("grep -c MOVED_TO /etc/tasks-board/env") == "1")
    index.write_text(good + "// fourth\n"); commit("good again")
    code, out = laptop(*again)
    check("installing again clears it", code == 0 and up() and "MOVED_TO" not in inside("cat /etc/tasks-board/env"), out)

    code, out = server("logs")
    journal = inside("journalctl -a --no-pager")
    check("logs", code == 0 and "tasks" in out.lower(), out)
    check("no key in the journal or in the logs", not any(s in journal or s in out for s in secret))
    inside("touch /root/enough")
    check("no key in a command line, on the server or the laptop", not inside("cat /root/seen 2>/dev/null", ok=False) and not on_laptop
          and not inside("grep -a -l -F -f /root/patterns /proc/[0-9]*/cmdline", ok=False), on_laptop[:2])
    code, out = server("status"); print("    " + out.strip().replace("\n", "\n    "))
    print("    MemoryCurrent:", inside("systemctl show -p MemoryCurrent --value tasks-board.service"), "bytes")
    print("    whole container:", sh("docker", "stats", "--no-stream", "--format", "{{.MemUsage}}", NAME).stdout.strip())

    code, out = laptop("setup.py", "--uninstall")
    check("uninstall on the laptop prints the server command", "ssh -t" in out and "uninstall.sh" in out, out)
    inside("/opt/tasks-board/current/server/uninstall.sh")
    check("uninstall.sh removes the program and keeps data, copies and keys", inside("ls -d /opt/tasks-board /etc/systemd/system/tasks-board*.service /etc/systemd/system/tasks-board*.timer 2>/dev/null", ok=False) == ""
          and inside("ls /etc/tasks-board/keys /var/backups/tasks-board/*.sqlite /var/lib/tasks-board/v3"))
finally:
    stop_watch.set()
    if forward: forward.kill()
    if KEEP:
        print("kept:", NAME, tmp)
    else:
        sh("docker", "rm", "-f", "-v", NAME, NAME + "-image"); sh("docker", "rmi", NAME)
        shutil.rmtree(tmp, ignore_errors=True)
print(f"{fails} failed" if fails else "ALL PASS")
sys.exit(bool(fails))
