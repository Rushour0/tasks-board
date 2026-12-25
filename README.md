# Task board for Claude Code

One quiet page on your phone where every Claude session on your laptop puts what needs you.
You see one question at a time, with a suggested answer. You tap, and the session carries on.

## Set up (about 10 minutes)

You need a Mac or Linux laptop with [Claude Code](https://code.claude.com), Node 22 or newer and Python 3.9 or newer, and a free
[Cloudflare](https://dash.cloudflare.com/sign-up) account.

1. Download it to a place where it can stay, and start the setup:

   ```bash
   git clone https://github.com/Rushour0/tasks-board.git ~/tasks-board
   cd ~/tasks-board && python3 setup.py
   ```

2. Answer the questions. Pressing Enter takes the suggested answer. Cloudflare's sign-in opens in your browser.
3. Open the sign-in link it prints on your phone, add the page to your home screen, then tap **Notify me**.

Try it: in any Claude session, say "ask me something on my task board".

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

## How it works

| Part | What it does |
|---|---|
| The page (`src`, `public`) | A small Cloudflare Worker with its own storage. Yours alone. |
| `bin/review` | The command sessions use to ask, list, and wait for your answer. It refuses asks with no suggested answer or no research. |
| `hooks/review-link.py` | Stops a session from ending on a question without a link to it. |
| A section in `~/.claude/CLAUDE.md` | Tells every session how to use the board. |
| `agent/` (optional) | An always-on assistant behind the Chat box. It answers, passes messages to running sessions, and starts new ones. |

## Rules it keeps

- Sessions post with one key and you answer with another. A session can never answer for you.
- An answer waits 8 seconds before a session sees it, so a wrong tap can be undone.
- Pushes, deploys, sent mail and deletes still need your yes in chat.
- Never put secrets or customer data on the board. The command blocks common key formats, and nothing catches everything.

## Before you turn on Chat

It lets your phone start work on your laptop, with no one there to approve each step. Anyone with your sign-in link can do the same.
It is off unless you say yes. It works only while the laptop is on and online. On a work laptop, check that your company allows it.

## Change it

- Settings: `~/.config/review-board/config.json`. Run `python3 setup.py` again after a change.
- Your own rules for the Chat assistant: `~/.config/review-board/assistant.md`.
- Keep the laptop awake on battery too, for Chat: add `"awake_on_battery": true` to the settings and run the setup again. It uses more
  battery, and closing the lid still puts the laptop to sleep.
- A second Claude account for some folders: add `"accounts": {"~/work": "~/.claude-work"}` to the settings. The setup writes its
  rules only for the usual account, so run it once more with `CLAUDE_CONFIG_DIR=~/.claude-work`.
- Lost or shared your sign-in link? Delete `~/.config/review-board/view.key` and run the setup again. Every device is signed out.

## Limits

- Cloudflare's free plan has a daily storage limit shared by everything on your account. When it runs out, the page says when it is back.
- iPhone shows notifications only after you add the page to your home screen.

## Test a change

Run `npm install` once. Then `npx wrangler dev --port 8799` in one terminal, then `python3 test/e2e.py` and
`uv run --with playwright==1.58.0 python test/swipe.py` in another.

## Remove it

`python3 setup.py --uninstall` takes it out of Claude on your laptop. It prints how to delete the page too.
