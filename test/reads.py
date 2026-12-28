"""Open pages ask the board again every few seconds. That may not read every task from storage each time: Cloudflare's free plan stops at
5 million rows a day, and then the whole board is down until the next one. Start an empty local board with  --var COUNT_READS:1
Usage: BASE=http://localhost:8799 python3 test/reads.py"""
import hashlib, hmac, json, os, urllib.parse, urllib.request
from pathlib import Path

BASE, CONF = os.environ.get("BASE", "http://localhost:8799"), Path.home() / ".config/review-board"
PUB = (CONF / "publish.key").read_text().strip()
COOKIE = hmac.new((CONF / "view.key").read_text().strip().encode(), b"tasks-board-session-v1", hashlib.sha256).hexdigest()
fails = 0


def check(name, ok, more=""):
    global fails
    fails += not ok
    print("ok  " if ok else "FAIL", name, "" if ok else more)


def api(method, path, d=None, raw=None):
    r = urllib.request.Request(BASE + "/api/" + path, method=method, data=raw or (d and json.dumps(d).encode()), headers={"authorization": "Bearer " + PUB})
    return json.loads(urllib.request.urlopen(r, timeout=20).read() or b"null")


page = lambda path: urllib.request.urlopen(urllib.request.Request(BASE + path, headers={"cookie": "board=" + COOKIE}), timeout=20).read().decode()
def cost(what): before = api("GET", "reads"); what(); return api("GET", "reads") - before


for n in range(50): api("PUT", f"items/open-{n}", {"state": ("building", "queued")[n % 2], "project": "Garden", "title": f"Open {n}", "summary": "s"})
for n in range(350): api("PUT", f"items/done-{n}", {"state": "done", "project": "Garden", "title": f"Done {n}", "summary": "s"})
for n in range(20): api("PUT", f"items/done-{n}/files/a.png", raw=b"\x89PNG")
for n in range(30): api("POST", "messages", {"text": f"Message {n}", "upto": 0})
for path in ("/marks", "/chat/log", "/", "/all", "/t/open-1"):
    page(path)
    each = cost(lambda: [page(path) for _ in range(5)]) / 5
    print(f"     {path}: {each:.0f} rows each time")
    check(f"{path} again, with nothing new, reads at most 300 rows", each <= 300, each)
for name, path in (("a session that waits", "items/open-1"), ("the list for sessions", "items"), ("the look for messages", "messages?after=0&machine=testmachine1"), ("the look for answers", "answers")):
    print(f"     {name}: {cost(lambda: api('GET', path))} rows")

# What is remembered is never old.
api("PUT", "items/open-1", {"state": "building", "title": "A new name"})
check("a changed task shows at once", "A new name" in page("/all") and "A new name" in page("/t/open-1"))
api("PUT", "items/open-1/files/b.png", raw=b"\x89PNG")
check("a new picture too", api("GET", "items/open-1")["files"] == ["b.png"])
api("PUT", "items/open-2", {"state": "done"})
check("one that is finished moves", next(i for i in api("GET", "items") if i["id"] == "open-2")["state"] == "done")
api("DELETE", "items/open-1")
check("a removed one is gone, with its pictures", "A new name" not in page("/all") and all(i["id"] != "open-1" for i in api("GET", "items")))
api("PUT", "items/open-1", {"state": "queued", "title": "Again"})
check("and starts empty when it comes back", api("GET", "items/open-1")["files"] == [])
print("FAILED" if fails else "ALL PASS", fails)
raise SystemExit(bool(fails))
