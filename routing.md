# Routing: what the root does with each message

The root goes through this page when a message arrives from the person, before it answers and before it dispatches. It prevents four failures: starting work nobody asked for, answering from memory what the project has already written down, starting a second worker on paths a live one owns, and spending the most capable model on a job a simpler one does well.

**With a coordinator** (7.17 of the guide), which is the usual way, the root goes through sections 1 and 2 and hands an action over. Sections 3 to 6 are then the coordinator's, and "the root" in them means it. Section 9 says who does what with each kind of message.

Section numbers such as 7.5 mean the guide, `agent.md`, beside this file. This page uses only the run log, `hc` and `git`. There is no inbox.

**Contents:** 1 discussion or action · 2 the record first · 3 an existing worker first · 4 the directory · 5 model and effort for this task · 6 downstream work, work that waits, vehicle concepts and screens · 7 adopting it in a project · 8 a worked scenario · 9 with a coordinator

## 1. Discussion or action

Decide which the message is before doing anything else, and say which you took it as in one line, so the person can correct you.

| The message | It is | The root |
|---|---|---|
| Asks what, why, whether or how much. Thinks aloud. "What do you think", "could we", "is it worth" | **Discussion** | Answers from the project's record (section 2). Dispatches nothing and changes nothing |
| Names a change and tells you to make it. "Fix", "add", "make", "go". A yes to a job you proposed | **Action** | Routes it to a worker (sections 2 to 5) |
| "What finished since I was away?" "Where are we?" Or the person is back after a while | **Status** | Catches them up from every dated log (7.9): what was never reported, what is still unread, then what still needs them. One item for each card. Dispatches nothing |
| "Read J3", "read J3, J8", "read Nettle", "read all" | **Read** | Marks those results read in the log, with their exact words (7.9), and says which. A card's name means every posted result on it. It approves nothing |
| They have clearly talked a posted result through with you, and it asks nothing more | **Discussed** | Closes it at once, with their words and the older results it replaced: `coordinator discussed` (7.9). When in doubt it stays |
| "What do I still have to decide?" "Take me through the open questions." "Carry on with the review." `/guided-review` | **Review** | Reads the skill `skills/guided-review/SKILL.md`, beside this file, and follows it: lists every open decision and playtest from the records, then asks them one at a time and writes each answer down. A clear answer starts the trial or fix that it covers |
| "I'm off", "good night", "back in a few hours". Or they are back from that | **Away** | Reads the skill `skills/away/SKILL.md`, beside this file, and follows it: asks the questions that will come up, in one message, lines up work enough with its go, and writes `Person away` in the log. When they are back, `Person back`, and provisional work first |
| Could be either. "The lamps look wrong in the rain" | **Unclear** | Treats it as discussion: says what the record shows and what job it would propose, and asks |

- **A question about work is not an instruction to do it.** Neither is agreement with an idea.
- **A yes covers the job that was proposed,** not the next one.
- **If the answer is in the record, it is discussion.** If finding the answer needs something run, measured, rendered or studied at length, that is work: propose it as a job, even when nothing will be edited.
- **Discussion may end in an action.** Wait for the person to say so.
- **An answer in a review is the go for what it covers:** the next trial or fix, which starts at once. Merging, releasing, pushing, spending and deleting are never part of that: each needs its own yes, every time. An answer that is not clear enough starts nothing (the skill, section 4).

## 2. The record first

Before answering or dispatching, read what the project already knows about the subject. Start at the **project context index**: one page, kept by the project, that says for each subject where its documents, decisions and earlier work are, and which paths belong to it (`examples/project-context.md` beside this file is one to copy).

1. **The project's instructions,** and the index's line for this subject.
2. **The documents that line names.**
3. **The decisions:** the decision list (7.8) and the run log (7.9). A decision already made is quoted, in the person's words with its date. It is not asked again.
4. **Earlier work:** the branches, worktrees and handoffs the line names. `git worktree list` and `git log` on those paths show what is really there.

Answer a discussion from these, and say where each point comes from. If the record does not answer it, say so. Do not fill the gap from memory.

For an action, the brief carries what you found: the decision that applies, the document to read first, and the branch or commit to start from.

If the project has no index yet, use its instruction file, and propose the index as a small job (section 7).

## 3. An existing worker first

Before starting a terminal, find out whether a worker already has this. Check three things, now, in this order:

1. **The run log:** which jobs are open, and the paths each one owns.
2. **hc:** what is live at this moment.
3. **Path ownership:** no two running jobs own the same path (7.4).

```sh
hc ls --label job=J2
hc get j2-engine-audio
git -C /path/to/project worktree list
```

**A stale ID is never authoritative.** A terminal address (`t4d`), a name or a job ID read from a log, a handoff, a summary or your own memory says what was true when it was written. Before you send to it, wait on it or close it, `hc get` it now and check four things: `state` is `live`, `parent` is your own address, `cwd` is the worktree the log names, and its `job` label is the job you mean. A finished terminal keeps its address in `hc ls --all`, and a name can be given again to a new terminal. Where the log and hc differ, hc is right about what is running, git is right about what is committed, and you correct the log.

| What you find | What to do |
|---|---|
| A live worker of yours owns the paths and is waiting after a handoff | **Reuse it,** if the follow-up is inside its job and scope: `hc send` the follow-up with the same job ID |
| A live worker of yours owns the paths and is working | Do not start a second one on those paths. Send it the addition, or wait for its handoff |
| The paths belong to a live worker on another job | Its job owns them. Ask through that worker, or wait until it is closed |
| The worker is finished or gone, and its branch and worktree remain | **New dispatch,** with a new job ID, from the last commit on that branch. Check the old worktree for uncommitted work first (7.13) |
| Nobody owns the paths | **New dispatch:** a role from the directory (section 4), a new job ID, a new worktree (7.3 to 7.5) |
| A live terminal on those paths is not yours | Leave it alone and tell the person |

**Reuse or fresh?** Reuse a worker when its context helps and the work is the same job. Start a fresh one for a blind review (always), after the same thing has failed twice (7.13), when another role is needed, when the worker would be reviewing its own work, or when the paths differ. The same role is not the same worker: two jobs for one role on different paths are two terminals.

## 4. The directory

Which role takes which subject, and the skills that role reads. `install` checks this table against the role files and stops if a role is missing or its skills differ, so the table can be trusted.

| The subject, in the person's words | Role | Skills it reads |
|---|---|---|
| A car or other vehicle: its model, textures, paint, and how it looks in the engine | `vehicle-artist` | identification-check, reference-match, model-building, uv-and-paint, rendered-review, mesh-checks, blind-review, handoff |
| How a place looks: scenery, props, terrain, textures, light, weather | `environment-artist` | rendered-review, reference-match, model-building, uv-and-paint, mesh-checks, blind-review, measure-first, handoff |
| How a road drives: a rally stage, a track or a circuit, its line, climbs, lean, bumps, width, warnings and ends, where its props stand, and what a driver will feel | `track-builder` | track-building, mesh-checks, measure-first, rendered-review, handoff |
| "Does this look right?": an outside look at a picture | `visual-reviewer` | none |
| What the player does and what the game does back: input, rules, game flow, menus, saves | `gameplay-engineer` | measure-first, rendered-review, handoff |
| What the game computes: physics, handling, AI, generation, determinism, performance | `simulation-engineer` | measure-first, rendered-review, handoff |
| What the player hears: engine and effect sounds, the mix, loudness, music and its rights | `audio-engineer` | sampled-engine-sound, loudness-listening-qa, music-sourcing, audio-sources, measure-first, handoff |
| Playing it without the person: a scripted or recorded run, reproducing a report, checking an earlier run still plays the same | `playtester` | playtest-run, measure-first, rendered-review, handoff |
| Rules, progression, economy, tuning proposals, briefs, a decision to be written up | `game-designer` | measure-first, handoff |
| How a screen should look and work: layout, style, components, steps, focus and input, and whether built screens still match what was approved | `ui-ux-designer` | visual-consistency, interaction-design, design-system, visual-regression, rendered-review, blind-review, handoff |
| "Would these tests catch it?": an independent check of the tests a change rests on | `test-reviewer` | test-review, handoff |
| Builds, release notes, checklists, joining accepted work, anything up to the approval line | `release-manager` | release-check, handoff |
| None: it runs the workers for all of them. One for each project, started by the root (section 7.17 of the guide) | `coordinator` | coordinate, away, blind-review |

- **Two subjects in one message are two jobs.**
- **A new stage is two jobs.** `track-builder` lays the road, and the person drives it. Then `environment-artist` dresses it and makes its props, and `track-builder` places and checks them. Physics, and the generator that all roads share, are `simulation-engineer`'s.
- **A subject between two roles** goes to the role whose paths it changes. The other is asked for a review or a measurement, as a job of its own.
- **A subject with no line** needs a new role first (section 9 of the guide). Do not stretch the nearest role over it without saying so.
- **The role says who. It does not say which model.** That is section 5.
- **How a screen looks and works is designed first and built second,** by two roles, with the person's approval between them (section 6). A broken menu is still the engineer's.

## 5. Model and effort for this task

A **launcher** is one line of the profile: the account wrapper, the model, the effort and the approval mode an agent starts with. **Take the lightest launcher that fits the job:** the simplest model **and** the lowest effort that will do it well. The job decides that, not its role. A role's usual launcher is only what a dispatch without a label starts. For one dispatch you may pick another launcher from the same profile.

The launchers you may pick from are the `[launcher:…]` sections of `profile.conf`, beside this file. `install.py verify` lists them. They are the person's own accounts. There are no others.

**A root's brief names the goal and any limit that the person set.** It does not name a model unless the person did. Whoever dispatches chooses, as follows.

### Choosing

Take these in order and stop at the first that settles it.

1. **The person said.** An explicit choice ("use Opus for the audio jobs today") wins. Apply it to exactly what they named, write it in the log in their words, and stop when its scope ends. You may say once what the evidence shows. Then do as asked.
2. **What is available and allowed now.** A model near its usage limit, an outage, a budget the person set. These are temporary. From 85% of the account's week, no new job starts on any launcher (7.5 of the guide). Log the constraint, its date and when to look again, and choose among the launchers that remain. Never use another account to get round a limit, and never edit the profile's `[roles]` for a constraint that will lift: the profile holds the usual choice, not today's.
3. **Evidence from comparable tasks.** Reviewed outcomes (below): the project's own first, then `model-outcomes.md` beside this file. Comparable means the same kind of task, similar difficulty and risk, and the same gates.
    - The simplest launcher that `passed` a comparable task: use it.
    - One that was `insufficient`: go one step up from it (below).
    - One that was `excessive`: use the simpler launcher that was shown to do.
4. **No evidence: the kind of job.** A clear job with an objective check starts on the smallest launcher that fits it. If the result is not good enough, go one step up, and the log says so.
    - **`haiku-high`: checks, lists, links, running tests and reporting them.** A check here has one right answer. A review of somebody's work is not one.
    - **`sonnet-medium`: small changes with a known answer.** Measured follow-ups, fixes with a known cause. On the GPT plan use `sol-medium`.
    - **A strong model on low** suits work that needs knowledge or judgement but little thought. Use `astra-low` for wording, names, renames, small edits and simple pictures. Use `opus-low` for a review of a small change, a choice between options or a brief. Skip low for handling, causes nobody knows and long work in many steps.
    - **`sonnet-high` or `astra-medium`: other clear work that can be checked.** Joins, pages of results.
    - **Finding causes nobody knows, design (a stage's too), handling and whatever else the person judges by trying it: `opus-high`.**
    - **`opus-max`, or a stronger model: only after `opus-high` was `insufficient` for the job, or for unusually hard work.** The dispatch line gives the reason.

These are the names in `profiles/jme.conf`. In another profile, take its launcher of the same weight. A name that yours does not have starts nothing, so where one launcher is all you have, add no label.

**One step up** is the next launcher to the right that fits the job, on the same plan:

- Claude: `haiku-high`, `sonnet-medium`, `sonnet-high`, `opus-low`, `opus-high`, `opus-max`.
- GPT: `sol-medium`, `astra-low`, `astra-medium`, `astra-high`.

A strong model on low is a step only for the work named for it above. For other work pass over it: `sonnet-high` goes up to `opus-high`, and `sol-medium` to `astra-medium`.

Where you choose what to change, as in a trial, change one thing at a time, effort before model, so that the outcome says what made the difference.

### Launching with the choice

Add one label to the dispatch. It applies to that terminal only. Nothing installed is rewritten, and the next dispatch without the label gets the role's usual launcher.

```sh
hc run --bg --name j6-gorse-table --label job=J6 --label launcher=sonnet-high --cwd /path/to/worktrees/j6-gorse-table audio-engineer "J6. Goal: the engine sound page shows the measured loudness of the Gorse's approved loops. Scope: docs/audio/ only. Done when: every figure on the page matches the measured file. Send back: the page and a handoff. The root is $HC_TERMINAL_ID: report with hc send $HC_TERMINAL_ID when done or stuck."
hc get j6-gorse-table
hc read j6-gorse-table
```

**There is no silent fallback.** If the label names a launcher the installed profile does not have, or the label cannot be read, the launcher starts nothing. It does not start the role's usual launcher in its place.

**Check what started, every time you chose.** Asked for: `labels.launcher` in `hc get`, and that launcher's `args` in `profile.conf`. Running: `foreground.argv` in `hc get` shows the flags the agent really started with (model, effort, approval mode), and `hc read` shows what the session says of itself (the model's full name and version, and its mode line). A name such as `opus` is an alias for the newest of its kind, so the session must show the version you expect. If the CLI does not display one of the three, write "not shown". Do not assume it. If what is running differs from what was asked for, or the session says it changed model by itself, close the worker, record `no result: launch`, and tell the person. Never carry on with a model nobody chose.

Write both in the dispatch line of the log: `launcher opus-max (opus-high insufficient: the lift-off still rises) · running claude --model opus --effort max --permission-mode auto, session shows Opus 5.6, auto mode on`.

### Outcomes

For an example of separating the person’s judgement from the evidence, see “Vehicle paint and UV detail” in `model-outcomes.md`.

When you have reviewed a handoff (7.14), add one line to the run log. Keep it short and scoped: it is evidence about one kind of task, not about a model in general.

```text
J6 outcome · task: engine loop set for one car · medium, reversible · audio-engineer · opus-high · gates: revs within 1%, loudness target, tables opened by root · retries 0 · 50 min · passed: every gate at the first handoff
```

The fields: the kind of task, its difficulty and risk, the role, the launcher (model and effort), the quality gates it had to pass, how many retries with the same launcher, time or cost if known, and a verdict with its reason. The verdict is one of four words.

| Verdict | Means | Does not mean |
|---|---|---|
| `passed` | It met its gates | That a simpler launcher would have failed. A pass is not evidence of anything cheaper or dearer |
| `insufficient` | It failed a gate on quality, with a clear brief and everything working. Name the gate | A quota, permission or tool failure |
| `excessive` | A simpler launcher passed the same gates on the same or a comparable task: a trial, or an earlier outcome. Name it | "It was easy", or "it passed quickly". Without the simpler pass, write `passed` |
| `no result` | It never got a fair run: a usage limit, a refused permission, a tool or launch failure, a wrong model in the session, a brief that was wrong. Name the cause | Anything about the model. It counts neither for nor against it, and it is never a reason to step up |

- **A pass on the third try** is `passed` with `retries 2`. Whoever reads it treats that as weak.
- **After `no result`,** fix the cause or wait, then run the same launcher again.
- **An example is not evidence.** "Sonnet was insufficient, Opus was good, Fable was excessive" describes one task in one project on one day. It moves the choice for comparable tasks there and for nothing else.
- **A project with many runs** collects these lines into one file, named in its context index. That is a worker's job. An outcome that holds beyond the project is proposed as a shared entry for `model-outcomes.md`, by the same steps as a shared lesson, and with a go (section 10 of the guide).

### Trials

The only way to learn that less would do is to try less, under control.

- **The same brief, base commit and gates,** in a worktree of its own, with one thing changed.
- **Only where a second run is cheap and can be undone,** and the kind of task will come again.
- **A trial costs a second run.** Ask the person when it is more than small.
- **Write an outcome for both runs.** The dearer one becomes `excessive` only if the simpler one passed the same gates.

### The root's own model

All of this is about the workers the root dispatches. The root cannot change the model, the effort or the account it is itself running on, and it must not say that it has. If the root's own model is the trouble (a limit, a cost), it tells the person, who switches or restarts it. After a restart, 7.12 applies.

## 6. Downstream work

Finishing one thing can leave another out of date: a new car model that the model viewer does not list yet, a changed interface whose reference page is now wrong. Which things depend on which is the project's to say. It keeps a short **downstream table** in its context index: when this changes, these consumers need a look.

- **The producer reports.** Its handoff lists, for each thing it made that the table names: the artifact, its commit, each consumer, and that consumer's status (`not started`, `done in this job`, or `not needed` and why).
- **The producer does not reach across.** A worker never edits a consumer outside its own scope to bring it up to date, and nothing is updated automatically across worktrees.
- **The root owns the rest:** checking, scheduling, proof and closure. For each consumer it does one of three things and writes it in the log.
    1. **Route it to an existing eligible worker:** one that is live, is yours and owns the consumer's paths (section 3).
    2. **Dispatch a separate scoped job,** from the producer's commit, with only the consumer's paths in scope.
    3. **Defer it, explicitly:** an item under Pending/excluded in the decision list (7.8), with the reason and who said so.
- **Proof is the same as for any work** (7.14): the consumer's commit, and the evidence opened by the root.
- **It goes on the same card.** A downstream job gets the producer's subject (`J7 subject · Nettle`), and its result is `tell: history`: the person hears about the car, not about the viewer entry. If the consumer is what they open to try it, the producer's `ready` waits for it.
- **The producing job is finished for the person** only when each consumer line is done with proof, or deferred in writing. Closing the producer's terminal (7.16) waits only for the log line that says which. Telling the person "it is done" waits for all of it.

```text
J3 downstream · nettle model 9f8e7d6 → model viewer (catalogue, data, wheel checks): J7 dispatched
J3 downstream · nettle model 9f8e7d6 → handbook picture: deferred, "after 0.14" (the person, 28 Dec) · P/E item 12
```

### The root checks for itself

A handoff that says "none" is a claim, like any other. Before you close the worker, compare what really changed with the downstream table, even when the producer reports none and even when the work was isolated.

1. **What changed:** the paths in git, from the job's base commit to its handoff commit, and whatever was left uncommitted.
2. **The table:** in the project's context index. No table in that worktree? Its branch may be older than the index. Look where the project's instruction file or the brief says it is kept: the integration branch, or a named sibling worktree or repository. There you only read it. If there is none anywhere, write `no table found` and name the consumers you can see from the project's documents. In that case never write `none`.
3. **Compare every path** with the "When this changes" column.
4. **Open the consumer** for each match, and see whether the new thing is really there. The evidence is what you saw in it, not the producer's word.
5. **Write one log line** for the check, and one for each match: routed, dispatched, done with proof, or deferred with the reason and who said so.

```sh
git -C /path/to/worktrees/j17-nettle-trial diff --name-only 1a2b3c4 56d890f
git -C /path/to/worktrees/j17-nettle-trial status --short --untracked-files=all
git -C /path/to/project show main:docs/project-context.md
```

**A trial counts.** A trial model on its own branch, not approved and not in the game, still has to be seen to be judged. The preview tool needs an entry for it, marked as a trial, beside the approved one, never in its place. Listing it approves nothing.

```text
J17 downstream · checked 14 changed paths at 56d890f against main:docs/project-context.md at 2b3c4d5 · 1 match, the handoff said none (the worktree has no table)
J17 downstream · nettle trial 56d890f → model viewer: not in its catalogue (opened) · J26 dispatched: an entry of its own, marked trial
J18 downstream · checked 3 changed paths at 7c6b5a4 against docs/project-context.md at 7c6b5a4 · no match
```

### Work that waits for other work

The same link seen from the other end: a job that builds on something not yet decided or not yet proven. Finding out can run side by side. Building on a result waits until that result is agreed, made and validated. Otherwise the second job quietly chooses for the first.

Before you dispatch such a job, write one line in the log, and put the same facts in its brief:

```text
J9 waits for J8 · decision: D5, which engine the Kestrel has (the person) · source: docs/engines/kestrel.md · needs: D5 answered, J8 built it and measured revs, load and gear changes on it, evidence opened by root · released by: root, here and by hc send · now: loop cutter, loudness checks, the list of inputs it needs · held: voice, clips and their tests
```

| Field | Says |
|---|---|
| decision | What has to be settled, its number, and who settles it |
| source | The one document the held work must be made from. Its version and commit come with the release |
| needs | What must be true first: the decision made, the thing built, the evidence that shows it works |
| released by | The root, after its review (7.14), in the log and to the worker, naming the version and commit. A draft, a worker's "done" or a quiet terminal is not a release |
| now | What the job may do today, because no answer to the decision would change it |
| held | What it must not start |

- **A job of which nothing can start yet is planned,** and not dispatched: `coordinator job plan J9 … --needs J8 D5` (7.9). It needs no line like the one above until it is opened.
- **An order is no dependency.** What the person wants first goes first, and holds nothing behind it: a place that it cannot use goes to the next job that can start.
- **Hold parts, not whole jobs.** Dispatch the free part now. At the hold the worker hands off as partly done and waits. The release goes to it, or to a new dispatch from its commit if it is gone (section 3).
- **No line, no hold.** A job that takes nothing from another is dispatched as usual. The same subject, the same role or a tidier order is no reason to wait, and a source that is already settled and in use needs no new release: name its commit in the brief.
- **When a released source changes,** it gets a new version. In the log, mark `stale` what each consumer made from the old one, and tell live workers to stop those parts. Each consumer checks its work against what changed, redoes only what is affected, and proves it again. Until then nothing stale is reported as done.

**The engine example.** The person and the root choose the Kestrel's engine from written options (D5). Only then does a `simulation-engineer` build it, check it, and publish a versioned specification with the revs, load and gear changes measured on it. The `audio-engineer` has prepared tools and its list of inputs meanwhile, and makes the voice, clips and tests from that released engine, never from one it picked.

```text
J8 released v1 · docs/engines/kestrel.md v1 at 7c6b5a4 · evidence data/engines/kestrel/drive-v1.csv opened by root · told J9
J8 released v2 · docs/engines/kestrel.md v2 at 3e2d1c0 · changed: limiter 6800 to 6500 · J9 stale: limiter clip and its test; the rest checked, unaffected
```

**An example that is not a game.** An interface is being redesigned, and its reference page has to follow. The writer can build the page template now. The endpoint pages and their sample replies come from the released interface and what it really returns, not from the proposal. The landing page needs nothing from it, so it has no line and is not held.

```text
J4 waits for J3 · decision: D2, how results are paged (the person) · source: api/schema.yaml · needs: D2 answered, J3 built it, its contract tests pass, real replies saved · released by: root, here and by hc send · now: page template, list of questions · held: endpoint pages, sample replies
```

### A vehicle, from concept to model

A vehicle concept is shown to two strangers before the modelling part of any `vehicle-artist` job is released, blockout included. They say what they recognise in it, if anything. The `identification-check` skill has the picture, the question and how to sort the answers. It is mandatory for every new vehicle, remodel or changed concept, and the root runs it:

1. **Hold the modelling** in the dispatch line and the brief, unless the log already has a result for that exact concept:

    ```text
    J9 waits for its identification check · decision: none, unless the result is ambiguous (then the person) · source: docs/pictures/kestrel/concept-1.png · needs: two blind answers logged, result none named or the person's yes · released by: root, here and by hc send · now: the neutral picture, budgets, camera set-up · held: blockout, model, textures
    ```

2. **Look at the picture yourself:** the concept alone, no titles or notes, a neutral file name. Copy it into two empty folders outside the project.
3. **Start two fresh reviewers** with the same words. Add nothing: no name, no reference, no reason. Labels and folder names count too.

    ```sh
    hc run --bg --name j9-look-1 --label job=J9 --cwd /path/to/blind/j9-look-1 visual-reviewer "Image: /path/to/blind/j9-look-1/picture-1.png. What, if anything, do you recognise the vehicle in this picture as? If you recognise a specific one, name it, say how confident you are (low, medium or high), and list the visible features that make you say so. If more than one comes to mind, list each, most likely first. If nothing, say so. Report with hc send $HC_TERMINAL_ID."
    hc run --bg --name j9-look-2 --label job=J9 --cwd /path/to/blind/j9-look-2 visual-reviewer "Image: /path/to/blind/j9-look-2/picture-1.png. What, if anything, do you recognise the vehicle in this picture as? If you recognise a specific one, name it, say how confident you are (low, medium or high), and list the visible features that make you say so. If more than one comes to mind, list each, most likely first. If nothing, say so. Report with hc send $HC_TERMINAL_ID."
    ```

4. **Sort and log** when both have answered. Keep both answers word for word with the project's review pictures, and close both terminals.

| Result | What the root does |
|---|---|
| Neither names a specific vehicle: `none named` | Releases the modelling, naming the concept and its commit |
| Both name the same one, at any confidence: `converging` | Keeps the hold. While nobody has approved the picture, sends both answers to the artist, who changes the features they cite. The new concept goes to two new reviewers. Once the person has approved it, nothing is changed: it goes to them, as below |
| Anything else: `ambiguous` | Keeps the hold. Shows the person the picture and both answers, with a recommendation, as a numbered decision (7.8). Then the person decides |

```text
J9 identification · concept-1.png at 1a2b3c4 · j9-look-1: <maker model>, high (lamps, roofline) · j9-look-2: <maker model>, low (lamps) · converging · modelling held · back to J9: lamps, then roofline
J9 identification · concept-2.png at 5d4c3b2 · j9-look-3: none · j9-look-4: <another model>, low (grille) · ambiguous · modelling held · D6 to the person
J9 identification · concept-3.png at 7c6b5a4 · j9-look-5: none · j9-look-6: none ("a small 1970s hatchback") · none named · modelling released to J9
```

- **It is not the shape check.** Whether the finished model matches its concept is judged later, with `reference-match` and a blind look at the pair (7.14). Passing one says nothing about the other.
- **It is not a legal opinion.** Report it as what two reviewers recognised, in those words, and never as proof that a design is original or free to use.

### A screen, from design to check

A menu, a page or a panel passes through several hands. Nobody in this table approves their own work.

| Step | Who | Ends with |
|---|---|---|
| 1. Design | `ui-ux-designer` | Pictures of what is there, what is wrong with it, then numbered options, the state table and acceptance checks |
| 2. Approve | The person | Their words and the date beside the decision (7.8). A yes to one screen is not a yes to the style of the rest |
| 3. Release | The root | The designer writes the approval and the approved pictures into the design system. The root releases that version and commit to the builder, as above |
| 4. Build | The engineer who owns the code: `gameplay-engineer` in a game | The commit, its tests, and pictures of the running screens |
| 5. Check | A fresh `ui-ux-designer` for the visual-regression matrix, a `visual-reviewer` for a blind look, and a `test-reviewer` where the tests are the proof (7.14) | A result for each screen, state, input and size. Faults go back to step 4 |
| 6. Accept | The person | Their words and the date. A new baseline is approved here, never in step 4 or 5 |

- **The checker neither designed nor built it.** The same role is fine, the same terminal is not. Where being wrong would be costly, start the check on a launcher with another model than the designer's.
- **Putting back an approved look needs no design job.** If the approved picture already says what is right, start at step 4 and check it as in step 5.
- **The build waits for the approval,** in parts:

```text
J12 waits for J11 · decision: D8, which pause menu (the person) · source: docs/design/system.md · needs: D8 answered, J11 wrote its state table and approved pictures into the source, evidence opened by root · released by: root, here and by hc send · now: list of components in the code, tests for opening and closing the menu · held: layout, styles, new components
```

- **The builder's launcher is chosen for the build,** as for any dispatch (section 5), whatever the designer ran on. `[roles]` stays as it is. A menu is judged by trying it, so here it is `opus-high`, and the label says so, also where that is the role's usual launcher:

```sh
hc run --bg --name j11-pause-design --label job=J11 --cwd /path/to/worktrees/j11-pause-design ui-ux-designer "J11. Goal: a pause menu that can be used with every input the game supports. Style authority: docs/design/system.md and the pictures it names. Scope: docs/design/ only. Not in scope: game code. Done when: today's menu is pictured and its faults listed, and each open choice has numbered options with pictures. Send back: the options, the state table and a handoff. The root is $HC_TERMINAL_ID: report with hc send $HC_TERMINAL_ID when done or stuck."
hc run --bg --name j12-pause-build --label job=J12 --label launcher=opus-high --cwd /path/to/worktrees/j12-pause-build gameplay-engineer "J12. Goal: build the pause menu as released: docs/design/system.md v3 at 5d4c3b2, option 2 of D8. Scope: game/menu/pause/ and its tests. Not in scope: docs/design/, approved pictures. Done when: every acceptance check passes and each state is pictured from the running game. Send back: the pictures and a handoff. The root is $HC_TERMINAL_ID: report with hc send $HC_TERMINAL_ID when done or stuck."
```

## 7. Adopting it in a project

For a game or anything else, the steps are the same.

1. **Install and hook up** as in sections 3 and 5 of the guide. `python3 install.py snippet` prints the lines for the project's instruction file, with this page's path in them.
2. **Make the context index.** Copy `examples/project-context.md` into the project, where it keeps such pages, and name it in the instruction file. Fill in one line for each subject the project really has, from what exists: its documents, where decisions are written, branches and handoffs worth knowing, and the paths. Keep it an index: it points, and holds no content of its own. The root does not edit project files, so making it is a worker's small first job.
3. **Add the downstream table** to the same page, only for dependencies people have actually been caught out by. Three true lines beat thirty guesses.
4. **Keep it current through handoffs.** When a job adds a document, a decision place or a consumer, its brief says to update the index line in the same commit. The index is a shared file with one owner at a time (7.4).
5. **Not a game?** Add your own roles (section 9 of the guide), give each a line in the directory above, and write the index's subjects in your project's words. Everything on this page is the same: discussion or action, the record, the existing worker, the launcher, downstream.

A documentation site, for example, might have the subjects "landing page", "API reference" and "build", the roles `web-engineer` and `release-manager`, and one downstream line: when a public interface changes, the reference page for it needs a look.

## 8. A worked scenario

A racing game. The run log holds this line from yesterday:

```text
J2 dispatched · j2-engine-audio (t4d) · audio-engineer · /path/to/worktrees/j2-engine-audio · branch j2-engine-audio from 1a2b3c4 · scope audio/engine/, docs/audio/
```

1. **"Why is the Gorse quieter than the Nettle at idle?"** A question: discussion. The index's line for engine sound names `docs/audio/engine-sounds.md` and decision D4. The root reads both and answers from them: the Gorse was left under the loudness target on purpose, D4, in the person's words and with its date. Nothing is dispatched.
2. **"Make the Gorse's idle 2 dB louder."** An action. The directory gives `audio-engineer`. The log says J2 owns `audio/engine/`, at `t4d`. That address is yesterday's, so the root looks now, with the three commands of section 3. `j2-engine-audio` is live, its parent is the root, its folder is the J2 worktree, and it is waiting after its handoff. The work is inside J2's scope, so the root reuses it:

    ```sh
    hc send j2-engine-audio "J2, a follow-up in the person's words: make the Gorse's idle 2 dB louder. Same scope. Done when the part-by-part loudness table shows it and nothing else moved. Hand off again and report with hc send $HC_TERMINAL_ID."
    ```

3. **The next morning the root has restarted.** The log still says `t4d`. `hc get j2-engine-audio` shows `state` `finished`, and `hc ls` no longer lists it. The address is history, and so is the name: a new terminal could be given it. The work is in git: the J2 worktree is clean and its branch ends at the handoff's commit. A further change is a new job, J5, in a new worktree from that commit.
4. **"Find three free tracks for the menu and put the best in on a branch."** An action, and music: `audio-engineer` again. But J5 owns `audio/engine/`, not `audio/music/`. The same role is not the same worker, so this is a new dispatch, J6, with `audio/music/` and the licence record in scope. Downloading a track is an outward action: the brief carries the person's approval for it, or the job stops at a list.
5. **Which launcher for J6?** The person picks the track by ear, so it is judged by trying it: `opus-high` (step 4 of section 5). That is what `audio-engineer` starts on without a label, so the dispatch has none. The root checks with `hc get` and `hc read` that the session shows the Opus version expected, at high effort, in auto mode.
6. **J6 hands off and passes review.** The root writes its `result` line, closes it, and puts the shortlist under its next answer to the person as a numbered item, because they have to pick (`tell: decide`, 7.9). It also logs `J6 outcome · task: music shortlist with licence table · low, reversible · audio-engineer · opus-high · gates: every source page read and dated, root opened three · retries 0 · passed`. That is not `excessive`: nothing simpler was tried. If shortlists come round again, a trial on `sonnet-high` with the same brief would say.
7. **J5 hands off a new Gorse loop set.** Its handoff lists one downstream line: the project's table says a changed engine sound needs the sound test page regenerated, status `not started`. No live worker owns `tools/sound-test/`, so the root dispatches J7 with only that path in scope, from J5's commit. Making a page of results again is clear work that can be checked (step 4 of section 5), so it adds `--label launcher=sonnet-high`. It logs it, with `J7 subject · Gorse`: the same card as J5's. J5's terminal is closed after review. The person is told the Gorse is done when J7's commit and its page have been opened too: one `ready` on its card. J7's own result is `history`.

## 9. With a coordinator

The root and the project's coordinator share this page (7.17). What the person says comes to the root, and what a worker says comes to the coordinator. So does what a replaced root, or a worker it still has, has left to say: never to the new root. The root answers the person at once, and leaves the waiting and the long checks to the coordinator.

| The message | The root | The coordinator |
|---|---|---|
| **Discussion** | Answers from the record (section 2). Sends nothing | Hears nothing of it |
| **Action** | Settles the scope with the person if it is open. Then sends their words with the scope and the limits: `coordinator start "…"` the first time, `hc send coord-1a2b3c "…"` after that | Logs it as `J3 authorised · "…"`, and goes through sections 3 to 6. Starts each worker from its own terminal, so that the person sees it there in Herdr (7.17) |
| **Status** | Answers at once from the log, and catches the person up (7.9). Asks only for what the log does not say, and does not wait for it | Writes the answer in the log, and sends up two lines at most |
| **Read** | Writes the `read` lines (7.9) | Nothing |
| **Discussed** | Closes the result with `coordinator discussed` (7.9) | Nothing |
| **Review** | Goes through it with the person as the `guided-review` skill says, and writes each answer in the log. Sends the number at once if the answer covers a trial or fix, and says that it is the go, or if work waits for it | Starts what the answer covers. Hears nothing of the rest. What the person put off stays down, and what waits for it stays held |
| **Away** | Asks ahead, lines up work, writes `Person away` and `Person back`, and passes on the go for each job (the `away` skill) | Leaves no place empty while an authorised job can start. May go ahead provisionally with what is cheap to undo, in a job of its own, two at most |
| **An answer** | Writes it in the log in the person's words, then sends the number | Passes it on word for word, and releases what waited for it |
| **"Stop"** | Sends it at once, before anything else | Interrupts the worker, and logs where the work stands |
| **A question, a blocker or a result from below** | Gets only what the person or the root has to settle. Finishes the subject it is on with the person, and then brings it. A permission question does not wait | Settles what it can. Sends the rest up, once (7.17) |

A scenario like the one in section 8 runs the same way. In step 2 the root sends "make the Gorse's idle 2 dB louder", in the person's words, to the coordinator. That finds J2 and reuses it, and steps 3 to 7 are its own. The root comes back in where the person does: they pick a track in step 6, and are told in step 7.
