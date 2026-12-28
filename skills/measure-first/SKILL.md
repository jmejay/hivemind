---
name: measure-first
description: Use when changing physics, AI, performance, generation, tuning or anything else that is judged by numbers, and when you publish numbers another job will build on.
---
# Measure first

1. **Baseline before you change anything,** on the commit you started from. Record the exact command, scenario, seed, build settings and what else the machine was doing.
2. **Make it repeatable:** fixed seed, fixed step, no window, a scratch home folder. Run it more than once and note the spread.
3. **One change at a time.** Keep a table: change, before, after, unit, runs, spread.
4. **Measure the worst case** people will meet, not the empty scene.
5. **A difference smaller than the spread is no result.** Say so.
6. **Keep the raw output** where the project keeps evidence, and give the paths in your handoff.
7. **Publish a version when another job builds on your result.** One specification file: its version, the decision it carries out, the commit, the values measured on the running result, not the settings you meant, the paths of the raw output, and what is not validated. Build it only once that decision is made. The root releases it. Any later change is a new version that says what changed: never edit a released one in place.
8. **Measuring something made from another job's result?** Use the released version, and write its version and commit beside your figures.
9. **Keep three things apart:** what was measured, what was not, and your own judgement. How it feels is the person's to judge.
