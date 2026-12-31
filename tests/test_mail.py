"""Tests for the letter box: a report that hc could not type is kept, and read at the reader's next check. Stdlib only, offline.

As in test_coordinator.py: the installed `bin/coordinator`, the real hc in a private session, and stand-in agents. `hc keys`
is the person's hand at the keyboard.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_coordinator import CoordinatorCase  # noqa: E402


class LetterBoxTest(CoordinatorCase):
    def mail(self, name: str) -> list[str]:
        """Where each letter of one box is: `new` or `seen`. The tests of this class share one home."""
        return sorted(p.parent.name for p in (self.box.root / "state" / "hivemind" / "mail" / name).glob("*/*.json"))

    def blocked(self, terminal: str) -> None:
        self.hc("keys", terminal, "b")
        self.until(lambda: self.status(terminal) == "blocked", "a question on its screen")

    def test_a_report_that_can_be_typed_is_typed_and_nothing_waits(self):
        project, root, coordinator = self.coordinated("post")
        worker = self.dispatch(coordinator, "j3-lamps", "gameplay-engineer", self.worktree(project, "j3"))["address"]
        name = self.got(coordinator)["name"]
        done = self.tool(worker, "report", name, "handoff: done.", "j3 at 9f8e7d6.")
        self.assertEqual((done.returncode, done.stdout.strip()), (0, f"sent to {coordinator} {name}."), done.stderr)
        self.until(lambda: any("handoff: done. j3 at 9f8e7d6." in m for m in self.inbox(coordinator)), "the report")
        self.assertEqual(self.mail(name), ["seen"])
        self.assertEqual(self.tool(coordinator, "inbox").stdout.strip(), "No kept reports.")
        self.assertNotIn("kept report", self.tool(coordinator, "status").stdout)

    def test_a_report_to_a_coordinator_with_a_question_on_its_screen_is_kept_and_read_at_its_next_wait(self):
        project, root, coordinator = self.coordinated("kept")
        worker = self.dispatch(coordinator, "j3-lamps", "gameplay-engineer", self.worktree(project, "j3"))["address"]
        name = self.got(coordinator)["name"]
        self.blocked(coordinator)
        self.assertEqual(self.by(worker, "send", coordinator, "handoff: done").returncode, 9)  # what hc does by itself: refused, and kept nowhere
        done = self.tool(worker, "report", name, "handoff: done. j3 at 9f8e7d6.")
        self.assertEqual(done.returncode, 0, done.stderr)
        for needed in ("hc did not type it", f"kept in the letter box of {name}", "do not send it again"):
            self.assertIn(needed, done.stdout)
        self.assertEqual(self.mail(name), ["new"])
        self.hc("keys", coordinator, "y")
        self.until(lambda: self.status(coordinator) != "blocked", "the person answered")
        self.assertFalse(any("handoff: done" in m for m in self.inbox(coordinator)))  # nothing typed it afterwards
        for verb in ("status", "board"):
            self.assertIn("1 kept report(s) wait in your letter box", self.tool(coordinator, verb).stdout, verb)
        peek = self.tool(coordinator, "inbox", "--keep").stdout
        self.assertRegex(peek, rf"1 kept report\(s\).*\n{worker} j3-lamps \(J3\), \d{{4}}-\d\d-\d\d \d\d:\d\d:\d\d: handoff: done\. j3 at 9f8e7d6\.")
        waited = self.tool(coordinator, "wait", "--timeout", "1")  # it ends at once, with the news
        self.assertEqual(waited.returncode, 0, waited.stderr)
        self.assertIn("j3-lamps (J3)", waited.stdout)
        self.assertIn("handoff: done. j3 at 9f8e7d6.", waited.stdout)
        self.assertEqual(self.mail(name), ["seen"])
        self.assertEqual(self.tool(coordinator, "inbox").stdout.strip(), "No kept reports.")

    def test_the_next_coordinator_finds_what_the_one_before_never_read(self):
        project, root, first = self.coordinated("heir")
        worker = self.dispatch(first, "j3-lamps", "gameplay-engineer", self.worktree(project, "j3"))["address"]
        name = self.got(first)["name"]
        self.blocked(first)
        self.assertEqual(self.tool(worker, "report", name, "handoff: done.").returncode, 0)
        self.hc("kill", first)
        gone = self.tool(worker, "report", name, "and a note for whoever comes next.")  # nobody has that name just now
        self.assertIn("no live terminal has that name or address", gone.stdout)
        self.assertEqual(self.tool(root, "start", cwd=project).returncode, 0)
        second = self.coordinators(project)[0]
        self.assertNotEqual(second, first)
        said = self.tool(second, "inbox").stdout
        self.assertIn("2 kept report(s)", said)
        self.assertLess(said.index("handoff: done."), said.index("and a note for whoever comes next."))  # the oldest first

    def test_only_its_own_terminal_reads_a_box_and_a_worker_has_none(self):
        project, root, coordinator = self.coordinated("own")
        worker = self.dispatch(coordinator, "j3-lamps", "gameplay-engineer", self.worktree(project, "j3"))["address"]
        name = self.got(coordinator)["name"]
        self.blocked(coordinator)
        self.assertEqual(self.tool(worker, "report", name, "handoff: done.").returncode, 0)
        self.assertEqual(self.tool(root, "inbox").stdout.strip(), "No kept reports.")  # the root hears none of a worker's reports
        refused = self.tool(worker, "inbox")
        self.assertEqual(refused.returncode, 1)
        self.assertIn("a worker has no letter box", refused.stderr)
        for words, needed in ((("report", name), "the following arguments are required"), (("report", name, " "), "say what you report"),
                              (("report", "../../x", "hello"), "is no terminal's name or address")):
            done = self.tool(worker, *words)
            self.assertNotEqual(done.returncode, 0, words)
            self.assertIn(needed, done.stderr)
        self.assertIn("report from your own Herdr terminal", self.tool(None, "report", name, "hello").stderr)
        self.assertEqual(self.mail(name), ["new"])

    def test_every_worker_is_told_how_to_keep_a_report_and_a_blind_reviewer_is_not(self):
        helper = str(self.box.data / "bin" / "coordinator")
        text = (self.box.templates / "gameplay-engineer.md").read_text()
        for needed in (f'{helper} report <root> "<message>"', "do not force it", "letter box", "Then stop."):
            self.assertIn(needed, text)
        self.assertNotIn("letter box", (self.box.templates / "visual-reviewer.md").read_text())
        self.assertIn(f"{helper} inbox", (self.box.templates / "coordinator.md").read_text())


if __name__ == "__main__":
    unittest.main()
