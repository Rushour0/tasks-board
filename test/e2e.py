"""End-to-end check of the board. Usage: BASE=http://localhost:8799 python3 test/e2e.py"""
import json, os, re, subprocess, tempfile, time, urllib.error, urllib.parse, urllib.request
from pathlib import Path

BASE = os.environ.get("BASE", "http://localhost:8799")
CONF = Path.home() / ".config/review-board"
VIEW, PUB = (CONF / "view.key").read_text().strip(), (CONF / "publish.key").read_text().strip()
CLI = str(Path(__file__).resolve().parent.parent / "bin/review")
ID = f"e2e-check-{os.getpid()}"
fails = 0


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a): return None


opener = urllib.request.build_opener(NoRedirect)


def http(method, path, data=None, **headers):
    body = urllib.parse.urlencode(data).encode() if isinstance(data, dict) else data
    req = urllib.request.Request(BASE + path, data=body, method=method, headers={"User-Agent": "review-e2e", **{k.replace("_", "-"): v for k, v in headers.items()}})
    for attempt in range(6):
        try:
            r = opener.open(req, timeout=8 if len(body or b"") < 100_000 else 40)
            break
        except urllib.error.HTTPError as e:
            r = e
            break
        except (urllib.error.URLError, TimeoutError) as e:  # a dropped connection: repeat what is safe to repeat
            if attempt == 5 or not ("handshake" in str(e) or method in ("GET", "PUT", "DELETE")):
                raise
    return r.status, r.read(), r.headers


def check(name, ok):
    global fails
    fails += not ok
    print("ok  " if ok else "FAIL", name)


def cli(*a, stdin=None):
    r = subprocess.run([CLI, *a], input=stdin, capture_output=True, text=True, env={**os.environ, "REVIEW_BOARD_URL": BASE, "REVIEW_SILENT": "1"})
    if "could not reach" in r.stderr:  # say so here, not as a puzzling failure ten steps later
        raise SystemExit(f"The connection failed at: review {' '.join(a[:2])}\n{r.stderr}")
    return r


check("board is locked", http("GET", "/")[0] == 401)
check("item is locked", http("GET", f"/t/{ID}")[0] == 401)
check("wrong key refused", http("GET", "/login/nope")[0] == 401)
check("wrong cookie refused", http("GET", "/", Cookie="board=abc")[0] == 401)
s, b, h = http("GET", "/api/items")
check(f"api without key refused ({s} {b[:120] if s != 401 else ''})", s == 401)
check("view key cannot publish", http("GET", "/api/items", Authorization="Bearer " + VIEW)[0] == 401)
s, _, h = http("GET", "/login/" + VIEW)
cookie = h["set-cookie"].split(";")[0]
check("sign-in link works", s == 303 and "HttpOnly" in h["set-cookie"] and "Secure" in h["set-cookie"])

try:
    png = Path(tempfile.mkdtemp()) / "shot.png"
    png.write_bytes(bytes.fromhex("89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4890000000d49444154789c6360f8cfc000000301010018dd8db00000000049454e44ae426082"))
    md = "## Look\n\n<script>alert(1)</script>\n\n[bad](javascript:alert(1)) [good](https://example.com)\n\n| a | b |\n|---|---|\n| 1 | 2 |\n\n![pic](shot.png)\n"
    research = png.with_name("research.md")
    research.write_text("Checked [the docs](https://example.com). " + "Evidence line. " * 30)
    ask = ("ask", ID, "--small", "--title", "Check <b>me</b>", "--summary", "S", "--project", "Board test", "--body-file", "-", "--option", "No", "--option", "Yes", "--pick", "2", "--why", "It is <i>safe</i>", "--research-file", str(research), "--image", str(png))
    lazy = cli("ask", ID, "--title", "Do it?", "--option", "Yes", "--option", "No")
    check("ask without a pick and research is refused", lazy.returncode != 0 and "--pick" in lazy.stderr and "--research-file" in lazy.stderr)
    r = cli(*ask, stdin=md)
    check("ask prints the link", r.stdout.strip() == f"{BASE}/t/{ID}")
    print("     ", r.stderr.strip())
    item = json.loads(http("GET", f"/api/items/{ID}", Authorization="Bearer " + PUB)[1])
    if item["session"]: check("session is recorded", True)
    else: print("skip session is recorded: run this from inside a Claude session to check it")
    s, b, h = http("GET", f"/t/{ID}", Cookie=cookie)
    b = b.decode()
    check("item page renders", s == 200 and "<table>" in b and f'src="/f/{ID}/shot.png"' in b and f'href="/f/' not in b and 'href="https://example.com"' in b)
    check("the project asking is named", re.search(r'class="from".*?Board test asks.*?<h1>', b, re.S) is not None)
    check("html and js links are inert", "<script>alert" not in b and "<i>safe" not in b and "javascript:" not in b and "<b>me" not in b)
    check("suggested answer comes first, with its reason", b.index('class="opt pick"') < b.index('class="opt"') and b.index("Suggested: It is") < b.index(">No<") and "What was checked" in b)
    look = lambda: http("GET", f"/t/{ID}", Cookie=cookie)[1].decode()
    facts = lambda: re.findall(r"<dt>(.*?)</dt><dd(?: class=\"(\w+)\")?>(.*?)</dd>", look())
    check("a plain question has no facts box", 'class="facts"' not in b and "Not checked" not in b)
    r = cli(*ask, "--tests", "36 of 36 pass", "--size", "3 files, +42 -18", "--risk", "Slow on <b>old</b> phones", "--undo", "Undo the merge", stdin=md)
    check("four facts show in order, as text", r.returncode == 0 and facts() == [("Tests", "good", "36 of 36 pass"), ("Size", "", "3 files, +42 -18"), ("Risk", "risk", "Slow on &lt;b&gt;old&lt;/b&gt; phones"), ("Undo", "", "Undo the merge")])
    check("they sit above the answers", look().index('class="facts"') < look().index('class="opt pick"'))
    cli(*ask, "--tests", "35 of 36 pass", "--risk", "Nothing found", stdin=md)
    check("asking again drops the old facts, and a missing one says so", facts() == [("Tests", "risk", "35 of 36 pass"), ("Size", "none", "Not checked"), ("Risk", "", "Nothing found"), ("Undo", "none", "Not checked")])
    bad = [cli(*ask, *f, stdin=md) for f in (("--tests", "all good"), ("--tests", "37 of 36 pass"), ("--tests", "0 of 0 pass"), ("--undo", "x" * 33), ("--risk", " "))]
    check("vague or long facts are refused", all(r.returncode and "not sent" in r.stderr for r in bad))
    hint = lambda *f: cli("ask", ID, "--title", "Merge the new search?", "--small", *ask[5:], *f, stdin=md)
    check("a change with no facts is still sent, with a reminder", hint().stdout.strip() == f"{BASE}/t/{ID}" and "--undo" in hint().stderr and "--undo" not in hint("--tests", "No tests").stderr)
    cli(*ask, stdin=md)
    check("asking again without facts removes the box", 'class="facts"' not in look())
    one, two = png.with_name("a.png"), png.with_name("b.png")
    one.write_bytes(png.read_bytes()); two.write_bytes(png.read_bytes())
    base = [x for x in ask[:-2]]
    check("a comparison needs both sides", "one --proposed" in cli(*base, "--now", str(one), stdin=md).stderr)
    one.with_name("today.png").write_bytes(png.read_bytes())
    check("an unlabelled comparison is refused", "--now or --proposed" in cli(*base, "--image", str(one.with_name("today.png")), stdin=md).stderr)
    cli(*base, "--now", str(one), "--proposed", str(two), stdin=md)
    c = http("GET", f"/t/{ID}", Cookie=cookie)[1].decode()
    check("pictures are labelled Now and Proposed", re.search(r'see/a\.png"[^>]*><b>Now</b>.*see/b\.png"[^>]*><b>Proposed</b>', c, re.S) is not None)
    c = http("GET", f"/t/{ID}/see/b.png", Cookie=cookie)[1].decode()
    check("the full picture keeps its label and flips", "<b>Proposed</b>" in c and "Show now" in c and f"/t/{ID}/see/a.png" in c)
    big = os.urandom(4_300_000)
    check("a long video uploads", http("PUT", f"/api/items/{ID}/files/clip.mp4", big, Authorization="Bearer " + PUB)[0] == 200)
    s, f, h = http("GET", f"/f/{ID}/clip.mp4", Cookie=cookie)
    check("it comes back whole", s == 200 and f == big and h["content-type"] == "video/mp4")
    s, f, h = http("GET", f"/f/{ID}/clip.mp4", Cookie=cookie, Range="bytes=1899990-3800010")
    check("a player can read a range across parts", s == 206 and f == big[1899990:3800011] and h["content-range"] == f"bytes 1899990-3800010/{len(big)}")
    s, f, h = http("GET", f"/f/{ID}/clip.mp4", Cookie=cookie, Range="bytes=0-1")
    check("the iPhone probe gets two bytes", s == 206 and f == big[:2])
    check("past the end is refused", http("GET", f"/f/{ID}/clip.mp4", Cookie=cookie, Range="bytes=9999999-")[0] == 416)
    check("video is locked", http("GET", f"/f/{ID}/clip.mp4")[0] == 401)
    item = json.loads(http("GET", f"/api/items/{ID}", Authorization="Bearer " + PUB)[1])
    s, f, h = http("GET", f"/f/{ID}/shot.png", Cookie=cookie)
    check("image serves", s == 200 and f == png.read_bytes() and h["content-type"] == "image/png")
    check("image is locked", http("GET", f"/f/{ID}/shot.png")[0] == 401)
    check("secrets are refused", "key, token" in cli("task", ID, "--project", "Board test", "--title", "x", "--state", "queued", "--summary", "ghp_" + "a" * 36).stderr)
    form = {"version": item["version"], "choice": "1", "note": "go <i>on</i>"}
    path = f"/t/{ID}/answer"
    check("publish key cannot answer", http("POST", path, form, Origin=BASE, Authorization="Bearer " + PUB)[0] == 401)
    check("api cannot set answered", http("PUT", f"/api/items/{ID}", b'{"state":"answered"}', Authorization="Bearer " + PUB)[0] == 400)
    check("other sites cannot answer", http("POST", path, form, Origin="https://evil.example", Cookie=cookie)[0] == 403)
    check("empty answer refused", http("POST", path, {"version": item["version"], "note": ""}, Origin=BASE, Cookie=cookie)[0] == 400)
    s, b, _ = http("POST", path, {**form, "version": 0}, Origin=BASE, Cookie=cookie)
    check("stale answer refused, note kept", s == 409 and b"go &lt;i&gt;on" in b)
    check("wait times out without an answer", cli("wait", ID, "--timeout", "0").returncode == 3)
    api = lambda: json.loads(http("GET", f"/api/items/{ID}", Authorization="Bearer " + PUB)[1])
    s, _, h = http("POST", path, form, Origin=BASE, Cookie=cookie)
    check("answer moves on to the next one", s == 303 and h["location"].startswith(f"/?sent={ID}"))
    check("a double tap is harmless", http("POST", path, form, Origin=BASE, Cookie=cookie)[0] == 303)
    check("undo is offered", f'action="/t/{ID}/undo"'.encode() in http("GET", h["location"], Cookie=cookie)[1])
    check("sessions cannot see it during the undo time", api()["state"] == "review" and api()["answer"] is None)
    check("other sites cannot undo", http("POST", f"/t/{ID}/undo", {"a": "1"}, Origin="https://evil.example", Cookie=cookie)[0] == 403)
    check("undo reopens it", http("POST", f"/t/{ID}/undo", {"a": "1"}, Origin=BASE, Cookie=cookie)[0] == 303 and len(re.findall(rb'name="choice" value="\d"', http("GET", f"/t/{ID}", Cookie=cookie)[1])) == 2)
    form["version"] = api()["version"]
    w = subprocess.Popen([CLI, "wait", ID, "--every", "1", "--timeout", "30"], stdout=subprocess.PIPE, text=True, env={**os.environ, "REVIEW_BOARD_URL": BASE})
    time.sleep(1.5)
    check("answer saves", http("POST", path, form, Origin=BASE, Cookie=cookie)[0] == 303)
    out = json.loads(w.communicate(timeout=30)[0])
    claim = lambda by: http("POST", "/api/claim", json.dumps({"id": ID, "by": by}).encode(), Authorization="Bearer " + PUB)[0]
    check("an answer is taken once", claim("someone-else") == 409 and api()["state"] == "building")
    check("taking needs the key", http("POST", "/api/claim", b"{}")[0] == 401 and http("GET", "/api/answers")[0] == 401)
    check("waiting session gets the answer", out["choice"] == "Yes" and out["note"] == "go <i>on</i>")
    check("a typed answer has no spoken mark", "spoken" not in out)
    t = http("GET", f"/t/{ID}", Cookie=cookie)[1].decode()
    check("picked up shows on the page", 'aria-current="step"' in t and t.index("You said") < t.index("go &lt;i&gt;on") and re.search(r'aria-current="step">.*?</svg>Working', t) is not None)
    t = http("GET", "/all?project=Board%20test", Cookie=cookie + "; layout=list")[1].decode()
    check("the list can show one project", t.count('class="card ') == 1 and f'/t/{ID}"' in t)
    t = http("GET", "/all", Cookie=cookie + "; layout=list")[1].decode()
    # It was answered, so it was asked for: it stands in that group, above Working.
    check("the list shows where it stands, one line without my answer", "go &lt;i&gt;on" not in t and t.index('id="asked"') < t.index(f'/t/{ID}"') < t.index('id="lane1"'))
    check("too late to undo once picked up", http("POST", f"/t/{ID}/undo", {"a": "1"}, Origin=BASE, Cookie=cookie)[0] == 409)
    cli(*ask, stdin=md)
    again = json.loads(http("GET", f"/api/items/{ID}", Authorization="Bearer " + PUB)[1])
    check("asking again reopens and keeps history", again["state"] == "review" and again["answer"] is None and len(again["history"]) == 1)
    form = {"version": again["version"], "choice": "", "note": "ask George", "spoken": "1"}
    w = subprocess.Popen([CLI, "wait", ID, "--every", "1", "--timeout", "30"], stdout=subprocess.PIPE, text=True, env={**os.environ, "REVIEW_BOARD_URL": BASE})
    http("POST", path, form, Origin=BASE, Cookie=cookie); out = json.loads(w.communicate(timeout=40)[0])
    check("a spoken answer tells the waiting session that names may be wrong", out["note"] == "ask George" and "misheard" in out["spoken"] and "no yes" in out["spoken"])
    cli(*ask, stdin=md)
    http("POST", path, {"version": api()["version"], "choice": "1", "note": "", "spoken": "1"}, Origin=BASE, Cookie=cookie); time.sleep(8.5)
    check("a tapped answer with no words is not spoken", api()["answer"]["choice"] == "Yes" and "spoken" not in api()["answer"])
    cli(*ask, stdin=md)
    check("board lists it", f'/t/{ID}"'.encode() in http("GET", "/all", Cookie=cookie + "; layout=list")[1])
    cli(*[f"{ID}-b" if x == ID else x for x in ask], stdin=md)
    near = lambda i: dict(re.findall(r' data-(prev|next)="/t/([a-z0-9-]+)"', http("GET", f"/t/{i}", Cookie=cookie)[1].decode()))
    first, last = near(ID).get("next"), near(f"{ID}-b").get("prev")  # another session may ask something in between
    check("a swipe leads to the neighbouring question", (first, last) == (f"{ID}-b", ID) or (first and last and near(first).get("prev") == ID and near(last).get("next") == f"{ID}-b"))
    cli("rm", f"{ID}-b")
    m = lambda i, name, sessions, ended=(): http("POST", "/api/sessions", json.dumps({"machine": {"id": i, "name": name}, "sessions": sessions, "ended": list(ended)}).encode(), Authorization="Bearer " + PUB)[0]
    check("the sessions list needs the key and a machine", http("POST", "/api/sessions", b"{}")[0] == 401 and m("../x", "n", []) == 400)
    if "localhost" in BASE:
        now = int(time.time() * 1000)
        m("aaaaaa111111", "Laptop", [{"name": "Fix <b>search</b>", "project": "Recipe site", "account": "work", "background": True, "busy": True, "started": now - 7200000, "chat": "session_01Abc", "ours": True},
            {"name": "Try colours", "project": "Photo app", "started": now - 60000, "chat": "https://evil.example"}], [{"name": "Old one", "started": now - 9000000, "ended": now - 3600000}])
        m("bbbbbb222222", "Studio", [{"name": "Render", "project": "Photo app", "started": now}]); m("bbbbbb222222", "Studio Mac", [{"name": "Render", "project": "Photo app", "started": now}])
        l = http("GET", "/all", Cookie=cookie + "; layout=list")[1].decode(); l = l[l.index('class="machines"'):]
        check("each machine keeps its own list, and its new name", all(x in l for x in ("Laptop<small>", "Studio Mac<small>", "Try colours", "Render", "4 open")) and l.count("<strong>Tasks chat</strong>") == 1 and "Studio<small>" not in l)
        check("a session shows if it is busy, its account and its age", "Busy, work. Opened 2 h ago" in l and "Idle. Opened 1 min ago" in l and "Old one</strong><span>Closed 1 h ago" in l)
        check("only real chat links, and names stay text", l.count('href="') == 4 and l.count('href="/learned"') == 1 and l.count('href="/numbers"') == 1 and l.count('href="/chat"') == 1 and "https://claude.ai/code/session_01Abc" in l and "evil" not in l and "<b>search" not in l)
    if "localhost" in BASE:  # live, the real assistant would act on it
        auth = {"Authorization": "Bearer " + PUB}
        check("chat is locked", http("GET", "/chat")[0] == 401 and http("POST", "/chat", {"text": "x"}, Origin=BASE)[0] == 401 and http("GET", "/api/messages")[0] == 401)
        check("other sites cannot write to the assistant", http("POST", "/chat", {"text": "x"}, Origin="https://evil.example", Cookie=cookie)[0] == 403)
        check("a board that just started does not call the laptop offline", b"laptop is offline" not in http("GET", "/chat", Cookie=cookie)[1])
        check("a message sends", http("POST", "/chat", {"text": "do <b>it</b>", "about": ID}, Origin=BASE, Cookie=cookie)[0] == 303)
        got_ = json.loads(http("GET", "/api/messages?after=0", **auth)[1])
        check("the laptop gets it, with the item it is about", got_[-1]["text"] == "do <b>it</b>" and got_[-1]["about"]["id"] == ID)
        check("a typed message carries no spoken mark", got_[-1]["spoken"] is False)
        http("POST", "/chat", {"text": "say it", "spoken": "1"}, Origin=BASE, Cookie=cookie)
        got_ = json.loads(http("GET", "/api/messages?after=0", **auth)[1])
        check("a spoken one does, and Chat shows it", got_[-1]["spoken"] is True and re.search(r"Spoken</span>say it", http("GET", "/chat", Cookie=cookie)[1].decode()) is not None)
        had = [m["text"] for m in got_].count("one time"); once = {"text": "one time", "cid": "e2e-" + str(os.getpid()) + "-a"}
        two = [http("POST", "/chat", once, Origin=BASE, Cookie=cookie) for _ in range(2)]
        http("POST", "/chat", {"text": "one time", "cid": once["cid"][:-1] + "b"}, Origin=BASE, Cookie=cookie)
        got_ = json.loads(http("GET", "/api/messages?after=0", **auth)[1])
        check("the same try twice is one message, the same words again are two", [m["text"] for m in got_].count("one time") == had + 2 and all(r[0] == 200 and json.loads(r[1])["ok"] for r in two))
        http("POST", "/chat", {"text": "that one", "quote": str(got_[0]["id"])}, Origin=BASE, Cookie=cookie); http("POST", "/chat", {"text": "no such one", "quote": "999999"}, Origin=BASE, Cookie=cookie)
        got_ = json.loads(http("GET", "/api/messages?after=0", **auth)[1])
        check("a reply carries what it quotes, and only a real message", got_[-2]["quote"] == {"who": "you", "text": got_[0]["text"], "spoken": False, "files": []} and got_[-1]["quote"] is None)
        http("POST", "/api/agent", b'{"busy": "Reading files"}', **auth)
        c = http("GET", "/chat", Cookie=cookie)[1].decode()
        check("chat shows what it is doing", "Reading files" in c and "do &lt;b&gt;it" in c and "offline" not in c)
        http("POST", "/api/messages", json.dumps({"text": "Done. **See** <script>x</script>", "upto": got_[-1]["id"]}).encode(), **auth)
        n = json.loads(http("GET", "/push/next", Cookie=cookie)[1])
        check("a question and a reply both pop up, the question first", [p["tag"] for p in n["show"]] == ["q-" + ID, "chat"] and n["title"].endswith("Check <b>me</b>") and n["show"][1]["url"] == "/chat")
        c = http("GET", "/chat/log", Cookie=cookie)[1].decode()
        check("the reply shows, html stays text", "<strong>See</strong>" in c and 'data-waiting=""' in c and "<script>x" not in c)
        check("agents cannot write as the person", len(json.loads(http("GET", "/api/messages?after=0", **auth)[1])) == len(got_))
    sub = lambda e, **h: http("POST", "/push/subscribe", json.dumps({"endpoint": e}).encode(), Origin=BASE, **h)[0]
    check("notifications need sign-in", sub("https://fcm.googleapis.com/fcm/send/x") == 401 and http("GET", "/push/next")[0] == 401)
    check("only real push services are accepted", [sub(e, Cookie=cookie) for e in ("http://fcm.googleapis.com/x", "https://evil.example/x", "https://fcm.googleapis.com.evil.example/x")] == [400] * 3)
    top = json.loads(http("GET", "/push/next", Cookie=cookie)[1])
    mine = [p for p in top["show"] if p["tag"] == "q-" + ID]  # a live board can have other new questions, or enough of them for one shared popup
    check("notification shows the question", [(p["url"], p["title"]) for p in mine] == [(f"/t/{ID}", "Board test: Check <b>me</b>")] or top["show"][0]["tag"] == "many")
    check("popups open their own question", any(p["url"] == f"/t/{ID}" and p["tag"] == "q-" + ID for p in top["show"]) or top["show"][0]["tag"] == "many")
    check("push status is for sessions only, with no addresses in it", http("GET", "/api/push")[0] == 401 and b"https://" not in http("GET", "/api/push", Authorization="Bearer " + PUB)[1])
    check("a device reports what it showed", http("POST", "/push/shown", b'{"titles": ["x"]}', Origin=BASE)[0] == 401)
    check("question pages offer notifications", b'id="bell"' in http("GET", f"/t/{ID}", Cookie=cookie)[1])
    slid = http("GET", "/?arrived=1", Cookie=cookie)[1]
    check("a question that opened by itself holds its answers for a moment", b'class="answer hold"' in slid and b'class="answer hold"' not in http("GET", f"/t/{ID}", Cookie=cookie)[1])
    check("manifest is locked", http("GET", "/manifest.webmanifest")[0] == 401)
    start = json.loads(http("GET", "/manifest.webmanifest", Cookie=cookie, User_Agent="iPhone Safari")[1])["start_url"]
    first, second = http("GET", start), http("GET", start)
    check("iPhone app signs in once with its ticket", "set-cookie" in first[2] and "set-cookie" not in second[2])
    check("scripts and icons serve", all(http("GET", f)[0] == 200 for f in ("/app.js", "/sw.js", "/icon-192.png")))
finally:
    cli("rm", ID); cli("rm", f"{ID}-b")
check("removed", http("GET", f"/t/{ID}", Cookie=cookie)[0] == 404)
print("FAILED" if fails else "ALL PASS", fails)
raise SystemExit(bool(fails))
