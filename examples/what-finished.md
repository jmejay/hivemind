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
J3 r2 result · stage: branch (j3-nettle-lamps at 9f8e7d6, not merged) · what: the rear lamps match the sheet, in rain too · see: docs/pictures/nettle/compare_5.png · needs you: P4, drive the forest stage in rain · next: join it to main once P4 is a yes
J3 closed · t4d removed · branch kept
J8 handoff · commit 7c6b5a4 · full tests pass on main
J8 r1 result · stage: integrated (main at 7c6b5a4, not built) · what: the pause menu works with a gamepad · see: docs/pictures/menu/pause_2.png · needs you: nothing · next: a local build to try it in
J8 closed · t4h removed
```

## 2. What is missing

The command in section 7.9 of the guide prints:

```text
NO RESULT docs/runs/worker-log-2026-12-27.md: J5 handoff · commit 5e6f7a8 · docs/research/music.md
PENDING docs/runs/worker-log-2026-12-28.md: J3 r2 result · stage: branch (j3-nettle-lamps at 9f8e7d6, not merged) · what: the rear lamps match the sheet, in rain too · see: docs/pictures/nettle/compare_5.png · needs you: P4, drive the forest stage in rain · next: join it to main once P4 is a yes
PENDING docs/runs/worker-log-2026-12-28.md: J8 r1 result · stage: integrated (main at 7c6b5a4, not built) · what: the pause menu works with a gamepad · see: docs/pictures/menu/pause_2.png · needs you: nothing · next: a local build to try it in
UNREAD docs/runs/worker-log-2026-12-27.md: J3 r1 result · stage: partial (front lamps on j3-nettle-lamps at 1a2b3c4, rear lamps not started) · what: the Nettle's front lamps match the sheet · see: docs/pictures/nettle/compare_4.png · needs you: nothing · next: the rear lamps
```

J3 r1 was posted on the 27th, but the person has not said it is read, so it gets one short line and not the whole item. J5 was closed and never written up, so the root opens its commit and its document, and adds the line that was dropped.

`docs/runs/worker-log-2026-12-28.md`:

```text
J5 r1 result · stage: branch (j5-music at 5e6f7a8, research only) · what: three free menu tracks found, with their licences read · see: docs/research/music.md · needs you: D6, which track · next: put the chosen one in on a branch
```

## 3. The message to the person

> Three things finished that I had not told you about.
>
> 1. **Rear lamps (J3 r2): on a branch, not merged.** They now match the sheet, in rain too: `docs/pictures/nettle/compare_5.png`. To try: the forest stage in rain (P4). I suggest joining it to main once you are happy.
> 2. **Menu music (J5 r1): research, nothing in the game yet.** Three free tracks with their licences read: `docs/research/music.md`. It finished on 27 December and I missed it then. You need to pick one (D6). I recommend the second.
> 3. **Pause menu (J8 r1): on main, not built.** It works with a gamepad: `docs/pictures/menu/pause_2.png`. Next I suggest a local build so you can try it.
>
> **Still open:** P4 (lamps in rain), D6 (which track), D2 (the name of the second stage, asked on 26 December).
>
> **Unread:** J3 r1, the front lamps, 27 December, `docs/runs/worker-log-2026-12-27.md`. Say "read" with the ID and it leaves this list.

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
