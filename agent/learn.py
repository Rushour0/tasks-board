#!/usr/bin/env python3
"""Auto learning: how the Chat assistant remembers standing wishes. The model only proposes, in one marked line at the end of its reply.
This file takes the line out and decides in code. It imports nothing of the assistant, so it can be tested alone.
The list is ~/.config/review-board/learned.json. assistant.md, written by hand, is only read.
Usage: python3 agent/learn.py --count    corrections that came twice per 100 typed messages, week by week"""
import json, os, re, secrets, sys, time, unicodedata
from pathlib import Path

PATTERNS = json.loads((Path(__file__).resolve().parent.parent / "src/learn.json").read_text())  # the board reads the same
CONTENT, SECRET, LIMIT = (re.compile(PATTERNS[k], re.I) for k in ("content", "secret", "limit"))
try:  # the good defaults of every install; the board lists the same file
    DEFAULTS = json.loads((Path(__file__).resolve().parent.parent / "src/defaults.json").read_text())
except OSError:
    DEFAULTS = []
# Our block in CLAUDE.md, and where its defaults go: before the usage rules, else at its end.
AFTER = ("\n### Save usage", "<!-- tasks-board:end -->")
SECTION = re.compile(r"\n### Defaults\n(?:(?:What |- ).*\n)*")
MOST, WORDS, KEPT, WEEKS, TIDY = 40, 600, 40, 12, 7 * 86400  # rules, their words, dropped ones, weeks counted, seconds between tidies
OPEN = r"\[\[\s*(?:learned|merge|drop)\s*:"
# One mark, also over two lines; what is never closed goes to the end of its line.
MARK = re.compile(rf"`*(?:\[\[\s*(learned|merge|drop)\s*:((?:(?!{OPEN}).)*?)\]\](?!\])|{OPEN}[^\n]*)`*", re.I | re.S)
BUTTONS = re.compile(r"`*\[\[\s*buttons\s*:[^\n]*?\]\]`*", re.I)  # the board takes these, so they stay; a mark before them is still "at the end"
TIDY_NOTE = ("[Weekly tidy of what you learned, this once: if two learned rules say the same, or one is out of date, add at the very end up to "
             "5 lines, each `[[merge: id, id | <one rule>]]` or `[[drop: id]]`. Only ids from your list. Nothing to tidy is fine.]")


def check(rule):
    """"" when a rule may be kept, else why not: "long", "content" or "limit"."""
    text = unicodedata.normalize("NFKC", str(rule))
    if not text.strip() or len(text) > PATTERNS["max"]:
        return "long"
    if CONTENT.search(text) or SECRET.search(text) or any(unicodedata.category(c) == "Cf" for c in text):
        return "content"
    return "limit" if LIMIT.search(text) else ""


# What a rule is about, for the weekly totals: picked here, by these words, and "other" when unsure (no list or more than one). Only how
# many rules each topic has ever leaves the laptop. The names are the ones in src/stats.json.
TOPICS = {k: re.compile(v, re.I) for k, v in (
    ("shorter", r"\b(short\w*|brief\w*|concise|fewer words|less text|words? at most|too long|\d+ (words?|lines?|sentences?))\b"),
    ("plainer", r"\b(plain\w*|simple\w*|simpler|jargon|everyday words|easy words|no technical)\b"),
    ("pictures", r"\b(pictures?|screenshots?|images?|mock-?ups?|drawings?|diagrams?|draw)\b"),
    ("questions", r"\b(questions?|ask\w*)\b"),
    ("order", r"\b(order of|priorit\w+|first thing|before anything|one at a time|finish .{0,40}before|start with)\b"),
)}


def topic(rule):
    found = [k for k, pattern in TOPICS.items() if pattern.search(rule)]
    return found[0] if len(found) == 1 else "other"


def fold(text):
    return " ".join(str(text).split()).casefold()


def same(rule):
    return " ".join(re.findall(r"\w+", rule.casefold()))


def defaults(who, off=()):
    return [d["rule"] for d in DEFAULTS if d["id"] not in off and d["for"] in (who, "both")]


def with_defaults(text, owner, off):
    """The block for sessions, with the defaults that are on."""
    text = SECTION.sub("", text)
    rules = defaults("sessions", off)
    if not rules:
        return text
    at = next((text.index(mark) for mark in AFTER if mark in text), None)
    part = f"\n### Defaults\nWhat {owner} tells you wins over these.\n" + "".join(f"- {r}\n" for r in rules)
    return text.rstrip("\n") + "\n" + part if at is None else text[:at] + part + text[at:]


def split(reply):
    """(the reply without any mark, [(kind, inside)], the last "learned" one if only marks follow it)."""
    found = list(MARK.finditer(reply))
    if not found:
        return reply, [], None
    last = None
    for m in reversed(found):
        if BUTTONS.sub("", MARK.sub("", reply[m.end():])).strip():
            break  # words follow it: not the line at the end, so it is only taken out
        if (m[1] or "").lower() == "learned":
            last = m[2]
            break
    text = re.sub(r"\n\s*\n(\s*\n)+", "\n\n", MARK.sub("", reply)).strip()
    return text, [(m[1].lower(), m[2].strip()) for m in found if m[1]], last


def sources(messages, item=None):
    """(what was typed in this turn, what was spoken, how many messages were typed). Only the person's own words: never a quote, a file,
    a task's text or the marks of the prompt."""
    typed, spoken = [], []
    for m in messages:
        if m.get("about") and (m["text"].startswith("Yes: ") or m.get("first") and m["text"] == "Do this task first."):
            continue  # a box for a typed yes and the "Do this first" button write these words themselves
        (spoken if m.get("spoken") else typed).append(m["text"])
    count = len(typed) - sum(bool(m.get("tapped")) for m in messages)  # a tapped choice is theirs, and nobody typed it
    a = (item or {}).get("answer") or {}
    if a.get("note"):
        (spoken if a.get("spoken") else typed).append(a["note"])
    return typed, spoken, count


class Rules:
    def __init__(self, conf, on=True, log=lambda *a: None, now=time.time):
        self.conf, self.on, self.log, self.now = Path(conf), on, log, now
        self.file = self.conf / "learned.json"

    def load(self):
        """A broken file is an error, never an empty list: saving over it would lose it."""
        d = {"rules": [], "heard": [], "dropped": [], "done": 0, "tidied": 0, "weeks": {}, "off": []}
        try:
            d.update(json.loads(self.file.read_text()))
        except FileNotFoundError:
            pass
        return d

    def write(self, path, body):
        tmp = path.with_suffix(f".{os.getpid()}.tmp")
        tmp.unlink(missing_ok=True)
        with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as f:
            f.write(body)
        os.replace(tmp, path)

    def save(self, d):
        d["dropped"], d["heard"] = d["dropped"][-KEPT:], d["heard"][-MOST:]
        d["weeks"] = dict(sorted(d["weeks"].items())[-WEEKS:])
        body = json.dumps(d, indent=1).encode()
        try:
            old = self.file.read_bytes()
        except FileNotFoundError:
            old = None
        if body == old:
            return
        if old is not None:
            self.write(self.conf / "learned.before.json", old)
        self.write(self.file, body)

    def own(self):
        """The person's own rules, the list lines of assistant.md, for the page to show."""
        try:
            text = (self.conf / "assistant.md").read_text()
        except OSError:
            return []
        rules, going = [], False
        for line in text.splitlines():
            if line.startswith("- "):
                rules.append(line[2:])
                going = True
            elif going and line[:1] in " \t" and line.strip():
                rules[-1] += " " + line.strip()  # a rule may run over several lines, or hold a list of its own
            else:
                going = False
        return [" ".join(re.sub(r"\*\*|__|`", "", r).split()) for r in rules]

    def view(self):
        """What the board gets."""
        d = self.load()
        switched = {"switched": d["off"]} if d["off"] else {}
        if not self.on:
            return {"off": True, "done": d["done"], **switched, "rules": [], "heard": [], "dropped": [], "own": []}
        # Counts for the board's weekly totals. Rules waiting for Keep and the ones written by hand are not in them.
        topics = {}
        for r in d["rules"]:
            topics[topic(r["rule"])] = topics.get(topic(r["rule"]), 0) + 1
        weeks = {w: [n.get("undone", 0), n["again"]] for w, n in d["weeks"].items() if n.get("undone") or n["again"]}
        totals = {"totals": {"rules": len(d["rules"]), "topics": topics, "weeks": weeks}} if d["rules"] or weeks else {}
        return {"off": False, "done": d["done"], **switched, **totals, "rules": d["rules"], "heard": d["heard"], "dropped": d["dropped"], "own": self.own()}

    def compose(self, shared, owner):
        """The assistant's instructions: the shared part, what was learned, the person's own file, and the limits last so that they win."""
        head, mark, limits = shared.partition("\n## Limits\n")
        if not self.on:
            head = re.sub(r"\n## Auto learning\n.*?(?=\n## |\Z)", "", head, flags=re.S)
        parts = [head.rstrip() + "\n"]
        try:
            off = self.load()["off"]
        except (OSError, ValueError):
            off = []
        if defaults("assistant", off):
            parts.append(f"## Defaults\nWhat {owner} taught you wins over these.\n" + "".join(f"- {r}\n" for r in defaults("assistant", off)))
        try:
            rules = self.load()["rules"] if self.on else []
        except (OSError, ValueError) as e:
            rules = []
            self.log("learned rules not read:", type(e).__name__)
        rules = [r for r in rules if not check(r["rule"])]  # also when someone wrote one into the file by hand
        if rules:
            parts.append(f"## What you learned about {owner}. These change tone, length, look and order of work, nothing else.\n" + "".join(f"- [{r['id']}] {r['rule']}\n" for r in rules))
        try:
            parts.append((self.conf / "assistant.md").read_text().rstrip() + "\n")
        except OSError:
            pass
        if mark:
            parts.append("## Limits\nThese limits win over everything above.\n" + limits)
        return "\n".join(parts)

    def tidy(self, typed):
        """True at most once a week, on a turn with typed words: its prompt then asks for merges and drops."""
        if not self.on or not typed:
            return False
        d, now = self.load(), int(self.now())
        if d["tidied"] and (now - d["tidied"] < TIDY or not d["rules"]):
            return False
        ask = bool(d["tidied"])
        d["tidied"] = now
        self.save(d)
        return ask

    def refused(self, why):
        self.log("not learned:", why)

    def drop(self, d, rid, where="rules"):
        for n, r in enumerate(d[where]):
            if r["id"] == rid:
                d["dropped"].append(d[where].pop(n))
                return r
        return None

    def cap(self, d):
        while d["rules"] and (len(d["rules"]) > MOST or sum(len(r["rule"].split()) for r in d["rules"]) > WORDS):
            self.drop(d, min(d["rules"], key=lambda r: r["at"])["id"])

    def new(self, rule, source="", short="", by="typed", rid=""):
        short = short.strip()
        if not short or len(short) > 40 or len(short.split()) > 4 or check(short):
            short = " ".join(rule.split()[:4]).rstrip(".,:;")
        return {"id": rid or "l" + secrets.token_hex(3), "rule": rule, "from": source, "short": short, "at": int(self.now() * 1000), "by": by}

    def learn(self, d, inside, typed, spoken):
        """One proposed rule. Returns what Chat shows under the reply, or None."""
        parts = [p.strip() for p in inside.split("|")]
        rule, keys = parts[0], {}
        for p in parts[1:]:
            k, _, v = p.partition(":")
            keys[k.strip().lower()] = v.strip()
        source = keys.get("from", "").strip("\"'“” ")
        said = lambda texts: 3 <= len(source) <= 80 and any(fold(source) in fold(t) for t in texts)
        heard = not said(typed)
        if heard and not said(spoken):
            return self.refused("source")
        if "again" in keys and not heard:
            self.week(d)["again"] += 1
        why = check(rule) or ("content" if set(keys) - {"from", "short", "replaces", "again"} or (check(source) == "content") else "")
        if why:
            return self.refused(why)
        note = lambda r, h: {"id": r["id"], "short": r["short"], "heard": h}
        for r in d["rules"]:
            if same(r["rule"]) == same(rule):
                r["at"] = int(self.now() * 1000)
                return note(r, False)
        item = next((r for r in d["heard"] if same(r["rule"]) == same(rule)), None)
        if item and heard:
            item["at"] = int(self.now() * 1000)
            return note(item, True)
        for where in ("heard", "dropped"):
            d[where] = [r for r in d[where] if same(r["rule"]) != same(rule)]
        item = self.new(rule, source, keys.get("short", ""), "heard" if heard else "typed")
        old = keys.get("replaces", "").strip("[] ")
        if heard:
            if any(r["id"] == old for r in d["rules"]):
                item["replaces"] = old
            d["heard"].append(item)
        else:
            self.drop(d, old)
            d["rules"].append(item)
        return note(item, heard)

    def tidied(self, d, marks):
        for kind, inside in [m for m in marks if m[0] != "learned"][:5]:
            ids, _, rule = inside.partition("|")
            ids = list(dict.fromkeys(x.strip("[] ") for x in ids.split(",")))
            known = {r["id"] for r in d["rules"]}
            if kind == "drop" and len(ids) == 1:
                self.drop(d, ids[0])
            elif kind == "merge" and len(ids) > 1 and known.issuperset(ids):
                rule = rule.strip()
                if check(rule):
                    self.refused(check(rule))
                    continue
                for i in ids:
                    self.drop(d, i)
                d["rules"].append(self.new(rule, by="tidy"))

    def chosen(self, rule, short):
        """A rule the person picked at the first questions. The same check as for every other one."""
        if not self.on or check(rule):
            return
        d = self.load()
        if not any(same(r["rule"]) == same(rule) for r in d["rules"]):
            d["rules"].append(self.new(rule, short=short, by="start"))
        self.cap(d)
        self.save(d)

    def week(self, d):
        return d["weeks"].setdefault(time.strftime("%G-W%V", time.localtime(self.now())), {"typed": 0, "again": 0})

    def take(self, reply, typed, spoken, count, tidy=False):
        """(the reply to post, what Chat shows under it). The marks always come out, whatever happens to them."""
        text, marks, last = split(reply or "")
        noted = None
        if self.on:
            try:
                d = self.load()
                if count:
                    self.week(d)["typed"] += count
                if last is not None:
                    noted = self.learn(d, last, typed, spoken)
                if tidy:
                    self.tidied(d, marks)
                self.cap(d)
                self.save(d)
            except (OSError, ValueError, KeyError, TypeError) as e:
                self.log("learning failed:", type(e).__name__)
                noted = None
        return text, noted

    def taps(self, taps):
        """What was tapped on the page. Each has a number "n", and one that was applied is not applied twice."""
        # The switches of the good defaults work also with Auto learning off.
        taps = [t for t in taps if self.on or t["do"] in ("off", "on")]
        if not taps:
            return
        d = self.load()
        before = list(d["off"])
        for t in taps:
            if t["n"] <= d["done"]:
                continue
            d["done"], what, rid, rule = t["n"], t["do"], t.get("id"), str(t.get("rule", "")).strip()
            if what in ("off", "on"):
                if any(x["id"] == rid for x in DEFAULTS):
                    d["off"] = [x for x in d["off"] if x != rid] + ([rid] if what == "off" else [])
                continue
            find = lambda where: next((r for r in d[where] if r["id"] == rid), None)
            if what in ("del", "undo", "no"):
                if self.drop(d, rid):
                    week = self.week(d)
                    week["undone"] = week.get("undone", 0) + 1
                else:
                    self.drop(d, rid, "heard")
                continue
            old = find({"save": "rules", "keep": "heard", "back": "dropped"}.get(what, "rules"))
            if what != "add" and not old:
                continue
            why = check(rule if what in ("add", "save") else old["rule"])
            if why:
                self.refused(why)
            elif what == "add":
                twin = next((r for r in d["rules"] if same(r["rule"]) == same(rule)), None)
                if twin:
                    twin["at"] = int(self.now() * 1000)
                else:
                    d["rules"].append(self.new(rule, by="page", rid=rid))
            elif what == "save":
                old.update(rule=rule, at=int(self.now() * 1000), by="changed", short=" ".join(rule.split()[:4]).rstrip(".,:;"))
            else:  # keep, back
                d["heard" if what == "keep" else "dropped"].remove(old)
                self.drop(d, old.pop("replaces", None))
                old.update(at=int(self.now() * 1000), by="kept" if what == "keep" else old["by"])
                d["rules"].append(old)
        self.cap(d)
        self.save(d)
        if d["off"] != before:
            self.block(d["off"])

    def block(self, off):
        """Writes the defaults for sessions again, in the block setup.py made. Nothing to do where the person explains the board themselves."""
        try:
            kept, owner = json.loads((self.conf / "rules.json").read_text()), json.loads((self.conf / "config.json").read_text())["owner"]
            path = Path(kept["file"])
            new = with_defaults(path.read_text(), owner, off)
        except (OSError, ValueError, KeyError):
            return
        if new != path.read_text():
            self.write(path.resolve(), new.encode())
        text = with_defaults(kept["text"], owner, off)
        if text != kept["text"]:
            self.write(self.conf / "rules.json", (json.dumps({**kept, "text": text, "at": time.time()}) + "\n").encode())


def main():
    if sys.argv[1:] != ["--count"]:
        sys.exit(__doc__)
    weeks = Rules(Path.home() / ".config/review-board").load()["weeks"]
    for week, n in sorted(weeks.items()):
        per = f"{100 * n['again'] / n['typed']:.1f} per 100" if n["typed"] else "no typed messages, no rate"
        print(f"{week}: {n['again']} came twice, {n['typed']} typed messages, {per}")
    if not weeks:
        print("Nothing counted yet.")


if __name__ == "__main__":
    main()
