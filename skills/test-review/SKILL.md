---
name: test-review
description: Use when checking whether the tests that come with a change would catch that change being wrong.
---
# Test review

Passing tests show the tests pass. This checks that they could fail.

1. **Work in a scratch copy:** a throwaway worktree at the commit under review. Nothing you edit there is committed or kept.
2. **Write down the claim** in one line, and what would have to be true for it to hold, before you read the change.
3. **Run the tests as given,** on the commit under review. Record the command and what it printed. If they do not pass here, stop and report that.
4. **Run the new tests on the starting commit.** Tests added for a fix or a feature should fail there. One that already passes does not test this change.
5. **Break the change on purpose,** one way at a time: undo the main line, flip a condition, return early, change a number at its edge. Run the tests after each. Write down each break and whether a test caught it.
6. **Read what each test checks.** A test that only checks the code ran, repeats the code's own logic, or compares against a value copied from the output, is listed as weak, with the reason.
7. **Check the evidence files.** List every test, baseline, reference or recorded answer this change edited, skipped, loosened or deleted, and what each used to check.
8. **Name what is not tested,** most important first: parts of the claim, edges, failure paths, the worst case.
9. **Give one of three results:** `tests hold` (every break was caught and nothing important is untested), `tests are weak` (list what slipped through) or `could not review` (and why). Put the evidence beside it.

This does not say the change is right. It says whether its tests would notice if it were wrong.
