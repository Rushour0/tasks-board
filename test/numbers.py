"""Every number on Everything is what its list holds, and the home page says the same. Needs an empty local board.
Usage: BASE=http://localhost:8799 python3 test/numbers.py"""
import datetime as dt, hashlib, hmac, json, os, re, subprocess, sys, time, urllib.parse, urllib.request
from pathlib import Path

BASE, CONF, ROOT = os.environ.get("BASE", "http://localhost:8799"), Path.home() / ".config/review-board", Path(__file__).resolve().parent.parent
PUB = (CONF / "publish.key").read_text().strip()
COOKIE = "board=" + hmac.new((CONF / "view.key").read_text().strip().encode(), b"tasks-board-session-v1", hashlib.sha256).hexdigest()
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
fails = 0


def check(name, ok, more=""):
    global fails
    fails += not ok
    print("ok  " if ok else "FAIL", name, "" if ok else str(more)[:400])


def http(method, path, d=None, **h):
    r = urllib.request.Request(BASE + path, method=method, data=json.dumps(d).encode() if d is not None else None, headers=h)
    return urllib.request.urlopen(r, timeout=20).read().decode()
def api(method, path, d=None): return json.loads(http(method, "/api/" + path, d, Authorization="Bearer " + PUB) or "null")
def page(path): return http("GET", path, Cookie=COOKIE + "; layout=list")


def render(items, machines, midnight, only=""):
    code = "import {homePage,allPage} from './src/pages.js'; let s='';for await(const c of process.stdin)s+=c; const a=JSON.parse(s); console.log(JSON.stringify([homePage(a.items,{vapid:'',machines:a.machines,midnight:a.midnight}),allPage(a.items,'',a.only,a.machines,{midnight:a.midnight,view:'list'})]))"
    return json.loads(subprocess.run(["node", "--input-type=module", "-e", code], input=json.dumps({"items": items, "machines": machines, "midnight": midnight, "only": only}), capture_output=True, text=True, cwd=ROOT, check=True).stdout)


def read(everything):
    """The four groups: heading and number, the rows under each, and in the last one the rows of today (before the fold called Earlier)."""
    tabs = [(n, int(c)) for n, c in re.findall(r'<section id="lane\d" class="lane \w+"><div class="gh"><h2>([^<]+)<b>(\d+)</b></h2>', everything)]
    lanes = [s.split("</section>")[0] for s in re.split(r'<section id="lane\d"', everything)[1:]]
    ids = [re.findall(r'class="card [^"]*" href="(?:/t/)?([^"]+)"', l) for l in lanes]
    today = lanes[3].split('<summary>Earlier')[0]
    return tabs, lanes, ids, re.findall(r'class="card [^"]*" href="/t/([^"]+)"', today)
def finished(home): return int(re.search(r"<b>(\d+)</b><small>finished today", home)[1])
def sessions(home): m = re.search(r"(\d+) sessions? working", home); return int(m[1]) if m else 0


now = dt.datetime(2026, 5, 20, 15, 0, tzinfo=IST)  # any afternoon in India; the pages get "midnight" from the board
at = lambda *a: int(dt.datetime(2026, 5, *a, tzinfo=IST).timestamp() * 1000)
MIDNIGHT = at(20, 0, 0)
def item(id_, state, project="Recipe site", **k):
    d = {"id": id_, "state": state, "title": id_, "project": project, "session": "", "summary": "", "files": [], "options": [], "history": [], "answer": None, "back": "", "created": at(19, 9, 0), "updated": at(20, 10, 0), **k}
    return d
def laptop(*busy, online=True, idle=()): return [{"name": "Laptop", "seen": time.time() * 1000 - 7200e3, "online": online, "ended": [], "sessions": [{"name": n, "project": "folder", "busy": n in busy, "waiting": False, "chat": "session_01A", "started": 1} for n in (*busy, *idle)]}]

# More finished tasks than the old limit of 40, a day changing at midnight in India, and old tasks somebody edited.
items = [item(f"t{n}", "done", finished=at(20, 9, n % 60), updated=at(20, 9, n % 60)) for n in range(55)] + [
    item("just-before", "done", finished=at(19, 23, 59), updated=at(19, 23, 59)), item("just-after", "done", finished=at(20, 0, 1), updated=at(20, 0, 1)),
    item("edited-old", "done", finished=at(12, 9, 0), updated=at(20, 14, 0)), item("old-no-time", "done", created=at(3, 9, 0), updated=at(20, 14, 0)), item("made-today-no-time", "done", created=at(20, 8, 0))]
home, everything = render(items, laptop(), MIDNIGHT); tabs, lanes, ids, today = read(everything)
check("55 finished today, one just after midnight in India and one made today are 57", finished(home) == 57, finished(home))
check("Done counts every finished task", tabs[3] == ("Done today", 57) and "<summary>Earlier<b>3</b></summary>" in lanes[3], tabs)
groups = lambda lane: re.findall(r"<summary>([^<]+)(?:<b>(\d+)</b>)?</summary>", lane)
check("today says the same as the home page, and the rest is earlier", groups(lanes[3]) == [("53 more", ""), ("Earlier", "3")], groups(lanes[3]))
check("today lists exactly those", len(today) == 57 and "just-after" in today and not {"just-before", "edited-old", "old-no-time"} & set(today), len(today))
check("and every finished task is in the list", len(ids[3]) == 60, len(ids[3]))
check("an edit does not move an old task up the home page", "/t/t54" in home and "/t/edited-old" not in home)

# Working is a session on it right now. Everything else that is open waits.
items = [item("on-it", "building", session="A"), item("same-session-older", "building", session="A", updated=at(20, 9, 0)), item("session-idle", "building", session="B"), item("standing", "building", session="gone"),
    item("not-picked-up", "answered", session="B", answer={"choice": "Yes", "note": "", "at": 1}), item("queued-1", "queued", "Budget app"), item("queued-2", "queued"), item("put-off", "review", "Budget app", back="tomorrow at 09:00"), item("question", "review"),
    item("done-budget", "done", "Budget app", finished=at(20, 9, 0)), item("done-recipe", "done", finished=at(20, 9, 0)), item("done-recipe-old", "done", finished=at(2, 9, 0))]
home, everything = render(items, laptop("A", "C", idle=("B",)), MIDNIGHT); tabs, lanes, ids, today = read(everything)
check("two busy sessions are two on both pages", (sessions(home), tabs[1]) == (2, ("Working", 2)), (sessions(home), tabs))
check("the list has the task of the one and the chat of the other", ids[1] == ["on-it", "https://claude.ai/code/session_01A"], ids[1])
asked = lambda everything: re.findall(r'class="card [^"]*" href="/t/([^"]+)"', everything.split('id="asked"')[1].split("</section>")[0]) if 'id="asked"' in everything else []
check("open but nobody on it is under Waiting", tabs[2] == ("Waiting", 5) and set(ids[2]) == {"same-session-older", "session-idle", "standing", "queued-1", "queued-2", "put-off"}, (tabs, ids[2]))
check("what was answered is under You asked for instead", asked(everything) == ["not-picked-up"], asked(everything))
check("started ones then the next ones are counted, the one put off is folded and says when it is back", groups(lanes[2]) == [("1 on hold, for later or waiting for someone", "")] and set(ids[2][3:5]) == {"queued-1", "queued-2"} and ids[2][5] == "put-off" and "<small>Back tomorrow at 09:00</small>" in lanes[2], (groups(lanes[2]), ids[2]))
check("no task is in two places or in none", sorted([i for l in ids for i in l if "claude.ai" not in i] + asked(everything)) == sorted(i["id"] for i in items), ids)
home, everything = render(items, laptop("A", "C", online=False), MIDNIGHT); tabs, lanes, ids, today = read(everything)
check("with the laptop off nobody works, on both pages", sessions(home) == 0 and "Laptop offline" in home and tabs[1][1] == 0 and "Laptop offline" in lanes[1], (sessions(home), tabs))
check("and its tasks wait", "on-it" in ids[2] and tabs[2][1] == 6, tabs)

# The filter changes the numbers and the lists together.
for only in ("Budget app", "Recipe site"):
    home, everything = render(items, laptop("A", "C"), MIDNIGHT, only); tabs, lanes, ids, today = read(everything); mine = {i["id"] for i in items if i["project"] == only}
    check(f"filter {only}: only its tasks", {i for l in ids for i in l} | set(asked(everything)) == mine, ids)
    check(f"filter {only}: each number is its list", [n for _, n in tabs] == [len([i for i in l if i != "put-off"]) for l in ids[:3]] + [len(today)] and [n for _, n in tabs] == ([0, 0, 1, 1] if only == "Budget app" else [1, 1, 4, 1]), (tabs, ids))
    check(f"filter {only}: no unfiltered number stays", 'class="machines"' not in everything)
home, _ = render([item("a", "done", finished=at(20, 9, 0)), item("b", "done", finished=at(12, 9, 0)), item("c", "done", finished=at(12, 8, 0))], laptop(), MIDNIGHT)
check("the home page's rest of today is not made of older ones", finished(home) == 1 and "more finished today" not in home)
home, _ = render([item(f"x{n}", "done", finished=at(20, 9, n)) for n in range(5)], laptop(), MIDNIGHT); check("and says how many are left", "2 more finished today" in home)
home, everything = render([], [], MIDNIGHT); check("an empty board has zeros", [n for _, n in read(everything)[0]] == [0, 0, 0, 0] and finished(home) == 0)

# The board keeps the moment a task was finished.
if api("GET", "items"): sys.exit("This board has tasks in it. Use an empty one.")
made = []
def put(id_, **d): made.append(id_); return api("PUT", "items/" + id_, d)
try:
    t0 = time.time() * 1000; put("one", state="building", title="One", project="Tea timer"); a = put("one", state="done")
    check("finishing sets the time", t0 <= a.get("finished", 0) <= time.time() * 1000 + 50, a)
    time.sleep(.05); b = put("one", state="done", summary="Reworded"); c = put("one", title="One again"); q = put("one", title="Quiet", quiet=True)
    check("a later edit keeps it", a.get("finished") and a["finished"] == b.get("finished") == c.get("finished") == q.get("finished") and c["updated"] > a["updated"], (a, c))
    check("a caller cannot set it", put("one", finished=5).get("finished") == a.get("finished"))
    d = put("one", state="building"); time.sleep(.05); e = put("one", state="done")
    check("work on it again and finishing that is a new finish", not d.get("finished") and e.get("finished", 0) > a.get("finished", 0), (d, e))
    put("early", state="queued", title="The first of many", project="Tea timer"); put("asked", state="review", title="An old question", options=["Yes"], silent=True)
    for n in range(320): put(f"m{n}", state="done", title=f"Finished {n}", project="Tea timer" if n % 2 else "Bike log")
    everything = page("/all"); tabs, lanes, ids, today = read(everything)
    check("more than 300 newer tasks do not push an open one off the board", "early" in ids[2] and "asked" in ids[0] and {"early", "asked"} <= {i["id"] for i in api("GET", "items")}, (tabs, ids[:3]))
    check("321 finished are 321, and listed", tabs[3] == ("Done today", 321) and len(ids[3]) == len(today) == 321, (tabs, len(today)))
    tabs, lanes, ids, today = read(page("/all?project=" + urllib.parse.quote("Tea timer"))); check("the filter counts all of them too", tabs[3][1] == len(today) == 161 and tabs[2][1] == 1, (tabs, len(today)))
    api("DELETE", "items/asked"); check("home says the same", finished(page("/")) == 321, finished(page("/")))
finally:
    for i in set(made): api("DELETE", "items/" + i)
print("FAILED" if fails else "ALL PASS", fails)
sys.exit(bool(fails))
