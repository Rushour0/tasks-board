"""Settings and network access shared by the command, the hook and the assistant. Settings live in ~/.config/review-board."""
import base64, hashlib, json, os, re, shutil, socket, ssl, subprocess, sys, threading, time
from pathlib import Path
from urllib.parse import urlparse

H = Path.home()
CONF = H / ".config/review-board"
try:
    SET = json.loads((CONF / "config.json").read_text())
except (OSError, ValueError):
    SET = {}
OWNER = SET.get("owner") or "the user"
BASE = os.environ.get("REVIEW_BOARD_URL") or SET.get("url") or "http://localhost:8799"
BIN = SET.get("bin") or str(Path(__file__).resolve().parent)  # as shown to Claude
# Folder -> Claude settings folder, for people with a second Claude account: {"~/work": "~/.claude-work"}
ACCOUNTS = {Path(k).expanduser(): Path(v).expanduser() for k, v in (SET.get("accounts") or {}).items()}


def look_daily():
    """With Chat off nothing runs here all day, so using Claude or `review` starts the look for a new version: once a day, by itself in the
    background. All other times this costs one look at the age of a file."""
    if SET.get("chat") is not False:
        return  # the assistant looks
    mark = CONF / "update-look"
    try:
        if mark.exists() and time.time() - mark.stat().st_mtime < 26 * 3600:
            return
        mark.touch()
        subprocess.Popen([sys.executable, "-I", "-B", str(Path(__file__).resolve().parent.parent / "agent/updates.py"), "--look"], stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    except OSError:
        pass


def account_for(folder):
    """The Claude settings folder for a project folder, or None for the usual one."""
    folder = Path(folder)
    return next((v for k, v in ACCOUNTS.items() if folder == k or k in folder.parents), None)


# Files sent with messages and answers, for Claude to read. Private, and removed after a month.
FILES, KEPT = CONF / "files", 30 * 86400
FID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
STILLS, WATCH = 6, 60  # pictures taken from a video, and the seconds that may take


def tool(name):
    if os.environ.get("REVIEW_FFMPEG") == "":  # turned off
        return None
    return shutil.which(name) or next((p for p in (f"/opt/homebrew/bin/{name}", f"/usr/local/bin/{name}") if os.access(p, os.X_OK)), None)


def stills(video):
    """(pictures spread evenly over a video, its length in seconds), or ([], None) when it cannot be watched here."""
    ffmpeg, ffprobe, done = tool("ffmpeg"), tool("ffprobe"), video.parent / "frames.json"
    if not ffmpeg or not ffprobe:
        return [], None
    try:
        d = json.loads(done.read_text())
        return d["frames"], d["seconds"]
    except (OSError, ValueError, KeyError):
        pass
    end, made = time.time() + WATCH, []
    def run(*cmd):
        return subprocess.run([cmd[0], "-v", "error", "-protocol_whitelist", "file", *cmd[1:]], capture_output=True, text=True, check=True, timeout=max(.1, end - time.time()), stdin=subprocess.DEVNULL).stdout
    def times(what, *more):
        return [float(x) for x in re.findall(r"\d+\.?\d*", run(ffprobe, *more, "-show_entries", what, "-of", "csv=p=0", str(video)))]
    try:
        # A recording made in a browser often names no length: then the last moment in it is the length.
        seconds = max(times("format=duration") or times("packet=pts_time", "-select_streams", "v:0"))
        for n in range(STILLS):
            made.append(video.parent / f"frame-{n + 1}.jpg")
            run(ffmpeg, "-ss", f"{seconds * (n + .5) / STILLS:.3f}", "-i", str(video), "-frames:v", "1", "-vf", "scale='min(1280,iw)':'min(1280,ih)':force_original_aspect_ratio=decrease", "-y", str(made[-1]))
            made[-1].chmod(0o600)
    except (OSError, ValueError, subprocess.SubprocessError):
        for p in made:
            p.unlink(missing_ok=True)
        return [], None
    d = {"frames": [str(p) for p in made], "seconds": round(seconds, 1)}
    done.write_text(json.dumps(d))
    return d["frames"], d["seconds"]


def private(folder):
    folder.mkdir(parents=True, exist_ok=True)
    folder.chmod(0o700)
    return folder


def fetch_files(files, get, tries=3):
    """Put each file on this machine. get(id) returns its bytes. One entry each, in order: {name, type, size, path}, or {name, type, problem}.
    Nothing from outside is used as a path: the id has to be a UUID, and the name is cleaned again."""
    for old in FILES.glob("*"):
        try:
            if old.stat().st_mtime < time.time() - KEPT:
                shutil.rmtree(old)
        except OSError:
            pass
    out = []
    for f in files:
        name = re.sub(r"[^A-Za-z0-9._-]", "-", str(f.get("name") or "")).lstrip(".-")[-60:].lstrip(".-") or "file"
        fid, size, kind = str(f.get("id") or ""), f.get("size"), str(f.get("type") or "")
        kind = kind if re.fullmatch(r"[a-z]+/[a-z0-9.+-]+", kind) else "application/octet-stream"
        e = {"name": name, "type": kind}
        out.append(e)
        if not FID.fullmatch(fid):
            e["problem"] = "it has no proper id"
            continue
        path = FILES / fid / name
        for n in range(tries):
            try:
                if not (path.is_file() and path.stat().st_size == size):
                    if f.get("gone"):
                        e["problem"] = "the board no longer keeps it"
                        break
                    body = get(fid)
                    if len(body) != size:
                        raise ValueError("wrong size")
                    private(FILES)
                    part = private(path.parent) / f".{os.getpid()}.part"
                    part.unlink(missing_ok=True)
                    with os.fdopen(os.open(part, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as w:
                        w.write(body)
                    part.replace(path)
                e.update(size=size, path=str(path))
                break
            except Exception:  # whatever it was, the message still has to get through
                if n == tries - 1:
                    e["problem"] = "it could not be fetched"
                else:
                    time.sleep(1 + n)
        if "path" in e and kind.startswith("video/"):
            try:
                e["frames"], seconds = stills(path)
            except OSError:
                e["frames"], seconds = [], None
            if seconds is not None:
                e["seconds"] = seconds
    return out


_lookup = socket.getaddrinfo


def lookup(host, port, *args, **kw):
    """macOS can cache "no address" for a new board. Then ask public DNS. TLS still checks the hostname."""
    try:
        return _lookup(host, port, *args, **kw)
    except socket.gaierror:
        if host != urlparse(BASE).hostname:
            raise
        for server in ("1.1.1.1", "8.8.8.8"):
            try:
                out = subprocess.run(["dig", "+short", "+time=3", "+tries=1", f"@{server}", host, "A"], capture_output=True, text=True).stdout
            except OSError:
                break
            ips = re.findall(r"^\d+\.\d+\.\d+\.\d+$", out, re.M)
            if ips:
                return [r for ip in ips for r in _lookup(ip, port, *args, **kw)]
        raise


socket.getaddrinfo = lookup


class Bell:
    """Rings when the board has something new, so nobody has to keep asking. It carries no news itself. While it is not on (an older
    board, a strict network), callers ask every few seconds as before."""
    def __init__(self, kind, machine=""):
        self.path, self.on, self.rang = f"/api/bell?for={kind}&machine={machine}", False, threading.Event()
        threading.Thread(target=self.run, daemon=True).start()

    def wait(self, seconds):
        """True when it rang, or was connected or lost: look now."""
        rang = self.rang.wait(seconds)
        self.rang.clear()
        return rang

    def connect(self):
        u = urlparse(BASE)
        s = socket.create_connection((u.hostname, u.port or (443 if u.scheme == "https" else 80)), timeout=15)
        try:
            if u.scheme == "https":
                s = ssl.create_default_context().wrap_socket(s, server_hostname=u.hostname)
            key, buf = base64.b64encode(os.urandom(16)).decode(), b""
            s.sendall((f"GET {self.path} HTTP/1.1\r\nHost: {u.netloc}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Version: 13\r\nSec-WebSocket-Key: {key}\r\n"
                       f"User-Agent: tasks-agent\r\nAuthorization: Bearer {(CONF / 'publish.key').read_text().strip()}\r\n\r\n").encode())
            while b"\r\n\r\n" not in buf:
                more = s.recv(4096)
                if not more or len(buf) > 65536:
                    raise OSError("closed")
                buf += more
            head, buf = buf.split(b"\r\n\r\n", 1)
            want = base64.b64encode(hashlib.sha1((key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode()).digest())
            if b" 101 " not in head.split(b"\r\n")[0] or not re.search(rb"(?im)^sec-websocket-accept: *" + re.escape(want) + rb"\s*$", head):
                raise OSError("no bell here")
            return s, buf
        except BaseException:
            s.close()
            raise

    def listen(self, s, buf):
        def send(op, body):
            mask = os.urandom(4)
            s.sendall(bytes([0x80 | op, 0x80 | len(body)]) + mask + bytes(b ^ mask[n % 4] for n, b in enumerate(body)))
        s.settimeout(30)
        heard = time.time()
        while time.time() - heard < 100:
            while len(buf) >= 2 and len(buf) >= 2 + (buf[1] & 127):  # whole frames only. The board sends "new" and "pong", nothing longer
                op, n = buf[0] & 15, buf[1] & 127
                if n > 125 or op == 8:
                    return
                body, buf, heard = buf[2:2 + n], buf[2 + n:], time.time()
                if op == 9:
                    send(10, body)
                elif body == b"new":
                    self.rang.set()
            try:
                more = s.recv(4096)
            except socket.timeout:
                send(1, b"ping")
                continue
            if not more:
                return
            buf += more

    def run(self):
        pause = 5
        while True:
            try:
                s, buf = self.connect()
                self.on, pause = True, 5
                self.rang.set()
                with s:
                    self.listen(s, buf)
            except (OSError, ValueError):
                pass
            if self.on:
                self.on = False
                self.rang.set()
            time.sleep(pause)
            pause = min(300, pause * 2)
