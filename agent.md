# hivemind: a worker system for Herdr

One controller (the **root**) talks with the person and settles with them what is to be done. One **coordinator** for each project runs the work. The work itself is done by **workers**: agents in named Herdr terminals, each started from a role template, each in a git worktree of its own. This file is the guide. `routing.md` beside it is the one page the root goes through at every message: discussion or action, the project's record, the workers already live, which role, which model and effort, and what a finished job leaves for others. The parts every project uses are in this folder. The parts for one kind of project are a **pack** under `packs/`. `packs/gamedev/` is the first, and section 9 shows a project that is not a game.

This folder is self-contained: copy it anywhere, install from it, and it works. Nothing in it holds a personal path. Paths are worked out from `$HOME` when you install.

**Contents:** 1 the three parts · 2 what you need · 3 quickstart · 4 your own accounts and models · 5 loading it in a project · 6 starting a root · 7 how the root works · 8 a worked example · 9 a project that is not a game · 10 lessons: the feedback loop · 11 changing the system · 12 what install touches, and limits

## 1. The three parts

| Part | What it is | Where | When it is read |
|---|---|---|---|
| **Role** | Who a worker is: its job, its habits, and the account and model it starts with. One hc template for each. | `roles/` and `packs/<pack>/roles/`, installed into hc's template folder | Sent to the worker as its first message, with the task |
| **Skill** | How to do one kind of step, the same for every role and every agent CLI. | `skills/<name>/SKILL.md`, here or in a pack | On demand: the role lists each skill with the moment to read it |
| **Curated experience** | Short lessons from real jobs, each with a scope and evidence. | `lessons/`, here or in a pack | Before starting: the role lists the files in its scope |

The thirteen roles: `coordinator`, which does no work of its own but runs the workers for the root (section 7.17), four workers that every project uses, `release-manager`, `visual-reviewer` (blind: it is given a picture and one question, nothing else), `test-reviewer` (it did not write the change, and checks that its tests would catch it being wrong) and `ui-ux-designer` (it designs screens and keeps the project's design system; the person approves, an engineer builds), and eight from the `gamedev` pack: `vehicle-artist`, `environment-artist`, `track-builder` (it lays the roads that are driven, places and checks the props beside them, and measures what a driver will feel before anyone drives them), `gameplay-engineer`, `simulation-engineer`, `audio-engineer`, `game-designer`, `playtester` (it plays the game by script or recorded input, so that what the person tries already runs). `install` reads this folder and every pack and installs them side by side, so a role, skill or lessons file keeps one name across all of them. The directory in `routing.md` (section 4) says which subject goes to which, and the skills each reads.

## 2. What you need

- macOS or Linux, with `zsh`, `git` and `python3` (3.9 or later; nothing to install with pip).
- Herdr's `hc` on your PATH. Check with `hc --version`. Read `hc --skill` once: it is the manual for the commands used here.
- An agent CLI that runs interactively inside an hc terminal and reports its status to hc. Claude Code and Codex both do.
- **One zsh function for each account you use,** defined in your zsh startup file. The function is the account boundary: it starts the agent CLI on the right account and nothing else does. Section 4 shows one.

## 3. Quickstart from a fresh checkout

1. Go to this folder: `cd <checkout>`.
2. Pick a launcher profile. `profiles/jme.conf` is Jamie's. Anyone else does section 4 first.
3. See what would be written, then write it, then check it:

    ```sh
    python3 install.py install --profile profiles/jme.conf --dry-run
    python3 install.py install --profile profiles/jme.conf
    python3 install.py verify
    ```

    `verify` must end with `0 fault(s)`. It checks every installed file, that each wrapper really is a function in your interactive zsh, and that `hc` itself lists each role. It also lists the launchers you can choose from, and says whether the checkout you installed from is still there.
4. Look at the roles as hc sees them: `hc templates`.
5. Print the lines for your project's instructions file and paste them in (section 5): `python3 install.py snippet`.
6. Open your agent in a Herdr terminal in the project and paste the prompt from section 6.

To try an install without touching your real setup, give it a throwaway home:

```sh
env -u XDG_CONFIG_HOME -u XDG_DATA_HOME HOME="$(mktemp -d)" python3 install.py install --profile profiles/jme.conf
```

Run `install` again whenever this folder changes. It is safe to repeat.

## 4. Your own accounts and models

Do this if you are not Jamie, or when an account, a model or an option changes.

1. **Write a wrapper function for each account** in your zsh startup file. For example, a personal Claude account kept apart from a work one:

    ```zsh
    my-claude() { CLAUDE_CONFIG_DIR="$HOME/.claude-personal" claude "$@" }
    ```

    Open a new terminal and check it: `whence -w my-claude` must print `my-claude: function`.
2. **Copy the profile and make it yours:** `cp profiles/jme.conf profiles/<you>.conf`. In each `[launcher:…]` section set `wrapper` to your function and `args` to the model and options you want. Under `[roles]`, give every role one launcher. Set `forbid_cwd` to the folders where these accounts must never start, or leave it empty.
3. **Install with your profile and verify:** `python3 install.py install --profile profiles/<you>.conf`, then `python3 install.py verify`.

Things to know when writing `args`:

- The agent must start **interactive**, never in a one-shot print mode. A worker has to stay watchable and able to take another turn.
- Codex needs `--no-daemon`, or its commands run outside the hc terminal.
- Choose the approval mode on purpose (section 7.10). The profile is the only place it is set.
- If your agent CLI does not report status to hc, add `ready = quiet` to its launcher section (see hc's own template documentation).
- Leave out any option that lets the CLI change model by itself (Claude Code's `--fallback-model`). A worker runs on the model that was chosen, or it does not run.
- **Say how the weekly usage is read,** if something on your computer knows it: a section `[usage:<wrapper>]` with a `command` that prints it as JSON, `{"seven_day": {"pct": 67, "resets_at": 1798797600}, "age_secs": 126}`: per cent used, when the week turns over (Unix time), and how many seconds old the figure is. The coordinator asks before each new job (7.5). Without it the figure is `unknown`, and nothing is held. Let the command look for its program each time, because a path with a version in it ends with the next update.
- **Say where a coordinator's sessions are kept, and what empties one,** so that it can weigh its own conversation and start afresh (7.17): a section `[fresh:<wrapper>]` with `sessions` (for Claude Code, its config folder), `clear` (what is typed: `/clear`) and, if you like, `at` (tokens a step, 200000 unless you say). Without it the weight is `unknown`, and nothing is asked of the coordinator.
- **A profile may hold more launchers than its roles use.** `[roles]` gives each role its usual launcher. The others can be asked for by one dispatch at a time, with a label (`routing.md`, section 5). That is how a job gets a lighter or a heavier launcher than its role's, or a stand-in while a model is near its limit, and `[roles]` is left alone. In `profiles/jme.conf` the Claude roles start on `sonnet-high` or `opus-high`. The launchers no role starts on, lighter and heavier, are there to be asked for. A model name such as `opus` is an alias for the newest of its kind: check the version the session shows.

**There are no fallbacks.** `install` has no default profile. A role with no launcher, or a launcher that is not defined, stops the install. At start-up, `bin/launch` runs the wrapper only if it is a function in interactive zsh; if it is missing it prints why and exits, and it never tries a bare `claude` or `codex` in its place. It also refuses to start in any folder under `forbid_cwd`. A dispatch that asks by label for a launcher the profile does not have starts nothing: the role's usual launcher is not used in its place.

## 5. Loading it in a project

`python3 install.py snippet` prints a few lines that name the installed copies of this guide and of `routing.md`. Paste them into the project's `AGENTS.md` or `CLAUDE.md` (whichever your agent reads; both if you use both kinds). That is the whole hookup: a root started in that project then knows to read this guide.

**The project's own rules always win.** This system brings the working pattern. The project's file should say what only the project knows:

- where worktrees go, which large tracked folders a new one leaves out (7.3), and which branch is the integration branch
- where review pictures, logs, handoffs and the run log are kept
- what needs the person's approval, beyond the list in 7.10
- its own design guides, budgets, test commands and release rules
- its **context index**: one page that says, for each subject, where the documents, decisions and earlier work are and which paths belong to it, and which things need a look when another changes. `examples/project-context.md` is one to copy, and `routing.md` (sections 2, 6 and 7) says how it is used

## 6. Starting a root

Open your agent in a Herdr terminal in the project's main checkout and paste this, with your goal and with the guide's path as `snippet` printed it:

```text
You are the root for this project, in this Herdr terminal. Read <path to agent.md> and this project's AGENTS.md or CLAUDE.md now, and follow both. The project's rules win.

You talk with me and settle with me what is to be done. You do not edit project files, and you do not run the workers: a coordinator does (section 7.17 of the guide). When I have said go, start it, or find the live one, with <path to bin/coordinator> start, and pass on what I authorised, in my words, with its scope and its limits. It gives every piece of work to a named worker terminal started from an hc template, in a git worktree of its own. The workers report to it and not to you.

Route every message of mine with routing.md, beside that guide, before you act on it. If I am asking or thinking aloud, answer from the project's record and start nothing. You cannot change your own model: if yours should change, tell me.

I follow subjects, not jobs: one card for each subject, which changes as the work does (section 7.9). Tell me when I have something to decide or approve, when something is ready to try, when there is a significant problem, and when only I can unblock something. Then post it here in plain words, with the one command or path that I need to try it or see it, and keep listing it until I have read it, answered it or clearly talked it through with you. The coordinator sends you only what needs me or you. Look in the log yourself for the rest whenever we have finished a subject, and never break into what we are talking about. Routine work goes in the run log and not in this conversation. The run log holds what you have not told me and what I have not read. After a restart, a compaction or a break, tell me first what finished and what still needs me.

Before anything starts: run `hc templates` and `git worktree list`, find the run log, and tell me in a few lines the goal as you understand it, the integration branch, the pieces of work you would pass on (each with its scope as paths, what done means, and what it waits for, if anything), and what needs my decision. Then wait for my go.

Answer me at once, always. Never make me wait for a worker or a long check: the coordinator does those.

Goal: <one concrete goal, and what must be left alone>
```

`python3 install.py snippet` prints both paths.

## 7. How the root works

**Whose part this is.** A project normally has a coordinator (7.17). Then the root talks with the person, settles what is to be done and passes on answers, and **"the root" in 7.2 to 7.16 is the coordinator**, except for the few things that the table in 7.17 keeps for the root. In a project without one, the root does both parts.

### 7.1 The root coordinates and discusses, and nothing else

The root talks with the person, splits the goal into jobs, dispatches, answers workers, reviews what comes back and keeps the record. It does not write code, art, documents or builds, and it does not merge. Its only writes are the run log and the decision list. If a job is too small for a worker, it is still a worker's job: small jobs get short briefs. With a coordinator, all of this but the talking is the coordinator's (7.17).

**Route first.** Every message from the person goes through `routing.md` before anything else happens: is it discussion or action, what does the project's record already say, does a live worker already own those paths, which role, which launcher, and what does the finished work leave for others. A question gets an answer from the record. It does not get a worker.

### 7.2 Real named Herdr terminals only

Every worker is an hc terminal with a name, started with `hc run --bg --name … <role>`. No in-process subagents, no one-shot print modes, no anonymous background processes. A named terminal can be listed (`hc ls`), read (`hc read <name>`), steered (`hc send <name> "…"`) and taken over by the person (`hc attach <name>`). To show one in a window, see `herdr-app --skill`.

### 7.3 One worktree for each worker

A worker never shares a folder with another worker or with the root. Start each from the agreed commit and write that commit in the log:

```sh
git -C /path/to/project worktree list
git -C /path/to/project worktree add -b j3-nettle-lamps /path/to/worktrees/j3-nettle-lamps <base-commit>
```

Uncommitted edits in another checkout do not come along. If the worker needs them, commit them first.

**Leave out the large folders the job does not need,** where the project's context index names some. Commits keep the files left out.

```sh
git -C /path/to/project worktree add --no-checkout -b j3-nettle-lamps /path/to/worktrees/j3-nettle-lamps <base-commit>
git -C /path/to/worktrees/j3-nettle-lamps sparse-checkout set --no-cone '/*' '!/docs/pictures/' '/docs/pictures/nettle/'
git -C /path/to/worktrees/j3-nettle-lamps checkout
```

Make build and scratch copies slim the same way; whoever made one removes it once its build is handed over. Before a batch of workers, look at the free disk: under 20 GB, warn the root first.

### 7.4 Scope and stable IDs when several work at once

- **Each job gets an ID that never changes or gets reused:** J1, J2, J3. Put it in the terminal name, the branch and the worktree folder (`j3-nettle-lamps`), on the terminal as a label, and at the start of every log line about it.
- **Each running job owns its paths.** Give scope as folders and files, not as kinds of thing. No two running jobs own the same path. A file that several jobs need (a settings file, a changelog, a shared scene) gets one owner, and the others ask that owner through the root.
- **Say what is out of scope** as plainly as what is in.
- **The scope is checked at each commit.** `coordinator job open` writes the job's paths into its worktree's git folder and a pre-commit hook into the repository, if it has none. A commit with a file outside them, or one that changes or deletes what `--protect` names, is refused with the reason. A project's own hook is left alone, and the helper prints the one line it needs. It is a fence and not a lock: `--no-verify` goes round it, and the rules forbid that. A merge, a squash, a rebase, a cherry-pick and every worktree without a job pass, and so does everything if the guard itself is broken or uninstalled. **The ways out of a refusal:** `coordinator job scope J3 --add PATH --why "…"` widens it, `coordinator job close J3 "…"` ends it, also when the record is lost or the worktree has moved. Without the helper, delete `hivemind-scope.json` in the folder that `git rev-parse --absolute-git-dir` names in that worktree.
- **Say what waits.** A job that builds on an open decision or on another job's result gets a line that says what it may do now, what it holds, and what releases it (`routing.md`, section 6). Everything else runs side by side.
- Decisions are numbered D1, D2 and things for the person to try P1, P2, on the same never-reused rule (7.8).

### 7.5 Dispatch

Put the first task in the `run` command itself. A brief is short and carries the person's own words: goal, scope, what is out of scope, what done means, what to send back, and where to report. It never tells a worker to leave an approved picture, and never mixes one with parts of older work: the person settles that first.

```sh
hc run --bg --name j3-nettle-lamps --label job=J3 --cwd /path/to/worktrees/j3-nettle-lamps vehicle-artist "J3. Goal: the Nettle's rear lamps match the approved sheet. Scope: art/nettle/ and docs/pictures/nettle/ only. Not in scope: any other car, game code. Done when: the comparison image passes the reference-match checks. Send back: the comparison image, triangle counts and a handoff. The root is $HC_TERMINAL_ID: report with hc send $HC_TERMINAL_ID when done or stuck."
hc get j3-nettle-lamps
```

Use double quotes, so that your shell puts your own address in place of `$HC_TERMINAL_ID`. The `run` output shows `first_message`: if `sent` is false the task did **not** arrive (7.10). Write the dispatch in the log: ID, name, address, role, worktree, branch, base commit, scope. A coordinator adds `--outlive-parent` and puts its own name in the brief, not its address, so that its workers carry on without it and report to whoever takes its place (7.17).

To start one worker on another launcher of your profile (a simpler model for a simple job, a stand-in while a model is near its limit), add `--label launcher=<name>` to the same command, then check what started. `routing.md`, section 5, has the choosing, the check and the record. Nothing installed changes, and the label holds for that terminal only.

A blind review is dispatched differently, on purpose. Copy the picture into an empty folder outside the project and give only its path and a neutral question (the `blind-review` skill has the wording):

```sh
hc run --bg --name j3-blind-1 --label job=J3 --cwd /path/to/blind/j3-1 visual-reviewer "Image: /path/to/blind/j3-1/pair-1.png. List every visible difference in shape, proportion, colour and detail between the left and right of each pair, most noticeable first. Report with hc send $HC_TERMINAL_ID."
```

**A vehicle concept is checked before it is modelled.** Two fresh reviewers, each in an empty folder of its own, say what they recognise in it, if anything. Hold the modelling until that result is logged. `routing.md`, section 6, has the question, the commands and what each result leads to.

For a job that must survive the root (overnight, section 7.11), add `--outlive-parent`.

**Read the weekly usage before each new job:**

```sh
/path/to/hivemind/bin/coordinator usage
```

It says how much of the week is used, or `unknown`, and what follows. A new job is one that would get a new number. There is no fixed number of workers.

- **At 85% or more,** hold new jobs, and let the running ones finish, with their reviews. Write one line, and send it up once with `coordinator to-root Usage`. The root tells the person.

    ```text
    Usage held · 86% of the week used · until Fri 1 Jan 10:00, or the person's word · held: J7, J8
    ```

- **Held jobs go on:** Once the time in that line has passed, or on the person's word, which the root writes: `Usage decided · "start J7 anyway" (the person, 31 Dec 09:10)`. Their word covers what it says. Then log `Usage goes on · the week has turned over`. An unknown figure does not end a hold. Nothing wakes a coordinator that has no worker out, so the root tells it when the time has passed.
- **Unknown** holds nothing. Log `Usage unknown · <the reason>`, once in the log and not at each job, and carry on. A figure that is old, or from a week that is over, is unknown.
- **It is the figure of the account that the coordinator runs on.** Another account or another agent program has another limit. The command for each is in the profile, under `[usage:<wrapper>]` (section 4).

### 7.6 Reports come straight to the root. No inbox to poll

Workers report with `hc send <root> "…"`, and the message arrives as the root's next input, tagged with the sender. There is no inbox file, no shared folder to poll and no relay through another worker. With a coordinator they go to it, because it dispatched the worker, and the root hears none of them (7.17). A long report is a file in the worker's worktree, and the message carries its path.

**A report that hc cannot type is kept.** While a permission question is on the reader's screen, hc refuses every message to it and keeps none. The worker then runs `coordinator report <root> "…"`, which puts the report in that terminal's letter box, in `~/.local/state/hivemind/mail/`. `coordinator wait` prints what is in the box before it waits, `status` and `board` say when something is there, and `coordinator inbox` reads it. A coordinator's box goes by its name, so the next coordinator of the project finds what the one before never read. A root without a coordinator runs `coordinator inbox` after every question the person answered on its screen.

A report is the worker's word: read the actual file, diff or picture before repeating any of it. "Done" in `hc ls` means the worker's turn ended. It says nothing about whether the work is right.

### 7.7 Several questions at once

1. Read them all before answering any.
2. Answer at once those that an agreed decision or the project's rules already settle, and send each answer to its own worker.
3. Of the rest, take to the person the one that blocks the most work first, with your recommendation. Add the others to the decision list (7.8) with their numbers, so the person can answer several in one go.
4. Send each answer back to the right worker, quoting the person, and check with `hc read` that it landed.

Workers that are waiting stay waiting. Do not guess an answer to keep them busy.

### 7.8 The decision and playtest list

Keep one list for the run, where the project says, in four short sections: **Know** (what changed and what is safe to assume), **Play/test** (where to go, what to try, what success feels like), **Decide** (each open decision with a recommendation), **Pending/excluded** (what is not in, what waits). Each item keeps its number for good. New items go at the end. Write the person's answer beside the item, in their words, with the date, and do not ask again. Never write that the person has tried something without their words and a date. Workers end their handoffs with the same four sections so their items can be lifted in.

**To go through the list with the person,** follow the `guided-review` skill (`skills/guided-review/SKILL.md`, beside this guide). It first finds what never reached the list, in the logs and the handoffs, and then asks one question at a time. An answer there starts the trial or fix that it covers. The list may be a page of its own, or these lines in the run log:

```text
D6 asked · Music · which of the two tracks · from: J5 r1, J13 handoff 3
D6 decided · "the second, but quieter" (the person, 29 Dec 10:15) · covers: adding it on a branch · not: the release
P4 tried · "drove it twice, they read well" (the person, 29 Dec 10:20)
D7 deferred · "after the weekend" (the person, 29 Dec 10:20) · back: 2027-01-04
P1 waits · J104's trial
```

### 7.9 The log

When the person corrects earlier work, the root logs one mark per message, or asks the coordinator to do it once. Use `Correction · 14:03:27 · wrong look · sure` with the message's local time and one of `misread`, `wrong look`, `noise`, `slow` or `wrong fact`. Leave out new ideas and changes of mind. Use `unsure` for doubt and include no message text.

One dated note for the run, where the project keeps such notes. If the project names no place, ask once, and until then keep `worker-log-<date>.md` in the root's own folder. Add a line when you dispatch, when a report arrives, when a decision is made and when a worker is closed:

```text
J3 dispatched · j3-nettle-lamps (t4d) · vehicle-artist · /path/to/worktrees/j3-nettle-lamps · branch j3-nettle-lamps from 1a2b3c4 · scope art/nettle/, docs/pictures/nettle/
J3 subject · Nettle
J3 handoff · commit 9f8e7d6 · compare_4.png opened by root · blind review j3-blind-1: 2 of first 5 open
D2 decided · "keep the amber band" (the person, 28 Dec)
J3 r1 result · stage: branch (j3-nettle-lamps at 9f8e7d6, not merged) · what: the Nettle's rear lamps match the sheet, in rain too · see: /path/to/worktrees/j3-nettle-lamps/docs/pictures/nettle/compare_4.png · needs you: P1, drive it in rain · next: join it to main, if they say so after P1 · subject: Nettle · tell: ready
J3 closed · t4d killed and removed · branch kept, not merged
J3 r1 reported · 28 Dec 17:40
J3 r1 read · "read J3" (the person, 28 Dec 18:20)
J3 r1 decision · "yes, good in rain, join it" (the person, 28 Dec 18:40)
```

**The job store.** With a coordinator, each job is also a small record outside the project: who works on it, where, its scope as paths, what it waits for and whether it is open. `coordinator job open` writes the record and the `dispatched` and `subject` lines from it, `coordinator job close` the `closed` line, and `coordinator board` lists the open jobs in a line each. Programs read the record, and people the log. The store is in `~/.local/state/hivemind/` (or under `XDG_STATE_HOME`), one folder for each project.

**Before a job starts** it can be in the store as a plan: `coordinator job plan`. It has no worker then, owns no path and never counts as running. `coordinator ready` says which plans can start and what each of the others waits for, and starts nothing. A larger job, such as a version, holds others and is finished when they are. `docs/planned-jobs.md` beside this guide shows all three, with the rules.

The log is what lets a fresh root carry on (7.12). If it is not in the log, the next root does not know it. Every job is in it in full, routine ones too: dispatch, handoff, lessons, result and closing. What the person is shown is a choice made on top of it, and never a reason to leave a line out.

#### Results: what the person is told

A closed worker is not a told person. The log keeps the two apart, and it is the only place that does: there is no inbox, no second list and no message to anyone else.

1. **Before you close a worker,** and as soon as a handoff is reviewed (7.14), write one `result` line in today's log, with the fields shown above. The last two, `subject` and `tell`, say which card it belongs to and whether the person is told (Cards, below). `r1` is the job's first result, `r2` its next, and a number is never reused.
    - **stage** is where the work really is, checked in git or on the thing itself: `partial` (say what is ready and what is not), `branch`, `integrated`, `built` (say which: a local candidate or a verified build) or `live`.
    - **what** is what the person can now do or see, in plain words. **see** is the proof, or how to try it (below). **needs you** is a decision, a playtest or a blocker, by its number in the decision list (7.8), or `nothing`. **next** is the step you recommend.
    - **With `tell: ready` or `decide`, `see` is one thing that works as it stands:** **one** full command or **one** full path. The command is copied from a run that worked from a fresh shell, starts in the setting that the worker recommends, and comes with its keys: `/path/to/worktrees/j3-nettle-lamps/try.sh --rain (keys: arrows drive, R starts again)`. The path is absolute. The worker gives it in the handoff, and you check it (7.14).
    - Work that failed or was stopped is a result too: `partial`, with what is left and why. A job that only served another, such as a review, gets a `history` result, so that what it found can be looked up later. If it found nothing worth keeping, `J4 no result · test review, part of J3 r1` will do.
2. **A result with `tell: history` ends here.** It is kept and can be found, it is not posted, and it gets no `reported` line. **Any other result is pending until a `reported` line** with the same job and number is in the log, and then **unread** until they read it, answer it or talk it through with you (5). Closing the terminal, a new day and a new root change nothing about that.
3. **Post it here, in your own conversation with the person,** promptly: in your next message, as short numbered items, one for each card, with the job ID, the stage and the fields above in a sentence or two, and the command or path whole. Finish the discussion first: answer what the person asked, then put the results under it. Several that finish together go in one message. Do not ask the person to confirm each one.
4. **Post first, then write `reported`,** never the other way round. If you cannot tell whether a message went out, post it again and say it may be a repeat. A repeat costs a moment, a dropped result costs the work.
5. **`reported` means posted, and no more.** The result stays **unread**, and you keep listing it, until they answer what it asks (a `decision` line), say it is read, or have clearly talked it through with you.
    - **Discussed: close it at once,** without waiting for "read", and with it the older results that it replaced. Give their own words:

      ```sh
      coordinator discussed J3 r2 "the lamps are fine, leave them like that" --replaced J3 r1
      ```

      Several go in one command: `J3 r2 J8 r1`. It writes `J3 r2 tell · history · discussed · "the lamps are fine, leave them like that" (the person, 28 Dec 18:20)` and `J3 r1 tell · history · superseded by J3 r2`, and tells you what it closed, what it left and why. The line never says that they read it.
    - **When in doubt it stays.** So does a result with an open question, one you never posted and one you did not talk about. Thanks, silence and a change of subject are not a discussion. Only you close a result this way, never a coordinator or a worker, because only you know what was said.
    - **Read: "read J3", "read J3 r1", "read J3, J8", "read all".** Write one `read` line for each result, with their exact words and the date, as shown above. Write "the person" there, not a name: the command below looks for it.
    - **Only their own words count** for a `read` line. Not "thanks", not silence, not a talk about the work, and never your own view or a worker's.
    - **A job ID alone means the latest result of that job you had posted when they said it.** Tell them which one you marked. An earlier one stays unread and is named in your answer. One that is pending, or that you posted after their words, is not touched. "Read all" means what your last list showed.
    - **A card's name means all of it.** "Read Nettle" gets a `read` line for each result of that card that you had posted and that is still unread.
    - **If the job has no posted result,** mark nothing, say so, and post what is missing. If it was already read, say so and write nothing.
    - **Read is not approved, and approved is not read.** A decision or playtest closes only with the person's answer in the decision list, in their words, with the date, and a `decision` line in the log for the result that asked (Cards, below). That answer settles the result and takes it off the list. It does not mark it read, and no `read` line is written for it.
6. **More on the same job is a new result.** A later part, or a later stage (joined, built, live), gets the next number, says only what is new, and is pending and then unread on its own. If two results of one job are both pending, post both.

**Catch the person up** when you resume, after a compaction, when the person comes back after a while, and whenever they ask for status. Run this over every dated log, not only today's (use your project's log folder):

```sh
awk 'function part(name,  f, i, n, v) {n=split($0, f, " · "); for (i=2; i<=n; i++) if (index(f[i], name": ")==1) v=substr(f[i], length(name)+3); return v}
     function card(k,  j, s) {j=k; sub(/ .*/, "", j); s=subject[j]; if (tell[k]) s=s (s ? ", " : "") tell[k]; return s ? "  ["s"]" : ""}
     /^J[0-9]+ r[0-9]+ result /{k=$1" "$2; line[k]=FILENAME": "$0; has[$1]; delete owed[$1]; tell[k]=part("tell"); if (part("subject")) subject[$1]=part("subject")}
     /^J[0-9]+ r[0-9]+ tell · /{split($0, f, " · "); tell[$1" "$2]=f[2]; delete settled[$1" "$2]; if (f[2]!="history") delete seen[$1" "$2]}
     /^J[0-9]+ subject · /{split($0, f, " · "); subject[$1]=f[2]}
     /^J[0-9]+ r[0-9]+ decision · /{if (($1" "$2) in told) settled[$1" "$2]}
     /^J[0-9]+ decision · /{for (k in told) if (index(k, $1" ")==1) settled[k]}
     /^J[0-9]+ no result /{has[$1]; delete owed[$1]}
     /^J[0-9]+ r[0-9]+ reported /{told[$1" "$2]=FILENAME": "$0}
     /^J[0-9]+ r[0-9]+ read · ".+" \(the person, .+\)/{if (($1" "$2) in told) seen[$1" "$2]}
     /^J[0-9]+ handoff /{owed[$1]=FILENAME": "$0}
     /^J[0-9]+ closed /{if (!($1 in has) && !($1 in owed)) owed[$1]=FILENAME": "$0}
     END{for (k in line) if (tell[k]!="history" && !(k in seen) && !(k in settled)) print (k in told ? "UNREAD " : "PENDING ") line[k] card(k)
         for (k in told) if (!(k in line)) print "NO RESULT " told[k]
         for (j in owed) print "NO RESULT " owed[j]}' docs/runs/worker-log-*.md | sort
```

- **`NO RESULT`** is a job that handed off, closed or was reported and was never written up. Check its commit and handoff, then add the missing line to today's log. If its handoff went back for more work, it is not finished: leave it.
- **The brackets at the end** of a line, `[Nettle, ready]`, name its card and why the person is told. Put the lines of one card together. `history` results are not printed.
- **`PENDING`** is a result the person has not been given. Post them all in one message, in full, then write the `reported` lines.
- **`UNREAD`** was posted, and the person has not read, answered or discussed it. If you did talk it through, close it now (5). List them all under the pending ones, one short line for each card (or for each result without one): the job and number, a few words, the date and that day's log. Do not post the whole item again unless they ask. Entries reported before this rule are unread too.
- **Still open:** end with the decisions and playtests in the decision list that have no answer yet, by number, a few words each. They come back at every catch-up until the person answers.
- **Do not replay.** What was read or discussed is listed again only if a later `tell` line has news about it (Cards, below). If the person asks what happened earlier, give one line for each, with the date and a link to that day's log.

It reads the logs in the order of their names, so date them `2026-12-28`, give each job a line of its own, and carry on job numbers from the last log. `examples/what-finished.md` beside this guide shows it from the logs to the message, and then a day with cards.

#### Cards: what the person sees

The person follows subjects: a car, a track, the sound, a release. They do not follow jobs. Each subject has **one card**, and it changes as the work does. The newest result with news for them is its face. Everything else about the subject, each job, review and older version, is the card's history, there to be opened or searched.

**Name the card when you dispatch,** with a line right after the dispatch line: `J3 subject · Nettle`. Use the name the person uses, spelled the same every time (capitals do not matter), and look for an existing card first. A review, a check, a viewer entry or any other job that serves a subject goes on that subject's card and never gets one of its own. A result line repeats the name in its `subject` field.

**Decide what to tell when you write the result.** `tell` is one word:

| Word | When | The person |
|---|---|---|
| `decide` | They have to choose or approve something | Is told: needs you |
| `ready` | There is something new to try, look at or listen to | Is told: ready to try |
| `issue` | A significant problem: work lost, a promise that will not hold, a fault in something they already use or were told is fine | Is told: needs you |
| `blocked` | Work has stopped, and nobody but them can start it again | Is told: needs you |
| `history` | All the rest: a routine handoff, a review, a passed check, a viewer or index entry, internal tooling, a version already replaced | Is not told. It is in the card's history |

- **Never `history` for a result that needs something from them.** If you hesitate between `history` and another word, ask what they would do with the news. If the answer is nothing, it is `history`.
- **Quiet is not unreviewed.** You answer for every job: its handoff is reviewed, its lessons are classed, its downstream is checked and its result is written, exactly as for one the person hears about. A worker's trouble is yours to settle. It becomes `blocked` only when you cannot. A permission question is always theirs (7.10), and is asked at once.
- **No message for each routine job.** Not when it starts, not when it ends, and not as "nothing for you here". If they ask what else happened, answer from the log.
- **A review feeds the card.** A blind look that finds nothing new is `history`. When what it found is fixed and there is a version to try, that version is the news, and brings the card back.

**A tick is not a decision.** "Read", or a press on a panel's tick, says that they saw it. An open decision or playtest stays on the card, whatever came after it and whether or not it is read, until they answer. Then write their words for the result that asked: `J3 r1 decision · "keep the amber band" (the person, 28 Dec 18:20)`.

- **An answered result is settled.** It goes to the card's history and is not listed again. Write no `read` line for it: they did not say so.
- **Name the result.** `J3 r2 decision · …` answers r2 only. `J3 decision · …` answers every result of J3 that you had posted by then, so use it only when it does. One you had not posted is never settled by either.
- **Still something open after the answer?** Add `J3 r1 tell · decide · P2 is still open`, and it is back.

**To change where a result belongs, add a line. Never edit one that is there.** The last such line counts, over the fields in the result line:

```text
J4 subject · Nettle
J3 r1 tell · history · superseded by J8 r1, which asks P1 again
J6 r1 tell · issue · the lamps vanish in fog, found by J9
```

**A `tell` line after the `read` line is news,** with any word but `history`. They read the result before that was known, so it is unread again, and you tell them what is new: "J6 r1, which you read on the 28th: the lamps vanish in fog." When they have read that too, it gets a second `read` line. If nothing in it is news to them, the word is `history`.

A result the person was told about leaves the list without a `read` line in only five cases: they answered what it asked, they talked it through with you, a newer one replaced it, the problem or blocker in it is settled, or it should never have been told. For the last four, a `tell · history` line says which. `coordinator discussed` writes it for the second. A question it still asks is first repeated in the newer result, or it stays. A long list is no reason.

**Work on the way of working is another project.** Changes to hivemind, to your panels or to other tools of the root have a run log of their own, in that project's folder, with their own cards. They do not go in the log of the game or the site that happened to need them. If they are in there already, leave the lines and give those jobs a subject of their own, such as `J73 subject · Hivemind`. A new job gets the next number that is free in both logs, so that J84 is one job to the person. When you catch them up, run the command over that folder too.

**Logs from before this rule** stay as they are. A result without `tell` is pending and then unread, as it always was, unless a `decision` line settled it, and a job without a subject is a card by itself. A panel may keep its own list of which older job belongs to which card. A `subject` or `tell` line in the log wins over it.

### 7.10 Permissions, trust and the automatic reviewer

- **Accounts.** A worker runs on the account its wrapper gives it. The root never swaps in another account. Another launcher of the same profile is a choice made before a dispatch and written in the log (`routing.md`, section 5). It is never a quiet retry after a failure.
- **The automatic reviewer** (Codex's `--approve-for-me`, Claude Code's auto permission mode) approves routine tool calls inside its own rules, so that a worker is not stopped at every command. It is not the person. It does not decide product questions, it does not approve anything outward-facing, and it does not watch idle terminals.
- **Blocked means a person is needed.** When `hc ls` shows a worker as `blocked`, read its screen and ask the person. Never use `hc send --force` or key presses to get past a permission question. A folder-trust question on a worktree you just made from the project's own repository may be answered yes only if the person has said so for this project. Write that in the log.
- **Only the person approves these,** for one exact action at a time: pushing, merging into a protected branch, publishing, deploying, uploading, spending money, deleting work, changing accounts or any agent configuration outside the project, and messages to other people. The root passes the approval on in the task, in the person's words. Approval for one action does not cover the next.
- **A refusal is an answer,** and this binds the root as much as its workers. A denied permission or a sandbox block is reported, never worked around: not with another tool, a wrapper, smaller steps, a looser mode or another worker.
- **Make approving easy.** The root and its workers run simple commands with one plain purpose each, keep temporary files and evidence inside folders they may use, and write output straight to a log there. Nobody reads an agent program's own session files (Claude's, Codex's or any other) to get output back.

#### A worker that stops on a permission question

1. **Notice.** hc types a note into your terminal by itself, because the worker cannot send while the question is on its screen: `<hc>t4d j3-nettle-lamps is blocked (permission). See: hc read t4d</hc>`. It does so only for your own children, so never dispatch a worker with `--no-parent` or `--no-notify`, or with `notes = false` in hc's settings. The note arrives when your tool call ends. Do not rely on it alone: read `first_message` in the output of every `hc run`, and run `hc ls` at every check-in.
2. **Ask at once.** Read the screen. Tell the person which worker it is, the exact question, what you recommend, and that `hc attach <name>` opens it. Write it in the log: `J3 blocked · asks to trust its worktree · asked the person 17:02`.
3. **Check that it resumed.** Approved is not resumed. With `hc get <name>` and `hc read <name>`:
    - **Who:** the same live worker, by its address, `parent`, `cwd` and `job` label (`routing.md`, section 3), on the model and mode you chose (section 5 there).
    - **Did the task arrive?** Use the table below. hc does not send it later by itself.
    - **Is it moving?** Its status is `working` on your task now, and at the next check-in the screen, `turn` or its commits have changed.

| `first_message` in `hc get` | Status and `turn` | So | Do |
|---|---|---|---|
| not shown, or `sent: true` | any | It arrived | Never send it again. If the worker sits idle with the job unfinished, tell it only to carry on |
| `sent: false` | `blocked` | The question is still open | Step 2 |
| `sent: false` | `idle`, `turn` 0, no task on the screen or in the log as sent by hand | It never arrived | Send role and brief, exactly once, as below |
| `sent: false` | `working`, or `turn` 1 or more, or the log says it was sent by hand | It was sent by hand. hc never corrects this field | Do not send it |

The first message holds the role as well as the brief, and a worker without its role has no rules. Put both in one file in your temporary folder: the role from its template, then the brief as you dispatched it, with your address written out.

```sh
sed '1,/^---$/d' ~/.config/herdr-core/templates/vehicle-artist.md > j3-first-message.md
hc send --if idle j3-nettle-lamps "$(cat j3-first-message.md)"
```

`--if idle` types nothing while the worker is blocked or working. If the send fails, read the screen before anything else: it may have arrived. Then log `J3 first message sent by hand 17:09`. A blind reviewer gets the same: its role, the image and the question, and not a word about the delay.

### 7.11 Waiting, and watching overnight

Wait with hc, never with `sleep`, and make one wait in each tool call, because messages to the root arrive only when the call ends:

```sh
hc wait --children any --timeout 590
```

A wait that returns with `reason: timeout` is a check-in, not a failure. While you are actively supervising, never go more than **20 minutes** without looking (a coordinator is also told when a job has run four hours): at each check-in run `hc ls`, read anyone who is `blocked`, in `error` or quiet for too long, close anyone who is finished (7.16), add a line to the log, then wait again. Use the longest timeout your own tool allows, up to 1200 seconds.

**Heavy jobs take turns.** Many workers on one computer slow each other down when they all build or test at once. So every worker puts `~/.local/share/hivemind/bin/heavy --` before a job that keeps a core busy for a minute or more. It starts when enough cores are really idle and waits otherwise, but never for ever because of other programs. `heavy --help` has the switches and the rule. When the person wants to play or needs the computer, run `heavy hold playing`, and `heavy resume` afterwards. Nothing new starts in between, and what runs goes on at its low priority. `heavy hold` names those jobs, because macOS lifts a program with a window, a hidden picture run too, to normal priority. If the person needs the computer at once, have the worker end its job: the script first and then the program it runs, or the script starts the next one. They are not paused, on purpose: a job's own time limit goes on while it is stopped and ends it, which then reads as a failed test. `heavy status` says what runs, what waits and what holds it.

**Before an unattended stretch,** when the person says that they are off, follow the `away` skill (`skills/away/SKILL.md`, beside this guide). It has the questions to ask before they go, the work to line up, what may go ahead provisionally while they are away and what never may, and what they see first when they are back. Agree with them on the stop time, what must wait for them, and where the morning report goes. Start those workers with `--outlive-parent`. Keep unattended work reversible. In the morning, report what ran, what failed, what changed without the person and what needs their eyes.

### 7.12 Starting again after the root loses its context

**With a coordinator, the workers are not the root's to pick up.** Do step 1, run `coordinator start` without a text, which finds the live one or starts the next (7.17), and go on with step 4.

A root whose conversation was cut down or restarted knows nothing it did not write down. In order:

1. Read the project's instructions, this guide and the run log.
2. Match the log to what is live: `hc ls`, then `hc get <name>` and `hc read <name>` for each worker in the log, and `git worktree list`. Every address and name in the log is history until hc confirms it now (`routing.md`, section 3).
3. If the root's terminal address changed, tell each live worker: `hc send <name> "The root is now <address>. Report there."`
4. **Catch the person up** (7.9): what was never reported and what is still unread, across every dated log.
5. For each job the log shows open: is the worker live, is there a handoff, is the commit there? Carry on from the first unfinished step. Do not dispatch a job twice: check the worktree for commits first.

Workers end when the root's program ends, unless they were started with `--outlive-parent`. Their commits and files stay in their worktrees either way.

### 7.13 When things fail

| What you see | What to do |
|---|---|
| `first_message` has `sent: false` | Follow "A worker that stops on a permission question" in 7.10: settle the question, check whether the task arrived, and send role and brief once if it did not. |
| The terminal finished at once with a `hivemind launch:` message | The launcher refused: the wrapper is missing, or the folder is forbidden. Fix the wrapper or the profile, run `install` and `verify`, and dispatch again. Do not start the agent some other way. |
| The terminal finished at once and the message names a coordinator, another worker or a job number | Somebody else starts workers here, or one already has that job or folder (7.17). Do what the message says, and never start it another way. |
| hc tells the root that `coord-…` exited | Run `coordinator start` again, without a text (7.17). Its workers are still at work. |
| A worker is `blocked` | Read its screen, ask the person at once, and check that it resumed (7.10). |
| A worker is in `error` | Read why. Send a correction, or close it and dispatch a fresh one from its last commit. |
| A worker is heading the wrong way | `hc interrupt <name>`, then send the correction. |
| "Done" but no report came | Read the screen and ask for the handoff. |
| The same thing fails twice | Give a fresh worker only that one problem and the evidence, in a new terminal. Do not keep pushing the same one. |
| A terminal was lost | The work is in the worktree: `git -C <worktree> status` and `git -C <worktree> log`. Dispatch a fresh worker from the last commit, with what the log says was done. |
| A usage limit was reached | Write where the job stopped, and record `no result: usage limit`: it says nothing about the model's quality. Carry on when the limit lifts, or ask the person. With their say, the next dispatch may use a stand-in launcher by label (`routing.md`, section 5). |
| The terminal finished at once and the message names a launcher label | The label asked for a launcher the profile does not have, or hc could not be asked. Nothing started. Correct the label, or add the launcher to the profile and install, and dispatch again. |
| The session shows another model, effort or mode than you asked for | Close it, record `no result: launch`, and tell the person. Do not carry on with a model nobody chose. |

### 7.14 Review: evidence, and blind eyes

The root reviews every handoff itself before it accepts anything.

1. **The commit.** The commit the handoff names is the one on the branch, and the diff stays inside the job's scope.
2. **The claim.** Check the one thing that matters most yourself: run the test, read the number, open the file.
3. **Anything that is seen: open the pictures yourself.** A worker's word is not the review, and passing tests say nothing about looks. If the pictures cannot be opened, the work is visually unverified, and you say so. **The approved picture wins.** Where there is one, open the overlay and list what differs in each view, at one scale, before you read the worker's list. Without an overlay, or with a difference that lacks the person's yes, the work goes back and is not passed on, however plainly the handoff names it. No blind answer changes what that picture shows: the person decides, with the picture before them.
4. **Blind eyes.** For art that must match a reference, and wherever everybody involved already knows what they hope to see, dispatch a `visual-reviewer` in a fresh terminal (7.5). It gets the image and a neutral question. No brief, no history, no hint of which side is the target. Use a new terminal for every review, and close it after its one answer. **No worker approves its own design:** built screens are checked by a fresh `ui-ux-designer` that neither designed nor built them, and only the person approves a style or a baseline (`routing.md`, section 6).
5. **QA files.** Check that the diff did not edit, move or delete tests, baselines, reference pictures or recorded answers to get a pass. Where the proof of a change is its tests, and being wrong would be costly, dispatch a `test-reviewer` in a worktree of its own at the handoff's commit, with that commit, the commit it started from and the claim in one line. It breaks the change on purpose and reports whether the tests noticed. Prefer a launcher on a different model from the one that wrote the change.
6. **Downstream.** Compare the paths that really changed with the project's downstream table yourself, whatever the handoff says, trials included (`routing.md`, section 6). For each consumer you or the handoff find, route it to a live worker that owns those paths, dispatch a separate scoped job, or defer it in writing. Write which in the log (`routing.md`, section 6). The work is not finished for the person until each line is done with proof or deferred. If a job is held for this result, release it now, or say what is still missing.
7. **The outcome.** One line in the log: the kind of task, the launcher, the gates, the retries and a verdict (`routing.md`, section 5).
8. **What the person will open or run** (`see`, 7.9), before the result is passed on: the path is absolute and exists, or the handoff shows the run that the command was copied from, and its program exists. If not, it goes back to the worker.

What the root has not seen, it reports as unseen. Whether something looks, feels or sounds right is the person's to judge. The review is so that nothing reaches them unchecked.

### 7.15 Integration and release lines

- **Integration is a job.** When work is accepted, give one worker (the `release-manager`, or the engineer who owns the area) an integration worktree and the exact commits to bring in, in order. The root then checks the combined result as in 7.14.
- **Four different things:** a local candidate, a verified build, a live deployment and a published release. Say which one you mean, every time.
- **Nothing outward without the person.** Publishing, deploying, tagging, pushing and uploading happen only on the person's explicit approval for that exact action, passed on in the worker's task (7.10). A worker without it prepares everything up to the line and stops.
- **Deferred work is kept.** Work that is not joined keeps its branch, its commits and its handoff, and the log says why it waits.

### 7.16 Closing workers

Close a finished worker as soon as its handoff is reviewed: at every check on the workers, not at the end of the run. A worker never closes itself.

1. **The work is safe.** The handoff's commit is on its branch. `git -C <worktree> status --short` is empty, or every leftover file is committed, kept somewhere, or written in the log as left on purpose.
2. **Nothing is still running** that the worker started.
3. **The handoff, the decision, the downstream check and the `result` line are in the log** (7.9). Each downstream consumer has its follow-up job or its deferral there. The person need not have been told yet: the line stays pending without the terminal.
4. **It is the right terminal.** `hc get <name>`: it is yours (`parent` is your address, or that of the coordinator before you, and `coordinator status` lists it: 7.17), it is not `working`, and it is the job you mean.
5. **Close it and check:**

    ```sh
    hc kill j3-nettle-lamps
    hc rm j3-nettle-lamps
    hc ls
    ```

6. **Keep the branch and the worktree** until the work is merged or the person agrees to drop it. Never remove a worktree with `--force` and never delete a branch that is not merged.

Close only terminals you started. `hc ls` also shows the person's other work.

### 7.17 The coordinator: one for each project

The person wants to talk with the root, and to go through results with it, without a word from the workers in between. So somebody else runs the work. **One coordinator for each project** is a terminal started from the role `coordinator`. It runs the workers, and everything from them lands there. The root talks with the person, settles what is to be done, and starts no worker itself. `examples/coordinator.md` beside this guide is an evening with one, from the go to the last line in the log.

`coordinator` in the commands here stands for `~/.local/share/hivemind/bin/coordinator`.

**Start it when the person has said go,** with what they authorised, in their words, and its limits:

```sh
coordinator start "The person, 29 Dec 17:00: \"Fix the rear lamps, and see whether the forest stage got slower.\" Scope: art/nettle/, docs/pictures/nettle/. Not: any other car, no merge."
```

The same command finds the one that is live, so it is safe to repeat. It prints the coordinator's name: `coord-` and six characters that belong to the project and stay the same. Everything after that goes to this name, also the next go: `hc send coord-1a2b3c "…"`. For another model than its usual one, add `--launcher <name>` as you would label a worker (`routing.md`, section 5).

| | The root | The coordinator |
|---|---|---|
| The person | Talks with them, goes through results with them, asks what they decide | Never |
| What is to be done | Passes on each go, in the person's words, with its scope and limits | That, and no more. Anything outside it is a question |
| Jobs and workers (7.2 to 7.6, 7.11, 7.13, 7.16) | Starts, steers and closes none | All of it: numbers, roles, launchers, worktrees, answers, waiting, closing |
| Permission questions (7.10) | Asks the person at once | Sends them up at once, touches nothing, checks afterwards that the worker carried on, and logs `J3 resumed` |
| What waits for the person (7.8, the `guided-review` skill) | Goes through it with them, one question at a time, and passes each answer on as the go for what it covers | Starts that at once. Hears the answers that work waits for |
| The person is away (the `away` skill) | Asks ahead and lines up work. Writes `Person away` and `Person back`, in their words | Fills each empty place with the next authorised job that can start. May go ahead of an open answer in a provisional job |
| Waiting for workers, and every long check | Never. It answers the person at once | All of it |
| Reviews, lessons, downstream, holds (7.14, section 10, `routing.md` section 6) | Opens the proof of whatever it shows the person | All of it |
| The log (7.9) | The `reported`, `read`, `decision` and `decided` lines, `Person away` and `Person back`, and those of a guided review, such as `tried`, `skipped`, `deferred` and `reopened`, and what `coordinator discussed` writes: what the person was shown, and what they said | Every other line |
| The decision list (7.8), and a dashboard file if there is one | The person's answers | The rest |

**What reaches the root** is this, and nothing else:

1. **a decision that only the person can make:** a `D5 asked` line, or a result with `tell: decide`;
2. **a blocker that needs** the person's or the root's authority or input: a `J3 blocked` line, a `Usage held` line (7.5), a `Places empty` line when places stand empty and nothing can start (the `away` skill), or a result with `tell: blocked`;
3. **a summary that the root asked for,** in two lines at most, its question included. The summary itself goes in the log, in lines that start with `Summary · `.

For the first two the coordinator sends the line that is in the log, and sends it once. The helper refuses a summary of more than two lines of 120 characters. hc adds a note of its own when the coordinator itself is blocked or has ended, because the root is its parent. Starts, progress, handoffs, reviews, closed workers and every other result stay in the log and on their card.

**A coordinator that has grown heavy starts afresh.** Every step of an agent reads its whole conversation again, so the same work costs several times as much late in a long conversation as early in it. `coordinator weight` says how many tokens the coordinator's last step read, from its session record. From 200,000, or the profile's figure, `coordinator wait` tells it so, once in half an hour at most. It finishes what is half done, logs what the log does not have, and runs `coordinator refresh "<what is half done>"`. That is refused while a report waits in its letter box, or while a job stands still, or is in the log or the store only by half, and the note does not name it. The note goes into the log at once. If a message, a report or another turn comes before the terminal is quiet, nothing is emptied and it is told why. When its turn has ended, a helper types what the profile gives to empty a conversation, and then the role again with that note. It is the same terminal, with the same address, name, workers and letter box, so nobody has to be told. It then reads the coordinate skill, the board, `status`, its letter box, what waits for the person and the log since its last `Coordinator refreshed` line, and not the guide or the older logs again. If it does not get its role back, the root is told, and `coordinator start` gives it back. **The root's own conversation grows in the same way,** and it is the person's: when it is long, the person empties it and pastes the prompt of section 6 again. The root keeps its address, so the coordinator is found with `coordinator start` and nothing else changes.

**So the root looks in the log itself:** when a subject is finished with the person, when they ask how things are, and when it catches them up (7.9). It posts what is new there, and then writes the `reported` lines. What the log does not say, it asks, and goes on with the person meanwhile: `hc send coord-1a2b3c "How far are the lamps?"`. A shared lesson waits for it there only if it needs a go: `lesson shared · … · deferred: needs a go` (section 10).

**The log has more than one writer now:** the root, the coordinator, and a panel if there is one. So nobody rewrites the file with an editor, because that drops what another one has just added. `coordinator log "…"` adds a line, and waits its turn. **It also gives the numbers of new questions:** write `D? asked · …`, or `P? asked · …` for something to try, and it puts the next free number there, counted over all the dated logs, and says which it is. So two who ask at the same moment never get the same one. A line about a question that is there already names its number, as below.

**An answer goes through the log.** The root writes the person's words there first, and then tells the coordinator which number is answered:

```sh
coordinator log "D5 decided · \"keep it as the sheet\" (the person, 29 Dec 17:52)"
hc send coord-1a2b3c "D5 is answered. The words are in the log."
```

The coordinator passes the words on and releases what waited for them. In a guided review the answer is also the go for the trial or fix that it covers, and the root says so: `hc send coord-1a2b3c "D5 is answered, and that is the go for what it covers. The words are in the log."` Such a line is also the approval that a push or any other outward action needs (7.10): the coordinator quotes it in the worker's task, and lets nothing outward happen without one.

**What they put off stays put off.** A `deferred` line keeps the question on the list (7.8) and the work that waits for it held, whoever is the root or the coordinator by then, and nobody asks again before its time. If `back:` is a day, a guided review lists the question as open from that day on. When it is something else, or when what a `waits` line names has come, the coordinator writes `D5 open · J8 has handed off` and sends it up.

**The person sees the workers in Herdr,** under the coordinator. Herdr shows what an agent started with `hc run` under that agent, without a label for it, so the coordinator starts each worker from its own terminal and adds no `herdr.` label. This works when the coordinator has a tab of its own. If `hc get coord-1a2b3c` shows no `herdr.tab` label, the root gives it one, by its address: `herdr-app do terminal.keep --terminal t2`. Leave that tab its name, and give its space one that says nothing: Herdr writes both in the label `where` of each worker, and a blind reviewer can read that.

**What the launcher refuses.** While a coordinator is live, nobody else starts a worker in its project, the root included. Nor does the launcher start a second worker for the same job and role or in the same folder, a worker without a job number, anything that a worker started, or a second coordinator. **A blind reviewer** starts only in a folder outside every project that holds nothing but pictures, with no label but `job` and `launcher`. A refused terminal ends at once and says why.

**Herdr's own label `where`** (`root / coord-1a2b3c`: the space and the tab) is accepted on a blind reviewer when it names neither the project nor the job's subject, and refused with the word that does. Names are what the launcher can know: the project's folder, and what the run log calls the job (`J9 subject · Nettle`, and the worker in its dispatch line). So write the subject first: without it nobody can tell, and that is refused too. If the label is not there yet, the launcher goes by its parent's, which a worker without a tab of its own gets. If one comes or changes later, a guard that watches for as long as the reviewer lives ends it, and the coordinator hears why. A nickname or a short form that stands in neither place is not found.

**When the coordinator is blocked,** the question is on its own screen, and the root asks the person at once (7.10). Until it is answered, hc refuses what the workers send there and does not keep it. The coordinator looks at every worker afterwards.

**When the coordinator is lost,** hc tells the root: `<hc>t2 coord-1a2b3c exited (exit 1). Read: hc read t2</hc>`. Run `coordinator start` again, without a text. The workers have carried on, and the next coordinator has the same name, so their reports reach it. It reads the log, looks what is live and goes on from there. hc tells nobody about a worker whose parent is gone. A small program, `coord-1a2b3c-watch`, therefore starts with it and passes on what hc would have said.

**After a restart of the computer** hc can give the coordinator's terminal its name back with an empty shell in it, and no agent. The same command, `coordinator start`, ends that shell and starts the next coordinator. It does so only when it is sure that nothing else is in there. In any doubt it says what it sees, touches nothing, and says how you look for yourself.

**When the root is another one,** after a restart or in another terminal, it runs `coordinator start` too. That finds the live coordinator and makes this terminal its root. If the root before it is still live, the command says so and changes nothing. `--take-over` says that you do take its place. From then on the old root and any workers it still has write to the coordinator, never to the new root. The coordinator tells them so.

**A project that is running already.** Workers that the root started report to it until they end, or to the coordinator once another root has taken over. hc sets a terminal's parent once, and hc cannot move them: its own notes go to whoever started them. `coordinator status` lists every live worker and who hears from it. Let those finish, and give all new work to the coordinator.

**Two projects have two coordinators,** each with its own project's log. For the project whose folder the root is not in, add `--project /path/to/it` to every `coordinator` command. Tell each coordinator where the other log is, because job numbers have to be free in both (7.9).

**Close it** when `coordinator status` shows no live worker, the log no open job, and nothing more is coming: `hc kill coord-1a2b3c`. One that waits costs nothing.

**Without a coordinator,** everything in 7.2 to 7.16 is the root's, as it stands there. A project works that way until its root starts one.

**Limits.** Some of this is checked by the launcher and the helper: who starts workers, one worker for each job, blind folders, who writes down the person's words, a hold on an open decision, one message for each question, two lines for a summary, and that a provisional job starts only while the person is away, never as the third, and never counts as their answer. The rest is a rule and not prevented: a job could start in spite of a `Usage held` line, a worker could still `hc send` to the root, and any program could write in the log file. Workers on another machine (`hc run --on …`) are not covered, because hc there knows nothing of a coordinator here.

## 8. A worked example

The person says: "The Nettle's rear lamps look wrong in the rain. Fix them, and make sure the forest stage is no slower."

With a coordinator (7.17), it does what "the root" does in steps 2 to 11, and only step 1, D1 and P1 are the root's, with the person. `examples/coordinator.md` shows a run that way.

1. **Plan.** The root reads the project's rules and starts the log. It proposes J1 `vehicle-artist` (scope: `art/nettle/`, `docs/pictures/nettle/`) and J2 `simulation-engineer` (scope: nothing edited; measure the forest stage in rain before and after J1). The person says go.
2. **Dispatch.** Two worktrees from the same base commit, two `hc run` commands as in 7.5, two lines in the log. `hc get` shows both tasks arrived.
3. **Wait.** `hc wait --children any --timeout 590`. J2 reports a baseline and waits for J1's commit.
4. **Questions.** J1 asks whether the amber band may be narrower than the sheet. J2 asks which graphics setting to measure. The project's performance page settles J2's, and the root answers it at once. J1's is the person's: it becomes D1, with the root's recommendation. The person answers "keep it as the sheet". The root sends that to J1 in their words.
5. **Handoff.** J1 sends a handoff: commit, comparison image, triangle counts, a moving-angle pass over the lamp glass, and one proposed lesson.
6. **Review.** The root checks the commit and the diff's scope, opens the comparison image itself, and dispatches `j1-blind-1` with a copy of the image in an empty folder. The reviewer lists five differences. Two are real. The root sends them to J1, and closes the reviewer.
7. **Second pass.** J1 fixes both and hands off again. A fresh `j1-blind-2` finds nothing new in its first five. The root sends J1's commit to J2, which reports frame times before and after, with the spread.
8. **For the person.** The root adds P1 (where to drive to see the lamps in rain, and what right looks like) and shows the comparison image. The person drives it and says yes. The root records their words and the date.
9. **Integrate.** J3 `release-manager` gets an integration worktree and J1's commit, runs the project's full tests and builds a local candidate. Nothing is pushed or published: nobody approved that.
10. **Close.** After each review the root closes that worker (7.16). The branches stay until the person agrees to remove them. Each job's `result` line is written first. J1's is `ready` on the Nettle's card, and the person is told in the root's next message. The reviews and J2's figures are its `history` (7.9).
11. **Lesson.** The root opens the evidence for J1's proposed lesson and classes it as shared (section 10). `manifest.json` names the source checkout. J4, a worker in a worktree of that repository, adds the entry to `packs/gamedev/lessons/vehicle-art.md` and commits. The root reviews the commit, has `install` and `verify` run from the source checkout, and writes the commit in the log.

## 9. A project that is not a game

The pattern is the same for any project: a root that talks, a coordinator that runs the workers, named terminals, a worktree each, direct reports, reviewed evidence, explicit release lines. Only the roles change.

Example: a documentation site that needs a new landing page and a faster build.

1. **Add the roles you need** in a pack of their own. Copy the nearest one: `mkdir -p packs/web/roles && cp packs/gamedev/roles/gameplay-engineer.md packs/web/roles/web-engineer.md`. Rewrite its description and its bullets for the new job. Keep its `protocol: worker` line, and list the skills and lessons that fit (`rendered-review`, `measure-first`, `handoff`; lessons `all`).
2. **Give each new role a launcher** under `[roles]` in your profile: `web-engineer = opus-high`.
3. **Give it a line in the directory** in `routing.md` (section 4): the subject in your own words, the role, and the same skills as its header. `install` stops if the two differ.

    ```text
    | The site's pages, styles and build | `web-engineer` | measure-first, rendered-review, handoff |
    ```

4. **Install and verify** as in section 3. `hc templates` now lists `web-engineer`.
5. **Give the project its context index** (`routing.md`, section 7): its subjects, where its decisions are kept, and what depends on what.
6. **Run it the same way:**

    ```sh
    git -C /path/to/site worktree add -b j1-landing /path/to/worktrees/j1-landing <base-commit>
    hc run --bg --name j1-landing --label job=J1 --cwd /path/to/worktrees/j1-landing web-engineer "J1. Goal: a new landing page from the approved mock-up. Scope: src/pages/index and its styles. Done when: screenshots at phone and desktop width match the mock-up. Send back: the screenshots and a handoff. The root is $HC_TERMINAL_ID: report with hc send $HC_TERMINAL_ID when done or stuck."
    ```

What carries over unchanged: `handoff`, `rendered-review` (screenshots of the page), `reference-match` (the mock-up is the reference), `blind-review` with `visual-reviewer`, `test-review` with `test-reviewer`, `ui-ux-designer` and its four design skills (the site's own design system is the authority), `measure-first` (build time, page weight), `release-check` and `release-manager` (deploying is an outward action), and the `coordinator`. What does not: `vehicle-artist`, `environment-artist`, `track-builder`, `audio-engineer`, `identification-check`, `model-building`, `uv-and-paint`, `mesh-checks`, `track-building` and the art, audio and track lessons. Unused roles do no harm, or delete their files and their directory lines before installing.

## 10. Lessons: the feedback loop

A worker ends its handoff with proposed lessons and never edits the lesson files. At that handoff the root puts each proposal in one of three classes and writes the outcome in the run log (7.9). There is no other tracking.

- **No change.** Not general, already covered, or its evidence does not open. One line in the log, with the reason.
- **Project-only.** True for this project. It goes into the project's own documents, as a job for one of this project's workers.
- **Shared.** It holds beyond this project, so it goes into this system's source. **A small one needs no go:** a new entry in a lessons file, or better wording of one. The coordinator sends it on by itself, on this computer, install included, and several as one job. **Anything else needs the person's go:** a rule, a role, a protocol, a skill's steps, a launcher or code, and removing an entry. **So does every push**, also of a lesson. The steps:
    1. **Find the source.** `manifest.json`, beside the installed copy of this guide, names the checkout the install came from (`source`), its commit (`source_commit`), its branch (`source_branch`), its remote (`source_remote`), the repository that checkout belongs to (`source_repo`) and the profile used (`profile`). `verify` says whether `source` is still there. If it was a worktree that has since been removed, `source_repo` is the repository to make a new worktree from. Failing that, use another checkout of the same remote, or ask the person. Never guess, and never edit the installed copies.
    2. **Review the evidence.** Open it yourself and pick the narrowest scope.
    3. **Send a worker.** Dispatch one for all that have collected, in a worktree of the source repository, under that repository's own rules, with the entries to add and their evidence. It commits. Review that commit like any other handoff (7.14).
    4. **Reinstall and verify.** Once the commit is on the source checkout's branch, run `install` with the same profile from that checkout, then `verify`. Name this exact step in a worker's task.
    5. **Log it:** the commit, or the deferral and why.

**Pruning is part of the loop.** A worker reads every entry in its lessons files before it starts, so a file holds at most 30 entries. `install` warns from 24, so that pruning starts early, and stops when one holds more than 30. Two things keep it honest:

- **Every handoff says which lessons were used.** It lists the lessons that changed what the worker did and the ones that were wrong or in its way. Each lesson has a number of its own, and the handoff names it by that. Record them with `coordinator job lessons J3 --used vehicle-art-7 all-1`, and `--wrong audio-3 --why "<what happened>"`: it keeps them with the job and writes the lines in the run log (7.9), `lesson used · vehicle-art-7 "Match the camera before the geometry" · J3` and `lesson wrong · audio-3 "Peaks run out" · J5: <what happened>`. A lesson reported wrong is reviewed at that handoff like a proposed one: correct it, remove it, or keep it and log why.
- **A full file takes a new lesson only when one goes.** In the same commit, merge two entries that say nearly the same thing, or remove one. What goes first: an entry a worker reported wrong and you agreed; an entry marked **not yet located**; an entry now enforced by a test, a check or a skill's own steps; an entry no handoff has listed as used for longest. `python3 install.py lessons`, run in the source checkout, lists each file, how full it is and its entries. `coordinator lessons` lists every lesson with how often a handoff named it as used and as wrong, in every project on this computer, and when last: the one to look at first is at the top of its file's list. It counts what was said and proves nothing, so open the evidence before an entry goes. Put the reason for a removal in the commit.

An ordinary worker never edits this system's source, or any other repository, on its own: only a worker whose task is that change, in that repository's worktree. `lessons/README.md` has the format of an entry.

## 11. Changing the system

Edit the source folder, never the installed copies, then run `install` again. If you are reading the installed copy of this guide, `manifest.json` beside it names the source folder (`source`). `verify` reports any installed file that was changed by hand, and `install` refuses to overwrite it.

- **A role:** a file in `roles/`, or in `packs/<pack>/roles/` when it is for one kind of project, with a header (`description`, `protocol`, `skills`, `lessons`) and a short body, plus one line under `[roles]` in each profile and one line in the directory in `routing.md`.
- **A skill:** `skills/<name>/SKILL.md`, here or in a pack, with `name` and `description` in its header. The description is the line workers see, so make it say when to read the skill. Add the name to the `skills:` line of each role that should have it, and to that role's line in the directory. A skill that only the root uses is named in `routing.md` instead. A skill that needs another file names it in its header, as `files: check.py` under `metadata:`. Nothing else in its folder is installed.
- **A launcher:** a `[launcher:<name>]` section in your profile. Give it to a role under `[roles]` only if it is that role's usual choice. Otherwise it is there to be asked for by label.
- **A model outcome:** `routing.md`, section 5. Shared ones go in `model-outcomes.md`, by the same steps as a shared lesson, and with a go.
- **A lesson:** section 10.
- **A pack:** a folder under `packs/` with any of `roles/`, `skills/` and `lessons/`. Put there what only one kind of project uses, and leave here what every project uses. Every pack is installed. A name already used here or in another pack stops the install.
- **This guide:** after a real miss, add one short rule where it would have prevented the problem. Keep project-specific decisions in the project.
- **Tests:** `python3 tests/test_hivemind.py`, `python3 tests/test_coordinator.py`, `python3 tests/test_jobs.py`, `python3 tests/test_mail.py`, `python3 tests/test_scope.py`, `python3 tests/test_lessons.py`, `python3 tests/test_refresh.py`, `python3 tests/test_guided_review.py` and `python3 tests/test_heavy.py` from this folder. They run everything in a throwaway home and a private hc session, and never start a real agent.

## 12. What install touches, and limits

`install` writes the role templates into `~/.config/herdr-core/templates/` and everything else into `~/.local/share/hivemind/` (or under `XDG_CONFIG_HOME` and `XDG_DATA_HOME` if you set them): this guide, `routing.md`, `model-outcomes.md`, the examples, the skills with the files their headers name, the lessons, the launcher script, the coordinator's helper, the queue for heavy jobs, one small file for each launcher and each role, and a copy of the profile. It records each file in `manifest.json` there. It never edits hc's settings, any agent's configuration, your shell files or any project. What the coordinator's helper keeps while it works, the job store, the letter boxes and the correction marks for the statistics, is in `~/.local/state/hivemind/`. In a project's git folder it puts the scope guard (7.5): a `pre-commit` hook, if there is none, and a `hivemind-scope.json` for each open job. It refuses to overwrite a file it did not write, so if you already have a template with one of these names, move it or rename the role.

`python3 install.py uninstall` removes exactly the files in the manifest that are unchanged since install, leaves anything you edited where it is and tells you, and removes only folders that are then empty. It also takes the scope guard out of every repository it was put in. The jobs' records, letters nobody has read and the correction marks for the statistics are your work, like the run logs: it says where they are, and `--records` removes them too. Add `--dry-run` to see the list first.

This system was called gamedev-agent before it held more than games. An install made under that name is in `~/.local/share/gamedev-agent/`, and `install` stops and says so when it finds one. Remove it with `python3 install.py uninstall --legacy`, then install again. Do it when no worker is running, because the role templates are replaced.

**Coming from an install without the coordinator** (7.17):

1. Add `coordinator = <launcher>` under `[roles]` in your own profile. It reads a lot, decides a lot and writes little, so give it a capable model. Without that line `install` stops and changes nothing.
2. Run `install`, then `verify`. Nothing that is running is touched: workers have their role already, and go on reporting to whoever started them.
3. Print the `snippet` again and put it in place of the old lines in each project's instruction file. The old ones tell the root to dispatch workers itself.
4. The next time the person says go, the project's root runs `coordinator start`. Until then the project works as before. The command is new to the root's own program, which may ask the person about it the first time.

To go back, close the coordinator with `hc kill`, and the root dispatches as before. To go back to the older version as well, run `install` from its checkout: it removes the files it no longer has.

Limits to know:

- The installed templates hold full paths from the day of install. After moving your home folder, or changing the XDG variables, install again.
- On another machine (`hc run --on …`), install there too: that machine resolves the template and runs the wrapper.
- Windows is not covered: the launcher needs `sh` and `zsh`.
- The launcher checks that the wrapper is a function. It cannot check which account that function uses. That is yours to get right, once, in your zsh startup file.
- The launcher asks hc about the terminal being started (its label, and who may start it), so `hc` and `python3` must be on the PATH that hc gives its terminals. If they are not, or if hc does not answer, the launcher says so and starts nothing. `verify` asks hc the same question.
