#!/usr/bin/env python3
"""Stop hook, every session: a message that asks the person for something must carry a link to their task board.

Scripted `claude -p` runs are left alone, except in the folders listed under "always" in the settings. Blocks once per stop (stop_hook_active), and lets the message through on any internal error.
"""
import json, os, re, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "bin"))
sys.dont_write_bytecode = True
from board import BASE, BIN, OWNER, SET

NAME = re.escape(OWNER.split()[0][:4]) if OWNER != "the user" else "you"

ASKS = re.compile((
    r"(waiting (?:on|for) (?:you|your|NAME_\w*)\b|waits on (?:you|your|NAME_\w*)\b|needs? (?:you\b|your (?:yes|ok|call|decision|review|answer|input|go))"
    r"|\bdecisions? (?:for you|only you)|\byour (?:decisions?|call)\b|\bfor you to (?:review|decide|approve|check)"
    r"|\b(?:should|shall|may|can) i\b[^.\n]*\?|\b(?:do you want|want me to|would you like)\b[^.\n]*\?|\bwhich (?:one )?(?:should|do you)\b[^.\n]*\?)").replace("NAME_", NAME), re.I)
ENDS_ASKING = re.compile(r"\?[\s*_`)\"']*\Z")
LINK = re.compile(re.escape(BASE) + r"/t/[a-z0-9-]+")
REASON = f"""{OWNER} reviews on their phone through {BASE}, and this message asks them for something without a link.
0. First, can you settle it yourself? If an earlier answer covers it, or it is easy to undo and has one sensible answer, do that and say so. Money, sent messages, deletes, pushes and deploys always need asking.
1. For each ask that is left, run `{BIN}/review ask` (see `review --help`). It needs a short question, 2 to 4 answers, your suggested answer with its reason, and a research file showing what you checked. It must be answerable in ten seconds from a phone. Judge product choices by one rule: the person thinks less and presses less.
   Reuse the same id if the ask is already on the board and nothing changed: then just send its link. `review list` shows what is there.
   No local file paths, artifact links, secrets or customer personal data.
2. Run `{BIN}/review wait <id> ...` in the background. The answer wakes you.
3. Send the message again, short, with the printed link beside each ask.
Answers from the board are {OWNER}'s decisions. Pushes, deploys, sent mail and deletes still need their yes in this chat.
If you are not asking for anything, repeat your message without the wording that sounds like an ask."""

try:
    d = json.load(sys.stdin)
    cwd = Path(d.get("cwd") or "/")
    always = any(cwd == r or r in cwd.parents for r in (Path(x).expanduser() for x in SET.get("always", [])))
    msg = d.get("last_assistant_message") or ""
    scripted = os.environ.get("CLAUDE_CODE_ENTRYPOINT", "").startswith("sdk")
    if (always or not scripted) and not d.get("stop_hook_active") and (ASKS.search(msg) or ENDS_ASKING.search(msg)) and not LINK.search(msg):
        print(json.dumps({"decision": "block", "reason": REASON}))
except Exception as e:
    print(f"review-link hook: {e}", file=sys.stderr)
