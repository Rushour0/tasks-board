---
name: look-again
description: Use to review a change before it is committed, merged or released, your own or somebody else's. Finds what breaks, not matters of taste.
---

# Look again

Read the request first, then the change, then the code around it.

Ask in this order:
1. **Does it do what was asked?** All of it, and nothing else?
2. **What breaks it?** Empty, very long, twice at once, no network, wrong rights, midnight and other time zones, old data.
3. **Can it hurt?** Keys or private data in code or logs, input that is trusted, something deleted that cannot come back.
4. **Is it proven?** Would the test fail without the change?
5. **Will the next person understand it?** Names, needless parts, a second way to do what exists.

For each finding: the place, what happens with which input, how bad it is, and the smallest fix. Try to disprove it before you write
it down. Leave out what you only suspect, or say that you do.

No finding is a good result too. Then say what you looked at and what you did not.
