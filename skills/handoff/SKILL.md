---
name: handoff
description: Use when you are about to report finished, partly finished or blocked work to the root.
---
# Handoff

One file, one message, then wait.

1. **Commit.** `git status --short` is empty, or every leftover file is listed below with the reason it is left.
2. **Write the handoff** where the project's rules say handoffs go. If they say nothing, write `handoff-<your branch>.md` at the top of your folder, leave it uncommitted and name it in your message, so the root decides where it is kept.
3. **Send it:** `hc send <root> "handoff: <done | partly done | blocked>. <branch> at <full commit>. Details: <absolute path>"`.
4. **Wait.** Do not close your terminal or start anything else. If hc refused the message, keep it for them as your rules say (`report`), and wait all the same.

## What the file says

- **Result:** done, partly done or blocked, in one line. Stopping at a hold your task set is `partly done`: say what is ready and what is still held, and for which release.
- **In plain words:** one or two sentences the root can pass on to the person: what they can now do or see, how far it has got (`partial`, `branch`, `integrated`, `built` or `live`), and what you need from them. Then **one** full command or **one** full path that shows it, and not a list: the command copied from a run that worked from a fresh shell, in the setting you recommend, with its keys, or the path, absolute. The root needs it for `ready` and `decide`. Then the word you suggest for the root's `tell`: `decide`, `ready`, `issue`, `blocked` (only the person can unblock it) or `history` (routine: a review, a check, a viewer entry). The root decides. A routine job is handed off as fully as any other.
- **Commit:** your branch, the full commit to review, and the commit you started from.
- **Changed:** each file or area, one line each.
- **Checks run:** the command and what it printed, as you saw it. Then the checks you did not run, and why.
- **Evidence:** each picture, log or measurement by path, with what it shows. For anything that is seen, follow the rendered-review skill; what was not rendered or not looked at is listed as visually unverified.
- **For the person to try,** if they will try it, in four short numbered sections: **Know** (what changed, what is safe to assume), **Play/test** (that command or path, where to go, what to try, what success feels like), **Decide** (each open decision with your recommendation), **Pending/excluded** (what is not in, what waits).
- **Built on:** or "nothing from another job". Each decision and released source your work was made from, with its number or its version and commit. Name anything you made before the release, and anything now stale because the source has changed.
- **Published for other jobs:** or "none". If another job builds on your result: the specification's path, version and commit, the evidence that shows it works, what in it is not validated, and what changed since the last version. The root releases it after review; do not tell the other worker yourself.
- **Downstream:** first every artifact you made or changed, by path, trials and drafts included, and which table you checked (its path and commit), or `no table found`. Then "none listed", or for each artifact that the project's context index lists consumers for: its commit, each consumer, and that consumer's status (`not started`, `done in this job` only if its paths were in your scope, or `not needed` and why). You report it. The root schedules it. Never edit a consumer outside your scope to bring it up to date.
- **Blocked on the way:** or "none". Each thing that stopped this job (a permission question, a refusal, a missing tool, a first message that did not arrive): what it was, how it was settled and who settled it, or that it is still open. If it would stop the next job too, make it a proposed lesson.
- **Kept apart:** what was measured, the known gaps, and what is your own judgement.
- **Left behind:** uncommitted files and anything still running. There should be nothing running.
- **Lessons used:** or "none applied". Of the lessons you were given to read: each one that changed what you did, by its number (`engineering-14`, the first words of its line), and each one that was wrong, out of date or in your way, with what happened. This is how a lesson earns its place or loses it, so do not list one out of politeness.
- **Proposed lessons:** or "none". One line each: the rule, the scope it belongs to (`all`, `art`, `vehicle-art`, `audio`, `track`, `game-design`, `engineering`, `release` or a new one), and the evidence (commit, picture or log path). Do not edit the lesson files yourself: the root reviews a proposal before it is kept.
