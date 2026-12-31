"""Tests for the job store (bin/hm_jobs.py) and the helper's `job` and `board`. Stdlib only, offline.

The store's own rules are tried on a throwaway folder. What the helper does with it is tried as in test_coordinator.py:
the installed `bin/coordinator`, the real hc in a private session, and stand-in agents.
"""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_hivemind import SRC  # noqa: E402
from test_coordinator import CoordinatorCase  # noqa: E402

sys.path.insert(0, str(SRC / "bin"))
import hm_jobs  # noqa: E402

FACTS = {"role": "gameplay-engineer", "terminal": "j3-lamps", "worktree": "/w/j3", "branch": "j3", "base": "1a2b3c4"}


class StoreTest(unittest.TestCase):
    def setUp(self):
        self.home = Path(tempfile.mkdtemp(prefix="hmjobs"))
        self.store = hm_jobs.Store("abc123", self.home)

    def refused(self, needed: str, *args, **more) -> None:
        with self.assertRaises(hm_jobs.Wrong) as why:
            self.store.open(*args, **more)
        self.assertIn(needed, str(why.exception))

    def test_a_record_holds_what_the_dispatch_line_says_and_the_line_is_made_from_it(self):
        record = self.store.open("J3", {**FACTS, "launcher": "sonnet-high", "subject": "Nettle"}, ["art/nettle", "./docs/pictures/nettle/"], ["D5"])
        self.assertEqual(json.loads((self.home / "abc123" / "jobs" / "J3.json").read_text()), record)
        self.assertEqual((record["status"], record["scope"], record["needs"]), ("open", ["art/nettle", "docs/pictures/nettle/"], ["D5"]))
        self.assertEqual(hm_jobs.dispatched_line(record), "J3 dispatched · j3-lamps · gameplay-engineer · /w/j3 · branch j3 from 1a2b3c4 · "
                         "scope art/nettle, docs/pictures/nettle/ · launcher sonnet-high")
        self.assertEqual(list(p.name for p in (self.home / "abc123" / "jobs").iterdir()), ["J3.json"])  # no draft left beside it

    def test_a_number_is_never_used_twice_and_only_a_job_has_one(self):
        self.store.open("J3", FACTS, ["art/nettle/"], [])
        self.store.change("J3", "closed", status=hm_jobs.CLOSED)
        self.refused("never used twice", "J3", FACTS, ["art/other/"], [])
        self.refused("J and its number", "D3", FACTS, ["art/other/"], [])
        self.refused("J and its number", "J03", FACTS, ["art/other/"], [])

    def test_two_running_jobs_never_own_one_path(self):
        self.store.open("J3", FACTS, ["art/nettle/", "game/settings.cfg"], [])
        for scope in (["art/"], ["art/nettle/lamps/"], ["art/nettle/lamp.png"], ["game/settings.cfg"], ["art/*/lamp.png"], ["*.md"]):
            self.refused("J3 owns", "J4", FACTS, scope, [])
        self.assertIsNone(self.store.get("J4"))
        self.store.open("J4", FACTS, ["art/nettles/", "game/settings.cfg.bak", "docs/*.md"], [])  # a name that only starts the same is another path
        self.store.open("J5", FACTS, ["game/settings.cfg"], [], shared="J3 asked for one line in it")
        self.assertEqual(self.store.get("J5")["shared"], "J3 asked for one line in it")
        self.store.change("J3", "closed", status=hm_jobs.CLOSED)
        self.store.change("J5", "closed", status=hm_jobs.CLOSED)
        self.store.open("J6", FACTS, ["art/nettle/"], [])  # a closed job owns nothing

    def test_a_scope_path_stays_inside_the_checkout(self):
        for path in ("/etc/passwd", "../other", "art/../../x", "", "."):
            self.refused("from the top of the checkout", "J3", FACTS, [path], [])

    def test_what_a_job_waits_for_is_met_by_a_closed_job_or_an_answer(self):
        self.refused("by their numbers", "J3", FACTS, ["a/"], ["the lamps"])
        self.refused("by their numbers", "J3", FACTS, ["a/"], ["J3"])
        self.store.open("J3", FACTS, ["a/"], [])
        record = self.store.open("J4", FACTS, ["b/"], ["J3", "D5", "J9"])
        self.assertEqual(self.store.waiting(record, set()), ["J3", "D5", "J9"])
        self.store.change("J3", "dropped", status=hm_jobs.DROPPED)  # given up is not done
        self.assertEqual(self.store.waiting(record, {"D5"}), ["J3", "J9"])
        self.store.change("J3", "closed", status=hm_jobs.CLOSED)
        self.assertEqual(self.store.waiting(record, {"D5"}), ["J9"])

    def test_a_path_covers_what_is_under_it_and_nothing_beside_it(self):
        for pattern, path, said in (("art/nettle/", "art/nettle/lamp.png", True), ("art/nettle", "art/nettle/lamp.png", True),
                                    ("art/nettle", "art/nettles/lamp.png", False), ("art/nettle/", "art/nettle", False),
                                    ("a.md", "a.md", True), ("a.md", "a.mdx", False), ("docs/*.md", "docs/a.md", True),
                                    ("docs/*.md", "src/a.md", False), ("art/*/views", "art/nettle/views/side.png", True)):
            self.assertEqual(hm_jobs.covers(pattern, path), said, (pattern, path))

    def test_a_record_that_cannot_be_read_is_said_and_not_written_over(self):
        self.store.open("J3", FACTS, ["a/"], [])
        self.store.path("J3").write_text("{half")
        with self.assertRaises(hm_jobs.Wrong) as why:
            self.store.change("J3", "closed", status=hm_jobs.CLOSED)
        self.assertIn("cannot be read", str(why.exception))
        self.assertEqual(self.store.path("J3").read_text(), "{half")


class JobTest(CoordinatorCase):
    def opened(self, coordinator: str, job: str, folder: Path, *more: str):
        return self.tool(coordinator, "job", "open", job, "--role", "gameplay-engineer", "--name", f"{job.lower()}-lamps", "--worktree", str(folder),
                         "--branch", folder.name, "--base", "1a2b3c4", *more)

    def test_opening_a_job_writes_its_record_and_the_logs_own_lines(self):
        project, root, coordinator = self.coordinated("store")
        folder = self.worktree(project, "j3")
        done = self.opened(coordinator, "J3", folder, "--scope", "art/nettle/", "docs/pictures/nettle/", "--subject", "Nettle", "--needs", "D5")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("J3 waits for D5", done.stdout)
        self.assertTrue(self.log_of(project).read_text().endswith(
            f"J3 dispatched · j3-lamps · gameplay-engineer · {folder} · branch {folder.name} from 1a2b3c4 · scope art/nettle/, docs/pictures/nettle/\n"
            "J3 subject · Nettle\n"))
        record = json.loads(self.tool(coordinator, "job", "show", "J3").stdout)
        self.assertEqual((record["subject"], record["worktree"], record["needs"]), ("Nettle", str(folder), ["D5"]))
        self.assertTrue(list((self.box.root / "state" / "hivemind").glob("*/jobs/J3.json")))  # outside the project and the install
        self.assertEqual(self.tool(root, "stats", "today").returncode, 0)  # the readers of the log take the line as before

    def test_what_would_break_the_pattern_is_refused_and_nothing_is_written(self):
        project, root, coordinator = self.coordinated("refuse")
        folder, before = self.worktree(project, "j3"), self.log_of(project).read_text()
        for needed, done in (("is not a worktree of", self.opened(coordinator, "J3", self.box.work, "--scope", "a/")),
                             ("the main checkout", self.opened(coordinator, "J3", project, "--scope", "a/")),
                             ("from the top of the checkout", self.opened(coordinator, "J3", folder, "--scope", "/etc/")),
                             ("by their numbers", self.opened(coordinator, "J3", folder, "--scope", "a/", "--needs", "lamps"))):
            self.assertEqual(done.returncode, 1, needed)
            self.assertIn(needed, done.stderr)
        self.assertEqual(self.opened(coordinator, "J3", folder, "--scope", "a/").returncode, 0)
        other, after = self.worktree(project, "j4"), self.log_of(project).read_text()
        for needed, done in (("never used twice", self.opened(coordinator, "J3", other, "--scope", "b/")),
                             ("J3 owns a/", self.opened(coordinator, "J4", other, "--scope", "a/x/"))):
            self.assertEqual(done.returncode, 1, needed)
            self.assertIn(needed, done.stderr)
        self.assertNotEqual(before, after)
        self.assertEqual(self.log_of(project).read_text(), after)
        self.assertIn("no J4", self.tool(coordinator, "job", "show", "J4").stderr)

    def test_a_worker_writes_nothing_in_the_store(self):
        project, root, coordinator = self.coordinated("lane")
        folder = self.worktree(project, "j3")
        worker = self.dispatch(coordinator, "j3-lamps", "gameplay-engineer", folder)
        done = self.opened(worker["address"], "J4", folder, "--scope", "a/")
        self.assertEqual(done.returncode, 1)
        self.assertIn("a worker writes nothing in the run log", done.stderr)
        self.assertFalse(list((self.box.root / "state" / "hivemind").glob("*/jobs/J4.json")))

    def test_the_board_is_the_open_jobs_in_a_line_each(self):
        project, root, coordinator = self.coordinated("board")
        self.assertIn("no job of", self.tool(coordinator, "board").stdout)
        three, four = self.worktree(project, "j3"), self.worktree(project, "j4")
        self.assertEqual(self.opened(coordinator, "J3", three, "--scope", "art/nettle/", "--subject", "Nettle").returncode, 0)
        self.assertEqual(self.opened(coordinator, "J4", four, "--scope", "game/", "--needs", "J3", "D5", "P2", "--launcher", "sonnet-high").returncode, 0)
        self.dispatch(coordinator, "j3-lamps", "gameplay-engineer", three)
        said = self.tool(root, "log", "D5 asked · Nettle · how wide", 'D5 decided · "as the sheet" (the person, 29 Dec 10:15)',
                         "P2 asked · Nettle · drive it", 'P2 tried · "fine" (the person, 29 Dec 10:20)', "P2 reopened · it slides", cwd=project)
        self.assertEqual(said.returncode, 0, said.stderr)
        lines = self.tool(coordinator, "board").stdout.splitlines()
        self.assertRegex(lines[0], r"^J3 · Nettle · gameplay-engineer · j3-lamps \((idle|working)\) · 0 min · scope art/nettle/$")
        self.assertRegex(lines[1], r"^J4 · no subject · gameplay-engineer sonnet-high · j4-lamps \(not live\) · 0 min · waits for J3, P2 · scope game/$")
        self.assertTrue(lines[2].startswith("2 open, 0 closed, 0 dropped."))
        self.assertEqual(self.tool(coordinator, "job", "close", "J3").returncode, 1)  # not without what became of it
        self.assertEqual(self.tool(coordinator, "job", "close", "J3", "t4d killed and removed · branch kept, not merged").returncode, 0)
        self.assertTrue(self.log_of(project).read_text().endswith("J3 closed · t4d killed and removed · branch kept, not merged\n"))
        self.assertIn("closed already", self.tool(coordinator, "job", "close", "J3", "again").stderr)
        self.assertEqual(self.tool(coordinator, "job", "close", "J4", "--dropped", "never started").returncode, 0)
        self.assertTrue(self.log_of(project).read_text().endswith("J4 closed · dropped: never started\n"))
        self.assertEqual(self.tool(coordinator, "board").stdout.splitlines()[0][:36], "0 open, 1 closed, 1 dropped. One job")
        self.assertEqual(self.tool(None, "board", "--project", str(project)).returncode, 0)  # and without hc, from any shell


if __name__ == "__main__":
    unittest.main()
