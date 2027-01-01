# Curated experience

Short rules learned on real jobs. Each one is scoped, dated and backed by evidence someone can open. A worker reads the files its role lists before it starts. The project's own rules always win over a lesson.

## Format

One entry per rule, newest first:

    - **engineering-15 · The rule, in one line.** Why, in a sentence or two. *Evidence:* project, date, and the commit, picture or document that shows it.

The number is the entry's own, for good: handoffs name a lesson by it, and its uses are counted under it. A new entry takes the number in the file's `Next number:` line and raises that line by one, in the same commit. A number is never given twice, also after its entry has gone, and better wording keeps the number. `install` stops at an entry without one, and at a number that is there twice: when two branches have each added one, the later one to be merged takes the next free number.

The file an entry lives in is its scope. Here, for every project: `all.md` (every worker), `engineering.md`, `release.md`. In a pack, for one kind of project: `packs/gamedev/lessons/` has `art.md` (anything seen), `vehicle-art.md`, `audio.md`, `track.md` (roads to be driven) and `game-design.md` (players and rules). Use the narrowest file that fits. A new scope is a new file, listed on the `lessons:` line of each role that should read it.

## Life of a lesson

A worker proposes a lesson in its handoff, with its scope and evidence, and never edits these files. The root classes each proposal as no change, project-only or shared. A shared lesson is added to the source by a worker sent for that, reviewed, installed again and logged. A new entry, or better wording of one, needs no go on this computer. A push always does. The steps are in section 10 of `agent.md`. An entry that proves wrong or stale is removed by the same steps, with a go, and with the reason in the commit.

## A file stays short

A worker reads every entry in its files before it starts, so a file holds at most 30. `install` warns from 24 and stops when one holds more than 30. A full file takes a new lesson only when two entries are merged or one is removed in the same commit. `python3 install.py lessons` lists each file, how full it is and its entries. `coordinator lessons` says how often each was named as used and as wrong.

What goes first, in this order: an entry a worker reported wrong and the root agreed; an entry marked **not yet located**; an entry now enforced by a test, a check or a skill's own steps, which no longer needs reading; an entry no handoff has listed under **Lessons used** for longest. Two entries that say nearly the same thing are merged before anything is removed. Section 10 of `agent.md` has the steps.

An entry whose evidence is marked **not yet located** came from someone's word rather than a record. Treat it as a hint, and replace the mark with the commit or picture when it is found.
