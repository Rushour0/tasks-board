"""How much is left on each Claude account of this machine, from Claude Code's own /usage command. It asks no model and needs no key.
Percentages and reset times only: never the account's address, or what the usage was for."""
import datetime, re, subprocess, time
from zoneinfo import ZoneInfo

LINE = re.compile(r"^Current (session|week)(?: \((.+?)\))?: (\d+)% used\b.*?\bresets (?:([A-Z][a-z]{2}) (\d+)(?:, (\d{4}))? at )?(\d+)(?::(\d\d))?([ap]m)(?: \(([\w/+-]+)\))?", re.M)
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


def when(now, month, day, year, hour, minute, half, zone):
    """The reset time in milliseconds. A date without a year, or a time without a date, is the next one."""
    try:
        now = datetime.datetime.fromtimestamp(now, ZoneInfo(zone)) if zone else datetime.datetime.fromtimestamp(now).astimezone()
        at = now.replace(hour=int(hour) % 12 + (12 if half == "pm" else 0), minute=int(minute or 0), second=0, microsecond=0)
        if month:
            at = at.replace(year=int(year or now.year), month=MONTHS.index(month) + 1, day=int(day))
            if not year and at < now - datetime.timedelta(days=30):
                at = at.replace(year=at.year + 1)
        elif at < now - datetime.timedelta(minutes=2):
            at += datetime.timedelta(days=1)
        return int(at.timestamp() * 1000)
    except (ValueError, KeyError):
        return 0


def parse(text, now=None):
    now = now or time.time()
    return [{"kind": kind, "of": "" if of in (None, "all models") else of, "left": max(0, 100 - int(used)), "resets": when(now, *rest)} for kind, of, used, *rest in LINE.findall(text)]


class Usage:
    """Asks at most every "every" seconds. A failed look keeps the last reading with its own time, so the page can say how old it is."""
    def __init__(self, claude, homes, env, every, cwd=None):
        self.claude, self.homes, self.env, self.every, self.cwd, self.at, self.known = claude, homes, env, every, cwd, 0, {}

    def look(self):
        if self.every and time.time() - self.at >= self.every:
            self.at = time.time()
            for home, account in self.homes:
                env = {**self.env, **({"CLAUDE_CONFIG_DIR": str(home)} if account not in ("", "personal") else {})}
                try:
                    out = subprocess.run([self.claude, "-p", "--no-session-persistence", "--strict-mcp-config", "--setting-sources", "", "/usage"], cwd=self.cwd, env=env,
                                         stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60).stdout
                except (OSError, subprocess.SubprocessError):
                    continue
                limits = parse(out)
                if limits:
                    self.known[account] = {"account": account, "at": int(time.time() * 1000), "limits": limits}
        return list(self.known.values())
