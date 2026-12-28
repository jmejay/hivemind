# Lessons for engineering

- **Give every headless run an empty home of its own.** A run that reads the real profile or settings measures that machine's history, and one that writes them damages it. Start each process with a scratch home folder, the import step included. *Evidence:* banger-rally, December 2026, `docs/0.13.0-release.md` (the checks on 0.13.0: "Every Godot process had an empty home of its own inside a scratch folder").
- **Measure a named commit from a throwaway copy.** Numbers taken in a live worktree include whatever is uncommitted there. Export the commit into a scratch folder and name it beside every figure. *Evidence:* banger-rally, 25 December 2026, `docs/performance-0.13.md` (code measured: `f38ca6e`, "taken with `git archive` into throwaway copies").
