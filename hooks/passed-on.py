#!/usr/bin/env python3
"""Stop hook, only for the assistant behind the Chat box (agent.py turns it on for its own turns). Work that was handed to a session, or for
which a session was started, needs its task on the board: otherwise the person sees nothing of it, and nobody asks for news later.
Sends the turn back once. Any error lets the reply through."""
import json, re, sys

HANDED = re.compile(r"\bnew-session\b(?!.*--help)")
# Asking for news, telling picked sessions and passing on a yes start nothing new. An answer tapped on the board has its task already.
NO_WORK = ("[Asking for updates.", "[Start job", "Yes: ", "[An answer tapped on the board.")
ROW = re.compile(r"\breview\W+(?:task|ask|done|waiting|replied)\b")


def turn(path):
    """(work was handed on, a task was written or none is needed) since the last message that came in."""
    handed = row = False
    for line in open(path, errors="ignore"):
        try:
            e = json.loads(line)
        except ValueError:
            continue
        content = (e.get("message") or {}).get("content")
        blocks = [b for b in content if isinstance(b, dict)] if isinstance(content, list) else []
        if e.get("type") == "user" and not e.get("isMeta") and not any(b.get("type") == "tool_result" for b in blocks):
            text = content if isinstance(content, str) else " ".join(str(b.get("text", "")) for b in blocks)
            handed = False
            row = any(line.startswith(NO_WORK) for line in text.splitlines())
        for b in blocks:
            if e.get("type") == "assistant" and b.get("type") == "tool_use":
                command = str((b.get("input") or {}).get("command", ""))
                handed |= b.get("name") == "SendMessage" or bool(HANDED.search(command))
                row |= bool(ROW.search(command))
    return handed, row


def judge(d):
    if d.get("stop_hook_active"):
        return None
    handed, row = turn(d["transcript_path"])
    if handed and not row:
        return ("You handed work to a session, and no task on the board says so. If this was new work or changed what is happening, write it "
                "down with `review task ID --title ... --state building --summary \"<who has it and what comes next>\"`, one task for each "
                "piece of work. If it was only a question for news or a yes you passed on, change nothing. Then give your reply again.")


if __name__ == "__main__":
    try:
        reason = judge(json.load(sys.stdin))
        if reason:
            print(json.dumps({"decision": "block", "reason": reason}))
    except Exception as e:
        print(f"passed-on hook: {e}", file=sys.stderr)
