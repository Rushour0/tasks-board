# Task board for Claude Code

Your Claude sessions stop and ask you things while you're away from the laptop. This puts every question on one quiet page
on your phone, so you can answer with a tap and the work carries on.

<img src="docs/demo.gif" width="320" alt="A question arrives, one tap answers it, a swipe moves to the next one, and a chat message starts new work">

*Made-up tasks.* [Watch the 43-second video](docs/demo.mp4) for a walk through each step.

## What it helps you with

- **Stop checking on Claude.** Your phone buzzes when a session needs you, and tapping the popup opens that question.
- **Not now? Pick a time.** "Remind me later" puts a question away and brings it back with a popup.
- **Decide in seconds.** One question at a time, with a suggested answer and the reason. The details are there if you want them.
- **Say yes without opening the code.** A question about a change shows four facts above the answers: tests, size, what could go
  wrong and how to undo it. Anything the session did not check says "Not checked".
- **See everything in one place.** What needs you, what's being worked on, what's next and what's done, for all your projects.
- **Start work from anywhere.** Type in Chat and Claude on your laptop picks it up. A tapped answer starts the work too, even when
  the session that asked has ended. This is off until you turn it on.
- **Say it.** Tap the mic on the empty home page, in Chat or under a question and talk, also about several things at once. You see the words, can change
  them, and send them with one tap. Chat has to be on for Claude to pick them up.
- **Show it.** Send pictures, videos, PDFs and text files in Chat or with an answer, 25 MB each at most. Claude on your laptop gets them.
- **Send and carry on.** Your message shows the moment you send it. If the connection drops, it stays there with one tap to try again.
- **Reply to one message.** Swipe a message in Chat to the right. On a computer, double-click it or press the up arrow in the empty box.
- **Use the keyboard.** 1 to 6 answer a question, the arrows move, h, e and c open home, Everything and Chat, and ? lists the keys of the page you are on.
- **Know what is running.** When nothing needs you, the home page shows what each session is doing and what finished. Swipe for one
  project at a time, or for every session with its latest note. At the bottom of Everything is a list of the open Claude sessions on your laptop (with Chat on).
- **Know that your loops still run.** One line says your checks are on time, or how many need a look (with Chat on).
- **See how much Claude usage is left.** The home page and the top of every other page show it for each account. Tap it for every limit and when it is full again (with Chat on).

| One question | Everything | Chat |
|---|---|---|
| <img src="docs/question.png" width="240" alt="A question with a suggested answer"> | <img src="docs/board.png" width="240" alt="Lists of what needs you, what is being worked on, what waits and what is done"> | <img src="docs/chat.png" width="240" alt="A chat message that started new work"> |

## Install

You need a Mac or Linux laptop with [Claude Code](https://code.claude.com), Node 22 or newer and Python 3.9 or newer, and a free
[Cloudflare](https://dash.cloudflare.com/sign-up) account with its email confirmed.

### Let Claude do it

Open Claude Code in any folder and paste this:

```text
Set up my own task board from https://github.com/Rushour0/tasks-board

1. Clone it to ~/tasks-board, then read README.md and setup.py. Tell me in a few plain lines what it changes in my Claude
   settings, which keys it makes, and what it puts online. Ask for my first name, and wait for my OK.
2. Leave Chat off unless I say yes. If I ask, explain that it lets my phone start work on this laptop, and that anyone with my
   sign-in link could do the same.
3. Ask if I want the "save usage" rules, and tell me what they say. Then run, with yes or no for my answer:
   python3 setup.py --owner "<my name>" --chat no --save-usage yes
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

2. Answer the questions. Pressing Enter takes the suggested answer. Cloudflare's sign-in opens in your browser.
3. Scan the code it shows with your phone. Add the page to your home screen, open it from there, then tap **Notify me**.

Your sign-in link is private: anyone who has it can answer as you. To see it again, run `python3 setup.py --link`.

Try it: start a new Claude session and say "ask me something on my task board".

### If something goes wrong

| You see | Do this |
|---|---|
| `Install these first: ...` | Install the tools it names, open a new terminal, and run the setup again. |
| Cloudflare refused the upload | Read the reason above that line. Most often the email on the Cloudflare account is not confirmed yet. |
| `no address was printed` | In the Cloudflare dashboard, open **Workers & Pages** once and pick a `workers.dev` name. Run the setup again. |
| The page does not open | Wait five minutes. A new address takes a moment to work everywhere. |
| No **Notify me** button on iPhone | Open the board from the home screen icon, not from Safari. |
| Sessions do not use the board | Start a new session. Sessions that were already open do not know about it. |
| Chat says the laptop is offline | Check that the laptop is awake, then read `~/.config/review-board/agent.log`. |

Running `python3 setup.py` again is always safe. It keeps your keys, your tasks and your own Claude settings.

### Get the latest version

```bash
cd ~/tasks-board && git pull && python3 setup.py
```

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
| The page (`src`, `public`) | A small Cloudflare Worker with its own storage. Yours alone. |
| `bin/review` | The command sessions use to ask, list, and wait for your answer. It refuses asks with no suggested answer or no research. |
| `hooks/review-link.py` | Stops a session from ending on a question without a link to it. |
| A section in `~/.claude/CLAUDE.md` | Tells every session how to use the board, and how to save usage if you said yes. |
| `agent/` (optional) | An always-on assistant behind the Chat box. It answers, passes messages and tapped answers to running sessions, starts new ones, and sends the list of open sessions: names and states, never messages or folder paths. Every 5 minutes it also sends how much is left on each Claude account, in percent, and how your checks are doing. |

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
- Settings: `~/.config/review-board/config.json`. Run `python3 setup.py` again after a change.
- Your own rules for the Chat assistant: `~/.config/review-board/assistant.md`.
- Keep the laptop awake on battery too, for Chat: add `"awake_on_battery": true` to the settings and run the setup again. It uses more
  battery, and closing the lid still puts the laptop to sleep.
- A second Claude account for some folders: add `"accounts": {"~/work": "~/.claude-work"}` to the settings. The setup writes its
  rules only for the usual account, so run it once more with `CLAUDE_CONFIG_DIR=~/.claude-work`.
  With this app's own folder in the list, the Chat assistant uses that account after its next restart, and takes its conversation and
  notes along. Take the line out and restart to go back.
- Lost or shared your sign-in link? Delete `~/.config/review-board/view.key` and run the setup again. Every device is signed out.

## Limits

- Cloudflare's free plan has a daily storage limit shared by everything on your account. When it runs out, the page says when it is back.
- One question gets one reminder after an hour, and none between 22:00 and 08:00. A time you pick yourself always holds.
- Run Chat on one laptop only. With two, both would answer the same message.
- The mic is not tested on a real iPhone. Some iOS 27 versions stop listening without a word (WebKit bug 321436). The page notices and says so.
- iPhone shows notifications only after you add the page to your home screen.

## Test a change

Run `npm install` once. `python3 test/all.py` runs every test, each on its own empty board, and stops all it started;
`python3 test/all.py home look` runs only those. To watch one yourself: `npx wrangler dev --port 8799` in one terminal, then `python3 test/e2e.py` and
`uv run --with playwright==1.58.0 python test/swipe.py` in another. `python3 test/agent.py`, `test/hook.py`,
`test/files_agent.py`, `test/setup.py`, `test/sessions.py` and `test/checks.py` need no board. `test/facts.py` runs like `test/swipe.py`. `BASE=http://localhost:<port>` points any of them at another
port. `test/popups.py` needs a full Chrome (`CHROME_BIN`); `test/later.py` says how to start its board.
`test/demo.py` makes the pictures above again.

`test/voice.py` tries the mic with a pretend microphone, `test/send.py` tries bad connections, `test/reply.py` tries replies, and
`test/home.py` and `test/fit.py` check the home page: its three views, and that it never scrolls up and down. `test/look.py` checks that dark text can be read,
that nothing big is bright in dark mode, and that every corner is one of four sizes. `test/top.py` checks that the three views start at the same line, and
`test/numbers.py` that every number is what its list holds. `test/files_api.py` checks what files the board takes and gives back, `test/files.py` tries them in a browser, and
`test/files_whole.py` sends one all the way to a stand-in assistant. `test/repeat.py` checks that a question sent twice over a bad connection keeps
its answer, and `test/lanes.py` that Everything opens on a list with something in it, and
`test/steady.py` that the assistant never looks closed. `test/checks_page.py` tries the Checks page.
`test/toast.py` checks that nothing on the page moves for the note with Undo, and that it stays away once put away.
`test/reads.py` counts the rows each page reads from storage (start its board with `--var COUNT_READS:1`): the free plan stops at 5 million a day.
`test/keys.py` tries every key and what must never be pressed by one, and `test/pick.py` the list of projects by
keyboard, by tap and without scripts.
They all need an
empty board and run like `test/swipe.py`.

## Remove it

`python3 setup.py --uninstall` takes it out of Claude on your laptop. It prints how to delete the page too.
