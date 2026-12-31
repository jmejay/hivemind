"""Tests for the scope guard: a commit in a job's worktree holds only that job's paths. Stdlib only, offline.

The judging is tried by itself. The rest is tried with real commits, in worktrees that the installed `bin/coordinator`
has opened jobs for, with the real hc in a private session as in test_coordinator.py.
"""
from __future__ import annotations

import os
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_hivemind import SRC  # noqa: E402
from test_coordinator import CoordinatorCase  # noqa: E402

sys.path.insert(0, str(SRC / "bin"))
import hm_jobs  # noqa: E402


class JudgeTest(unittest.TestCase):
    rules = {"job": "J3", "allow": ["art/nettle/", "tests/", "notes.md"], "protect": ["tests/", "art/nettle/reference/"]}

    def test_what_is_outside_the_scope_and_what_is_protected_are_told_apart(self):
        staged = [("M", "art/nettle/lamp.png"), ("A", "notes.md"), ("M", "game/car.gd"), ("D", "art/nettles/x.png"), ("A", "tests/new.py"),
                  ("M", "tests/old.py"), ("D", "art/nettle/reference/side.png"), ("T", "tests/link")]
        outside, harmed = hm_jobs.judge(self.rules, staged)
        self.assertEqual(outside, ["game/car.gd", "art/nettles/x.png"])
        self.assertEqual(harmed, ["tests/old.py", "art/nettle/reference/side.png", "tests/link"])  # new evidence is let through
        said = hm_jobs.refusal(self.rules, outside, harmed)
        for needed in ("J3 may not commit this", "outside its scope (art/nettle/, tests/, notes.md): game/car.gd, art/nettles/x.png",
                       "protected, and not to be changed or deleted: tests/old.py", "git restore --staged", "Do not go round this with --no-verify"):
            self.assertIn(needed, said)

    def test_a_commit_inside_the_scope_is_let_through(self):
        self.assertEqual(hm_jobs.judge(self.rules, [("M", "art/nettle/a/b.png"), ("A", "tests/t.py")]), ([], []))
        self.assertEqual(hm_jobs.judge({"job": "J3", "allow": ["a/"]}, []), ([], []))  # and rules from before `protect`


class GuardTest(CoordinatorCase):
    def opened(self, coordinator: str, job: str, folder: Path, *more: str) -> subprocess.CompletedProcess:
        return self.tool(coordinator, "job", "open", job, "--role", "gameplay-engineer", "--name", f"{job.lower()}-lamps", "--worktree", str(folder),
                         "--branch", folder.name, "--base", "1a2b3c4", *more)

    def commit(self, folder: Path, *paths: str, text: str = "x", options: tuple = ()) -> subprocess.CompletedProcess:
        """A worker's commit: the files written or, with no text, deleted, and then `git commit` with the project's hooks."""
        for path in paths:
            file = folder / path
            if text:
                file.parent.mkdir(parents=True, exist_ok=True)
                file.write_text(text)
            else:
                file.unlink()
        self.git(folder, "add", "-A", "--", *paths)
        return subprocess.run(["git", "-C", str(folder), "-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-q", *options, "-m", "work"],
                              env=self.box.env, capture_output=True, text=True, timeout=60)

    def test_a_commit_outside_the_jobs_paths_is_refused_and_one_inside_them_goes_through(self):
        project, root, coordinator = self.coordinated("fence")
        folder = self.worktree(project, "j3")
        done = self.opened(coordinator, "J3", folder, "--scope", "art/nettle/", "docs/pictures/")
        self.assertIn(f"Commits in {folder} are checked against the scope of J3.", done.stdout, done.stderr)
        self.assertEqual(self.commit(folder, "art/nettle/lamp.txt").returncode, 0)
        refused = self.commit(folder, "art/nettle/lens.txt", "game/car.gd")
        self.assertEqual(refused.returncode, 1)
        for needed in ("hivemind scope guard: J3 may not commit this, and nothing was committed.",
                       "outside its scope (art/nettle/, docs/pictures/): game/car.gd", "Do not go round this with --no-verify"):
            self.assertIn(needed, refused.stderr)
        self.assertNotIn("lens.txt", refused.stderr)
        self.git(folder, "restore", "--staged", "game/car.gd")
        self.assertEqual(self.commit(folder, "art/nettle/lens.txt").returncode, 0)  # the rest, as the refusal says
        log = subprocess.run(["git", "-C", str(folder), "log", "--name-only", "--format="], capture_output=True, text=True).stdout.split()
        self.assertEqual(sorted(log), ["art/nettle/lamp.txt", "art/nettle/lens.txt"])

    def test_the_fence_is_one_worktrees_and_the_main_checkout_has_none(self):
        project, root, coordinator = self.coordinated("each")
        three, four = self.worktree(project, "j3"), self.worktree(project, "j4")
        self.assertEqual(self.opened(coordinator, "J3", three, "--scope", "a/").returncode, 0)
        self.assertEqual(self.opened(coordinator, "J4", four, "--scope", "b/").returncode, 0)
        self.assertIn("J3 may not commit", self.commit(three, "b/x").stderr)
        self.assertIn("J4 may not commit", self.commit(four, "a/x").stderr)
        self.git(four, "restore", "--staged", "a/x")
        self.assertEqual(self.commit(four, "b/x").returncode, 0)
        self.assertEqual(self.commit(project, "anything/at/all").returncode, 0)  # the person's own checkout is nobody's job

    def test_what_is_protected_may_be_added_to_and_never_changed_or_deleted(self):
        project, root, coordinator = self.coordinated("proof")
        self.assertEqual(self.commit(project, "tests/base.txt", "tests/gone.txt").returncode, 0)
        folder = self.worktree(project, "j3")
        self.assertEqual(self.opened(coordinator, "J3", folder, "--scope", "game/", "tests/", "--protect", "tests/").returncode, 0)
        self.assertEqual(self.commit(folder, "tests/new.txt", "game/car.gd").returncode, 0)
        changed = self.commit(folder, "tests/base.txt", text="loosened")
        self.assertEqual(changed.returncode, 1)
        self.assertIn("protected, and not to be changed or deleted: tests/base.txt", changed.stderr)
        self.git(folder, "restore", "--staged", "--worktree", "tests/base.txt")
        self.assertIn("tests/gone.txt", self.commit(folder, "tests/gone.txt", text="").stderr)

    def test_a_scope_is_widened_by_the_coordinator_with_a_reason_and_ends_with_the_job(self):
        project, root, coordinator = self.coordinated("wider")
        folder, other = self.worktree(project, "j3"), self.worktree(project, "j4")
        self.assertEqual(self.opened(coordinator, "J3", folder, "--scope", "a/").returncode, 0)
        self.assertEqual(self.opened(coordinator, "J4", other, "--scope", "b/").returncode, 0)
        self.assertEqual(self.commit(folder, "c/x").returncode, 1)
        for words, needed in ((("--add", "c/"), "--why"), (("--add", "c/", "--why", " "), "say which paths, and in one line why"),
                              (("--add", "b/x/", "--why", "the menu too"), "J4 owns b/")):
            done = self.tool(coordinator, "job", "scope", "J3", *words)
            self.assertNotEqual(done.returncode, 0, words)
            self.assertIn(needed, done.stderr)
        done = self.tool(coordinator, "job", "scope", "J3", "--add", "c/", "--why", "the menu needs its strings")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertTrue(self.log_of(project).read_text().endswith("J3 scope · now a/, c/ · the menu needs its strings\n"))
        self.assertEqual(self.commit(folder, "c/x").returncode, 0)
        self.assertEqual(self.commit(folder, "d/x").returncode, 1)
        self.git(folder, "restore", "--staged", "d/x")
        self.assertEqual(self.tool(coordinator, "job", "close", "J3", "killed · branch kept").returncode, 0)
        self.assertEqual(self.commit(folder, "d/x").returncode, 0)  # its worktree is anybody's again, for the merge
        self.assertIn("only a running job has a scope", self.tool(coordinator, "job", "scope", "J3", "--add", "e/", "--why", "late").stderr)

    def test_a_projects_own_hook_is_left_alone_and_the_coordinator_is_told_what_is_missing(self):
        project, root, coordinator = self.coordinated("theirs")
        hook = project / ".git" / "hooks" / "pre-commit"
        hook.parent.mkdir(exist_ok=True)
        hook.write_text("#!/bin/sh\nexit 0\n")
        hook.chmod(0o755)
        folder = self.worktree(project, "j3")
        done = self.opened(coordinator, "J3", folder, "--scope", "a/")
        self.assertEqual(done.returncode, 0, done.stderr)
        line = f"{self.script} scope-check || exit 1"
        for needed in ("The scope is written, but nothing checks it", f"{hook} is the project's own, and was left alone", line):
            self.assertIn(needed, done.stdout)
        self.assertEqual(hook.read_text(), "#!/bin/sh\nexit 0\n")
        self.assertEqual(self.commit(folder, "b/x").returncode, 0)  # as it said: not checked
        hook.write_text(f"#!/bin/sh\n{line}\n")  # the line, as it was printed
        self.assertIn("J3 may not commit", self.commit(folder, "b/y").stderr)
        self.git(project, "config", "core.hooksPath", str(project / "hooks"))
        again = self.opened(coordinator, "J4", self.worktree(project, "j4"), "--scope", "c/")
        self.assertIn("core.hooksPath", again.stdout)
        self.assertFalse((project / "hooks").exists())

    def test_an_uninstall_a_merge_and_a_guard_it_cannot_read_never_stop_a_commit(self):
        project, root, coordinator = self.coordinated("open")
        folder = self.worktree(project, "j3")
        self.assertEqual(self.opened(coordinator, "J3", folder, "--scope", "a/").returncode, 0)
        guard = Path(subprocess.run(["git", "-C", str(folder), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip()) / hm_jobs.GUARD
        self.assertEqual(self.commit(folder, "b/x").returncode, 1)
        (guard.parent / "MERGE_HEAD").write_text("0" * 40 + "\n")  # what a merge brings in is not this job's doing
        check = subprocess.run([self.script, "scope-check"], cwd=folder, env=self.box.env, capture_output=True, text=True)
        self.assertEqual((check.returncode, check.stderr), (0, ""))
        (guard.parent / "MERGE_HEAD").unlink()
        rules = guard.read_text()
        guard.write_text("{half")
        let = self.commit(folder, "b/x")
        self.assertEqual(let.returncode, 0)
        self.assertIn("could not be checked", let.stderr)
        guard.write_text(rules)
        hook = project / ".git" / "hooks" / "pre-commit"
        helper = Path(self.script)
        self.addCleanup(os.replace, helper.with_suffix(".away"), helper)
        os.replace(helper, helper.with_suffix(".away"))  # as after an uninstall
        self.assertIn(hm_jobs.HOOK_MARK, hook.read_text())
        self.assertEqual(self.commit(folder, "b/y").returncode, 0)

    def test_a_worker_is_told_that_the_fence_is_there(self):
        text = (self.box.templates / "gameplay-engineer.md").read_text()
        for needed in ("A commit that leaves your scope is refused", "never `--no-verify`"):
            self.assertIn(needed, text)


if __name__ == "__main__":
    unittest.main()
