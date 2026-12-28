---
name: release-check
description: Use when preparing, checking or describing a build, a deployment or a release.
---
# Release check

Four different things: a **local candidate**, a **verified build**, a **live deployment** and a **published release**. Always say which one you mean.

1. **Where it came from.** The commit the build was made from, whether the tree was clean, and what has changed since.
2. **Check the packed files, not the source:** hashes, what is inside each archive, signatures, the version it reports, and that it starts without a window. Report the checks you ran, not the ones planned.
3. **Check switches both ways.** Anything meant only for local use (developer shortcuts, test addresses, debug marks) is on where it should be and off in the build for other people.
4. **Stop before anything outward.** Publish, deploy, tag, push and upload need the person's explicit approval for that exact action, carried in your task. Without it, prepare up to that line and say what the next command would be.
5. **Keep the record.** Old builds, changelogs and notes stay as they are.
6. **Write the checklist for the person** in four numbered sections (Know, Play/test, Decide, Pending/excluded). Numbers never change or get reused.
