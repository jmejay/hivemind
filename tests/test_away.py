"""Tests for the time the person is away: the `away` skill, a job that goes on provisionally with an answer nobody gave yet,
and the one message about places that stand empty. Stdlib only, offline.

The installed `bin/coordinator`, the real hc in a private session and stand-in agents, as in test_coordinator.py.
"""
from __future__ import annotations

import hashlib
import json
import re
import shlex
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_hivemind import SRC, Base, ResultsCase  # noqa: E402
from test_coordinator import CoordinatorCase  # noqa: E402

sys.path.insert(0, str(SRC / "bin"))
import hm_jobs  # noqa: E402

OFF = 'Person away · "off to bed, carry on" (the person, 2 Jan 23:10) · back: about 07:00'
BACK = 'Person back · "morning" (the person, 3 Jan 07:05)'
ASKED = "D5 asked · Moth · how wide is the band? I would take 4 mm · from: J3"
ANSWER = 'D5 decided · "4 mm, yes" (the person, 3 Jan 07:10)'
TAKEN = {"on": "D5", "assumed": "4 mm", "undo": "drop the branch"}
FACTS = {"role": "gameplay-engineer", "terminal": "j9-band", "worktree": "/w/j9", "branch": "j9", "base": "1a2b3c4"}


class ProvisionalStoreTest(unittest.TestCase):
    """The store's own rules, without hc."""

    def setUp(self):
        self.store = hm_jobs.Store("abc123", Path(tempfile.mkdtemp(prefix="hmaway")))

    def begin(self, job: str, on: str = "", needs: list[str] = (), **more) -> dict:
        facts = {**FACTS, "terminal": job.lower(), "worktree": f"/w/{job}", "branch": job.lower(), **more}
        return self.store.open(job, facts, [f"{job}/"], list(needs), provisional={**TAKEN, "on": on} if on else None)

    def refused(self, needed: str, *args, **more) -> None:
        with self.assertRaises(hm_jobs.Wrong) as why:
            self.begin(*args, **more)
        self.assertIn(needed, str(why.exception))

    def close(self, job: str) -> None:
        self.store.change(job, "closed", status=hm_jobs.CLOSED, closed=hm_jobs.now())

    def test_what_is_done_provisionally_is_not_done_for_whoever_needs_it_until_it_is_kept(self):
        self.begin("J9", "D5")
        self.close("J9")
        record = self.begin("J10", needs=["J9"])
        for answered in (set(), {"D5"}):  # an answer alone does not say that it was this one
            self.assertEqual(self.store.waiting(record, answered), ["J9"])
        plan = self.store.plan("J11", {"subject": "Moth", "what": "x", "scope": ["J11/"], "needs": ["J9"]})
        self.assertEqual(self.store.stops(plan, {"D5"}), ["J9 (provisional on D5)"])
        self.store.keep("J9")
        self.assertEqual(self.store.waiting(record, set()), [])

    def test_a_larger_job_is_not_finished_by_a_provisional_part(self):
        self.store.plan("J20", {"subject": "1.4.2", "holds": True})
        self.begin("J8")
        self.begin("J9", "D5")
        for job in ("J8", "J9"):  # the other part is really done
            self.store.plan(job, {"part_of": "J20"}, change=True)
            self.close(job)
        self.assertEqual(self.store.standing("J20")[0], hm_jobs.PLANNED)
        self.store.keep("J9")
        self.assertEqual(self.store.standing("J20")[0], hm_jobs.CLOSED)

    def test_there_are_two_at_most_until_the_person_has_settled_one(self):
        self.begin("J9", "D5")
        self.begin("J10", "D6")
        self.close("J9")  # handed in, and still not theirs
        self.refused("J9 and J10", "J11", "D7")
        self.begin("J12")  # a job that assumes nothing is not one of them
        self.store.keep("J9")
        self.begin("J11", "D7")
        self.store.change("J10", "dropped", status=hm_jobs.DROPPED)
        self.begin("J13", "D8")

    def test_none_is_built_on_another_or_shares_its_branch(self):
        self.begin("J9", "D5")
        self.refused("J9", "J10", "D6", needs=["J9"])
        self.close("J9")
        self.refused("J9", "J10", "D6", needs=["J9"])
        self.begin("J3", branch="band", worktree="/w/band")
        self.refused("J3", "J10", "D6", branch="band")
        self.refused("J3", "J10", "D6", worktree="/w/band")

    def test_while_a_record_cannot_be_read_nobody_knows_how_many_there_are(self):
        self.begin("J9", "D5")
        whole = json.loads(self.store.path("J9").read_text())
        for broken in ("{half", json.dumps({**whole, "provisional": {"on": "D5"}})):
            self.store.path("J9").write_text(broken)
            self.assertEqual(self.store.broken(), ["J9"])
            self.refused("J9", "J10", "D6")
        self.begin("J11")  # and any other job goes on as before
        self.store.close_broken("J9", hm_jobs.CLOSED, TAKEN)  # closed by hand, and still provisional
        self.assertEqual(self.store.waiting(self.begin("J12", needs=["J9"]), {"D5"}), ["J9"])

    def test_only_a_job_that_goes_on_provisionally_can_be_kept_and_once(self):
        self.begin("J3")
        for job in ("J3", "J4"):
            with self.assertRaises(hm_jobs.Wrong):
                self.store.keep(job)
        self.begin("J9", "D5")
        self.store.keep("J9")
        with self.assertRaises(hm_jobs.Wrong):
            self.store.keep("J9")


class AwayCase(CoordinatorCase):
    def log(self, project: Path, root: str, *lines: str) -> None:
        self.well(self.tool(root, "log", *lines, cwd=project))

    def well(self, done) -> str:
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        return done.stdout

    def no(self, needed: str, done) -> None:
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        self.assertIn(needed, done.stderr)

    def opened(self, coordinator: str, job: str, folder: Path, *more: str):
        return self.tool(coordinator, "job", "open", job, "--role", "gameplay-engineer", "--name", f"{job.lower()}-band", "--worktree", str(folder),
                         "--branch", self.at(folder, "HEAD", "--abbrev-ref"), "--base", self.at(folder, "main"), "--scope", f"{job}/", *more)

    def at(self, folder: Path, name: str, *how: str) -> str:
        return subprocess.run(["git", "-C", str(folder), "rev-parse", *how, name], env=self.box.env, capture_output=True, text=True).stdout.strip()

    def ahead(self, coordinator: str, job: str, folder: Path, on: str = "D5", *more: str):
        return self.opened(coordinator, job, folder, "--subject", "Moth", "--provisional", on, "--assumed", "4 mm", "--undo", "drop the branch, ten minutes", *more)


class ProvisionalTest(AwayCase):
    def test_it_begins_when_the_person_says_they_are_off_and_ends_when_they_are_back(self):
        project, root, coordinator = self.coordinated("off")
        folder, log = self.worktree(project, "j9"), self.log_of(project)
        self.log(project, root, ASKED)
        self.no("away", self.ahead(coordinator, "J9", folder))
        self.no("only the root writes", self.tool(coordinator, "log", OFF))  # the coordinator cannot send them to bed
        self.no("only the root writes", self.tool(coordinator, "log", BACK))
        self.log(project, root, "Person away · gone quiet, I think")
        self.no("away", self.ahead(coordinator, "J9", folder))  # silence is not their word
        self.log(project, root, OFF, BACK)
        self.no("away", self.ahead(coordinator, "J9", folder))
        self.assertNotIn("J9", log.read_text())
        self.log(project, root, OFF)
        self.well(self.ahead(coordinator, "J9", folder))
        self.assertTrue(log.read_text().endswith("J9 subject · Moth\nJ9 provisional · D5 · assumed: 4 mm · undo: drop the branch, ten minutes\n"))
        self.log(project, root, BACK, "D6 asked · Moth · a third lamp? I would say no · from: J3")
        self.no("away", self.ahead(coordinator, "J10", self.worktree(project, "j10"), "D6"))  # no new one once they are back
        self.assertTrue(self.well(self.tool(coordinator, "board")).startswith("J9 · Moth · provisional on D5 · "))  # and this one stays marked

    def test_only_an_open_decision_that_was_asked_can_be_gone_ahead_of(self):
        project, root, coordinator = self.coordinated("open")
        folder = self.worktree(project, "j9")
        self.log(project, root, ASKED, "P2 asked · Moth · how does it drive? · from: J3", "D6 asked · Moth · a third lamp? · from: J3",
                 'D6 deferred · "after the weekend" (the person, 2 Jan 20:00)', "D7 asked · Moth · red or green? · from: J3",
                 'D7 decided · "red" (the person, 2 Jan 20:01)', OFF)
        for number, needed in (("P2", "try"), ("D6", "D6"), ("D7", "D7"), ("D8", "D8"), ("J3", "J3"), ("D", "no decision"), ("D[5]", "no decision")):
            self.no(needed, self.ahead(coordinator, "J9", folder, number))
        self.no("--undo", self.opened(coordinator, "J9", folder, "--provisional", "D5", "--assumed", "4 mm"))
        self.no("--provisional", self.opened(coordinator, "J9", folder, "--assumed", "4 mm", "--undo", "drop it"))
        self.assertNotIn("J9", self.log_of(project).read_text())
        self.well(self.ahead(coordinator, "J9", folder))

    def test_it_is_never_the_persons_answer(self):
        project, root, coordinator = self.coordinated("answer")
        folder = self.worktree(project, "j9")
        self.log(project, root, ASKED, OFF)
        self.well(self.tool(coordinator, "log", "J3 waits for J8 · decision: D5 · source: docs/a.md · held: the band"))
        self.well(self.tool(coordinator, "job", "plan", "J30", "--subject", "Moth", "--what", "the band in rain", "--scope", "rain/", "--needs", "D5"))
        self.well(self.tool(coordinator, "job", "plan", "J31", "--subject", "Moth", "--what", "on top of it", "--scope", "top/", "--needs", "J9"))
        self.well(self.ahead(coordinator, "J9", folder))
        self.no("J3 waits for D5", self.tool(coordinator, "log", "J8 released v1 · told J3"))  # the hold stands as it did
        self.no("J9", self.tool(coordinator, "log", "J9 released v1 · told J31"))
        self.well(self.tool(coordinator, "job", "close", "J9", "killed · branch kept"))
        self.no("J9", self.tool(coordinator, "log", "J9 released v1 · told J31"))
        ready = self.well(self.tool(coordinator, "ready"))
        self.assertIn("J30 · Moth · waits for D5\n", ready)
        self.assertIn("J31 · Moth · waits for J9 (provisional on D5)\n", ready)
        self.no("D5", self.tool(coordinator, "job", "keep", "J9", "as assumed"))
        self.log(project, root, "D5 decided · 4 mm, they will surely say")
        self.no("D5", self.tool(coordinator, "job", "keep", "J9", "as assumed"))
        self.log(project, root, BACK, ANSWER)
        self.no("J9", self.tool(coordinator, "log", "J9 released v1 · told J31"))  # the answer could have been another one
        self.assertIn("J31 · Moth · waits for J9", self.well(self.tool(coordinator, "ready")))
        self.no("job keep J9", self.tool(coordinator, "log", "J9 kept · D5 · as assumed"))  # not by hand either
        self.well(self.tool(coordinator, "job", "keep", "J9", "as assumed"))
        self.assertTrue(self.log_of(project).read_text().endswith("J9 kept · D5 · as assumed\n"))
        self.assertIn("J31 · Moth · can start", self.well(self.tool(coordinator, "ready")))
        self.well(self.tool(coordinator, "log", "J9 released v1 · told J31"))

    def test_one_that_was_answered_otherwise_is_given_up_also_when_it_is_closed(self):
        project, root, coordinator = self.coordinated("other")
        self.log(project, root, ASKED, OFF)
        self.well(self.tool(coordinator, "job", "plan", "J31", "--subject", "Moth", "--what", "on top of it", "--scope", "top/", "--needs", "J9"))
        self.well(self.ahead(coordinator, "J9", self.worktree(project, "j9")))
        self.well(self.tool(coordinator, "job", "close", "J9", "killed · branch kept"))
        self.no("closed already", self.tool(coordinator, "job", "close", "J9", "again"))
        self.well(self.tool(coordinator, "job", "plan", "J20", "--larger", "--subject", "1.4.2"))
        self.well(self.tool(coordinator, "job", "plan", "J9", "--change", "--in", "J20"))
        self.no("J9", self.tool(coordinator, "job", "close", "J20", "--dropped", "not wanted"))  # not over the head of one that is not settled
        self.log(project, root, BACK, 'D5 decided · "6 mm" (the person, 3 Jan 07:10)')
        self.well(self.tool(coordinator, "job", "close", "J9", "--dropped", "D5 says 6 mm"))
        self.assertTrue(self.log_of(project).read_text().endswith("J9 closed · dropped: D5 says 6 mm\n"))
        self.assertIn("J31 · Moth · waits for J9 (given up", self.well(self.tool(coordinator, "ready")))
        self.assertNotIn("provisional", self.well(self.tool(coordinator, "board")))

    def test_none_starts_from_the_commits_of_another(self):
        project, root, coordinator = self.coordinated("base")
        self.log(project, root, ASKED, "D6 asked · Moth · a third lamp? I would say no · from: J3", OFF)
        first = self.worktree(project, "j9")
        self.no("rev-parse", self.ahead(coordinator, "J9", first, "D5", "--base", "1a2b3c4"))  # without it nobody could tell for the next one
        self.well(self.ahead(coordinator, "J9", first))
        self.git(first, "-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-q", "--allow-empty", "--no-verify", "-m", "4 mm")
        second, beside = self.box.work / "base-on-j9", self.worktree(project, "j11")
        self.git(project, "worktree", "add", "-q", "-b", "on-j9", str(second), "j9")
        self.no("J9", self.ahead(coordinator, "J10", second, "D6"))
        self.well(self.ahead(coordinator, "J11", beside, "D6"))
        self.assertIn("J9", self.well(self.opened(coordinator, "J12", second)))  # another job, such as a review of it, is told

    def test_the_board_has_them_first_with_what_was_assumed_and_what_undoing_costs(self):
        project, root, coordinator = self.coordinated("first")
        self.log(project, root, ASKED, OFF)
        self.well(self.opened(coordinator, "J3", self.worktree(project, "j3"), "--subject", "Moth"))
        self.well(self.ahead(coordinator, "J9", self.worktree(project, "j9"), "D5", "--needs", "D5"))  # as a plan would have it
        line = "J9 · Moth · provisional on D5 · assumed: 4 mm · to undo: drop the branch, ten minutes · {}"
        board = self.well(self.tool(coordinator, "board")).splitlines()
        self.assertEqual(board[0], line.format("open"))
        self.assertTrue(board[1].startswith("J3 · "), board)
        self.assertRegex(board[2], r"^J9 · Moth · .* · scope J9/$")
        self.assertNotIn("waits for", board[2])
        self.well(self.tool(coordinator, "job", "close", "J9", "killed · branch kept"))
        self.assertEqual(self.well(self.tool(coordinator, "board")).splitlines()[0], line.format("closed"))
        self.log(project, root, BACK, ANSWER)
        self.assertTrue(self.well(self.tool(coordinator, "board")).splitlines()[0].startswith(line.format("closed") + " · D5 is answered: "))
        self.well(self.tool(coordinator, "job", "keep", "J9", "as assumed"))
        self.assertNotIn("provisional", self.well(self.tool(coordinator, "board")))

    def test_a_broken_record_does_not_make_it_the_answer(self):
        project, root, coordinator = self.coordinated("broken")
        self.log(project, root, ASKED, OFF)
        self.well(self.ahead(coordinator, "J9", self.worktree(project, "j9")))
        own = hashlib.sha256(str(project).encode()).hexdigest()[:6]
        (self.box.root / "state" / "hivemind" / own / "jobs" / "J9.json").write_text("{half")
        self.no("J9", self.tool(coordinator, "log", "J9 released v1 · told J31"))
        self.well(self.tool(coordinator, "job", "close", "J9", "killed · branch kept"))
        self.assertIn("provisional on D5 · assumed: 4 mm", self.well(self.tool(coordinator, "board")))


    def test_the_evening_on_the_page_is_what_really_happens(self):
        project, root, coordinator = self.coordinated("evening")
        text = (SRC / "skills" / "away" / "SKILL.md").read_text()
        evening = re.search(r"## One evening\n\n```text\n(.+?)```", text, re.S)[1].splitlines()
        folder, log = self.worktree(project, "j12-band"), self.log_of(project)
        self.well(self.opened(coordinator, "J3", self.worktree(project, "j3"), "--subject", "Moth"))
        self.well(self.tool(coordinator, "job", "scope", "J3", "--add", "art/moth/", "--why", "the band is there"))

        def typed(start: str) -> str:
            """A command of the page, as it stands there but for its paths and the commit."""
            line = next(line for line in re.findall(r"`?(coordinator [^`\n]+)`?", text) if line.startswith(start))
            return self.well(self.tool(coordinator, *shlex.split(line.replace("/path/to/worktrees/j12-band", str(folder)).replace("1a2b3c4", self.at(folder, "main")))[1:]))
        for line in evening:
            if line.startswith(("D4 decided", "Person ", "D5 decided")):
                self.log(project, root, line)
            elif line.startswith(("J13 authorised", "J14 authorised", "D5 asked", "Places empty")):
                self.well(self.tool(coordinator, "log", line))
            elif line.startswith("J12 provisional"):
                typed("coordinator job open J12 ")
                self.assertEqual(log.read_text().splitlines()[-1], line)
            elif line.startswith("Places sent"):
                typed("coordinator to-root Places")
                self.assertTrue(log.read_text().splitlines()[-1].startswith("Places sent to root · "))
            elif line.startswith("J12 kept"):
                typed("coordinator job keep J12 ")
                self.assertEqual(log.read_text().splitlines()[-1], line)

class PlacesTest(AwayCase):
    def test_it_goes_up_once_with_the_reason_and_again_only_after_a_job_has_started(self):
        project, root, coordinator = self.coordinated("places")
        empty = "Places empty · 3 of 4 · nothing can start: {}"
        self.no('no line "Places empty', self.tool(coordinator, "to-root", "Places"))
        self.well(self.tool(coordinator, "log", empty.format("J30 waits for D5")))
        self.well(self.tool(coordinator, "to-root", "Places"))
        self.until(lambda: self.inbox(root), "the message")
        self.assertIn(empty.format("J30 waits for D5"), self.inbox(root)[0])
        self.well(self.tool(coordinator, "log", empty.format("J30 waits for D5, J31 for J30")))  # the same night, one more reason
        self.no("Places was sent", self.tool(coordinator, "to-root", "Places"))
        self.well(self.opened(coordinator, "J32", self.worktree(project, "j32")))
        self.no("does not wait for the root now", self.tool(coordinator, "to-root", "Places"))
        self.well(self.tool(coordinator, "log", empty.format("J33 waits for D6")))
        self.well(self.tool(coordinator, "to-root", "Places"))
        self.until(lambda: len(self.inbox(root)) == 2, "the second message")
        self.assertIn("J33 waits for D6", self.inbox(root)[1])

    def test_ready_says_who_takes_an_empty_place_and_what_to_do_when_nobody_can(self):
        project, root, coordinator = self.coordinated("take")
        self.assertIn("to-root Places", self.well(self.tool(coordinator, "ready")))  # an empty list leaves places empty too
        for job, *needs in (("J30", "D5"), ("J31",), ("J32",)):
            self.well(self.tool(coordinator, "job", "plan", job, "--subject", "Moth", "--what", "x", "--scope", f"{job}/", *(["--needs", *needs] if needs else [])))
        said = self.well(self.tool(coordinator, "ready"))
        self.assertIn("An empty place goes to the first of these that is authorised: J31, J32.", said)
        self.assertNotIn("to-root Places", said)
        for job in ("J31", "J32"):
            self.well(self.tool(coordinator, "job", "close", job, "--dropped", "not wanted"))
        said = self.well(self.tool(coordinator, "ready"))
        self.assertIn("to-root Places", said)
        self.assertNotIn("An empty place goes to", said)


class ReadersTest(ResultsCase):
    """The lines are new, and the programs that read the log are four."""

    def outstanding(self) -> list[str]:
        script = [sys.executable, "-I", "-B", str(SRC / "skills" / "guided-review" / "outstanding.py"), "--logs", str(self.runs)]
        done = subprocess.run(script, capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout.splitlines()

    def test_the_guided_review_lists_provisional_work_first_and_as_open(self):
        lines = ["J3 subject · Ant", "D2 asked · Ant · which ant? · from: J3", ASKED, OFF, "J9 subject · Moth",
                 "J9 provisional · D5 · assumed: 4 mm · undo: drop the branch"]
        self.log("2026-12-29", *lines)
        said = self.outstanding()
        self.assertTrue(said[0].startswith("OPEN D5 [Moth] J9 goes on provisionally · assumed: 4 mm · undo: drop the branch · how wide is the band?"), said)
        self.assertTrue(said[1].startswith("OPEN D2 [Ant]"), said)
        self.log("2026-12-30", "J9 closed · killed · branch kept")
        self.assertIn("J9 goes on provisionally", self.outstanding()[0])
        self.log("2026-12-31", "J9 closed · dropped: not wanted")
        self.assertTrue(self.outstanding()[0].startswith("OPEN D2 [Ant]"))
        self.assertFalse([line for line in self.outstanding() if "provisionally" in line])

    def test_the_new_lines_change_nothing_for_the_other_readers(self):
        self.log("2026-12-29", OFF, "J9 provisional · D5 · assumed: 4 mm · undo: drop the branch", "J9 kept · D5 · as assumed",
                 "Places empty · 3 of 4 · nothing can start: J30 waits for D5", "Places sent to root · t1 · 2 Jan 23:40", BACK)
        self.assertEqual(self.missing(), [])
        self.assertIn("0 open, 0 for later, 0 not in the list, 0 to check.", self.outstanding())
        panel = [sys.executable, "-I", "-B", str(SRC / "integrations" / "herdr-catchup" / "mods" / "hm-catchup" / "catchup.py"), "list", "--project", str(self.project)]
        listed = json.loads(subprocess.run(panel, capture_output=True, text=True, timeout=60).stdout)
        self.assertEqual((listed["unread"], listed["pending"]), ([], []))
        import hm_stats
        project = hm_stats.Project(self.project, self.runs, "abc123", {"gameplay-engineer"}, set())
        self.assertEqual([(job.start, job.end, job.open) for job in project.jobs.values()], [(None, None, False)])


class AwayPagesTest(Base):
    """The rules stand once, in the skill, and the pages that a root, a coordinator and a worker read anyway lead there."""

    def setUp(self):
        super().setUp()
        self.skill = (SRC / "skills" / "away" / "SKILL.md").read_text()

    def test_the_skill_has_the_four_rules_and_their_limits(self):
        for needed in ("Use when the person says that they are off", "## They are off", "## While they are away", "## They are back",
                       "drives or feels to use", "public", "a release", "a deletion", "an approved picture", "image credit", "Two at most", "none is built on another",
                       "The person still decides", "Only a real dependency", "Places empty · ", "what was assumed", "what undoing it costs"):
            self.assertIn(needed, self.skill)
        self.assertNotRegex(self.skill, r"/Users/|/home/")

    def test_every_command_in_it_is_one_the_helper_has(self):
        shown = [shlex.split(line)[1:] for line in re.findall(r"(?m)(?:^|`)(coordinator [^`\n]+)", self.skill)]
        self.assertEqual({" ".join(words[:2]) for words in shown if words[0] in ("job", "to-root")}, {"job open", "job keep", "job close", "to-root Places"})
        for words in shown:
            verb = words[:2] if words[0] == "job" else words[:1]
            usage = subprocess.run([sys.executable, "-B", str(SRC / "bin" / "coordinator"), *verb, "--help"], capture_output=True, text=True).stdout
            self.assertIn(f"usage: coordinator {' '.join(verb)}", usage)
            for option in [word for word in words if word.startswith("--")]:
                self.assertIn(option, usage, words)

    def test_whoever_needs_it_is_led_to_it(self):
        routing, guide, coordinate = ((SRC / page).read_text() for page in ("routing.md", "agent.md", "skills/coordinate/SKILL.md"))
        self.assertRegex(routing, r"\n\| [^|]*I'm off[^|]*\| \*\*Away\*\* \| [^|]*`skills/away/SKILL\.md`")
        self.assertRegex(routing, r"\n\| \*\*Away\*\* \| [^|\n]+ \| [^|\n]+ \|\n")
        self.assertIn("`away` skill", guide.split("### 7.11 ")[1].split("\n### ")[0])
        reaches = guide.split("**What reaches the root**")[1].split("\n\n**")[0]
        self.assertIn("`Places empty", reaches)
        self.assertIn("`away` skill", coordinate)
        self.assertIn("to-root Places", coordinate)
        self.installed()
        role, worker = (self.box.templates / "coordinator.md").read_text(), (self.box.templates / "gameplay-engineer.md").read_text()
        self.assertIn(str(self.box.data / "skills" / "away" / "SKILL.md"), role)
        self.assertIn("provisional", role.split("**You are not the person.**")[1].split("\n")[0])
        self.assertIn("provisional", worker.split("**Build only on what has been released.**")[1].split("\n")[0])


if __name__ == "__main__":
    unittest.main()
