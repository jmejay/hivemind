# An evening with a coordinator (a worked example)

How a root, its coordinator and two workers get through one evening, by section 7.17 of the guide (`agent.md`). The person talks with the root all the while. The project and its jobs are made up. `coordinator` stands for the helper's full path, as `install.py snippet` prints it.

## 1. The go

The person and the root have talked about the Nettle's rear lamps. Now the person says: "Fix the rear lamps, and see whether the forest stage got slower." The root starts the coordinator with these words, and with the limits they agreed:

```sh
coordinator start "The person, 29 Dec 17:00: \"Fix the rear lamps, and see whether the forest stage got slower.\" Scope: art/nettle/, docs/pictures/nettle/. Not: any other car, no merge."
```

```text
started: t2 coord-1a2b3c, the coordinator of /path/to/project. It has your text and reports to t1. Run log: /path/to/project/docs/runs
```

The root goes back to the conversation. The coordinator reads the project's rules and its logs, makes two jobs of the message, starts both workers from its own terminal, so that the person sees them under it in Herdr, and writes in today's log:

```text
J3 authorised · "Fix the rear lamps" (the person, 29 Dec 17:00) · scope: art/nettle/, docs/pictures/nettle/ · not: any other car, no merge
J4 authorised · "see whether the forest stage got slower" (the person, 29 Dec 17:00) · scope: nothing edited
J3 dispatched · j3-nettle-lamps (t3) · vehicle-artist · /path/to/worktrees/j3-nettle-lamps · branch j3-nettle-lamps from 1a2b3c4 · scope art/nettle/, docs/pictures/nettle/
J3 subject · Nettle
J4 dispatched · j4-forest-times (t4) · simulation-engineer · /path/to/worktrees/j4-forest-times · branch j4-forest-times from 1a2b3c4 · scope: measures only
J4 subject · Nettle
J4 waits for J3 · decision: none · source: art/nettle/ at the commit J3 hands in · needs: J3 handed in, its picture opened · released by: the coordinator, here and by hc send · now: the times before the change · held: the times after it
```

The root hears nothing of this, and has no need to.

## 2. A worker is stopped by a permission question

hc tells whoever started the worker, so the coordinator gets `<hc>t3 j3-nettle-lamps is blocked (permission). See: hc read t3</hc>`. It reads that screen and touches nothing on it. It cannot say yes, so it writes the question down and sends it up:

```text
J3 blocked · asks to delete art/nettle/old/ · needs: the person's yes or no; I would say no, it is not in scope
```

```sh
coordinator to-root J3
```

The root gets the line from the log:

```text
<hc from="t2 coord-1a2b3c">From the run log in /path/to/project/docs/runs, for you or the person to settle:
J3 blocked · asks to delete art/nettle/old/ · needs: the person's yes or no; I would say no, it is not in scope
Once it is settled, write the answer in the log and tell me: hc send coord-1a2b3c "…"</hc>
```

A permission question does not wait for a pause. The root asks at once: which worker, the exact question, what is recommended, and that `hc attach j3-nettle-lamps` opens it. The person says no on that screen, and the root passes it on:

```sh
hc send coord-1a2b3c "J3: the person answered no, on its screen."
```

The coordinator looks whether the worker really carried on, and then writes it down:

```text
J3 resumed · the person said no on its screen, 29 Dec 17:24 · carries on without deleting anything
```

## 3. A question for the person

J3 asks its coordinator how wide the amber band should be. The sheet and the lamp's housing disagree, and no decision settles it. The coordinator puts it on the decision list as D5, with what it recommends, and lets J3 go on with the red part.

```text
D5 asked · Nettle · how wide is the amber band? As on the sheet it covers 3 mm of the housing, and narrower it no longer matches. I would keep the sheet's · waits: the last lamp picture · from: J3
```

```sh
coordinator to-root D5
```

```text
<hc from="t2 coord-1a2b3c">From the run log in /path/to/project/docs/runs, for you or the person to settle:
D5 asked · Nettle · how wide is the amber band? As on the sheet it covers 3 mm of the housing, and narrower it no longer matches. I would keep the sheet's · waits: the last lamp picture · from: J3
Once it is settled, write the answer in the log and tell me: hc send coord-1a2b3c "…"</hc>
```

The person is in the middle of a thought about the next stage. The root finishes that with them first, and then brings D5. They say: "keep it as the sheet". The root writes their words in the log, and then says which number is answered:

```sh
coordinator log "D5 decided · \"keep it as the sheet\" (the person, 29 Dec 17:52)"
hc send coord-1a2b3c "D5 is answered. The words are in the log."
```

The coordinator reads them there and gives them to J3 word for word.

## 4. Something is ready

J3 hands in. The coordinator opens the commit and the picture, has a blind reviewer look at it, and checks what depends on the model. Then it writes the result, releases the half of J4 that waited, and closes J3:

```text
J3 handoff · commit 9f8e7d6 · compare_4.png opened by coord-1a2b3c · blind review j3-blind-1: nothing new in the first 5
J3 downstream · checked 6 changed paths at 9f8e7d6 against docs/project-context.md at 1a2b3c4 · no match
J3 r1 result · stage: branch (j3-nettle-lamps at 9f8e7d6, not merged) · what: the Nettle's rear lamps match the sheet, in rain too · see: /path/to/worktrees/j3-nettle-lamps/docs/pictures/nettle/compare_4.png · needs you: P1, drive it in rain · next: join it to main, if they say so after P1 · subject: Nettle · tell: ready
J3 released v1 · art/nettle/ at 9f8e7d6 · evidence compare_4.png opened by coord-1a2b3c · told J4
J3 closed · t3 killed and removed · branch kept, not merged
```

`ready` is not sent up. It is on the Nettle's card, and nobody is interrupted. When the talk about the next stage is over, the root runs the command of section 7.9 by itself and finds:

```text
PENDING docs/runs/worker-log-2026-12-29.md: J3 r1 result · stage: branch (j3-nettle-lamps at 9f8e7d6, not merged) · what: the Nettle's rear lamps match the sheet, in rain too · see: /path/to/worktrees/j3-nettle-lamps/docs/pictures/nettle/compare_4.png · needs you: P1, drive it in rain · next: join it to main, if they say so after P1 · subject: Nettle · tell: ready  [Nettle, ready]
```

It opens the picture, tells the person in two sentences, and then writes:

```text
J3 r1 reported · 29 Dec 18:31
```

"And the forest stage?" the person asks. The log does not say how far that is. The root says so at once, asks `hc send coord-1a2b3c "How far are the forest times?"`, and goes on with the person. This is the one case in which the coordinator sends a summary. All of it goes in the log:

```text
Summary · How far are the forest times? · J4 has 5 runs before the change, 16.4 ms in the median, and 2 of 5 after it
Summary · How far are the forest times? · left: 3 runs, the spread, the handoff · nothing is in its way
```

The root gets two lines at most:

```sh
coordinator to-root --asked "How far are the forest times?" "J4 has the times before the change and is measuring after it now. It should hand in within the hour."
```

```text
<hc from="t2 coord-1a2b3c">You asked: "How far are the forest times?" J4 has the times before the change and is measuring after it now. It should hand in within the hour.</hc>
```

## 5. The coordinator is lost

Somebody closes its terminal by mistake. hc tells the root, which started it:

```text
<hc>t2 coord-1a2b3c exited (exit 1). Read: hc read t2</hc>
```

J4 measures on: a coordinator's workers outlive it. The root starts the next one, without a text, because nothing new was authorised:

```sh
coordinator start
```

```text
started: t5 coord-1a2b3c, the coordinator of /path/to/project. It has your text and reports to t1. Run log: /path/to/project/docs/runs
```

```sh
coordinator status
```

```text
t5 coord-1a2b3c (working) is the coordinator of /path/to/project, for the root t1. Run log: /path/to/project/docs/runs
  t4 j4-forest-times (working) · simulation-engineer · J4 · 0.0 h · /path/to/worktrees/j4-forest-times · t2 is gone: the watch passes on what happens to it
```

The new coordinator reads the log and finds one job open, J4, with its worker live and the second half released. So it starts nothing and waits. J4 sends its handoff to `coord-1a2b3c`, as its brief said. That name is the new one's now, so the handoff arrives.

If the root is replaced, the coordinator stays. The old root and any workers it still has then write to `coord-1a2b3c` as well, never to the new root.

## 6. What the root heard that evening

Four messages: a permission question, a decision, the answer to a question of its own, and that the coordinator had ended. It did not hear of two starts, a hold and its release, a blind review, a handoff, a downstream check or a closed terminal. All of that is in the log.
