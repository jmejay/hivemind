# Lessons for releases

- **Local-only switches fail closed, and are checked both ways on the packed file.** Developer shortcuts came on in a packed build only when three separate conditions all held, the release script stopped if the local mark was set, and both the local build and the same commit built without the mark were checked. *Evidence:* banger-rally, 26 December 2026, `AGENTS.md` ("Releases") and `docs/0.13.0-release.md` item R86.
- **Name the commit a build was made from, and what changed since.** A release page stayed trustworthy because it said the build came from `9b0620d` and that later commits changed documents only. *Evidence:* banger-rally, December 2026, `docs/0.13.0-release.md` ("Checked against the source").
