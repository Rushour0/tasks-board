# Everything it can do

- **Stay up to date without a press.** A new version goes in by itself at a quiet moment, a day after it comes out, and the old one
  comes back if it does not start (with Chat on). One switch on the Version page turns it off.
- **Stop checking on Claude.** Your phone buzzes when a session needs you, and tapping the popup opens that question.
- **Not now? Pick a time.** "Remind me later" puts a question away and brings it back with a popup.
- **Review code from your phone.** A code review a session writes gets its own page: the verdict, the comments worst first, the
  code folded. Change a comment or leave it out, tap the button and type yes to the exact words. The session posts what you saw. A switch also has it noted on the
  ticket, if the review names one.
- **See a mail or message as it will look.** A mail, Slack message, GitHub or Jira comment that waits for your yes is shown
  whole, with every address and attachment. Tap a line to change it yourself, or write what to change. Changes are marked and can be
  undone. Only a typed "yes" to what is on the screen sends it, and the session sends that copy, not its own.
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
- **See everything in one place.** Tasks shows what needs you, what's being worked on, what's waiting, what's done and the open
  sessions, for all your projects.
- **Columns or list.** Two buttons at the top of Tasks switch between them, and each device keeps its own choice. Columns is the start:
  four side by side on a laptop, one at a time on a phone with a swipe between them. The list is one line for each task. Home, Tasks and Chat are in a bar at the bottom of a phone, at the
  same place on every page. On a laptop they are at the top, and every page but the columns of Tasks keeps to one column under them.
- **Find a task.** Find, at the top right of Home, Tasks and Chat, searches titles, summaries, texts and projects while you type,
  finished tasks too. Open ones come first.
- **See what you say yes to.** In Chat, See task (or See mail) by the yes box opens the task over the chat, with its own box for
  the typed yes. After it comes the next one that waits.
- **Know your yes arrived.** It reaches the session that asked, once. If nobody takes it in 3 minutes, the task and its row say so.
- **Answer without leaving the list.** A tap on a card or row opens the task over Tasks, on a laptop beside it. What waits for a typed yes
  can only be opened from there.
- **Compare before you choose.** When a question shows how something looks now and how it could look, the two
  pictures stand side by side. Tap one to see it full screen.
- **Start with what you have open.** A new board's first page lists the Claude work on your laptop, the open sessions ticked. One
  press puts them on the board and asks each where it stands. "Find my work" at the bottom of Tasks opens it again.
- **Four short questions, then it learns.** After the first page, Chat asks what goes first, how to write, when to go ahead and what
  to make next, each with buttons and a Skip. In the first two weeks it may ask one more such question a day.
- **Good habits from the first day.** Ten defaults, such as short answers and "look before you say it is live". The Auto learning
  page lists them under "Good defaults", each with a switch. What you teach wins over them.
- **Mail drafts read like a person wrote them.** A Gmail draft, or a mail put on the board, is checked for a greeting, a closing,
  length and chatty or machine words. It is never run on a send.
- **Tap a choice.** When a reply ends in a choice, Chat shows it as buttons.
- **Start work from anywhere.** Type in Chat and Claude on your laptop picks it up. A tapped answer starts the work too, even when
  the session that asked has ended. Setup turns this on; `python3 setup.py --chat no` turns it off.
- **Say it.** Tap the mic on the empty home page, in Chat or under a question and talk, also about several things at once. You see the words, can change
  them, and send them with one tap. Chat has to be on for Claude to pick them up.
- **Show it.** Send pictures, videos, PDFs and text files in Chat or with an answer, 25 MB each at most. Claude on your laptop gets them.
- **Send and carry on.** Your message shows the moment you send it. If the connection drops, it stays there with one tap to try again.
- **Do this first.** Once there is something to send, a second button next to Send puts it ahead of what is waiting. On a computer,
  Cmd+Shift+Enter or Ctrl+Shift+Enter. An open task you sent earlier has the same button on its page. It never stops what is running,
  and it is no yes to anything.
- **Reply to one message.** Swipe a message in Chat to the right. On a computer, double-click it or press the up arrow in the empty box.
- **Use the keyboard.** 1 to 6 answer a question, the arrows move, / goes to the text box, v starts and stops the voice, u adds a file, f finds a task, h, t (or e) and c open Home,
  Tasks and Chat. Enter sends, also in the box under a question, and Shift+Enter is a new line. With a mouse, each button shows its key in small
  quiet letters, and ? lists them all.
- **Follow what you asked for.** It is on top of Tasks with a line on where each one stands. Each task that waits says why, and the
  assistant asks quiet sessions for news (with Chat on).
- **Know what is running.** When nothing needs you, the home page shows what each session is doing and what finished. Swipe for one
  project at a time, or for every session with its latest note. At the bottom of Tasks is a list of the open Claude sessions on your laptop (with Chat on).
- **See your own week.** The last row of Tasks opens Your numbers: questions answered, how fast, how often you took the
  suggestion and tasks finished, to share as a picture. What the board sends its developer, and how to turn that off, is in the
  [guide](guide.md#totals-for-the-developer).
- **Know that your loops still run.** A row of Tasks says your checks are on time, or which one stopped, and from its page you run, pause or fix one (with Chat on). Say in your
  own words what one should look for, or make a new one: "Every morning, look for mails from Mia". Undo takes it back.
- **Hear it without asking.** A stuck check, or a rule the assistant just made, comes to Home as a card with its buttons. Put it away and it stays away on every device.
- **See how much Claude usage is left.** Home, Tasks and Chat show it at the top for each account. Tap it for every limit and when it is full again (with Chat on).

[Back to the README](../README.md)
