# Planned jobs, what can start, and a version

A list of work can go in the job store before anybody works on it. Three things come with that: a job is written down
**before it starts**, `coordinator ready` says **what can start now**, and **a larger job**, such as a version, holds others.
The coordinator runs these commands. `coordinator` stands for the helper's full path. The game here is made up.

## The list goes in

```sh
coordinator job plan J20 --larger --subject 1.4.2
coordinator job plan J21 --in J20 --subject Moth --what "the lamps are warm" --scope art/lamps/ --needs D5
coordinator job plan J22 --in J20 --subject Harbour --what "fog over the water" --scope game/fog/
coordinator job plan J23 --in J20 --subject Harbour --what "the boats use the fog" --scope game/boats/ --needs J22
coordinator job plan J24 --in J20 --subject 1.4.2 --what "the notes and the build" --scope docs/notes/ --needs J21 J22 J23
```

Each writes its line in the run log too: `J21 planned · Moth · the lamps are warm · scope art/lamps/ · needs D5 · part of J20`.

## What can start now?

```sh
coordinator ready
```

```text
J22 · Harbour · can start · fog over the water · scope game/fog/
J21 · Moth · waits for D5
J23 · Harbour · waits for J22
J24 · 1.4.2 · waits for J21, J22, J23
1 can start, 3 wait. Nothing was started.
An empty place goes to the first of these that is authorised: J22.
```

## One starts

Start its worker as always. Then open the job. Its paths, its needs and its subject are in the plan, so they are not typed again:

```sh
coordinator job open J22 --role gameplay-engineer --name j22-fog --worktree /path/to/worktrees/j22-fog --branch j22-fog --base 1a2b3c4
coordinator board
```

```text
J20 · 1.4.2 · 0 of 4 done
  J21 · Moth · planned · waits for D5
  J22 · Harbour · gameplay-engineer · j22-fog (working) · 0 min · scope game/fog/
  J23 · Harbour · planned · waits for J22
  J24 · 1.4.2 · planned · waits for J21, J22, J23
1 open, 3 planned, 0 closed, 0 dropped. One job in full: coordinator job show J3
```

When J22 is closed and the root has written the person's answer to D5 in the log, `coordinator ready` has J21 and J23 at the top.

## The plan changes

```sh
coordinator job plan J24 --change --needs J21 J22
coordinator job close J23 --dropped "the boats stay as they are"
```

What is given takes the place of what was there, and the rest stays. `--needs` without a number takes them all away, and `--in none` takes
a job out of its larger one. `--change --in J20` also works for a job that runs or is done.

## The rules

- **A planned job is not at work.** It has no worker, no worktree and no scope guard, and it owns no path. Two plans may name the same one:
  `ready` then says `not beside J9`, because only one of them can start.
- **A need is done** when its job is closed, when its larger job is finished, or when the log has the person's own answer to the decision or
  playtest. It is the rule that a `released` line goes by: one that is put off, open again or answered without their words still holds.
- **The order of the list is priority, and no more.** By number, unless the person names another order. A job that cannot start holds up nobody
  behind it, so `--needs` is for what a job is really built from, never for what should come first.
- **A provisional job** went ahead of an answer while the person was away (the `away` skill). Closed or not, it does not count as done until
  they have answered and `job keep` says that it is what they chose. `ready` then says `waits for J9 (provisional on D5)`.
- **A job that was given up never counts as done** for a job that needs it. `ready` says so. Change the plan of the one that waits.
- **A path that a running job owns** holds a planned job too: `waits for J3, which runs and owns game/menu/`.
- **`ready` goes by the record and no more.** It does not know the weekly usage or what the person authorised, and it starts nothing. To dispatch
  only the free part of a job that still waits, open it all the same, with its `waits for` line (`routing.md`, section 6).
- **A larger job has no worker, paths or needs,** and goes in no other. It is finished, and off the board, when every job in it is closed. Those
  given up are not counted. Put another job in it, and it is unfinished again.
- **What cannot be read is said.** With a broken record or no readable log, `ready` and the board name it first, and nothing counts as done because of it.
