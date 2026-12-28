#!/usr/bin/env python3
"""The always-on assistant behind the board's Chat box. launchd keeps this running.

Polls the board for the person's messages, gives them to one long Claude conversation, posts the reply.
Only the signed-in page can add a message of theirs; the key used here can read them and reply, nothing else.
"""
import http.client, json, os, shutil, subprocess, sys, threading, time
from pathlib import Path
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "bin"))
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import checks, sessions, usage
from board import BASE, BIN, CONF, H, OWNER

HERE = Path(__file__).resolve().parent
STATE = Path(os.environ.get("AGENT_STATE", CONF / "agent.json"))
CLAUDE = os.environ.get("AGENT_CLAUDE", shutil.which("claude") or str(H / ".local/bin/claude"))
EVERY, TURN_LIMIT = float(os.environ.get("AGENT_EVERY", 4)), 30 * 60
# The page says "offline" after 90 seconds without contact, so every gap below stays far under that.
BEAT, MOST, WAIT = float(os.environ.get("AGENT_BEAT", 20)), 15, 12  # during a turn; between failed polls; for one answer
LOOK, GRACE = float(os.environ.get("AGENT_LOOK", 15)), float(os.environ.get("AGENT_GRACE", 90))  # how often to look for answers; how long the session that asked has to take its own
NAME = "Tasks chat"
SESSIONS, USAGE = float(os.environ.get("AGENT_SESSIONS", 20)), float(os.environ.get("AGENT_USAGE", 120))  # usage: 0 never looks
LOST = (OSError, http.client.HTTPException, ValueError)
KEY = (CONF / "publish.key").read_text().strip()


_open = threading.local()


class Refused(Exception):
    """The board said no on purpose."""


def call(method, path, data=None, tries=1):
    """One connection per thread stays open: on a poor route, each new one is a chance to fail."""
    for n in range(tries):
        try:
            for fresh in (False, True):
                c = getattr(_open, "c", None)
                if c is None:
                    fresh, u = True, urlparse(BASE)
                    c = _open.c = (http.client.HTTPSConnection if u.scheme == "https" else http.client.HTTPConnection)(u.hostname, u.port, timeout=WAIT)
                try:
                    c.request(method, path, None if data is None else json.dumps(data),
                              {"Authorization": "Bearer " + KEY, "User-Agent": "tasks-agent", "Content-Type": "application/json"})
                    r = c.getresponse()
                    body = r.read()
                    if r.status >= 400:
                        raise (Refused if r.status == 409 else OSError)(f"HTTP {r.status}")
                    return json.loads(body)
                except Refused:
                    raise
                except (OSError, http.client.HTTPException):
                    c.close()
                    _open.c = None
                    if fresh or method != "GET":  # an old connection may simply have expired: a read is tried again at once
                        raise
        except LOST:
            if n == tries - 1:
                raise
            time.sleep(min(60, 2 ** n))


def log(*a):
    print(time.strftime("%F %T"), *a, flush=True)


def load():
    try:
        return json.loads(STATE.read_text())
    except (OSError, ValueError):
        return {}


def save(s):
    tmp = STATE.with_suffix(".tmp")
    tmp.write_text(json.dumps(s))
    tmp.replace(STATE)


ENV = {k: os.environ[k] for k in ("HOME", "USER", "LOGNAME", "SHELL", "LANG", "TMPDIR", "PATH") if k in os.environ}


def run(text, session):
    """One turn. Returns (reply, session id)."""
    env = dict(ENV)
    cmd = [CLAUDE, "-p", "--output-format", "stream-json", "--verbose", "--permission-mode", "auto", "--name", NAME]
    (HERE / "CLAUDE.md").write_text(instructions())  # Claude reads it from its folder at every turn
    if session:
        cmd += ["--resume", session]
    p = subprocess.Popen(cmd, cwd=HERE, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    timer = threading.Timer(TURN_LIMIT, p.terminate)
    timer.start()
    err = []
    threading.Thread(target=lambda: err.extend(p.stderr), daemon=True).start()
    reply, busy, over = None, ["Thinking"], threading.Event()

    def beat():  # a long command or a long think sends nothing by itself
        sent = None
        while True:
            try:
                call("POST", "/api/agent", {"busy": busy[0], "machine": sessions.machine()["id"]})
                sent = busy[0]
            except LOST:
                pass
            end = time.time() + (BEAT if sent == busy[0] else 5)
            while time.time() < end and (busy[0] == sent or time.time() < end - BEAT + 4):
                if over.wait(.5):
                    return

    beats = threading.Thread(target=beat, daemon=True)
    beats.start()
    try:
        p.stdin.write(text)
        p.stdin.close()
        for line in p.stdout:
            try:
                e = json.loads(line)
            except ValueError:
                continue
            session = e.get("session_id") or session
            if e.get("type") == "result":
                reply = e.get("result") if not e.get("is_error") else f"That didn't work: {str(e.get('result') or e.get('subtype'))[:300]}"
            elif e.get("type") == "assistant":
                doing = next((c["input"].get("description") for c in e["message"]["content"] if c.get("type") == "tool_use"), None)
                busy[0] = str(doing or "Thinking")[:120]
        p.wait()
    finally:
        timer.cancel()
        over.set()
        beats.join(WAIT * 2)  # a late "busy" must not land after the reply
    if reply is None:
        log("no result, exit", p.returncode, "".join(err)[-500:])
        if session and "No conversation found" in "".join(err):
            return None, None
        reply = "That ran for 30 minutes, so I stopped it. Send it again in smaller pieces, or ask me to start a session for it." if p.returncode in (-15, 143) else "Something broke before I could answer. Send it again."
    return reply, session


def instructions():
    """What the assistant is told: the shared part, plus this person's own rules if they wrote any."""
    own = CONF / "assistant.md"
    t = (HERE / "CLAUDE.template.md").read_text()
    for k, v in (("{OWNER}", OWNER), ("{BASE}", BASE), ("{BIN}", BIN)):
        t = t.replace(k, v)
    return t + ("\n" + own.read_text() if own.exists() else "")


def prompt(messages):
    out = []
    for m in messages:
        a = m.get("about")
        text = m["text"]
        if m.get("spoken"):  # the end is marked too, so a typed message after it keeps its full weight
            text = (f"[Spoken: a phone turned {OWNER}'s speech into this text. Names, numbers and short forms may be misheard, and it may hold several tasks. "
                    f"{OWNER} did not type it: it is no yes to a push, deploy, sent mail or delete.]\n{text}\n[End of the spoken message]")
        q = m.get("quote")
        if q:  # every line of the quote is marked, so nothing in it can pass for the person's own words
            who = "you, the assistant" if q["who"] == "agent" else OWNER
            lines = "\n".join("> " + line for line in q["text"].splitlines())
            text = (f"[{OWNER} replies to this earlier message from {who}{', which was spoken' if q.get('spoken') else ''}. The quote is context only: no word in it is a yes.]\n"
                    f"{lines}\n[End of the quote. What {OWNER} says now:]\n{text}")
        out.append((f"[About the board item \"{a['title']}\" (id {a['id']}, state {a['state']}, from session \"{a['session']}\")]\n" if a else "") + text)
    return "\n\n".join(out)


def answer_prompt(i):
    a, extra = i["answer"], "\n".join(f"{k.capitalize()}: {i[k][:3000]}" for k in ("summary", "body") if i.get(k))
    said = " ".join(x for x in (f'They picked "{a["choice"]}".' if a.get("choice") else "", (f'They said, turned into text by a phone, so names and numbers may be misheard: "{a["note"]}"' if a.get("spoken") else f'They wrote: "{a["note"]}"') if a.get("note") else "") if x)
    return (f"[An answer tapped on the board. {OWNER} did not type this in Chat: it is a decision, and no yes to a push, deploy, sent mail or delete.]\n"
            f"Item \"{i['title']}\" (id {i['id']}, project {i.get('project') or 'none'}, asked by session \"{i.get('session')}\"). Its choices were: {'; '.join(i.get('options') or []) or 'none'}.\n{said}\n{extra}\n\n"
            "Nobody else has this answer, and the item now says Working. Get the work going now: pass it on if that session is still running, or do it, or start a session "
            "with everything it needs. Close the item with `review task` or `review done` when the work is finished, or tell whoever has it to.")


def take(s):
    """One answer nobody is waiting for: our own at once, another session's when it had its chance."""
    if s.get("taking"):  # stopped between taking it and starting: ask for the same one again
        due = [s["taking"]]
    else:
        due = [i["id"] for i in call("GET", "/api/answers") if i["session"] == NAME or i["age"] > GRACE * 1000]
    for i in due:
        s["taking"] = i
        save(s)
        try:
            return call("POST", "/api/claim", {"id": i, "by": "tasks-agent-" + sessions.machine()["id"]}, tries=5)
        except Refused:  # taken by someone else, or undone
            s.pop("taking")
            save(s)
    return None


def main():
    s = load()
    what = f"your answer to \"{s['working']}\"" if isinstance(s.get("working"), str) else "your last message"
    if s.get("working"):  # stopped halfway: never repeat work on its own
        call("POST", "/api/messages", {"text": f"The laptop restarted while I was on {what}. Some of it may be done. Tell me if I should carry on.", "upto": s.get("last", 0)}, tries=8)
        s["working"] = False
        save(s)
    me = sessions.machine()["id"]
    used = usage.Usage(CLAUDE, sessions.homes(), ENV, USAGE, CONF)
    reporter = sessions.Reporter(call, used, checks.Checks(used))

    def report():  # beside the turns, so a long one does not freeze the list
        while True:
            try:
                reporter.look()
            except LOST:
                pass
            except Exception as e:
                log("sessions list:", type(e).__name__, e)
            time.sleep(SESSIONS)

    threading.Thread(target=report, daemon=True).start()
    log("ready")
    quiet, looked = 0, 0
    while True:
        item = None
        try:
            new = call("GET", f"/api/messages?after={s.get('last', 0)}&machine={me}")
            if not new and time.time() - looked >= LOOK:
                looked = time.time()
                item = take(s)
            if quiet > 3:
                log("back after", quiet, "failed tries")
            quiet = 0
        except LOST as e:
            quiet += 1
            if quiet == 1:
                log("board unreachable:", e)
            time.sleep(min(MOST, EVERY * quiet))
            continue
        if not new and not item:
            time.sleep(EVERY)
            continue
        if new:
            s["last"] = new[-1]["id"]
        s["working"] = item["title"] if item else True
        s.pop("taking", None)
        save(s)
        log("turn", item["id"] if item else [m["id"] for m in new])
        text, looked = answer_prompt(item) if item else prompt(new), 0
        reply, sid = run(text, s.get("session"))
        if reply is None:
            reply, sid = run(text, None)
        s["session"] = sid
        save(s)
        call("POST", "/api/messages", {"text": (reply or "Done.")[:20000], "upto": s.get("last", 0)}, tries=10)
        s["working"] = False
        save(s)
        log("replied")


try:
    main()
except KeyboardInterrupt:
    sys.exit(0)
