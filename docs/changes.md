# What's new

## 1.2.0, 30 Dec 2026: updates

When a newer version is out, Tasks says so in its top row. Its page shows what is new, with one Update button and Not now.
It never installs by itself. If a step or the last check fails, the version you had comes back.

- **Get it** (older copies, once by hand): `cd ~/tasks-board && git pull && python3 setup.py`. On your own server also `bin/server update`.
- **What looking sends:** nothing about you or your board. Once a day your laptop asks the repository you cloned for its tags (`git ls-remote`).
- **Turn it off:** add `"updates": false` to `~/.config/review-board/config.json` and run `python3 setup.py`.
- **No button?** It needs Chat started by `setup.py` and a copy without changes of your own. The page then shows the line to type.
  On your own server it also needs `sudo` without a password.

## 1.1.0, 30 Dec 2026: Auto learning

Tell the Chat assistant "always" or "never", or correct it twice, and it keeps a short rule about tone, length, look or order of work.
You see "Noted" under the reply, with Undo. All rules are on one page, the last row of Tasks, where you can change, add or delete them.

<img src="learned.png" width="320" alt="The Auto learning page: one rule to keep or not, three learned rules with the words they came from, and one written by hand">

*Made-up rules.*

- **Get it:** `cd ~/tasks-board && git pull && python3 setup.py`. On your own server: `git pull && bin/server update`, then `python3 setup.py` so the
  Chat assistant restarts.
- **Turn it off:** add `"learn": false` to `~/.config/review-board/config.json` and run `python3 setup.py`.
- **Where the rules are:** in `~/.config/review-board/learned.json` on your laptop (the version before it in `learned.before.json`), and a copy on
  your own board, with the list lines of your `assistant.md`. Code never writes `assistant.md`.

A rule is kept only when the words it came from are in what you typed. From a spoken message it waits for your Keep. Code refuses rules
that mention things like pushes, deploys, mail, deletes, permissions, keys or limits, in English words, and it refuses some harmless ones too.
`python3 agent/learn.py --count` shows how often you had to correct it twice, per 100 typed messages, week by week.

## 1.0.0, 30 Dec 2026

Reply lists with one reminder a working day, days off, a page for code reviews, and a Chat assistant that writes shorter.

[Back to the README](../README.md)
