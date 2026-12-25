#!/usr/bin/env python3
"""The always-on assistant behind the board's Chat box. launchd keeps this running.

Polls the board for the person's messages, gives them to one long Claude conversation, posts the reply.
Only the signed-in page can add a message of theirs; the key used here can read them and reply, nothing else.
"""
import json, os, shutil, subprocess, sys, threading, time, urllib.error, urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "bin"))
sys.dont_write_bytecode = True
from board import BASE, BIN, CONF, H, OWNER

HERE = Path(__file__).resolve().parent
STATE = Path(os.environ.get("AGENT_STATE", CONF / "agent.json"))
CLAUDE = os.environ.get("AGENT_CLAUDE", shutil.which("claude") or str(H / ".local/bin/claude"))
EVERY, TURN_LIMIT = float(os.environ.get("AGENT_EVERY", 4)), 30 * 60
KEY = (CONF / "publish.key").read_text().strip()


def call(method, path, data=None, tries=1):
    for n in range(tries):
        try:
            req = urllib.request.Request(BASE + path, method=method, data=None if data is None else json.dumps(data).encode(),
                                         headers={"Authorization": "Bearer " + KEY, "User-Agent": "tasks-agent", "Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=15) as r:
                return json.load(r)
        except (urllib.error.URLError, TimeoutError, ConnectionError, ValueError):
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


def run(text, session):
    """One turn. Returns (reply, session id)."""
    env = {k: os.environ[k] for k in ("HOME", "USER", "LOGNAME", "SHELL", "LANG", "TMPDIR", "PATH") if k in os.environ}
    cmd = [CLAUDE, "-p", "--output-format", "stream-json", "--verbose", "--permission-mode", "auto", "--name", "Tasks chat"]
    (HERE / "CLAUDE.md").write_text(instructions())  # Claude reads it from its folder at every turn
    if session:
        cmd += ["--resume", session]
    p = subprocess.Popen(cmd, cwd=HERE, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    timer = threading.Timer(TURN_LIMIT, p.terminate)
    timer.start()
    err = []
    threading.Thread(target=lambda: err.extend(p.stderr), daemon=True).start()
    reply, told = None, 0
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
            elif e.get("type") == "assistant" and time.time() - told > 4:
                doing = next((c["input"].get("description") for c in e["message"]["content"] if c.get("type") == "tool_use"), None)
                told = time.time()
                try:
                    call("POST", "/api/agent", {"busy": str(doing or "Thinking")[:120]})
                except (urllib.error.URLError, TimeoutError, ConnectionError, ValueError):
                    pass
        p.wait()
    finally:
        timer.cancel()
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
        out.append((f"[About the board item \"{a['title']}\" (id {a['id']}, state {a['state']}, from session \"{a['session']}\")]\n" if a else "") + m["text"])
    return "\n\n".join(out)


def main():
    s = load()
    if s.get("working"):  # stopped halfway: never repeat work on its own
        call("POST", "/api/messages", {"text": "The laptop restarted while I was on your last message. Some of it may be done. Send it again if you still need it.", "upto": s.get("last", 0)}, tries=8)
        s["working"] = False
        save(s)
    log("ready")
    quiet = 0
    while True:
        try:
            new = call("GET", f"/api/messages?after={s.get('last', 0)}")
            quiet = 0
        except (urllib.error.URLError, TimeoutError, ConnectionError, ValueError) as e:
            quiet = min(quiet + 1, 5)
            if quiet == 1:
                log("board unreachable:", e)
            time.sleep(EVERY * 2 ** quiet)
            continue
        if not new:
            time.sleep(EVERY)
            continue
        s.update(last=new[-1]["id"], working=True)
        save(s)
        log("turn", [m["id"] for m in new])
        reply, sid = run(prompt(new), s.get("session"))
        if reply is None:
            reply, sid = run(prompt(new), None)
        s["session"] = sid
        save(s)
        call("POST", "/api/messages", {"text": (reply or "Done.")[:20000], "upto": s["last"]}, tries=10)
        s["working"] = False
        save(s)
        log("replied")


try:
    main()
except KeyboardInterrupt:
    sys.exit(0)
