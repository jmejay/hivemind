"""Tests for the letter box: a report that hc could not type is kept, and read at the reader's next check. Stdlib only, offline.

As in test_coordinator.py: the installed `bin/coordinator`, the real hc in a private session, and stand-in agents. `hc keys`
is the person's hand at the keyboard.
"""
from __future__ import annotations

import json
import subprocess
import sys
import threading
import time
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


class LostAndTwiceTest(CoordinatorCase):
    """What goes wrong on the way: nothing is lost, and nothing is given twice without saying so."""

    def box_of(self, terminal: str) -> Path:
        return self.box.root / "state" / "hivemind" / "mail" / self.got(terminal)["name"]

    def worker(self, project: Path, coordinator: str) -> str:
        return self.dispatch(coordinator, f"{project.name}-lamps", "gameplay-engineer", self.worktree(project, "j3"))["address"]

    def blocked(self, terminal: str) -> None:
        self.hc("keys", terminal, "b")
        self.until(lambda: self.status(terminal) == "blocked", "a question on its screen")

    def letter(self, terminal: str, place: str, text: str, minutes: float = 0) -> Path:
        path = self.box_of(terminal) / place / f"{int((time.time() - 60 * minutes) * 1000)}-t9.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"at": "2026-12-31T10:00:00", "from": "t9 j9", "job": "J9", "to": "x", "text": text}))
        return path

    def test_a_report_is_sent_also_when_it_cannot_be_kept(self):
        project, root, coordinator = self.coordinated("nobox")
        worker = self.worker(project, coordinator)
        box = self.box_of(coordinator)
        box.parent.mkdir(parents=True, exist_ok=True)
        box.write_text("a file where the folder should be")  # as good as a full disk: nothing can be written there
        done = self.tool(worker, "report", coordinator, "handoff: done.")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.until(lambda: any("handoff: done." in m for m in self.inbox(coordinator)), "the report")
        self.blocked(coordinator)
        done = self.tool(worker, "report", coordinator, "a second one")
        self.assertEqual(done.returncode, 1)  # and it is never said to be kept when it is not
        for needed in ("it is not kept either", "to a file in your folder", "say on your screen where it is"):
            self.assertIn(needed, done.stderr)
        self.hc("keys", coordinator, "y")
        waited = self.tool(coordinator, "wait", "--timeout", "1")  # a box that cannot be read does not stop the wait
        self.assertIn("\"ended\":", waited.stdout, waited.stderr)  # the answer of hc itself
        self.assertEqual(self.tool(coordinator, "status").returncode, 0)

    def test_two_checks_at_once_show_each_letter_once(self):
        project, root, coordinator = self.coordinated("both")
        sent = [f"letter number {n}." for n in range(40)]
        for n, text in enumerate(sent):
            self.letter(coordinator, "new", text, minutes=n)
        said = []
        threads = [threading.Thread(target=lambda: said.append(self.tool(coordinator, "inbox"))) for _ in range(4)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual([done.returncode for done in said], [0] * 4, [done.stderr for done in said])
        shown = "\n".join(done.stdout for done in said)
        self.assertEqual([shown.count(text) for text in sent], [1] * 40)

    def test_a_reader_that_dies_before_it_has_shown_them_has_lost_nothing(self):
        project, root, coordinator = self.coordinated("dies")
        letter = self.letter(coordinator, "new", "handoff: done.")
        env = dict(self.box.env, HC_TERMINAL_ID=coordinator)
        gone = subprocess.Popen([self.script, "inbox"], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        gone.stdout.close()  # nobody is there any more to read what it prints
        gone.stderr.close()
        self.assertNotEqual(gone.wait(60), 0)
        self.assertTrue(letter.exists())
        self.assertIn("handoff: done.", self.tool(coordinator, "inbox").stdout)

    def test_a_letter_is_not_shown_while_hc_may_still_type_it_and_not_forgotten_if_its_sender_died(self):
        project, root, coordinator = self.coordinated("between")
        self.letter(coordinator, "sending", "just now")
        self.letter(coordinator, "sending", "its sender died", minutes=6)
        said = self.tool(coordinator, "inbox").stdout
        self.assertNotIn("just now", said)
        self.assertIn("its sender died (hc may have typed this one here already)", said)
        self.assertEqual(self.tool(coordinator, "inbox").stdout.strip(), "No kept reports.")

    def test_a_damaged_letter_is_shown_once_as_it_is_and_the_wait_goes_on(self):
        project, root, coordinator = self.coordinated("torn")
        path = self.letter(coordinator, "new", "x")
        path.write_text('{"at": "2026-12-31T10:00:00", "from": "t9 j9", "text": "the lamps are do')
        self.letter(coordinator, "new", "a whole one", minutes=-1)
        said = self.tool(coordinator, "wait", "--timeout", "1").stdout
        self.assertIn("a damaged letter", said)
        self.assertIn("the lamps are do", said)
        self.assertIn("a whole one", said)
        self.assertNotIn("letter", self.tool(coordinator, "wait", "--timeout", "1").stdout)

    def test_a_report_to_the_address_of_a_coordinator_that_has_gone_reaches_the_next_one(self):
        project, root, first = self.coordinated("moved")
        worker = self.worker(project, first)
        self.hc("kill", first)
        self.until(lambda: self.got(first)["state"] == "finished", "its end")
        self.assertEqual(self.tool(worker, "report", first, "handoff: done.").returncode, 0)
        self.assertEqual(self.tool(root, "start", cwd=project).returncode, 0)
        self.assertIn("handoff: done.", self.tool(self.coordinators(project)[0], "inbox").stdout)
        refused = self.tool(root, "report", worker, "x")  # typed, because nothing is asked there
        self.assertEqual(refused.returncode, 0, refused.stderr)
        self.blocked(worker)
        refused = self.tool(root, "report", worker, "x")
        self.assertEqual(refused.returncode, 1)
        self.assertIn("a worker has no letter box", refused.stderr)


if __name__ == "__main__":
    unittest.main()
