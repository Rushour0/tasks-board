---
name: check-before-done
description: Use before saying that work is done, fixed, passing or live, before a commit, and when a helper says it is finished. Run the real check and look at the real result.
---

# Check before done

"Done" is a claim about now. Only something you just ran or saw can carry it.

1. **Find the project's own checks:** the build, the types, the tests. Look in its README and its scripts.
2. **Run them on the final state**, after the last edit. Read the count of passes and failures, not only the last line.
3. **Use the thing.** Open the page at phone and computer size, call the command, send the request. A passing test is no look.
4. **Read your own change** from top to bottom. Take out what is not needed for the request.
5. **A failure:** did it fail before your change too? Try it on the old state before you say so.
6. **A helper's report is a claim.** Read its change and run the check yourself.
7. **After a release** look at the live page or service, not at the message of the upload.

Never make a test weaker so that it passes. If a test is wrong, say why and what you changed.

Report in three lines: what works now, what you ran with its numbers, what you did not check.
