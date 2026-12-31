#!/usr/bin/env python3
"""Stop hook, every session. The person manages everything from their task board, so a session may not end its turn with
  1. a question, or a wait for their yes, that has no link to an item they can answer now
  2. news of a release or a finished milestone that never reached the board.

Each is sent back once per stop. If the session still ends on an unlinked question, the hook posts it to the board's Chat itself.
Scripted `claude -p` runs are left alone, except in the folders listed under "always" in the settings.
Any internal error, or a board that does not answer, lets the message through.
"""
import hashlib, json, os, re, subprocess, sys, time, urllib.error, urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "bin"))
sys.dont_write_bytecode = True
from board import BASE, BIN, CONF, OWNER, SET, look_daily

NAME = re.escape(OWNER.split()[0][:4]) if OWNER != "the user" else "you"

YES = r"(?:yes|ok|okay|go-ahead|approval|confirmation)"
ASKS = re.compile("|".join((
    r"(?<!tasks )(?<!task )(?<!steps )(?<!step )(?<!something )(?<!anything )(?<!everything )\bwait(?:s|ing) (?:on|for) (?:you|your|NAME_\w*)\b",
    r"(?<!that )(?<!who )(?<!sessions )\bneeds? (?:you\b(?! to know)|your (?:typed |explicit )?(?:YES_|call|decision|review|answer|input|go)\b)",
    r"\bdecisions? (?:for you|only you)|\b(?:it's|is|are) your (?:decisions?|call)\b|\bfor you to (?:review|decide|approve|check)",
    r"\b(?:after|until|once|before) (?:you say |you type |you give |i have |i get )?(?:your |a )?(?:typed |explicit )?[\"'\u201c]?YES_\b[^.\n]{0,20}\b(?:in (?:this |its own |the )?(?:chat|session)|here|from you)\b",
    r"\byour (?:typed |explicit )?yes\b[^.\n]{0,60}\b(?:here|in (?:this )?(?:chat|session))\b",
    r"\bhas to be (?:typed|said|given) (?:in|here)\b",
    r"\b(?:should|shall|may|can) i\b[^.\n]*\?|\b(?:do you want|want me to|would you like)\b[^.\n]*\?|\bwhich (?:one )?(?:should|do you)\b[^.\n]*\?",
)).replace("NAME_", NAME).replace("YES_", YES), re.I)
# "Type 'yes both'": looked for with the quotes still in place. Elsewhere quoted words are labels on a screen.
TYPE_THIS = re.compile(r"\b(?:type|reply|say|answer|tell me)(?: with)?:? [\"'\u201c*`]+[^\"'\u201d\n]{0,40}\b(?:yes|go|ok|push|merge|deploy|approve)\b", re.I)
QUOTED = re.compile(r"\"[^\"\n]*\"|\u201c[^\u201d\n]*\u201d")
QUIET = re.compile(r"^\W*(?:nothing|nobody|no one)\b[^.]*\b(?:needs?|wait\w*)\b|^\W*(?:if|when)\b(?![^.]*\?)", re.I)  # "Nothing needs you"; how a screen behaves
ENDS_ASKING = re.compile(r"\?[\s*_`)\"']*\Z")
LINK = re.compile(re.escape(BASE) + r"/t/([a-z0-9-]+)")
# News worth hearing about, stated as done. Plans ("goes live after"), negations and old news do not count.
NEWS = re.compile(r"\b(?:is|are|now|went) (?:now )?(?:live|released|deployed|shipped)\b|\b(?:released|deployed|shipped) (?:it |them |v?\d|to (?:the )?(?:demo|staging|prod\w*|qa|users))|\bmilestone\b[^.\n]{0,40}\b(?:done|finished|complete|reached)\b", re.I)
NOT_NEWS = re.compile(r"\b(?:not|n't|isn't|aren't|nothing|never|until|once|after|when|if|before|already|whether|faults?|bugs?|still|was|were|will|would|yet|unless)\b", re.I)
TOLD = re.compile(r"\breview\W+(?:say|done|ask)\b|\breview\W+task\b.*--state\W+done", re.S)


def sentences(msg):
    msg = re.sub(r"```.*?```|^\s*[>|].*$", " ", msg, flags=re.S | re.M)  # code, quoted text and tables are not the session talking
    return [x.strip() for x in re.split(r"(?<=[.!?])\s+|\n+", msg) if x.strip()]


def asking(msg):
    """The sentence that asks, or None."""
    all_ = sentences(msg)
    found = [x for x in all_ if TYPE_THIS.search(x) or (not QUIET.search(x) and ASKS.search(QUOTED.sub("", x)))]
    return found[-1] if found else all_[-1] if all_ and ENDS_ASKING.search(all_[-1]) else None


def news(msg):
    return next((x for x in sentences(msg) if NEWS.search(x) and not NOT_NEWS.search(x) and not x.endswith("?")), None)


def closed(ids):
    """The linked items nobody can answer now. Empty when one is open, or when the board does not say."""
    out = []
    for i in list(dict.fromkeys(ids))[:4]:
        try:
            req = urllib.request.Request(f"{BASE}/api/items/{i}", headers={"Authorization": "Bearer " + (CONF / "publish.key").read_text().strip(), "User-Agent": "review-link"})
            with urllib.request.urlopen(req, timeout=2) as r:
                item = json.load(r)
        except urllib.error.HTTPError as e:
            if e.code != 404:
                return []
            item = {"state": "missing"}
        except (OSError, ValueError):
            return []
        if item.get("state") == "review":
            return []
        out.append(f"{i} ({item.get('state')})")
    return out


def words(text):
    return {w for w in re.findall(r"[a-z0-9]{4,}", text.lower()) if w not in ("live", "with", "from", "that", "this", "have", "they", "your", "demo", "passes", "check", "phone", "desktop", "since")}


def told(path, new):
    """Whether this turn, or another session today, already posted it. Unknown counts as yes."""
    try:
        for line in (CONF / "said.jsonl").read_text().splitlines()[-200:]:
            e = json.loads(line)
            if time.time() - e["at"] < 86400 and (w := words(new)) and len(w & words(e["text"])) >= max(1, .5 * len(w)):
                return True
    except (OSError, ValueError, KeyError):
        pass
    try:
        with open(path, "rb") as f:
            f.seek(0, 2)
            size = f.tell()
            f.seek(max(0, size - 4_000_000))
            lines = f.read().decode(errors="ignore").splitlines()
    except (OSError, TypeError):
        return True
    for line in reversed(lines):
        try:
            e = json.loads(line)
        except ValueError:
            continue
        c = (e.get("message") or {}).get("content")
        if e.get("type") == "user" and not e.get("isMeta") and not e.get("isSidechain") and (isinstance(c, str) or not any(x.get("type") == "tool_result" for x in c or [])):
            return False  # the start of this turn
        if e.get("type") == "assistant" and any(x.get("type") == "tool_use" and TOLD.search(str((x.get("input") or {}).get("command", ""))) for x in c or [] if isinstance(x, dict)):
            return True
    return True


def leave_trace(ask):
    """Second pass: the session was told and still ends on an unlinked question, so the person hears of it anyway. Once per question."""
    f = CONF / "asked.json"
    try:
        seen = json.loads(f.read_text())
    except (OSError, ValueError):
        seen = {}
    key = hashlib.sha256(re.sub(r"\W+", " ", ask.lower()).encode()).hexdigest()[:16]
    if time.time() - seen.get(key, 0) < 6 * 3600:
        return
    f.write_text(json.dumps({**{k: v for k, v in seen.items() if time.time() - v < 86400}, key: time.time()}))
    subprocess.run([str(Path(__file__).resolve().parent.parent / "bin/review"), "say", f"A session is waiting for you and did not put it on the board:\n\n> {ask[:300]}"],
                   capture_output=True, timeout=6)


REASON = f"""{OWNER} reviews on their phone through {BASE}, and this message asks them for something they cannot answer there: WHY_
0. First, can you settle it yourself? If an earlier answer covers it, or it is easy to undo and has one sensible answer, do that and say so. Money, sent messages, deletes, pushes and deploys always need asking.
1. For each ask that is left, run `{BIN}/review ask` (see `review --help`). It needs a short question, 2 to 4 answers, your suggested answer with its reason, and a research file showing what you checked. It must be answerable in ten seconds from a phone. Judge product choices by one rule: the person thinks less and presses less.
   Reuse the same id if the ask is already on the board and nothing changed: then just send its link. `review list` shows what is there.
   No local file paths, artifact links, secrets or customer personal data.
2. Run `{BIN}/review wait <id> ...` in the background. The answer wakes you.
3. Send the message again, short, with the printed link beside each ask.
Answers from the board are {OWNER}'s decisions, but a tap is no yes for a push, deploy, sent mail or delete. For those ask with `--yes "the exact words"` (`{BIN}/review ask push-1 --title "Put it on GitHub?" --yes "Put it on GitHub" --option "Not now" ...`), then `{BIN}/review wait push-1` in the background. Go on only when it prints "yes": true with those words, or {OWNER} typed them in this session. The yes counts once and only for that.
If you are not asking for anything, repeat your message without the wording that sounds like an ask."""

NEWS_REASON = f"""{OWNER} follows everything from {BASE}, and this message says something is released or finished without telling them there:
WHY_
If it is new, run `{BIN}/review say "<what they have now, five short lines at most, with the link to see it>"`, and mark its item done.
Then send your message again. If it is old news, or {OWNER} already heard it there, just send your message again."""


def judge(d):
    """What to send back to the session, or None."""
    cwd = Path(d.get("cwd") or "/")
    always = any(cwd == r or r in cwd.parents for r in (Path(x).expanduser() for x in SET.get("always", [])))
    if os.environ.get("CLAUDE_CODE_ENTRYPOINT", "").startswith("sdk") and not always:
        return None
    msg, again = d.get("last_assistant_message") or "", d.get("stop_hook_active")
    ask, ids = asking(msg), LINK.findall(msg)
    if ask:
        shut = closed(ids) if ids else []
        if not ids or shut:
            if again:
                return leave_trace(ask)
            why = f"the linked item is not open for an answer: {', '.join(shut)}. Put it back up with `review ask` and the same id." if shut else "there is no link to a question on the board."
            return REASON.replace("WHY_", f"{why}\n   The words: {ask[:200]}")
    if not again and (new := news(msg)) and not told(d.get("transcript_path"), new):
        return NEWS_REASON.replace("WHY_", f"   {new[:200]}")


if __name__ == "__main__":
    look_daily()
    try:
        reason = judge(json.load(sys.stdin))
        if reason:
            print(json.dumps({"decision": "block", "reason": reason}))
    except Exception as e:
        print(f"review-link hook: {e}", file=sys.stderr)
