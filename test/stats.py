"""User stats: what is counted, what may leave the board, when, and how to stop it. A stand-in receiver on this laptop takes what is sent:
nothing ever goes anywhere else. Needs an empty local board started with --var STATS_TEST:1 --var TIMEZONE:Asia/Kolkata.
Usage: python3 test/all.py stats      or: BASE=http://localhost:8799 python3 test/stats.py"""
import hashlib, hmac, json, os, re, subprocess, sys, tempfile, threading, time, urllib.error, urllib.parse, urllib.request
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT, BASE, CONF = Path(__file__).resolve().parent.parent, os.environ.get("BASE", "http://localhost:8799"), Path.home() / ".config/review-board"
assert "localhost" in BASE, "local board only"
PUB = (CONF / "publish.key").read_text().strip()
COOKIE = hmac.new((CONF / "view.key").read_text().strip().encode(), b"tasks-board-session-v1", hashlib.sha256).hexdigest()
S = json.loads((ROOT / "src/stats.json").read_text())
IST, DAY, HOUR = timezone(timedelta(hours=5, minutes=30)), 86_400_000, 3_600_000
fails = 0


def check(name, ok, more=""):
    global fails
    fails += not ok
    print("ok  " if ok else "FAIL", name, "" if ok else str(more)[:900])


# Words the person wrote, names and places. None of them may ever be in what is sent.
PRIVATE = ["Zanzibar", "Garden", "Recipes", "Mia", "Sam", "kitchen", "secret-session", "localhost", "session_"]


def wrong(text):
    """Why a body may not leave the board, from stats.json alone, or "". The board's own check is not used."""
    body = json.loads(text)
    if len(text.encode()) > S["max_bytes"]: return "too big"
    if any(w.lower() in text.lower() for w in PRIVATE): return "a private word"
    kind = body.get("kind")
    if kind not in ("day", "week"): return "kind"
    for k, v in body.items():
        if k in ("kind", "id", "version", kind):
            if not isinstance(v, str) or not re.fullmatch(S["strings"][k], v): return f"{k} is no {k}"
        elif k not in S[kind]:
            return f"field {k} is not in stats.json"
        else:
            numbers = v.items() if k == "topics" else [(k, v)]
            for name, n in numbers:
                if k == "topics" and name not in S["topics"]: return f"topic {name}"
                if type(n) is not int or not 0 <= n <= S["most"]: return f"{name} is {n!r}"
    return ""


def node(code):
    r = subprocess.run(["node", "--input-type=module", "-e", "import * as s from './src/stats.js';\n" + code], cwd=ROOT, capture_output=True, text=True)
    if r.returncode: raise RuntimeError(r.stderr)
    return json.loads(r.stdout)


# --- the rules, without a board
got = node("""
const at = (iso) => Date.parse(iso), Z = "Asia/Kolkata";
const tally = (n, done = 0) => ({ a: Array.from({ length: n }, (_, i) => [i, i % 2 ? "suggested" : "own", i, i ? "low" : "higher"]), done });
const good = s.dayBody("abcdefghij234567", "1.4.0", "2027-01-08", tally(5, 2));
console.log(JSON.stringify({
  nights: [s.dayKey(at("2027-01-07T18:20:00Z"), Z), s.dayKey(at("2027-01-07T18:40:00Z"), Z)],
  sends: ["2027-01-08T03:00:00Z", "2027-01-08T04:30:00Z", "2027-01-08T04:30:01Z"].map((t) => new Date(s.sendAt(at(t), Z)).toISOString()),
  weeks: ["2027-01-01", "2027-01-04", "2027-01-10", "2027-01-11", "2024-12-30"].map(s.weekOf),
  none: s.dayBody("abcdefghij234567", "1.4.0", "2027-01-08", tally(0)), undefinedDay: s.dayBody("abcdefghij234567", "1.4.0", "2027-01-08", undefined),
  onlyDone: s.dayBody("abcdefghij234567", "1.4.0", "2027-01-08", tally(0, 3)), few: s.dayBody("abcdefghij234567", "1.4.0", "2027-01-08", tally(4, 1)), good,
  weekFew: s.weekBody("abcdefghij234567", "1.4.0", "2027-W01", { rules: 2, topics: { shorter: 2 }, weeks: { "2027-W01": [1, 1] } }),
  week: s.weekBody("abcdefghij234567", "1.4.0", "2027-W01", { rules: 9, topics: { shorter: 4, pictures: 3, other: 2, mine: 4 }, weeks: { "2027-W01": [1, 2], "2027-W02": [7, 7] } }),
  weekNone: s.weekBody("abcdefghij234567", "1.4.0", "2027-W01", { rules: 0 }),
  refused: [good, { ...good, name: "Sam" }, { ...good, answers: "5" }, { ...good, answers: 1.5 }, { ...good, answers: -1 }, { ...good, done: 100001 }, { ...good, done: null },
    { ...good, id: "Sam's board" }, { ...good, day: "tomorrow" }, { ...good, kind: "month" }, { kind: "week", id: good.id, version: "1.4.0", week: "2027-W01", rules: 3, topics: { garden: 1 } },
    { kind: "day", id: good.id, version: "1.4.0", day: "2027-01-08", done: 1 }, null, [good]].map(s.refusal),
  minutes: [s.minutesOf({ from: 0 }, null, 600000), s.minutesOf({ from: 0, parked: 120000, parkedAt: 300000 }, 420000, 600000), s.minutesOf(undefined, null, 5)],
  kinds: [s.kindOf({ options: ["a", "b"], pick: 0 }, "a"), s.kindOf({ options: ["a", "b"], pick: 0 }, "b"), s.kindOf({ options: ["a", "b"], pick: 0 }, ""), s.kindOf({ options: ["a (suggested)", "b"] }, "a (suggested)"), s.kindOf({ options: ["a", "b"], pick: null }, "a")],
}));
""")
check("a day ends at midnight on the board's clock", got["nights"] == ["2027-01-07", "2027-01-08"], got["nights"])
check("totals go at 10:00 on the board's clock, today or else tomorrow", got["sends"] == ["2027-01-08T04:30:00.000Z", "2027-01-08T04:30:00.000Z", "2027-01-09T04:30:00.000Z"], got["sends"])
check("weeks are ISO weeks, also around the new year", got["weeks"] == ["2026-W53", "2027-W01", "2027-W01", "2027-W02", "2025-W01"], got["weeks"])
check("a day with no answer and nothing finished is not sent", got["none"] is None and got["undefinedDay"] is None)
check("under 5 answers only the two totals go", set(got["onlyDone"]) == set(got["few"]) == {"kind", "id", "version", "day", "answers", "done"} and got["few"]["answers"] == 4, got["few"])
check("from 5 answers on, every field", set(got["good"]) == {"kind", "id", "version", "day", *S["day"]} and got["good"]["median_minutes"] == 2 and got["good"]["suggested"] == 2 and got["good"]["own_words"] == 3 and got["good"]["risk_higher"] == 1, got["good"])
check("under 3 rules only their number; else the week's counts and the topics on the list", set(got["weekFew"]) == {"kind", "id", "version", "week", "rules"} and got["week"]["rules_undone"] == 1 and got["week"]["rules_twice"] == 2 and got["week"]["topics"] == {"shorter": 4, "pictures": 3, "other": 2} and got["weekNone"] is None, (got["weekFew"], got["week"]))
check("the check passes a good body and names what is wrong in every other one", got["refused"][0] == "" and all(got["refused"][1:]), got["refused"])
check("minutes to answer leave out the time a question was put away", got["minutes"] == [10, 6, None], got["minutes"])
check("an answer is the suggested one, another, own words, or there was no suggestion", got["kinds"] == ["suggested", "changed", "own", "suggested", "other"], got["kinds"])
check("the address in the code is one https address, and a board in the tests has none", re.fullmatch(r"https://[a-z0-9.-]+", S["receiver"]), S["receiver"])
shown = [json.loads(x) for x in re.findall(r"```json\n(.*?)```", (ROOT / "README.md").read_text(), re.S)]
check("the README shows a day and a week with every field, and no other", [x.get("kind") for x in shown] == ["day", "week"] and all(set(x) == {"kind", "id", "version", x["kind"], *S[x["kind"]]} for x in shown) and set(shown[1]["topics"]) <= set(S["topics"]) and node(f"console.log(JSON.stringify({json.dumps(shown)}.map(s.refusal)))") == ["", ""], shown)

# --- the laptop's part: topics and counts
sys.path.insert(0, str(ROOT / "agent")); sys.dont_write_bytecode = True
import learn
topics = {r: learn.topic(r) for r in ("Pages: 150 words at most.", "Use plain words.", "Show screenshots of a new look.", "Ask fewer questions.", "Priority: bugs, then new work.", "Call the site the kitchen.", "Short answers with screenshots.")}
check("a topic is picked by words, and is other when unsure", list(topics.values()) == ["shorter", "plainer", "pictures", "questions", "order", "other", "other"], topics)
check("the topic names are the ones in stats.json", [*learn.TOPICS, "other"] == S["topics"])
box = Path(tempfile.mkdtemp())
rules = learn.Rules(box)
d = rules.load()
d["rules"] = [rules.new("Keep it short.", rid="a"), rules.new("Use plain words.", rid="b"), rules.new("Call the site the kitchen.", rid="c")]
d["heard"] = [rules.new("Show pictures.", rid="h")]
rules.save(d)
(box / "assistant.md").write_text("- Ask fewer questions.\n")
rules.taps([{"n": 1, "do": "del", "id": "b"}, {"n": 2, "do": "no", "id": "h"}])
view = rules.view()
week = time.strftime("%G-W%V")
check("the laptop counts learned rules only, and what was taken back this week", view["totals"] == {"rules": 2, "topics": {"shorter": 1, "other": 1}, "weeks": {week: [1, 0]}}, view.get("totals"))


# --- the stand-in receiver
class Stand(BaseHTTPRequestHandler):
    got, gone, status, wait = [], [], 200, 0

    def log_message(self, *a): pass

    def take(self, into, what):
        into.append(what); time.sleep(Stand.wait)
        self.send_response(Stand.status); self.send_header("content-length", "0"); self.end_headers()

    def do_POST(self): self.take(Stand.got, (self.path, {k.lower(): v for k, v in self.headers.items()}, self.rfile.read(int(self.headers["content-length"])).decode()))
    def do_DELETE(self): self.take(Stand.gone, self.path)


stand = ThreadingHTTPServer(("127.0.0.1", 0), Stand)
stand.daemon_threads = True
threading.Thread(target=stand.serve_forever, daemon=True).start()
HERE = f"http://127.0.0.1:{stand.server_port}"


class Stay(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a): return None


def http(path, method="GET", body=None, **headers):
    q = urllib.request.Request(BASE + path, method=method, data=body, headers=headers)
    try:
        with urllib.request.build_opener(Stay).open(q, timeout=30) as r: return r.status, r.headers, r.read().decode()
    except urllib.error.HTTPError as e: return e.code, e.headers, e.read().decode()


def api(method, path, d=None):
    status, _, body = http("/api/" + path, method, d if d is None else json.dumps(d).encode(), authorization="Bearer " + PUB)
    return json.loads(body) if status == 200 else status


def post(path, form, origin=BASE, cookie=COOKIE):
    return http(path, "POST", urllib.parse.urlencode(form).encode(), **{"cookie": "board=" + cookie, "origin": origin, "content-type": "application/x-www-form-urlencoded"})


def look(path, **headers): return http(path, cookie="board=" + COOKIE, **headers)
def board(**d): return api("POST", "stats-test", d)
def rows(): return board()["rows"]
def clock(at): return board(set={"ahead": int(at - time.time() * 1000)})["now"]
def run(at): clock(at); return board(run=True)
def new(): out = Stand.got[:]; Stand.got.clear(); return out
def bodies(sent): return [json.loads(t) for _, _, t in sent]
def day(at): return datetime.fromtimestamp(at / 1000, IST).strftime("%Y-%m-%d")
def ten(at): return int(datetime.fromtimestamp(at / 1000, IST).replace(hour=10, minute=0, second=0, microsecond=0).timestamp() * 1000)


seen = []  # every request the stand-in got, for the privacy check at the end


def fire(at):
    run(at)
    sent = new(); seen.extend(sent)
    return bodies(sent)


def ask(i, **k):
    return api("PUT", f"items/{i}", {"state": "review", "title": "Zanzibar plan for Mia", "project": "Garden", "session": "secret-session", "options": ["Plant Zanzibar beans", "Wait for Sam"], "pick": 0, **k})


def answer(i, choice="0", note="", files=""):
    version = api("GET", f"items/{i}")["version"]
    return post(f"/t/{i}/answer", {"version": version, "choice": choice, "note": note})[0]


# A board that had work before, so that "/" is its home page.
api("PUT", "items/old", {"state": "queued", "title": "Zanzibar for later", "project": "Recipes"})

# --- nowhere to send
status, _, html = look("/")
board(show=True)
check("with the address empty nothing is marked as shown, and nothing is sent after days", status == 200 and "shown" not in rows() and not fire(time.time() * 1000 + 9 * DAY) and "Totals for the developer" not in html, rows())
board(set={"STATS_URL": HERE, "ahead": 0})

# --- consent order
ask("q0"); answer("q0")
check("never shown: nothing is sent, however long it takes", not fire(time.time() * 1000 + 3 * DAY) and not fire(time.time() * 1000 + 30 * DAY) and "shown" not in rows())
board(set={"ahead": 0})
board(show=True)
r = rows()
shown, first = r["shown"], r["next"]
check("shown once: the first send is 10:00, at least a day later", first == ten(first) and DAY <= first - shown < 2 * DAY and re.fullmatch(S["strings"]["id"], r["id"]), (first - shown, r))
board(show=True)
check("shown again changes nothing", rows()["shown"] == shown and rows()["next"] == first)
check("the alarm is set", board(plan=True)["alarm"] is not None)
check("nothing before the day is over", not fire(time.time() * 1000) and not fire(shown + DAY - 1000) and not fire(first - 60_000))

# --- a day's counting, on the day before the first send
day1 = first - 23 * HOUR  # 11:00 the day before
clock(day1)
for n, (choice, note) in enumerate((("0", ""), ("0", ""), ("0", "Zanzibar, but in May"), ("1", ""), ("", "Ask Mia about the kitchen"))):
    ask(f"q{n + 1}", **({"facts": {"risk": "low"}} if n == 0 else {"facts": {"risk": "drops Zanzibar table"}} if n == 1 else {}))
    answer(f"q{n + 1}", choice, note)
ask("taken"); answer("taken")
check("Undo is accepted", post("/t/taken/undo", {})[0] == 303)
ask("put-off")
check("Remind me later is taken", post("/t/put-off/later", {"in": "1h"})[0] == 303)
for i in ("d1", "d2"):
    api("PUT", f"items/{i}", {"state": "done", "title": "Zanzibar done", "project": "Garden"})
api("PUT", "items/d2", {"summary": "still done"})
api("PUT", "items/d3", {"state": "done", "title": "Opened again"}); api("PUT", "items/d3", {"state": "building"})
sent = fire(first + 60_000)
check("the first send: one day, the day before, and nothing else", len(sent) == 1 and sent[0]["kind"] == "day" and sent[0]["day"] == day(first - DAY), sent)
want = {"answers": 5, "suggested": 3, "own_words": 1, "changed": 1, "done": 2, "median_minutes": 0, "risk_low": 1, "risk_higher": 1}
check("its numbers: the answer taken back and the one put off are not in them", sent and {k: sent[0].get(k) for k in S["day"]} == want, sent)
check("not twice for the same day", not fire(first + 120_000) and not fire(first + 2 * HOUR))

# --- thresholds and days with nothing, across midnight
base = ten(first)
clock(base + DAY - 10 * HOUR - 20 * 60_000)  # 23:40
ask("m1"); answer("m1")
clock(base + DAY - 10 * HOUR + 20 * 60_000)  # 00:20, the next day
ask("m2"); answer("m2"); ask("m3"); answer("m3")
a = fire(base + DAY + 60_000)  # sends the day of the first send, which had only the 23:40 answer
b = fire(base + 2 * DAY + 60_000)
check("under 5 answers only answers and done go, split at midnight", [(x["answers"], x["done"], set(x) - {"kind", "id", "version", "day"}) for x in a + b] == [(1, 0, {"answers", "done"}), (2, 0, {"answers", "done"})] and [x["day"] for x in a + b] == [day(base), day(base + DAY)], a + b)
check("a day with nothing is not sent", not fire(base + 4 * DAY + 60_000))

# --- the week
rule = lambda i: {"id": i, "rule": "Zanzibar rule " + i, "from": "Mia said so", "short": "x", "at": 1, "by": "typed"}
weeks = {}
for n in range(0, 21):
    w = datetime.fromtimestamp((base + n * DAY) / 1000, IST).strftime("%G-W%V")
    weeks[w] = [1, 2]
api("PUT", "learned", {"rules": [rule("r1"), rule("r2"), rule("r3")], "own": ["Sam writes this by hand"], "totals": {"rules": 9, "topics": {"shorter": 4, "pictures": 3, "other": 2, "Zanzibar": 1}, "weeks": {**weeks, "Zanzibar": [1, 1]}}})
monday = base + (7 - datetime.fromtimestamp(base / 1000, IST).weekday()) * DAY + 7 * DAY + 60_000
sent = fire(monday)
last_week = datetime.fromtimestamp((monday - 7 * DAY) / 1000, IST).strftime("%G-W%V")
check("on a new week, the week that ended, once", [x for x in sent if x["kind"] == "week"] == [{"kind": "week", "id": rows()["id"], "version": sent[0]["version"], "week": last_week, "rules": 9, "rules_undone": 1, "rules_twice": 2, "topics": {"shorter": 4, "pictures": 3, "other": 2}}], sent)
check("the next day no week goes again", not [x for x in fire(monday + DAY) if x["kind"] == "week"])


# --- the alarm really rings, and a receiver that is down or slow
def day_with_answers(start, i):
    clock(start - 23 * HOUR); ask(i); answer(i)


when = rows()["next"]
day_with_answers(when, "bell")
clock(when - 3000)
board(plan=True)
for _ in range(60):
    if Stand.got: break
    time.sleep(.5)
sent = new(); seen.extend(sent)
check("the board's alarm sends by itself", [x["kind"] for x in bodies(sent)].count("day") == 1, sent)
check("the next time is tomorrow at 10:00", rows()["next"] == when + DAY, (rows()["next"], when))

when = rows()["next"]; day_with_answers(when, "slow")
Stand.wait = 8
clock(when + 1000)
slow = threading.Thread(target=lambda: board(run=True)); slow.start()
for _ in range(40):
    if Stand.got: break
    time.sleep(.25)
started = time.time()
check("a slow receiver holds no page up", look("/")[0] == 200 and look("/all")[0] == 200 and time.time() - started < 3, time.time() - started)
slow.join()
Stand.wait = 0
sent = new(); seen.extend(sent)
check("no answer in 5 seconds is a failure, kept for one more try", len(sent) == 1 and len(rows().get("retry", [])) == 1, rows().get("retry"))

Stand.status = 500
when = rows()["next"]; day_with_answers(when, "down")
before_last = rows().get("last")
sent = fire(when + 1000)
kept = rows().get("retry", [])
check("down: the old one is tried once more and then dropped, the new one is kept", [x["day"] for x in sent] == [day(when - 2 * DAY), day(when - DAY)] and [x["day"] for x in kept] == [day(when - DAY)] and rows().get("last") == before_last, (sent, kept))
check("and the board's pages show nothing of it", all(x not in look("/")[2] + look("/all")[2] for x in ("did not answer", "Totals for the developer")) or rows().get("ok") is None)
Stand.status = 200
sent = fire(when + DAY + 1000)
check("the next day it goes, and nothing is left to retry", [x["day"] for x in sent] == [day(when - DAY)] and not rows().get("retry") and rows()["last"] > (before_last or 0), sent)
board(set={"STATS_URL": "http://127.0.0.1:1"})
when = rows()["next"]; day_with_answers(when, "gone")
run(when + 1000)
check("nothing listening at all is the same", len(rows().get("retry", [])) == 1)
status = post("/numbers", {"do": "delete"})[1]["location"]
old = rows()["id"]
check("delete when the other end is down deletes nothing and keeps the id", status == "/numbers?kept=1" and rows()["id"] == old and rows().get("tried"), status)
board(set={"STATS_URL": HERE, "ahead": 0})

# --- off
check("the switch is for the signed-in page of this board only", post("/numbers", {"do": "off"}, cookie="nobody")[0] == 401 and post("/numbers", {"do": "off"}, origin="https://evil.example")[0] == 403 and "off" not in rows() and post("/numbers", {"do": "wipe"})[0] == 404)
new()
status, headers, _ = post("/numbers", {"do": "off"})
check("off on the page stops at once and forgets what waited", status == 303 and headers["location"] == "/numbers" and rows()["off"] and "retry" not in rows() and "shown" not in rows(), rows())
check("off: nothing is sent, and showing does nothing", not fire(time.time() * 1000 + 40 * DAY) and board(show=True) and "shown" not in rows())
board(set={"ahead": 0})
post("/numbers", {"do": "on"})
check("on again: nothing until the notice was shown again", not fire(time.time() * 1000 + 41 * DAY) and "off" not in rows())
for name, env in (('"stats": false', {"STATS": "off"}), ("DO_NOT_TRACK=1", {"DO_NOT_TRACK": "1"})):
    board(set={"ahead": 0}); board(show=True)
    had = "shown" in rows()
    board(set=env)
    check(f"{name}: off at once, and it starts over when it is taken out", had and not fire(time.time() * 1000 + 5 * DAY) and "shown" not in rows() and "next" not in rows(), rows())
    board(show=True)
    check(f"{name}: showing does nothing", "shown" not in rows())
    board(set={k: "" for k in env})

# --- delete
clock(time.time() * 1000 + 60 * DAY); board(show=True)  # later than every day sent above: a day never goes twice
when = rows()["next"]; day_with_answers(when, "again")
check("sending again after all that", len(fire(when + 1000)) >= 1)
old = rows()["id"]
status, headers, _ = post("/numbers", {"do": "delete"})
check("delete asks the other end to forget the id, then takes a new one", headers["location"] == "/numbers?deleted=1" and Stand.gone[-1] == f"/v1/{old}" and rows()["id"] != old and re.fullmatch(S["strings"]["id"], rows()["id"]) and "last" not in rows() and "tried" not in rows(), (Stand.gone, rows()))
when = rows()["next"]; day_with_answers(when, "after")
sent = fire(when + 1000)
check("what goes after that carries the new id only", sent and {x["id"] for x in sent} == {rows()["id"]}, sent)

# A move to another board takes the id and the switch along.
key = (CONF / "view.key").read_text().strip()
moved = json.loads(http("/move/out?table=stats", authorization="Bearer " + key)[2])["rows"]
check("a move takes these settings along", {"id", "shown"} <= {r["k"] for r in moved}, [r["k"] for r in moved])

# --- privacy, over everything that was ever sent
bad = [(wrong(t), t) for _, _, t in seen if wrong(t)]
check(f"all {len(seen)} bodies hold only the fields of stats.json, whole numbers and id, version, day, week, kind", len(seen) >= 10 and not bad, bad)
check("every one goes to /v1 as json, with no cookie, key, referrer or name of a browser", all(p == "/v1" and h["content-type"] == "application/json" and not {"cookie", "authorization", "referer", "origin", "user-agent", "x-forwarded-for"} & set(h) for p, h, _ in seen), seen[0][1] if seen else "")
# "cf-worker" is added by Cloudflare's runtime to every request a Worker makes, and no code can take it out: it names the Worker's domain.
# The receiver never reads it, and the README says it arrives.
extra = sorted({k for _, h, _ in seen for k in h} - {"host", "content-type", "content-length", "connection", "accept-encoding", "cf-worker"})
check("no other header goes with it", not extra, extra)
print("cf-worker here:", sorted({h.get("cf-worker", "") for _, h, _ in seen}))

print("FAILED" if fails else "ALL PASS", fails)
sys.exit(bool(fails))
