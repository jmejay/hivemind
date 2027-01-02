---
name: guided-review
description: Use when the person wants to go through what waits for them, such as open decisions, approvals and playtests, one question at a time. Also when they ask what they still have to decide or try, and to carry on a review that was stopped. It is not a code review.
metadata:
  files: outstanding.py
---
# Guided review

Go through everything that waits for the person, one question at a time, and write each answer down before the next. The root does it in its own conversation. It asks, it records, and it passes each clear answer on, so that the work goes on while they answer the next.

## 1. Find everything first

1. **Catch up** (guide, 7.9). A result that was never posted is posted before it is discussed.
2. **List what is open** with `outstanding.py`, beside this file. It only reads. The project's context index says where the records are: the run logs, the list if it is on a page of its own, and the handoffs (a folder of worktrees will do).

   ```sh
   python3 outstanding.py --logs docs/runs --list docs/decisions.md --handoffs docs/handoffs
   ```

3. **Deal with each line it prints** by adding one to today's log. Never edit an old line. Run it again until only `OPEN` and `LATER` are left.
   - `OPEN` will be asked. If there is nothing to show yet: `P1 waits · J104's trial`. `OPEN J3` is a worker that is blocked (7.10). It comes first, and `J3 resumed · the person said yes` closes it.
   - `LATER` waits for something. If that has come: `P1 open · J104 is ready`.
   - `CHECK` means that two records do not agree. Read both, and add the line that is missing.
   - `NOT LISTED` was asked and has no number. Open the result or the handoff. Then one of these:
     - A new question gets the next free number: `P7 asked · Nettle · drive it in rain · from: J14 r1, J14 handoff 3`. Write `P?` or `D?` with `coordinator log`, and it puts the number there and says which (guide, 7.17).
     - D6 asks it already: `D6 also · from: J14 r1`. Two numbers ask one thing: `D9 same as D6`.
     - A newer result replaced it: `J3 r1 tell · history · superseded by J8 r1`.
     - The record settles it, or it need not be asked: `Not asked · why · from: J14 handoff 4`. In an old project the first list is long, and whole handoffs go in one line, once you have read them: `Not asked · it is in 0.13, approved there · from: J2 handoff, J5 handoff`.
4. **An answer noted in other words** is not asked again if you can find theirs. Write the line again as in section 4. If you cannot, ask.
5. **Read by hand what its last lines name,** and the prose of each handoff. Questions hide there.

A number belongs to one question for good. Numbers used only in conversation so far are written down as they are.

## 2. Show the whole list once

One message, four short sections, each item with its number, its subject and the jobs that asked:

- **Know:** what changed and is safe to assume, and what you settled or left out, and why.
- **Play/test:** what they have to try themselves.
- **Decide:** what they have to choose or approve.
- **Pending/excluded:** what waits, and for what.

Mark what they have read and not answered, and say what you could not check. Provisional work comes before all else, with what was assumed and what undoing it costs (the `away` skill). Then what blocks the most work, and one subject stays together. End with the first question.

## 3. One question in each message

Open the evidence now, and check that it is still the newest. Then:

> **D6 · Music · Which of the two tracks?** 1 of 5. Asked by J5 r1 and J12 r1. You read it on 28 December and have not answered.
> - **What there is:** a sentence or two, and the one full command or path to run or open.
> - **Choices:** A, B, or leave it as it is. A few words each, with what it costs.
> - **I recommend** B, because …
> - **A yes covers** adding it on a branch, and starts it. **It does not cover** the release.

For a playtest, say **where to go, what to try and what success feels like** in place of the choices. Then stop and wait. No second question.

## 4. Write the answer down before the next question

| They | In today's log |
|---|---|
| choose | `D6 decided · "the second, but quieter" (the person, 29 Dec 10:15) · covers: adding it on a branch · not: the release` |
| tried it, and say how it was | `P4 tried · "drove it twice, they read well" (the person, 29 Dec 10:20)` |
| skip it | `D6 skipped · "not now" (the person, 29 Dec 10:20)`. It stays open |
| put it off | `D6 deferred · "after the weekend" (the person, 29 Dec 10:20) · back: 2027-01-04`, or `back: when J8 hands off` |
| go back to one | `D4 reopened · "go back to D4" (the person, 29 Dec 10:30)`. Quote the earlier answer and ask again |
| answer several at once | A line for each number, with the same words |
| ask something, or think aloud | Nothing. Answer, and ask again. Discussion is not a decision |
| talk through a result that asks nothing | Close it: `coordinator discussed J8 r1 "their words"` (guide, 7.9). It refuses one that still asks something |

- **The result that asked gets the answer too,** or its card keeps asking: `J5 r1 decision · "the second, but quieter" (the person, 29 Dec 10:15)`. If a part is still open, add `J5 r1 tell · decide · D7 is still open`. If the list has a page of its own, write the answer beside the item there as well.
- **Their exact words, with the date,** from their own message here. Write "the person", not a name. A worker's report, a tick on a panel, "thanks" and silence are not answers.
- **Their answer starts what it covers:** the next trial or fix, at once, before you ask the next question. With a coordinator: `hc send coord-1a2b3c "D6 is answered, and that is the go for what it covers. The words are in the log."` Without one, dispatch it (`routing.md`, sections 3 to 6).
- **Merging, releasing, pushing, spending and deleting** never come with another answer. Each is a question of its own and needs its own yes, every time.
- **Not clear enough to start anything:** words that could mean more than one thing, or that leave open what to build; a liking without a choice; a change that your question did not name; `skipped`, `deferred`, and a thought aloud. That starts nothing. Write down what they did say, and ask for the one thing that is missing.
- **Never assume a playtest.** "Looks good" about a picture is not a try. `tried` needs them to say that they did it. One they wave through is `decided`, and still untried.

## 5. Stop, and carry on another day

- **An answer that live work waits for** is passed on at once too, word for word (7.7).
- **When they stop, or the list ends,** write `Guided review · stopped 29 Dec 10:40 · decided D4, D5 · skipped D6 · next: D7`. Tell them what was decided and has started, what is still open, and what needs a yes of its own.
- **To carry on,** in any session, start at section 1. The log knows where you were (`LAST REVIEW`). Your memory does not. Do not ask again what was decided. Go on at `next`.

`examples/guided-review.md`, two folders up, shows a whole review and the next day.
