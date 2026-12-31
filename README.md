# Task board for Claude Code

**Answer Claude Code from your phone. One tap per question.**

<img src="docs/demo.gif" width="480" alt="A question from Claude arrives on the phone, one tap answers it, and the work carries on">

## Get it

- **You need** a Mac or Linux laptop with [Claude Code](https://code.claude.com), Node 22.19 or newer and Python 3.9 or newer.
- **It's free** on your own [Cloudflare](https://dash.cloudflare.com/sign-up) account. [Your own server](docs/guide.md#your-own-server) works too.
- **It takes a few minutes.** Paste the text below, answer four questions, scan a code with your phone.

Open Claude Code in any folder and paste this:

```text
Set up my own task board from https://github.com/Rushour0/tasks-board

1. Clone it to ~/tasks-board and read README.md, docs/guide.md and setup.py. Tell me in a few plain lines what it changes in my Claude
   settings, which keys it makes and what it puts online.
2. Then ask me these four things at once, and wait for my answers:
   - My first name.
   - Where it runs: Cloudflare (free, suggest this) or a Linux server I already have. Never create or resize a server for me.
   - Chat, yes or no. Suggest yes, and tell me this: "Chat lets your phone start work on this laptop. Whoever has your sign-in link
     can do that too. Turn it off with: python3 setup.py --chat no".
   - The "save usage" rules, yes or no. Tell me what they say.
3. Run it with my answers. It can take a few minutes. If Cloudflare opens in my browser, I sign in myself.
   python3 setup.py --owner "<my name>" --chat <yes or no> --save-usage <yes or no> --where cloudflare
   For my own server, use --where server --ssh <my ssh host>, with --domain <address> if I have one, and let me run it in my own
   terminal: it prints an address where I have to sign in.
4. Tell me to run this in my own terminal and scan the code with my phone, then add the page to my home screen and tap Notify me:
   python3 ~/tasks-board/setup.py --link
   Never open, print or send the files in ~/.config/review-board, and never show my sign-in link.
5. The board's first page asks what I am working on. When I say I have answered it, put one short test question on my board with
   ~/tasks-board/bin/review ask.

If a step fails, show me the error and look in "If something goes wrong" in docs/guide.md. Don't work around it.
```

**Have it already?** Update with `cd ~/tasks-board && git pull && python3 setup.py`.

**New versions go in by themselves** (with Chat on), at a quiet moment, a day after they come out. If one does not start, the old
one comes back. A notice on your board says so first, and the switch is on the Version page. See [Updates](docs/guide.md#updates).

## Or do it yourself

1. Download it to a place where it can stay, and start the setup:

   ```bash
   git clone https://github.com/Rushour0/tasks-board.git ~/tasks-board
   cd ~/tasks-board && python3 setup.py
   ```

2. Answer the questions. Pressing Enter takes the suggested answer. Chat is suggested on: it lets your phone start work on this
   laptop. Whoever has your sign-in link can do that too. Turn it off with: `python3 setup.py --chat no`. On Cloudflare, its sign-in opens in your browser. On your own
   server, the terminal prints an address to open.
3. Scan the code it shows with your phone. Add the page to your home screen, open it from there, then tap **Notify me**.

Your sign-in link is private: anyone who has it can answer as you. To see it again, run `python3 setup.py --link`.

Try it: start a new Claude session and say "ask me something on my task board".

## What the board sends

Totals for the developer: how much you answer and finish, once a day, and which kinds of rules it learned, once a week. Never names,
your words or projects. A notice on the board's Home page says so first, and nothing goes before a day after you saw it.

```json
{"kind": "day", "id": "k3f9x2m7qa4w8e5r", "version": "1.4.0", "day": "2027-01-08",
 "answers": 9, "suggested": 7, "own_words": 1, "changed": 1, "done": 6, "median_minutes": 4, "risk_low": 3, "risk_higher": 1}
```

```json
{"kind": "week", "id": "k3f9x2m7qa4w8e5r", "version": "1.4.0", "week": "2027-W01",
 "rules": 9, "rules_undone": 1, "rules_twice": 2,
 "topics": {"shorter": 4, "plainer": 1, "pictures": 2, "questions": 1, "order": 0, "other": 1}}
```

**Turn it off:** tap **Turn it off** on the notice, use the switch on **Your numbers** (the last row of Tasks), add `"stats": false` to
`~/.config/review-board/config.json` and run `python3 setup.py`, or run the setup with `DO_NOT_TRACK=1`.
[What each number means](docs/guide.md#totals-for-the-developer).

## More

- [Everything it can do](docs/features.md)
- [Guide](docs/guide.md): your own server, settings, limits, fixing problems, removing it
- [Versions and what changed](https://github.com/Rushour0/tasks-board/tags)
