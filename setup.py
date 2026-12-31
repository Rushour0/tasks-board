#!/usr/bin/env python3
"""Set up your own task board. Run: python3 setup.py      Undo the laptop part: python3 setup.py --uninstall

Safe to run again: it keeps your keys and your tasks, and updates the rest.
"""
import argparse, json, os, plistlib, re, secrets, shlex, shutil, subprocess, sys, time, urllib.error, urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
H = Path.home()
CONF = H / ".config/review-board"
CLAUDE = Path(os.environ.get("CLAUDE_CONFIG_DIR") or H / ".claude")
PLIST = H / "Library/LaunchAgents/com.tasks-board.agent.plist"
UNIT = H / ".config/systemd/user/tasks-board-agent.service"
SKILLS = HERE / "skills"
START, END = "<!-- tasks-board:start -->", "<!-- tasks-board:end -->"
LOOK = {"cloudflare": 15, "server": 4}  # seconds between looks for news: a server of your own has no daily limit
BOARD = "sudo python3 -B /opt/tasks-board/current/server/board.py"
NO_SERVER = 'This setup does not create a server. Get a small Linux server you can reach with ssh and read "Your own server" in docs/guide.md.'
HOOK, BRIEF, MAIL = (f'python3 "{HERE}/hooks/{n}.py"' for n in ("review-link", "brief", "mail-style"))
DRAFTS = "mcp__.*[Gg]mail.*__(create|update)_draft"  # a send is never looked at
sys.path.insert(0, str(HERE / "agent")); sys.dont_write_bytecode = True
from learn import with_defaults
SIGN_IN = "Chat lets your phone start work on this laptop. Whoever has your sign-in link can do that too. Turn it off with: python3 setup.py --chat no"
RULES = """{start}
## Task board (every session)

- Anything {owner} needs to review, decide or answer goes on {url}. Send the item's link, never a local file path.
  Run `{bin}/review --help` for the commands.
- Make each ask answerable in ten seconds: short question, 2 to 4 answers, always a suggested answer with its reason,
  and a research file with what you checked. Settle it yourself if an earlier answer covers it or it is easy to undo.
- Asking about a change to code or a live page? Add the four facts: `--tests`, `--size`, `--risk`, `--undo`. Take them from the
  real run and the real diff. Leave out what you did not check. A plain question needs none of them.
- A question with two or more ways needs a plan (`--plan-file`): the problem first with one real example, then exactly what
  gets built. Give each way its gain, its cost and when to pick it, and say why there are two.
  Write for a stranger: no work log, say what each name is the first time, and never lean on an earlier answer.
  A small look takes `--small` instead.
  A question back means the text failed: write it better and ask again on the same id.
- Judge product choices by one rule: the person thinks less and presses less. Keep confirmation for money, sends and deletes.
- Keep the board current: `review ask` for what needs them, `review task` for what is building or up next,
  `review done` when finished. A task they put off is `--state queued --hold`, one that waits for a person `--state queued --for NAME`. When you or they wait for a person's reply, mark it (`review waiting ID
  --waiting NAME`, or `--owes NAME` when that person waits for them; `review replied ID` ends it). Run `review wait <id>` in the background so the answer wakes you.
- Every mail, Slack message, GitHub or Jira comment that waits for a yes goes up with `review ask ID --yes "..." --send-file F.json`,
  so {owner} sees it as it will look. After the yes send only what `review sent-copy ID` gives, never your own copy.
- An answer on the board is {owner}'s decision, but a tap is no yes for a push, deploy, sent mail or delete. For those ask with
  `--yes "the exact words"` (`review ask push-1 --title "Put it on GitHub?" --yes "Put it on GitHub" --option "Not now" ...`),
  then `review wait push-1` in the background. Go on only when it prints `"yes": true` with those words, or {owner} typed them
  in this session. The yes counts once and only for that.
- Skills from the board: `ask-on-the-board` before asking them, `small-steps` for a big or vague job, `find-the-cause` when something breaks,
  `check-before-done` before saying done, `look-again` before a commit or release, `plain-words` for whatever they will read.
{usage}{end}
"""
USAGE = """
### Save usage

- At most 3 subagents running at once per session, counting ones they start. Go over 3 only when {owner} says so in that session.
- Subagents that write code run on Sonnet. Keep the bigger model for planning, coordinating and review. If Sonnet fails the same piece
  twice, work out the cause and hand it a clearer task.
- Timers: one per job, hourly unless {owner} asks for less. Look at the timer list before adding one and after a restart, and
  delete doubles. Delete a timer when its job is over. When nothing is new, end the turn in one line.
- Every message to another session wakes it with its whole conversation. Put what it must act on in one message. Send no thanks or
  heads-ups.
"""


def say(*a): print(*a, flush=True)


def run(*cmd, **kw): return subprocess.run(cmd, cwd=HERE, text=True, **kw)


def ask(question, default):
    return input(f"{question} [{default}]: " if default else f"{question}: ").strip() or default if sys.stdin.isatty() else default


def write(path, text, private=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".new")
    tmp.touch(mode=0o600 if private else 0o644)
    tmp.write_text(text)
    if path.exists() and not private:
        shutil.copymode(path, tmp)
    os.replace(tmp, path.resolve())  # resolve: a settings file can be a link into a dotfiles folder


def backup(path):
    copy = CONF / f"{path.parent.name.lstrip('.')}-{path.name}.before-tasks-board"
    if path.exists() and not copy.exists():
        shutil.copy2(path, copy)


def hook(on, brief=False):
    """Our own entries only: every other one stays as it is."""
    path = CLAUDE / "settings.json"
    s = json.loads(path.read_text()) if path.exists() else {}  # broken JSON stops the setup here, with nothing changed
    for event, command, want, matcher in (("Stop", HOOK, on, ""), ("UserPromptSubmit", BRIEF, brief, ""), ("PreToolUse", MAIL, on, DRAFTS)):
        name = command.rsplit("/", 1)[1][:-1]  # a hook of the same name from another place is the person's own
        groups = s.get("hooks", {}).get(event, [])
        if want and command != BRIEF and any(name in h.get("command", "") and h["command"] != command for g in groups for h in g.get("hooks", [])):
            say(f"Your Claude settings already run a {name[:-3]} hook. Left as it is.")
            continue
        for g in groups:
            g["hooks"] = [h for h in g.get("hooks", []) if h.get("command") != command]
        groups = [g for g in groups if g["hooks"]]
        if want: groups.append({**({"matcher": matcher} if matcher else {}), "hooks": [{"type": "command", "command": command, "timeout": 10}]})
        if groups: s.setdefault("hooks", {})[event] = groups
        elif event in s.get("hooks", {}): del s["hooks"][event]
    if on or path.exists():
        write(path, json.dumps(s, indent=2, ensure_ascii=False) + "\n")


def parts():
    """CLAUDE.md without our block, and whether the person explains the board there themselves. A block of ours keeps getting the new words."""
    path = CLAUDE / "CLAUDE.md"
    old = path.read_text() if path.exists() else ""
    rest = re.sub(re.escape(START) + r".*?" + re.escape(END) + r"\n?", "", old, flags=re.S).rstrip()
    return path, rest, "bin/review" in rest and START not in old


def rules(text):
    path, rest, theirs = parts()
    if text and theirs:
        return say(f"Your {path.name} already explains the board. Left as it is.")
    if text or path.exists():
        write(path, (rest + "\n\n" + text if rest and text else text or rest + "\n"))


def briefing(text):
    """The block's words, for sessions that were open before them (hooks/brief.py), and since when they are these."""
    f = CONF / "rules.json"
    if not text:
        return f.unlink(missing_ok=True)
    try:
        same = json.loads(f.read_text())["text"] == text
    except (OSError, ValueError, KeyError):
        same = False
    if not same:
        write(f, json.dumps({"text": text, "at": time.time(), "file": str(CLAUDE / "CLAUDE.md")}) + "\n", private=True)


def skills(on):
    """A link for each of our skills. A name that is taken stays the person's; only links of ours are ever removed."""
    to = CLAUDE / "skills"
    for link in to.iterdir() if to.is_dir() else []:
        if link.is_symlink() and os.readlink(link).startswith(str(SKILLS) + os.sep) and (not link.exists() or not on and os.readlink(link) == str(SKILLS / link.name)):
            link.unlink()
    taken = []
    for skill in sorted(SKILLS.glob("*/SKILL.md")) if on else []:
        link = to / skill.parent.name
        if not os.path.lexists(link):
            to.mkdir(parents=True, exist_ok=True)
            link.symlink_to(skill.parent)
        elif not (link.is_symlink() and os.readlink(link) == str(skill.parent)):
            taken.append(link.name)
    if taken:
        say("You have skills of your own with these names, so ours were not added: " + ", ".join(taken))


def path_for_agent():
    dirs = [str(Path(p).parent) for p in (shutil.which("claude"), shutil.which("node")) if p]
    return ":".join(dict.fromkeys([*dirs, "/opt/homebrew/bin", "/usr/local/bin", "/usr/bin", "/bin", "/usr/sbin", "/sbin"]))


def service(on):
    """Linux: a systemd service of the person's own, where there is systemd."""
    by_hand = "The Chat assistant starts itself only on a Mac. Elsewhere, keep this running: python3 agent/agent.py"
    ctl = lambda *a: run("systemctl", "--user", *a, capture_output=True)
    works = bool(shutil.which("systemctl")) and not ctl("show-environment").returncode
    if on and not works:
        return say(by_hand)
    if on and any(p != UNIT and p.is_file() and "agent/agent.py" in p.read_text(errors="ignore") for p in UNIT.parent.glob("*.service")):
        return say("A Chat assistant is already installed on this laptop. Left as it is.")
    if not on:
        if UNIT.exists():
            if works: ctl("disable", "--now", UNIT.name)
            UNIT.unlink()
            if works: ctl("daemon-reload")
        return
    quoted = lambda text: '"' + str(text).replace("\\", "\\\\").replace('"', '\\"').replace("%", "%%").replace("$", "$$") + '"'
    log = str(CONF / "agent.log").replace("%", "%%")
    write(UNIT, f"""[Unit]
Description=Chat assistant of your task board

[Service]
ExecStart={quoted(sys.executable)} {quoted(HERE / "agent/agent.py")}
Environment={quoted("PATH=" + path_for_agent()).replace("$$", "$")} LANG=en_US.UTF-8
Restart=always
RestartSec=15
StandardOutput=append:{log}
StandardError=append:{log}

[Install]
WantedBy=default.target
""")
    for step in (("daemon-reload",), ("enable", UNIT.name), ("restart", UNIT.name)):
        r = ctl(*step)
        if r.returncode:
            return say("The Chat assistant did not start:", r.stderr.strip())


def agent(on, battery=False):
    if sys.platform != "darwin":
        return service(on)
    who = f"gui/{os.getuid()}"
    if on and any(p != PLIST and b"agent/agent.py" in p.read_bytes() for p in PLIST.parent.glob("*.plist")):
        return say("A Chat assistant is already installed on this laptop. Left as it is.")
    if PLIST.exists():
        run("launchctl", "bootout", who, str(PLIST), capture_output=True)
        time.sleep(1)
        PLIST.unlink()
    if not on:
        return
    log = str(CONF / "agent.log")
    PLIST.parent.mkdir(parents=True, exist_ok=True)
    PLIST.write_bytes(plistlib.dumps({
        "Label": "com.tasks-board.agent", "RunAtLoad": True, "KeepAlive": True, "ThrottleInterval": 15,
        "ProgramArguments": ["/usr/bin/caffeinate", "-si" if battery else "-s", sys.executable, str(HERE / "agent/agent.py")],
        "EnvironmentVariables": {"PATH": path_for_agent(), "LANG": "en_US.UTF-8"},
        "StandardOutPath": log, "StandardErrorPath": log}))
    r = run("launchctl", "bootstrap", who, str(PLIST), capture_output=True)
    if r.returncode:
        say("The Chat assistant did not start:", r.stderr.strip())


def keys(dev=True):
    for name in ("view.key", "publish.key"):
        if not (CONF / name).exists():
            write(CONF / name, secrets.token_urlsafe(32) + "\n", private=True)
    if not (CONF / "vapid.json").exists():
        js = "crypto.subtle.generateKey({name:'ECDSA',namedCurve:'P-256'},true,['sign']).then(k=>crypto.subtle.exportKey('jwk',k.privateKey)).then(({kty,crv,x,y,d})=>console.log(JSON.stringify({kty,crv,x,y,d})))"
        write(CONF / "vapid.json", run("node", "-e", js, capture_output=True, check=True).stdout, private=True)
    read = lambda n: (CONF / n).read_text().strip()
    out = {"VIEW_KEY": read("view.key"), "PUBLISH_KEY": read("publish.key"), "VAPID_KEY": read("vapid.json")}
    if dev:
        write(HERE / ".dev.vars", f"VIEW_KEY={out['VIEW_KEY']}\nPUBLISH_KEY={out['PUBLISH_KEY']}\nVAPID_KEY='{out['VAPID_KEY']}'\n", private=True)
    return out


def deploy(name, domain, timezone, look=15, moved_to="", stats=True):
    base = json.loads(re.sub(r"^\s*//.*$", "", (HERE / "wrangler.jsonc").read_text(), flags=re.M))
    base.update(name=name, workers_dev=not domain, vars={"TIMEZONE": timezone, "LOOK": look, "MOVED_TO": moved_to, **({} if stats else {"STATS": "off"})})
    if domain:
        base["routes"] = [{"pattern": domain, "custom_domain": True}]
    write(HERE / "wrangler.local.jsonc", json.dumps(base, indent=2) + "\n")
    if "not authenticated" in run("npx", "wrangler", "whoami", capture_output=True).stdout.lower():
        say("Cloudflare sign-in opens in your browser. A free account is enough.")
        run("npx", "wrangler", "login", check=True)
    out = ""
    p = subprocess.Popen(["npx", "wrangler", "deploy", "-c", "wrangler.local.jsonc", "--secrets-file", ".dev.vars"], cwd=HERE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    for line in p.stdout:
        out += line
        say("  " + line.rstrip())
    if p.wait():
        sys.exit("Cloudflare refused the upload; the reason is above. Nothing on this laptop's Claude settings was changed. Fix it, then run this again.")
    found = re.search(r"https://[\w.-]+\.workers\.dev", out)
    if not domain and not found:
        sys.exit("Uploaded, but no address was printed. Turn on a workers.dev address in the Cloudflare dashboard, then run this again.")
    return f"https://{domain}" if domain else found.group()


def link(url):
    """The sign-in link as text and as a code to scan. Only for a person's own terminal, never for a log or a chat."""
    if not sys.stdout.isatty():
        return say(f"Your sign-in link is private, so it is not shown here. In your own terminal, run:\n\n  python3 {HERE}/setup.py --link")
    secret = f"{url}/login/{(CONF / 'view.key').read_text().strip()}"
    if (HERE / "node_modules/qrcode-terminal").exists():
        js = "let s='';process.stdin.on('data',d=>s+=d).on('end',()=>require('qrcode-terminal').generate(s,{small:true}))"
        run("node", "-e", js, input=secret)
    say(f"Scan it with your phone's camera, or open this there. Anyone who has it can sign in as you:\n\n  {secret}\n")


def totals(url, on, settings):
    """What the board will send its developer, said before it ever does. Nothing to say while src/stats.json names no receiver."""
    if not json.loads((HERE / "src/stats.json").read_text())["receiver"]:
        return
    if not on:
        return say("Totals for the developer are off.\n")
    say("Totals for the developer: once a day your board sends totals about your answers and finished tasks, and once a week\n"
        "which kinds of rules it learned. Never names, your words or projects. The first time is at least a day after the notice\n"
        f"was on your board's Home page. See exactly what is sent: {url}/numbers\n"
        f'Turn it off there, or add "stats": false to {settings} and run the setup again.\n')


def versions(url, chat, how, settings):
    """What happens with a new version, for a new install and an old one."""
    if how is False:
        return say("New versions are not looked for.\n")
    if not chat:
        return say("With Chat off, nothing goes in by itself.\n")
    if how is not True:
        return say(f"New versions go in by themselves: off in {settings}. Your board shows an Update button.\n")
    say("New versions go in by themselves, at a quiet moment, a day after they come out. If one does not start, the old one comes\n"
        "back. Nothing goes in before a day after the notice was on your board's Home page.\n"
        f'Turn it off on the Version page ({url}/version), or add "updates": "ask" to {settings} and run the setup again.\n')


def first_look(url):
    """With Chat off nothing runs here to say what is being worked on, so it is said once, for the board's first page."""
    try:
        sys.path.insert(0, str(HERE / "agent"))
        import found
        key = (CONF / "publish.key").read_text().strip()
        urllib.request.urlopen(urllib.request.Request(url + "/api/found", json.dumps({"chat": False, "list": found.look()}).encode(),
                                                      {"Authorization": "Bearer " + key, "Content-Type": "application/json", "User-Agent": "tasks-board-setup"}), timeout=10)
    except Exception:  # the page then shows only its box
        pass


def reachable(url):
    url = os.environ.get("TASKS_BOARD_TEST_REACH") or url  # test/server.py has no real web address to try
    for _ in range(20):  # a new address takes a moment
        try:
            urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "tasks-board-setup"}), timeout=10)
        except urllib.error.HTTPError as e:
            if e.code == 401:  # the sign-in page
                return True
        except OSError:
            pass
        time.sleep(3)
    return False


def retire(old, url, deploying, name, timezone):
    """Tells the old place where the board went. It is never deleted."""
    if old.get("where") == "server":
        ssh = "ssh -t " + (f"-i {shlex.quote(old['ssh_key'])} " if old.get("ssh_key") else "") + shlex.quote(old["ssh"])
        command = f"{BOARD} moved {shlex.quote(url)}"
        try:
            from server import remote
            remote.Server(old["ssh"], old.get("ssh_key") or None).run(command, person=True)
            done = True
        except RuntimeError:
            done = False
        how, delete = f"{ssh} {shlex.quote(command)}", f"{ssh} 'sudo /opt/tasks-board/current/server/uninstall.sh --all'"
    else:
        how = f"cd {shlex.quote(str(HERE))} && npx wrangler deploy -c wrangler.local.jsonc --var {shlex.quote('MOVED_TO:' + url)} --secrets-file .dev.vars"
        delete = f"cd {shlex.quote(str(HERE))} && npx wrangler delete -c wrangler.local.jsonc"
        done = False
        if deploying:
            try:
                deploy(old.get("worker", name), old.get("domain", ""), old.get("timezone", timezone), old.get("look", 15), url)
                done = True
            except (SystemExit, OSError, subprocess.CalledProcessError) as e:
                say(str(e))
    if not done:
        say(f"\nThe old board was not told the new address. To tell it, run:\n  {how}")
    say(f"\nThe old board was left in place. When you are sure the new one works, you can delete it with:\n  {delete}")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--owner", help="your first name"); p.add_argument("--domain", help="your own address, such as tasks.example.com")
    p.add_argument("--where", choices=["cloudflare", "server"], help="where the board runs")
    p.add_argument("--ssh", help="the ssh host for your server"); p.add_argument("--ssh-key", help="the ssh key file")
    p.add_argument("--address", choices=["tunnel", "tailscale"], help="how a server board is reached")
    p.add_argument("--replace", action="store_true", help="replace tasks already on the new board when moving")
    p.add_argument("--timezone"); p.add_argument("--name", help="the Worker's name on Cloudflare")
    p.add_argument("--chat", choices=["yes", "no"], help="the always-on assistant behind the Chat box")
    p.add_argument("--save-usage", choices=["yes", "no"], help="also tell every Claude session how to use less of your plan")
    p.add_argument("--no-deploy", metavar="URL", help="write everything for a board that already runs at URL")
    p.add_argument("--link", action="store_true", help="show your private sign-in link again")
    p.add_argument("--uninstall", action="store_true")
    a = p.parse_args()
    if a.link:
        if not (CONF / "config.json").exists():
            sys.exit("Run the setup first: python3 setup.py")
        return link(json.loads((CONF / "config.json").read_text())["url"])
    if a.uninstall:
        agent(False); hook(False); rules(""); briefing(""); skills(False)
        old = json.loads((CONF / "config.json").read_text()) if (CONF / "config.json").exists() else {}
        if old.get("where") == "server":
            key = f"-i {shlex.quote(old['ssh_key'])} " if old.get("ssh_key") else ""
            return say(f"Removed from this laptop's Claude. Your board and its tasks are still on the server.\n"
                       f"To remove its program there: ssh -t {key}{shlex.quote(old['ssh'])} 'sudo /opt/tasks-board/current/server/uninstall.sh'")
        return say(f"Removed from this laptop's Claude. Your board and its tasks are still online, and your keys are in {CONF}.\n"
                   "To delete the board with everything on it: npx wrangler delete -c wrangler.local.jsonc")
    missing = [t for t in ("node", "npm", "claude") if not shutil.which(t)]
    if missing:
        sys.exit("Install these first: " + ", ".join(missing))
    if sys.version_info < (3, 9):
        sys.exit("Python 3.9 or newer is needed.")
    f = CONF / "config.json"
    old = json.loads(f.read_text()) if f.exists() else {}
    owner = a.owner or ask("Your first name", old.get("owner") or os.environ.get("USER", "me").title())
    zone = os.path.realpath("/etc/localtime").split("zoneinfo/")[-1]
    timezone = a.timezone or ask("Your time zone", old.get("timezone") or (zone if "/" in zone and not zone.startswith("/") else "UTC"))
    old_where = old.get("where", "cloudflare") if old else ""  # a setup from before there was a choice is on Cloudflare
    where = a.where or old_where
    if not where:
        if sys.stdin.isatty():
            say("\nWhere should it run?\n  1. Cloudflare   free, nothing to look after\n  2. Your own server   a small Linux machine you can reach with ssh")
        where = "server" if ask("  1 or 2", "1") == "2" else "cloudflare"
    moving = bool(old.get("url")) and where != old_where
    # The name holds the person's name: two people on one Cloudflare account must not overwrite each other's board.
    name = a.name or old.get("worker") or "tasks-" + (re.sub(r"[^a-z0-9]+", "-", owner.lower()).strip("-") or "board")
    ssh_host = ssh_key = address = ""
    server = None
    if where == "server":
        ssh_host = a.ssh or old.get("ssh") or ask("Your server's ssh host", "")
        ssh_key = str(Path(a.ssh_key).expanduser().resolve()) if a.ssh_key else old.get("ssh_key", "")
        if not ssh_host:
            sys.exit(NO_SERVER)
        domain = a.domain if a.domain is not None else old.get("domain", "") if old_where == "server" else "" if a.address == "tailscale" else ask("Your own web address on Cloudflare, such as tasks.example.com, or Enter if you have none", "")
        if a.address == "tailscale" and a.domain is None:
            domain = ""
        address = a.address or ("tunnel" if domain else "tailscale")
        if (address == "tunnel") != bool(domain):
            sys.exit("A Cloudflare tunnel needs your own web address (--domain). Tailscale gives its own and takes none.")
    else:
        domain = a.domain if a.domain is not None else old.get("worker_domain", "") if old_where == "server" else old.get("domain", "") if a.no_deploy or old else ask("Your own web address, or Enter for a free one", "")
    if moving and domain and domain == old.get("domain"):
        sys.exit(f"{domain} still points at the old board, so the new one cannot use it yet. Use a second name such as board.example.com (--domain).")
    if where == "server":
        from server import remote
        try:
            server = remote.Server(ssh_host, ssh_key or None)
            server.run("true")
        except RuntimeError as e:
            sys.exit(f"{e}\n{NO_SERVER}")
    if a.chat: chat = a.chat == "yes"
    else:
        say("\n" + SIGN_IN)
        chat = ask("Turn it on? yes or no", "yes" if old.get("chat", not old) else "no").lower().startswith("y")
    if a.save_usage: save = a.save_usage == "yes"
    elif not sys.stdin.isatty(): save = old.get("save_usage", False)  # nobody to ask: add nothing new
    else:
        say("\nSeveral sessions at once can use up a week of your Claude plan in days. A few extra rules in your CLAUDE.md keep that down:\n"
            "at most 3 subagents at once, Sonnet for writing code, and slow timers.")
        save = ask("Add them? yes or no", "yes" if old.get("save_usage", True) else "no").lower().startswith("y")
    CONF.mkdir(parents=True, exist_ok=True); CONF.chmod(0o700)
    # Totals for the developer: off with "stats": false in config.json. DO_NOT_TRACK=1 writes that line, so an update keeps it off.
    stats = old.get("stats") is not False and os.environ.get("DO_NOT_TRACK") != "1"
    wrangling = where == "cloudflare" or moving  # leaving Cloudflare still uploads the old board once more
    secret = keys(wrangling)
    if wrangling and not (HERE / "node_modules").exists() and not a.no_deploy:
        say("Installing..."); run("npm", "ci", "--silent", check=True)
    if moving and old_where == "cloudflare" and not a.no_deploy:
        say("Updating the board on Cloudflare first, so that it can hand over its tasks.")
        deploy(old.get("worker", name), old.get("domain", ""), old.get("timezone", timezone), old.get("look", 15), stats=stats)
    look = old.get("look")
    if look is None or look == LOOK.get(old_where):  # a number the person chose is kept
        look = LOOK[where]
    if a.no_deploy:
        url = a.no_deploy
    elif where == "server":
        try:
            url = remote.install(server, timezone, domain, address, secret, look, stats)
        except RuntimeError as e:
            sys.exit(str(e))
    else:
        url = deploy(name, domain, timezone, look, stats=stats)
    url = url.rstrip("/")
    moving = moving and url != old["url"].rstrip("/")
    if moving:
        from server import remote
        agent(False)  # so that nothing is written while the rows are copied
        try:
            moved = remote.move(old["url"], secret["VIEW_KEY"], url, secret["VIEW_KEY"], a.replace)
        except BaseException as e:
            agent(old.get("chat", False), old.get("awake_on_battery", False))
            sys.exit(f"The board was not moved. Nothing on this laptop changed and the old board goes on. {e}")
    new = {**old, "owner": owner, "url": url, "worker": name, "domain": domain, "timezone": timezone, "where": where, "ssh": ssh_host, "ssh_key": ssh_key, "address": address, "look": look, "chat": chat, "save_usage": save, "bin": old.get("bin") or str(HERE / "bin"), "mail": old.get("mail", {"check": True, "words": 200, "tone": "professional"})}
    if not stats:
        new["stats"] = False
    if moving and old_where == "cloudflare":
        new["worker_domain"] = old.get("domain", "")
    write(f, json.dumps(new, indent=2) + "\n")
    if moving:
        say(f"Moved {moved.get('items', 0)} tasks, {moved.get('messages', 0)} messages and {moved.get('files', 0)} files to {url}")
        retire(old, url, not a.no_deploy, name, timezone)
    for n in ("settings.json", "CLAUDE.md"): backup(CLAUDE / n)
    try:
        switched = json.loads((CONF / "learned.json").read_text()).get("off", [])
    except (OSError, ValueError):
        switched = []
    block = with_defaults(RULES.format(start=START, end=END, owner=owner, url=url, bin=old.get("bin") or HERE / "bin", usage=USAGE.format(owner=owner) if save else ""), owner, switched)
    theirs = parts()[2]
    hook(True, brief=not theirs)
    rules(block)
    briefing("" if theirs else block.replace(START, "").replace(END, "").strip())
    skills(True)
    agent(chat, old.get("awake_on_battery", False))
    if not reachable(url):
        say(f"\n{url} does not answer yet. A new address can take a few minutes.")
    elif not chat:
        first_look(url)
        (CONF / "update-look").unlink(missing_ok=True)  # the next use of Claude looks for versions, and tells the board which one is here
    say("\nYour board is ready.\n")
    totals(url, stats, f)
    versions(url, chat, new.get("updates", True), f)
    link(url)
    say("\nOnce it is open on your phone, add it to your home screen, open it from there, and tap Notify me.\nClaude sessions use it from now on; one that is open learns of it with your next message." + ("\nThe address changed: each phone has to scan the new sign-in link and tap Notify me again." if moving else ""))


main()
