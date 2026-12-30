# Task board for Claude Code

Your Claude sessions stop and ask you things while you're away from the laptop. This puts every question on one quiet page
on your phone, so you can answer with a tap and the work carries on.

<img src="docs/demo.gif" width="320" alt="A question arrives, one tap answers it, a swipe moves to the next one, and a chat message starts new work">

*Made-up tasks.* [Watch the 43-second video](docs/demo.mp4) for a walk through each step.

## What's new

### 1.2.0, 30 Dec 2026: updates

When a newer version is out, Tasks says so in its top row. Its page shows what is new, with one Update button and Not now.
It never installs by itself. If a step or the last check fails, the version you had comes back.

- **Get it** (older copies, once by hand): `cd ~/tasks-board && git pull && python3 setup.py`. On your own server also `bin/server update`.
- **What looking sends:** nothing about you or your board. Once a day your laptop asks the repository you cloned for its tags (`git ls-remote`).
- **Turn it off:** add `"updates": false` to `~/.config/review-board/config.json` and run `python3 setup.py`.
- **No button?** It needs Chat started by `setup.py` and a copy without changes of your own. The page then shows the line to type.
  On your own server it also needs `sudo` without a password.

### 1.1.0, 30 Dec 2026: Auto learning

Tell the Chat assistant "always" or "never", or correct it twice, and it keeps a short rule about tone, length, look or order of work.
You see "Noted" under the reply, with Undo. All rules are on one page, the last row of Tasks, where you can change, add or delete them.

<img src="docs/learned.png" width="320" alt="The Auto learning page: one rule to keep or not, three learned rules with the words they came from, and one written by hand">

*Made-up rules.*

- **Get it:** `cd ~/tasks-board && git pull && python3 setup.py`. On your own server: `git pull && bin/server update`, then `python3 setup.py` so the
  Chat assistant restarts.
- **Turn it off:** add `"learn": false` to `~/.config/review-board/config.json` and run `python3 setup.py`.
- **Where the rules are:** in `~/.config/review-board/learned.json` on your laptop (the version before it in `learned.before.json`), and a copy on
  your own board, with the list lines of your `assistant.md`. Code never writes `assistant.md`.

A rule is kept only when the words it came from are in what you typed. From a spoken message it waits for your Keep. Code refuses rules
that mention things like pushes, deploys, mail, deletes, permissions, keys or limits, in English words, and it refuses some harmless ones too.
`python3 agent/learn.py --count` shows how often you had to correct it twice, per 100 typed messages, week by week.

### 1.0.0, 30 Dec 2026

Reply lists with one reminder a working day, days off, a page for code reviews, and a Chat assistant that writes shorter.

## What it helps you with

- **Stop checking on Claude.** Your phone buzzes when a session needs you, and tapping the popup opens that question.
- **Not now? Pick a time.** "Remind me later" puts a question away and brings it back with a popup.
- **Review code from your phone.** A code review a session writes gets its own page: the verdict, the comments worst first, the
  code folded. Change a comment or leave it out, tap the button and type yes to the exact words. The session posts what you saw. A switch also has it noted on the
  ticket, if the review names one.
- **See who owes a reply.** Tasks lists who waits for you and who you wait for, the longest first. When a reply has waited a
  working day, one popup at 10:00 says who. Weekends and your days off do not count. Tap "Got a reply" and it is gone; nothing is sent from there.
- **Decide in seconds.** One question at a time. Every answer is in view, the suggested one first with its reason, and
  a box for your own words under them. "Remind me later" and the details are there if you want them.
- **Say yes without opening the code.** A question about a change shows a small box of facts above the answers: tests, size, what could go
  wrong and how to undo it. Failed tests and any risk that is not low stand out. Anything the session did not check says so.
- **Decide without knowing the work.** A question with more than one way comes short or full, and one switch at the top is remembered.
  Short shows under each answer what you get and what it costs. Full adds the problem with a real example, what gets built, why there are two
  ways and when to pick each. A session cannot send such a question without that plan: `review ask --plan-file`, see `review --help`.
  Small looks (`--small`), releases and code reviews need none.
- **See everything in one place.** Tasks is one list: what needs you, what's being worked on, what's waiting, what's done and the open
  sessions, for all your projects. Home, Tasks and Chat are in a bar at the bottom of a phone, at the
  same place on every page. On a laptop they are at the top, and every page keeps to one column under them.
- **Answer without leaving the list.** A tap on a row opens the task over the list, on a laptop beside it. What waits for a typed yes
  can only be opened from there.
- **Compare before you choose.** When a question shows how something looks now and how it could look, the two
  pictures stand side by side. Tap one to see it full screen.
- **Start work from anywhere.** Type in Chat and Claude on your laptop picks it up. A tapped answer starts the work too, even when
  the session that asked has ended. This is off until you turn it on.
- **Say it.** Tap the mic on the empty home page, in Chat or under a question and talk, also about several things at once. You see the words, can change
  them, and send them with one tap. Chat has to be on for Claude to pick them up.
- **Show it.** Send pictures, videos, PDFs and text files in Chat or with an answer, 25 MB each at most. Claude on your laptop gets them.
- **Send and carry on.** Your message shows the moment you send it. If the connection drops, it stays there with one tap to try again.
- **Reply to one message.** Swipe a message in Chat to the right. On a computer, double-click it or press the up arrow in the empty box.
- **Use the keyboard.** 1 to 6 answer a question, the arrows move, / goes to the text box, v starts and stops the voice, u adds a file, h, e and c open Home,
  Tasks and Chat. ? lists them all.
- **Follow what you asked for.** It is on top of Tasks with a line on where each one stands, and the assistant asks quiet sessions for news (with Chat on).
- **Know what is running.** When nothing needs you, the home page shows what each session is doing and what finished. Swipe for one
  project at a time, or for every session with its latest note. At the end of Tasks is a list of the open Claude sessions on your laptop (with Chat on).
- **Know that your loops still run.** A row at the end of Tasks says your checks are on time, or which one stopped (with Chat on).
- **See how much Claude usage is left.** Home, Tasks and Chat show it at the top for each account. Tap it for every limit and when it is full again (with Chat on).

| One question | Tasks | Chat |
|---|---|---|
| <img src="docs/question.png" width="240" alt="A question with a suggested answer"> | <img src="docs/board.png" width="240" alt="One list of what needs you, what is being worked on, what waits and what is done"> | <img src="docs/chat.png" width="240" alt="A chat message that started new work"> |

## Install

You need a Mac or Linux laptop with [Claude Code](https://code.claude.com), Node 22.19 or newer and Python 3.9 or newer. Then pick where
the board runs. The setup asks once, and suggests Cloudflare.

| | Cloudflare | Your own server |
|---|---|---|
| Suits | Almost everyone | People who already run a small Linux server |
| Cost | Free | What your server costs. On AWS about 9 to 13 USD a month ([prices](#what-a-server-costs)) |
| Limits | [Free limits per day](#cloudflares-free-limits). A full day of use takes up to 16% of one | None per day. One small machine, so nothing takes over when it is down |
| Upkeep | None | Yours: system updates, disk space, and a copy kept somewhere else |
| You need | A free [Cloudflare](https://dash.cloudflare.com/sign-up) account with its email confirmed | A server that `ssh` can reach, and a domain on Cloudflare or a free Tailscale account |

You can [switch later](#switch-between-the-two) and keep your tasks.

### Let Claude do it

Open Claude Code in any folder and paste this:

```text
Set up my own task board from https://github.com/Rushour0/tasks-board

1. Clone it to ~/tasks-board, then read README.md and setup.py. Tell me in a few plain lines what it changes in my Claude
   settings, which keys it makes, and what it puts online. Ask for my first name, and wait for my OK.
2. Leave Chat off unless I say yes. If I ask, explain that it lets my phone start work on this laptop, and that anyone with my
   sign-in link could do the same.
3. Ask if I want the "save usage" rules, and tell me what they say. Ask where it should run: on Cloudflare (free, suggest this) or
   on a Linux server I already have. Never create or resize a server for me. Then run, with yes or no for my answer:
   python3 setup.py --owner "<my name>" --chat no --save-usage yes --where cloudflare
   For my own server, use --where server --ssh <my ssh host> instead, with --domain <address> if I have one, and let me run it in my
   own terminal: it prints an address where I have to sign in.
   It can take a few minutes. If Cloudflare opens in my browser, I will sign in myself.
4. Never open, print or send the files in ~/.config/review-board, and never show my sign-in link. When the setup is done, tell me
   to run this in my own terminal and scan the code with my phone:
   python3 ~/tasks-board/setup.py --link
5. Put one short test question on my board with ~/tasks-board/bin/review ask, so I can see it work.

If a step fails, show me the error and look in "If something goes wrong" in the README. Don't work around it.
```

### Or do it yourself

1. Download it to a place where it can stay, and start the setup:

   ```bash
   git clone https://github.com/Rushour0/tasks-board.git ~/tasks-board
   cd ~/tasks-board && python3 setup.py
   ```

2. Answer the questions. Pressing Enter takes the suggested answer. On Cloudflare, its sign-in opens in your browser. On your own
   server, the terminal prints an address to open.
3. Scan the code it shows with your phone. Add the page to your home screen, open it from there, then tap **Notify me**.

Your sign-in link is private: anyone who has it can answer as you. To see it again, run `python3 setup.py --link`.

Try it: start a new Claude session and say "ask me something on my task board".

### Your own server

The setup does not create, resize or pay for a server. Bring one with Ubuntu 22.04 or 24.04, or Debian 12 or 13, 1 GB of memory and
5 GB of free disk. `ssh <host>` has to work with a key, for root or a user who may use `sudo`. Then, on your laptop:

```bash
cd ~/tasks-board && python3 setup.py --where server --ssh <host> --domain tasks.example.com
```

- **With a domain on Cloudflare** the board gets that address through a Cloudflare tunnel. Leave `--domain` out if you have none:
  then it gets a free `https://<name>.ts.net` address from [Tailscale Funnel](https://tailscale.com/kb/1223/funnel).
- Both reach out from the server, so no port has to be opened. The board itself listens only inside the server.
- It runs as its own user without a login, starts when the server starts, and comes back after a crash. Only that user and root can
  read the keys.
- Every night at 03:30 it makes a copy of the board and keeps seven. They are on the same disk, so fetch one now and then with
  `bin/server backup`.

| Do this | Command on your laptop |
|---|---|
| See if all is well | `bin/server status` |
| Update | `git pull && bin/server update` |
| Go back a version | `bin/server back` |
| Make a copy and bring it to the laptop | `bin/server backup` |
| See the copies, put one back | `bin/server copies`, then `bin/server restore <name>` |
| Read what went wrong | `bin/server logs` |

An update makes a copy first and goes back by itself if the new version does not start. Node and the tunnel program are pinned to
one version each. Run `python3 setup.py` again now and then: it also brings the versions this repository names. Your Linux system is
yours to update.

The board runs in `wrangler dev`, Cloudflare's own tool to run a Worker outside Cloudflare. It is made for development. For one person
behind a sign-in it does the job, and it is the weakest part of this setup.

#### What a server costs

An AWS `t4g.micro` (1 GB) is 0.0084 USD an hour, a `t3.micro` 0.0104, a public IPv4 address 0.005, and 10 GB of disk 0.80 a month. That
is about 9 to 13 USD for a month, in the region N. Virginia and before tax. Read on 28 December 2026 from
[servers](https://aws.amazon.com/ec2/pricing/on-demand/), [addresses](https://aws.amazon.com/vpc/pricing/) and
[disks](https://aws.amazon.com/ebs/pricing/). Prices change and differ per region and company, so look before you order.

### Switch between the two

```bash
python3 setup.py --where server --ssh <host>     # from Cloudflare to your server
python3 setup.py --where cloudflare              # and back
```

It sets up the new place, copies everything and counts it. Only then does your laptop use the new one. If the copy fails, nothing on
your laptop changes. The old board stays, sends its visitors to the new address, and the setup prints how to delete it.

- Tasks, answers, messages, pictures and files move. Sign-ins and popups belong to an address: when it changes, scan the sign-in link
  on each device again and tap **Notify me**.
- One name cannot belong to a Cloudflare Worker and a tunnel at once. Use a second name such as `board.example.com`.
- A board that has reached its daily limit cannot be read, so it cannot move until the limit starts again.

### If something goes wrong

| You see | Do this |
|---|---|
| `Install these first: ...` | Install the tools it names, open a new terminal, and run the setup again. |
| Cloudflare refused the upload | Read the reason above that line. Most often the email on the Cloudflare account is not confirmed yet. |
| `no address was printed` | In the Cloudflare dashboard, open **Workers & Pages** once and pick a `workers.dev` name. Run the setup again. |
| The page does not open | Wait five minutes. A new address takes a moment to work everywhere. |
| `The board is paused until ...` | Cloudflare's free limit for the day is used up. See [the limits](#cloudflares-free-limits). |
| `The board does not answer` | On your own server: `bin/server status`, then `bin/server logs`. |
| No **Notify me** button on iPhone | Open the board from the home screen icon, not from Safari. |
| Sessions do not use the board | Start a new session. Sessions that were already open do not know about it. |
| Chat says the laptop is offline | Check that the laptop is awake, then read `~/.config/review-board/agent.log`. |

Running `python3 setup.py` again is always safe. It keeps your keys, your tasks and your own Claude settings.

### Get the latest version

```bash
cd ~/tasks-board && git pull && python3 setup.py
```

On your own server, `git pull && bin/server update` is enough.

## Use less of your Claude plan

A board makes it easy to keep many sessions going, and that can use up a weekly limit in days. The setup asks if you want a few more
rules in your `CLAUDE.md`: at most 3 subagents at once, Sonnet for writing code, one slow timer per job, and fewer messages between
sessions. To change your answer, run `python3 setup.py --save-usage no` (or `yes`).

Rules can be forgotten. Settings hold better, and the setup does not touch these. To use them, add this to `~/.claude/settings.json`:

```json
{
  "model": "opus",
  "availableModels": ["opus", "sonnet", "haiku"],
  "env": { "CLAUDE_CODE_SUBAGENT_MODEL": "sonnet" }
}
```

- `model` is what new sessions start on.
- `availableModels` lists what may run at all. Leave out a model and sessions and subagents that ask for it get another one.
- `CLAUDE_CODE_SUBAGENT_MODEL` is for subagents started without a named model. A session can still name another one from the list.

Something still eats your limit? Look for a timer that runs twice, and for sessions that have been open for days: each turn reads the
whole conversation again.

## How it works

| Part | What it does |
|---|---|
| The page (`src`, `public`) | A small Cloudflare Worker with its own storage. Yours alone. It rings open pages and your laptop when something changes, so they do not keep asking. |
| `server/`, `bin/server` (optional) | The same page on your own server, with its tunnel, its nightly copy and its commands. |
| `bin/review` | The command sessions use to ask, list, and wait for your answer. It refuses asks with no suggested answer or no research. |
| `hooks/review-link.py` | Stops a session from ending on a question without a link to it. |
| A section in `~/.claude/CLAUDE.md` | Tells every session how to use the board, and how to save usage if you said yes. |
| `agent/` (optional) | An always-on assistant behind the Chat box. It answers, passes messages and tapped answers to running sessions, starts new ones, and sends the list of open sessions: names and states, never messages or folder paths. Every 5 minutes it also sends how much is left on each Claude account, in percent, and how your checks are doing. |

## How a version is made

1. The number is `"version"` in `package.json`.
2. `README.md` gets a "What's new" heading with the same number.
3. The commit gets the tag `vN.N.N` with a message of its own. Its lines that start with `- ` are shown as what is new (6 at most).

## Checks

A check is something that pulls information on a loop: a timer inside a Claude session, a job that writes a log, a daily file. The
Checks page shows that each one really ran, or which one stopped and why. List yours in `~/.config/review-board/checks.json`. No
file means no checks. An example with one log, one set of files and one session:

```json
[
  {"name": "Price log", "reads": "Prices", "every": 60, "lives": "A job on the laptop",
   "from": {"kind": "log", "path": "~/prices/watch.log", "ran": "run done"},
   "found": [["(\\d+) changed", "{n} changed"]], "failed": [["could not sign in", "It could not sign in"]],
   "job": "com.example.prices"},
  {"name": "Recipe digest", "reads": "Recipes", "at": "19:00",
   "from": {"kind": "files", "glob": "~/digests/20*.md", "count": "(?m)^- ", "between": ["## New", "## Old"]},
   "found": [["^0$", "Nothing new", true], [".", "{n} new"]]},
  {"name": "Shop mail", "reads": "Mail", "every": 60,
   "from": {"kind": "session", "session": "Shop", "prompt": "Check the shop mail"},
   "found": [["(\\d+) new orders?", "{n} new orders"], ["Nothing new", "Nothing new", true]]}
]
```

- `every` is in minutes. `at` is a time once a day, on the clock of `timezone` in your settings, or of the laptop.
- A `log` line that counts as a run begins with `2026-01-05 07:49:59`. `also` names a second file to read with it.
- A `session` check follows the timer in the open session of that name whose prompt matches. Its last words are what `found` and
  `failed` look at. A link to a task on your board is shown, unless the rule is marked `true` for nothing new.
- `{"kind": "usage"}` checks that the Claude usage readings are still coming.
- `job` is a launchd label on a Mac: a job that is switched off or ended with an error is said so.

Only your own words from this file and digits are sent: never a line of a log, a file or a session. The one thing taken from a
session is the id of a task on your board.

## Rules it keeps

- Sessions post with one key and you answer with another. The command sessions use has no way to answer for you.
- An answer waits 8 seconds before a session sees it, so a wrong tap can be undone.
- Pushes, deploys, sent mail and deletes still need your yes in chat.
- Never put secrets or customer data on the board. The command blocks common key formats, and nothing catches everything.

## Files you send

- They are kept on your board, behind your sign-in, for 30 days and up to 250 MB in all (the oldest go first). After that the message says
  the file is gone. One you never sent goes after a day.
- Your laptop keeps a private copy for Claude in `~/.config/review-board/files` and removes it after 30 days.
- A video is seen as a few still pictures, without sound. That needs `ffmpeg` on the laptop.
- What a file says never counts as your yes to a push, deploy, sent mail or delete. A secret that is in a file is not checked for, so
  look before you send.

## Where your voice goes

- Your browser turns speech into text. The board gets only the text, and only when you tap Send. It never records or stores sound.
- The browser may send the sound to its maker: Chrome sends it to Google, Safari can send it to Apple. Don't dictate anything you
  would not want there.
- Words you have not sent yet stay in that browser on that device, so a lost connection or a locked screen does not lose them.
- A spoken message or answer is marked "Spoken". Claude expects misheard names in it, and it never counts as your yes to a push, deploy, sent
  mail or delete. Words from the mic on your keyboard look typed, and get no mark.
- What waits for your typed yes shows its exact words with a small box, on the home page, on the task and in Chat. Type "yes" there and
  tap Send. It counts for those words only. Sessions set it with `review ask --yes "words"` or `review task --yes "words"`.
- No mic button? That browser has no speech recognition. The mic on your keyboard works everywhere.

## Before you turn on Chat

It lets your phone start work on your laptop, with no one there to approve each step. Anyone with your sign-in link can do the same.
It is off unless you say yes. It works only while the laptop is on and online. On a work laptop, check that your company allows it.

## Change it

- Popups do not come? `bin/review phones` shows which devices are signed up and what they last showed.
- Name this laptop on the board: `bin/review machine "Desk"`.
- Mark that you wait for a reply: `bin/review waiting ID --waiting Sam` (`--owes Sam` when Sam waits for you; a new ID also
  needs `--title` and `--project`). `bin/review waiting` lists them, `bin/review replied ID` ends one. `review task` takes the
  same two options, and `--since 2030-01-31`.
- Days off: `bin/review off 2030-01-31 2030-02-04`, `bin/review off --list`, `bin/review off --clear`. Moving the board does not
  take them along.
- Let your laptop look for missing replies once a working day (with Chat on): add `"replies": {"at": "09:30", "mail": true, "github": true}` to
  the settings and restart the assistant. Pull requests come from `gh`. Mail needs the Gmail connector in your Claude account; the Claude that reads it can only
  search and read, and a mail read uses some of your plan. Nothing is sent, and only rows it made itself are changed.
  Add `"calendar": "<name of a shared calendar of days off>"` and it also looks who is away: no popup on your own days off, and "Off until" on the row of a colleague.
  It needs the Google Calendar connector and can only list calendars and events.
- Settings: `~/.config/review-board/config.json`. Run `python3 setup.py` again after a change.
  `"ask": false` stops the assistant asking quiet sessions for updates by itself. The button still works.
- Your own rules for the Chat assistant: `~/.config/review-board/assistant.md`. What it learned by itself: [Auto learning](#30-dec-2026-auto-learning).
- Keep the laptop awake on battery too, for Chat: add `"awake_on_battery": true` to the settings and run the setup again. It uses more
  battery, and closing the lid still puts the laptop to sleep.
- A second Claude account for some folders: add `"accounts": {"~/work": "~/.claude-work"}` to the settings. The setup writes its
  rules only for the usual account, so run it once more with `CLAUDE_CONFIG_DIR=~/.claude-work`.
  With this app's own folder in the list, the Chat assistant uses that account after its next restart, and takes its conversation and
  notes along. Take the line out and restart to go back.
- Lost or shared your sign-in link? Delete `~/.config/review-board/view.key` and run the setup again. Every device is signed out.

## Limits

- Cloudflare's free plan has [daily limits](#cloudflares-free-limits), shared by everything on your account.
- One question gets one reminder after an hour, and none between 22:00 and 08:00. A time you pick yourself always holds.
- Run Chat on one laptop only. With two, both would answer the same message.
- The mic is not tested on a real iPhone. Some iOS 27 versions stop listening without a word (WebKit bug 321436). The page notices and says so.
- iPhone shows notifications only after you add the page to your home screen.

### Cloudflare's free limits

A day with one laptop, a phone and one Chat open for 24 hours each, 100 messages, 300 changed tasks and 300 opened pages, measured on a
local board with 400 tasks on 28 December 2026 (`test/budget.py`):

| What Cloudflare counts | Used in that day | Free limit per day | Share |
|---|---|---|---|
| Requests to the page | 15,185 | 100,000 | 15.2% |
| Requests to its storage | 15,505 | 100,000 | 15.5% |
| Rows read | 633,379 | 5,000,000 | 12.7% |
| Rows written | 8,336 | 100,000 | 8.3% |
| Time the storage is awake | 3 GB-s | 13,000 GB-s | under 0.1% |

The limits are from Cloudflare's pages on [Durable Objects](https://developers.cloudflare.com/durable-objects/platform/pricing/) and
[Workers](https://developers.cloudflare.com/workers/platform/limits/), and start again at 00:00 UTC. Each more session that waits for an
answer adds up to 1.5% of the requests.

When a limit is reached all the same, the page says when the board is back. What you typed stays on your device: an answer is in its box
when you open the task again, and a message goes out with one tap.

Where the bell cannot ring (an old browser, a strict network), pages and the laptop ask every 15 seconds on Cloudflare and every 4 on
your own server. To change it, set `"look"` in the settings to a number of seconds and run the setup again.

## Test a change

Run `npm install` once. `python3 test/all.py` runs every test, each on its own empty board, and stops all it started;
`python3 test/all.py home look` runs only those. To watch one yourself: `npx wrangler dev --port 8799` in one terminal, then `python3 test/e2e.py` and
`uv run --with playwright==1.58.0 python test/swipe.py` in another. `python3 test/agent.py`, `test/hook.py`,
`test/files_agent.py`, `test/updates.py`, `test/setup.py`, `test/sessions.py`, `test/checks.py`, `test/learn_agent.py`, `test/learn_round.py` and `test/asker.py` need no board. `test/facts.py` runs like `test/swipe.py`. `BASE=http://localhost:<port>` points any of them at another
port. `test/popups.py` needs a full Chrome (`CHROME_BIN`); `test/later.py` says how to start its board.
`test/demo.py` makes the pictures above again.

`test/voice.py` tries the mic with a pretend microphone, `test/send.py` tries bad connections, `test/reply.py` tries replies, and
`test/home.py` and `test/fit.py` check the home page: its three views, and that it never scrolls up and down. `test/look.py` checks that dark text can be read,
that nothing big is bright in dark mode, and that every corner is one of four sizes. `test/top.py` checks that the three views start at the same line, and
`test/numbers.py` that every number is what its list holds. `test/files_api.py` checks what files the board takes and gives back, `test/files.py` tries them in a browser, and
`test/files_whole.py` sends one all the way to a stand-in assistant. `test/repeat.py` checks that a question sent twice over a bad connection keeps
its answer, and `test/lanes.py` that Tasks opens with something on the screen, and
`test/steady.py` that the assistant never looks closed. `test/checks_page.py` tries the Checks page.
`test/review_page.py` the page for a code review, `test/replies.py` who owes a reply: both lists, the working days and the popup, `test/replies_agent.py` the daily look for them, `test/list.py` the list of tasks, `test/align.py` that edges, marks and rows line up, `test/tabs.py` the bar with Home, Tasks and Chat, `test/still.py` that it never moves, `test/column.py` that every page keeps to one column, `test/peek.py` the sheet over the list,
`test/peek_next.py` that an answer there goes on to the next task, `test/pictures.py` the Now and Proposed pictures, `test/boxes.py` that no page shows a key, and the Waiting list, and `test/take.py` Copy and Save.
`test/toast.py` checks that nothing on the page moves for the note with Undo, and that it stays away once put away, and
`test/asked.py` tries "You asked for", why a task waits and the button that asks for updates, `test/asker.py` who is asked and when,
`test/answers.py` that a question shows every answer and the box for own words. `test/plan.py` tries a question with a plan:
what `review ask` refuses, the short and the full page, and the switch.
`test/learn_page.py` tries the Auto learning page, the line in Chat and what is refused; `test/learn_agent.py` the checks on the laptop, and
`test/learn_round.py` whole rounds with a stand-in assistant.
`test/updates.py` tries looking for a new version and putting it in, on made-up repositories, and `test/version_page.py` the Version page
(start its board with `--var PRESS_MS:4000 --var AWAY_MS:5000`).
`test/reads.py` counts the rows each page reads from storage (start its board with `--var COUNT_READS:1`): the free plan stops at 5 million a day.
`test/budget.py` measures a whole day and fails when it would use a fifth of any free limit. `test/bell.py`, `test/paused.py` and
`test/move.py` try the bell, a reached limit and a move. `test/server.py` installs the server for real in a Docker container.
`test/keys.py` tries every key and what must never be pressed by one, and `test/pick.py` the list of projects by
keyboard, by tap and without scripts.
They all need an
empty board and run like `test/swipe.py`.

## Remove it

`python3 setup.py --uninstall` takes it out of Claude on your laptop. It prints how to delete the page too.
