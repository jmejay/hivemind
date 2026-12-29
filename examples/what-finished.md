# "What finished since I was away?" (a worked example)

How a root answers from the run logs, by section 7.9 of the guide (`agent.md`). The person left on the evening of 27 December and comes back the next day. The root's conversation was compacted overnight, so it knows only what is written down. The project and its jobs are made up.

## 1. The logs

`docs/runs/worker-log-2026-12-27.md`:

```text
J3 handoff · partly done · commit 1a2b3c4 · front lamps only
J3 r1 result · stage: partial (front lamps on j3-nettle-lamps at 1a2b3c4, rear lamps not started) · what: the Nettle's front lamps match the sheet · see: docs/pictures/nettle/compare_4.png · needs you: nothing · next: the rear lamps
J3 r1 reported · 27 Dec 18:05
J5 handoff · commit 5e6f7a8 · docs/research/music.md
J5 closed · t4f removed · branch kept
```

`docs/runs/worker-log-2026-12-28.md`:

```text
J3 handoff · commit 9f8e7d6 · compare_5.png opened by root
J3 r2 result · stage: branch (j3-nettle-lamps at 9f8e7d6, not merged) · what: the rear lamps match the sheet, in rain too · see: /path/to/worktrees/j3-nettle-lamps/docs/pictures/nettle/compare_5.png · needs you: P4, drive the forest stage in rain · next: join it to main once P4 is a yes
J3 closed · t4d removed · branch kept
J8 handoff · commit 7c6b5a4 · full tests pass on main
J8 r1 result · stage: integrated (main at 7c6b5a4, not built) · what: the pause menu works with a gamepad · see: docs/pictures/menu/pause_2.png · needs you: nothing · next: a local build to try it in
J8 closed · t4h removed
```

## 2. What is missing

The command in section 7.9 of the guide prints:

```text
NO RESULT docs/runs/worker-log-2026-12-27.md: J5 handoff · commit 5e6f7a8 · docs/research/music.md
PENDING docs/runs/worker-log-2026-12-28.md: J3 r2 result · stage: branch (j3-nettle-lamps at 9f8e7d6, not merged) · what: the rear lamps match the sheet, in rain too · see: /path/to/worktrees/j3-nettle-lamps/docs/pictures/nettle/compare_5.png · needs you: P4, drive the forest stage in rain · next: join it to main once P4 is a yes
PENDING docs/runs/worker-log-2026-12-28.md: J8 r1 result · stage: integrated (main at 7c6b5a4, not built) · what: the pause menu works with a gamepad · see: docs/pictures/menu/pause_2.png · needs you: nothing · next: a local build to try it in
UNREAD docs/runs/worker-log-2026-12-27.md: J3 r1 result · stage: partial (front lamps on j3-nettle-lamps at 1a2b3c4, rear lamps not started) · what: the Nettle's front lamps match the sheet · see: docs/pictures/nettle/compare_4.png · needs you: nothing · next: the rear lamps
```

J3 r1 was posted on the 27th, but the person has not said it is read, so it gets one short line and not the whole item. J5 was closed and never written up, so the root opens its commit and its document, and adds the line that was dropped.

`docs/runs/worker-log-2026-12-28.md`:

```text
J5 r1 result · stage: branch (j5-music at 5e6f7a8, research only) · what: three free menu tracks found, with their licences read · see: /path/to/worktrees/j5-music/docs/research/music.md · needs you: D6, which track · next: put the chosen one in on a branch
```

## 3. The message to the person

> Three things finished that I had not told you about.
>
> 1. **Rear lamps (J3 r2): on a branch, not merged.** They now match the sheet, in rain too: `/path/to/worktrees/j3-nettle-lamps/docs/pictures/nettle/compare_5.png`. To try: the forest stage in rain (P4). I suggest joining it to main once you are happy.
> 2. **Menu music (J5 r1): research, nothing in the game yet.** Three free tracks with their licences read: `/path/to/worktrees/j5-music/docs/research/music.md`. It finished on 27 December and I missed it then. You need to pick one (D6). I recommend the second.
> 3. **Pause menu (J8 r1): on main, not built.** It works with a gamepad: `docs/pictures/menu/pause_2.png`. Next I suggest a local build so you can try it.
>
> **Still open:** P4 (lamps in rain), D6 (which track), D2 (the name of the second stage, asked on 26 December).
>
> **Unread:** J3 r1, the front lamps, 27 December, `docs/runs/worker-log-2026-12-27.md`. Say "read" with the ID, or talk it through with me, and it leaves this list.

## 4. After it is posted

Only now, `docs/runs/worker-log-2026-12-28.md`:

```text
J3 r2 reported · 28 Dec 09:12
J5 r1 reported · 28 Dec 09:12
J8 r1 reported · 28 Dec 09:12
```

Nothing is pending any more. All four results are now unread.

## 5. The person answers: "read J3, J5"

`docs/runs/worker-log-2026-12-28.md`:

```text
J3 r2 read · "read J3, J5" (the person, 28 Dec 09:20)
J5 r1 read · "read J3, J5" (the person, 28 Dec 09:20)
```

> Marked read: J3 r2 (rear lamps) and J5 r1 (menu music). **Unread:** J3 r1 (front lamps, 27 December) and J8 r1 (pause menu). **Still open:** P4, D6 and D2.

"J3" alone meant the latest result shown, r2, so r1 stays on the list. D6 is still open too: the person has read about the tracks and has not picked one.

## 6. The next day, with cards

The lines above name no card, so each job is one by itself. From 29 December the root names the subject of each job (section 7.9 of the guide, "Cards"). It gives the lamps job a card too, by adding a line, and four jobs finish. Today's log, `worker-log-2026-12-29.md`:

```text
J3 subject · Nettle
J9 r1 result · stage: branch (blind look, no files) · what: two strangers saw no fault in the rear lamps · see: docs/pictures/nettle/blind_5.md · needs you: nothing · next: nothing · subject: Nettle · tell: history
J10 r1 result · stage: integrated (main at 3e2d1c0) · what: the model viewer lists the new lamps · see: tools/model-viewer/ · needs you: nothing · next: nothing · subject: Nettle · tell: history
J11 r1 result · stage: built (local candidate from 3e2d1c0) · what: the Nettle can be driven in rain with its new lamps · see: /path/to/project/build/nettle-rain · needs you: P4, drive the forest stage in rain · next: keep the lamps if P4 is a yes · subject: Nettle · tell: ready
J12 r1 result · stage: partial (licence check on j12-licences at 8a9b0c1) · what: one of the three menu tracks may not be used in a game · see: docs/licences/menu.md · needs you: nothing · next: D6 is now between two tracks · subject: Music · tell: issue
```

The command prints four lines, and nothing of J9 and J10:

```text
PENDING docs/runs/worker-log-2026-12-29.md: J11 r1 result · stage: built (local candidate from 3e2d1c0) · what: the Nettle can be driven in rain with its new lamps · see: /path/to/project/build/nettle-rain · needs you: P4, drive the forest stage in rain · next: keep the lamps if P4 is a yes · subject: Nettle · tell: ready  [Nettle, ready]
PENDING docs/runs/worker-log-2026-12-29.md: J12 r1 result · stage: partial (licence check on j12-licences at 8a9b0c1) · what: one of the three menu tracks may not be used in a game · see: docs/licences/menu.md · needs you: nothing · next: D6 is now between two tracks · subject: Music · tell: issue  [Music, issue]
UNREAD docs/runs/worker-log-2026-12-27.md: J3 r1 result · stage: partial (front lamps on j3-nettle-lamps at 1a2b3c4, rear lamps not started) · what: the Nettle's front lamps match the sheet · see: docs/pictures/nettle/compare_4.png · needs you: nothing · next: the rear lamps  [Nettle]
UNREAD docs/runs/worker-log-2026-12-28.md: J8 r1 result · stage: integrated (main at 7c6b5a4, not built) · what: the pause menu works with a gamepad · see: docs/pictures/menu/pause_2.png · needs you: nothing · next: a local build to try it in
```

Four jobs finished, and the person gets two items:

> 1. **Music: one of the three tracks is out (J12 r1).** Its licence does not allow use in a game: `docs/licences/menu.md`. D6 is now between the other two. I still recommend the second.
> 2. **Nettle: ready to drive in rain (J11 r1).** A local build with the new lamps: `/path/to/project/build/nettle-rain`. To try: the forest stage in rain (P4).
>
> **Still open:** P4, D6, D2. **Unread:** Nettle (J3 r1, 27 December) and J8 r1 (pause menu, 28 December).

The person answers: "read Nettle. I like them, keep them." Those are two things, and the root writes both:

```text
J11 r1 reported · 29 Dec 10:02
J12 r1 reported · 29 Dec 10:02
J3 r1 read · "read Nettle" (the person, 29 Dec 10:15)
J11 r1 read · "read Nettle" (the person, 29 Dec 10:15)
J11 r1 decision · "I like them, keep them" (the person, 29 Dec 10:15)
```

P4 is closed by the last line, not by the two before it. Music is still unread, and D6 is still open. J9 and J10 were never mentioned, and are in the Nettle's history for whoever looks.

## 7. They talk about one, and nobody says "read"

A little later the person asks how the pause menu was tried (J8 r1), hears the answer, and says: "good, that is all I need, the build can wait." That is a discussion of a posted result that asks nothing, so the root closes it at once:

```sh
coordinator discussed J8 r1 "good, that is all I need, the build can wait"
```

> Closed: J8 r1, discussed

The log now has `J8 r1 tell · history · discussed · "good, that is all I need, the build can wait" (the person, 29 Dec 10:30)`, and no `read` line, because they did not say so. J12 r1 was not talked about, so it stays unread. D6 is still open: only their choice closes that.
