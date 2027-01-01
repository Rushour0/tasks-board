"""What a machine tells the board about the things that run on a loop. Needs no board. Usage: python3 test/checks.py"""
import datetime, json, os, subprocess, sys, tempfile, time
from pathlib import Path

home = Path(tempfile.mkdtemp()); os.environ["HOME"] = str(home); os.environ.pop("REVIEW_BOARD_URL", None)
conf = home / ".config/review-board"; conf.mkdir(parents=True)
BOARD = "https://board.example"
(conf / "config.json").write_text(json.dumps({"url": BOARD, "timezone": "Asia/Kolkata", "accounts": {"~/work": "~/.claude-work"}}))
# A launchctl of our own: the label says what it answers.
bin_ = home / "bin"; bin_.mkdir(); os.environ["PATH"] = f"{bin_}:{os.environ['PATH']}"
(bin_ / "launchctl").write_text('#!/bin/sh\necho "$2" >> "$HOME/asked"\ncase "$2" in off) exit 113;; bad) echo \'"LastExitStatus" = 256;\';; *) echo \'"LastExitStatus" = 0;\';; esac\n'); (bin_ / "launchctl").chmod(0o755)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "agent")); sys.dont_write_bytecode = True
import sessions as S
import checks as C

fails = 0
def check(name, ok, more=""):
    global fails
    fails += not ok
    print("ok  " if ok else "FAIL", name, "" if ok else more)


ms = lambda s=0: int((time.time() + s) * 1000)
def stamp(s): return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(time.time() + s))
def settings(*c): (conf / "checks.json").write_text(json.dumps(list(c)))
def look(obj=None): return {c["name"]: c for c in (obj or C.Checks()).look()}
def one(entry, obj=None): settings(entry); return look(obj)[entry["name"]]


check("no settings file: no checks", C.Checks().look() == [])
(conf / "checks.json").write_text("[{oops"); r = C.Checks().look()
check("a settings file that cannot be read says so", len(r) == 1 and r[0]["problem"] == "Could not read its record", r)

# A log
log = home / "watch.log"; also = home / "last.txt"
log.write_text(f"{stamp(-7200)} run ok\nSECRET older words 999\n{stamp(-600)} run ok\n")
LOG = {"name": "Watcher", "reads": "Prices", "every": 60, "lives": "A job on the laptop", "from": {"kind": "log", "path": "~/watch.log", "ran": "run ok"},
       "found": [["(\\d+) older", "{n} old"], ["(\\w+) older", "{n} words"]], "failed": [["could not sign in", "It could not sign in"]]}
r = one(LOG)
check("log: ran at the last run line", abs(r["ran"] - ms(-600)) < 2000, r)
check("log: judged from the lines since the run before", r["found"] == "old" or r["found"] == "words", r)
check("log: a group that is not digits is dropped", "older" not in r["found"] and "SECRET" not in r["found"] and r["found"] == "words", r)
check("log: next, late and often", r["often"] == "every hour" and r["next"] == r["ran"] + 3600_000 and r["late"] == r["next"] + 1800_000 and not r["problem"], r)
check("log: the other words are passed through", (r["reads"], r["lives"], r["running"], r["why"], r["chat"], r["task"]) == ("Prices", "A job on the laptop", 0, "", "", ""), r)
with log.open("a") as f: f.write(f"could not sign in\n{stamp(-5)} run ok")
check("log: a half written last line does not count, nor what came before it", not one(LOG)["problem"] and abs(one(LOG)["ran"] - ms(-600)) < 2000, one(LOG))
with log.open("a") as f: f.write("\n")
r = one(LOG)
check("log: a failed rule wins, and gives only its own words", r["problem"] == "It could not sign in" and not r["found"] and abs(r["ran"] - ms(-5)) < 2000, r)
also.write_text("42 new\n")
r = one({**LOG, "failed": [], "found": [["(\\d+) new", "{n} new"]], "from": {**LOG["from"], "also": "~/last.txt"}})
check("log: the other file is judged too", r["found"] == "42 new", r)
check("no rule matches: Finished", one({**LOG, "found": [], "failed": []})["found"] == "Finished")
log.write_text("nothing here\n"); r = one(LOG)
check("log: never ran", (r["ran"], r["next"], r["late"], r["found"], r["problem"]) == (0, 0, 0, "", "No record of it running"), r)
check("words for how often", [C.often({"every": n}) for n in (1, 5, 60, 120, 90)] + [C.often({"at": "19:00"})] == ["every minute", "every 5 min", "every hour", "every 2 hours", "every 90 min", "daily at 7:00 PM"])
g = lambda every: (lambda r: r["late"] - r["next"])(one({**LOG, "every": every}))
log.write_text(f"{stamp(-60)} run ok\n")
check("grace is half the interval, from 5 to 30 minutes", (g(2), g(20), g(600)) == (300_000, 600_000, 1800_000), (g(2), g(20), g(600)))

# Files
d = home / "digests"; d.mkdir()
def digest(name, text, ago):
    (d / name).write_text(text); t = time.time() - ago; os.utime(d / name, (t, t))
digest("2001.md", "## New\n- a\n## End\n", 90000)
digest("2002.md", "- private heading\n## New\n- SECRET one\n- SECRET two\n## End\n- not counted\n", 60)
FILES = {"name": "Digest", "reads": "News", "at": "19:00", "from": {"kind": "files", "glob": "~/digests/20*.md", "count": "(?m)^- ", "between": ["## New", "## End"]},
         "found": [["^0$", "Nothing new", True], [".", "{n} items"]]}
r = one(FILES)
check("files: the newest file, its time, and the count between the two texts", abs(r["ran"] - ms(-60)) < 2000 and r["found"] == "2 items" and r["often"] == "daily at 7:00 PM", r)
ist = datetime.timezone(datetime.timedelta(hours=5, minutes=30)); due = datetime.datetime.fromtimestamp(r["next"] / 1000, ist)
check("daily: next is the first 19:00 after it ran", (due.hour, due.minute) == (19, 0) and 0 < r["next"] - r["ran"] <= 86400_000 and r["late"] == r["next"] + 1800_000, r)
os.utime(d / "2002.md", (time.time() - 3 * 86400,) * 2); (d / "2001.md").unlink(); r = one(FILES)
check("daily: a missed one lies in the past", r["next"] < ms() and r["late"] < ms() and not r["problem"], r)
digest("2003.md", "## New\n## End\n- x\n", 1); check("files: none between gives the quiet words", one(FILES)["found"] == "Nothing new")
r = one({**FILES, "from": {"kind": "files", "glob": "~/digests/none*.md"}})
check("files: none at all", (r["ran"], r["problem"]) == (0, "No record of it running"), r)

# The usage readings
class U: known = {}
u = U(); USE = {"name": "Usage", "reads": "Claude", "every": 2, "from": {"kind": "usage"}, "found": [["(\\d+) accounts", "{n} accounts read"]]}
check("usage: never read", one(USE, C.Checks(u))["problem"] == "No record of it running")
u.known = {"a": {"at": ms(-30)}, "b": {"at": ms(-4000)}}; r = one(USE, C.Checks(u))
check("usage: the oldest reading counts, so one that stopped shows", abs(r["ran"] - ms(-4000)) < 2000 and r["found"] == "2 accounts read" and r["late"] < ms(), r)

# A job of launchd
log.write_text(f"{stamp(-60)} run ok\n")
r = one({**LOG, "job": "off"}); check("a job that is not loaded", r["problem"] == "It is switched off on the laptop", r)
r = one({**LOG, "job": "bad"}); check("a job whose last run failed", r["problem"] == "Its last run ended with an error", r)
(home / "asked").write_text(""); c = C.Checks(); check("a job that is well", not one({**LOG, "job": "good"}, c)["problem"]); look(c); look(c)
check("launchctl is asked once in a minute", (home / "asked").read_text().split() == ["good"], (home / "asked").read_text())
path = os.environ["PATH"]; os.environ["PATH"] = "/nowhere"; check("no launchctl: skipped", not one({**LOG, "job": "off"})["problem"]); os.environ["PATH"] = path

# Broken settings
settings({"name": "Bad regex", "every": 5, "from": {"kind": "log", "path": "~/watch.log", "ran": "("}}, "junk", {"name": "Gone", "every": 5, "from": {"kind": "log", "path": "~/nope", "ran": "x"}},
         {"name": "No time", "from": {"kind": "usage"}}, {"name": "Odd", "every": 5, "from": {"kind": "odd"}}, LOG)
r = C.Checks().look()
check("a broken one does not break the others", [c["problem"] for c in r] == ["Could not read its record"] * 5 + [""] and r[-1]["found"] == "Finished", r)
check("and each has every field", all(set(c) == set(r[-1]) for c in r))
settings(*[{**LOG, "name": f"c{n}"} for n in range(25)]); check("20 at most", len(C.Checks().look()) == 20)

# A Claude session and its timer
PROMPT = "Check the shop mail now. SECRETPROMPT"
def at(s=0): return datetime.datetime.fromtimestamp(time.time() + s, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"
def transcript(sid, folder=".claude"):
    d = home / folder / "projects/-x-recipes"; d.mkdir(parents=True, exist_ok=True); return d / f"{sid}.jsonl"
def add(sid, *rows, folder=".claude"):
    with transcript(sid, folder).open("a") as f: f.write("".join(json.dumps(r) + "\n" for r in rows))
def made(tid="6eddf589", s=-7200, prompt=PROMPT, use="t1"):
    return [{"type": "assistant", "timestamp": at(s), "message": {"content": [{"type": "tool_use", "id": use, "name": "CronCreate", "input": {"cron": "7 * * * *", "prompt": prompt, "recurring": True}}]}},
            {"type": "user", "timestamp": at(s), "message": {"content": [{"type": "tool_result", "tool_use_id": use, "content": "SECRET"}]}, "toolUseResult": {"id": tid, "nextFireAt": ms(s + 600), "maxAgeMs": 1}}]
def fire(s, tid="6eddf589", prompt=PROMPT): return {"type": "system", "subtype": "scheduled_task_fire", "taskId": tid, "cron": "7 * * * *", "prompt": prompt, "timestamp": at(s)}
def says(text, **k): return {"type": "assistant", "message": {"content": [{"type": "text", "text": text}]}, **k}
END = {"type": "system", "subtype": "turn_duration"}
def delete(tid="6eddf589"): return {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "t9", "name": "CronDelete", "input": {"id": tid}}]}}
live = subprocess.Popen(["sleep", "120"])
def opened(sid, pid=None, folder=".claude", **k):
    d = home / folder / "sessions"; d.mkdir(parents=True, exist_ok=True); pid = pid or live.pid
    (d / f"{pid}.json").write_text(json.dumps({"sessionId": sid, "pid": pid, "entrypoint": "cli", "status": "idle", "startedAt": 5, "name": "Shop", **k}))
def closed():
    for f in home.glob(".claude*/sessions/*.json"): f.unlink()
def fresh(*rows, **k):
    closed(); (conf / "checks-seen.json").unlink(missing_ok=True)
    for f in home.glob(".claude*/projects/*/*.jsonl"): f.unlink()
    opened("sid-one", **k); add("sid-one", *rows)
MAIL = {"name": "Shop mail", "reads": "Mail", "every": 60, "from": {"kind": "session", "session": "Shop", "prompt": "shop mail"}, "failed": [["(?i)could not sign in", "It could not sign in"]],
        "found": [["(\\d+) new order", "{n} new orders"], ["(?i)nothing new", "Nothing new", True]]}
TEXT = f"SECRET ANSWER from someone. 3 new order(s). See {BOARD}/t/ship-the-cake and {BOARD}/t/other"

settings(MAIL); r = look()["Shop mail"]
check("session never found", (r["problem"], r["ran"], r["chat"]) == ("Its session is not open", 0, ""), r)
fresh(); r = one(MAIL); check("open, but no timer of ours", r["problem"] == "No timer found in its session", r)
fresh(*made(prompt="Water the plants")); check("another timer is not ours", one(MAIL)["problem"] == "No timer found in its session")
fresh(*made(s=-60), bridgeSessionId="session_01AB"); r = one(MAIL)
check("never ran, but the timer is there: not a problem", (r["ran"], r["problem"], r["found"]) == (0, "", "") and abs(r["next"] - ms(540)) < 2000 and r["late"] == r["next"] + 1800_000 and r["chat"] == "session_01AB", r)

fresh(*made()); c = C.Checks(); add("sid-one", fire(-900), says("thinking"), says(TEXT), END); r = one(MAIL, c)
check("a finished run: when, the words, the board task", abs(r["ran"] - ms(-900)) < 2000 and r["found"] == "3 new orders" and r["task"] == "ship-the-cake" and not r["problem"] and not r["running"], r)
check("and next from the run", r["next"] == r["ran"] + 3600_000, r)
out = json.dumps(list(look(c).values()))
check("nothing of the run, the prompt, a path or a session id is sent", not any(x in out for x in ("SECRET", "someone", "shop mail now", str(home), "sid-one", "6eddf589", "projects")), out)
check("which session it was is remembered", json.loads((conf / "checks-seen.json").read_text()) == {"Shop mail": "sid-one"})
was = (conf / "checks-seen.json").stat().st_mtime_ns; time.sleep(.02); look(c); check("and written only on a change", (conf / "checks-seen.json").stat().st_mtime_ns == was)

add("sid-one", fire(-30), says("Looking")); r = one(MAIL, c)
check("appended rows are read: running, the last finished run still counts", abs(r["running"] - ms(-30)) < 2000 and abs(r["ran"] - ms(-900)) < 2000 and r["found"] == "3 new orders" and not r["problem"], r)
line = json.dumps(says("Nothing new today. " + BOARD + "/t/nope")) + "\n" + json.dumps(END) + "\n"
with transcript("sid-one").open("a") as f: f.write(line[:len(line) - 20])
check("a half written last line waits", one(MAIL, c)["running"] > 0)
with transcript("sid-one").open("a") as f: f.write(line[len(line) - 20:])
r = one(MAIL, c)
check("then counts; a quiet rule gives no task", r["found"] == "Nothing new" and r["task"] == "" and not r["running"] and abs(r["ran"] - ms(-30)) < 2000, r)
transcript("sid-one").write_text(""); add("sid-one", *made(), fire(-100), says("1 new order"), END)
check("a file that shrank is read again from the start", one(MAIL, c)["found"] == "1 new orders")

fresh(*made(), fire(-900), says("Sorry, I could not sign in"), END); r = one(MAIL)
check("a failed rule on the run's words", r["problem"] == "It could not sign in" and r["found"] == "" and r["task"] == "", r)
opened("sid-one", status="busy"); check("busy with other work says why", one(MAIL)["why"] == "Its session is busy with other work")
add("sid-one", fire(-20)); r = one(MAIL); check("busy with our own run does not", r["why"] == "" and r["running"] > 0, r)

fresh(*made(), fire(-900), says("1 new order"), END, delete()); r = one(MAIL)
check("the timer was removed", r["problem"] == "Its timer was removed", r)
add("sid-one", *made("aa11", -5, use="t2")); check("and made again", not one(MAIL)["problem"])
fresh(*made(), fire(-900), says("1 new order"), END, delete()); one(MAIL); opened("sid-two", os.getpid(), startedAt=4); add("sid-two", *made("bb22", -60), fire(-20), says("2 new order"), END); r = one(MAIL)
check("a timer moved to another open session is followed", (r["problem"], r["found"]) == ("", "2 new orders"), r)
fresh(*made(), delete("ffff")); check("removing another timer changes nothing", not one(MAIL)["problem"])
fresh(fire(-60), says("1 new order"), END); r = one(MAIL); check("a run proves a timer that was never seen made", not r["problem"] and r["ran"], r)

fresh(*made(), fire(-4000), says("working")); r = one(MAIL)
check("a run that never finished", r["problem"] == "It started but did not finish" and abs(r["running"] - ms(-4000)) < 2000, r)
fresh(*made(), fire(-200), fire(-100)); r = one(MAIL)
check("a newer run over an unfinished one", r["problem"] == "It started but did not finish" and abs(r["running"] - ms(-100)) < 2000, r)
add("sid-one", says("1 new order"), END); check("and a finished run clears it", not one(MAIL)["problem"])
fresh(*made(), fire(-200), {"type": "user", "message": {"content": [{"type": "text", "text": "[Request interrupted by user]"}]}}, says("Hello"), END); r = one(MAIL)
check("a stopped run does not count the words that came after", r["problem"] == "It started but did not finish" and r["ran"] == 0, r)

fresh(*made(), fire(-900), says("1 new order"), END, fire(-60), says("API Error: 500 SECRET", isApiErrorMessage=True), END); r = one(MAIL)
check("an API error: nothing was checked, the last good run stays", r["problem"] == "Claude gave an error, so nothing was checked" and abs(r["ran"] - ms(-900)) < 2000 and not r["running"], r)
fresh(*made(), fire(-60), says("API Error", isApiErrorMessage=True)); check("also without an end", one(MAIL)["problem"] == "Claude gave an error, so nothing was checked")

fresh(*made(), fire(-900), says("2 new order"), END); c = C.Checks(); one(MAIL, c); closed(); r = one(MAIL, c)
check("a closed session is still read, and said to be closed", r["problem"] == "Its session was closed, so it stopped" and r["found"] == "2 new orders" and abs(r["ran"] - ms(-900)) < 2000 and r["chat"] == "", r)
check("also after a restart of the reporter", one(MAIL)["problem"] == "Its session was closed, so it stopped" and one(MAIL)["ran"])
opened("sid-two"); check("a new one of that name without our timer does not win", one(MAIL)["problem"] == "Its session was closed, so it stopped")
add("sid-two", *made(s=-10)); r = one(MAIL); check("one with our timer does", not r["problem"] and json.loads((conf / "checks-seen.json").read_text())["Shop mail"] == "sid-two", r)
closed(); opened("sid-two", name="Renamed"); check("a renamed session is still the same one", not one(MAIL)["problem"])

fresh(); add("sid-w", *made(), fire(-50), says("4 new order"), END, folder=".claude-work"); closed()
opened("sid-none", os.getpid()); opened("sid-w", folder=".claude-work", startedAt=1)
r = one(MAIL); check("of two with that name, the one with our timer, in either account", r["found"] == "4 new orders", r)

# A timer that is replaced is not a timer that was removed
def cron(name, inp, s, use="t7"): return {"type": "assistant", "timestamp": at(s), "message": {"content": [{"type": "tool_use", "id": use, "name": name, "input": inp}]}}
fresh(*made(), fire(-60), says("API Error", isApiErrorMessage=True), cron("Bash", {"command": "ls"}, -30)); r = one(MAIL)
check("at work again after an error: it runs, before it has said a word", r["running"] and not r["problem"], r)
gone = lambda s, tid="6eddf589": cron("CronDelete", {"id": tid}, s)
fresh(*made(), fire(-900), says("1 new order"), END, gone(-10)); c = C.Checks(); r = one(MAIL, c)
check("just removed: a new one may be coming, so nothing is said", not r["problem"] and r["next"] and r["ran"], r)
add("sid-one", *made("aa11", -5, use="t2")); check("replaced: still nothing", not one(MAIL, c)["problem"])
fresh(*made(), cron("CronCreate", {"prompt": PROMPT}, -8, use="t2"), gone(-6)); r = one(MAIL)
check("made before the old one went, its answer still to come: nothing said", not r["problem"] and r["next"], r)
fresh(*made(s=-60), gone(-20)); r = one(MAIL); check("also before it ever ran", not r["problem"], r)
fresh(*made(), fire(-900), says("1 new order"), END, gone(-600)); check("not replaced after some minutes: removed", one(MAIL)["problem"] == "Its timer was removed")

# A session that waits for the person
WAIT = {"status": "waiting", "waitingFor": "permission prompt"}
fresh(*made(), fire(-7000), says("1 new order"), END, **WAIT, statusUpdatedAt=ms(-1800)); r = one(MAIL)
check("due, not run, waiting for an OK: that is the reason, and since when", r["problem"] == "Its session waits for an OK" and abs(r["since"] - ms(-1800)) < 2000, r)
fresh(*made(), fire(-7000), says("1 new order"), END, status="waiting", waitingFor="input needed", updatedAt=ms(-60)); r = one(MAIL)
check("another reason to wait", r["problem"] == "Its session waits for an answer" and abs(r["since"] - ms(-60)) < 2000, r)
fresh(*made(), fire(-900), says("1 new order"), END, **WAIT); r = one(MAIL)
check("waiting between two runs is fine", not r["problem"] and not r["since"], r)
fresh(*made(), fire(-30), says("Reading"), **WAIT); c = C.Checks(); r = one(MAIL, c)
check("a run under way that waits is stuck", r["problem"] == "Its session waits for an OK" and abs(r["since"] - ms()) < 3000, r)
first = r["since"]; time.sleep(1.1)
check("with no time in the file: since this program first saw it, also after a restart", one(MAIL, c)["since"] == first and one(MAIL)["since"] == first, (first, one(MAIL)["since"]))
opened("sid-one"); one(MAIL); time.sleep(.05); opened("sid-one", **WAIT)
check("a new wait counts from its own start", one(MAIL)["since"] > first)
fresh(*made(), fire(-4000), says("working"), **WAIT)
check("a long run that waits is said to wait, not unfinished", one(MAIL)["problem"] == "Its session waits for an OK")

# The last results of every kind
(conf / "checks-runs.json").unlink(missing_ok=True); log.write_text(f"{stamp(-7200)} run ok\n{stamp(-600)} run ok\n"); c = C.Checks(); r = one(LOG, c)
check("old results are never made up", [(x["at"], x["found"]) for x in r["last"]] == [(r["ran"], "Finished")], r["last"])
check("the same run is added once", len(one(LOG, c)["last"]) == 1)
for n in range(6):
    with log.open("a") as f: f.write(f"{stamp(-500 + n)} run ok\n")
    r = one(LOG, c)
check("a new time of the last run adds one, 5 are kept", len(r["last"]) == 5 and r["last"][0]["at"] == r["ran"] > r["last"][1]["at"], r["last"])
fresh(*made(), fire(-900), says("Sorry, I could not sign in"), END); r = one(MAIL)
check("a failed run is in them with its own words, not as new", [(x["found"], x["new"]) for x in r["last"]] == [("It could not sign in", False)], r["last"])
check("nothing but its own words goes", "SECRET" not in json.dumps(r) and "Sorry" not in json.dumps(r), r)

# The reporter
settings(MAIL, LOG)
sent = []; rep = S.Reporter(lambda *a: sent.append(a), checks=C.Checks()); rep.look()
check("the reporter sends the checks", [c["name"] for c in sent[0][2]["checks"]] == ["Shop mail", "Watcher"], sent)
class Going:
    on = True
    def look(self): return [{"name": "Job", "running": 5 if self.on else 0}]
    def add(self): return None
g = Going(); sent.clear(); rep = S.Reporter(lambda *a: sent.append(a), checks=g); rep.look(); rep.look(); check("a check still running is told once", len(sent) == 1, len(sent))
g.on = False; rep.look(); check("its end is told at once", len(sent) == 2 and not sent[-1][2]["checks"][0]["running"], len(sent))
S.Reporter(lambda *a: sent.append(a)).look(); check("and nothing about them without", "checks" not in sent[-1][2])
live.kill(); live.wait()
print("FAILED" if fails else "ALL PASS", fails); sys.exit(bool(fails))
