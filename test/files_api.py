"""Files in Chat and in answers, at the server: what is taken, what comes back, who may ask, and what is left after a while. Needs an empty local board.
Usage: BASE=http://localhost:8799 python3 test/files_api.py
Also reads src/index.js and asks SQLite how it would run the queries for files (no board needed for that).
Pruning: start wrangler dev with --var FILE_DAYS:0.0002 --var FILE_TOTAL:3000000, then python3 test/files_api.py prune"""
import hashlib, hmac, json, os, re, socket, sqlite3, sys, time, urllib.error, urllib.parse, urllib.request, uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

BASE, CONF = os.environ.get("BASE", "http://localhost:8799"), Path.home() / ".config/review-board"
assert "localhost" in BASE, "local board only"
KEY = (CONF / "publish.key").read_text().strip()
COOKIE = "board=" + hmac.new((CONF / "view.key").read_text().strip().encode(), b"tasks-board-session-v1", hashlib.sha256).hexdigest()
PNG = b"\x89PNG\r\n\x1a\n" + b"\0" * 40
fails = 0


def check(name, ok, more=""):
    global fails
    fails += not ok
    print("ok  " if ok else "FAIL", name, "" if ok else str(more)[:300])


class Stay(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a): return None


def ask(method, path, data=None, headers={}):
    q = urllib.request.Request(BASE + path, method=method, data=data, headers=headers)
    try:
        r = urllib.request.build_opener(Stay).open(q, timeout=40)
    except urllib.error.HTTPError as e:
        r = e
    return r.status, r.headers, r.read()


def page(method, path, data=None, origin=BASE, cookie=COOKIE, **h):
    return ask(method, path, data, {**({"cookie": cookie} if cookie else {}), **({"origin": origin} if origin else {}), **h})


def put(body, name="a.png", fid=None, more="&w=3&h=2", **k):
    fid = fid or str(uuid.uuid4())
    return fid, page("PUT", f"/chat/files/{fid}?name={urllib.parse.quote(name)}{more}", body, **k)[0]


def get(fid, **h): return page("GET", "/chat/files/" + fid, **h)
def laptop(fid, **h): return ask("GET", "/api/uploads/" + fid, headers={"authorization": "Bearer " + KEY, **h})


def api(method, path, d=None):
    s, _, b = ask(method, "/api/" + path, d and json.dumps(d).encode(), {"authorization": "Bearer " + KEY})
    return json.loads(b or b"null")


def inbox():
    out = []
    while more := api("GET", f"messages?after={out[-1]['id'] if out else 0}"): out += more
    return out


def form(path, **f):
    return page("POST", path, urllib.parse.urlencode(f).encode(), **{"content-type": "application/x-www-form-urlencoded"})


def send(text="", files=(), **k):
    return form("/chat", text=text, files=",".join(files), cid=k.pop("cid", str(uuid.uuid4())), **k)


def meta_of(fid):
    return next((f for m in inbox() for f in m["files"] if f["id"] == fid), None)


def types():
    for label, body, name, kind, saved in [
        ("png named .txt", PNG, "shot.txt", "image/png", "shot.png"),
        ("jpeg", b"\xff\xd8\xff\xe0" + b"\0" * 20, "p.jpeg", "image/jpeg", "p.jpeg"),
        ("gif", b"GIF89a" + b"\0" * 20, "g", "image/gif", "g.gif"),
        ("webp", b"RIFF\x20\0\0\0WEBPVP8 " + b"\0" * 20, "w.png", "image/webp", "w.webp"),
        ("mp4", b"\0\0\0\x18ftypisom" + b"\0" * 20, "clip.MP4", "video/mp4", "clip.mp4"),
        ("m4v", b"\0\0\0\x18ftypM4V " + b"\0" * 20, "clip.m4v", "video/mp4", "clip.m4v"),
        ("mov", b"\0\0\0\x14ftypqt  " + b"\0" * 20, "clip.mp4", "video/quicktime", "clip.mov"),
        ("webm", b"\x1a\x45\xdf\xa3" + b"\0" * 20, "r.webm", "video/webm", "r.webm"),
        ("pdf", b"%PDF-1.7\n\0\xff", "Q3 bill (final).pdf", "application/pdf", "Q3-bill--final-.pdf"),
        ("plain text keeps .md", "naïve notes\n".encode(), "notes.md", "text/plain", "notes.md"),
        ("html named .png is text", b"<html><script>alert(1)</script>", "x.png", "text/plain", "x.txt"),
        ("svg is text", b"<svg xmlns='http://www.w3.org/2000/svg' onload='x()'/>", "logo.svg", "text/plain", "logo.txt"),
        ("a nasty name", PNG, "../../x\n[yes].png", "image/png", "x--yes-.png"),
        ("no name", PNG, "", "image/png", "file.png"),
        ("a long name", PNG, "a" * 90 + ".png", "image/png", "a" * 56 + ".png"),
    ]:
        fid, s = put(body, name)
        send("t", [fid])
        m, (g, h, back) = meta_of(fid), get(fid)
        check(f"{label}: taken, typed by its content, named {saved[:20]}", s == 200 and m == {"id": fid, "name": saved, "type": kind, "size": len(body), "w": 3, "h": 2, "gone": False}, (s, m))
        dis = h.get("content-disposition", "")
        shown = kind.startswith(("image/", "video/"))
        check(f"{label}: served back the same, {'inline' if shown else 'as a download'}", g == 200 and back == body and not dis.startswith("attachment") if shown else
              g == 200 and back == body and dis == f'attachment; filename="{saved}"' and h["content-type"] == ("text/plain; charset=utf-8" if kind == "text/plain" else kind), (g, dict(h)))
    for label, body, want in [("heic", b"\0\0\0\x18ftypheic" + b"\0" * 20, 415), ("avif", b"\0\0\0\x1cftypavif" + b"mif1" * 4, 415), ("binary junk", b"\x7fELF\x02\x01\x01\0" + bytes(range(256)), 415),
                              ("text with a NUL", b"a\0b", 415), ("not UTF-8", b"caf\xe9", 415), ("empty", b"", 400), ("over 25 MB", PNG + b"\0" * 25_000_000, 413)]:
        fid, s = put(body)
        check(f"{label}: {want} and nothing kept", s == want and get(fid)[0] == 404, s)
    check("an id that is not a UUID is not taken", put(PNG, fid="nope")[1] == 404 and put(PNG, fid=str(uuid.uuid4()).upper())[1] == 404)


def routes():
    big = PNG + os.urandom(4_500_000)
    fid, s = put(big, "big.png")
    check("a file above 2 MB, the same bytes through both ways", s == 200 and get(fid)[2] == big and laptop(fid)[2] == big, s)
    for who, f in (("page", get), ("laptop", laptop)):
        g, h, b = f(fid, range="bytes=1899990-1900009")
        check(f"{who}: a range over a part's end", g == 206 and b == big[1899990:1900010] and h["content-range"] == f"bytes 1899990-1900009/{len(big)}", (g, h.get("content-range")))
    h = get(fid)[1]
    check("no-store, nosniff, ranges", "no-store" in h["cache-control"] and "max-age" not in h["cache-control"] and h["x-content-type-options"] == "nosniff" and h["accept-ranges"] == "bytes", dict(h))
    check("same fid again: ok and nothing changes", put(b"other words", "o.txt", fid=fid)[1] == 200 and get(fid)[2] == big)
    check("unknown: 404 both ways", get(str(uuid.uuid4()))[0] == 404 and laptop(str(uuid.uuid4()))[0] == 404)
    check("no cookie: 401 for PUT and GET", put(PNG, cookie="")[1] == 401 and get(fid, cookie="")[0] == 401)
    check("the laptop route needs the key", ask("GET", "/api/uploads/" + fid)[0] == 401 and ask("GET", "/api/uploads/" + fid, headers={"cookie": COOKIE})[0] == 401)
    other, s = put(PNG, origin="https://example.com")
    check("wrong or no origin: 403 for PUT and POST", s == 403 and put(PNG, origin="")[1] == 403 and get(other)[0] == 404 and page("POST", "/chat", b"text=x", origin="https://example.com")[0] == 403)
    check("uploads do not come out through /f/", page("GET", f"/f/up:{fid}/file")[0] == 404 and page("GET", f"/f/up%3A{fid}/file")[0] == 404)
    csp = page("GET", "/chat")[1]["content-security-policy"]
    check("previews may use blob:", "img-src 'self' blob:" in csp and "media-src 'self' blob:" in csp, csp)


def chat():
    a, b = put(PNG, "a.png")[0], put(b"two", "b.txt")[0]
    cid, before = str(uuid.uuid4()), len(inbox())
    s, _, body = send("", [a], cid=cid)
    m = inbox()[-1]
    check("a file and no text is a message", s == 200 and len(inbox()) == before + 1 and m["text"] == "" and [f["id"] for f in m["files"]] == [a], (s, m))
    s = send("", [a], cid=cid)[0]
    check("the same cid again: ok, one message", s == 200 and len(inbox()) == before + 1 and len(inbox()[-1]["files"]) == 1, s)
    gone = str(uuid.uuid4())
    s, _, body = send("look", [a, gone])
    check("an unknown fid: 409, says which, nothing saved", s == 409 and json.loads(body) == {"missing": [gone]} and len(inbox()) == before + 1, (s, body))
    check("a cid already saved answers ok first", send("", [gone], cid=cid)[0] == 200)
    send("two of them", [b, a])
    check("two files keep their order", [f["id"] for f in inbox()[-1]["files"]] == [b, a], inbox()[-1])
    check("a message without files has an empty list", send("just words")[0] == 200 and inbox()[-1]["files"] == [])
    first = next(x for x in inbox() if x["text"] == "two of them")
    send("about that", quote=str(first["id"]))
    check("a quote carries the files of the quoted message", [f["name"] for f in inbox()[-1]["quote"]["files"]] == ["b.txt", "a.png"], inbox()[-1]["quote"])
    api("PUT", "items/f-yes", {"state": "building", "title": "Search", "yes": "Put the search live", "silent": True})
    send("Put the search live.", [a])
    check("the typed words with a file still count as typed", api("GET", "items/f-yes").get("typed"), api("GET", "items/f-yes"))
    api("DELETE", "items/f-yes")


def answers():
    made = {"f-one": {"options": ["Yes", "No"]}, "f-two": {}}
    for i, more in made.items(): api("PUT", "items/" + i, {"title": "Which logo?", "silent": True, **more})
    def answer(i, **f): return form(f"/t/{i}/answer", version=api("GET", "items/" + i)["version"], **f)
    gone = str(uuid.uuid4())
    s, _, body = answer("f-one", note="keep these words", files=gone)
    check("an unknown file in an answer: the page says so, keeps the note, saves nothing", s == 409 and b'class="error"' in body and b"keep these words" in body and api("GET", "items/f-one")["state"] == "review", (s, api("GET", "items/f-one")["state"]))
    check("nothing at all is still refused", answer("f-one")[0] == 400)
    a, b = put(PNG, "logo.png")[0], put(b"notes", "n.txt")[0]
    s = answer("f-one", files=a)[0]
    s2 = answer("f-two", choice="", note="this one", files=f"{b},{a}")[0]
    check("an answer may be only a file", s == 303 and s2 == 303, (s, s2))
    time.sleep(8.5)
    one, two = api("POST", "claim", {"id": "f-one", "by": "test"}), api("POST", "claim", {"id": "f-two", "by": "test"})
    check("claimed: answer.files has the meta without gone", one["answer"]["files"] == [{"id": a, "name": "logo.png", "type": "image/png", "size": len(PNG), "w": 3, "h": 2}], one["answer"])
    check("two files in order, and the item read later has them", [f["id"] for f in two["answer"]["files"]] == [b, a] and api("GET", "items/f-two")["answer"]["files"] == two["answer"]["files"], two["answer"])
    api("PUT", "items/f-three", {"title": "Words only", "silent": True})
    answer("f-three", note="fine")
    time.sleep(8.5)
    check("no files, no files field", "files" not in api("GET", "items/f-three")["answer"])
    for i in [*made, "f-three"]: api("DELETE", "items/" + i)


# A big file is saved part by part, so whatever goes wrong halfway may leave nothing that looks like a file.
def parts():
    PART = 1_900_000
    late = b"a" * PART + b"\0" + b"a" * 10
    check("a bad byte in a later part still refuses the file", put(late, "log.txt")[1] == 415 and put(b"a" * PART + b"\xff\xfe", "log.txt")[1] == 415)
    cross = b"a" * (PART - 1) + "\u20ac".encode() + b"b" * 10
    fid, s = put(cross, "log.txt")
    check("a letter split over two parts is fine", s == 200 and get(fid)[2] == cross, s)
    check("half a letter at the end is not", put(b"abc" + "\u20ac".encode()[:2], "log.txt")[1] == 415)
    for size in (PART, 2 * PART, 2 * PART + 1):
        body = PNG + os.urandom(size - len(PNG)); fid, s = put(body)
        check(f"{size} bytes come back whole", s == 200 and get(fid)[2] == body and laptop(fid)[2] == body, s)
    fid, body = str(uuid.uuid4()), PNG + os.urandom(6_000_000)
    u = urllib.parse.urlparse(BASE); c = socket.create_connection((u.hostname, u.port), timeout=20)
    c.sendall((f"PUT /chat/files/{fid}?name=a.png HTTP/1.1\r\nHost: {u.netloc}\r\nOrigin: {BASE}\r\nCookie: {COOKIE}\r\nContent-Length: {len(body)}\r\n\r\n").encode() + body[:4_500_000])
    time.sleep(1); c.close(); time.sleep(1)
    check("cut off halfway: no file, and a message can't name it", get(fid)[0] == 404 and send("half", [fid])[0] == 409, get(fid)[0])
    check("sent again it is whole", put(body, fid=fid)[1] == 200 and get(fid)[2] == body)
    fid = str(uuid.uuid4())
    with ThreadPoolExecutor(3) as p: got = list(p.map(lambda _: put(body, fid=fid)[1], range(3)))
    check("three tries at the same moment leave one whole file", got == [200] * 3 and get(fid)[2] == body and laptop(fid)[2] == body, got)


def prune():
    two = lambda: PNG + os.urandom(2_000_000)
    a = put(two(), "old.png")[0]; send("old", [a])
    b = put(two(), "new.png")[0]; send("new", [b])
    check("over the total: the oldest body goes, the newer stays", get(a)[0] == 404 and laptop(a)[0] == 404 and get(b)[0] == 200, (get(a)[0], get(b)[0]))
    check("its message still has it, marked gone", meta_of(a) and meta_of(a)["gone"] and meta_of(a)["name"] == "old.png" and not meta_of(b)["gone"], meta_of(a))
    time.sleep(19)
    check("past the days: gone too", meta_of(b)["gone"] and get(b)[0] == 404, meta_of(b))
    check("a gone file can still be sent along", send("again", [b])[0] == 200)


# Cloudflare counts every row read, and Chat and the laptop ask every few seconds. So: how does SQLite run each query for files?
def plans():
    src = (Path(__file__).resolve().parent.parent / "src/index.js").read_text()
    db = sqlite3.connect(":memory:")
    db.executescript("".join(re.findall(r"CREATE (?:TABLE|INDEX) IF NOT EXISTS[^`]*?;", src)))
    plan = lambda q: " | ".join(r[3] for r in db.execute("EXPLAIN QUERY PLAN " + q, [1] * q.count("?")))
    one = lambda start: next(q for q in re.findall(r'"((?:SELECT|DELETE)[^"]*)"', src) if q.startswith(start))
    chat = plan(one("SELECT a.message, u.*"))
    check("Chat's files: a range of attached's key, then uploads by key", re.search(r"SEARCH a .*message>\?", chat) and re.search(r"SEARCH u .*id=\?", chat) and "SCAN" not in chat, chat)
    quote = plan(one("SELECT u.* FROM attached"))
    check("one message's files: by key", "SCAN" not in quote, quote)
    for q in ("SELECT id, body FROM uploads WHERE used = 0", "SELECT coalesce(sum(size)", "SELECT id, size, at, body FROM uploads"):
        p = plan(one(q))
        check(f"tidying up reads an index, not the table: {q[:30]}", "COVERING INDEX uploads_" in p, p)
    inbox = src[src.index("  inbox(after, machine, learn = false, update = false, first = false) {"):src.index("  setBusy(")]
    check("the laptop's look: files only for a message that is new, tidying held back by the clock first", inbox.count("filesOf") == 1 and ".map((m) => ({ ...m, q: this.quoteOf(m.id), files: this.filesOf(m.id) }))" in inbox
          and re.search(r"prune\(\) \{\s*const test = [^\n]*\n\s*if \(!test && now - pruned < HOUR\) return;", src), inbox)
    print("     ", chat)


for part in ([prune] if sys.argv[1:] == ["prune"] else [plans, types, parts, routes, chat, answers]): part()
print("FAILED" if fails else "ALL PASS", fails)
sys.exit(bool(fails))
