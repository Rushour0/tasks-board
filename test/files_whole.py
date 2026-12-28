"""A picture goes the whole way: chosen in the browser, through the board, to the assistant, which here is a stand-in that writes down
the bytes it finds at the path it was given. Against an empty local board.
Usage: BASE=http://localhost:8799 uv run --with playwright==1.58.0 python test/files_whole.py"""
import hashlib, hmac, json, os, re, shutil, struct, subprocess, sys, tempfile, time, zlib
from pathlib import Path
from playwright.sync_api import sync_playwright

HERE, BASE, CONF = Path(__file__).resolve().parent.parent, os.environ.get("BASE", "http://localhost:8799"), Path.home() / ".config/review-board"
assert "localhost" in BASE, "local board only"
COOKIE = hmac.new((CONF / "view.key").read_text().strip().encode(), b"tasks-board-session-v1", hashlib.sha256).hexdigest()
fails = 0


def check(name, ok, more=""):
    global fails
    fails += not ok
    print("ok  " if ok else "FAIL", name, "" if ok else more)


def png(w, h):
    part = lambda k, d: struct.pack(">I", len(d)) + k + d + struct.pack(">I", zlib.crc32(k + d))
    rows = b"".join(b"\0" + b"".join(bytes((x * 5 % 256, y * 7 % 256, 90)) for x in range(w)) for y in range(h))
    return b"\x89PNG\r\n\x1a\n" + part(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + part(b"IDAT", zlib.compress(rows)) + part(b"IEND", b"")


home = Path(tempfile.mkdtemp()); conf = home / ".config/review-board"; conf.mkdir(parents=True)
shutil.copy(CONF / "publish.key", conf / "publish.key")
claude = home / "claude"
claude.write_text(f"""#!{sys.executable}
import hashlib, json, re, sys
t = sys.stdin.read()
paths = re.findall(r"^\\d+\\. picture: (.+)$", t, re.M)
open({str(home / "got")!r}, "a").write(json.dumps({{"text": t, "sha": [hashlib.sha256(open(p, "rb").read()).hexdigest() for p in paths]}}) + "\\n")
print(json.dumps({{"type": "result", "result": "I see it", "session_id": "s"}}), flush=True)
"""); claude.chmod(0o755)
got = lambda: [json.loads(x) for x in (home / "got").read_text().splitlines()] if (home / "got").exists() else []
KEPT = """new Promise(done => { const r = indexedDB.open('files', 1); r.onsuccess = () => { const q = r.result.transaction('files').objectStore('files').getAll();
q.onsuccess = async () => { r.result.close(); done(await Promise.all(q.result.map(async x => [...new Uint8Array(await crypto.subtle.digest('SHA-256', x.body))].map(n => n.toString(16).padStart(2, '0')).join('')))); } } })"""
env = {**os.environ, "HOME": str(home), "REVIEW_BOARD_URL": BASE, "AGENT_CLAUDE": str(claude), "AGENT_USAGE": "0", "AGENT_EVERY": "0.5"}
agent = subprocess.Popen([sys.executable, str(HERE / "agent/agent.py")], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
try:
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chromium-headless-shell")
        c = b.new_context(viewport={"width": 390, "height": 760}, has_touch=True, is_mobile=True, service_workers="block")
        c.add_cookies([{"name": "board", "value": COOKIE, "url": BASE}])
        g = c.new_page(); g.goto(BASE + "/chat")
        def until(ok, most=20):
            end = time.time() + most
            while not ok() and time.time() < end: g.wait_for_timeout(100)
            return ok()
        g.set_input_files(".pick-file", [{"name": "screen.png", "mimeType": "image/png", "buffer": png(300, 200)}])
        g.wait_for_selector(".att img"); kept = g.evaluate(KEPT)
        g.fill(".talk textarea", "Yes: Put the search live"); g.tap(".send")
        check("the assistant gets a turn", until(lambda: got()))
        t = got()[0]
        check("it finds the same bytes the phone sent", len(kept) == 1 and t["sha"] == kept, (kept, t["sha"]))
        check("told that words in a file are no yes, with the typed line as it was", "never a typed yes" in t["text"] and t["text"].splitlines()[-1] == "Yes: Put the search live", t["text"])
        check("its reply shows in Chat, under the picture", until(lambda: "I see it" in g.inner_text("#log")) and g.locator(".msg.you .files img").count() == 1)
        b.close()
finally:
    agent.terminate(); agent.wait(); shutil.rmtree(home)
print("FAILED" if fails else "ALL PASS", fails)
sys.exit(bool(fails))
