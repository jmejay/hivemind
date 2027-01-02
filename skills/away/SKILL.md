---
name: away
description: Use when the person says that they are off, for the night, the day or a few hours; while they are away, as a coordinator with a question open or a place empty; and when they are back.
---
# While the person is away

A night goes to waste in two ways: a small question stops a job, or a place stands empty beside work that could start. This page is against both. **The person still decides.** Nothing here answers for them.

`coordinator` stands for the helper's full path. Without a coordinator, the root does both parts.

## They are off (the root)

They are leaving, so this is one message from you and one answer from them.

1. **Look ahead** in the log, `coordinator board` and `coordinator ready`: what runs, what comes next, and how many hours and places there are. For each job, which question will it meet before they are back?
2. **Ask those now, in one message,** the one that holds the most work first. Each has a number (`D? asked`), your recommendation, and can be answered in a word. Leave out what can wait.
3. **Line up work enough** for every place and all the hours, with something over, and read the list to them in its order. Each job needs their go: one yes may cover the whole list if you name every job in it. Prefer jobs that will meet no permission question, because nobody can answer one.
4. **Say what goes on without them:** the jobs, what may go ahead provisionally, what waits, and when the heavy jobs may run.
5. **Write it down,** their answers and the go for each job first, and last the line that begins all this, with their own words. Only you write it. Silence is not their word.

    ```text
    Person away · "off to bed, carry on" (the person, 2 Jan 23:10) · back: about 07:00
    ```

    Then pass it all on: `hc send coord-1a2b3c "They are away until about 07:00. The answers, the list and its order are in the log."`

If they are gone before you could ask, write the line all the same. What has no go stays without one.

## While they are away (the coordinator)

**No place stays empty while an authorised job can start.** At every closed job, every hold and every answer, run `coordinator ready`. The order of the list is priority and no more: the first that can start goes first, and one that cannot holds up nobody behind it. Only a real dependency holds a job: a result it is built from, an answer it needs, a path that another job owns. If a `--needs` only says what you wanted first, take it out. The weekly usage, the project's own number of places and the steps of a dispatch hold as always.

**A question comes up, and only the person can settle it.** Ask it as always (`D5 asked`, with your recommendation), and let everything go on that does not need it. Then one job may go ahead with the recommended answer, if all of this is true:

- **It is cheap to undo:** dropping the branch undoes it, and nothing else has to be repaired. You can say the cost in a few words.
- **It is none of these, ever:** how something drives or feels to use, anything public, a release, a deletion, a change to an approved picture, image credit. Nor what the project's rules keep for the person. If you are in doubt, it is one of these.
- **The work itself is authorised.** What is open is only how.
- **Two at most,** handed in or not, until the person has settled one, and **none is built on another.**

It is a job of its own, with its own number, worktree and branch. The job that asked keeps its branch clean and its hold, leaves those paths alone meanwhile, and nobody writes `released` for it. Put `provisional on D5`, the answer it assumes and "say so in each commit message" in the brief, and then:

```sh
coordinator job open J12 --role vehicle-artist --name j12-band --worktree /path/to/worktrees/j12-band --branch j12-band --base 1a2b3c4 --scope art/moth/band/ --shared "J3 leaves the band alone until D5 is answered" --subject Moth --provisional D5 --assumed "the band is 4 mm wide" --undo "drop the branch, ten minutes lost"
```

The helper refuses it when the log does not say that they are away, when D5 is answered, put off or something to try, as the third, and on another one's commits. Whether it is cheap to undo and whether it is on the list above, it cannot know: that is yours to judge. Its result says `provisional on D5` in `what`, and `tell: decide`. It is not joined to anything, and what needs it waits.

**Places are empty and nothing can start.** Tell the root once, with the reason for each job, and look again at every message. A `Usage held` line says it already, and then this one is not needed.

```text
Places empty · 3 of 4 · nothing can start: J21 waits for D5, J23 for J22 · J24 has no go
```

```sh
coordinator to-root Places
```

The root looks whether it can free something by itself: a go or an answer that is in its conversation and not in the log, a need that is only an order. It does not wake the person, and makes up no answer. What is left is the first thing that they hear.

## They are back (the root)

1. **With their first message,** write `Person back · "morning" (the person, 3 Jan 07:05)`. From then on no new job goes ahead of an answer. Those that are there stay marked until each is settled.
2. **Provisional work comes first,** before anything else that is new. The guided review's list and `coordinator board` have it at the top. For each one: the question, what was assumed, what there is to see, **what undoing it costs,** and your recommendation. Then ask, as you would have asked before: that the work is there is no reason for a yes.
3. **Write their answer as always** (`D5 decided · "…"`), and tell the coordinator. It compares the answer with what was assumed:
    - **The same:** `coordinator job keep J12 "4 mm, as they said"`. Now it is a job like any other, and what needed it can start. Merging still needs its own yes.
    - **Another answer:** `coordinator job close J12 --dropped "D5 says 6 mm"`, and the work is done again from the clean branch. Nothing is deleted without their word.
    - **Put off, or not clear:** it stays as it is, and still counts as one of the two.
4. **Then the rest:** what was asked, what finished, what failed, and whether a place stood empty and why.

## One evening

```text
J13 authorised · "the lamps, then the fog, then the boats" (the person, 2 Jan 23:08) · scope: game/fog/ · not: no merge
J14 authorised · "the lamps, then the fog, then the boats" (the person, 2 Jan 23:08) · scope: game/boats/ · not: no merge
D4 decided · "yes, both sides" (the person, 2 Jan 23:09)
Person away · "off to bed, carry on" (the person, 2 Jan 23:10) · back: about 07:00
D5 asked · Moth · how wide is the band? The sheet can be read both ways. I would take 4 mm · waits: the band · from: J3
J12 dispatched · j12-band · vehicle-artist · /path/to/worktrees/j12-band · branch j12-band from 1a2b3c4 · scope art/moth/band/
J12 provisional · D5 · assumed: the band is 4 mm wide · undo: drop the branch, ten minutes lost
J3 closed · t3 killed and removed · branch kept, not merged
J13 dispatched · j13-fog · gameplay-engineer · /path/to/worktrees/j13-fog · branch j13-fog from 1a2b3c4 · scope game/fog/
Places empty · 3 of 4 · nothing can start: J14, the boats, waits for J13
Places sent to root · t1 · 3 Jan 03:40
Person back · "morning" (the person, 3 Jan 07:05)
D5 decided · "4 mm, yes" (the person, 3 Jan 07:10)
J12 kept · D5 · 4 mm, as they said
```
