---
name: audio-sources
description: Use whenever a sound file enters the project, is made from another file, or goes into a build. Keeps licensed assets apart from synthetic sources.
---
# Audio sources: licensed or synthetic

Every sound file is one of two kinds, and the two are never mixed up.

- **Licensed asset:** anything someone else made: a recording, a sample pack, a piece of music. It comes with terms.
- **Synthetic source:** a sound the project makes itself, from its own code, settings or recordings, that can be made again from a named commit.

1. **Two folders, never one.** Use the folders the project names. If it names none, ask the root before adding the first file. A set of samples is wholly one kind or the other, and says which.
2. **A record for each kind,** one line a file. Licensed: maker, where it came from, the licence, the date its terms were read, what they allow (ship in the game, keep in the repository, cut and loop, sell as a soundtrack), the credit line, and where the proof is kept. Synthetic: the script or tool, its commit, its inputs, the exact command, and a hash of the output.
3. **A tool is not its output.** Someone else's simulator or synthesiser is licensed code, even when the sound it renders is yours. Pin it to one commit and one hash, read it before it is built, and never fetch it during a build. Record its licence and what that says about what it makes, keep it out of the product unless those duties are met, and do not copy its presets as your own work.
4. **What is made from a file takes the stricter kind.** A loop cut from a licensed recording is licensed. A mix of licensed and synthetic is licensed. A filter, a rename or a new format never makes a licensed sound synthetic, and neither does copying it by ear or by measurement: a synthetic sound fitted to a recording is treated as licensed, and the study is written down.
5. **The repository holds only what may be handed on:** synthetic sources, and licensed files whose terms allow it. Any other licensed file stays out of the commit. Its line in the record is committed, so that its absence is explained, and the game must still start without it.
6. **Before a build,** every sound file in it has a line in one of the two records, and every credit a licence asks for is on the game's credits or licences screen. A file with no line stops the build: report it.
7. **In your handoff,** list what entered, of which kind, and which lines you added.

Buying, downloading, signing up and writing to a rights holder are outward actions: they need the person's approval for that exact action (the music-sourcing skill).

## Not yet proven

Planned on one project and not built there yet (banger-rally, 28 December 2026, `docs/research/audio-specialist-handoff.md` at `8765d8d`, items S1 to S7). Treat these as a design to try, not as practice.

- *Hypothesis:* one player for both kinds. The game plays every set through the same code and file layout, and only the tool that prepares a set differs, so a licensed set can replace a synthetic one without touching the game.
- *Hypothesis:* a test can keep them apart: it fails if a set in the game is licensed without its papers, or synthetic without its recipe and hashes.
- *Hypothesis:* licensed files kept beside the builds, named by hash and brought in at build time, are enough to keep them out of the repository.
