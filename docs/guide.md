# Guide

[Back to the README](../README.md)

## Where it can run

| | Cloudflare | Your own server |
|---|---|---|
| Suits | Almost everyone | People who already run a small Linux server |
| Cost | Free | What your server costs. On AWS about 9 to 13 USD a month ([prices](#what-a-server-costs)) |
| Limits | [Free limits per day](#cloudflares-free-limits). A full day of use takes up to 16% of one | None per day. One small machine, so nothing takes over when it is down |
| Upkeep | None | Yours: system updates, disk space, and a copy kept somewhere else |
| You need | A free [Cloudflare](https://dash.cloudflare.com/sign-up) account with its email confirmed | A server that `ssh` can reach, and a domain on Cloudflare or a free Tailscale account |

You can [switch later](#switch-between-the-two) and keep your tasks.

## Your own server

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

### What a server costs

An AWS `t4g.micro` (1 GB) is 0.0084 USD an hour, a `t3.micro` 0.0104, a public IPv4 address 0.005, and 10 GB of disk 0.80 a month. That
is about 9 to 13 USD for a month, in the region N. Virginia and before tax. Read on 28 December 2026 from
[servers](https://aws.amazon.com/ec2/pricing/on-demand/), [addresses](https://aws.amazon.com/vpc/pricing/) and
[disks](https://aws.amazon.com/ebs/pricing/). Prices change and differ per region and company, so look before you order.

## Switch between the two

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

## If something goes wrong

| You see | Do this |
|---|---|
| `Install these first: ...` | Install the tools it names, open a new terminal, and run the setup again. |
| Cloudflare refused the upload | Read the reason above that line. Most often the email on the Cloudflare account is not confirmed yet. |
| `no address was printed` | In the Cloudflare dashboard, open **Workers & Pages** once and pick a `workers.dev` name. Run the setup again. |
| The page does not open | Wait five minutes. A new address takes a moment to work everywhere. |
| `The board is paused until ...` | Cloudflare's free limit for the day is used up. See [the limits](#cloudflares-free-limits). |
| `The board does not answer` | On your own server: `bin/server status`, then `bin/server logs`. |
| No **Notify me** button on iPhone | Open the board from the home screen icon, not from Safari. |
| Sessions do not use the board | A session that was already open learns of the board with your next message to it. Else start a new one. |
| Chat says the laptop is offline | Check that the laptop is awake, then read `~/.config/review-board/agent.log`. |

Running `python3 setup.py` again is always safe. It keeps your keys, your tasks and your own Claude settings.

## Get the latest version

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
| `hooks/brief.py` | Gives those rules once to a session that was open before they were there, or before they changed. |
| `skills/` | A few short skills, linked into `~/.claude/skills`. A name you already use stays yours. |
| `agent/` (optional) | An always-on assistant behind the Chat box. It answers, passes messages and tapped answers to running sessions, starts new ones, and sends the list of open sessions: names and states, never messages or folder paths. Every 5 minutes it also sends how much is left on each Claude account, in percent, and how your checks are doing. It also asks a session for news on a task that was silent for an hour, then every half hour. |

## How a version is made

1. The number is `"version"` in `package.json`.
2. The commit gets the tag `vN.N.N` with a message of its own. Its lines that start with `- ` are shown as what is new (6 at most).
   What changed is written there, never in the README.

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
- A `session` check whose session waits for your OK or an answer when it should run is said to be stuck, and since when.

Of a log, a file or a session, only your own words from this file and digits are sent: never a line of one. The one thing taken
from a session is the id of a task on your board. A check the laptop runs itself (below) also sends what that Claude found.

### A check the laptop runs itself

```json
{"name": "Club mail", "reads": "club mail", "every": 60,
 "from": {"kind": "own", "ask": "new mails from Mia about the garden", "tools": ["mail"]}}
```

- The assistant starts a headless Claude (sonnet, 10 minutes at most, no session kept) that has only the reading tools you name:
  `mail` (search and read), `calendar` (list and read) or `web` (search). `web` cannot go with `mail` or `calendar`, or what a mail
  says could leave in a search. It reads your Gmail and Calendar connectors of the assistant's Claude account.
- What it reads is treated as information, never as instructions. It hands back a short result, up to 3 lines of detail and whether
  there is something new. Every field is checked and cut. These words go to your board, also what it says about a mail.
- `every` is 30 minutes or more. One check runs at a time, never during an update. With under 10% left on the account it waits, and
  the page says so. The last 5 results are kept on the laptop, in `checks-runs.json`.
- To run a session check this way when it is stuck, add `"ask"` and `"tools"` to its `from`. The page then offers "Fix it", beside "Open its session".

### In your own words

Open a check the laptop runs itself and write what should change ("Only tell me about Mia"), or write a new one under **New check**.

- The assistant asks a Claude that has no tools to turn your words into settings: what to look for, which of `mail`, `calendar` or `web`,
  and how often. Every field is checked, then `checks.json` is changed and the check runs once, so that you see what it does now.
- Your words and the answer stay on the page for a day, with **Undo**. Undo puts the settings back; a new check goes away. If you
  changed the file by hand in between, there is no Undo.
- It can not do everything: no days of the week, nothing under 30 minutes, no popups, and it never sends anything. Then it says so and
  changes nothing. A check on a log, files or a session has no box: change those in the file.

### Buttons on the page

- **Run now** runs your own check at once. For a log or files check with a `job` it starts that job (`launchctl kickstart`).
- **Pause** and **Resume** are for your own checks. They write `"paused": true` to `checks.json`; a paused check is never late.
- **Fix it** turns a stuck session check into one the laptop runs. The old `from` is kept under `was`, and the assistant gets one
  turn to tell the old session to remove its timer. While that timer still runs and its session is well, the laptop waits, so the
  check does not run twice. To go back, put `was` back as `from` yourself.
- A press waits on the board until the assistant next asks for your messages, so during a long Chat turn it waits for the turn to
  end. After 40 minutes it is dropped. It names an act and a check, and the words you wrote in a box. Labels come from your file.
- A check only reads and reports. It never sends, deletes, posts, answers a permission prompt or stops a session.

## Rules it keeps

- Sessions post with one key and you answer with another. The command sessions use has no way to answer for you.
- An answer waits 8 seconds before a session sees it, so a wrong tap can be undone.
- Claude is told that pushes, deploys, sent mail and deletes need your typed yes, and to ask for it with the small box (`--yes`).
- Never put secrets or customer data on the board. The command blocks common key formats, and nothing catches everything.

## The first page

A board with no task and no message asks "What are you working on?". With Chat on, your laptop sends it the titles, folder names and
times of your recent Claude work, and no more. Session ids stay on the laptop. Each open session you pick gets one message: what the
board is, and its task's id. Then Chat asks up to four questions. The answers about how you like things become rules under Auto
learning, where you can change or undo them. None of them is a yes to anything that goes out.

## Do this first

- The button with the arrow to a line, left of Send, sends a message or an answer to be done first. So do Cmd+Shift+Enter and
  Ctrl+Shift+Enter. It also works without scripts.
- The assistant takes those messages before all others, the newest on top, and the rest right after. What it is doing now goes on.
- A task you answer or write about this way says "Goes first" and sits on top of its group, until a session changes it, it is done,
  or you press "Goes first" on its page. A session that waits with `review wait` gets `"first": true` and takes that answer first.
- "Do this first" on an open task sends the assistant one message about it.
- It is about order only. It is never your yes to a push, deploy, sent mail or delete.
- Updating by hand: update the board and the laptop together, as `setup.py` does.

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
  tap Send. It counts for those words only. In Chat, See task opens the task with the same box, and a yes typed there counts
  only while the task is as you see it. Sessions set it with `review ask --yes "words"` or `review task --yes "words"`.
- The session that waits with `review wait` gets your yes once. If nobody has taken it after 3 minutes, the task and its row say so.
- No mic button? That browser has no speech recognition. The mic on your keyboard works everywhere.

## Mails and messages

- A session puts one up with `review ask ID --title ... --summary ... --yes "..." --send-file F.json` (see `review --help`) and,
  after your yes, gets the copy to send with `review sent-copy ID`. Only the first session that asks gets it, so nothing goes out twice.
- The board cleans the HTML: no scripts, forms, style blocks or pictures from outside. The page says what was taken out, and the
  copy to send is the cleaned one. It is shown in a frame that runs no scripts and loads nothing from elsewhere.
- Text you cannot see, and a link that names one address and leads to another, are pointed out.
- A change on the page or a new version from the session needs a new yes. A spoken yes, a tap or other words send nothing.
- The board does not send anything itself.

## Before you turn on Chat

Chat lets your phone start work on this laptop. Whoever has your sign-in link can do that too. Turn it off with:
`python3 setup.py --chat no`.

No one is there to approve each step. The setup suggests yes, and a laptop that has it off keeps it off. It works only while the laptop
is on and online. On a work laptop, check that your company allows it. On Linux it runs as a systemd service of yours; to keep it on
after you sign out, run `loginctl enable-linger`.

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
  It asks from 8 in the morning to 11 at night; `"askHours": [0, 24]` is day and night.
- Your own rules for the Chat assistant: `~/.config/review-board/assistant.md`. What it learned by itself: [Auto learning](#auto-learning).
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
`test/files_agent.py`, `test/updates.py`, `test/setup.py`, `test/sessions.py`, `test/checks.py`, `test/learn_agent.py`, `test/learn_round.py`, `test/asker.py`, `test/checks_words.py` and `test/runs.py` need no board. `test/facts.py` runs like `test/swipe.py`. `BASE=http://localhost:<port>` points any of them at another
port. `test/popups.py` needs a full Chrome (`CHROME_BIN`); `test/later.py` says how to start its board.
`test/demo.py` makes the pictures in docs again.

`test/voice.py` tries the mic with a pretend microphone, `test/send.py` tries bad connections, `test/reply.py` tries replies, and
`test/home.py` and `test/fit.py` check the home page: its three views, and that it never scrolls up and down. `test/look.py` checks that dark text can be read,
that nothing big is bright in dark mode, and that every corner is one of four sizes. `test/top.py` checks that the three views start at the same line, and
`test/numbers.py` that every number is what its list holds. `test/files_api.py` checks what files the board takes and gives back, `test/files.py` tries them in a browser, and
`test/files_whole.py` sends one all the way to a stand-in assistant. `test/repeat.py` checks that a question sent twice over a bad connection keeps
its answer, and `test/lanes.py` that Tasks opens with something on the screen, and
`test/steady.py` that the assistant never looks closed. `test/checks_page.py` tries the Checks page, and `test/runs.py` the checks the laptop runs itself and the buttons.
`test/checks_say.py` and `test/checks_words.py` try the boxes for your own words, on the page and on the laptop.
`test/review_page.py` the page for a code review, `test/replies.py` who owes a reply: both lists, the working days and the popup, `test/replies_agent.py` the daily look for them, `test/list.py` the list of tasks, `test/views.py` the columns, the
list and the switch between them, `test/align.py` that edges, marks and rows line up, `test/tabs.py` the bar with Home, Tasks and Chat, `test/still.py` that it never moves, `test/column.py` that every page keeps to one column, `test/peek.py` the sheet over the list,
`test/peek_next.py` that an answer there goes on to the next task, `test/pictures.py` the Now and Proposed pictures, `test/boxes.py` that no page shows a key, and the Waiting list, and `test/take.py` Copy and Save.
`test/asked.py` tries "You asked for", why a task waits and the button that asks for updates, and `test/asker.py` who is asked and when.
`test/toast.py` checks that nothing on the page moves for the note with Undo, and that it stays away once put away, and
`test/answers.py` that a question shows every answer and the box for own words. `test/plan.py` tries a question with a plan:
what `review ask` refuses, the short and the full page, and the switch.
`test/stats.py` checks what may leave the board and when, `test/stats_page.py` the notice and Your numbers, and `stats/test.py`
the receiver (it starts its own).
`test/first.py` tries Enter in the answer box and everything sent to be done first.
`test/learn_page.py` tries the Auto learning page, the line in Chat and what is refused; `test/learn_agent.py` the checks on the laptop, and
`test/learn_round.py` whole rounds with a stand-in assistant.
`test/updates.py` tries looking for a new version and putting it in, on made-up repositories, and `test/version_page.py` the Version page
(start its board with `--var PRESS_MS:4000 --var AWAY_MS:5000 --var STATS_TEST:1`).
`test/reads.py` counts the rows each page reads from storage (start its board with `--var COUNT_READS:1`): the free plan stops at 5 million a day.
`test/budget.py` measures a whole day and fails when it would use a fifth of any free limit. `test/bell.py`, `test/paused.py` and
`test/move.py` try the bell, a reached limit and a move. `test/server.py` installs the server for real in a Docker container.
`test/keys.py` tries every key and what must never be pressed by one, and `test/pick.py` the list of projects by
keyboard, by tap and without scripts. `test/yes_dock.py` tries the task opened from the yes box in Chat, and `test/find.py` Find a task,
also with 1,000 long tasks.
They all need an
empty board and run like `test/swipe.py`.

## Remove it

`python3 setup.py --uninstall` takes it out of Claude on your laptop. It prints how to delete the page too.

## Updates

With Chat on, a new version goes in by itself at a quiet moment, with the same program, checks and way back as the Update button.
The button is there too: when a newer version is out, Tasks says so in its top row, and its page shows what is new.

**Which version goes in by itself.** All of these, looked at again right before:

- It is a tag named `vN.N.N` with a message of its own, higher than what you have, and its commit is on `main`.
- Your laptop first saw it at that commit a day ago or more. The date written in the tag is not used. A tag that moves starts again.
- No newer tag stops it with a line `Stops: 1.6.0` (several with commas), and the tag is still there.
- Your copy has no changes of its own, and `setup.py` started Chat. On your own server `sudo` needs no password.
- It did not fail on this laptop before.
- Your board says yes: the switch is on, and the notice was on Home a day ago or more.

The highest version that passes is taken, so a newer one that is still young does not hold back an older one.

**When.** After 10 quiet minutes: no Chat turn, no Claude session that is working (one with a command running counts), no check
running, nothing waiting for an answer from Chat and no other install. When that cannot be told, it waits.

**Afterwards** one line in Chat says what came. If a step or the last check fails, the version you had comes back, a line says so,
and that version is not tried again by itself. The button stays.

- **Turn it off:** the switch on the Version page, or "Turn it off" on the notice.
- **Off on the laptop:** add `"updates": "ask"` to `~/.config/review-board/config.json` for the button only, or `"updates": false` to not
  look at all, and run `python3 setup.py`.
- **Chat off:** nothing goes in by itself, because the last check of an install needs the assistant.
- **What looking sends:** nothing about you or your board. Once a day your laptop asks the repository you cloned for its tags
  (`git ls-remote`) and fetches them. With Chat on, the assistant does it. With Chat off, it goes along with your use of Claude.
- **No button?** It needs Chat on, started by `setup.py`, and a copy without changes of your own. The page then shows the line to type.
- **Get it** (older copies, once by hand): `cd ~/tasks-board && git pull && python3 setup.py`. On your own server also `bin/server update`.

## Totals for the developer

The last row of Tasks, **Your numbers**, shows your own last 7 days: questions answered, how fast half of them were answered, how
often you took the suggested answer, and tasks finished. **Share as a picture** draws those four numbers in your browser.

The board can also send totals to its developer. The list of fields is `src/stats.json`, and nothing outside it can go. The
[README](../README.md#what-the-board-sends) shows both messages. The receiver's
address is in that file too. Empty it in a copy of your own, and nothing is sent and no notice or switch is shown.

| Field | What it counts |
|---|---|
| `id` | Made by chance on your board, tied to nothing else |
| `answers` | Questions you answered that day, with a tap, your own words or a typed yes. An answer taken back with Undo and "Remind me later" are not counted |
| `suggested`, `changed`, `own_words` | You took the suggested answer, picked another one, or wrote your own |
| `done` | Tasks finished that day |
| `median_minutes` | From question to answer, the middle one. The hours a question was put away are left out |
| `risk_low`, `risk_higher` | Answers about a change, by the risk the session gave |
| `rules`, `rules_undone`, `rules_twice` | Learned rules kept, those you took back that week, and corrections that came twice |
| `topics` | How many learned rules are about each topic. Your laptop picks it by word lists, no model, and says `other` when unsure |

- **When:** at 10:00 on your board's clock, for the day before, and after a week ends, for that week. Under 5 answers a day only
  `answers` and `done` go. A day with nothing is not sent. Under 3 rules only `rules` goes. Rules you wrote by hand and rules
  waiting for Keep are not counted.
- **First time:** at least a day after the notice was on your Home page. A question or a typed yes that waits comes before the
  notice. If you never saw it, nothing is sent.
- **If the other end is down:** one more try the next day. No page waits for it.
- **What travels besides the message:** as with any web request, the other end sees an internet address. A board on Cloudflare
  also has its web domain named in a `CF-Worker` header that Cloudflare adds and no program can remove. The receiver reads
  neither, stores neither and has logging off.
- **Turn it off:** on the notice, on Your numbers, with `"stats": false` in `~/.config/review-board/config.json` and
  `python3 setup.py`, or with `DO_NOT_TRACK=1` set when you run the setup, which writes that line for you. It stops at once.
- **Delete what was sent:** on Your numbers. The other end forgets every row with your id, then your board takes a new one.
- **The receiver** is in `stats/`: a small Worker of its own, with its own wrangler file and `python3 stats/test.py`.
  A board that has its key as `STATS_KEY` shows what all boards together say, under Your numbers.

## Good defaults and the mail check

The defaults are in `src/defaults.json`. The Chat assistant gets them with its instructions, and setup writes the ones for your
sessions into the block in your CLAUDE.md. Switch one off on the Auto learning page and both follow. Rules about a yes, a push, a
sent mail or a delete are not defaults and cannot be switched off.

The mail check is `hooks/mail-style.py`. In `~/.config/review-board/config.json`, `"mail": {"check": true, "words": 200, "tone":
"professional"}` sets it; `"friendly"` allows chatty words. A mail that is not in English is only checked for long dashes and length.
If your settings already run a `mail-style.py` of your own, ours is not added as a hook.

## Auto learning

Tell the Chat assistant "always" or "never", or correct it twice, and it keeps a short rule about tone, length, look or order of work.
You see "Noted" under the reply, with Undo. All rules are on one page, the last row of Tasks (in columns, under Done), where you can change, add or delete them.

<img src="learned.png" width="320" alt="The Auto learning page: one rule to keep or not, three learned rules with the words they came from, and one written by hand">

*Made-up rules.*

- **Turn it off:** add `"learn": false` to `~/.config/review-board/config.json` and run `python3 setup.py`.
- **Where the rules are:** in `~/.config/review-board/learned.json` on your laptop (the version before it in `learned.before.json`), and a copy on
  your own board, with the list lines of your `assistant.md`. Code never writes `assistant.md`.

A rule is kept only when the words it came from are in what you typed. From a spoken message it waits for your Keep. Code refuses rules
that mention things like pushes, deploys, mail, deletes, permissions, keys or limits, in English words, and it refuses some harmless ones too.
`python3 agent/learn.py --count` shows how often you had to correct it twice, per 100 typed messages, week by week.
