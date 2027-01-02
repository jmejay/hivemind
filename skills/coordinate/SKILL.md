---
name: coordinate
description: Use when you are a project's coordinator, at the start, after every compaction or restart, and whenever a message, a note from hc or a handoff arrives.
---
# Coordinate

`coordinator` below stands for the helper whose full path is in your first message. Section numbers mean the guide.

## When you start, and after every loss

1. Read the project's instructions, its context index and its decision list. Then `coordinator board`: every open job in a line each, from the job store, with what it waits for. Read the dated run logs, the newest first, only for what the board does not say: the jobs from before the store, and what was asked and answered.
2. `coordinator status` says which workers are live, and who hears from each one. `coordinator inbox` shows the reports that hc could not type here, which the workers kept for you: each is a report like any other.
3. Compare the two. For each job that is open in the log: is its worker live, is its handoff there, is its commit on its branch (7.12)? hc is right about what runs, git about what is committed. Correct the log by adding a line, never by changing one.
4. **What waits for the person:** `python3 ../guided-review/outstanding.py --logs <the folder of the logs>`, from this file's folder, lists it with what they put off. Send none of it up a second time.
5. Carry on from the first unfinished step of what the log says was authorised. Before you dispatch a job that the log already knows, look for its worker, its worktree and its commits. A `Usage held` line with no `Usage goes on` after it still holds new jobs (7.5).
6. **Workers of the coordinator before you are still yours,** though hc tells nobody about them any more. They report to your name, which has not changed. A watch, started with you, passes on what hc would have told you. `status` lists them. Close them as your own (7.16), although their `parent` is the old address.
7. **Workers the root started before there was a coordinator stay the root's,** as long as it is the root ("The root is now …", below). hc cannot move them. Leave their folders and paths alone, do not answer them, and plan around them. When the root hands you such a job after its handoff, it is a new dispatch from that commit.

## When the root writes

- **Work that was authorised.** First the log: `J3 authorised · "fix the Nettle's rear lamps" (the person, 29 Dec 17:00) · scope: art/nettle/ · not: any other car, no merge`. You give the numbers, on from the last one in any log, and free in the other project's log too if the root has two. Then dispatch. Two subjects are two jobs. What cannot start yet you plan (Dispatch, step 7). If the words leave the scope open, take the narrow reading for what can start now, and send up the question.
- **An answer.** The root has written the person's words in the log. Read them there, pass them on to the worker word for word, and release what waited for them if nothing else is open.
- **An answer that is a go.** In a guided review the root says so. Log it as `J9 authorised · "the second, but quieter" (the person, 29 Dec 10:15) · on D6 · scope: … · not: …`, with what `covers:` and `not:` say, and start it at once. No merge, release, push, spending or deleting comes with it, unless that was the question. If you cannot tell from the line what to start, ask the root and start nothing.
- **An answer that is none yet.** `D5 deferred`, `skipped` or `reopened` means that it was put off or is open again. What waits for it stays held, and you do not ask again. When what it was put off to has come, or what a `waits` line names, write `D5 open · J8 has handed off` and send it up.
- **"They are away", or "they are back".** The `away` skill says what you may do meanwhile. Read it at the first open question or empty place, and again when they are back: first settle each provisional job with `job keep` or `job close … --dropped`.
- **"Stop."** Before anything else, `hc interrupt` each worker it means. Then log where each one stands.
- **"The root is now …"** From then on that one is your root, and your `root` label says so already. The old root and any workers it still has write to you, never to the new root. Tell the old root, and it tells its workers. If it is gone, tell them yourself. What they send you is a worker's report like any other. If the project has a dashboard file, write the new address there as its `controller`.
- **A question about the work.** Answer it at once and no more than it, because the person may be waiting. What there is to say goes in the log, in lines that start with `Summary · how far are the lamps? · `. The root gets two lines at most, 240 characters with its question: `coordinator to-root --asked "how far are the lamps?" "J3 has handed in, and its blind review is running."`

## Dispatch

1. **Read the weekly usage:** `coordinator usage` (7.5). At 85% or more the job is held: log the hold, send it up once with `coordinator to-root Usage`, and stop here.
2. **Route it** (`routing.md`, sections 3 to 6): an existing worker first, then the role, the launcher, and what the job waits for.
3. **A worktree of its own,** from the agreed commit, without the large folders it does not need. Before a batch, look at the free disk: under 20 GB, warn the root first (7.3).
4. **Start it from this terminal, in the same command as its brief** (7.5):

    ```sh
    hc run --bg --outlive-parent --name j3-nettle-lamps --label job=J3 --cwd /path/to/worktrees/j3-nettle-lamps vehicle-artist "J3. Goal: the Nettle's rear lamps match the approved sheet. Scope: art/nettle/ and docs/pictures/nettle/ only. Not in scope: any other car, game code. Done when: the comparison image passes the reference-match checks. Send back: the comparison image, triangle counts and a handoff. The root is coord-1a2b3c: report with hc send coord-1a2b3c when done or stuck."
    ```

    - **Your name, not your address,** in the brief. If you are replaced, the next coordinator has the same name and another address.
    - **No `--parent` and no `herdr.` label.** Herdr shows the person the worker under you, because you started it.
    - **`--outlive-parent`** keeps the worker at work if you are lost.
    - **`--label job=J3`** is what the launcher goes by to find a second worker for the same job. Without it nothing starts.
5. **Read what `run` printed.** `first_message` with `sent: false` means that the task did not arrive (7.10). A terminal that finished at once was refused: `hc read` it for the reason.
6. **Put it in the job store,** which writes the `dispatched` line and `J3 subject · Nettle` in the log from the same record, so do not write those two yourself:

    ```sh
    coordinator job open J3 --role vehicle-artist --name j3-nettle-lamps --worktree /path/to/worktrees/j3-nettle-lamps --branch j3-nettle-lamps --base 1a2b3c4 --scope art/nettle/ docs/pictures/nettle/ --subject Nettle --needs D5
    ```

    - **`--scope` is paths,** from the top of the checkout, a folder with `/` at its end. It refuses a path that another running job owns (7.4). If two really must share one, say why: `--shared "J2 asked for one line in it"`.
    - **`--needs`** is what the job waits for, by number. The `waits for` line, with what is free now and what is held, is still yours to write (`routing.md`, section 6).
    - **`--protect`** names what the job may add to but never change or delete: tests, baselines, reference pictures.
    - **Commits in that worktree are then checked** against the scope, by a pre-commit hook that this writes. It says so, or says which line the project's own hook needs. When a job needs one more path: `coordinator job scope J3 --add game/strings/ --why "the menu needs its strings"`.
    - A blind reviewer has no record: log its line as before.
7. **Plan what cannot start yet,** and a list of jobs at once, such as a version:

    ```sh
    coordinator job plan J20 --larger --subject 0.15
    coordinator job plan J9 --in J20 --subject Nettle --what "the lamps in fog" --scope game/fog/ --needs J3 D5
    ```

    - `coordinator ready` says which plans can start, and what each of the others waits for. It is no go: only what was authorised starts, after steps 1 to 5.
    - **No place stays empty while an authorised job can start.** The order of the list is priority and no more, so `--needs` names only what a job is really built from.
    - Then `job open J9` as in step 6, without `--scope`, `--needs` and `--subject`: the plan has them.
    - A plan changes with `job plan J9 --change …`, and is given up with `job close J9 --dropped "why"`.

A blind reviewer's command has the picture and the question and nothing else (the blind-review skill, and 7.5). Log its job's `subject` before you start it: the launcher checks that Herdr's label `where` names neither the project nor that subject (7.17). If you hear that one "is not blind, and was ended", do not use what it said.

## When something arrives

| What | You |
|---|---|
| A worker's question that a decision, the brief or the project's rules already settle | Answer it, quoting where it is settled |
| A question only the person can settle, such as any step away from an approved picture | Put it on the decision list with your recommendation, log `D? asked · Nettle · how wide is the amber band? I would keep the sheet's · from: J3`, and send it up. The log puts the next free number there and says which, so never pick one yourself: the root asks questions too. Something to try is `P? asked`, and goes up only if work waits for it. Let everything that does not wait for it go on. While the person is away, one job may go ahead with your recommendation, provisionally: the `away` skill has the limits |
| `… is blocked (permission)` | Read its screen. Log `J3 blocked · asks to delete art/nettle/old/ · needs: the person's yes or no; I would say no, it is not in scope`, and send it up at once. Touch nothing on that screen. When the root says it is answered, check that the worker carried on (7.10) and log `J3 resumed` |
| `… exited`, or a worker in `error` | Look at its worktree, then 7.13 |
| A handoff | The next section |
| `coordinator wait` says that your conversation has grown heavy | Finish the review or dispatch you are in. Log what the log does not have. Then `coordinator refresh "J3's handoff is read, its blind review is not started"`, and end your turn: the terminal is emptied, and you get your role and that note again. The note names every job whose worker stands still, with what is next: else it is refused. If something comes in first, nothing is emptied and you are told: deal with it, then ask again. Afterwards read this skill, the board, `coordinator status`, the letter box, what waits for the person, and the log from its last `Coordinator refreshed` line on, and not the guide or the older logs again |
| `coordinator wait` prints kept reports and ends at once | hc could not type them when they were sent, because a question was on your screen. Take each as the report it is, and wait again |
| A lost, stuck or wandering worker | 7.13. It is yours to settle. It goes up only when you cannot |
| The person writes to you here, on your own screen | Their words count. A go: log it as `authorised`, with their words, and do it. The answer to a question that went up: ask them to give it to the root, which writes it down |

## A handoff

In this order, each with its line in the log:

1. **Review** (7.14): the commit, the scope of the diff, the one claim that matters most, every picture opened and held against the approved one, the QA files untouched. A blind or test review where 7.14 asks for one. What falls short goes back to the same worker, with the evidence.
2. **Lessons,** and first what the handoff says of the ones it was given: `coordinator job lessons J3 --used vehicle-art-7 --wrong audio-3 --why "the peaks were fine at 48 kHz"`, which writes the log's lines. Then each proposed one, classed (section 10). A small shared one, a new entry or better wording, needs no go: log `lesson shared · vehicle-art "Match the lens before the lamps" · J3 · docs/pictures/nettle/lens.png · for the next batch`, and send what has collected in one job, up to the install. Never a push. Anything else that is shared: `… · deferred: needs a go`.
3. **Downstream** (`routing.md`, section 6): compare the changed paths with the project's table yourself. Route, dispatch or defer each consumer.
4. **The dashboard file,** if the project has one: the job's entry, with its `subject`, its `kind` and what to `open` first. It goes in before the result line, because the panel shows a result as soon as that is in the log. Then run the two checks that `integrations/herdr-catchup/README.md` gives, in the source checkout that `manifest.json` names (section 10). Never fill in `decided`: that is the person's answer.
5. **The outcome** (`routing.md`, section 5) and **the `result` line** (7.9), with its `subject` and the right word for `tell`. This is what puts it on the person's card. For `ready` and `decide`, `see` is the one full command or path from the handoff: check first that the path exists (7.14).
6. **Release what waited for it,** if every condition in its `waits for` line is now met: a line in the log, and `hc send` to the worker with the version and commit. The helper refuses a `released` line while the person has not answered the decision it waits for. Then the worker stays held.
7. **Close it** (7.16), and then in the store, which writes the `closed` line: `coordinator job close J3 "t4d killed and removed · branch kept, not merged"`. With `--dropped` for a job that was given up. Then `coordinator ready`: this may have been what a planned job waited for, and the place is free for the first one that can start.
8. **Send it up only if it is `decide` or `blocked`.** `ready`, `issue` and `history` are on the card, and the root finds them in the log.

## What goes up

```sh
coordinator to-root J3 r1
coordinator to-root J7 D5
coordinator to-root Usage
coordinator to-root Places
```

- It sends the line that is in the log for that result, blocker, decision, hold on new jobs or empty places, and writes `sent to root` under it. It refuses what is not for the root, what the person has answered or put off, and what was sent before.
- **Several at once go in one command,** so that the root is stopped once.
- **Write the line so that it can be answered by itself:** what it is about in the person's words, the choices, what you recommend and what waits for it.
- **If it could not be delivered,** because the root is busy with a question of its own or is being replaced, nothing was written. Try again at your next check.

## Between messages

- While workers are out, wait with `coordinator wait`, one wait in each tool call: it is `hc wait --children any --timeout 590`, and puts a lost clock back. It ends at news from a worker or at a message to you. Every 20 minutes at the latest, look at everyone with `coordinator status`, and read whoever is blocked, in error or quiet for too long (7.11).
- **At four hours** a message names the job, and again four hours after each look. Look at its worker, then split the job, move the rest to a lighter model, or let it go on, and record which with one line why: `coordinator look J3 "goes on" "the last pictures are running"` (or `split`, `lighter`). It only records. `coordinator status` shows the hours and which are due.
- **"Done" without a report** means that you ask for one. If you were blocked yourself in the meantime, its report was refused: read its handoff file.
- **While new jobs are held,** look at every check whether the time in the `Usage held` line has passed.
- **Heavy jobs queue by themselves.** Workers put `heavy --` before them: the helper beside `coordinator`. A worker that says it waits is not stuck: `heavy status` shows what runs, what waits and why. When the person wants the computer for themselves, `heavy hold playing`, and `heavy resume` when they are done: what runs goes on, and nothing new starts. Log both. Give a job `--urgent` in its brief only if others can wait for it.
- **When places are empty and nothing can start,** log `Places empty · 3 of 4 · nothing can start: J21 waits for D5, J24 has no go` and send it up once, with `to-root Places`. It can go up again when a job has started since.
- **When nobody is out,** end your turn. A message wakes you. `coordinator wait` comes back at once then, because it waits only for workers that you started yourself: do not repeat it.
