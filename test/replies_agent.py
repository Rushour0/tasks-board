"""The daily read of mail and pull requests (agent/replies.py): what it takes over, what it refuses, and when it runs. No board, no Claude, no GitHub: all made up.
Usage: python3 test/replies_agent.py"""
import datetime, json, sys, tempfile, time, types
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "agent"))
import replies as r

fails, HOUR = 0, 3600_000
now = int(time.time() * 1000)
iso = lambda ms: datetime.datetime.fromtimestamp(ms / 1000, datetime.timezone.utc).isoformat()


def check(name, ok, more=""):
    global fails
    fails += not ok
    print("ok  " if ok else "FAIL", name, "" if ok else str(more)[:600])


out = lambda text, **k: types.SimpleNamespace(stdout=json.dumps({"result": text, **k}), stderr="", returncode=0)
T = "18c0ffee00aa11b%d"
row = lambda n, **k: {"thread": T % n, "who": "Leo", "mine": True, "since": iso(now - 30 * HOUR), "title": "Which soil?", "summary": "Leo asks for the soil.", **k}

# --- when
D = datetime.datetime
r.SET["replies"] = {"at": "09:30"}
check("a working day after the set time", r.due([], D(2026, 3, 4, 9, 30)))
check("not before it, not twice, not at the weekend", not r.due([], D(2026, 3, 4, 9, 29)) and not r.due([], D(2026, 3, 4, 12), "2026-03-04") and not r.due([], D(2026, 3, 7, 12)))
check("not on a day off", not r.due([{"from": "2026-03-02", "to": "2026-03-04"}], D(2026, 3, 4, 12)) and r.due([{"from": "2026-03-02", "to": "2026-03-03"}], D(2026, 3, 4, 12)))
r.SET["replies"] = {}
check("off until the settings have a time", not r.due([], D(2026, 3, 4, 12)))

# --- mail
said = {}
def claude(text, **k):
    def run(cmd, **kw): said.update(cmd=cmd, input=kw["input"]); return out(text, **k)
    return run
read = lambda text, rows=(), **k: r.mail("claude", {}, list(rows), "/", claude(text, **k))
got = read("Here it is:\n" + json.dumps({"waiting": [row(1), row(2, who="Sam", mine=False)], "replied": []}))
check("a list with words around it is read", got and [x["id"] for x in got[0]] == ["mail-" + T % 1, "mail-" + T % 2] and abs(got[0][0]["since"] - (now - 30 * HOUR)) < 1000, got)
cmd = said["cmd"]
check("it can use two mail tools and nothing else, and no settings open more", cmd[cmd.index("--allowedTools") + 1] == r.TOOLS and r.TOOLS.count(",") == 1 and cmd[cmd.index("--permission-mode") + 1] == "dontAsk" and cmd[cmd.index("--setting-sources") + 1] == "" and not any("dangerously" in c for c in cmd), cmd)
bad = [row(1, thread="../../x"), row(2, thread="q1"), row(3, mine="yes"), row(4, who=""), row(5, title=" "), row(6, since="soon"), row(7, since=iso(now + 9 * HOUR)), row(8, since="1999-01-01")]
check("rows with a wrong field are left out", read(json.dumps({"waiting": bad, "replied": []})) == ([], []), read(json.dumps({"waiting": bad, "replied": []})))
long = read(json.dumps({"waiting": [row(1, title="a\n" * 300, who="L" * 99, summary="s" * 999)], "replied": []}))[0][0]
check("long texts are cut and stay on one line", len(long["title"]) <= 90 and "\n" not in long["title"] and len(long["who"]) == 40 and len(long["summary"]) == 240, long)
known = [{"id": "mail-" + T % 1, "who": "Leo", "mine": True, "title": "Which soil?", "since": 1}]
check("only a row it knows can be called replied", read(json.dumps({"waiting": [], "replied": [T % 1, T % 5, "q1", 7]}), known) == ([], ["mail-" + T % 1]))
check("the rows it has are in the question", T % 1 in said["input"])
for name, text, k in (("no JSON", "I could not do that.", {}), ("broken JSON", '{"waiting": [', {}), ("a wrong shape", '{"waiting": 5}', {}), ("an error", '{"waiting": [], "replied": []}', {"is_error": True})):
    check(f"{name}: nothing is read, so nothing changes", read(text, **k) is None)

# --- who is away
day = lambda n: str(datetime.date.today() + datetime.timedelta(n))
r.SET["replies"] = {"calendar": 'Days "off"'}
away = lambda text, **k: r.calendar("claude", {}, "/", claude(text, **k))
gone = lambda who, a, b, **k: {"who": who, "from": day(a), "to": day(b), **k}
got = away(json.dumps({"away": [gone("Sam Seed", 0, 3), gone("Sam Seed", 20, 21), gone("Everyone", 5, 5), gone("Ana One", 1, 2), gone("Ana Two", 1, 2), gone("Leo", -9, -1), gone("Kim", 3, 1), gone("", 1, 1), gone("Mia", 0, 900), {"who": "Ben", "from": "soon", "to": "x"}]}))
check("who is away, by first name; two of one name, past and wrong ones are left out", got == {"sam": [(day(0), day(3)), (day(20), day(21))], "everyone": [(day(5), day(5))]}, got)
cmd = said["cmd"]; check("it can list calendars and events, nothing else", cmd[cmd.index("--allowedTools") + 1] == r.CALENDAR and r.CALENDAR.count(",") == 1 and all("__list_" in t for t in r.CALENDAR.split(",")) and '"Days \\"off\\""' in said["input"], said["input"][:300])
check("no answer is no empty calendar", away("sorry") is None and away("{}") is None)

# --- pull requests
user = lambda login, name="": {"__typename": "User", "login": login, "name": name}
pr = lambda n, author, asked, at="2026-03-02T08:00:00Z": {"number": n, "title": f"Change {n}", "createdAt": "2026-03-01T08:00:00Z", "repository": {"name": "Recipe.Site"}, "author": author, "reviewRequests": {"nodes": [{"requestedReviewer": a} for a in asked]},
    "timelineItems": {"nodes": [{"createdAt": at, "requestedReviewer": {"login": a.get("login")}} for a in asked if a]}}
def hub(mine, asked): return lambda *a, **k: types.SimpleNamespace(stdout=json.dumps({"data": {"viewer": {"login": "me"}, "mine": {"nodes": mine}, "asked": {"nodes": asked}}}))
r.shutil.which = lambda x: "/bin/" + x
p = r.pulls(hub([pr(1, user("me"), [user("sam", "Sam Seed")]), pr(2, user("me"), []), pr(3, user("me"), [None])], [pr(4, user("ana", "Ana"), [user("me")]), pr(5, {"__typename": "Bot", "login": "robot"}, [user("me")]), pr(6, user("ana"), [{"__typename": "Team"}])]))
check("reviews: who, which way and since the request", [(x["id"], x["who"], x["mine"]) for x in p] == [("pr-recipe-site-4", "Ana", True), ("pr-recipe-site-1", "Sam", False)] and p[0]["since"] == r.when("2026-03-02T08:00:00Z"), p)
check("GitHub out of reach is no empty list", r.pulls(lambda *a, **k: types.SimpleNamespace(stdout="")) is None)

# --- a round
def board(rows, items=None):
    calls = []
    def call(method, path, data=None):
        calls.append((method, path, data))
        if path == "/api/replies": return rows
        if path == "/api/off": return []
        if method == "GET":
            if path.split("/")[-1] in (items or {}): return items[path.split("/")[-1]]
            raise OSError("HTTP 404")
    return call, calls
mine = lambda i, **k: {"id": i, "who": "Leo", "mine": True, "since": 5, "title": "t", "session": r.MINE, **k}
def round_(rows, pulls, mail, items=None):
    call, calls = board(rows, items); r.pulls, r.mail = lambda run=None: pulls, lambda *a, **k: mail
    r.SET["replies"] = {"at": "00:00"}
    ok = r.look(call, "claude", {}, "/", lambda *a: None)
    return ok, [c for c in calls if c[0] != "GET"]
new = {"id": "pr-x-1", "who": "Ana", "mine": True, "since": now, "title": "Change", "summary": "", "inside": True}
ok, did = round_([], [dict(new)], ([], []))
check("a new one is put on the list, under its own name", ok and did == [("PUT", "/api/replies/pr-x-1", {k: v for k, v in new.items() if k not in ("id", "inside")} | {"session": r.MINE})], did)
ok, did = round_([mine("pr-x-2"), mine("mail-" + T % 1), mine("mail-" + T % 2)], [], ([], ["mail-" + T % 1]))
check("a review that is over and a mail with its reply leave it, another mail stays", sorted(c[1] for c in did) == ["/api/replies/mail-" + T % 1, "/api/replies/pr-x-2"] and {c[0] for c in did} == {"DELETE"}, did)
ok, did = round_([mine("pr-x-2"), mine("mail-" + T % 1)], None, None)
check("nothing read: nothing changes, and it is no finished round", not ok and not did, did)
check("a row of someone else is never touched", round_([{**mine("pr-x-2"), "session": "Garden"}], [], ([], []))[1] == [])
check("the same one is not sent again", round_([mine("pr-x-1", who="Ana", since=now)], [dict(new)], ([], []))[1] == [])
check("closed by hand it stays closed", round_([], [dict(new)], ([], []), {"pr-x-1": {"state": "done", "finished": now + 1}})[1] == [])
check("and comes back for something newer", len(round_([], [dict(new)], ([], []), {"pr-x-1": {"state": "done", "finished": now - HOUR}})[1]) == 1)

# --- a round with a calendar
def with_calendar(rows, pulls, off):
    call, calls = board(rows); r.pulls, r.mail, r.calendar = lambda run=None: pulls, lambda *a, **k: ([], []), lambda *a, **k: off
    r.SET["replies"] = {"at": "00:00", "calendar": "Days off"}; r.OWNER = "Robin Reed"
    return r.look(call, "claude", {}, "/", lambda *a: None), [c for c in calls if c[0] != "GET"]
off = {"ana": [(day(0), day(2))], "robin": [(day(7), day(8))], "everyone": [(day(5), day(5))]}
A = {"from": day(0), "to": day(2)}
ok, did = with_calendar([], [dict(new)], off)
check("the own days off and those of everybody go to the board", ok and did[0] == ("PUT", "/api/off", {"calendar": [{"from": day(5), "to": day(5)}, {"from": day(7), "to": day(8)}]}), did)
check("and a row says when its person is away", did[1][2]["away"] == A, did)
check("a stranger with the same first name is not called away", with_calendar([], [{**new, "inside": False}], off)[1][1][2]["away"] is None)
check("nothing new: only the days off are sent", len(with_calendar([mine("pr-x-1", who="Ana", since=now, away=A)], [dict(new)], off)[1]) == 1)
check("no longer away: the row is put right", with_calendar([mine("pr-x-1", who="Ana", since=now, away=A)], [dict(new)], {})[1][-1][2]["away"] is None)
ok, did = with_calendar([mine("pr-x-1", who="Ana", since=now, away=A)], [dict(new)], None)
check("a calendar that could not be read changes nothing, and it is tried again", not ok and not did, did)

# --- once a day
r.STATE = Path(tempfile.mkdtemp()) / "replies.json"
call, _ = board([]); rounds = []
r.look = lambda *a: rounds.append(1) or good
r.due = lambda off, now=None, last=None: last != datetime.datetime.now().strftime("%F")
tick = lambda: r.tick(call, "claude", {}, "/", lambda *a: None)
good = True; tick(); tick()
check("one round a day", len(rounds) == 1)
r.STATE.unlink(); rounds.clear(); good = False
for _ in range(5): tick(); s = r.last(); r.STATE.write_text(json.dumps({**s, "at": s["at"] - 4000}))
check("a round that failed gets two more tries, an hour apart", len(rounds) == 3, len(rounds))
r.STATE.unlink(); rounds.clear(); tick(); tick()
check("and not at once", len(rounds) == 1)
print("FAILED" if fails else "ALL PASS", fails)
raise SystemExit(bool(fails))
