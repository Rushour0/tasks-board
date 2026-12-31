#!/usr/bin/env python3
"""PreToolUse: a mail draft reads professional and human before the person sees it. Looks at Gmail drafts only; bin/review uses the same
check for a mail put on the board. It never looks at a send: by then the words were said yes to and must go out unchanged. When it cannot
read something, it lets it pass."""
import html, json, re, sys
from pathlib import Path

CONF = Path.home() / ".config/review-board"
CHATTY = r"i'll shout|shout if|a lot cheaper|sorry about that|no worries|hey|yeah|yep|nope|gonna|wanna|gotta|kinda|btw|lmk|fyi|asap|rn|super (?:easy|quick|simple|happy)|heads[- ]up|ping me|cheers|awesome"
ROBOT = (r"i hope this (?:e?mail|message) finds you|i hope you(?:'re| are) (?:doing )?well|please do not hesitate|don't hesitate|as per my|circle back|touch base|"
         r"delve|leverag\w+|robust|seamless(?:ly)?|pivotal|crucial|comprehensive|cutting-edge|game-chang\w+|worth noting|here's the thing|synerg\w+|kindly")
GREETING = re.compile(r"(?:hi|hello|dear|good (?:morning|afternoon|evening))\b[^\n]{0,80}", re.I)
CLOSING = re.compile(r"^\s*(?:(?:best|kind|warm) regards|regards|best|sincerely|thank you|thanks|many thanks)\s*[,.]?\s*$", re.I | re.M)
COMMON = set("the a an to and is are you i of in it for on that be this with have we my your will can please not if me so but our from at or was do as by "
             "hi hello dear could would when done it's i'll thanks regards best".split())


def settings():
    """(the "mail" settings, the person's name, whether the default is on). A switched off default on the Learned page turns it all off."""
    def read(name):
        try:
            return json.loads((CONF / name).read_text())
        except (OSError, ValueError):
            return {}
    cfg = read("config.json")
    mail = cfg.get("mail") or {}
    return mail, cfg.get("owner") or "your name", mail.get("check", True) is not False and "mail" not in read("learned.json").get("off", [])


def plain(text, is_html):
    if is_html:
        text = re.split(r"<blockquote|<div[^>]*gmail_quote", text, maxsplit=1, flags=re.I)[0]
        text = re.sub(r"<(style|script)\b.*?</\1>", " ", text, flags=re.I | re.S)
        text = re.sub(r"\s*\n\s*", " ", text)
        text = html.unescape(re.sub(r"<[^>]+>", "", re.sub(r"<br\s*/?>|</(?:p|div|li|h\d|tr)>", "\n", text, flags=re.I)))
    else:
        text = "\n".join(l for l in re.split(r"(?m)^On .{5,200} wrote:\s*$", text, maxsplit=1)[0].splitlines() if not l.startswith(">"))
    return text.replace("\u2019", "'").replace("\u00a0", " ").strip()


def english(text):
    words = re.findall(r"[^\W\d_]+(?:'[^\W\d_]+)?", text.lower())
    return len(words) < 6 or sum(w in COMMON for w in words) >= len(words) * .12


def faults(text):
    """What to change in one mail, as words for whoever wrote it. Nothing when the check is off."""
    mail, owner, on = settings()
    if not on:
        return []
    found, both = [], english(text)
    if both and not GREETING.match(text): found.append('start with a greeting, such as "Hi Mia,"')
    if both and not CLOSING.search(text): found.append(f'end with "Best regards," on its own line, then {owner}')
    if re.search("[\u2013\u2014]", text): found.append("take out the long dashes")
    for words, why in ((CHATTY, "too chatty for a work mail"), (ROBOT, "sounds machine-written")) if both else ():
        if words == CHATTY and mail.get("tone") == "friendly":
            continue
        hits = sorted({m.group(0).lower() for m in re.finditer(rf"\b(?:{words})\b", text, re.I)})
        if hits: found.append(f"{why}: " + ", ".join(hits))
    n, most = len(text.split()), mail.get("words") or 200
    if n > most: found.append(f"{n} words: bring it to {most} or fewer")
    return found


def main():
    try:
        call = json.load(sys.stdin)
        given = call.get("tool_input") or {}
        body = given.get("htmlBody") or given.get("body")
        found = faults(plain(body, bool(given.get("htmlBody")))) if body and re.search(r"(?i)gmail.*__(?:create|update)_draft$", call.get("tool_name", "")) else []
    except Exception:
        return
    if found:
        why = "mail-style: rewrite this mail, then try again. Professional and human: short full sentences, a concrete ask.\n- " + "\n- ".join(found)
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": why}}))


if __name__ == "__main__":
    main()
