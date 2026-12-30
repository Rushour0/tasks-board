"""A code review's own page: the parser, the person's changes, the words to type, the typed yes, the group in Tasks, the API and the screen.
Needs an empty local board (test/all.py starts one).
Usage: BASE=http://localhost:8799 uv run --with playwright==1.58.0 python test/review_page.py   (OUT=<folder> keeps pictures)"""
import datetime, glob, hashlib, hmac, json, os, shutil, subprocess, sys, tempfile, time, urllib.error, urllib.parse, urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
BASE, CONF, OUT = os.environ.get("BASE", "http://localhost:8799"), Path.home() / ".config/review-board", os.environ.get("OUT")
assert "localhost" in BASE, "local board only"
PUB = (CONF / "publish.key").read_text().strip()
COOKIE = hmac.new((CONF / "view.key").read_text().strip().encode(), b"tasks-board-session-v1", hashlib.sha256).hexdigest()
exe = [f for f in glob.glob(os.path.expanduser("~/Library/Caches/ms-playwright/chromium_headless_shell-1208/*/*")) if os.path.basename(f) in ("chrome-headless-shell", "headless_shell")][0]
fails, made = 0, []


def check(name, ok, more=""):
    global fails
    fails += not ok
    print("ok  " if ok else "FAIL", name, "" if ok else str(more)[:600])


def api(method, path, d=None):
    r = urllib.request.Request(BASE + "/api/" + path, method=method, data=None if d is None else json.dumps(d).encode(), headers={"authorization": "Bearer " + PUB})
    try:
        with urllib.request.urlopen(r, timeout=20) as out:
            return json.loads(out.read() or b"null")
    except urllib.error.HTTPError as e:
        return {"code": e.code}


class Stay(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a): return None


def web(path, form=None, origin=BASE, signed=True):
    """The signed-in browser, without following redirects: status, where it leads, the page."""
    h = {**({"cookie": "board=" + COOKIE + "; layout=list"} if signed else {}), **({"origin": origin} if form is not None else {})}
    r = urllib.request.Request(BASE + path, data=None if form is None else urllib.parse.urlencode(form).encode(), headers=h)
    try:
        with urllib.request.build_opener(Stay).open(r, timeout=20) as out:
            return out.status, "", out.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, e.headers.get("location") or "", e.read().decode()


get = lambda i: api("GET", "items/" + i)
ago = lambda days: str(datetime.datetime.now(datetime.timezone.utc).date() - datetime.timedelta(days))
CODE = "def find_member(member_id):\n    # - no club check\n    return Member.get(member_id)"


def body(pr=214, verdict="Ask for changes", ticket="SHOP-118", by="Chris", since=2, comments=None):
    if comments is None:
        comments = f"""### Small: tests/test_invites.py, line 12
The test only tries one club, so it would pass without this fix.
### Must fix: src/invites/lookup.py, line 88
A captain can type any member number and gets that person's name and mail, also from another club.
```py
{CODE}
```

### Should fix: src/invites/page.js, line 41
If the invite has expired, the page stays empty. People will think the site is broken."""
    head = f"PR: [PR {pr}](https://github.com/x/y/pull/{pr})\n" + (f"Ticket: [{ticket}](https://example.atlassian.net/browse/{ticket})\n" if ticket else "")
    return f"""{head}By: {by}
Since: {ago(since)}
Size: 5 files, small

Captains can invite members to a team by their number.

## {verdict}
It shows people from other clubs.

## Comments
{comments}

## Checked
- tests pass, invite tried by hand
- the mail was read

## Not checked
- old invites already sent
"""


def item(i, state="review", title=None, **k):
    made.append(i)
    api("DELETE", "items/" + i)
    out = api("PUT", "items/" + i, {"state": state, "project": "Club", "title": title or "Task " + i, "summary": "s", "silent": True, **k})
    time.sleep(.02)  # the order in the group is the order they were asked in
    return out


# The command gets a home of its own with only the key in it, so that nothing it remembers lands in the real one.
HOME = Path(tempfile.mkdtemp(prefix="board-home-"))
(HOME / ".config/review-board").mkdir(parents=True)
(HOME / ".config/review-board/publish.key").write_text(PUB)
CLI_ENV = {**os.environ, "HOME": str(HOME), "REVIEW_BOARD_URL": BASE, "REVIEW_SILENT": "1"}
command = lambda *a: subprocess.run([sys.executable, str(ROOT / "bin/review"), *a], capture_output=True, text=True, env=CLI_ENV)


def node(script):
    r = subprocess.run(["node", "--input-type=module", "-e", script], cwd=ROOT, capture_output=True, text=True)
    if r.returncode:
        sys.exit(r.stderr)
    return json.loads(r.stdout)


# ---- the parser and the words, without a board ----
got = node("""
import { parseReview as p, wordsOf, applied, buttonWords } from './src/review.js';
const full = %s, head = 'PR: [PR 9](https://x.test/pull/9)\\n';
const r = p(full), none = p(head + '## Approve'), one = p(head + '## Approve\\n## Comments\\n### Small\\nNice.'), two = p(head + '## Comment only\\n## Comments\\n### Should fix: a.py\\nOne.\\n### Should fix\\nTwo.');
console.log(JSON.stringify({
  r, none, words: [wordsOf(r, {}), wordsOf(one), wordsOf(none), wordsOf(two), wordsOf(r, { out: [0, 1] })], button: buttonWords(r, {}),
  applied: applied(r, { text: { 1: 'New text' }, out: [0] }).map((c) => [c.n, c.level, c.text]),
  bad: [p('## Approve'), p('PR: [PR 9](http://x.test/pull/9)\\n## Approve'), p('PR: [PR 9](javascript:alert(1))\\n## Approve'), p('PR: PR 9\\n## Approve'), p(head + 'Just words.'), p(''), p(null), p(undefined), p(head + '```\\n## Approve\\n```')],
  http: p(head + 'Ticket: [T-1](http://x.test)\\n## Approve').ticket, open: p(head + '## Approve\\n## Comments\\n### Small\\n```\\nnever closed\\n### Must fix\\nStill here.').comments.map((c) => c.level),
  fenced: p(head + '## Approve\\n## Comments\\n### Small\\nA.\\n~~~~\\n### Must fix\\n## Checked\\n- no\\n~~~~\\nB.'),
  long: wordsOf(p('PR: [' + 'a very long name '.repeat(9) + '](https://x.test/1)\\n## Ask for changes'), {}),
}));
""" % json.dumps(body()))
r = got["r"]
check("parser: the head, the sentence and the lists", [r[k] for k in ("pr", "by", "since", "size", "does", "verdict", "why")] == [{"text": "PR 214", "url": "https://github.com/x/y/pull/214"}, "Chris", ago(2), "5 files, small", "Captains can invite members to a team by their number.", "changes", "It shows people from other clubs."] and r["ticket"]["text"] == "SHOP-118" and r["checked"] == ["tests pass, invite tried by hand", "the mail was read"] and r["unchecked"] == ["old invites already sent"], r)
check("parser: worst first, each keeps its place in the body", [(c["level"], c["n"], c["line"]) for c in r["comments"]] == [("must", 1, 88), ("should", 2, 41), ("small", 0, 12)] and r["comments"][0]["file"] == "src/invites/lookup.py", r["comments"])
check("parser: the code is apart from the text, and a # or - inside it is nothing", r["comments"][0]["code"] == CODE and "def " not in r["comments"][0]["text"], r["comments"][0])
check("parser: a longer fence hides headings too", [c["text"] for c in got["fenced"]["comments"]] == ["A.\nB."] and "## Checked" in got["fenced"]["comments"][0]["code"] and got["fenced"]["checked"] == [], got["fenced"])
check("parser: parts may be missing", got["none"] == {"pr": {"text": "PR 9", "url": "https://x.test/pull/9"}, "ticket": None, "by": "", "since": "", "size": "", "does": "", "verdict": "approve", "why": "", "comments": [], "checked": [], "unchecked": [], "long": False}, got["none"])
check("parser: no PR, a link that is not https, no verdict or nothing at all is no review", got["bad"] == [None] * 9, got["bad"])
check("parser: an http ticket is left out, an unclosed fence loses no comment", got["http"] is None and got["open"] == ["must", "small"], (got["http"], got["open"]))
check("words", got["words"] == ["Ask for changes on PR 214, 3 comments", "Approve PR 9, 1 comment", "Approve PR 9, no comments", "Comment on PR 9, 2 comments", "Ask for changes on PR 214, 1 comment"] and got["button"] == "Ask for changes, 3 comments", got["words"])
check("words stay within 80", len(got["long"]) <= 80 and got["long"].endswith(", no comments"), got["long"])
check("edits: the changed text, without the one left out", got["applied"] == [[1, "must", "New text"], [2, "should", r["comments"][1]["text"]]], got["applied"])

if api("GET", "items"):
    sys.exit("This board has tasks in it. Use an empty one.")
try:
    # ---- the board ----
    W3, W2 = "Ask for changes on PR 214, 3 comments", "Ask for changes on PR 214, 2 comments"
    a = item("a", title="Invites from another club", body=body(), yes="Something else", research="Looked at the invite path.")
    item("b", title="Notes from calls, second look", body=body(pr=209, ticket="", by="Ana", since=1, verdict="Approve", comments=""))
    item("c", title="Chat and texts in one inbox", body=body(pr=97, ticket="SHOP-97", by="Sam", since=20))
    item("q", title="Round to whole numbers?", options=["Yes", "No"], pick=0, why="w")
    check("the words are the review's, whatever was sent", a["item"]["yes"] == W3 if "item" in a else a["yes"] == W3, a)
    check("and for one without comments", get("b")["yes"] == "Approve PR 209, no comments", get("b")["yes"])
    out = api("GET", "items/a/review")
    check("API: the review with its words, not typed", out["words"] == W3 and out["typed"] == 0 and out["verdict"] == "changes" and out["pr"]["text"] == "PR 214" and [sorted(c) for c in out["comments"]] == [["file", "level", "line", "text"]] * 3, out)
    check("API: no review is 404", api("GET", "items/q/review") == {"code": 404} and api("GET", "items/none/review") == {"code": 404})
    check("no key, no review", web("/api/items/a/review", signed=False)[0] == 401)

    web("/t/a")  # the first look stores where the ticket switch stands
    before = get("a")
    change = lambda i="a", **k: web(f"/t/{i}/review", k)
    check("another site cannot change a comment", web("/t/a/review", {"n": 0, "do": "out"}, origin="https://elsewhere.example")[0] == 403 and web("/t/a/review", {"n": 0, "do": "out"}, signed=False)[0] == 401 and get("a")["yes"] == W3)
    check("an empty or too long text is refused", change(n=1, do="edit", text="   ")[0] == 400 and change(n=1, do="edit", text="x" * 4001)[0] == 400 and get("a")["version"] == before["version"])
    check("so is an unknown change or number", change(n=1, do="gone")[0] == 400 and change(n="x", do="out")[0] == 400 and change(n=9, do="out")[0] == 409)
    check("a plain question has nothing to change", change("q", n=0, do="out")[0] == 409)
    res = change(n=0, do="out", at=1, of=3)
    after = get("a")
    check("leave one out: back to the page, with the place", res[:2] == (303, "/t/a?at=1&of=3"), res[:2])
    check("the words follow and it keeps its place", after["yes"] == W2 and after["updated"] == before["updated"] and after["yesAt"] > before["yesAt"], after)
    change(n=1, do="edit", text="  Check the club.\r\nAlways.  ")
    check("a changed text, trimmed, with its line breaks", api("GET", "items/a/review")["comments"][0]["text"] == "Check the club.\nAlways." and get("a")["yes"] == W2 and get("a")["yesAt"] == after["yesAt"])
    api("PUT", "items/a", {"state": "review", "body": body(), "yes": "Other words", "silent": True})
    check("the same text sent again: the changes stay", get("a")["yes"] == W2 and get("a")["edits"]["out"] == [0] and get("a")["edits"]["text"]["1"].startswith("Check"), get("a"))
    change(n=0, do="back")
    check("put back", get("a")["yes"] == W3)
    api("PUT", "items/a", {"body": body() + "\n", "silent": True})
    check("a new text drops the changes", "edits" not in get("a") and api("GET", "items/a/review")["comments"][0]["text"].startswith("A captain"), get("a"))
    api("PUT", "items/a", {"body": body(), "silent": True})

    # ---- Tasks, Home, Chat and the typed yes ----
    tasks = web("/all")[2]
    group = tasks[tasks.index("lane rev"):tasks.index("lane working")]
    check("Tasks: its own group under Needs you, oldest asked first", tasks.index("lane ask") < tasks.index("lane rev") < tasks.index("lane working") and group.index("/t/a") < group.index("/t/b") < group.index("/t/c") and "/t/q" not in group and tasks.count('href="/t/a"') == 1, group)
    check("they leave Needs you and have no typed-yes card", "Needs you<b>1</b>" in tasks and 'class="words"' not in tasks and "To review<b>3</b>" in tasks)
    check("they still count on the badge", 'data-count="4"' in tasks and '<b id="needs">4<' in tasks)
    check("a row says ticket or PR, who, and since when", "SHOP-118 · Chris" in group and "PR 209 · Ana" in group and "<time>2 days</time>" in group and "<time>1 day</time>" in group and "<time>20 days</time>" in group, group)
    check("not in Chat's yes bar", "Ask for changes" not in web("/chat")[2] and "Approve PR" not in web("/chat/log")[2] and 'class="yes-more"' not in web("/chat")[2])
    page = web("/t/a")[2]
    check("the page: its place in the group, no options", '<span class="n">1 of 3</span>' in page and 'class="rbar"' in page and 'class="opt" name="choice"' not in page and 'class="answer"' in page, page[-3000:])
    at = [page.find(x) for x in ("5 files, small.", 'class="verdict"', 'class="does"', 'class="cms"', "<summary>Details</summary>", "<h2>Checked</h2>", "<h2>Not checked</h2>", "What was checked")]
    check("verdict first, then what it does; Checked and Not checked on top of Details", -1 not in at and at == sorted(at) and "<summary>Checked" not in page and "<li>old invites already sent</li>" in page, at)
    check("the place may come from the address", '2 of 5</span>' in web("/t/a?at=2&of=5")[2])
    check("only small whole numbers are read", all('1 of 3</span>' in web("/t/a?" + q)[2] for q in ("at=9&of=3", "at=x&of=3", "at=1000&of=1000", "at=0&of=3", "at=2")))
    check("Home shows the oldest as the same page", 'class="rbar"' in web("/")[2])

    seen = get("a")["version"]
    change(n=1, do="edit", text="Another text.")
    res = web("/yes", {"id": "a", "words": W3, "word": "yes", "seen": seen, "at": 1, "of": 3})
    check("a page drawn before a change takes no yes, though the words are the same", res[:2] == (303, "/t/a?at=1&of=3&changed=1") and not get("a").get("typed") and get("a")["state"] == "review", res[:2])
    check("and says why", "This changed while you had it open. Read it again, then type yes." in web(res[1])[2])
    res = web("/yes", {"id": "a", "words": W3, "word": "no", "seen": get("a")["version"], "at": 1, "of": 3})
    check("another word: the same page again", res[:2] == (303, "/t/a?at=1&of=3") and not get("a").get("typed"), res[:2])
    res = web("/yes", {"id": "a", "words": W3, "word": "Yes.", "seen": get("a")["version"], "at": 1, "of": 3})
    check("yes: on to the next one", res[:2] == (303, "/t/b?at=2&of=3&posting=1"), res[:2])
    nxt = web(res[1])[2]
    check("with a note that has no Undo", '<div class="toast" role="status"><span>Posting</span></div>' in nxt and "2 of 3</span>" in nxt, nxt[:200])
    check("it is typed and the assistant has the words", get("a")["typed"] and get("a")["state"] == "building" and api("GET", "messages?after=0")[-1]["text"] == "Yes: " + W3)
    frozen = api("GET", "items/a/review")
    check("API: what was on the screen, with the time", frozen["typed"] > 0 and frozen["words"] == W3 and frozen["comments"][0]["text"] == "Another text.", frozen)
    check("after the yes nothing is changed here", change(n=1, do="edit", text="Late.")[0] == 409 and change(n=0, do="out")[0] == 409)
    api("PUT", "items/a", {"body": body(comments="### Must fix\nSwapped."), "silent": True})
    check("a new text from the session does not change it", api("GET", "items/a/review") == frozen, api("GET", "items/a/review"))
    api("PUT", "items/a", {"state": "done"})
    check("nor does closing it", api("GET", "items/a/review") == frozen)
    cli = command("comments", "a")
    check("review comments ID prints it", cli.returncode == 0 and json.loads(cli.stdout) == frozen, cli.stdout + cli.stderr)
    api("PUT", "items/a", {"state": "review", "body": body(), "silent": True})
    check("asked again, it needs a new yes", not get("a").get("typed") and api("GET", "items/a/review")["typed"] == 0)
    api("DELETE", "items/a")

    res = web("/yes", {"id": "c", "words": "Ask for changes on PR 97, 3 comments", "word": "yes", "seen": get("c")["version"], "at": 3, "of": 3})
    check("after the last one: the list, with the same note", res[:2] == (303, "/all?posting=1") and "<span>Posting</span>" in web(res[1])[2], res[:2])
    res = web("/yes", {"id": "b", "words": "Approve PR 209, no comments", "word": "yes"})
    check("a yes without a version works as before", res[:2] == (303, "/chat") and get("b")["typed"], res[:2])
    check("no group when nothing waits for review", "lane rev" not in web("/all")[2])

    item("m", body=body(pr=5)); web("/chat", {"text": "ask for changes on PR 5, 3 comments"})
    check("the words typed in Chat still count", get("m")["typed"] and api("GET", "items/m/review")["typed"] > 0)
    item("w", body=body(pr=6)); res = web("/t/w/answer", {"version": get("w")["version"], "choice": "", "note": "Ask Sam first."})
    check("an answer in own words works as before", res[:2] == (303, "/?sent=w&at=1") and "Ask Sam first." in web("/t/w")[2] and "lane rev" not in web("/all")[2], res[:2])
    item("n", body=body(pr=7)); api("PUT", "items/n", {"body": "Only a note now.", "silent": True})
    check("a text that is no review any more takes its words along", get("n")["yes"] == "")

    X = "<script>window.hacked=1</script>"
    bad = f"""PR: [{X}](https://x.test/1)
Ticket: [{X}](https://x.test/2"><b>)
By: {X}
Since: {X}
Size: {X}
{X}
## Ask for changes
{X}
## Comments
### Must fix: {X}, line 3
{X}
```
{X}
```
### Small: {X}
{X}
## Checked
- {X}
## Not checked
- {X}
"""
    item("x", title=X, body=bad, research=X)
    change("x", n=1, do="out")
    for path in ("/t/x", "/all", "/chat"):
        text = web(path)[2]
        check(f"all of it is text on {path}", "<script>window" not in text, text[max(0, text.find("<script>window") - 300):][:400])
    for i in ("m", "w", "n", "x", "q"):
        api("DELETE", "items/" + i)

    # ---- comments without a file, and the word limit ----
    item("g", body=body(pr=12, comments="### Must fix\nThe whole idea needs a second look.\n```\nnot posted\n```\n### Small\nThanks."))
    out = api("GET", "items/g/review")
    check("no file: posted as the review's own text, file empty and line 0", [(c["level"], c["file"], c["line"], c["text"]) for c in out["comments"]] == [("must", "", 0, "The whole idea needs a second look."), ("small", "", 0, "Thanks.")], out["comments"])
    cards = web("/t/g")[2].split('class="cms"')[1].split('class="folds"')[0]
    check("no file: the code is still there to read, under the name Code", cards.count("<details><summary>Code</summary>") == 1 and "not posted" in cards, cards)
    api("DELETE", "items/g")
    with tempfile.TemporaryDirectory() as tmp:
        research = Path(tmp) / "r.md"; research.write_text("Looked at the invite path and tried it by hand. " * 8)
        def ask(words):
            f = Path(tmp) / "b.md"; f.write_text(body(pr=13, comments="### Small\n" + "word " * words))
            return command("ask", "l", "--title", "Long one", "--summary", "s", "--project", "Club", "--yes", "Approve PR 13, 1 comment", "--option", "Not now", "--option", "Never", "--why", "w", "--research-file", str(research), "--body-file", str(f))
        short, long = ask(120), ask(150)
        warn = "over 150 words before Details: shorten the comments"
        check("review ask warns over 150 words, and still sends", short.returncode == long.returncode == 0 and warn not in short.stderr and warn in long.stderr and get("l")["yes"] == "Ask for changes on PR 13, 1 comment", (short.stderr, long.stderr))
    made.append("l"); api("DELETE", "items/l")
    got = node("""
import { parseReview as p } from './src/review.js';
const at = (n) => p('PR: [PR 1](https://x.test/1)\\n## Approve\\n## Comments\\n### Small\\n' + 'word '.repeat(n) + '\\n## Checked\\n- ' + 'many '.repeat(200)).long;
console.log(JSON.stringify([at(149), at(150)]));
""")
    check("the count: verdict, why, what it does and comments, not Details", got == [False, True], got)

    # ---- also note it on the ticket ----
    api("DELETE", "items/c")
    words = node("""
import { parseReview as p, wordsOf, ticketNote } from './src/review.js';
const r = p(%s), a = p('PR: [PR 3](https://x.test/pull/3)\\nTicket: [T-1](https://x.test/T-1)\\n## Approve'), c = p(%s), long = p('PR: [' + 'long name '.repeat(20) + '](https://x.test/pull/4071)\\nTicket: [LONGKEY-123456](https://x.test/t)\\n## Ask for changes');
console.log(JSON.stringify({ words: wordsOf(r, { note: true }), notes: [ticketNote(r, {}), ticketNote(a, {}), ticketNote(c, {}), ticketNote(r, { out: [0, 1] })], long: wordsOf(long, { note: true }), none: wordsOf(p('PR: [PR 3](https://x.test/pull/3)\\n## Approve'), { note: true }) }));
""" % (json.dumps(body()), json.dumps(body(verdict="Comment only", comments="### Small\nOne.\n### Small\nTwo."))))
    check("ticket: the words name it", words["words"] == "Ask for changes on PR 214, 3 comments, and note it on SHOP-118" and words["none"] == "Approve PR 3, no comments", words)
    check("ticket: the note for each verdict, following the edits", words["notes"] == ["Review of PR 214: changes asked, 3 comments.", "Review of PR 3: approved.", "Review of PR 214: 2 comments.", "Review of PR 214: changes asked, 1 comment."], words["notes"])
    check("ticket: within 120, the number and the ticket are never cut", words["long"] == "Ask for changes on PR 4071, no comments, and note it on LONGKEY-123456" and len(words["long"]) <= 120, words["long"])

    item("t", body=body()); item("u", body=body(pr=8, ticket=""))
    page = web("/t/t")[2]
    check("ticket: a switch, off the first time, with the words it would post", 'role="switch">' in page and "Also note it on SHOP-118" in page and "Review of PR 214: changes asked, 3 comments." in page and get("t")["yes"] == W3, page[-4000:])
    check("ticket: none without one", 'role="switch"' not in web("/t/u")[2] and web("/t/u/review", {"do": "ticket-on"})[0] == 409 and api("GET", "items/u/review")["ticket"] is None)
    check("ticket: off, the API has no note", api("GET", "items/t/review")["ticket"] == {"key": "SHOP-118", "url": "https://example.atlassian.net/browse/SHOP-118", "note": None})
    check("ticket: another site cannot switch it", web("/t/t/review", {"do": "ticket-on"}, origin="https://elsewhere.example")[0] == 403 and get("t")["yes"] == W3)
    seen = get("t")["version"]
    res = web("/t/t/review", {"do": "ticket-on", "at": 1, "of": 2})
    ON = W3 + ", and note it on SHOP-118"
    check("ticket: on, the words say so", res[:2] == (303, "/t/t?at=1&of=2") and get("t")["yes"] == ON and api("GET", "items/t/review")["ticket"]["note"] == "Review of PR 214: changes asked, 3 comments.", get("t")["yes"])
    res = web("/yes", {"id": "t", "words": W3, "word": "yes", "seen": seen})
    check("ticket: a page from before the switch takes no yes", "changed=1" in res[1] and not get("t").get("typed"), res[:2])
    web("/t/t/review", {"do": "out", "n": 0})
    check("ticket: the note follows the comments, and the switch stays", api("GET", "items/t/review")["ticket"]["note"] == "Review of PR 214: changes asked, 2 comments." and get("t")["yes"] == W2 + ", and note it on SHOP-118")
    item("v", body=body(pr=9, ticket="ABC-1").replace("example.atlassian.net/browse", "linear.app/x/issue"))
    check("ticket: the next review starts as the last choice", " checked>" in web("/t/v")[2] and get("v")["yes"].endswith("and note it on ABC-1"), get("v")["yes"])
    web("/t/v/review", {"do": "ticket-off"})
    item("y2", body=body(pr=10, ticket="T-2").replace("example.atlassian.net", "tracker.example"))
    check("ticket: and as the last choice again", 'role="switch">' in web("/t/y2")[2] and get("y2")["yes"] == "Ask for changes on PR 10, 3 comments")
    check("ticket: a review keeps what it was shown with", get("t")["yes"].endswith("SHOP-118") and " checked>" in web("/t/t")[2])
    mark = lambda i: web("/t/" + i)[2].split('class="from src"')[1].split("</div>")[0].split('<svg class="mk"')[2]
    check("ticket: the mark follows the link's host", len({mark("t"), mark("v"), mark("y2")}) == 3 and "M21.5" in mark("t") and "M3 6h18" in mark("y2"))
    web("/yes", {"id": "t", "words": get("t")["yes"], "word": "yes", "seen": get("t")["version"]})
    frozen = api("GET", "items/t/review")
    api("PUT", "items/t", {"body": "Posted.", "silent": True})
    check("ticket: frozen with the comments", frozen["typed"] > 0 and frozen["ticket"]["note"] == "Review of PR 214: changes asked, 2 comments." and api("GET", "items/t/review") == frozen and web("/t/t/review", {"do": "ticket-off"})[0] == 409, frozen)
    for i in ("t", "u", "v", "y2"):
        api("DELETE", "items/" + i)

    # ---- the screen ----
    LONG = "The id " + "a_very_long_name_without_any_space_" * 4 + "is read from the address."
    item("a", title="Invites from another club", body=body())
    item("b", title="Notes from calls, second look", body=body(pr=209, ticket="", by="Ana", since=1))
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=exe)
        def screen(w=390, h=844, scheme="dark", js=True):
            c = b.new_context(viewport={"width": w, "height": h}, has_touch=w < 700, is_mobile=w < 700, color_scheme=scheme, service_workers="block", java_script_enabled=js)
            c.add_cookies([{"name": "board", "value": COOKIE, "url": BASE}, {"name": "layout", "value": "list", "url": BASE}]); g = c.new_page(); g.errs = []; g.on("pageerror", lambda e: g.errs.append(str(e))); return g
        def go(g, path): g.goto("about:blank"); g.goto(BASE + path); g.wait_for_timeout(300)
        shot = lambda g, n: OUT and g.screenshot(path=f"{OUT}/{n}.png")
        wide = "document.documentElement.scrollWidth - document.documentElement.clientWidth"
        small = "[...document.querySelectorAll('main :is(a, button, summary, input:not([type=hidden]), textarea)')].filter((e) => e.checkVisibility()).map((e) => [e.textContent.trim().slice(0, 20) || e.getAttribute('aria-label') || e.name, Math.round(e.getBoundingClientRect().height), Math.round(e.getBoundingClientRect().width)]).filter(([, h, w]) => h < 36 || w < 36)"
        for w, h in ((320, 568), (390, 844), (1440, 900)):
            for scheme in ("dark", "light"):
                g = screen(w, h, scheme); name = f"{w} {scheme}"
                go(g, "/all"); shot(g, f"{w}-{scheme}-list")
                rows = g.locator(".lane.rev .card").evaluate_all("l => l.map((c) => c.getBoundingClientRect().height)")
                check(f"{name}: rows 60 high, the list not sideways", rows == [60, 60] and g.evaluate(wide) <= 0, (rows, g.evaluate(wide)))
                go(g, "/t/a"); shot(g, f"{w}-{scheme}-page")
                check(f"{name}: nothing goes sideways", g.evaluate(wide) <= 0, g.evaluate(wide))
                card, left, right = (g.locator(s).first.bounding_box() for s in (".cm", ".rbar .go>summary", ".rbar .w>summary"))
                check(f"{name}: the bar is as wide as the column", abs(left["x"] - card["x"]) <= 1 and abs(right["x"] + right["width"] - card["x"] - card["width"]) <= 1 and right["width"] == 52, (card, left, right))
                check(f"{name}: and in view above the tabs", left["y"] + left["height"] <= (h - 52 if w < 700 else h), left)
                g.locator(".cm details summary").click(); check(f"{name}: the open code stays in the column", g.locator(".cm pre").is_visible() and g.evaluate(wide) <= 0); shot(g, f"{w}-{scheme}-open")
                check(f"{name}: everything to tap is at least 36", not g.evaluate(small), g.evaluate(small))
                end = lambda: g.evaluate("scrollTo(0, document.body.scrollHeight), Math.max(...[...document.querySelectorAll('.cm, .cms~.folds')].map((e) => e.getBoundingClientRect().bottom)) - document.querySelector('.rbar').getBoundingClientRect().top")
                check(f"{name}: at the end the bar is over nothing", end() <= .5, end())
                g.locator(".rbar .go>summary").click()
                check(f"{name}: the yes box has the full words and takes the button's place", g.locator(".rbar .words").inner_text() == W3 and not g.locator(".rbar .go>summary").is_visible() and not g.locator(".rbar .w").is_visible() and g.locator(".rbar .word").is_visible())
                check(f"{name}: open, it is as wide as the column and over nothing at the end", abs(g.locator(".rbar .yes").bounding_box()["width"] - card["width"]) <= 1 and end() <= .5 and not g.evaluate(small), (g.locator(".rbar .yes").bounding_box(), card, end(), g.evaluate(small))); shot(g, f"{w}-{scheme}-yes")
                check(f"{name}: no errors", not g.errs, g.errs); g.context.close()

        item("s", body=body(pr=11, verdict="Approve", comments="", ticket="AB-1"))
        for w in (320, 390):
            g = screen(w, 700); go(g, "/t/s"); row = g.locator(".tnote"); box = row.locator("[role=switch]")
            check(f"{w}: the switch row is after the comments, 44 high to tap", row.locator("label").bounding_box()["height"] >= 44 and box.bounding_box()["height"] >= 44 and row.bounding_box()["y"] > g.locator(".cms .gh").bounding_box()["y"] and g.evaluate(wide) <= 0, row.bounding_box())
            if box.is_checked():
                box.tap(); g.wait_for_timeout(500)
            g.evaluate("window.here = 1"); box.tap(); g.wait_for_timeout(600)
            check(f"{w}: a tap switches it on without a new page", box.is_checked() and g.evaluate("window.here") == 1 and g.locator(".rbar .words").text_content() == "Approve PR 11, no comments, and note it on AB-1", g.locator(".rbar .words").text_content())
            high = g.locator(".rbar .go>summary").bounding_box()["height"]
            check(f"{w}: the button takes the ticket only on one line", high <= 53 if g.locator(".rbar .also").is_visible() else True, high)
            check(f"{w}: still everything at least 36, nothing sideways", not g.evaluate(small) and g.evaluate(wide) <= 0, g.evaluate(small)); shot(g, f"{w}-ticket")
            g.route("**/t/s/review", lambda route: route.abort()); box.tap(); g.wait_for_timeout(500)
            check(f"{w}: a switch that could not be saved goes back and says so", box.is_checked() and "Not saved. Try again." in row.inner_text(), row.inner_text())
            check(f"{w}: no errors", not g.errs, g.errs); g.context.close()
        n = screen(js=False); n.goto(BASE + "/t/s"); n.wait_for_timeout(600)
        n.locator(".tnote button").click(); n.wait_for_url("**/t/s?at=*"); check("no scripts: a button switches it", get("s")["yes"] == "Approve PR 11, no comments")
        n.context.close(); api("DELETE", "items/s")

        g = screen(); go(g, "/all"); g.locator(".card[href='/t/a']").tap(); g.wait_for_url("**/t/a")
        check("a tap on a row opens the whole page, no sheet", not g.locator(".peek").count() and g.locator(".rbar").count() == 1)
        g.evaluate("window.here = 1; scrollTo(0, 250)"); g.wait_for_timeout(100); y = g.evaluate("scrollY")
        card = g.locator(".cm[data-n='2']"); card.locator(".pen").tap()
        box = card.locator("textarea"); check("the pen opens a box with the text", box.is_visible() and box.input_value().startswith("If the invite"))
        box.fill("Dropped."); card.locator(".cancel").tap()
        check("Cancel puts the old text back", not box.is_visible() and box.input_value().startswith("If the invite") and card.locator(":scope>p").first.inner_text().startswith("If the invite"))
        card.locator(".pen").tap(); box.fill("Say that it has expired.")
        g.locator(".rbar .go>summary").tap(); g.locator(".rbar .word").fill("yes"); g.locator(".rbar .yes-go").tap(); g.wait_for_timeout(400)
        check("a change still in its box stops the yes", not get("a").get("typed") and "Save or cancel your change first." in g.locator(".rbar").inner_text() and box.input_value() == "Say that it has expired.")
        g.keyboard.press("Escape"); check("Esc puts the yes box away", not g.locator(".rbar .go[open]").count() and g.locator(".rbar .go>summary").is_visible())
        y = g.evaluate("scrollY")
        g.route("**/t/a/review", lambda route: route.abort())
        card.locator(".ed button:not(.cancel)").click(); g.wait_for_timeout(400)
        check("when saving fails it says so and keeps the text", card.locator(".error").inner_text() == "Not saved. Try again." and box.input_value() == "Say that it has expired." and box.is_visible())
        g.unroute("**/t/a/review")
        card.locator(".ed button:not(.cancel)").click(); g.wait_for_timeout(600)
        check("Save shows the new text on the same page", card.locator(":scope>p").first.inner_text() == "Say that it has expired." and not box.is_visible() and g.evaluate("window.here") == 1 and api("GET", "items/a/review")["comments"][1]["text"] == "Say that it has expired.")
        g.evaluate("scrollTo(0, 250)"); g.wait_for_timeout(100); y = g.evaluate("scrollY"); first = g.locator(".cm[data-n='1']")
        first.locator("details summary").click(); y = g.evaluate("scrollY")
        g.locator(".cm[data-n='0'] button[value=out]").click(); g.locator(".cm.out").wait_for()
        heads = lambda: (g.locator(".cms .gh h2 b").inner_text(), g.locator(".rbar .go>summary").inner_text(), g.locator(".rbar .words").text_content())
        check("the cross leaves it out, and the numbers follow", heads() == ("2", "Ask for changes, 2 comments", W2) and "Put back" in g.locator(".cm.out").inner_text() and get("a")["yes"] == W2, heads())
        check("the open code stays open, and the page where it was", first.locator("details").get_attribute("open") is not None and abs(g.evaluate("scrollY") - y) <= 1 and g.evaluate("window.here") == 1, (y, g.evaluate("scrollY")))
        shot(g, "390-dark-left-out")
        g.locator(".cm.out button").click(); g.locator(".cm.out").wait_for(state="detached")
        check("Put back", heads() == ("3", "Ask for changes, 3 comments", W3) and g.locator(".cm[data-n='0'] .pen").is_visible(), heads())
        api("PUT", "items/a", {"body": body(comments="### Must fix\n" + LONG), "silent": True})
        g.locator(".cm[data-n='0'] button[value=out]").click(); g.wait_for_timeout(1200)
        check("a new text from the session loads the whole page", g.evaluate("window.here") is None and g.locator(".cm").count() == 1 and g.evaluate(wide) <= 0, g.locator(".cm").count())
        api("PUT", "items/a", {"body": body(), "silent": True}); go(g, "/t/a")
        g.locator(".rbar .w>summary").tap(); check("the small button opens a box for own words", g.locator(".rbar textarea").is_visible() and g.locator(".rbar .w .send, .rbar .w .mic").count() == 2); shot(g, "390-dark-words")
        check("it takes the bar, as wide as the column", not g.locator(".rbar .go").is_visible() and abs(g.locator(".rbar .own").bounding_box()["width"] - 350) <= 1, g.locator(".rbar .own").bounding_box())
        g.locator(".rbar textarea").fill("Half a thought"); g.locator("h1").tap()
        check("a tap elsewhere puts it away and keeps the words", g.locator(".rbar .go>summary").is_visible() and g.locator(".rbar textarea").input_value() == "Half a thought")
        g.locator(".rbar .go>summary").tap(); g.locator(".rbar .word").fill("yes"); g.locator(".rbar .yes-go").tap(); g.wait_for_url("**/t/b?at=2&of=2&posting=1")
        check("type yes: the next one, 2 of 2, Posting", "Posting" in g.locator(".toast").inner_text() and "Undo" not in g.locator(".toast").inner_text() and "2 of 2" in g.locator("nav .n").inner_text() and get("a")["typed"])
        g.wait_for_timeout(200); g.locator(".rbar .go>summary").tap(); g.locator(".rbar .word").fill("yes"); g.locator(".rbar .yes-go").tap(); g.wait_for_url("**/all?posting=1")
        check("the last one: the list", "Posting" in g.locator(".toast").inner_text() and get("b")["typed"] and not g.locator(".lane.rev").count())
        check("no errors", not g.errs, g.errs); g.context.close()

        item("c", body=body(pr=97))
        n = screen(js=False); n.goto(BASE + "/t/c")
        check("no scripts: no pen", not n.locator(".pen").first.is_visible())
        n.locator(".cm[data-n='0'] button[value=out]").click(); n.wait_for_url("**/t/c?at=1&of=1")
        check("no scripts: the cross still works", n.locator(".cm.out").count() == 1 and get("c")["yes"] == "Ask for changes on PR 97, 2 comments")
        n.wait_for_timeout(600)  # the move from page to page is still running, and takes the tap
        n.locator(".rbar .go>summary").click(); n.locator(".rbar .word").fill("yes"); n.locator(".rbar .yes-go").click(); n.wait_for_url("**/all?posting=1")
        check("no scripts: the button opens the box and yes is taken", bool(get("c")["typed"]))
        b.close()
finally:
    shutil.rmtree(HOME, ignore_errors=True)
    for i in set(made):
        api("DELETE", "items/" + i)
print("FAILED" if fails else "ALL PASS", fails)
raise SystemExit(bool(fails))
