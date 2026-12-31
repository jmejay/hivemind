# Lessons for releases

Next number: 5.

- **release-4 · Before an install, compare the source commit in the installed manifest with the base of the branch, and do a dry run.** A branch that is behind the installed copy takes changes back. *Evidence:* hivemind, 29 December 2026, `e7ad06c`: the manifest and the base of its branch were both `6a9d4f6`.
- **release-3 · Before a branch goes to a public main, check every commit since main, not only the last job's.** A push takes them all. One that was asked for after a small job carried 59 commits by several workers. Look at the author address, the added lines and the messages of each. *Evidence:* hivemind, 29 December 2026, `git rev-list --count fafb2b6..6d032c0`.
- **release-2 · Local-only switches fail closed, and are checked both ways on the packed file.** Developer shortcuts came on in a packed build only when three separate conditions all held, the release script stopped if the local mark was set, and both the local build and the same commit built without the mark were checked. *Evidence:* banger-rally, 26 December 2026, `AGENTS.md` ("Releases") and `docs/0.13.0-release.md` item R86.
- **release-1 · Name the commit a build was made from, and what changed since.** A release page stayed trustworthy because it said the build came from `9b0620d` and that later commits changed documents only. *Evidence:* banger-rally, December 2026, `docs/0.13.0-release.md` ("Checked against the source").
