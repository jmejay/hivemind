# hivemind

Run a project with a team of AI agents that gets better at the job each time it does one.

One **root** agent talks with you and coordinates. **Workers** do the work: each is an agent in its own
named terminal and its own git worktree, with one role and one job. hivemind is the set of roles, rules
and checks that keeps that team honest, and the loop that feeds what it learns back in.

## Why use it

- **Workers learn, and the lessons stick.** Every handoff ends with proposed lessons, each with evidence
  you can open. The root reviews them. The ones that hold beyond the project are committed here and
  installed again, so the next worker in that role reads them before it starts. A mistake made once is a
  rule the whole team has from then on.
- **The lessons prune themselves.** A lessons file holds at most 30 entries, and the installer enforces
  it, with a warning from 24. Every handoff says which lessons the worker used and which were wrong, so when a file is full the
  weakest entry goes to make room for the new one.
- **It learns which model is enough.** Each job's outcome is logged as `passed`, `insufficient`,
  `excessive` or `no result`. The root picks the simplest model and effort that the evidence says will do,
  job by job, instead of running everything on the most expensive one.
- **Nothing is "done" on a worker's word.** A handoff carries evidence: pictures, measurements, the commit.
  The root opens it. Visual work can also go to a blind reviewer, who sees only the picture and one
  neutral question and has no history to be polite about. Code can go to a test reviewer, who breaks the
  change on purpose to see whether its tests notice. A designer never approves its own design: you do, and
  someone who neither designed nor built the screen checks it.
- **A question does not start work.** The root decides first whether a message is discussion or action,
  answers from the project's record when it can, and reuses a live worker before starting another.
- **You hear what matters.** You follow subjects, not jobs: each has one card that changes as the work does.
  You are told when there is something to decide or approve, something ready to try, a significant problem, or
  something only you can unblock, in plain words, with the proof or how to try it. It stays on the list, across
  restarts and days, until you say "read J3" or "read Nettle", or answer it. Reading is not approving: open decisions come back
  until you answer. Routine work is not announced, but every job is reviewed and is in the dated run log.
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

    you ──► root ──► worker (role + skills + lessons, own worktree)
             ▲           │
             │           ▼
             └── handoff: evidence + proposed lessons
                          │
           root reviews ──┴──► shared lesson committed here ──► install ──► next worker reads it

## What is here

| Path | What |
|---|---|
| [`agent.md`](agent.md) | the guide: quickstart, starting a root, how the root works, a worked example |
| [`routing.md`](routing.md) | discussion or action, the record first, reuse a worker, which role, which model, downstream work |
| `roles/`, `skills/`, `lessons/` | what every project uses: the release manager, the blind visual reviewer, the test reviewer and the UI/UX designer, handoff, review, design, measuring and release skills, and lessons from real jobs |
| `packs/gamedev/` | what a game uses: vehicle and environment artists, gameplay, simulation and audio engineers, a game designer, a playtester, and their skills and lessons |
| `protocol/` | the rules every worker gets with its role |
| `profiles/` | which account, model and options each role starts with |
| `install.py`, `bin/launch` | the installer and the launcher it installs |
| [`model-outcomes.md`](model-outcomes.md), [`examples/`](examples/project-context.md) | how well each model did on which job, a project context index to copy, and how "what finished since I was away?" is answered |

A **pack** holds the roles, skills and lessons for one kind of project. `gamedev` is the only one so far.
The guide's section 9 shows how to add one for another kind of work, such as a website.

## Quick start

Needs `zsh`, `git`, `python3` and Herdr's `hc`.

    python3 install.py install --profile profiles/jme.conf --dry-run
    python3 install.py install --profile profiles/jme.conf
    python3 install.py verify
    python3 install.py snippet

`verify` must end with `0 fault(s)`. `snippet` prints the lines to paste into a project's `AGENTS.md` or
`CLAUDE.md`. Then start a root with the prompt in the guide.

`profiles/jme.conf` names one person's account wrappers and models. Copy it, put in your own, and install
with that: the guide's section 4 has the steps. There is no default profile and no fallback.

## Tests

    python3 tests/test_hivemind.py

They run in a throwaway home and a private hc session, and never start a real agent.
