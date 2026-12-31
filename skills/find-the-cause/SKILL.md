---
name: find-the-cause
description: Use when something is broken, a test fails, or a result is odd, before changing any code. Prove the cause first, then fix it once.
---

# Find the cause

A fix without a proven cause is a guess. Guesses pile up and hide the fault.

1. **Make it happen.** Find the smallest way to see the fault every time. Read the whole error, not only its last line.
2. **Look at what changed:** the last commits, settings, versions, data.
3. **Follow the wrong value back** to the first place where it is wrong. The place that crashes is often not the place that is broken.
4. **Say the cause in one sentence** that explains everything you saw. If it leaves something unexplained, it is not the cause yet.
5. **Prove it.** Change one thing. The fault must go and come back with it.
6. **Write a test that fails**, then fix the cause, then see the test pass. Run the tests around it too.
7. **Look for brothers:** the same mistake elsewhere.

After two fixes that did not work, stop. Write down what you believed and which belief was never checked. Check that one.

Report: the cause, the fix, how it was proven, and what you did not check.
