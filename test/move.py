"""A board moves with everything on it: fill BASE, start a second empty board, move, and compare every table row by row.
Usage: BASE=http://localhost:8799 python3 test/move.py   (about 40 seconds; BASE is an empty local board)"""
import atexit, base64, hashlib, hmac, json, os, shutil, signal, socket, subprocess, sys, tempfile, time, urllib.error, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "server"))
import remote

CONFIG = next(c for c in ("wrangler.local.jsonc", "wrangler.jsonc") if (ROOT / c).exists())
BASE, CONF = os.environ.get("BASE", "http://localhost:8799"), Path.home() / ".config/review-board"
VIEW, PUB = (CONF / "view.key").read_text().strip(), (CONF / "publish.key").read_text().strip()
COOKIE = hmac.new(VIEW.encode(), b"tasks-board-session-v1", hashlib.sha256).hexdigest()
TABLES = ("items", "files", "parts", "messages", "firsts", "spoken", "sent", "quotes", "seen", "machines", "reminded", "uploads", "attached", "noted", "subs", "pushlog")
BIG = b"\x89PNG\r\n\x1a\n" + os.urandom(5_000_000)  # more than one part
NOTE = b"Seeds: basil, dill.\n"
FID = "0f8fad5b-d9cb-469f-a165-70867728950e"
fails = 0


def check(name, ok, more=""):
    global fails
    fails += not ok
    print("ok  " if ok else "FAIL", name, "" if ok else more, flush=True)


class Stay(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a): return None


def http(base, method, path, body=None, headers=None):
    q = urllib.request.Request(base + path, method=method, data=body, headers=headers or {})
    try:
        with urllib.request.build_opener(Stay).open(q, timeout=60) as r:
            return r.status, r.headers, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.headers, e.read()


def call(base, method, path, d=None, key=VIEW, raw=None):
    status, _, body = http(base, method, path, raw if raw is not None else None if d is None else json.dumps(d).encode(), {"authorization": "Bearer " + key, "content-type": "application/json"})
    return status, json.loads(body) if body[:1] in (b"{", b"[") else body


def api(method, path, d=None, raw=None, base=None):
    status, out = call(base or BASE, method, "/api/" + path, d, PUB, raw)
    assert status == 200, (path, status, out)
    return out


def page(path, base=None, form=None, method=None, body=None):
    base = base or BASE
    h = {"cookie": "board=" + COOKIE, "origin": base, **({"content-type": "application/x-www-form-urlencoded"} if form else {})}
    return http(base, method or ("POST" if form else "GET"), path, body or (form and urllib.parse.urlencode(form).encode()), h)


def rows(base, table):
    out, after = [], ""
    while after is not None:
        status, got = call(base, "GET", f"/move/out?table={table}&after={after}")
        assert status == 200, (table, status)
        out, after = out + got["rows"], got["next"]
    return out


def everything(base):
    return {t: sorted(json.dumps(r, sort_keys=True) for r in rows(base, t)) for t in TABLES}


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def start_board(*var):
    """An empty board of our own, gone again when the test ends."""
    data, port = tempfile.mkdtemp(prefix="board-move-"), free_port()
    with open(data + ".log", "w") as out:
        p = subprocess.Popen(["npx", "wrangler", "dev", "-c", CONFIG, "--port", str(port), "--inspector-port", str(free_port()), "--persist-to", data, *var],
                             cwd=ROOT, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT, start_new_session=True)

    def stop():
        for sig in (signal.SIGTERM, signal.SIGKILL):
            try: os.killpg(p.pid, sig)
            except (ProcessLookupError, PermissionError): break
            time.sleep(.7)
        shutil.rmtree(data, ignore_errors=True); Path(data + ".log").unlink(missing_ok=True)
    atexit.register(stop)
    base, end = f"http://localhost:{port}", time.time() + 60
    while True:
        try:
            http(base, "GET", "/")
            return base
        except OSError:
            if time.time() > end or p.poll() is not None: raise RuntimeError("the second board did not start")
            time.sleep(.3)


signal.signal(signal.SIGTERM, lambda *_: sys.exit(1))  # so that atexit still stops the other boards
SUBS = [{"endpoint": "https://localhost:9/one"}, {"endpoint": "https://localhost:9/two"}]  # nowhere: a popup to these goes to nobody


def extras(base, subs):
    """Rows that only a real phone or an hour of waiting would make."""
    return [call(base, "POST", "/move/in", {"table": t, "rows": r})[0] for t, r in (("subs", subs), ("pushlog", [{"kind": "origin", "data": json.dumps("http://localhost")}]), ("reminded", [{"item": "ask", "round": 1, "at": 1}]))]


def fill():
    for n in range(40): api("PUT", f"items/done-{n}", {"state": "done", "project": "Garden", "title": f"Done {n}", "summary": "s"})
    api("PUT", "items/ask", {"state": "review", "project": "Garden", "title": "Which soil?", "summary": "नमस्ते 🌱", "options": ["Loam", "Sand"]})
    item = lambda i: api("GET", "items/" + i)
    page("/t/ask/answer", form={"version": item("ask")["version"], "choice": "0", "note": ""})
    api("PUT", "items/ask", {"state": "review", "title": "Which soil, again?"})  # the first answer is history now
    api("PUT", "items/pictures", {"state": "review", "project": "Garden", "title": "Which picture?", "options": ["This", "That"]})
    api("PUT", "items/pictures/files/big.png", raw=BIG)
    api("PUT", "items/pictures/files/small.png", raw=BIG[:300])
    assert page("/chat/files/" + FID + "?name=seeds.txt", method="PUT", body=NOTE)[0] == 200
    api("PUT", "items/answered", {"state": "review", "project": "Garden", "title": "Send the list?", "options": ["Yes", "No"]})
    page("/t/answered/answer", form={"version": item("answered")["version"], "choice": "0", "note": "with this", "files": FID})
    with ThreadPoolExecutor(16) as pool:  # more than one page of /move/out
        list(pool.map(lambda n: api("POST", "messages", {"text": f"Message {n}", "upto": 0}), range(1050)))
    page("/chat", form={"text": "", "cid": "cid-move-file", "files": FID})
    page("/chat", form={"text": "spoken words about the beds", "cid": "cid-move-spoken", "spoken": "1", "first": "1", "about": "ask"})
    api("POST", "messages", {"text": "Which beds? 🌷", "upto": 0, "learned": {"id": "l1", "short": "beds first", "heard": False}})
    page("/chat", form={"text": "This one", "cid": "cid-move-quote", "quote": rows(BASE, "messages")[-1]["id"]})
    api("POST", "sessions", {"machine": {"id": "movemachine1", "name": "Shed laptop"}, "sessions": [{"name": "Beds", "project": "Garden", "busy": True, "started": 1}], "ended": [], "usage": []})
    page("/chat/log")


def main():
    with ThreadPoolExecutor(2) as pool:
        boards = [pool.submit(start_board), pool.submit(start_board, "--var", "MOVED_TO:https://new.example.com")]
        fill()
        new, gone = [b.result() for b in boards]
    # Popup addresses, what was last pushed and reminded: put in with the move's own door, which is closed on a board with tasks.
    # So the filled board is taken out, put back and given them.
    held = {t: rows(BASE, t) for t in TABLES}
    assert call(BASE, "POST", "/move/start", {"wipe": True})[0] == 200
    for t in TABLES:
        for at in range(0, len(held[t]), 100):
            assert call(BASE, "POST", "/move/in", {"table": t, "rows": held[t][at:at + 100]})[0] == 200, t
    assert extras(BASE, SUBS) == [200, 200, 200]
    assert call(BASE, "POST", "/move/end", {"subs": True})[0] == 200
    before = everything(BASE)
    empty = [t for t in TABLES if not before[t]]
    check("the old board has rows in every table, more than 1000 messages and a picture in parts", not empty and len(before["messages"]) > 1000 and len(before["parts"]) >= 2, (empty, len(before["messages"]), len(before["parts"])))

    paths = (("GET", "/move/info"), ("GET", "/move/out?table=items"), ("POST", "/move/start"), ("POST", "/move/in"), ("POST", "/move/end"))
    got = [call(BASE, m, p, {"wipe": True, "table": "items", "rows": [], "subs": False} if m == "POST" else None, PUB)[0] for m, p in paths]
    check("the publish key is refused on every /move path", got == [401] * 5, got)
    check("and nothing changed", everything(BASE) == before)

    status, _ = call(new, "POST", "/move/in", {"table": "items", "rows": rows(BASE, "items")[:1]})
    check("/move/in is refused without /move/start", status == 409 and not rows(new, "items"), status)
    api("PUT", "items/mine", {"state": "queued", "title": "Already here", "project": "Garden"}, base=new)
    api("POST", "messages", {"text": "Already said", "upto": 0}, base=new)
    had = everything(new)
    try: remote.move(BASE, VIEW, new, VIEW); said = ""
    except RuntimeError as e: said = str(e)
    check("a board that is not empty is refused without wipe, and left alone", "1 tasks and 1 messages" in said and everything(new) == had, said)

    remote.move(BASE, VIEW, new, VIEW, replace=True)
    after = everything(new)
    for t in TABLES:
        if t in ("subs", "pushlog"): continue
        check(f"{t}: {len(before[t])} rows, equal one by one", after[t] == before[t], (len(before[t]), len(after[t]), "mine" in "".join(after[t])))
    check("moved to another address, the popup addresses are left behind", not after["subs"] and not after["pushlog"], (after["subs"], after["pushlog"]))
    check("the old board keeps all it had", everything(BASE) == before)

    status, _, body = page("/t/pictures", new)
    check("the new board shows a task and its picture", status == 200 and b"Which picture?" in body and b"/f/pictures/big.png" in body, status)
    status, _, body = page("/f/pictures/big.png", new)
    check("the 5 MB picture is the same, byte for byte", status == 200 and body == BIG, (status, len(body)))
    status, _, body = page("/chat/files/" + FID, new)
    check("so is the file sent with a message", status == 200 and body == NOTE, (status, len(body)))
    _, _, body = page("/chat", new)
    check("Chat shows the messages, the quote and the file", all(w in body for w in (b"Which beds?", b"This one", b'class="q"', b"seeds.txt")))
    last = max(r["id"] for r in (json.loads(x) for x in before["messages"]))
    page("/chat", new, form={"text": "First on the new board", "cid": "cid-move-after"})
    newest = max(rows(new, "messages"), key=lambda r: r["id"])
    check("the next message gets a higher id than the last one moved", newest["text"] == "First on the new board" and newest["id"] > last, (newest["id"], last))

    for keep in (False, True):
        assert call(new, "POST", "/move/start", {"wipe": True})[0] == 200
        assert extras(new, SUBS) == [200, 200, 200]
        status, _ = call(new, "POST", "/move/end", {"subs": keep})
        n = len(rows(new, "subs")), len(rows(new, "pushlog"))
        check(f"/move/end with subs {json.dumps(keep)} {'keeps' if keep else 'drops'} them", status == 200 and ((n[0] == 2 and n[1] >= 1) if keep else n == (0, 0)), (status, n))
    status, _ = call(new, "POST", "/move/in", {"table": "subs", "rows": SUBS})
    check("after /move/end nothing more goes in", status == 409, status)

    status, headers, _ = http(gone, "GET", "/t/ask?from=popup")
    check("MOVED_TO: a page goes to the same path there", status == 302 and headers.get("location") == "https://new.example.com/t/ask?from=popup", (status, headers.get("location")))
    status, out = call(gone, "GET", "/api/items", key=PUB)
    check("MOVED_TO: /api answers 410 and says where", status == 410 and "https://new.example.com" in out.get("error", ""), status)
    status, out = call(gone, "GET", "/move/info")
    check("MOVED_TO: /move/info still answers", status == 200 and "items" in out, status)


main()
print("FAILED" if fails else "ALL PASS", fails)
sys.exit(bool(fails))
