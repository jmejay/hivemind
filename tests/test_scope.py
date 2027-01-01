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
from test_hivemind import SRC, fenced  # noqa: E402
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
        line = hm_jobs.hook_line(self.script)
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

    def guard_of(self, folder: Path) -> Path:
        done = subprocess.run(["git", "-C", str(folder), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True)
        return Path(done.stdout.strip()) / hm_jobs.GUARD

    def away(self, *names: str) -> None:
        """Files of the install that are gone for the rest of the test, as after an uninstall or half an install."""
        for name in names:
            path = Path(self.script).with_name(name)
            self.addCleanup(os.replace, path.with_name(name + ".away"), path)
            os.replace(path, path.with_name(name + ".away"))

    def test_a_project_hook_with_the_line_goes_on_when_hivemind_is_gone_or_broken(self):
        project, root, coordinator = self.coordinated("ownline")
        hook = project / ".git" / "hooks" / "pre-commit"
        hook.parent.mkdir(exist_ok=True)
        hook.write_text("#!/bin/sh\nexit 0\n")
        hook.chmod(0o755)
        folder = self.worktree(project, "j3")
        line = self.opened(coordinator, "J3", folder, "--scope", "a/").stdout.split("needs this line: ")[1].splitlines()[0]
        hook.write_text(f"#!/bin/sh\nset -e\n{line}\necho theirs >> ran\n")  # as it was printed, in a strict hook that does more after it
        self.assertEqual(self.commit(folder, "b/x").returncode, 1)
        self.assertFalse((folder / "ran").exists())
        said = self.tool(coordinator, "job", "scope", "J3", "--add", "c/", "--why", "one more").stdout
        self.assertIn("by the line in the project's own hook", said)  # and it does not ask for the line again
        self.away("hm_jobs.py")
        self.assertEqual(self.commit(folder, "b/x").returncode, 0)
        self.away("coordinator")
        self.assertEqual(self.commit(folder, "b/y").returncode, 0)
        self.assertEqual((folder / "ran").read_text(), "theirs\ntheirs\n")

    def test_no_fault_of_the_guard_stops_a_commit(self):
        project, root, coordinator = self.coordinated("faults")
        folder = self.worktree(project, "j3")
        self.assertEqual(self.opened(coordinator, "J3", folder, "--scope", "a/").returncode, 0)
        guard = self.guard_of(folder)
        for n, rules in enumerate(("{}", "[]", "null", '{"job": "J3", "allow": 7}', "")):
            guard.write_text(rules)
            done = self.commit(folder, f"b/{n}")
            self.assertEqual(done.returncode, 0, (rules, done.stderr))
            self.assertIn("It was let through", done.stderr)
        self.away("hm_jobs.py")
        self.assertEqual(self.commit(folder, "b/module").returncode, 0)
        broken = Path(self.script)
        whole = broken.read_bytes()
        self.addCleanup(broken.write_bytes, whole)
        broken.write_text("#!/usr/bin/env python3\nthis is no program\n")
        self.assertEqual(self.commit(folder, "b/script").returncode, 0)
        broken.write_text("#!/usr/bin/env python3\nimport argparse\nargparse.ArgumentParser().parse_args()\n")  # a version from before the guard, put back
        self.assertEqual(self.commit(folder, "b/older").returncode, 0)

    def test_a_hook_that_somebody_added_to_is_theirs(self):
        project, root, coordinator = self.coordinated("added")
        folder, hook = self.worktree(project, "j3"), project / ".git" / "hooks" / "pre-commit"
        self.assertEqual(self.opened(coordinator, "J3", folder, "--scope", "a/").returncode, 0)
        hook.write_text(hook.read_text() + "echo and a check of our own\n")
        mine = hook.read_text()
        self.assertEqual(self.opened(coordinator, "J4", self.worktree(project, "j4"), "--scope", "b/").returncode, 0)
        self.assertEqual(hook.read_text(), mine)

    def test_the_check_ends_with_the_job_also_without_its_record_or_after_a_move(self):
        project, root, coordinator = self.coordinated("ends")
        folder, other = self.worktree(project, "j3"), self.worktree(project, "j4")
        for job, where, scope in (("J3", folder, "a/"), ("J4", other, "b/")):
            self.assertEqual(self.opened(coordinator, job, where, "--scope", scope).returncode, 0)
        refused = self.commit(folder, "c/x")
        for needed in ('coordinator job scope J3 --add PATH', 'coordinator job close J3 '):  # the way out is in the refusal itself
            self.assertIn(needed, refused.stderr)
        record = self.box.root / "state" / "hivemind" / self.got(coordinator)["name"][6:] / "jobs" / "J3.json"
        record.write_text("{half")
        self.assertEqual(self.tool(coordinator, "job", "close", "J3", "killed").returncode, 0)
        self.assertEqual(self.commit(folder, "c/x").returncode, 0)
        moved = other.with_name("ends-moved")
        self.git(project, "worktree", "move", str(other), str(moved))
        self.assertEqual(self.commit(moved, "c/y").returncode, 1)
        self.assertEqual(self.tool(coordinator, "job", "close", "J4", "killed").returncode, 0)
        self.assertEqual(self.commit(moved, "c/y").returncode, 0)

    def test_two_open_jobs_in_one_worktree_may_commit_what_either_may(self):
        project, root, coordinator = self.coordinated("pair")
        folder = self.worktree(project, "j3")
        self.assertEqual(self.opened(coordinator, "J3", folder, "--scope", "a/").returncode, 0)
        self.assertEqual(self.opened(coordinator, "J4", folder, "--scope", "b/").returncode, 0)
        self.assertEqual(self.commit(folder, "a/x", "b/x").returncode, 0)
        self.assertIn("J3 and J4 may not commit", self.commit(folder, "c/x").stderr)
        self.git(folder, "restore", "--staged", "c/x")
        self.assertEqual(self.tool(coordinator, "job", "close", "J4", "its worker is gone").returncode, 0)
        self.assertEqual(self.commit(folder, "b/y").returncode, 1)  # J3 still runs
        self.git(folder, "restore", "--staged", "b/y")
        self.assertEqual(self.commit(folder, "a/y").returncode, 0)

    def test_real_merges_squashes_and_picks_pass_and_the_next_commit_is_checked_again(self):
        project, root, coordinator = self.coordinated("merge")
        self.assertEqual(self.commit(project, "game/car", "a/x").returncode, 0)
        folder = self.worktree(project, "j3")
        self.assertEqual(self.opened(coordinator, "J3", folder, "--scope", "a/").returncode, 0)
        name = ["-c", "user.name=t", "-c", "user.email=t@example.invalid"]
        for n, (word, *more) in enumerate((("merge", "--no-edit"), ("merge", "--squash"), ("cherry-pick",))):
            self.assertEqual(self.commit(project, "game/car", "a/x", text=f"main {n}").returncode, 0)
            self.assertEqual(self.commit(folder, "a/x", text=f"mine {n}").returncode, 0)
            subprocess.run(["git", "-C", str(folder), *name, word, *more, "main"], env=self.box.env, capture_output=True, timeout=60)  # clashes in a/x
            (folder / "a" / "x").write_text(f"both {n}")
            self.git(folder, "add", "-A")
            done = subprocess.run(["git", "-C", str(folder), *name, "commit", "-q", "-m", word], env=self.box.env, capture_output=True, text=True, timeout=60)
            self.assertEqual(done.returncode, 0, (word, done.stderr))
            self.assertEqual((folder / "game" / "car").read_text(), f"main {n}", word)
            self.assertEqual(self.commit(folder, "game/mine", text=f"{n}").returncode, 1, word)
            self.git(folder, "rm", "-q", "--cached", "game/mine")
            (folder / "game" / "mine").unlink()

    def test_a_lean_worktree_as_the_guide_makes_it_is_checked_like_any_other(self):
        project, root, coordinator = self.coordinated("lean")
        self.assertEqual(self.commit(project, "docs/pictures/big.txt", "docs/pictures/nettle/a.txt", "art/nettle/a.txt").returncode, 0)
        folder = self.box.work / "lean-j3"
        commands = [line for line in fenced("sh") if line.startswith("git ") and ("--no-checkout" in line or "j3-nettle-lamps sparse" in line
                                                                                    or line.endswith("j3-nettle-lamps checkout"))]
        self.assertEqual(len(commands), 3)  # as the guide gives them
        for line in commands:
            for written, real in (("/path/to/worktrees/j3-nettle-lamps", folder), ("/path/to/project", project), ("<base-commit>", "main")):
                line = line.replace(written, str(real))
            done = subprocess.run(["sh", "-c", line], env=self.box.env, capture_output=True, text=True, timeout=60)
            self.assertEqual(done.returncode, 0, done.stderr)
        self.assertFalse((folder / "docs/pictures/big.txt").exists())
        self.assertEqual(self.opened(coordinator, "J3", folder, "--scope", "art/nettle/", "docs/pictures/nettle/").returncode, 0)
        done = self.commit(folder, "art/nettle/b.txt", "docs/pictures/nettle/a.txt", text="new")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.commit(folder, "art/other.txt").returncode, 1)
        left = subprocess.run(["git", "-C", str(folder), "ls-tree", "-r", "--name-only", "HEAD"], capture_output=True, text=True).stdout.split()
        self.assertIn("docs/pictures/big.txt", left)  # what was left out of the folder is still in the commit
        self.assertNotIn("art/other.txt", left)


class UninstallTest(CoordinatorCase):
    def setUp(self):  # the tests of a class share one home, and each of these takes the install away
        done = self.box.install("install", "--profile", str(SRC / "profiles" / "jme.conf"))
        self.assertEqual(done.returncode, 0, done.stderr)

    def test_install_over_a_version_in_use_and_an_uninstall_leave_no_hook_and_nothing_of_ours(self):
        project, root, coordinator = self.coordinated("bye")
        folder, other = self.worktree(project, "j3"), self.worktree(project, "j4")
        opened = ("--role", "gameplay-engineer", "--name", "x", "--branch", "b", "--base", "1a2b3c4")
        for job, where in (("J3", folder), ("J4", other)):
            done = self.tool(coordinator, "job", "open", job, *opened, "--worktree", str(where), "--scope", f"{job}/")
            self.assertEqual(done.returncode, 0, done.stderr)
        profile = str(SRC / "profiles" / "jme.conf")
        self.assertEqual(self.box.install("install", "--profile", profile).returncode, 0)  # over the one in use
        self.assertEqual(self.box.install("verify", "--skip-hc").returncode, 0)
        hook = project / ".git" / "hooks" / "pre-commit"
        scopes = lambda: sorted((project / ".git").rglob(hm_jobs.GUARD))
        self.assertEqual((hook.exists(), len(scopes())), (True, 2))
        letter = self.box.root / "state" / "hivemind" / "mail" / "coord-abc" / "new" / "1-t9.json"
        letter.parent.mkdir(parents=True)
        letter.write_text("{}")
        marks = self.box.root / "state" / "hivemind" / "stats" / "abc123.tsv"
        marks.parent.mkdir()
        marks.write_text("x")
        dry = self.box.install("uninstall", "--dry-run")
        self.assertIn(f"would remove: {hook}", dry.stdout)
        self.assertEqual((hook.exists(), len(scopes())), (True, 2))
        done = self.box.install("uninstall")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual((hook.exists(), scopes()), (False, []))
        self.assertFalse(self.box.data.exists(), list(self.box.data.rglob("*")) if self.box.data.exists() else "")
        self.assertIn("the records of 2 job(s), 1 letter(s) that nobody has read and the correction marks of 1 project(s)", done.stdout)  # not thrown away unasked
        self.assertTrue(letter.exists() and marks.exists())
        self.assertEqual(self.box.install("uninstall", "--records").returncode, 0)
        self.assertFalse((self.box.root / "state" / "hivemind").exists())
        self.git(folder, "-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-q", "--allow-empty", "-m", "on we go")

    def test_an_uninstall_leaves_a_projects_own_hook_and_says_so(self):
        project = self.project("kept")
        common = self.box.root / "state" / "hivemind" / "abc123" / hm_jobs.GIT_FOLDER
        common.parent.mkdir(parents=True, exist_ok=True)
        common.write_text(f"{project / '.git'}\n")
        hook = project / ".git" / "hooks" / "pre-commit"
        hook.parent.mkdir(exist_ok=True)
        hook.write_text(f"#!/bin/sh\n{hm_jobs.hook_line(self.script)}\n")
        mine = hook.read_text()
        done = self.box.install("uninstall")
        self.assertIn(f"left in place, and it lets every commit through now: {hook}", done.stdout)
        self.assertEqual(hook.read_text(), mine)


if __name__ == "__main__":
    unittest.main()
