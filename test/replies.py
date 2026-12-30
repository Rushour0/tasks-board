"""Who owes a reply: the rules for working days, the API and the command, the one popup a day, both lists, the sheet and the Home line.
Start the board like this first (test/all.py does):
  npx wrangler dev --port 8799 --persist-to $(mktemp -d) --var REMIND_MS:6000 --var TIMEZONE:<zone> --var REPLIES_ALWAYS:1
Usage: BASE=http://localhost:8799 TZ=<zone> uv run --with playwright==1.58.0 python test/replies.py   (OUT=<folder> keeps pictures)"""
import datetime, glob, hashlib, hmac, json, os, subprocess, sys, time, urllib.error, urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
BASE, CONF, OUT = os.environ.get("BASE", "http://localhost:8799"), Path.home() / ".config/review-board", os.environ.get("OUT")
PUB = (CONF / "publish.key").read_text().strip()
COOKIE = hmac.new((CONF / "view.key").read_text().strip().encode(), b"tasks-board-session-v1", hashlib.sha256).hexdigest()
exe = [f for f in glob.glob(os.path.expanduser("~/Library/Caches/ms-playwright/chromium_headless_shell-1208/*/*")) if os.path.basename(f) in ("chrome-headless-shell", "headless_shell")][0]
fails, made, DAY = 0, set(), 86400_000
now = lambda: int(time.time() * 1000)


def check(name, ok, more=""):
    global fails
    fails += not ok
    print("ok  " if ok else "FAIL", name, "" if ok else str(more)[:600])


def http(method, path, d=None, key=PUB, **h):
    r = urllib.request.Request(BASE + path, method=method, data=d if isinstance(d, bytes) or d is None else json.dumps(d).encode(), headers={"authorization": "Bearer " + key, **h})
    try:
        with urllib.request.urlopen(r, timeout=20) as out:
            return out.status, json.loads(out.read() or b"null")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()


api = lambda method, path, d=None: http(method, "/api/" + path, d)[1]
code = lambda method, path, d=None, **k: http(method, "/api/" + path, d, **k)[0]
get = lambda i: api("GET", "items/" + i)
popups = lambda: http("GET", "/push/next", cookie="board=" + COOKIE)[1]["show"]
nudges = lambda: [p for p in popups() if p["tag"] == "replies"]


def item(i, state="queued", **k):
    made.add(i)
    api("DELETE", "items/" + i)
    api("PUT", "items/" + i, {"state": state, "project": "Garden", "title": "Task " + i, "summary": "Summary of " + i, "silent": True, **k})


def reply(i, who, mine, days=0, **k):
    item(i, **k)
    api("PUT", "replies/" + i, {"who": who, "mine": mine, "since": now() - int(days * DAY)})


def clear():
    for i in list(made):
        api("DELETE", "items/" + i)
    api("DELETE", "off")


def node(script):
    r = subprocess.run(["node", "--input-type=module", "-e", script], cwd=ROOT, capture_output=True, text=True)
    if r.returncode:
        sys.exit(r.stderr)
    return json.loads(r.stdout)


# ---- the rules for time and the words, without a board ----
got = node("""
import { overdueAt, dueAt, keepOff, stillGood, backFrom, morningOf, slot, nextMorning, age, dateWords, fromWall, wall } from './src/days.js';
import { nudgeWords } from './src/pages.js';
const cal = (off = [], zone = 'Asia/Kolkata') => ({ zone, off, hour: 10, until: 22 });
const at = (d, h = 0, m = 0, zone = 'Asia/Kolkata') => fromWall(2030, ...d, h, m, zone);
const say = (t, zone = 'Asia/Kolkata') => { const w = wall(t, zone); return `${w.month}-${w.day} ${w.hour}:${String(w.minute).padStart(2, '0')}`; };
const off = [{ from: '2030-01-14', to: '2030-01-14' }];
const r = (who, mine, days) => ({ reply: { who, mine }, due: { age: days } });
console.log(JSON.stringify({
  week: say(overdueAt(at([1, 8], 15), cal())), weekend: say(overdueAt(at([1, 11], 15), cal())), saturday: say(overdueAt(at([1, 12], 10), cal())),
  off: say(overdueAt(at([1, 11], 15), cal(off))), clocks: say(overdueAt(at([3, 29], 12, 0, 'Europe/London'), cal([], 'Europe/London')), 'Europe/London'),
  early: say(slot(at([1, 9], 8), cal())), inside: say(slot(at([1, 9], 12, 30), cal())), late: say(slot(at([1, 9], 22), cal())), onSaturday: say(slot(at([1, 12], 11), cal())),
  had: say(slot(at([1, 9], 12), cal(), '2030-01-09')), away: say(slot(at([1, 14], 11), cal(off))),
  missed: [stillGood(at([1, 9], 10), at([1, 9], 13), cal()), stillGood(at([1, 9], 10), at([1, 9], 22), cal()), stillGood(at([1, 9], 10), at([1, 10], 9), cal()), stillGood(0, at([1, 9], 13), cal())].join(),
  back: [['2030-01-09', '2030-01-11'], ['2030-01-08', '2030-01-09'], ['2030-01-10', '2030-01-12'], ['2030-01-01', '2030-01-08']].map(([from, to]) => backFrom({ from, to }, at([1, 9], 12), 'Asia/Kolkata')).join(),
  home: say(morningOf('2030-01-14', cal())),
  noon: say(dueAt(at([1, 8], 15), 0, cal())), dawn: say(dueAt(at([1, 8], 9), 0, cal())), overOff: say(dueAt(at([1, 11], 15), 0, cal(off))), asked: say(dueAt(at([1, 8], 15), at([1, 11], 10), cal())),
  kept: keepOff([{ from: '2030-01-01', to: '2030-01-05' }, { from: '2029-10-01', to: '2029-10-05' }], '2030-01-20').map((r) => r.from).join(),
  morning: say(nextMorning(at([1, 8], 7), cal())), friday: say(nextMorning(at([1, 11], 9), cal())), pastOff: say(nextMorning(at([1, 11], 9), cal(off))),
  ages: [age(at([1, 9], 1), at([1, 9], 23), 'Asia/Kolkata'), age(at([1, 8], 23), at([1, 9], 1), 'Asia/Kolkata'), age(at([1, 5]), at([1, 9]), 'Asia/Kolkata')], date: dateWords(at([1, 12], 1), 'Asia/Kolkata'),
  three: nudgeWords([r('Sam', false, '5 days'), r('Leo', true, '4 days'), r('Kim', false, '2 days'), r('Ana', true, '2 days'), r('Ben', false, '1 day'), r('Mia', true, '1 day'), r('Seed shop', false, '1 day')]),
  five: nudgeWords(['Leo', 'Ana', 'Mia', 'Kim', 'Ben', 'Leo'].map((n) => r(n, true, '2 days'))),
  one: nudgeWords([r('Leo', true, '4 days'), r('Leo', true, '2 days')]), two: nudgeWords([r('Leo', true, '4 days'), r('Ana', true, '1 day'), r('Sam', false, '1 day')]),
  other: nudgeWords([r('Sam', false, '5 days')]), others: nudgeWords([r('Sam', false, '5 days'), r('Kim', false, '2 days'), r('Sam', false, '1 day'), r('Ben', false, '1 day')]),
}));
""")
for name, key, want in (("a working day later", "week", "1-9 15:00"), ("over a weekend only weekdays count", "weekend", "1-14 15:00"), ("from a Saturday it starts on Monday", "saturday", "1-15 0:00"),
                        ("a day off does not count", "off", "1-15 15:00"), ("across a change of the clocks", "clocks", "4-1 12:00"), ("before 10 the reminder waits for 10", "early", "1-9 10:00"),
                        ("found later that day it waits for the next morning", "inside", "1-10 10:00"), ("one the board missed at 10 still goes out that day, until 22", "missed", "true,false,false,false"),
                        ("away until Friday is back on Monday, and only while away", "back", "2030-01-14,2030-01-10,,"), ("back means the morning", "home", "1-14 10:00"), ("after 22 it is the next day", "late", "1-10 10:00"), ("none on a weekend", "onSaturday", "1-14 10:00"),
                        ("one a day", "had", "1-10 10:00"), ("overdue in the afternoon: it rings the next morning, not at once", "noon", "1-10 10:00"), ("overdue before 10: the same day", "dawn", "1-9 10:00"),
                        ("and after a day off", "overOff", "1-16 10:00"), ("put off: at the time it was put off to", "asked", "1-11 10:00"), ("days off that are over still count for older replies, for two months", "kept", "2030-01-01"), ("none on a day off", "away", "1-15 10:00"), ("remind me later is the next working day, not today", "morning", "1-9 10:00"),
                        ("from a Friday it is Monday", "friday", "1-14 10:00"), ("and Tuesday when Monday is off", "pastOff", "1-15 10:00")):
    check(name, got[key] == want, (got[key], want))
check("days are calendar days", got["ages"] == ["today", "1 day", "4 days"] and got["date"] == "Sat 12 Jan", (got["ages"], got["date"]))
check("popup: who waits, and what you wait for", got["three"] == {"title": "3 people wait for you", "body": "Leo, Ana and Mia. You wait for 4 more, the longest is Sam, 5 days."}, got["three"])
check("popup: three names at most", got["five"] == {"title": "5 people wait for you", "body": "Leo, Ana, Mia and 2 more."}, got["five"])
check("popup: one person, counted once", got["one"] == {"title": "Leo waits for you", "body": "Leo."}, got["one"])
check("popup: two names, one other", got["two"] == {"title": "2 people wait for you", "body": "Leo and Ana. You wait for 1 more, Sam, 1 day."}, got["two"])
check("popup: nobody waits, one other", got["other"] == {"title": "Sam has not replied", "body": "The longest is Sam, 5 days."}, got["other"])
check("popup: nobody waits, several others", got["others"] == {"title": "You wait for 4 replies", "body": "The longest is Sam, 5 days."}, got["others"])

zone_now = datetime.datetime.now()
today = zone_now.date()
night = not 8 <= zone_now.hour < 22
try:
    # ---- the one popup a day, on the empty board, before anything else has used up today's ----
    reply("fresh", "Ana", True)
    time.sleep(2)
    check("nothing overdue: no popup", not nudges(), popups())
    check("a day off is set", api("PUT", "off", {"from": str(today), "to": str(today)}) == [{"from": str(today), "to": str(today)}])
    reply("r1", "Leo", True, 5)
    reply("r2", "Sam", False, 6)
    time.sleep(3)
    check("on a day off: no popup", not nudges(), popups())
    api("DELETE", "off")
    time.sleep(3)
    first = nudges()
    check("overdue: one popup for all", first == [{"key": f"replies:{today}", "tag": "replies", "title": "Leo waits for you", "body": "Leo. You wait for 1 more, Sam, 6 days.", "url": "/all#replies"}], first)
    away = {"from": str(today), "to": str(today + datetime.timedelta(1))}
    api("PUT", "replies/r2", {"who": "Sam", "mine": False, "away": away}); time.sleep(1)
    check("somebody who is away is not in the popup", nudges()[0]["body"] == "Leo.", nudges())
    check("and it is kept with the reply, also when it is marked again", api("PUT", "replies/r2", {"who": "Sam", "mine": False}) and get("r2")["reply"]["away"] == away, get("r2")["reply"])
    api("PUT", "replies/r1", {"who": "Leo", "mine": True, "away": away}); time.sleep(1)
    check("one who waits for you still is", nudges()[0]["title"] == "Leo waits for you")
    rows_ = get("r2")["due"]["off"]
    seen = urllib.request.urlopen(urllib.request.Request(BASE + "/all", headers={"cookie": "board=" + COOKIE + "; layout=list"})).read().decode() + urllib.request.urlopen(urllib.request.Request(BASE + "/t/r2", headers={"cookie": "board=" + COOKIE})).read().decode()
    check("the list and the task say until when", seen.count(f"Off until {rows_}") >= 3 and f". Off until {rows_}" in seen, rows_)
    for who, mine_ in (("r1", True), ("r2", False)): api("PUT", "replies/" + who, {"who": get(who)["reply"]["who"], "mine": mine_, "away": None})
    check("back again: the note is gone", "away" not in get("r2")["reply"] and get("r2")["due"]["off"] == "")
    check("bad days away are refused", code("PUT", "replies/r2", {"who": "Sam", "mine": False, "away": {"from": "x", "to": "y"}}) == 400)
    reply("r3", "Mia", True, 4)
    time.sleep(2)
    second = nudges()
    check("another overdue one the same day keeps the same popup", len(second) == 1 and second[0]["key"] == f"replies:{today}" and second[0]["title"] == "2 people wait for you", second)
    item("q", "review", options=["Yes", "No"], pick=0, why="w", title="Question q", silent=False)
    time.sleep(9)
    reminded = any(p["title"].startswith("Still waiting:") and "Question q" in p["title"] for p in popups())
    check("the one-hour reminder for a question is as it was" + (" (quiet hours: none)" if night else ""), reminded != night, popups())
    for i in ("r1", "r2", "r3"):
        api("DELETE", "replies/" + i)
    check("nothing overdue is left: the popup is gone", not nudges(), popups())
    clear()

    # ---- put: what an item keeps ----
    since = now() - 3 * DAY
    item("p", "building", reply={"who": "  Leo ", "mine": True, "since": since})
    check("a reply is saved, the name trimmed", get("p")["reply"] == {"who": "Leo", "mine": True, "since": since}, get("p"))
    api("PUT", "items/p", {"title": "Changed"})
    api("PUT", "items/p", {"reply": {"who": "Leo", "mine": True}})
    check("left out or sent again, since stays", get("p")["reply"]["since"] == since, get("p"))
    api("PUT", "items/p", {"reply": {"who": "Ana", "mine": True}})
    check("another person starts now", abs(get("p")["reply"]["since"] - now()) < 5000, get("p"))
    for bad in (now() + DAY, "yesterday"):
        api("PUT", "items/p", {"reply": {"who": "Ana", "mine": True, "since": bad}})
        check(f"since {'in the future' if bad != 'yesterday' else 'not a number'} becomes now", abs(get("p")["reply"]["since"] - now()) < 5000, get("p"))
    check("a bad reply is refused", all(code("PUT", "items/p", {"reply": r}) == 400 for r in ({"who": "", "mine": True}, {"who": "x" * 41, "mine": True}, {"who": "Leo"}, "Leo")))
    api("PUT", "items/p", {"reply": None})
    check("null takes it away", "reply" not in get("p"))
    for state in ("done", "review"):
        item("p", "building", reply={"who": "Leo", "mine": True})
        api("PUT", "items/p", {"state": state, "options": ["Yes"], "silent": True})
        check(f"state {state} drops it", "reply" not in get("p"), get("p"))
        api("PUT", "items/p", {"reply": {"who": "Leo", "mine": True}})
        check(f"and cannot take one while {state}", "reply" not in get("p"), get("p"))

    item("w", wait="Sam")
    check("a name to wait for is a reply you wait for", {k: get("w")["reply"][k] for k in ("who", "mine")} == {"who": "Sam", "mine": False}, get("w"))
    api("PUT", "items/w", {"state": "building"})
    check("work begins: that reply goes", "reply" not in get("w"), get("w"))
    item("w", wait="Sam")
    api("PUT", "items/w", {"state": "queued", "wait": "Kim"})
    check("another name takes its place", get("w")["reply"]["who"] == "Kim", get("w"))
    api("PUT", "items/w", {"state": "queued", "wait": ""})
    check("no name: no reply", "reply" not in get("w"), get("w"))
    item("w", wait="hold")
    check("on hold is nobody", "reply" not in get("w"), get("w"))
    item("w", wait="Sam", reply={"who": "Ben", "mine": True})
    check("a reply that is given wins", get("w")["reply"]["who"] == "Ben", get("w"))
    item("w", wait="Sam", reply=None)
    check("also none at all", "reply" not in get("w"), get("w"))
    item("p", "queued", reply={"who": "Leo", "mine": True})
    api("PUT", "items/p", {"state": "building"})
    check("a reply set by hand stays when work begins", get("p")["reply"]["who"] == "Leo", get("p"))
    clear()

    # ---- the API ----
    item("a", "building", title="Kept title", session="Helper")
    before = get("a")
    check("PUT replies sets only the reply", code("PUT", "replies/a", {"who": "Leo", "mine": True, "title": "Other", "summary": "Other", "session": "Else"}) == 200)
    after = get("a")
    check("title, summary, state, session and its place stay", all(after[k] == before[k] for k in ("title", "summary", "state", "session", "updated")) and after["reply"]["who"] == "Leo", after)
    item("q", "review", options=["Yes", "No"])
    check("a question takes none", code("PUT", "replies/q", {"who": "Leo", "mine": True}) == 409)
    api("DELETE", "items/n"); made.add("n")
    check("a new id needs a title", code("PUT", "replies/n", {"who": "Ana", "mine": False}) == 400)
    check("who and mine are needed", code("PUT", "replies/n", {"who": "Ana", "title": "T"}) == 400 and code("PUT", "replies/n", {"mine": True, "title": "T"}) == 400)
    api("PUT", "replies/n", {"who": "Ana", "mine": False, "since": now() - 2 * DAY, "title": "New one", "summary": "About it", "project": "Garden", "session": "Helper"})
    n = get("n")
    check("with a title it is opened as queued, with its session", (n["state"], n["title"], n["summary"], n["project"], n["session"]) == ("queued", "New one", "About it", "Garden", "Helper"), n)
    item("d", "done")
    api("PUT", "replies/d", {"who": "Mia", "mine": True, "since": now() - 3 * DAY, "title": "Open again"})
    check("a finished one is opened again", get("d")["state"] == "queued" and get("d")["title"] == "Open again", get("d"))
    rows = api("GET", "replies")
    check("the list: oldest first, with all it says", [r["id"] for r in rows] == ["d", "n", "a"] and set(rows[0]) == {"id", "title", "project", "session", "who", "mine", "since", "later", "away"} and rows[1]["session"] == "Helper" and rows[0]["later"] == 0, rows)
    check("only with the publish key", code("GET", "replies", key="no") == 401 and code("PUT", "off", {}, key="no") == 401)

    item("g", wait="Sam")
    api("DELETE", "replies/g")
    check("got, when it only waited for that person: it can start", get("g")["state"] == "queued" and get("g")["wait"] == "" and "reply" not in get("g"), get("g"))
    api("DELETE", "replies/n")
    check("got, queued for nothing else: done", get("n")["state"] == "done" and get("n")["finished"], get("n"))
    api("DELETE", "replies/a")
    check("got, being worked on: it stays so", get("a")["state"] == "building" and "reply" not in get("a"), get("a"))
    check("a second time does no harm, a missing one is said", code("DELETE", "replies/a") == 200 and code("DELETE", "replies/nothing") == 404)

    bad = [{"from": "2030-02-30", "to": "2030-03-02"}, {"from": "2030-02-02", "to": "2030-02-01"}, {"from": "2030-01-01", "to": "2031-01-02"}, {"from": "soon", "to": "2030-01-01"}, {}]
    check("days off: bad dates are refused", all(code("PUT", "off", d) == 400 for d in bad) and api("GET", "off") == [])
    check("366 days at most is taken", code("PUT", "off", {"from": "2030-01-01", "to": "2031-01-01"}) == 200)
    api("PUT", "off", {"from": "2020-01-01", "to": "2020-01-02"})
    cal_off = [{"from": "2030-04-01", "to": "2030-04-02"}]
    api("PUT", "off", {"calendar": cal_off}); both = api("GET", "off")
    check("days off from a calendar stand beside the own ones", both == [{"from": "2030-01-01", "to": "2031-01-01"}, {**cal_off[0], "calendar": True}], both)
    api("PUT", "off", {"calendar": []})
    check("each look at the calendar replaces them, and leaves the own ones", api("GET", "off") == both[:1])
    check("bad ones are refused", all(code("PUT", "off", {"calendar": x}) == 400 for x in ([{"from": "2030-01-02", "to": "2030-01-01"}], "x", [{}], [None])))
    check("past ones are dropped", api("GET", "off") == [{"from": "2030-01-01", "to": "2031-01-01"}], api("GET", "off"))
    for k in range(1, 23):
        api("PUT", "off", {"from": f"2032-03-{k:02}", "to": f"2032-03-{k:02}"})
    check("20 ranges at most, the last ones given", len(api("GET", "off")) == 20 and api("GET", "off")[0]["from"] == "2032-03-03", api("GET", "off"))
    check("clear takes all", api("DELETE", "off") == [] and api("GET", "off") == [])
    clear()

    # ---- the command ----
    def cli(*a):
        r = subprocess.run([sys.executable, str(ROOT / "bin/review"), *a], capture_output=True, text=True, env={**os.environ, "REVIEW_BOARD_URL": BASE, "REVIEW_SILENT": "1"})
        return r.returncode, r.stdout + r.stderr

    made.update(("c1", "c2"))
    d = today - datetime.timedelta(days=3)
    r = cli("task", "c1", "--title", "Price for the book", "--state", "building", "--project", "Recipes", "--owes", "Ana", "--since", str(d))
    noon = int(datetime.datetime(d.year, d.month, d.day, 12, tzinfo=datetime.timezone.utc).timestamp() * 1000)
    check("task --owes --since", r[0] == 0 and get("c1")["reply"] == {"who": "Ana", "mine": True, "since": noon}, (r, get("c1")))
    cli("task", "c1", "--title", "Price for the book", "--state", "building", "--project", "Recipes", "--waiting", "Ben", "--since", str(today))
    check("task --waiting, and today is never in the future", get("c1")["reply"]["who"] == "Ben" and get("c1")["reply"]["mine"] is False and get("c1")["reply"]["since"] <= now(), get("c1"))
    cli("task", "c1", "--title", "Price for the book", "--state", "building", "--project", "Recipes", "--waiting", "")
    check('an empty name clears it', "reply" not in get("c1"), get("c1"))
    check("not together with --hold", cli("task", "c1", "--title", "T", "--state", "queued", "--project", "Recipes", "--hold", "--owes", "Ana")[0] != 0)
    check("--since needs a name and a real day", cli("waiting", "c1", "--since", str(d))[0] != 0 and cli("waiting", "c1", "--owes", "Ana", "--since", "2030-02-30")[0] != 0)
    r = cli("waiting", "c2", "--waiting", "Kim", "--title", "Opening hours", "--summary", "For the newsletter", "--project", "Recipes")
    check("waiting ID opens a new item", r[0] == 0 and "/t/c2" in r[1] and get("c2")["reply"]["who"] == "Kim" and get("c2")["project"] == "Recipes", (r, get("c2")))
    r = cli("waiting", "c1", "--owes", "Leo", "--since", str(d))
    check("waiting ID marks an open one", r[0] == 0 and get("c1")["reply"]["who"] == "Leo" and get("c1")["title"] == "Price for the book", r)
    r = cli("waiting")
    check("waiting lists them, the longest first", r[0] == 0 and r[1].index("c1") < r[1].index("c2") and "Leo" in r[1] and "you wait for" in r[1], r)
    check("a key in the words is refused", cli("waiting", "c2", "--owes", "Ana", "--title", "sk-ant-abc", "--project", "Recipes")[0] != 0 and get("c2")["title"] == "Opening hours")
    r = cli("replied", "c1")
    check("replied ends it", r[0] == 0 and "reply" not in get("c1"), r)
    r = cli("off", "2030-05-06", "2030-05-08"); one = cli("off", "2030-06-03")
    check("off FROM TO, and one day", r[0] == 0 and "2030-05-06 to 2030-05-08" in r[1] and "2030-06-03 to 2030-06-03" in one[1], (r, one))
    check("off --list", cli("off", "--list")[1].count(" to ") == 2)
    api("PUT", "off", {"calendar": [{"from": "2030-04-01", "to": "2030-04-02"}]}); listed = cli("off", "--list")[1]; api("PUT", "off", {"calendar": []})
    check("and says which a calendar gave", "2030-04-01 to 2030-04-02, from the calendar" in listed, listed)
    check("off --clear", "no days off" in cli("off", "--clear")[1] and api("GET", "off") == [])
    check("off with nothing or too much says how", cli("off")[0] != 0 and cli("off", "2030-01-01", "--clear")[0] != 0)
    clear()

    # ---- the pages ----
    LONG = "Opening hours of the community hall over the holidays"
    OWE = [("m1", "Leo", 4, "Which soil for the raised beds?"), ("m2", "Ana", 2, "Price for the printed recipe book"), ("m3", "Mia", 1, "Photos of the harvest party")]
    THEY = [("m4", "Sam", 5, "Review of the new album page"), ("m5", "Seed shop", 3, "Is the seed order on its way?"), ("m6", "Kim", 2, LONG), ("m7", "Ben", 1, "Numbers for the yearly overview")]
    def board():
        for mine, list_ in ((True, OWE), (False, THEY)):
            for i, who, days, title in list_:
                reply(i, who, mine, days, title=title, project="Garden" if i in ("m1", "m5") else "Neighbourhood garden newsletter")

    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=exe)
        def page(w=390, h=844, scheme="dark"):
            c = b.new_context(viewport={"width": w, "height": h}, has_touch=w < 700, is_mobile=w < 700, color_scheme=scheme, service_workers="block")
            c.add_cookies([{"name": "board", "value": COOKIE, "url": BASE}, {"name": "layout", "value": "list", "url": BASE}]); g = c.new_page(); g.errs = []; g.on("pageerror", lambda e: g.errs.append(str(e))); g.set_default_timeout(8000); return g
        def go(g, path="/all"): g.goto("about:blank"); g.goto(BASE + path); g.wait_for_timeout(300); g.evaluate("document.querySelectorAll('.offer').forEach((e) => e.remove())")
        row = lambda g, i: g.locator(f".lane a.card[href='/t/{i}']")
        def open_(g, i): row(g, i).click(); g.locator(".peek.in").wait_for(); g.wait_for_timeout(500)
        heads = lambda g: g.locator(".gh h2").evaluate_all("l => l.map((h) => [h.firstChild.textContent, h.querySelector('b').textContent])")
        ids = lambda g, n: g.locator(".lane.rep").nth(n).locator(".card").evaluate_all("l => l.map((c) => c.getAttribute('href').slice(3))")
        # Text that is cut on purpose ends in dots. Anything else wider than its box is cut by mistake.
        CUT = """(s) => [...document.querySelectorAll(s)].filter((e) => e.checkVisibility() && !e.matches('.sr') && (e.scrollWidth > e.clientWidth + 1 && getComputedStyle(e).textOverflow !== 'ellipsis' && getComputedStyle(e).display !== 'inline' || e.getBoundingClientRect().right > innerWidth + .5)).map((e) => e.textContent.trim().slice(0, 30))"""
        wide = lambda g: g.evaluate("document.documentElement.scrollWidth - innerWidth")

        g = page(); item("plain"); go(g)
        check("no replies: neither section", not g.locator(".lane.rep").count() and not g.locator("#replies").count())
        clear(); board()
        item("q", "review", options=["Yes", "No"], title="Round amounts to whole numbers?")
        for w, h, scheme in ((320, 568, "light"), (390, 844, "dark"), (1440, 900, "light")):
            g = page(w, h, scheme); go(g); name = f"{w}"
            check(f"{name}: both lists, between Needs you and Working", heads(g)[:4] == [["Needs you", "1"], ["Waiting for you", "3"], ["Waiting for others", "4"], ["Working", "0"]], heads(g))
            check(f"{name}: the oldest first", ids(g, 0) == ["m1", "m2", "m3"] and ids(g, 1) == ["m4", "m5", "m6", "m7"], (ids(g, 0), ids(g, 1)))
            check(f"{name}: the other lanes keep their ids", [g.locator(f"#lane{n} h2").evaluate("h => h.firstChild.textContent") for n in range(4)] == ["Needs you", "Working", "Waiting", "Done"] and g.locator("#replies h2").inner_text().startswith("Waiting for you"))
            r = row(g, "m1")
            check(f"{name}: a row has the name, the days and words for a screen reader", r.locator(".who").inner_text() == "Leo" and r.locator("time").inner_text() == "4 days" and "Leo waits for you: " in r.text_content() and "You wait for Sam: " in row(g, "m4").text_content(), r.text_content())
            check(f"{name}: none of them is under Waiting", not g.locator(".lane.next .card").count())
            check(f"{name}: nothing goes sideways, nothing is cut", wide(g) <= 0 and not g.evaluate(CUT, ".lane.rep .card, .lane.rep .card>*, .lane.rep .card strong"), (wide(g), g.evaluate(CUT, ".lane.rep .card, .lane.rep .card>*")))
            if OUT: g.screenshot(path=f"{OUT}/replies-{w}.png", full_page=True)
            open_(g, "m4"); s = g.locator(".peek")
            text = s.inner_text()
            check(f"{name}: the sheet says who, since when, and has two buttons", "You wait for Sam, 5 days" in text and "Summary of m4" in text and "Since " in text and s.locator(".replied button").all_inner_texts() == ["Got a reply", "Remind me later"] and not s.locator("textarea").count(), text)
            text_end, button = s.locator("p.muted").bounding_box(), s.locator(".replied button").first.bounding_box()
            check(f"{name}: the buttons sit right under the text and fit", 0 <= button["y"] - (text_end["y"] + text_end["height"]) <= 30 and s.locator(".replied button").last.bounding_box()["y"] + 52 <= h and not g.evaluate(CUT, ".peek button, .peek p") and wide(g) <= 0, (text_end, button))
            if OUT: g.screenshot(path=f"{OUT}/replies-{w}-sheet.png")
            g.keyboard.press("Escape"); g.wait_for_timeout(400)
            go(g, "/t/m1"); t = g.locator("main").inner_text()
            y = lambda sel: g.locator(sel).first.bounding_box()["y"]
            check(f"{name}: the task page has the line, the buttons and the box under them", "Leo waits for you, 4 days" in t and g.locator(".replied button").all_inner_texts() == ["I replied", "Remind me later"] and y(".replied") < y("form.talk textarea") and wide(g) <= 0 and not g.evaluate(CUT, "main button, main p"), t)
            if OUT: g.screenshot(path=f"{OUT}/replies-{w}-task.png")
            check(f"{name}: no errors", not g.errs, g.errs); g.context.close()

        g = page(); go(g); open_(g, "m4"); g.locator(".peek .replied .pick").tap(); g.locator(".toast", has_text="Got a reply").wait_for()
        toast = g.locator(".toast").inner_text()
        check("got a reply comes back to the list with Undo", "Got a reply" in toast and "Undo" in toast and not row(g, "m4").and_(g.locator(".lane.rep a")).count() and get("m4")["state"] == "done", toast)
        g.locator(".toast button:not(.hide)").tap(); g.wait_for_url("**/t/m4")
        check("Undo brings it back as it was", get("m4")["reply"]["who"] == "Sam" and abs(get("m4")["reply"]["since"] - (now() - 5 * DAY)) < 120_000, get("m4"))
        go(g); open_(g, "m1"); g.locator(".peek .replied .pick").tap(); g.locator(".toast", has_text="Marked as replied").wait_for()
        check("I replied", "Marked as replied" in g.locator(".toast").inner_text(), g.locator(".toast").inner_text())
        go(g, "/all?project=Garden"); check("the project filter applies", ids(g, 0) == ["m5"] and heads(g)[1] == ["Waiting for others", "1"] and g.locator("#replies.rep").count() == 1, heads(g))
        open_(g, "m5"); g.locator(".peek button[value=later]").tap(); g.locator(".toast").wait_for(); g.wait_for_timeout(500)
        check("Remind me later comes back to the same project", g.url == BASE + "/all?project=Garden" and "Back tomorrow at 10:00" in g.locator(".toast").inner_text(), (g.url, g.locator("body").inner_text()[:300]))
        check("it leaves the lists for the parked fold", not g.locator(".lane.rep").count() and g.locator(".lane.next summary", has_text="for later").count() == 1)
        g.locator(".lane.next summary", has_text="for later").tap()
        check("which says when it is back", "Back tomorrow at 10:00" in row(g, "m5").inner_text() and row(g, "m5").is_visible(), row(g, "m5").inner_text())
        put_off = get("m5")["reply"]["later"]
        g.locator(".toast button:not(.hide)").tap(); g.wait_for_url("**/t/m5")
        check("and Undo takes that back", put_off > now() and "later" not in get("m5")["reply"], get("m5"))
        go(g, "/t/m2"); g.locator(".replied .pick").tap(); g.wait_for_url("**/t/m2?replied=1")
        check("from the task page it stays there, with Undo", "Marked as replied" in g.locator(".toast").inner_text() and not g.locator(".replied").count() and g.locator("form.talk").count() == 1)
        api("PUT", "items/m2", {"title": "Changed since"}); g.locator(".toast button:not(.hide)").tap(); g.wait_for_timeout(800)
        check("after another change Undo says it is too late", "Too late to undo" in g.inner_text("body") and "reply" not in get("m2"), g.inner_text("body")[:300])
        item("g", wait="Sam"); go(g, "/t/g"); g.locator(".replied .pick").tap(); g.wait_for_url("**replied=1")
        check("got from the only one waited for: queued, ready to start", get("g")["state"] == "queued" and get("g")["wait"] == "" and "Up next" in g.locator(".status").inner_text(), get("g"))
        g.locator(".toast button:not(.hide)").tap(); g.wait_for_timeout(800)
        check("Undo gives back the wait", get("g")["wait"] == "Sam" and get("g")["reply"]["who"] == "Sam", get("g"))
        reply("o", "Ben", True); go(g, "/t/o"); g.locator(".replied .pick").tap(); g.wait_for_url("**replied=1")
        check("got on any other queued one: done", get("o")["state"] == "done", get("o"))
        g.locator(".toast button:not(.hide)").tap(); g.wait_for_timeout(800)
        check("and Undo opens it again", get("o")["state"] == "queued" and "finished" not in get("o") and get("o")["reply"]["who"] == "Ben", get("o"))
        check("another site cannot press the buttons", http("POST", "/t/o/reply", b"do=got", cookie="board=" + COOKIE, origin="https://evil.example", **{"content-type": "application/x-www-form-urlencoded"})[0] == 403 and "reply" in get("o"))
        check("no errors", not g.errs, g.errs); g.context.close()
        clear()

        for k in range(8):
            reply(f"f{k}", "Sam", False, k + 1)
        g = page(); go(g)
        check("only one section: it has the id, six rows and the rest folded", g.locator("#replies h2").inner_text().startswith("Waiting for others") and g.locator(".lane.rep .card:visible").count() == 6 and "2 more" in g.locator(".lane.rep summary").inner_text() and heads(g)[1] == ["Waiting for others", "8"], heads(g))
        g.locator(".lane.rep summary").tap(); check("one tap shows them", g.locator(".lane.rep .card:visible").count() == 8)
        go(g, "/"); check("Home says nothing when nobody waits for you", not g.locator("a[href='/all#replies']").count())
        clear(); g.context.close()

        # Home
        LINE = ".tile.set[href='/all#replies']"
        board()
        for w, h in ((320, 568), (390, 844), (1440, 900)):
            g = page(w, h); go(g, "/"); g.wait_for_timeout(300); l = g.locator(LINE)
            check(f"{w}: Home has the line, or leaves it out to fit", l.count() == 1 and "3 people wait for you" in l.text_content() and "longest 4 days" in l.text_content(), l.all_text_contents())
            fit = g.evaluate("(() => { const s = document.querySelector('.views>.tiles'); return [s.scrollHeight - s.clientHeight, document.documentElement.scrollHeight - innerHeight, document.documentElement.scrollWidth - innerWidth]; })()")
            check(f"{w}: Home does not scroll or go sideways", all(x <= 1 for x in fit), fit)
            check(f"{w}: nothing on it is cut", not g.evaluate(CUT, ".views>.tiles .tile, .views>.tiles .tile>*"), g.evaluate(CUT, ".views>.tiles .tile, .views>.tiles .tile>*"))
            check(f"{w}: and it is shown, its words whole", l.is_visible() and l.locator(".one").evaluate("e => e.scrollWidth <= e.clientWidth + 1 && e.scrollHeight <= e.clientHeight + 1"), l.locator(".one").evaluate("e => [e.scrollWidth, e.clientWidth]"))
            if OUT: g.screenshot(path=f"{OUT}/replies-{w}-home.png")
            check(f"{w}: no errors", not g.errs, g.errs); g.context.close()
        g = page(); go(g, "/"); g.locator(LINE).tap(); g.wait_for_url("**/all#replies"); g.wait_for_timeout(300)
        check("a tap on it lands on the list", 0 <= g.locator("#replies").bounding_box()["y"] < 300, g.locator("#replies").bounding_box())
        api("DELETE", "replies/m2"); api("DELETE", "replies/m3"); go(g, "/")
        check("one person", "Leo waits for you" in g.locator(LINE).text_content(), g.locator(LINE).text_content())
        go(g, "/t/m1"); g.locator(".replied button[value=later]").tap(); g.wait_for_url("**replied=1"); go(g, "/")
        check("put off, it is not on Home", not g.locator(LINE).count())
        b.close()
finally:
    clear()
print("FAILED" if fails else "ALL PASS", fails)
raise SystemExit(bool(fails))
