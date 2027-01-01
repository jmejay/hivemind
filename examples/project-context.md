# Project context index (an example to copy)

Copy this page into your project, name it in the project's `AGENTS.md` or `CLAUDE.md`, and replace every line with your own. The root reads it before it answers or dispatches (`routing.md`, section 2).

It is an index. Each line points at where something is kept. It holds no content of its own, so it stays short and rarely goes out of date. One job owns it at a time: a job that adds a document, a decision place or a consumer updates its line in the same commit.

## Subjects

| Subject | Read first | Decisions | Earlier work | Paths | Usual role |
|---|---|---|---|---|---|
| Engine sound | `docs/audio/engine-sounds.md` | D4, D7 in `docs/decisions.md` | branch `j2-engine-audio`; `docs/handoffs/j2-engine-audio.md` | `audio/engine/`, `docs/audio/` | audio-engineer |
| Music | `docs/research/music.md` | D9: not decided | branch `music-spike`: research only, nothing in the game | `audio/music/`, `docs/licences/` | audio-engineer |
| Cars | `docs/car-design.md`, `docs/car-remodel-workflow.md` | in the design page, car by car | `docs/pictures/<car>/` | `art/<car>/` | vehicle-artist |
| Menus and screens | `docs/design/system.md`: style authority, components, approved screenshots | D8 in `docs/decisions.md` | `docs/pictures/screens/` | `docs/design/`; the code is `game/menu/` (gameplay-engineer) | ui-ux-designer |
| Releases | `docs/release-rules.md` | `docs/releases/<version>.md` | the last release page | `build/`, `docs/releases/` | release-manager |

A project that is not a game has lines of the same shape:

| Subject | Read first | Decisions | Earlier work | Paths | Usual role |
|---|---|---|---|---|---|
| Landing page | `design/mock-ups/README.md` | `docs/decisions.md` | branch `j1-landing` | `src/pages/index`, `src/styles/` | web-engineer |
| API reference | `docs/style.md` | `docs/decisions.md` | none | `reference/` | web-engineer |

## Where this run's records are

- **Run log:** `docs/runs/worker-log-<date>.md`
- **Cards the person follows** (section 7.9 of the guide): Nettle, Gorse, Kestrel, Music, Menus, 0.14. Changes to hivemind or to panels are not among them: that is a project with a log of its own.
- **Decision and playtest list:** `docs/decisions.md`
- **Handoffs:** `docs/handoffs/`
- **Review pictures, clips and measurements:** `docs/pictures/`, `docs/audio/clips/`, `data/qa/`
- **Model outcomes:** the `outcome` lines in the run logs. Collected in `docs/runs/model-outcomes.md` once there are enough to be worth it.
- **Worktrees:** `/path/to/worktrees/<job>`. **Integration branch:** `main`.
- **Large folders a new worktree leaves out** (7.3 of the guide): `docs/pictures/`, `data/qa/`

## Downstream: when this changes, these need a look

List only what has really been missed before. The producer reports each line in its handoff. The root schedules it, or defers it in writing (`routing.md`, section 6). No worker edits a consumer outside its own scope.

| When this changes | Consumer | What the consumer needs | Consumer's paths |
|---|---|---|---|
| A vehicle model or its textures, under `art/<car>/` | The model viewer | Its catalogue entry, the exported data, the wheel checks | `tools/model-viewer/` |
| An engine's released specification, under `docs/engines/` | The engine sound | The voice, clips and tests checked against the new version, and redone where it differs | `audio/engine/` |
| An engine sound, under `audio/engine/` | The sound test page | The page regenerated from the new clips | `tools/sound-test/` |
| The design system's released version, under `docs/design/` | The screens it says it touches | Built to the new version, then checked against its approved screenshots | `game/menu/` |
| A licensed file added or removed | The licences screen | The credit line, and the test that checks it | `game/menu/licences/` |
| A public interface (not a game) | The API reference | The page for that interface | `reference/` |
