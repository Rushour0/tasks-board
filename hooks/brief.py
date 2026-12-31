#!/usr/bin/env python3
"""UserPromptSubmit hook. Claude reads CLAUDE.md only when a session starts, so a session that was already open when the board was
installed, or when its rules changed, knows nothing of it. This gives it the board's rules once, with the next message.

setup.py writes rules.json: the rules and since when they are the ones in CLAUDE.md. Scripted `claude -p` runs are left alone.
Any error lets the message through as it is.
"""
import datetime, hashlib, json, os, sys, time
from pathlib import Path

CONF = Path(os.environ.get("TASKS_BOARD_CONF") or Path.home() / ".config/review-board")
KEEP = 300  # sessions remembered


def began(path):
    """When this session started, in seconds: the first line of its record that has a time. None when that is not known."""
    with open(path, errors="ignore") as f:
        for _, line in zip(range(50), f):
            try:
                return datetime.datetime.fromisoformat(json.loads(line)["timestamp"].replace("Z", "+00:00")).timestamp()
            except (ValueError, KeyError, TypeError, AttributeError):
                continue


def brief(d):
    rules = json.loads((CONF / "rules.json").read_text())
    if os.environ.get("CLAUDE_CODE_ENTRYPOINT", "").startswith("sdk"):
        return None
    sid, mark = str(d.get("session_id") or ""), hashlib.sha256(rules["text"].encode()).hexdigest()[:12]
    try:
        at = began(d["transcript_path"])
    except (OSError, KeyError, TypeError):
        at = None  # no record yet: a session at its first message, so it has just read CLAUDE.md
    if not sid or at is None or at >= rules["at"]:
        return None
    f = CONF / "briefed.json"
    try:
        seen = json.loads(f.read_text())
    except (OSError, ValueError):
        seen = {}
    if seen.get(sid, {}).get("rules") == mark:
        return None
    seen[sid] = {"rules": mark, "at": int(time.time())}
    tmp = f.with_name(f"{f.name}.{os.getpid()}")
    tmp.write_text(json.dumps(dict(sorted(seen.items(), key=lambda x: -x[1]["at"])[:KEEP])))
    tmp.replace(f)
    return ("These rules were added to this person's CLAUDE.md after this session started, so you have not read them yet. They come from the "
            "task board they installed. They replace any older rules about the task board.\n\n" + rules["text"])


if __name__ == "__main__":
    try:
        text = brief(json.load(sys.stdin))
        if text:
            print(text)
    except Exception as e:
        print(f"brief hook: {e}", file=sys.stderr)
