"""The words of the first questions, and what each answer does. No board, no claude. Usage: python3 test/start_words.py"""
import json, os, sys, tempfile, time
from pathlib import Path

home = Path(tempfile.mkdtemp()); os.environ["HOME"] = str(home)
conf = home / ".config/review-board"; conf.mkdir(parents=True)
(conf / "config.json").write_text(json.dumps({"owner": "Sam", "bin": "/opt/board/bin"}))
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "agent")); sys.dont_write_bytecode = True
import learn, start

fails = 0
def check(name, ok, more=""):
    global fails
    fails += not ok
    print("ok  " if ok else "FAIL", name, "" if ok else str(more)[:700])


posts, turns, reply = [], [], [""]
def call(method, path, data=None, **k): posts.append((method, path, data)); return {"ok": True}
def turn(text): turns.append(text); return reply[0]
pick = lambda n, title, open=True: {"task": f"t{n}", "id": f"{n:012x}", "title": title, "name": f"s{n}", "open": open}


bad = ['Yes: <b>x</b> [y](https://example.org) | `z` example.com ' + "w" * 80, "Yes", "Sign-up page", "Sign-up page", "\u200byes: go", "x" * 200]
labels = []
for t in bad:
    labels.append(start.label(t, labels))
ok = [1 <= len(x) <= 40 and not any(c in x for c in "<>[]{}`*|") and "://" not in x and ".com" not in x and not x.lower().startswith("yes:") for x in labels]
check("a title becomes a button the board takes, each one different", all(ok) and len(set(labels)) == len(labels), labels)

two = start.go({"picks": [pick(1, "Sign-up page"), pick(2, "Import old recipes")]}, call, turn)
check("two picks: four questions", (two["of"], two["steps"][0]) == (4, "first") and len(turns) == 1 and "/opt/board/bin/review rules" in turns[0] and "no yes" in turns[0], (two, turns))
check("an empty answer from the assistant: both tasks say they were not reached", [p[1] for p in posts] == ["/api/items/t1", "/api/items/t2"] and "could not be reached" in posts[0][2]["summary"], posts)
posts.clear(); turns.clear(); reply[0] = "unreached: t2"
start.go({"picks": [pick(1, "A"), pick(2, "B")]}, call, turn)
check("only the one that was not reached says so", [p[1] for p in posts] == ["/api/items/t2"], posts)
posts.clear(); reply[0] = "Something broke before I could answer."
start.go({"picks": [pick(1, "A")]}, call, turn)
check("a turn that never ran reached nobody", [p[1] for p in posts] == ["/api/items/t1"], posts)
turns.clear(); posts.clear()
one = start.go({"picks": [pick(3, "Seeds", False)]}, call, turn)
check("one pick that is not open: no message to anyone, three questions", not turns and not posts and one["of"] == 3 and start.question(one).startswith("1 of 3. It is on your board. How should I write to you?"), (one, turns))
many = start.go({"picks": [pick(n, f"T{n}", False) for n in range(1, 6)]}, call, turn)
check("three picks at most as buttons", start.choices(many) == ["T1", "T2", "T3", start.ONLY] and "All 5 are on your board." in start.question(many), start.question(many))
off = start.go({"picks": [pick(1, "A", False), pick(2, "B", False)]}, call, turn, False)
check("with Auto learning off, nothing is asked that could not be kept", off["steps"] == ["first", "make"] and off["of"] == 2, off)
check("nothing picked: no questions", start.go({"picks": []}, call, turn) is None)

check("a choice is known whatever the capitals or the full stop", start.answer(many, {"text": "only tell me where they stand."}) == 3 and start.answer(many, {"text": "T2"}) == 1)
check("other words are not one", start.answer(many, {"text": "what is the time"}) is None and start.answer(many, {"text": "T2", "about": {"id": "x"}}) is None)
rules = learn.Rules(conf)
for step, (ask, options) in start.RULES.items():
    for choice, rule in options.items():
        check(f"the rule for \"{choice}\" passes the check of every rule", learn.check(rule) == "", learn.check(rule))
state = {"steps": ["write", "alone", "make"], "n": 0, "of": 3, "picks": [], "on": 1}
said, note = start.take(state, 3, call, turn, rules)
check("Skip makes no rule", (said, note) == ("", "") and not rules.load()["rules"])
start.take(state, 1, call, turn, rules); start.take(state, 1, call, turn, rules)
check("an answer makes its rule once", [(r["rule"], r["by"]) for r in rules.load()["rules"]] == [("Keep replies short, and give the reason in one line.", "start")], rules.load()["rules"])
state["n"] = 2
check("Nothing now ends it", start.take(state, 3, call, turn, rules)[1] == "")
check("something new goes to the assistant", "Start it" in start.take(state, 0, call, turn, rules)[1] and "one question at a time" in start.take(state, 0, call, turn, rules)[1])

now = 1_800_000_000.0
s = {"since": now}
check("today's question is free", "is still free" in start.learning_note(s, now))
check("a reply without one costs nothing", start.asked(s, "Done.", now) == "Done." and "asked_on" not in s)
check("one is counted and its mark goes", start.asked(s, "Which?\n[[asked]]\n[[buttons: A | B]]", now) == "Which?\n[[buttons: A | B]]" and "used up" in start.learning_note(s, now))
check("free again the next day", "is still free" in start.learning_note(s, now + 86400))
check("nothing after 14 days, or on a board from before", start.learning_note(s, now + 15 * 86400) == "" and start.learning_note({}, now) == "")

print("FAILED" if fails else "ALL PASS", fails)
sys.exit(bool(fails))
