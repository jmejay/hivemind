# hivemind

A worker system for Herdr: one **root** agent talks with you and coordinates, and
**workers** do the work. Each worker is an agent in a named Herdr terminal, started from a role template,
in a git worktree of its own. Workers report straight to the root, hand off with evidence and wait. The
root reviews, and closes them. Nothing is pushed or published without your say.

The full guide is [`agent.md`](agent.md). The page the root goes through at every message is
[`routing.md`](routing.md).

## What is here

| Path | What |
|---|---|
| [`agent.md`](agent.md) | the guide: quickstart, starting a root, how the root works, a worked example |
| [`routing.md`](routing.md) | discussion or action, the record first, reuse a worker, which role, which model, downstream work |
| `roles/`, `skills/`, `lessons/` | what every project uses: the release manager and the blind visual reviewer, handoff, review, measuring and release skills, and lessons from real jobs |
| `packs/gamedev/` | what a game uses: vehicle and environment artists, gameplay, simulation and audio engineers, a game designer, and their skills and lessons |
| `protocol/` | the rules every worker gets with its role |
| `profiles/` | which account, model and options each role starts with |
| `install.py`, `bin/launch` | the installer and the launcher it installs |
| [`model-outcomes.md`](model-outcomes.md), [`examples/`](examples/project-context.md) | how well each model did on which job, and a project context index to copy |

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
