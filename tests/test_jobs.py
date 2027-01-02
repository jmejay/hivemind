"""Tests for the job store (bin/hm_jobs.py) and the helper's `job` and `board`. Stdlib only, offline.

The store's own rules are tried on a throwaway folder. What the helper does with it is tried as in test_coordinator.py:
the installed `bin/coordinator`, the real hc in a private session, and stand-in agents.
"""
from __future__ import annotations

import fcntl
import functools
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_hivemind import SRC, ResultsCase  # noqa: E402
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


class PlanTest(unittest.TestCase):
    """Jobs that are written down before they start, what each still waits for, and jobs inside a larger one: the store's own rules."""

    def setUp(self):
        self.home = Path(tempfile.mkdtemp(prefix="hmplan"))
        self.addCleanup(shutil.rmtree, self.home, ignore_errors=True)
        self.store = hm_jobs.Store("abc123", self.home)

    def plan(self, job: str, *needs: str, scope: str = "", into: str | None = None, **more) -> dict:
        return self.store.plan(job, {"subject": "Moth", "what": "the lamps are warm", "scope": [scope or f"{job.lower()}/"], "needs": list(needs), "part_of": into, **more})

    def larger(self, job: str = "J20") -> dict:
        return self.store.plan(job, {"subject": "1.4.2", "holds": True})

    def refused(self, needed: str, does, *args, **more) -> None:
        before = {path.name: path.read_bytes() for path in self.store.folder.glob("*")}
        with self.assertRaises(hm_jobs.Wrong) as why:
            does(*args, **more)
        self.assertIn(needed, str(why.exception))
        self.assertEqual({path.name: path.read_bytes() for path in self.store.folder.glob("*")}, before)  # refused, so nothing was written

    def stops(self, job: str, *answered: str) -> list[str]:
        return self.store.stops(self.store.get(job), set(answered))

    def test_a_planned_job_has_no_worker_and_owns_nothing_until_the_same_record_is_opened(self):
        planned = self.plan("J12", "D5", scope="art/moth/")
        self.assertEqual((planned["status"], planned["terminal"], planned["worktree"], planned["opened"]), ("planned", "", "", ""))
        self.store.open("J3", FACTS, ["art/"], [])  # not in the way of a job that runs
        self.refused("J3 owns art/", self.store.open, "J12", FACTS, [], [])
        self.store.change("J3", "closed", status=hm_jobs.CLOSED)
        record = self.store.open("J12", FACTS, [], [])
        self.assertEqual((record["status"], record["scope"], record["needs"], record["subject"], record["what"], record["planned"], record["terminal"]),
                         ("open", ["art/moth/"], ["D5"], "Moth", "the lamps are warm", planned["planned"], "j3-lamps"))
        self.assertEqual([event["what"] for event in record["events"]], ["planned", "opened"])
        self.refused("never used twice", self.store.open, "J12", FACTS, ["b/"], [])

    def test_what_was_planned_is_changed_in_the_plan_and_not_in_passing_when_it_opens(self):
        self.plan("J12", "D5")
        for scope, needs, subject in ((["other/"], [], ""), ([], ["D6"], ""), ([], [], "Harbour")):
            self.refused("job plan J12 --change", self.store.open, "J12", {**FACTS, "subject": subject}, scope, needs)
        self.refused("never used twice", self.plan, "J12")
        self.refused("no J13", self.store.plan, "J13", {"needs": []}, change=True)
        self.assertEqual(self.store.plan("J12", {"needs": []}, change=True)["needs"], [])
        self.assertEqual(self.store.get("J12")["scope"], ["j12/"])  # what was not named stays
        self.store.open("J12", {**FACTS, "subject": "Moth"}, ["j12"], [])  # to say the same again is no change
        self.refused("job scope J12", self.store.plan, "J12", {"scope": ["b/"]}, change=True)

    def test_a_plan_says_what_it_is_and_which_paths_it_will_own(self):
        whole = {"subject": "Moth", "what": "the lamps are warm", "scope": ["art/moth/"]}
        for name in whole:
            self.refused(f"--{name} …", self.store.plan, "J12", {other: value for other, value in whole.items() if other != name})
        self.refused("from the top of the checkout", self.plan, "J12", scope="../x")
        self.refused("by their numbers", self.plan, "J12", "the lamps")
        self.refused("J and its number", self.plan, "D12")
        self.refused("--scope PATH", self.store.open, "J12", FACTS, [], [])  # and so does a job that was never planned

    def test_it_waits_for_each_need_and_for_the_paths_of_a_job_that_runs(self):
        self.store.open("J3", FACTS, ["art/moth/"], [])
        self.plan("J4", "J3", "D5", "P2")
        self.assertEqual(self.stops("J4"), ["J3", "D5", "P2"])
        self.assertEqual(self.stops("J4", "D5"), ["J3", "P2"])
        self.plan("J5", scope="art/")
        self.assertEqual(self.stops("J5"), ["J3, which runs and owns art/moth/"])
        self.plan("J6", "J3", scope="art/")  # said once and not twice
        self.assertEqual(self.stops("J6"), ["J3, which runs and owns art/moth/"])
        self.store.change("J3", "closed", status=hm_jobs.CLOSED)
        self.assertEqual((self.stops("J4", "D5", "P2"), self.stops("J5"), self.stops("J6")), ([], [], []))

    def test_a_need_that_can_never_come_says_so(self):
        self.plan("J4", "J9", "J5", "J6")
        for job in ("J5", "J6"):
            self.plan(job)
        self.store.change("J5", "dropped", status=hm_jobs.DROPPED)
        self.store.path("J6").write_text("{half")
        self.assertEqual(self.stops("J4"), ["J9 (the job store does not have it)", "J5 (given up: job plan J4 --change --needs …)", "J6 (its record cannot be read)"])

    def test_jobs_that_would_wait_for_each_other_are_refused(self):
        self.larger()
        self.plan("J12", "J13")
        self.refused("J13 → J12 → J13", self.plan, "J13", "J12")
        self.plan("J14", "J20")
        self.refused("J12 → J20 → J12", self.store.plan, "J12", {"part_of": "J20", "needs": ["J20"]}, change=True)
        self.refused("J14 → J20 → J14", self.store.plan, "J14", {"part_of": "J20"}, change=True)  # it waits for all that is in it

    def test_a_larger_job_is_finished_when_all_in_it_are(self):
        self.larger()
        self.plan("J30", "J20")
        self.assertEqual(self.stops("J30"), ["J20"])  # nothing in it is not all of it done
        for job in ("J12", "J13", "J14"):
            self.plan(job, into="J20")
        for job in ("J12", "J13"):
            self.store.change(job, "closed", status=hm_jobs.CLOSED)
        self.assertEqual(self.store.standing("J20"), (hm_jobs.PLANNED, {"J12": "closed", "J13": "closed", "J14": "planned"}))
        self.assertEqual(self.stops("J30"), ["J20"])
        self.store.change("J14", "dropped", status=hm_jobs.DROPPED)  # given up: it is not waited for any more
        self.assertEqual((self.store.standing("J20")[0], self.stops("J30")), (hm_jobs.CLOSED, []))
        self.plan("J15", into="J20")  # more work in it, and it is not finished
        self.assertEqual((self.store.standing("J20")[0], self.stops("J30")), (hm_jobs.PLANNED, ["J20"]))

    def test_a_larger_job_is_never_called_finished_while_a_record_cannot_be_read(self):
        self.larger()
        self.plan("J12", into="J20")
        self.plan("J13", into="J20")
        self.store.change("J12", "closed", status=hm_jobs.CLOSED)
        self.store.path("J13").write_text("{half")
        self.assertEqual(self.store.standing("J20")[0], hm_jobs.PLANNED)

    def test_a_larger_job_is_no_job_to_start_and_goes_in_no_other(self):
        self.larger()
        self.larger("J21")
        self.plan("J12")
        self.refused("start the jobs in it", self.store.open, "J20", FACTS, ["a/"], [])
        self.refused("has no paths, no needs", self.store.plan, "J22", {"subject": "1.5", "holds": True, "scope": ["a/"]})
        self.refused("goes in no other", self.store.plan, "J21", {"part_of": "J20"}, change=True)
        for into in ("J12", "J99"):
            self.refused("--larger", self.plan, "J13", into=into)
        self.store.change("J21", "dropped", status=hm_jobs.DROPPED)
        self.refused("J21 was given up", self.plan, "J13", into="J21")

    def test_a_job_that_runs_or_is_done_can_still_be_put_in_a_larger_one(self):
        self.larger()
        self.store.open("J3", FACTS, ["a/"], [])
        self.store.open("J4", FACTS, ["b/"], [])
        self.store.change("J4", "closed", status=hm_jobs.CLOSED)
        for job in ("J3", "J4"):
            self.store.plan(job, {"part_of": "J20"}, change=True)
        self.assertEqual(self.store.standing("J20")[1], {"J3": "open", "J4": "closed"})
        self.assertEqual(self.store.plan("J3", {"part_of": ""}, change=True)["part_of"], "")
        self.store.open("J5", FACTS, ["c/"], [], into="J20")  # one that was never planned
        self.assertEqual(self.store.standing("J20")[1], {"J4": "closed", "J5": "open"})

    def test_a_record_of_the_store_as_it_was_reads_as_before(self):
        self.store.folder.mkdir(parents=True)
        old = {"id": "J3", "status": "open", **FACTS, "subject": "", "launcher": "", "scope": ["a/"], "protect": [], "needs": ["D5"], "shared": "",
               "opened": "2026-12-29T10:00:00", "closed": "", "events": []}
        self.store.path("J3").write_text(json.dumps(old))
        record = self.store.get("J3")
        self.assertEqual({name: record[name] for name in old}, old)
        self.assertEqual((record["what"], record["part_of"], record["planned"], record["holds"]), ("", "", "", False))
        self.assertEqual(self.store.waiting(record, set()), ["D5"])
        self.store.change("J3", "closed", status=hm_jobs.CLOSED)
        self.store.path("J4").write_text(json.dumps({**old, "id": "J4", "opened": ""}))  # one that runs has a time at which it began
        self.assertEqual(self.store.broken(), ["J4"])

    def test_a_store_that_cannot_be_opened_is_not_an_empty_one(self):
        self.assertEqual(self.store.all(), [])  # none yet
        self.plan("J12")
        self.store.folder.chmod(0)
        self.addCleanup(self.store.folder.chmod, 0o700)
        with self.assertRaises(OSError):
            self.store.all()


class PlanLinesTest(ResultsCase):
    def test_the_lines_of_a_plan_change_nothing_for_whoever_reads_the_log(self):
        store = hm_jobs.Store("abc123", self.project / "state")
        larger = store.plan("J20", {"subject": "1.4.2", "holds": True})
        job = store.plan("J12", {"subject": "Moth", "what": "the lamps are warm", "scope": ["art/moth/"], "needs": ["D5", "P2"], "part_of": "J20"})
        lines = [hm_jobs.planned_line(larger), hm_jobs.planned_line(job), hm_jobs.part_line(job), hm_jobs.given_up_line("J12", "not wanted")]
        self.assertEqual(lines, ["J20 planned · 1.4.2 · holds other jobs", "J12 planned · Moth · the lamps are warm · scope art/moth/ · needs D5, P2 · part of J20",
                                 "J12 part of J20", "J12 plan given up · not wanted"])
        self.log("2026-12-29", *lines)
        self.assertEqual(self.missing(), [])  # no result is owed for a job that never ran
        outstanding = [sys.executable, "-I", "-B", str(SRC / "skills" / "guided-review" / "outstanding.py"), "--logs", str(self.runs)]
        said = subprocess.run(outstanding, capture_output=True, text=True, timeout=60)
        self.assertIn("0 open, 0 for later, 0 not in the list, 0 to check.", said.stdout, said.stderr)
        panel = [sys.executable, "-I", "-B", str(SRC / "integrations" / "herdr-catchup" / "mods" / "hm-catchup" / "catchup.py"), "list", "--project", str(self.project)]
        listed = json.loads(subprocess.run(panel, capture_output=True, text=True, timeout=60).stdout)
        self.assertEqual((listed["unread"], listed["pending"]), ([], []))
        import hm_stats
        project = hm_stats.Project(self.project, self.runs, "abc123", {"gameplay-engineer"}, set())
        self.assertEqual([(job.start, job.end, job.open) for job in project.jobs.values()], [(None, None, False)] * 2)  # neither begun nor dropped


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

    # --- planned jobs, what can start, and jobs in a larger one

    def planned(self, coordinator: str, job: str, *more: str, subject: str = "Moth", what: str = "the lamps are warm"):
        return self.tool(coordinator, "job", "plan", job, "--subject", subject, "--what", what, *more)

    def start(self, coordinator: str, job: str, folder: Path, *more: str):
        """A planned job's own start: none of what the plan says is typed again."""
        return self.opened(coordinator, job, folder, *more)

    def well(self, done) -> str:
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        return done.stdout

    def no(self, needed: str, done) -> None:
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        self.assertIn(needed, done.stderr)

    def test_a_planned_job_is_no_running_one_until_it_is_opened(self):
        project, root, coordinator = self.coordinated("planned")
        folder, log = self.worktree(project, "j12"), self.log_of(project)
        self.well(self.planned(coordinator, "J12", "--scope", "art/moth/", "--needs", "D5"))
        self.assertTrue(log.read_text().endswith("J12 planned · Moth · the lamps are warm · scope art/moth/ · needs D5\n"))
        self.assertEqual(self.well(self.tool(coordinator, "board")).splitlines()[:2],
                         ["J12 · Moth · planned · waits for D5", f"0 open, 1 planned, 0 closed, 0 dropped. One job in full: {self.script} job show J3"])
        self.assertFalse(list((project / ".git").rglob(hm_jobs.GUARD)))  # no guard, because nobody works on it
        self.no("only a running job has a scope", self.tool(coordinator, "job", "scope", "J12", "--add", "b/", "--why", "more"))
        self.no("--dropped", self.tool(coordinator, "job", "close", "J12", "not wanted"))
        said = self.well(self.start(coordinator, "J12", folder))
        self.assertIn("J12 waits for D5", said)
        self.assertTrue(log.read_text().endswith(f"J12 dispatched · j12-lamps · gameplay-engineer · {folder} · branch {folder.name} from 1a2b3c4 · scope art/moth/\n"
                                                 "J12 subject · Moth\n"))
        self.assertEqual(len(list((project / ".git").rglob(hm_jobs.GUARD))), 1)
        self.assertRegex(self.well(self.tool(coordinator, "board")), r"^J12 · Moth · gameplay-engineer · j12-lamps \(not live\) · 0 min · waits for D5 · scope art/moth/\n1 open, 0 closed")
        self.no("say which paths", self.opened(coordinator, "J13", self.worktree(project, "j13")))  # one that was not planned still needs its paths

    def test_a_plan_is_the_coordinators_to_write_and_can_be_changed_or_given_up(self):
        project, root, coordinator = self.coordinated("replan")
        log = self.log_of(project)
        worker = self.dispatch(coordinator, "j3-lamps", "gameplay-engineer", self.worktree(project, "j3"))["address"]
        self.no("a worker writes nothing in the run log", self.planned(worker, "J12", "--scope", "a/"))
        log.write_text(log.read_text() + "J1 dispatched · j1-lamps · gameplay-engineer · /w/j1 · branch j1 from 1a2b3c4 · scope a/\n")
        self.no("never used twice", self.planned(coordinator, "J1", "--scope", "a/"))
        self.well(self.planned(coordinator, "J12", "--scope", "a/", "--needs", "D5", "J9"))
        self.no("never used twice", self.planned(coordinator, "J12", "--scope", "b/"))
        self.well(self.tool(coordinator, "job", "plan", "J12", "--change", "--needs"))
        self.assertTrue(log.read_text().endswith("J12 planned · Moth · the lamps are warm · scope a/\n"))
        self.well(self.tool(coordinator, "job", "close", "J12", "--dropped", "not wanted after all"))
        self.assertTrue(log.read_text().endswith("J12 plan given up · not wanted after all\n"))
        self.assertIn("No job is planned", self.well(self.tool(coordinator, "ready")))

    def test_ready_goes_by_the_same_answers_as_a_release(self):
        project, root, coordinator = self.coordinated("answers")
        for job, need in (("J11", "D5"), ("J12", "D6"), ("J13", "P1"), ("J14", "D7"), ("J15", "D8")):
            self.well(self.planned(coordinator, job, "--scope", f"{job}/", "--needs", need))
        self.well(self.tool(root, "log", 'D5 decided · "warm" (the person, 29 Dec 10:15)', "D6 decided · warm is best", 'P1 tried · "fine" (the person, 29 Dec 10:20)',
                            "P1 reopened · it flickers", "D7 same as D5", 'D8 deferred · "later" (the person, 29 Dec 10:30)', cwd=project))
        ready = [line.split(" · ")[0] for line in self.well(self.tool(coordinator, "ready")).splitlines() if " · can start" in line]
        self.assertEqual(ready, ["J11", "J14"])
        for job, need, held in (("J21", "D5", False), ("J22", "D6", True), ("J23", "P1", True), ("J24", "D7", False), ("J25", "D8", True)):
            self.well(self.tool(coordinator, "log", f"{job} waits for J3 · decision: {need} · held: all"))
            self.assertEqual(self.tool(coordinator, "log", f"{job} released v1").returncode, 1 if held else 0, need)

    def test_what_cannot_be_read_is_said_by_ready_and_by_the_board(self):
        project, root, coordinator = self.coordinated("unread")
        log = self.log_of(project)
        self.well(self.planned(coordinator, "J12", "--scope", "a/", "--needs", "D5"))
        self.well(self.planned(coordinator, "J13", "--scope", "b/"))
        self.well(self.tool(root, "log", 'D5 decided · "warm" (the person, 29 Dec 10:15)', cwd=project))
        log.chmod(0)
        for verb in ("ready", "board"):
            said = self.well(self.tool(coordinator, verb))
            self.assertIn("The run log cannot be read", said, verb)
            self.assertIn("J12 · Moth · ", said, verb)
            self.assertIn("waits for D5", said, verb)
        log.chmod(0o600)
        log.rename(log.with_name("kept.md"))
        for verb in ("ready", "board"):
            self.assertIn("There is no run log in", self.well(self.tool(coordinator, verb)), verb)
        log.with_name("kept.md").rename(log)
        own = hashlib.sha256(str(project).encode()).hexdigest()[:6]  # the tests share one home, and another project there has a J13 too
        store = self.box.root / "state" / "hivemind" / own / "jobs"
        (store / "J13.json").write_text("{half")
        said = self.well(self.tool(coordinator, "ready"))
        self.assertIn(f"J13 · its record cannot be read: {store / 'J13.json'}", said)
        self.assertIn("J12 · Moth · can start", said)
        store.chmod(0)
        self.addCleanup(store.chmod, 0o700)
        for verb in ("ready", "board"):
            self.no("ermission denied", self.tool(coordinator, verb))

    def test_the_page_shows_what_the_helper_really_prints(self):
        project, root, coordinator = self.coordinated("page")
        folder, printed = self.worktree(project, "j22-fog"), ""
        for kind, block in re.findall(r"```(sh|text)\n(.+?)```", (SRC / "docs" / "planned-jobs.md").read_text(), re.S):
            if kind == "text":
                self.assertTrue(printed.endswith(block), f"{block}\n--- and really:\n{printed}")
            for line in block.splitlines() if kind == "sh" else []:
                words = [word.replace("/path/to/worktrees/j22-fog", str(folder)) for word in shlex.split(line)]
                self.assertEqual(words[0], "coordinator")
                printed += self.well(self.tool(coordinator, *words[1:])).replace(self.script, "coordinator").replace("(not live)", "(working)")
        text = (SRC / "docs" / "planned-jobs.md").read_text()
        self.assertIn(f"`{next(line for line in self.log_of(project).read_text().splitlines() if line.startswith('J21 planned'))}`", text)
        self.well(self.tool(coordinator, "job", "close", "J22", "killed · branch kept"))
        self.well(self.tool(root, "log", 'D5 decided · "warm" (the person, 29 Dec 10:15)', cwd=project))
        self.assertTrue(self.well(self.tool(coordinator, "ready")).startswith("J21 · Moth · can start · "))

    def test_a_version_of_eleven_jobs_from_the_list_to_the_last_one(self):
        """The first use, played through: a made-up game's 1.4.2, with jobs that wait for the person, for each other and for a path."""
        project, root, coordinator = self.coordinated("moth")
        log, folders = self.log_of(project), {}

        def board() -> list[str]:
            return self.well(self.tool(coordinator, "board")).splitlines()

        def ready() -> dict[str, str]:
            """Each planned job by its number, with what `ready` says of it."""
            return {line.split(" · ")[0]: line.split(" · ", 2)[2] for line in self.well(self.tool(coordinator, "ready")).splitlines() if re.match(r"J\d+ · ", line)}

        def begin(job: str) -> None:
            folders[job] = self.worktree(project, job.lower())
            self.well(self.start(coordinator, job, folders[job]))

        def finish(job: str) -> str:
            return self.well(self.tool(coordinator, "job", "close", job, "killed · branch kept"))

        self.well(self.opened(coordinator, "J31", self.worktree(project, "j1"), "--scope", "game/menu/", "--subject", "Menu"))  # it runs already
        self.well(self.tool(coordinator, "job", "plan", "J20", "--larger", "--subject", "1.4.2"))
        self.well(self.tool(coordinator, "job", "plan", "J31", "--change", "--in", "J20"))
        for job, subject, what, scope, *needs in (
                ("J32", "Moth", "the wings fold", "art/moth/"), ("J33", "Moth", "the lamps are warm", "art/lamps/", "D5"),
                ("J34", "Harbour", "fog over the water", "game/fog/", "D6"), ("J35", "Harbour", "the boats use the fog", "game/boats/", "J34"),
                ("J36", "Menu", "a page for the lamps", "game/menu/lamps/"), ("J37", "Music", "a slower night theme", "audio/night/", "P1"),
                ("J38", "Music", "the theme follows the fog", "audio/fog/", "J34", "J37"), ("J39", "Moth", "a shorter tail", "art/moth/tail/"),
                ("J40", "Harbour", "a second pier", "game/pier/"), ("J41", "1.4.2", "the notes and the build", "docs/notes/", "J32", "J33", "J35", "J36", "J38", "J39")):
            self.well(self.planned(coordinator, job, "--scope", scope, "--in", "J20", *(["--needs", *needs] if needs else []), subject=subject, what=what))
        self.well(self.tool(root, "log", "D5 asked · Moth · how warm?", "D6 asked · Harbour · fog at night too?", "P1 asked · Music · is it too slow?", cwd=project))
        before = log.read_text()
        self.assertEqual(ready(), {
            "J32": "can start · the wings fold · scope art/moth/ · not beside J39", "J39": "can start · a shorter tail · scope art/moth/tail/ · not beside J32",
            "J40": "can start · a second pier · scope game/pier/", "J33": "waits for D5", "J34": "waits for D6", "J35": "waits for J34",
            "J36": "waits for J31, which runs and owns game/menu/", "J37": "waits for P1", "J38": "waits for J34, J37", "J41": "waits for J32, J33, J35, J36, J38, J39"})
        self.assertEqual(log.read_text(), before)  # it starts nothing and writes nothing
        said = board()
        self.assertEqual(said[0], "J20 · 1.4.2 · 0 of 11 done")
        self.assertRegex(said[1], r"^  J31 · Menu · gameplay-engineer · j31-lamps \(not live\) · \d+ min · scope game/menu/$")
        self.assertEqual(said[2:5], ["  J32 · Moth · planned · can start", "  J33 · Moth · planned · waits for D5", "  J34 · Harbour · planned · waits for D6"])
        self.assertTrue(said[12].startswith("1 open, 10 planned, 0 closed, 0 dropped."), said)
        begin("J32")
        self.assertEqual(ready()["J39"], "waits for J32, which runs and owns art/moth/")
        self.no("J32 owns art/moth/", self.start(coordinator, "J39", self.worktree(project, "j9-early")))
        self.well(self.tool(root, "log", 'D5 decided · "like a candle" (the person, 30 Dec 10:15)', 'D6 deferred · "after the weekend" (the person, 30 Dec 10:16)',
                            'P1 tried · "just right" (the person, 30 Dec 10:17)', cwd=project))
        self.assertEqual({job for job, words in ready().items() if words.startswith("can start")}, {"J33", "J37", "J40"})
        finish("J31")
        finish("J32")
        self.assertEqual(board()[0], "J20 · 1.4.2 · 2 of 11 done")
        for job in ("J33", "J36", "J37", "J39"):
            begin(job)
            finish(job)
        self.well(self.tool(coordinator, "job", "close", "J40", "--dropped", "not for this version"))
        self.assertEqual(board()[0], "J20 · 1.4.2 · 6 of 10 done, 1 given up")
        self.assertEqual(ready(), {"J34": "waits for D6", "J35": "waits for J34", "J38": "waits for J34", "J41": "waits for J35, J38"})
        self.no("J34, J35, J38, J41", self.tool(coordinator, "job", "close", "J20", "done"))
        self.well(self.tool(root, "log", 'D6 decided · "yes, at night too" (the person, 31 Dec 09:00)', cwd=project))
        for job in ("J34", "J35", "J38"):
            begin(job)
            self.assertNotIn("finished", finish(job))
        self.assertEqual(ready(), {"J41": "can start · the notes and the build · scope docs/notes/"})
        begin("J41")
        self.assertEqual(json.loads(self.well(self.tool(coordinator, "job", "show", "J20")))["jobs"]["J40"], "dropped")
        self.assertIn("J20 is finished", finish("J41"))
        self.assertTrue(board()[0].startswith("0 open, 10 closed, 1 dropped."), board())  # finished, so it is off the board like any other


if __name__ == "__main__":
    unittest.main()
