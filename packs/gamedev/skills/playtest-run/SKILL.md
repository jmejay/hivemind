---
name: playtest-run
description: Use when playing the game without the person: a scripted or recorded run, reproducing a report, or checking that an earlier run still plays the same.
---
# Playtest run

A run someone else can repeat, and a report that says what happened.

1. **Fix what you are testing:** the commit, how it was built, the settings, and a scratch home folder so no earlier save or setting takes part. Stay inside your permissions: run without a window unless your task allows one.
2. **Make the run repeatable:** a fixed seed and a fixed step where the game has them, and the input kept as a file (a script, or a recording the game can play back). Keep that file with the evidence.
3. **Run it twice before trusting it.** If two runs of the same input differ, say so first: that is a finding of its own, and nothing after it is a clean comparison.
4. **Record what a person would notice:** where the player got to, how long it took, what was on screen at the moments that matter, what was heard if you can capture it, and every error or warning in the log.
5. **Checking against an earlier run?** Use the same input on both commits and put the two results side by side: positions, times, scores, pictures from the same moment. Give the difference as a number where there is one.
6. **A fault gets its shortest steps:** cut the input down until it still fails, and keep that file. Write the steps so the person can do them by hand.
7. **Write the items for the list** in the project's four sections (Know, Play/test, Decide, Pending/excluded). Under Play/test, say where to go, what to try and what to look for. Never write the person's answer for them.
8. **Keep three things apart:** what the run showed, what it did not reach, and your own judgement.
9. **Blocked means untested.** If the game will not start, the input will not play or the result cannot be seen, report it as untested, with the reason. Never call it passed.

How it feels to play is the person's to judge. This is so that what they try already runs.
