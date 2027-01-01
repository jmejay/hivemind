"""Tests for the job store (bin/hm_jobs.py) and the helper's `job` and `board`. Stdlib only, offline.

The store's own rules are tried on a throwaway folder. What the helper does with it is tried as in test_coordinator.py:
the installed `bin/coordinator`, the real hc in a private session, and stand-in agents.
"""
from __future__ import annotations

import fcntl
import functools
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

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

    def test_one_broken_record_stands_in_the_way_of_its_own_job_only(self):
        for job, scope in (("J3", "a/"), ("J4", "b/"), ("J5", "c/"), ("J6", "d/"), ("J7", "e/")):
            self.store.open(job, FACTS, [scope], [])
        whole = json.loads(self.store.path("J4").read_text())
        self.store.path("J3").write_text("")  # a file that was made and never written
        self.store.path("J4").write_text(json.dumps({**whole, "scope": None}))
        self.store.path("J5").write_text("null")
        self.store.path("J6").write_bytes(b"\xff\xfe")
        self.assertEqual([record["id"] for record in self.store.all()], ["J7"])
        self.assertEqual(self.store.broken(), ["J3", "J4", "J5", "J6"])
        record = self.store.open("J8", FACTS, ["f/"], ["J3", "J7"])
        self.assertEqual(self.store.waiting(record, set()), ["J3", "J7"])  # not known to be over, so still waited for
        with self.assertRaises(hm_jobs.Wrong):
            self.store.open("J3", FACTS, ["g/"], [])  # its number stays used

    def test_a_job_whose_record_is_broken_can_be_closed_and_what_was_there_is_kept(self):
        self.store.open("J3", FACTS, ["a/"], [])
        self.store.path("J3").write_text("{half")
        aside = self.store.close_broken("J3", hm_jobs.CLOSED)
        self.assertEqual(aside.read_text(), "{half")
        self.assertEqual((self.store.get("J3")["status"], self.store.broken()), ("closed", []))
        self.refused("never used twice", "J3", FACTS, ["a/"], [])

    def test_a_full_disk_leaves_the_record_as_it_was_and_no_draft_beside_it(self):
        before = self.store.open("J3", FACTS, ["a/"], [])
        with mock.patch.object(hm_jobs.os, "fsync", side_effect=OSError(28, "No space left on device")):
            with self.assertRaises(OSError):
                self.store.change("J3", "closed", status=hm_jobs.CLOSED)
        self.assertEqual(self.store.get("J3"), before)
        self.assertEqual([p.name for p in self.store.folder.iterdir()], ["J3.json"])

    def test_a_program_that_hangs_with_the_store_in_hand_stops_nobody_for_good(self):
        self.store.open("J3", FACTS, ["a/"], [])
        held = os.open(self.store.folder, os.O_RDONLY)
        self.addCleanup(os.close, held)
        fcntl.flock(held, fcntl.LOCK_EX)
        quick = functools.partial(hm_jobs.take, seconds=0.2)
        with mock.patch.object(hm_jobs, "take", quick):
            self.refused("locked by another program", "J4", FACTS, ["b/"], [])

    def test_a_job_from_before_the_store_is_met_when_the_log_calls_it_closed(self):
        record = self.store.open("J4", FACTS, ["b/"], ["J1", "J2"])
        self.assertEqual(self.store.waiting(record, {"J1"}), ["J2"])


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

    def test_a_log_that_cannot_be_written_loses_no_line(self):
        project, root, coordinator = self.coordinated("full")
        folder, log = self.worktree(project, "j3"), self.log_of(project)
        log.chmod(0o400)
        self.addCleanup(log.chmod, 0o600)
        done = self.opened(coordinator, "J3", folder, "--scope", "a/", "--subject", "the Nettle's lamps")
        self.assertEqual(done.returncode, 1)
        self.assertIn("the run log does not", done.stderr)
        self.assertIn("are checked against the scope of J3", done.stdout)  # the rest is done all the same
        log.chmod(0o600)
        command = done.stderr.strip().splitlines()[-1]  # as it is shown, from a shell of the coordinator's
        again = subprocess.run(["sh", "-c", command], env=dict(self.box.env, HC_TERMINAL_ID=coordinator), capture_output=True, text=True)
        self.assertEqual(again.returncode, 0, again.stderr)
        self.assertRegex(log.read_text(), r"(?m)^J3 dispatched · j3-lamps · .* · scope a/\nJ3 subject · the Nettle's lamps\n\Z")

    def test_a_job_from_before_the_store_goes_on_without_a_record(self):
        project, root, coordinator = self.coordinated("older")
        log, folder = self.log_of(project), self.worktree(project, "j14")
        with log.open("ab") as old:  # an old log, with a byte in it that is no text
            old.write("J1 dispatched · j1-lamps (t4) · gameplay-engineer · /w/j1 · branch j1 from 1a2b3c4 · scope a/\n"
                      "J2 dispatched · j2-blind · visual-reviewer · /b/j2\n".encode() + b"caf\xe9\n")
        self.assertIn("a number is never used twice", self.opened(coordinator, "J1", folder, "--scope", "a/").stderr)
        self.assertEqual(self.opened(coordinator, "J14", folder, "--scope", "b/", "--needs", "J1").returncode, 0)
        self.assertEqual(self.opened(coordinator, "J2", self.worktree(project, "j2"), "--scope", "c/").returncode, 0)  # only its blind check came before
        self.assertIn("waits for J1", self.tool(coordinator, "board").stdout)
        noted = self.tool(coordinator, "job", "lessons", "J1", "--used", "all-1")
        self.assertEqual((noted.returncode, "has no record" in noted.stdout), (0, True), noted.stderr)
        done = self.tool(coordinator, "job", "close", "J1", "killed · branch kept")
        self.assertEqual((done.returncode, "has no record" in done.stdout), (0, True), done.stderr)
        self.assertTrue(log.read_text(errors="replace").endswith("· J1\nJ1 closed · killed · branch kept\n"))
        self.assertNotIn("waits for", self.tool(coordinator, "board").stdout)
        self.assertIn("closed", self.tool(coordinator, "job", "close", "J1", "again").stderr)
        self.assertIn("no J9", self.tool(coordinator, "job", "close", "J9", "never was").stderr)

    def test_a_broken_record_is_on_the_board_and_stops_no_other_command(self):
        project, root, coordinator = self.coordinated("torn")
        three, four = self.worktree(project, "j3"), self.worktree(project, "j14")
        self.assertEqual(self.opened(coordinator, "J3", three, "--scope", "a/").returncode, 0)
        key = self.got(coordinator)["name"][6:]
        record = self.box.root / "state" / "hivemind" / key / "jobs" / "J3.json"
        record.write_text("{half")
        opened = self.opened(coordinator, "J14", four, "--scope", "b/")
        self.assertEqual(opened.returncode, 0, opened.stderr)
        self.assertIn("The record of J3 cannot be read", opened.stdout)
        said = self.tool(coordinator, "board")
        self.assertEqual(said.returncode, 0, said.stderr)
        self.assertIn(f"J3 · its record cannot be read: {record}", said.stdout)
        self.assertRegex(said.stdout, r"(?m)^J14 · ")
        closed = self.tool(coordinator, "job", "close", "J3", "killed · branch kept")
        self.assertEqual(closed.returncode, 0, closed.stderr)
        self.assertTrue(self.log_of(project).read_text().endswith("J3 closed · killed · branch kept\n"))
        self.assertIn("1 open, 1 closed", self.tool(coordinator, "board").stdout)

    def test_a_folder_inside_a_checkout_stands_for_the_checkout(self):
        project, root, coordinator = self.coordinated("inside")
        inner = self.worktree(project, "j3") / "art"
        inner.mkdir()
        (project / "art").mkdir()
        self.assertIn("the main checkout", self.opened(coordinator, "J3", project / "art", "--scope", "a/").stderr)
        self.assertEqual(self.opened(coordinator, "J3", inner, "--scope", "a/").returncode, 0)
        self.assertEqual(json.loads(self.tool(coordinator, "job", "show", "J3").stdout)["worktree"], str(inner.parent))


if __name__ == "__main__":
    unittest.main()
