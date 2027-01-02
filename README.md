# hivemind

Run a project with a team of AI agents that gets better at the job each time it does one.

One **root** agent talks with you. One **coordinator** for each project runs the work. **Workers** do it:
each is an agent in its own named terminal and its own git worktree, with one role and one job. hivemind is
the set of roles, rules and checks that keeps that team honest, and the loop that feeds what it learns back in.

## Why use it

- **Workers learn, and the lessons stick.** Every handoff ends with proposed lessons, each with evidence
  you can open. The coordinator reviews them. The ones that hold beyond the project are committed here and
  installed again, on your computer and without waiting for you, so the next worker in that role reads them before
  it starts. A mistake made once is a rule the whole team has from then on.
- **The lessons prune themselves.** A lessons file holds at most 30 entries, and the installer enforces
  it, with a warning from 24. Every handoff says which lessons the worker used and which were wrong, by their numbers, and
  `coordinator lessons` counts that across your projects, so when a file is full the weakest entry goes to make room for the new one.
- **It learns which model is enough.** Each job's outcome is logged as `passed`, `insufficient`,
  `excessive` or `no result`. The coordinator takes the lightest model and effort that fit each job, going by those
  outcomes and, without any, by the kind of job, instead of running everything on the most expensive one.
- **Nothing is "done" on a worker's word.** A handoff carries evidence: pictures, measurements, the commit.
  The coordinator opens it before it counts. Visual work can also go to a blind reviewer, who sees only the picture and one
  neutral question and has no history to be polite about. Code can go to a test reviewer, who breaks the
  change on purpose to see whether its tests notice. A designer never approves its own design: you do, and
  someone who neither designed nor built the screen checks it.
- **You talk while it works.** The coordinator starts the workers, answers them, checks what they hand in and
  closes them, and what they send goes to it. The root is free for you. It gets only what you have to decide, what
  is really stuck, and what it asked for. If the coordinator is lost, its workers carry on, and the next one picks
  them up from the log. One coordinator for each project, one worker for each job: the launcher sees to that.
- **A question does not start work.** The root decides first whether a message is discussion or action, and
  answers from the project's record when it can. For an action, a live worker is reused before another is started.
- **You hear what matters.** You follow subjects, not jobs: each has one card that changes as the work does.
  You are told when there is something to decide or approve, something ready to try, a significant problem, or
  something only you can unblock, in plain words, with one command to run or one path to open. It stays on the list, across
  restarts and days, until you say "read J3" or "read Nettle", answer it or talk it through. None of these but an answer closes a decision:
  open ones come back until you give one. Routine work is not announced, but every job is reviewed and is in the dated run log.
- **Your open questions, one at a time.** Say "what do I still have to decide?" and the root collects every open
  decision and playtest from the logs and the handoffs, including those that nobody passed on, and shows the list. Then
  it asks them one by one, with the proof, the choices and a recommendation, and writes down your words with the date
  and what they cover. A clear answer starts the next trial or fix at once. Merging, releasing and pushing are asked
  for one by one. Stop when you like and carry on in another session. [An example](examples/guided-review.md).
- **A night does not stand still.** Say that you are off, and the root asks at once what is likely to come up, and lines up work enough. While you are
  away, a question that is cheap to undo does not stop the work: one job goes on with the recommended answer, on its own branch and marked provisional.
  Two at most, and never for what is public, released, deleted or already approved. You still decide, and see those first when you are back.
- **The coordinator stays light.** Every step of an agent reads its whole conversation again. The coordinator weighs its own, and from 200,000 tokens
  a step it empties it and takes its role again in the same terminal, from the job board, its letter box and the log.
- **It stops before your limit does.** Before each new job the coordinator reads how much of the week is used, if your
  profile says how. From 85% new jobs wait, the running ones finish, and you are told.
- **Parallel work without collisions.** One worktree for each worker, scope stated as paths, and work that
  builds on another job waits until that job's result is released.
- **Nothing goes out without your say.** Publishing, deploying, tagging and pushing stop at an approval
  line. The launcher fails closed: in a forbidden folder or without your account wrapper, nothing starts,
  and it never falls back to another account.
- **Made for more than one kind of project.** What every project uses is the core. What one kind of
  project uses is a pack: `packs/gamedev/` today, a website or data pack when you write one.
- **Safe to install and remove.** The installer records every file it writes, never overwrites one it did
  not write, and uninstalls exactly what it put there.

It is built on Herdr and its `hc` command, which gives each worker its terminal. The full guide is
[`agent.md`](agent.md). The page the root goes through at every message is [`routing.md`](routing.md).

## How the loop runs

    you ◄──► root ──► coordinator ──► worker (role + skills + lessons, own worktree)
                          ▲               │
                          │               ▼
                          └── handoff: evidence + proposed lessons
                                           │
                    coordinator reviews ───┴──► shared lesson committed here ──► install ──► next worker reads it

## What is here

| Path | What |
|---|---|
| [`agent.md`](agent.md) | the guide: quickstart, starting a root, how the root works, a worked example |
| [`routing.md`](routing.md) | discussion or action, the record first, reuse a worker, which role, which model, downstream work |
| `roles/`, `skills/`, `lessons/` | what every project uses: the coordinator, the release manager, the blind visual reviewer, the test reviewer and the UI/UX designer, handoff, review, design, measuring and release skills, and lessons from real jobs |
| `packs/gamedev/` | what a game uses: vehicle and environment artists who use `model-building` and `uv-and-paint` for vehicles and props, a track builder, gameplay, simulation and audio engineers, a game designer, a playtester, and their skills and lessons |
| `protocol/` | the rules every worker gets with its role, and the coordinator's |
| `profiles/` | which account, model and options each role starts with |
| `install.py`, `bin/launch`, `bin/coordinator` | the installer, and the launcher and the coordinator's helper that it installs. The helper keeps a job store: one record for each job, and `coordinator board` for the open ones. Jobs can be [planned before they start](docs/planned-jobs.md), alone or as a version, and `coordinator ready` says which can start now |
| `bin/heavy` | one queue for the heavy jobs of all workers: `heavy -- <command>` runs it when the computer has room. `heavy status`, `heavy hold` while you play, `heavy resume` |
| [`model-outcomes.md`](model-outcomes.md), [`examples/`](examples/project-context.md) | how well each model did on which job, a project context index to copy, how "what finished since I was away?" is answered, and [an evening with a coordinator](examples/coordinator.md) |

A **pack** holds the roles, skills and lessons for one kind of project. `gamedev` is the only one so far.
The guide's section 9 shows how to add one for another kind of work, such as a website.

## Quick start

Needs `zsh`, `git`, `python3` and Herdr's `hc`.

    python3 install.py install --profile profiles/jme.conf --dry-run
    python3 install.py install --profile profiles/jme.conf
    python3 install.py verify
    python3 install.py snippet

`verify` must end with `0 fault(s)`. `snippet` prints the lines to paste into a project's `AGENTS.md` or
`CLAUDE.md`. Then start a root with the prompt in the guide. When you say go, it starts the coordinator.
Coming from a version without one? The guide's section 12 has the steps.

`profiles/jme.conf` names one person's account wrappers and models. Copy it, put in your own, and install
with that: the guide's section 4 has the steps. There is no default profile and no fallback.

To go through your open questions, say so to the root in your own words. If you also want it as a command, link the
skill into the folders of the agents you use. You do this once, by hand, because the installer never touches an
agent's folder. In Claude Code it is then `/guided-review`, and in Codex `$guided-review`. `/review` stays what it is.

    skill="${XDG_DATA_HOME:-$HOME/.local/share}/hivemind/skills/guided-review"
    for agent in ~/.claude ~/.codex; do
      link="$agent/skills/guided-review"
      if [ -d "$agent" ] && [ ! -e "$link" ] && [ ! -L "$link" ]; then
        mkdir -p "$agent/skills" && ln -s "$skill" "$link"
      fi
    done

It leaves a skill of that name alone if you have one. If a wrapper gives an agent another folder, put that folder
after `in`. After an uninstall, remove the links yourself.

## How the work went

Run `bin/coordinator stats` for the last seven calendar days, including today.
Use `stats today`, `stats all` or add `--project DIR` or `--details`.
The [definitions and limits](docs/stats.md) explain which local records count,
how to read the estimates and what remains unknown.

## Tests

    python3 tests/test_hivemind.py
    python3 tests/test_coordinator.py
    python3 tests/test_jobs.py
    python3 tests/test_away.py
    python3 tests/test_mail.py
    python3 tests/test_scope.py
    python3 tests/test_lessons.py
    python3 tests/test_refresh.py
    python3 tests/test_guided_review.py
    python3 tests/test_heavy.py
    python3 tests/test_stats.py

They run in a throwaway home and a private hc session, and never start a real agent.
