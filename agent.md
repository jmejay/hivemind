# gamedev-agent: a worker system for Herdr

One controller (the **root**) talks with the person and coordinates. The work is done by **workers**: agents in named Herdr terminals, each started from a role template, each in a git worktree of its own. This file is the whole guide. It was written for games, and section 9 shows it running a project that is not one.

This folder is self-contained: copy it anywhere, install from it, and it works. Nothing in it holds a personal path. Paths are worked out from `$HOME` when you install.

**Contents:** 1 the three parts · 2 what you need · 3 quickstart · 4 your own accounts and models · 5 loading it in a project · 6 starting a root · 7 how the root works · 8 a worked example · 9 a project that is not a game · 10 lessons: the feedback loop · 11 changing the system · 12 what install touches, and limits

## 1. The three parts

| Part | What it is | Where | When it is read |
|---|---|---|---|
| **Role** | Who a worker is: its job, its habits, and the account and model it starts with. One hc template for each. | `roles/`, installed into hc's template folder | Sent to the worker as its first message, with the task |
| **Skill** | How to do one kind of step, the same for every role and every agent CLI. | `skills/<name>/SKILL.md` | On demand: the role lists each skill with the moment to read it |
| **Curated experience** | Short lessons from real jobs, each with a scope and evidence. | `lessons/` | Before starting: the role lists the files in its scope |

The seven roles: `vehicle-artist`, `environment-artist`, `visual-reviewer` (blind: it is given a picture and one question, nothing else), `gameplay-engineer`, `simulation-engineer`, `game-designer`, `release-manager`.

## 2. What you need

- macOS or Linux, with `zsh`, `git` and `python3` (3.9 or later; nothing to install with pip).
- Herdr's `hc` on your PATH. Check with `hc --version`. Read `hc --skill` once: it is the manual for the commands used here.
- An agent CLI that runs interactively inside an hc terminal and reports its status to hc. Claude Code and Codex both do.
- **One zsh function for each account you use,** defined in your zsh startup file. The function is the account boundary: it starts the agent CLI on the right account and nothing else does. Section 4 shows one.

## 3. Quickstart from a fresh checkout

1. Go to this folder: `cd <checkout>/gamedev-agent`.
2. Pick a launcher profile. `profiles/jme.conf` is Jamie's. Anyone else does section 4 first.
3. See what would be written, then write it, then check it:

    ```sh
    python3 install.py install --profile profiles/jme.conf --dry-run
    python3 install.py install --profile profiles/jme.conf
    python3 install.py verify
    ```

    `verify` must end with `0 fault(s)`. It checks every installed file, that each wrapper really is a function in your interactive zsh, and that `hc` itself lists each role.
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

**There are no fallbacks.** `install` has no default profile. A role with no launcher, or a launcher that is not defined, stops the install. At start-up, `bin/launch` runs the wrapper only if it is a function in interactive zsh; if it is missing it prints why and exits, and it never tries a bare `claude` or `codex` in its place. It also refuses to start in any folder under `forbid_cwd`.

## 5. Loading it in a project

`python3 install.py snippet` prints a few lines that name the installed copy of this guide. Paste them into the project's `AGENTS.md` or `CLAUDE.md` (whichever your agent reads; both if you use both kinds). That is the whole hookup: a root started in that project then knows to read this guide.

**The project's own rules always win.** This system brings the working pattern. The project's file should say what only the project knows:

- where worktrees go, and which branch is the integration branch
- where review pictures, logs, handoffs and the run log are kept
- what needs the person's approval, beyond the list in 7.10
- its own design guides, budgets, test commands and release rules

## 6. Starting a root

Open your agent in a Herdr terminal in the project's main checkout and paste this, with your goal and with the guide's path as `snippet` printed it:

```text
You are the root for this project, in this Herdr terminal. Read <path to agent.md> and this project's AGENTS.md or CLAUDE.md now, and follow both. The project's rules win.

You coordinate and discuss. You do not edit project files yourself. Every piece of work goes to a named worker terminal started from an hc template, in a git worktree of its own.

Before you dispatch anything: run `hc templates` and `git worktree list`, find or start the run log, and tell me in a few lines the goal as you understand it, the integration branch, the jobs you propose (each with an ID, a role, its scope as paths, and what done means), and what needs my decision. Then wait for my go.

Goal: <one concrete goal, and what must be left alone>
```

## 7. How the root works

### 7.1 The root coordinates and discusses, and nothing else

The root talks with the person, splits the goal into jobs, dispatches, answers workers, reviews what comes back and keeps the record. It does not write code, art, documents or builds, and it does not merge. Its only writes are the run log and the decision list. If a job is too small for a worker, it is still a worker's job: small jobs get short briefs.

### 7.2 Real named Herdr terminals only

Every worker is an hc terminal with a name, started with `hc run --bg --name … <role>`. No in-process subagents, no one-shot print modes, no anonymous background processes. A named terminal can be listed (`hc ls`), read (`hc read <name>`), steered (`hc send <name> "…"`) and taken over by the person (`hc attach <name>`). To show one in a window, see `herdr-app --skill`.

### 7.3 One worktree for each worker

A worker never shares a folder with another worker or with the root. Start each from the agreed commit and write that commit in the log:

```sh
git -C /path/to/project worktree list
git -C /path/to/project worktree add -b j3-nettle-lamps /path/to/worktrees/j3-nettle-lamps <base-commit>
```

Uncommitted edits in another checkout do not come along. If the worker needs them, commit them first.

### 7.4 Scope and stable IDs when several work at once

- **Each job gets an ID that never changes or gets reused:** J1, J2, J3. Put it in the terminal name, the branch and the worktree folder (`j3-nettle-lamps`), on the terminal as a label, and at the start of every log line about it.
- **Each running job owns its paths.** Give scope as folders and files, not as kinds of thing. No two running jobs own the same path. A file that several jobs need (a settings file, a changelog, a shared scene) gets one owner, and the others ask that owner through the root.
- **Say what is out of scope** as plainly as what is in.
- Decisions are numbered D1, D2 and things for the person to try P1, P2, on the same never-reused rule (7.8).

### 7.5 Dispatch

Put the first task in the `run` command itself. A brief is short and carries the person's own words: goal, scope, what is out of scope, what done means, what to send back, and where to report.

```sh
hc run --bg --name j3-nettle-lamps --label job=J3 --cwd /path/to/worktrees/j3-nettle-lamps vehicle-artist "J3. Goal: the Nettle's rear lamps match the approved sheet. Scope: art/nettle/ and docs/pictures/nettle/ only. Not in scope: any other car, game code. Done when: the comparison image passes the reference-match checks. Send back: the comparison image, triangle counts and a handoff. The root is $HC_TERMINAL_ID: report with hc send $HC_TERMINAL_ID when done or stuck."
hc get j3-nettle-lamps
```

Use double quotes, so that your shell puts your own address in place of `$HC_TERMINAL_ID`. The `run` output and `hc get` both show `first_message`: if `sent` is false the task did **not** arrive (7.13). Write the dispatch in the log: ID, name, address, role, worktree, branch, base commit, scope.

A blind review is dispatched differently, on purpose. Copy the picture into an empty folder outside the project and give only its path and a neutral question (the `blind-review` skill has the wording):

```sh
hc run --bg --name j3-blind-1 --label job=J3 --cwd /path/to/blind/j3-1 visual-reviewer "Image: /path/to/blind/j3-1/pair-1.png. List every visible difference in shape, proportion, colour and detail between the left and right of each pair, most noticeable first. Report with hc send $HC_TERMINAL_ID."
```

For a job that must survive the root (overnight, section 7.11), add `--outlive-parent`.

### 7.6 Reports come straight to the root. No inbox

Workers report with `hc send <root> "…"`, and the message arrives as the root's next input, tagged with the sender. There is no inbox file, no shared folder to poll and no relay through another worker. A long report is a file in the worker's worktree, and the message carries its path. A report is the worker's word: read the actual file, diff or picture before repeating any of it. "Done" in `hc ls` means the worker's turn ended. It says nothing about whether the work is right.

### 7.7 Several questions at once

1. Read them all before answering any.
2. Answer at once those that an agreed decision or the project's rules already settle, and send each answer to its own worker.
3. Of the rest, take to the person the one that blocks the most work first, with your recommendation. Add the others to the decision list (7.8) with their numbers, so the person can answer several in one go.
4. Send each answer back to the right worker, quoting the person, and check with `hc read` that it landed.

Workers that are waiting stay waiting. Do not guess an answer to keep them busy.

### 7.8 The decision and playtest list

Keep one list for the run, where the project says, in four short sections: **Know** (what changed and what is safe to assume), **Play/test** (where to go, what to try, what success feels like), **Decide** (each open decision with a recommendation), **Pending/excluded** (what is not in, what waits). Each item keeps its number for good. New items go at the end. Write the person's answer beside the item, in their words, with the date, and do not ask again. Never write that the person has tried something without their words and a date. Workers end their handoffs with the same four sections so their items can be lifted in.

### 7.9 The log

One dated note for the run, where the project keeps such notes. If the project names no place, ask once, and until then keep `worker-log-<date>.md` in the root's own folder. Add a line when you dispatch, when a report arrives, when a decision is made and when a worker is closed:

```text
J3 dispatched · j3-nettle-lamps (t4d) · vehicle-artist · /path/to/worktrees/j3-nettle-lamps · branch j3-nettle-lamps from 1a2b3c4 · scope art/nettle/, docs/pictures/nettle/
J3 handoff · commit 9f8e7d6 · compare_4.png opened by root · blind review j3-blind-1: 2 of first 5 open
D2 decided · "keep the amber band" (the person, 28 Dec)
J3 closed · t4d killed and removed · branch kept, not merged
```

The log is what lets a fresh root carry on (7.12). If it is not in the log, the next root does not know it.

### 7.10 Permissions, trust and the automatic reviewer

- **Accounts.** A worker runs on the account its wrapper gives it. The root never swaps in another launcher or account to get past a failure.
- **The automatic reviewer** (Codex's `--approve-for-me`, Claude Code's auto permission mode) approves routine tool calls inside its own rules, so that a worker is not stopped at every command. It is not the person. It does not decide product questions, it does not approve anything outward-facing, and it does not watch idle terminals.
- **Blocked means a person is needed.** When `hc ls` shows a worker as `blocked`, read its screen and ask the person. Never use `hc send --force` or key presses to get past a permission question. A folder-trust question on a worktree you just made from the project's own repository may be answered yes only if the person has said so for this project. Write that in the log.
- **Only the person approves these,** for one exact action at a time: pushing, merging into a protected branch, publishing, deploying, uploading, spending money, deleting work, changing accounts or any agent configuration outside the project, and messages to other people. The root passes the approval on in the task, in the person's words. Approval for one action does not cover the next.
- **A refusal is an answer.** A denied permission or a sandbox block is reported and not worked around, by workers and by the root.

### 7.11 Waiting, and watching overnight

Wait with hc, never with `sleep`, and make one wait in each tool call, because messages to the root arrive only when the call ends:

```sh
hc wait --children any --timeout 590
```

A wait that returns with `reason: timeout` is a check-in, not a failure. While you are actively supervising, never go more than **20 minutes** without looking: at each check-in run `hc ls`, read anyone who is `blocked`, in `error` or quiet for too long, close anyone who is finished (7.16), add a line to the log, then wait again. Use the longest timeout your own tool allows, up to 1200 seconds.

Before an unattended stretch, agree with the person: the stop time, what may be done without them, what must wait for them, and where the morning report goes. Start those workers with `--outlive-parent`. Keep unattended work reversible. In the morning, report what ran, what failed, what changed without the person and what needs their eyes.

### 7.12 Starting again after the root loses its context

A root whose conversation was cut down or restarted knows nothing it did not write down. In order:

1. Read the project's instructions, this guide and the run log.
2. Match the log to what is live: `hc ls`, then `hc get <name>` and `hc read <name>` for each worker in the log, and `git worktree list`.
3. If the root's terminal address changed, tell each live worker: `hc send <name> "The root is now <address>. Report there."`
4. For each job the log shows open: is the worker live, is there a handoff, is the commit there? Carry on from the first unfinished step. Do not dispatch a job twice: check the worktree for commits first.

Workers end when the root's program ends, unless they were started with `--outlive-parent`. Their commits and files stay in their worktrees either way.

### 7.13 When things fail

| What you see | What to do |
|---|---|
| `first_message` has `sent: false` | `hc read <name>`. Clear what is in the way (7.10 for a trust question), then send the task with `hc send`. Do not resend blind: it may have arrived. |
| The terminal finished at once with a `gamedev-agent launch:` message | The launcher refused: the wrapper is missing, or the folder is forbidden. Fix the wrapper or the profile, run `install` and `verify`, and dispatch again. Do not start the agent some other way. |
| A worker is `blocked` | Read its screen and ask the person (7.10). |
| A worker is in `error` | Read why. Send a correction, or close it and dispatch a fresh one from its last commit. |
| A worker is heading the wrong way | `hc interrupt <name>`, then send the correction. |
| "Done" but no report came | Read the screen and ask for the handoff. |
| The same thing fails twice | Give a fresh worker only that one problem and the evidence, in a new terminal. Do not keep pushing the same one. |
| A terminal was lost | The work is in the worktree: `git -C <worktree> status` and `git -C <worktree> log`. Dispatch a fresh worker from the last commit, with what the log says was done. |
| A usage limit was reached | Write where the job stopped. Carry on when the limit lifts, or ask the person. |

### 7.14 Review: evidence, and blind eyes

The root reviews every handoff itself before it accepts anything.

1. **The commit.** The commit the handoff names is the one on the branch, and the diff stays inside the job's scope.
2. **The claim.** Check the one thing that matters most yourself: run the test, read the number, open the file.
3. **Anything that is seen: open the pictures yourself.** A worker's word is not the review, and passing tests say nothing about looks. If the pictures cannot be opened, the work is visually unverified, and you say so.
4. **Blind eyes.** For art that must match a reference, and wherever everybody involved already knows what they hope to see, dispatch a `visual-reviewer` in a fresh terminal (7.5). It gets the image and a neutral question. No brief, no history, no hint of which side is the target. Use a new terminal for every review, and close it after its one answer.
5. **QA files.** Check that the diff did not edit, move or delete tests, baselines, reference pictures or recorded answers to get a pass.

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
3. **The handoff and the decision are in the log.**
4. **It is the right terminal.** `hc get <name>`: it is yours (`parent` is your address), it is not `working`, and it is the job you mean.
5. **Close it and check:**

    ```sh
    hc kill j3-nettle-lamps
    hc rm j3-nettle-lamps
    hc ls
    ```

6. **Keep the branch and the worktree** until the work is merged or the person agrees to drop it. Never remove a worktree with `--force` and never delete a branch that is not merged.

Close only terminals you started. `hc ls` also shows the person's other work.

## 8. A worked example

The person says: "The Nettle's rear lamps look wrong in the rain. Fix them, and make sure the forest stage is no slower."

1. **Plan.** The root reads the project's rules and starts the log. It proposes J1 `vehicle-artist` (scope: `art/nettle/`, `docs/pictures/nettle/`) and J2 `simulation-engineer` (scope: nothing edited; measure the forest stage in rain before and after J1). The person says go.
2. **Dispatch.** Two worktrees from the same base commit, two `hc run` commands as in 7.5, two lines in the log. `hc get` shows both tasks arrived.
3. **Wait.** `hc wait --children any --timeout 590`. J2 reports a baseline and waits for J1's commit.
4. **Questions.** J1 asks whether the amber band may be narrower than the sheet. J2 asks which graphics setting to measure. The project's performance page settles J2's, and the root answers it at once. J1's is the person's: it becomes D1, with the root's recommendation. The person answers "keep it as the sheet". The root sends that to J1 in their words.
5. **Handoff.** J1 sends a handoff: commit, comparison image, triangle counts, a moving-angle pass over the lamp glass, and one proposed lesson.
6. **Review.** The root checks the commit and the diff's scope, opens the comparison image itself, and dispatches `j1-blind-1` with a copy of the image in an empty folder. The reviewer lists five differences. Two are real. The root sends them to J1, and closes the reviewer.
7. **Second pass.** J1 fixes both and hands off again. A fresh `j1-blind-2` finds nothing new in its first five. The root sends J1's commit to J2, which reports frame times before and after, with the spread.
8. **For the person.** The root adds P1 (where to drive to see the lamps in rain, and what right looks like) and shows the comparison image. The person drives it and says yes. The root records their words and the date.
9. **Integrate.** J3 `release-manager` gets an integration worktree and J1's commit, runs the project's full tests and builds a local candidate. Nothing is pushed or published: nobody approved that.
10. **Close.** After each review the root closes that worker (7.16). The branches stay until the person agrees to remove them.
11. **Lesson.** The root opens the evidence for J1's proposed lesson and classes it as shared (section 10). `manifest.json` names the source checkout. J4, a worker in a worktree of that repository, adds the entry to `lessons/vehicle-art.md` and commits. The root reviews the commit, has `install` and `verify` run from the source checkout, and writes the commit in the log.

## 9. A project that is not a game

The pattern is the same for any project: a root that only coordinates, named terminals, a worktree each, reports straight to the root, reviewed evidence, explicit release lines. Only the roles change.

Example: a documentation site that needs a new landing page and a faster build.

1. **Add the roles you need** beside the seven. Copy the nearest one: `cp roles/gameplay-engineer.md roles/web-engineer.md`. Rewrite its description and its bullets for the new job. Keep its `protocol: worker` line, and list the skills and lessons that fit (`rendered-review`, `measure-first`, `handoff`; lessons `all`).
2. **Give each new role a launcher** under `[roles]` in your profile: `web-engineer = fable-high`.
3. **Install and verify** as in section 3. `hc templates` now lists `web-engineer`.
4. **Run it the same way:**

    ```sh
    git -C /path/to/site worktree add -b j1-landing /path/to/worktrees/j1-landing <base-commit>
    hc run --bg --name j1-landing --label job=J1 --cwd /path/to/worktrees/j1-landing web-engineer "J1. Goal: a new landing page from the approved mock-up. Scope: src/pages/index and its styles. Done when: screenshots at phone and desktop width match the mock-up. Send back: the screenshots and a handoff. The root is $HC_TERMINAL_ID: report with hc send $HC_TERMINAL_ID when done or stuck."
    ```

What carries over unchanged: `handoff`, `rendered-review` (screenshots of the page), `reference-match` (the mock-up is the reference), `blind-review` with `visual-reviewer`, `measure-first` (build time, page weight), `release-check` and `release-manager` (deploying is an outward action). What does not: `vehicle-artist`, `environment-artist`, `mesh-checks` and the art lessons. Unused roles do no harm, or delete their files before installing.

## 10. Lessons: the feedback loop

A worker ends its handoff with proposed lessons and never edits the lesson files. At that handoff the root puts each proposal in one of three classes and writes the outcome in the run log (7.9). There is no other tracking.

- **No change.** Not general, already covered, or its evidence does not open. One line in the log, with the reason.
- **Project-only.** True for this project. It goes into the project's own documents, as a job for one of this project's workers.
- **Shared.** It holds beyond this project, so it goes into this system's source:
    1. **Find the source.** `manifest.json`, beside the installed copy of this guide, names the checkout the install came from (`source`), its commit (`source_commit`), its remote (`source_remote`) and the profile used (`profile`). If that folder is gone, use another checkout of the same remote, or ask the person. Never guess, and never edit the installed copies.
    2. **Review the evidence.** Open it yourself and pick the narrowest scope. A lesson that changes how the person wants work done needs their say first.
    3. **Send a worker.** Dispatch one in a worktree of the source repository, under that repository's own rules, with the entry to add and its evidence. It commits. Review that commit like any other handoff (7.14).
    4. **Reinstall and verify.** Once the commit is on the source checkout's branch, run `install` with the same profile from that checkout, then `verify`. Name this exact step in a worker's task.
    5. **Log it:** the commit, or the deferral and why.

An ordinary worker never edits this system's source, or any other repository, on its own: only a worker whose task is that change, in that repository's worktree. `lessons/README.md` has the format of an entry.

## 11. Changing the system

Edit the source folder, never the installed copies, then run `install` again. If you are reading the installed copy of this guide, `manifest.json` beside it names the source folder (`source`). `verify` reports any installed file that was changed by hand, and `install` refuses to overwrite it.

- **A role:** a file in `roles/` with a header (`description`, `protocol`, `skills`, `lessons`) and a short body, plus one line under `[roles]` in each profile.
- **A skill:** `skills/<name>/SKILL.md` with `name` and `description` in its header. The description is the line workers see, so make it say when to read the skill. Add the name to the `skills:` line of each role that should have it.
- **A lesson:** section 10.
- **This guide:** after a real miss, add one short rule where it would have prevented the problem. Keep project-specific decisions in the project.
- **Tests:** `python3 tests/test_gamedev_agent.py` from this folder. They run everything in a throwaway home and a private hc session, and never start a real agent.

## 12. What install touches, and limits

`install` writes the role templates into `~/.config/herdr-core/templates/` and everything else into `~/.local/share/gamedev-agent/` (or under `XDG_CONFIG_HOME` and `XDG_DATA_HOME` if you set them). It records each file in `manifest.json` there. It never edits hc's settings, any agent's configuration, your shell files or any project. It refuses to overwrite a file it did not write, so if you already have a template with one of these names, move it or rename the role.

`python3 install.py uninstall` removes exactly the files in the manifest that are unchanged since install, leaves anything you edited where it is and tells you, and removes only folders that are then empty. Add `--dry-run` to see the list first.

Limits to know:

- The installed templates hold full paths from the day of install. After moving your home folder, or changing the XDG variables, install again.
- On another machine (`hc run --on …`), install there too: that machine resolves the template and runs the wrapper.
- Windows is not covered: the launcher needs `sh` and `zsh`.
- The launcher checks that the wrapper is a function. It cannot check which account that function uses. That is yours to get right, once, in your zsh startup file.
