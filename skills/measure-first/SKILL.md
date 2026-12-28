---
name: measure-first
description: Use when changing physics, AI, performance, generation, tuning or anything else that is judged by numbers.
---
# Measure first

1. **Baseline before you change anything,** on the commit you started from. Record the exact command, scenario, seed, build settings and what else the machine was doing.
2. **Make it repeatable:** fixed seed, fixed step, no window, a scratch home folder. Run it more than once and note the spread.
3. **One change at a time.** Keep a table: change, before, after, unit, runs, spread.
4. **Measure the worst case** people will meet, not the empty scene.
5. **A difference smaller than the spread is no result.** Say so.
6. **Keep the raw output** where the project keeps evidence, and give the paths in your handoff.
7. **Keep three things apart:** what was measured, what was not, and your own judgement. How it feels is the person's to judge.
