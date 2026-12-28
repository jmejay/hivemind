# Curated experience

Short rules learned on real jobs. Each one is scoped, dated and backed by evidence someone can open. A worker reads the files its role lists before it starts. The project's own rules always win over a lesson.

## Format

One entry per rule, newest first:

    - **The rule, in one line.** Why, in a sentence or two. *Evidence:* project, date, and the commit, picture or document that shows it.

The file an entry lives in is its scope. Here, for every project: `all.md` (every worker), `engineering.md`, `release.md`. In a pack, for one kind of project: `packs/gamedev/lessons/` has `art.md` (anything seen), `vehicle-art.md` and `audio.md`. Use the narrowest file that fits. A new scope is a new file, listed on the `lessons:` line of each role that should read it.

## Life of a lesson

A worker proposes a lesson in its handoff, with its scope and evidence, and never edits these files. The root classes each proposal as no change, project-only or shared. A shared lesson is added to the source by a worker sent for that, reviewed, installed again and logged. The steps are in section 10 of `agent.md`. An entry that proves wrong or stale is removed the same way, with the reason in the commit.

An entry whose evidence is marked **not yet located** came from someone's word rather than a record. Treat it as a hint, and replace the mark with the commit or picture when it is found.
