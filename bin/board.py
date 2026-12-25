"""Settings and network access shared by the command, the hook and the assistant. Settings live in ~/.config/review-board."""
import json, os, re, socket, subprocess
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


def account_for(folder):
    """The Claude settings folder for a project folder, or None for the usual one."""
    folder = Path(folder)
    return next((v for k, v in ACCOUNTS.items() if folder == k or k in folder.parents), None)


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
